import asyncio
import json
import math
import os
import unittest

from bridge import (
    ARTIFACT_KINDS,
    ARTIFACT_SCHEDULE,
    ArtifactInjector,
    Bridge,
    EEGFilter,
    EEGProcessor,
    EEGRecorder,
    MotionProcessor,
    PulseProcessor,
    arduino_candidates,
    classify_stream,
    parse_controller_line,
    gyro_level,
    gyro_bend,
    artifact_active,
    load_recording,
    parse_artifact_flags,
    pick_arduino,
    replay_features,
    tilt_degrees,
    timestamp_report,
)


class BridgeTests(unittest.TestCase):
    def test_controller_csv(self):
        self.assertEqual(
            parse_controller_line(b"512,1023,1\r\n"),
            {"pot1": 512, "pot2": 1023, "button1": 1, "button2": 0},
        )
        self.assertEqual(
            parse_controller_line(b"512,1023,1,0\r\n"),
            {"pot1": 512, "pot2": 1023, "button1": 1, "button2": 0},
        )
        self.assertEqual(
            parse_controller_line(b"512,1023,1,-30,4,250\r\n"),
            {"pot1": 512, "pot2": 1023, "button1": 1, "button2": 0, "gx": -30, "gy": 4, "gz": 250},
        )
        self.assertIsNone(parse_controller_line(b"512,1023,1,0,0"))          # five fields is not a format
        self.assertIsNone(parse_controller_line(b"512,1023,1,9999,0,0"))     # gyro out of range
        self.assertIsNone(parse_controller_line(b"Controller test started"))
        self.assertIsNone(parse_controller_line(b"1024,0,0,0"))


class ArduinoGyroTests(unittest.TestCase):
    def test_gyro_level(self):
        self.assertEqual(gyro_level(0, 0, 0), 0.0)
        self.assertEqual(gyro_level(3, -2, 4), 0.0)          # rest noise is ignored
        self.assertEqual(gyro_level(0, 0, 400), 1.0)         # clamped at full speed
        slow, fast = gyro_level(30, 0, 0), gyro_level(150, 0, 0)
        self.assertTrue(0.0 < slow < fast < 1.0)
        self.assertAlmostEqual(gyro_level(100, 0, 0), gyro_level(0, -100, 0))   # direction does not matter


class ArduinoBendTests(unittest.TestCase):
    def test_gyro_bend_is_a_signed_pitch_wheel(self):
        self.assertEqual(gyro_bend(0, 0, 0), 0.0)
        self.assertEqual(gyro_bend(3, -2, 4), 0.0)                  # rest noise is ignored
        self.assertEqual(gyro_bend(0, 0, 400), 1.0)
        self.assertEqual(gyro_bend(0, -400, 0), -1.0)               # the other way bends the other way
        self.assertGreater(gyro_bend(100, 0, 0), 0.0)
        self.assertLess(gyro_bend(-100, 0, 0), 0.0)
        self.assertEqual(gyro_bend(40, -150, 10), -gyro_bend(-40, 150, -10))   # the biggest axis decides


class EEGFeatureTests(unittest.TestCase):
    def test_alpha_tone_dominates_alpha_band(self):
        processor = EEGProcessor()
        samples = []
        for i in range(512):
            t = i / 256.0
            signal = 10 * math.sin(2 * math.pi * 10 * t) + 3 * math.sin(2 * math.pi * 18 * t)
            samples.append([signal, signal * 0.8, signal * 1.1, signal * 0.9, 0.0])
        processor.add_samples(samples)
        bands = processor.calculate_band_ratios()
        self.assertIsNotNone(bands)
        self.assertGreater(bands["alpha"], bands["beta"])
        self.assertAlmostEqual(sum(bands.values()), 1.0, places=4)


class PortDetectionTests(unittest.TestCase):
    nano = {"device": "COM3", "description": "Arduino NANO 33 IoT", "manufacturer": "Arduino", "vid": 0x2341}
    bluetooth = {"device": "COM4", "description": "Standard Serial over Bluetooth link", "manufacturer": "Microsoft", "vid": None}
    second = {"device": "COM7", "description": "USB Serial Device", "manufacturer": "FTDI", "vid": 0x0403}

    def test_single_arduino_is_picked(self):
        self.assertEqual(pick_arduino([self.bluetooth, self.nano]), "COM3")

    def test_ambiguous_returns_none(self):
        other_nano = {"device": "COM8", "description": "Arduino NANO 33 IoT", "manufacturer": "Arduino", "vid": 0x2341}
        self.assertEqual(arduino_candidates([self.nano, other_nano]), ["COM3", "COM8"])
        self.assertIsNone(pick_arduino([self.nano, other_nano]))

    def test_generic_adapter_only_used_without_strong_match(self):
        self.assertEqual(pick_arduino([self.second]), "COM7")
        self.assertEqual(pick_arduino([self.second, self.nano]), "COM3")

    def test_rejected_port_is_skipped(self):
        self.assertIsNone(pick_arduino([self.second], exclude={"COM7"}))

    def test_no_arduino_returns_none(self):
        self.assertIsNone(pick_arduino([self.bluetooth]))
        self.assertIsNone(pick_arduino([]))


class StreamClassificationTests(unittest.TestCase):
    def test_bluemuse_stream_types(self):
        self.assertEqual(classify_stream("EEG", "Muse S 1234"), "eeg")
        self.assertEqual(classify_stream("Accelerometer", "Muse 1234"), "acc")
        self.assertEqual(classify_stream("Gyroscope", "Muse 1234"), "gyro")
        self.assertEqual(classify_stream("PPG", "Muse 1234"), "ppg")

    def test_falls_back_to_name(self):
        self.assertEqual(classify_stream("", "Muse Gyro"), "gyro")
        self.assertIsNone(classify_stream("Markers", "Events"))


class MotionTests(unittest.TestCase):
    def test_level_head_is_centered(self):
        motion = MotionProcessor()
        motion.add_accel([[0.0, 0.0, 1.0]] * 200)
        snap = motion.snapshot()
        self.assertAlmostEqual(snap["pitch"], 0.5, places=2)
        self.assertAlmostEqual(snap["roll"], 0.5, places=2)
        self.assertLess(snap["energy"], 0.05)

    def test_tilt_moves_value_and_zero_pose_recenters(self):
        motion = MotionProcessor()
        tilted = [[-math.sin(math.radians(20)), 0.0, math.cos(math.radians(20))]] * 300
        motion.add_accel(tilted)
        self.assertNotAlmostEqual(motion.snapshot()["pitch"], 0.5, places=1)
        motion.zero_pose()
        self.assertAlmostEqual(motion.snapshot()["pitch"], 0.5, places=2)

    def test_units_in_metres_per_second_squared_are_accepted(self):
        motion = MotionProcessor()
        motion.add_accel([[0.0, 0.0, 9.81]] * 100)
        self.assertAlmostEqual(motion.snapshot()["pitch"], 0.5, places=2)

    def test_shaking_raises_energy(self):
        motion = MotionProcessor()
        motion.add_accel([[0.0, 0.0, 1.0]] * 100)
        motion.add_accel([[0.0, 0.0, 1.0 + (0.5 if i % 2 else -0.5)] for i in range(200)])
        self.assertGreater(motion.snapshot()["energy"], 0.5)

    def test_gyro_ignores_rest_and_follows_spin(self):
        motion = MotionProcessor()
        motion.add_gyro([[2.0, 1.0, 0.0]] * 200)
        self.assertLess(motion.snapshot()["gyro"], 0.01)
        motion.add_gyro([[120.0, 0.0, 0.0]] * 200)
        self.assertGreater(motion.snapshot()["gyro"], 0.8)

    def test_tilt_degrees_level(self):
        pitch, roll = tilt_degrees(0.0, 0.0, 1.0)
        self.assertAlmostEqual(pitch, 0.0)
        self.assertAlmostEqual(roll, 0.0)


class PulseTests(unittest.TestCase):
    def _run(self, bpm, invert=False, seconds=14):
        pulse = PulseProcessor()
        fs = 64
        samples = []
        for i in range(fs * seconds):
            wave = max(0.0, math.sin(2 * math.pi * (bpm / 60.0) * i / fs)) ** 3
            samples.append([0.0, (-1 if invert else 1) * 1000 * wave + 5 * math.sin(i / 40), 0.0])
        for start in range(0, len(samples), 16):  # arrive in small chunks like a live stream
            pulse.add_samples(samples[start:start + 16])
            pulse.last_update = 0.0
            pulse.update()
        return pulse

    def test_heart_rate_from_clean_signal(self):
        pulse = self._run(72)
        snap = pulse.snapshot()
        self.assertTrue(snap["valid"])
        self.assertAlmostEqual(snap["bpm"], 72, delta=3)
        self.assertGreater(snap["beat_count"], 10)

    def test_inverted_signal_gives_same_rate(self):
        snap = self._run(60, invert=True).snapshot()
        self.assertTrue(snap["valid"])
        self.assertAlmostEqual(snap["bpm"], 60, delta=3)

    def test_no_signal_is_not_valid(self):
        pulse = PulseProcessor()
        pulse.add_samples([[0.0, 0.0, 0.0]] * 64 * 8)
        pulse.update()
        self.assertFalse(pulse.snapshot()["valid"])


class BridgeLifecycleTests(unittest.TestCase):
    def test_simulation_payload_and_clean_stop(self):
        import websockets

        bridge = Bridge(ws_port=18765, simulate=True)
        self.assertTrue(bridge.start())
        try:
            async def read_one():
                async with websockets.connect(f"ws://127.0.0.1:{bridge.ws_port}") as ws:
                    await asyncio.sleep(1.0)
                    data = json.loads(await ws.recv())
                    await ws.send(json.dumps({"cmd": "simulate", "on": False}))
                    after = data
                    for _ in range(40):  # skip messages that were already queued
                        after = json.loads(await ws.recv())
                        if not after["simulate"]:
                            break
                    return data, after

            data, after = asyncio.run(read_one())
            self.assertTrue(data["simulate"])
            self.assertTrue(all(data["sources"].values()))
            self.assertIn("pitch", data["motion"])
            self.assertIn("bpm", data["pulse"])
            self.assertIn("ports", data["serial"])
            self.assertFalse(after["simulate"])
        finally:
            bridge.stop()
        self.assertFalse(bridge.thread.is_alive())

    def test_port_in_use_moves_to_next(self):
        first = Bridge(ws_port=18800, simulate=True)
        second = Bridge(ws_port=18800, simulate=True)
        self.assertTrue(first.start())
        try:
            self.assertTrue(second.start())
            self.assertEqual(second.ws_port, 18801)
        finally:
            second.stop()
            first.stop()


# ---------------------------------------------------------------------------
# Bad samples, hold-then-fade, recording, replay and simulated artifacts
# ---------------------------------------------------------------------------

class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t


FS = 256.0


def feed(proc, clock, seconds, kind="good", freq=10.0, amp=10.0):
    """Advance the fake clock and feed `seconds` of EEG: good (a sine), nan, rail, or silent (no samples)."""
    for i in range(int(seconds * FS)):
        clock.t += 1.0 / FS
        if kind == "good":
            v = amp * math.sin(2 * math.pi * freq * clock.t)
            proc.add_samples([[v, v * 0.8, v * 1.1, v * 0.9, 0.0]])
        elif kind == "nan":
            proc.add_samples([[float("nan")] * 4 + [0.0]])
        elif kind == "rail":
            proc.add_samples([[1000.0] * 4 + [0.0]])
        if i % 16 == 0:
            proc.update_features()
    proc.update_features()


def settled_processor():
    """An EEGProcessor with a finished baseline, then a faster (20 Hz) signal so band values sit away from 0.5."""
    clock = FakeClock()
    proc = EEGProcessor(clock=clock)
    proc.last_feature_time = -math.inf
    feed(proc, clock, 12, "good", freq=10.0)
    assert proc.baseline is not None
    feed(proc, clock, 5, "good", freq=20.0)
    return proc, clock


class BadSampleTests(unittest.TestCase):
    def test_nan_and_railed_rows_never_reach_the_buffer(self):
        clock = FakeClock()
        proc = EEGProcessor(clock=clock)
        proc.add_samples([[float("nan"), 1.0, 1.0, 1.0, 0.0]] * 50)   # one NaN channel is enough to drop the row
        proc.add_samples([[1000.0, 0.0, 0.0, 0.0, 0.0]] * 50)         # railed
        proc.add_samples([[-999.5, 0.0, 0.0, 0.0, 0.0]] * 5)          # railed, negative
        proc.add_samples([[5.0, 4.0, 3.0, 2.0, 0.0]] * 10)            # good
        self.assertEqual(len(proc.sample_buffer), 10)
        self.assertEqual(len(proc.recent_bad), 115)
        self.assertTrue(all(math.isfinite(v) for row in proc.sample_buffer for v in row))

    def test_malformed_rows_are_ignored(self):
        proc = EEGProcessor(clock=FakeClock())
        proc.add_samples([[1.0, 2.0], ["x", 1, 2, 3], [None, 1, 2, 3], [1, 2, 3, 4]])
        self.assertEqual(len(proc.sample_buffer), 1)

    def test_poor_contact_needs_a_majority_of_bad_samples(self):
        proc = EEGProcessor(clock=FakeClock())
        proc.add_samples([[1.0] * 4 + [0.0]] * 100 + [[float("nan")] * 4 + [0.0]] * 90)
        self.assertFalse(proc.poor_contact())
        proc.add_samples([[float("nan")] * 4 + [0.0]] * 100)
        self.assertTrue(proc.poor_contact())

    def test_a_window_full_of_good_samples_is_not_bad(self):
        proc, _ = settled_processor()
        snap = proc.snapshot()
        self.assertEqual(snap["signal"], "good")
        self.assertEqual(snap["gain"], 1.0)
        self.assertGreater(snap["beta"], 0.9)     # the 20 Hz signal is well above the 10 Hz baseline
        self.assertLess(snap["alpha"], 0.1)

    def test_calibration_does_not_start_or_finish_on_bad_data(self):
        clock = FakeClock()
        proc = EEGProcessor(clock=clock)
        proc.last_feature_time = -math.inf
        feed(proc, clock, 3, "good")
        proc.begin_calibration()
        feed(proc, clock, 2, "nan")
        self.assertTrue(proc.calibrating)          # restarted, not finished on stale data
        self.assertIsNone(proc.baseline)
        self.assertEqual(sum(len(v) for v in proc.calibration_values.values()), 0)


class HoldThenFadeTests(unittest.TestCase):
    def check_hold_then_fade(self, kind):
        proc, clock = settled_processor()
        before = proc.snapshot()
        self.assertEqual(before["signal"], "good")
        feed(proc, clock, 1.1, kind)                      # bad for 1.1 s: both the silent and the unusable-sample case are detected by now
        held = proc.snapshot()
        self.assertEqual(held["signal"], "holding")
        self.assertEqual(held["gain"], 1.0)
        feed(proc, clock, 0.3, kind)                      # 1.4 s: still inside the hold in both cases
        held_later = proc.snapshot()
        for band in ("alpha", "beta", "theta", "delta"):   # held: the same numbers, not drifting
            self.assertEqual(held[band], held_later[band])
        self.assertAlmostEqual(held["beta"], before["beta"], delta=0.1)   # and they are the last good ones
        feed(proc, clock, 1.5, kind)                      # 2.9 s: into the fade
        fading = proc.snapshot()
        self.assertEqual(fading["signal"], "fading")
        self.assertTrue(0.0 < fading["gain"] < 1.0)
        self.assertLess(abs(fading["beta"] - 0.5), abs(held["beta"] - 0.5))   # moving toward 0.5
        feed(proc, clock, 4, kind)
        gone = proc.snapshot()
        self.assertEqual(gone["signal"], "neutral")
        self.assertEqual(gone["gain"], 0.0)
        for band in ("alpha", "beta", "theta", "delta"):
            self.assertEqual(gone[band], 0.5)
        feed(proc, clock, 4, "good", freq=20.0)           # the signal comes back
        back = proc.snapshot()
        self.assertEqual(back["signal"], "good")
        self.assertEqual(back["gain"], 1.0)

    def test_silent_stream(self):
        self.check_hold_then_fade("silent")

    def test_all_samples_nan(self):
        self.check_hold_then_fade("nan")

    def test_all_samples_railed(self):
        self.check_hold_then_fade("rail")

    def test_fade_takes_about_the_configured_time(self):
        import bridge as b
        proc, clock = settled_processor()
        feed(proc, clock, b.STALE_SECONDS + b.HOLD_SECONDS + 0.5, "silent")
        start_gain = proc.snapshot()["gain"]
        self.assertLess(start_gain, 1.0)
        feed(proc, clock, b.FADE_SECONDS, "silent")
        self.assertEqual(proc.snapshot()["gain"], 0.0)

    def test_eeg_source_is_false_when_samples_stop(self):
        clock = FakeClock()
        bridge = Bridge()
        bridge.eeg = EEGProcessor(clock=clock)
        bridge.inlets["eeg"] = object()                    # an inlet exists
        self.assertFalse(bridge.sources()["eeg"])          # but nothing has arrived yet
        feed(bridge.eeg, clock, 1.0, "good")
        self.assertTrue(bridge.sources()["eeg"])
        feed(bridge.eeg, clock, 1.0, "silent")
        self.assertTrue(bridge.sources()["eeg"])           # a short gap is still a source
        feed(bridge.eeg, clock, 1.5, "silent")
        self.assertFalse(bridge.sources()["eeg"])
        feed(bridge.eeg, clock, 1.0, "nan")                # bad samples still arriving: the stream is there
        self.assertTrue(bridge.sources()["eeg"])
        payload = bridge.payload()
        self.assertIn("signal", payload["eeg"])
        self.assertIn("gain", payload["eeg"])


def write_test_recording(path, seconds=8.0, freq=10.0, start=5000.0, bad_between=None):
    rec = EEGRecorder(path, {"source": "test"})
    n = int(seconds * FS)
    for k in range(0, n, 32):
        stamps, rows = [], []
        for i in range(k, min(k + 32, n)):
            stamp = start + i / FS
            v = 10 * math.sin(2 * math.pi * freq * stamp)
            row = [v, v * 0.8, v * 1.1, v * 0.9, 0.0]
            if bad_between and bad_between[0] <= i / FS < bad_between[1]:
                row = [float("nan")] * 4 + [0.0]
            stamps.append(stamp)
            rows.append(row)
        rec.write(stamps, rows)
    rec.close()
    return rec


class RecordingTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "rec.csv")

    def test_round_trip_keeps_timestamps_and_bad_samples(self):
        rec = EEGRecorder(self.path, {"stream_name": "Muse-TEST"})
        rec.write([100.0, 100.00390625, 100.0078125],
                  [[1.5, 2.5, 3.5, 4.5, 0.0], [float("nan"), 0.0, 0.0, 0.0, 0.0], [1000.0, -1000.0, 0.0, 0.0, 0.0]])
        rec.close()
        meta, stamps, rows = load_recording(self.path)
        self.assertEqual(meta["stream_name"], "Muse-TEST")
        self.assertEqual(stamps, [100.0, 100.00390625, 100.0078125])   # uneven spacing is not assumed or altered
        self.assertEqual(rows[0], [1.5, 2.5, 3.5, 4.5, 0.0])
        self.assertTrue(math.isnan(rows[1][0]))
        self.assertEqual(rows[2][:2], [1000.0, -1000.0])
        self.assertEqual(rec.samples, 3)

    def test_uneven_timestamps_are_kept_exactly(self):
        rec = EEGRecorder(self.path)
        stamps = [10.0, 10.004, 10.0095, 10.5]
        rec.write(stamps, [[1.0, 1.0, 1.0, 1.0, 0.0]] * 4)
        rec.close()
        self.assertEqual(load_recording(self.path)[1], stamps)

    def test_a_missing_timestamp_is_written_as_nan(self):
        rec = EEGRecorder(self.path)
        rec.write(None, [[1.0, 1.0, 1.0, 1.0, 0.0]])
        rec.close()
        self.assertTrue(math.isnan(load_recording(self.path)[1][0]))

    def test_other_files_are_rejected(self):
        with open(self.path, "w") as handle:
            handle.write("a,b,c\n1,2,3\n")
        with self.assertRaises(ValueError):
            load_recording(self.path)

    def test_offline_replay_matches_a_live_run_on_the_same_data(self):
        write_test_recording(self.path, 12.0)
        meta, stamps, rows = load_recording(self.path)
        clock = FakeClock(stamps[0])
        live = EEGProcessor(clock=clock)
        live.last_feature_time = -math.inf
        for stamp, row in zip(stamps, rows):
            clock.t = stamp
            live.add_samples([row])
        live.update_features()
        replayed = replay_features(self.path)
        self.assertGreater(len(replayed), 50)
        self.assertEqual(replayed[0]["signal"], "neutral")   # nothing is output until the first full window
        self.assertEqual(replayed[-1]["signal"], "good")
        self.assertAlmostEqual(replayed[-1]["raw_alpha"], live.last_raw["alpha"], delta=0.02)

    def test_offline_replay_is_repeatable(self):
        write_test_recording(self.path, 9.0)
        self.assertEqual(replay_features(self.path), replay_features(self.path))

    def test_offline_replay_shows_the_bad_stretch(self):
        write_test_recording(self.path, 20.0, bad_between=(8.0, 14.0))
        states = [row["signal"] for row in replay_features(self.path)]
        for expected in ("good", "holding", "fading", "neutral"):
            self.assertIn(expected, states)
        self.assertEqual(states[-1], "good")

    def test_empty_recording_gives_no_features(self):
        EEGRecorder(self.path).close()
        self.assertEqual(replay_features(self.path), [])

    def test_bridge_records_and_stops_cleanly(self):
        bridge = Bridge()
        bridge.recordings_dir = __import__("pathlib").Path(self.dir.name)
        path = bridge.start_recording()
        bridge.record_eeg([1.0, 2.0], [[1.0, 2.0, 3.0, 4.0, 0.0]] * 2)
        self.assertTrue(bridge.payload()["recording"]["active"])
        self.assertEqual(bridge.payload()["recording"]["samples"], 2)
        bridge.stop_recording()
        self.assertFalse(bridge.payload()["recording"]["active"])
        self.assertEqual(len(load_recording(path)[1]), 2)

    def test_replay_command_only_reads_the_recordings_folder(self):
        from pathlib import Path
        bridge = Bridge()
        bridge.recordings_dir = Path(self.dir.name)
        write_test_recording(os.path.join(self.dir.name, "good.csv"), 2.0)
        bridge.handle_command({"cmd": "replay", "name": "../../elsewhere/secret.csv"})
        self.assertFalse(bridge.replaying)                 # reduced to a file name inside the folder, which does not exist
        bridge.handle_command({"cmd": "replay", "name": "good.csv"})
        self.assertTrue(bridge.replaying)
        bridge.handle_command({"cmd": "stop_replay"})
        self.assertFalse(bridge.replaying)

    def test_live_replay_feeds_the_real_processor(self):
        import websockets
        from pathlib import Path
        write_test_recording(os.path.join(self.dir.name, "live.csv"), 3.0)
        bridge = Bridge(ws_port=18795)
        bridge.recordings_dir = Path(self.dir.name)
        self.assertTrue(bridge.start())
        try:
            self.assertTrue(bridge.start_replay(os.path.join(self.dir.name, "live.csv")))

            async def watch():
                async with websockets.connect(f"ws://127.0.0.1:{bridge.ws_port}") as ws:
                    await asyncio.sleep(2.2)
                    return json.loads(await ws.recv())
            data = asyncio.run(watch())
            self.assertTrue(data["replay"]["active"])
            self.assertTrue(data["sources"]["eeg"])
            self.assertGreater(len(bridge.eeg.sample_buffer), 100)
        finally:
            bridge.stop()


class ArtifactTests(unittest.TestCase):
    @staticmethod
    def flat(seconds=60.0, start=0.0):
        n = int(seconds * FS)
        return [start + i / FS for i in range(n)], [[0.0] * 5 for _ in range(n)]

    def run_kind(self, kind, seconds=60.0):
        stamps, rows = self.flat(seconds)
        return stamps, ArtifactInjector({kind}).process(stamps, rows)

    def test_flags(self):
        self.assertEqual(parse_artifact_flags(""), set())
        self.assertEqual(parse_artifact_flags(None), set())
        self.assertEqual(parse_artifact_flags("blink, jaw"), {"blink", "jaw"})
        self.assertEqual(parse_artifact_flags("all"), set(ARTIFACT_KINDS))
        with self.assertRaises(ValueError):
            parse_artifact_flags("blink,sneeze")

    def test_nothing_enabled_changes_nothing(self):
        stamps, rows = self.flat(5.0)
        out_stamps, out_rows = ArtifactInjector(set()).process(stamps, rows)
        self.assertEqual(out_stamps, stamps)
        self.assertEqual(out_rows, rows)

    def test_blink_is_larger_on_the_frontal_channels_and_only_during_the_event(self):
        stamps, (out_stamps, out) = self.run_kind("blink")
        peak = max(range(len(out)), key=lambda i: out[i][1])
        self.assertGreater(out[peak][1], 140.0)
        self.assertGreater(out[peak][1], 4 * out[peak][0])          # TP9 sees a fifth of it
        period, duration, offset = ARTIFACT_SCHEDULE["blink"]
        quiet = [r for s, r in zip(out_stamps, out) if artifact_active("blink", s) is None]
        self.assertTrue(all(r == [0.0] * 5 for r in quiet))
        self.assertEqual(len(out), len(stamps))                     # no samples lost

    def test_jaw_adds_noise_only_in_its_window(self):
        _, (out_stamps, out) = self.run_kind("jaw")
        inside = [r[1] for s, r in zip(out_stamps, out) if artifact_active("jaw", s) is not None]
        outside = [r[1] for s, r in zip(out_stamps, out) if artifact_active("jaw", s) is None]
        self.assertGreater(max(abs(v) for v in inside), 60.0)
        self.assertEqual(max(abs(v) for v in outside), 0.0)

    def test_railed_pins_every_channel(self):
        _, (out_stamps, out) = self.run_kind("railed")
        railed = [r for s, r in zip(out_stamps, out) if artifact_active("railed", s) is not None]
        self.assertGreater(len(railed), 400)
        self.assertTrue(all(abs(v) >= 999.0 for r in railed for v in r[:4]))

    def test_dropout_removes_samples_and_leaves_a_gap(self):
        stamps, (out_stamps, _) = self.run_kind("dropout")
        period, duration, offset = ARTIFACT_SCHEDULE["dropout"]
        self.assertLess(len(out_stamps), len(stamps))
        gaps = [b - a for a, b in zip(out_stamps, out_stamps[1:])]
        self.assertAlmostEqual(max(gaps), duration, delta=0.05)

    def test_drift_is_slow_and_bounded(self):
        _, (out_stamps, out) = self.run_kind("drift", 40.0)
        values = [r[0] for r in out]
        self.assertGreater(max(values), 70.0)
        self.assertLess(max(values), 81.0)
        self.assertLess(max(abs(b - a) for a, b in zip(values, values[1:])), 0.5)

    def test_same_seed_gives_the_same_output(self):
        stamps, rows = self.flat(30.0)
        a = ArtifactInjector({"jaw"}, seed=3).process(stamps, rows)[1]
        b = ArtifactInjector({"jaw"}, seed=3).process(stamps, rows)[1]
        self.assertEqual(a, b)

    def test_artifacts_drive_the_processor_through_hold_and_back(self):
        clock = FakeClock(0.0)
        proc = EEGProcessor(clock=clock)
        proc.last_feature_time = -math.inf
        injector = ArtifactInjector({"blink", "jaw", "railed", "dropout", "drift"})
        states = set()
        stamps = [i / FS for i in range(int(70 * FS))]
        rows = [[10 * math.sin(2 * math.pi * 10 * s)] * 4 + [0.0] for s in stamps]
        stamps, rows = injector.process(stamps, rows)
        for i, (stamp, row) in enumerate(zip(stamps, rows)):
            clock.t = stamp
            proc.add_samples([row])
            if i % 16 == 0:
                proc.update_features()
                states.add(proc.snapshot()["signal"])
        self.assertIn("good", states)
        self.assertIn("holding", states)          # the railed stretch and the dropout both leave the good state
        # every number sent to the page is finite and inside 0..1 throughout
        snap = proc.snapshot()
        for band in ("alpha", "beta", "theta", "delta"):
            self.assertTrue(0.0 <= snap[band] <= 1.0)

    def test_simulation_with_artifacts_runs_in_the_bridge(self):
        bridge = Bridge(simulate=True, sim_artifacts={"blink", "jaw"})
        self.assertEqual(bridge.payload()["sim_artifacts"], ["blink", "jaw"])
        bridge.handle_command({"cmd": "sim_artifacts", "kinds": ["railed"]})
        self.assertEqual(bridge.payload()["sim_artifacts"], ["railed"])
        bridge.handle_command({"cmd": "sim_artifacts", "kinds": ["nonsense"]})
        self.assertEqual(bridge.payload()["sim_artifacts"], ["railed"])   # unknown names are refused


class TimestampTests(unittest.TestCase):
    @staticmethod
    def sine_stamps(freq, seconds, rate, jitter=0.0, seed=2, start=300.0):
        import random
        rng = random.Random(seed)
        t, stamps = 0.0, []
        while t < seconds:
            stamps.append(start + t)
            t += (1.0 / rate) * (1.0 + jitter * (rng.random() * 2 - 1))
        rows = [[10 * math.sin(2 * math.pi * freq * (s - start))] * 4 + [0.0] for s in stamps]
        return stamps, rows

    def ratios(self, stamps, rows, **kw):
        proc = EEGProcessor(clock=FakeClock(stamps[-1]), **kw)
        proc.add_samples(rows, stamps)
        return proc, proc.calculate_band_ratios()

    def test_uneven_spacing_gives_the_same_bands_as_even_spacing(self):
        even = self.ratios(*self.sine_stamps(10.0, 3.0, 256.0))[1]
        uneven = self.ratios(*self.sine_stamps(10.0, 3.0, 256.0, jitter=0.6))[1]
        self.assertIsNotNone(uneven)
        self.assertGreater(uneven["alpha"], 0.9)
        for band in ("delta", "theta", "alpha", "beta"):
            self.assertAlmostEqual(even[band], uneven[band], delta=0.03)

    def test_the_sample_rate_is_taken_from_the_timestamps(self):
        # The same 10 Hz tone sampled at 200 Hz still lands in alpha, not shifted by an assumed 256 Hz.
        ratios = self.ratios(*self.sine_stamps(10.0, 3.0, 200.0))[1]
        self.assertIsNotNone(ratios)
        self.assertGreater(ratios["alpha"], 0.9)
        shifted = self.ratios(*self.sine_stamps(16.0, 3.0, 200.0))[1]    # 16 Hz is beta at any rate
        self.assertGreater(shifted["beta"], 0.9)

    def test_a_single_dropped_sample_does_not_end_the_window(self):
        stamps, rows = self.sine_stamps(10.0, 3.0, 256.0)
        del stamps[300], rows[300]
        proc, ratios = self.ratios(stamps, rows)
        self.assertEqual(proc.gap_count, 0)
        self.assertIsNotNone(ratios)

    def test_a_long_gap_ends_the_window_and_it_must_refill(self):
        stamps, rows = self.sine_stamps(10.0, 3.9, 256.0)
        cut = [i for i, s in enumerate(stamps) if 1.5 <= s - 300.0 < 2.0]
        for i in reversed(cut):
            del stamps[i], rows[i]
        proc, ratios = self.ratios(stamps, rows)
        self.assertEqual(proc.gap_count, 1)
        self.assertLess(len(proc.sample_buffer), int(2.2 * 256))     # only the data after the gap is kept
        self.assertIsNone(ratios)                                    # 2 s have not passed since the gap
        self.assertFalse(proc.window_ready)
        self.assertTrue(all(s > 301.9 for s in proc.time_buffer))    # nothing from before the gap
        more_stamps, more_rows = self.sine_stamps(10.0, 3.0, 256.0, start=stamps[-1] + 1 / 256.0)
        proc.add_samples(more_rows, more_stamps)
        self.assertIsNotNone(proc.calculate_band_ratios())

    def test_nothing_is_interpolated_across_a_gap(self):
        proc = EEGProcessor(clock=FakeClock(0.0), filter_enabled=False)
        proc.add_samples([[1.0, 1.0, 1.0, 1.0, 0.0]] * 5, [0.00, 0.01, 0.02, 0.03, 0.04])
        proc.add_samples([[9.0, 9.0, 9.0, 9.0, 0.0]] * 3, [1.00, 1.01, 1.02])
        self.assertEqual(list(proc.time_buffer), [1.00, 1.01, 1.02])
        self.assertEqual([r[0] for r in proc.sample_buffer], [9.0, 9.0, 9.0])

    def test_repeated_and_backwards_timestamps_are_skipped(self):
        proc = EEGProcessor(clock=FakeClock(0.0), filter_enabled=False)
        proc.add_samples([[1.0] * 4 + [0.0]] * 5, [1.000, 1.004, 1.004, 0.990, 1.008])
        self.assertEqual(list(proc.time_buffer), [1.000, 1.004, 1.008])
        self.assertEqual(proc.out_of_order, 2)

    def test_missing_timestamps_fall_back_to_the_arrival_clock(self):
        clock = FakeClock(50.0)
        proc = EEGProcessor(clock=clock, filter_enabled=False)
        proc.add_samples([[1.0] * 4 + [0.0]] * 4)
        stamps = list(proc.time_buffer)
        self.assertEqual(len(stamps), 4)
        self.assertAlmostEqual(stamps[-1], 50.0)
        self.assertAlmostEqual(stamps[1] - stamps[0], 1 / 256.0)

    def test_unusable_timestamps_fall_back_to_arrival_time(self):
        clock = FakeClock(10.0)
        proc = EEGProcessor(clock=clock, filter_enabled=False)
        for _ in range(40):                      # one repeated stamp for every sample in each 32-sample chunk
            clock.t += 32 / 256.0
            proc.add_samples([[1.0] * 4 + [0.0]] * 32, [clock.t] * 32)
        self.assertFalse(proc.use_stamps)
        self.assertEqual(proc.snapshot()["timestamps"], "arrival")
        self.assertGreater(len(proc.sample_buffer), 500)     # samples are kept again, spaced by arrival
        self.assertEqual(EEGProcessor(clock=clock).snapshot()["timestamps"], "lsl")

    def test_timestamp_report(self):
        report = timestamp_report([i / 256.0 for i in range(1000)])
        self.assertAlmostEqual(report["effective_rate_hz"], 256.0, places=3)
        self.assertEqual(report["gaps_over_limit"], 0.0)
        gappy = [i / 256.0 for i in range(500)] + [3.0 + i / 256.0 for i in range(500)]
        report = timestamp_report(gappy)
        self.assertEqual(report["gaps_over_limit"], 1.0)
        self.assertGreater(report["max_gap_s"], 1.0)
        self.assertEqual(timestamp_report([1.0])["samples"], 1.0)

    def test_replay_uses_recorded_timestamps_and_ends_the_window_at_a_gap(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "gap.csv")
            rec = EEGRecorder(path)
            for start in (0.0, 5.0):          # two 4 s stretches with a 1 s hole between them
                stamps = [start + i / 256.0 for i in range(1024)]
                rec.write(stamps, [[10 * math.sin(2 * math.pi * 10 * s)] * 4 + [0.0] for s in stamps])
            rec.close()
            out = replay_features(path)
            self.assertIn("good", [r["signal"] for r in out])
            self.assertTrue(any(r["signal"] in ("holding", "fading", "neutral") for r in out))


class FilterTests(unittest.TestCase):
    def gain_at(self, freq, fs=256.0, notch=60.0):
        f = EEGFilter(fs, notch=notch)
        n = int(fs * 12)
        out = [f.step(math.sin(2 * math.pi * freq * i / fs)) for i in range(n)]
        tail = out[n // 2:]
        return max(abs(v) for v in tail)     # input amplitude is 1

    def test_passband_is_flat_enough_for_alpha_and_beta(self):
        for freq in (4.0, 8.0, 10.0, 13.0, 20.0, 30.0):
            self.assertGreater(self.gain_at(freq), 0.9, freq)
            self.assertLess(self.gain_at(freq), 1.1, freq)

    def test_slow_drift_is_removed(self):
        self.assertLess(self.gain_at(0.2), 0.01)        # at least 40 dB down
        self.assertLess(self.gain_at(0.5), 0.12)

    def test_the_corner_is_near_one_hertz(self):
        self.assertTrue(0.6 < self.gain_at(1.0) < 0.8)  # about -3 dB

    def test_mains_at_sixty_hertz_is_notched(self):
        self.assertLess(self.gain_at(60.0), 0.02)       # at least 34 dB down
        self.assertGreater(self.gain_at(60.0, notch=None), 0.1)   # without the notch it passes far more

    def test_high_frequencies_are_removed(self):
        self.assertLess(self.gain_at(100.0), 0.06)
        self.assertTrue(0.6 < self.gain_at(45.0, notch=None) < 0.8)    # about -3 dB at the upper corner

    def test_priming_removes_the_start_up_jump_from_a_dc_offset(self):
        f = EEGFilter()
        f.prime(300.0)
        self.assertLess(max(abs(f.step(300.0)) for _ in range(256)), 1.0)
        cold = EEGFilter()
        self.assertGreater(max(abs(cold.step(300.0)) for _ in range(256)), 5.0)   # without priming there is a large start-up jump

    def test_filter_lowers_leakage_from_drift_into_delta(self):
        stamps = [i / 256.0 for i in range(1024)]
        rows = [[10 * math.sin(2 * math.pi * 10 * s) + 300 * math.sin(2 * math.pi * 0.3 * s + 1)] * 4 + [0.0] for s in stamps]
        results = {}
        for enabled in (True, False):
            proc = EEGProcessor(clock=FakeClock(stamps[-1]), filter_enabled=enabled)
            proc.add_samples(rows, stamps)
            results[enabled] = proc.calculate_band_ratios()
        self.assertGreater(results[True]["alpha"], results[False]["alpha"])
        self.assertLess(results[True]["delta"], results[False]["delta"])
        self.assertGreater(results[True]["alpha"], 0.9)


if __name__ == "__main__":
    unittest.main()

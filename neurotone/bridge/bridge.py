#!/usr/bin/env python3
"""NeuroTone bridge: Arduino USB serial + BlueMuse LSL streams -> browser WebSocket.

Reads four BlueMuse LSL streams (EEG, accelerometer, gyroscope, PPG) and the
Arduino's pots and button, and sends one JSON snapshot 20 times a second.

The bridge never interprets any signal as emotion or mental state. EEG becomes
relative band-power numbers, the accelerometer becomes head tilt and movement,
the gyroscope becomes rotation speed, and PPG becomes pulse timing.

It can run on its own (python bridge.py) or inside the desktop app, where
Bridge.start() runs it on a background thread and Bridge.stop() shuts it down.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import math
import random
import threading
import time
from collections import deque
from typing import Any

LOG = logging.getLogger("neurotone-bridge")

DEFAULT_CONTROLLER = {"pot1": 512, "pot2": 512, "button1": 0, "button2": 0, "gyro": 0.0, "gyro_bend": 0.0}

# The Arduino gyroscope: readings under ARDUINO_GYRO_DEADBAND_DPS are sensor noise at rest; ARDUINO_GYRO_FULL_DPS counts as "full speed".
ARDUINO_GYRO_DEADBAND_DPS = 8.0
ARDUINO_GYRO_FULL_DPS = 250.0

# The four LSL stream kinds BlueMuse can publish for a Muse 2.
KINDS = ("eeg", "acc", "gyro", "ppg")

ARDUINO_VIDS = (0x2341, 0x2A03)


# ---------------------------------------------------------------------------
# Serial ports
# ---------------------------------------------------------------------------

def port_infos() -> list[dict[str, Any]]:
    """All serial ports as plain dicts. pyserial is imported lazily so tests run without it."""
    from serial.tools import list_ports as serial_port_list
    infos = []
    for p in serial_port_list.comports():
        infos.append({
            "device": p.device,
            "description": p.description or "",
            "manufacturer": p.manufacturer or "",
            "product": p.product or "",
            "vid": p.vid,
        })
    return infos


STRONG_KEYWORDS = ("arduino", "nano")
WEAK_KEYWORDS = ("usb serial", "usb uart", "ch340", "cp210", "ftdi", "silicon labs")


def arduino_candidates(infos: list[dict[str, Any]], exclude: Any = ()) -> list[str]:
    """Device names that look like an Arduino. Strong matches (Arduino vendor ID or name)
    win; generic USB serial adapters are only used when there is no strong match."""
    strong, weak = [], []
    for info in infos:
        if info["device"] in exclude:
            continue
        text = f"{info.get('description', '')} {info.get('manufacturer', '')} {info.get('product', '')}".lower()
        if info.get("vid") in ARDUINO_VIDS or any(word in text for word in STRONG_KEYWORDS):
            strong.append(info["device"])
        elif any(word in text for word in WEAK_KEYWORDS):
            weak.append(info["device"])
    return strong or weak


def pick_arduino(infos: list[dict[str, Any]], exclude: Any = ()) -> str | None:
    """Return the port if exactly one looks like an Arduino; None if there are zero or several."""
    found = arduino_candidates(infos, exclude)
    return found[0] if len(found) == 1 else None


def parse_controller_line(line: bytes | str) -> dict[str, int] | None:
    """Accept pot1,pot2,button1 (three fields), the older four-field output, and the six-field
    pot1,pot2,button1,gx,gy,gz line that includes the Arduino gyroscope (degrees per second)."""
    try:
        text = line.decode("utf-8", errors="ignore").strip() if isinstance(line, bytes) else line.strip()
        parts = text.split(",")
        if len(parts) not in (3, 4, 6):
            return None
        values = [int(part.strip()) for part in parts]
        button2 = values[3] if len(values) == 4 else 0
        if not (0 <= values[0] <= 1023 and 0 <= values[1] <= 1023 and values[2] in (0, 1) and button2 in (0, 1)):
            return None
        result = {"pot1": values[0], "pot2": values[1], "button1": values[2], "button2": button2}
        if len(values) == 6:
            if any(abs(v) > 4000 for v in values[3:]):
                return None
            result.update({"gx": values[3], "gy": values[4], "gz": values[5]})
        return result
    except (ValueError, UnicodeError):
        return None


def gyro_level(gx: float, gy: float, gz: float) -> float:
    """How fast the Arduino is being turned, 0 (still) to 1 (fast), from its gyroscope in degrees per second."""
    dps = math.sqrt(gx * gx + gy * gy + gz * gz)
    return max(0.0, min(1.0, (dps - ARDUINO_GYRO_DEADBAND_DPS) / (ARDUINO_GYRO_FULL_DPS - ARDUINO_GYRO_DEADBAND_DPS)))


def gyro_bend(gx: float, gy: float, gz: float) -> float:
    """Signed turn, -1 to +1: like a pitch wheel. The axis being turned the most decides the direction,
    so twisting the Arduino one way gives plus and the other way gives minus. Zero when still."""
    rate = max((gx, gy, gz), key=abs)
    level = max(0.0, min(1.0, (abs(rate) - ARDUINO_GYRO_DEADBAND_DPS) / (ARDUINO_GYRO_FULL_DPS - ARDUINO_GYRO_DEADBAND_DPS)))
    return level if rate >= 0 else -level


# ---------------------------------------------------------------------------
# EEG
# ---------------------------------------------------------------------------

# When the EEG window is bad (no samples, or most samples have no skin contact) the last good
# values are held for HOLD_SECONDS, then faded toward 0.5 (the neutral value) over FADE_SECONDS.
# When the signal is good again the values come back over RECOVER_SECONDS.
HOLD_SECONDS = 1.0
FADE_SECONDS = 3.0
RECOVER_SECONDS = 1.5
STALE_SECONDS = 1.0     # no good sample for this long makes the window bad
SOURCE_TIMEOUT = 2.0    # no sample of any kind for this long means the EEG stream is not arriving


# Timing and filtering. The sample rate is the Muse 2 nominal rate; it has not been checked against
# a real BlueMuse stream. Sample times come from the LSL timestamps, so the window and the frequency
# axis do not depend on it, but the filter cutoffs below are designed for it.
EEG_SAMPLE_RATE = 256.0
WINDOW_SECONDS = 2.0       # length of the analysis window
MAX_GAP_SECONDS = 0.1      # a longer gap between good samples ends the window: nothing is interpolated across it
BANDPASS_LOW_HZ = 1.0
BANDPASS_HIGH_HZ = 45.0
NOTCH_HZ = 60.0
NOTCH_Q = 30.0


class Biquad:
    """One second-order filter section (direct form II transposed)."""

    def __init__(self, b0: float, b1: float, b2: float, a1: float, a2: float) -> None:
        self.b0, self.b1, self.b2, self.a1, self.a2 = b0, b1, b2, a1, a2
        self.z1 = 0.0
        self.z2 = 0.0

    def step(self, x: float) -> float:
        y = self.b0 * x + self.z1
        self.z1 = self.b1 * x - self.a1 * y + self.z2
        self.z2 = self.b2 * x - self.a2 * y
        return y


def _biquad(kind: str, fs: float, fc: float, q: float) -> Biquad:
    """Audio-EQ-cookbook design: kind is lowpass, highpass or notch."""
    w0 = 2.0 * math.pi * fc / fs
    cos_w, alpha = math.cos(w0), math.sin(w0) / (2.0 * q)
    if kind == "lowpass":
        b0, b1, b2 = (1 - cos_w) / 2, 1 - cos_w, (1 - cos_w) / 2
    elif kind == "highpass":
        b0, b1, b2 = (1 + cos_w) / 2, -(1 + cos_w), (1 + cos_w) / 2
    elif kind == "notch":
        b0, b1, b2 = 1.0, -2.0 * cos_w, 1.0
    else:
        raise ValueError(kind)
    a0 = 1 + alpha
    return Biquad(b0 / a0, b1 / a0, b2 / a0, -2.0 * cos_w / a0, (1 - alpha) / a0)


# Q values of the two sections of a 4th-order Butterworth filter.
BUTTERWORTH_4_Q = (0.5412, 1.3066)


class EEGFilter:
    """Streaming filter for one EEG channel: 1 to 45 Hz bandpass (4th-order Butterworth high and low
    pass) and a 60 Hz notch. Samples are assumed to be evenly spaced; the processor resets the filter
    after any gap, so it never runs across one."""

    def __init__(self, fs: float = EEG_SAMPLE_RATE, low: float = BANDPASS_LOW_HZ, high: float = BANDPASS_HIGH_HZ,
                 notch: float | None = NOTCH_HZ) -> None:
        self.fs = fs
        self.sections = [_biquad("highpass", fs, low, q) for q in BUTTERWORTH_4_Q]
        self.sections += [_biquad("lowpass", fs, high, q) for q in BUTTERWORTH_4_Q]
        if notch:
            self.sections.append(_biquad("notch", fs, notch, NOTCH_Q))

    def step(self, x: float) -> float:
        for section in self.sections:
            x = section.step(x)
        return x

    def prime(self, x0: float, seconds: float = 3.0) -> None:
        """Settle the filter on a constant input, so the first samples after a start or a gap do not
        carry the start-up transient of a signal that sits far from zero."""
        for _ in range(int(seconds * self.fs)):
            self.step(x0)


def timestamp_report(stamps: list[float]) -> dict[str, float]:
    """Plain numbers about sample timing, to check a real recording against the 256 Hz assumption."""
    clean = [s for s in stamps if math.isfinite(s)]
    if len(clean) < 3:
        return {"samples": float(len(clean))}
    diffs = sorted(b - a for a, b in zip(clean, clean[1:]))
    median = diffs[len(diffs) // 2]
    return {
        "samples": float(len(clean)),
        "duration_s": clean[-1] - clean[0],
        "effective_rate_hz": (len(clean) - 1) / (clean[-1] - clean[0]) if clean[-1] > clean[0] else math.nan,
        "median_step_s": median,
        "median_rate_hz": 1.0 / median if median > 0 else math.nan,
        "max_gap_s": diffs[-1],
        "gaps_over_limit": float(sum(1 for d in diffs if d > MAX_GAP_SECONDS)),
        "out_of_order_or_repeated": float(sum(1 for d in diffs if d <= 0)),
    }


class EEGProcessor:
    """Rolling 2-second EEG FFT band ratios and 5-second baseline calibration."""

    def __init__(self, clock: Any = time.monotonic, filter_enabled: bool = True) -> None:
        import numpy as np
        self.np = np
        self.filter_enabled = filter_enabled
        self.clock = clock                 # replaceable, so tests can control time
        self.last_rx_time = -math.inf      # last sample of any kind (good or bad)
        self.last_good_time = -math.inf    # last sample that passed the bad-sample check
        self.bad_since: float | None = None
        self.gain = 0.0                    # 0 = neutral output, 1 = full output
        self.last_gain_time = clock()
        self.window_bad = True
        self.signal = "neutral"            # "good", "recovering", "holding", "fading" or "neutral"
        self.sample_buffer: deque[list[float]] = deque(maxlen=1024)   # filtered rows, up to 4 s
        self.time_buffer: deque[float] = deque(maxlen=1024)           # the LSL timestamp of each row
        self.filters: list[EEGFilter] | None = None
        self.last_stamp: float | None = None   # timestamp of the last good sample
        self.window_ready = False              # False until a full window has been analysed since the last gap
        self.gap_count = 0
        self.out_of_order = 0
        self.stamp_total = 0
        self.use_stamps = True   # set False if the LSL timestamps turn out to be unusable (see add_samples)
        self.recent_bad: deque[bool] = deque(maxlen=256)
        self.last_feature_time = 0.0
        self.feature_update_interval = 0.15
        self.baseline: dict[str, float] | None = None
        self.calibration_values: dict[str, list[float]] = {"alpha": [], "beta": [], "theta": [], "delta": []}
        self.calibrating = False
        self.calibration_start = 0.0
        self.calibration_duration = 5.0
        self.last_raw = {"alpha": 0.0, "beta": 0.0, "theta": 0.0, "delta": 0.0}
        self.normalized = {"alpha": 0.5, "beta": 0.5, "theta": 0.5, "delta": 0.5}
        self.status = "EEG waiting"
        self.connected = False
        self.stream_name = ""

    def reset(self) -> None:
        self.clear_window()
        self.out_of_order = 0
        self.stamp_total = 0
        self.use_stamps = True
        self.gap_count = 0
        self.recent_bad.clear()
        self.baseline = None
        self.calibrating = False
        self.normalized = {"alpha": 0.5, "beta": 0.5, "theta": 0.5, "delta": 0.5}
        self.last_rx_time = -math.inf
        self.last_good_time = -math.inf
        self.bad_since = None
        self.gain = 0.0
        self.last_gain_time = self.clock()
        self.window_bad = True
        self.signal = "neutral"

    def clear_window(self) -> None:
        """Forget the buffered samples and the filter state: used after a gap and on reset."""
        self.sample_buffer.clear()
        self.time_buffer.clear()
        self.filters = None
        self.last_stamp = None
        self.window_ready = False

    def receiving(self) -> bool:
        """True while EEG samples (good or bad) are still arriving."""
        return self.clock() - self.last_rx_time <= SOURCE_TIMEOUT

    def begin_calibration(self) -> None:
        self.calibration_values = {"alpha": [], "beta": [], "theta": [], "delta": []}
        self.calibrating = True
        self.calibration_start = self.clock()
        self.status = "Calibrating baseline: keep still for 5 seconds"

    def add_samples(self, chunk: list[list[float]], timestamps: list[float] | None = None) -> None:
        """Take a chunk of EEG rows. `timestamps` are the LSL sample times. Where one is missing the
        sample is placed at the arrival clock, spaced back from it at the nominal rate."""
        n = len(chunk)
        for index, sample in enumerate(chunk):
            if len(sample) >= 4:
                try:
                    # Muse 2 EEG electrodes are the first four channels; AUX is excluded.
                    row = [float(sample[i]) for i in range(4)]
                except (ValueError, TypeError, OverflowError):
                    continue
                stamp = timestamps[index] if timestamps is not None and index < len(timestamps) else None
                if not self.use_stamps or stamp is None or not math.isfinite(stamp):
                    stamp = self.clock() - (n - 1 - index) / EEG_SAMPLE_RATE
                # BlueMuse sends NaN, or values pinned at +/-1000 uV, when an electrode has no skin contact.
                # One NaN would poison the whole FFT window, so such rows are dropped and counted.
                bad = any(not math.isfinite(v) or abs(v) >= 999.0 for v in row)
                now = self.clock()
                self.last_rx_time = now
                self.recent_bad.append(bad)
                if bad:
                    continue
                self.stamp_total += 1
                if self.last_stamp is not None:
                    if stamp <= self.last_stamp:
                        self.out_of_order += 1     # repeated or backwards timestamp: skip the sample
                        if self.use_stamps and self.out_of_order >= 50 and self.out_of_order > 0.2 * self.stamp_total:
                            # So many repeated or backwards timestamps that the stream's stamps cannot be
                            # trusted (for example, one stamp per chunk). Fall back to arrival time.
                            LOG.warning("EEG timestamps are repeating or going backwards; using arrival time instead")
                            self.use_stamps = False
                            self.clear_window()
                        continue
                    if stamp - self.last_stamp > MAX_GAP_SECONDS:
                        self.gap_count += 1
                        self.clear_window()        # never analyse across a gap
                self.last_good_time = now
                self.last_stamp = stamp
                if self.filter_enabled:
                    if self.filters is None:
                        self.filters = [EEGFilter() for _ in range(4)]
                        for f, v in zip(self.filters, row):
                            f.prime(v)
                    row = [f.step(v) for f, v in zip(self.filters, row)]
                self.sample_buffer.append(row)
                self.time_buffer.append(stamp)

    def poor_contact(self) -> bool:
        return len(self.recent_bad) >= 64 and sum(self.recent_bad) / len(self.recent_bad) > 0.5

    def stale(self, now: float) -> bool:
        return now - self.last_good_time > STALE_SECONDS

    def update_gain(self, now: float) -> None:
        """Hold the last good values while the window is bad, then fade to neutral; ramp back when good."""
        dt = max(0.0, now - self.last_gain_time)
        self.last_gain_time = now
        self.window_bad = self.poor_contact() or self.stale(now)
        if self.window_bad:
            if self.bad_since is None:
                self.bad_since = now
            held_for = now - self.bad_since
            if held_for > HOLD_SECONDS:
                self.gain = max(0.0, self.gain - dt / FADE_SECONDS)
            self.signal = "neutral" if self.gain <= 0.0 else ("fading" if held_for > HOLD_SECONDS else "holding")
        elif not self.window_ready:
            # Samples are fine but the window is still refilling after a gap or a start: keep the
            # output where it is until there is a new reading.
            self.bad_since = None
            self.signal = "neutral" if self.gain <= 0.0 else "holding"
        else:
            self.bad_since = None
            self.gain = min(1.0, self.gain + dt / RECOVER_SECONDS)
            self.signal = "good" if self.gain >= 1.0 else "recovering"

    def calculate_band_ratios(self) -> dict[str, float] | None:
        np = self.np
        if len(self.time_buffer) < 64:
            return None
        stamps = np.asarray(self.time_buffer, dtype=float)
        end = stamps[-1]
        start = end - WINDOW_SECONDS
        if stamps[0] > start + 0.05:       # the buffer does not yet cover a full window
            return None
        keep = stamps >= start - 0.05
        stamps = stamps[keep]
        rows = np.asarray(self.sample_buffer, dtype=float)[keep]
        # Samples are not assumed to be evenly spaced: put the window on an even grid by interpolation.
        # Gaps longer than MAX_GAP_SECONDS never reach this point, they end the window.
        count = int(round(WINDOW_SECONDS * EEG_SAMPLE_RATE))
        grid = start + np.arange(count) / EEG_SAMPLE_RATE
        data = np.stack([np.interp(grid, stamps, rows[:, c]) for c in range(rows.shape[1])], axis=1)  # samples x channels
        data = data - np.mean(data, axis=0, keepdims=True)
        window = np.hanning(data.shape[0])[:, None]
        spectrum = np.mean(np.abs(np.fft.rfft(data * window, axis=0)) ** 2, axis=1)
        freqs = np.fft.rfftfreq(data.shape[0], d=1.0 / EEG_SAMPLE_RATE)
        total_mask = (freqs >= 1.0) & (freqs <= 30.0)
        total = float(np.sum(spectrum[total_mask]))
        if not math.isfinite(total) or total <= 1e-12:
            return None
        ranges = {"delta": (1.0, 4.0), "theta": (4.0, 8.0), "alpha": (8.0, 13.0), "beta": (13.0, 30.0)}
        ratios: dict[str, float] = {}
        for band, (lo, hi) in ranges.items():
            mask = (freqs >= lo) & (freqs < hi)
            ratios[band] = float(np.sum(spectrum[mask]) / total)
        return ratios

    @staticmethod
    def clamp01(value: float) -> float:
        return max(0.0, min(1.0, float(value)))

    def update_features(self) -> None:
        now = self.clock()
        self.update_gain(now)
        if now - self.last_feature_time < self.feature_update_interval:
            return
        self.last_feature_time = now
        if self.window_bad:
            # Hold: leave the smoothed values as they are. Calibration restarts when the signal returns.
            if self.calibrating:
                self.calibration_values = {band: [] for band in self.calibration_values}
                self.calibration_start = now
            if self.stale(now):
                self.status = "No EEG samples arriving. Check BlueMuse and the headband."
            else:
                self.status = "No EEG reading: the electrodes are not touching skin. Adjust the headband."
            return
        ratios = self.calculate_band_ratios()
        if ratios is None:
            return
        self.last_raw = ratios
        self.window_ready = True

        if self.baseline is None and not self.calibrating:
            self.begin_calibration()

        if self.calibrating:
            for band in self.calibration_values:
                self.calibration_values[band].append(ratios[band])
            elapsed = now - self.calibration_start
            self.status = f"Calibrating baseline: {max(0.0, self.calibration_duration - elapsed):.1f}s"
            if elapsed >= self.calibration_duration:
                self.baseline = {
                    band: float(sum(values) / len(values)) if values else ratios[band]
                    for band, values in self.calibration_values.items()
                }
                self.calibrating = False
                self.status = "EEG connected, baseline ready"

        if self.baseline:
            scales = {"alpha": 0.10, "beta": 0.09, "theta": 0.09, "delta": 0.09}
            target = {band: self.clamp01(0.5 + (ratios[band] - self.baseline[band]) / scales[band]) for band in ratios}
        else:
            target = {
                "alpha": self.clamp01((ratios["alpha"] - 0.03) / 0.35),
                "beta": self.clamp01((ratios["beta"] - 0.02) / 0.35),
                "theta": self.clamp01((ratios["theta"] - 0.02) / 0.35),
                "delta": self.clamp01((ratios["delta"] - 0.02) / 0.35),
            }
        for band, value in target.items():
            self.normalized[band] += 0.22 * (value - self.normalized[band])

        if not self.calibrating:
            self.status = "EEG connected, baseline ready" if self.baseline else "EEG connected"

    def snapshot(self) -> dict[str, Any]:
        progress = 0.0
        if self.calibrating:
            progress = self.clamp01((self.clock() - self.calibration_start) / self.calibration_duration)
        elif self.baseline:
            progress = 1.0
        faded = {band: 0.5 + (value - 0.5) * self.gain for band, value in self.normalized.items()}
        return {
            "connected": self.connected,
            "status": self.status,
            "stream_name": self.stream_name,
            "timestamps": "lsl" if self.use_stamps else "arrival",
            "signal": self.signal,        # good, recovering, holding, fading or neutral
            "gain": round(self.gain, 3),  # how much of the EEG value is passed on, 0 to 1
            **faded,
            "raw_alpha": self.last_raw["alpha"],
            "raw_beta": self.last_raw["beta"],
            "raw_theta": self.last_raw["theta"],
            "raw_delta": self.last_raw["delta"],
            "calibrating": self.calibrating,
            "calibration_progress": progress,
        }


# ---------------------------------------------------------------------------
# EEG recording and replay
# ---------------------------------------------------------------------------

RECORDING_MAGIC = "# neurotone-eeg-recording v1"


class EEGRecorder:
    """Writes every EEG sample, bad ones included, with its LSL timestamp, as CSV.

    Lines starting with # are metadata. Then a header line, then one line per sample:
    timestamp,ch0,ch1,ch2,ch3,... Values are written exactly as received, so a replay sees
    the same NaN and railed samples the live bridge saw.
    """

    def __init__(self, path: Any, meta: dict[str, Any] | None = None) -> None:
        from pathlib import Path
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.meta = dict(meta or {})
        self.samples = 0
        self._file: Any = open(self.path, "w", encoding="utf-8", newline="\n")
        self._header_written = False
        self._file.write(RECORDING_MAGIC + "\n")
        self._file.write(f"# started={time.strftime('%Y-%m-%dT%H:%M:%S')}\n")
        for key, value in self.meta.items():
            self._file.write(f"# {key}={value}\n")

    def write(self, timestamps: list[float] | None, chunk: list[list[float]]) -> None:
        if self._file is None or not chunk:
            return
        if not self._header_written:
            names = ",".join(f"ch{i}" for i in range(len(chunk[0])))
            self._file.write(f"timestamp,{names}\n")
            self._header_written = True
        for i, row in enumerate(chunk):
            stamp = timestamps[i] if timestamps is not None and i < len(timestamps) else math.nan
            self._file.write(repr(float(stamp)) + "," + ",".join(repr(float(v)) for v in row) + "\n")
        self.samples += len(chunk)
        self._file.flush()

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None


def load_recording(path: Any) -> tuple[dict[str, str], list[float], list[list[float]]]:
    """Read a recording: (metadata, timestamps, rows). Raises ValueError if it is not one."""
    meta: dict[str, str] = {}
    stamps: list[float] = []
    rows: list[list[float]] = []
    with open(path, encoding="utf-8") as handle:
        first = handle.readline().strip()
        if first != RECORDING_MAGIC:
            raise ValueError("not a NeuroTone EEG recording")
        for line in handle:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                key, _, value = line[1:].strip().partition("=")
                meta[key.strip()] = value.strip()
                continue
            if line.startswith("timestamp"):
                continue
            values = [float(part) for part in line.split(",")]
            stamps.append(values[0])
            rows.append(values[1:])
    return meta, stamps, rows


def replay_features(path: Any, step: float = 0.15) -> list[dict[str, Any]]:
    """Run a recording through a fresh EEGProcessor as fast as possible, using the recorded
    timestamps as the clock. Returns one feature snapshot per `step` seconds of recorded time.
    This is how a code change is tested against a real session without the headset."""
    _, stamps, rows = load_recording(path)
    if not stamps:
        return []
    now = [stamps[0]]
    processor = EEGProcessor(clock=lambda: now[0])
    processor.last_feature_time = -math.inf
    snapshots: list[dict[str, Any]] = []
    next_due = stamps[0]
    for stamp, row in zip(stamps, rows):
        if math.isfinite(stamp):
            now[0] = stamp
        processor.add_samples([row], [stamp])
        if now[0] >= next_due:
            processor.update_features()
            snapshots.append({"t": now[0], **processor.snapshot()})
            next_due = now[0] + step
    return snapshots


# ---------------------------------------------------------------------------
# Simulated artifacts
# ---------------------------------------------------------------------------

# (period in seconds, duration in seconds, offset in seconds). Events are placed by sample
# timestamp, so a run is repeatable, and the kinds are offset so they do not overlap.
ARTIFACT_SCHEDULE = {
    "blink": (5.0, 0.35, 2.0),
    "jaw": (11.0, 1.0, 5.0),
    "railed": (23.0, 2.5, 14.0),
    "dropout": (31.0, 1.5, 21.0),
}
ARTIFACT_KINDS = ("blink", "jaw", "railed", "dropout", "drift")
# Channel order assumed by the simulator only: TP9, AF7, AF8, TP10 (Muse 2). The real order is
# not checked here. Frontal channels get the large eye and jaw artifacts.
SIM_FRONTAL = (1, 2)


def parse_artifact_flags(text: str | None) -> set[str]:
    """'blink,jaw' or 'all' -> a set of kinds. Unknown names raise ValueError."""
    if not text:
        return set()
    names = {part.strip().lower() for part in text.split(",") if part.strip()}
    if "all" in names:
        return set(ARTIFACT_KINDS)
    unknown = names - set(ARTIFACT_KINDS)
    if unknown:
        raise ValueError(f"unknown artifact kind(s): {', '.join(sorted(unknown))}. Choose from {', '.join(ARTIFACT_KINDS)} or all.")
    return names


def artifact_active(kind: str, stamp: float) -> float | None:
    """Position 0..1 through the current event of this kind at time `stamp`, or None if none is running."""
    period, duration, offset = ARTIFACT_SCHEDULE[kind]
    phase = (stamp - offset) % period
    return phase / duration if stamp >= offset and phase < duration else None


class ArtifactInjector:
    """Adds blinks, jaw bursts, railed samples, dropouts and slow drift to simulated EEG rows.

    blink    a 0.35 s smooth bump, about 150 uV on the frontal channels, a fifth of that elsewhere
    jaw      1 s of broadband noise, about 40 uV on the frontal channels, 15 uV elsewhere
    railed   2.5 s with every channel pinned at +1000 or -1000 uV, as BlueMuse reports a lifted electrode
    dropout  1.5 s with no samples at all
    drift    a slow 0.05 Hz wander of about 80 uV on every channel, all the time
    """

    def __init__(self, enabled: Any = (), seed: int | None = 1) -> None:
        self.enabled = set(enabled)
        self.rng = random.Random(seed)

    def process(self, stamps: list[float], rows: list[list[float]]) -> tuple[list[float], list[list[float]]]:
        if not self.enabled:
            return stamps, rows
        out_stamps: list[float] = []
        out_rows: list[list[float]] = []
        for stamp, row in zip(stamps, rows):
            if "dropout" in self.enabled and artifact_active("dropout", stamp) is not None:
                continue
            row = list(row)
            if "drift" in self.enabled:
                wander = 80.0 * math.sin(2 * math.pi * 0.05 * stamp)
                row = [v + wander for v in row[:4]] + row[4:]
            pos = artifact_active("blink", stamp) if "blink" in self.enabled else None
            if pos is not None:
                bump = 150.0 * math.sin(math.pi * pos) ** 2
                for c in range(4):
                    row[c] += bump if c in SIM_FRONTAL else bump * 0.2
            if "jaw" in self.enabled and artifact_active("jaw", stamp) is not None:
                for c in range(4):
                    row[c] += self.rng.gauss(0, 40.0 if c in SIM_FRONTAL else 15.0)
            if "railed" in self.enabled and artifact_active("railed", stamp) is not None:
                rail = 1000.0 if self.rng.random() < 0.5 else -1000.0
                row = [rail] * 4 + row[4:]
            out_stamps.append(stamp)
            out_rows.append(row)
        return out_stamps, out_rows


# ---------------------------------------------------------------------------
# Accelerometer and gyroscope
# ---------------------------------------------------------------------------

# Muse axis orientation has not been checked against a real headset. If a nod
# shows up as roll (or tilts the wrong way), flip these two lines.
PITCH_SIGN = 1.0
ROLL_SIGN = 1.0
TILT_RANGE_DEG = 35.0      # tilt from the neutral pose that maps to the ends of 0..1
GYRO_DEADZONE_DPS = 6.0    # ignore resting sensor noise
GYRO_FULL_DPS = 120.0      # rotation speed that maps to 1.0


def tilt_degrees(gx: float, gy: float, gz: float) -> tuple[float, float]:
    """Pitch and roll in degrees from a gravity vector."""
    pitch = math.degrees(math.atan2(-gx, math.sqrt(gy * gy + gz * gz)))
    roll = math.degrees(math.atan2(gy, gz))
    return PITCH_SIGN * pitch, ROLL_SIGN * roll


def wrap_degrees(angle: float) -> float:
    return (angle + 180.0) % 360.0 - 180.0


class MotionProcessor:
    """Head tilt and movement from the accelerometer, rotation speed from the gyroscope."""

    def __init__(self) -> None:
        self.gravity = [0.0, 0.0, 1.0]
        self.have_accel = False
        self.neutral_pitch = 0.0
        self.neutral_roll = 0.0
        self.pitch_deg = 0.0
        self.roll_deg = 0.0
        self.energy = 0.0   # 0..1 smoothed movement
        self.gyro = 0.0     # 0..1 smoothed rotation speed

    def reset(self) -> None:
        self.have_accel = False
        self.energy = 0.0
        self.gyro = 0.0

    def add_accel(self, chunk: list[list[float]]) -> None:
        for sample in chunk:
            if len(sample) < 3:
                continue
            try:
                a = [float(sample[0]), float(sample[1]), float(sample[2])]
            except (ValueError, TypeError):
                continue
            mag = math.sqrt(sum(v * v for v in a))
            if not math.isfinite(mag):
                continue
            if mag > 3.0:  # some feeds report m/s^2 instead of g
                a = [v / 9.81 for v in a]
            if not self.have_accel:
                self.gravity = a[:]
                self.have_accel = True
            # Slow low-pass keeps the gravity direction; what is left is movement.
            self.gravity = [g + 0.04 * (v - g) for g, v in zip(self.gravity, a)]
            moving = math.sqrt(sum((v - g) ** 2 for v, g in zip(a, self.gravity)))
            self.energy += 0.06 * (min(1.0, moving / 0.25) - self.energy)
            self.pitch_deg, self.roll_deg = tilt_degrees(*self.gravity)

    def add_gyro(self, chunk: list[list[float]]) -> None:
        for sample in chunk:
            if len(sample) < 3:
                continue
            try:
                speed = math.sqrt(sum(float(sample[i]) ** 2 for i in range(3)))
            except (ValueError, TypeError):
                continue
            if not math.isfinite(speed):
                continue
            target = max(0.0, min(1.0, (speed - GYRO_DEADZONE_DPS) / GYRO_FULL_DPS))
            self.gyro += 0.08 * (target - self.gyro)

    def zero_pose(self) -> None:
        """Treat the current head position as level."""
        self.neutral_pitch = self.pitch_deg
        self.neutral_roll = self.roll_deg

    def snapshot(self) -> dict[str, Any]:
        def norm(angle: float, neutral: float) -> float:
            return max(0.0, min(1.0, 0.5 + wrap_degrees(angle - neutral) / (2.0 * TILT_RANGE_DEG)))
        return {
            "pitch": norm(self.pitch_deg, self.neutral_pitch),
            "roll": norm(self.roll_deg, self.neutral_roll),
            "pitch_deg": wrap_degrees(self.pitch_deg - self.neutral_pitch),
            "roll_deg": wrap_degrees(self.roll_deg - self.neutral_roll),
            "energy": self.energy,
            "gyro": self.gyro,
        }


# ---------------------------------------------------------------------------
# PPG (pulse timing)
# ---------------------------------------------------------------------------

def find_peaks(x: Any, min_distance: int) -> list[int]:
    """Indices of local maxima above half a standard deviation, at least min_distance apart."""
    import numpy as np
    x = np.asarray(x, dtype=float)
    if x.size < 3:
        return []
    threshold = 0.5 * float(np.std(x))
    peaks: list[int] = []
    for i in range(1, x.size - 1):
        if x[i] > threshold and x[i] > x[i - 1] and x[i] >= x[i + 1]:
            if peaks and i - peaks[-1] < min_distance:
                if x[i] > x[peaks[-1]]:
                    peaks[-1] = i
            else:
                peaks.append(i)
    return peaks


class PulseProcessor:
    """Heartbeat timing from the Muse PPG light sensor. Gives beats per minute and a beat counter."""

    def __init__(self, fs: float = 64.0) -> None:
        import numpy as np
        self.np = np
        self.fs = fs
        self.buffer: deque[float] = deque(maxlen=int(fs * 12))
        self.total = 0
        self.beats = 0
        self.last_peak = -10 ** 9
        self.intervals: deque[float] = deque(maxlen=6)
        self.bpm: float | None = None
        self.last_update = 0.0

    def reset(self) -> None:
        self.buffer.clear()
        self.total = 0
        self.last_peak = -10 ** 9
        self.intervals.clear()
        self.bpm = None

    def add_samples(self, chunk: list[list[float]]) -> None:
        for sample in chunk:
            if len(sample) < 2:
                continue
            try:
                self.buffer.append(float(sample[1]))  # channel 2 is infrared
            except (ValueError, TypeError):
                continue
            self.total += 1

    def _peaks(self, x: Any) -> list[int]:
        np = self.np
        window = max(3, int(self.fs * 0.75))
        baseline = np.convolve(x, np.ones(window) / window, mode="same")
        detrended = x - baseline
        smooth = max(2, int(self.fs * 0.08))
        detrended = np.convolve(detrended, np.ones(smooth) / smooth, mode="same")
        edge = window // 2
        detrended = detrended[edge:-edge] if detrended.size > 2 * edge + 3 else detrended
        offset = edge if detrended.size > 0 else 0
        best: list[int] = []
        best_cv = None
        for sign in (1.0, -1.0):  # PPG can be inverted depending on the sensor
            peaks = find_peaks(sign * detrended, int(self.fs * 0.33))
            if len(peaks) < 3:
                continue
            gaps = np.diff(peaks)
            cv = float(np.std(gaps) / np.mean(gaps))
            if best_cv is None or cv < best_cv:
                best, best_cv = peaks, cv
        return [p + offset for p in best]

    def update(self) -> None:
        now = time.monotonic()
        if now - self.last_update < 0.25:
            return
        self.last_update = now
        if len(self.buffer) < self.fs * 4:
            return
        x = self.np.asarray(self.buffer, dtype=float)
        start = self.total - x.size
        for p in self._peaks(x):
            absolute = start + p
            if absolute <= self.last_peak + int(self.fs * 0.3):
                continue
            if self.last_peak > 0:
                interval = (absolute - self.last_peak) / self.fs
                if 0.33 <= interval <= 1.5:
                    self.intervals.append(interval)
            self.last_peak = absolute
            self.beats += 1
        if len(self.intervals) >= 3 and (self.total - self.last_peak) < self.fs * 3:
            median = sorted(self.intervals)[len(self.intervals) // 2]
            self.bpm = 60.0 / median
        elif (self.total - self.last_peak) >= self.fs * 3:
            self.bpm = None

    def snapshot(self) -> dict[str, Any]:
        return {"bpm": self.bpm if self.bpm else 0.0, "valid": self.bpm is not None, "beat_count": self.beats}


# ---------------------------------------------------------------------------
# LSL stream classification
# ---------------------------------------------------------------------------

def classify_stream(stream_type: str, name: str) -> str | None:
    """Map a BlueMuse LSL stream to eeg / acc / gyro / ppg, or None."""
    t = (stream_type or "").lower()
    n = (name or "").lower()
    for text in (t, n):
        if "gyro" in text:
            return "gyro"
        if "accel" in text or text in ("acc",) or text.endswith(" acc"):
            return "acc"
        if "ppg" in text or "heart" in text:
            return "ppg"
    if t == "eeg" or (not t and "eeg" in n):
        return "eeg"
    return None


# ---------------------------------------------------------------------------
# The bridge
# ---------------------------------------------------------------------------

class Bridge:
    def __init__(self, serial_port: str | None = None, ws_port: int = 8765, simulate: bool = False,
                 sim_artifacts: Any = ()) -> None:
        self.serial_arg = serial_port
        self.manual_port: str | None = None
        self.ws_port = ws_port
        self.simulate = simulate
        self.injector = ArtifactInjector(sim_artifacts)   # used only in simulation mode
        self.eeg = EEGProcessor()
        self.motion = MotionProcessor()
        self.pulse = PulseProcessor()
        self.controller = DEFAULT_CONTROLLER.copy()
        self.arduino_gyro = 0.0
        self.arduino_bend = 0.0
        self.sim_pots: dict[str, int] | None = None
        self.serial_connected = False
        self.serial_port = ""
        self.serial_error = ""
        self.ports: list[dict[str, Any]] = []
        self.auto_port: str | None = None
        self.rejected: set[str] = set()  # ports that opened but never sent Arduino data
        self.inlets: dict[str, Any] = {}
        self.stream_names: dict[str, str] = {}
        self.lsl_error = ""
        self.clients: set[Any] = set()
        self.running = False
        self.error = ""
        self.loop: asyncio.AbstractEventLoop | None = None
        self.stop_event: asyncio.Event | None = None
        self.thread: threading.Thread | None = None
        self.ready = threading.Event()
        from pathlib import Path
        self.recordings_dir = Path(__file__).resolve().parent.parent / "recordings"
        self.recorder: EEGRecorder | None = None
        self.replaying = False
        self.replay_name = ""
        self.replay_error = ""
        self.replay_loop_on = True
        self.replay_data: tuple[list[float], list[list[float]]] | None = None
        self.replay_position = 0.0   # 0 to 1 through the recording

    # -- recording and replay ----------------------------------------------

    def start_recording(self, path: Any = None) -> str:
        """Start writing every EEG sample to a file. Returns the file path."""
        self.stop_recording()
        if path is None:
            path = self.recordings_dir / time.strftime("eeg_%Y%m%d_%H%M%S.csv")
        meta = {
            "source": "simulation" if self.simulate else "lsl",
            "stream_name": self.stream_names.get("eeg", ""),
            "nominal_srate": 256,
        }
        self.recorder = EEGRecorder(path, meta)
        LOG.info("Recording EEG to %s", self.recorder.path)
        return str(self.recorder.path)

    def stop_recording(self) -> None:
        if self.recorder is not None:
            LOG.info("Recording stopped: %s samples in %s", self.recorder.samples, self.recorder.path)
            self.recorder.close()
            self.recorder = None

    def record_eeg(self, timestamps: list[float] | None, chunk: list[list[float]]) -> None:
        if self.recorder is not None:
            try:
                self.recorder.write(timestamps, chunk)
            except OSError as exc:
                LOG.warning("Recording failed, stopping: %s", exc)
                self.stop_recording()

    def start_replay(self, path: Any, loop: bool = True) -> bool:
        """Feed a recording through the live EEG processor in real time, in place of the headset."""
        try:
            _, stamps, rows = load_recording(path)
        except (OSError, ValueError) as exc:
            self.replay_error = f"Could not open recording: {exc}"
            LOG.warning(self.replay_error)
            return False
        if not rows:
            self.replay_error = "The recording has no samples"
            return False
        previous = None
        fixed: list[float] = []
        for stamp in stamps:   # a sample without a timestamp follows the one before it at 256 Hz
            if not math.isfinite(stamp):
                stamp = (previous + 1.0 / 256.0) if previous is not None else 0.0
            fixed.append(stamp)
            previous = stamp
        if self.simulate:
            self.set_simulate(False)
        self.eeg.reset()
        self.replay_data = (fixed, rows)
        self.replay_name = str(path)
        self.replay_loop_on = loop
        self.replay_error = ""
        self.replay_position = 0.0
        self.replaying = True
        LOG.info("Replaying %s (%s samples)", path, len(rows))
        return True

    def stop_replay(self) -> None:
        if self.replaying:
            LOG.info("Replay stopped")
        self.replaying = False
        self.replay_data = None
        self.eeg.reset()

    async def replay_loop(self) -> None:
        while True:
            if not self.replaying or self.replay_data is None:
                await asyncio.sleep(0.1)
                continue
            stamps, rows = self.replay_data
            start = time.monotonic()
            first = stamps[0]
            i = 0
            while self.replaying and i < len(rows):
                elapsed = time.monotonic() - start
                j = i
                while j < len(rows) and stamps[j] - first <= elapsed:
                    j += 1
                if j > i:
                    self.eeg.add_samples(rows[i:j], stamps[i:j])
                    i = j
                self.eeg.update_features()
                self.replay_position = i / len(rows)
                await asyncio.sleep(0.02)
            if self.replaying and not self.replay_loop_on:
                self.stop_replay()
            elif self.replaying:
                self.eeg.reset()   # loop: start the recording again from a fresh processor

    # -- lifecycle ---------------------------------------------------------

    def start(self, timeout: float = 8.0) -> bool:
        """Run the bridge on a background thread. Returns True once the WebSocket is listening."""
        self.thread = threading.Thread(target=self._thread_main, name="neurotone-bridge", daemon=True)
        self.thread.start()
        self.ready.wait(timeout)
        return self.running

    def _thread_main(self) -> None:
        try:
            asyncio.run(self.run())
        except Exception as exc:  # pragma: no cover - last-resort guard
            LOG.exception("Bridge crashed: %s", exc)
            self.error = str(exc)
        finally:
            self.running = False
            self.ready.set()

    def stop(self, timeout: float = 6.0) -> None:
        """Close the serial port and WebSocket, then wait for the thread to finish."""
        if self.loop and self.stop_event:
            try:
                self.loop.call_soon_threadsafe(self.stop_event.set)
            except RuntimeError:
                pass
        if self.thread:
            self.thread.join(timeout)

    async def run(self) -> None:
        import websockets
        self.loop = asyncio.get_running_loop()
        self.stop_event = asyncio.Event()
        server = None
        last_error: Exception | None = None
        for port in range(self.ws_port, self.ws_port + 10):
            try:
                server = await websockets.serve(self._ws_handler, "127.0.0.1", port)
                self.ws_port = port
                break
            except OSError as exc:
                last_error = exc
        if server is None:
            self.error = f"Could not open a local WebSocket port: {last_error}"
            LOG.error(self.error)
            self.ready.set()
            return
        LOG.info("WebSocket listening at ws://127.0.0.1:%s", self.ws_port)
        self.running = True
        tasks = [asyncio.create_task(coro) for coro in (
            self._guard(self.serial_loop, "serial"),
            self._guard(self.lsl_loop, "lsl"),
            self._guard(self.sim_loop, "simulation"),
            self._guard(self.broadcast_loop, "broadcast"),
            self._guard(self.replay_loop, "replay"),
        )]
        self.ready.set()
        try:
            await self.stop_event.wait()
        finally:
            self.running = False
            self.stop_recording()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            server.close()
            await server.wait_closed()
            LOG.info("Bridge stopped")

    async def _guard(self, factory: Any, label: str) -> None:
        """Run a loop; if it fails, log it and keep the rest of the app alive."""
        try:
            await factory()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            LOG.exception("%s loop stopped: %s", label, exc)
            if label == "lsl":
                self.lsl_error = str(exc)
            elif label == "serial":
                self.serial_error = str(exc)

    # -- websocket ---------------------------------------------------------

    async def _ws_handler(self, ws: Any) -> None:
        self.clients.add(ws)
        try:
            async for message in ws:
                try:
                    self.handle_command(json.loads(message))
                except (json.JSONDecodeError, AttributeError):
                    continue
        except Exception:
            pass
        finally:
            self.clients.discard(ws)

    def handle_command(self, command: dict[str, Any]) -> None:
        cmd = command.get("cmd")
        if cmd == "calibrate":
            self.eeg.begin_calibration()
            self.motion.zero_pose()
            LOG.info("Calibration requested (EEG baseline and head neutral pose)")
        elif cmd == "simulate":
            self.set_simulate(bool(command.get("on")))
        elif cmd == "set_port":
            port = command.get("port") or None
            self.manual_port = str(port) if port else None
            LOG.info("Serial port chosen on screen: %s", self.manual_port)
        elif cmd == "sim_artifacts":
            try:
                self.injector.enabled = parse_artifact_flags(",".join(command.get("kinds", [])))
            except (ValueError, TypeError):
                pass
        elif cmd == "record":
            if command.get("on", True):
                self.start_recording()
            else:
                self.stop_recording()
        elif cmd == "replay":
            # Only files inside the recordings folder, chosen by name, can be replayed from the page.
            from pathlib import Path
            name = Path(str(command.get("name", ""))).name
            if name:
                self.start_replay(self.recordings_dir / name, bool(command.get("loop", True)))
        elif cmd == "stop_replay":
            self.stop_replay()
        elif cmd == "sim_pots" and self.simulate:
            self.sim_pots = {
                "pot1": max(0, min(1023, int(command.get("pot1", 512)))),
                "pot2": max(0, min(1023, int(command.get("pot2", 512)))),
            }

    def set_simulate(self, on: bool) -> None:
        if on == self.simulate:
            return
        self.simulate = on
        self.sim_pots = None
        if on and self.replaying:
            self.stop_replay()
        self.eeg.reset()
        self.motion.reset()
        self.pulse.reset()
        self.eeg.stream_name = "Simulated Muse" if on else self.stream_names.get("eeg", "")
        LOG.info("Simulation %s", "on" if on else "off")

    async def broadcast_loop(self) -> None:
        while True:
            payload = json.dumps(self.payload())
            for client in tuple(self.clients):
                try:
                    await client.send(payload)
                except Exception:
                    self.clients.discard(client)
            await asyncio.sleep(0.05)  # 20 Hz

    def sources(self) -> dict[str, bool]:
        sources = {kind: self.simulate or kind in self.inlets for kind in KINDS}
        # An EEG inlet that has gone quiet is not a source: no samples, no EEG.
        sources["eeg"] = self.simulate or self.replaying or ("eeg" in self.inlets and self.eeg.receiving())
        return sources

    def payload(self) -> dict[str, Any]:
        sources = self.sources()
        eeg = self.eeg.snapshot()
        eeg["connected"] = sources["eeg"]
        if self.simulate:
            if not eeg["calibrating"]:
                eeg["status"] = "Simulated EEG"
        elif not sources["eeg"]:
            eeg["status"] = "EEG waiting. Start streaming in BlueMuse."
        infos = self.ports
        picked = self.manual_port or self.serial_arg or self.auto_port
        needs_choice = (not self.serial_connected) and bool(infos) and not picked
        pulse = self.pulse.snapshot()
        pulse["connected"] = sources["ppg"]
        motion = self.motion.snapshot()
        motion["acc_connected"] = sources["acc"]
        motion["gyro_connected"] = sources["gyro"]
        return {
            "time": time.time(),
            "bridge": {"running": self.running, "error": self.error},
            "simulate": self.simulate,
            "sim_artifacts": sorted(self.injector.enabled),
            "controller": self.controller,
            "serial": {
                "connected": self.serial_connected,
                "port": self.serial_port,
                "error": self.serial_error,
                "ports": [{"device": p["device"], "description": p["description"]} for p in infos],
                "needs_choice": needs_choice,
            },
            "eeg": eeg,
            "motion": motion,
            "pulse": pulse,
            "sources": sources,
            "stream_names": self.stream_names,
            "lsl_error": self.lsl_error,
            "recording": {
                "active": self.recorder is not None,
                "path": str(self.recorder.path) if self.recorder else "",
                "samples": self.recorder.samples if self.recorder else 0,
            },
            "replay": {
                "active": self.replaying,
                "name": self.replay_name if self.replaying else "",
                "position": round(self.replay_position, 3),
                "error": self.replay_error,
            },
        }

    # -- Arduino -----------------------------------------------------------

    async def scan_ports(self) -> None:
        try:
            self.ports = await asyncio.to_thread(port_infos)
        except Exception as exc:
            LOG.debug("Port scan failed: %s", exc)
            self.ports = []
        present = {p["device"] for p in self.ports}
        self.rejected &= present  # forget a port once it disappears, so replugging retries it
        self.auto_port = pick_arduino(self.ports, self.rejected)

    async def serial_loop(self) -> None:
        try:
            import serial
        except ImportError:
            self.serial_error = "pyserial is not installed"
            return
        ser = None
        last_scan = 0.0
        last_rx = 0.0
        got_data = False
        try:
            while True:
                now = time.monotonic()
                try:
                    if ser is None:
                        if now - last_scan > 2.0:
                            await self.scan_ports()
                            last_scan = time.monotonic()
                        port = self.manual_port or self.serial_arg or self.auto_port
                        if not port:
                            self.serial_connected = False
                            self.serial_port = ""
                            await asyncio.sleep(0.5)
                            continue
                        try:
                            LOG.info("Opening Arduino serial port %s", port)
                            ser = await asyncio.to_thread(serial.Serial, port, 115200, timeout=0.25)
                            await asyncio.sleep(1.5)  # the board resets when the port opens
                            ser.reset_input_buffer()
                        except Exception as exc:
                            # A failed open never blocks the app; show it and try again.
                            self.serial_error = f"{port}: {exc}"
                            LOG.warning("Serial open failed: %s", self.serial_error)
                            ser = None
                            self.serial_connected = False
                            await asyncio.sleep(2.0)
                            continue
                        self.serial_port = port
                        self.serial_error = ""
                        last_rx = time.monotonic()
                        got_data = False
                        LOG.info("Opened %s, waiting for Arduino data", port)
                    line = await asyncio.to_thread(ser.readline)
                    parsed = parse_controller_line(line) if line else None
                    now = time.monotonic()
                    if parsed:
                        last_rx = now
                        if not got_data:
                            LOG.info("Arduino connected on %s", self.serial_port)
                        got_data = True
                        self.serial_connected = True
                        if not self.simulate:
                            self.controller.update(parsed)
                            if "gx" in parsed:
                                raw = gyro_level(parsed["gx"], parsed["gy"], parsed["gz"])
                                self.arduino_gyro += 0.35 * (raw - self.arduino_gyro)
                                self.controller["gyro"] = round(self.arduino_gyro, 3)
                                raw_bend = gyro_bend(parsed["gx"], parsed["gy"], parsed["gz"])
                                self.arduino_bend += 0.35 * (raw_bend - self.arduino_bend)
                                self.controller["gyro_bend"] = round(self.arduino_bend, 3)
                    if now - last_rx > (3.0 if got_data else 10.0):      # a freshly opened board gets 10 s to start talking
                        if (not got_data and not (self.manual_port or self.serial_arg)
                                and self.serial_port not in arduino_candidates(self.ports, ())):    # a real Arduino is never written off, only retried
                            self.rejected.add(self.serial_port)  # not an Arduino; offer the picker
                            self.auto_port = None
                        raise IOError("no data from the Arduino for 3 seconds")
                    if now - last_scan > 2.0:
                        await self.scan_ports()
                        last_scan = time.monotonic()
                        if self.serial_port not in [p["device"] for p in self.ports]:
                            raise IOError(f"{self.serial_port} is no longer present")
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    LOG.warning("Arduino disconnected: %s", exc)
                    self.serial_connected = False
                    self.serial_port = ""
                    self.serial_error = f"Arduino unplugged or not responding ({exc})"
                    if ser is not None:
                        try:
                            ser.close()
                        except Exception:
                            pass
                    ser = None
                    await asyncio.sleep(1.0)
        finally:
            if ser is not None:
                try:
                    ser.close()
                    LOG.info("Serial port released")
                except Exception:
                    pass
            self.serial_connected = False

    # -- BlueMuse (LSL) ----------------------------------------------------

    async def lsl_loop(self) -> None:
        try:
            from pylsl import StreamInlet, resolve_streams
        except Exception as exc:  # liblsl missing or broken
            self.lsl_error = f"LSL library could not load: {exc}"
            LOG.error(self.lsl_error)
            return
        last_resolve = 0.0
        try:
            while True:
                now = time.monotonic()
                missing = [k for k in KINDS if k not in self.inlets]
                if missing and now - last_resolve > 2.0 and not self.simulate:
                    last_resolve = now
                    try:
                        streams = await asyncio.to_thread(resolve_streams, 0.8)
                    except Exception as exc:
                        LOG.debug("LSL resolve error: %s", exc)
                        streams = []
                    for stream in streams:
                        kind = classify_stream(stream.type(), stream.name())
                        if kind is None or kind in self.inlets:
                            continue
                        try:
                            self.inlets[kind] = StreamInlet(stream, max_buflen=5, recover=True)
                            self.stream_names[kind] = stream.name()
                            LOG.info("Connected to %s stream: %s", kind, stream.name())
                            if kind == "eeg":
                                self.eeg.reset()
                                self.eeg.stream_name = stream.name()
                            elif kind == "ppg":
                                self.pulse.reset()
                        except Exception as exc:
                            LOG.warning("Could not open %s stream: %s", kind, exc)
                for kind, inlet in list(self.inlets.items()):
                    try:
                        chunk, stamps = inlet.pull_chunk(timeout=0.0, max_samples=128)
                    except Exception as exc:
                        LOG.warning("%s stream lost: %s", kind, exc)
                        try:
                            inlet.close_stream()
                        except Exception:
                            pass
                        self.inlets.pop(kind, None)
                        self.stream_names.pop(kind, None)
                        continue
                    if self.simulate or not chunk:
                        continue
                    if kind == "eeg":
                        self.record_eeg(stamps, chunk)   # raw, before any bad-sample check
                        if self.replaying:
                            continue                      # a replay stands in for the live EEG
                    self.feed(kind, chunk, stamps)
                if not self.simulate:
                    self.eeg.update_features()
                    self.pulse.update()
                await asyncio.sleep(0.02)
        finally:
            for inlet in self.inlets.values():
                try:
                    inlet.close_stream()
                except Exception:
                    pass
            self.inlets.clear()

    def feed(self, kind: str, chunk: list[list[float]], stamps: list[float] | None = None) -> None:
        if kind == "eeg":
            self.eeg.add_samples(chunk, stamps)
        elif kind == "acc":
            self.motion.add_accel(chunk)
        elif kind == "gyro":
            self.motion.add_gyro(chunk)
        elif kind == "ppg":
            self.pulse.add_samples(chunk)

    # -- simulation --------------------------------------------------------

    async def sim_loop(self) -> None:
        """Fake pots, EEG, motion and pulse, run through the same processors as real data."""
        t = 0.0
        last = time.monotonic()
        counts = {"eeg": 0.0, "acc": 0.0, "gyro": 0.0, "ppg": 0.0}
        rates = {"eeg": 256.0, "acc": 52.0, "gyro": 52.0, "ppg": 64.0}
        pulse_phase = 0.0
        while True:
            await asyncio.sleep(0.03)
            now = time.monotonic()
            dt = now - last
            last = now
            if not self.simulate:
                continue
            t += dt
            self.controller["gyro_bend"] = round(math.sin(t / 3.0) * max(0.0, math.sin(t / 9.0)), 3)
            self.controller["gyro"] = round(abs(self.controller["gyro_bend"]), 3)
            if self.sim_pots is None:
                self.controller["pot1"] = int(512 + 480 * math.sin(t / 7.0))
                self.controller["pot2"] = int(512 + 480 * math.sin(t / 11.0 + 1.0))
            else:
                self.controller.update(self.sim_pots)
            for kind in KINDS:
                counts[kind] += dt * rates[kind]
            n = int(counts["eeg"]); counts["eeg"] -= n
            alpha_amp = 6 * (1 + 0.35 * math.sin(2 * math.pi * t / 17))
            beta_amp = 4 * (1 + 0.35 * math.sin(2 * math.pi * t / 23 + 1))
            chunk = []
            for i in range(n):
                ts = t - (n - i) / 256.0
                base = (alpha_amp * math.sin(2 * math.pi * 10 * ts)
                        + beta_amp * math.sin(2 * math.pi * 20 * ts)
                        + 4 * math.sin(2 * math.pi * 6 * ts)
                        + 4 * math.sin(2 * math.pi * 2.5 * ts))
                chunk.append([base * s + random.gauss(0, 2) for s in (1.0, 0.8, 1.1, 0.9)] + [0.0])
            stamps, chunk = self.injector.process([t - (n - i) / 256.0 for i in range(n)], chunk)
            self.record_eeg(stamps, chunk)
            self.eeg.add_samples(chunk, stamps)
            self.eeg.update_features()
            n = int(counts["acc"]); counts["acc"] -= n
            pitch = math.radians(18 * math.sin(2 * math.pi * t / 11))
            roll = math.radians(22 * math.sin(2 * math.pi * t / 7))
            shake = 0.15 * max(0.0, math.sin(2 * math.pi * t / 13)) ** 2
            self.motion.add_accel([[
                -math.sin(pitch) + random.gauss(0, 0.01 + shake),
                math.sin(roll) * math.cos(pitch) + random.gauss(0, 0.01 + shake),
                math.cos(roll) * math.cos(pitch) + random.gauss(0, 0.01 + shake),
            ] for _ in range(n)])
            n = int(counts["gyro"]); counts["gyro"] -= n
            spin = 15 + 50 * max(0.0, math.sin(2 * math.pi * t / 9))
            self.motion.add_gyro([[spin, random.gauss(0, 3), random.gauss(0, 3)] for _ in range(n)])
            n = int(counts["ppg"]); counts["ppg"] -= n
            bpm = 68 + 8 * math.sin(2 * math.pi * t / 30)
            ppg = []
            for _ in range(n):
                pulse_phase += (bpm / 60.0) / 64.0
                wave = max(0.0, math.sin(2 * math.pi * pulse_phase)) ** 3
                ppg.append([0.0, 1000 * wave + random.gauss(0, 15) + 30 * math.sin(t / 3), 0.0])
            self.pulse.add_samples(ppg)
            self.pulse.update()


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Bridge Arduino serial and BlueMuse LSL to the NeuroTone page")
    parser.add_argument("--serial", help="Arduino serial port, e.g. COM3. If omitted, it is detected.")
    parser.add_argument("--ws-port", type=int, default=8765, help="Local WebSocket port (default 8765)")
    parser.add_argument("--simulate", action="store_true", help="Feed fake pot, EEG, motion and pulse data")
    parser.add_argument("--list-ports", action="store_true", help="List serial ports and exit")
    parser.add_argument("--sim-artifacts", metavar="LIST", default="",
                        help="With --simulate, inject artifacts: any of blink,jaw,railed,dropout,drift, or all")
    parser.add_argument("--record", nargs="?", const="auto", metavar="FILE",
                        help="Record every EEG sample with its LSL timestamp (default file: recordings/eeg_<date>.csv)")
    parser.add_argument("--replay", metavar="FILE", help="Feed a recording through the live EEG processor instead of the headset")
    parser.add_argument("--check-recording", metavar="FILE",
                        help="Print timing figures for a recording (rate, gaps, repeated timestamps) and exit")
    parser.add_argument("--replay-features", metavar="FILE",
                        help="Run a recording through the EEG processor as fast as possible, print a feature table (CSV) and exit")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.list_ports:
        try:
            infos = port_infos()
            if not infos:
                print("No serial ports detected.")
            for p in infos:
                print(f"{p['device']}: {p['description']} [{p['manufacturer'] or 'unknown manufacturer'}]")
        except Exception as exc:
            print(f"Could not list ports: {exc}")
        return
    if args.check_recording:
        _, stamps, _ = load_recording(args.check_recording)
        for key, value in timestamp_report(stamps).items():
            print(f"{key}: {value:.6g}")
        return
    if args.replay_features:
        print("t,signal,gain,alpha,beta,theta,delta,raw_alpha,raw_beta,raw_theta,raw_delta")
        for row in replay_features(args.replay_features):
            print(",".join([f"{row['t']:.3f}", row["signal"], f"{row['gain']}"]
                           + [f"{row[k]:.4f}" for k in ("alpha", "beta", "theta", "delta", "raw_alpha", "raw_beta", "raw_theta", "raw_delta")]))
        return
    try:
        artifacts = parse_artifact_flags(args.sim_artifacts)
    except ValueError as exc:
        parser.error(str(exc))
    bridge = Bridge(args.serial, args.ws_port, args.simulate, artifacts)
    if not bridge.start():
        print(bridge.error or "Bridge did not start.")
        return
    if args.record:
        bridge.start_recording(None if args.record == "auto" else args.record)
    if args.replay:
        bridge.start_replay(args.replay)
    try:
        while bridge.thread and bridge.thread.is_alive():
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping bridge...")
    finally:
        bridge.stop()


if __name__ == "__main__":
    main_cli()

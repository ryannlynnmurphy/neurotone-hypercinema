"""Muse -> TouchDesigner bridge (OSC, UDP 7000).

Sends everything the headset produces, plus NeuroTone's processed features:

  Raw, straight from BlueMuse over LSL (full sample rate):
    /muse/eeg/TP9 /muse/eeg/AF7 /muse/eeg/AF8 /muse/eeg/TP10 /muse/eeg/AUX   (uV)
    /muse/acc/x /y /z        (g)
    /muse/gyro/x /y /z       (deg/s)
    /muse/ppg/1 /2 /3        (pulse optical)
  Bridge status:
    /muse/connected/eeg|acc|gyro|ppg   (1 while that stream is alive)
  NeuroTone features (needs NeuroTone running; ws://127.0.0.1:8765), every numeric
  field flattened to /neuro/<path>, for example:
    /neuro/eeg/alpha /neuro/eeg/beta /neuro/eeg/theta /neuro/eeg/delta
    /neuro/motion/...   /neuro/pulse/...   /neuro/controller/...

Run:  py muse_to_td.py            (live)
      py muse_to_td.py --simulate (fake data, no headset needed)
In TouchDesigner: OSC In CHOP, Network Port 7000.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import threading
import time

from pythonosc.osc_bundle_builder import OscBundleBuilder, IMMEDIATELY
from pythonosc.osc_message_builder import OscMessageBuilder
from pythonosc.udp_client import UDPClient

EEG_NAMES = ["TP9", "AF7", "AF8", "TP10", "AUX"]
XYZ = ["x", "y", "z"]
KINDS = ("eeg", "acc", "gyro", "ppg")


def classify_stream(stream_type: str, name: str) -> str | None:
    t, n = (stream_type or "").lower(), (name or "").lower()
    for text in (t, n):
        if "gyro" in text:
            return "gyro"
        if "accel" in text or text == "acc" or text.endswith(" acc"):
            return "acc"
        if "ppg" in text or "heart" in text:
            return "ppg"
    if t == "eeg" or (not t and "eeg" in n):
        return "eeg"
    return None


class Sender:
    def __init__(self, host: str, port: int, extra: tuple[int, ...] = ()) -> None:
        self.clients = [UDPClient(host, p) for p in (port, *extra)]
        self.lock = threading.Lock()

    def bundle(self, items: list[tuple[str, float]]) -> None:
        if not items:
            return
        # Keep each UDP packet comfortably under the MTU.
        for i in range(0, len(items), 40):
            b = OscBundleBuilder(IMMEDIATELY)
            for addr, val in items[i:i + 40]:
                m = OscMessageBuilder(address=addr)
                m.add_arg(float(val))
                b.add_content(m.build())
            packet = b.build()
            with self.lock:
                for c in self.clients:
                    try:
                        c.send(packet)
                    except OSError:                  # a closed port must never kill the data thread
                        pass


def flatten(prefix: str, value, out: list[tuple[str, float]]) -> None:
    if isinstance(value, bool):
        out.append((prefix, 1.0 if value else 0.0))
    elif isinstance(value, (int, float)):
        if math.isfinite(value):
            out.append((prefix, float(value)))
    elif isinstance(value, dict):
        for k, v in value.items():
            flatten(f"{prefix}/{k}", v, out)
    # strings and lists are state text; TouchDesigner wants numbers


def sample_items(kind: str, row: list[float]) -> list[tuple[str, float]]:
    if kind == "eeg":
        return [(f"/muse/eeg/{EEG_NAMES[i]}", v) for i, v in enumerate(row[:5]) if math.isfinite(v)]
    if kind in ("acc", "gyro"):
        return [(f"/muse/{kind}/{XYZ[i]}", v) for i, v in enumerate(row[:3])]
    return [(f"/muse/ppg/{i + 1}", v) for i, v in enumerate(row[:3])]


def lsl_thread(sender: Sender, alive: dict, stop: threading.Event) -> None:
    try:
        from pylsl import StreamInlet, resolve_streams
    except Exception as exc:
        print(f"[lsl] cannot load pylsl/liblsl: {exc}")
        return
    inlets: dict[str, StreamInlet] = {}
    last_resolve = 0.0
    last_data: dict[str, float] = {}
    while not stop.is_set():
        now = time.monotonic()
        if len(inlets) < len(KINDS) and now - last_resolve > 2.0:
            last_resolve = now
            try:
                for s in resolve_streams(0.8):
                    kind = classify_stream(s.type(), s.name())
                    if kind and kind not in inlets:
                        inlets[kind] = StreamInlet(s, max_buflen=5, recover=True)
                        print(f"[lsl] connected {kind}: {s.name()}")
            except Exception as exc:
                print(f"[lsl] resolve error: {exc}")
        for kind, inlet in list(inlets.items()):
            try:
                chunk, _ = inlet.pull_chunk(timeout=0.0, max_samples=128)
            except Exception as exc:
                print(f"[lsl] {kind} lost: {exc}")
                inlets.pop(kind, None)
                alive[kind] = 0.0
                continue
            if chunk:
                last_data[kind] = now
                items: list[tuple[str, float]] = []
                for row in chunk:
                    items += sample_items(kind, row)
                sender.bundle(items)
            alive[kind] = 1.0 if now - last_data.get(kind, -99) < 2.0 else 0.0
        time.sleep(0.01)


def lsl_thread_forever(sender: Sender, alive: dict, stop: threading.Event) -> None:
    """lsl_thread, restarted if anything unexpected ever ends it."""
    while not stop.is_set():
        try:
            lsl_thread(sender, alive, stop)
            if stop.is_set():
                return
            time.sleep(2.0)                          # pylsl missing: it returned quietly; try again later
        except Exception as exc:
            print(f"[lsl] thread crashed, restarting: {exc}")
            time.sleep(1.0)


def sim_thread(sender: Sender, alive: dict, stop: threading.Event) -> None:
    """Pretend headband + Arduino: every address the live bridge sends, drifting like a person would."""
    import random
    rng = random.Random(11)
    t0 = time.monotonic()
    for k in KINDS:
        alive[k] = 1.0
    pot = {"p1": 3.0, "p2": 2.0, "p1_at": 0.0, "p2_at": 0.0}
    twist = {"v": 0.0, "until": 0.0, "next": 12.0}
    beat = {"phase": 0.0, "count": 0}
    last = time.monotonic()
    slow = 0.0
    while not stop.is_set():
        now = time.monotonic(); t = now - t0; dt = now - last; last = now
        sin = math.sin
        alpha = 0.5 + 0.38 * sin(t * 0.11) * sin(t * 0.037 + 1)
        beta = 0.5 + 0.38 * sin(t * 0.083 + 1.7)
        theta = 0.5 + 0.35 * sin(t * 0.061 + 2.4)
        delta = 0.5 + 0.30 * sin(t * 0.047 + 3.1)
        nod = 0.5 + 0.40 * sin(t * 0.26)                 # head nod: down .. level .. back
        tilt = 0.5 + 0.38 * sin(t * 0.37 + 0.8)          # head tilt left .. right
        energy = max(0.0, min(1.0, 0.25 + 0.3 * sin(t * 0.15) + (0.4 if (int(t) % 23) < 3 else 0.0)))
        turn = max(0.0, min(1.0, 0.5 * (sin(t * 0.21 + 2) + 0.2)))
        bpm = 72 + 10 * sin(t * 0.05)
        beat["phase"] += dt * bpm / 60.0
        if beat["phase"] >= 1.0:
            beat["phase"] -= 1.0; beat["count"] += 1
        if t > pot["p1_at"]:
            pot["p1"] = rng.randrange(7); pot["p1_at"] = t + rng.uniform(18, 40)
        if t > pot["p2_at"]:
            pot["p2"] = rng.randrange(5); pot["p2_at"] = t + rng.uniform(25, 55)
        if t > twist["next"]:
            twist["v"] = rng.choice((-1, 1)) * rng.uniform(0.4, 1.0); twist["until"] = t + 1.2
            twist["next"] = t + rng.uniform(15, 40)
        bend = twist["v"] if t < twist["until"] else 0.0
        # raw streams at ~64 Hz
        ph = beat["phase"]
        sender.bundle(
            sample_items("eeg", [(55 * alpha) * sin(2 * math.pi * 10 * t + i) + 25 * beta * sin(2 * math.pi * 20 * t + 2 * i)
                                 + 15 * sin(2 * math.pi * 5 * t) + rng.gauss(0, 6) for i in range(4)] + [0])
            + sample_items("acc", [0.35 * (tilt - 0.5), 0.35 * (nod - 0.5), 1.0])
            + sample_items("gyro", [60 * turn * sin(t * 2.1), 40 * turn * sin(t * 1.7), 25 * turn * sin(t * 1.3)])
            + sample_items("ppg", [1000 + 350 * max(0.0, sin(math.pi * min(1.0, ph * 2.2))) ** 2, 0, 0])
        )
        slow += dt
        if slow >= 0.05:                                  # processed features at 20 Hz, like NeuroTone
            slow = 0.0
            sender.bundle([
                ("/neuro/connected", 1.0), ("/neuro/simulate", 1.0),
                ("/neuro/eeg/alpha", alpha), ("/neuro/eeg/beta", beta), ("/neuro/eeg/theta", theta), ("/neuro/eeg/delta", delta),
                ("/neuro/eeg/connected", 1.0), ("/neuro/eeg/gain", 1.0),
                ("/neuro/motion/pitch", nod), ("/neuro/motion/roll", tilt), ("/neuro/motion/energy", energy), ("/neuro/motion/gyro", turn),
                ("/neuro/motion/acc_connected", 1.0), ("/neuro/motion/gyro_connected", 1.0),
                ("/neuro/pulse/bpm", bpm), ("/neuro/pulse/beat_count", float(beat["count"])),
                ("/neuro/pulse/connected", 1.0), ("/neuro/pulse/valid", 1.0),
                ("/neuro/controller/pot1", (pot["p1"] + 0.5) / 7 * 1023), ("/neuro/controller/pot2", (pot["p2"] + 0.5) / 5 * 1023),
                ("/neuro/controller/button1", 0.0), ("/neuro/controller/gyro_bend", bend),
                ("/neuro/serial/connected", 1.0),
                ("/neuro/sources/eeg", 1.0), ("/neuro/sources/acc", 1.0), ("/neuro/sources/gyro", 1.0), ("/neuro/sources/ppg", 1.0),
            ])
        time.sleep(1 / 64)


async def ws_loop(sender: Sender, url: str, stop: threading.Event) -> None:
    import websockets
    warned = False
    while not stop.is_set():
        try:
            async with websockets.connect(url) as ws:
                print(f"[neurotone] connected {url}")
                warned = False
                sender.bundle([("/neuro/connected", 1.0)])
                async for message in ws:
                    if stop.is_set():
                        return
                    out: list[tuple[str, float]] = []
                    flatten("/neuro", json.loads(message), out)
                    out = [o for o in out if o[0] != "/neuro/time"]  # epoch seconds overflow float32
                    sender.bundle(out)
        except Exception as exc:
            if not warned:
                print(f"[neurotone] not available ({exc.__class__.__name__}); start NeuroTone for processed features")
                warned = True
            sender.bundle([("/neuro/connected", 0.0)])
            await asyncio.sleep(2.0)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=7000)
    p.add_argument("--also", type=int, nargs="*", default=[7001, 7002], help="extra OSC ports (7001 = neurotone_synth.py, 7002 = cinema_server.py)")
    p.add_argument("--ws", default="ws://127.0.0.1:8765", help="NeuroTone bridge WebSocket")
    p.add_argument("--no-neurotone", action="store_true", help="raw LSL only")
    p.add_argument("--simulate", action="store_true")
    a = p.parse_args()

    sender = Sender(a.host, a.port, tuple(a.also))
    stop = threading.Event()
    alive = {k: 0.0 for k in KINDS}
    threading.Thread(target=sim_thread if a.simulate else lsl_thread_forever, args=(sender, alive, stop), daemon=True).start()
    print(f"Sending OSC to {a.host}:{a.port}. Ctrl+C to stop.")

    async def run() -> None:
        tasks = []
        if not a.no_neurotone and not a.simulate:
            tasks.append(asyncio.create_task(ws_loop(sender, a.ws, stop)))
        while True:
            sender.bundle([(f"/muse/connected/{k}", v) for k, v in alive.items()])
            await asyncio.sleep(0.25)

    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        sender.bundle([(f"/muse/connected/{k}", 0.0) for k in KINDS])


if __name__ == "__main__":
    main()

"""Run on the NeuroTone/audio computer alongside the normal launcher.

Read the SAME processed NeuroTone WebSocket snapshots used by muse_to_td.py.
Send only the artwork's OSC channels to the visual computer, without touching
the original audio/TouchDesigner outputs or opening the Muse/Arduino again.
"""
import argparse
import asyncio
import json
import math
import time
from pythonosc.osc_bundle_builder import OscBundleBuilder, IMMEDIATELY
from pythonosc.osc_message_builder import OscMessageBuilder
from pythonosc.udp_client import UDPClient
import websockets

PATHS = (
    "simulate", "bridge/running", "eeg/connected", "eeg/gain",
    "eeg/alpha", "eeg/beta", "eeg/theta", "eeg/delta",
    "pulse/connected", "pulse/valid", "pulse/bpm", "pulse/beat_count",
    "motion/acc_connected", "motion/roll", "motion/roll_deg",
    "motion/pitch", "motion/energy",
)

def extract(snapshot):
    values = {}
    for path in PATHS:
        value = snapshot
        for part in path.split("/"):
            if not isinstance(value, dict):
                value = None
                break
            value = value.get(part)
        if isinstance(value, (int, float)) and math.isfinite(value):
            values["/neuro/" + path] = float(value)
    return values

def send(client, values):
    bundle = OscBundleBuilder(IMMEDIATELY)
    for address, value in values.items():
        message = OscMessageBuilder(address=address)
        message.add_arg(float(value))
        bundle.add_content(message.build())
    client.send(bundle.build())

async def run(args):
    client = UDPClient(args.host, args.port)
    print(f"NeuroTone {args.ws} -> OSC UDP {args.host}:{args.port}", flush=True)
    last_log = 0
    while True:
        try:
            async with websockets.connect(args.ws, open_timeout=5) as ws:
                print("Connected to NeuroTone's processed data", flush=True)
                async for message in ws:
                    values = extract(json.loads(message))
                    if values:
                        values["/neuro/connected"] = 1.0
                        send(client, values)
                    if time.monotonic() - last_log > 3:
                        last_log = time.monotonic()
                        print("OSC sent | " + " ".join(f"{k.split('/')[-1]}={v:.2f}" for k,v in values.items() if k in ("/neuro/eeg/alpha","/neuro/eeg/beta","/neuro/eeg/theta","/neuro/eeg/delta","/neuro/pulse/bpm")), flush=True)
        except (OSError, ValueError, websockets.exceptions.WebSocketException) as exc:
            print(f"Waiting for NeuroTone: {exc}", flush=True)
        try:
            send(client, {"/neuro/connected": 0, "/neuro/eeg/connected": 0, "/neuro/pulse/connected": 0, "/neuro/pulse/valid": 0, "/neuro/motion/acc_connected": 0})
        except OSError:
            pass
        await asyncio.sleep(2)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="IP of visual computer")
    parser.add_argument("--port", type=int, default=7003)
    parser.add_argument("--ws", default="ws://127.0.0.1:8765")
    args = parser.parse_args()
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()

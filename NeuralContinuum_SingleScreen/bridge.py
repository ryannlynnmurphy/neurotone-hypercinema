"""Local OSC to WebSocket relay. No audio processing or hardware access."""
import argparse
import asyncio
import json
import math
import time
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import AsyncIOOSCUDPServer
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=7003)
    parser.add_argument('--listen', default='127.0.0.1', help='UDP bind address; use 0.0.0.0 for a second computer')
    parser.add_argument('--ws-port', type=int, default=8766)
    args = parser.parse_args()
    values = {}
    timestamps = {}
    last = 0.0
    def receive(address, *items):
        nonlocal last
        if not address.startswith('/neuro/') or not items:
            return
        if isinstance(items[0], (int, float)) and math.isfinite(items[0]):
            values[address] = items[0]
            last = time.monotonic()
            timestamps[address] = last
    async def client(ws):
        try:
            while True:
                if last and time.monotonic() - last < 2:
                    await ws.send(json.dumps({'values': values, 'ages': {k: time.monotonic() - v for k, v in timestamps.items()}}))
                await asyncio.sleep(1/30)
        except ConnectionClosed:
            pass
    d = Dispatcher()
    d.set_default_handler(receive)
    transport, _ = await AsyncIOOSCUDPServer((args.listen, args.port), d, asyncio.get_running_loop()).create_serve_endpoint()
    try:
        async with serve(client, '127.0.0.1', args.ws_port):
            print(f'OSC UDP {args.listen}:{args.port} → WebSocket {args.ws_port}', flush=True)
            while True:
                await asyncio.sleep(3)
                print(f'{len(values)} channels; age {time.monotonic()-last:.1f}s' if last else 'Waiting for OSC', flush=True)
    finally:
        transport.close()

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass

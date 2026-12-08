"""Serves the NeuroTone video-synth page and streams it live data.

  http://localhost:8780      the page (web/index.html) and the converted videos (/video/vNN.mp4)
  ws://localhost:8781        live state, about 30 times a second
  UDP 7002                   OSC in: /neuro/*, /muse/* from muse_to_td.py and /video/* from neurotone_synth.py

Run:  py cinema_server.py        then open http://localhost:8780 and press F for fullscreen.
"""
from __future__ import annotations

import asyncio
import json
import threading
from collections import deque
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
VIDEO = ROOT / "hypercinema_ready" / "video_full"
MASK = ROOT / "hypercinema_ready" / "mask"
HTTP_PORT, WS_PORT, OSC_PORT = 8780, 8781, 7002

neuro: dict[str, float] = {}
muse: dict[str, float] = {}
conn: dict[str, float] = {}
video: dict[str, float] = {}
raw = {k: deque(maxlen=128) for k in ("TP9", "AF7", "AF8", "TP10")}
ppg: deque = deque(maxlen=128)
midi_held: dict[int, float] = {}                   # keys currently down on the MIDI keyboard
midi_conn = [0.0]
midi_extra: dict[str, float] = {}
played: list = []                                  # [note, velocity, "key"|"synth"] since the last frame sent
over: dict[str, float] = {}                     # keyboard overrides (win over the sensors)
lock = threading.Lock()
_osc_out = None


def osc_send(addr, val=1.0):
    global _osc_out
    if _osc_out is None:
        from pythonosc.udp_client import UDPClient
        _osc_out = UDPClient("127.0.0.1", 7001)         # neurotone_synth.py
    from pythonosc.osc_message_builder import OscMessageBuilder
    m = OscMessageBuilder(address=addr)
    m.add_arg(float(val))
    try:
        _osc_out.send(m.build())
    except OSError:
        pass


def on_osc(addr, *args):
    if not args:
        return
    try:
        v = float(args[0])
    except (TypeError, ValueError):
        return
    parts = addr.strip("/").split("/")
    with lock:
        if parts[0] == "neuro":
            neuro["/".join(parts[1:])] = v
        elif parts[0] == "midi":                      # real keyboard from midi_to_osc.py
            if parts[1] == "note" and len(parts) > 2 and parts[2].isdigit():
                n = int(parts[2])
                if v > 0:
                    midi_held[n] = v
                    played.append([n, v, "key"])
                else:
                    midi_held.pop(n, None)
            elif parts[1] == "connected":
                midi_conn[0] = v
            elif parts[1] in ("pitchbend", "aftertouch"):
                midi_extra[parts[1]] = v
        elif parts[0] == "video" and parts[1] == "note":   # a note the synth just played
            played.append([int(round(v)), 0.6, "synth"])
        elif parts[0] == "video":
            video[parts[1]] = v
        elif parts[0] == "muse":
            if parts[1] == "eeg" and parts[2] in raw:
                raw[parts[2]].append(v)
            elif parts[1] == "ppg" and parts[2] == "1":
                ppg.append(v)
            elif parts[1] == "connected":
                conn[parts[2]] = v
            else:
                muse["/".join(parts[1:])] = v


class Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        path = path.split("?", 1)[0].split("#", 1)[0]
        if path.startswith("/video/"):
            base, rel = VIDEO, path[len("/video/"):]
        elif path == "/manifest.json":
            base, rel = ROOT / "hypercinema_ready", "manifest.json"
        elif path.startswith("/mask/"):
            base, rel = MASK, path[len("/mask/"):]
        else:
            base, rel = WEB, path.lstrip("/") or "index.html"
        target = (base / rel).resolve()
        return str(target) if base.resolve() in target.parents or target == base.resolve() else str(base / "index.html")

    def log_message(self, *a):
        pass

    def do_POST(self):
        if self.path == "/log":
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(min(n, 4000)).decode("utf8", "replace")
            lp = ROOT / "page.log"
            if lp.exists() and lp.stat().st_size > 1_000_000:
                lp.write_text("", encoding="utf8")
            with open(lp, "a", encoding="utf8") as f:
                f.write(body + chr(10))
        self.send_response(204); self.end_headers()

    def do_GET(self):
        # Browsers stream video with Range requests; serve them properly so playback starts at once.
        rng = self.headers.get("Range")
        path = Path(self.translate_path(self.path))
        if rng and rng.startswith("bytes=") and path.is_file() and path.suffix == ".mp4":
            size = path.stat().st_size
            a, _, b = rng[6:].partition("-")
            start = int(a) if a else max(0, size - int(b))
            end = min(size - 1, int(b)) if (b and a) else size - 1
            if start > end or start >= size:
                self.send_response(416); self.send_header("Content-Range", "bytes */%d" % size); self.end_headers(); return
            self.send_response(206)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            with open(path, "rb") as f:
                f.seek(start); left = end - start + 1
                while left > 0:
                    chunk = f.read(min(65536, left))
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        return
                    left -= len(chunk)
            return
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()


async def ws_main():
    import websockets
    clients = set()

    async def handler(ws):
        clients.add(ws)
        try:
            async for raw_msg in ws:
                try:
                    m = json.loads(raw_msg)
                except ValueError:
                    continue
                if not isinstance(m, dict):
                    continue
                try:
                  with lock:
                    if m.get("clear_all"):
                        over.clear(); osc_send("/ctl/clear")
                    for k in m.get("clear", []):
                        over.pop(k, None); osc_send("/ctl/clear/" + k)
                    for k, v in m.get("set", {}).items():
                        over[k] = float(v); osc_send("/ctl/set/" + k, v)
                    for k, v in m.get("cmd", {}).items():
                        osc_send("/ctl/cmd/" + k, v)
                except (TypeError, ValueError, AttributeError):
                    continue
        finally:
            clients.discard(ws)

    async def pump():
        while True:
            with lock:
                msg = {"n": {**neuro, **over}, "o": dict(over), "m": dict(muse), "c": dict(conn), "v": dict(video),
                       "raw": {k: list(d) for k, d in raw.items()}, "ppg": list(ppg),
                       "midi": {"held": {str(k): v for k, v in midi_held.items()}, "on": list(played), "connected": midi_conn[0], **midi_extra}}
                for d in raw.values():
                    d.clear()
                ppg.clear()
                played.clear()
            if clients:
                data = json.dumps(msg)
                for c in tuple(clients):
                    try:
                        await asyncio.wait_for(c.send(data), 1.0)       # a stuck window must not freeze the others
                    except Exception:
                        clients.discard(c)
            await asyncio.sleep(1 / 30)

    async with websockets.serve(handler, "127.0.0.1", WS_PORT):
        await pump()


def main():
    from pythonosc.dispatcher import Dispatcher
    from pythonosc.osc_server import ThreadingOSCUDPServer
    d = Dispatcher()
    d.set_default_handler(on_osc)
    threading.Thread(target=ThreadingOSCUDPServer(("127.0.0.1", OSC_PORT), d).serve_forever, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", HTTP_PORT), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print("NeuroTone cinema: http://localhost:%d  (press F in the page for fullscreen). Ctrl+C stops." % HTTP_PORT)
    try:
        asyncio.run(ws_main())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

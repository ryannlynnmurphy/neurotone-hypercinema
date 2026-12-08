#!/usr/bin/env python3
"""NeuroTone desktop app: one window that runs the bridge and the p5 interface together.

Double-click NeuroTone.exe (or run `python app/neurotone.py`). Options:
  --simulate     start with fake knobs, EEG, head movement and pulse (no hardware needed)
  --serial COM3  use this Arduino port instead of detecting it
  --ws-port N    first local port to try for the bridge (default 8765)
  --sim-artifacts LIST  with --simulate, inject blink,jaw,railed,dropout,drift (or all) into the fake EEG
  --record [FILE]  record every EEG sample with its timestamp (default: recordings folder next to the log)
  --replay FILE  feed a recording through the EEG processor instead of the headset
  --debug        open the browser developer tools inside the window
  --list-ports   print the serial ports and exit
"""
from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import sys
from pathlib import Path


def resource_root() -> Path:
    """Folder that holds p5/ and bridge/: the PyInstaller bundle, or the project folder."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


ROOT = resource_root()
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(ROOT / "bridge"))

from bridge import Bridge, parse_artifact_flags, port_infos  # noqa: E402


def data_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "NeuroTone"
    base.mkdir(parents=True, exist_ok=True)
    return base


def setup_logging() -> Path:
    log_path = data_dir() / "neurotone.log"
    handlers: list[logging.Handler] = [logging.handlers.RotatingFileHandler(log_path, maxBytes=500_000, backupCount=2, encoding="utf-8")]
    if sys.stderr is not None:  # the windowed exe has no console
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)
    return log_path


def start_page_server(directory: Path):
    """Serve the p5 folder on 127.0.0.1 (random free port) so the window loads it like a normal site."""
    import functools
    import http.server
    import threading

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):  # keep the log file free of one line per request
            pass

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

    handler = functools.partial(QuietHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, name="neurotone-pages", daemon=True).start()
    return server


def main() -> int:
    parser = argparse.ArgumentParser(description="NeuroTone desktop app")
    parser.add_argument("--simulate", action="store_true", help="Feed fake knob, EEG, motion and pulse data")
    parser.add_argument("--serial", help="Arduino serial port, e.g. COM3 (default: detect)")
    parser.add_argument("--ws-port", type=int, default=8765)
    parser.add_argument("--debug", action="store_true", help="Open developer tools in the window")
    parser.add_argument("--list-ports", action="store_true")
    parser.add_argument("--sim-artifacts", default="", help="With --simulate: blink,jaw,railed,dropout,drift or all")
    parser.add_argument("--record", nargs="?", const="auto", metavar="FILE")
    parser.add_argument("--replay", metavar="FILE")
    args = parser.parse_args()
    log_path = setup_logging()
    log = logging.getLogger("neurotone")

    if args.list_ports:
        for p in port_infos():
            print(f"{p['device']}: {p['description']}")
        return 0

    try:
        artifacts = parse_artifact_flags(args.sim_artifacts)
    except ValueError as exc:
        parser.error(str(exc))
    bridge = Bridge(args.serial, args.ws_port, args.simulate, artifacts)
    bridge.recordings_dir = data_dir() / "recordings"
    if not bridge.start():
        log.error("Bridge did not start: %s", bridge.error)
        message = f"NeuroTone could not start its sensor bridge.\n\n{bridge.error}\n\nLog: {log_path}"
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, message, "NeuroTone", 0x10)
        except Exception:
            print(message)
        return 1

    if args.record:
        bridge.start_recording(None if args.record == "auto" else args.record)
    if args.replay:
        bridge.start_replay(args.replay)

    pages = None
    try:
        import webview
        pages = start_page_server(ROOT / "p5")
        page = f"http://127.0.0.1:{pages.server_address[1]}/index.html?ws={bridge.ws_port}"
        log.info("Opening window: %s", page)
        webview.create_window("NeuroTone", page, width=1280, height=900, min_size=(960, 820), background_color="#0e1311")
        webview.start(debug=args.debug, storage_path=str(data_dir() / "webview"))
    except Exception as exc:
        log.exception("Window failed: %s", exc)
        return 1
    finally:
        # Window closed (or failed): release the serial port and WebSocket.
        bridge.stop()
        if pages is not None:
            pages.shutdown()
            pages.server_close()
        log.info("NeuroTone closed")
    return 0


if __name__ == "__main__":
    sys.exit(main())

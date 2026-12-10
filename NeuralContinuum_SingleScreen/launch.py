"""Start OSC receiver and visual HTTP server (macOS, Windows, Linux)."""
import argparse
import functools
import http.server
import pathlib
import subprocess
import sys
import threading
import webbrowser

ROOT = pathlib.Path(__file__).resolve().parent

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--listen", default="127.0.0.1")
    p.add_argument("--port", type=int, default=7003)
    p.add_argument("--http-port", type=int, default=8090)
    p.add_argument("--no-browser", action="store_true")
    args = p.parse_args()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.http_port), handler)
    bridge = subprocess.Popen([sys.executable, "-u", str(ROOT/"bridge.py"), "--listen", args.listen, "--port", str(args.port)])
    url = f"http://127.0.0.1:{args.http_port}/?preview=center&mode=live"
    print(f"Open {url} | OSC UDP {args.listen}:{args.port}", flush=True)
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.timeout = .5
        while bridge.poll() is None:
            server.handle_request()
        raise SystemExit(f"OSC bridge exited with status {bridge.returncode}")
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if bridge.poll() is None:
            bridge.terminate()
            bridge.wait(timeout=5)

if __name__ == "__main__":
    main()

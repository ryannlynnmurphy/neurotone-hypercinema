"""NeuroTone supervisor: starts the whole installation, keeps it running, brings back anything that dies.

  py neurotone_run.py            real hardware (Muse via BlueMuse, Arduino, MIDI keyboard)
  py neurotone_run.py --sim      fake sensor data, nothing plugged in
  py neurotone_run.py --status   what is running right now
  py neurotone_run.py --stop     stop everything (same as Stop NeuroTone.cmd)

What it does
  1. stops leftovers from earlier runs (they hold the Arduino's COM port and the network ports)
  2. checks the Python packages and the video folder, and writes any problem to logs\\supervisor.log
  3. starts bridge -> cinema server -> data sender -> MIDI -> synth, each hidden, each writing logs\\<name>.log,
     waiting for the one before it to be ready
  4. opens the video window and the data window
  5. every 2 s: if a piece has died it is started again (waiting 1, 2, 5, 10 s between tries); every 10 s it checks
     that the server and the bridge still answer and restarts them if they have hung
  6. keeps Windows awake (no sleep, no screen-off) while it runs
No console windows means nothing can freeze because someone clicked inside one.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOGS = ROOT / "logs"
STATUS = LOGS / "status.json"
PY = Path(sys.executable)
if PY.name.lower() == "pythonw.exe":                       # children want a real python.exe (we hide them ourselves)
    PY = PY.with_name("python.exe")
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
NOWIN = 0x08000000 if IS_WIN else 0                          # CREATE_NO_WINDOW (Windows only)
MATCH = r"neurotone_synth|cinema_server|muse_to_td|neurotone.bridge|bridge\.py|midi_to_osc|neurotone_run|chrome-profile"
_log_file = None


def log(msg: str) -> None:
    line = "%s  %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        print(line, flush=True)
    except Exception:
        pass
    if _log_file:
        try:
            _log_file.write(line + "\n"); _log_file.flush()
        except Exception:
            pass


def kill_matching(skip_pid: int | None = None) -> None:
    me = skip_pid or os.getpid()
    parent = os.getppid()
    if not IS_WIN:                                           # macOS / Linux: find leftovers with ps and stop them
        import re, signal
        pat = re.compile(MATCH)
        out = subprocess.run(["ps", "-axo", "pid=,args="], capture_output=True, text=True).stdout
        for line in out.splitlines():
            pid_s, _, cmd = line.strip().partition(" ")
            if pid_s.isdigit() and int(pid_s) not in (me, parent) and pat.search(cmd):
                try:
                    os.kill(int(pid_s), signal.SIGTERM)
                except Exception:
                    pass
        return
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match '%s' -and $_.ProcessId -ne %d -and $_.ProcessId -ne %d -and $_.Name -ne 'powershell.exe' } "
          "| ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" % (MATCH, me, parent))
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=NOWIN, capture_output=True, timeout=60)
    subprocess.run(["taskkill", "/F", "/IM", "serial-monitor.exe"], creationflags=NOWIN, capture_output=True)    # Arduino IDE's monitor locks the COM port


def tcp_up(port: int, timeout=0.5) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_for(port: int, seconds: float) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if tcp_up(port):
            return True
        time.sleep(0.25)
    return False


def http_ok(url: str, timeout=3.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def ws_flowing(port: int, timeout=4.0) -> bool:
    try:
        from websockets.sync.client import connect
        with connect("ws://127.0.0.1:%d" % port, open_timeout=timeout, close_timeout=1) as ws:
            ws.recv(timeout=timeout)
            return True
    except Exception:
        return False


def bridge_state() -> dict | None:
    try:
        from websockets.sync.client import connect
        with connect("ws://127.0.0.1:8765", open_timeout=3, close_timeout=1) as ws:
            return json.loads(ws.recv(timeout=3))
    except Exception:
        return None


class Child:
    def __init__(self, name: str, args: list[str], ready_port: int | None = None, ready_wait: float = 20.0):
        self.name, self.args, self.ready_port, self.ready_wait = name, args, ready_port, ready_wait
        self.proc: subprocess.Popen | None = None
        self.starts = 0
        self.started_at = 0.0
        self.next_try = 0.0
        self.backoff = 1.0
        self.fails = 0                                       # consecutive failed health probes
        self.dead_logged = False

    def start(self) -> None:
        lp = LOGS / (self.name + ".log")
        if lp.exists() and lp.stat().st_size > 3_000_000:
            lp.write_text("", encoding="utf8")
        out = open(lp, "ab")
        out.write(("\n=== %s start #%d ===\n" % (time.strftime("%H:%M:%S"), self.starts + 1)).encode())
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        self.proc = subprocess.Popen([str(PY), *self.args], cwd=str(ROOT), stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                     creationflags=NOWIN, env=env)
        self.starts += 1
        self.started_at = time.time()
        self.fails = 0
        self.dead_logged = False
        log("started %s (pid %d, start #%d)" % (self.name, self.proc.pid, self.starts))

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.terminate(); self.proc.wait(3)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass


def find_chrome() -> str | None:
    for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium",
              "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")):
        if os.path.exists(p):
            return p
    return shutil.which("google-chrome") or shutil.which("google-chrome-stable") or shutil.which("chromium") or shutil.which("chromium-browser") or shutil.which("chrome")


def open_windows(chrome: str | None) -> None:
    if not chrome:
        log("Chrome not found: open http://localhost:8780 and http://localhost:8780/data.html yourself")
        return
    base = [chrome, "--user-data-dir=" + str(ROOT / ".chrome-profile"), "--no-first-run", "--no-default-browser-check",
            "--autoplay-policy=no-user-gesture-required", "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
            "--disable-backgrounding-occluded-windows", "--disable-features=CalculateNativeWinOcclusion,Translate"]
    subprocess.Popen(base + ["--app=http://localhost:8780", "--window-size=1280,760", "--window-position=80,60"])
    time.sleep(2)
    subprocess.Popen(base + ["--app=http://localhost:8780/data.html", "--window-size=1100,900", "--window-position=1380,40"])
    log("opened the video window and the data window")


def preflight() -> list[str]:
    problems = []
    for mod, pipname in (("serial", "pyserial"), ("mido", "mido"), ("rtmidi", "python-rtmidi"), ("websockets", "websockets"), ("pythonosc", "python-osc"),
                         ("sounddevice", "sounddevice"), ("scipy", "scipy"), ("numpy", "numpy"), ("pylsl", "pylsl")):
        try:
            __import__(mod)
        except Exception as e:
            problems.append("missing Python package %s  ->  py -m pip install %s   (%s)" % (mod, pipname, e))
    man = ROOT / "hypercinema_ready" / "manifest.json"
    if not man.exists():
        problems.append("hypercinema_ready\\manifest.json is missing: no videos")
    else:
        try:
            items = json.loads(man.read_text(encoding="utf8"))
            usable = [m for m in items if not m.get("skip")]
            missing = [m["name"] for m in usable if not (ROOT / "hypercinema_ready" / "video_full" / (m["name"] + ".mp4")).exists()]
            if missing:
                problems.append("%d clips in the manifest have no video file (first: %s)" % (len(missing), missing[0]))
            log("%d clips usable of %d" % (len(usable), len(items)))
        except Exception as e:
            problems.append("manifest.json is unreadable: %s" % e)
    if not (ROOT / "web" / "index.html").exists():
        problems.append("web\\index.html is missing")
    return problems


def write_status(children: list[Child], sim: bool, extra: dict) -> None:
    try:
        d = {"time": time.strftime("%H:%M:%S"), "supervisor_pid": os.getpid(), "sim": sim, **extra,
             "children": {c.name: {"alive": c.alive(), "pid": c.proc.pid if c.proc else None, "starts": c.starts,
                                   "up_s": int(time.time() - c.started_at) if c.alive() else 0} for c in children}}
        STATUS.write_text(json.dumps(d, indent=1), encoding="utf8")
    except Exception:
        pass


def main() -> int:
    global _log_file
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--stop", action="store_true")
    ap.add_argument("--no-windows", action="store_true", help="do not open Chrome windows")
    ap.add_argument("--no-clips", action="store_true", help="instrument only: no video clips, so no clip audio or samples")
    a = ap.parse_args()
    LOGS.mkdir(exist_ok=True)
    if a.status:
        print(STATUS.read_text(encoding="utf8") if STATUS.exists() else "not running")
        return 0
    if a.stop:
        kill_matching(); print("Stopped."); return 0
    lp = LOGS / "supervisor.log"
    if lp.exists() and lp.stat().st_size > 2_000_000:
        lp.write_text("", encoding="utf8")
    _log_file = open(lp, "a", encoding="utf8")
    log("=== NeuroTone supervisor starting (%s) ===" % ("SIMULATED data" if a.sim else "real hardware"))
    kill_matching()
    time.sleep(1.5)
    try:                                                      # no sleep, no screen-off while we run
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)
    except Exception:
        pass
    for p in preflight():
        log("PROBLEM: " + p)
    sim_arg = ["--simulate"] if a.sim else []
    bridge = Child("bridge", ["neurotone/bridge/bridge.py", *sim_arg], ready_port=8765)
    server = Child("cinema_server", ["cinema_server.py"], ready_port=8780)
    sender = Child("muse_to_td", ["muse_to_td.py", *sim_arg])
    midi = Child("midi_to_osc", ["midi_to_osc.py"])
    synth = Child("neurotone_synth", ["neurotone_synth.py", *(["--no-cinema"] if a.no_clips else [])])
    children = [bridge, server, sender, midi, synth]
    if not a.sim and IS_WIN:
        try:
            os.startfile("bluemuse://start?startall")           # BlueMuse starts streaming as soon as it sees the Muse
        except Exception as e:
            log("could not tell BlueMuse to start: %s" % e)
    for c in (bridge, server, sender, midi, synth):
        c.start()
        if c.ready_port and not wait_for(c.ready_port, c.ready_wait):
            log("WARNING: %s did not open port %d within %ds (will be restarted by the watchdog)" % (c.name, c.ready_port, c.ready_wait))
    if not a.no_windows:
        time.sleep(4)                                          # let the synth load its clips
        open_windows(find_chrome())
    log("all started; watching")
    last_probe = last_muse_kick = last_trim = 0.0
    extra: dict = {}
    try:
        while True:
            now = time.time()
            for c in children:                                  # 1. anything dead comes back
                if not c.alive():
                    if not c.dead_logged:
                        c.dead_logged = True
                        if c.proc is not None:
                            log("%s exited with code %s" % (c.name, c.proc.poll()))
                        c.backoff = 1.0 if now - c.started_at > 60 else min(10.0, c.backoff * 2)
                        c.next_try = now + c.backoff
                    if now >= c.next_try:
                        c.start()
                        if c.ready_port:
                            wait_for(c.ready_port, c.ready_wait)
            if now - last_trim > 60:                            # logs never grow without bound
                last_trim = now
                for f in LOGS.glob("*.log"):
                    try:
                        if f.stat().st_size > 5_000_000:
                            with open(f, "r+b") as fh:
                                fh.truncate(0)
                    except OSError:
                        pass
                try:
                    pl = ROOT / "page.log"
                    if pl.exists() and pl.stat().st_size > 2_000_000:
                        pl.write_text("", encoding="utf8")
                except OSError:
                    pass
            if now - last_probe > 15:                           # 2. anything hung gets restarted
                last_probe = now
                st = bridge_state()                             # one visit to the bridge answers both "alive?" and "what does it see?"
                for c, ok in ((server, http_ok("http://127.0.0.1:8780/")), (bridge, st is not None)):
                    if not c.alive() or now - c.started_at < 25:
                        continue
                    c.fails = 0 if ok else c.fails + 1
                    if c.fails >= 3:                                  # three misses in a row (45 s) = hung
                        log("%s stopped answering; restarting it" % c.name)
                        c.stop(); c.fails = 0
                if st:
                    extra = {"arduino": bool(st["serial"]["connected"]), "arduino_port": st["serial"]["port"], "muse_eeg": bool(st["eeg"]["connected"]),
                             "eeg_status": st["eeg"]["status"]}
                    if IS_WIN and not a.sim and not st["eeg"]["connected"] and now - last_muse_kick > 60:      # headband not streaming (or BlueMuse itself crashed): start it again
                        last_muse_kick = now
                        try:
                            os.startfile("bluemuse://start?startall")
                        except Exception:
                            pass
            write_status(children, a.sim, extra)
            time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        log("supervisor stopping")
        for c in reversed(children):
            c.stop()
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

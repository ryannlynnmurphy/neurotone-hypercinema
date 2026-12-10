"""Start Grace's particle visual (receiver + page server) and the NeuroTone forwarder with no console windows.
Run with pyw. Logs: logs\visual.log, logs\forward.log. Stopped by Stop Installation.cmd."""
import os, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VIS = HERE / "NeuralContinuum_SingleScreen"
(HERE / "logs").mkdir(exist_ok=True)
env = dict(os.environ, PYTHONUTF8="1")

def start(script, args, log):
    f = open(HERE / "logs" / log, "w", encoding="utf-8")
    return subprocess.Popen([sys.executable, "-u", "-X", "utf8", script, *args], cwd=VIS, env=env,
                            stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                            creationflags=subprocess.CREATE_NO_WINDOW)

start("launch.py", ["--no-browser"], "visual.log")
start("forward_osc.py", ["--host", "127.0.0.1"], "forward.log")

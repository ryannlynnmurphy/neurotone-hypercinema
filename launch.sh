#!/usr/bin/env bash
# neurotone: start everything on macos / linux.
#   ./launch.sh sim     fake sensor data, nothing plugged in (start here)
#   ./launch.sh         real hardware (muse via muselsl, arduino, midi keyboard)
#   bash launch.sh stop    stop everything
cd "$(dirname "$0")"
[ -f .venv/bin/activate ] && . .venv/bin/activate
PY=python3; command -v python >/dev/null && PY=python
case "$1" in
  stop) $PY neurotone_run.py --stop; exit ;;
  sim)  exec $PY neurotone_run.py --sim ;;
  *)    if command -v muselsl >/dev/null && ! pgrep -f "muselsl stream" >/dev/null; then
          echo "starting the muse stream (muselsl). put the headband on and turn it on."
          (muselsl stream --ppg --acc --gyro >logs-muselsl.txt 2>&1 &)
        fi
        exec $PY neurotone_run.py ;;
esac

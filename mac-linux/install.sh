#!/usr/bin/env bash
# neurotone: one-time setup for macos and linux.  run from anywhere:  bash mac-linux/install.sh
set -e
cd "$(dirname "$0")/.."
echo "neurotone setup"
command -v python3 >/dev/null || { echo "python 3 is missing. mac: brew install python   linux: sudo apt install python3 python3-venv"; exit 1; }
if [ "$(uname)" = "Darwin" ]; then
  command -v brew >/dev/null && brew list portaudio >/dev/null 2>&1 || echo "tip: brew install portaudio   (needed for sound)"
else
  echo "linux: if sound or midi fail to install, run: sudo apt install python3-dev build-essential libportaudio2 portaudio19-dev libasound2-dev libjack-dev"
fi
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install muselsl || echo "muselsl did not install; you can still run with fake sensor data (./launch.sh sim)"
echo
echo "done. start it with:   bash launch.sh sim      (fake sensors, nothing plugged in)"
echo "                       bash launch.sh        (real muse + arduino + midi keyboard)"

# NeuroTone / Hypercinema

Everything from the Muse EEG headband + Arduino + MIDI keyboard project, in one place. Made by Ryann for the Hypercinema final.

## Visuals: start here

**The ready-made TouchDesigner file is [`touchdesigner/final.toe`](touchdesigner/final.toe).**
It already has one **OSC In CHOP (`oscin1`, UDP port 7000)** receiving every input, split into one named channel per signal. `all_of_muse_arduino_` selects them all (`neuro*` and `midi*`). Wire these into your own visuals.

| Group | Channels (OSC address = channel name with `/`) | Range / notes |
|---|---|---|
| Brain (EEG band power) | `neuro/eeg/alpha`, `beta`, `theta`, `delta`, `gain` | 0 to 1 |
| Head motion | `neuro/motion/pitch`, `roll`, `energy`, `gyro` | pitch/roll = lean forward-back / tilt left-right |
| Pulse | `neuro/pulse/bpm`, `beat_count`, `valid` | |
| Arduino | `neuro/controller/pot1`, `pot2`, `button1`, `gyro_bend` | 2 knobs, 1 button, board motion |
| MIDI keyboard | `midi/note/*`, `midi/last_note`, `last_velocity`, `notes_down`, `pitchbend`, `aftertouch` | Akai LPK25 |
| Status | `neuro/connected`, `neuro/eeg/connected`, `neuro/serial/connected`, `neuro/simulate` | 1 = live |

Full list of addresses is at the top of `muse_to_td.py` and in `DOCUMENTATION.md`.

Two things to change when you open it:
- `moviefilein1` points at a video path on Ryann's laptop. Point it at your own footage.
- The TouchDesigner file only *receives* data. Something has to send it (below).

### Feeding the file data

Python 3 on Windows. Install once: `py -m pip install -r neurotone/bridge/requirements.txt python-osc pylsl`

**No hardware (fake brain data, good for building visuals):**
```
py muse_to_td.py --simulate
```
Leave it running, then open `touchdesigner/final.toe`. The channels move.

**With the real thing:** plug in the Arduino (COM port is auto-detected) and the MIDI keyboard, turn on the Muse, open BlueMuse and press Start Streaming (or run `Start-Process 'bluemuse://start?startall'`), then run `py muse_to_td.py` (no `--simulate`). The bridge (`neurotone/bridge/bridge.py`) is started for you by the launcher scripts below; `Launch NeuroTone.cmd` runs the whole installation, `Launch NeuroTone.cmd sim` runs it on fake data. For TouchDesigner-only use, `midi_to_osc.py` forwards the keyboard on the same port.

## What's in the repo

| Path | What |
|---|---|
| `touchdesigner/final.toe` | **The ready-made TouchDesigner project (Dec 7 save)** |
| `touchdesigner/build_neurotone.py` | Older script that builds a particle network in TD (paste into Textport). Not needed with `final.toe`. |
| `touchdesigner/old_*.toe` | Earlier TD files, for reference |
| `muse_to_td.py` | Bridge: all Muse + Arduino data, flattened to OSC on UDP 7000 |
| `midi_to_osc.py` | MIDI keyboard to OSC |
| `neurotone/` | The original instrument: Arduino sketch (`arduino/`), the EEG/serial bridge (`bridge/`), docs (`docs/`), a p5.js version, Windows build files |
| `neurotone_synth.py` | The audio engine + video "director" for the browser version |
| `cinema_server.py`, `web/` | The browser version of the piece (WebGL video + particles), http://localhost:8780 |
| `neurotone_run.py`, `Launch/Stop/Status NeuroTone.cmd` | One-click start/stop of the whole installation |
| `prep_videos.py`, `sentences.py`, `transcribe.ps1`, `make_masks.py` | Video prep tools used on the footage |
| `DOCUMENTATION.md` | Full explanation of the piece, controls, wiring, troubleshooting |
| `neurotone/MORNING-REPORT-2026-11-24.md`, `neurotone/DEV-REPORT-2026-11-23.md` | Dev history and known risks |

## Not included

The video footage (`hypercinema_ready/`, about 1.8 GB of personal clips) is not in this repo. The browser version needs it; `final.toe` does not. Ask Ryann for the clips if you want them.

## Things not yet verified

- Muse lean directions (`PITCH_SIGN` / `ROLL_SIGN` in the bridge) were never confirmed on a real head; if forward/back or left/right feels reversed, flip the sign.
- The browser version's visuals and the TouchDesigner file were last tested by Ryann on her laptop, not on a clean machine. File paths inside some `.cmd` launchers may need adjusting.

See `DOCUMENTATION.md` for the full controls and wiring.

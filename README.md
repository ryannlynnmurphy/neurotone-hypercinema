# neurotone / hypercinema

a video instrument you play with your body.

> **for the hypercinema / interactive narrative assignment: start at [`SUBMISSION.md`](SUBMISSION.md).** it answers the prompt in order (narrative objects, audience path, workflow documentation, photo and video, the final installation) and links to every file.

a muse 2 headband, a home-built arduino controller and a midi keyboard drive a synth and a screen of found video. the picture and the sound are the same material: every clip is both what you see and a sample the synth plays.

**hear it right now, no setup:** [`audio_demo/neurotone-demo.wav`](audio_demo/neurotone-demo.wav) (90 seconds of the synth alone, driven by slowly moving fake sensor data. no clips, no live playing).

---

## contents

1. [the installation](#the-installation)
2. [what it is](#what-it-is)
3. [maybe some places to start?](#maybe-some-places-to-start)
4. [how the pcomp assignment is built](#how-the-pcomp-assignment-is-built)
5. [how touchdesigner was used](#how-touchdesigner-was-used)
6. [how it works](#how-it-works)
7. [what is open](#what-is-open)
8. [the footage](#the-footage)
9. [what is verified and what is not](#what-is-verified-and-what-is-not)
10. [map of the repo](#map-of-the-repo)

---

## what it is

the piece is about whose story gets told and how, and what resources mean for how people are perceived. the clips are personal recordings (iphone videos and screen recordings, cut into sentences at the pauses). on screen, a field of particles is born on the edges of the people in the footage. each particle carries a hidden amount of "resource". a few hold almost all of it, the rest hold almost none. the rich ones are large, bone-white and sharp, and pull a spotlight toward themselves. the poor ones are small, slate-blue and dim, and drift to the edges. playing the instrument hands resource to some particles and takes it from others, because the total is fixed. whoever is given light is seen; everyone else sinks.

what you see and hear:
- **screen 1:** the video, with the particle economy and glitch effects drawn over it. hard cuts only, no fades, no black.
- **screen 2:** a data page showing the instrument being played (dials, button, board motion, head position, a piano, brain-wave and pulse graphs).
- **headphones:** a slow minor-pentatonic melody over a drone, a house beat that comes and goes, and the video's own sound chopped into samples.

the full written project documentation (concept, the arduino sketch line by line, the brain-signal caveats, ai disclosure) is in [`FINAL-PROJECT-DOCUMENTATION.md`](FINAL-PROJECT-DOCUMENTATION.md). controls, wiring and troubleshooting: [`DOCUMENTATION.md`](DOCUMENTATION.md).

---

## maybe some places to start?

**download the whole project (one zip, works on every system, clips included, about 700 mb):**

### [download for windows](https://github.com/ryannlynnmurphy/neurotone-hypercinema/archive/refs/heads/main.zip) &nbsp;·&nbsp; [download for macos](https://github.com/ryannlynnmurphy/neurotone-hypercinema/archive/refs/heads/main.zip) &nbsp;·&nbsp; [download for linux](https://github.com/ryannlynnmurphy/neurotone-hypercinema/archive/refs/heads/main.zip)

(all three links are the same zip. unzip it, then follow your system below.) or clone it: `git clone https://github.com/ryannlynnmurphy/neurotone-hypercinema.git`

you do not need the hardware. every start command has a **sim** mode that sends fake sensor data, so the whole piece runs on a laptop with nothing plugged in. [`audio_demo/neurotone-demo.wav`](audio_demo/neurotone-demo.wav) is a quick listen first.

### windows
```
py -m pip install -r requirements.txt
"Launch NeuroTone.cmd" sim
```
or double-click `Launch NeuroTone.cmd` (without `sim`) for the real hardware. stop with `Stop NeuroTone.cmd`. needs python 3.10+ and chrome.

### macos
```
brew install python portaudio
bash mac-linux/install.sh
bash launch.sh sim
```
stop with `bash launch.sh stop`.

### linux
```
sudo apt install python3 python3-venv python3-dev build-essential libportaudio2 portaudio19-dev libasound2-dev libjack-dev
bash mac-linux/install.sh
bash launch.sh sim
```

after about 20 seconds two chrome windows open: the video and the data page. if they do not, open <http://localhost:8780> and <http://localhost:8780/data.html> yourself. press **tab** in the video window for the full keyboard map (the computer keyboard is a playable instrument: `1`-`0` play the video's sound as samples, `q`-`p` play notes, space turns the house beat on and off).

headphones or speakers need to be the system default output before launching.

with the real hardware: see [`DOCUMENTATION.md`](DOCUMENTATION.md) section 7. the muse needs bluemuse on windows; on mac and linux `launch.sh` starts `muselsl stream` (installed by `install.sh`).

---

## the installation

the final presentation runs as two pieces on one windows laptop, with no video picture and no clip audio (`--no-clips`):

- **the instrument**: neurotone. synth, house beat, muse eeg, arduino knobs and the midi keyboard. the pcomp clips and their audio are left out. head tilt pans the sound only slightly (`PAN_DEPTH` in `neurotone_synth.py`) so both speakers always play.
- **the picture**: *neural continuum*, a particle visual made by grace (`NeuralContinuum_SingleScreen/`). it listens for osc on udp 7003, and `forward_osc.py` feeds it neurotone's live alpha, beta, theta, delta, heartbeat and head roll.

**start:** double-click `Launch Installation.cmd`. it starts the instrument with no windows, starts the visual and the forwarder, and opens the particles fullscreen on the second display (the tv) if there is one. `Launch Installation.cmd sim` runs it on fake data with nothing plugged in. **stop:** `Stop Installation.cmd`. press H in the page to hide its controls, alt+f4 to close it.

with no video window the computer keyboard no longer plays notes (that page handled them). the midi keyboard, the arduino and the muse still do. on the lpk25 the synth plays pitches from midi note 48 up, so press octave up if nothing sounds.

**two computers:** run `py -X utf8 launch.py --listen 0.0.0.0` on the visual machine, then `py forward_osc.py --host <its ip>` on the instrument machine. use `-X utf8` on windows, or the visual's receiver crashes on a "→" character.

**verified:** the whole chain (simulated data, then the real arduino, midi keyboard and muse reporting live) ran on this laptop. **not verified:** how the particles look and respond to a real head, three-screen frame rate with audio, the two-computer network path.

---

## how the pcomp assignment is built

physical computing is input, processing, output. this project does each on purpose.

| stage | what | where |
|---|---|---|
| **physical input** | 2 potentiometers, 1 button, the board's built-in gyroscope (arduino nano 33 iot) | `neurotone/arduino/eeg_music_controller.ino` |
| | muse 2 headband: 4-channel eeg, head motion, pulse | read by `neurotone/bridge/bridge.py` |
| | midi keyboard (akai lpk25) | `midi_to_osc.py` |
| **microcontroller to computer** | the arduino prints `pot1,pot2,button,gx,gy,gz` over usb serial, 20 times a second | sketch above |
| **processing** | raw eeg becomes alpha, beta, theta, delta band levels; head motion becomes pitch, roll, energy; pulse becomes bpm | `neurotone/bridge/bridge.py` |
| | everything flattened to osc messages on udp 7000 | `muse_to_td.py` |
| | a "director" picks the next clip from the player's state | `neurotone_synth.py` |
| **physical output** | sound: a synth plus chopped clip audio, in headphones | `neurotone_synth.py` |
| | picture: video plus particles, on two screens | `cinema_server.py`, `web/index.html`, `web/data.html` |

wiring (arduino): pot 1 centre pin to a0, pot 2 centre pin to a1, outer pins of both pots to 3.3 v and gnd. button between a6 and gnd (internal pull-up). the gyroscope is on the board, no wiring.

> the course brief itself is not reproduced here. if the brief lists specific deliverables, the table above is where to check each one off.

---

## how touchdesigner was used

touchdesigner is where the visuals started. **the finished piece does not run in it**; it runs in python and chrome. but the same data that drives the browser version can drive touchdesigner, and the repo keeps the touchdesigner files so anyone can build on them.

- python reads the muse and arduino and sends every value as osc on udp port 7000. touchdesigner has no muse or arduino support of its own, so this step is what makes the headband usable there.
- `touchdesigner/final.toe` is the newest patch: an osc in chop that turns each signal into a named channel, and a video file in. it only receives.
- `touchdesigner/build_neurotone.py` builds a whole particle, glow and synth network from one paste into the textport. raise `Master` to hear it.
- the other two `.toe` files are older versions, kept for history.

**which file is which, how to open each one, and why there are several: [`touchdesigner/README.md`](touchdesigner/README.md).**

---

## how it works

```
arduino --usb serial--> bridge.py --websocket 8765--> muse_to_td.py --osc udp--> neurotone_synth.py  (sound, picks clips)
muse 2 --bluemuse / muselsl (lsl)-> bridge.py                                       \--> cinema_server.py --websocket 8781--> video page + data page
midi keyboard ------------------------ midi_to_osc.py --osc udp---------------------> both of the above
                                                       \--osc udp 7000--> touchdesigner (final.toe)
```

`neurotone_run.py` starts all of it, restarts anything that dies, and writes logs to `logs/`.

what each input does:

| control | effect |
|---|---|
| pot 1 | steps the key (a to g), dark and muffled to bright |
| pot 2 | steps the register, dry to drenched in echo and reverb |
| button | starts and stops the hi-hats |
| moving the board | vibrato and shimmer, pitch bend up to 3 semitones |
| lean forward / back | quieter / louder |
| tilt left / right | pans the sound |
| alpha (calm) | wider melody, more light to give out |
| beta (alert) | faster, brighter melody, less light to give |
| pulse | a soft thump on each heartbeat |
| midi keys | play notes, hand resource to particle groups |

---

## what is open

nothing here is finished or fixed. this is where the pieces live, in case any of it is useful.

**the footage.** the pool is a list in `hypercinema_ready/manifest.json`. each clip can carry `"skip": true`. clips live in `hypercinema_ready/video_full/`, and `prep_videos.py` is what turned the originals into 1080p.

**the mappings.** which sensor moves which sound or picture is decided in `neurotone_synth.py` (the `Params` and render sections) and `web/index.html`. the lean directions of the muse were never confirmed on a real head, so `PITCH_SIGN` and `ROLL_SIGN` in `neurotone/bridge/bridge.py` may be backwards.

**the particle economy.** how unevenly resource is spread, how fast given light drains (about 7 seconds), and the palette are all in `web/index.html`.

**while it is running.** scale, key and tempo move from the keyboard (`n`, `c` `v`, `[` `]`). `tab` in the video window shows every key.

**touchdesigner.** `oscin1` carries every channel on port 7000, so any of them can go anywhere in a network.

**things that are not done:**
- the camera does not pan or push in toward the spotlight; only the light follows the rich particles
- the speech transcripts are machine-made and rough on old footage
- the visuals could be more artistic
- the td builder script has never run on a second machine (see below)

---

## the footage

106 pieces in `hypercinema_ready/manifest.json` (99 usable): sentence-length cuts, clips with no speech, and three protected whole clips. they are 1080p, cover-cropped, with their audio in `hypercinema_ready/audio/` and per-clip person masks in `hypercinema_ready/mask/` (used to put particles on the edges of people). transcripts are in `hypercinema_ready/transcripts.md`. these are personal recordings: please do not redistribute them.

---

## what is verified and what is not

tested on ryann's windows laptop: the arduino connects, the supervisor starts and restarts everything, and the synth and browser version run.

**not verified on a clean machine:** the macos and linux start scripts (`launch.sh`, `mac-linux/install.sh`, and the cross-platform edits to `neurotone_run.py`). they were written for those systems and checked only for syntax on windows. if something fails, the answer is in `logs/supervisor.log` and the log named after the piece that failed; please open an issue with it.

**not verified inside touchdesigner:** `build_neurotone.py` was only tested against a mock harness. some parameter names (instance colour, audio filter) were guessed and the script prints `[skip]` or `[fail]` for any that differ. if you see those lines, they are the exact things to fix. `final.toe` is a saved file and opens normally.

the muse lean directions were never confirmed on a real head.

---

## map of the repo

| path | what |
|---|---|
| `audio_demo/` | rendered sound sample |
| `hypercinema_ready/` | the clips, their audio, masks, manifest, transcripts |
| `touchdesigner/` | `final.toe` (ready-made project), `build_neurotone.py` (builds the network), older `.toe` files |
| `neurotone/` | arduino sketch (`arduino/`), eeg and serial bridge (`bridge/`), docs, an earlier p5.js version |
| `neurotone_synth.py` | sound engine and clip director |
| `muse_to_td.py`, `midi_to_osc.py` | osc senders |
| `cinema_server.py`, `web/` | the browser piece |
| `neurotone_run.py` | supervisor that starts and watches everything |
| `Launch / Stop / Status NeuroTone.cmd`, `Check Arduino.cmd` | windows buttons |
| `launch.sh`, `mac-linux/install.sh` | macos and linux buttons |
| `prep_videos.py`, `sentences.py`, `transcribe.ps1`, `make_masks.py` | footage prep tools |
| `requirements.txt` | python packages |
| `FINAL-PROJECT-DOCUMENTATION.md` | the written final project documentation |
| `DOCUMENTATION.md` | full controls, wiring, troubleshooting |

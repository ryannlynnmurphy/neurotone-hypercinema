# neurotone / hypercinema

a video instrument you play with your body.

a muse 2 headband, a home-built arduino controller and a midi keyboard drive a synth and a screen of found video. the picture and the sound are the same material: every clip is both what you see and a sample the synth plays.

made by ryann lynn murphy for physical computing (pcomp) and hypercinema, nyu itp, fall 2026.

**hear it right now, no setup:** [`audio_demo/neurotone-demo.wav`](audio_demo/neurotone-demo.wav) (90 seconds of the synth alone, driven by slowly moving fake sensor data. no clips, no live playing).

---

## contents

1. [what it is](#what-it-is)
2. [run it in five minutes](#run-it-in-five-minutes)
3. [how the pcomp assignment is built](#how-the-pcomp-assignment-is-built)
4. [how touchdesigner was used](#how-touchdesigner-was-used)
5. [how it works](#how-it-works)
6. [everything you can iterate on](#everything-you-can-iterate-on)
7. [the footage](#the-footage)
8. [what is verified and what is not](#what-is-verified-and-what-is-not)
9. [map of the repo](#map-of-the-repo)

---

## what it is

the piece is about whose story gets told and how, and what resources mean for how people are perceived. the clips are personal recordings (iphone videos and screen recordings, cut into sentences at the pauses). on screen, a field of particles is born on the edges of the people in the footage. each particle carries a hidden amount of "resource". a few hold almost all of it, the rest hold almost none. the rich ones are large, bone-white and sharp, and pull a spotlight toward themselves. the poor ones are small, slate-blue and dim, and drift to the edges. playing the instrument hands resource to some particles and takes it from others, because the total is fixed. whoever is given light is seen; everyone else sinks.

what you see and hear:
- **screen 1:** the video, with the particle economy and glitch effects drawn over it. hard cuts only, no fades, no black.
- **screen 2:** a data page showing the instrument being played (dials, button, board motion, head position, a piano, brain-wave and pulse graphs).
- **headphones:** a slow minor-pentatonic melody over a drone, a house beat that comes and goes, and the video's own sound chopped into samples.

the full written project documentation (concept, the arduino sketch line by line, the brain-signal caveats, ai disclosure) is in [`FINAL-PROJECT-DOCUMENTATION.md`](FINAL-PROJECT-DOCUMENTATION.md). controls, wiring and troubleshooting: [`DOCUMENTATION.md`](DOCUMENTATION.md).

---

## run it in five minutes

you do not need the hardware. every start command has a **sim** mode that sends fake sensor data, so the whole piece runs on a laptop with nothing plugged in.

the clips are already in this repo (`hypercinema_ready/`, about 740 mb). clone it, or use the green **code** button, then **download zip**.

### windows
```
py -m pip install -r requirements.txt
"Launch NeuroTone.cmd" sim
```
double-click `Launch NeuroTone.cmd` (without `sim`) for the real hardware. stop with `Stop NeuroTone.cmd`. you need python 3.10+ and chrome.

### macos
```
bash mac-linux/install.sh
./launch.sh sim
```
`brew install python portaudio` first if you do not have them. stop with `./launch.sh stop`.

### linux
```
sudo apt install python3 python3-venv libportaudio2 portaudio19-dev libasound2-dev libjack-dev
bash mac-linux/install.sh
./launch.sh sim
```

after about 20 seconds two chrome windows open: the video and the data page. if they do not, open <http://localhost:8780> and <http://localhost:8780/data.html> yourself. press **tab** in the video window for the full keyboard map (the computer keyboard is a playable instrument: `1`-`0` play the video's sound as samples, `q`-`p` play notes, space turns the house beat on and off).

**headphones or speakers must be the system default output before you launch.**

with the real hardware: see [`DOCUMENTATION.md`](DOCUMENTATION.md) section 7. the muse needs bluemuse on windows. on mac and linux `launch.sh` starts `muselsl stream` for you (installed by `install.sh`).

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

touchdesigner was the first place the visuals were built, and a separate touchdesigner version exists for the hypercinema class. **the final pcomp piece does not run in touchdesigner**; it runs in python and chrome (see the end of this section for why). in the touchdesigner version, td is the **visual receiver**. it never touches the sensors itself.

1. **sensors to osc, outside touchdesigner.** python (`muse_to_td.py`) reads the muse and arduino through the bridge and re-sends every value as osc messages to udp port **7000**. touchdesigner has no muse or arduino support of its own, so this step is what makes the headband usable in td at all. run it with `--simulate` for fake data.
2. **one osc in chop.** [`touchdesigner/final.toe`](touchdesigner/final.toe) has a single **osc in chop (`oscin1`, port 7000)**. each osc address becomes one named channel, for example `neuro/eeg/alpha`, `neuro/controller/pot1`, `midi/last_note`. a select chop (`all_of_muse_arduino_`) pulls them all together. every other part of the patch reads those channels.
3. **a video file in.** `moviefilein1` plays a clip. it points at a path on ryann's laptop, so change it to one of the files in `hypercinema_ready/video_full/`.
4. **the builder script.** [`touchdesigner/build_neurotone.py`](touchdesigner/build_neurotone.py) builds a complete generative network inside td from scratch. paste this into the textport (alt+t):
   ```
   exec(open(r'<path to this repo>\touchdesigner\build_neurotone.py').read())
   ```
   it creates `/project1/neurotone` containing:
   - **osc in chop** on port 7000
   - **script chop `particles`**: a numpy particle system (3000 particles) driven by alpha, beta, theta and delta, head tilt, pulse and raw eeg
   - **geometry comp** that instances a small sphere once per particle (position, size and colour come from the script chop's channels), rendered by a **render top** with a camera
   - **feedback top + transform + level** loop for trails, **blur + level + composite (add)** for glow. two custom parameters on the container, `Trails` and `Glow`, control them
   - **select / trail / chop to top** that draws the four raw eeg electrodes (tp9, af7, af8, tp10) as a live scope
   - **a synth made of td audio chops:** a script chop turns the data into chord frequencies, 8 audio oscillator chops (triangle and sine) are mixed, run through an audio filter chop (low-pass, cutoff from the data), a math chop for gain, and an **audio device out chop**
5. **to hear the music inside touchdesigner:** after building, open `/project1/neurotone`, and raise the **`Master`** parameter above 0. it starts at 0 so nothing blasts out when you open it. the td synth is a simpler cousin of the python synth, not an exact copy.

why the final piece runs in a browser: touchdesigner non-commercial caps images at 1280x720, and the osc link between the machines kept dropping during class. the browser version (`web/index.html`, webgl) draws at the screen's real resolution and plays the video itself. both versions listen to the same osc data, which is why swapping between them is easy. `touchdesigner/old_*.toe` are earlier states, kept for reference.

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

## everything you can iterate on

easy, no code:
- remove a clip: set `"skip": true` on it in `hypercinema_ready/manifest.json`
- swap in your own footage: drop clips in `hypercinema_ready/video_full/` and list them in the manifest (`prep_videos.py` does the cropping to 1080p)
- change the scale, key or tempo while playing: `n` scale, `c` `v` key, `[` `]` tempo (press tab in the video window for all keys)

small code:
- **mappings:** which sensor drives which sound or visual (`neurotone_synth.py`, the `Params` and render sections; `web/index.html`)
- **lean direction feels reversed:** flip `PITCH_SIGN` / `ROLL_SIGN` in `neurotone/bridge/bridge.py`
- **the particle economy:** how heavy-tailed resource is, how fast light drains (about 7 seconds), the palette (`web/index.html`)
- **touchdesigner:** wire any `oscin1` channel into your own network. a good first experiment is `neuro/eeg/alpha` into a noise top's amplitude

open problems (not done yet):
- the camera does not pan or push in toward the spotlight; only the light follows the rich particles
- the speech transcripts are machine-made and rough on old footage
- the visuals could be more artistic
- the td builder script has never been run on a second machine (see below)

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

# NeuroTone: documentation

A video installation you play with your body. A Muse 2 headband, a home-built Arduino controller and a MIDI keyboard drive a synth and a screen of found video. The picture and the sound are the same material: every clip is both what you see and a sample the synth plays.

## 1. What it is

**Concept.** The piece is about whose story gets told and how, and what resources mean for how people are perceived. The clips are personal recordings (iPhone videos and screen recordings, cut into sentences at the pauses). On screen, a field of particles is born on the edges of the people in the footage. Each particle carries a hidden amount of "resource". A few hold almost all of it and the rest hold almost none. The rich ones are large, bone-white, sharp and long-trailed, and they pull a spotlight toward themselves. The poor ones are small, slate-blue, soft and dim, and they drift to the edges. Playing the instrument hands resource to some particles and takes it from others, because the total is fixed. Whoever is given light is seen; everyone else sinks.

**What the audience sees and hears.**
- Screen 1: the video, with the particle economy and glitch effects drawn over it.
- Screen 2: a data page showing the instrument being played (dials, button, board motion, head position, a piano, brain-wave and pulse graphs).
- Headphones or speakers: a slow minor-pentatonic melody over a drone, a house beat that comes and goes, and the video's own sound chopped into samples.

## 2. Parts

| Part | Role |
|---|---|
| Arduino Nano 33 IoT | Controller: 2 potentiometers, 1 button, built-in gyroscope |
| Muse 2 headband + BlueMuse | EEG (brain bands), head motion, pulse, streamed over Lab Streaming Layer |
| MIDI keyboard (Akai LPK25) | Plays notes, adds to the visuals |
| Windows laptop, headphones | Runs everything (Python, Chrome) |

**Wiring (Arduino).** Pot 1 centre pin to A0, pot 2 centre pin to A1; outer pins of both pots to 3.3 V and GND. Button between A6 and GND (internal pull-up, so pressed = connected to GND). The gyroscope is the LSM6DS3 on the board itself (library `Arduino_LSM6DS3`); no wiring. The sketch is `neurotone/arduino/eeg_music_controller.ino`. It prints one line 20 times a second over USB serial at 115200 baud: `pot1,pot2,button,gx,gy,gz` (pots 0 to 1023, button 1 while pressed, gyro in degrees per second).

## 3. How the signals flow

```
Arduino --USB serial--> bridge.py --WebSocket 8765--> muse_to_td.py --OSC UDP--> neurotone_synth.py (sound, picks clips)
Muse 2 --BlueMuse (LSL)-> bridge.py                                              \--> cinema_server.py --WebSocket 8781--> video page + data page
MIDI keyboard ------------------------ midi_to_osc.py --OSC UDP---------------->  both of the above
```

- `neurotone/bridge/bridge.py` reads the Arduino (auto-finds the board by its USB ID, reconnects if unplugged) and the Muse streams, turns raw EEG into alpha, beta, theta and delta band levels, head motion into pitch/roll/energy, and pulse into BPM.
- `muse_to_td.py` re-sends everything as OSC messages.
- `neurotone_synth.py` is the audio engine and the "director": it chooses which clip plays next from the player's state, plays it to the end, and tells the page what is playing.
- `cinema_server.py` serves the pages on port 8780 and pushes live state to them about 30 times a second.
- `midi_to_osc.py` forwards the keyboard.
- `web/index.html` is the video page (WebGL); `web/data.html` is the data page.
- `neurotone_run.py` starts and supervises all of the above (section 7).

## 4. Controls: what does what

### Arduino
| Control | Effect |
|---|---|
| Pot 1 | Steps through the key (A B C D E F G) and sweeps the sound from dark and muffled (left) to bright (right). Each step plays a bell. |
| Pot 2 | Steps through five registers and sets echo and reverb from dry (left) to drenched (right). Each step plays a low bell. |
| Button | Starts the hi-hats (crash, then 16th-note hats with open hats on the offbeats). Press again to stop. |
| Moving or twisting the board | Adds vibrato and shimmer to the melody, pushes the mood toward "party", and bends the pitch up to 3 semitones. |

### Muse 2
| Signal | Effect |
|---|---|
| Lean forward / back | Quieter / louder (the video's sound follows too) |
| Tilt left / right | Pans the sound left / right |
| Head movement | Vibrato depth; turning adds octave shimmer |
| Alpha (calm) | Wider melody range, louder drone, more light to give in the visuals |
| Beta (alert) | Faster, brighter melody; less light to give |
| Theta / delta | Echo amount and note length / reverb size |
| Pulse | A soft thump on each heartbeat; sets vibrato speed |
| Overall calm / alert | Chooses the next clip (calm clips vs. intense ones) |

### MIDI keyboard
Keys from C3 up play those pitches (bent by the board's twist). The ten low keys from C2 add drum layers. Each note hands resource to the particle group for that pitch class; the player's notes weigh more than the machine's own.

### Computer keyboard (press **Tab** in the video window for the on-screen list)
`1`-`0` play the video's sound as samples; `Q`-`P` play synth notes; `A`-`;` toggle drum layers; **Space or B** turn the house beat off and on; `\` drop; `'` stutter the video; `Z X` octave; `C V` key; `N` scale; `M , . /` bend, echo throw, reverb flood; `Enter` mood; `[ ]` tempo; `F11` full screen.

## 5. The visuals in detail

- **Particles** are born on the edges of the people in each clip (using per-clip person masks) and live in a CPU simulation with about 2200 particles.
- **Resource** is heavy-tailed and fixed in total: granting some particles light takes it from others, and given light drains back over about 7 seconds.
- **Rich vs. poor:** size, brightness, sharpness, trail length and pull toward the centre all rise with resource; poor particles are small, dim, short-trailed and pushed outward by the beat.
- **Spotlight:** a soft light slowly follows the weighted centre of the rich particles; outside it the picture drops to about half brightness and loses colour (never black).
- **Muse:** alpha raises the total light available and widens the spotlight; beta lowers it.
- **Palette:** bone white and slate only, plus the chrome on the people in the footage.
- Hard cuts between clips; no fades, no black gaps.

## 6. The footage

The pool is in `hypercinema_ready/manifest.json`: sentence-length pieces cut at pauses from the original recordings, plus clips with no speech, played at 1080p with their audio. A clip can be removed by setting `"skip": true` on it in the manifest (currently 99 usable of 106; backups of earlier manifests are in the same folder). Transcripts, made with Windows' built-in speech recognizer and rough on old footage, are in `hypercinema_ready/transcripts.md`.

## 7. Running it

**Before:** Arduino and MIDI keyboard plugged in, headphones set as the Windows default output, Muse on, BlueMuse installed.

1. Double-click **`Launch NeuroTone.cmd`** (add `sim` for fake sensor data with nothing plugged in).
2. After about 20 seconds the video window and the data window open. Drag them to their screens; `F11` makes the video fullscreen.
3. In BlueMuse, make sure the Muse is streaming (the launcher asks BlueMuse to start and nudges it once a minute). Put the headband on and wait 10 to 20 seconds for the signal to settle.
4. To stop: **`Stop NeuroTone.cmd`**.

Other tools: **`Status NeuroTone.cmd`** (what is running, whether the Arduino and Muse are connected), **`Check Arduino.cmd`** (stops NeuroTone and listens to the board for 5 seconds; it should say GOOD with about 100 lines).

**How it stays running.** `neurotone_run.py` starts everything hidden, in order, each writing its own log in `logs\`. It restarts any piece that dies (waiting 1, 2, 5, then 10 seconds), checks every 15 seconds that the server and the bridge still answer and restarts one that has hung, stops leftovers from earlier runs and the Arduino IDE's serial monitor (which locks the COM port), and keeps Windows from sleeping. The synth reopens its audio output if the headphones are unplugged, and ignores bad sensor values. The page recovers from a bad frame and reloads itself if the GPU resets. Logs are capped at about 5 MB each.

## 8. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| "Access is denied" on COM3 | Something else holds the port: the Arduino IDE serial monitor or plotter, or an old run. Close the IDE's monitor, or run `Stop NeuroTone.cmd`, then launch again. |
| Arduino not found | Try another USB cable (many are charge-only). `Check Arduino.cmd` lists the ports Windows sees. |
| No sound | Set the headphones as the Windows default output, then relaunch (the synth reads the default device at start and when it reconnects). |
| Muse "electrodes are not touching skin" | Headband not on or not snug; push hair away from the forehead and behind the ears. |
| Muse "waiting" | In BlueMuse press Start Streaming; check the headband is on and Bluetooth is on. |
| Video window blank or frozen | Close it and run `Launch NeuroTone.cmd` again, or open `http://localhost:8780`. |
| Something stopped | Open `logs\supervisor.log` (what was restarted and when) and the log named after the piece. |

## 9. Known limits (honest list)

- Muse lean and tilt directions were set from the original NeuroTone mapping; if forward/back or left/right feel reversed in the room, it is a one-line sign flip (`PITCH_SIGN` / `ROLL_SIGN`).
- The slow memory growth of the bridge (about 0.3 MB per minute) means a restart is sensible after many hours.
- The camera does not yet pan or push in toward the spotlight; only the light follows the rich particles.
- Speech transcripts are machine-made and imperfect.

## 10. File map

| File or folder | What it is |
|---|---|
| `Launch NeuroTone.cmd`, `Stop NeuroTone.cmd`, `Status NeuroTone.cmd`, `Check Arduino.cmd` | The four buttons |
| `neurotone_run.py` | Supervisor |
| `neurotone/bridge/bridge.py` | Arduino and Muse in, features out |
| `neurotone/arduino/eeg_music_controller.ino` | Arduino sketch |
| `muse_to_td.py`, `midi_to_osc.py` | OSC senders |
| `neurotone_synth.py` | Sound engine and clip director |
| `cinema_server.py`, `web/index.html`, `web/data.html` | Server, video page, data page |
| `hypercinema_ready/` | Clips, audio, masks, manifest |
| `logs/` | Runtime logs and `status.json` |
| `NeuroTone.toe` | Separate TouchDesigner version (for the hypercinema class), not used here |
| `web/index.html.bak_before_theme_20261207` | The page before the resource-economy visuals |

## 11. To add before you hand this in

Things only you can supply: a photo of the board and wiring, a photo or recording of the piece running on two screens, the names and dates for credits, and your own artist's statement (section 1 is a draft built from what you told me; reword it in your voice).

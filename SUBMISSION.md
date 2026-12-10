# Interactive Narrative Experience: submission guide

**Project:** neurotone / hypercinema, final installation
**Made by:** Ryann (instrument, sound, sensors, integration) with Grace (the *Neural Continuum* particle visual)

This page answers the assignment in the order it was asked. Every item links to the file where the answer lives.

| The assignment asks for | Where to find it |
|---|---|
| **Narrative Objects**: what they represent, how they combine | [1. The narrative objects](#1-the-narrative-objects) |
| **Audience Path**: how people move through it, what is fixed and what is random | [2. The audience path](#2-the-audience-path) |
| **Workflow documentation**: sketches, system diagrams, iteration logs | [3. Workflow documentation](#3-workflow-documentation) |
| **Photo and video documentation** | [4. Photo and video](#4-photo-and-video-documentation) |
| What was installed in the final session, and how to run it | [5. The final installation](#5-the-final-installation) |

---

## 1. The narrative objects

There are three objects. None of them is a story told in words; the story is in how they answer one another.

1. **The body's signals.** A Muse 2 headband (brain waves, pulse, head tilt), an Arduino board with two dials, a button and a motion sensor, and a MIDI keyboard. These are the only inputs. Whoever wears the headband and touches the controls is the storyteller; nothing is pre-recorded.
2. **The sound.** A synth, a house beat that comes and goes, and a slow minor-pentatonic melody, all shaped live by those signals. Heard on two speakers.
3. **The particle field.** Grace's *Neural Continuum* (`NeuralContinuum_SingleScreen/`), shown on a TV. Brain-wave bands set how fast the field turns, how bright it is, how far its radial field reaches and how much structure it grows. A real heartbeat sends out a ring. Head roll moves the particles.

**What they represent.** The piece is about whose story gets told and how, and what resources mean for how people are perceived. The first version of this project (the physical-computing class) drew a field of particles that each carried a hidden amount of "resource": a few held almost everything, the rest almost nothing, and whoever was given light was seen. For this installation the personal footage from that version was taken out on purpose. What is left is the person in the room: their signals are the material, the sound and the light are what the room makes of them.

**How they combine.** One person's signals drive both the sound and the picture at once, so the two always agree and can never be tuned to disagree. Which one you notice first (the sound, or the light turning) changes what the piece feels like. The mapping between signal and sound or picture is fixed. See [`FINAL-PROJECT-DOCUMENTATION.md`](FINAL-PROJECT-DOCUMENTATION.md), "What each reading does in the piece" and "The brain signal: what it does and what it doesn't".

## 2. The audience path

Two roles, both physical:

- **The player** puts on the headband and headphones or stands at the instrument. They move their head (volume and tilt), turn the two dials (key and register), press the board's button (hi-hats), and play the MIDI keyboard.
- **The audience** watches the TV and listens to the speakers. They see and hear the player's choices and body.

**Predetermined (my decisions):**
- Which signal controls which sound or picture (the mappings in `neurotone_synth.py` and Grace's `live-mapping.mjs`).
- The scale the melody is played in, the house beat, the sound palette, the particle design.
- The physical layout: one TV, two speakers, the instrument within reach of the player.
- No video, no spoken clips in this cut.

**Random, or outside my control:**
- The player's brain waves and pulse. They are different for every person and every minute, and the signal quality changes with fit of the headband.
- How a person chooses to move, and how long they stay.
- The melody is generated inside the scale. It is not scripted note by note.
- The headband needs about a minute to settle at the start. During that time the brain-wave visuals sit at neutral.

Meaning is built by the player and the audience watching what the player's body does to the room. See the "Controls" section of [`DOCUMENTATION.md`](DOCUMENTATION.md) for every control.

## 3. Workflow documentation

**System diagram.**

```mermaid
flowchart LR
  M[Muse 2 headband<br/>EEG, pulse, head motion] -->|BlueMuse, LSL| T[muse_to_td.py]
  A[Arduino Nano 33 IoT<br/>2 dials, button, motion] -->|USB serial| B[NeuroTone bridge<br/>WebSocket :8765]
  K[MIDI keyboard LPK25] --> MO[midi_to_osc.py]
  T -->|OSC :7001| S[neurotone_synth.py]
  B --> T
  MO -->|OSC :7001| S
  S --> SP[Two speakers]
  B -->|processed data| F[forward_osc.py]
  F -->|OSC :7003| G[Grace's receiver<br/>bridge.py]
  G -->|WebSocket :8766| V[Neural Continuum page]
  V --> TV[TV]
```

**Evidence of process and iteration:**

| What | File |
|---|---|
| Written project documentation (concept, wiring, the Arduino sketch line by line, caveats, AI disclosure) | [`FINAL-PROJECT-DOCUMENTATION.md`](FINAL-PROJECT-DOCUMENTATION.md) |
| Controls, wiring, troubleshooting, known limits | [`DOCUMENTATION.md`](DOCUMENTATION.md) |
| Accessibility design, what was and wasn't verified, what didn't work | [`neurotone/docs/PROJECT-DOCUMENTATION.md`](neurotone/docs/PROJECT-DOCUMENTATION.md) |
| Architecture audit and change log | [`neurotone/docs/architecture_review.md`](neurotone/docs/architecture_review.md) |
| Dated dev reports: bugs, changes, plans | [`neurotone/DEV-REPORT-2026-11-23.md`](neurotone/DEV-REPORT-2026-11-23.md), [`neurotone/MORNING-REPORT-2026-11-24.md`](neurotone/MORNING-REPORT-2026-11-24.md) |
| Why the piece moved out of TouchDesigner into a browser page | [`touchdesigner/README.md`](touchdesigner/README.md) |
| Arduino firmware | [`neurotone/arduino/eeg_music_controller.ino`](neurotone/arduino/eeg_music_controller.ino) |
| Grace's visual: setup, live OSC mapping, validation | [`NeuralContinuum_SingleScreen/LIVE_OSC_SETUP.md`](NeuralContinuum_SingleScreen/LIVE_OSC_SETUP.md), [`VALIDATION.txt`](NeuralContinuum_SingleScreen/VALIDATION.txt) |
| Full history of every change, with dates | the [commit log](https://github.com/ryannlynnmurphy/neurotone-hypercinema/commits/main) |

**How the concept evolved, in short:**
1. A TouchDesigner version fed by the Muse (`touchdesigner/`), which kept dropping its link and capped image size.
2. A browser version with a video-and-particle picture, with personal footage chopped into samples. Hard cuts only, no fades.
3. The installation: the footage is removed, the instrument stays, and the picture is replaced by Grace's *Neural Continuum*, fed over OSC by a forwarder.

## 4. Photo and video documentation

Photos and video of the installation in use show classmates, so they are not published in this public repository. They are included in the Brightspace submission. This repository documents the objects and the workflow. For a picture of the system, see the diagram above and the "what you see and hear" section of the [README](README.md#what-it-is).

## 5. The final installation

Windows laptop, Muse 2, Arduino, MIDI keyboard, two speakers on the headphone output, one TV as a second display.

- **Start:** double-click [`Launch Installation.cmd`](Launch%20Installation.cmd). It starts the instrument with no video and no clip audio, starts Grace's visual and the forwarder, and opens the particles fullscreen on the TV. In BlueMuse, press Start Streaming first.
- **Stop:** double-click [`Stop Installation.cmd`](Stop%20Installation.cmd).
- Details, the two-computer option and troubleshooting are in the [README](README.md#the-installation).

**Honest limits.** The Muse's lean directions were never confirmed on a real head, so tilt could be backwards. The brain-wave readings are a rough signal and are not a measurement of any mental state. Frame rate with three screens and audio together was not stress-tested. Grace's visual and the instrument were tested together on one laptop. The two-computer network path was not tested. The full list is in [`DOCUMENTATION.md`](DOCUMENTATION.md) under "Known limits".

**Credits.** Instrument, sensors, sound, integration: Ryann. *Neural Continuum* visual: Grace. AI assistance (Claude) was used for coding and documentation; see "Credits and AI disclosure" in [`FINAL-PROJECT-DOCUMENTATION.md`](FINAL-PROJECT-DOCUMENTATION.md).

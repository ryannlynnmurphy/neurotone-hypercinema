# NeuroTone: a brain-and-body instrument for accessible music-making

**Final project documentation**

NeuroTone is a playable generative synthesizer that a person steers with whatever parts of their body they can reliably use: head movement, a hand twist, two knobs, a button, their pulse, and (as a slow background colour) their EEG. It pairs a Muse 2 headband with an Arduino Nano 33 IoT and a Web Audio synth, and shows what is happening in real time on a p5.js interface.

> **Status in one line:** the system is built, tested in software (70 bridge tests, 21 music tests) and runs end to end in simulation. It has **not yet been user-tested with disabled musicians**, and parts of the sound design have not been heard on real speakers. Section 9 is explicit about this. Everything about accessibility below is a design argument and a set of scenarios to test, not evidence of outcomes.

---

## At a glance: what it looks like and what you do

*(For a reader who has never seen it.)*

A person sits with a Muse headband on and, optionally, a small Arduino board in one hand with two knobs and a button on a breadboard in front of them. A laptop (or a projector, in a presentation) shows a dark screen with a warm amber accent: a live spectrum and waveform that move with the sound, plus small meters showing each input (nod, tilt, hand twist, pulse, EEG bands).

They press **Start audio** and the instrument begins playing a slow, chord-based generative texture. From there:

- **Nodding** makes it softer or louder, **tilting** the head moves the sound left and right, **looking down** adds echo, and **turning** adds a shimmering octave.
- **Twisting the hand-held board** bends the pitch up or down, while the **knobs** change the chord and register and the **button** pauses or resumes.
- **Their pulse** speeds up or slows the vibrato, and can be heard as a soft heartbeat if they switch that on.
- **Their EEG** gently shifts the sound's colour (detune, echo, filter). It is subtle on purpose.

An onlooker can see the player's body move and hear the sound respond. A person who can't use one input (say, their hands) still gets a playable instrument from the others.

> **Media to capture before submitting** (the guide asks for these, and I can't produce them): a photo of the full setup; a short video of someone playing it with head only; a short video with hands only; a screen recording of the interface in use; a photo of the breadboard and a hand-drawn or Fritzing circuit diagram; a photo of the Muse worn correctly. Add each under the section it supports, with a caption saying what the person is doing.

---

## 1. Why this exists

Most instruments assume two working hands, fine finger control, precise timing, and the ability to read notation or look at a screen. That excludes many people: those with motor disabilities (cerebral palsy, spinal cord injury, ALS, arthritis, tremor, limb difference), people with chronic pain or fatigue who can't sustain repetitive motion, and people who need to switch between abilities from day to day.

Adaptive music technology already exists, but it usually commits to **one input method** (a switch, a gaze tracker, a single sensor). If that method stops working for the person, because of fatigue, a bad day, or a progressive condition, the instrument stops working.

NeuroTone's approach is **many small, redundant, low-effort inputs that all feed the same music**, so that a person can play with any one of them, any subset, or a different subset tomorrow.

## 2. Design principles

1. **No input is mandatory.** Every control is optional. The instrument plays with the Muse alone, the Arduino alone, or neither (Simulate mode).
2. **Gross movement, not fine movement.** A nod, a head tilt, a wrist twist, and a single large button replace keys, strings and frets. The hand gyro measures rotation speed, so it responds to a whole-hand or forearm turn, not a precise finger gesture.
3. **Music that can't be played wrong.** Pitch is quantised to a musical key via chord and register zones with hysteresis (the Arduino knobs choose among seven chord degrees and five registers). A shaky or imprecise movement still lands on a musical note. Bends are limited (+/-300 cents from the hand gyro), so expressive input can't wander far out of tune.
4. **Passive input is never required.** EEG is used only as a slow, noisy timbre colour (detune, echo, filter). It does not choose notes and does not control volume. A person who cannot or does not want to wear EEG loses nothing essential.
5. **Honest about the brain.** NeuroTone does not read minds, emotions, or intent, and the interface never claims to. See section 7.
6. **One person, one instrument, their own scale.** Two influence sliders (**EEG influence**, **Body influence**) let a player or helper dial each channel up or down independently, so the instrument can be tuned to a person's range of movement rather than the other way round.
7. **Local and private.** Everything runs on the user's own machine. Nothing is sent to a server.

## 3. How it works

```
 Muse 2 headband --Bluetooth--> BlueMuse --LSL--+
   EEG (4 ch), PPG pulse,                       |
   accelerometer, gyroscope                     v
                                         bridge/bridge.py  --WebSocket-->  p5 page
 Arduino Nano 33 IoT --USB serial-------->  (filtering, features,          (music.js mapping,
   2 knobs, button, gyro                      calibration, hold/fade)       audio.js synth,
                                                                            sketch.js display)
```

- **Bridge** (`bridge/bridge.py`): reads the Muse over LSL and the Arduino over serial, cleans the signals, and streams one JSON frame per tick over `ws://127.0.0.1:8765`.
- **Mapping** (`p5/music.js`, `soundParams`): turns the inputs into sound parameters. This is the one place to edit if you want a different mapping for a different user.
- **Synth** (`p5/audio.js`): a Web Audio chord/oscillator voice with filter, echo, vibrato, pan and a compressor.
- **Interface** (`p5/sketch.js`): drawn entirely in p5.js, with a 32-band spectrum and waveform of the real audio output and meters for each input.
- **App** (`app/neurotone.py`): packages it all as `NeuroTone.exe`.

### Input to sound mapping

| Input | What the person does | Controls | Effort / precision needed |
|---|---|---|---|
| Arduino pot 1 | turn a knob | chord degree (7 zones) | low; coarse zones |
| Arduino pot 2 | turn a knob | register (5 zones) | low; coarse zones |
| Arduino button | press one large button | play / pause | single press |
| Arduino gyro | twist the hand-held board | pitch bend, +/-300 cents | gross rotation |
| Muse head nod | nod down / level / up | loudness: soft, medium, loud | gross head movement |
| Muse head tilt | tilt left or right | stereo pan | gross head movement |
| Muse looking down | look down | more echo | gross head movement |
| Muse movement | any head motion | vibrato depth | none (incidental) |
| Muse turning | turn the head | octave-up shimmer, wider detune | gross head movement |
| Muse pulse (PPG) | none | vibrato speed 3-7 Hz; optional heartbeat thump | none (passive) |
| EEG alpha / theta / beta | none | detune width / echo / filter cutoff | none (passive) |

## 4. Accessibility scenarios

These are **design scenarios** that describe how the existing inputs could be combined. They are hypotheses to test with real users and their occupational therapists, music therapists, or teachers, not results.

### A. Limited or no hand function (e.g. high spinal cord injury, ALS, severe arthritis)
- **Use:** the Muse only. Nod for loudness, tilt for pan, look down for echo, turn for shimmer. Heartbeat and EEG add colour with no effort.
- **Gap:** with no Arduino there are currently no chord or register controls, so pitch material would have to come from a preset or a helper. A head-driven chord selector is the highest-priority next feature (section 10).

### B. Good hand function but no or little head control (e.g. some cerebral palsy presentations, neck pain)
- **Use:** the Arduino only: two knobs for chord and register, a button for play/pause, a hand twist for expression. Set **Body influence** to zero.
- **Note:** knobs need only a coarse turn to move between zones, and the hysteresis prevents flicker between zones from a tremor.

### C. Tremor or unsteady movement
- **Why it suits:** pitch is quantised to chord zones with hysteresis, the gyro has a rest-noise deadband (8 deg/s), and parameters are smoothed. Small involuntary movement is largely absorbed rather than heard as wrong notes.
- **Caveat:** vibrato depth follows head movement, so involuntary head motion will add vibrato. Setting **Body influence** low reduces it. Per-input strength controls would be better (section 10).

### D. Fatigue or fluctuating conditions (e.g. MS, chronic fatigue, chronic pain)
- **Why it suits:** the player can drop from a rich multi-input performance to a single button press mid-session, and the music keeps going. Play/pause is one press, and the synth is generative, so the music continues without continuous input.

### E. Non-verbal or minimally communicative players, music therapy settings
- **Use:** a therapist can set up the inputs that fit the person, and the person's own pulse becomes audible through **Hear heartbeat**. The visual spectrum shows cause and effect between movement and sound.
- **Caveat:** this is an exploratory use. Any claim of therapeutic benefit would need proper study. NeuroTone makes no such claim.

### F. Deaf and hard-of-hearing players or audiences
- The interface already shows a live spectrum and waveform of the real audio output, so sound is visible.
- **Gap:** there is no haptic output yet. Vibration feedback (a bass shaker, a haptic cushion, or a wearable) driven by the same audio is a natural extension.

### G. Performance and audience
- Because the controls are large movements, an audience can see the performer's body drive the sound. A planned speaker mode (fullscreen visualisation, per-speaker routing) is intended to make this legible to a room.

## 5. Accessibility features that exist today

- Works with any subset of its inputs, or with none (**Simulate** mode, `NeuroTone.exe --simulate`).
- Coarse quantised controls with hysteresis, so imprecise input still sounds musical.
- Rest-noise deadband and smoothing on the gyro and EEG-derived values.
- Separate **EEG influence** and **Body influence** sliders.
- Single-key shortcuts: Space (play/pause), C (calibrate), R (record).
- Live visual representation of the audio (spectrum and waveform).
- Heartbeat sonification option (**Hear heartbeat**).
- Graceful degradation: when the EEG contact is bad, values hold for 1 s, fade to neutral over 3 s, and recover over 1.5 s, rather than freezing or jumping. The interface says "No EEG reading: the electrodes are not touching skin".
- Fully local: no account, no network, no cloud.
- Recording and replay of sessions (`R` key, `--replay`), so a setup can be reviewed and tuned offline without the person present, which reduces fatigue during tuning.

## 6. Known accessibility gaps (be upfront with users and reviewers)

- **Screen readers:** the whole interface is drawn on a p5.js canvas, so it exposes no accessible text. Blind and low-vision users cannot currently operate the setup UI independently. Audio is the primary output, but the controls (Start audio, Calibrate, sliders) are not reachable with assistive technology.
- **Setup requires a sighted, mouse-capable helper.** Start audio, Calibrate and the sliders are mouse-driven. Only three keyboard shortcuts exist.
- **No switch-access input.** A single external switch (the standard adaptive device) is not yet supported. The Arduino button is the closest equivalent.
- **No haptic output** for deaf or deaf-blind players.
- **Visual contrast and text size** have not been audited against WCAG. Text is 12-15 px.
- **Photosensitivity:** the spectrum animates in real time. It has not been checked against flash-rate guidance. Do not demo to photosensitive users without checking.
- **Sensor comfort and fit:** the Muse headband and wet-contact electrodes can be uncomfortable for sensory-sensitive users, and fit varies with head shape, hair type and head coverings. Hair, skin contact and some assistive headgear can degrade EEG. Nobody has tested this yet.
- **Wheelchair and mounting:** the Arduino board is hand-held and unmounted. A mounted or strapped enclosure is needed for people who cannot grip.
- **Fixed mapping:** the mapping is in code. A person cannot reassign which movement does what without editing `music.js`.
- **Windows only**, and it depends on BlueMuse for the Muse connection.

## 7. Ethics: what the EEG does and does not do

- **EEG here is a slow, noisy colour input**, not a mind-reading channel. Alpha, theta and beta band power from a four-electrode consumer headband is strongly affected by contact quality, muscle activity, blinks and movement.
- NeuroTone does **not** infer emotion, attention, mental state, intent, or diagnosis, and the interface should never present it that way. This matters most for disabled users, who are too often subject to claims that technology can "read" or "fix" them.
- EEG deliberately has **no control over pitch or volume** (see commit `2eedb49`). The person's expressive control comes from deliberate movement they can feel and verify, not from an opaque signal they can't consciously steer.
- **Known limitation:** blinks and jaw clenches still reach the sound through detune, echo and filter. Artifact detection is planned but needs a real recording.
- **Privacy:** brain, pulse and movement data are sensitive. Data stays on the local machine. Recordings are written to `%LOCALAPPDATA%\NeuroTone\recordings` only when the user starts a recording. Anyone using NeuroTone with others should get explicit consent before recording and should explain what is stored.
- **Nothing about us without us:** design decisions about accessibility should be made with disabled musicians, not for them. Section 9 is structured so that their feedback can change the mapping.

## 8. Setup and operation

1. Run `Start-Process 'bluemuse://start?startall'` (or click Start All in BlueMuse) and put the Muse on. Wait for contact.
2. Plug the Arduino directly into a PC port (not a hub).
3. Run `dist\NeuroTone\NeuroTone.exe` and click **Start audio** once.
4. Sit still with the band snug and press **Calibrate** (or `C`).
5. Adjust **EEG influence** and **Body influence** to the player's range. Set either to zero to turn that channel off.

No hardware: press **Simulate**, or run `NeuroTone.exe --simulate`. Tests: `node p5\test_music.js` and `py bridge\test_bridge.py`. See `README.md` for troubleshooting and wiring.

### Hardware list
- Muse 2 headband (EEG, PPG, accelerometer, gyroscope)
- Arduino Nano 33 IoT (built-in LSM6DS3 gyro, `Arduino_LSM6DS3` library)
- Two potentiometers (A0, A1), one momentary button (A6 to GND, `INPUT_PULLUP`)
- Windows PC with BlueMuse and speakers or headphones

### Circuit (Arduino Nano 33 IoT)

```
              3.3V ----+-------------+------------------+
                       |             |                  |
                     [POT 1]       [POT 2]              |
                    outer leg      outer leg            |
                       |             |                  |
   A0 <---------- wiper (middle)     |                  |
   A1 <-------------------------- wiper (middle)        |
                       |             |                  |
              GND -----+-------------+------+           |
                                            |           |
   A6 ---------------[ BUTTON ]-------------+--- GND    |
        (INPUT_PULLUP: reads LOW when pressed, no resistor needed)

   Gyro: built-in LSM6DS3 on the Nano 33 IoT, no wiring.
   USB: power + serial (115200 baud, text lines) to the PC.
```

Draw this again by hand or in Fritzing for your submission, and photograph the real breadboard next to it.

## 9. Evaluation: what has and hasn't been verified

| Area | Status |
|---|---|
| Bridge logic (filtering, timestamps, hold/fade, recording, parsing) | 70 of 70 automated tests pass |
| Music mapping | 21 of 21 automated tests pass |
| Built exe | rebuilt 2026-11-24 10:37; smoke-tested in simulate mode with artifacts |
| Sound levels, clipping, compressor behaviour | **not yet measured or heard on speakers** |
| Nod direction (`PITCH_SIGN`) | **unverified**, flip the constant if looking up does not read positive |
| Arduino twist direction | **unverified** |
| Pulse detection | **not confirmed working** (reads invalid in earlier probes) |
| Arduino USB stability | **unreliable**: 26 drop events logged in one evening, cause unknown |
| EEG scaling against a good real signal | **unverified** |
| User testing with disabled musicians | **not done** |

### Proposed user-testing plan
1. **Recruit** a small number of disabled musicians, music therapists or adaptive-music teachers, and pay them for their time.
2. **Run sessions** where the participant chooses which inputs to use, with the maker present but not steering.
3. **Collect** what they could control, what tired them, what was missing, and what they would change, in their own words. Record only with consent.
4. **Measure** simple things: time to first intentional sound, whether the participant could repeat a musical gesture on request, and setup time with and without a helper.
5. **Change the mapping** based on what they say, and report what changed and why.

## 9b. What didn't work, and questions for class

**What didn't work or went wrong (from the dev logs):**
- The Arduino dropped its USB connection repeatedly (26 events in one evening). Cable, port or hub is the main suspect. Not diagnosed.
- BlueMuse froze once and had to be killed and relaunched.
- EEG contact was poor: about 40% of samples were NaN or railed at +/-1000 uV, which made early alpha/beta values extreme. This led to the bridge dropping bad samples and the hold/fade logic.
- Pulse detection often reads invalid.
- An early version let EEG drive pitch and volume. A review showed that was unreliable and misleading, so EEG was demoted to timbre colour only.
- A stale `NeuroTone.exe` almost went to class with none of the new work in it.
- A constant-name collision (`GYRO_FULL_DPS`) silently overrode a value. A failing test caught it.
- Offline audio rendering hung in headless Chrome, so the sound has not been verified by listening or measurement.
- `build_exe.ps1` reports failure under Windows PowerShell 5.1. The build works from Bash.

**Questions I don't have answers to yet:**
- Why does the Arduino keep dropping, and is it the cable, the port, or the firmware?
- Is nod-up positive on the Muse's accelerometer (`PITCH_SIGN`)?
- What is a defensible way to extract alpha from TP9/TP10 on a four-electrode headband, given movement and blink artifacts?
- How should I involve disabled musicians in tuning the mapping so that it is not just my guess about what works?
- Is a quantised, hard-to-play-wrong instrument empowering, or does it quietly limit expression? Who gets to decide that?

## 10. Roadmap, ordered by accessibility impact

1. **Head-only pitch control** (chord degree and register from head position), so the Muse alone is a full instrument.
2. **Patch view**: an editable input-to-output mapping with a strength knob on each connection, saved as per-person presets. This replaces the hard-coded table in section 3.
3. **Switch input** and keyboard access for every control, plus an accessible (non-canvas) control layer so screen readers work for setup.
4. **Scale and key lock options**, simpler modes (one note per input) and a "sustain only" mode for very low effort.
5. **Haptic output** from the audio signal.
6. **Mountable controller** (strap, clamp, or lap-tray mount) and optional wireless Arduino.
7. **Contrast, text size and photosensitivity audit**, with high-contrast and reduced-motion modes.
8. **Artifact detection** (blink and jaw), per-channel alpha from TP9/TP10, per-user baseline and smoothing.
9. **Output device picker, master volume and limiter** for speaker performance.
10. **OSC and MIDI out**, so the same inputs can drive any instrument, including accessible ones people already use.

## 11. Sources, credits and AI use

**AI disclosure (required by the course's use-of-AI policy; check the policy and adjust wording to match):** this project's code, tests, reports and this document were developed with Claude (Anthropic) via Claude Code. Claude wrote and edited large parts of the bridge, mapping, synth, interface, firmware and tests under direction, and drafted this documentation from the project's own reports and source. Decisions, hardware, testing and what is claimed are mine. Anything marked *unverified* has not been confirmed on real hardware. If you reuse text from this document, keep this note.

**Third-party code and tools to credit in the submission** (add links and licences): p5.js; BlueMuse (Muse to LSL); Lab Streaming Layer (pylsl); Arduino_LSM6DS3 library 1.1.0; Arduino IDE / `arduino-cli`; PyInstaller; the Web Audio API. Add the Python packages in `bridge/requirements.txt` and `requirements-app.txt`. Add any Pcomp lab code the firmware was based on.

**Related work (not checked line by line; look up and cite properly, and drop anything you can't source):**

- Brain-computer music interface research, notably Eduardo Miranda's work on BCMI.
- Adaptive music instruments and organisations: Soundbeam, Skoog, Eyejam, Drake Music, Open Up Music.
- The Muse headband as a consumer EEG device, and the LSL (Lab Streaming Layer) protocol.
- WCAG 2.2 for interface accessibility, and the "nothing about us without us" principle from disability rights movements.

## 12. File map

- `app/neurotone.py`: desktop app (window, bridge, page server)
- `bridge/bridge.py`: Muse (LSL) and Arduino serial to WebSocket, EEG processing, recorder, simulator
- `p5/music.js`: input-to-sound mapping
- `p5/audio.js`: synth
- `p5/sketch.js`: interface
- `arduino/eeg_music_controller.ino`: firmware, sends `pot1,pot2,button1,gx,gy,gz` at about 20 Hz
- `docs/architecture_review.md`: EEG pipeline review
- `README.md`: quick start and troubleshooting
- `DEV-REPORT-2026-11-23.md`, `MORNING-REPORT-2026-11-24.md`: development history

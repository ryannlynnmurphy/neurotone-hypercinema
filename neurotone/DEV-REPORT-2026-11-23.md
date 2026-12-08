# NeuroTone dev report, 2026-11-23

Project folder: `Documents/eeg_music_instrument`
Built app: `dist/NeuroTone/NeuroTone.exe` (rebuilt with `.venv-build\Scripts\python.exe -m PyInstaller --noconfirm --clean NeuroTone.spec`)

## 1. State at the end of the day

- BlueMuse and NeuroTone were running, with the Muse (Muse-D865) streaming all four streams: EEG, PPG, accelerometer, gyroscope.
- The Arduino (Nano 33 IoT on COM3) was **not stable**. The log shows it dropping off repeatedly (21:37, 21:44, 21:44:56, 21:45:46) with `ClearCommError` or "no data for 3 seconds". Not diagnosed.
- Tests: 20 of 20 music tests pass (`p5/test_music.js`, run with `node test_music.js`). 22 of 22 bridge tests pass (`bridge/test_bridge.py`, run with `py test_bridge.py`).
- Not covered by tests: `p5/audio.js` and the interface in `p5/sketch.js`.
- The built app's `p5` files match the source.
- No version control. The project is not a git repo.

## 2. Known bugs and open problems

### Hardware and connection

1. **Arduino USB flapping.** Unplug and replug, try a direct PC port or a different cable. The firmware upload at 21:29 worked and the board streamed fine afterwards, so cable or port is the main suspect.
2. **BlueMuse froze once** (Windows showed "Not Responding", about 21:00). Cause unknown. Fixed only by killing and relaunching it.
3. **EEG contact was poor.** About 40% of samples were NaN or pinned at ±1000 µV. At 21:20 the values were extreme (alpha 0.05, beta 0.00, delta 0.99), which suggests the baseline does not match the current signal. Press **Calibrate** with the band snug.
4. **Pulse often reads invalid** (`bpm 0, valid false`) in several probes. The peak detector is not finding a pulse. The heartbeat thump and pulse-driven vibrato speed only work when it is valid. Not investigated.
5. **Muse nod direction is unverified.** `PITCH_SIGN` in `bridge/bridge.py` is a guess, and its own comment says so. Check that looking up reads positive degrees on the Nod meter.

### Sound and design (never heard by the developer)

6. **None of the new sound behaviour has been tested with real audio.** Offline rendering hung in headless Chrome. Only verified: the audio graph builds, updates and releases without errors, plus the numbers in the unit tests.
7. **Loudness values are design numbers, not measurements.** About -12 dB at a full downward nod, about +6 dB tipped up, with a level ceiling of 2.2 before the compressor. Clipping at the loud end is unverified.
8. **Behaviour changed that was not explicitly asked for:**
   - Movement-driven tremolo was cut from 0.2 to 0.08 depth, replaced by true pitch vibrato.
   - Alpha no longer controls detune, shimmer or tremolo.
   - Echo now rises when you look down. Before, it rose when you tipped up.
9. **Out-of-key pitch is by design.** Alpha (+/-2 semitones) plus the Arduino twist (+/-3 semitones) can add up to +/-5, a deliberate bend.
10. **The Arduino twist direction is a guess.** The axis being turned the most decides up or down, and how the board is held is unknown.
11. **Cosmetic:**
    - The Hand meter fills from the left rather than from the centre.
    - The idle spectrum shows a flat line and a dotted base.
    - The spectrum was only checked with fake data.

### Tooling

12. **`build_exe.ps1` under Windows PowerShell 5.1 reports exit 1**, and the first run did not produce an exe. Running PyInstaller from Bash works. Probably PowerShell treating PyInstaller's stderr as an error. Not confirmed.
13. **The Chrome extension was not connected**, so screenshots were taken with headless Chrome.
14. **The other project (`Documents/muse-touchdesigner`):**
    - It was launched by mistake. Its launcher shut itself down about 2 seconds after starting, and the reason was never found.
    - TouchDesigner is likely still open from that launch.
    - Its `launcher.log` has new entries from that launch.

## 3. Change log

All paths are inside `Documents/eeg_music_instrument` unless noted.

### Interface (`p5/sketch.js`, drawing code rewritten)

- Replaced the green, sand and amber dashboard with warm black and one amber accent.
- Removed the card panels, chips, the "NT" badge, numbered section labels and the footer.
- Type is now sentence case at 12 to 15 px (Segoe UI for text, Consolas for values).
- Layout is two columns plus a Brain and Body meter strip along the bottom.
- The canvas renders at device pixel density.
- Replaced the rings with a 32-band spectrum plus waveform driven by the real audio output.
- Added a **Hear heartbeat** toggle (Body section) and a **Hand** meter (Brain section).
- Slider descriptions now describe the actual mapping.

### Audio (`p5/audio.js`)

- Read-only analyser tap for the spectrum.
- Level stage (`vol`) after the pan.
- Pitch bend applied to all oscillators.
- Vibrato LFO added to every oscillator's detune.
- Octave-up voice per note, level set by turning.
- Heartbeat thump (`thump()`), routed through play/pause.
- A static-noise layer was added and then removed again.

### Mapping (`p5/music.js`, `soundParams`)

| Input | Controls |
|---|---|
| EEG alpha | pitch, +/-200 cents (`PITCH_RANGE_CENTS`) |
| EEG theta | volume, 0.45x to 1.55x |
| EEG beta | timbre (filter cutoff) |
| Head nod | loudness, rising one way: down soft, level mezzo-forte, up forte |
| Looking down | more echo |
| Movement | vibrato depth, up to 35 cents (`VIBRATO_CENTS`) |
| Pulse rate | vibrato speed, 3 to 7 Hz |
| Turning (Muse gyro) | octave-up shimmer and wider detune |
| Head tilt | left/right pan (unchanged) |
| Arduino gyro | signed pitch wheel, +/-300 cents (`HAND_BEND_CENTS`), hand-held, not scaled by either slider |

Other constants: `NOD_LOUDER` 1.0, `NOD_SOFTER` 0.75, `MAX_LEVEL` 2.2.

### Bridge (`bridge/bridge.py`)

- Drops NaN and railed EEG samples instead of letting one bad value stop every EEG calculation.
- Shows "No EEG reading: the electrodes are not touching skin" when most of the signal is bad.
- Parses the new six-field Arduino line (`pot1,pot2,button1,gx,gy,gz`). The three-field and four-field formats still work.
- Computes `gyro` (speed) and `gyro_bend` (signed) with smoothing and a rest-noise deadband.
- Simulator now produces Arduino gyro values.
- Fixed a constant-name collision: the new `GYRO_FULL_DPS` was silently overridden by an existing Muse constant. A failing test caught it. The Arduino constants are now `ARDUINO_GYRO_DEADBAND_DPS` (8) and `ARDUINO_GYRO_FULL_DPS` (250).

### Firmware (`arduino/eeg_music_controller.ino`)

- Sends `pot1,pot2,button1,gx,gy,gz` at about 20 lines per second. Falls back to three fields if the gyro is not found.
- Uploaded to COM3 with the `arduino-cli` that ships inside Arduino IDE (`arduino:samd:nano_33_iot`).
- Installed the **Arduino_LSM6DS3 1.1.0** library (about 20 KB, from Arduino's library registry) with the user's permission.
- Confirmed over serial: six fields, gyro at rest about (1, 0, -1) degrees per second.

### Tests

- Music tests went from 18 to 20.
- Bridge tests went from 20 to 22.
- Added coverage for EEG bad-sample handling, the nod loudness ladder, the alpha, theta and beta roles, vibrato, octave, Arduino parsing and the gyro bend.

### Operations

- Rebuilt `NeuroTone.exe` four times and synced the `p5` files.
- Restarted BlueMuse and NeuroTone several times.
- Killed the frozen BlueMuse once.

## 4. Plan: overnight (Muse 2 and Arduino left in the lab)

### Can be completed tonight (no hardware)

The simulator (`bridge.py --simulate`) feeds the whole app with fake Muse, Arduino-knob and Arduino-gyro data.

**Make tomorrow's tuning fast**
- A hidden live tuning panel for every constant now buried in code: alpha range, Arduino bend range, nod loudness range, vibrato depth, EEG scaling factors, gyro deadband and full-scale.
- Record and replay of sensor data, so the first real session can be replayed all night against any code change.
- Fix the cosmetic bugs (centred Hand bar, idle spectrum).

**Reliability for a long-running installation**
- A watchdog that detects a frozen or silent BlueMuse and restarts it, and retries the Arduino when USB drops.
- A calm idle state when nobody is wearing the band, instead of every input sitting at neutral.
- A session log of connections, drops and errors.

**Speaker-ready audio**
- Output device picker (it currently plays through the Windows default).
- Master volume and a hard limiter.
- Soundcheck button that plays a test tone to each speaker.
- Audio level test in a real browser window, to measure the real piano-to-forte difference and check for clipping.

**Housekeeping**
- `git init`.
- Copy the original UI backup into the project. The only copy of the pre-redesign interface is `sketch.original.js` in the temporary scratchpad folder.
- Update the README to match everything that changed.

### Has to wait for tomorrow's hardware test

- EEG scaling: the bridge's +/-0.1 normalisation has not been checked against a good signal. Contact quality, baseline, and whether alpha, theta and beta move as expected.
- Pulse detection: currently reads invalid, never confirmed working.
- Nod direction: is looking up positive? (`PITCH_SIGN`)
- Arduino twist: natural axis and direction, and whether the 8 and 250 degrees-per-second settings suit your motion.
- Arduino USB drops: needs the physical cable and port.
- How it sounds on speakers: levels, compressor behaviour, room bleed, latency, whether the bends sound musical.
- Whether BlueMuse stays up over a long session.

### Suggested order for tonight

1. Record and replay.
2. Live tuning panel.
3. Output picker, master volume and limiter.
4. Watchdog.
5. First version of the patch view (below), if there is time.

## 5. Interface progression: inputs and outputs for a speaker presentation

1. **Now:** a single-person instrument window.
2. **Patch view (next step).**
   - Inputs on the left: Muse alpha, theta, beta, head nod, tilt, movement, turning, pulse, and the Arduino's knobs, button and gyro.
   - Outputs on the right: pitch, volume, timbre, pan, vibrato, echo, shimmer, heartbeat.
   - Lines between them with a strength knob on each, replacing the hard-coded mapping with something editable and saveable as presets.
   - It also tells a visitor what controls what.
3. **Speaker mode.**
   - A fullscreen audience view driven by the spectrum and waveform, with the controls hidden.
   - Output-device and per-speaker routing. With four speakers, head tilt could place the sound left to right and nod front to back.
   - Auto-start and an attract mode.
4. **Later:** OSC or MIDI out, so the same inputs can drive other software. The `muse-touchdesigner` project already receives OSC on port 9000, so the two could share one signal path.

**Open question:** should the patch view be a separate screen, or replace the current controls?

## 6. How to run things

- **Start everything:** BlueMuse (`Start-Process 'bluemuse://start?startall'`), then `dist\NeuroTone\NeuroTone.exe`.
- **No hardware:** `py bridge\bridge.py --simulate`, or press **Simulate** in the app.
- **Run the tests:** `node p5\test_music.js` and `py bridge\test_bridge.py`.
- **Rebuild the exe** (from Bash, not PowerShell): `./.venv-build/Scripts/python.exe -m PyInstaller --noconfirm --clean NeuroTone.spec`. Close NeuroTone first, since it holds COM3.
- **Upload the Arduino sketch:** use the `arduino-cli.exe` inside `%LOCALAPPDATA%\Programs\Arduino IDE\resources\app\lib\backend\resources\`. The CLI needs the sketch folder name to match the sketch name. Close NeuroTone first, since it holds COM3.
- **Logs:** `%LOCALAPPDATA%\NeuroTone\*.log`.

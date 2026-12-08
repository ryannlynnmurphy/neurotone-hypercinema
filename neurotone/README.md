# NeuroTone: EEG + body musical instrument

A playable generative synth. A Muse 2 headband (EEG, head motion, pulse) and an Arduino Nano 33 IoT (two knobs, a button, a hand-held gyro) steer a live Web Audio synth. All interface graphics are drawn in p5.js; there is no CSS. EEG is used as a slow, noisy timbre input, never as a detector of emotion or mental state.

## Quick start (built app)

1. Start BlueMuse streaming: run `Start-Process 'bluemuse://start?startall'` (or click Start All in BlueMuse). Put the Muse on and wait for contact.
2. Plug in the Arduino (COM port is auto-detected).
3. Run `dist\NeuroTone\NeuroTone.exe`.
4. Click **Start audio** once (browsers need a click to unlock sound).
5. Wear the band snug, sit still, press **Calibrate** (button, or the C key).

No hardware? Press **Simulate** in the app, or run `NeuroTone.exe --simulate`.

## What controls what

| Input | Controls |
|---|---|
| Arduino pot 1 | chord degree (seven zones, with hysteresis) |
| Arduino pot 2 | register (five zones, with hysteresis) |
| Arduino button | play / pause |
| Arduino gyro (hand twist) | pitch wheel, +/-300 cents (`HAND_BEND_CENTS`) |
| Muse head nod | loudness ladder: down soft, level mezzo-forte, up forte |
| Muse looking down | more echo |
| Muse head tilt | left/right pan |
| Muse movement | vibrato depth (up to 35 cents) |
| Muse turning | octave-up shimmer, wider detune |
| Muse pulse (PPG) | vibrato speed 3-7 Hz; optional heartbeat thump (**Hear heartbeat**) |
| EEG alpha | detune width (0-6 cents) |
| EEG theta | echo amount |
| EEG beta | filter cutoff (timbre) |

EEG does not change pitch or volume. Two sliders scale influence: **EEG influence** (alpha, theta, beta) and **Body influence** (tilt, movement, turning, pulse). The mapping lives in `p5/music.js` `soundParams`.

## Keys

- Space: play / pause
- C: calibrate (5 s resting baseline)
- R: start/stop recording EEG

## Signal handling (bridge)

- Per-sample LSL timestamps are kept; the 2 s analysis window is resampled onto an even 256 Hz grid. A gap over 0.1 s resets the window.
- 1-45 Hz Butterworth bandpass plus a 60 Hz notch, per channel, before the FFT.
- Bad samples (NaN, railed at +/-1000 uV) are dropped. If most samples are bad, the EEG values **hold** for 1 s, **fade** to neutral over 3 s, and recover over 1.5 s. `eeg.signal` reports good / recovering / holding / fading / neutral.
- Features are relative band power (delta, theta, alpha, beta) against a 5 s baseline, then smoothed.

Known limits (see `docs/architecture_review.md`): channels are still averaged (no per-channel alpha yet), no blink/jaw detection yet, the baseline scale factors and smoothing time are unverified against real data.

## Recording and replay

- Record: `NeuroTone.exe --record` or press R. Files go to `%LOCALAPPDATA%\NeuroTone\recordings` (or `recordings\` when run from source).
- Check a recording: `py bridge\bridge.py --check-recording FILE` (rate, largest gap, repeated stamps).
- Replay live: `--replay FILE`. Replay offline as a features CSV: `--replay-features FILE`.
- Simulator artifacts: `--simulate --sim-artifacts blink,jaw,railed,dropout,drift` (or `all`).

## Hardware wiring

| Part | Nano 33 IoT pin |
|---|---|
| Pot 1 wiper | A0 (outer legs 3.3V and GND) |
| Pot 2 wiper | A1 (outer legs 3.3V and GND) |
| Play/pause button | A6 to button to GND (`INPUT_PULLUP`) |
| Gyro | built in (LSM6DS3, needs the Arduino_LSM6DS3 library) |

Serial line at about 20 Hz: `pot1,pot2,button1,gx,gy,gz` (gyro in degrees per second). Three-field and four-field lines from older firmware still parse.

## Project files

- `app/neurotone.py`: the desktop app (window, bridge, page server).
- `bridge/bridge.py`: Muse (LSL) + Arduino serial to WebSocket (`ws://127.0.0.1:8765`), EEG processing, recorder, simulator.
- `bridge/test_bridge.py`, `p5/test_music.js`: tests.
- `p5/`: `sketch.js` (interface), `music.js` (mapping), `audio.js` (synth).
- `arduino/eeg_music_controller.ino`: firmware.
- `DEV-REPORT-2026-11-23.md`, `docs/architecture_review.md`, `MORNING-REPORT-2026-11-24.md`: status and plans.

## Commands

- Tests: `node p5\test_music.js` and `py bridge\test_bridge.py`.
- Rebuild the exe (from Bash, not PowerShell; close NeuroTone first, it holds COM3): `./.venv-build/Scripts/python.exe -m PyInstaller --noconfirm --clean NeuroTone.spec`.
- Upload firmware: `arduino-cli` inside Arduino IDE (`arduino:samd:nano_33_iot`); close NeuroTone first.
- Logs: `%LOCALAPPDATA%\NeuroTone\*.log`.

## Troubleshooting

- **EEG waiting / no EEG:** confirm BlueMuse shows all four streams. Wait for the 2 s window, then calibrate.
- **"Electrodes are not touching skin":** adjust the band; wet the ear and forehead contacts.
- **Arduino drops:** try a direct PC port and another cable. The bridge retries every second.
- **BlueMuse frozen:** kill and relaunch it.
- **No sound:** click **Start audio**.

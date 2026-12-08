# NeuroTone morning report, 2026-11-24 (before pcomp)

## Bottom line

Everything that can be done without the headset is done and tested. The one blocker for class was a **stale exe**: `dist/NeuroTone.exe` was from 21:36 yesterday and had none of last night's work. It is rebuilt (10:37) and verified in simulate mode. What is left needs the Muse and Arduino on your head and in your hand.

## Debrief: what happened last night

Dev report (11-23) ended with the sound layer built but never heard, the Arduino USB flapping, EEG values extreme, and no version control. A read-only architecture review then found real structural problems in the EEG path, and a staged overnight run fixed the ones testable without hardware. 7 commits on `main`:

| Stage | Change |
|---|---|
| 0 / B8 | `git init`, baseline, pre-redesign UI saved at `p5/backup/` |
| 1 / A8, A11 | EEG no longer drives pitch or volume. Alpha = detune width, theta = echo, beta = filter. Pitch only from Arduino gyro, volume only from head nod. "Brain" renamed "EEG" |
| 2 / A5 | Bad EEG now holds 1 s, fades to neutral over 3 s, recovers over 1.5 s (was: froze forever, or snapped to 0.5). Bad data no longer feeds calibration |
| 3 / B1 | Record (`--record`, R key) and replay (`--replay`, `--replay-features`) with LSL timestamps |
| 4 / B2 | Simulator can inject blinks, jaw, railed samples, dropouts, drift |
| 5 / A10 | Bridge tests 22 to 70 |
| 6 / A1, A2 | Per-sample timestamps, even-grid resampling, gap handling; 1-45 Hz bandpass + 60 Hz notch |

## This morning (done)

- Rebuilt `dist/NeuroTone/NeuroTone.exe` from current source. Bundled page files match source (checked byte for byte).
- Smoke test of the new exe in `--simulate --sim-artifacts all`: window opens, WebSocket serves frames with the new `eeg.signal`, `eeg.gain`, `eeg.timestamps` fields.
- Tests: bridge 70/70, music 21/21.
- README rewritten to match the real system (was describing the 3-field, 2-pot version) = A9.
- This report.

## Bugs patched (cumulative)

- EEG froze forever on bad contact; now hold then fade then recover.
- EEG snapped to 0.5 on stream loss; now fades.
- `sources.eeg` stayed true with a silent stream; now false after 2 s.
- Calibration could lock in a bad-contact baseline; no longer runs on bad windows.
- Railed/NaN samples stopped all EEG maths (earlier); now dropped per sample.
- Window assumed even 256 Hz spacing; dropouts squeezed it. Now timestamp-based, resets on gaps.
- No filtering (drift, 60 Hz hum leaked in); now bandpass + notch.
- Constant-name collision `GYRO_FULL_DPS` (earlier); renamed.
- Stale exe (this morning).

## Exploits / risks (honest list)

- **Blinks and jaw clenches still reach the sound.** In simulation a blink every 5 s swings alpha 0.15 to 0.9 and beta 0.1 to 0.97. A3/A4 (artifact detection) not started, and need a real recording. Now they only move detune/echo/filter, not pitch or volume, so it is less audible than before.
- If the **WebSocket itself drops**, the page keeps the last values (no fade).
- Channels are still averaged; alpha is not from TP9/TP10 only. Channel order unverified.
- Nobody has **heard** any of the sound changes. Levels, clipping, compressor behaviour all unmeasured.
- Arduino: 26 drop events in the log (17:56 to 21:45 yesterday), cause undiagnosed. Bridge retries every second.

## Pre-class checklist (needs ~10 min with hardware)

1. Plug Arduino into a **direct PC port** (not a hub) with a different cable if you have one.
2. `Start-Process 'bluemuse://start?startall'`, wear the Muse, confirm all 4 streams.
3. Run `dist\NeuroTone\NeuroTone.exe`, click Start audio.
4. **Press R to record 60 s** (eyes open, then closed, then a clench). That one file lets me tune everything offline afterwards.
5. Calibrate with the band snug and still.
6. Check by ear/eye: nod up reads **positive** on the Nod meter (else flip `PITCH_SIGN` in `bridge/bridge.py`); Arduino twist goes the direction you expect; pulse shows valid.
7. Fallback if anything misbehaves: **Simulate** button. The instrument still plays with the sim, so you can demo it.

## Dev to-do (priority order)

1. Real recording: check timestamps/rate (`--check-recording`), channel order, 60 Hz, scaling.
2. A3/A4: per-channel band power, alpha from TP9/TP10, blink/jaw detection (needs the recording).
3. A6/A7: per-channel baseline with spread; 2-3 s smoothing with slew limit.
4. B4 tuning panel, B5 output picker + master volume + limiter + soundcheck (needed for speakers).
5. Pulse detector investigation; Arduino USB drop diagnosis.
6. B6 BlueMuse watchdog; WebSocket-drop fade.
7. Cosmetic: centred Hand bar, idle spectrum.
8. Later: patch view, speaker mode, OSC/MIDI out (shares port 9000 idea with `muse-touchdesigner`).

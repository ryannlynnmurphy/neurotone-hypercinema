# NeuroTone architecture review

Date: 2026-11-23. Scope: read-only review of `bridge/bridge.py`, `arduino/eeg_music_controller.ino`, `p5/music.js`, `p5/audio.js`, `p5/sketch.js`, `app/neurotone.py`, the tests, `README.md` and `DEV-REPORT-2026-11-23.md`. No code, config or test file was changed. I did not run the tests or the hardware; where a claim depends on that, I say so.

## 1. What the system does today (from the code)

The brief describes a smaller system than the one in the code. Differences first:

- **The Arduino also reads a gyroscope.** The sketch sends `pot1,pot2,button1,gx,gy,gz` at 20 Hz (`eeg_music_controller.ino:11-65`). The gyro is a hand-held pitch wheel, plus or minus 300 cents (`music.js:162,183`). The README still says three fields (`README.md:35`).
- **The bridge reads four Muse streams, not just EEG:** EEG, accelerometer, gyroscope and PPG (`bridge.py:36`). Head nod, tilt, movement, turning and pulse all shape the sound (`music.js:143-153`).
- **EEG does not only shape timbre.** Alpha bends pitch by up to plus or minus 200 cents, theta sets volume (0.45x to 1.55x), and beta sets filter cutoff (`music.js:177-184`). The on-screen "Brain influence" slider scales all three (`sketch.js:313`).
- **README is stale on the pots.** It says pot 1 picks the root note and pot 2 blends EEG (`README.md:68-69`). The code has pot 1 = chord degree (seven zones) and pot 2 = register (five zones), with hysteresis (`music.js:20-37`, `sketch.js:577-579`). That matches your description; the README does not.
- **Calibration is on screen only.** Button or C key (`sketch.js:278,616`). `button2` is parsed, but the current firmware never sends it.

Data path: Muse -> BlueMuse -> LSL inlets (`bridge.py:800-852`) -> `EEGProcessor` (rolling 2 s FFT, every 0.15 s) -> JSON snapshot at 20 Hz over `ws://127.0.0.1:8765` (`bridge.py:643-691`) -> `sketch.js` `sensorInputs()` -> `soundParams()` -> Web Audio. Arduino serial is read in a separate loop (`bridge.py:705-796`). The Arduino never touches the EEG, as you said.

## 2. Audit table

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | LSL timestamps kept per sample, no even-spacing assumption | **Missing** | `pull_chunk` returns `(chunk, _)` and the timestamps are discarded (`bridge.py:836`). The FFT assumes exactly 256 Hz (`bridge.py:185`). Dropped samples are removed from the buffer (`bridge.py:171`), so a gap silently squeezes the window. |
| 2 | 1-45 Hz bandpass and 60 Hz notch | **Missing** | No filter anywhere. Only mean removal and a Hann window (`bridge.py:182-183`). The band-power total uses 1-30 Hz (`bridge.py:186`), so 60 Hz is excluded only by that cutoff. |
| 3 | Rolling-window band power, per channel, channels separate until the final combine | **Partial** | The window is rolling (512 samples, 2 s, `bridge.py:131,179`). But the four channels are averaged inside the spectrum (`np.mean(..., axis=1)`, `bridge.py:184`), so channels are merged before any band power exists. |
| 4 | Band edges: delta 1-4, theta 4-8, alpha 8-13, beta 13-30, gamma above 30 | **Partial** | Delta, theta, alpha, beta match (`bridge.py:190`). Gamma is not computed. Bands are ratios of the 1-30 Hz total, not absolute power. |
| 5 | Alpha mainly from TP9/TP10; AF7/AF8 for blink and jaw detection | **Missing** | All four channels weigh equally (`bridge.py:164,184`). The code never names a channel. The fifth (AUX) channel is excluded (`bridge.py:163`). |
| 6 | Artifact and signal-quality detection; hold last good value, then fade to neutral | **Partial** | Per-sample check drops NaN and values at or beyond 999 uV (`bridge.py:169-172`). `poor_contact()` flags more than 50% bad (`bridge.py:174-175`) and only sets a status string. No amplitude, blink, jaw or spike detection on valid samples. On a bad window `update_features()` returns early (`bridge.py:207-210`), so the values freeze and stay frozen indefinitely: it holds but never fades. If the stream is lost, `sketch.js` snaps alpha, theta and beta to 0.5 at once (`sketch.js:560-562`). `sources.eeg` stays true while the inlet exists even if no samples arrive (`bridge.py:654`). |
| 7 | Baseline calibration normalizing each band per channel to the resting range; recalibration | **Partial** | 5 s mean of band ratios, per band but **not per channel** (`bridge.py:217-228`). It starts automatically on the first valid window (`bridge.py:213-214`), which can capture a bad-contact baseline. Recalibration works (`sketch.js:647-658`, `bridge.py:616-619`). It uses the baseline mean with fixed scales of 0.09 to 0.10 (`bridge.py:230-231`), not a resting range. Dev report item 3 already suspects the scale is wrong. |
| 8 | Smoothing (few seconds) and slew limiting | **Partial** | One-pole filter, 0.22 per 0.15 s update (`bridge.py:239-240`): a time constant of roughly 0.6 s, not a few seconds. The audio stage adds 0.25 s (`audio.js:188`) and 0.15 s for volume (`audio.js:196`). No slew limit. |
| 9 | Structured per-update record over WebSocket | **Present** | One JSON object every 50 ms with `time`, `controller`, `serial`, `eeg`, `motion`, `pulse`, `sources` (`bridge.py:673-691`). `time` is wall-clock send time, not EEG sample time. No quality field beyond a status string. |
| 10 | Blink or jaw clench as a deliberate discrete trigger | **Missing** | No trigger exists. The only discrete events are the Arduino button and the PPG heartbeat thump (`sketch.js:513-518`). |
| 11 | Logging of features with timestamps | **Missing** | `neurotone.log` holds connection events only (`app/neurotone.py:58-64`; I read the live file). No feature or sample logging. Record and replay appears in the dev report as a plan only. |
| 12 | Simulation mode incl. injected blinks and spikes | **Partial** | Simulation exists and runs through the real processors (`bridge.py:873-930`). It makes clean sinusoids plus Gaussian noise, a gyro and a pulse. It injects no blinks, spikes, railed samples, dropouts or drift, so it cannot exercise the artifact path. |
| 13 | EEG read as emotion, calm, focus or any mental state | **No violation found** | A search of the code and UI text for calm, focus, relax, emotion, mood, mental, stress, attention, meditat, concentrat found only the disclaimers (`music.js:155`, `sketch.js:11`, `bridge.py:7`). UI text uses "Brain influence" and band names (`sketch.js:313`). Minor wording: "Brain" (`sketch.js:386`) and "brain theta" (`audio.js:65`) would be more exact as "EEG". |

Test coverage (read, not run): `test_bridge.py` has one EEG feature test (`:63`). I could not find a test for the NaN/railed-sample path, although the dev report says one was added; a search of that file for NaN, 999 and poor found nothing. `test_music.js` covers the mapping well (20 cases). `audio.js` and `sketch.js` are untested, as the dev report says.

## 3. The log

**Candidates found.** No file named log, notes, todo or changelog sits in the project, and none was recently modified in its parent folders except those below.

1. `Documents/eeg_music_instrument/DEV-REPORT-2026-11-23.md`, last written 21:55 today. Section 4 is "Plan: overnight", with a "Has to wait for tomorrow's hardware test" list. **Most likely, and the one I used.**
2. `%LOCALAPPDATA%\NeuroTone\neurotone.log`: runtime log, not a plan.
3. `Documents/muse-touchdesigner/README.md` and `launcher.log`: a different project.
4. The `cutie-craft-*` changelogs: unrelated.

If your real morning list is somewhere I did not search (Notion, a phone note), this section is incomplete.

**What it plans.**

- *Tonight, no hardware:* record and replay; a hidden live tuning panel; centred Hand bar and idle-spectrum fixes; a watchdog for BlueMuse and the Arduino; a neutral idle state when nobody is wearing the band; a session log; output device picker, master volume, hard limiter, soundcheck; a real-browser audio level test; `git init`; backup of the old UI; README update.
- *Tomorrow, with hardware:* EEG scaling against a good signal; pulse detection; nod direction (`PITCH_SIGN`); Arduino twist axis; Arduino USB drops; speaker levels; BlueMuse stability.
- *Later:* patch view, speaker mode, OSC/MIDI out.

**Compared with the code.**

- *Already done or half done:* a connection log exists. The Arduino reconnect already retries every second (`bridge.py:777-788`), so half the watchdog is there. Calibration and railed-sample dropping exist.
- *Conflicts:*
  - The report treats EEG scaling as a tuning job. The audit shows structural causes: ratios of a 1-30 Hz total, no filtering, no per-channel baseline.
  - The report's mapping has EEG controlling pitch and volume, against your rule that EEG shapes timbre.
  - Report item 8 says alpha no longer drives detune, shimmer or tremolo. It now drives pitch, which is more audible.
  - The report says tests cover bad-sample handling; I did not find them.
  - The "calm idle state" wording should be defined only as "neutral output when the signal is unusable", which is your hold-then-fade rule. The code has neither today.
- *Missing from the plan:* timestamps, filtering, channel handling, artifact detection beyond railing, fade-to-neutral, blink/jaw trigger, feature logging, simulator artifacts, a README that matches the real mapping.

## 4. Opinion on the architecture

**Does it make sense?** The core split is right and the code mostly follows it. Chord degree and register come from pots with hysteresis, so a jittery pot cannot flicker a chord (`music.js:45-56`, tested at `test_music.js:65`). The button uses a rising-edge check (`sketch.js:535-537`). Audio changes use `setTargetAtTime`, so parameters glide. EEG enters through one function, `soundParams`, so it is easy to change. I agree with your reasoning about slow, noisy EEG and a forehead-and-ear montage. I have no disagreement with it and propose no decoder or control layer.

**Where it is weak.**

1. **EEG is given more than timbre.** Alpha moves pitch and theta moves volume (`music.js:182-184`). Pitch and loudness are what listeners judge most precisely, so a noisy slow signal there sounds like an out-of-tune, pumping instrument. The dev report says the result has never been heard (item 6) and that alpha plus the Arduino twist can sum to 500 cents (item 9). I would move alpha and theta onto filter, detune width or echo and keep pitch and volume for the pots, button and gyro.
2. **The signal under the features is not clean.** No bandpass or notch, no timestamps, channels averaged before band power (`bridge.py:182-184`). Forehead channels are the artifact-heavy ones, and here they count as much as TP9/TP10. A blink or jaw burst is large and broadband, and in a ratio-to-total feature it will move delta, theta and beta and therefore the sound. I cannot size that effect without a recording, but the structure allows it.
3. **Bad data has no graceful path.** On a bad window the features freeze forever (`bridge.py:207-210`); on stream loss they jump to 0.5 (`sketch.js:560`). Your rule is hold, then fade. The dev report's own sighting of about 40% bad samples and extreme values (alpha 0.05, beta 0.00, delta 0.99) is the case this code handles worst.
4. **The baseline can lock in garbage.** Calibration starts on the first valid window with no quality check (`bridge.py:213-214`) and is one mean, not a resting range per channel.
5. **Smoothing is too fast for the stated aim.** About 0.6 s plus 0.25 s in audio. Filter cutoff spans 400 Hz to 9 kHz (`music.js:178`), so noise shows as audible flutter.
6. **The surface grew past the documents.** Four Muse streams and an Arduino gyro all steer sound, and the README describes none of it. The Muse axis signs are unverified (`bridge.py:269-271`) and PPG often reads invalid (dev report item 4). These are body inputs, not EEG, but they share the BlueMuse connection and make a first real test harder to read.
7. **One "Body influence" slider scales tilt, movement, turning and pulse together** (`music.js:172-175`). That is a design choice, not a defect, but it hides which input is acting when something sounds wrong.

**Highest-priority risks, in order.**

1. EEG artifacts (blink, jaw, poor contact) reach audible pitch and volume with no filtering, no detection and no fade. Addressed by A2-A5 and A8 below.
2. A bad auto-calibrated baseline pushes every band to an extreme (A6).
3. No recording, so tomorrow's real session cannot be replayed against code changes (B1).
4. Arduino USB drops (dev report item 1; the log shows drops at 21:37, 21:44 and 21:45). The bridge recovers in a few seconds, and while it is down the last pot values hold, so a chord keeps sounding (`bridge.py:757` only updates on a parsed line). The physical cause is undiagnosed.
5. The README does not match the system (A9), so the next session may tune the wrong thing.

## 5. Proposed change log

Sizes: S = under an hour, M = a few hours, L = a day or more. "Log" says whether the dev report already covers it.

### A. Fixes to current code, in priority order

| # | Change | File | Why | Size | Log |
|---|---|---|---|---|---|
| A8 | Move alpha off pitch and theta off volume; map them to timbre (filter, detune width, echo). Update `soundParams`, its test and the slider text | `music.js:177-184`, `test_music.js:135-148`, `sketch.js:313` | Removes the most audible EEG risk; fits your design rule | S | No (conflicts with report mapping) |
| A5 | Hold last good value on a bad window, then fade toward 0.5 over a few seconds; same on stream loss; do it in the bridge so the page stays simple | `bridge.py:207-210`, `sketch.js:560-562` | Your stated rule; today it freezes or snaps | S | Partly (idle state) |
| A2 | Add 1-45 Hz bandpass and 60 Hz notch before the FFT | `bridge.py` `add_samples`, `calculate_band_ratios` | No conditioning today | M | No |
| A1 | Keep the LSL timestamp from `pull_chunk`, store it per sample, detect gaps and reset the window instead of squeezing it | `bridge.py:836`, `EEGProcessor` | Window and frequency axis are wrong after a dropout | M | No |
| A3 | Band power per channel; alpha from TP9/TP10 only; AF7/AF8 reserved for artifact detection; combine at the end. Check channel order against the BlueMuse stream first | `bridge.py:164-195` | Forehead channels are the artifact-heavy ones | M | No |
| A4 | Artifact detection on valid samples: amplitude threshold on AF7/AF8 for blink, high-frequency power for jaw, flat-line check. Send a `quality` field per update | `bridge.py` snapshot | Only railed samples are caught today | M | Partly |
| A6 | No auto-calibration on bad windows; calibrate per channel per band with a resting mean and spread; normalize by the spread instead of fixed 0.09/0.10 | `bridge.py:213-231` | Baseline can lock in bad contact | M | Partly (scale check tomorrow) |
| A7 | Lengthen EEG smoothing to a few seconds and add a slew limit | `bridge.py:239-240` | Current time constant is about 0.6 s | S | No |
| A9 | Rewrite the README: six-field serial line, real pot roles, four Muse streams, Arduino gyro, real controls | `README.md` | Describes an older system | S | Yes (listed, not done) |
| A10 | Locate or add the bad-sample test; add tests for A1-A6 | `test_bridge.py` | I found no such test | S | No |
| A11 | Say "EEG" instead of "Brain" in the UI label and the audio comment | `sketch.js:313,386`, `audio.js:65` | Consistency with the band-power wording rule | S | No |

### B. New features, in priority order

| # | Change | File | Why | Size | Log |
|---|---|---|---|---|---|
| B1 | Record and replay: log every sample or feature with its LSL timestamp, and replay through the bridge | `bridge.py`, `app/neurotone.py` | Reuse tomorrow's session; also gives feature logging | M | Yes |
| B2 | Simulator artifacts: injected blinks, jaw bursts, railed samples, dropouts, drift | `bridge.py:873-930` | Tests A4 and A5 without a headset | S | No |
| B3 | Blink or jaw clench as a discrete event field in the record. Start with nothing mapped to it | `bridge.py`, `music.js` | Only if you want it; depends on A3-A4 | M | No |
| B4 | Hidden tuning panel for the constants now in code | `sketch.js`, `music.js` | Faster tuning tomorrow | M | Yes |
| B5 | Output device picker, master volume, hard limiter, soundcheck | `audio.js`, `sketch.js` | Speaker readiness | M | Yes |
| B6 | BlueMuse watchdog (Arduino retry exists) and a drop log | `bridge.py`, `app/neurotone.py` | Long-run reliability | M | Yes |
| B7 | Patch view, speaker mode, OSC/MIDI out | `sketch.js` and new files | Presentation | L | Yes (later) |
| B8 | `git init`; copy the pre-redesign UI backup out of the scratchpad | project root | Nothing is under version control | S | Yes |

**Not covered by the log:** A1-A8, A10, A11, B2, B3. These are the audit gaps and matter more for sound than most planned items. If time is short, my order is A8, A5, B1, then A2-A4.

### Done notes (by change ID)

- **B8, Done (stage 0).** `git init` on branch `main`, `.gitignore` (adds `recordings/`), baseline commit. The pre-redesign UI is at `p5/backup/sketch.pre-redesign.js`. Baseline tests: 22 bridge, 20 music, all passing.
- **A8 and A11, Done (stage 1).** In `p5/music.js` alpha now sets detune width (0 to 6 cents, 3 at baseline) and theta sets echo (plus or minus 0.12 of wet level). Beta still sets the filter. Pitch comes only from the Arduino gyro bend, and volume only from the head nod. `PITCH_RANGE_CENTS` is removed. The slider reads "EEG influence: alpha sets detune, theta sets echo, beta opens the filter". "Brain" is now "EEG" in the UI and the audio comment. Tests: the old alpha-pitch and theta-volume test is replaced by a timbre-only test plus a sweep test that no EEG value changes pitch or volume (21 music tests). **Not heard:** there is no automated audio test, and the new detune and echo ranges are design numbers. The built exe in `dist/` still has the old mapping until it is rebuilt.

- **A5, Done (stage 2).** `bridge.py` `EEGProcessor` now has `update_gain`. A window is bad when most recent samples are railed or NaN (`poor_contact`) or when no good sample has arrived for 1 s. While bad, the smoothed values stop updating (hold). After 1 s of bad window they fade toward 0.5 over 3 s, and come back over 1.5 s once the signal is good. The constants are `HOLD_SECONDS`, `FADE_SECONDS`, `RECOVER_SECONDS`, `STALE_SECONDS` at the top of the EEG section. The record has two new fields, `eeg.signal` (good, recovering, holding, fading, neutral) and `eeg.gain`. Timing note: with unusable samples the bad window is detected after about 0.5 s (more than half of the last 256 samples), with a silent stream after 1 s, so the hold runs 1 s from those points. `sources.eeg` is false when no sample of any kind has arrived for 2 s (`SOURCE_TIMEOUT`). `sketch.js` no longer snaps to 0.5. A bad window also no longer feeds calibration, and a calibration in progress restarts when the signal returns (this is part of A6, done early). Checked with a fake clock: hold 1 s, fade over 3 s, neutral, recovery. Open point: if the WebSocket itself drops, the page keeps the last message; it does not fade. All the timings are guesses until a real session shows how long contact losses last.

- **B1, Done (stage 3).** `bridge.py` has `EEGRecorder` (CSV, one line per sample with the LSL timestamp, bad samples kept as received, `#` metadata lines) and `load_recording`. Record with `python bridge.py --record [FILE]`, `NeuroTone.exe --record`, or the R key in the page. Files go to `recordings/` (git-ignored) or `%LOCALAPPDATA%\NeuroTone\recordings` in the app. Two replay modes: `--replay FILE` feeds the recording through the live `EEGProcessor` in real time in place of the headset (also a `replay` WebSocket command that takes a file name inside the recordings folder); `--replay-features FILE` runs it as fast as possible using the recorded timestamps as the clock and prints a CSV of features, so a code change can be compared against a real session offline. Only EEG is recorded, not the Muse motion, pulse or Arduino data. The live path records timestamps from `pull_chunk`; the processor does not use them yet (that is A1). There is no on-screen replay control yet. **Unverified with real data:** the recorder has only run on simulated and synthetic samples.

- **B2, Done (stage 4).** `bridge.py` has `ArtifactInjector` and `parse_artifact_flags`. Flags: `--sim-artifacts blink,jaw,railed,dropout,drift` (or `all`) with `--simulate`, on `bridge.py` and `NeuroTone.exe`, or a `sim_artifacts` WebSocket command with a `kinds` list. Events are placed by sample timestamp on a fixed schedule (`ARTIFACT_SCHEDULE`: blink every 5 s, jaw every 11 s, railed every 23 s, dropout every 31 s, drift continuous), so runs repeat. Blink is a 0.35 s, about 150 uV bump on the frontal channels. Jaw is 1 s of broadband noise. Railed pins every channel at plus or minus 1000 uV for 2.5 s. Dropout removes all samples for 1.5 s. Drift is a 0.05 Hz, 80 uV wander. The injected rows go to the recorder as well, so a simulated artifact session can be recorded and replayed. The simulator assumes the order TP9, AF7, AF8, TP10 to decide which channels are frontal; that is a simulator assumption, not a check of the real stream. The amplitudes are rough figures from general knowledge, not measured from a Muse. There is no on-screen control for these flags yet.

- **A10, Done (stage 5).** `bridge/test_bridge.py` went from 22 to 53 tests, all passing; `p5/test_music.js` has 21. New tests: bad-sample dropping (NaN, railed, malformed rows), the poor-contact threshold, calibration not completing on bad data, hold-then-fade-then-recover for three kinds of loss (silent stream, all NaN, all railed) on a fake clock, `sources.eeg` going false when samples stop, recorder round trip with uneven timestamps and NaN, rejection of non-recording files, offline replay repeatability and its agreement with a live run, the replay command being limited to the recordings folder, a live replay through the running bridge, every artifact kind (shape, channel, window, determinism), and a full artifact run through the processor. The tests that need a clock use a fake one, so they are fast and do not depend on the machine. Not covered: `p5/audio.js` and the page code in `sketch.js`, as before.

- **A1, Done (stage 6, the part tests can check).** `EEGProcessor.add_samples(chunk, timestamps)` now keeps the LSL timestamp of every good sample (`time_buffer`). The analysis window is the last 2 s by timestamp, put on an even 256 Hz grid by interpolation (`calculate_band_ratios`), so uneven spacing and a true rate other than 256 Hz no longer distort the frequency axis. A gap longer than `MAX_GAP_SECONDS` (0.1 s) between good samples ends the window: the buffer and filter are cleared, nothing is interpolated across the gap, and the output holds until a full new window exists (`window_ready`, `gap_count`). Repeated or backwards timestamps are skipped and counted (`out_of_order`). If more than 20% of samples (and at least 50) have unusable timestamps, the processor logs a warning and falls back to arrival time (`use_stamps`, reported as `eeg.timestamps` in the record), so a stream that stamps once per chunk cannot silence the EEG. `python bridge.py --check-recording FILE` prints rate, largest gap and repeated-stamp counts for a recording. **Needs the headset:** whether BlueMuse stamps each sample or each chunk, the true rate (a simulated recording reports 256.002 Hz, which only shows the tool works), and whether 0.1 s is the right gap limit.
- **A2, Done (stage 6, the part tests can check).** `EEGFilter` in `bridge.py`: 4th-order Butterworth high pass at 1 Hz and low pass at 45 Hz, plus a 60 Hz notch (Q 30), as streaming biquad sections written in plain Python (no new dependency). One filter per channel, primed on the first sample so a DC offset does not cause a start-up jump, reset after every gap. Tests measure the response: flat within 10% from 4 to 30 Hz, about minus 3 dB at 1 Hz and 45 Hz, more than 40 dB down at 0.2 Hz, more than 34 dB down at 60 Hz, and less drift leakage into delta. Filter cutoffs are designed for a nominal 256 Hz (`EEG_SAMPLE_RATE`). The filter assumes even spacing between kept samples; one dropped sample is treated as a slip of one sample. **Needs the headset:** whether mains hum is at 60 Hz on your power and whether Muse data is already filtered by BlueMuse; a real recording through `--replay-features` will show it.
- **Not started: A3, A4, A6, A7 and A9.** Per-channel band power and channel names from the stream description (A3), artifact detection (A4), per-channel baseline and its scaling (A6), the 2 to 3 s smoothing with a slew limit (A7) and the README rewrite (A9). A3, A6 and A7 depend on real data; A4 depends on A3. A9 was outside tonight's scope, so the README still describes the old system. A first look at why A4 matters: with `--simulate --sim-artifacts all`, a blink every 5 s swings alpha from about 0.15 to 0.9 and beta from 0.1 to 0.97 in the replayed features, because nothing yet recognises a blink as an artifact.

## 6. What I could not verify

- Whether BlueMuse sends channels in the order TP9, AF7, AF8, TP10. The code never names them.
- Whether the real EEG rate is exactly 256 Hz. The code assumes it (`bridge.py:185`).
- Whether the missing bad-sample test lives elsewhere.
- How any of it sounds. The dev report says the new audio behaviour was never heard.
- Anything in a morning list stored outside the files I searched.

## 7. State at the end of the night

Commits on `main`, one per stage: baseline (stage 0), A8 and A11 (1), A5 (2), B1 (3), B2 (4), A10 tests (5), and the A1 and A2 commit (6, partial). Tests: 70 bridge tests and 21 music tests pass.

**Needs the headset tomorrow.**
- Record a session first: `NeuroTone.exe --record`, or press R in the page. That one file then drives every later check with `--check-recording` and `--replay-features`.
- Check the timestamps: does BlueMuse stamp each sample, and is the rate 256 Hz?
- Channel order: the code still does not name channels; the simulator assumes TP9, AF7, AF8, TP10. Read the real order from the stream description before A3.
- Baseline scaling, the 0.09 and 0.10 scale factors (A6), and smoothing time (A7).
- Whether the hold, fade and recovery times (1 s, 3 s, 1.5 s) and the 0.5 s and 1 s detection delays feel right with real contact loss.
- Whether the new filter changes the band values you expect to see (alpha with eyes closed, beta with a clench).
- Whether the blink and jaw sizes in the simulator resemble real ones.

**Needs ears.** The detune (alpha) and echo (theta) mappings, their sizes, and the fade to neutral have not been heard. `p5/audio.js` and the page have no automated tests. `dist/NeuroTone.exe` has not been rebuilt, so it still has the old mapping and none of tonight's bridge changes; rebuild from Bash as the dev report describes before using it.

**Not verified at all tonight.** Hardware paths (BlueMuse, the Arduino, real LSL streams), the live `StreamInlet` code path with real timestamps, and the R key in the page (written, but not run in a browser).

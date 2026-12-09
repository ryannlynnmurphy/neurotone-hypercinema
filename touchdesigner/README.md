# touchdesigner

**the short version:** touchdesigner is where the visuals started. the finished piece does not run in it. it runs in python and chrome, and everything touchdesigner receives is the same data the browser version receives.

if you only open one thing: **`final.toe`**. it is the newest and the smallest.

## why there are so many files

because the project went through three touchdesigner versions over a few weeks, and touchdesigner keeps copies. there are really **three patches and one script**. the extra copies on ryann's laptop (`NeuroTone.5.toe`, `final.7.toe`, and a second `final.toe` on her desktop) are byte-for-byte identical to ones in this folder. they are touchdesigner's "save incremental" copies, so they are not in the repo.

| file | date | size | what it is | open it when |
|---|---|---|---|---|
| **`final.toe`** | dec 7 | 6 kb | the latest patch. one osc in chop on port 7000 that receives every signal as a named channel, plus a video file in. small on purpose: it only *receives*. | you want to build your own visuals on the live data. **start here.** |
| **`build_neurotone.py`** | dec 8 | 15 kb | not a patch, a script. paste it into touchdesigner's textport and it builds the whole particle + glow + synth network for you. | you want to see everything the instrument can drive, or hear the synth inside td. |
| `old_NeuroTone_builder_output.toe` | dec 4 | 117 kb | what the script produced when ryann ran it and saved. the big one. | you want the finished particle network without running the script. |
| `old_MuseTouchDesigner_port9000.toe` | nov 12 | 4 kb | the very first patch. one osc in chop on port **9000**, one signal (`/eeg/level`, how much the headband signal is moving) making a sine wave bigger and smaller. | never, unless you are curious where it began. it does not work with the current data (wrong port, one signal). |

how they relate, in order:

```
nov 12  old_MuseTouchDesigner_port9000.toe     one signal, one sine wave
dec  4  old_NeuroTone_builder_output.toe       everything, built by a script
dec  7  final.toe                              everything, but only the receiving end
```
the browser version was decided on dec 3, right after the builder script, and it is what the finished piece runs on. the touchdesigner files above were kept alongside it.

## how touchdesigner gets the data

touchdesigner cannot talk to a muse headband or an arduino by itself, so python does it:

1. `muse_to_td.py` (in the main folder) reads the muse and arduino and sends every value to **udp port 7000** as osc messages.
2. in touchdesigner, an **osc in chop** on port 7000 turns each message into a named channel: `neuro/eeg/alpha`, `neuro/controller/pot1`, `midi/last_note`, and so on. the full list is in the main [`README.md`](../README.md) and at the top of `muse_to_td.py`.
3. anything in the patch can read those channels.

no hardware? run `py muse_to_td.py --simulate` and the channels move on their own.

## using it

**the quick way, `final.toe`:**
1. run `py muse_to_td.py --simulate` and leave it open.
2. open `final.toe`. the channels move.
3. `moviefilein1` points at a path on ryann's laptop. point it at any file in `hypercinema_ready/video_full/`.

**the full network, `build_neurotone.py`:**
1. run `py muse_to_td.py --simulate`.
2. in touchdesigner open the textport (alt+t) and paste:
   ```
   exec(open(r'C:\path\to\this\repo\touchdesigner\build_neurotone.py').read())
   ```
3. it creates `/project1/neurotone`. open `out` inside it to see the picture. re-running replaces it.

what it builds, in one line each:
- a **script chop** running a 3000-particle numpy simulation driven by the brain bands, head tilt, pulse and raw eeg
- a **geometry comp** that draws one sphere per particle, through a **render top**
- a **feedback + blur** loop for trails and glow (custom parameters `Trails` and `Glow` on the container)
- a live scope of the four raw eeg electrodes
- a **synth** made of audio oscillator chops, a low-pass filter chop and an audio device out chop

**to hear it:** raise the **`Master`** parameter on the `neurotone` container above 0. it starts at 0 so nothing blasts out. this synth is a simpler cousin of the python one, not a copy.

## why the finished piece left touchdesigner

- **resolution.** touchdesigner non-commercial caps images at 1280x720. the piece is full-screen 1080p video.
- **the osc link kept dropping.**
- the browser version draws at the screen's real size and plays the video itself.

it did not need rewriting from scratch: both versions listen to the same osc data, so a visual built in one can be moved to the other.

## not verified

- **i could not open the `.toe` files to check inside them.** the channel names (`oscin1`, `all_of_muse_arduino_`, `moviefilein1`) come from ryann's notes on the project. if a name differs when you open it, the file is right and this page is wrong.
- `build_neurotone.py` was only tested with a mock harness and one save from touchdesigner on one machine. some parameter names were guessed. where one is wrong the script prints `[skip]` or `[fail]` in the textport. those lines are the exact things to fix.
- the muse headband was not streaming during those tests, so the particles ran on simulated or drifting data.

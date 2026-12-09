# NeuroTone: final project documentation

*Ryann Lynn Murphy, Physical Computing, NYU ITP, fall 2026. This is the written documentation handed in with the project. The shorter technical guide is [`DOCUMENTATION.md`](DOCUMENTATION.md) and the quick start is the [README](README.md). Photos referred to below are still to be added to `docs/images/`.*

## What it is

NeuroTone is a video installation you play with your body. A Muse 2 headband, an Arduino controller I built, and a MIDI keyboard drive a synth and a screen of found video. The picture and the sound are the same material: every clip is both what you see and a sample the synth plays.

The clips are personal recordings, iPhone videos and screen recordings cut into sentences. On screen, a field of particles is born on the edges of the people in the footage. Each particle carries a hidden amount of resource. A few hold almost all of it and the rest hold almost none. The rich ones are large, bone-white, sharp and long-trailed, and they pull a spotlight toward themselves. The poor ones are small, slate-blue, soft and dim, and they drift to the edges. Playing the instrument gives resource to some particles and takes it from others, because the total is fixed. Whoever is given light is seen. Everyone else sinks.

An audience sees and hears three things:

- **Screen 1:** the video, with the particle economy and glitch effects drawn over it.
- **Screen 2:** a data page that shows the instrument being played: dials, button, board motion, head position, a piano, and brain-wave and pulse graphs.
- **Headphones or speakers:** a slow minor-pentatonic melody over a drone, a house beat that comes and goes, and the video's own sound chopped into samples.

*[Photo to add: the full setup on a workbench. The video screen shows the particles, the laptop shows the data page, and in front of them sit the Arduino breadboard with its two knobs, the Akai MIDI keyboard, the headphones and the Muse headband.]*

## The question underneath

The piece is about whose story gets told and how, and what resources mean for how people are perceived. I think of that as four questions that depend on each other. Who gets to express themselves. Who gets heard when they do. Who gets a freer life because they were heard. Who gets to think freely at all.

The instrument puts each of them in the player's hands. Expressing takes a body, and NeuroTone began as an instrument that any body could play, with several small inputs and none of them required. Being heard is the spotlight, which goes to whoever the player feeds. A free life is the fixed total: light given to one particle is light taken from another, so no one is seen for free. Thinking is the headband, which reads a crude trace of the player's brain and lets it change what the audience sees. The section on the brain signal says exactly how crude it is.

The player is never neutral in this piece. Every note gives light to someone, and the audience watches who.

*[Photo to add: a player with the Muse headband under headphones, looking down at the data page while the video screen responds. Leaning forward or back changes the loudness.]*

## The Arduino controller

The controller is the part of the instrument that my hands touch, and the one thing in it I built from bare components. An Arduino Nano 33 IoT reads two knobs, one button and its own gyroscope twenty times a second and sends the numbers to the laptop as one line of text. The sketch does no music. It only reports what the hand is doing, and every decision about what that means is made later, in Python.

### Wiring

| Part | Connection |
|---|---|
| Potentiometer 1 | Centre pin (wiper) to A0. Outer pins to 3.3 V and GND. |
| Potentiometer 2 | Centre pin (wiper) to A1. Outer pins to 3.3 V and GND. |
| Button | One side to A6, the other to GND. No resistor, because the sketch turns on the board's internal pull-up. |
| Gyroscope | The LSM6DS3 already on the board. No wiring. Needs the Arduino_LSM6DS3 library from the Arduino IDE Library Manager. |
| Link to the laptop | USB, which carries power and serial data at 115200 baud. |

### The sketch

File: [`neurotone/arduino/eeg_music_controller.ino`](neurotone/arduino/eeg_music_controller.ino)

```cpp
/*
  NeuroTone: Arduino controller (two knobs, one button, built-in gyroscope)
  Board: Arduino Nano 33 IoT

  Potentiometer 1 center/wiper: A0
  Potentiometer 2 center/wiper: A1
  Play/Pause button: A6 -> button -> GND
  Gyroscope: the LSM6DS3 on the board. No wiring. Install the library
  "Arduino_LSM6DS3" from Arduino IDE > Library Manager before uploading.

  CSV over USB Serial, 20 lines per second:
    pot1,pot2,button1,gx,gy,gz
  Button value is 1 while pressed, 0 while released.
  gx, gy, gz are rotation speed in degrees per second (whole numbers).
  If the gyroscope cannot start, the line is the older three fields: pot1,pot2,button1
  Both potentiometers are powered from 3.3V and GND.
*/

#include <Arduino_LSM6DS3.h>

const int POT1 = A0;
const int POT2 = A1;
const int BUTTON_PLAY = A6;

bool haveGyro = false;
int gx = 0, gy = 0, gz = 0;

void setup() {
  Serial.begin(115200);
  analogReadResolution(10); // potentiometer readings: 0-1023
  pinMode(BUTTON_PLAY, INPUT_PULLUP);
  haveGyro = IMU.begin();
  Serial.println("Controller test started");
  Serial.println(haveGyro ? "Pot1,Pot2,Button1,GyroX,GyroY,GyroZ" : "Pot1,Pot2,Button1 (gyroscope not found)");
}

void loop() {
  int pot1 = analogRead(POT1);
  int pot2 = analogRead(POT2);
  int button1 = digitalRead(BUTTON_PLAY) == LOW ? 1 : 0;

  if (haveGyro && IMU.gyroscopeAvailable()) {
    float x, y, z;
    IMU.readGyroscope(x, y, z);   // degrees per second
    gx = (int)round(x);
    gy = (int)round(y);
    gz = (int)round(z);
  }

  Serial.print(pot1);
  Serial.print(',');
  Serial.print(pot2);
  Serial.print(',');
  Serial.print(button1);
  if (haveGyro) {
    Serial.print(',');
    Serial.print(gx);
    Serial.print(',');
    Serial.print(gy);
    Serial.print(',');
    Serial.print(gz);
  }
  Serial.println();

  delay(50); // 20 readings per second
}
```

### How the sketch works

**Setup, once at power-up.** It opens the serial port at 115200 baud and sets the analog inputs to 10 bits, so each knob reads from 0 to 1023. It sets A6 as `INPUT_PULLUP`, which holds the pin high until the button connects it to ground. It then tries to start the gyroscope and remembers whether that worked in `haveGyro`. It prints two text lines, a start message and a column header. Those are labels for a person watching the serial monitor and are not data.

**Loop, twenty times a second.** It reads both knobs. It reads the button and flips it, because a pull-up button reads low when pressed, so the sketch reports 1 while pressed and 0 while released. If the gyroscope is working and has a new sample, it reads rotation speed on three axes in degrees per second and rounds each to a whole number. If there is no new sample it sends the previous values again, so the line is never short. It prints the values separated by commas, ends the line, and waits 50 milliseconds.

If the gyroscope fails to start, the loop sends only the first three fields. Anything reading the port has to accept both line shapes.

**What a line looks like.** `512,87,0,-3,14,2` means knob 1 is near the middle, knob 2 is low, the button is up, and the board is turning slowly. Knobs run from 0 to 1023, the button is 0 or 1, and the gyro values are degrees per second.

### What each reading does in the piece

| Reading | What the player does | Result in the piece |
|---|---|---|
| Knob 1 | Turn it | Steps through the key (A, B, C, D, E, F, G) and sweeps the sound from dark and muffled on the left to bright on the right. Each step plays a bell. |
| Knob 2 | Turn it | Steps through five registers and sets echo and reverb from dry on the left to drenched on the right. Each step plays a low bell. |
| Button | Press | Starts the hi-hats: a crash, then 16th-note hats with open hats on the offbeats. Press again to stop. |
| Gyroscope | Move or twist the board | Adds vibrato and shimmer to the melody, pushes the mood toward party, and bends the pitch up by as much as 3 semitones. |

The stepping and sweeping happen in the synth, not in the sketch. The sketch sends raw numbers, and `bridge.py` finds the board by its USB ID and reconnects if it is unplugged.

### One out-of-date comment

The header comment still calls the button Play/Pause. In the current piece the button starts and stops the hi-hats. The sketch's behaviour has not changed, since it only reports whether the button is down, so only the comment is wrong. I have left the code above exactly as it is on the board.

## Parts and how the signals flow

| Part | Role |
|---|---|
| Arduino Nano 33 IoT | Controller: 2 potentiometers, 1 button, built-in gyroscope |
| Muse 2 headband and BlueMuse | EEG brain bands, head motion and pulse, streamed over Lab Streaming Layer |
| MIDI keyboard (Akai LPK25) | Plays notes and adds to the visuals |
| Windows laptop and headphones | Runs everything, in Python and Chrome |

Each program in the chain passes its results to the next one.

```
Arduino --USB serial--> bridge.py --WebSocket 8765--> muse_to_td.py --OSC UDP--> neurotone_synth.py (sound, picks clips)
Muse 2 --BlueMuse (LSL)-> bridge.py                                              \--> cinema_server.py --WebSocket 8781--> video page + data page
MIDI keyboard ------------------------ midi_to_osc.py --OSC UDP---------------->  both of the above
```

- `bridge.py` reads the Arduino and the Muse. It turns raw EEG into alpha, beta, theta and delta band levels, head motion into pitch, roll and energy, and pulse into beats per minute.
- `muse_to_td.py` re-sends everything as OSC messages.
- `neurotone_synth.py` is the audio engine and the director. It chooses which clip plays next from the player's state, plays it to the end, and tells the page what is playing.
- `cinema_server.py` serves the pages on port 8780 and pushes live state to them about 30 times a second.
- `midi_to_osc.py` forwards the keyboard.
- `web/index.html` is the video page, drawn with WebGL. `web/data.html` is the data page.
- `neurotone_run.py` starts and supervises all of it.

## Controls: what the rest does

The Arduino's knobs, button and gyroscope are described above. These are the other three ways in.

### Muse 2 headband

| Signal | Effect |
|---|---|
| Lean forward or back | Quieter or louder, and the video's sound follows |
| Tilt left or right | Pans the sound left or right |
| Head movement | Vibrato depth; turning adds octave shimmer |
| Alpha (calm) | Wider melody range, louder drone, more light to give in the visuals |
| Beta (alert) | Faster, brighter melody; less light to give |
| Theta and delta | Echo amount and note length (theta), reverb size (delta) |
| Pulse | A soft thump on each heartbeat; sets vibrato speed |
| Overall calm or alert | Chooses the next clip: calm clips or intense ones |

### MIDI keyboard

Keys from C3 upward play those pitches, bent by the board's twist. The ten low keys from C2 add drum layers. Each note gives resource to the particle group for that pitch class, and the player's notes weigh more than the machine's own.

### Computer keyboard

Press **Tab** in the video window for the on-screen list.

| Keys | Effect |
|---|---|
| 1 to 0 | Play the video's sound as samples |
| Q to P | Play synth notes |
| A to ; | Toggle drum layers |
| Space or B | Turn the house beat off and on |
| \\ | Drop |
| ' | Stutter the video |
| Z X | Octave |
| C V | Key |
| N | Scale |
| M , . / | Bend, echo throw, reverb flood |
| Enter | Mood |
| [ ] | Tempo |
| F11 | Full screen |

## The visuals: a particle economy of light

The screen is a small economy. About 2200 particles are born on the edges of the people in each clip, using a mask of the person for every clip, and they live in a simulation on the computer's CPU.

- **Resource** is spread very unevenly and its total is fixed. Giving light to some particles takes it from others, and light that was given drains back over about 7 seconds.
- **Rich and poor look different.** Size, brightness, sharpness, trail length and pull toward the centre all rise with resource. Poor particles are small, dim and short-trailed, and the beat pushes them outward.
- **The spotlight** is a soft light that slowly follows the weighted centre of the rich particles. Outside it the picture drops to about half brightness and loses colour, and it never goes fully black.
- **The Muse changes the economy:** alpha raises the total light available and widens the spotlight, and beta lowers it.
- **The palette** is bone white and slate, plus whatever colour is on the people in the footage.
- **Cuts** between clips are hard. There are no fades and no black gaps.

The footage is a pool of sentence-length pieces cut at pauses from the original recordings, plus clips with no speech, played at 1080p with their audio. The pool is listed in `hypercinema_ready/manifest.json`, and a clip can be removed by setting `"skip": true` on it. 99 of the 106 clips are currently in use. Transcripts were made with Windows' built-in speech recognizer and are rough on old footage.

## The brain signal: what it does and what it doesn't

Alpha, theta, beta and delta power from the four electrodes of a consumer headband is a rough, slow signal. Contact quality, muscle tension, blinks and movement all change it. In the first version of this project about 40 percent of samples were missing or pinned at the electrode limit, which made early values extreme.

In the final piece the headband has a larger part than it did in the first version. Alpha and beta change the melody's range and speed, the loudness of the drone, and how much light the player has to give. The overall balance of the two chooses whether the next clip is a calm one or an intense one. The keys and knobs still play the notes. The headband sets the conditions around them.

"Calm" and "alert" are my labels for alpha and beta. They are not readings of what the person feels, and the piece does not claim to know what anyone is thinking. A crude trace is being given real influence over who is seen on screen, and the data page shows that trace to the audience as brain-wave and pulse graphs, so they can see what the system is using.

Brain, pulse and movement data are sensitive. Everything here runs on the one laptop, and nothing is sent to an outside server. Anyone who plays the piece wears the headband voluntarily, and anyone who records a session should say what is stored.

## Running it and fixing it

Before starting, plug in the Arduino and the MIDI keyboard, set the headphones as the Windows default output, put the Muse on, and make sure BlueMuse is installed. (macOS and Linux: see the README. Add `sim` to run with fake sensor data on any system.)

1. Double-click `Launch NeuroTone.cmd`. Add `sim` to run with fake sensor data and nothing plugged in.
2. After about 20 seconds the video window and the data window open. Drag each to its screen. F11 makes the video full screen.
3. In BlueMuse, check that the Muse is streaming. The launcher asks BlueMuse to start and nudges it once a minute. Put the headband on and wait 10 to 20 seconds for the signal to settle.
4. To stop, double-click `Stop NeuroTone.cmd`.

`Status NeuroTone.cmd` shows what is running and whether the Arduino and Muse are connected. `Check Arduino.cmd` stops NeuroTone and listens to the board for 5 seconds. It should say GOOD with about 100 lines, which is what 20 lines a second for 5 seconds adds up to.

`neurotone_run.py` keeps the piece running. It starts every program hidden and in order, each with its own log in `logs\`. It restarts any program that dies, waiting 1, 2, 5 and then 10 seconds. Every 15 seconds it checks that the server and bridge still answer and restarts one that has hung. It stops leftovers from earlier runs and the Arduino IDE's serial monitor, which locks the COM port, and it keeps Windows from sleeping. The synth reopens its audio output if the headphones are unplugged and ignores bad sensor values. The page recovers from a bad frame and reloads itself if the GPU resets.

| Symptom | Cause and fix |
|---|---|
| "Access is denied" on COM3 | Something else holds the port, such as the Arduino IDE serial monitor or plotter, or an old run. Close the monitor or run `Stop NeuroTone.cmd`, then launch again. |
| Arduino not found | Try another USB cable, since many are charge-only. `Check Arduino.cmd` lists the ports Windows sees. |
| No sound | Set the headphones as the Windows default output, then relaunch. The synth reads the default device at start and when it reconnects. |
| Muse: electrodes are not touching skin | The headband is off or loose. Push hair away from the forehead and from behind the ears. |
| Muse: waiting | In BlueMuse press Start Streaming, and check that the headband and Bluetooth are on. |
| Video window blank or frozen | Close it and run `Launch NeuroTone.cmd` again, or open <http://localhost:8780>. |
| Something stopped | Read `logs\supervisor.log` for what was restarted and when, and the log named after that program. |

## Known limits

- The lean and tilt directions of the Muse were set from the first version's mapping. If forward and back or left and right feel reversed in the room, it is a one-line sign flip (`PITCH_SIGN` or `ROLL_SIGN`).
- The bridge's memory grows slowly, about 0.3 MB a minute, so a restart is sensible after many hours.
- The camera does not yet pan or push in toward the spotlight. Only the light follows the rich particles.
- Speech transcripts are machine-made and imperfect.
- In the first version the Arduino dropped its USB connection 26 times in one evening and I never found the cause. The supervisor now reconnects the board, but I have not re-measured how often it drops.
- Not yet checked for this version, and carried over from the first: testing with disabled musicians, a mount for the hand-held board, access for screen-reader and switch users, and a photosensitivity check on the moving visuals. **[Confirm which of these still apply before handing in.]**

## File map

| File or folder | What it is |
|---|---|
| `neurotone/arduino/eeg_music_controller.ino` | The Arduino sketch, in full above |
| `neurotone/bridge/bridge.py` | Arduino and Muse in, features out |
| `Launch NeuroTone.cmd`, `Stop NeuroTone.cmd`, `Status NeuroTone.cmd`, `Check Arduino.cmd` | The four buttons |
| `neurotone_run.py` | Supervisor |
| `muse_to_td.py`, `midi_to_osc.py` | OSC senders |
| `neurotone_synth.py` | Sound engine and clip director |
| `cinema_server.py`, `web/index.html`, `web/data.html` | Server, video page, data page |
| `hypercinema_ready/` | Clips, audio, masks and manifest |
| `logs/` | Runtime logs and status.json |
| `touchdesigner/` | A separate TouchDesigner version made for the hypercinema class, not used by this pcomp piece |
| `web/index.html.bak_before_theme_20261207` | The page before the resource-economy visuals |

## Credits and AI disclosure

**AI use.** I used Claude (Anthropic) through Claude Code to help write the code, the tests, the project reports and this documentation. Claude wrote and edited large parts of the bridge, synth, visuals and Arduino sketch under my direction, and drafted this document from the project's own notes and source. The decisions, the hardware, the footage, the testing and what I claim are mine.

**Tools and code used.** BlueMuse (Muse to LSL); Lab Streaming Layer (pylsl); the Arduino_LSM6DS3 library; the Arduino IDE; Python; WebGL and Chrome. Add links and licences, and credit any Pcomp lab code the Arduino sketch was based on.

**Related work to look up and cite properly:** Eduardo Miranda's work on brain-computer music interfaces; adaptive instruments and organisations such as Soundbeam, Skoog, Eyejam, Drake Music and Open Up Music; and the disability-rights principle "nothing about us without us." I have not checked these line by line, so drop anything I can't source.

**Still to add.** A closer photo of the Arduino board and its wiring, since the setup photo shows it small; a screen recording of the piece running; the names and dates for credits; and my own artist's statement, in my voice. The "What it is" section is a draft to reword.

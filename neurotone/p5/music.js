/*
  NeuroTone: music and mapping logic. No drawing and no audio here, so it can be tested in Node.

  Everything about "which input controls what" lives in this file:
    MAPPING      which pot does what, how many zones, how the register zones sound
    soundParams  how EEG, head movement and pulse shape the sound

  To change what a pot does, edit MAPPING (and, for a new meaning, the small block
  in sketch.js that reads it). To change how the body inputs shape the timbre,
  edit soundParams.
*/

const NOTE_NAMES = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B"];

const SCALES = {
  major: { label: "MAJOR", steps: [0, 2, 4, 5, 7, 9, 11] },
  minor: { label: "MINOR", steps: [0, 2, 3, 5, 7, 8, 10] }   // natural minor
};

const MAPPING = {
  // Pot 1 picks the chord by scale degree (I to vii). Pot 2 picks the register.
  pot1: "degree",
  pot2: "register",
  potMax: 1023,             // the Arduino sketch uses 10-bit readings: 0 to 1023
  degreeZones: 7,
  hysteresis: 0.18,         // fraction of a zone the pot must pass the edge by before the zone changes
  baseMidi: 60,             // chord root sits at C4 plus the key, before the register shift
  // Register zones, low to high. octave is in octaves from base. open moves the middle
  // note of the chord up an octave. bass adds the chord root one octave below.
  registers: [
    { octave: -1, open: false, bass: false },
    { octave: -1, open: true,  bass: false },
    { octave: 0,  open: false, bass: true },
    { octave: 0,  open: true,  bass: true },
    { octave: 1,  open: true,  bass: false }
  ]
};

/*
  Turn a raw pot reading into a zone number with hysteresis: once in a zone, the pot must
  go past the zone's edge by a margin before the zone changes, so a reading that jitters
  on a boundary does not flicker between two chords.
  previous is the current zone, or null the first time.
*/
function quantizeWithHysteresis(raw, previous, zones, maxRaw, margin) {
  const max = maxRaw === undefined ? MAPPING.potMax : maxRaw;
  const hys = margin === undefined ? MAPPING.hysteresis : margin;
  const width = (max + 1) / zones;
  const value = Math.max(0, Math.min(max, Number(raw) || 0));
  const direct = Math.min(zones - 1, Math.floor(value / width));
  if (previous === null || previous === undefined || previous < 0 || previous >= zones) return direct;
  const low = previous * width - hys * width;
  const high = (previous + 1) * width + hys * width;
  if (value >= low && value < high) return previous;
  return direct;
}

// Roman numeral and chord name from the semitone shape of the chord.
function chordQuality(third, fifth, seventh) {
  if (third === 4 && fifth === 7) return seventh === null ? "major" : (seventh === 11 ? "maj7" : "dom7");
  if (third === 3 && fifth === 7) return seventh === null ? "minor" : "min7";
  if (third === 3 && fifth === 6) return seventh === null ? "dim" : (seventh === 9 ? "dim7" : "half-dim7");
  if (third === 4 && fifth === 8) return seventh === null ? "aug" : "aug7";
  return "other";
}

const QUALITY_SUFFIX = {
  major: "", minor: "m", dim: "dim", aug: "aug",
  maj7: "maj7", dom7: "7", min7: "m7", dim7: "dim7", "half-dim7": "m7♭5", aug7: "aug7", other: "?"
};
const ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII"];

function romanNumeral(degree, quality) {
  const base = ROMAN[degree];
  const lower = ["minor", "dim", "min7", "dim7", "half-dim7"].includes(quality);
  let text = lower ? base.toLowerCase() : base;
  if (quality === "dim" || quality === "dim7") text += "°";
  if (quality === "half-dim7") text += "ø";
  if (quality === "aug" || quality === "aug7") text += "+";
  if (["maj7", "dom7", "min7", "dim7", "half-dim7", "aug7"].includes(quality)) {
    text += quality === "maj7" ? "maj7" : (quality === "dim7" || quality === "half-dim7" ? "" : "7");
  }
  return text;
}

/*
  Build the chord for a scale degree.
    rootPc    0 to 11, the key (C = 0)
    scaleName "major" or "minor"
    degree    0 to 6 (I to vii)
    seventh   true to add the 7th
    register  index into MAPPING.registers
  Returns { midi: [sorted MIDI notes], name, roman, quality, rootPc }.
*/
function buildChord(rootPc, scaleName, degree, seventh, register) {
  const steps = SCALES[scaleName].steps;
  const reg = MAPPING.registers[Math.max(0, Math.min(MAPPING.registers.length - 1, register || 0))];
  const tonic = MAPPING.baseMidi + rootPc;
  const noteAt = (index) => tonic + steps[index % 7] + 12 * Math.floor(index / 7);
  const indices = [degree, degree + 2, degree + 4];
  if (seventh) indices.push(degree + 6);
  let notes = indices.map(noteAt);
  const root = notes[0];
  const third = (notes[1] - root) % 12;
  const fifth = (notes[2] - root) % 12;
  const sev = seventh ? (notes[3] - root) % 12 : null;
  const quality = chordQuality(third, fifth, sev);
  if (reg.open) {
    // Move the second note up an octave: root, fifth, (seventh), third.
    const [r, t, ...rest] = notes;
    notes = [r, ...rest, t + 12];
  }
  notes = notes.map((n) => n + 12 * reg.octave);
  if (reg.bass) notes.unshift(root + 12 * reg.octave - 12);
  notes.sort((a, b) => a - b);
  const pc = ((root % 12) + 12) % 12;
  return {
    midi: notes,
    name: NOTE_NAMES[pc] + QUALITY_SUFFIX[quality],
    roman: romanNumeral(degree, quality),
    quality,
    rootPc: pc
  };
}

function midiName(midi) { return NOTE_NAMES[((midi % 12) + 12) % 12] + (Math.floor(midi / 12) - 1); }
function midiToFrequency(midi) { return 440 * Math.pow(2, (midi - 69) / 12); }

function clamp01(v) { return Math.max(0, Math.min(1, Number.isFinite(v) ? v : 0)); }
function lerp(a, b, t) { return a + (b - a) * t; }

/*
  How the sensors shape the sound. Inputs are all 0 to 1 except bpm.
    alpha, theta, beta    EEG band power, centred on the baseline (0.5 = baseline). EEG shapes timbre only.
    headPitch, headRoll   head tilt from the accelerometer (0.5 = level after calibrate)
    motion                how much the head is moving (accelerometer)
    gyro                  how fast the head is turning (Muse gyroscope)
    arduinoBend           Arduino gyroscope twist, -1 to +1 (0 when still or absent)
    bpm                   pulse rate from PPG, 0 when there is no reading
    eegInfluence          the EEG slider, 0 to 1
    bodyInfluence         the BODY slider, 0 to 1 (scales tilt, motion, gyro and pulse)

  Who controls what:
    EEG alpha     detune width: how far apart the two oscillators of each note sit (0 to 6 cents, 3 at baseline)
    EEG theta     echo: more echo above baseline, less below
    EEG beta      filter: opens and closes the tone
    head nod      loudness: looking down is soft (piano), level is mezzo-forte, tipping up is loud (forte)
    head tilt     left/right pan
    movement      vibrato depth: how far the pitch wobbles
    pulse rate    vibrato speed: a faster heart is a faster vibrato
    turning       upper-octave shimmer, and a wider detune between the two voices of each note
    Pots, button  chord degree, register and play/pause (read in sketch.js)
    Arduino gyro  pitch wheel: twist the Arduino one way to bend every note up, the other way to bend down,
                  and it springs back when you stop (not scaled by the BODY slider: it is held in the hand)

  EEG is a noisy creative input. Nothing here reads it as a mood or mental state.
*/
const ALPHA_DETUNE_CENTS = 3;    // alpha widens or narrows the detune by this much each way around the 3 cent baseline
const THETA_ECHO = 0.12;         // theta adds or removes this much echo level at its extremes
const NOD_LOUDER = 1.0;          // tipped fully up: level x2 (about +6 dB, forte)
const NOD_SOFTER = 0.75;         // looking fully down: level x0.25 (about -12 dB, piano)
const MAX_LEVEL = 2.2;           // ceiling on the nod level, so the output cannot clip
const VIBRATO_CENTS = 35;        // vibrato depth at full movement
const HAND_BEND_CENTS = 300;     // Arduino gyro bends pitch this far each way (300 cents = a minor third)

function smoothstep01(x) { const t = clamp01(x); return t * t * (3 - 2 * t); }

function soundParams(s) {
  const e = clamp01(s.eegInfluence);
  const b = clamp01(s.bodyInfluence);
  const alpha = lerp(0.5, clamp01(s.alpha), e);
  const theta = lerp(0.5, clamp01(s.theta === undefined ? 0.5 : s.theta), e);
  const beta = lerp(0.5, clamp01(s.beta), e);
  const pitch = lerp(0.5, clamp01(s.headPitch), b);
  const roll = lerp(0.5, clamp01(s.headRoll), b);
  const motion = clamp01(s.motion) * b;
  const gyro = clamp01(s.gyro) * b;

  // Beta opens and closes the filter (timbre).
  const cutoff = 400 * Math.pow(22.5, beta);                    // 400 Hz to 9 kHz, 1.9 kHz at baseline
  const q = 0.7 + 1.6 * beta;

  // Pitch comes only from the Arduino twist. EEG never moves pitch or volume.
  const hand = Math.max(-1, Math.min(1, Number.isFinite(s.arduinoBend) ? s.arduinoBend : 0));
  const pitchCents = hand * HAND_BEND_CENTS;

  // Nod: x is -1 looking fully down, 0 level, +1 head fully back. Level is mezzo-forte (1.0),
  // down gets softer, up gets louder. A small dead zone keeps it steady around level.
  const x = (pitch - 0.5) * 2;
  const ramp = smoothstep01((Math.abs(x) - 0.08) / 0.92);
  const nodLevel = x >= 0 ? 1 + NOD_LOUDER * ramp : 1 - NOD_SOFTER * ramp;
  const level = Math.min(MAX_LEVEL, nodLevel);
  const wet = clamp01(0.04 + 0.28 * Math.max(0, -x) + THETA_ECHO * (theta - 0.5) * 2);   // looking down gets more distant; theta adds or removes echo

  // Movement is vibrato depth, pulse is vibrato speed, turning is shimmer and detune width.
  const vibCents = VIBRATO_CENTS * motion;
  const vibRate = s.bpm > 0 ? lerp(5.5, 3 + 4 * clamp01((s.bpm - 50) / 70), b) : 5.5;   // Hz, 3 to 7
  const octave = 0.8 * gyro;                                    // level of the octave-up voice
  const detune = 3 + ALPHA_DETUNE_CENTS * (alpha - 0.5) * 2 + 20 * gyro;   // cents between the two oscillators of each note

  const tremDepth = Math.min(0.5, 0.03 + 0.08 * motion);
  const fallbackRate = 0.25 + 0.35 * beta;                      // Hz, used when there is no pulse reading
  const pulseRate = s.bpm > 0 ? Math.max(0.4, Math.min(2.5, s.bpm / 60)) : fallbackRate;
  const tremRate = lerp(fallbackRate, pulseRate, b);            // one swell per heartbeat when pulse is present
  const wobble = cutoff * (0.06 + 0.25 * gyro);                 // slow filter movement, in Hz

  // Head tilt pans the sound.
  const pan = (roll - 0.5) * 2 * 0.8;
  return { cutoff, q, detune, tremDepth, tremRate, wobble, pan, wet, pitchCents, level, vibCents, vibRate, octave };
}

const NeuroMusic = {
  NOTE_NAMES, SCALES, MAPPING, quantizeWithHysteresis, buildChord, soundParams,
  midiName, midiToFrequency, clamp01, lerp, romanNumeral, chordQuality, ALPHA_DETUNE_CENTS, THETA_ECHO, HAND_BEND_CENTS
};
if (typeof module !== "undefined" && module.exports) module.exports = NeuroMusic;

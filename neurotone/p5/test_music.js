// Tests for music.js. Run with:  node test_music.js   (needs Node.js; the app itself does not)
const assert = require("node:assert");
const test = require("node:test");
const M = require("./music.js");

test("C major triads by degree", () => {
  const names = [0, 1, 2, 3, 4, 5, 6].map((d) => M.buildChord(0, "major", d, false, 2).name);
  assert.deepStrictEqual(names, ["C", "Dm", "Em", "F", "G", "Am", "Bdim"]);
});

test("roman numerals follow chord quality", () => {
  const roman = [0, 1, 2, 3, 4, 5, 6].map((d) => M.buildChord(0, "major", d, false, 2).roman);
  assert.deepStrictEqual(roman, ["I", "ii", "iii", "IV", "V", "vi", "vii°"]);
});

test("A natural minor triads", () => {
  const names = [0, 1, 2, 3, 4, 5, 6].map((d) => M.buildChord(9, "minor", d, false, 2).name);
  assert.deepStrictEqual(names, ["Am", "Bdim", "C", "Dm", "Em", "F", "G"]);
});

test("sevenths", () => {
  const names = [0, 1, 4, 6].map((d) => M.buildChord(0, "major", d, true, 2).name);
  assert.deepStrictEqual(names, ["Cmaj7", "Dm7", "G7", "Bm7♭5"]);
});

test("chord tones are the right MIDI notes (C major, register zone 2 = octave 0, close, with bass)", () => {
  const chord = M.buildChord(0, "major", 0, false, 2);
  assert.deepStrictEqual(chord.midi, [48, 60, 64, 67]); // bass C3, then C4 E4 G4
});

test("degrees past the octave wrap upward (vii in C is B-D-F)", () => {
  const chord = M.buildChord(0, "major", 6, false, 0);  // register 0: octave -1, no bass
  assert.deepStrictEqual(chord.midi, [59, 62, 65]); // B3 D4 F4
});

test("register changes the height of the same chord, never its name", () => {
  const low = M.buildChord(7, "major", 4, false, 0);
  const high = M.buildChord(7, "major", 4, false, 4);
  assert.strictEqual(low.name, high.name);
  assert.ok(Math.min(...high.midi) > Math.max(...low.midi) - 12);
  assert.ok(high.midi[0] > low.midi[0]);
});

test("open voicing moves the third above the fifth", () => {
  const close = M.buildChord(0, "major", 0, false, 0).midi;
  const open = M.buildChord(0, "major", 0, false, 1).midi;
  assert.deepStrictEqual(close, [48, 52, 55]);
  assert.deepStrictEqual(open, [48, 55, 64]);
});

test("key transposes the chord", () => {
  const inD = M.buildChord(2, "major", 0, false, 2);
  assert.strictEqual(inD.name, "D");
  assert.strictEqual(inD.rootPc, 2);
});

test("quantize: seven zones cover the full 0 to 1023 range", () => {
  assert.strictEqual(M.quantizeWithHysteresis(0, null, 7), 0);
  assert.strictEqual(M.quantizeWithHysteresis(1023, null, 7), 6);
  const seen = new Set();
  for (let v = 0; v <= 1023; v++) seen.add(M.quantizeWithHysteresis(v, null, 7));
  assert.strictEqual(seen.size, 7);
});

test("quantize: jitter on a zone edge does not flicker", () => {
  const width = 1024 / 7;         // about 146.3
  const edge = Math.round(width); // first zone edge
  let zone = M.quantizeWithHysteresis(edge - 3, null, 7);
  assert.strictEqual(zone, 0);
  let changes = 0;
  for (let i = 0; i < 200; i++) {
    const noisy = edge + (i % 2 === 0 ? -4 : 4);  // wobbles across the edge
    const next = M.quantizeWithHysteresis(noisy, zone, 7);
    if (next !== zone) changes++;
    zone = next;
  }
  assert.strictEqual(changes, 0);
});

test("quantize: moving clearly into the next zone does change it, in both directions", () => {
  assert.strictEqual(M.quantizeWithHysteresis(200, 0, 7), 1);
  assert.strictEqual(M.quantizeWithHysteresis(100, 1, 7), 0);
  assert.strictEqual(M.quantizeWithHysteresis(1000, 0, 7), 6);  // a big jump skips zones
});

test("quantize: a sweep up then down visits every zone and never skips back and forth", () => {
  let zone = null;
  const visited = [];
  for (let v = 0; v <= 1023; v += 2) {
    const next = M.quantizeWithHysteresis(v, zone, 7);
    if (next !== zone) visited.push(next);
    zone = next;
  }
  assert.deepStrictEqual(visited, [0, 1, 2, 3, 4, 5, 6]);
  const down = [];
  for (let v = 1023; v >= 0; v -= 2) {
    const next = M.quantizeWithHysteresis(v, zone, 7);
    if (next !== zone) down.push(next);
    zone = next;
  }
  assert.deepStrictEqual(down, [5, 4, 3, 2, 1, 0]);
});

test("soundParams: the EEG slider at 0 ignores EEG, at 1 follows it", () => {
  const base = { alpha: 1, beta: 1, headPitch: 0.5, headRoll: 0.5, motion: 0, gyro: 0, bpm: 0, bodyInfluence: 0.5 };
  const off = M.soundParams({ ...base, eegInfluence: 0 });
  const on = M.soundParams({ ...base, eegInfluence: 1 });
  const neutral = M.soundParams({ ...base, alpha: 0.5, beta: 0.5, eegInfluence: 1 });
  assert.ok(Math.abs(off.cutoff - neutral.cutoff) < 1e-9);
  assert.ok(on.cutoff > off.cutoff * 3);
  assert.ok(on.pitchCents !== off.pitchCents || on.cutoff > off.cutoff);
});

test("soundParams: body inputs pan, open the echo and follow the pulse", () => {
  const base = { alpha: 0.5, beta: 0.5, headPitch: 0.5, headRoll: 0.5, motion: 0, gyro: 0, bpm: 0, eegInfluence: 0.5, bodyInfluence: 1 };
  assert.strictEqual(M.soundParams(base).pan, 0);
  assert.ok(M.soundParams({ ...base, headRoll: 1 }).pan > 0.7);
  assert.ok(M.soundParams({ ...base, headRoll: 0 }).pan < -0.7);
  assert.ok(M.soundParams({ ...base, headPitch: 0 }).wet > M.soundParams(base).wet);
  assert.ok(Math.abs(M.soundParams({ ...base, bpm: 75 }).tremRate - 1.25) < 1e-9);
  assert.strictEqual(M.soundParams({ ...base, bpm: 75, bodyInfluence: 0 }).pan, 0);
  const noBody = M.soundParams({ ...base, bpm: 75, bodyInfluence: 0 });
  assert.ok(noBody.tremRate < 0.7); // falls back to the slow default
});

test("soundParams: always finite and in range", () => {
  for (const v of [0, 0.5, 1, NaN, 5, -3]) {
    const p = M.soundParams({ alpha: v, beta: v, headPitch: v, headRoll: v, motion: v, gyro: v, bpm: v * 100, eegInfluence: v, bodyInfluence: v });
    for (const [k, val] of Object.entries(p)) assert.ok(Number.isFinite(val), `${k} for ${v}`);
    assert.ok(p.pan >= -0.8 && p.pan <= 0.8);
    assert.ok(p.cutoff >= 400 && p.cutoff <= 9001);
  }
});

test("soundParams: EEG shapes timbre only: alpha is detune, theta is echo, beta is filter", () => {
  const base = { alpha: 0.5, theta: 0.5, beta: 0.5, headPitch: 0.5, headRoll: 0.5, motion: 0, gyro: 0, bpm: 0, eegInfluence: 1, bodyInfluence: 1 };
  const flat = M.soundParams(base);
  assert.strictEqual(flat.pitchCents, 0);
  assert.ok(Math.abs(flat.level - 1) < 1e-9);
  assert.ok(Math.abs(flat.detune - 3) < 1e-9);   // baseline detune is unchanged
  const aHi = M.soundParams({ ...base, alpha: 1 }), aLo = M.soundParams({ ...base, alpha: 0 });
  assert.ok(aHi.detune > flat.detune && aLo.detune < flat.detune && aLo.detune >= 0);
  assert.strictEqual(aHi.pitchCents, 0); assert.strictEqual(aLo.pitchCents, 0);
  assert.strictEqual(aHi.level, flat.level); assert.strictEqual(aLo.level, flat.level);
  const tHi = M.soundParams({ ...base, theta: 1 }), tLo = M.soundParams({ ...base, theta: 0 });
  assert.ok(tHi.wet > flat.wet && tLo.wet < flat.wet && tLo.wet >= 0);
  assert.strictEqual(tHi.pitchCents, 0); assert.strictEqual(tLo.pitchCents, 0);
  assert.strictEqual(tHi.level, flat.level); assert.strictEqual(tLo.level, flat.level);
  assert.ok(M.soundParams({ ...base, beta: 1 }).cutoff > flat.cutoff);
  assert.strictEqual(M.soundParams({ ...base, beta: 1 }).pitchCents, 0);
  assert.strictEqual(M.soundParams({ ...base, beta: 1 }).level, flat.level);
  const off = M.soundParams({ ...base, alpha: 1, theta: 1, beta: 1, eegInfluence: 0 });   // the EEG slider at 0 removes every EEG effect
  for (const k of Object.keys(flat)) assert.strictEqual(off[k], flat[k], k);
});

test("soundParams: no EEG value can change pitch or volume, over a sweep", () => {
  const base = { headPitch: 0.5, headRoll: 0.5, motion: 0, gyro: 0, bpm: 0, eegInfluence: 1, bodyInfluence: 1 };
  const ref = M.soundParams({ ...base, alpha: 0.5, theta: 0.5, beta: 0.5 });
  for (let a = 0; a <= 1; a += 0.25) for (let t = 0; t <= 1; t += 0.25) for (let b = 0; b <= 1; b += 0.25) {
    const p = M.soundParams({ ...base, alpha: a, theta: t, beta: b });
    assert.strictEqual(p.pitchCents, ref.pitchCents);
    assert.strictEqual(p.level, ref.level);
  }
});

test("soundParams: nod is a dynamics ladder: down soft, level mezzo-forte, up forte", () => {
  const base = { alpha: 0.5, theta: 0.5, beta: 0.5, headPitch: 0.5, headRoll: 0.5, motion: 0, gyro: 0, bpm: 0, eegInfluence: 1, bodyInfluence: 1 };
  const level = M.soundParams(base).level;
  assert.ok(Math.abs(level - 1) < 1e-9);                                       // level head = mezzo-forte
  const down = M.soundParams({ ...base, headPitch: 0 }).level;
  const up = M.soundParams({ ...base, headPitch: 1 }).level;
  assert.ok(down < 0.3 && up > 1.9);
  let prev = -1;
  for (let v = 0; v <= 1.0001; v += 0.05) {                                    // louder and louder, never dips back
    const l = M.soundParams({ ...base, headPitch: v }).level;
    assert.ok(l >= prev - 1e-9, `level not rising at ${v}`);
    prev = l;
  }
  assert.ok(M.soundParams({ ...base, headPitch: 0.54 }).level > 0.98 && M.soundParams({ ...base, headPitch: 0.54 }).level < 1.02);
  assert.ok(M.soundParams({ ...base, headPitch: 1 }).level <= 2.2 + 1e-9); // never past the ceiling
  assert.strictEqual(M.soundParams({ ...base, headPitch: 0, bodyInfluence: 0 }).level, level); // BODY slider at 0 ignores the head
  assert.ok(M.soundParams({ ...base, headPitch: 0 }).wet > M.soundParams({ ...base, headPitch: 1 }).wet); // down is more distant
});

test("soundParams: movement is vibrato depth, pulse is vibrato speed, turning is shimmer", () => {
  const base = { alpha: 0.5, theta: 0.5, beta: 0.5, headPitch: 0.5, headRoll: 0.5, motion: 0, gyro: 0, bpm: 0, eegInfluence: 1, bodyInfluence: 1 };
  const still = M.soundParams(base);
  assert.strictEqual(still.vibCents, 0);
  assert.strictEqual(still.octave, 0);
  assert.ok(M.soundParams({ ...base, motion: 1 }).vibCents > 30);
  assert.strictEqual(M.soundParams({ ...base, motion: 1, bodyInfluence: 0 }).vibCents, 0);
  assert.ok(M.soundParams({ ...base, bpm: 110 }).vibRate > M.soundParams({ ...base, bpm: 55 }).vibRate);
  const r = M.soundParams({ ...base, bpm: 200 }).vibRate;
  assert.ok(r >= 3 && r <= 7);
  assert.ok(M.soundParams({ ...base, gyro: 1 }).octave > 0.7);
  assert.ok(M.soundParams({ ...base, gyro: 1 }).detune > still.detune);
  assert.strictEqual(M.soundParams({ ...base, motion: 1 }).pitchCents, 0);       // movement does not bend pitch itself
});

test("soundParams: twisting the Arduino bends pitch up or down, like a pitch wheel", () => {
  const base = { alpha: 0.5, theta: 0.5, beta: 0.5, headPitch: 0.5, headRoll: 0.5, motion: 0, gyro: 0, bpm: 0, eegInfluence: 1, bodyInfluence: 1 };
  assert.strictEqual(M.soundParams(base).pitchCents, 0);                                  // still or absent: no bend
  const up = M.soundParams({ ...base, arduinoBend: 1 }).pitchCents;
  const down = M.soundParams({ ...base, arduinoBend: -1 }).pitchCents;
  assert.strictEqual(up, M.HAND_BEND_CENTS);
  assert.strictEqual(down, -M.HAND_BEND_CENTS);
  assert.ok(M.soundParams({ ...base, arduinoBend: 0.3 }).pitchCents < up);
  assert.strictEqual(M.soundParams({ ...base, arduinoBend: 1, bodyInfluence: 0, eegInfluence: 0 }).pitchCents, up); // hand-held: neither slider scales it
  assert.strictEqual(M.soundParams({ ...base, alpha: 1, arduinoBend: 1 }).pitchCents, M.HAND_BEND_CENTS);   // only the hand moves pitch
  assert.strictEqual(M.soundParams({ ...base, arduinoBend: 1 }).level, M.soundParams(base).level);   // pitch only, not volume
  for (const v of [NaN, -9, 9, undefined]) assert.ok(Number.isFinite(M.soundParams({ ...base, arduinoBend: v }).pitchCents));
});

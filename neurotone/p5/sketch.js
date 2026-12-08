/*
  NeuroTone: p5.js canvas interface.
  The whole interface is drawn here. No CSS, no DOM controls.

  Input comes from the bridge over a WebSocket:
    controller  pot1, pot2, button1, button2       (Arduino)
    eeg         alpha, beta, theta, delta          (Muse EEG, 0..1, 0.5 = baseline)
    motion      pitch, roll, energy, gyro          (Muse accelerometer + gyroscope)
    pulse       bpm, beat_count                    (Muse PPG)
  Which input shapes which part of the sound is in music.js (MAPPING and soundParams).
  EEG is a noisy creative input. Nothing here reads it as emotion or mental state.
*/

const M = NeuroMusic;
const engine = new PadEngine();

const NEUTRAL = {
  controller: { pot1: 512, pot2: 512, button1: 0, button2: 0 },
  serial: { connected: false, port: "", ports: [], needs_choice: false, error: "" },
  eeg: { connected: false, status: "EEG waiting", stream_name: "", alpha: 0.5, beta: 0.5, theta: 0.5, delta: 0.5, calibrating: false, calibration_progress: 0 },
  motion: { pitch: 0.5, roll: 0.5, pitch_deg: 0, roll_deg: 0, energy: 0, gyro: 0, acc_connected: false, gyro_connected: false },
  pulse: { bpm: 0, valid: false, beat_count: 0, connected: false },
  sources: { eeg: false, acc: false, gyro: false, ppg: false },
  stream_names: {},
  simulate: false,
  bridge: { running: false, error: "" }
};

let latest = JSON.parse(JSON.stringify(NEUTRAL));
let bridgeOnline = false;
let ws;
let previousButton1 = 0;
let previousButton2 = 0;
let lastBeatCount = 0;
let pulse = 0;
let hint = "Click START AUDIO to unlock sound. Your physical button toggles playback after audio is unlocked.";

// Choices made on screen.
const settings = { rootPc: 0, scale: "major", seventh: false, eegInfluence: 0.5, bodyInfluence: 0.5, heartbeat: false };
// Pot values used when no Arduino is connected, so the instrument still plays from the screen.
const localPots = { pot1: 512, pot2: 512 };

let degreeZone = null;
let registerZone = null;
let chord = M.buildChord(0, "major", 3, false, 2);
let lastChordKey = "";
let frameTick = 0;
let viz = { alpha: 0.5, beta: 0.5 };

let hits = [];
let dragHandler = null;
let lastSimSend = 0;

// ---------------------------------------------------------------------------
// Look. One accent colour on warm black. Status is a filled or hollow dot,
// never a second colour. Plain sentence-case labels at readable sizes.
// ---------------------------------------------------------------------------

const INK = {
  bg: [19, 18, 16],
  text: [237, 232, 222],
  mid: [166, 160, 148],
  dim: [112, 107, 97],
  line: [50, 47, 42],
  track: [44, 41, 37],
  accent: [236, 170, 78],
  onAccent: [28, 20, 8]
};
const SANS = "Segoe UI";
const MONO = "Consolas";

function setup() {
  document.body.style.margin = "0";
  document.body.style.background = "rgb(19, 18, 16)";
  const c = createCanvas(max(960, windowWidth), max(780, windowHeight));
  c.style("display", "block");
  pixelDensity(min(2, window.devicePixelRatio || 1));
  connectBridge();
}

function windowResized() {
  resizeCanvas(max(960, windowWidth), max(780, windowHeight));
}

// Text helper: one call sets font, size, colour and alignment.
function put(str, x, y, o = {}) {
  fill(...(o.col || INK.mid));
  noStroke();
  textFont(o.font || SANS);
  textStyle(o.bold ? BOLD : NORMAL);
  textSize(o.size || 13);
  textAlign(o.align || LEFT, o.v || CENTER);
  text(str, x, y);
}

function rule(x, y, w) {
  stroke(...INK.line);
  strokeWeight(1);
  line(x, y + 0.5, x + w, y + 0.5);
  noStroke();
}


// ---------------------------------------------------------------------------
// Frame and layout
// ---------------------------------------------------------------------------

function draw() {
  hits = [];
  background(...INK.bg);
  updateInstrument();
  const L = calculateLayout();
  drawHeader(L);
  drawStage(L);
  drawControls(L);
  drawEegSignals(L);
  drawBodySignals(L);
  const over = hits.some((h) => inside(mouseX, mouseY, h.r));
  cursor(dragHandler ? "grabbing" : (over ? "pointer" : "default"));
}

function calculateLayout() {
  const margin = constrain(width * 0.04, 32, 64);
  const gap = 56;
  const colW = (width - margin * 2 - gap) / 2;
  const top = 104;
  const signalsTop = height - 36 - 142;
  return {
    margin, top, signalsTop,
    left: { x: margin, w: colW },
    right: { x: margin + colW + gap, w: colW },
    full: { x: margin, w: width - margin * 2 }
  };
}


// ---------------------------------------------------------------------------
// Header: name on the left, what is connected on the right
// ---------------------------------------------------------------------------

function drawHeader(L) {
  put("NeuroTone", L.margin, 38, { size: 22, col: INK.text, bold: true });

  const streams = Object.values(latest.sources || {}).filter(Boolean).length;
  const serial = latest.serial || {};
  const items = [
    { label: "Bridge", on: bridgeOnline },
    { label: serial.connected ? `Arduino ${serial.port}` : "Arduino", on: !!serial.connected },
    { label: simulating() ? "Muse (simulated)" : `Muse ${streams}/4`, on: streams > 0 },
    { label: engine.playing ? "Audio playing" : "Audio", on: engine.playing }
  ];
  let x = width - L.margin;
  for (let i = items.length - 1; i >= 0; i--) {
    textFont(SANS); textStyle(NORMAL); textSize(13);
    const w = textWidth(items[i].label);
    put(items[i].label, x, 38, { align: RIGHT, col: items[i].on ? INK.text : INK.dim });
    dot(x - w - 12, 38, items[i].on);
    x -= w + 12 + 8 + 26;
  }
  rule(L.margin, 72, L.full.w);
}

function dot(x, y, on) {
  if (on) { noStroke(); fill(...INK.accent); }
  else { noFill(); stroke(...INK.dim); strokeWeight(1.2); }
  circle(x, y, 7);
  noStroke();
}


// ---------------------------------------------------------------------------
// Left: spectrum and waveform of the sound being made, the current chord,
// and a line of guidance
// ---------------------------------------------------------------------------

function drawStage(L) {
  const { x, w } = L.left;
  const sh = L.signalsTop - 24 - L.top;
  const cx = x + w / 2;

  pulse = max(0, pulse - 0.03);
  drawSpectrum(x, L.top, w, sh * 0.46);

  // Chord.
  const ny = L.top + sh * 0.66;
  put(chord.name, cx, ny, { size: 60, col: INK.text, align: CENTER, bold: true });
  put(chord.roman, cx, ny + 46, { size: 18, col: INK.accent, align: CENTER });
  put(chord.midi.map(M.midiName).join("   "), cx, ny + 72, { size: 13, col: INK.mid, align: CENTER, font: MONO });

  // Guidance, or the port picker when the Arduino needs choosing.
  const gy = L.signalsTop - 74;
  const serial = latest.serial || {};
  if (serial.needs_choice) {
    put("Choose the Arduino port", x, gy, { size: 13, col: INK.accent });
    const ports = (serial.ports || []).slice(0, 4);
    const bw = (w - (ports.length - 1) * 8) / max(1, ports.length);
    ports.forEach((p, i) => {
      const label = `${p.device} ${clipText(p.description.replace(/\s*\(COM\d+\)/, ""), 14)}`;
      button({ x: x + i * (bw + 8), y: gy + 14, w: bw, h: 34 }, label, { onClick: () => { send({ cmd: "set_port", port: p.device }); hint = `Trying ${p.device}.`; } });
    });
  } else {
    fill(...INK.mid);
    noStroke();
    textFont(SANS); textStyle(NORMAL); textSize(13);
    textAlign(LEFT, TOP);
    text(hint, x, gy - 8, w, 60);
  }
}


// 32-band spectrum (log-spaced, 40 Hz to 10 kHz) with the waveform drawn over it.
const BANDS = 32;
const bandLevels = new Array(BANDS).fill(0);
function drawSpectrum(x, y, w, h) {
  const an = engine.analyser;
  let wave = null;
  if (an && engine.playing) {
    const bins = new Uint8Array(an.frequencyBinCount);
    an.getByteFrequencyData(bins);
    wave = new Float32Array(an.fftSize);
    an.getFloatTimeDomainData(wave);
    const hz = engine.ctx.sampleRate / an.fftSize;
    for (let b = 0; b < BANDS; b++) {
      const lo = 40 * Math.pow(250, b / BANDS);
      const hi = 40 * Math.pow(250, (b + 1) / BANDS);
      const i0 = Math.max(1, Math.floor(lo / hz));
      const i1 = Math.max(i0 + 1, Math.ceil(hi / hz));
      let peak = 0;
      for (let i = i0; i < i1 && i < bins.length; i++) peak = Math.max(peak, bins[i]);
      bandLevels[b] = peak / 255;
    }
  } else {
    for (let b = 0; b < BANDS; b++) bandLevels[b] *= 0.9;
  }

  const gap = 3;
  const bw = (w - gap * (BANDS - 1)) / BANDS;
  noStroke();
  fill(...INK.accent);
  for (let b = 0; b < BANDS; b++) {
    const bh = 2 + Math.pow(bandLevels[b], 1.4) * (h - 2);
    rect(x + b * (bw + gap), y + h - bh, bw, bh);
  }

  // Waveform, centred in the same box.
  noFill();
  stroke(...INK.text);
  strokeWeight(1.4);
  beginShape();
  const n = 256;
  for (let i = 0; i < n; i++) {
    const v = wave ? wave[Math.floor(i * (wave.length / n))] : 0;
    vertex(x + (i / (n - 1)) * w, y + h / 2 - constrain(v * 2.2, -1, 1) * (h / 2));
  }
  endShape();
  noStroke();
}

// ---------------------------------------------------------------------------
// Right: play, knobs, key, influence
// ---------------------------------------------------------------------------

function drawControls(L) {
  const { x, w } = L.right;
  let y = L.top;
  const canDragPots = !latest.serial?.connected || simulating();
  const registers = M.MAPPING.registers;

  // Transport.
  const bh = 46;
  const playW = w * 0.4;
  const calW = w * 0.3 - 5;
  const simW = w - playW - calW - 16;
  const eeg = latest.eeg || {};
  const playLabel = engine.playing ? "Pause" : (engine.ready ? "Play" : "Start audio");
  const calLabel = eeg.calibrating ? `Calibrating ${round((eeg.calibration_progress || 0) * 100)}%` : "Calibrate";
  button({ x, y, w: playW, h: bh }, playLabel, { primary: true, onClick: unlockAndToggleAudio });
  button({ x: x + playW + 8, y, w: calW, h: bh }, calLabel, { onClick: requestCalibration });
  button({ x: x + playW + calW + 16, y, w: simW, h: bh }, simulating() ? "Simulating" : "Simulate", {
    active: simulating(),
    onClick: () => { send({ cmd: "simulate", on: !simulating() }); hint = simulating() ? "Simulation off." : "Simulation on: fake knobs, EEG, head movement and pulse."; }
  });
  y += bh + 34;

  // Knobs.
  controlRow(x, y, w, "Chord", "knob 1", `${chord.roman}   ${chord.name}`);
  drawZoneBar(x, y + 34, w, M.MAPPING.degreeZones, degreeZone, potValue("pot1"), "pot1", canDragPots);
  y += 66;
  const regName = ["Low", "Low, open", "Middle", "Middle, open", "High"][registerZone] || "";
  controlRow(x, y, w, "Register", "knob 2", regName);
  drawZoneBar(x, y + 34, w, registers.length, registerZone, potValue("pot2"), "pot2", canDragPots);
  y += 66;
  if (!latest.serial?.connected && !simulating()) {
    put("No Arduino connected. Drag the bars to play from the screen.", x, y - 8, { size: 12, col: INK.dim });
  }
  y += 22;

  // Key.
  put("Key", x, y, { size: 15, col: INK.text });
  y += 22;
  const noteW = w / 12;
  M.NOTE_NAMES.forEach((name, i) => {
    segment({ x: x + i * noteW, y, w: noteW, h: 34 }, name, settings.rootPc === i, () => { settings.rootPc = i; });
  });
  y += 34 + 8;
  const third = w / 3;
  segment({ x, y, w: third, h: 34 }, "Major", settings.scale === "major", () => { settings.scale = "major"; });
  segment({ x: x + third, y, w: third, h: 34 }, "Minor", settings.scale === "minor", () => { settings.scale = "minor"; });
  segment({ x: x + third * 2, y, w: third, h: 34 }, "Add 7th", settings.seventh, () => { settings.seventh = !settings.seventh; });
  y += 34 + 34;

  // Influence.
  slider(x, y, w, "EEG influence", "alpha sets detune, theta sets echo, beta opens the filter", settings.eegInfluence, (v) => { settings.eegInfluence = v; });
  y += 64;
  slider(x, y, w, "Body influence", "nod up for louder, down for softer, tilt to pan, move for vibrato, turn for shimmer", settings.bodyInfluence, (v) => { settings.bodyInfluence = v; });
}

function controlRow(x, y, w, label, sub, value) {
  put(label, x, y + 6, { size: 15, col: INK.text });
  textFont(SANS); textSize(15);
  const lw = textWidth(label);
  put(sub, x + lw + 10, y + 7, { size: 12, col: INK.dim });
  put(value, x + w, y + 6, { size: 15, col: INK.accent, align: RIGHT });
}

// A bar split into zones. The active zone is filled and a tick shows the raw knob position.
function drawZoneBar(x, y, w, zones, active, raw, potName, draggable) {
  const gap = 4;
  const zw = (w - gap * (zones - 1)) / zones;
  noStroke();
  for (let i = 0; i < zones; i++) {
    fill(...(i === active ? INK.accent : INK.track));
    rect(x + i * (zw + gap), y, zw, 8, 1);
  }
  const mx = x + constrain(raw / M.MAPPING.potMax, 0, 1) * w;
  fill(...INK.text);
  rect(mx - 1, y - 5, 2, 18, 1);
  if (draggable) {
    addHit({ x: x - 6, y: y - 12, w: w + 12, h: 32 }, (px) => {
      const set = (mx2) => setPot(potName, round(constrain((mx2 - x) / w, 0, 1) * M.MAPPING.potMax));
      set(px);
      return set;
    });
  }
}

function setPot(name, value) {
  localPots[name] = value;
  if (simulating() && millis() - lastSimSend > 40) {
    lastSimSend = millis();
    send({ cmd: "sim_pots", pot1: localPots.pot1, pot2: localPots.pot2 });
  }
}

function slider(x, y, w, label, sub, value, onChange) {
  put(label, x, y + 6, { size: 15, col: INK.text });
  put(`${round(value * 100)}%`, x + w, y + 6, { size: 14, col: INK.accent, align: RIGHT, font: MONO });
  put(sub, x, y + 26, { size: 12, col: INK.dim });
  const ty = y + 48;
  noStroke();
  fill(...INK.track);
  rect(x, ty - 1, w, 2);
  fill(...INK.accent);
  rect(x, ty - 1, w * value, 2);
  fill(...INK.text);
  circle(x + w * value, ty, 12);
  addHit({ x: x - 8, y: ty - 14, w: w + 16, h: 28 }, (px) => {
    const set = (mx) => onChange(constrain((mx - x) / w, 0, 1));
    set(px);
    return set;
  });
}


// ---------------------------------------------------------------------------
// Bottom: what the sensors are doing
// ---------------------------------------------------------------------------

function drawEegSignals(L) {
  const { x, w } = L.left;
  const y = L.signalsTop;
  const eeg = latest.eeg || {};
  const eegOn = !!latest.sources?.eeg;
  const names = latest.stream_names || {};
  rule(x, y, w);
  put("EEG", x, y + 24, { size: 15, col: INK.text });
  const status = eeg.calibrating ? `calibrating ${round((eeg.calibration_progress || 0) * 100)}%`
    : simulating() ? "simulated"
    : eegOn ? (names.eeg || "streaming")
    : "waiting for BlueMuse";
  put(status, x + w, y + 24, { size: 12, col: INK.dim, align: RIGHT });
  [["Alpha", "alpha"], ["Beta", "beta"], ["Theta", "theta"], ["Delta", "delta"]].forEach(([label, key], i) => {
    const v = eegOn ? constrain(Number(eeg[key] ?? 0.5), 0, 1) : 0;
    meterRow(x, y + 52 + i * 22, w, label, v, pctText(v), eegOn);
  });
  // The Arduino's own gyroscope bends the pitch like a pitch wheel; the bar is centred.
  const handOn = !!latest.serial?.connected || simulating();
  const bend = handOn ? constrain(Number(latest.controller?.gyro_bend ?? 0), -1, 1) : 0;
  const bendCents = round(bend * M.HAND_BEND_CENTS);
  meterRow(x, y + 52 + 4 * 22, w, "Hand", (bend + 1) / 2, `${bendCents > 0 ? "+" : ""}${bendCents}¢`, handOn);
}

function drawBodySignals(L) {
  const { x, w } = L.right;
  const y = L.signalsTop;
  const m = latest.motion || {};
  const p = latest.pulse || {};
  const sim = simulating();
  const accOn = !!latest.sources?.acc;
  const gyroOn = !!latest.sources?.gyro;
  rule(x, y, w);
  put("Body", x, y + 24, { size: 15, col: INK.text });
  const status = sim ? "simulated" : (accOn || gyroOn || latest.sources?.ppg) ? "streaming" : "waiting for Muse";
  put(status, x + 56, y + 25, { size: 12, col: INK.dim });
  button({ x: x + w - 140, y: y + 9, w: 140, h: 30 }, "Hear heartbeat", {
    active: settings.heartbeat,
    onClick: () => {
      settings.heartbeat = !settings.heartbeat;
      hint = settings.heartbeat ? "Heartbeat on: a soft thump on every beat while the instrument is playing." : "Heartbeat off.";
    }
  });
  const acc = !!m.acc_connected;
  const gyro = !!m.gyro_connected;
  const bpm = p.valid ? Number(p.bpm) : 0;
  const rows = [
    ["Nod", acc ? m.pitch : 0.5, `${acc ? round(m.pitch_deg) : 0}°`, acc],
    ["Tilt", acc ? m.roll : 0.5, `${acc ? round(m.roll_deg) : 0}°`, acc],
    ["Movement", acc ? m.energy : 0, pctText(acc ? m.energy : 0), acc],
    ["Turning", gyro ? m.gyro : 0, pctText(gyro ? m.gyro : 0), gyro],
    ["Pulse", constrain(bpm / 180, 0, 1), p.valid ? `${round(bpm)} bpm` : "--", !!p.valid]
  ];
  rows.forEach(([label, v, text_, on], i) => meterRow(x, y + 52 + i * 22, w, label, v, text_, on));
}

// Label, hairline track with a position dot, value. Dim when its source is not live.
function meterRow(x, y, w, label, value, valueText, live) {
  const labelW = 88;
  const valueW = 64;
  put(label, x, y, { size: 13, col: live ? INK.mid : INK.dim });
  const tx = x + labelW;
  const tw = w - labelW - valueW;
  const v = constrain(Number(value) || 0, 0, 1);
  noStroke();
  fill(...INK.track);
  rect(tx, y - 1, tw, 2);
  fill(...(live ? INK.accent : INK.dim));
  rect(tx, y - 1, tw * v, 2);
  circle(tx + tw * v, y, live ? 6 : 4);
  put(valueText, x + w, y, { size: 12, col: live ? INK.text : INK.dim, align: RIGHT, font: MONO });
}

function pctText(v) { return `${round(constrain(Number(v) || 0, 0, 1) * 100)}%`; }
function clipText(s, n) { return s.length > n ? s.slice(0, n - 1) + "…" : s; }


// ---------------------------------------------------------------------------
// Buttons and mouse
// ---------------------------------------------------------------------------

function addHit(rect_, onPress) { hits.push({ r: rect_, onPress }); }

// Rectangular button. Primary is the one filled accent button on screen.
function button(r, label, opts = {}) {
  const hover = inside(mouseX, mouseY, r);
  const active = !!opts.active;
  noStroke();
  if (opts.primary) {
    fill(...(hover ? [246, 186, 98] : INK.accent));
    rect(r.x, r.y, r.w, r.h, 3);
  } else {
    if (active || hover) { fill(...INK.track); rect(r.x, r.y, r.w, r.h, 3); }
    noFill();
    stroke(...(active ? INK.accent : INK.line));
    strokeWeight(1);
    rect(r.x + 0.5, r.y + 0.5, r.w - 1, r.h - 1, 3);
  }
  put(label, r.x + r.w / 2, r.y + r.h / 2, {
    size: 14, bold: !!opts.primary, align: CENTER,
    col: opts.primary ? INK.onAccent : (active ? INK.accent : INK.text)
  });
  addHit(r, () => { if (opts.onClick) opts.onClick(); });
}

// Joined segmented cell (key letters, scale). Selected = filled accent.
function segment(r, label, selected, onClick) {
  const hover = inside(mouseX, mouseY, r);
  noStroke();
  if (selected) { fill(...INK.accent); rect(r.x, r.y, r.w, r.h); }
  else if (hover) { fill(...INK.track); rect(r.x, r.y, r.w, r.h); }
  stroke(...INK.line);
  strokeWeight(1);
  line(r.x, r.y + r.h - 0.5, r.x + r.w, r.y + r.h - 0.5);
  put(label, r.x + r.w / 2, r.y + r.h / 2, { size: 13, align: CENTER, bold: selected, col: selected ? INK.onAccent : INK.mid });
  addHit(r, onClick);
}

function inside(px, py, r) { return px >= r.x && px <= r.x + r.w && py >= r.y && py <= r.y + r.h; }


// ---------------------------------------------------------------------------
// Bridge connection
// ---------------------------------------------------------------------------

function connectBridge() {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
  const port = new URLSearchParams(location.search).get("ws") || "8765";
  ws = new WebSocket(`ws://127.0.0.1:${port}`);
  ws.onopen = () => { bridgeOnline = true; hint = "Bridge running. Start audio, then turn the knobs."; };
  ws.onmessage = (event) => {
    try {
      latest = Object.assign({}, NEUTRAL, JSON.parse(event.data));
      handleHardwareButtons();
      const beats = Number(latest.pulse?.beat_count ?? 0);
      if (beats !== lastBeatCount) {
        pulse = 1;
        lastBeatCount = beats;
        if (settings.heartbeat && latest.pulse?.valid) engine.thump();
      }
    } catch (error) {
      console.warn("Bridge message could not be parsed", error);
    }
  };
  ws.onclose = () => { bridgeOnline = false; setTimeout(connectBridge, 1500); };
  ws.onerror = () => { try { ws.close(); } catch (_) {} };
}

function send(command) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(command));
}

function handleHardwareButtons() {
  const b1 = Number(latest?.controller?.button1 ?? 0);
  const b2 = Number(latest?.controller?.button2 ?? 0);
  if (b1 === 1 && previousButton1 === 0) {
    if (engine.ready) togglePlaying();
    else hint = "Click START AUDIO once to unlock sound; your physical button will then play and pause.";
  }
  if (b2 === 1 && previousButton2 === 0) requestCalibration();
  previousButton1 = b1;
  previousButton2 = b2;
}


// ---------------------------------------------------------------------------
// Reading inputs and updating the sound
// ---------------------------------------------------------------------------

function simulating() { return !!latest.simulate; }

// Pots come from the Arduino (or the simulator); with neither, the on-screen bars set them.
function potValue(name) {
  if (simulating() || latest.serial?.connected) return Number(latest.controller?.[name] ?? 512);
  return localPots[name];
}

function sensorInputs() {
  const eeg = latest.eeg || {};
  const motion = latest.motion || {};
  const pulseInfo = latest.pulse || {};
  // The bridge holds the last good EEG values and fades them toward 0.5 when the signal is bad
  // or the stream stops, so the page uses them as sent and does not snap to neutral itself.
  return {
    alpha: Number(eeg.alpha ?? 0.5),
    theta: Number(eeg.theta ?? 0.5),
    beta: Number(eeg.beta ?? 0.5),
    headPitch: motion.acc_connected ? Number(motion.pitch ?? 0.5) : 0.5,
    headRoll: motion.acc_connected ? Number(motion.roll ?? 0.5) : 0.5,
    motion: motion.acc_connected ? Number(motion.energy ?? 0) : 0,
    gyro: motion.gyro_connected ? Number(motion.gyro ?? 0) : 0,
    bpm: pulseInfo.connected && pulseInfo.valid ? Number(pulseInfo.bpm) : 0,
    arduinoBend: (latest.serial?.connected || simulating()) ? Number(latest.controller?.gyro_bend ?? 0) : 0,
    eegInfluence: settings.eegInfluence,
    bodyInfluence: settings.bodyInfluence
  };
}

function updateInstrument() {
  // Pot 1 selects the chord degree, pot 2 the register (see MAPPING in music.js).
  degreeZone = M.quantizeWithHysteresis(potValue("pot1"), degreeZone, M.MAPPING.degreeZones);
  registerZone = M.quantizeWithHysteresis(potValue("pot2"), registerZone, M.MAPPING.registers.length);
  chord = M.buildChord(settings.rootPc, settings.scale, degreeZone, settings.seventh, registerZone);

  // Only a different chord starts a crossfade. The same chord is never retriggered.
  const key = chord.midi.join(",");
  if (engine.ready && key !== lastChordKey) {
    engine.setChord(chord.midi);
    lastChordKey = key;
  }

  const inputs = sensorInputs();
  const params = M.soundParams(inputs);
  viz.alpha = M.lerp(0.5, inputs.alpha, inputs.eegInfluence);
  viz.beta = M.lerp(0.5, inputs.beta, inputs.eegInfluence);
  frameTick++;
  if (engine.ready && frameTick % 3 === 0) engine.setParams(params);
}


function mousePressed() {
  for (let i = hits.length - 1; i >= 0; i--) {
    if (inside(mouseX, mouseY, hits[i].r)) {
      const handler = hits[i].onPress(mouseX, mouseY);
      dragHandler = typeof handler === "function" ? handler : null;
      return false;
    }
  }
}

function mouseDragged() {
  if (dragHandler) { dragHandler(mouseX, mouseY); return false; }
}

function mouseReleased() { dragHandler = null; }

function keyPressed() {
  if (key === " " && engine.ready) { togglePlaying(); return false; }
  if (key === "c" || key === "C") requestCalibration();
  if (key === "r" || key === "R") toggleRecording();
}

// R starts or stops recording every EEG sample to a file. The bridge says where the file is.
function toggleRecording() {
  const on = !!latest.recording?.active;
  send({ cmd: "record", on: !on });
  hint = on ? "Recording stopped." : "Recording EEG. Press R again to stop.";
}


// ---------------------------------------------------------------------------
// Audio control
// ---------------------------------------------------------------------------

async function unlockAndToggleAudio() {
  if (!engine.ready) {
    try {
      await engine.init();
    } catch (error) {
      hint = String(error.message || error);
      return;
    }
    lastChordKey = "";   // start the first chord now that audio exists
    updateInstrument();
    engine.setParams(M.soundParams(sensorInputs()));
  }
  togglePlaying();
}

function togglePlaying() {
  if (!engine.ready) return;
  engine.setPlaying(!engine.playing);
  hint = engine.playing
    ? "Playing. Knob 1 picks the chord, knob 2 the register. The physical button pauses."
    : "Paused. Press PLAY, the space bar or the physical button to resume.";
}

function requestCalibration() {
  const anyMuse = Object.values(latest.sources || {}).some(Boolean);
  if (!anyMuse) {
    hint = "No Muse streams yet. Start streaming in BlueMuse first.";
    return;
  }
  if (!bridgeOnline) {
    hint = "Bridge is not running yet.";
    return;
  }
  send({ cmd: "calibrate" });
  hint = "Calibrating for five seconds. Sit still and look straight ahead: this sets the EEG baseline and your level head position.";
}

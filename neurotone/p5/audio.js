/*
  NeuroTone: sustained pad engine (Web Audio).

  Each chord is a "layer": a set of notes, each made of two slightly detuned oscillators.
  When the chord changes, a new layer fades in slowly while the old one fades out, so
  there are no clicks and no retrigger when the chord stays the same.

  All layers share one signal path that the sensors shape:
    layers -> lowpass filter -> tremolo -> pan -> level -> play/pause gain -> output (+ echo)
*/

class PadEngine {
  constructor() {
    this.ctx = null;
    this.layers = [];
    this.playing = false;
    this.params = null;
    this.attack = 0.7;      // seconds, time constant of the fade-in of a new chord
    this.release = 1.2;     // seconds, time constant of the fade-out of the old chord
    this.maxLayers = 6;
  }

  get ready() { return this.ctx !== null; }

  // existingContext is only used by tests, which render into an OfflineAudioContext.
  async init(existingContext) {
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    if (!existingContext && !AudioContextClass) throw new Error("This window does not support Web Audio.");
    const ctx = existingContext || new AudioContextClass();
    this.ctx = ctx;
    this.offline = !!existingContext;

    this.bus = ctx.createGain();
    this.filter = ctx.createBiquadFilter();
    this.filter.type = "lowpass";
    this.filter.frequency.value = 1900;
    this.filter.Q.value = 1.2;

    // Slow filter movement and tremolo are driven by two low-frequency oscillators.
    this.wobbleLfo = ctx.createOscillator();
    this.wobbleLfo.frequency.value = 0.11;
    this.wobbleDepth = ctx.createGain();
    this.wobbleDepth.gain.value = 150;
    this.wobbleLfo.connect(this.wobbleDepth);
    this.wobbleDepth.connect(this.filter.frequency);

    this.trem = ctx.createGain();
    this.trem.gain.value = 0.9;
    this.tremLfo = ctx.createOscillator();
    this.tremLfo.frequency.value = 0.4;
    this.tremDepth = ctx.createGain();
    this.tremDepth.gain.value = 0.05;
    this.tremLfo.connect(this.tremDepth);
    this.tremDepth.connect(this.trem.gain);

    // Pitch vibrato: an LFO, in cents, added to every oscillator's detune.
    this.vibLfo = ctx.createOscillator();
    this.vibLfo.frequency.value = 5.5;
    this.vibDepth = ctx.createGain();
    this.vibDepth.gain.value = 0;
    this.vibLfo.connect(this.vibDepth);


    this.panner = ctx.createStereoPanner();
    this.vol = ctx.createGain();      // head nod sets this level
    this.vol.gain.value = 1;
    this.playGain = ctx.createGain();
    this.playGain.gain.value = 0.0001;

    this.comp = ctx.createDynamicsCompressor();
    this.comp.threshold.value = -18;
    this.comp.knee.value = 14;
    this.comp.ratio.value = 3.5;
    this.comp.attack.value = 0.01;
    this.comp.release.value = 0.25;

    this.delay = ctx.createDelay(1.0);
    this.delay.delayTime.value = 0.34;
    this.delayFeedback = ctx.createGain();
    this.delayFeedback.gain.value = 0.34;
    this.delayWet = ctx.createGain();
    this.delayWet.gain.value = 0.18;

    this.bus.connect(this.filter);
    this.filter.connect(this.trem);
    this.trem.connect(this.panner);
    this.panner.connect(this.vol);
    this.vol.connect(this.playGain);
    this.playGain.connect(this.comp);
    this.playGain.connect(this.delay);
    this.delay.connect(this.delayFeedback);
    this.delayFeedback.connect(this.delay);
    this.delay.connect(this.delayWet);
    this.delayWet.connect(this.comp);
    this.comp.connect(ctx.destination);
    // Read-only tap for the on-screen spectrum and waveform. Not part of the sound path.
    this.analyser = ctx.createAnalyser();
    this.analyser.fftSize = 2048;
    this.analyser.smoothingTimeConstant = 0.8;
    this.comp.connect(this.analyser);

    this.wobbleLfo.start();
    this.tremLfo.start();
    this.vibLfo.start();
    if (!this.offline && ctx.state === "suspended") await ctx.resume();
  }

  /* Fade in a new chord and fade out the previous one. midiNotes is an array of MIDI numbers. */
  setChord(midiNotes) {
    if (!this.ctx) return;
    const ctx = this.ctx;
    const now = ctx.currentTime;
    const detune = this.params ? this.params.detune : 8;
    const cents = this.params ? this.params.pitchCents : 0;
    const layer = { gain: ctx.createGain(), oscs: [], born: now, dead: false };
    layer.gain.gain.setValueAtTime(0.0001, now);
    layer.gain.gain.setTargetAtTime(1, now, this.attack);
    layer.gain.connect(this.bus);
    layer.octGain = ctx.createGain();     // level of this layer's octave-up voices (turning)
    layer.octGain.gain.value = this.params ? this.params.octave : 0;
    layer.octGain.connect(layer.gain);
    const perNote = 0.30 / Math.sqrt(midiNotes.length);
    for (const midi of midiNotes) {
      const freq = NeuroMusic.midiToFrequency(midi);
      const noteGain = ctx.createGain();
      noteGain.gain.value = perNote;
      noteGain.connect(layer.gain);
      const voices = [
        { type: "sawtooth", level: 0.35, sign: 1 },
        { type: "triangle", level: 0.65, sign: -1 }
      ];
      for (const v of voices) {
        const osc = ctx.createOscillator();
        osc.type = v.type;
        osc.frequency.value = freq;
        osc.detune.value = v.sign * detune + cents;
        const g = ctx.createGain();
        g.gain.value = v.level;
        osc.connect(g);
        g.connect(noteGain);
        osc.start(now);
        this.vibDepth.connect(osc.detune);
        layer.oscs.push({ osc, sign: v.sign });
      }
      // Octave-up sine, only audible when octGain is raised.
      const oct = ctx.createOscillator();
      oct.type = "sine";
      oct.frequency.value = freq * 2;
      oct.detune.value = cents;
      const og = ctx.createGain();
      og.gain.value = perNote * 0.7;
      oct.connect(og);
      og.connect(layer.octGain);
      oct.start(now);
      this.vibDepth.connect(oct.detune);
      layer.oscs.push({ osc: oct, sign: 0 });
    }
    // Fade out everything that was playing before.
    for (const old of this.layers) this._release(old, this.release);
    this.layers.push(layer);
    // Too many overlapping layers (a very fast sweep): fade the oldest quickly.
    const alive = this.layers.filter((l) => !l.dead);
    for (let i = 0; i < alive.length - this.maxLayers; i++) this._release(alive[i], 0.15);
  }

  _release(layer, timeConstant) {
    if (layer.dead || layer.releasing) return;
    const now = this.ctx.currentTime;
    layer.releasing = true;
    layer.gain.gain.setTargetAtTime(0.0001, now, timeConstant);
    const stopAfter = timeConstant * 7 + 0.2;
    setTimeout(() => {
      layer.dead = true;
      for (const { osc } of layer.oscs) {
        try { this.vibDepth.disconnect(osc.detune); } catch (_) {}
        try { osc.stop(); osc.disconnect(); } catch (_) {}
      }
      try { layer.gain.disconnect(); } catch (_) {}
      this.layers = this.layers.filter((l) => l !== layer);
    }, stopAfter * 1000);
  }

  /* Smoothly move the shared controls. p comes from NeuroMusic.soundParams. */
  setParams(p) {
    this.params = p;
    if (!this.ctx) return;
    const now = this.ctx.currentTime;
    const t = 0.25;
    this.filter.frequency.setTargetAtTime(p.cutoff, now, t);
    this.filter.Q.setTargetAtTime(p.q, now, t);
    this.wobbleDepth.gain.setTargetAtTime(p.wobble, now, t);
    this.tremLfo.frequency.setTargetAtTime(p.tremRate, now, t);
    this.tremDepth.gain.setTargetAtTime(p.tremDepth / 2, now, t);
    this.trem.gain.setTargetAtTime(1 - p.tremDepth / 2, now, t);
    this.panner.pan.setTargetAtTime(p.pan, now, t);
    this.vol.gain.setTargetAtTime(p.level, now, 0.15);
    this.vibLfo.frequency.setTargetAtTime(p.vibRate, now, t);
    this.vibDepth.gain.setTargetAtTime(p.vibCents, now, 0.1);
    this.delayWet.gain.setTargetAtTime(p.wet, now, t);
    for (const layer of this.layers) {
      layer.octGain.gain.setTargetAtTime(p.octave, now, t);
      for (const { osc, sign } of layer.oscs) osc.detune.setTargetAtTime(sign * p.detune + p.pitchCents, now, t);
    }
  }

  /* One soft low thump, for hearing your own heartbeat. Goes through play/pause, so pausing silences it. */
  thump(strength = 1) {
    if (!this.ctx || !this.playing) return;
    const ctx = this.ctx;
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    osc.type = "sine";
    osc.frequency.setValueAtTime(95, now);
    osc.frequency.exponentialRampToValueAtTime(48, now + 0.12);
    const g = ctx.createGain();
    g.gain.setValueAtTime(0.0001, now);
    g.gain.linearRampToValueAtTime(0.5 * strength, now + 0.012);
    g.gain.exponentialRampToValueAtTime(0.0001, now + 0.24);
    osc.connect(g);
    g.connect(this.playGain);
    osc.start(now);
    osc.stop(now + 0.26);
    osc.onended = () => { try { osc.disconnect(); g.disconnect(); } catch (_) {} };
  }

  /* Fade the whole instrument in or out. */
  setPlaying(on) {
    this.playing = on;
    if (!this.ctx) return;
    if (!this.offline && this.ctx.state === "suspended") this.ctx.resume();
    const now = this.ctx.currentTime;
    this.playGain.gain.setTargetAtTime(on ? 0.9 : 0.0001, now, on ? 0.6 : 0.35);
  }

  dispose() {
    for (const layer of this.layers) {
      for (const { osc } of layer.oscs) { try { osc.stop(); } catch (_) {} }
    }
    this.layers = [];
    if (this.ctx) { try { this.ctx.close(); } catch (_) {} }
    this.ctx = null;
  }
}

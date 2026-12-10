"""NeuroTone synth engine (Python). Listens for the OSC from muse_to_td.py on UDP 7001.

  A lead melody walks gradually up and down a minor scale and turns around at the top and
  bottom of its range, over a soft drone, through a ping-pong echo and a stereo reverb.
  Underneath, a plain house beat: a warm kick on 1 2 3 4 and a soft 'unz' on every offbeat.

  Body and brain -> sound (the original NeuroTone mechanics)
    Head nod          loudness: looking down = soft (x0.25), level = medium, head back = loud (x2)
    Head tilt         pans the synth left / right
    Head movement     vibrato depth          Head turning     octave shimmer
    Arduino pot 1     key (A B C D E F G)    Arduino pot 2    register (5 zones)
    Arduino twist     pitch bend, up to 3 semitones           Arduino button   mute / unmute synth
    EEG alpha         range of the walk (calm = wide), drone level
    EEG beta          walking speed and brightness
    EEG theta         echo amount and note length
    EEG delta         reverb size
    Pulse             a soft thump on every heartbeat

  Keys (in this window)
    b   beat on / off      + / -   tempo      p   next beat pattern      m   mute / unmute synth

Run:  py neurotone_synth.py                     (live, plays through the default output)
      py neurotone_synth.py --render demo.wav   (offline test, no sound card needed)
"""
from __future__ import annotations

import argparse
import math
import threading
import time

import numpy as np
from scipy.signal import lfilter

SR = 44100
PAN_DEPTH = 0.2        # how far head tilt can pan the sound (0 = never, 1 = hard left/right). Kept small so both speakers always play.
BLOCK = 512                      # every delay line below is at least this long
SCALE = [0, 3, 5, 7, 10]   # minor pentatonic
SCALES = [("minor pentatonic", [0, 3, 5, 7, 10]), ("major pentatonic", [0, 2, 4, 7, 9]), ("suspended pentatonic", [0, 2, 5, 7, 10]),
          ("man gong (pentatonic)", [0, 3, 5, 8, 10]), ("ritusen (pentatonic)", [0, 2, 5, 7, 9])]   # everything the synth plays comes from five-note scales
LAYERS = {   # what each drum key adds to the beat when you tap it (16 steps a bar; tap again to take it out)
    "kick": [6, 10, 14], "snare": [4, 12], "clap": [4, 12, 15], "chat": list(range(16)), "open": [3, 7, 11, 15],
    "rim": [3, 6, 9, 14], "tomL": [10, 11], "tomH": [12, 14, 15], "cow": [1, 3, 6, 9, 11, 14], "crash": [0]}
LAYER_GAIN = {"kick": 0.8, "snare": 0.9, "clap": 2.2, "chat": 0.6, "open": 1.0, "rim": 0.8, "tomL": 0.9, "tomH": 0.9, "cow": 0.8, "crash": 0.7}
PADS = ["kick", "snare", "clap", "chat", "open", "rim", "tomL", "tomH", "cow", "crash"]       # keyboard drum pads, in key order
ROOTS = [9, 11, 0, 2, 4, 5, 7]   # pot 1: A B C D E F G


def midi_hz(m: float) -> float:
    return 440.0 * 2.0 ** ((m - 69.0) / 12.0)


def zone(x: float, n: int, cur: int | None, hyst: float = 0.15) -> int:
    z = max(0.0, min(n - 1e-6, x * n))
    if cur is not None and cur - hyst < z < cur + 1 + hyst:
        return cur
    return int(z)


class Params:
    """Latest values from the bridge, with defaults for anything missing."""

    DEFAULT = {
        "neuro/eeg/alpha": 0.5, "neuro/eeg/beta": 0.5, "neuro/eeg/theta": 0.5, "neuro/eeg/delta": 0.5,
        "neuro/eeg/connected": 0.0, "neuro/motion/pitch": 0.5, "neuro/motion/roll": 0.5,
        "neuro/pulse/bpm": 0.0, "neuro/pulse/beat_count": -1.0, "neuro/controller/pot1": 512.0,
        "neuro/controller/pot2": 512.0, "neuro/controller/button1": 0.0, "neuro/controller/gyro_bend": 0.0,
    }

    def __init__(self) -> None:
        self.v = dict(self.DEFAULT)
        self.stamp = 0.0
        self.over: dict[str, float] = {}       # keyboard overrides from the page (win over the sensors)
        self.events: list[tuple[str, float]] = []

    def get(self, k: str) -> float:
        x = float(self.over[k]) if k in self.over else float(self.v.get(k, self.DEFAULT.get(k, 0.0)))
        return x if math.isfinite(x) else float(self.DEFAULT.get(k, 0.0))       # a NaN or inf from any sensor is ignored, never played

    def listen(self, port: int) -> None:
        from pythonosc.dispatcher import Dispatcher
        from pythonosc.osc_server import ThreadingOSCUDPServer

        def h(addr, *args):
            if addr.startswith("/ctl/"):
                rest = addr[5:]
                if rest.startswith("set/") and args:
                    self.over["neuro/" + rest[4:]] = float(args[0])
                elif rest.startswith("clear"):
                    key = rest[5:].strip("/")
                    if key:
                        self.over.pop("neuro/" + key, None)
                    else:
                        self.over.clear()
                elif rest.startswith("cmd/") and args:
                    self.events.append((rest[4:], float(args[0])))
            elif args and addr.startswith("/neuro/"):
                self.v[addr[1:]] = float(args[0])
                self.stamp = time.time()
            elif args and addr.startswith("/midi/note/"):                 # keyboard from midi_to_osc.py: velocity 0-1, 0 = key up
                try:
                    n, vel = int(addr.rsplit("/", 1)[1]), float(args[0])
                except ValueError:
                    return
                if vel > 0:
                    self.events.append(("midi", n + 0.99 * min(1.0, vel)))      # note + velocity as a fraction, as the 'midi' command expects

        d = Dispatcher()
        d.set_default_handler(h)
        srv = ThreadingOSCUDPServer(("127.0.0.1", port), d)
        threading.Thread(target=srv.serve_forever, daemon=True).start()


class Comb:
    def __init__(self, n: int) -> None:
        self.n, self.buf, self.w, self.zi = n, np.zeros(n), 0, np.zeros(1)

    def run(self, x, fb, damp):
        idx = (self.w + np.arange(len(x))) % self.n
        out = self.buf[idx].copy()
        filt, self.zi = lfilter([1 - damp], [1, -damp], out, zi=self.zi)
        self.buf[idx] = x + filt * fb
        self.w = (self.w + len(x)) % self.n
        return out


class Allpass:
    def __init__(self, n: int) -> None:
        self.n, self.buf, self.w = n, np.zeros(n), 0

    def run(self, x):
        idx = (self.w + np.arange(len(x))) % self.n
        b = self.buf[idx].copy()
        self.buf[idx] = x + 0.5 * b
        self.w = (self.w + len(x)) % self.n
        return b - x


class Reverb:
    """Freeverb-style stereo reverb (8 combs, 4 allpasses per side)."""
    COMBS = [1116, 1188, 1277, 1356, 1422, 1557]
    ALLP = [613, 557, 541, 521]

    def __init__(self) -> None:
        self.L = ([Comb(n) for n in self.COMBS], [Allpass(n) for n in self.ALLP])
        self.R = ([Comb(n + 23) for n in self.COMBS], [Allpass(n + 23) for n in self.ALLP])

    def run(self, x, size, damp):
        fb = 0.84 + 0.14 * size           # 0.84 .. 0.98: how long the tail rings
        outs = []
        for combs, aps in (self.L, self.R):
            y = sum(c.run(x, fb, damp) for c in combs) * 0.16
            for a in aps:
                y = a.run(y)
            outs.append(y)
        return outs[0], outs[1]


class PingPong:
    def __init__(self) -> None:
        self.n = SR * 3
        self.L, self.R, self.w = np.zeros(self.n), np.zeros(self.n), 0
        self.d = int(0.4 * SR)

    def run(self, x, delay_s, fb):
        target = int(max(BLOCK + 1, min(self.n - 1, delay_s * SR)))
        self.d += int(np.clip(target - self.d, -2, 2))     # slide, so tempo changes do not click
        widx = (self.w + np.arange(len(x))) % self.n
        ridx = (widx - self.d) % self.n
        dl, dr = self.L[ridx].copy(), self.R[ridx].copy()
        self.L[widx] = x + fb * dr
        self.R[widx] = dl
        self.w = (self.w + len(x)) % self.n
        return dl, dr


def _env(n, tau):
    return np.exp(-np.arange(n) / SR / tau)


def make_drums():
    """A plain house kit: a warm round kick on every beat, a soft 'unz' (open hat) on every offbeat."""
    from scipy.signal import butter
    rng = np.random.default_rng(3)
    t = np.arange(int(0.45 * SR)) / SR
    f0, f1, tau = 48.0, 150.0, 0.035
    phase = 2 * np.pi * (f0 * t + (f1 - f0) * tau * (1 - np.exp(-t / tau)))
    kick = np.sin(phase) * np.minimum(t / 0.003, 1.0) * np.exp(-t / 0.2) + 0.25 * rng.normal(size=len(t)) * np.exp(-t / 0.005)
    b, a = butter(2, 4500 / (SR / 2), btype="low")
    kick = lfilter(b, a, np.tanh(2.6 * kick)) * 1.0                  # warm, not harsh
    n = int(0.22 * SR); tt = np.arange(n) / SR
    metal = sum(np.sign(np.sin(2 * np.pi * f * tt)) for f in (4100, 5370, 6890, 8240, 9650)) / 5
    bh, ah = butter(2, 6500 / (SR / 2), btype="high")
    unz = lfilter(bh, ah, 0.5 * metal + 0.6 * rng.normal(size=n)) * np.minimum(tt / 0.004, 1.0) * np.exp(-tt / 0.055) * 0.32
    m = int(0.3 * SR)
    bc, ac = butter(2, [1200 / (SR / 2), 4200 / (SR / 2)], btype="band")
    cn = lfilter(bc, ac, rng.normal(size=m))
    clap = np.zeros(m)
    for off, g in ((0, 1.0), (0.012, 0.8), (0.024, 1.0)):
        o = int(off * SR); clap[o:] += g * cn[: m - o] * np.exp(-np.arange(m - o) / SR / (0.008 if off < 0.024 else 0.09))
    def env(n, tau, atk=0.002):
        q = np.arange(n) / SR
        return np.minimum(q / atk, 1.0) * np.exp(-q / tau)
    n_ = int(0.3 * SR); q_ = np.arange(n_) / SR
    bs, as_ = butter(2, [1500 / (SR / 2), 7500 / (SR / 2)], btype="band")
    snare = (lfilter(bs, as_, rng.normal(size=n_)) * env(n_, 0.075) * 0.8 + np.sin(2 * np.pi * 185 * q_) * env(n_, 0.045) * 0.55) * 0.7
    n_ = int(0.08 * SR); q_ = np.arange(n_) / SR
    rim = (np.sin(2 * np.pi * 1750 * q_) * 0.6 + lfilter(*butter(2, 2500 / (SR / 2), btype="high"), rng.normal(size=n_)) * 0.5) * env(n_, 0.012, 0.0005) * 0.6
    def tom(f_hi, f_lo, tau):
        n = int(0.5 * SR); q = np.arange(n) / SR
        ph = 2 * np.pi * (f_lo * q + (f_hi - f_lo) * 0.04 * (1 - np.exp(-q / 0.04)))
        return np.sin(ph) * env(n, tau, 0.002) * 0.85
    n_ = int(0.4 * SR); q_ = np.arange(n_) / SR
    cow = np.tanh(2.0 * (np.sign(np.sin(2 * np.pi * 562 * q_)) + np.sign(np.sin(2 * np.pi * 845 * q_)))) * env(n_, 0.11, 0.001) * 0.18
    cow = lfilter(*butter(2, [500 / (SR / 2), 3000 / (SR / 2)], btype="band"), cow) * 3.0
    n_ = int(1.6 * SR); q_ = np.arange(n_) / SR
    crash = lfilter(*butter(2, 3500 / (SR / 2), btype="high"), rng.normal(size=n_) + sum(np.sign(np.sin(2 * np.pi * f * q_)) for f in (3300, 4700, 6100, 8300)) * 0.25) * env(n_, 0.5, 0.003) * 0.32
    n_ = int(0.07 * SR); q_ = np.arange(n_) / SR
    chat = lfilter(*butter(2, 7500 / (SR / 2), btype="high"), rng.normal(size=n_)) * env(n_, 0.022, 0.0008) * 0.42
    kit = {"kick": kick, "clap": np.tanh(clap) * 0.3, "hat": np.zeros(1), "open": unz, "snare": snare, "rim": rim, "tomL": tom(150, 85, 0.2), "tomH": tom(240, 150, 0.14),
            "cow": cow, "crash": crash, "chat": chat}
    for k_, v_ in kit.items():
        pk = float(np.abs(v_).max())
        if pk > 0.95:
            kit[k_] = v_ * (0.95 / pk)                  # no pad is ever louder than the kick
    return kit


PATTERNS_STUT = [[0, 3, 6], [0, 2, 4, 6], [0, 3, 5, 6, 7], [0, 3, 6, 7]]   # syncopated retrigger steps within half a bar (8 sixteenths), landing back on the beat


PATTERNS = {
    # 16 steps per bar: kicks on 1 2 3 4 ("dum dum dum dum"), "unz" on every offbeat.
    "house": {"kick": [0, 4, 8, 12], "clap": [], "hat": [], "open": [2, 6, 10, 14]},
    "house + clap": {"kick": [0, 4, 8, 12], "clap": [4, 12], "hat": [], "open": [2, 6, 10, 14]},
}
PATTERN_NAMES = list(PATTERNS)


CLIP_PEAK = 0.97          # every video's sound is mastered to peak at this level
CLIP_RMS = 0.24           # ...and to this loudness while it is speaking


class Note:
    def __init__(self, hz, start, amp, pan, tau, vib_cents=0.0, vib_rate=5.0, shimmer=0.0):
        self.hz, self.age, self.amp, self.pan, self.tau = hz, -start, amp, pan, tau
        self.vib, self.rate, self.shim = 2 ** (vib_cents / 1200.0) - 1, vib_rate, shimmer

    def render(self, B):
        t = (self.age + np.arange(B)).astype(np.float64)
        live = t >= 0
        ts = np.where(live, t, 0) / SR
        w = 2 * np.pi * self.rate
        ph = 2 * np.pi * self.hz * (ts + self.vib * (1 - np.cos(w * ts)) / w)   # vibrato, as phase
        env = np.minimum(ts / 0.05, 1.0) * np.exp(-ts / self.tau) * live
        index = 0.7 * np.exp(-ts / 0.9)                   # a little glass at the start, then smooth
        y = (np.sin(ph + index * np.sin(2 * ph)) * 0.6 + np.sin(ph * 1.004 + index * np.sin(2 * ph)) * 0.5
             + 0.25 * np.sin(ph * 0.5) * np.exp(-ts / (self.tau * 1.5)) * live)   # two slightly detuned voices = slow chorus
        y = y + self.shim * 0.5 * np.sin(2 * ph) * np.exp(-ts / (self.tau * 0.7))   # octave-up shimmer
        self.age += B
        return y * env * self.amp


class Grain:
    """A short pitched slice of the current video's sound, played like a sample on a keyboard."""
    def __init__(self, src, start, ratio, length, amp, delay=0):
        self.src, self.pos, self.ratio, self.amp = src, float(start), ratio, amp
        self.n = int(length * SR); self.age = -delay

    def render(self, B):
        out = np.zeros(B)
        k = np.arange(B) + self.age
        live = (k >= 0) & (k < self.n)
        if live.any():
            kk = k[live]
            idx = self.pos + kk * self.ratio
            ok = (idx >= 0) & (idx < len(self.src) - 2)
            i0 = idx[ok].astype(np.int64); fr = idx[ok] - i0
            v = self.src[i0] * (1 - fr) + self.src[i0 + 1] * fr
            win = np.minimum(kk[ok] / (0.04 * SR), 1.0) * np.minimum((self.n - kk[ok]) / (0.35 * SR), 1.0)
            o = np.zeros(len(kk)); o[ok] = v * win
            out[live] = o * self.amp
        self.age += B
        return out


class Cinema:
    """Picks which video plays from the user's state, plays every video to its end, tells TouchDesigner
    (OSC /video/*), and hands the video's sound to the synth as sample material."""
    GAP = 0.0                                   # no gap: hard cut straight into the next video

    def __init__(self, folder, td_port=(7000, 7002), av_delay=0.15):
        import json
        from pathlib import Path
        self.dir = Path(folder)
        self.items = json.loads((self.dir / "manifest.json").read_text(encoding="utf8"))
        self.audio = []
        for m in self.items:
            f = self.dir / "audio" / (m["name"] + ".wav")
            a = np.zeros(1, np.float32)
            if f.exists():
                import wave
                with wave.open(str(f)) as w:
                    a = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
                r = float(np.sqrt((a ** 2).mean())) if len(a) else 0.0
                if r > 0.002:
                    # loudness by the part that is actually speaking / sounding, not the quiet padding: bring it to a common level, then limit softly
                    hop = SR // 20; nfr = len(a) // hop
                    fr = np.sqrt((a[:nfr * hop].reshape(nfr, hop) ** 2).mean(axis=1)) if nfr else np.array([r])
                    act = fr[fr > 0.25 * fr.max()]
                    ar = float(np.sqrt((act ** 2).mean())) if len(act) else r
                    a = a * min(40.0, CLIP_RMS / max(ar, 1e-5))
                    a = np.tanh(1.3 * a) * CLIP_PEAK              # soft limiter: peaks land at the same level, loudness stays up
                else:
                    a = np.zeros(1, np.float32)
            self.audio.append(a)
        self.idx, self.serial, self.start, self.end = None, 0, 0, 0
        self.last_ping = 0
        self.next, self.next_want = None, 0.0
        self.recent: list[int] = []
        self.av_delay = av_delay
        self.clients = []
        if td_port:
            from pythonosc.udp_client import UDPClient
            ports = td_port if isinstance(td_port, (tuple, list)) else (td_port,)
            self.clients = [UDPClient("127.0.0.1", q) for q in ports]

    def _send(self, addr, *vals):
        if not self.clients:
            return
        from pythonosc.osc_message_builder import OscMessageBuilder
        m = OscMessageBuilder(address=addr)
        for v in vals:
            m.add_arg(float(v))
        msg = m.build()
        for c in self.clients:
            try:
                c.send(msg)
            except OSError:                              # nobody listening on that port: never let it reach the audio thread
                pass

    def _choose(self, P):
        beta, alpha, move = P.get("neuro/eeg/beta"), P.get("neuro/eeg/alpha"), P.get("neuro/motion/energy")
        raw = 0.5 * beta + 0.3 * min(1.0, move * 2) + 0.2 * (1 - alpha)       # calm .. alert
        want = min(1.0, max(0.0, 0.5 + 2.0 * (raw - 0.5)))
        ok = [k for k in range(len(self.items)) if not self.items[k].get('skip')]       # clips you removed are never picked
        cand = [k for k in ok if k not in self.recent[-4:] and not ((self.items[k].get('whole') and not self.items[k].get('no_speech')) and k in self.recent[-14:])] or ok
        w = np.array([(math.exp(-((self.items[k]["energy"] - want) / 0.18) ** 2) + 1e-4) * (0.12 if (self.items[k].get('whole') and not self.items[k].get('no_speech')) else 1.0) for k in cand])   # the un-chopped clips come up rarely
        seen = getattr(self, 'seen', set())
        w = w * np.array([1.0 if k in seen else (3.0 if (self.items[k].get('whole') and not self.items[k].get('no_speech')) else 8.0) for k in cand])      # every clip gets its turn: unseen ones are heavily favoured
        pick = int(np.random.choice(cand, p=w / w.sum()))
        seen.add(pick)
        if len(seen) >= len(ok) - 2:
            seen.clear()
        self.seen = seen
        return pick, want

    def update(self, clock, P):
        """Called every block. Returns (audio array, playhead in samples). Videos run back to back, no gap."""
        if self.idx is None:
            k, want = self._choose(P)
            self._begin(k, clock + int(0.2 * SR), want)
        elif clock >= self.end:
            if self.next is None:
                k, want = self._choose(P)
            else:
                k, want = self.next, self.next_want
            self._begin(k, self.end, want)               # starts exactly where the last one ended
        if self.next is None and clock >= self.end - int(1.5 * SR):
            self.next, self.next_want = self._choose(P)  # decide early so the page can preload it
            self.recent.append(self.next)
            del self.recent[:-60]
            self._send("/video/next", self.next)
        if clock < self.start or clock >= self.end:
            return None, 0
        if clock - self.last_ping >= SR:                      # tell late joiners (a page opened mid-video) where we are
            self.last_ping = clock
            m = self.items[self.idx]
            self._send_start(self.idx, m, 0.0, elapsed=(clock - self.start) / SR - self.av_delay)
            if self.next is not None:
                self._send("/video/next", self.next)
        return self.audio[self.idx], clock - self.start

    def _begin(self, k, start, want):
        self.idx, self.start = k, start
        self.end = self.start + int(self.items[k]["duration"] * SR)
        if k not in self.recent[-1:]:
            self.recent.append(k)
        del self.recent[:-60]                           # keep the history short so a days-long run never grows
        self.next = None
        self.serial += 1
        m = self.items[k]
        threading.Timer(self.av_delay, self._send_start, args=(k, m, want)).start()

    def _send_start(self, k, m, want, elapsed=0.0):
        self._send("/video/index", k); self._send("/video/duration", m["duration"]); self._send("/video/elapsed", max(0.0, elapsed))
        self._send("/video/energy", m["energy"]); self._send("/video/lat", self.av_delay)
        if want:
            self._send("/video/want", want)
        self._send("/video/serial", self.serial)


class Synth:
    def __init__(self, params: Params, log=None, cinema=None) -> None:
        self.P, self.log, self.cinema = params, log, cinema
        self.grains: list[Grain] = []
        self.sample_mix = 0.9
        self.bed_mix = 1.7                  # video sound level (the foreground of the track)
        self.bed_zi = np.zeros(1)
        self.rev, self.echo = Reverb(), PingPong()
        self.drums = make_drums()
        self.notes: list[Note] = []
        self.hits: list[list] = []            # [name, start_sample_clock, gain]
        self.clock = 0                        # samples since start
        self.step = 0                         # 16th-note counter
        self.next_step = int(0.3 * SR)
        self.bpm = 120.0
        self.beat_on = True
        self.pattern = 0
        self.layers = set()
        self.root_shift, self.oct, self.scale_i, self.kb_bend, self.kb_bend_t, self.hold_throw, self.hold_flood = 0, 0, 0, 0.0, 0.0, False, False
        self.drop_until, self.stut_force, self.padn = 0, False, 0
        self.stut_on, self.stut_end, self.stut_steps, self.stut_hits, self.stut_mute, self.stutn = False, -1, [], [], (0, 0), 0
        self.party, self.party_manual = 0.0, None     # 0 = 'is it cold in the water', 1 = party house
        self.last_kick = -10 ** 9
        self.deg, self.dir = 0, 1
        self.sm = {}
        self.pad_ph = np.zeros(4)
        self.pad_hz = np.array([110.0, 165.0, 220.0, 262.0])
        self.lp_zi = np.zeros(1)
        self.pot1_zone = self.pot2_zone = None
        self.play, self.prev_btn = True, 0
        self.beat_prev = None
        self.thump_age = 10 ** 9
        self.master = 0.7
        self.status = {}

    def recover(self):
        """After a bad audio block: clear every filter and delay line and every sounding voice, keep the clock and the video."""
        self.rev, self.echo = Reverb(), PingPong()
        self.lp_zi = np.zeros(1)
        self.notes, self.grains, self.hits, self.stut_hits = [], [], [], []
        self.sm = {}

    def s(self, key, x, a=0.05):
        self.sm[key] = self.sm.get(key, x) * (1 - a) + x * a
        return self.sm[key]

    def render(self, frames: int):
        L = np.zeros(frames); R = np.zeros(frames)
        for off in range(0, frames, BLOCK):
            B = min(BLOCK, frames - off)
            l, r = self._block(B)
            L[off:off + B], R[off:off + B] = l, r
        return L, R

    # ---- the keyboard instrument
    def _pad_fx(self, kind):
        self.padn += 1
        if self.cinema is not None:
            self.cinema._send("/video/padt", kind); self.cinema._send("/video/padn", self.padn)

    def _scale(self):
        return SCALES[self.scale_i][1]

    def _key_note(self, deg, vsrc_now=None):
        sc = self._scale(); L = len(sc)
        base = 48 + ROOTS[self.pot1_zone] + self.root_shift + 12 * self.oct
        midi = min(96, base + 12 * (deg // L) + sc[deg % L] + self.kb_bend)
        self.notes.append(Note(midi_hz(midi), 0, 0.46, 0.5, 1.5, vib_cents=14, vib_rate=5.5, shimmer=0.3))
        self._pad_fx(2)

    def _key_sample(self, i):
        v = self.cinema
        if v is None or v.idx is None or not hasattr(self, "last_vsrc") or self.last_vsrc is None or len(self.last_vsrc) < SR:
            return
        sc = self._scale(); L = len(sc)
        base = 48 + ROOTS[self.pot1_zone] + self.root_shift + 12 * self.oct
        midi = base + 12 * (i // L) + sc[i % L]
        st = int(min(max(0, self.last_vpos), len(self.last_vsrc) - SR))
        self.grains.append(Grain(self.last_vsrc, st, 2 ** ((midi - 60) / 12.0), 0.7, 1.0))
        self._pad_fx(2)

    def _block(self, B):
        P = self.P
        while P.events:
            cmd, val = P.events.pop(0)
            if cmd == "beat":
                self.beat_on = not self.beat_on                   # \ key in the page: the drums (the unz) off / on, melody and video keep going
            elif cmd == "party":
                self.party_manual = float(np.clip((self.party if self.party_manual is None else self.party_manual) + val, 0, 1))
            elif cmd == "party_auto":
                self.party_manual = None
            elif cmd == "tempo":
                self.bpm = float(np.clip(self.bpm + val, 60, 160))
            elif cmd == "pattern":
                self.pattern = (self.pattern + 1) % len(PATTERN_NAMES)
            elif cmd == "mute":
                self.play = not self.play
            elif cmd == "note":
                self._key_note(int(val), vsrc_now=None)
            elif cmd == "midi":                                    # a real MIDI keyboard: val = note + velocity/128 (as a fraction)
                n = int(val); vel = max(0.25, (val - n) / 0.99) if val > n else 0.8
                if n >= 48:                                        # the keys from C3 up play the actual pitch
                    bpm_ = P.get("neuro/pulse/bpm")
                    vr = 4.0 + 3.0 * min(1.0, max(0.0, (bpm_ - 50) / 70)) if bpm_ > 0 else 5.5           # pulse sets vibrato speed
                    bend_ = float(np.clip(P.get("neuro/controller/gyro_bend"), -1, 1)) * 3.0 + self.kb_bend   # hand twist bends the keys too
                    self.notes.append(Note(midi_hz(min(100, n + bend_)), 0, 0.46 * (0.6 + 0.8 * vel), 0.5, 1.5 + 1.5 * P.get("neuro/eeg/theta"),
                                           vib_cents=10 + 35 * P.get("neuro/motion/energy"), vib_rate=vr,
                                           shimmer=0.3 + 0.6 * P.get("neuro/motion/gyro"))); self._pad_fx(2)
                elif 36 <= n < 46:                                 # the low ten keys are the drum layers, like A..;
                    P.events.append(("drum", n - 36))
            elif cmd == "drum":
                i = int(val) % len(PADS); name = PADS[i]
                if name in self.layers:
                    self.layers.discard(name)                      # tap again: take it out of the beat
                else:
                    self.layers.add(name)                          # tap: it joins the beat, looping every bar
                    self.hits.append([name, self.clock, {"crash": 0.8, "clap": 2.5, "open": 1.6, "cow": 1.1}.get(name, 1.0)]); self._pad_fx(1 if name in ("kick", "tomL", "crash") else 2)
            elif cmd == "layers_clear":
                self.layers.clear()
            elif cmd == "samp":
                self._key_sample(int(val))
            elif cmd == "oct":
                self.oct = int(np.clip(self.oct + val, -2, 2))
            elif cmd == "root":
                self.root_shift = int(np.clip(self.root_shift + val, -12, 12))
            elif cmd == "scale":
                self.scale_i = int((self.scale_i + val) % len(SCALES))
            elif cmd == "bendkey":
                self.kb_bend_t = float(val) * 2.0                       # held: bend new notes up or down two semitones
            elif cmd == "throw":
                self.hold_throw = bool(val)
            elif cmd == "flood":
                self.hold_flood = bool(val)
            elif cmd == "drop":
                self.hits.append(["crash", self.clock, 1.0]); self.hits.append(["kick", self.clock, 1.0]); self.hits.append(["snare", self.clock + int(0.25 * SR), 0.8])
                self.drop_until = self.clock + int(4 * 60.0 / self.bpm * 2 * SR); self._pad_fx(1)
            elif cmd == "stutter":
                self.stut_force = True
            elif cmd == "mood":
                cur = self.party if self.party_manual is None else self.party_manual
                self.party_manual = next((v for v in (0.0, 0.5, 1.0) if v > cur + 0.06), 0.0)
            elif cmd == "avsync" and self.cinema is not None:
                self.cinema.av_delay = float(np.clip(self.cinema.av_delay + val, 0.0, 1.5))   # picture later (+) or earlier (-)
        vsrc, vpos = self.cinema.update(self.clock, P) if self.cinema else (None, 0)
        self.last_vsrc, self.last_vpos = vsrc, vpos
        self.kb_bend += (self.kb_bend_t - self.kb_bend) * 0.25
        alpha = self.s("a", P.get("neuro/eeg/alpha"), .02)
        beta = self.s("b", P.get("neuro/eeg/beta"), .02)
        theta = self.s("t", P.get("neuro/eeg/theta"), .02)
        delta = self.s("d", P.get("neuro/eeg/delta"), .02)
        move = self.s("mv", P.get("neuro/motion/energy"), .05)
        turn = self.s("tn", P.get("neuro/motion/gyro"), .05)
        board = self.s("bd", P.get("neuro/controller/gyro"), .05)      # how much the Arduino board is being moved around (0-1)
        turn = max(turn, board)                                        # moving the board adds the same shimmer a moving head does
        # --- head nod: looking down is soft, level is medium, head back is loud (original NeuroTone rule)
        x = (P.get("neuro/motion/pitch") - 0.5) * 2
        ramp = min(1.0, max(0.0, (abs(x) - 0.08) / 0.92)); ramp = ramp * ramp * (3 - 2 * ramp)
        level = 1 + 1.0 * ramp if x >= 0 else 1 - 0.75 * ramp
        level = self.s("lvl", min(2.2, level), .08)
        # --- head tilt pans (original: +/-0.8)
        pan = self.s("pan", (P.get("neuro/motion/roll") - 0.5) * 2 * PAN_DEPTH, .08)
        ang = (pan + 1) * math.pi / 4
        gl, gr = math.cos(ang) * math.sqrt(2), math.sin(ang) * math.sqrt(2)     # equal power, 1.0 at centre

        btn = P.get("neuro/controller/button1") > 0.5
        if btn and not self.prev_btn:                       # the board button toggles the hi-hats
            if "chat" in self.layers:                       # press again: the hats stop
                self.layers.discard("chat"); self.layers.discard("open")
            else:                                           # press: a crash, then 16th-note hats with open hats on the offbeats run until you press again
                self.layers.update(("chat", "open"))
                self.hits.append(["crash", self.clock, 1.0]); self.hits.append(["open", self.clock, 1.6]); self._pad_fx(1)
        self.prev_btn = btn
        old1, old2 = self.pot1_zone, self.pot2_zone
        p1 = self.s("p1", P.get("neuro/controller/pot1") / 1023.0, .15)    # smoothed 0-1 knob positions
        p2 = self.s("p2", P.get("neuro/controller/pot2") / 1023.0, .15)
        self.pot1_zone = zone(P.get("neuro/controller/pot1") / 1023.0, 7, self.pot1_zone)
        self.pot2_zone = zone(P.get("neuro/controller/pot2") / 1023.0, 5, self.pot2_zone)
        if old1 is not None and self.pot1_zone != old1:     # every click of a knob is heard: a bright bell on the new note
            self.notes.append(Note(midi_hz(72 + ROOTS[self.pot1_zone] + self.root_shift), 0, 0.5, 0.5, 1.2, shimmer=0.5)); self._pad_fx(2)
            if self.cinema is not None: self.cinema._send("/video/note", 72 + ROOTS[self.pot1_zone])
        if old2 is not None and self.pot2_zone != old2:
            self.notes.append(Note(midi_hz(36 + ROOTS[self.pot1_zone] + 7 * self.pot2_zone + 12), 0, 0.5, 0.5, 1.2, shimmer=0.3)); self._pad_fx(2)
        bend = float(np.clip(P.get("neuro/controller/gyro_bend"), -1, 1)) * 3.0   # -1..1 -> +/-3 semitones
        bend += self.kb_bend

        pc = ROOTS[self.pot1_zone]
        base = 36 + pc + 7 * self.pot2_zone                # lowest note of the walk (C2 .. about E4)
        width = int(5 + 9 * alpha)                         # scale degrees: about one to two octaves
        beat = 60.0 / self.bpm
        step_dt = beat / 4
        arousal = 0.5 * beta + 0.3 * min(1.0, move * 2) + 0.2 * (1 - alpha) + 0.35 * board     # shaking the board pushes toward the party
        ptarget = self.party_manual if self.party_manual is not None else float(np.clip(0.5 + 2.2 * (arousal - 0.5), 0, 1))
        if self.clock < self.drop_until:
            ptarget = 1.0                                   # a DROP holds the party for two bars
        self.party += (ptarget - self.party) * 0.012       # about 3 s to glide from water to party and back
        pa = self.party
        interval = 4 if pa > 0.55 else (16 if alpha > 0.75 else (4 if beta > 0.68 else 8))     # 16ths between melody notes: slow, spacious in the water, a note a beat at the party
        def midi_of(d):
            sc_ = self._scale()
            return base + self.root_shift + 12 * (d // len(sc_)) + sc_[d % len(sc_)] + bend
        vib_rate = 4.0 + 3.0 * min(1.0, max(0.0, (P.get("neuro/pulse/bpm") - 50) / 70)) if P.get("neuro/pulse/bpm") > 0 else 5.5

        # ---- the 16-step clock: melody and drums both hang off it
        pat = PATTERNS[PATTERN_NAMES[self.pattern]]
        while self.next_step < self.clock + B:
            st = self.step % 16
            off = self.next_step - self.clock
            if self.beat_on and self.cinema is not None:
                self.cinema._send("/video/lat", self.cinema.av_delay); self.cinema._send("/video/party", self.party); self.cinema._send("/video/beat", self.step)      # the page pulses on every step
            # ---- the skip: now and then the clip stutters, replaying its first few milliseconds on a syncopated rhythm, and lands back on the downbeat
            if self.cinema is not None and vsrc is not None:
                at = self.clock + off
                if self.stut_on and st % 8 == 0 and self.step >= self.stut_end:      # the phrase is over: back to the real playhead, on the one
                    self.stut_on = False; self.stutn += 1
                    self.cinema._send("/video/stuts", -1.0); self.cinema._send("/video/elapsed", max(0.0, (at - self.cinema.start) / SR - self.cinema.av_delay)); self.cinema._send("/video/stutn", self.stutn)
                if (not self.stut_on and st % 8 == 0 and (np.random.rand() < 0.12 or self.stut_force) and self.cinema.idx is not None
                        and (len(vsrc) - (vpos + off)) / SR > 1.6 and vpos + off > SR * 0.3):
                    self.stut_on = True; self.stut_force = False; self.stut_end = self.step + 8
                    self.stut_steps = sorted(PATTERNS_STUT[np.random.randint(len(PATTERNS_STUT))])
                    self.stut_mute = (at, at + int(8 * step_dt * SR))
                if self.stut_on and (st % 8 in self.stut_steps):
                    nxt = [x for x in self.stut_steps if x > st % 8]
                    gap = (nxt[0] if nxt else 8) - st % 8
                    n = int(min(gap, 2) * step_dt * SR)
                    self.stut_hits.append([at, max(int(0.09 * SR), n), vsrc])
                    self.stutn += 1
                    self.cinema._send("/video/stuts", 0.0); self.cinema._send("/video/stutn", self.stutn)
            if self.beat_on:
                for name in ("kick", "clap", "hat", "open"):
                    if st in pat[name]:
                        g = {"kick": 1.0, "clap": 0.8, "hat": 0.55 if st % 2 else 0.4, "open": 0.55}[name]
                        self.hits.append([name, self.next_step, g])
                        if name == "kick":
                            self.last_kick = self.next_step
            for name in sorted(self.layers):                      # the drum keys you've added to the beat
                pat_ = LAYERS[name]
                if st in pat_ and (name != "crash" or (self.step // 16) % 4 == 0):
                    g_ = LAYER_GAIN[name] * (0.6 if (name == "chat" and st % 2) else 1.0)
                    self.hits.append([name, self.next_step, g_])
                    if name in ("kick", "snare", "tomL", "crash"):
                        self._pad_fx(1)
            if self.step % interval == 0 and self.play:
                self.deg += self.dir
                if self.deg >= width:
                    self.deg, self.dir = width, -1
                elif self.deg <= 0:
                    self.deg, self.dir = 0, 1
                sc_ = self._scale()
                midi = base + self.root_shift + 12 * (self.deg // len(sc_)) + sc_[self.deg % len(sc_)] + bend
                midi = min(midi, 88)
                vel = 0.65 + 0.25 * np.random.rand()
                self.notes.append(Note(midi_hz(midi), off, 0.34 * vel, 0.5, (1.6 + 2.4 * theta) * (1 - 0.8 * pa),
                                       vib_cents=35 * move + 30 * board, vib_rate=vib_rate, shimmer=0.15 + 0.8 * turn))
                if self.cinema is not None:
                    self.cinema._send("/video/note", midi)         # the dashboard piano lights the synth's own notes
                if vsrc is not None and len(vsrc) > SR:
                    head = vpos + off
                    for _try in range(6):                       # find a slice that actually has sound in it
                        st = head + np.random.randint(-SR, SR // 2)
                        st = int(min(max(0, st), len(vsrc) - SR))
                        if np.abs(vsrc[st:st + SR // 2]).mean() > 0.01:
                            self.grains.append(Grain(vsrc, st, 2 ** ((midi - 60) / 12.0) * (2.0 if np.random.rand() < 0.25 else 1.0), 0.9 + 0.8 * theta,
                                                     self.sample_mix * 0.5 * vel, delay=off))
                            break
                if self.log is not None:
                    self.log.append((self.next_step / SR, round(midi, 2), self.deg, self.dir))
            if self.beat_on and pa > 0.2 and st % 4 == 2:                       # party: chord stab + bass on every offbeat, over the same beat
                root = [0, 5, 3, 4][(self.step // 16) % 4]
                for dd, g_ in ((0, 1.0), (2, 0.8), (4, 0.8)):
                    self.notes.append(Note(midi_hz(midi_of(root + dd + 7)), off, 0.26 * pa * g_, 0.5, 0.16, shimmer=0.35))
                self.notes.append(Note(midi_hz(midi_of(root) - 12), off, 0.42 * pa, 0.5, 0.2))
            self.step += 1
            self.next_step += int(step_dt * SR)

        # ---- heartbeat thump
        bc = P.get("neuro/pulse/beat_count")
        if bc >= 0 and self.beat_prev is not None and bc != self.beat_prev:
            self.thump_age = 0
        self.beat_prev = bc if bc >= 0 else None

        # ---- melody
        lead = np.zeros(B)
        for n in self.notes:
            lead += n.render(B)
        self.notes = [n for n in self.notes if n.age / SR < min(9.0, n.tau * 5)]
        for g in self.grains:
            lead += g.render(B)
        self.grains = [g for g in self.grains if g.age < g.n]
        bed = np.zeros(B)
        if vsrc is not None and 0 <= vpos < len(vsrc) - B:        # the video's own sound: foreground, mostly dry
            bed = vsrc[vpos:vpos + B].copy()
        if self.stut_mute[1] > self.clock:                       # during a stutter the real playhead is muted and the replayed slices speak
            idx = self.clock + np.arange(B)
            bed[(idx >= self.stut_mute[0]) & (idx < self.stut_mute[1])] = 0.0
        keep_h = []
        for h in self.stut_hits:
            k = self.clock + np.arange(B) - h[0]
            sel = (k >= 0) & (k < h[1])
            if sel.any():
                kk = k[sel]
                bed[sel] += h[2][kk] * np.minimum(kk / (0.002 * SR), 1.0) * np.minimum((h[1] - kk) / (0.012 * SR), 1.0)
            if self.clock + B < h[0] + h[1]:
                keep_h.append(h)
        self.stut_hits = keep_h
        fc = (300 + 2400 * beta ** 1.5) * (1 + 3.0 * pa) * (1 + 0.3 * math.sin(2 * math.pi * 0.09 * self.clock / SR))   # slow wash, like the water moving
        fc *= 0.2 * 25 ** p1                                     # knob 1: dark and muffled (left) to bright and open (right)
        fc = min(fc, 16000.0)
        a_ = math.exp(-2 * math.pi * fc / SR)
        lead, self.lp_zi = lfilter([1 - a_], [1, -a_], lead, zi=self.lp_zi)

        # ---- drone
        target = np.array([midi_hz(base - 12), midi_hz(base - 5), midi_hz(base), midi_hz(base + 3)])
        self.pad_hz += (target - self.pad_hz) * 0.004
        t = np.arange(B) / SR
        pad = np.zeros(B)
        for i, g in enumerate((0.5, 0.35, 0.3, 0.12)):
            self.pad_ph[i] += 2 * np.pi * self.pad_hz[i] * B / SR
            pad += g * np.sin(self.pad_ph[i] - 2 * np.pi * self.pad_hz[i] * (B / SR - t))
        pad *= 0.12 + 0.18 * alpha

        thump = np.zeros(B)
        if self.thump_age < SR * 0.4:
            tt = (self.thump_age + np.arange(B)) / SR
            thump = 0.18 * np.sin(2 * np.pi * (48 + 30 * np.exp(-tt / 0.03)) * tt) * np.exp(-tt / 0.09)
            self.thump_age += B

        # ---- drums
        drum = np.zeros(B)
        keep = []
        for h in self.hits:
            smp = self.drums[h[0]]
            i0 = self.clock - h[1]
            lo, hi = max(0, -i0), min(B, len(smp) - i0)
            if hi > lo:
                drum[lo:hi] += smp[i0 + lo:i0 + hi] * h[2]
            if self.clock + B - h[1] < len(smp):
                keep.append(h)
        self.hits = keep
        # synth ducks on every kick (pumping)
        tk = (self.clock + np.arange(B) - self.last_kick) / SR
        duck = np.where(tk >= 0, 1 - (0.35 + 0.4 * pa) * np.exp(-np.maximum(tk, 0) / (0.2 - 0.07 * pa)), 1.0) if self.beat_on else 1.0

        # ---- effects on the synth bus
        synth_bus = (lead + pad) * (1.0 if self.play else 0.0)
        wet_echo = max((0.15 + 0.30 * theta) * (1 - 0.6 * pa), 0.95 if self.hold_throw else 0.0)
        wet_rev = max((0.26 + 0.30 * (0.5 * alpha + 0.5 * delta)) * (1 - 0.55 * pa), 1.2 if self.hold_flood else 0.0)
        wet_echo += 0.9 * p2 ** 1.5; wet_rev += 1.0 * p2 ** 1.5      # knob 2: dry (left) to drenched in echo and reverb (right)
        # the video's own sound goes through the same echo and reverb as the synth, so one set of knobs shapes both
        el, er = self.echo.run(lead * (1.0 if self.play else 0.0) + 0.3 * pad + 0.9 * bed * self.bed_mix, beat * 0.75, (0.80 if self.hold_throw else 0.38 + 0.2 * theta))
        rl, rr = self.rev.run((synth_bus * 0.8 + 0.5 * (el + er) + drum * 0.3 + bed * 0.45) * 0.5, 1.0 if self.hold_flood else 0.45 + 0.55 * delta, 0.55)
        ss = 0.7 if vsrc is not None else 1.0           # the synth sits behind the video's sound
        gain = 0.34 * level * ss                                 # medium = 0.34, soft = 0.085, loud = 0.68
        vgain = 0.5 * min(1.7, level ** 0.8) * self.bed_mix       # the video follows the head too: forward = quiet, back = loud, tilt = pan
        mixL = (synth_bus + wet_echo * el) * duck * gl * gain + wet_rev * rl * gl * gain + thump + bed * vgain * gl
        mixR = (synth_bus + wet_echo * er) * duck * gr * gain + wet_rev * rr * gr * gain + thump + bed * vgain * gr
        drum_gain = 0.95 if self.beat_on else 0.0
        outL = mixL + drum * drum_gain
        outR = mixR + drum * drum_gain
        self.clock += B
        self.status = {"video": (self.cinema.idx if self.cinema else None), "level": round(level, 2), "pan": round(pan, 2), "bpm": self.bpm, "beat": self.beat_on,
                       "pattern": PATTERN_NAMES[self.pattern], "play": self.play, "party": round(self.party, 2)}
        return np.tanh(outL * self.master * 1.4), np.tanh(outR * self.master * 1.4)


def keys(syn: "Synth") -> None:
    try:
        import msvcrt
    except ImportError:
        return
    while True:
        try:
            ch = msvcrt.getwch()
        except Exception:                      # no console attached (run in the background): the page's keys still work
            return
        if ch == "b":
            syn.beat_on = not syn.beat_on
        elif ch in "+=":
            syn.bpm = min(160.0, syn.bpm + 2)
        elif ch in "-_":
            syn.bpm = max(80.0, syn.bpm - 2)
        elif ch == "p":
            syn.pattern = (syn.pattern + 1) % len(PATTERN_NAMES)
        elif ch == "m":
            syn.play = not syn.play
        print("\r%-100s" % ("beat %s  %s  %d bpm  synth %s" % ("ON" if syn.beat_on else "off", PATTERN_NAMES[syn.pattern], syn.bpm, "on" if syn.play else "muted")), end="", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=7001)
    ap.add_argument("--volume", type=float, default=0.7)
    ap.add_argument("--no-cinema", action="store_true", help="no videos, no samples")
    ap.add_argument("--render", metavar="FILE", help="write an offline test WAV instead of playing")
    ap.add_argument("--seconds", type=float, default=30)
    a = ap.parse_args()
    P = Params()
    if a.render:
        import wave
        log: list = []
        syn = Synth(P, log); syn.master = a.volume
        P.v.update({"neuro/eeg/connected": 1.0, "neuro/pulse/bpm": 72.0})
        n = int(a.seconds * SR) // BLOCK * BLOCK
        out = np.zeros((n, 2), np.float32)
        for i in range(0, n, BLOCK):
            t = i / SR
            P.v["neuro/eeg/alpha"] = 0.5 + 0.4 * math.sin(t * 0.21)
            P.v["neuro/eeg/beta"] = 0.5 + 0.4 * math.sin(t * 0.17 + 1)
            P.v["neuro/eeg/theta"] = 0.5 + 0.3 * math.sin(t * 0.13 + 2)
            P.v["neuro/eeg/delta"] = 0.5 + 0.3 * math.sin(t * 0.11 + 3)
            l, r = syn.render(BLOCK)
            out[i:i + BLOCK, 0], out[i:i + BLOCK, 1] = l, r
        with wave.open(a.render, "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((np.clip(out, -1, 1) * 32767).astype("<i2").tobytes())
        print("peak %.3f  rms %.3f" % (np.abs(out).max(), np.sqrt((out ** 2).mean())))
        print("notes:", " ".join("%d" % round(m) for _, m, _, _ in log[:60]))
        return
    import sounddevice as sd
    P.listen(a.port)
    cin = None
    if not a.no_cinema:
        from pathlib import Path
        d = Path(__file__).resolve().parent / "hypercinema_ready"
        if (d / "manifest.json").exists():
            cin = Cinema(d)
            print("Cinema: %d videos loaded" % len(cin.items))
    syn = Synth(P, cinema=cin); syn.master = a.volume
    threading.Thread(target=keys, args=(syn,), daemon=True).start()

    errors = {"n": 0, "last": "", "t": time.monotonic()}

    def cb(outdata, frames, tinfo, status):
        errors["t"] = time.monotonic()
        try:
            l, r = syn.render(frames)
            if not (np.isfinite(l).all() and np.isfinite(r).all()):          # a NaN would poison every filter forever
                raise FloatingPointError("non-finite audio")
            outdata[:, 0], outdata[:, 1] = l, r
        except Exception as exc:                                              # one bad block must never stop the sound
            outdata.fill(0)
            errors["n"] += 1; errors["last"] = repr(exc)
            try:
                syn.recover()
            except Exception:
                pass

    def open_stream():
        try:
            sd._terminate(); sd._initialize()                                  # re-read the device list: headphones may have changed
        except Exception:
            pass
        return sd.OutputStream(samplerate=SR, channels=2, blocksize=BLOCK, latency="high", callback=cb, dtype="float32")

    print("NeuroTone synth playing. OSC on UDP %d. Keys: b beat, + - tempo, p pattern, m mute. Ctrl+C stops." % a.port, flush=True)
    seen_err = 0
    try:
        while True:                                                            # forever: if the audio device goes away, wait for it and come back
            try:
                stream = open_stream()
                stream.start()
                if cin is not None:
                    cin.av_delay = float(stream.latency) + 0.04                # the picture waits for the sound to actually reach your ears
                print("audio output on '%s': latency %.0f ms" % (sd.query_devices(sd.default.device[1])["name"], stream.latency * 1000), flush=True)
                errors["t"] = time.monotonic()
                while stream.active and time.monotonic() - errors["t"] < 5.0:      # no callback for 5 s = the device died quietly
                    time.sleep(1)
                    if errors["n"] != seen_err:
                        print("audio block error (recovered): %s [%d total]" % (errors["last"], errors["n"]), flush=True); seen_err = errors["n"]
                print("audio stream stopped; reopening", flush=True)
                try:
                    stream.abort(); stream.close()
                except Exception:
                    pass
            except KeyboardInterrupt:
                raise
            except Exception as exc:
                print("audio output unavailable (%s); retrying in 2 s" % exc, flush=True)
                time.sleep(2.0)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

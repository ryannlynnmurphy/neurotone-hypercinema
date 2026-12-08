"""Builds NeuroTone inside TouchDesigner: OSC input from muse_to_td.py, a brain-driven
particle system, and the NeuroTone synth.

Run it once in TouchDesigner: open the Textport (Alt+T) and paste

    exec(open(r'<path to this repo>\\touchdesigner\\build_neurotone.py').read())

Re-running replaces /project1/neurotone. Then start the bridge (py muse_to_td.py, or
Launch NeuroTone TD.cmd), open /project1/neurotone, and view `out` (or press F1 on a
Window COMP pointing at it). Set the Master parameter on the container above 0 to hear the synth.
"""

PARTICLES = 3000
OSC_PORT = 7000

# ----------------------------------------------------------------------------
# Script CHOP code (kept as text so it lives inside the .toe)
# ----------------------------------------------------------------------------

PARTICLE_CODE = r'''
import numpy as np

N = %(N)d
S = {}

def _g(osc, name, default=0.0):
    c = osc.chan(name) if osc is not None else None
    return float(c[0]) if c is not None else default

def _init():
    rng = np.random.default_rng(7)
    S['rng'] = rng
    S['p'] = rng.normal(size=(N, 3)) * 0.8
    S['v'] = rng.normal(size=(N, 3)) * 0.05
    S['life'] = rng.uniform(0, 1, N)
    S['ch'] = np.arange(N) %% 4
    S['sm'] = {}
    S['t'] = absTime.seconds
    S['beats'] = None
    S['kick'] = 0.0

def _sm(key, x, a=0.08):
    S['sm'][key] = S['sm'].get(key, x) * (1 - a) + x * a
    return S['sm'][key]

def onCook(scriptOp):
    if 'p' not in S:
        _init()
    osc = op('oscin')
    now = absTime.seconds
    dt = min(max(now - S['t'], 1/240), 1/20)
    S['t'] = now
    rng = S['rng']
    p, v, life = S['p'], S['v'], S['life']

    live_eeg = _g(osc, 'neuro/eeg/connected') > 0.5 or _g(osc, 'muse/connected/eeg') > 0.5
    demo = not live_eeg
    # Features, 0..1 (0.5 = neutral). Demo drift when no headset so the piece still breathes.
    if demo:
        alpha = 0.5 + 0.4 * np.sin(now * 0.21)
        beta = 0.5 + 0.4 * np.sin(now * 0.37 + 1)
        theta = 0.5 + 0.4 * np.sin(now * 0.17 + 2)
        delta = 0.5 + 0.4 * np.sin(now * 0.11 + 3)
        pitch = 0.5 + 0.2 * np.sin(now * 0.23)
        roll = 0.5 + 0.3 * np.sin(now * 0.19)
    else:
        alpha, beta = _g(osc, 'neuro/eeg/alpha', .5), _g(osc, 'neuro/eeg/beta', .5)
        theta, delta = _g(osc, 'neuro/eeg/theta', .5), _g(osc, 'neuro/eeg/delta', .5)
        pitch, roll = _g(osc, 'neuro/motion/pitch', .5), _g(osc, 'neuro/motion/roll', .5)
    alpha, beta = _sm('a', alpha), _sm('b', beta)
    theta, delta = _sm('t', theta), _sm('d', delta)
    pitch, roll = _sm('p', pitch, .12), _sm('r', roll, .12)
    energy = _sm('e', _g(osc, 'neuro/motion/energy'), .15)
    twist = _sm('g', _g(osc, 'neuro/controller/gyro_bend') / 300.0, .15)
    gyro_mag = _sm('gm', min(1.0, (abs(_g(osc, 'muse/gyro/x')) + abs(_g(osc, 'muse/gyro/y')) + abs(_g(osc, 'muse/gyro/z'))) / 300.0), .2)
    raw = np.array([_g(osc, 'muse/eeg/TP9'), _g(osc, 'muse/eeg/AF7'), _g(osc, 'muse/eeg/AF8'), _g(osc, 'muse/eeg/TP10')])
    raw = np.clip(raw / 150.0, -1, 1)
    raw = np.array([_sm('raw%%d' %% i, raw[i], .3) for i in range(4)])

    # Attractor follows head tilt: look left/right, nod up/down.
    c = np.array([(roll - 0.5) * 5.0, (0.5 - pitch) * 3.5, 0.0])
    d = p - c
    r = np.linalg.norm(d, axis=1, keepdims=True) + 1e-4
    rhat = d / r
    swirl_axis = np.array([0.0, 0.0, 1.0])
    tang = np.cross(swirl_axis, rhat)
    swirl = 0.6 + 2.4 * alpha + 1.5 * twist          # alpha = calm orbit
    f = tang * swirl
    f -= rhat * (0.35 + 0.6 * (1 - theta)) * np.clip(r - 1.6, -1, 3)   # theta loosens the pull
    # beta = turbulence
    k = 1.7
    turb = np.stack([np.sin(p[:, 1] * k + now), np.sin(p[:, 2] * k + now * 1.3), np.sin(p[:, 0] * k + now * 0.7)], axis=1)
    f += turb * (0.2 + 3.0 * beta)
    # raw EEG channels breathe their quarter of the particles in and out
    f += rhat * raw[S['ch']][:, None] * 2.5
    # delta = slow depth drift
    f[:, 2] += (delta - 0.5) * 2.0 - p[:, 2] * 0.5

    # Pulse: radial shockwave on each beat (beat_count from NeuroTone, else bpm clock).
    bc = _g(osc, 'neuro/pulse/beat_count', -1)
    beat = False
    if bc >= 0:
        if S['beats'] is not None and bc != S['beats']:
            beat = True
        S['beats'] = bc
    else:
        bpm = _g(osc, 'neuro/pulse/bpm') if not demo else 66.0
        if bpm > 30 and int(now * bpm / 60.0) != int((now - dt) * bpm / 60.0):
            beat = True
    S['kick'] = S['kick'] * np.exp(-dt * 5.0) + (1.0 if beat else 0.0)
    f += rhat * S['kick'] * 6.0
    f += rhat * energy * rng.normal(size=(N, 1)) * 4.0     # movement scatters

    v += f * dt
    v *= np.exp(-dt * (1.2 + 0.8 * (1 - beta)))
    p += v * dt
    life -= dt * (0.08 + 0.12 * beta)
    dead = (life < 0) | (r[:, 0] > 7.0)
    n = int(dead.sum())
    if n:
        ang = rng.uniform(0, 2 * np.pi, n)
        rad = rng.uniform(0.1, 0.9, n)
        p[dead] = c + np.stack([np.cos(ang) * rad, np.sin(ang) * rad, rng.normal(size=n) * 0.2], axis=1)
        v[dead] = 0
        life[dead] = rng.uniform(0.6, 1.0, n)

    speed = np.clip(np.linalg.norm(v, axis=1) / 3.0, 0, 1)
    hue = 0.62 - 0.40 * alpha + 0.10 * theta + 0.15 * speed + 0.12 * (S['ch'] / 4.0) * (0.3 + beta)
    ph = np.array([0.0, 0.33, 0.67])
    col = 0.5 + 0.5 * np.cos(2 * np.pi * (hue[:, None] + ph[None, :]))
    fade = np.clip(life * 3, 0, 1)[:, None] * (0.35 + 0.65 * (speed[:, None] + S['kick'] * 0.3))
    col = col * np.clip(fade, 0, 1.6)
    size = (0.012 + 0.03 * delta + 0.025 * S['kick']) * np.clip(life * 3, 0, 1) * (1 + speed)

    scriptOp.clear()
    scriptOp.numSamples = N
    cols = {'tx': p[:, 0], 'ty': p[:, 1], 'tz': p[:, 2], 's': size,
            'r': col[:, 0], 'g': col[:, 1], 'b': col[:, 2]}
    for name, arr in cols.items():
        ch = scriptOp.appendChan(name)
        try:
            ch.copyNumpyArray(arr.astype(np.float32))
        except Exception:
            ch.vals = arr.tolist()
    # one-sample status channels for the synth / UI
    return
''' % {'N': PARTICLES}

CHORD_CODE = r'''
import math

S = {'play': 1.0, 'prev_btn': 0, 'deg': 0, 'oct': 2, 'amp': 0.0}
MINOR_PENT = [0, 3, 5, 7, 10, 12, 15]       # seven chord-degree zones from pot 1

def _g(osc, name, default=0.0):
    c = osc.chan(name) if osc is not None else None
    return float(c[0]) if c is not None else default

def _zone(x, n, cur, hyst=0.15):
    z = x * n
    if cur is not None and abs(z - (cur + 0.5)) < 0.5 + hyst:
        return cur
    return max(0, min(n - 1, int(z)))

def onCook(scriptOp):
    osc = op('oscin')
    master = parent().par.Master.eval()
    pot1 = _g(osc, 'neuro/controller/pot1', 512) / 1023.0
    pot2 = _g(osc, 'neuro/controller/pot2', 512) / 1023.0
    btn = _g(osc, 'neuro/controller/button1', 0) > 0.5
    if btn and not S['prev_btn']:
        S['play'] = 1.0 - S['play']
    S['prev_btn'] = btn
    S['deg'] = _zone(pot1, 7, S['deg'])
    S['oct'] = _zone(pot2, 5, S['oct'])
    bend = _g(osc, 'neuro/controller/gyro_bend', 0) / 100.0          # cents -> semitones
    alpha = _g(osc, 'neuro/eeg/alpha', .5)
    beta = _g(osc, 'neuro/eeg/beta', .5)
    theta = _g(osc, 'neuro/eeg/theta', .5)
    pitch = _g(osc, 'neuro/motion/pitch', .5)
    roll = _g(osc, 'neuro/motion/roll', .5)
    root = 45 + 12 * (S['oct'] - 1) + MINOR_PENT[S['deg']]            # A2 upward
    notes = [root, root + 7, root + 12, root + 16 - (S['deg'] % 2)]   # open fifth-ish chord
    detune = 0.06 * alpha                                             # semitones, EEG alpha widens it
    scriptOp.clear()
    scriptOp.numSamples = 1
    for i, n in enumerate(notes):
        hz = 440.0 * 2 ** ((n + bend - 69) / 12.0)
        scriptOp.appendChan('f%da' % (i + 1)).vals = [hz * 2 ** (-detune / 12.0)]
        scriptOp.appendChan('f%db' % (i + 1)).vals = [hz * 2 ** (detune / 12.0)]
    target = master * S['play'] * (0.25 + 0.5 * (1 - pitch))          # head nod = loudness
    S['amp'] += (target - S['amp']) * 0.05
    scriptOp.appendChan('amp').vals = [S['amp']]
    scriptOp.appendChan('cutoff').vals = [300.0 + 5200.0 * beta ** 2]  # beta opens the filter
    scriptOp.appendChan('pan').vals = [max(0.0, min(1.0, roll))]
    scriptOp.appendChan('echo').vals = [theta]
    return
'''

# ----------------------------------------------------------------------------
# Build
# ----------------------------------------------------------------------------

def setx(o, name, expr):
    p = getattr(o.par, name, None)
    if p is None:
        print('  [skip] %s has no parameter %r' % (o.path, name))
        return
    p.expr = expr


def setp(o, name, value):
    """Set a parameter if this TouchDesigner version has it; report otherwise."""
    p = getattr(o.par, name, None)
    if p is None:
        print('  [skip] %s has no parameter %r' % (o.path, name))
        return False
    try:
        p.val = value
    except Exception as exc:
        print('  [fail] %s.%s = %r (%s)' % (o.path, name, value, exc))
        return False
    return True


root = op('/project1')
old = root.op('neurotone')
if old is not None:
    old.destroy()
nt = root.create(containerCOMP, 'neurotone')
nt.nodeX, nt.nodeY = 0, 0
page = nt.appendCustomPage('NeuroTone')
page.appendFloat('Master', label='Master volume')[0].val = 0.0
nt.par.Master.min, nt.par.Master.max = 0, 1
nt.par.Master.normMin, nt.par.Master.normMax = 0, 1
page.appendFloat('Trails', label='Trail length')[0].val = 0.9
nt.par.Trails.normMin, nt.par.Trails.normMax = 0.5, 0.99
page.appendFloat('Glow', label='Glow amount')[0].val = 0.8
nt.par.Glow.normMin, nt.par.Glow.normMax = 0, 2

# --- input -------------------------------------------------------------------
osc = nt.create(oscinCHOP, 'oscin')
setp(osc, 'port', OSC_PORT)
osc.nodeX, osc.nodeY = -600, 300

clock = nt.create(timeCHOP, 'clock')
clock.nodeX, clock.nodeY = -600, 100

# --- particles ---------------------------------------------------------------
pdat = nt.create(textDAT, 'particles_code')
pdat.text = PARTICLE_CODE
pdat.nodeX, pdat.nodeY = -400, 100
parts = nt.create(scriptCHOP, 'particles')
setp(parts, 'callbacks', pdat)
parts.inputConnectors[0].connect(osc)
parts.inputConnectors[0].connect(clock)
parts.nodeX, parts.nodeY = -400, 300

geo = nt.create(geometryCOMP, 'geo')
for c in list(geo.children):
    c.destroy()
sph = geo.create(sphereSOP, 'sphere')
setp(sph, 'rows', 5)
setp(sph, 'cols', 8)
setp(sph, 'radx', 1)
setp(sph, 'rady', 1)
setp(sph, 'radz', 1)
sph.display = True
sph.render = True
mat = nt.create(constantMAT, 'glowmat')
setp(mat, 'colorr', 1)
setp(mat, 'colorg', 1)
setp(mat, 'colorb', 1)
setp(mat, 'blending', True)
geo.par.material = mat
setp(geo, 'instancing', True)
setp(geo, 'instanceop', parts.path)
setp(geo, 'instancetx', 'tx')
setp(geo, 'instancety', 'ty')
setp(geo, 'instancetz', 'tz')
setp(geo, 'instancesx', 's')
setp(geo, 'instancesy', 's')
setp(geo, 'instancesz', 's')
for alts, v in ((('instancecr', 'instancecolorr'), 'r'), (('instancecg', 'instancecolorg'), 'g'),
                (('instancecb', 'instancecolorb'), 'b')):
    for n in alts:
        if hasattr(geo.par, n):
            setp(geo, n, v)
            break
    else:
        print('  [skip] geo color param for %s; instance color params found: %s'
              % (v, [q.name for q in geo.pars() if q.name.startswith('instance') and 'c' in q.name[8:10]]))
geo.nodeX, geo.nodeY = -200, 300

cam = nt.create(cameraCOMP, 'cam')
setp(cam, 'tz', 7)
cam.nodeX, cam.nodeY = -200, 100
render = nt.create(renderTOP, 'render')
setp(render, 'outputresolution', 'custom')
setp(render, 'resolutionw', 1920)
setp(render, 'resolutionh', 1080)
setp(render, 'geometry', geo.name)
setp(render, 'camera', cam.name)
setp(render, 'lights', '')
setp(render, 'bgcolora', 1)
setp(render, 'bgcolorr', 0)
setp(render, 'bgcolorg', 0)
setp(render, 'bgcolorb', 0)
render.nodeX, render.nodeY = 0, 300

# --- trails + glow -------------------------------------------------------------
fb = nt.create(feedbackTOP, 'fb')
tf = nt.create(transformTOP, 'fbdrift')
setp(tf, 'sx', 1.002)
setp(tf, 'sy', 1.002)
setp(tf, 'rotate', 0.0)
decay = nt.create(levelTOP, 'decay')
setx(decay, 'opacity', 'parent().par.Trails')
comp = nt.create(compositeTOP, 'comp')
setp(comp, 'operand', 'add')
blur = nt.create(blurTOP, 'blur')
setp(blur, 'size', 18)
glow = nt.create(levelTOP, 'glow')
setx(glow, 'opacity', 'parent().par.Glow')
final = nt.create(compositeTOP, 'final')
setp(final, 'operand', 'add')
out = nt.create(nullTOP, 'out')

tf.inputConnectors[0].connect(fb)
decay.inputConnectors[0].connect(tf)
comp.inputConnectors[0].connect(render)
comp.inputConnectors[1].connect(decay)
setp(fb, 'top', comp.name)
blur.inputConnectors[0].connect(comp)
glow.inputConnectors[0].connect(blur)
final.inputConnectors[0].connect(comp)
final.inputConnectors[1].connect(glow)
out.inputConnectors[0].connect(final)
for i, o in enumerate((fb, tf, decay, comp, blur, glow, final, out)):
    o.nodeX, o.nodeY = 200 + i * 150, 300

# --- raw EEG scope (the four electrodes, live) ---------------------------------
sel = nt.create(selectCHOP, 'raw_eeg')
sel.par.chops = osc.path
setp(sel, 'channames', 'muse/eeg/TP9 muse/eeg/AF7 muse/eeg/AF8 muse/eeg/TP10')
trail = nt.create(trailCHOP, 'raw_trail')
setp(trail, 'wlength', 4)
trail.inputConnectors[0].connect(sel)
scope = nt.create(choptoTOP, 'raw_scope')
setp(scope, 'chop', trail.path)
sel.nodeX, sel.nodeY = -600, -200
trail.nodeX, trail.nodeY = -450, -200
scope.nodeX, scope.nodeY = -300, -200

# --- the NeuroTone synth ---------------------------------------------------------
cdat = nt.create(textDAT, 'chord_code')
cdat.text = CHORD_CODE
chord = nt.create(scriptCHOP, 'chord')
setp(chord, 'callbacks', cdat)
chord.inputConnectors[0].connect(osc)
cdat.nodeX, cdat.nodeY = -400, -400
chord.nodeX, chord.nodeY = -400, -250

voices = []
for i in range(1, 5):
    for side in ('a', 'b'):
        o = nt.create(audiooscillatorCHOP, 'v%d%s' % (i, side))
        setp(o, 'wavetype', 'triangle' if side == 'a' else 'sine')
        setx(o, 'frequency', "op('chord')['f%d%s']" % (i, side))
        voices.append(o)
mix = nt.create(mathCHOP, 'mix')
setp(mix, 'combinechops', 'add')
for k, v in enumerate(voices):
    mix.inputConnectors[0].connect(v)
    v.nodeX, v.nodeY = 0 + (k % 4) * 120, -250 - (k // 4) * 100
filt = nt.create(audiofilterCHOP, 'filter')
setp(filt, 'filter', 'lowpass')
setx(filt, 'cutofffrequency', "op('chord')['cutoff']")
filt.inputConnectors[0].connect(mix)
gain = nt.create(mathCHOP, 'gain')
setx(gain, 'gain', "op('chord')['amp'] * 0.2")
gain.inputConnectors[0].connect(filt)
adout = nt.create(audiodeviceoutCHOP, 'audio_out')
adout.inputConnectors[0].connect(gain)
mix.nodeX, mix.nodeY = 500, -250
filt.nodeX, filt.nodeY = 650, -250
gain.nodeX, gain.nodeY = 800, -250
adout.nodeX, adout.nodeY = 950, -250

print('NeuroTone built at %s. Start the bridge: py muse_to_td.py (or --simulate).' % nt.path)
print('Open /project1/neurotone/out to see the particles; raise the Master parameter for sound.')

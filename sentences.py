"""Transcribes every whole clip with Windows' built-in speech recognizer and cuts it into sentence-length pieces (picture, sound and person mask together).
Clips with no speech, and the ones in KEEP_WHOLE, stay long and uncut. Writes hypercinema_ready/transcripts.md and rebuilds manifest.json.
Sentence boundaries come from the pauses in the sound; the words come from the recognizer (rough on old footage)."""
import json, subprocess, sys, wave, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
R = HERE / "hypercinema_ready"
KEEP_WHOLE = {"17-09-42_1.mp4", "17-20-37_1.mp4", "17-22-40_1.mp4"}
old = json.loads((R / "manifest_before_chop.json").read_text(encoding="utf8"))
TMP = Path(tempfile.mkdtemp(prefix="seg_", dir=str(HERE)))


def read_wav(path):
    with wave.open(str(path)) as w:
        sr = w.getframerate(); a = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
    return a, sr


def segments(a, sr):
    hop = int(0.01 * sr); n = len(a) // hop
    if n < 20:
        return [(0.0, len(a) / sr)]
    rms = np.sqrt((a[:n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12); db = 20 * np.log10(rms)
    db = np.convolve(db, np.ones(5) / 5, mode="same")
    floor = np.percentile(db, 12); thr = max(floor + 8.0, -52.0)
    voiced = db > thr
    # close short gaps (< 0.32 s) so words in a sentence stay together
    gap = int(0.32 / 0.01); idx = np.flatnonzero(voiced)
    if len(idx) == 0:
        return [(0.0, len(a) / sr)]
    segs = []; s0 = idx[0]; prev = idx[0]
    for i in idx[1:]:
        if i - prev > gap:
            segs.append((s0, prev)); s0 = i
        prev = i
    segs.append((s0, prev))
    segs = [(s * 0.01, (e + 1) * 0.01) for s, e in segs if (e - s) * 0.01 >= 0.35]
    # merge pieces that are too short, split pieces that are too long
    out = []
    for s, e in segs:
        if out and (e - s < 1.3 or out[-1][1] - out[-1][0] < 1.3) and s - out[-1][1] < 0.9:
            out[-1] = (out[-1][0], e)
        else:
            out.append((s, e))
    final = []
    for s, e in out:
        while e - s > 9.0:
            lo, hi = int((s + 4.0) / 0.01), int((s + 7.5) / 0.01); cut = lo + int(np.argmin(db[lo:hi])); final.append((s, cut * 0.01)); s = cut * 0.01
        final.append((s, e))
    total = len(a) / sr
    return [(max(0.0, s - 0.12), min(total, e + 0.12)) for s, e in final]


def asr(clip, segs, a, sr):
    paths = []
    for k, (s, e) in enumerate(segs):
        p = TMP / f"{clip}_{k:03d}.wav"
        with wave.open(str(p), "wb") as o:
            o.setnchannels(1); o.setsampwidth(2); o.setframerate(16000)
            seg = a[int(s * sr):int(e * sr)]
            x = np.interp(np.linspace(0, len(seg) - 1, max(1, int(len(seg) * 16000 / sr))), np.arange(len(seg)), seg) if len(seg) > 1 else seg
            o.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
        paths.append(p)
    lst = TMP / f"{clip}.txt"; lst.write_text("\n".join(str(p) for p in paths), encoding="utf8")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "transcribe.ps1"), str(lst)], capture_output=True, text=True)
    res = {}
    for line in r.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3:
            res[Path(parts[0]).name] = (float(parts[1] or 0), parts[2].strip())
    return [res.get(p.name, (0.0, "")) for p in paths]


def analyse(e):
    a, sr = read_wav(R / "audio" / f"{e['name']}.wav")
    segs = segments(a, sr)
    tx = asr(e["name"], segs, a, sr)
    return e, segs, tx


todo = [e for e in old if not e.get("skip") and not any(e["source"].endswith(s) for s in KEEP_WHOLE)]
print("transcribing", len(todo), "clips", flush=True)
with ThreadPoolExecutor(5) as ex:
    results = []
    for r_ in ex.map(analyse, todo):
        e, segs, tx = r_
        words = sum(len(t.split()) for _, t in tx)
        print(e["name"], f"{e['duration']:.1f}s", len(segs), "pieces,", words, "words", flush=True)
        results.append(r_)

jobs, entries, md = [], [], ["# Transcripts (Windows speech recognizer: rough on old footage)\n"]
k = 0
for e in old:
    if e.get("skip"):
        continue
    if any(e["source"].endswith(s) for s in KEEP_WHOLE):
        entries.append({**e, "whole": True}); md.append(f"\n## {e['name']}  {e['source']}  (kept whole)\n"); continue
for e, segs, tx in results:
    words = sum(len(t.split()) for _, t in tx)
    spoken = [(s, t) for s, t in zip(segs, tx) if len(t[1].split()) >= 2]
    md.append(f"\n## {e['name']}  {e['source']}\n")
    if words < 8 or len(spoken) < 2:
        entries.append({**e, "whole": True, "no_speech": True}); md.append("(no speech found, kept whole)\n"); continue
    for (s, en), (conf, text) in spoken:
        k += 1; name = "s%03d" % k
        jobs.append((e["name"], name, s, en - s, e["source"], text, conf))
        md.append(f"- {s:6.1f}s - {en:6.1f}s  `{name}`  {text}\n")


def cut(j):
    src, name, st, du, source, text, conf = j
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{st:.3f}", "-i", str(R / "video_full" / f"{src}.mp4"), "-t", f"{du:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                    "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", str(R / "video_full" / f"{name}.mp4")])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{st:.3f}", "-i", str(R / "mask" / f"{src}.mp4"), "-t", f"{du:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
                    "-pix_fmt", "yuv420p", "-g", "30", "-an", "-movflags", "+faststart", str(R / "mask" / f"{name}.mp4")])
    a, sr = read_wav(R / "audio" / f"{src}.wav")
    seg = a[int(round(st * sr)):int(round((st + du) * sr))]
    with wave.open(str(R / "audio" / f"{name}.wav"), "wb") as o:
        o.setnchannels(1); o.setsampwidth(2); o.setframerate(sr); o.writeframes((np.clip(seg, -1, 1) * 32767).astype("<i2").tobytes())
    rms = float(np.sqrt((seg ** 2).mean())) if len(seg) else 0.0
    f = subprocess.run(["ffmpeg", "-v", "error", "-i", str(R / "video_full" / f"{name}.mp4"), "-vf", "fps=5,scale=64:36,format=gray", "-f", "rawvideo", "-"], capture_output=True)
    fr = np.frombuffer(f.stdout, np.uint8).reshape(-1, 36 * 64).astype(np.float32) if f.stdout else np.zeros((2, 36 * 64))
    motion = float(np.abs(np.diff(fr, axis=0)).mean()) if len(fr) > 1 else 0.0
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(R / "video_full" / f"{name}.mp4")], capture_output=True, text=True).stdout or du)
    return {"name": name, "source": f"{source}@{st:.1f}", "duration": round(d, 3), "audio_rms": round(rms, 5), "motion": round(motion, 3),
            "brightness": round(float(fr.mean() / 255), 3), "has_audio": rms > 0.002, "text": text}


with ThreadPoolExecutor(6) as ex:
    pieces = list(ex.map(cut, jobs))
allm = entries + pieces
for key in ("audio_rms", "motion"):
    order = sorted(range(len(allm)), key=lambda q: allm[q][key]); rk = [0.0] * len(allm)
    for pos, q in enumerate(order):
        rk[q] = pos / max(1, len(allm) - 1)
    for q, m in enumerate(allm):
        m["_r" + key] = rk[q]
for m in allm:
    m["energy"] = round(0.5 * m.pop("_raudio_rms") + 0.5 * m.pop("_rmotion"), 3)
(R / "manifest.json").write_text(json.dumps(allm, indent=1), encoding="utf8")
(R / "transcripts.md").write_text("".join(md), encoding="utf8")
print("done:", len(allm), "entries,", len(pieces), "sentence pieces,", sum(1 for m in allm if m.get("no_speech")), "no-speech clips kept whole")

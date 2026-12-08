"""Converts hypercinema/ into hypercinema_ready/: full-frame 1920x1080 H.264 video (cropped to fill, no black bars) (no audio), a mono
44.1 kHz WAV of each video's sound, and manifest.json with duration and an energy score
(how loud and how busy the video is), used to pick videos from the user's state.

Run:  py prep_videos.py        (needs ffmpeg on PATH)
"""
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "hypercinema"
OUT = ROOT / "hypercinema_ready"
(OUT / "video_full").mkdir(parents=True, exist_ok=True)
(OUT / "audio").mkdir(parents=True, exist_ok=True)

VF = ("scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1,fps=30")   # fill the frame, no black bars


def run(args):
    return subprocess.run(args, capture_output=True)


def main():
    files = sorted(p for p in SRC.iterdir() if p.suffix.lower() in (".mov", ".mp4"))
    manifest = []
    for i, src in enumerate(files, 1):
        name = "v%02d" % i
        vid, wav = OUT / "video_full" / (name + ".mp4"), OUT / "audio" / (name + ".wav")
        if not vid.exists():
            r = run(["ffmpeg", "-y", "-i", str(src), "-map", "0:v:0", "-vf", VF, "-c:v", "libx264", "-preset", "veryfast",
                     "-crf", "21", "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", str(vid)])
            if r.returncode:
                print(name, "video failed:", r.stderr[-300:].decode(errors="replace")); continue
        if not wav.exists():
            r = run(["ffmpeg", "-y", "-i", str(src), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", str(wav)])
            if r.returncode:
                print(name, "audio failed (continuing without)")
        # duration from the converted file
        d = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(vid)])
        dur = float(d.stdout.decode().strip() or 0)
        # audio loudness
        rms = 0.0
        if wav.exists():
            with wave.open(str(wav)) as w:
                a = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
            rms = float(np.sqrt((a ** 2).mean())) if len(a) else 0.0
        # visual busyness: mean change between frames (5 fps, 64x36 grey)
        f = run(["ffmpeg", "-v", "error", "-i", str(vid), "-vf", "fps=5,scale=64:36,format=gray", "-f", "rawvideo", "-"])
        fr = np.frombuffer(f.stdout, np.uint8).reshape(-1, 36 * 64).astype(np.float32) if f.stdout else np.zeros((2, 36 * 64))
        motion = float(np.abs(np.diff(fr, axis=0)).mean()) if len(fr) > 1 else 0.0
        bright = float(fr.mean() / 255)
        manifest.append({"name": name, "source": src.name, "duration": round(dur, 3), "audio_rms": round(rms, 5),
                         "motion": round(motion, 3), "brightness": round(bright, 3), "has_audio": rms > 0.002})
        print(name, src.name, "%.1fs rms %.4f motion %.2f" % (dur, rms, motion))
    # energy 0..1: rank-normalised mix of loudness and motion
    def rank(key):
        order = sorted(range(len(manifest)), key=lambda k: manifest[k][key])
        r = [0.0] * len(manifest)
        for pos, k in enumerate(order):
            r[k] = pos / max(1, len(manifest) - 1)
        return r
    ra, rm = rank("audio_rms"), rank("motion")
    for k, m in enumerate(manifest):
        m["energy"] = round(0.5 * ra[k] + 0.5 * rm[k], 3)
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf8")
    print("done:", len(manifest), "videos")


if __name__ == "__main__":
    sys.exit(main())

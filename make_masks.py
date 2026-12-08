"""Cuts a person mask for every converted video: hypercinema_ready/mask/vNN.mp4 (480x270 grey, white = a person).
Uses MediaPipe's DeepLab v3 (models/deeplab_v3.tflite, class 15 = person). Run: py make_masks.py [vNN ...]"""
import subprocess, sys
from pathlib import Path
import cv2, numpy as np
import mediapipe as mp
from mediapipe.tasks import python as mpp
from mediapipe.tasks.python import vision

ROOT = Path(__file__).resolve().parent
VID, OUT = ROOT / "hypercinema_ready" / "video_full", ROOT / "hypercinema_ready" / "mask"
OUT.mkdir(exist_ok=True)
MW, MH = 480, 270
seg = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
    base_options=mpp.BaseOptions(model_asset_path=str(ROOT / "models" / "deeplab_v3.tflite")),
    output_confidence_masks=True, output_category_mask=False))


def person_mask(rgb):
    r = seg.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    return r.confidence_masks[15].numpy_view()[:, :, 0]


def do(path, force_sample=False):
    cap = cv2.VideoCapture(str(path))
    out = OUT / path.name
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{MW}x{MH}", "-r", "30", "-i", "-",
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p", "-g", "30", "-movflags", "+faststart", str(out)],
                          stdin=subprocess.PIPE)
    n = 0; last = None
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if n % 2 == 0 or last is None:                      # the model runs on every other frame; masks are soft anyway
            rgb = cv2.cvtColor(cv2.resize(fr, (640, 360), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
            last = person_mask(rgb).copy()
        m = last
        m = cv2.resize(np.ascontiguousarray(m), (MW, MH), interpolation=cv2.INTER_CUBIC)
        m = cv2.GaussianBlur(m, (0, 0), 3)
        m = np.clip((m - 0.3) / 0.4, 0, 1)                  # firm up the edge
        m = m * m * (3 - 2 * m)
        prev = m if n == 0 else 0.5 * m + 0.5 * prev       # a little temporal smoothing
        m = prev
        ff.stdin.write((np.clip(m, 0, 1) * 255).astype(np.uint8).tobytes()); n += 1
    ff.stdin.close(); ff.wait(); cap.release()
    return n


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--part=")]
    part = [a for a in sys.argv[1:] if a.startswith("--part=")]
    names = args or [p.stem for p in sorted(VID.glob("v*.mp4"))]
    if part:
        i, k = map(int, part[0][7:].split("/")); names = [nm for j, nm in enumerate(names) if j % k == i]
    for nm in names:
        if (OUT / (nm + ".mp4")).exists() and not args:
            continue
        n = do(VID / (nm + ".mp4"))
        print(nm, n, "frames", flush=True)
    print("done")

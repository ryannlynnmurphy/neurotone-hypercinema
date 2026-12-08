# PyInstaller recipe for NeuroTone. Build with build_exe.ps1.
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas, binaries, hiddenimports = [], [], []
for package in ("pylsl", "webview", "clr_loader", "pythonnet"):
    d, b, h = collect_all(package)
    datas += d; binaries += b; hiddenimports += h
hiddenimports += collect_submodules("websockets") + collect_submodules("serial")

# Only the files the page needs (no test files).
for name in ("index.html", "sketch.js", "music.js", "audio.js", "p5.min.js"):
    datas.append((f"p5/{name}", "p5"))

a = Analysis(
    ["app/neurotone.py"],
    pathex=["bridge"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "scipy", "pandas", "PyQt5", "PyQt6", "PySide6", "gi"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="NeuroTone", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="NeuroTone")

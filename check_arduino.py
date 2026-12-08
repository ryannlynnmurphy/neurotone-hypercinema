"""Plug the Arduino in, run this (or double-click 'Check Arduino.cmd'). Says whether Windows sees the board and whether data is flowing."""
import sys
import time

import serial
from serial.tools import list_ports

ports = list(list_ports.comports())
print("Serial ports Windows can see:")
for p in ports:
    print("  %s  %s  vid=%s" % (p.device, p.description, hex(p.vid) if p.vid else None))
cands = [p for p in ports if p.vid in (0x2341, 0x2A03)] or ports
if not cands:
    print("\nNO PORT. Unplug and replug the USB cable. Try a different cable (many are charge-only) or port.")
    sys.exit(1)
p = cands[0]
print("\nOpening %s (%s) for 5 seconds. Turn the knobs and press the button..." % (p.device, p.description))
try:
    s = serial.Serial(p.device, 115200, timeout=0.5)
except Exception as e:
    print("CANNOT OPEN: %s\nClose the Arduino IDE Serial Monitor / Plotter and anything else using it, then run again." % e)
    sys.exit(2)
t, n = time.time(), 0
while time.time() - t < 5:
    line = s.readline().decode(errors="ignore").strip()
    if line:
        n += 1
        print(" ", line)
print()
if n > 20:
    print("GOOD: %d lines. Expect 'pot1,pot2,button,gx,gy,gz' (about 100 lines in 5 s)." % n)
else:
    print("BAD: only %d lines. Is the eeg_music_controller sketch uploaded (Arduino IDE > Upload)? Is the Serial Monitor closed?" % n)

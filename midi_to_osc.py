"""MIDI keyboard -> OSC for TouchDesigner (UDP 7000) and the dashboard (UDP 7002).

Works without TouchDesigner's own MIDI In, so TD never has to fight for the device.
Addresses (all floats):
  /midi/connected          1 while the keyboard is open
  /midi/note/<0-127>       velocity 0-1 while held, 0 on release
  /midi/notes_down         how many keys are held
  /midi/last_note          last note number pressed (0-127)
  /midi/last_velocity      its velocity, 0-1
  /midi/cc/<0-127>         controller value 0-1 (knobs, sustain pedal, mod wheel)
  /midi/pitchbend          -1..1
  /midi/aftertouch         0-1
In TouchDesigner these arrive in the same OSC In CHOP as the NeuroTone channels.

Run:  py midi_to_osc.py [--device "LPK25"]
"""
from __future__ import annotations

import argparse
import time

import mido
from pythonosc.osc_message_builder import OscMessageBuilder
from pythonosc.udp_client import UDPClient

PORTS = (7000, 7001, 7002)    # TouchDesigner, the synth, the dashboard


class Out:
    def __init__(self):
        self.clients = [UDPClient("127.0.0.1", p) for p in PORTS]

    def send(self, addr, val):
        m = OscMessageBuilder(address=addr)
        m.add_arg(float(val))
        data = m.build()
        for c in self.clients:
            try:
                c.send(data)
            except OSError:
                pass


def find(name_part):
    for n in mido.get_input_names():
        if not name_part or name_part.lower() in n.lower():
            return n
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", default="", help="part of the MIDI input name (default: first one)")
    a = ap.parse_args()
    out = Out()
    held: set[int] = set()
    logged = [0]
    try:
        open("midi_to_osc.log", "w").close()
    except OSError:
        pass
    print("Waiting for a MIDI keyboard. Ctrl+C stops.", flush=True)
    warned = False
    while True:
        try:
            name = find(a.device)
        except Exception as e:                       # no MIDI system at all (e.g. a headless linux box or VM): keep waiting, do not crash
            if not warned:
                print("MIDI is not available on this machine (%s). Waiting; the piece runs without it." % e, flush=True)
                warned = True
            name = None
        if not name:
            out.send("/midi/connected", 0)
            time.sleep(1.0)
            continue
        try:
            with mido.open_input(name) as port:
                print("Connected:", name, flush=True)
                held.clear(); beat = 0.0; names_at = 0.0
                out.send("/midi/connected", 1)
                out.send("/midi/notes_down", 0)
                while True:
                    if time.time() - names_at > 1.0:                  # is it still plugged in? once a second, not 200 times a second
                        names_at = time.time()
                        if name not in mido.get_input_names():
                            break
                    for msg in port.iter_pending():
                        t = msg.type
                        with open("midi_to_osc.log", "a", encoding="utf8") as lf:      # what the keyboard actually sent
                            lf.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
                        if t == "note_on" and msg.velocity > 0:
                            held.add(msg.note)
                            out.send("/midi/note/%d" % msg.note, msg.velocity / 127)
                            out.send("/midi/last_note", msg.note)
                            out.send("/midi/last_velocity", msg.velocity / 127)
                        elif t in ("note_off", "note_on"):
                            held.discard(msg.note)
                            out.send("/midi/note/%d" % msg.note, 0)
                        elif t == "control_change":
                            out.send("/midi/cc/%d" % msg.control, msg.value / 127)
                        elif t == "pitchwheel":
                            out.send("/midi/pitchbend", msg.pitch / 8192)
                        elif t in ("aftertouch", "polytouch"):
                            out.send("/midi/aftertouch", msg.value / 127)
                        else:
                            continue
                        out.send("/midi/notes_down", len(held))
                    if time.time() - beat > 0.5:          # heartbeat so a late-opened TD still sees it
                        out.send("/midi/connected", 1); beat = time.time()
                    time.sleep(0.005)
        except Exception as e:                       # unplugged, or another app grabbed it
            print("MIDI error:", e, "- retrying", flush=True)
        out.send("/midi/connected", 0)
        time.sleep(1.0)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass

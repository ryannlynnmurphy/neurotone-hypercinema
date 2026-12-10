# Neural Continuum — NeuroTone LIVE OSC setup

This copy preserves the three-screen Spectral Diffraction artwork from your original ZIP and adds an OSC receiver plus a dedicated, read-only NeuroTone forwarder.

## Optional: two computers

- **Computer A (audio):** Run the existing neurotone-hypercinema project as usual. Its Muse/Arduino connection, processing, MIDI, sound synthesis and OSC ports 7000–7002 remain untouched. The NeuroTone processing WebSocket is local to A, normally ws://127.0.0.1:8765.
- **Computer B (visual):** Run this new visual package. Receives OSC on UDP 7003 and relays it to the browser locally over WebSocket 8766. The visual is served locally on HTTP 8090.
- Connect both computers to the same trusted LAN (wired Ethernet recommended when possible). Some guest/school Wi-Fi networks block peer-to-peer traffic. Permit incoming UDP 7003 for Python on B in its firewall. No public Internet port forwarding is necessary.
- Copy/extract the new ZIP to both computers, or copy just forward_osc.py and requirements.txt to A. No other repository files need changing.

### 1. Computer B (visual)
Open Terminal/PowerShell **in the extracted NeuralContinuum_Diffraction folder**.

macOS:
    python3 -m pip install -r requirements.txt
    python3 launch.py --listen 0.0.0.0

Windows:
    py -m pip install -r requirements.txt
    py launch.py --listen 0.0.0.0

Open http://127.0.0.1:8090/?preview=center&mode=live if the browser does not open. The panel should say WAITING FOR OSC until data arrives.
Find B's local IPv4 address in System Settings > Network (Mac) or run ipconfig (Windows). Copy the IPv4 address on the active adapter.

### 2. Computer A (audio/Muse)
Start the original NeuroTone launcher. On Windows use Launch NeuroTone.cmd (live, not simulation). Connect Muse and verify the data page is receiving live EEG and PPG. Keep the original project running.

Open a separate terminal inside the new package folder (where forward_osc.py is).

macOS:
    python3 -m pip install -r requirements.txt
    python3 forward_osc.py --host VISUAL_IP

Windows:
    py -m pip install -r requirements.txt
    py forward_osc.py --host VISUAL_IP

Replace VISUAL_IP with Computer B's local IPv4 address, e.g. 192.168.1.42 (example only). If the NeuroTone WebSocket is on a different port, append --ws ws://127.0.0.1:ACTUAL_PORT.

Leave that terminal open. Expected text: Connected to NeuroTone's processed data; OSC sent | alpha=... beta=... theta=... delta=... bpm=...

### 3. Check the visual
The Live OSC panel will indicate source connection separately from EEG receiving and PPG valid. If PPG is acquiring, BPM is shown as —; live mode does not fabricate a heartbeat. A genuine beat_count increment emits a ring. The BPM-only fallback is only used when a connected source supplies a valid BPM but no beat counter.

The EEG bands use NeuroTone's calibrated, normalized values. The live transfer curve enhances deviations from 0.5 by 1.65x and smooths the signals. Alpha controls angular speed, beta light intensity, theta radial field, delta architecture. Use the Architecture / Radial sliders as gain controls. Head roll still drives the existing particles.

Press H to hide controls and F for fullscreen. This version uses only the single horizontal 16:9 display.

## One computer
Use the same source and visual package. Start NeuroTone as usual, then run these two commands in separate terminals in the new visual folder:

    python3 launch.py
    python3 forward_osc.py --host 127.0.0.1

On Windows use py in place of python3. Port 7003 avoids conflicts with original audio and TouchDesigner ports. The WebSocket sender does not open the headset, change calibration or touch audio outputs.

If you already have a custom OSC producer, send the /neuro/ channels straight to UDP 7003 instead. To listen on a different unused OSC port, supply --port PORT to launch.py and the same port to the sender. Do not bind 7000 while TouchDesigner already owns it.

## Troubleshooting
- Waiting for OSC: check sender terminal, real local IP, matching network, firewall and receiver port. On the visual machine allow UDP 7003 only on a trusted LAN.
- Bridge offline: check launch.py terminal and WebSocket port 8766 conflict.
- EEG waiting: check Muse stream; use the original NeuroTone calibration interface.
- PPG acquiring: wait for a valid reading; improve headset contact using the original Muse workflow.
- If music plays but visual waits: the audio pipeline uses 7001; it does not automatically send to 7003. Keep forward_osc.py running.
- If one laptop is overloaded, reduce particle count to 18,000.
- A networked setup aligns visuals/audio from the same source and sends real beat events, but does not guarantee sample-accurate audiovisual synchronization. Use a stable LAN and test during setup.

## Test
Run python3 -m unittest test_osc.TestEncoding to check OSC packet values offline.
Run python3 test_osc.py on a computer that allows local sockets to check the mocked NeuroTone WebSocket -> OSC UDP -> visual WebSocket path. This is a synthetic test, not a live headset test.
Use node test.mjs where Node.js is installed to test heartbeat and physics.

The original README describes the artistic system and earlier single-machine port 7000 setup; **use this LIVE_OSC_SETUP.md for the updated live launch instructions.**

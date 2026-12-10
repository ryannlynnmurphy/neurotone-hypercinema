# Neural Continuum — horizontal-only backup

A 1920 × 1080 (16:9) independent artwork. No hidden portrait screens.
The core, radial light, EEG wave grid, spectral crystals, architecture, heartbeat and all original audio/OSC mappings remain. Gravity sends particles toward the actual left and right boundaries of this horizontal display; impact fragments disperse and recycle.

## Launch on one Mac

1. Stop any earlier visual server by pressing Control+C in its Terminal.
2. Close all earlier visual Chrome windows/tabs.
3. Extract the new ZIP and open Terminal in the NeuralContinuum_SingleScreen folder (containing launch.py). Type cd + a space, drag that folder into Terminal, press Enter.
4. If dependencies are not installed in your current Python environment, run:

    python3 -m pip install -r requirements.txt

5. Run:

    python3 launch.py

6. Use Chrome at http://127.0.0.1:8090/?preview=center&mode=live
   Only this one window is needed. Press H to hide controls and F for fullscreen.

The status panel shows WebGL2 GPU and delivered FPS. This edition starts at 24,000 particles; select 12,000 or 18,000 for more performance or 36,000 for more density. If needed, reduce quality in config.json to 0.65 and reopen the browser. If WebGL2 fails, enable Chrome graphics acceleration and restart Chrome, or use http://127.0.0.1:8090/?preview=center&mode=live&renderer=canvas (slower fallback).

## Mouse test and live data

Select Mouse / manual to test left and right tilt. Neutral reconstructs; Space or click sends a beat. Select Live OSC for actual sensors.
Start the original NeuroTone audio project and, if you're not already directly sending /neuro/ messages to UDP 7003, run in a second Terminal in this folder:

    python3 forward_osc.py --host 127.0.0.1

The original audio is unchanged. OSC port 7003, WebSocket port 8766. Don't launch both visual versions at the same time; both use those same OSC/WS ports.

GPU backend uses instanced triangles for thin paths and particles and textured quads for optical glints. Slight rasterization differences from earlier Canvas version are expected. Tested simulation and shader compilation; actual Mac performance is not verified.

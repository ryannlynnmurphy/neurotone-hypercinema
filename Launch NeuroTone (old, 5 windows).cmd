@echo off
rem NeuroTone, all in one: Muse 2 (EEG, motion, pulse) + Arduino (knobs, button, gyro) -> bridge -> video synth + dashboard.
rem   Launch NeuroTone.cmd            real hardware
rem   Launch NeuroTone.cmd sim        fake data, no hardware
cd /d "%~dp0"
set SIM=
if /i "%1"=="sim" set SIM=--simulate
powershell -NoProfile -Command "Get-CimInstance Win32_Process | ? { $_.CommandLine -match 'neurotone_synth|cinema_server|muse_to_td|neurotone.bridge|midi_to_osc' } | %% { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1
rem Arduino IDE's serial monitor holds the COM port and blocks the bridge ("Access is denied"); close it.
taskkill /F /IM serial-monitor.exe >nul 2>&1
if not defined SIM start "" bluemuse://start?startall
start "bridge (Arduino + Muse)" /min py neurotone\bridge\bridge.py %SIM%
timeout /t 2 /nobreak >nul
start "cinema server" /min py cinema_server.py
timeout /t 2 /nobreak >nul
start "data sender" /min py muse_to_td.py %SIM%
start "midi keyboard" /min py midi_to_osc.py
start "synth (keys: b beat, + - tempo, p pattern, m mute)" /min py neurotone_synth.py
timeout /t 5 /nobreak >nul
start "" chrome --app=http://localhost:8780 --window-size=1280,760 --window-position=80,60
start "" chrome --app=http://localhost:8780/data.html --window-size=1100,900 --window-position=1380,40

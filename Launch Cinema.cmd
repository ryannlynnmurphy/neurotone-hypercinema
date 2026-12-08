@echo off
rem NeuroTone video synth. Starts the page, the data sender (simulated) and the synth, then opens the page fullscreen.
rem For the real Muse + Arduino: remove --simulate on the data sender line.
cd /d "%~dp0"
powershell -NoProfile -Command "Get-CimInstance Win32_Process | ? { $_.CommandLine -match 'neurotone_synth|cinema_server|muse_to_td' } | %% { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1
start "cinema server" /min py cinema_server.py
timeout /t 2 /nobreak >nul
start "data sender" /min py muse_to_td.py --simulate
start "synth (keys: b beat, + - tempo, p pattern, m mute)" /min py neurotone_synth.py
timeout /t 5 /nobreak >nul
start "" chrome --app=http://localhost:8780 --window-size=1280,760 --window-position=80,60

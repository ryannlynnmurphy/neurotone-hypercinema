@echo off
rem NeuroTone, all in one. Starts everything hidden, keeps it running, opens the video and data windows.
rem   Launch NeuroTone.cmd            real hardware (Muse via BlueMuse, Arduino, MIDI keyboard)
rem   Launch NeuroTone.cmd sim        fake data, nothing plugged in
rem Logs: logs\*.log     What is running: Status NeuroTone.cmd     Stop: Stop NeuroTone.cmd
cd /d "%~dp0"
if /i "%1"=="sim" (set ARGS=--sim) else (set ARGS=)
start "" pyw neurotone_run.py %ARGS%
echo NeuroTone is starting. The video and data windows open in about 20 seconds.
timeout /t 4 /nobreak >nul

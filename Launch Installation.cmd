@echo off
rem Hypercinema installation: NeuroTone instrument (sound, beat, samples, Muse, Arduino, MIDI) with NO video window,
rem plus Grace's particle visual fullscreen, driven by the live Muse data.
rem   Launch Installation.cmd          real hardware
rem   Launch Installation.cmd sim      fake data (nothing plugged in)
rem Stop: Stop Installation.cmd.  Logs: logs\*.log
cd /d "%~dp0"
set PYTHONUTF8=1
if /i "%1"=="sim" (set ARGS=--sim) else (set ARGS=)
if not exist logs mkdir logs

rem 1. the instrument, no windows (no video picture, no data window)
start "" pyw neurotone_run.py --no-windows %ARGS%

rem 2. Grace's visual (receives OSC on 7003, serves the page on 8090) and the forwarder that feeds it from NeuroTone
start "" pyw start_visual.pyw

rem 3. open only Grace's particles, fullscreen
ping -n 9 127.0.0.1 >nul
set URL=http://127.0.0.1:8090/?preview=center^&mode=live
set CHROME=C:\Program Files\Google\Chrome\Application\chrome.exe
if exist "%CHROME%" (
  start "" "%CHROME%" --user-data-dir="%~dp0.chrome-profile-visual" --no-first-run --no-default-browser-check --app="%URL%" --start-fullscreen
) else (
  start "" "%URL%"
)
echo Installation is starting: instrument + particles. Press F in the page for fullscreen, H hides its controls.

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

rem 1. the instrument only: no windows, no video clips (so no clip audio); sound, beat, Muse, Arduino, MIDI stay
start "" pyw neurotone_run.py --no-windows --no-clips %ARGS%

rem 2. Grace's visual (receives OSC on 7003, serves the page on 8090) and the forwarder that feeds it from NeuroTone.
rem    Wait first: the instrument's startup cleanup stops any leftover bridge.py, which would kill Grace's receiver too.
ping -n 13 127.0.0.1 >nul
start "" pyw start_visual.pyw

rem 3. open only Grace's particles, fullscreen
ping -n 7 127.0.0.1 >nul
set URL=http://127.0.0.1:8090/?preview=center^&mode=live
set CHROME=C:\Program Files\Google\Chrome\Application\chrome.exe
rem put the particles on the TV (the second display) if there is one, else the laptop screen
set POS=0,0
for /f "delims=" %%P in ('powershell -NoProfile -Command "Add-Type -AssemblyName System.Windows.Forms; $s=[Windows.Forms.Screen]::AllScreens | Where-Object { -not $_.Primary } | Select-Object -First 1; if ($s) { '{0},{1}' -f ($s.Bounds.X+40),($s.Bounds.Y+40) } else { '0,0' }"') do set POS=%%P
if exist "%CHROME%" (
  start "" "%CHROME%" --user-data-dir="%~dp0.chrome-profile-visual" --no-first-run --no-default-browser-check --app="%URL%" --window-position=%POS% --window-size=800,500 --start-fullscreen
) else (
  start "" "%URL%"
)
echo Installation is starting: instrument + particles. Press F in the page for fullscreen, H hides its controls.

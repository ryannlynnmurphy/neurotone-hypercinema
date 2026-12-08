@echo off
rem Stops NeuroTone (it holds the Arduino's port), then listens to the Arduino for 5 seconds.
cd /d "%~dp0"
py neurotone_run.py --stop
py check_arduino.py
echo.
echo Done. Run "Launch NeuroTone.cmd" to start everything again.
pause

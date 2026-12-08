@echo off
rem Stops everything NeuroTone started (supervisor first, so nothing is restarted), and closes its windows.
cd /d "%~dp0"
py neurotone_run.py --stop
timeout /t 2 /nobreak >nul

@echo off
rem Same as Stop NeuroTone.cmd
cd /d "%~dp0"
py neurotone_run.py --stop
timeout /t 2 /nobreak >nul

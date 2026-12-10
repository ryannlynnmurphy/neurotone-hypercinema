@echo off
rem Stops the instrument, Grace's visual, the forwarder, and the particle window.
cd /d "%~dp0"
py neurotone_run.py --stop
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'NeuralContinuum_SingleScreen|forward_osc|chrome-profile-visual' -or ($_.Name -match 'pythonw?\.exe' -and $_.CommandLine -match 'launch\.py|bridge\.py --listen') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
echo Stopped.

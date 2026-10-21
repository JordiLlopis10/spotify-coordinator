@echo off
rem Ejecuta sin ventana de consola (pythonw). Los logs van a spotify_coordinator.log
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" main.py %*

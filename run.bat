@echo off
rem Ejecuta con consola (logs visibles). Para depurar: run.bat --debug
cd /d "%~dp0"
".venv\Scripts\python.exe" main.py %*

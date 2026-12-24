@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Ensure-Dependencies.ps1"
if not errorlevel 1 ".venv\Scripts\python.exe" tools\demo.py
if errorlevel 1 (
    pause
    exit /b 1
)

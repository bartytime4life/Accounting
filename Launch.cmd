@echo off
setlocal
cd /d "%~dp0"
set "mode=-Launch"
if /i "%~1"=="online" set "mode=-Online"
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Ensure-Dependencies.ps1" %mode%
if errorlevel 1 (
    pause
    exit /b 1
)

@echo off
setlocal
cd /d "%~dp0"
set "mode=-Launch"
rem Only the online edition uses the folder shared with the other apps.
if defined LEDGER_DATA_ROOT set "mode=-Online"
if /i "%~1"=="online" set "mode=-Online"
if /i "%~1"=="single" set "mode=-Launch"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Ensure-Dependencies.ps1" %mode%
if errorlevel 1 (
    pause
    exit /b 1
)

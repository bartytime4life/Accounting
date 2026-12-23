@echo off
setlocal
cd /d "%~dp0"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Ensure-Dependencies.ps1"
if not errorlevel 1 "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Install-Backup.ps1"
if errorlevel 1 (
    echo Check the setup message above. Run Install.cmd again after correcting the problem.
    if /i not "%~1"=="/quiet" pause
    exit /b 1
)
exit /b 0

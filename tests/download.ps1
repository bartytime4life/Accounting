# Installs and opens Ledger the way someone does who downloaded the ZIP. Only for a throwaway Windows computer.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = (Resolve-Path "$PSScriptRoot\..").Path
$copy = Join-Path $env:RUNNER_TEMP 'Downloaded copies\Accounting-main'
function Assert($Condition, [string]$Message) {
    if (-not $Condition) { throw "FAILED: $Message" }
    Write-Host "ok: $Message"
}

& git -C $root archive --format=zip -o "$env:RUNNER_TEMP\ledger.zip" HEAD
Assert ($LASTEXITCODE -eq 0) 'the ZIP is made'
Expand-Archive "$env:RUNNER_TEMP\ledger.zip" $copy
# Windows marks every file that came from a downloaded ZIP.
Get-ChildItem $copy -Recurse -File | ForEach-Object { Set-Content -LiteralPath $_.FullName -Stream Zone.Identifier -Value "[ZoneTransfer]`r`nZoneId=3" }
& cmd.exe /d /c "powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File `"$copy\Ensure-Python.ps1`" >nul 2>&1"
Assert ($LASTEXITCODE -ne 0) 'Windows blocks a marked script unless told otherwise'

# CI is set here, so this skips the scheduled backup task.
& "$copy\Install.cmd" /quiet
Assert ($LASTEXITCODE -eq 0) 'Install.cmd works on a downloaded copy'
Assert (Test-Path "$copy\.venv\Scripts\python.exe") 'the packages are installed'

$opened = Start-Process cmd.exe -ArgumentList '/d', '/c', 'Launch.cmd online < nul' -WorkingDirectory $copy -PassThru -NoNewWindow
$ready = $false
for ($i = 0; $i -lt 90 -and -not $ready; $i++) {
    try { $ready = (Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:8766/healthz' -TimeoutSec 2).StatusCode -eq 200 }
    catch { Start-Sleep -Seconds 1 }
}
& taskkill.exe /PID $opened.Id /T /F | Out-Null
Assert $ready 'Launch.cmd online opens Ledger'

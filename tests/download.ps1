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

function Opens([string]$Command, [int]$Port, [string]$Path) {
    $opened = Start-Process cmd.exe -ArgumentList '/d', '/c', "$Command < nul" -WorkingDirectory $copy -PassThru -NoNewWindow
    $ready = $false
    for ($i = 0; $i -lt 90 -and -not $ready; $i++) {
        try { $ready = (Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$Port$Path" -TimeoutSec 2).StatusCode -eq 200 }
        catch { Start-Sleep -Seconds 1 }
    }
    & taskkill.exe /PID $opened.Id /T /F | Out-Null
    $ready
}
Assert (Opens 'Launch.cmd online' 8766 '/healthz') 'Launch.cmd online opens the online edition'
Assert (Opens 'Launch.cmd' 8765 '/') 'Launch.cmd opens the single-user app'
Assert (Opens 'Demo.cmd' 8770 '/healthz') 'Demo.cmd opens the made-up company'

# With a folder shared with the other apps, Ledger has to be the edition that uses it.
# Opened above without one, the online edition left a folder that would stop it starting empty.
$shared = Join-Path $env:RUNNER_TEMP 'Shared site'
New-Item -ItemType Directory $shared | Out-Null
Move-Item -LiteralPath "$copy\data\online" -Destination "$env:RUNNER_TEMP\Saved online fixture"
$env:LEDGER_DATA_ROOT = $shared
Assert (Opens 'Launch.cmd' 8766 '/healthz') 'Launch.cmd opens the online edition when the shared folder is set'
Assert (Test-Path "$shared\ledger\directory.sqlite3") 'the books are in the shared folder'
Assert (Opens 'Launch.cmd single' 8765 '/') 'Launch.cmd single still opens the single-user app'
Remove-Item Env:LEDGER_DATA_ROOT

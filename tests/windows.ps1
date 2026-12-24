# Installs Ledger for real, then checks it. Only for a throwaway Windows computer, such as the one GitHub provides.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$data = "$env:ProgramData\Ledger"
$ledger = "$env:ProgramFiles\Ledger\ledger.cmd"
$setup = "$PSScriptRoot\..\deploy\windows\setup.ps1"

function Assert($Condition, [string]$Message) {
    if (-not $Condition) { throw "FAILED: $Message" }
    Write-Host "ok: $Message"
}
function Test-Site {
    # Caddy signs *.localhost names itself, so curl skips the certificate check.
    $reply = & curl.exe -sk --max-time 5 --resolve 'ledger.localhost:443:127.0.0.1' -o NUL -w '%{http_code}' 'https://ledger.localhost/healthz'
    $reply -eq '200'
}
function Wait-For([scriptblock]$Check, [string]$Message, [int]$Seconds = 90) {
    $end = (Get-Date).AddSeconds($Seconds)
    while (-not (& $Check)) {
        if ((Get-Date) -gt $end) { throw "FAILED: $Message" }
        Start-Sleep -Seconds 1
    }
    Write-Host "ok: $Message"
}
function Get-Running([string]$File) { @(Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -eq "$env:ProgramFiles\Ledger\$File" }) }
function Get-Owner($Process) { (Invoke-CimMethod -InputObject $Process -MethodName GetOwner).User }

# Refuse to operate on a pre-existing installation, even on a test runner.
if ((Test-Path $data) -or (Test-Path "$env:ProgramFiles\Ledger") -or
    (Get-ScheduledTask | Where-Object { $_.TaskName -in 'Ledger', 'Ledger web', 'Ledger backup' })) {
    throw 'Use a fresh disposable Windows runner with no Ledger installation.'
}
# Exercise the actual server handoff with a downloaded, unsigned desktop helper.
# CI stops the helper before any desktop task or project registration.
$helper = (Resolve-Path "$PSScriptRoot\..\Install-Backup.ps1").Path
$policies = Get-ExecutionPolicy -List | Out-String
if ($env:GITHUB_ACTIONS -eq 'true') {
    Assert ($env:CI -eq 'true') 'the desktop task guard is enabled'
    Set-Content -LiteralPath $helper -Stream Zone.Identifier -Value "[ZoneTransfer]`r`nZoneId=3"
    & cmd.exe /d /c "powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File `"$helper`" >nul 2>&1"
    Assert ($LASTEXITCODE -ne 0) 'the old handoff rejects the marked helper'
}
& $setup -Domain 'ledger.localhost'
if ($env:GITHUB_ACTIONS -eq 'true') {
    Assert ($LASTEXITCODE -eq 0) 'the marked backup helper exits cleanly under server setup'
    Assert ((Get-ExecutionPolicy -List | Out-String) -eq $policies) 'execution policy scopes are unchanged'
    $task = Get-ScheduledTask -TaskName 'Ledger backup' -TaskPath '\'
    Assert ($task.Actions.Arguments -match 'run\.py" nightly$') 'the independent nightly action remains in place'
    Assert ($task.Triggers[0].DaysInterval -eq 1 -and ([datetime]$task.Triggers[0].StartBoundary).TimeOfDay -eq [timespan]'02:00:00') 'the server task runs daily at 2 AM'
}
Wait-For { Test-Site } 'the site answers over HTTPS'
Assert ((Get-Owner (Get-Running 'python\python.exe')[0]) -eq 'LOCAL SERVICE') 'Ledger runs as LOCAL SERVICE'
Assert ((Get-Owner (Get-Running 'caddy.exe')[0]) -eq 'NETWORK SERVICE') 'Caddy runs as NETWORK SERVICE'

$link = & $ledger add-user 'owner@example.com' 'Pat Owner'
Assert ("$link" -match 'https://ledger\.localhost/reset#') 'add-user prints a link'

foreach ($folder in 'data', 'backups', 'settings.env') {
    $names = (Get-Acl "$data\$folder").Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value } | Sort-Object -Unique
    Assert (-not ($names | Where-Object { $_ -notin 'S-1-5-18', 'S-1-5-19', 'S-1-5-32-544' })) "other people and Caddy can't open $folder"
}
$code = 'import sys; sys.path[:0] = sys.argv[1:]; import run; run.load_settings(); import suite_drafts; print(suite_drafts.HOME)'
$forms = & "$env:ProgramFiles\Ledger\python\python.exe" -I -c $code "$env:ProgramFiles\Ledger" "$env:ProgramFiles\Ledger\src"
Assert ("$forms" -eq "$data\data\Central Storage Backups") 'unfinished forms are kept with the books'

Stop-Process -Id (Get-Running 'python\python.exe')[0].ProcessId -Force
Wait-For { Test-Site } 'Ledger comes back after a crash'

# Off-site copy to a folder, then lose everything and recover.
$offsite = 'C:\ledger-offsite'
New-Item -ItemType Directory $offsite | Out-Null
& icacls $offsite /grant '*S-1-5-19:(OI)(CI)M' /Q
$settings = [IO.File]::ReadAllText("$data\settings.env") -replace '(?m)^RESTIC_REPOSITORY=', "RESTIC_REPOSITORY=$offsite" -replace '(?m)^RESTIC_PASSWORD=', 'RESTIC_PASSWORD=a test password'
[IO.File]::WriteAllText("$data\settings.env", $settings)
& $ledger offsite init
Assert ($LASTEXITCODE -eq 0) 'off-site storage is prepared'
Start-ScheduledTask 'Ledger backup'
Wait-For { (Get-ScheduledTask 'Ledger backup').State -eq 'Ready' } 'the nightly backup finishes'
Get-Content "$data\logs\backup.log"
Assert ((Get-ScheduledTaskInfo 'Ledger backup').LastTaskResult -eq 0) 'the nightly backup succeeds'

Disable-ScheduledTask 'Ledger' | Out-Null
Stop-ScheduledTask 'Ledger'
Wait-For { -not (Get-Running 'python\python.exe') } 'Ledger stops'
# Simulate loss without deleting the test books or any local backup.
foreach ($folder in 'data', 'backups') {
    $saved = New-Item -ItemType Directory -Path "$data\saved-$folder"
    Get-ChildItem -LiteralPath "$data\$folder" -Force | Move-Item -Destination $saved.FullName
}
Assert (Test-Path "$data\saved-backups\directory\*.sqlite3") 'the local directory snapshot was preserved'
& $ledger recover-offsite
Assert ($LASTEXITCODE -eq 0) 'the books are recovered from off-site storage'
Enable-ScheduledTask 'Ledger' | Out-Null
Start-ScheduledTask 'Ledger'
Wait-For { Test-Site } 'Ledger starts after recovery'

# Updating keeps the address, the settings and the accounts.
& $setup
Wait-For { Test-Site } 'the site answers after an update'
Assert ([IO.File]::ReadAllText("$data\settings.env") -eq $settings) 'the update keeps the settings'
$link = & $ledger reset-password 'owner@example.com'
Assert ("$link" -match 'https://ledger\.localhost/reset#') 'the account survived recovery and the update'

# Join the folder the other apps share, using files Purchasing Manager wrote. The path has a space, as people's folders do.
$site = 'C:\Site Data'
New-Item -ItemType Directory "$site\outbox" | Out-Null
$refused = $false
try { & $setup -SiteData $site } catch { $refused = "$_" -match 'site\.json' }
Assert $refused 'setup asks for site.json'
Copy-Item "$PSScriptRoot\..\docs\alignment\site.example.json" "$site\site.json"
Copy-Item "$PSScriptRoot\fixtures\purchasing" "$site\outbox\purchasing" -Recurse
# Take away what Windows lets everyone do in a new folder, so only what setup grants counts.
& icacls $site /inheritance:r /grant '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' /Q
& $setup -SiteData $site
Wait-For { Test-Site } 'the site answers after joining the shared folder'
$joined = [IO.File]::ReadAllText("$data\settings.env")
Assert ($joined -match '(?m)^LEDGER_DATA_ROOT=C:\\Site Data\r?$') 'the shared folder is in the settings'
$make = "import sys; sys.path.insert(0, sys.argv[1]); import tenancy; s = tenancy.Store(sys.argv[2], sys.argv[3]); s.create_company(dict(id=1, name='Pat Owner', email='owner@example.com'), 'Prairie Test')"
& "$env:ProgramFiles\Ledger\python\python.exe" -I -c $make "$env:ProgramFiles\Ledger\src" "$data\data" "$data\backups"
Assert ($LASTEXITCODE -eq 0) 'a company is added'
& $ledger connect-purchasing 'Prairie Test'
& $ledger connect-shipping 'Prairie Test'
Assert ($LASTEXITCODE -eq 0) 'the company is connected to the other apps'
Wait-For { Test-Path "$site\outbox\ledger\manifest.json" } 'Ledger reads the shared files and writes its own' 150
& $setup
Wait-For { Test-Site } 'the site answers after another update'
Assert ([IO.File]::ReadAllText("$data\settings.env") -eq $joined) 'the update keeps the shared folder'
Assert ((Get-Content "$data\logs\ledger.log" -Raw) -notmatch 'not shared|Shared files are off') 'sharing has no errors'
Assert ((Get-Content "$data\logs\ledger.log" -Raw) -notmatch 'Traceback') 'the log has no errors'

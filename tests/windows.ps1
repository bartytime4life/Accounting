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

& $setup -Domain 'ledger.localhost'
Wait-For { Test-Site } 'the site answers over HTTPS'
Assert ((Get-Owner (Get-Running 'python\python.exe')[0]) -eq 'LOCAL SERVICE') 'Ledger runs as LOCAL SERVICE'
Assert ((Get-Owner (Get-Running 'caddy.exe')[0]) -eq 'NETWORK SERVICE') 'Caddy runs as NETWORK SERVICE'

$link = & $ledger add-user 'owner@example.com' 'Pat Owner'
Assert ("$link" -match 'https://ledger\.localhost/reset#') 'add-user prints a link'

foreach ($folder in 'data', 'backups', 'settings.env') {
    $names = (Get-Acl "$data\$folder").Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value } | Sort-Object -Unique
    Assert (-not ($names | Where-Object { $_ -notin 'S-1-5-18', 'S-1-5-19', 'S-1-5-32-544' })) "other people and Caddy can't open $folder"
}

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
Remove-Item "$data\data\*", "$data\backups\*" -Recurse -Force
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
Assert ((Get-Content "$data\logs\ledger.log" -Raw) -notmatch 'Traceback') 'the log has no errors'

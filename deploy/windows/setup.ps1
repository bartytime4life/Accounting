# Installs or updates Ledger on Windows. See docs/server-windows.md.
# Keep this file plain ASCII: Windows PowerShell 5.1 misreads anything else.
param([string]$Domain, [string]$SiteData)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Set-StrictMode -Version 2
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$source = (Resolve-Path "$PSScriptRoot\..\..").Path
$program = "$env:ProgramFiles\Ledger"
$new = "$env:ProgramFiles\Ledger.new"
$data = "$env:ProgramData\Ledger"
$tasks = 'Ledger', 'Ledger web', 'Ledger backup'

# Exact versions, each checked against its published checksum.
$downloads = @(
    @{ Name = 'python'; Hash = 'dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5'
       Url = 'https://api.nuget.org/v3-flatcontainer/python/3.13.17/python.3.13.17.nupkg' },
    @{ Name = 'caddy'; Hash = 'ad93112d335ee687100c4c9f11bced16ca590377976b7fe7883882b9e797e472'
       Url = 'https://github.com/caddyserver/caddy/releases/download/v2.11.9/caddy_2.11.9_windows_amd64.zip' },
    @{ Name = 'restic'; Hash = 'bba9061c3dce081701ab353ec8cb73a78be73b71a538aad560f2d1067602b7fe'
       Url = 'https://github.com/restic/restic/releases/download/v0.20.0/restic_0.20.0_windows_amd64.zip' }
)

function Invoke-Checked([string]$Command, [string[]]$Arguments) {
    & $Command @Arguments
    if ($LASTEXITCODE) { throw "$Command failed with code $LASTEXITCODE." }
}

# Windows translates account names, so start from their fixed numbers.
function Get-AccountName([string]$Sid) {
    (New-Object Security.Principal.SecurityIdentifier $Sid).Translate([Security.Principal.NTAccount]).Value
}

$me = New-Object Security.Principal.WindowsPrincipal ([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Open PowerShell with Run as administrator, then run this again.'
}
if (-not [Environment]::Is64BitProcess) { throw 'Ledger needs 64-bit Windows and 64-bit PowerShell.' }

$settings = "$data\settings.env"
if (-not $Domain -and (Test-Path $settings)) {
    $saved = Select-String -Path $settings -Pattern '^LEDGER_URL=https://(.+?)\s*$'
    if ($saved) { $Domain = $saved.Matches[0].Groups[1].Value }
}
if ($Domain -notmatch '^([a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?\.)+[a-zA-Z][a-zA-Z0-9-]*$') {
    throw 'Add your web address without https://, like this: -Domain ledger.yourcompany.com'
}
$Domain = $Domain.ToLower()

# The folder Ledger shares with the other apps. The books stay in $data.
if ($SiteData) {
    if (-not [IO.Path]::IsPathRooted($SiteData) -or -not (Test-Path -LiteralPath "$SiteData\site.json" -PathType Leaf)) {
        throw 'Give -SiteData the full path of the folder the other apps share. It must already hold site.json.'
    }
    $SiteData = (Resolve-Path -LiteralPath $SiteData).ProviderPath.TrimEnd('\')
}

foreach ($listener in @(Get-NetTCPConnection -State Listen -LocalPort 80, 443 -ErrorAction SilentlyContinue)) {
    $owner = Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue
    if ($owner -and $owner.Path -ne "$program\caddy.exe") {
        throw "Port $($listener.LocalPort) is already used by '$($owner.Name)'. Ledger needs ports 80 and 443. If that is 'System', it is usually IIS, the Windows web server."
    }
}

# Get everything ready beside the running copy, so a failed download changes nothing.
Write-Host 'Downloading Python, Caddy and restic...'
$temp = Join-Path $env:TEMP ("ledger-" + [Guid]::NewGuid())
New-Item -ItemType Directory $temp | Out-Null
try {
    foreach ($item in $downloads) {
        $zip = "$temp\$($item.Name).zip"
        Invoke-WebRequest -UseBasicParsing -Uri $item.Url -OutFile $zip
        if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $item.Hash) { throw "The $($item.Name) download is damaged or was changed." }
        Expand-Archive $zip "$temp\$($item.Name)"
    }
    if (Test-Path $new) { Remove-Item $new -Recurse -Force }
    New-Item -ItemType Directory $new | Out-Null
    # Copy rather than move, so the files take on the protection of Program Files.
    Copy-Item "$temp\python\tools" "$new\python" -Recurse
    Copy-Item "$temp\caddy\caddy.exe" "$new\caddy.exe"
    Copy-Item "$temp\restic\restic_*.exe" "$new\restic.exe"
    Copy-Item "$source\src" "$new\src" -Recurse
    Copy-Item "$PSScriptRoot\run.py" "$new\run.py"
    Set-Content "$new\ledger.cmd" "@`"%~dp0python\python.exe`" -I `"%~dp0run.py`" %*" -Encoding ASCII
    Write-Host 'Installing what Ledger needs...'
    Invoke-Checked "$new\python\python.exe" @('-I', '-m', 'pip', 'install', '--quiet', '--no-cache-dir', '--disable-pip-version-check',
        '--no-warn-script-location', '--only-binary', ':all:', '-r', "$source\requirements.txt")
    if ($SiteData) { Invoke-Checked "$new\python\python.exe" @('-I', "$new\run.py", 'check-site', $SiteData) }
} finally {
    Remove-Item $temp -Recurse -Force -ErrorAction SilentlyContinue
}

if (Test-Path "$program\run.py") {
    Write-Host 'Backing up the books before updating...'
    Invoke-Checked "$program\ledger.cmd" @('back-up')
}
foreach ($name in $tasks) {
    if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
        Disable-ScheduledTask -TaskName $name | Out-Null
        Stop-ScheduledTask -TaskName $name
    }
}
# Windows can't replace a program that is still closing.
$deadline = (Get-Date).AddSeconds(30)
while (@(Get-Process | Where-Object { $_.Path -like "$program\*" }).Count) {
    if ((Get-Date) -gt $deadline) { throw 'Ledger is still running. Close any window that is using it, then run this again.' }
    Start-Sleep -Milliseconds 500
}

# Only administrators, Windows and the two service accounts can open the data folder.
# Ledger runs as LOCAL SERVICE. Caddy, which faces the internet, runs as NETWORK SERVICE and can't read the books.
$ledgerUser = '*S-1-5-19'
$webUser = '*S-1-5-20'
foreach ($folder in 'data', 'backups', 'logs', 'cache', 'web') { New-Item -ItemType Directory -Force "$data\$folder" | Out-Null }
Invoke-Checked icacls @($data, '/setowner', '*S-1-5-32-544', '/T', '/Q')
Invoke-Checked icacls @($data, '/inheritance:r', '/grant:r', '*S-1-5-18:(OI)(CI)F', '*S-1-5-32-544:(OI)(CI)F', "${ledgerUser}:RX", "${webUser}:RX", '/Q')
Invoke-Checked icacls @("$data\*", '/reset', '/T', '/Q')
foreach ($folder in 'data', 'backups', 'logs', 'cache') { Invoke-Checked icacls @("$data\$folder", '/grant', "${ledgerUser}:(OI)(CI)M", '/Q') }
Invoke-Checked icacls @("$data\web", '/grant', "${webUser}:(OI)(CI)M", '/Q')

if (Test-Path $settings) {
    $text = [IO.File]::ReadAllText($settings) -replace '(?m)^LEDGER_URL=[^\r\n]*', "LEDGER_URL=https://$Domain"
} else {
    $text = [IO.File]::ReadAllText("$PSScriptRoot\settings.env.example") -replace '(?m)^LEDGER_URL=[^\r\n]*', "LEDGER_URL=https://$Domain"
}
if ($SiteData) {
    # Ledger reads what the other apps share and writes only to its own folder there. It gets no access to their databases.
    New-Item -ItemType Directory -Force "$SiteData\outbox\ledger" | Out-Null
    Invoke-Checked icacls @($SiteData, '/grant', "${ledgerUser}:RX", '/Q')
    Invoke-Checked icacls @("$SiteData\site.json", '/grant', "${ledgerUser}:R", '/Q')
    Invoke-Checked icacls @("$SiteData\outbox", '/grant', "${ledgerUser}:(OI)(CI)RX", '/Q')
    Invoke-Checked icacls @("$SiteData\outbox\ledger", '/grant', "${ledgerUser}:(OI)(CI)M", '/Q')
    $line = "LEDGER_DATA_ROOT=$SiteData"
    if ($text -match '(?m)^LEDGER_DATA_ROOT=') { $text = $text -replace '(?m)^LEDGER_DATA_ROOT=[^\r\n]*', $line.Replace('$', '$$') }
    else { $text = $text.TrimEnd() + "`r`n`r`n# The folder shared with the other apps. See docs/server-windows.md.`r`n$line`r`n" }
}
[IO.File]::WriteAllText($settings, $text)
Invoke-Checked icacls @($settings, '/grant', "${ledgerUser}:R", '/Q')

$web = "$data\web".Replace('\', '/')
[IO.File]::WriteAllText("$data\Caddyfile", @"
{
	admin off
	persist_config off
	skip_install_trust
	storage file_system "$web"
	log {
		output file "$web/caddy.log" {
			roll_size 10MiB
			roll_keep 5
		}
	}
}
$Domain {
	encode zstd gzip
	reverse_proxy 127.0.0.1:8766
}
"@)
Invoke-Checked icacls @("$data\Caddyfile", '/grant', "${webUser}:R", '/Q')

if (Test-Path $program) { Remove-Item $program -Recurse -Force }
Rename-Item $new $program

Get-NetFirewallRule -Name 'Ledger-*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
foreach ($protocol in 'TCP', 'UDP') {
    $ports = if ($protocol -eq 'TCP') { '80', '443' } else { '443' }
    New-NetFirewallRule -Name "Ledger-$protocol" -DisplayName "Ledger web ($protocol)" -Direction Inbound -Action Allow `
        -Protocol $protocol -LocalPort $ports -Program "$program\caddy.exe" | Out-Null
}

# Start with Windows, before anyone signs in. The one-minute trigger does nothing while the
# program runs, and brings it back if it ever stops.
$always = @{
    Trigger = @((New-ScheduledTaskTrigger -AtStartup), (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 1)))
    Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
        -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -Priority 5
    Force = $true
}
$asLedger = New-ScheduledTaskPrincipal -UserId (Get-AccountName 'S-1-5-19') -LogonType ServiceAccount
$asWeb = New-ScheduledTaskPrincipal -UserId (Get-AccountName 'S-1-5-20') -LogonType ServiceAccount
$python = "$program\python\python.exe"
Register-ScheduledTask 'Ledger' @always -Principal $asLedger -Description 'Runs Ledger.' `
    -Action (New-ScheduledTaskAction -Execute $python -Argument "-I `"$program\run.py`" serve") | Out-Null
Register-ScheduledTask 'Ledger web' @always -Principal $asWeb -Description 'Puts Ledger online with HTTPS.' `
    -Action (New-ScheduledTaskAction -Execute "$program\caddy.exe" -Argument "run --config `"$data\Caddyfile`" --adapter caddyfile") | Out-Null
Register-ScheduledTask 'Ledger backup' -Force -Principal $asLedger -Description 'Backs up the books every night.' `
    -Trigger (New-ScheduledTaskTrigger -Daily -At '2:00 AM') `
    -Settings (New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable) `
    -Action (New-ScheduledTaskAction -Execute $python -Argument "-I `"$program\run.py`" nightly") | Out-Null
Start-ScheduledTask 'Ledger'
Start-ScheduledTask 'Ledger web'

$ready = $false
for ($i = 0; $i -lt 60 -and -not $ready; $i++) {
    try { $ready = (Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:8766/healthz' -TimeoutSec 2).StatusCode -eq 200 }
    catch { Start-Sleep -Seconds 1 }
}
if (-not $ready) { throw "Ledger did not start. The reason is in $data\logs\ledger.log." }
Write-Host "Ledger is running. Open https://$Domain"
Write-Host "If the page doesn't load, look in $data\web\caddy.log."
# Server packages were installed in the private server Python above. Skip desktop .venv setup.
& "$PSHOME\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File (Join-Path $source 'Install-Backup.ps1')
if ($LASTEXITCODE) { Write-Warning 'Desktop Central Storage Backup setup failed. Check the error and retry Install.cmd /quiet. Verify Ledger backup separately.' }

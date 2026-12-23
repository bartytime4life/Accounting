# Shared Windows setup. Generated from Business-Central-storage-Backup/companion.
param([switch]$StartBackup)
$ErrorActionPreference = 'Stop'
if ($env:CENTRAL_BACKUP_ON_START -eq '0' -or $env:CI -eq 'true') { return }
$app = 'Accounting'
$hash = 'be583e064f9b2ff727ca1f744386a3926d081a0d529166d077c98c166e7bd3ce'
$taskName = 'Central Storage Backup'
$parent = Split-Path -Parent $PSScriptRoot
$account = [Security.Principal.WindowsIdentity]::GetCurrent()
$mutex = [Threading.Mutex]::new($false, 'Local\BusinessCentralStorageSetup-' + $account.User.Value)
$held = $false
try {
    try { $held = $mutex.WaitOne(90000) } catch [Threading.AbandonedMutexException] { $held = $true }
    if (-not $held) { throw 'Another backup setup is still busy. Retry Install.cmd.' }

    $task = Get-ScheduledTask -TaskName $taskName -TaskPath '\' -ErrorAction SilentlyContinue
    if ($task) {
        $action = $task.Actions[0]
        $target = $action.WorkingDirectory
        $owner = $task.Principal.UserId
        if ($owner -ne $account.User.Value) {
            $owner = ([Security.Principal.NTAccount]::new($owner)).Translate([Security.Principal.SecurityIdentifier]).Value
        }
        if ($owner -ne $account.User.Value -or $task.Actions.Count -ne 1 -or -not $target -or
            [IO.Path]::GetFileName($action.Execute) -ne 'python.exe' -or
            $action.Arguments -ne ('"' + [IO.Path]::Combine($target,'live.py') + '" run')) {
            throw 'Another Windows task has the backup task name. It was left unchanged.'
        }
        if (-not $task.Settings.Enabled) { throw 'Central Storage Backup is disabled. Its settings were left unchanged.' }
    } else {
        $found = @('Central-storage-backup','Business-Central-storage-Backup','Business-Central-storage-Backup-main') |
            ForEach-Object { Join-Path $parent $_ } | Where-Object { Test-Path -LiteralPath $_ }
        if (@($found).Count -gt 1) { throw 'Multiple backup folders found. Run Install.cmd in the preferred backup folder.' }
        $target = if ($found) { $found } else { Join-Path $parent 'Business-Central-storage-Backup' }
    }

    if (-not (Test-Path -LiteralPath $target)) {
        if ((Split-Path -Parent $target) -ne $parent) { throw 'The registered backup folder is unavailable. Restore it or run Central Storage Backup setup.' }
        $bundle = Join-Path $PSScriptRoot 'CentralStorage.zip'
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $actual = [BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($bundle))).Replace('-','') }
        finally { $sha.Dispose() }
        if ($actual -ne $hash) {
            throw 'The bundled backup app did not pass its checksum. Reinstall from the repository.'
        }
        $stage = Join-Path $parent ('CentralSetup-' + [guid]::NewGuid())
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory($bundle, $stage)
        [IO.Directory]::Move($stage, $target)
        Write-Host "Installed Central Storage Backup in $target"
    }
    foreach ($file in 'Schedule.ps1','live.py','Central.pyw','backup.py','Launch.cmd') {
        if (-not (Test-Path -LiteralPath (Join-Path $target $file) -PathType Leaf)) {
            throw "Incomplete backup app at $target. No files were overwritten."
        }
    }
    $python = if ($task -and (Test-Path -LiteralPath $action.Execute -PathType Leaf)) {
        $action.Execute
    } else {
        (Get-Command python.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    }
    $live = Join-Path $target 'live.py'
    if (Select-String -LiteralPath $live -SimpleMatch 'def register_project(' -Quiet) {
        & $python $live register $app $PSScriptRoot
        if ($LASTEXITCODE) { throw 'Could not register this project with Central Storage Backup.' }
    } elseif ((Split-Path -Parent $target) -ne $parent) {
        throw 'Update Central Storage Backup to support apps in other folders.'
    }
    if (-not $task -or -not (Test-Path -LiteralPath $action.Execute -PathType Leaf)) {
        & "$PSHOME\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File (Join-Path $target 'Schedule.ps1')
        if ($LASTEXITCODE) { throw 'Central Storage setup needs attention. Check Python 3.13+ with Tk and run Install.cmd again.' }
    }
    if ($StartBackup) { Start-ScheduledTask -TaskName $taskName -TaskPath '\' }
    Write-Host "Central Storage Backup ready at $target"
} finally {
    if ($held) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}

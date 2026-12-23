# Shared by Central Storage and its Windows companion installers. Windows PowerShell 5.1.
function Test-CentralPython {
    param([string]$Executable)
    if (-not $Executable -or -not [IO.File]::Exists($Executable) -or
        $Executable -like '*\Microsoft\WindowsApps\*') { return }
    # -I isolates imports from the current directory, user site and PYTHONPATH.
    # An import alone cannot detect missing Tcl or Tk resources.
    $probe = "import sys,os,base64; sys.exit(1) if sys.version_info < (3,13) or sys.version_info.releaselevel != 'final' else None; import sqlite3,tkinter; w=tkinter.Tk(); w.withdraw(); w.update_idletasks(); w.destroy(); print(base64.b64encode(sys.executable.encode('utf-8')).decode())"
    try {
        $result = & $Executable -I -B -c $probe 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $result) { return }
        $resolved = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($result))
        if ([IO.Path]::GetFileName($resolved) -eq 'python.exe' -and
            [IO.File]::Exists((Join-Path (Split-Path -Parent $resolved) 'pythonw.exe'))) { return $resolved }
    } catch { return }
}

function Get-CentralPythonCandidates {
    foreach ($cmd in Get-Command python.exe,python3.exe -All -CommandType Application -ErrorAction SilentlyContinue) {
        $cmd.Source
    }
    foreach ($key in 'HKCU:\Software\Python\PythonCore','HKLM:\Software\Python\PythonCore','HKLM:\Software\WOW6432Node\Python\PythonCore') {
        foreach ($entry in Get-ChildItem -LiteralPath $key -ErrorAction SilentlyContinue | Sort-Object PSChildName -Descending) {
            $install = Get-Item -LiteralPath (Join-Path $entry.PSPath 'InstallPath') -ErrorAction SilentlyContinue
            if ($install -and $install.GetValue('')) { Join-Path $install.GetValue('') 'python.exe' }
        }
    }
    foreach ($parent in "$env:LOCALAPPDATA\Python","$env:LOCALAPPDATA\Programs\Python","$env:ProgramFiles") {
        foreach ($dir in Get-ChildItem -Directory -LiteralPath $parent -Filter 'Python*' -ErrorAction SilentlyContinue) {
            Join-Path $dir.FullName 'python.exe'
        }
    }
}

function Install-CentralPythonRuntime {
    param([string]$Root)
    # Full CPython distributions from https://www.python.org/ftp/python/index-windows.json
    $version = '3.14.11'
    $hashes = @{
        amd64 = '3cc72b5a42e613a1927f9fcf8c595760164fb488ec86db37bda4d6c6f0e75d6e'
        arm64 = '4aebca86f3c049fbea42fc3b22991b5e8db01e6f9ec705e9d7b1253c649039af'
        win32 = '5119eea8fb723aea86d537e346a30d7b8819454ccc3ebc16fd013f5cafffae55'
    }
    $cpu = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
    $arch = switch ($cpu) {
        'AMD64' { 'amd64' }
        'ARM64' { 'arm64' }
        'x86' { 'win32' }
        default { throw "Unsupported Windows architecture $cpu." }
    }
    $package = "python-$version-$arch"
    $url = "https://www.python.org/ftp/python/$version/$package.zip"
    $stage = Join-Path $Root ('install-' + [guid]::NewGuid())
    $dest = Join-Path $Root $package
    if (Test-Path -LiteralPath $dest) { $dest += '-' + [guid]::NewGuid() }
    [IO.Directory]::CreateDirectory($stage) | Out-Null
    $zip = Join-Path $stage 'python.zip'
    $runtime = Join-Path $stage 'runtime'
    try {
        Write-Host "Downloading Python $version with Tk from python.org for this Windows account..."
        $ProgressPreference = 'SilentlyContinue'
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $url -UseBasicParsing -OutFile $zip -TimeoutSec 240 -ErrorAction Stop
        $sha = [Security.Cryptography.SHA256]::Create()
        $stream = [IO.File]::OpenRead($zip)
        try {
            $actual = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','')
            if ($actual -ne $hashes[$arch]) { throw 'Python download checksum mismatch. Nothing was installed.' }
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            [IO.Compression.ZipFile]::ExtractToDirectory($zip, $runtime)
        } finally { $stream.Dispose(); $sha.Dispose() }
        if (-not (Test-CentralPython (Join-Path $runtime 'python.exe'))) {
            throw 'The downloaded Python failed its Tk or SQLite check.'
        }
        [IO.Directory]::Move($runtime, $dest)
        $ready = Test-CentralPython (Join-Path $dest 'python.exe')
        if (-not $ready) { throw 'The installed Python could not start. Rerun Install.cmd.' }
        Write-Host "Verified Python with Tk at $ready"
        return $ready
    } finally {
        # Only the unique staging directory allocated above, never an existing runtime.
        $expectedParent = [IO.Path]::GetFullPath($Root).TrimEnd('\')
        if ((Split-Path -Parent $stage) -eq $expectedParent -and (Split-Path -Leaf $stage) -match '^install-[0-9a-f-]{36}$') {
            Remove-Item -LiteralPath $stage -Force -Recurse -ErrorAction SilentlyContinue
        }
    }
}

function Resolve-CentralPython {
    param([string]$Preferred)
    $root = Join-Path $env:LOCALAPPDATA 'Business Central Storage Backup\Runtime'
    $account = [Security.Principal.WindowsIdentity]::GetCurrent()
    $mutex = [Threading.Mutex]::new($false, 'Local\CentralStoragePython-' + $account.User.Value)
    $held = $false
    try {
        try { $held = $mutex.WaitOne(330000) } catch [Threading.AbandonedMutexException] { $held = $true }
        if (-not $held) { throw 'Another Python installation is busy. Retry Install.cmd.' }
        if ($Preferred) {
            $ready = Test-CentralPython $Preferred
            if ($ready) { return $ready }
        }
        foreach ($dir in Get-ChildItem -LiteralPath $root -Directory -Filter 'python-*' -ErrorAction SilentlyContinue) {
            $ready = Test-CentralPython (Join-Path $dir.FullName 'python.exe')
            if ($ready) { return $ready }
        }
        foreach ($candidate in Get-CentralPythonCandidates | Select-Object -Unique) {
            $ready = Test-CentralPython $candidate
            if ($ready) { return $ready }
        }
        return Install-CentralPythonRuntime $root
    } finally {
        if ($held) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}

if ($MyInvocation.InvocationName -ne '.') {
    $ErrorActionPreference = 'Stop'
    $python = Resolve-CentralPython
    $gui = Join-Path (Split-Path -Parent $python) 'pythonw.exe'
    Start-Process -FilePath $gui -WorkingDirectory $PSScriptRoot -ArgumentList ('"' + (Join-Path $PSScriptRoot 'Central.pyw') + '"')
}

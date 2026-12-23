# Shared Windows Node.js setup. Dot-source for Resolve-CentralNode or pass a script to run.
function Test-CentralNode {
    param([string]$Executable)
    if (-not $Executable -or -not [IO.File]::Exists($Executable) -or
        $Executable -like '*\Microsoft\WindowsApps\*') { return $false }
    try {
        $version = & $Executable --version 2>$null
        if ($LASTEXITCODE -ne 0 -or $version -notmatch '^v(\d+)\.\d+\.\d+$' -or [int]$Matches[1] -lt 24) {
            return $false
        }
        # These servers need Node's built-in SQLite support.
        & $Executable --no-warnings -e "const db = new (require('node:sqlite').DatabaseSync)(':memory:'); db.close()" 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

function Get-CentralNodeCandidates {
    foreach ($cmd in Get-Command node.exe -CommandType Application -All -ErrorAction SilentlyContinue) {
        $cmd.Source
    }
    foreach ($dir in $env:ProgramW6432, $env:ProgramFiles, "$env:LOCALAPPDATA\Programs") {
        if ($dir) { Join-Path $dir 'nodejs\node.exe' }
    }
    foreach ($key in 'HKCU:\Software\Node.js', 'HKLM:\Software\Node.js') {
        $entry = Get-Item -LiteralPath $key -ErrorAction SilentlyContinue
        if ($entry -and $entry.GetValue('InstallPath')) { Join-Path $entry.GetValue('InstallPath') 'node.exe' }
    }
}

function Get-CentralNodePackage {
    param([string]$Url, [string]$File)
    $ProgressPreference = 'SilentlyContinue'
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $File -TimeoutSec 240 -ErrorAction Stop
}

function Install-CentralNodeRuntime {
    param([string]$Root)
    # https://nodejs.org/dist/v24.24.0/SHASUMS256.txt
    $version = 'v24.24.0'
    $hashes = @{
        x64 = '97cde0e6f2bfc44422cdb37ea507ca06f257b8bd70852ee532d44684e46561fc'
        arm64 = 'e182bd1026a6811c5ef22d8380dcc0bbb78006f752ee911f830f9b418e0da22f'
    }
    $cpu = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
    $arch = switch ($cpu) {
        'AMD64' { 'x64' }
        'ARM64' { 'arm64' }
        default { throw "Automatic Node.js setup requires x64 or ARM64 Windows. Found $cpu." }
    }
    $package = "node-$version-win-$arch"
    $stage = Join-Path $Root ('stage-' + [guid]::NewGuid().ToString('N').Substring(0,12))
    $dest = Join-Path $Root $package
    if (Test-Path -LiteralPath $dest) { $dest += '-' + [guid]::NewGuid().ToString('N').Substring(0,12) }
    [IO.Directory]::CreateDirectory($Root) | Out-Null
    New-Item -ItemType Directory -Path $stage -ErrorAction Stop | Out-Null
    try {
        Write-Host "Downloading Node.js $version and npm from nodejs.org for this Windows account..."
        $zip = Join-Path $stage 'node.zip'
        Get-CentralNodePackage "https://nodejs.org/dist/$version/$package.zip" $zip
        $stream = [IO.File]::OpenRead($zip)
        $sha = [Security.Cryptography.SHA256]::Create()
        try {
            $actual = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','')
            if ($actual -ne $hashes[$arch]) { throw 'Node.js download checksum mismatch. Nothing was installed.' }
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            [IO.Compression.ZipFile]::ExtractToDirectory($zip, $stage)
        } finally { $stream.Dispose(); $sha.Dispose() }
        $runtime = Join-Path $stage $package
        if (-not (Test-CentralNode (Join-Path $runtime 'node.exe')) -or
            -not [IO.File]::Exists((Join-Path $runtime 'node_modules\npm\bin\npm-cli.js'))) {
            throw 'Downloaded Node.js failed the version, SQLite or npm check.'
        }
        [IO.Directory]::Move($runtime, $dest)
        $ready = Join-Path $dest 'node.exe'
        if (-not (Test-CentralNode $ready)) { throw 'Node.js failed to start. Retry Install.cmd.' }
        Write-Host "Verified Node.js at $ready"
        return $ready
    } finally {
        $actualPath = (Resolve-Path -LiteralPath $stage).Path
        if ((Split-Path -Parent $actualPath) -eq [IO.Path]::GetFullPath($Root).TrimEnd('\') -and
            (Split-Path -Leaf $actualPath) -match '^stage-[0-9a-f]{12}$' -and
            -not (Get-Item -LiteralPath $actualPath).LinkType) {
            Remove-Item -LiteralPath $actualPath -Recurse -Force
        }
    }
}

function Resolve-CentralNode {
    $root = Join-Path $env:LOCALAPPDATA 'CentralStorage\Node'
    $account = [Security.Principal.WindowsIdentity]::GetCurrent()
    $mutex = [Threading.Mutex]::new($false, 'Local\CentralStorageNode-' + $account.User.Value)
    $held = $false
    try {
        try { $held = $mutex.WaitOne(330000) } catch [Threading.AbandonedMutexException] { $held = $true }
        if (-not $held) { throw 'Another Node.js installation is busy. Retry Install.cmd.' }
        foreach ($candidate in Get-CentralNodeCandidates | Select-Object -Unique) {
            if (Test-CentralNode $candidate) { return $candidate }
        }
        foreach ($dir in Get-ChildItem -LiteralPath $root -Directory -Filter 'node-v*' -ErrorAction SilentlyContinue) {
            $candidate = Join-Path $dir.FullName 'node.exe'
            if (Test-CentralNode $candidate) { return $candidate }
        }
        return Install-CentralNodeRuntime $root
    } finally {
        if ($held) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}

if ($MyInvocation.InvocationName -ne '.') {
    $ErrorActionPreference = 'Stop'
    $node = Resolve-CentralNode
    $bin = Split-Path -Parent $node
    $env:Path = $bin + ';' + $env:Path
    if (-not $args.Count) { Write-Host "Node.js ready at $node"; exit 0 }
    if ($args[0] -eq 'npm') {
        $npm = Join-Path $bin 'node_modules\npm\bin\npm-cli.js'
        if (-not [IO.File]::Exists($npm)) { throw "npm is unavailable beside $node" }
        $args[0] = $npm
    }
    & $node @args
    exit $LASTEXITCODE
}

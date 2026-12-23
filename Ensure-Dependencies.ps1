param([switch]$Launch, [switch]$Online)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Ensure-Python.ps1')
$venv = Join-Path $PSScriptRoot '.venv'
$python = Join-Path $venv 'Scripts\python.exe'
$requirements = Join-Path $PSScriptRoot 'requirements.txt'
$mutex = [Threading.Mutex]::new($false, 'Local\LedgerPackageSetup-' + [Security.Principal.WindowsIdentity]::GetCurrent().User.Value)
$held = $false
try {
    try { $held = $mutex.WaitOne(600000) } catch [Threading.AbandonedMutexException] { $held = $true }
    if (!$held) { throw 'Another Ledger setup is still running. Please retry.' }
    if (!(Test-Path -LiteralPath $requirements -PathType Leaf)) { throw 'Missing requirements.txt. Extract the complete Accounting app.' }
    if (!(Test-Path -LiteralPath $python -PathType Leaf)) {
        if ((Test-Path -LiteralPath $venv) -and !(Test-Path -LiteralPath "$venv\pyvenv.cfg")) {
            throw 'Existing .venv is not a Python environment. It was left unchanged.'
        }
        $base = Resolve-CentralPython
        & $base -I -m venv $venv
        if ($LASTEXITCODE) { throw 'Could not create the Ledger Python environment.' }
    }
    & $python -I -c "import sys,sqlite3; sys.exit(int(sys.prefix == sys.base_prefix or sys.version_info < (3,11)))"
    if ($LASTEXITCODE) { throw 'Ledger needs a working Python 3.11+ virtual environment in .venv.' }
    if (!(Test-Path -LiteralPath "$venv\Lib\site-packages\pip\__main__.py")) {
        & $python -I -m ensurepip
        if ($LASTEXITCODE) { throw 'Could not install pip for Ledger.' }
    }
    # pip checks the version ranges and transitive dependencies without upgrading satisfied packages.
    & $python -I -m pip install --disable-pip-version-check --no-input --quiet --only-binary=:all: -r $requirements
    if ($LASTEXITCODE) { throw 'Could not install Ledger packages. Check internet access and retry Install.cmd.' }
    & $python -I -c "from reportlab.pdfgen.canvas import Canvas; from waitress import create_server; from PIL import Image; import charset_normalizer"
    if ($LASTEXITCODE) { throw 'Ledger package verification failed. Check the .venv installation.' }
} finally {
    if ($held) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
if ($Launch -or $Online) {
    $entry = if ($Online) { 'src\online.py' } else { 'src\app.py' }
    $options = @(if ($Online) { '--open' })
    & $python (Join-Path $PSScriptRoot $entry) @options
    exit $LASTEXITCODE
}

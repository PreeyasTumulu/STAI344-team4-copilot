# One-command dev setup for Windows (COP-73). Run from anywhere:
#   powershell -ExecutionPolicy Bypass -File scripts\dev_setup.ps1
# Creates .venv in the repo root (if missing), installs requirements.txt, copies .env.example to
# .env (if missing) and runs the unit tests, the same ones CI runs.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    # Find Python 3.10+: the py launcher first, then python on PATH
    $Py = $null
    foreach ($cand in @(@("py", "-3"), @("python"))) {
        $rest = @($cand | Select-Object -Skip 1)
        if (Get-Command $cand[0] -ErrorAction SilentlyContinue) {
            & $cand[0] @rest -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
            if ($LASTEXITCODE -eq 0) { $Py = $cand; break }
        }
    }
    if (-not $Py) { throw "Python 3.10 or newer not found. Install it from https://www.python.org/downloads/" }

    Write-Host "Creating .venv with $($Py -join ' ')"
    $rest = @($Py | Select-Object -Skip 1)
    & $Py[0] @rest -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create .venv" }
}

$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
& $VenvPy -m pip install --upgrade pip --quiet
& $VenvPy -m pip install -r requirements.txt --quiet
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env"; Write-Host "Created .env from .env.example" }

& $VenvPy -m pytest evals/ -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }

Write-Host ""
Write-Host "Done. Activate the venv with:  .venv\Scripts\Activate.ps1"
Write-Host "Run the app with:               streamlit run app/main.py"

# One-command setup for Bicholia on Windows (COP-118):
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
# Checks Python and Ollama, creates .venv, installs requirements, pulls the two models, seeds the
# demo workspace into data\demo and prints the run command. Safe to run again.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

$Py = $null
foreach ($cand in @(@("py", "-3.11"), @("py", "-3"), @("python"))) {
    $rest = @($cand | Select-Object -Skip 1)
    if (Get-Command $cand[0] -ErrorAction SilentlyContinue) {
        & $cand[0] @rest -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) { $Py = $cand; break }
    }
}
if (-not $Py) { throw "Python 3.10 or newer (3.11 recommended) not found: https://www.python.org/downloads/" }
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { throw "Ollama not found: https://ollama.com/download (install it, start it, run this again)" }
ollama list *> $null
if ($LASTEXITCODE -ne 0) { throw "Ollama is installed but not running. Start the Ollama app, then run this again." }

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    $rest = @($Py | Select-Object -Skip 1)
    & $Py[0] @rest -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create .venv" }
}
$VenvPy = ".venv\Scripts\python.exe"
& $VenvPy -m pip install --upgrade pip --quiet
& $VenvPy -m pip install -r requirements.txt --quiet
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }

foreach ($m in @("qwen2.5:7b", "nomic-embed-text")) {
    ollama pull $m
    if ($LASTEXITCODE -ne 0) { throw "ollama pull $m failed" }
}

if (Test-Path "data\demo\bicholia.db") {
    Write-Host "Demo data already in data\demo, leaving it as it is."
} else {
    & $VenvPy scripts\seed_demo.py
    if ($LASTEXITCODE -ne 0) { throw "Seeding the demo data failed" }
}

Write-Host ""
Write-Host "Ready. Start Bicholia with:"
Write-Host '  $env:BICHOLIA_DATA_DIR="data\demo"; .venv\Scripts\streamlit run app\main.py'

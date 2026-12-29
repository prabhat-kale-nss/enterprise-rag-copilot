# First-time setup. Add -WithJudge to download the larger model that is needed only for RAGAS scoring.
param([switch]$WithJudge)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) { py -3.13 -m venv .venv; if ($LASTEXITCODE) { python -m venv .venv } }
.\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -q -r requirements-dev.txt
if ($LASTEXITCODE) { throw "Installing the packages failed." }
$extra = @(); if ($WithJudge) { $extra = @("--with-judge") }
.\.venv\Scripts\python.exe -m scripts.setup_runtime @extra
exit $LASTEXITCODE
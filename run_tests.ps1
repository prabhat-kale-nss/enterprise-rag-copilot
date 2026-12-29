# Quick checks. Add -Full for the full evaluation, attacks, RAGAS and report (needs setup.ps1 -WithJudge).
param([switch]$Full)
Set-Location $PSScriptRoot
$extra = @(); if ($Full) { $extra = @("--full") }
.\.venv\Scripts\python.exe -m evaluation.run_all @extra
exit $LASTEXITCODE
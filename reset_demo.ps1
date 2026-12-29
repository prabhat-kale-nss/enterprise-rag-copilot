# Returns the application to its first-start state. Stop start.ps1 first.
# Old records are moved to runtime\state-backup-<time>, not deleted.
Set-Location $PSScriptRoot
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "The application is still running. Press Ctrl+C in its window first."; exit 1
}
if (Test-Path runtime\state) {
    $backup = "state-backup-" + (Get-Date -Format "yyyyMMdd-HHmmss")
    Rename-Item runtime\state $backup
    Write-Host "Old records were kept in runtime\$backup"
}
Write-Host "Done. The next start loads the original documents again."
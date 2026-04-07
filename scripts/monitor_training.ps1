# PowerShell script to monitor training progress
# Usage: .\monitor_training.ps1

$LogDir = "logs\ppo_improved\training"
$LatestLog = Get-ChildItem -Path $LogDir -Filter "training_*.log" | Sort-Object LastWriteTime -Descending | Select-Object -First 1

if ($LatestLog) {
    Write-Host "Monitoring: $($LatestLog.FullName)" -ForegroundColor Green
    Write-Host "Press Ctrl+C to stop monitoring" -ForegroundColor Yellow
    Write-Host ""
    
    Get-Content -Path $LatestLog.FullName -Wait -Tail 20
} else {
    Write-Host "No log file found in $LogDir" -ForegroundColor Red
    Write-Host "Make sure training has started." -ForegroundColor Yellow
}


# Launch TensorBoard for PPO Crisis-Aware Training
# 
# Usage: .\launch_tensorboard.ps1
# Or: .\launch_tensorboard.ps1 -Port 6006

param(
    [int]$Port = 6006
)

$logDir = "logs/ppo_crisis_aware/tensorboard"

Write-Host "=" -NoNewline
Write-Host ("=" * 69)
Write-Host "LAUNCHING TENSORBOARD"
Write-Host "=" -NoNewline
Write-Host ("=" * 69)
Write-Host ""
Write-Host "Log directory: $logDir"
Write-Host "Port: $Port"
Write-Host ""
Write-Host "TensorBoard will open in your default browser at:"
Write-Host "  http://localhost:$Port"
Write-Host ""
Write-Host "Press Ctrl+C to stop TensorBoard"
Write-Host ""

# Check if log directory exists
if (-not (Test-Path $logDir)) {
    Write-Host "WARNING: Log directory not found: $logDir" -ForegroundColor Yellow
    Write-Host "Make sure training has been run at least once." -ForegroundColor Yellow
    Write-Host ""
}

# Launch TensorBoard
tensorboard --logdir=$logDir --port=$Port


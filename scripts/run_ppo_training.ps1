# PowerShell script to run PPO training with log redirection
# This prevents terminal memory issues by writing logs to file

$LogDir = "logs/ppo/training"
$LogFile = "$LogDir/training_$(Get-Date -Format 'yyyyMMdd_HHmmss').log"

# Create log directory
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

Write-Host "Starting PPO training..."
Write-Host "Logs will be written to: $LogFile"
Write-Host "Press Ctrl+C to stop (logs will be preserved)"
Write-Host ""

# Run training with output redirection
python train_sac_agent.py *> $LogFile

Write-Host ""
Write-Host "Training completed. Check logs at: $LogFile"


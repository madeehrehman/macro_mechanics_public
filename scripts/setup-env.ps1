# PowerShell script to help set up .env file
# This script checks for .env and helps create it if missing

Write-Host "=== dabuntu Environment Setup ===" -ForegroundColor Cyan
Write-Host ""

$envFile = ".env"
$envExample = ".env.example"

# Check if .env already exists
if (Test-Path $envFile) {
    Write-Host "✓ .env file already exists" -ForegroundColor Green
    Write-Host ""
    Write-Host "Current .env file location: $(Resolve-Path $envFile)" -ForegroundColor Yellow
    $response = Read-Host "Do you want to regenerate it? (y/N)"
    if ($response -ne "y" -and $response -ne "Y") {
        Write-Host "Keeping existing .env file. Exiting." -ForegroundColor Yellow
        exit 0
    }
    # Backup existing .env
    $backupFile = ".env.backup.$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    Copy-Item $envFile $backupFile
    Write-Host "✓ Backed up existing .env to $backupFile" -ForegroundColor Green
}

# Check if .env.example exists
if (-not (Test-Path $envExample)) {
    Write-Host "ERROR: .env.example file not found!" -ForegroundColor Red
    Write-Host "Please ensure .env.example exists in the project root." -ForegroundColor Yellow
    exit 1
}

# Copy .env.example to .env
Copy-Item $envExample $envFile
Write-Host "✓ Created .env from .env.example" -ForegroundColor Green
Write-Host ""

# Guide user through required variables
Write-Host "=== Required Configuration ===" -ForegroundColor Cyan
Write-Host ""
Write-Host "Please edit .env and set the following REQUIRED variables:" -ForegroundColor Yellow
Write-Host ""

Write-Host "1. DATABASE_MARKETDATA_URL" -ForegroundColor White
Write-Host "   Format: postgresql://username:password@host:5432/database" -ForegroundColor Gray
Write-Host ""

Write-Host "2. JWT_SECRET_KEY" -ForegroundColor White
Write-Host "   Generate one with:" -ForegroundColor Gray
Write-Host "   python -c `"import secrets; print(secrets.token_urlsafe(32))`"" -ForegroundColor Gray
Write-Host ""

Write-Host "3. ALLOWED_ORIGINS" -ForegroundColor White
Write-Host "   Set to: https://www.asanee.ai,https://asanee.ai" -ForegroundColor Gray
Write-Host ""

Write-Host "4. EMAIL_* settings (for email verification)" -ForegroundColor White
Write-Host "   Configure SMTP settings for sending emails" -ForegroundColor Gray
Write-Host ""

Write-Host "Opening .env file in notepad..." -ForegroundColor Yellow
Start-Process notepad $envFile

Write-Host ""
Write-Host "After saving .env, you can start services with:" -ForegroundColor Cyan
Write-Host "  .\start-production.ps1" -ForegroundColor White
Write-Host ""
Write-Host "Or manually:" -ForegroundColor Cyan
Write-Host "  docker-compose up -d --build" -ForegroundColor White
Write-Host ""


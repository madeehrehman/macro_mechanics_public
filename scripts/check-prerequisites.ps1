# PowerShell script to check prerequisites before deployment

Write-Host "=== Checking Prerequisites ===" -ForegroundColor Cyan
Write-Host ""

$allGood = $true

# Check Docker
Write-Host "Checking Docker..." -ForegroundColor Yellow
$dockerCheck = $false
try {
    $dockerOutput = & docker --version 2>&1
    if ($LASTEXITCODE -eq 0 -or $?) {
        Write-Host "[OK] Docker installed: $dockerOutput" -ForegroundColor Green
        $dockerCheck = $true
    }
} catch {
    # Docker not in PATH
}

if (-not $dockerCheck) {
    Write-Host "[X] Docker is not installed or not in PATH" -ForegroundColor Red
    Write-Host "  Download from: https://www.docker.com/products/docker-desktop" -ForegroundColor Yellow
    $allGood = $false
} else {
    # Check if Docker daemon is running
    try {
        $null = & docker info 2>&1
        if ($LASTEXITCODE -eq 0 -or $?) {
            Write-Host "[OK] Docker Desktop is running" -ForegroundColor Green
        } else {
            Write-Host "[X] Docker Desktop is NOT running" -ForegroundColor Red
            Write-Host "  Please start Docker Desktop and try again." -ForegroundColor Yellow
            $allGood = $false
        }
    } catch {
        Write-Host "[X] Docker Desktop is NOT running" -ForegroundColor Red
        Write-Host "  Please start Docker Desktop and try again." -ForegroundColor Yellow
        $allGood = $false
    }
}

Write-Host ""

# Check docker-compose
Write-Host "Checking docker-compose..." -ForegroundColor Yellow
$composeCheck = $false
try {
    $composeOutput = & docker-compose --version 2>&1
    if ($LASTEXITCODE -eq 0 -or $?) {
        Write-Host "[OK] docker-compose available: $composeOutput" -ForegroundColor Green
        $composeCheck = $true
    }
} catch {
    # docker-compose not found
}

if (-not $composeCheck) {
    Write-Host "[X] docker-compose not found" -ForegroundColor Red
    $allGood = $false
}

Write-Host ""

# Check .env file
Write-Host "Checking .env file..." -ForegroundColor Yellow
if (Test-Path ".env") {
    Write-Host "[OK] .env file exists" -ForegroundColor Green
    
    # Simple check for required variables
    $envContent = Get-Content ".env" -Raw
    $requiredVars = @("DATABASE_MARKETDATA_URL", "JWT_SECRET_KEY", "ALLOWED_ORIGINS")
    
    $missingVars = @()
    foreach ($var in $requiredVars) {
        if ($envContent -notmatch "$var\s*=") {
            $missingVars += $var
        }
    }
    
    if ($missingVars.Count -eq 0) {
        Write-Host "[OK] Required environment variables found in .env" -ForegroundColor Green
        Write-Host "  (Please verify values are correct, not placeholders)" -ForegroundColor Gray
    } else {
        Write-Host "[WARN] Some required variables may be missing:" -ForegroundColor Yellow
        foreach ($var in $missingVars) {
            Write-Host "  - $var" -ForegroundColor Yellow
        }
        Write-Host "  Run: .\setup-env.ps1" -ForegroundColor Yellow
    }
} else {
    Write-Host "[X] .env file not found" -ForegroundColor Red
    Write-Host "  Run: .\setup-env.ps1" -ForegroundColor Yellow
    $allGood = $false
}

Write-Host ""

# Check Cloudflare Tunnel (optional)
Write-Host "Checking Cloudflare Tunnel..." -ForegroundColor Yellow
$tunnelCheck = $false
try {
    $tunnelOutput = & cloudflared --version 2>&1
    if ($LASTEXITCODE -eq 0 -or $?) {
        Write-Host "[OK] Cloudflare Tunnel installed: $tunnelOutput" -ForegroundColor Green
        $tunnelCheck = $true
    }
} catch {
    # Tunnel not found
}

if (-not $tunnelCheck) {
    Write-Host "[WARN] Cloudflare Tunnel not found (optional for local testing)" -ForegroundColor Yellow
    Write-Host "  Download from: https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/install-and-setup/installation" -ForegroundColor Gray
}

Write-Host ""

# Summary
Write-Host "=== Summary ===" -ForegroundColor Cyan
if ($allGood) {
    Write-Host "[OK] All prerequisites met! You can proceed with deployment." -ForegroundColor Green
    Write-Host ""
    Write-Host "Next steps:" -ForegroundColor Cyan
    Write-Host "  1. Ensure .env is properly configured" -ForegroundColor White
    Write-Host "  2. Run: .\start-production.ps1" -ForegroundColor White
} else {
    Write-Host "[X] Some prerequisites are missing. Please fix the issues above." -ForegroundColor Red
    Write-Host ""
    Write-Host "Quick fixes:" -ForegroundColor Cyan
    Write-Host "  - Start Docker Desktop" -ForegroundColor White
    Write-Host "  - Run: .\setup-env.ps1" -ForegroundColor White
}

Write-Host ""

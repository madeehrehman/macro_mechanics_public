# Rebuild frontend without cache
Write-Host "🛑 Stopping frontend container..." -ForegroundColor Yellow
docker-compose stop frontend

Write-Host "🗑️  Removing frontend container..." -ForegroundColor Yellow
docker-compose rm -f frontend

Write-Host "🔨 Building frontend without cache..." -ForegroundColor Green
docker-compose build --no-cache frontend

Write-Host "🚀 Starting frontend..." -ForegroundColor Blue
docker-compose up -d frontend

Write-Host "✅ Frontend rebuilt! Check logs with: docker-compose logs -f frontend" -ForegroundColor Green


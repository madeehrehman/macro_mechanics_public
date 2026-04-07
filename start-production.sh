#!/bin/bash
# Bash script to start production services (Linux/Mac)
# Run this after configuring .env and Cloudflare Tunnel

echo "Starting dabuntu Production Services..."

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo "ERROR: Docker is not running. Please start Docker."
    exit 1
fi

# Check if .env file exists
if [ ! -f .env ]; then
    echo "ERROR: .env file not found. Please copy .env.example to .env and configure it."
    exit 1
fi

# Start Docker services
echo ""
echo "Building and starting Docker containers..."
docker-compose up -d --build

if [ $? -eq 0 ]; then
    echo ""
    echo "✓ Docker services started successfully!"
    
    # Wait a moment for services to start
    sleep 5
    
    # Check service health
    echo ""
    echo "Checking service health..."
    
    if curl -f http://localhost:8000/health > /dev/null 2>&1; then
        echo "✓ Backend API is healthy"
    else
        echo "⚠ Backend API health check failed (may still be starting)"
    fi
    
    if curl -f http://localhost:3000 > /dev/null 2>&1; then
        echo "✓ Frontend is responding"
    else
        echo "⚠ Frontend health check failed (may still be starting)"
    fi
    
    echo ""
    echo "=== Services ==="
    echo "Backend API: http://localhost:8000"
    echo "Backend Docs: http://localhost:8000/docs"
    echo "Frontend: http://localhost:3000"
    
    echo ""
    echo "=== Next Steps ==="
    echo "1. Start Cloudflare Tunnel:"
    echo "   cloudflared tunnel run <tunnel-name>"
    echo ""
    echo "2. View logs:"
    echo "   docker-compose logs -f"
    echo ""
    echo "3. Stop services:"
    echo "   docker-compose down"
    
else
    echo ""
    echo "✗ Failed to start Docker services. Check logs:"
    echo "docker-compose logs"
    exit 1
fi


# Production Deployment Guide
**dabuntu - Macro Intelligence Platform**  
**Domain**: `www.asanee.ai`

This guide covers deploying the application using Docker and Cloudflare Tunnel.

---

## Prerequisites

1. **Docker & Docker Compose** installed on your server
2. **Cloudflare Tunnel** configured and authenticated
3. **PostgreSQL Database** accessible from your server
4. **Environment variables** configured (see `.env.example`)

---

## Quick Start

### 1. Clone Repository

```bash
cd /path/to/macro_mechanics
```

### 2. Configure Environment

```bash
# Copy the example environment file
cp .env.example .env

# Edit .env with your production values
nano .env  # or use your preferred editor
```

**Required variables:**
- `DATABASE_MARKETDATA_URL` - PostgreSQL connection string
- `JWT_SECRET_KEY` - Generate a strong secret: `python -c "import secrets; print(secrets.token_urlsafe(32))"`
- `ALLOWED_ORIGINS` - Set to `https://www.asanee.ai,https://asanee.ai`
- `EMAIL_*` - SMTP configuration for email verification/password reset

### 3. Build and Start Services

```bash
# Build and start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Check service status
docker-compose ps
```

### 4. Verify Services

- **Backend API**: `http://localhost:8000/health`
- **Frontend**: `http://localhost:3000`
- **API Docs**: `http://localhost:8000/docs`

---

## Cloudflare Tunnel Configuration

### Setup Cloudflare Tunnel (if not already done)

1. **Install Cloudflare Tunnel**:
   ```bash
   # Windows: Download from cloudflare.com/products/tunnel/
   # Or use cloudflared.exe you already have
   ```

2. **Login to Cloudflare**:
   ```bash
   cloudflared tunnel login
   ```

3. **Create Tunnel** (if needed):
   ```bash
   cloudflared tunnel create asanee-ai
   ```

### Configure Tunnel

Create or update `config.yml` in your Cloudflare Tunnel directory:

```yaml
tunnel: <your-tunnel-id>
credentials-file: C:\Users\<username>\.cloudflared\<tunnel-id>.json

ingress:
  # Frontend (React app)
  - hostname: www.asanee.ai
    service: http://localhost:3000
  
  # API endpoints
  - hostname: api.asanee.ai
    service: http://localhost:8000
  
  # Fallback
  - service: http_status:404
```

### Start Cloudflare Tunnel

```bash
# Windows
cloudflared tunnel run <tunnel-name>

# Or use a service/startup script
```

---

## Architecture

```
┌─────────────────┐
│  Cloudflare     │
│  (www.asanee.ai)│
└────────┬────────┘
         │
         │ Cloudflare Tunnel
         │
┌────────▼─────────────────────────────────┐
│  Local Server                             │
│  ┌──────────────────┐  ┌──────────────┐ │
│  │  Frontend        │  │  Backend API │ │
│  │  (Nginx)         │  │  (FastAPI)   │ │
│  │  Port 3000       │  │  Port 8000   │ │
│  │                  │  │              │ │
│  │  - Serves React  │  │  - FastAPI   │ │
│  │  - Proxies /api  │  │  - PostgreSQL│ │
│  │    to backend    │  │  - Auth      │ │
│  └──────────────────┘  └──────────────┘ │
└──────────────────────────────────────────┘
         │
         │
┌────────▼────────┐
│  PostgreSQL     │
│  Database       │
└─────────────────┘
```

---

## Service Details

### Backend Service (FastAPI)

- **Port**: `8000`
- **Health Check**: `GET /health`
- **API Docs**: `GET /docs`
- **Dependencies**: PostgreSQL database

**Features:**
- User authentication (JWT)
- Subscription management
- Market data APIs
- Email verification
- Password reset

### Frontend Service (React/Vite)

- **Port**: `3000` (mapped to nginx port 80 inside container)
- **Build**: Production-optimized Vite build
- **Server**: Nginx (Alpine)

**Features:**
- Static file serving
- API request proxying
- Gzip compression
- Cache headers

---

## Environment Variables Reference

### Required

| Variable | Description | Example |
|----------|-------------|---------|
| `DATABASE_MARKETDATA_URL` | PostgreSQL connection string | `postgresql://user:pass@host:5432/db` |
| `JWT_SECRET_KEY` | Secret key for JWT tokens | Generate with Python secrets module |
| `ALLOWED_ORIGINS` | CORS allowed origins | `https://www.asanee.ai,https://asanee.ai` |
| `EMAIL_SMTP_HOST` | SMTP server hostname | `smtp.gmail.com` |
| `EMAIL_SMTP_USERNAME` | SMTP username | `your-email@gmail.com` |
| `EMAIL_SMTP_PASSWORD` | SMTP password/app password | `your-password` |

### Optional

| Variable | Default | Description |
|----------|---------|-------------|
| `REFRESH_DATA_ON_STARTUP` | `false` | Refresh market data on startup |
| `FRED_API_KEY` | - | FRED API key for additional data |
| `LOG_LEVEL` | `INFO` | Logging level |

---

## Production Checklist

### Before Going Live

- [ ] Generate strong `JWT_SECRET_KEY` (never use default!)
- [ ] Configure `ALLOWED_ORIGINS` with production domain
- [ ] Set up PostgreSQL database with proper credentials
- [ ] Configure SMTP email settings
- [ ] Update `EMAIL_FRONTEND_URL` to production domain
- [ ] Test email verification flow
- [ ] Test password reset flow
- [ ] Verify database migrations ran successfully
- [ ] Check API health endpoint responds
- [ ] Verify frontend loads correctly
- [ ] Test authentication flow end-to-end
- [ ] Verify CORS settings allow production domain
- [ ] Test subscription tier permissions
- [ ] Set up SSL certificates (Cloudflare handles this)
- [ ] Configure Cloudflare Tunnel correctly
- [ ] Set up monitoring/logging
- [ ] Back up database

### Security

- [ ] Strong JWT secret key
- [ ] Database credentials secure
- [ ] SMTP credentials secure
- [ ] CORS properly configured
- [ ] Environment variables not committed to git
- [ ] API endpoints protected (verified earlier)
- [ ] HTTPS enforced (Cloudflare)

---

## Common Commands

### Docker Management

```bash
# Start services
docker-compose up -d

# Stop services
docker-compose down

# View logs
docker-compose logs -f
docker-compose logs -f backend
docker-compose logs -f frontend

# Restart a service
docker-compose restart backend

# Rebuild after code changes
docker-compose up -d --build

# Remove everything (careful!)
docker-compose down -v
```

### Database Migrations

The application automatically runs migrations on startup. To manually verify:

```bash
# Connect to backend container
docker-compose exec backend bash

# Or run database commands from your local machine
# (adjust connection string as needed)
```

### Backup Database

```bash
# Backup PostgreSQL database
pg_dump -h <host> -U <user> -d <database> > backup_$(date +%Y%m%d).sql

# Or use your PostgreSQL management tool
```

---

## Troubleshooting

### Backend won't start

1. **Check database connection**:
   ```bash
   docker-compose logs backend
   # Look for database connection errors
   ```

2. **Verify environment variables**:
   ```bash
   docker-compose config
   ```

3. **Check PostgreSQL is accessible**:
   ```bash
   # Test connection from host
   psql "$DATABASE_MARKETDATA_URL"
   ```

### Frontend shows 502 errors

1. **Check backend is running**:
   ```bash
   docker-compose ps
   curl http://localhost:8000/health
   ```

2. **Check nginx logs**:
   ```bash
   docker-compose logs frontend
   ```

3. **Verify network connectivity**:
   ```bash
   docker-compose exec frontend ping backend
   ```

### Cloudflare Tunnel issues

1. **Verify tunnel is running**:
   ```bash
   cloudflared tunnel list
   cloudflared tunnel info <tunnel-name>
   ```

2. **Check tunnel logs**:
   ```bash
   # Look for connection errors
   ```

3. **Verify local services are running**:
   ```bash
   curl http://localhost:3000  # Frontend
   curl http://localhost:8000/health  # Backend
   ```

### Email not sending

1. **Check SMTP settings in `.env`**
2. **Verify email service credentials**
3. **Check backend logs**:
   ```bash
   docker-compose logs backend | grep -i email
   ```

---

## Monitoring & Maintenance

### Health Checks

Both services have health checks. Monitor with:

```bash
# Backend health
curl http://localhost:8000/health

# Check container health
docker-compose ps
```

### Logs

```bash
# All logs
docker-compose logs -f

# Backend only
docker-compose logs -f backend

# Frontend only
docker-compose logs -f frontend

# Last 100 lines
docker-compose logs --tail=100
```

### Updates

1. **Pull latest code**:
   ```bash
   git pull
   ```

2. **Rebuild and restart**:
   ```bash
   docker-compose up -d --build
   ```

3. **Check logs**:
   ```bash
   docker-compose logs -f
   ```

---

## Alternative: Without Docker

If you prefer to run services directly:

### Backend

```bash
# Install dependencies
pip install -r requirements.txt
pip install -e .

# Set environment variables
export DATABASE_MARKETDATA_URL=...
export JWT_SECRET_KEY=...
# ... etc

# Run server
uvicorn macro_mechanics.api.app:create_app --host 0.0.0.0 --port 8000 --factory
```

### Frontend

```bash
cd web

# Install dependencies
npm install

# Build for production
npm run build

# Serve with nginx or any static file server
# Copy dist/ contents to your web server
```

---

## Support

For issues or questions:
- Check logs: `docker-compose logs -f`
- Review this guide
- Check application documentation

---

**Last Updated**: January 2025  
**Version**: 1.0.0


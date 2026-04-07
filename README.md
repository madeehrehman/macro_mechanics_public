# Macro Mechanics

**Economic analysis and monitoring toolkit** — a full-stack platform for macro dashboards, regime analytics, authenticated access, and an LLM-assisted chart agent.

License: **MIT** (see `pyproject.toml`; add a `LICENSE` file in the repo if you want the standard GitHub license badge).

---

## Overview

Macro Mechanics combines:

- **FastAPI backend** — REST API for macro indicators, yield-curve and regime endpoints, data refresh hooks, JWT auth, subscriptions, and community features.
- **React + Vite frontend** — TypeScript UI with Tailwind CSS (`web/`).
- **PostgreSQL** — Primary persistence for market data, auth, and precomputed regime series (schema configurable; default `capital_mechanics`).
- **Optional LLM features** — Chart agent and embeddings use the OpenAI-compatible API (`OPENAI_API_KEY` or `CHART_AGENT_LLM_API_KEY`).

Production Docker images use a **slim API dependency set** (`requirements-api.txt`) so the deployed API does not pull large ML training stacks; training and research scripts can use the full `pyproject.toml` optional tooling locally.

```mermaid
flowchart LR
  subgraph clients [Clients]
    Browser[Browser]
  end
  subgraph stack [Application]
    UI[React / Vite]
    API[FastAPI / Uvicorn]
    DB[(PostgreSQL)]
  end
  Browser --> UI
  UI -->|"/api"| API
  API --> DB
```

---

## Features (high level)

| Area | Description |
|------|-------------|
| **Wealth effect & regimes** | Analysis and precomputed rule-based (and optional experimental RL) regime series served from the DB |
| **Money supply & plumbing** | Money-supply and economic-plumbing analysis routes |
| **Yield curve** | Dedicated yield-curve router |
| **Data ingestion** | Scheduled refresh hooks; optional FRED integration via `FRED_API_KEY` |
| **Auth & subscriptions** | JWT access/refresh, email verification and password reset (SMTP) |
| **Communities** | Community-related API surface |
| **Chart agent** | Chat + chart endpoints backed by an OpenAI-compatible client and optional RAG |

Interactive API documentation is available at `/docs` when the backend is running.

---

## Repository layout

```
├── src/macro_mechanics/     # Python package (install with -e .)
├── web/                     # Frontend (Vite + React)
├── scripts/                 # Utilities, one-off tests, ops helpers
├── Dockerfile.backend       # API image
├── Dockerfile.frontend      # Static UI image (nginx)
├── docker-compose.yml       # Backend + frontend stack
├── docker-entrypoint.sh     # Container entrypoint for API
├── requirements-api.txt     # Lean deps for production API image
├── pyproject.toml           # Package metadata and full dependency list
└── DEPLOYMENT_GUIDE.md      # Production deployment (Docker, tunnel, env)
```

---

## Prerequisites

- **Python** ≥ 3.10 (3.11 used in Docker)
- **Node.js** ≥ 18 (for the frontend; match your team’s LTS)
- **PostgreSQL** for full functionality (SQLite default exists for some settings paths; production expects Postgres URLs)
- **Docker & Docker Compose** (optional, for containerized runs)

---

## Quick start (local development)

### 1. Backend

From the repository root:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Unix:    source .venv/bin/activate

pip install -e ".[dev]"
```

Create a **`.env`** file in the project root (never commit real secrets). At minimum you typically need database URL(s), `JWT_SECRET_KEY`, and CORS-related settings for your origin. See **[DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)** for variable names and production notes. If your project ships `.env.example`, copy it:

```bash
cp .env.example .env   # when available
```

Run the API (default port **8000**):

```bash
uvicorn macro_mechanics.api.app:create_app --factory --reload --host 0.0.0.0 --port 8000
```

Health check: [http://localhost:8000/health](http://localhost:8000/health)  
OpenAPI UI: [http://localhost:8000/docs](http://localhost:8000/docs)

### 2. Frontend

```bash
cd web
npm install
npm run dev
```

The dev server defaults to port **5175** (see `web/vite.config.ts`). It proxies `/api` to a backend URL defined in that file — **align the proxy target with the port where Uvicorn is listening** (often `8000`).

```bash
npm run build    # production build → web/dist
```

---

## Docker Compose

With `.env` configured at the repo root:

```bash
docker compose up -d --build
```

- **API**: [http://localhost:8000](http://localhost:8000) (health: `/health`, docs: `/docs`)
- **Frontend**: [http://localhost:3000](http://localhost:3000) (mapped to nginx inside the frontend container)

`docker-compose.yml` loads `.env` into the backend container; see the file for variable names (`DATABASE_URL`, `JWT_SECRET_KEY`, `ALLOWED_ORIGINS`, email settings, optional `FRED_API_KEY`, etc.).

---

## Environment variables (cheat sheet)

Values are read from **`.env`** in the project root (see `macro_mechanics.config` and Docker Compose for prefixes).

| Variable | Purpose |
|----------|---------|
| `DATABASE_URL` / `DATABASE_MARKETDATA_URL` | PostgreSQL connection (Compose maps these for the API) |
| `JWT_SECRET_KEY` | Signing key for JWTs — use a long random value in production |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins |
| `EMAIL_*` | SMTP and sender settings for verification / password reset |
| `OPENAI_API_KEY` or `CHART_AGENT_LLM_API_KEY` | Chart agent / LLM |
| `FRED_API_KEY` | Optional FRED data |

For Cloudflare Tunnel and hardening checklists, use **[DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)**.

---

## Scripts and tests

- **`scripts/`** — Data checks, API smoke tests, and maintenance scripts; see [scripts/README.md](scripts/README.md) where present.
- **Pytest** — Install dev extras (`pip install -e ".[dev]"`) and run tests against packages that expose `test_*.py` files (e.g. under `src/macro_mechanics/wealth_effect/`).

---

## Security

- **Do not commit** `.env`, API keys, or database passwords.
- **Rotate** any credential that has ever appeared in a log file or old repository.
- Keep **`logs/`** out of version control (already listed in `.gitignore`).

---

## Contributing

1. Fork / branch from your main line of development.
2. Use the dev extras for formatting/linting: `black`, `ruff` (see `pyproject.toml`).
3. Run relevant tests before opening a PR.

---

## Additional documentation

| Document | Contents |
|----------|----------|
| [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) | Docker production flow, Cloudflare Tunnel, environment tables, troubleshooting |
| [scripts/README.md](scripts/README.md) | Script index (if present) |

---

## Acknowledgments

Built with FastAPI, SQLAlchemy, React, Vite, and the broader Python data ecosystem (`pandas`, `numpy`, etc.). Optional services (OpenAI, FRED) require their own API terms and keys.

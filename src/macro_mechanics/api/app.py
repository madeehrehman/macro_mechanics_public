"""FastAPI application for Macro Mechanics.

dabuntu - Economic Structure Analysis Platform.
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from dotenv import load_dotenv
from fastapi import FastAPI
from loguru import logger

# Load .env: cwd first, then project root with override so project root .env wins (avoids wrong/old key from cwd).
_env_by_file = Path(__file__).resolve().parent.parent.parent.parent / ".env"
_env_by_cwd = Path.cwd() / ".env"
if _env_by_cwd.exists():
    load_dotenv(_env_by_cwd)
if _env_by_file.exists() and _env_by_file.resolve() != _env_by_cwd.resolve():
    load_dotenv(_env_by_file, override=True)
elif _env_by_file.exists():
    load_dotenv(_env_by_file, override=True)
if not _env_by_file.exists() and not _env_by_cwd.exists():
    load_dotenv()
# Log where .env was loaded and if LLM key is present (for chart-agent debugging)
_env_used = _env_by_file if _env_by_file.exists() else (_env_by_cwd if _env_by_cwd.exists() else None)
_key = os.getenv("OPENAI_API_KEY") or os.getenv("CHART_AGENT_LLM_API_KEY")
_key_preview = "missing" if not _key or len((_key or "").strip()) < 10 else f"{_key.strip()[:10]}...{_key.strip()[-4:]}"
logger.info(".env (key from project root): %s; LLM key: %s", _env_used or "process env only", _key_preview)
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware

from macro_mechanics.api.dependencies import set_config
from macro_mechanics.api.routers import (
    wealth_effect,
    money_supply,
    economic_plumbing,
    data_ingestion,
    yield_curve,
    regime,
    rl_regime,
    auth,
    subscription,
    communities,
    chart_agent,
)
from macro_mechanics.config import Config
from macro_mechanics.database.session import init_marketdata_db


# Environment variable to control startup data ingestion
REFRESH_DATA_ON_STARTUP = os.getenv("REFRESH_DATA_ON_STARTUP", "false").lower() == "true"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan manager."""
    logger.info("Starting Macro Mechanics API...")

    # Load configuration
    config = Config()
    set_config(config)

    # Initialize database (use PostgreSQL marketdata schema for macro data)
    # This includes auth tables now since they're in the same schema
    try:
        init_marketdata_db(config.database)
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise
    
    # Initialize authentication permissions
    try:
        from macro_mechanics.database.session import marketdata_session_scope
        from macro_mechanics.auth import initialize_permissions
        from sqlalchemy import text
        from macro_mechanics.database.models import MARKETDATA_SCHEMA
        
        # Initialize permissions
        with marketdata_session_scope(config.database) as session:
            # Set search path to schema
            session.execute(text(f"SET search_path TO {MARKETDATA_SCHEMA}"))
            initialize_permissions(session)
        logger.info("Permissions initialized")
    except Exception as e:
        logger.warning(f"Auth initialization skipped: {e}")

    # FAST incremental regime update - RULE-BASED (primary system)
    # This pre-computes regimes so API endpoints can serve from DB instantly
    try:
        from macro_mechanics.wealth_effect.regime_precompute import incremental_update_rule_based
        result = incremental_update_rule_based(config.database)
        if result.get("new_days", 0) > 0:
            logger.info(f"✅ Rule-based regime update: {result['new_days']} new days added")
        elif result.get("processed"):
            logger.info(f"✅ Rule-based regimes initialized: {result['processed']} days computed")
        else:
            logger.info(f"✅ Rule-based regime data is current (status: {result.get('status', 'ok')})")
    except Exception as e:
        logger.warning(f"⚠️ Rule-based regime update skipped: {e}")

    # FAST incremental regime update - RL-based (experimental)
    # NOTE: This uses simple rule-based logic, not ML models
    # ML dependencies are NOT required for production API
    try:
        from macro_mechanics.wealth_effect.regime_precompute import incremental_update_regimes
        result = incremental_update_regimes(config.database)
        if result["new_days"] > 0:
            logger.info(f"RL regime incremental update: {result['new_days']} new days added")
        else:
            logger.info(f"RL regime data is current (status: {result['status']})")
    except Exception as e:
        logger.warning(f"RL regime incremental update skipped: {e}")

    # Initialize community tables
    try:
        from macro_mechanics.communities.migrations import create_communities_tables
        create_communities_tables(config.database)
    except Exception as e:
        logger.warning(f"Community tables initialization skipped: {e}")
        # Don't raise - allow API to start even if table creation fails
        # Tables may already exist

    # Start background data refresh scheduler (runs every 15 minutes by default)
    # This refreshes data periodically without blocking API requests
    scheduler = None
    try:
        from macro_mechanics.data_ingestion.scheduler import initialize_scheduler
        scheduler = initialize_scheduler(config)
        scheduler.start()
    except Exception as e:
        logger.warning(f"Background data refresh scheduler could not be started: {e}")
        # Don't raise - allow API to start even if scheduler fails
        # Scheduler requires APScheduler library - install with: pip install apscheduler

    logger.info("Macro Mechanics API started successfully")
    yield

    logger.info("Shutting down Macro Mechanics API...")
    
    # Stop background scheduler gracefully
    if scheduler is not None:
        try:
            scheduler.stop(wait=True)  # Wait for any running refresh to complete
        except Exception as e:
            logger.warning(f"Error stopping data refresh scheduler: {e}")


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    app = FastAPI(
        title="Macro Mechanics API",
        description="Economic analysis and monitoring toolkit",
        version="0.1.0",
        lifespan=lifespan,
    )

    # Compression middleware - reduces response sizes by 60-80%
    # Compresses responses > 500 bytes (default threshold)
    # Only compresses text-based content (JSON, HTML, etc.)
    app.add_middleware(
        GZipMiddleware,
        minimum_size=500,  # Only compress responses > 500 bytes
    )

    # CORS middleware
    # Allow origins from environment variable or default to localhost for development
    allowed_origins_str = os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:3000,http://localhost:5173,http://localhost:5175,http://127.0.0.1:5173,http://127.0.0.1:5175"
    )
    allowed_origins = [origin.strip() for origin in allowed_origins_str.split(",")]
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register routers
    app.include_router(auth.router, prefix="/api")
    app.include_router(subscription.router, prefix="/api")
    app.include_router(communities.router, prefix="/api")
    app.include_router(wealth_effect.router, prefix="/api")
    app.include_router(money_supply.router, prefix="/api")
    app.include_router(economic_plumbing.router, prefix="/api")
    app.include_router(data_ingestion.router, prefix="/api")
    app.include_router(yield_curve.router)
    app.include_router(regime.router, prefix="/api")
    app.include_router(rl_regime.router, prefix="/api")
    app.include_router(chart_agent.router_chat, prefix="/api")
    app.include_router(chart_agent.router_chart, prefix="/api")

    @app.get("/health")
    async def health_check():
        """Health check endpoint."""
        return {"status": "healthy", "service": "macro-mechanics"}

    @app.get("/")
    async def root():
        """Root endpoint."""
        return {
            "service": "Macro Mechanics API",
            "version": "0.1.0",
            "endpoints": {
                "wealth_effect": "/api/wealth-effect/analysis",
                "money_supply": "/api/money-supply/analysis",
                "economic_plumbing": "/api/economic-plumbing/analysis",
                "data_ingestion": "/api/data-ingestion/refresh",
                "regime_current": "/api/regime/current (rule-based)",
                "regime_history": "/api/regime/history (rule-based)",
                "rl_regime_current": "/api/rl-regime/current (experimental ML)",
                "rl_regime_history": "/api/rl-regime/history (experimental ML)",
            },
        }

    return app


# Application instance
app = create_app()


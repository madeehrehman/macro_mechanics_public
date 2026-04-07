#!/usr/bin/env python3
"""
One-off migration script to add a `name` column to chart_agent_sessions.

This column stores a human-friendly session name for the Macro Assistant /
ChartLab chat, which is auto-generated from the first user message.

Usage (from project root):
    python scripts/migrate_add_chart_agent_session_name.py

The script is idempotent: if the column already exists, it logs a warning and exits.
"""

import sys
from pathlib import Path

from loguru import logger
from sqlalchemy import text

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from macro_mechanics.config import Config  # type: ignore
from macro_mechanics.database.models import MARKETDATA_SCHEMA  # type: ignore
from macro_mechanics.database.session import marketdata_session_scope  # type: ignore


def run_migration() -> None:
    """
    Add `name` column to chart_agent_sessions if it does not already exist.
    """
    config = Config()

    with marketdata_session_scope(config.database) as session:
        # Ensure we are operating in the correct schema
        session.execute(text(f"SET search_path TO {MARKETDATA_SCHEMA}"))

        logger.info("Checking for existing `name` column on chart_agent_sessions...")
        exists_query = text(
            """
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = :schema
              AND table_name = 'chart_agent_sessions'
              AND column_name = 'name'
            """
        )
        result = session.execute(exists_query, {"schema": MARKETDATA_SCHEMA}).first()

        if result:
            logger.warning(
                "Column `name` already exists on {}.chart_agent_sessions; nothing to do.",
                MARKETDATA_SCHEMA,
            )
            return

        logger.info(
            "Adding `name` column to {}.chart_agent_sessions (VARCHAR(200), NULLABLE, indexed)...",
            MARKETDATA_SCHEMA,
        )
        session.execute(
            text(
                """
                ALTER TABLE chart_agent_sessions
                ADD COLUMN name VARCHAR(200);
                """
            )
        )
        # Create an index similar to other session indices
        session.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS idx_chart_agent_session_name
                ON chart_agent_sessions (name);
                """
            )
        )
        session.commit()
        logger.success("Successfully added `name` column and index to chart_agent_sessions.")


if __name__ == "__main__":
    logger.remove()
    logger.add(sys.stderr, level="INFO")
    run_migration()


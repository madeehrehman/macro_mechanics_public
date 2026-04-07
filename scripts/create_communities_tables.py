"""Script to create community tables in the database."""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from macro_mechanics.config import Config
from macro_mechanics.communities.migrations import create_communities_tables
from loguru import logger

def main():
    """Create community tables."""
    logger.info("Creating community tables...")
    
    try:
        config = Config()
        create_communities_tables(config.database)
        logger.info("✅ Community tables created successfully!")
        return 0
    except Exception as e:
        logger.error(f"❌ Failed to create community tables: {e}", exc_info=True)
        return 1

if __name__ == "__main__":
    sys.exit(main())


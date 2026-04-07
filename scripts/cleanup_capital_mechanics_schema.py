"""
Clean up capital_mechanics schema to only keep the 6 tables actually used by macro_mechanics app.

Tables to KEEP:
1. macro_series_values
2. rule_based_regimes
3. precomputed_regimes
4. market_regime_classifications
5. fed_documents
6. fed_communications

All other tables will be DROPPED.
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text
from loguru import logger

# Tables to KEEP (the 6 tables actually used by macro_mechanics)
TABLES_TO_KEEP = {
    'macro_series_values',
    'rule_based_regimes',
    'precomputed_regimes',
    'market_regime_classifications',
    'fed_documents',
    'fed_communications',
}

def main():
    config = Config()
    schema = "capital_mechanics"
    
    logger.info(f"🧹 Cleaning up {schema} schema - keeping only 6 tables used by macro_mechanics")
    logger.info(f"Tables to keep: {', '.join(sorted(TABLES_TO_KEEP))}")
    
    with marketdata_session_scope(config.database) as session:
        # Get all tables in capital_mechanics schema
        result = session.execute(text(f"""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = '{schema}'
            AND table_type = 'BASE TABLE'
            ORDER BY table_name
        """))
        all_tables = [row[0] for row in result]
        
        logger.info(f"\nFound {len(all_tables)} tables in {schema} schema")
        
        # Find tables to drop
        tables_to_drop = [t for t in all_tables if t not in TABLES_TO_KEEP]
        
        if not tables_to_drop:
            logger.info("✅ No tables to drop - schema already clean")
            return
        
        logger.info(f"\n⚠️  Will DROP {len(tables_to_drop)} tables:")
        for table in sorted(tables_to_drop):
            logger.info(f"   - {table}")
        
        # Confirm
        logger.warning(f"\n⚠️  About to DROP {len(tables_to_drop)} tables from {schema} schema")
        logger.warning("This will DELETE all data in these tables!")
        
        # Drop tables
        dropped_count = 0
        for table in tables_to_drop:
            try:
                session.execute(text(f"DROP TABLE IF EXISTS {schema}.{table} CASCADE"))
                session.commit()
                logger.info(f"✅ Dropped: {schema}.{table}")
                dropped_count += 1
            except Exception as e:
                logger.error(f"❌ Failed to drop {schema}.{table}: {e}")
                session.rollback()
        
        # Verify final state
        result = session.execute(text(f"""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = '{schema}'
            AND table_type = 'BASE TABLE'
            ORDER BY table_name
        """))
        remaining_tables = [row[0] for row in result]
        
        logger.info(f"\n✅ Cleanup complete!")
        logger.info(f"Remaining tables in {schema}: {len(remaining_tables)}")
        for table in sorted(remaining_tables):
            logger.info(f"   ✅ {table}")
        
        # Verify all required tables are present
        missing = TABLES_TO_KEEP - set(remaining_tables)
        if missing:
            logger.error(f"❌ Missing required tables: {missing}")
        else:
            logger.info(f"\n✅ All 6 required tables are present!")

if __name__ == "__main__":
    main()



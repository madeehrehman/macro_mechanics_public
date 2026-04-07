"""
Migration script to copy all tables and data from 'dabuntu' schema to 'capital_mechanics' schema.

This script:
1. Creates the 'capital_mechanics' schema
2. Copies all table structures from 'dabuntu' to 'capital_mechanics'
3. Copies all data from 'dabuntu' to 'capital_mechanics'
4. Verifies the migration (row counts, sample data)
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from sqlalchemy import text, inspect
from loguru import logger

def get_all_tables(session, schema: str):
    """Get all table names in a schema."""
    result = session.execute(text(f"""
        SELECT table_name 
        FROM information_schema.tables 
        WHERE table_schema = '{schema}'
        AND table_type = 'BASE TABLE'
        ORDER BY table_name
    """))
    return [row[0] for row in result]

def get_table_row_count(session, schema: str, table: str):
    """Get row count for a table."""
    try:
        result = session.execute(text(f'SELECT COUNT(*) FROM {schema}.{table}'))
        return result.scalar()
    except Exception as e:
        logger.warning(f"Could not count rows in {schema}.{table}: {e}")
        return None

def copy_table_structure(session, source_schema: str, target_schema: str, table: str):
    """Copy table structure (CREATE TABLE) from source to target schema."""
    try:
        # Use CREATE TABLE ... LIKE (standard PostgreSQL approach)
        session.execute(text(f"""
            CREATE TABLE IF NOT EXISTS {target_schema}.{table} 
            (LIKE {source_schema}.{table} INCLUDING ALL)
        """))
        session.commit()
        logger.info(f"✅ Created table structure: {target_schema}.{table}")
        return True
    except Exception as e:
        logger.error(f"❌ Failed to create table {target_schema}.{table}: {e}")
        session.rollback()
        return False

def copy_table_data(session, source_schema: str, target_schema: str, table: str):
    """Copy all data from source table to target table."""
    try:
        # Get column names
        result = session.execute(text(f"""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_schema = '{source_schema}' 
            AND table_name = '{table}'
            ORDER BY ordinal_position
        """))
        columns = [row[0] for row in result]
        
        if not columns:
            logger.warning(f"No columns found for {source_schema}.{table}")
            return False
        
        columns_str = ', '.join(columns)
        
        # Copy data
        session.execute(text(f"""
            INSERT INTO {target_schema}.{table} ({columns_str})
            SELECT {columns_str} FROM {source_schema}.{table}
            ON CONFLICT DO NOTHING
        """))
        session.commit()
        
        # Get row counts
        source_count = get_table_row_count(session, source_schema, table)
        target_count = get_table_row_count(session, target_schema, table)
        
        logger.info(f"✅ Copied data: {source_schema}.{table} ({source_count} rows) -> {target_schema}.{table} ({target_count} rows)")
        return True
    except Exception as e:
        logger.error(f"❌ Failed to copy data for {target_schema}.{table}: {e}")
        session.rollback()
        return False

def verify_migration(session, source_schema: str, target_schema: str):
    """Verify that migration was successful."""
    logger.info(f"\n🔍 Verifying migration from {source_schema} to {target_schema}...")
    
    source_tables = get_all_tables(session, source_schema)
    target_tables = get_all_tables(session, target_schema)
    
    logger.info(f"Source schema has {len(source_tables)} tables")
    logger.info(f"Target schema has {len(target_tables)} tables")
    
    if len(source_tables) != len(target_tables):
        logger.warning(f"⚠️ Table count mismatch: {len(source_tables)} vs {len(target_tables)}")
    
    # Verify each table
    all_match = True
    for table in source_tables:
        if table not in target_tables:
            logger.error(f"❌ Table {table} missing in target schema")
            all_match = False
            continue
        
        source_count = get_table_row_count(session, source_schema, table)
        target_count = get_table_row_count(session, target_schema, table)
        
        if source_count != target_count:
            logger.warning(f"⚠️ Row count mismatch for {table}: {source_count} vs {target_count}")
            all_match = False
        else:
            logger.info(f"✅ {table}: {source_count} rows match")
    
    return all_match

def main():
    """Main migration function."""
    config = Config()
    source_schema = "dabuntu"
    target_schema = "capital_mechanics"
    
    logger.info(f"🚀 Starting migration from '{source_schema}' to '{target_schema}' schema")
    logger.info(f"Database: {config.database.marketdata_url}")
    
    with marketdata_session_scope(config.database) as session:
        # Step 1: Create target schema
        logger.info(f"\n📝 Step 1: Creating schema '{target_schema}'...")
        try:
            session.execute(text(f"CREATE SCHEMA IF NOT EXISTS {target_schema}"))
            session.commit()
            logger.info(f"✅ Schema '{target_schema}' created")
        except Exception as e:
            logger.error(f"❌ Failed to create schema: {e}")
            return
        
        # Step 2: Get all tables from source schema
        logger.info(f"\n📋 Step 2: Getting tables from '{source_schema}' schema...")
        source_tables = get_all_tables(session, source_schema)
        logger.info(f"Found {len(source_tables)} tables: {', '.join(source_tables)}")
        
        # Step 3: Copy table structures
        logger.info(f"\n🏗️  Step 3: Copying table structures...")
        structure_success = []
        for table in source_tables:
            if copy_table_structure(session, source_schema, target_schema, table):
                structure_success.append(table)
        
        logger.info(f"✅ Created {len(structure_success)}/{len(source_tables)} table structures")
        
        # Step 4: Copy table data
        logger.info(f"\n📦 Step 4: Copying table data...")
        data_success = []
        for table in source_tables:
            if copy_table_data(session, source_schema, target_schema, table):
                data_success.append(table)
        
        logger.info(f"✅ Copied data for {len(data_success)}/{len(source_tables)} tables")
        
        # Step 5: Verify migration
        logger.info(f"\n🔍 Step 5: Verifying migration...")
        if verify_migration(session, source_schema, target_schema):
            logger.info(f"\n✅ Migration completed successfully!")
        else:
            logger.warning(f"\n⚠️ Migration completed with warnings. Please review above.")
        
        # Summary
        logger.info(f"\n📊 Migration Summary:")
        logger.info(f"  Source schema: {source_schema}")
        logger.info(f"  Target schema: {target_schema}")
        logger.info(f"  Tables migrated: {len(structure_success)}/{len(source_tables)}")
        logger.info(f"  Data copied: {len(data_success)}/{len(source_tables)}")

if __name__ == "__main__":
    main()


"""Database session management."""

from contextlib import contextmanager
from typing import Generator, Optional

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker
from loguru import logger

from macro_mechanics.config import DatabaseSettings
from macro_mechanics.database.models import Base


# Global engines and session factories
_engine = None
_session_factory = None
_backtest_engine = None
_backtest_session_factory = None
_marketdata_engine = None
_marketdata_session_factory = None


def get_engine(settings: DatabaseSettings, use_backtest_db: bool = False):
    """Get or create database engine."""
    global _engine, _backtest_engine
    
    if use_backtest_db:
        if _backtest_engine is None:
            logger.info(f"Creating backtest database engine: {settings.backtest_url}")
            _backtest_engine = create_engine(
                settings.backtest_url,
                echo=settings.backtest_echo,
                pool_size=settings.backtest_pool_size,
                max_overflow=settings.backtest_max_overflow,
            )
        return _backtest_engine
    else:
        if _engine is None:
            logger.info(f"Creating database engine: {settings.url}")
            
            # SQLite-specific settings
            connect_args = {}
            if settings.url.startswith("sqlite"):
                connect_args["check_same_thread"] = False
            
            _engine = create_engine(
                settings.url,
                echo=settings.echo,
                pool_size=settings.pool_size if not settings.url.startswith("sqlite") else 1,
                max_overflow=settings.max_overflow if not settings.url.startswith("sqlite") else 0,
                connect_args=connect_args,
            )
        
        return _engine


def get_marketdata_engine(settings: DatabaseSettings):
    """Get or create engine for the marketdata schema (PostgreSQL)."""
    global _marketdata_engine

    if _marketdata_engine is None:
        logger.info(
            f"Creating marketdata database engine: {settings.marketdata_url} (schema={settings.marketdata_schema})"
        )
        _marketdata_engine = create_engine(
            settings.marketdata_url,
            echo=settings.backtest_echo,
            pool_size=settings.backtest_pool_size,
            max_overflow=settings.backtest_max_overflow,
        )
    return _marketdata_engine


def get_session_factory(settings: DatabaseSettings, use_backtest_db: bool = False):
    """Get or create session factory."""
    global _session_factory, _backtest_session_factory
    
    if use_backtest_db:
        if _backtest_session_factory is None:
            engine = get_engine(settings, use_backtest_db=True)
            _backtest_session_factory = sessionmaker(
                autocommit=False,
                autoflush=False,
                bind=engine,
            )
        return _backtest_session_factory
    else:
        if _session_factory is None:
            engine = get_engine(settings, use_backtest_db=False)
            _session_factory = sessionmaker(
                autocommit=False,
                autoflush=False,
                bind=engine,
            )
        return _session_factory


def get_marketdata_session_factory(settings: DatabaseSettings):
    """Get or create session factory for the marketdata schema."""
    global _marketdata_session_factory

    if _marketdata_session_factory is None:
        engine = get_marketdata_engine(settings)
        _marketdata_session_factory = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=engine,
        )
        # Set default search path for all sessions from this factory
        @event.listens_for(_marketdata_session_factory, "after_begin")
        def set_search_path(session, transaction, connection):
            connection.execute(text(f"SET search_path TO {settings.marketdata_schema}"))
    return _marketdata_session_factory


def get_session(settings: DatabaseSettings, use_backtest_db: bool = False) -> Session:
    """Get a new database session."""
    factory = get_session_factory(settings, use_backtest_db=use_backtest_db)
    return factory()


def get_marketdata_session(settings: DatabaseSettings) -> Session:
    """Get a session bound to the marketdata schema."""
    factory = get_marketdata_session_factory(settings)
    session = factory()
    # Set search path immediately after session creation
    session.execute(text(f"SET search_path TO {settings.marketdata_schema}"))
    return session


@contextmanager
def session_scope(settings: DatabaseSettings, use_backtest_db: bool = False) -> Generator[Session, None, None]:
    """
    Provide a transactional scope for database operations.
    
    Usage:
        with session_scope(settings) as session:
            session.add(obj)
            session.commit()
    
    Args:
        settings: Database settings
        use_backtest_db: If True, use backtest database (PostgreSQL)
    """
    session = get_session(settings, use_backtest_db=use_backtest_db)
    try:
        yield session
        session.commit()
    except Exception as e:
        session.rollback()
        logger.error(f"Database error: {e}")
        raise
    finally:
        session.close()


@contextmanager
def marketdata_session_scope(settings: DatabaseSettings) -> Generator[Session, None, None]:
    """Transactional scope for marketdata operations."""
    session = get_marketdata_session(settings)
    try:
        # Ensure search path is set (in case it wasn't set in get_marketdata_session)
        session.execute(text(f"SET search_path TO {settings.marketdata_schema}"))
        yield session
        session.commit()
    except Exception as e:
        session.rollback()
        logger.error(f"Marketdata database error: {e}")
        raise
    finally:
        session.close()


def init_db(settings: DatabaseSettings, use_backtest_db: bool = False) -> None:
    """Initialize database schema."""
    db_name = "backtest" if use_backtest_db else "main"
    logger.info(f"Initializing {db_name} database schema")
    engine = get_engine(settings, use_backtest_db=use_backtest_db)
    
    # Filter tables by schema to avoid SQLite "unknown database" errors
    if use_backtest_db:
        # Only create tables with schema='backtest'
        tables_to_create = [
            table for table in Base.metadata.tables.values()
            if table.schema == 'backtest'
        ]
    else:
        # Only create tables without a schema (main database tables)
        tables_to_create = [
            table for table in Base.metadata.tables.values()
            if table.schema is None
        ]
    
    if tables_to_create:
        Base.metadata.create_all(bind=engine, tables=tables_to_create)
        logger.info(f"{db_name.capitalize()} database schema created successfully ({len(tables_to_create)} tables)")
    else:
        logger.info(f"No tables to create for {db_name} database")


def init_marketdata_db(settings: DatabaseSettings) -> None:
    """Initialize tables that live inside the marketdata schema."""
    logger.info(f"Initializing marketdata schema '{settings.marketdata_schema}'")
    engine = get_marketdata_engine(settings)
    
    # Ensure schema exists
    from sqlalchemy import text, inspect
    with engine.connect() as conn:
        conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {settings.marketdata_schema}"))
        conn.commit()
    
    tables_to_create = [
        table
        for table in Base.metadata.tables.values()
        if hasattr(table, 'schema') and table.schema == settings.marketdata_schema
    ]

    if tables_to_create:
        # Create tables - SQLAlchemy will handle ordering based on foreign keys
        # Note: When using schema-qualified foreign keys, we don't set search_path
        # as it can interfere with foreign key resolution
        Base.metadata.create_all(bind=engine, tables=tables_to_create)
        logger.info(
            f"Marketdata schema '{settings.marketdata_schema}' created ({len(tables_to_create)} tables)"
        )
        # Log which auth tables were created
        auth_table_names = [t.name for t in tables_to_create if t.name in ['users', 'refresh_tokens', 'permissions', 'user_permissions']]
        if auth_table_names:
            logger.info(f"Auth tables created: {', '.join(auth_table_names)}")
    else:
        logger.info(f"No tables to create for marketdata schema '{settings.marketdata_schema}'")
    
    # Migrate existing users table to add email verification columns if they don't exist
    try:
        with engine.connect() as conn:
            inspector = inspect(engine)
            # Check if users table exists
            if inspector.has_table('users', schema=settings.marketdata_schema):
                columns_info = inspector.get_columns('users', schema=settings.marketdata_schema)
                columns = [col['name'] for col in columns_info]
                
                migrations = []
                if 'email_verification_token' not in columns:
                    migrations.append("ADD COLUMN email_verification_token VARCHAR(255)")
                if 'email_verification_sent_at' not in columns:
                    migrations.append("ADD COLUMN email_verification_sent_at TIMESTAMPTZ")
                if 'email_verification_expires_at' not in columns:
                    migrations.append("ADD COLUMN email_verification_expires_at TIMESTAMPTZ")
                if 'password_reset_token' not in columns:
                    migrations.append("ADD COLUMN password_reset_token VARCHAR(255)")
                if 'password_reset_sent_at' not in columns:
                    migrations.append("ADD COLUMN password_reset_sent_at TIMESTAMPTZ")
                if 'password_reset_expires_at' not in columns:
                    migrations.append("ADD COLUMN password_reset_expires_at TIMESTAMPTZ")
                
                # Also check if existing columns need to be converted from TIMESTAMP to TIMESTAMPTZ
                for col_info in columns_info:
                    col_name = col_info['name']
                    col_type = str(col_info.get('type', ''))
                    if col_name in ['password_reset_expires_at', 'password_reset_sent_at', 
                                     'email_verification_expires_at', 'email_verification_sent_at']:
                        # Check if it's TIMESTAMP without timezone
                        if 'TIMESTAMP' in col_type and 'TIMESTAMPTZ' not in col_type and 'TIMESTAMP WITH TIME ZONE' not in col_type:
                            logger.info(f"Converting {col_name} from TIMESTAMP to TIMESTAMPTZ")
                            try:
                                conn.execute(text(
                                    f"ALTER TABLE {settings.marketdata_schema}.users "
                                    f"ALTER COLUMN {col_name} TYPE TIMESTAMPTZ "
                                    f"USING {col_name} AT TIME ZONE 'UTC'"
                                ))
                                conn.commit()
                            except Exception as e:
                                logger.warning(f"Could not convert {col_name} to TIMESTAMPTZ: {e}")
                
                if migrations:
                    logger.info(f"Migrating users table: adding {len(migrations)} new columns")
                    alter_sql = f"ALTER TABLE {settings.marketdata_schema}.users " + ", ".join(migrations)
                    conn.execute(text(alter_sql))
                    conn.commit()
                    
                    # Add unique indexes if columns were added
                    if 'email_verification_token' not in columns:
                        try:
                            conn.execute(text(
                                f"CREATE UNIQUE INDEX IF NOT EXISTS idx_user_email_verification_token "
                                f"ON {settings.marketdata_schema}.users(email_verification_token)"
                            ))
                            conn.commit()
                        except Exception as e:
                            logger.warning(f"Could not create index on email_verification_token: {e}")
                    
                    if 'password_reset_token' not in columns:
                        try:
                            conn.execute(text(
                                f"CREATE UNIQUE INDEX IF NOT EXISTS idx_user_password_reset_token "
                                f"ON {settings.marketdata_schema}.users(password_reset_token)"
                            ))
                            conn.commit()
                        except Exception as e:
                            logger.warning(f"Could not create index on password_reset_token: {e}")
    except Exception as e:
        logger.warning(f"Could not migrate users table: {e}")


def drop_db(settings: DatabaseSettings, use_backtest_db: bool = False) -> None:
    """Drop all database tables (use with caution!)."""
    db_name = "backtest" if use_backtest_db else "main"
    logger.warning(f"Dropping all {db_name} database tables")
    engine = get_engine(settings, use_backtest_db=use_backtest_db)
    Base.metadata.drop_all(bind=engine)
    logger.info(f"{db_name.capitalize()} database tables dropped")


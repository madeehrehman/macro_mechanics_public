"""Database migrations for Communities feature."""

from sqlalchemy import text
from loguru import logger

from macro_mechanics.config import DatabaseSettings
from macro_mechanics.database.session import marketdata_session_scope


def create_communities_tables(settings: DatabaseSettings) -> None:
    """Create all community-related tables using direct SQL."""
    schema = settings.marketdata_schema
    
    logger.info(f"Creating community tables in schema '{schema}'...")
    
    with marketdata_session_scope(settings) as session:
        # Set search path to schema
        session.execute(text(f"SET search_path TO {schema}"))
        
        # 1. Communities table
        session.execute(text(f"""
            CREATE TABLE IF NOT EXISTS {schema}.communities (
                id SERIAL PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                slug VARCHAR(100) NOT NULL,
                description TEXT,
                visibility VARCHAR(20) NOT NULL DEFAULT 'public',
                creator_id INTEGER NOT NULL,
                member_count INTEGER NOT NULL DEFAULT 0,
                active_user_threshold_reached BOOLEAN NOT NULL DEFAULT FALSE,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_communities_creator 
                    FOREIGN KEY (creator_id) 
                    REFERENCES {schema}.users(id)
            )
        """))
        
        # Indexes for communities
        session.execute(text(f"""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_community_slug 
            ON {schema}.communities(slug)
        """))
        session.execute(text(f"""
            CREATE INDEX IF NOT EXISTS idx_community_creator_id 
            ON {schema}.communities(creator_id)
        """))
        session.execute(text(f"""
            CREATE INDEX IF NOT EXISTS idx_community_visibility 
            ON {schema}.communities(visibility)
        """))
        session.execute(text(f"""
            CREATE INDEX IF NOT EXISTS idx_community_is_active 
            ON {schema}.communities(is_active)
        """))
        
        # 2. Community members table
        session.execute(text(f"""
            CREATE TABLE IF NOT EXISTS {schema}.community_members (
                id SERIAL PRIMARY KEY,
                community_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                role VARCHAR(20) NOT NULL DEFAULT 'member',
                last_active_at TIMESTAMP,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                joined_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_community_members_community 
                    FOREIGN KEY (community_id) 
                    REFERENCES {schema}.communities(id) ON DELETE CASCADE,
                CONSTRAINT fk_community_members_user 
                    FOREIGN KEY (user_id) 
                    REFERENCES {schema}.users(id),
                CONSTRAINT uq_community_member 
                    UNIQUE (community_id, user_id)
            )
        """))
        
        # Indexes for community_members
        session.execute(text(f"""
            CREATE INDEX IF NOT EXISTS idx_community_member_user_id 
            ON {schema}.community_members(user_id)
        """))
        session.execute(text(f"""
            CREATE INDEX IF NOT EXISTS idx_community_member_role 
            ON {schema}.community_members(role)
        """))
        session.execute(text(f"""
            CREATE INDEX IF NOT EXISTS idx_community_member_is_active 
            ON {schema}.community_members(is_active)
        """))
        
        # 3. Community leaders table
        session.execute(text(f"""
            CREATE TABLE IF NOT EXISTS {schema}.community_leaders (
                id SERIAL PRIMARY KEY,
                community_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                elected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                term_start_date DATE NOT NULL,
                term_end_date DATE NOT NULL,
                vote_count INTEGER NOT NULL DEFAULT 0,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                CONSTRAINT fk_community_leaders_community 
                    FOREIGN KEY (community_id) 
                    REFERENCES {schema}.communities(id) ON DELETE CASCADE,
                CONSTRAINT fk_community_leaders_user 
                    FOREIGN KEY (user_id) 
                    REFERENCES {schema}.users(id)
            )
        """))
        
        # Indexes for community_leaders
        session.execute(text(f"""
            CREATE INDEX IF NOT EXISTS idx_community_leader_community 
            ON {schema}.community_leaders(community_id, is_active)
        """))
        session.execute(text(f"""
            CREATE INDEX IF NOT EXISTS idx_community_leader_user_id 
            ON {schema}.community_leaders(user_id)
        """))
        session.execute(text(f"""
            CREATE INDEX IF NOT EXISTS idx_community_leader_term_end_date 
            ON {schema}.community_leaders(term_end_date)
        """))
        
        # 4. Community votes table
        session.execute(text(f"""
            CREATE TABLE IF NOT EXISTS {schema}.community_votes (
                id SERIAL PRIMARY KEY,
                community_id INTEGER NOT NULL,
                election_cycle_date DATE NOT NULL,
                candidate_user_id INTEGER NOT NULL,
                voter_user_id INTEGER NOT NULL,
                voted_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_community_votes_community 
                    FOREIGN KEY (community_id) 
                    REFERENCES {schema}.communities(id) ON DELETE CASCADE,
                CONSTRAINT fk_community_votes_candidate 
                    FOREIGN KEY (candidate_user_id) 
                    REFERENCES {schema}.users(id),
                CONSTRAINT fk_community_votes_voter 
                    FOREIGN KEY (voter_user_id) 
                    REFERENCES {schema}.users(id),
                CONSTRAINT uq_community_vote 
                    UNIQUE (community_id, election_cycle_date, voter_user_id)
            )
        """))
        
        # Indexes for community_votes
        session.execute(text(f"""
            CREATE INDEX IF NOT EXISTS idx_community_vote_candidate 
            ON {schema}.community_votes(candidate_user_id)
        """))
        session.execute(text(f"""
            CREATE INDEX IF NOT EXISTS idx_community_vote_cycle 
            ON {schema}.community_votes(community_id, election_cycle_date)
        """))
        
        # 5. Community activities table
        session.execute(text(f"""
            CREATE TABLE IF NOT EXISTS {schema}.community_activities (
                id SERIAL PRIMARY KEY,
                community_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                activity_date DATE NOT NULL,
                activity_type VARCHAR(20) NOT NULL DEFAULT 'page_view',
                activity_count INTEGER NOT NULL DEFAULT 1,
                last_activity_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_community_activities_community 
                    FOREIGN KEY (community_id) 
                    REFERENCES {schema}.communities(id) ON DELETE CASCADE,
                CONSTRAINT fk_community_activities_user 
                    FOREIGN KEY (user_id) 
                    REFERENCES {schema}.users(id),
                CONSTRAINT uq_community_activity 
                    UNIQUE (community_id, user_id, activity_date, activity_type)
            )
        """))
        
        # Indexes for community_activities
        session.execute(text(f"""
            CREATE INDEX IF NOT EXISTS idx_community_activity_community_date 
            ON {schema}.community_activities(community_id, activity_date)
        """))
        session.execute(text(f"""
            CREATE INDEX IF NOT EXISTS idx_community_activity_user_date 
            ON {schema}.community_activities(user_id, activity_date)
        """))
        
        session.commit()
    
    logger.info(f"✅ Community tables created successfully in schema '{schema}'")
    logger.info("  - communities")
    logger.info("  - community_members")
    logger.info("  - community_leaders")
    logger.info("  - community_votes")
    logger.info("  - community_activities")


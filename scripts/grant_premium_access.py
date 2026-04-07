#!/usr/bin/env python3
"""
Standalone script to grant premium access to users without payment.

This script allows administrators to manually upgrade users to premium tier,
bypassing the payment system. Useful for:
- Beta testers
- Promotional access
- Special cases
- Testing

Usage:
    python scripts/grant_premium_access.py --email user@example.com
    python scripts/grant_premium_access.py --username myuser
    python scripts/grant_premium_access.py --email user@example.com --days 90
    python scripts/grant_premium_access.py --email user@example.com --permanent
"""

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from loguru import logger
from sqlalchemy import text

from macro_mechanics.config import Config
from macro_mechanics.database.models import User, MARKETDATA_SCHEMA
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.auth import SubscriptionTier


def grant_premium_access(
    email: str = None,
    username: str = None,
    days: int = 30,
    permanent: bool = False,
    dry_run: bool = False,
):
    """
    Grant premium access to a user.
    
    Args:
        email: User email address
        username: Username (alternative to email)
        days: Number of days for subscription (ignored if permanent=True)
        permanent: If True, sets subscription to never expire
        dry_run: If True, only shows what would be changed without making changes
    """
    if not email and not username:
        logger.error("Must provide either --email or --username")
        return False
    
    config = Config()
    
    with marketdata_session_scope(config.database) as session:
        # Set search path to schema
        session.execute(text(f"SET search_path TO {MARKETDATA_SCHEMA}"))
        
        # Find user
        if email:
            user = session.query(User).filter(User.email == email).first()
            if not user:
                logger.error(f"User with email '{email}' not found")
                return False
        else:
            user = session.query(User).filter(User.username == username).first()
            if not user:
                logger.error(f"User with username '{username}' not found")
                return False
        
        # Show current status
        logger.info(f"Found user: {user.email} ({user.username})")
        logger.info(f"Current tier: {user.subscription_tier}")
        logger.info(f"Current status: {user.subscription_status}")
        logger.info(f"Current expiry: {user.subscription_expires_at}")
        
        if user.subscription_tier.lower() == "premium":
            logger.warning(f"User is already on premium tier")
            response = input("Continue anyway? (y/n): ")
            if response.lower() != 'y':
                logger.info("Cancelled")
                return False
        
        # Calculate new expiry
        if permanent:
            new_expiry = None
            logger.info("Setting permanent premium access (no expiry)")
        else:
            new_expiry = datetime.now(timezone.utc) + timedelta(days=days)
            logger.info(f"Setting premium access for {days} days (expires: {new_expiry.strftime('%Y-%m-%d %H:%M:%S UTC')})")
        
        if dry_run:
            logger.info("DRY RUN - No changes will be made")
            logger.info(f"Would update:")
            logger.info(f"  - subscription_tier: {user.subscription_tier} -> premium")
            logger.info(f"  - subscription_status: {user.subscription_status} -> active")
            logger.info(f"  - subscription_expires_at: {user.subscription_expires_at} -> {new_expiry}")
            return True
        
        # Update user
        old_tier = user.subscription_tier
        user.subscription_tier = SubscriptionTier.PREMIUM.value
        user.subscription_status = "active"
        user.subscription_expires_at = new_expiry
        user.updated_at = datetime.now(timezone.utc)
        
        session.commit()
        session.refresh(user)
        
        logger.success(f"✓ Successfully upgraded {user.email} to premium tier")
        logger.info(f"  - Tier: {old_tier} -> {user.subscription_tier}")
        logger.info(f"  - Status: {user.subscription_status}")
        logger.info(f"  - Expires: {user.subscription_expires_at or 'Never (permanent)'}")
        
        return True


def list_users(search_term: str = None):
    """List all users, optionally filtered by search term."""
    config = Config()
    
    with marketdata_session_scope(config.database) as session:
        session.execute(text(f"SET search_path TO {MARKETDATA_SCHEMA}"))
        
        query = session.query(User)
        if search_term:
            query = query.filter(
                (User.email.ilike(f"%{search_term}%")) |
                (User.username.ilike(f"%{search_term}%"))
            )
        
        users = query.order_by(User.created_at.desc()).all()
        
        if not users:
            logger.info("No users found")
            return
        
        logger.info(f"\nFound {len(users)} user(s):\n")
        logger.info(f"{'Email':<40} {'Username':<20} {'Tier':<10} {'Status':<12} {'Expires':<20}")
        logger.info("-" * 110)
        
        for user in users:
            expires_str = (
                user.subscription_expires_at.strftime("%Y-%m-%d") 
                if user.subscription_expires_at 
                else "Never"
            )
            logger.info(
                f"{user.email:<40} {user.username:<20} {user.subscription_tier:<10} "
                f"{user.subscription_status:<12} {expires_str:<20}"
            )


def main():
    parser = argparse.ArgumentParser(
        description="Grant premium access to users without payment",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Grant 30 days premium access
  python scripts/grant_premium_access.py --email user@example.com
  
  # Grant 90 days premium access
  python scripts/grant_premium_access.py --email user@example.com --days 90
  
  # Grant permanent premium access
  python scripts/grant_premium_access.py --email user@example.com --permanent
  
  # Use username instead of email
  python scripts/grant_premium_access.py --username myuser
  
  # Dry run (see what would change)
  python scripts/grant_premium_access.py --email user@example.com --dry-run
  
  # List all users
  python scripts/grant_premium_access.py --list
  
  # Search for users
  python scripts/grant_premium_access.py --list --search "john"
        """
    )
    
    parser.add_argument(
        "--email",
        type=str,
        help="User email address"
    )
    parser.add_argument(
        "--username",
        type=str,
        help="Username (alternative to email)"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=30,
        help="Number of days for premium access (default: 30)"
    )
    parser.add_argument(
        "--permanent",
        action="store_true",
        help="Grant permanent premium access (no expiry)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be changed without making changes"
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all users"
    )
    parser.add_argument(
        "--search",
        type=str,
        help="Search term for listing users (used with --list)"
    )
    
    args = parser.parse_args()
    
    # Configure logger
    logger.remove()
    logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
        level="INFO"
    )
    
    if args.list:
        list_users(args.search)
        return
    
    if not args.email and not args.username:
        parser.error("Must provide either --email or --username (or use --list to see users)")
        return
    
    success = grant_premium_access(
        email=args.email,
        username=args.username,
        days=args.days,
        permanent=args.permanent,
        dry_run=args.dry_run,
    )
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()


"""Permission definitions and ACL utilities."""

from enum import Enum
from typing import List, Set, Optional
from sqlalchemy.orm import Session

from macro_mechanics.database.models import User, Permission, UserPermission


class SubscriptionTier(str, Enum):
    """Subscription tier levels."""
    FREE = "free"
    PREMIUM = "premium"


# Feature Permissions
FEATURE_PERMISSIONS = {
    # Economic Plumbing Module (FREE)
    "economic_plumbing:view": {
        "category": "economic_plumbing",
        "description": "View Economic Plumbing (PALS) analysis",
        "free": True,
        "premium": True,
    },
    "economic_plumbing:export": {
        "category": "economic_plumbing",
        "description": "Export Economic Plumbing data",
        "free": False,
        "premium": True,
    },
    
    # Wealth Effect Module (FREE) - "Wealth Dynamics"
    "wealth_effect:view": {
        "category": "wealth_effect",
        "description": "View Wealth Dynamics (Wealth Effect) analysis",
        "free": True,
        "premium": True,
    },
    "wealth_effect:export": {
        "category": "wealth_effect",
        "description": "Export Wealth Dynamics data",
        "free": False,
        "premium": True,
    },
    
    # Yield Curve Module (PREMIUM)
    "yield_curve:view": {
        "category": "yield_curve",
        "description": "View Yield Curve analysis",
        "free": False,
        "premium": True,
    },
    "yield_curve:export": {
        "category": "yield_curve",
        "description": "Export Yield Curve data",
        "free": False,
        "premium": True,
    },
    
    # Money Supply Module (PREMIUM) - "Liquidity Dynamics"
    "money_supply:view": {
        "category": "money_supply",
        "description": "View Liquidity Dynamics (Money Supply) analysis",
        "free": False,
        "premium": True,
    },
    "money_supply:export": {
        "category": "money_supply",
        "description": "Export Liquidity Dynamics data",
        "free": False,
        "premium": True,
    },
    
    # Liquidity Map / Regime Classification (PREMIUM)
    "regime:view": {
        "category": "regime",
        "description": "View Market Dynamics (Liquidity Map) - rule-based regime classifications",
        "free": False,
        "premium": True,
    },
    "regime:history": {
        "category": "regime",
        "description": "View historical regime data",
        "free": False,
        "premium": True,
    },
    
    # RL Regime (PREMIUM)
    "rl_regime:view": {
        "category": "rl_regime",
        "description": "View ML-based regime predictions",
        "free": False,
        "premium": True,
    },
    "rl_regime:history": {
        "category": "rl_regime",
        "description": "View historical RL regime predictions",
        "free": False,
        "premium": True,
    },
    
    # Data Ingestion (Admin only)
    "data:refresh": {
        "category": "data",
        "description": "Trigger data refresh",
        "free": False,
        "premium": False,
    },
    
    # API Access
    "api:unlimited": {
        "category": "api",
        "description": "Unlimited API access",
        "free": False,
        "premium": True,
    },
}


def get_permissions_for_tier(tier: str) -> Set[str]:
    """Get all permissions available for a subscription tier."""
    permissions = set()
    for perm_name, perm_config in FEATURE_PERMISSIONS.items():
        if perm_config.get(tier, False):
            permissions.add(perm_name)
    return permissions


def check_permission(user: Optional[User], permission: str, db: Session) -> bool:
    """
    Check if a user has a specific permission.
    
    Args:
        user: User object (None for anonymous/public)
        permission: Permission name (e.g., "wealth_effect:view")
        db: Database session
        
    Returns:
        True if user has permission, False otherwise
    """
    # Public access check
    if user is None:
        perm_config = FEATURE_PERMISSIONS.get(permission)
        if perm_config:
            return perm_config.get("free", False)
        return False
    
    # Superuser has all permissions
    if user.is_superuser:
        return True
    
    # Check subscription status
    if user.subscription_status != "active":
        # Only allow free tier permissions for inactive subscriptions
        perm_config = FEATURE_PERMISSIONS.get(permission)
        if perm_config:
            return perm_config.get("free", False)
        return False
    
    # Check tier-based permissions
    tier = user.subscription_tier.lower()
    perm_config = FEATURE_PERMISSIONS.get(permission)
    if perm_config:
        has_tier_permission = perm_config.get(tier, False)
    else:
        has_tier_permission = False
    
    # Check for user-specific permission overrides
    user_perm = db.query(UserPermission).join(Permission).filter(
        UserPermission.user_id == user.id,
        Permission.name == permission
    ).first()
    
    if user_perm:
        # Override takes precedence
        return user_perm.granted
    
    return has_tier_permission


def get_user_permissions(user: Optional[User], db: Session) -> Set[str]:
    """Get all permissions for a user."""
    if user is None:
        return get_permissions_for_tier("free")
    
    if user.is_superuser:
        return set(FEATURE_PERMISSIONS.keys())
    
    # Start with tier permissions
    permissions = get_permissions_for_tier(user.subscription_tier.lower())
    
    # Apply user-specific overrides
    user_perms = db.query(UserPermission).join(Permission).filter(
        UserPermission.user_id == user.id
    ).all()
    
    for user_perm in user_perms:
        perm_name = user_perm.permission.name
        if user_perm.granted:
            permissions.add(perm_name)
        else:
            permissions.discard(perm_name)
    
    return permissions


def initialize_permissions(db: Session) -> None:
    """Initialize permissions in the database."""
    from loguru import logger
    
    for perm_name, perm_config in FEATURE_PERMISSIONS.items():
        existing = db.query(Permission).filter(Permission.name == perm_name).first()
        if not existing:
            permission = Permission(
                name=perm_name,
                category=perm_config["category"],
                description=perm_config["description"],
                free_tier=perm_config.get("free", False),
                basic_tier=False,  # No longer used
                premium_tier=perm_config.get("premium", False),
                enterprise_tier=False,  # No longer used
            )
            db.add(permission)
            logger.info(f"Created permission: {perm_name}")
    
    db.commit()
    logger.info("Permissions initialized")


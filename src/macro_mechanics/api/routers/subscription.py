"""Subscription management router for tier management and billing."""

from datetime import datetime, timedelta, timezone
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from loguru import logger

from macro_mechanics.api.dependencies import get_db_session, get_current_active_user
from macro_mechanics.auth import SubscriptionTier, get_user_permissions, get_permissions_for_tier
from macro_mechanics.database.models import User

router = APIRouter(prefix="/subscription", tags=["subscription"])


# =============================================================================
# REQUEST/RESPONSE MODELS
# =============================================================================

class SubscriptionInfo(BaseModel):
    """Current subscription information."""
    tier: str
    status: str
    expires_at: Optional[datetime] = None
    trial_ends_at: Optional[datetime] = None
    is_trial: bool = False
    days_remaining: Optional[int] = None
    permissions: List[str] = []


class TierDetails(BaseModel):
    """Details about a subscription tier."""
    name: str
    display_name: str
    price: Optional[float] = None
    features: List[str] = []
    permissions: List[str] = []


class UpgradeRequest(BaseModel):
    """Request to upgrade subscription tier."""
    tier: str  # basic, premium, enterprise


class CancelRequest(BaseModel):
    """Request to cancel subscription."""
    reason: Optional[str] = None


class SubscriptionHistoryItem(BaseModel):
    """Subscription history entry."""
    tier: str
    status: str
    changed_at: datetime
    changed_by: Optional[str] = None


# =============================================================================
# SUBSCRIPTION TIER DEFINITIONS
# =============================================================================

TIER_DEFINITIONS = {
    "free": {
        "display_name": "Free",
        "price": 0.0,
        "features": [
            "Economic Plumbing (PALS)",
            "Wealth Dynamics (Wealth Effect)",
            "Basic data access",
        ],
    },
    "premium": {
        "display_name": "Premium",
        "price": 13.69,
        "features": [
            "Everything in Free",
            "Yield Curve analysis",
            "Liquidity Dynamics (Money Supply)",
            "Market Dynamics (Liquidity Map)",
            "ML-based regime predictions",
            "Unlimited API access",
        ],
    },
}


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def _check_and_update_subscription_status(user: User, db: Session) -> None:
    """Check if subscription has expired and update status accordingly."""
    now = datetime.now(timezone.utc)
    
    # Check if subscription expired
    if user.subscription_expires_at:
        expires_at = user.subscription_expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        
        if expires_at <= now and user.subscription_status in ["active", "cancelled"]:
            # Subscription expired - downgrade to free
            if user.subscription_tier.lower() != "free":
                logger.info(f"Subscription expired for user {user.email}, downgrading to free tier")
                user.subscription_tier = SubscriptionTier.FREE.value
                user.subscription_status = "expired"
                user.subscription_expires_at = None
                user.updated_at = now
                db.commit()
    
    # Check if trial expired
    if user.trial_ends_at and user.subscription_status == "trial":
        trial_ends = user.trial_ends_at
        if trial_ends.tzinfo is None:
            trial_ends = trial_ends.replace(tzinfo=timezone.utc)
        
        if trial_ends <= now:
            # Trial expired - downgrade to free
            logger.info(f"Trial expired for user {user.email}, downgrading to free tier")
            user.subscription_tier = SubscriptionTier.FREE.value
            user.subscription_status = "expired"
            user.trial_ends_at = None
            user.subscription_expires_at = None
            user.updated_at = now
            db.commit()


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.get("/current", response_model=SubscriptionInfo)
async def get_current_subscription(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db_session),
):
    """Get current subscription information."""
    # Check and update subscription status if expired
    _check_and_update_subscription_status(current_user, db)
    
    # Calculate days remaining
    days_remaining = None
    if current_user.subscription_expires_at:
        expires_at = current_user.subscription_expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        if expires_at > now:
            days_remaining = (expires_at - now).days
        else:
            days_remaining = 0
    
    # Check if in trial
    is_trial = False
    if current_user.trial_ends_at:
        trial_ends = current_user.trial_ends_at
        if trial_ends.tzinfo is None:
            trial_ends = trial_ends.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        is_trial = trial_ends > now and current_user.subscription_status == "trial"
    
    # Get user permissions
    permissions = list(get_user_permissions(current_user, db))
    
    return SubscriptionInfo(
        tier=current_user.subscription_tier,
        status=current_user.subscription_status,
        expires_at=current_user.subscription_expires_at,
        trial_ends_at=current_user.trial_ends_at,
        is_trial=is_trial,
        days_remaining=days_remaining,
        permissions=permissions,
    )


@router.get("/tiers", response_model=List[TierDetails])
async def get_available_tiers(
    db: Session = Depends(get_db_session),
):
    """Get all available subscription tiers with details."""
    tiers = []
    
    for tier_name, tier_def in TIER_DEFINITIONS.items():
        # Get permissions for this tier
        permissions = list(get_permissions_for_tier(tier_name))
        
        tiers.append(TierDetails(
            name=tier_name,
            display_name=tier_def["display_name"],
            price=tier_def["price"],
            features=tier_def["features"],
            permissions=permissions,
        ))
    
    return tiers


@router.post("/upgrade")
async def upgrade_subscription(
    request: UpgradeRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db_session),
):
    """Upgrade user subscription tier - DISABLED until payment integration."""
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Subscription upgrades are currently unavailable. Payment integration is in progress. Please contact support for assistance."
    )


@router.post("/downgrade")
async def downgrade_subscription(
    request: UpgradeRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db_session),
):
    """Downgrade user subscription tier."""
    # Validate tier
    try:
        new_tier = SubscriptionTier(request.tier.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid tier: {request.tier}. Must be one of: free, basic, premium, enterprise"
        )
    
    # Check if downgrade is valid (only premium -> free)
    if new_tier != SubscriptionTier.FREE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Can only downgrade to Free tier"
        )
    
    if current_user.subscription_tier.lower() == "free":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You are already on Free tier"
        )
    
    # Update subscription
    old_tier = current_user.subscription_tier
    current_user.subscription_tier = new_tier.value
    
    # If downgrading to free, set status accordingly
    if new_tier == SubscriptionTier.FREE:
        current_user.subscription_status = "active"  # Free tier is always active
        current_user.subscription_expires_at = None
    else:
        # Keep existing expiry for paid tiers
        current_user.subscription_status = "active"
    
    current_user.updated_at = datetime.now(timezone.utc)
    db.commit()
    
    logger.info(f"User {current_user.email} downgraded from {old_tier} to {new_tier.value}")
    
    return {
        "message": f"Successfully downgraded to {new_tier.value} tier",
        "tier": new_tier.value,
    }


@router.post("/cancel")
async def cancel_subscription(
    request: CancelRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db_session),
):
    """Cancel user subscription (downgrades to free tier at expiry)."""
    if current_user.subscription_tier.lower() == "free":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Free tier subscriptions cannot be cancelled"
        )
    
    # Mark subscription as cancelled (will downgrade to free at expiry)
    old_status = current_user.subscription_status
    current_user.subscription_status = "cancelled"
    current_user.updated_at = datetime.now(timezone.utc)
    db.commit()
    
    logger.info(f"User {current_user.email} cancelled subscription (reason: {request.reason or 'none'})")
    
    return {
        "message": "Subscription cancelled. You will retain access until your current billing period ends.",
        "status": "cancelled",
        "expires_at": current_user.subscription_expires_at,
    }


@router.post("/start-trial")
async def start_trial(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db_session),
):
    """Start a free trial - DISABLED until payment integration."""
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Free trials are currently unavailable. Payment integration is in progress. Please contact support for assistance."
    )


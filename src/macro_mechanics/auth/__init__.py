"""Authentication and authorization module."""

from macro_mechanics.auth.jwt import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
)
from macro_mechanics.auth.permissions import (
    SubscriptionTier,
    FEATURE_PERMISSIONS,
    get_permissions_for_tier,
    check_permission,
    get_user_permissions,
    initialize_permissions,
)
from macro_mechanics.auth.email import (
    generate_verification_token,
    send_verification_email,
    get_verification_expiry,
    get_password_reset_expiry,
    send_password_reset_email,
)

__all__ = [
    "hash_password",
    "verify_password",
    "create_access_token",
    "create_refresh_token",
    "decode_token",
    "SubscriptionTier",
    "FEATURE_PERMISSIONS",
    "get_permissions_for_tier",
    "check_permission",
    "get_user_permissions",
    "initialize_permissions",
    "generate_verification_token",
    "send_verification_email",
    "get_verification_expiry",
    "get_password_reset_expiry",
    "send_password_reset_email",
]


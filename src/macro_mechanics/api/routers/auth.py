"""Authentication router for user login, signup, and token management."""

from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session
from loguru import logger

from macro_mechanics.api.dependencies import get_config, get_db_session, get_current_active_user
from macro_mechanics.auth import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    check_permission,
    get_user_permissions,
    SubscriptionTier,
    generate_verification_token,
    send_verification_email,
    get_verification_expiry,
    get_password_reset_expiry,
    send_password_reset_email,
)
from macro_mechanics.database.models import User, RefreshToken
from macro_mechanics.config import Config

router = APIRouter(prefix="/auth", tags=["authentication"])

# OAuth2 scheme
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


# =============================================================================
# REQUEST/RESPONSE MODELS
# =============================================================================

class SignupRequest(BaseModel):
    """User signup request."""
    email: EmailStr
    username: str
    password: str
    full_name: Optional[str] = None
    company: Optional[str] = None


class LoginRequest(BaseModel):
    """User login request."""
    username: str  # Can be email or username
    password: str


class TokenResponse(BaseModel):
    """JWT token response."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class UserResponse(BaseModel):
    """User information response."""
    id: int
    email: str
    username: str
    subscription_tier: str
    subscription_status: str
    is_active: bool
    is_verified: bool
    full_name: Optional[str] = None
    company: Optional[str] = None
    permissions: list[str]
    
    class Config:
        from_attributes = True


class RefreshTokenRequest(BaseModel):
    """Refresh token request."""
    refresh_token: str


class ChangePasswordRequest(BaseModel):
    """Change password request."""
    current_password: str
    new_password: str


class RequestPasswordResetRequest(BaseModel):
    """Request password reset."""
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    """Reset password with token."""
    token: str
    new_password: str


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def get_user_by_username_or_email(username_or_email: str, db: Session) -> Optional[User]:
    """Get user by username or email."""
    user = db.query(User).filter(
        (User.username == username_or_email) | (User.email == username_or_email)
    ).first()
    return user


# =============================================================================
# AUTHENTICATION ENDPOINTS
# =============================================================================

@router.post("/signup", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    request: SignupRequest,
    db: Session = Depends(get_db_session),
    config: Config = Depends(get_config),
):
    """Create a new user account."""
    # Check if user already exists
    existing_user = get_user_by_username_or_email(request.email, db)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    existing_username = db.query(User).filter(User.username == request.username).first()
    if existing_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already taken"
        )
    
    # Validate password strength
    if len(request.password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 8 characters"
        )
    
    # Generate verification token
    verification_token = generate_verification_token()
    verification_expires = get_verification_expiry()
    
    # Create user
    hashed_password = hash_password(request.password)
    user = User(
        email=request.email,
        username=request.username,
        hashed_password=hashed_password,
        full_name=request.full_name,
        company=request.company,
        subscription_tier=SubscriptionTier.FREE,
        subscription_status="active",
        is_active=True,
        is_verified=False,  # Email verification required
        email_verification_token=verification_token,
        email_verification_sent_at=datetime.now(timezone.utc),
        email_verification_expires_at=verification_expires,
    )
    
    db.add(user)
    db.commit()
    db.refresh(user)
    
    logger.info(f"New user registered: {user.email} ({user.username})")
    
    # Send verification email (async, don't wait for it)
    try:
        # Check if email is configured
        if not config.email.smtp_password:
            logger.warning(
                f"Email not configured: EMAIL_SMTP_PASSWORD not set. "
                f"Verification email not sent to {user.email}. "
                f"User can request resend after configuring email."
            )
        else:
            email_sent = await send_verification_email(
                settings=config.email,
                to_email=user.email,
                username=user.username,
                verification_token=verification_token,
            )
            if email_sent:
                logger.info(f"Verification email sent to {user.email}")
            else:
                logger.warning(f"Failed to send verification email to {user.email}")
    except Exception as e:
        logger.error(f"Error sending verification email to {user.email}: {e}", exc_info=True)
        # Don't fail signup if email fails - user can request resend
    
    # Get user permissions
    permissions = list(get_user_permissions(user, db))
    
    return UserResponse(
        id=user.id,
        email=user.email,
        username=user.username,
        subscription_tier=user.subscription_tier,
        subscription_status=user.subscription_status,
        is_active=user.is_active,
        is_verified=user.is_verified,
        full_name=user.full_name,
        company=user.company,
        permissions=permissions,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db_session),
):
    """Login and get access/refresh tokens."""
    user = get_user_by_username_or_email(form_data.username, db)
    
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )
    
    # Update last login
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    
    # Create tokens
    access_token = create_access_token(data={"sub": user.id, "email": user.email})
    refresh_token_str = create_refresh_token(data={"sub": user.id})
    
    # Store refresh token in database
    refresh_token_expires = datetime.now(timezone.utc) + timedelta(days=30)
    refresh_token_db = RefreshToken(
        user_id=user.id,
        token=refresh_token_str,
        expires_at=refresh_token_expires,
    )
    db.add(refresh_token_db)
    db.commit()
    
    logger.info(f"User logged in: {user.email}")
    
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token_str,
        token_type="bearer",
        expires_in=30 * 60,  # 30 minutes
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    request: RefreshTokenRequest,
    db: Session = Depends(get_db_session),
):
    """Refresh access token using refresh token."""
    payload = decode_token(request.refresh_token)
    if payload is None or payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token"
        )
    
    user_id_str = payload.get("sub")
    if user_id_str is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token"
        )
    
    # Convert string back to int (PyJWT requires sub to be string)
    try:
        user_id = int(user_id_str)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token"
        )
    
    # Verify refresh token exists in database and is not revoked
    refresh_token_db = db.query(RefreshToken).filter(
        RefreshToken.token == request.refresh_token,
        RefreshToken.user_id == user_id,
        RefreshToken.revoked_at.is_(None),
        RefreshToken.expires_at > datetime.now(timezone.utc),
    ).first()
    
    if not refresh_token_db:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not found or expired"
        )
    
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )
    
    # Create new access token
    access_token = create_access_token(data={"sub": user.id, "email": user.email})
    
    return TokenResponse(
        access_token=access_token,
        refresh_token=request.refresh_token,  # Refresh token remains the same
        token_type="bearer",
        expires_in=30 * 60,
    )


@router.post("/logout")
async def logout(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db_session),
):
    """Logout and revoke refresh tokens."""
    # Revoke all refresh tokens for this user
    db.query(RefreshToken).filter(
        RefreshToken.user_id == current_user.id,
        RefreshToken.revoked_at.is_(None),
    ).update({"revoked_at": datetime.now(timezone.utc)})
    db.commit()
    
    logger.info(f"User logged out: {current_user.email}")
    
    return {"message": "Successfully logged out"}


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db_session),
):
    """Get current user information."""
    permissions = list(get_user_permissions(current_user, db))
    
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        username=current_user.username,
        subscription_tier=current_user.subscription_tier,
        subscription_status=current_user.subscription_status,
        is_active=current_user.is_active,
        is_verified=current_user.is_verified,
        full_name=current_user.full_name,
        company=current_user.company,
        permissions=permissions,
    )


@router.get("/permissions")
async def get_my_permissions(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db_session),
):
    """Get current user's permissions."""
    permissions = get_user_permissions(current_user, db)
    return {"permissions": list(permissions)}


@router.post("/verify-email")
async def verify_email(
    token: str = Query(..., description="Email verification token"),
    db: Session = Depends(get_db_session),
):
    """Verify email address using verification token."""
    user = db.query(User).filter(
        User.email_verification_token == token,
    ).first()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification token"
        )
    
    # Check if already verified
    if user.is_verified:
        return {"message": "Email already verified", "already_verified": True}
    
    # Check if token expired
    if user.email_verification_expires_at:
        # Ensure both datetimes are timezone-aware for comparison
        expires_at = user.email_verification_expires_at
        if expires_at.tzinfo is None:
            # If naive, assume it's UTC
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        
        now = datetime.now(timezone.utc)
        if expires_at <= now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification token has expired"
            )
    
    # Mark email as verified
    user.is_verified = True
    user.email_verification_token = None
    user.email_verification_expires_at = None
    db.commit()
    
    logger.info(f"Email verified for user: {user.email}")
    
    return {"message": "Email verified successfully", "already_verified": False}


@router.post("/resend-verification")
async def resend_verification(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db_session),
    config: Config = Depends(get_config),
):
    """Resend email verification email."""
    if current_user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already verified"
        )
    
    # Generate new verification token
    verification_token = generate_verification_token()
    verification_expires = get_verification_expiry()
    
    # Update user with new token
    current_user.email_verification_token = verification_token
    current_user.email_verification_sent_at = datetime.now(timezone.utc)
    current_user.email_verification_expires_at = verification_expires
    db.commit()
    
    # Send verification email
    try:
        email_sent = await send_verification_email(
            settings=config.email,
            to_email=current_user.email,
            username=current_user.username,
            verification_token=verification_token,
        )
        if email_sent:
            logger.info(f"Verification email resent to {current_user.email}")
            return {"message": "Verification email sent successfully"}
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to send verification email"
            )
    except Exception as e:
        logger.error(f"Error sending verification email to {current_user.email}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send verification email"
        )


@router.post("/change-password")
async def change_password(
    request: ChangePasswordRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db_session),
):
    """Change user password."""
    # Verify current password
    if not verify_password(request.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect"
        )
    
    # Validate new password strength
    if len(request.new_password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be at least 8 characters"
        )
    
    # Check if new password is different from current
    if verify_password(request.new_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from current password"
        )
    
    # Hash and update password
    new_hashed_password = hash_password(request.new_password)
    current_user.hashed_password = new_hashed_password
    current_user.updated_at = datetime.now(timezone.utc)
    db.commit()
    
    logger.info(f"Password changed for user: {current_user.email}")
    
    return {"message": "Password changed successfully"}


@router.post("/request-password-reset")
async def request_password_reset(
    request: RequestPasswordResetRequest,
    db: Session = Depends(get_db_session),
    config: Config = Depends(get_config),
):
    """Request a password reset email."""
    # Find user by email
    user = db.query(User).filter(User.email == request.email).first()
    
    # Don't reveal if email exists or not (security best practice)
    # Always return success message, but only send email if user exists
    if user and user.is_active:
        # Generate reset token
        reset_token = generate_verification_token()
        reset_expires = get_password_reset_expiry()
        
        logger.info(f"Generating password reset for {user.email}: token={reset_token[:10]}..., expires={reset_expires} (type: {type(reset_expires)})")
        
        # Update user with reset token
        user.password_reset_token = reset_token
        user.password_reset_sent_at = datetime.now(timezone.utc)
        user.password_reset_expires_at = reset_expires
        db.commit()
        db.refresh(user)  # Refresh to get the actual saved value
        
        logger.info(f"Password reset token saved for {user.email}: expires_at={user.password_reset_expires_at} (type: {type(user.password_reset_expires_at)})")
        
        # Send reset email
        try:
            email_sent = await send_password_reset_email(
                settings=config.email,
                to_email=user.email,
                username=user.username,
                reset_token=reset_token,
            )
            if email_sent:
                logger.info(f"Password reset email sent to {user.email}")
            else:
                logger.warning(f"Failed to send password reset email to {user.email}")
        except Exception as e:
            logger.error(f"Error sending password reset email to {user.email}: {e}")
    
    # Always return success (don't reveal if email exists)
    return {"message": "If an account with that email exists, a password reset link has been sent."}


@router.post("/reset-password")
async def reset_password(
    request: ResetPasswordRequest,
    db: Session = Depends(get_db_session),
):
    """Reset password using reset token."""
    # Find user by reset token
    user = db.query(User).filter(
        User.password_reset_token == request.token,
    ).first()
    
    if not user:
        logger.warning(f"Password reset attempt with invalid token: {request.token[:10]}...")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token"
        )
    
    logger.info(f"Password reset attempt for user: {user.email}")
    logger.info(f"Token expiry from DB: {user.password_reset_expires_at} (type: {type(user.password_reset_expires_at)}, tzinfo: {user.password_reset_expires_at.tzinfo if user.password_reset_expires_at else None})")
    
    # Check if token expired
    if user.password_reset_expires_at:
        expires_at = user.password_reset_expires_at
        original_expires_at = expires_at
        
        # Handle timezone-naive datetimes from database
        if expires_at.tzinfo is None:
            # If naive, assume it's stored as UTC in the database
            expires_at = expires_at.replace(tzinfo=timezone.utc)
            logger.info(f"Converted naive datetime to UTC: {original_expires_at} -> {expires_at}")
        
        now = datetime.now(timezone.utc)
        time_remaining = expires_at - now
        
        logger.info(f"Token expiry check: expires_at={expires_at}, now={now}, time_remaining={time_remaining}")
        logger.info(f"Expired: {expires_at <= now}, seconds remaining: {time_remaining.total_seconds() if time_remaining.total_seconds() > 0 else 'EXPIRED'}")
        
        if expires_at <= now:
            logger.warning(f"Password reset token expired for user: {user.email} (expired {abs(time_remaining)} ago)")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password reset token has expired"
            )
    else:
        logger.warning(f"Password reset token has no expiry date for user: {user.email}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid reset token"
        )
    
    # Validate new password
    if len(request.new_password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 8 characters"
        )
    
    # Hash and update password
    new_hashed_password = hash_password(request.new_password)
    user.hashed_password = new_hashed_password
    user.password_reset_token = None
    user.password_reset_expires_at = None
    user.password_reset_sent_at = None
    user.updated_at = datetime.now(timezone.utc)
    db.commit()
    
    logger.info(f"Password reset for user: {user.email}")
    
    return {"message": "Password reset successfully. You can now login with your new password."}


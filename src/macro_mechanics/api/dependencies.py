"""Dependency injection for FastAPI routes."""

from typing import Optional
from fastapi import HTTPException, Depends, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from macro_mechanics.config import Config
from macro_mechanics.database.session import get_session, get_marketdata_session
from macro_mechanics.database.models import User
from macro_mechanics.auth import check_permission, decode_token

# OAuth2 scheme for optional auth
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

# Global state (managed by lifespan)
_config: Optional[Config] = None


def set_config(config: Config) -> None:
    """Set the global config instance."""
    global _config
    _config = config


def get_config() -> Config:
    """Get the config instance (dependency)."""
    if _config is None:
        raise HTTPException(status_code=503, detail="Config not loaded")
    return _config


def get_db_session():
    """Get a database session (dependency) - uses marketdata schema for auth tables."""
    if _config is None:
        raise HTTPException(status_code=503, detail="Config not loaded")
    from macro_mechanics.database.session import get_marketdata_session
    from sqlalchemy import text
    from macro_mechanics.database.models import MARKETDATA_SCHEMA
    session = get_marketdata_session(_config.database)
    # Set search path to schema for auth tables
    session.execute(text(f"SET search_path TO {MARKETDATA_SCHEMA}"))
    try:
        yield session
    finally:
        session.close()


def get_marketdata_db_session():
    """Get a marketdata database session (dependency) - for macro_series tables."""
    if _config is None:
        raise HTTPException(status_code=503, detail="Config not loaded")
    session = get_marketdata_session(_config.database)
    try:
        yield session
    finally:
        session.close()


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db_session),
) -> User:
    """Get current authenticated user from JWT token."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    payload = decode_token(token)
    if payload is None:
        raise credentials_exception
    
    user_id_str = payload.get("sub")
    if user_id_str is None:
        raise credentials_exception
    
    # Convert string back to int (PyJWT requires sub to be string)
    try:
        user_id = int(user_id_str)
    except (ValueError, TypeError):
        raise credentials_exception
    
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise credentials_exception
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )
    
    return user


async def get_optional_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db_session),
) -> Optional[User]:
    """Get current user if valid token present; otherwise return None (no 401)."""
    if not token:
        return None
    payload = decode_token(token)
    if payload is None:
        return None
    user_id_str = payload.get("sub")
    if user_id_str is None:
        return None
    try:
        user_id = int(user_id_str)
    except (ValueError, TypeError):
        return None
    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        return None
    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Get current active user (additional check for active status)."""
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )
    return current_user


def require_permission(permission: str):
    """
    Dependency factory to require a specific permission.
    
    Usage:
        @router.get("/endpoint")
        async def endpoint(
            user: User = Depends(require_permission("wealth_effect:view")),
            ...
        ):
            ...
    """
    async def permission_checker(
        current_user: User = Depends(get_current_active_user),
        db: Session = Depends(get_db_session),
    ) -> User:
        if not check_permission(current_user, permission, db):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {permission}"
            )
        return current_user
    
    return permission_checker


async def optional_auth(
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db_session),
) -> Optional[User]:
    """
    Dependency to optionally get current user (returns None if not authenticated).
    
    Usage:
        @router.get("/endpoint")
        async def endpoint(
            user: Optional[User] = Depends(optional_auth),
            ...
        ):
            ...
    """
    if not token:
        return None
    
    try:
        from macro_mechanics.auth import decode_token
        from macro_mechanics.database.models import User
        
        payload = decode_token(token)
        if payload is None:
            return None
        
        user_id_str = payload.get("sub")
        if user_id_str is None:
            return None
        try:
            user_id = int(user_id_str)
        except (ValueError, TypeError):
            return None
        
        user = db.query(User).filter(User.id == user_id).first()
        if user and user.is_active:
            return user
        return None
    except Exception:
        return None

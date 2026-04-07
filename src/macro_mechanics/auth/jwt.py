"""JWT token utilities for authentication."""

import os
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
import jwt
import bcrypt
from loguru import logger

# JWT Configuration
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-secret-key-change-in-production")
JWT_ALGORITHM = "HS256"
JWT_ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
JWT_REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("JWT_REFRESH_TOKEN_EXPIRE_DAYS", "30"))


def hash_password(password: str) -> str:
    """
    Hash a password using bcrypt.
    
    Bcrypt has a 72-byte limit, so we first hash with SHA256 to get a fixed 64-character
    hex string (32 bytes), then bcrypt that. This allows passwords of any length.
    """
    # First hash with SHA256 to get fixed 64-character hex string (32 bytes)
    # This ensures we're always under bcrypt's 72-byte limit
    sha256_hash = hashlib.sha256(password.encode('utf-8')).hexdigest()
    # Convert to bytes for bcrypt (64 hex chars = 64 bytes)
    password_bytes = sha256_hash.encode('utf-8')
    # Hash with bcrypt (rounds=12 is a good default)
    hashed = bcrypt.hashpw(password_bytes, bcrypt.gensalt(rounds=12))
    # Return as string
    return hashed.decode('utf-8')


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a password against a hash.
    
    Matches the hash_password function - first SHA256, then bcrypt.
    """
    try:
        # Hash the plain password with SHA256 first
        sha256_hash = hashlib.sha256(plain_password.encode('utf-8')).hexdigest()
        # Convert to bytes
        password_bytes = sha256_hash.encode('utf-8')
        # Verify against the bcrypt hash
        hashed_bytes = hashed_password.encode('utf-8')
        return bcrypt.checkpw(password_bytes, hashed_bytes)
    except Exception as e:
        logger.warning(f"Password verification error: {e}")
        return False


def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token."""
    to_encode = data.copy()
    
    # Ensure 'sub' is a string (PyJWT requirement)
    if "sub" in to_encode:
        to_encode["sub"] = str(to_encode["sub"])
    
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode.update({"exp": expire, "type": "access"})
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    return encoded_jwt


def create_refresh_token(data: Dict[str, Any]) -> str:
    """Create a JWT refresh token."""
    to_encode = data.copy()
    
    # Ensure 'sub' is a string (PyJWT requirement)
    if "sub" in to_encode:
        to_encode["sub"] = str(to_encode["sub"])
    
    expire = datetime.now(timezone.utc) + timedelta(days=JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire, "type": "refresh"})
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    return encoded_jwt


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and verify a JWT token."""
    try:
        # Decode without verification first to check format
        unverified = jwt.decode(token, options={"verify_signature": False})
        
        # If sub is an integer, this is an old token format - reject it
        if "sub" in unverified and not isinstance(unverified["sub"], str):
            logger.warning("Token has invalid subject format (old token format)")
            return None
        
        # Now decode with verification
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        logger.warning("Token has expired")
        return None
    except jwt.InvalidTokenError as e:
        # Check if it's the "Subject must be a string" error
        error_str = str(e)
        if "Subject must be a string" in error_str or "sub" in error_str.lower():
            logger.warning("Token has invalid subject format (old token format)")
        else:
            logger.warning(f"Invalid token: {e}")
        return None


def get_token_expiry(token: str) -> Optional[datetime]:
    """Get the expiry time of a token."""
    payload = decode_token(token)
    if payload and "exp" in payload:
        return datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    return None


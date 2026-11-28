"""Simple JWT auth for MVP.

Passwords: PBKDF2-HMAC-SHA256 with a per-user salt (stdlib only —
avoids passlib/bcrypt version problems on Python 3.12).
Tokens: PyJWT, HS256, 12h expiry. Roles enforced in main.py:
a user may edit only players/matches of their own academy.
"""
import os, hashlib, secrets
from datetime import datetime, timedelta
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from .database import get_db
from .models import User

SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me-before-prod")
ALGORITHM = "HS256"
security = HTTPBearer()


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
    return f"{salt}${h.hex()}"


def verify_password(password: str, hashed: str) -> bool:
    try:
        salt, hexhash = hashed.split("$", 1)
    except ValueError:
        return False
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
    return h.hex() == hexhash


def create_access_token(user_id: int) -> str:
    payload = {"sub": str(user_id),
               "exp": datetime.utcnow() + timedelta(hours=12)}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(creds: HTTPAuthorizationCredentials = Depends(security),
                     db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user = db.query(User).get(int(payload["sub"]))
    except Exception:
        user = None
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Invalid or expired token")
    return user


def require_roles(*roles):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Role not allowed")
        return user
    return checker


def require_same_academy(user: User, academy_id: int):
    """Head/assistant may only touch their own academy."""
    if user.academy_id != academy_id:
        raise HTTPException(status_code=403,
                            detail="You can only edit your own academy's data")

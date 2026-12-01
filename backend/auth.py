"""Simple JWT auth for Cricket Sphere.

Passwords: PBKDF2-HMAC-SHA256 with a per-user salt (stdlib only —
avoids passlib/bcrypt version problems on Python 3.12).
Tokens: PyJWT, HS256, 12h expiry. Roles enforced in main.py:
a user may edit only players/matches of their own academy.

SECRET_KEY: in production (DATABASE_URL is not SQLite, or the RENDER
env var is set) the app refuses to start without SECRET_KEY set in the
environment — there is no hardcoded fallback there. Locally (SQLite,
no RENDER) a dev-only fallback is allowed so `run.bat` / pytest keep
working; set SECRET_KEY in .env for local use too (see .env.example).
Render already has SECRET_KEY set as an env var, so this check passes
there — but note the current Render value is a weak keyboard-pattern
string; Harshith should replace it with a proper random secret.
"""
import os, hashlib, secrets, hmac, time
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from .database import get_db
from .models import User

load_dotenv()

_IS_PROD = bool(os.environ.get("RENDER")) or bool(
    os.environ.get("DATABASE_URL") and not os.environ.get("DATABASE_URL", "").startswith("sqlite")
)
_SECRET_FROM_ENV = os.environ.get("SECRET_KEY")
if _IS_PROD and not _SECRET_FROM_ENV:
    raise RuntimeError(
        "SECRET_KEY env var is required in production (non-SQLite DATABASE_URL or RENDER). "
        "Set it in Render → Environment (and never commit it)."
    )
SECRET_KEY = _SECRET_FROM_ENV or "dev-secret-change-me-before-prod"
ALGORITHM = "HS256"
security = HTTPBearer()

COACH_ROLES = ("academy_head", "head_coach", "assistant_coach", "manager")
ROLE_LABELS = {
    "academy_head": "Academy Head",
    "head_coach": "Head Coach",
    "assistant_coach": "Assistant Coach",
    "manager": "Manager",
    "player": "Player",
    "parent": "Parent",
}

# --- Failed-login rate limiting: 5 failed attempts per minute per (IP, email) ---
# Only failures count, so legitimate repeated logins are never locked out
# (a blanket 5/min limit would break normal use and the test suite).
_RATE_LIMIT_MAX = 5
_RATE_LIMIT_WINDOW = 60  # seconds
_failed_logins: dict = {}


def check_auth_rate_limit(ip: str, email: str):
    key = (ip or "unknown", (email or "").strip().lower())
    now = time.time()
    attempts = [t for t in _failed_logins.get(key, []) if now - t < _RATE_LIMIT_WINDOW]
    _failed_logins[key] = attempts
    if len(attempts) >= _RATE_LIMIT_MAX:
        raise HTTPException(status_code=429, detail="Too many failed login attempts — try again in a minute")


def record_auth_failure(ip: str, email: str):
    key = (ip or "unknown", (email or "").strip().lower())
    _failed_logins.setdefault(key, []).append(time.time())


def clear_auth_failures(ip: str, email: str):
    _failed_logins.pop((ip or "unknown", (email or "").strip().lower()), None)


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
    return hmac.compare_digest(h.hex(), hexhash)


def create_access_token(user_id: int) -> str:
    payload = {"sub": str(user_id),
               "exp": datetime.now(timezone.utc) + timedelta(hours=12)}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(creds: HTTPAuthorizationCredentials = Depends(security),
                     db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user = db.get(User, int(payload["sub"]))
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


def require_private_access(user: User, p):
    """Shared check for private player data (fitness, rehab, tests, PDF).

    Other academies: 403. Player/parent accounts: only their own player.
    """
    if user.academy_id != p.academy_id:
        raise HTTPException(status_code=403,
                            detail="Private player data — own academy only")
    if user.role in ("player", "parent") and user.player_id != p.id:
        raise HTTPException(status_code=403,
                            detail="You can only view your own records")

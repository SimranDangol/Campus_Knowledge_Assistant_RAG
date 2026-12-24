"""
auth.py - JWT Authentication & Authorization for the Campus Knowledge Assistant.

How it works:
1. Users are stored in the PostgreSQL `app_users` table with bcrypt-hashed
   passwords (manage them with `uv run python -m src.seed_users`).
2. Users call POST /token with username + password (OAuth2 password flow).
3. Server returns a JWT; protected endpoints load the user record from the
   database via `get_current_user`, so roles are never trusted from the client.
4. The user's role drives RBAC filtering inside the RAG retriever.

Security notes:
- Passwords are hashed with bcrypt and never stored or logged in plaintext.
- JWTs are signed with HS256 using JWT_SECRET from the environment.
- Token expiry defaults to 60 minutes (TOKEN_EXPIRE_MINUTES).
"""

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import psycopg
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from pydantic import BaseModel

load_dotenv()

logger = logging.getLogger("campus_rag.auth")

# ── Config ──────────────────────────────────────────────────────────────
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").strip().lower()
SECRET_KEY = os.getenv("JWT_SECRET")
if not SECRET_KEY and ENVIRONMENT in {"production", "prod"}:
    raise RuntimeError("JWT_SECRET must be set when ENVIRONMENT is production")
SECRET_KEY = SECRET_KEY or "campus-rag-dev-secret-change-in-prod"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("TOKEN_EXPIRE_MINUTES", "60"))

VALID_ROLES = ("student", "professor", "admin")

# ── Database ────────────────────────────────────────────────────────────
DB_URL = os.getenv("DATABASE_URL", "postgresql://postgres:pass@localhost:5432/postgres")
PSYCOPG_CONN = (
    DB_URL.replace("postgresql+psycopg://", "postgresql://", 1)
    if DB_URL.startswith("postgresql+psycopg://")
    else DB_URL
)

CREATE_USERS_TABLE = """
CREATE TABLE IF NOT EXISTS app_users (
    username TEXT PRIMARY KEY,
    role TEXT NOT NULL CHECK (role IN ('student', 'professor', 'admin')),
    hashed_password TEXT NOT NULL,
    disabled BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

# ── OAuth2 scheme (tells Swagger UI to show a lock icon) ──────────────
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


# ── Password hashing (bcrypt directly) ─────────────────────────────────
def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Check a plaintext password against a bcrypt hash."""
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


# ── Pydantic models ────────────────────────────────────────────────────
class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    username: str
    role: str


class User(BaseModel):
    username: str
    role: str  # student | professor | admin
    disabled: bool = False


class UserInDB(User):
    hashed_password: str


def ensure_users_table() -> None:
    """Create the app_users table if it does not exist yet."""
    with psycopg.connect(PSYCOPG_CONN) as conn:
        conn.execute(CREATE_USERS_TABLE)
        conn.commit()


def get_user(username: str) -> Optional[UserInDB]:
    """Load a user record from the app_users table."""
    try:
        with psycopg.connect(PSYCOPG_CONN) as conn:
            row = conn.execute(
                "SELECT username, role, hashed_password, disabled "
                "FROM app_users WHERE username = %s",
                (username,),
            ).fetchone()
    except psycopg.errors.UndefinedTable:
        logger.error(
            "app_users table does not exist; run `uv run python -m src.seed_users init`"
        )
        return None
    except psycopg.Error:
        logger.exception("user lookup failed for username=%s", username)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="User directory unavailable",
        )
    if row is None:
        return None
    return UserInDB(
        username=row[0],
        role=row[1],
        hashed_password=row[2],
        disabled=row[3],
    )


def authenticate_user(username: str, password: str) -> Optional[UserInDB]:
    """Verify username + password, return user if valid."""
    user = get_user(username)
    if not user:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


# ── User administration (admin-only, called from the API layer) ──────────
def list_users() -> list[dict]:
    """Return all users without password hashes."""
    with psycopg.connect(PSYCOPG_CONN) as conn:
        rows = conn.execute(
            "SELECT username, role, disabled, created_at "
            "FROM app_users ORDER BY username"
        ).fetchall()
    return [
        {
            "username": r[0],
            "role": r[1],
            "disabled": r[2],
            "created_at": r[3].isoformat() if r[3] else None,
        }
        for r in rows
    ]


def create_user(username: str, password: str, role: str) -> None:
    """Insert a new user. Raises ValueError on duplicate username."""
    try:
        with psycopg.connect(PSYCOPG_CONN) as conn:
            conn.execute(
                "INSERT INTO app_users (username, role, hashed_password) "
                "VALUES (%s, %s, %s)",
                (username, role, hash_password(password)),
            )
            conn.commit()
    except psycopg.errors.UniqueViolation:
        raise ValueError(f"User '{username}' already exists")


def update_user(
    username: str,
    role: Optional[str] = None,
    disabled: Optional[bool] = None,
    password: Optional[str] = None,
) -> bool:
    """
    Update role / disabled flag / password for an existing user.
    Returns False when the user does not exist.
    """
    sets, params = [], []
    if role is not None:
        sets.append("role = %s")
        params.append(role)
    if disabled is not None:
        sets.append("disabled = %s")
        params.append(disabled)
    if password is not None:
        sets.append("hashed_password = %s")
        params.append(hash_password(password))
    if not sets:
        return get_user(username) is not None

    params.append(username)
    with psycopg.connect(PSYCOPG_CONN) as conn:
        cur = conn.execute(
            f"UPDATE app_users SET {', '.join(sets)} WHERE username = %s",
            params,
        )
        conn.commit()
        return cur.rowcount > 0


# ── JWT helpers ─────────────────────────────────────────────────────────
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed JWT with an expiry."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


async def get_current_user(token: str = Depends(oauth2_scheme)) -> User:
    """
    FastAPI dependency: decode the JWT from the Authorization header,
    then load the authoritative user record from the database.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = get_user(username)
    if user is None or user.disabled:
        raise credentials_exception
    return user

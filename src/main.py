"""
main.py - FastAPI Web API for the Campus Knowledge Assistant.

Endpoints:
  GET  /            → Service info
  GET  /health      → Health check incl. database connectivity
  GET  /app         → Interactive web UI
  POST /token       → OAuth2 password login, returns JWT (rate limited)
  POST /ask         → Protected: answer a question (rate limited)
  POST /ask/graph   → Protected: answer via the LangGraph pipeline
  GET  /me          → Current authenticated user profile

The user's role is loaded from the app_users table on every request (the JWT
only carries the username), so RBAC cannot be bypassed by forging token claims.
Every response carries an X-Request-ID header for log correlation.

Run with:  uv run uvicorn src.main:app --host 127.0.0.1 --port 8080
Docs at:   http://127.0.0.1:8080/docs
"""

import logging
import os
import time
import uuid
from pathlib import Path
from typing import Optional

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field, field_validator
from groq import RateLimitError as GroqRateLimitError
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from src.auth import (
    Token,
    User,
    VALID_ROLES,
    authenticate_user,
    create_access_token,
    create_user,
    get_current_user,
    list_users,
    update_user,
)
from src.chain import Citation, ask
from src.graph import ask_graph
from src.retrieval import PSYCOPG_CONN

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("campus_rag.api")

FRONTEND_FILE = Path(__file__).resolve().parent.parent / "frontend" / "index.html"

# ── Rate limiting ───────────────────────────────────────────────────────
# Limits are read from the environment on every request (callables) so they
# can be tuned per deployment without a rebuild.
limiter = Limiter(key_func=get_remote_address, default_limits=[])


def _login_limit() -> str:
    return os.getenv("RATE_LIMIT_LOGIN", "5/minute")


def _ask_limit() -> str:
    return os.getenv("RATE_LIMIT_ASK", "30/minute")

# ── App init ────────────────────────────────────────────────────────────
app = FastAPI(
    title="Campus Knowledge Assistant",
    description=(
        "RAG assistant over university documents with role-based access, "
        "hybrid search, and JWT authentication."
    ),
    version="1.0.0",
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ── CORS Middleware ────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:8080,http://127.0.0.1:8080",
        ).split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)


# ── Request context middleware ──────────────────────────────────────────
@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    """Assign an X-Request-ID to every request and emit an access log line."""
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "request_id=%s %s %s failed",
            request_id,
            request.method,
            request.url.path,
        )
        raise
    elapsed_ms = (time.perf_counter() - start) * 1000
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "request_id=%s %s %s -> %s %.1fms",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


# ── Request / Response schemas ──────────────────────────────────────────
class QuestionRequest(BaseModel):
    """
    JSON body for /ask:
    {
        "question": "What is the minimum attendance?",
        "use_graph": false
    }
    The role is automatically extracted from the JWT token.
    """

    question: str = Field(min_length=1, max_length=2000)
    use_graph: bool = Field(
        default=False,
        description="Whether to execute query through Upgrade 11 LangGraph state machine",
    )

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        question = value.strip()
        if not question:
            raise ValueError("Question must not be blank")
        return question


class AskResponse(BaseModel):
    """Structured response from /ask."""

    found: bool
    answer: str
    citations: list[Citation]
    role: str
    chunks_retrieved: int
    pipeline: str = Field(
        default="chain",
        description="Execution engine ('chain' or 'langgraph')",
    )


# ── Admin user-management schemas ───────────────────────────────────────
class UserCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    role: str

    @field_validator("role")
    @classmethod
    def valid_role(cls, value: str) -> str:
        if value not in VALID_ROLES:
            raise ValueError(f"role must be one of {VALID_ROLES}")
        return value


class UserUpdateRequest(BaseModel):
    role: Optional[str] = None
    disabled: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)

    @field_validator("role")
    @classmethod
    def valid_role(cls, value):
        if value is not None and value not in VALID_ROLES:
            raise ValueError(f"role must be one of {VALID_ROLES}")
        return value


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Dependency: only admin-role users may manage accounts."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required",
        )
    return current_user


# ── Routes ──────────────────────────────────────────────────────────────
@app.get("/")
def root():
    """Service info."""
    return {
        "service": "Campus Knowledge Assistant",
        "version": "1.0.0",
        "auth": "JWT (POST /token)",
        "app": "/app",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
def health_check():
    """Liveness/readiness probe: reports API and database connectivity."""
    try:
        with psycopg.connect(PSYCOPG_CONN, connect_timeout=2) as conn:
            conn.execute("SELECT 1")
        database = "ok"
    except Exception:
        database = "unavailable"
    return {"status": "ok", "database": database, "version": "1.0.0"}


@app.get("/app", response_class=HTMLResponse)
def serve_app():
    """Serves the interactive web UI."""
    if FRONTEND_FILE.exists():
        return HTMLResponse(content=FRONTEND_FILE.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Frontend not found</h1>", status_code=404)


def _langfuse_config() -> dict | None:
    keys = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")
    configured = [bool(os.getenv(key)) for key in keys]
    if not any(configured):
        return None
    if not all(configured):
        raise RuntimeError("Set both Langfuse public and secret keys to enable tracing")

    try:
        from langfuse.langchain import CallbackHandler
    except ImportError as exc:
        raise RuntimeError(
            "Langfuse tracing is configured but the observability extra is not installed"
        ) from exc

    return {"callbacks": [CallbackHandler()]}


@app.post("/token", response_model=Token)
@limiter.limit(_login_limit)
async def login(request: Request, form_data: OAuth2PasswordRequestForm = Depends()):
    """
    OAuth2 password flow: exchange username + password for a JWT.

    Users are managed in the app_users table — see `src.seed_users`.
    """
    user = authenticate_user(form_data.username, form_data.password)
    if not user:
        logger.warning("login_failed username=%s", form_data.username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(
        data={"sub": user.username}
    )
    logger.info("login_success username=%s role=%s", user.username, user.role)
    return {"access_token": access_token, "token_type": "bearer"}


@app.post("/ask", response_model=AskResponse)
@limiter.limit(_ask_limit)
async def ask_endpoint(
    request: Request,
    q: QuestionRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Ask a question to the Campus Knowledge Assistant.

    The user's role is loaded from the app_users table (not the JWT):
      - student (level 1): public documents only
      - professor (level 2): + faculty-only documents
      - admin (level 3): all documents including disciplinary reports

    Returns a structured answer with citations and retrieval metadata.
    """
    try:
        if q.use_graph:
            result, docs = ask_graph(
                q.question,
                current_user.role,
                config=_langfuse_config(),
            )
            pipeline_name = "langgraph"
        else:
            result, docs = ask(
                q.question,
                current_user.role,
                config=_langfuse_config(),
            )
            pipeline_name = "chain"
    except GroqRateLimitError:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="LLM provider rate limit reached — retry in a few seconds",
        )

    return AskResponse(
        found=result.found,
        answer=result.answer,
        citations=[c.model_dump() for c in result.citations],
        role=current_user.role,
        chunks_retrieved=len(docs),
        pipeline=pipeline_name,
    )


@app.post("/ask/graph", response_model=AskResponse)
@limiter.limit(_ask_limit)
async def ask_graph_endpoint(
    request: Request,
    q: QuestionRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Execute queries via the LangGraph state machine (retrieve → grade → answer/refuse).
    """
    try:
        result, docs = ask_graph(
            q.question,
            current_user.role,
            config=_langfuse_config(),
        )
    except GroqRateLimitError:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="LLM provider rate limit reached — retry in a few seconds",
        )
    return AskResponse(
        found=result.found,
        answer=result.answer,
        citations=[c.model_dump() for c in result.citations],
        role=current_user.role,
        chunks_retrieved=len(docs),
        pipeline="langgraph",
    )


@app.get("/me")
async def read_users_me(current_user: User = Depends(get_current_user)):
    """Return the current authenticated user's profile."""
    return {"username": current_user.username, "role": current_user.role}


# ── Admin user management ───────────────────────────────────────────────
@app.get("/admin/users")
async def admin_list_users(admin: User = Depends(require_admin)):
    """List all registered users (admin only)."""
    return {"users": list_users()}


@app.post("/admin/users", status_code=201)
async def admin_create_user(
    body: UserCreateRequest,
    admin: User = Depends(require_admin),
):
    """Create a new user account (admin only)."""
    try:
        create_user(body.username, body.password, body.role)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    logger.info("admin_created_user actor=%s username=%s role=%s",
                admin.username, body.username, body.role)
    return {"username": body.username, "role": body.role}


@app.patch("/admin/users/{username}")
async def admin_update_user(
    username: str,
    body: UserUpdateRequest,
    admin: User = Depends(require_admin),
):
    """
    Update a user's role, disabled flag, or password (admin only).
    An admin cannot disable their own account.
    """
    if username == admin.username and body.disabled is True:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot disable your own account",
        )
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update",
        )
    if not update_user(username, **updates):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="User not found")
    logger.info("admin_updated_user actor=%s target=%s fields=%s",
                admin.username, username, sorted(updates))
    return {"username": username, "updated": sorted(updates)}

# Campus Knowledge Assistant

[![CI](https://github.com/SimranDangol/Campus_Knowledge_Assistant_RAG/actions/workflows/ci.yml/badge.svg)](https://github.com/SimranDangol/Campus_Knowledge_Assistant_RAG/actions/workflows/ci.yml)

A production-grade Retrieval-Augmented Generation (RAG) service designed for querying university policies, course catalogs, and administrative handbooks. It features database-level Role-Based Access Control (RBAC), hybrid search (PGVector + PostgreSQL full-text search) with cross-encoder reranking, policy versioning, rate limiting, structured request logging, and an interactive UI.

## Overview

University policy documents require strict access control and deterministic citation backing. Students should not be able to retrieve confidential faculty grading guides or disciplinary committee records, and queries must always resolve to the most recent policy version without discarding historical audit trails.

This system addresses these requirements by enforcing permission and version filters directly inside the PostgreSQL query engine, ensuring restricted chunks never leave the database. User credentials live in a Postgres `app_users` table managed through a CLI — no credentials are hardcoded anywhere in the codebase.

## System Architecture

```
                                [PDF Documents]
                                       │
                              [Docling Parser]
                        (Table-aware Hybrid Chunker)
                                       │
                         [Metadata Registry & Versioning]
                        (access_level, is_current, page)
                                       │
                      ┌────────────────┴────────────────┐
                      ▼                                 ▼
             [BGE Embeddings]                 [PostgreSQL GIN FTS]
                      │                                 │
                      └────────────────┬────────────────┘
                                       ▼
                       [PostgreSQL 16 + pgvector Store]
                                       │
═══════════════════════════════════════╪═══════════════════════════════════════
                                Runtime Query
═══════════════════════════════════════╪═══════════════════════════════════════
                                       │
    [Client / Web UI] ──► [Rate Limiter] ──► [JWT Auth → app_users table]
                                       │
                      ┌────────────────┴────────────────┐
                      ▼                                 ▼
           [Vector Similarity]                 [Keyword Search]
           (access_level <= role)             (access_level <= role)
           (is_current = true)                (is_current = true)
                      │                                 │
                      └────────────────┬────────────────┘
                                       ▼
                          [Ensemble Retriever (RRF)]
                                       │
                         [BGE Cross-Encoder Reranker]
                                       │
                         ┌─────────────┴─────────────┐
                    (Docs Found)                 (No Docs)
                         │                           │
                         ▼                           ▼
                 [Groq LLM (Qwen)]          [Refusal Shortcut]
                         │                 ("No information...")
                         ▼
             [Structured CampusAnswer]
          (found, answer, citations)
```

## Core Features

- **Hybrid Retrieval with Cross-Encoder Reranking**: Combines dense vector similarity (`BAAI/bge-small-en-v1.5`) via `pgvector` with keyword search (`websearch_to_tsquery` over a GIN index). Results are merged via Reciprocal Rank Fusion (RRF) and scored through a `bge-reranker-base` cross-encoder.
- **Database-Level RBAC**: Permission filtering (`access_level <= user_level`) is applied in SQL `WHERE` clauses for both dense and keyword retrieval. Unauthorized text never enters application memory or LLM context windows. Roles are re-read from the `app_users` table on every request — the JWT only carries the username.
- **Temporal Policy Versioning**: Superseded documents are preserved for auditability with `is_current = false`. Ingestion automatically identifies and flags older versions within the same document family.
- **Refusal Short-Circuit**: If retrieval yields 0 authorized chunks, the pipeline returns a structured refusal immediately without invoking the LLM, reducing latency and avoiding hallucinations.
- **LangGraph State Machine**: Conditional query execution via an agentic state graph (`retrieve` → `grade/route` → `generate` / `refuse`) through `/ask/graph` or the UI toggle.
- **Production API Hardening**: Per-IP rate limiting on `/token` and `/ask` (slowapi), bcrypt password hashing, request-ID tracing on every response (`X-Request-ID`), structured access logs, a `/health` probe with database connectivity check, prompt-injection guard in the system prompt, and a non-root container user.
- **Observability**: Optional distributed tracing via Langfuse callbacks.

## Design Decisions

**Why enforce RBAC inside SQL instead of filtering in application code?**
The obvious approach — retrieve everything, then drop unauthorized chunks in Python — leaks restricted text into application memory and, worse, into the LLM context window if a bug skips the filter. Pushing `access_level <= role_level AND is_current` into the `WHERE` clause of *both* retrievers means unauthorized content never leaves Postgres. The database is the security boundary, not the application.

**Why hybrid retrieval + RRF + cross-encoder reranking?**
Dense embeddings understand semantics but miss exact identifiers ("Form F-12", "CS-301"); keyword FTS nails exact tokens but misses paraphrases. Reciprocal Rank Fusion merges both rankings without tuning score scales, and the cross-encoder reranker then re-scores the fused candidate set against the actual query — recovering precision that embedding similarity alone loses. The cost is latency (~100-300ms on CPU), which is why reranking is env-toggleable.

**Why a refusal short-circuit instead of always calling the LLM?**
When zero authorized chunks are retrieved, the correct answer is "I don't have that information" — deterministically. Skipping the LLM eliminates hallucination risk on out-of-scope queries *and* avoids paying inference cost for refusals. The LangGraph pipeline makes this explicit as a routing decision rather than an implicit `if`.

**Why re-read the user role from the database on every request?**
Embedding the role in the JWT is faster but stale — a demoted professor keeps professor access until token expiry, and role changes require re-issuing tokens. Looking up `app_users` per request costs one indexed SELECT and makes the DB the single source of truth. The JWT only proves *who* you are, never *what you may access*.

**Why LangGraph when a chain works?**
The chain (`retrieve → generate`) is the production path. LangGraph makes the retrieve → grade → route → answer/refuse flow explicit, inspectable, and extensible (e.g., adding a query-rewrite or self-correction node later doesn't restructure the pipeline). It's opt-in per request so latency-sensitive callers can use the chain.

## Engineering Challenges

- **Docling page provenance**: table-aware chunks can span pages, and citations must point at a real page. The ingester validates that every chunk carries `page_no` provenance and fails loudly rather than storing uncitable content.
- **Policy versioning without losing audit trails**: superseded documents can't just be deleted (audit requirement) but must never be retrieved (correctness). Solved with `is_current` metadata enforced in SQL — old versions stay queryable for audits but invisible to retrieval.
- **Unauthenticated cost abuse**: `/ask` invokes a paid LLM. Per-IP rate limits on both `/token` (brute-force) and `/ask` (cost abuse) are enforced before any expensive work runs.
- **Secrets in a portfolio repo**: no credentials are hardcoded — users live in Postgres, secrets come from env vars, `.env` is gitignored, and `ENVIRONMENT=production` refuses to boot without a real `JWT_SECRET`.
- **Container hardening**: the image runs as a non-root user, uses `--frozen` lockfile installs for reproducible builds, and binds `${PORT}` for platform portability.
- **Windows dev environment quirks**: HF cache symlink warnings and console encoding are handled explicitly so ingestion works cross-platform.

## RBAC Roles

| Role | Access Level | Permitted Scope |
|---|---|---|
| `student` | 1 | Public student handbook, attendance policy, exam regulations, fee structure |
| `professor` | 2 | Level 1 docs + confidential faculty grading guidelines |
| `admin` | 3 | All documents including disciplinary committee records |

## User Management

Credentials are stored in the Postgres `app_users` table — nothing is hardcoded. Users can be managed two ways:

**Admin UI** — sign in as an admin and the web UI shows a User Management panel: create users, change roles, disable/enable accounts, and reset passwords. Backed by admin-only endpoints (`GET/POST /admin/users`, `PATCH /admin/users/{username}`) that return 403 for non-admin roles.

**CLI** — initialize the table and manage users from the terminal:

```bash
# One-time: create the table
uv run python -m src.seed_users init

# Create a user (prompts for password twice, stores a bcrypt hash)
uv run python -m src.seed_users create --username alice --role student
uv run python -m src.seed_users create --username bob --role professor
uv run python -m src.seed_users create --username carol --role admin

# List users
uv run python -m src.seed_users list
```

Re-running `create` for an existing username resets the password and role.

## Local Development

### Prerequisites
- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager
- Docker (for local PostgreSQL + pgvector) or a hosted Postgres instance (e.g., Supabase, Neon)

### 1. Installation
```bash
git clone https://github.com/SimranDangol/Campus_Knowledge_Assistant_RAG.git
cd Campus_Knowledge_Assistant_RAG
uv sync --extra observability
```

### 2. Configure Environment (`.env`)
Create a `.env` file in the project root (see `.env.example` for all options):
```env
GROQ_API_KEY="your-groq-api-key"
DATABASE_URL="postgresql://postgres:password@localhost:5432/postgres"
JWT_SECRET="development-secret-key"
```

Key variables:

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `DATABASE_URL` | yes | — | Postgres + pgvector connection string |
| `GROQ_API_KEY` | yes | — | LLM provider key |
| `JWT_SECRET` | prod | dev fallback | JWT signing secret (mandatory when `ENVIRONMENT=production`) |
| `ENVIRONMENT` | no | `development` | Set `production` to enforce strict secret checks |
| `CORS_ORIGINS` | no | localhost:8080 | Comma-separated allowed origins |
| `RATE_LIMIT_LOGIN` | no | `5/minute` | Login attempts per IP |
| `RATE_LIMIT_ASK` | no | `30/minute` | Queries per IP |
| `RERANKER_ENABLED` | no | `true` | Cross-encoder reranking stage |
| `LANGFUSE_*` | no | — | Distributed tracing keys |

### 3. Database Setup (Docker)
```bash
docker run -d --name pgvector -e POSTGRES_PASSWORD=password -p 5432:5432 pgvector/pgvector:pg16
```

### 4. Document Ingestion & User Setup
```bash
# Parse and ingest the registered policy PDFs
uv run python src/ingest.py

# Create the users table and at least one user
uv run python -m src.seed_users init
uv run python -m src.seed_users create --username alice --role student
```
*(To regenerate the synthetic PDF documents from source, run `uv run python src/generate_pdfs.py` beforehand.)*

### 5. Running the Application
```bash
# Terminal 1 — FastAPI backend (also serves a minimal built-in UI at /app)
uv run uvicorn src.main:app --host 127.0.0.1 --port 8080

# Terminal 2 — React frontend (optional, the production UI)
cd web && npm install && npm run dev
```

- React UI: http://localhost:3000
- Built-in UI: http://127.0.0.1:8080/app
- Interactive API Docs: http://127.0.0.1:8080/docs
- Health check: http://127.0.0.1:8080/health

## Testing & Evaluation

### Automated Tests
38 deterministic tests covering RBAC filters, versioning, API auth, rate limiting, admin endpoints, and graph routing (no external LLM or database required):
```bash
uv run pytest -v
```

### 50-Question Benchmark
Evaluate retrieval precision, citations, and refusal correctness:
```bash
uv run python src/evaluate.py
```

**Latest benchmark results** (Groq `qwen/qwen3.8-27b`, CPU reranker, Supabase Postgres):

| Category | Passed / Total | Accuracy |
|---|---|---|
| exact_match (codes like F-12, CS-301) | 8/8 | 100% |
| restricted (RBAC refusals) | 10/10 | 100% |
| not_covered (out-of-domain refusals) | 8/8 | 100% |
| normal policy questions | 7/8 | 87.5% |
| outdated_vs_new (versioning) | 7/8 | 87.5% |
| table (fee-structure lookups) | 3/8 | 37.5% |
| **Overall** | **43/50** | **86%** |

The weak category is structured-table retrieval — diagnosed as a chunking problem: Docling splits fee tables into row fragments that lose their header context, so hybrid search surfaces the wrong row for exact numeric lookups. Known limitation; mitigations include table-aware chunk headers (repeating column names per chunk) and a table-specific retrieval boost.

With Ragas LLM-judge metrics (faithfulness, answer relevance, context precision/recall):
```bash
uv run --extra evaluation python src/evaluate.py --ragas
```

## Deployment

The project is split into two deployables:

- **`web/`** — Next.js + React frontend (static site, deploys to Vercel)
- **backend** — FastAPI + RAG pipeline (Docker container, deploys to Render or any container host)

### Backend (Render / container host)

```bash
docker build -t campus-rag .
docker run -p 8080:7860 --env-file .env campus-rag
```

The container binds `${PORT}` when set and runs as a non-root user. Set env vars `DATABASE_URL`, `GROQ_API_KEY`, `JWT_SECRET`, `ENVIRONMENT=production`, and `CORS_ORIGINS` including your frontend origin.

#### Resource-constrained hosts (e.g. Render free tier, 512MB RAM)

Query-time models run through **ONNX Runtime via FastEmbed** — no PyTorch — keeping the footprint around ~400MB:

- Embeddings: `BAAI/bge-small-en-v1.5` (ONNX, ~90MB)
- Reranker: env-configurable via `RERANKER_MODEL`. The full `BAAI/bge-reranker-base` ONNX (~1.1GB) exceeds 512MB instances — the live demo overrides it with the smaller `Xenova/ms-marco-MiniLM-L-6-v2` (~90MB). `RERANKER_ENABLED=false` disables reranking entirely if needed.
- Document embeddings are produced once at ingest time (dev-only `sentence-transformers`/`langchain-huggingface` deps, excluded from the production image via `uv sync --no-dev`), so the container never loads torch.
- Expect a cold start of ~30-60s on free tiers (instance spin-up + first-request model load); subsequent queries are warm.

### Frontend (Vercel)

```bash
cd web
vercel        # or connect the repo in the Vercel dashboard
```

Set `NEXT_PUBLIC_API_URL` to the backend's public URL (e.g. `https://campus-rag.onrender.com`). See `web/.env.example`.

### Before going live
1. Provision Postgres with `pgvector` (Neon, Supabase, or RDS).
2. Set all required env vars — `ENVIRONMENT=production` refuses to boot without `JWT_SECRET`.
3. Run ingestion and user seeding against the production database:
   ```bash
   DATABASE_URL=<prod-url> uv run python src/ingest.py
   DATABASE_URL=<prod-url> uv run python -m src.seed_users init
   DATABASE_URL=<prod-url> uv run python -m src.seed_users create --username <name> --role <role>
   ```
4. Add the Vercel domain to the backend's `CORS_ORIGINS`.

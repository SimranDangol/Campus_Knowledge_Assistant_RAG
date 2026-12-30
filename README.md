# Campus Knowledge Assistant

[![CI](https://github.com/SimranDangol/Campus_Knowledge_Assistant_RAG/actions/workflows/ci.yml/badge.svg)](https://github.com/SimranDangol/Campus_Knowledge_Assistant_RAG/actions/workflows/ci.yml)

Ask questions about campus policies and get answers grounded in university documents, with page citations and role-based access.

**Benchmark:** 46/50 on a 50-question evaluation set, including **10/10 restricted-query cases**; table lookups improved from 3/8 to 7/8 after table-aware chunking and fixing gaps in the test documents.

## Live Demo

- **Web app:** [campus-rag-web-lake.vercel.app](https://campus-rag-web-lake.vercel.app/)
- **API health:** [campus-rag.onrender.com/health](https://campus-rag.onrender.com/health)
- **API docs:** [campus-rag.onrender.com/docs](https://campus-rag.onrender.com/docs)

## Working Examples

Both screenshots show real student answers with source citations: the standard chain on the left and LangGraph agent mode on the right.

<p align="center">
  <img src="./web/public/campus-assistant-working.png" width="300" alt="Standard chain answer with question and citation" />
  <img src="./web/public/campus-assistant-agent-mode.png" width="300" alt="LangGraph agent-mode answer with citation and engine label" />
</p>

## What It Does

- Answers questions about attendance, exams, fees, handbooks, and other campus policies.
- Shows the source document and page for each supported answer.
- Keeps restricted documents out of retrieval results based on the signed-in user's role.
- Supports current and superseded policy versions without deleting the audit history.
- Refuses to answer when no authorized source supports a response.

## How a Question Is Answered

1. **Sign in:** FastAPI issues a JWT; the user's current role is loaded from PostgreSQL.
2. **Retrieve:** PostgreSQL combines vector search (`pgvector`) with keyword search (full-text search).
3. **Filter:** Role permissions and current-document rules are applied in the database query.
4. **Rerank:** Reciprocal Rank Fusion combines results, then a cross-encoder improves their ordering.
5. **Respond:** The assistant generates a cited answer, or returns a refusal when it finds no usable sources.

### Agent mode

- **Default (`CHAIN`):** retrieves documents and generates an answer.
- **Agent mode (`LANGGRAPH`):** uses a LangGraph flow to retrieve, grade and route results, then answer or refuse.
- Enable it with the **Use agentic mode** checkbox. It is an alternate orchestration path, not an unrestricted agent with outside tools.

## Architecture

```mermaid
flowchart LR
    PDFs[Policy PDFs] --> INGEST[Docling ingestion]
    INGEST --> STORE[(PostgreSQL and pgvector)]
    USER[Next.js web app] --> API[FastAPI]
    API --> AUTH[(app_users)]
    API --> SEARCH[Role-filtered hybrid search]
    STORE --> SEARCH
    SEARCH --> RERANK[Reciprocal Rank Fusion and reranker]
    RERANK --> ROUTE{Selected pipeline}
    ROUTE --> CHAIN[CHAIN]
    ROUTE --> GRAPH[LANGGRAPH]
    CHAIN --> RESULT[Cited answer or refusal]
    GRAPH --> RESULT
```

### Simplified data model

```mermaid
erDiagram
    APP_USERS {
        string username PK
        string role
        string hashed_password
        boolean disabled
        datetime created_at
    }
    LANGCHAIN_PG_COLLECTION {
        uuid uuid PK
        string name
    }
    LANGCHAIN_PG_EMBEDDING {
        string id PK
        uuid collection_id FK
        vector embedding
        text document
        jsonb cmetadata
    }
    LANGCHAIN_PG_COLLECTION ||--o{ LANGCHAIN_PG_EMBEDDING : contains
```

The vector-store tables are managed by `langchain-postgres`. Chunk metadata stores fields such as source, page, `access_level`, and `is_current`; retrieval applies those filters at query time. User roles are looked up separately from `app_users`.

## Access and Accounts

- There is **no public sign-up**. Ask a campus administrator to create an account.
- Administrators assign roles; users cannot grant themselves professor or admin access.
- Admins can create users, change roles, disable accounts, and reset passwords in **User Management**.
- The CLI can also initialize and manage users:

  ```bash
  uv run python -m src.seed_users init
  uv run python -m src.seed_users create --username alice --role student
  uv run python -m src.seed_users create --username bob --role professor
  uv run python -m src.seed_users create --username carol --role admin
  uv run python -m src.seed_users list
  ```

- The hosted demo has demo-account buttons on the sign-in page. These are for evaluation only; use separately provisioned accounts for real deployments.

### Roles

| Role | Access |
|---|---|
| `student` | Public student handbook, attendance, exam, and fee documents |
| `professor` | Student documents plus faculty grading guidance |
| `admin` | All documents, including disciplinary reports |

## Technical Highlights

- **Backend:** Python 3.11+, FastAPI, Pydantic, LangChain, and LangGraph.
- **Frontend:** Next.js 16, React 19, and TypeScript.
- **Data:** PostgreSQL 16 with `pgvector` and a GIN full-text-search index.
- **Ingestion:** Docling parses PDFs into chunks with page and access metadata; tables are emitted as separate header-complete markdown chunks so rows never lose their column context.
- **Retrieval:** `BAAI/bge-small-en-v1.5` embeddings, hybrid search, Reciprocal Rank Fusion, and configurable reranking.
- **Generation:** Groq-hosted Qwen model, configured with `GROQ_API_KEY`.
- **Operations:** Docker, rate limits, structured request logs, request IDs, and optional Langfuse tracing.

## Why This Stack

- **Python:** the project depends on Python's document-processing, embedding, and retrieval ecosystem.
- **FastAPI and Pydantic:** provide typed request/response models, validation, and interactive OpenAPI docs for the backend.
- **PostgreSQL with `pgvector`:** keeps user records, vector search, full-text search, and access metadata in one database. SQL filters are the permission boundary.
- **Next.js, React, and TypeScript:** provide an interactive UI with typed calls to the API.
- **LangGraph:** makes the optional retrieve/grade/route/refuse workflow explicit while keeping the simpler chain available.
- **FastEmbed and ONNX:** reduce query-time model memory use on resource-constrained hosts.

## Security and Design Choices

- **Enforce permissions in SQL.** Both vector and keyword retrieval filter by role and current document version before restricted text reaches the application or model.
- **Read roles from PostgreSQL on each request.** JWTs identify the user; they are not the source of truth for permissions.
- **Keep version history.** Older policies remain auditable but are excluded from current-answer retrieval.
- **Avoid unsupported answers.** If retrieval finds no authorized evidence, the API can refuse without calling the LLM.
- **Limit API abuse.** Login and question endpoints are rate-limited; passwords are stored as bcrypt hashes.
- **Harden the container.** The image runs as a non-root user and uses the lockfile for reproducible installs.

## Challenges and Fixes

- **Keeping citations trustworthy:** PDF chunks can span pages, so ingestion preserves page provenance and rejects chunks that cannot be cited.
- **Getting table answers right:** the benchmark exposed weak table lookups (3/8). Two fixes landed: Docling tables are now emitted as dedicated chunks with their section heading and full markdown header row (rows are never split from their columns), and the fee schedule was expanded after the benchmark revealed it lacked data the questions referenced (postgraduate fees, examination fee, late-payment fee, caution deposit). Table lookups improved to 7/8.
- **Fitting models on a small host:** loading full PyTorch models was too expensive for a 512 MB deployment. Query-time embeddings and reranking use ONNX/FastEmbed, with a smaller configurable reranker for the live service.
- **Making local sign-in reach the deployed API:** the UI initially tried `127.0.0.1:8080` even though the API was hosted remotely. A development-only Next.js rewrite now proxies `/api/campus-backend/*` to the hosted API and avoids browser CORS errors.
- **Fixing a squeezed layout:** Tailwind already defines a `.container` utility, which conflicted with the app's own class. Renaming it to `.app-container` restored the intended width; narrow screens now stack the question field and button.
- **Reducing sign-in confusion:** the demo accepts usernames, not arbitrary email addresses, and there is no public signup. The sign-in screen now explains that an admin creates accounts and assigns roles.

## Run Locally

### Prerequisites

- Python 3.11+
- [`uv`](https://docs.astral.sh/uv/)
- Docker with a PostgreSQL/`pgvector` image, or a hosted PostgreSQL database
- A Groq API key

### 1. Install and configure

```bash
git clone https://github.com/SimranDangol/Campus_Knowledge_Assistant_RAG.git
cd Campus_Knowledge_Assistant_RAG
uv sync --extra observability
```

Copy `.env.example` to `.env` and set at least:

```env
GROQ_API_KEY=your-groq-api-key
DATABASE_URL=postgresql://postgres:password@localhost:5432/postgres
JWT_SECRET=replace-with-a-local-secret
CORS_ORIGINS=http://localhost:3000
```

### 2. Start PostgreSQL

```bash
docker run -d --name pgvector -e POSTGRES_PASSWORD=password -p 5432:5432 pgvector/pgvector:pg16
```

### 3. Ingest documents and create an administrator

```bash
uv run python src/ingest.py
uv run python -m src.seed_users init
uv run python -m src.seed_users create --username admin --role admin
```

The user-creation command prompts for a password. Once signed in, create student and professor accounts in **User Management** or with the CLI.

### 4. Run the API and web app

In separate terminals:

```bash
uv run uvicorn src.main:app --host 127.0.0.1 --port 8080
```

```bash
cd web
npm install
npm run dev
```

- Web app: <http://localhost:3000>
- API health: <http://127.0.0.1:8080/health>
- Interactive API docs: <http://127.0.0.1:8080/docs>

For a local FastAPI backend, set `NEXT_PUBLIC_API_URL` in `web/.env.local` to `http://127.0.0.1:8080` and include the web app's origin in `CORS_ORIGINS`.

To run only the local UI against the hosted API, use the development-only proxy:

```powershell
$env:NEXT_PUBLIC_API_URL = "/api/campus-backend"
npm run dev
```

The proxy is not enabled in production; deployed frontends should point `NEXT_PUBLIC_API_URL` directly at the backend URL.

## Tests and Evaluation

- **Automated tests:** 38 deterministic tests cover access filters, versioning, authentication, rate limiting, admin endpoints, and graph routing.

  ```bash
  uv run pytest -v
  ```

- **RAG benchmark:** evaluate answer quality, citations, and refusal behavior across 50 questions.

  ```bash
  uv run python src/evaluate.py
  ```

- **Optional Ragas evaluation:** `uv run --extra evaluation python src/evaluate.py --ragas`

## User Feedback and Research

Recent demo feedback has already led to a few usability changes:

- Stacked the sign-in fields and improved the visual separation between sign-in, questions, and answers.
- Added a clear note that accounts are administrator-created and professor access is assigned by an admin.
- Made sample questions, agent mode, answer status, and page citations easier to distinguish.

The repository does not yet include results from a formal user study. A useful next round would test the app with students, professors, and an administrator:

1. Sign in with an assigned account.
2. Find an attendance or fee policy and verify its cited page.
3. Compare a current policy with an older version.
4. Ask a question the role should not be able to access.
5. Note where participants hesitate, misunderstand a citation, or cannot complete a task.

Collect consent, avoid recording passwords or unnecessary personal data, and summarize feedback without identifying participants.

## Success Metrics

### Current offline baseline

| Metric | Latest recorded result |
|---|---:|
| Overall 50-question RAG benchmark | 46/50 (92%), up from 43/50 |
| Restricted-query cases | 10/10 |
| Out-of-domain refusals | 8/8 |
| Exact-match identifiers | 8/8 |
| Table lookups | 7/8, up from 3/8 |
| Deterministic automated tests | 38 |

These are offline evaluation results, not evidence of adoption by real users. Table lookups improved from 3/8 to 7/8 after tables became header-complete markdown chunks and the fee schedule corpus was completed; the remaining miss is an LLM strictness case, not a retrieval failure.

A verification run with a stronger generator (`openai/gpt-oss-120b`, substituted only because the default model's daily quota was exhausted) scores **8/8 on table lookups**, confirming the residual miss is generation-side rather than retrieval. That model is also chattier on refusals (8/10 restricted vs 10/10 with the default), so headline numbers reflect the configured default model.

### KPIs to track with real users

| KPI | How to measure it |
|---|---|
| Task completion | Percentage of participants who find the correct policy and verify its citation without help |
| Citation support rate | Manually audit a sample of answer claims against the cited source pages |
| Answer quality | Re-run the versioned benchmark and report overall and per-category accuracy |
| Safety | Track restricted-query leakage tests and unsupported-answer/refusal cases |
| Response time | Track median and p95 latency separately for warm and cold starts |
| Reliability and cost | Track API error rate and average model cost per successful answer |
| User confidence | Ask participants to rate whether the answer and source were clear and trustworthy |

No adoption, satisfaction, or production KPI results are claimed yet; establish a baseline before setting targets.

## Reflection and Next Steps

- **Table retrieval is fixed; polish remains.** Table lookups went from 3/8 to 7/8 via header-complete markdown chunks. The last miss is generation-side strictness — consider few-shot table examples or answer-verification retries for numeric lookups.
- **Validate the experience with people.** Formal tests should cover sign-in, citation checking, professor access, and restricted questions—not just whether the page looks polished.
- **Measure performance on the deployed host.** Free-tier cold starts and model loading can dominate response time; separate cold-start and warm-request measurements.
- **Keep onboarding controlled.** Admin-managed accounts protect role boundaries. If self-service onboarding becomes necessary, consider a student-only request flow rather than letting users choose privileged roles.
- **Review evaluation data over time.** Expand the benchmark when real users reveal missing policies, confusing wording, or failure cases.

## Deployment Notes

- Deploy `web/` to Vercel and set `NEXT_PUBLIC_API_URL` to the backend's public URL.
- Build the backend with the repository `Dockerfile` and deploy it to Render or another container host.
- Set `DATABASE_URL`, `GROQ_API_KEY`, `JWT_SECRET`, `ENVIRONMENT=production`, and `CORS_ORIGINS` on the backend.
- Provision the database, ingest documents, initialize users, and create an administrator before enabling the app.
- The hosted backend may have a cold start on free tiers. Query-time models use ONNX/FastEmbed to reduce memory; reranking can be disabled or configured for smaller hosts.

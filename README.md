# GrowthDesk AI

**Organic Growth, From Idea to Impact.**

GrowthDesk AI is an AI-powered Marketing Operations Platform built for organic creative strategy, video scripting, creator collaboration, workspace-isolated brand RAG, and Human-in-the-Loop AI execution.

**Stack:** `Next.js 15` · `TypeScript` · `Tailwind CSS` · `Recharts` · `FastAPI` · `Python` · `PostgreSQL` · `LangChain` · `Groq` · `Pinecone` · `Hugging Face` · `AWS S3` · `Docker`

---

## Tech Stack

### Frontend (`/frontend`)
- **Framework:** Next.js 15 (App Router), React 19, TypeScript (`strict`)
- **UI & Styling:** Tailwind CSS v4, Radix UI primitives, Lucide Icons, Sonner
- **Data & Validation:** TanStack Query v5, React Hook Form, Zod
- **Data Visualization:** Recharts
- **Auth BFF:** Next.js Route Handlers (`/api/auth/*`, `/api/proxy/[...path]`) using `HttpOnly` cookies

### Backend (`/backend`)
- **API Framework:** Python 3.11+, FastAPI, Uvicorn
- **Database & Migrations:** PostgreSQL 16 (Docker Compose), SQLAlchemy 2.0 (`asyncpg`), Alembic
- **Validation & Security:** Pydantic v2, `pydantic-settings`, `bcrypt`, PyJWT (`HS256`), per-IP registration rate limiting
- **Document Parsing:** PyMuPDF (`.pdf`), `python-docx` (`.docx`), UTF-8 text (`.txt`)

### AI, Vector Search & Cloud Storage
- **LLM Inference:** Groq API (`groq` Python SDK)
- **Embeddings:** Hugging Face `sentence-transformers/all-MiniLM-L6-v2` (`384` dimensions)
- **Text Chunking:** LangChain `langchain-text-splitters` (`RecursiveCharacterTextSplitter`)
- **Vector Database:** Pinecone (`384` dims, `cosine` similarity, per-workspace namespaces `ws_{workspace_id}`)
- **Object Storage:** Amazon S3 (`boto3` SigV4 private pre-signed URLs + `HeadObject` verification)

---

## Core Modules

- **Overview Dashboard (`/dashboard`):** Workspace KPIs, campaign performance trends, production queue visibility, and demo/live data origin separation.
- **Knowledge Hub (`/knowledge`):** Brand guideline ingestion (`.pdf`, `.docx`, `.txt`), S3 pre-signed storage, text extraction, Pinecone vector indexing, and semantic search.
- **AI Content Studio (`/content`):** Brand-grounded generation of creative angles, hooks, 15s/30s/60s video scripts, storyboards, captions, and creator briefs via Groq.
- **Content Pipeline (`/pipeline`):** Editorial review (`draft` → `in_review` → `approved` / `archived`), full revision audit trail, creator deliverable handoffs, and team production tasks.
- **Campaigns & Creators (`/campaigns`, `/creators`):** Multi-channel campaign tracking, deliverable deadlines, creator directories, and assignment tracking.
- **AI Marketing Assistant (`/assistant`):** Multi-turn RAG Q&A with structured citations, allowlisted marketing tool calling, and Human-in-the-Loop confirmation for database writes.
- **Analytics & Settings (`/analytics`, `/settings`):** SQL-aggregated campaign/content/creator analytics and live service diagnostics.

---

## Security & Architecture

- **Workspace Isolation:** Database queries, S3 object key prefixes, and Pinecone namespaces are strictly scoped to the authenticated workspace (`X-Workspace-Id` verified against `WorkspaceMember`).
- **Role-Based Access Control:** `admin` and `marketing_team` roles enforced server-side. Self-registered accounts automatically receive a private studio workspace with workspace-level `admin` membership.
- **Human-in-the-Loop (HITL) Safety:** AI write tools stage expiring `assistant_pending_actions` locked with `SELECT ... FOR UPDATE` and execute only after explicit user confirmation.
- **Honest Integration Boundaries:** Unconfigured external services return explicit `503` setup messages rather than fabricated AI output, and external social publishing returns `501` until a live platform adapter is connected.

---

## AWS S3 Setup (Document & Media Storage)

GrowthDesk AI stores uploaded Knowledge Hub documents (`.pdf`, `.docx`, `.txt`) and creator media assets (`.mp4`, `.mov`, `.webm`, `.png`, `.jpg`, `.webp`) in a **private** Amazon S3 bucket via short-lived pre-signed URLs.

### 1. Create a Private S3 Bucket
1. Open **AWS Console → S3 → Create bucket**.
2. Enter a globally unique bucket name (e.g., `growthdesk-media-prod`) and select your region (e.g., `us-east-1`).
3. Keep **Block all public access = ON** (files are only accessed via signed URLs).

### 2. Configure Bucket CORS
In **Permissions → Cross-origin resource sharing (CORS)**, configure CORS so direct browser pre-signed `PUT` uploads succeed:

```json
[
  {
    "AllowedHeaders": ["*"],
    "AllowedMethods": ["PUT", "GET", "HEAD"],
    "AllowedOrigins": [
      "http://localhost:3000",
      "http://127.0.0.1:3000"
    ],
    "ExposeHeaders": ["ETag"],
    "MaxAgeSeconds": 3000
  }
]
```
*(Add your deployed frontend domain to `AllowedOrigins` in production.)*

### 3. Create an IAM User & Least-Privilege Policy
Create an IAM user with programmatic **Access keys** and attach this policy scoped to your bucket:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:ListBucket"],
      "Resource": "arn:aws:s3:::YOUR_BUCKET_NAME"
    },
    {
      "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::YOUR_BUCKET_NAME/*"
    }
  ]
}
```
*(`s3:ListBucket` enables `HeadBucket` health checks; `s3:GetObject` covers `HeadObject` verification and pre-signed downloads.)*

### 4. Configure Root `.env`
```env
AWS_ACCESS_KEY_ID=your_access_key_id
AWS_SECRET_ACCESS_KEY=your_secret_access_key
AWS_REGION=us-east-1
AWS_S3_BUCKET=YOUR_BUCKET_NAME
AWS_S3_PRESIGNED_UPLOAD_EXPIRES_SECONDS=300
AWS_S3_PRESIGNED_DOWNLOAD_EXPIRES_SECONDS=300
```

### 5. Verify S3 Connection
Start the backend and verify connectivity:
- API check: `GET http://127.0.0.1:8000/api/v1/system/health?probe_external=true`
- UI check: Open **Settings → Probe Integrations** and confirm **AWS S3 Storage** shows **Connected**.

---

## Quick Start (Local Development)

### 1. Environment Configuration
```bash
cp .env.example .env
```
Populate the root `.env` with:
- `JWT_SECRET_KEY` (32+ random characters in non-local environments)
- `GROQ_API_KEY` and `GROQ_MODEL`
- `PINECONE_API_KEY` and `PINECONE_INDEX_NAME` (`384` dims, `cosine`)
- `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION`, and `AWS_S3_BUCKET`

### 2. Start PostgreSQL
```bash
docker compose up -d postgres
docker compose ps
```

### 3. Run Backend & Database Migrations
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
```

*(Optional) Seed sample demo workspace data (`admin@growthdesk.ai`, `marketer@growthdesk.ai`):*
```bash
cd backend
.venv/bin/python -m app.scripts.seed_demo
```

Start the FastAPI server:
```bash
cd backend
.venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 4. Run Frontend
```bash
cd frontend
npm install
npm run dev
```

- **Web App:** `http://localhost:3000`
- **OpenAPI / Swagger UI:** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/api/v1/system/health?probe_external=true`

---

## Testing & Verification

### Backend
```bash
cd backend
.venv/bin/ruff check app alembic tests
HF_HUB_OFFLINE=1 .venv/bin/pytest tests/unit tests/api -v
RUN_POSTGRES_TESTS=1 .venv/bin/pytest tests/integration -v
```

### Frontend
```bash
cd frontend
npm test
npx tsc --noEmit
npm run lint
npm run build
```

---

## Project Structure

```text
GrowthDesk AI/
├── docker-compose.yml       # PostgreSQL 16 local database
├── .env.example             # Environment variable template
├── README.md
├── backend/
│   ├── alembic/             # Database schema migrations
│   ├── app/
│   │   ├── api/v1/          # FastAPI route modules
│   │   ├── core/            # Settings, DB engine, JWT/bcrypt security, logging, rate limit
│   │   ├── models/          # SQLAlchemy async models & enums
│   │   ├── repositories/    # Workspace-scoped data access layer
│   │   ├── schemas/         # Pydantic v2 contracts
│   │   ├── scripts/         # Demo seed & local dev maintenance utilities
│   │   └── services/        # Groq, Pinecone, Hugging Face, S3, RAG, Content Studio, HITL tools
│   └── tests/               # Unit, API, and PostgreSQL integration tests
└── frontend/
    └── src/
        ├── app/             # Next.js App Router pages, layouts, and BFF API routes
        ├── components/      # Navigation shell and reusable UI components
        ├── features/        # Feature modules for each GrowthDesk workspace view
        ├── lib/             # API client, Zod schemas, auth helpers, utilities, unit tests
        ├── providers/       # Auth and TanStack Query providers
        └── types/           # TypeScript API types
```

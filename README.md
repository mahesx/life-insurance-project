<<<<<<< HEAD
# Payer Intelligence AI
**Healthcare Policy Benchmarking & Payment Integrity Platform**

Transform publicly available healthcare payer policy documents (PDF and HTML) into structured, searchable, comparable, evidence-backed intelligence.

## Architecture & Principles
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full architecture diagram, database schema (16 tables), extraction pipeline, and phased roadmap.

- **Evidence-first**: Every extracted field, conflict, risk indicator, and AI assistant answer links to exact source text, page number, and section heading.
- **No fabricated metrics**: Operational metrics come strictly from the database; validation reports `"Not yet validated"` until human-labelled ground-truth records exist.
- **Immutable history**: Every document revision is versioned with SHA-256 content hashes.
- **Payment integrity guardrails**: Findings without claim-level data are explicitly labelled *potential policy-based risk indicators* — never improper payment assertions.
- **IP & data governance**: Public policy data only, `robots.txt` & rate-limiting enforcement, no PHI, no licensed CPT descriptions, no InterQual/MCG criteria.

## Quick Start (Recommended: Docker + PostgreSQL)

```bash
cp .env.example .env
# Optional: set GEMINI_API_KEY or OPENAI_API_KEY in .env for LLM structured extraction
docker compose up --build
```

- Frontend UI: `http://localhost:5173`
- Backend API & OpenAPI Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/api/health`

## Local Development (Without Docker / PostgreSQL Running)

### 1. Backend
```bash
cd backend
uv venv --python 3.12 .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt

# Point to PostgreSQL (preferred) OR SQLite dev fallback:
$env:DATABASE_URL="sqlite:///./data/payer_intelligence.db"
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

> **Note on DB & AI modes**: Both `/api/health` and the UI header badge display the active database engine (`postgresql` vs `sqlite dev fallback`), AI extractor (`llm_gemini` / `llm_openai` / `deterministic_fallback`), and Tesseract OCR availability honestly.

### 2. Generate Clearly-Labelled Synthetic Sample PDFs (Optional Testing)
```bash
cd backend
.\.venv\Scripts\python scripts/generate_sample_pdfs.py
```
Outputs watermarked synthetic test policies into `../sample_data/` covering Sleep Studies (Commercial A, Commercial B, Commercial C, Medicare Benchmark, plus Commercial A v2 revision for change tracking) and Bariatric Surgery.

### 3. Frontend
```bash
cd frontend
npm install
npm run dev
```

### 4. Tests
```bash
cd backend
.\.venv\Scripts\pytest -v
```
=======
# life-insurance-project
>>>>>>> e1ea09284be55c194ce2fd01cfab10d9adb85812

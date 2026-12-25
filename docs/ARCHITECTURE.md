# Payer Intelligence AI — Technical Architecture

## 1. Purpose & Core Principle
Payer Intelligence AI transforms publicly available healthcare payer medical coverage and reimbursement policies (PDF/HTML) into structured, searchable, comparable, evidence-backed intelligence.

Core engineering invariants:
1. **Evidence-first**: Every extracted field, variation, risk indicator, and assistant answer traces back to exact verbatim source text, document version, page number, and section heading.
2. **Never fabricate**: Missing policy fields remain `null`. Missing validation datasets display `"Not yet validated"`. Operational dashboard counts query live database records only.
3. **Immutable history**: Every ingested document revision creates a new `policy_versions` row keyed by SHA-256 content hash; prior versions are never overwritten.
4. **No claims/overpayment assertions**: Without claim-level data, payment integrity outputs are strictly labelled *potential payment integrity risk indicators*.
5. **IP compliance**: Code references store numeric/alphanumeric codes only; licensed CPT descriptions and proprietary InterQual/MCG criteria are never reproduced.
6. **Public data only**: URL ingestion checks `robots.txt`, applies rate limiting, rejects auth-protected/login portals, and logs every request.

## 2. System Architecture

```mermaid
flowchart LR
    subgraph Sources["Public Sources & Uploads"]
        U["User PDF/HTML Upload"]
        P["Commercial Payers (UHC, Aetna, Cigna, Elevance, Humana)"]
        M["CMS Medicare (NCD/LCD)"]
    end

    subgraph Backend["FastAPI Backend (Python 3.12)"]
        ING["Ingestion Engine\n(robots.txt, rate limit, SHA-256)"]
        DOC["Document Processor\n(PyMuPDF, pdfplumber, BS4, Tesseract OCR*)"]
        EXT["AI Extraction Engine\n(Gemini Structured JSON / OpenAI / Deterministic Fallback)"]
        VAL["Schema & Citation Verifier"]
        NORM["Service Normalization\n(Code overlap + semantic match)"]
        COMP["Comparison, Conflict & Medicare Benchmarker"]
        RISK["Risk, Ambiguity & Change Analyzer"]
        RAG["Evidence-Grounded Assistant"]
        EVAL["Validation & Metrics Engine"]
    end

    subgraph Storage["Persistence Layer"]
        DB[("PostgreSQL 16 (+ pgvector ready)\nSQLite dev fallback when PG unavailable")]
        FS[("Object Storage\n(local ./data/storage | S3-compatible)")]
    end

    subgraph UI["React + TypeScript + Tailwind + Recharts"]
        DASH["14 Enterprise SaaS Views\n(Evidence Viewer, Comparison, Risk, Assistant, Validation)"]
    end

    U --> ING
    P --> ING
    M --> ING
    ING --> FS
    ING --> DOC
    DOC --> EXT
    EXT --> VAL
    VAL --> DB
    DB --> NORM
    NORM --> COMP
    COMP --> RISK
    DB --> RAG
    DB --> EVAL
    DB <--> DASH
```

## 3. Database Schema (16 Normalized Tables)

| Table | Purpose |
|---|---|
| `payers` | Commercial and Medicare payer registry (`code`, `name`, `payer_type`, `website_url`) |
| `sources` | Configurable public URL registry with refresh cadence, robots policy, rate limit |
| `documents` | Logical document metadata (`title`, `source_url`, `content_type`, `payer_id`, `source_id`, `is_sample`) |
| `policy_versions` | Immutable document revisions (`sha256_hash`, `version_label`, `storage_path`, `extracted_text_path`, `page_count`, `effective_date`, `publication_date`, `ocr_used`) |
| `policy_extractions` | Structured extraction JSON, coverage decision enum, confidence, extraction method, schema validity, human review status |
| `services` | Normalized medical service catalog (e.g., Sleep Studies, Bariatric Surgery) |
| `policy_service_mappings` | Links `policy_extractions` to `services` preserving original payer terminology, match reason, confidence, human approval |
| `evidence` | Verbatim evidence excerpts with `field_name`, `page_number`, `section_heading`, `exact_text`, `is_verified_in_source` |
| `variations` | Detected multi-payer conflicts/variations with evidence refs, category, confidence, operational significance |
| `risk_findings` | Potential payment integrity risk indicators (`severity`, `risk_category`, `recommended_action`, `evidence_refs`) |
| `policy_changes` | Version-to-version diffs (`previous_rule`, `updated_rule`, `old_evidence`, `new_evidence`, `change_category`) |
| `validation_records` | Human-labelled ground truth vs AI extraction records for real precision/recall/F1 calculation |
| `review_actions` | Append-only audit log of human reviewer approvals, rejections, and edits |
| `ingestion_logs` | Fetch/upload execution history, status, HTTP code, retry count, error message |
| `notifications` | System alerts for updates, variations, risks, pending reviews, ingestion failures |
| `users` | Application user records and roles (`analyst`, `reviewer`, `admin`) |

## 4. Extraction & Grounding Pipeline

1. **Upload / Fetch** validates MIME type, size limit, and (for URLs) `robots.txt` + per-domain rate limit.
2. **SHA-256 hash** detects exact duplicates; changed content for an existing logical document creates a new immutable `policy_versions` record and triggers `policy_changes` diffing.
3. **Document Processing** extracts page-by-page text and tables using PyMuPDF (`fitz`) + `pdfplumber` (and BeautifulSoup for HTML). When a PDF page contains minimal text and Tesseract is installed, OCR runs automatically and flags `ocr_used=true`. Extracted page text JSON is persisted separately from original binary files.
4. **Structured AI Extraction** supports:
   - `llm_gemini` (Gemini API structured JSON output when `GEMINI_API_KEY` is configured)
   - `llm_openai` (OpenAI-compatible structured JSON output when `OPENAI_API_KEY` is configured)
   - `deterministic_fallback` (section-aware rule/regex extractor used transparently when no LLM key is available or an API call fails)
5. **Strict Validation**: Every payload passes `PolicyExtractionSchema` Pydantic validation. Each extracted `evidence` excerpt is checked against the actual extracted page text to compute `is_verified_in_source`.
6. **Downstream Intelligence**: Normalization suggests service catalog links → Comparison engine computes differences → Conflict, Risk, Ambiguity, and Change detectors generate traceable findings → Human reviewers approve/edit via audit-logged `review_actions`.

## 5. Folder Structure

```text
payer-intelligence-ai/
├── backend/
│   ├── alembic/                  # Database migrations (PostgreSQL-first)
│   │   ├── env.py
│   │   └── versions/0001_initial_schema.py
│   ├── alembic.ini
│   ├── app/
│   │   ├── api/                  # Modular FastAPI routers
│   │   ├── core/                 # Config, DB session, logging
│   │   ├── models/               # SQLAlchemy 2.0 ORM (16 tables)
│   │   ├── schemas/              # Strict Pydantic v2 contracts
│   │   ├── services/             # Ingestion, PDF/OCR, AI extraction, normalization, comparison, risk, ambiguity, changes, assistant, validation
│   │   └── main.py               # FastAPI app, exception handlers, CORS, lifespan
│   ├── scripts/
│   │   └── generate_sample_pdfs.py
│   ├── tests/                    # pytest integration tests
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/           # Layout, Sidebar, Badges, EvidenceViewer, Modal
│   │   ├── lib/                  # Typed API client & formatting helpers
│   │   ├── pages/                # 14 enterprise SaaS pages
│   │   ├── types/                # Shared TypeScript interfaces
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── Dockerfile
│   └── package.json
├── docs/
│   └── ARCHITECTURE.md
├── sample_data/                  # Clearly labelled synthetic test PDFs
├── docker-compose.yml            # PostgreSQL (pgvector) + backend + frontend
├── .env.example
└── README.md
```

## 6. Deployment & Environment Modes

- **Production / Standard (PostgreSQL)**: Run `docker compose up --build` to start PostgreSQL 16 (with `pgvector`), run Alembic migrations automatically, and launch FastAPI + React.
- **Local Dev Fallback**: If PostgreSQL is unavailable in a local workstation without Docker running, setting `DATABASE_URL=sqlite:///./data/payer_intel.db` lets the full pipeline run locally. Both `/api/health` and the UI header badge explicitly display the active DB dialect so the mode is never misrepresented.

## 7. Phased Roadmap Status

- **Phase 1 (Foundation)**: Complete — structure, DB schema (16 tables), Alembic migrations, health API, enterprise dashboard shell.
- **Phase 2 (Document Ingestion)**: Implemented — PDF/HTML upload, URL fetch with `robots.txt` & rate limit, SHA-256 deduplication, version tracking, source registry, ingestion logs.
- **Phase 3 (AI Extraction)**: Implemented — PyMuPDF + pdfplumber + BS4 + optional Tesseract OCR, Gemini/OpenAI/deterministic fallback, schema & citation grounding validation, Evidence Viewer & human review.
- **Phase 4 (Normalization)**: Implemented — normalized service catalog, code/synonym/similarity matching, human approval workflow.
- **Phase 5–6 (Benchmarking & Intelligence)**: Initial functional engines implemented — multi-payer comparison, Medicare baseline view, conflict/variation detector, payment integrity risk indicators, ambiguity detector, version change analyzer.
- **Phase 7 (AI Assistant)**: Implemented — grounded evidence retrieval with 8-part response format (`Insufficient evidence` guard).
- **Phase 8 (Validation)**: Engine implemented — real precision/recall/F1/citation accuracy strictly from human-labelled `validation_records` (honestly reports `"Not yet validated"` until populated).
- **Phase 9 (Final Product)**: Initial CSV export reports, notifications, Docker config, and pytest suite included; expand with scheduled APScheduler refreshes, pgvector embeddings, PDF report rendering, authentication/RBAC, and 10–15 real manually labelled public policies next.

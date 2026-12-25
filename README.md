# Payer Intelligence AI
### Healthcare Policy Benchmarking & Payment Integrity Platform

Transform publicly available healthcare payer policy documents (PDF and HTML) into structured, searchable, comparable, evidence-backed intelligence.

## 🚀 Overview

Payer Intelligence AI is a healthcare policy intelligence platform designed to help analyze, compare, and monitor healthcare payer policies.

It converts publicly available healthcare policy documents into structured information, helping users identify policy differences, track revisions, detect potential risks, and access evidence-backed insights.

## ✨ Key Features

- **Policy Document Ingestion:** Process healthcare payer policy documents in PDF format.
- **AI-Powered Extraction:** Extract structured information from policy documents.
- **Policy Comparison:** Compare policies across different healthcare payers.
- **Change Tracking:** Identify changes between different policy versions.
- **Conflict Detection:** Highlight inconsistencies between policy documents.
- **Risk Detection:** Identify potential policy-based payment integrity risk indicators.
- **AI Assistant:** Ask questions about policy information and receive evidence-backed answers.
- **Validation:** Validate extracted policy information.
- **Medicare Benchmarking:** Compare commercial payer policies against Medicare benchmarks.
- **Reports:** Generate insights from analyzed policy information.

## 🛠️ Technology Stack

| Component | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| Database | PostgreSQL, SQLite |
| ORM | SQLAlchemy |
| Database Migrations | Alembic |
| AI Integration | Gemini API / OpenAI API |
| Containerization | Docker, Docker Compose |
| Testing | Pytest |

## 🏗️ Project Structure

```text
life-insurance-project/
│
├── backend/
│   ├── alembic/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   └── services/
│   ├── scripts/
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── lib/
│   │   └── types/
│   ├── Dockerfile
│   └── package.json
│
├── docs/
│   └── ARCHITECTURE.md
│
├── sample_data/
├── .env.example
├── .gitignore
├── docker-compose.yml
└── README.md
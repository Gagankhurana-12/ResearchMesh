# ResearchMesh Architecture

## 1. System Topology

- **Frontend (`frontend/`)**: React + TypeScript + Tailwind CSS SPA communicating over REST JSON (`/api/v1`) with strict TypeScript interfaces (`frontend/src/types/`) and a centralized fetch client (`frontend/src/api/client.ts`).
- **Backend (`backend/app/`)**: FastAPI application assembled via `create_app()` in `app/main.py` with separated modules:
  - `api/routes/`: HTTP endpoint handlers mounted under `API_V1_PREFIX` (`/api/v1`).
  - `core/`: Environment settings (`config.py`), logging (`logging.py`), and structured JSON exception handling (`exceptions.py`).
  - `db/`: SQLAlchemy 2.0 `DeclarativeBase` (`base.py`) and engine/session lifecycle (`session.py`).
  - `models/`: SQLAlchemy ORM models (PostgreSQL as source of truth).
  - `schemas/`: Pydantic request/response contracts.
  - `services/`: Application orchestration layer.
  - `ingestion/`: PyMuPDF PDF extraction and page-aware chunking (`paper_id`, `page_number`, `chunk_id`).
  - `retrieval/`: OpenAI embedding generation and Qdrant vector retrieval.
  - `llm/`: Modular LLM provider abstraction (Groq implementation).
  - `research/`: Citation-grounded Q&A, multi-paper comparison, and clearly separated research gap hypotheses.

## 2. Data & Integrity Principles

1. **PostgreSQL is the source of truth** for papers, chunk metadata, and research sessions.
2. **Qdrant stores embeddings and retrieval metadata** (`paper_id`, `page_number`, `chunk_id`).
3. **Structured Error Envelope**: Every HTTP, validation, and unhandled error returns:
   ```json
   {
     "error": {
       "code": "string",
       "message": "string",
       "details": null,
       "request_id": "uuid"
     }
   }
   ```
4. **Honest Health Reporting**: `GET /api/v1/health` executes `SELECT 1` against PostgreSQL and reports `connected`, `not_configured`, or `unavailable` without fabricating healthy status or leaking credentials.

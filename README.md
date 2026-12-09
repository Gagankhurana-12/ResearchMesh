# ResearchMesh

AI-powered research intelligence platform for uploading academic papers, running grounded multi-paper Q&A with verifiable citations, comparing methodologies, and surfacing research gaps.

## Project Structure

```text
ResearchMesh/
├── backend/
│   ├── app/
│   │   ├── api/routes/      # Versioned FastAPI route handlers (/api/v1)
│   │   ├── core/            # Settings, logging, structured error handling
│   │   ├── db/              # SQLAlchemy base, engine, and session dependency
│   │   ├── models/          # SQLAlchemy ORM models
│   │   ├── schemas/         # Pydantic schemas
│   │   ├── services/        # Business logic orchestration
│   │   ├── ingestion/       # PyMuPDF PDF extraction & chunking
│   │   ├── retrieval/       # Qdrant vector search & OpenAI embeddings
│   │   ├── llm/             # Modular LLM provider abstraction (Groq)
│   │   ├── research/        # Multi-paper comparison & gap synthesis
│   │   └── main.py          # FastAPI app factory & middleware
│   ├── tests/               # Pytest test suite
│   ├── .env.example
│   └── requirements.txt
├── frontend/                # React + TypeScript + Tailwind CSS dashboard
├── infrastructure/          # Deployment & cloud notes (Vercel, Render, Supabase, Qdrant)
├── docs/                    # Architecture documentation
├── .env.example
└── .gitignore
```

## Prerequisites

- **Python**: 3.11+ (tested on Python 3.13)
- **Node.js**: 20+ and npm
- **PostgreSQL**: Local PostgreSQL or Supabase connection string

## Local Setup (Windows PowerShell)

### 1. Backend Setup

```powershell
cd backend

# Create and activate virtual environment (skip creation if backend\venv already exists)
python -m venv venv
.\venv\Scripts\Activate.ps1

# Install Python dependencies
pip install -r requirements.txt

# Configure environment variables
Copy-Item .env.example .env
# Edit backend\.env and set DATABASE_URL and JWT_SECRET_KEY

# Run database migrations (after setting DATABASE_URL)
.\venv\Scripts\alembic.exe upgrade head
```

Start the FastAPI backend:

```powershell
cd backend
.\venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

Verify the API:
- Root info: `http://127.0.0.1:8000/`
- Health endpoint: `http://127.0.0.1:8000/api/v1/health`
- Interactive Swagger docs: `http://127.0.0.1:8000/docs`

Run backend tests:

```powershell
cd backend
.\venv\Scripts\python.exe -m pytest -v
```

### 2. Frontend Setup

Open a second PowerShell terminal:

```powershell
cd frontend

# Install Node dependencies
npm install

# Configure environment variables
Copy-Item .env.example .env

# Start Vite development server
npm run dev
```

Open `http://localhost:5173` in your browser.

Build frontend for production / verify TypeScript types:

```powershell
cd frontend
npm run build
```

## Key Environment Variables

| Variable | Location | Description |
| --- | --- | --- |
| `DATABASE_URL` | `backend/.env` | PostgreSQL connection URL (Supabase or local) |
| `JWT_SECRET_KEY` | `backend/.env` | Secret key (>=32 chars in staging/prod) for JWT signing |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `backend/.env` | JWT access token lifetime in minutes (default `60`) |
| `CORS_ORIGINS` | `backend/.env` | Allowed frontend origins (comma-separated or JSON list) |
| `API_V1_PREFIX` | `backend/.env` | Versioned API prefix (default `/api/v1`) |
| `LOG_LEVEL` | `backend/.env` | Logging verbosity (`INFO`, `DEBUG`, etc.) |
| `VITE_API_BASE_URL` | `frontend/.env` | Backend API base URL (default `http://localhost:8000/api/v1`) |

# Infrastructure & Deployment Notes

ResearchMesh is designed for decoupled cloud deployment:

- **Frontend**: Vercel (`frontend/`, build command `npm run build`, output directory `dist`, environment variable `VITE_API_BASE_URL`).
- **Backend**: Render (`backend/`, Python service running `uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
- **PostgreSQL**: Supabase managed PostgreSQL (`DATABASE_URL` configured as an environment secret on Render).
- **Vector Database**: Qdrant Cloud (`QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_COLLECTION_NAME`).

Deployment manifests (Render blueprint / Vercel config) will be added once database migrations and ingestion pipelines are finalized.

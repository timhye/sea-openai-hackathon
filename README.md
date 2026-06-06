MA-KDS Hackathon App

This repo contains a FastAPI + LangGraph backend and a Next.js ReactFlow frontend for building and querying concept knowledge graphs.

The product is pivoting toward a task-agent runtime. The current concept-map
flow remains as legacy behavior while the new task API is built in parallel.
See `docs/task-agent-product-contract.md` for the pivot contract and migration
boundaries.

## Run locally

Backend:

```powershell
cd backend
python -m pip install -r requirements.txt
copy ..\.env.example ..\.env
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Frontend:

```powershell
cd frontend
npm install
npm run dev -- --hostname 0.0.0.0 --port 3000
```

Set `OPENAI_API_KEY` in `.env` before running real graph builds.

## Verify

```powershell
cd backend
python -m pytest

cd ..\frontend
npm test
npm run lint
npm run build
npm audit --audit-level=moderate
```

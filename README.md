MA-KDS Hackathon App

This repo contains a FastAPI + LangGraph backend and a Next.js ReactFlow frontend for building and querying concept knowledge graphs.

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

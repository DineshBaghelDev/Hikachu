# Hikachu
A chess bot

## Local development

Run the backend and frontend in separate terminals from the repository root.

**Backend** (Python 3.11+ and uv)

```sh
cd backend
uv sync --locked
uv run uvicorn main:app --reload
```

FastAPI serves interactive docs at <http://127.0.0.1:8000/docs>. `GET /api/health` checks SQLite and creates the local `backend/hikachu.sqlite3` file on the first request.

**Frontend** (Node.js 24+)

```sh
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173>. Vite forwards `/api` requests to FastAPI during development.

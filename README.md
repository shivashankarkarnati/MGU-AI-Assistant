# MGU Knowledge Assistant — Django + LangChain + Ollama + Llama 3 + ChromaDB

This package keeps the supplied React/Vite frontend files unchanged. The Django ASGI project is the backend entry point. A compatibility mount keeps the existing `/api/*` endpoints and request/response contracts available so the current UI, login, admin dashboard, chat history, uploads, and RAG workflows continue to work.

## Important migration note

The original project API was implemented in FastAPI. To avoid breaking the existing frontend and its many API contracts during this migration, Django ASGI now owns the server entry point and mounts the existing FastAPI API under `/api`. Django REST Framework provides a Django health endpoint at `/django-api/health`. This is a staged Django migration, not a line-by-line rewrite of all 30+ API routes into DRF views. All original API behavior is retained through the compatibility mount.

## Stack

- Django + Django REST Framework — Django project/ASGI host and Django REST endpoint.
- Existing FastAPI API compatibility layer — preserves the supplied React frontend's current `/api/*` contracts.
- LangChain `ChatOllama` — LLM orchestration.
- Ollama + Llama 3 — response generation (`OLLAMA_MODEL=llama3`).
- LangChain Chroma integration + ChromaDB — persistent semantic vector search.
- Existing sentence-transformer embeddings and cross-encoder reranking.
- SQLite/SQLAlchemy — accounts, conversations, document metadata, and source evidence.
- React + Vite — original frontend, unchanged.

## Requirements

- Python 3.10 or newer (Python 3.11 recommended for broad ML package compatibility).
- Node.js 18 or newer.
- Ollama installed and running.
- Enough disk space for Python ML dependencies, embedding/reranker models, ChromaDB, and the Llama model.

## Windows quick start

1. Extract this ZIP.
2. Install Node.js and Ollama if they are not already installed.
3. Open PowerShell in the extracted project folder.
4. Pull the Llama 3 model:

   ```powershell
   ollama pull llama3
   ```

5. Edit `backend/.env.example` values and save a copy as `backend/.env`. Set a unique `JWT_SECRET`, `DJANGO_SECRET_KEY`, and `ADMIN_PASSWORD` (at least 16 characters). For first-time admin creation, set `BOOTSTRAP_ADMIN=true`, start the backend once, then change it back to `false` and restart. Never commit real secrets.
6. Double-click `run_project.bat`. It opens backend and frontend terminals.
7. Open `http://localhost:5173`.

Backend can also be started separately:

```powershell
cd backend
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m uvicorn config.asgi:application --host 127.0.0.1 --port 8000
```

Frontend:

```powershell
cd frontend
npm install
npm run dev
```

## Environment configuration

Copy `backend/.env.example` to `backend/.env` and configure:

- `DJANGO_SECRET_KEY`: Django secret key.
- `JWT_SECRET`: separate secret used by the existing application JWT authentication.
- `OLLAMA_URL=http://localhost:11434`
- `OLLAMA_MODEL=llama3`
- `CHROMA_PERSIST_DIRECTORY=../data/chroma`
- `TAVILY_API_KEY`: optional external search key.
- `ADMIN_PASSWORD`: set a strong password if first-time admin bootstrap is enabled.

Do not paste API keys or passwords into source files, screenshots, or GitHub. Keep `.env` out of version control.

## How RAG works

1. Admin uploads a university PDF/DOCX/TXT/Markdown document.
2. Existing document processing extracts page-aware text and section structure.
3. Existing embedding model creates vectors.
4. ChromaDB stores/searches the currently published and active evidence vectors.
5. Existing relevance ranking/reranking and RAG context builder prepare grounded context.
6. LangChain `ChatOllama` sends the prompt to Ollama running Llama 3.
7. Existing response logic returns an answer with source references/citations where available.

The app synchronizes currently searchable evidence into ChromaDB before semantic search, removing stale/unpublished evidence from the collection. The original SQLite evidence records remain the source of truth for document metadata and citations.

## Health checks

- Existing application API: `http://127.0.0.1:8000/api/health`
- Django REST Framework: `http://127.0.0.1:8000/django-api/health`
- Frontend: `http://localhost:5173`

## Deployment

This package is configured for local development and testing first. Ollama on a laptop is not a hosted inference service: the laptop and Ollama process must remain online for remote users. For deployment, use a reachable Ollama server or hosted Ollama endpoint and set `OLLAMA_URL`/`OLLAMA_MODEL` in the backend environment. Also configure persistent storage for `data/`, uploaded documents, SQLite (or a supported external SQL database), and `CHROMA_PERSIST_DIRECTORY`. Do not deploy with ephemeral storage if uploaded documents and Chroma indexes must survive restarts.

## Notes

- The original `frontend/src/main.jsx`, `frontend/src/styles.css`, `frontend/src/AdminDashboard.jsx`, and `frontend/src/AdminDashboard.css` are preserved byte-for-byte.
- The uploaded SQLite database and sample uploaded documents are retained in `data/`.
- `.git`, `node_modules`, caches, and virtual environments are excluded from this distributable.
- The application may download embedding/reranker models on first run; first startup can take time.


## Verification status

The Python source files pass a syntax compilation check. The UI source files were compared against the supplied ZIP and are unchanged. Full runtime tests could not be executed in this build environment because Django, Django REST Framework, LangChain, langchain-ollama, langchain-chroma, and ChromaDB are not installed here. Install `backend/requirements.txt`, then test login, upload, document publication, RAG answers, history, and admin workflows locally before deploying.

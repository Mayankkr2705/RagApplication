# RAGChat

A clean, deployable **Retrieval-Augmented Generation (RAG)** web application built with **Python (FastAPI)**, **ChromaDB**, **SQLite**, **Google Gemini**, and **Next.js**.

Upload PDFs, text/markdown files, or web URLs, inspect the exact chunks stored in ChromaDB, and ask questions with streaming responses and inline source citations — all secured with JWT authentication and per-user data isolation.

## Architecture

```text
Next.js Frontend (frontend/)
        │  JWT Auth + REST + SSE Streaming
        ▼
FastAPI Backend (backend/)
   ├── Auth (bcrypt + PyJWT)
   ├── SQLite (users, documents, conversations, messages)
   ├── RAG Engine (pypdf, BeautifulSoup, recursive chunker, Gemini embeddings)
   ├── ChromaDB (persistent HNSW cosine vector store, per-user metadata filter)
   └── Gemini LLM (grounded generation with streaming citations)
```

## Features

- **Document & URL Ingestion:** Upload multiple `.pdf`, `.txt`, `.md`, `.csv`, `.json` files or scrape public web URLs (with SSRF protection).
- **Recursive Chunking & Metadata:** Splits text along natural boundaries (`\n\n`, `\n`, `. `, ` `) with configurable overlap while preserving PDF page numbers.
- **Persistent Vector Search (ChromaDB):** Uses `gemini-embedding-001` (768-dim asymmetric `RETRIEVAL_DOCUMENT` / `RETRIEVAL_QUERY` embeddings) stored in a persistent ChromaDB cosine collection.
- **Chunk Inspector:** View the exact indexed chunks and page numbers stored in ChromaDB for each document.
- **Streaming Chat with Citations:** Real-time SSE answers from `gemini-3.5-flash-lite` with collapsible source excerpts, similarity scores, document filter pills, and configurable `top-k`.
- **JWT Authentication:** Email/password signup and login with `bcrypt` hashing and strict per-user isolation on documents, vectors, and chat history.
- **Single-Container Deployment:** Multi-stage `Dockerfile` bundles the static Next.js export into FastAPI so you can deploy one service anywhere.

## Project Structure

```text
backend/
  app/
    main.py             # FastAPI app, CORS, health check, static SPA serving
    config.py           # Environment configuration
    db.py               # SQLite schema & CRUD helpers
    auth.py             # bcrypt + JWT auth & FastAPI dependency
    rag.py              # Parsing, chunking, embeddings, ChromaDB vector store
    llm.py              # Grounded prompt builder & Gemini streaming
    schemas.py          # Pydantic request/response models
    routers/            # /api/auth, /api/documents, /api/chat, /api/conversations
  tests/test_core.py    # Unit tests (auth, chunking, SQLite, ChromaDB)
  requirements.txt
  .env.example
frontend/
  app/
    page.tsx            # Authenticated RAG workspace
    login/page.tsx      # Sign in / Sign up page
  components/
    ChatView.tsx        # Streaming chat UI with citations & retrieval filters
    KnowledgeBaseView.tsx # File upload, URL ingestion & Chunk Inspector
  lib/api.ts            # Typed API & SSE streaming client
Dockerfile              # Single-container production build
docker-compose.yml      # Local Docker setup with persistent volume
render.yaml             # Render Blueprint with persistent disk
```

## Local Setup

### Prerequisites

- Python 3.11+ (or [`uv`](https://docs.astral.sh/uv/))
- Node.js 20+
- A [Gemini API key](https://aistudio.google.com/apikey)

### 1. Backend (FastAPI + ChromaDB)

```bash
cd backend
cp .env.example .env
# Edit .env and set GEMINI_API_KEY and a strong JWT_SECRET

python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

uvicorn app.main:app --reload --port 8000
```

API docs are automatically available at `http://localhost:8000/docs`.

### 2. Frontend (Next.js)

```bash
cd frontend
cp .env.example .env.local
# NEXT_PUBLIC_API_URL=http://localhost:8000

npm install
npm run dev
```

Open `http://localhost:3000`.

### Run Backend Unit Tests

```bash
python backend/tests/test_core.py
```

## Deployment

### Option 1: Docker Compose (local or VPS)

```bash
cp backend/.env.example backend/.env
# Fill in GEMINI_API_KEY and JWT_SECRET
docker compose up --build
```

The full app (UI + API) runs at `http://localhost:8000` with SQLite and ChromaDB persisted in the `ragchat_data` Docker volume.

### Option 2: Render (one-click single service)

1. Push this repo to GitHub.
2. On [Render](https://render.com/), choose **New → Blueprint** and select this repo (uses `render.yaml`).
3. Set `GEMINI_API_KEY` when prompted (`JWT_SECRET` is auto-generated).
4. Persistent disk `/app/data` stores both SQLite and ChromaDB across restarts.

### Option 3: Split Deploy (Vercel + Render/Railway)

- Deploy `frontend/` to Vercel with `NEXT_PUBLIC_API_URL=https://your-backend-url`.
- Deploy `backend/` (using `backend/Dockerfile`) to Render/Railway with `CORS_ORIGINS=https://your-vercel-url`, `GEMINI_API_KEY`, and `JWT_SECRET`.

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health` | Health check |
| `POST` | `/api/auth/register` | Create account & return JWT |
| `POST` | `/api/auth/login` | Sign in & return JWT |
| `GET` | `/api/auth/me` | Current authenticated user |
| `GET` | `/api/documents` | List user's documents |
| `POST` | `/api/documents/upload` | Upload & index PDF/TXT/MD/CSV/JSON files |
| `POST` | `/api/documents/url` | Scrape & index a public web URL |
| `GET` | `/api/documents/{doc_id}/chunks` | Inspect stored ChromaDB chunks |
| `DELETE` | `/api/documents/{doc_id}` | Delete document & vectors |
| `GET` | `/api/conversations` | List user's conversations |
| `GET` | `/api/conversations/{id}/messages` | Get messages & saved citations |
| `DELETE` | `/api/conversations/{id}` | Delete conversation |
| `POST` | `/api/chat` | SSE streaming RAG chat with citations |

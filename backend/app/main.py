"""FastAPI entrypoint for the RAGChat Python backend."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from . import db, rag
from .config import settings
from .routers import auth as auth_router
from .routers import chat as chat_router
from .routers import documents as documents_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    db.init_db()
    # Warm up persistent ChromaDB collection
    rag.get_collection()
    logger.info(
        "Initialized SQLite (%s) and ChromaDB (%s)",
        settings.sqlite_path,
        settings.chroma_persist_dir,
    )
    yield


app = FastAPI(
    title="RAGChat API",
    description="Python RAG web application powered by FastAPI, ChromaDB, SQLite, and Gemini.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    # Allow any local dev port on localhost / 127.0.0.1 (e.g. Next.js falling back to :3001)
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(auth_router.router)
app.include_router(documents_router.router)
app.include_router(chat_router.router)

# Serve static Next.js export when FRONTEND_DIST_DIR is configured (e.g., single-container Docker deploy)
if settings.frontend_dist_dir:
    dist_path = Path(settings.frontend_dist_dir).resolve()
    if dist_path.is_dir():
        logger.info("Serving static frontend from %s", dist_path)

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                return JSONResponse(status_code=404, content={"detail": "Not found"})

            requested = (dist_path / full_path).resolve()
            # Prevent path traversal outside dist_path
            if str(requested).startswith(str(dist_path)):
                if requested.is_file():
                    return FileResponse(requested)
                html_candidate = dist_path / f"{full_path}.html"
                if full_path and html_candidate.is_file():
                    return FileResponse(html_candidate)
                nested_index = requested / "index.html"
                if nested_index.is_file():
                    return FileResponse(nested_index)

            index_file = dist_path / "index.html"
            if index_file.is_file():
                return FileResponse(index_file)
            return JSONResponse(status_code=404, content={"detail": "Frontend build not found"})

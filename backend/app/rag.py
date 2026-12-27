"""Core RAG engine: parsing, chunking, Gemini embeddings, and ChromaDB retrieval."""

from __future__ import annotations

import io
import ipaddress
import logging
import random
import re
import socket
import time
from typing import Any
from urllib.parse import urlparse

import chromadb
import httpx
from bs4 import BeautifulSoup
from google import genai
from google.genai import types
from pypdf import PdfReader

from .config import settings

logger = logging.getLogger(__name__)

COLLECTION_NAME = "ragchat_chunks"
SEPARATORS = ["\n\n", "\n", ". ", " ", ""]

_chroma_client: chromadb.ClientAPI | None = None
_chroma_collection: Any = None
_genai_client: genai.Client | None = None


def get_genai_client() -> genai.Client:
    global _genai_client
    if _genai_client is None:
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        _genai_client = genai.Client(api_key=settings.gemini_api_key)
    return _genai_client


def get_collection() -> Any:
    """Return the persistent ChromaDB collection configured for cosine similarity."""
    global _chroma_client, _chroma_collection
    if _chroma_collection is None:
        settings.chroma_persist_dir.mkdir(parents=True, exist_ok=True)
        _chroma_client = chromadb.PersistentClient(path=str(settings.chroma_persist_dir))
        _chroma_collection = _chroma_client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
    return _chroma_collection


def reset_collection_cache() -> None:
    """Reset cached ChromaDB handles (useful in tests)."""
    global _chroma_client, _chroma_collection
    _chroma_client = None
    _chroma_collection = None


# ---- Document Parsing ----

def extract_pdf_pages(file_bytes: bytes) -> list[tuple[int, str]]:
    """Extract text per page from a PDF file as (1-indexed page_number, text) pairs."""
    reader = PdfReader(io.BytesIO(file_bytes))
    pages: list[tuple[int, str]] = []
    for index, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append((index, text))
    return pages


def extract_plain_text(file_bytes: bytes) -> str:
    """Decode UTF-8 text files with latin-1 fallback."""
    try:
        return file_bytes.decode("utf-8").strip()
    except UnicodeDecodeError:
        return file_bytes.decode("latin-1", errors="ignore").strip()


def _validate_public_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Only valid http:// or https:// URLs are supported.")

    hostname = parsed.hostname
    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve host: {hostname}") from exc

    for entry in addr_info:
        ip_str = entry[4][0]
        ip = ipaddress.ip_address(ip_str)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError("Private or local network URLs are not allowed.")

    return parsed.geturl()


def fetch_url_content(url: str, timeout: float = 15.0) -> tuple[str, str]:
    """Fetch a public web page and return (title, extracted_text)."""
    safe_url = _validate_public_url(url)
    headers = {"User-Agent": "RAGChatBot/1.0 (+document-ingestion)"}
    with httpx.Client(follow_redirects=True, timeout=timeout, headers=headers) as client:
        response = client.get(safe_url)
        response.raise_for_status()
        # Re-check final URL host after redirects
        _validate_public_url(str(response.url))
        html = response.text

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "iframe", "svg", "img", "video", "audio", "nav", "footer"]):
        tag.decompose()

    title = soup.title.get_text(strip=True) if soup.title else safe_url
    body = soup.body if soup.body else soup
    text = body.get_text(separator="\n", strip=True)
    # Collapse excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return title or safe_url, text


# ---- Recursive Text Chunking ----

def chunk_text(
    text: str,
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> list[str]:
    """Recursively split text along natural boundaries with sliding overlap."""
    max_size = chunk_size or settings.chunk_size
    chunk_overlap = overlap if overlap is not None else settings.chunk_overlap

    normalized = re.sub(r"[ \t]+", " ", text).strip()
    if not normalized:
        return []
    if len(normalized) <= max_size:
        return [normalized]

    def _split(content: str, sep_index: int) -> list[str]:
        if len(content) <= max_size:
            return [content.strip()] if content.strip() else []

        if sep_index >= len(SEPARATORS) or SEPARATORS[sep_index] == "":
            step = max(1, max_size - chunk_overlap)
            return [
                content[i : i + max_size].strip()
                for i in range(0, len(content), step)
                if content[i : i + max_size].strip()
            ]

        sep = SEPARATORS[sep_index]
        parts = content.split(sep)
        chunks: list[str] = []
        current = ""

        for part in parts:
            candidate = f"{current}{sep}{part}" if current else part
            if len(candidate) <= max_size:
                current = candidate
            else:
                if current.strip():
                    chunks.append(current.strip())
                if chunk_overlap > 0 and len(current) > chunk_overlap:
                    overlap_start = max(0, len(current) - chunk_overlap)
                    sep_pos = current.find(sep, overlap_start)
                    tail = (
                        current[sep_pos + len(sep) :]
                        if sep_pos != -1
                        else current[overlap_start:]
                    )
                    current = f"{tail}{sep}{part}" if tail else part
                else:
                    current = part

        if current.strip():
            chunks.append(current.strip())

        if len(chunks) == 1 and chunks[0] == content.strip():
            return _split(content, sep_index + 1)

        final: list[str] = []
        for piece in chunks:
            if len(piece) > max_size:
                final.extend(_split(piece, sep_index + 1))
            elif len(piece) >= 30:
                final.append(piece)
        return final

    result = _split(normalized, 0)
    return result if result else [normalized[:max_size]]


def chunk_pages(
    pages: list[tuple[int, str]],
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> list[dict[str, Any]]:
    """Chunk PDF pages while preserving 1-indexed page numbers for citations."""
    items: list[dict[str, Any]] = []
    chunk_index = 0
    for page_num, page_text in pages:
        for piece in chunk_text(page_text, chunk_size=chunk_size, overlap=overlap):
            items.append(
                {
                    "content": piece,
                    "page": page_num,
                    "chunk_index": chunk_index,
                }
            )
            chunk_index += 1
    return items


# ---- Embeddings ----

def _embed_batch_with_retry(
    texts: list[str],
    task_type: str,
    retries: int = 5,
    base_delay: float = 0.6,
) -> list[list[float]]:
    client = get_genai_client()
    for attempt in range(1, retries + 1):
        try:
            response = client.models.embed_content(
                model=settings.gemini_embedding_model,
                contents=texts,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=settings.embedding_dimensions,
                ),
            )
            embeddings = [list(e.values) for e in (response.embeddings or []) if e.values]
            if len(embeddings) != len(texts):
                raise RuntimeError(
                    f"Expected {len(texts)} embeddings, received {len(embeddings)}."
                )
            return embeddings
        except Exception as exc:
            message = str(exc)
            is_rate_limit = "429" in message or "RESOURCE_EXHAUSTED" in message or "Quota" in message
            if attempt == retries or not is_rate_limit:
                raise
            wait = base_delay * (2 ** attempt) + random.uniform(0.0, 0.3)
            logger.warning(
                "Embedding rate limited (attempt %d/%d). Retrying in %.2fs...",
                attempt,
                retries,
                wait,
            )
            time.sleep(wait)
    return []


def embed_texts(
    texts: list[str],
    task_type: str = "RETRIEVAL_DOCUMENT",
    batch_size: int = 20,
) -> list[list[float]]:
    """Generate embeddings in batches using Gemini."""
    all_embeddings: list[list[float]] = []
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        all_embeddings.extend(_embed_batch_with_retry(batch, task_type=task_type))
    return all_embeddings


# ---- ChromaDB Vector Store ----

def index_document_chunks(
    user_id: str,
    doc_id: str,
    doc_name: str,
    source_type: str,
    chunks: list[dict[str, Any]],
    embeddings: list[list[float]] | None = None,
) -> int:
    """Embed (if not supplied) and upsert document chunks into ChromaDB."""
    if not chunks:
        raise ValueError("No text chunks available to index.")

    texts = [c["content"] for c in chunks]
    vectors = embeddings if embeddings is not None else embed_texts(texts, task_type="RETRIEVAL_DOCUMENT")

    ids = [f"{doc_id}_{c['chunk_index']}" for c in chunks]
    metadatas = [
        {
            "user_id": user_id,
            "doc_id": doc_id,
            "doc_name": doc_name,
            "source_type": source_type,
            "chunk_index": int(c["chunk_index"]),
            "page": int(c.get("page") or 0),
        }
        for c in chunks
    ]

    collection = get_collection()
    upsert_batch = 100
    for start in range(0, len(ids), upsert_batch):
        collection.upsert(
            ids=ids[start : start + upsert_batch],
            documents=texts[start : start + upsert_batch],
            embeddings=vectors[start : start + upsert_batch],
            metadatas=metadatas[start : start + upsert_batch],
        )

    return len(chunks)


def retrieve_context(
    user_id: str,
    query: str,
    top_k: int | None = None,
    doc_ids: list[str] | None = None,
    min_similarity: float | None = None,
    query_embedding: list[float] | None = None,
) -> list[dict[str, Any]]:
    """Run cosine similarity search scoped to the user (and optional document IDs)."""
    collection = get_collection()
    if collection.count() == 0:
        return []

    k = top_k or settings.default_top_k
    threshold = settings.min_similarity if min_similarity is None else min_similarity

    vector = (
        query_embedding
        if query_embedding is not None
        else embed_texts([query], task_type="RETRIEVAL_QUERY")[0]
    )

    if doc_ids:
        where_filter: dict[str, Any] = {
            "$and": [
                {"user_id": user_id},
                {"doc_id": {"$in": doc_ids}},
            ]
        }
    else:
        where_filter = {"user_id": user_id}

    results = collection.query(
        query_embeddings=[vector],
        n_results=k,
        where=where_filter,
        include=["documents", "metadatas", "distances"],
    )

    docs = (results.get("documents") or [[]])[0]
    metas = (results.get("metadatas") or [[]])[0]
    dists = (results.get("distances") or [[]])[0]

    matches: list[dict[str, Any]] = []
    for content, meta, dist in zip(docs, metas, dists):
        similarity = max(0.0, min(1.0, 1.0 - float(dist)))
        if similarity < threshold:
            continue
        page_val = int(meta.get("page") or 0)
        matches.append(
            {
                "doc_id": meta.get("doc_id", ""),
                "doc_name": meta.get("doc_name", "Document"),
                "source_type": meta.get("source_type", "file"),
                "chunk_index": int(meta.get("chunk_index", 0)),
                "page": page_val if page_val > 0 else None,
                "score": round(similarity, 4),
                "content": content,
            }
        )

    matches.sort(key=lambda item: item["score"], reverse=True)
    return matches


def get_document_chunks(user_id: str, doc_id: str) -> list[dict[str, Any]]:
    """Fetch all indexed chunks for a specific document sorted by chunk index."""
    collection = get_collection()
    results = collection.get(
        where={"$and": [{"user_id": user_id}, {"doc_id": doc_id}]},
        include=["documents", "metadatas"],
    )
    docs = results.get("documents") or []
    metas = results.get("metadatas") or []

    chunks: list[dict[str, Any]] = []
    for content, meta in zip(docs, metas):
        page_val = int(meta.get("page") or 0)
        chunks.append(
            {
                "chunk_index": int(meta.get("chunk_index", 0)),
                "page": page_val if page_val > 0 else None,
                "content": content,
            }
        )
    chunks.sort(key=lambda item: item["chunk_index"])
    return chunks


def delete_document_vectors(user_id: str, doc_id: str) -> None:
    """Remove all ChromaDB vectors belonging to a document."""
    collection = get_collection()
    collection.delete(
        where={"$and": [{"user_id": user_id}, {"doc_id": doc_id}]},
    )

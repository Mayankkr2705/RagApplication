"""Document ingestion, listing, chunk inspection, and deletion routes."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from .. import auth, db, rag
from ..config import settings
from ..schemas import UrlIngestRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/documents", tags=["documents"])

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".csv", ".json"}


def _is_allowed_file(filename: str, content_type: str) -> bool:
    lower = filename.lower()
    if any(lower.endswith(ext) for ext in ALLOWED_EXTENSIONS):
        return True
    return content_type in {
        "application/pdf",
        "text/plain",
        "text/markdown",
        "text/csv",
        "application/json",
    }


@router.get("")
def list_user_documents(
    current_user: dict[str, Any] = Depends(auth.get_current_user),
) -> dict[str, Any]:
    docs = db.list_documents(current_user["id"])
    return {"documents": docs}


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_documents(
    files: list[UploadFile] = File(...),
    current_user: dict[str, Any] = Depends(auth.get_current_user),
) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="Please select at least one file.")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    created_docs: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for upload in files:
        filename = (upload.filename or "untitled.txt").strip()
        mime_type = upload.content_type or "application/octet-stream"

        if not _is_allowed_file(filename, mime_type):
            errors.append(
                {
                    "name": filename,
                    "error": "Unsupported file type. Upload PDF, TXT, MD, CSV, or JSON files.",
                }
            )
            continue

        file_bytes = await upload.read()
        if not file_bytes:
            errors.append({"name": filename, "error": "File is empty."})
            continue
        if len(file_bytes) > max_bytes:
            errors.append(
                {
                    "name": filename,
                    "error": f"File exceeds the {settings.max_upload_mb} MB limit.",
                }
            )
            continue

        is_pdf = mime_type == "application/pdf" or filename.lower().endswith(".pdf")
        doc = db.create_document(
            user_id=current_user["id"],
            name=filename,
            source_type="pdf" if is_pdf else "file",
            mime_type="application/pdf" if is_pdf else mime_type,
            status="processing",
        )

        try:
            if is_pdf:
                pages = rag.extract_pdf_pages(file_bytes)
                if not pages:
                    raise ValueError("No selectable text could be extracted from this PDF.")
                chunks = rag.chunk_pages(pages)
            else:
                raw_text = rag.extract_plain_text(file_bytes)
                if not raw_text:
                    raise ValueError("No text could be extracted from this file.")
                pieces = rag.chunk_text(raw_text)
                chunks = [
                    {"content": piece, "page": None, "chunk_index": idx}
                    for idx, piece in enumerate(pieces)
                ]

            chunk_count = rag.index_document_chunks(
                user_id=current_user["id"],
                doc_id=doc["id"],
                doc_name=filename,
                source_type="pdf" if is_pdf else "file",
                chunks=chunks,
            )
            db.update_document_status(doc["id"], status="ready", chunk_count=chunk_count)
            updated = db.get_document(doc["id"], current_user["id"])
            if updated:
                created_docs.append(updated)
        except Exception as exc:
            logger.exception("Failed to process document %s", filename)
            db.update_document_status(
                doc["id"],
                status="error",
                error_message=str(exc)[:300],
            )
            errors.append({"name": filename, "error": str(exc)})

    if not created_docs and errors:
        raise HTTPException(
            status_code=400,
            detail=errors[0]["error"],
        )

    return {"documents": created_docs, "errors": errors}


@router.post("/url", status_code=status.HTTP_201_CREATED)
def ingest_url(
    payload: UrlIngestRequest,
    current_user: dict[str, Any] = Depends(auth.get_current_user),
) -> dict[str, Any]:
    url = payload.url.strip()
    doc = db.create_document(
        user_id=current_user["id"],
        name=url,
        source_type="url",
        mime_type="text/html",
        source_url=url,
        status="processing",
    )

    try:
        title, raw_text = rag.fetch_url_content(url)
        if not raw_text:
            raise ValueError("No readable text could be extracted from that URL.")

        pieces = rag.chunk_text(raw_text)
        chunks = [
            {"content": piece, "page": None, "chunk_index": idx}
            for idx, piece in enumerate(pieces)
        ]
        chunk_count = rag.index_document_chunks(
            user_id=current_user["id"],
            doc_id=doc["id"],
            doc_name=title,
            source_type="url",
            chunks=chunks,
        )
        db.update_document_status(
            doc["id"],
            status="ready",
            chunk_count=chunk_count,
            name=title,
        )
        updated = db.get_document(doc["id"], current_user["id"])
        return {"document": updated}
    except Exception as exc:
        logger.exception("Failed to ingest URL %s", url)
        db.update_document_status(
            doc["id"],
            status="error",
            error_message=str(exc)[:300],
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{doc_id}/chunks")
def inspect_document_chunks(
    doc_id: str,
    current_user: dict[str, Any] = Depends(auth.get_current_user),
) -> dict[str, Any]:
    doc = db.get_document(doc_id, current_user["id"])
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    chunks = rag.get_document_chunks(current_user["id"], doc_id)
    return {"document": doc, "chunks": chunks}


@router.delete("/{doc_id}")
def remove_document(
    doc_id: str,
    current_user: dict[str, Any] = Depends(auth.get_current_user),
) -> dict[str, Any]:
    doc = db.get_document(doc_id, current_user["id"])
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    try:
        rag.delete_document_vectors(current_user["id"], doc_id)
    except Exception:
        logger.exception("Failed to delete vectors for document %s", doc_id)

    db.delete_document(doc_id, current_user["id"])
    return {"success": True}

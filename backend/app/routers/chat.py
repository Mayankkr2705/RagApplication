"""Conversation history and streaming RAG chat routes."""

from __future__ import annotations

import json
import logging
from collections.abc import Generator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from .. import auth, db, llm, rag
from ..schemas import ChatRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["chat"])


def _sse_event(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload)}\n\n"


@router.get("/conversations")
def list_user_conversations(
    current_user: dict[str, Any] = Depends(auth.get_current_user),
) -> dict[str, Any]:
    return {"conversations": db.list_conversations(current_user["id"])}


@router.post("/conversations", status_code=status.HTTP_201_CREATED)
def new_conversation(
    current_user: dict[str, Any] = Depends(auth.get_current_user),
) -> dict[str, Any]:
    conv = db.create_conversation(current_user["id"], title="New Chat")
    return {"conversation": conv}


@router.get("/conversations/{conversation_id}/messages")
def get_conversation_messages(
    conversation_id: str,
    current_user: dict[str, Any] = Depends(auth.get_current_user),
) -> dict[str, Any]:
    conv = db.get_conversation(conversation_id, current_user["id"])
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"conversation": conv, "messages": db.list_messages(conversation_id)}


@router.delete("/conversations/{conversation_id}")
def remove_conversation(
    conversation_id: str,
    current_user: dict[str, Any] = Depends(auth.get_current_user),
) -> dict[str, Any]:
    deleted = db.delete_conversation(conversation_id, current_user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"success": True}


@router.post("/chat")
def stream_chat(
    payload: ChatRequest,
    current_user: dict[str, Any] = Depends(auth.get_current_user),
) -> StreamingResponse:
    user_id = current_user["id"]
    question = payload.message.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    if payload.conversation_id:
        conversation = db.get_conversation(payload.conversation_id, user_id)
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found.")
    else:
        title = llm.generate_conversation_title(question)
        conversation = db.create_conversation(user_id, title=title)

    # Load prior history before storing the current user message
    history = db.list_messages(conversation["id"])
    if conversation["title"] == "New Chat" and not history:
        new_title = llm.generate_conversation_title(question)
        db.update_conversation_title(conversation["id"], new_title)
        conversation["title"] = new_title

    db.add_message(conversation["id"], role="user", content=question)

    def event_generator() -> Generator[str, None, None]:
        yield _sse_event(
            {
                "type": "conversation",
                "conversation": conversation,
            }
        )

        sources: list[dict[str, Any]] = []
        full_answer = ""

        try:
            sources = rag.retrieve_context(
                user_id=user_id,
                query=question,
                top_k=payload.top_k,
                doc_ids=payload.doc_ids or None,
            )
            yield _sse_event({"type": "sources", "sources": sources})

            for delta in llm.stream_rag_answer(
                question=question,
                sources=sources,
                history=history,
            ):
                full_answer += delta
                yield _sse_event({"type": "chunk", "delta": delta})

            saved = db.add_message(
                conversation["id"],
                role="assistant",
                content=full_answer,
                sources=sources,
            )
            yield _sse_event(
                {
                    "type": "done",
                    "message_id": saved["id"],
                    "conversation": conversation,
                }
            )
        except Exception as exc:
            logger.exception("RAG streaming error")
            yield _sse_event(
                {
                    "type": "error",
                    "error": str(exc) or "Failed to generate answer.",
                }
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

"""Gemini LLM answer generation and SSE streaming with grounded RAG citations."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from google.genai import types

from .config import settings
from .rag import get_genai_client

SYSTEM_INSTRUCTION = """You are a helpful, accurate AI research assistant that answers questions strictly using the user's uploaded documents.

Rules:
- Ground every factual claim in the provided context excerpts.
- Cite supporting excerpts inline using bracketed numbers like [1] or [2] right after the relevant sentence or bullet.
- If the provided excerpts do not contain enough information to answer the question, clearly state that you could not find that information in the uploaded documents. Do not fabricate facts.
- Format responses cleanly with Markdown (short paragraphs, bullet points, or code blocks when helpful).
- Respond in the same language the user asks in.
"""


def build_rag_prompt(
    question: str,
    sources: list[dict[str, Any]],
    history: list[dict[str, Any]] | None = None,
) -> str:
    sections: list[str] = []

    if sources:
        formatted_sources: list[str] = []
        for idx, src in enumerate(sources, start=1):
            label = src.get("doc_name", "Document")
            if src.get("page"):
                label = f"{label}, p. {src['page']}"
            formatted_sources.append(f"[{idx}] ({label})\n{src['content']}")
        sections.append("Context excerpts:\n\n" + "\n\n---\n\n".join(formatted_sources))
    else:
        sections.append("Context excerpts: (No matching document excerpts were found.)")

    if history:
        recent = history[-6:]
        transcript = "\n".join(
            f"{'User' if m['role'] == 'user' else 'Assistant'}: {m['content'][:600]}"
            for m in recent
        )
        sections.append(f"Recent conversation:\n{transcript}")

    sections.append(f"User question: {question}")
    return "\n\n".join(sections)


def stream_rag_answer(
    question: str,
    sources: list[dict[str, Any]],
    history: list[dict[str, Any]] | None = None,
) -> Generator[str, None, None]:
    """Yield text deltas from Gemini for the given RAG prompt."""
    client = get_genai_client()
    prompt = build_rag_prompt(question=question, sources=sources, history=history)

    stream = client.models.generate_content_stream(
        model=settings.gemini_chat_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.3,
        ),
    )

    for chunk in stream:
        if chunk.text:
            yield chunk.text


def generate_conversation_title(first_message: str) -> str:
    cleaned = " ".join(first_message.strip().split())
    if not cleaned:
        return "New Chat"
    return cleaned[:48] + ("…" if len(cleaned) > 48 else "")

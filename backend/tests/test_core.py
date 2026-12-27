"""Self-contained unit tests for chunking, auth, SQLite DB, and ChromaDB retrieval."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# Add backend/ to import path
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))


def run_tests() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ["DATA_DIR"] = tmp
        os.environ["SQLITE_PATH"] = str(Path(tmp) / "test.db")
        os.environ["CHROMA_PERSIST_DIR"] = str(Path(tmp) / "chroma")
        os.environ["JWT_SECRET"] = "test-secret-key-for-unit-tests-only"

        from app import auth, db, llm, rag

        # 1. Database + Auth
        db.init_db()
        pw_hash = auth.hash_password("supersecret")
        assert auth.verify_password("supersecret", pw_hash)
        assert not auth.verify_password("wrongpass", pw_hash)

        user = db.create_user("Alice", "alice@example.com", pw_hash)
        fetched = db.get_user_by_email("ALICE@example.com")
        assert fetched is not None and fetched["id"] == user["id"]

        token = auth.create_access_token(user["id"], user["email"])
        decoded = auth.decode_access_token(token)
        assert decoded["sub"] == user["id"]

        # 2. Recursive Chunking
        sample_text = ("Paragraph one about FastAPI and Python RAG systems. " * 20) + "\n\n" + (
            "Paragraph two about ChromaDB cosine similarity search. " * 20
        )
        chunks = rag.chunk_text(sample_text, chunk_size=300, overlap=60)
        assert len(chunks) >= 4
        assert all(len(c) <= 320 for c in chunks)

        page_chunks = rag.chunk_pages([(1, "Page one intro text. " * 10), (2, "Page two details. " * 10)], chunk_size=200, overlap=40)
        assert any(c["page"] == 1 for c in page_chunks)
        assert any(c["page"] == 2 for c in page_chunks)

        # 3. Document + Conversation CRUD
        doc = db.create_document(user["id"], "notes.pdf", "pdf", "application/pdf")
        db.update_document_status(doc["id"], "ready", chunk_count=len(page_chunks))
        docs = db.list_documents(user["id"])
        assert len(docs) == 1 and docs[0]["status"] == "ready"

        conv = db.create_conversation(user["id"], title=llm.generate_conversation_title("What is RAG?"))
        db.add_message(conv["id"], "user", "What is RAG?")
        db.add_message(conv["id"], "assistant", "Retrieval-Augmented Generation [1].", sources=[{"doc_name": "notes.pdf", "page": 1, "score": 0.91}])
        msgs = db.list_messages(conv["id"])
        assert len(msgs) == 2 and msgs[1]["sources"][0]["page"] == 1

        # 4. ChromaDB index/query/inspect/delete (using synthetic embeddings)
        rag.reset_collection_cache()
        synthetic_chunks = [
            {"content": "ChromaDB stores vector embeddings on disk.", "page": 1, "chunk_index": 0},
            {"content": "FastAPI serves streaming SSE chat responses.", "page": 2, "chunk_index": 1},
        ]
        synthetic_embeddings = [
            [1.0, 0.0, 0.0, 0.0],
            [0.0, 1.0, 0.0, 0.0],
        ]
        count = rag.index_document_chunks(
            user_id=user["id"],
            doc_id=doc["id"],
            doc_name="notes.pdf",
            source_type="pdf",
            chunks=synthetic_chunks,
            embeddings=synthetic_embeddings,
        )
        assert count == 2

        hits = rag.retrieve_context(
            user_id=user["id"],
            query="Where are embeddings stored?",
            top_k=2,
            min_similarity=0.1,
            query_embedding=[0.98, 0.02, 0.0, 0.0],
        )
        assert len(hits) == 1
        assert "ChromaDB" in hits[0]["content"]
        assert hits[0]["page"] == 1
        assert hits[0]["score"] > 0.9

        inspected = rag.get_document_chunks(user["id"], doc["id"])
        assert len(inspected) == 2

        # User isolation check
        other_hits = rag.retrieve_context(
            user_id="someone-else",
            query="Where are embeddings stored?",
            top_k=2,
            min_similarity=0.1,
            query_embedding=[1.0, 0.0, 0.0, 0.0],
        )
        assert other_hits == []

        rag.delete_document_vectors(user["id"], doc["id"])
        assert rag.get_document_chunks(user["id"], doc["id"]) == []

        print("ALL BACKEND UNIT TESTS PASSED")


if __name__ == "__main__":
    run_tests()

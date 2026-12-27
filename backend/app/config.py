"""Application configuration loaded from environment variables."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
logger = logging.getLogger(__name__)


def _parse_origins(raw: str) -> list[str]:
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(
        default_factory=lambda: Path(os.getenv("DATA_DIR", str(BASE_DIR / "data")))
    )
    chroma_persist_dir: Path = field(
        default_factory=lambda: Path(
            os.getenv(
                "CHROMA_PERSIST_DIR",
                str(Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))) / "chroma"),
            )
        )
    )
    sqlite_path: Path = field(
        default_factory=lambda: Path(
            os.getenv(
                "SQLITE_PATH",
                str(Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))) / "ragchat.db"),
            )
        )
    )

    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_chat_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_CHAT_MODEL", "gemini-3.5-flash-lite")
    )
    gemini_embedding_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
    )
    embedding_dimensions: int = field(
        default_factory=lambda: int(os.getenv("EMBEDDING_DIMENSIONS", "768"))
    )

    jwt_secret: str = field(
        default_factory=lambda: os.getenv("JWT_SECRET", "dev-only-change-me-in-production")
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = field(
        default_factory=lambda: int(os.getenv("JWT_EXPIRE_HOURS", "168"))
    )

    chunk_size: int = field(default_factory=lambda: int(os.getenv("CHUNK_SIZE", "800")))
    chunk_overlap: int = field(
        default_factory=lambda: int(os.getenv("CHUNK_OVERLAP", "150"))
    )
    default_top_k: int = field(default_factory=lambda: int(os.getenv("DEFAULT_TOP_K", "5")))
    min_similarity: float = field(
        default_factory=lambda: float(os.getenv("MIN_SIMILARITY", "0.25"))
    )
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "15")))

    cors_origins: list[str] = field(
        default_factory=lambda: _parse_origins(
            os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
        )
    )
    frontend_dist_dir: str = field(
        default_factory=lambda: os.getenv("FRONTEND_DIST_DIR", "")
    )


settings = Settings()

if settings.jwt_secret == "dev-only-change-me-in-production":
    logger.warning(
        "Using default JWT_SECRET. Set a strong JWT_SECRET env var before deploying."
    )

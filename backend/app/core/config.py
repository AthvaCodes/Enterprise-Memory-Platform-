"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"


class Settings(BaseSettings):
    """Typed runtime settings for the MEMORY platform backend."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "MEMORY Enterprise AI Operating Platform"
    ENVIRONMENT: str = "development"

    # Security
    SECRET_KEY: str = os.environ.get("MEMORY_SECRET_KEY") or secrets.token_urlsafe(48)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    DEMO_PASSWORD: str = "Memory@2026!"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    RATE_LIMIT_PER_MINUTE: int = 120

    # Database
    DATABASE_URL: str = f"sqlite:///{(DATA_DIR / 'memory.db').as_posix()}"

    # Vector Database (Qdrant)
    QDRANT_MODE: str = "local"  # "local" (free embedded disk) | "memory" | "remote"
    QDRANT_PATH: str = str(DATA_DIR / "qdrant")
    QDRANT_URL: str = ""
    QDRANT_API_KEY: str = ""
    QDRANT_COLLECTION: str = "company_memory"
    VECTOR_DIM: int = 384

    # AI / CrewAI LLM Configuration
    LLM_PROVIDER: str = "local"  # "openai" | "gemini" | "ollama" | "local"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini/gemini-3.6-flash"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"

    # Uploads
    UPLOAD_DIR: str = str(DATA_DIR / "uploads")
    MAX_UPLOAD_MB: int = 25

    # Meeting reminders: SMTP is optional; in-app notifications are always stored.
    REMINDER_POLL_SECONDS: int = 30
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_USE_TLS: bool = True
    SENDGRID_API_KEY: str = ""

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def effective_llm_provider(self) -> str:
        provider = self.LLM_PROVIDER.lower().strip()
        if provider == "openai" and self.OPENAI_API_KEY:
            return "openai"
        if provider == "gemini" and self.GEMINI_API_KEY:
            return "gemini"
        if provider == "ollama":
            return "ollama"
        if self.OPENAI_API_KEY:
            return "openai"
        if self.GEMINI_API_KEY:
            return "gemini"
        return "local"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    if settings.QDRANT_MODE == "local":
        Path(settings.QDRANT_PATH).mkdir(parents=True, exist_ok=True)
    return settings

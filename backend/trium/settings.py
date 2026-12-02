"""Platform settings, read only from environment variables (prefix ``TRIUM_``).

Secrets (database password, provider API keys) never live in the repository or
in files served to the browser. In development, put them in ``backend/.env``,
which is ignored by git.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TRIUM_",
        env_file=_BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: SecretStr = Field(
        default=SecretStr("postgresql+psycopg://trium:trium@localhost:5432/trium"),
        description="SQLAlchemy URL of the PostgreSQL database.",
    )
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        description="Redis used as Celery broker and result backend.",
    )
    storage_root: Path = Field(
        default=_BACKEND_ROOT / "storage" / "trium",
        description="Root folder of the local content-addressed blob store.",
    )
    max_upload_mb: int = Field(default=2048, ge=1, description="Upload size limit.")
    ffprobe_path: str = Field(default="ffprobe")
    cookie_secure: bool = Field(
        default=False,
        description="Send the session cookie only over HTTPS. Enable in production.",
    )
    cookie_samesite: Literal["lax", "strict", "none"] = Field(
        default="lax",
        description="SameSite of the session cookie. 'none' (needs cookie_secure) lets the app work inside "
        "another site's frame, e.g. the Hugging Face Space page.",
    )
    whisper_model: str = Field(
        default="small",
        description="faster-whisper model for captions (tiny, base, small, medium, large-v3).",
    )
    models_dir: Path = Field(
        default=_BACKEND_ROOT / "models" / "trium",
        description="Where downloaded AI models are kept.",
    )
    celery_task_always_eager: bool = Field(
        default=False,
        description="Run Celery tasks inline. Only for tests and local debugging.",
    )

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()

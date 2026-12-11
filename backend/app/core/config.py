from functools import lru_cache
import logging
from typing import Any, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

_TRUTHY_STRINGS = {"1", "true", "t", "yes", "y", "on"}
_FALSY_STRINGS = {"0", "false", "f", "no", "n", "off", ""}


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Offscript API"
    app_description: str = "Backend services for Offscript"
    app_version: str = "1.0.0"
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @field_validator(
        "supabase_url",
        "supabase_anon_key",
        "supabase_service_role_key",
        mode="before",
    )
    @classmethod
    def _strip_supabase_fields(cls, value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip().strip('"').strip("'").strip()
            return cleaned or None
        return str(value).strip() or None

    @field_validator("debug", mode="before")
    @classmethod
    def _coerce_debug_flag(cls, value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, int):
            return bool(value)
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in _TRUTHY_STRINGS:
                return True
            if normalized in _FALSY_STRINGS:
                return False
            logger.warning(
                "Invalid non-boolean DEBUG value %r in environment; defaulting debug=False.",
                value,
            )
            return False
        logger.warning(
            "Unexpected DEBUG value %r in environment; defaulting debug=False.",
            value,
        )
        return False

    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    supabase_service_role_key: str | None = None
    supabase_recordings_bucket: str = "offscript-recordings"
    max_audio_upload_bytes: int = 25 * 1024 * 1024

    celery_broker_url: str | None = None
    celery_result_backend: str | None = None

    stt_provider: str = "whisper_compatible"
    stt_api_base_url: str = "https://api.openai.com/v1"
    stt_api_key: str | None = None
    stt_model: str = "whisper-1"

    llm_provider: str = "openai_compatible"
    llm_api_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()

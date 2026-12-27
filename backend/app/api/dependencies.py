from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.supabase import AuthenticatedUser, verify_access_token
from app.providers.registry import normalize_provider_id

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class AIRequestConfig:
    """Per-request AI provider, model, base URL, and key overrides from headers.

    Keys are kept only in request memory and are never logged or persisted.
    """

    stt_provider: str | None = None
    stt_model: str | None = None
    stt_api_key: str | None = None
    stt_base_url: str | None = None
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = None
    llm_base_url: str | None = None


def _clean_header(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """Extract and verify the Bearer access token from the Authorization header."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return verify_access_token(credentials.credentials.strip(), settings)


def get_optional_gemini_api_key(
    x_gemini_api_key: str | None = Header(default=None, alias="X-Gemini-Api-Key"),
) -> str | None:
    """Read user-supplied Gemini API key from request header without logging it."""
    return _clean_header(x_gemini_api_key)


def get_ai_request_config(
    x_stt_provider: str | None = Header(default=None, alias="X-STT-Provider"),
    x_stt_model: str | None = Header(default=None, alias="X-STT-Model"),
    x_stt_api_key: str | None = Header(default=None, alias="X-STT-Api-Key"),
    x_stt_base_url: str | None = Header(default=None, alias="X-STT-Base-Url"),
    x_llm_provider: str | None = Header(default=None, alias="X-LLM-Provider"),
    x_llm_model: str | None = Header(default=None, alias="X-LLM-Model"),
    x_llm_api_key: str | None = Header(default=None, alias="X-LLM-Api-Key"),
    x_llm_base_url: str | None = Header(default=None, alias="X-LLM-Base-Url"),
    x_ai_api_key: str | None = Header(default=None, alias="X-AI-Api-Key"),
    x_gemini_api_key: str | None = Header(default=None, alias="X-Gemini-Api-Key"),
) -> AIRequestConfig:
    """Extract per-request AI provider settings and API keys from headers."""
    shared_key = _clean_header(x_ai_api_key) or _clean_header(x_gemini_api_key)
    stt_provider = _clean_header(x_stt_provider)
    llm_provider = _clean_header(x_llm_provider)

    stt_key = _clean_header(x_stt_api_key)
    if stt_key is None and (
        stt_provider is None or normalize_provider_id(stt_provider) == "gemini"
    ):
        stt_key = shared_key

    llm_key = _clean_header(x_llm_api_key)
    if llm_key is None and (
        llm_provider is None or normalize_provider_id(llm_provider) == "gemini"
    ):
        llm_key = shared_key

    return AIRequestConfig(
        stt_provider=stt_provider,
        stt_model=_clean_header(x_stt_model),
        stt_api_key=stt_key,
        stt_base_url=_clean_header(x_stt_base_url),
        llm_provider=llm_provider,
        llm_model=_clean_header(x_llm_model),
        llm_api_key=llm_key,
        llm_base_url=_clean_header(x_llm_base_url),
    )


def require_gemini_api_key(
    api_key: str | None = Depends(get_optional_gemini_api_key),
) -> str:
    """Require a non-empty user-supplied Gemini API key from X-Gemini-Api-Key."""
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Please configure your Gemini API key before continuing.",
        )
    return api_key

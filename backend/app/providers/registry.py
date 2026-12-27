from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlparse

Capability = Literal["stt", "llm"]


@dataclass(frozen=True, slots=True)
class ProviderSpec:
    """Metadata and capabilities for a supported AI provider."""

    id: str
    label: str
    supports_stt: bool
    supports_llm: bool
    default_base_url: str
    default_stt_model: str | None
    default_llm_model: str | None
    stt_models: tuple[str, ...]
    llm_models: tuple[str, ...]
    allows_custom_base_url: bool = False
    key_placeholder: str = "sk-..."
    docs_url: str = ""


PROVIDERS: dict[str, ProviderSpec] = {
    "gemini": ProviderSpec(
        id="gemini",
        label="Google Gemini",
        supports_stt=True,
        supports_llm=True,
        default_base_url="https://generativelanguage.googleapis.com/v1beta",
        default_stt_model="gemini-3.5-transcribe",
        default_llm_model="gemini-3.5-flash-lite",
        stt_models=(
            "gemini-3.5-transcribe",
            "gemini-2.5-flash",
            "gemini-2.5-pro",
        ),
        llm_models=(
            "gemini-3.5-flash-lite",
            "gemini-2.5-flash",
            "gemini-2.5-pro",
        ),
        allows_custom_base_url=False,
        key_placeholder="AIza...",
        docs_url="https://aistudio.google.com/apikey",
    ),
    "openai": ProviderSpec(
        id="openai",
        label="OpenAI",
        supports_stt=True,
        supports_llm=True,
        default_base_url="https://api.openai.com/v1",
        default_stt_model="whisper-1",
        default_llm_model="gpt-4o-mini",
        stt_models=(
            "whisper-1",
            "gpt-4o-mini-transcribe",
            "gpt-4o-transcribe",
        ),
        llm_models=(
            "gpt-4o-mini",
            "gpt-4o",
            "gpt-4.1-mini",
            "gpt-4.1",
        ),
        allows_custom_base_url=False,
        key_placeholder="sk-...",
        docs_url="https://platform.openai.com/api-keys",
    ),
    "groq": ProviderSpec(
        id="groq",
        label="Groq",
        supports_stt=True,
        supports_llm=True,
        default_base_url="https://api.groq.com/openai/v1",
        default_stt_model="whisper-large-v3-turbo",
        default_llm_model="llama-3.3-70b-versatile",
        stt_models=(
            "whisper-large-v3-turbo",
            "whisper-large-v3",
        ),
        llm_models=(
            "llama-3.3-70b-versatile",
            "llama-3.1-8b-instant",
        ),
        allows_custom_base_url=False,
        key_placeholder="gsk_...",
        docs_url="https://console.groq.com/keys",
    ),
    "anthropic": ProviderSpec(
        id="anthropic",
        label="Anthropic",
        supports_stt=False,
        supports_llm=True,
        default_base_url="https://api.anthropic.com/v1",
        default_stt_model=None,
        default_llm_model="claude-3-5-haiku-latest",
        stt_models=(),
        llm_models=(
            "claude-3-5-haiku-latest",
            "claude-sonnet-4-20250514",
            "claude-3-7-sonnet-latest",
        ),
        allows_custom_base_url=False,
        key_placeholder="sk-ant-...",
        docs_url="https://console.anthropic.com/settings/keys",
    ),
    "deepgram": ProviderSpec(
        id="deepgram",
        label="Deepgram",
        supports_stt=True,
        supports_llm=False,
        default_base_url="https://api.deepgram.com/v1",
        default_stt_model="nova-3",
        default_llm_model=None,
        stt_models=(
            "nova-3",
            "nova-2",
        ),
        llm_models=(),
        allows_custom_base_url=False,
        key_placeholder="dg_...",
        docs_url="https://console.deepgram.com/",
    ),
    "openai_compatible": ProviderSpec(
        id="openai_compatible",
        label="OpenAI-Compatible (Custom)",
        supports_stt=True,
        supports_llm=True,
        default_base_url="https://api.openai.com/v1",
        default_stt_model="whisper-1",
        default_llm_model="gpt-4o-mini",
        stt_models=("whisper-1",),
        llm_models=("gpt-4o-mini",),
        allows_custom_base_url=True,
        key_placeholder="sk-...",
        docs_url="",
    ),
}

# Legacy alias support for existing backend defaults
PROVIDER_ALIASES: dict[str, str] = {
    "whisper_compatible": "openai_compatible",
}


def normalize_provider_id(provider: str | None) -> str:
    """Normalize provider identifier and resolve legacy aliases."""
    cleaned = (provider or "").strip().lower()
    return PROVIDER_ALIASES.get(cleaned, cleaned)


def get_provider_spec(provider: str | None) -> ProviderSpec | None:
    """Return the ProviderSpec for a normalized provider id, or None if unknown."""
    normalized = normalize_provider_id(provider)
    return PROVIDERS.get(normalized)


def validate_custom_base_url(base_url: str) -> str:
    """Validate and normalize a custom base URL to prevent unsafe schemes."""
    cleaned = base_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme == "https" and parsed.netloc:
        return cleaned
    if (
        parsed.scheme == "http"
        and parsed.hostname in {"localhost", "127.0.0.1"}
    ):
        return cleaned
    raise ValueError(
        "Custom base URL must use https:// (or http://localhost for local development)."
    )


def resolve_base_url(
    provider: str,
    configured_or_override_url: str | None,
) -> str:
    """Resolve the effective API base URL for a provider."""
    spec = get_provider_spec(provider)
    if spec is None:
        raise ValueError(f"Unsupported provider: {provider}")

    if spec.allows_custom_base_url and configured_or_override_url:
        return validate_custom_base_url(configured_or_override_url)

    return spec.default_base_url

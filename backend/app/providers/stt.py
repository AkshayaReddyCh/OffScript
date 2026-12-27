import base64
from dataclasses import dataclass
import logging
from typing import Any, Callable

import httpx

from app.core.config import Settings
from app.providers.registry import (
    get_provider_spec,
    normalize_provider_id,
    resolve_base_url,
)

logger = logging.getLogger(__name__)

GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
OPENAI_DEFAULT_BASE_URL = "https://api.openai.com/v1"
VERBATIM_TRANSCRIPTION_PROMPT = (
    "Transcribe verbatim. Preserve filler words such as um, uh, like, "
    "you know, repetitions, and false starts."
)


class STTConfigurationError(RuntimeError):
    """Raised when the STT provider is not configured or credentials/model are invalid."""


class STTExecutionError(RuntimeError):
    """Raised when the STT provider request fails."""


@dataclass(frozen=True, slots=True)
class TranscriptionResult:
    text: str
    provider: str
    segments: list[dict[str, Any]] | None = None
    duration_seconds: float | None = None


def _resolve_gemini_base_url(configured_base_url: str) -> str:
    cleaned = configured_base_url.strip().rstrip("/")
    if not cleaned or cleaned == OPENAI_DEFAULT_BASE_URL:
        return GEMINI_API_BASE_URL
    return cleaned


def _extract_gemini_text(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return ""
    first = candidates[0]
    if not isinstance(first, dict):
        return ""
    content = first.get("content")
    if not isinstance(content, dict):
        return ""
    parts = content.get("parts")
    if not isinstance(parts, list):
        return ""
    texts = [
        str(part.get("text", ""))
        for part in parts
        if isinstance(part, dict) and part.get("text")
    ]
    return "\n".join(texts).strip()


def _safe_provider_error(response: httpx.Response) -> str:
    try:
        data = response.json()
    except Exception:
        return ""
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict) and err.get("message"):
            return str(err["message"])[:200]
        if isinstance(err, str):
            return err[:200]
        if data.get("message"):
            return str(data["message"])[:200]
        if data.get("err_msg"):
            return str(data["err_msg"])[:200]
    return ""


def _raise_stt_http_error(
    exc: httpx.HTTPStatusError,
    provider_label: str,
    model: str,
) -> None:
    code = exc.response.status_code
    detail = _safe_provider_error(exc.response)
    lowered = detail.lower()
    logger.error("%s STT HTTP status error: %s", provider_label, code)

    if code in (401, 403):
        raise STTConfigurationError(
            f"Your {provider_label} API key is invalid or unauthorized. Please check your AI setup."
        ) from exc
    if code == 404 or "model" in lowered and ("not found" in lowered or "does not exist" in lowered):
        raise STTConfigurationError(
            f"The model '{model}' is not supported or unavailable for {provider_label}."
        ) from exc
    if code == 400:
        if "api key" in lowered or "invalid key" in lowered:
            raise STTConfigurationError(
                f"Your {provider_label} API key is invalid. Please check your AI setup."
            ) from exc
        if "model" in lowered:
            raise STTConfigurationError(
                f"The model '{model}' is not supported by {provider_label}."
            ) from exc
        raise STTExecutionError(
            f"{provider_label} rejected the transcription request."
        ) from exc
    if code == 429:
        raise STTExecutionError(
            f"{provider_label} quota exceeded or rate-limited. Please check your provider billing or quota."
        ) from exc
    raise STTExecutionError(
        f"{provider_label} speech-to-text transcription failed (HTTP {code})."
    ) from exc


def _transcribe_with_gemini(
    audio_bytes: bytes,
    mime_type: str,
    base_url: str,
    model: str,
    api_key: str,
    provider_id: str,
) -> TranscriptionResult:
    normalized_mime = mime_type.split(";")[0].strip().lower() or "audio/webm"
    if normalized_mime == "video/webm":
        normalized_mime = "audio/webm"

    url = f"{base_url}/models/{model}:generateContent"
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    }
    body = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            f"{VERBATIM_TRANSCRIPTION_PROMPT} "
                            "Return only the transcript text."
                        )
                    },
                    {
                        "inlineData": {
                            "mimeType": normalized_mime,
                            "data": base64.b64encode(audio_bytes).decode("ascii"),
                        }
                    },
                ],
            }
        ]
    }

    try:
        with httpx.Client(timeout=120.0) as client:
            response = client.post(url, headers=headers, json=body)
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPStatusError as exc:
        _raise_stt_http_error(exc, "Google Gemini", model)
    except httpx.HTTPError as exc:
        logger.error("Gemini STT HTTP error: %s", type(exc).__name__)
        raise STTExecutionError("Network error reaching Google Gemini.") from exc
    except Exception as exc:
        logger.exception("Unexpected error during Gemini STT transcription")
        raise STTExecutionError("Speech-to-text transcription failed.") from exc

    text = _extract_gemini_text(payload)
    if not text:
        raise STTExecutionError("Google Gemini returned an empty transcript.")

    return TranscriptionResult(text=text, provider=provider_id)


def _transcribe_with_openai_compatible(
    audio_bytes: bytes,
    mime_type: str,
    base_url: str,
    model: str,
    api_key: str,
    provider_id: str,
    provider_label: str,
) -> TranscriptionResult:
    ext = mime_type.split("/")[-1].split(";")[0].strip() or "webm"
    url = f"{base_url.rstrip('/')}/audio/transcriptions"
    headers = {"Authorization": f"Bearer {api_key}"}
    data: dict[str, str] = {
        "model": model,
        "prompt": VERBATIM_TRANSCRIPTION_PROMPT,
    }
    if provider_id in {"openai", "groq", "openai_compatible"}:
        # gpt-4o-transcribe / gpt-4o-mini-transcribe only support json/text, not verbose_json
        if "gpt-4o" in model:
            data["response_format"] = "json"
        else:
            data["response_format"] = "verbose_json"
    files = {"file": (f"recording.{ext}", audio_bytes, mime_type)}

    try:
        with httpx.Client(timeout=120.0) as client:
            response = client.post(url, headers=headers, data=data, files=files)
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPStatusError as exc:
        _raise_stt_http_error(exc, provider_label, model)
    except httpx.HTTPError as exc:
        logger.error("%s STT HTTP error: %s", provider_label, type(exc).__name__)
        raise STTExecutionError(
            f"Network error reaching {provider_label}."
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error during %s STT transcription", provider_label)
        raise STTExecutionError("Speech-to-text transcription failed.") from exc

    text = str(payload.get("text", "")).strip()
    if not text:
        raise STTExecutionError(f"{provider_label} returned an empty transcript.")

    segments = payload.get("segments")
    duration = payload.get("duration")
    return TranscriptionResult(
        text=text,
        provider=provider_id,
        segments=segments if isinstance(segments, list) else None,
        duration_seconds=float(duration) if duration is not None else None,
    )


def _transcribe_with_deepgram(
    audio_bytes: bytes,
    mime_type: str,
    base_url: str,
    model: str,
    api_key: str,
    provider_id: str,
) -> TranscriptionResult:
    normalized_mime = mime_type.split(";")[0].strip().lower() or "audio/webm"
    url = f"{base_url.rstrip('/')}/listen"
    headers = {
        "Authorization": f"Token {api_key}",
        "Content-Type": normalized_mime,
    }
    params = {
        "model": model,
        "smart_format": "true",
        "filler_words": "true",
        "punctuate": "true",
    }

    try:
        with httpx.Client(timeout=120.0) as client:
            response = client.post(
                url, headers=headers, params=params, content=audio_bytes
            )
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPStatusError as exc:
        _raise_stt_http_error(exc, "Deepgram", model)
    except httpx.HTTPError as exc:
        logger.error("Deepgram STT HTTP error: %s", type(exc).__name__)
        raise STTExecutionError("Network error reaching Deepgram.") from exc
    except Exception as exc:
        logger.exception("Unexpected error during Deepgram STT transcription")
        raise STTExecutionError("Speech-to-text transcription failed.") from exc

    try:
        channels = payload["results"]["channels"]
        transcript = str(channels[0]["alternatives"][0]["transcript"]).strip()
        duration = payload.get("metadata", {}).get("duration")
    except (KeyError, IndexError, TypeError) as exc:
        raise STTExecutionError(
            "Deepgram returned an unexpected response."
        ) from exc

    if not transcript:
        raise STTExecutionError("Deepgram returned an empty transcript.")

    return TranscriptionResult(
        text=transcript,
        provider=provider_id,
        duration_seconds=float(duration) if duration is not None else None,
    )


STTAdapter = Callable[[bytes, str, str, str, str, str], TranscriptionResult]


def transcribe_audio(
    audio_bytes: bytes,
    mime_type: str,
    settings: Settings,
    api_key_override: str | None = None,
    provider_override: str | None = None,
    model_override: str | None = None,
    base_url_override: str | None = None,
) -> TranscriptionResult:
    """Transcribe audio using the selected STT provider.

    Preserves filler words, repetitions, and false starts.
    """
    raw_provider = provider_override or settings.stt_provider
    provider_id = normalize_provider_id(raw_provider)
    spec = get_provider_spec(provider_id)
    if spec is None or not spec.supports_stt:
        raise STTConfigurationError(
            f"'{raw_provider}' does not support speech-to-text transcription."
        )

    model = (
        model_override.strip()
        if model_override and model_override.strip()
        else (
            settings.stt_model
            if provider_id == normalize_provider_id(settings.stt_provider)
            else (spec.default_stt_model or settings.stt_model)
        )
    )

    try:
        if provider_id == "gemini":
            base_url = _resolve_gemini_base_url(
                base_url_override or settings.stt_api_base_url
            )
        else:
            configured_url = (
                base_url_override
                or (
                    settings.stt_api_base_url
                    if provider_id == normalize_provider_id(settings.stt_provider)
                    else None
                )
            )
            base_url = resolve_base_url(provider_id, configured_url)
    except ValueError as exc:
        raise STTConfigurationError(str(exc)) from exc

    effective_key = (
        api_key_override.strip()
        if api_key_override is not None
        else (
            settings.stt_api_key
            if provider_id == normalize_provider_id(settings.stt_provider)
            else None
        )
    )

    if not effective_key:
        raise STTConfigurationError(
            f"{spec.label} API key is required. Please configure your API key in AI setup."
        )

    if provider_id == "gemini":
        return _transcribe_with_gemini(
            audio_bytes, mime_type, base_url, model, effective_key, raw_provider
        )
    if provider_id == "deepgram":
        return _transcribe_with_deepgram(
            audio_bytes, mime_type, base_url, model, effective_key, provider_id
        )
    return _transcribe_with_openai_compatible(
        audio_bytes,
        mime_type,
        base_url,
        model,
        effective_key,
        raw_provider if raw_provider == "whisper_compatible" else provider_id,
        spec.label,
    )

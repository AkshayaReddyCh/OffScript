import base64
from dataclasses import dataclass
import logging
from typing import Any

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)

GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
OPENAI_DEFAULT_BASE_URL = "https://api.openai.com/v1"
VERBATIM_TRANSCRIPTION_PROMPT = (
    "Transcribe verbatim. Preserve filler words such as um, uh, like, "
    "you know, repetitions, and false starts."
)


class STTConfigurationError(RuntimeError):
    """Raised when the STT provider is not configured."""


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


def _transcribe_with_gemini(
    audio_bytes: bytes,
    mime_type: str,
    settings: Settings,
    api_key: str,
) -> TranscriptionResult:
    normalized_mime = mime_type.split(";")[0].strip().lower() or "audio/webm"
    if normalized_mime == "video/webm":
        normalized_mime = "audio/webm"

    base_url = _resolve_gemini_base_url(settings.stt_api_base_url)
    url = f"{base_url}/models/{settings.stt_model}:generateContent"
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
        code = exc.response.status_code
        logger.error("Gemini STT HTTP status error: %s", code)
        if code in (400, 401, 403):
            raise STTConfigurationError(
                "Your Gemini API key is invalid or unauthorized. Please update it in Gemini setup."
            ) from exc
        if code == 429:
            raise STTExecutionError(
                "Gemini API quota exceeded or rate-limited. Please check your Google AI Studio quota."
            ) from exc
        raise STTExecutionError("Speech-to-text transcription failed.") from exc
    except httpx.HTTPError as exc:
        logger.error("Gemini STT HTTP error: %s", type(exc).__name__)
        raise STTExecutionError("Speech-to-text transcription failed.") from exc
    except Exception as exc:
        logger.exception("Unexpected error during Gemini STT transcription")
        raise STTExecutionError("Speech-to-text transcription failed.") from exc

    text = _extract_gemini_text(payload)
    if not text:
        raise STTExecutionError("STT provider returned an empty transcript.")

    return TranscriptionResult(
        text=text,
        provider=settings.stt_provider,
    )


def transcribe_audio(
    audio_bytes: bytes,
    mime_type: str,
    settings: Settings,
    api_key_override: str | None = None,
) -> TranscriptionResult:
    """Transcribe audio using the configured STT provider (Whisper-compatible or Gemini).

    Preserves filler words, repetitions, and false starts via verbatim prompt.
    """
    is_gemini = settings.stt_provider.strip().lower() == "gemini"
    effective_key = (
        api_key_override.strip()
        if api_key_override is not None
        else (None if is_gemini else settings.stt_api_key)
    )
    if is_gemini and api_key_override is None:
        # Allow explicit test Settings(stt_api_key=...) only when called directly without override
        effective_key = settings.stt_api_key

    if not effective_key:
        raise STTConfigurationError(
            "Gemini API key is required. Please add your Gemini API key in Gemini setup."
            if is_gemini
            else "STT API key is not configured."
        )

    if is_gemini:
        return _transcribe_with_gemini(audio_bytes, mime_type, settings, effective_key)

    ext = mime_type.split("/")[-1].split(";")[0].strip() or "webm"
    url = f"{settings.stt_api_base_url.rstrip('/')}/audio/transcriptions"
    headers = {"Authorization": f"Bearer {settings.stt_api_key}"}
    data = {
        "model": settings.stt_model,
        "response_format": "verbose_json",
        "prompt": VERBATIM_TRANSCRIPTION_PROMPT,
    }
    files = {"file": (f"recording.{ext}", audio_bytes, mime_type)}

    try:
        with httpx.Client(timeout=120.0) as client:
            response = client.post(url, headers=headers, data=data, files=files)
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        logger.error("STT provider HTTP error: %s", type(exc).__name__)
        raise STTExecutionError("Speech-to-text transcription failed.") from exc
    except Exception as exc:
        logger.exception("Unexpected error during STT transcription")
        raise STTExecutionError("Speech-to-text transcription failed.") from exc

    text = str(payload.get("text", "")).strip()
    if not text:
        raise STTExecutionError("STT provider returned an empty transcript.")

    segments = payload.get("segments")
    duration = payload.get("duration")
    return TranscriptionResult(
        text=text,
        provider=settings.stt_provider,
        segments=segments if isinstance(segments, list) else None,
        duration_seconds=float(duration) if duration is not None else None,
    )

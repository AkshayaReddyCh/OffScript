from dataclasses import dataclass
import json
import logging
from typing import Any

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)

PROMPT_VERSION = "v1.0"
GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
OPENAI_DEFAULT_BASE_URL = "https://api.openai.com/v1"


class LLMConfigurationError(RuntimeError):
    """Raised when the LLM provider is not configured."""


class LLMExecutionError(RuntimeError):
    """Raised when the LLM provider request fails."""


@dataclass(frozen=True, slots=True)
class ImprovementFeedback:
    could_be_improved: list[str]
    what_improved: list[str]


@dataclass(frozen=True, slots=True)
class ImprovementResult:
    improved_text: str
    provider: str
    model: str
    prompt_version: str
    feedback: ImprovementFeedback | None = None


def _resolve_gemini_base_url(configured_base_url: str) -> str:
    cleaned = configured_base_url.strip().rstrip("/")
    if not cleaned or cleaned == OPENAI_DEFAULT_BASE_URL:
        return GEMINI_API_BASE_URL
    return cleaned


def _extract_gemini_text(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise LLMExecutionError("LLM provider returned an unexpected response.")
    first = candidates[0]
    if not isinstance(first, dict):
        raise LLMExecutionError("LLM provider returned an unexpected response.")
    content = first.get("content")
    if not isinstance(content, dict):
        raise LLMExecutionError("LLM provider returned an unexpected response.")
    parts = content.get("parts")
    if not isinstance(parts, list):
        raise LLMExecutionError("LLM provider returned an unexpected response.")
    texts = [
        str(part.get("text", ""))
        for part in parts
        if isinstance(part, dict) and part.get("text")
    ]
    return "\n".join(texts).strip()


def _clean_feedback_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()][:5]


def _parse_improvement_payload(raw_text: str) -> tuple[str, ImprovementFeedback | None]:
    stripped = raw_text.strip()
    candidate = stripped
    if candidate.startswith("```"):
        lines = candidate.splitlines()
        if len(lines) >= 3 and lines[-1].strip().startswith("```"):
            candidate = "\n".join(lines[1:-1]).strip()

    try:
        parsed = json.loads(candidate)
    except (json.JSONDecodeError, TypeError):
        return stripped, None

    if not isinstance(parsed, dict):
        return stripped, None

    improved = str(parsed.get("improved_text") or "").strip()
    if not improved:
        return stripped, None

    fb_raw = parsed.get("feedback")
    if isinstance(fb_raw, dict):
        could = _clean_feedback_list(fb_raw.get("could_be_improved"))
        better = _clean_feedback_list(fb_raw.get("what_improved"))
        if could or better:
            return improved, ImprovementFeedback(
                could_be_improved=could,
                what_improved=better,
            )
    return improved, None


def _improve_with_gemini(
    system_prompt: str,
    user_prompt: str,
    settings: Settings,
    api_key: str,
) -> ImprovementResult:
    base_url = _resolve_gemini_base_url(settings.llm_api_base_url)
    url = f"{base_url}/models/{settings.llm_model}:generateContent"
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    }
    body = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.3,
            "responseMimeType": "application/json",
        },
    }

    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(url, headers=headers, json=body)
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        logger.error("Gemini LLM HTTP status error: %s", code)
        if code in (400, 401, 403):
            raise LLMConfigurationError(
                "Your Gemini API key is invalid or unauthorized. Please update it in Gemini setup."
            ) from exc
        if code == 429:
            raise LLMExecutionError(
                "Gemini API quota exceeded or rate-limited. Please check your Google AI Studio quota."
            ) from exc
        raise LLMExecutionError("Transcript improvement generation failed.") from exc
    except httpx.HTTPError as exc:
        logger.error("Gemini LLM HTTP error: %s", type(exc).__name__)
        raise LLMExecutionError("Transcript improvement generation failed.") from exc
    except Exception as exc:
        logger.exception("Unexpected error during Gemini LLM improvement")
        raise LLMExecutionError("Transcript improvement generation failed.") from exc

    raw_output = _extract_gemini_text(payload)
    if not raw_output:
        raise LLMExecutionError("LLM provider returned empty content.")

    improved, feedback = _parse_improvement_payload(raw_output)
    return ImprovementResult(
        improved_text=improved,
        provider=settings.llm_provider,
        model=settings.llm_model,
        prompt_version=PROMPT_VERSION,
        feedback=feedback,
    )


def validate_gemini_api_key(
    api_key: str,
    settings: Settings,
) -> tuple[bool, str]:
    """Validate a user-supplied Gemini API key with a minimal generateContent call."""
    cleaned = api_key.strip()
    if not cleaned:
        return False, "Please enter a Gemini API key."

    base_url = _resolve_gemini_base_url(settings.llm_api_base_url)
    url = f"{base_url}/models/{settings.llm_model}:generateContent"
    headers = {
        "x-goog-api-key": cleaned,
        "Content-Type": "application/json",
    }
    body = {
        "contents": [{"role": "user", "parts": [{"text": "Reply with OK."}]}],
        "generationConfig": {"maxOutputTokens": 4, "temperature": 0.0},
    }

    try:
        with httpx.Client(timeout=15.0) as client:
            response = client.post(url, headers=headers, json=body)
            response.raise_for_status()
            return True, "Gemini API key verified."
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        logger.info("Gemini key validation failed with status %s", code)
        if code in (400, 401, 403):
            return (
                False,
                "Invalid Gemini API key or permission denied. Check your key in Google AI Studio.",
            )
        if code == 404:
            return (
                False,
                "The configured Gemini model is unavailable for this API key.",
            )
        if code == 429:
            return (
                False,
                "Gemini API quota exceeded or rate-limited. Check your Google AI Studio quota or billing.",
            )
        return False, "Unable to verify Gemini API key right now. Please try again."
    except httpx.HTTPError as exc:
        logger.warning("Gemini key validation network error: %s", type(exc).__name__)
        return False, "Network error reaching Google Gemini. Please try again."
    except Exception:
        logger.exception("Unexpected error during Gemini key validation")
        return False, "Unable to verify Gemini API key right now."


def generate_transcript_improvement(
    original_text: str,
    preferences: dict[str, Any],
    settings: Settings,
    api_key_override: str | None = None,
) -> ImprovementResult:
    """Generate an improved transcript using OpenAI-compatible or Gemini LLM API.

    Strictly preserves the speaker's original meaning and never invents facts.
    """
    is_gemini = settings.llm_provider.strip().lower() == "gemini"
    effective_key = (
        api_key_override.strip()
        if api_key_override is not None
        else settings.llm_api_key
    )
    if not effective_key:
        raise LLMConfigurationError(
            "Gemini API key is required. Please add your Gemini API key in Gemini setup."
            if is_gemini
            else "LLM API key is not configured."
        )

    prefs_str = json.dumps(preferences or {}, ensure_ascii=False)
    system_prompt = (
        "You are an editing assistant for spoken transcripts. Improve clarity, "
        "flow, and grammar according to the user's preferences while strictly "
        "preserving the speaker's exact meaning, tone, facts, and arguments. "
        "Never invent new facts, examples, statistics, or claims. "
        "Return ONLY valid JSON with this exact structure: "
        '{"improved_text": "<edited transcript>", '
        '"feedback": {"could_be_improved": ["<concise point grounded in original>"], '
        '"what_improved": ["<concise point explaining actual edit>"]}}. '
        "In could_be_improved, list 2-4 specific weaknesses actually present in the "
        "original transcript (such as unclear sentence construction, repeated filler "
        "expressions, grammatical mistakes, incomplete thoughts, unnecessary repetition, "
        "or awkward phrasing). Do not invent mistakes or comment on accent or pronunciation. "
        "In what_improved, list 2-4 concrete improvements made in the edited version."
    )
    user_prompt = (
        f"Preferences: {prefs_str}\n\n"
        f"Original transcript:\n{original_text}"
    )

    if is_gemini:
        return _improve_with_gemini(system_prompt, user_prompt, settings, effective_key)

    url = f"{settings.llm_api_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }

    body = {
        "model": settings.llm_model,
        "temperature": 0.3,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(url, headers=headers, json=body)
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        logger.error("LLM provider HTTP error: %s", type(exc).__name__)
        raise LLMExecutionError("Transcript improvement generation failed.") from exc
    except Exception as exc:
        logger.exception("Unexpected error during LLM improvement")
        raise LLMExecutionError("Transcript improvement generation failed.") from exc

    try:
        raw_output = str(
            payload["choices"][0]["message"]["content"]
        ).strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMExecutionError(
            "LLM provider returned an unexpected response."
        ) from exc

    if not raw_output:
        raise LLMExecutionError("LLM provider returned empty content.")

    improved, feedback = _parse_improvement_payload(raw_output)
    return ImprovementResult(
        improved_text=improved,
        provider=settings.llm_provider,
        model=settings.llm_model,
        prompt_version=PROMPT_VERSION,
        feedback=feedback,
    )

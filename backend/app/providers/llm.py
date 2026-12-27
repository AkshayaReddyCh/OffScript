from dataclasses import dataclass
import json
import logging
from typing import Any

import httpx

from app.core.config import Settings
from app.providers.registry import (
    Capability,
    get_provider_spec,
    normalize_provider_id,
    resolve_base_url,
)

logger = logging.getLogger(__name__)

PROMPT_VERSION = "v1.0"
GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
OPENAI_DEFAULT_BASE_URL = "https://api.openai.com/v1"
ANTHROPIC_VERSION = "2023-06-01"


class LLMConfigurationError(RuntimeError):
    """Raised when the LLM provider is not configured or credentials/model are invalid."""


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


def _parse_improvement_payload(
    raw_text: str,
) -> tuple[str, ImprovementFeedback | None]:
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
    return ""


def _raise_llm_http_error(
    exc: httpx.HTTPStatusError,
    provider_label: str,
    model: str,
) -> None:
    code = exc.response.status_code
    detail = _safe_provider_error(exc.response)
    lowered = detail.lower()
    logger.error("%s LLM HTTP status error: %s", provider_label, code)

    if code in (401, 403):
        raise LLMConfigurationError(
            f"Your {provider_label} API key is invalid or unauthorized. Please check your AI setup."
        ) from exc
    if code == 404 or ("model" in lowered and ("not found" in lowered or "does not exist" in lowered)):
        raise LLMConfigurationError(
            f"The model '{model}' is not supported or unavailable for {provider_label}."
        ) from exc
    if code == 400:
        if "api key" in lowered or "invalid key" in lowered or "authentication" in lowered:
            raise LLMConfigurationError(
                f"Your {provider_label} API key is invalid. Please check your AI setup."
            ) from exc
        if "model" in lowered:
            raise LLMConfigurationError(
                f"The model '{model}' is not supported by {provider_label}."
            ) from exc
        raise LLMExecutionError(
            f"{provider_label} rejected the transcript improvement request."
        ) from exc
    if code == 429:
        raise LLMExecutionError(
            f"{provider_label} quota exceeded or rate-limited. Please check your provider billing or quota."
        ) from exc
    raise LLMExecutionError(
        f"{provider_label} transcript improvement failed (HTTP {code})."
    ) from exc


def _improve_with_gemini(
    system_prompt: str,
    user_prompt: str,
    base_url: str,
    model: str,
    api_key: str,
    provider_id: str,
) -> ImprovementResult:
    url = f"{base_url}/models/{model}:generateContent"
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
        _raise_llm_http_error(exc, "Google Gemini", model)
    except httpx.HTTPError as exc:
        logger.error("Gemini LLM HTTP error: %s", type(exc).__name__)
        raise LLMExecutionError("Network error reaching Google Gemini.") from exc
    except Exception as exc:
        logger.exception("Unexpected error during Gemini LLM improvement")
        raise LLMExecutionError("Transcript improvement generation failed.") from exc

    raw_output = _extract_gemini_text(payload)
    if not raw_output:
        raise LLMExecutionError("Google Gemini returned empty content.")

    improved, feedback = _parse_improvement_payload(raw_output)
    return ImprovementResult(
        improved_text=improved,
        provider=provider_id,
        model=model,
        prompt_version=PROMPT_VERSION,
        feedback=feedback,
    )


def _improve_with_anthropic(
    system_prompt: str,
    user_prompt: str,
    base_url: str,
    model: str,
    api_key: str,
    provider_id: str,
) -> ImprovementResult:
    url = f"{base_url.rstrip('/')}/messages"
    headers = {
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_VERSION,
        "Content-Type": "application/json",
    }
    body = {
        "model": model,
        "max_tokens": 2048,
        "temperature": 0.3,
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_prompt}],
    }

    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(url, headers=headers, json=body)
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPStatusError as exc:
        _raise_llm_http_error(exc, "Anthropic", model)
    except httpx.HTTPError as exc:
        logger.error("Anthropic LLM HTTP error: %s", type(exc).__name__)
        raise LLMExecutionError("Network error reaching Anthropic.") from exc
    except Exception as exc:
        logger.exception("Unexpected error during Anthropic LLM improvement")
        raise LLMExecutionError("Transcript improvement generation failed.") from exc

    content_blocks = payload.get("content")
    if not isinstance(content_blocks, list):
        raise LLMExecutionError("Anthropic returned an unexpected response.")
    texts = [
        str(block.get("text", ""))
        for block in content_blocks
        if isinstance(block, dict) and block.get("type") == "text" and block.get("text")
    ]
    raw_output = "\n".join(texts).strip()
    if not raw_output:
        raise LLMExecutionError("Anthropic returned empty content.")

    improved, feedback = _parse_improvement_payload(raw_output)
    return ImprovementResult(
        improved_text=improved,
        provider=provider_id,
        model=model,
        prompt_version=PROMPT_VERSION,
        feedback=feedback,
    )


def _improve_with_openai_compatible(
    system_prompt: str,
    user_prompt: str,
    base_url: str,
    model: str,
    api_key: str,
    provider_id: str,
    provider_label: str,
) -> ImprovementResult:
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": model,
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
    except httpx.HTTPStatusError as exc:
        _raise_llm_http_error(exc, provider_label, model)
    except httpx.HTTPError as exc:
        logger.error("%s LLM HTTP error: %s", provider_label, type(exc).__name__)
        raise LLMExecutionError(
            f"Network error reaching {provider_label}."
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error during %s LLM improvement", provider_label)
        raise LLMExecutionError("Transcript improvement generation failed.") from exc

    try:
        raw_output = str(payload["choices"][0]["message"]["content"]).strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMExecutionError(
            f"{provider_label} returned an unexpected response."
        ) from exc

    if not raw_output:
        raise LLMExecutionError(f"{provider_label} returned empty content.")

    improved, feedback = _parse_improvement_payload(raw_output)
    return ImprovementResult(
        improved_text=improved,
        provider=provider_id,
        model=model,
        prompt_version=PROMPT_VERSION,
        feedback=feedback,
    )


def _format_validation_http_error(
    exc: httpx.HTTPStatusError,
    provider_label: str,
    model: str,
) -> str:
    code = exc.response.status_code
    detail = _safe_provider_error(exc.response)
    lowered = detail.lower()
    logger.info("%s key validation failed with status %s", provider_label, code)

    if code in (401, 403):
        return f"Invalid {provider_label} API key or permission denied."
    if code == 404 or ("model" in lowered and ("not found" in lowered or "does not exist" in lowered)):
        return f"Model '{model}' is unsupported or unavailable for this {provider_label} API key."
    if code == 429:
        return f"{provider_label} quota exceeded or rate-limited. Check your provider billing or quota."
    if code == 400:
        if "api key" in lowered or "invalid key" in lowered or "authentication" in lowered:
            return f"Invalid {provider_label} API key or permission denied."
        if "model" in lowered:
            return f"Model '{model}' is unsupported by {provider_label}."
        return f"{provider_label} rejected the validation request."
    return f"Unable to verify {provider_label} API key (HTTP {code})."


def validate_provider_api_key(
    provider: str,
    capability: Capability,
    api_key: str,
    model: str | None,
    base_url: str | None,
    settings: Settings,
) -> tuple[bool, str]:
    """Validate a user-supplied API key and model against the selected provider."""
    cleaned = api_key.strip()
    provider_id = normalize_provider_id(provider)
    spec = get_provider_spec(provider_id)
    if spec is None:
        return False, f"Unsupported AI provider: {provider}."

    if capability == "stt" and not spec.supports_stt:
        return False, f"{spec.label} does not support speech-to-text transcription."
    if capability == "llm" and not spec.supports_llm:
        return False, f"{spec.label} does not support AI feedback generation."

    if not cleaned:
        return False, f"Please enter a {spec.label} API key."

    default_model = spec.default_stt_model if capability == "stt" else spec.default_llm_model
    effective_model = (model or "").strip() or (default_model or "")
    if not effective_model:
        return False, f"Please select a model for {spec.label}."

    try:
        if provider_id == "gemini":
            effective_base = _resolve_gemini_base_url(
                base_url or settings.llm_api_base_url
            )
        else:
            effective_base = resolve_base_url(provider_id, base_url)
    except ValueError as exc:
        return False, str(exc)

    try:
        with httpx.Client(timeout=15.0) as client:
            if provider_id == "gemini":
                url = f"{effective_base}/models/{effective_model}:generateContent"
                res = client.post(
                    url,
                    headers={
                        "x-goog-api-key": cleaned,
                        "Content-Type": "application/json",
                    },
                    json={
                        "contents": [{"role": "user", "parts": [{"text": "Reply with OK."}]}],
                        "generationConfig": {"maxOutputTokens": 4, "temperature": 0.0},
                    },
                )
                res.raise_for_status()
                return True, f"{spec.label} API key and model '{effective_model}' verified."

            if provider_id == "anthropic":
                url = f"{effective_base.rstrip('/')}/messages"
                res = client.post(
                    url,
                    headers={
                        "x-api-key": cleaned,
                        "anthropic-version": ANTHROPIC_VERSION,
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": effective_model,
                        "max_tokens": 4,
                        "messages": [{"role": "user", "content": "Reply with OK."}],
                    },
                )
                res.raise_for_status()
                return True, f"Anthropic API key and model '{effective_model}' verified."

            if provider_id == "deepgram":
                url = f"{effective_base.rstrip('/')}/projects"
                res = client.get(
                    url,
                    headers={"Authorization": f"Token {cleaned}"},
                )
                res.raise_for_status()
                if spec.stt_models and effective_model not in spec.stt_models:
                    return (
                        False,
                        f"Model '{effective_model}' is not in Deepgram's supported models ({', '.join(spec.stt_models)}).",
                    )
                return True, f"Deepgram API key and model '{effective_model}' verified."

            # OpenAI, Groq, or OpenAI-compatible
            if capability == "stt":
                url = f"{effective_base.rstrip('/')}/models/{effective_model}"
                res = client.get(
                    url,
                    headers={"Authorization": f"Bearer {cleaned}"},
                )
                res.raise_for_status()
                return True, f"{spec.label} API key and model '{effective_model}' verified."

            url = f"{effective_base.rstrip('/')}/chat/completions"
            res = client.post(
                url,
                headers={
                    "Authorization": f"Bearer {cleaned}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": effective_model,
                    "max_tokens": 5,
                    "temperature": 0.0,
                    "messages": [{"role": "user", "content": "Reply with OK."}],
                },
            )
            res.raise_for_status()
            return True, f"{spec.label} API key and model '{effective_model}' verified."
    except httpx.HTTPStatusError as exc:
        return False, _format_validation_http_error(exc, spec.label, effective_model)
    except httpx.HTTPError as exc:
        logger.warning("%s key validation network error: %s", spec.label, type(exc).__name__)
        return False, f"Network error reaching {spec.label}. Please try again."
    except Exception:
        logger.exception("Unexpected error during %s key validation", spec.label)
        return False, f"Unable to verify {spec.label} API key right now."


def validate_gemini_api_key(
    api_key: str,
    settings: Settings,
) -> tuple[bool, str]:
    """Validate a user-supplied Gemini API key with a minimal generateContent call."""
    return validate_provider_api_key(
        provider="gemini",
        capability="llm",
        api_key=api_key,
        model=settings.llm_model,
        base_url=settings.llm_api_base_url,
        settings=settings,
    )


def generate_transcript_improvement(
    original_text: str,
    preferences: dict[str, Any],
    settings: Settings,
    api_key_override: str | None = None,
    provider_override: str | None = None,
    model_override: str | None = None,
    base_url_override: str | None = None,
) -> ImprovementResult:
    """Generate an improved transcript using the selected LLM provider.

    Strictly preserves the speaker's original meaning and never invents facts.
    """
    raw_provider = provider_override or settings.llm_provider
    provider_id = normalize_provider_id(raw_provider)
    spec = get_provider_spec(provider_id)
    if spec is None or not spec.supports_llm:
        raise LLMConfigurationError(
            f"'{raw_provider}' does not support AI feedback generation."
        )

    model = (
        model_override.strip()
        if model_override and model_override.strip()
        else (
            settings.llm_model
            if provider_id == normalize_provider_id(settings.llm_provider)
            else (spec.default_llm_model or settings.llm_model)
        )
    )

    try:
        if provider_id == "gemini":
            base_url = _resolve_gemini_base_url(
                base_url_override or settings.llm_api_base_url
            )
        else:
            configured_url = (
                base_url_override
                or (
                    settings.llm_api_base_url
                    if provider_id == normalize_provider_id(settings.llm_provider)
                    else None
                )
            )
            base_url = resolve_base_url(provider_id, configured_url)
    except ValueError as exc:
        raise LLMConfigurationError(str(exc)) from exc

    effective_key = (
        api_key_override.strip()
        if api_key_override is not None
        else (
            settings.llm_api_key
            if provider_id == normalize_provider_id(settings.llm_provider)
            else None
        )
    )

    if not effective_key:
        raise LLMConfigurationError(
            f"{spec.label} API key is required. Please configure your API key in AI setup."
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

    if provider_id == "gemini":
        return _improve_with_gemini(
            system_prompt, user_prompt, base_url, model, effective_key, raw_provider
        )
    if provider_id == "anthropic":
        return _improve_with_anthropic(
            system_prompt, user_prompt, base_url, model, effective_key, provider_id
        )
    return _improve_with_openai_compatible(
        system_prompt,
        user_prompt,
        base_url,
        model,
        effective_key,
        provider_id,
        spec.label,
    )

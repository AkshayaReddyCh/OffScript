import logging
from typing import Any

import httpx
import pytest

from tests.test_byok import _build_byok_app
from tests.test_recordings_and_analysis import USER_A_ID


def test_list_supported_ai_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    stores: dict[str, list[dict[str, Any]]] = {
        "speaking_sessions": [],
        "recordings": [],
        "session_transcripts": [],
        "transcript_improvements": [],
        "speech_feedback": [],
    }
    bucket_store: dict[str, bytes] = {}
    _, client, _ = _build_byok_app(monkeypatch, stores, bucket_store)

    res = client.get("/api/v1/ai/providers")
    assert res.status_code == 200
    providers = {p["id"]: p for p in res.json()["providers"]}
    assert {"gemini", "openai", "groq", "anthropic", "deepgram", "openai_compatible"}.issubset(
        providers.keys()
    )
    assert providers["anthropic"]["supports_stt"] is False
    assert providers["anthropic"]["supports_llm"] is True
    assert providers["deepgram"]["supports_stt"] is True
    assert providers["deepgram"]["supports_llm"] is False


@pytest.mark.parametrize(
    ("provider", "capability", "model", "status_code", "expected_valid", "expected_substr"),
    [
        ("gemini", "llm", "gemini-2.5-flash", 200, True, "verified"),
        ("openai", "llm", "gpt-4o-mini", 200, True, "verified"),
        ("openai", "stt", "whisper-1", 200, True, "verified"),
        ("groq", "llm", "llama-3.3-70b-versatile", 200, True, "verified"),
        ("anthropic", "llm", "claude-3-5-haiku-latest", 200, True, "verified"),
        ("deepgram", "stt", "nova-3", 200, True, "verified"),
        ("openai", "llm", "gpt-4o-mini", 401, False, "Invalid OpenAI API key"),
        ("anthropic", "llm", "claude-unknown", 404, False, "unsupported or unavailable"),
        ("groq", "llm", "llama-3.3-70b-versatile", 429, False, "quota exceeded"),
        ("anthropic", "stt", "claude-3-5-haiku-latest", 200, False, "does not support speech-to-text"),
        ("deepgram", "llm", "nova-3", 200, False, "does not support AI feedback"),
    ],
)
def test_validate_ai_provider_key_outcomes(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    provider: str,
    capability: str,
    model: str,
    status_code: int,
    expected_valid: bool,
    expected_substr: str,
) -> None:
    stores: dict[str, list[dict[str, Any]]] = {
        "speaking_sessions": [],
        "recordings": [],
        "session_transcripts": [],
        "transcript_improvements": [],
        "speech_feedback": [],
    }
    bucket_store: dict[str, bytes] = {}
    _, client, _ = _build_byok_app(monkeypatch, stores, bucket_store)

    class _FakeResp:
        def __init__(self, code: int) -> None:
            self.status_code = code

        def json(self) -> dict[str, Any]:
            return {"error": {"message": "test error"}}

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                req = httpx.Request("POST", "https://api.example.com")
                resp = httpx.Response(self.status_code, request=req, json=self.json())
                raise httpx.HTTPStatusError("err", request=req, response=resp)

    class _FakeHttp:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        def __enter__(self) -> "_FakeHttp":
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def post(self, *_args: Any, **_kwargs: Any) -> _FakeResp:
            return _FakeResp(status_code)

        def get(self, *_args: Any, **_kwargs: Any) -> _FakeResp:
            return _FakeResp(status_code)

    monkeypatch.setattr("app.providers.llm.httpx.Client", _FakeHttp)
    secret_key = f"secret-{provider}-key-123"

    with caplog.at_level(logging.DEBUG):
        res = client.post(
            "/api/v1/ai/validate",
            headers={"X-AI-Api-Key": secret_key},
            json={"capability": capability, "provider": provider, "model": model},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["valid"] is expected_valid
        assert expected_substr.lower() in body["message"].lower()
        assert secret_key not in res.text

    assert secret_key not in caplog.text


def test_separate_stt_and_llm_providers_end_to_end(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify Deepgram STT + Anthropic LLM work together in one session without leaking keys."""
    stores: dict[str, list[dict[str, Any]]] = {
        "speaking_sessions": [],
        "recordings": [],
        "session_transcripts": [],
        "transcript_improvements": [],
        "speech_feedback": [],
    }
    bucket_store: dict[str, bytes] = {}
    _, client, _ = _build_byok_app(monkeypatch, stores, bucket_store)

    class _FakeResp:
        def __init__(self, payload: dict[str, Any]) -> None:
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return self._payload

    seen_calls: list[tuple[str, str]] = []

    class _FakeHttp:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        def __enter__(self) -> "_FakeHttp":
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def post(self, url: str, headers: dict[str, str], **_kwargs: Any) -> _FakeResp:
            if "deepgram.com" in url:
                seen_calls.append((url, headers.get("Authorization", "")))
                return _FakeResp(
                    {
                        "results": {
                            "channels": [
                                {"alternatives": [{"transcript": "Um, hello from Deepgram."}]}
                            ]
                        },
                        "metadata": {"duration": 2.5},
                    }
                )
            seen_calls.append((url, headers.get("x-api-key", "")))
            return _FakeResp(
                {
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                '{"improved_text": "Hello from Deepgram.", '
                                '"feedback": {"could_be_improved": ["Used um."], '
                                '"what_improved": ["Removed filler."]}}'
                            ),
                        }
                    ]
                }
            )

    monkeypatch.setattr("app.providers.stt.httpx.Client", _FakeHttp)
    monkeypatch.setattr("app.providers.llm.httpx.Client", _FakeHttp)

    with caplog.at_level(logging.DEBUG):
        sid = client.post(
            "/api/v1/speaking-sessions",
            json={"mode": "off_the_cuff", "topic": "Multi-provider", "planned_duration_minutes": 1},
        ).json()["id"]

        res = client.post(
            f"/api/v1/speaking-sessions/{sid}/transcribe-audio",
            headers={
                "X-STT-Provider": "deepgram",
                "X-STT-Model": "nova-3",
                "X-STT-Api-Key": "dg-secret-key",
                "X-LLM-Provider": "anthropic",
                "X-LLM-Model": "claude-3-5-haiku-latest",
                "X-LLM-Api-Key": "ant-secret-key",
            },
            files={"file": ("clip.webm", b"audio-bytes", "audio/webm")},
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["transcript"]["original_text"] == "Um, hello from Deepgram."
        assert data["transcript"]["transcription_provider"] == "deepgram"
        assert data["improvement"]["improved_text"] == "Hello from Deepgram."
        assert data["improvement"]["provider"] == "anthropic"
        assert data["improvement"]["model"] == "claude-3-5-haiku-latest"

    assert seen_calls == [
        ("https://api.deepgram.com/v1/listen", "Token dg-secret-key"),
        ("https://api.anthropic.com/v1/messages", "ant-secret-key"),
    ]
    assert "dg-secret-key" not in str(stores)
    assert "ant-secret-key" not in str(stores)
    assert "dg-secret-key" not in caplog.text
    assert "ant-secret-key" not in caplog.text

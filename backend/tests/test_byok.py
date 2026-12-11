import logging
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import httpx
import pytest

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.supabase import AuthenticatedUser
from app.main import create_app
from tests.test_recordings_and_analysis import (
    FakeClient,
    USER_A_ID,
    USER_B_ID,
)


def _build_byok_app(
    monkeypatch: pytest.MonkeyPatch,
    stores: dict[str, list[dict[str, Any]]],
    bucket_store: dict[str, bytes],
    *,
    server_stt_key: str | None = "server-secret-stt-key",
    server_llm_key: str | None = "server-secret-llm-key",
    celery_broker_url: str | None = "redis://localhost:6379/0",
):
    settings = Settings(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon-key",
        supabase_service_role_key="service-role-key",
        stt_provider="gemini",
        stt_api_key=server_stt_key,
        stt_model="gemini-3.5-transcribe",
        llm_provider="gemini",
        llm_api_key=server_llm_key,
        llm_model="gemini-3.5-flash-lite",
        celery_broker_url=celery_broker_url,
    )
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings

    active_user = {"id": USER_A_ID}
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=active_user["id"],
        client=FakeClient(stores, bucket_store, active_user["id"]),  # type: ignore[arg-type]
    )

    monkeypatch.setattr(
        "app.services.transcripts.create_privileged_supabase_client",
        lambda _s: FakeClient(stores, bucket_store, active_user["id"]),
    )
    monkeypatch.setattr(
        "app.services.recordings.create_privileged_supabase_client",
        lambda _s: FakeClient(stores, bucket_store, active_user["id"]),
    )
    monkeypatch.setattr(
        "app.services.speech_analysis.create_privileged_supabase_client",
        lambda _s: FakeClient(stores, bucket_store, active_user["id"]),
    )
    monkeypatch.setattr(
        "app.api.routes.analysis.transcript_service.create_privileged_supabase_client",
        lambda _s: FakeClient(stores, bucket_store, active_user["id"]),
    )
    monkeypatch.setattr(
        "app.workers.tasks.create_privileged_supabase_client",
        lambda _s: FakeClient(stores, bucket_store, active_user["id"]),
    )
    monkeypatch.setattr("app.workers.tasks.get_settings", lambda: settings)

    return app, TestClient(app), active_user


def test_validate_gemini_key_valid_invalid_and_missing(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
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
        def __init__(self, status_code: int) -> None:
            self.status_code = status_code

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                req = httpx.Request("POST", "https://generativelanguage.googleapis.com")
                resp = httpx.Response(self.status_code, request=req)
                raise httpx.HTTPStatusError("err", request=req, response=resp)

    class _FakeHttp:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        def __enter__(self) -> "_FakeHttp":
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def post(self, _url: str, headers: dict[str, str], json: dict[str, Any]):
            if headers["x-goog-api-key"] == "user-valid-key-123":
                return _FakeResp(200)
            return _FakeResp(401)

    monkeypatch.setattr("app.providers.llm.httpx.Client", _FakeHttp)

    with caplog.at_level(logging.DEBUG):
        res_missing = client.post("/api/v1/gemini/validate")
        assert res_missing.status_code == 200
        assert res_missing.json()["valid"] is False

        res_valid = client.post(
            "/api/v1/gemini/validate",
            headers={"X-Gemini-Api-Key": "user-valid-key-123"},
        )
        assert res_valid.status_code == 200
        assert res_valid.json()["valid"] is True
        assert "user-valid-key-123" not in res_valid.text

        res_invalid = client.post(
            "/api/v1/gemini/validate",
            headers={"X-Gemini-Api-Key": "user-bad-key-999"},
        )
        assert res_invalid.status_code == 200
        assert res_invalid.json()["valid"] is False
        assert "user-bad-key-999" not in res_invalid.text

    assert "user-valid-key-123" not in caplog.text
    assert "user-bad-key-999" not in caplog.text


def test_byok_missing_key_never_falls_back_to_server_key(
    monkeypatch: pytest.MonkeyPatch,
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

    created = client.post(
        "/api/v1/speaking-sessions",
        json={"mode": "off_the_cuff", "topic": "BYOK", "planned_duration_minutes": 1},
    )
    sid = created.json()["id"]

    # Must reject with 422 even though server_stt_key is configured
    res = client.post(
        f"/api/v1/speaking-sessions/{sid}/transcribe-audio",
        files={"file": ("clip.webm", b"audio-bytes", "audio/webm")},
    )
    assert res.status_code == 422
    assert "Gemini API key" in res.json()["detail"]

    res_imp = client.post(
        f"/api/v1/speaking-sessions/{sid}/transcript/improvements/generate",
        json={"improvement_preferences": {"tone": "concise"}, "is_selected": True},
    )
    assert res_imp.status_code == 422


def test_two_users_use_separate_gemini_keys_without_leakage_or_celery(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    stores: dict[str, list[dict[str, Any]]] = {
        "speaking_sessions": [],
        "recordings": [],
        "session_transcripts": [],
        "transcript_improvements": [],
        "speech_feedback": [],
    }
    bucket_store: dict[str, bytes] = {}
    _, client, active_user = _build_byok_app(monkeypatch, stores, bucket_store)

    seen_keys: list[str] = []

    class _FakeResp:
        def __init__(self, payload: dict[str, Any]) -> None:
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return self._payload

    class _FakeHttp:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        def __enter__(self) -> "_FakeHttp":
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def post(self, url: str, headers: dict[str, str], json: dict[str, Any]):
            seen_keys.append(headers["x-goog-api-key"])
            if "gemini-3.5-transcribe" in url:
                return _FakeResp(
                    {
                        "candidates": [
                            {"content": {"parts": [{"text": "Um, user speech."}]}}
                        ]
                    }
                )
            return _FakeResp(
                {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": (
                                            '{"improved_text": "User speech.", '
                                            '"feedback": {"could_be_improved": ["Used um."], '
                                            '"what_improved": ["Removed filler."]}}'
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                }
            )

    monkeypatch.setattr("app.providers.stt.httpx.Client", _FakeHttp)
    monkeypatch.setattr("app.providers.llm.httpx.Client", _FakeHttp)

    # Ensure Celery delay is NEVER called in Gemini BYOK mode
    celery_called = False

    def _fail_celery(*_args: Any, **_kwargs: Any) -> None:
        nonlocal celery_called
        celery_called = True

    monkeypatch.setattr(
        "app.api.routes.analysis.transcribe_speaking_session_task.delay",
        _fail_celery,
    )

    with caplog.at_level(logging.DEBUG):
        # User A
        active_user["id"] = USER_A_ID
        s_a = client.post(
            "/api/v1/speaking-sessions",
            json={"mode": "off_the_cuff", "topic": "User A", "planned_duration_minutes": 1},
        ).json()["id"]
        res_a = client.post(
            f"/api/v1/speaking-sessions/{s_a}/transcribe-audio",
            headers={"X-Gemini-Api-Key": "secret-key-user-a"},
            files={"file": ("clip.webm", b"audio-a", "audio/webm")},
        )
        assert res_a.status_code == 200
        assert res_a.json()["improvement"]["improved_text"] == "User speech."
        assert (
            res_a.json()["improvement"]["improvement_preferences"]["feedback"]["what_improved"]
            == ["Removed filler."]
        )

        # User B
        active_user["id"] = USER_B_ID
        s_b = client.post(
            "/api/v1/speaking-sessions",
            json={"mode": "off_the_cuff", "topic": "User B", "planned_duration_minutes": 1},
        ).json()["id"]
        bucket_store[f"{USER_B_ID}/{s_b}/tmp_b.webm"] = b"audio-b"
        res_b = client.post(
            f"/api/v1/speaking-sessions/{s_b}/transcribe",
            headers={"X-Gemini-Api-Key": "secret-key-user-b"},
            json={
                "storage_path": f"{USER_B_ID}/{s_b}/tmp_b.webm",
                "mime_type": "audio/webm",
                "retain_recording": False,
            },
        )
        assert res_b.status_code == 202
        assert res_b.json()["transcription_status"] == "completed"

    assert seen_keys == [
        "secret-key-user-a",
        "secret-key-user-a",
        "secret-key-user-b",
    ]
    assert celery_called is False
    assert "secret-key-user-a" not in str(stores)
    assert "secret-key-user-b" not in str(stores)
    assert "secret-key-user-a" not in caplog.text
    assert "secret-key-user-b" not in caplog.text

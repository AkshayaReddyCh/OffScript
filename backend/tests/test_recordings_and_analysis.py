from dataclasses import dataclass
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest
from supabase_auth.errors import AuthApiError

from app.core.config import Settings, get_settings
from app.main import create_app
from app.providers.llm import ImprovementResult
from app.providers.stt import STTExecutionError, TranscriptionResult
from app.services.speech_analysis import compute_deterministic_metrics
from app.workers.tasks import process_transcription_job


USER_A_ID = UUID("11111111-1111-1111-1111-111111111111")
USER_B_ID = UUID("22222222-2222-2222-2222-222222222222")


@dataclass
class FakeResponse:
    data: Any
    count: int | None = None


class FakeStorageBucket:
    def __init__(self, bucket_store: dict[str, bytes]) -> None:
        self._bucket = bucket_store

    def upload(
        self, path: str, file: bytes, file_options: dict[str, Any] | None = None
    ) -> dict[str, str]:
        self._bucket[path] = file
        return {"path": path}

    def download(self, path: str) -> bytes:
        return self._bucket[path]

    def remove(self, paths: list[str]) -> list[dict[str, str]]:
        for p in paths:
            self._bucket.pop(p, None)
        return [{"name": p} for p in paths]

    def create_signed_url(self, path: str, expires_in: int) -> dict[str, str]:
        return {"signedURL": f"https://example.supabase.co/signed/{path}?exp={expires_in}"}


class FakeStorage:
    def __init__(self, bucket_store: dict[str, bytes]) -> None:
        self._bucket_store = bucket_store

    def from_(self, _bucket: str) -> FakeStorageBucket:
        return FakeStorageBucket(self._bucket_store)


class FakeTable:
    def __init__(
        self,
        table_name: str,
        stores: dict[str, list[dict[str, Any]]],
        caller_user_id: UUID | None,
    ) -> None:
        self._table_name = table_name
        self._stores = stores
        self._store = stores[table_name]
        self._caller_user_id = str(caller_user_id) if caller_user_id else None
        self._op = "select"
        self._filters: list[tuple[str, Any]] = []
        self._order_col: str | None = None
        self._order_desc = False
        self._limit: int | None = None
        self._payload: dict[str, Any] | None = None

    def select(self, _cols: str = "*") -> "FakeTable":
        self._op = "select"
        return self

    def insert(self, payload: dict[str, Any]) -> "FakeTable":
        self._op = "insert"
        self._payload = payload
        return self

    def eq(self, col: str, val: Any) -> "FakeTable":
        self._filters.append((col, val))
        return self

    def order(self, col: str, desc: bool = False) -> "FakeTable":
        self._order_col = col
        self._order_desc = desc
        return self

    def limit(self, n: int) -> "FakeTable":
        self._limit = n
        return self

    def execute(self) -> FakeResponse:
        now = datetime.now(timezone.utc).isoformat()
        if self._op == "insert":
            assert self._payload is not None
            if self._table_name == "speaking_sessions":
                row = {
                    "id": str(uuid4()),
                    "user_id": self._payload["user_id"],
                    "research_session_id": self._payload.get("research_session_id"),
                    "mode": self._payload["mode"],
                    "topic": self._payload["topic"],
                    "planned_duration_minutes": self._payload["planned_duration_minutes"],
                    "actual_duration_seconds": 120,
                    "status": "completed",
                    "started_at": now,
                    "ended_at": now,
                    "created_at": now,
                    "updated_at": now,
                }
                self._store.append(row)
                return FakeResponse(data=[dict(row)])

        visible = [
            r for r in self._store if r["user_id"] == self._caller_user_id
        ]
        for col, val in self._filters:
            visible = [r for r in visible if str(r.get(col)) == str(val)]
        if self._order_col:
            visible.sort(
                key=lambda r: str(r.get(self._order_col, "")),
                reverse=self._order_desc,
            )
        if self._limit is not None:
            visible = visible[: self._limit]
        return FakeResponse(data=[dict(r) for r in visible])


class FakeRpc:
    def __init__(
        self,
        fn_name: str,
        params: dict[str, Any],
        stores: dict[str, list[dict[str, Any]]],
    ) -> None:
        self._fn_name = fn_name
        self._params = params
        self._stores = stores

    def execute(self) -> FakeResponse:
        now = datetime.now(timezone.utc).isoformat()
        p = self._params

        if self._fn_name == "rpc_upsert_recording":
            existing = next(
                (
                    r
                    for r in self._stores["recordings"]
                    if r["speaking_session_id"] == p["p_speaking_session_id"]
                ),
                None,
            )
            row = {
                "id": existing["id"] if existing else str(uuid4()),
                "speaking_session_id": p["p_speaking_session_id"],
                "user_id": p["p_user_id"],
                "storage_path": p["p_storage_path"],
                "mime_type": p["p_mime_type"],
                "file_size_bytes": p["p_file_size_bytes"],
                "duration_seconds": p["p_duration_seconds"],
                "consented_at": p["p_consented_at"],
                "created_at": existing["created_at"] if existing else now,
            }
            if existing:
                existing.update(row)
            else:
                self._stores["recordings"].append(row)
            return FakeResponse(data=dict(row))

        if self._fn_name == "rpc_delete_recording":
            rec = next(
                (
                    r
                    for r in self._stores["recordings"]
                    if r["speaking_session_id"] == p["p_speaking_session_id"]
                    and r["user_id"] == p["p_user_id"]
                ),
                None,
            )
            self._stores["recordings"].remove(rec)
            return FakeResponse(data=dict(rec))

        if self._fn_name == "rpc_create_session_transcript":
            row = {
                "id": str(uuid4()),
                "speaking_session_id": p["p_speaking_session_id"],
                "user_id": p["p_user_id"],
                "original_text": p.get("p_original_text"),
                "transcription_status": p.get("p_transcription_status", "pending"),
                "transcription_provider": p.get("p_transcription_provider"),
                "error_message": p.get("p_error_message"),
                "attempt_count": p.get("p_attempt_count", 0),
                "processed_at": p.get("p_processed_at"),
                "created_at": now,
                "updated_at": now,
            }
            self._stores["session_transcripts"].append(row)
            return FakeResponse(data=dict(row))

        if self._fn_name == "rpc_update_session_transcript":
            existing = next(
                r
                for r in self._stores["session_transcripts"]
                if r["speaking_session_id"] == p["p_speaking_session_id"]
                and r["user_id"] == p["p_user_id"]
            )
            for field, param in [
                ("original_text", "p_original_text"),
                ("transcription_status", "p_transcription_status"),
                ("transcription_provider", "p_transcription_provider"),
                ("error_message", "p_error_message"),
                ("attempt_count", "p_attempt_count"),
                ("processed_at", "p_processed_at"),
            ]:
                if p.get(param) is not None:
                    existing[field] = p[param]
            existing["updated_at"] = now
            return FakeResponse(data=dict(existing))

        if self._fn_name == "rpc_create_transcript_improvement":
            transcript = next(
                r
                for r in self._stores["session_transcripts"]
                if r["speaking_session_id"] == p["p_speaking_session_id"]
                and r["user_id"] == p["p_user_id"]
            )
            row = {
                "id": str(uuid4()),
                "transcript_id": transcript["id"],
                "user_id": p["p_user_id"],
                "improved_text": p.get("p_improved_text"),
                "improvement_preferences": p.get("p_improvement_preferences", {}),
                "status": p.get("p_status", "completed"),
                "provider": p.get("p_provider"),
                "model": p.get("p_model"),
                "prompt_version": p.get("p_prompt_version"),
                "error_message": p.get("p_error_message"),
                "is_selected": p.get("p_is_selected", False),
                "created_at": now,
                "updated_at": now,
            }
            self._stores["transcript_improvements"].append(row)
            return FakeResponse(data=dict(row))

        if self._fn_name == "rpc_upsert_speech_feedback":
            existing = next(
                (
                    r
                    for r in self._stores["speech_feedback"]
                    if r["speaking_session_id"] == p["p_speaking_session_id"]
                    and r["transcript_hash"] == p["p_transcript_hash"]
                    and r["analysis_version"] == p["p_analysis_version"]
                ),
                None,
            )
            row = {
                "id": existing["id"] if existing else str(uuid4()),
                "speaking_session_id": p["p_speaking_session_id"],
                "user_id": p["p_user_id"],
                "transcript_hash": p["p_transcript_hash"],
                "total_words": p["p_total_words"],
                "unique_words": p["p_unique_words"],
                "filler_word_count": p["p_filler_word_count"],
                "filler_frequency": p["p_filler_frequency"],
                "speaking_rate_wpm": p["p_speaking_rate_wpm"],
                "active_speaking_rate_wpm": p["p_active_speaking_rate_wpm"],
                "average_sentence_length": p["p_average_sentence_length"],
                "pause_count": p["p_pause_count"],
                "total_pause_duration_seconds": p["p_total_pause_duration_seconds"],
                "detailed_metrics": p["p_detailed_metrics"],
                "analysis_version": p["p_analysis_version"],
                "analyzed_at": now,
            }
            if existing:
                existing.update(row)
            else:
                self._stores["speech_feedback"].append(row)
            return FakeResponse(data=dict(row))

        raise AssertionError(f"Unexpected RPC {self._fn_name}")


class FakeClient:
    def __init__(
        self,
        stores: dict[str, list[dict[str, Any]]],
        bucket_store: dict[str, bytes],
        caller_user_id: UUID | None,
    ) -> None:
        self._stores = stores
        self.storage = FakeStorage(bucket_store)
        self._caller_user_id = caller_user_id

    def table(self, name: str) -> FakeTable:
        return FakeTable(name, self._stores, self._caller_user_id)

    def rpc(self, fn_name: str, params: dict[str, Any]) -> FakeRpc:
        return FakeRpc(fn_name, params, self._stores)


@pytest.fixture
def pipeline_ctx(monkeypatch: pytest.MonkeyPatch):
    stores: dict[str, list[dict[str, Any]]] = {
        "speaking_sessions": [],
        "recordings": [],
        "session_transcripts": [],
        "transcript_improvements": [],
        "speech_feedback": [],
    }
    bucket_store: dict[str, bytes] = {}
    token_map = {"token-user-a": USER_A_ID, "token-user-b": USER_B_ID}
    settings = Settings(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="anon",
        supabase_service_role_key="service-role",
        stt_provider="whisper_compatible",
        stt_api_key="stt-key",
        llm_provider="openai_compatible",
        llm_api_key="llm-key",
    )

    def fake_user_client(_settings: Settings, access_token: str | None = None):
        class FakeAuth:
            def get_user(self, jwt: str | None = None):
                if jwt not in token_map:
                    raise AuthApiError("Invalid JWT", 401, None)
                return SimpleNamespace(user=SimpleNamespace(id=str(token_map[jwt])))

        if access_token is not None:
            return FakeClient(stores, bucket_store, token_map[access_token])
        return SimpleNamespace(auth=FakeAuth())

    privileged = FakeClient(stores, bucket_store, None)

    monkeypatch.setattr("app.core.supabase.create_supabase_client", fake_user_client)
    monkeypatch.setattr("app.services.recordings.create_privileged_supabase_client", lambda _s: privileged)
    monkeypatch.setattr("app.services.transcripts.create_privileged_supabase_client", lambda _s: privileged)
    monkeypatch.setattr("app.services.speech_analysis.create_privileged_supabase_client", lambda _s: privileged)
    monkeypatch.setattr("app.workers.tasks.create_privileged_supabase_client", lambda _s: privileged)
    monkeypatch.setattr("app.workers.tasks.get_settings", lambda: settings)

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app), stores, bucket_store


def _create_session(client: TestClient, token: str = "token-user-a") -> str:
    res = client.post(
        "/api/v1/speaking-sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "mode": "off_the_cuff",
            "topic": "Speak about systems thinking.",
            "planned_duration_minutes": 3,
        },
    )
    assert res.status_code == 201
    return res.json()["id"]


def test_audio_upload_consent_retention_and_delete(pipeline_ctx) -> None:
    client, stores, bucket_store = pipeline_ctx
    sid = _create_session(client)
    headers_a = {"Authorization": "Bearer token-user-a"}
    headers_b = {"Authorization": "Bearer token-user-b"}

    # Retain=True without explicit consent rejected
    no_consent = client.post(
        f"/api/v1/speaking-sessions/{sid}/recording",
        headers=headers_a,
        files={"file": ("clip.webm", b"audio-bytes", "audio/webm")},
        data={"duration_seconds": "60", "retain_recording": "true", "consented": "false"},
    )
    assert no_consent.status_code == 422

    # Ephemeral upload (retain=False) stores temp object, no DB recordings row
    ephemeral = client.post(
        f"/api/v1/speaking-sessions/{sid}/recording",
        headers=headers_a,
        files={"file": ("clip.webm", b"ephemeral-bytes", "audio/webm")},
        data={"duration_seconds": "45", "retain_recording": "false", "consented": "false"},
    )
    assert ephemeral.status_code == 201
    assert ephemeral.json()["retained"] is False
    assert ephemeral.json()["temp_storage_path"].startswith(f"{USER_A_ID}/{sid}/tmp_")
    assert len(stores["recordings"]) == 0

    # Opted-in upload (retain=True, consented=True) persists metadata & Storage object
    retained = client.post(
        f"/api/v1/speaking-sessions/{sid}/recording",
        headers=headers_a,
        files={"file": ("clip.webm", b"retained-bytes", "audio/webm")},
        data={"duration_seconds": "90", "retain_recording": "true", "consented": "true"},
    )
    assert retained.status_code == 201
    assert retained.json()["retained"] is True
    storage_path = retained.json()["recording"]["storage_path"]
    assert storage_path in bucket_store
    assert len(stores["recordings"]) == 1

    # Retry upload is idempotent (no duplicate Storage object)
    retried = client.post(
        f"/api/v1/speaking-sessions/{sid}/recording",
        headers=headers_a,
        files={"file": ("clip.webm", b"retained-bytes-retry", "audio/webm")},
        data={"duration_seconds": "90", "retain_recording": "true", "consented": "true"},
    )
    assert retried.status_code == 201
    assert retried.json()["recording"]["storage_path"] == storage_path
    assert len(stores["recordings"]) == 1

    # Cross-user access, stream & delete blocked
    assert client.get(f"/api/v1/speaking-sessions/{sid}/recording", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/speaking-sessions/{sid}/recording/stream", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/speaking-sessions/{sid}/recording", headers=headers_b).status_code == 404

    # Owner authenticated streaming & signed URL and coordinated delete
    streamed = client.get(f"/api/v1/speaking-sessions/{sid}/recording/stream", headers=headers_a)
    assert streamed.status_code == 200
    assert streamed.content == b"retained-bytes"
    assert streamed.headers.get("content-disposition") == "inline"
    assert streamed.headers.get("cache-control") == "private, no-store"

    signed = client.get(f"/api/v1/speaking-sessions/{sid}/recording/url", headers=headers_a)
    assert signed.status_code == 200
    assert storage_path in signed.json()["signed_url"]

    deleted = client.delete(f"/api/v1/speaking-sessions/{sid}/recording", headers=headers_a)
    assert deleted.status_code == 204
    assert storage_path not in bucket_store
    assert len(stores["recordings"]) == 0


def test_transcription_preserves_temp_audio_on_failure_and_cleans_on_success(
    pipeline_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, stores, bucket_store = pipeline_ctx
    sid = _create_session(client)
    headers_a = {"Authorization": "Bearer token-user-a"}

    up = client.post(
        f"/api/v1/speaking-sessions/{sid}/recording",
        headers=headers_a,
        files={"file": ("clip.webm", b"raw-audio", "audio/webm")},
        data={"duration_seconds": "60", "retain_recording": "false", "consented": "false"},
    )
    temp_path = up.json()["temp_storage_path"]
    assert temp_path in bucket_store

    # Cross-user path rejected
    assert (
        client.post(
            f"/api/v1/speaking-sessions/{sid}/transcribe",
            headers=headers_a,
            json={"storage_path": f"{USER_B_ID}/{sid}/tmp_x.webm", "retain_recording": False},
        ).status_code
        == 403
    )

    # 1. STT failure preserves temp audio and marks status='failed'
    monkeypatch.setattr(
        "app.workers.tasks.transcribe_audio",
        lambda *_args: (_ for _ in ()).throw(STTExecutionError("Provider timeout")),
    )
    fail_res = client.post(
        f"/api/v1/speaking-sessions/{sid}/transcribe",
        headers=headers_a,
        json={"storage_path": temp_path, "retain_recording": False},
    )
    assert fail_res.status_code == 202
    assert fail_res.json()["transcription_status"] == "failed"
    assert temp_path in bucket_store

    # 2. Retry succeeds, saves original_text, and cleans up temp audio
    monkeypatch.setattr(
        "app.workers.tasks.transcribe_audio",
        lambda *_args: TranscriptionResult(
            text="Um, I think the the system works well. It scales cleanly.",
            provider="whisper_compatible",
        ),
    )
    ok_res = client.post(
        f"/api/v1/speaking-sessions/{sid}/transcribe",
        headers=headers_a,
        json={"storage_path": temp_path, "retain_recording": False},
    )
    assert ok_res.status_code == 202
    assert ok_res.json()["transcription_status"] == "completed"
    assert "Um, I think the the" in ok_res.json()["original_text"]
    assert temp_path not in bucket_store


def test_llm_improvement_and_deterministic_speech_analysis(
    pipeline_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, stores, _ = pipeline_ctx
    sid = _create_session(client)
    headers_a = {"Authorization": "Bearer token-user-a"}

    # Seed completed original transcript
    client.post(
        f"/api/v1/speaking-sessions/{sid}/transcript",
        headers=headers_a,
        json={
            "transcription_status": "completed",
            "original_text": "Um, I think the the system works well. Like, it scales cleanly.",
        },
    )

    # LLM improvement preserves original_text
    monkeypatch.setattr(
        "app.api.routes.analysis.generate_transcript_improvement",
        lambda **_kwargs: ImprovementResult(
            improved_text="I think the system works well and scales cleanly.",
            provider="openai_compatible",
            model="gpt-4o-mini",
            prompt_version="v1.0",
        ),
    )
    imp = client.post(
        f"/api/v1/speaking-sessions/{sid}/transcript/improvements/generate",
        headers=headers_a,
        json={"improvement_preferences": {"tone": "concise"}, "is_selected": True},
    )
    assert imp.status_code == 201
    assert imp.json()["improved_text"] == "I think the system works well and scales cleanly."
    assert (
        stores["session_transcripts"][0]["original_text"]
        == "Um, I think the the system works well. Like, it scales cleanly."
    )

    # Deterministic analysis runs on original_text (sees "um", "like", "the the")
    a1 = client.post(
        f"/api/v1/speaking-sessions/{sid}/analysis",
        headers=headers_a,
        json={"pause_count": 2, "total_pause_duration_seconds": 6.0},
    )
    assert a1.status_code == 200
    body1 = a1.json()
    assert body1["total_words"] == 12
    assert body1["filler_word_count"] == 2
    assert body1["pause_count"] == 2
    assert "repeated_word_count" not in body1["detailed_metrics"]

    # Idempotent re-analysis updates existing row without duplicating
    a2 = client.post(
        f"/api/v1/speaking-sessions/{sid}/analysis",
        headers=headers_a,
        json={"pause_count": 2, "total_pause_duration_seconds": 6.0},
    )
    assert a2.status_code == 200
    assert a2.json()["id"] == body1["id"]
    assert len(stores["speech_feedback"]) == 1

    fetched = client.get(f"/api/v1/speaking-sessions/{sid}/analysis", headers=headers_a)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == body1["id"]


def test_zero_retention_direct_transcribe_and_auto_improve(
    pipeline_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, stores, bucket_store = pipeline_ctx
    sid = _create_session(client)
    headers_a = {"Authorization": "Bearer token-user-a"}

    monkeypatch.setattr(
        "app.api.routes.analysis.transcribe_audio",
        lambda *_args: TranscriptionResult(
            text="Um, direct memory transcription works well.",
            provider="whisper_compatible",
        ),
    )
    monkeypatch.setattr(
        "app.api.routes.analysis.generate_transcript_improvement",
        lambda **_kwargs: ImprovementResult(
            improved_text="Direct memory transcription works well.",
            provider="openai_compatible",
            model="gpt-4o-mini",
            prompt_version="v1.0",
        ),
    )

    res = client.post(
        f"/api/v1/speaking-sessions/{sid}/transcribe-audio",
        headers=headers_a,
        files={"file": ("clip.webm", b"in-memory-audio", "audio/webm")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["transcript"]["original_text"] == "Um, direct memory transcription works well."
    assert body["improvement"]["improved_text"] == "Direct memory transcription works well."
    assert body["improvement"]["is_selected"] is True
    assert body["improvement_error"] is None

    # Strict zero-retention: nothing stored in Storage or recordings table
    assert len(bucket_store) == 0
    assert len(stores["recordings"]) == 0


def test_deterministic_metrics_pure_unit() -> None:
    m = compute_deterministic_metrics(
        "Uh, you know, we we need clarity. Clarity matters.",
        duration_seconds=30,
        pause_count=1,
        total_pause_duration_seconds=5.0,
    )
    assert m.total_words == 9
    assert m.unique_words == 7
    assert m.filler_word_count == 2
    assert m.speaking_rate_wpm == 18.0
    assert m.active_speaking_rate_wpm == 21.6
    assert "repeated_words" not in m.detailed_metrics
    assert "repeated_word_count" not in m.detailed_metrics


def test_gemini_stt_and_llm_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import Settings
    from app.providers.llm import generate_transcript_improvement
    from app.providers.stt import transcribe_audio

    captured_calls: list[dict[str, Any]] = []

    class _FakeHttpResp:
        def __init__(self, payload: dict[str, Any]) -> None:
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return self._payload

    class _FakeHttpxClient:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        def __enter__(self) -> "_FakeHttpxClient":
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def post(self, url: str, headers: dict[str, str], json: dict[str, Any]) -> _FakeHttpResp:
            captured_calls.append({"url": url, "headers": headers, "json": json})
            if "gemini-3.5-transcribe" in url:
                return _FakeHttpResp(
                    {
                        "candidates": [
                            {
                                "content": {
                                    "parts": [
                                        {"text": "Um, Gemini verbatim transcript."}
                                    ]
                                }
                            }
                        ]
                    }
                )
            return _FakeHttpResp(
                {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": (
                                            '{"improved_text": "Gemini improved transcript.", '
                                            '"feedback": {"could_be_improved": ["Used filler word um."], '
                                            '"what_improved": ["Removed filler and tightened phrasing."]}}'
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                }
            )

    monkeypatch.setattr("app.providers.stt.httpx.Client", _FakeHttpxClient)
    monkeypatch.setattr("app.providers.llm.httpx.Client", _FakeHttpxClient)

    settings = Settings(
        stt_provider="gemini",
        stt_api_key="test-stt-key",
        stt_model="gemini-3.5-transcribe",
        llm_provider="gemini",
        llm_api_key="test-llm-key",
        llm_model="gemini-3.5-flash-lite",
    )

    stt_res = transcribe_audio(b"audio-bytes", "audio/webm;codecs=opus", settings)
    assert stt_res.text == "Um, Gemini verbatim transcript."
    assert stt_res.provider == "gemini"
    assert (
        captured_calls[0]["url"]
        == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-transcribe:generateContent"
    )
    assert captured_calls[0]["headers"]["x-goog-api-key"] == "test-stt-key"
    assert (
        captured_calls[0]["json"]["contents"][0]["parts"][1]["inlineData"]["mimeType"]
        == "audio/webm"
    )

    llm_res = generate_transcript_improvement(
        stt_res.text, {"tone": "concise"}, settings
    )
    assert llm_res.improved_text == "Gemini improved transcript."
    assert llm_res.provider == "gemini"
    assert llm_res.model == "gemini-3.5-flash-lite"
    assert llm_res.feedback is not None
    assert llm_res.feedback.could_be_improved == ["Used filler word um."]
    assert llm_res.feedback.what_improved == ["Removed filler and tightened phrasing."]
    assert (
        captured_calls[1]["url"]
        == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
    )
    assert captured_calls[1]["headers"]["x-goog-api-key"] == "test-llm-key"

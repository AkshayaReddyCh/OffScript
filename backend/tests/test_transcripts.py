from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from postgrest.exceptions import APIError
import pytest
from supabase_auth.errors import AuthApiError

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.supabase import (
    AuthenticatedUser,
    create_privileged_supabase_client,
)
from app.main import create_app


USER_A_ID = UUID("11111111-1111-1111-1111-111111111111")
USER_B_ID = UUID("22222222-2222-2222-2222-222222222222")


@dataclass
class FakeResponse:
    data: Any
    count: int | None = None


class FakeTable:
    """In-memory PostgREST-like table enforcing RLS user_id isolation."""

    def __init__(
        self,
        table_name: str,
        stores: dict[str, list[dict[str, Any]]],
        caller_user_id: UUID | None,
        clock_seq: list[int],
    ) -> None:
        self._table_name = table_name
        self._stores = stores
        self._store = stores[table_name]
        self._caller_user_id = str(caller_user_id) if caller_user_id else None
        self._clock_seq = clock_seq
        self._op: str = "select"
        self._filters: list[tuple[str, Any]] = []
        self._order_col: str | None = None
        self._order_desc: bool = False
        self._limit: int | None = None
        self._payload: dict[str, Any] | None = None

    def select(self, _columns: str = "*") -> "FakeTable":
        self._op = "select"
        return self

    def insert(self, payload: dict[str, Any]) -> "FakeTable":
        self._op = "insert"
        self._payload = payload
        return self

    def eq(self, column: str, value: Any) -> "FakeTable":
        self._filters.append((column, value))
        return self

    def order(self, column: str, desc: bool = False) -> "FakeTable":
        self._order_col = column
        self._order_desc = desc
        return self

    def limit(self, count: int) -> "FakeTable":
        self._limit = count
        return self

    def _next_now(self) -> str:
        self._clock_seq[0] += 1
        ts = datetime(2026, 12, 9, 14, 0, tzinfo=timezone.utc) + timedelta(
            seconds=self._clock_seq[0]
        )
        return ts.isoformat()

    def execute(self) -> FakeResponse:
        now = self._next_now()

        if self._op == "insert":
            assert self._payload is not None
            if self._table_name in {
                "session_transcripts",
                "transcript_improvements",
            }:
                raise APIError(
                    {"message": "permission denied for table", "code": "42501"}
                )
            if self._payload.get("user_id") != self._caller_user_id:
                raise APIError({"message": "RLS violation", "code": "42501"})

            if self._table_name == "speaking_sessions":
                row = {
                    "id": str(uuid4()),
                    "user_id": self._payload["user_id"],
                    "research_session_id": self._payload.get(
                        "research_session_id"
                    ),
                    "mode": self._payload["mode"],
                    "topic": self._payload["topic"],
                    "planned_duration_minutes": self._payload[
                        "planned_duration_minutes"
                    ],
                    "actual_duration_seconds": 0,
                    "status": "in_progress",
                    "started_at": self._payload.get("started_at") or now,
                    "ended_at": None,
                    "created_at": now,
                    "updated_at": now,
                }
                self._store.append(row)
                return FakeResponse(data=[dict(row)])

        visible = [
            row for row in self._store if row["user_id"] == self._caller_user_id
        ]
        for col, val in self._filters:
            visible = [
                row
                for row in visible
                if (
                    row.get(col) == val
                    if isinstance(val, bool)
                    else str(row.get(col)) == str(val)
                )
            ]

        if self._order_col:
            visible.sort(
                key=lambda r: str(r.get(self._order_col, "")),
                reverse=self._order_desc,
            )

        if self._limit is not None:
            visible = visible[: self._limit]

        return FakeResponse(data=[dict(r) for r in visible])


class FakeRpcCall:
    """Simulates PostgreSQL RPC execution for service_role vs authenticated."""

    def __init__(
        self,
        fn_name: str,
        params: dict[str, Any],
        stores: dict[str, list[dict[str, Any]]],
        is_privileged: bool,
        clock_seq: list[int],
    ) -> None:
        self._fn_name = fn_name
        self._params = params
        self._stores = stores
        self._is_privileged = is_privileged
        self._clock_seq = clock_seq

    def _next_now(self) -> str:
        self._clock_seq[0] += 1
        ts = datetime(2026, 12, 9, 14, 0, tzinfo=timezone.utc) + timedelta(
            seconds=self._clock_seq[0]
        )
        return ts.isoformat()

    def execute(self) -> FakeResponse:
        if not self._is_privileged:
            raise APIError(
                {"message": "permission denied for function", "code": "42501"}
            )

        now = self._next_now()
        p = self._params

        if self._fn_name == "rpc_create_session_transcript":
            owns_session = any(
                s["id"] == p["p_speaking_session_id"]
                and s["user_id"] == p["p_user_id"]
                for s in self._stores["speaking_sessions"]
            )
            if not owns_session:
                raise APIError(
                    {"message": "Speaking session not found", "code": "P0002"}
                )
            if any(
                r["speaking_session_id"] == p["p_speaking_session_id"]
                for r in self._stores["session_transcripts"]
            ):
                raise APIError({"message": "duplicate key", "code": "23505"})
            row = {
                "id": str(uuid4()),
                "speaking_session_id": p["p_speaking_session_id"],
                "user_id": p["p_user_id"],
                "original_text": p.get("p_original_text"),
                "transcription_status": p.get(
                    "p_transcription_status", "pending"
                ),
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
                (
                    r
                    for r in self._stores["session_transcripts"]
                    if r["speaking_session_id"] == p["p_speaking_session_id"]
                    and r["user_id"] == p["p_user_id"]
                ),
                None,
            )
            if existing is None:
                raise APIError({"message": "Transcript not found", "code": "P0002"})
            if (
                p.get("p_original_text") is not None
                and existing["original_text"] is not None
            ):
                raise APIError(
                    {"message": "Existing original_text is immutable", "code": "23505"}
                )
            if p.get("p_transcription_status") is not None:
                if (
                    existing["transcription_status"] == "completed"
                    and p["p_transcription_status"] != "completed"
                ):
                    raise APIError(
                        {"message": "Completed transcript immutable", "code": "23505"}
                    )
                if (
                    existing["transcription_status"] == "processing"
                    and p["p_transcription_status"] == "pending"
                ):
                    raise APIError(
                        {"message": "Invalid transition", "code": "22023"}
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
                (
                    r
                    for r in self._stores["session_transcripts"]
                    if r["speaking_session_id"] == p["p_speaking_session_id"]
                    and r["user_id"] == p["p_user_id"]
                ),
                None,
            )
            if transcript is None:
                raise APIError({"message": "Transcript not found", "code": "P0002"})
            if p.get("p_is_selected"):
                if p.get("p_status") != "completed":
                    raise APIError(
                        {"message": "Only completed selectable", "code": "22023"}
                    )
                for r in self._stores["transcript_improvements"]:
                    if (
                        r["transcript_id"] == transcript["id"]
                        and r["user_id"] == p["p_user_id"]
                        and r["is_selected"]
                    ):
                        r["is_selected"] = False
            row = {
                "id": str(uuid4()),
                "transcript_id": transcript["id"],
                "user_id": p["p_user_id"],
                "improved_text": p.get("p_improved_text"),
                "improvement_preferences": p.get(
                    "p_improvement_preferences", {}
                ),
                "status": p.get("p_status", "pending"),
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

        if self._fn_name == "rpc_select_transcript_improvement":
            target = next(
                (
                    r
                    for r in self._stores["transcript_improvements"]
                    if r["id"] == p["p_improvement_id"]
                    and r["user_id"] == p["p_user_id"]
                ),
                None,
            )
            if target is None:
                raise APIError(
                    {"message": "Transcript improvement not found", "code": "P0002"}
                )
            if target["status"] != "completed":
                raise APIError(
                    {"message": "Only completed selectable", "code": "22023"}
                )
            for r in self._stores["transcript_improvements"]:
                if (
                    r["transcript_id"] == target["transcript_id"]
                    and r["user_id"] == p["p_user_id"]
                    and r["is_selected"]
                ):
                    r["is_selected"] = False
            target["is_selected"] = True
            target["updated_at"] = now
            return FakeResponse(data=dict(target))

        raise AssertionError(f"Unexpected RPC {self._fn_name}")


class FakeSupabaseClient:
    def __init__(
        self,
        stores: dict[str, list[dict[str, Any]]],
        caller_user_id: UUID | None,
        is_privileged: bool,
        clock_seq: list[int],
    ) -> None:
        self._stores = stores
        self._caller_user_id = caller_user_id
        self._is_privileged = is_privileged
        self._clock_seq = clock_seq

    def table(self, name: str) -> FakeTable:
        assert name in self._stores
        return FakeTable(
            name, self._stores, self._caller_user_id, self._clock_seq
        )

    def rpc(self, fn_name: str, params: dict[str, Any]) -> FakeRpcCall:
        return FakeRpcCall(
            fn_name, params, self._stores, self._is_privileged, self._clock_seq
        )


@pytest.fixture
def transcript_ctx():
    stores: dict[str, list[dict[str, Any]]] = {
        "speaking_sessions": [],
        "session_transcripts": [],
        "transcript_improvements": [],
    }
    clock_seq = [0]
    app = create_app()
    token_map = {
        "token-user-a": USER_A_ID,
        "token-user-b": USER_B_ID,
    }
    app.dependency_overrides[get_settings] = lambda: Settings(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="test-anon-key",
        supabase_service_role_key="test-service-role-key",
    )
    return TestClient(app), app, stores, token_map, clock_seq


def _mock_clients(
    monkeypatch: pytest.MonkeyPatch,
    stores: dict[str, list[dict[str, Any]]],
    token_map: dict[str, UUID],
    clock_seq: list[int],
) -> None:
    def fake_user_client(_settings: Settings, access_token: str | None = None):
        class FakeAuth:
            def get_user(self, jwt: str | None = None):
                if jwt not in token_map:
                    raise AuthApiError("Invalid JWT", 401, None)
                return SimpleNamespace(
                    user=SimpleNamespace(id=str(token_map[jwt]))
                )

        if access_token is not None:
            return FakeSupabaseClient(
                stores, token_map[access_token], False, clock_seq
            )
        return SimpleNamespace(auth=FakeAuth())

    def fake_privileged_client(_settings: Settings):
        return FakeSupabaseClient(stores, None, True, clock_seq)

    monkeypatch.setattr(
        "app.core.supabase.create_supabase_client", fake_user_client
    )
    monkeypatch.setattr(
        "app.services.transcripts.create_privileged_supabase_client",
        fake_privileged_client,
    )


def _create_speaking_session(client: TestClient, token: str) -> str:
    res = client.post(
        "/api/v1/speaking-sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "mode": "off_the_cuff",
            "topic": "Explain spaced repetition.",
            "planned_duration_minutes": 3,
        },
    )
    assert res.status_code == 201
    return res.json()["id"]


def test_missing_service_role_configuration_returns_503() -> None:
    settings = Settings(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="test-anon-key",
        supabase_service_role_key=None,
    )
    with pytest.raises(Exception) as exc_info:
        create_privileged_supabase_client(settings)
    assert exc_info.value.status_code == 503
    assert "SUPABASE_SERVICE_ROLE_KEY" not in exc_info.value.detail


def test_privileged_key_not_present_in_frontend() -> None:
    frontend_src = Path(__file__).resolve().parents[2] / "frontend" / "src"
    for path in frontend_src.rglob("*"):
        if path.is_file():
            content = path.read_text(encoding="utf-8", errors="ignore")
            assert "SUPABASE_SERVICE_ROLE_KEY" not in content
            assert "service_role" not in content


def test_unauthorized_rpc_execution_rejected(
    transcript_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, stores, token_map, clock_seq = transcript_ctx
    _mock_clients(monkeypatch, stores, token_map, clock_seq)
    sid = _create_speaking_session(client, "token-user-a")

    # Simulate an unprivileged/authenticated client attempting to execute RPC
    monkeypatch.setattr(
        "app.services.transcripts.create_privileged_supabase_client",
        lambda _settings: FakeSupabaseClient(stores, USER_A_ID, False, clock_seq),
    )

    res = client.post(
        f"/api/v1/speaking-sessions/{sid}/transcript",
        headers={"Authorization": "Bearer token-user-a"},
        json={"transcription_status": "pending"},
    )
    assert res.status_code == 403


def test_transcript_create_duplicate_get_and_ownership(
    transcript_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, stores, token_map, clock_seq = transcript_ctx
    _mock_clients(monkeypatch, stores, token_map, clock_seq)
    headers_a = {"Authorization": "Bearer token-user-a"}
    headers_b = {"Authorization": "Bearer token-user-b"}

    sid = _create_speaking_session(client, "token-user-a")

    assert (
        client.get(
            f"/api/v1/speaking-sessions/{sid}/transcript", headers=headers_a
        ).status_code
        == 404
    )

    assert (
        client.post(
            f"/api/v1/speaking-sessions/{sid}/transcript",
            headers=headers_a,
            json={"transcription_status": "completed"},
        ).status_code
        == 422
    )

    created = client.post(
        f"/api/v1/speaking-sessions/{sid}/transcript",
        headers=headers_a,
        json={
            "transcription_status": "pending",
            "transcription_provider": "whisper",
        },
    )
    assert created.status_code == 201
    assert created.json()["user_id"] == str(USER_A_ID)

    # Duplicate creation returns 409 without overwriting
    dup = client.post(
        f"/api/v1/speaking-sessions/{sid}/transcript",
        headers=headers_a,
        json={
            "transcription_status": "completed",
            "original_text": "Overwrite attempt",
        },
    )
    assert dup.status_code == 409
    assert stores["session_transcripts"][0]["original_text"] is None

    # Retrieval works for owner, blocked for cross-user
    assert (
        client.get(
            f"/api/v1/speaking-sessions/{sid}/transcript", headers=headers_a
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/speaking-sessions/{sid}/transcript", headers=headers_b
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/speaking-sessions/{sid}/transcript",
            headers=headers_b,
            json={"transcription_status": "pending"},
        ).status_code
        == 404
    )


def test_transcript_updates_transitions_and_original_preservation(
    transcript_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, stores, token_map, clock_seq = transcript_ctx
    _mock_clients(monkeypatch, stores, token_map, clock_seq)
    headers_a = {"Authorization": "Bearer token-user-a"}
    headers_b = {"Authorization": "Bearer token-user-b"}

    sid = _create_speaking_session(client, "token-user-a")
    client.post(
        f"/api/v1/speaking-sessions/{sid}/transcript",
        headers=headers_a,
        json={"transcription_status": "pending"},
    )

    assert (
        client.patch(
            f"/api/v1/speaking-sessions/{sid}/transcript",
            headers=headers_a,
            json={"transcription_status": "processing", "attempt_count": 1},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/speaking-sessions/{sid}/transcript",
            headers=headers_a,
            json={"transcription_status": "pending"},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/speaking-sessions/{sid}/transcript",
            headers=headers_a,
            json={"transcription_status": "failed", "error_message": "Timeout"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/speaking-sessions/{sid}/transcript",
            headers=headers_a,
            json={"transcription_status": "processing", "attempt_count": 2},
        ).status_code
        == 200
    )

    done = client.patch(
        f"/api/v1/speaking-sessions/{sid}/transcript",
        headers=headers_a,
        json={
            "transcription_status": "completed",
            "original_text": "Canonical original speech text.",
            "processed_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    assert done.status_code == 200
    assert done.json()["original_text"] == "Canonical original speech text."

    assert (
        client.patch(
            f"/api/v1/speaking-sessions/{sid}/transcript",
            headers=headers_a,
            json={"original_text": "Tampered text"},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/speaking-sessions/{sid}/transcript",
            headers=headers_a,
            json={"transcription_status": "failed"},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/speaking-sessions/{sid}/transcript",
            headers=headers_b,
            json={"transcription_provider": "hijack"},
        ).status_code
        == 404
    )


def test_improvements_creation_listing_selection_and_isolation(
    transcript_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, stores, token_map, clock_seq = transcript_ctx
    _mock_clients(monkeypatch, stores, token_map, clock_seq)
    headers_a = {"Authorization": "Bearer token-user-a"}
    headers_b = {"Authorization": "Bearer token-user-b"}

    sid = _create_speaking_session(client, "token-user-a")
    client.post(
        f"/api/v1/speaking-sessions/{sid}/transcript",
        headers=headers_a,
        json={
            "transcription_status": "completed",
            "original_text": "Original text stays untouched.",
        },
    )

    # Cross-user improvement write rejected
    assert (
        client.post(
            f"/api/v1/speaking-sessions/{sid}/transcript/improvements",
            headers=headers_b,
            json={"status": "completed", "improved_text": "Hijack"},
        ).status_code
        == 404
    )

    imp1 = client.post(
        f"/api/v1/speaking-sessions/{sid}/transcript/improvements",
        headers=headers_a,
        json={
            "improved_text": "Polished version 1.",
            "improvement_preferences": {"tone": "concise"},
            "status": "completed",
            "provider": "openai",
            "model": "gpt-4o-mini",
            "prompt_version": "v1",
            "is_selected": True,
        },
    )
    assert imp1.status_code == 201
    imp1_id = imp1.json()["id"]

    imp2 = client.post(
        f"/api/v1/speaking-sessions/{sid}/transcript/improvements",
        headers=headers_a,
        json={
            "improved_text": "Polished version 2.",
            "improvement_preferences": {"tone": "academic"},
            "status": "completed",
            "provider": "openai",
            "model": "gpt-4o",
            "prompt_version": "v2",
        },
    )
    assert imp2.status_code == 201
    imp2_id = imp2.json()["id"]

    imp3_pending = client.post(
        f"/api/v1/speaking-sessions/{sid}/transcript/improvements",
        headers=headers_a,
        json={"status": "pending"},
    )
    assert imp3_pending.status_code == 201
    imp3_id = imp3_pending.json()["id"]

    listed = client.get(
        f"/api/v1/speaking-sessions/{sid}/transcript/improvements",
        headers=headers_a,
    )
    assert listed.status_code == 200
    assert [i["id"] for i in listed.json()["items"]] == [
        imp3_id,
        imp2_id,
        imp1_id,
    ]

    assert (
        client.patch(
            f"/api/v1/transcript-improvements/{imp3_id}/select",
            headers=headers_a,
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/transcript-improvements/{imp2_id}/select",
            headers=headers_b,
        ).status_code
        == 404
    )

    sel2 = client.patch(
        f"/api/v1/transcript-improvements/{imp2_id}/select",
        headers=headers_a,
    )
    assert sel2.status_code == 200
    assert sel2.json()["is_selected"] is True

    selected_rows = [
        r for r in stores["transcript_improvements"] if r["is_selected"]
    ]
    assert len(selected_rows) == 1
    assert selected_rows[0]["id"] == imp2_id
    assert (
        stores["session_transcripts"][0]["original_text"]
        == "Original text stays untouched."
    )


def test_transcript_database_errors_mapped_safely(transcript_ctx) -> None:
    client, app, _, _, _ = transcript_ctx

    class FailingTable:
        def __init__(self, error: Exception) -> None:
            self._error = error

        def select(self, *_args):
            return self

        def eq(self, *_args):
            return self

        def limit(self, *_args):
            return self

        def execute(self):
            raise self._error

    class FailingClient:
        def __init__(self, error: Exception) -> None:
            self._error = error

        def table(self, _name: str):
            return FailingTable(self._error)

    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=USER_A_ID,
        client=FailingClient(
            APIError({"message": "permission denied", "code": "42501"})
        ),
    )
    assert (
        client.get(f"/api/v1/speaking-sessions/{uuid4()}/transcript").status_code
        == 403
    )

    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=USER_A_ID,
        client=FailingClient(
            APIError({"message": "secret db host unreachable", "code": "08006"})
        ),
    )
    res_502 = client.patch(
        f"/api/v1/transcript-improvements/{uuid4()}/select"
    )
    assert res_502.status_code == 502
    assert "secret db host unreachable" not in res_502.text

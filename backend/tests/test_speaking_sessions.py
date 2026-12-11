from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from postgrest.exceptions import APIError
import pytest
from supabase_auth.errors import AuthApiError

from app.core.config import Settings, get_settings
from app.core.supabase import AuthenticatedUser, verify_access_token
from app.main import create_app


USER_A_ID = UUID("11111111-1111-1111-1111-111111111111")
USER_B_ID = UUID("22222222-2222-2222-2222-222222222222")
RESEARCH_SESSION_A_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")


@dataclass
class FakeResponse:
    data: list[dict[str, Any]]
    count: int | None = None


class FakeSpeakingSessionsTable:
    """In-memory PostgREST-like table enforcing RLS user_id isolation."""

    def __init__(self, store: list[dict[str, Any]], caller_user_id: UUID) -> None:
        self._store = store
        self._caller_user_id = str(caller_user_id)
        self._op: str = "select"
        self._filters: list[tuple[str, Any]] = []
        self._order_col: str | None = None
        self._order_desc: bool = False
        self._range: tuple[int, int] | None = None
        self._limit: int | None = None
        self._count_mode: str | None = None
        self._payload: dict[str, Any] | None = None

    def select(self, _columns: str = "*", count: str | None = None) -> "FakeSpeakingSessionsTable":
        self._op = "select"
        self._count_mode = count
        return self

    def insert(self, payload: dict[str, Any]) -> "FakeSpeakingSessionsTable":
        self._op = "insert"
        self._payload = payload
        return self

    def update(self, payload: dict[str, Any]) -> "FakeSpeakingSessionsTable":
        self._op = "update"
        self._payload = payload
        return self

    def eq(self, column: str, value: Any) -> "FakeSpeakingSessionsTable":
        self._filters.append((column, str(value)))
        return self

    def order(self, column: str, desc: bool = False) -> "FakeSpeakingSessionsTable":
        self._order_col = column
        self._order_desc = desc
        return self

    def range(self, start: int, end: int) -> "FakeSpeakingSessionsTable":
        self._range = (start, end)
        return self

    def limit(self, count: int) -> "FakeSpeakingSessionsTable":
        self._limit = count
        return self

    def execute(self) -> FakeResponse:
        now = datetime.now(timezone.utc).isoformat()

        if self._op == "insert":
            assert self._payload is not None
            if self._payload.get("user_id") != self._caller_user_id:
                raise APIError({"message": "RLS violation", "code": "42501"})
            row = {
                "id": str(uuid4()),
                "user_id": self._payload["user_id"],
                "research_session_id": self._payload.get("research_session_id"),
                "mode": self._payload["mode"],
                "topic": self._payload["topic"],
                "planned_duration_minutes": self._payload["planned_duration_minutes"],
                "actual_duration_seconds": 0,
                "status": "in_progress",
                "started_at": self._payload.get("started_at") or now,
                "ended_at": None,
                "created_at": now,
                "updated_at": now,
            }
            self._store.append(row)
            return FakeResponse(data=[dict(row)])

        # Simulate RLS: caller can only see rows where user_id == caller_user_id
        visible = [
            row for row in self._store if row["user_id"] == self._caller_user_id
        ]
        for col, val in self._filters:
            visible = [row for row in visible if str(row.get(col)) == val]

        if self._op == "update":
            assert self._payload is not None
            updated: list[dict[str, Any]] = []
            for row in visible:
                row.update(self._payload)
                row["updated_at"] = now
                updated.append(dict(row))
            return FakeResponse(data=updated)

        if self._order_col:
            visible.sort(
                key=lambda r: str(r.get(self._order_col, "")),
                reverse=self._order_desc,
            )

        total = len(visible)
        if self._range is not None:
            start, end = self._range
            visible = visible[start : end + 1]
        if self._limit is not None:
            visible = visible[: self._limit]

        return FakeResponse(
            data=[dict(r) for r in visible],
            count=total if self._count_mode == "exact" else None,
        )


class FakeSupabaseClient:
    def __init__(self, store: list[dict[str, Any]], caller_user_id: UUID) -> None:
        self._store = store
        self._caller_user_id = caller_user_id

    def table(self, name: str) -> FakeSpeakingSessionsTable:
        assert name == "speaking_sessions"
        return FakeSpeakingSessionsTable(self._store, self._caller_user_id)


@pytest.fixture
def test_context():
    store: list[dict[str, Any]] = []
    app = create_app()

    token_map = {
        "token-user-a": USER_A_ID,
        "token-user-b": USER_B_ID,
    }

    def override_settings() -> Settings:
        return Settings(
            supabase_url="https://example.supabase.co",
            supabase_anon_key="test-anon-key",
        )

    app.dependency_overrides[get_settings] = override_settings

    client = TestClient(app)
    return client, app, store, token_map


def _mock_auth(
    monkeypatch: pytest.MonkeyPatch,
    store: list[dict[str, Any]],
    token_map: dict[str, UUID],
) -> None:
    def fake_create_client(_settings: Settings, access_token: str | None = None):
        class FakeAuth:
            def get_user(self, jwt: str | None = None):
                if jwt == "expired-token":
                    raise AuthApiError("JWT expired", 401, None)
                if jwt not in token_map:
                    raise AuthApiError("Invalid JWT", 401, None)
                return SimpleNamespace(
                    user=SimpleNamespace(id=str(token_map[jwt]))
                )

        if access_token is not None:
            user_id = token_map[access_token]
            return FakeSupabaseClient(store, user_id)
        return SimpleNamespace(auth=FakeAuth())

    monkeypatch.setattr("app.core.supabase.create_supabase_client", fake_create_client)


def test_unauthenticated_requests_rejected(test_context) -> None:
    client, _, _, _ = test_context
    session_id = uuid4()

    assert client.post("/api/v1/speaking-sessions", json={}).status_code == 401
    assert client.get("/api/v1/speaking-sessions").status_code == 401
    assert client.get(f"/api/v1/speaking-sessions/{session_id}").status_code == 401
    assert (
        client.patch(f"/api/v1/speaking-sessions/{session_id}", json={}).status_code
        == 401
    )


def test_invalid_and_expired_tokens_rejected(
    test_context, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, store, token_map = test_context
    _mock_auth(monkeypatch, store, token_map)

    bad = client.get(
        "/api/v1/speaking-sessions",
        headers={"Authorization": "Bearer invalid-token"},
    )
    expired = client.get(
        "/api/v1/speaking-sessions",
        headers={"Authorization": "Bearer expired-token"},
    )

    assert bad.status_code == 401
    assert expired.status_code == 401


def test_verify_access_token_rejects_expired_supabase_jwt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeAuth:
        def get_user(self, jwt: str | None = None):
            raise AuthApiError("Token expired", 401, None)

    monkeypatch.setattr(
        "app.core.supabase.create_supabase_client",
        lambda _settings, access_token=None: SimpleNamespace(auth=FakeAuth()),
    )

    settings = Settings(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="test-anon-key",
    )
    with pytest.raises(Exception) as exc_info:
        verify_access_token("expired-jwt", settings)
    assert exc_info.value.status_code == 401


def test_create_speaking_session_success(
    test_context, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, store, token_map = test_context
    _mock_auth(monkeypatch, store, token_map)

    res_off_cuff = client.post(
        "/api/v1/speaking-sessions",
        headers={"Authorization": "Bearer token-user-a"},
        json={
            "mode": "off_the_cuff",
            "topic": "  Why curiosity matters  ",
            "planned_duration_minutes": 3,
        },
    )
    assert res_off_cuff.status_code == 201
    data = res_off_cuff.json()
    assert data["user_id"] == str(USER_A_ID)
    assert data["mode"] == "off_the_cuff"
    assert data["topic"] == "Why curiosity matters"
    assert data["planned_duration_minutes"] == 3
    assert data["actual_duration_seconds"] == 0
    assert data["status"] == "in_progress"
    assert data["research_session_id"] is None

    res_research = client.post(
        "/api/v1/speaking-sessions",
        headers={"Authorization": "Bearer token-user-a"},
        json={
            "mode": "deep_research",
            "topic": "Compare carbon tax and cap-and-trade.",
            "planned_duration_minutes": 5,
            "research_session_id": str(RESEARCH_SESSION_A_ID),
        },
    )
    assert res_research.status_code == 201
    assert res_research.json()["research_session_id"] == str(RESEARCH_SESSION_A_ID)


def test_create_speaking_session_validation(
    test_context, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, store, token_map = test_context
    _mock_auth(monkeypatch, store, token_map)
    headers = {"Authorization": "Bearer token-user-a"}

    # Blank topic
    assert (
        client.post(
            "/api/v1/speaking-sessions",
            headers=headers,
            json={
                "mode": "off_the_cuff",
                "topic": "   ",
                "planned_duration_minutes": 3,
            },
        ).status_code
        == 422
    )

    # Duration out of bounds
    assert (
        client.post(
            "/api/v1/speaking-sessions",
            headers=headers,
            json={
                "mode": "off_the_cuff",
                "topic": "Valid topic",
                "planned_duration_minutes": 11,
            },
        ).status_code
        == 422
    )

    # off_the_cuff with research_session_id
    assert (
        client.post(
            "/api/v1/speaking-sessions",
            headers=headers,
            json={
                "mode": "off_the_cuff",
                "topic": "Valid topic",
                "planned_duration_minutes": 3,
                "research_session_id": str(RESEARCH_SESSION_A_ID),
            },
        ).status_code
        == 422
    )

    # deep_research without research_session_id
    assert (
        client.post(
            "/api/v1/speaking-sessions",
            headers=headers,
            json={
                "mode": "deep_research",
                "topic": "Valid topic",
                "planned_duration_minutes": 3,
            },
        ).status_code
        == 422
    )

    # Rejects client-supplied user_id
    assert (
        client.post(
            "/api/v1/speaking-sessions",
            headers=headers,
            json={
                "user_id": str(USER_B_ID),
                "mode": "off_the_cuff",
                "topic": "Valid topic",
                "planned_duration_minutes": 3,
            },
        ).status_code
        == 422
    )


def test_list_speaking_sessions_is_user_scoped_paginated_and_newest_first(
    test_context, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, store, token_map = test_context
    _mock_auth(monkeypatch, store, token_map)

    t1 = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc).isoformat()
    t2 = datetime(2026, 12, 9, 11, 0, tzinfo=timezone.utc).isoformat()
    t3 = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc).isoformat()

    client.post(
        "/api/v1/speaking-sessions",
        headers={"Authorization": "Bearer token-user-a"},
        json={
            "mode": "off_the_cuff",
            "topic": "First",
            "planned_duration_minutes": 2,
            "started_at": t1,
        },
    )
    client.post(
        "/api/v1/speaking-sessions",
        headers={"Authorization": "Bearer token-user-b"},
        json={
            "mode": "off_the_cuff",
            "topic": "Other user session",
            "planned_duration_minutes": 2,
            "started_at": t2,
        },
    )
    client.post(
        "/api/v1/speaking-sessions",
        headers={"Authorization": "Bearer token-user-a"},
        json={
            "mode": "off_the_cuff",
            "topic": "Second",
            "planned_duration_minutes": 4,
            "started_at": t3,
        },
    )

    page1 = client.get(
        "/api/v1/speaking-sessions?limit=1&offset=0",
        headers={"Authorization": "Bearer token-user-a"},
    )
    assert page1.status_code == 200
    body1 = page1.json()
    assert body1["total"] == 2
    assert body1["limit"] == 1
    assert body1["offset"] == 0
    assert len(body1["items"]) == 1
    assert body1["items"][0]["topic"] == "Second"

    page2 = client.get(
        "/api/v1/speaking-sessions?limit=1&offset=1",
        headers={"Authorization": "Bearer token-user-a"},
    )
    assert page2.status_code == 200
    assert page2.json()["items"][0]["topic"] == "First"


def test_get_and_cross_user_isolation(
    test_context, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, store, token_map = test_context
    _mock_auth(monkeypatch, store, token_map)

    created = client.post(
        "/api/v1/speaking-sessions",
        headers={"Authorization": "Bearer token-user-a"},
        json={
            "mode": "off_the_cuff",
            "topic": "Private prompt",
            "planned_duration_minutes": 3,
        },
    )
    session_id = created.json()["id"]

    own_get = client.get(
        f"/api/v1/speaking-sessions/{session_id}",
        headers={"Authorization": "Bearer token-user-a"},
    )
    assert own_get.status_code == 200
    assert own_get.json()["id"] == session_id

    cross_user_get = client.get(
        f"/api/v1/speaking-sessions/{session_id}",
        headers={"Authorization": "Bearer token-user-b"},
    )
    assert cross_user_get.status_code == 404

    cross_user_patch = client.patch(
        f"/api/v1/speaking-sessions/{session_id}",
        headers={"Authorization": "Bearer token-user-b"},
        json={"status": "cancelled"},
    )
    assert cross_user_patch.status_code == 404


def test_update_speaking_session_valid_and_invalid(
    test_context, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, store, token_map = test_context
    _mock_auth(monkeypatch, store, token_map)
    headers = {"Authorization": "Bearer token-user-a"}

    started = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    created = client.post(
        "/api/v1/speaking-sessions",
        headers=headers,
        json={
            "mode": "off_the_cuff",
            "topic": "Session lifecycle",
            "planned_duration_minutes": 3,
            "started_at": started.isoformat(),
        },
    )
    session_id = created.json()["id"]

    # Reject ended_at before started_at
    bad_end = client.patch(
        f"/api/v1/speaking-sessions/{session_id}",
        headers=headers,
        json={"ended_at": (started - timedelta(seconds=5)).isoformat()},
    )
    assert bad_end.status_code == 422

    # Reject immutable field modification
    bad_field = client.patch(
        f"/api/v1/speaking-sessions/{session_id}",
        headers=headers,
        json={"topic": "Tampered topic"},
    )
    assert bad_field.status_code == 422

    # Valid completion update
    ended = started + timedelta(seconds=142)
    completed = client.patch(
        f"/api/v1/speaking-sessions/{session_id}",
        headers=headers,
        json={
            "status": "completed",
            "actual_duration_seconds": 142,
            "ended_at": ended.isoformat(),
        },
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert completed.json()["actual_duration_seconds"] == 142

    # Reject transitioning out of terminal completed status
    invalid_transition = client.patch(
        f"/api/v1/speaking-sessions/{session_id}",
        headers=headers,
        json={"status": "in_progress"},
    )
    assert invalid_transition.status_code == 409


@pytest.mark.parametrize("terminal_status", ["completed", "cancelled", "failed"])
def test_terminal_speaking_sessions_are_immutable(
    test_context,
    monkeypatch: pytest.MonkeyPatch,
    terminal_status: str,
) -> None:
    client, _, store, token_map = test_context
    _mock_auth(monkeypatch, store, token_map)
    headers = {"Authorization": "Bearer token-user-a"}

    started = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    created = client.post(
        "/api/v1/speaking-sessions",
        headers=headers,
        json={
            "mode": "off_the_cuff",
            "topic": f"Terminal {terminal_status}",
            "planned_duration_minutes": 3,
            "started_at": started.isoformat(),
        },
    )
    session_id = created.json()["id"]

    ended = started + timedelta(seconds=60)
    finished = client.patch(
        f"/api/v1/speaking-sessions/{session_id}",
        headers=headers,
        json={
            "status": terminal_status,
            "actual_duration_seconds": 60,
            "ended_at": ended.isoformat(),
        },
    )
    assert finished.status_code == 200

    # Reject repeated same-status PATCH
    repeat_status = client.patch(
        f"/api/v1/speaking-sessions/{session_id}",
        headers=headers,
        json={"status": terminal_status},
    )
    assert repeat_status.status_code == 409

    # Reject duration update
    update_duration = client.patch(
        f"/api/v1/speaking-sessions/{session_id}",
        headers=headers,
        json={"actual_duration_seconds": 120},
    )
    assert update_duration.status_code == 409

    # Reject ended_at update
    update_ended_at = client.patch(
        f"/api/v1/speaking-sessions/{session_id}",
        headers=headers,
        json={"ended_at": (ended + timedelta(seconds=30)).isoformat()},
    )
    assert update_ended_at.status_code == 409


def test_delete_speaking_session_ownership_and_missing(
    test_context, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, store, token_map = test_context
    _mock_auth(monkeypatch, store, token_map)

    rpc_calls: list[tuple[str, dict]] = []

    class _FakePrivRpc:
        def __init__(self, name: str, params: dict) -> None:
            self._name = name
            self._params = params

        def execute(self):
            rpc_calls.append((self._name, self._params))
            if self._name == "rpc_delete_speaking_session":
                sid = self._params["p_speaking_session_id"]
                uid = self._params["p_user_id"]
                for idx, row in enumerate(store):
                    if str(row["id"]) == sid and str(row["user_id"]) == uid:
                        store.pop(idx)
                        return FakeResponse(data=True)
            raise APIError({"message": "Speaking session not found", "code": "P0002"})

    class _FakePrivClient:
        def rpc(self, name: str, params: dict):
            return _FakePrivRpc(name, params)

    monkeypatch.setattr(
        "app.services.speaking_sessions.create_privileged_supabase_client",
        lambda _settings: _FakePrivClient(),
    )

    created = client.post(
        "/api/v1/speaking-sessions",
        headers={"Authorization": "Bearer token-user-a"},
        json={
            "mode": "off_the_cuff",
            "topic": "Session to delete",
            "planned_duration_minutes": 1,
        },
    )
    assert created.status_code == 201
    sid = created.json()["id"]

    # Unauthenticated rejected
    assert client.delete(f"/api/v1/speaking-sessions/{sid}").status_code == 401

    # Cross-user deletion rejected (404)
    assert (
        client.delete(
            f"/api/v1/speaking-sessions/{sid}",
            headers={"Authorization": "Bearer token-user-b"},
        ).status_code
        == 404
    )
    assert len(store) == 1

    # Owner deletion succeeds (204)
    res_del = client.delete(
        f"/api/v1/speaking-sessions/{sid}",
        headers={"Authorization": "Bearer token-user-a"},
    )
    assert res_del.status_code == 204
    assert len(store) == 0
    assert rpc_calls[0][0] == "rpc_delete_speaking_session"

    # Deleting missing session returns 404
    assert (
        client.delete(
            f"/api/v1/speaking-sessions/{sid}",
            headers={"Authorization": "Bearer token-user-a"},
        ).status_code
        == 404
    )


def test_database_error_handling_masks_internals(
    test_context, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, app, _, _ = test_context

    class FailingTable:
        def __init__(self, error: Exception) -> None:
            self._error = error

        def insert(self, _data):
            return self

        def select(self, *_args, **_kwargs):
            return self

        def eq(self, *_args):
            return self

        def order(self, *_args, **_kwargs):
            return self

        def range(self, *_args):
            return self

        def execute(self):
            raise self._error

    class FailingClient:
        def __init__(self, error: Exception) -> None:
            self._error = error

        def table(self, _name: str):
            return FailingTable(self._error)

    from app.api.dependencies import get_current_user

    # 1. FK violation (e.g. non-existent or foreign research_session_id) -> 404
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=USER_A_ID,
        client=FailingClient(
            APIError({"message": "insert or update violates fk", "code": "23503"})
        ),
    )
    fk_res = client.post(
        "/api/v1/speaking-sessions",
        json={
            "mode": "deep_research",
            "topic": "Research topic",
            "planned_duration_minutes": 3,
            "research_session_id": str(uuid4()),
        },
    )
    assert fk_res.status_code == 404

    # 2. Generic unexpected DB failure -> 502 without leaking internals
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=USER_A_ID,
        client=FailingClient(
            APIError({"message": "secret pg connection string", "code": "08006"})
        ),
    )
    db_res = client.get("/api/v1/speaking-sessions")
    assert db_res.status_code == 502
    assert "secret pg connection string" not in db_res.text

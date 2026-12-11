from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from postgrest.exceptions import APIError
import pytest
from supabase_auth.errors import AuthApiError

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.supabase import AuthenticatedUser
from app.main import create_app


USER_A_ID = UUID("11111111-1111-1111-1111-111111111111")
USER_B_ID = UUID("22222222-2222-2222-2222-222222222222")


@dataclass
class FakeResponse:
    data: list[dict[str, Any]]
    count: int | None = None


class FakeTable:
    """In-memory PostgREST-like table enforcing RLS user_id isolation and unique constraints."""

    def __init__(
        self,
        table_name: str,
        stores: dict[str, list[dict[str, Any]]],
        caller_user_id: UUID,
        clock_seq: list[int],
    ) -> None:
        self._table_name = table_name
        self._stores = stores
        self._store = stores[table_name]
        self._caller_user_id = str(caller_user_id)
        self._clock_seq = clock_seq
        self._op: str = "select"
        self._filters: list[tuple[str, Any]] = []
        self._order_col: str | None = None
        self._order_desc: bool = False
        self._range: tuple[int, int] | None = None
        self._limit: int | None = None
        self._count_mode: str | None = None
        self._payload: dict[str, Any] | None = None
        self._on_conflict: str = ""

    def select(
        self, _columns: str = "*", count: str | None = None
    ) -> "FakeTable":
        self._op = "select"
        self._count_mode = count
        return self

    def insert(self, payload: dict[str, Any]) -> "FakeTable":
        self._op = "insert"
        self._payload = payload
        return self

    def update(self, payload: dict[str, Any]) -> "FakeTable":
        self._op = "update"
        self._payload = payload
        return self

    def upsert(
        self, payload: dict[str, Any], on_conflict: str = ""
    ) -> "FakeTable":
        self._op = "upsert"
        self._payload = payload
        self._on_conflict = on_conflict
        return self

    def eq(self, column: str, value: Any) -> "FakeTable":
        self._filters.append((column, str(value)))
        return self

    def order(self, column: str, desc: bool = False) -> "FakeTable":
        self._order_col = column
        self._order_desc = desc
        return self

    def range(self, start: int, end: int) -> "FakeTable":
        self._range = (start, end)
        return self

    def limit(self, count: int) -> "FakeTable":
        self._limit = count
        return self

    def _next_now(self) -> str:
        self._clock_seq[0] += 1
        ts = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc) + timedelta(
            seconds=self._clock_seq[0]
        )
        return ts.isoformat()

    def execute(self) -> FakeResponse:
        now = self._next_now()

        if self._op == "insert":
            assert self._payload is not None
            if self._payload.get("user_id") != self._caller_user_id:
                raise APIError({"message": "RLS violation", "code": "42501"})
            row = {
                "id": str(uuid4()),
                "user_id": self._payload["user_id"],
                "topic": self._payload["topic"],
                "category_id": self._payload["category_id"],
                "research_duration_minutes": self._payload[
                    "research_duration_minutes"
                ],
                "actual_research_duration_seconds": 0,
                "status": "researching",
                "created_at": now,
                "updated_at": now,
            }
            self._store.append(row)
            return FakeResponse(data=[dict(row)])

        if self._op == "upsert":
            assert self._payload is not None
            if self._payload.get("user_id") != self._caller_user_id:
                raise APIError({"message": "RLS violation", "code": "42501"})
            parent_exists = any(
                s["id"] == self._payload["research_session_id"]
                and s["user_id"] == self._caller_user_id
                for s in self._stores["research_sessions"]
            )
            if not parent_exists:
                raise APIError({"message": "FK violation", "code": "23503"})

            conflict_col = self._on_conflict or "id"
            existing = next(
                (
                    r
                    for r in self._store
                    if r.get(conflict_col) == self._payload.get(conflict_col)
                ),
                None,
            )
            if existing is not None:
                if existing["user_id"] != self._caller_user_id:
                    raise APIError({"message": "RLS violation", "code": "42501"})
                existing["content"] = self._payload["content"]
                existing["updated_at"] = now
                return FakeResponse(data=[dict(existing)])

            row = {
                "id": str(uuid4()),
                "research_session_id": self._payload["research_session_id"],
                "user_id": self._payload["user_id"],
                "content": self._payload["content"],
                "created_at": now,
                "updated_at": now,
            }
            self._store.append(row)
            return FakeResponse(data=[dict(row)])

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
    def __init__(
        self,
        stores: dict[str, list[dict[str, Any]]],
        caller_user_id: UUID,
        clock_seq: list[int],
    ) -> None:
        self._stores = stores
        self._caller_user_id = caller_user_id
        self._clock_seq = clock_seq

    def table(self, name: str) -> FakeTable:
        assert name in self._stores
        return FakeTable(name, self._stores, self._caller_user_id, self._clock_seq)


@pytest.fixture
def research_ctx():
    stores: dict[str, list[dict[str, Any]]] = {
        "research_sessions": [],
        "research_notes": [],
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
    )

    client = TestClient(app)
    return client, app, stores, token_map, clock_seq


def _mock_auth(
    monkeypatch: pytest.MonkeyPatch,
    stores: dict[str, list[dict[str, Any]]],
    token_map: dict[str, UUID],
    clock_seq: list[int],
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
            return FakeSupabaseClient(stores, token_map[access_token], clock_seq)
        return SimpleNamespace(auth=FakeAuth())

    monkeypatch.setattr("app.core.supabase.create_supabase_client", fake_create_client)


def test_unauthenticated_and_invalid_tokens_rejected(
    research_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, stores, token_map, clock_seq = research_ctx
    _mock_auth(monkeypatch, stores, token_map, clock_seq)
    sid = uuid4()

    assert client.post("/api/v1/research-sessions", json={}).status_code == 401
    assert client.get("/api/v1/research-sessions").status_code == 401
    assert client.get(f"/api/v1/research-sessions/{sid}").status_code == 401
    assert client.patch(f"/api/v1/research-sessions/{sid}", json={}).status_code == 401
    assert client.get(f"/api/v1/research-sessions/{sid}/notes").status_code == 401
    assert client.put(f"/api/v1/research-sessions/{sid}/notes", json={}).status_code == 401

    bad = client.get(
        "/api/v1/research-sessions",
        headers={"Authorization": "Bearer bad-token"},
    )
    expired = client.get(
        "/api/v1/research-sessions",
        headers={"Authorization": "Bearer expired-token"},
    )
    assert bad.status_code == 401
    assert expired.status_code == 401


def test_create_research_session_success_and_validation(
    research_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, stores, token_map, clock_seq = research_ctx
    _mock_auth(monkeypatch, stores, token_map, clock_seq)
    headers = {"Authorization": "Bearer token-user-a"}

    created = client.post(
        "/api/v1/research-sessions",
        headers=headers,
        json={
            "topic": "  Compare carbon pricing models  ",
            "category_id": " society ",
            "research_duration_minutes": 10,
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["user_id"] == str(USER_A_ID)
    assert body["topic"] == "Compare carbon pricing models"
    assert body["category_id"] == "society"
    assert body["research_duration_minutes"] == 10
    assert body["actual_research_duration_seconds"] == 0
    assert body["status"] == "researching"

    # Duration boundaries: 1 and 60 allowed, 0 and 61 rejected
    assert (
        client.post(
            "/api/v1/research-sessions",
            headers=headers,
            json={
                "topic": "Min bound",
                "category_id": "general",
                "research_duration_minutes": 1,
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/research-sessions",
            headers=headers,
            json={
                "topic": "Max bound",
                "category_id": "general",
                "research_duration_minutes": 60,
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/research-sessions",
            headers=headers,
            json={
                "topic": "Too short",
                "category_id": "general",
                "research_duration_minutes": 0,
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/research-sessions",
            headers=headers,
            json={
                "topic": "Too long",
                "category_id": "general",
                "research_duration_minutes": 61,
            },
        ).status_code
        == 422
    )

    # Blank topic, blank category_id, and client-supplied user_id rejected
    assert (
        client.post(
            "/api/v1/research-sessions",
            headers=headers,
            json={
                "topic": "   ",
                "category_id": "general",
                "research_duration_minutes": 10,
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/research-sessions",
            headers=headers,
            json={
                "topic": "Valid topic",
                "category_id": "   ",
                "research_duration_minutes": 10,
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/research-sessions",
            headers=headers,
            json={
                "user_id": str(USER_B_ID),
                "topic": "Valid topic",
                "category_id": "general",
                "research_duration_minutes": 10,
            },
        ).status_code
        == 422
    )


def test_list_get_and_cross_user_isolation(
    research_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, stores, token_map, clock_seq = research_ctx
    _mock_auth(monkeypatch, stores, token_map, clock_seq)

    s1 = client.post(
        "/api/v1/research-sessions",
        headers={"Authorization": "Bearer token-user-a"},
        json={
            "topic": "First",
            "category_id": "general",
            "research_duration_minutes": 10,
        },
    ).json()
    client.post(
        "/api/v1/research-sessions",
        headers={"Authorization": "Bearer token-user-b"},
        json={
            "topic": "User B session",
            "category_id": "history",
            "research_duration_minutes": 15,
        },
    )
    s2 = client.post(
        "/api/v1/research-sessions",
        headers={"Authorization": "Bearer token-user-a"},
        json={
            "topic": "Second",
            "category_id": "technology",
            "research_duration_minutes": 20,
        },
    ).json()

    page1 = client.get(
        "/api/v1/research-sessions?limit=1&offset=0",
        headers={"Authorization": "Bearer token-user-a"},
    )
    assert page1.status_code == 200
    assert page1.json()["total"] == 2
    assert page1.json()["items"][0]["id"] == s2["id"]

    page2 = client.get(
        "/api/v1/research-sessions?limit=1&offset=1",
        headers={"Authorization": "Bearer token-user-a"},
    )
    assert page2.status_code == 200
    assert page2.json()["items"][0]["id"] == s1["id"]

    # Retrieve own vs missing vs cross-user vs invalid UUID
    assert (
        client.get(
            f"/api/v1/research-sessions/{s1['id']}",
            headers={"Authorization": "Bearer token-user-a"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/research-sessions/{uuid4()}",
            headers={"Authorization": "Bearer token-user-a"},
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/research-sessions/{s1['id']}",
            headers={"Authorization": "Bearer token-user-b"},
        ).status_code
        == 404
    )
    assert (
        client.get(
            "/api/v1/research-sessions/not-a-uuid",
            headers={"Authorization": "Bearer token-user-a"},
        ).status_code
        == 422
    )


def test_lifecycle_transitions_and_terminal_immutability(
    research_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, stores, token_map, clock_seq = research_ctx
    _mock_auth(monkeypatch, stores, token_map, clock_seq)
    headers = {"Authorization": "Bearer token-user-a"}

    sid = client.post(
        "/api/v1/research-sessions",
        headers=headers,
        json={
            "topic": "Lifecycle test",
            "category_id": "psychology",
            "research_duration_minutes": 10,
        },
    ).json()["id"]

    # Reject immutable fields and negative duration
    assert (
        client.patch(
            f"/api/v1/research-sessions/{sid}",
            headers=headers,
            json={"topic": "Changed"},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/research-sessions/{sid}",
            headers=headers,
            json={"actual_research_duration_seconds": -1},
        ).status_code
        == 422
    )

    # Valid forward transitions: researching -> ready_to_speak -> speaking
    r1 = client.patch(
        f"/api/v1/research-sessions/{sid}",
        headers=headers,
        json={
            "status": "ready_to_speak",
            "actual_research_duration_seconds": 320,
        },
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "ready_to_speak"
    assert r1.json()["actual_research_duration_seconds"] == 320

    # Invalid backward transition: ready_to_speak -> researching
    assert (
        client.patch(
            f"/api/v1/research-sessions/{sid}",
            headers=headers,
            json={"status": "researching"},
        ).status_code
        == 422
    )

    r2 = client.patch(
        f"/api/v1/research-sessions/{sid}",
        headers=headers,
        json={"status": "speaking"},
    )
    assert r2.status_code == 200
    assert r2.json()["status"] == "speaking"

    # Invalid backward transition: speaking -> ready_to_speak
    assert (
        client.patch(
            f"/api/v1/research-sessions/{sid}",
            headers=headers,
            json={"status": "ready_to_speak"},
        ).status_code
        == 422
    )

    # Complete -> terminal
    r3 = client.patch(
        f"/api/v1/research-sessions/{sid}",
        headers=headers,
        json={"status": "completed"},
    )
    assert r3.status_code == 200

    # Terminal immutability on completed
    assert (
        client.patch(
            f"/api/v1/research-sessions/{sid}",
            headers=headers,
            json={"status": "completed"},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/research-sessions/{sid}",
            headers=headers,
            json={"actual_research_duration_seconds": 500},
        ).status_code
        == 409
    )

    # Terminal immutability on abandoned
    sid2 = client.post(
        "/api/v1/research-sessions",
        headers=headers,
        json={
            "topic": "Abandon test",
            "category_id": "general",
            "research_duration_minutes": 10,
        },
    ).json()["id"]
    assert (
        client.patch(
            f"/api/v1/research-sessions/{sid2}",
            headers=headers,
            json={"status": "abandoned"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/research-sessions/{sid2}",
            headers=headers,
            json={"status": "abandoned"},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/research-sessions/{sid2}",
            headers=headers,
            json={"actual_research_duration_seconds": 10},
        ).status_code
        == 409
    )


def test_research_notes_crud_autosave_and_cross_user_isolation(
    research_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, stores, token_map, clock_seq = research_ctx
    _mock_auth(monkeypatch, stores, token_map, clock_seq)
    headers_a = {"Authorization": "Bearer token-user-a"}
    headers_b = {"Authorization": "Bearer token-user-b"}

    sid = client.post(
        "/api/v1/research-sessions",
        headers=headers_a,
        json={
            "topic": "Notes test",
            "category_id": "creativity",
            "research_duration_minutes": 10,
        },
    ).json()["id"]

    # Missing notes before first save
    assert (
        client.get(
            f"/api/v1/research-sessions/{sid}/notes", headers=headers_a
        ).status_code
        == 404
    )

    # Create notes via PUT
    put1 = client.put(
        f"/api/v1/research-sessions/{sid}/notes",
        headers=headers_a,
        json={"content": "Initial draft"},
    )
    assert put1.status_code == 200
    note_id = put1.json()["id"]
    assert put1.json()["user_id"] == str(USER_A_ID)
    assert put1.json()["research_session_id"] == sid
    assert put1.json()["content"] == "Initial draft"

    # Repeated autosave updates the same row without duplicates
    put2 = client.put(
        f"/api/v1/research-sessions/{sid}/notes",
        headers=headers_a,
        json={"content": "Updated autosave content"},
    )
    assert put2.status_code == 200
    assert put2.json()["id"] == note_id
    assert put2.json()["content"] == "Updated autosave content"
    assert len(stores["research_notes"]) == 1

    # Retrieve updated notes
    get_res = client.get(
        f"/api/v1/research-sessions/{sid}/notes", headers=headers_a
    )
    assert get_res.status_code == 200
    assert get_res.json()["content"] == "Updated autosave content"

    # Cross-user notes GET and PUT blocked
    assert (
        client.get(
            f"/api/v1/research-sessions/{sid}/notes", headers=headers_b
        ).status_code
        == 404
    )
    assert (
        client.put(
            f"/api/v1/research-sessions/{sid}/notes",
            headers=headers_b,
            json={"content": "Hijacked"},
        ).status_code
        == 404
    )
    assert stores["research_notes"][0]["content"] == "Updated autosave content"


def test_research_database_error_handling_masks_internals(
    research_ctx,
) -> None:
    client, app, _, _, _ = research_ctx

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
            APIError({"message": "check constraint failed", "code": "23514"})
        ),
    )
    res_422 = client.post(
        "/api/v1/research-sessions",
        json={
            "topic": "Topic",
            "category_id": "general",
            "research_duration_minutes": 10,
        },
    )
    assert res_422.status_code == 422

    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=USER_A_ID,
        client=FailingClient(
            APIError({"message": "internal postgres secret", "code": "08006"})
        ),
    )
    res_502 = client.get("/api/v1/research-sessions")
    assert res_502.status_code == 502
    assert "internal postgres secret" not in res_502.text


def test_delete_research_session_ownership_and_cascade(
    research_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, stores, token_map, clock_seq = research_ctx
    _mock_auth(monkeypatch, stores, token_map, clock_seq)

    class _FakePrivRpc:
        def __init__(self, name: str, params: dict) -> None:
            self._name = name
            self._params = params

        def execute(self):
            if self._name == "rpc_delete_research_session":
                rid = self._params["p_research_session_id"]
                uid = self._params["p_user_id"]
                sessions = stores["research_sessions"]
                for idx, row in enumerate(sessions):
                    if str(row["id"]) == rid and str(row["user_id"]) == uid:
                        sessions.pop(idx)
                        stores["research_notes"] = [
                            n
                            for n in stores["research_notes"]
                            if str(n["research_session_id"]) != rid
                        ]
                        return FakeResponse(data=True)
            raise APIError({"message": "Research session not found", "code": "P0002"})

    class _FakePrivClient:
        def rpc(self, name: str, params: dict):
            return _FakePrivRpc(name, params)

    monkeypatch.setattr(
        "app.services.research_sessions.create_privileged_supabase_client",
        lambda _settings: _FakePrivClient(),
    )

    created = client.post(
        "/api/v1/research-sessions",
        headers={"Authorization": "Bearer token-user-a"},
        json={
            "topic": "Research to delete",
            "category_id": "general",
            "research_duration_minutes": 10,
        },
    )
    assert created.status_code == 201
    rid = created.json()["id"]

    client.put(
        f"/api/v1/research-sessions/{rid}/notes",
        headers={"Authorization": "Bearer token-user-a"},
        json={"content": "Notes to cascade delete"},
    )
    assert len(stores["research_notes"]) == 1

    # Unauthenticated rejected
    assert client.delete(f"/api/v1/research-sessions/{rid}").status_code == 401

    # Cross-user rejected
    assert (
        client.delete(
            f"/api/v1/research-sessions/{rid}",
            headers={"Authorization": "Bearer token-user-b"},
        ).status_code
        == 404
    )
    assert len(stores["research_sessions"]) == 1

    # Owner deletion succeeds and cascades notes
    res_del = client.delete(
        f"/api/v1/research-sessions/{rid}",
        headers={"Authorization": "Bearer token-user-a"},
    )
    assert res_del.status_code == 204
    assert len(stores["research_sessions"]) == 0
    assert len(stores["research_notes"]) == 0

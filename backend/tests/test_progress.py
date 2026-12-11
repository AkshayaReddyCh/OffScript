from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core.supabase import AuthenticatedUser
from app.main import create_app
from app.services.progress import compute_streaks


class _FakeResponse:
    def __init__(self, data: Any = None) -> None:
        self.data = data


class _FakeTable:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = [dict(r) for r in rows]
        self._filters: list[tuple[str, Any]] = []
        self._order_col: str | None = None
        self._order_desc: bool = False

    def select(self, _cols: str = "*") -> "_FakeTable":
        return self

    def eq(self, col: str, val: Any) -> "_FakeTable":
        self._filters.append((col, val))
        return self

    def order(self, col: str, desc: bool = False) -> "_FakeTable":
        self._order_col = col
        self._order_desc = desc
        return self

    def execute(self) -> _FakeResponse:
        rows = [
            r
            for r in self._rows
            if all(str(r.get(col)) == str(val) for col, val in self._filters)
        ]
        if self._order_col:
            rows.sort(
                key=lambda r: str(r.get(self._order_col, "")),
                reverse=self._order_desc,
            )
        return _FakeResponse(data=rows)


class _FakeClient:
    def __init__(self, tables: dict[str, list[dict[str, Any]]]) -> None:
        self._tables = tables

    def table(self, name: str) -> _FakeTable:
        return _FakeTable(self._tables.get(name, []))


def test_compute_streaks_current_and_longest() -> None:
    today = date(2026, 12, 11)
    days = {
        date(2026, 11, 1),
        date(2026, 11, 2),
        date(2026, 11, 3),
        date(2026, 11, 4),
        date(2026, 12, 10),
        date(2026, 12, 11),
    }
    current, longest = compute_streaks(days, today=today)
    assert current == 2
    assert longest == 4


def test_progress_summary_requires_auth() -> None:
    app = create_app()
    client = TestClient(app)
    res = client.get("/api/v1/progress/summary")
    assert res.status_code == 401


def test_progress_summary_aggregates_completed_speaking_only() -> None:
    user_id = UUID("11111111-1111-1111-1111-111111111111")
    now = datetime.now(timezone.utc)
    yesterday = now - timedelta(days=1)
    s1 = str(uuid4())
    s2 = str(uuid4())
    s_cancelled = str(uuid4())

    fake_tables = {
        "speaking_sessions": [
            {
                "id": s1,
                "user_id": str(user_id),
                "topic": "Topic one",
                "mode": "off_the_cuff",
                "actual_duration_seconds": 120,
                "status": "completed",
                "started_at": yesterday.isoformat(),
            },
            {
                "id": s2,
                "user_id": str(user_id),
                "topic": "Topic two",
                "mode": "deep_research",
                "actual_duration_seconds": 180,
                "status": "completed",
                "started_at": now.isoformat(),
            },
            {
                "id": s_cancelled,
                "user_id": str(user_id),
                "topic": "Cancelled",
                "mode": "off_the_cuff",
                "actual_duration_seconds": 30,
                "status": "cancelled",
                "started_at": now.isoformat(),
            },
        ],
        "speech_feedback": [
            {
                "speaking_session_id": s1,
                "user_id": str(user_id),
                "total_words": 200,
                "filler_word_count": 10,
                "filler_frequency": 5.0,
                "speaking_rate_wpm": 100.0,
                "analyzed_at": yesterday.isoformat(),
            },
            {
                "speaking_session_id": s2,
                "user_id": str(user_id),
                "total_words": 300,
                "filler_word_count": 6,
                "filler_frequency": 2.0,
                "speaking_rate_wpm": 120.0,
                "analyzed_at": now.isoformat(),
            },
        ],
    }

    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=user_id,
        client=_FakeClient(fake_tables),  # type: ignore[arg-type]
    )

    client = TestClient(app)
    res = client.get("/api/v1/progress/summary")
    assert res.status_code == 200
    body = res.json()

    assert body["current_streak_days"] == 2
    assert body["longest_streak_days"] == 2
    assert body["total_completed_speaking_sessions"] == 2
    assert body["total_speaking_duration_seconds"] == 300
    assert body["total_words_spoken"] == 500
    assert len(body["heatmap"]) == 2
    assert len(body["session_metrics"]) == 2
    assert body["session_metrics"][0]["non_filler_words"] == 190
    assert body["session_metrics"][1]["non_filler_words"] == 294

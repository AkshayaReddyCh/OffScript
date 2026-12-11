from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import logging
from typing import Any

from fastapi import HTTPException, status
from postgrest.exceptions import APIError

from app.core.supabase import AuthenticatedUser
from app.schemas.progress import (
    HeatmapDay,
    ProgressSummaryResponse,
    SessionMetricPoint,
)

logger = logging.getLogger(__name__)

SPEAKING_SESSIONS_TABLE = "speaking_sessions"
SPEECH_FEEDBACK_TABLE = "speech_feedback"


def _parse_utc_date(iso_ts: str) -> date:
    normalized = iso_ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        return dt.date()
    return dt.astimezone(timezone.utc).date()


def compute_streaks(
    completed_dates: set[date],
    today: date | None = None,
) -> tuple[int, int]:
    """Compute (current_streak_days, longest_streak_days) from completed speaking dates."""
    if not completed_dates:
        return 0, 0

    sorted_days = sorted(completed_dates)
    longest = 1
    run = 1
    for idx in range(1, len(sorted_days)):
        if sorted_days[idx] == sorted_days[idx - 1] + timedelta(days=1):
            run += 1
            if run > longest:
                longest = run
        else:
            run = 1

    ref_today = today or datetime.now(timezone.utc).date()
    cursor = ref_today if ref_today in completed_dates else ref_today - timedelta(days=1)
    current = 0
    while cursor in completed_dates:
        current += 1
        cursor -= timedelta(days=1)

    return current, longest


def get_progress_summary(user: AuthenticatedUser) -> ProgressSummaryResponse:
    """Aggregate real speaking progress, streaks, heatmap, and feedback metrics."""
    try:
        sessions_res = (
            user.client.table(SPEAKING_SESSIONS_TABLE)
            .select(
                "id, topic, mode, actual_duration_seconds, status, started_at"
            )
            .eq("user_id", str(user.id))
            .eq("status", "completed")
            .order("started_at", desc=False)
            .execute()
        )
        feedback_res = (
            user.client.table(SPEECH_FEEDBACK_TABLE)
            .select(
                "speaking_session_id, total_words, filler_word_count, "
                "filler_frequency, speaking_rate_wpm, analyzed_at"
            )
            .eq("user_id", str(user.id))
            .order("analyzed_at", desc=True)
            .execute()
        )
    except APIError as exc:
        logger.error("Supabase API error in get_progress_summary: %s", getattr(exc, "code", None))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to load progress summary.",
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error in get_progress_summary")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to load progress summary.",
        ) from exc

    sessions: list[dict[str, Any]] = sessions_res.data or []
    feedback_rows: list[dict[str, Any]] = feedback_res.data or []

    latest_feedback: dict[str, dict[str, Any]] = {}
    for fb in feedback_rows:
        sid = str(fb["speaking_session_id"])
        if sid not in latest_feedback:
            latest_feedback[sid] = fb

    daily_counts: dict[date, int] = defaultdict(int)
    daily_durations: dict[date, int] = defaultdict(int)
    total_duration_seconds = 0
    total_words_spoken = 0
    session_metrics: list[SessionMetricPoint] = []

    for s in sessions:
        sid = str(s["id"])
        dur = int(s.get("actual_duration_seconds") or 0)
        total_duration_seconds += dur

        day = _parse_utc_date(str(s["started_at"]))
        daily_counts[day] += 1
        daily_durations[day] += dur

        fb = latest_feedback.get(sid)
        if fb is not None:
            total_words = int(fb.get("total_words") or 0)
            filler_count = int(fb.get("filler_word_count") or 0)
            non_filler = max(0, total_words - filler_count)
            total_words_spoken += total_words
            session_metrics.append(
                SessionMetricPoint(
                    speaking_session_id=s["id"],
                    topic=s["topic"],
                    mode=s["mode"],
                    started_at=s["started_at"],
                    actual_duration_seconds=dur,
                    total_words=total_words,
                    filler_word_count=filler_count,
                    non_filler_words=non_filler,
                    filler_frequency=(
                        float(fb["filler_frequency"])
                        if fb.get("filler_frequency") is not None
                        else None
                    ),
                    speaking_rate_wpm=(
                        float(fb["speaking_rate_wpm"])
                        if fb.get("speaking_rate_wpm") is not None
                        else None
                    ),
                )
            )

    current_streak, longest_streak = compute_streaks(set(daily_counts.keys()))

    heatmap = [
        HeatmapDay(
            date=day.isoformat(),
            count=daily_counts[day],
            duration_seconds=daily_durations[day],
        )
        for day in sorted(daily_counts.keys())
    ]

    return ProgressSummaryResponse(
        current_streak_days=current_streak,
        longest_streak_days=longest_streak,
        total_completed_speaking_sessions=len(sessions),
        total_speaking_duration_seconds=total_duration_seconds,
        total_words_spoken=total_words_spoken,
        heatmap=heatmap,
        session_metrics=session_metrics,
    )

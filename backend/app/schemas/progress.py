from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class HeatmapDay(BaseModel):
    date: str
    count: int
    duration_seconds: int


class SessionMetricPoint(BaseModel):
    speaking_session_id: UUID
    topic: str
    mode: Literal["off_the_cuff", "deep_research"]
    started_at: datetime
    actual_duration_seconds: int
    total_words: int
    filler_word_count: int
    non_filler_words: int
    filler_frequency: float | None = None
    speaking_rate_wpm: float | None = None


class ProgressSummaryResponse(BaseModel):
    current_streak_days: int
    longest_streak_days: int
    total_completed_speaking_sessions: int
    total_speaking_duration_seconds: int
    total_words_spoken: int
    heatmap: list[HeatmapDay]
    session_metrics: list[SessionMetricPoint]

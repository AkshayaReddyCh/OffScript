from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.transcript import (
    TranscriptImprovementResponse,
    TranscriptResponse,
)


class TranscribeRequest(BaseModel):
    """Trigger transcription for an uploaded audio object."""

    model_config = ConfigDict(extra="forbid")

    storage_path: str = Field(min_length=1)
    mime_type: str = Field(default="audio/webm", min_length=1)
    retain_recording: bool = False


class GenerateImprovementRequest(BaseModel):
    """Trigger LLM-based improvement for an existing original transcript."""

    model_config = ConfigDict(extra="forbid")

    improvement_preferences: dict[str, Any] = Field(default_factory=dict)
    is_selected: bool = False


class SpeechAnalysisRequest(BaseModel):
    """Optional timing/pause inputs for deterministic speech analysis."""

    model_config = ConfigDict(extra="forbid")

    pause_count: int | None = Field(default=None, ge=0)
    total_pause_duration_seconds: float | None = Field(default=None, ge=0)


class SpeechFeedbackResponse(BaseModel):
    """Canonical deterministic speech feedback matching public.speech_feedback."""

    id: UUID
    speaking_session_id: UUID
    user_id: UUID
    transcript_hash: str
    total_words: int
    unique_words: int
    filler_word_count: int
    filler_frequency: float | None
    speaking_rate_wpm: float | None
    active_speaking_rate_wpm: float | None
    average_sentence_length: float | None
    pause_count: int | None
    total_pause_duration_seconds: float | None
    detailed_metrics: dict[str, Any]
    analysis_version: str
    analyzed_at: datetime


class TranscriptPipelineResponse(BaseModel):
    """Combined result of zero-retention transcription and automatic improvement."""

    transcript: TranscriptResponse
    improvement: TranscriptImprovementResponse | None = None
    improvement_error: str | None = None

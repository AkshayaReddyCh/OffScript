from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

TranscriptionStatus = Literal["pending", "processing", "completed", "failed"]
ImprovementStatus = Literal["pending", "processing", "completed", "failed"]


class TranscriptCreate(BaseModel):
    """Payload to create the canonical original transcript for a speaking session."""

    model_config = ConfigDict(extra="forbid")

    original_text: str | None = None
    transcription_status: TranscriptionStatus = "pending"
    transcription_provider: str | None = None
    error_message: str | None = None
    attempt_count: int = Field(default=0, ge=0)
    processed_at: datetime | None = None

    @model_validator(mode="after")
    def validate_completed_has_text(self) -> "TranscriptCreate":
        if (
            self.transcription_status == "completed"
            and self.original_text is None
        ):
            raise ValueError(
                "original_text is required when transcription_status is 'completed'."
            )
        return self


class TranscriptUpdate(BaseModel):
    """Permitted updates to transcription metadata (and controlled retry text)."""

    model_config = ConfigDict(extra="forbid")

    original_text: str | None = None
    transcription_status: TranscriptionStatus | None = None
    transcription_provider: str | None = None
    error_message: str | None = None
    attempt_count: int | None = Field(default=None, ge=0)
    processed_at: datetime | None = None

    @model_validator(mode="after")
    def validate_non_empty_update(self) -> "TranscriptUpdate":
        if (
            self.original_text is None
            and self.transcription_status is None
            and self.transcription_provider is None
            and self.error_message is None
            and self.attempt_count is None
            and self.processed_at is None
        ):
            raise ValueError("At least one updatable field must be provided.")
        return self


class TranscriptResponse(BaseModel):
    """Canonical original transcript matching public.session_transcripts."""

    id: UUID
    speaking_session_id: UUID
    user_id: UUID
    original_text: str | None
    transcription_status: TranscriptionStatus
    transcription_provider: str | None
    error_message: str | None
    attempt_count: int
    processed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TranscriptImprovementCreate(BaseModel):
    """Payload to create an improved transcript version."""

    model_config = ConfigDict(extra="forbid")

    improved_text: str | None = None
    improvement_preferences: dict[str, Any] = Field(default_factory=dict)
    status: ImprovementStatus = "pending"
    provider: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    error_message: str | None = None
    is_selected: bool = False

    @model_validator(mode="after")
    def validate_status_and_selection(self) -> "TranscriptImprovementCreate":
        if self.status == "completed" and self.improved_text is None:
            raise ValueError(
                "improved_text is required when status is 'completed'."
            )
        if self.is_selected and self.status != "completed":
            raise ValueError(
                "is_selected can only be true when status is 'completed'."
            )
        return self


class TranscriptImprovementResponse(BaseModel):
    """Canonical improvement version matching public.transcript_improvements."""

    id: UUID
    transcript_id: UUID
    user_id: UUID
    improved_text: str | None
    improvement_preferences: dict[str, Any]
    status: ImprovementStatus
    provider: str | None
    model: str | None
    prompt_version: str | None
    error_message: str | None
    is_selected: bool
    created_at: datetime
    updated_at: datetime


class TranscriptImprovementListResponse(BaseModel):
    """List of improvement versions for a transcript, newest first."""

    items: list[TranscriptImprovementResponse]

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SpeakingMode = Literal["off_the_cuff", "deep_research"]
SpeakingSessionStatus = Literal["in_progress", "completed", "cancelled", "failed"]


class SpeakingSessionCreate(BaseModel):
    """Payload to create a speaking session for the authenticated user."""

    model_config = ConfigDict(extra="forbid")

    mode: SpeakingMode
    topic: str = Field(min_length=1)
    planned_duration_minutes: int = Field(ge=1, le=10)
    research_session_id: UUID | None = None
    started_at: datetime | None = None

    @field_validator("topic")
    @classmethod
    def validate_topic_not_blank(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("topic must not be blank.")
        return trimmed

    @model_validator(mode="after")
    def validate_mode_research_link(self) -> "SpeakingSessionCreate":
        if self.mode == "off_the_cuff" and self.research_session_id is not None:
            raise ValueError(
                "research_session_id must be null for off_the_cuff mode."
            )
        if self.mode == "deep_research" and self.research_session_id is None:
            raise ValueError(
                "research_session_id is required for deep_research mode."
            )
        return self


class SpeakingSessionUpdate(BaseModel):
    """Permitted mutable fields when updating a speaking session."""

    model_config = ConfigDict(extra="forbid")

    status: SpeakingSessionStatus | None = None
    actual_duration_seconds: int | None = Field(default=None, ge=0)
    ended_at: datetime | None = None

    @model_validator(mode="after")
    def validate_non_empty_update(self) -> "SpeakingSessionUpdate":
        if (
            self.status is None
            and self.actual_duration_seconds is None
            and self.ended_at is None
        ):
            raise ValueError(
                "At least one of status, actual_duration_seconds, or ended_at must be provided."
            )
        return self


class SpeakingSessionResponse(BaseModel):
    """Canonical speaking session representation matching public.speaking_sessions."""

    id: UUID
    user_id: UUID
    research_session_id: UUID | None
    mode: SpeakingMode
    topic: str
    planned_duration_minutes: int
    actual_duration_seconds: int
    status: SpeakingSessionStatus
    started_at: datetime
    ended_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SpeakingSessionListResponse(BaseModel):
    """Paginated list of speaking sessions."""

    items: list[SpeakingSessionResponse]
    total: int
    limit: int
    offset: int

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ResearchSessionStatus = Literal[
    "researching",
    "ready_to_speak",
    "speaking",
    "completed",
    "abandoned",
]


class ResearchSessionCreate(BaseModel):
    """Payload to create a research session for the authenticated user."""

    model_config = ConfigDict(extra="forbid")

    topic: str = Field(min_length=1)
    category_id: str = Field(min_length=1)
    research_duration_minutes: int = Field(ge=1, le=60)

    @field_validator("topic", "category_id")
    @classmethod
    def validate_not_blank(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Field must not be blank.")
        return trimmed


class ResearchSessionUpdate(BaseModel):
    """Permitted mutable fields when updating a research session."""

    model_config = ConfigDict(extra="forbid")

    status: ResearchSessionStatus | None = None
    actual_research_duration_seconds: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_non_empty_update(self) -> "ResearchSessionUpdate":
        if (
            self.status is None
            and self.actual_research_duration_seconds is None
        ):
            raise ValueError(
                "At least one of status or actual_research_duration_seconds must be provided."
            )
        return self


class ResearchSessionResponse(BaseModel):
    """Canonical research session representation matching public.research_sessions."""

    id: UUID
    user_id: UUID
    topic: str
    category_id: str
    research_duration_minutes: int
    actual_research_duration_seconds: int
    status: ResearchSessionStatus
    created_at: datetime
    updated_at: datetime


class ResearchSessionListResponse(BaseModel):
    """Paginated list of research sessions."""

    items: list[ResearchSessionResponse]
    total: int
    limit: int
    offset: int


class ResearchNoteUpsert(BaseModel):
    """Payload to create or update notes for a research session."""

    model_config = ConfigDict(extra="forbid")

    content: str = Field(default="")


class ResearchNoteResponse(BaseModel):
    """Canonical research note representation matching public.research_notes."""

    id: UUID
    research_session_id: UUID
    user_id: UUID
    content: str
    created_at: datetime
    updated_at: datetime

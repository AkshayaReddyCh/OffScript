from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class RecordingResponse(BaseModel):
    """Canonical recording metadata matching public.recordings."""

    id: UUID
    speaking_session_id: UUID
    user_id: UUID
    storage_path: str
    mime_type: str
    file_size_bytes: int
    duration_seconds: int
    consented_at: datetime
    created_at: datetime


class RecordingUploadResult(BaseModel):
    """Result of uploading audio (persisted recording or ephemeral processing)."""

    retained: bool
    recording: RecordingResponse | None = None
    temp_storage_path: str | None = None
    file_size_bytes: int
    mime_type: str
    duration_seconds: int


class RecordingSignedUrlResponse(BaseModel):
    """Short-lived signed playback URL for an opted-in recording."""

    recording_id: UUID
    signed_url: str
    expires_in: int

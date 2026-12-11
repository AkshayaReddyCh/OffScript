from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.supabase import AuthenticatedUser
from app.schemas.transcript import (
    TranscriptCreate,
    TranscriptImprovementCreate,
    TranscriptImprovementListResponse,
    TranscriptImprovementResponse,
    TranscriptResponse,
    TranscriptUpdate,
)
from app.services import transcripts as transcript_service

router = APIRouter(prefix="/api/v1", tags=["Transcripts"])


@router.post(
    "/speaking-sessions/{session_id}/transcript",
    response_model=TranscriptResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create original transcript for a speaking session",
)
def create_transcript(
    session_id: UUID,
    payload: TranscriptCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> TranscriptResponse:
    return transcript_service.create_transcript(
        user, session_id, payload, settings
    )


@router.get(
    "/speaking-sessions/{session_id}/transcript",
    response_model=TranscriptResponse,
    status_code=status.HTTP_200_OK,
    summary="Get original transcript for a speaking session",
)
def get_transcript(
    session_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> TranscriptResponse:
    return transcript_service.get_transcript(user, session_id)


@router.patch(
    "/speaking-sessions/{session_id}/transcript",
    response_model=TranscriptResponse,
    status_code=status.HTTP_200_OK,
    summary="Update transcription metadata for a speaking session",
)
def update_transcript(
    session_id: UUID,
    payload: TranscriptUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> TranscriptResponse:
    return transcript_service.update_transcript(
        user, session_id, payload, settings
    )


@router.post(
    "/speaking-sessions/{session_id}/transcript/improvements",
    response_model=TranscriptImprovementResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an improved transcript version",
)
def create_transcript_improvement(
    session_id: UUID,
    payload: TranscriptImprovementCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> TranscriptImprovementResponse:
    return transcript_service.create_transcript_improvement(
        user, session_id, payload, settings
    )


@router.get(
    "/speaking-sessions/{session_id}/transcript/improvements",
    response_model=TranscriptImprovementListResponse,
    status_code=status.HTTP_200_OK,
    summary="List improved transcript versions",
)
def list_transcript_improvements(
    session_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> TranscriptImprovementListResponse:
    return transcript_service.list_transcript_improvements(user, session_id)


@router.patch(
    "/transcript-improvements/{improvement_id}/select",
    response_model=TranscriptImprovementResponse,
    status_code=status.HTTP_200_OK,
    summary="Select an improved transcript version",
)
def select_transcript_improvement(
    improvement_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> TranscriptImprovementResponse:
    return transcript_service.select_transcript_improvement(
        user, improvement_id, settings
    )

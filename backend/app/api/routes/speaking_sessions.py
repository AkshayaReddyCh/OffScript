from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.supabase import AuthenticatedUser
from app.schemas.speaking_session import (
    SpeakingSessionCreate,
    SpeakingSessionListResponse,
    SpeakingSessionResponse,
    SpeakingSessionUpdate,
)
from app.services import speaking_sessions as speaking_session_service

router = APIRouter(
    prefix="/api/v1/speaking-sessions",
    tags=["Speaking Sessions"],
)


@router.post(
    "",
    response_model=SpeakingSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a speaking session",
)
def create_speaking_session(
    payload: SpeakingSessionCreate,
    user: AuthenticatedUser = Depends(get_current_user),
) -> SpeakingSessionResponse:
    return speaking_session_service.create_speaking_session(user, payload)


@router.get(
    "",
    response_model=SpeakingSessionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List authenticated user's speaking sessions",
)
def list_speaking_sessions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: AuthenticatedUser = Depends(get_current_user),
) -> SpeakingSessionListResponse:
    return speaking_session_service.list_speaking_sessions(
        user,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{session_id}",
    response_model=SpeakingSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a speaking session",
)
def get_speaking_session(
    session_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> SpeakingSessionResponse:
    return speaking_session_service.get_speaking_session(user, session_id)


@router.patch(
    "/{session_id}",
    response_model=SpeakingSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a speaking session",
)
def update_speaking_session(
    session_id: UUID,
    payload: SpeakingSessionUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
) -> SpeakingSessionResponse:
    return speaking_session_service.update_speaking_session(
        user,
        session_id,
        payload,
    )


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a speaking session",
)
def delete_speaking_session(
    session_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> None:
    speaking_session_service.delete_speaking_session(user, session_id, settings)

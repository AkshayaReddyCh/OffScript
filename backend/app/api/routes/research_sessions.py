from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.supabase import AuthenticatedUser
from app.schemas.research_session import (
    ResearchNoteResponse,
    ResearchNoteUpsert,
    ResearchSessionCreate,
    ResearchSessionListResponse,
    ResearchSessionResponse,
    ResearchSessionUpdate,
)
from app.services import research_sessions as research_session_service

router = APIRouter(
    prefix="/api/v1/research-sessions",
    tags=["Research Sessions"],
)


@router.post(
    "",
    response_model=ResearchSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a research session",
)
def create_research_session(
    payload: ResearchSessionCreate,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ResearchSessionResponse:
    return research_session_service.create_research_session(user, payload)


@router.get(
    "",
    response_model=ResearchSessionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List authenticated user's research sessions",
)
def list_research_sessions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: AuthenticatedUser = Depends(get_current_user),
) -> ResearchSessionListResponse:
    return research_session_service.list_research_sessions(
        user,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{session_id}",
    response_model=ResearchSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a research session",
)
def get_research_session(
    session_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ResearchSessionResponse:
    return research_session_service.get_research_session(user, session_id)


@router.patch(
    "/{session_id}",
    response_model=ResearchSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a research session",
)
def update_research_session(
    session_id: UUID,
    payload: ResearchSessionUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ResearchSessionResponse:
    return research_session_service.update_research_session(
        user,
        session_id,
        payload,
    )


@router.get(
    "/{session_id}/notes",
    response_model=ResearchNoteResponse,
    status_code=status.HTTP_200_OK,
    summary="Get research notes for a session",
)
def get_research_notes(
    session_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ResearchNoteResponse:
    return research_session_service.get_research_notes(user, session_id)


@router.put(
    "/{session_id}/notes",
    response_model=ResearchNoteResponse,
    status_code=status.HTTP_200_OK,
    summary="Create or update research notes for a session",
)
def upsert_research_notes(
    session_id: UUID,
    payload: ResearchNoteUpsert,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ResearchNoteResponse:
    return research_session_service.upsert_research_notes(
        user,
        session_id,
        payload,
    )


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a research session and its notes",
)
def delete_research_session(
    session_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> None:
    research_session_service.delete_research_session(user, session_id, settings)

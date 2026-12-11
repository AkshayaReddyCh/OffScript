import logging
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from postgrest.exceptions import APIError

from app.core.config import Settings
from app.core.supabase import (
    AuthenticatedUser,
    create_privileged_supabase_client,
)
from app.schemas.research_session import (
    ResearchNoteResponse,
    ResearchNoteUpsert,
    ResearchSessionCreate,
    ResearchSessionListResponse,
    ResearchSessionResponse,
    ResearchSessionStatus,
    ResearchSessionUpdate,
)

logger = logging.getLogger(__name__)

RESEARCH_SESSIONS_TABLE = "research_sessions"
RESEARCH_NOTES_TABLE = "research_notes"

TERMINAL_RESEARCH_STATUSES: set[ResearchSessionStatus] = {
    "completed",
    "abandoned",
}

ALLOWED_RESEARCH_TRANSITIONS: dict[
    ResearchSessionStatus, set[ResearchSessionStatus]
] = {
    "researching": {
        "researching",
        "ready_to_speak",
        "speaking",
        "completed",
        "abandoned",
    },
    "ready_to_speak": {
        "ready_to_speak",
        "speaking",
        "completed",
        "abandoned",
    },
    "speaking": {
        "speaking",
        "completed",
        "abandoned",
    },
    "completed": set(),
    "abandoned": set(),
}


def _handle_api_error(exc: APIError, operation: str) -> HTTPException:
    code = getattr(exc, "code", None)
    logger.error(
        "Supabase API error during %s (code=%s)",
        operation,
        code,
    )
    if code == "23503":
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Referenced research session was not found.",
        )
    if code == "23505":
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Resource conflict.",
        )
    if code in {"23514", "22P02"}:
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid research session data.",
        )
    if code == "42501":
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operation not permitted.",
        )
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="Unable to complete database operation.",
    )


def create_research_session(
    user: AuthenticatedUser,
    payload: ResearchSessionCreate,
) -> ResearchSessionResponse:
    """Create a research session owned by the authenticated user."""
    insert_data: dict[str, Any] = {
        "user_id": str(user.id),
        "topic": payload.topic,
        "category_id": payload.category_id,
        "research_duration_minutes": payload.research_duration_minutes,
    }

    try:
        response = (
            user.client.table(RESEARCH_SESSIONS_TABLE)
            .insert(insert_data)
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "create_research_session") from exc
    except Exception as exc:
        logger.exception("Unexpected error in create_research_session")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    rows = response.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        )

    return ResearchSessionResponse.model_validate(rows[0])


def list_research_sessions(
    user: AuthenticatedUser,
    limit: int = 20,
    offset: int = 0,
) -> ResearchSessionListResponse:
    """List research sessions owned by the authenticated user, newest first."""
    try:
        response = (
            user.client.table(RESEARCH_SESSIONS_TABLE)
            .select("*", count="exact")
            .eq("user_id", str(user.id))
            .order("created_at", desc=True)
            .range(offset, offset + limit - 1)
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "list_research_sessions") from exc
    except Exception as exc:
        logger.exception("Unexpected error in list_research_sessions")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    items = [
        ResearchSessionResponse.model_validate(row)
        for row in (response.data or [])
    ]
    total = response.count if response.count is not None else len(items)
    return ResearchSessionListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


def get_research_session(
    user: AuthenticatedUser,
    session_id: UUID,
) -> ResearchSessionResponse:
    """Retrieve a single research session owned by the authenticated user."""
    try:
        response = (
            user.client.table(RESEARCH_SESSIONS_TABLE)
            .select("*")
            .eq("id", str(session_id))
            .eq("user_id", str(user.id))
            .limit(1)
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "get_research_session") from exc
    except Exception as exc:
        logger.exception("Unexpected error in get_research_session")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    rows = response.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found.",
        )

    return ResearchSessionResponse.model_validate(rows[0])


def update_research_session(
    user: AuthenticatedUser,
    session_id: UUID,
    payload: ResearchSessionUpdate,
) -> ResearchSessionResponse:
    """Update permitted lifecycle fields on a non-terminal research session."""
    existing = get_research_session(user, session_id)

    if existing.status in TERMINAL_RESEARCH_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Research session in '{existing.status}' status is terminal "
                "and cannot be modified."
            ),
        )

    if payload.status is not None:
        allowed = ALLOWED_RESEARCH_TRANSITIONS[existing.status]
        if payload.status not in allowed:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Cannot transition research session from "
                    f"'{existing.status}' to '{payload.status}'."
                ),
            )

    updates: dict[str, Any] = {}
    if payload.status is not None:
        updates["status"] = payload.status
    if payload.actual_research_duration_seconds is not None:
        updates["actual_research_duration_seconds"] = (
            payload.actual_research_duration_seconds
        )

    try:
        response = (
            user.client.table(RESEARCH_SESSIONS_TABLE)
            .update(updates)
            .eq("id", str(session_id))
            .eq("user_id", str(user.id))
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "update_research_session") from exc
    except Exception as exc:
        logger.exception("Unexpected error in update_research_session")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    rows = response.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found.",
        )

    return ResearchSessionResponse.model_validate(rows[0])


def get_research_notes(
    user: AuthenticatedUser,
    session_id: UUID,
) -> ResearchNoteResponse:
    """Retrieve notes for a research session owned by the authenticated user."""
    get_research_session(user, session_id)

    try:
        response = (
            user.client.table(RESEARCH_NOTES_TABLE)
            .select("*")
            .eq("research_session_id", str(session_id))
            .eq("user_id", str(user.id))
            .limit(1)
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "get_research_notes") from exc
    except Exception as exc:
        logger.exception("Unexpected error in get_research_notes")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    rows = response.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research notes not found.",
        )

    return ResearchNoteResponse.model_validate(rows[0])


def upsert_research_notes(
    user: AuthenticatedUser,
    session_id: UUID,
    payload: ResearchNoteUpsert,
) -> ResearchNoteResponse:
    """Create or update the single notes record for a user's research session."""
    get_research_session(user, session_id)

    upsert_data: dict[str, Any] = {
        "research_session_id": str(session_id),
        "user_id": str(user.id),
        "content": payload.content,
    }

    try:
        response = (
            user.client.table(RESEARCH_NOTES_TABLE)
            .upsert(upsert_data, on_conflict="research_session_id")
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "upsert_research_notes") from exc
    except Exception as exc:
        logger.exception("Unexpected error in upsert_research_notes")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    rows = response.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        )

    return ResearchNoteResponse.model_validate(rows[0])


def delete_research_session(
    user: AuthenticatedUser,
    session_id: UUID,
    settings: Settings,
) -> None:
    """Delete an authenticated user's research session via ownership-verified RPC."""
    get_research_session(user, session_id)
    privileged = create_privileged_supabase_client(settings)
    try:
        privileged.rpc(
            "rpc_delete_research_session",
            {
                "p_user_id": str(user.id),
                "p_research_session_id": str(session_id),
            },
        ).execute()
    except APIError as exc:
        raise _handle_api_error(exc, "delete_research_session") from exc
    except Exception as exc:
        logger.exception("Unexpected error in delete_research_session")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

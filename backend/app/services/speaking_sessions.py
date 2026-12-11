from datetime import datetime, timezone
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
from app.schemas.speaking_session import (
    SpeakingSessionCreate,
    SpeakingSessionListResponse,
    SpeakingSessionResponse,
    SpeakingSessionStatus,
    SpeakingSessionUpdate,
)

logger = logging.getLogger(__name__)

SPEAKING_SESSIONS_TABLE = "speaking_sessions"

ALLOWED_STATUS_TRANSITIONS: dict[
    SpeakingSessionStatus, set[SpeakingSessionStatus]
] = {
    "in_progress": {"in_progress", "completed", "cancelled", "failed"},
    "completed": {"completed"},
    "cancelled": {"cancelled"},
    "failed": {"failed"},
}


def _normalize_dt(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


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
    if code in {"23514", "22P02"}:
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid speaking session data.",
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


def create_speaking_session(
    user: AuthenticatedUser,
    payload: SpeakingSessionCreate,
) -> SpeakingSessionResponse:
    """Create a speaking session owned by the authenticated user."""
    insert_data: dict[str, Any] = {
        "user_id": str(user.id),
        "mode": payload.mode,
        "topic": payload.topic,
        "planned_duration_minutes": payload.planned_duration_minutes,
        "research_session_id": (
            str(payload.research_session_id)
            if payload.research_session_id is not None
            else None
        ),
    }
    if payload.started_at is not None:
        insert_data["started_at"] = payload.started_at.isoformat()

    try:
        response = (
            user.client.table(SPEAKING_SESSIONS_TABLE)
            .insert(insert_data)
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "create_speaking_session") from exc
    except Exception as exc:
        logger.exception("Unexpected error in create_speaking_session")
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

    return SpeakingSessionResponse.model_validate(rows[0])


def list_speaking_sessions(
    user: AuthenticatedUser,
    limit: int = 20,
    offset: int = 0,
) -> SpeakingSessionListResponse:
    """List speaking sessions owned by the authenticated user, newest first."""
    try:
        response = (
            user.client.table(SPEAKING_SESSIONS_TABLE)
            .select("*", count="exact")
            .eq("user_id", str(user.id))
            .order("started_at", desc=True)
            .range(offset, offset + limit - 1)
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "list_speaking_sessions") from exc
    except Exception as exc:
        logger.exception("Unexpected error in list_speaking_sessions")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    items = [
        SpeakingSessionResponse.model_validate(row)
        for row in (response.data or [])
    ]
    total = response.count if response.count is not None else len(items)
    return SpeakingSessionListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


def get_speaking_session(
    user: AuthenticatedUser,
    session_id: UUID,
) -> SpeakingSessionResponse:
    """Retrieve a single speaking session owned by the authenticated user."""
    try:
        response = (
            user.client.table(SPEAKING_SESSIONS_TABLE)
            .select("*")
            .eq("id", str(session_id))
            .eq("user_id", str(user.id))
            .limit(1)
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "get_speaking_session") from exc
    except Exception as exc:
        logger.exception("Unexpected error in get_speaking_session")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    rows = response.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Speaking session not found.",
        )

    return SpeakingSessionResponse.model_validate(rows[0])


def update_speaking_session(
    user: AuthenticatedUser,
    session_id: UUID,
    payload: SpeakingSessionUpdate,
) -> SpeakingSessionResponse:
    """Update permitted mutable fields on an in-progress speaking session."""
    existing = get_speaking_session(user, session_id)

    if existing.status != "in_progress":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Speaking session in '{existing.status}' status is terminal "
                "and cannot be modified."
            ),
        )

    if payload.status is not None:
        allowed = ALLOWED_STATUS_TRANSITIONS[existing.status]
        if payload.status not in allowed:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Cannot transition speaking session from "
                    f"'{existing.status}' to '{payload.status}'."
                ),
            )

    if payload.ended_at is not None:
        if _normalize_dt(payload.ended_at) < _normalize_dt(existing.started_at):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="ended_at must be greater than or equal to started_at.",
            )

    updates: dict[str, Any] = {}
    if payload.status is not None:
        updates["status"] = payload.status
    if payload.actual_duration_seconds is not None:
        updates["actual_duration_seconds"] = payload.actual_duration_seconds
    if payload.ended_at is not None:
        updates["ended_at"] = payload.ended_at.isoformat()

    try:
        response = (
            user.client.table(SPEAKING_SESSIONS_TABLE)
            .update(updates)
            .eq("id", str(session_id))
            .eq("user_id", str(user.id))
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "update_speaking_session") from exc
    except Exception as exc:
        logger.exception("Unexpected error in update_speaking_session")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    rows = response.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Speaking session not found.",
        )

    return SpeakingSessionResponse.model_validate(rows[0])


def delete_speaking_session(
    user: AuthenticatedUser,
    session_id: UUID,
    settings: Settings,
) -> None:
    """Delete an authenticated user's speaking session via ownership-verified RPC."""
    get_speaking_session(user, session_id)
    privileged = create_privileged_supabase_client(settings)
    try:
        privileged.rpc(
            "rpc_delete_speaking_session",
            {
                "p_user_id": str(user.id),
                "p_speaking_session_id": str(session_id),
            },
        ).execute()
    except APIError as exc:
        raise _handle_api_error(exc, "delete_speaking_session") from exc
    except Exception as exc:
        logger.exception("Unexpected error in delete_speaking_session")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

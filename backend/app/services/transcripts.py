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
from app.schemas.transcript import (
    TranscriptCreate,
    TranscriptImprovementCreate,
    TranscriptImprovementListResponse,
    TranscriptImprovementResponse,
    TranscriptResponse,
    TranscriptionStatus,
    TranscriptUpdate,
)
from app.services.speaking_sessions import get_speaking_session

logger = logging.getLogger(__name__)

SESSION_TRANSCRIPTS_TABLE = "session_transcripts"
TRANSCRIPT_IMPROVEMENTS_TABLE = "transcript_improvements"

RPC_CREATE_TRANSCRIPT = "rpc_create_session_transcript"
RPC_UPDATE_TRANSCRIPT = "rpc_update_session_transcript"
RPC_CREATE_IMPROVEMENT = "rpc_create_transcript_improvement"
RPC_SELECT_IMPROVEMENT = "rpc_select_transcript_improvement"

ALLOWED_TRANSCRIPTION_TRANSITIONS: dict[
    TranscriptionStatus, set[TranscriptionStatus]
] = {
    "pending": {"pending", "processing", "completed", "failed"},
    "processing": {"processing", "completed", "failed"},
    "failed": {"failed", "pending", "processing", "completed"},
    "completed": {"completed"},
}


def _extract_single_row(data: Any) -> dict[str, Any] | None:
    if isinstance(data, dict):
        return data
    if isinstance(data, list) and data:
        first = data[0]
        if isinstance(first, dict):
            return first
    return None


def _handle_api_error(exc: APIError, operation: str) -> HTTPException:
    code = getattr(exc, "code", None)
    logger.error(
        "Supabase API error during %s (code=%s)",
        operation,
        code,
    )
    if code in {"P0002", "23503"}:
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Referenced resource was not found.",
        )
    if code == "23505":
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Resource conflict.",
        )
    if code in {"22023", "23514", "22P02"}:
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid transcript data.",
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


def _fetch_transcript_for_session(
    user: AuthenticatedUser,
    speaking_session_id: UUID,
) -> TranscriptResponse | None:
    try:
        response = (
            user.client.table(SESSION_TRANSCRIPTS_TABLE)
            .select("*")
            .eq("speaking_session_id", str(speaking_session_id))
            .eq("user_id", str(user.id))
            .limit(1)
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "fetch_transcript_for_session") from exc
    except Exception as exc:
        logger.exception("Unexpected error in _fetch_transcript_for_session")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    rows = response.data or []
    return TranscriptResponse.model_validate(rows[0]) if rows else None


def create_transcript(
    user: AuthenticatedUser,
    speaking_session_id: UUID,
    payload: TranscriptCreate,
    settings: Settings,
) -> TranscriptResponse:
    """Create the canonical original transcript via the privileged RPC write path."""
    get_speaking_session(user, speaking_session_id)

    if _fetch_transcript_for_session(user, speaking_session_id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Transcript already exists for this speaking session.",
        )

    privileged_client = create_privileged_supabase_client(settings)
    rpc_params: dict[str, Any] = {
        "p_user_id": str(user.id),
        "p_speaking_session_id": str(speaking_session_id),
        "p_original_text": payload.original_text,
        "p_transcription_status": payload.transcription_status,
        "p_transcription_provider": payload.transcription_provider,
        "p_error_message": payload.error_message,
        "p_attempt_count": payload.attempt_count,
        "p_processed_at": (
            payload.processed_at.isoformat()
            if payload.processed_at is not None
            else None
        ),
    }

    try:
        response = privileged_client.rpc(
            RPC_CREATE_TRANSCRIPT, rpc_params
        ).execute()
    except APIError as exc:
        if getattr(exc, "code", None) == "23505":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Transcript already exists for this speaking session.",
            ) from exc
        raise _handle_api_error(exc, "create_transcript") from exc
    except Exception as exc:
        logger.exception("Unexpected error in create_transcript")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    row = _extract_single_row(response.data)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        )

    return TranscriptResponse.model_validate(row)


def get_transcript(
    user: AuthenticatedUser,
    speaking_session_id: UUID,
) -> TranscriptResponse:
    """Retrieve the original transcript for a user's speaking session."""
    get_speaking_session(user, speaking_session_id)
    transcript = _fetch_transcript_for_session(user, speaking_session_id)
    if transcript is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transcript not found.",
        )
    return transcript


def update_transcript(
    user: AuthenticatedUser,
    speaking_session_id: UUID,
    payload: TranscriptUpdate,
    settings: Settings,
) -> TranscriptResponse:
    """Update transcription metadata via the privileged RPC without overwriting completed text."""
    existing = get_transcript(user, speaking_session_id)

    if payload.original_text is not None and existing.original_text is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Existing original_text is immutable and cannot be overwritten.",
        )

    if payload.transcription_status is not None:
        if (
            existing.transcription_status == "completed"
            and payload.transcription_status != "completed"
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Completed transcript status cannot be changed.",
            )
        allowed = ALLOWED_TRANSCRIPTION_TRANSITIONS[
            existing.transcription_status
        ]
        if payload.transcription_status not in allowed:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Cannot transition transcription_status from "
                    f"'{existing.transcription_status}' to "
                    f"'{payload.transcription_status}'."
                ),
            )

    resulting_status = (
        payload.transcription_status
        if payload.transcription_status is not None
        else existing.transcription_status
    )
    resulting_text = (
        payload.original_text
        if payload.original_text is not None
        else existing.original_text
    )
    if resulting_status == "completed" and resulting_text is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="original_text is required when transcription_status is 'completed'.",
        )

    privileged_client = create_privileged_supabase_client(settings)
    rpc_params: dict[str, Any] = {
        "p_user_id": str(user.id),
        "p_speaking_session_id": str(speaking_session_id),
        "p_original_text": payload.original_text,
        "p_transcription_status": payload.transcription_status,
        "p_transcription_provider": payload.transcription_provider,
        "p_error_message": payload.error_message,
        "p_attempt_count": payload.attempt_count,
        "p_processed_at": (
            payload.processed_at.isoformat()
            if payload.processed_at is not None
            else None
        ),
    }

    try:
        response = privileged_client.rpc(
            RPC_UPDATE_TRANSCRIPT, rpc_params
        ).execute()
    except APIError as exc:
        raise _handle_api_error(exc, "update_transcript") from exc
    except Exception as exc:
        logger.exception("Unexpected error in update_transcript")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    row = _extract_single_row(response.data)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transcript not found.",
        )
    return TranscriptResponse.model_validate(row)


def create_transcript_improvement(
    user: AuthenticatedUser,
    speaking_session_id: UUID,
    payload: TranscriptImprovementCreate,
    settings: Settings,
) -> TranscriptImprovementResponse:
    """Create a new improved transcript version via the privileged RPC write path."""
    get_transcript(user, speaking_session_id)

    privileged_client = create_privileged_supabase_client(settings)
    rpc_params: dict[str, Any] = {
        "p_user_id": str(user.id),
        "p_speaking_session_id": str(speaking_session_id),
        "p_improved_text": payload.improved_text,
        "p_improvement_preferences": payload.improvement_preferences,
        "p_status": payload.status,
        "p_provider": payload.provider,
        "p_model": payload.model,
        "p_prompt_version": payload.prompt_version,
        "p_error_message": payload.error_message,
        "p_is_selected": payload.is_selected,
    }

    try:
        response = privileged_client.rpc(
            RPC_CREATE_IMPROVEMENT, rpc_params
        ).execute()
    except APIError as exc:
        if getattr(exc, "code", None) == "23505":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Another improvement version was selected concurrently; please retry.",
            ) from exc
        raise _handle_api_error(exc, "create_transcript_improvement") from exc
    except Exception as exc:
        logger.exception("Unexpected error in create_transcript_improvement")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    row = _extract_single_row(response.data)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        )

    return TranscriptImprovementResponse.model_validate(row)


def list_transcript_improvements(
    user: AuthenticatedUser,
    speaking_session_id: UUID,
) -> TranscriptImprovementListResponse:
    """Return all improvement versions for a speaking session's transcript, newest first."""
    transcript = get_transcript(user, speaking_session_id)

    try:
        response = (
            user.client.table(TRANSCRIPT_IMPROVEMENTS_TABLE)
            .select("*")
            .eq("transcript_id", str(transcript.id))
            .eq("user_id", str(user.id))
            .order("created_at", desc=True)
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "list_transcript_improvements") from exc
    except Exception as exc:
        logger.exception("Unexpected error in list_transcript_improvements")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    items = [
        TranscriptImprovementResponse.model_validate(row)
        for row in (response.data or [])
    ]
    return TranscriptImprovementListResponse(items=items)


def select_transcript_improvement(
    user: AuthenticatedUser,
    improvement_id: UUID,
    settings: Settings,
) -> TranscriptImprovementResponse:
    """Atomically select an improvement version via the privileged RPC write path."""
    try:
        existing_res = (
            user.client.table(TRANSCRIPT_IMPROVEMENTS_TABLE)
            .select("*")
            .eq("id", str(improvement_id))
            .eq("user_id", str(user.id))
            .limit(1)
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "select_transcript_improvement") from exc
    except Exception as exc:
        logger.exception("Unexpected error in select_transcript_improvement")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    rows = existing_res.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transcript improvement not found.",
        )

    existing = TranscriptImprovementResponse.model_validate(rows[0])
    if existing.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Only a completed improvement version can be selected.",
        )

    if existing.is_selected:
        return existing

    privileged_client = create_privileged_supabase_client(settings)
    try:
        response = privileged_client.rpc(
            RPC_SELECT_IMPROVEMENT,
            {
                "p_user_id": str(user.id),
                "p_improvement_id": str(improvement_id),
            },
        ).execute()
    except APIError as exc:
        if getattr(exc, "code", None) == "23505":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Another improvement version was selected concurrently; please retry.",
            ) from exc
        raise _handle_api_error(exc, "select_transcript_improvement") from exc
    except Exception as exc:
        logger.exception("Unexpected error in select_transcript_improvement")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    row = _extract_single_row(response.data)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transcript improvement not found.",
        )

    return TranscriptImprovementResponse.model_validate(row)

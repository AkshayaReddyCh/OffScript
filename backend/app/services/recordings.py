from datetime import datetime, timezone
import logging
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from postgrest.exceptions import APIError

from app.core.config import Settings
from app.core.supabase import (
    AuthenticatedUser,
    create_privileged_supabase_client,
)
from app.schemas.recording import (
    RecordingResponse,
    RecordingSignedUrlResponse,
    RecordingUploadResult,
)
from app.services.speaking_sessions import get_speaking_session

logger = logging.getLogger(__name__)

RECORDINGS_TABLE = "recordings"
RPC_UPSERT_RECORDING = "rpc_upsert_recording"
RPC_DELETE_RECORDING = "rpc_delete_recording"

ALLOWED_AUDIO_MIME_PREFIXES = ("audio/", "video/webm")
EXTENSION_BY_MIME = {
    "audio/webm": "webm",
    "video/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/mp4": "m4a",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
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
    logger.error("Supabase API error during %s (code=%s)", operation, code)
    if code in {"P0002", "23503"}:
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Referenced resource was not found.",
        )
    if code == "23505":
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Recording conflict.",
        )
    if code in {"22023", "23514", "22P02"}:
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid recording metadata.",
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


def _validate_audio(
    file_bytes: bytes,
    content_type: str | None,
    duration_seconds: int,
    settings: Settings,
) -> tuple[str, str]:
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Audio file must not be empty.",
        )
    if len(file_bytes) > settings.max_audio_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Audio file exceeds maximum allowed size.",
        )
    if duration_seconds < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="duration_seconds must be non-negative.",
        )
    normalized_mime = (content_type or "audio/webm").split(";")[0].strip().lower()
    if not normalized_mime.startswith(ALLOWED_AUDIO_MIME_PREFIXES):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Unsupported audio content type.",
        )
    ext = EXTENSION_BY_MIME.get(normalized_mime, "webm")
    return normalized_mime, ext


def upload_recording(
    user: AuthenticatedUser,
    speaking_session_id: UUID,
    file_bytes: bytes,
    content_type: str | None,
    duration_seconds: int,
    retain_recording: bool,
    consented: bool,
    settings: Settings,
) -> RecordingUploadResult:
    """Upload audio to private Storage; persist metadata only when user explicitly opts in."""
    get_speaking_session(user, speaking_session_id)
    mime_type, ext = _validate_audio(
        file_bytes, content_type, duration_seconds, settings
    )

    if retain_recording and not consented:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Explicit recording consent is required to retain audio.",
        )

    if retain_recording:
        existing_rows = (
            user.client.table(RECORDINGS_TABLE)
            .select("*")
            .eq("speaking_session_id", str(speaking_session_id))
            .eq("user_id", str(user.id))
            .limit(1)
            .execute()
        ).data or []
        if existing_rows:
            existing = RecordingResponse.model_validate(existing_rows[0])
            return RecordingUploadResult(
                retained=True,
                recording=existing,
                temp_storage_path=None,
                file_size_bytes=existing.file_size_bytes,
                mime_type=existing.mime_type,
                duration_seconds=existing.duration_seconds,
            )

    prefix = "" if retain_recording else "tmp_"
    storage_path = f"{user.id}/{speaking_session_id}/{prefix}{uuid4()}.{ext}"
    privileged_client = create_privileged_supabase_client(settings)

    try:
        privileged_client.storage.from_(
            settings.supabase_recordings_bucket
        ).upload(
            path=storage_path,
            file=file_bytes,
            file_options={"content-type": mime_type},
        )
    except Exception as exc:
        logger.exception("Failed uploading audio object to private Storage")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to store audio file.",
        ) from exc

    if not retain_recording:
        return RecordingUploadResult(
            retained=False,
            recording=None,
            temp_storage_path=storage_path,
            file_size_bytes=len(file_bytes),
            mime_type=mime_type,
            duration_seconds=duration_seconds,
        )

    consented_at = datetime.now(timezone.utc).isoformat()
    try:
        response = privileged_client.rpc(
            RPC_UPSERT_RECORDING,
            {
                "p_user_id": str(user.id),
                "p_speaking_session_id": str(speaking_session_id),
                "p_storage_path": storage_path,
                "p_mime_type": mime_type,
                "p_file_size_bytes": len(file_bytes),
                "p_duration_seconds": duration_seconds,
                "p_consented_at": consented_at,
            },
        ).execute()
    except APIError as exc:
        _best_effort_remove_storage_object(
            privileged_client, settings.supabase_recordings_bucket, storage_path
        )
        raise _handle_api_error(exc, "upload_recording") from exc
    except Exception as exc:
        _best_effort_remove_storage_object(
            privileged_client, settings.supabase_recordings_bucket, storage_path
        )
        logger.exception("Unexpected error saving recording metadata")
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

    return RecordingUploadResult(
        retained=True,
        recording=RecordingResponse.model_validate(row),
        temp_storage_path=None,
        file_size_bytes=len(file_bytes),
        mime_type=mime_type,
        duration_seconds=duration_seconds,
    )


def _best_effort_remove_storage_object(
    privileged_client: Any,
    bucket: str,
    storage_path: str,
) -> None:
    try:
        privileged_client.storage.from_(bucket).remove([storage_path])
    except Exception:
        logger.warning(
            "Failed best-effort cleanup of storage object %s", storage_path
        )


def cleanup_temporary_audio(
    settings: Settings,
    storage_path: str,
) -> None:
    """Delete temporary audio object after successful transcription when retention is off."""
    privileged_client = create_privileged_supabase_client(settings)
    _best_effort_remove_storage_object(
        privileged_client, settings.supabase_recordings_bucket, storage_path
    )


def get_recording(
    user: AuthenticatedUser,
    speaking_session_id: UUID,
) -> RecordingResponse:
    """Retrieve retained recording metadata for a user's speaking session."""
    get_speaking_session(user, speaking_session_id)
    try:
        response = (
            user.client.table(RECORDINGS_TABLE)
            .select("*")
            .eq("speaking_session_id", str(speaking_session_id))
            .eq("user_id", str(user.id))
            .limit(1)
            .execute()
        )
    except APIError as exc:
        raise _handle_api_error(exc, "get_recording") from exc
    except Exception as exc:
        logger.exception("Unexpected error in get_recording")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

    rows = response.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recording not found.",
        )
    return RecordingResponse.model_validate(rows[0])


def create_recording_signed_url(
    user: AuthenticatedUser,
    speaking_session_id: UUID,
    settings: Settings,
    expires_in: int = 300,
) -> RecordingSignedUrlResponse:
    """Generate a short-lived signed URL for private audio playback."""
    recording = get_recording(user, speaking_session_id)
    try:
        res = user.client.storage.from_(
            settings.supabase_recordings_bucket
        ).create_signed_url(recording.storage_path, expires_in)
    except Exception as exc:
        logger.exception("Failed creating signed URL for recording")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to generate playback URL.",
        ) from exc

    signed_url = ""
    if isinstance(res, dict):
        signed_url = res.get("signedURL") or res.get("signedUrl") or ""
    if not signed_url:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to generate playback URL.",
        )

    return RecordingSignedUrlResponse(
        recording_id=recording.id,
        signed_url=signed_url,
        expires_in=expires_in,
    )


def download_recording_bytes(
    user: AuthenticatedUser,
    speaking_session_id: UUID,
    settings: Settings,
) -> tuple[bytes, str]:
    """Download retained audio bytes from private Storage after verifying ownership."""
    recording = get_recording(user, speaking_session_id)
    privileged_client = create_privileged_supabase_client(settings)
    try:
        audio_bytes = privileged_client.storage.from_(
            settings.supabase_recordings_bucket
        ).download(recording.storage_path)
    except Exception as exc:
        logger.exception("Failed downloading recording from private Storage")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to stream stored audio file.",
        ) from exc

    if not isinstance(audio_bytes, (bytes, bytearray)) or not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recording audio not found.",
        )
    return bytes(audio_bytes), recording.mime_type


def delete_recording(
    user: AuthenticatedUser,
    speaking_session_id: UUID,
    settings: Settings,
) -> None:
    """Coordinated deletion: remove Storage object first, then delete recordings row."""
    recording = get_recording(user, speaking_session_id)
    privileged_client = create_privileged_supabase_client(settings)

    try:
        privileged_client.storage.from_(
            settings.supabase_recordings_bucket
        ).remove([recording.storage_path])
    except Exception as exc:
        logger.exception("Failed deleting Storage object before DB row cleanup")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to remove stored audio file.",
        ) from exc

    try:
        privileged_client.rpc(
            RPC_DELETE_RECORDING,
            {
                "p_user_id": str(user.id),
                "p_speaking_session_id": str(speaking_session_id),
            },
        ).execute()
    except APIError as exc:
        raise _handle_api_error(exc, "delete_recording") from exc
    except Exception as exc:
        logger.exception("Unexpected error deleting recording row")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete database operation.",
        ) from exc

from datetime import datetime, timezone
import logging

from app.core.config import get_settings
from app.core.supabase import create_privileged_supabase_client
from app.providers.stt import (
    STTConfigurationError,
    STTExecutionError,
    transcribe_audio,
)
from app.services.recordings import cleanup_temporary_audio
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def process_transcription_job(
    user_id: str,
    speaking_session_id: str,
    storage_path: str,
    mime_type: str,
    retain_recording: bool,
    attempt_count: int = 1,
    api_key_override: str | None = None,
    provider_override: str | None = None,
    model_override: str | None = None,
    base_url_override: str | None = None,
) -> dict[str, str]:
    """Download audio from private Storage, transcribe via STT, and persist result."""
    settings = get_settings()
    privileged = create_privileged_supabase_client(settings)
    effective_provider = provider_override or settings.stt_provider

    privileged.rpc(
        "rpc_update_session_transcript",
        {
            "p_user_id": user_id,
            "p_speaking_session_id": speaking_session_id,
            "p_original_text": None,
            "p_transcription_status": "processing",
            "p_transcription_provider": effective_provider,
            "p_error_message": None,
            "p_attempt_count": attempt_count,
            "p_processed_at": None,
        },
    ).execute()

    try:
        audio_bytes = privileged.storage.from_(
            settings.supabase_recordings_bucket
        ).download(storage_path)

        if any(
            v is not None
            for v in (
                api_key_override,
                provider_override,
                model_override,
                base_url_override,
            )
        ):
            result = transcribe_audio(
                audio_bytes,
                mime_type,
                settings,
                api_key_override=api_key_override,
                provider_override=provider_override,
                model_override=model_override,
                base_url_override=base_url_override,
            )
        else:
            result = transcribe_audio(audio_bytes, mime_type, settings)

        privileged.rpc(
            "rpc_update_session_transcript",
            {
                "p_user_id": user_id,
                "p_speaking_session_id": speaking_session_id,
                "p_original_text": result.text,
                "p_transcription_status": "completed",
                "p_transcription_provider": result.provider,
                "p_error_message": None,
                "p_attempt_count": attempt_count,
                "p_processed_at": datetime.now(timezone.utc).isoformat(),
            },
        ).execute()

        if not retain_recording:
            cleanup_temporary_audio(settings, storage_path)

        return {"status": "completed"}

    except (STTConfigurationError, STTExecutionError) as exc:
        logger.warning(
            "Transcription failed for session %s: %s",
            speaking_session_id,
            str(exc),
        )
        privileged.rpc(
            "rpc_update_session_transcript",
            {
                "p_user_id": user_id,
                "p_speaking_session_id": speaking_session_id,
                "p_original_text": None,
                "p_transcription_status": "failed",
                "p_transcription_provider": effective_provider,
                "p_error_message": str(exc),
                "p_attempt_count": attempt_count,
                "p_processed_at": None,
            },
        ).execute()
        return {"status": "failed"}

    except Exception:
        logger.exception(
            "Unexpected transcription worker error for session %s",
            speaking_session_id,
        )
        privileged.rpc(
            "rpc_update_session_transcript",
            {
                "p_user_id": user_id,
                "p_speaking_session_id": speaking_session_id,
                "p_original_text": None,
                "p_transcription_status": "failed",
                "p_transcription_provider": effective_provider,
                "p_error_message": "Unexpected transcription error.",
                "p_attempt_count": attempt_count,
                "p_processed_at": None,
            },
        ).execute()
        return {"status": "failed"}


@celery_app.task(name="offscript.transcribe_speaking_session")
def transcribe_speaking_session_task(
    user_id: str,
    speaking_session_id: str,
    storage_path: str,
    mime_type: str,
    retain_recording: bool,
    attempt_count: int = 1,
) -> dict[str, str]:
    """Celery wrapper around `process_transcription_job`."""
    return process_transcription_job(
        user_id=user_id,
        speaking_session_id=speaking_session_id,
        storage_path=storage_path,
        mime_type=mime_type,
        retain_recording=retain_recording,
        attempt_count=attempt_count,
    )

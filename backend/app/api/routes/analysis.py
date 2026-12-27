from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.api.dependencies import (
    AIRequestConfig,
    get_ai_request_config,
    get_current_user,
)
from app.core.config import Settings, get_settings
from app.core.supabase import AuthenticatedUser
from app.providers.llm import (
    LLMConfigurationError,
    LLMExecutionError,
    generate_transcript_improvement,
)
from app.providers.registry import normalize_provider_id
from app.providers.stt import (
    STTConfigurationError,
    STTExecutionError,
    transcribe_audio,
)
from app.schemas.speech_feedback import (
    GenerateImprovementRequest,
    SpeechAnalysisRequest,
    SpeechFeedbackResponse,
    TranscribeRequest,
    TranscriptPipelineResponse,
)
from app.schemas.transcript import (
    TranscriptCreate,
    TranscriptImprovementCreate,
    TranscriptImprovementResponse,
    TranscriptResponse,
)
from app.services import recordings as recording_service
from app.services import speech_analysis as speech_analysis_service
from app.services import transcripts as transcript_service
from app.services.speaking_sessions import get_speaking_session
from app.workers.tasks import (
    process_transcription_job,
    transcribe_speaking_session_task,
)

router = APIRouter(prefix="/api/v1", tags=["Transcription & Analysis"])


@router.post(
    "/speaking-sessions/{session_id}/transcribe-audio",
    response_model=TranscriptPipelineResponse,
    status_code=status.HTTP_200_OK,
    summary="Transcribe audio in memory (zero retention) and auto-generate improved transcript",
)
async def transcribe_audio_direct(
    session_id: UUID,
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(get_current_user),
    ai_config: AIRequestConfig = Depends(get_ai_request_config),
    settings: Settings = Depends(get_settings),
) -> TranscriptPipelineResponse:
    get_speaking_session(user, session_id)
    effective_stt_provider = ai_config.stt_provider or settings.stt_provider
    is_byok_stt = (
        ai_config.stt_provider is not None
        or normalize_provider_id(effective_stt_provider) == "gemini"
    )
    if is_byok_stt and not ai_config.stt_api_key:
        detail = (
            "Please configure your Gemini API key in AI setup before transcribing."
            if normalize_provider_id(effective_stt_provider) == "gemini"
            else "Please configure your transcription API key in AI setup before transcribing."
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=detail,
        )

    file_bytes = await file.read()
    mime_type, _ = recording_service._validate_audio(
        file_bytes, file.content_type, 0, settings
    )

    existing = transcript_service._fetch_transcript_for_session(user, session_id)
    if (
        existing is not None
        and existing.transcription_status == "completed"
        and existing.original_text
    ):
        improvements = transcript_service.list_transcript_improvements(
            user, session_id
        ).items
        selected = next((i for i in improvements if i.is_selected), None)
        return TranscriptPipelineResponse(
            transcript=existing,
            improvement=selected,
        )

    if existing is None:
        transcript_service.create_transcript(
            user,
            session_id,
            TranscriptCreate(
                transcription_status="pending",
                transcription_provider=effective_stt_provider,
                attempt_count=0,
            ),
            settings,
        )
        next_attempt = 1
    else:
        next_attempt = existing.attempt_count + 1

    privileged = transcript_service.create_privileged_supabase_client(settings)
    privileged.rpc(
        transcript_service.RPC_UPDATE_TRANSCRIPT,
        {
            "p_user_id": str(user.id),
            "p_speaking_session_id": str(session_id),
            "p_original_text": None,
            "p_transcription_status": "processing",
            "p_transcription_provider": effective_stt_provider,
            "p_error_message": None,
            "p_attempt_count": next_attempt,
            "p_processed_at": None,
        },
    ).execute()

    try:
        if any(
            v is not None
            for v in (
                ai_config.stt_api_key if is_byok_stt else None,
                ai_config.stt_provider,
                ai_config.stt_model,
                ai_config.stt_base_url,
            )
        ):
            stt_result = transcribe_audio(
                file_bytes,
                mime_type,
                settings,
                api_key_override=ai_config.stt_api_key if is_byok_stt else None,
                provider_override=ai_config.stt_provider,
                model_override=ai_config.stt_model,
                base_url_override=ai_config.stt_base_url,
            )
        else:
            stt_result = transcribe_audio(file_bytes, mime_type, settings)
    except STTConfigurationError as exc:
        privileged.rpc(
            transcript_service.RPC_UPDATE_TRANSCRIPT,
            {
                "p_user_id": str(user.id),
                "p_speaking_session_id": str(session_id),
                "p_original_text": None,
                "p_transcription_status": "failed",
                "p_transcription_provider": effective_stt_provider,
                "p_error_message": str(exc),
                "p_attempt_count": next_attempt,
                "p_processed_at": None,
            },
        ).execute()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except STTExecutionError as exc:
        privileged.rpc(
            transcript_service.RPC_UPDATE_TRANSCRIPT,
            {
                "p_user_id": str(user.id),
                "p_speaking_session_id": str(session_id),
                "p_original_text": None,
                "p_transcription_status": "failed",
                "p_transcription_provider": effective_stt_provider,
                "p_error_message": str(exc),
                "p_attempt_count": next_attempt,
                "p_processed_at": None,
            },
        ).execute()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    updated_res = privileged.rpc(
        transcript_service.RPC_UPDATE_TRANSCRIPT,
        {
            "p_user_id": str(user.id),
            "p_speaking_session_id": str(session_id),
            "p_original_text": stt_result.text,
            "p_transcription_status": "completed",
            "p_transcription_provider": stt_result.provider,
            "p_error_message": None,
            "p_attempt_count": next_attempt,
            "p_processed_at": datetime.now(timezone.utc).isoformat(),
        },
    ).execute()

    row = transcript_service._extract_single_row(updated_res.data)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to save original transcript.",
        )
    saved_transcript = TranscriptResponse.model_validate(row)

    # Automatically generate and save an AI-improved transcript
    saved_improvement: TranscriptImprovementResponse | None = None
    improvement_error: str | None = None
    effective_llm_provider = ai_config.llm_provider or settings.llm_provider
    is_byok_llm = (
        ai_config.llm_provider is not None
        or normalize_provider_id(effective_llm_provider) == "gemini"
    )
    if is_byok_llm and not ai_config.llm_api_key:
        improvement_error = (
            "Please configure your AI feedback API key in AI setup to generate improvements."
        )
    else:
        try:
            if any(
                v is not None
                for v in (
                    ai_config.llm_api_key if is_byok_llm else None,
                    ai_config.llm_provider,
                    ai_config.llm_model,
                    ai_config.llm_base_url,
                )
            ):
                generated = generate_transcript_improvement(
                    original_text=stt_result.text,
                    preferences={"tone": "concise"},
                    settings=settings,
                    api_key_override=ai_config.llm_api_key if is_byok_llm else None,
                    provider_override=ai_config.llm_provider,
                    model_override=ai_config.llm_model,
                    base_url_override=ai_config.llm_base_url,
                )
            else:
                generated = generate_transcript_improvement(
                    original_text=stt_result.text,
                    preferences={"tone": "concise"},
                    settings=settings,
                )
            saved_prefs: dict[str, object] = {"tone": "concise"}
            if generated.feedback is not None:
                saved_prefs["feedback"] = {
                    "could_be_improved": generated.feedback.could_be_improved,
                    "what_improved": generated.feedback.what_improved,
                }
            saved_improvement = transcript_service.create_transcript_improvement(
                user=user,
                speaking_session_id=session_id,
                payload=TranscriptImprovementCreate(
                    improved_text=generated.improved_text,
                    improvement_preferences=saved_prefs,
                    status="completed",
                    provider=generated.provider,
                    model=generated.model,
                    prompt_version=generated.prompt_version,
                    is_selected=True,
                ),
                settings=settings,
            )
        except (LLMConfigurationError, LLMExecutionError, HTTPException) as exc:
            improvement_error = (
                exc.detail if isinstance(exc, HTTPException) else str(exc)
            )

    return TranscriptPipelineResponse(
        transcript=saved_transcript,
        improvement=saved_improvement,
        improvement_error=improvement_error,
    )


@router.post(
    "/speaking-sessions/{session_id}/transcribe",
    response_model=TranscriptResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue or execute speech-to-text transcription for uploaded audio",
)
def transcribe_speaking_session(
    session_id: UUID,
    payload: TranscribeRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    ai_config: AIRequestConfig = Depends(get_ai_request_config),
    settings: Settings = Depends(get_settings),
) -> TranscriptResponse:
    get_speaking_session(user, session_id)
    effective_stt_provider = ai_config.stt_provider or settings.stt_provider
    is_byok_stt = (
        ai_config.stt_provider is not None
        or normalize_provider_id(effective_stt_provider) == "gemini"
    )
    if is_byok_stt and not ai_config.stt_api_key:
        detail = (
            "Please configure your Gemini API key in AI setup before transcribing."
            if normalize_provider_id(effective_stt_provider) == "gemini"
            else "Please configure your transcription API key in AI setup before transcribing."
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=detail,
        )

    # Ensure storage_path belongs to the authenticated user's prefix
    expected_prefix = f"{user.id}/{session_id}/"
    if not payload.storage_path.startswith(expected_prefix):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access to audio path denied.",
        )

    existing = transcript_service._fetch_transcript_for_session(user, session_id)
    if existing is None:
        transcript = transcript_service.create_transcript(
            user,
            session_id,
            TranscriptCreate(
                transcription_status="pending",
                transcription_provider=effective_stt_provider,
                attempt_count=0,
            ),
            settings,
        )
        next_attempt = 1
    elif existing.transcription_status == "completed":
        return existing
    else:
        transcript = existing
        next_attempt = existing.attempt_count + 1

    if settings.celery_broker_url and not is_byok_stt:
        transcribe_speaking_session_task.delay(
            user_id=str(user.id),
            speaking_session_id=str(session_id),
            storage_path=payload.storage_path,
            mime_type=payload.mime_type,
            retain_recording=payload.retain_recording,
            attempt_count=next_attempt,
        )
        return transcript

    process_transcription_job(
        user_id=str(user.id),
        speaking_session_id=str(session_id),
        storage_path=payload.storage_path,
        mime_type=payload.mime_type,
        retain_recording=payload.retain_recording,
        attempt_count=next_attempt,
        api_key_override=ai_config.stt_api_key if is_byok_stt else None,
        provider_override=ai_config.stt_provider,
        model_override=ai_config.stt_model,
        base_url_override=ai_config.stt_base_url,
    )
    return transcript_service.get_transcript(user, session_id)


@router.post(
    "/speaking-sessions/{session_id}/transcript/improvements/generate",
    response_model=TranscriptImprovementResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate and save an AI-improved transcript version",
)
def generate_improvement(
    session_id: UUID,
    payload: GenerateImprovementRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    ai_config: AIRequestConfig = Depends(get_ai_request_config),
    settings: Settings = Depends(get_settings),
) -> TranscriptImprovementResponse:
    effective_llm_provider = ai_config.llm_provider or settings.llm_provider
    is_byok_llm = (
        ai_config.llm_provider is not None
        or normalize_provider_id(effective_llm_provider) == "gemini"
    )
    if is_byok_llm and not ai_config.llm_api_key:
        detail = (
            "Please configure your Gemini API key in AI setup before improving transcripts."
            if normalize_provider_id(effective_llm_provider) == "gemini"
            else "Please configure your AI feedback API key in AI setup before improving transcripts."
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=detail,
        )

    transcript = transcript_service.get_transcript(user, session_id)
    if (
        transcript.transcription_status != "completed"
        or not transcript.original_text
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Completed original transcript is required before improvement.",
        )

    try:
        if any(
            v is not None
            for v in (
                ai_config.llm_api_key if is_byok_llm else None,
                ai_config.llm_provider,
                ai_config.llm_model,
                ai_config.llm_base_url,
            )
        ):
            generated = generate_transcript_improvement(
                original_text=transcript.original_text,
                preferences=payload.improvement_preferences,
                settings=settings,
                api_key_override=ai_config.llm_api_key if is_byok_llm else None,
                provider_override=ai_config.llm_provider,
                model_override=ai_config.llm_model,
                base_url_override=ai_config.llm_base_url,
            )
        else:
            generated = generate_transcript_improvement(
                original_text=transcript.original_text,
                preferences=payload.improvement_preferences,
                settings=settings,
            )
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except LLMExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    saved_prefs = dict(payload.improvement_preferences or {})
    if generated.feedback is not None:
        saved_prefs["feedback"] = {
            "could_be_improved": generated.feedback.could_be_improved,
            "what_improved": generated.feedback.what_improved,
        }

    return transcript_service.create_transcript_improvement(
        user=user,
        speaking_session_id=session_id,
        payload=TranscriptImprovementCreate(
            improved_text=generated.improved_text,
            improvement_preferences=saved_prefs,
            status="completed",
            provider=generated.provider,
            model=generated.model,
            prompt_version=generated.prompt_version,
            is_selected=payload.is_selected,
        ),
        settings=settings,
    )


@router.post(
    "/speaking-sessions/{session_id}/analysis",
    response_model=SpeechFeedbackResponse,
    status_code=status.HTTP_200_OK,
    summary="Compute and save deterministic speech analysis from original transcript",
)
def analyze_speaking_session(
    session_id: UUID,
    payload: SpeechAnalysisRequest | None = None,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> SpeechFeedbackResponse:
    return speech_analysis_service.analyze_speaking_session(
        user=user,
        speaking_session_id=session_id,
        payload=payload or SpeechAnalysisRequest(),
        settings=settings,
    )


@router.get(
    "/speaking-sessions/{session_id}/analysis",
    response_model=SpeechFeedbackResponse,
    status_code=status.HTTP_200_OK,
    summary="Get deterministic speech analysis for a speaking session",
)
def get_speech_analysis(
    session_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> SpeechFeedbackResponse:
    return speech_analysis_service.get_speech_analysis(user, session_id)

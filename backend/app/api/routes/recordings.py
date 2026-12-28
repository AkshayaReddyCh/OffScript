from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    Response,
    UploadFile,
    status,
)

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.supabase import AuthenticatedUser
from app.schemas.recording import (
    RecordingResponse,
    RecordingSignedUrlResponse,
    RecordingUploadResult,
)
from app.services import recordings as recording_service

router = APIRouter(
    prefix="/api/v1/speaking-sessions/{session_id}/recording",
    tags=["Recordings"],
)


@router.post(
    "",
    response_model=RecordingUploadResult,
    status_code=status.HTTP_201_CREATED,
    summary="Upload audio recording for a speaking session",
)
async def upload_recording(
    session_id: UUID,
    file: UploadFile = File(...),
    duration_seconds: int = Form(default=0, ge=0),
    retain_recording: bool = Form(default=False),
    consented: bool = Form(default=False),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> RecordingUploadResult:
    file_bytes = await file.read()
    return recording_service.upload_recording(
        user=user,
        speaking_session_id=session_id,
        file_bytes=file_bytes,
        content_type=file.content_type,
        duration_seconds=duration_seconds,
        retain_recording=retain_recording,
        consented=consented,
        settings=settings,
    )


@router.get(
    "",
    response_model=RecordingResponse,
    status_code=status.HTTP_200_OK,
    summary="Get retained recording metadata",
)
def get_recording(
    session_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> RecordingResponse:
    return recording_service.get_recording(user, session_id)


@router.get(
    "/url",
    response_model=RecordingSignedUrlResponse,
    status_code=status.HTTP_200_OK,
    summary="Get short-lived signed playback URL for retained recording",
)
def get_recording_url(
    session_id: UUID,
    expires_in: int = Query(default=300, ge=60, le=3600),
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> RecordingSignedUrlResponse:
    return recording_service.create_recording_signed_url(
        user=user,
        speaking_session_id=session_id,
        settings=settings,
        expires_in=expires_in,
    )


@router.get(
    "/stream",
    status_code=status.HTTP_200_OK,
    summary="Stream retained recording audio with authenticated ownership check",
)
def stream_recording(
    session_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> Response:
    audio_bytes, mime_type = recording_service.download_recording_bytes(
        user=user,
        speaking_session_id=session_id,
        settings=settings,
    )
    return Response(
        content=audio_bytes,
        media_type=mime_type,
        headers={
            "Content-Disposition": "inline",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete retained recording from Storage and database",
)
def delete_recording(
    session_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> None:
    recording_service.delete_recording(user, session_id, settings)

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel

from app.api.dependencies import get_current_user, get_optional_gemini_api_key
from app.core.config import Settings, get_settings
from app.core.supabase import AuthenticatedUser
from app.providers.llm import validate_gemini_api_key

router = APIRouter(prefix="/api/v1/gemini", tags=["Gemini BYOK"])


class GeminiValidationResponse(BaseModel):
    valid: bool
    message: str


@router.post(
    "/validate",
    response_model=GeminiValidationResponse,
    status_code=status.HTTP_200_OK,
    summary="Validate a user-supplied Gemini API key",
)
def validate_user_gemini_key(
    _user: AuthenticatedUser = Depends(get_current_user),
    api_key: str | None = Depends(get_optional_gemini_api_key),
    settings: Settings = Depends(get_settings),
) -> GeminiValidationResponse:
    if not api_key:
        return GeminiValidationResponse(
            valid=False,
            message="Please enter a Gemini API key.",
        )
    valid, message = validate_gemini_api_key(api_key, settings)
    return GeminiValidationResponse(valid=valid, message=message)

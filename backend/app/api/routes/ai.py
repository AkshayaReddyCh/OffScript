from fastapi import APIRouter, Depends, Header, status
from pydantic import BaseModel, Field

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.supabase import AuthenticatedUser
from app.providers.llm import validate_provider_api_key
from app.providers.registry import Capability, PROVIDERS

router = APIRouter(prefix="/api/v1/ai", tags=["AI Providers"])


class ProviderInfo(BaseModel):
    id: str
    label: str
    supports_stt: bool
    supports_llm: bool
    default_stt_model: str | None
    default_llm_model: str | None
    stt_models: list[str]
    llm_models: list[str]
    allows_custom_base_url: bool
    key_placeholder: str
    docs_url: str


class ProviderCatalogResponse(BaseModel):
    providers: list[ProviderInfo]


class AIKeyValidationRequest(BaseModel):
    capability: Capability = Field(default="llm")
    provider: str = Field(min_length=1, max_length=64)
    model: str | None = Field(default=None, max_length=128)
    base_url: str | None = Field(default=None, max_length=256)


class AIKeyValidationResponse(BaseModel):
    valid: bool
    message: str
    provider: str
    model: str


@router.get(
    "/providers",
    response_model=ProviderCatalogResponse,
    status_code=status.HTTP_200_OK,
    summary="List supported AI providers and their capabilities",
)
def list_ai_providers() -> ProviderCatalogResponse:
    return ProviderCatalogResponse(
        providers=[
            ProviderInfo(
                id=spec.id,
                label=spec.label,
                supports_stt=spec.supports_stt,
                supports_llm=spec.supports_llm,
                default_stt_model=spec.default_stt_model,
                default_llm_model=spec.default_llm_model,
                stt_models=list(spec.stt_models),
                llm_models=list(spec.llm_models),
                allows_custom_base_url=spec.allows_custom_base_url,
                key_placeholder=spec.key_placeholder,
                docs_url=spec.docs_url,
            )
            for spec in PROVIDERS.values()
        ]
    )


@router.post(
    "/validate",
    response_model=AIKeyValidationResponse,
    status_code=status.HTTP_200_OK,
    summary="Validate an API key and model against a selected AI provider",
)
def validate_ai_provider_key(
    payload: AIKeyValidationRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    x_ai_api_key: str | None = Header(default=None, alias="X-AI-Api-Key"),
    x_gemini_api_key: str | None = Header(default=None, alias="X-Gemini-Api-Key"),
    settings: Settings = Depends(get_settings),
) -> AIKeyValidationResponse:
    api_key = (x_ai_api_key or "").strip() or (x_gemini_api_key or "").strip()
    valid, message = validate_provider_api_key(
        provider=payload.provider,
        capability=payload.capability,
        api_key=api_key,
        model=payload.model,
        base_url=payload.base_url,
        settings=settings,
    )
    return AIKeyValidationResponse(
        valid=valid,
        message=message,
        provider=payload.provider,
        model=(payload.model or "").strip(),
    )

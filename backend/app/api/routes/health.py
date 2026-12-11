from fastapi import APIRouter, status
from pydantic import BaseModel

from app.core.config import get_settings

router = APIRouter(tags=["System"])


class RootResponse(BaseModel):
    status: str
    service: str
    version: str
    docs: str


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


@router.get(
    "/",
    response_model=RootResponse,
    status_code=status.HTTP_200_OK,
    summary="API root",
)
def read_root() -> RootResponse:
    settings = get_settings()
    return RootResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        docs="/docs",
    )


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Health check",
)
def health_check() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="healthy",
        service=settings.app_name,
        version=settings.app_version,
    )

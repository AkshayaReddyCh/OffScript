import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes.ai import router as ai_router
from app.api.routes.analysis import router as analysis_router
from app.api.routes.gemini import router as gemini_router
from app.api.routes.health import router as health_router
from app.api.routes.progress import router as progress_router
from app.api.routes.recordings import router as recordings_router
from app.api.routes.research_sessions import router as research_sessions_router
from app.api.routes.speaking_sessions import router as speaking_sessions_router
from app.api.routes.transcripts import router as transcripts_router
from app.core.config import get_settings
from app.core.logging import setup_logging

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    setup_logging(settings.log_level)

    application = FastAPI(
        title=settings.app_name,
        description=settings.app_description,
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        _request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"status": "error", "detail": exc.detail},
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request,
        _exc: Exception,
    ) -> JSONResponse:
        logger.exception(
            "Unhandled error processing %s %s",
            request.method,
            request.url.path,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "status": "error",
                "detail": "An internal server error occurred.",
            },
        )

    application.include_router(health_router)
    application.include_router(research_sessions_router)
    application.include_router(speaking_sessions_router)
    application.include_router(recordings_router)
    application.include_router(transcripts_router)
    application.include_router(analysis_router)
    application.include_router(progress_router)
    application.include_router(ai_router)
    application.include_router(gemini_router)
    logger.info("%s v%s initialized", settings.app_name, settings.app_version)
    return application


app = create_app()

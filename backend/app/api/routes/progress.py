from fastapi import APIRouter, Depends, status

from app.api.dependencies import get_current_user
from app.core.supabase import AuthenticatedUser
from app.schemas.progress import ProgressSummaryResponse
from app.services import progress as progress_service

router = APIRouter(
    prefix="/api/v1/progress",
    tags=["Progress"],
)


@router.get(
    "/summary",
    response_model=ProgressSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get aggregated speaking progress, streaks, heatmap, and metrics",
)
def get_progress_summary(
    user: AuthenticatedUser = Depends(get_current_user),
) -> ProgressSummaryResponse:
    return progress_service.get_progress_summary(user)

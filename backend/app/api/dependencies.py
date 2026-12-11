from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.supabase import AuthenticatedUser, verify_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """Extract and verify the Bearer access token from the Authorization header."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return verify_access_token(credentials.credentials.strip(), settings)


def get_optional_gemini_api_key(
    x_gemini_api_key: str | None = Header(default=None, alias="X-Gemini-Api-Key"),
) -> str | None:
    """Read user-supplied Gemini API key from request header without logging it."""
    if x_gemini_api_key is None:
        return None
    cleaned = x_gemini_api_key.strip()
    return cleaned or None


def require_gemini_api_key(
    api_key: str | None = Depends(get_optional_gemini_api_key),
) -> str:
    """Require a non-empty user-supplied Gemini API key from X-Gemini-Api-Key."""
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Please configure your Gemini API key before continuing.",
        )
    return api_key

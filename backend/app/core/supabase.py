"""Supabase client factories and JWT verification.

Client access rules:
- `create_supabase_client` / `verify_access_token`: User-scoped access using
  the anon key + verified user JWT. Used for all authentication and ordinary
  user-scoped reads/writes.
- `create_privileged_supabase_client`: Server-only privileged client using
  `SUPABASE_SERVICE_ROLE_KEY`. Allowed ONLY in:
  - `app.services.transcripts`
  - `app.services.recordings`
  - `app.services.speech_feedback`
  - `app.workers.tasks`
  Never expose this client or its key to the frontend or logs.
"""

from dataclasses import dataclass
import logging
from uuid import UUID

from fastapi import HTTPException, status
from supabase import Client, ClientOptions, create_client
from supabase_auth.errors import AuthError

from app.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Authenticated Supabase user bound to a request-scoped client."""

    id: UUID
    client: Client


def create_supabase_client(
    settings: Settings,
    access_token: str | None = None,
) -> Client:
    """Create a stateless user-scoped Supabase client without shared mutable state."""
    if not settings.supabase_url or not settings.supabase_anon_key:
        logger.error("Supabase configuration is missing.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured.",
        )

    headers: dict[str, str] = {}
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"

    options = ClientOptions(
        auto_refresh_token=False,
        persist_session=False,
        headers=headers,
    )
    return create_client(
        settings.supabase_url,
        settings.supabase_anon_key,
        options=options,
    )


def create_privileged_supabase_client(settings: Settings) -> Client:
    """Create an explicit server-only privileged client for scoped RPC & storage writes."""
    if not settings.supabase_url or not settings.supabase_service_role_key:
        logger.error("Supabase privileged write configuration is missing.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Privileged database write service is not configured.",
        )

    options = ClientOptions(
        auto_refresh_token=False,
        persist_session=False,
    )
    return create_client(
        settings.supabase_url,
        settings.supabase_service_role_key,
        options=options,
    )


def verify_access_token(
    access_token: str,
    settings: Settings,
) -> AuthenticatedUser:
    """Verify a Supabase JWT via Supabase Auth and return a user-scoped client."""
    auth_client = create_supabase_client(settings)

    try:
        user_response = auth_client.auth.get_user(jwt=access_token)
    except AuthError as exc:
        logger.info("Supabase token verification rejected: %s", exc.message)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except Exception as exc:
        logger.warning("Unexpected error verifying Supabase token.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if user_response is None or user_response.user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = UUID(user_response.user.id)
    except ValueError as exc:
        logger.warning("Supabase Auth returned a non-UUID user id.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user_client = create_supabase_client(settings, access_token=access_token)
    return AuthenticatedUser(id=user_id, client=user_client)

"""Temporary live integration test script for Research Session & Notes APIs.

Run from `backend/` with:
    .\\.venv\\Scripts\\python.exe test_research_integration.py
"""

from getpass import getpass
import json
import os
from pathlib import Path
import sys

import httpx
from supabase import ClientOptions, create_client

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings


def print_step(label: str, response: httpx.Response) -> dict:
    print(f"\n=== {label} ===")
    print(f"Status: {response.status_code}")
    try:
        body = response.json()
        print("Body:", json.dumps(body, indent=2))
        return body
    except ValueError:
        print("Body:", response.text)
        return {}


def main() -> int:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_anon_key:
        print(
            "Error: SUPABASE_URL and SUPABASE_ANON_KEY must be set in backend/.env or environment."
        )
        return 1

    api_base_url = os.getenv("OFFSCRIPT_API_URL", "http://127.0.0.1:8000").rstrip(
        "/"
    )
    email = input("Supabase user email: ").strip()
    password = getpass("Supabase user password: ")

    if not email or not password:
        print("Error: Email and password are required.")
        return 1

    supabase = create_client(
        settings.supabase_url,
        settings.supabase_anon_key,
        options=ClientOptions(auto_refresh_token=False, persist_session=False),
    )

    auth_response = supabase.auth.sign_in_with_password(
        {"email": email, "password": password}
    )
    if not auth_response.session or not auth_response.session.access_token:
        print("Error: Authentication failed; no session returned.")
        return 1

    access_token = auth_response.session.access_token
    print("Authenticated with Supabase successfully.")

    headers = {"Authorization": f"Bearer {access_token}"}

    with httpx.Client(
        base_url=api_base_url,
        headers=headers,
        timeout=15.0,
    ) as client:
        # 1. POST /api/v1/research-sessions
        create_res = client.post(
            "/api/v1/research-sessions",
            json={
                "topic": "Deep Research Integration Test",
                "category_id": "general",
                "research_duration_minutes": 10,
            },
        )
        created = print_step("1. POST /api/v1/research-sessions", create_res)
        create_res.raise_for_status()
        session_id = created["id"]

        # 2. GET /api/v1/research-sessions/{session_id}
        get_res = client.get(f"/api/v1/research-sessions/{session_id}")
        print_step(f"2. GET /api/v1/research-sessions/{session_id}", get_res)
        get_res.raise_for_status()

        # 3. PUT /api/v1/research-sessions/{session_id}/notes (initial)
        put1_res = client.put(
            f"/api/v1/research-sessions/{session_id}/notes",
            json={"content": "First version of integration test notes."},
        )
        print_step(
            f"3. PUT /api/v1/research-sessions/{session_id}/notes (v1)",
            put1_res,
        )
        put1_res.raise_for_status()

        # 4. PUT /api/v1/research-sessions/{session_id}/notes (updated)
        updated_content = "Updated version of integration test notes."
        put2_res = client.put(
            f"/api/v1/research-sessions/{session_id}/notes",
            json={"content": updated_content},
        )
        print_step(
            f"4. PUT /api/v1/research-sessions/{session_id}/notes (v2)",
            put2_res,
        )
        put2_res.raise_for_status()

        # 5. GET /api/v1/research-sessions/{session_id}/notes
        get_notes_res = client.get(
            f"/api/v1/research-sessions/{session_id}/notes"
        )
        notes_body = print_step(
            f"5. GET /api/v1/research-sessions/{session_id}/notes",
            get_notes_res,
        )
        get_notes_res.raise_for_status()

        assert notes_body.get("content") == updated_content, (
            f"Expected updated content {updated_content!r}, "
            f"got {notes_body.get('content')!r}"
        )

    print("\nAll 5 integration checks succeeded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

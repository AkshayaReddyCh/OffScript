import getpass
import httpx
from supabase import create_client
from app.core.config import get_settings

settings = get_settings()

email = input("Test account email: ")
password = getpass.getpass("Test account password: ")

supabase = create_client(
    settings.supabase_url,
    settings.supabase_anon_key
)

auth = supabase.auth.sign_in_with_password({
    "email": email,
    "password": password
})

if not auth.session:
    raise RuntimeError("Login failed: no session returned.")

token = auth.session.access_token
print("\nSupabase authentication successful.")

headers = {"Authorization": f"Bearer {token}"}

payload = {
    "mode": "off_the_cuff",
    "topic": "Integration testing",
    "planned_duration_minutes": 3
}

with httpx.Client(
    base_url="http://127.0.0.1:8000",
    headers=headers,
    timeout=20
) as client:

    created = client.post(
        "/api/v1/speaking-sessions",
        json=payload
    )

    print("\nCreate session:", created.status_code)
    print(created.text)

    if created.status_code in (200, 201):
        session_id = created.json()["id"]

        retrieved = client.get(
            f"/api/v1/speaking-sessions/{session_id}"
        )

        print("\nRetrieve session:", retrieved.status_code)
        print(retrieved.text)

    listing = client.get("/api/v1/speaking-sessions")
    print("\nList sessions:", listing.status_code)
    print(listing.text)


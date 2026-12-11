import getpass
import httpx
from supabase import create_client
from app.core.config import get_settings

s = get_settings()
email = input("Test account email: ")
password = getpass.getpass("Password: ")

sb = create_client(s.supabase_url, s.supabase_anon_key)
auth = sb.auth.sign_in_with_password({"email": email, "password": password})

session_id = "869c42dd-523b-4581-930c-aaf4edb88f57"

r = httpx.patch(
    f"http://127.0.0.1:8000/api/v1/speaking-sessions/{session_id}",
    headers={"Authorization": f"Bearer {auth.session.access_token}"},
    json={"status": "cancelled", "actual_duration_seconds": 0}
)

print("Cleanup status:", r.status_code)
print(r.text)

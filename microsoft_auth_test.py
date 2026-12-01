import msal

from config import MICROSOFT_CLIENT_ID


AUTHORITY = "https://login.microsoftonline.com/consumers"

SCOPES = [
    "XboxLive.signin"
]


print("=" * 55)
print("MICROSOFT AUTH TEST")
print("=" * 55)

app = msal.PublicClientApplication(
    client_id=MICROSOFT_CLIENT_ID,
    authority=AUTHORITY
)

flow = app.initiate_device_flow(
    scopes=SCOPES
)

if "user_code" not in flow:
    print("Could not start device flow.")
    print(flow)
    raise SystemExit(1)

print()
print(flow["message"])
print()
print("Waiting for Microsoft login...")

result = app.acquire_token_by_device_flow(flow)

print()

if "access_token" in result:
    print("Microsoft authentication: SUCCESS")
    print("Access token received:     YES")
    print("Token intentionally hidden.")
else:
    print("Microsoft authentication: FAILED")
    print("Error:", result.get("error"))
    print(
        "Description:",
        result.get("error_description")
    )
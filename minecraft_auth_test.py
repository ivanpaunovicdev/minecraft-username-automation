import requests
import msal

from config import MICROSOFT_CLIENT_ID


AUTHORITY = "https://login.microsoftonline.com/consumers"
SCOPES = ["XboxLive.signin"]

XBL_URL = "https://user.auth.xboxlive.com/user/authenticate"
XSTS_URL = "https://xsts.auth.xboxlive.com/xsts/authorize"
MC_LOGIN_URL = (
    "https://api.minecraftservices.com/"
    "authentication/login_with_xbox"
)


def stop(message, response=None):
    print()
    print("[FAILED]", message)

    if response is not None:
        print("HTTP:", response.status_code)

        try:
            data = response.json()

            # Never dump token-bearing successful responses.
            safe = {
                key: value
                for key, value in data.items()
                if key not in {"Token", "access_token"}
            }

            print("Response:", safe)

        except Exception:
            print("Response body omitted.")

    raise SystemExit(1)


print("=" * 60)
print("MINECRAFT AUTH CHAIN TEST")
print("=" * 60)

# --------------------------------------------------
# 1. Microsoft OAuth
# --------------------------------------------------

print("[1/4] Microsoft authentication")

app = msal.PublicClientApplication(
    client_id=MICROSOFT_CLIENT_ID,
    authority=AUTHORITY
)

flow = app.initiate_device_flow(scopes=SCOPES)

if "user_code" not in flow:
    stop("Could not start Microsoft device flow.")

print(flow["message"])

result = app.acquire_token_by_device_flow(flow)

microsoft_token = result.get("access_token")

if not microsoft_token:
    print("Error:", result.get("error"))
    print("Description:", result.get("error_description"))
    stop("Microsoft authentication failed.")

print("      SUCCESS")


# --------------------------------------------------
# 2. Xbox Live user authentication
# --------------------------------------------------

print("[2/4] Xbox Live authentication")

xbl_response = requests.post(
    XBL_URL,
    json={
        "Properties": {
            "AuthMethod": "RPS",
            "SiteName": "user.auth.xboxlive.com",
            "RpsTicket": f"d={microsoft_token}"
        },
        "RelyingParty": "http://auth.xboxlive.com",
        "TokenType": "JWT"
    },
    headers={
        "Content-Type": "application/json",
        "Accept": "application/json"
    },
    timeout=15
)

if xbl_response.status_code != 200:
    stop("Xbox Live authentication failed.", xbl_response)

xbl_data = xbl_response.json()

xbl_token = xbl_data.get("Token")

try:
    user_hash = xbl_data["DisplayClaims"]["xui"][0]["uhs"]
except (KeyError, IndexError, TypeError):
    stop("Xbox response did not contain a user hash.")

if not xbl_token:
    stop("Xbox response did not contain a token.")

print("      SUCCESS")


# --------------------------------------------------
# 3. XSTS
# --------------------------------------------------

print("[3/4] XSTS authentication")

xsts_response = requests.post(
    XSTS_URL,
    json={
        "Properties": {
            "SandboxId": "RETAIL",
            "UserTokens": [xbl_token]
        },
        "RelyingParty": "rp://api.minecraftservices.com/",
        "TokenType": "JWT"
    },
    headers={
        "Content-Type": "application/json",
        "Accept": "application/json"
    },
    timeout=15
)

if xsts_response.status_code != 200:
    stop("XSTS authentication failed.", xsts_response)

xsts_data = xsts_response.json()
xsts_token = xsts_data.get("Token")

if not xsts_token:
    stop("XSTS response did not contain a token.")

print("      SUCCESS")


# --------------------------------------------------
# 4. Minecraft Services
# --------------------------------------------------

print("[4/4] Minecraft Services authentication")

identity_token = (
    f"XBL3.0 x={user_hash};{xsts_token}"
)

mc_response = requests.post(
    MC_LOGIN_URL,
    json={
        "identityToken": identity_token,
        "ensureLegacyEnabled": True
    },
    headers={
        "Content-Type": "application/json",
        "Accept": "application/json"
    },
    timeout=15
)

if mc_response.status_code != 200:
    stop(
        "Minecraft Services authentication failed.",
        mc_response
    )

mc_data = mc_response.json()
minecraft_token = mc_data.get("access_token")

if not minecraft_token:
    stop(
        "Minecraft Services returned no access token."
    )

print("      SUCCESS")

print()
print("=" * 60)
print("AUTH CHAIN COMPLETE")
print("=" * 60)
print("Microsoft token:  OK")
print("Xbox token:       OK")
print("XSTS token:       OK")
print("Minecraft token:  OK")
print()
print("All tokens intentionally hidden.")
print("No Java profile request was sent.")
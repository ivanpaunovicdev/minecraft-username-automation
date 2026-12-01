from enum import Enum

import requests
import time

from logger import log
from auth_cache import get_microsoft_token
from config import REQUEST_TIMEOUT


XBL_URL = "https://user.auth.xboxlive.com/user/authenticate"
XSTS_URL = "https://xsts.auth.xboxlive.com/xsts/authorize"
MC_LOGIN_URL = (
    "https://api.minecraftservices.com/"
    "authentication/login_with_xbox"
)


# Fields that must never be written to logs.
SENSITIVE_FIELDS = {
    "Token",
    "access_token",
    "refresh_token",
    "identityToken",
    "identity_token",
}


class AuthStatus(Enum):
    READY = "READY"
    APPROVAL_PENDING = "APPROVAL_PENDING"
    AUTH_FAILED = "AUTH_FAILED"


def auth_result(status, session=None, reason=None):
    return {
        "status": status,
        "session": session,
        "reason": reason,
    }


def auth_failed(reason):
    return auth_result(
        AuthStatus.AUTH_FAILED,
        reason=reason
    )


def fail(stage, response=None):
    log(f"[FAIL] {stage}")

    if response is not None:
        log(f"[FAIL] HTTP {response.status_code}")

        try:
            data = response.json()

            # Never log token-bearing fields.
            safe_data = {
                key: value
                for key, value in data.items()
                if key not in SENSITIVE_FIELDS
            }

            if safe_data:
                log(f"[FAIL] Response: {safe_data}")

        except Exception:
            # Do not dump raw response text because it could
            # theoretically contain sensitive information.
            pass


def build_session():
    print("=" * 60)
    print("PROFILEDROP - PRE-AUTH")
    print("=" * 60)

    total_start = time.perf_counter()

    # ------------------------------------------------
    # 1. Microsoft
    # ------------------------------------------------

    start = time.perf_counter()

    try:
        microsoft_token = get_microsoft_token()

    except Exception as exc:
        log(f"[FAIL] Microsoft authentication: {exc}")

        return auth_failed(
            "Microsoft authentication failed"
        )

    if not microsoft_token:
        log("[FAIL] Microsoft access token missing.")

        return auth_failed(
            "Microsoft access token missing"
        )

    elapsed = (
        time.perf_counter() - start
    ) * 1000

    log(
        f"[PASS] Microsoft authentication "
        f"({elapsed:.2f} ms)"
    )

    # ------------------------------------------------
    # 2. Xbox Live
    # ------------------------------------------------

    start = time.perf_counter()

    try:
        response = requests.post(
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
            timeout=REQUEST_TIMEOUT
        )

    except requests.RequestException as exc:
        log(
            f"[FAIL] Xbox Live network error: {exc}"
        )

        return auth_failed(
            "Xbox Live network error"
        )

    if response.status_code != 200:
        fail(
            "Xbox Live authentication",
            response
        )

        return auth_failed(
            f"Xbox Live authentication failed "
            f"(HTTP {response.status_code})"
        )

    try:
        data = response.json()

    except ValueError:
        log(
            "[FAIL] Xbox Live returned invalid JSON."
        )

        return auth_failed(
            "Xbox Live returned invalid JSON"
        )

    xbl_token = data.get("Token")

    try:
        user_hash = (
            data["DisplayClaims"]["xui"][0]["uhs"]
        )

    except (KeyError, IndexError, TypeError):
        log("[FAIL] Xbox user hash missing.")

        return auth_failed(
            "Xbox user hash missing"
        )

    if not xbl_token:
        log("[FAIL] Xbox token missing.")

        return auth_failed(
            "Xbox token missing"
        )

    elapsed = (
        time.perf_counter() - start
    ) * 1000

    log(
        f"[PASS] Xbox Live authentication "
        f"({elapsed:.2f} ms)"
    )

    # ------------------------------------------------
    # 3. XSTS
    # ------------------------------------------------

    start = time.perf_counter()

    try:
        response = requests.post(
            XSTS_URL,
            json={
                "Properties": {
                    "SandboxId": "RETAIL",
                    "UserTokens": [xbl_token]
                },
                "RelyingParty":
                    "rp://api.minecraftservices.com/",
                "TokenType": "JWT"
            },
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json"
            },
            timeout=REQUEST_TIMEOUT
        )

    except requests.RequestException as exc:
        log(
            f"[FAIL] XSTS network error: {exc}"
        )

        return auth_failed(
            "XSTS network error"
        )

    if response.status_code != 200:
        fail(
            "XSTS authentication",
            response
        )

        return auth_failed(
            f"XSTS authentication failed "
            f"(HTTP {response.status_code})"
        )

    try:
        xsts_data = response.json()

    except ValueError:
        log(
            "[FAIL] XSTS returned invalid JSON."
        )

        return auth_failed(
            "XSTS returned invalid JSON"
        )

    xsts_token = xsts_data.get("Token")

    if not xsts_token:
        log("[FAIL] XSTS token missing.")

        return auth_failed(
            "XSTS token missing"
        )

    elapsed = (
        time.perf_counter() - start
    ) * 1000

    log(
        f"[PASS] XSTS authentication "
        f"({elapsed:.2f} ms)"
    )

    # ------------------------------------------------
    # 4. Minecraft Services
    # ------------------------------------------------

    start = time.perf_counter()

    identity_token = (
        f"XBL3.0 x={user_hash};{xsts_token}"
    )

    try:
        response = requests.post(
            MC_LOGIN_URL,
            json={
                "identityToken": identity_token,
                "ensureLegacyEnabled": True
            },
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json"
            },
            timeout=REQUEST_TIMEOUT
        )

    except requests.RequestException as exc:
        log(
            f"[FAIL] Minecraft Services "
            f"network error: {exc}"
        )

        return auth_failed(
            "Minecraft Services network error"
        )

    # Expected while the Azure AppID is waiting for
    # Minecraft/Mojang approval.
    if response.status_code == 403:

        try:
            error = response.json().get(
                "errorMessage",
                ""
            )

        except Exception:
            error = ""

        if "Invalid app registration" in error:
            log(
                "[WAIT] Minecraft Services: "
                "AppID approval pending"
            )

            log(
                "[LOCK] Live claim disabled."
            )

            return auth_result(
                AuthStatus.APPROVAL_PENDING,
                reason=(
                    "Minecraft AppID approval pending"
                )
            )

    if response.status_code != 200:
        fail(
            "Minecraft Services authentication",
            response
        )

        return auth_failed(
            f"Minecraft Services authentication "
            f"failed (HTTP {response.status_code})"
        )

    try:
        mc_data = response.json()

    except ValueError:
        log(
            "[FAIL] Minecraft Services "
            "returned invalid JSON."
        )

        return auth_failed(
            "Minecraft Services returned invalid JSON"
        )

    minecraft_token = mc_data.get(
        "access_token"
    )

    if not minecraft_token:
        log(
            "[FAIL] Minecraft access token missing."
        )

        return auth_failed(
            "Minecraft access token missing"
        )

    elapsed = (
        time.perf_counter() - start
    ) * 1000

    log(
        f"[PASS] Minecraft Services "
        f"({elapsed:.2f} ms)"
    )

    total_elapsed = (
        time.perf_counter() - total_start
    ) * 1000

    print("-" * 60)

    log(
        f"[READY] Minecraft session prepared "
        f"in {total_elapsed:.2f} ms"
    )

    log(
        "[READY] Authentication tokens are hidden."
    )

    print("-" * 60)

    # Tokens are returned internally only.
    # They are never printed or logged.
    return auth_result(
        AuthStatus.READY,
        session={
            "minecraft_token": minecraft_token,
            "user_hash": user_hash
        }
    )


if __name__ == "__main__":
    result = build_session()

    print()

    if result["status"] == AuthStatus.READY:
        log("SESSION STATUS: READY")

    elif (
        result["status"]
        == AuthStatus.APPROVAL_PENDING
    ):
        log(
            "SESSION STATUS: "
            "APPROVAL PENDING"
        )

    else:
        log(
            "SESSION STATUS: "
            f"AUTH FAILED - {result.get('reason')}"
        )
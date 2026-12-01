import requests

from preauth import build_session, AuthStatus
from config import REQUEST_TIMEOUT
from logger import log


PROFILE_URL = (
    "https://api.minecraftservices.com/"
    "minecraft/profile"
)


def get_profile_state(session):
    minecraft_token = session.get("minecraft_token")

    if not minecraft_token:
        log("[FAIL] Minecraft token missing.")

        return {
            "status": "ERROR",
            "profile": None,
        }

    try:
        response = requests.get(
            PROFILE_URL,
            headers={
                "Authorization": (
                    f"Bearer {minecraft_token}"
                ),
                "Accept": "application/json",
            },
            timeout=REQUEST_TIMEOUT,
        )

    except requests.RequestException as exc:
        log(
            "[WARN] Transient profile network error: "
            f"{exc}"
        )

        return {
            "status": "TRANSIENT_ERROR",
            "profile": None,
        }

    # ------------------------------------------------
    # NO JAVA PROFILE
    # ------------------------------------------------

    if response.status_code == 404:
        log(
            "[PASS] No existing Java profile detected."
        )

        log(
            "[INFO] Minecraft Services returned "
            "HTTP 404 NOT_FOUND."
        )

        log(
            "[INFO] Account is currently without "
            "an activated Java profile."
        )

        return {
            "status": "NO_PROFILE",
            "profile": None,
        }

    # ------------------------------------------------
    # AUTH ERROR
    # ------------------------------------------------

    if response.status_code == 401:
        log(
            "[FAIL] Profile request returned "
            "HTTP 401 Unauthorized."
        )

        return {
            "status": "AUTH_ERROR",
            "profile": None,
        }

    # ------------------------------------------------
    # TRANSIENT SERVER ERROR
    # ------------------------------------------------

    if 500 <= response.status_code <= 599:
        log(
            "[WARN] Profile request returned "
            f"transient HTTP {response.status_code}."
        )

        return {
            "status": "TRANSIENT_ERROR",
            "profile": None,
        }

    # ------------------------------------------------
    # OTHER ERRORS
    # ------------------------------------------------

    if response.status_code != 200:
        log(
            "[FAIL] Profile request returned "
            f"HTTP {response.status_code}"
        )

        try:
            data = response.json()

        except (ValueError, TypeError):
            data = None

        if isinstance(data, dict):
            error = data.get("error")
            error_message = data.get(
                "errorMessage"
            )

            if error:
                log(
                    f"[INFO] Error type: {error}"
                )

            if error_message:
                log(
                    f"[INFO] Error message: "
                    f"{error_message}"
                )

        return {
            "status": "ERROR",
            "profile": None,
        }

    # ------------------------------------------------
    # EXISTING JAVA PROFILE
    # ------------------------------------------------

    try:
        data = response.json()

    except (ValueError, TypeError):
        log(
            "[FAIL] Profile endpoint returned "
            "invalid JSON."
        )

        return {
            "status": "ERROR",
            "profile": None,
        }

    if not isinstance(data, dict):
        log(
            "[FAIL] Profile endpoint returned "
            "unexpected JSON structure."
        )

        return {
            "status": "ERROR",
            "profile": None,
        }

    profile_id = data.get("id")
    profile_name = data.get("name")

    if not profile_id:
        log(
            "[FAIL] Java profile UUID missing."
        )

        return {
            "status": "ERROR",
            "profile": None,
        }

    if not profile_name:
        log(
            "[FAIL] Java profile name missing."
        )

        return {
            "status": "ERROR",
            "profile": None,
        }

    log(
        "[PASS] Existing Java profile detected."
    )

    log(
        f"[INFO] Current username: "
        f"{profile_name}"
    )

    log(
        f"[INFO] Profile UUID: "
        f"{profile_id}"
    )

    return {
        "status": "EXISTING_PROFILE",
        "profile": {
            "id": profile_id,
            "name": profile_name,
        },
    }


def main():
    print("=" * 64)
    print("PROFILEDROP - JAVA PROFILE STATE")
    print("=" * 64)
    print("READ ONLY - NO PROFILE CHANGES")
    print("=" * 64)

    auth_result = build_session()

    if (
        auth_result.get("status")
        != AuthStatus.READY
    ):
        log(
            "[FAIL] Minecraft authentication "
            "is not READY."
        )
        return

    session = auth_result.get("session")

    if not isinstance(session, dict):
        log(
            "[FAIL] Minecraft session missing."
        )
        return

    print()
    print("-" * 64)
    print("JAVA PROFILE")
    print("-" * 64)

    result = get_profile_state(session)

    print()
    print("=" * 64)

    if result["status"] == "NO_PROFILE":
        print("RESULT: NO JAVA PROFILE")
        print(
            "Account is ready for initial "
            "Java profile creation."
        )

    elif result["status"] == "EXISTING_PROFILE":
        print("RESULT: EXISTING JAVA PROFILE")

    elif result["status"] == "AUTH_ERROR":
        print("RESULT: AUTHENTICATION ERROR")

    elif result["status"] == "TRANSIENT_ERROR":
        print("RESULT: TRANSIENT PROFILE ERROR")

    else:
        print("RESULT: PROFILE STATE ERROR")

    print("=" * 64)

    print(
        "No profile-creation request was sent."
    )


if __name__ == "__main__":
    main()
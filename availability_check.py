import requests

from config import TARGET_NAME, REQUEST_TIMEOUT
from preauth import build_session, AuthStatus
from logger import log


AVAILABILITY_URL = (
    "https://api.minecraftservices.com/"
    "minecraft/profile/name/{username}/available"
)


def check_availability(
    session,
    username,
    *,
    http_get=None,
):
    minecraft_token = session.get(
        "minecraft_token"
    )

    if not minecraft_token:
        log("[FAIL] Minecraft token missing.")
        return None

    if http_get is None:
        http_get = requests.get

    url = AVAILABILITY_URL.format(
        username=username
    )

    try:
        response = http_get(
            url,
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
            "[WARN] Transient availability "
            "network error: "
            f"{exc}"
        )

        return "TRANSIENT_ERROR"

    log(
        f"[INFO] Availability HTTP status: "
        f"{response.status_code}"
    )

    if response.status_code == 401:
        log("[FAIL] Authentication rejected.")
        return "AUTH_ERROR"

    if response.status_code == 429:
        log(
            "[WARN] Availability endpoint "
            "rate limited."
        )
        return "RATE_LIMITED"

    # ------------------------------------------------
    # TRANSIENT SERVER FAILURE
    #
    # A 5xx response is treated as transient.
    #
    # IMPORTANT:
    # This function performs NO retry here.
    # The current E4 slot is consumed and the runner
    # may check again only on a later scheduled slot.
    # ------------------------------------------------

    if (
        500
        <= response.status_code
        <= 599
    ):
        log(
            "[WARN] Availability endpoint "
            "returned transient server error."
        )

        return "TRANSIENT_ERROR"

    if response.status_code != 200:
        log(
            "[FAIL] Unexpected availability "
            "response."
        )

        try:
            data = response.json()

        except (ValueError, TypeError):
            data = None

        if isinstance(data, dict):
            safe_data = {
                key: value
                for key, value in data.items()
                if key in {
                    "path",
                    "error",
                    "errorMessage",
                }
            }

            if safe_data:
                log(
                    f"[INFO] Response: "
                    f"{safe_data}"
                )

        return "ERROR"

    try:
        data = response.json()

    except (ValueError, TypeError):
        log(
            "[FAIL] Availability endpoint "
            "returned invalid JSON."
        )
        return "ERROR"

    if not isinstance(data, dict):
        log(
            "[FAIL] Availability endpoint "
            "returned unexpected JSON structure."
        )
        return "ERROR"

    status = data.get("status")

    if not status:
        log(
            "[FAIL] Availability status missing."
        )
        return "ERROR"

    log(
        f"[INFO] Minecraft availability status "
        f"for {username}: {status}"
    )

    return status


def main():
    print("=" * 64)
    print(
        "PROFILEDROP - NAME AVAILABILITY CHECK"
    )
    print("=" * 64)
    print(f"TARGET: {TARGET_NAME}")
    print(
        "READ ONLY - NO PROFILE CREATION"
    )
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
    print("AVAILABILITY")
    print("-" * 64)

    result = check_availability(
        session,
        TARGET_NAME,
    )

    print()
    print("=" * 64)

    if result == "AVAILABLE":
        print(
            f"RESULT: {TARGET_NAME} IS AVAILABLE"
        )

    elif result == "DUPLICATE":
        print(
            f"RESULT: {TARGET_NAME} "
            "IS CURRENTLY TAKEN"
        )

    elif result == "NOT_ALLOWED":
        print(
            f"RESULT: {TARGET_NAME} "
            "IS NOT ALLOWED"
        )

    elif result == "RATE_LIMITED":
        print("RESULT: RATE LIMITED")

    elif result == "AUTH_ERROR":
        print(
            "RESULT: AUTHENTICATION ERROR"
        )

    elif result == "TRANSIENT_ERROR":
        print(
            "RESULT: TRANSIENT AVAILABILITY ERROR"
        )

    else:
        print(
            "RESULT: AVAILABILITY CHECK FAILED"
        )

    print("=" * 64)
    print(
        "No Minecraft profile was created."
    )
    print(
        "No profile-creation request was sent."
    )


if __name__ == "__main__":
    main()
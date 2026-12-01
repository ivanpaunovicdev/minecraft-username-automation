import time

from config import TARGET_NAME, DRY_RUN
from logger import log


CREATE_PROFILE_URL = (
    "https://api.minecraftservices.com/"
    "minecraft/profile"
)


class ClaimStatus:
    DRY_RUN = "DRY_RUN"
    SUCCESS = "SUCCESS"
    DUPLICATE = "DUPLICATE"
    NOT_ALLOWED = "NOT_ALLOWED"
    NOT_ENTITLED = "NOT_ENTITLED"
    AUTH_ERROR = "AUTH_ERROR"
    RATE_LIMITED = "RATE_LIMITED"
    SERVER_ERROR = "SERVER_ERROR"
    TIMEOUT = "TIMEOUT"
    CONNECTION_ERROR = "CONNECTION_ERROR"
    AMBIGUOUS_TRANSPORT_ERROR = (
        "AMBIGUOUS_TRANSPORT_ERROR"
    )
    UNKNOWN_ERROR = "UNKNOWN_ERROR"


def build_claim_request(session, username):
    """
    Construct the request that would be used for initial
    Java profile creation.

    IMPORTANT:
    This function DOES NOT send anything.
    """

    minecraft_token = session.get("minecraft_token")

    if not minecraft_token:
        raise RuntimeError(
            "Minecraft token missing."
        )

    if not username:
        raise RuntimeError(
            "Target username missing."
        )

    if not 3 <= len(username) <= 16:
        raise RuntimeError(
            "Target username length invalid."
        )

    if not all(
        char.isalnum() or char == "_"
        for char in username
    ):
        raise RuntimeError(
            "Target username contains "
            "invalid characters."
        )

    return {
        "method": "POST",
        "url": CREATE_PROFILE_URL,
        "headers": {
            "Authorization": (
                f"Bearer {minecraft_token}"
            ),
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        "json": {
            "profileName": username,
        },
    }


def claim_initial_profile(session, username):
    """
    Initial Java profile creation.

    HARD SAFETY LOCK:
    No network request is implemented at this stage.
    """

    start_ns = time.perf_counter_ns()

    request_data = build_claim_request(
        session,
        username,
    )

    # ------------------------------------------------
    # HARD SAFETY LOCK
    # ------------------------------------------------

    if DRY_RUN:
        elapsed_ms = (
            time.perf_counter_ns() - start_ns
        ) / 1_000_000

        log(
            "[DRY RUN] Initial profile request "
            "constructed successfully."
        )

        log(
            f"[DRY RUN] Method: "
            f"{request_data['method']}"
        )

        log(
            f"[DRY RUN] Endpoint: "
            f"{request_data['url']}"
        )

        log(
            f"[DRY RUN] Target: {username}"
        )

        log(
            "[DRY RUN] Authorization token: HIDDEN"
        )

        log(
            "[LOCK] Network submission disabled."
        )

        return {
            "status": ClaimStatus.DRY_RUN,
            "elapsed_ms": elapsed_ms,
        }

    # Even if somebody accidentally changes
    # DRY_RUN=False, we STILL refuse to submit.
    raise RuntimeError(
        "LIVE profile creation is not implemented. "
        "Hard safety lock active."
    )


if __name__ == "__main__":
    print("=" * 64)
    print("PROFILEDROP - CLAIM MODULE")
    print("=" * 64)
    print(f"Target: {TARGET_NAME}")
    print(
        f"Mode: "
        f"{'DRY RUN' if DRY_RUN else 'LIVE'}"
    )
    print("=" * 64)
    print()
    print(
        "This module cannot submit a Minecraft "
        "profile creation request by itself."
    )
    print()
    print("HARD SAFETY LOCK: ACTIVE")
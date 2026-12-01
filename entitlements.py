import requests

from preauth import build_session, AuthStatus
from config import REQUEST_TIMEOUT
from logger import log


ENTITLEMENTS_URL = (
    "https://api.minecraftservices.com/"
    "entitlements/mcstore"
)


def check_entitlements(session):
    minecraft_token = session.get("minecraft_token")

    if not minecraft_token:
        log("[FAIL] Minecraft token missing.")
        return False

    try:
        response = requests.get(
            ENTITLEMENTS_URL,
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
            "[FAIL] Entitlement network error: "
            f"{exc}"
        )
        return False

    if response.status_code != 200:
        log(
            "[FAIL] Entitlement request returned "
            f"HTTP {response.status_code}"
        )
        return False

    try:
        data = response.json()

    except ValueError:
        log(
            "[FAIL] Entitlement endpoint "
            "returned invalid JSON."
        )
        return False

    items = data.get("items")

    if not isinstance(items, list):
        log(
            "[FAIL] Entitlement response does not "
            "contain a valid items list."
        )
        return False

    log(
        f"[PASS] Entitlement endpoint responded "
        f"with {len(items)} item(s)."
    )

    # Do not dump the entire response or signatures.
    names = []

    for item in items:
        if isinstance(item, dict):
            name = item.get("name")

            if name:
                names.append(name)

    if names:
        log(
            "[INFO] Entitlements: "
            + ", ".join(names)
        )

    if not items:
        log(
            "[FAIL] No Minecraft entitlements found."
        )
        return False

    log(
        "[PASS] Minecraft entitlement present."
    )

    return True


def main():
    print("=" * 64)
    print("PROFILEDROP - ENTITLEMENT CHECK")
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
    print("ENTITLEMENT")
    print("-" * 64)

    success = check_entitlements(session)

    print()
    print("=" * 64)

    if success:
        print("RESULT: ENTITLEMENT READY")
    else:
        print("RESULT: ENTITLEMENT CHECK FAILED")

    print("=" * 64)
    print(
        "No Minecraft profile-name request was sent."
    )


if __name__ == "__main__":
    main()
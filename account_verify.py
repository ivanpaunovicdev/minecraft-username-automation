from preauth import build_session, AuthStatus
from entitlements import check_entitlements
from profile_state import get_profile_state
from logger import log


def main():
    print("=" * 64)
    print("PROFILEDROP - ACCOUNT VERIFICATION")
    print("=" * 64)
    print("READ ONLY - NO PROFILE CHANGES")
    print("=" * 64)

    # ------------------------------------------------
    # AUTHENTICATION
    # ------------------------------------------------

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
        log("[FAIL] Minecraft session missing.")
        return

    print()
    print("-" * 64)
    print("1. MINECRAFT OWNERSHIP")
    print("-" * 64)

    entitlement_ok = check_entitlements(session)

    if not entitlement_ok:
        print()
        print("=" * 64)
        print("RESULT: ACCOUNT VERIFICATION FAILED")
        print("=" * 64)
        return

    print()
    print("-" * 64)
    print("2. JAVA PROFILE STATE")
    print("-" * 64)

    profile_result = get_profile_state(session)

    profile_status = profile_result.get("status")

    print()
    print("=" * 64)
    print("VERIFICATION SUMMARY")
    print("=" * 64)

    log("[PASS] Minecraft authentication: READY")
    log("[PASS] Minecraft ownership: VERIFIED")

    if profile_status == "NO_PROFILE":
        log("[PASS] Existing Java profile: NONE")

        print()
        print("RESULT: NEW JAVA PROFILE ACCOUNT READY")
        print()
        print(
            "The authenticated account owns Minecraft "
            "and currently has no activated Java profile."
        )

    elif profile_status == "EXISTING_PROFILE":
        profile = profile_result.get("profile") or {}

        log("[WARN] Existing Java profile detected.")

        print()
        print("RESULT: EXISTING JAVA PROFILE")
        print(
            f"Current username: "
            f"{profile.get('name', 'UNKNOWN')}"
        )

    else:
        log(
            "[FAIL] Java profile state could "
            "not be verified."
        )

        print()
        print("RESULT: ACCOUNT VERIFICATION INCOMPLETE")

    print()
    print("=" * 64)
    print("SAFETY")
    print("=" * 64)
    print("No Minecraft profile-name request was sent.")
    print("No Minecraft profile was created or modified.")


if __name__ == "__main__":
    main()
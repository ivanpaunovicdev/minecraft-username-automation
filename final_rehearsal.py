import time
from datetime import datetime

from config import (
    TARGET_NAME,
    DROP_START,
    DROP_END,
    DRY_RUN,
)

from preauth import build_session, AuthStatus
from entitlements import check_entitlements
from profile_state import get_profile_state
from availability_check import check_availability
from claim import claim_initial_profile, ClaimStatus
from logger import log


def line():
    print("=" * 68)


def section(title):
    print()
    print("-" * 68)
    print(title)
    print("-" * 68)


def result(label, value, state="PASS"):
    print(
        f"{label:<24} "
        f"[{state:<4}] {value}"
    )


def fail(message):
    result("Rehearsal", message, "FAIL")

    print()
    line()
    print("FINAL RESULT: BLOCKED")
    line()

    return False


def main():
    line()
    print("PROFILEDROP - FINAL DRY-RUN REHEARSAL")
    line()
    print("REAL AUTH + READ-ONLY CHECKS")
    print("PROFILE CREATION NETWORK REQUEST: HARD LOCKED")
    line()

    start_time = time.perf_counter()

    # ------------------------------------------------
    # 1. CONFIGURATION
    # ------------------------------------------------

    section("1. CONFIGURATION")

    if not TARGET_NAME:
        return 1 if not fail("Target missing") else 0

    if not 3 <= len(TARGET_NAME) <= 16:
        return 1 if not fail("Target length invalid") else 0

    if DROP_END <= DROP_START:
        return 1 if not fail("Drop window invalid") else 0

    if not DRY_RUN:
        return 1 if not fail(
            "DRY_RUN must be enabled"
        ) else 0

    result("Target", TARGET_NAME)
    result(
        "Drop starts",
        DROP_START.strftime(
            "%Y-%m-%d %H:%M:%S"
        ),
    )
    result(
        "Drop ends",
        DROP_END.strftime(
            "%Y-%m-%d %H:%M:%S"
        ),
    )
    result("Safety mode", "DRY RUN")

    now = datetime.now()

    if now < DROP_START:
        window_state = "BEFORE"
    elif now <= DROP_END:
        window_state = "ACTIVE"
    else:
        window_state = "EXPIRED"

    result(
        "Window state",
        window_state,
        "PASS" if window_state != "EXPIRED"
        else "FAIL",
    )

    if window_state == "EXPIRED":
        return 1

    # ------------------------------------------------
    # 2. AUTHENTICATION
    # ------------------------------------------------

    section("2. AUTHENTICATION")

    auth_result = build_session()

    if (
        auth_result.get("status")
        != AuthStatus.READY
    ):
        fail("Minecraft authentication not READY")
        return 1

    session = auth_result.get("session")

    if not isinstance(session, dict):
        fail("Minecraft session missing")
        return 1

    if not session.get("minecraft_token"):
        fail("Minecraft token missing")
        return 1

    result("Authentication", "READY")
    result("Token handling", "HIDDEN")

    # ------------------------------------------------
    # 3. ENTITLEMENT
    # ------------------------------------------------

    section("3. MINECRAFT OWNERSHIP")

    entitlement_ok = check_entitlements(
        session
    )

    if not entitlement_ok:
        fail("Minecraft entitlement missing")
        return 1

    result(
        "Minecraft ownership",
        "VERIFIED",
    )

    # ------------------------------------------------
    # 4. JAVA PROFILE STATE
    # ------------------------------------------------

    section("4. JAVA PROFILE STATE")

    profile_result = get_profile_state(
        session
    )

    profile_status = profile_result.get(
        "status"
    )

    if profile_status == "EXISTING_PROFILE":
        profile = (
            profile_result.get("profile")
            or {}
        )

        result(
            "Java profile",
            "EXISTING",
            "FAIL",
        )

        result(
            "Current username",
            profile.get(
                "name",
                "UNKNOWN",
            ),
            "INFO",
        )

        fail(
            "Initial-profile workflow cannot "
            "be used on this account"
        )
        return 1

    if profile_status != "NO_PROFILE":
        fail(
            "Java profile state unresolved"
        )
        return 1

    result(
        "Java profile",
        "NONE",
    )

    result(
        "Initial profile",
        "ELIGIBLE STATE",
    )

    # ------------------------------------------------
    # 5. TARGET AVAILABILITY
    # ------------------------------------------------

    section("5. TARGET AVAILABILITY")

    availability = check_availability(
        session,
        TARGET_NAME,
    )

    if availability == "DUPLICATE":
        result(
            "Availability",
            "DUPLICATE / CURRENTLY TAKEN",
            "INFO",
        )

    elif availability == "AVAILABLE":
        result(
            "Availability",
            "AVAILABLE",
            "PASS",
        )

    elif availability == "NOT_ALLOWED":
        result(
            "Availability",
            "NOT_ALLOWED",
            "FAIL",
        )

        fail(
            "Target is not permitted"
        )
        return 1

    elif availability == "RATE_LIMITED":
        fail(
            "Availability endpoint rate limited"
        )
        return 1

    elif availability == "AUTH_ERROR":
        fail(
            "Availability authentication error"
        )
        return 1

    else:
        fail(
            "Availability check unresolved"
        )
        return 1

    # ------------------------------------------------
    # 6. CLAIM DRY RUN
    # ------------------------------------------------

    section("6. CLAIM DRY RUN")

    try:
        claim_result = claim_initial_profile(
            session,
            TARGET_NAME,
        )

    except Exception as exc:
        fail(
            f"Claim dry run failed: {exc}"
        )
        return 1

    if (
        claim_result.get("status")
        != ClaimStatus.DRY_RUN
    ):
        fail(
            "Claim module did not remain "
            "in DRY_RUN"
        )
        return 1

    result(
        "Claim construction",
        "PASS",
    )

    result(
        "Claim target",
        TARGET_NAME,
    )

    result(
        "Network submission",
        "LOCKED",
    )

    result(
        "Profile creation",
        "NOT SENT",
    )

    # ------------------------------------------------
    # FINAL SUMMARY
    # ------------------------------------------------

    elapsed_ms = (
        time.perf_counter()
        - start_time
    ) * 1000

    section("FINAL SUMMARY")

    result(
        "Authentication",
        "READY",
    )

    result(
        "Entitlement",
        "VERIFIED",
    )

    result(
        "Java profile",
        "NONE",
    )

    result(
        "Target",
        TARGET_NAME,
    )

    result(
        "Availability",
        availability,
        (
            "PASS"
            if availability == "AVAILABLE"
            else "INFO"
        ),
    )

    result(
        "Claim module",
        "DRY RUN READY",
    )

    result(
        "Live claim",
        "HARD LOCKED",
    )

    result(
        "Runtime",
        f"{elapsed_ms:.2f} ms",
        "INFO",
    )

    print()
    line()

    if availability == "AVAILABLE":
        print(
            "FINAL RESULT: TARGET AVAILABLE / "
            "DRY-RUN SYSTEM READY"
        )
    else:
        print(
            "FINAL RESULT: SYSTEM READY / "
            "TARGET CURRENTLY TAKEN"
        )

    line()

    print()
    print(
        "No Minecraft profile was created."
    )

    print(
        "No profile-name POST request was sent."
    )

    print(
        "Hard safety lock remained active."
    )

    log(
        "[PASS] Final dry-run rehearsal "
        "completed."
    )

    log(
        "[LOCK] Profile creation request "
        "was not submitted."
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
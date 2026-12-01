from datetime import datetime

from config import (
    TARGET_NAME,
    DROP_START,
    DROP_END,
    DRY_RUN,
)


def run_preflight(
    *,
    auth_ready=False,
    entitled=False,
    profile_status="UNKNOWN",
):
    """
    Evaluate prerequisites for the initial-profile workflow.

    Pure local validation:
    - performs no authentication
    - performs no network requests
    - performs no Minecraft profile changes

    IMPORTANT:
    Passing preflight does NOT authorize a live claim.
    """

    checks = []

    # ------------------------------------------------
    # 1. TARGET
    # ------------------------------------------------

    target_valid = (
        isinstance(TARGET_NAME, str)
        and 3 <= len(TARGET_NAME) <= 16
        and TARGET_NAME.replace("_", "").isalnum()
    )

    checks.append({
        "name": "Target username",
        "passed": target_valid,
        "details": TARGET_NAME,
    })

    # ------------------------------------------------
    # 2. DROP WINDOW
    # ------------------------------------------------

    window_valid = (
        isinstance(DROP_START, datetime)
        and isinstance(DROP_END, datetime)
        and DROP_START < DROP_END
    )

    checks.append({
        "name": "Drop window",
        "passed": window_valid,
        "details": (
            f"{DROP_START:%Y-%m-%d %H:%M:%S} -> "
            f"{DROP_END:%Y-%m-%d %H:%M:%S}"
        ),
    })

    # ------------------------------------------------
    # 3. AUTHENTICATION
    # ------------------------------------------------

    checks.append({
        "name": "Authentication",
        "passed": auth_ready is True,
        "details": (
            "READY"
            if auth_ready
            else "NOT READY"
        ),
    })

    # ------------------------------------------------
    # 4. MINECRAFT OWNERSHIP
    # ------------------------------------------------

    checks.append({
        "name": "Minecraft ownership",
        "passed": entitled is True,
        "details": (
            "VERIFIED"
            if entitled
            else "NOT VERIFIED"
        ),
    })

    # ------------------------------------------------
    # 5. JAVA PROFILE STATE
    # ------------------------------------------------

    profile_ready = (
        profile_status == "NO_PROFILE"
    )

    checks.append({
        "name": "Java profile state",
        "passed": profile_ready,
        "details": profile_status,
    })

    # ------------------------------------------------
    # SUMMARY
    # ------------------------------------------------

    all_passed = all(
        check["passed"]
        for check in checks
    )

    return {
        "timestamp": datetime.now(),
        "checks": checks,
        "all_passed": all_passed,

        # Deliberately NOT a live authorization flag.
        #
        # Live execution must be controlled separately
        # by claim policy + latch + transport safeguards.
        "preflight_ready": all_passed,
    }


def print_preflight(report):
    print("=" * 64)
    print("PROFILEDROP - PRE-FLIGHT CHECK")
    print("=" * 64)
    print(
        "LOCAL VALIDATION - "
        "NO PROFILE-NAME REQUESTS"
    )
    print("=" * 64)

    for check in report["checks"]:
        symbol = (
            "PASS"
            if check["passed"]
            else "FAIL"
        )

        print(
            f"[{symbol:4}] "
            f"{check['name']:<22} "
            f"{check['details']}"
        )

    print("-" * 64)

    if report["preflight_ready"]:
        print("PREFLIGHT: READY")
    else:
        print("PREFLIGHT: BLOCKED")

    print(
        "LIVE CLAIM: NOT AUTHORIZED "
        "BY PREFLIGHT"
    )

    print(
        f"DRY RUN:    "
        f"{'ENABLED' if DRY_RUN else 'DISABLED'}"
    )

    print("=" * 64)
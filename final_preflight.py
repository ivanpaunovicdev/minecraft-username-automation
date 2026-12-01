from datetime import datetime
from pathlib import Path

from availability_check import check_availability
from config import (
    TARGET_NAME,
    DROP_START,
    DROP_END,
    DRY_RUN,
    LIVE_CLAIM_ARMED,
    POLL_INTERVAL_SECONDS,
)
from schedule_builder import (
    build_production_schedule,
    describe_schedule,
)
from preauth import build_session, AuthStatus
from profile_state import get_profile_state
from runner_v3 import get_window_state
from logger import log


def print_check(name, passed, detail=None):
    status = "PASS" if passed else "FAIL"

    print(
        f"[{status}] {name}"
    )

    if detail is not None:
        print(
            f"       {detail}"
        )

    return passed


def get_claim_marker_path():
    """
    Return the persistent claim-marker path used for this target.

    The marker is target-only and intentionally does not depend on
    DROP_START. This function performs no filesystem mutation.
    """
    safe_target = TARGET_NAME.lower()

    return (
        Path(__file__).resolve().parent
        / "state"
        / f"{safe_target}.claim"
    )


def main():
    print("=" * 72)
    print("PROFILEDROP - FINAL READ-ONLY PREFLIGHT")
    print("=" * 72)
    print(f"TARGET: {TARGET_NAME}")
    print(f"DROP START: {DROP_START}")
    print(f"DROP END:   {DROP_END}")
    print()
    print("READ-ONLY PREFLIGHT")
    print("NO PROFILE-CREATION REQUEST")
    print("=" * 72)
    print()

    passed = 0
    total = 0
    critical_failure = False

    # ------------------------------------------------
    # 1. STATIC CONFIGURATION
    # ------------------------------------------------

    total += 1

    ok = (
        isinstance(TARGET_NAME, str)
        and 3 <= len(TARGET_NAME) <= 16
        and all(
            char.isalnum() or char == "_"
            for char in TARGET_NAME
        )
    )

    passed += int(ok)

    print_check(
        "Target username format",
        ok,
        TARGET_NAME,
    )

    if not ok:
        critical_failure = True

    # ------------------------------------------------
    # 2. DROP WINDOW
    # ------------------------------------------------

    total += 1

    ok = (
        isinstance(DROP_START, datetime)
        and isinstance(DROP_END, datetime)
        and DROP_START < DROP_END
    )

    passed += int(ok)

    print_check(
        "Drop window configuration",
        ok,
        (
            f"{DROP_START} -> "
            f"{DROP_END}"
        ),
    )

    if not ok:
        critical_failure = True

    # ------------------------------------------------
    # 3. SAFETY FLAGS
    # ------------------------------------------------

    total += 1

    ok = (
        DRY_RUN is True
        and LIVE_CLAIM_ARMED is False
    )

    passed += int(ok)

    print_check(
        "Preflight safety lock",
        ok,
        (
            f"DRY_RUN={DRY_RUN}, "
            f"LIVE_CLAIM_ARMED="
            f"{LIVE_CLAIM_ARMED}"
        ),
    )

    if not ok:
        critical_failure = True

    # ------------------------------------------------
    # 4. PERSISTENT CLAIM MARKER
    # ------------------------------------------------

    marker_path = get_claim_marker_path()

    total += 1

    marker_absent = not marker_path.exists()

    passed += int(marker_absent)

    print_check(
        "Persistent claim marker absent",
        marker_absent,
        str(marker_path),
    )

    if not marker_absent:
        critical_failure = True

    # ------------------------------------------------
    # 4b. V3.6 ACTIVE POLL SCHEDULE COVERAGE
    #
    # Uses the SAME builder and config values as
    # profiledrop_v3.py. Pure local computation.
    # ------------------------------------------------

    schedule_info = build_production_schedule(
        DROP_START,
        DROP_END,
        POLL_INTERVAL_SECONDS,
    )

    total += 1

    schedule_ok = not schedule_info["errors"]

    passed += int(schedule_ok)

    print_check(
        "Poll schedule covers full window",
        schedule_ok,
        describe_schedule(schedule_info),
    )

    for error in schedule_info["errors"]:
        print(f"       - {error}")

    if not schedule_ok:
        critical_failure = True

    # ------------------------------------------------
    # 4c. V3.6 WINDOW MUST STILL BE AHEAD
    # ------------------------------------------------

    now = datetime.now()

    window_state = get_window_state(
        now=now,
        drop_start=DROP_START,
        drop_end=DROP_END,
    )

    total += 1

    window_ok = window_state == "BEFORE"

    passed += int(window_ok)

    print_check(
        "Current window state is BEFORE",
        window_ok,
        (
            f"{window_state} "
            f"(local time: {now}, "
            f"starts in {(DROP_START - now).total_seconds():.0f}s)"
        ),
    )

    if not window_ok:
        critical_failure = True

    # ------------------------------------------------
    # STOP BEFORE NETWORK IF STATIC/LOCAL SAFETY
    # CHECKS FAIL
    # ------------------------------------------------

    if critical_failure:
        print()
        print("=" * 72)
        print(
            "RESULT: PREFLIGHT FAILED"
        )

        if not marker_absent:
            print(
                "Persistent claim marker already exists."
            )
            print(
                "Do NOT delete or reset it automatically."
            )
            print(
                "Investigate the previous claim state "
                "before doing anything else."
            )
        else:
            print(
                "Static/local safety configuration failed."
            )

        if not schedule_ok:
            print(
                "Active poll schedule is invalid "
                "for the configured window."
            )

        if not window_ok:
            print(
                f"Drop window is {window_state}, "
                "expected BEFORE."
            )

        print(
            "No authentication or Minecraft "
            "API check was performed."
        )
        print(
            "No profile-creation request was sent."
        )
        print("=" * 72)
        return

    # ------------------------------------------------
    # 6. AUTHENTICATION
    # ------------------------------------------------

    print()
    log(
        "[PREFLIGHT] Building Minecraft session."
    )

    auth_result = build_session()

    total += 1

    auth_ok = (
        isinstance(auth_result, dict)
        and
        auth_result.get("status")
        == AuthStatus.READY
        and
        isinstance(
            auth_result.get("session"),
            dict,
        )
        and
        bool(
            auth_result.get(
                "session",
                {},
            ).get("minecraft_token")
        )
    )

    passed += int(auth_ok)

    print_check(
        "Minecraft authentication",
        auth_ok,
        (
            "Session READY"
            if auth_ok
            else "Session NOT READY"
        ),
    )

    if not auth_ok:
        print()
        print("=" * 72)
        print(
            "RESULT: PREFLIGHT FAILED"
        )
        print(
            f"Passed: {passed}/{total}"
        )
        print(
            "Authentication failed."
        )
        print(
            "No profile-creation request "
            "was sent."
        )
        print("=" * 72)
        return

    session = auth_result["session"]

    # ------------------------------------------------
    # 7. JAVA PROFILE STATE
    # ------------------------------------------------

    print()
    log(
        "[PREFLIGHT] Checking Java profile state."
    )

    profile_result = get_profile_state(
        session
    )

    profile_status = (
        profile_result.get("status")
        if isinstance(
            profile_result,
            dict,
        )
        else "ERROR"
    )

    total += 1

    profile_ok = (
        profile_status == "NO_PROFILE"
    )

    passed += int(profile_ok)

    print_check(
        "Initial Java profile state",
        profile_ok,
        profile_status,
    )

    if not profile_ok:
        print()
        print("=" * 72)

        if (
            profile_status
            == "EXISTING_PROFILE"
        ):
            print(
                "RESULT: INITIAL PROFILE "
                "CLAIM NOT APPLICABLE"
            )
            print(
                "This account already has "
                "a Java profile."
            )
        else:
            print(
                "RESULT: PREFLIGHT FAILED"
            )
            print(
                "Java profile state could "
                "not be safely resolved."
            )

        print(
            f"Passed: {passed}/{total}"
        )

        print(
            "No profile-creation request "
            "was sent."
        )

        print("=" * 72)
        return

    # ------------------------------------------------
    # 8. TARGET AVAILABILITY
    # ------------------------------------------------

    print()
    log(
        "[PREFLIGHT] Checking target "
        "availability."
    )

    availability = check_availability(
        session,
        TARGET_NAME,
    )

    total += 1

    availability_ok = (
        availability
        in {
            "AVAILABLE",
            "DUPLICATE",
        }
    )

    passed += int(
        availability_ok
    )

    print_check(
        "Target availability response",
        availability_ok,
        str(availability),
    )

    # ------------------------------------------------
    # FINAL SUMMARY
    # ------------------------------------------------

    print()
    print("=" * 72)
    print("PREFLIGHT SUMMARY")
    print("=" * 72)

    print(
        f"Passed: {passed}/{total}"
    )

    print(
        f"Failed: {total - passed}"
    )

    print(
        f"Window: {window_state}"
    )

    print(
        f"Profile: {profile_status}"
    )

    print(
        f"Target: {TARGET_NAME}"
    )

    print(
        f"Availability: {availability}"
    )

    print(
        f"Schedule: "
        f"{describe_schedule(schedule_info)}"
    )

    print(
        f"Claim marker: "
        f"{'ABSENT' if marker_absent else 'PRESENT'}"
    )

    print("-" * 72)

    if (
        passed == total
        and marker_absent
        and schedule_ok
        and window_ok
        and profile_status == "NO_PROFILE"
        and availability
        in {
            "AVAILABLE",
            "DUPLICATE",
        }
    ):
        print(
            "RESULT: READ-ONLY PREFLIGHT PASSED"
        )

    else:
        print(
            "RESULT: PREFLIGHT FAILED"
        )

    print()
    print(
        "Safety state remains locked."
    )

    print(
        "This script contains no "
        "profile-creation transport."
    )

    print(
        "No profile-creation request "
        "was sent."
    )

    print("=" * 72)


if __name__ == "__main__":
    main()
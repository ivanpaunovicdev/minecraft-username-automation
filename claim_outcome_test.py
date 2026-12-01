_TEST_STATE = {"failed": False}

from claim import ClaimStatus

from claim_outcome import (
    OutcomeAction,
    decide_outcome_action,
    evaluate_profile_verification,
)


ACTION_TESTS = [
    (
        "Success requires verification",
        ClaimStatus.SUCCESS,
        OutcomeAction.VERIFY_PROFILE,
    ),
    (
        "Timeout requires verification",
        "TIMEOUT",
        OutcomeAction.VERIFY_PROFILE,
    ),
    (
        "Connection error requires verification",
        "CONNECTION_ERROR",
        OutcomeAction.VERIFY_PROFILE,
    ),
    (
        "Server error requires verification",
        ClaimStatus.SERVER_ERROR,
        OutcomeAction.VERIFY_PROFILE,
    ),
    (
        "Duplicate stops",
        ClaimStatus.DUPLICATE,
        OutcomeAction.STOP,
    ),
    (
        "Not allowed stops",
        ClaimStatus.NOT_ALLOWED,
        OutcomeAction.STOP,
    ),
    (
        "Not entitled stops",
        ClaimStatus.NOT_ENTITLED,
        OutcomeAction.STOP,
    ),
    (
        "Auth error stops",
        ClaimStatus.AUTH_ERROR,
        OutcomeAction.STOP,
    ),
    (
        "Rate limit stops",
        ClaimStatus.RATE_LIMITED,
        OutcomeAction.STOP,
    ),
    (
        # V3.5: UNKNOWN_ERROR gets one read-only verification.
        "Unknown error verifies profile",
        ClaimStatus.UNKNOWN_ERROR,
        OutcomeAction.VERIFY_PROFILE,
    ),
]


PROFILE_TESTS = [
    (
        "Target profile created",
        "EXISTING_PROFILE",
        "Zach",
        "Zach",
        OutcomeAction.DONE,
        "SUCCESS_VERIFIED",
    ),
    (
        "Target comparison case-insensitive",
        "EXISTING_PROFILE",
        "zAcH",
        "Zach",
        OutcomeAction.DONE,
        "SUCCESS_VERIFIED",
    ),
    (
        "Wrong profile created",
        "EXISTING_PROFILE",
        "SomethingElse",
        "Zach",
        OutcomeAction.STOP,
        "UNEXPECTED_PROFILE",
    ),
    (
        "No profile after attempt",
        "NO_PROFILE",
        None,
        "Zach",
        OutcomeAction.STOP,
        "NO_PROFILE_AFTER_ATTEMPT",
    ),
    (
        "Profile check failed",
        "ERROR",
        None,
        "Zach",
        OutcomeAction.STOP,
        "PROFILE_STATE_UNRESOLVED",
    ),
]


def main():
    print("=" * 68)
    print("PROFILEDROP - CLAIM OUTCOME TEST")
    print("=" * 68)
    print("PURE LOCAL STATE-MACHINE TEST")
    print("NO NETWORK / NO MINECRAFT REQUESTS")
    print("=" * 68)

    passed = 0
    total = 0

    print()
    print("-" * 68)
    print("1. POST-ATTEMPT ACTION")
    print("-" * 68)

    for name, status, expected in ACTION_TESTS:
        total += 1

        actual = decide_outcome_action(status)
        ok = actual == expected

        print()
        print(name)
        print(f"  Input:     {status}")
        print(f"  Expected:  {expected.value}")
        print(f"  Actual:    {actual.value}")
        print(
            f"  Result:    "
            f"{'PASS' if ok else 'FAIL'}"
        )

        if ok:
            passed += 1

    print()
    print("-" * 68)
    print("2. PROFILE VERIFICATION")
    print("-" * 68)

    for (
        name,
        profile_status,
        profile_name,
        target,
        expected_action,
        expected_result,
    ) in PROFILE_TESTS:

        total += 1

        actual = evaluate_profile_verification(
            profile_status,
            profile_name,
            target,
        )

        action_ok = (
            actual["action"]
            == expected_action
        )

        result_ok = (
            actual["result"]
            == expected_result
        )

        ok = action_ok and result_ok

        print()
        print(name)
        print(
            f"  Profile:   {profile_status}"
        )
        print(
            f"  Name:      "
            f"{profile_name or 'NONE'}"
        )
        print(
            f"  Expected:  "
            f"{expected_action.value} / "
            f"{expected_result}"
        )
        print(
            f"  Actual:    "
            f"{actual['action'].value} / "
            f"{actual['result']}"
        )
        print(
            f"  Result:    "
            f"{'PASS' if ok else 'FAIL'}"
        )

        if ok:
            passed += 1

    failed = total - passed

    print()
    print("=" * 68)
    print("SUMMARY")
    print("=" * 68)
    print(f"Passed: {passed}/{total}")
    print(f"Failed: {failed}")

    if failed == 0:
        print(
            "RESULT: CLAIM OUTCOME TEST PASSED"
        )
    else:
        print(
            "RESULT: CLAIM OUTCOME TEST FAILED"
        )
        # V3.6: a failing test must fail the regression gate.
        _TEST_STATE['failed'] = True

    print("=" * 68)
    print(
        "No automatic retry is permitted "
        "after an attempt."
    )
    print(
        "No network request was performed."
    )
    print(
        "No Minecraft profile was created."
    )
    print("=" * 68)


if __name__ == "__main__":
    main()

    if _TEST_STATE["failed"]:
        raise SystemExit(1)
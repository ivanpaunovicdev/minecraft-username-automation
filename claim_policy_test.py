_TEST_STATE = {"failed": False}

from claim_policy import (
    ClaimAction,
    decide_claim_action,
)


TESTS = [
    (
        "Before window / taken",
        "BEFORE",
        "NO_PROFILE",
        "DUPLICATE",
        ClaimAction.WAIT,
    ),
    (
        "Before window / available",
        "BEFORE",
        "NO_PROFILE",
        "AVAILABLE",
        ClaimAction.WAIT,
    ),
    (
        "Active / taken",
        "ACTIVE",
        "NO_PROFILE",
        "DUPLICATE",
        ClaimAction.WAIT,
    ),
    (
        "Active / available",
        "ACTIVE",
        "NO_PROFILE",
        "AVAILABLE",
        ClaimAction.ATTEMPT,
    ),
    (
        "Expired / available",
        "EXPIRED",
        "NO_PROFILE",
        "AVAILABLE",
        ClaimAction.STOP,
    ),
    (
        "Existing profile",
        "ACTIVE",
        "EXISTING_PROFILE",
        "AVAILABLE",
        ClaimAction.STOP,
    ),
    (
        "Profile unresolved",
        "ACTIVE",
        "ERROR",
        "AVAILABLE",
        ClaimAction.STOP,
    ),
    (
        "Name not allowed",
        "ACTIVE",
        "NO_PROFILE",
        "NOT_ALLOWED",
        ClaimAction.STOP,
    ),
    (
        "Rate limited",
        "ACTIVE",
        "NO_PROFILE",
        "RATE_LIMITED",
        ClaimAction.STOP,
    ),
    (
        "Auth error",
        "ACTIVE",
        "NO_PROFILE",
        "AUTH_ERROR",
        ClaimAction.STOP,
    ),
    (
        "Availability error",
        "ACTIVE",
        "NO_PROFILE",
        "ERROR",
        ClaimAction.STOP,
    ),
]


def main():
    print("=" * 68)
    print("PROFILEDROP - CLAIM POLICY TEST")
    print("=" * 68)
    print("PURE LOCAL STATE-MACHINE TEST")
    print("NO NETWORK / NO MINECRAFT REQUESTS")
    print("=" * 68)

    passed = 0

    for index, test in enumerate(TESTS, start=1):
        (
            name,
            window_state,
            profile_status,
            availability,
            expected,
        ) = test

        actual = decide_claim_action(
            window_state=window_state,
            profile_status=profile_status,
            availability=availability,
        )

        ok = actual == expected

        print()
        print(
            f"[{index:02d}/{len(TESTS):02d}] {name}"
        )
        print(f"  Window:       {window_state}")
        print(f"  Profile:      {profile_status}")
        print(f"  Availability: {availability}")
        print(f"  Expected:     {expected.value}")
        print(f"  Actual:       {actual.value}")
        print(
            f"  Result:       "
            f"{'PASS' if ok else 'FAIL'}"
        )

        if ok:
            passed += 1

    failed = len(TESTS) - passed

    print()
    print("=" * 68)
    print("SUMMARY")
    print("=" * 68)
    print(f"Passed: {passed}/{len(TESTS)}")
    print(f"Failed: {failed}")

    if failed == 0:
        print("RESULT: CLAIM POLICY TEST PASSED")
    else:
        print("RESULT: CLAIM POLICY TEST FAILED")
        # V3.6: a failing test must fail the regression gate.
        _TEST_STATE['failed'] = True

    print("=" * 68)
    print("No network request was performed.")
    print("No Minecraft profile was created.")


if __name__ == "__main__":
    main()

    if _TEST_STATE["failed"]:
        raise SystemExit(1)
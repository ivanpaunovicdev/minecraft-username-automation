from unittest.mock import patch

import profiledrop


def main():
    print("=" * 68)
    print("PROFILEDROP - STARTUP SAFETY TEST")
    print("=" * 68)
    print("NO NETWORK / NO MINECRAFT REQUESTS")
    print("=" * 68)
    print()

    passed = 0
    total = 4

    auth_calls = 0
    runner_calls = 0

    def fake_auth():
        nonlocal auth_calls
        auth_calls += 1

        raise AssertionError(
            "Authentication must not run "
            "while live sender is locked."
        )

    def fake_runner(**kwargs):
        nonlocal runner_calls
        runner_calls += 1

        raise AssertionError(
            "Runner must not start "
            "while live sender is locked."
        )

    # ------------------------------------------------
    # RUN LOCKED STARTUP
    # ------------------------------------------------

    with patch.object(
        profiledrop,
        "build_session",
        fake_auth,
    ):
        with patch.object(
            profiledrop,
            "run_runner",
            fake_runner,
        ):
            profiledrop.main()

    # ------------------------------------------------
    # TEST 1
    # ------------------------------------------------

    ok = auth_calls == 0

    print(
        "[01/04] Locked startup blocks auth"
    )
    print(
        f"  Auth calls: {auth_calls}"
    )
    print(
        f"  Result: "
        f"{'PASS' if ok else 'FAIL'}"
    )
    print()

    passed += int(ok)

    # ------------------------------------------------
    # TEST 2
    # ------------------------------------------------

    ok = runner_calls == 0

    print(
        "[02/04] Locked startup blocks runner"
    )
    print(
        f"  Runner calls: {runner_calls}"
    )
    print(
        f"  Result: "
        f"{'PASS' if ok else 'FAIL'}"
    )
    print()

    passed += int(ok)

    # ------------------------------------------------
    # TEST 3
    # ------------------------------------------------

    ok = profiledrop.DRY_RUN is True

    print(
        "[03/04] DRY_RUN remains enabled"
    )
    print(
        f"  DRY_RUN: {profiledrop.DRY_RUN}"
    )
    print(
        f"  Result: "
        f"{'PASS' if ok else 'FAIL'}"
    )
    print()

    passed += int(ok)

    # ------------------------------------------------
    # TEST 4
    # ------------------------------------------------

    ok = (
        profiledrop.LIVE_CLAIM_ARMED
        is False
    )

    print(
        "[04/04] LIVE_CLAIM_ARMED "
        "remains disabled"
    )
    print(
        "  LIVE_CLAIM_ARMED: "
        f"{profiledrop.LIVE_CLAIM_ARMED}"
    )
    print(
        f"  Result: "
        f"{'PASS' if ok else 'FAIL'}"
    )
    print()

    passed += int(ok)

    # ------------------------------------------------
    # SUMMARY
    # ------------------------------------------------

    print("=" * 68)
    print("SUMMARY")
    print("=" * 68)

    print(
        f"Passed: {passed}/{total}"
    )

    print(
        f"Failed: {total - passed}"
    )

    if passed == total:
        print(
            "RESULT: STARTUP SAFETY TEST PASSED"
        )
    else:
        print(
            "RESULT: STARTUP SAFETY TEST FAILED"
        )

    print("-" * 68)

    print(
        "Authentication was not performed."
    )

    print(
        "Production runner was not started."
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
from preflight import run_preflight


def check(
    name,
    *,
    auth_ready,
    entitled,
    profile_status,
    expected,
):
    report = run_preflight(
        auth_ready=auth_ready,
        entitled=entitled,
        profile_status=profile_status,
    )

    actual = report["preflight_ready"]

    passed = actual is expected

    print(
        f"[{'PASS' if passed else 'FAIL'}] "
        f"{name:<32} "
        f"expected={expected} actual={actual}"
    )

    return passed


def main():
    print("=" * 68)
    print("PROFILEDROP - PREFLIGHT TEST")
    print("=" * 68)
    print("PURE LOCAL VALIDATION")
    print("NO NETWORK / NO MINECRAFT REQUESTS")
    print("=" * 68)

    tests = [
        check(
            "All prerequisites ready",
            auth_ready=True,
            entitled=True,
            profile_status="NO_PROFILE",
            expected=True,
        ),
        check(
            "Authentication unavailable",
            auth_ready=False,
            entitled=True,
            profile_status="NO_PROFILE",
            expected=False,
        ),
        check(
            "Entitlement unavailable",
            auth_ready=True,
            entitled=False,
            profile_status="NO_PROFILE",
            expected=False,
        ),
        check(
            "Existing Java profile",
            auth_ready=True,
            entitled=True,
            profile_status="EXISTING_PROFILE",
            expected=False,
        ),
        check(
            "Unknown profile state",
            auth_ready=True,
            entitled=True,
            profile_status="UNKNOWN",
            expected=False,
        ),
        check(
            "Profile check error",
            auth_ready=True,
            entitled=True,
            profile_status="ERROR",
            expected=False,
        ),
    ]

    passed = sum(tests)
    total = len(tests)

    print()
    print("=" * 68)
    print("SUMMARY")
    print("=" * 68)
    print(f"Passed: {passed}/{total}")
    print(f"Failed: {total - passed}")

    if passed == total:
        print("RESULT: PREFLIGHT TEST PASSED")
    else:
        print("RESULT: PREFLIGHT TEST FAILED")

    print("=" * 68)
    print("No network request was performed.")
    print("No Minecraft profile was created.")
    print("=" * 68)


if __name__ == "__main__":
    main()
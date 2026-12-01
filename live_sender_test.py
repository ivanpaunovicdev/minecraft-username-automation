_TEST_STATE = {"failed": False}

from unittest.mock import patch

import live_sender


def fake_http_request(**kwargs):
    raise AssertionError(
        "HTTP function must not be reached "
        "while safety lock is active."
    )


def run_case(
    number,
    name,
    *,
    dry_run,
    armed,
    expected_allowed,
):
    with (
        patch.object(
            live_sender,
            "DRY_RUN",
            dry_run,
        ),
        patch.object(
            live_sender,
            "LIVE_CLAIM_ARMED",
            armed,
        ),
    ):
        try:
            sender = live_sender.create_live_sender(
                http_request=fake_http_request,
            )

            allowed = True

        except live_sender.LiveSenderError:
            sender = None
            allowed = False

    passed = allowed == expected_allowed

    print(f"[{number:02}/04] {name}")
    print(f"  DRY_RUN: {dry_run}")
    print(f"  ARMED:   {armed}")
    print(
        f"  Expected sender: "
        f"{'YES' if expected_allowed else 'NO'}"
    )
    print(
        f"  Actual sender:   "
        f"{'YES' if allowed else 'NO'}"
    )
    print(
        f"  Result: "
        f"{'PASS' if passed else 'FAIL'}"
    )
    print()

    return passed, sender


def main():
    print("=" * 68)
    print("PROFILEDROP - LIVE SENDER SAFETY TEST")
    print("=" * 68)
    print("LOCAL SAFETY TEST")
    print("NO NETWORK / NO MINECRAFT REQUESTS")
    print("=" * 68)
    print()

    results = []

    result, _ = run_case(
        1,
        "Dry run + disarmed",
        dry_run=True,
        armed=False,
        expected_allowed=False,
    )
    results.append(result)

    result, _ = run_case(
        2,
        "Dry run + armed",
        dry_run=True,
        armed=True,
        expected_allowed=False,
    )
    results.append(result)

    result, _ = run_case(
        3,
        "Live + disarmed",
        dry_run=False,
        armed=False,
        expected_allowed=False,
    )
    results.append(result)

    result, sender = run_case(
        4,
        "Live + armed",
        dry_run=False,
        armed=True,
        expected_allowed=True,
    )
    results.append(result)

    # Important:
    # We deliberately DO NOT call sender here.
    #
    # The test only proves whether construction of the
    # sender is permitted by the two safety switches.

    passed = sum(results)
    total = len(results)

    print("=" * 68)
    print("SUMMARY")
    print("=" * 68)
    print(f"Passed: {passed}/{total}")
    print(f"Failed: {total - passed}")

    if passed == total:
        print(
            "RESULT: LIVE SENDER SAFETY TEST PASSED"
        )
    else:
        print(
            "RESULT: LIVE SENDER SAFETY TEST FAILED"
        )
        # V3.6: a failing test must fail the regression gate.
        _TEST_STATE['failed'] = True

    print("-" * 68)
    print("HTTP sender was never invoked.")
    print("No Minecraft profile request was sent.")
    print("=" * 68)


if __name__ == "__main__":
    main()

    if _TEST_STATE["failed"]:
        raise SystemExit(1)
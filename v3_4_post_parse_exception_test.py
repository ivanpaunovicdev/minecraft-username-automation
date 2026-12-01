from claim_latch import ClaimLatch
from claim_orchestrator import (
    OrchestratorResult,
    run_claim_flow,
)


TEST_SESSION = {
    "minecraft_token": "TEST_TOKEN",
}


class ExplodingJsonResponse:
    """
    Simulates a response returned after the claim sender
    has already been invoked.

    Parsing the returned response body then fails with an
    unexpected exception.
    """

    status_code = 200

    def json(self):
        raise RuntimeError(
            "fake response-body parsing failure"
        )


def main():
    print("=" * 76)
    print(
        "PROFILEDROP - V3.4 POST-PARSE "
        "AMBIGUITY TEST"
    )
    print("=" * 76)
    print("FAKE COMPONENTS ONLY")
    print("NO REAL NETWORK")
    print("NO REAL POST")
    print("NO MINECRAFT PROFILE CREATION")
    print("=" * 76)

    sender_calls = 0
    profile_calls = 0
    availability_calls = 0
    sleep_calls = 0

    def fake_sender(
        *,
        method,
        url,
        headers,
        json,
    ):
        nonlocal sender_calls
        sender_calls += 1

        assert method == "POST"

        return ExplodingJsonResponse()

    def fake_profile_checker(session):
        nonlocal profile_calls
        profile_calls += 1

        return {
            "status": "EXISTING_PROFILE",
            "profile": {
                "id": "fake-profile-id",
                "name": "Zach",
            },
        }

    def fake_availability_checker(
        session,
        username,
    ):
        nonlocal availability_calls
        availability_calls += 1

        assert username == "Zach"

        return "AVAILABLE"

    def fake_sleep(seconds):
        nonlocal sleep_calls
        sleep_calls += 1

        raise AssertionError(
            "Sleep must not occur when first "
            "verification already finds Zach."
        )

    latch = ClaimLatch()

    try:
        result = run_claim_flow(
            session=TEST_SESSION,
            target_name="Zach",
            window_state="ACTIVE",
            latch=latch,
            profile_checker=fake_profile_checker,
            availability_checker=(
                fake_availability_checker
            ),
            sender=fake_sender,
            prechecked_profile_status=(
                "NO_PROFILE"
            ),
            verification_sleep_fn=fake_sleep,
            verification_retry_delay=1.0,
        )

    except RuntimeError as exc:
        print()
        print("=" * 76)
        print("UNEXPECTED FAILURE")
        print("=" * 76)
        print(
            "Post-sender parser exception escaped:"
        )
        print(
            f"  {type(exc).__name__}: {exc}"
        )
        print()
        print(
            f"Sender calls: {sender_calls}"
        )
        print(
            f"Availability calls: "
            f"{availability_calls}"
        )
        print(
            f"Profile verification calls: "
            f"{profile_calls}"
        )
        print(
            f"Sleep calls: {sleep_calls}"
        )
        print(
            f"Latch acquired: "
            f"{latch.is_acquired()}"
        )
        print("Real network calls: 0")
        print("Real POST calls: 0")
        print(
            "Minecraft profile creation calls: 0"
        )
        print("=" * 76)
        print(
            "RESULT: V3.4 POST-PARSE "
            "AMBIGUITY TEST FAILED"
        )
        print("=" * 76)

        raise SystemExit(1)

    print()
    print("=" * 76)
    print("POST-CONDITIONS")
    print("=" * 76)

    checks = [
        (
            "sender invoked exactly once",
            sender_calls == 1,
        ),
        (
            "availability checked exactly once",
            availability_calls == 1,
        ),
        (
            "profile verification invoked once",
            profile_calls == 1,
        ),
        (
            "no verification sleep required",
            sleep_calls == 0,
        ),
        (
            "claim latch remains acquired",
            latch.is_acquired(),
        ),
        (
            "flow reports verified success",
            (
                isinstance(result, dict)
                and result.get("result")
                == OrchestratorResult.SUCCESS_VERIFIED
            ),
        ),
    ]

    passed = 0

    for index, (name, condition) in enumerate(
        checks,
        start=1,
    ):
        if condition:
            passed += 1

            print(
                f"[{index:02}/{len(checks):02}] "
                f"PASS - {name}"
            )

        else:
            print(
                f"[{index:02}/{len(checks):02}] "
                f"FAIL - {name}"
            )

    print()
    print("=" * 76)
    print("SUMMARY")
    print("=" * 76)
    print(
        f"Passed: {passed}/{len(checks)}"
    )
    print(
        f"Failed: {len(checks) - passed}"
    )
    print(
        f"Sender calls: {sender_calls}"
    )
    print(
        f"Availability calls: "
        f"{availability_calls}"
    )
    print(
        f"Profile verification calls: "
        f"{profile_calls}"
    )
    print(
        f"Sleep calls: {sleep_calls}"
    )
    print(
        f"Latch acquired: "
        f"{latch.is_acquired()}"
    )
    print("Real network calls: 0")
    print("Real POST calls: 0")
    print(
        "Minecraft profile creation calls: 0"
    )
    print("=" * 76)

    if passed != len(checks):
        raise SystemExit(1)

    print(
        "RESULT: V3.4 POST-PARSE "
        "AMBIGUITY TEST PASSED"
    )
    print("=" * 76)


if __name__ == "__main__":
    main()
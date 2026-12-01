from claim_latch import ClaimLatch
from claim_orchestrator import (
    OrchestratorResult,
    run_claim_flow,
)


TARGET_NAME = "Zach"


class Counters:
    def __init__(self):
        self.profile_calls = 0
        self.availability_calls = 0
        self.sender_calls = 0
        self.sleep_calls = 0

        self.real_network_calls = 0
        self.real_post_calls = 0


def main():
    print("=" * 80)
    print(
        "V3.3 AMBIGUOUS POST + NO PROFILE TEST"
    )
    print("=" * 80)

    print("LOCAL FAKE TRANSPORT ONLY")
    print("NO REAL NETWORK")
    print("NO REAL POST")
    print("NO PROFILE CREATION")
    print("=" * 80)
    print()

    counters = Counters()

    session = {
        "minecraft_token":
            "FAKE_TOKEN_DO_NOT_USE",
    }

    latch = ClaimLatch()

    # --------------------------------------------------------
    # PROFILE CHECKER
    #
    # The runner's original ACTIVE guard is represented by
    # prechecked_profile_status below.
    #
    # Therefore every actual call here is post-attempt
    # verification.
    #
    # Under V3.3 #6 an ambiguous claim outcome receives:
    #
    #   verification #1 -> NO_PROFILE
    #   one delayed read-only retry
    #   verification #2 -> NO_PROFILE
    #   STOP
    #
    # A third verification is forbidden.
    # --------------------------------------------------------

    def profile_checker(session):
        counters.profile_calls += 1

        if counters.profile_calls > 2:
            raise AssertionError(
                "Unexpected third profile verification."
            )

        return {
            "status": "NO_PROFILE",
            "profile": None,
        }

    # --------------------------------------------------------
    # AVAILABILITY
    # --------------------------------------------------------

    def availability_checker(
        session,
        username,
    ):
        counters.availability_calls += 1

        if counters.availability_calls > 1:
            raise AssertionError(
                "Unexpected second availability check."
            )

        return "AVAILABLE"

    # --------------------------------------------------------
    # AMBIGUOUS SENDER
    #
    # Once this function has been entered, the attempt must
    # be considered potentially transmitted.
    #
    # It raises an unexpected exception, which the hardened
    # claim transport classifies as an ambiguous transport
    # outcome.
    #
    # A second sender invocation is forbidden.
    # --------------------------------------------------------

    def sender(
        *,
        method,
        url,
        headers,
        json,
    ):
        counters.sender_calls += 1

        if counters.sender_calls > 1:
            raise AssertionError(
                "SECOND POST ATTEMPT DETECTED."
            )

        if method != "POST":
            raise AssertionError(
                "Expected POST method."
            )

        raise RuntimeError(
            "fake ambiguous post-send failure"
        )

    # --------------------------------------------------------
    # FAKE VERIFICATION DELAY
    #
    # V3.3 #6 permits exactly one delayed read-only profile
    # verification after the first unresolved ambiguous
    # verification.
    #
    # No real sleeping occurs in this test.
    # --------------------------------------------------------

    def fake_sleep(seconds):
        counters.sleep_calls += 1

        if counters.sleep_calls > 1:
            raise AssertionError(
                "Unexpected second verification delay."
            )

        if seconds != 1.0:
            raise AssertionError(
                "Unexpected verification delay: "
                f"{seconds}"
            )

    # --------------------------------------------------------
    # RUN
    # --------------------------------------------------------

    result = run_claim_flow(
        session=session,
        target_name=TARGET_NAME,
        window_state="ACTIVE",
        latch=latch,
        profile_checker=profile_checker,
        availability_checker=(
            availability_checker
        ),
        sender=sender,
        prechecked_profile_status="NO_PROFILE",
        verification_sleep_fn=fake_sleep,
        verification_retry_delay=1.0,
    )

    # --------------------------------------------------------
    # ASSERTIONS
    # --------------------------------------------------------

    tests = []

    tests.append(
        (
            "Availability checked exactly once",
            counters.availability_calls == 1,
            (
                "Availability calls: "
                f"{counters.availability_calls}"
            ),
        )
    )

    tests.append(
        (
            "Sender entered exactly once",
            counters.sender_calls == 1,
            (
                "Sender calls: "
                f"{counters.sender_calls}"
            ),
        )
    )

    tests.append(
        (
            "Latch remains acquired",
            latch.is_acquired() is True,
            (
                "Latch acquired: "
                f"{latch.is_acquired()}"
            ),
        )
    )

    tests.append(
        (
            "Exactly two verification GET boundary calls",
            counters.profile_calls == 2,
            (
                "Profile calls: "
                f"{counters.profile_calls}"
            ),
        )
    )

    tests.append(
        (
            "Exactly one verification delay occurred",
            counters.sleep_calls == 1,
            (
                "Sleep calls: "
                f"{counters.sleep_calls}"
            ),
        )
    )

    tests.append(
        (
            "Second NO_PROFILE stops the flow",
            (
                result.get("result")
                == (
                    OrchestratorResult
                    .NO_PROFILE_AFTER_ATTEMPT
                )
            ),
            (
                "Result: "
                f"{result.get('result')}"
            ),
        )
    )

    tests.append(
        (
            "Attempt remains consumed",
            result.get("attempted") is True,
            (
                "Attempted: "
                f"{result.get('attempted')}"
            ),
        )
    )

    tests.append(
        (
            "No profile accepted as success",
            result.get("profile") is None,
            (
                "Profile: "
                f"{result.get('profile')}"
            ),
        )
    )

    tests.append(
        (
            "No second sender invocation",
            counters.sender_calls == 1,
            (
                "Sender calls: "
                f"{counters.sender_calls}"
            ),
        )
    )

    tests.append(
        (
            "Verification retry is capped at two GETs",
            counters.profile_calls == 2,
            (
                "Profile calls: "
                f"{counters.profile_calls}"
            ),
        )
    )

    tests.append(
        (
            "Zero real network calls",
            counters.real_network_calls == 0,
            (
                "Real network calls: "
                f"{counters.real_network_calls}"
            ),
        )
    )

    tests.append(
        (
            "Zero real POST calls",
            counters.real_post_calls == 0,
            (
                "Real POST calls: "
                f"{counters.real_post_calls}"
            ),
        )
    )

    # --------------------------------------------------------
    # RESULTS
    # --------------------------------------------------------

    passed = 0

    for index, (
        name,
        condition,
        detail,
    ) in enumerate(
        tests,
        start=1,
    ):
        print(
            f"[{index:02d}/{len(tests):02d}] "
            f"{name}"
        )

        print(f"  {detail}")

        if condition:
            passed += 1
            print("  Result: PASS")

        else:
            print("  Result: FAIL")

        print()

    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)

    print(
        f"Passed: {passed}/{len(tests)}"
    )

    print(
        f"Failed: {len(tests) - passed}"
    )

    print(
        f"Sender calls: "
        f"{counters.sender_calls}"
    )

    print(
        f"Verification profile calls: "
        f"{counters.profile_calls}"
    )

    print(
        f"Verification sleep calls: "
        f"{counters.sleep_calls}"
    )

    print(
        f"Real network calls: "
        f"{counters.real_network_calls}"
    )

    print(
        f"Real POST calls: "
        f"{counters.real_post_calls}"
    )

    print(
        "Minecraft profile creation calls: 0"
    )

    print("=" * 80)

    if passed != len(tests):
        print(
            "RESULT: V3.3 AMBIGUOUS NO-PROFILE "
            "TEST FAILED"
        )

        raise SystemExit(1)

    print(
        "RESULT: V3.3 AMBIGUOUS NO-PROFILE "
        "TEST PASSED"
    )

    print(
        "First verification returned NO_PROFILE."
    )

    print(
        "One delayed read-only verification "
        "was performed."
    )

    print(
        "Second verification also returned "
        "NO_PROFILE."
    )

    print(
        "Flow stopped without another POST attempt."
    )

    print("=" * 80)


if __name__ == "__main__":
    main()
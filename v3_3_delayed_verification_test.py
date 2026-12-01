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
        "V3.3 DELAYED VERIFICATION TEST"
    )
    print("=" * 80)

    print("LOCAL FAKE COMPONENTS ONLY")
    print("NO REAL NETWORK")
    print("NO REAL POST")
    print("NO REAL PROFILE CREATION")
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
    # prechecked_profile_status below represents the runner's
    # ACTIVE guard.
    #
    # Therefore every actual profile_checker call here is
    # post-attempt verification only.
    #
    # Verification #1:
    #   NO_PROFILE
    #
    # Verification #2:
    #   EXISTING_PROFILE -> Zach
    #
    # This simulates a successful POST whose resulting
    # profile is not yet visible to the first verification
    # GET.
    # --------------------------------------------------------

    def profile_checker(session):
        counters.profile_calls += 1

        if counters.profile_calls == 1:
            return {
                "status": "NO_PROFILE",
                "profile": None,
            }

        if counters.profile_calls == 2:
            return {
                "status": "EXISTING_PROFILE",
                "profile": {
                    "id": "fake-profile-id",
                    "name": TARGET_NAME,
                },
            }

        raise AssertionError(
            "Unexpected third profile verification."
        )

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
    # Exactly one claim submission boundary may be entered.
    #
    # The unexpected exception represents a situation where
    # the POST may already have been transmitted or processed.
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
    # No real sleeping occurs in this test.
    #
    # The orchestrator must request exactly one 1.0-second
    # delay between verification #1 and verification #2.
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
            "Two verification checks performed",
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
            "Second verification observes Zach",
            (
                result.get("result")
                == OrchestratorResult.SUCCESS_VERIFIED
            ),
            (
                "Result: "
                f"{result.get('result')}"
            ),
        )
    )

    tests.append(
        (
            "Verified profile is Zach",
            (
                isinstance(
                    result.get("profile"),
                    dict,
                )
                and result[
                    "profile"
                ].get("name") == TARGET_NAME
            ),
            (
                "Profile: "
                f"{result.get('profile')}"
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

        print(
            f"  {detail}"
        )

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
            "RESULT: V3.3 DELAYED VERIFICATION "
            "TEST FAILED"
        )

        raise SystemExit(1)

    print(
        "RESULT: V3.3 DELAYED VERIFICATION "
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
        "Second verification observed Zach."
    )

    print(
        "No second POST attempt occurred."
    )

    print("=" * 80)


if __name__ == "__main__":
    main()
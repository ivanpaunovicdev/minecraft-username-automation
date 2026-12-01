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


def run_ambiguous_no_profile_case():
    """
    Ambiguous POST outcome:

        verification #1 -> NO_PROFILE
        delay
        verification #2 -> NO_PROFILE
        STOP

    There must be:
    - exactly one sender call
    - exactly two profile checks
    - exactly one delay
    - no third verification
    """

    counters = Counters()

    session = {
        "minecraft_token":
            "FAKE_TOKEN_DO_NOT_USE",
    }

    latch = ClaimLatch()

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

        raise RuntimeError(
            "fake ambiguous post-send failure"
        )

    def fake_sleep(seconds):
        counters.sleep_calls += 1

        if counters.sleep_calls > 1:
            raise AssertionError(
                "Unexpected second verification delay."
            )

        if seconds != 1.0:
            raise AssertionError(
                f"Unexpected delay: {seconds}"
            )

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

    return counters, latch, result


def run_explicit_success_case():
    """
    Explicit SUCCESS response:

        POST -> SUCCESS
        verification #1 -> Zach
        SUCCESS_VERIFIED

    Explicit success must NOT receive the ambiguous
    verification retry behavior.

    There must be:
    - exactly one sender call
    - exactly one profile check
    - zero verification delays
    """

    counters = Counters()

    session = {
        "minecraft_token":
            "FAKE_TOKEN_DO_NOT_USE",
    }

    latch = ClaimLatch()

    def profile_checker(session):
        counters.profile_calls += 1

        if counters.profile_calls > 1:
            raise AssertionError(
                "Unexpected second profile verification "
                "for explicit SUCCESS."
            )

        return {
            "status": "EXISTING_PROFILE",
            "profile": {
                "id": "fake-profile-id",
                "name": TARGET_NAME,
            },
        }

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

    class FakeResponse:
        status_code = 201

        def json(self):
            return {
                "id": "fake-profile-id",
                "name": TARGET_NAME,
            }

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

        return FakeResponse()

    def fake_sleep(seconds):
        counters.sleep_calls += 1

        raise AssertionError(
            "Explicit SUCCESS must not request "
            "verification retry delay."
        )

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

    return counters, latch, result


def main():
    print("=" * 80)
    print(
        "V3.3 VERIFICATION RETRY BOUNDARIES TEST"
    )
    print("=" * 80)
    print("LOCAL FAKE COMPONENTS ONLY")
    print("NO REAL NETWORK")
    print("NO REAL POST")
    print("NO REAL PROFILE CREATION")
    print("=" * 80)
    print()

    tests = []

    # ========================================================
    # CASE 1
    # Ambiguous -> NO_PROFILE -> delay -> NO_PROFILE -> STOP
    # ========================================================

    (
        ambiguous,
        ambiguous_latch,
        ambiguous_result,
    ) = run_ambiguous_no_profile_case()

    tests.append(
        (
            "Ambiguous case availability exactly once",
            ambiguous.availability_calls == 1,
            f"Calls: {ambiguous.availability_calls}",
        )
    )

    tests.append(
        (
            "Ambiguous case sender exactly once",
            ambiguous.sender_calls == 1,
            f"Calls: {ambiguous.sender_calls}",
        )
    )

    tests.append(
        (
            "Ambiguous case latch consumed",
            ambiguous_latch.is_acquired() is True,
            (
                "Latch acquired: "
                f"{ambiguous_latch.is_acquired()}"
            ),
        )
    )

    tests.append(
        (
            "Ambiguous case exactly two verifications",
            ambiguous.profile_calls == 2,
            f"Calls: {ambiguous.profile_calls}",
        )
    )

    tests.append(
        (
            "Ambiguous case exactly one delay",
            ambiguous.sleep_calls == 1,
            f"Calls: {ambiguous.sleep_calls}",
        )
    )

    tests.append(
        (
            "Second NO_PROFILE stops",
            (
                ambiguous_result.get("result")
                == (
                    OrchestratorResult
                    .NO_PROFILE_AFTER_ATTEMPT
                )
            ),
            (
                "Result: "
                f"{ambiguous_result.get('result')}"
            ),
        )
    )

    tests.append(
        (
            "Ambiguous attempt remains consumed",
            ambiguous_result.get("attempted") is True,
            (
                "Attempted: "
                f"{ambiguous_result.get('attempted')}"
            ),
        )
    )

    # ========================================================
    # CASE 2
    # Explicit SUCCESS -> one verification only
    # ========================================================

    (
        success,
        success_latch,
        success_result,
    ) = run_explicit_success_case()

    tests.append(
        (
            "SUCCESS case availability exactly once",
            success.availability_calls == 1,
            f"Calls: {success.availability_calls}",
        )
    )

    tests.append(
        (
            "SUCCESS case sender exactly once",
            success.sender_calls == 1,
            f"Calls: {success.sender_calls}",
        )
    )

    tests.append(
        (
            "SUCCESS case latch consumed",
            success_latch.is_acquired() is True,
            (
                "Latch acquired: "
                f"{success_latch.is_acquired()}"
            ),
        )
    )

    tests.append(
        (
            "SUCCESS case exactly one verification",
            success.profile_calls == 1,
            f"Calls: {success.profile_calls}",
        )
    )

    tests.append(
        (
            "SUCCESS case has zero retry delays",
            success.sleep_calls == 0,
            f"Calls: {success.sleep_calls}",
        )
    )

    tests.append(
        (
            "SUCCESS case verifies Zach",
            (
                success_result.get("result")
                == OrchestratorResult.SUCCESS_VERIFIED
            ),
            (
                "Result: "
                f"{success_result.get('result')}"
            ),
        )
    )

    tests.append(
        (
            "SUCCESS case profile is Zach",
            (
                isinstance(
                    success_result.get("profile"),
                    dict,
                )
                and success_result[
                    "profile"
                ].get("name") == TARGET_NAME
            ),
            (
                "Profile: "
                f"{success_result.get('profile')}"
            ),
        )
    )

    # ========================================================
    # GLOBAL SAFETY ASSERTIONS
    # ========================================================

    tests.append(
        (
            "No case sent a second POST",
            (
                ambiguous.sender_calls == 1
                and success.sender_calls == 1
            ),
            (
                "Ambiguous sender: "
                f"{ambiguous.sender_calls}; "
                "SUCCESS sender: "
                f"{success.sender_calls}"
            ),
        )
    )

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

    print()
    print("Ambiguous case:")
    print(
        f"  Sender calls: "
        f"{ambiguous.sender_calls}"
    )
    print(
        f"  Verification calls: "
        f"{ambiguous.profile_calls}"
    )
    print(
        f"  Sleep calls: "
        f"{ambiguous.sleep_calls}"
    )

    print()
    print("Explicit SUCCESS case:")
    print(
        f"  Sender calls: "
        f"{success.sender_calls}"
    )
    print(
        f"  Verification calls: "
        f"{success.profile_calls}"
    )
    print(
        f"  Sleep calls: "
        f"{success.sleep_calls}"
    )

    print()
    print("Real network calls: 0")
    print("Real POST calls: 0")
    print("Minecraft profile creation calls: 0")
    print("=" * 80)

    if passed != len(tests):
        raise SystemExit(1)

    print(
        "RESULT: V3.3 VERIFICATION RETRY "
        "BOUNDARIES TEST PASSED"
    )
    print(
        "Ambiguous verification retry is capped "
        "at one delayed GET."
    )
    print(
        "Explicit SUCCESS receives no unnecessary "
        "verification retry."
    )
    print(
        "No second POST attempt occurred."
    )
    print("=" * 80)


if __name__ == "__main__":
    main()
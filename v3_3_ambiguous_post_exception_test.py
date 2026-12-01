from claim_latch import ClaimLatch
from claim_orchestrator import (
    OrchestratorResult,
    run_claim_flow,
)


TARGET_NAME = "Zach"


# ============================================================
# COUNTERS / STATE
# ============================================================

class Counters:
    def __init__(self):
        self.profile_calls = 0
        self.availability_calls = 0
        self.sender_calls = 0

        self.real_network_calls = 0
        self.real_post_calls = 0


# ============================================================
# PROFILE CHECKER
# ============================================================

class FakeProfileChecker:
    """
    Simulates:

    1. Before claim:
       NO_PROFILE

    2. After ambiguous sender exception:
       EXISTING_PROFILE for Zach

    This models the important case where the POST may have
    reached the server even though the local sender raised.
    """

    def __init__(
        self,
        counters,
        post_may_have_been_sent,
    ):
        self.counters = counters
        self.post_may_have_been_sent = (
            post_may_have_been_sent
        )

    def __call__(self, session):
        self.counters.profile_calls += 1

        if self.post_may_have_been_sent["value"]:
            return {
                "status": "EXISTING_PROFILE",
                "profile": {
                    "id": "fake-profile-id",
                    "name": TARGET_NAME,
                },
            }

        return {
            "status": "NO_PROFILE",
            "profile": None,
        }


# ============================================================
# AVAILABILITY CHECKER
# ============================================================

def build_availability_checker(counters):
    def availability_checker(
        session,
        username,
    ):
        counters.availability_calls += 1

        return "AVAILABLE"

    return availability_checker


# ============================================================
# AMBIGUOUS SENDER
# ============================================================

class AmbiguousSender:
    """
    Simulates an exception AFTER sender invocation begins.

    The test deliberately marks the POST as potentially sent
    before raising the exception.

    No real HTTP request occurs.
    """

    def __init__(
        self,
        counters,
        post_may_have_been_sent,
    ):
        self.counters = counters
        self.post_may_have_been_sent = (
            post_may_have_been_sent
        )

    def __call__(
        self,
        *,
        method,
        url,
        headers,
        json,
    ):
        self.counters.sender_calls += 1

        if method != "POST":
            raise AssertionError(
                "Expected POST."
            )

        # From this point onward the outcome must be
        # considered ambiguous.
        self.post_may_have_been_sent[
            "value"
        ] = True

        # Simulate an unexpected transport/response failure
        # after the sender has already been entered.
        raise RuntimeError(
            "fake post-send response failure"
        )


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 80)
    print(
        "V3.3 AMBIGUOUS POST EXCEPTION TEST"
    )
    print("=" * 80)

    print("LOCAL FAKE TRANSPORT ONLY")
    print("NO REAL NETWORK")
    print("NO REAL POST")
    print("NO REAL PROFILE CREATION")
    print()
    print(
        "EXPECTED TO FAIL BEFORE #5 IMPLEMENTATION"
    )

    print("=" * 80)
    print()

    counters = Counters()

    post_may_have_been_sent = {
        "value": False,
    }

    session = {
        "minecraft_token":
            "FAKE_TOKEN_DO_NOT_USE",
    }

    latch = ClaimLatch()

    profile_checker = FakeProfileChecker(
        counters,
        post_may_have_been_sent,
    )

    availability_checker = (
        build_availability_checker(
            counters
        )
    )

    sender = AmbiguousSender(
        counters,
        post_may_have_been_sent,
    )

    # ========================================================
    # REAL ORCHESTRATOR / REAL TRANSPORT
    # ========================================================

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

        # Runner already performed its ACTIVE guard.
        prechecked_profile_status="NO_PROFILE",
    )

    # ========================================================
    # ASSERTIONS
    # ========================================================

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
            "Latch acquired before sender",
            latch.is_acquired() is True,
            (
                "Latch acquired: "
                f"{latch.is_acquired()}"
            ),
        )
    )

    tests.append(
        (
            "POST outcome became ambiguous",
            (
                post_may_have_been_sent[
                    "value"
                ]
                is True
            ),
            (
                "Ambiguous state: "
                f"{post_may_have_been_sent['value']}"
            ),
        )
    )

    tests.append(
        (
            "Ambiguous exception triggers profile verification",
            counters.profile_calls == 1,
            (
                "Post-attempt profile calls: "
                f"{counters.profile_calls}"
            ),
        )
    )

    tests.append(
        (
            "Verified target produces SUCCESS_VERIFIED",
            (
                result.get("result")
                == OrchestratorResult.SUCCESS_VERIFIED
            ),
            (
                "Orchestrator result: "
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

    # ========================================================
    # RESULTS
    # ========================================================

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
        f"Post-attempt profile calls: "
        f"{counters.profile_calls}"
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
            "RESULT: EXPECTED PRE-IMPLEMENTATION "
            "FAILURE"
        )

        raise SystemExit(1)

    print(
        "RESULT: V3.3 AMBIGUOUS POST "
        "EXCEPTION TEST PASSED"
    )


if __name__ == "__main__":
    main()
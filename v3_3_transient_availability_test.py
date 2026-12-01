from claim_latch import ClaimLatch
from claim_orchestrator import (
    OrchestratorResult,
    run_claim_flow,
)
from claim_policy import (
    ClaimAction,
    decide_claim_action,
)


TARGET_NAME = "Zach"


# ============================================================
# COUNTERS
# ============================================================

class Counters:
    def __init__(self):
        self.profile_calls = 0
        self.availability_calls = 0
        self.sender_calls = 0

        self.real_network_calls = 0
        self.real_post_calls = 0


# ============================================================
# FAKES
# ============================================================

def build_profile_checker(counters):
    def fake_profile_checker(session):
        counters.profile_calls += 1

        return {
            "status": "NO_PROFILE",
            "profile": None,
        }

    return fake_profile_checker


def build_availability_checker(
    counters,
    status,
):
    def fake_availability_checker(
        session,
        username,
    ):
        counters.availability_calls += 1

        return status

    return fake_availability_checker


def build_forbidden_sender(counters):
    def forbidden_sender(**kwargs):
        counters.sender_calls += 1
        counters.real_post_calls += 1

        raise AssertionError(
            "Sender must never be reached for "
            "TRANSIENT_ERROR."
        )

    return forbidden_sender


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 76)
    print(
        "V3.3 TRANSIENT AVAILABILITY POLICY TEST"
    )
    print("=" * 76)

    print(
        "LOCAL TEST - NO NETWORK"
    )

    print(
        "NO PROFILE CREATION"
    )

    print(
        "EXPECTED TO FAIL BEFORE #4 IMPLEMENTATION"
    )

    print("=" * 76)
    print()

    counters = Counters()

    session = {
        "minecraft_token":
            "FAKE_MINECRAFT_TOKEN",
    }

    latch = ClaimLatch()

    profile_checker = build_profile_checker(
        counters
    )

    availability_checker = (
        build_availability_checker(
            counters,
            "TRANSIENT_ERROR",
        )
    )

    sender = build_forbidden_sender(
        counters
    )

    # ========================================================
    # PURE POLICY CHECK
    # ========================================================

    policy_action = decide_claim_action(
        window_state="ACTIVE",
        profile_status="NO_PROFILE",
        availability="TRANSIENT_ERROR",
    )

    # ========================================================
    # ORCHESTRATOR CHECK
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

        # Runner V3 already performs the ACTIVE
        # profile guard once before scheduled polls.
        prechecked_profile_status="NO_PROFILE",
    )

    # ========================================================
    # ASSERTIONS
    # ========================================================

    tests = []

    tests.append(
        (
            "TRANSIENT_ERROR policy returns WAIT",
            policy_action == ClaimAction.WAIT,
            (
                "Policy action: "
                f"{policy_action.value}"
            ),
        )
    )

    tests.append(
        (
            "Orchestrator returns WAIT",
            (
                result.get("result")
                == OrchestratorResult.WAIT
            ),
            (
                "Orchestrator result: "
                f"{result.get('result')}"
            ),
        )
    )

    tests.append(
        (
            "No claim attempt consumed",
            result.get("attempted") is False,
            (
                "Attempted: "
                f"{result.get('attempted')}"
            ),
        )
    )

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
            "Prechecked profile avoids extra profile GET",
            counters.profile_calls == 0,
            (
                "Profile calls: "
                f"{counters.profile_calls}"
            ),
        )
    )

    tests.append(
        (
            "Sender never invoked",
            counters.sender_calls == 0,
            (
                "Sender calls: "
                f"{counters.sender_calls}"
            ),
        )
    )

    tests.append(
        (
            "Latch remains unacquired",
            latch.is_acquired() is False,
            (
                "Latch acquired: "
                f"{latch.is_acquired()}"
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

    print("=" * 76)
    print("SUMMARY")
    print("=" * 76)

    print(
        f"Passed: {passed}/{len(tests)}"
    )

    print(
        f"Failed: {len(tests) - passed}"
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

    print("=" * 76)

    if passed != len(tests):
        print(
            "RESULT: EXPECTED PRE-IMPLEMENTATION "
            "FAILURE"
        )

        raise SystemExit(1)

    print(
        "RESULT: V3.3 TRANSIENT AVAILABILITY "
        "POLICY TEST PASSED"
    )


if __name__ == "__main__":
    main()
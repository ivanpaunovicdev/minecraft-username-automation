from claim import ClaimStatus
from claim_latch import ClaimLatch
from claim_outcome import (
    OutcomeAction,
    decide_outcome_action,
    evaluate_profile_verification,
)
from claim_policy import (
    ClaimAction,
    decide_claim_action,
)


def simulate_flow(
    *,
    name,
    window_state,
    profile_status,
    availability,
    claim_status=None,
    verified_profile_status=None,
    verified_profile_name=None,
):
    """
    Simulates the complete critical claim flow.

    NO network activity.
    NO Minecraft requests.
    """

    print()
    print("-" * 68)
    print(name)
    print("-" * 68)

    # ------------------------------------------------
    # 1. POLICY
    # ------------------------------------------------

    action = decide_claim_action(
        window_state=window_state,
        profile_status=profile_status,
        availability=availability,
    )

    print(f"Policy action:       {action.value}")

    if action == ClaimAction.WAIT:
        print("Final state:         WAIT")

        return {
            "result": "WAIT",
            "attempted": False,
        }

    if action == ClaimAction.STOP:
        print("Final state:         STOP")

        return {
            "result": "STOP",
            "attempted": False,
        }

    # ------------------------------------------------
    # 2. SINGLE-ATTEMPT LATCH
    # ------------------------------------------------

    latch = ClaimLatch()

    acquired = latch.acquire(
        f"simulation:{name}"
    )

    if not acquired:
        print("Final state:         LATCH_BLOCKED")

        return {
            "result": "LATCH_BLOCKED",
            "attempted": False,
        }

    print("Latch:               ACQUIRED")

    # ------------------------------------------------
    # 3. SIMULATED CLAIM TRANSPORT
    # ------------------------------------------------

    if claim_status is None:
        print(
            "Final state:         "
            "MISSING_CLAIM_RESULT"
        )

        return {
            "result": "MISSING_CLAIM_RESULT",
            "attempted": True,
        }

    print(
        f"Fake claim result:   {claim_status}"
    )

    # ------------------------------------------------
    # 4. OUTCOME POLICY
    # ------------------------------------------------

    outcome_action = decide_outcome_action(
        claim_status
    )

    print(
        f"Outcome action:      "
        f"{outcome_action.value}"
    )

    if outcome_action == OutcomeAction.STOP:
        print("Final state:         STOP")

        return {
            "result": "STOP",
            "attempted": True,
        }

    # ------------------------------------------------
    # 5. PROFILE VERIFICATION
    # ------------------------------------------------

    verification = evaluate_profile_verification(
        verified_profile_status,
        verified_profile_name,
        "Zach",
    )

    print(
        f"Verified profile:    "
        f"{verified_profile_status}"
    )

    print(
        f"Verified name:       "
        f"{verified_profile_name or 'NONE'}"
    )

    print(
        f"Verification result: "
        f"{verification['result']}"
    )

    print(
        f"Final state:         "
        f"{verification['action'].value}"
    )

    return {
        "result": verification["result"],
        "attempted": True,
        "action": verification["action"],
    }


TESTS = [
    {
        "name": "Target still taken",
        "window_state": "ACTIVE",
        "profile_status": "NO_PROFILE",
        "availability": "DUPLICATE",
        "expected": "WAIT",
        "expected_attempted": False,
    },
    {
        "name": "Available + success + verified",
        "window_state": "ACTIVE",
        "profile_status": "NO_PROFILE",
        "availability": "AVAILABLE",
        "claim_status": ClaimStatus.SUCCESS,
        "verified_profile_status": "EXISTING_PROFILE",
        "verified_profile_name": "Zach",
        "expected": "SUCCESS_VERIFIED",
        "expected_attempted": True,
    },
    {
        "name": "Timeout but server created profile",
        "window_state": "ACTIVE",
        "profile_status": "NO_PROFILE",
        "availability": "AVAILABLE",
        "claim_status": "TIMEOUT",
        "verified_profile_status": "EXISTING_PROFILE",
        "verified_profile_name": "Zach",
        "expected": "SUCCESS_VERIFIED",
        "expected_attempted": True,
    },
    {
        "name": "Timeout and profile still absent",
        "window_state": "ACTIVE",
        "profile_status": "NO_PROFILE",
        "availability": "AVAILABLE",
        "claim_status": "TIMEOUT",
        "verified_profile_status": "NO_PROFILE",
        "verified_profile_name": None,
        "expected": "NO_PROFILE_AFTER_ATTEMPT",
        "expected_attempted": True,
    },
    {
        "name": "Connection error but profile created",
        "window_state": "ACTIVE",
        "profile_status": "NO_PROFILE",
        "availability": "AVAILABLE",
        "claim_status": "CONNECTION_ERROR",
        "verified_profile_status": "EXISTING_PROFILE",
        "verified_profile_name": "Zach",
        "expected": "SUCCESS_VERIFIED",
        "expected_attempted": True,
    },
    {
        "name": "Server 5xx but profile created",
        "window_state": "ACTIVE",
        "profile_status": "NO_PROFILE",
        "availability": "AVAILABLE",
        "claim_status": ClaimStatus.SERVER_ERROR,
        "verified_profile_status": "EXISTING_PROFILE",
        "verified_profile_name": "Zach",
        "expected": "SUCCESS_VERIFIED",
        "expected_attempted": True,
    },
    {
        "name": "Duplicate returned by claim",
        "window_state": "ACTIVE",
        "profile_status": "NO_PROFILE",
        "availability": "AVAILABLE",
        "claim_status": ClaimStatus.DUPLICATE,
        "expected": "STOP",
        "expected_attempted": True,
    },
    {
        "name": "Rate limited during claim",
        "window_state": "ACTIVE",
        "profile_status": "NO_PROFILE",
        "availability": "AVAILABLE",
        "claim_status": ClaimStatus.RATE_LIMITED,
        "expected": "STOP",
        "expected_attempted": True,
    },
    {
        "name": "Auth failure during claim",
        "window_state": "ACTIVE",
        "profile_status": "NO_PROFILE",
        "availability": "AVAILABLE",
        "claim_status": ClaimStatus.AUTH_ERROR,
        "expected": "STOP",
        "expected_attempted": True,
    },
    {
        "name": "Wrong profile after success",
        "window_state": "ACTIVE",
        "profile_status": "NO_PROFILE",
        "availability": "AVAILABLE",
        "claim_status": ClaimStatus.SUCCESS,
        "verified_profile_status": "EXISTING_PROFILE",
        "verified_profile_name": "SomethingElse",
        "expected": "UNEXPECTED_PROFILE",
        "expected_attempted": True,
    },
    {
        "name": "Before drop even if available",
        "window_state": "BEFORE",
        "profile_status": "NO_PROFILE",
        "availability": "AVAILABLE",
        "expected": "WAIT",
        "expected_attempted": False,
    },
    {
        "name": "Expired window",
        "window_state": "EXPIRED",
        "profile_status": "NO_PROFILE",
        "availability": "AVAILABLE",
        "expected": "STOP",
        "expected_attempted": False,
    },
    {
        "name": "Existing profile blocks initial claim",
        "window_state": "ACTIVE",
        "profile_status": "EXISTING_PROFILE",
        "availability": "AVAILABLE",
        "expected": "STOP",
        "expected_attempted": False,
    },
]


def test_duplicate_latch():
    print()
    print("-" * 68)
    print("Duplicate latch integration")
    print("-" * 68)

    latch = ClaimLatch()

    first = latch.acquire(
        "integration_first"
    )

    second = latch.acquire(
        "integration_second"
    )

    print(
        f"First authorization:  {first}"
    )

    print(
        f"Second authorization: {second}"
    )

    return first is True and second is False


def main():
    print("=" * 68)
    print("PROFILEDROP - SIMULATED LIVE FLOW")
    print("=" * 68)
    print("FULL LOCAL INTEGRATION TEST")
    print("NO NETWORK / NO MINECRAFT REQUESTS")
    print("=" * 68)

    passed = 0

    for index, test in enumerate(TESTS, start=1):
        data = dict(test)

        expected = data.pop("expected")
        expected_attempted = data.pop(
            "expected_attempted"
        )

        result = simulate_flow(**data)

        actual = result["result"]
        attempted = result["attempted"]

        ok = (
            actual == expected
            and attempted == expected_attempted
        )

        print()
        print(
            f"Expected result:      {expected}"
        )

        print(
            f"Actual result:        {actual}"
        )

        print(
            f"Expected attempted:   "
            f"{expected_attempted}"
        )

        print(
            f"Actual attempted:     "
            f"{attempted}"
        )

        print(
            f"TEST {index:02d}:            "
            f"{'PASS' if ok else 'FAIL'}"
        )

        if ok:
            passed += 1

    # ------------------------------------------------
    # DUPLICATE ATTEMPT INTEGRATION
    # ------------------------------------------------

    latch_ok = test_duplicate_latch()

    print(
        f"Latch integration:    "
        f"{'PASS' if latch_ok else 'FAIL'}"
    )

    if latch_ok:
        passed += 1

    total = len(TESTS) + 1
    failed = total - passed

    print()
    print("=" * 68)
    print("FINAL SUMMARY")
    print("=" * 68)

    print(f"Passed: {passed}/{total}")
    print(f"Failed: {failed}")

    print()

    if failed == 0:
        print(
            "RESULT: SIMULATED LIVE FLOW PASSED"
        )
    else:
        print(
            "RESULT: SIMULATED LIVE FLOW FAILED"
        )

    print("=" * 68)

    print(
        "No real claim transport was used."
    )

    print(
        "No Minecraft profile request was sent."
    )

    print(
        "No automatic POST retry was performed."
    )

    print("=" * 68)


if __name__ == "__main__":
    main()
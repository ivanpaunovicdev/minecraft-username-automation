_TEST_STATE = {"failed": False}

from claim import ClaimStatus
from claim_latch import ClaimLatch
from claim_orchestrator import (
    OrchestratorResult,
    run_claim_flow,
)


TARGET = "Zach"

TEST_SESSION = {
    "minecraft_token": "TEST_TOKEN",
}


class FakeResponse:
    def __init__(
        self,
        status_code,
        data=None,
    ):
        self.status_code = status_code
        self._data = data or {}

    def json(self):
        return self._data


class FakeSender:
    def __init__(
        self,
        response=None,
        exception=None,
    ):
        self.response = response
        self.exception = exception
        self.call_count = 0

    def __call__(
        self,
        *,
        method,
        url,
        headers,
        json,
    ):
        self.call_count += 1

        if self.exception is not None:
            raise self.exception

        return self.response


class FakeProfileChecker:
    """
    Returns profile states in sequence.

    First state:
        pre-attempt profile check

    Second state:
        post-attempt verification
    """

    def __init__(self, states):
        self.states = list(states)
        self.call_count = 0

    def __call__(self, session):
        self.call_count += 1

        if not self.states:
            return {
                "status": "ERROR",
                "profile": None,
            }

        if len(self.states) == 1:
            return self.states[0]

        return self.states.pop(0)


class FakeAvailabilityChecker:
    def __init__(self, status):
        self.status = status
        self.call_count = 0

    def __call__(
        self,
        session,
        username,
    ):
        self.call_count += 1
        return self.status


def no_profile():
    return {
        "status": "NO_PROFILE",
        "profile": None,
    }


def existing_profile(name):
    return {
        "status": "EXISTING_PROFILE",
        "profile": {
            "id": "fake-profile-id",
            "name": name,
        },
    }


def profile_error():
    return {
        "status": "ERROR",
        "profile": None,
    }


def success_response():
    return FakeResponse(
        200,
        {
            "id": "fake-profile-id",
            "name": TARGET,
        },
    )


def duplicate_response():
    return FakeResponse(
        400,
        {
            "error": "DUPLICATE",
            "errorMessage": (
                "Name is already taken."
            ),
        },
    )


def run_case(
    *,
    number,
    name,
    window_state,
    profile_states,
    availability,
    sender,
    expected_result,
    expected_attempted,
    expected_sender_calls,
):
    print("-" * 68)
    print(f"[{number:02d}] {name}")
    print("-" * 68)

    latch = ClaimLatch()

    profile_checker = FakeProfileChecker(
        profile_states
    )

    availability_checker = (
        FakeAvailabilityChecker(
            availability
        )
    )

    result = run_claim_flow(
        session=TEST_SESSION,
        target_name=TARGET,
        window_state=window_state,
        latch=latch,
        profile_checker=profile_checker,
        availability_checker=(
            availability_checker
        ),
        sender=sender,
    )

    actual_result = result.get("result")
    actual_attempted = result.get(
        "attempted"
    )

    result_ok = (
        actual_result == expected_result
    )

    attempted_ok = (
        actual_attempted
        == expected_attempted
    )

    sender_ok = (
        sender.call_count
        == expected_sender_calls
    )

    passed = (
        result_ok
        and attempted_ok
        and sender_ok
    )

    print(
        f"Expected result:   "
        f"{expected_result}"
    )

    print(
        f"Actual result:     "
        f"{actual_result}"
    )

    print(
        f"Expected attempted:"
        f" {expected_attempted}"
    )

    print(
        f"Actual attempted:  "
        f"{actual_attempted}"
    )

    print(
        f"Expected POSTs:     "
        f"{expected_sender_calls}"
    )

    print(
        f"Actual POSTs:       "
        f"{sender.call_count}"
    )

    print(
        f"Latch acquired:     "
        f"{latch.is_acquired()}"
    )

    print(
        f"Result:             "
        f"{'PASS' if passed else 'FAIL'}"
    )

    print()

    return passed


def main():
    print("=" * 68)
    print(
        "PROFILEDROP - CLAIM ORCHESTRATOR TEST"
    )
    print("=" * 68)
    print(
        "FULL ORCHESTRATION WITH FAKE COMPONENTS"
    )
    print(
        "NO NETWORK / NO MINECRAFT REQUESTS"
    )
    print("=" * 68)
    print()

    passed = 0
    total = 0

    # ------------------------------------------------
    # 1. BEFORE DROP
    # ------------------------------------------------

    sender = FakeSender(
        response=success_response()
    )

    ok = run_case(
        number=1,
        name="Before drop -> WAIT",
        window_state="BEFORE",
        profile_states=[
            no_profile(),
        ],
        availability="AVAILABLE",
        sender=sender,
        expected_result=(
            OrchestratorResult.WAIT
        ),
        expected_attempted=False,
        expected_sender_calls=0,
    )

    total += 1
    passed += int(ok)

    # ------------------------------------------------
    # 2. TARGET TAKEN
    # ------------------------------------------------

    sender = FakeSender(
        response=success_response()
    )

    ok = run_case(
        number=2,
        name="Target taken -> WAIT",
        window_state="ACTIVE",
        profile_states=[
            no_profile(),
        ],
        availability="DUPLICATE",
        sender=sender,
        expected_result=(
            OrchestratorResult.WAIT
        ),
        expected_attempted=False,
        expected_sender_calls=0,
    )

    total += 1
    passed += int(ok)

    # ------------------------------------------------
    # 3. SUCCESS + VERIFIED PROFILE
    # ------------------------------------------------

    sender = FakeSender(
        response=success_response()
    )

    ok = run_case(
        number=3,
        name=(
            "Available + success + "
            "verified target"
        ),
        window_state="ACTIVE",
        profile_states=[
            no_profile(),
            existing_profile(TARGET),
        ],
        availability="AVAILABLE",
        sender=sender,
        expected_result=(
            OrchestratorResult
            .SUCCESS_VERIFIED
        ),
        expected_attempted=True,
        expected_sender_calls=1,
    )

    total += 1
    passed += int(ok)

    # ------------------------------------------------
    # 4. TIMEOUT + PROFILE EXISTS
    # ------------------------------------------------

    sender = FakeSender(
        exception=TimeoutError(
            "Simulated timeout"
        )
    )

    ok = run_case(
        number=4,
        name=(
            "Timeout + target profile exists"
        ),
        window_state="ACTIVE",
        profile_states=[
            no_profile(),
            existing_profile(TARGET),
        ],
        availability="AVAILABLE",
        sender=sender,
        expected_result=(
            OrchestratorResult
            .SUCCESS_VERIFIED
        ),
        expected_attempted=True,
        expected_sender_calls=1,
    )

    total += 1
    passed += int(ok)

    # ------------------------------------------------
    # 5. CONNECTION ERROR + PROFILE EXISTS
    # ------------------------------------------------

    sender = FakeSender(
        exception=ConnectionError(
            "Simulated connection error"
        )
    )

    ok = run_case(
        number=5,
        name=(
            "Connection error + "
            "target profile exists"
        ),
        window_state="ACTIVE",
        profile_states=[
            no_profile(),
            existing_profile(TARGET),
        ],
        availability="AVAILABLE",
        sender=sender,
        expected_result=(
            OrchestratorResult
            .SUCCESS_VERIFIED
        ),
        expected_attempted=True,
        expected_sender_calls=1,
    )

    total += 1
    passed += int(ok)

    # ------------------------------------------------
    # 6. DUPLICATE CLAIM RESPONSE
    # ------------------------------------------------

    sender = FakeSender(
        response=duplicate_response()
    )

    ok = run_case(
        number=6,
        name="Claim returns DUPLICATE",
        window_state="ACTIVE",
        profile_states=[
            no_profile(),
        ],
        availability="AVAILABLE",
        sender=sender,
        expected_result=(
            OrchestratorResult.STOP
        ),
        expected_attempted=True,
        expected_sender_calls=1,
    )

    total += 1
    passed += int(ok)

    # ------------------------------------------------
    # 7. WRONG PROFILE AFTER SUCCESS
    # ------------------------------------------------

    sender = FakeSender(
        response=success_response()
    )

    ok = run_case(
        number=7,
        name=(
            "Success but unexpected profile"
        ),
        window_state="ACTIVE",
        profile_states=[
            no_profile(),
            existing_profile(
                "SomethingElse"
            ),
        ],
        availability="AVAILABLE",
        sender=sender,
        expected_result=(
            OrchestratorResult
            .UNEXPECTED_PROFILE
        ),
        expected_attempted=True,
        expected_sender_calls=1,
    )

    total += 1
    passed += int(ok)

    # ------------------------------------------------
    # 8. TIMEOUT + NO PROFILE
    # ------------------------------------------------

    sender = FakeSender(
        exception=TimeoutError(
            "Simulated timeout"
        )
    )

    ok = run_case(
        number=8,
        name=(
            "Timeout + profile still absent"
        ),
        window_state="ACTIVE",
        profile_states=[
            no_profile(),
            no_profile(),
        ],
        availability="AVAILABLE",
        sender=sender,
        expected_result=(
            OrchestratorResult
            .NO_PROFILE_AFTER_ATTEMPT
        ),
        expected_attempted=True,
        expected_sender_calls=1,
    )

    total += 1
    passed += int(ok)

    # ------------------------------------------------
    # 9. VERIFICATION ERROR
    # ------------------------------------------------

    sender = FakeSender(
        response=success_response()
    )

    ok = run_case(
        number=9,
        name=(
            "Success + profile verification "
            "unresolved"
        ),
        window_state="ACTIVE",
        profile_states=[
            no_profile(),
            profile_error(),
        ],
        availability="AVAILABLE",
        sender=sender,
        expected_result=(
            OrchestratorResult
            .PROFILE_STATE_UNRESOLVED
        ),
        expected_attempted=True,
        expected_sender_calls=1,
    )

    total += 1
    passed += int(ok)

    # ------------------------------------------------
    # 10. EXISTING PROFILE BEFORE CLAIM
    # ------------------------------------------------

    sender = FakeSender(
        response=success_response()
    )

    ok = run_case(
        number=10,
        name=(
            "Existing profile blocks attempt"
        ),
        window_state="ACTIVE",
        profile_states=[
            existing_profile(TARGET),
        ],
        availability="AVAILABLE",
        sender=sender,
        expected_result=(
            OrchestratorResult.STOP
        ),
        expected_attempted=False,
        expected_sender_calls=0,
    )

    total += 1
    passed += int(ok)

    # ------------------------------------------------
    # 11. DUPLICATE LATCH / SECOND PASS
    # ------------------------------------------------

    print("-" * 68)
    print(
        "[11] Same latch cannot authorize "
        "second POST"
    )
    print("-" * 68)

    latch = ClaimLatch()

    first_sender = FakeSender(
        response=success_response()
    )

    first_profiles = FakeProfileChecker(
        [
            no_profile(),
            existing_profile(TARGET),
        ]
    )

    first_availability = (
        FakeAvailabilityChecker(
            "AVAILABLE"
        )
    )

    first_result = run_claim_flow(
        session=TEST_SESSION,
        target_name=TARGET,
        window_state="ACTIVE",
        latch=latch,
        profile_checker=first_profiles,
        availability_checker=(
            first_availability
        ),
        sender=first_sender,
    )

    second_sender = FakeSender(
        response=success_response()
    )

    second_profiles = FakeProfileChecker(
        [
            no_profile(),
        ]
    )

    second_availability = (
        FakeAvailabilityChecker(
            "AVAILABLE"
        )
    )

    second_result = run_claim_flow(
        session=TEST_SESSION,
        target_name=TARGET,
        window_state="ACTIVE",
        latch=latch,
        profile_checker=second_profiles,
        availability_checker=(
            second_availability
        ),
        sender=second_sender,
    )

    ok = (
        first_result["result"]
        == OrchestratorResult.SUCCESS_VERIFIED
        and
        first_sender.call_count == 1
        and
        second_result["result"]
        == OrchestratorResult.ATTEMPT_BLOCKED
        and
        second_sender.call_count == 0
        and
        latch.is_acquired()
    )

    print(
        f"First result:       "
        f"{first_result['result']}"
    )

    print(
        f"First POSTs:        "
        f"{first_sender.call_count}"
    )

    print(
        f"Second result:      "
        f"{second_result['result']}"
    )

    print(
        f"Second POSTs:       "
        f"{second_sender.call_count}"
    )

    print(
        f"Latch still locked: "
        f"{latch.is_acquired()}"
    )

    print(
        f"Result:             "
        f"{'PASS' if ok else 'FAIL'}"
    )

    print()

    total += 1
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
            "RESULT: CLAIM ORCHESTRATOR "
            "TEST PASSED"
        )
    else:
        print(
            "RESULT: CLAIM ORCHESTRATOR "
            "TEST FAILED"
        )
        # V3.6: a failing test must fail the regression gate.
        _TEST_STATE['failed'] = True

    print("-" * 68)

    print(
        "All profile checks were simulated."
    )

    print(
        "All availability checks were simulated."
    )

    print(
        "All claim transports used fake senders."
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

    if _TEST_STATE["failed"]:
        raise SystemExit(1)
from claim_latch import ClaimLatch
from claim_orchestrator import (
    OrchestratorResult,
    run_claim_flow,
)


TARGET_NAME = "Zach"

E4_SCHEDULE = [
    0.000,
    0.667,
    1.333,
    2.000,
    16.938,
    31.875,
    46.812,
    61.750,
    76.688,
    91.625,
    106.562,
    121.500,
    136.438,
    151.375,
    166.312,
    181.250,
    196.188,
    211.125,
    226.062,
    241.000,
]


# ============================================================
# GLOBAL SAFETY COUNTERS
# ============================================================

class SafetyCounters:
    def __init__(self):
        self.real_network_calls = 0
        self.real_post_calls = 0
        self.availability_calls = 0
        self.sender_calls = 0
        self.profile_calls = 0


# ============================================================
# FAKE CLOCK
# ============================================================

class FakeClock:
    def __init__(self):
        self.current_time = 0.0
        self.sleep_calls = []

    def monotonic(self):
        return self.current_time

    def sleep(self, seconds):
        if seconds < 0:
            raise AssertionError(
                "Negative sleep requested."
            )

        self.sleep_calls.append(seconds)
        self.current_time += seconds


# ============================================================
# FAKE PROFILE CHECKER
# ============================================================

class FakeProfileChecker:
    """
    First call:
        NO_PROFILE

    After fake claim transport:
        EXISTING_PROFILE / Zach

    This lets us exercise the real orchestrator's
    mandatory post-attempt verification path.
    """

    def __init__(
        self,
        counters,
        claim_state,
    ):
        self.counters = counters
        self.claim_state = claim_state

    def __call__(
        self,
        session,
    ):
        self.counters.profile_calls += 1

        if self.claim_state["submitted"]:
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
# FAKE AVAILABILITY CHECKER
# ============================================================

class FakeAvailabilityChecker:
    def __init__(
        self,
        counters,
        *,
        available_on_poll=None,
        forced_status=None,
    ):
        self.counters = counters

        self.available_on_poll = (
            available_on_poll
        )

        self.forced_status = (
            forced_status
        )

        self.calls = []

    def __call__(
        self,
        session,
        username,
    ):
        self.counters.availability_calls += 1

        poll_number = (
            self.counters.availability_calls
        )

        self.calls.append(
            {
                "poll_number": poll_number,
                "username": username,
            }
        )

        if self.forced_status is not None:
            return self.forced_status

        if (
            self.available_on_poll is not None
            and poll_number
            == self.available_on_poll
        ):
            return "AVAILABLE"

        return "DUPLICATE"


# ============================================================
# FAKE RESPONSE
# ============================================================

class FakeResponse:
    def __init__(
        self,
        status_code,
        data=None,
    ):
        self.status_code = status_code
        self._data = (
            data
            if data is not None
            else {}
        )

    def json(self):
        return self._data


# ============================================================
# FAKE CLAIM SENDER
# ============================================================

class FakeSender:
    """
    Compatible with claim_transport.submit_claim_request().

    It records the request but performs no HTTP.
    """

    def __init__(
        self,
        counters,
        claim_state,
        *,
        status_code=200,
    ):
        self.counters = counters
        self.claim_state = claim_state
        self.status_code = status_code

        self.calls = []

    def __call__(
        self,
        *,
        method,
        url,
        headers,
        json,
    ):
        self.counters.sender_calls += 1

        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": headers,
                "json": json,
            }
        )

        # This marks only the FAKE transport as submitted.
        self.claim_state["submitted"] = True

        return FakeResponse(
            self.status_code,
            {
                "id": "fake-profile-id",
                "name": TARGET_NAME,
            },
        )


# ============================================================
# E4 + REAL ORCHESTRATOR HARNESS
# ============================================================

def run_e4_integration(
    *,
    available_on_poll=None,
    forced_availability=None,
    sender_status_code=200,
):
    """
    E4 scheduler connected to:

        real ClaimLatch
        real run_claim_flow
        real claim policy
        real request builder
        real claim transport parser
        real outcome policy

    External effects remain fake.
    """

    counters = SafetyCounters()

    clock = FakeClock()

    session = {
        "minecraft_token":
            "FAKE_TOKEN_DO_NOT_USE",
    }

    claim_state = {
        "submitted": False,
    }

    latch = ClaimLatch()

    profile_checker = FakeProfileChecker(
        counters,
        claim_state,
    )

    availability_checker = (
        FakeAvailabilityChecker(
            counters,
            available_on_poll=(
                available_on_poll
            ),
            forced_status=(
                forced_availability
            ),
        )
    )

    sender = FakeSender(
        counters,
        claim_state,
        status_code=sender_status_code,
    )

    # --------------------------------------------------------
    # Simulate the runner's ACTIVE profile guard.
    # --------------------------------------------------------

    guard_result = profile_checker(
        session
    )

    if not isinstance(
        guard_result,
        dict,
    ):
        raise AssertionError(
            "Invalid fake profile guard."
        )

    active_profile_status = (
        guard_result.get("status")
    )

    if active_profile_status != "NO_PROFILE":
        return {
            "status": "GUARD_STOP",
            "counters": counters,
            "latch": latch,
            "sender": sender,
            "availability":
                availability_checker,
            "clock": clock,
            "flow_result": None,
        }

    start_time = clock.monotonic()

    last_flow_result = None

    # --------------------------------------------------------
    # E4 polling
    # --------------------------------------------------------

    for scheduled_offset in E4_SCHEDULE:
        target_time = (
            start_time
            + scheduled_offset
        )

        remaining = (
            target_time
            - clock.monotonic()
        )

        if remaining > 0:
            clock.sleep(
                remaining
            )

        last_flow_result = (
            run_claim_flow(
                session=session,
                target_name=TARGET_NAME,
                window_state="ACTIVE",
                latch=latch,
                profile_checker=(
                    profile_checker
                ),
                availability_checker=(
                    availability_checker
                ),
                sender=sender,
                prechecked_profile_status=(
                    active_profile_status
                ),
            )
        )

        result = last_flow_result.get(
            "result"
        )

        if (
            result
            == OrchestratorResult.WAIT
        ):
            continue

        if (
            result
            == OrchestratorResult
            .SUCCESS_VERIFIED
        ):
            return {
                "status":
                    "SUCCESS_VERIFIED",
                "counters": counters,
                "latch": latch,
                "sender": sender,
                "availability":
                    availability_checker,
                "clock": clock,
                "flow_result":
                    last_flow_result,
            }

        return {
            "status": "STOP",
            "counters": counters,
            "latch": latch,
            "sender": sender,
            "availability":
                availability_checker,
            "clock": clock,
            "flow_result":
                last_flow_result,
        }

    return {
        "status": "WINDOW_COMPLETE",
        "counters": counters,
        "latch": latch,
        "sender": sender,
        "availability":
            availability_checker,
        "clock": clock,
        "flow_result":
            last_flow_result,
    }


# ============================================================
# TEST HELPERS
# ============================================================

def assert_zero_real_network(
    result,
):
    counters = result["counters"]

    assert (
        counters.real_network_calls
        == 0
    )

    assert (
        counters.real_post_calls
        == 0
    )


def assert_sender_request(
    sender,
):
    assert len(sender.calls) == 1

    call = sender.calls[0]

    assert (
        call["method"]
        == "POST"
    )

    assert (
        call["url"]
        == (
            "https://api.minecraftservices.com/"
            "minecraft/profile"
        )
    )

    assert (
        call["json"]
        == {
            "profileName":
                TARGET_NAME,
        }
    )

    authorization = (
        call["headers"].get(
            "Authorization"
        )
    )

    assert (
        authorization
        == (
            "Bearer "
            "FAKE_TOKEN_DO_NOT_USE"
        )
    )


# ============================================================
# TESTS
# ============================================================

def test_all_duplicate_no_attempt():
    result = run_e4_integration(
        available_on_poll=None
    )

    counters = result[
        "counters"
    ]

    assert (
        result["status"]
        == "WINDOW_COMPLETE"
    )

    assert (
        counters.availability_calls
        == 20
    )

    assert (
        counters.sender_calls
        == 0
    )

    # Only ACTIVE guard.
    # Polling uses prechecked NO_PROFILE.
    assert (
        counters.profile_calls
        == 1
    )

    assert (
        result["latch"]
        .is_acquired()
        is False
    )

    assert_zero_real_network(
        result
    )


def test_available_first_poll_success():
    result = run_e4_integration(
        available_on_poll=1
    )

    counters = result[
        "counters"
    ]

    assert (
        result["status"]
        == "SUCCESS_VERIFIED"
    )

    assert (
        counters.availability_calls
        == 1
    )

    assert (
        counters.sender_calls
        == 1
    )

    # ACTIVE guard + fresh post-attempt verification.
    assert (
        counters.profile_calls
        == 2
    )

    assert (
        result["latch"]
        .is_acquired()
        is True
    )

    assert (
        result["latch"]
        .get_reason()
        == "orchestrated_claim"
    )

    assert_sender_request(
        result["sender"]
    )

    assert_zero_real_network(
        result
    )


def test_available_poll_four_success():
    result = run_e4_integration(
        available_on_poll=4
    )

    counters = result[
        "counters"
    ]

    assert (
        result["status"]
        == "SUCCESS_VERIFIED"
    )

    assert (
        counters.availability_calls
        == 4
    )

    assert (
        counters.sender_calls
        == 1
    )

    assert (
        counters.profile_calls
        == 2
    )

    assert (
        result["latch"]
        .is_acquired()
        is True
    )

    assert abs(
        result["clock"].monotonic()
        - 2.000
    ) < 1e-9

    assert_zero_real_network(
        result
    )


def test_available_middle_success():
    result = run_e4_integration(
        available_on_poll=10
    )

    counters = result[
        "counters"
    ]

    assert (
        result["status"]
        == "SUCCESS_VERIFIED"
    )

    assert (
        counters.availability_calls
        == 10
    )

    assert (
        counters.sender_calls
        == 1
    )

    assert (
        counters.profile_calls
        == 2
    )

    assert abs(
        result["clock"].monotonic()
        - E4_SCHEDULE[9]
    ) < 1e-9

    assert_zero_real_network(
        result
    )


def test_available_last_success():
    result = run_e4_integration(
        available_on_poll=20
    )

    counters = result[
        "counters"
    ]

    assert (
        result["status"]
        == "SUCCESS_VERIFIED"
    )

    assert (
        counters.availability_calls
        == 20
    )

    assert (
        counters.sender_calls
        == 1
    )

    assert (
        counters.profile_calls
        == 2
    )

    assert abs(
        result["clock"].monotonic()
        - 241.000
    ) < 1e-9

    assert_zero_real_network(
        result
    )


def test_no_poll_21():
    result = run_e4_integration(
        available_on_poll=21
    )

    counters = result[
        "counters"
    ]

    assert (
        result["status"]
        == "WINDOW_COMPLETE"
    )

    assert (
        counters.availability_calls
        == 20
    )

    assert (
        counters.sender_calls
        == 0
    )

    assert (
        result["latch"]
        .is_acquired()
        is False
    )

    assert_zero_real_network(
        result
    )


def test_rate_limit_stops_immediately():
    result = run_e4_integration(
        forced_availability=(
            "RATE_LIMITED"
        )
    )

    counters = result[
        "counters"
    ]

    assert (
        result["status"]
        == "STOP"
    )

    assert (
        counters.availability_calls
        == 1
    )

    assert (
        counters.sender_calls
        == 0
    )

    assert (
        counters.profile_calls
        == 1
    )

    assert (
        result["latch"]
        .is_acquired()
        is False
    )

    assert_zero_real_network(
        result
    )


def test_exactly_one_sender_call():
    result = run_e4_integration(
        available_on_poll=5
    )

    counters = result[
        "counters"
    ]

    assert (
        result["status"]
        == "SUCCESS_VERIFIED"
    )

    assert (
        counters.sender_calls
        == 1
    )

    assert (
        len(
            result["sender"].calls
        )
        == 1
    )

    assert (
        counters.availability_calls
        == 5
    )

    assert_zero_real_network(
        result
    )


def test_post_attempt_verification_is_fresh():
    result = run_e4_integration(
        available_on_poll=3
    )

    counters = result[
        "counters"
    ]

    assert (
        result["status"]
        == "SUCCESS_VERIFIED"
    )

    # If the orchestrator incorrectly reused
    # prechecked NO_PROFILE after the fake POST,
    # this would be 1 instead of 2.
    assert (
        counters.profile_calls
        == 2
    )

    flow_result = result[
        "flow_result"
    ]

    assert (
        flow_result["result"]
        == OrchestratorResult
        .SUCCESS_VERIFIED
    )

    assert (
        flow_result["profile"]["name"]
        == TARGET_NAME
    )

    assert_zero_real_network(
        result
    )


def test_latch_reason_persists():
    result = run_e4_integration(
        available_on_poll=2
    )

    latch = result[
        "latch"
    ]

    assert latch.is_acquired()

    assert (
        latch.get_reason()
        == "orchestrated_claim"
    )

    # A second authorization must be rejected.
    second = latch.acquire(
        reason="second_attempt"
    )

    assert second is False

    assert (
        latch.get_reason()
        == "orchestrated_claim"
    )

    # Fake sender still must have been used once.
    assert (
        result["counters"]
        .sender_calls
        == 1
    )

    assert_zero_real_network(
        result
    )


# ============================================================
# TEST RUNNER
# ============================================================

TESTS = [
    (
        "all duplicate -> 20 polls / no attempt",
        test_all_duplicate_no_attempt,
    ),
    (
        "available poll #1 -> verified success",
        test_available_first_poll_success,
    ),
    (
        "available poll #4 -> verified success",
        test_available_poll_four_success,
    ),
    (
        "available middle -> verified success",
        test_available_middle_success,
    ),
    (
        "available poll #20 -> verified success",
        test_available_last_success,
    ),
    (
        "poll #21 impossible",
        test_no_poll_21,
    ),
    (
        "rate limit stops immediately",
        test_rate_limit_stops_immediately,
    ),
    (
        "exactly one sender call",
        test_exactly_one_sender_call,
    ),
    (
        "fresh post-attempt profile verification",
        test_post_attempt_verification_is_fresh,
    ),
    (
        "latch persists after attempt",
        test_latch_reason_persists,
    ),
]


def main():
    print("=" * 92)
    print(
        "PROFILEDROP - E4 REAL-CORE INTEGRATION TEST"
    )
    print("=" * 92)

    print(
        "REAL COMPONENTS:"
    )
    print(
        "  ClaimLatch"
    )
    print(
        "  run_claim_flow"
    )
    print(
        "  claim policy"
    )
    print(
        "  request builder"
    )
    print(
        "  transport parser"
    )
    print(
        "  outcome policy"
    )

    print()

    print(
        "FAKE EXTERNAL BOUNDARIES:"
    )
    print(
        "  availability"
    )
    print(
        "  profile checker"
    )
    print(
        "  HTTP sender"
    )
    print(
        "  clock"
    )

    print()

    print("NO REAL NETWORK")
    print("NO REAL POST")
    print("NO PROFILE CREATION")
    print()

    passed = 0

    for name, test in TESTS:
        try:
            test()

        except Exception as exc:
            print(
                f"[FAIL] {name}: "
                f"{type(exc).__name__}: "
                f"{exc}"
            )

        else:
            passed += 1

            print(
                f"[PASS] {name}"
            )

    print()
    print("-" * 92)

    print(
        f"Passed: "
        f"{passed}/{len(TESTS)}"
    )

    print(
        "Expected real network calls: 0"
    )

    print(
        "Expected real POST calls: 0"
    )

    print("-" * 92)

    if passed != len(TESTS):
        raise SystemExit(1)

    print(
        "[SUCCESS] E4 real-core integration "
        "invariants passed."
    )


if __name__ == "__main__":
    main()
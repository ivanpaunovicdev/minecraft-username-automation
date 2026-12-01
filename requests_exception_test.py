import requests
from unittest.mock import patch

import live_sender

from claim_latch import ClaimLatch
from claim_orchestrator import (
    OrchestratorResult,
    run_claim_flow,
)
from live_sender import create_live_sender


TARGET = "Zach"

TEST_SESSION = {
    "minecraft_token": "TEST_TOKEN",
}


class RequestsExceptionHTTP:
    """
    Fake replacement for requests.request.

    Raises actual requests exception classes.
    Performs NO network activity.
    """

    def __init__(self, exception):
        self.exception = exception
        self.call_count = 0

    def __call__(
        self,
        *,
        method,
        url,
        headers,
        json,
        timeout,
    ):
        self.call_count += 1
        raise self.exception


class FakeProfileChecker:
    def __init__(self, states):
        self.states = list(states)
        self.call_count = 0

    def __call__(self, session):
        self.call_count += 1

        if len(self.states) > 1:
            return self.states.pop(0)

        return self.states[0]


class FakeAvailabilityChecker:
    def __init__(self):
        self.call_count = 0

    def __call__(
        self,
        session,
        username,
    ):
        self.call_count += 1
        return "AVAILABLE"


def no_profile():
    return {
        "status": "NO_PROFILE",
        "profile": None,
    }


def target_profile():
    return {
        "status": "EXISTING_PROFILE",
        "profile": {
            "id": "fake-profile-id",
            "name": TARGET,
        },
    }


def run_test_flow(
    http,
    profile_states,
):
    profile_checker = FakeProfileChecker(
        profile_states
    )

    availability_checker = (
        FakeAvailabilityChecker()
    )

    latch = ClaimLatch()

    with patch.object(
        live_sender,
        "DRY_RUN",
        False,
    ):
        with patch.object(
            live_sender,
            "LIVE_CLAIM_ARMED",
            True,
        ):
            sender = create_live_sender(
                http_request=http
            )

            result = run_claim_flow(
                session=TEST_SESSION,
                target_name=TARGET,
                window_state="ACTIVE",
                latch=latch,
                profile_checker=profile_checker,
                availability_checker=(
                    availability_checker
                ),
                sender=sender,
            )

    return {
        "result": result,
        "latch": latch,
        "profile_checker": profile_checker,
        "availability_checker":
            availability_checker,
    }


def print_result(
    number,
    total,
    name,
    ok,
):
    print(
        f"[{number:02d}/{total:02d}] {name}"
    )

    print(
        f"  Result: "
        f"{'PASS' if ok else 'FAIL'}"
    )

    print()


def main():
    print("=" * 72)
    print(
        "PROFILEDROP - REQUESTS EXCEPTION TEST"
    )
    print("=" * 72)
    print(
        "REAL requests EXCEPTION CLASSES"
    )
    print(
        "FAKE HTTP ONLY - NO NETWORK"
    )
    print("=" * 72)
    print()

    passed = 0
    total = 6

    # ------------------------------------------------
    # 1. requests.exceptions.Timeout translation
    # ------------------------------------------------

    http = RequestsExceptionHTTP(
        requests.exceptions.Timeout(
            "Simulated requests timeout"
        )
    )

    flow = run_test_flow(
        http,
        [
            no_profile(),
            target_profile(),
        ],
    )

    result = flow["result"]

    claim_result = result.get(
        "claim_result",
        {},
    )

    ok = (
        http.call_count == 1
        and
        claim_result.get("status")
        == "TIMEOUT"
    )

    print(
        f"  HTTP calls: {http.call_count}"
    )

    print(
        "  Claim status: "
        f"{claim_result.get('status')}"
    )

    passed += int(ok)

    print_result(
        1,
        total,
        "requests Timeout -> TIMEOUT",
        ok,
    )

    # ------------------------------------------------
    # 2. Timeout verifies target
    # ------------------------------------------------

    ok = (
        result.get("result")
        == OrchestratorResult.SUCCESS_VERIFIED
        and
        flow["profile_checker"].call_count == 2
    )

    print(
        "  Final result: "
        f"{result.get('result')}"
    )

    print(
        "  Profile checks: "
        f"{flow['profile_checker'].call_count}"
    )

    passed += int(ok)

    print_result(
        2,
        total,
        "Timeout triggers profile verification",
        ok,
    )

    # ------------------------------------------------
    # 3. Timeout never retries POST
    # ------------------------------------------------

    ok = (
        http.call_count == 1
        and flow["latch"].is_acquired()
    )

    print(
        f"  HTTP calls: {http.call_count}"
    )

    print(
        "  Latch acquired: "
        f"{flow['latch'].is_acquired()}"
    )

    passed += int(ok)

    print_result(
        3,
        total,
        "Timeout performs no second POST",
        ok,
    )

    # ------------------------------------------------
    # 4. requests ConnectionError translation
    # ------------------------------------------------

    http = RequestsExceptionHTTP(
        requests.exceptions.ConnectionError(
            "Simulated requests connection error"
        )
    )

    flow = run_test_flow(
        http,
        [
            no_profile(),
            target_profile(),
        ],
    )

    result = flow["result"]

    claim_result = result.get(
        "claim_result",
        {},
    )

    ok = (
        http.call_count == 1
        and
        claim_result.get("status")
        == "CONNECTION_ERROR"
    )

    print(
        f"  HTTP calls: {http.call_count}"
    )

    print(
        "  Claim status: "
        f"{claim_result.get('status')}"
    )

    passed += int(ok)

    print_result(
        4,
        total,
        (
            "requests ConnectionError "
            "-> CONNECTION_ERROR"
        ),
        ok,
    )

    # ------------------------------------------------
    # 5. ConnectionError verifies target
    # ------------------------------------------------

    ok = (
        result.get("result")
        == OrchestratorResult.SUCCESS_VERIFIED
        and
        flow["profile_checker"].call_count == 2
    )

    print(
        "  Final result: "
        f"{result.get('result')}"
    )

    print(
        "  Profile checks: "
        f"{flow['profile_checker'].call_count}"
    )

    passed += int(ok)

    print_result(
        5,
        total,
        (
            "ConnectionError triggers "
            "profile verification"
        ),
        ok,
    )

    # ------------------------------------------------
    # 6. ConnectionError never retries POST
    # ------------------------------------------------

    ok = (
        http.call_count == 1
        and flow["latch"].is_acquired()
    )

    print(
        f"  HTTP calls: {http.call_count}"
    )

    print(
        "  Latch acquired: "
        f"{flow['latch'].is_acquired()}"
    )

    passed += int(ok)

    print_result(
        6,
        total,
        (
            "ConnectionError performs "
            "no second POST"
        ),
        ok,
    )

    # ------------------------------------------------
    # SUMMARY
    # ------------------------------------------------

    print("=" * 72)
    print("SUMMARY")
    print("=" * 72)

    print(
        f"Passed: {passed}/{total}"
    )

    print(
        f"Failed: {total - passed}"
    )

    if passed == total:
        print(
            "RESULT: REQUESTS EXCEPTION "
            "TEST PASSED"
        )
    else:
        print(
            "RESULT: REQUESTS EXCEPTION "
            "TEST FAILED"
        )

    print("-" * 72)

    print(
        "Actual requests exception classes "
        "were simulated."
    )

    print(
        "All HTTP activity was fake."
    )

    print(
        "No network request was performed."
    )

    print(
        "No Minecraft profile was created."
    )

    print("=" * 72)


if __name__ == "__main__":
    main()
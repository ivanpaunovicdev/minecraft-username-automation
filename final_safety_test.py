from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

import live_sender

from claim_latch import ClaimLatch
from claim_orchestrator import (
    OrchestratorResult,
    run_claim_flow,
)
from live_sender import (
    ALLOWED_CLAIM_URL,
    LiveSenderError,
    create_live_sender,
)


TARGET = "Zach"
TEST_TOKEN = "SUPER_SECRET_TEST_TOKEN"

TEST_SESSION = {
    "minecraft_token": TEST_TOKEN,
}


class FakeResponse:
    def __init__(self, status_code, data=None):
        self.status_code = status_code
        self._data = data or {}

    def json(self):
        return self._data


class RecordingHTTP:
    """
    Fake requests.request replacement.

    Performs NO network activity.
    """

    def __init__(
        self,
        *,
        response=None,
        exception=None,
    ):
        self.response = response
        self.exception = exception
        self.call_count = 0
        self.calls = []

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

        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": headers,
                "json": json,
                "timeout": timeout,
            }
        )

        if self.exception is not None:
            raise self.exception

        return self.response


class FakeProfileChecker:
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
    def __init__(self, status="AVAILABLE"):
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


def target_profile():
    return {
        "status": "EXISTING_PROFILE",
        "profile": {
            "id": "fake-profile-id",
            "name": TARGET,
        },
    }


def run_armed_flow(
    *,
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


def print_test(
    number,
    total,
    name,
    passed,
):
    print(
        f"[{number:02d}/{total:02d}] {name}"
    )
    print(
        f"  Result: "
        f"{'PASS' if passed else 'FAIL'}"
    )
    print()


def main():
    print("=" * 72)
    print("PROFILEDROP - FINAL SAFETY TEST")
    print("=" * 72)
    print("FAKE HTTP ONLY")
    print("NO NETWORK / NO MINECRAFT REQUESTS")
    print("=" * 72)
    print()

    passed = 0
    total = 8

    # ------------------------------------------------
    # 1. TIMEOUT + PROFILE CREATED
    # ------------------------------------------------

    http = RecordingHTTP(
        exception=TimeoutError(
            "Simulated timeout"
        )
    )

    flow = run_armed_flow(
        http=http,
        profile_states=[
            no_profile(),
            target_profile(),
        ],
    )

    ok = (
        http.call_count == 1
        and
        flow["result"]["result"]
        == OrchestratorResult.SUCCESS_VERIFIED
        and
        flow["latch"].is_acquired()
    )

    print(
        f"  HTTP calls: {http.call_count}"
    )

    passed += int(ok)

    print_test(
        1,
        total,
        "Timeout + created profile -> no retry",
        ok,
    )

    # ------------------------------------------------
    # 2. TIMEOUT + NO PROFILE
    # ------------------------------------------------

    http = RecordingHTTP(
        exception=TimeoutError(
            "Simulated timeout"
        )
    )

    flow = run_armed_flow(
        http=http,
        profile_states=[
            no_profile(),
            no_profile(),
        ],
    )

    ok = (
        http.call_count == 1
        and
        flow["result"]["result"]
        == OrchestratorResult
        .NO_PROFILE_AFTER_ATTEMPT
        and
        flow["latch"].is_acquired()
    )

    print(
        f"  HTTP calls: {http.call_count}"
    )

    passed += int(ok)

    print_test(
        2,
        total,
        "Timeout + no profile -> no retry",
        ok,
    )

    # ------------------------------------------------
    # 3. CONNECTION ERROR + PROFILE CREATED
    # ------------------------------------------------

    http = RecordingHTTP(
        exception=ConnectionError(
            "Simulated connection error"
        )
    )

    flow = run_armed_flow(
        http=http,
        profile_states=[
            no_profile(),
            target_profile(),
        ],
    )

    ok = (
        http.call_count == 1
        and
        flow["result"]["result"]
        == OrchestratorResult.SUCCESS_VERIFIED
        and
        flow["latch"].is_acquired()
    )

    print(
        f"  HTTP calls: {http.call_count}"
    )

    passed += int(ok)

    print_test(
        3,
        total,
        "Connection error -> no retry",
        ok,
    )

    # ------------------------------------------------
    # 4. SERVER ERROR + PROFILE CREATED
    # ------------------------------------------------

    http = RecordingHTTP(
        response=FakeResponse(
            503,
            {
                "error": "SERVICE_UNAVAILABLE",
            },
        )
    )

    flow = run_armed_flow(
        http=http,
        profile_states=[
            no_profile(),
            target_profile(),
        ],
    )

    ok = (
        http.call_count == 1
        and
        flow["result"]["result"]
        == OrchestratorResult.SUCCESS_VERIFIED
        and
        flow["latch"].is_acquired()
    )

    print(
        f"  HTTP calls: {http.call_count}"
    )

    passed += int(ok)

    print_test(
        4,
        total,
        "HTTP 503 -> verify, never retry",
        ok,
    )

    # ------------------------------------------------
    # 5. NON-POST BLOCKED
    # ------------------------------------------------

    http = RecordingHTTP(
        response=FakeResponse(200)
    )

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

            blocked = False

            try:
                sender(
                    method="GET",
                    url=ALLOWED_CLAIM_URL,
                    headers={},
                    json={},
                )

            except LiveSenderError:
                blocked = True

    ok = (
        blocked
        and http.call_count == 0
    )

    print(
        f"  HTTP calls: {http.call_count}"
    )

    passed += int(ok)

    print_test(
        5,
        total,
        "Non-POST method blocked",
        ok,
    )

    # ------------------------------------------------
    # 6. WRONG ENDPOINT BLOCKED
    # ------------------------------------------------

    http = RecordingHTTP(
        response=FakeResponse(200)
    )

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

            blocked = False

            try:
                sender(
                    method="POST",
                    url=(
                        "https://example.com/"
                        "wrong-endpoint"
                    ),
                    headers={},
                    json={},
                )

            except LiveSenderError:
                blocked = True

    ok = (
        blocked
        and http.call_count == 0
    )

    print(
        f"  HTTP calls: {http.call_count}"
    )

    passed += int(ok)

    print_test(
        6,
        total,
        "Unexpected endpoint blocked",
        ok,
    )

    # ------------------------------------------------
    # 7. TOKEN MUST NOT APPEAR IN FLOW LOGS
    # ------------------------------------------------

    http = RecordingHTTP(
        exception=TimeoutError(
            "Simulated timeout"
        )
    )

    captured = StringIO()

    with redirect_stdout(captured):
        run_armed_flow(
            http=http,
            profile_states=[
                no_profile(),
                no_profile(),
            ],
        )

    output = captured.getvalue()

    ok = TEST_TOKEN not in output

    passed += int(ok)

    print_test(
        7,
        total,
        "Bearer token absent from logs",
        ok,
    )

    # ------------------------------------------------
    # 8. REAL CONFIG REMAINS LOCKED
    # ------------------------------------------------

    # Patch contexts above have now ended.
    ok = (
        live_sender.DRY_RUN is True
        and
        live_sender.LIVE_CLAIM_ARMED
        is False
    )

    print(
        f"  DRY_RUN: "
        f"{live_sender.DRY_RUN}"
    )

    print(
        "  LIVE_CLAIM_ARMED: "
        f"{live_sender.LIVE_CLAIM_ARMED}"
    )

    passed += int(ok)

    print_test(
        8,
        total,
        "Safety flags restored after tests",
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
            "RESULT: FINAL SAFETY TEST PASSED"
        )
    else:
        print(
            "RESULT: FINAL SAFETY TEST FAILED"
        )

    print("-" * 72)

    print(
        "Timeout, connection-error and "
        "server-error paths were simulated."
    )

    print(
        "No automatic claim retry was performed."
    )

    print(
        "Method and endpoint guards were tested."
    )

    print(
        "No bearer token was printed."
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
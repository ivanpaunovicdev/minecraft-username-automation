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


class FakeHTTP:
    """
    Fake replacement for requests.request.

    Records every attempted HTTP call but performs
    absolutely no network activity.
    """

    def __init__(self):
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
        allow_redirects,
    ):
        self.call_count += 1

        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": headers,
                "json": json,
                "timeout": timeout,
                "allow_redirects": allow_redirects,
            }
        )

        return FakeResponse(
            200,
            {
                "id": "fake-profile-id",
                "name": TARGET,
            },
        )


class FakeProfileChecker:
    def __init__(self):
        self.call_count = 0

    def __call__(self, session):
        self.call_count += 1

        # First call:
        # account has no Java profile.
        if self.call_count == 1:
            return {
                "status": "NO_PROFILE",
                "profile": None,
            }

        # Second call:
        # simulated POST created target profile.
        return {
            "status": "EXISTING_PROFILE",
            "profile": {
                "id": "fake-profile-id",
                "name": TARGET,
            },
        }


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


def print_result(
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
    print(
        "PROFILEDROP - ARMED PRODUCTION WIRING TEST"
    )
    print("=" * 72)
    print(
        "LIVE SAFETY FLAGS ARE PATCHED IN MEMORY ONLY"
    )
    print(
        "HTTP TRANSPORT IS REPLACED BY FAKE HTTP"
    )
    print(
        "NO NETWORK / NO MINECRAFT REQUESTS"
    )
    print("=" * 72)
    print()

    passed = 0
    total = 9

    fake_http = FakeHTTP()
    profile_checker = FakeProfileChecker()
    availability_checker = (
        FakeAvailabilityChecker()
    )

    # ------------------------------------------------
    # TEMPORARILY ARM ONLY INSIDE THIS TEST
    # ------------------------------------------------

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
                http_request=fake_http
            )

            latch = ClaimLatch()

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

    # ------------------------------------------------
    # CAPTURE CALL
    # ------------------------------------------------

    if fake_http.calls:
        call = fake_http.calls[0]
    else:
        call = {}

    # ------------------------------------------------
    # 1. FLOW SUCCESS
    # ------------------------------------------------

    ok = (
        result.get("result")
        == OrchestratorResult.SUCCESS_VERIFIED
    )

    passed += int(ok)

    print_result(
        1,
        total,
        "Production flow reaches verified success",
        ok,
    )

    # ------------------------------------------------
    # 2. EXACTLY ONE HTTP CALL
    # ------------------------------------------------

    ok = fake_http.call_count == 1

    print(
        f"  HTTP calls: "
        f"{fake_http.call_count}"
    )

    passed += int(ok)

    print_result(
        2,
        total,
        "Exactly one HTTP call",
        ok,
    )

    # ------------------------------------------------
    # 3. METHOD
    # ------------------------------------------------

    ok = (
        call.get("method")
        == "POST"
    )

    print(
        f"  Method: "
        f"{call.get('method')}"
    )

    passed += int(ok)

    print_result(
        3,
        total,
        "Method is POST",
        ok,
    )

    # ------------------------------------------------
    # 4. EXACT ENDPOINT
    # ------------------------------------------------

    expected_url = (
        "https://api.minecraftservices.com/"
        "minecraft/profile"
    )

    ok = (
        call.get("url")
        == expected_url
    )

    print(
        f"  Endpoint: "
        f"{call.get('url')}"
    )

    passed += int(ok)

    print_result(
        4,
        total,
        "Exact profile endpoint",
        ok,
    )

    # ------------------------------------------------
    # 5. PAYLOAD
    # ------------------------------------------------

    ok = (
        call.get("json")
        == {
            "profileName": TARGET,
        }
    )

    print(
        f"  Payload: "
        f"{call.get('json')}"
    )

    passed += int(ok)

    print_result(
        5,
        total,
        "Exact target payload",
        ok,
    )

    # ------------------------------------------------
    # 6. AUTH HEADER PRESENT
    # ------------------------------------------------

    headers = call.get(
        "headers",
        {},
    )

    authorization = headers.get(
        "Authorization"
    )

    ok = (
        authorization
        == "Bearer TEST_TOKEN"
    )

    print(
        "  Authorization: "
        f"{'PRESENT' if authorization else 'MISSING'}"
    )

    passed += int(ok)

    print_result(
        6,
        total,
        "Authorization forwarded",
        ok,
    )

    # ------------------------------------------------
    # 7. REDIRECTS MUST BE DISABLED
    # ------------------------------------------------

    ok = (
        call.get("allow_redirects")
        is False
    )

    print(
        "  allow_redirects: "
        f"{call.get('allow_redirects')}"
    )

    passed += int(ok)

    print_result(
        7,
        total,
        "Automatic redirects disabled",
        ok,
    )

    # ------------------------------------------------
    # 8. LATCH
    # ------------------------------------------------

    ok = (
        result.get("attempted") is True
        and latch.is_acquired()
    )

    print(
        f"  Latch acquired: "
        f"{latch.is_acquired()}"
    )

    passed += int(ok)

    print_result(
        8,
        total,
        "Latch acquired before completed attempt",
        ok,
    )

    # ------------------------------------------------
    # 9. READ-ONLY CHECK COUNTS
    # ------------------------------------------------

    ok = (
        profile_checker.call_count == 2
        and
        availability_checker.call_count == 1
    )

    print(
        f"  Profile checks: "
        f"{profile_checker.call_count}"
    )

    print(
        f"  Availability checks: "
        f"{availability_checker.call_count}"
    )

    passed += int(ok)

    print_result(
        9,
        total,
        "Expected checker call counts",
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
            "RESULT: ARMED WIRING TEST PASSED"
        )
    else:
        print(
            "RESULT: ARMED WIRING TEST FAILED"
        )

    print("-" * 72)

    print(
        "Safety flags were patched only "
        "inside this Python process."
    )

    print(
        "config.py was not modified."
    )

    print(
        "The HTTP implementation was fake."
    )

    print(
        "No network request was performed."
    )

    print(
        "No Minecraft profile was created."
    )

    print("=" * 72)

    if passed != total:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
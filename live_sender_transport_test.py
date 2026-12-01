_TEST_STATE = {"failed": False}

from unittest.mock import patch

import live_sender

from claim import build_claim_request
from config import REQUEST_TIMEOUT


TARGET = "Zach"

TEST_SESSION = {
    "minecraft_token": "TEST_TOKEN",
}


class FakeResponse:
    def __init__(self):
        self.status_code = 200

    def json(self):
        return {
            "id": "fake-profile-id",
            "name": TARGET,
        }


class FakeHttpRequest:
    def __init__(self):
        self.call_count = 0
        self.last_call = None

    def __call__(self, **kwargs):
        self.call_count += 1
        self.last_call = kwargs

        return FakeResponse()


def create_test_sender(fake_http):
    """
    Create an armed sender using only an injected
    fake HTTP transport.
    """

    with (
        patch.object(
            live_sender,
            "DRY_RUN",
            False,
        ),
        patch.object(
            live_sender,
            "LIVE_CLAIM_ARMED",
            True,
        ),
    ):
        return live_sender.create_live_sender(
            http_request=fake_http,
        )


def main():
    print("=" * 68)
    print("PROFILEDROP - LIVE SENDER TRANSPORT TEST")
    print("=" * 68)
    print("FAKE HTTP TRANSPORT ONLY")
    print("NO NETWORK / NO MINECRAFT REQUESTS")
    print("=" * 68)
    print()

    passed = 0
    total = 0

    fake_http = FakeHttpRequest()

    sender = create_test_sender(
        fake_http
    )

    request_data = build_claim_request(
        TEST_SESSION,
        TARGET,
    )

    response = sender(
        method=request_data["method"],
        url=request_data["url"],
        headers=request_data["headers"],
        json=request_data["json"],
    )

    # ------------------------------------------------
    # 1. EXACTLY ONE HTTP CALL
    # ------------------------------------------------

    total += 1

    ok = fake_http.call_count == 1
    passed += int(ok)

    print("[01/08] Exactly one HTTP call")
    print(f"  Calls:  {fake_http.call_count}")
    print(f"  Result: {'PASS' if ok else 'FAIL'}")
    print()

    # ------------------------------------------------
    # 2. METHOD + ENDPOINT
    # ------------------------------------------------

    total += 1

    call = fake_http.last_call or {}

    ok = (
        call.get("method") == "POST"
        and
        call.get("url")
        == live_sender.ALLOWED_CLAIM_URL
    )

    passed += int(ok)

    print("[02/08] Method and endpoint")
    print(f"  Method: {call.get('method')}")
    print(f"  URL:    {call.get('url')}")
    print(f"  Result: {'PASS' if ok else 'FAIL'}")
    print()

    # ------------------------------------------------
    # 3. PAYLOAD
    # ------------------------------------------------

    total += 1

    ok = call.get("json") == {
        "profileName": TARGET,
    }

    passed += int(ok)

    print("[03/08] Profile payload")
    print(f"  Target: {TARGET}")
    print(f"  Result: {'PASS' if ok else 'FAIL'}")
    print()

    # ------------------------------------------------
    # 4. AUTHORIZATION
    # ------------------------------------------------

    total += 1

    headers = call.get("headers") or {}

    ok = (
        headers.get("Authorization")
        == "Bearer TEST_TOKEN"
    )

    passed += int(ok)

    print("[04/08] Authorization forwarding")
    print(
        "  Authorization: "
        f"{'HIDDEN / PRESENT' if ok else 'INVALID'}"
    )
    print(f"  Result: {'PASS' if ok else 'FAIL'}")
    print()

    # ------------------------------------------------
    # 5. TIMEOUT
    # ------------------------------------------------

    total += 1

    ok = (
        call.get("timeout")
        == REQUEST_TIMEOUT
    )

    passed += int(ok)

    print("[05/08] Request timeout")
    print(
        f"  Expected: {REQUEST_TIMEOUT}"
    )
    print(
        f"  Actual:   {call.get('timeout')}"
    )
    print(f"  Result: {'PASS' if ok else 'FAIL'}")
    print()

    # ------------------------------------------------
    # 6. REDIRECTS MUST BE DISABLED
    # ------------------------------------------------

    total += 1

    ok = (
        call.get("allow_redirects")
        is False
    )

    passed += int(ok)

    print("[06/08] Redirects disabled")
    print(
        "  allow_redirects: "
        f"{call.get('allow_redirects')}"
    )
    print(f"  Result: {'PASS' if ok else 'FAIL'}")
    print()

    # ------------------------------------------------
    # 7. NON-POST MUST BE BLOCKED
    # ------------------------------------------------

    total += 1

    method_fake_http = FakeHttpRequest()

    method_sender = create_test_sender(
        method_fake_http
    )

    try:
        method_sender(
            method="GET",
            url=request_data["url"],
            headers=request_data["headers"],
            json=request_data["json"],
        )

    except live_sender.LiveSenderError:
        method_blocked = True

    else:
        method_blocked = False

    ok = (
        method_blocked
        and method_fake_http.call_count == 0
    )

    passed += int(ok)

    print("[07/08] Non-POST blocked")
    print(
        f"  Blocked: "
        f"{'YES' if method_blocked else 'NO'}"
    )
    print(
        f"  HTTP calls: "
        f"{method_fake_http.call_count}"
    )
    print(f"  Result: {'PASS' if ok else 'FAIL'}")
    print()

    # ------------------------------------------------
    # 8. WRONG ENDPOINT MUST BE BLOCKED
    # ------------------------------------------------

    total += 1

    endpoint_fake_http = FakeHttpRequest()

    endpoint_sender = create_test_sender(
        endpoint_fake_http
    )

    try:
        endpoint_sender(
            method="POST",
            url=(
                "https://example.com/"
                "minecraft/profile"
            ),
            headers=request_data["headers"],
            json=request_data["json"],
        )

    except live_sender.LiveSenderError:
        endpoint_blocked = True

    else:
        endpoint_blocked = False

    ok = (
        endpoint_blocked
        and endpoint_fake_http.call_count == 0
    )

    passed += int(ok)

    print("[08/08] Unexpected endpoint blocked")
    print(
        f"  Blocked: "
        f"{'YES' if endpoint_blocked else 'NO'}"
    )
    print(
        f"  HTTP calls: "
        f"{endpoint_fake_http.call_count}"
    )
    print(f"  Result: {'PASS' if ok else 'FAIL'}")
    print()

    # ------------------------------------------------
    # RESPONSE PASS-THROUGH
    # ------------------------------------------------

    assert response.status_code == 200

    # ------------------------------------------------
    # SUMMARY
    # ------------------------------------------------

    print("=" * 68)
    print("SUMMARY")
    print("=" * 68)
    print(f"Passed: {passed}/{total}")
    print(f"Failed: {total - passed}")

    if passed == total:
        print(
            "RESULT: LIVE SENDER TRANSPORT TEST PASSED"
        )
    else:
        print(
            "RESULT: LIVE SENDER TRANSPORT TEST FAILED"
        )
        # V3.6: a failing test must fail the regression gate.
        _TEST_STATE['failed'] = True

    print("-" * 68)
    print(
        "Injected fake HTTP functions were used."
    )
    print(
        "No real network request was performed."
    )
    print(
        "No Minecraft profile was created."
    )
    print("=" * 68)

    if passed != total:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

    if _TEST_STATE["failed"]:
        raise SystemExit(1)
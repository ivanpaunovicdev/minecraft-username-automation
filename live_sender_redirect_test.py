import live_sender


# ============================================================
# FAKE RESPONSE
# ============================================================

class FakeResponse:
    def __init__(
        self,
        status_code,
        *,
        location=None,
    ):
        self.status_code = status_code

        self.headers = {}

        if location is not None:
            self.headers["Location"] = location

    def json(self):
        return {}


# ============================================================
# FAKE HTTP REQUEST
# ============================================================

class FakeHttpRequest:
    def __init__(
        self,
        response_status,
    ):
        self.response_status = response_status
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
        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": headers,
                "json": json,
                "timeout": timeout,
                "allow_redirects":
                    allow_redirects,
            }
        )

        return FakeResponse(
            self.response_status,
            location=(
                "https://example.invalid/"
                "redirect-target"
            ),
        )


# ============================================================
# BUILD ARMED TEST SENDER
# ============================================================

def build_test_sender(fake_http):
    original_dry_run = (
        live_sender.DRY_RUN
    )

    original_live_armed = (
        live_sender.LIVE_CLAIM_ARMED
    )

    try:
        # Patch module globals ONLY inside this
        # local test process.
        live_sender.DRY_RUN = False
        live_sender.LIVE_CLAIM_ARMED = True

        return live_sender.create_live_sender(
            http_request=fake_http,
        )

    finally:
        live_sender.DRY_RUN = (
            original_dry_run
        )

        live_sender.LIVE_CLAIM_ARMED = (
            original_live_armed
        )


# ============================================================
# RUN REDIRECT CASE
# ============================================================

def run_redirect_case(status_code):
    fake_http = FakeHttpRequest(
        status_code
    )

    sender = build_test_sender(
        fake_http
    )

    response = sender(
        method="POST",
        url=live_sender.ALLOWED_CLAIM_URL,
        headers={
            "Authorization":
                "Bearer FAKE_TOKEN_DO_NOT_USE",
        },
        json={
            "profileName": "Zach",
        },
    )

    return (
        fake_http,
        response,
    )


# ============================================================
# TEST 307
# ============================================================

def test_307_not_followed():
    fake_http, response = (
        run_redirect_case(307)
    )

    assert response.status_code == 307

    # Critical invariant:
    # only one request invocation occurred.
    assert len(fake_http.calls) == 1

    call = fake_http.calls[0]

    assert call["method"] == "POST"

    assert (
        call["url"]
        == live_sender.ALLOWED_CLAIM_URL
    )

    assert (
        call["allow_redirects"]
        is False
    )

    assert (
        call["json"]
        == {
            "profileName": "Zach",
        }
    )


# ============================================================
# TEST 308
# ============================================================

def test_308_not_followed():
    fake_http, response = (
        run_redirect_case(308)
    )

    assert response.status_code == 308

    assert len(fake_http.calls) == 1

    call = fake_http.calls[0]

    assert call["method"] == "POST"

    assert (
        call["url"]
        == live_sender.ALLOWED_CLAIM_URL
    )

    assert (
        call["allow_redirects"]
        is False
    )


# ============================================================
# TEST EXACT FLAG ON NORMAL RESPONSE
# ============================================================

def test_normal_request_redirects_disabled():
    fake_http, response = (
        run_redirect_case(200)
    )

    assert response.status_code == 200

    assert len(fake_http.calls) == 1

    assert (
        fake_http.calls[0][
            "allow_redirects"
        ]
        is False
    )


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 76)
    print(
        "PROFILEDROP - V3.3 LIVE SENDER "
        "REDIRECT SAFETY TEST"
    )
    print("=" * 76)
    print("FAKE HTTP REQUEST ONLY")
    print("NO REAL NETWORK")
    print("NO REAL POST")
    print("NO MINECRAFT PROFILE CREATION")
    print("=" * 76)

    tests = [
        (
            "307 redirect not followed",
            test_307_not_followed,
        ),
        (
            "308 redirect not followed",
            test_308_not_followed,
        ),
        (
            "normal POST disables redirects",
            test_normal_request_redirects_disabled,
        ),
    ]

    passed = 0

    for name, test in tests:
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
    print("=" * 76)
    print(
        f"Passed: {passed}/{len(tests)}"
    )
    print("Real network calls: 0")
    print("Real POST calls: 0")
    print(
        "Minecraft profile creation calls: 0"
    )
    print("=" * 76)

    if passed != len(tests):
        raise SystemExit(1)

    print(
        "RESULT: V3.3 LIVE SENDER REDIRECT "
        "SAFETY TEST PASSED"
    )
    print("=" * 76)


if __name__ == "__main__":
    main()
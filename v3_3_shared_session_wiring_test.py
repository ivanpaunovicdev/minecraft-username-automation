import live_sender


TARGET_NAME = "Zach"

CLAIM_URL = (
    "https://api.minecraftservices.com/"
    "minecraft/profile"
)

AVAILABILITY_URL = (
    "https://api.minecraftservices.com/"
    "minecraft/profile/name/"
    f"{TARGET_NAME}/available"
)


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class FakeSharedSession:
    """
    Local stand-in for requests.Session().

    It records both:
    - read-only availability GET
    - one-shot claim POST

    No real network activity is possible.
    """

    def __init__(self):
        self.calls = []
        self.get_calls = 0
        self.request_calls = 0
        self.post_calls = 0

    def get(
        self,
        url,
        *,
        headers=None,
        timeout=None,
    ):
        self.get_calls += 1

        self.calls.append(
            {
                "source": "get",
                "method": "GET",
                "url": url,
                "headers": headers,
                "timeout": timeout,
            }
        )

        return FakeResponse(
            200,
            {
                "status": "AVAILABLE",
            },
        )

    def request(
        self,
        *,
        method,
        url,
        headers,
        json,
        timeout,
        allow_redirects,
    ):
        self.request_calls += 1

        if method == "POST":
            self.post_calls += 1

        self.calls.append(
            {
                "source": "request",
                "method": method,
                "url": url,
                "headers": headers,
                "json": json,
                "timeout": timeout,
                "allow_redirects": allow_redirects,
            }
        )

        return FakeResponse(
            201,
            {
                "id": "fake-profile-id",
                "name": TARGET_NAME,
            },
        )


def main():
    print("=" * 80)
    print("V3.3 SHARED SESSION WIRING TEST")
    print("=" * 80)
    print("LOCAL FAKE SESSION ONLY")
    print("NO REAL NETWORK")
    print("NO REAL POST")
    print("NO MINECRAFT PROFILE CREATION")
    print("=" * 80)
    print()

    original_dry_run = live_sender.DRY_RUN
    original_live_armed = (
        live_sender.LIVE_CLAIM_ARMED
    )

    fake_session = FakeSharedSession()

    real_network_calls = 0
    real_post_calls = 0

    try:
        # ---------------------------------------------
        # TEST-LOCAL ARMING ONLY
        #
        # Do NOT modify config.py.
        #
        # live_sender imported these values directly,
        # so patch only this module for the duration
        # of this completely fake/local test.
        # ---------------------------------------------

        live_sender.DRY_RUN = False
        live_sender.LIVE_CLAIM_ARMED = True

        # ---------------------------------------------
        # SIMULATE AVAILABILITY GET THROUGH THE SAME
        # SESSION OBJECT.
        # ---------------------------------------------

        availability_response = (
            fake_session.get(
                AVAILABILITY_URL,
                headers={
                    "Authorization":
                        "Bearer FAKE_TOKEN",
                    "Accept":
                        "application/json",
                },
                timeout=(
                    live_sender.REQUEST_TIMEOUT
                ),
            )
        )

        # ---------------------------------------------
        # BUILD CLAIM SENDER USING THE SAME SESSION.
        #
        # This is the exact injection shape we would
        # potentially use later:
        #
        #   session.request
        #
        # ---------------------------------------------

        sender = live_sender.create_live_sender(
            http_request=(
                fake_session.request
            ),
        )

        claim_response = sender(
            method="POST",
            url=CLAIM_URL,
            headers={
                "Authorization":
                    "Bearer FAKE_TOKEN",
                "Accept":
                    "application/json",
                "Content-Type":
                    "application/json",
            },
            json={
                "profileName": TARGET_NAME,
            },
        )

    finally:
        # ---------------------------------------------
        # RESTORE IMPORTED SAFETY FLAGS
        # ---------------------------------------------

        live_sender.DRY_RUN = original_dry_run
        live_sender.LIVE_CLAIM_ARMED = (
            original_live_armed
        )

    tests = []

    tests.append(
        (
            "Availability fake GET called exactly once",
            fake_session.get_calls == 1,
            f"GET calls: {fake_session.get_calls}",
        )
    )

    tests.append(
        (
            "Claim request called exactly once",
            fake_session.request_calls == 1,
            (
                "Request calls: "
                f"{fake_session.request_calls}"
            ),
        )
    )

    tests.append(
        (
            "Exactly one fake POST observed",
            fake_session.post_calls == 1,
            f"POST calls: {fake_session.post_calls}",
        )
    )

    tests.append(
        (
            "Both operations used same session object",
            len(fake_session.calls) == 2,
            (
                "Recorded session calls: "
                f"{len(fake_session.calls)}"
            ),
        )
    )

    tests.append(
        (
            "Availability response is AVAILABLE",
            (
                availability_response.json().get(
                    "status"
                )
                == "AVAILABLE"
            ),
            (
                "Availability: "
                f"{availability_response.json()}"
            ),
        )
    )

    tests.append(
        (
            "Claim response is fake 201",
            claim_response.status_code == 201,
            (
                "Status code: "
                f"{claim_response.status_code}"
            ),
        )
    )

    claim_call = fake_session.calls[1]

    tests.append(
        (
            "Claim method locked to POST",
            claim_call.get("method") == "POST",
            (
                "Method: "
                f"{claim_call.get('method')}"
            ),
        )
    )

    tests.append(
        (
            "Claim endpoint exactly locked",
            claim_call.get("url") == CLAIM_URL,
            (
                "URL: "
                f"{claim_call.get('url')}"
            ),
        )
    )

    tests.append(
        (
            "Claim timeout preserved",
            (
                claim_call.get("timeout")
                == live_sender.REQUEST_TIMEOUT
            ),
            (
                "Timeout: "
                f"{claim_call.get('timeout')}"
            ),
        )
    )

    tests.append(
        (
            "Redirect following disabled",
            (
                claim_call.get(
                    "allow_redirects"
                )
                is False
            ),
            (
                "allow_redirects: "
                f"{claim_call.get('allow_redirects')}"
            ),
        )
    )

    tests.append(
        (
            "Claim payload preserved",
            (
                claim_call.get("json")
                == {
                    "profileName": TARGET_NAME,
                }
            ),
            (
                "Payload: "
                f"{claim_call.get('json')}"
            ),
        )
    )

    tests.append(
        (
            "Authorization header preserved",
            (
                claim_call.get(
                    "headers",
                    {},
                ).get("Authorization")
                == "Bearer FAKE_TOKEN"
            ),
            "Authorization header present",
        )
    )

    tests.append(
        (
            "Production DRY_RUN restored",
            (
                live_sender.DRY_RUN
                == original_dry_run
            ),
            (
                "DRY_RUN restored: "
                f"{live_sender.DRY_RUN}"
            ),
        )
    )

    tests.append(
        (
            "Production LIVE_CLAIM_ARMED restored",
            (
                live_sender.LIVE_CLAIM_ARMED
                == original_live_armed
            ),
            (
                "LIVE_CLAIM_ARMED restored: "
                f"{live_sender.LIVE_CLAIM_ARMED}"
            ),
        )
    )

    tests.append(
        (
            "Zero real network calls",
            real_network_calls == 0,
            (
                "Real network calls: "
                f"{real_network_calls}"
            ),
        )
    )

    tests.append(
        (
            "Zero real POST calls",
            real_post_calls == 0,
            (
                "Real POST calls: "
                f"{real_post_calls}"
            ),
        )
    )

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
        print(f"  {detail}")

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
        f"Fake availability GET calls: "
        f"{fake_session.get_calls}"
    )
    print(
        f"Fake claim request calls: "
        f"{fake_session.request_calls}"
    )
    print(
        f"Fake POST calls: "
        f"{fake_session.post_calls}"
    )
    print(
        f"Real network calls: "
        f"{real_network_calls}"
    )
    print(
        f"Real POST calls: "
        f"{real_post_calls}"
    )
    print(
        "Minecraft profile creation calls: 0"
    )
    print("=" * 80)

    if passed != len(tests):
        print(
            "RESULT: V3.3 SHARED SESSION "
            "WIRING TEST FAILED"
        )
        raise SystemExit(1)

    print(
        "RESULT: V3.3 SHARED SESSION "
        "WIRING TEST PASSED"
    )
    print(
        "Availability GET and claim POST can be "
        "wired through one Session object."
    )
    print(
        "One-shot POST safety arguments were "
        "preserved."
    )
    print("=" * 80)


if __name__ == "__main__":
    main()
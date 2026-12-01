_TEST_STATE = {"failed": False}

from claim import (
    ClaimStatus,
    build_claim_request,
)
from claim_transport import (
    ClaimTransportError,
    submit_claim_request,
)


class FakeResponse:
    def __init__(self, status_code, data=None):
        self.status_code = status_code
        self._data = data

    def json(self):
        if isinstance(self._data, Exception):
            raise self._data

        if self._data is None:
            return {}

        return self._data


def make_request():
    return build_claim_request(
        {
            "minecraft_token": "TEST_TOKEN",
        },
        "Zach",
    )


def fake_sender(response):
    def sender(**kwargs):
        return response

    return sender


def timeout_sender(**kwargs):
    raise TimeoutError("Simulated timeout")


def connection_error_sender(**kwargs):
    raise ConnectionError(
        "Simulated connection error"
    )


def run_test(
    number,
    name,
    sender,
    expected_status,
):
    request_data = make_request()

    result = submit_claim_request(
        request_data,
        sender=sender,
    )

    actual = result["status"]
    passed = actual == expected_status

    print(f"[{number:02}/10] {name}")
    print(f"  Expected: {expected_status}")
    print(f"  Actual:   {actual}")
    print(
        f"  Result:   "
        f"{'PASS' if passed else 'FAIL'}"
    )
    print()

    return passed


def main():
    print("=" * 68)
    print("PROFILEDROP - CLAIM TRANSPORT TEST")
    print("=" * 68)
    print("FAKE TRANSPORT ONLY")
    print("NO NETWORK / NO MINECRAFT REQUESTS")
    print("=" * 68)
    print()

    tests = []

    tests.append(
        run_test(
            1,
            "HTTP 200 success",
            fake_sender(
                FakeResponse(
                    200,
                    {
                        "id": "fake-id",
                        "name": "Zach",
                    },
                )
            ),
            ClaimStatus.SUCCESS,
        )
    )

    tests.append(
        run_test(
            2,
            "Duplicate",
            fake_sender(
                FakeResponse(
                    400,
                    {
                        "error": "DUPLICATE",
                        "errorMessage":
                            "Name already exists",
                    },
                )
            ),
            ClaimStatus.DUPLICATE,
        )
    )

    tests.append(
        run_test(
            3,
            "Not allowed",
            fake_sender(
                FakeResponse(
                    400,
                    {
                        "error": "NOT_ALLOWED",
                    },
                )
            ),
            ClaimStatus.NOT_ALLOWED,
        )
    )

    tests.append(
        run_test(
            4,
            "Not entitled",
            fake_sender(
                FakeResponse(
                    403,
                    {
                        "error": "NOT_ENTITLED",
                    },
                )
            ),
            ClaimStatus.NOT_ENTITLED,
        )
    )

    tests.append(
        run_test(
            5,
            "Authentication error",
            fake_sender(
                FakeResponse(401)
            ),
            ClaimStatus.AUTH_ERROR,
        )
    )

    tests.append(
        run_test(
            6,
            "Rate limited",
            fake_sender(
                FakeResponse(429)
            ),
            ClaimStatus.RATE_LIMITED,
        )
    )

    tests.append(
        run_test(
            7,
            "Server error",
            fake_sender(
                FakeResponse(503)
            ),
            ClaimStatus.SERVER_ERROR,
        )
    )

    tests.append(
        run_test(
            8,
            "Timeout",
            timeout_sender,
            ClaimStatus.TIMEOUT,
        )
    )

    tests.append(
        run_test(
            9,
            "Connection error",
            connection_error_sender,
            ClaimStatus.CONNECTION_ERROR,
        )
    )

    tests.append(
        run_test(
            10,
            "Unknown HTTP response",
            fake_sender(
                FakeResponse(
                    418,
                    {
                        "error": "SOMETHING_ELSE",
                    },
                )
            ),
            ClaimStatus.UNKNOWN_ERROR,
        )
    )

    print("-" * 68)

    # ------------------------------------------------
    # HARD LOCK TEST
    # ------------------------------------------------

    print("HARD LOCK TEST")

    try:
        submit_claim_request(
            make_request()
        )

    except ClaimTransportError:
        lock_passed = True
        print(
            "[PASS] Missing sender blocked."
        )

    else:
        lock_passed = False
        print(
            "[FAIL] Missing sender was not blocked."
        )

    print()

    passed = sum(tests) + int(lock_passed)
    total = len(tests) + 1

    print("=" * 68)
    print("SUMMARY")
    print("=" * 68)
    print(f"Passed: {passed}/{total}")
    print(f"Failed: {total - passed}")

    if passed == total:
        print(
            "RESULT: CLAIM TRANSPORT TEST PASSED"
        )
    else:
        print(
            "RESULT: CLAIM TRANSPORT TEST FAILED"
        )
        # V3.6: a failing test must fail the regression gate.
        _TEST_STATE['failed'] = True

    print("=" * 68)
    print(
        "No real HTTP transport was configured."
    )
    print(
        "No Minecraft profile request was sent."
    )
    print("=" * 68)


if __name__ == "__main__":
    main()

    if _TEST_STATE["failed"]:
        raise SystemExit(1)
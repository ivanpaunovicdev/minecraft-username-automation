_TEST_STATE = {"failed": False}

from claim import ClaimStatus
from claim_response import parse_claim_response


class FakeResponse:
    def __init__(
        self,
        status_code,
        json_data=None,
        invalid_json=False,
    ):
        self.status_code = status_code
        self._json_data = json_data
        self._invalid_json = invalid_json

    def json(self):
        if self._invalid_json:
            raise ValueError("Invalid JSON")

        return self._json_data


TESTS = [
    (
        "HTTP 200 success",
        FakeResponse(
            200,
            {
                "id": "fake-profile-id",
                "name": "Zach",
            },
        ),
        ClaimStatus.SUCCESS,
    ),
    (
        "HTTP 201 success",
        FakeResponse(
            201,
            {
                "id": "fake-profile-id",
                "name": "Zach",
            },
        ),
        ClaimStatus.SUCCESS,
    ),
    (
        "Duplicate name",
        FakeResponse(
            400,
            {
                "error": "DUPLICATE",
                "errorMessage": (
                    "Name is already taken."
                ),
            },
        ),
        ClaimStatus.DUPLICATE,
    ),
    (
        "Name not allowed",
        FakeResponse(
            400,
            {
                "error": "NOT_ALLOWED",
                "errorMessage": (
                    "Name is not allowed."
                ),
            },
        ),
        ClaimStatus.NOT_ALLOWED,
    ),
    (
        "Not entitled",
        FakeResponse(
            403,
            {
                "error": "NOT_ENTITLED",
                "errorMessage": (
                    "Account is not entitled."
                ),
            },
        ),
        ClaimStatus.NOT_ENTITLED,
    ),
    (
        "Nested NOT_ENTITLED",
        FakeResponse(
            400,
            {
                "error": "BAD_REQUEST",
                "errorMessage": (
                    "Could not create profile"
                ),
                "details": {
                    "status": "NOT_ENTITLED",
                },
            },
        ),
        ClaimStatus.NOT_ENTITLED,
    ),
    (
        "Authentication error",
        FakeResponse(
            401,
            {
                "error": "UNAUTHORIZED",
            },
        ),
        ClaimStatus.AUTH_ERROR,
    ),
    (
        "Rate limited",
        FakeResponse(
            429,
            {
                "error": "TOO_MANY_REQUESTS",
            },
        ),
        ClaimStatus.RATE_LIMITED,
    ),
    (
        "HTTP 500",
        FakeResponse(
            500,
            {
                "error": "SERVER_ERROR",
            },
        ),
        ClaimStatus.SERVER_ERROR,
    ),
    (
        "HTTP 503",
        FakeResponse(
            503,
            {
                "error": "SERVICE_UNAVAILABLE",
            },
        ),
        ClaimStatus.SERVER_ERROR,
    ),
    (
        "Unknown HTTP error",
        FakeResponse(
            418,
            {
                "error": "SOMETHING_UNKNOWN",
                "errorMessage": (
                    "Unknown test error"
                ),
            },
        ),
        ClaimStatus.UNKNOWN_ERROR,
    ),
    (
        "Invalid JSON error response",
        FakeResponse(
            400,
            invalid_json=True,
        ),
        ClaimStatus.UNKNOWN_ERROR,
    ),
]


def main():
    print("=" * 68)
    print("PROFILEDROP - CLAIM RESPONSE TEST")
    print("=" * 68)
    print("LOCAL SIMULATION ONLY")
    print("NO NETWORK / NO MINECRAFT REQUESTS")
    print("=" * 68)

    passed = 0

    for index, (
        name,
        response,
        expected,
    ) in enumerate(TESTS, start=1):

        result = parse_claim_response(
            response
        )

        actual = result.get("status")

        print()
        print(
            f"[{index:02d}/{len(TESTS):02d}] "
            f"{name}"
        )

        print(
            f"          HTTP: "
            f"{response.status_code}"
        )

        print(
            f"      Expected: {expected}"
        )

        print(
            f"        Actual: {actual}"
        )

        if actual == expected:
            print("        Result: PASS")
            passed += 1

        else:
            print("        Result: FAIL")

    failed = len(TESTS) - passed

    print()
    print("=" * 68)
    print("TEST SUMMARY")
    print("=" * 68)

    print(f"Passed: {passed}/{len(TESTS)}")
    print(f"Failed: {failed}")

    print("-" * 68)

    if failed == 0:
        print(
            "RESULT: CLAIM RESPONSE TEST PASSED"
        )
    else:
        print(
            "RESULT: CLAIM RESPONSE TEST FAILED"
        )
        # V3.6: a failing test must fail the regression gate.
        _TEST_STATE['failed'] = True

    print("-" * 68)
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
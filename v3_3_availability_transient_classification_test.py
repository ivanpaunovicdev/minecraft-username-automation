import requests

from availability_check import check_availability


TARGET_NAME = "Zach"

SESSION = {
    "minecraft_token": "FAKE_MINECRAFT_TOKEN",
}


# ============================================================
# FAKE RESPONSE
# ============================================================

class FakeResponse:
    def __init__(
        self,
        status_code,
        data=None,
        *,
        json_exception=None,
    ):
        self.status_code = status_code
        self._data = data
        self._json_exception = json_exception

    def json(self):
        if self._json_exception is not None:
            raise self._json_exception

        return self._data


# ============================================================
# HELPERS
# ============================================================

def run_case(
    *,
    response=None,
    exception=None,
):
    calls = {
        "count": 0,
    }

    def fake_get(
        url,
        *,
        headers=None,
        timeout=None,
    ):
        calls["count"] += 1

        if exception is not None:
            raise exception

        return response

    result = check_availability(
        SESSION,
        TARGET_NAME,
        http_get=fake_get,
    )

    return result, calls["count"]


def add_test(
    tests,
    name,
    actual,
    expected,
    calls,
):
    tests.append(
        (
            name,
            (
                actual == expected
                and calls == 1
            ),
            (
                f"Result: {actual} | "
                f"Expected: {expected} | "
                f"GET calls: {calls}"
            ),
        )
    )


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 78)
    print(
        "V3.3 AVAILABILITY TRANSIENT "
        "CLASSIFICATION TEST"
    )
    print("=" * 78)

    print("LOCAL FAKE HTTP ONLY")
    print("NO REAL NETWORK")
    print("NO POST")
    print("NO PROFILE CREATION")

    print("=" * 78)
    print()

    tests = []

    # --------------------------------------------------------
    # 1. NETWORK EXCEPTION -> TRANSIENT
    # --------------------------------------------------------

    result, calls = run_case(
        exception=requests.ConnectionError(
            "fake connection failure"
        )
    )

    add_test(
        tests,
        "Network RequestException is transient",
        result,
        "TRANSIENT_ERROR",
        calls,
    )

    # --------------------------------------------------------
    # 2. TIMEOUT -> TRANSIENT
    # --------------------------------------------------------

    result, calls = run_case(
        exception=requests.Timeout(
            "fake timeout"
        )
    )

    add_test(
        tests,
        "Network timeout is transient",
        result,
        "TRANSIENT_ERROR",
        calls,
    )

    # --------------------------------------------------------
    # 3. HTTP 500 -> TRANSIENT
    # --------------------------------------------------------

    result, calls = run_case(
        response=FakeResponse(
            500,
            {
                "error": "server error",
            },
        )
    )

    add_test(
        tests,
        "HTTP 500 is transient",
        result,
        "TRANSIENT_ERROR",
        calls,
    )

    # --------------------------------------------------------
    # 4. HTTP 503 -> TRANSIENT
    # --------------------------------------------------------

    result, calls = run_case(
        response=FakeResponse(
            503,
            {
                "error": "unavailable",
            },
        )
    )

    add_test(
        tests,
        "HTTP 503 is transient",
        result,
        "TRANSIENT_ERROR",
        calls,
    )

    # --------------------------------------------------------
    # 5. HTTP 599 -> TRANSIENT
    # --------------------------------------------------------

    result, calls = run_case(
        response=FakeResponse(
            599,
            {
                "error": "server error",
            },
        )
    )

    add_test(
        tests,
        "HTTP 599 is transient",
        result,
        "TRANSIENT_ERROR",
        calls,
    )

    # --------------------------------------------------------
    # 6. HTTP 401 -> FATAL AUTH ERROR
    # --------------------------------------------------------

    result, calls = run_case(
        response=FakeResponse(
            401,
            {
                "error": "Unauthorized",
            },
        )
    )

    add_test(
        tests,
        "HTTP 401 remains AUTH_ERROR",
        result,
        "AUTH_ERROR",
        calls,
    )

    # --------------------------------------------------------
    # 7. HTTP 429 -> FATAL RATE LIMIT
    # --------------------------------------------------------

    result, calls = run_case(
        response=FakeResponse(
            429,
            {
                "error": "Too Many Requests",
            },
        )
    )

    add_test(
        tests,
        "HTTP 429 remains RATE_LIMITED",
        result,
        "RATE_LIMITED",
        calls,
    )

    # --------------------------------------------------------
    # 8. OTHER 4XX -> ERROR, NOT TRANSIENT
    # --------------------------------------------------------

    result, calls = run_case(
        response=FakeResponse(
            400,
            {
                "error": "Bad Request",
            },
        )
    )

    add_test(
        tests,
        "HTTP 400 remains ERROR",
        result,
        "ERROR",
        calls,
    )

    # --------------------------------------------------------
    # 9. MALFORMED 200 JSON -> ERROR
    # --------------------------------------------------------

    result, calls = run_case(
        response=FakeResponse(
            200,
            json_exception=ValueError(
                "fake invalid JSON"
            ),
        )
    )

    add_test(
        tests,
        "Malformed HTTP 200 JSON remains ERROR",
        result,
        "ERROR",
        calls,
    )

    # --------------------------------------------------------
    # 10. NON-DICT 200 -> ERROR
    # --------------------------------------------------------

    result, calls = run_case(
        response=FakeResponse(
            200,
            ["AVAILABLE"],
        )
    )

    add_test(
        tests,
        "Non-dict HTTP 200 remains ERROR",
        result,
        "ERROR",
        calls,
    )

    # --------------------------------------------------------
    # 11. MISSING STATUS -> ERROR
    # --------------------------------------------------------

    result, calls = run_case(
        response=FakeResponse(
            200,
            {
                "something": "else",
            },
        )
    )

    add_test(
        tests,
        "Missing status remains ERROR",
        result,
        "ERROR",
        calls,
    )

    # --------------------------------------------------------
    # 12. VALID DUPLICATE PRESERVED
    # --------------------------------------------------------

    result, calls = run_case(
        response=FakeResponse(
            200,
            {
                "status": "DUPLICATE",
            },
        )
    )

    add_test(
        tests,
        "Valid DUPLICATE preserved",
        result,
        "DUPLICATE",
        calls,
    )

    # --------------------------------------------------------
    # 13. VALID AVAILABLE PRESERVED
    # --------------------------------------------------------

    result, calls = run_case(
        response=FakeResponse(
            200,
            {
                "status": "AVAILABLE",
            },
        )
    )

    add_test(
        tests,
        "Valid AVAILABLE preserved",
        result,
        "AVAILABLE",
        calls,
    )

    # ========================================================
    # RESULTS
    # ========================================================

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

        print(
            f"  {detail}"
        )

        if condition:
            passed += 1
            print("  Result: PASS")

        else:
            print("  Result: FAIL")

        print()

    print("=" * 78)
    print("SUMMARY")
    print("=" * 78)

    print(
        f"Passed: {passed}/{len(tests)}"
    )

    print(
        f"Failed: {len(tests) - passed}"
    )

    print(
        "Real network calls: 0"
    )

    print(
        "Real POST calls: 0"
    )

    print(
        "Minecraft profile creation calls: 0"
    )

    print("=" * 78)

    if passed != len(tests):
        raise SystemExit(1)

    print(
        "RESULT: V3.3 AVAILABILITY TRANSIENT "
        "CLASSIFICATION TEST PASSED"
    )


if __name__ == "__main__":
    main()
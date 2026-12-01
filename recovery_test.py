import time
from dataclasses import dataclass

import requests

from logger import log


MAX_RETRIES = 3
RETRY_DELAY = 0.10


@dataclass
class FakeResponse:
    status_code: int

    def json(self):
        return {}


class Scenario:
    def __init__(self, name, outcomes):
        self.name = name
        self.outcomes = list(outcomes)
        self.calls = 0

    def request(self):
        self.calls += 1

        if not self.outcomes:
            raise RuntimeError(
                "Scenario exhausted unexpectedly."
            )

        outcome = self.outcomes.pop(0)

        if isinstance(outcome, Exception):
            raise outcome

        return FakeResponse(outcome)


def classify_response(response):
    code = response.status_code

    if 200 <= code < 300:
        return "SUCCESS"

    if code == 429:
        return "RATE_LIMIT"

    if 500 <= code <= 599:
        return "SERVER_ERROR"

    if code == 401:
        return "AUTH_ERROR"

    if code == 403:
        return "FORBIDDEN"

    if code == 404:
        return "NOT_FOUND"

    return "HTTP_ERROR"


def simulated_request_with_recovery(scenario):
    """
    SIMULATION ONLY.

    No Minecraft request is sent by this function.
    """

    for attempt in range(1, MAX_RETRIES + 1):

        log(
            f"[TEST] {scenario.name} | "
            f"attempt {attempt}/{MAX_RETRIES}"
        )

        try:
            response = scenario.request()

        except requests.Timeout:
            log("[RECOVERY] Timeout detected.")

            if attempt == MAX_RETRIES:
                return "FAILED_TIMEOUT"

            time.sleep(RETRY_DELAY)
            continue

        except requests.ConnectionError:
            log("[RECOVERY] Connection error detected.")

            if attempt == MAX_RETRIES:
                return "FAILED_CONNECTION"

            time.sleep(RETRY_DELAY)
            continue

        except requests.RequestException as exc:
            log(
                f"[RECOVERY] Request error: "
                f"{type(exc).__name__}"
            )
            return "FAILED_REQUEST"

        result = classify_response(response)

        log(
            f"[TEST] HTTP {response.status_code} "
            f"-> {result}"
        )

        if result == "SUCCESS":
            return "SUCCESS"

        if result == "RATE_LIMIT":
            # In the real implementation we must respect the
            # server's retry policy. This test deliberately
            # uses only a tiny simulated delay.
            if attempt == MAX_RETRIES:
                return "FAILED_RATE_LIMIT"

            log("[RECOVERY] Simulated rate-limit backoff.")
            time.sleep(RETRY_DELAY)
            continue

        if result == "SERVER_ERROR":
            if attempt == MAX_RETRIES:
                return "FAILED_SERVER"

            log("[RECOVERY] Simulated server-error retry.")
            time.sleep(RETRY_DELAY)
            continue

        # 401/403/404/etc. are deliberately NOT retried here.
        return result

    return "FAILED_UNKNOWN"


def run_test(name, outcomes, expected):
    print()
    print("-" * 64)

    scenario = Scenario(name, outcomes)

    result = simulated_request_with_recovery(
        scenario
    )

    passed = result == expected

    log(
        f"[{'PASS' if passed else 'FAIL'}] "
        f"{name} | result={result} | "
        f"calls={scenario.calls}"
    )

    if not passed:
        log(
            f"[FAIL] Expected {expected}, "
            f"received {result}"
        )

    return passed


def main():
    print("=" * 64)
    print("PROFILEDROP - RECOVERY TEST")
    print("=" * 64)
    print("SIMULATION ONLY - NO MINECRAFT CLAIM REQUESTS")
    print("=" * 64)

    tests = [
        (
            "Immediate success",
            [200],
            "SUCCESS"
        ),
        (
            "Timeout then success",
            [
                requests.Timeout(),
                200
            ],
            "SUCCESS"
        ),
        (
            "Connection error then success",
            [
                requests.ConnectionError(),
                200
            ],
            "SUCCESS"
        ),
        (
            "429 then success",
            [
                429,
                200
            ],
            "SUCCESS"
        ),
        (
            "500 then success",
            [
                500,
                200
            ],
            "SUCCESS"
        ),
        (
            "Repeated timeout",
            [
                requests.Timeout(),
                requests.Timeout(),
                requests.Timeout()
            ],
            "FAILED_TIMEOUT"
        ),
        (
            "Repeated 429",
            [
                429,
                429,
                429
            ],
            "FAILED_RATE_LIMIT"
        ),
        (
            "Repeated 500",
            [
                500,
                500,
                500
            ],
            "FAILED_SERVER"
        ),
        (
            "401 auth error",
            [401],
            "AUTH_ERROR"
        ),
        (
            "403 forbidden",
            [403],
            "FORBIDDEN"
        ),
        (
            "404 not found",
            [404],
            "NOT_FOUND"
        ),
    ]

    passed = 0

    for name, outcomes, expected in tests:
        if run_test(
            name,
            outcomes,
            expected
        ):
            passed += 1

    print()
    print("=" * 64)

    total = len(tests)

    log(
        f"RECOVERY TEST RESULT: "
        f"{passed}/{total} PASSED"
    )

    if passed == total:
        log("[PASS] Recovery layer simulation passed.")
    else:
        log("[FAIL] Recovery layer requires attention.")

    log(
        "[LOCK] No live Minecraft request "
        "was sent during this test."
    )

    print("=" * 64)


if __name__ == "__main__":
    main()
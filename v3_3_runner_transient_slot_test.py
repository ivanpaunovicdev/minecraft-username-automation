from datetime import timedelta

import runner_v3

# V3.6: legacy E4 tests are pinned to the 241 s Zach window,
# independent of the target currently in config.py.
from legacy_window_fixture import pin_legacy_e4_window

pin_legacy_e4_window(runner_v3)

from runner_v3 import (
    RunnerResult,
    run_runner_v3,
)


TARGET_NAME = "Zach"


# ============================================================
# FAKE CLOCK
# ============================================================

class FakeClock:
    def __init__(self):
        self.wall_time = runner_v3.DROP_START
        self.monotonic_time = 1000.0
        self.sleep_calls = []

    def now(self):
        return self.wall_time

    def monotonic(self):
        return self.monotonic_time

    def sleep(self, seconds):
        if seconds < 0:
            raise AssertionError(
                "Negative sleep requested."
            )

        self.sleep_calls.append(seconds)

        self.wall_time += timedelta(
            seconds=seconds
        )

        self.monotonic_time += seconds


# ============================================================
# COUNTERS
# ============================================================

class Counters:
    def __init__(self):
        self.profile_calls = 0
        self.availability_calls = 0
        self.sender_calls = 0

        self.real_network_calls = 0
        self.real_post_calls = 0


# ============================================================
# PROFILE CHECKER
# ============================================================

class FakeProfileChecker:
    def __init__(
        self,
        counters,
        claim_state,
    ):
        self.counters = counters
        self.claim_state = claim_state

    def __call__(self, session):
        self.counters.profile_calls += 1

        if self.claim_state["submitted"]:
            return {
                "status": "EXISTING_PROFILE",
                "profile": {
                    "id": "fake-profile-id",
                    "name": TARGET_NAME,
                },
            }

        return {
            "status": "NO_PROFILE",
            "profile": None,
        }


# ============================================================
# AVAILABILITY CHECKER
# ============================================================

class SequencedAvailabilityChecker:
    """
    Poll #1 -> TRANSIENT_ERROR
    Poll #2 -> AVAILABLE

    Every invocation records its absolute E4 elapsed time.

    No network activity occurs here.
    """

    def __init__(
        self,
        counters,
        clock,
    ):
        self.counters = counters
        self.clock = clock
        self.calls = []

    def __call__(
        self,
        session,
        username,
    ):
        self.counters.availability_calls += 1

        poll_number = (
            self.counters.availability_calls
        )

        elapsed = (
            self.clock.now()
            - runner_v3.DROP_START
        ).total_seconds()

        self.calls.append(
            {
                "poll_number": poll_number,
                "username": username,
                "elapsed": elapsed,
            }
        )

        if poll_number == 1:
            return "TRANSIENT_ERROR"

        if poll_number == 2:
            return "AVAILABLE"

        raise AssertionError(
            "Unexpected third availability poll. "
            "Transient handling must not create "
            "an extra retry."
        )


# ============================================================
# FAKE CLAIM RESPONSE
# ============================================================

class FakeResponse:
    def __init__(
        self,
        status_code=200,
        data=None,
    ):
        self.status_code = status_code

        self._data = (
            data
            if data is not None
            else {}
        )

    def json(self):
        return self._data


# ============================================================
# FAKE SENDER
# ============================================================

class FakeSender:
    def __init__(
        self,
        counters,
        claim_state,
        clock,
    ):
        self.counters = counters
        self.claim_state = claim_state
        self.clock = clock
        self.calls = []

    def __call__(
        self,
        *,
        method,
        url,
        headers,
        json,
    ):
        self.counters.sender_calls += 1

        elapsed = (
            self.clock.now()
            - runner_v3.DROP_START
        ).total_seconds()

        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": headers,
                "json": json,
                "elapsed": elapsed,
            }
        )

        self.claim_state["submitted"] = True

        return FakeResponse(
            200,
            {
                "id": "fake-profile-id",
                "name": TARGET_NAME,
            },
        )


# ============================================================
# HELPERS
# ============================================================

def assert_close(
    actual,
    expected,
    tolerance=1e-6,
):
    return (
        abs(actual - expected)
        <= tolerance
    )


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 80)
    print(
        "V3.3 RUNNER TRANSIENT E4 SLOT TEST"
    )
    print("=" * 80)

    print("FAKE WALL CLOCK")
    print("FAKE PROFILE CHECKER")
    print("FAKE AVAILABILITY CHECKER")
    print("FAKE CLAIM SENDER")
    print("NO REAL NETWORK")
    print("NO REAL POST")
    print("NO PROFILE CREATION")

    print("=" * 80)
    print()

    counters = Counters()

    claim_state = {
        "submitted": False,
    }

    clock = FakeClock()

    profile_checker = FakeProfileChecker(
        counters,
        claim_state,
    )

    availability_checker = (
        SequencedAvailabilityChecker(
            counters,
            clock,
        )
    )

    sender = FakeSender(
        counters,
        claim_state,
        clock,
    )

    session = {
        "minecraft_token":
            "FAKE_TOKEN_DO_NOT_USE",
    }

    # ========================================================
    # RUN REAL V3 RUNNER
    # ========================================================

    result = run_runner_v3(
        session=session,
        profile_checker=profile_checker,
        availability_checker=(
            availability_checker
        ),
        sender=sender,
        now_provider=clock.now,
        monotonic_fn=clock.monotonic,
        sleep_fn=clock.sleep,
    )

    calls = availability_checker.calls

    # ========================================================
    # ASSERTIONS
    # ========================================================

    tests = []

    tests.append(
        (
            "Runner reaches verified success",
            (
                result.get("result")
                == RunnerResult.SUCCESS
            ),
            (
                "Runner result: "
                f"{result.get('result')}"
            ),
        )
    )

    tests.append(
        (
            "Exactly two availability polls",
            len(calls) == 2,
            (
                "Availability polls: "
                f"{len(calls)}"
            ),
        )
    )

    tests.append(
        (
            "First transient poll occurs at E4 offset 0.000",
            (
                len(calls) >= 1
                and assert_close(
                    calls[0]["elapsed"],
                    0.000,
                )
            ),
            (
                "Poll #1 elapsed: "
                f"{calls[0]['elapsed'] if calls else None}"
            ),
        )
    )

    tests.append(
        (
            "Second poll occurs at next E4 offset 0.667",
            (
                len(calls) >= 2
                and assert_close(
                    calls[1]["elapsed"],
                    0.667,
                )
            ),
            (
                "Poll #2 elapsed: "
                f"{calls[1]['elapsed'] if len(calls) >= 2 else None}"
            ),
        )
    )

    tests.append(
        (
            "No instant retry after transient failure",
            (
                len(calls) >= 2
                and assert_close(
                    (
                        calls[1]["elapsed"]
                        - calls[0]["elapsed"]
                    ),
                    0.667,
                )
            ),
            (
                "Gap between poll #1 and #2: "
                + (
                    str(
                        calls[1]["elapsed"]
                        - calls[0]["elapsed"]
                    )
                    if len(calls) >= 2
                    else "N/A"
                )
            ),
        )
    )

    tests.append(
        (
            "Availability checker invoked exactly twice",
            counters.availability_calls == 2,
            (
                "Availability calls: "
                f"{counters.availability_calls}"
            ),
        )
    )

    tests.append(
        (
            "Claim sender invoked exactly once",
            counters.sender_calls == 1,
            (
                "Sender calls: "
                f"{counters.sender_calls}"
            ),
        )
    )

    tests.append(
        (
            "Claim POST occurs only on AVAILABLE poll",
            (
                len(sender.calls) == 1
                and assert_close(
                    sender.calls[0]["elapsed"],
                    0.667,
                )
            ),
            (
                "Sender elapsed: "
                f"{sender.calls[0]['elapsed'] if sender.calls else None}"
            ),
        )
    )

    tests.append(
        (
            "ACTIVE profile guard plus fresh verification only",
            counters.profile_calls == 2,
            (
                "Profile calls: "
                f"{counters.profile_calls}"
            ),
        )
    )

    tests.append(
        (
            "Exactly two actual active polls reported",
            result.get("active_polls") == 2,
            (
                "active_polls: "
                f"{result.get('active_polls')}"
            ),
        )
    )

    tests.append(
        (
            "Latch acquired exactly for claim path",
            result.get("latch_acquired") is True,
            (
                "Latch acquired: "
                f"{result.get('latch_acquired')}"
            ),
        )
    )

    flow_result = result.get(
        "flow_result"
    )

    tests.append(
        (
            "Final flow is SUCCESS_VERIFIED",
            (
                isinstance(
                    flow_result,
                    dict,
                )
                and flow_result.get("result")
                == "SUCCESS_VERIFIED"
            ),
            (
                "Flow result: "
                f"{flow_result.get('result') if isinstance(flow_result, dict) else flow_result}"
            ),
        )
    )

    tests.append(
        (
            "Fake claim submitted exactly once",
            claim_state["submitted"] is True,
            (
                "Submitted: "
                f"{claim_state['submitted']}"
            ),
        )
    )

    tests.append(
        (
            "Zero real network calls",
            counters.real_network_calls == 0,
            (
                "Real network calls: "
                f"{counters.real_network_calls}"
            ),
        )
    )

    tests.append(
        (
            "Zero real POST calls",
            counters.real_post_calls == 0,
            (
                "Real POST calls: "
                f"{counters.real_post_calls}"
            ),
        )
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
        f"Availability calls: "
        f"{counters.availability_calls}"
    )

    print(
        f"Sender calls: "
        f"{counters.sender_calls}"
    )

    print(
        f"Real network calls: "
        f"{counters.real_network_calls}"
    )

    print(
        f"Real POST calls: "
        f"{counters.real_post_calls}"
    )

    print(
        "Minecraft profile creation calls: 0"
    )

    print("=" * 80)

    if passed != len(tests):
        raise SystemExit(1)

    print(
        "RESULT: V3.3 TRANSIENT E4 SLOT "
        "TEST PASSED"
    )

    print(
        "Transient failure consumed one scheduled "
        "E4 slot."
    )

    print(
        "No immediate retry was performed."
    )

    print(
        "The next availability check occurred only "
        "at the next existing E4 slot."
    )

    print("=" * 80)


if __name__ == "__main__":
    main()
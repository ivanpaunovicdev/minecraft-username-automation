from datetime import timedelta

from config import (
    DROP_START,
    DROP_END,
)
from runner import (
    RunnerResult,
    get_window_state,
    get_pre_window_sleep,
    run_runner,
)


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


class SequenceClock:
    def __init__(self, values):
        self.values = list(values)
        self.index = 0

    def __call__(self):
        if self.index >= len(self.values):
            return self.values[-1]

        value = self.values[self.index]
        self.index += 1
        return value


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
    def __init__(self, states):
        self.states = list(states)
        self.call_count = 0

    def __call__(
        self,
        session,
        username,
    ):
        self.call_count += 1

        if not self.states:
            return "ERROR"

        if len(self.states) == 1:
            return self.states[0]

        return self.states.pop(0)


class FakeSender:
    def __init__(
        self,
        response=None,
        exception=None,
    ):
        self.response = response
        self.exception = exception
        self.call_count = 0

    def __call__(
        self,
        *,
        method,
        url,
        headers,
        json,
    ):
        self.call_count += 1

        if self.exception is not None:
            raise self.exception

        return self.response


class FakeSleep:
    def __init__(self):
        self.call_count = 0
        self.values = []

    def __call__(self, seconds):
        self.call_count += 1
        self.values.append(seconds)


def no_profile():
    return {
        "status": "NO_PROFILE",
        "profile": None,
    }


def existing_target():
    return {
        "status": "EXISTING_PROFILE",
        "profile": {
            "id": "fake-profile-id",
            "name": "Zach",
        },
    }


def existing_other():
    return {
        "status": "EXISTING_PROFILE",
        "profile": {
            "id": "other-profile-id",
            "name": "OtherName",
        },
    }


def success_response():
    return FakeResponse(
        200,
        {
            "id": "fake-profile-id",
            "name": "Zach",
        },
    )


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


def almost_equal(
    value,
    expected,
    tolerance=0.000001,
):
    return (
        abs(value - expected)
        <= tolerance
    )


def main():
    print("=" * 72)
    print("PROFILEDROP - RUNNER TEST")
    print("=" * 72)

    print(
        "OPTIMIZED ACTIVE-POLLING CONTRACT"
    )

    print(
        "LOCAL SIMULATION - NO NETWORK"
    )

    print(
        "NO REAL MINECRAFT REQUESTS"
    )

    print("=" * 72)
    print()

    passed = 0
    total_tests = 10

    # ------------------------------------------------
    # 1. WINDOW CALCULATION
    # ------------------------------------------------

    before = get_window_state(
        now=(
            DROP_START
            - timedelta(seconds=1)
        ),
        drop_start=DROP_START,
        drop_end=DROP_END,
    )

    active_start = get_window_state(
        now=DROP_START,
        drop_start=DROP_START,
        drop_end=DROP_END,
    )

    active_end = get_window_state(
        now=DROP_END,
        drop_start=DROP_START,
        drop_end=DROP_END,
    )

    expired = get_window_state(
        now=(
            DROP_END
            + timedelta(seconds=1)
        ),
        drop_start=DROP_START,
        drop_end=DROP_END,
    )

    ok = (
        before == "BEFORE"
        and active_start == "ACTIVE"
        and active_end == "ACTIVE"
        and expired == "EXPIRED"
    )

    passed += int(ok)

    print_test(
        1,
        total_tests,
        "Drop-window boundaries",
        ok,
    )

    # ------------------------------------------------
    # 2. ADAPTIVE PRE-WINDOW SLEEP
    # ------------------------------------------------

    sleep_cases = [
        (7200.0, 60.0),
        (3601.0, 60.0),
        (3600.0, 10.0),
        (601.0, 10.0),
        (600.0, 2.0),
        (61.0, 2.0),
        (60.0, 0.5),
        (11.0, 0.5),
        (10.0, 0.10),
        (1.1, 0.10),
        (1.0, 0.02),
        (0.5, 0.02),
        (0.01, 0.01),
        (0.0, 0.0),
    ]

    adaptive_ok = True

    for remaining, expected in sleep_cases:
        now = (
            DROP_START
            - timedelta(
                seconds=remaining
            )
        )

        actual = get_pre_window_sleep(
            now=now,
            drop_start=DROP_START,
        )

        case_ok = almost_equal(
            actual,
            expected,
        )

        adaptive_ok = (
            adaptive_ok and case_ok
        )

    passed += int(adaptive_ok)

    print_test(
        2,
        total_tests,
        "Adaptive pre-window sleep",
        adaptive_ok,
    )

    # ------------------------------------------------
    # 3. SLEEP NEVER OVERSHOOTS
    # ------------------------------------------------

    remaining_values = [
        7200.0,
        3600.0,
        600.0,
        60.0,
        10.0,
        1.0,
        0.5,
        0.019,
        0.001,
    ]

    overshoot_ok = True

    for remaining in remaining_values:
        now = (
            DROP_START
            - timedelta(
                seconds=remaining
            )
        )

        sleep_seconds = (
            get_pre_window_sleep(
                now=now,
                drop_start=DROP_START,
            )
        )

        case_ok = (
            sleep_seconds
            <= remaining + 0.000001
        )

        overshoot_ok = (
            overshoot_ok and case_ok
        )

    passed += int(overshoot_ok)

    print_test(
        3,
        total_tests,
        "Pre-window sleep does not overshoot",
        overshoot_ok,
    )

    # ------------------------------------------------
    # 4. BEFORE = ZERO API
    # ------------------------------------------------

    profile_checker = (
        FakeProfileChecker(
            [
                no_profile(),
            ]
        )
    )

    availability_checker = (
        FakeAvailabilityChecker(
            [
                "AVAILABLE",
            ]
        )
    )

    sender = FakeSender(
        response=success_response()
    )

    sleep = FakeSleep()

    clock = SequenceClock(
        [
            DROP_START
            - timedelta(seconds=2),

            DROP_START
            - timedelta(seconds=1),
        ]
    )

    result = run_runner(
        session=TEST_SESSION,
        profile_checker=profile_checker,
        availability_checker=(
            availability_checker
        ),
        sender=sender,
        now_provider=clock,
        sleep_fn=sleep,
        active_poll_interval=0,
        max_cycles=2,
    )

    ok = (
        result["result"]
        == RunnerResult.MAX_CYCLES
        and profile_checker.call_count == 0
        and availability_checker.call_count == 0
        and sender.call_count == 0
        and sleep.call_count == 1
        and almost_equal(
            sleep.values[0],
            0.10,
        )
        and not result[
            "latch_acquired"
        ]
    )

    passed += int(ok)

    print_test(
        4,
        total_tests,
        "BEFORE performs zero API activity",
        ok,
    )

    # ------------------------------------------------
    # 5. ACTIVE ENTRY + IMMEDIATE AVAILABLE
    #
    # Desired contract:
    #
    # profile GET #1 = ACTIVE guard
    # availability = AVAILABLE
    # POST = exactly once
    # profile GET #2 = post-claim verification
    # ------------------------------------------------

    profile_checker = (
        FakeProfileChecker(
            [
                no_profile(),
                existing_target(),
            ]
        )
    )

    availability_checker = (
        FakeAvailabilityChecker(
            [
                "AVAILABLE",
            ]
        )
    )

    sender = FakeSender(
        response=success_response()
    )

    result = run_runner(
        session=TEST_SESSION,
        profile_checker=profile_checker,
        availability_checker=(
            availability_checker
        ),
        sender=sender,
        now_provider=lambda: DROP_START,
        sleep_fn=lambda seconds: None,
        active_poll_interval=0,
        max_cycles=5,
    )

    ok = (
        result["result"]
        == RunnerResult.SUCCESS
        and profile_checker.call_count == 2
        and availability_checker.call_count == 1
        and sender.call_count == 1
        and result["latch_acquired"]
    )

    passed += int(ok)

    print_test(
        5,
        total_tests,
        (
            "ACTIVE guard + immediate "
            "AVAILABLE"
        ),
        ok,
    )

    # ------------------------------------------------
    # 6. CORE OPTIMIZATION CONTRACT
    #
    # DUPLICATE -> DUPLICATE -> AVAILABLE
    #
    # Desired:
    # profile checker = 2 total
    #
    #   1. ACTIVE entry guard
    #   2. post-claim verification
    #
    # NOT one profile GET per DUPLICATE.
    # ------------------------------------------------

    profiles = FakeProfileChecker(
        [
            no_profile(),
            existing_target(),
        ]
    )

    availability = (
        FakeAvailabilityChecker(
            [
                "DUPLICATE",
                "DUPLICATE",
                "AVAILABLE",
            ]
        )
    )

    sender = FakeSender(
        response=success_response()
    )

    sleep = FakeSleep()

    clock = SequenceClock(
        [
            DROP_START,
            DROP_START
            + timedelta(
                milliseconds=100
            ),
            DROP_START
            + timedelta(
                milliseconds=200
            ),
        ]
    )

    result = run_runner(
        session=TEST_SESSION,
        profile_checker=profiles,
        availability_checker=availability,
        sender=sender,
        now_provider=clock,
        sleep_fn=sleep,
        active_poll_interval=0.10,
        max_cycles=5,
    )

    ok = (
        result["result"]
        == RunnerResult.SUCCESS
        and profiles.call_count == 2
        and availability.call_count == 3
        and sender.call_count == 1
        and sleep.call_count == 2
        and result["latch_acquired"]
    )

    print(
        "  Profile calls:      "
        f"{profiles.call_count} "
        "(expected 2)"
    )

    print(
        "  Availability calls: "
        f"{availability.call_count} "
        "(expected 3)"
    )

    print(
        "  POST calls:         "
        f"{sender.call_count} "
        "(expected 1)"
    )

    print(
        "  WAIT sleeps:        "
        f"{sleep.call_count} "
        "(expected 2)"
    )

    passed += int(ok)

    print_test(
        6,
        total_tests,
        (
            "DUPLICATE polling does not "
            "repeat profile guard"
        ),
        ok,
    )

    # ------------------------------------------------
    # 7. EXISTING PROFILE AT ACTIVE ENTRY
    #
    # Must stop before availability and POST.
    # ------------------------------------------------

    profiles = FakeProfileChecker(
        [
            existing_other(),
        ]
    )

    availability = (
        FakeAvailabilityChecker(
            [
                "AVAILABLE",
            ]
        )
    )

    sender = FakeSender(
        response=success_response()
    )

    result = run_runner(
        session=TEST_SESSION,
        profile_checker=profiles,
        availability_checker=availability,
        sender=sender,
        now_provider=lambda: DROP_START,
        sleep_fn=lambda seconds: None,
        active_poll_interval=0,
        max_cycles=5,
    )

    ok = (
        result["result"]
        == RunnerResult.STOP
        and profiles.call_count == 1
        and availability.call_count == 0
        and sender.call_count == 0
        and not result[
            "latch_acquired"
        ]
    )

    passed += int(ok)

    print_test(
        7,
        total_tests,
        (
            "Existing profile blocks "
            "availability and POST"
        ),
        ok,
    )

    # ------------------------------------------------
    # 8. TIMEOUT = ONE POST, NO RETRY
    #
    # Desired profile calls:
    #
    # #1 ACTIVE guard
    # #2 post-attempt verification
    # ------------------------------------------------

    profiles = FakeProfileChecker(
        [
            no_profile(),
            no_profile(),
        ]
    )

    availability = (
        FakeAvailabilityChecker(
            [
                "AVAILABLE",
            ]
        )
    )

    sender = FakeSender(
        exception=TimeoutError(
            "Simulated timeout"
        )
    )

    sleep = FakeSleep()

    result = run_runner(
        session=TEST_SESSION,
        profile_checker=profiles,
        availability_checker=availability,
        sender=sender,
        now_provider=lambda: DROP_START,
        sleep_fn=sleep,
        active_poll_interval=0,
        max_cycles=5,
    )

    ok = (
        result["result"]
        == RunnerResult.STOP
        and profiles.call_count == 2
        and availability.call_count == 1
        and sender.call_count == 1
        and sleep.call_count == 0
        and result["latch_acquired"]
        and
        result["flow_result"]["result"]
        == "NO_PROFILE_AFTER_ATTEMPT"
    )

    passed += int(ok)

    print_test(
        8,
        total_tests,
        (
            "Timeout verifies profile "
            "without retry"
        ),
        ok,
    )

    # ------------------------------------------------
    # 9. EXPIRED = ZERO API
    # ------------------------------------------------

    profile_checker = (
        FakeProfileChecker(
            [
                no_profile(),
            ]
        )
    )

    availability_checker = (
        FakeAvailabilityChecker(
            [
                "AVAILABLE",
            ]
        )
    )

    sender = FakeSender(
        response=success_response()
    )

    result = run_runner(
        session=TEST_SESSION,
        profile_checker=profile_checker,
        availability_checker=(
            availability_checker
        ),
        sender=sender,
        now_provider=lambda: (
            DROP_END
            + timedelta(seconds=1)
        ),
        sleep_fn=lambda seconds: None,
        active_poll_interval=0,
        max_cycles=5,
    )

    ok = (
        result["result"]
        == RunnerResult.EXPIRED
        and profile_checker.call_count == 0
        and availability_checker.call_count == 0
        and sender.call_count == 0
        and not result[
            "latch_acquired"
        ]
    )

    passed += int(ok)

    print_test(
        9,
        total_tests,
        (
            "Expired window blocks "
            "all API activity"
        ),
        ok,
    )

    # ------------------------------------------------
    # 10. BEFORE -> ACTIVE
    #
    # No API before start.
    # Once ACTIVE:
    #   guard once
    #   availability once
    #   POST once
    #   verification once
    # ------------------------------------------------

    profiles = FakeProfileChecker(
        [
            no_profile(),
            existing_target(),
        ]
    )

    availability = (
        FakeAvailabilityChecker(
            [
                "AVAILABLE",
            ]
        )
    )

    sender = FakeSender(
        response=success_response()
    )

    sleep = FakeSleep()

    clock = SequenceClock(
        [
            DROP_START
            - timedelta(
                milliseconds=100
            ),
            DROP_START,
        ]
    )

    result = run_runner(
        session=TEST_SESSION,
        profile_checker=profiles,
        availability_checker=availability,
        sender=sender,
        now_provider=clock,
        sleep_fn=sleep,
        active_poll_interval=0,
        max_cycles=5,
    )

    ok = (
        result["result"]
        == RunnerResult.SUCCESS
        and profiles.call_count == 2
        and availability.call_count == 1
        and sender.call_count == 1
        and sleep.call_count == 1
        and almost_equal(
            sleep.values[0],
            0.02,
        )
        and result["latch_acquired"]
    )

    passed += int(ok)

    print_test(
        10,
        total_tests,
        (
            "BEFORE -> ACTIVE keeps "
            "single ACTIVE guard"
        ),
        ok,
    )

    # ------------------------------------------------
    # SUMMARY
    # ------------------------------------------------

    print("=" * 72)
    print("SUMMARY")
    print("=" * 72)

    print(
        f"Passed: {passed}/{total_tests}"
    )

    print(
        f"Failed: "
        f"{total_tests - passed}"
    )

    print()

    if passed == total_tests:
        print(
            "RESULT: OPTIMIZED RUNNER "
            "CONTRACT PASSED"
        )

    else:
        print(
            "RESULT: OPTIMIZED RUNNER "
            "CONTRACT NOT YET SATISFIED"
        )

    print()
    print("-" * 72)

    print(
        "Expected optimized invariant:"
    )

    print(
        "1. BEFORE: zero Minecraft API."
    )

    print(
        "2. ACTIVE entry: profile guard once."
    )

    print(
        "3. DUPLICATE polling: availability only."
    )

    print(
        "4. AVAILABLE: latch before one POST."
    )

    print(
        "5. Post-attempt profile verification remains."
    )

    print(
        "6. No automatic POST retry."
    )

    print(
        "7. EXPIRED: zero Minecraft API."
    )

    print()
    print(
        "Fake components only."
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
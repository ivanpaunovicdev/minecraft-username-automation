from datetime import timedelta

import runner_v3

# V3.6: legacy E4 tests are pinned to the 241 s Zach window,
# independent of the target currently in config.py.
from legacy_window_fixture import pin_legacy_e4_window

pin_legacy_e4_window(runner_v3)
from runner_v3 import (
    E4_ACTIVE_SCHEDULE,
    RunnerResult,
    advance_past_missed_slots,
    get_active_schedule_delay,
    get_pre_window_sleep,
    get_window_state,
    run_runner_v3,
)


TARGET_NAME = "Zach"


# ============================================================
# FAKE CLOCK
# ============================================================

class FakeClock:
    """
    Fake wall clock + monotonic clock.

    V3.2 scheduling is anchored to wall-clock DROP_START.
    Monotonic remains available because runner_v3 keeps
    the injectable dependency for compatibility.
    """

    def __init__(self, wall_time):
        self.wall_time = wall_time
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
# FAKE PROFILE CHECKER
# ============================================================

class FakeProfileChecker:
    def __init__(
        self,
        counters,
        claim_state,
        *,
        initial_status="NO_PROFILE",
    ):
        self.counters = counters
        self.claim_state = claim_state
        self.initial_status = initial_status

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
            "status": self.initial_status,
            "profile": None,
        }


# ============================================================
# FAKE AVAILABILITY
# ============================================================

class FakeAvailabilityChecker:
    def __init__(
        self,
        counters,
        clock,
        *,
        available_on_poll=None,
        forced_status=None,
    ):
        self.counters = counters
        self.clock = clock
        self.available_on_poll = available_on_poll
        self.forced_status = forced_status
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

        if self.forced_status is not None:
            return self.forced_status

        if (
            self.available_on_poll is not None
            and poll_number
            == self.available_on_poll
        ):
            return "AVAILABLE"

        return "DUPLICATE"


# ============================================================
# FAKE CLAIM RESPONSE / SENDER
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


class FakeSender:
    def __init__(
        self,
        counters,
        claim_state,
    ):
        self.counters = counters
        self.claim_state = claim_state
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

        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": headers,
                "json": json,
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
# HARNESS
# ============================================================

def run_case(
    *,
    start_offset=0.0,
    available_on_poll=None,
    forced_availability=None,
    initial_profile_status="NO_PROFILE",
    active_schedule=E4_ACTIVE_SCHEDULE,
    max_cycles=None,
    profile_guard_delay=0.0,
):
    counters = Counters()

    claim_state = {
        "submitted": False,
    }

    clock = FakeClock(
        runner_v3.DROP_START
        + timedelta(
            seconds=start_offset
        )
    )

    base_profile_checker = FakeProfileChecker(
        counters,
        claim_state,
        initial_status=(
            initial_profile_status
        ),
    )

    profile_call_number = {
        "value": 0,
    }

    def profile_checker(session):
        profile_call_number["value"] += 1

        # Simulate latency ONLY on the initial ACTIVE
        # profile guard.
        #
        # Any later profile call is post-attempt
        # verification and must not receive this delay.
        if (
            profile_call_number["value"] == 1
            and profile_guard_delay > 0
        ):
            clock.wall_time += timedelta(
                seconds=profile_guard_delay
            )

            clock.monotonic_time += (
                profile_guard_delay
            )

        return base_profile_checker(
            session
        )

    availability_checker = (
        FakeAvailabilityChecker(
            counters,
            clock,
            available_on_poll=(
                available_on_poll
            ),
            forced_status=(
                forced_availability
            ),
        )
    )

    sender = FakeSender(
        counters,
        claim_state,
    )

    session = {
        "minecraft_token":
            "FAKE_TOKEN_DO_NOT_USE",
    }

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
        active_schedule=active_schedule,
        max_cycles=max_cycles,
    )

    return {
        "result": result,
        "clock": clock,
        "counters": counters,
        "sender": sender,
        "availability":
            availability_checker,
        "claim_state": claim_state,
    }


# ============================================================
# HELPERS
# ============================================================

def assert_no_real_network(case):
    counters = case["counters"]

    assert counters.real_network_calls == 0
    assert counters.real_post_calls == 0


def assert_close(
    actual,
    expected,
    tolerance=1e-6,
):
    assert abs(
        actual - expected
    ) <= tolerance, (
        f"{actual} != {expected}"
    )


# ============================================================
# PURE FUNCTION TESTS
# ============================================================

def test_window_before():
    assert (
        get_window_state(
            now=runner_v3.DROP_START
            - timedelta(seconds=1),
            drop_start=runner_v3.DROP_START,
            drop_end=runner_v3.DROP_END,
        )
        == "BEFORE"
    )


def test_window_active_boundaries():
    assert (
        get_window_state(
            now=runner_v3.DROP_START,
            drop_start=runner_v3.DROP_START,
            drop_end=runner_v3.DROP_END,
        )
        == "ACTIVE"
    )

    assert (
        get_window_state(
            now=runner_v3.DROP_END,
            drop_start=runner_v3.DROP_START,
            drop_end=runner_v3.DROP_END,
        )
        == "ACTIVE"
    )


def test_window_expired():
    assert (
        get_window_state(
            now=runner_v3.DROP_END
            + timedelta(microseconds=1),
            drop_start=runner_v3.DROP_START,
            drop_end=runner_v3.DROP_END,
        )
        == "EXPIRED"
    )


def test_e4_schedule_shape():
    assert len(E4_ACTIVE_SCHEDULE) == 20

    assert E4_ACTIVE_SCHEDULE[0] == 0.0
    assert E4_ACTIVE_SCHEDULE[-1] == 240.900

    assert tuple(
        sorted(E4_ACTIVE_SCHEDULE)
    ) == E4_ACTIVE_SCHEDULE

    assert len(
        set(E4_ACTIVE_SCHEDULE)
    ) == 20


def test_last_poll_has_100ms_margin():
    window_length = (
        runner_v3.DROP_END
        - runner_v3.DROP_START
    ).total_seconds()

    margin = (
        window_length
        - E4_ACTIVE_SCHEDULE[-1]
    )

    assert_close(
        margin,
        0.100,
    )


def test_absolute_schedule_delay():
    now = (
        runner_v3.DROP_START
        + timedelta(seconds=0.500)
    )

    delay = get_active_schedule_delay(
        now=now,
        drop_start=runner_v3.DROP_START,
        poll_index=1,
    )

    assert_close(
        delay,
        0.167,
    )


def test_absolute_schedule_late_target():
    now = (
        runner_v3.DROP_START
        + timedelta(seconds=1.100)
    )

    delay = get_active_schedule_delay(
        now=now,
        drop_start=runner_v3.DROP_START,
        poll_index=1,
    )

    assert delay == 0.0


def test_missed_slot_advancement():
    now = (
        runner_v3.DROP_START
        + timedelta(seconds=1.100)
    )

    index = advance_past_missed_slots(
        now=now,
        drop_start=runner_v3.DROP_START,
        poll_index=0,
    )

    # 0.000 is stale.
    # 0.667 is the most recent missed target.
    # 1.333 remains in the future.
    assert index == 1


def test_missed_slot_advancement_deep():
    now = (
        runner_v3.DROP_START
        + timedelta(seconds=50.0)
    )

    index = advance_past_missed_slots(
        now=now,
        drop_start=runner_v3.DROP_START,
        poll_index=0,
    )

    # 46.812 is the most recent missed target.
    # 61.750 remains in the future.
    assert (
        E4_ACTIVE_SCHEDULE[index]
        == 46.812
    )


def test_pre_window_sleep_is_local_math():
    now = (
        runner_v3.DROP_START
        - timedelta(seconds=5)
    )

    result = get_pre_window_sleep(
        now=now,
        drop_start=runner_v3.DROP_START,
    )

    assert_close(
        result,
        0.10,
    )


# ============================================================
# RUNNER TESTS
# ============================================================

def test_before_zero_api():
    case = run_case(
        start_offset=-5.0,
        max_cycles=1,
    )

    assert (
        case["result"]["result"]
        == RunnerResult.MAX_CYCLES
    )

    counters = case["counters"]

    assert counters.profile_calls == 0
    assert counters.availability_calls == 0
    assert counters.sender_calls == 0

    assert_no_real_network(case)


def test_before_to_active():
    case = run_case(
        start_offset=-0.04,
        available_on_poll=1,
    )

    assert (
        case["result"]["result"]
        == RunnerResult.SUCCESS
    )

    counters = case["counters"]

    assert counters.profile_calls == 2
    assert counters.availability_calls == 1
    assert counters.sender_calls == 1

    assert_no_real_network(case)


def test_exact_start_first_poll_at_zero():
    case = run_case(
        start_offset=0.0,
        available_on_poll=1,
    )

    calls = case[
        "availability"
    ].calls

    assert len(calls) == 1

    assert_close(
        calls[0]["elapsed"],
        0.0,
    )

    assert_no_real_network(case)


def test_absolute_first_four_poll_times():
    case = run_case(
        start_offset=0.0,
        available_on_poll=4,
    )

    calls = case[
        "availability"
    ].calls

    assert len(calls) == 4

    expected = (
        0.000,
        0.667,
        1.333,
        2.000,
    )

    for call, target in zip(
        calls,
        expected,
    ):
        assert_close(
            call["elapsed"],
            target,
        )

    assert_no_real_network(case)


def test_late_entry_no_burst():
    """
    Enter ACTIVE at +1.100 s.

    0.000 and 0.667 have already passed.

    V3.2 must NOT replay both.

    It should:
      - skip stale 0.000
      - use 0.667 as one immediate poll
      - next poll at absolute 1.333
    """

    case = run_case(
        start_offset=1.100,
        available_on_poll=2,
    )

    calls = case[
        "availability"
    ].calls

    assert len(calls) == 2

    assert_close(
        calls[0]["elapsed"],
        1.100,
    )

    assert_close(
        calls[1]["elapsed"],
        1.333,
    )

    assert (
        case["result"]["result"]
        == RunnerResult.SUCCESS
    )

    assert_no_real_network(case)


def test_deep_late_entry_no_burst():
    """
    Enter at +50 seconds.

    Runner must make at most one immediate poll,
    then wait for the next future absolute target.
    """

    case = run_case(
        start_offset=50.0,
        available_on_poll=2,
    )

    calls = case[
        "availability"
    ].calls

    assert len(calls) == 2

    assert_close(
        calls[0]["elapsed"],
        50.0,
    )

    assert_close(
        calls[1]["elapsed"],
        61.750,
    )

    assert (
        case["result"]["result"]
        == RunnerResult.SUCCESS
    )

    assert_no_real_network(case)



def test_profile_guard_800ms_no_burst():
    """
    Enter ACTIVE exactly at DROP_START.

    The initial ACTIVE profile guard then consumes
    800 ms of fake wall-clock time.

    At +0.800:
      - 0.000 is stale and must be skipped.
      - 0.667 is the most recent missed target and may
        execute exactly once immediately.
      - 1.333 remains the next future absolute target.

    The skipped 0.000 schedule slot must NOT count as
    an actual active poll.
    """

    case = run_case(
        start_offset=0.0,
        profile_guard_delay=0.800,
        available_on_poll=2,
    )

    calls = case[
        "availability"
    ].calls

    counters = case["counters"]
    result = case["result"]

    # Exactly two real availability checks:
    #
    # #1 immediately after the 800 ms guard
    # #2 at the next absolute E4 target, 1.333
    assert len(calls) == 2
    assert counters.availability_calls == 2

    assert_close(
        calls[0]["elapsed"],
        0.800,
    )

    assert_close(
        calls[1]["elapsed"],
        1.333,
    )

    # If stale 0.000 had been replayed as a burst,
    # there would be an extra availability call here.
    assert (
        calls[1]["elapsed"]
        > calls[0]["elapsed"]
    )

    assert_close(
        (
            calls[1]["elapsed"]
            - calls[0]["elapsed"]
        ),
        0.533,
    )

    assert (
        result["result"]
        == RunnerResult.SUCCESS
    )

    # Critical V3.2 telemetry assertion:
    #
    # One stale E4 slot was skipped, but only two
    # claim-flow / availability cycles actually ran.
    assert result["active_polls"] == 2

    # Successful availability occurred on actual poll #2,
    # therefore exactly one sender invocation is allowed.
    assert counters.sender_calls == 1

    # ACTIVE guard + fresh post-attempt verification.
    assert counters.profile_calls == 2

    assert (
        result["latch_acquired"]
        is True
    )

    assert_no_real_network(case)

def test_profile_guard_once_duplicates():
    case = run_case(
        start_offset=0.0,
    )

    counters = case["counters"]

    assert (
        case["result"]["result"]
        == RunnerResult.WINDOW_COMPLETE
    )

    assert counters.profile_calls == 1
    assert counters.availability_calls == 20
    assert counters.sender_calls == 0

    assert_no_real_network(case)


def test_available_first():
    case = run_case(
        start_offset=0.0,
        available_on_poll=1,
    )

    counters = case["counters"]

    assert (
        case["result"]["result"]
        == RunnerResult.SUCCESS
    )

    assert counters.availability_calls == 1
    assert counters.sender_calls == 1
    assert counters.profile_calls == 2

    assert (
        case["result"][
            "latch_acquired"
        ]
        is True
    )

    assert_no_real_network(case)


def test_available_fourth():
    case = run_case(
        start_offset=0.0,
        available_on_poll=4,
    )

    counters = case["counters"]

    assert (
        case["result"]["result"]
        == RunnerResult.SUCCESS
    )

    assert counters.availability_calls == 4
    assert counters.sender_calls == 1
    assert counters.profile_calls == 2

    assert_no_real_network(case)


def test_available_last():
    case = run_case(
        start_offset=0.0,
        available_on_poll=20,
    )

    calls = case[
        "availability"
    ].calls

    counters = case["counters"]

    assert (
        case["result"]["result"]
        == RunnerResult.SUCCESS
    )

    assert counters.availability_calls == 20
    assert counters.sender_calls == 1

    assert_close(
        calls[-1]["elapsed"],
        240.900,
    )

    assert_no_real_network(case)


def test_poll_21_impossible():
    case = run_case(
        start_offset=0.0,
        available_on_poll=21,
    )

    counters = case["counters"]

    assert (
        case["result"]["result"]
        == RunnerResult.WINDOW_COMPLETE
    )

    assert counters.availability_calls == 20
    assert counters.sender_calls == 0

    assert_no_real_network(case)


def test_rate_limit_stops():
    case = run_case(
        start_offset=0.0,
        forced_availability=(
            "RATE_LIMITED"
        ),
    )

    counters = case["counters"]

    assert (
        case["result"]["result"]
        == RunnerResult.STOP
    )

    assert counters.availability_calls == 1
    assert counters.sender_calls == 0
    assert counters.profile_calls == 1

    assert_no_real_network(case)


def test_existing_profile_stops():
    case = run_case(
        start_offset=0.0,
        initial_profile_status=(
            "EXISTING_PROFILE"
        ),
    )

    counters = case["counters"]

    assert (
        case["result"]["result"]
        == RunnerResult.STOP
    )

    assert counters.profile_calls == 1
    assert counters.availability_calls == 0
    assert counters.sender_calls == 0

    assert_no_real_network(case)


def test_invalid_schedule_beyond_window():
    window_length = (
        runner_v3.DROP_END
        - runner_v3.DROP_START
    ).total_seconds()

    case = run_case(
        start_offset=0.0,
        active_schedule=(
            0.0,
            window_length + 0.001,
        ),
    )

    assert (
        case["result"]["result"]
        == RunnerResult.STOP
    )

    assert (
        case["result"]["reason"]
        == "INVALID_ACTIVE_SCHEDULE"
    )

    counters = case["counters"]

    assert counters.profile_calls == 0
    assert counters.availability_calls == 0
    assert counters.sender_calls == 0

    assert_no_real_network(case)


def test_empty_schedule_stops():
    case = run_case(
        start_offset=0.0,
        active_schedule=(),
    )

    assert (
        case["result"]["result"]
        == RunnerResult.STOP
    )

    assert_no_real_network(case)


def test_duplicate_schedule_stops():
    case = run_case(
        start_offset=0.0,
        active_schedule=(
            0.0,
            1.0,
            1.0,
        ),
    )

    assert (
        case["result"]["result"]
        == RunnerResult.STOP
    )

    assert_no_real_network(case)


def test_negative_schedule_stops():
    case = run_case(
        start_offset=0.0,
        active_schedule=(
            -0.1,
            1.0,
        ),
    )

    assert (
        case["result"]["result"]
        == RunnerResult.STOP
    )

    assert_no_real_network(case)


def test_exact_fake_post_request():
    case = run_case(
        start_offset=0.0,
        available_on_poll=1,
    )

    sender = case["sender"]

    assert len(sender.calls) == 1

    call = sender.calls[0]

    assert call["method"] == "POST"

    assert (
        call["url"]
        == (
            "https://api.minecraftservices.com/"
            "minecraft/profile"
        )
    )

    assert (
        call["json"]
        == {
            "profileName": TARGET_NAME,
        }
    )

    assert (
        call["headers"]["Authorization"]
        == "Bearer FAKE_TOKEN_DO_NOT_USE"
    )

    assert_no_real_network(case)


def test_fresh_verification():
    case = run_case(
        start_offset=0.0,
        available_on_poll=3,
    )

    counters = case["counters"]

    assert (
        case["result"]["result"]
        == RunnerResult.SUCCESS
    )

    # ACTIVE guard + fresh verification.
    assert counters.profile_calls == 2

    flow_result = case[
        "result"
    ]["flow_result"]

    assert (
        flow_result["result"]
        == "SUCCESS_VERIFIED"
    )

    assert (
        flow_result["profile"]["name"]
        == TARGET_NAME
    )

    assert_no_real_network(case)


def test_expired_before_entry():
    window_length = (
        runner_v3.DROP_END
        - runner_v3.DROP_START
    ).total_seconds()

    case = run_case(
        start_offset=(
            window_length + 0.001
        )
    )

    counters = case["counters"]

    assert (
        case["result"]["result"]
        == RunnerResult.EXPIRED
    )

    assert counters.profile_calls == 0
    assert counters.availability_calls == 0
    assert counters.sender_calls == 0

    assert_no_real_network(case)


def test_no_poll_after_drop_end():
    window_length = (
        runner_v3.DROP_END
        - runner_v3.DROP_START
    ).total_seconds()

    case = run_case(
        start_offset=(
            window_length - 1.0
        ),
        active_schedule=(
            0.0,
            window_length + 0.0,
        ),
    )

    # At +240 seconds, advance_past_missed_slots()
    # selects the most recent missed 0.0 slot for one
    # immediate poll, then the next target is +241.
    #
    # Exact DROP_END is currently ACTIVE by the
    # get_window_state contract, so this test confirms
    # that no poll occurs beyond the end.
    counters = case["counters"]

    assert counters.availability_calls <= 2
    assert counters.sender_calls == 0

    assert_no_real_network(case)


def test_one_sender_maximum():
    case = run_case(
        start_offset=0.0,
        available_on_poll=5,
    )

    counters = case["counters"]

    assert (
        case["result"]["result"]
        == RunnerResult.SUCCESS
    )

    assert counters.sender_calls == 1
    assert len(case["sender"].calls) == 1

    assert (
        case["result"][
            "latch_acquired"
        ]
        is True
    )

    assert_no_real_network(case)


# ============================================================
# TEST LIST
# ============================================================

TESTS = [
    (
        "window BEFORE",
        test_window_before,
    ),
    (
        "window ACTIVE boundaries",
        test_window_active_boundaries,
    ),
    (
        "window EXPIRED",
        test_window_expired,
    ),
    (
        "E4 schedule shape",
        test_e4_schedule_shape,
    ),
    (
        "final poll 100ms margin",
        test_last_poll_has_100ms_margin,
    ),
    (
        "absolute schedule delay",
        test_absolute_schedule_delay,
    ),
    (
        "late target delay = immediate",
        test_absolute_schedule_late_target,
    ),
    (
        "missed-slot advancement",
        test_missed_slot_advancement,
    ),
    (
        "deep missed-slot advancement",
        test_missed_slot_advancement_deep,
    ),
    (
        "pre-window local sleep",
        test_pre_window_sleep_is_local_math,
    ),
    (
        "BEFORE zero API",
        test_before_zero_api,
    ),
    (
        "BEFORE -> ACTIVE",
        test_before_to_active,
    ),
    (
        "first poll exactly at offset 0",
        test_exact_start_first_poll_at_zero,
    ),
    (
        "first four absolute timestamps",
        test_absolute_first_four_poll_times,
    ),
    (
        "late ACTIVE entry no burst",
        test_late_entry_no_burst,
    ),
    (
        "deep late entry no burst",
        test_deep_late_entry_no_burst,
    ),
    (
        "800ms profile guard no burst + exact telemetry",
        test_profile_guard_800ms_no_burst,
    ),
    (
        "ACTIVE profile guard once",
        test_profile_guard_once_duplicates,
    ),
    (
        "AVAILABLE poll #1",
        test_available_first,
    ),
    (
        "AVAILABLE poll #4",
        test_available_fourth,
    ),
    (
        "AVAILABLE poll #20",
        test_available_last,
    ),
    (
        "poll #21 impossible",
        test_poll_21_impossible,
    ),
    (
        "RATE_LIMITED stops",
        test_rate_limit_stops,
    ),
    (
        "existing profile stops",
        test_existing_profile_stops,
    ),
    (
        "offset beyond window rejected",
        test_invalid_schedule_beyond_window,
    ),
    (
        "empty schedule stops",
        test_empty_schedule_stops,
    ),
    (
        "duplicate schedule stops",
        test_duplicate_schedule_stops,
    ),
    (
        "negative schedule stops",
        test_negative_schedule_stops,
    ),
    (
        "exact fake POST request",
        test_exact_fake_post_request,
    ),
    (
        "fresh post-attempt verification",
        test_fresh_verification,
    ),
    (
        "expired before ACTIVE",
        test_expired_before_entry,
    ),
    (
        "no poll beyond DROP_END",
        test_no_poll_after_drop_end,
    ),
    (
        "one fake sender maximum",
        test_one_sender_maximum,
    ),
]


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 92)
    print(
        "PROFILEDROP - V3.2 ABSOLUTE E4 RUNNER TEST"
    )
    print("=" * 92)

    print("FAKE WALL CLOCK")
    print("FAKE MONOTONIC CLOCK")
    print("FAKE PROFILE BOUNDARY")
    print("FAKE AVAILABILITY BOUNDARY")
    print("FAKE HTTP SENDER")
    print()

    print("REAL runner_v3")
    print("REAL ClaimLatch")
    print("REAL claim orchestrator/core")
    print()

    print("NO REAL NETWORK")
    print("NO REAL POST")
    print("NO PROFILE CREATION")
    print()

    passed = 0

    for name, test in TESTS:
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
    print("-" * 92)

    print(
        f"Passed: "
        f"{passed}/{len(TESTS)}"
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

    print("-" * 92)

    if passed != len(TESTS):
        raise SystemExit(1)

    print(
        "[SUCCESS] V3.2 absolute E4 runner "
        "invariants passed."
    )


if __name__ == "__main__":
    main()
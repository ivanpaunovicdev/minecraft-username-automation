
"""Offline Marin schedule regression tests; no auth, HTTP, or claim POST."""

import runner_v3
from config import (
    DROP_START,
    DROP_END,
    POLL_INTERVAL_SECONDS,
    TARGET_NAME,
)
from runner_v3 import E4_ACTIVE_SCHEDULE, RunnerResult
from runner_v3_test import run_case, assert_no_real_network
from schedule_builder import build_uniform_schedule, validate_schedule

# The legacy test module pins the old Zach window on import.
# Restore the Marin window for these regression tests.
runner_v3.DROP_START = DROP_START
runner_v3.DROP_END = DROP_END


def main():
    duration = (DROP_END - DROP_START).total_seconds()

    assert TARGET_NAME == "Marin", f"Wrong target: {TARGET_NAME}"
    assert duration == 1470.0, f"Unexpected window: {duration}"
    assert POLL_INTERVAL_SECONDS == 15.0

    schedule = build_uniform_schedule(
        duration,
        POLL_INTERVAL_SECONDS,
    )

    assert not validate_schedule(
        schedule,
        duration,
        POLL_INTERVAL_SECONDS,
    )

    assert len(schedule) == 98, len(schedule)
    assert abs(schedule[0]) < 1e-6
    assert abs(schedule[-1] - 1469.9) < 1e-6

    print("[PASS] Builder: 98 slots, full 1470s window")

    # Test 2: Reject the legacy Zach schedule.
    old = run_case(active_schedule=E4_ACTIVE_SCHEDULE)

    assert old["result"]["result"] == RunnerResult.STOP
    assert (
        old["result"]["reason"]
        == "ACTIVE_SCHEDULE_DOES_NOT_COVER_WINDOW"
    )
    assert old["counters"].profile_calls == 0
    assert old["counters"].availability_calls == 0
    assert old["counters"].sender_calls == 0
    assert_no_real_network(old)

    print("[PASS] Old Zach schedule rejected before any checks")

    # Test 3: Execute the complete Marin schedule.
    case = run_case(active_schedule=schedule)
    calls = case["availability"].calls

    assert case["result"]["result"] == RunnerResult.WINDOW_COMPLETE
    assert len(calls) == 98, len(calls)
    assert case["result"]["active_polls"] == 98
    assert case["counters"].profile_calls == 1
    assert case["counters"].sender_calls == 0

    for actual, expected in zip(calls, schedule):
        assert abs(actual["elapsed"] - expected) < 1e-5, (
            actual,
            expected,
        )

    assert_no_real_network(case)

    print("[PASS] Fake clock: exactly 98 scheduled checks")

    # Test 4: Late entry must skip expired slots.
    late = run_case(
        start_offset=47.0,
        active_schedule=schedule,
    )
    late_calls = late["availability"].calls

    assert late["result"]["result"] == RunnerResult.WINDOW_COMPLETE
    assert 0 < len(late_calls) < len(schedule)
    assert abs(late_calls[0]["elapsed"] - 47.0) < 1e-6

    # After the immediate late-entry check, the next check
    # should follow the first future scheduled offset.
    next_offset = next(
        offset for offset in schedule if offset > 47.0
    )

    assert abs(late_calls[1]["elapsed"] - next_offset) < 1e-5
    assert late["counters"].sender_calls == 0
    assert_no_real_network(late)

    print("[PASS] Late entry skips stale slots without replay burst")

    # Test 5: Rate limiting must stop polling.
    limited = run_case(
        active_schedule=schedule,
        forced_availability="RATE_LIMITED",
    )

    assert limited["result"]["result"] == RunnerResult.STOP
    assert limited["counters"].availability_calls == 1
    assert limited["counters"].sender_calls == 0
    assert_no_real_network(limited)

    print("[PASS] Rate limit stops immediately; no fake sender")

    # Test 6: No API checks before the drop window.
    before = run_case(
        start_offset=-2.0,
        active_schedule=schedule,
        max_cycles=1,
    )

    assert before["result"]["result"] == RunnerResult.MAX_CYCLES
    assert before["counters"].profile_calls == 0
    assert before["counters"].availability_calls == 0
    assert before["counters"].sender_calls == 0
    assert_no_real_network(before)

    print("[PASS] BEFORE state does not check API")

    print(
        "\nRESULT: 6/6 LOCAL TESTS PASSED "
        "- no real network or POST"
    )


if __name__ == "__main__":
    main()

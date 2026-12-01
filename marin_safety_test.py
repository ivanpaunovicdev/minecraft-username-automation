"""Offline safety regression for Marin. No real authentication or HTTP.

Uses existing fake-clock harness from runner_v3_test.py. Never imports
profiledrop_v3.py or invokes the live transport.
"""
from contextlib import redirect_stdout
from io import StringIO

from config import DROP_START, DROP_END, TARGET_NAME, POLL_INTERVAL_SECONDS, DRY_RUN, LIVE_CLAIM_ARMED
from schedule_builder import build_uniform_schedule, validate_schedule
from runner_v3 import RunnerResult
import runner_v3_test
from runner_v3_test import run_case, assert_no_real_network


def check(condition, description):
    if not condition:
        raise AssertionError(description)


def main():
    check(TARGET_NAME == 'Marin', 'Wrong target')
    check(DRY_RUN is True and LIVE_CLAIM_ARMED is False, 'Safety flags must remain locked')
    duration = (DROP_END - DROP_START).total_seconds()
    check(duration == 1470.0 and POLL_INTERVAL_SECONDS == 15.0, 'Unexpected window/interval')
    schedule = build_uniform_schedule(duration, POLL_INTERVAL_SECONDS)
    check(not validate_schedule(schedule, duration) and len(schedule) == 99, 'Invalid schedule')
    print('[PASS] Configuration locked; Marin schedule validated')

    def simulate(**kwargs):
        # The runner's diagnostic logs are verbose; keep output readable.
        previous_target = runner_v3_test.TARGET_NAME
        runner_v3_test.TARGET_NAME = TARGET_NAME
        try:
            with redirect_stdout(StringIO()):
                case = run_case(active_schedule=schedule, **kwargs)
        finally:
            runner_v3_test.TARGET_NAME = previous_target
        assert_no_real_network(case)
        return case

    first = simulate(available_on_poll=1)
    check(first['result']['result'] == RunnerResult.SUCCESS, f"First-slot success missing: {first['result']}")
    check(first['counters'].availability_calls == 1, 'Unexpected first-slot poll count')
    check(first['counters'].sender_calls == 1, 'First-slot sender count not exactly one')
    check(first['result']['latch_acquired'] is True, 'Latch not acquired')
    check(len(first['sender'].calls) == 1, 'Duplicate sender call')
    print('[PASS] AVAILABLE on poll #1: one fake sender, latch acquired')

    last = simulate(available_on_poll=99)
    check(last['result']['result'] == RunnerResult.SUCCESS, 'Last-slot success missing')
    check(last['counters'].availability_calls == 99, 'Last-slot poll count mismatch')
    check(last['counters'].sender_calls == 1, 'Last-slot sender count not exactly one')
    check(abs(last['availability'].calls[-1]['elapsed'] - 1469.9) < 1e-5, 'Last slot timestamp mismatch')
    print('[PASS] AVAILABLE on poll #99: one fake sender at 1469.900s')

    guard = simulate(profile_guard_delay=0.8, available_on_poll=2)
    times = [c['elapsed'] for c in guard['availability'].calls]
    check(guard['result']['result'] == RunnerResult.SUCCESS, 'Delayed guard did not succeed')
    check(len(times) == 2 and abs(times[0] - 0.8) < 1e-5 and abs(times[1] - 15.0) < 1e-5,
          f'Unexpected guard delay timing: {times}')
    check(guard['counters'].sender_calls == 1, 'Delayed guard duplicate sender')
    print('[PASS] 0.8s profile guard delay: no replay burst, one fake sender')

    deep = simulate(start_offset=47.0, available_on_poll=2)
    times = [c['elapsed'] for c in deep['availability'].calls]
    check(deep['result']['result'] == RunnerResult.SUCCESS, 'Late-entry success missing')
    check(len(times) == 2 and abs(times[0] - 47.0) < 1e-5 and abs(times[1] - 60.0) < 1e-5,
          f'Unexpected late entry times: {times}')
    check(deep['counters'].sender_calls == 1, 'Late-entry duplicate sender')
    print('[PASS] Late entry +47s: missed slots skipped; one fake sender')

    limited = simulate(forced_availability='RATE_LIMITED')
    check(limited['result']['result'] == RunnerResult.STOP, 'Rate limit did not stop')
    check(limited['counters'].availability_calls == 1, 'Rate limit polled again')
    check(limited['counters'].sender_calls == 0, 'Rate limit triggered sender')
    print('[PASS] RATE_LIMITED: immediate STOP, zero fake sender calls')

    existing = simulate(initial_profile_status='EXISTING_PROFILE')
    check(existing['result']['result'] == RunnerResult.STOP, 'Existing profile did not stop')
    check(existing['counters'].availability_calls == 0, 'Existing profile triggered availability')
    check(existing['counters'].sender_calls == 0, 'Existing profile triggered sender')
    print('[PASS] EXISTING_PROFILE: STOP before availability or sender')

    print('\nRESULT: 7/7 OFFLINE SAFETY TESTS PASSED')
    print('All network boundaries were fake; no live POST or authentication.')


if __name__ == '__main__':
    main()

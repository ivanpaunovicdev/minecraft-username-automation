"""Offline timing diagnostic for Marin; no authentication or HTTP.

Uses the existing fake boundaries in runner_v3_test.py. It deliberately
reports close-spaced calls rather than claiming a real-world rate-limit guarantee.
"""
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO

import runner_v3_test as harness
from config import DROP_START, DROP_END, POLL_INTERVAL_SECONDS, DRY_RUN, LIVE_CLAIM_ARMED
from schedule_builder import build_uniform_schedule, validate_schedule


def simulate(latency):
    original = harness.FakeAvailabilityChecker.__call__

    def delayed(self, session, username):
        result = original(self, session, username)
        self.clock.wall_time += timedelta(seconds=latency)
        self.clock.monotonic_time += latency
        return result

    harness.FakeAvailabilityChecker.__call__ = delayed
    try:
        with redirect_stdout(StringIO()):
            case = harness.run_case(active_schedule=SCHEDULE)
    finally:
        harness.FakeAvailabilityChecker.__call__ = original
    harness.assert_no_real_network(case)
    return case


def main():
    assert DRY_RUN is True and LIVE_CLAIM_ARMED is False, 'Safety flags must remain locked'
    duration = (DROP_END - DROP_START).total_seconds()
    assert duration == 1470 and POLL_INTERVAL_SECONDS == 15
    assert not validate_schedule(SCHEDULE, duration)
    print('MARIN LATENCY DIAGNOSTIC — FAKE CLOCK, FAKE CHECKERS, NO NETWORK')
    print('All timings below are fake-clock offsets, not real HTTP measurements.\n')
    for latency in (0.0, 1.0, 14.0, 14.9, 16.0, 30.0):
        case = simulate(latency)
        times = [c['elapsed'] for c in case['availability'].calls]
        gaps = [round(b-a, 3) for a, b in zip(times, times[1:])]
        minimum = min(gaps) if gaps else None
        too_close = sum(g < 10.0 for g in gaps)
        print(f'Latency={latency:4.1f}s | polls={len(times):2d} | min gap={minimum} | gaps <10s={too_close} | sender={case["counters"].sender_calls} | result={case["result"]["result"]}')
        assert case['counters'].sender_calls == 0
        assert all(0 <= t <= duration for t in times)
        assert len(times) <= 99
        if too_close:
            print('  [WARNING] Close-spaced polls detected; this needs a runner pacing fix before live use.')
    print('\nDIAGNOSTIC COMPLETE. This is NOT a live-readiness approval.')


SCHEDULE = build_uniform_schedule((DROP_END-DROP_START).total_seconds(), POLL_INTERVAL_SECONDS)

if __name__ == '__main__':
    main()

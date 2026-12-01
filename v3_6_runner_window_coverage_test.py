"""
V3.6 RUNNER WINDOW COVERAGE TEST

Runs runner_v3 against the window CURRENTLY CONFIGURED in
config.py (Marin: 1470 s) with the V3.6 schedule, using a fake
clock and fake checkers/sender.

NO REAL NETWORK. NO REAL POST. Marker files only in a temp dir.
"""

import os
import tempfile
from datetime import timedelta

import runner_v3
from runner_v3 import (
    E4_ACTIVE_SCHEDULE,
    RunnerResult,
    run_runner_v3,
)
from config import POLL_INTERVAL_SECONDS
import schedule_builder as sb


TARGET = runner_v3.TARGET_NAME
START = runner_v3.DROP_START
END = runner_v3.DROP_END
WINDOW = (END - START).total_seconds()

INFO = sb.build_production_schedule(START, END, POLL_INTERVAL_SECONDS)
SCHEDULE = INFO["schedule"]

LATENCY = 0.3          # simulated GET latency (s)
RESULTS = []


def report(name, ok, detail=""):
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}")
    if detail:
        print(f"       {detail}")


class Clock:
    def __init__(self, start):
        self.t = start

    def now(self):
        return self.t

    def monotonic(self):
        return (self.t - START).total_seconds() + 1000.0

    def sleep(self, seconds):
        if seconds < 0:
            raise AssertionError("negative sleep")
        self.t += timedelta(seconds=seconds)

    def advance(self, seconds):
        self.t += timedelta(seconds=seconds)

    def offset(self):
        return (self.t - START).total_seconds()


class World:
    """Fake Minecraft services; records every request time."""

    def __init__(self, clock, *, available_on_poll=None,
                 guard_transient=0):
        self.clock = clock
        self.available_on_poll = available_on_poll
        self.guard_transient = guard_transient
        self.request_times = []
        self.availability_times = []
        self.profile_calls = 0
        self.sender_calls = 0
        self.submitted = False

    # profile GET
    def profile(self, session):
        self.request_times.append(self.clock.offset())
        self.profile_calls += 1
        self.clock.advance(LATENCY)

        if self.submitted:
            return {
                "status": "EXISTING_PROFILE",
                "profile": {"id": "fake", "name": TARGET},
            }

        if self.profile_calls <= self.guard_transient:
            return {"status": "TRANSIENT_ERROR", "profile": None}

        return {"status": "NO_PROFILE", "profile": None}

    # availability GET
    def availability(self, session, username):
        assert username == TARGET
        self.request_times.append(self.clock.offset())
        self.availability_times.append(self.clock.offset())
        self.clock.advance(LATENCY)

        n = len(self.availability_times)

        if (
            self.available_on_poll is not None
            and n >= self.available_on_poll
            and not self.submitted
        ):
            return "AVAILABLE"

        return "DUPLICATE"

    # claim POST (fake)
    def sender(self, *, method, url, headers, json):
        assert method == "POST"
        assert json == {"profileName": TARGET}
        self.sender_calls += 1
        self.submitted = True
        self.clock.advance(LATENCY)

        class Resp:
            status_code = 200

            def json(self_inner):
                return {"id": "fake", "name": TARGET}

        return Resp()


def run(world, clock, schedule, marker_dir):
    return run_runner_v3(
        session={"minecraft_token": "FAKE-TOKEN"},
        profile_checker=world.profile,
        availability_checker=world.availability,
        sender=world.sender,
        now_provider=clock.now,
        monotonic_fn=clock.monotonic,
        sleep_fn=clock.sleep,
        active_schedule=schedule,
        claim_marker_path=os.path.join(
            marker_dir, f"{TARGET.lower()}.claim"
        ),
    )


def peak(times, window):
    return sb.max_requests_in_window(tuple(sorted(times)), window)


def main():
    print("=" * 72)
    print("V3.6 RUNNER WINDOW COVERAGE TEST - FAKE CLOCK / FAKE HTTP")
    print(f"Configured target: {TARGET}, window {WINDOW:.0f}s, "
          f"interval {POLL_INTERVAL_SECONDS:g}s")
    print("=" * 72)

    report(
        "configured schedule is valid",
        SCHEDULE is not None and not INFO["errors"],
        sb.describe_schedule(INFO) + " " + str(INFO["errors"]),
    )

    if SCHEDULE is None:
        raise SystemExit(1)

    # --------------------------------------------------------
    # 1. Legacy E4 default must be refused for a longer window
    # --------------------------------------------------------

    if WINDOW - E4_ACTIVE_SCHEDULE[-1] > 1.0:
        with tempfile.TemporaryDirectory() as d:
            clock = Clock(START - timedelta(seconds=5))
            world = World(clock)
            result = run_runner_v3(
                session={"minecraft_token": "FAKE"},
                profile_checker=world.profile,
                availability_checker=world.availability,
                sender=world.sender,
                now_provider=clock.now,
                monotonic_fn=clock.monotonic,
                sleep_fn=clock.sleep,
                claim_marker_path=os.path.join(d, "x.claim"),
            )
            report(
                "default E4 schedule refused for this window",
                result["result"] == RunnerResult.STOP
                and result.get("reason")
                == "ACTIVE_SCHEDULE_DOES_NOT_COVER_WINDOW"
                and not world.request_times
                and world.sender_calls == 0,
                str(result),
            )
    else:
        report("default E4 refusal (n/a for 241 s window)", True)

    # --------------------------------------------------------
    # 2. Full window, always DUPLICATE
    # --------------------------------------------------------

    with tempfile.TemporaryDirectory() as d:
        clock = Clock(START - timedelta(seconds=30))
        world = World(clock)
        result = run(world, clock, SCHEDULE, d)

        polls = world.availability_times
        drift = [
            p - s for p, s in zip(polls, SCHEDULE)
        ]

        report(
            "full window: every scheduled slot polled exactly once",
            len(polls) == len(SCHEDULE)
            and result["active_polls"] == len(SCHEDULE),
            f"polls={len(polls)} scheduled={len(SCHEDULE)} "
            f"result={result['result']}",
        )
        report(
            "full window: first poll after guard at 0 s, "
            "last poll inside window",
            polls and polls[0] <= LATENCY + 0.01
            and polls[-1] <= WINDOW,
            f"first={polls[0]:.3f} last={polls[-1]:.3f}",
        )
        report(
            "full window: slots executed on time (drift <= guard latency)",
            all(0 <= x <= LATENCY + 0.01 for x in drift),
            f"max drift={max(drift):.3f}s",
        )
        report(
            "full window: one profile guard, no sender, no marker",
            world.profile_calls == 1
            and world.sender_calls == 0
            and not os.listdir(d),
        )
        report(
            "full window: rolling request peaks within budget",
            peak(world.request_times, 60.0) <= sb.MAX_REQUESTS_PER_60S
            and peak(world.request_times, 600.0)
            <= sb.MAX_REQUESTS_PER_600S,
            f"60s={peak(world.request_times, 60.0)} "
            f"600s={peak(world.request_times, 600.0)}",
        )
        report(
            "full window: ends EXPIRED / WINDOW_COMPLETE, no latch",
            result["result"] in (
                RunnerResult.EXPIRED,
                RunnerResult.WINDOW_COMPLETE,
            )
            and result["latch_acquired"] is False,
            str(result["result"]),
        )

    # --------------------------------------------------------
    # 3. AVAILABLE late in the window -> exactly one POST
    # --------------------------------------------------------

    target_poll = max(2, len(SCHEDULE) - 3)

    with tempfile.TemporaryDirectory() as d:
        clock = Clock(START - timedelta(seconds=1))
        world = World(clock, available_on_poll=target_poll)
        result = run(world, clock, SCHEDULE, d)

        report(
            f"AVAILABLE on poll {target_poll}: exactly one POST, SUCCESS",
            world.sender_calls == 1
            and result["result"] == RunnerResult.SUCCESS
            and len(world.availability_times) == target_poll,
            f"sender={world.sender_calls} result={result['result']}",
        )
        report(
            "AVAILABLE: marker created in temp dir only",
            os.path.exists(
                os.path.join(d, f"{TARGET.lower()}.claim")
            ),
        )

    # --------------------------------------------------------
    # 4. Late start deep inside the window: no burst
    # --------------------------------------------------------

    late_offset = SCHEDULE[len(SCHEDULE) // 2] + 3.5

    with tempfile.TemporaryDirectory() as d:
        clock = Clock(START + timedelta(seconds=late_offset))
        world = World(clock)
        result = run(world, clock, SCHEDULE, d)

        polls = world.availability_times
        expected = sum(1 for s in SCHEDULE if s > late_offset) + 1
        g = [b - a for a, b in zip(polls, polls[1:])]

        report(
            "late start: stale slots skipped, no replay burst",
            len(polls) == expected
            and all(x >= sb.MIN_GAP_SECONDS - 4.0 for x in g),
            f"polls={len(polls)} expected={expected} "
            f"min gap={min(g):.3f}s",
        )
        report(
            "late start: rolling peaks within budget",
            peak(world.request_times, 60.0) <= sb.MAX_REQUESTS_PER_60S,
            f"60s={peak(world.request_times, 60.0)}",
        )

    # --------------------------------------------------------
    # 5. Transient profile guard twice -> retried on later slots
    # --------------------------------------------------------

    with tempfile.TemporaryDirectory() as d:
        clock = Clock(START - timedelta(seconds=1))
        world = World(clock, guard_transient=2)
        result = run(world, clock, SCHEDULE, d)

        report(
            "transient guard x2: 3 guard GETs, polling continues, "
            "no burst",
            world.profile_calls == 3
            and len(world.availability_times) == len(SCHEDULE) - 2
            and peak(world.request_times, 60.0)
            <= sb.MAX_REQUESTS_PER_60S,
            f"guards={world.profile_calls} "
            f"polls={len(world.availability_times)} "
            f"60s peak={peak(world.request_times, 60.0)}",
        )

    print("-" * 72)
    passed = sum(bool(r) for r in RESULTS)
    print(f"RESULT: {passed}/{len(RESULTS)} PASS")
    print("=" * 72)

    if passed != len(RESULTS):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

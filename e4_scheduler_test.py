from dataclasses import dataclass


# ============================================================
# EXPERIMENTAL E4 SCHEDULE
# ============================================================

E4_SCHEDULE = [
    0.000,
    0.667,
    1.333,
    2.000,
    16.938,
    31.875,
    46.812,
    61.750,
    76.688,
    91.625,
    106.562,
    121.500,
    136.438,
    151.375,
    166.312,
    181.250,
    196.188,
    211.125,
    226.062,
    241.000,
]

TARGET_NAME = "Zach"


# ============================================================
# FAKE CLOCK
# ============================================================

class FakeClock:
    def __init__(self):
        self.current_time = 0.0
        self.sleep_calls = []

    def monotonic(self):
        return self.current_time

    def sleep(self, seconds):
        if seconds < 0:
            raise AssertionError(
                "Scheduler attempted negative sleep."
            )

        self.sleep_calls.append(seconds)
        self.current_time += seconds


# ============================================================
# FAKE AVAILABILITY
# ============================================================

class FakeAvailability:
    """
    Returns DUPLICATE until a configured poll number.
    On that poll it returns AVAILABLE.

    If available_on_poll is None, every poll returns DUPLICATE.
    """

    def __init__(
        self,
        *,
        available_on_poll=None,
    ):
        self.available_on_poll = (
            available_on_poll
        )

        self.calls = []

    def check(
        self,
        *,
        poll_number,
        scheduled_offset,
        actual_time,
    ):
        self.calls.append(
            {
                "poll_number": poll_number,
                "scheduled_offset": scheduled_offset,
                "actual_time": actual_time,
            }
        )

        if (
            self.available_on_poll
            is not None
            and poll_number
            == self.available_on_poll
        ):
            return "AVAILABLE"

        return "DUPLICATE"


# ============================================================
# FAKE CLAIM PATH
# ============================================================

class FakeLatch:
    def __init__(self):
        self.acquired = False
        self.acquire_calls = 0

    def acquire(self):
        self.acquire_calls += 1

        if self.acquired:
            return False

        self.acquired = True
        return True


class FakeClaimSender:
    """
    This is NOT an HTTP sender.

    It only records that the scheduler would have handed
    control to the claim path.
    """

    def __init__(self):
        self.calls = []

    def send(
        self,
        *,
        username,
        poll_number,
        detected_at,
    ):
        self.calls.append(
            {
                "username": username,
                "poll_number": poll_number,
                "detected_at": detected_at,
            }
        )

        return "FAKE_SUCCESS"


# ============================================================
# RESULT
# ============================================================

@dataclass
class SchedulerResult:
    status: str
    polls_used: int
    available_poll: int | None
    claim_calls: int
    latch_calls: int
    final_time: float


# ============================================================
# SCHEDULER
# ============================================================

def run_e4_scheduler(
    *,
    clock,
    availability,
    latch,
    claim_sender,
):
    """
    Pure local scheduler.

    Important:
    - exactly the configured E4 timestamps are used
    - maximum 20 availability checks
    - no retry
    - AVAILABLE acquires latch before fake claim handoff
    - scheduler stops immediately after claim handoff
    """

    start_time = clock.monotonic()

    polls_used = 0

    for index, scheduled_offset in enumerate(
        E4_SCHEDULE,
        start=1,
    ):
        target_time = (
            start_time
            + scheduled_offset
        )

        now = clock.monotonic()

        remaining = (
            target_time
            - now
        )

        if remaining > 0:
            clock.sleep(remaining)

        actual_time = (
            clock.monotonic()
            - start_time
        )

        polls_used += 1

        status = availability.check(
            poll_number=index,
            scheduled_offset=scheduled_offset,
            actual_time=actual_time,
        )

        if status == "DUPLICATE":
            continue

        if status == "AVAILABLE":
            if not latch.acquire():
                return SchedulerResult(
                    status="LATCH_BLOCKED",
                    polls_used=polls_used,
                    available_poll=index,
                    claim_calls=len(
                        claim_sender.calls
                    ),
                    latch_calls=(
                        latch.acquire_calls
                    ),
                    final_time=(
                        clock.monotonic()
                        - start_time
                    ),
                )

            claim_sender.send(
                username=TARGET_NAME,
                poll_number=index,
                detected_at=actual_time,
            )

            return SchedulerResult(
                status="CLAIM_HANDOFF",
                polls_used=polls_used,
                available_poll=index,
                claim_calls=len(
                    claim_sender.calls
                ),
                latch_calls=(
                    latch.acquire_calls
                ),
                final_time=(
                    clock.monotonic()
                    - start_time
                ),
            )

        # Fail closed on anything unexpected.
        return SchedulerResult(
            status=f"STOP_{status}",
            polls_used=polls_used,
            available_poll=None,
            claim_calls=len(
                claim_sender.calls
            ),
            latch_calls=(
                latch.acquire_calls
            ),
            final_time=(
                clock.monotonic()
                - start_time
            ),
        )

    return SchedulerResult(
        status="WINDOW_COMPLETE",
        polls_used=polls_used,
        available_poll=None,
        claim_calls=len(
            claim_sender.calls
        ),
        latch_calls=(
            latch.acquire_calls
        ),
        final_time=(
            clock.monotonic()
            - start_time
        ),
    )


# ============================================================
# ASSERT HELPERS
# ============================================================

def assert_close(
    actual,
    expected,
    *,
    tolerance=1e-9,
):
    if abs(actual - expected) > tolerance:
        raise AssertionError(
            f"{actual} != {expected}"
        )


def assert_schedule_calls(
    availability,
    expected_count,
):
    assert (
        len(availability.calls)
        == expected_count
    )

    for index, call in enumerate(
        availability.calls
    ):
        expected_offset = (
            E4_SCHEDULE[index]
        )

        assert (
            call["poll_number"]
            == index + 1
        )

        assert_close(
            call["scheduled_offset"],
            expected_offset,
        )

        assert_close(
            call["actual_time"],
            expected_offset,
        )


# ============================================================
# TESTS
# ============================================================

def test_schedule_shape():
    assert len(E4_SCHEDULE) == 20

    assert E4_SCHEDULE[0] == 0.0
    assert E4_SCHEDULE[-1] == 241.0

    assert E4_SCHEDULE == sorted(
        E4_SCHEDULE
    )

    assert len(
        set(E4_SCHEDULE)
    ) == 20


def test_all_duplicate_uses_exactly_20_polls():
    clock = FakeClock()

    availability = FakeAvailability(
        available_on_poll=None
    )

    latch = FakeLatch()
    sender = FakeClaimSender()

    result = run_e4_scheduler(
        clock=clock,
        availability=availability,
        latch=latch,
        claim_sender=sender,
    )

    assert (
        result.status
        == "WINDOW_COMPLETE"
    )

    assert result.polls_used == 20
    assert result.claim_calls == 0
    assert result.latch_calls == 0

    assert len(
        availability.calls
    ) == 20

    assert_schedule_calls(
        availability,
        20,
    )

    assert_close(
        result.final_time,
        241.0,
    )


def test_available_on_first_poll():
    clock = FakeClock()

    availability = FakeAvailability(
        available_on_poll=1
    )

    latch = FakeLatch()
    sender = FakeClaimSender()

    result = run_e4_scheduler(
        clock=clock,
        availability=availability,
        latch=latch,
        claim_sender=sender,
    )

    assert (
        result.status
        == "CLAIM_HANDOFF"
    )

    assert result.polls_used == 1
    assert result.available_poll == 1
    assert result.claim_calls == 1
    assert result.latch_calls == 1

    assert len(
        availability.calls
    ) == 1

    assert len(
        sender.calls
    ) == 1

    assert (
        sender.calls[0]["username"]
        == TARGET_NAME
    )

    assert_close(
        result.final_time,
        0.0,
    )


def test_available_on_early_poll():
    clock = FakeClock()

    availability = FakeAvailability(
        available_on_poll=4
    )

    latch = FakeLatch()
    sender = FakeClaimSender()

    result = run_e4_scheduler(
        clock=clock,
        availability=availability,
        latch=latch,
        claim_sender=sender,
    )

    assert (
        result.status
        == "CLAIM_HANDOFF"
    )

    assert result.polls_used == 4
    assert result.available_poll == 4
    assert result.claim_calls == 1
    assert result.latch_calls == 1

    assert_schedule_calls(
        availability,
        4,
    )

    assert_close(
        result.final_time,
        2.0,
    )


def test_available_on_middle_poll():
    clock = FakeClock()

    availability = FakeAvailability(
        available_on_poll=10
    )

    latch = FakeLatch()
    sender = FakeClaimSender()

    result = run_e4_scheduler(
        clock=clock,
        availability=availability,
        latch=latch,
        claim_sender=sender,
    )

    assert (
        result.status
        == "CLAIM_HANDOFF"
    )

    assert result.polls_used == 10
    assert result.available_poll == 10
    assert result.claim_calls == 1
    assert result.latch_calls == 1

    assert_schedule_calls(
        availability,
        10,
    )

    assert_close(
        result.final_time,
        E4_SCHEDULE[9],
    )


def test_available_on_last_poll():
    clock = FakeClock()

    availability = FakeAvailability(
        available_on_poll=20
    )

    latch = FakeLatch()
    sender = FakeClaimSender()

    result = run_e4_scheduler(
        clock=clock,
        availability=availability,
        latch=latch,
        claim_sender=sender,
    )

    assert (
        result.status
        == "CLAIM_HANDOFF"
    )

    assert result.polls_used == 20
    assert result.available_poll == 20
    assert result.claim_calls == 1
    assert result.latch_calls == 1

    assert_schedule_calls(
        availability,
        20,
    )

    assert_close(
        result.final_time,
        241.0,
    )


def test_no_21st_poll_possible():
    clock = FakeClock()

    availability = FakeAvailability(
        available_on_poll=21
    )

    latch = FakeLatch()
    sender = FakeClaimSender()

    result = run_e4_scheduler(
        clock=clock,
        availability=availability,
        latch=latch,
        claim_sender=sender,
    )

    assert (
        result.status
        == "WINDOW_COMPLETE"
    )

    assert result.polls_used == 20

    assert len(
        availability.calls
    ) == 20

    assert result.claim_calls == 0
    assert result.latch_calls == 0


def test_claim_stops_future_polling():
    clock = FakeClock()

    availability = FakeAvailability(
        available_on_poll=5
    )

    latch = FakeLatch()
    sender = FakeClaimSender()

    result = run_e4_scheduler(
        clock=clock,
        availability=availability,
        latch=latch,
        claim_sender=sender,
    )

    assert (
        result.status
        == "CLAIM_HANDOFF"
    )

    assert result.polls_used == 5

    assert len(
        availability.calls
    ) == 5

    assert len(
        sender.calls
    ) == 1

    # Critical:
    # scheduler must not continue with poll #6.
    assert (
        availability.calls[-1][
            "poll_number"
        ]
        == 5
    )


def test_latch_is_before_claim():
    events = []

    class OrderedLatch:
        def __init__(self):
            self.acquire_calls = 0

        def acquire(self):
            self.acquire_calls += 1
            events.append("LATCH")
            return True

    class OrderedSender:
        def __init__(self):
            self.calls = []

        def send(
            self,
            *,
            username,
            poll_number,
            detected_at,
        ):
            events.append("CLAIM")

            self.calls.append(
                {
                    "username": username,
                    "poll_number": poll_number,
                    "detected_at": detected_at,
                }
            )

            return "FAKE_SUCCESS"

    clock = FakeClock()

    availability = FakeAvailability(
        available_on_poll=3
    )

    latch = OrderedLatch()
    sender = OrderedSender()

    result = run_e4_scheduler(
        clock=clock,
        availability=availability,
        latch=latch,
        claim_sender=sender,
    )

    assert (
        result.status
        == "CLAIM_HANDOFF"
    )

    assert events == [
        "LATCH",
        "CLAIM",
    ]


def test_latch_block_prevents_claim():
    class AlreadyUsedLatch:
        def __init__(self):
            self.acquire_calls = 0

        def acquire(self):
            self.acquire_calls += 1
            return False

    clock = FakeClock()

    availability = FakeAvailability(
        available_on_poll=3
    )

    latch = AlreadyUsedLatch()
    sender = FakeClaimSender()

    result = run_e4_scheduler(
        clock=clock,
        availability=availability,
        latch=latch,
        claim_sender=sender,
    )

    assert (
        result.status
        == "LATCH_BLOCKED"
    )

    assert result.polls_used == 3
    assert result.claim_calls == 0
    assert result.latch_calls == 1

    assert len(
        sender.calls
    ) == 0


def test_unknown_status_fails_closed():
    class ErrorAvailability:
        def __init__(self):
            self.calls = []

        def check(
            self,
            *,
            poll_number,
            scheduled_offset,
            actual_time,
        ):
            self.calls.append(
                {
                    "poll_number": poll_number,
                    "scheduled_offset": scheduled_offset,
                    "actual_time": actual_time,
                }
            )

            return "RATE_LIMITED"

    clock = FakeClock()
    availability = ErrorAvailability()
    latch = FakeLatch()
    sender = FakeClaimSender()

    result = run_e4_scheduler(
        clock=clock,
        availability=availability,
        latch=latch,
        claim_sender=sender,
    )

    assert (
        result.status
        == "STOP_RATE_LIMITED"
    )

    assert result.polls_used == 1
    assert result.claim_calls == 0
    assert result.latch_calls == 0

    assert len(
        availability.calls
    ) == 1


# ============================================================
# RUNNER
# ============================================================

TESTS = [
    (
        "schedule shape",
        test_schedule_shape,
    ),
    (
        "20 duplicate polls exactly",
        test_all_duplicate_uses_exactly_20_polls,
    ),
    (
        "available on first poll",
        test_available_on_first_poll,
    ),
    (
        "available on early poll",
        test_available_on_early_poll,
    ),
    (
        "available on middle poll",
        test_available_on_middle_poll,
    ),
    (
        "available on last poll",
        test_available_on_last_poll,
    ),
    (
        "no poll #21",
        test_no_21st_poll_possible,
    ),
    (
        "claim stops future polling",
        test_claim_stops_future_polling,
    ),
    (
        "latch before claim",
        test_latch_is_before_claim,
    ),
    (
        "latch block prevents claim",
        test_latch_block_prevents_claim,
    ),
    (
        "rate limit fails closed",
        test_unknown_status_fails_closed,
    ),
]


def main():
    print("=" * 88)
    print(
        "PROFILEDROP - E4 SCHEDULER LOCAL TEST"
    )
    print("=" * 88)

    print("PURE LOCAL TEST")
    print("FAKE CLOCK")
    print("FAKE AVAILABILITY")
    print("FAKE CLAIM SENDER")
    print("NO NETWORK")
    print("NO AUTHENTICATION")
    print("NO MINECRAFT REQUESTS")
    print("NO PROFILE CREATION")
    print()

    passed = 0

    for name, test in TESTS:
        try:
            test()

        except Exception as exc:
            print(
                f"[FAIL] {name}: "
                f"{type(exc).__name__}: {exc}"
            )

        else:
            passed += 1
            print(
                f"[PASS] {name}"
            )

    print()
    print("-" * 88)

    print(
        f"Passed: {passed}/{len(TESTS)}"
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

    print("-" * 88)

    if passed != len(TESTS):
        raise SystemExit(1)

    print(
        "[SUCCESS] E4 scheduler local invariants "
        "passed."
    )


if __name__ == "__main__":
    main()
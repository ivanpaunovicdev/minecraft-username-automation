import time
from datetime import datetime

from claim_latch import ClaimLatch
from claim_orchestrator import (
    OrchestratorResult,
    run_claim_flow,
)
from config import (
    TARGET_NAME,
    DROP_START,
    DROP_END,
)
from logger import log


class RunnerResult:
    SUCCESS = "SUCCESS"
    STOP = "STOP"
    EXPIRED = "EXPIRED"
    WINDOW_COMPLETE = "WINDOW_COMPLETE"
    MAX_CYCLES = "MAX_CYCLES"


# ============================================================
# EXPERIMENTAL E4 V3.2 ACTIVE SCHEDULE
#
# IMPORTANT:
# Offsets are absolute relative to DROP_START.
#
# The final poll is intentionally 100 ms before DROP_END
# instead of exactly on the boundary.
# ============================================================

E4_ACTIVE_SCHEDULE = (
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
    240.900,
)


# V3.6: the last scheduled poll must be at most this many
# seconds before DROP_END.
ACTIVE_SCHEDULE_MAX_TAIL_SECONDS = 1.0


def get_window_state(
    *,
    now,
    drop_start,
    drop_end,
):
    """
    Pure local drop-window calculation.
    """

    if now < drop_start:
        return "BEFORE"

    if now > drop_end:
        return "EXPIRED"

    return "ACTIVE"


def get_pre_window_sleep(
    *,
    now,
    drop_start,
):
    """
    Calculate a local-only adaptive sleep interval.

    No network activity is performed here.
    """

    remaining = (
        drop_start - now
    ).total_seconds()

    if remaining <= 0:
        return 0.0

    if remaining > 3600:
        return min(
            60.0,
            remaining,
        )

    if remaining > 600:
        return min(
            10.0,
            remaining,
        )

    if remaining > 60:
        return min(
            2.0,
            remaining,
        )

    if remaining > 10:
        return min(
            0.5,
            remaining,
        )

    if remaining > 1:
        return min(
            0.10,
            remaining,
        )

    return min(
        0.02,
        remaining,
    )


def get_active_schedule_delay(
    *,
    now,
    drop_start,
    poll_index,
    schedule=E4_ACTIVE_SCHEDULE,
):
    """
    Return the local sleep required before the next
    absolute E4 poll target.

    Unlike the original V3 implementation, E4 offsets
    are anchored directly to DROP_START.

    No network activity occurs here.
    """

    if poll_index < 0:
        raise ValueError(
            "poll_index cannot be negative."
        )

    if poll_index >= len(schedule):
        return None

    elapsed_from_drop_start = (
        now - drop_start
    ).total_seconds()

    target_offset = schedule[
        poll_index
    ]

    remaining = (
        target_offset
        - elapsed_from_drop_start
    )

    if remaining <= 0:
        return 0.0

    return remaining


def advance_past_missed_slots(
    *,
    now,
    drop_start,
    poll_index,
    schedule=E4_ACTIVE_SCHEDULE,
):
    """
    Prevent replay bursts after a late wake-up.

    If multiple scheduled targets are already in the
    past, skip all but the most recent missed target.

    The most recent missed target is allowed to execute
    immediately.

    Example:

        schedule:
            0.000
            0.667
            1.333
            2.000

        runner notices ACTIVE at 1.100s

        result:
            skip 0.000
            execute 0.667 immediately
            next target remains 1.333

    This guarantees that missed polls are never replayed
    rapidly in a burst.
    """

    if poll_index < 0:
        raise ValueError(
            "poll_index cannot be negative."
        )

    elapsed = (
        now - drop_start
    ).total_seconds()

    while (
        poll_index + 1
        < len(schedule)
        and schedule[poll_index + 1]
        <= elapsed
    ):
        poll_index += 1

    return poll_index


def run_runner_v3(
    *,
    session,
    profile_checker,
    availability_checker,
    sender,
    now_provider=datetime.now,
    monotonic_fn=time.monotonic,
    sleep_fn=time.sleep,
    active_schedule=E4_ACTIVE_SCHEDULE,
    max_cycles=None,
    claim_marker_path=None,
):
    """
    Experimental V3.2 runner.

    SAFETY:
    - Exactly one ClaimLatch exists for this runner.
    - The latch is never reset.
    - BEFORE performs no Minecraft API checks.
    - ACTIVE entry verifies NO_PROFILE exactly once.
    - DUPLICATE polling reuses that verified state.
    - Post-attempt verification remains fresh inside
      run_claim_flow().
    - ACTIVE polling is capped by active_schedule.
    - E4 targets are anchored to DROP_START.
    - Missed targets are never replayed in a burst.
    - No poll beyond the schedule is possible.
    - The runner itself performs no HTTP requests.

    TELEMETRY:
    - active_poll_index tracks the current E4 schedule
      position, including skipped stale slots.
    - actual_active_polls counts only claim-flow cycles
      that were actually executed.

    monotonic_fn remains injectable for compatibility
    with the existing test harness, but V3.2 scheduling
    is intentionally based on the DROP_START wall clock.
    """

    # Keep the dependency explicit/injectable even though
    # absolute E4 scheduling no longer uses it for offsets.
    _ = monotonic_fn

    if not active_schedule:
        log(
            "[STOP] V3 ACTIVE schedule is empty."
        )

        return {
            "result": RunnerResult.STOP,
            "cycles": 0,
            "active_polls": 0,
            "latch_acquired": False,
            "reason": "EMPTY_ACTIVE_SCHEDULE",
        }

    previous_offset = None

    window_length = (
        DROP_END - DROP_START
    ).total_seconds()

    for offset in active_schedule:
        if offset < 0:
            log(
                "[STOP] V3 ACTIVE schedule "
                "contains a negative offset."
            )

            return {
                "result": RunnerResult.STOP,
                "cycles": 0,
                "active_polls": 0,
                "latch_acquired": False,
                "reason":
                    "INVALID_ACTIVE_SCHEDULE",
            }

        if offset > window_length:
            log(
                "[STOP] V3 ACTIVE schedule "
                "contains an offset beyond "
                "DROP_END."
            )

            return {
                "result": RunnerResult.STOP,
                "cycles": 0,
                "active_polls": 0,
                "latch_acquired": False,
                "reason":
                    "INVALID_ACTIVE_SCHEDULE",
            }

        if (
            previous_offset is not None
            and offset <= previous_offset
        ):
            log(
                "[STOP] V3 ACTIVE schedule "
                "must be strictly increasing."
            )

            return {
                "result": RunnerResult.STOP,
                "cycles": 0,
                "active_polls": 0,
                "latch_acquired": False,
                "reason":
                    "INVALID_ACTIVE_SCHEDULE",
            }

        previous_offset = offset

    # ------------------------------------------------
    # V3.6 COVERAGE CHECK
    #
    # The schedule must reach (almost) the end of the
    # configured window. This catches a schedule that
    # was built for a different/shorter window, e.g.
    # the legacy 241 s E4 default being used for a
    # longer drop window by mistake.
    # ------------------------------------------------

    uncovered_tail = (
        window_length - active_schedule[-1]
    )

    if (
        uncovered_tail
        > ACTIVE_SCHEDULE_MAX_TAIL_SECONDS
    ):
        log(
            "[STOP] V3 ACTIVE schedule does not "
            "cover the drop window: last slot "
            f"{active_schedule[-1]:.3f}s, window "
            f"{window_length:.3f}s."
        )

        return {
            "result": RunnerResult.STOP,
            "cycles": 0,
            "active_polls": 0,
            "latch_acquired": False,
            "reason":
                "ACTIVE_SCHEDULE_DOES_NOT_COVER_WINDOW",
        }

    latch = ClaimLatch(
        marker_path=claim_marker_path
    )

    cycle = 0

    last_wait_bucket = None

    active_profile_status = None
    active_profile_checked = False
    active_profile_attempts = 0
    max_profile_guard_attempts = 3

    active_entered = False

    # Position inside the absolute E4 schedule.
    # This may advance when stale slots are skipped.
    active_poll_index = 0

    # Number of claim-flow cycles actually executed.
    # Skipped E4 slots MUST NOT increase this counter.
    actual_active_polls = 0

    while True:
        cycle += 1

        now = now_provider()

        window_state = get_window_state(
            now=now,
            drop_start=DROP_START,
            drop_end=DROP_END,
        )

        # ------------------------------------------------
        # EXPIRED
        # ------------------------------------------------

        if window_state == "EXPIRED":
            log(
                "[RUNNER V3] Drop window expired."
            )

            return {
                "result":
                    RunnerResult.EXPIRED,
                "cycles": cycle,
                "active_polls":
                    actual_active_polls,
                "latch_acquired":
                    latch.is_acquired(),
            }

        # ------------------------------------------------
        # BEFORE
        # ------------------------------------------------

        if window_state == "BEFORE":
            remaining = (
                DROP_START - now
            ).total_seconds()

            sleep_seconds = (
                get_pre_window_sleep(
                    now=now,
                    drop_start=DROP_START,
                )
            )

            if remaining > 3600:
                wait_bucket = "FAR"

            elif remaining > 600:
                wait_bucket = "HOUR"

            elif remaining > 60:
                wait_bucket = "MINUTES"

            elif remaining > 10:
                wait_bucket = (
                    "FINAL_MINUTE"
                )

            elif remaining > 1:
                wait_bucket = (
                    "FINAL_10_SECONDS"
                )

            else:
                wait_bucket = (
                    "FINAL_SECOND"
                )

            if (
                wait_bucket
                != last_wait_bucket
            ):
                log(
                    "[RUNNER V3] Waiting for "
                    "drop window."
                )

                log(
                    "[RUNNER V3] Remaining: "
                    f"{remaining:.3f}s"
                )

                log(
                    "[RUNNER V3] Local sleep: "
                    f"{sleep_seconds:.3f}s"
                )

                log(
                    "[RUNNER V3] Minecraft API "
                    "polling is disabled."
                )

                last_wait_bucket = (
                    wait_bucket
                )

            if (
                max_cycles is not None
                and cycle >= max_cycles
            ):
                return {
                    "result":
                        RunnerResult.MAX_CYCLES,
                    "cycles": cycle,
                    "active_polls":
                        actual_active_polls,
                    "latch_acquired":
                        latch.is_acquired(),
                }

            sleep_fn(
                sleep_seconds
            )

            continue

        # ------------------------------------------------
        # ACTIVE ENTRY
        # ------------------------------------------------

        if not active_entered:
            active_entered = True

            log(
                "[RUNNER V3] Drop window ACTIVE."
            )

            log(
                "[RUNNER V3] E4 schedule anchored "
                "to DROP_START."
            )

            last_wait_bucket = None

        # ------------------------------------------------
        # ACTIVE PROFILE GUARD
        # ------------------------------------------------

        if not active_profile_checked:
            active_profile_attempts += 1

            log(
                "[RUNNER V3] Performing ACTIVE "
                "profile guard "
                f"({active_profile_attempts}/"
                f"{max_profile_guard_attempts})."
            )

            profile_result = (
                profile_checker(
                    session
                )
            )

            if not isinstance(
                profile_result,
                dict,
            ):
                log(
                    "[STOP] Invalid ACTIVE "
                    "profile-state result."
                )

                return {
                    "result":
                        RunnerResult.STOP,
                    "cycles": cycle,
                    "active_polls":
                        actual_active_polls,
                    "flow_result": {
                        "result":
                            OrchestratorResult.STOP,
                        "reason":
                            "INVALID_PROFILE_RESULT",
                        "attempted": False,
                    },
                    "latch_acquired":
                        latch.is_acquired(),
                }

            active_profile_status = (
                profile_result.get(
                    "status"
                )
            )

            log(
                "[RUNNER V3] ACTIVE profile "
                "guard result: "
                f"{active_profile_status}"
            )

            if (
                active_profile_status
                == "TRANSIENT_ERROR"
            ):
                if (
                    active_profile_attempts
                    >= max_profile_guard_attempts
                ):
                    log(
                        "[STOP] ACTIVE profile guard "
                        "transient retry limit reached."
                    )

                    return {
                        "result":
                            RunnerResult.STOP,
                        "cycles": cycle,
                        "active_polls":
                            actual_active_polls,
                        "flow_result": {
                            "result":
                                OrchestratorResult.STOP,
                            "reason":
                                "PROFILE_GUARD_"
                                "TRANSIENT_LIMIT",
                            "attempted": False,
                        },
                        "latch_acquired":
                            latch.is_acquired(),
                    }

                now_after_guard = (
                    now_provider()
                )

                elapsed_after_guard = (
                    now_after_guard - DROP_START
                ).total_seconds()

                next_guard_index = (
                    active_poll_index
                )

                while (
                    next_guard_index
                    < len(active_schedule)
                    and active_schedule[
                        next_guard_index
                    ] <= elapsed_after_guard
                ):
                    next_guard_index += 1

                if (
                    next_guard_index
                    >= len(active_schedule)
                ):
                    log(
                        "[STOP] No future E4 slot "
                        "remains for ACTIVE profile "
                        "guard retry."
                    )

                    return {
                        "result":
                            RunnerResult.STOP,
                        "cycles": cycle,
                        "active_polls":
                            actual_active_polls,
                        "flow_result": {
                            "result":
                                OrchestratorResult.STOP,
                            "reason":
                                "PROFILE_GUARD_NO_"
                                "RETRY_SLOT",
                            "attempted": False,
                        },
                        "latch_acquired":
                            latch.is_acquired(),
                    }

                active_poll_index = (
                    next_guard_index
                )

                retry_delay = (
                    get_active_schedule_delay(
                        now=now_after_guard,
                        drop_start=DROP_START,
                        poll_index=(
                            active_poll_index
                        ),
                        schedule=active_schedule,
                    )
                )

                log(
                    "[RUNNER V3] Transient ACTIVE "
                    "profile guard error; waiting "
                    "for next E4 slot."
                )

                if (
                    retry_delay is not None
                    and retry_delay > 0
                ):
                    sleep_fn(
                        retry_delay
                    )

                now_after_retry_sleep = (
                    now_provider()
                )

                if (
                    get_window_state(
                        now=now_after_retry_sleep,
                        drop_start=DROP_START,
                        drop_end=DROP_END,
                    )
                    != "ACTIVE"
                ):
                    log(
                        "[RUNNER V3] Drop window "
                        "expired before ACTIVE "
                        "profile guard retry."
                    )

                    return {
                        "result":
                            RunnerResult.EXPIRED,
                        "cycles": cycle,
                        "active_polls":
                            actual_active_polls,
                        "latch_acquired":
                            latch.is_acquired(),
                    }

                continue

            active_profile_checked = True

            if (
                active_profile_status
                != "NO_PROFILE"
            ):
                log(
                    "[STOP] ACTIVE profile "
                    "guard did not return "
                    "NO_PROFILE."
                )

                return {
                    "result":
                        RunnerResult.STOP,
                    "cycles": cycle,
                    "active_polls":
                        actual_active_polls,
                    "flow_result": {
                        "result":
                            OrchestratorResult.STOP,
                        "reason":
                            active_profile_status,
                        "attempted": False,
                    },
                    "latch_acquired":
                        latch.is_acquired(),
                }

        # ------------------------------------------------
        # SCHEDULE EXHAUSTED
        # ------------------------------------------------

        if (
            active_poll_index
            >= len(active_schedule)
        ):
            log(
                "[RUNNER V3] ACTIVE E4 schedule "
                "complete."
            )

            return {
                "result":
                    RunnerResult.WINDOW_COMPLETE,
                "cycles": cycle,
                "active_polls":
                    actual_active_polls,
                "latch_acquired":
                    latch.is_acquired(),
            }

        # ------------------------------------------------
        # SKIP OLD MISSED SLOTS
        #
        # Never replay multiple missed targets rapidly.
        # At most the most recent missed slot can execute
        # immediately.
        # ------------------------------------------------

        now_before_schedule = (
            now_provider()
        )

        new_poll_index = (
            advance_past_missed_slots(
                now=now_before_schedule,
                drop_start=DROP_START,
                poll_index=active_poll_index,
                schedule=active_schedule,
            )
        )

        if (
            new_poll_index
            != active_poll_index
        ):
            skipped = (
                new_poll_index
                - active_poll_index
            )

            log(
                "[RUNNER V3] Skipped "
                f"{skipped} stale E4 "
                "poll slot(s)."
            )

            active_poll_index = (
                new_poll_index
            )

        # ------------------------------------------------
        # WAIT UNTIL ABSOLUTE E4 TARGET
        # ------------------------------------------------

        now_before_sleep = (
            now_provider()
        )

        sleep_seconds = (
            get_active_schedule_delay(
                now=now_before_sleep,
                drop_start=DROP_START,
                poll_index=active_poll_index,
                schedule=active_schedule,
            )
        )

        if sleep_seconds is None:
            return {
                "result":
                    RunnerResult.WINDOW_COMPLETE,
                "cycles": cycle,
                "active_polls":
                    actual_active_polls,
                "latch_acquired":
                    latch.is_acquired(),
            }

        if sleep_seconds > 0:
            sleep_fn(
                sleep_seconds
            )

        # ------------------------------------------------
        # RE-CHECK WALL CLOCK
        # ------------------------------------------------

        now_after_sleep = (
            now_provider()
        )

        if (
            get_window_state(
                now=now_after_sleep,
                drop_start=DROP_START,
                drop_end=DROP_END,
            )
            != "ACTIVE"
        ):
            log(
                "[RUNNER V3] Drop window expired "
                "before scheduled poll."
            )

            return {
                "result":
                    RunnerResult.EXPIRED,
                "cycles": cycle,
                "active_polls":
                    actual_active_polls,
                "latch_acquired":
                    latch.is_acquired(),
            }

        # ------------------------------------------------
        # ACTIVE CLAIM FLOW
        # ------------------------------------------------

        result = run_claim_flow(
            session=session,
            target_name=TARGET_NAME,
            window_state="ACTIVE",
            latch=latch,
            profile_checker=profile_checker,
            availability_checker=(
                availability_checker
            ),
            sender=sender,
            prechecked_profile_status=(
                active_profile_status
            ),
        )

        # Schedule position always advances after the
        # scheduled claim-flow cycle has executed.
        active_poll_index += 1

        # Telemetry advances ONLY after a real claim-flow
        # cycle was executed. Skipped stale schedule slots
        # never increase this counter.
        actual_active_polls += 1

        flow_result = result.get(
            "result"
        )

        log(
            "[RUNNER V3] Flow result: "
            f"{flow_result}"
        )

        # ------------------------------------------------
        # SUCCESS
        # ------------------------------------------------

        if (
            flow_result
            == OrchestratorResult
            .SUCCESS_VERIFIED
        ):
            return {
                "result":
                    RunnerResult.SUCCESS,
                "cycles": cycle,
                "active_polls":
                    actual_active_polls,
                "flow_result": result,
                "latch_acquired":
                    latch.is_acquired(),
            }

        # ------------------------------------------------
        # WAIT
        # ------------------------------------------------

        if (
            flow_result
            == OrchestratorResult.WAIT
        ):
            if (
                max_cycles is not None
                and cycle >= max_cycles
            ):
                return {
                    "result":
                        RunnerResult.MAX_CYCLES,
                    "cycles": cycle,
                    "active_polls":
                        actual_active_polls,
                    "flow_result": result,
                    "latch_acquired":
                        latch.is_acquired(),
                }

            continue

        # ------------------------------------------------
        # STOP
        # ------------------------------------------------

        return {
            "result":
                RunnerResult.STOP,
            "cycles": cycle,
            "active_polls":
                actual_active_polls,
            "flow_result": result,
            "latch_acquired":
                latch.is_acquired(),
        }
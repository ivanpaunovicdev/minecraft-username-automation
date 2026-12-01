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
    MAX_CYCLES = "MAX_CYCLES"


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


def run_runner(
    *,
    session,
    profile_checker,
    availability_checker,
    sender,
    now_provider=datetime.now,
    sleep_fn=time.sleep,
    active_poll_interval=0.10,
    max_cycles=None,
):
    """
    Execute the orchestration loop.

    SAFETY:
    - Exactly one ClaimLatch exists for this runner.
    - The latch is never reset.
    - BEFORE performs no Minecraft API checks.
    - ACTIVE entry verifies NO_PROFILE exactly once.
    - DUPLICATE polling reuses that verified state.
    - Post-attempt verification always performs a
      fresh profile check.
    - The runner itself performs no HTTP requests.
    """

    latch = ClaimLatch()

    cycle = 0

    last_wait_bucket = None

    active_profile_status = None

    active_profile_checked = False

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
                "[RUNNER] Drop window expired."
            )

            return {
                "result":
                    RunnerResult.EXPIRED,
                "cycles": cycle,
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
                    "[RUNNER] Waiting for "
                    "drop window."
                )

                log(
                    "[RUNNER] Remaining: "
                    f"{remaining:.3f}s"
                )

                log(
                    "[RUNNER] Local sleep: "
                    f"{sleep_seconds:.3f}s"
                )

                log(
                    "[RUNNER] Minecraft API "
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
                        RunnerResult
                        .MAX_CYCLES,
                    "cycles": cycle,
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

        if last_wait_bucket is not None:
            log(
                "[RUNNER] Drop window ACTIVE."
            )

            last_wait_bucket = None

        # Perform the safety profile guard once for
        # this ACTIVE runner invocation.
        if not active_profile_checked:
            log(
                "[RUNNER] Performing ACTIVE "
                "profile guard."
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
                    "flow_result": {
                        "result":
                            OrchestratorResult
                            .STOP,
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

            active_profile_checked = True

            log(
                "[RUNNER] ACTIVE profile "
                "guard result: "
                f"{active_profile_status}"
            )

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
                    "flow_result": {
                        "result":
                            OrchestratorResult
                            .STOP,
                        "reason":
                            active_profile_status,
                        "attempted": False,
                    },
                    "latch_acquired":
                        latch.is_acquired(),
                }

        # ------------------------------------------------
        # ACTIVE CLAIM FLOW
        #
        # The NO_PROFILE state has already been
        # verified once on ACTIVE entry.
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

        flow_result = result.get(
            "result"
        )

        log(
            f"[RUNNER] Flow result: "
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
                        RunnerResult
                        .MAX_CYCLES,
                    "cycles": cycle,
                    "flow_result": result,
                    "latch_acquired":
                        latch.is_acquired(),
                }

            sleep_fn(
                active_poll_interval
            )

            continue

        # ------------------------------------------------
        # STOP
        # ------------------------------------------------

        return {
            "result":
                RunnerResult.STOP,
            "cycles": cycle,
            "flow_result": result,
            "latch_acquired":
                latch.is_acquired(),
        }
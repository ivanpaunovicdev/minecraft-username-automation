from dataclasses import dataclass
from enum import Enum


class PollAction(Enum):
    WAIT = "WAIT"
    POLL = "POLL"
    STOP = "STOP"


@dataclass(frozen=True)
class PollDecision:
    action: PollAction
    sleep_seconds: float
    reason: str


class AdaptivePollPolicy:
    """
    Pure/local polling policy.

    This module performs:
    - no HTTP requests
    - no authentication
    - no Minecraft requests
    - no claim requests

    It only decides what the runner SHOULD do.
    """

    def __init__(
        self,
        *,
        normal_interval=0.100,
        burst_interval=0.075,
        burst_size=5,
        recovery_interval=1.000,
        recovery_polls=3,
        max_consecutive_fast_polls=15,
    ):
        if normal_interval <= 0:
            raise ValueError(
                "normal_interval must be > 0"
            )

        if burst_interval <= 0:
            raise ValueError(
                "burst_interval must be > 0"
            )

        if recovery_interval <= 0:
            raise ValueError(
                "recovery_interval must be > 0"
            )

        if burst_size < 1:
            raise ValueError(
                "burst_size must be >= 1"
            )

        if recovery_polls < 1:
            raise ValueError(
                "recovery_polls must be >= 1"
            )

        if max_consecutive_fast_polls < 1:
            raise ValueError(
                "max_consecutive_fast_polls must be >= 1"
            )

        self.normal_interval = normal_interval
        self.burst_interval = burst_interval
        self.burst_size = burst_size
        self.recovery_interval = recovery_interval
        self.recovery_polls = recovery_polls

        self.max_consecutive_fast_polls = (
            max_consecutive_fast_polls
        )

        self.reset()

    def reset(self):
        self.total_polls = 0
        self.fast_polls = 0
        self.recovery_remaining = 0
        self.rate_limited = False

    def decide_before_poll(
        self,
        *,
        window_state,
    ):
        if window_state == "BEFORE":
            return PollDecision(
                action=PollAction.WAIT,
                sleep_seconds=0.0,
                reason="WINDOW_NOT_ACTIVE",
            )

        if window_state == "EXPIRED":
            return PollDecision(
                action=PollAction.STOP,
                sleep_seconds=0.0,
                reason="WINDOW_EXPIRED",
            )

        if window_state != "ACTIVE":
            return PollDecision(
                action=PollAction.STOP,
                sleep_seconds=0.0,
                reason="INVALID_WINDOW_STATE",
            )

        if self.rate_limited:
            return PollDecision(
                action=PollAction.STOP,
                sleep_seconds=0.0,
                reason="RATE_LIMITED",
            )

        if self.recovery_remaining > 0:
            return PollDecision(
                action=PollAction.POLL,
                sleep_seconds=self.recovery_interval,
                reason="RECOVERY_MODE",
            )

        if (
            self.fast_polls
            >= self.max_consecutive_fast_polls
        ):
            self.recovery_remaining = (
                self.recovery_polls
            )

            self.fast_polls = 0

            return PollDecision(
                action=PollAction.POLL,
                sleep_seconds=self.recovery_interval,
                reason="FAST_POLL_BUDGET_REACHED",
            )

        position = (
            self.fast_polls
            % (self.burst_size + 1)
        )

        if position < self.burst_size:
            interval = self.burst_interval
            reason = "BURST"
        else:
            interval = self.normal_interval
            reason = "NORMAL"

        return PollDecision(
            action=PollAction.POLL,
            sleep_seconds=interval,
            reason=reason,
        )

    def record_result(
        self,
        result,
    ):
        self.total_polls += 1

        if result == "RATE_LIMITED":
            self.rate_limited = True
            return

        if self.recovery_remaining > 0:
            self.recovery_remaining -= 1

            if self.recovery_remaining == 0:
                self.fast_polls = 0

            return

        if result in {
            "DUPLICATE",
            "AVAILABLE",
        }:
            self.fast_polls += 1
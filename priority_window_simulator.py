import math
from collections import deque


WINDOW_SECONDS = 241.0
REQUEST_LATENCY = 0.185

# Specific release moments we care about near
# the beginning of the estimated drop window.
RELEASE_TIMES = [
    0.000,
    0.050,
    0.100,
    0.185,
    0.250,
    0.500,
    1.000,
    2.000,
    3.000,
    5.000,
    10.000,
    30.000,
    60.000,
    120.000,
    240.000,
]


# ============================================================
# HYPOTHETICAL SERVER LIMITERS
# ============================================================
#
# These are NOT known Minecraft limits.
# They exist only to stress-test schedules.
# ============================================================

RATE_LIMIT_MODELS = {
    "20_per_5s": {
        "max_requests": 20,
        "window_seconds": 5.0,
    },
    "20_per_10s": {
        "max_requests": 20,
        "window_seconds": 10.0,
    },
    "20_per_30s": {
        "max_requests": 20,
        "window_seconds": 30.0,
    },
    "20_per_60s": {
        "max_requests": 20,
        "window_seconds": 60.0,
    },
}


# ============================================================
# PRIORITY-ZONE STRATEGIES
# ============================================================
#
# Each tuple:
#
#   (zone_end_time, sleep_after_request)
#
# Example:
#
#   (5.0, 0.100)
#
# means:
# until +5 seconds, use 100 ms sleep after
# each simulated request.
#
# Last zone should reach WINDOW_SECONDS.
#
# These are experiments, NOT production settings.
# ============================================================

STRATEGIES = {
    "V2_CONSTANT": [
        (WINDOW_SECONDS, 0.100),
    ],

    "FAST_5S": [
        (5.0, 0.075),
        (30.0, 0.500),
        (WINDOW_SECONDS, 1.000),
    ],

    "FAST_2S": [
        (2.0, 0.075),
        (10.0, 0.250),
        (30.0, 0.500),
        (WINDOW_SECONDS, 1.000),
    ],

    "FAST_1S": [
        (1.0, 0.050),
        (5.0, 0.150),
        (30.0, 0.500),
        (WINDOW_SECONDS, 1.000),
    ],

    "BALANCED_A": [
        (2.0, 0.100),
        (10.0, 0.350),
        (30.0, 0.750),
        (WINDOW_SECONDS, 1.500),
    ],

    "BALANCED_B": [
        (5.0, 0.100),
        (15.0, 0.500),
        (60.0, 1.000),
        (WINDOW_SECONDS, 2.000),
    ],
}


class RollingWindowLimiter:
    def __init__(
        self,
        *,
        max_requests,
        window_seconds,
    ):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.history = deque()

    def allow(self, now):
        cutoff = (
            now - self.window_seconds
        )

        while (
            self.history
            and self.history[0] <= cutoff
        ):
            self.history.popleft()

        if (
            len(self.history)
            >= self.max_requests
        ):
            return False

        self.history.append(now)
        return True


def get_interval(
    zones,
    current_time,
):
    for zone_end, interval in zones:
        if current_time < zone_end:
            return interval

    return zones[-1][1]


def build_schedule(zones):
    schedule = []

    current_time = 0.0

    while current_time <= WINDOW_SECONDS:
        schedule.append(current_time)

        interval = get_interval(
            zones,
            current_time,
        )

        current_time += (
            REQUEST_LATENCY
            + interval
        )

    return schedule


def apply_limiter(
    schedule,
    limiter_config,
):
    limiter = RollingWindowLimiter(
        max_requests=limiter_config[
            "max_requests"
        ],
        window_seconds=limiter_config[
            "window_seconds"
        ],
    )

    accepted = []
    rejected = []

    for poll_time in schedule:
        if limiter.allow(poll_time):
            accepted.append(poll_time)
        else:
            rejected.append(poll_time)

    return accepted, rejected


def first_at_or_after(
    values,
    target,
):
    left = 0
    right = len(values)

    while left < right:
        middle = (
            left + right
        ) // 2

        if values[middle] < target:
            left = middle + 1
        else:
            right = middle

    if left >= len(values):
        return None

    return values[left]


def detection_delay(
    accepted,
    release_time,
):
    poll = first_at_or_after(
        accepted,
        release_time,
    )

    if poll is None:
        return None

    return poll - release_time


def count_until(
    schedule,
    end_time,
):
    return sum(
        1
        for value in schedule
        if value <= end_time
    )


def format_delay(value):
    if value is None:
        return "MISS"

    return (
        f"{value * 1000:.0f}ms"
    )


def print_raw_strategy(
    name,
    schedule,
):
    print()
    print("=" * 100)
    print(f"RAW SCHEDULE: {name}")
    print("=" * 100)

    print(
        f"Total polls:   "
        f"{len(schedule)}"
    )

    for seconds in [
        1,
        2,
        5,
        10,
        30,
        60,
        241,
    ]:
        print(
            f"Polls by +{seconds:>3}s: "
            f"{count_until(schedule, seconds)}"
        )

    print()
    print(
        "Early release detection "
        "(without rate limiting):"
    )

    for release_time in RELEASE_TIMES:
        delay = detection_delay(
            schedule,
            release_time,
        )

        print(
            f"  release +"
            f"{release_time:>7.3f}s"
            f" -> "
            f"{format_delay(delay):>8}"
        )


def print_limiter_result(
    *,
    strategy_name,
    limiter_name,
    accepted,
    rejected,
):
    print()
    print(
        f"{strategy_name} / "
        f"{limiter_name}"
    )

    print("-" * 100)

    print(
        f"Accepted: {len(accepted):>4} | "
        f"429: {len(rejected):>4} | "
        f"first 429: ",
        end="",
    )

    if rejected:
        print(
            f"+{rejected[0]:.3f}s"
        )
    else:
        print("NONE")

    print(
        f"{'Release':>12}"
        f"{'Delay':>12}"
    )

    print(
        f"{'-' * 12}"
        f"{'-' * 12}"
    )

    for release_time in RELEASE_TIMES:
        delay = detection_delay(
            accepted,
            release_time,
        )

        print(
            f"{('+' + format(release_time, '.3f') + 's'):>12}"
            f"{format_delay(delay):>12}"
        )


def early_score(
    accepted,
):
    """
    Small diagnostic score for the FIRST 5 seconds.

    Lower is better.

    This is NOT a production score and is not used
    to automatically select a winner.
    """

    early_releases = [
        0.000,
        0.050,
        0.100,
        0.250,
        0.500,
        1.000,
        2.000,
        3.000,
        5.000,
    ]

    delays = []

    for release_time in early_releases:
        delay = detection_delay(
            accepted,
            release_time,
        )

        if delay is None:
            return math.inf

        delays.append(delay)

    return (
        sum(delays)
        / len(delays)
    )


def main():
    print("=" * 100)
    print(
        "PROFILEDROP - PRIORITY WINDOW SIMULATOR"
    )
    print("=" * 100)

    print("PURE LOCAL SIMULATION")
    print("NO NETWORK")
    print("NO AUTHENTICATION")
    print("NO MINECRAFT REQUESTS")
    print("NO PROFILE CREATION")
    print()

    print(
        f"Drop window: "
        f"{WINDOW_SECONDS:.1f}s"
    )

    print(
        f"Assumed request latency: "
        f"{REQUEST_LATENCY * 1000:.0f}ms"
    )

    print()

    print(
        "Focus: detection near the START "
        "of the estimated drop window."
    )

    print(
        "All rate-limit models are hypothetical."
    )

    print("=" * 100)

    schedules = {}

    # --------------------------------------------------------
    # RAW SCHEDULE ANALYSIS
    # --------------------------------------------------------

    for (
        strategy_name,
        zones
    ) in STRATEGIES.items():

        schedule = build_schedule(
            zones
        )

        schedules[
            strategy_name
        ] = schedule

        print_raw_strategy(
            strategy_name,
            schedule,
        )

    # --------------------------------------------------------
    # RATE-LIMIT STRESS TEST
    # --------------------------------------------------------

    print()
    print("=" * 100)
    print(
        "HYPOTHETICAL RATE-LIMIT STRESS TEST"
    )
    print("=" * 100)

    summary = {}

    for (
        strategy_name,
        schedule
    ) in schedules.items():

        summary[
            strategy_name
        ] = []

        for (
            limiter_name,
            limiter_config
        ) in RATE_LIMIT_MODELS.items():

            accepted, rejected = (
                apply_limiter(
                    schedule,
                    limiter_config,
                )
            )

            score = early_score(
                accepted
            )

            summary[
                strategy_name
            ].append(
                {
                    "limiter": limiter_name,
                    "accepted": len(
                        accepted
                    ),
                    "rejected": len(
                        rejected
                    ),
                    "first_429": (
                        rejected[0]
                        if rejected
                        else None
                    ),
                    "early_score": score,
                }
            )

            print_limiter_result(
                strategy_name=(
                    strategy_name
                ),
                limiter_name=(
                    limiter_name
                ),
                accepted=accepted,
                rejected=rejected,
            )

    # --------------------------------------------------------
    # COMPACT SUMMARY
    # --------------------------------------------------------

    print()
    print("=" * 100)
    print("COMPACT SUMMARY")
    print("=" * 100)

    print(
        f"{'Strategy':<16}"
        f"{'Limiter':<14}"
        f"{'Accepted':>10}"
        f"{'429':>8}"
        f"{'First429':>12}"
        f"{'Early avg':>12}"
    )

    print("-" * 100)

    for (
        strategy_name,
        results
    ) in summary.items():

        for result in results:
            first_429 = result[
                "first_429"
            ]

            if first_429 is None:
                first_text = "NONE"
            else:
                first_text = (
                    f"{first_429:.2f}s"
                )

            score = result[
                "early_score"
            ]

            if math.isinf(score):
                score_text = "MISS"
            else:
                score_text = (
                    f"{score * 1000:.0f}ms"
                )

            print(
                f"{strategy_name:<16}"
                f"{result['limiter']:<14}"
                f"{result['accepted']:>10}"
                f"{result['rejected']:>8}"
                f"{first_text:>12}"
                f"{score_text:>12}"
            )

    print()
    print("=" * 100)
    print("IMPORTANT")
    print("=" * 100)

    print(
        "The early average is only a diagnostic "
        "for several release moments in the first 5s."
    )

    print(
        "It is NOT an estimate of the probability "
        "of successfully claiming a username."
    )

    print(
        "A low early delay with many simulated "
        "429 responses is not automatically useful."
    )

    print(
        "NameMC's estimated drop-window start does "
        "not guarantee that the name becomes "
        "available at exactly +0.000s."
    )

    print(
        "No production configuration should be "
        "changed from this simulation alone."
    )

    print()

    print("Real network calls: 0")
    print("Real POST calls: 0")
    print(
        "No Minecraft profile was created."
    )

    print("=" * 100)


if __name__ == "__main__":
    main()
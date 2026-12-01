import math
import statistics
from collections import deque


WINDOW_SECONDS = 241.0

# Approximation from our measurements.
REQUEST_LATENCY = 0.185

# Test release time every 50 ms.
RELEASE_STEP = 0.050


# --------------------------------------------------
# HYPOTHETICAL RATE-LIMIT MODELS
# --------------------------------------------------
#
# These are NOT claimed Mojang limits.
#
# Our real observation was:
# - 20 successful rapid availability GETs
# - request #21 returned HTTP 429
#
# We do not know the real server-side window,
# bucket algorithm, refill rate, or account/IP scope.
#
# Therefore we test several possible models.
# --------------------------------------------------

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


# --------------------------------------------------
# POLLING STRATEGIES
# --------------------------------------------------
#
# "interval" means sleep AFTER the simulated
# request latency.
#
# Actual start-to-start spacing is therefore:
#
# REQUEST_LATENCY + interval
#
# Example:
# 185 ms GET + 100 ms sleep = ~285 ms cycle.
# --------------------------------------------------

STRATEGIES = {
    "V2_100ms": {
        "type": "constant",
        "interval": 0.100,
    },

    "CONST_250ms": {
        "type": "constant",
        "interval": 0.250,
    },

    "CONST_350ms": {
        "type": "constant",
        "interval": 0.350,
    },

    "CONST_500ms": {
        "type": "constant",
        "interval": 0.500,
    },

    "CONST_750ms": {
        "type": "constant",
        "interval": 0.750,
    },

    "CONST_1000ms": {
        "type": "constant",
        "interval": 1.000,
    },

    "PACE_5s": {
        "type": "paced",
        "budget": 20,
        "budget_window": 5.0,
        "minimum_interval": 0.100,
    },

    "PACE_10s": {
        "type": "paced",
        "budget": 20,
        "budget_window": 10.0,
        "minimum_interval": 0.100,
    },

    "PACE_30s": {
        "type": "paced",
        "budget": 20,
        "budget_window": 30.0,
        "minimum_interval": 0.100,
    },

    "PACE_60s": {
        "type": "paced",
        "budget": 20,
        "budget_window": 60.0,
        "minimum_interval": 0.100,
    },
}


def percentile(values, p):
    ordered = sorted(values)

    if not ordered:
        return None

    position = (
        len(ordered) - 1
    ) * p

    lower = int(
        math.floor(position)
    )

    upper = int(
        math.ceil(position)
    )

    if lower == upper:
        return ordered[lower]

    fraction = position - lower

    return (
        ordered[lower]
        + (
            ordered[upper]
            - ordered[lower]
        )
        * fraction
    )


def build_constant_schedule(
    *,
    interval,
):
    schedule = []

    current_time = 0.0

    while current_time <= WINDOW_SECONDS:
        schedule.append(current_time)

        current_time += (
            REQUEST_LATENCY
            + interval
        )

    return schedule


def build_paced_schedule(
    *,
    budget,
    budget_window,
    minimum_interval,
):
    """
    Build a deliberately paced schedule.

    The goal is NOT to model the Minecraft API.

    It simply spreads a hypothetical request budget
    approximately evenly across its time window.

    Example:

        20 requests / 10 seconds

    -> target start-to-start spacing ~= 500 ms

    Because request latency consumes part of that
    spacing, sleep is reduced accordingly.

    We still respect minimum_interval.
    """

    target_spacing = (
        budget_window / budget
    )

    sleep_interval = max(
        minimum_interval,
        target_spacing
        - REQUEST_LATENCY,
    )

    return build_constant_schedule(
        interval=sleep_interval,
    )


def build_schedule(config):
    if config["type"] == "constant":
        return build_constant_schedule(
            interval=config["interval"],
        )

    if config["type"] == "paced":
        return build_paced_schedule(
            budget=config["budget"],
            budget_window=config[
                "budget_window"
            ],
            minimum_interval=config[
                "minimum_interval"
            ],
        )

    raise ValueError(
        f"Unknown strategy type: "
        f"{config['type']}"
    )


def apply_rate_limit(
    schedule,
    *,
    max_requests,
    window_seconds,
):
    """
    Simulate a rolling-window limiter.

    If max_requests have already been accepted
    during the preceding window_seconds, the
    next request is treated as HTTP 429.

    IMPORTANT:
    This is only a hypothetical model.
    """

    accepted = []
    recent = deque()

    first_429_time = None
    first_429_request = None

    for request_number, poll_time in enumerate(
        schedule,
        start=1,
    ):
        cutoff = (
            poll_time
            - window_seconds
        )

        while (
            recent
            and recent[0] <= cutoff
        ):
            recent.popleft()

        if len(recent) >= max_requests:
            first_429_time = poll_time
            first_429_request = request_number
            break

        recent.append(poll_time)
        accepted.append(poll_time)

    return {
        "accepted": accepted,
        "first_429_time": first_429_time,
        "first_429_request": (
            first_429_request
        ),
    }


def first_poll_at_or_after(
    accepted_schedule,
    release_time,
):
    # Schedules are sorted.
    #
    # Binary search avoids repeatedly scanning
    # hundreds of poll timestamps.

    left = 0
    right = len(accepted_schedule)

    while left < right:
        middle = (
            left + right
        ) // 2

        if (
            accepted_schedule[middle]
            < release_time
        ):
            left = middle + 1
        else:
            right = middle

    if left >= len(accepted_schedule):
        return None

    return accepted_schedule[left]


def evaluate_detection(
    accepted_schedule,
):
    delays = []
    misses = 0

    release_time = 0.0

    release_count = 0

    while (
        release_time
        <= WINDOW_SECONDS + 1e-9
    ):
        release_count += 1

        poll_time = first_poll_at_or_after(
            accepted_schedule,
            release_time,
        )

        if poll_time is None:
            misses += 1
        else:
            delays.append(
                poll_time - release_time
            )

        release_time += RELEASE_STEP

    result = {
        "release_count": release_count,
        "detected": len(delays),
        "missed": misses,
    }

    if delays:
        result.update(
            {
                "median_delay": (
                    statistics.median(
                        delays
                    )
                ),
                "average_delay": (
                    statistics.mean(
                        delays
                    )
                ),
                "p95_delay": percentile(
                    delays,
                    0.95,
                ),
                "max_delay": max(
                    delays
                ),
            }
        )

    return result


def simulate(
    strategy_name,
    strategy_config,
    limiter_name,
    limiter_config,
):
    raw_schedule = build_schedule(
        strategy_config
    )

    limited = apply_rate_limit(
        raw_schedule,
        max_requests=limiter_config[
            "max_requests"
        ],
        window_seconds=limiter_config[
            "window_seconds"
        ],
    )

    accepted = limited["accepted"]

    detection = evaluate_detection(
        accepted
    )

    return {
        "strategy": strategy_name,
        "limiter": limiter_name,

        "raw_polls": len(
            raw_schedule
        ),

        "accepted_polls": len(
            accepted
        ),

        "first_429_time": limited[
            "first_429_time"
        ],

        "first_429_request": limited[
            "first_429_request"
        ],

        **detection,
    }


def format_ms(value):
    if value is None:
        return "-"

    return (
        f"{value * 1000:.0f}ms"
    )


def format_429(result):
    request_number = result[
        "first_429_request"
    ]

    request_time = result[
        "first_429_time"
    ]

    if request_number is None:
        return "NONE"

    return (
        f"#{request_number}"
        f" @ {request_time:.2f}s"
    )


def print_model_results(
    limiter_name,
    limiter_config,
    results,
):
    print()
    print("=" * 88)

    print(
        f"RATE-LIMIT MODEL: "
        f"{limiter_name}"
    )

    print(
        f"Assumption: "
        f"{limiter_config['max_requests']} "
        f"requests / "
        f"{limiter_config['window_seconds']:.0f}s "
        f"rolling window"
    )

    print("=" * 88)

    print(
        f"{'Strategy':<16}"
        f"{'Accepted':>10}"
        f"{'First 429':>19}"
        f"{'Detected':>11}"
        f"{'Missed':>9}"
        f"{'Median':>10}"
        f"{'P95':>10}"
        f"{'Max':>10}"
    )

    print("-" * 88)

    for result in results:
        median = result.get(
            "median_delay"
        )

        p95 = result.get(
            "p95_delay"
        )

        maximum = result.get(
            "max_delay"
        )

        print(
            f"{result['strategy']:<16}"
            f"{result['accepted_polls']:>10}"
            f"{format_429(result):>19}"
            f"{result['detected']:>11}"
            f"{result['missed']:>9}"
            f"{format_ms(median):>10}"
            f"{format_ms(p95):>10}"
            f"{format_ms(maximum):>10}"
        )


def main():
    print("=" * 88)
    print(
        "PROFILEDROP - RATE LIMIT SIMULATOR"
    )
    print("=" * 88)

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

    print(
        f"Release simulation step: "
        f"{RELEASE_STEP * 1000:.0f}ms"
    )

    print()
    print(
        "IMPORTANT: every limiter below is "
        "hypothetical."
    )

    print(
        "We are NOT claiming that Minecraft uses "
        "any of these algorithms."
    )

    print("=" * 88)

    all_results = {}

    for (
        limiter_name,
        limiter_config
    ) in RATE_LIMIT_MODELS.items():

        model_results = []

        for (
            strategy_name,
            strategy_config
        ) in STRATEGIES.items():

            result = simulate(
                strategy_name,
                strategy_config,
                limiter_name,
                limiter_config,
            )

            model_results.append(
                result
            )

        all_results[
            limiter_name
        ] = model_results

        print_model_results(
            limiter_name,
            limiter_config,
            model_results,
        )

    # --------------------------------------------------
    # ROBUSTNESS SUMMARY
    # --------------------------------------------------

    print()
    print("=" * 88)
    print("ROBUSTNESS SUMMARY")
    print("=" * 88)

    print(
        f"{'Strategy':<16}"
        f"{'Models w/o 429':>16}"
        f"{'Worst misses':>15}"
        f"{'Worst P95':>15}"
    )

    print("-" * 88)

    for strategy_name in STRATEGIES:
        strategy_results = []

        for model_results in (
            all_results.values()
        ):
            match = next(
                result
                for result
                in model_results
                if result["strategy"]
                == strategy_name
            )

            strategy_results.append(
                match
            )

        no_429_count = sum(
            1
            for result
            in strategy_results
            if result[
                "first_429_request"
            ]
            is None
        )

        worst_misses = max(
            result["missed"]
            for result
            in strategy_results
        )

        p95_values = [
            result.get(
                "p95_delay"
            )
            for result
            in strategy_results
            if result.get(
                "p95_delay"
            )
            is not None
        ]

        worst_p95 = (
            max(p95_values)
            if p95_values
            else None
        )

        print(
            f"{strategy_name:<16}"
            f"{no_429_count:>16}/4"
            f"{worst_misses:>15}"
            f"{format_ms(worst_p95):>15}"
        )

    print()
    print("=" * 88)
    print("HOW TO READ THIS")
    print("=" * 88)

    print(
        "A strategy that looks extremely fast "
        "but hits simulated 429 almost immediately "
        "is not robust."
    )

    print(
        "A strategy that never hits 429 but has "
        "multi-second detection delay may be too "
        "conservative."
    )

    print(
        "We are looking for a reasonable tradeoff "
        "across MULTIPLE hypothetical limiters."
    )

    print()
    print(
        "The real Minecraft limiter remains unknown."
    )

    print(
        "The two real tests where request #21 "
        "returned 429 are observations only."
    )

    print(
        "Do NOT change production settings from "
        "this simulator alone."
    )

    print()
    print("Real network calls: 0")
    print("Real POST calls: 0")
    print(
        "No Minecraft profile was created."
    )

    print("=" * 88)


if __name__ == "__main__":
    main()
import math
import statistics
from collections import deque


WINDOW_SECONDS = 241.0
REQUEST_LATENCY = 0.185
RELEASE_STEP = 0.050


# ============================================================
# HYPOTHETICAL SERVER RATE-LIMIT MODELS
# ============================================================
#
# These are simulation models only.
#
# We observed HTTP 429 on request #21 in two real tests.
# That does NOT prove any specific rolling-window duration.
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
# CLIENT STRATEGIES
# ============================================================
#
# type = stop_on_429
#   Current V2-like behavior:
#   poll until server says 429, then stop.
#
# type = cooldown_on_429
#   Experimental:
#   after 429, wait cooldown and continue.
#
# type = preventive
#   Experimental:
#   client keeps its own rolling request history and waits
#   BEFORE it would exceed its configured local budget.
#
# IMPORTANT:
# None of these are production recommendations yet.
# ============================================================

STRATEGIES = {
    "V2_STOP": {
        "type": "stop_on_429",
        "interval": 0.100,
    },

    "CD_5s": {
        "type": "cooldown_on_429",
        "interval": 0.100,
        "cooldown": 5.0,
    },

    "CD_10s": {
        "type": "cooldown_on_429",
        "interval": 0.100,
        "cooldown": 10.0,
    },

    "CD_30s": {
        "type": "cooldown_on_429",
        "interval": 0.100,
        "cooldown": 30.0,
    },

    "PREVENT_5s": {
        "type": "preventive",
        "interval": 0.100,
        "local_budget": 19,
        "local_window": 5.0,
    },

    "PREVENT_10s": {
        "type": "preventive",
        "interval": 0.100,
        "local_budget": 19,
        "local_window": 10.0,
    },

    "PREVENT_30s": {
        "type": "preventive",
        "interval": 0.100,
        "local_budget": 19,
        "local_window": 30.0,
    },

    "PREVENT_60s": {
        "type": "preventive",
        "interval": 0.100,
        "local_budget": 19,
        "local_window": 60.0,
    },
}


def percentile(values, p):
    ordered = sorted(values)

    if not ordered:
        return None

    position = (
        len(ordered) - 1
    ) * p

    lower = int(math.floor(position))
    upper = int(math.ceil(position))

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


class RollingWindowLimiter:
    """
    Hypothetical server-side rolling-window limiter.
    """

    def __init__(
        self,
        *,
        max_requests,
        window_seconds,
    ):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.accepted = deque()

    def _expire_old(self, now):
        cutoff = now - self.window_seconds

        while (
            self.accepted
            and self.accepted[0] <= cutoff
        ):
            self.accepted.popleft()

    def allow(self, now):
        self._expire_old(now)

        if (
            len(self.accepted)
            >= self.max_requests
        ):
            return False

        self.accepted.append(now)
        return True


def build_preventive_next_time(
    *,
    now,
    local_history,
    local_budget,
    local_window,
    normal_interval,
):
    """
    Decide the next request time using a local
    rolling-window budget.

    The client intentionally stays one request below
    the hypothetical 20-request observation by using
    a default local budget of 19.

    This is only a simulator.
    """

    cutoff = now - local_window

    while (
        local_history
        and local_history[0] <= cutoff
    ):
        local_history.popleft()

    normal_next = (
        now
        + REQUEST_LATENCY
        + normal_interval
    )

    if len(local_history) < local_budget:
        return normal_next

    oldest = local_history[0]

    budget_next = (
        oldest
        + local_window
        + 0.001
    )

    return max(
        normal_next,
        budget_next,
    )


def simulate_strategy(
    *,
    strategy_name,
    strategy_config,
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

    current_time = 0.0

    accepted_times = []
    attempted_times = []
    rejected_times = []

    local_history = deque()

    stopped = False

    while current_time <= WINDOW_SECONDS:
        attempted_times.append(current_time)

        allowed = limiter.allow(
            current_time
        )

        if allowed:
            accepted_times.append(
                current_time
            )

            if (
                strategy_config["type"]
                == "preventive"
            ):
                local_history.append(
                    current_time
                )

        else:
            rejected_times.append(
                current_time
            )

            if (
                strategy_config["type"]
                == "stop_on_429"
            ):
                stopped = True
                break

            if (
                strategy_config["type"]
                == "cooldown_on_429"
            ):
                current_time += (
                    strategy_config[
                        "cooldown"
                    ]
                )

                continue

        if (
            strategy_config["type"]
            in {
                "stop_on_429",
                "cooldown_on_429",
            }
        ):
            current_time += (
                REQUEST_LATENCY
                + strategy_config[
                    "interval"
                ]
            )

            continue

        if (
            strategy_config["type"]
            == "preventive"
        ):
            current_time = (
                build_preventive_next_time(
                    now=current_time,
                    local_history=local_history,
                    local_budget=strategy_config[
                        "local_budget"
                    ],
                    local_window=strategy_config[
                        "local_window"
                    ],
                    normal_interval=strategy_config[
                        "interval"
                    ],
                )
            )

            continue

        raise ValueError(
            "Unknown strategy type."
        )

    return {
        "strategy": strategy_name,
        "accepted_times": accepted_times,
        "attempted_times": attempted_times,
        "rejected_times": rejected_times,
        "stopped": stopped,
    }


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


def evaluate_detection(
    accepted_times,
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

        poll_time = first_at_or_after(
            accepted_times,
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


def format_ms(value):
    if value is None:
        return "-"

    return f"{value * 1000:.0f}ms"


def print_model(
    limiter_name,
    limiter_config,
    results,
):
    print()
    print("=" * 104)

    print(
        f"SERVER MODEL: {limiter_name} "
        f"({limiter_config['max_requests']} requests / "
        f"{limiter_config['window_seconds']:.0f}s)"
    )

    print("=" * 104)

    print(
        f"{'Strategy':<14}"
        f"{'Attempts':>10}"
        f"{'Accepted':>10}"
        f"{'429s':>8}"
        f"{'Stopped':>10}"
        f"{'Missed':>10}"
        f"{'Median':>11}"
        f"{'P95':>11}"
        f"{'Max':>11}"
    )

    print("-" * 104)

    for result in results:
        detection = result[
            "detection"
        ]

        print(
            f"{result['strategy']:<14}"
            f"{len(result['attempted_times']):>10}"
            f"{len(result['accepted_times']):>10}"
            f"{len(result['rejected_times']):>8}"
            f"{str(result['stopped']):>10}"
            f"{detection['missed']:>10}"
            f"{format_ms(detection.get('median_delay')):>11}"
            f"{format_ms(detection.get('p95_delay')):>11}"
            f"{format_ms(detection.get('max_delay')):>11}"
        )


def main():
    print("=" * 104)
    print(
        "PROFILEDROP - ADAPTIVE RATE LIMIT SIMULATOR"
    )
    print("=" * 104)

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
        "All server rate-limit models are hypothetical."
    )

    print(
        "The real observations only tell us that "
        "request #21 returned HTTP 429 in two tests."
    )

    print("=" * 104)

    all_results = {}

    for (
        limiter_name,
        limiter_config
    ) in RATE_LIMIT_MODELS.items():

        results = []

        for (
            strategy_name,
            strategy_config
        ) in STRATEGIES.items():

            simulation = simulate_strategy(
                strategy_name=strategy_name,
                strategy_config=strategy_config,
                limiter_config=limiter_config,
            )

            simulation["detection"] = (
                evaluate_detection(
                    simulation[
                        "accepted_times"
                    ]
                )
            )

            results.append(
                simulation
            )

        all_results[
            limiter_name
        ] = results

        print_model(
            limiter_name,
            limiter_config,
            results,
        )

    # ========================================================
    # CROSS-MODEL SUMMARY
    # ========================================================

    print()
    print("=" * 104)
    print("CROSS-MODEL ROBUSTNESS")
    print("=" * 104)

    print(
        f"{'Strategy':<14}"
        f"{'No 429':>10}"
        f"{'No stop':>10}"
        f"{'Worst 429':>12}"
        f"{'Worst miss':>12}"
        f"{'Worst P95':>13}"
        f"{'Worst max':>13}"
    )

    print("-" * 104)

    for strategy_name in STRATEGIES:
        matches = []

        for results in (
            all_results.values()
        ):
            match = next(
                result
                for result in results
                if result["strategy"]
                == strategy_name
            )

            matches.append(match)

        no_429 = sum(
            1
            for result in matches
            if not result[
                "rejected_times"
            ]
        )

        no_stop = sum(
            1
            for result in matches
            if not result[
                "stopped"
            ]
        )

        worst_429 = max(
            len(
                result[
                    "rejected_times"
                ]
            )
            for result in matches
        )

        worst_miss = max(
            result["detection"][
                "missed"
            ]
            for result in matches
        )

        p95_values = [
            result["detection"].get(
                "p95_delay"
            )
            for result in matches
            if result["detection"].get(
                "p95_delay"
            )
            is not None
        ]

        max_values = [
            result["detection"].get(
                "max_delay"
            )
            for result in matches
            if result["detection"].get(
                "max_delay"
            )
            is not None
        ]

        worst_p95 = (
            max(p95_values)
            if p95_values
            else None
        )

        worst_max = (
            max(max_values)
            if max_values
            else None
        )

        print(
            f"{strategy_name:<14}"
            f"{no_429:>9}/4"
            f"{no_stop:>9}/4"
            f"{worst_429:>12}"
            f"{worst_miss:>12}"
            f"{format_ms(worst_p95):>13}"
            f"{format_ms(worst_max):>13}"
        )

    print()
    print("=" * 104)
    print("IMPORTANT")
    print("=" * 104)

    print(
        "PREVENT_* strategies try to avoid a 429 "
        "before it happens."
    )

    print(
        "CD_* strategies deliberately model recovery "
        "after a hypothetical 429."
    )

    print(
        "A strategy producing fewer misses but many "
        "429 responses is not automatically better."
    )

    print(
        "A strategy avoiding every 429 but adding "
        "large detection delay is not automatically "
        "better either."
    )

    print()

    print(
        "This experiment does not identify Minecraft's "
        "actual rate-limit algorithm."
    )

    print(
        "Do not change production configuration from "
        "these simulated results alone."
    )

    print()

    print("Real network calls: 0")
    print("Real POST calls: 0")
    print(
        "No Minecraft profile was created."
    )

    print("=" * 104)


if __name__ == "__main__":
    main()
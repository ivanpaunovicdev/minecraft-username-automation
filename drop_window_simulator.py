import math
import statistics


WINDOW_SECONDS = 241.0

# Approximation from our real measurements.
REQUEST_LATENCY = 0.185

# V2 production baseline.
V2_INTERVAL = 0.100

# Experimental strategies.
STRATEGIES = {
    "V2_100ms": {
        "type": "constant",
        "interval": 0.100,
    },
    "V3_75ms": {
        "type": "constant",
        "interval": 0.075,
    },
    "V3_250ms": {
        "type": "constant",
        "interval": 0.250,
    },
    "V3_500ms": {
        "type": "constant",
        "interval": 0.500,
    },
    "V3_BURST_RECOVERY": {
        "type": "burst",
        "fast_interval": 0.075,
        "fast_polls": 15,
        "recovery_interval": 1.000,
        "recovery_polls": 3,
    },
}


def build_constant_schedule(
    *,
    interval,
    window_seconds,
    request_latency,
):
    """
    Sequential request model.

    A new poll can only begin after:
        previous request latency + sleep interval

    Returns poll START times.
    """

    schedule = []

    current_time = 0.0

    while current_time <= window_seconds:
        schedule.append(current_time)

        current_time += (
            request_latency
            + interval
        )

    return schedule


def build_burst_schedule(
    *,
    fast_interval,
    fast_polls,
    recovery_interval,
    recovery_polls,
    window_seconds,
    request_latency,
):
    """
    Experimental burst/recovery model.

    fast_polls requests use fast_interval.

    Then recovery_polls requests use
    recovery_interval.

    Cycle repeats until window expires.
    """

    schedule = []

    current_time = 0.0

    while current_time <= window_seconds:
        for _ in range(fast_polls):
            if current_time > window_seconds:
                return schedule

            schedule.append(current_time)

            current_time += (
                request_latency
                + fast_interval
            )

        for _ in range(recovery_polls):
            if current_time > window_seconds:
                return schedule

            schedule.append(current_time)

            current_time += (
                request_latency
                + recovery_interval
            )

    return schedule


def build_schedule(config):
    if config["type"] == "constant":
        return build_constant_schedule(
            interval=config["interval"],
            window_seconds=WINDOW_SECONDS,
            request_latency=REQUEST_LATENCY,
        )

    if config["type"] == "burst":
        return build_burst_schedule(
            fast_interval=config[
                "fast_interval"
            ],
            fast_polls=config[
                "fast_polls"
            ],
            recovery_interval=config[
                "recovery_interval"
            ],
            recovery_polls=config[
                "recovery_polls"
            ],
            window_seconds=WINDOW_SECONDS,
            request_latency=REQUEST_LATENCY,
        )

    raise ValueError(
        f"Unknown strategy type: "
        f"{config['type']}"
    )


def first_poll_after(
    schedule,
    available_time,
):
    for poll_time in schedule:
        if poll_time >= available_time:
            return poll_time

    return None


def detection_delay(
    schedule,
    available_time,
):
    poll_time = first_poll_after(
        schedule,
        available_time,
    )

    if poll_time is None:
        return None

    return poll_time - available_time


def requests_before_available(
    schedule,
    available_time,
):
    return sum(
        1
        for poll_time in schedule
        if poll_time < available_time
    )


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


def simulate_strategy(
    name,
    config,
):
    schedule = build_schedule(config)

    # Test availability every 10 ms across
    # the complete estimated drop window.
    availability_times = []

    step = 0.010
    current = 0.0

    while current <= WINDOW_SECONDS:
        availability_times.append(
            current
        )

        current += step

    delays = []
    requests_before = []
    missed = 0

    for available_time in availability_times:
        delay = detection_delay(
            schedule,
            available_time,
        )

        if delay is None:
            missed += 1
            continue

        delays.append(delay)

        requests_before.append(
            requests_before_available(
                schedule,
                available_time,
            )
        )

    result = {
        "name": name,
        "schedule": schedule,
        "total_polls": len(schedule),
        "tested_release_times": len(
            availability_times
        ),
        "detected_release_times": len(
            delays
        ),
        "missed_release_times": missed,
    }

    if delays:
        result.update(
            {
                "delay_min": min(delays),
                "delay_median": (
                    statistics.median(
                        delays
                    )
                ),
                "delay_average": (
                    statistics.mean(
                        delays
                    )
                ),
                "delay_p90": percentile(
                    delays,
                    0.90,
                ),
                "delay_p95": percentile(
                    delays,
                    0.95,
                ),
                "delay_max": max(delays),
                "requests_before_median": (
                    statistics.median(
                        requests_before
                    )
                ),
                "requests_before_max": max(
                    requests_before
                ),
            }
        )

    return result


def print_result(result):
    print()
    print("=" * 72)
    print(result["name"])
    print("=" * 72)

    print(
        f"Total scheduled polls:       "
        f"{result['total_polls']}"
    )

    print(
        f"Release times tested:        "
        f"{result['tested_release_times']}"
    )

    print(
        f"Release times detected:      "
        f"{result['detected_release_times']}"
    )

    print(
        f"Release times missed:        "
        f"{result['missed_release_times']}"
    )

    if (
        result["detected_release_times"]
        == 0
    ):
        return

    print()
    print(
        f"Detection delay minimum:     "
        f"{result['delay_min'] * 1000:.2f} ms"
    )

    print(
        f"Detection delay median:      "
        f"{result['delay_median'] * 1000:.2f} ms"
    )

    print(
        f"Detection delay average:     "
        f"{result['delay_average'] * 1000:.2f} ms"
    )

    print(
        f"Detection delay P90:         "
        f"{result['delay_p90'] * 1000:.2f} ms"
    )

    print(
        f"Detection delay P95:         "
        f"{result['delay_p95'] * 1000:.2f} ms"
    )

    print(
        f"Detection delay maximum:     "
        f"{result['delay_max'] * 1000:.2f} ms"
    )

    print()
    print(
        f"Requests before release "
        f"(median): "
        f"{result['requests_before_median']:.0f}"
    )

    print(
        f"Requests before release "
        f"(max):    "
        f"{result['requests_before_max']}"
    )


def main():
    print("=" * 72)
    print(
        "PROFILEDROP - DROP WINDOW SIMULATOR"
    )
    print("=" * 72)

    print("PURE LOCAL SIMULATION")
    print("NO NETWORK")
    print("NO AUTHENTICATION")
    print("NO MINECRAFT REQUESTS")
    print("NO PROFILE CREATION")
    print()

    print(
        f"Window length: "
        f"{WINDOW_SECONDS:.1f} s"
    )

    print(
        f"Assumed GET latency: "
        f"{REQUEST_LATENCY * 1000:.0f} ms"
    )

    print(
        "Release-time simulation step: "
        "10 ms"
    )

    print("=" * 72)

    results = []

    for name, config in STRATEGIES.items():
        result = simulate_strategy(
            name,
            config,
        )

        results.append(result)

        print_result(result)

    print()
    print("=" * 72)
    print("COMPARISON")
    print("=" * 72)

    print(
        "Strategy              "
        "Polls   Median delay   "
        "P95 delay   Max delay"
    )

    print("-" * 72)

    for result in results:
        if (
            result["detected_release_times"]
            == 0
        ):
            continue

        print(
            f"{result['name']:<21}"
            f"{result['total_polls']:>6}   "
            f"{result['delay_median'] * 1000:>9.2f} ms   "
            f"{result['delay_p95'] * 1000:>7.2f} ms   "
            f"{result['delay_max'] * 1000:>7.2f} ms"
        )

    print()
    print("=" * 72)
    print("IMPORTANT")
    print("=" * 72)

    print(
        "This simulator does NOT model the real "
        "Minecraft rate-limit algorithm."
    )

    print(
        "The observed 21st-request 429 is NOT "
        "treated as a confirmed API rule."
    )

    print(
        "Results compare polling schedules only."
    )

    print(
        "No production setting should be changed "
        "from this simulation alone."
    )

    print()
    print("Real network calls: 0")
    print("Real POST calls: 0")
    print(
        "No Minecraft profile was created."
    )

    print("=" * 72)


if __name__ == "__main__":
    main()
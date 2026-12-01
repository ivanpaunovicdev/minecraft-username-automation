import statistics


WINDOW_SECONDS = 241.0
STEP = 0.001


BASE_E4 = (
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
)


def replace_last(schedule, last_poll):
    result = list(schedule)
    result[-1] = last_poll
    return tuple(result)


def redistribute_late(
    *,
    first_late=16.938,
    last_poll=240.500,
):
    """
    Keep the four early E4 polls exactly as-is.

    Redistribute the remaining 16 polls uniformly from
    first_late through last_poll.
    """

    early = (
        0.000,
        0.667,
        1.333,
        2.000,
    )

    late_count = 16

    gap = (
        last_poll - first_late
    ) / (late_count - 1)

    late = tuple(
        first_late + gap * i
        for i in range(late_count)
    )

    return early + late


def detection_delays(schedule):
    """
    For every simulated release time, find the next poll.

    If no poll remains after the release, detection is
    considered missed.
    """

    delays = []
    missed = 0

    steps = int(
        WINDOW_SECONDS / STEP
    ) + 1

    for i in range(steps):
        release = i * STEP

        next_poll = None

        for poll in schedule:
            if poll >= release:
                next_poll = poll
                break

        if next_poll is None:
            missed += 1
            continue

        delays.append(
            next_poll - release
        )

    return delays, missed, steps


def percentile(values, percentile_value):
    if not values:
        return None

    ordered = sorted(values)

    index = (
        (len(ordered) - 1)
        * percentile_value
    )

    lower = int(index)
    upper = min(
        lower + 1,
        len(ordered) - 1,
    )

    fraction = index - lower

    return (
        ordered[lower]
        * (1.0 - fraction)
        + ordered[upper]
        * fraction
    )


def max_gap(schedule):
    return max(
        b - a
        for a, b in zip(
            schedule,
            schedule[1:],
        )
    )


def analyze(name, schedule):
    delays, missed, total = (
        detection_delays(schedule)
    )

    detected = len(delays)

    return {
        "name": name,
        "schedule": schedule,
        "detected": detected,
        "missed": missed,
        "total": total,
        "mean": statistics.mean(delays),
        "median": statistics.median(delays),
        "p90": percentile(delays, 0.90),
        "p95": percentile(delays, 0.95),
        "max_delay": max(delays),
        "max_gap": max_gap(schedule),
        "last_poll": schedule[-1],
    }


def print_result(result):
    print("=" * 78)
    print(result["name"])
    print("=" * 78)

    print(
        f"Last poll:       "
        f"{result['last_poll']:.3f}s"
    )

    print(
        f"Detected:        "
        f"{result['detected']}"
    )

    print(
        f"Missed:          "
        f"{result['missed']}"
    )

    print(
        f"Median delay:    "
        f"{result['median'] * 1000:.2f} ms"
    )

    print(
        f"Average delay:   "
        f"{result['mean'] * 1000:.2f} ms"
    )

    print(
        f"P90 delay:       "
        f"{result['p90'] * 1000:.2f} ms"
    )

    print(
        f"P95 delay:       "
        f"{result['p95'] * 1000:.2f} ms"
    )

    print(
        f"Max delay:       "
        f"{result['max_delay'] * 1000:.2f} ms"
    )

    print(
        f"Max poll gap:    "
        f"{result['max_gap']:.3f}s"
    )

    print()

    print("Schedule:")

    print(
        ", ".join(
            f"{value:.3f}"
            for value
            in result["schedule"]
        )
    )

    print()


def main():
    print("=" * 78)
    print(
        "PROFILEDROP - E4 END-OF-WINDOW OPTIMIZER"
    )
    print("=" * 78)

    print(
        "PURE LOCAL SIMULATION"
    )

    print(
        "NO NETWORK / NO AUTH / NO MINECRAFT API"
    )

    print(
        "NO PROFILE CREATION"
    )

    print()

    candidates = [
        (
            "BASE E4 - 241.000",
            BASE_E4,
        ),
        (
            "LAST POLL 240.900",
            replace_last(
                BASE_E4,
                240.900,
            ),
        ),
        (
            "LAST POLL 240.500",
            replace_last(
                BASE_E4,
                240.500,
            ),
        ),
        (
            "LAST POLL 240.000",
            replace_last(
                BASE_E4,
                240.000,
            ),
        ),
        (
            "REDISTRIBUTED 240.900",
            redistribute_late(
                last_poll=240.900,
            ),
        ),
        (
            "REDISTRIBUTED 240.500",
            redistribute_late(
                last_poll=240.500,
            ),
        ),
        (
            "REDISTRIBUTED 240.000",
            redistribute_late(
                last_poll=240.000,
            ),
        ),
    ]

    results = []

    for name, schedule in candidates:
        assert len(schedule) == 20

        assert all(
            b > a
            for a, b in zip(
                schedule,
                schedule[1:],
            )
        )

        result = analyze(
            name,
            schedule,
        )

        results.append(result)

        print_result(result)

    print("=" * 78)
    print("COMPACT COMPARISON")
    print("=" * 78)

    print(
        f"{'Strategy':<28}"
        f"{'Last':>8}"
        f"{'Miss':>8}"
        f"{'Median':>12}"
        f"{'P95':>12}"
        f"{'MaxGap':>12}"
    )

    print("-" * 80)

    for result in results:
        print(
            f"{result['name']:<28}"
            f"{result['last_poll']:>8.3f}"
            f"{result['missed']:>8}"
            f"{result['median'] * 1000:>11.1f}"
            f"{result['p95'] * 1000:>11.1f}"
            f"{result['max_gap']:>11.3f}"
        )

    print()

    print(
        "NOTE:"
    )

    print(
        "- Every release millisecond is weighted equally."
    )

    print(
        "- This is NOT a success-probability model."
    )

    print(
        "- It makes NO assumption about when Zach "
        "actually becomes available."
    )

    print(
        "- Network latency and competing claimers "
        "are intentionally excluded."
    )

    print(
        "- Frozen V2/V3 folders are untouched."
    )


if __name__ == "__main__":
    main()
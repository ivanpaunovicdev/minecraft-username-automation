import math
import statistics


WINDOW_SECONDS = 241.0
POLL_BUDGET = 20

# Fine-grained simulation of possible release moments.
RELEASE_STEP = 0.010

# Extra importance near the estimated start of the window.
#
# This does NOT mean we know the name will release there.
# It lets us compare schedules under several assumptions.
WEIGHT_MODELS = {
    "UNIFORM": {
        "0_2": 1.0,
        "2_10": 1.0,
        "10_60": 1.0,
        "60_END": 1.0,
    },

    "MILD_START_PRIORITY": {
        "0_2": 4.0,
        "2_10": 2.0,
        "10_60": 1.25,
        "60_END": 1.0,
    },

    "STRONG_START_PRIORITY": {
        "0_2": 10.0,
        "2_10": 4.0,
        "10_60": 1.5,
        "60_END": 1.0,
    },
}


def percentile(values, p):
    if not values:
        return None

    ordered = sorted(values)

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


def uniform_schedule():
    """
    20 polls distributed across the full window,
    including both endpoints.
    """

    spacing = (
        WINDOW_SECONDS
        / (POLL_BUDGET - 1)
    )

    return [
        i * spacing
        for i in range(POLL_BUDGET)
    ]


def front_loaded_schedule():
    """
    Hand-designed schedule with extra density near
    the beginning while preserving coverage later.
    """

    return [
        0.000,
        0.250,
        0.500,
        1.000,
        2.000,
        4.000,
        7.000,
        11.000,
        16.000,
        22.000,
        30.000,
        40.000,
        52.000,
        66.000,
        82.000,
        100.000,
        120.000,
        145.000,
        180.000,
        241.000,
    ]


def moderate_front_loaded_schedule():
    return [
        0.000,
        0.500,
        1.500,
        3.000,
        5.000,
        8.000,
        12.000,
        17.000,
        23.000,
        30.000,
        38.000,
        48.000,
        60.000,
        75.000,
        92.000,
        112.000,
        135.000,
        165.000,
        200.000,
        241.000,
    ]


def geometric_schedule(power):
    """
    Generate a front-loaded schedule using a
    power curve.

    power > 1 gives more density near t=0.
    """

    result = []

    for i in range(POLL_BUDGET):
        fraction = (
            i / (POLL_BUDGET - 1)
        )

        timestamp = (
            WINDOW_SECONDS
            * (fraction ** power)
        )

        result.append(timestamp)

    return result


def hybrid_schedule(
    *,
    early_count,
    early_end,
):
    """
    Split the budget into:

    - an early dense region
    - the remaining full-window region

    Both regions are deterministic.
    """

    if early_count < 2:
        raise ValueError(
            "early_count must be >= 2"
        )

    if early_count >= POLL_BUDGET:
        raise ValueError(
            "early_count must be < POLL_BUDGET"
        )

    early_spacing = (
        early_end
        / (early_count - 1)
    )

    early = [
        i * early_spacing
        for i in range(early_count)
    ]

    remaining_count = (
        POLL_BUDGET - early_count
    )

    late_spacing = (
        WINDOW_SECONDS - early_end
    ) / remaining_count

    late = [
        early_end
        + late_spacing * (i + 1)
        for i in range(
            remaining_count
        )
    ]

    return early + late


def get_weight(
    release_time,
    model,
):
    if release_time <= 2.0:
        return model["0_2"]

    if release_time <= 10.0:
        return model["2_10"]

    if release_time <= 60.0:
        return model["10_60"]

    return model["60_END"]


def first_poll_at_or_after(
    schedule,
    release_time,
):
    left = 0
    right = len(schedule)

    while left < right:
        middle = (
            left + right
        ) // 2

        if (
            schedule[middle]
            < release_time
        ):
            left = middle + 1
        else:
            right = middle

    if left >= len(schedule):
        return None

    return schedule[left]


def evaluate_schedule(
    schedule,
    weight_model,
):
    delays = []

    weighted_delay_sum = 0.0
    weight_sum = 0.0

    misses = 0

    release_time = 0.0

    while (
        release_time
        <= WINDOW_SECONDS + 1e-9
    ):
        poll_time = (
            first_poll_at_or_after(
                schedule,
                release_time,
            )
        )

        if poll_time is None:
            misses += 1

        else:
            delay = (
                poll_time
                - release_time
            )

            delays.append(delay)

            weight = get_weight(
                release_time,
                weight_model,
            )

            weighted_delay_sum += (
                delay * weight
            )

            weight_sum += weight

        release_time += RELEASE_STEP

    weighted_average = (
        weighted_delay_sum
        / weight_sum
        if weight_sum
        else math.inf
    )

    return {
        "misses": misses,
        "median": (
            statistics.median(delays)
            if delays
            else math.inf
        ),
        "average": (
            statistics.mean(delays)
            if delays
            else math.inf
        ),
        "p95": (
            percentile(delays, 0.95)
            if delays
            else math.inf
        ),
        "max": (
            max(delays)
            if delays
            else math.inf
        ),
        "weighted_average": (
            weighted_average
        ),
    }


def early_detection_table(
    schedule,
):
    releases = [
        0.000,
        0.050,
        0.100,
        0.250,
        0.500,
        0.750,
        1.000,
        1.500,
        2.000,
        3.000,
        5.000,
        7.500,
        10.000,
        15.000,
        30.000,
        60.000,
        120.000,
        180.000,
        240.000,
    ]

    rows = []

    for release_time in releases:
        poll = first_poll_at_or_after(
            schedule,
            release_time,
        )

        if poll is None:
            delay = None
        else:
            delay = (
                poll - release_time
            )

        rows.append(
            (
                release_time,
                poll,
                delay,
            )
        )

    return rows


def format_seconds(value):
    if value is None:
        return "MISS"

    if math.isinf(value):
        return "INF"

    if value < 1.0:
        return (
            f"{value * 1000:.0f}ms"
        )

    return f"{value:.2f}s"


def schedule_gap_stats(
    schedule,
):
    gaps = [
        schedule[i + 1]
        - schedule[i]
        for i in range(
            len(schedule) - 1
        )
    ]

    return {
        "min": min(gaps),
        "median": statistics.median(
            gaps
        ),
        "max": max(gaps),
    }


def main():
    print("=" * 100)
    print(
        "PROFILEDROP - TWENTY POLL OPTIMIZER"
    )
    print("=" * 100)

    print("PURE LOCAL SIMULATION")
    print("NO NETWORK")
    print("NO AUTHENTICATION")
    print("NO MINECRAFT REQUESTS")
    print("NO PROFILE CREATION")

    print()

    print(
        f"Window: {WINDOW_SECONDS:.1f}s"
    )

    print(
        f"Poll budget: {POLL_BUDGET}"
    )

    print(
        f"Release simulation step: "
        f"{RELEASE_STEP * 1000:.0f}ms"
    )

    print()

    print(
        "IMPORTANT:"
    )

    print(
        "20 polls is treated as a conservative "
        "simulation budget."
    )

    print(
        "This does NOT prove the exact server-side "
        "rate-limit algorithm."
    )

    print("=" * 100)

    schedules = {
        "UNIFORM": (
            uniform_schedule()
        ),

        "FRONT_LOADED": (
            front_loaded_schedule()
        ),

        "MODERATE": (
            moderate_front_loaded_schedule()
        ),

        "POWER_1.25": (
            geometric_schedule(1.25)
        ),

        "POWER_1.50": (
            geometric_schedule(1.50)
        ),

        "POWER_2.00": (
            geometric_schedule(2.00)
        ),

        "HYBRID_5_5S": (
            hybrid_schedule(
                early_count=5,
                early_end=5.0,
            )
        ),

        "HYBRID_6_10S": (
            hybrid_schedule(
                early_count=6,
                early_end=10.0,
            )
        ),

        "HYBRID_8_20S": (
            hybrid_schedule(
                early_count=8,
                early_end=20.0,
            )
        ),
    }

    # Validate every schedule.
    for name, schedule in schedules.items():
        if len(schedule) != POLL_BUDGET:
            raise RuntimeError(
                f"{name}: invalid poll count"
            )

        if schedule != sorted(schedule):
            raise RuntimeError(
                f"{name}: schedule not sorted"
            )

        if schedule[0] < 0:
            raise RuntimeError(
                f"{name}: negative timestamp"
            )

        if schedule[-1] > WINDOW_SECONDS:
            raise RuntimeError(
                f"{name}: exceeds window"
            )

    # --------------------------------------------------------
    # SCHEDULES
    # --------------------------------------------------------

    print()
    print("=" * 100)
    print("POLL SCHEDULES")
    print("=" * 100)

    for name, schedule in schedules.items():
        gaps = schedule_gap_stats(
            schedule
        )

        print()
        print(name)
        print("-" * 100)

        print(
            "Times: "
            + ", ".join(
                f"{value:.3f}"
                for value in schedule
            )
        )

        print(
            "Gap min / median / max: "
            f"{format_seconds(gaps['min'])} / "
            f"{format_seconds(gaps['median'])} / "
            f"{format_seconds(gaps['max'])}"
        )

    # --------------------------------------------------------
    # WEIGHTED EVALUATION
    # --------------------------------------------------------

    print()
    print("=" * 100)
    print("WEIGHTED EVALUATION")
    print("=" * 100)

    for (
        weight_name,
        weight_model
    ) in WEIGHT_MODELS.items():

        print()
        print(
            f"WEIGHT MODEL: {weight_name}"
        )

        print("-" * 100)

        print(
            f"{'Schedule':<18}"
            f"{'Miss':>7}"
            f"{'Median':>11}"
            f"{'Avg':>11}"
            f"{'P95':>11}"
            f"{'Max':>11}"
            f"{'Weighted':>12}"
        )

        print("-" * 100)

        ranked = []

        for (
            schedule_name,
            schedule
        ) in schedules.items():

            result = evaluate_schedule(
                schedule,
                weight_model,
            )

            ranked.append(
                (
                    result[
                        "weighted_average"
                    ],
                    schedule_name,
                    result,
                )
            )

        ranked.sort(
            key=lambda item: item[0]
        )

        for (
            _,
            schedule_name,
            result
        ) in ranked:

            print(
                f"{schedule_name:<18}"
                f"{result['misses']:>7}"
                f"{format_seconds(result['median']):>11}"
                f"{format_seconds(result['average']):>11}"
                f"{format_seconds(result['p95']):>11}"
                f"{format_seconds(result['max']):>11}"
                f"{format_seconds(result['weighted_average']):>12}"
            )

    # --------------------------------------------------------
    # EARLY RELEASE DETAIL
    # --------------------------------------------------------

    print()
    print("=" * 100)
    print("EARLY / IMPORTANT RELEASE DETAIL")
    print("=" * 100)

    for (
        schedule_name,
        schedule
    ) in schedules.items():

        print()
        print(schedule_name)
        print("-" * 100)

        print(
            f"{'Release':>12}"
            f"{'Next poll':>14}"
            f"{'Delay':>12}"
        )

        print("-" * 38)

        for (
            release_time,
            poll,
            delay
        ) in early_detection_table(
            schedule
        ):

            release_text = (
                f"+{release_time:.3f}s"
            )

            poll_text = (
                "MISS"
                if poll is None
                else f"+{poll:.3f}s"
            )

            print(
                f"{release_text:>12}"
                f"{poll_text:>14}"
                f"{format_seconds(delay):>12}"
            )

    # --------------------------------------------------------
    # FIRST 10 SECONDS
    # --------------------------------------------------------

    print()
    print("=" * 100)
    print("FIRST 10 SECOND COVERAGE")
    print("=" * 100)

    print(
        f"{'Schedule':<18}"
        f"{'Polls <=2s':>12}"
        f"{'Polls <=5s':>12}"
        f"{'Polls <=10s':>13}"
        f"{'Remaining':>12}"
    )

    print("-" * 100)

    for (
        schedule_name,
        schedule
    ) in schedules.items():

        by_2 = sum(
            value <= 2.0
            for value in schedule
        )

        by_5 = sum(
            value <= 5.0
            for value in schedule
        )

        by_10 = sum(
            value <= 10.0
            for value in schedule
        )

        remaining = (
            POLL_BUDGET - by_10
        )

        print(
            f"{schedule_name:<18}"
            f"{by_2:>12}"
            f"{by_5:>12}"
            f"{by_10:>13}"
            f"{remaining:>12}"
        )

    print()
    print("=" * 100)
    print("HOW TO INTERPRET")
    print("=" * 100)

    print(
        "UNIFORM protects the whole 241-second window "
        "but reacts slowly near the beginning."
    )

    print(
        "Highly front-loaded schedules react faster "
        "near +0s but create larger blind gaps later."
    )

    print(
        "Weighted results depend on the assumed "
        "importance of early release times."
    )

    print(
        "They are NOT probabilities and they do not "
        "prove when Zach will become available."
    )

    print()

    print(
        "Do not modify production V2 from this "
        "simulation alone."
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
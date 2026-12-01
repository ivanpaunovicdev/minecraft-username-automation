import math
import statistics


WINDOW_SECONDS = 241.0
POLL_BUDGET = 20
EARLY_END = 2.0

# Fine enough for comparing schedules locally.
RELEASE_STEP = 0.010

# We will test different numbers of polls deliberately
# reserved for the first 2 seconds.
EARLY_POLL_COUNTS = [
    3,
    4,
    5,
    6,
    7,
]

# Candidate shapes for the early region.
#
# power = 1.0 -> evenly spaced
# power > 1.0 -> more density near t=0
EARLY_POWERS = [
    1.0,
    1.25,
    1.5,
    2.0,
    2.5,
    3.0,
]

# Candidate shapes for the remaining region.
#
# 1.0 is uniform.
# Slightly >1 keeps somewhat more density closer
# to the beginning.
LATE_POWERS = [
    1.0,
    1.05,
    1.10,
    1.20,
    1.30,
    1.50,
]


def percentile(values, p):
    if not values:
        return math.inf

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


def generate_early_polls(
    count,
    power,
):
    """
    Generate exactly `count` polls between
    0 and EARLY_END, inclusive.
    """

    if count < 2:
        raise ValueError(
            "Early count must be >= 2."
        )

    result = []

    for index in range(count):
        fraction = (
            index / (count - 1)
        )

        timestamp = (
            EARLY_END
            * (fraction ** power)
        )

        result.append(timestamp)

    return result


def generate_late_polls(
    count,
    power,
):
    """
    Generate `count` polls strictly after EARLY_END,
    ending exactly at WINDOW_SECONDS.
    """

    if count <= 0:
        return []

    span = (
        WINDOW_SECONDS
        - EARLY_END
    )

    result = []

    for index in range(1, count + 1):
        fraction = (
            index / count
        )

        timestamp = (
            EARLY_END
            + span
            * (fraction ** power)
        )

        result.append(timestamp)

    return result


def build_schedule(
    *,
    early_count,
    early_power,
    late_power,
):
    late_count = (
        POLL_BUDGET
        - early_count
    )

    early = generate_early_polls(
        early_count,
        early_power,
    )

    late = generate_late_polls(
        late_count,
        late_power,
    )

    schedule = (
        early + late
    )

    if len(schedule) != POLL_BUDGET:
        raise RuntimeError(
            "Invalid schedule length."
        )

    if schedule != sorted(schedule):
        raise RuntimeError(
            "Schedule is not sorted."
        )

    return schedule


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


def get_gaps(schedule):
    return [
        schedule[index + 1]
        - schedule[index]
        for index in range(
            len(schedule) - 1
        )
    ]


def get_early_gaps(schedule):
    early = [
        value
        for value in schedule
        if value <= EARLY_END
    ]

    return get_gaps(early)


def get_late_gaps(schedule):
    """
    Include the boundary from EARLY_END to
    the first poll after EARLY_END.
    """

    late = [
        EARLY_END
    ]

    late.extend(
        value
        for value in schedule
        if value > EARLY_END
    )

    return get_gaps(late)


def evaluate_region(
    schedule,
    start,
    end,
):
    """
    Evaluate detection delay inside one exact region.

    Uses integer step indexes instead of repeatedly
    adding RELEASE_STEP to avoid floating-point drift
    beyond the requested end boundary.
    """

    delays = []
    misses = 0

    step_count = int(
        round(
            (end - start)
            / RELEASE_STEP
        )
    )

    for step in range(
        step_count + 1
    ):
        release_time = (
            start
            + step * RELEASE_STEP
        )

        # Floating-point boundary protection.
        if release_time > end:
            release_time = end

        poll = first_poll_at_or_after(
            schedule,
            release_time,
        )

        if poll is None:
            misses += 1

        else:
            delay = (
                poll - release_time
            )

            # Very small negative values can appear
            # because of floating-point representation.
            if (
                delay < 0
                and abs(delay) < 1e-9
            ):
                delay = 0.0

            delays.append(delay)

    if not delays:
        return {
            "misses": misses,
            "average": math.inf,
            "median": math.inf,
            "p95": math.inf,
            "max": math.inf,
        }

    return {
        "misses": misses,
        "average": statistics.mean(
            delays
        ),
        "median": statistics.median(
            delays
        ),
        "p95": percentile(
            delays,
            0.95,
        ),
        "max": max(delays),
    }


def evaluate_schedule(schedule):
    early = evaluate_region(
        schedule,
        0.0,
        EARLY_END,
    )

    full = evaluate_region(
        schedule,
        0.0,
        WINDOW_SECONDS,
    )

    late = evaluate_region(
        schedule,
        EARLY_END,
        WINDOW_SECONDS,
    )

    early_gaps = get_early_gaps(
        schedule
    )

    late_gaps = get_late_gaps(
        schedule
    )

    return {
        "early": early,
        "late": late,
        "full": full,

        "early_gap_max": (
            max(early_gaps)
            if early_gaps
            else math.inf
        ),

        "late_gap_max": (
            max(late_gaps)
            if late_gaps
            else math.inf
        ),

        "full_gap_max": max(
            get_gaps(schedule)
        ),
    }


def dominates(a, b):
    """
    Pareto dominance.

    A dominates B if A is no worse in every
    selected metric and strictly better in at
    least one.
    """

    a_metrics = [
        a["metrics"]["early"]["max"],
        a["metrics"]["early"]["p95"],
        a["metrics"]["late"]["p95"],
        a["metrics"]["late_gap_max"],
    ]

    b_metrics = [
        b["metrics"]["early"]["max"],
        b["metrics"]["early"]["p95"],
        b["metrics"]["late"]["p95"],
        b["metrics"]["late_gap_max"],
    ]

    no_worse = all(
        x <= y + 1e-12
        for x, y in zip(
            a_metrics,
            b_metrics,
        )
    )

    strictly_better = any(
        x < y - 1e-12
        for x, y in zip(
            a_metrics,
            b_metrics,
        )
    )

    return (
        no_worse
        and strictly_better
    )


def pareto_front(candidates):
    result = []

    for candidate in candidates:
        dominated = False

        for other in candidates:
            if other is candidate:
                continue

            if dominates(
                other,
                candidate,
            ):
                dominated = True
                break

        if not dominated:
            result.append(candidate)

    return result


def format_time(value):
    if value is None:
        return "-"

    if math.isinf(value):
        return "INF"

    if value < 1.0:
        return (
            f"{value * 1000:.0f}ms"
        )

    return f"{value:.2f}s"


def schedule_string(schedule):
    return ", ".join(
        f"{value:.3f}"
        for value in schedule
    )


def candidate_label(candidate):
    return (
        f"E{candidate['early_count']}"
        f"-EP{candidate['early_power']:.2f}"
        f"-LP{candidate['late_power']:.2f}"
    )


def print_candidate(candidate):
    metrics = candidate[
        "metrics"
    ]

    print(
        candidate_label(candidate)
    )

    print(
        "  schedule: "
        + schedule_string(
            candidate["schedule"]
        )
    )

    print(
        "  early max / P95 / avg: "
        f"{format_time(metrics['early']['max'])} / "
        f"{format_time(metrics['early']['p95'])} / "
        f"{format_time(metrics['early']['average'])}"
    )

    print(
        "  late  max / P95 / avg: "
        f"{format_time(metrics['late']['max'])} / "
        f"{format_time(metrics['late']['p95'])} / "
        f"{format_time(metrics['late']['average'])}"
    )

    print(
        "  gap early / late / full: "
        f"{format_time(metrics['early_gap_max'])} / "
        f"{format_time(metrics['late_gap_max'])} / "
        f"{format_time(metrics['full_gap_max'])}"
    )


def main():
    print("=" * 104)
    print(
        "PROFILEDROP - CONSTRAINED POLL OPTIMIZER"
    )
    print("=" * 104)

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
        f"Early priority region: "
        f"0-{EARLY_END:.1f}s"
    )

    print(
        f"Release step: "
        f"{RELEASE_STEP * 1000:.0f}ms"
    )

    print()

    print(
        "The optimizer searches deterministic "
        "candidate schedules."
    )

    print(
        "It does NOT call Minecraft or estimate "
        "claim probability."
    )

    print("=" * 104)

    candidates = []

    # ========================================================
    # GENERATE ALL CANDIDATES
    # ========================================================

    for early_count in (
        EARLY_POLL_COUNTS
    ):
        for early_power in (
            EARLY_POWERS
        ):
            for late_power in (
                LATE_POWERS
            ):
                schedule = (
                    build_schedule(
                        early_count=(
                            early_count
                        ),
                        early_power=(
                            early_power
                        ),
                        late_power=(
                            late_power
                        ),
                    )
                )

                metrics = (
                    evaluate_schedule(
                        schedule
                    )
                )

                candidates.append(
                    {
                        "early_count": (
                            early_count
                        ),
                        "early_power": (
                            early_power
                        ),
                        "late_power": (
                            late_power
                        ),
                        "schedule": schedule,
                        "metrics": metrics,
                    }
                )

    print()
    print(
        f"Candidates tested: "
        f"{len(candidates)}"
    )

    # ========================================================
    # BEST PER EARLY-POLL COUNT
    # ========================================================

    print()
    print("=" * 104)
    print(
        "BEST BALANCED CANDIDATE "
        "PER EARLY-POLL COUNT"
    )
    print("=" * 104)

    print(
        f"{'Early':>7}"
        f"{'E max':>10}"
        f"{'E P95':>10}"
        f"{'L P95':>10}"
        f"{'L gap':>10}"
        f"{'Full gap':>11}"
        f"{'EP':>8}"
        f"{'LP':>8}"
    )

    print("-" * 104)

    best_per_count = []

    for early_count in (
        EARLY_POLL_COUNTS
    ):
        group = [
            candidate
            for candidate in candidates
            if candidate[
                "early_count"
            ] == early_count
        ]

        # Experimental compromise score.
        #
        # This is NOT a probability or success score.
        def compromise_score(candidate):
            metrics = candidate[
                "metrics"
            ]

            return (
                metrics[
                    "early"
                ]["max"]
                * 2.0
                +
                metrics[
                    "early"
                ]["p95"]
                * 1.0
                +
                metrics[
                    "late"
                ]["p95"]
                * 0.5
                +
                metrics[
                    "late_gap_max"
                ] * 0.25
            )

        best = min(
            group,
            key=compromise_score,
        )

        best_per_count.append(
            best
        )

        metrics = best[
            "metrics"
        ]

        print(
            f"{early_count:>7}"
            f"{format_time(metrics['early']['max']):>10}"
            f"{format_time(metrics['early']['p95']):>10}"
            f"{format_time(metrics['late']['p95']):>10}"
            f"{format_time(metrics['late_gap_max']):>10}"
            f"{format_time(metrics['full_gap_max']):>11}"
            f"{best['early_power']:>8.2f}"
            f"{best['late_power']:>8.2f}"
        )

    # ========================================================
    # EXACT SCHEDULES FOR THOSE CANDIDATES
    # ========================================================

    print()
    print("=" * 104)
    print(
        "EXACT BEST-PER-COUNT SCHEDULES"
    )
    print("=" * 104)

    for candidate in best_per_count:
        print()
        print_candidate(
            candidate
        )

    # ========================================================
    # PARETO FRONT
    # ========================================================

    pareto = pareto_front(
        candidates
    )

    print()
    print("=" * 104)
    print("PARETO FRONT")
    print("=" * 104)

    print(
        f"Non-dominated candidates: "
        f"{len(pareto)}"
    )

    pareto.sort(
        key=lambda candidate: (
            candidate[
                "metrics"
            ]["early"]["max"],
            candidate[
                "metrics"
            ]["late"]["p95"],
        )
    )

    print()

    print(
        f"{'Candidate':<20}"
        f"{'E max':>10}"
        f"{'E P95':>10}"
        f"{'L P95':>10}"
        f"{'L gap':>10}"
        f"{'Full gap':>11}"
    )

    print("-" * 104)

    for candidate in pareto[:25]:
        metrics = candidate[
            "metrics"
        ]

        print(
            f"{candidate_label(candidate):<20}"
            f"{format_time(metrics['early']['max']):>10}"
            f"{format_time(metrics['early']['p95']):>10}"
            f"{format_time(metrics['late']['p95']):>10}"
            f"{format_time(metrics['late_gap_max']):>10}"
            f"{format_time(metrics['full_gap_max']):>11}"
        )

    # ========================================================
    # REFERENCE SCHEDULE
    # ========================================================

    reference = [
        0.000,
        0.250,
        0.500,
        1.000,
        2.000,
    ]

    remaining = (
        POLL_BUDGET
        - len(reference)
    )

    span = (
        WINDOW_SECONDS
        - EARLY_END
    )

    for index in range(
        1,
        remaining + 1,
    ):
        reference.append(
            EARLY_END
            + span
            * (
                index
                / remaining
            )
        )

    reference_metrics = (
        evaluate_schedule(
            reference
        )
    )

    print()
    print("=" * 104)
    print(
        "REFERENCE: LOCKED FIRST FIVE + "
        "UNIFORM REMAINDER"
    )
    print("=" * 104)

    print(
        "Schedule:"
    )

    print(
        schedule_string(
            reference
        )
    )

    print()

    print(
        "Early max: "
        f"{format_time(reference_metrics['early']['max'])}"
    )

    print(
        "Early P95: "
        f"{format_time(reference_metrics['early']['p95'])}"
    )

    print(
        "Late P95: "
        f"{format_time(reference_metrics['late']['p95'])}"
    )

    print(
        "Late max gap: "
        f"{format_time(reference_metrics['late_gap_max'])}"
    )

    print(
        "Full max gap: "
        f"{format_time(reference_metrics['full_gap_max'])}"
    )

    print()
    print("=" * 104)
    print("SANITY CHECK")
    print("=" * 104)

    print(
        "Expected approximate early max gaps "
        "for evenly spaced early polls:"
    )

    print(
        "E3 ~1.000s"
    )
    print(
        "E4 ~0.667s"
    )
    print(
        "E5 ~0.500s"
    )
    print(
        "E6 ~0.400s"
    )
    print(
        "E7 ~0.333s"
    )

    print()

    print(
        "Reference early max should be "
        "approximately 1.000s."
    )

    print()
    print("=" * 104)
    print("IMPORTANT")
    print("=" * 104)

    print(
        "The compromise score is an experimental "
        "mathematical objective only."
    )

    print(
        "It is NOT a probability of successfully "
        "claiming Zach."
    )

    print(
        "The assumed 20-poll budget remains a "
        "conservative experimental constraint."
    )

    print(
        "No production settings should be changed "
        "from this optimizer alone."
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
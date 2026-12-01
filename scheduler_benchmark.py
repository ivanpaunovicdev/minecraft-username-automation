import time
import statistics
from datetime import datetime, timedelta


ITERATIONS = 30
DELAY_SECONDS = 0.5


def wait_for_target(target):
    """
    Wait until target time and return detection delay in milliseconds.

    Local timing test only.
    No network/API requests are performed.
    """

    while True:
        now = datetime.now()

        remaining = (
            target - now
        ).total_seconds()

        if remaining <= 0:
            detected = now
            break

        # Coarse waiting while relatively far away.
        if remaining > 0.100:
            sleep_for = 0.010

        # Increase precision near the target.
        elif remaining > 0.010:
            sleep_for = 0.001

        # Final approach.
        else:
            sleep_for = 0.0001

        time.sleep(
            min(sleep_for, remaining)
        )

    delay_ms = (
        detected - target
    ).total_seconds() * 1000

    return delay_ms


def percentile(values, percentile_value):
    """
    Simple interpolated percentile calculation.
    """

    ordered = sorted(values)

    position = (
        len(ordered) - 1
    ) * percentile_value

    lower = int(position)
    upper = min(
        lower + 1,
        len(ordered) - 1
    )

    fraction = position - lower

    return (
        ordered[lower]
        + (
            ordered[upper]
            - ordered[lower]
        ) * fraction
    )


def main():
    print("=" * 64)
    print("PROFILEDROP - SCHEDULER BENCHMARK")
    print("=" * 64)
    print("LOCAL TIMING TEST ONLY")
    print("NO NETWORK / NO API REQUESTS")
    print("=" * 64)

    print(f"Iterations:     {ITERATIONS}")
    print(f"Delay/test:     {DELAY_SECONDS:.3f} s")

    print()
    print("Starting benchmark...")
    print()

    delays = []

    for iteration in range(
        1,
        ITERATIONS + 1
    ):
        target = (
            datetime.now()
            + timedelta(
                seconds=DELAY_SECONDS
            )
        )

        delay_ms = wait_for_target(
            target
        )

        delays.append(delay_ms)

        print(
            f"[{iteration:02d}/{ITERATIONS}] "
            f"delay = {delay_ms:.3f} ms"
        )

    minimum = min(delays)
    maximum = max(delays)

    average = statistics.mean(
        delays
    )

    median = statistics.median(
        delays
    )

    p95 = percentile(
        delays,
        0.95
    )

    p99 = percentile(
        delays,
        0.99
    )

    stdev = statistics.pstdev(
        delays
    )

    print()
    print("=" * 64)
    print("BENCHMARK RESULTS")
    print("=" * 64)

    print(
        f"Minimum:        {minimum:.3f} ms"
    )

    print(
        f"Average:        {average:.3f} ms"
    )

    print(
        f"Median:         {median:.3f} ms"
    )

    print(
        f"P95:            {p95:.3f} ms"
    )

    print(
        f"P99:            {p99:.3f} ms"
    )

    print(
        f"Maximum:        {maximum:.3f} ms"
    )

    print(
        f"Std deviation:  {stdev:.3f} ms"
    )

    print("=" * 64)

    # This is only a diagnostic classification.
    # It does not guarantee real network/API latency.
    if maximum < 5:
        print(
            "[PASS] Local scheduler timing "
            "was stable in this run."
        )

    elif p95 < 5:
        print(
            "[WARN] Most timings were stable, "
            "but one or more outliers occurred."
        )

    else:
        print(
            "[WARN] Significant local scheduling "
            "jitter detected."
        )

    print()
    print(
        "NOTE: This measures only local scheduling delay."
    )

    print(
        "It does NOT measure Minecraft API latency, "
        "network latency, or server processing time."
    )

    print("=" * 64)


if __name__ == "__main__":
    main()
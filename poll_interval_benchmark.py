import statistics
import time

import requests

from config import TARGET_NAME
from preauth import build_session, AuthStatus
from profile_state import get_profile_state
from availability_check import check_availability


INTERVALS = [
    0.100,
    0.075,
    0.050,
]

SAMPLES_PER_INTERVAL = 10
COOLDOWN_BETWEEN_GROUPS = 3.0


def ms(seconds):
    return seconds * 1000.0


def percentile(values, p):
    values = sorted(values)

    if not values:
        return None

    position = (len(values) - 1) * p
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)

    fraction = position - lower

    return (
        values[lower]
        + (values[upper] - values[lower])
        * fraction
    )


def print_group_summary(
    interval,
    request_times,
    statuses,
):
    print()
    print("-" * 72)
    print(
        f"INTERVAL: {interval * 1000:.0f} ms"
    )
    print("-" * 72)

    if not request_times:
        print("No successful timing samples.")
        return None

    median_request = statistics.median(
        request_times
    )

    average_request = statistics.mean(
        request_times
    )

    p90_request = percentile(
        request_times,
        0.90,
    )

    effective_median = (
        median_request
        + interval * 1000.0
    )

    effective_average = (
        average_request
        + interval * 1000.0
    )

    median_frequency = (
        1000.0 / effective_median
    )

    average_frequency = (
        1000.0 / effective_average
    )

    rate_limits = statuses.count(
        "RATE_LIMITED"
    )

    errors = sum(
        1
        for status in statuses
        if status not in {
            "DUPLICATE",
            "AVAILABLE",
        }
    )

    print(
        f"Samples:              "
        f"{len(request_times)}"
    )

    print(
        f"GET minimum:          "
        f"{min(request_times):.2f} ms"
    )

    print(
        f"GET median:           "
        f"{median_request:.2f} ms"
    )

    print(
        f"GET average:          "
        f"{average_request:.2f} ms"
    )

    print(
        f"GET P90:              "
        f"{p90_request:.2f} ms"
    )

    print(
        f"GET maximum:          "
        f"{max(request_times):.2f} ms"
    )

    print(
        f"Effective median:     "
        f"{effective_median:.2f} ms"
    )

    print(
        f"Effective average:    "
        f"{effective_average:.2f} ms"
    )

    print(
        f"Median frequency:     "
        f"{median_frequency:.2f} polls/sec"
    )

    print(
        f"Average frequency:    "
        f"{average_frequency:.2f} polls/sec"
    )

    print(
        f"Rate limits:          "
        f"{rate_limits}"
    )

    print(
        f"Unexpected errors:    "
        f"{errors}"
    )

    return {
        "interval": interval,
        "median": median_request,
        "average": average_request,
        "p90": p90_request,
        "effective_median": effective_median,
        "effective_average": effective_average,
        "median_frequency": median_frequency,
        "average_frequency": average_frequency,
        "rate_limits": rate_limits,
        "errors": errors,
    }


def main():
    print("=" * 72)
    print(
        "PROFILEDROP - POLL INTERVAL "
        "EXPERIMENT"
    )
    print("=" * 72)

    print(f"TARGET: {TARGET_NAME}")

    print(
        "INTERVALS: "
        + ", ".join(
            f"{value * 1000:.0f} ms"
            for value in INTERVALS
        )
    )

    print(
        f"SAMPLES PER INTERVAL: "
        f"{SAMPLES_PER_INTERVAL}"
    )

    print()
    print("READ ONLY")
    print("NO CLAIM TRANSPORT")
    print("NO PROFILE-CREATION POST")
    print("=" * 72)

    # --------------------------------------------------
    # AUTH
    # --------------------------------------------------

    print()
    print("[1] AUTHENTICATION")
    print("-" * 72)

    auth_result = build_session()

    if (
        not isinstance(auth_result, dict)
        or auth_result.get("status")
        != AuthStatus.READY
    ):
        print("STOP: Authentication not ready.")
        return

    minecraft_session = auth_result.get(
        "session"
    )

    if (
        not isinstance(
            minecraft_session,
            dict,
        )
        or not minecraft_session.get(
            "minecraft_token"
        )
    ):
        print(
            "STOP: Minecraft token missing."
        )
        return

    # --------------------------------------------------
    # PROFILE GUARD
    # --------------------------------------------------

    print()
    print("[2] PROFILE GUARD")
    print("-" * 72)

    profile_result = get_profile_state(
        minecraft_session
    )

    if not isinstance(
        profile_result,
        dict,
    ):
        print("STOP: Invalid profile result.")
        return

    profile_status = profile_result.get(
        "status"
    )

    print(
        f"Profile status: "
        f"{profile_status}"
    )

    if profile_status != "NO_PROFILE":
        print(
            "STOP: Benchmark requires "
            "NO_PROFILE."
        )
        return

    # --------------------------------------------------
    # BENCHMARK
    # --------------------------------------------------

    print()
    print("[3] INTERVAL BENCHMARK")
    print("-" * 72)

    http_session = requests.Session()

    summaries = []

    try:
        for group_index, interval in enumerate(
            INTERVALS,
            start=1,
        ):
            print()
            print("=" * 72)

            print(
                f"GROUP {group_index}/"
                f"{len(INTERVALS)}"
            )

            print(
                f"WAIT INTERVAL: "
                f"{interval * 1000:.0f} ms"
            )

            print("=" * 72)

            request_times = []
            statuses = []

            for sample in range(
                1,
                SAMPLES_PER_INTERVAL + 1,
            ):
                started = time.perf_counter()

                result = check_availability(
                    minecraft_session,
                    TARGET_NAME,
                    http_get=http_session.get,
                )

                elapsed = ms(
                    time.perf_counter()
                    - started
                )

                statuses.append(result)

                print(
                    f"Sample {sample:02d}: "
                    f"{elapsed:8.2f} ms"
                    f" | {result}"
                )

                if result in {
                    "DUPLICATE",
                    "AVAILABLE",
                }:
                    request_times.append(
                        elapsed
                    )

                if result == "AVAILABLE":
                    print()
                    print(
                        "Target reports AVAILABLE."
                    )
                    print(
                        "Stopping benchmark."
                    )
                    print(
                        "NO claim request will "
                        "be sent."
                    )
                    break

                if result == "RATE_LIMITED":
                    print()
                    print(
                        "RATE LIMIT DETECTED."
                    )
                    print(
                        "Stopping experiment "
                        "immediately."
                    )
                    break

                if result not in {
                    "DUPLICATE",
                    "AVAILABLE",
                }:
                    print()
                    print(
                        "Unexpected availability "
                        "result."
                    )
                    print(
                        "Stopping experiment."
                    )
                    break

                if (
                    sample
                    < SAMPLES_PER_INTERVAL
                ):
                    time.sleep(interval)

            summary = print_group_summary(
                interval,
                request_times,
                statuses,
            )

            if summary is not None:
                summaries.append(summary)

            if (
                "RATE_LIMITED" in statuses
                or any(
                    status
                    not in {
                        "DUPLICATE",
                        "AVAILABLE",
                    }
                    for status in statuses
                )
                or "AVAILABLE" in statuses
            ):
                break

            if (
                group_index
                < len(INTERVALS)
            ):
                print()
                print(
                    f"Cooldown "
                    f"{COOLDOWN_BETWEEN_GROUPS:.1f}s..."
                )

                time.sleep(
                    COOLDOWN_BETWEEN_GROUPS
                )

    finally:
        http_session.close()

    # --------------------------------------------------
    # COMPARISON
    # --------------------------------------------------

    print()
    print("=" * 72)
    print("COMPARISON")
    print("=" * 72)

    if summaries:
        print(
            "Interval | GET median | "
            "Effective median | Polls/sec | "
            "429"
        )

        print("-" * 72)

        for result in summaries:
            print(
                f"{result['interval'] * 1000:7.0f}ms"
                f" | "
                f"{result['median']:10.2f}ms"
                f" | "
                f"{result['effective_median']:15.2f}ms"
                f" | "
                f"{result['median_frequency']:9.2f}"
                f" | "
                f"{result['rate_limits']}"
            )

    print()
    print("-" * 72)
    print("SAFETY")
    print("-" * 72)

    print(
        "One profile guard was performed."
    )

    print(
        "Availability checks were GET only."
    )

    print(
        "One persistent requests.Session() "
        "was used."
    )

    print(
        "The HTTP session was closed."
    )

    print(
        "No claim transport was imported."
    )

    print(
        "No POST request was sent."
    )

    print(
        "No Minecraft profile was created."
    )

    print("=" * 72)


if __name__ == "__main__":
    main()
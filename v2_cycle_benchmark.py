import statistics
import time

import requests

from config import (
    TARGET_NAME,
    REQUEST_TIMEOUT,
)
from preauth import (
    build_session,
    AuthStatus,
)
from profile_state import get_profile_state
from availability_check import check_availability


SAMPLES = 10
POLL_INTERVAL = 0.10


def to_ms(seconds):
    return seconds * 1000.0


def percentile(values, p):
    ordered = sorted(values)

    if not ordered:
        return None

    index = (len(ordered) - 1) * p
    lower = int(index)
    upper = min(
        lower + 1,
        len(ordered) - 1,
    )

    fraction = index - lower

    return (
        ordered[lower]
        + (
            ordered[upper]
            - ordered[lower]
        )
        * fraction
    )


def print_stats(title, values):
    print()
    print(title)
    print("-" * 72)

    if not values:
        print("NO SUCCESSFUL SAMPLES")
        return

    print(
        f"Samples:  {len(values)}"
    )
    print(
        f"Minimum:  {min(values):.2f} ms"
    )
    print(
        f"Median:   "
        f"{statistics.median(values):.2f} ms"
    )
    print(
        f"Average:  "
        f"{statistics.mean(values):.2f} ms"
    )
    print(
        f"P90:      "
        f"{percentile(values, 0.90):.2f} ms"
    )
    print(
        f"Maximum:  {max(values):.2f} ms"
    )


def main():
    print("=" * 72)
    print(
        "PROFILEDROP - V2 SESSION "
        "CYCLE BENCHMARK"
    )
    print("=" * 72)
    print(f"TARGET: {TARGET_NAME}")
    print("READ ONLY")
    print(
        "ONE PROFILE GUARD + "
        "PERSISTENT AVAILABILITY SESSION"
    )
    print(
        f"ACTIVE WAIT INTERVAL: "
        f"{POLL_INTERVAL:.2f} s"
    )
    print(
        f"AVAILABILITY SAMPLES: "
        f"{SAMPLES}"
    )
    print("NO CLAIM TRANSPORT")
    print("NO PROFILE-CREATION POST")
    print("=" * 72)

    # ------------------------------------------------
    # AUTH
    # ------------------------------------------------

    print()
    print("[1] AUTHENTICATION")
    print("-" * 72)

    auth_start = time.perf_counter()

    auth_result = build_session()

    auth_elapsed = to_ms(
        time.perf_counter()
        - auth_start
    )

    if (
        not isinstance(auth_result, dict)
        or auth_result.get("status")
        != AuthStatus.READY
    ):
        print(
            "RESULT: AUTHENTICATION "
            "NOT READY"
        )
        return

    minecraft_session = auth_result.get(
        "session"
    )

    if not isinstance(
        minecraft_session,
        dict,
    ):
        print(
            "RESULT: MINECRAFT SESSION "
            "MISSING"
        )
        return

    if not minecraft_session.get(
        "minecraft_token"
    ):
        print(
            "RESULT: MINECRAFT TOKEN "
            "MISSING"
        )
        return

    print(
        f"Benchmark auth total: "
        f"{auth_elapsed:.2f} ms"
    )

    # ------------------------------------------------
    # ACTIVE PROFILE GUARD
    # ------------------------------------------------

    print()
    print("[2] ACTIVE PROFILE GUARD")
    print("-" * 72)

    profile_start = time.perf_counter()

    profile_result = get_profile_state(
        minecraft_session
    )

    profile_elapsed = to_ms(
        time.perf_counter()
        - profile_start
    )

    if not isinstance(
        profile_result,
        dict,
    ):
        print(
            "RESULT: INVALID PROFILE RESULT"
        )
        return

    profile_status = profile_result.get(
        "status"
    )

    print(
        f"Profile guard time: "
        f"{profile_elapsed:.2f} ms"
    )
    print(
        f"Profile status: "
        f"{profile_status}"
    )

    if profile_status != "NO_PROFILE":
        print()
        print(
            "STOP: Expected NO_PROFILE "
            "for this benchmark."
        )
        print(
            "No availability polling "
            "was performed."
        )
        return

    # ------------------------------------------------
    # PERSISTENT SESSION
    # ------------------------------------------------

    print()
    print(
        "[3] PERSISTENT AVAILABILITY POLLING"
    )
    print("-" * 72)

    http_session = requests.Session()

    availability_times = []
    effective_cycles = []
    failures = 0

    try:
        for index in range(
            1,
            SAMPLES + 1,
        ):
            request_start = (
                time.perf_counter()
            )

            result = check_availability(
                minecraft_session,
                TARGET_NAME,
                http_get=http_session.get,
            )

            request_elapsed = to_ms(
                time.perf_counter()
                - request_start
            )

            if result not in {
                "DUPLICATE",
                "AVAILABLE",
            }:
                failures += 1

                print(
                    f"Sample {index:02d}: "
                    f"{request_elapsed:8.2f} ms"
                    f" | {result}"
                    f" | STOP"
                )

                break

            availability_times.append(
                request_elapsed
            )

            # This represents the normal
            # DUPLICATE -> WAIT -> next cycle
            # duration used by the runner.
            effective_elapsed = (
                request_elapsed
                + (
                    POLL_INTERVAL
                    * 1000.0
                )
            )

            effective_cycles.append(
                effective_elapsed
            )

            print(
                f"Sample {index:02d}: "
                f"{request_elapsed:8.2f} ms"
                f" | {result}"
                f" | effective "
                f"{effective_elapsed:8.2f} ms"
            )

            if result == "AVAILABLE":
                print()
                print(
                    "Target reports AVAILABLE."
                )
                print(
                    "Benchmark stopping "
                    "immediately."
                )
                print(
                    "NO claim request will "
                    "be sent."
                )
                break

            if index < SAMPLES:
                time.sleep(
                    POLL_INTERVAL
                )

    finally:
        http_session.close()

    # ------------------------------------------------
    # RESULTS
    # ------------------------------------------------

    print_stats(
        "AVAILABILITY GET RESULTS",
        availability_times,
    )

    print_stats(
        "EFFECTIVE GET + 100ms WAIT",
        effective_cycles,
    )

    print()
    print("=" * 72)
    print("V2 SUMMARY")
    print("=" * 72)

    print(
        f"Successful availability calls: "
        f"{len(availability_times)}"
    )

    print(
        f"Failures: {failures}"
    )

    if availability_times:
        availability_median = (
            statistics.median(
                availability_times
            )
        )

        availability_average = (
            statistics.mean(
                availability_times
            )
        )

        print()
        print(
            f"Availability median: "
            f"{availability_median:.2f} ms"
        )
        print(
            f"Availability average: "
            f"{availability_average:.2f} ms"
        )

    if effective_cycles:
        effective_median = (
            statistics.median(
                effective_cycles
            )
        )

        effective_average = (
            statistics.mean(
                effective_cycles
            )
        )

        median_frequency = (
            1000.0
            / effective_median
        )

        average_frequency = (
            1000.0
            / effective_average
        )

        print()
        print(
            f"Effective median cycle: "
            f"{effective_median:.2f} ms"
        )

        print(
            f"Effective average cycle: "
            f"{effective_average:.2f} ms"
        )

        print()
        print(
            f"Median-derived frequency: "
            f"{median_frequency:.2f} polls/sec"
        )

        print(
            f"Average-derived frequency: "
            f"{average_frequency:.2f} polls/sec"
        )

    print()
    print("-" * 72)
    print("SAFETY")
    print("-" * 72)
    print(
        "One authenticated profile GET "
        "was used as the ACTIVE guard."
    )
    print(
        "Availability polling used one "
        "persistent requests.Session()."
    )
    print(
        "The persistent session was closed "
        "after the benchmark."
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
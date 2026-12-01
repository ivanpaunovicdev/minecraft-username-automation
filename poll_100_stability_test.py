import statistics
import time

import requests

from config import TARGET_NAME
from preauth import build_session, AuthStatus
from profile_state import get_profile_state
from availability_check import check_availability


POLL_INTERVAL = 0.100
MAX_SAMPLES = 40


def to_ms(seconds):
    return seconds * 1000.0


def percentile(values, p):
    ordered = sorted(values)

    if not ordered:
        return None

    position = (len(ordered) - 1) * p
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)

    fraction = position - lower

    return (
        ordered[lower]
        + (
            ordered[upper]
            - ordered[lower]
        )
        * fraction
    )


def main():
    print("=" * 72)
    print("PROFILEDROP - 100ms STABILITY TEST")
    print("=" * 72)
    print(f"TARGET: {TARGET_NAME}")
    print(
        f"POLL INTERVAL: "
        f"{POLL_INTERVAL * 1000:.0f} ms"
    )
    print(f"MAX SAMPLES: {MAX_SAMPLES}")
    print()
    print("READ ONLY")
    print("NO CLAIM TRANSPORT")
    print("NO PROFILE-CREATION POST")
    print("STOPS IMMEDIATELY ON 429 / ERROR / AVAILABLE")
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
        not isinstance(minecraft_session, dict)
        or not minecraft_session.get(
            "minecraft_token"
        )
    ):
        print("STOP: Minecraft token missing.")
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

    if not isinstance(profile_result, dict):
        print("STOP: Invalid profile result.")
        return

    profile_status = profile_result.get(
        "status"
    )

    print(
        f"Profile status: {profile_status}"
    )

    if profile_status != "NO_PROFILE":
        print(
            "STOP: Test requires NO_PROFILE."
        )
        return

    # --------------------------------------------------
    # 100ms STABILITY TEST
    # --------------------------------------------------

    print()
    print("[3] 100ms STABILITY RUN")
    print("-" * 72)

    http_session = requests.Session()

    request_times = []
    rate_limits = 0
    unexpected_errors = 0
    stop_reason = "MAX_SAMPLES_REACHED"

    test_start = time.perf_counter()

    try:
        for sample in range(
            1,
            MAX_SAMPLES + 1,
        ):
            request_start = time.perf_counter()

            result = check_availability(
                minecraft_session,
                TARGET_NAME,
                http_get=http_session.get,
            )

            elapsed = to_ms(
                time.perf_counter()
                - request_start
            )

            if result in {
                "DUPLICATE",
                "AVAILABLE",
            }:
                request_times.append(elapsed)

            print(
                f"Sample {sample:02d}: "
                f"{elapsed:8.2f} ms"
                f" | {result}"
            )

            if result == "AVAILABLE":
                stop_reason = "AVAILABLE"

                print()
                print(
                    "Target reports AVAILABLE."
                )
                print(
                    "Stopping immediately."
                )
                print(
                    "NO claim request will be sent."
                )
                break

            if result == "RATE_LIMITED":
                rate_limits += 1
                stop_reason = "RATE_LIMITED"

                print()
                print(
                    "HTTP 429 RATE LIMIT DETECTED."
                )
                print(
                    "Stopping immediately."
                )
                break

            if result != "DUPLICATE":
                unexpected_errors += 1
                stop_reason = (
                    f"UNEXPECTED_{result}"
                )

                print()
                print(
                    "Unexpected availability result."
                )
                print(
                    "Stopping immediately."
                )
                break

            if sample < MAX_SAMPLES:
                time.sleep(POLL_INTERVAL)

    finally:
        http_session.close()

    total_elapsed = (
        time.perf_counter()
        - test_start
    )

    # --------------------------------------------------
    # RESULTS
    # --------------------------------------------------

    print()
    print("=" * 72)
    print("100ms STABILITY RESULTS")
    print("=" * 72)

    print(
        f"Successful GET samples: "
        f"{len(request_times)}"
    )

    print(
        f"Rate limits:            "
        f"{rate_limits}"
    )

    print(
        f"Unexpected errors:      "
        f"{unexpected_errors}"
    )

    print(
        f"Stop reason:            "
        f"{stop_reason}"
    )

    print(
        f"Total test duration:    "
        f"{total_elapsed:.2f} s"
    )

    if request_times:
        median_get = statistics.median(
            request_times
        )

        average_get = statistics.mean(
            request_times
        )

        p90_get = percentile(
            request_times,
            0.90,
        )

        p95_get = percentile(
            request_times,
            0.95,
        )

        effective_median = (
            median_get
            + POLL_INTERVAL * 1000.0
        )

        effective_average = (
            average_get
            + POLL_INTERVAL * 1000.0
        )

        median_frequency = (
            1000.0 / effective_median
        )

        average_frequency = (
            1000.0 / effective_average
        )

        print()
        print(
            f"GET minimum:            "
            f"{min(request_times):.2f} ms"
        )

        print(
            f"GET median:             "
            f"{median_get:.2f} ms"
        )

        print(
            f"GET average:            "
            f"{average_get:.2f} ms"
        )

        print(
            f"GET P90:                "
            f"{p90_get:.2f} ms"
        )

        print(
            f"GET P95:                "
            f"{p95_get:.2f} ms"
        )

        print(
            f"GET maximum:            "
            f"{max(request_times):.2f} ms"
        )

        print()
        print(
            f"Effective median cycle: "
            f"{effective_median:.2f} ms"
        )

        print(
            f"Effective average cycle:"
            f" {effective_average:.2f} ms"
        )

        print(
            f"Median frequency:       "
            f"{median_frequency:.2f} polls/sec"
        )

        print(
            f"Average frequency:      "
            f"{average_frequency:.2f} polls/sec"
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
        "One persistent requests.Session() was used."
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
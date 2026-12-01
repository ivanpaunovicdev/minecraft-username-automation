import statistics
import time

import requests

from config import REQUEST_TIMEOUT
from preauth import build_session, AuthStatus


PROFILE_URL = (
    "https://api.minecraftservices.com/"
    "minecraft/profile"
)

# Deliberately conservative.
# This is a latency diagnostic, NOT a load test.
SAMPLE_COUNT = 10
DELAY_BETWEEN_SAMPLES = 2.0


def measure_request(
    minecraft_token,
):
    start_ns = time.perf_counter_ns()

    try:
        response = requests.get(
            PROFILE_URL,
            headers={
                "Authorization": (
                    f"Bearer {minecraft_token}"
                ),
                "Accept": "application/json",
            },
            timeout=REQUEST_TIMEOUT,
        )

    except requests.exceptions.Timeout:
        elapsed_ms = (
            time.perf_counter_ns() - start_ns
        ) / 1_000_000

        return {
            "status": "TIMEOUT",
            "elapsed_ms": elapsed_ms,
            "http_status": None,
        }

    except requests.exceptions.ConnectionError:
        elapsed_ms = (
            time.perf_counter_ns() - start_ns
        ) / 1_000_000

        return {
            "status": "CONNECTION_ERROR",
            "elapsed_ms": elapsed_ms,
            "http_status": None,
        }

    except requests.RequestException:
        elapsed_ms = (
            time.perf_counter_ns() - start_ns
        ) / 1_000_000

        return {
            "status": "REQUEST_ERROR",
            "elapsed_ms": elapsed_ms,
            "http_status": None,
        }

    elapsed_ms = (
        time.perf_counter_ns() - start_ns
    ) / 1_000_000

    return {
        "status": "OK",
        "elapsed_ms": elapsed_ms,
        "http_status": response.status_code,
    }


def percentile(
    values,
    fraction,
):
    if not values:
        return None

    ordered = sorted(values)

    index = round(
        (len(ordered) - 1) * fraction
    )

    return ordered[index]


def main():
    print("=" * 72)
    print(
        "PROFILEDROP - READ-ONLY LATENCY TEST"
    )
    print("=" * 72)
    print(
        "GET /minecraft/profile ONLY"
    )
    print(
        "NO AVAILABILITY POLLING"
    )
    print(
        "NO PROFILE CREATION"
    )
    print(
        "NO POST REQUESTS"
    )
    print("=" * 72)
    print()

    print(
        "[AUTH] Building Minecraft session..."
    )

    auth_result = build_session()

    if not isinstance(auth_result, dict):
        print(
            "[FAIL] Invalid authentication result."
        )
        return

    if (
        auth_result.get("status")
        != AuthStatus.READY
    ):
        print(
            "[FAIL] Minecraft authentication "
            "is not READY."
        )
        return

    session = auth_result.get("session")

    if not isinstance(session, dict):
        print(
            "[FAIL] Minecraft session missing."
        )
        return

    minecraft_token = session.get(
        "minecraft_token"
    )

    if not minecraft_token:
        print(
            "[FAIL] Minecraft token missing."
        )
        return

    print(
        "[PASS] Minecraft session READY."
    )

    print()
    print(
        f"Samples: {SAMPLE_COUNT}"
    )

    print(
        "Delay between samples: "
        f"{DELAY_BETWEEN_SAMPLES:.1f}s"
    )

    print()

    measurements = []
    failures = 0

    for number in range(
        1,
        SAMPLE_COUNT + 1,
    ):
        result = measure_request(
            minecraft_token
        )

        elapsed_ms = result[
            "elapsed_ms"
        ]

        status = result["status"]
        http_status = result[
            "http_status"
        ]

        if status == "OK":
            measurements.append(
                elapsed_ms
            )

            print(
                f"[{number:02d}/{SAMPLE_COUNT:02d}] "
                f"HTTP {http_status} | "
                f"{elapsed_ms:.2f} ms"
            )

        else:
            failures += 1

            print(
                f"[{number:02d}/{SAMPLE_COUNT:02d}] "
                f"{status} | "
                f"{elapsed_ms:.2f} ms"
            )

        if number < SAMPLE_COUNT:
            time.sleep(
                DELAY_BETWEEN_SAMPLES
            )

    print()
    print("=" * 72)
    print("RESULTS")
    print("=" * 72)

    if not measurements:
        print(
            "No successful measurements."
        )

        print(
            f"Failures: {failures}"
        )

        print("=" * 72)
        return

    minimum = min(measurements)
    maximum = max(measurements)
    average = statistics.mean(
        measurements
    )
    median = statistics.median(
        measurements
    )

    p90 = percentile(
        measurements,
        0.90,
    )

    jitter_range = (
        maximum - minimum
    )

    print(
        f"Successful: "
        f"{len(measurements)}/{SAMPLE_COUNT}"
    )

    print(
        f"Failures:   {failures}"
    )

    print()

    print(
        f"Minimum:    {minimum:.2f} ms"
    )

    print(
        f"Median:     {median:.2f} ms"
    )

    print(
        f"Average:    {average:.2f} ms"
    )

    print(
        f"P90:        {p90:.2f} ms"
    )

    print(
        f"Maximum:    {maximum:.2f} ms"
    )

    print(
        f"Range:      {jitter_range:.2f} ms"
    )

    print()
    print("-" * 72)

    if failures:
        print(
            "[WARN] One or more requests failed."
        )

    if average < 75:
        print(
            "[INFO] Average response latency "
            "is low."
        )

    elif average < 150:
        print(
            "[INFO] Average response latency "
            "is moderate."
        )

    else:
        print(
            "[INFO] Average response latency "
            "is relatively high."
        )

    if jitter_range < 50:
        print(
            "[INFO] Response times are "
            "relatively stable."
        )

    elif jitter_range < 150:
        print(
            "[INFO] Some response-time "
            "variation was observed."
        )

    else:
        print(
            "[INFO] Large response-time "
            "variation was observed."
        )

    print()
    print(
        "NOTE: This measures round-trip time "
        "for authenticated profile GET requests."
    )

    print(
        "It does NOT measure future claim POST "
        "latency or guarantee equivalent timing."
    )

    print()
    print(
        "No availability polling was performed."
    )

    print(
        "No POST request was performed."
    )

    print(
        "No Minecraft profile was created."
    )

    print("=" * 72)


if __name__ == "__main__":
    main()
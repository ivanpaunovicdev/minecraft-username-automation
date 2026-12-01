import statistics
import time

import requests

from config import TARGET_NAME, REQUEST_TIMEOUT
from preauth import build_session, AuthStatus


AVAILABILITY_URL = (
    "https://api.minecraftservices.com/"
    "minecraft/profile/name/{username}/available"
)

SAMPLES = 10
DELAY = 0.50


def ms(seconds):
    return seconds * 1000.0


def percentile(values, p):
    ordered = sorted(values)

    if not ordered:
        return None

    index = (len(ordered) - 1) * p
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)

    fraction = index - lower

    return (
        ordered[lower]
        + (ordered[upper] - ordered[lower])
        * fraction
    )


def print_stats(title, values):
    print()
    print(title)
    print("-" * 72)

    if not values:
        print("NO SUCCESSFUL SAMPLES")
        return

    print(f"Samples:  {len(values)}")
    print(f"Minimum:  {min(values):.2f} ms")
    print(f"Median:   {statistics.median(values):.2f} ms")
    print(f"Average:  {statistics.mean(values):.2f} ms")
    print(f"P90:      {percentile(values, 0.90):.2f} ms")
    print(f"Maximum:  {max(values):.2f} ms")


def run_test(
    *,
    title,
    requester,
    url,
    headers,
):
    print()
    print("=" * 72)
    print(title)
    print("=" * 72)

    timings = []
    failures = 0

    for index in range(1, SAMPLES + 1):
        start = time.perf_counter()

        try:
            response = requester(
                url,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
            )

        except requests.RequestException as exc:
            elapsed = ms(
                time.perf_counter() - start
            )

            failures += 1

            print(
                f"Sample {index:02d}: "
                f"ERROR after {elapsed:.2f} ms | "
                f"{type(exc).__name__}"
            )

            break

        elapsed = ms(
            time.perf_counter() - start
        )

        status = None

        if response.status_code == 200:
            try:
                data = response.json()
                status = data.get("status")
            except ValueError:
                status = "INVALID_JSON"

        print(
            f"Sample {index:02d}: "
            f"{elapsed:8.2f} ms | "
            f"HTTP {response.status_code} | "
            f"{status}"
        )

        if (
            response.status_code == 200
            and status in {
                "DUPLICATE",
                "AVAILABLE",
            }
        ):
            timings.append(elapsed)

        else:
            failures += 1

            print(
                "[STOP] Unexpected response. "
                "Diagnostic stopped."
            )
            break

        if status == "AVAILABLE":
            print(
                "[STOP] Target reports AVAILABLE. "
                "No further requests will be made."
            )
            break

        if index < SAMPLES:
            time.sleep(DELAY)

    print_stats(
        f"{title} RESULTS",
        timings,
    )

    print(f"Failures: {failures}")

    return timings


def main():
    print("=" * 72)
    print("PROFILEDROP - CONNECTION REUSE DIAGNOSTIC")
    print("=" * 72)
    print(f"TARGET: {TARGET_NAME}")
    print("READ ONLY")
    print("AVAILABILITY ENDPOINT ONLY")
    print("NO PROFILE-CREATION POST")
    print("=" * 72)

    print()
    print("[1] AUTHENTICATION")
    print("-" * 72)

    auth_result = build_session()

    if auth_result.get("status") != AuthStatus.READY:
        print("RESULT: AUTHENTICATION NOT READY")
        return

    minecraft_session = auth_result.get("session")

    if not isinstance(minecraft_session, dict):
        print("RESULT: MINECRAFT SESSION MISSING")
        return

    minecraft_token = minecraft_session.get(
        "minecraft_token"
    )

    if not minecraft_token:
        print("RESULT: MINECRAFT TOKEN MISSING")
        return

    print("Authentication: READY")

    url = AVAILABILITY_URL.format(
        username=TARGET_NAME
    )

    headers = {
        "Authorization": (
            f"Bearer {minecraft_token}"
        ),
        "Accept": "application/json",
    }

    # ------------------------------------------------------------
    # TEST A:
    # Existing production-style requests.get()
    # ------------------------------------------------------------

    normal_times = run_test(
        title="TEST A - requests.get()",
        requester=requests.get,
        url=url,
        headers=headers,
    )

    print()
    print(
        "Cooling down for 3 seconds before "
        "the second test..."
    )
    time.sleep(3.0)

    # ------------------------------------------------------------
    # TEST B:
    # Persistent Session / connection reuse
    # ------------------------------------------------------------

    http_session = requests.Session()

    try:
        session_times = run_test(
            title="TEST B - requests.Session().get()",
            requester=http_session.get,
            url=url,
            headers=headers,
        )

    finally:
        http_session.close()

    # ------------------------------------------------------------
    # COMPARISON
    # ------------------------------------------------------------

    print()
    print("=" * 72)
    print("COMPARISON")
    print("=" * 72)

    if normal_times and session_times:
        normal_median = statistics.median(
            normal_times
        )

        session_median = statistics.median(
            session_times
        )

        normal_average = statistics.mean(
            normal_times
        )

        session_average = statistics.mean(
            session_times
        )

        median_saved = (
            normal_median
            - session_median
        )

        average_saved = (
            normal_average
            - session_average
        )

        print(
            f"requests.get median:     "
            f"{normal_median:.2f} ms"
        )

        print(
            f"Session.get median:      "
            f"{session_median:.2f} ms"
        )

        print(
            f"Median difference:       "
            f"{median_saved:+.2f} ms"
        )

        print()

        print(
            f"requests.get average:    "
            f"{normal_average:.2f} ms"
        )

        print(
            f"Session.get average:     "
            f"{session_average:.2f} ms"
        )

        print(
            f"Average difference:      "
            f"{average_saved:+.2f} ms"
        )

        if normal_median > 0:
            improvement = (
                median_saved
                / normal_median
                * 100.0
            )

            print()
            print(
                f"Median improvement:      "
                f"{improvement:+.1f}%"
            )

        print()
        print(
            "NOTE: Positive saved time means "
            "Session.get() was faster."
        )

    else:
        print(
            "Not enough successful samples "
            "for comparison."
        )

    print()
    print("-" * 72)
    print("SAFETY")
    print("-" * 72)
    print(
        "Only authenticated availability "
        "GET requests were used."
    )
    print(
        "No Java profile GET was required."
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
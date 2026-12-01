import statistics
import time

from availability_check import check_availability
from config import TARGET_NAME
from preauth import build_session, AuthStatus
from profile_state import get_profile_state


SAMPLES = 10
POLL_INTERVAL = 0.10


def ms(seconds):
    return seconds * 1000.0


def print_stats(name, values):
    if not values:
        print(f"{name}: NO DATA")
        return

    print(f"{name}:")
    print(f"  Samples:  {len(values)}")
    print(f"  Minimum:  {min(values):.2f} ms")
    print(
        f"  Median:   "
        f"{statistics.median(values):.2f} ms"
    )
    print(
        f"  Average:  "
        f"{statistics.mean(values):.2f} ms"
    )
    print(f"  Maximum:  {max(values):.2f} ms")


def main():
    print("=" * 72)
    print("PROFILEDROP - OPTIMIZED ACTIVE POLLING BENCHMARK")
    print("=" * 72)
    print(f"TARGET: {TARGET_NAME}")
    print("READ ONLY")
    print("NO CLAIM TRANSPORT")
    print("NO PROFILE CREATION POST")
    print("=" * 72)
    print()

    # ------------------------------------------------
    # AUTH
    # ------------------------------------------------

    print("[1] AUTHENTICATION")
    print("-" * 72)

    auth_start = time.perf_counter()

    auth_result = build_session()

    auth_elapsed = (
        time.perf_counter()
        - auth_start
    )

    print(
        f"Authentication time: "
        f"{ms(auth_elapsed):.2f} ms"
    )

    if (
        auth_result.get("status")
        != AuthStatus.READY
    ):
        print()
        print("RESULT: AUTHENTICATION NOT READY")
        return

    session = auth_result.get("session")

    if not isinstance(session, dict):
        print()
        print("RESULT: SESSION MISSING")
        return

    if not session.get("minecraft_token"):
        print()
        print("RESULT: MINECRAFT TOKEN MISSING")
        return

    print("Authentication: READY")
    print()

    # ------------------------------------------------
    # ONE ACTIVE PROFILE GUARD
    # ------------------------------------------------

    print("[2] ACTIVE PROFILE GUARD")
    print("-" * 72)

    guard_start = time.perf_counter()

    profile_result = get_profile_state(
        session
    )

    guard_elapsed = (
        time.perf_counter()
        - guard_start
    )

    profile_status = (
        profile_result.get("status")
        if isinstance(
            profile_result,
            dict,
        )
        else None
    )

    print(
        f"Profile guard time: "
        f"{ms(guard_elapsed):.2f} ms"
    )

    print(
        f"Profile status: "
        f"{profile_status}"
    )

    if profile_status != "NO_PROFILE":
        print()
        print(
            "STOP: Expected NO_PROFILE."
        )
        print(
            "Availability polling was not started."
        )
        return

    print()
    print(
        "[PASS] ACTIVE profile guard confirmed "
        "NO_PROFILE."
    )

    # ------------------------------------------------
    # OPTIMIZED AVAILABILITY POLLING
    # ------------------------------------------------

    print()
    print("[3] AVAILABILITY-ONLY POLLING")
    print("-" * 72)

    availability_times = []
    effective_cycles = []
    failures = 0

    for index in range(
        1,
        SAMPLES + 1,
    ):
        poll_start = time.perf_counter()

        result = check_availability(
            session,
            TARGET_NAME,
        )

        poll_elapsed = (
            time.perf_counter()
            - poll_start
        )

        poll_ms = ms(
            poll_elapsed
        )

        effective_ms = (
            poll_ms
            + (POLL_INTERVAL * 1000.0)
        )

        print(
            f"Poll {index:02d}: "
            f"availability={poll_ms:8.2f} ms | "
            f"status={result}"
        )

        if result == "DUPLICATE":
            availability_times.append(
                poll_ms
            )

            effective_cycles.append(
                effective_ms
            )

        elif result == "AVAILABLE":
            availability_times.append(
                poll_ms
            )

            print()
            print(
                "[INFO] Target currently reports "
                "AVAILABLE."
            )

            print(
                "Benchmark stopping immediately."
            )

            print(
                "NO claim request will be sent."
            )

            break

        else:
            failures += 1

            print(
                "[STOP] Unexpected availability "
                "result."
            )

            break

        if index < SAMPLES:
            time.sleep(
                POLL_INTERVAL
            )

    # ------------------------------------------------
    # RESULTS
    # ------------------------------------------------

    print()
    print("=" * 72)
    print("RESULTS")
    print("=" * 72)

    print(
        f"Profile guard: "
        f"{ms(guard_elapsed):.2f} ms "
        f"(performed once)"
    )

    print()

    print_stats(
        "Availability GET",
        availability_times,
    )

    print()

    print_stats(
        "Effective DUPLICATE cycle "
        "(GET + 100 ms wait)",
        effective_cycles,
    )

    if effective_cycles:
        average_cycle = (
            statistics.mean(
                effective_cycles
            )
        )

        median_cycle = (
            statistics.median(
                effective_cycles
            )
        )

        average_hz = (
            1000.0 / average_cycle
        )

        median_hz = (
            1000.0 / median_cycle
        )

        print()
        print(
            "Approx polling frequency:"
        )

        print(
            f"  From average cycle: "
            f"{average_hz:.2f} polls/sec"
        )

        print(
            f"  From median cycle:  "
            f"{median_hz:.2f} polls/sec"
        )

    print()
    print(
        f"Successful availability samples: "
        f"{len(availability_times)}"
    )

    print(
        f"Failures: "
        f"{failures}"
    )

    print()

    print("-" * 72)
    print("SAFETY")
    print("-" * 72)

    print(
        "Profile GET was performed once."
    )

    print(
        "Availability GETs were read-only."
    )

    print(
        "No claim transport was imported."
    )

    print(
        "No profile-creation POST was sent."
    )

    print(
        "No Java profile was created."
    )

    print("=" * 72)


if __name__ == "__main__":
    main()
import statistics
import time

from availability_check import check_availability
from config import TARGET_NAME
from preauth import build_session, AuthStatus
from profile_state import get_profile_state


SAMPLE_COUNT = 5

# Namerno velika pauza.
# Ovo NIJE polling/load test.
DELAY_BETWEEN_SAMPLES = 3.0

# Trenutna vrednost iz runner.py.
CURRENT_ACTIVE_POLL_INTERVAL = 0.10


def ms_since(start_ns):
    return (
        time.perf_counter_ns() - start_ns
    ) / 1_000_000


def percentile(values, fraction):
    if not values:
        return None

    ordered = sorted(values)

    index = round(
        (len(ordered) - 1) * fraction
    )

    return ordered[index]


def print_stats(label, values):
    if not values:
        print(
            f"{label:<18} No successful samples"
        )
        return

    print(
        f"{label:<18}"
        f"min={min(values):7.2f} ms | "
        f"median={statistics.median(values):7.2f} ms | "
        f"avg={statistics.mean(values):7.2f} ms | "
        f"max={max(values):7.2f} ms"
    )


def main():
    print("=" * 82)
    print(
        "PROFILEDROP - READ-ONLY ACTIVE CYCLE BENCHMARK"
    )
    print("=" * 82)

    print(
        f"TARGET: {TARGET_NAME}"
    )

    print(
        "PROFILE GET + AVAILABILITY GET"
    )

    print(
        "NO CLAIM / NO POST / NO PROFILE CREATION"
    )

    print("=" * 82)
    print()

    # --------------------------------------------------
    # AUTH
    # --------------------------------------------------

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

    if not session.get("minecraft_token"):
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

    print(
        "Current runner sleep after WAIT: "
        f"{CURRENT_ACTIVE_POLL_INTERVAL * 1000:.0f} ms"
    )

    print()

    profile_times = []
    availability_times = []
    cycle_times = []

    successful_cycles = 0
    failed_cycles = 0

    # --------------------------------------------------
    # BENCHMARK
    # --------------------------------------------------

    for number in range(
        1,
        SAMPLE_COUNT + 1,
    ):
        print(
            "-" * 82
        )

        print(
            f"[CYCLE {number}/{SAMPLE_COUNT}]"
        )

        cycle_start = time.perf_counter_ns()

        # ----------------------------------------------
        # PROFILE STATE
        # ----------------------------------------------

        profile_start = time.perf_counter_ns()

        profile_result = get_profile_state(
            session
        )

        profile_ms = ms_since(
            profile_start
        )

        profile_status = None

        if isinstance(
            profile_result,
            dict,
        ):
            profile_status = (
                profile_result.get("status")
            )

        print(
            f"[TIME] Profile state: "
            f"{profile_ms:.2f} ms "
            f"({profile_status})"
        )

        # Match the relevant production condition:
        # availability is only useful here when there
        # is no existing Java profile.

        if profile_status != "NO_PROFILE":
            cycle_ms = ms_since(
                cycle_start
            )

            print(
                "[STOP] Profile state is not "
                "NO_PROFILE."
            )

            print(
                f"[TIME] Partial cycle: "
                f"{cycle_ms:.2f} ms"
            )

            failed_cycles += 1
            break

        # ----------------------------------------------
        # AVAILABILITY
        # ----------------------------------------------

        availability_start = (
            time.perf_counter_ns()
        )

        availability_status = (
            check_availability(
                session,
                TARGET_NAME,
            )
        )

        availability_ms = ms_since(
            availability_start
        )

        cycle_ms = ms_since(
            cycle_start
        )

        print(
            f"[TIME] Availability: "
            f"{availability_ms:.2f} ms "
            f"({availability_status})"
        )

        print(
            f"[TIME] API cycle total: "
            f"{cycle_ms:.2f} ms"
        )

        effective_wait_cycle_ms = (
            cycle_ms
            + (
                CURRENT_ACTIVE_POLL_INTERVAL
                * 1000
            )
        )

        print(
            "[TIME] Approx cycle including "
            f"100 ms WAIT sleep: "
            f"{effective_wait_cycle_ms:.2f} ms"
        )

        # ----------------------------------------------
        # VALID SAMPLE
        # ----------------------------------------------

        if (
            profile_status == "NO_PROFILE"
            and availability_status
            in {
                "DUPLICATE",
                "AVAILABLE",
            }
        ):
            profile_times.append(
                profile_ms
            )

            availability_times.append(
                availability_ms
            )

            cycle_times.append(
                cycle_ms
            )

            successful_cycles += 1

        else:
            failed_cycles += 1

            print(
                "[WARN] Cycle returned a status "
                "outside the normal benchmark path."
            )

            if availability_status in {
                "RATE_LIMITED",
                "AUTH_ERROR",
                "ERROR",
                None,
            }:
                print(
                    "[STOP] Benchmark stopped "
                    "for safety."
                )
                break

        # ----------------------------------------------
        # CONSERVATIVE DELAY
        # ----------------------------------------------

        if number < SAMPLE_COUNT:
            print(
                f"[WAIT] Sleeping "
                f"{DELAY_BETWEEN_SAMPLES:.1f}s..."
            )

            time.sleep(
                DELAY_BETWEEN_SAMPLES
            )

    # --------------------------------------------------
    # RESULTS
    # --------------------------------------------------

    print()
    print("=" * 82)
    print("RESULTS")
    print("=" * 82)

    print(
        f"Successful cycles: "
        f"{successful_cycles}/{SAMPLE_COUNT}"
    )

    print(
        f"Failed cycles:     "
        f"{failed_cycles}"
    )

    print()

    print_stats(
        "Profile GET",
        profile_times,
    )

    print_stats(
        "Availability GET",
        availability_times,
    )

    print_stats(
        "API cycle",
        cycle_times,
    )

    if cycle_times:
        average_cycle = statistics.mean(
            cycle_times
        )

        median_cycle = statistics.median(
            cycle_times
        )

        p90_cycle = percentile(
            cycle_times,
            0.90,
        )

        effective_average = (
            average_cycle
            + (
                CURRENT_ACTIVE_POLL_INTERVAL
                * 1000
            )
        )

        effective_median = (
            median_cycle
            + (
                CURRENT_ACTIVE_POLL_INTERVAL
                * 1000
            )
        )

        theoretical_cycles_per_second = (
            1000 / effective_average
        )

        print()
        print("-" * 82)

        print(
            f"API cycle average:       "
            f"{average_cycle:.2f} ms"
        )

        print(
            f"API cycle median:        "
            f"{median_cycle:.2f} ms"
        )

        print(
            f"API cycle P90:           "
            f"{p90_cycle:.2f} ms"
        )

        print(
            f"Current WAIT sleep:      "
            f"{CURRENT_ACTIVE_POLL_INTERVAL * 1000:.2f} ms"
        )

        print(
            f"Effective avg cycle:     "
            f"{effective_average:.2f} ms"
        )

        print(
            f"Effective median cycle:  "
            f"{effective_median:.2f} ms"
        )

        print(
            "Approx sequential cycles/sec: "
            f"{theoretical_cycles_per_second:.2f}"
        )

        print()
        print(
            "IMPORTANT:"
        )

        print(
            "The cycles/sec value is only an "
            "approximation based on these samples."
        )

        print(
            "It is NOT a recommendation to increase "
            "request frequency."
        )

    print()
    print("=" * 82)

    print(
        "SAFETY:"
    )

    print(
        "- Uses existing profile_state.py GET."
    )

    print(
        "- Uses existing availability_check.py GET."
    )

    print(
        "- Performs only a small number of samples."
    )

    print(
        "- Uses a 3-second delay between samples."
    )

    print(
        "- Does NOT import claim.py."
    )

    print(
        "- Does NOT import live_sender.py."
    )

    print(
        "- Does NOT send POST requests."
    )

    print(
        "- Cannot create a Minecraft profile."
    )

    print("=" * 82)


if __name__ == "__main__":
    main()
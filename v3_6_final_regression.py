import os
import subprocess
import sys
import time


# ============================================================
# V3.6 FINAL REGRESSION SUITE
# ============================================================

TESTS = [
    # --------------------------------------------------------
    # CORE SAFETY / CLAIM
    # --------------------------------------------------------
    "claim_latch_test.py",
    "claim_latch_persistent_test.py",
    "claim_policy_test.py",
    "claim_response_test.py",
    "claim_transport_test.py",
    "claim_outcome_test.py",
    "claim_orchestrator_test.py",

    # --------------------------------------------------------
    # JSON + TRANSIENT AVAILABILITY
    # --------------------------------------------------------
    "json_hardening_test.py",
    "v3_3_transient_availability_test.py",
    "v3_3_availability_transient_classification_test.py",
    "v3_3_runner_transient_slot_test.py",

    # --------------------------------------------------------
    # AMBIGUOUS POST OUTCOMES / VERIFICATION
    # --------------------------------------------------------
    "v3_3_ambiguous_post_exception_test.py",
    "v3_3_ambiguous_no_profile_test.py",
    "v3_3_delayed_verification_test.py",
    "v3_3_verification_retry_boundaries_test.py",
    "v3_4_post_parse_exception_test.py",

    # --------------------------------------------------------
    # LIVE SENDER SAFETY
    # --------------------------------------------------------
    "live_sender_test.py",
    "live_sender_transport_test.py",
    "live_sender_redirect_test.py",

    # --------------------------------------------------------
    # SHARED HTTP SESSION
    # --------------------------------------------------------
    "v3_3_shared_session_wiring_test.py",
    "v3_3_shared_session_production_wiring_test.py",

    # --------------------------------------------------------
    # ENTRYPOINT / STARTUP / PERSISTENT LATCH / PREFLIGHT
    # --------------------------------------------------------
    "runner_v3_persistent_latch_test.py",
    "profiledrop_v3_armed_wiring_test.py",
    "profiledrop_v3_startup_test.py",
    "v3_5_final_preflight_marker_test.py",

    # --------------------------------------------------------
    # LEGACY E4 RUNNER REGRESSION (pinned 241 s window)
    # --------------------------------------------------------
    "runner_v3_test.py",
    "e4_scheduler_test.py",
    "e4_integration_test.py",

    # --------------------------------------------------------
    # V3.6 SCHEDULE BUILDER / CONFIGURED WINDOW COVERAGE
    # --------------------------------------------------------
    "v3_6_schedule_builder_test.py",
    "v3_6_runner_window_coverage_test.py",
    "v3_6_schedule_wiring_preflight_test.py",
]


def print_header():
    print("=" * 80)
    print("PROFILEDROP V3.6 - FINAL REGRESSION GATE")
    print("=" * 80)
    print("LOCAL TEST SUITE ONLY")
    print("NO TEST IS INTENTIONALLY GIVEN NETWORK ACCESS")
    print("NO LIVE CLAIM SHOULD BE PERFORMED")
    print("NO MINECRAFT PROFILE SHOULD BE CREATED")
    print("=" * 80)
    print()


def validate_test_files(base_directory):
    missing = []

    for test_name in TESTS:
        test_path = os.path.join(
            base_directory,
            test_name,
        )

        if not os.path.isfile(test_path):
            missing.append(test_name)

    return missing


def run_test(
    *,
    base_directory,
    test_name,
    index,
    total,
):
    print()
    print("=" * 80)
    print(
        f"[{index:02d}/{total:02d}] "
        f"RUNNING: {test_name}"
    )
    print("=" * 80)

    start = time.perf_counter()

    result = subprocess.run(
        [
            sys.executable,
            test_name,
        ],
        cwd=base_directory,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
    )

    elapsed = time.perf_counter() - start

    output = result.stdout or ""

    print(output, end="")

    if output and not output.endswith("\n"):
        print()

    passed = result.returncode == 0

    print("-" * 80)

    if passed:
        print(
            f"TEST RESULT: PASS "
            f"({elapsed:.3f}s)"
        )

    else:
        print(
            f"TEST RESULT: FAIL "
            f"(exit={result.returncode}, "
            f"{elapsed:.3f}s)"
        )

    print("-" * 80)

    return {
        "name": test_name,
        "passed": passed,
        "returncode": result.returncode,
        "elapsed": elapsed,
    }


def main():
    print_header()

    base_directory = os.path.dirname(
        os.path.abspath(__file__)
    )

    print(
        "Suite directory:"
    )
    print(
        f"  {base_directory}"
    )
    print()

    # --------------------------------------------------------
    # PRECONDITION:
    # Every expected regression test must exist.
    #
    # We do not silently skip missing tests because that could
    # produce a misleading FINAL PASS.
    # --------------------------------------------------------

    # --------------------------------------------------------
    # V3.6 PRECONDITION:
    # Config must be LOCKED and the production marker for the
    # configured target must not exist.
    # --------------------------------------------------------

    import config

    marker = os.path.join(
        base_directory,
        "state",
        f"{config.TARGET_NAME.lower()}.claim",
    )

    sanity_errors = []

    if config.DRY_RUN is not True:
        sanity_errors.append("DRY_RUN is not True")

    if config.LIVE_CLAIM_ARMED is not False:
        sanity_errors.append("LIVE_CLAIM_ARMED is not False")

    if not hasattr(config, "POLL_INTERVAL_SECONDS"):
        sanity_errors.append("POLL_INTERVAL_SECONDS missing")

    if os.path.exists(marker):
        sanity_errors.append(f"production marker exists: {marker}")

    print(
        f"Config: TARGET={config.TARGET_NAME} "
        f"DROP={config.DROP_START} -> {config.DROP_END} "
        f"INTERVAL={getattr(config, 'POLL_INTERVAL_SECONDS', None)}"
    )

    if sanity_errors:
        print("=" * 80)
        print("FINAL RESULT: FAIL - CONFIG SANITY")

        for error in sanity_errors:
            print(f"  - {error}")

        print("No regression tests were started.")
        print("=" * 80)

        raise SystemExit(1)

    print("Locked config sanity: PASS")
    print()

    missing = validate_test_files(
        base_directory
    )

    if missing:
        print("=" * 80)
        print("FINAL RESULT: FAIL")
        print("=" * 80)
        print(
            "Required regression tests are missing:"
        )

        for test_name in missing:
            print(
                f"  - {test_name}"
            )

        print()
        print(
            "No regression tests were started."
        )
        print("=" * 80)

        raise SystemExit(1)

    print(
        f"Required test files found: "
        f"{len(TESTS)}/{len(TESTS)}"
    )

    # --------------------------------------------------------
    # RUN SUITE
    # --------------------------------------------------------

    results = []

    suite_start = time.perf_counter()

    for index, test_name in enumerate(
        TESTS,
        start=1,
    ):
        result = run_test(
            base_directory=base_directory,
            test_name=test_name,
            index=index,
            total=len(TESTS),
        )

        results.append(result)

    suite_elapsed = (
        time.perf_counter() - suite_start
    )

    # --------------------------------------------------------
    # SUMMARY
    # --------------------------------------------------------

    passed_results = [
        result
        for result in results
        if result["passed"]
    ]

    failed_results = [
        result
        for result in results
        if not result["passed"]
    ]

    print()
    print("=" * 80)
    print("V3.6 FINAL REGRESSION SUMMARY")
    print("=" * 80)

    print(
        f"Tests executed: "
        f"{len(results)}"
    )

    print(
        f"Passed: "
        f"{len(passed_results)}"
    )

    print(
        f"Failed: "
        f"{len(failed_results)}"
    )

    print(
        f"Suite runtime: "
        f"{suite_elapsed:.3f}s"
    )

    if failed_results:
        print()
        print(
            "FAILED TESTS:"
        )

        for result in failed_results:
            print(
                f"  - {result['name']} "
                f"(exit={result['returncode']})"
            )

    print("=" * 80)

    # --------------------------------------------------------
    # FINAL GATE
    # --------------------------------------------------------

    if failed_results:
        print(
            "FINAL RESULT: V3.6 REGRESSION GATE FAILED"
        )

        print(
            "Do NOT freeze this candidate."
        )

        print("=" * 80)

        raise SystemExit(1)

    print(
        "FINAL RESULT: V3.6 REGRESSION GATE PASSED"
    )

    print(
        "All required local regression tests passed."
    )

    print(
        "No failed test was ignored or skipped."
    )

    print(
        "Candidate is ready for final source/config "
        "sanity checks before freezing."
    )

    print("=" * 80)


if __name__ == "__main__":
    main()
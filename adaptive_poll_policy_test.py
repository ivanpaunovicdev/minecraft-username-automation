from adaptive_poll_policy import (
    AdaptivePollPolicy,
    PollAction,
)


def check(
    number,
    condition,
    description,
):
    status = "PASS" if condition else "FAIL"

    print(
        f"[{number:02d}] "
        f"{description}: {status}"
    )

    return condition


def main():
    print("=" * 72)
    print(
        "PROFILEDROP - ADAPTIVE POLL "
        "POLICY TEST"
    )
    print("=" * 72)

    print("LOCAL TEST")
    print("NO NETWORK")
    print("NO AUTHENTICATION")
    print("NO MINECRAFT REQUESTS")
    print("NO PROFILE CREATION")
    print("=" * 72)

    passed = 0
    total = 0

    # --------------------------------------------------
    # TEST 1
    # BEFORE -> WAIT
    # --------------------------------------------------

    policy = AdaptivePollPolicy()

    decision = policy.decide_before_poll(
        window_state="BEFORE"
    )

    total += 1

    if check(
        total,
        decision.action == PollAction.WAIT,
        "BEFORE window waits",
    ):
        passed += 1

    # --------------------------------------------------
    # TEST 2
    # EXPIRED -> STOP
    # --------------------------------------------------

    decision = policy.decide_before_poll(
        window_state="EXPIRED"
    )

    total += 1

    if check(
        total,
        decision.action == PollAction.STOP,
        "EXPIRED window stops",
    ):
        passed += 1

    # --------------------------------------------------
    # TEST 3
    # ACTIVE -> POLL
    # --------------------------------------------------

    policy.reset()

    decision = policy.decide_before_poll(
        window_state="ACTIVE"
    )

    total += 1

    if check(
        total,
        decision.action == PollAction.POLL,
        "ACTIVE window polls",
    ):
        passed += 1

    # --------------------------------------------------
    # TEST 4
    # Initial mode is BURST
    # --------------------------------------------------

    total += 1

    if check(
        total,
        (
            decision.reason == "BURST"
            and decision.sleep_seconds
            == policy.burst_interval
        ),
        "Initial ACTIVE mode is BURST",
    ):
        passed += 1

    # --------------------------------------------------
    # TEST 5
    # RATE_LIMITED permanently stops policy
    # --------------------------------------------------

    policy.record_result(
        "RATE_LIMITED"
    )

    decision = policy.decide_before_poll(
        window_state="ACTIVE"
    )

    total += 1

    if check(
        total,
        (
            decision.action
            == PollAction.STOP
            and decision.reason
            == "RATE_LIMITED"
        ),
        "429 stops further polling",
    ):
        passed += 1

    # --------------------------------------------------
    # TEST 6
    # Reset clears rate-limit state
    # --------------------------------------------------

    policy.reset()

    decision = policy.decide_before_poll(
        window_state="ACTIVE"
    )

    total += 1

    if check(
        total,
        decision.action == PollAction.POLL,
        "Reset clears local test state",
    ):
        passed += 1

    # --------------------------------------------------
    # TEST 7
    # Fast budget eventually enters recovery
    # --------------------------------------------------

    policy = AdaptivePollPolicy(
        max_consecutive_fast_polls=3,
        recovery_polls=2,
    )

    for _ in range(3):
        decision = policy.decide_before_poll(
            window_state="ACTIVE"
        )

        policy.record_result(
            "DUPLICATE"
        )

    decision = policy.decide_before_poll(
        window_state="ACTIVE"
    )

    total += 1

    if check(
        total,
        (
            decision.action
            == PollAction.POLL
            and decision.reason
            == "FAST_POLL_BUDGET_REACHED"
            and decision.sleep_seconds
            == policy.recovery_interval
        ),
        "Fast budget triggers recovery",
    ):
        passed += 1

    # --------------------------------------------------
    # TEST 8
    # Recovery mode continues
    # --------------------------------------------------

    policy.record_result(
        "DUPLICATE"
    )

    decision = policy.decide_before_poll(
        window_state="ACTIVE"
    )

    total += 1

    if check(
        total,
        (
            decision.reason
            == "RECOVERY_MODE"
            and decision.sleep_seconds
            == policy.recovery_interval
        ),
        "Recovery mode persists",
    ):
        passed += 1

    # --------------------------------------------------
    # TEST 9
    # Recovery eventually ends
    # --------------------------------------------------

    policy.record_result(
        "DUPLICATE"
    )

    decision = policy.decide_before_poll(
        window_state="ACTIVE"
    )

    total += 1

    if check(
        total,
        (
            decision.reason == "BURST"
            and decision.sleep_seconds
            == policy.burst_interval
        ),
        "Recovery returns to burst mode",
    ):
        passed += 1

    # --------------------------------------------------
    # TEST 10
    # AVAILABLE is recorded without rate-limit
    # --------------------------------------------------

    policy.reset()

    policy.record_result(
        "AVAILABLE"
    )

    total += 1

    if check(
        total,
        not policy.rate_limited,
        "AVAILABLE does not create rate-limit state",
    ):
        passed += 1

    # --------------------------------------------------
    # TEST 11
    # Invalid window state fails closed
    # --------------------------------------------------

    decision = policy.decide_before_poll(
        window_state="WHAT_IS_THIS"
    )

    total += 1

    if check(
        total,
        decision.action == PollAction.STOP,
        "Unknown window state fails closed",
    ):
        passed += 1

    # --------------------------------------------------
    # SUMMARY
    # --------------------------------------------------

    print()
    print("=" * 72)
    print("SUMMARY")
    print("=" * 72)

    print(f"Passed: {passed}/{total}")
    print(f"Failed: {total - passed}")

    if passed == total:
        print(
            "RESULT: ADAPTIVE POLL POLICY "
            "TEST PASSED"
        )
    else:
        print(
            "RESULT: ADAPTIVE POLL POLICY "
            "TEST FAILED"
        )

    print("-" * 72)
    print("Real network calls: 0")
    print("Real POST calls: 0")
    print(
        "No Minecraft profile was created."
    )
    print("=" * 72)


if __name__ == "__main__":
    main()
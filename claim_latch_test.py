import threading

from claim_latch import ClaimLatch


def main():
    print("=" * 68)
    print("PROFILEDROP - CLAIM LATCH TEST")
    print("=" * 68)
    print("LOCAL CONCURRENCY TEST")
    print("NO NETWORK / NO MINECRAFT REQUESTS")
    print("=" * 68)

    # ------------------------------------------------
    # TEST 1 - FIRST ATTEMPT
    # ------------------------------------------------

    print()
    print("[TEST 1] First attempt")

    latch = ClaimLatch()

    first = latch.acquire(
        "first_test_attempt"
    )

    assert first is True
    assert latch.is_acquired() is True

    print("[PASS] First attempt authorized.")

    # ------------------------------------------------
    # TEST 2 - SECOND ATTEMPT BLOCKED
    # ------------------------------------------------

    print()
    print("[TEST 2] Duplicate attempt")

    second = latch.acquire(
        "second_test_attempt"
    )

    assert second is False

    print("[PASS] Duplicate attempt blocked.")

    # ------------------------------------------------
    # TEST 3 - ORIGINAL REASON PRESERVED
    # ------------------------------------------------

    print()
    print("[TEST 3] Original state preserved")

    assert (
        latch.get_reason()
        == "first_test_attempt"
    )

    print("[PASS] Original attempt preserved.")

    # ------------------------------------------------
    # TEST 4 - TEST RESET
    # ------------------------------------------------

    print()
    print("[TEST 4] Explicit test reset")

    latch.reset_for_test()

    assert latch.is_acquired() is False
    assert latch.get_reason() is None

    print("[PASS] Test reset succeeded.")

    # ------------------------------------------------
    # TEST 5 - REACQUIRE AFTER TEST RESET
    # ------------------------------------------------

    print()
    print("[TEST 5] Reacquire after test reset")

    reacquired = latch.acquire(
        "after_reset"
    )

    assert reacquired is True

    print("[PASS] Latch reacquired.")

    # ------------------------------------------------
    # TEST 6 - CONCURRENT ATTEMPTS
    # ------------------------------------------------

    print()
    print("[TEST 6] Concurrent acquisition")

    concurrent_latch = ClaimLatch()

    results = []
    results_lock = threading.Lock()

    worker_count = 20

    def worker(index):
        acquired = concurrent_latch.acquire(
            f"worker_{index}"
        )

        with results_lock:
            results.append(
                (index, acquired)
            )

    threads = [
        threading.Thread(
            target=worker,
            args=(index,),
        )
        for index in range(worker_count)
    ]

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join()

    successful = [
        index
        for index, acquired in results
        if acquired
    ]

    blocked = [
        index
        for index, acquired in results
        if not acquired
    ]

    assert len(successful) == 1
    assert len(blocked) == worker_count - 1

    print(
        "[PASS] Exactly one concurrent "
        "attempt authorized."
    )

    print(
        f"[INFO] Authorized worker: "
        f"{successful[0]}"
    )

    print(
        f"[INFO] Blocked workers: "
        f"{len(blocked)}"
    )

    # ------------------------------------------------
    # SUMMARY
    # ------------------------------------------------

    print()
    print("=" * 68)
    print("SUMMARY")
    print("=" * 68)

    print("[PASS] First-attempt authorization")
    print("[PASS] Duplicate prevention")
    print("[PASS] State preservation")
    print("[PASS] Explicit test reset")
    print("[PASS] Reacquisition test")
    print("[PASS] Thread-safe concurrency")

    print()
    print("RESULT: CLAIM LATCH TEST PASSED")

    print("=" * 68)
    print("No network request was performed.")
    print("No Minecraft profile was created.")
    print("=" * 68)


if __name__ == "__main__":
    main()
import os
import tempfile
import threading

from claim_latch import ClaimLatch


def main():
    print("=" * 68)
    print("PROFILEDROP - V3.3 PERSISTENT CLAIM LATCH TEST")
    print("=" * 68)
    print("LOCAL FILESYSTEM / CONCURRENCY TEST")
    print("NO NETWORK / NO MINECRAFT REQUESTS")
    print("=" * 68)

    passed = 0

    with tempfile.TemporaryDirectory() as temp_dir:
        marker_path = os.path.join(
            temp_dir,
            "claim_attempt.marker",
        )

        # ------------------------------------------------
        # TEST 1 - FIRST PERSISTENT ACQUIRE
        # ------------------------------------------------

        print()
        print("[TEST 1] First persistent acquisition")

        latch = ClaimLatch(
            marker_path=marker_path
        )

        first = latch.acquire(
            "persistent_first"
        )

        assert first is True
        assert latch.is_acquired() is True
        assert os.path.exists(marker_path)

        passed += 1
        print(
            "[PASS] First acquisition created "
            "persistent marker."
        )

        # ------------------------------------------------
        # TEST 2 - SAME INSTANCE DUPLICATE
        # ------------------------------------------------

        print()
        print("[TEST 2] Same-instance duplicate")

        second = latch.acquire(
            "persistent_second"
        )

        assert second is False

        passed += 1
        print(
            "[PASS] Same-instance duplicate blocked."
        )

        # ------------------------------------------------
        # TEST 3 - NEW INSTANCE / RESTART SIMULATION
        # ------------------------------------------------

        print()
        print(
            "[TEST 3] New-instance restart simulation"
        )

        restarted_latch = ClaimLatch(
            marker_path=marker_path
        )

        restarted = restarted_latch.acquire(
            "after_restart"
        )

        assert restarted is False
        assert restarted_latch.is_acquired() is False

        passed += 1
        print(
            "[PASS] Existing marker blocked "
            "new latch instance."
        )

        # ------------------------------------------------
        # TEST 4 - RESET DOES NOT REMOVE MARKER
        # ------------------------------------------------

        print()
        print(
            "[TEST 4] Test reset preserves marker"
        )

        latch.reset_for_test()

        assert latch.is_acquired() is False
        assert os.path.exists(marker_path)

        after_reset = latch.acquire(
            "after_test_reset"
        )

        assert after_reset is False

        passed += 1
        print(
            "[PASS] reset_for_test did not remove "
            "persistent protection."
        )

        # ------------------------------------------------
        # TEST 5 - MARKER CONTENT
        # ------------------------------------------------

        print()
        print("[TEST 5] Marker content")

        with open(
            marker_path,
            "r",
            encoding="utf-8",
        ) as marker_file:
            marker_content = marker_file.read()

        assert (
            "PROFILEDROP CLAIM ATTEMPT MARKER"
            in marker_content
        )

        assert (
            "reason=persistent_first"
            in marker_content
        )

        passed += 1
        print(
            "[PASS] Marker contains original "
            "attempt reason."
        )

    # ------------------------------------------------
    # TEST 6 - CONCURRENT INDEPENDENT LATCHES
    # ------------------------------------------------

    print()
    print(
        "[TEST 6] Concurrent independent latch "
        "instances"
    )

    with tempfile.TemporaryDirectory() as temp_dir:
        marker_path = os.path.join(
            temp_dir,
            "race.marker",
        )

        worker_count = 20
        results = []
        results_lock = threading.Lock()

        def worker(index):
            worker_latch = ClaimLatch(
                marker_path=marker_path
            )

            acquired = worker_latch.acquire(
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
        assert os.path.exists(marker_path)

        passed += 1

        print(
            "[PASS] Exactly one independent "
            "latch created the marker."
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
    # TEST 7 - DIFFERENT MARKERS ARE INDEPENDENT
    # ------------------------------------------------

    print()
    print("[TEST 7] Independent marker paths")

    with tempfile.TemporaryDirectory() as temp_dir:
        marker_a = os.path.join(
            temp_dir,
            "attempt_a.marker",
        )

        marker_b = os.path.join(
            temp_dir,
            "attempt_b.marker",
        )

        latch_a = ClaimLatch(
            marker_path=marker_a
        )

        latch_b = ClaimLatch(
            marker_path=marker_b
        )

        assert latch_a.acquire("attempt_a") is True
        assert latch_b.acquire("attempt_b") is True

        assert os.path.exists(marker_a)
        assert os.path.exists(marker_b)

        passed += 1
        print(
            "[PASS] Different marker paths remain "
            "independent."
        )

    # ------------------------------------------------
    # SUMMARY
    # ------------------------------------------------

    print()
    print("=" * 68)
    print("SUMMARY")
    print("=" * 68)
    print(f"Passed: {passed}/7")
    print("Real network calls: 0")
    print("Real POST calls: 0")
    print("Minecraft profile creation calls: 0")
    print("=" * 68)

    assert passed == 7

    print(
        "RESULT: V3.3 PERSISTENT CLAIM LATCH "
        "TEST PASSED"
    )
    print("=" * 68)


if __name__ == "__main__":
    main()
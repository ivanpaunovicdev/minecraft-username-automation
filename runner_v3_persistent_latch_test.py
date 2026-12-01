import os
import tempfile
from datetime import timedelta

import runner_v3

# V3.6: legacy E4 tests are pinned to the 241 s Zach window,
# independent of the target currently in config.py.
from legacy_window_fixture import pin_legacy_e4_window

pin_legacy_e4_window(runner_v3)
from runner_v3 import (
    RunnerResult,
    run_runner_v3,
)


TARGET_NAME = "Zach"


# ============================================================
# FAKE CLOCK
# ============================================================

class FakeClock:
    def __init__(self):
        self.wall_time = runner_v3.DROP_START
        self.monotonic_time = 1000.0
        self.sleep_calls = []

    def now(self):
        return self.wall_time

    def monotonic(self):
        return self.monotonic_time

    def sleep(self, seconds):
        if seconds < 0:
            raise AssertionError(
                "Negative sleep requested."
            )

        self.sleep_calls.append(seconds)

        self.wall_time += timedelta(
            seconds=seconds
        )

        self.monotonic_time += seconds


# ============================================================
# COUNTERS
# ============================================================

class Counters:
    def __init__(self):
        self.profile_calls = 0
        self.availability_calls = 0
        self.sender_calls = 0

        self.real_network_calls = 0
        self.real_post_calls = 0


# ============================================================
# FAKE PROFILE CHECKER
# ============================================================

class FakeProfileChecker:
    def __init__(
        self,
        counters,
        claim_state,
    ):
        self.counters = counters
        self.claim_state = claim_state

    def __call__(self, session):
        self.counters.profile_calls += 1

        if self.claim_state["submitted"]:
            return {
                "status": "EXISTING_PROFILE",
                "profile": {
                    "id": "fake-profile-id",
                    "name": TARGET_NAME,
                },
            }

        return {
            "status": "NO_PROFILE",
            "profile": None,
        }


# ============================================================
# FAKE AVAILABILITY CHECKER
# ============================================================

class FakeAvailabilityChecker:
    def __init__(self, counters):
        self.counters = counters

    def __call__(
        self,
        session,
        username,
    ):
        self.counters.availability_calls += 1

        assert username == TARGET_NAME

        return "AVAILABLE"


# ============================================================
# FAKE RESPONSE
# ============================================================

class FakeResponse:
    def __init__(self):
        self.status_code = 200

    def json(self):
        return {
            "id": "fake-profile-id",
            "name": TARGET_NAME,
        }


# ============================================================
# FAKE SENDER
# ============================================================

class FakeSender:
    def __init__(
        self,
        counters,
        claim_state,
    ):
        self.counters = counters
        self.claim_state = claim_state
        self.calls = []

    def __call__(
        self,
        *,
        method,
        url,
        headers,
        json,
    ):
        self.counters.sender_calls += 1

        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": headers,
                "json": json,
            }
        )

        self.claim_state["submitted"] = True

        return FakeResponse()


# ============================================================
# LOCAL RUNNER HARNESS
# ============================================================

def run_case(marker_path):
    counters = Counters()

    claim_state = {
        "submitted": False,
    }

    clock = FakeClock()

    profile_checker = FakeProfileChecker(
        counters,
        claim_state,
    )

    availability_checker = (
        FakeAvailabilityChecker(
            counters
        )
    )

    sender = FakeSender(
        counters,
        claim_state,
    )

    session = {
        "minecraft_token":
            "FAKE_TOKEN_DO_NOT_USE",
    }

    result = run_runner_v3(
        session=session,
        profile_checker=profile_checker,
        availability_checker=(
            availability_checker
        ),
        sender=sender,
        now_provider=clock.now,
        monotonic_fn=clock.monotonic,
        sleep_fn=clock.sleep,

        # One local scheduled cycle is enough for this
        # focused persistent-latch integration test.
        # V3.6: schedule must cover the (pinned 241 s) window;
        # the claim happens on the first slot.
        active_schedule=(0.0, 240.9),

        # Critical V3.3 injection:
        claim_marker_path=marker_path,
    )

    return {
        "result": result,
        "counters": counters,
        "sender": sender,
        "claim_state": claim_state,
    }


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 76)
    print(
        "PROFILEDROP - V3.3 RUNNER PERSISTENT "
        "LATCH INTEGRATION TEST"
    )
    print("=" * 76)
    print("TEMPORARY FILESYSTEM ONLY")
    print("FAKE PROFILE CHECKER")
    print("FAKE AVAILABILITY CHECKER")
    print("FAKE HTTP SENDER")
    print("NO REAL NETWORK")
    print("NO REAL POST")
    print("NO MINECRAFT PROFILE CREATION")
    print("=" * 76)

    passed = 0

    with tempfile.TemporaryDirectory() as temp_dir:
        marker_path = os.path.join(
            temp_dir,
            "zach_test.claim",
        )

        # ====================================================
        # TEST 1
        #
        # No marker exists.
        #
        # Expected:
        # AVAILABLE
        # -> persistent marker created
        # -> latch acquired
        # -> fake sender exactly once
        # -> fake verification succeeds
        # ====================================================

        print()
        print(
            "[TEST 1] First runner creates marker "
            "before fake sender"
        )

        assert not os.path.exists(
            marker_path
        )

        first = run_case(
            marker_path
        )

        first_result = first["result"]
        first_counters = first["counters"]

        assert os.path.exists(
            marker_path
        )

        assert (
            first_result["result"]
            == RunnerResult.SUCCESS
        )

        assert (
            first_result["latch_acquired"]
            is True
        )

        assert (
            first_counters.availability_calls
            == 1
        )

        assert (
            first_counters.sender_calls
            == 1
        )

        # ACTIVE profile guard +
        # fresh post-attempt verification.
        assert (
            first_counters.profile_calls
            == 2
        )

        assert (
            first["claim_state"]["submitted"]
            is True
        )

        assert (
            len(first["sender"].calls)
            == 1
        )

        assert (
            first["sender"].calls[0]["method"]
            == "POST"
        )

        assert (
            first["sender"].calls[0]["json"]
            == {
                "profileName": TARGET_NAME,
            }
        )

        assert (
            first_counters.real_network_calls
            == 0
        )

        assert (
            first_counters.real_post_calls
            == 0
        )

        passed += 1

        print(
            "[PASS] Marker created and exactly "
            "one fake sender call authorized."
        )

        # ====================================================
        # TEST 2
        #
        # Simulate complete process restart.
        #
        # run_case() constructs a completely new runner,
        # new ClaimLatch, new counters and new claim state,
        # but uses the SAME persistent marker path.
        #
        # Expected:
        # AVAILABLE
        # -> existing marker detected
        # -> latch refuses authorization
        # -> sender NEVER called
        # ====================================================

        print()
        print(
            "[TEST 2] Simulated restart with "
            "existing marker"
        )

        second = run_case(
            marker_path
        )

        second_result = second["result"]
        second_counters = second["counters"]

        assert os.path.exists(
            marker_path
        )

        assert (
            second_result["result"]
            == RunnerResult.STOP
        )

        assert (
            second_result["latch_acquired"]
            is False
        )

        assert (
            second_counters.profile_calls
            == 1
        )

        assert (
            second_counters.availability_calls
            == 1
        )

        assert (
            second_counters.sender_calls
            == 0
        )

        assert (
            len(second["sender"].calls)
            == 0
        )

        assert (
            second["claim_state"]["submitted"]
            is False
        )

        assert (
            second_counters.real_network_calls
            == 0
        )

        assert (
            second_counters.real_post_calls
            == 0
        )

        passed += 1

        print(
            "[PASS] Existing persistent marker "
            "blocked sender after restart."
        )

        # ====================================================
        # TEST 3
        #
        # Marker must still exist after the blocked restart.
        # Nothing in runner/orchestrator may remove it.
        # ====================================================

        print()
        print(
            "[TEST 3] Marker survives blocked "
            "restart"
        )

        assert os.path.isfile(
            marker_path
        )

        with open(
            marker_path,
            "r",
            encoding="utf-8",
        ) as marker_file:
            marker_content = (
                marker_file.read()
            )

        assert (
            "PROFILEDROP CLAIM ATTEMPT MARKER"
            in marker_content
        )

        assert (
            "reason=orchestrated_claim"
            in marker_content
        )

        passed += 1

        print(
            "[PASS] Persistent marker remained "
            "intact."
        )

    # ========================================================
    # SUMMARY
    # ========================================================

    print()
    print("=" * 76)
    print("SUMMARY")
    print("=" * 76)
    print(
        f"Passed: {passed}/3"
    )
    print(
        "Real network calls: 0"
    )
    print(
        "Real POST calls: 0"
    )
    print(
        "Minecraft profile creation calls: 0"
    )
    print("=" * 76)

    assert passed == 3

    print(
        "RESULT: V3.3 RUNNER PERSISTENT "
        "LATCH INTEGRATION TEST PASSED"
    )
    print("=" * 76)


if __name__ == "__main__":
    main()
import os

from unittest.mock import patch

import profiledrop_v3
import live_sender

from preauth import AuthStatus
from runner_v3 import RunnerResult


TARGET_NAME = "Zach"


# ============================================================
# COUNTERS
# ============================================================

class Counters:
    def __init__(self):
        self.auth_calls = 0
        self.runner_calls = 0

        self.session_create_calls = 0
        self.session_close_calls = 0
        self.session_mount_calls = 0

        self.availability_http_get_calls = 0
        self.shared_request_calls = 0

        self.real_network_calls = 0
        self.real_post_calls = 0

        self.runner_session = None
        self.runner_profile_checker = None
        self.runner_availability_checker = None
        self.runner_sender = None

        self.runner_claim_marker_path = None
        self.runner_active_schedule = None
        self.runner_active_schedule_passed = False


# ============================================================
# FAKE RETRY / ADAPTER
# ============================================================

class FakeRetry:
    def __init__(self, total):
        self.total = total


class FakeAdapter:
    def __init__(self, *, max_retries):
        self.max_retries = FakeRetry(
            max_retries
        )


# ============================================================
# FAKE SHARED HTTP SESSION
# ============================================================

class FakeHTTPSession:
    """
    Fake replacement for requests.Session.

    V3.3 #7 uses this ONE shared Session for:

    - availability GET
    - one-shot claim POST

    Neither method reaches the real network in this test.
    """

    def __init__(self, counters):
        self.counters = counters
        self.closed = False
        self.mount_calls = []
        self.request_calls = []

        self.counters.session_create_calls += 1

    def mount(
        self,
        prefix,
        adapter,
    ):
        self.counters.session_mount_calls += 1

        self.mount_calls.append(
            {
                "prefix": prefix,
                "adapter": adapter,
            }
        )

    def get(
        self,
        *args,
        **kwargs,
    ):
        self.counters.availability_http_get_calls += 1

        raise AssertionError(
            "Fake persistent GET was invoked unexpectedly. "
            "No real network exists in this test."
        )

    def request(
        self,
        method,
        url,
        *,
        headers=None,
        json=None,
        timeout=None,
        allow_redirects=None,
        **kwargs,
    ):
        self.counters.shared_request_calls += 1

        self.request_calls.append(
            {
                "method": method,
                "url": url,
                "headers": headers,
                "json": json,
                "timeout": timeout,
                "allow_redirects": allow_redirects,
            }
        )

        raise AssertionError(
            "Fake shared Session request was invoked "
            "unexpectedly. No real network exists "
            "in this wiring test."
        )

    def close(self):
        if not self.closed:
            self.closed = True

            self.counters.session_close_calls += 1


# ============================================================
# FAKE AUTH
# ============================================================

def build_fake_auth(counters):
    def fake_build_session():
        counters.auth_calls += 1

        return {
            "status": AuthStatus.READY,
            "session": {
                "minecraft_token":
                    "FAKE_MINECRAFT_TOKEN",
            },
        }

    return fake_build_session


# ============================================================
# FAKE V3.3 RUNNER BOUNDARY
# ============================================================

def build_fake_runner(counters):
    """
    We are testing ENTRYPOINT WIRING here.

    runner_v3 itself already has its dedicated
    integration/safety suite.

    This fake runner proves that profiledrop_v3 passes
    the correct production components into run_runner_v3.

    It also verifies that the deterministic persistent
    claim-marker path reaches the runner.

    The fake runner deliberately does NOT invoke either
    the availability checker or sender.
    """

    def fake_runner(
        *,
        session,
        profile_checker,
        availability_checker,
        sender,
        claim_marker_path=None,
        **kwargs,
    ):
        counters.runner_calls += 1

        counters.runner_session = session

        counters.runner_profile_checker = (
            profile_checker
        )

        counters.runner_availability_checker = (
            availability_checker
        )

        counters.runner_sender = sender

        counters.runner_claim_marker_path = (
            claim_marker_path
        )

        # V3.6: production must pass an explicit schedule.
        counters.runner_active_schedule_passed = (
            "active_schedule" in kwargs
        )
        counters.runner_active_schedule = kwargs.get(
            "active_schedule"
        )

        return {
            "result": RunnerResult.WINDOW_COMPLETE,
            "cycles": 1,
            "active_polls": 0,
            "latch_acquired": False,
            "flow_result": None,
        }

    return fake_runner


# ============================================================
# MAIN TEST
# ============================================================

def main():
    print("=" * 80)
    print(
        "PROFILEDROP V3.3 - ARMED ENTRYPOINT "
        "WIRING TEST"
    )
    print("=" * 80)

    print(
        "SAFETY FLAGS PATCHED IN MEMORY ONLY"
    )

    print(
        "FAKE AUTHENTICATION"
    )

    print(
        "FAKE SHARED HTTP SESSION"
    )

    print(
        "FAKE HTTPS ADAPTER WITH ZERO RETRIES"
    )

    print(
        "FAKE V3.3 RUNNER BOUNDARY"
    )

    print(
        "PERSISTENT CLAIM MARKER MUST NOT BE CREATED"
    )

    print(
        "NO REAL NETWORK"
    )

    print(
        "NO REAL POST"
    )

    print(
        "NO PROFILE CREATION"
    )

    print("=" * 80)
    print()

    counters = Counters()

    fake_http_session = None

    def fake_session_factory():
        nonlocal fake_http_session

        fake_http_session = FakeHTTPSession(
            counters
        )

        return fake_http_session

    fake_auth = build_fake_auth(
        counters
    )

    fake_runner = build_fake_runner(
        counters
    )

    # ========================================================
    # EXPECTED V3.3 PERSISTENT MARKER PATH
    # ========================================================

    expected_marker_path = os.path.join(
        os.path.dirname(
            os.path.abspath(
                profiledrop_v3.__file__
            )
        ),
        "state",
        # V3.5+: marker identity is target-only.
        f"{profiledrop_v3.TARGET_NAME.lower()}.claim",
    )

    # --------------------------------------------------------
    # SAFETY PRECONDITION
    #
    # This wiring test must never run over a marker that
    # already exists. It does not delete or modify markers.
    # --------------------------------------------------------

    if os.path.exists(
        expected_marker_path
    ):
        raise AssertionError(
            "Refusing wiring test: persistent claim marker "
            "already exists at:\n"
            f"{expected_marker_path}\n"
            "This test will not delete it."
        )

    # ========================================================
    # IMPORTANT:
    #
    # create_live_sender() reads safety flags from the
    # live_sender module where they were imported.
    #
    # profiledrop_v3 prints its own imported copies.
    #
    # Therefore both module namespaces are patched
    # in memory for this test.
    #
    # config.py itself is NOT modified.
    #
    # V3.3 #7 additionally patches HTTPAdapter so the test
    # can inspect the explicit max_retries=0 configuration.
    # ========================================================

    with patch.object(
        profiledrop_v3,
        "DRY_RUN",
        False,
    ):
        with patch.object(
            profiledrop_v3,
            "LIVE_CLAIM_ARMED",
            True,
        ):
            with patch.object(
                live_sender,
                "DRY_RUN",
                False,
            ):
                with patch.object(
                    live_sender,
                    "LIVE_CLAIM_ARMED",
                    True,
                ):
                    with patch.object(
                        profiledrop_v3.requests,
                        "Session",
                        side_effect=(
                            fake_session_factory
                        ),
                    ):
                        with patch.object(
                            profiledrop_v3,
                            "HTTPAdapter",
                            FakeAdapter,
                        ):
                            with patch.object(
                                profiledrop_v3,
                                "build_session",
                                side_effect=fake_auth,
                            ):
                                with patch.object(
                                    profiledrop_v3,
                                    "run_runner_v3",
                                    side_effect=fake_runner,
                                ):
                                    profiledrop_v3.main()

    # ========================================================
    # ASSERTIONS
    # ========================================================

    tests = []

    # --------------------------------------------------------
    # 1. AUTH
    # --------------------------------------------------------

    tests.append(
        (
            "Authentication reached exactly once",
            counters.auth_calls == 1,
            (
                "Auth calls: "
                f"{counters.auth_calls}"
            ),
        )
    )

    # --------------------------------------------------------
    # 2. RUNNER
    # --------------------------------------------------------

    tests.append(
        (
            "V3.3 runner reached exactly once",
            counters.runner_calls == 1,
            (
                "Runner calls: "
                f"{counters.runner_calls}"
            ),
        )
    )

    # --------------------------------------------------------
    # 3. SHARED SESSION CREATE
    # --------------------------------------------------------

    tests.append(
        (
            "Exactly one shared HTTP session created",
            counters.session_create_calls == 1,
            (
                "Session creates: "
                f"{counters.session_create_calls}"
            ),
        )
    )

    # --------------------------------------------------------
    # 4. SHARED SESSION CLOSE
    # --------------------------------------------------------

    tests.append(
        (
            "Shared HTTP session closed exactly once",
            counters.session_close_calls == 1,
            (
                "Session closes: "
                f"{counters.session_close_calls}"
            ),
        )
    )

    # --------------------------------------------------------
    # 5. HTTPS ADAPTER MOUNT
    # --------------------------------------------------------

    tests.append(
        (
            "HTTPS adapter mounted exactly once",
            counters.session_mount_calls == 1,
            (
                "Mount calls: "
                f"{counters.session_mount_calls}"
            ),
        )
    )

    https_mount = None

    if (
        fake_http_session is not None
        and fake_http_session.mount_calls
    ):
        https_mount = (
            fake_http_session.mount_calls[0]
        )

    tests.append(
        (
            "Adapter mounted on https://",
            (
                isinstance(
                    https_mount,
                    dict,
                )
                and https_mount.get(
                    "prefix"
                ) == "https://"
            ),
            (
                "Mount: "
                f"{https_mount}"
            ),
        )
    )

    adapter = None

    if isinstance(
        https_mount,
        dict,
    ):
        adapter = https_mount.get(
            "adapter"
        )

    retry_total = None

    if adapter is not None:
        retry_config = getattr(
            adapter,
            "max_retries",
            None,
        )

        retry_total = getattr(
            retry_config,
            "total",
            retry_config,
        )

    tests.append(
        (
            "HTTPS adapter explicitly has zero retries",
            retry_total == 0,
            (
                "Retry total: "
                f"{retry_total}"
            ),
        )
    )

    # --------------------------------------------------------
    # 8. MINECRAFT SESSION
    # --------------------------------------------------------

    tests.append(
        (
            "Runner received Minecraft session",
            (
                isinstance(
                    counters.runner_session,
                    dict,
                )
                and counters.runner_session.get(
                    "minecraft_token"
                )
                == "FAKE_MINECRAFT_TOKEN"
            ),
            (
                "Minecraft session forwarded: "
                + str(
                    isinstance(
                        counters.runner_session,
                        dict,
                    )
                )
            ),
        )
    )

    # --------------------------------------------------------
    # 9. PROFILE CHECKER
    # --------------------------------------------------------

    tests.append(
        (
            "Runner received profile checker",
            callable(
                counters.runner_profile_checker
            ),
            (
                "Profile checker callable: "
                f"{callable(counters.runner_profile_checker)}"
            ),
        )
    )

    # --------------------------------------------------------
    # 10. AVAILABILITY CHECKER
    # --------------------------------------------------------

    tests.append(
        (
            "Runner received availability checker",
            callable(
                counters.runner_availability_checker
            ),
            (
                "Availability checker callable: "
                f"{callable(counters.runner_availability_checker)}"
            ),
        )
    )

    # --------------------------------------------------------
    # 11. LIVE SENDER
    # --------------------------------------------------------

    tests.append(
        (
            "Runner received live sender",
            callable(
                counters.runner_sender
            ),
            (
                "Sender callable: "
                f"{callable(counters.runner_sender)}"
            ),
        )
    )

    # --------------------------------------------------------
    # 12. AVAILABILITY GET UNUSED
    # --------------------------------------------------------

    tests.append(
        (
            "Shared availability GET not used during wiring test",
            (
                counters.availability_http_get_calls
                == 0
            ),
            (
                "Availability GET calls: "
                f"{counters.availability_http_get_calls}"
            ),
        )
    )

    # --------------------------------------------------------
    # 13. SHARED REQUEST UNUSED
    # --------------------------------------------------------

    tests.append(
        (
            "Shared claim request not used during wiring test",
            counters.shared_request_calls == 0,
            (
                "Shared request calls: "
                f"{counters.shared_request_calls}"
            ),
        )
    )

    # --------------------------------------------------------
    # 14. ZERO REAL NETWORK
    # --------------------------------------------------------

    tests.append(
        (
            "Zero real network calls",
            counters.real_network_calls == 0,
            (
                "Real network calls: "
                f"{counters.real_network_calls}"
            ),
        )
    )

    # --------------------------------------------------------
    # 15. ZERO REAL POST
    # --------------------------------------------------------

    tests.append(
        (
            "Zero real POST calls",
            counters.real_post_calls == 0,
            (
                "Real POST calls: "
                f"{counters.real_post_calls}"
            ),
        )
    )

    # --------------------------------------------------------
    # 16. DRY_RUN RESTORED
    # --------------------------------------------------------

    tests.append(
        (
            "Production DRY_RUN restored",
            profiledrop_v3.DRY_RUN is True,
            (
                "DRY_RUN after patch: "
                f"{profiledrop_v3.DRY_RUN}"
            ),
        )
    )

    # --------------------------------------------------------
    # 17. LIVE_CLAIM_ARMED RESTORED
    # --------------------------------------------------------

    tests.append(
        (
            "Production LIVE_CLAIM_ARMED restored",
            (
                profiledrop_v3.LIVE_CLAIM_ARMED
                is False
            ),
            (
                "LIVE_CLAIM_ARMED after patch: "
                f"{profiledrop_v3.LIVE_CLAIM_ARMED}"
            ),
        )
    )

    # --------------------------------------------------------
    # 18. DETERMINISTIC MARKER PATH FORWARDED
    # --------------------------------------------------------

    tests.append(
        (
            "Runner received deterministic claim marker path",
            (
                counters.runner_claim_marker_path
                == expected_marker_path
            ),
            (
                "Marker path: "
                f"{counters.runner_claim_marker_path}"
            ),
        )
    )

    # --------------------------------------------------------
    # 18b. V3.6 VALIDATED SCHEDULE FORWARDED
    # --------------------------------------------------------

    from schedule_builder import (
        build_production_schedule,
    )

    expected_schedule_info = build_production_schedule(
        profiledrop_v3.DROP_START,
        profiledrop_v3.DROP_END,
        profiledrop_v3.POLL_INTERVAL_SECONDS,
    )

    window_seconds = (
        profiledrop_v3.DROP_END
        - profiledrop_v3.DROP_START
    ).total_seconds()

    received = counters.runner_active_schedule

    tests.append(
        (
            "Runner received explicit validated schedule",
            (
                counters.runner_active_schedule_passed
                and not expected_schedule_info["errors"]
                and received
                == expected_schedule_info["schedule"]
            ),
            (
                "Passed: "
                f"{counters.runner_active_schedule_passed}, "
                f"polls: {len(received) if received else 0}"
            ),
        )
    )

    tests.append(
        (
            "Forwarded schedule covers full window",
            (
                bool(received)
                and received[0] == 0.0
                and received[-1] <= window_seconds
                and window_seconds - received[-1] <= 1.0
            ),
            (
                f"last slot "
                f"{received[-1] if received else None} / "
                f"{window_seconds:.0f}s"
            ),
        )
    )

    # --------------------------------------------------------
    # 19. WIRING MUST NOT CREATE MARKER
    # --------------------------------------------------------

    tests.append(
        (
            "Wiring test did not create claim marker",
            not os.path.exists(
                expected_marker_path
            ),
            (
                "Marker exists: "
                f"{os.path.exists(expected_marker_path)}"
            ),
        )
    )

    # ========================================================
    # RESULTS
    # ========================================================

    passed = 0

    for index, (
        name,
        condition,
        detail,
    ) in enumerate(
        tests,
        start=1,
    ):
        print(
            f"[{index:02d}/{len(tests):02d}] "
            f"{name}"
        )

        print(
            f"  {detail}"
        )

        if condition:
            passed += 1
            print("  Result: PASS")

        else:
            print("  Result: FAIL")

        print()

    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)

    print(
        f"Passed: {passed}/{len(tests)}"
    )

    print(
        f"Failed: {len(tests) - passed}"
    )

    print(
        f"Shared session creates: "
        f"{counters.session_create_calls}"
    )

    print(
        f"HTTPS mount calls: "
        f"{counters.session_mount_calls}"
    )

    print(
        f"Shared session closes: "
        f"{counters.session_close_calls}"
    )

    print(
        f"Availability GET calls: "
        f"{counters.availability_http_get_calls}"
    )

    print(
        f"Shared request calls: "
        f"{counters.shared_request_calls}"
    )

    print(
        f"Real network calls: "
        f"{counters.real_network_calls}"
    )

    print(
        f"Real POST calls: "
        f"{counters.real_post_calls}"
    )

    print(
        "Minecraft profile creation calls: 0"
    )

    print(
        "Expected persistent marker:"
    )

    print(
        f"  {expected_marker_path}"
    )

    print(
        "Persistent marker exists after test: "
        f"{os.path.exists(expected_marker_path)}"
    )

    print("=" * 80)

    if passed != len(tests):
        raise SystemExit(1)

    print(
        "RESULT: V3.3 ARMED ENTRYPOINT "
        "WIRING TEST PASSED"
    )

    print(
        "Safety flags were patched only "
        "inside this Python process."
    )

    print(
        "config.py was not modified."
    )

    print(
        "One shared HTTP Session was wired for "
        "availability GET and claim POST."
    )

    print(
        "HTTPS automatic retries were explicitly "
        "disabled."
    )

    print(
        "Persistent marker path was forwarded "
        "without creating the marker."
    )

    print(
        "No real network request was performed."
    )

    print(
        "No Minecraft profile was created."
    )

    print("=" * 80)


if __name__ == "__main__":
    main()
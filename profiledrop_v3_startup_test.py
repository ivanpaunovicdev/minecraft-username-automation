from unittest.mock import patch

import profiledrop_v3


# ============================================================
# COUNTERS
# ============================================================

class Counters:
    def __init__(self):
        self.auth_calls = 0
        self.runner_calls = 0
        self.network_calls = 0
        self.post_calls = 0
        self.session_create_calls = 0
        self.session_close_calls = 0


# ============================================================
# FAKE REQUESTS SESSION
# ============================================================

class FakeHTTPSession:
    """
    Fake requests.Session replacement.

    No real HTTP connection can be created through this object.
    """

    def __init__(self, counters):
        self.counters = counters
        self.closed = False

        self.counters.session_create_calls += 1

    def get(self, *args, **kwargs):
        self.counters.network_calls += 1

        raise AssertionError(
            "HTTP GET must not occur during locked startup."
        )

    def post(self, *args, **kwargs):
        self.counters.network_calls += 1
        self.counters.post_calls += 1

        raise AssertionError(
            "HTTP POST must not occur during locked startup."
        )

    def request(self, *args, **kwargs):
        self.counters.network_calls += 1

        method = kwargs.get("method")

        if (
            method is None
            and len(args) >= 1
        ):
            method = args[0]

        if (
            isinstance(method, str)
            and method.upper() == "POST"
        ):
            self.counters.post_calls += 1

        raise AssertionError(
            "HTTP request must not occur during locked startup."
        )

    def mount(self, *args, **kwargs):
        # V3.3+: production mounts an HTTPAdapter.
        # No network activity.
        return None

    def close(self):
        if not self.closed:
            self.closed = True
            self.counters.session_close_calls += 1


# ============================================================
# TEST
# ============================================================

def main():
    print("=" * 76)
    print(
        "PROFILEDROP V3.1 - STARTUP SAFETY TEST"
    )
    print("=" * 76)

    print("LOCKED CONFIGURATION ONLY")
    print("FAKE HTTP SESSION")
    print("NO AUTHENTICATION")
    print("NO RUNNER")
    print("NO NETWORK")
    print("NO POST")
    print("NO PROFILE CREATION")
    print("=" * 76)
    print()

    counters = Counters()

    # --------------------------------------------------------
    # PRECONDITION
    # --------------------------------------------------------

    if profiledrop_v3.DRY_RUN is not True:
        raise AssertionError(
            "Refusing test: DRY_RUN must be True."
        )

    if (
        profiledrop_v3.LIVE_CLAIM_ARMED
        is not False
    ):
        raise AssertionError(
            "Refusing test: LIVE_CLAIM_ARMED "
            "must be False."
        )

    print(
        "[PRECHECK] DRY_RUN=True: PASS"
    )

    print(
        "[PRECHECK] LIVE_CLAIM_ARMED=False: PASS"
    )

    print()

    # --------------------------------------------------------
    # FAKE BOUNDARIES
    # --------------------------------------------------------

    def fake_session_factory():
        return FakeHTTPSession(
            counters
        )

    def forbidden_auth():
        counters.auth_calls += 1

        raise AssertionError(
            "Authentication must not run while "
            "live transport is locked."
        )

    def forbidden_runner(*args, **kwargs):
        counters.runner_calls += 1

        raise AssertionError(
            "V3.1 runner must not start while "
            "live transport is locked."
        )

    # --------------------------------------------------------
    # RUN REAL ENTRYPOINT
    # --------------------------------------------------------

    with patch.object(
        profiledrop_v3.requests,
        "Session",
        side_effect=fake_session_factory,
    ):
        with patch.object(
            profiledrop_v3,
            "build_session",
            side_effect=forbidden_auth,
        ):
            with patch.object(
                profiledrop_v3,
                "run_runner_v3",
                side_effect=forbidden_runner,
            ):
                profiledrop_v3.main()

    # --------------------------------------------------------
    # ASSERTIONS
    # --------------------------------------------------------

    tests = []

    tests.append(
        (
            "Locked startup blocks authentication",
            counters.auth_calls == 0,
            f"Auth calls: {counters.auth_calls}",
        )
    )

    tests.append(
        (
            "Locked startup blocks V3.1 runner",
            counters.runner_calls == 0,
            f"Runner calls: {counters.runner_calls}",
        )
    )

    tests.append(
        (
            "Locked startup performs zero network",
            counters.network_calls == 0,
            (
                "Network calls: "
                f"{counters.network_calls}"
            ),
        )
    )

    tests.append(
        (
            "Locked startup performs zero POST",
            counters.post_calls == 0,
            (
                "POST calls: "
                f"{counters.post_calls}"
            ),
        )
    )

    tests.append(
        (
            "Exactly one availability session created",
            counters.session_create_calls == 1,
            (
                "Session creates: "
                f"{counters.session_create_calls}"
            ),
        )
    )

    tests.append(
        (
            "Availability session always closed",
            counters.session_close_calls == 1,
            (
                "Session closes: "
                f"{counters.session_close_calls}"
            ),
        )
    )

    tests.append(
        (
            "DRY_RUN remains enabled",
            profiledrop_v3.DRY_RUN is True,
            (
                "DRY_RUN: "
                f"{profiledrop_v3.DRY_RUN}"
            ),
        )
    )

    tests.append(
        (
            "LIVE_CLAIM_ARMED remains disabled",
            (
                profiledrop_v3.LIVE_CLAIM_ARMED
                is False
            ),
            (
                "LIVE_CLAIM_ARMED: "
                f"{profiledrop_v3.LIVE_CLAIM_ARMED}"
            ),
        )
    )

    # --------------------------------------------------------
    # RESULTS
    # --------------------------------------------------------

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

    print("=" * 76)
    print("SUMMARY")
    print("=" * 76)

    print(
        f"Passed: {passed}/{len(tests)}"
    )

    print(
        f"Failed: {len(tests) - passed}"
    )

    print(
        f"Real network calls: "
        f"{counters.network_calls}"
    )

    print(
        f"Real POST calls: "
        f"{counters.post_calls}"
    )

    print(
        "Minecraft profile creation calls: 0"
    )

    print("=" * 76)

    if passed != len(tests):
        raise SystemExit(1)

    print(
        "RESULT: V3.1 STARTUP SAFETY TEST PASSED"
    )

    print(
        "Locked startup reached neither "
        "authentication nor runner."
    )

    print(
        "Availability HTTP session was closed."
    )

    print(
        "No real network request was performed."
    )

    print(
        "No Minecraft profile was created."
    )

    print("=" * 76)


if __name__ == "__main__":
    main()
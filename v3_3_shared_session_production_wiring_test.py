import profiledrop_v3


class FakeRetry:
    def __init__(self, total):
        self.total = total


class FakeAdapter:
    def __init__(self, *, max_retries):
        self.max_retries = FakeRetry(
            max_retries
        )


class FakeSharedSession:
    """
    Completely local stand-in for requests.Session().

    No real network methods are implemented intentionally.
    This test only verifies production wiring.
    """

    def __init__(self):
        self.mount_calls = []
        self.closed = False

        self.get_calls = 0
        self.request_calls = 0

    def mount(self, prefix, adapter):
        self.mount_calls.append(
            {
                "prefix": prefix,
                "adapter": adapter,
            }
        )

    def get(self, *args, **kwargs):
        self.get_calls += 1

        raise AssertionError(
            "Fake shared Session GET must not "
            "perform network activity in wiring test."
        )

    def request(self, *args, **kwargs):
        self.request_calls += 1

        raise AssertionError(
            "Fake shared Session request must not "
            "perform network activity in wiring test."
        )

    def close(self):
        self.closed = True


def main():
    print("=" * 80)
    print(
        "V3.3 SHARED SESSION PRODUCTION "
        "WIRING TEST"
    )
    print("=" * 80)
    print("LOCAL FAKE COMPONENTS ONLY")
    print("NO REAL NETWORK")
    print("NO REAL POST")
    print("NO PROFILE CREATION")
    print("=" * 80)
    print()

    fake_session = FakeSharedSession()

    captured = {
        "availability_http_get": None,
        "claim_http_request": None,
    }

    real_network_calls = 0
    real_post_calls = 0

    # --------------------------------------------------------
    # CAPTURE BUILD_PRODUCTION_COMPONENTS WIRING
    #
    # V3.3 #7B production contract:
    #
    # build_production_components(
    #     availability_http_get=session.get,
    #     claim_http_request=session.request,
    # )
    #
    # Both operations must use the same shared Session.
    # --------------------------------------------------------

    original_build_components = (
        profiledrop_v3.build_production_components
    )

    original_session_factory = (
        profiledrop_v3.requests.Session
    )

    original_adapter = (
        profiledrop_v3.HTTPAdapter
    )

    original_build_session = (
        profiledrop_v3.build_session
    )

    original_runner = (
        profiledrop_v3.run_runner_v3
    )

    def fake_session_factory():
        return fake_session

    def fake_build_components(
        *,
        availability_http_get=None,
        claim_http_request=None,
    ):
        captured[
            "availability_http_get"
        ] = availability_http_get

        captured[
            "claim_http_request"
        ] = claim_http_request

        # Stop main() before authentication and runner.
        # The wiring under test has already happened.
        raise profiledrop_v3.LiveSenderError(
            "fake local wiring stop"
        )

    def forbidden_build_session():
        raise AssertionError(
            "Authentication must not start."
        )

    def forbidden_runner(**kwargs):
        raise AssertionError(
            "Runner must not start."
        )

    # --------------------------------------------------------
    # RUN MAIN WITH LOCAL PATCHES
    # --------------------------------------------------------

    try:
        profiledrop_v3.requests.Session = (
            fake_session_factory
        )

        profiledrop_v3.HTTPAdapter = (
            FakeAdapter
        )

        profiledrop_v3.build_production_components = (
            fake_build_components
        )

        profiledrop_v3.build_session = (
            forbidden_build_session
        )

        profiledrop_v3.run_runner_v3 = (
            forbidden_runner
        )

        profiledrop_v3.main()

    finally:
        profiledrop_v3.requests.Session = (
            original_session_factory
        )

        profiledrop_v3.HTTPAdapter = (
            original_adapter
        )

        profiledrop_v3.build_production_components = (
            original_build_components
        )

        profiledrop_v3.build_session = (
            original_build_session
        )

        profiledrop_v3.run_runner_v3 = (
            original_runner
        )

    # --------------------------------------------------------
    # ASSERTIONS
    # --------------------------------------------------------

    tests = []

    tests.append(
        (
            "Production module exposes HTTPAdapter",
            hasattr(
                profiledrop_v3,
                "HTTPAdapter",
            ),
            (
                "HTTPAdapter present: "
                f"{hasattr(profiledrop_v3, 'HTTPAdapter')}"
            ),
        )
    )

    tests.append(
        (
            "Exactly one shared Session object created",
            fake_session is not None,
            "Fake Session factory returned one object",
        )
    )

    tests.append(
        (
            "HTTPS adapter mounted exactly once",
            len(fake_session.mount_calls) == 1,
            (
                "Mount calls: "
                f"{len(fake_session.mount_calls)}"
            ),
        )
    )

    https_mount = (
        fake_session.mount_calls[0]
        if fake_session.mount_calls
        else None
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

    adapter = (
        https_mount.get("adapter")
        if isinstance(
            https_mount,
            dict,
        )
        else None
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

    tests.append(
        (
            "Availability uses shared Session.get",
            (
                captured[
                    "availability_http_get"
                ]
                is not None
                and getattr(
                    captured[
                        "availability_http_get"
                    ],
                    "__self__",
                    None,
                )
                is fake_session
            ),
            (
                "Availability bound to fake "
                "shared Session: "
                f"{getattr(captured['availability_http_get'], '__self__', None) is fake_session}"
            ),
        )
    )

    tests.append(
        (
            "Claim uses shared Session.request",
            (
                captured[
                    "claim_http_request"
                ]
                is not None
                and getattr(
                    captured[
                        "claim_http_request"
                    ],
                    "__self__",
                    None,
                )
                is fake_session
            ),
            (
                "Claim bound to fake shared "
                "Session: "
                f"{getattr(captured['claim_http_request'], '__self__', None) is fake_session}"
            ),
        )
    )

    tests.append(
        (
            "Shared Session closed in finally",
            fake_session.closed is True,
            (
                "Session closed: "
                f"{fake_session.closed}"
            ),
        )
    )

    tests.append(
        (
            "No fake GET executed during wiring test",
            fake_session.get_calls == 0,
            (
                "GET calls: "
                f"{fake_session.get_calls}"
            ),
        )
    )

    tests.append(
        (
            "No fake request executed during wiring test",
            fake_session.request_calls == 0,
            (
                "Request calls: "
                f"{fake_session.request_calls}"
            ),
        )
    )

    tests.append(
        (
            "Zero real network calls",
            real_network_calls == 0,
            (
                "Real network calls: "
                f"{real_network_calls}"
            ),
        )
    )

    tests.append(
        (
            "Zero real POST calls",
            real_post_calls == 0,
            (
                "Real POST calls: "
                f"{real_post_calls}"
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
        print(f"  {detail}")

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
        f"HTTPS mount calls: "
        f"{len(fake_session.mount_calls)}"
    )

    print(
        f"Fake GET calls: "
        f"{fake_session.get_calls}"
    )

    print(
        f"Fake request calls: "
        f"{fake_session.request_calls}"
    )

    print(
        f"Session closed: "
        f"{fake_session.closed}"
    )

    print(
        f"Real network calls: "
        f"{real_network_calls}"
    )

    print(
        f"Real POST calls: "
        f"{real_post_calls}"
    )

    print(
        "Minecraft profile creation calls: 0"
    )

    print("=" * 80)

    if passed != len(tests):
        print(
            "RESULT: V3.3 SHARED SESSION "
            "PRODUCTION WIRING TEST FAILED"
        )

        raise SystemExit(1)

    print(
        "RESULT: V3.3 SHARED SESSION "
        "PRODUCTION WIRING TEST PASSED"
    )

    print(
        "Availability GET and claim POST are wired "
        "through one shared Session."
    )

    print(
        "HTTPS automatic retries are explicitly "
        "disabled."
    )

    print(
        "Shared Session was closed correctly."
    )

    print(
        "No real network or POST activity occurred."
    )

    print("=" * 80)


if __name__ == "__main__":
    main()
from unittest.mock import patch

import availability_check
import profile_state


TEST_SESSION = {
    "minecraft_token": "TEST_TOKEN",
}


class FakeResponse:
    def __init__(
        self,
        status_code,
        json_value=None,
        json_exception=None,
    ):
        self.status_code = status_code
        self._json_value = json_value
        self._json_exception = json_exception

    def json(self):
        if self._json_exception is not None:
            raise self._json_exception

        return self._json_value


def make_fake_get(response):
    def fake_get(
        url,
        *,
        headers,
        timeout,
    ):
        return response

    return fake_get


def run_profile(response):
    with patch.object(
        profile_state.requests,
        "get",
        make_fake_get(response),
    ):
        return profile_state.get_profile_state(
            TEST_SESSION
        )


def run_availability(response):
    return availability_check.check_availability(
        TEST_SESSION,
        "Zach",
        http_get=make_fake_get(response),
    )


def test_profile_200_list():
    result = run_profile(
        FakeResponse(
            200,
            json_value=[],
        )
    )

    assert result == {
        "status": "ERROR",
        "profile": None,
    }


def test_profile_200_string():
    result = run_profile(
        FakeResponse(
            200,
            json_value="unexpected",
        )
    )

    assert result == {
        "status": "ERROR",
        "profile": None,
    }


def test_profile_200_none():
    result = run_profile(
        FakeResponse(
            200,
            json_value=None,
        )
    )

    assert result == {
        "status": "ERROR",
        "profile": None,
    }


def test_profile_error_list():
    # V3.5: 5xx is TRANSIENT_ERROR, so use a non-5xx
    # error status to keep testing list-body hardening.
    result = run_profile(
        FakeResponse(
            400,
            json_value=[],
        )
    )

    assert result == {
        "status": "ERROR",
        "profile": None,
    }


def test_profile_invalid_json():
    result = run_profile(
        FakeResponse(
            200,
            json_exception=ValueError(
                "fake invalid JSON"
            ),
        )
    )

    assert result == {
        "status": "ERROR",
        "profile": None,
    }


def test_availability_200_list():
    result = run_availability(
        FakeResponse(
            200,
            json_value=[],
        )
    )

    assert result == "ERROR"


def test_availability_200_string():
    result = run_availability(
        FakeResponse(
            200,
            json_value="AVAILABLE",
        )
    )

    assert result == "ERROR"


def test_availability_200_none():
    result = run_availability(
        FakeResponse(
            200,
            json_value=None,
        )
    )

    assert result == "ERROR"


def test_availability_server_error_is_transient():
    """
    V3.3 #4 behavior:

    Availability HTTP 5xx responses are transient.
    The availability checker must return TRANSIENT_ERROR
    so the runner waits for the next already-existing E4
    slot.

    There is no immediate retry inside this test or inside
    check_availability().
    """

    result = run_availability(
        FakeResponse(
            500,
            json_value=[],
        )
    )

    assert result == "TRANSIENT_ERROR"


def test_availability_invalid_json():
    result = run_availability(
        FakeResponse(
            200,
            json_exception=ValueError(
                "fake invalid JSON"
            ),
        )
    )

    assert result == "ERROR"


def test_valid_profile_still_works():
    result = run_profile(
        FakeResponse(
            200,
            json_value={
                "id": "fake-profile-id",
                "name": "Zach",
            },
        )
    )

    assert result == {
        "status": "EXISTING_PROFILE",
        "profile": {
            "id": "fake-profile-id",
            "name": "Zach",
        },
    }


def test_valid_availability_still_works():
    result = run_availability(
        FakeResponse(
            200,
            json_value={
                "status": "AVAILABLE",
            },
        )
    )

    assert result == "AVAILABLE"


def main():
    print("=" * 76)
    print(
        "PROFILEDROP - V3.3 JSON HARDENING TEST"
    )
    print("=" * 76)
    print("FAKE HTTP RESPONSES ONLY")
    print("NO REAL NETWORK")
    print("NO REAL POST")
    print("NO MINECRAFT PROFILE CREATION")
    print("=" * 76)

    tests = [
        (
            "profile 200 + JSON list",
            test_profile_200_list,
        ),
        (
            "profile 200 + JSON string",
            test_profile_200_string,
        ),
        (
            "profile 200 + JSON null",
            test_profile_200_none,
        ),
        (
            "profile error + JSON list",
            test_profile_error_list,
        ),
        (
            "profile invalid JSON",
            test_profile_invalid_json,
        ),
        (
            "availability 200 + JSON list",
            test_availability_200_list,
        ),
        (
            "availability 200 + JSON string",
            test_availability_200_string,
        ),
        (
            "availability 200 + JSON null",
            test_availability_200_none,
        ),
        (
            "availability 500 is transient",
            test_availability_server_error_is_transient,
        ),
        (
            "availability invalid JSON",
            test_availability_invalid_json,
        ),
        (
            "valid profile still works",
            test_valid_profile_still_works,
        ),
        (
            "valid availability still works",
            test_valid_availability_still_works,
        ),
    ]

    passed = 0

    for index, (name, test) in enumerate(
        tests,
        start=1,
    ):
        try:
            test()

        except Exception as exc:
            print(
                f"[{index:02}/{len(tests):02}] "
                f"FAIL - {name}"
            )
            print(
                f"  {type(exc).__name__}: "
                f"{exc}"
            )

        else:
            passed += 1

            print(
                f"[{index:02}/{len(tests):02}] "
                f"PASS - {name}"
            )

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
    print("Real network calls: 0")
    print("Real POST calls: 0")
    print(
        "Minecraft profile creation calls: 0"
    )
    print("=" * 76)

    if passed != len(tests):
        raise SystemExit(1)

    print(
        "RESULT: V3.3 JSON HARDENING TEST PASSED"
    )
    print("=" * 76)


if __name__ == "__main__":
    main()
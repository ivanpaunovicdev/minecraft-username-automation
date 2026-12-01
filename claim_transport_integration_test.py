from claim import (
    ClaimStatus,
    build_claim_request,
)
from claim_transport import submit_claim_request
from claim_outcome import (
    OutcomeAction,
    decide_outcome_action,
    evaluate_profile_verification,
)


TARGET = "Zach"

TEST_SESSION = {
    "minecraft_token": "TEST_TOKEN",
}


class FakeResponse:
    def __init__(self, status_code, data=None):
        self.status_code = status_code
        self._data = data

    def json(self):
        if isinstance(self._data, Exception):
            raise self._data

        if self._data is None:
            return {}

        return self._data


def make_sender(response):
    def sender(**kwargs):
        # Verify that the real request builder produced
        # the expected transport arguments.
        assert kwargs["method"] == "POST"

        assert kwargs["url"].endswith(
            "/minecraft/profile"
        )

        assert kwargs["json"] == {
            "profileName": TARGET,
        }

        authorization = kwargs[
            "headers"
        ].get("Authorization")

        assert authorization == (
            "Bearer TEST_TOKEN"
        )

        return response

    return sender


def timeout_sender(**kwargs):
    raise TimeoutError(
        "Simulated transport timeout"
    )


def connection_error_sender(**kwargs):
    raise ConnectionError(
        "Simulated connection failure"
    )


def run_transport(sender):
    request_data = build_claim_request(
        TEST_SESSION,
        TARGET,
    )

    return submit_claim_request(
        request_data,
        sender=sender,
    )


def run_case(
    number,
    name,
    sender,
    expected_status,
):
    print("-" * 68)
    print(f"{number}. {name}")
    print("-" * 68)

    result = run_transport(sender)

    actual = result["status"]
    passed = actual == expected_status

    print(f"Expected status: {expected_status}")
    print(f"Actual status:   {actual}")
    print(
        f"Transport result: "
        f"{'PASS' if passed else 'FAIL'}"
    )
    print()

    return passed, result


def main():
    print("=" * 68)
    print(
        "PROFILEDROP - CLAIM TRANSPORT "
        "INTEGRATION TEST"
    )
    print("=" * 68)
    print("FULL CLAIM PIPELINE WITH FAKE HTTP SENDER")
    print("NO NETWORK / NO MINECRAFT REQUESTS")
    print("=" * 68)
    print()

    passed = 0
    total = 0

    # ------------------------------------------------
    # 1. SUCCESS
    # ------------------------------------------------

    ok, result = run_case(
        1,
        "HTTP success",
        make_sender(
            FakeResponse(
                200,
                {
                    "id": "fake-profile-id",
                    "name": TARGET,
                },
            )
        ),
        ClaimStatus.SUCCESS,
    )

    total += 1
    passed += int(ok)

    action = decide_outcome_action(
        result["status"]
    )

    outcome_ok = (
        action == OutcomeAction.VERIFY_PROFILE
    )

    print(
        "[PASS] Success requires verification."
        if outcome_ok
        else
        "[FAIL] Success outcome policy incorrect."
    )

    total += 1
    passed += int(outcome_ok)

    # ------------------------------------------------
    # 2. DUPLICATE
    # ------------------------------------------------

    ok, result = run_case(
        2,
        "Duplicate response",
        make_sender(
            FakeResponse(
                400,
                {
                    "error": "DUPLICATE",
                    "errorMessage":
                        "Name already exists",
                },
            )
        ),
        ClaimStatus.DUPLICATE,
    )

    total += 1
    passed += int(ok)

    action = decide_outcome_action(
        result["status"]
    )

    outcome_ok = (
        action == OutcomeAction.STOP
    )

    print(
        "[PASS] Duplicate stops flow."
        if outcome_ok
        else
        "[FAIL] Duplicate outcome policy incorrect."
    )

    total += 1
    passed += int(outcome_ok)

    # ------------------------------------------------
    # 3. RATE LIMIT
    # ------------------------------------------------

    ok, result = run_case(
        3,
        "Rate limited",
        make_sender(
            FakeResponse(429)
        ),
        ClaimStatus.RATE_LIMITED,
    )

    total += 1
    passed += int(ok)

    action = decide_outcome_action(
        result["status"]
    )

    outcome_ok = (
        action == OutcomeAction.STOP
    )

    print(
        "[PASS] Rate limit stops flow."
        if outcome_ok
        else
        "[FAIL] Rate-limit policy incorrect."
    )

    total += 1
    passed += int(outcome_ok)

    # ------------------------------------------------
    # 4. TIMEOUT
    # ------------------------------------------------

    ok, result = run_case(
        4,
        "Transport timeout",
        timeout_sender,
        ClaimStatus.TIMEOUT,
    )

    total += 1
    passed += int(ok)

    action = decide_outcome_action(
        result["status"]
    )

    outcome_ok = (
        action == OutcomeAction.VERIFY_PROFILE
    )

    print(
        "[PASS] Timeout requires verification."
        if outcome_ok
        else
        "[FAIL] Timeout policy incorrect."
    )

    total += 1
    passed += int(outcome_ok)

    # ------------------------------------------------
    # 5. CONNECTION ERROR
    # ------------------------------------------------

    ok, result = run_case(
        5,
        "Connection error",
        connection_error_sender,
        ClaimStatus.CONNECTION_ERROR,
    )

    total += 1
    passed += int(ok)

    action = decide_outcome_action(
        result["status"]
    )

    outcome_ok = (
        action == OutcomeAction.VERIFY_PROFILE
    )

    print(
        "[PASS] Connection error requires verification."
        if outcome_ok
        else
        "[FAIL] Connection policy incorrect."
    )

    total += 1
    passed += int(outcome_ok)

    # ------------------------------------------------
    # 6. PROFILE VERIFICATION
    # ------------------------------------------------

    print("-" * 68)
    print("6. Post-attempt profile verification")
    print("-" * 68)

    verification = evaluate_profile_verification(
        profile_status="EXISTING_PROFILE",
        profile_name=TARGET,
        target_name=TARGET,
    )

    verify_ok = (
        verification["action"]
        == OutcomeAction.DONE
        and
        verification["result"]
        == "SUCCESS_VERIFIED"
    )

    print(
        "[PASS] Target profile verified."
        if verify_ok
        else
        "[FAIL] Target verification failed."
    )

    total += 1
    passed += int(verify_ok)

    # ------------------------------------------------
    # SUMMARY
    # ------------------------------------------------

    print()
    print("=" * 68)
    print("SUMMARY")
    print("=" * 68)
    print(f"Passed: {passed}/{total}")
    print(f"Failed: {total - passed}")

    if passed == total:
        print(
            "RESULT: CLAIM TRANSPORT "
            "INTEGRATION TEST PASSED"
        )
    else:
        print(
            "RESULT: CLAIM TRANSPORT "
            "INTEGRATION TEST FAILED"
        )

    print("=" * 68)
    print("Fake HTTP sender only.")
    print("No network request was performed.")
    print("No Minecraft profile was created.")
    print("=" * 68)


if __name__ == "__main__":
    main()
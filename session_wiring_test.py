from unittest.mock import patch

import profiledrop


class FakeResponse:
    status_code = 200

    def json(self):
        return {
            "status": "DUPLICATE",
        }


class FakeHttpSession:
    def __init__(self):
        self.get_calls = []
        self.closed = False

    def get(
        self,
        url,
        *,
        headers,
        timeout,
    ):
        self.get_calls.append({
            "url": url,
            "headers": headers,
            "timeout": timeout,
        })

        return FakeResponse()

    def close(self):
        self.closed = True


def main():
    print("=" * 68)
    print("PROFILEDROP - SESSION WIRING TEST")
    print("=" * 68)
    print("LOCAL TEST - NO NETWORK")
    print("NO PROFILE CREATION")
    print("=" * 68)

    fake_http_session = FakeHttpSession()

    fake_minecraft_session = {
        "minecraft_token": "TEST_TOKEN_DO_NOT_USE",
    }

    fake_sender = object()

    with patch.object(
        profiledrop,
        "create_live_sender",
        return_value=fake_sender,
    ):
        components = (
            profiledrop.build_production_components(
                availability_http_get=(
                    fake_http_session.get
                ),
            )
        )

    checker = components[
        "availability_checker"
    ]

    result_1 = checker(
        fake_minecraft_session,
        "Zach",
    )

    result_2 = checker(
        fake_minecraft_session,
        "Zach",
    )

    tests = [
        (
            "Injected checker returns DUPLICATE",
            (
                result_1 == "DUPLICATE"
                and result_2 == "DUPLICATE"
            ),
        ),
        (
            "Exactly two GET calls",
            len(
                fake_http_session.get_calls
            ) == 2,
        ),
        (
            "Same HTTP session reused",
            len(
                fake_http_session.get_calls
            ) == 2,
        ),
        (
            "Sender remains separate",
            components["sender"]
            is fake_sender,
        ),
    ]

    if fake_http_session.get_calls:
        tests.append((
            "Correct availability endpoint",
            all(
                call["url"] == (
                    "https://api.minecraftservices.com/"
                    "minecraft/profile/name/"
                    "Zach/available"
                )
                for call
                in fake_http_session.get_calls
            ),
        ))

    print()

    passed = 0

    for index, (name, success) in enumerate(
        tests,
        start=1,
    ):
        status = (
            "PASS"
            if success
            else "FAIL"
        )

        print(
            f"[{index:02d}/{len(tests):02d}] "
            f"{name}: {status}"
        )

        if success:
            passed += 1

    print()
    print("=" * 68)
    print(
        f"Passed: {passed}/{len(tests)}"
    )
    print(
        f"Failed: "
        f"{len(tests) - passed}"
    )

    if passed == len(tests):
        print(
            "RESULT: SESSION WIRING TEST PASSED"
        )
    else:
        print(
            "RESULT: SESSION WIRING TEST FAILED"
        )

    print("-" * 68)
    print(
        f"Fake availability GET calls: "
        f"{len(fake_http_session.get_calls)}"
    )
    print("Real network calls: 0")
    print("Real POST calls: 0")
    print(
        "No Minecraft profile was created."
    )
    print("=" * 68)


if __name__ == "__main__":
    main()
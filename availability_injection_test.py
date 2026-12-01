from availability_check import check_availability


class FakeResponse:
    def __init__(self, status_code, data):
        self.status_code = status_code
        self._data = data

    def json(self):
        return self._data


class FakeHttpGet:
    def __init__(self):
        self.calls = []

    def __call__(
        self,
        url,
        *,
        headers,
        timeout,
    ):
        self.calls.append({
            "url": url,
            "headers": headers,
            "timeout": timeout,
        })

        return FakeResponse(
            200,
            {
                "status": "DUPLICATE",
            },
        )


def main():
    print("=" * 64)
    print("AVAILABILITY HTTP INJECTION TEST")
    print("=" * 64)
    print("LOCAL TEST - NO NETWORK")
    print("NO PROFILE CREATION")
    print("=" * 64)

    fake_get = FakeHttpGet()

    fake_session = {
        "minecraft_token": "TEST_TOKEN_DO_NOT_USE",
    }

    result = check_availability(
        fake_session,
        "Zach",
        http_get=fake_get,
    )

    print()
    print("-" * 64)

    tests = []

    tests.append((
        "Returned DUPLICATE",
        result == "DUPLICATE",
    ))

    tests.append((
        "Exactly one HTTP GET call",
        len(fake_get.calls) == 1,
    ))

    if fake_get.calls:
        call = fake_get.calls[0]

        tests.append((
            "Correct availability endpoint",
            call["url"] == (
                "https://api.minecraftservices.com/"
                "minecraft/profile/name/Zach/available"
            ),
        ))

        tests.append((
            "Authorization header supplied",
            call["headers"].get(
                "Authorization"
            ) == "Bearer TEST_TOKEN_DO_NOT_USE",
        ))

        tests.append((
            "Accept header supplied",
            call["headers"].get(
                "Accept"
            ) == "application/json",
        ))

    passed = 0

    for name, success in tests:
        status = "PASS" if success else "FAIL"

        print(f"[{status}] {name}")

        if success:
            passed += 1

    print()
    print("=" * 64)
    print(
        f"RESULT: {passed}/{len(tests)} PASS"
    )

    if passed == len(tests):
        print(
            "HTTP injection behaves correctly."
        )
    else:
        print(
            "HTTP injection test FAILED."
        )

    print()
    print("No network request was sent.")
    print(
        "No profile-creation request was sent."
    )
    print("=" * 64)


if __name__ == "__main__":
    main()
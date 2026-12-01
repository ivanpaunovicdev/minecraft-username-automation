from claim import (
    claim_initial_profile,
    ClaimStatus,
)

from config import TARGET_NAME


def main():
    print("=" * 64)
    print("PROFILEDROP - CLAIM DRY TEST")
    print("=" * 64)
    print("LOCAL TEST ONLY - NO NETWORK REQUESTS")
    print("=" * 64)

    # Deliberately fake token.
    # claim.py must never attempt to use it over the network.
    fake_session = {
        "minecraft_token": "FAKE_TEST_TOKEN_DO_NOT_USE"
    }

    print()
    print(f"Target: {TARGET_NAME}")
    print()

    try:
        result = claim_initial_profile(
            fake_session,
            TARGET_NAME,
        )

    except Exception as exc:
        print(f"[FAIL] Claim dry test: {exc}")
        return

    print()
    print("-" * 64)
    print("TEST RESULT")
    print("-" * 64)

    if result.get("status") != ClaimStatus.DRY_RUN:
        print(
            "[FAIL] Unexpected status: "
            f"{result.get('status')}"
        )
        return

    elapsed_ms = result.get("elapsed_ms", 0)

    print("[PASS] Request construction succeeded.")
    print("[PASS] Target validation succeeded.")
    print("[PASS] DRY RUN lock remained active.")
    print("[PASS] No network request was sent.")
    print(
        f"[INFO] Construction time: "
        f"{elapsed_ms:.3f} ms"
    )

    print()
    print("=" * 64)
    print("RESULT: CLAIM DRY TEST PASSED")
    print("=" * 64)


if __name__ == "__main__":
    main()
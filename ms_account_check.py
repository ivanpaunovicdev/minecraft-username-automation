import msal

from auth_cache import load_cache


def mask_email(value):
    if not value or "@" not in value:
        return value or "UNKNOWN"

    local, domain = value.split("@", 1)

    if len(local) <= 2:
        masked_local = local[0] + "*"
    else:
        masked_local = (
            local[:2]
            + "*" * max(3, len(local) - 2)
        )

    return f"{masked_local}@{domain}"


def main():
    print("=" * 64)
    print("PROFILEDROP - MICROSOFT ACCOUNT CHECK")
    print("=" * 64)
    print("READ ONLY - NO AUTHENTICATION CHANGES")
    print("=" * 64)

    cache = load_cache()

    app = msal.PublicClientApplication(
        client_id=__import__("config").MICROSOFT_CLIENT_ID,
        authority="https://login.microsoftonline.com/consumers",
        token_cache=cache,
    )

    accounts = app.get_accounts()

    print()

    if not accounts:
        print("[FAIL] No Microsoft account found in MSAL cache.")
        return

    print(f"[PASS] Cached Microsoft accounts: {len(accounts)}")
    print()

    for index, account in enumerate(accounts, start=1):
        username = account.get("username")
        home_account_id = account.get("home_account_id")
        environment = account.get("environment")

        print(f"Account {index}")
        print("-" * 40)

        if username:
            print(
                f"Microsoft account: "
                f"{mask_email(username)}"
            )
        else:
            print(
                "Microsoft account: UNKNOWN"
            )

        print(
            f"Environment: "
            f"{environment or 'UNKNOWN'}"
        )

        if home_account_id:
            # Only show a small prefix. We do not need
            # the complete account identifier.
            print(
                "Account ID: "
                f"{home_account_id[:8]}..."
            )

        print()

    print("=" * 64)

    if len(accounts) == 1:
        print("RESULT: SINGLE CACHED ACCOUNT")
        print(
            "auth_cache.py will currently select "
            "this account."
        )
    else:
        print("RESULT: MULTIPLE CACHED ACCOUNTS")
        print(
            "Important: auth_cache.py currently uses "
            "accounts[0]."
        )

    print("=" * 64)
    print("No tokens were displayed.")
    print("No Minecraft request was sent.")


if __name__ == "__main__":
    main()
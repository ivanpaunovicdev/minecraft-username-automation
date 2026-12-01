import json
import os
import time

import msal

from config import MICROSOFT_CLIENT_ID
from logger import log


CACHE_FILE = "msal_cache.json"

AUTHORITY = "https://login.microsoftonline.com/consumers"
SCOPES = ["XboxLive.signin"]


def load_cache():
    cache = msal.SerializableTokenCache()

    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                cache.deserialize(f.read())

        except Exception:
            log("[WARN] Could not load existing token cache.")

    return cache


def save_cache(cache):
    if not cache.has_state_changed:
        return

    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            f.write(cache.serialize())

    except OSError as exc:
        log(f"[WARN] Could not save Microsoft token cache: {exc}")


def get_microsoft_token():
    cache = load_cache()

    app = msal.PublicClientApplication(
        client_id=MICROSOFT_CLIENT_ID,
        authority=AUTHORITY,
        token_cache=cache
    )

    accounts = app.get_accounts()

    # ------------------------------------------------
    # 1. Try cached Microsoft session first
    # ------------------------------------------------

    if accounts:
        log("[AUTH] Trying cached Microsoft session...")

        result = app.acquire_token_silent(
            scopes=SCOPES,
            account=accounts[0]
        )

        if result and "access_token" in result:
            save_cache(cache)

            log("[AUTH] Cached Microsoft token ready.")

            # Token is returned internally only.
            return result["access_token"]

        log(
            "[AUTH] Cached Microsoft session unavailable. "
            "Interactive login required."
        )

    else:
        log(
            "[AUTH] No cached Microsoft account found. "
            "Interactive login required."
        )

    # ------------------------------------------------
    # 2. Interactive device login
    # ------------------------------------------------

    flow = app.initiate_device_flow(
        scopes=SCOPES
    )

    if "user_code" not in flow:
        raise RuntimeError(
            "Could not start Microsoft device flow."
        )

    # IMPORTANT:
    # Keep this OUT of energy.log because the message contains
    # the temporary device-login code.
    print()
    print(flow["message"])
    print()

    result = app.acquire_token_by_device_flow(flow)

    if "access_token" not in result:
        error_description = result.get(
            "error_description",
            "Unknown Microsoft authentication error."
        )

        raise RuntimeError(
            "Microsoft authentication failed: "
            + str(error_description)
        )

    save_cache(cache)

    log("[AUTH] Microsoft authentication successful.")
    log("[AUTH] Token cache saved.")

    # Never print or log the token itself.
    return result["access_token"]


if __name__ == "__main__":
    print("=" * 55)
    print("PROFILEDROP - AUTH CACHE TEST")
    print("=" * 55)

    start = time.perf_counter()

    try:
        token = get_microsoft_token()

        elapsed_ms = (
            time.perf_counter() - start
        ) * 1000

        print()

        if token:
            log("Microsoft token: READY")
            log("Token value: HIDDEN")
            log(f"Auth time: {elapsed_ms:.2f} ms")

    except Exception as exc:
        log(f"[FAIL] Microsoft authentication: {exc}")
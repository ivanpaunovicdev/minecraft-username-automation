import os
import sys
import time
from datetime import datetime

from config import (
    TARGET_NAME,
    DROP_START,
    DROP_END,
    DRY_RUN,
    REQUEST_TIMEOUT,
    MAX_RETRIES,
    RETRY_DELAY,
)

from logger import LOG_FILE

from preauth import (
    build_session,
    AuthStatus,
)

from scheduler import get_window_state


def status(label, value, state="INFO"):
    print(
        f"{label:<24} "
        f"[{state:<4}] {value}"
    )


def check_configuration():
    errors = []

    if not TARGET_NAME:
        errors.append("Target is empty")

    if not 3 <= len(TARGET_NAME) <= 16:
        errors.append("Target length invalid")

    if DROP_END <= DROP_START:
        errors.append("Drop window invalid")

    if REQUEST_TIMEOUT <= 0:
        errors.append(
            "REQUEST_TIMEOUT invalid"
        )

    if MAX_RETRIES < 1:
        errors.append(
            "MAX_RETRIES invalid"
        )

    if RETRY_DELAY < 0:
        errors.append(
            "RETRY_DELAY invalid"
        )

    return errors


def check_logger():
    try:
        parent = LOG_FILE.parent

        if not parent.exists():
            return (
                False,
                "Log directory missing"
            )

        if not os.access(
            parent,
            os.W_OK
        ):
            return (
                False,
                "Log directory not writable"
            )

        return (
            True,
            str(LOG_FILE)
        )

    except Exception as exc:
        return (
            False,
            str(exc)
        )


def print_overall(value):
    print()
    print("=" * 68)
    print(f"OVERALL: {value}")
    print("=" * 68)


def main():
    print("=" * 68)
    print("PROFILEDROP - DIAGNOSTICS")
    print("=" * 68)

    print(
        "READ-ONLY SYSTEM CHECK - "
        "NO PROFILE-NAME REQUESTS"
    )

    print("=" * 68)
    print()

    # ------------------------------------------------
    # CONFIGURATION
    # ------------------------------------------------

    errors = check_configuration()

    if errors:
        status(
            "Configuration",
            "; ".join(errors),
            "FAIL"
        )

        print_overall(
            "BLOCKED"
        )

        return 1

    status(
        "Configuration",
        "Valid",
        "PASS"
    )

    status(
        "Target",
        TARGET_NAME,
        "PASS"
    )

    # ------------------------------------------------
    # DROP WINDOW
    # ------------------------------------------------

    now = datetime.now()

    window_state = get_window_state(
        now
    )

    status(
        "Current time",
        now.strftime(
            "%Y-%m-%d %H:%M:%S.%f"
        )[:-3],
        "INFO"
    )

    status(
        "Drop starts",
        DROP_START.strftime(
            "%Y-%m-%d %H:%M:%S"
        ),
        "INFO"
    )

    status(
        "Drop ends",
        DROP_END.strftime(
            "%Y-%m-%d %H:%M:%S"
        ),
        "INFO"
    )

    if window_state == "BEFORE":
        seconds = (
            DROP_START - now
        ).total_seconds()

        status(
            "Drop window",
            (
                f"BEFORE "
                f"({seconds:.1f}s remaining)"
            ),
            "PASS"
        )

    elif window_state == "ACTIVE":
        seconds = (
            DROP_END - now
        ).total_seconds()

        status(
            "Drop window",
            (
                f"ACTIVE "
                f"({seconds:.1f}s remaining)"
            ),
            "PASS"
        )

    else:
        status(
            "Drop window",
            "EXPIRED",
            "FAIL"
        )

        print_overall(
            "BLOCKED"
        )

        return 1

    # ------------------------------------------------
    # SAFETY MODE
    # ------------------------------------------------

    if DRY_RUN:
        status(
            "Safety mode",
            "DRY RUN enabled",
            "PASS"
        )

    else:
        status(
            "Safety mode",
            "LIVE mode configured",
            "WARN"
        )

    # ------------------------------------------------
    # LOGGER
    # ------------------------------------------------

    logger_ok, logger_info = (
        check_logger()
    )

    status(
        "Logger",
        logger_info,
        (
            "PASS"
            if logger_ok
            else "FAIL"
        )
    )

    if not logger_ok:
        print_overall(
            "BLOCKED"
        )

        return 1

    # ------------------------------------------------
    # NETWORK CONFIGURATION
    # ------------------------------------------------

    status(
        "Request timeout",
        f"{REQUEST_TIMEOUT}s",
        "PASS"
    )

    status(
        "Max retries",
        str(MAX_RETRIES),
        "PASS"
    )

    status(
        "Retry delay",
        f"{RETRY_DELAY:.3f}s",
        "PASS"
    )

    # ------------------------------------------------
    # AUTHENTICATION
    # ------------------------------------------------

    print()
    print("-" * 68)
    print("AUTHENTICATION CHECK")
    print("-" * 68)

    auth_start = time.perf_counter()

    try:
        auth_result = build_session()

    except Exception as exc:
        status(
            "Authentication",
            (
                "Unexpected error: "
                f"{exc}"
            ),
            "FAIL"
        )

        print_overall(
            "BLOCKED"
        )

        return 1

    auth_ms = (
        time.perf_counter()
        - auth_start
    ) * 1000

    print()
    print("-" * 68)
    print("DIAGNOSTIC SUMMARY")
    print("-" * 68)

    # ------------------------------------------------
    # VALIDATE AUTH RESULT
    # ------------------------------------------------

    if not isinstance(
        auth_result,
        dict
    ):
        status(
            "Authentication",
            "Invalid result returned",
            "FAIL"
        )

        status(
            "Live requests",
            "DISABLED",
            "PASS"
        )

        print_overall(
            "BLOCKED"
        )

        return 1

    auth_status = auth_result.get(
        "status"
    )

    # ------------------------------------------------
    # APPID APPROVAL PENDING
    # ------------------------------------------------

    if (
        auth_status
        == AuthStatus.APPROVAL_PENDING
    ):
        status(
            "Minecraft AppID",
            "APPROVAL PENDING",
            "WAIT"
        )

        status(
            "Minecraft session",
            "NOT AVAILABLE",
            "WAIT"
        )

        status(
            "Auth check time",
            f"{auth_ms:.2f} ms",
            "INFO"
        )

        status(
            "Token output",
            "HIDDEN",
            "PASS"
        )

        status(
            "Live requests",
            "DISABLED",
            "PASS"
        )

        print_overall(
            "PRE-APPROVAL READY"
        )

        print(
            "Local checks passed and the "
            "authentication chain reached "
            "Minecraft Services."
        )

        print(
            "Minecraft AppID approval is "
            "still pending."
        )

        return 0

    # ------------------------------------------------
    # AUTHENTICATION FAILURE
    # ------------------------------------------------

    if (
        auth_status
        == AuthStatus.AUTH_FAILED
    ):
        reason = (
            auth_result.get("reason")
            or
            "Unknown authentication failure"
        )

        status(
            "Authentication",
            reason,
            "FAIL"
        )

        status(
            "Auth check time",
            f"{auth_ms:.2f} ms",
            "INFO"
        )

        status(
            "Live requests",
            "DISABLED",
            "PASS"
        )

        print_overall(
            "BLOCKED"
        )

        return 1

    # ------------------------------------------------
    # UNKNOWN AUTH STATE
    # ------------------------------------------------

    if auth_status != AuthStatus.READY:
        status(
            "Authentication",
            "Unknown authentication state",
            "FAIL"
        )

        status(
            "Auth check time",
            f"{auth_ms:.2f} ms",
            "INFO"
        )

        status(
            "Live requests",
            "DISABLED",
            "PASS"
        )

        print_overall(
            "BLOCKED"
        )

        return 1

    # ------------------------------------------------
    # MINECRAFT SESSION AVAILABLE
    # ------------------------------------------------

    session = auth_result.get(
        "session"
    )

    if not isinstance(
        session,
        dict
    ):
        status(
            "Minecraft session",
            "Session data missing",
            "FAIL"
        )

        status(
            "Live requests",
            "DISABLED",
            "PASS"
        )

        print_overall(
            "BLOCKED"
        )

        return 1

    if not session.get(
        "minecraft_token"
    ):
        status(
            "Minecraft session",
            "Token missing",
            "FAIL"
        )

        status(
            "Live requests",
            "DISABLED",
            "PASS"
        )

        print_overall(
            "BLOCKED"
        )

        return 1

    # ------------------------------------------------
    # READY
    # ------------------------------------------------

    status(
        "Minecraft AppID",
        "APPROVED",
        "PASS"
    )

    status(
        "Minecraft session",
        "READY",
        "PASS"
    )

    status(
        "Auth check time",
        f"{auth_ms:.2f} ms",
        "INFO"
    )

    status(
        "Token output",
        "HIDDEN",
        "PASS"
    )

    status(
        "Live requests",
        "DISABLED",
        "PASS"
    )

    print_overall(
        "AUTH READY / SAFETY LOCK ACTIVE"
    )

    print(
        "Minecraft authentication is "
        "available."
    )

    print(
        "This diagnostic performs no "
        "profile-name operation."
    )

    return 0


if __name__ == "__main__":
    sys.exit(
        main()
    )
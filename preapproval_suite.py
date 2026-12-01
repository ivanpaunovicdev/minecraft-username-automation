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
from preauth import build_session, AuthStatus
from scheduler import get_window_state


passed = 0
failed = 0
warnings = 0


def result(name, success, detail=""):
    global passed, failed

    if success:
        passed += 1
        state = "PASS"
    else:
        failed += 1
        state = "FAIL"

    suffix = f" | {detail}" if detail else ""

    print(
        f"[{state}] {name}{suffix}"
    )


def warning(name, detail=""):
    global warnings

    warnings += 1

    suffix = f" | {detail}" if detail else ""

    print(
        f"[WARN] {name}{suffix}"
    )


def section(name):
    print()
    print("-" * 68)
    print(name)
    print("-" * 68)


def test_configuration():
    section("1. CONFIGURATION")

    ok = True
    problems = []

    if not TARGET_NAME:
        ok = False
        problems.append("target empty")

    elif not 3 <= len(TARGET_NAME) <= 16:
        ok = False
        problems.append("target length invalid")

    if DROP_END <= DROP_START:
        ok = False
        problems.append("drop window invalid")

    if REQUEST_TIMEOUT <= 0:
        ok = False
        problems.append("request timeout invalid")

    if MAX_RETRIES < 1:
        ok = False
        problems.append("max retries invalid")

    if RETRY_DELAY < 0:
        ok = False
        problems.append("retry delay invalid")

    detail = (
        ", ".join(problems)
        if problems
        else TARGET_NAME
    )

    result(
        "Configuration",
        ok,
        detail
    )

    return ok


def test_drop_window():
    section("2. DROP WINDOW")

    now = datetime.now()

    try:
        state = get_window_state(now)

    except Exception as exc:
        result(
            "Scheduler state",
            False,
            str(exc)
        )
        return False

    valid_state = state in {
        "BEFORE",
        "ACTIVE",
        "EXPIRED",
    }

    result(
        "Scheduler state",
        valid_state,
        state
    )

    if not valid_state:
        return False

    if state == "EXPIRED":
        result(
            "Drop window usable",
            False,
            "window already expired"
        )
        return False

    if state == "BEFORE":
        remaining = (
            DROP_START - now
        ).total_seconds()

        result(
            "Drop window usable",
            remaining > 0,
            f"{remaining:.1f}s until start"
        )

        return remaining > 0

    remaining = (
        DROP_END - now
    ).total_seconds()

    result(
        "Drop window usable",
        remaining > 0,
        f"{remaining:.1f}s until end"
    )

    return remaining > 0


def test_safety():
    section("3. SAFETY LOCK")

    result(
        "DRY_RUN enabled",
        DRY_RUN is True,
        f"DRY_RUN={DRY_RUN}"
    )

    if DRY_RUN is not True:
        return False

    result(
        "Pre-approval live lock",
        True,
        "suite performs no profile-name requests"
    )

    return True


def test_logger():
    section("4. LOGGER")

    try:
        parent = LOG_FILE.parent

        directory_ok = parent.exists()

        result(
            "Log directory exists",
            directory_ok,
            str(parent)
        )

        if not directory_ok:
            return False

        writable = os.access(
            parent,
            os.W_OK
        )

        result(
            "Log directory writable",
            writable,
            str(parent)
        )

        if not writable:
            return False

        # Write a harmless test line directly.
        marker = (
            "[PREAPPROVAL_SUITE] "
            "Logger write test."
        )

        with LOG_FILE.open(
            "a",
            encoding="utf-8"
        ) as file:
            file.write(
                marker + "\n"
            )

        result(
            "Logger write test",
            True,
            str(LOG_FILE)
        )

        return True

    except Exception as exc:
        result(
            "Logger",
            False,
            str(exc)
        )

        return False


def test_scheduler_precision(
    iterations=10,
    delay=0.050
):
    section("5. LOCAL SCHEDULER PRECISION")

    delays = []

    try:
        for _ in range(iterations):
            target = (
                time.perf_counter()
                + delay
            )

            while True:
                remaining = (
                    target
                    - time.perf_counter()
                )

                if remaining <= 0:
                    break

                if remaining > 0.005:
                    time.sleep(
                        remaining - 0.002
                    )

            detected = time.perf_counter()

            delay_ms = (
                detected - target
            ) * 1000

            delays.append(delay_ms)

    except Exception as exc:
        result(
            "Scheduler precision",
            False,
            str(exc)
        )

        return False

    average = (
        sum(delays)
        / len(delays)
    )

    maximum = max(delays)

    # This is intentionally generous.
    # It is a local sanity test, not an API
    # latency measurement.
    stable = (
        average < 10.0
        and maximum < 25.0
    )

    result(
        "Scheduler precision",
        stable,
        (
            f"avg={average:.3f}ms "
            f"max={maximum:.3f}ms"
        )
    )

    return stable


def test_authentication():
    section("6. AUTHENTICATION CHAIN")

    start = time.perf_counter()

    try:
        auth_result = build_session()

    except Exception as exc:
        result(
            "Authentication chain",
            False,
            f"unexpected exception: {exc}"
        )

        return False

    elapsed_ms = (
        time.perf_counter()
        - start
    ) * 1000

    if not isinstance(
        auth_result,
        dict
    ):
        result(
            "Authentication result",
            False,
            "invalid result type"
        )

        return False

    auth_status = auth_result.get(
        "status"
    )

    if (
        auth_status
        == AuthStatus.APPROVAL_PENDING
    ):
        result(
            "Authentication chain",
            True,
            f"{elapsed_ms:.2f}ms"
        )

        result(
            "Minecraft AppID state",
            True,
            "APPROVAL_PENDING (expected)"
        )

        result(
            "Minecraft session lock",
            auth_result.get("session") is None,
            "session unavailable"
        )

        return True

    if (
        auth_status
        == AuthStatus.AUTH_FAILED
    ):
        reason = (
            auth_result.get("reason")
            or
            "unknown authentication failure"
        )

        result(
            "Authentication chain",
            False,
            reason
        )

        return False

    if auth_status == AuthStatus.READY:
        session = auth_result.get(
            "session"
        )

        token_ready = (
            isinstance(session, dict)
            and bool(
                session.get(
                    "minecraft_token"
                )
            )
        )

        result(
            "Authentication chain",
            token_ready,
            f"READY in {elapsed_ms:.2f}ms"
        )

        if token_ready:
            warning(
                "Minecraft AppID",
                (
                    "approval appears to be active; "
                    "post-approval testing can begin"
                )
            )

        return token_ready

    result(
        "Authentication chain",
        False,
        "unknown authentication state"
    )

    return False


def main():
    print("=" * 68)
    print("PROFILEDROP - PRE-APPROVAL TEST SUITE")
    print("=" * 68)

    print(
        "READ-ONLY / LOCAL TESTING"
    )

    print(
        "NO PROFILE-NAME REQUESTS"
    )

    print("=" * 68)

    started = time.perf_counter()

    configuration_ok = (
        test_configuration()
    )

    window_ok = (
        test_drop_window()
        if configuration_ok
        else False
    )

    safety_ok = test_safety()
    logger_ok = test_logger()

    scheduler_ok = (
        test_scheduler_precision()
    )

    auth_ok = (
        test_authentication()
        if configuration_ok
        else False
    )

    elapsed = (
        time.perf_counter()
        - started
    )

    print()
    print("=" * 68)
    print("FINAL RESULT")
    print("=" * 68)

    total = passed + failed

    print(
        f"Passed:    {passed}/{total}"
    )

    print(
        f"Failed:    {failed}"
    )

    print(
        f"Warnings:  {warnings}"
    )

    print(
        f"Runtime:   {elapsed:.2f}s"
    )

    print("-" * 68)

    critical_ok = all(
        (
            configuration_ok,
            window_ok,
            safety_ok,
            logger_ok,
            scheduler_ok,
            auth_ok,
        )
    )

    if critical_ok and failed == 0:
        print(
            "STATE: PRE-APPROVAL READY"
        )

        print()
        print(
            "All pre-approval checks passed."
        )

        print(
            "No profile-name request was sent."
        )

        print(
            "System may remain locked while "
            "waiting for Minecraft AppID approval."
        )

        print("=" * 68)

        return 0

    print(
        "STATE: PRE-APPROVAL CHECK FAILED"
    )

    print()
    print(
        "One or more checks require attention."
    )

    print(
        "Live operation must remain disabled."
    )

    print("=" * 68)

    return 1


if __name__ == "__main__":
    sys.exit(
        main()
    )
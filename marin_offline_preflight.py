"""Local-only, read-only preflight for the configured profile-drop window.

No authentication, network calls, sender creation, or marker mutation.
"""
from datetime import datetime
from pathlib import Path
import sys

from config import (
    TARGET_NAME, DROP_START, DROP_END,
    POLL_INTERVAL_SECONDS, DRY_RUN, LIVE_CLAIM_ARMED,
)
from schedule_builder import build_uniform_schedule, validate_schedule


def print_check(label, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {label}" + (f" — {detail}" if detail else ""))
    return bool(ok)


def main():
    print("=" * 72)
    print("PROFILEDROP — LOCAL READ-ONLY PREFLIGHT")
    print(f"TARGET: {TARGET_NAME}")
    print(f"DROP START: {DROP_START}")
    print(f"DROP END:   {DROP_END}")
    print("NO AUTHENTICATION / NO NETWORK / NO CLAIM POST")
    print("=" * 72)

    checks = []
    target_ok = (
        isinstance(TARGET_NAME, str)
        and 3 <= len(TARGET_NAME) <= 16
        and all(c.isascii() and (c.isalnum() or c == "_") for c in TARGET_NAME)
    )
    checks.append(print_check("Username format", target_ok, str(TARGET_NAME)))

    window_ok = (
        isinstance(DROP_START, datetime)
        and isinstance(DROP_END, datetime)
        and DROP_START < DROP_END
    )
    checks.append(print_check("Drop window", window_ok))

    locked = DRY_RUN is True and LIVE_CLAIM_ARMED is False
    checks.append(print_check(
        "Safety flags locked", locked,
        f"DRY_RUN={DRY_RUN}, LIVE_CLAIM_ARMED={LIVE_CLAIM_ARMED}",
    ))

    marker = Path(__file__).resolve().parent / "state" / f"{str(TARGET_NAME).lower()}.claim"
    marker_absent = not marker.exists()
    checks.append(print_check("Persistent marker absent", marker_absent, str(marker)))
    if not marker_absent:
        print("Do NOT remove or reset the marker automatically.")

    if window_ok:
        now = datetime.now(DROP_START.tzinfo) if DROP_START.tzinfo else datetime.now()
        try:
            before = now < DROP_START
            state = "BEFORE" if before else ("ACTIVE" if now <= DROP_END else "EXPIRED")
        except (TypeError, ValueError) as exc:
            before, state = False, f"INVALID ({exc})"
        checks.append(print_check("Current window is BEFORE", before, f"{state}, now={now}"))

        window_seconds = (DROP_END - DROP_START).total_seconds()
        try:
            schedule = build_uniform_schedule(window_seconds, POLL_INTERVAL_SECONDS)
            errors = validate_schedule(schedule, window_seconds)
            if errors:
                raise ValueError("; ".join(errors))
            schedule_ok = True
            detail = (
                f"interval={POLL_INTERVAL_SECONDS}s, polls={len(schedule)}, "
                f"last={schedule[-1]:.3f}s / {window_seconds:.3f}s"
            )
        except (TypeError, ValueError, OverflowError) as exc:
            schedule_ok = False
            detail = str(exc)
        checks.append(print_check("Full-window schedule", schedule_ok, detail))
    else:
        checks.append(print_check("Current window is BEFORE", False, "Invalid window"))
        checks.append(print_check("Full-window schedule", False, "Invalid window"))

    print("=" * 72)
    print(f"Passed: {sum(checks)}/{len(checks)}")
    print("RESULT: LOCAL PREFLIGHT " + ("PASSED" if all(checks) else "FAILED"))
    print("Authentication, profile state and availability were NOT tested.")
    print("No network requests or profile-creation requests were sent.")
    print("=" * 72)
    return 0 if all(checks) else 1


if __name__ == "__main__":
    sys.exit(main())

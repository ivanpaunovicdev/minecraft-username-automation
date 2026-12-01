"""
V3.6 SCHEDULE WIRING + PREFLIGHT TEST

Checks that:
- profiledrop_v3 validates the schedule BEFORE requests.Session,
  the live sender, authentication and the runner;
- an invalid schedule stops startup with zero network activity;
- final_preflight reports schedule coverage and window state
  locally, before authentication, using the same builder/config
  values as production.

NO REAL NETWORK. NO AUTH. NO POST. Marker paths are temporary.
"""

import contextlib
import io
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import final_preflight
import profiledrop_v3
import schedule_builder as sb


RESULTS = []


def report(name, ok, detail=""):
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}")
    if detail:
        print(f"       {detail}")


class Counters:
    def __init__(self):
        self.sessions = 0
        self.auth = 0
        self.runner = 0
        self.network = 0


def fake_session_factory(counters):
    class FakeSession:
        def __init__(self):
            counters.sessions += 1

        def mount(self, *a, **k):
            return None

        def get(self, *a, **k):
            counters.network += 1
            raise AssertionError("network GET in test")

        def request(self, *a, **k):
            counters.network += 1
            raise AssertionError("network request in test")

        def close(self):
            return None

    return FakeSession


def run_profiledrop(interval):
    counters = Counters()
    out = io.StringIO()

    def fake_auth():
        counters.auth += 1
        return {"status": "NOT_READY"}

    def fake_runner(**kwargs):
        counters.runner += 1
        return {"result": "STOP"}

    with tempfile.TemporaryDirectory() as d:
        marker = os.path.join(d, "state", "test.claim")

        with contextlib.ExitStack() as stack:
            stack.enter_context(
                patch.object(profiledrop_v3, "POLL_INTERVAL_SECONDS",
                             interval)
            )
            stack.enter_context(
                patch.object(profiledrop_v3, "build_claim_marker_path",
                             lambda: marker)
            )
            stack.enter_context(
                patch.object(profiledrop_v3.requests, "Session",
                             fake_session_factory(counters))
            )
            stack.enter_context(
                patch.object(profiledrop_v3, "build_session", fake_auth)
            )
            stack.enter_context(
                patch.object(profiledrop_v3, "run_runner_v3",
                             fake_runner)
            )
            stack.enter_context(contextlib.redirect_stdout(out))
            profiledrop_v3.main()

        marker_created = os.path.exists(marker)

    return counters, out.getvalue(), marker_created


def run_preflight(*, interval, window_state):
    counters = Counters()
    out = io.StringIO()

    def fake_auth():
        counters.auth += 1
        return {"status": "NOT_READY"}

    def forbidden(*a, **k):
        counters.network += 1
        raise AssertionError("network check in test")

    with tempfile.TemporaryDirectory() as d:
        marker = Path(d) / "state" / "absent.claim"

        with contextlib.ExitStack() as stack:
            stack.enter_context(
                patch.object(final_preflight, "POLL_INTERVAL_SECONDS",
                             interval)
            )
            stack.enter_context(
                patch.object(final_preflight, "get_claim_marker_path",
                             lambda: marker)
            )
            stack.enter_context(
                patch.object(final_preflight, "get_window_state",
                             lambda **k: window_state)
            )
            stack.enter_context(
                patch.object(final_preflight, "build_session", fake_auth)
            )
            stack.enter_context(
                patch.object(final_preflight, "get_profile_state",
                             forbidden)
            )
            stack.enter_context(
                patch.object(final_preflight, "check_availability",
                             forbidden)
            )
            stack.enter_context(contextlib.redirect_stdout(out))
            final_preflight.main()

    return counters, out.getvalue()


def main():
    print("=" * 72)
    print("V3.6 SCHEDULE WIRING + PREFLIGHT TEST - NO NETWORK")
    print("=" * 72)

    window = (
        profiledrop_v3.DROP_END - profiledrop_v3.DROP_START
    ).total_seconds()
    expected = sb.build_production_schedule(
        profiledrop_v3.DROP_START,
        profiledrop_v3.DROP_END,
        profiledrop_v3.POLL_INTERVAL_SECONDS,
    )

    # --------------------------------------------------------
    # Production and preflight read identical config values
    # --------------------------------------------------------

    report(
        "preflight and production use identical window + interval",
        final_preflight.DROP_START == profiledrop_v3.DROP_START
        and final_preflight.DROP_END == profiledrop_v3.DROP_END
        and final_preflight.POLL_INTERVAL_SECONDS
        == profiledrop_v3.POLL_INTERVAL_SECONDS,
    )

    # --------------------------------------------------------
    # profiledrop_v3: invalid schedule stops before everything
    # --------------------------------------------------------

    c, text, marker = run_profiledrop(5.0)
    report(
        "profiledrop: invalid interval stops before Session/auth/runner",
        c.sessions == 0 and c.auth == 0 and c.runner == 0
        and c.network == 0 and not marker
        and "INVALID ACTIVE POLL SCHEDULE" in text,
        f"sessions={c.sessions} auth={c.auth} runner={c.runner}",
    )

    # --------------------------------------------------------
    # profiledrop_v3: valid schedule, locked config
    # --------------------------------------------------------

    c, text, marker = run_profiledrop(
        profiledrop_v3.POLL_INTERVAL_SECONDS
    )
    report(
        "profiledrop: valid schedule logged, locked config still stops "
        "before auth",
        f"{expected['polls']} polls" in text
        and "LIVE TRANSPORT LOCKED" in text
        and c.auth == 0 and c.runner == 0 and c.network == 0
        and not marker,
        f"sessions={c.sessions} auth={c.auth} runner={c.runner}",
    )

    # --------------------------------------------------------
    # final_preflight: valid schedule, BEFORE
    # --------------------------------------------------------

    c, text = run_preflight(
        interval=final_preflight.POLL_INTERVAL_SECONDS,
        window_state="BEFORE",
    )
    report(
        "preflight: schedule PASS shows polls and full coverage",
        "[PASS] Poll schedule covers full window" in text
        and f"{expected['polls']} polls" in text
        and f"/ {window:.0f}s" in text,
    )
    report(
        "preflight: BEFORE passes and proceeds to authentication",
        "[PASS] Current window state is BEFORE" in text
        and c.auth == 1 and c.network == 0,
        f"auth={c.auth}",
    )

    # --------------------------------------------------------
    # final_preflight: invalid schedule
    # --------------------------------------------------------

    c, text = run_preflight(interval=5.0, window_state="BEFORE")
    report(
        "preflight: invalid schedule FAILS before authentication",
        "[FAIL] Poll schedule covers full window" in text
        and "RESULT: PREFLIGHT FAILED" in text
        and c.auth == 0 and c.network == 0,
        f"auth={c.auth}",
    )

    # --------------------------------------------------------
    # final_preflight: window not BEFORE
    # --------------------------------------------------------

    for state in ("ACTIVE", "EXPIRED"):
        c, text = run_preflight(
            interval=final_preflight.POLL_INTERVAL_SECONDS,
            window_state=state,
        )
        report(
            f"preflight: window {state} FAILS before authentication",
            "[FAIL] Current window state is BEFORE" in text
            and "RESULT: PREFLIGHT FAILED" in text
            and c.auth == 0 and c.network == 0,
            f"auth={c.auth}",
        )

    print("-" * 72)
    passed = sum(bool(r) for r in RESULTS)
    print(f"RESULT: {passed}/{len(RESULTS)} PASS")
    print("=" * 72)

    if passed != len(RESULTS):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

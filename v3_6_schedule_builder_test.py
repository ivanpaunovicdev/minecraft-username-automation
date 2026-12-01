"""
V3.6 SCHEDULE BUILDER TEST

Pure local tests. No network, no filesystem, no clock.
"""

from datetime import datetime, timedelta

import schedule_builder as sb
from runner_v3 import E4_ACTIVE_SCHEDULE


RESULTS = []


def report(name, ok, detail=""):
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}")
    if detail:
        print(f"       {detail}")


def gaps(schedule):
    return [b - a for a, b in zip(schedule, schedule[1:])]


def info_for(window_seconds, interval):
    start = datetime(2026, 1, 1, 0, 0, 0)
    return sb.build_production_schedule(
        start,
        start + timedelta(seconds=window_seconds),
        interval,
    )


def main():
    print("=" * 72)
    print("V3.6 SCHEDULE BUILDER TEST - LOCAL ONLY")
    print("=" * 72)

    # --------------------------------------------------------
    # 1. Marin window, 15 s (historical regression)
    # --------------------------------------------------------

    info = info_for(1470, 15.0)
    s = info["schedule"]
    g = gaps(s) if s else []

    report(
        "Marin 1470 s / 15 s builds without errors",
        s is not None and not info["errors"],
        str(info["errors"]),
    )
    report(
        "Marin: 98 polls, first 0.0, last 1469.9",
        s is not None
        and len(s) == 98
        and s[0] == 0.0
        and s[-1] == 1469.9,
        f"polls={len(s) if s else 0} first={s[0] if s else None} "
        f"last={s[-1] if s else None}",
    )
    report(
        "Marin: every gap between 15.0 and 15.2 s",
        bool(g) and min(g) >= 15.0 - 1e-6 and max(g) <= 15.2,
        f"min={min(g):.3f} max={max(g):.3f}" if g else "",
    )
    report(
        "Marin: rolling budgets respected (incl. guard reserve)",
        info["peak_60s"] <= sb.MAX_REQUESTS_PER_60S
        and info["peak_600s"] <= sb.MAX_REQUESTS_PER_600S,
        f"60s={info['peak_60s']} 600s={info['peak_600s']}",
    )

    # --------------------------------------------------------
    # 1b. Energy window, 311 s / 15 s
    # --------------------------------------------------------

    energy_info = info_for(311, 15.0)
    energy_schedule = energy_info["schedule"]
    energy_gaps = gaps(energy_schedule) if energy_schedule else []

    report(
        "Energy 311 s / 15 s builds without errors",
        energy_schedule is not None and not energy_info["errors"],
        str(energy_info["errors"]),
    )

    report(
        "Energy: 21 polls, first 0.0, last 310.9",
        energy_schedule is not None
        and len(energy_schedule) == 21
        and energy_schedule[0] == 0.0
        and energy_schedule[-1] == 310.9,
        sb.describe_schedule(energy_info),
    )

    report(
        "Energy: spacing between 15.0 and 16.5 s",
        bool(energy_gaps)
        and min(energy_gaps) >= 15.0 - 1e-6
        and max(energy_gaps) <= 16.5,
    )

    report(
        "Energy: rolling budgets respected",
        energy_info["peak_60s"] <= sb.MAX_REQUESTS_PER_60S
        and energy_info["peak_600s"] <= sb.MAX_REQUESTS_PER_600S,
        f"60s={energy_info['peak_60s']} "
        f"600s={energy_info['peak_600s']}",
    )

    # --------------------------------------------------------
    # 2. Other valid configurations
    # --------------------------------------------------------

    for window, interval in (
        (241, 15.0),
        (1470, 12.0),
        (1470, 20.0),
        (3000, 15.0),
    ):
        inf = info_for(window, interval)
        report(
            f"window {window}s / interval {interval:g}s valid",
            not inf["errors"]
            and inf["tail_seconds"] <= sb.MAX_TAIL_SECONDS,
            sb.describe_schedule(inf),
        )

    # --------------------------------------------------------
    # 3. Too-dense intervals rejected
    # --------------------------------------------------------

    for interval in (10.0, 11.99, 5.0, 0.0):
        inf = info_for(1470, interval)
        report(
            f"interval {interval:g}s rejected",
            inf["schedule"] is None and bool(inf["errors"]),
            str(inf["errors"]),
        )

    # --------------------------------------------------------
    # 4. Property: never denser than configured, always covers
    # --------------------------------------------------------

    violations = []

    for window in range(60, 3001, 37):
        for interval in (12.0, 13.5, 15.0, 17.0, 30.0):
            try:
                sched = sb.build_uniform_schedule(
                    window, interval
                )
            except sb.ScheduleError:
                if window - sb.END_MARGIN_SECONDS >= interval:
                    violations.append(
                        f"{window}/{interval}: unexpected error"
                    )
                continue

            gg = gaps(sched)

            if sched[0] != 0.0:
                violations.append(f"{window}/{interval}: first")
            if gg and min(gg) < interval - 0.002:
                violations.append(
                    f"{window}/{interval}: gap {min(gg):.3f}"
                )
            if window - sched[-1] > sb.MAX_TAIL_SECONDS:
                violations.append(f"{window}/{interval}: tail")
            if sched[-1] > window:
                violations.append(f"{window}/{interval}: beyond")

    report(
        "property: spacing >= interval, full coverage (many windows)",
        not violations,
        "; ".join(violations[:5]),
    )

    # --------------------------------------------------------
    # 5. Validator rejects bad schedules
    # --------------------------------------------------------

    errs = sb.validate_schedule(E4_ACTIVE_SCHEDULE, 1470.0, 15.0)
    report(
        "legacy E4 schedule rejected for 1470 s window (tail)",
        any("tail" in e for e in errs),
        str(errs),
    )

    errs = sb.validate_schedule(E4_ACTIVE_SCHEDULE, 241.0, 15.0)
    report(
        "legacy E4 schedule rejected by new limits (0.667 s gaps)",
        any("Smallest gap" in e for e in errs),
        str(errs),
    )

    cases = {
        "empty": ((), 100.0),
        "first not zero": ((1.0, 15.0, 30.0, 45.0, 59.9), 60.0),
        "not increasing": ((0.0, 15.0, 15.0, 30.0, 59.9), 60.0),
        "beyond window": ((0.0, 15.0, 30.0, 45.0, 60.5), 60.0),
        "gap too large": ((0.0, 15.0, 45.0, 59.9), 60.0),
        "gap too small": ((0.0, 5.0, 20.0, 35.0, 50.0, 59.9), 60.0),
        "list not tuple": ([0.0, 15.0, 30.0, 45.0, 59.9], 60.0),
    }

    for name, (sched, window) in cases.items():
        errs = sb.validate_schedule(sched, window, 15.0)
        report(f"validator rejects: {name}", bool(errs), str(errs))

    dense = tuple(round(i * 12.0, 3) for i in range(51)) + (600.0,)
    errs = sb.validate_schedule(dense, 600.5, 12.0)
    report(
        "validator rejects rolling-600s budget overflow",
        any("600 s" in e for e in errs),
        str(errs),
    )

    # --------------------------------------------------------
    # 6. Rolling counter correctness
    # --------------------------------------------------------

    report(
        "max_requests_in_window inclusive counting",
        sb.max_requests_in_window((0.0, 30.0, 60.0, 61.0), 60.0) == 3
        and sb.max_requests_in_window((0.0, 60.0), 60.0) == 2
        and sb.max_requests_in_window((0.0,), 60.0) == 1,
    )

    # --------------------------------------------------------
    # 7. Production builder never raises on bad input
    # --------------------------------------------------------

    start = datetime(2026, 1, 1)
    bad_inputs = [
        (start, start - timedelta(seconds=10), 15.0),
        (start, start, 15.0),
        (start, start + timedelta(seconds=5), 15.0),
        (start, start + timedelta(seconds=1470), None),
    ]
    raised = []

    for a, b, i in bad_inputs:
        try:
            inf = sb.build_production_schedule(a, b, i)
            if not inf["errors"]:
                raised.append(f"no error for {b - a}/{i}")
        except Exception as exc:  # noqa: BLE001
            raised.append(f"raised {type(exc).__name__}")

    report(
        "build_production_schedule fails closed without raising",
        not raised,
        "; ".join(raised),
    )

    print("-" * 72)
    passed = sum(RESULTS)
    print(f"RESULT: {passed}/{len(RESULTS)} PASS")
    print("=" * 72)

    if passed != len(RESULTS):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

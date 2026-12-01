"""
V3.6 ACTIVE POLL SCHEDULE BUILDER

Builds and validates the absolute availability-poll schedule
(offsets in seconds from DROP_START) for an arbitrary drop window.

PURE LOCAL LOGIC:
- no network activity
- no filesystem activity
- no clock access

The SAME functions are used by:
- profiledrop_v3.py   (before Session/auth/runner)
- final_preflight.py  (before authentication/network)

so preflight validates exactly what production will run.

Rate-limit limits below come from the 2026-10-13 read-only
measurement (same account + network as live):

    10 s spacing: OK with 7 req in last 60 s, 61 in last 600 s
    5 s spacing:  HTTP 429 at 8 req / 60 s and 63 req / 600 s

The server did not expose rate-limit headers, so both a 60 s
and a 600 s rolling limit are enforced, with margin.
"""

import math


# ------------------------------------------------------------
# SAFETY LIMITS
# ------------------------------------------------------------

# Hard floor for spacing between consecutive polls.
MIN_GAP_SECONDS = 12.0

# Largest allowed gap, relative to the configured interval.
# The builder only ever stretches spacing slightly (never
# shrinks it), so real gaps are interval .. interval * (1 + 1/n).
MAX_GAP_FACTOR = 1.10

# Final poll is placed this long before DROP_END.
END_MARGIN_SECONDS = 0.1

# Uncovered tail at the end of the window may not exceed this.
MAX_TAIL_SECONDS = 1.0

# Rolling-window request budgets (inclusive counting, i.e.
# conservative). Measured OK: 7 / 60 s and 62 / 600 s.
MAX_REQUESTS_PER_60S = 6
MAX_REQUESTS_PER_600S = 52

# The ACTIVE profile guard adds at most one extra GET on top
# of the availability schedule (a failed guard attempt replaces
# that slot's availability poll; only the successful guard is
# additional). Reserved in both rolling budgets.
RESERVED_EXTRA_REQUESTS = 1

# Absolute cap on schedule size.
MAX_TOTAL_POLLS = 200

_EPS = 1e-6


class ScheduleError(Exception):
    pass


# ------------------------------------------------------------
# BUILD
# ------------------------------------------------------------

def build_uniform_schedule(
    window_seconds,
    interval_seconds,
    *,
    end_margin=END_MARGIN_SECONDS,
):
    """
    Return a tuple of absolute offsets covering
    [0, window_seconds - end_margin] with uniform spacing
    that is >= interval_seconds (never denser than requested).

    First slot is 0.0, last slot is window_seconds - end_margin.
    """

    if interval_seconds < MIN_GAP_SECONDS:
        raise ScheduleError(
            f"Interval {interval_seconds}s is below "
            f"MIN_GAP_SECONDS={MIN_GAP_SECONDS}s."
        )

    last = round(window_seconds - end_margin, 3)

    if last <= 0:
        raise ScheduleError(
            "Window is too short for any schedule."
        )

    intervals = math.floor(last / interval_seconds + _EPS)

    if intervals < 1:
        raise ScheduleError(
            "Window is shorter than one poll interval."
        )

    spacing = last / intervals

    offsets = [
        round(i * spacing, 3)
        for i in range(intervals)
    ]
    offsets.append(last)

    return tuple(offsets)


# ------------------------------------------------------------
# VALIDATE
# ------------------------------------------------------------

def max_requests_in_window(schedule, window_seconds):
    """
    Largest number of schedule points inside any inclusive
    interval [t, t + window_seconds], t being a schedule point.
    """

    best = 0
    j = 0
    n = len(schedule)

    for i in range(n):
        if j < i:
            j = i

        while (
            j + 1 < n
            and schedule[j + 1] - schedule[i]
            <= window_seconds + _EPS
        ):
            j += 1

        best = max(best, j - i + 1)

    return best


def validate_schedule(
    schedule,
    window_seconds,
    interval_seconds,
):
    """
    Return a list of human-readable errors.
    Empty list means the schedule is valid.
    """

    errors = []

    if not isinstance(schedule, tuple) or not schedule:
        return ["Schedule is empty or not a tuple."]

    if not all(
        isinstance(x, (int, float)) for x in schedule
    ):
        return ["Schedule contains non-numeric offsets."]

    if abs(schedule[0]) > _EPS:
        errors.append(
            f"First slot is {schedule[0]}, expected 0.0."
        )

    gaps = [
        b - a
        for a, b in zip(schedule, schedule[1:])
    ]

    if any(g <= 0 for g in gaps):
        errors.append("Schedule is not strictly increasing.")

    if schedule[-1] > window_seconds + _EPS:
        errors.append(
            f"Last slot {schedule[-1]:.3f}s is beyond "
            f"window {window_seconds:.3f}s."
        )

    tail = window_seconds - schedule[-1]

    if tail > MAX_TAIL_SECONDS + _EPS:
        errors.append(
            f"Uncovered window tail {tail:.3f}s exceeds "
            f"{MAX_TAIL_SECONDS}s."
        )

    if gaps:
        if min(gaps) < MIN_GAP_SECONDS - _EPS:
            errors.append(
                f"Smallest gap {min(gaps):.3f}s is below "
                f"{MIN_GAP_SECONDS}s."
            )

        max_allowed_gap = (
            interval_seconds * MAX_GAP_FACTOR
        )

        if max(gaps) > max_allowed_gap + _EPS:
            errors.append(
                f"Largest gap {max(gaps):.3f}s exceeds "
                f"{max_allowed_gap:.3f}s."
            )

    if len(schedule) > MAX_TOTAL_POLLS:
        errors.append(
            f"{len(schedule)} polls exceeds "
            f"MAX_TOTAL_POLLS={MAX_TOTAL_POLLS}."
        )

    peak_60 = (
        max_requests_in_window(schedule, 60.0)
        + RESERVED_EXTRA_REQUESTS
    )

    if peak_60 > MAX_REQUESTS_PER_60S:
        errors.append(
            f"Up to {peak_60} requests in 60 s exceeds "
            f"{MAX_REQUESTS_PER_60S}."
        )

    peak_600 = (
        max_requests_in_window(schedule, 600.0)
        + RESERVED_EXTRA_REQUESTS
    )

    if peak_600 > MAX_REQUESTS_PER_600S:
        errors.append(
            f"Up to {peak_600} requests in 600 s exceeds "
            f"{MAX_REQUESTS_PER_600S}."
        )

    return errors


# ------------------------------------------------------------
# PRODUCTION ENTRY POINT
# ------------------------------------------------------------

def build_production_schedule(
    drop_start,
    drop_end,
    interval_seconds,
):
    """
    Build + validate the schedule for the configured window.

    Returns a dict:
        schedule, window_seconds, interval_seconds,
        spacing_seconds, polls, last_slot, tail_seconds,
        peak_60s, peak_600s, errors

    Never raises for an invalid configuration; problems are
    reported in "errors" so callers can fail closed.
    """

    window_seconds = (
        drop_end - drop_start
    ).total_seconds()

    result = {
        "schedule": None,
        "window_seconds": window_seconds,
        "interval_seconds": interval_seconds,
        "spacing_seconds": None,
        "polls": 0,
        "last_slot": None,
        "tail_seconds": None,
        "peak_60s": None,
        "peak_600s": None,
        "errors": [],
    }

    try:
        schedule = build_uniform_schedule(
            window_seconds,
            interval_seconds,
        )

    except (ScheduleError, TypeError, ValueError) as exc:
        result["errors"] = [str(exc)]
        return result

    result["schedule"] = schedule
    result["polls"] = len(schedule)
    result["last_slot"] = schedule[-1]
    result["tail_seconds"] = round(
        window_seconds - schedule[-1], 3
    )

    if len(schedule) > 1:
        result["spacing_seconds"] = round(
            schedule[1] - schedule[0], 3
        )

    result["peak_60s"] = (
        max_requests_in_window(schedule, 60.0)
        + RESERVED_EXTRA_REQUESTS
    )
    result["peak_600s"] = (
        max_requests_in_window(schedule, 600.0)
        + RESERVED_EXTRA_REQUESTS
    )
    result["errors"] = validate_schedule(
        schedule,
        window_seconds,
        interval_seconds,
    )

    return result


def describe_schedule(info):
    """One-line summary for logs/preflight."""

    if info.get("schedule") is None:
        return "no schedule"

    return (
        f"{info['polls']} polls, "
        f"spacing {info['spacing_seconds']:.3f}s "
        f"(configured {info['interval_seconds']:g}s), "
        f"last slot {info['last_slot']:.3f}s / "
        f"{info['window_seconds']:.0f}s, "
        f"tail {info['tail_seconds']:.3f}s, "
        f"peak {info['peak_60s']}/60s, "
        f"{info['peak_600s']}/600s"
    )

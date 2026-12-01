"""
PROFILEDROP - READ-ONLY AVAILABILITY RATE-LIMIT MEASUREMENT

PURPOSE
    Measure how fast the availability endpoint can be polled
    for a sustained period without HTTP 429, using the SAME
    account and the SAME network as the live run.

SAFETY
    - Sends ONLY GET requests to the availability endpoint.
    - Never imports or uses the claim sender, latch, or POST code.
    - Refuses to run unless config is LOCKED
      (DRY_RUN=True, LIVE_CLAIM_ARMED=False).
    - Refuses to run if the test would end less than
      MIN_HOURS_BEFORE_DROP hours before DROP_START.
    - Absolute scheduling: missed slots are skipped, never burst.
    - Stops at the FIRST 429, on 401/403/unexpected 4xx,
      or after MAX_CONSECUTIVE_FAILURES network/5xx errors.
    - Never prints or writes the bearer token.

USAGE (from the EnergySniper folder)
    Ramp test (default, ~40 min):
        python rate_limit_measure.py

    Custom target name / steps (interval_seconds:duration_seconds):
        python rate_limit_measure.py --name Zach --steps 15:600,10:600,5:600,3:600

    Sustain test for the chosen live interval (full window length):
        python rate_limit_measure.py --steps 7.5:1500

OUTPUT
    Console progress + CSV in logs/rate_limit_<timestamp>.csv
"""

import argparse
import csv
import math
import statistics
import sys
import time
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter

from config import (
    DRY_RUN,
    LIVE_CLAIM_ARMED,
    DROP_START,
    DROP_END,
    REQUEST_TIMEOUT,
)
from preauth import build_session, AuthStatus


AVAILABILITY_URL = (
    "https://api.minecraftservices.com/"
    "minecraft/profile/name/{username}/available"
)

DEFAULT_NAME = "Zach"
DEFAULT_STEPS = "15:600,10:600,5:600,3:600"

MIN_INTERVAL = 1.0              # never poll faster than 1 req/s
MAX_TOTAL_SECONDS = 3600        # whole test capped at 1 hour
MIN_HOURS_BEFORE_DROP = 6.0     # test must END this long before drop
MAX_CONSECUTIVE_FAILURES = 5    # network/5xx errors in a row

RATE_HEADER_PREFIXES = (
    "x-ratelimit",
    "ratelimit",
    "retry-after",
)


# ------------------------------------------------------------
# ARGUMENTS / VALIDATION
# ------------------------------------------------------------

def parse_steps(text):
    steps = []

    for part in text.split(","):
        part = part.strip()

        if not part:
            continue

        try:
            interval_text, duration_text = part.split(":")
            interval = float(interval_text)
            duration = float(duration_text)

        except ValueError:
            raise SystemExit(
                f"[ABORT] Invalid step '{part}'. "
                "Use interval:duration, e.g. 10:600"
            )

        if interval < MIN_INTERVAL:
            raise SystemExit(
                f"[ABORT] Interval {interval}s is below "
                f"MIN_INTERVAL={MIN_INTERVAL}s."
            )

        if duration <= 0:
            raise SystemExit(
                f"[ABORT] Duration must be positive: '{part}'."
            )

        steps.append((interval, duration))

    if not steps:
        raise SystemExit("[ABORT] No steps given.")

    total = sum(duration for _, duration in steps)

    if total > MAX_TOTAL_SECONDS:
        raise SystemExit(
            f"[ABORT] Total test duration {total:.0f}s exceeds "
            f"MAX_TOTAL_SECONDS={MAX_TOTAL_SECONDS}s."
        )

    return steps


def validate_name(name):
    ok = (
        3 <= len(name) <= 16
        and all(c.isalnum() or c == "_" for c in name)
    )

    if not ok:
        raise SystemExit(f"[ABORT] Invalid name '{name}'.")


def check_safety(total_seconds):
    if DRY_RUN is not True or LIVE_CLAIM_ARMED is not False:
        raise SystemExit(
            "[ABORT] Config is ARMED. This test may only run while "
            "DRY_RUN=True and LIVE_CLAIM_ARMED=False."
        )

    now = datetime.now()
    test_end = now + timedelta(seconds=total_seconds)

    if now > DROP_END:
        # Configured drop already over; nothing to protect.
        return

    margin = DROP_START - test_end

    if margin < timedelta(hours=MIN_HOURS_BEFORE_DROP):
        raise SystemExit(
            "[ABORT] Test would end too close to the configured drop.\n"
            f"        Test end:   {test_end:%Y-%m-%d %H:%M:%S}\n"
            f"        DROP_START: {DROP_START:%Y-%m-%d %H:%M:%S}\n"
            f"        Required margin: {MIN_HOURS_BEFORE_DROP:.0f} h"
        )


# ------------------------------------------------------------
# HELPERS
# ------------------------------------------------------------

def rate_headers(response):
    found = {}

    for key, value in response.headers.items():
        if key.lower().startswith(RATE_HEADER_PREFIXES):
            found[key] = value

    return found


def count_since(sent_times, now_mono, seconds):
    return sum(1 for t in sent_times if now_mono - t <= seconds)


# ------------------------------------------------------------
# MAIN
# ------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Read-only availability rate-limit measurement."
    )
    parser.add_argument("--name", default=DEFAULT_NAME)
    parser.add_argument("--steps", default=DEFAULT_STEPS)
    args = parser.parse_args()

    validate_name(args.name)
    steps = parse_steps(args.steps)
    total_seconds = sum(d for _, d in steps)

    print("=" * 72)
    print("PROFILEDROP - READ-ONLY RATE-LIMIT MEASUREMENT")
    print("=" * 72)
    print(f"Name (read-only GET): {args.name}")
    for interval, duration in steps:
        print(
            f"  step: every {interval:g}s for {duration:.0f}s "
            f"(~{int(duration // interval) + 1} requests)"
        )
    print(f"Total duration: {total_seconds / 60:.1f} min")
    print("NO POST. NO PROFILE CREATION.")
    print("=" * 72)

    check_safety(total_seconds)

    auth = build_session()

    if not (
        isinstance(auth, dict)
        and auth.get("status") == AuthStatus.READY
        and isinstance(auth.get("session"), dict)
        and auth["session"].get("minecraft_token")
    ):
        raise SystemExit("[ABORT] Authentication not READY.")

    token = auth["session"]["minecraft_token"]
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    url = AVAILABILITY_URL.format(username=args.name)

    http = requests.Session()
    http.mount("https://", HTTPAdapter(max_retries=0))

    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    csv_path = log_dir / (
        f"rate_limit_{datetime.now():%Y%m%d_%H%M%S}.csv"
    )

    sent_times = deque()
    step_stats = []
    stop_reason = None
    consecutive_failures = 0
    request_no = 0

    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "request_no", "wall_time", "step_interval_s",
            "step_elapsed_s", "http_status", "availability",
            "latency_ms", "req_last_60s", "req_last_600s",
            "rate_headers", "error",
        ])

        try:
            for step_index, (interval, duration) in enumerate(steps, 1):
                stats = {
                    "interval": interval,
                    "duration": duration,
                    "requests": 0,
                    "ok": 0,
                    "server_errors": 0,
                    "network_errors": 0,
                    "skipped_slots": 0,
                    "latencies": [],
                    "completed": False,
                    "hit_429": False,
                }
                step_stats.append(stats)

                print()
                print(
                    f"--- STEP {step_index}/{len(steps)}: "
                    f"every {interval:g}s for {duration:.0f}s ---"
                )

                step_start = time.monotonic()
                slot = 0

                while True:
                    target = step_start + slot * interval

                    if target - step_start >= duration:
                        stats["completed"] = True
                        break

                    now_mono = time.monotonic()

                    if now_mono < target:
                        time.sleep(target - now_mono)

                    elif now_mono - target >= interval:
                        # Late wake-up: skip stale slots, never burst.
                        newest = math.floor(
                            (now_mono - step_start) / interval
                        )
                        stats["skipped_slots"] += newest - slot
                        slot = newest
                        continue

                    # ---- one read-only GET ----
                    request_no += 1
                    stats["requests"] += 1
                    wall = datetime.now()
                    sent_mono = time.monotonic()
                    sent_times.append(sent_mono)

                    while sent_times and sent_mono - sent_times[0] > 600:
                        sent_times.popleft()

                    last60 = count_since(sent_times, sent_mono, 60)
                    last600 = len(sent_times)

                    status = None
                    availability = ""
                    hdrs = {}
                    error = ""
                    t0 = time.perf_counter()

                    try:
                        resp = http.get(
                            url,
                            headers=headers,
                            timeout=REQUEST_TIMEOUT,
                        )
                        latency_ms = (time.perf_counter() - t0) * 1000
                        status = resp.status_code
                        hdrs = rate_headers(resp)

                        if status == 200:
                            try:
                                data = resp.json()
                                if isinstance(data, dict):
                                    availability = str(
                                        data.get("status", "")
                                    )
                            except ValueError:
                                availability = "INVALID_JSON"

                    except requests.RequestException as exc:
                        latency_ms = (time.perf_counter() - t0) * 1000
                        error = type(exc).__name__

                    writer.writerow([
                        request_no,
                        wall.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                        interval,
                        f"{sent_mono - step_start:.3f}",
                        status if status is not None else "",
                        availability,
                        f"{latency_ms:.1f}",
                        last60,
                        last600,
                        ";".join(f"{k}={v}" for k, v in hdrs.items()),
                        error,
                    ])
                    fh.flush()

                    # ---- classify ----
                    if status == 200:
                        stats["ok"] += 1
                        stats["latencies"].append(latency_ms)
                        consecutive_failures = 0

                    elif status == 429:
                        stats["hit_429"] = True
                        stop_reason = "HTTP 429"
                        print()
                        print("!" * 72)
                        print("RATE LIMIT HIT (HTTP 429) - STOPPING")
                        print(f"  Step interval:       {interval:g}s")
                        print(f"  Elapsed in step:     {sent_mono - step_start:.1f}s")
                        print(f"  Request # overall:   {request_no}")
                        print(f"  Requests last 60s:   {last60}")
                        print(f"  Requests last 600s:  {last600}")
                        print(f"  Rate headers:        {hdrs or 'none'}")
                        print("!" * 72)
                        break

                    elif status in (401, 403) or (
                        status is not None and 400 <= status < 500
                    ):
                        stop_reason = f"HTTP {status}"
                        print(f"[STOP] Unexpected HTTP {status}.")
                        break

                    else:
                        # 5xx or network error: tolerated, bounded.
                        if error:
                            stats["network_errors"] += 1
                        else:
                            stats["server_errors"] += 1

                        consecutive_failures += 1

                        if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                            stop_reason = (
                                f"{consecutive_failures} consecutive "
                                "network/5xx failures"
                            )
                            print(f"[STOP] {stop_reason}.")
                            break

                    # ---- progress (every ~60 s of step time) ----
                    if stats["requests"] == 1 or (
                        stats["requests"] % max(1, int(60 // interval)) == 0
                    ):
                        print(
                            f"[{wall:%H:%M:%S}] step {step_index} "
                            f"req {stats['requests']:>4} "
                            f"HTTP {status if status is not None else error} "
                            f"{availability:<10} "
                            f"{latency_ms:6.0f} ms  "
                            f"last60s={last60} last600s={last600}"
                        )

                    slot += 1

                if stop_reason:
                    break

        except KeyboardInterrupt:
            stop_reason = "Interrupted by user (Ctrl+C)"
            print()
            print("[STOP] Interrupted by user.")

        finally:
            http.close()

    # --------------------------------------------------------
    # SUMMARY
    # --------------------------------------------------------

    print()
    print("=" * 72)
    print("SUMMARY")
    print("=" * 72)

    fastest_sustained = None

    for s in step_stats:
        med = (
            f"{statistics.median(s['latencies']):.0f} ms"
            if s["latencies"] else "n/a"
        )
        state = (
            "COMPLETED" if s["completed"]
            else ("429" if s["hit_429"] else "STOPPED")
        )
        print(
            f"every {s['interval']:>5g}s: {state:<9} "
            f"req={s['requests']:>4} ok={s['ok']:>4} "
            f"5xx={s['server_errors']} net={s['network_errors']} "
            f"skipped={s['skipped_slots']} median={med}"
        )

        if s["completed"] and not s["hit_429"]:
            if fastest_sustained is None or s["interval"] < fastest_sustained:
                fastest_sustained = s["interval"]

    print("-" * 72)
    print(f"Stop reason: {stop_reason or 'all steps completed'}")
    print(f"CSV: {csv_path}")

    if fastest_sustained is not None:
        print(
            f"Fastest interval fully completed without 429: "
            f"{fastest_sustained:g}s"
        )
        print(
            "For live: choose ONE STEP SLOWER than this, then confirm "
            "with a separate sustain run at that interval for the full "
            "window length (e.g. --steps <interval>:1500)."
        )
    else:
        print("No step completed without problems. Stay at 15s.")

    if stop_reason == "HTTP 429":
        print(
            "429 was hit: wait at least 1-2 hours before any further "
            "test, and do not test on drop day."
        )

    print("No POST was sent. No profile was created.")
    print("=" * 72)


if __name__ == "__main__":
    main()

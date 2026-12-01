import os
import time
from datetime import datetime

import requests

from auth_cache import get_microsoft_token


TARGET = "Zach"
DROP_START = "2026-10-13 01:20:51"
DROP_END = "2026-10-13 01:24:52"

MC_BASE = "https://api.minecraftservices.com"

CACHE_FILE = "msal_cache.json"

TIMEOUT = 10

results = {
    "configuration": False,
    "clock": False,
    "auth_cache": False,
    "internet": False,
    "minecraft_reachable": False,
}


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def line():
    print("-" * 64)


def pass_check(name, detail=""):
    text = f"[PASS] {name}"

    if detail:
        text += f" | {detail}"

    print(text)


def warn_check(name, detail=""):
    text = f"[WARN] {name}"

    if detail:
        text += f" | {detail}"

    print(text)


def fail_check(name, detail=""):
    text = f"[FAIL] {name}"

    if detail:
        text += f" | {detail}"

    print(text)


print("=" * 64)
print("PROFILEDROP - SYSTEM CHECK")
print("=" * 64)

print(f"Current time: {now()}")
print(f"Target:       {TARGET}")
print(f"Drop starts:  {DROP_START}")
print(f"Drop ends:    {DROP_END}")

line()

# ============================================================
# 1. CONFIGURATION
# ============================================================

try:
    drop_start = datetime.strptime(
        DROP_START,
        "%Y-%m-%d %H:%M:%S"
    )

    drop_end = datetime.strptime(
        DROP_END,
        "%Y-%m-%d %H:%M:%S"
    )

    if not TARGET:
        raise ValueError("Target is empty.")

    if drop_end <= drop_start:
        raise ValueError("Invalid drop window.")

    results["configuration"] = True

    pass_check(
        "Configuration",
        f"{TARGET} | "
        f"{drop_start} -> {drop_end}"
    )

except Exception as exc:
    fail_check(
        "Configuration",
        str(exc)
    )


# ============================================================
# 2. LOCAL CLOCK
# ============================================================

current = datetime.now()

if current < drop_end:
    results["clock"] = True

    remaining = drop_start - current

    if remaining.total_seconds() > 0:
        pass_check(
            "Local clock",
            f"{remaining} until estimated window"
        )
    else:
        warn_check(
            "Local clock",
            "Estimated drop window has started."
        )

else:
    fail_check(
        "Local clock",
        "Configured drop window is already over."
    )


# ============================================================
# 3. AUTH CACHE
# ============================================================

if os.path.exists(CACHE_FILE):
    try:
        size = os.path.getsize(CACHE_FILE)

        if size > 0:
            results["auth_cache"] = True

            pass_check(
                "MSAL cache",
                f"{size} bytes"
            )

        else:
            fail_check(
                "MSAL cache",
                "Cache file is empty."
            )

    except OSError as exc:
        fail_check(
            "MSAL cache",
            str(exc)
        )

else:
    fail_check(
        "MSAL cache",
        "msal_cache.json not found."
    )


# ============================================================
# 4. SILENT MICROSOFT AUTH
# ============================================================

try:
    start = time.perf_counter()

    token = get_microsoft_token()

    elapsed = (
        time.perf_counter() - start
    ) * 1000

    if token:
        pass_check(
            "Microsoft session",
            f"{elapsed:.2f} ms"
        )

except Exception as exc:
    fail_check(
        "Microsoft session",
        str(exc)
    )


# ============================================================
# 5. INTERNET / MINECRAFT SERVICES
# ============================================================

latencies = []

for attempt in range(1, 4):
    try:
        start = time.perf_counter()

        response = requests.get(
            MC_BASE,
            timeout=TIMEOUT
        )

        elapsed = (
            time.perf_counter() - start
        ) * 1000

        latencies.append(elapsed)

        # Any HTTP response proves that the host answered.
        results["internet"] = True
        results["minecraft_reachable"] = True

        print(
            f"[NET] Minecraft test {attempt}/3 "
            f"| HTTP {response.status_code} "
            f"| {elapsed:.2f} ms"
        )

    except requests.RequestException as exc:
        print(
            f"[NET] Minecraft test {attempt}/3 "
            f"| ERROR | {exc}"
        )

    if attempt < 3:
        time.sleep(0.5)


if latencies:
    minimum = min(latencies)
    average = sum(latencies) / len(latencies)
    maximum = max(latencies)

    pass_check(
        "Minecraft Services reachable",
        f"min {minimum:.2f} ms | "
        f"avg {average:.2f} ms | "
        f"max {maximum:.2f} ms"
    )

else:
    fail_check(
        "Minecraft Services reachable",
        "No HTTP response received."
    )


# ============================================================
# FINAL STATUS
# ============================================================

line()

blocking = [
    "configuration",
    "clock",
    "auth_cache",
    "internet",
    "minecraft_reachable",
]

blocked = any(
    not results[item]
    for item in blocking
)

if blocked:
    print("SYSTEM STATUS: BLOCKED")

else:
    print("SYSTEM STATUS: PRE-APPROVAL READY")

print()
print(
    "Minecraft AppID approval is checked separately "
    "by preauth.py."
)

print(
    "Live profile-name requests remain disabled."
)

line()
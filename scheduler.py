import time
from datetime import datetime

from config import DROP_START, DROP_END
from logger import log


def get_window_state(now=None):
    if now is None:
        now = datetime.now()

    if now < DROP_START:
        return "BEFORE"

    if DROP_START <= now <= DROP_END:
        return "ACTIVE"

    return "EXPIRED"


def seconds_until_start(now=None):
    if now is None:
        now = datetime.now()

    return max(
        0.0,
        (DROP_START - now).total_seconds()
    )


def seconds_until_end(now=None):
    if now is None:
        now = datetime.now()

    return max(
        0.0,
        (DROP_END - now).total_seconds()
    )


def wait_until_window():
    """
    Wait efficiently until the configured drop window.

    This function performs no Minecraft/API requests.
    """

    log("[CLOCK] Scheduler started.")

    while True:
        now = datetime.now()
        state = get_window_state(now)

        if state == "ACTIVE":
            log("[CLOCK] Drop window is ACTIVE.")
            return True

        if state == "EXPIRED":
            log("[LOCK] Drop window has expired.")
            return False

        remaining = seconds_until_start(now)

        # Far away: no reason to wake constantly.
        if remaining > 3600:
            sleep_for = 60.0

        elif remaining > 60:
            sleep_for = 5.0

        elif remaining > 10:
            sleep_for = 1.0

        elif remaining > 1:
            sleep_for = 0.1

        else:
            # Close to the boundary.
            sleep_for = 0.01

        time.sleep(
            min(sleep_for, remaining)
        )


if __name__ == "__main__":
    print("=" * 64)
    print("PROFILEDROP - SCHEDULER CHECK")
    print("=" * 64)

    now = datetime.now()
    state = get_window_state(now)

    print(
        "Current time: ",
        now.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    )

    print(
        "Drop starts:  ",
        DROP_START.strftime("%Y-%m-%d %H:%M:%S")
    )

    print(
        "Drop ends:    ",
        DROP_END.strftime("%Y-%m-%d %H:%M:%S")
    )

    print(f"State:         {state}")

    if state == "BEFORE":
        remaining = seconds_until_start(now)

        print(
            f"Until start:   {remaining:.3f} seconds"
        )

    elif state == "ACTIVE":
        remaining = seconds_until_end(now)

        print(
            f"Until end:     {remaining:.3f} seconds"
        )

    else:
        print("Window expired.")

    print("=" * 64)
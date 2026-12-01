import time
from datetime import datetime, timedelta


TEST_DELAY = 5.0
TEST_WINDOW = 3.0


def main():
    print("=" * 64)
    print("PROFILEDROP - SCHEDULER PRECISION TEST")
    print("=" * 64)
    print("SIMULATION ONLY")
    print("=" * 64)

    created_at = datetime.now()

    drop_start = created_at + timedelta(
        seconds=TEST_DELAY
    )

    drop_end = drop_start + timedelta(
        seconds=TEST_WINDOW
    )

    print(
        "Current time: ",
        created_at.strftime(
            "%Y-%m-%d %H:%M:%S.%f"
        )[:-3]
    )

    print(
        "Test starts:  ",
        drop_start.strftime(
            "%Y-%m-%d %H:%M:%S.%f"
        )[:-3]
    )

    print(
        "Test ends:    ",
        drop_end.strftime(
            "%Y-%m-%d %H:%M:%S.%f"
        )[:-3]
    )

    print()
    print("[STATE] BEFORE")

    # ---------------------------------------------
    # WAIT FOR START
    # ---------------------------------------------

    while True:
        now = datetime.now()
        remaining = (
            drop_start - now
        ).total_seconds()

        if remaining <= 0:
            detected_at = now
            break

        if remaining > 1:
            sleep_for = 0.1
        elif remaining > 0.1:
            sleep_for = 0.01
        else:
            sleep_for = 0.001

        time.sleep(
            min(sleep_for, remaining)
        )

    detection_delay_ms = (
        detected_at - drop_start
    ).total_seconds() * 1000

    print()
    print("[STATE] ACTIVE")

    print(
        "Expected start:",
        drop_start.strftime(
            "%H:%M:%S.%f"
        )[:-3]
    )

    print(
        "Detected at:   ",
        detected_at.strftime(
            "%H:%M:%S.%f"
        )[:-3]
    )

    print(
        f"Start delay:    "
        f"{detection_delay_ms:.3f} ms"
    )

    # ---------------------------------------------
    # WAIT FOR END
    # ---------------------------------------------

    while datetime.now() < drop_end:
        time.sleep(0.01)

    expired_at = datetime.now()

    end_delay_ms = (
        expired_at - drop_end
    ).total_seconds() * 1000

    print()
    print("[STATE] EXPIRED")

    print(
        f"End delay:      "
        f"{end_delay_ms:.3f} ms"
    )

    print()
    print("=" * 64)
    print("SCHEDULER TEST COMPLETE")
    print("=" * 64)


if __name__ == "__main__":
    main()
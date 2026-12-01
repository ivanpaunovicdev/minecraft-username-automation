import time
from datetime import datetime

TARGET = "Zach"

# Samo lokalna simulacija.
# Nijedan zahtev se ne šalje Minecraftu.
DRY_RUN = True

# Simulirani drop nastupa za 5 sekundi.
SIMULATED_DROP_AFTER = 5.0

# Pred sam drop proveravamo veoma često.
CHECK_INTERVAL = 0.001  # 1 ms


def now_text():
    return datetime.now().strftime("%H:%M:%S.%f")


def claim(username, detected_ns, drop_ns):
    claim_ns = time.perf_counter_ns()

    drop_to_claim_ms = (claim_ns - drop_ns) / 1_000_000
    detection_to_claim_ms = (claim_ns - detected_ns) / 1_000_000

    print(f"[{now_text()}] Claim triggered for {username}")
    print(f"[DRY RUN] Would submit claim immediately.")
    print()
    print(
        f"Drop -> claim:      "
        f"{drop_to_claim_ms:.3f} ms"
    )
    print(
        f"Detection -> claim: "
        f"{detection_to_claim_ms:.3f} ms"
    )


print("=" * 60)
print("PROFILEDROP - INSTANT DROP TEST")
print("=" * 60)
print(f"Target: {TARGET}")
print("Mode:   DRY RUN")
print()

start_ns = time.perf_counter_ns()
drop_ns = start_ns + int(
    SIMULATED_DROP_AFTER * 1_000_000_000
)

print(
    f"[{now_text()}] Armed. "
    f"Simulated drop in {SIMULATED_DROP_AFTER:.1f}s."
)

while True:
    current_ns = time.perf_counter_ns()

    if current_ns >= drop_ns:
        detected_ns = time.perf_counter_ns()

        print()
        print(
            f"[{now_text()}] "
            f"AVAILABLE detected: {TARGET}"
        )

        # Nema sleep-a ovde.
        # Claim se poziva odmah.
        claim(
            TARGET,
            detected_ns,
            drop_ns
        )

        break
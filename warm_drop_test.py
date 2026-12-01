from datetime import datetime, timedelta
from time import perf_counter

import requests

from scheduler import wait_until
from logger import log


URL = "https://api.minecraftservices.com/minecraft/profile"

session = requests.Session()

print("=" * 55)
print("WARM CONNECTION + PRECISION DROP TEST")
print("=" * 55)

# --------------------------------------------------
# 1. Warm up the HTTPS connection
# --------------------------------------------------

log("Warming Minecraft Services connection...")

warm_start = perf_counter()

response = session.get(
    URL,
    timeout=10
)

warm_ms = (perf_counter() - warm_start) * 1000

log(
    f"Warm-up completed: HTTP {response.status_code} "
    f"in {warm_ms:.2f} ms"
)

# --------------------------------------------------
# 2. Schedule simulated drop
# --------------------------------------------------

simulated_drop = datetime.now() + timedelta(seconds=10)

log(
    f"Simulated drop scheduled for "
    f"{simulated_drop:%H:%M:%S.%f}"
)

log("Scheduler armed.")

wait_until(simulated_drop)

# --------------------------------------------------
# 3. Trigger request at simulated drop
# --------------------------------------------------

trigger_time = datetime.now()

scheduler_delay_ms = (
    trigger_time - simulated_drop
).total_seconds() * 1000

log("DROP START")
log(f"Scheduler delay: {scheduler_delay_ms:.3f} ms")
log("Sending request through warm connection...")

request_start = perf_counter()

response = session.get(
    URL,
    timeout=10
)

request_ms = (perf_counter() - request_start) * 1000

finish_time = datetime.now()

log(
    f"Response: HTTP {response.status_code} "
    f"in {request_ms:.2f} ms"
)

total_ms = (
    finish_time - simulated_drop
).total_seconds() * 1000

log(f"Total drop -> response time: {total_ms:.2f} ms")

session.close()
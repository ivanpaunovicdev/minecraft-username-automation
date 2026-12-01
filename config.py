
from datetime import datetime
import os

# ------------------------------------------------
# LIVE CLAIM SAFETY
# ------------------------------------------------

LIVE_CLAIM_ARMED = False

# ============================================================
# TARGET
# ============================================================

TARGET_NAME = os.getenv("MC_TARGET_NAME", "ExampleName")

# ============================================================
# DROP WINDOW
# ============================================================

# Example local-time window; configure for your own environment.
DROP_START = datetime.fromisoformat(os.getenv("MC_DROP_START", "2030-01-01T12:00:00"))
DROP_END = datetime.fromisoformat(os.getenv("MC_DROP_END", "2030-01-01T12:01:06"))

# ============================================================
# POLLING
# ============================================================

# Conservative initial value. Final interval depends on testing.
POLL_INTERVAL_SECONDS = 15.0

# ============================================================
# SAFETY
# ============================================================

DRY_RUN = True

# ============================================================
# MICROSOFT AUTHENTICATION
# ============================================================

MICROSOFT_CLIENT_ID = os.getenv("MICROSOFT_CLIENT_ID", "")

# ============================================================
# NETWORK
# ============================================================

REQUEST_TIMEOUT = 15

# ============================================================
# RECOVERY
# ============================================================

MAX_RETRIES = 3
RETRY_DELAY = 0.10

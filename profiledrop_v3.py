import os

import requests
from requests.adapters import HTTPAdapter

from preauth import build_session, AuthStatus
from profile_state import get_profile_state
from availability_check import check_availability
from live_sender import (
    create_live_sender,
    LiveSenderError,
)

from runner_v3 import run_runner_v3
from config import (
    TARGET_NAME,
    DROP_START,
    DROP_END,
    DRY_RUN,
    LIVE_CLAIM_ARMED,
    POLL_INTERVAL_SECONDS,
)

from schedule_builder import (
    build_production_schedule,
    describe_schedule,
)

from logger import log


def build_production_components(
    *,
    availability_http_get=None,
    claim_http_request=None,
):
    """
    Construct components used by the V3.5 production candidate.

    SAFETY:
    - create_live_sender() enforces the final live safety lock.
    - There is deliberately no fallback sender.
    - availability_http_get may be supplied so the
      read-only availability checker can reuse one
      persistent HTTP connection.
    - claim_http_request may be supplied so the one-shot
      profile-creation POST can reuse the same persistent
      HTTP Session.
    - The claim sender still enforces:
        * POST only
        * exact endpoint lock
        * configured timeout
        * redirects disabled
    """

    sender = create_live_sender(
        http_request=claim_http_request,
    )

    if availability_http_get is None:
        availability_checker = check_availability

    else:

        def availability_checker(
            session,
            username,
        ):
            return check_availability(
                session,
                username,
                http_get=availability_http_get,
            )

    return {
        "profile_checker": get_profile_state,
        "availability_checker": availability_checker,
        "sender": sender,
    }


def build_claim_marker_path():
    """
    Build the deterministic persistent marker path for
    this target.

    V3.5:
    Marker identity is tied only to TARGET_NAME.

    Changing DROP_START, DROP_END, or another drop-window
    setting must NOT create a new marker identity.

    IMPORTANT:
    This function only constructs a filesystem path.
    It does NOT create the directory or marker file.

    The marker itself is created atomically by
    ClaimLatch.acquire() immediately before the first
    authorized claim attempt.
    """

    marker_filename = (
        f"{TARGET_NAME.lower()}.claim"
    )

    return os.path.join(
        os.path.dirname(
            os.path.abspath(__file__)
        ),
        "state",
        marker_filename,
    )


def claim_marker_exists(marker_path):
    """
    Read-only startup check for an existing persistent
    claim marker.

    This function:
    - performs NO network activity
    - creates NO directory
    - creates NO marker
    - removes NOTHING

    The check is only an early fail-fast guard.

    ClaimLatch.acquire() remains the authoritative
    atomic race-safe protection immediately before the
    claim attempt.
    """

    return os.path.exists(
        os.path.abspath(marker_path)
    )


def main():
    print("=" * 68)
    print("PROFILEDROP - V3.5 PRODUCTION CANDIDATE")
    print("=" * 68)
    print(f"TARGET: {TARGET_NAME}")
    print(f"DROP START: {DROP_START}")
    print(f"DROP END:   {DROP_END}")
    print(f"DRY RUN: {DRY_RUN}")
    print(
        f"LIVE CLAIM ARMED: "
        f"{LIVE_CLAIM_ARMED}"
    )
    print("=" * 68)

    # ------------------------------------------------
    # V3.5 EARLY PERSISTENT MARKER CHECK
    #
    # IMPORTANT:
    # This happens before:
    #
    #   - requests.Session()
    #   - live sender construction
    #   - authentication
    #   - any Minecraft API request
    #   - runner startup
    #
    # This check is deliberately read-only.
    #
    # It is NOT the race-safe authorization mechanism.
    # ClaimLatch.acquire() still performs atomic
    # O_CREAT | O_EXCL immediately before the first
    # authorized claim attempt.
    # ------------------------------------------------

    claim_marker_path = (
        build_claim_marker_path()
    )

    if claim_marker_exists(
        claim_marker_path
    ):
        log(
            "[LOCK] Persistent claim marker "
            "already exists."
        )

        print()
        print("=" * 68)
        print(
            "RESULT: CLAIM ATTEMPT ALREADY "
            "CONSUMED OR POTENTIALLY CONSUMED"
        )
        print(
            "Persistent marker:"
        )
        print(
            claim_marker_path
        )
        print()
        print(
            "Startup stopped before "
            "authentication."
        )
        print(
            "No network request was sent."
        )
        print(
            "No claim request was sent."
        )
        print("=" * 68)

        return

    log(
        "[STARTUP V3.5] No existing "
        "persistent claim marker detected."
    )

    # ------------------------------------------------
    # V3.6 ACTIVE POLL SCHEDULE
    #
    # Built and validated BEFORE requests.Session(),
    # the live sender, authentication and the runner.
    #
    # Pure local computation. An invalid schedule
    # stops startup with no network activity.
    #
    # final_preflight.py uses the same builder with
    # the same config values.
    # ------------------------------------------------

    schedule_info = build_production_schedule(
        DROP_START,
        DROP_END,
        POLL_INTERVAL_SECONDS,
    )

    if schedule_info["errors"]:
        log(
            "[STOP] Active poll schedule is invalid."
        )

        print()
        print("=" * 68)
        print("RESULT: INVALID ACTIVE POLL SCHEDULE")

        for error in schedule_info["errors"]:
            print(f"  - {error}")

        print()
        print(
            "Startup stopped before authentication."
        )
        print("No network request was sent.")
        print("No claim request was sent.")
        print("=" * 68)

        return

    active_schedule = schedule_info["schedule"]

    log(
        "[STARTUP V3.6] Active poll schedule: "
        f"{describe_schedule(schedule_info)}"
    )

    # ------------------------------------------------
    # PERSISTENT SHARED HTTP SESSION
    #
    # Creating requests.Session() itself performs
    # no network activity.
    #
    # V3.5:
    # One Session is shared by:
    #
    #   - availability GET
    #   - one-shot claim POST
    #
    # This allows Requests to reuse an existing
    # connection pool when possible.
    #
    # SAFETY:
    # Explicitly mount an HTTPS adapter with
    # max_retries=0. The one-shot claim POST must
    # never receive an automatic HTTP retry.
    # ------------------------------------------------

    shared_http_session = requests.Session()

    shared_http_session.mount(
        "https://",
        HTTPAdapter(
            max_retries=0,
        ),
    )

    try:
        # ------------------------------------------------
        # LIVE TRANSPORT SAFETY GATE
        #
        # IMPORTANT:
        # This happens BEFORE authentication and BEFORE
        # the runner starts.
        #
        # With the normal locked configuration:
        #
        #   DRY_RUN = True
        #   LIVE_CLAIM_ARMED = False
        #
        # create_live_sender() must reject startup here.
        # ------------------------------------------------

        try:
            components = build_production_components(
                availability_http_get=(
                    shared_http_session.get
                ),
                claim_http_request=(
                    shared_http_session.request
                ),
            )

        except LiveSenderError as exc:
            log(
                f"[LOCK] {exc}"
            )

            print()
            print("=" * 68)
            print(
                "RESULT: LIVE TRANSPORT LOCKED"
            )
            print(
                "V3.5 runner was not started."
            )
            print(
                "Authentication was not started."
            )
            print(
                "No claim request was sent."
            )
            print("=" * 68)

            return

        # ------------------------------------------------
        # AUTHENTICATION
        # ------------------------------------------------

        log(
            "[STARTUP V3.5] Live transport "
            "safety gate passed."
        )

        log(
            "[STARTUP V3.5] Building "
            "Minecraft session."
        )

        auth_result = build_session()

        if not isinstance(
            auth_result,
            dict,
        ):
            log(
                "[FAIL] Authentication returned "
                "an invalid result."
            )
            return

        if (
            auth_result.get("status")
            != AuthStatus.READY
        ):
            log(
                "[FAIL] Minecraft authentication "
                "is not READY."
            )
            return

        session = auth_result.get(
            "session"
        )

        if not isinstance(
            session,
            dict,
        ):
            log(
                "[FAIL] Minecraft session missing."
            )
            return

        if not session.get(
            "minecraft_token"
        ):
            log(
                "[FAIL] Minecraft token missing."
            )
            return

        log(
            "[PASS] Minecraft session is READY."
        )

        # ------------------------------------------------
        # V3.5 PERSISTENT CLAIM MARKER
        #
        # The path was prepared and checked before
        # authentication.
        #
        # No marker has been created by startup.
        #
        # ClaimLatch.acquire() remains responsible for
        # atomically creating it immediately before the
        # first authorized claim attempt.
        # ------------------------------------------------

        log(
            "[STARTUP V3.5] Persistent claim "
            "marker protection configured."
        )

        # ------------------------------------------------
        # V3.5 SHARED HTTP SESSION
        # ------------------------------------------------

        log(
            "[STARTUP V3.5] Persistent shared "
            "HTTP session prepared."
        )

        log(
            "[STARTUP V3.5] HTTPS automatic "
            "retries explicitly disabled."
        )

        # ------------------------------------------------
        # V3.5 RUNNER
        # ------------------------------------------------

        log(
            "[STARTUP V3.5] Starting absolute "
            "E4 runner."
        )

        result = run_runner_v3(
            session=session,
            profile_checker=(
                components[
                    "profile_checker"
                ]
            ),
            availability_checker=(
                components[
                    "availability_checker"
                ]
            ),
            sender=(
                components["sender"]
            ),
            claim_marker_path=(
                claim_marker_path
            ),
            active_schedule=(
                active_schedule
            ),
        )

        # ------------------------------------------------
        # FINAL RESULT
        # ------------------------------------------------

        print()
        print("=" * 68)
        print(
            "PROFILEDROP V3.5 - FINAL RESULT"
        )
        print("=" * 68)

        print(
            f"Result: "
            f"{result.get('result')}"
        )

        print(
            f"Cycles: "
            f"{result.get('cycles')}"
        )

        print(
            f"Active polls: "
            f"{result.get('active_polls')}"
        )

        print(
            f"Latch acquired: "
            f"{result.get('latch_acquired')}"
        )

        flow_result = result.get(
            "flow_result"
        )

        if isinstance(
            flow_result,
            dict,
        ):
            print(
                f"Flow result: "
                f"{flow_result.get('result')}"
            )

            print(
                f"Reason: "
                f"{flow_result.get('reason')}"
            )

            # --------------------------------------------
            # V3.5 POST HTTP STATUS REPORTING
            #
            # claim_response.py preserves the HTTP status
            # of the one-shot POST inside claim_result.
            #
            # This is reporting only.
            # It performs no network activity and cannot
            # trigger another claim attempt.
            # --------------------------------------------

            claim_result = flow_result.get(
                "claim_result"
            )

            if isinstance(
                claim_result,
                dict,
            ):
                http_status = (
                    claim_result.get(
                        "http_status"
                    )
                )

                if http_status is not None:
                    print(
                        f"POST HTTP status: "
                        f"{http_status}"
                    )

        print("=" * 68)

    finally:
        shared_http_session.close()

        log(
            "[SHUTDOWN V3.5] Shared HTTP "
            "session closed."
        )


if __name__ == "__main__":
    main()
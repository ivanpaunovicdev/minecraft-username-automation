import time

from claim import (
    ClaimStatus,
    build_claim_request,
)
from claim_policy import (
    ClaimAction,
    decide_claim_action,
)
from claim_outcome import (
    OutcomeAction,
    decide_outcome_action,
    evaluate_profile_verification,
)
from claim_transport import submit_claim_request
from logger import log


class OrchestratorResult:
    WAIT = "WAIT"
    STOP = "STOP"
    ATTEMPT_BLOCKED = "ATTEMPT_BLOCKED"
    SUCCESS_VERIFIED = "SUCCESS_VERIFIED"
    UNEXPECTED_PROFILE = "UNEXPECTED_PROFILE"
    NO_PROFILE_AFTER_ATTEMPT = "NO_PROFILE_AFTER_ATTEMPT"
    PROFILE_STATE_UNRESOLVED = "PROFILE_STATE_UNRESOLVED"


AMBIGUOUS_CLAIM_STATUSES = {
    ClaimStatus.TIMEOUT,
    ClaimStatus.CONNECTION_ERROR,
    ClaimStatus.SERVER_ERROR,
    ClaimStatus.AMBIGUOUS_TRANSPORT_ERROR,
}


# Claim statuses for which a second read-only profile
# verification is useful.
#
# SUCCESS is included because the POST may have succeeded
# while the first verification GET can still encounter:
#
# - a transient network error
# - a temporary 5xx
# - a short replication delay / temporary NO_PROFILE
#
# IMPORTANT:
# This affects profile verification only.
# It NEVER authorizes a second claim POST.
RETRYABLE_VERIFICATION_CLAIM_STATUSES = (
    AMBIGUOUS_CLAIM_STATUSES
    | {
        ClaimStatus.SUCCESS,
    }
)


def run_claim_flow(
    *,
    session,
    target_name,
    window_state,
    latch,
    profile_checker,
    availability_checker,
    sender,
    prechecked_profile_status=None,
    verification_sleep_fn=time.sleep,
    verification_retry_delay=1.0,
):
    """
    Execute one orchestration pass.

    IMPORTANT:
    - This function never resets the claim latch.
    - At most one claim transport call can occur.
    - Ambiguous claim outcomes are verified through
      the profile checker.
    - SUCCESS also permits one delayed read-only
      verification retry when the first verification
      does not establish an existing profile.
    - The verification retry never performs another
      claim POST.
    - The caller may supply a previously verified
      profile status for ACTIVE polling.
    """

    # ------------------------------------------------
    # BASIC SESSION VALIDATION
    # ------------------------------------------------

    if not isinstance(session, dict):
        log(
            "[STOP] Invalid Minecraft session."
        )

        return {
            "result": OrchestratorResult.STOP,
            "reason": "INVALID_SESSION",
            "attempted": False,
        }

    if not session.get("minecraft_token"):
        log(
            "[STOP] Minecraft token missing."
        )

        return {
            "result": OrchestratorResult.STOP,
            "reason": "TOKEN_MISSING",
            "attempted": False,
        }

    # ------------------------------------------------
    # PROFILE STATE
    # ------------------------------------------------

    if prechecked_profile_status is None:
        profile_result = profile_checker(
            session
        )

        if not isinstance(
            profile_result,
            dict,
        ):
            log(
                "[STOP] Invalid profile-state "
                "result."
            )

            return {
                "result":
                    OrchestratorResult.STOP,
                "reason":
                    "INVALID_PROFILE_RESULT",
                "attempted": False,
            }

        profile_status = (
            profile_result.get("status")
        )

    else:
        profile_status = (
            prechecked_profile_status
        )

        log(
            "[PROFILE] Using prechecked "
            f"profile status: {profile_status}"
        )

    # ------------------------------------------------
    # AVAILABILITY
    # ------------------------------------------------

    if (
        window_state == "ACTIVE"
        and profile_status == "NO_PROFILE"
    ):
        availability = (
            availability_checker(
                session,
                target_name,
            )
        )

    else:
        availability = None

    # ------------------------------------------------
    # POLICY
    # ------------------------------------------------

    action = decide_claim_action(
        window_state=window_state,
        profile_status=profile_status,
        availability=availability,
    )

    log(
        f"[POLICY] Claim action: "
        f"{action.value}"
    )

    if action == ClaimAction.WAIT:
        return {
            "result": OrchestratorResult.WAIT,
            "reason": "POLICY_WAIT",
            "attempted": False,
        }

    if action != ClaimAction.ATTEMPT:
        return {
            "result": OrchestratorResult.STOP,
            "reason": "POLICY_STOP",
            "attempted": False,
        }

    # ------------------------------------------------
    # SINGLE-ATTEMPT LATCH
    # ------------------------------------------------

    acquired = latch.acquire(
        reason="orchestrated_claim"
    )

    if not acquired:
        log(
            "[LOCK] Claim attempt blocked "
            "by latch."
        )

        return {
            "result":
                OrchestratorResult.ATTEMPT_BLOCKED,
            "reason":
                "LATCH_ALREADY_ACQUIRED",
            "attempted": False,
        }

    # From this point forward the attempt is consumed.
    # The latch must NEVER be reset here.

    # ------------------------------------------------
    # BUILD REQUEST
    # ------------------------------------------------

    try:
        request_data = (
            build_claim_request(
                session,
                target_name,
            )
        )

    except Exception as exc:
        log(
            "[STOP] Claim request "
            "construction failed: "
            f"{exc}"
        )

        return {
            "result": OrchestratorResult.STOP,
            "reason":
                "REQUEST_BUILD_FAILED",
            "attempted": False,
        }

    # ------------------------------------------------
    # CLAIM TRANSPORT
    # ------------------------------------------------

    try:
        claim_result = (
            submit_claim_request(
                request_data,
                sender=sender,
            )
        )

    except Exception as exc:
        log(
            "[STOP] Claim transport raised "
            "an unexpected exception: "
            f"{exc}"
        )

        return {
            "result": OrchestratorResult.STOP,
            "reason":
                "TRANSPORT_EXCEPTION",
            "attempted": True,
        }

    claim_status = claim_result.get(
        "status"
    )

    log(
        f"[CLAIM] Transport result: "
        f"{claim_status}"
    )

    # ------------------------------------------------
    # POST-ATTEMPT POLICY
    # ------------------------------------------------

    outcome_action = (
        decide_outcome_action(
            claim_status
        )
    )

    log(
        f"[OUTCOME] Action: "
        f"{outcome_action.value}"
    )

    if (
        outcome_action
        == OutcomeAction.STOP
    ):
        return {
            "result": OrchestratorResult.STOP,
            "reason": claim_status,
            "attempted": True,
            "claim_result": claim_result,
        }

    if (
        outcome_action
        != OutcomeAction.VERIFY_PROFILE
    ):
        return {
            "result": OrchestratorResult.STOP,
            "reason":
                "UNKNOWN_OUTCOME_ACTION",
            "attempted": True,
            "claim_result": claim_result,
        }

    # ------------------------------------------------
    # POST-ATTEMPT PROFILE VERIFICATION
    #
    # IMPORTANT:
    # This is NEVER replaced by the prechecked status.
    # After a POST attempt we always query the actual
    # profile state again.
    #
    # Ambiguous outcomes and SUCCESS may receive one
    # delayed read-only verification retry when the
    # first verification does not establish any
    # existing profile.
    #
    # This NEVER retries the claim POST.
    # ------------------------------------------------

    verification_attempt = 0

    max_verification_attempts = (
        2
        if claim_status
        in RETRYABLE_VERIFICATION_CLAIM_STATUSES
        else 1
    )

    verification_state = None
    verification = None

    while (
        verification_attempt
        < max_verification_attempts
    ):
        verification_attempt += 1

        verification_state = (
            profile_checker(
                session
            )
        )

        if not isinstance(
            verification_state,
            dict,
        ):
            verification_profile_status = (
                "ERROR"
            )

            profile_name = None

        else:
            verification_profile_status = (
                verification_state.get(
                    "status"
                )
            )

            profile = (
                verification_state.get(
                    "profile"
                )
                or {}
            )

            profile_name = profile.get(
                "name"
            )

        verification = (
            evaluate_profile_verification(
                profile_status=(
                    verification_profile_status
                ),
                profile_name=profile_name,
                target_name=target_name,
            )
        )

        verification_result = (
            verification["result"]
        )

        log(
            "[VERIFY] "
            f"Attempt "
            f"{verification_attempt}/"
            f"{max_verification_attempts}: "
            f"{verification_result}"
        )

        # Any existing profile is conclusive.
        #
        # Target profile:
        #   SUCCESS_VERIFIED
        #
        # Different profile:
        #   UNEXPECTED_PROFILE
        #
        # Neither case should be retried.

        if (
            verification_profile_status
            == "EXISTING_PROFILE"
        ):
            break

        if (
            verification_attempt
            >= max_verification_attempts
        ):
            break

        log(
            "[VERIFY] Claim outcome not yet "
            "resolved. Waiting before one final "
            "read-only verification."
        )

        verification_sleep_fn(
            verification_retry_delay
        )

    verification_result = (
        verification["result"]
    )

    # ------------------------------------------------
    # VERIFIED SUCCESS
    # ------------------------------------------------

    if (
        verification["action"]
        == OutcomeAction.DONE
        and verification_result
        == "SUCCESS_VERIFIED"
    ):
        return {
            "result":
                OrchestratorResult
                .SUCCESS_VERIFIED,
            "reason":
                "TARGET_PROFILE_VERIFIED",
            "attempted": True,
            "claim_result": claim_result,
            "profile": (
                verification_state.get(
                    "profile"
                )
                if isinstance(
                    verification_state,
                    dict,
                )
                else None
            ),
        }

    # ------------------------------------------------
    # VERIFICATION FAILURE
    # ------------------------------------------------

    if (
        verification_result
        == "UNEXPECTED_PROFILE"
    ):
        final_result = (
            OrchestratorResult
            .UNEXPECTED_PROFILE
        )

    elif (
        verification_result
        == "NO_PROFILE_AFTER_ATTEMPT"
    ):
        final_result = (
            OrchestratorResult
            .NO_PROFILE_AFTER_ATTEMPT
        )

    else:
        final_result = (
            OrchestratorResult
            .PROFILE_STATE_UNRESOLVED
        )

    return {
        "result": final_result,
        "reason": verification_result,
        "attempted": True,
        "claim_result": claim_result,
    }
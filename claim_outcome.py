from enum import Enum

from claim import ClaimStatus


class OutcomeAction(Enum):
    DONE = "DONE"
    VERIFY_PROFILE = "VERIFY_PROFILE"
    STOP = "STOP"


def decide_outcome_action(claim_status):
    """
    Decide what must happen after a claim attempt.

    Pure local decision logic.
    Performs NO network activity.
    """

    # Explicit success still needs profile verification.
    # We do not trust only the HTTP response.
    if claim_status == ClaimStatus.SUCCESS:
        return OutcomeAction.VERIFY_PROFILE

    # Ambiguous transport/server outcomes require
    # profile verification before any conclusion.
    #
    # UNKNOWN_ERROR also requires read-only profile
    # verification because the sender was already invoked
    # and the response was not recognized conclusively.
    #
    # Examples include:
    # - unexpected 2xx responses
    # - unexpected 3xx responses
    # - unrecognized 4xx response bodies
    #
    # No automatic claim retry is permitted.
    if claim_status in {
        ClaimStatus.TIMEOUT,
        ClaimStatus.CONNECTION_ERROR,
        ClaimStatus.SERVER_ERROR,
        ClaimStatus.AMBIGUOUS_TRANSPORT_ERROR,
        ClaimStatus.UNKNOWN_ERROR,
    }:
        return OutcomeAction.VERIFY_PROFILE

    # Definitive failures should stop the flow.
    if claim_status in {
        ClaimStatus.DUPLICATE,
        ClaimStatus.NOT_ALLOWED,
        ClaimStatus.NOT_ENTITLED,
        ClaimStatus.AUTH_ERROR,
        ClaimStatus.RATE_LIMITED,
    }:
        return OutcomeAction.STOP

    # Fail closed for any unrecognized internal state.
    return OutcomeAction.STOP


def evaluate_profile_verification(
    profile_status,
    profile_name,
    target_name,
):
    """
    Evaluate a profile-state check performed after an attempt.

    Pure local logic.
    Performs NO network activity.
    """

    if profile_status == "EXISTING_PROFILE":
        if (
            profile_name
            and profile_name.lower()
            == target_name.lower()
        ):
            return {
                "action": OutcomeAction.DONE,
                "result": "SUCCESS_VERIFIED",
            }

        return {
            "action": OutcomeAction.STOP,
            "result": "UNEXPECTED_PROFILE",
        }

    if profile_status == "NO_PROFILE":
        return {
            "action": OutcomeAction.STOP,
            "result": "NO_PROFILE_AFTER_ATTEMPT",
        }

    return {
        "action": OutcomeAction.STOP,
        "result": "PROFILE_STATE_UNRESOLVED",
    }
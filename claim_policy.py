from enum import Enum


class ClaimAction(Enum):
    WAIT = "WAIT"
    ATTEMPT = "ATTEMPT"
    STOP = "STOP"


def decide_claim_action(
    *,
    window_state,
    profile_status,
    availability,
):
    """
    Pure decision logic.

    Performs NO network activity.
    Does NOT create or modify a Minecraft profile.
    """

    # Outside the drop window -> never attempt.
    if window_state == "BEFORE":
        return ClaimAction.WAIT

    if window_state == "EXPIRED":
        return ClaimAction.STOP

    if window_state != "ACTIVE":
        return ClaimAction.STOP

    # Initial-profile workflow is valid only while
    # the account still has no Java profile.
    if profile_status == "EXISTING_PROFILE":
        return ClaimAction.STOP

    if profile_status != "NO_PROFILE":
        return ClaimAction.STOP

    # Target still occupied.
    if availability == "DUPLICATE":
        return ClaimAction.WAIT

    # A transient availability failure does NOT trigger
    # an immediate retry.
    #
    # The current scheduled poll is consumed. Returning
    # WAIT allows the runner to continue only with the
    # next already-existing E4 slot.
    if availability == "TRANSIENT_ERROR":
        return ClaimAction.WAIT

    # This is the only state in which a claim attempt
    # is permitted to proceed.
    if availability == "AVAILABLE":
        return ClaimAction.ATTEMPT

    # NOT_ALLOWED, auth failures, rate limits,
    # malformed responses, unresolved responses,
    # unexpected statuses, etc. must not claim.
    return ClaimAction.STOP
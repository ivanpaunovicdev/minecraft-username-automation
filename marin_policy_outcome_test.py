"""Offline-only regression for claim policy and outcome decisions.
Imports decision modules but never calls HTTP, authentication or claim transport.
"""
from config import TARGET_NAME, DRY_RUN, LIVE_CLAIM_ARMED
from claim import ClaimStatus
from claim_policy import ClaimAction, decide_claim_action
from claim_outcome import OutcomeAction, decide_outcome_action, evaluate_profile_verification


def main():
    assert TARGET_NAME == 'Marin'
    assert DRY_RUN is True and LIVE_CLAIM_ARMED is False, 'Keep safety locks enabled'
    print('[PASS] Marin target and safety flags locked')
    count = 1
    policy_cases = [
        ('BEFORE', 'NO_PROFILE', 'AVAILABLE', ClaimAction.WAIT),
        ('EXPIRED', 'NO_PROFILE', 'AVAILABLE', ClaimAction.STOP),
        ('UNKNOWN', 'NO_PROFILE', 'AVAILABLE', ClaimAction.STOP),
        ('ACTIVE', 'EXISTING_PROFILE', 'AVAILABLE', ClaimAction.STOP),
        ('ACTIVE', 'ERROR', 'AVAILABLE', ClaimAction.STOP),
        ('ACTIVE', 'NO_PROFILE', 'DUPLICATE', ClaimAction.WAIT),
        ('ACTIVE', 'NO_PROFILE', 'TRANSIENT_ERROR', ClaimAction.WAIT),
        ('ACTIVE', 'NO_PROFILE', 'AVAILABLE', ClaimAction.ATTEMPT),
        ('ACTIVE', 'NO_PROFILE', 'RATE_LIMITED', ClaimAction.STOP),
        ('ACTIVE', 'NO_PROFILE', 'AUTH_ERROR', ClaimAction.STOP),
        ('ACTIVE', 'NO_PROFILE', 'NOT_ALLOWED', ClaimAction.STOP),
        ('ACTIVE', 'NO_PROFILE', 'ERROR', ClaimAction.STOP),
        ('ACTIVE', 'NO_PROFILE', None, ClaimAction.STOP),
    ]
    for window, profile, availability, expected in policy_cases:
        actual = decide_claim_action(window_state=window, profile_status=profile, availability=availability)
        assert actual == expected, f'Policy {window}/{profile}/{availability}: {actual} != {expected}'
        count += 1
        print(f'[PASS] Policy {window}/{profile}/{availability} -> {actual.value}')

    outcome_cases = [
        (ClaimStatus.SUCCESS, OutcomeAction.VERIFY_PROFILE),
        (ClaimStatus.TIMEOUT, OutcomeAction.VERIFY_PROFILE),
        (ClaimStatus.CONNECTION_ERROR, OutcomeAction.VERIFY_PROFILE),
        (ClaimStatus.SERVER_ERROR, OutcomeAction.VERIFY_PROFILE),
        (ClaimStatus.AMBIGUOUS_TRANSPORT_ERROR, OutcomeAction.VERIFY_PROFILE),
        (ClaimStatus.UNKNOWN_ERROR, OutcomeAction.VERIFY_PROFILE),
        (ClaimStatus.DUPLICATE, OutcomeAction.STOP),
        (ClaimStatus.NOT_ALLOWED, OutcomeAction.STOP),
        (ClaimStatus.NOT_ENTITLED, OutcomeAction.STOP),
        (ClaimStatus.AUTH_ERROR, OutcomeAction.STOP),
        (ClaimStatus.RATE_LIMITED, OutcomeAction.STOP),
        ('UNRECOGNIZED', OutcomeAction.STOP),
    ]
    for status, expected in outcome_cases:
        actual = decide_outcome_action(status)
        assert actual == expected, f'Outcome {status}: {actual} != {expected}'
        count += 1
        print(f'[PASS] Outcome {status} -> {actual.value}')

    verification_cases = [
        ('EXISTING_PROFILE', 'Marin', 'SUCCESS_VERIFIED'),
        ('EXISTING_PROFILE', 'marin', 'SUCCESS_VERIFIED'),
        ('EXISTING_PROFILE', 'Zach', 'UNEXPECTED_PROFILE'),
        ('EXISTING_PROFILE', None, 'UNEXPECTED_PROFILE'),
        ('NO_PROFILE', None, 'NO_PROFILE_AFTER_ATTEMPT'),
        ('TRANSIENT_ERROR', None, 'PROFILE_STATE_UNRESOLVED'),
    ]
    for state, name, expected in verification_cases:
        actual = evaluate_profile_verification(state, name, TARGET_NAME)
        assert actual['result'] == expected, f'Verification {state}/{name}: {actual}'
        count += 1
        print(f'[PASS] Verification {state}/{name} -> {expected}')

    print(f'\nRESULT: {count}/{count} OFFLINE POLICY/OUTCOME CHECKS PASSED')
    print('No authentication, HTTP, POST, marker creation, or live sender invocation.')


if __name__ == '__main__':
    main()

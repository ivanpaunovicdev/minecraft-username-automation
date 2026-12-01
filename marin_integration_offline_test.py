"""Marin: offline integration regression. No authentication or HTTP.

Run beside claim_orchestrator.py, claim_transport.py, claim_latch.py, etc.
All marker files are created in a disposable temporary directory.
"""
import os
import tempfile
from pathlib import Path

from config import TARGET_NAME, DRY_RUN, LIVE_CLAIM_ARMED
from claim_latch import ClaimLatch
from claim_orchestrator import run_claim_flow, OrchestratorResult


class FakeResponse:
    def __init__(self, code, body):
        self.status_code = code
        self.body = body

    def json(self):
        return self.body


def check(ok, msg):
    if not ok:
        raise AssertionError(msg)


def scenario(label, behavior, verification, expected_result, expected_verifications, marker_dir):
    marker = Path(marker_dir) / (label.lower().replace(' ', '_') + '.claim')
    counts = {'sender': 0, 'availability': 0, 'profile': 0, 'sleep': 0}
    statuses = iter(verification)

    def profile_checker(session):
        counts['profile'] += 1
        state = next(statuses)
        if state == 'EXISTING_PROFILE':
            return {'status': state, 'profile': {'name': TARGET_NAME}}
        if state == 'OTHER_PROFILE':
            return {'status': 'EXISTING_PROFILE', 'profile': {'name': 'Zach'}}
        return {'status': state}

    def availability_checker(session, name):
        counts['availability'] += 1
        check(name == TARGET_NAME, 'Wrong username')
        return 'AVAILABLE'

    def sender(**kwargs):
        counts['sender'] += 1
        check(kwargs['method'] == 'POST', 'Wrong method')
        check(kwargs['json'] == {'profileName': TARGET_NAME}, 'Wrong payload')
        check(kwargs['url'] == 'https://api.minecraftservices.com/minecraft/profile', 'Wrong URL')
        if behavior == 'timeout':
            raise TimeoutError('FAKE timeout')
        if behavior == 'connection':
            raise ConnectionError('FAKE connection error')
        if behavior == 'unexpected':
            raise RuntimeError('FAKE ambiguous failure')
        if behavior == '500':
            return FakeResponse(500, {'error': 'FAKE'})
        if behavior == '429':
            return FakeResponse(429, {'error': 'FAKE'})
        if behavior == '403':
            return FakeResponse(403, {'error': 'FAKE unknown'})
        if behavior == '200':
            return FakeResponse(200, {'id': 'fake-id', 'name': TARGET_NAME})
        raise AssertionError('Unknown fake behavior')

    latch = ClaimLatch(marker_path=str(marker))
    result = run_claim_flow(
        session={'minecraft_token': 'FAKE_TOKEN_ONLY'},
        target_name=TARGET_NAME,
        window_state='ACTIVE',
        latch=latch,
        profile_checker=profile_checker,
        availability_checker=availability_checker,
        sender=sender,
        prechecked_profile_status='NO_PROFILE',
        verification_sleep_fn=lambda seconds: counts.__setitem__('sleep', counts['sleep'] + 1),
        verification_retry_delay=0,
    )
    check(result['result'] == expected_result, f'{label}: {result}')
    check(counts['sender'] == 1, f'{label}: sender count {counts["sender"]}')
    check(counts['availability'] == 1, f'{label}: availability count')
    check(counts['profile'] == expected_verifications, f'{label}: profile checks {counts["profile"]}')
    check(latch.is_acquired() and marker.is_file(), f'{label}: persistent marker missing')

    # Simulate restarting the process: new latch, same marker.
    restarted = ClaimLatch(marker_path=str(marker))
    blocked = run_claim_flow(
        session={'minecraft_token': 'FAKE_TOKEN_ONLY'},
        target_name=TARGET_NAME,
        window_state='ACTIVE',
        latch=restarted,
        profile_checker=profile_checker,
        availability_checker=availability_checker,
        sender=sender,
        prechecked_profile_status='NO_PROFILE',
        verification_sleep_fn=lambda seconds: None,
    )
    check(blocked['result'] == OrchestratorResult.ATTEMPT_BLOCKED,
          f'{label}: restart did not block: {blocked}')
    check(counts['sender'] == 1, f'{label}: duplicate POST after restart')
    check(marker.is_file(), f'{label}: marker disappeared')
    print(f'[PASS] {label}: {result["result"]}, one fake sender, restart blocked')


def main():
    check(TARGET_NAME == 'Marin', 'Expected Marin')
    check(DRY_RUN is True and LIVE_CLAIM_ARMED is False, 'Safety flags not locked')
    print('MARIN INTEGRATION REGRESSION — FAKE SENDER, TEMPORARY MARKERS')
    print('[PASS] Marin target and safety flags locked')
    cases = [
        ('Timeout then verified', 'timeout', ['TRANSIENT_ERROR', 'EXISTING_PROFILE'], OrchestratorResult.SUCCESS_VERIFIED, 2),
        ('Timeout unresolved', 'timeout', ['NO_PROFILE', 'NO_PROFILE'], OrchestratorResult.NO_PROFILE_AFTER_ATTEMPT, 2),
        ('Connection then verified', 'connection', ['NO_PROFILE', 'EXISTING_PROFILE'], OrchestratorResult.SUCCESS_VERIFIED, 2),
        ('Server 500 unresolved', '500', ['TRANSIENT_ERROR', 'NO_PROFILE'], OrchestratorResult.NO_PROFILE_AFTER_ATTEMPT, 2),
        ('Unexpected sender failure', 'unexpected', ['NO_PROFILE', 'NO_PROFILE'], OrchestratorResult.NO_PROFILE_AFTER_ATTEMPT, 2),
        ('Unknown HTTP 403', '403', ['NO_PROFILE'], OrchestratorResult.NO_PROFILE_AFTER_ATTEMPT, 1),
        ('Rate limited POST', '429', [], OrchestratorResult.STOP, 0),
        ('Success verified', '200', ['EXISTING_PROFILE'], OrchestratorResult.SUCCESS_VERIFIED, 1),
        ('Success wrong profile', '200', ['OTHER_PROFILE'], OrchestratorResult.UNEXPECTED_PROFILE, 1),
    ]
    with tempfile.TemporaryDirectory(prefix='marin_offline_') as temp:
        for label, behavior, verification, expected, n in cases:
            scenario(label, behavior, verification, expected, n, temp)
    print(f'\nRESULT: {len(cases)+1}/{len(cases)+1} OFFLINE INTEGRATION CHECKS PASSED')
    print('No authentication, HTTP requests, real POST, or production marker changes.')


if __name__ == '__main__':
    main()

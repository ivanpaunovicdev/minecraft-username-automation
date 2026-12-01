"""Offline startup/authentication gates test. No network, credentials or real claim."""
import ast
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import config
import schedule_builder

SOURCE = Path(__file__).with_name('profiledrop_v3.py')
TREE = ast.parse(SOURCE.read_text(encoding='utf-8-sig'), filename=str(SOURCE))
FUNCTIONS = [n for n in TREE.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in ('main', 'build_claim_marker_path', 'claim_marker_exists', 'build_production_components')]
assert len(FUNCTIONS) == 4, 'Expected startup functions not found; stop rather than use real imports.'
ISOLATED = compile(ast.Module(body=FUNCTIONS, type_ignores=[]), str(SOURCE), 'exec')

class AuthStatus:
    READY = 'READY'

class LiveSenderError(Exception):
    pass

class FakeHTTP:
    def __init__(self, events):
        self.events = events
    def mount(self, prefix, adapter):
        self.events.append(('mount', prefix, adapter.max_retries))
    def get(self, *a, **k):
        raise AssertionError('Unexpected network GET')
    def request(self, *a, **k):
        raise AssertionError('Unexpected network request')
    def close(self):
        self.events.append('closed')


def run_case(label, *, marker=False, transport_locked=False, auth=None, expected_auth=0, expected_runner=0):
    events = []
    def session_factory():
        events.append('session_created')
        return FakeHTTP(events)
    def sender_factory(*, http_request=None):
        events.append('sender_gate')
        if transport_locked:
            raise LiveSenderError('Locked by offline test')
        return object()
    def auth_factory():
        events.append('auth')
        return auth
    def runner_factory(**kwargs):
        events.append('runner')
        assert len(kwargs['active_schedule']) == 99
        return {'result':'OFFLINE_TEST_ONLY', 'cycles':0, 'active_polls':0, 'latch_acquired':False}
    env = {
        '__file__':str(SOURCE), 'os':__import__('os'),
        'TARGET_NAME':config.TARGET_NAME,
        'DROP_START':config.DROP_START, 'DROP_END':config.DROP_END,
        'DRY_RUN':config.DRY_RUN, 'LIVE_CLAIM_ARMED':config.LIVE_CLAIM_ARMED,
        'POLL_INTERVAL_SECONDS':config.POLL_INTERVAL_SECONDS,
        'build_uniform_schedule':schedule_builder.build_uniform_schedule,
        'validate_schedule':schedule_builder.validate_schedule,
        'claim_marker_exists':lambda path:marker,
        'requests':SimpleNamespace(Session=session_factory),
        'HTTPAdapter':lambda **kw:SimpleNamespace(**kw),
        'create_live_sender':sender_factory,
        'LiveSenderError':LiveSenderError,
        'build_session':auth_factory, 'AuthStatus':AuthStatus,
        'get_profile_state':lambda *a,**k: (_ for _ in ()).throw(AssertionError('Unexpected profile call')),
        'check_availability':lambda *a,**k: (_ for _ in ()).throw(AssertionError('Unexpected availability call')),
        'run_runner_v3':runner_factory,
        'log':lambda msg:None,
    }
    exec(ISOLATED, env)
    env['claim_marker_exists'] = lambda path: marker
    env['main']()
    assert events.count('auth') == expected_auth, (label, events)
    assert events.count('runner') == expected_runner, (label, events)
    assert ('closed' in events) == ('session_created' in events), (label, events)
    if marker:
        assert not events, events
    if transport_locked:
        assert 'auth' not in events and 'runner' not in events
    print('[PASS]', label)


def main():
    assert config.DRY_RUN is True and config.LIVE_CLAIM_ARMED is False, 'Keep safety flags locked.'
    assert config.TARGET_NAME == 'Marin', 'Unexpected target.'
    assert (config.DROP_END - config.DROP_START).total_seconds() == 1470
    print('MARIN AUTH/STARTUP TEST — AST-isolated, no real imports or network')
    run_case('Persistent marker stops before session creation', marker=True)
    run_case('Live transport lock stops before authentication', transport_locked=True)
    run_case('Invalid authentication result is rejected', auth=None, expected_auth=1)
    run_case('Non-READY authentication is rejected', auth={'status':'DENIED'}, expected_auth=1)
    run_case('Missing session is rejected', auth={'status':AuthStatus.READY}, expected_auth=1)
    run_case('Non-dict session is rejected', auth={'status':AuthStatus.READY, 'session':'invalid'}, expected_auth=1)
    run_case('Missing Minecraft token is rejected', auth={'status':AuthStatus.READY, 'session':{}}, expected_auth=1)
    run_case('READY with token reaches fake runner only', auth={'status':AuthStatus.READY, 'session':{'minecraft_token':'FAKE_TOKEN'}}, expected_auth=1, expected_runner=1)
    print('\nRESULT: 8/8 OFFLINE STARTUP TESTS PASSED')
    print('No authentication, network access, marker writes or live POST.')
    print('HTTP response classification (401/403/429/500) is NOT tested here.')

if __name__ == '__main__':
    main()

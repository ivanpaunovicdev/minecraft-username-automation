"""Offline HTTP classification regression. Reads source AST; never imports live modules."""
import ast
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent


def load_functions(filename, names, env):
    path = ROOT / filename
    tree = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert len(nodes) == len(names), f'Missing expected functions in {filename}'
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), env)
    return env


class FakeRequestException(Exception):
    pass


class FakeResponse:
    def __init__(self, code, body=None, broken=False):
        self.status_code = code
        self.body = body
        self.broken = broken

    def json(self):
        if self.broken:
            raise ValueError('invalid JSON')
        return self.body


class ClaimStatus:
    SUCCESS = 'SUCCESS'
    AUTH_ERROR = 'AUTH_ERROR'
    RATE_LIMITED = 'RATE_LIMITED'
    SERVER_ERROR = 'SERVER_ERROR'
    DUPLICATE = 'DUPLICATE'
    NOT_ALLOWED = 'NOT_ALLOWED'
    NOT_ENTITLED = 'NOT_ENTITLED'
    UNKNOWN_ERROR = 'UNKNOWN_ERROR'


def main():
    import config
    assert config.TARGET_NAME == 'Marin'
    assert config.DRY_RUN is True and config.LIVE_CLAIM_ARMED is False
    logs = []
    av_env = {
        'requests': SimpleNamespace(RequestException=FakeRequestException),
        'REQUEST_TIMEOUT': config.REQUEST_TIMEOUT,
        'AVAILABILITY_URL': 'https://offline.invalid/{username}',
        'log': logs.append,
    }
    load_functions('availability_check.py', ['check_availability'], av_env)
    claim_env = {'ClaimStatus': ClaimStatus}
    load_functions('claim_response.py', ['_get_error_fields', 'parse_claim_response'], claim_env)
    availability = av_env['check_availability']
    claim = claim_env['parse_claim_response']
    checks = 0

    def check(label, condition):
        nonlocal checks
        assert condition, label
        checks += 1
        print('[PASS]', label)

    def get_case(code=None, body=None, broken=False, exception=None):
        calls = []
        def fake_get(url, **kwargs):
            calls.append((url, kwargs))
            if exception:
                raise exception
            return FakeResponse(code, body, broken)
        result = availability({'minecraft_token':'FAKE_TOKEN'}, 'Marin', http_get=fake_get)
        assert len(calls) == 1, 'Availability made unexpected repeated GET'
        assert calls[0][1]['timeout'] == config.REQUEST_TIMEOUT
        assert calls[0][1]['headers']['Authorization'] == 'Bearer FAKE_TOKEN'
        return result

    print('MARIN HTTP CLASSIFICATION — AST isolated; NO AUTH, NO HTTP, NO POST')
    for code, expected in [(401,'AUTH_ERROR'), (403,'ERROR'), (429,'RATE_LIMITED'), (500,'TRANSIENT_ERROR'), (503,'TRANSIENT_ERROR')]:
        check(f'Availability HTTP {code} -> {expected}', get_case(code, {'error':'TEST'}) == expected)
    check('Availability 200 AVAILABLE', get_case(200, {'status':'AVAILABLE'}) == 'AVAILABLE')
    check('Availability 200 DUPLICATE', get_case(200, {'status':'DUPLICATE'}) == 'DUPLICATE')
    check('Availability 200 invalid JSON -> ERROR', get_case(200, broken=True) == 'ERROR')
    check('Availability 200 missing status -> ERROR', get_case(200, {}) == 'ERROR')
    check('Availability timeout -> TRANSIENT_ERROR', get_case(exception=FakeRequestException('fake timeout')) == 'TRANSIENT_ERROR')
    check('Availability missing token -> None', availability({}, 'Marin', http_get=lambda *a,**k: (_ for _ in ()).throw(AssertionError('unexpected GET'))) is None)

    for code, expected in [(200,'SUCCESS'), (201,'SUCCESS'), (401,'AUTH_ERROR'), (403,'UNKNOWN_ERROR'), (429,'RATE_LIMITED'), (500,'SERVER_ERROR'), (503,'SERVER_ERROR')]:
        result = claim(FakeResponse(code, {'id':'FAKE_ID','name':'Marin'} if code in (200,201) else {'error':'TEST'}))
        check(f'Claim HTTP {code} -> {expected}', result['status'] == expected and result['http_status'] == code)
    for error, expected in [('DUPLICATE','DUPLICATE'), ('NOT_ALLOWED','NOT_ALLOWED'), ('NOT_ENTITLED','NOT_ENTITLED')]:
        result = claim(FakeResponse(403, {'details':{'status':error}}))
        check(f'Claim HTTP 403 {error} -> {expected}', result['status'] == expected)
    check('Claim HTTP 200 invalid JSON -> SUCCESS (current behavior; needs downstream verification)', claim(FakeResponse(200, broken=True))['status'] == 'SUCCESS')
    print(f'\nRESULT: {checks}/{checks} OFFLINE HTTP CLASSIFICATION CHECKS PASSED')
    print('NOTE: This tests classification only, NOT runner response handling or live readiness.')
    print('No live modules imported; no authentication, network access, or marker writes.')

if __name__ == '__main__':
    main()

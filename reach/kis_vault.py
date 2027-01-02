# -*- coding: utf-8 -*-
"""reach/kis_vault.py — 한국투자(KIS) 접근토큰 보관함(2026-12-05, 사용자 요청: "한투 토큰 발급 카카오톡이 너무 많이 온다").

왜: 한투는 접근토큰을 발급할 때마다 카카오톡 알림을 보낸다. 토큰은 하루 유효(응답의 access_token_token_expired),
    발급은 1분에 1번, 6시간 안 재신청은 같은 토큰을 돌려준다. 그런데 GitHub 작업마다 새로 받아(하루 30번 넘게) 알림이 쌓였다.
어떻게: 하루 한 번(매일 06:10 KST, kis-token 워크플로·kis/token_keeper.py) 받은 토큰을 저장소의 전용 가지 `kis-token` 의
    token.json 에 암호화해 두고, 모든 GitHub 작업(reach/kis.py 의 KIS)이 이것을 꺼내 쓴다.
  · 암호화: KIS_REAL_APP_SECRET 에서 PBKDF2-SHA256(20만 번)으로 만든 키 — HMAC-SHA256 카운터 방식 암호 + HMAC 확인값.
    표준 라이브러리만 쓴다(작업마다 cryptography 를 깔지 않아도 되게). 앱 시크릿 없이는 풀 수 없다
    (카카오 갱신 토큰을 state/ 에 암호화해 두는 것과 같은 생각). 공개되는 것은 발급·만료 시각과 기록뿐이다.
  · 읽기: `git ls-remote` 로 가지 끝 커밋을 찾아 그 커밋의 raw 파일을 받는다(가지 이름 주소는 몇 분 늦게 바뀔 수 있어서).
    공개 주소가 안 되면(저장소가 비공개 등) 실행 토큰으로 GitHub API 에서 같은 파일을 읽는다(2027-01-02, ghread.py) — 공개 주소가 되는 동안은 전과 같다.
  · 쓰기: GitHub Actions 안에서만 — actions/checkout 이 남긴 실행 토큰(또는 KIS_VAULT_TOKEN)으로 가지를 한 커밋짜리로 덮어쓴다.
    main 기록은 건드리지 않고, kis-token 가지 push 로 도는 워크플로는 없다.
  · 보관함을 못 쓰면 작업은 전처럼 직접 발급하고(대체 발급) 받은 토큰을 보관함에 다시 넣어 다른 작업이 이어 쓰게 한다.
    대체 발급은 token.json 의 기록(log)에 남고, 다음 06:10 갱신 때 카카오톡으로 한 번 알린다.
토큰·비밀값은 로그에 찍지 않는다. PC 분봉 수집기(kis/pc/collector.py)는 이 보관함을 쓰지 않는다(사용자 결정 2026-12-05: 기존 유지).
"""
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

BRANCH = 'kis-token'
FILE = 'token.json'
KST = dt.timezone(dt.timedelta(hours=9))
FMT = '%Y-%m-%d %H:%M:%S'
REAL = 'https://openapi.koreainvestment.com:9443'
_SALT = b'kospi-dashboard-kis-token-v1'
_KEYS = {}


def repo():
    """보관함이 있는 저장소. 보통은 지금 도는 저장소 — 수집을 다른 저장소로 나눈 뒤에는 KIS_VAULT_REPO 에 적은 곳을 읽는다(2027-01-02)"""
    return os.environ.get('KIS_VAULT_REPO') or os.environ.get('GITHUB_REPOSITORY') or 'june1579-cmd/kospi-dashboard'


def remote():
    return f'https://github.com/{repo()}.git'


def now():
    """한국 시각(시간대 정보 없는 값 — 한투 만료 시각 문자열과 바로 비교)"""
    return dt.datetime.now(KST).replace(tzinfo=None, microsecond=0)


def parse(s):
    try: return dt.datetime.strptime(str(s), FMT)
    except Exception: return None


def kid(appkey):
    """앱키를 바꾸면 보관함 토큰을 쓰지 않게 하는 표(앱키 자체는 드러나지 않음)"""
    return hashlib.sha256(('kis-vault|' + (appkey or '')).encode()).hexdigest()[:12]


def who():
    w = os.environ.get('GITHUB_WORKFLOW')
    if not w: return '로컬'
    ev = os.environ.get('GITHUB_EVENT_NAME', '')
    rid = os.environ.get('GITHUB_RUN_ID', '')
    return f'{w} ({ev} #{rid})' if rid else f'{w} ({ev})'


# ───────────── 암호화(표준 라이브러리만) ─────────────
def _keys(secret):
    if secret not in _KEYS:
        k = hashlib.pbkdf2_hmac('sha256', secret.encode(), _SALT, 200000, 64)
        _KEYS[secret] = (k[:32], k[32:])
    return _KEYS[secret]


def _stream(ek, nonce, n):
    out = bytearray(); i = 0
    while len(out) < n:
        out += hmac.new(ek, nonce + i.to_bytes(4, 'big'), hashlib.sha256).digest(); i += 1
    return bytes(out[:n])


def seal(secret, obj):
    ek, mk = _keys(secret)
    pt = json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode()
    nonce = os.urandom(16)
    ct = bytes(a ^ b for a, b in zip(pt, _stream(ek, nonce, len(pt))))
    tag = hmac.new(mk, b'v1' + nonce + ct, hashlib.sha256).digest()
    return base64.b64encode(nonce + ct + tag).decode()


def unseal(secret, box):
    try:
        raw = base64.b64decode(box)
        nonce, ct, tag = raw[:16], raw[16:-32], raw[-32:]
        ek, mk = _keys(secret)
        if len(raw) < 49 or not hmac.compare_digest(tag, hmac.new(mk, b'v1' + nonce + ct, hashlib.sha256).digest()):
            return None
        return json.loads(bytes(a ^ b for a, b in zip(ct, _stream(ek, nonce, len(ct)))).decode())
    except Exception:
        return None


# ───────────── 읽기 ─────────────
def _git(*args, cwd=None, timeout=30):
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, timeout=timeout)


def head_sha():
    try:
        r = _git('ls-remote', remote(), f'refs/heads/{BRANCH}', timeout=20)
        s = (r.stdout.split() or [''])[0]
        return s if len(s) == 40 else None
    except Exception:
        return None


def _read_api():
    """공개 주소로 못 읽을 때(저장소가 비공개 등)만 — 실행 토큰으로 같은 파일을 한 번 더 읽는다(ghread.py, 2027-01-02). 안 되면 None"""
    try:
        top = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if top not in sys.path: sys.path.append(top)
        import ghread
        return json.loads(ghread.api(BRANCH, FILE, timeout=15, where=repo()).decode())
    except Exception:
        return None


def read():
    """(문서 dict 또는 None, 이유)"""
    doc, why = _read_public()
    if doc is None:
        d2 = _read_api()
        if d2 is not None: return d2, ''
    return doc, why


def _read_public():
    sha = head_sha()
    url = f'https://raw.githubusercontent.com/{repo()}/{sha or BRANCH}/{FILE}'
    last = ''
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'Cache-Control': 'no-cache'}), timeout=15) as r:
                return json.loads(r.read().decode()), ''
        except urllib.error.HTTPError as e:
            if e.code == 404 and not sha: return None, '보관함 비어 있음'
            last = '보관함 비어 있음' if e.code == 404 else f'읽기 실패 HTTP {e.code}'   # 커밋은 있는데 404 = 막 올라간 직후일 수 있어 다시
        except Exception as e:
            last = f'읽기 실패 {type(e).__name__}'
        time.sleep(2 * (i + 1))
    return None, last


def _local_path():
    d = os.environ.get('RUNNER_TEMP') or tempfile.gettempdir()
    return os.path.join(d, 'kis_token_local.json')


def _check(doc, appkey, secret, min_left, avoid):
    if not isinstance(doc, dict) or not doc.get('box'): return None, None, '보관함 비어 있음'
    if doc.get('kid') != kid(appkey): return None, None, '앱키가 다름(키를 바꿨으면 정상)'
    p = unseal(secret, doc['box'])
    if not p or not p.get('token'): return None, None, '풀기 실패(앱 시크릿이 바뀌었을 수 있음)'
    exp = parse(p.get('expires'))
    if not exp: return None, None, '만료 시각 없음'
    left = (exp - now()).total_seconds()
    if left < min_left: return None, None, f'보관함 토큰 만료{"됨" if left <= 0 else " 임박"}({p.get("expires")})'
    if avoid and p['token'] == avoid: return None, None, '보관함 토큰도 거절됨'
    return p['token'], exp, ''


def get(appkey, secret, min_left=300, avoid=None):
    """보관함(같은 실행 안의 사본 → 저장소 가지) 토큰. (토큰, 만료 datetime, 이유) — 못 쓰면 토큰 None, 이유 글"""
    try:
        with open(_local_path(), encoding='utf-8') as f:
            t, e, _ = _check(json.load(f), appkey, secret, min_left, avoid)
        if t: return t, e, ''
    except Exception:
        pass
    doc, why = read()
    if doc is None: return None, None, why
    return _check(doc, appkey, secret, min_left, avoid)


# ───────────── 발급(한투) ─────────────
def issue(appkey, secret, tries=6, wait=65, base=REAL):
    """한투에서 새로 받는다(알림 1번). (토큰, 만료 문자열) 또는 예외. 1분 1회 제한에 걸리면 65초 쉬고 다시."""
    last = ''
    for _ in range(tries):
        try:
            req = urllib.request.Request(base + '/oauth2/tokenP', method='POST',
                                         data=json.dumps({'grant_type': 'client_credentials', 'appkey': appkey, 'appsecret': secret}).encode(),
                                         headers={'content-type': 'application/json; charset=utf-8'})
            try:
                with urllib.request.urlopen(req, timeout=20) as r: js = json.loads(r.read().decode())
            except urllib.error.HTTPError as e:
                js = json.loads(e.read().decode() or '{}')
        except Exception as e:
            js = {'error_description': repr(e)[:80]}
        if js.get('access_token'):
            exp = js.get('access_token_token_expired') or (now() + dt.timedelta(hours=23)).strftime(FMT)
            return js['access_token'], exp
        last = f"{js.get('error_code', '')} {str(js.get('error_description', js.get('msg1', '')))[:60]}".strip()
        print('토큰 발급 대기:', last, flush=True); time.sleep(wait)
    raise RuntimeError('KIS 토큰 발급 실패: ' + last)


# ───────────── 쓰기(GitHub Actions 안에서만) ─────────────
def _auth_header():
    tok = os.environ.get('KIS_VAULT_TOKEN')
    if tok:
        return 'AUTHORIZATION: basic ' + base64.b64encode(f'x-access-token:{tok}'.encode()).decode()
    for d in [os.environ.get('GITHUB_WORKSPACE'), os.getcwd()]:
        if not d: continue
        try:
            r = _git('config', '--includes', '--get-regexp', r'^http\..*\.extraheader$', cwd=d, timeout=10)
            for line in r.stdout.splitlines():
                parts = line.split(' ', 1)
                if len(parts) == 2 and 'AUTHORIZATION' in parts[1].upper(): return parts[1]
        except Exception:
            pass
    return None


def put(appkey, secret, token, expires, reason, kind):
    """보관함에 넣는다. kind: '정기'(06:10 갱신) · '대체'(작업이 직접 받음). (성공 여부, 글) — 예외를 밖으로 내지 않는다"""
    try:
        return _put(appkey, secret, token, expires, reason, kind)
    except Exception as e:
        return False, f'보관함 쓰기 오류 {type(e).__name__}'


def _put(appkey, secret, token, expires, reason, kind):
    t0 = now().strftime(FMT)
    entry = {'at': t0, 'by': who(), 'kind': kind, 'reason': reason, 'expires': expires}
    doc_local = {'v': 1, 'kid': kid(appkey), 'issued_at': t0, 'expires': expires,
                 'box': seal(secret, {'token': token, 'expires': expires, 'issued_at': t0})}
    try:                                                  # 같은 실행 안의 다른 프로그램이 다시 받지 않게(실행 임시 폴더, 암호화된 채로)
        p = _local_path()
        with open(p, 'w', encoding='utf-8') as f: json.dump(doc_local, f)
        os.chmod(p, 0o600)
    except Exception:
        pass
    if not os.environ.get('GITHUB_ACTIONS'): return False, 'GitHub Actions 밖 — 보관함에 쓰지 않음'
    if not os.environ.get('KIS_VAULT_TOKEN') and repo() != (os.environ.get('GITHUB_REPOSITORY') or repo()): return False, '보관함이 다른 저장소에 있음 — 쓰지 않음(이 실행 안에서만 씀)'      # 이 저장소의 실행 토큰을 다른 저장소로 보내지 않게
    auth = _auth_header()
    if not auth: return False, '실행 토큰 없음 — 보관함에 쓰지 않음'
    old, _ = read()
    log = [x for x in ((old or {}).get('log') or []) if isinstance(x, dict)][-59:] + [entry]
    doc = dict(doc_local, by=who(), kind=kind, reason=reason, log=log,
               note='한국투자 접근토큰 보관함 — 내용은 앱 시크릿으로 암호화됨. 설명: reach/kis_vault.py (main 가지)')
    d = tempfile.mkdtemp(prefix='kisvault-')
    try:
        with open(os.path.join(d, FILE), 'w', encoding='utf-8') as f: json.dump(doc, f, ensure_ascii=False, indent=1)
        with open(os.path.join(d, 'README.md'), 'w', encoding='utf-8') as f:
            f.write('# kis-token 가지\n\n한국투자(KIS) 접근토큰 보관함입니다. 매일 06:10(KST) `kis-token` 워크플로가 한 번 갱신하고, '
                    'GitHub 작업들이 이 토큰을 같이 씁니다(토큰 발급 카카오톡 알림을 하루 1번으로 줄이기 위해).\n\n'
                    '`token.json` 의 `box` 는 앱 시크릿에서 만든 키로 암호화돼 있습니다. 설명은 main 가지의 `reach/kis_vault.py`.\n'
                    '이 가지는 매번 한 커밋짜리로 덮어씁니다 — 손으로 고치지 마세요.\n')
        for a in (['init', '-q'], ['checkout', '-q', '-b', BRANCH], ['add', '-A'],
                  ['-c', 'user.name=dashboard-bot', '-c', 'user.email=dashboard-bot@users.noreply.github.com',
                   'commit', '-q', '-m', f'KIS 토큰 보관 — {kind}: {reason} ({t0} KST, {who()})']):
            r = _git(*a, cwd=d)
            if r.returncode != 0: return False, f'git {a[0]} 실패: {(r.stderr or r.stdout).strip()[:120]}'
        err = ''
        for i in range(3):
            r = _git('-c', f'http.https://github.com/.extraheader={auth}', 'push', '-q', '-f',
                     remote(), f'HEAD:refs/heads/{BRANCH}', cwd=d, timeout=60)
            if r.returncode == 0: return True, '보관함에 넣음'
            err = (r.stderr or r.stdout).strip().replace(auth, '***')[:160]; time.sleep(5 * (i + 1))
        return False, 'push 실패: ' + err
    finally:
        subprocess.run(['rm', '-rf', d], capture_output=True)

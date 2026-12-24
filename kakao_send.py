# -*- coding: utf-8 -*-
"""kakao_send.py — 알림 글 보내기. 2026-12-24 부터 모든 글은 웹판 '알림함'으로 가고, 카카오톡은 정해 둔 몇 가지만 간다.

사용자 지시(2026-12-24): "카카오톡으로 오는 모든 메세지를 웹판 오른쪽 상단에 알림 버튼을 만들고 정리된 창이 뜨도록 · 카카오톡으로는 더이상
  기존 메세지가 오지 않도록 · 지금부터는 모의투자가 통과될 때와 모의투자 결과를 매일 보고하고, 수집이 멈춰지거나 시스템이 해결할 수 없는
  상태가 되어 멈추거나 멈출 수 있을 때만 메세지". 같은 날 고른 것: 통과 = 등급 통과 + 설정 자동 변경 · 결과 = 거래일 21:20쯤 숫자만 ·
  멈춤 = 스스로 못 살렸을 때(풀리면 '해결' 한 통) · 미리 알림 = 토큰·키 만료와 갱신 실패 / 한도에 가까워질 때 / 같은 실패가 되풀이될 때 ·
  관심 100칸에서 직접 켠 목표가·입출강도는 카톡 유지.

하는 일(글 파일 = ===== 로 나눈 여러 통):
  1 모든 글을 알림함에 넣는다 — 웹판 잠금 관문의 /__gate/inbox (web-gate/worker.js). 웹판 메뉴 오른쪽 위 '알림' 단추(docs/webnav.js)가 읽는다.
  2 카카오톡 '나에게 보내기'는 아래 종류만. 그 밖의 글은 무엇이 부르든 카카오톡으로 가지 않는다(부르는 쪽을 고치지 않아도 끊김).
       halt        수집 멈춤(스스로 못 살림) · 해결 못 함 · 멈출 위험 · 그 해결          (세부: stop · stuck · risk · ok)
       paper:pass  모의투자 등급 통과 · 설정 자동 변경
       paper:daily 모의투자 매일 결과
       hit         관심 100칸에서 사용자가 종목마다 직접 켠 목표가·입출강도
     종류는 부르는 쪽이 밝힌 것만 친다: --kind 종류[:세부]  또는 글 첫 줄 '!종류[:세부]'(그 줄은 보내지 않음, 통마다 따로 붙일 수 있음).
     밝히지 않은 글은 보낸 워크플로 이름으로 알림함 칸(종류·판 이름)만 정하고 카카오톡은 보내지 않는다.
  3 같은 글(같은 날·같은 곳)이 다시 오면 알림함에 다시 넣지 않고, 이미 카카오톡으로 나간 글이면 다시 보내지 않는다(보내다 만 글은 다시 보냄).
    --once 를 붙이면 날짜가 바뀌어도 같은 글로 본다(다음 날 아침 보충 발송용). 카카오톡은 하루 30통까지(넘으면 알림함에만).

환경변수: KAKAO_REST_KEY, KAKAO_REFRESH_TOKEN (GitHub Secrets), 선택 KAKAO_CLIENT_SECRET, DASH_LINK(버튼 링크)
  알림함 열쇠는 KAKAO_REST_KEY 에서 한 방향(SHA-256)으로 만든다 — 관문 배포 워크플로(web-gate.yml)가 같은 값을 Worker 비밀값으로 넣어 둔다.
  NOTIFY_TEST=1 이면 시험: 알림함의 시험 칸(알림 창에 안 보임, 하루 뒤 사라짐)에만 넣고 카카오톡은 보내지 않는다.
갱신 토큰 보관: 카카오가 새 refresh 토큰을 주면 state/kakao_token.json 에 REST 키로 만든 키로 암호화해 저장하고 다음 실행부터 그것을 쓴다(비밀값 수정 권한 없이도 연장).
  카카오톡을 보낼 글이 없으면 카카오에 아예 붙지 않는다(토큰도 건드리지 않음). 토큰이 끊기지 않게 하루 한 번 알림 경로 점검(inbox-tool.yml)이 갱신을 확인한다.
사용: python kakao_send.py --file report/kakao.txt [--kind halt:stop] [--once] [--inbox-only] [--link https://...] [--button 글자] [--src 이름] [--sys 판 이름] [--dry]
  카카오톡으로 못 나간 글(알림 창의 '카톡 실패')은 inbox-tool 의 retry(매시)가 하루 안에 다시 보낸다 — 못 붙는 실행기를 만나도 잃지 않게(2026-12-24).
끝 코드: 0 다 됨 · 2 카카오 토큰 갱신 실패 · 3 카카오톡 일부 실패 · 4 알림함에 넣지 못함(카카오톡은 됨 또는 대상 아님)
로그: 알림함은 '알림함 200 …', 카카오톡은 전과 같이 '발송 200 …' — '발송' 줄 수가 곧 카카오톡 통수다.
"""
import argparse, base64, hashlib, json, os, re, sys, time
import requests

STATE = 'state/kakao_token.json'
WAITS = (5, 15)   # 2026-11-30 업그레이드 U-1129-3: 연결이 아예 맺어지지 않았을 때만 5초·15초 쉬고 다시(처음 것까지 3번)

GATE = 'https://kospi-web.june1579.workers.dev'
WEB = GATE + '/kospi-dashboard/'
OLD_WEB = 'https://june1579-cmd.github.io/kospi-dashboard/'
INBOX_URL = os.environ.get('INBOX_URL') or GATE + '/__gate/inbox'
INBOX_WAITS = (0, 3, 8)        # 알림함 넣기: 처음 것까지 3번
KAKAO_DAY_MAX = 30             # 카카오톡 하루 통수(넘으면 알림함에만) — 같은 알림이 되풀이돼 쏟아지는 일을 막음
KAKAO_OK = {('halt', None), ('paper', 'pass'), ('paper', 'daily'), ('hit', None)}   # (종류, 세부) — 세부 None 은 그 종류 전부
KINDS = ('halt', 'paper', 'hit', 'watch', 'ops', 'judge', 'lab', 'board', 'etc')
TAG = re.compile(r'^!([a-z]+)(?::([a-z0-9_]+))?[ \t]*$')
TOKEN_WHY = ''                 # 마지막 kakao_token() 이 왜 안 됐나: 'net' 카카오에 붙지 못함(실행기 연결 문제일 수 있음) · 'deny' 카카오가 거절(토큰 문제) · '' 됨

# 보낸 워크플로(GITHUB_WORKFLOW = 워크플로 name) → (알림함 종류, 판 이름, 웹판 경로). 여기 없는 이름은 ('etc', 이름 그대로, 총괄).
SRC = {
    'dashboard-update': ('board', '코스피 대시보드', ''),
    'fpanic-yearly': ('board', '코스피 대시보드', ''),
    'kofia-watch': ('board', '코스피 대시보드', ''),
    'ai-board-alert': ('board', 'AI 경고판', 'ai/'),
    'usx-alert': ('board', 'AI 경고판', 'ai/'),
    'us-walls': ('board', '선물옵션', 'fo/#s11'),
    'occ-walls': ('board', '선물옵션', 'fo/#s11'),
    'pub-watch': ('board', '선물옵션', 'fo/#s11'),
    'krx-pub-watch': ('board', '선물옵션', 'fo/'),
    'reach-bars': ('board', '장중 도달 확률', 'reach/'),
    'judge': ('judge', '예측 검증', 'judge/'),
    'lab-ledger': ('lab', '대시보드 연구소', 'research/'),
    'uni-lab': ('lab', '연구소(11/24 멈춤)', 'lab/'),
    'deriv-notify': ('lab', '연구소(11/24 멈춤)', 'lab/'),
    'labweb-notify': ('lab', '연구소(11/24 멈춤)', 'lab/'),
    'paper': ('paper', '모의투자 연구소', 'paper/'),
    'watch-alert': ('hit', '관심 100칸', 'watch/'),
    'watchdog': ('watch', '감시·수리', 'ops/'),
    'kis-token': ('watch', '한국투자 토큰', 'ops/'),
    'pc-notify': ('watch', 'PC 수집기', 'datahub/'),
    'pc-watchdog': ('watch', 'PC 수집기', 'datahub/'),
    'short-backfill': ('watch', '공매도 수집', 'datahub/'),
    'ops-notify': ('ops', '운영 점검', 'ops/'),
    'audit': ('ops', '신호·명단 검증', 'ops/'),
    'inbox-tool': ('watch', '알림 경로 점검', 'ops/'),
    'kis-connect-test': ('etc', '한국투자 시험', 'ops/'),
    'kis-minute-probe': ('etc', '한국투자 시험', 'ops/'),
    'kis-rate-recheck': ('etc', '한국투자 시험', 'ops/'),
}
# 글머리로 세부 칸만 정한다(알림 창에서 묶어 보이는 데만 씀 — 카카오톡 대상인지는 여기서 정하지 않는다)
HEADS = (
    (re.compile(r'^\[승인 필요'), 'ops', 'approve'),
    (re.compile(r'^\[운영 점검'), 'ops', 'daily'),
    (re.compile(r'^\[(업그레이드 (완료|실패)|수리)'), 'watch', 'repair'),
    (re.compile(r'^\[감시 해결'), 'watch', 'ok'),
    (re.compile(r'^\[자동 복구'), 'watch', 'auto'),
    (re.compile(r'^\[감시'), 'watch', 'watch'),
)


def never_connected(e):
    """연결이 아예 맺어지지 않은 실패인가(요청이 나가지 않았음이 분명한 것만). 보낸 뒤 끊긴 것('Connection aborted'·reset)·응답 기다리다 끊긴 것(ReadTimeout)은 아님."""
    if isinstance(e, requests.exceptions.ConnectTimeout): return True
    if not isinstance(e, requests.exceptions.ConnectionError): return False
    try: from urllib3.exceptions import NewConnectionError as kinds   # NameResolutionError(urllib3 2.x)는 이것의 하위
    except Exception: return False
    try:
        from urllib3.exceptions import NameResolutionError
        kinds = (kinds, NameResolutionError)
    except Exception: pass
    todo, seen = [e], []
    while todo and len(seen) < 12:   # 속 원인 따라가기: ConnectionError → MaxRetryError(.reason) → NewConnectionError
        x = todo.pop()
        if x is None or any(x is y for y in seen): continue
        seen.append(x)
        if isinstance(x, kinds): return True
        todo += [v for v in getattr(x, 'args', ()) if isinstance(v, BaseException)] + [getattr(x, 'reason', None), x.__cause__]
    return False

def post(what, url, **kw):
    """requests.post 한 번. 연결이 아예 맺어지지 않은 실패면 WAITS 만큼 쉬고 다시 — 그래도 안 되면 None. 그 밖의 실패(ReadTimeout·보낸 뒤 끊김)는 전처럼 예외, 응답이 오면(4xx·5xx 포함) 그대로 돌려줌(다시 시도 안 함 — 글이 이미 나갔거나 새 토큰이 이미 발급됐을 수 있음)."""
    for i in range(len(WAITS) + 1):
        try: return requests.post(url, **kw)
        except requests.exceptions.RequestException as e:
            if not never_connected(e): raise
            print(f'카카오 연결 안 됨({what}, {i + 1}번째): {type(e).__name__}')
            if i < len(WAITS): time.sleep(WAITS[i])
    print(f'카카오 연결 실패({len(WAITS) + 1}번 시도) — {what}')
    return None

def fernet(key_src):
    try:
        from cryptography.fernet import Fernet
    except Exception: return None
    return Fernet(base64.urlsafe_b64encode(hashlib.pbkdf2_hmac('sha256', key_src.encode(), b'kospi-dashboard-kakao', 200000, 32)))

def load_refresh(rest_key):
    env = os.environ.get('KAKAO_REFRESH_TOKEN', '').strip()
    if os.path.exists(STATE):
        try:
            js = json.load(open(STATE, encoding='utf-8')); f = fernet(rest_key)
            if f and js.get('seed') == hashlib.sha256(env.encode()).hexdigest()[:16]:   # 비밀값이 바뀌었으면(재발급) 파일보다 비밀값 우선
                return f.decrypt(js['token'].encode()).decode()
        except Exception as e: print('state 토큰 읽기 실패(비밀값 사용):', repr(e))
    return env

def save_refresh(rest_key, token, env_token):
    f = fernet(rest_key)
    if not f: return
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump({'token': f.encrypt(token.encode()).decode(), 'seed': hashlib.sha256(env_token.encode()).hexdigest()[:16]}, open(STATE, 'w', encoding='utf-8'))


# ── 글 읽기·종류 ─────────────────────────────────────────────
def kind_of(s):
    """'halt:stop' → ('halt', 'stop'). 모르는 종류면 None."""
    if not s: return None
    k, _, sub = s.strip().partition(':')
    if k not in KINDS or (sub and not re.fullmatch(r'[a-z0-9_]+', sub)): return None
    return k, sub

def read_msgs(text, arg_kind, src):
    """글 파일 → [{text, kind, sub, said}] . said = 부르는 쪽이 종류를 밝혔는가(--kind 또는 '!종류' 줄) — 밝힌 것만 카카오톡 대상이 될 수 있다."""
    base = SRC.get(src, ('etc', src, 'ops/'))
    out = []
    for blk in text.split('====='):
        lines = blk.strip().split('\n')
        said = None
        while lines and lines[0].strip() == '': lines.pop(0)
        m = TAG.match(lines[0].strip()) if lines else None
        if m:
            said = kind_of(m.group(1) + (':' + m.group(2) if m.group(2) else '')); lines.pop(0)
            if said is None: print(f'모르는 종류 줄({m.group(0).strip()[:30]}) — 밝히지 않은 글로 봄')
        body = '\n'.join(lines).strip()
        if not body: continue
        if said is None and arg_kind: said = arg_kind
        if said: kind, sub = said
        else:
            kind, sub = base[0], ''
            for rx, k2, s2 in HEADS:
                if rx.search(body): kind, sub = k2, s2; break
        out.append({'text': body, 'kind': kind, 'sub': sub, 'said': bool(said)})
    return out

def kakao_wanted(m):
    return m['said'] and ((m['kind'], None) in KAKAO_OK or (m['kind'], m['sub']) in KAKAO_OK)

def web_link(link):
    """옛 주소(github.io)는 잠금 관문 주소로."""
    link = (link or '').strip()
    return WEB + link[len(OLD_WEB):] if link.startswith(OLD_WEB) else link


# ── 알림함 ───────────────────────────────────────────────────
def inbox_key():
    k = ''.join(os.environ.get('KAKAO_REST_KEY', '').split())
    return hashlib.sha256(('kospi-inbox/v1:' + k).encode()).hexdigest() if k else ''

def inbox_post(body):
    """알림함에 넣기. 돌려주는 값: 응답(dict, ok 가 True) | {'ok': False, 'status': n}(다시 해도 같은 답) | None(붙지 못함)."""
    key = inbox_key()
    if not key: print('알림함 열쇠 없음(KAKAO_REST_KEY 없음) — 알림함 건너뜀'); return None
    last = None
    for i, w in enumerate(INBOX_WAITS):
        if w: time.sleep(w)
        try: r = requests.post(INBOX_URL, json=body, headers={'X-Inbox-Key': key}, timeout=15)
        except requests.exceptions.RequestException as e:
            print(f'알림함 연결 안 됨({i + 1}번째): {type(e).__name__}'); continue
        if r.status_code == 200:
            try: js = r.json()
            except Exception: js = {}
            return js if isinstance(js, dict) and js.get('ok') else {'ok': False, 'status': 200}
        print(f'알림함 {r.status_code} {r.text[:120]}')
        last = {'ok': False, 'status': r.status_code}
        if r.status_code in (400, 403, 405, 413, 429): return last   # 다시 해도 같은 답
    return last


# ── 카카오톡 ─────────────────────────────────────────────────
def kakao_token():
    """access 토큰. 돌려주는 값: (토큰 | None, 끝 코드). 열쇠가 없으면 (None, 0) — 전처럼 건너뜀."""
    key = os.environ.get('KAKAO_REST_KEY', '').strip(); secret = os.environ.get('KAKAO_CLIENT_SECRET', '').strip()
    if not key: print('KAKAO_REST_KEY 없음 — 카카오톡 발송 건너뜀'); return None, 0
    refresh = load_refresh(key)
    if not refresh: print('KAKAO_REFRESH_TOKEN 없음 — kakao_auth.py 를 한 번 실행해 비밀값을 넣어 주세요'); return None, 0
    data = {'grant_type': 'refresh_token', 'client_id': key, 'refresh_token': refresh}
    if secret: data['client_secret'] = secret
    global TOKEN_WHY
    TOKEN_WHY = ''
    r = post('토큰 받기', 'https://kauth.kakao.com/oauth/token', data=data, timeout=30)
    if r is None: TOKEN_WHY = 'net'; return None, 2      # 붙지 못함 — 토큰이 잘못된 것인지는 알 수 없다(못 붙는 실행기일 수 있음)
    try: js = r.json()
    except Exception: js = {}
    if 'access_token' not in js:
        TOKEN_WHY = 'deny' if 400 <= r.status_code < 500 else 'net'     # 4xx = 카카오가 토큰을 거절. 5xx 등은 카카오 쪽 일시 문제로 본다
        print('토큰 갱신 실패(두 달 넘게 안 썼으면 kakao_auth.py 재실행):', {k: v for k, v in js.items() if k in ('error', 'error_description', 'error_code')}); return None, 2
    if js.get('refresh_token'): save_refresh(key, js['refresh_token'], os.environ.get('KAKAO_REFRESH_TOKEN', '')); print('refresh 토큰 연장 → state/ 저장')
    return js['access_token'], 0

def kakao_text(token, text, link, button):
    """글 한 통. 돌려주는 값: True 보냄 | False 실패 | None 붙지 못함(남은 글도 시도하지 않음)."""
    tpl = {'object_type': 'text', 'text': text[:200], 'link': {'web_url': link, 'mobile_web_url': link}}   # link 는 템플릿 필수 항목
    if button: tpl['button_title'] = button[:14]
    t = post('글 보내기', 'https://kapi.kakao.com/v2/api/talk/memo/default/send', headers={'Authorization': 'Bearer ' + token}, data={'template_object': json.dumps(tpl, ensure_ascii=False)}, timeout=30)
    if t is None: return None   # 세 번 다 연결 실패
    print('발송', t.status_code, t.text[:120])
    return t.status_code == 200


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--file', default='report/kakao.txt'); ap.add_argument('--alerts', default='report/alerts.json'); ap.add_argument('--link', default=os.environ.get('DASH_LINK', ''))
    ap.add_argument('--button', default='', help='버튼 글자(2026-11-26 추가, 운영 점검 알림용). 비우면 전과 같음')
    ap.add_argument('--kind', default='', help="종류[:세부] — 이 파일의 모든 통에(통 첫 줄 '!종류' 가 있으면 그것이 먼저). 카카오톡은 halt · paper:pass · paper:daily · hit 만")
    ap.add_argument('--src', default='', help='보낸 곳 이름(비우면 워크플로 이름)')
    ap.add_argument('--sys', default='', help='알림 창에 보일 판 이름(비우면 보낸 곳에 맞춰)')
    ap.add_argument('--once', action='store_true', help='날짜가 바뀌어도 같은 글이면 다시 넣지도 보내지도 않음(날짜가 들어 있는 글의 보충 발송용 — 모의투자 매일 결과·통과)')
    ap.add_argument('--inbox-only', action='store_true', help='종류는 알림함 칸에만 쓰고 카카오톡은 보내지 않는다(카카오톡이 고장이라는 알림처럼 카카오톡으로 보낼 수 없는 글)')
    ap.add_argument('--dry', action='store_true', help='아무 데도 보내지 않고 어떻게 나눌지만 찍음')
    a = ap.parse_args(argv)
    test = os.environ.get('NOTIFY_TEST', '').strip() not in ('', '0')
    src = re.sub(r'[^A-Za-z0-9_.\-]', '-', (a.src or os.environ.get('GITHUB_WORKFLOW') or 'local').strip())[:40] or 'local'
    arg_kind = kind_of(a.kind)
    if a.kind and arg_kind is None: print(f'모르는 종류(--kind {a.kind[:30]}) — 밝히지 않은 글로 봄')
    base = SRC.get(src, ('etc', src, 'ops/'))
    link = web_link(a.link) or WEB + base[2]
    sysname = (a.sys or base[1])[:30]
    try: text = open(a.file, encoding='utf-8').read()
    except OSError as e: print('글 파일을 못 읽음:', e); return 0
    msgs = read_msgs(text, arg_kind, src)
    if not msgs: print('보낼 글 없음'); return 0
    for m in msgs: m['k'] = 0; m['id'] = ''; m['want'] = kakao_wanted(m) and not a.inbox_only
    n_want = sum(m['want'] for m in msgs)
    print(f"글 {len(msgs)}통 · 보낸 곳 {src}({sysname}) · 카카오톡 대상 {n_want}통" + (' · 시험' if test else ''))
    if a.dry:
        for m in msgs: print(f"  [{m['kind']}{':' + m['sub'] if m['sub'] else ''}] {'카톡+알림함' if m['want'] else '알림함만'} | {m['text'][:70]!r}")
        return 0

    # 1) 알림함(먼저 넣어 같은 글인지 본다)
    items = [{'src': src, 'sys': sysname, 'kind': m['kind'], 'sub': m['sub'], 'text': m['text'], 'link': link, 'k': 0, **({'once': True} if a.once else {})} for m in msgs]
    body = {'items': items}
    if test: body['test'] = True
    res = inbox_post(body)
    inbox_ok = bool(res and res.get('ok'))
    kakao_today = None
    if inbox_ok:
        rr = res.get('res') or []
        for m, r in zip(msgs, rr + [None] * len(msgs)):
            if r: m['id'] = r.get('id', ''); m['fresh'] = bool(r.get('fresh')); m['was'] = r.get('k', 0)
        kakao_today = res.get('kakao_today')
        print(f"알림함 200 · 받음 {res.get('got')} · 새 글 {res.get('added')} · 오늘 카톡 {kakao_today}")
    else:
        print('알림함에 넣지 못함' + (f"({res.get('status')})" if res else '(붙지 못함)'))

    # 2) 카카오톡(대상인 글만)
    rc = 0; marks = []
    todo = []
    for m in msgs:
        if not m['want']: continue
        if inbox_ok and m.get('fresh') is False and m.get('was') == 1:   # 같은 글이 오늘 이미 카카오톡으로 나감(앞 실행이 보내다 만 글은 다시 보냄)
            m['k'] = 1; print('카톡 건너뜀(이미 보낸 같은 글):', m['text'][:50]); continue
        todo.append(m)
    if todo and isinstance(kakao_today, int):
        room = max(0, KAKAO_DAY_MAX - kakao_today)
        for m in todo[room:]: m['k'] = 3; print(f'카톡 건너뜀(하루 {KAKAO_DAY_MAX}통 한도):', m['text'][:50])
        todo = todo[:room]
    if todo and test:
        for m in todo: print('카톡 보낼 글(시험이라 보내지 않음):', m['text'][:70])
        todo = []
    if todo:
        # 카카오 쪽에서 예외가 나도(응답 시간 초과 등) 아래 3)의 표시는 꼭 적는다 — '카톡 실패'(k 2)로 남은 글은 다시 보내기(inbox-tool retry, 매시)가 보낸다
        try: token, trc = kakao_token()
        except requests.exceptions.RequestException as e: print('카카오 토큰 받기 중 끊김:', type(e).__name__); token, trc = None, 2
        if token is None:
            if trc: rc = trc
            for m in todo: m['k'] = 2 if trc else 0
            if trc: print('카카오톡으로 보내지 못함 — 알림함에는 「카톡 실패」로 남고, 다시 보내기(매시)가 보냅니다' if inbox_ok else '카카오톡으로 보내지 못함')
        else:
            stop = False
            for m in todo:
                if stop: m['k'] = 2; continue
                try: r = kakao_text(token, m['text'], link, a.button)
                except requests.exceptions.RequestException as e: print('카카오톡 보내는 중 끊김:', type(e).__name__); r = None
                if r is None: stop = True; m['k'] = 2; rc = rc or 3
                elif r: m['k'] = 1
                else: m['k'] = 2; rc = rc or 3

    # 3) 카카오톡 결과를 알림함에 적는다(알림 창의 '카톡' 표시). 처음에 넣지 못했으면 결과와 함께 한 번 더 넣어 본다.
    if not test:
        if inbox_ok:
            marks = [{'id': m['id'], 'k': m['k']} for m in msgs if m['id'] and m['k']]
            if marks:
                r2 = inbox_post({'mark': marks})
                print('알림함 표시', '됨' if r2 and r2.get('ok') else '안 됨(글은 들어가 있음)')
        elif inbox_key() and not (res and res.get('status') in (400, 403, 405, 413, 429)):
            for it, m in zip(items, msgs): it['k'] = m['k']
            res = inbox_post({'items': items}); inbox_ok = bool(res and res.get('ok'))
            print('알림함 다시 넣기', '됨' if inbox_ok else '안 됨')
    if rc == 0 and not inbox_ok and inbox_key(): rc = 4
    return rc

if __name__ == '__main__': sys.exit(main())

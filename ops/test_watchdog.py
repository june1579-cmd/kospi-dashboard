# -*- coding: utf-8 -*-
"""ops/test_watchdog.py — 감시(watchdog.py) 알림 규칙 시험. 바깥(GitHub·관문·카카오)을 부르지 않고 저장소 파일도 고치지 않는다(임시 폴더에서 돈다). 몇 초.
사용: python3 ops/test_watchdog.py   → 끝 줄 '감시 알림 규칙 시험: 통과 N · 실패 0'

지키는 것 = 2026-12-24 사용자 지시(알림 정리): 카카오톡은 스스로 못 살린 수집 멈춤(!halt:stop) · 24시간 넘게 그대로인 문제(!halt:stuck) · 멈출 위험(!halt:risk) · 그 해결(!halt:ok)만, 나머지는 알림함에만.
watchdog.py 를 고친 뒤에는 꼭 돌린다. 실패하면 규칙이 바뀐 것이므로 시험이 아니라 코드를 다시 본다(기대값은 사용자가 규칙을 바꿀 때만 고친다).
새 확인 함수(check_…)는 저절로 '이상 없음'으로 바꿔 끼우므로 시험을 고치지 않아도 된다. 새 열쇠의 갈래를 지키고 싶으면 아래 exp 표에 한 줄 더한다.
"""
import contextlib, datetime as dt, importlib, io, json, os, sys, tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for k in ('KAKAO_REST_KEY', 'GITHUB_OUTPUT', 'WATCHDOG_DRY'): os.environ.pop(k, None)
sys.path.insert(0, REPO)
W = importlib.import_module('watchdog')
KST = W.KST
P = F = 0
def ok(c, msg, extra=''):
    global P, F
    if c: P += 1
    else: F += 1; print('✗', msg, extra)

# ── 1) 갈래 표(실제 목록 그대로) ────────────────────────────
real_runs, real_fresh = list(W.RUNS), list(W.FRESH)
keys = [c['key'] for c in real_runs + real_fresh]
ok(len(keys) == len(set(keys)), '열쇠가 겹치지 않음', [k for k in keys if keys.count(k) > 1])
ok(W.COL_RUNS <= {c['key'] for c in real_runs}, 'COL_RUNS 는 모두 RUNS 에 있는 열쇠', sorted(W.COL_RUNS - {c['key'] for c in real_runs}))
ok({'run:kis-token', 'run:inbox-tool', 'stale:kis-token', 'stale:kakao-token'} <= set(keys), '토큰·알림 경로 감시 줄이 있음')
exp = {'run:update': 'col', 'run:watch-rt': 'col', 'run:money-rt': 'col', 'run:night-rt': 'col', 'run:verdict': 'sys', 'run:paper': 'sys', 'run:ops-hub': 'sys', 'run:web-gate': 'sys',
       'run:kis-token': 'risk', 'run:inbox-tool': 'risk', 'stale:kis-token': 'risk', 'stale:kakao-token': 'risk', 'stale:kospi': 'col', 'stale:deriv-data': 'col', 'rt:down': 'col', 'rt:chan': 'col',
       'stale:rtrec': 'col', 'src:money-rt': 'col', 'src:ai': 'sys', 'src:fo': 'sys', 'stuck:reach': 'sys', 'wake:down': 'risk', 'clock:down': 'risk', 'rt:seg': 'sys', 'rt:night': 'col', 'mock:ws': 'risk', 'run:samsung-daily': 'col', 'cf:usage': 'risk', 'limit:repo': 'risk', 'expiry:kis-mock': 'risk'}
for k, v in exp.items(): ok(W.klass(k) == v, f'갈래 {k} = {v}', W.klass(k))
print('갈래별 수(RUNS + FRESH):', {c: sum(1 for k in keys if W.klass(k) == c) for c in ('col', 'risk', 'sys')})

# ── 2) main() 을 가짜 확인으로 ─────────────────────────────
SC = {}          # 열쇠 → 이번 실행에서 돌려줄 글(None = 정상, '__rerun__N', '__keep__')
def fake_run(c, st):
    v = SC.get(c['key'])
    if isinstance(v, str) and v.startswith('__rerun__'): st.setdefault(c['key'], {})['reruns'] = int(v[9:])
    return v, False
for _n in [n for n in dir(W) if n.startswith('check_') and callable(getattr(W, n))]: setattr(W, _n, lambda *a, **k: {})
W.gh = lambda *a, **k: (_ for _ in ()).throw(RuntimeError('시험에서는 GitHub 를 부르지 않음'))
IBX = {'items': None}; W.inbox_recent = lambda: IBX['items']      # 알림함(안전망) — None = 안 봄
W.check_run = fake_run
W.check_fresh = lambda c: SC.get(c['key'])
EXTRA_REPAIR = {}; EXTRA_NOTE = {}
W.check_content = lambda: {k: v for k, v in EXTRA_REPAIR.items()}
W.check_rt_seg = lambda *a, **k: {k: v for k, v in EXTRA_NOTE.items() if k == 'rt:seg'}
W.check_cf = lambda: {k: v for k, v in EXTRA_NOTE.items() if k == 'cf:usage'}
W.check_size = lambda: {k: v for k, v in EXTRA_NOTE.items() if k == 'limit:repo'}
W.check_expiry = lambda path='x': {k: v for k, v in EXTRA_NOTE.items() if k.startswith('expiry:')}
W.upgrade_requests = lambda: []
W.RUNS = [dict(key='run:watch-rt', wf='watch-rt.yml', br='main', label='관심 100칸 실시간', need=1, grace_h=0, rerun=False, repair=True),
          dict(key='run:verdict', wf='verdict.yml', br='main', label='통합 결론 계산', need=1, grace_h=0, rerun=True, repair=True),
          dict(key='run:theme-rt', wf='theme-rt.yml', br='main', label='테마 강세 실시간', need=1, grace_h=0, rerun=True, repair=True),
          dict(key='run:kis-token', wf='kis-token.yml', br='main', label='한국투자 토큰 보관함 갱신', need=1, grace_h=0, rerun=True, repair=True)]
W.FRESH = [dict(key='stale:deriv-data', br='x', path='x', label='선물·옵션 원자료', rule='age', max_h=128, repair=False)]
T0 = dt.datetime(2026, 12, 28, 10, 37, tzinfo=KST)

def run(hours):
    """T0 + hours 시각으로 main() 한 번. 돌려주는 값: (알림 통 목록[(종류 줄, 글)], 찍힌 글, GITHUB_OUTPUT 값)"""
    W.NOW = T0 + dt.timedelta(hours=hours)
    if os.path.exists('alerts/watchdog.txt'): os.unlink('alerts/watchdog.txt')
    outp = tempfile.NamedTemporaryFile('w', delete=False); outp.close(); os.environ['GITHUB_OUTPUT'] = outp.name
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): W.main()
    o = dict(l.split('=') for l in open(outp.name).read().split())
    blocks = []
    if os.path.exists('alerts/watchdog.txt'):
        for b in open('alerts/watchdog.txt', encoding='utf-8').read().split('====='):
            ls = b.strip().split('\n')
            if not ls or not ls[0]: continue
            blocks.append((ls[0], '\n'.join(ls[1:])) if ls[0].startswith('!') else ('', '\n'.join(ls)))
    return blocks, buf.getvalue(), o
def fresh_dir():
    d = tempfile.mkdtemp(); os.chdir(d); SC.clear(); EXTRA_REPAIR.clear(); EXTRA_NOTE.clear(); IBX['items'] = None; W.SEG_CLS['rt:seg'] = 'sys'; return d
st = lambda: json.load(open('state/watchdog.json', encoding='utf-8')) if os.path.exists('state/watchdog.json') else {}

# A) 수집 멈춤(다시 돌릴 수 없는 것): 바로 카카오톡 → 24시간마다 다시 → 풀리면 '해결'도 카카오톡
fresh_dir(); SC['run:watch-rt'] = '관심 100칸 실시간 실패(12/28 10:30) · 자동 재시도 안 함(시간대가 지남) · 실행 번호 1'
b, out, o = run(0)
ok(b == [('!halt:stop', '[수집 멈춤] 관심 100칸 실시간 실패(12/28 10:30) · 자동 재시도 안 함(시간대가 지남) · 실행 번호 1 · 수리 에이전트에 넘김')], 'A1 수집 멈춤 → !halt:stop', b)
ok(o == {'send': '1', 'changed': '1'} and st()['run:watch-rt'].get('kk') is True and '카카오톡 대상 1' in out, 'A1 출력·상태', str(o) + out)
ok(all(os.path.exists(x) for x in ('state/watchdog.json', 'state/watchdog_hist.json', 'state/repair_request.json', 'report/watchdog.md', 'alerts/watchdog.txt')) and len(json.load(open('state/watchdog_hist.json', encoding='utf-8'))['ev']['run:watch-rt']['t']) == 1, 'A1 첫 문제에서 상태·되풀이 기록·요청·알림 글이 모두 생김')
b, out, o = run(1); ok(b == [] and o['send'] == '0', 'A2 한 시간 뒤에는 다시 알리지 않음', b)
b, out, o = run(25); ok(len(b) == 1 and b[0][0] == '!halt:stop' and b[0][1].endswith('(25시간째 그대로)') and '수리 에이전트에 넘김' not in b[0][1], 'A3 24시간 넘으면 다시(카카오톡)', b)
b, out, o = run(50); ok(len(b) == 1 and b[0][1].endswith('(2일째 그대로)'), 'A4 다음 날도', b)
del SC['run:watch-rt']; b, out, o = run(51)
ok(b == [('!halt:ok', '[해결] 관심 100칸 실시간 — 정상으로 돌아옴(12/30 13:37 확인)')] and 'run:watch-rt' not in st(), 'A5 풀리면 해결(카카오톡)', b)
ok(json.load(open('state/repair_request.json'))['open'] == [], 'A5 수리 요청 닫힘')

# B) 수집이 아닌 문제: 처음엔 알림함만 → 24시간째 그대로면 '해결 못 함'(카카오톡) → 그 뒤 사흘마다 → 풀리면 해결
fresh_dir(); SC['run:verdict'] = '통합 결론 계산 실패(12/28 10:30, 재시도 2번 뒤에도) · 실행 번호 2'
b, out, o = run(0)
ok(b == [('', '[감시] 통합 결론 계산 실패(12/28 10:30, 재시도 2번 뒤에도) · 실행 번호 2 · 수리 에이전트에 넘김')] and not st()['run:verdict'].get('kk') and '카카오톡 대상 0' in out, 'B1 처음엔 알림함만', b)
ok(json.load(open('state/repair_request.json'))['open'][0]['key'] == 'run:verdict', 'B1 수리 요청은 전처럼 열림')
b, _, _ = run(12); ok(b == [], 'B2 24시간 전에는 조용')
b, _, _ = run(25); ok(len(b) == 1 and b[0][0] == '!halt:stuck' and b[0][1].startswith('[해결 못 함] 통합 결론 계산 실패') and b[0][1].endswith('(25시간째 그대로)') and st()['run:verdict']['kk'] is True, 'B3 24시간째 → 해결 못 함(카카오톡)', b)
b, _, _ = run(50); ok(b == [], 'B4 그 뒤로는 사흘 간격(이틀째엔 조용)', b)
b, _, _ = run(98); ok(len(b) == 1 and b[0][0] == '!halt:stuck' and b[0][1].endswith('(4일째 그대로)'), 'B5 사흘 뒤 다시', b)
SC.clear(); b, _, _ = run(99); ok(b == [('!halt:ok', '[해결] 통합 결론 계산 — 정상으로 돌아옴(01/01 13:37 확인)')], 'B6 카카오톡이 나갔던 문제는 해결도 카카오톡', b)
# B') 24시간 안에 풀리면 해결도 알림함만
fresh_dir(); SC['run:verdict'] = '통합 결론 계산 실패'
run(0); SC.clear(); b, out, _ = run(3)
ok(b == [('', '[감시 해결] 통합 결론 계산 — 정상으로 돌아옴(12/28 13:37 확인)')] and '카카오톡 대상 0' in out, "B' 알림함에만 있던 문제는 해결도 알림함만", b)

# C) 멈출 위험: 바로 카카오톡 → 사흘마다 → 풀리면 해결
fresh_dir(); EXTRA_NOTE['cf:usage'] = ('Cloudflare 하루 요청 수', 'Cloudflare 요청 하루 83,000 — 한도 10만의 83%')
b, _, _ = run(0); ok(b == [('!halt:risk', '[멈출 위험] Cloudflare 요청 하루 83,000 — 한도 10만의 83%')], 'C1 한도 접근 → !halt:risk(수리 넘김 글 없음)', b)
b, _, _ = run(25); ok(b == [], 'C2 다음 날은 조용(사흘 간격)', b)
b, _, _ = run(73); ok(len(b) == 1 and b[0][0] == '!halt:risk' and b[0][1].endswith('(3일째 그대로)'), 'C3 사흘 뒤 다시', b)
EXTRA_NOTE['cf:usage'] = ('Cloudflare 하루 요청 수', None); b, _, _ = run(74); ok(b == [('!halt:ok', '[해결] Cloudflare 하루 요청 수 — 정상으로 돌아옴(12/31 12:37 확인)')], 'C4 풀림', b)
# 토큰 갱신 실패(다시 돌릴 수 있는 것): 다시 돌리는 동안은 알림함만 → 그래도 실패면 멈출 위험
fresh_dir(); SC['run:kis-token'] = '__rerun__1'
b, _, _ = run(0); ok(b == [('', '[자동 복구] 한국투자 토큰 보관함 갱신 — 실패해서 실패한 작업만 다시 돌림(1번째)')], 'C5 다시 돌림은 알림함만', b)
SC['run:kis-token'] = '한국투자 토큰 보관함 갱신 실패(12/28 11:30, 재시도 2번 뒤에도) · 실행 번호 3'
b, _, _ = run(1); ok(len(b) == 1 and b[0][0] == '!halt:risk' and b[0][1].startswith('[멈출 위험] 한국투자 토큰 보관함 갱신 실패') and b[0][1].endswith('· 수리 에이전트에 넘김'), 'C6 다시 돌려도 실패 → 멈출 위험', b)
# 만료일 · 저장소 크기
fresh_dir(); EXTRA_NOTE['expiry:kis-mock'] = ('한국투자 모의 키 만료', '한국투자 모의 키 만료 9일 전(01/06)'); EXTRA_NOTE['limit:repo'] = ('저장소 크기', '저장소 크기 1,850MB — 2GB 선의 90%')
b, _, _ = run(0); ok([x[0] for x in b] == ['!halt:risk', '!halt:risk'], 'C7 만료일·저장소 크기 → 멈출 위험', b)

# D) 자동 복구: 다시 돌림 → 정상. 모두 알림함만
fresh_dir(); SC['run:theme-rt'] = '__rerun__1'
b, out, o = run(0); ok(b == [('', '[자동 복구] 테마 강세 실시간 — 실패해서 실패한 작업만 다시 돌림(1번째)')] and o['send'] == '1' and '카카오톡 대상 0' in out, 'D1 다시 돌림 → 알림함만', b)
SC.clear(); b, _, _ = run(1); ok(b == [('', '[자동 복구] 테마 강세 실시간 — 다시 돌린 뒤 정상(12/28 11:37 확인)')] and 'run:theme-rt' not in st(), 'D2 다시 돌린 뒤 정상 → 알림함만', b)
# 다시 돌려도 안 되면 수집 멈춤
fresh_dir(); SC['run:theme-rt'] = '__rerun__1'; run(0); SC['run:theme-rt'] = '__rerun__2'; run(1)
SC['run:theme-rt'] = '테마 강세 실시간 실패(12/28 12:30, 재시도 2번 뒤에도) · 실행 번호 4'; b, _, _ = run(2)
ok(len(b) == 1 and b[0][0] == '!halt:stop' and '재시도 2번 뒤에도' in b[0][1], 'D3 스스로 못 살리면 수집 멈춤(카카오톡)', b)

# E) 같은 실패가 되풀이됨: 24시간 안에 3번 넘게(4번째) 끊기면 멈출 위험 — 살렸더라도
fresh_dir(); seen = []
for i, h in enumerate((0, 2, 5, 9, 11)):
    SC['run:theme-rt'] = '__rerun__1'; b1, _, _ = run(h); SC.clear(); b2, _, _ = run(h + 1); seen.append([x for x in b1 + b2 if x[0]])
ok(seen[0] == [] and seen[1] == [] and seen[2] == [], 'E1 세 번까지는 알림함만', seen[:3])
ok(seen[3] == [('!halt:risk', '[멈출 위험] 테마 강세 실시간 — 24시간 안에 4번 끊김. 그때마다 다시 살렸지만 되풀이되고 있어 멈출 수 있습니다')], 'E2 네 번째에 멈출 위험', seen[3])
ok(seen[4] == [], 'E3 같은 날 다섯 번째는 다시 알리지 않음', seen[4])
h = json.load(open('state/watchdog_hist.json', encoding='utf-8'))
ok(len(h['ev']['run:theme-rt']['t']) == 5 and 'run:theme-rt' in h['rep'], 'E4 되풀이 기록 파일', str(h)[:200])
SC['run:theme-rt'] = '__rerun__1'; b, _, _ = run(40); ok([x for x in b if x[0]] == [], 'E5 하루 넘게 지나 한 번은 조용(24시간 안 2번)', b)
SC.clear(); b, out, o = run(100); h = json.load(open('state/watchdog_hist.json', encoding='utf-8'))
ok(h['ev'] == {} and h['rep'] == {} and o['changed'] == '1', 'E6 48시간 지난 기록은 지움', str(h))
b, out, o = run(101); ok(o['changed'] == '1' or o['changed'] == '0', 'E7 실행됨')

# F) 여러 통: 카카오톡 대상이 앞 · 12통까지 · 긴 글 600자
fresh_dir(); SC['run:verdict'] = '통합 결론 계산 실패'; SC['run:watch-rt'] = '관심 100칸 실시간 실패 ' + '가' * 800; SC['stale:deriv-data'] = '선물·옵션 원자료 멈춤(마지막 갱신 12/22 19:20, 135시간 전)'
EXTRA_NOTE['cf:usage'] = ('Cloudflare 하루 요청 수', 'Cloudflare 요청 하루 90,000')
b, out, _ = run(0)
ok([x[0] for x in b] == ['!halt:stop', '!halt:stop', '!halt:risk', ''], 'F1 카카오톡 대상이 앞(목록 순서는 그대로)', [x[0] for x in b])
ok(len(b[0][1]) == 600 and b[0][1].endswith('…') and '수리 에이전트에 넘김' not in b[1][1] and b[1][1].startswith('[수집 멈춤] 선물·옵션 원자료 멈춤'), 'F2 긴 글 600자 · 수리 요청 없는 것은 넘김 글 없음', (len(b[0][1]), b[1][1]))
ok('알림 4통(카카오톡 대상 3)' in out, 'F3 요약 줄', out[-200:])
ok([r['key'] for r in json.load(open('state/repair_request.json'))['open']] == ['run:verdict', 'run:watch-rt'], 'F4 수리 요청은 repair 인 것만(전과 같음)')
md = open('report/watchdog.md', encoding='utf-8').read(); ok(md.count('- 열림') == 4 and '_hist' not in md, 'F5 감시 상태 글(전과 같은 꼴)', md)

# G) __keep__ 은 그대로 둠
fresh_dir(); SC['run:watch-rt'] = '관심 100칸 실시간 실패'; run(0); SC['run:watch-rt'] = '__keep__'; b, _, o = run(2)
ok(b == [] and st()['run:watch-rt']['open'] is True, 'G1 판단 미룸(__keep__)은 열린 채로 조용')

# H) 미국 실시간 토막 값 없음(rt:seg): 한 토막은 알림함만, 두 토막 내리(수집)면 24시간을 기다리지 않고 바로 카카오톡
fresh_dir(); EXTRA_NOTE['rt:seg'] = ('미국 실시간 토막 값 없음', '미국 시세 토막: 거절 90%'); b, _, _ = run(0); ok([x[0] for x in b] == [''], 'I1 한 토막 → 알림함만', b)
W.SEG_CLS['rt:seg'] = 'col'; b, _, _ = run(4); ok([x[0] for x in b] == ['!halt:stop'], 'I2 두 토막 내리 → 바로 수집 멈춤', b)
b, _, _ = run(5); ok(b == [], 'I3 그다음 시간에는 조용', b)

# J) 안전망: 카카오톡으로 알린 문제의 글이 알림함에 없으면(알림 작업이 못 돎) 한 번만 다시 알린다
item = lambda text: {'src': 'watchdog', 'kind': 'halt', 'sub': 'stop', 'text': text, 'k': 1, 't': int(T0.timestamp() * 1000)}
fresh_dir(); SC['run:watch-rt'] = '관심 100칸 실시간 — 값이 12분째 그대로'; b, _, _ = run(0); IBX['items'] = [item(b[0][1])]
SC['run:watch-rt'] = '관심 100칸 실시간 — 값이 72분째 그대로'; b, _, _ = run(1); ok(b == [], 'J1 알림함에 있으면 조용(글의 숫자가 바뀌어도)', b)
fresh_dir(); SC['run:watch-rt'] = '관심 100칸 실시간 실패'; run(0); IBX['items'] = []; b, _, _ = run(1); ok([x[0] for x in b] == ['!halt:stop'], 'J2 알림함에 없으면 한 번 다시', b)
b, _, _ = run(2); ok(b == [], 'J3 되풀이하지 않음', b)
fresh_dir(); SC['run:watch-rt'] = '관심 100칸 실시간 실패'; run(0); b, _, _ = run(1); ok(b == [], 'J4 알림함을 못 보면(열쇠 없음 등) 다시 알리지 않음', b)

# ── 3) 저장소 크기·만료일 확인 함수(진짜) ───────────────────
W2 = importlib.reload(W)
W2.NOW = dt.datetime(2026, 12, 28, 10, 37, tzinfo=KST)
W2.gh = lambda *a, **k: {'size': 1_242_934}
ok(W2.check_size() == {'limit:repo': ('저장소 크기', None)}, 'H1 1.2GB 는 조용')
W2.gh = lambda *a, **k: {'size': 1_900_000}
r = W2.check_size()['limit:repo'][1]; ok(r.startswith('저장소 크기 1,855MB — 2GB 선의 91%'), 'H2 1.8GB 넘으면 알림', r)
d = tempfile.mkdtemp(); pth = os.path.join(d, 'e.json')
json.dump({'items': [{'key': 'a', 'name': '모의 키', 'expires': '2027-01-20'}, {'key': 'b', 'name': '실전 키', 'expires': '2027-01-06', 'note': '다시 받아야 함'}, {'key': 'c', 'name': '깨우기 토큰', 'expires': '2026-12-28'},
                     {'key': 'd', 'name': '배포 토큰', 'expires': '2026-12-25'}, {'key': 'e', 'name': '빈 날짜', 'expires': ''}, {'key': 'f', 'name': '이상한 날짜', 'expires': '내년'}]}, open(pth, 'w'))
e = W2.check_expiry(pth)
ok(e['expiry:a'] == ('모의 키 만료', None) and e['expiry:b'][1] == '실전 키 만료 9일 전(01/06) · 다시 받아야 함' and e['expiry:c'][1] == '깨우기 토큰 만료 0일 전(12/28)' and e['expiry:d'][1] == '배포 토큰 만료일(12/25)이 3일 지남' and 'expiry:e' not in e and 'expiry:f' not in e, 'H3 만료일(14일 안·지남·빈 날짜)', str(e))
ok(W2.check_expiry(os.path.join(d, 'none.json')) == {}, 'H4 파일이 없으면 볼 것 없음')
ok(W2.how_long('2026-12-27 10:37') == '24시간' and W2.how_long('2026-12-25 10:37') == '3일' and W2.how_long('이상') == '24시간', 'H5 기간 글')

# K) 06:50판 멈춤을 07:30 뒤 감시에서 봄 — 2026-12-29 업그레이드 요청 U-1229-1(rule='trading_by'). 휴장일 판단은 진짜 pkg/holidays_kr.json
os.chdir(REPO)
rc = [c for c in W2.FRESH if c['key'] == 'stale:reach'][0]
ok(rc['rule'] == 'trading_by' and rc['by'] == '07:30' and rc['repair'] is True, 'K0 stale:reach = trading_by 07:30', str(rc))
ok(all(c['rule'] == 'trading_am' for c in W2.FRESH if c['key'] in ('stale:kospi', 'stale:reach-am')), 'K0 stale:kospi·stale:reach-am 은 trading_am 그대로')
def fresh_at(now, last):
    W2.NOW = now; W2.gh = lambda *a, **k: [{'commit': {'committer': {'date': last}}}]
    return W2.check_fresh(rc)
r = fresh_at(dt.datetime(2026, 12, 28, 7, 37, tzinfo=KST), '2026-12-24T23:20:00Z'); ok(bool(r) and r.startswith('장중 도달 확률 06:50판 멈춤(마지막 갱신 12/25 08:20'), 'K1 12/28 07:37 · 마지막 12/25 → 멈춤', r)
ok(fresh_at(dt.datetime(2026, 12, 29, 7, 37, tzinfo=KST), '2026-12-28T21:32:00Z') is None, 'K2 12/29 07:37 · 마지막 06:32 → 정상')
ok(fresh_at(dt.datetime(2026, 12, 29, 7, 29, tzinfo=KST), '2026-12-28T07:20:00Z') is None, 'K3 12/29 07:29 · 아직 07:30 전 → 정상')
ok(fresh_at(dt.datetime(2026, 12, 31, 7, 37, tzinfo=KST), '2026-12-29T21:32:00Z') is None, 'K4 12/31(휴장) 07:37 → 정상')

# L) 야간선물 값 멈춤(rt:night) — 2026-12-29 사용자 승인 U-1227-6 ①·U-1227-11. 멈춤은 '봉 시각'이 아니라 중계 글의 '보낸 시각'으로 본다
K = lambda *x: dt.datetime(*x, tzinfo=KST)
def night(now, sent=None, on=True, other=0, read=True, bar='221400'):
    W2.NOW = now; W2.gh = lambda *a, **k: {'workflow_runs': [{'id': 1}] if on else []}; n = [0]
    def fetch(ch=''):
        n[0] += 1
        if not read: raise OSError('중계 응답 없음')
        if n[0] <= other or sent is None: return {'v': 1, 'ts': int(K(2026, 12, 29, 15, 45).timestamp() * 1000), 'asof': '2026-12-29 15:45:58'}      # 낮 글(지금판)
        return {'v': 1, 'ts': int(sent.timestamp() * 1000), 'night': True, 'px': {'G': {'p': 780.0, 'bar': bar}}}
    return W2.check_night(fetch, lambda s: None)['rt:night'][1]
ok(night(K(2026, 12, 29, 22, 37), K(2026, 12, 29, 22, 36, 50)) is None, 'L1 10초 전 글 → 정상')
ok(night(K(2026, 12, 25, 4, 59), K(2026, 12, 25, 4, 58, 50), bar='284100') is None, 'L2 12/24 밤 꼴 — 봉은 18분 묵었지만 보낸 시각은 새것(거래가 없던 때) → 알림 없음')
r = night(K(2026, 12, 29, 22, 37), K(2026, 12, 29, 22, 14)); ok(r == '야간선물 값이 23분째 멈춤(마지막 22:14) — 수집은 도는데 새 값이 안 나옴(한국투자 조회 문제일 수 있음) · 통합 결론의 밤 숫자가 멈춰 있습니다', 'L3 도는데 23분째 → 수집 멈춤', r)
ok(night(K(2026, 12, 29, 22, 37), K(2026, 12, 29, 22, 23)) is None, 'L4 14분이면 아직 정상')
ok(night(K(2026, 12, 29, 22, 37), K(2026, 12, 29, 22, 14), on=False) == '__keep__', 'L5 실행이 사라져 자동으로 다시 출발시키는 동안(30분 안)은 기다림')
r = night(K(2026, 12, 29, 22, 37), K(2026, 12, 29, 21, 50), on=False); ok(bool(r) and '47분째' in r and '도는 수집이 없고' in r, 'L6 실행이 없고 30분 넘음 → 알림', r)
r = night(K(2026, 12, 29, 18, 37)); ok(bool(r) and '37분째' in r and '오늘 밤 한 번도 안 옴' in r, 'L7 18:37 까지 야간 글이 없음(낮 글만 남아 있음) → 알림', r)
r = night(K(2026, 12, 29, 18, 37), K(2026, 12, 29, 5, 50)); ok(bool(r) and '한 번도 안 옴' in r, 'L8 지난 밤 글이 남아 있는 것은 오늘 것으로 치지 않음', r)
ok(night(K(2026, 12, 29, 18, 20), K(2026, 12, 29, 18, 19), other=2) is None, 'L9 다른 글이 두 번 끼어도 세 번째에 야간 글을 읽음')
ok(night(K(2026, 12, 29, 22, 37), read=False) == '__keep__', 'L10 중계를 못 읽으면 판단하지 않음')
ok(night(K(2026, 12, 29, 17, 37)) == '__keep__' and night(K(2026, 12, 30, 6, 37)) == '__keep__', 'L11 야간장 밖')
ok(bool(night(K(2026, 12, 31, 2, 37), K(2026, 12, 31, 2, 0))) and night(K(2026, 12, 31, 2, 37), K(2026, 12, 31, 2, 0)) != '__keep__', 'L12 12/30 밤(다음 날이 휴장)은 열리는 밤 → 봄')
ok(night(K(2026, 12, 31, 22, 37)) == '__keep__' and night(K(2027, 1, 1, 2, 37)) == '__keep__', 'L13 12/31(휴장일) 밤은 열리지 않음 → 안 봄')
ok(night(K(2027, 1, 2, 22, 37)) == '__keep__' and night(K(2027, 1, 4, 2, 37)) == '__keep__', 'L14 주말 밤 · 월요일 새벽은 안 봄')

# M) 모의 키 끊김(mock:ws) — 2026-12-29 사용자 승인 U-1224-7 (나). 한 번은 적어만 두고 다음 시간에도 그대로면 '멈출 위험'
def mock(now, seq, st, old=0, mode='day'):
    W2.NOW = now; it = iter(seq)
    def fetch(ch=''):
        x = next(it)
        if x is None: raise OSError('중계 응답 없음')
        return {'q': {'type': 'q', 'id': x[0], 'mode': mode, 'ts': int((now.timestamp() - old) * 1000), 'st': {'ws': {'on': x[1], 'msgs': x[2], 'why': ''}}}}
    return W2.check_mock(st, fetch, lambda s: None)['mock:ws'][1]
A_ = K(2026, 12, 29, 10, 37); s0 = {}
ok(mock(A_, [(1, True, 100), (1, True, 180)], s0) is None and s0 == {}, 'M1 붙어 있고 받은 글이 늘어남 → 정상')
ok(mock(A_, [(1, True, 100), (1, True, 100), (1, True, 260)], s0) is None, 'M2 글이 아직 안 바뀌었으면 한 번 더 봄')
ok(mock(A_, [(1, False, 100), (1, False, 100), (2, True, 5)], s0) is None, 'M3 다시 붙음(작업이 바뀜) → 정상')
ok(mock(A_, [(1, False, 0)] * 3, s0) == '__keep__' and s0['mock:ws']['open'] is False, 'M4 처음 안 붙음 → 적어만 둠(알림 없음)', str(s0))
ok(mock(A_ + dt.timedelta(minutes=20), [(1, False, 0)] * 3, s0) == '__keep__', 'M5 같은 시간에 감시가 또 불려도 아직 알리지 않음')
r = mock(A_ + dt.timedelta(hours=1), [(1, False, 0)] * 3, s0); ok(bool(r) and r.startswith('모의 키가 한 시간 넘게 안 붙음') and len('[멈출 위험] ' + r) <= 200, 'M6 다음 시간에도 그대로 → 알림(카카오톡 200자 안)', f'{len(r)}자 {r}')
s1 = {}; ok(mock(A_, [(1, True, 100)] * 3, s1) == '__keep__' and 'mock:ws' in s1, 'M7 붙었다고 나오는데 글이 하나도 안 늘어남(등록이 거절된 꼴)도 안 붙은 것으로 봄')
ok(mock(A_, [None, None, None], {}) == '__keep__' and mock(A_, [(1, False, 0)] * 3, {}, old=900) == '__keep__' and mock(A_, [(1, False, 0)] * 3, {}, mode='night') == '__keep__', 'M8 글을 못 읽음·15분 묵음·밤 글 → 판단하지 않음')
ok(mock(K(2026, 12, 31, 10, 37), [], {}) == '__keep__' and mock(K(2026, 12, 29, 8, 37), [], {}) == '__keep__' and mock(K(2027, 1, 4, 9, 37), [], {}) == '__keep__', 'M9 휴장일 · 장 전 · 늦은 개장일 장 전은 안 봄')
# main() 으로 이어서: 적어 둔 것은 풀리면 조용히 지워지고, 알림은 카카오톡 '멈출 위험' 한 통 → 풀리면 해결 한 통
W = importlib.reload(W)
for _n in [n for n in dir(W) if n.startswith('check_') and callable(getattr(W, n))]: setattr(W, _n, lambda *a, **k: {})
W.gh = lambda *a, **k: (_ for _ in ()).throw(RuntimeError('시험')); W.inbox_recent = lambda: None; W.upgrade_requests = lambda: []; W.evolve_requests = lambda: []; W.RUNS, W.FRESH = [], []
MK = {'v': None}
def fake_mock(st_, *a):
    if MK['v'] == 'first': st_['mock:ws'] = {'label': '모의 키 실시간', 'open': False, 'text': '한 번 안 붙음', 'since': f'{W.NOW:%Y-%m-%d %H:%M}'}; return {'mock:ws': ('모의 키 실시간', '__keep__')}
    return {'mock:ws': ('모의 키 실시간', MK['v'])}
W.check_mock = fake_mock; fresh_dir()
MK['v'] = 'first'; b, _, o = run(0); ok(b == [] and 'mock:ws' in st(), 'M10 처음 안 붙음: 알림 없음 · 상태에만', str(b))
MK['v'] = None; b, _, o = run(1); ok(b == [] and 'mock:ws' not in st(), 'M11 다음 시간에 붙음: 조용히 지워짐', str(b))
MK['v'] = 'first'; run(2); MK['v'] = '모의 키가 한 시간 넘게 안 붙음'; b, _, o = run(3); ok(len(b) == 1 and b[0][0] == '!halt:risk' and '수리 에이전트' not in b[0][1], 'M12 두 번째: 멈출 위험 한 통 · 수리 요청에는 넣지 않음', str(b))
ok(run(4)[0] == [], 'M13 다음 시간에는 다시 보내지 않음'); MK['v'] = None; b, _, o = run(5); ok(len(b) == 1 and b[0][0] == '!halt:ok', 'M14 풀리면 해결 한 통', str(b))

# N) 취소된 실행 가운데 시간 제한에 끊긴 것만 문제로 봄 — 2026-12-29 수리(run:paper-live 거짓 요청). 사람·다음 토막이 취소한 것은 작업 주석이 다르다
def cut(msgs, mins=120, fail=False):
    W2.NOW = K(2026, 12, 29, 15, 24); e = K(2026, 12, 29, 10, 52)
    def g(*a, **k):
        if 'annotations' in a[1]:
            if fail: raise RuntimeError('403')
            return [{'annotation_level': 'failure', 'message': m} for m in msgs]
        return {'jobs': [{'id': 1, 'conclusion': 'cancelled', 'steps': [{}], 'started_at': (e - dt.timedelta(minutes=mins)).isoformat(), 'completed_at': e.isoformat()}]}
    W2.gh = g; return W2.timed_out({'id': 9, 'conclusion': 'cancelled', 'updated_at': e.isoformat()})
END_ = 'The operation was canceled.'
ok(cut(['The job has exceeded the maximum execution time of 1h0m0s', END_]) is True, 'N1 시간 제한에 끊김 → 문제')
ok(cut(['The run was canceled by @june1579-cmd.', END_]) is False, 'N2 사람이 취소 → 문제 아님')
ok(cut(['The run was canceled by @github-actions[bot].', END_]) is False, 'N3 다음 토막이 넘겨받으며 취소 → 문제 아님')
with contextlib.redirect_stdout(io.StringIO()): r = cut([], fail=True)
ok(r is True and cut([]) is True, 'N4 주석을 못 읽거나 비어 있음 → 전처럼 문제로 봄(놓치지 않는 쪽)')
ok(cut(['The job has exceeded the maximum execution time of 20m0s'], mins=20) is False, 'N5 30분 안 → 전과 같음')

# O) 깨우기 장치(wake:down) — 2027-01-01 업그레이드 요청 U-0101-1. GitHub 이 묵은 실행 목록을 줘도 거짓 '멈춤'을 내지 않고, 진짜 멈춤은 전과 같은 글로 알린다
W3 = importlib.reload(W); os.chdir(tempfile.mkdtemp()); os.makedirs('ops/wake'); json.dump({'active': True, 'since': '2026-11-27 09:00'}, open('ops/wake/active.json', 'w'))
RUN_ID0 = os.environ.pop('GITHUB_RUN_ID', None)
OLD_, NEW_ = '2026-12-30T05:37:54Z', '2026-12-31T21:37:54Z'
wk = lambda c, ev='workflow_dispatch', n='watchdog · 깨우기': {'event': ev, 'display_title': n, 'created_at': c}
def wake(lists, me=None, run_id='9'):
    """lists = 목록을 받을 때마다 돌려줄 깨우기 시각, me = 이 실행 자신(None = 읽기 실패). 돌려주는 값: (글, 목록을 받은 수, 쉰 시간)"""
    W3.NOW = K(2027, 1, 1, 6, 38); n = [0]; zz = []; it = iter(lists)
    os.environ.pop('GITHUB_RUN_ID', None)
    if run_id: os.environ['GITHUB_RUN_ID'] = run_id
    def g(*a, **k):
        if a[1].endswith('/actions/runs/9'):
            if me is None: raise RuntimeError('HTTP 500')
            return me
        n[0] += 1; c = next(it); return {'workflow_runs': [wk(NEW_, n='watchdog')] + ([wk(c)] if c else [])}      # 손으로 돌린 실행(이름에 깨우기 없음)은 세지 않음
    W3.gh = g; real = W3.time.sleep; W3.time.sleep = zz.append
    try: r = W3.check_wake()['wake:down'][1]
    finally: W3.time.sleep = real
    return r, n[0], zz
DOWN_ = '정해진 시각 깨우기(Cloudflare Worker) 멈춤 — 마지막 깨우기 12/30 14:37 · 비밀값 WAKE_GITHUB_TOKEN(만료?)·Cloudflare 계정 확인 필요, 그동안은 GitHub 예비 예약만 돎'
sch = wk(NEW_, 'schedule', 'watchdog')
r = wake([OLD_] * 3, wk(NEW_)); ok(r == (None, 0, []), 'O1 자기 실행이 깨우기 + 옛 목록 → 정상(목록을 보지 않음)', str(r))
r = wake([OLD_, NEW_], sch); ok(r == (None, 2, [20]), 'O2 예약 실행 + 첫 목록만 옛것 → 정상', str(r))
r = wake([OLD_] * 3, sch); ok(r == (DOWN_, 3, [20, 20]), 'O3 예약 실행 + 세 번 모두 옛것 → 전과 같은 글로 알림', str(r))
r = wake([NEW_], None, run_id=None); r2 = wake([OLD_] * 3, None, run_id=None); ok(r == (None, 1, []) and r2[0] == DOWN_, 'O4 GITHUB_RUN_ID 없음 → 목록으로 판단', str((r, r2)))
r = wake([NEW_], None); ok(r == (None, 1, []), 'O5 자기 실행을 읽지 못함 → 목록으로 판단', str(r))
r = wake([None] * 3, sch); ok(bool(r[0]) and '깨운 기록 없음' in r[0], 'O6 깨운 기록이 하나도 없음 → 알림', str(r))
r = wake([OLD_] * 3, wk(OLD_)); ok(r[0] == DOWN_, 'O7 며칠 전 깨우기 실행을 손으로 다시 돌린 것은 살아 있다는 뜻이 아님', str(r))
os.environ.pop('GITHUB_RUN_ID', None)
if RUN_ID0: os.environ['GITHUB_RUN_ID'] = RUN_ID0

# P) 정시 시계(clock:down) — 2027-01-01 업그레이드 요청 U-0101-5. 묵은 목록이면 다시 받고, 세 번 모두 없을 때만 전과 같은 글로 알린다
def clock(lists, now=K(2027, 1, 4, 8, 38)):
    """lists = 목록을 받을 때마다 돌려줄 [(만든 시각 UTC, 실행 이름)]. 돌려주는 값: (글, 목록을 받은 수, 쉰 시간)"""
    W3.NOW = now; n = [0]; zz = []; it = iter(lists)
    def g(*a, **k): n[0] += 1; return {'workflow_runs': [{'created_at': c, 'display_title': m} for c, m in next(it)]}
    W3.gh = g; real, day = W3.time.sleep, W3.trading_day; W3.time.sleep = zz.append; W3.trading_day = lambda d: True
    try: r = W3.check_clock()['clock:down'][1]
    finally: W3.time.sleep = real; W3.trading_day = day
    return r, n[0], zz
CL_OLD = [('2026-12-30T03:02:10Z', '장중 수급 · 정시 시계 pm')]; CL_AM = [('2027-01-03T23:02:10Z', '장중 수급 · 정시 시계 am')] + CL_OLD; CL_PM = [('2027-01-04T03:02:10Z', '장중 수급 · 정시 시계 pm')] + CL_AM
CL_ = lambda at: f"정시 시계(Cloudflare Worker) 멈춤 — 오늘 {at} 에 불러야 할 장중 수급 수집이 없음 · 08:10~20:10 판의 정시 계산과 실시간 토막 지킴이가 함께 멈췄을 수 있음 · 비밀값 CF_GH_DISPATCH_TOKEN(만료?)·Cloudflare 확인 필요, 그동안은 GitHub 예비 예약만 돎"
r = clock([CL_OLD, CL_AM]); ok(r == (None, 2, [20]), 'P1 첫 목록만 옛것 → 정상', str(r))
r = clock([CL_OLD] * 3); ok(r == (CL_('08:02'), 3, [20, 20]), 'P2 세 번 모두 없음 → 전과 같은 글로 알림', str(r))
r = clock([CL_AM]); ok(r == (None, 1, []), 'P3 첫 목록이 정상 → 다시 받지 않음', str(r))
r = clock([CL_OLD, [('2027-01-03T23:20:00Z', '장중 수급')] + CL_OLD]); ok(r == ('__keep__', 2, [20]), 'P4 다시 받은 목록이 판단 미룸 → 앞 상태 그대로', str(r))
r = clock([CL_AM, CL_PM], K(2027, 1, 4, 12, 37)); r2 = clock([CL_AM] * 3, K(2027, 1, 4, 12, 37)); ok(r == (None, 2, [20]) and r2 == (CL_('12:02'), 3, [20, 20]), 'P5 오후 — 아침 것까지만 있는 목록이면 다시 받고, 끝까지 없으면 알림', str((r, r2)))
r = clock([], K(2027, 1, 4, 16, 37)); ok(r == ('__keep__', 0, []), 'P6 보는 시간대 밖 → 목록을 받지 않음', str(r))

print(f'감시 알림 규칙 시험: 통과 {P} · 실패 {F}')
sys.exit(1 if F else 0)

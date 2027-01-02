# -*- coding: utf-8 -*-
"""ops/evolve/test_evolve.py — 진화 장치 자체의 시험(2026-12-28 추가). 네트워크·비밀값 없이 임시 저장소 하나를 만들어 몇 초 안에 끝난다.

왜: 규칙은 지난 사건으로 시험하지만 규칙을 재는 코드(evolve.py · shape.py · runlog.py)를 재는 것은 없었다. 실제로 되풀이 집계가 14건으로 두 건 많게 적히고 있었다(12건이 맞음).
언제: ops/evolve/ 의 코드가 바뀔 때 ops-evolve 가 규칙 시험보다 먼저 돌린다. 하나라도 어긋나면 그 실행은 실패로 표시되고 규칙·결과를 새로 쓰지 않는다.
사용: python3 ops/evolve/test_evolve.py
"""
import datetime as dt, json, os, random, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evolve as E, runlog as RL, shape as S

KST = E.KST; BAD = []; N = [0]
def ok(name, got, want=True):
    N[0] += 1
    if got != want: BAD.append(name); print(f'  실패 {name}: {got!r} ≠ {want!r}')
T = lambda x: dt.datetime.strptime(x, '%Y-%m-%d %H:%M').replace(tzinfo=KST)

class Repo:
    """임시 git 저장소 — put(시각, {길: 글}) 마다 커밋 하나"""
    def __init__(s, d): s.d = d; s.g('init', '-q', '-b', 'main'); s.g('config', 'user.name', 't'); s.g('config', 'user.email', 't@t')
    def g(s, *a, env=None): return subprocess.run(['git', '-C', s.d, *a], capture_output=True, text=True, env=dict(os.environ, **(env or {})), check=True).stdout.strip()
    def put(s, at, files):
        for f, t in files.items(): p = os.path.join(s.d, f); os.makedirs(os.path.dirname(p) or s.d, exist_ok=True); open(p, 'w', encoding='utf-8').write(t)
        s.g('add', '-A'); x = f'{int(T(at).timestamp())} +0900'; s.g('commit', '-q', '--allow-empty', '-m', at, env={'GIT_AUTHOR_DATE': x, 'GIT_COMMITTER_DATE': x}); return s.g('rev-parse', 'HEAD')

health = lambda at, *k: json.dumps({'at': at, 'level': 'warn', 'issues': [{'key': x, 'status': '주의', 'name': x} for x in k]})


def t_measure(d):
    os.makedirs(os.path.join(d, E.D), exist_ok=True); I = [{'found': '2026-12-21 09:00', 'late_h': 2, 'again': a} for a in (None, '', '없음(처음)', '없음 — 처음', 'U-1126-2')]
    json.dump({'items': I}, open(os.path.join(d, E.D, 'incidents.json'), 'w')); m = E.measure(d, T('2026-12-28 12:00')); ok("되풀이: '없음(처음)'은 세지 않음", (m['again'], m['by_week'][0]['again']), (1, 1))

def t_persist(r):
    rule = {'id': 'health-stuck', 'kind': 'persist', 'file': 'report/health.json', 'hours': 24}; hit = lambda rev, now: [k for k, *_ in E.k_persist(E.Snap(r.d, rev, T(now)), rule)]
    put = lambda at, *k: r.put(at, {'report/health.json': health(at, *k)}); put('2026-12-25 20:26'); b = put('2026-12-25 22:26', 'krx')
    ok('금요일 밤 첫 표시 — 점검이 다시 돌지 않은 토요일에는 걸리지 않음(U-1227-3)', hit(b, '2026-12-26 23:00'), [])
    c = put('2026-12-28 08:25', 'krx'); ok('월요일 점검에도 남으면 걸림', hit(c, '2026-12-28 08:40'), ['krx'])
    x = put('2026-12-28 09:25'); ok('사라지면 풀림', hit(x, '2026-12-28 09:40'), [])

def t_known(d, r):
    q = lambda st, up: json.dump({'items': [{'id': 'U-1', 'status': st, 'updated': up}]}, open(os.path.join(d, 'ops', 'upgrade_queue.json'), 'w')); json.dump({'items': [{'id': 'a|f.csv', 'ref': 'U-1'}]}, open(os.path.join(d, E.D, 'known.json'), 'w'))
    rev = r.put('2026-12-28 10:00', {'f.csv': 'x\n1\n'}); s = E.Snap(r.d, rev, T('2026-12-28 12:00')); g = [{'id': 'a|f.csv', 'rule': 'a', 'say': ''}]
    q('needs_approval', ''); ok('대기열에 있으면 번호만', E.known(d, g, s), [{'known': 'U-1'}])
    q('done', '2026-12-28 11:00'); ok('고친 뒤 새 자료가 없으면 확인 대기', list(E.known(d, g, s)[0]), ['known', 'wait'])
    q('done', '2026-12-28 09:00'); ok('고친 뒤 나온 자료에서도 걸리면 다시 엶', list(E.known(d, g, s)[0]), ['reopen'])
    json.dump({'items': [{'id': 'U-1', 'status': 'done', 'updated': '2026-12-20 09:00'}, {'id': 'U-2', 'status': 'open', 'updated': ''}]}, open(os.path.join(d, 'ops', 'upgrade_queue.json'), 'w')); json.dump({'items': [{'id': 'a|f.csv', 'ref': 'U-1'}, {'id': 'a|f.csv', 'ref': 'U-2'}]}, open(os.path.join(d, E.D, 'known.json'), 'w'))
    ok('새 번호를 아래에 더하면 끝난 앞 번호가 아니라 새 번호로 봄', E.known(d, g, s), [{'known': 'U-2'}]); json.dump({'items': [{'id': 'a|f.csv', 'ref': 'U-1'}]}, open(os.path.join(d, E.D, 'known.json'), 'w'))
    q('done', '2026-12-28 11:00'); ok('실행 기록은 마지막으로 그런 때와 견줌', list(E.known(d, [dict(g[0], seen='2026-12-28 11:30')], s)[0]), ['reopen'])

def t_fix(r):
    a = r.put('2026-12-22 08:00', {'fx/a.json': '{"a": NaN}', 'fx/b.json': '{"b": NaN}'}); now = T('2026-12-29 09:00')
    R = [{'id': 'fx-a', 'kind': 'json', 'files': ['fx/a.json']}, {'id': 'fx-b', 'kind': 'json', 'files': ['fx/b.json']}]; old = {'id': '사건-fx', 'now': '2026-12-22 09:00', 'rev': a, 'want': ['fx-a'], 'from': 'U-0'}
    def go(cand): C = [dict(old), {'id': '딴 판', 'now': '2026-12-22 09:00', 'rev': a, 'want': ['fx-a', 'fx-b'], 'from': 'U-0'}]; c = dict(cand); log = E.gate(r.d, a, now, [dict(x) for x in R], C, [c], []); return c['status'], log[0]['do'], C
    new = dict(old, want=['fx-a', 'fx-b'], note='그때 함께 걸려 있던 것')
    st, do, C = go({'fix': True, 'cases': [new]}); ok('판 바로잡기: 빠졌던 규칙을 기대에 더함', (st, do, C[0], len(C)), ('passed', '판 바로잡음', new, 2))
    ok('판 바로잡기: 전에 걸려야 한다던 규칙은 못 뺌', go({'fix': True, 'cases': [dict(old, want=['fx-b'])]})[::2], ('failed', [old, {'id': '딴 판', 'now': '2026-12-22 09:00', 'rev': a, 'want': ['fx-a', 'fx-b'], 'from': 'U-0'}]))
    ok('판 바로잡기: 커밋·시각은 못 바꿈', go({'fix': True, 'cases': [dict(new, now='2026-12-23 09:00')]})[0], 'failed'); ok('판 바로잡기: 없는 판은 못 바로잡음', go({'fix': True, 'cases': [dict(new, id='사건-없음')]})[0], 'failed')
    ok('판 바로잡기: 지금 규칙으로 풀어 기대와 다르면 안 들어감', go({'fix': True, 'cases': [dict(new, want=['fx-a', 'fx-b', 'fx-c'])]})[0], 'failed')
    ok('같은 번호의 판을 fix 없이 내면 까닭을 적고 못 넣음(전에는 조용히 통과)', go({'cases': [new]})[:2], ('failed', '판 못 넣음')); ok('새 판은 전처럼 들어감', [len(go({'cases': [dict(new, id='사건-새')]})[2]), go({'cases': [dict(new, id='사건-새')]})[1]], [3, '판 넣음'])

def t_settle(r):
    csvt = lambda blanks: 'made,v\n' + ''.join(f"2026-12-2{i},{'' if i in blanks else i}\n" for i in range(1, 8)); H = {'items': [], 'closed': []}
    a = r.put('2026-12-22 08:00', {'log.csv': csvt({1, 2, 3, 4, 5, 6, 7})}); b = r.put('2026-12-27 08:00', {'log.csv': csvt({7}), 'many/a.json': '{"a": NaN}', 'many/b.json': '{"b": 1}'})
    R = [{'id': 'blank-log', 'kind': 'blank', 'file': 'log.csv', 'date': 'made', 'cols': ['v'], 'days': 9}, {'id': 'json-many', 'kind': 'json', 'files': ['many/*.json']}, {'id': 'missing', 'kind': 'slots', 'dir': 'none'}]
    C = [{'id': '사건', 'now': '2026-12-22 09:00', 'rev': a, 'want': ['blank-log'], 'from': 'U-0'}]; H['items'] = [{'id': 'blank-log|log.csv', 'rule': 'blank-log', 'since': '2026-12-27 09:00', 'rev': b}, {'id': 'json-many|many/a.json', 'rule': 'json-many', 'since': '2026-12-27 09:00', 'rev': b}]
    f = lambda i, at='2026-12-27': {'rule': i.split('|')[0], 'id': i, 'at': at, 'verdict': '거짓', 'by': '시험'}; done = {}; fb = [f('blank-log|log.csv'), f('json-many|many/a.json')]
    s = E.Snap(r.d, b, T('2026-12-27 09:00')); ok('맞추기 전에는 둘 다 걸림', sorted(x['rule'] for x in E.run(s, R)), ['blank-log', 'json-many'])
    log = E.settle(r.d, T('2026-12-27 10:00'), R, C, fb, H, done); ok('빈칸 규칙은 기준을 한 칸 풀고, 여러 파일을 보는 규칙은 그 파일만 쉼', [x['do'] for x in log], ['기준 맞춤', '대상 쉼'])
    ok('적게 푼 것부터 — 두 줄 넘게 비어야 걸림', R[0].get('min'), 2); ok('맞춘 뒤 그때 그 판에서 걸리지 않음', E.run(E.Snap(r.d, b, T('2026-12-27 09:00')), R), [])
    ok('제 사건은 그대로 잡음', E.replay(r.d, [R[0]], C[:1])[0]['miss'], []); ok("그 판이 '헛걸림' 판으로 남음", [c['id'] for c in C[1:]], ['헛걸림-blank-log-12-27-0900', '헛걸림-json-many-12-27-0900'][:1] if len(C) == 2 else None)
    ok('같은 거짓은 한 번만 맞춤', E.settle(r.d, T('2026-12-27 11:00'), R, C, fb, H, done), [])
    amb = [{'rule': 'json-many', 'at': '2026-12-27', 'verdict': '거짓', 'by': '시험'}]; ok('id 없이 적힌 거짓은 걸린 것이 여럿이면 짐작하지 않음', E.settle(r.d, T('2026-12-27 12:00'), R, C, amb, {'items': H['items'] + [dict(H['items'][1], id='json-many|many/b.json')]}, {})[0]['do'], '기준 못 맞춤')
    fb.append(f('json-many|many/a.json', '2027-01-30')); H['items'][1]['since'] = '2027-01-30 09:00'; E.settle(r.d, T('2027-01-30 10:00'), R, C, fb, H, done); ok('되풀이되면 곱절로 쉼', R[1]['ease'][0]['until'], '2027-03-27')
    n = len(R); E.gate(r.d, b, T('2026-12-28 10:00'), R, [], [], [f('json-many|many/a.json'), f('json-many|many/a.json', '2027-01-30')], done); ok('맞춘 거짓으로는 규칙을 빼지 않음', len(R), n)
    E.gate(r.d, b, T('2026-12-28 10:00'), R, [], [], [f('missing|x', '2026-12-27'), f('missing|x', '2026-12-28')], done); ok('못 맞춘 거짓이 두 번 쌓이면 규칙을 뺌', [x['id'] for x in R], ['blank-log', 'json-many'])

def t_runs():
    at = lambda x: int(T(x).timestamp()); W = {'a.yml': "on:\n  schedule:\n    - cron: '17 12 * * 1-5'\njobs:\n  x:\n    timeout-minutes: 45\n", 'drop.yml': 'concurrency:\n  cancel-in-progress: true\njobs:\n  x:\n    timeout-minutes: 45\n', 'b.yml': 'jobs:\n  x:\n    timeout-minutes: 20\n'}
    class Now: refs = {}; now = T('2026-12-23 08:00'); text = staticmethod(lambda p: W.get(p.split('/')[-1]))
    def find(what, rows): Now.runs = rows; return [k for k, *_ in RL.find(Now, {'what': what})]
    far = [1, 'z.yml', 's', 'R', at('2026-12-22 06:10'), 5, 0, 1]
    ok('시간 제한에 걸림', find('limit', [[2, 'a.yml', 'x', 'D', at('2026-12-22 21:17'), 45 * 60 + 20, 1, 1]]), ['a.yml']); ok('겹치면 취소하도록 만든 작업은 보지 않음', find('limit', [[2, 'drop.yml', 'x', 'D', at('2026-12-22 21:17'), 2720, 1, 1]]), [])
    ok('손으로 멈춘 것은 시간 제한이 아님', find('limit', [[2, 'a.yml', 'x', 'D', at('2026-12-22 21:17'), 900, 1, 1]]), [])
    ok('취소 뒤에도 끝까지 돎', find('after', [[2, 'b.yml', 'x', 'S', at('2026-12-22 21:17'), 700, 0, 1, [['success', 640]]]]), ['b.yml']); ok('작업도 취소됐으면 아님', find('after', [[2, 'b.yml', 'x', 'S', at('2026-12-22 21:17'), 700, 0, 1, [['cancelled', 640]]]]), [])
    wake = [3, 'a.yml', 's', 'D', at('2026-12-22 21:17'), 200, 1, 1]; late = [4, 'a.yml', 's', 'S', at('2026-12-23 03:40'), 150, 0, 1]
    ok('깨우기가 돌린 칸을 늦은 예약이 또 돎', find('twice', [far, wake, late]), ['a.yml']); ok('깨우기가 놓친 칸이면 예비가 일한 것', find('twice', [far, late]), []); ok('바로 스스로 멈춘 예약은 아님', find('twice', [far, wake, late[:2] + ['x', 'S', late[4], 30, 0, 1]]), [])
    class Hub: runs = refs = None; now = T('2026-12-23 08:00'); git = staticmethod(lambda *a: json.dumps({'gen_ts': at(Hub.gen) * 1000, 'rows': [far]}) if Hub.gen else None)
    Hub.gen = '2026-12-23 07:50'; ok('새 실행 목록은 봄', RL.rows(Hub), [far]); Hub.gen = '2026-12-23 04:00'; ok('묵은 실행 목록은 보지 않음(몇 시간 전 것인지는 앎)', (RL.rows(Hub), RL.now_list(Hub)[0]), (None, 4.0)); Hub.gen = None; ok('못 읽으면 없음', (RL.rows(Hub), RL.now_list(Hub)), (None, (None, [])))
    f = lambda i, t, c, e='S': [i, 'b.yml', c, e, at(t), 60, 0, 1]
    ok('두 번 실패 뒤 성공', find('flaky', [f(1, '2026-12-22 10:00', 'f'), f(2, '2026-12-22 12:00', 'f'), f(3, '2026-12-22 14:00', 's')]), ['b.yml']); ok('마지막도 실패면 감시 몫', find('flaky', [f(1, '2026-12-22 10:00', 'f'), f(2, '2026-12-22 12:00', 'f')]), [])
    ok('올려서 돈 실패는 만드는 중인 것', find('flaky', [f(1, '2026-12-22 10:00', 'f', 'P'), f(2, '2026-12-22 12:00', 'f', 'P'), f(3, '2026-12-22 14:00', 's')]), [])

def t_shape():
    cal = S.Cal('{"holidays": ["2026-12-25"]}'); ok('휴장·주말은 뒤처짐으로 세지 않음', cal.lag(dt.date(2026, 12, 24).toordinal(), T('2026-12-28 08:00')), 0); ok('거래일은 밤 9시에 끝남', (cal.lag(dt.date(2026, 12, 24).toordinal(), T('2026-12-28 20:00')), cal.lag(dt.date(2026, 12, 24).toordinal(), T('2026-12-28 22:00'))), (0, 1))
    days = [d for d in (dt.date(2026, 11, 2) + dt.timedelta(days=i) for i in range(56)) if cal.open(d.toordinal())]; rnd = random.Random(3)
    base = [f'{dt.date(2026, 8, 3) + dt.timedelta(days=i)},{100 + rnd.random():.3f},{rnd.randint(50, 90)},메모{i}' for i in range(91)]; rows = lambda n: 'date,a,b,note\n' + '\n'.join(base + [f'{d},{100 + (i * 37 % 11) / 7:.3f},{50 + i * 13 % 40},메모x{i}' for i, d in enumerate(days[:n])]) + '\n'
    js = lambda n: json.dumps({'built': f'{days[n - 1]} 16:00', 'rows': list(range(20 + n)), 'ok': 30, 'errors': 5, 'note': '글'}, ensure_ascii=False); E.FEAT.clear(); H = []
    def snap(n, h, over=None):
        t = dt.datetime.combine(days[n - 1], dt.time(h, 40), KST); m = {}
        for f, x in {'d/a.csv': rows(n), 'd/b.json': js(n), **(over or {})}.items(): o = f'{f}{hash(x)}'; E.FEAT[o] = S.feat(f, x); m[f] = (f, o)
        H.append((t, m)); return t, m
    for n in range(12, 32): snap(n, 22);
    prof = E.learned(H, H[0][0], H[-1][0] + dt.timedelta(days=1), cal); now = H[-1][0]; look = lambda f, x: [w for w, _ in S.check(prof[f], S.feat(f, x), now, cal, S.P0)]
    ok('정상 판에서는 아무것도 걸리지 않음', look('d/a.csv', rows(31)) + look('d/b.json', js(31)), [])
    for f, x, styles in (('d/a.csv', rows(31), S.STYLES['c']), ('d/b.json', js(31), S.STYLES['j'])):
        for st in styles: z = S.plant(f, x, st, random.Random(5)); ok(f'심은 고장을 잡음: {f} {st}', bool(z) and bool(look(f, z)))
    one = S.plant('d/a.csv', rows(33), '끝줄 빈칸', random.Random(1)); snap(32, 22); snap(33, 22, {'d/a.csv': one}); snap(34, 22)
    P = lambda: E.learned(H, H[0][0], H[-1][0] + dt.timedelta(days=1), cal); miss = lambda q: sorted(set(prof['d/a.csv']['end']) - set(q['d/a.csv']['end'])); ok('한 번뿐인 빈칸은 새 정상으로 배우지 않음', miss(P()), [])
    for n in (36, 38): snap(n - 1, 22); snap(n, 22, {'d/a.csv': S.plant('d/a.csv', rows(n), '끝줄 빈칸', random.Random(1))})
    snap(39, 22); ok('세 번 따로 되풀이되면 원래 그런 자료로 배움', len(miss(P())), 1)
    ok('0 이 되면 좋은 수(errors)는 보지 않음', prof['d/b.json']['num'], ['ok'])

def t_order():
    """줄 순서가 시간이 아닌 표 · 0·1 표시 칸(2027-01-01 U-1231-2) — 실제로 났던 거짓 네 건과 같은 꼴"""
    cal = S.Cal('{"holidays": []}'); days = [d for d in (dt.date(2026, 11, 30) + dt.timedelta(days=i) for i in range(33)) if d.weekday() < 5]; E.FEAT.clear(); H = []
    rank = lambda d, *tail, at='': 'name,unit,prev,asof\n' + ''.join(f'입력{i},조원,{100 + i * 7 % 13},{d}{at and f" {at}:{i:02d}"}\n' for i in range(40)) + ''.join(x + '\n' for x in tail)      # 영향이 큰 순서 — 날짜는 모두 같음
    log = lambda n, zeros=0, same=0: 'date,v,late\n' + ''.join(f"{dt.date(2026, 8, 3) + dt.timedelta(days=i)},{7 if i >= n - same else 50 + i * 13 % 40},{0 if i >= n - zeros or i % 5 == 0 else 1}\n" for i in range(n))
    for j, d in enumerate(days[:20]):
        t = dt.datetime.combine(d, dt.time(22, 40), KST); m = {}
        for f, x in {'d/rank.csv': rank(d), 'd/tick.csv': rank(d, at='09:00'), 'd/log.csv': log(100 + j)}.items(): o = f'{f}{hash(x)}'; E.FEAT[o] = S.feat(f, x); m[f] = (f, o)
        H.append((t, m))
    prof = E.learned(H, H[0][0], H[-1][0] + dt.timedelta(days=1), cal); now = H[-1][0]; d = days[19]; look = lambda f, x: [w for w, _ in S.check(prof[f], S.feat(f, x), now, cal, S.P0)]
    ok('정상 판', look('d/rank.csv', rank(d)) + look('d/tick.csv', rank(d, at='09:00')) + look('d/log.csv', log(119)), [])
    ok('날짜가 모두 같은 표: 맨 끝 줄이 비거나 커도 걸리지 않음', look('d/rank.csv', rank(d, f'입력40,,4200,{d}')), [])
    ok('그 표도 끝 다섯 줄이 비거나 칸이 사라지면 걸림', [look('d/rank.csv', rank(d, *[f'입력{i},,101,{d}' for i in range(40, 45)])), look('d/rank.csv', rank(d).replace(',prev,', ',other,'))], [['빈칸'], ['칸 사라짐']])
    ok('시각까지 적힌 하루치 기록은 맨 끝 줄도 그대로 봄', look('d/tick.csv', rank(d, f'입력40,,4200,{d} 09:00:40', at='09:00')), ['빈칸', '자릿수'])
    ok('0·1 표시 칸은 0 이 이어져도 걸리지 않고, 값 칸이 멈추면 걸림', [look('d/log.csv', log(119, zeros=40)), look('d/log.csv', log(119, same=40))], [[], ['같은 값']])

def t_twin(r):
    """out/ 과 docs/data/ 의 사본은 한쪽이 쉬면 함께 쉼(U-1231-2)"""
    rev = r.put('2026-12-30 16:30', {f: 'date,v\n' + ''.join(f'2026-12-{i:02d},{i}\n' for i in range(1, 30)) for f in ('out/t.csv', 'docs/data/t.csv', 'out/only.csv')}); q = {'t': 'c', 'v': 30, 'd': 20, 'cols': ['date', 'gone', 'v'], 'n': 29, 'nmin': 29, 'rmin': 1, 'full': [], 'end': [], 'run': {}, 'mag': {}, 'dup': 0}
    E.FEAT.clear(); E.PROF.clear(); E.PROF.update({'from': '2026-12-01', 'learned': '2026-12-28 16:51', 'items': {f: q for f in ('out/t.csv', 'docs/data/t.csv', 'out/only.csv')}}); w = '칸 사라짐|'
    go = lambda *k: [x for x, *_ in E.k_shape(E.Snap(r.d, rev, T('2026-12-30 16:40')), {'ease': [{'k': x, 'from': '2026-12-30', 'until': '2027-01-27'} for x in k]})]
    ok('사본은 한 줄로 묶음', go(), [w + 'docs/data/t.csv', w + 'out/only.csv']); ok('한쪽을 쉬게 하면 사본이 이어서 걸리지 않음', go(w + 'docs/data/t.csv'), [w + 'out/only.csv'])
    ok('딴 까닭으로 쉬는 것은 상관없음', go('빈칸|docs/data/t.csv'), [w + 'docs/data/t.csv', w + 'out/only.csv']); E.PROF.clear(); E.FEAT.clear()

def t_loud():
    """매주 시험이 기준을 풀 때 세는 '거짓이 나온 자료' 수(2027-01-02)"""
    e = lambda k, until='2027-01-27': {'k': k, 'from': '2026-12-30', 'until': until}; n = lambda *k: {x: len(v) for x, v in E.loud([{'id': 'shape-all', 'kind': 'shape', 'ease': list(k)}, {'id': 'date-lag', 'kind': 'age', 'ease': [e('빈칸|z.csv')]}], '2027-01-02').items()}
    q = [e('빈칸|docs/data/q.csv'), e('빈칸|out/q.csv'), e('빈칸|a/log.csv'), e('자릿수|reach/out/t.csv')]; ok('out/ 과 docs/data/ 의 사본은 거짓 하나로 셈', n(*q), {'빈칸': 2, '자릿수': 1})
    ok('정말 세 번째 자료면 셋', n(*q, e('빈칸|b/log.csv'))['빈칸'], 3); ok('쉬는 때가 지난 것과 묶음 표시는 세지 않음', n(*q, e('빈칸|b/log.csv', '2027-01-01'), e('빈칸|x|여럿'))['빈칸'], 2)

def t_gate(r):
    rev = r.put('2026-12-28 09:00', {'x/a.csv': 'a\n1\n'}); E.PROF.clear(); c = lambda: [{'rule': {'id': 'shape-all', 'kind': 'shape', 'say': 's', 'from': 'U-0'}, 'cases': [{'id': '사건', 'now': '2026-12-28 09:00', 'rev': rev, 'from': 'U-0', 'want': ['shape-all']}]}]
    k = c(); R = []; E.gate(r.d, rev, T('2026-12-28 10:00'), R, [], k, []); ok('배운 것이 없으면 모양 규칙은 시험한 것으로 치지 않음', (k[0]['status'], R), ('failed', []))
    ok('배운 것이 사라지면 조용히 넘어가지 않고 규칙 오류로 남음', [x['id'] for x in E.run(E.Snap(r.d, rev, T('2026-12-28 10:00')), [{'id': 'shape-all', 'kind': 'shape'}])], ['shape-all|규칙 오류'])
    rules = [{'id': 'shape-all', 'kind': 'shape'}, {'id': 'date-lag', 'kind': 'age'}]; z = lambda kind, miss, false: {'id': 'x', 'kind': kind, 'miss': miss, 'false': false}
    ok('배운 모양이 바뀐 탓은 빨간 실행으로 치지 않음', E.red([z('정상', [], ['shape-all']), z('사건', ['shape-all'], [])], rules), []); ok('다른 규칙의 헛걸림·놓침은 빨간 실행', len(E.red([z('정상', [], ['date-lag']), z('사건', ['date-lag'], []), z('사건', [], ['date-lag'])], rules)), 2)

def t_due(d):
    p = os.path.join(d, E.D, 'out'); os.makedirs(p, exist_ok=True); w = lambda at: json.dump({'at': at}, open(os.path.join(p, 'plant.json'), 'w'))
    w('2026-12-28 17:00'); ok('주 가운데 손으로 돌렸어도 토요일에 함', E.due(d, T('2027-01-02 03:40')), True)
    w('2026-12-26 03:40'); ok('같은 토요일에는 다시 하지 않음', E.due(d, T('2026-12-26 04:40')), False); ok('다음 토요일 새벽에 함', E.due(d, T('2027-01-02 03:40')), True); ok('토요일 낮에는 하지 않음', E.due(d, T('2027-01-02 11:40')), False); ok('여드레 넘게 못 했으면 다른 날 새벽에도 함', E.due(d, T('2027-01-05 04:40')), True)


def main():
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        r = Repo(a); t_measure(b); t_persist(r); t_known(b, r); t_fix(r); t_settle(r); t_runs(); t_shape(); t_order(); t_twin(r); t_loud(); t_gate(r); t_due(b)
    print(f"[진화 장치 자체 시험] {N[0] - len(BAD)}/{N[0]} 맞음" + (f" · 어긋남: {', '.join(BAD)}" if BAD else '')); return 1 if BAD else 0

if __name__ == '__main__': sys.exit(main())

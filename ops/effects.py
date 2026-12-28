# -*- coding: utf-8 -*-
"""ops/effects.py — 개선 성적표: 예상한 효과가 실제로 났나(2026-12-28 사용자 승인 U-1228-6).

왜: 대기열 항목마다 기대 효과를 적고 정한 날에 확인도 하지만, 확인 장부에는 '미달'이 한 건도 없었다. 같은 까닭으로 다시 난 고장까지 세면 빗나간 고침이 여덟 건이었다(2026-12-28).
    확인한 사람(에이전트)의 말만으로는 어떤 개선이 잘 듣는지 배울 수 없어, 자료가 말하는 것을 함께 센다.
무엇을 하나
  ① 숫자로 자동 확인: ops/followups.json 의 줄에 metric 이 있으면 정한 날(due)이 지난 아침에 그 값을 직접 읽어 기대와 견준다(쓰는 법은 아래)
  ② 항목마다 결론 하나: 다시 남·효과 없음(사건 장부의 again, '… 효과 없음' 항목) > 자동 확인 > 확인 장부의 말. 나중에 다시 났으면 앞에 '맞음'이라고 적혔어도 빗나감이다
  ③ 묶음마다 빗나간 비율: 무엇을 고쳤나 · 종류와 위험 · 올린 곳. 전체보다 뚜렷이 높은 묶음(often)은 업그레이드 에이전트가 새 제안을 줄인다(UPGRADE_AGENT.md 5절)
  → docs/ops/data/effects.json (총괄 웹판 '판별 용도·성적' 칸의 '개선 성적표')

metric 쓰는 법 — 하나 또는 목록(모두 맞아야 맞음). op 는 <= >= == != < >  ·  목록·묶음에 닿으면 그 개수를 셈  ·  "none" 을 적으면 그 칸이 없을 때 그 값으로 봄(적지 않으면 확인 불가)
  {"file": "docs/samsung/data/verify.json", "path": "na", "op": "<=", "v": 0}                        JSON 의 값
  {"branch": "lab-data", "file": "rt_history.json", "path": "date=2026-12-28.feeds.night.session", "op": "==", "v": "2026-12-24"}   다른 가지 · 목록에서는 '칸=값' 으로 그 줄을 고름
  {"glob": "xray/results/fut/2026-12-31_*.md", "op": "==", "v": 0}                                    이름이 맞는 파일 수
  {"rule": "health-stuck", "op": "==", "v": 0}                                                       고친 뒤 진화 장치 규칙에 새로 걸린 수(거짓으로 판정된 것은 뺌). key 를 적으면 그 대상만, "verdict": "거짓" 을 적으면 고친 뒤 거짓으로 판정된 수
부르는 곳: 워크플로 ops-audit(매일 07:17) 의 한 단계. 실패해도 점검은 그대로 끝난다. 읽기만 하고 followups.json · 대기열은 고치지 않는다. 표준 라이브러리만, 비밀값·KRX·한국투자·알림 없음.
시험: python3 ops/effects.py --out /tmp/effects.json   ·   python3 ops/effects.py --test
"""
import argparse, fnmatch, json, math, operator, os, re, subprocess, sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from boards import NOW, ROOT, eff_checks, filer, jload, parse_t   # 같은 확인 장부를 두 곳에서 따로 읽지 않게 boards.py 의 것을 씀

OPS = {'<=': operator.le, '>=': operator.ge, '==': operator.eq, '!=': operator.ne, '<': operator.lt, '>': operator.gt}
TOPIC = (('깨우기·예약', r'깨우기|예약|cron|정시|늦게 온|두 번 돎|중복'), ('알림', r'카톡|카카오|알림'), ('감시 기준', r'감시|stale|거짓 경보|거짓 멈춤|점검 숫자|진화 장치'), ('올리기·저장', r'push|올리기|올리지|저장|커밋|충돌|가지'),
         ('자료 수집', r'수집|출처|403|야후|KRX|FRED|토큰|못 받|한국투자|조회'), ('계산·채점', r'채점|계산|식|확률|신호|예측|기준 종가'), ('화면', r'웹판|화면|칸|대시보드|판'))


# ── 숫자로 자동 확인 ───────────────────────────────────────────
_got = {}
def git(*a):
    r = subprocess.run(['git', '-C', ROOT, *a], capture_output=True, text=True, timeout=120)
    if r.returncode: raise LookupError((r.stderr or '').strip()[-80:] or 'git 실패')
    return r.stdout

def ref(b):
    """다른 가지. GitHub 에서만 새로 받음 — 내 컴퓨터의 긴 복제본에서 --depth 를 쓰면 main 의 역사까지 짧아짐"""
    if b not in _got:
        if os.environ.get('GITHUB_ACTIONS'): git('fetch', '-q', '--depth=1', 'origin', f'+{b}:refs/remotes/origin/{b}')
        _got[b] = f'origin/{b}'
    return _got[b]

def value(m, since):
    """metric 하나가 가리키는 지금 값. 읽을 수 없으면 LookupError(까닭)"""
    if m.get('rule'):
        F, V = jload('ops', 'evolve', 'out', 'found.json') or {}, (jload('ops', 'evolve', 'feedback.json') or {}).get('items', [])
        if m.get('verdict'): return sum(x.get('rule') == m['rule'] and x.get('verdict') == m['verdict'] and str(x.get('at')) > since[:10] for x in V)
        no = {x.get('id') for x in V if x.get('verdict') == '거짓'}
        return len({x['id'] for x in (F.get('items') or []) + (F.get('closed') or []) if x.get('rule') == m['rule'] and str(x.get('since')) >= since and x['id'] not in no and (not m.get('key') or m['key'] in x['id'])})
    b = m.get('branch')
    if m.get('glob'):
        L = git('-c', 'core.quotepath=off', 'ls-tree', '-r', '--name-only', ref(b) if b else 'HEAD').split('\n'); return sum(fnmatch.fnmatch(x, m['glob']) for x in L)
    if b: d = json.loads(git('show', f"{ref(b)}:{m['file']}"))
    else:
        d = jload(*m['file'].split('/'))
        if d is None: raise LookupError('파일을 읽을 수 없음 ' + m['file'])
    for a in (m.get('path') or '').split('.') if m.get('path') else ():
        try: d = next(x for x in d if str(x.get(a.split('=', 1)[0])) == a.split('=', 1)[1]) if isinstance(d, list) and '=' in a else d[int(a)] if isinstance(d, list) else d[a]
        except (KeyError, IndexError, ValueError, TypeError, AttributeError, StopIteration):
            if 'none' in m: return m['none']
            raise LookupError(f'칸이 없음 {a}')
    return len(d) if isinstance(d, (list, dict)) else d

def judge(ms, since):
    """(판정, 실제, 기대) — 하나라도 못 읽으면 확인 불가, 하나라도 어긋나면 미달"""
    ms = ms if isinstance(ms, list) else [ms]; res, act, want = [], [], []
    for m in ms:
        name = (m.get('path') or '').split('.')[-1] or m.get('glob') or m.get('rule') or m.get('file', '').split('/')[-1]; want.append(f"{name} {m.get('op')} {m.get('v')}")
        try: v = value(m, since); act.append(f'{name} {v}'); res.append(bool(OPS[m['op']](v, m['v'])))
        except (LookupError, KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError) as e: act.append(f'{name} 확인 불가({str(e)[:60]})'); res.append(None)
    return ('확인 불가' if None in res else '맞음' if all(res) else '미달'), ' · '.join(act), ' · '.join(want)

def auto(F, Q, old, today):
    """정한 날이 지난 metric 줄을 확인한다(그날 자료가 다 들어온 다음 날 아침). 한 번 나온 결과는 그대로 두고, 확인 불가만 나흘 동안 다시 본다"""
    out = {f"{x['id']}|{x['due']}": x for x in old}; up = {x['id']: str(x.get('updated') or x.get('created') or '')[:16] for x in Q}
    for f in F:
        k = f"{f.get('id')}|{f.get('due')}"
        if not f.get('metric') or not f.get('due') or f['due'] >= today: continue
        if k in out and (out[k]['verdict'] != '확인 불가' or (parse_t(today) - parse_t(f['due'])).days > 4): continue
        v, a, w = judge(f['metric'], up.get(f['id'], f['due'])); out[k] = dict(id=f['id'], due=f['due'], at=today, verdict=v, actual=a, want=w, what=str(f.get('what') or '')[:160], expect=str(f.get('expect') or '')[:160])
    return sorted(out.values(), key=lambda x: (x['due'], x['id']), reverse=True)


# ── 항목마다 결론 ──────────────────────────────────────────────
def topic(x): return next((k for k, r in TOPIC if re.search(r, str(x.get('title')))), '그 밖')

def missed(Q, I):
    """{번호: [왜 빗나갔다고 보나]} — 같은 까닭으로 다시 난 고장(사건 장부 again)과 '효과 없음·미달·되돌리기' 항목"""
    out = {}
    for i in I:
        a = str(i.get('again') or '')
        if a and not a.strip().startswith('없음'):
            for u in re.findall(r'U-\d{4}-\d+', a.split('(')[0] + ' ' + a if a.startswith('U-') else a): out.setdefault(u, []).append(('다시 남', str(i.get('id')), str(i.get('found'))[:10]))
    for x in Q:
        for u in re.findall(r'(U-\d{4}-\d+)\s*(?:효과 없음|효과 미달|되돌리기|안 들음)', str(x.get('title'))): out.setdefault(u, []).append(('효과 없음', x['id'], str(x.get('created'))[:10]))
    one = lambda v: {n: (k, n, d) for k, n, d in sorted(v, key=lambda z: z[0] == '다시 남')}      # 같은 항목이 두 갈래로 잡히면 '다시 남' 하나만
    return {u: sorted(one(v).values(), key=lambda z: (z[2], z[1])) for u, v in out.items()}

def told(v):
    """빗나감 까닭 한 줄 — '다시 남: U-1130-1(11/30) · U-1203-3(12/03)'"""
    return ' · '.join(f"{k}: " + ', '.join(f"{n}({d[5:].replace('-', '/')})" for x, n, d in v if x == k) for k in dict.fromkeys(x for x, *_ in v))

def low(k, n, z=1.64):
    """빗나간 비율의 낮은 쪽 끝(윌슨 90%) — 건수가 적으면 크게 낮아져 우연을 '자주'로 부르지 않게"""
    if not n: return 0.0
    p = k / n; return max(0.0, (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n))

def table(D, key, base):
    g = {}
    for x in D: g.setdefault(key(x), []).append(x['v'])
    rows = [dict(key=k, done=len(v), ok=v.count('맞음'), part=v.count('일부'), miss=v.count('빗나감'), rate=round(100 * v.count('빗나감') / len(v), 1), often=v.count('빗나감') >= 3 and low(v.count('빗나감'), len(v)) > base) for k, v in g.items()]
    return sorted(rows, key=lambda r: (-r['often'], -r['miss'], -r['done']))

def build(Q, F, I, old, today):
    bad, A = missed(Q, I), auto(F, Q, (old or {}).get('auto') or [], today); led = {}
    for (i, d), w in sorted(eff_checks(Q, F)[0].items(), key=lambda z: z[0][1]): led.setdefault(i, []).append((d, w))
    D, src = [], {str(x.get('id')) for x in F if not x.get('result')}
    for x in Q:
        if x.get('status') != 'done': continue
        i = x['id']; a = next((y for y in A if y['id'] == i and y['verdict'] != '확인 불가'), None); w = [b for _, b in led.get(i, []) if b in ('맞음', '일부', '미달')]
        v, why = ('빗나감', told(bad[i][:5])) if i in bad else ('빗나감', a['actual']) if a and a['verdict'] == '미달' else ('맞음', a['actual']) if a else \
                 ({'맞음': '맞음', '일부': '일부', '미달': '빗나감'}[w[-1]], f'확인 장부 {led[i][-1][0]}') if w else ('기다림', '확인할 날이 남음') if i in src else ('기록 없음', '')
        D.append(dict(id=i, title=str(x.get('title')), kind=x.get('kind'), risk=x.get('risk'), topic=topic(x), by=filer(x), at=str(x.get('updated') or '')[:16], expect=str(x.get('effect') or '')[:220], v=v, why=why, led='맞음' in w))
    c = Counter(x['v'] for x in D); base = c['빗나감'] / len(D) if D else 0; L = Counter(w for _, ws in led.items() for _, w in ws)
    groups = [dict(dim='무엇을 고쳤나', rows=table(D, lambda x: x['topic'], base)), dict(dim='종류 · 위험', rows=table(D, lambda x: f"{x['kind']} · {x['risk']}", 1)), dict(dim='올린 곳', rows=table(D, lambda x: x['by'], base))]
    # 종류끼리는 '자주'를 매기지 않음(base 1) — '다시 남'은 고장에만 적히는 기록이라 고장이 늘 높게 나옴
    row = dict(d=today, done=len(D), ok=c['맞음'], part=c['일부'], miss=c['빗나감'], auto=len(A))
    return dict(built=NOW.strftime('%Y-%m-%d %H:%M KST'), sum=dict(row, wait=c['기다림'], none=c['기록 없음'], rate=round(100 * base, 1), ledger={k: L.get(k, 0) for k in ('맞음', '일부', '미달', '확인 불가')}, said_ok=sum(x['v'] == '빗나감' and x['led'] for x in D)),
                often=[dict(dim=g['dim'], key=r['key'], done=r['done'], miss=r['miss'], rate=r['rate']) for g in groups for r in g['rows'] if r['often']], groups=groups,
                miss=[{k: x[k] for k in ('id', 'title', 'topic', 'risk', 'at', 'expect', 'why', 'led')} for x in sorted(D, key=lambda x: x['at'], reverse=True) if x['v'] == '빗나감'], auto=A[:60],
                history=([h for h in (old or {}).get('history', []) if h['d'] != today] + [row])[-180:],
                note="빗나감 = 같은 까닭으로 다시 났거나(사건 장부) '효과 없음' 항목이 생겼거나 정한 날의 숫자가 기대에 못 미침. 자주 빗나감 = 세 건 넘고, 비율의 낮은 쪽 끝(90%)도 전체 평균보다 높은 묶음")


def test():
    bad = []; ok = lambda n, g, w=True: (g == w) or bad.append(f'{n}: {g!r} ≠ {w!r}')
    q = lambda i, t, st='done', **k: dict(id=i, title=t, status=st, kind='고장', risk='낮음', by='수리 에이전트', updated='2026-12-20 10:00', effect='', result='', **k)
    Q = [q(f'U-1201-{n}', '깨우기 대상') for n in range(1, 7)] + [q(f'U-1202-{n}', '화면 칸') for n in range(1, 61)] + [q('U-1203-1', 'U-1201-3 효과 없음 — 다시', 'open')]
    I = [dict(id='사건1', again='U-1201-1', found='2026-12-21 09:00'), dict(id='사건2', again='없음(처음)', found='2026-12-21 09:00'), dict(id='사건3', again='U-1201-2(12/17 — 그때는 예약만)', found='2026-12-22 09:00'), dict(id='사건4', again='없음(처음 — 같은 꼴은 U-1202-4)', found='2026-12-22')]
    F = [dict(id='U-1202-1', due='2026-12-21', result='맞음', checked='2026-12-21'), dict(id='U-1201-1', due='2026-12-20', result='맞음', checked='2026-12-20'), dict(id='U-1202-2', due='2026-12-27', metric=dict(file='x/none.json', path='a', op='<=', v=1)), dict(id='U-1202-3', due='2027-01-09', metric=dict(glob='*', op='>', v=0))]
    r = build(Q, F, I, None, '2026-12-28'); s = r['sum']
    ok('다시 난 것과 효과 없음만 빗나감', sorted(x['id'] for x in r['miss']), ['U-1201-1', 'U-1201-2', 'U-1201-3']); ok("장부가 '맞음'이라 했어도 다시 났으면 빗나감", s['said_ok'], 1); ok('자주 빗나가는 묶음', [x['key'] for x in r['often']][:1], ['깨우기·예약'])
    ok('못 읽는 숫자는 확인 불가 — 빗나감으로 세지 않음', [(x['id'], x['verdict']) for x in r['auto']], [('U-1202-2', '확인 불가')]); ok('건수가 적으면 자주라고 하지 않음', low(1, 2) < 0.2)
    ok('숫자 견주기', judge([dict(glob='ops/boards.py', op='==', v=1)], '')[0], '맞음'); ok('하나라도 어긋나면 미달', judge([dict(glob='ops/boards.py', op='==', v=1), dict(glob='ops/boards.py', op='>', v=5)], '')[0], '미달')
    ok('정한 날 당일에는 아직 보지 않음', build(Q, [dict(F[2], due='2026-12-28')], I, None, '2026-12-28')['auto'], []); ok('목록에서 줄을 골라 값을 읽음', value(dict(file='ops/upgrade_queue.json', path='items.id=U-1126-2.kind'), ''), '고장'); ok('없는 칸은 정해 둔 값으로', value(dict(file='ops/upgrade_queue.json', path='items.id=없음.kind', none=0), ''), 0)
    r2 = build(Q, F, I, r, '2026-12-29'); ok('하루 한 줄씩 쌓임', [h['d'] for h in r2['history']], ['2026-12-28', '2026-12-29']); print(f"[개선 성적표 자체 시험] {'모두 맞음' if not bad else '어긋남 — ' + ' / '.join(bad)}"); return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', default=os.path.join(ROOT, 'docs', 'ops', 'data', 'effects.json')); ap.add_argument('--test', action='store_true'); a = ap.parse_args()
    if a.test: return test()
    J = lambda *p: (jload(*p) or {}).get('items') or []; prev = None
    try: prev = json.load(open(os.path.join(ROOT, 'docs', 'ops', 'data', 'effects.json'), encoding='utf-8'))
    except (OSError, ValueError): pass
    r = build(J('ops', 'upgrade_queue.json'), J('ops', 'followups.json'), J('ops', 'evolve', 'incidents.json'), prev, NOW.strftime('%Y-%m-%d')); s = r['sum']
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True); open(a.out, 'w', encoding='utf-8').write(json.dumps(r, ensure_ascii=False, indent=1) + '\n')
    print(f"[개선 성적표] 끝난 {s['done']}건 · 맞음 {s['ok']} · 일부 {s['part']} · 빗나감 {s['miss']}({s['rate']}%) · 기다림 {s['wait']} · 기록 없음 {s['none']} · 자주 빗나가는 묶음 {', '.join(x['key'] for x in r['often']) or '없음'} · 숫자로 자동 확인 {len(r['auto'])}")
    return 0


if __name__ == '__main__': sys.exit(main())

# R-52 (2026-12-26): 과거 시험 뒤 구간 성적 ↔ 실전 성적 순위 맞춤. 자료 읽기만.
import csv, json, random, statistics as st
from collections import defaultdict

P = json.load(open('docs/paper/data/paper.json'))
END = '2026-12-24'
BASES = {'base_long', 'base_short'}


def load(path):
    return [r for r in csv.DictReader(open(path)) if r['date'] <= END]


def rank(v):
    o = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]: j += 1
        for k in range(i, j + 1): r[o[k]] = (i + j) / 2
        i = j + 1
    return r


def spear(x, y):
    rx, ry = rank(x), rank(y); mx, my = st.mean(rx), st.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** .5
    return num / den if den else 0.0


def perm(x, y, n=10000, seed=1):
    r0 = spear(x, y); rnd = random.Random(seed); y2 = list(y); c = 0
    for _ in range(n):
        rnd.shuffle(y2)
        if abs(spear(x, y2)) >= abs(r0) - 1e-12: c += 1
    return r0, c / n


def run(group, rows):
    base = {}
    for r in load('paper/ledger/live.csv'):
        if r['agent'] in BASES: base[(r['date'], r['agent'])] = float(r['net'])
    by = defaultdict(list)
    for r in rows: by[r['agent']].append(r)
    out = []
    for a in P['agents']:
        if a.get('group', 'main') != group or a['id'] in BASES or a.get('board') == '견줄 대상': continue
        ch = a.get('champ') or {}; t = ch.get('test') or {}
        L = by.get(a['id'], [])
        if (t.get('n') or 0) < 30 or len(L) < 5: continue
        nets = [float(r['net']) for r in L]
        adj = []
        for r in L:
            b = base.get((r['date'], 'base_long' if int(r['dir']) > 0 else 'base_short'))
            if b is not None: adj.append(float(r['net']) - b)
        bb = (ch.get('base') or {}).get('best')
        out.append(dict(id=a['id'], board=a.get('board'), grade=a.get('grade'), x1=t['mean'], x2=(t['mean'] - bb) if bb is not None else None,
                        y1=st.mean(nets), y2=st.mean(adj) if adj else None, n=len(nets), days=len({r['date'] for r in L}),
                        short=sum(1 for r in L if int(r['dir']) < 0) / len(L), tn=t['n']))
    return out


def corr(rows, xk, yk):
    rr = [r for r in rows if r[xk] is not None and r[yk] is not None]
    if len(rr) < 6: return dict(n=len(rr))
    r0, p = perm([r[xk] for r in rr], [r[yk] for r in rr])
    loo = [spear([q[xk] for q in rr if q is not s], [q[yk] for q in rr if q is not s]) for s in rr]
    return dict(n=len(rr), rho=round(r0, 3), p=round(p, 4), loo_min=round(min(loo), 3), loo_max=round(max(loo), 3))


def board_level(rows, xk, yk):
    g = defaultdict(list)
    for r in rows:
        if r[xk] is not None and r[yk] is not None: g[r['board']].append(r)
    bx = [st.mean(q[xk] for q in v) for v in g.values()]; byy = [st.mean(q[yk] for q in v) for v in g.values()]
    if len(bx) < 6: return dict(n=len(bx))
    r0, p = perm(bx, byy)
    return dict(n=len(bx), rho=round(r0, 3), p=round(p, 4))


res = {}
main = run('main', load('paper/ledger/live.csv'))
opt = run('opt', load('paper/ledger/live_opt.csv'))
L = load('paper/ledger/live.csv')
mk = {k: [float(r['net']) for r in L if r['agent'] == k] for k in BASES}
res['market'] = {k: dict(n=len(v), sum=round(sum(v), 2), mean=round(st.mean(v), 3)) for k, v in mk.items() if v}
for name, rows in (('main', main), ('opt', opt)):
    res[name] = dict(agents=len(rows),
                     c11=corr(rows, 'x1', 'y1'), c22=corr(rows, 'x2', 'y2'), c12=corr(rows, 'x1', 'y2'),
                     board11=board_level(rows, 'x1', 'y1'), board22=board_level(rows, 'x2', 'y2'),
                     short_vs_y1=corr([dict(r, s=r['short']) for r in rows], 's', 'y1'),
                     rows=sorted(({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()} for r in rows), key=lambda r: -r['x1']))
    if rows:
        res[name]['live_mean_all'] = round(st.mean(r['y1'] for r in rows), 3)
        top = sorted(rows, key=lambda r: -r['x1']); h = len(top) // 2
        res[name]['top_half_y1'] = round(st.mean(r['y1'] for r in top[:h]), 3)
        res[name]['bottom_half_y1'] = round(st.mean(r['y1'] for r in top[h:]), 3)
json.dump(res, open('paper/research/r52_1226.json', 'w'), ensure_ascii=False, indent=1)
for k in ('market',): print(k, res[k])
for name in ('main', 'opt'):
    d = res[name]; print(name, {k: v for k, v in d.items() if k != 'rows'})


# ---- 덧붙임(판정 밖, 계산 뒤에 더함): 실전 줄어듦 · 날별 쏠림 · 게이트식 견줄 값 ----
def extra(rows, ledger):
    base = defaultdict(dict)
    for r in ledger:
        if r['agent'] in BASES: base[r['date']][r['agent']] = float(r['net'])
    ids = {r['id'] for r in rows}
    byday = defaultdict(list)
    y3 = defaultdict(list)
    for r in ledger:
        if r['agent'] in ids:
            byday[r['date']].append(float(r['net']))
            b = base.get(r['date'], {})
            if len(b) == 2: y3[r['agent']].append(float(r['net']) - max(b.values()))
    for r in rows: r['y3'] = st.mean(y3[r['id']]) if y3[r['id']] else None
    return dict(
        x1_mean=round(st.mean(r['x1'] for r in rows), 3), y1_mean=round(st.mean(r['y1'] for r in rows), 3),
        worse_than_test=sum(1 for r in rows if r['y1'] < r['x1']), live_pos=sum(1 for r in rows if r['y1'] > 0),
        y3_mean=round(st.mean(r['y3'] for r in rows if r['y3'] is not None), 3),
        y3_pos=sum(1 for r in rows if r['y3'] is not None and r['y3'] > 0),
        c13=corr(rows, 'x1', 'y3'),
        days={d: dict(n=len(v), mean=round(st.mean(v), 3), k200=base[d].get('base_long')) for d, v in sorted(byday.items())})


res['main']['extra'] = extra(main, load('paper/ledger/live.csv'))
res['opt']['note'] = '옵션 견줄 대상(opt_long·opt_short) 2개가 걸러지지 않았음(판 이름이 견줄 대상(옵션)) — 빼면 4개라 셈 불가'
json.dump(res, open('paper/research/r52_1226.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(res['main']['extra'], ensure_ascii=False, indent=0))

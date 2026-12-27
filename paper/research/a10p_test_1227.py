# '거래 조건 조합 고르기' 자료(paper/a10p.py) 시험(2026-12-27) — 읽기만 한다. ① 정해 둔 18줄이 기록 모듈과 같은가 ② 아무렇게나 켜고 끈 조합도 a10c.trade 와 같은가 ③ 자세한 값(기준 고점·최고, 신호 분)이 창 자료(after10)와 같은가
#   ④ 12-28 부터의 날은 처음 적은 것을 그대로 두는가 ⑤ 화면 코드 시험용 정답을 내보낸다
import argparse, copy, datetime as dt, itertools, json, os, random, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
from paper import a10c as C, a10p as P, a10r as R, agents as A, a10lib as L
from paper.after10 import TG, _day, _exit
from paper.core import Data
ap = argparse.ArgumentParser()
for k in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'lead', 'out'): ap.add_argument('--' + k)
ap.add_argument('--n', type=int, default=1500); a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv, a.lead); now = dt.datetime(2026, 12, 27, 13, 0)
cd, _ = C.build(X, X.dates, now, {}); doc, diff = P.build(X, X.dates, now, None, cd); print('\n'.join(diff[:20]))
print('① 정해 둔 18줄: 견준 칸', doc['chk']['n'], '· 다른 칸', doc['chk']['diff']); assert doc['chk'] == dict(n=864, diff=0) and list(doc['days']) == [q['d'] for q in cd['days']]
s = json.dumps(doc, ensure_ascii=False, separators=(',', ':')); open(os.path.join(a.out, 'a10p.json'), 'w', encoding='utf-8').write(s); D2 = json.loads(s)
print('자료 크기', len(s.encode('utf-8')), '바이트 ·', len(doc['days']), '일')
J = {}
for d in doc['days']:
    fl, sub = A.a10_flow(X, d); J[d] = C.Judge(R.Dy(X, d, doc['days'][d]['s'], fl), sub)
rnd = random.Random(1227); sub_ = lambda p, ks: [k for k in ks if rnd.random() < p]
def combo():
    c = dict(rest=sub_(.25, ['쉬1', '쉬2', '쉬3', '쉬4']), late=sub_(.2, ['늦1', '늦2', '늦3', '늦4']), out=sub_(.35, ['나1', '나2', '나3', '나4']))
    return dict(c, pull=rnd.choice([None] + L.PULL), back=rnd.choice([None] + L.BACK), stop=rnd.choice([None, None] + P.STOPS), cut=rnd.choice([None] + list(range(8))))
one = dict(rest=[], late=[], out=[], pull=None, back=None, stop=None, cut=None)
base = [one] + [dict(one, rest=[k]) for k in ('쉬1', '쉬2', '쉬3', '쉬4')] + [dict(one, late=list(q)) for n in (1, 2, 3, 4) for q in itertools.combinations(('늦1', '늦2', '늦3', '늦4'), n)] + [dict(one, out=[k]) for k in ('나1', '나2', '나3', '나4')] \
    + [dict(one, pull=z) for z in L.PULL] + [dict(one, back=z) for z in L.BACK] + [dict(one, stop=z) for z in P.STOPS] + [dict(one, cut=i) for i in range(8)]
n = bad = 0; out = []
for tg, nm, mult, unit in TG:
    ds = [d for d in doc['days'] if tg in doc['days'][d]['t']]; cs = base + [combo() for _ in range(a.n)]
    for i, c in enumerate(cs):
        ref = dict(c, cut=C.COMMON if c['cut'] == 7 else c['cut']); row = []
        for d in ds:
            z = C.trade(J[d], tg, mult, ref); y = P.pick(D2['days'][d], tg, c); n += 1; row.append(z)
            if y != z: bad += 1; bad <= 20 and print('다름', tg, d, c, '\n   고르기', y, '\n   기록  ', z)
        if i < len(base) + 260: out.append(dict(tg=tg, c=c, r=dict(zip(ds, row))))
print('② 아무렇게나 켜고 끈 조합까지: 견준 칸', n, '· 다른 칸', bad); assert bad == 0 and n > 3000
json.dump(out, open(os.path.join(a.out, 'a10p_expect.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); print('화면 코드 시험용 조합', len(out))
m = 0
for tg, nm, mult, unit in TG:
    for d in doc['days']:
        if tg not in doc['days'][d]['t']: continue
        fl, sub = A.a10_flow(X, d); day = _day(X, tg, d); e = doc['days'][d]['t'][tg][0]; f = lambda h: int(h[:2]) * 60 + int(h[3:])
        for how, sizes, p in (('close', [None], ''), ('pull', L.PULL, 'p'), ('back', L.BACK, 'b')):
            for z in sizes:
                pl, r, w = _exit(day, fl, tg, how, z, mult, sub); q = e['x'].get(f'{p}{z:g}') if z else None; g = e['e'][q[0]] if q else e['e'][-1]; m += 1
                assert [w[0], round(w[1], 2), w[2], w[3]] == [g[0], round(g[1], 2), g[2], g[3]] and e['p'] == round(r['px_in'], 2), (tg, d, how, z, w, g)
                if q and w[4] == 'p': assert q[1:] == [f(w[5]), round(w[6], 2)], (tg, d, z, q, w)
                if q and w[4] == 'b': assert q[2] == int(round(w[6])) and (q[1] == f(w[5]) or (q[1] == 0 and w[5] == '10:00')), (tg, d, z, q, w)
print('③ 창 자료와 같은 자리·값·기준: 견준 것', m)
real = C.FWD; C.FWD = '2026-12-21'
p1, _ = P.build(X, X.dates, now, None, cd); q = json.loads(json.dumps(p1)); q['days']['2026-12-22']['s'] = 9; q['days']['2026-12-02']['s'] = 9; p2, _ = P.build(X, X.dates, now, q, cd)
assert p2['days']['2026-12-22']['s'] == 9 and p2['days']['2026-12-02']['s'] != 9; q['ver'] = 0; p3, _ = P.build(X, X.dates, now, q, cd); assert p3['days']['2026-12-22']['s'] != 9; C.FWD = real
print('④ 앞으로 쌓이는 날은 처음 적은 것 그대로 — 통과')

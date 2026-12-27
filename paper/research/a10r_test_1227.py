# 연구 S-1227L 보조 — 기록 모듈(paper/a10r.py) 시험: ① 한 번 적은 날은 다시 계산해도 그대로인가 ② 결정에 그 시각 뒤의 값이 끼어들지 않는가(뒤의 값을 엉뚱하게 바꿔도 결정이 같은가) ③ 판정 문턱. 읽기만 한다.
import argparse, copy, datetime as dt, os, sys
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
from paper import a10r, agents as A
from paper.core import Data
ap = argparse.ArgumentParser()
for k in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'lead'): ap.add_argument('--' + k)
a = ap.parse_args(); X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv, a.lead); now = dt.datetime(2026, 12, 27, 10, 0)
real = a10r.FWD; a10r.FWD = '2026-12-21'
d1, s1 = a10r.build(X, X.dates, now, {}); assert sorted(s1['days']) == ['2026-12-21', '2026-12-22', '2026-12-23', '2026-12-24'], sorted(s1['days'])
d2, s2 = a10r.build(X, X.dates, now + dt.timedelta(hours=9), copy.deepcopy(s1)); assert d2['redo'] == 0 and s1 == s2 and d1['n'] == dict(past=14, fwd=4)
s3 = copy.deepcopy(s1); s3['days']['2026-12-22']['b']['fut'][0] = 9.99; d4, s4 = a10r.build(X, X.dates, now, s3); assert d4['redo'] == 1 and s4['days']['2026-12-22']['b']['fut'][0] == 9.99
print('① 한 번 적은 기록은 그대로 — 통과 · 앞으로 쌓이는 날 4일로 본 기준', d1['base']['fwd']['fut'])
a10r.FWD = real
# ② 결정 시각 뒤의 값을 엉뚱하게
CUT = {'쉬': 36000, '나1': 620 * 60, '나2': 720 * 60, '나3': 620 * 60, '나4': 610 * 60, '늦1': 605 * 60, '늦2': 610 * 60, '늦3': 605 * 60, '늦4': 615 * 60}; n = 0; changed = 0


class FB:
    def __init__(s, X, T): s.X, s.T = X, T; s.d = None

    def get(s, x):
        g = s.X.B['fut'].get(x)
        if g is None or x != s.d: return g
        g = g.copy(); m = g['t'] >= s.T // 3600 * 10000 + s.T % 3600 // 60 * 100
        for k in 'ohlc': g.loc[m, k] = 1.0
        return g


class Fake:
    """X 를 감싸 시각 T 이후의 수급 기록과 1분봉을 엉뚱한 값으로 바꿔 돌려준다"""
    def __init__(s, X, T): s.X, s.T = X, T; s.prev = X.prev; s.B = {'fut': FB(X, T)}

    def _m(s, r):
        if r is None: return None
        q = np.array(r[1], float); q[np.asarray(r[0]) >= s.T] = 9e6 * (-1) ** int(s.T // 60); return r[0], q

    def flowx(s, d, sfx, c): return s._m(s.X.flowx(d, sfx, c))


for d in [x for x in X.dates if x >= A.A10_FROM]:
    fl, sub = A.a10_flow(X, d); r = a10r.one_day(X, d)
    if r is None: continue
    for cid, m, nm, u, fn in a10r.CANDS:
        T = CUT.get(cid) or CUT[cid[0]]; F = Fake(X, T); F.B['fut'].d = d; D = a10r.Dy(X, d, r['side'], F._m(fl)); D.X = F
        for tg in list(r['b']):
            b = copy.copy(D.days[tg]); k = int(np.searchsorted(b.t, T // 3600 * 10000 + T % 3600 // 60 * 100))
            for q in 'ohlc': z = np.array(getattr(b, q), float); z[k:] = 1.0; setattr(b, q, z)
            D.days[tg] = b; x = fn(D, tg); y = fn(a10r.Dy(X, d, r['side'], fl), tg); assert x == y, (d, cid, tg, x, y); n += 1
        F2 = Fake(X, T - 3600); D2 = a10r.Dy(X, d, r['side'], F2._m(fl)); D2.X = F2; F2.B['fut'].d = d             # 거꾸로: 결정 한 시간 앞부터 바꾸면 결정이 달라져야 시험이 살아 있는 것
        changed += int(fn(D2, 'fut')[2] != fn(a10r.Dy(X, d, r['side'], fl), 'fut')[2])
print('② 결정에 뒤의 값이 끼어들지 않음 — 통과', n, '번 견줌 · (거꾸로 앞의 값을 바꾸면 달라지는 칸', changed, ')'); assert changed > 100
f = lambda chg, nn, dl, ds: a10r.verdict(dict(chg=chg, dl=dl, ds=ds, base=dict(n=nn)))
assert f(9, 60, 1, 1) == '쌓는 중' and f(20, 39, 1, 1) == '쌓는 중' and f(10, 40, 0.1, 0) == '쓸 만함' and f(10, 40, 0.1, -0.01) == '미달' and f(10, 40, 0, 5) == '미달'
print('③ 판정 문턱 — 통과')

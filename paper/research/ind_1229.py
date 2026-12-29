# 연구 S-1229E — 개인이 반대쪽으로 크게 매매한 날 쉬기: 기준 500억~1,500억 평가와 검증(2026-12-29 사용자 요청 "500억 부터 1500억 까지 평가해서 검증해"). 정의·검증·판정 기준은 paper/research/backlog.json 의 pre(계산 전에 적음)
#   읽기만 한다: 주문 없음 · 한국투자·KRX·카카오 호출 없음 · 장부·에이전트·등록 장부·정해 둔 후보(780억)를 바꾸지 않음. 결과는 실행 결과물(ind.json)로만 낸다. 셈은 정식 함수(paper/a10c · a10r)에 결정 시각과 기준만 바꿔 넣은 것.
#   python paper/research/ind_1229.py --bars _bars/bars --pdata _pdata --flow _flow --theme _theme --deriv _deriv/deriv/data --out out
import argparse, json, os, sys, time
from bisect import bisect_left
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
import numpy as np
from paper import a10c as C, a10lib as L, a10r as R, agents as A
from paper.after10 import TG
from paper.core import Data

S = 60; r4 = R.r4; hm = R.hm; hms = lambda m: int(L.hms(m * 60)); TGS = [t[0] for t in TG]; MULT = {t[0]: t[2] for t in TG}; LAST = '2026-12-28'; RNG = np.random.default_rng(20261229)
Z = list(range(500, 1501, 50)); ZX = list(range(300, 1701, 50)); ZS = sorted(set(ZX + [780])); I = [ZS.index(z) for z in Z]
BASE = dict(rest=[], late=[], out=[], pull=None, back=None, stop=None, cut=None); TMS = [('10:00', L.TM0), ('10:09', L.TM9)]
HOW = {'close': lambda tg: BASE, 'pull': lambda tg: dict(BASE, pull=1.5), 'back': lambda tg: dict(BASE, back=700), 'top': lambda tg: C.COMBOS[tg][0]}


def judge(X, d, tm):
    fl, sub = A.a10_flow(X, d, tm.sig)
    if fl is None or not len(fl[0]): return None
    v0 = L.sig_at(fl[0], fl[1], tm.sig, L.STALE_SUB if sub else L.STALE_SIG)
    if not v0: return None
    J = C.Judge(R.Dy(X, d, 1 if v0 > 0 else -1, fl, tm), sub); J.v0, J.d = v0, d; return J


def ind(J, span=30):
    """결정 시각까지 span 분 동안 개인 코스피 순매수의 변화(우리 쪽이 +, 억원). 09:00 부터 재는 것은 그날 누적 그대로(장 시작 = 0)"""
    T = J.D.tm.sig
    if T - span * S <= 32400: v = J.D.at('_money', 'kospi_개인', T, R.ST10); return None if v is None else J.D.s * v
    return J.D.move('_money', 'kospi_개인', T - span * S, T)


def stat(x):
    n = [v for v in x if v is not None]; return dict(n=len(n), win=sum(v > 0 for v in n), sum=r4(sum(n)), lsum=r4(sum(v for v in n if v < 0)), worst=r4(min(n)) if n else None)


def grid(rows, zs):
    """rows = [(날, 개인 값 또는 None, 순수익 또는 None)] → 기준마다 성적"""
    o = {}
    for z in zs:
        hit = [r for r in rows if r[2] is not None and r[1] is not None and r[1] < -z]; q = stat([None if (r[1] is not None and r[1] < -z) else r[2] for r in rows])
        q.update(hit=len(hit), avoid=r4(sum(r[2] for r in hit if r[2] < 0)), miss=r4(sum(r[2] for r in hit if r[2] > 0)), nmiss=sum(r[2] > 0 for r in hit), days=[r[0] for r in hit], gain=r4(-sum(r[2] for r in hit)), gain1=r4(-sum(r[2] for r in hit) - max([-r[2] for r in hit] + [0]))); o[z] = q
    return o


def gains(x, v, zs):
    """x (날,) · v (…, 날) → 기준마다 쉬어서 늘어난 합계 (…, 기준)"""
    return np.stack([-(np.where(v < -z, 1.0, 0.0) * x).sum(-1) for z in zs], -1)


def mid(zs, val):
    """가장 큰 값의 기준 — 같으면 그 가운데 값(짝수면 낮은 쪽)"""
    m = max(val); k = [z for z, v in zip(zs, val) if v >= m - 1e-9]; return k[(len(k) - 1) // 2]


def main():
    ap = argparse.ArgumentParser()
    for q in ('bars', 'pdata', 'flow', 'theme', 'deriv'): ap.add_argument('--' + q, required=True)
    ap.add_argument('--out', default='out'); a = ap.parse_args(); t0 = time.time(); say = lambda *x: print(f'[{time.time() - t0:5.0f}초]', *x, flush=True); os.makedirs(a.out, exist_ok=True)
    X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv); say('자료 읽음'); O = dict(study='S-1229E', z=Z, zx=ZX)
    DS = [d for d in sorted(X.B['fut']) if A.A10_FROM <= d <= LAST]; JD = {nm: [j for j in (judge(X, d, tm) for d in DS) if j] for nm, tm in TMS}; say({k: (len(v), v[0].d, v[-1].d) for k, v in JD.items()})
    # ── 날마다: 개인 값과 결과
    CELL = {}; O['days'] = {}
    for nm, tm in TMS:
        O['days'][nm] = []
        for J in JD[nm]:
            J.p30 = ind(J); e = dict(d=J.d, s=J.D.s, v0=int(round(J.v0)), p30=None if J.p30 is None else round(J.p30, 1), t={})
            for tg in TGS:
                if (tg == 'sam' and J.D.s < 0) or J.D.days[tg] is None: continue
                q = {h: C.trade(J, tg, MULT[tg], f(tg)) for h, f in HOW.items()}; e['t'][tg] = {h: [r[4], r[5]] for h, r in q.items()}
                for h, r in q.items(): CELL.setdefault((nm, tg, h), []).append((J.d, J.p30, r[4]))
            O['days'][nm].append(e)
    # ── 맞나 확인: 780억이 정식 기록과 같은가
    rd = lambda n: json.load(open(os.path.join(ROOT, 'docs', 'paper', 'data', n), encoding='utf-8')); a10r, a10p, aft = rd('a10r.json'), rd('a10p.json'), rd('after10.json'); n = bad = 0
    for nm, *_ in TMS:
        P = (a10p if nm == '10:00' else a10p['b'])['days']; F = {t['id']: {x['d']: x for x in t['days']} for t in (aft if nm == '10:00' else aft['b'])['targets']}; W = {q['d']: q for q in a10r['days']}
        for e in O['days'][nm]:
            c = P[e['d']]['c']['쉬3']; hit = e['p30'] is not None and e['p30'] < -780; n += 2; bad += (None if c[0] is None else bool(c[0])) != (None if e['p30'] is None else hit); bad += (c[1] is None) != (e['p30'] is None) or (c[1] is not None and abs(c[1] - e['p30']) > .06)
            for tg, q in e['t'].items():
                x = F[tg].get(e['d'])
                if x is None: n += 1; bad += 1; continue
                n += 3; bad += abs(q['close'][0] - x['x']['close'][2]) > 1e-6; bad += abs(q['pull'][0] - x['x']['pull']['1.5'][2]) > 1e-6; bad += abs(q['back'][0] - x['x']['back']['700'][2]) > 1e-6
                if nm == '10:00': n += 1; y = W[e['d']]['c']['쉬3'][tg]; bad += (None if hit else q['close'][0]) != (None if y is None else y[0])
    J0 = JD['10:00']; k = 0      # 정식 함수에 쉬3 을 직접 넣은 것과도
    for nm, *_ in TMS:
        for J in JD[nm]:
            for tg in TGS:
                if (tg == 'sam' and J.D.s < 0) or J.D.days[tg] is None: continue
                for h, f in HOW.items():
                    c = f(tg); y = C.trade(J, tg, MULT[tg], dict(c, rest=c['rest'] + ['쉬3']))[4]; w = C.trade(J, tg, MULT[tg], c)[4]; n += 1; bad += y != (None if J.p30 is not None and J.p30 < -780 else w)
    O['chk'] = [n, bad]; say('정식과 견준 칸', n, '다른 칸', bad)
    if bad: raise SystemExit('정식과 다름 — 멈춤')
    # ── 평가: 기준마다 여섯 칸(과 나오는 법마다)
    O['grid'] = {}
    for (nm, tg, h), rows in CELL.items(): O['grid'][f'{nm}|{tg}|{h}'] = dict(base=stat([r[2] for r in rows]), rec=sum(r[1] is not None and r[2] is not None for r in rows), z=grid(rows, ZS))
    g = lambda nm, tg, h='close': O['grid'][f'{nm}|{tg}|{h}']; SIX = [(nm, tg) for nm, _ in TMS for tg in TGS]
    for nm, tg in SIX: say(nm, tg, '그냥', g(nm, tg)['base']['sum'], {z: (g(nm, tg)['z'][z]['sum'], g(nm, tg)['z'][z]['hit']) for z in Z[::2]})
    O['six'] = {z: r4(sum(g(*c)['z'][z]['sum'] for c in SIX)) for z in ZS}; O['six_base'] = r4(sum(g(*c)['base']['sum'] for c in SIX)); O['lsix'] = {z: r4(sum(g(*c)['z'][z]['lsum'] for c in SIX)) for z in ZS}; O['lsix_base'] = r4(sum(g(*c)['base']['lsum'] for c in SIX))
    # ── ① ② ③
    c1 = {z: sum(g(*c)['z'][z]['gain'] > 1e-9 for c in SIX) for z in ZS}; V = {z: {} for z in Z + [780]}
    for z in V: V[z]['1'] = c1[z]; V[z]['2'] = min(c1[w] for w in ZX if abs(w - z) <= 200); V[z]['3'] = sum(g(*c)['z'][z]['gain1'] >= -1e-9 for c in SIX)
    # ── ④ 이웃 시각 · 재는 시간
    O['near'] = {}
    NT = {}
    for T in range(600, 631):
        tm = L.Tm(T * S, hms(T + 1), T - 600); JJ = [j for j in (judge(X, d, tm) for d in DS) if j]
        for tg in TGS:
            rows = [(J.d, ind(J), C.trade(J, tg, MULT[tg], BASE)[4]) for J in JJ if (tg != 'sam' or J.D.s > 0) and J.D.days[tg] is not None]; NT[T, tg] = dict(base=stat([r[2] for r in rows]), z={z: q['gain'] for z, q in grid(rows, ZS).items()})
    SP = {}
    for nm, _ in TMS:
        for sp in range(15, 61, 5):
            for tg in TGS:
                rows = [(J.d, ind(J, sp), C.trade(J, tg, MULT[tg], BASE)[4]) for J in JD[nm] if (tg != 'sam' or J.D.s > 0) and J.D.days[tg] is not None]; SP[nm, sp, tg] = {z: q['gain'] for z, q in grid(rows, ZS).items()}
    O['near']['time'] = {f'{hm(hms(T))}|{tg}': v for (T, tg), v in NT.items()}; O['near']['span'] = {f'{nm}|{sp}|{tg}': v for (nm, sp, tg), v in SP.items()}
    for z in V:
        V[z]['4t'] = {tg: sum(NT[T, tg]['z'][z] > 1e-9 for T in range(600, 631)) for tg in TGS}; V[z]['4s'] = {nm: {tg: sum(SP[nm, sp, tg][z] > 1e-9 for sp in range(15, 61, 5)) for tg in TGS} for nm, _ in TMS}
        V[z]['4avg'] = {tg: r4(np.mean([NT[T, tg]['z'][z] for T in range(600, 631)])) for tg in TGS}
    say('이웃', {z: (V[z]['4t'], V[z]['4s']) for z in (500, 780, 1000, 1200, 1500)})
    # ── ⑤ 하루 전체: 5분마다(연구 S-1229C 의 (다)와 같은 셈, 기준만 바꿈)
    W = []
    asof = lambda q, T, st: None if q is None or not len(q[0]) else L.sig_at(q[0], q[1], T, st)
    for d in [d for d in sorted(X.B['fut']) if '2026-11-26' <= d <= LAST]:
        b = R._day(X, 'fut', d); fl, sub = A.a10_flow(X, d); pq = X.flowx(d, '_money', 'kospi_개인')
        if b is None or fl is None: continue
        o = lambda T: (lambda i: float(b.o[i]) if i < len(b.t) else None)(bisect_left(b.t, hms(T))); ce = float(b.c[-1]); st = L.STALE_SUB if sub else L.STALE_SIG
        for T in range(570, 871, 5):
            v = asof(fl, T * S, st)
            if not v: continue
            s = 1 if v > 0 else -1; r0, r1 = asof(pq, (T - 30) * S, R.STT), asof(pq, T * S, R.STT); p1, x1 = o(T + 1), o(T + 61)
            if r0 is None or r1 is None or p1 is None: continue
            W.append((d, T, s * (r1 - r0), s * (ce / p1 - 1) * 100, None if x1 is None else s * (x1 / p1 - 1) * 100))
    def boot(rows, z, k, n=10000):
        q = [(r[0], r[k], r[2] < -z) for r in rows if r[k] is not None]; ds = sorted({r[0] for r in q}); ix = {d: i for i, d in enumerate(ds)}; M = np.zeros((len(ds), 4))
        for d, x, h in q: M[ix[d], 0 if h else 2] += x; M[ix[d], 1 if h else 3] += 1
        t = M.sum(0)
        if not t[1] or not t[3]: return None
        w = np.random.default_rng(20261229).multinomial(len(ds), np.ones(len(ds)) / len(ds), size=n) @ M; ok = (w[:, 1] > 0) & (w[:, 3] > 0); df = w[ok, 0] / w[ok, 1] - w[ok, 2] / w[ok, 3]
        return dict(days=len(ds), hdays=int((M[:, 1] > 0).sum()), n1=int(t[1]), n0=int(t[3]), m1=r4(t[0] / t[1]), m0=r4(t[2] / t[3]), diff=r4(t[0] / t[1] - t[2] / t[3]), lo=r4(np.quantile(df, .025)), hi=r4(np.quantile(df, .975)))
    O['wide'] = {z: dict(end=boot(W, z, 3), h60=boot(W, z, 4), end_x=boot([r for r in W if r[0] != '2026-12-04'], z, 3), end_late=boot([r for r in W if r[1] >= 630], z, 3)) for z in ZS}
    for z in V: q = O['wide'][z]['end']; V[z]['5'] = [q['diff'], q['lo'], q['hi']]
    say('하루 전체(장 끝까지)', {z: V[z]['5'] for z in (500, 780, 1000, 1200, 1500)}); say('  12-04 를 빼면', {z: [O['wide'][z]['end_x'][k] for k in ('diff', 'lo', 'hi')] for z in (500, 780, 1000, 1200, 1500)}); say('  60분 뒤', {z: [O['wide'][z]['h60'][k] for k in ('diff', 'lo', 'hi')] for z in (500, 780, 1000, 1200, 1500)})
    # ── ⑥ 우연: 개인 값을 기록 있는 날끼리 섞고 가장 좋은 기준을 매번 새로 고름
    NP = 20000; O['perm'] = {}; zz = Z + [780]
    for nm, tg in SIX:
        q = [r for r in CELL[nm, tg, 'close'] if r[1] is not None and r[2] is not None]; x = np.array([r[2] for r in q]); v = np.array([r[1] for r in q]); ob = gains(x, v, zz); pv = v[np.argsort(RNG.random((NP, len(x))), axis=1)]; G = gains(x, pv, zz); mx = G[:, :len(Z)].max(1)
        rk = lambda u: np.argsort(np.argsort(u)).astype(float); rho = float(np.corrcoef(rk(x), rk(v))[0, 1]); pr = np.array([np.corrcoef(rk(x), rk(p))[0, 1] for p in pv[:5000]])
        O['perm'][f'{nm}|{tg}'] = dict(n=len(x), one={z: r4((np.sum(G[:, i] >= ob[i] - 1e-9) + 1) / (NP + 1)) for i, z in enumerate(zz)}, fw={z: r4((np.sum(mx >= ob[i] - 1e-9) + 1) / (NP + 1)) for i, z in enumerate(zz)}, med=r4(np.median(mx)), rho=r4(rho), rho_p=r4((np.sum(pr >= rho - 1e-12) + 1) / 5001))
        say('우연', nm, tg, {z: (O['perm'][f'{nm}|{tg}']['one'][z], O['perm'][f'{nm}|{tg}']['fw'][z]) for z in (500, 780, 1000, 1200, 1500)}, '순위 상관', r4(rho), O['perm'][f'{nm}|{tg}']['rho_p'])
    # 여섯 칸을 한꺼번에: 날을 섞되 두 시각의 값은 함께 옮김
    rec = [d for d in DS if all(any(r[0] == d and r[1] is not None for r in CELL[nm, 'fut', 'close']) for nm, _ in TMS)]; ix = {d: i for i, d in enumerate(rec)}; PV = {nm: np.array([dict((r[0], r[1]) for r in CELL[nm, 'fut', 'close'])[d] for d in rec]) for nm, _ in TMS}; ordr = np.argsort(RNG.random((NP, len(rec))), axis=1); TOT, OB = 0, 0
    for nm, tg in SIX:
        x = np.zeros(len(rec))
        for d, v, r in CELL[nm, tg, 'close']:
            if d in ix and r is not None: x[ix[d]] = r
        TOT = TOT + gains(x, PV[nm][ordr], zz); OB = OB + gains(x, PV[nm], zz)
    mx = TOT[:, :len(Z)].max(1); O['perm']['six'] = dict(days=len(rec), one={z: r4((np.sum(TOT[:, i] >= OB[i] - 1e-9) + 1) / (NP + 1)) for i, z in enumerate(zz)}, fw={z: r4((np.sum(mx >= OB[i] - 1e-9) + 1) / (NP + 1)) for i, z in enumerate(zz)}); say('우연(여섯 칸 함께)', O['perm']['six'])
    for z in V: V[z]['6'] = [O['perm'][f'{nm}|fut']['fw'][z] for nm, _ in TMS]; V[z]['6six'] = O['perm']['six']['fw'][z]
    # ── ⑦ 고르는 일 자체: 하루 빼고 고르기 · 앞 날만 보고 고르기
    O['pick'] = {}
    def pick(cells, how):
        """cells = 함께 볼 칸들. 고른 기준 하나를 그 칸들에 같이 댐 → 합계(쉬지 않음 · 780 고정 · 고른 것)와 고른 기준"""
        D0 = sorted({r[0] for c in cells for r in CELL[c + ('close',)]}); val = {(c, r[0]): (r[1], r[2]) for c in cells for r in CELL[c + ('close',)]}; rc = [d for d in D0 if any((c, d) in val and val[c, d][0] is not None and val[c, d][1] is not None for c in cells)]
        def kept(d, z): return sum(0 if val[c, d][0] is not None and val[c, d][0] < -z else val[c, d][1] for c in cells if (c, d) in val and val[c, d][1] is not None)
        tot = [0., 0., 0.]; zs = []
        test = D0 if how == 'loo' else rc[5:]
        for d in test:
            tr = [q for q in D0 if q != d] if how == 'loo' else [q for q in D0 if q < d]; z = mid(Z, [sum(kept(q, w) for q in tr) for w in Z]); zs.append(z); tot[0] += kept(d, 1e9); tot[1] += kept(d, 780); tot[2] += kept(d, z)
        return dict(n=len(test), base=r4(tot[0]), fix=r4(tot[1]), got=r4(tot[2]), z=zs)
    for how in ('loo', 'fwd'):
        for c in SIX: O['pick'][f'{how}|{c[0]}|{c[1]}'] = pick([c], how)
        O['pick'][f'{how}|six'] = pick(SIX, how)
    for k, v in O['pick'].items(): say('고르기', k, v)
    # ── 금액 구간
    BIN = [('우리 쪽', -1e9, 0), ('500억까지', 0, 500), ('500~1,000억', 500, 1000), ('1,000~1,500억', 1000, 1500), ('1,500억 넘게', 1500, 1e9)]; O['bin'] = {}
    for nm, tg in SIX:
        q = [r for r in CELL[nm, tg, 'close'] if r[1] is not None and r[2] is not None]
        O['bin'][f'{nm}|{tg}'] = {b: dict(n=len(w), win=sum(x > 0 for x in w), sum=r4(sum(w)), avg=r4(np.mean(w)) if w else None) for b, lo, hi in BIN for w in [[r[2] for r in q if lo < -r[1] <= hi]]}; say('구간', nm, tg, O['bin'][f'{nm}|{tg}'])
    O['wait'] = {nm: {z: r4(10 / max(1e-9, np.mean([r[1] < -z for r in CELL[nm, 'fut', 'close'] if r[1] is not None]))) for z in zz} for nm, _ in TMS}
    O['V'] = V
    for z in sorted(V): say(z, V[z], '여섯 칸 합계', O['six'][z], '손실', O['lsix'][z])
    say('쉬지 않을 때 여섯 칸 합계', O['six_base'], '손실', O['lsix_base']); json.dump(O, open(os.path.join(a.out, 'ind.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), default=lambda v: v.item() if hasattr(v, 'item') else str(v)); say('끝')


if __name__ == '__main__': main()

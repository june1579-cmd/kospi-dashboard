# 연구 S-1229C — 선물 10시 규칙의 다섯 조건: 근거 검사와 1위 조합에 더했을 때(2026-12-29 사용자 요청). 정의·기준은 paper/research/backlog.json 의 pre(계산 전에 적음)
#   읽기만 한다: 주문 없음 · 한국투자·KRX·카카오 호출 없음 · 장부·에이전트·등록 장부·정해 둔 후보를 바꾸지 않음. 결과는 실행 결과물(cond5.json)로만 낸다.
#   덧붙임 1(2026-12-29 07:38, 첫 결과를 본 뒤 더한 확인 — 판단 기준에는 쓰지 않음): 크게 번 12-04 하루를 뺐을 때와 하루씩 뺐을 때의 범위 · 개인 매매와 '10시까지 이미 온 거리'(전날 종가·시가부터)의 상관 · 앞뒤 절반 · 그 거리가 긴 이력(263일)에서도 뒤의 값을 약하게 하나 · 이웃 검사에서 12-04 를 뺀 것.
#   python paper/research/cond5_1229.py --bars _bars/bars --pdata _pdata --flow _flow --theme _theme --deriv _deriv/deriv/data --out out
import argparse, csv, itertools, json, os, sys, time
from bisect import bisect_left, bisect_right
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
import numpy as np
from paper import a10c as C, a10lib as L, a10r as R, agents as A
from paper.after10 import TG, _cost, _won
from paper.core import Data, simulate

S = 60; T10 = L.T_SIG; END = R.END; r4 = R.r4; hm = R.hm; hms = lambda m: int(L.hms(m * 60)); RNG = np.random.default_rng(20261229)
NEW = ['쉬3', '늦1', '늦5', '나1', '나3', '나5']; TGS = [t[0] for t in TG]; MULT = {t[0]: t[2] for t in TG}
BASE = dict(rest=[], late=[], out=[], pull=None, back=None, stop=None, cut=None)
T_LATE = dict(C.T_LATE, **{'늦5': 101600}); C.T_LATE['늦5'] = 101600


def trade(J, tg, mult, c):
    """a10c.trade 와 같은 셈 + 나5(10:15 에 외국인 선물 누적이 10시보다 반대쪽이면 10:16 봉 시가에 나옴). 나5 가 없는 조합은 a10c.trade 와 모든 칸이 같아야 한다(아래에서 견줌)"""
    D = J.D; why = [k for k in c['rest'] if J.rest[k]] + [k for k in c['late'] if not J.late[k]]
    if why: return ['쉼', None, None, '·'.join(why), None, None]
    b, s = D.days[tg], D.s; t_in = max([L.T_IN] + [T_LATE[k] for k in c['late']]); i0, end = bisect_left(b.t, t_in), bisect_left(b.t, END[tg])
    if i0 >= end: return ['쉼', None, None, '봉 없음', None, None]
    raw, m_in = float(b.o[i0]), t_in // 10000 * 60 + t_in // 100 % 100; at = lambda t: min(max(bisect_left(b.t, t), i0 + 1), end)
    def pl_before(t):
        j = bisect_left(b.t, t); return None if j <= i0 or j >= len(b.t) else s * (float(b.c[j - 1]) / raw - 1) * 100
    def pl_min(m):
        j = bisect_right(b.t, int(L.hms(m * 60)) + 59) - 1; return None if j < i0 else s * (float(b.c[j]) / raw - 1) * 100
    ev = []
    if '나5' in c['out'] and J.n5 and t_in < 101600: ev.append((2 * at(101600), 0, '나5'))
    if '나1' in c['out'] and J.n1: ev.append((2 * at(102100), 1, '나1'))
    if '나2' in c['out']:
        p = pl_before(120000)
        if p is not None and p < 0.3: ev.append((2 * at(120000), 2, '나2'))
    if '나3' in c['out'] and J.n3:
        p = pl_before(102000)
        if p is not None and p < 0: ev.append((2 * at(102100), 3, '나3'))
    if '나4' in c['out'] and J.n4 and t_in < 101000: ev.append((2 * at(101100), 4, '나4'))
    if c['pull']:
        j = L.pull_bar(b.t, b.h, b.l, i0, s, c['pull'])
        if j is not None: ev.append((2 * min(j + 1, end), 5, '꺾임'))
    if c['back']:
        m = C.back_min(J, c['back'], m_in)
        if m is not None: ev.append((2 * at(L.out_after_minute(m, END[tg])), 6, '외국인 반대'))
    if c['cut'] is not None:
        m = C.cut_min(J, c['cut'] if isinstance(c['cut'], dict) else C.CUTS[tg][c['cut']], m_in, pl_min)
        if m is not None: ev.append((2 * at(L.out_after_minute(m, END[tg])), 7, '손절(반대 계약)'))
    ev = sorted(e for e in ev if e[0] < 2 * end); r = simulate(b, s, t_in, int(b.t[ev[0][0] // 2]) if ev else END[tg])
    if r is None: return ['쉼', None, None, '봉 없음', None, None]
    return ['거래', hm(r['t_in']), hm(r['t_out']), '·'.join(e[2] for e in ev if e[0] == ev[0][0]) if ev else '종가', r4(r['net']), _won(b, r, s, mult)]


def judge(X, d):
    fl, sub = A.a10_flow(X, d)
    if fl is None or not len(fl[0]): return None
    v0 = L.sig_at(fl[0], fl[1], stale=L.STALE_SUB if sub else L.STALE_SIG)
    if not v0: return None
    s = 1 if v0 > 0 else -1; D = R.Dy(X, d, s, fl); J = C.Judge(D, sub); v = D.move('', 'F', T10, 615 * S, R.ST10, R.STT)
    J.v15, J.n5 = v, v is not None and v < 0; J.late['늦5'] = not J.n5; J.v20 = D.move('', 'F', T10, 620 * S, R.ST10, R.STT); J.v0, J.d = v0, d
    J.p30 = D.move('_money', 'kospi_개인', R.T0930, T10); J.p05 = D.level('_money', 'kospi_개인', 605 * S); J.p20 = D.move('_money', 'kospi_개인', T10, 620 * S, R.ST10, R.STT)
    return J


def fw(b, s, t, te=None):
    """t 뒤 첫 봉 시가에서 종가(또는 te 뒤 첫 봉 시가)까지의 우리 쪽 등락 %(비용 없음)"""
    i = bisect_left(b.t, t)
    if i >= len(b.t): return None
    if te is None: e = float(b.c[-1])
    else:
        j = bisect_left(b.t, te); e = float(b.o[j]) if j < len(b.t) else float(b.c[-1])
    return s * (e / float(b.o[i]) - 1) * 100


def stat(rows, base=None):
    x = [r for r in rows if r[4] is not None]; n = [r[4] for r in x]
    o = dict(n=len(n), win=sum(v > 0 for v in n), sum=r4(sum(n)), lsum=r4(sum(v for v in n if v < 0)), worst=r4(min(n)) if n else None, won=int(sum(r[5] for r in x)))
    if base is not None:
        z = [(a[4] or 0.0, b[4] or 0.0, a[4], b[4]) for a, b in zip(rows, base)]      # (새, 앞)
        o.update(ds=r4(sum(a - b for a, b, *_ in z)), chg=sum(abs(a - b) > 1e-9 or (p is None) != (q is None) for a, b, p, q in z), better=sum(a - b > 1e-9 for a, b, *_ in z), worse=sum(b - a > 1e-9 for a, b, *_ in z))
    return o


def perm_p(x, hit, n=20000):
    """걸린 날의 평균이 이만큼 낮을 확률(걸린 날 수를 그대로 두고 날을 섞음)"""
    x = np.asarray(x, float); hit = np.asarray(hit, bool); k = int(hit.sum())
    if k == 0 or k == len(x): return None
    ob = x[hit].mean() - x[~hit].mean(); idx = np.argsort(RNG.random((n, len(x))), axis=1)[:, :k]; a = x[idx]; m1 = a.mean(1); m0 = (x.sum() - a.sum(1)) / (len(x) - k)
    return round(float((np.sum(m1 - m0 <= ob + 1e-12) + 1) / (n + 1)), 4)


def main():
    ap = argparse.ArgumentParser()
    for q in ('bars', 'pdata', 'flow', 'theme', 'deriv'): ap.add_argument('--' + q, required=True)
    ap.add_argument('--out', default='out'); a = ap.parse_args(); t0 = time.time(); say = lambda *x: print(f'[{time.time() - t0:5.0f}초]', *x, flush=True)
    X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv); say('자료 읽음'); O = dict(study='S-1229C')
    JD = [j for j in (judge(X, d) for d in sorted(X.B['fut']) if A.A10_FROM <= d <= '2026-12-28') if j]; DS = [j.d for j in JD]; say('날', len(JD), DS[0], '~', DS[-1])
    use = {tg: [j for j in JD if (tg != 'sam' or j.D.s > 0) and j.D.days[tg] is not None] for tg in TGS}
    # ── 맞나 확인: a10c.trade(정식) · a10r(정식)와 견줌
    n = bad = 0
    for tg in TGS:
        for j in use[tg]:
            for c in C.ROWS[tg]:
                n += 1; z = trade(j, tg, MULT[tg], c); y = C.trade(j, tg, MULT[tg], c); bad += z != y
            for k in ([], ['쉬3'], ['늦1'], ['나1'], ['나3'], ['쉬3', '늦1', '나1', '나3']):
                c = dict(BASE, rest=[q for q in k if q[0] == '쉬'], late=[q for q in k if q[0] == '늦'], out=[q for q in k if q[0] == '나']); n += 1; bad += trade(j, tg, MULT[tg], c) != C.trade(j, tg, MULT[tg], c)
    off = json.load(open(os.path.join(ROOT, 'docs', 'paper', 'data', 'a10r.json'), encoding='utf-8')); od = {q['d']: q for q in off['days']}; oc = {q['d']: q for q in off['combo']['days']}; n2 = b2 = 0
    for tg in TGS:
        for j in use[tg]:
            q = od[j.d]
            for k in ('쉬3', '늦1', '나1', '나3'):
                z = trade(j, tg, MULT[tg], dict(BASE, rest=[k] if k[0] == '쉬' else [], late=[k] if k[0] == '늦' else [], out=[k] if k[0] == '나' else [])); y = q['c'][k][tg]; n2 += 1; b2 += (None if z[4] is None else [z[4], z[5]]) != y
            z = trade(j, tg, MULT[tg], C.COMBOS[tg][0]); n2 += 1; b2 += list(z) != list(oc[j.d]['r'][tg][0])
    O['chk'] = dict(same_trade=[n, bad], same_official=[n2, b2]); say('정식과 견준 칸', n, '다른 칸', bad, '· 웹판 기록과', n2, b2)
    if bad or b2: raise SystemExit('정식과 다름 — 멈춤')
    # ── 날마다의 값과 결과
    one = lambda k: dict(BASE, rest=[k] if k[0] == '쉬' else [], late=[k] if k[0] == '늦' else [], out=[k] if k[0] == '나' else [])
    def plus(tg, ks):
        q = C.COMBOS[tg][0]; return dict(q, rest=q['rest'] + [k for k in ks if k[0] == '쉬'], late=q['late'] + [k for k in ks if k[0] == '늦'], out=q['out'] + [k for k in ks if k[0] == '나'])
    O['days'] = []
    for j in JD:
        e = dict(d=j.d, s=j.D.s, v0=int(round(j.v0)), sub=int(bool(j.sub)), v15=j.v15, v20=j.v20, p30=j.p30, p05=j.p05, p20=j.p20, hit={'쉬3': int(j.rest['쉬3']), '늦1': None if j.p05 is None else int(not j.late['늦1']), '늦5': int(j.n5), '나5': int(j.n5), '나1': None if j.p20 is None else int(j.n1), '나3': None}, t={})
        if j.p30 is None: e['hit']['쉬3'] = None
        for tg in TGS:
            if j not in use[tg]: continue
            b = j.D.days[tg]; p20 = j.D.pl(tg, 102000); e['t'][tg] = dict(base=trade(j, tg, MULT[tg], BASE)[4:], one={k: trade(j, tg, MULT[tg], one(k)) for k in NEW}, top=trade(j, tg, MULT[tg], C.COMBOS[tg][0]), plus={k: trade(j, tg, MULT[tg], plus(tg, [k])) for k in NEW},
                pl15=None if j.D.pl(tg, 101500) is None else round(j.D.pl(tg, 101500), 3), pl20=None if p20 is None else round(p20, 3), f01=r4(fw(b, j.D.s, 100100)), f06=r4(fw(b, j.D.s, 100600)), f16=r4(fw(b, j.D.s, 101600)), f21=r4(fw(b, j.D.s, 102100)), n3=int(j.n3 and p20 is not None and p20 < 0))
        e['hit']['나3'] = e['t']['fut']['n3']; O['days'].append(e)
    # ── 비교: 종가까지 · 하나씩 · 1위 · 1위 + 하나씩 · 1위 + 64가지
    O['cmp'] = {}; RES = {}
    for tg in TGS:
        J = use[tg]; base = [trade(j, tg, MULT[tg], BASE) for j in J]; top = [trade(j, tg, MULT[tg], C.COMBOS[tg][0]) for j in J]; q = dict(base=stat(base), top=stat(top, base), one={}, sub={})
        for k in NEW: q['one'][k] = stat([trade(j, tg, MULT[tg], one(k)) for j in J], base)
        for r in range(0, 7):
            for ks in itertools.combinations(NEW, r): q['sub']['+'.join(ks) or '-'] = stat([trade(j, tg, MULT[tg], plus(tg, list(ks))) for j in J], top); RES[tg, ks] = None
            for ks in itertools.combinations(NEW, r): q.setdefault('sub0', {})['+'.join(ks) or '-'] = stat([trade(j, tg, MULT[tg], dict(BASE, rest=[k for k in ks if k[0] == '쉬'], late=[k for k in ks if k[0] == '늦'], out=[k for k in ks if k[0] == '나'])) for j in J], base)
        O['cmp'][tg] = q
        say(tg, '종가까지', q['base']['sum'], '· 1위', q['top']['sum'], '·', {k: q['one'][k]['sum'] for k in NEW}, '· 1위+', {k: q['sub'][k]['sum'] for k in NEW})
    # ── (가) 걸린 뒤의 값
    O['after'] = {}
    F = {'쉬3': 'f01', '늦1': 'f06', '늦5': 'f16', '나5': 'f16', '나1': 'f21', '나3': 'f21'}; V = {'쉬3': 'p30', '늦1': 'p05', '늦5': 'v15', '나5': 'v15', '나1': 'p20', '나3': 'v20'}
    for tg in TGS:
        O['after'][tg] = {}
        for k in NEW:
            rows = [(q['t'][tg][F[k]], q['t'][tg]['n3'] if k == '나3' else q['hit'][k], q[V[k]]) for q in O['days'] if tg in q['t'] and q['hit'][k] is not None]; x = np.array([r[0] for r in rows]); h = np.array([bool(r[1]) for r in rows]); v = np.array([r[2] for r in rows], float)
            rk = lambda z: np.argsort(np.argsort(z)).astype(float); rho = float(np.corrcoef(rk(x), rk(v))[0, 1]) if len(x) > 2 else None; pr = np.array([np.corrcoef(RNG.permutation(rk(x)), rk(v))[0, 1] for _ in range(5000)]) if len(x) > 2 else None
            O['after'][tg][k] = dict(n=len(x), hit=int(h.sum()), m1=r4(x[h].mean()) if h.any() else None, m0=r4(x[~h].mean()) if (~h).any() else None, neg1=int((x[h] < 0).sum()), neg0=int((x[~h] < 0).sum()), p=perm_p(x, h), rho=r4(rho), rho_p=r4((np.sum(pr >= rho) + 1) / 5001))
    say('걸린 뒤', json.dumps(O['after']['fut'], ensure_ascii=False))
    O['after_loo'] = {}
    for tg in TGS:
        for k in NEW:
            rows = [(q['d'], q['t'][tg][F[k]], bool(q['t'][tg]['n3'] if k == '나3' else q['hit'][k])) for q in O['days'] if tg in q['t'] and q['hit'][k] is not None]; df = lambda z: (lambda a, b: None if not a or not b else np.mean(a) - np.mean(b))([x for d, x, h in z if h], [x for d, x, h in z if not h])
            lo = {d: df([r for r in rows if r[0] != d]) for d, *_ in rows}; v = {d: x for d, x in lo.items() if x is not None}; z = [r for r in rows if r[0] != '2026-12-04']
            O['after_loo'][f'{tg}|{k}'] = dict(all=r4(df(rows)), no1204=r4(df(z)), p1204=perm_p([x for d, x, h in z], [h for d, x, h in z]), lo=r4(min(v.values())), hi=r4(max(v.values())), first=r4(df([r for r in rows if r[0] < '2026-12-14']) or 0), second=r4(df([r for r in rows if r[0] >= '2026-12-14']) or 0))
    for k, v in O['after_loo'].items(): say('하루 빼기', k, v)
    # 개인 매매와 이미 온 거리(우리 쪽 %): 전날 종가 → 10:00 · 시가 → 10:00 · 09:30 → 10:00
    Z = []
    for j in JD:
        if j.p30 is None: continue
        b = j.D.days['fut']; pc = X.B['fut'].get(X.prev.get(j.d)); pc = None if pc is None else (lambda c: float(pc[pc['code'] == c].sort_values('t')['c'].iloc[-1]))(pc.groupby('code')['v'].sum().idxmax()); u = float(b.at(100000)); Z.append(dict(d=j.d, p30=j.p30, p05=j.p05, p20=j.p20, prev=None if not pc else j.D.s * (u / pc - 1) * 100, open=j.D.s * (u / float(b.o[0]) - 1) * 100, m30=j.D.s * (u / float(b.at(93000)) - 1) * 100, fwd=fw(b, j.D.s, 100100)))
    O['moved'] = Z; cr = lambda a, b, z: r4(np.corrcoef([q[a] for q in z], [q[b] for q in z])[0, 1]); z = [q for q in Z if q['prev'] is not None]
    O['moved_corr'] = {f'{a} ↔ {b}': cr(a, b, z) for a in ('p30', 'p05', 'p20') for b in ('prev', 'open', 'm30', 'fwd')}; O['moved_corr'].update({f'{b} ↔ fwd': cr(b, 'fwd', z) for b in ('prev', 'open', 'm30')}); say('이미 온 거리', O['moved_corr'])
    # ── (나) 이웃
    def mv(j, sfx, col, t0, t1): return j.D.move(sfx, col, t0, t1, R.ST10, R.ST10 if t1 == T10 else R.STT)
    def lv(j, T): return j.D.level('_money', 'kospi_개인', T)
    def net(j, tg, t_in, t_out): q = simulate(j.D.days[tg], j.D.s, t_in, t_out); return None if q is None else r4(q['net'])
    O['near'] = {}
    for tg in TGS:
        J = use[tg]; b0 = {j.d: net(j, tg, L.T_IN, END[tg]) for j in J}; N = {}
        def total(f): v = [f(j) for j in J]; return dict(sum=r4(sum(q for q in v if q is not None)), n=sum(q is not None for q in v), win=sum(q is not None and q > 0 for q in v), chg=sum(q != b0[j.d] for q, j in zip(v, J)))
        def opp(T): return lambda j: (lambda v: v is not None and v < 0)(mv(j, '', 'F', T10, T * S))
        def popp(T): return lambda j: (lambda v: v is not None and v < 0)(mv(j, '_money', 'kospi_개인', T10, T * S))
        N['나5'] = {hm(hms(T)): total(lambda j: net(j, tg, L.T_IN, hms(T + 1)) if opp(T)(j) else b0[j.d]) for T in range(602, 641)}
        N['늦5'] = {hm(hms(T)): total(lambda j: None if opp(T)(j) else net(j, tg, hms(T + 1), END[tg])) for T in range(602, 641)}
        N['늦0'] = {hm(hms(T)): total(lambda j: net(j, tg, hms(T + 1), END[tg])) for T in range(600, 641)}      # 견줄 것: 조건 없이 그 시각에 늦게 들어감
        N['쉬3'] = {f'{hm(hms(t0))}|{z}': total(lambda j: (lambda v: None if v is not None and v < -z else b0[j.d])(mv(j, '_money', 'kospi_개인', t0 * S, T10))) for t0 in (555, 560, 565, 570, 575, 580, 585, 590) for z in range(0, 2001, 100)}
        N['쉬3']['09:30|780'] = total(lambda j: (lambda v: None if v is not None and v < -780 else b0[j.d])(mv(j, '_money', 'kospi_개인', 570 * S, T10)))
        N['늦1'] = {hm(hms(T)): total(lambda j: (lambda v: net(j, tg, hms(T + 1), END[tg]) if v is None or v > 0 else None)(lv(j, T * S))) for T in range(601, 621)}
        N['나1'] = {hm(hms(T)): total(lambda j: net(j, tg, L.T_IN, hms(T + 1)) if popp(T)(j) else b0[j.d]) for T in range(602, 641)}
        N['나3'] = {hm(hms(T)): total(lambda j: net(j, tg, L.T_IN, hms(T + 1)) if opp(T)(j) and (lambda p: p is not None and p < 0)(j.D.pl(tg, hms(T))) else b0[j.d]) for T in range(602, 641)}
        N['손실만'] = {hm(hms(T)): total(lambda j: net(j, tg, L.T_IN, hms(T + 1)) if (lambda p: p is not None and p < 0)(j.D.pl(tg, hms(T))) else b0[j.d]) for T in range(602, 641)}      # 견줄 것: 외국인 조건 없이 손실이면 나오기
        O['near'][tg] = dict(base=r4(sum(b0.values())), g=N)
        J = [j for j in use[tg] if j.d != '2026-12-04']; N = {}      # 크게 번 12-04 를 뺀 이웃(덧붙임 1)
        N['나5'] = {hm(hms(T)): total(lambda j: net(j, tg, L.T_IN, hms(T + 1)) if opp(T)(j) else b0[j.d]) for T in range(602, 641)}
        N['나1'] = {hm(hms(T)): total(lambda j: net(j, tg, L.T_IN, hms(T + 1)) if popp(T)(j) else b0[j.d]) for T in range(602, 641)}
        N['나3'] = {hm(hms(T)): total(lambda j: net(j, tg, L.T_IN, hms(T + 1)) if opp(T)(j) and (lambda p: p is not None and p < 0)(j.D.pl(tg, hms(T))) else b0[j.d]) for T in range(602, 641)}
        N['늦1'] = {hm(hms(T)): total(lambda j: (lambda v: net(j, tg, hms(T + 1), END[tg]) if v is None or v > 0 else None)(lv(j, T * S))) for T in range(601, 621)}
        N['쉬3'] = {f'09:30|{z}': total(lambda j: (lambda v: None if v is not None and v < -z else b0[j.d])(mv(j, '_money', 'kospi_개인', 570 * S, T10))) for z in range(0, 2001, 100)}
        O['near'][tg].update(base_x=r4(sum(b0[j.d] for j in J)), gx=N)
    # ── (다) 하루 전체로 넓힘 · (라) 개인 매매와 값
    FD = [d for d in sorted(X.B['fut']) if d >= '2026-11-26' and d <= '2026-12-28']; fut = {}; W = []; C30 = []
    def asof(q, T, st):
        return None if q is None or not len(q[0]) else L.sig_at(q[0], q[1], T, st)
    for d in FD:
        b = R._day(X, 'fut', d); fl, sub = A.a10_flow(X, d); pq = X.flowx(d, '_money', 'kospi_개인'); fq = X.flowx(d, '_money', 'kospi_외국인')
        if b is None or fl is None: continue
        o = lambda T: (lambda i: float(b.o[i]) if i < len(b.t) else None)(bisect_left(b.t, hms(T))); ce = float(b.c[-1]); st = L.STALE_SUB if sub else L.STALE_SIG
        for T in range(570, 871, 5):
            v = asof(fl, T * S, st)
            if not v: continue
            s = 1 if v > 0 else -1; e = dict(d=d, T=T, s=s)
            for h in (15, 20):
                w = asof(fl, (T + h) * S, st); p = o(T + h + 1); q = o(T + 1); e[f'f{h}'] = None if w is None else s * (w - v); e[f'l{h}'] = None if p is None or q is None else s * (o(T + h) / q - 1) * 100
                if p is not None: x60 = o(T + h + 61); e[f'c{h}'] = s * (ce / p - 1) * 100; e[f'h{h}'] = None if x60 is None else s * (x60 / p - 1) * 100
            r0, r1, r2 = asof(pq, (T - 30) * S, R.STT), asof(pq, T * S, R.STT), asof(pq, (T + 20) * S, R.STT); p1 = o(T + 1); x1 = o(T + 61)
            e['p30'] = None if r0 is None or r1 is None else s * (r1 - r0); e['p0'] = None if r1 is None else s * r1; e['p20'] = None if r2 is None or r1 is None else s * (r2 - r1); g0 = o(T - 30); e['m30'] = None if g0 is None or p1 is None else s * (o(T) / g0 - 1) * 100
            if p1 is not None: e['c0'] = s * (ce / p1 - 1) * 100; e['h0'] = None if x1 is None else s * (x1 / p1 - 1) * 100
            W.append(e)
        for T in range(540, 930, 30):
            z = [asof(q, U * S, R.STT) if q is not None else None for q in (pq, fq, fl) for U in (T, T + 30)]; p0, p1, p2 = o(T), o(T + 30), o(T + 60)
            if p0 is None or p1 is None: continue
            C30.append(dict(d=d, T=T, dp=None if z[0] is None or z[1] is None else z[1] - z[0], df=None if z[2] is None or z[3] is None else z[3] - z[2], dq=None if z[4] is None or z[5] is None else z[5] - z[4], r=(p1 / p0 - 1) * 100, r2=None if p2 is None or T + 60 > 945 else (p2 / p1 - 1) * 100, rc=(ce / p1 - 1) * 100))
    def boot(rows, key, hit, n=10000):
        """걸린 때 − 안 걸린 때의 평균 차이와, 날을 통째로 뽑은 95% 범위"""
        q = [(r['d'], r[key], hit(r)) for r in rows if r.get(key) is not None and hit(r) is not None]; ds = sorted({r[0] for r in q}); ix = {d: i for i, d in enumerate(ds)}; M = np.zeros((len(ds), 4))
        for d, x, h in q: M[ix[d], 0 if h else 2] += x; M[ix[d], 1 if h else 3] += 1
        t = M.sum(0)
        if not t[1] or not t[3]: return None
        w = RNG.multinomial(len(ds), np.ones(len(ds)) / len(ds), size=n) @ M; ok = (w[:, 1] > 0) & (w[:, 3] > 0); df = w[ok, 0] / w[ok, 1] - w[ok, 2] / w[ok, 3]
        return dict(days=len(ds), n1=int(t[1]), n0=int(t[3]), m1=r4(t[0] / t[1]), m0=r4(t[2] / t[3]), diff=r4(t[0] / t[1] - t[2] / t[3]), lo=r4(np.quantile(df, .025)), hi=r4(np.quantile(df, .975)))
    no = lambda k, f: (lambda r: None if r.get(k) is None else f(r[k])); G = {}
    for nm, k, f, fwd in (('외국인 15분 반대', 'f15', lambda v: v < 0, ('h15', 'c15')), ('외국인 20분 반대', 'f20', lambda v: v < 0, ('h20', 'c20')), ('개인 30분 반대쪽 780억', 'p30', lambda v: v < -780, ('h0', 'c0')), ('개인 30분 반대쪽(크기 상관없이)', 'p30', lambda v: v < 0, ('h0', 'c0')), ('개인 누적이 반대쪽', 'p0', lambda v: v < 0, ('h0', 'c0')), ('개인 20분 반대쪽', 'p20', lambda v: v < 0, ('h20', 'c20'))):
        for key in fwd: G[f'{nm} → {"60분 뒤" if key[0] == "h" else "장 끝"}'] = boot(W, key, no(k, f))
        for key in fwd: G[f'{nm} → {"60분 뒤" if key[0] == "h" else "장 끝"} (09:45~10:15 만)'] = boot([r for r in W if 585 <= r['T'] <= 615], key, no(k, f))
        for key in fwd: G[f'{nm} → {"60분 뒤" if key[0] == "h" else "장 끝"} (10:30 뒤만)'] = boot([r for r in W if r['T'] >= 630], key, no(k, f))
    f3 = lambda r: None if r.get('f20') is None or r.get('l20') is None else r['f20'] < 0 and r['l20'] < 0; l3 = lambda r: None if r.get('l20') is None else r['l20'] < 0
    for key in ('h20', 'c20'): G[f'외국인 20분 반대이고 손실 → {"60분 뒤" if key[0] == "h" else "장 끝"}'] = boot(W, key, f3); G[f'손실이기만 → {"60분 뒤" if key[0] == "h" else "장 끝"}'] = boot(W, key, l3); G[f'손실인 때 가운데 외국인 반대 → {"60분 뒤" if key[0] == "h" else "장 끝"}'] = boot([r for r in W if l3(r)], key, no('f20', lambda v: v < 0))
    O['wide'] = G; O['wide_loo'] = {}
    for nm, k, f, key in (('외국인 15분 반대 → 장 끝', 'f15', lambda v: v < 0, 'c15'), ('외국인 20분 반대 → 장 끝', 'f20', lambda v: v < 0, 'c20'), ('개인 30분 반대쪽 780억 → 60분 뒤', 'p30', lambda v: v < -780, 'h0'), ('개인 30분 반대쪽 780억 → 장 끝', 'p30', lambda v: v < -780, 'c0'), ('개인 누적이 반대쪽 → 장 끝', 'p0', lambda v: v < 0, 'c0'), ('개인 20분 반대쪽 → 장 끝', 'p20', lambda v: v < 0, 'c20')):
        q = [r for r in W if r.get(key) is not None and r.get(k) is not None]; ds = sorted({r['d'] for r in q}); df = lambda z: float(np.mean([r[key] for r in z if f(r[k])]) - np.mean([r[key] for r in z if not f(r[k])])); v = {d: df([r for r in q if r['d'] != d]) for d in ds}
        O['wide_loo'][nm] = dict(all=r4(df(q)), no1204=boot([r for r in q if r['d'] != '2026-12-04'], key, no(k, f)), lo=[min(v, key=v.get), r4(min(v.values()))], hi=[max(v, key=v.get), r4(max(v.values()))]); say('하루 빼기(넓힘)', nm, O['wide_loo'][nm])
    for k, v in G.items(): say('넓힘', k, v)
    def corr(rows, x, y, n=5000):
        q = [(r['d'], r[x], r[y]) for r in rows if r.get(x) is not None and r.get(y) is not None]; ds = sorted({r[0] for r in q}); ix = {d: i for i, d in enumerate(ds)}; M = np.zeros((len(ds), 6))
        for d, u, v in q: M[ix[d]] += [1, u, v, u * u, v * v, u * v]
        def rr(t): return (t[..., 0] * t[..., 5] - t[..., 1] * t[..., 2]) / np.sqrt((t[..., 0] * t[..., 3] - t[..., 1] ** 2) * (t[..., 0] * t[..., 4] - t[..., 2] ** 2))
        w = RNG.multinomial(len(ds), np.ones(len(ds)) / len(ds), size=n) @ M; z = rr(w); return dict(days=len(ds), n=len(q), r=r4(rr(M.sum(0))), lo=r4(np.quantile(z, .025)), hi=r4(np.quantile(z, .975)))
    O['corr'] = {'개인 코스피 30분 ↔ 같은 30분 선물 등락': corr(C30, 'dp', 'r'), '외국인 코스피 30분 ↔ 같은 30분 선물 등락': corr(C30, 'df', 'r'), '외국인 선물 30분 ↔ 같은 30분 선물 등락': corr(C30, 'dq', 'r'), '개인 코스피 30분 → 다음 30분': corr(C30, 'dp', 'r2'), '외국인 코스피 30분 → 다음 30분': corr(C30, 'df', 'r2'), '외국인 선물 30분 → 다음 30분': corr(C30, 'dq', 'r2'),
                 '개인 코스피 30분 → 장 끝': corr(C30, 'dp', 'rc'), '외국인 선물 30분 → 장 끝': corr(C30, 'dq', 'rc'), '선물 등락 30분 → 다음 30분': corr(C30, 'r', 'r2'), '개인 코스피 30분 ↔ 외국인 선물 30분': corr(C30, 'dp', 'dq')}
    x = [(j.p30, j.D.s * (float(j.D.days['fut'].at(100000)) / float(j.D.days['fut'].at(93000)) - 1) * 100) for j in JD if j.p30 is not None]; O['p30_px'] = [[round(u, 1), round(v, 3)] for u, v in x]; O['corr']['09:30~10:00 개인(우리 쪽) ↔ 같은 시간 선물(우리 쪽)'] = dict(n=len(x), r=r4(np.corrcoef([u for u, v in x], [v for u, v in x])[0, 1]))
    x = [(j.p20, j.D.s * (float(j.D.days['fut'].at(102000)) / float(j.D.days['fut'].at(100000)) - 1) * 100) for j in JD if j.p20 is not None]; O['p20_px'] = [[round(u, 1), round(v, 3)] for u, v in x]; O['corr']['10:00~10:20 개인(우리 쪽) ↔ 같은 시간 선물(우리 쪽)'] = dict(n=len(x), r=r4(np.corrcoef([u for u, v in x], [v for u, v in x])[0, 1]))
    for k, v in O['corr'].items(): say('상관', k, v)
    # 일별(긴 기간): 개인·외국인 순매수(억) ↔ 코스피 등락 · 다음 날 — KRX 원자료
    rd = lambda p: list(csv.DictReader(open(os.path.join(ROOT, p), encoding='utf-8-sig'))); K = {r['date']: float(r['kospi_chg_pct']) for r in rd('docs/data/market_daily.csv') if r['kospi_chg_pct'] not in ('', None)}; I = {r['date']: r for r in rd('money/data/inv_kospi.csv')}; Fd = {r['date']: r for r in rd('docs/data/fut_daily.csv')}
    ds = [d for d in sorted(I) if d in K]; cc = lambda u, v: r4(np.corrcoef(u, v)[0, 1]); g = lambda d, k: float(I[d][k]); O['daily'] = {}
    for nm, lo in (('2015년부터', '2015-01-01'), ('2024년부터', '2024-01-01'), ('2026년', '2026-01-01')):
        q = [d for d in ds if d >= lo]; r = np.array([K[d] for d in q]); O['daily'][nm] = dict(n=len(q), 개인=cc([g(d, '개인') for d in q], r), 외국인=cc([g(d, '외국인') for d in q], r), 개인_다음날=cc([g(d, '개인') for d in q[:-1]], r[1:]), 외국인_다음날=cc([g(d, '외국인') for d in q[:-1]], r[1:]), 개인반대부호=r4(np.mean([(g(d, '개인') > 0) != (K[d] > 0) for d in q])))
    q = [d for d in sorted(Fd) if d in K and Fd[d]['foreign_ct'] not in ('', None)]; O['daily']['외국인 선물(2024-10~)'] = dict(n=len(q), 같은날=cc([float(Fd[d]['foreign_ct']) for d in q], [K[d] for d in q]), 다음날=cc([float(Fd[d]['foreign_ct']) for d in q[:-1]], [K[d] for d in q[1:]]), 부호이어짐=r4(np.mean([(float(Fd[u]['foreign_ct']) > 0) == (float(Fd[v]['foreign_ct']) > 0) for u, v in zip(q, q[1:])])), 개인같은날=cc([float(Fd[d]['indiv_ct']) for d in q], [K[d] for d in q]))
    say('일별', json.dumps(O['daily'], ensure_ascii=False))
    # ── (마) 긴 이력(값만): 선물 1분봉이 있는 모든 날
    LD = []; FDALL = sorted(X.B['fut'])
    for d in FDALL:
        if d > '2026-12-28': continue
        b = R._day(X, 'fut', d)
        if b is None or len(b.t) < 200: continue
        at = lambda t: b.at(t); o = lambda t: (lambda i: float(b.o[i]) if i < len(b.t) else None)(bisect_left(b.t, t)); v = [at(93000), at(100000), o(100100), at(102000), o(102100), float(b.c[-1]), float(b.o[0]), at(101500), o(101600)]
        if any(q is None for q in v): continue
        g = X.B['fut'].get(X.prev.get(d)); cd = X.B['fut'][d].groupby('code')['v'].sum().idxmax(); g = None if g is None else g[g['code'] == cd].sort_values('t'); pc = float(g['c'].iloc[-1]) if g is not None and len(g) else None
        pl = R._prev_low(X, d); LD.append(dict(pv=None if pc is None else (v[1] / pc - 1) * 100, d=d, m30=(v[1] / v[0] - 1) * 100, mo=(v[1] / v[6] - 1) * 100, f=(v[5] / v[2] - 1) * 100, r20=(v[3] / v[2] - 1) * 100, f21=(v[5] / v[4] - 1) * 100, pl=pl))
    def day_ci(x, n=10000): x = np.asarray(x, float); z = x[RNG.integers(0, len(x), (n, len(x)))].mean(1); return dict(n=len(x), m=r4(x.mean()), lo=r4(np.quantile(z, .025)), hi=r4(np.quantile(z, .975)), pos=r4((x > 0).mean()))
    L0 = dict(n=len(LD), first=LD[0]['d'], last=LD[-1]['d']); sg = np.sign
    q = sorted(abs(r['m30']) for r in LD); cut = [q[int(len(q) * z)] for z in (.2, .4, .6, .8)]; L0['m30_cut'] = [r4(z) for z in cut]; L0['m30'] = {}
    for i in range(5):
        lo, hi = ([0] + cut)[i], (cut + [99])[i]; L0['m30'][f'{i + 1}/5 ({lo:.2f}~{hi:.2f}%)'] = day_ci([sg(r['m30']) * r['f'] for r in LD if lo <= abs(r['m30']) < hi and r['m30']])
    L0['m30_same_as_open'] = {'09:30→10:00 이 0.4% 넘게 우리 쪽(방향 = 시가→10:00 부호)': day_ci([sg(r['mo']) * r['f'] for r in LD if sg(r['mo']) * r['m30'] > .4]), '그 밖': day_ci([sg(r['mo']) * r['f'] for r in LD if sg(r['mo']) * r['m30'] <= .4])}
    L0['r20'] = {'10:20 에 손실 → 그 뒤(그 방향 그대로)': day_ci([sg(-r['r20']) * r['f21'] for r in LD if r['r20']]), '손실 0.3% 넘을 때': day_ci([sg(-r['r20']) * r['f21'] for r in LD if abs(r['r20']) > .3]), '상관': cc([r['r20'] for r in LD], [r['f21'] for r in LD])}
    up = [r for r in LD if r['pl'] is not None]; L0['pl'] = {'전날 저가보다 2.2% 넘게 위 → 매수했다면': day_ci([r['f'] for r in up if r['pl'] > 2.2]), '그 밖 → 매수했다면': day_ci([r['f'] for r in up if r['pl'] <= 2.2]), '전날 저가보다 2.2% 넘게 아래 → 매도했다면': day_ci([-r['f'] for r in up if r['pl'] < -2.2]) if sum(r['pl'] < -2.2 for r in up) > 2 else None}
    z = [r for r in LD if r['pv'] is not None]; q = sorted(abs(r['pv']) for r in z); cut = [q[int(len(q) * w)] for w in (.2, .4, .6, .8)]; L0['pv'] = {f'{i + 1}/5 ({([0] + cut)[i]:.2f}~{(cut + [99])[i]:.2f}%)': day_ci([sg(r['pv']) * r['f'] for r in z if ([0] + cut)[i] <= abs(r['pv']) < (cut + [99])[i] and r['pv']]) for i in range(5)}
    L0['pv_corr'] = dict(n=len(z), all=cc([r['pv'] for r in z], [r['f'] for r in z]), before=cc([r['pv'] for r in z if r['d'] < '2026-11-27'], [r['f'] for r in z if r['d'] < '2026-11-27']), since=cc([r['pv'] for r in z if r['d'] >= '2026-11-27'], [r['f'] for r in z if r['d'] >= '2026-11-27'])); L0['pv15'] = {'전날 종가보다 1.5% 넘게 온 쪽으로 들어갔다면': day_ci([sg(r['pv']) * r['f'] for r in z if abs(r['pv']) > 1.5]), '1.5% 안': day_ci([sg(r['pv']) * r['f'] for r in z if abs(r['pv']) <= 1.5 and r['pv']])}
    L0['pv_ci'] = (lambda a, b, n=5000: (lambda ix: [r4(np.quantile([np.corrcoef(a[i], b[i])[0, 1] for i in ix], w)) for w in (.025, .975)])(RNG.integers(0, len(a), (n, len(a)))))(np.array([r['pv'] for r in z]), np.array([r['f'] for r in z]))
    O['long'] = L0; say('긴 이력', json.dumps(L0, ensure_ascii=False))
    # ── 더한 조합의 우연 시험: 조건의 걸림(수급)을 날끼리 바꿔 끼움(1위 조합의 조건과 값은 그 날 그대로). 개인 코스피 기록이 없는 4일은 '값 없음'을 그 4일끼리만 바꾸지 않고 함께 섞는다
    SUB = [ks for r in range(0, 7) for ks in itertools.combinations(NEW, r)]; O['perm'] = {}
    ST = [(j.rest['쉬3'], j.late['늦1'], j.n5, j.n1, j.n3) for j in JD]; pos = {j.d: i for i, j in enumerate(JD)}
    for tg in TGS:
        J = use[tg]; cache = {}
        def val(j, st, ks):
            k = (j.d, st, ks)
            if k not in cache:
                keep = (j.rest['쉬3'], j.late['늦1'], j.n5, j.n1, j.n3, j.late['늦5']); j.rest['쉬3'], j.late['늦1'], j.n5, j.n1, j.n3 = st; j.late['늦5'] = not st[2]
                cache[k] = trade(j, tg, MULT[tg], plus(tg, list(ks)))[4] or 0.0; j.rest['쉬3'], j.late['늦1'], j.n5, j.n1, j.n3, j.late['늦5'] = keep
            return cache[k]
        real = np.array([sum(val(j, ST[pos[j.d]], ks) for j in J) for ks in SUB]); gain = real - real[0]; best = int(np.argmax(gain)); G2 = []; G1 = {k: [] for k in NEW}
        for _ in range(2000):
            o = RNG.permutation(len(JD)); z = np.array([sum(val(j, ST[o[pos[j.d]]], ks) for j in J) for ks in SUB]); z = z - z[0]; G2.append(z.max())
            for i, ks in enumerate(SUB):
                if len(ks) == 1: G1[ks[0]].append(z[i])
        O['perm'][tg] = dict(best='+'.join(SUB[best]) or '-', gain=r4(gain[best]), p=r4((np.sum(np.array(G2) >= gain[best] - 1e-9) + 1) / 2001), med=r4(np.median(G2)), better=int((gain > 1e-9).sum()), one={k: dict(gain=r4(gain[SUB.index((k,))]), p=r4((np.sum(np.array(G1[k]) >= gain[SUB.index((k,))] - 1e-9) + 1) / 2001)) for k in NEW}); say('우연', tg, O['perm'][tg])
    os.makedirs(a.out, exist_ok=True); json.dump(O, open(os.path.join(a.out, 'cond5.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), default=lambda v: v.item() if hasattr(v, 'item') else str(v)); say('끝')


if __name__ == '__main__': main()

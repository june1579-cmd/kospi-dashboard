# 연구 S-1229D — 10:09 결정에도 1위 조합·다섯 조건·손실 회피 조합을 똑같이 적용해 10:00 과 견줌(2026-12-29 사용자 요청 "10:09 으로도 비교 분석"). 정의·기준은 paper/research/backlog.json 의 pre(계산 전에 적음)
#   읽기만 한다: 주문 없음 · 한국투자·KRX·카카오 호출 없음 · 장부·에이전트·등록 장부·정해 둔 후보를 바꾸지 않음. 결과는 실행 결과물(x1009.json)로만 낸다. 셈은 정식 함수(paper/a10c · a10p · a10y)에 결정 시각만 바꿔 넣은 것.
#   python paper/research/x1009_1229.py --bars _bars/bars --pdata _pdata --flow _flow --theme _theme --deriv _deriv/deriv/data --out out
import argparse, json, os, sys, time
from bisect import bisect_left
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
import numpy as np
from paper import a10c as C, a10lib as L, a10p as P, a10r as R, a10y as Y, agents as A
from paper.after10 import TG
from paper.core import Data, simulate

S = 60; END = R.END; r4 = R.r4; hm = R.hm; hms = lambda m: int(L.hms(m * 60)); TGS = [t[0] for t in TG]; MULT = {t[0]: t[2] for t in TG}; LAST = '2026-12-28'; RNG = np.random.default_rng(20261229)
A9, B9 = L.TM9, L.Tm(L.T_SIG9, L.T_IN9, 0)                 # A = 규칙 전체를 9분 뒤로 · B = 방향·들어가는 시각·기준만 10:09, 나머지 시계 시각은 그대로
shift = lambda dt: L.TM0 if dt == 0 else L.Tm(L.T_SIG + 60 * dt, hms(601 + dt), dt)
IDS = Y.IDS


def st(rows, base=None):
    """[(a10c.trade 의 줄)] → 성적(base = 같은 날의 견줄 줄)"""
    x = [r for r in rows if r[4] is not None]; n = [r[4] for r in x]
    o = dict(n=len(n), win=sum(v > 0 for v in n), sum=r4(sum(n)), lsum=r4(sum(v for v in n if v < 0)), worst=r4(min(n)) if n else None, won=int(sum(r[5] for r in x)), day=len(rows))
    if base is not None:
        b = [r[4] for r in base if r[4] is not None]; z = [(a[4], c[4]) for a, c in zip(rows, base)]
        o.update(ds=r4(sum(n) - sum(b)), dl=r4(sum(v for v in n if v < 0) - sum(v for v in b if v < 0)), chg=sum((a is None) != (c is None) or (a is not None and abs(a - c) > 1e-9) for a, c in z), up=sum((a or 0) - (c or 0) > 1e-9 for a, c in z), dn=sum((c or 0) - (a or 0) > 1e-9 for a, c in z))
    return o


good = lambda q: q['chg'] >= 1 and q['ds'] >= 0 and q['dl'] >= 0 and (q['ds'] > 0 or q['dl'] > 0)


def perm_p(x, hit, n=20000):
    x = np.asarray(x, float); hit = np.asarray(hit, bool); k = int(hit.sum())
    if k == 0 or k == len(x): return None
    ob = x[hit].mean() - x[~hit].mean(); idx = np.argsort(RNG.random((n, len(x))), axis=1)[:, :k]; a = x[idx]; m1 = a.mean(1); m0 = (x.sum() - a.sum(1)) / (len(x) - k)
    return round(float((np.sum(m1 - m0 <= ob + 1e-12) + 1) / (n + 1)), 4)


def judge(X, d, tm):
    fl, sub = A.a10_flow(X, d, tm.sig)
    if fl is None or not len(fl[0]): return None
    v0 = L.sig_at(fl[0], fl[1], tm.sig, L.STALE_SUB if sub else L.STALE_SIG)
    if not v0: return None
    J = C.Judge(R.Dy(X, d, 1 if v0 > 0 else -1, fl, tm), sub); J.v0, J.d = v0, d; return J


# ── 조합 11,796,480가지의 합계(S-1227M 과 같은 재료: 쉬기 16 × 늦게 16 × 나오기 16 × 꺾임 6 × 외국인 반대 5 × 손절 12 × 반대 계약 손절 8)
SUB = [tuple(k for k in range(4) if g >> k & 1) for g in range(16)]
XK = [[f'나{k + 1}' for k in range(4)], [None] + [f'p{z:g}' for z in L.PULL], [None] + [f'b{z}' for z in L.BACK], [None] + [f's{z:g}' for z in P.STOPS], [None] + [f'c{i}' for i in range(7)]]
NX = 16 * 6 * 5 * 12 * 8


def table(e):
    """들어간 자리 하나의 자료 → 나오기 조합 46,080가지의 순수익"""
    last = len(e['e']) - 1; g = lambda k: last if k is None or k not in e['x'] else e['x'][k][0]; o = [g(k) for k in XK[0]]
    kn = np.array([min([last] + [o[k] for k in s]) for s in SUB]); a = [np.array([g(k) for k in q]) for q in XK[1:]]
    K = np.minimum(np.minimum(kn[:, None, None, None, None], a[0][None, :, None, None, None]), np.minimum(np.minimum(a[1][None, None, :, None, None], a[2][None, None, None, :, None]), a[3][None, None, None, None, :]))
    return np.array([q[2] for q in e['e']])[K].reshape(-1)


def universe(days, ds, tg):
    """→ 합계 [쉬기 16 × 늦게 16, 나오기 46,080]"""
    T = np.zeros((256, NX), np.float64)
    for d in ds:
        q = days[d]
        if tg not in q['t']: continue
        M = [None if e is None else table(e) for e in q['t'][tg]]; rs = [q['c'][f'쉬{k + 1}'][0] == 1 for k in range(4)]; lt = [q['c'][f'늦{k + 1}'][0] == 0 for k in range(4)]; no = [P.NO[f'늦{k + 1}'] for k in range(4)]
        for a, ga in enumerate(SUB):
            if any(rs[k] for k in ga): continue
            for b, gb in enumerate(SUB):
                if any(lt[k] for k in gb): continue
                e = max([0] + [no[k] for k in gb])
                if M[e] is not None: T[a * 16 + b] += M[e]
    return T


def ix(tg, c):
    """a10c 의 조합 하나 → universe 의 자리"""
    bit = lambda ks: sum(1 << (int(k[1]) - 1) for k in ks); z = [0 if not c['pull'] else 1 + L.PULL.index(c['pull']), 0 if not c['back'] else 1 + L.BACK.index(c['back']), 0 if not c['stop'] else 1 + P.STOPS.index(c['stop']), 0 if c['cut'] is None else 1 + c['cut']]
    return bit(c['rest']) * 16 + bit(c['late']), int(np.ravel_multi_index((bit(c['out']), *z), (16, 6, 5, 12, 8)))


def name(tg, u, x):
    n, p, b, s, w = np.unravel_index(x, (16, 6, 5, 12, 8)); r = [f'쉬{k + 1}' for k in SUB[u // 16]] + [f'늦{k + 1}' for k in SUB[u % 16]] + [f'나{k + 1}' for k in SUB[n]]
    return ' + '.join(r + ([f'꺾임 {L.PULL[p - 1]:g}%'] if p else []) + ([f'외국인 반대 {L.BACK[b - 1]}'] if b else []) + ([f'손절 {P.STOPS[s - 1]:g}%'] if s else []) + ([f'손절·{C.CUT_NM[w - 1]}'] if w else [])) or '종가까지'


def main():
    ap = argparse.ArgumentParser()
    for q in ('bars', 'pdata', 'flow', 'theme', 'deriv'): ap.add_argument('--' + q, required=True)
    ap.add_argument('--out', default='out'); a = ap.parse_args(); t0 = time.time(); say = lambda *x: print(f'[{time.time() - t0:5.0f}초]', *x, flush=True); os.makedirs(a.out, exist_ok=True)
    X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv); DS = [d for d in sorted(X.B['fut']) if A.A10_FROM <= d <= LAST]; say('자료 읽음', DS[0], '~', DS[-1], len(DS), '일'); O = dict(study='S-1229D', last=LAST)
    rd = lambda f: json.load(open(os.path.join(ROOT, 'docs', 'paper', 'data', f), encoding='utf-8'))
    T3 = {'10': L.TM0, 'A': A9, 'B': B9}; YD = {k: {d: q for d in DS if (q := Y.one_day(X, d, tm))} for k, tm in T3.items()}; CD = {k: {d: q for d in DS if (q := C.one_day(X, d, tm))} for k, tm in T3.items()}; PD = {k: {d: q for d in DS if (q := P.one_day(X, d, T3[k]))} for k in ('10', 'A')}
    say('날', {k: len(v) for k, v in YD.items()})
    # ── 맞나 확인: 10:00 은 웹판의 정식 기록과, 10:09 의 종가까지는 정식 10:09 기록과, 조합 고르기는 정해 둔 18줄과 견줌
    off = rd('a10r.json'); ap10 = rd('a10p.json'); af = rd('after10.json'); n = bad = 0; js = lambda v: json.loads(json.dumps(v))
    for q in off['add']['days']:
        if q['d'] in YD['10']: n += 1; bad += js(YD['10'][q['d']]['r']) != q['r']
    for q in off['combo']['days']:
        if q['d'] in CD['10']: n += 1; bad += js(CD['10'][q['d']]['r']) != q['r'] or js(CD['10'][q['d']]['b']) != q['b']
    for d, q in ap10['days'].items():
        if d in PD['10']: n += 1; bad += js(PD['10'][d]) != q
    n9 = b9 = 0
    for t in af['b']['targets']:
        for q in t['days']:
            if q['d'] <= LAST: n9 += 1; z = (YD['A'].get(q['d']) or {'r': {}})['r'].get(t['id']); b9 += z is None or abs(z['b'][4] - q['x']['close'][2]) > 1e-9; z = (YD['B'].get(q['d']) or {'r': {}})['r'].get(t['id']); b9 += z is None or abs(z['b'][4] - q['x']['close'][2]) > 1e-9
    np_ = bp = 0
    for k in ('10', 'A'):
        for d in CD[k]:
            for tg in CD[k][d]['r']:
                for i, z in enumerate(CD[k][d]['r'][tg]): np_ += 1; bp += P.pick(PD[k][d], tg, C.ROWS[tg][i], T3[k]) != z
    O['chk'] = dict(same10=[n, bad], base9=[n9, b9], pick=[np_, bp]); say('10:00 정식 기록과 견준 날', n, '다른 것', bad, '· 10:09 종가까지', n9, '다른 것', b9, '· 조합 고르기', np_, '다른 칸', bp)
    if bad or b9 or bp: raise SystemExit('정식과 다름 — 멈춤')
    # ── ① 두 시각 나란히: 종가까지 · 1위 · 하나씩 · 1위 + 하나씩
    def cmp_(D):
        o = {}
        for tg in TGS:
            q = [v['r'][tg] for v in D.values() if tg in v['r']]; b = [z['b'] for z in q]; t = [z['t'] for z in q]
            o[tg] = dict(base=st(b), top=st(t, b), one={k: st([z['o'][k] for z in q], b) for k in IDS}, plus={k: st([z['p'][k] for z in q], t) for k in IDS})
        return o
    O['cmp'] = {k: cmp_(D) for k, D in YD.items()}; O['days'] = {k: D for k, D in YD.items()}
    for k in T3:
        for tg in TGS: q = O['cmp'][k][tg]; say(k, tg, '종가까지', q['base']['n'], q['base']['win'], q['base']['sum'], q['base']['lsum'], '· 1위', q['top']['n'], q['top']['win'], q['top']['sum'], q['top']['lsum'], '· 1위+', {c: (z['n'], z['win'], z['sum'], z['lsum'], z['ds'], z['dl'], z['chg']) for c, z in q['plus'].items()}); say('     하나만', {c: (z['n'], z['win'], z['sum'], z['lsum']) for c, z in q['one'].items()})
    # 조건이 두 시각에서 같은 답을 내나(선물)
    O['agree'] = {}
    for c in IDS + ['쉬1', '쉬2', '쉬4', '나4', '늦2', '늦3', '늦4']:
        z = [(PD['10'][d]['c'][c][0], PD['A'][d]['c'][c][0], d) for d in PD['10'] if d in PD['A']]; O['agree'][c] = dict(n=sum(u is not None and v is not None for u, v, d in z), same=sum(u is not None and u == v for u, v, d in z), diff=[d for u, v, d in z if u is not None and v is not None and u != v], h10=[d for u, v, d in z if u == 1], hA=[d for u, v, d in z if v == 1])
    say('조건의 답이 같은 날', {c: (v['same'], v['n']) for c, v in O['agree'].items()})
    # ── ② 정해 둔 조합 10 · 손절 8
    O['rows'] = {}
    for tg in TGS:
        O['rows'][tg] = []
        for i, c in enumerate(C.ROWS[tg]):
            e = dict(k=i, nm=' + '.join(p[0] for p in C.parts(c, tg)) if not isinstance(c['cut'], dict) else '세 대상 공통 손절')
            for k in T3: q = [(v['r'][tg][i], ['거래', None, None, '', *v['b'][tg]]) for v in CD[k].values() if tg in v['r']]; e[k] = st([z for z, _ in q], [b for _, b in q])
            O['rows'][tg].append(e)
        for e in O['rows'][tg]: say(tg, e['k'] + 1, e['nm'], '| 10:00', e['10']['sum'], e['10']['lsum'], '| 10:09', e['A']['sum'], e['A']['lsum'], '| 시각 그대로', e['B']['sum'], e['B']['lsum'])
    # ── ③ 조합 전체에서의 자리
    O['uni'] = {}; ds18 = [d for d in DS if d <= '2026-12-24']
    for tg in TGS:
        U = {}; o = O['uni'][tg] = {}
        for nm, ds in (('18', ds18), ('19', DS)):
            for k in ('10', 'A'): U[k, nm] = universe({d: PD[k][d] for d in PD[k]}, [d for d in ds if d in PD[k]], tg)
        tot = U['10', '19'].size; o['n'] = tot; rk = lambda M, v: int((M > v + 1e-9).sum())
        for nm in ('18', '19'):
            q = o[nm] = {}
            for k in ('10', 'A'):
                M = U[k, nm]; i = int(M.argmax()); b = float(M[0, 0]); q[k] = dict(base=r4(b), max=r4(M.max()), best=name(tg, *divmod(i, NX)), better=round(float((M > b + 1e-9).mean()) * 100, 2), med=r4(np.median(M)))
            for k, z in (('10', 'A'), ('A', '10')): i = int(U[k, nm].argmax()); v = float(U[z, nm].reshape(-1)[i]); q[k]['in_other'] = dict(sum=r4(v), rank=rk(U[z, nm], v) + 1, pct=round(100 * rk(U[z, nm], v) / tot, 3))
            q['fixed'] = []
            for j, c in enumerate(C.COMBOS[tg]): u, x = ix(tg, c); q['fixed'].append(dict(k=j + 1, s10=r4(U['10', nm][u, x]), r10=rk(U['10', nm], U['10', nm][u, x]) + 1, sA=r4(U['A', nm][u, x]), rA=rk(U['A', nm], U['A', nm][u, x]) + 1))
            a1, a2 = U['10', nm].reshape(-1), U['A', nm].reshape(-1); f = lambda v: np.argsort(np.argsort(v, kind='stable'), kind='stable').astype(np.float64); s_ = RNG.choice(tot, 400000, replace=False); q['rho'] = r4(np.corrcoef(f(a1[s_]), f(a2[s_]))[0, 1])
            hi = np.argpartition(-a1, 1000)[:1000]; q['top1000'] = dict(sA_med=r4(np.median(a2[hi])), pct_med=round(float(np.median([(a2 > v + 1e-9).mean() for v in np.unique(a2[hi])[:200]])) * 100, 2), better=round(float((a2[hi] > a2[0] + 1e-9).mean()) * 100, 1))
        # 정해 둔 조합의 합계가 a10c 와 같은가
        for j, c in enumerate(C.COMBOS[tg]): u, x = ix(tg, c); assert abs(U['A', '19'][u, x] - (O['rows'][tg][j]['A']['sum'] or 0)) < 2e-3 and abs(U['10', '19'][u, x] - (O['rows'][tg][j]['10']['sum'] or 0)) < 2e-3, (tg, j, U['A', '19'][u, x], O['rows'][tg][j]['A']['sum'])
        for nm in ('18', '19'): say(tg, nm + '일', json.dumps({k: v for k, v in o[nm].items() if k != 'fixed'}, ensure_ascii=False)); say('    정해 둔 조합', [(q['k'], q['s10'], q['r10'], q['sA'], q['rA']) for q in o[nm]['fixed']])
        del U
    # ── ④ 결정 시각 31개(통째로 1분씩)
    O['scan'] = []
    for dt in range(31):
        tm = shift(dt); D = {d: q for d in DS if (q := Y.one_day(X, d, tm))}; q = cmp_(D); O['scan'].append(dict(dt=dt, tm=hm(hms(600 + dt)), days=len(D), cmp=q))
    O['scan_n'] = {}
    for tg in TGS:
        e = O['scan_n'][tg] = {}; f = lambda get: (lambda z: dict(chg=sum(v['chg'] >= 1 for v in z), good=sum(good(v) for v in z), up=sum(v['chg'] >= 1 and v['ds'] > 0 for v in z), less=sum(v['chg'] >= 1 and v['dl'] > 0 for v in z), ds=[v['ds'] for v in z], dl=[v['dl'] for v in z]))([get(s['cmp'][tg]) for s in O['scan']])
        e['top'] = f(lambda q: q['top']); e['one'] = {c: f(lambda q, c=c: q['one'][c]) for c in IDS}; e['plus'] = {c: f(lambda q, c=c: q['plus'][c]) for c in IDS}; short = lambda v: (v['chg'], v['good'], v['up'], v['less'])
        say(tg, '31개 시각 (바뀐 시각, 나아진 시각, 합계 는 시각, 손실 준 시각) 1위', short(e['top']), '· 하나만', {c: short(v) for c, v in e['one'].items()}, '· 1위+', {c: short(v) for c, v in e['plus'].items()})
    say('시각마다 선물 합계', [(s['tm'], s['cmp']['fut']['base']['sum'], s['cmp']['fut']['top']['sum'], s['cmp']['fut']['plus']['나3']['sum']) for s in O['scan']])
    # ── 교차 확인 판단(미리 정한 기준)
    O['verdict'] = {}
    for c in ['top'] + IDS:
        g = lambda k, tg: (O['cmp'][k][tg]['top'] if c == 'top' else O['cmp'][k][tg]['plus'][c]); ok = lambda q: q['ds'] >= 0 and q['dl'] > 0; z = O['scan_n']['fut']; z = z['top'] if c == 'top' else z['plus'][c]
        t = [sum(ok(g('A', tg)) for tg in TGS) >= 2, sum(ok(g('B', tg)) for tg in TGS) >= 2, z['chg'] >= 15 and sum(a >= 0 and b >= 0 for a, b, x in zip(z['ds'], z['dl'], [(s['cmp']['fut']['top'] if c == 'top' else s['cmp']['fut']['plus'][c])['chg'] for s in O['scan']]) if x >= 1) >= 0.8 * z['chg']]
        O['verdict'][c] = dict(t=[int(v) for v in t], A=[int(ok(g('A', tg))) for tg in TGS], B=[int(ok(g('B', tg))) for tg in TGS], v='10:09 에서도 확인' if all(t) else '일부만' if any(t) else '확인 안 됨')
    say('판단', json.dumps(O['verdict'], ensure_ascii=False))
    # ── 근거 검사 (가)·(나) 를 10:09 로(정의 A)
    def fw(b, s, t): i = bisect_left(b.t, t); return None if i >= len(b.t) else s * (float(b.c[-1]) / float(b.o[i]) - 1) * 100
    O['after'], O['near'] = {}, {}; MK = '_money'
    for key, tm in (('10', L.TM0), ('A', A9)):
        JD = [j for j in (judge(X, d, tm) for d in DS) if j]; F = {'쉬3': tm.tin, '늦1': tm.t(100600), '늦5': tm.t(101600), '나5': tm.t(101600), '나1': tm.t(102100), '나3': tm.t(102100)}; O['after'][key], O['near'][key] = {}, {}; T0 = tm.sig // 60
        for tg in TGS:
            J = [j for j in JD if (tg != 'sam' or j.D.s > 0) and j.D.days[tg] is not None]; O['after'][key][tg] = {}
            for c in IDS:
                rows = []
                for j in J:
                    x = fw(j.D.days[tg], j.D.s, F[c]); p20 = j.D.pl(tg, tm.t(102000)); v = dict(쉬3=lambda: j.D.move(MK, 'kospi_개인', tm.sec(R.T0930), tm.sec(R.T10)), 늦1=lambda: j.D.level(MK, 'kospi_개인', tm.sec(605 * S)), 나1=lambda: j.D.move(MK, 'kospi_개인', tm.sig, tm.sec(620 * S), R.ST10, R.STT), 나3=lambda: j.D.move('', 'F', tm.sig, tm.sec(620 * S), R.ST10, R.STT), 나5=lambda: j.v15, 늦5=lambda: j.v15)[c]()
                    if v is None or x is None: continue
                    h = dict(쉬3=j.rest['쉬3'], 늦1=not j.late['늦1'], 나1=j.n1, 나3=j.n3 and p20 is not None and p20 < 0, 나5=j.n5, 늦5=j.n5)[c]; rows.append((x, bool(h), j.d))
                x = np.array([r[0] for r in rows]); h = np.array([r[1] for r in rows]); O['after'][key][tg][c] = dict(n=len(x), hit=int(h.sum()), m1=r4(x[h].mean()) if h.any() else None, m0=r4(x[~h].mean()) if (~h).any() else None, diff=r4(x[h].mean() - x[~h].mean()) if h.any() and (~h).any() else None, p=perm_p(x, h), days=[r[2] for r in rows if r[1]])
            net = lambda j, t_in, t_out: (lambda q: None if q is None else r4(q['net']))(simulate(j.D.days[tg], j.D.s, t_in, t_out)); b0 = {j.d: net(j, tm.tin, END[tg]) for j in J}; bs = sum(b0.values()); N = {}
            tot_ = lambda f: r4(sum(q for q in (f(j) for j in J) if q is not None)); mv = lambda j, sfx, col, t: j.D.move(sfx, col, tm.sig, t * S, R.ST10, R.STT); neg = lambda v: v is not None and v < 0
            N['나5'] = [tot_(lambda j: net(j, tm.tin, hms(T + 1)) if neg(mv(j, '', 'F', T)) else b0[j.d]) for T in range(T0 + 2, T0 + 41)]; N['나1'] = [tot_(lambda j: net(j, tm.tin, hms(T + 1)) if neg(mv(j, MK, 'kospi_개인', T)) else b0[j.d]) for T in range(T0 + 2, T0 + 41)]
            N['나3'] = [tot_(lambda j: net(j, tm.tin, hms(T + 1)) if neg(mv(j, '', 'F', T)) and neg(j.D.pl(tg, hms(T))) else b0[j.d]) for T in range(T0 + 2, T0 + 41)]
            N['늦1'] = [tot_(lambda j: (lambda v: net(j, hms(T + 1), END[tg]) if v is None or v > 0 else None)(j.D.level(MK, 'kospi_개인', T * S))) for T in range(T0 + 1, T0 + 21)]
            N['쉬3'] = [tot_(lambda j: (lambda v: None if v is not None and v < -z else b0[j.d])(j.D.move(MK, 'kospi_개인', (T0 - 30) * S, tm.sig))) for z in range(0, 2001, 100)]
            O['near'][key][tg] = dict(base=r4(bs), n={c: [sum(q > bs + 1e-9 for q in v), len(v)] for c, v in N.items()}, g=N)
        say('근거', key, '선물', {c: (v['diff'], v['p'], v['hit'], v['n']) for c, v in O['after'][key]['fut'].items()}, '· 이웃', O['near'][key]['fut']['n'])
    json.dump(O, open(os.path.join(a.out, 'x1009.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), default=lambda v: v.item() if hasattr(v, 'item') else str(v)); json.dump(dict(p10=PD['10'], pA=PD['A'], cA=CD['A']), open(os.path.join(a.out, 'x1009_days.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), default=lambda v: v.item() if hasattr(v, 'item') else str(v)); say('끝')


if __name__ == '__main__': main()

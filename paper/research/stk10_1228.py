# 선물 10:00 매매법이 가장 잘 맞는 종목 찾기(연구 S-1228A · 2026-12-28 사용자 요청) — 계산 전 약속은 s1228a_prereg.json. 읽기만: 저장·주문·알림 없음
import argparse, glob, itertools, json, os, random, re, sys, time
from multiprocessing import Pool
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
NC, NK = 18, 43                                            # 서로 다른 반대 계약 손절 18개(세 대상의 7개씩과 공통 가운데 겹치는 것은 하나로) · 조건 칸 수
G0, NG, KC = 600, 320, 640                                  # 분 눈금 600(10:00)~919(15:19) · 종가의 열쇠
TIN = [601, 606, 611, 616]; PULL = [.5, .7, 1., 1.5, 2.]; BACK = [300, 500, 700, 1000]; STOPS = [.3, .4, .5, .6, .7, .8, 1., 1.2, 1.3, 1.5, 2.]
OUT4 = ['나1', '나2', '나3', '나4']; RESTS = ['쉬1', '쉬2', '쉬3', '쉬4']; LATES = ['늦1', '늦2', '늦3', '늦4']; LNO = {'늦1': 1, '늦2': 2, '늦3': 1, '늦4': 3}
SUB = lambda xs: [c for n in range(len(xs) + 1) for c in itertools.combinations(xs, n)]
O16, R16, L16 = SUB(OUT4), SUB(RESTS), SUB(LATES)
FEE = {'stock': .23, 'etf': .03, 'sfut': .02}


def tick(p, etf):
    s = np.select([p < 2000, p < 5000, p < 20000, p < 50000, p < 200000, p < 500000], [1, 5, 10, 50, 100, 500], 1000).astype(float); return np.where(etf, np.where(p < 2000, 1., 5.), s)


def events(o, h, l, c, close, last, s, fx, etf):
    """하루 · 여러 종목(n): 들어가는 시각 넷마다 조건이 걸린 열쇠(분 × 2 + 봉 안 1)와 비용 전 손익(호가 한 칸씩 불리하게). fx = 그날 수급이 알려 주는 것"""
    n = len(close); ix = np.arange(n); K = np.full((n, 4, NK), KC, np.int16); V = np.zeros((n, 4, NK))
    for ei, m_in in enumerate(TIN):
        e = m_in - G0; raw = o[:, e]; ein = raw + s * tick(raw, etf); gr = lambda x: s * ((x - s * tick(x, etf)) / ein - 1) * 100; gc = gr(close); V[:, ei, :] = gc[:, None]
        def put(k, g, px=None, odd=False):                  # g = 나오는 분(눈금) — 받은 값의 끝을 넘으면 종가
            g = np.broadcast_to(np.asarray(g), (n,)); ok = (g <= last) & (g < NG); q = o[ix, np.minimum(g, NG - 1)] if px is None else px
            K[:, ei, k] = np.where(ok, 2 * g + (np.asarray(odd) * 1), KC); V[:, ei, k] = np.where(ok, gr(q), gc)
        far = NG + 9; pl = s * (c / raw[:, None] - 1) * 100; mn = e + 1
        if fx['n1']: put(1, max(21, mn))
        put(2, np.where(pl[:, 119] < .3, max(120, mn), far))
        if fx['n3']: put(3, np.where(pl[:, 19] < 0, max(21, mn), far))
        if fx['n4'] and m_in < 610: put(4, max(11, mn))
        hh, ll = (h, l) if s > 0 else (-l, -h); ext = np.maximum.accumulate(hh[:, e:], 1); g = np.arange(NG)
        valid = g[None, :] <= last[:, None]
        for i, z in enumerate(PULL):
            lim = ext[:, :-1] * (1 - z / 100) if s > 0 else ext[:, :-1] * (1 + z / 100); hit = (ll[:, e + 1:] <= lim) & valid[:, e + 1:]; j = np.where(hit.any(1), hit.argmax(1) + e + 2, far); put(5 + i, j)
        for i, z in enumerate(BACK):
            m = fx['back'][ei][i]
            if m is not None: put(10 + i, max(m + 2 - G0, mn))
        for i, z in enumerate(STOPS):
            lim = raw * (1 - s * z / 100); w = (l if s > 0 else h)[:, e:]; hit = (s * (w - lim[:, None]) <= 0) & valid[:, e:]; any_ = hit.any(1); j = hit.argmax(1) + e; oj = o[ix, np.minimum(j, NG - 1)]; gap = s * (oj - lim) < 0
            put(14 + i, np.where(any_, j, far), np.where(gap, oj, lim), ~gap)
        for i, (ok, x) in enumerate(fx['cuts']):
            hit = ok[None, e:NG] & (pl[:, e:] < -x) & valid[:, e:]; put(25 + i, np.where(hit.any(1), np.maximum(hit.argmax(1) + e + 2, mn), far))
    return K, V


def grid(k, v):
    """한 종목 · 들어가는 시각 하나: k · v (NK, D) → 나오는 조합 109,440가지의 날마다 손익 (조합, D)"""
    base = (k[0], v[0]); a, b = [], []
    for sub in O16:
        q, r = base
        for x in sub: i = 1 + OUT4.index(x); t = k[i] < q; q, r = np.where(t, k[i], q), np.where(t, v[i], r)
        a.append(q); b.append(r)
    q, r = np.array(a), np.array(b, np.float32)
    for lo, hi in ((5, 10), (10, 14), (14, 25), (25, NK)):
        kk = np.vstack([base[0][None], k[lo:hi]]); vv = np.vstack([base[1][None], v[lo:hi]]).astype(np.float32); t = kk[None] < q[:, None]; r = np.where(t, vv[None], r[:, None]).reshape(-1, k.shape[1]); q = np.where(t, kk[None], q[:, None]).reshape(-1, k.shape[1])
    return r


DIM = (16, 6, 5, 12, 1 + NC)
def gname(i): return np.unravel_index(i, DIM)
PEN = np.zeros(int(np.prod(DIM)), np.float32)
for _i in range(len(PEN)):
    _a = np.unravel_index(_i, DIM); PEN[_i] = len(O16[_a[0]]) + sum(x > 0 for x in _a[1:])
LM = [[j for j, z in enumerate(L16) if max([0] + [LNO[q] for q in z]) == e] for e in range(4)]          # 들어가는 시각마다 그 시각이 되는 늦게 묶음


def masks(flags, days):
    """들어가는 시각마다 (D, 늦게 묶음 × 쉬기 16) 0/1 — 1 이면 그날 거래함"""
    out = []
    for e in range(4):
        out.append(np.array([[float(all(flags[d][k][0] for k in L16[j]) and not any(flags[d][k][0] for k in rr)) for j in LM[e] for rr in R16] for d in days], np.float32))
    return out


def solve(job):
    """한 종목 · 한 가지 거래 방식: 모든 조합의 가장 큰 합계 · 하루씩 빼고 다시 고른 것 · 정해 둔 조합의 합계"""
    code, k, v, M, fixed = job; D = k.shape[2]; top = (-1e9, 0, 0, 0); lo, lv = np.full(D, -1e9), np.zeros(D); fx = {}
    for e in range(4):
        R = grid(k[e], v[e]); nm = M[e].shape[1]; pm = np.array([len(L16[j]) + len(rr) for j in LM[e] for rr in R16], np.float32); S = R @ M[e] - 1e-4 * (PEN[:, None] + pm[None]); i = int(S.argmax()); g, m = divmod(i, nm)
        if S[g, m] > top[0]: top = (float(S[g, m]), e, g, m)
        for d in range(D):
            T = S - R[:, d][:, None] * M[e][d][None]; i = int(T.argmax()); g, m = divmod(i, nm)
            if T[g, m] > lo[d]: lo[d], lv[d] = T[g, m], R[g, d] * M[e][d, m]
        for name, ee, gg, mm in fixed:
            if ee == e: fx[name] = [round(float(x), 4) for x in R[gg] * M[e][:, mm]]
        if top[1] == e: best = [round(float(x), 4) if y else None for x, y in zip(R[top[2]], M[e][:, top[3]])]
    a = gname(top[2]); j, r = divmod(top[3], 16)
    cb = dict(rest=list(R16[r]), late=list(L16[LM[top[1]][j]]), out=list(O16[a[0]]), pull=None if a[1] == 0 else PULL[a[1] - 1], back=None if a[2] == 0 else BACK[a[2] - 1], stop=None if a[3] == 0 else STOPS[a[3] - 1], cut=None if a[4] == 0 else int(a[4]) - 1)
    return code, dict(sum=round(sum(x for x in best if x is not None), 4), combo=cb, days=best, lodo=round(float(lv.sum()), 4), lodo_in=round(float(lo.mean()), 4), lodo_days=[round(float(x), 4) for x in lv], lo=[round(float(x), 4) for x in lo]), fx


def main():
    from paper import a10c as C, a10r as R, agents as A, a10lib as L
    from paper.after10 import _day
    from paper.core import Data
    ap = argparse.ArgumentParser()
    for q in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'lead', 'stk', 'pc', 'out'): ap.add_argument('--' + q)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); t0 = time.time(); say = lambda *x: print(f'[{time.time() - t0:5.0f}초]', *x, flush=True)
    X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv, a.lead); AF = json.load(open('docs/paper/data/after10.json', encoding='utf-8')); D18 = [(d['d'], d['side']) for d in AF['targets'][0]['days'] if d['d'] <= '2026-12-24']; DS = [d for d, _ in D18]; SD = np.array([s for _, s in D18]); assert len(DS) == 18 and (SD > 0).sum() == 12
    CD = [];
    for c in sum((C.CUTS[t] for t in ('fut', 'sam', 'sf')), []) + [C.COMMON]:
        if c not in CD: CD.append(c)
    assert len(CD) == NC, len(CD); J, FX, FLAG = {}, {}, {}
    def ok_of(j, c):
        x = j.mins(c['src']); ok = np.zeros(NG + 20, bool)
        if x is None: return ok
        y = c['sg'] * j.D.s * x; ref, run, z = y[0], 0, c['size']
        for i in range(1, len(y)):
            m = L.M_START + i - 1
            if m > C.UNTIL[c['until']]: break
            if y[i] != y[i]: continue
            ref = max(ref, y[i]); run = run + 1 if y[0] - y[i] > 0 else 0; k = c['meas']
            ok[i - 1] = (y[0] - y[i] >= z) if k == 'ten' else (ref - y[i] >= z) if k == 'best' else (i >= c['span'] and y[i - c['span']] - y[i] >= z) if k == 'last' else (-y[i] > 0 and -y[i] >= z) if k == 'over' else run >= z
        return ok
    for d, s in D18:
        fl, sub = A.a10_flow(X, d); j = C.Judge(R.Dy(X, d, s, fl), sub); J[d] = j; FLAG[d] = {k: [bool(j.rest[k])] for k in RESTS} | {k: [bool(j.late[k])] for k in LATES}
        FX[d] = dict(n1=bool(j.n1), n3=bool(j.n3), n4=bool(j.n4), back=[[C.back_min(j, z, m) for z in BACK] for m in TIN], cuts=[(ok_of(j, c), c['x']) for c in CD])
    say('수급 판단', len(DS), '일')
    cutno = {t: [CD.index(c) for c in C.CUTS[t]] + [CD.index(C.COMMON)] for t in C.CUTS}
    def place(c, t):                                        # 조합 → (들어가는 시각, 나오는 조합 번호, 거래하는 날 묶음 번호)
        e = max([0] + [LNO[k] for k in c['late']]); cu = c.get('cut'); cu = None if cu is None else CD.index(cu) if isinstance(cu, dict) else (cutno[t][cu] if t else cu)
        g = int(np.ravel_multi_index((O16.index(tuple(k for k in OUT4 if k in c['out'])), 0 if not c['pull'] else 1 + PULL.index(c['pull']), 0 if not c['back'] else 1 + BACK.index(c['back']), 0 if not c['stop'] else 1 + STOPS.index(c['stop']), 0 if cu is None else 1 + cu), DIM))
        return e, g, LM[e].index(L16.index(tuple(k for k in LATES if k in c['late']))) * 16 + R16.index(tuple(k for k in RESTS if k in c['rest']))
    ONE = dict(rest=[], late=[], out=[], pull=None, back=None, stop=None, cut=None); FIX = [('종가까지',) + place(ONE, None)] + [(f'꺾임 {z:g}%',) + place(dict(ONE, pull=z), None) for z in PULL] + [(f'외국인 반대 {z}',) + place(dict(ONE, back=z), None) for z in BACK]
    for t, nm in (('fut', '선물'), ('sam', '삼성전자'), ('sf', '주식선물')): FIX += [(f'{nm} {i + 1}위 조합',) + place(c, t) for i, c in enumerate(C.COMBOS[t])]
    FIX += [(f'손절 {i}: ' + C.cut_txt(c),) + place(dict(ONE, cut=i), None) for i, c in enumerate(CD)]; assert len({f[0] for f in FIX}) == 40 + NC
    # ── 시험: 삼성전자(고가·저가까지 있는 정식 1분봉)로 a10c.trade 와 같은지
    rnd = random.Random(1228); buy = [d for d, s in D18 if s > 0]; col = {}
    for d in buy:
        b = J[d].D.days['sam']; g = {int(t) // 10000 * 60 + int(t) // 100 % 100 - G0: i for i, t in enumerate(b.t)}; arr = {q: np.full(NG, np.nan) for q in 'ohlc'}; pc = float(b.c[bisect(b.t, 100000)])
        for m in range(NG):
            i = g.get(m)
            for q in 'ohlc': arr[q][m] = float(getattr(b, q)[i]) if i is not None else pc
            pc = arr['c'][m]
        k, v = events(*(arr[q][None] for q in 'ohlc'), np.array([float(b.o[bisect(b.t, 153000)]) if bisect(b.t, 153000) < len(b.t) else float(b.c[-1])]), np.array([NG - 1]), 1, FX[d], np.array([False])); col[d] = (k[0], np.round(v[0] - FEE['stock'], 4))
    n = bad = 0; combos = [(c, 'sam') for c in C.ROWS['sam']] + [(dict(rest=[k for k in RESTS if rnd.random() < .25], late=[k for k in LATES if rnd.random() < .2], out=[k for k in OUT4 if rnd.random() < .35], pull=rnd.choice([None] + PULL), back=rnd.choice([None] + BACK), stop=rnd.choice([None, None] + STOPS), cut=rnd.choice([None] + CD)), None) for _ in range(400)]
    GR = [np.array([grid(col[d][0][e].T[:, None].reshape(NK, 1), col[d][1][e].reshape(NK, 1))[:, 0] for d in buy]).T for e in range(4)]; MB = masks(FLAG, buy)
    for c, t in combos:
        c = dict(ONE, **c); e, g, m = place(c, t); ref = dict(c, cut=C.CUTS['sam'][c['cut']] if isinstance(c['cut'], int) else c['cut'])
        for i, d in enumerate(buy):
            z = C.trade(J[d], 'sam', 100, ref); y = GR[e][g, i] if MB[e][i, m] else None; n += 1
            if (z[4] is None) != (y is None) or (y is not None and abs(y - z[4]) > 2e-4): bad += 1; bad < 8 and print('다름', d, c, y, z)
    say('시험: 삼성전자 정식 계산과 견준 칸', n, '· 다른 칸', bad); assert bad == 0
    # ── 값 모으기
    master = {x[0]: x for x in json.load(open('docs/watch/data/master.json', encoding='utf-8'))['s']}; files = {os.path.basename(p)[:8]: p for p in glob.glob(os.path.join(a.lead, '**', '*.npz'), recursive=True) if re.fullmatch(r'\d{8}\.npz', os.path.basename(p))}; say('코스피 1분 묶음', len(files), '일')
    P, ETF4 = {}, ['069500', '122630', '114800', '252670']
    for di, d in enumerate(DS):
        z = np.load(files[d.replace('-', '')], allow_pickle=False); t = z['t']; i0 = int(np.where(t == 1000)[0][0]); assert t[i0 + NG - 1] == 1519 and t[-1] == 1530
        for cs, px, op, dv in ((z['codes'], z['px'], z['op'], z['dval']), (z['etf_codes'], z['etf_px'], z['etf_op'], None)):
            for i, c in enumerate(cs):
                c = str(c); q = P.setdefault(c, dict(src='K', o=np.full((18, NG), np.nan), c=np.full((18, NG), np.nan), x=np.full(18, np.nan), last=np.full(18, NG - 1), am=np.full(18, np.nan))); q['o'][di], q['c'][di], q['x'][di] = op[i, i0:i0 + NG], px[i, i0:i0 + NG], px[i, -1]
                if dv is not None: q['am'][di] = float(dv[i])
    kx = pd.concat([pd.read_csv(p, dtype={'code': str}, usecols=['date', 'code', 'open', 'close']) for p in sorted(glob.glob('data/after_market/krx_close/*.csv.gz'))]); kx = kx[kx.date >= '2025-11-01']; KX = {c: dict(zip(g.date, g.close)) for c, g in kx.groupby('code')}; say('KRX 종가', len(KX), '종목')
    Y, meta = {}, {}
    for p in sorted(glob.glob(os.path.join(a.stk, '**', 'part*.npz'), recursive=True)):
        z = np.load(p, allow_pickle=False); [Y.setdefault(k[:6], {}).__setitem__(k[7:], z[k]) for k in z.files]
    for p in sorted(glob.glob(os.path.join(a.stk, '**', 'part*.json'), recursive=True)): q = json.load(open(p, encoding='utf-8')); meta.update(q['etf'])
    say('공개 시세 종목', len(Y), '· 국내 ETF 목록', len(meta)); dn = [int(d.replace('-', '')) for d in DS]
    import requests; ses = requests.Session(); ses.headers['User-Agent'] = 'Mozilla/5.0'; EX = {}
    for c in [c for c in Y if c in meta]:                   # ETF 의 정규장 종가: 네이버 일봉(로그인 없음)
        try: EX[c] = {f'{m[0][:4]}-{m[0][4:6]}-{m[0][6:]}': float(m[4]) for m in (q.split('|') for q in re.findall(r'data="([^"]+)"', ses.get(f'https://fchart.stock.naver.com/sise.nhn?symbol={c}&timeframe=day&count=420&requestType=0', timeout=20).text))}
        except Exception as e: print('ETF 종가 못 받음', c, repr(e)[:80])
        time.sleep(.05)
    pc27 = pd.read_parquet(os.path.join(a.pc, '2026-11-27.parquet')); pc27 = {c: float(o) for c, g, o in zip(pc27.code, pc27.g, pc27.o) if g == 605}; short = []
    for c, q in Y.items():
        if c in P and P[c]['src'] == 'K' and c in ETF4: continue
        cl = EX.get(c) if c in meta else KX.get(c); u = dict(src='Y', o=np.full((18, NG), np.nan), c=np.full((18, NG), np.nan), x=np.full(18, np.nan), last=np.full(18, 299), am=np.full(18, np.nan)); m1 = np.concatenate([q[k] for k in sorted(q) if k.startswith('1m')], 1) if any(k.startswith('1m') for k in q) else np.zeros((7, 0)); m2 = q['2m']
        for di, d in enumerate(dn):
            z = m1[:, (m1[0] == d) & (m1[1] < 900)]; two = z.shape[1] < 60
            if two: z = m2[:, (m2[0] == d) & (m2[1] < 900)]
            z = z[:, ~np.isnan(z[5])]
            if z.shape[1] < 20: continue
            w = m2[:, m2[0] == d]; u['am'][di] = float(np.nansum(w[5] * w[6])); tt = z[1].astype(int); co = np.full(360, np.nan); cc = np.full(360, np.nan); co[tt - 540] = z[2]; cc[tt - 540] = z[2] if two else z[5]
            if two: co[tt - 540 + 1] = z[5]; cc[tt - 540 + 1] = z[5]     # 2분 묶음: 앞 분은 시가, 뒤 분은 종가(뒤 분이 끝나야 아는 값)
            cc = pd.Series(cc).ffill().to_numpy(); pv = np.concatenate([[np.nan], cc[:-1]]); co = np.where(np.isnan(co), pv, co); u['o'][di, :300], u['c'][di, :300] = co[60:], cc[60:]
            if DS[di] == '2026-11-27' and c in pc27: u['o'][di, 1] = pc27[c]
            x = (cl or {}).get(DS[di]); u['x'][di] = np.nan if x is None else x
        P[c] = u
    full = [c for c in P if not np.isnan(P[c]['x']).any() and not np.isnan(P[c]['o'][:, 1:17]).any()]; say('값이 있는 종목', len(P), '· 18일 모두 있는 종목', len(full))
    # ── 이상한 값 가려내기: 하루라도 10:01 시가와 그날 종가의 차이가 45% 를 넘으면 뺌(액면 분할 따위로 두 출처의 값이 어긋난 것)
    odd = [c for c in full if (np.abs(P[c]['x'] / P[c]['o'][:, 1] - 1) > .45).any()]; full = [c for c in full if c not in odd]; print('이상한 값으로 뺀 종목', odd[:10])
    codes = sorted(full); N = len(codes); isE = np.array([c in ETF4 or c in meta or (master.get(c) or [0, 0, 0, ''])[3] == 'ETF' for c in codes]); O, CC, XX, LA = (np.array([P[c][q] for c in codes]) for q in ('o', 'c', 'x', 'last')); O = np.where(np.isnan(O), 0, O); CC = np.where(np.isnan(CC), 0, CC); H, Lw = np.maximum(O, CC), np.minimum(O, CC)
    AM = np.array([np.nanmedian(P[c]['am']) if not np.isnan(P[c]['am']).all() else np.nan for c in codes]) / 1e8; AM = np.where([c in ETF4 for c in codes], 999., AM)
    K = np.zeros((N, 18, 4, NK), np.int16); V = np.zeros((N, 18, 4, NK))
    for di, (d, s) in enumerate(D18): K[:, di], V[:, di] = events(O[:, di], H[:, di], Lw[:, di], CC[:, di], XX[:, di], LA[:, di], s, FX[d], isE)
    VL = np.zeros((N, 18))                                  # 매도하는 날에도 샀다면(견주기용)
    for di in range(18): raw = O[:, di, 1]; VL[:, di] = ((XX[:, di] - tick(XX[:, di], isE)) / (raw + tick(raw, isE)) - 1) * 100
    say('조건마다 걸린 자리', K.shape)
    import io, urllib.request, zipfile
    zf = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(urllib.request.Request('https://new.real.download.dws.co.kr/common/master/fo_stk_code_mts.mst.zip', headers={'User-Agent': 'x'}), timeout=60).read())); rows = [x.split('|') for x in sum((zf.read(m).decode('cp949', 'replace').splitlines() for m in zf.namelist()), [])]
    SF = {r[7].strip() for r in rows if len(r) >= 9 and r[0] == '1' and re.search(r'F 20270[1-3]', r[3])}; say('주식선물(최근월물) 종목', len(SF))
    bi = np.where(SD > 0)[0]; costC = np.where(isE, FEE['etf'], FEE['stock']); minam = np.where(isE, 10, 50); jobs = []; MC, MS = masks(FLAG, [DS[i] for i in bi]), masks(FLAG, DS)
    fixed = [(f[0], f[1], f[2], f[3]) for f in FIX]
    for i, c in enumerate(codes):
        if AM[i] >= (3 if isE[i] else 10): jobs.append((c + '|현물', K[i][bi].transpose(1, 2, 0), np.round(V[i][bi] - costC[i], 4).transpose(1, 2, 0), MC, fixed))
        if c in SF and not isE[i] and AM[i] >= 10: jobs.append((c + '|주식선물', K[i].transpose(1, 2, 0), np.round(V[i] - FEE['sfut'], 4).transpose(1, 2, 0), MS, fixed))
    say('풀 문제', len(jobs)); res = {}
    with Pool(4) as pool:
        for q, (key, best, fx) in enumerate(pool.imap_unordered(solve, jobs, 4)):
            res[key] = (best, fx)
            if q % 200 == 0: say(q, '/', len(jobs))
    # ── 1년치: 선물이 1% 갈 때 종목은
    say('1년치'); FR = {}
    for f in sorted(files):
        d = f'{f[:4]}-{f[4:6]}-{f[6:]}'
        if d >= '2026-11-27': continue
        try: b = _day(X, 'fut', d)
        except Exception: b = None
        if b is None: continue
        i = bisect(b.t, 100100); 
        if i < len(b.t) and int(b.t[i]) < 100500: FR[d] = (float(b.c[-1]) / float(b.o[i]) - 1) * 100
    RR = {c: {} for c in codes}
    for d in FR:
        z = np.load(files[d.replace('-', '')], allow_pickle=False); j = int(np.where(z['t'] == 1001)[0][0])
        for cs, px, op in ((z['codes'], z['px'], z['op']), (z['etf_codes'], z['etf_px'], z['etf_op'])):
            for i, c in enumerate(cs):
                c = str(c)
                if c in RR and op[i, j] > 0: RR[c][d] = (px[i, -1] / op[i, j] - 1) * 100
    for c in codes:
        if P[c]['src'] != 'Y' or '60m' not in Y.get(c, {}): continue
        q = Y[c]['60m']; cl = EX.get(c) if c in meta else KX.get(c)
        for dd, t, o in zip(q[0].astype(int), q[1], q[2]):
            d = f'{dd // 10000}-{dd // 100 % 100:02d}-{dd % 100:02d}'
            if t == 600 and d in FR and cl and cl.get(d) and o == o and abs(cl[d] / o - 1) < .35: RR[c][d] = (cl[d] / o - 1) * 100
    yr = {}
    for c in codes:
        ds = sorted(RR[c]); 
        if len(ds) < 100: continue
        x, y = np.array([FR[d] for d in ds]), np.array([RR[c][d] for d in ds]); b = float((x * y).sum() / (x * x).sum()); big = np.abs(x) >= .3; yr[c] = dict(n=len(ds), beta=round(b, 3), r=round(float(np.corrcoef(x, y)[0, 1]), 3), same=round(float((np.sign(x) == np.sign(y))[big].mean() * 100), 1), cap=round(float((np.sign(x) * y).mean()), 3))
    f18 = np.array([(lambda b, i: (float(b.c[-1]) / float(b.o[i]) - 1) * 100)(J[d].D.days['fut'], bisect(J[d].D.days['fut'].t, 100100)) for d in DS])
    tags = {}
    try: tags = {x['code']: ['방어'] for x in json.load(open('docs/stocks/stocks.json', encoding='utf-8'))}
    except Exception as e: print('방어 명단 없음', repr(e)[:80])
    out = dict(days=DS, side=[int(s) for s in SD], fut=[round(float(x), 4) for x in f18], cuts=[C.cut_txt(c) for c in CD], fixed=[f[0] for f in FIX], sf=len(SF), stocks={})
    for i, c in enumerate(codes):
        m = master.get(c) or [c, (meta.get(c) or [c])[0], '?', '']; out['stocks'][c] = dict(name=(meta.get(c) or [None])[0] or m[1], mk='ETF' if isE[i] else {'K': '코스피', 'Q': '코스닥'}.get(m[2], m[2]), am=None if AM[i] != AM[i] else round(float(AM[i]), 1), src=P[c]['src'], px=float(XX[i, -1]), tags=tags.get(c, []), yr=yr.get(c), rl=[round(float(v), 4) for v in VL[i]], rc=[round(float(v), 4) for v in V[i, :, 0, 0]])
        for w in ('현물', '주식선물'):
            r = res.get(f'{c}|{w}')
            if r: out['stocks'][c][w] = dict(best=r[0], fx={k: round(sum(v), 4) for k, v in r[1].items()}, close=r[1]['종가까지'])
    json.dump(out, open(os.path.join(a.out, 'stk10.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); say('끝 — 종목', N, '· 파일', os.path.getsize(os.path.join(a.out, 'stk10.json')))


def bisect(t, x):
    from bisect import bisect_left
    return bisect_left(t, x)


if __name__ == '__main__': main()

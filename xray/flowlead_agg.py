#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""'빠르게 읽기 · 그날 흐름' 연구 — 1초 표(xray/flowlead.py 결과)로 후보 만들기와 채점(손 실행 · 가벼움).

2026-12-24 사용자 "세력 입출 체결의 목적은 조금이라도 빨르게 흐름을 읽는 것이고 그날의 흐름도 미리 예측하기 위함 / 목적에 맞는 결과물이 나올수 있도록 연구".
잣대를 목적에 맞게 바꿈:
  ① 빠르게 읽기(1초~3분만): 그 초에 알 수 있던 값으로 뒤 10초·30초·1분·3분 값 움직임을 얼마나 가리나 — '값·거래량만' 볼 때보다 더해 주는 몫이 있어야 통과.
     전환 알아채기: 3분·10분·30분 파동 고점·저점(xray/flowturn 정의 그대로) 뒤 몇 초 만에, 값을 얼마나 놓치고 알아채나 — 켜지는 횟수를 같게 맞춘 '값만' 방법과 견줌.
  ② 그날 흐름(이 부분만 3분 규칙 예외): 장 시작 전·장 초반·매시 값으로 남은 장 방향 · 추세일 여부 · 남은 장에서 고점·저점을 새로 쓰는지.
모든 후보 값은 그 초 끝까지 수집기가 받은 것만으로 만든다(1초 표가 받은 때 기준). 종목 사이 크기 차이는 호가 단위·비율로 맞춘다(그날 전체 통계로 맞추지 않음 — 미리 보기 없음).

  python xray/flowlead_agg.py --in <1초 표 폴더> --out <결과 폴더> [--dev 날,날 --test 날,날] [--steps screen,model,turn,day]
"""
import argparse, glob, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p_ in (ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')):
    if p_ not in sys.path: sys.path.insert(0, p_)
import numpy as np                    # noqa: E402
from numpy.lib.stride_tricks import sliding_window_view as swv     # noqa: E402

T0 = 8 * 3600
R0, R1 = 3600, 26400                  # 1초 표 안 자리: 09:00:00 ~ 15:20:00
LR = R1 - R0
WARM = 300
STALE = 120
HZ = [10, 30, 60, 180]                # 뒤 N초 — 3분까지만
LEAD = ('005930', '000660')           # 대장주
EVI = {n: i for i, n in enumerate(['b_all', 's_all', 'b_50', 's_50', 'b_20', 's_20', 'b_100', 's_100', 'b_in5', 's_in5', 'addB5', 'addA5', 'canB5', 'canA5', 'filA5', 'filB5',
                                   'addB', 'addA', 'canB', 'canA', 'filA', 'filB', 'addBL', 'addAL', 'canBL', 'canAL', 'filAL', 'filBL'])}


def log(*a): print(*a, flush=True)
def hm(i): s = T0 + R0 + int(i); return f'{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}'


def tick_arr(p):
    """KRX 호가 단위(xray/flowturn.tick 과 같은 표) — 배열로"""
    p = np.asarray(p, float); t = np.full(p.shape, 1000.0)
    for lim, tk in ((500000, 500.0), (200000, 100.0), (50000, 50.0), (20000, 10.0), (5000, 5.0), (2000, 1.0)):
        t = np.where(p < lim, tk, t)
    return t


def rsum(x, w):
    """지난 w초 합(그 초 포함)"""
    c = np.cumsum(np.nan_to_num(x), dtype=np.float64); out = c.copy(); out[w:] = c[w:] - c[:-w]
    return out


def ratio(b, s):
    d = b + s
    with np.errstate(invalid='ignore', divide='ignore'): r = np.where(d > 0, (b - s) / d, 0.0)
    return r


def lag(x, w):
    out = np.empty_like(x); out[:w] = x[0]; out[w:] = x[:-w]
    return out


def ewm(x, hl):
    """지수 평균(반감기 hl 초) — 앞에서부터만"""
    from scipy.signal import lfilter
    a = 1.0 - 0.5 ** (1.0 / hl); x = np.nan_to_num(x)
    return lfilter([a], [1.0, -(1.0 - a)], x, zi=[x[0] * (1.0 - a)])[0]


def tmax(x, R): return swv(np.concatenate([np.full(R - 1, -np.inf), x]), R).max(1)
def tmin(x, R): return swv(np.concatenate([np.full(R - 1, np.inf), x]), R).min(1)


def ffill(x):
    x = np.asarray(x, float); idx = np.where(np.isfinite(x), np.arange(len(x)), 0); np.maximum.accumulate(idx, out=idx)
    return x[idx]


# ───────────────────────── 읽기 ─────────────────────────
def load_day(inp, day):
    p = glob.glob(os.path.join(inp, '**', f'flowlead_{day}.npz'), recursive=True)
    if not p: return None, None
    z = np.load(p[0]); meta = json.load(open(p[0][:-4] + '.json', encoding='utf-8'))
    return z, meta


def base(z, c, meta):
    """한 종목 하루의 정규장(09:00~15:20) 바탕 줄 — 값은 그 초 끝에 알던 것"""
    g = lambda k: z[f'{c}_{k}'][R0:R1]
    P = g('P').astype(float); H = g('H').astype(float); Lo = g('Lo').astype(float); V = g('V').astype(float)
    hc = g('hc'); age = g('age'); bp = g('bp1').astype(float); ap = g('ap1').astype(float)
    tr0 = np.where(V > 0)[0]
    if not len(tr0): return None
    io = int(tr0[0])                                             # 정규장 첫 체결(시가 — 동시호가 임의 종료로 09:00:00~09:00:30)
    P[:io] = np.nan; H[:io] = np.nan; Lo[:io] = np.nan
    # 통합 호가는 두 거래소(KRX·넥스트레이드) 호가를 합친 것이라 최우선 매수·매도호가가 같거나(잠김) 한두 틱 엇갈린(매수호가가 더 높은) 때가 흔하다
    #   (12/14 삼성전자: 같음 27% · 엇갈림 3%) — 가운데 값은 그런 때도 두 호가의 가운데로 둔다(5틱 넘게 벌어지거나 엇갈리면 체결가)
    okq = (hc == 0) & np.isfinite(bp) & np.isfinite(ap) & (bp > 0) & (ap > 0) & (np.abs(ap - bp) <= 5 * tick_arr(np.where(np.isfinite(bp), bp, 1.0)))
    M = np.where(okq, (bp + ap) / 2.0, P); M = ffill(np.where(np.isfinite(M), M, np.nan)) if np.isfinite(M).any() else M
    M[:io] = np.nan
    tk = tick_arr(np.where(np.isfinite(P), P, np.nanmedian(P)))
    ok = (hc == 0) & (age >= 0) & (age <= STALE) & np.isfinite(M)
    ok[:io + WARM] = False
    for r_ in meta.get('reset_s') or []:
        a = int(r_) - T0 - R0
        if -WARM < a < LR: ok[max(0, a):min(LR, a + WARM)] = False
    B = {'c': c, 'P': P, 'H': H, 'Lo': Lo, 'V': V, 'M': M, 'tk': tk, 'ok': ok, 'io': io, 'okq': okq, 'bp': bp, 'ap': ap,
         'tb': g('tb').astype(float), 'ts': g('ts').astype(float), 'tbL': g('tbL').astype(float), 'tsL': g('tsL').astype(float),
         'nb': g('nb').astype(float), 'ns': g('ns').astype(float), 'BQ': g('BQ').astype(float), 'AQ': g('AQ').astype(float),
         'TA': g('TA').astype(float), 'TB': g('TB').astype(float), 'ofi1': g('ofi1').astype(float), 'ofi5': g('ofi5').astype(float),
         'EV': g('EV').astype(float), 'fl': g('fl').astype(float), 'f': g('f').astype(float), 'tr': g('tr').astype(float)}
    return B


def fut_base(z):
    if 'K200F_P' not in z.files: return None
    g = lambda k: z[f'K200F_{k}'][R0:R1].astype(float)
    bp, ap, P = g('bp1'), g('ap1'), g('P'); okq = np.isfinite(bp) & np.isfinite(ap) & (ap > bp) & (bp > 0)
    M = np.where(okq, (bp + ap) / 2.0, P)
    if not np.isfinite(M).any(): return None
    M = ffill(M); first = int(np.where(np.isfinite(M))[0][0])
    return {'M': M, 'first': first, 'tb': g('tb'), 'ts': g('ts'), 'bq1': g('bq1'), 'aq1': g('aq1'), 'bq5': g('bq5'), 'aq5': g('aq5'), 'ofi1': g('ofi1'), 'ofi5': g('ofi5')}


# ───────────────────────── 후보 값 ─────────────────────────
def ret_bp(M, w):
    with np.errstate(invalid='ignore', divide='ignore'): r = (M - lag(M, w)) / lag(M, w) * 1e4
    return np.nan_to_num(r)


def feats(B, F=None, LD=None):
    """후보 값들(이름 → 1초 배열) — 묶음: price(값·거래량만) · trade(체결) · flow(주문 흐름) · book(잔량) · fut(선물) · lead(대장주)"""
    X = {}; G = {}
    def put(g_, n, v): X[n] = np.asarray(v, np.float32); G[n] = g_
    M, tk, P, H, Lo, V = B['M'], B['tk'], B['P'], B['H'], B['Lo'], B['V']
    Mz = np.nan_to_num(M, nan=np.nanmedian(M)); rt_ = tk / Mz * 1e4                       # 1틱 = 몇 만분율
    # 값·거래량만
    r = {}
    for w in (5, 10, 30, 60, 180, 600):
        r[w] = ret_bp(Mz, w); put('price', f'ret{w}', r[w] / rt_)
    Hf = ffill(np.where(np.isfinite(H), H, np.nan)); Lf = ffill(np.where(np.isfinite(Lo), Lo, np.nan)); Hf = np.nan_to_num(Hf, nan=np.nanmedian(P)); Lf = np.nan_to_num(Lf, nan=np.nanmedian(P))
    for R in (180, 600, 1800):
        mx, mn = tmax(Hf, R), tmin(Lf, R); d = mx - mn
        put('price', f'pos{R}', np.where(d > 0, (np.nan_to_num(P, nan=np.nanmedian(P)) - mn) / np.where(d > 0, d, 1), 0.5) - 0.5)
    d1 = np.diff(Mz, prepend=Mz[0]) / tk
    for w in (60, 300): put('price', f'rv{w}', np.sqrt(rsum(d1 * d1, w)))
    cv = np.cumsum(V); el = np.maximum(np.arange(LR) - B['io'] + 1, 1); avg = cv / el
    for w in (10, 60): put('price', f'volr{w}', np.log1p(rsum(V, w) / np.maximum(avg * w, 1e-9)))
    put('price', 'spr', np.where(B['okq'], (B['ap'] - B['bp']) / tk, 1.0))
    put('price', 'tod', np.arange(LR) / LR - 0.5)
    # 체결
    tb, ts = B['tb'], B['ts']
    for w in (5, 10, 30, 60, 120, 300): put('trade', f'ti{w}', ratio(rsum(tb, w), rsum(ts, w)))
    for w in (30, 60, 300): put('trade', f'til{w}', ratio(rsum(B['tbL'], w), rsum(B['tsL'], w)))
    for w in (10, 60): put('trade', f'tin{w}', ratio(rsum(B['nb'], w), rsum(B['ns'], w)))
    for w in (10, 60): put('trade', f'tiv{w}', (rsum(tb, w) - rsum(ts, w)) / np.maximum(avg * w, 1e-9) / (1.0 + rsum(V, w) / np.maximum(avg * w, 1e-9)))
    put('trade', 'tid30_300', X['ti30'] - X['ti300'])
    # 주문 흐름(판 식과 갈래)
    E = B['EV']; e = lambda n: E[:, EVI[n]]
    for w in (10, 30, 60, 120, 300): put('flow', f'fl{w}', ratio(rsum(e('b_in5'), w), rsum(e('s_in5'), w)))
    for w in (30, 60, 300): put('flow', f'fla{w}', ratio(rsum(e('b_all'), w), rsum(e('s_all'), w)))
    for w in (60, 300): put('flow', f'fl50_{w}', ratio(rsum(e('b_50'), w), rsum(e('s_50'), w)))
    for w in (10, 30, 60, 300):
        put('flow', f'add{w}', ratio(rsum(e('addB5'), w), rsum(e('addA5'), w)))
        put('flow', f'can{w}', ratio(rsum(e('canA5'), w), rsum(e('canB5'), w)))
    for w in (60, 300): put('flow', f'addL{w}', ratio(rsum(e('addBL'), w), rsum(e('addAL'), w)))
    # 진입·취소만(체결은 뺌) — 체결이 값 움직임과 겹치는 몫을 덜어 낸 '주문만'
    for w in (10, 30, 60, 300): put('flow', f'ord{w}', ratio(rsum(e('addB5') + e('canA5'), w), rsum(e('addA5') + e('canB5'), w)))
    dep = ewm(B['BQ'][:, :5].sum(1) + B['AQ'][:, :5].sum(1), 600) + 1e-9
    for w in (5, 10, 30, 60): put('flow', f'ofi{w}', rsum(B['ofi5'], w) / dep)
    for w in (5, 30): put('flow', f'ofi1_{w}', rsum(B['ofi1'], w) / (ewm(B['BQ'][:, 0] + B['AQ'][:, 0], 600) + 1e-9))
    put('flow', 'fld30_300', X['fl30'] - X['fl300']); put('flow', 'fld60_300', X['fl60'] - X['fl300'])
    # 잔량
    BQ, AQ = B['BQ'], B['AQ']; qi = {}
    for k in (1, 2, 3, 5, 10):
        qi[k] = ratio(BQ[:, :k].sum(1), AQ[:, :k].sum(1)); put('book', f'qi{k}', qi[k])
    for k in (1, 3, 5): put('book', f'qi{k}e10', ewm(qi[k], 10))
    put('book', 'qi10a60', rsum(qi[10], 60) / 60.0)
    put('book', 'qtot', ratio(np.nan_to_num(B['TB']), np.nan_to_num(B['TA'])))
    for w in (30, 60): put('book', f'dqi5_{w}', qi[5] - lag(qi[5], w))
    put('book', 'dqi10_60', qi[10] - lag(qi[10], 60))
    # 선물
    if F is not None:
        FM = F['M']; fr = {}
        for w in (5, 10, 30, 60, 180):
            fr[w] = ret_bp(np.nan_to_num(FM, nan=np.nanmedian(FM)), w); put('fut', f'fret{w}', fr[w])
        for w in (10, 30, 60): put('fut', f'fti{w}', ratio(rsum(F['tb'], w), rsum(F['ts'], w)))
        put('fut', 'fqi1', ratio(F['bq1'], F['aq1'])); put('fut', 'fqi5', ratio(F['bq5'], F['aq5']))
        fd = ewm(F['bq5'] + F['aq5'], 600) + 1e-9
        for w in (10, 30): put('fut', f'fofi{w}', rsum(F['ofi5'], w) / fd)
        for w in (10, 30, 60): put('fut', f'gapF{w}', fr[w] - r[w])
    # 대장주
    if LD is not None:
        for w in (5, 10, 30, 60): put('lead', f'lret{w}', LD[f'ret{w}'])
        for w in (10, 30, 60): put('lead', f'gapL{w}', LD[f'ret{w}'] - r[w])
        for k in ('ti30', 'ti60', 'fl60', 'qi1', 'ofi30'): put('lead', 'l' + k, LD[k])
    return X, G


def lead_pack(Bs):
    """대장주 묶음 값 — 종목마다 '자기를 뺀' 대장주 평균(삼성전자는 SK하이닉스만, SK하이닉스는 삼성전자만, 그 밖은 둘의 평균)"""
    per = {}
    for c in LEAD:
        B = Bs.get(c)
        if B is None: continue
        Mz = np.nan_to_num(B['M'], nan=np.nanmedian(B['M'])); o = {f'ret{w}': ret_bp(Mz, w) for w in (5, 10, 30, 60)}
        E = B['EV']
        o['ti30'] = ratio(rsum(B['tb'], 30), rsum(B['ts'], 30)); o['ti60'] = ratio(rsum(B['tb'], 60), rsum(B['ts'], 60))
        o['fl60'] = ratio(rsum(E[:, EVI['b_in5']], 60), rsum(E[:, EVI['s_in5']], 60)); o['qi1'] = ratio(B['BQ'][:, 0], B['AQ'][:, 0])
        o['ofi30'] = rsum(B['ofi5'], 30) / (ewm(B['BQ'][:, :5].sum(1) + B['AQ'][:, :5].sum(1), 600) + 1e-9)
        o['ok'] = B['ok']; per[c] = o
    out = {}
    for c in Bs:
        src = [per[x] for x in LEAD if x != c and x in per]
        if not src: out[c] = None; continue
        o = {k: np.mean([s_[k] for s_ in src], axis=0) for k in src[0] if k != 'ok'}; o['ok'] = np.all([s_['ok'] for s_ in src], axis=0); out[c] = o
    return out


def fwd(B):
    """뒤 N초 값 움직임(만분율, 호가 가운데 값) — 끝은 NaN"""
    M = B['M']; Y = {}
    for h in HZ:
        y = np.full(LR, np.nan); y[:-h] = (M[h:] - M[:-h]) / M[:-h] * 1e4; Y[h] = y
    return Y


# ───────────────────────── 작은 통계 ─────────────────────────
def rank(x):
    """순위(같은 값은 평균 순위 — 뒤 N초 움직임은 절반쯤이 0 이라 꼭 필요)"""
    u, inv, cnt = np.unique(np.asarray(x, float), return_inverse=True, return_counts=True)
    cum = np.cumsum(cnt); rk = ((cum - cnt + 1) + cum) / 2.0
    return rk[inv]


def corr(a, b):
    a = a - a.mean(); b = b - b.mean(); d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 0 else np.nan


def auc(x, y):
    """y(참·거짓)를 x 가 가리는 힘 — 같은 값은 반(xray/flowhit.auc 와 같은 식)"""
    y = np.asarray(y, bool); n1 = int(y.sum()); n0 = len(y) - n1
    if n1 == 0 or n0 == 0: return np.nan
    u, inv, cnt = np.unique(np.asarray(x, float), return_inverse=True, return_counts=True)
    cum = np.cumsum(cnt); rk = ((cum - cnt + 1) + cum) / 2.0; r = rk[inv]
    return float((r[y].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def resid(Z, v):
    """v 에서 Z(절편 포함) 로 설명되는 몫을 뺀 나머지"""
    A = np.column_stack([np.ones(len(v)), Z]); b, *_ = np.linalg.lstsq(A, v, rcond=None)
    return v - A @ b


# ───────────────────────── ① 후보 하나씩 보기 ─────────────────────────
def screen_day(X, G, Y, ok, step=1):
    """한 종목 하루 — 후보마다 뒤 N초 값 움직임과의 순위 상관(ic), 값·거래량만 묶음을 덜어 낸 뒤 상관(pic), 방향 가리는 힘(auc)"""
    pn = [n for n in X if G[n] == 'price']; out = {}
    for h in HZ:
        y = Y[h]; m = ok & np.isfinite(y)
        if step > 1: m &= (np.arange(LR) % step == 0)
        if m.sum() < 2000: continue
        yy = y[m]; yr = rank(yy); Z = np.column_stack([X[n][m] for n in pn]).astype(float)
        ywz = np.clip(yy, *np.percentile(yy, [0.5, 99.5])); yres = resid(Z, ywz); up = yy > 0; nz = yy != 0
        for n in X:
            x = X[n][m].astype(float)
            if np.ptp(x) == 0: continue
            ic = corr(rank(x), yr)
            pic = np.nan if G[n] == 'price' else corr(resid(Z, np.clip(x, *np.percentile(x, [0.5, 99.5]))), yres)
            out[(n, h)] = (ic, pic, auc(x[nz], up[nz]))
    return out


# ───────────────────────── 모으기 ─────────────────────────
SCALES = {'3분': 180, '10분': 600, '30분': 1800}
SLIM = ['qi1', 'qi2', 'qi10', 'ti10', 'tiv10', 'fl30', 'ofi1_30', 'ofi1_5']       # 판에 올리기 쉬운 적은 수(값 묶음 없이 호가·체결·주문 흐름만)
SLIM_L = ['lret30', 'lofi30']
SLIM_F = ['fret30', 'gapF30']
SLIM_P = ['pos180', 'ret60', 'ret180']                                             # 3분 쪽을 받치는 값 3개(12/23 확인에서 값 묶음이 없는 '추린 8개'가 3분 뒤에서만 값·거래량만에 밀림 — 12/24부터 새 날로 판정)
NOW_BARS = {'입출 지금(300초)': 'fl300', '체결 지금(300초)': 'ti300', '세력 지금(10호가 60초)': 'qi10a60'}


def turns(B):
    import vph; vph.load_rt()             # flowturn → flowstudy 가 수집 모듈(rt)을 부름 — 환경값을 먼저(맞힘 점수 작업과 같게)
    import flowturn as FT
    out = {}
    for nm, R in SCALES.items(): out[nm] = FT.turning(B['H'], B['Lo'], R, 2)
    return out


def build(inp, days, want_fut=True, quiet=False):
    """날·종목마다 한 묶음: X(후보 값 행렬)·names·G·Y(뒤 N초)·ok·turn(파동별 고점·저점)·M·P·H·Lo·tk"""
    recs = []; names = None; G = None
    for day in days:
        z, meta = load_day(inp, day)
        if z is None: log(day, '1초 표 없음 — 확인 불가'); continue
        Bs = {c: base(z, c, meta) for c in meta['codes']}; Bs = {c: b for c, b in Bs.items() if b is not None}
        LD = lead_pack(Bs); F = fut_base(z) if want_fut else None
        for c, B in Bs.items():
            X, g_ = feats(B, F, LD[c]); ok = B['ok'].copy()
            if LD[c] is not None: ok &= LD[c]['ok']
            okf = ok & (np.arange(LR) >= F['first'] + 600) if F is not None else np.zeros(LR, bool)
            recs.append({'day': day, 'c': c, 'X': X, 'G': g_, 'Y': fwd(B), 'ok': ok, 'okf': okf, 'fut': F is not None, 'turn': turns(B),
                         'M': B['M'], 'P': B['P'], 'H': B['H'], 'Lo': B['Lo'], 'tk': B['tk'], 'io': B['io'], 'bp': B['bp'], 'ap': B['ap'], 'okq': B['okq']})
        if not quiet: log(day, '종목', len(Bs), '· 선물', F is not None)
    return recs


def agg_tbl(vals):
    """종목·날 값들 → 평균 · 표준오차 · 0 넘은 수 / 전체"""
    v = np.array([x for x in vals if x == x], float)
    if not len(v): return None
    return [float(v.mean()), float(v.std(ddof=1) / np.sqrt(len(v))) if len(v) > 1 else None, int((v > 0).sum()), int(len(v))]


def step_screen(recs, days):
    """① 후보 하나씩 — 종목·날마다 상관을 내고 평균(날 묶음별 평균도)"""
    acc = {}; byday = {}
    for r in recs:
        if r['day'] not in days: continue
        S = screen_day(r['X'], r['G'], r['Y'], r['okf'] if r['fut'] else r['ok'])
        for k, v in S.items():
            acc.setdefault(k, []).append(v); byday.setdefault((k, r['day']), []).append(v)
    G = {}
    for r in recs: G.update(r['G'])
    out = {}
    for (n, h), v in acc.items():
        v = np.array(v); o = out.setdefault(n, {'g': G[n]})
        dd = [np.nanmean([x[0] for x in byday[((n, h), d)]]) for d in days if ((n, h), d) in byday]
        dp = [np.nanmean([x[1] for x in byday[((n, h), d)]]) for d in days if ((n, h), d) in byday]
        o[str(h)] = {'ic': agg_tbl(v[:, 0]), 'pic': agg_tbl(v[:, 1]), 'auc': float(np.nanmean(v[:, 2])), 'auc_gt': [int((v[:, 2] > 0.5).sum()), int(np.isfinite(v[:, 2]).sum())],
                     'days_pos': [int(sum(x > 0 for x in dd)), len(dd)], 'days_pos_pic': [int(sum(x > 0 for x in dp if x == x)), int(sum(1 for x in dp if x == x))]}
    return out


# ───────────────────────── ② 묶어서 보기(날 하나씩 빼고 맞추기) ─────────────────────────
def blocks(G, has_lead=True, has_fut=False):
    P = [n for n in G if G[n] == 'price']
    NOW = P + list(NOW_BARS.values())
    N = P + [n for n in G if G[n] in ('trade', 'flow', 'book')]
    out = {'값·거래량만': P, '+지금 막대 셋': NOW, '+종목 호가·체결(새 후보)': N}
    if has_lead: out['+대장주'] = N + [n for n in G if G[n] == 'lead']
    if has_fut: out['+선물'] = N + [n for n in G if G[n] in ('lead', 'fut')]
    out['추린 종목 8개'] = [n for n in SLIM if n in G]
    out['추린 종목 8개 + 값 3개'] = [n for n in SLIM + SLIM_P if n in G]
    if has_lead: out['추린 종목 8개 + 대장주 2개'] = [n for n in SLIM + SLIM_L if n in G]
    if has_fut: out['추린 종목 8개 + 대장주 2개 + 선물 2개'] = [n for n in SLIM + SLIM_L + SLIM_F if n in G]
    return out


def mat(recs, cols, h, step, use_fut=False):
    Xs, ys, ks = [], [], []
    for i, r in enumerate(recs):
        ok = (r['okf'] if use_fut else r['ok']) & np.isfinite(r['Y'][h]); idx = np.where(ok)[0]; idx = idx[idx % step == 0]
        if not len(idx): continue
        if any(c not in r['X'] for c in cols): continue
        Xs.append(np.column_stack([r['X'][c][idx] for c in cols])); tkbp = r['tk'][idx] / r['M'][idx] * 1e4
        ys.append(np.column_stack([r['Y'][h][idx] / tkbp, r['Y'][h][idx], np.full(len(idx), i), idx]))
    if not Xs: return None, None
    return np.vstack(Xs).astype(np.float32), np.vstack(ys)


def ridge_fit(X, y, lam=10.0):
    mu = X.mean(0); sd = X.std(0); sd[sd == 0] = 1.0; Z = (X - mu) / sd; Z = np.clip(Z, -6, 6)
    A = Z.T @ Z + lam * len(y) / 1000.0 * np.eye(Z.shape[1]); b = Z.T @ (y - y.mean())
    w = np.linalg.solve(A.astype(np.float64), b.astype(np.float64))
    return {'mu': mu, 'sd': sd, 'w': w, 'b': float(y.mean())}


def ridge_pred(m, X):
    Z = np.clip((X - m['mu']) / m['sd'], -6, 6)
    return Z @ m['w'] + m['b']


def step_model(recs, days, hz=HZ, step=3, use_fut=False, keep_pred=None):
    """② 날 하나씩 빼고 맞춰(나머지 날로 계수 → 뺀 날에 적용) 묶음마다 뒤 N초 움직임을 얼마나 가리나.
    종목·날마다: 순위 상관(ic) · 방향 가리는 힘(auc) · 예측이 센 위 10% 초에서 예측 쪽으로 번 평균(틱)"""
    days = [d for d in days if any(r['day'] == d and (r['fut'] or not use_fut) for r in recs)]
    rs = [r for r in recs if r['day'] in days and (r['fut'] or not use_fut)]
    G = {}
    for r in rs: G.update(r['G'])
    has_lead = all(any(G[n] == 'lead' for n in r['X']) for r in rs)
    BL = blocks(G, has_lead, use_fut); out = {}
    for h in hz:
        for bn, cols in BL.items():
            X, Ym = mat(rs, cols, h, step, use_fut)
            if X is None: continue
            y = np.clip(Ym[:, 0], -8, 8); ri = Ym[:, 2].astype(int); dy = np.array([rs[i]['day'] for i in range(len(rs))])[ri]
            res = []
            for d in days:
                te = dy == d
                if te.sum() < 1000 or (~te).sum() < 5000: continue
                m = ridge_fit(X[~te], y[~te]); p = ridge_pred(m, X[te])
                for i in np.unique(ri[te]):
                    s = ri[te] == i; pp = p[s]; yy = Ym[te][s, 0]; nz = yy != 0
                    top = np.abs(pp) >= np.quantile(np.abs(pp), 0.9)
                    res.append((d, rs[i]['c'], corr(rank(pp), rank(yy)), auc(pp[nz], yy[nz] > 0), float(np.mean(np.sign(pp[top]) * yy[top]))))
                    if keep_pred is not None and keep_pred[0] == h and keep_pred[1] == bn:
                        keep_pred[2][(d, rs[i]['c'])] = (Ym[te][s, 3].astype(int), pp)
            a = np.array([(x[2], x[3], x[4]) for x in res])
            out[(h, bn)] = {'ic': agg_tbl(a[:, 0]), 'auc': float(np.nanmean(a[:, 1])), 'top': agg_tbl(a[:, 2]), 'n': len(res), 'rows': res, 'k': len(cols)}
    return out, list(BL)


def lodo_scores(recs, dev, cols, h, test=(), step=3, use_fut=False):
    """날 하나씩 빼고 맞춘 계수로 그 날 모든 초의 점수(틱 단위 예측)를 냄. test 날은 dev 전체로 맞춘 계수로. 돌려줌: {(날, 종목): 1초 배열(없으면 NaN)} · dev 전체 계수"""
    rs = [r for r in recs if r['day'] in dev and (r['fut'] or not use_fut)]
    X, Ym = mat(rs, cols, h, step, use_fut)
    y = np.clip(Ym[:, 0], -8, 8); ri = Ym[:, 2].astype(int); dy = np.array([r['day'] for r in rs])[ri]
    out = {}

    def apply(m, r):
        Xa = np.column_stack([r['X'][c] for c in cols]); p = ridge_pred(m, Xa).astype(np.float32); ok = r['okf'] if use_fut else r['ok']
        p[~ok] = np.nan; out[(r['day'], r['c'])] = p
    for d in sorted(set(dy)):
        te = dy == d; m = ridge_fit(X[~te], y[~te])
        for r in rs:
            if r['day'] == d: apply(m, r)
    full = ridge_fit(X, y)
    for r in recs:
        if r['day'] in test and (r['fut'] or not use_fut) and all(c in r['X'] for c in cols): apply(full, r)
    return out, full


# ───────────────────────── ③ 전환 알아채기 ─────────────────────────
#   값이 지난 R초 안 새 저점(고점)을 찍을 때마다 '저점 후보'가 생긴다. 후보는 더 낮은 값이 나오면 새 후보로 바뀐다.
#   알아채는 방법(켜짐 조건)이 후보가 살아 있는 동안(최대 3분) 처음 참이 된 초 = 알림. 그 후보가 진짜 R초 파동 저점(xray/flowturn 정의)이면 맞음.
#   값만 보는 방법 = 저점에서 k틱 반등(호가 가운데 값 기준). 막대·점수 = 그 종목 전날 분포의 q 분위 이상(저점) / (1−q) 분위 이하(고점).
QS = [0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.93, 0.95, 0.97, 0.98, 0.99]
KS = [0.5, 1, 1.5, 2, 3, 4]
NEW_BARS = {'잔량 최우선(지금)': 'qi1', '잔량 2단계(지금)': 'qi2', '체결 10초': 'ti10', '체결 30초': 'ti30', '입출 30초': 'fl30', '입출 60초': 'fl60',
            '최우선 주문 흐름 30초': 'ofi1_30', '입출 빠른−느린': 'fld30_300', '대장주 30초 등락': 'lret30', '대장주 주문 흐름 30초': 'lofi30', '선물 30초 등락': 'fret30'}


def next_on(on):
    L_ = len(on); idx = np.where(on, np.arange(L_), L_)
    return np.minimum.accumulate(idx[::-1])[::-1]


def cand_events(x, R):
    """지난 R초 최저보다 더 낮아진 초들(x 는 NaN 없는 배열 — 고점은 −H 를 넣음)"""
    prev = np.concatenate([[np.inf], tmin(x, R)[:-1]])
    return np.where(x < prev)[0]


def quants(recs, series, qs=None):
    """종목마다 그날 분포의 분위(다음 날 켜짐 기준으로 씀) — {(날, 종목): {이름: 분위 배열}}"""
    qs = qs or QS; out = {}
    for r in recs:
        o = {}
        for nm, a in series(r).items():
            v = a[r['ok'] & np.isfinite(a)]
            if len(v) > 1000: o[nm] = np.quantile(v, sorted(set(qs + [1 - q for q in qs])))
        out[(r['day'], r['c'])] = o
    return out


def step_turn(recs, days, scores=None, prevq=None, first_prev=None, qs=None, ks=None, pair=None):
    """③ 파동·쪽·방법·기준마다: 알림 수 · 맞은 수 · 진짜 전환 수 · 걸린 초 · 놓친 폭(틱) · 알림 뒤 1분·3분 움직임(틱, 알림 쪽으로)
    first_prev = 가장 앞 날의 '전날'(잠금 파일에 적어 둔 분위를 prevq 에 그 날짜로 넣어 줄 때) · qs·ks = 켜짐 기준·되돌림 틱 목록(비우면 QS·KS)
    pair = {(파동, 방법 열쇠): []} 를 주면 진짜 전환마다 (날, 걸린 초, 놓친 틱 — 못 잡았으면 NaN)을 차례로 모음(방법끼리 같은 전환을 짝지어 보려고)"""
    qs = qs or QS; ks = ks or KS
    alld = sorted({r['day'] for r in recs}); prev_day = {d: (alld[i - 1] if i else first_prev) for i, d in enumerate(alld)}
    qgrid = sorted(set(qs + [1 - q for q in qs]))

    def series(r):
        o = {nm: r['X'][k] for nm, k in {**NOW_BARS, **NEW_BARS}.items() if k in r['X']}
        for sn, sc in (scores or {}).items():
            if (r['day'], r['c']) in sc: o[sn] = sc[(r['day'], r['c'])]
        return o
    Q = quants(recs, series, qs)
    if prevq: Q.update({k: v for k, v in prevq.items() if k not in Q})
    acc = {}
    for r in recs:
        if r['day'] not in days: continue
        M, tk, ok = r['M'], r['tk'], r['ok']; Mz = np.nan_to_num(M, nan=np.nanmedian(M))
        pd_ = prev_day.get(r['day']); qq = Q.get((pd_, r['c'])) if pd_ else None; same = qq is None
        if qq is None: qq = Q[(r['day'], r['c'])]
        ser = series(r)
        f60 = np.full(LR, np.nan); f60[:-60] = (Mz[60:] - Mz[:-60]) / tk[:-60]; f180 = np.full(LR, np.nan); f180[:-180] = (Mz[180:] - Mz[:-180]) / tk[:-180]
        # 실제 호가 기준: 오름 알림 = 지금 매도호가에 사는 것과 1분 뒤 매도호가에 사는 것의 차이 · 내림 알림 = 지금 매수호가에 파는 것과 1분 뒤 매수호가에 파는 것의 차이(틱, +면 지금이 유리)
        ap_ = np.where(r['okq'], r['ap'], np.nan); bp_ = np.where(r['okq'], r['bp'], np.nan)
        xa60 = np.full(LR, np.nan); xa60[:-60] = (ap_[60:] - ap_[:-60]) / tk[:-60]; xb60 = np.full(LR, np.nan); xb60[:-60] = (bp_[:-60] - bp_[60:]) / tk[:-60]
        for nm, R in SCALES.items():
            hs, ls = r['turn'][nm]
            for side, x, truth, sg in (('lo', np.where(np.isfinite(r['Lo']), r['Lo'], np.inf), set(ls), 1.0), ('hi', np.where(np.isfinite(r['H']), -r['H'], np.inf), set(hs), -1.0)):
                ev = cand_events(x, R)
                if not len(ev): continue
                nxt_ev = np.concatenate([ev[1:], [LR]]); keep = (ev < LR - R) & (ev >= R) & ok[ev]          # 다음 후보는 모든 새 저점 기준(채점에서 빼는 초의 새 저점도 앞 후보를 끝냄)
                ev, nxt_ev = ev[keep], nxt_ev[keep]
                if not len(ev): continue
                lim = np.minimum(nxt_ev - 1, ev + 180); is_true = np.array([int(t) in truth for t in ev])
                ext = tmin(x, R)                                         # 지금 후보 값(지난 R초 최저 · 고점이면 −최고)
                n_true = int(is_true.sum())
                dets = []
                for k in ks: dets.append((('값만: k틱 되돌림', k), (sg * Mz - ext) >= k * tk if side == 'lo' else (-Mz - ext) >= k * tk))
                for sn, a in ser.items():
                    if sn not in qq: continue
                    for q in qs:
                        if side == 'lo': th = qq[sn][qgrid.index(q)]; on = np.nan_to_num(a, nan=-np.inf) >= th
                        else: th = qq[sn][qgrid.index(1 - q)]; on = np.nan_to_num(a, nan=np.inf) <= th
                        dets.append(((sn, q), on))
                for key, on in dets:
                    a_ = next_on(on)[ev]; fired = a_ <= lim; at = a_[fired]; tr_ = is_true[fired]
                    o = acc.setdefault((nm, key), {'al': 0, 'hit': 0, 'true': 0, 'delay': [], 'slip': [], 'f60': [], 'f180': [], 'x60': [], 'sd': {}})
                    o['x60'] += (xa60[at] if side == 'lo' else xb60[at]).tolist()
                    o['al'] += int(fired.sum()); o['hit'] += int(tr_.sum()); o['true'] += n_true
                    o['delay'] += (at[tr_] - ev[fired][tr_]).tolist()
                    o['slip'] += (np.abs(Mz[at[tr_]] * sg - ext[ev[fired][tr_]]) / tk[at[tr_]]).tolist()
                    o['f60'] += (sg * f60[at]).tolist(); o['f180'] += (sg * f180[at]).tolist()
                    sdk = (r['day'], r['c']); o['sd'][sdk] = o['sd'].get(sdk, 0) + int(fired.sum())
                    if pair is not None and (nm, key) in pair:
                        ht = (fired & is_true)[is_true]; ac = np.minimum(a_, LR - 1)[is_true]; et = ev[is_true]
                        pair[(nm, key)] += [(r['day'], float(x - e) if h_ else np.nan, float(abs(Mz[x] * sg - ext[e]) / tk[x]) if h_ else np.nan) for h_, x, e in zip(ht, ac, et)]
    out = {}
    for (nm, key), o in acc.items():
        f60 = np.array(o['f60'], float); f180 = np.array(o['f180'], float); nsd = len(o['sd'])          # 그 방법을 쓸 수 있던 종목·날 수(선물은 선물 원문이 있는 날만)
        out[(nm, key)] = {'per_day': o['al'] / max(nsd, 1), 'true_per_day': o['true'] / max(nsd, 1), 'nsd': nsd, 'al': o['al'], 'hit': o['hit'], 'true': o['true'], 'prec': o['hit'] / o['al'] if o['al'] else None, 'rec': o['hit'] / o['true'] if o['true'] else None,
                          'delay': float(np.median(o['delay'])) if o['delay'] else None, 'delay_mean': float(np.mean(o['delay'])) if o['delay'] else None,
                          'slip': float(np.mean(o['slip'])) if o['slip'] else None,
                          'f60': float(np.nanmean(f60)) if len(f60) else None, 'f180': float(np.nanmean(f180)) if len(f180) else None,
                          'x60': float(np.nanmean(o['x60'])) if len(o['x60']) and np.isfinite(o['x60']).any() else None,
                          'f60_se': float(np.nanstd(f60) / np.sqrt(max(np.isfinite(f60).sum(), 1))) if len(f60) else None}
    return out, Q


def match(T, nm, name, target, keys=None):
    """그 방법의 기준들 가운데 하루 알림 수가 target 에 가장 가까운 것"""
    best = None
    for (n_, key), o in T.items():
        if n_ != nm or key[0] != name or not o['al'] or o['delay'] is None: continue
        d = abs(np.log(max(o['per_day'], 1e-9) / target))
        if best is None or d < best[0]: best = (d, key, o)
    return best


# ───────────────────────── ④ 그날 흐름(이 부분만 3분 규칙 예외 — 사용자 선택 2026-12-24) ─────────────────────────
#   예측 시점: 장 시작 전(08:50, 넥스트레이드 프리마켓 08:00~08:50 값) · 장 초반(09:05·09:10·09:30) · 매시(10~15시)
#   맞히는 것: up 그 시각보다 종가가 높은가(장 시작 전은 시가보다) · trend 추세일(|종가−시가| ÷ (고가−저가) ≥ 0.5) · hh·ll 남은 장에서 고가·저가를 새로 쓰는가 · hf 그날 고점이 저점보다 먼저인가
TAUS = [('장 시작 전', 3000), ('09:05', 3900), ('09:10', 4200), ('09:30', 5400), ('10:00', 7200), ('11:00', 10800), ('12:00', 14400), ('13:00', 18000), ('14:00', 21600), ('15:00', 25200)]
I_CLOSE = 27300                       # 15:35 — 종가 동시호가 체결(15:30 뒤 임의 종료) 다음
I_END = 27060


def day_rows(inp, days):
    rows = []; prev_close = {}
    for day in days:
        z, meta = load_day(inp, day)
        if z is None: continue
        fut = None
        if 'K200F_P' in z.files:
            fp, fb, fa = z['K200F_P'].astype(float), z['K200F_bp1'].astype(float), z['K200F_ap1'].astype(float)
            fm = np.where(np.isfinite(fb) & np.isfinite(fa) & (fa > fb), (fb + fa) / 2, fp)
            if np.isfinite(fm).any(): fut = {'M': ffill(fm), 'first': int(np.where(np.isfinite(fm))[0][0]), 'ctb': np.cumsum(z['K200F_tb'].astype(float)), 'cts': np.cumsum(z['K200F_ts'].astype(float))}
        per = {}
        for c in meta['codes']:
            g = lambda k: z[f'{c}_{k}']
            P = g('P').astype(float); V = g('V').astype(float); H = g('H').astype(float); Lo = g('Lo').astype(float)
            tr0 = np.where(V[3600:3720] > 0)[0]
            if not len(tr0) or not np.isfinite(P[I_CLOSE]): continue
            io = 3600 + int(tr0[0]); O = float(P[io]); C = float(P[I_CLOSE])
            bp, ap, hc = g('bp1').astype(float), g('ap1').astype(float), g('hc')
            okq = (hc == 0) & np.isfinite(bp) & np.isfinite(ap) & (bp > 0) & (ap > 0)
            M = np.where(okq, (bp + ap) / 2, P)
            Hh = np.where(np.arange(len(H)) >= io, np.nan_to_num(H, nan=-np.inf), -np.inf); Ll = np.where(np.arange(len(Lo)) >= io, np.nan_to_num(Lo, nan=np.inf), np.inf)
            Hh[I_END:] = -np.inf; Ll[I_END:] = np.inf; Hh[I_END - 1] = max(Hh[I_END - 1], C); Ll[I_END - 1] = min(Ll[I_END - 1], C)
            cmx = np.maximum.accumulate(Hh); cmn = np.minimum.accumulate(Ll); dH, dL = float(cmx[-1]), float(cmn[-1])
            iH, iL = int(np.argmax(Hh)), int(np.argmin(Ll))
            E = g('EV').astype(float); cs = lambda a: np.cumsum(np.nan_to_num(a))
            cu = {'tb': cs(g('tb')), 'ts': cs(g('ts')), 'tbL': cs(g('tbL')), 'tsL': cs(g('tsL')), 'b5': cs(E[:, EVI['b_in5']]), 's5': cs(E[:, EVI['s_in5']]), 'ba': cs(E[:, EVI['b_all']]), 'sa': cs(E[:, EVI['s_all']]),
                  'b50': cs(E[:, EVI['b_50']]), 's50': cs(E[:, EVI['s_50']]), 'aB': cs(E[:, EVI['addB5']]), 'aA': cs(E[:, EVI['addA5']]), 'cB': cs(E[:, EVI['canB5']]), 'cA': cs(E[:, EVI['canA5']]), 'V': cs(V)}
            BQ, AQ = g('BQ').astype(float), g('AQ').astype(float)
            q10 = ratio(BQ.sum(1), AQ.sum(1)); q1 = ratio(BQ[:, 0], AQ[:, 0]); qt = ratio(np.nan_to_num(g('TB').astype(float)), np.nan_to_num(g('TA').astype(float)))
            okb = (hc >= 0); cq = {'q10': cs(np.where(okb, q10, 0)), 'q1': cs(np.where(okb, q1, 0)), 'qt': cs(np.where(okb, qt, 0)), 'n': cs(okb.astype(float))}
            rat = lambda b, s_, i0, i1: (lambda x, y: (x - y) / (x + y) if x + y > 0 else np.nan)(cu[b][i1] - cu[b][i0], cu[s_][i1] - cu[s_][i0])
            avg = lambda k, i0, i1: (cq[k][i1] - cq[k][i0]) / (cq['n'][i1] - cq['n'][i0]) if cq['n'][i1] - cq['n'][i0] > 0 else np.nan
            pre_v = cu['tb'][2999] + cu['ts'][2999]; pre_ok = pre_v > 0
            pre_i = np.where(np.isfinite(P[:3000]) & (V[:3000] > 0))[0]
            pre = {}
            if pre_ok and len(pre_i):
                p0, p1 = float(P[pre_i[0]]), float(P[2999])
                pre = {'프리마켓 체결 쏠림': rat('tb', 'ts', 0, 2999), '프리마켓 큰 체결 쏠림': rat('tbL', 'tsL', 0, 2999), '프리마켓 입출': rat('b5', 's5', 0, 2999), '프리마켓 등락': (p1 - p0) / p0 * 1e4,
                       '프리마켓 잔량 비율': avg('q10', 0, 2999)}
                pc = prev_close.get(c)
                if pc: pre['프리마켓 끝 값 vs 전날 종가'] = (p1 - pc) / pc * 1e4
            trend = abs(C - O) / (dH - dL) >= 0.5 if dH > dL else None
            for tn, ti in TAUS:
                if tn == '장 시작 전':
                    if not pre: continue
                    ref = O; X = dict(pre); hh = ll = None
                else:
                    if ti <= io + 60 or not np.isfinite(M[ti]): continue
                    ref = float(M[ti]); a0 = io
                    X = {'체결 누적': rat('tb', 'ts', a0, ti), '큰 체결 누적': rat('tbL', 'tsL', a0, ti), '입출 누적(5호가)': rat('b5', 's5', a0, ti), '입출 누적(전 단계)': rat('ba', 'sa', a0, ti),
                         '입출 누적(5천만 이상)': rat('b50', 's50', a0, ti), '진입만 누적': rat('aB', 'aA', a0, ti), '세력(10호가 잔량) 평균': avg('q10', a0, ti), '총잔량 비율 평균': avg('qt', a0, ti),
                         '최우선 잔량 평균': avg('q1', a0, ti), '값만: 시가 대비 등락': (ref - O) / O * 1e4,
                         '값만: 그날 범위 안 자리': (ref - cmn[ti]) / (cmx[ti] - cmn[ti]) if cmx[ti] > cmn[ti] else np.nan}
                    if ti - a0 > 1800:
                        X['체결 최근 30분'] = rat('tb', 'ts', ti - 1800, ti); X['입출 최근 30분'] = rat('b5', 's5', ti - 1800, ti); X['세력 최근 30분'] = avg('q10', ti - 1800, ti)
                        X['값만: 최근 30분 등락'] = (ref - float(M[ti - 1800])) / float(M[ti - 1800]) * 1e4 if np.isfinite(M[ti - 1800]) else np.nan
                    for k, v in pre.items():
                        if k in ('프리마켓 체결 쏠림', '프리마켓 입출'): X[k] = v
                    X['값만: 시가 갭(프리마켓 끝 대비)'] = (O - float(P[2999])) / float(P[2999]) * 1e4 if np.isfinite(P[2999]) and pre_ok else np.nan
                    if fut is not None and ti > fut['first'] + 60:
                        f0 = max(fut['first'], 3600); X['선물 등락(09:00부터)'] = (fut['M'][ti] - fut['M'][f0]) / fut['M'][f0] * 1e4
                        fb_, fs_ = fut['ctb'][ti] - fut['ctb'][f0], fut['cts'][ti] - fut['cts'][f0]; X['선물 체결 누적'] = (fb_ - fs_) / (fb_ + fs_) if fb_ + fs_ > 0 else np.nan
                    hh = bool(Hh[ti + 1:].max() > cmx[ti]); ll = bool(Ll[ti + 1:].min() < cmn[ti])
                rows.append({'day': day, 'c': c, 'tau': tn, 'X': X, 'ret': (C - ref) / ref * 1e4, 'up': None if C == ref else bool(C > ref), 'trend': trend, 'hh': hh, 'll': ll,
                             'hf': bool(iH < iL), 'tH': iH, 'tL': iL, 'O': O, 'C': C, 'er': abs(C - O) / (dH - dL) if dH > dL else np.nan})
            per[c] = C
        prev_close = per
    # 대장주 값(자기를 뺀 평균)을 다른 종목에 붙임
    idx = {(r['day'], r['c'], r['tau']): r for r in rows}
    for r in rows:
        src = [idx.get((r['day'], x, r['tau'])) for x in LEAD if x != r['c']]; src = [s_ for s_ in src if s_]
        for k in ('체결 누적', '입출 누적(5호가)', '프리마켓 체결 쏠림'):
            v = [s_['X'].get(k) for s_ in src if s_['X'].get(k) is not None and s_['X'].get(k) == s_['X'].get(k)]
            if v: r['X']['대장주 ' + k] = float(np.mean(v))
    return rows


def step_day(rows, nboot=2000, seed=7):
    """예측 시점·맞히는 것·후보마다: 가리는 힘(AUC) · 날을 통째로 다시 뽑은 90% 범위 · 같은 날 종목끼리만 견준 AUC · 날별로 평균해 방향이 맞은 날 수"""
    rng = np.random.default_rng(seed); out = {}
    days = sorted({r['day'] for r in rows})
    for tn, _ in TAUS:
        rs = [r for r in rows if r['tau'] == tn]
        if not rs: continue
        feats_ = sorted({k for r in rs for k in r['X']})
        for tg in ('up', 'trend', 'hh', 'll', 'hf'):
            if tg in ('hh', 'll') and tn == '장 시작 전': continue
            if tg in ('trend', 'hf') and tn not in ('장 시작 전', '09:05', '09:10', '09:30', '10:00'): continue
            for f in feats_:
                d = [(r['day'], r['X'][f], r[tg], r['ret']) for r in rs if r['X'].get(f) is not None and r['X'][f] == r['X'][f] and r[tg] is not None]
                if len(d) < 20: continue
                dy = np.array([x[0] for x in d]); x = np.array([x[1] for x in d], float); y = np.array([x[2] for x in d], bool); rt_ = np.array([x[3] for x in d], float)
                if tg in ('trend',): xs = np.abs(x)                                   # 추세일은 쏠림의 '크기'로
                else: xs = x
                a = auc(xs, y)
                if a != a: continue
                # 날 통째 다시 뽑기
                ud = sorted(set(dy)); by = {u: np.where(dy == u)[0] for u in ud}; bs = []
                for _ in range(nboot):
                    ii = np.concatenate([by[u] for u in rng.choice(ud, len(ud))]); v = auc(xs[ii], y[ii])
                    if v == v: bs.append(v)
                lo, hi = (np.percentile(bs, [5, 95]) if len(bs) > 100 else (np.nan, np.nan))
                # 같은 날 종목끼리(날 평균을 뺌)
                xw = xs.copy()
                for u in ud: xw[by[u]] = xs[by[u]] - xs[by[u]].mean()
                yw_auc = np.nanmean([auc(xs[by[u]], y[by[u]]) for u in ud if 0 < y[by[u]].sum() < len(by[u])]) if any(0 < y[by[u]].sum() < len(by[u]) for u in ud) else np.nan
                # 날별 평균으로: 그날 종목 평균 후보 값의 부호(가운데 값 대비) 와 그날 종목 평균 결과
                o = {'n': len(d), 'days': len(ud), 'auc': float(a), 'lo': float(lo), 'hi': float(hi), 'within': float(yw_auc) if yw_auc == yw_auc else None, 'base': float(y.mean())}
                if tg == 'up': o['ic'] = corr(rank(x), rank(rt_))
                out[(tn, tg, f)] = o
    return out


# ───────────────────────── 고정(잠금)과 새 날 채점 ─────────────────────────
def fit_full(recs, days, cols, h, step=3, use_fut=False):
    rs = [r for r in recs if r['day'] in days and (r['fut'] or not use_fut)]
    X, Ym = mat(rs, cols, h, step, use_fut)
    m = ridge_fit(X, np.clip(Ym[:, 0], -8, 8))
    return {'cols': list(cols), 'h': h, 'fut': bool(use_fut), 'mu': m['mu'].astype(float).tolist(), 'sd': m['sd'].astype(float).tolist(), 'w': m['w'].astype(float).tolist(), 'b': m['b'], 'n': int(len(X)), 'days': list(days)}


def model_score(model, r):
    """고정한 계수로 그 종목·날의 1초 점수(틱) — 쓸 수 없는 초는 NaN"""
    if any(c not in r['X'] for c in model['cols']): return None
    if model['fut'] and not r['fut']: return None
    Xa = np.column_stack([r['X'][c] for c in model['cols']]).astype(np.float64)
    Z = np.clip((Xa - np.array(model['mu'])) / np.array(model['sd']), -6, 6); p = (Z @ np.array(model['w']) + model['b']).astype(np.float32)
    p[~(r['okf'] if model['fut'] else r['ok'])] = np.nan
    return p


def pred_stats(r, p, h):
    """한 종목·날 — 점수 p 가 뒤 h초 움직임을 얼마나 가리나: 순위 상관 · 방향 가리는 힘 · 점수가 센 위 10% 초에서 점수 쪽으로 번 평균(틱, 호가 가운데 값) ·
    실제 호가 기준(위 10% 초: 지금 매도호가에 사는 것 − h초 뒤 매도호가 / 아래 10% 초: 지금 매수호가에 파는 것 − h초 뒤 매수호가, 틱 · +면 지금이 유리)"""
    y = r['Y'][h]; m = np.isfinite(p) & np.isfinite(y)
    if m.sum() < 2000: return None
    tkbp = r['tk'] / r['M'] * 1e4; yy = (y / tkbp)[m]; pp = p[m]; nz = yy != 0
    top = np.abs(pp) >= np.quantile(np.abs(pp), 0.9)
    ap_ = np.where(r['okq'], r['ap'], np.nan); bp_ = np.where(r['okq'], r['bp'], np.nan); tk = r['tk']
    xa = np.full(LR, np.nan); xa[:-h] = (ap_[h:] - ap_[:-h]) / tk[:-h]; xb = np.full(LR, np.nan); xb[:-h] = (bp_[:-h] - bp_[h:]) / tk[:-h]
    hi_ = m & (p >= np.quantile(pp, 0.9)); lo_ = m & (p <= np.quantile(pp, 0.1))
    ex = np.concatenate([xa[hi_], xb[lo_]]); ex = ex[np.isfinite(ex)]
    allx = np.concatenate([xa[m], xb[m]]); allx = allx[np.isfinite(allx)]
    return {'ic': corr(rank(pp), rank(yy)), 'auc': auc(pp[nz], yy[nz] > 0), 'top': float(np.mean(np.sign(pp[top]) * yy[top])), 'exec': float(ex.mean()) if len(ex) else np.nan, 'exec_any': float(allx.mean()) if len(allx) else np.nan}


def eval_models(recs, days, models):
    out = {}
    for nm, md in models.items():
        res = []
        for r in recs:
            if r['day'] not in days: continue
            p = model_score(md, r)
            if p is None: continue
            s = pred_stats(r, p, md['h'])
            if s: res.append((r['day'], r['c'], s))
        if not res: continue
        g = lambda k: agg_tbl([x[2][k] for x in res])
        out[nm] = {'n': len(res), 'ic': g('ic'), 'auc': float(np.nanmean([x[2]['auc'] for x in res])), 'auc_gt': int(sum(x[2]['auc'] > 0.5 for x in res)), 'top': g('top'), 'exec': g('exec'), 'exec_any': g('exec_any'),
                   'rows': [(d, c, {k: (None if v != v else round(float(v), 4)) for k, v in s.items()}) for d, c, s in res]}
    return out


# ───────────────────────── 연구 한 번 돌리기 · 잠금 · 새 날 검증 ─────────────────────────
SCORE_SERIES = {'점수: 값·거래량만': ('값·거래량만', False), '점수: 종목 호가·체결 전부': ('+종목 호가·체결(새 후보)', False), '점수: 추린 8개': ('추린 종목 8개', False),
                '점수: 추린 8개 + 값 3개': ('추린 종목 8개 + 값 3개', False), '점수: 추린 8개 + 대장주': ('추린 종목 8개 + 대장주 2개', False),
                '점수: 추린 8개 + 대장주 + 선물': ('추린 종목 8개 + 대장주 2개 + 선물 2개', True)}
FUT_SETS = ['값·거래량만', '+대장주', '+선물', '추린 종목 8개 + 대장주 2개', '추린 종목 8개 + 대장주 2개 + 선물 2개']
H_SCORE = 60
DAY_CANDS = [  # 그날 흐름 고정 후보(8거래일로는 가릴 수 없어 방향만 적어 두고 새 날로 쌓음): (예측 시점, 후보, 맞히는 것, 기대 쪽 '+' 값이 클수록 참 / '-' 값이 클수록 거짓, 견줄 값만 후보)
    ('장 시작 전', '프리마켓 등락', 'hf', '+', None), ('장 시작 전', '프리마켓 등락', 'up', '-', None), ('장 시작 전', '프리마켓 입출', 'hf', '+', None),
    ('09:10', '입출 누적(5호가)', 'hh', '+', '값만: 그날 범위 안 자리'), ('09:30', '입출 누적(5호가)', 'hh', '+', '값만: 그날 범위 안 자리'), ('09:30', '체결 누적', 'up', '+', '값만: 시가 대비 등락'),
    ('09:30', '세력(10호가 잔량) 평균', 'trend', '+', '값만: 시가 대비 등락'), ('10:00', '체결 누적', 'up', '+', '값만: 시가 대비 등락'),
    ('13:00', '세력 최근 30분', 'll', '+', '값만: 그날 범위 안 자리'), ('13:00', '체결 누적', 'hh', '+', '값만: 그날 범위 안 자리'), ('13:00', '대장주 프리마켓 체결 쏠림', 'up', '+', None),
    ('14:00', '세력 최근 30분', 'll', '+', '값만: 그날 범위 안 자리')]


def jkey(d):
    """튜플 열쇠 → 글자(JSON 용)"""
    if isinstance(d, dict): return {('|'.join(str(x) for x in k) if isinstance(k, tuple) else str(k)): jkey(v) for k, v in d.items()}
    if isinstance(d, (list, tuple)): return [jkey(x) for x in d]
    if isinstance(d, (np.floating,)): return None if d != d else float(d)
    if isinstance(d, (np.integer,)): return int(d)
    if isinstance(d, (np.bool_,)): return bool(d)
    if isinstance(d, float) and d != d: return None
    return d


def turn_flat(T):
    return {f'{nm}|{key[0]}|{key[1]}': {k: v for k, v in o.items()} for (nm, key), o in T.items()}


def research(inp, out, dev, test, log_=log):
    t0 = time.time(); os.makedirs(out, exist_ok=True)
    recs = build(inp, dev + test)
    G = {}
    for r in recs: G.update(r['G'])
    R = {'dev': dev, 'test': test, 'n_dev': len([r for r in recs if r['day'] in dev]), 'n_test': len([r for r in recs if r['day'] in test])}
    R['screen_dev'] = step_screen(recs, dev); R['screen_test'] = step_screen(recs, test) if test else {}; log_('① 후보 하나씩', f'{time.time() - t0:.0f}초')
    lodo, bl = step_model(recs, dev); R['lodo'] = {f'{h}|{bn}': {k: v for k, v in o.items() if k != 'rows'} for (h, bn), o in lodo.items()}; R['blocks'] = bl
    fdev = [d for d in dev if any(r['day'] == d and r['fut'] for r in recs)]; R['fut_days'] = fdev
    lf, blf = step_model(recs, fdev, use_fut=True) if len(fdev) >= 2 else ({}, [])
    R['lodo_fut'] = {f'{h}|{bn}': {k: v for k, v in o.items() if k != 'rows'} for (h, bn), o in lf.items()}; R['blocks_fut'] = blf; log_('② 묶음(날 하나씩 빼고)', f'{time.time() - t0:.0f}초')
    BL = blocks(G, True, False); BLF = blocks(G, True, True); models = {}
    for h in HZ:
        for bn, cols in BL.items(): models[f'{bn}|{h}'] = fit_full(recs, dev, cols, h)
        if len(fdev) >= 2:
            for bn in FUT_SETS: models[f'{bn}|{h}|선물 있는 날'] = fit_full(recs, fdev, BLF[bn], h, use_fut=True)
    ev = eval_models(recs, test, models) if test else {}
    R['test_eval'] = {k: {kk: vv for kk, vv in v.items() if kk != 'rows'} for k, v in ev.items()}; R['test_rows'] = {k: v['rows'] for k, v in ev.items()}
    scores = {}
    for sn, (bn, uf) in SCORE_SERIES.items():
        if uf and len(fdev) < 2: continue
        scores[sn], _ = lodo_scores(recs, fdev if uf else dev, (BLF if uf else BL)[bn], H_SCORE, test=test, use_fut=uf)
    Td, Q = step_turn(recs, dev, scores); Tt, _ = step_turn(recs, test, scores) if test else ({}, None)
    R['turn_dev'] = turn_flat(Td); R['turn_test'] = turn_flat(Tt); log_('③ 전환 알아채기', f'{time.time() - t0:.0f}초')
    aq = {}
    for nm in SCALES:
        tg = Td[(nm, ('값만: k틱 되돌림', 2))]['per_day']; aq[nm] = {'값만 2틱 하루 알림': tg}
        for sn in list(NOW_BARS) + list(NEW_BARS) + list(scores):
            m = match(Td, nm, sn, tg)
            if m: aq[nm][sn] = m[1][1]
    rows = day_rows(inp, dev + test); D = step_day(rows); R['day'] = {f'{k[0]}|{k[1]}|{k[2]}': v for k, v in D.items()}
    d0 = [r for r in rows if r['tau'] == '09:30']
    R['day_facts'] = {'n': len(d0), 'days': sorted({r['day'] for r in d0}), 'trend': float(np.mean([bool(r['trend']) for r in d0])) if d0 else None, 'hf': float(np.mean([r['hf'] for r in d0])) if d0 else None,
                      'high_hour': {str(h): int(sum(1 for r in d0 if 9 + (r['tH'] - 3600) // 3600 == h)) for h in range(9, 16)}, 'low_hour': {str(h): int(sum(1 for r in d0 if 9 + (r['tL'] - 3600) // 3600 == h)) for h in range(9, 16)},
                      'by_day': {d: {'n': len([r for r in d0 if r['day'] == d]), 'up': int(sum(r['C'] > r['O'] for r in d0 if r['day'] == d)), 'mean_bp': float(np.mean([(r['C'] - r['O']) / r['O'] * 1e4 for r in d0 if r['day'] == d])),
                                     'trend': int(sum(bool(r['trend']) for r in d0 if r['day'] == d))} for d in sorted({r['day'] for r in d0})}}
    log_('④ 그날 흐름', f'{time.time() - t0:.0f}초')
    last = (test or dev)[-1]
    from datetime import datetime, timezone, timedelta
    lock = {'made': datetime.now(timezone(timedelta(hours=9))).strftime('%Y-%m-%d %H:%M:%S') + ' KST', 'dev': dev, 'test': test, 'fut_days': fdev, 'h_score': H_SCORE, 'hz': HZ, 'qs': QS,
            'bars': {'지금': NOW_BARS, '새': NEW_BARS}, 'slim': {'종목': SLIM, '대장주': SLIM_L, '선물': SLIM_F, '값': SLIM_P}, 'models': models, 'score_series': {k: list(v) for k, v in SCORE_SERIES.items() if k in scores},
            'alert_q': aq, 'quant_day': last, 'quant': {c: {k: v.tolist() for k, v in o.items()} for (d, c), o in Q.items() if d == last} if not test else None,
            'day_cands': [list(x) for x in DAY_CANDS],
            'ref': {'lodo': {k: {'ic': v['ic'][0], 'auc': v['auc'], 'top': v['top'][0]} for k, v in R['lodo'].items()}, 'test': {k: {'ic': v['ic'][0], 'auc': v['auc'], 'top': v['top'][0], 'exec': v['exec'][0]} for k, v in R['test_eval'].items()}},
            'pass': {'P1': "점수 '추린 8개'의 방향 가리는 힘(AUC)이 10·30·60초 모두에서 '값·거래량만'보다 높은 종목·날이 80% 이상",
                     'P2': "점수 '추린 8개' 위·아래 10% 초에서 1분 뒤보다 지금 사고파는 것이 평균 0.3틱 이상 유리하고 '값·거래량만'보다 큼(실제 호가 기준)",
                     'P3': "10분 파동에서 같은 켜짐 기준(q)으로 '값만 2틱 되돌림'보다 놓친 폭이 작고 알림 뒤 1분 움직임(실제 호가)이 크며, 맞은 비율은 5%p 넘게 낮지 않음",
                     'P4': "10분 파동에서 '입출 지금(300초)'보다 걸린 초가 짧고 놓친 폭이 작음",
                     'D': '그날 흐름 후보는 새 날 20거래일이 쌓일 때까지 판정하지 않고 기록만(방향이 기대 쪽인지, 값만 후보보다 나은지)'}}
    if test:                                                    # 첫 검증 날의 켜짐 기준 = 마지막 날 분포(점수는 고정 계수로 낸 값)
        def series(r):
            o = {nm: r['X'][k] for nm, k in {**NOW_BARS, **NEW_BARS}.items() if k in r['X']}
            for sn in scores:
                if (r['day'], r['c']) in scores[sn]: o[sn] = scores[sn][(r['day'], r['c'])]
            return o
        Ql = quants([r for r in recs if r['day'] == last], series); lock['quant'] = {c: {k: v.tolist() for k, v in o.items()} for (d, c), o in Ql.items()}
    json.dump(jkey(R), open(os.path.join(out, 'flowlead.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(jkey(lock), open(os.path.join(out, 'flowlead_lock.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    open(os.path.join(out, 'flowlead.md'), 'w', encoding='utf-8').write(md_research(jkey(R), jkey(lock)))
    log_('끝', f'{time.time() - t0:.0f}초 →', out)
    return R, lock


def verify(inp, out, lock, days, log_=log, prev_rows=None):
    """고정한 것(계수·켜짐 기준·후보)을 새 날에 그대로 — 새로 맞추지 않음.
    prev_rows = 앞선 검증들이 쌓아 둔 그날 흐름 기록(xray/results/flowlead_dayrows.json) — 이번 날을 더해 <out>/flowlead_dayrows.json 으로 다시 내놓음(그날 흐름 후보는 쌓인 날 전체로 봄)"""
    t0 = time.time(); os.makedirs(out, exist_ok=True)
    recs = build(inp, days); days = sorted({r['day'] for r in recs})
    V = {'days': days, 'n': len(recs), 'lock_made': lock['made'], 'lock_dev': lock['dev'], 'lock_test': lock['test']}
    if not recs:
        json.dump(V, open(os.path.join(out, 'flowlead_verify.json'), 'w', encoding='utf-8'), ensure_ascii=False); open(os.path.join(out, 'flowlead_verify.md'), 'w', encoding='utf-8').write('새 날 1초 표 없음 — 확인 불가\n'); return V
    V['screen'] = step_screen(recs, days)
    ev = eval_models(recs, days, lock['models']); V['eval'] = {k: {kk: vv for kk, vv in v.items() if kk != 'rows'} for k, v in ev.items()}; V['eval_rows'] = {k: v['rows'] for k, v in ev.items()}
    scores = {}
    for sn, (bn, uf) in lock['score_series'].items():
        md = lock['models'].get(f'{bn}|{lock["h_score"]}' + ('|선물 있는 날' if uf else ''))
        if not md: continue
        sc = {}
        for r in recs:
            p = model_score(md, r)
            if p is not None: sc[(r['day'], r['c'])] = p
        scores[sn] = sc
    prevq = {(lock['quant_day'], c): {k: np.array(v) for k, v in o.items()} for c, o in (lock.get('quant') or {}).items()}
    T, _ = step_turn(recs, days, scores, prevq=prevq, first_prev=lock['quant_day']); V['turn'] = turn_flat(T)
    rows = day_rows(inp, days); new = [{'day': r['day'], 'c': r['c'], 'tau': r['tau'], 'ret': r['ret'], 'up': r['up'], 'trend': r['trend'], 'hh': r['hh'], 'll': r['ll'], 'hf': r['hf'],
                                         'X': {k: (None if v is None or v != v else round(float(v), 4)) for k, v in r['X'].items()}} for r in rows]
    acc = {}
    if prev_rows and os.path.exists(prev_rows):
        try:
            for r in json.load(open(prev_rows, encoding='utf-8')): acc[(r['day'], r['c'], r['tau'])] = r
        except Exception as e: log_('앞선 그날 흐름 기록을 못 읽음 — 이번 날만', type(e).__name__)
    for r in new: acc[(r['day'], r['c'], r['tau'])] = r
    V['day_rows'] = [jkey(acc[k]) for k in sorted(acc)]; V['day_days'] = sorted({k[0] for k in acc})
    json.dump(V['day_rows'], open(os.path.join(out, 'flowlead_dayrows.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    # 판정
    J = {}
    ex = {int(k.split('|')[1]): v for k, v in ev.items() if k.startswith('추린 종목 8개|') and k.count('|') == 1}; pz = {int(k.split('|')[1]): v for k, v in ev.items() if k.startswith('값·거래량만|') and k.count('|') == 1}
    wins = tot = 0
    for h in (10, 30, 60):
        if h in ex and h in pz:
            a = {(d, c): s['auc'] for d, c, s in ex[h]['rows']}; b = {(d, c): s['auc'] for d, c, s in pz[h]['rows']}
            for k in a:
                if k in b and a[k] is not None and b[k] is not None: tot += 1; wins += a[k] > b[k]
    J['P1'] = {'ok': bool(tot and wins / tot >= 0.8), 'wins': int(wins), 'n': int(tot)}
    if 60 in ex and 60 in pz: J['P2'] = {'ok': bool(ex[60]['exec'][0] >= 0.3 and ex[60]['exec'][0] > pz[60]['exec'][0]), 'slim': ex[60]['exec'][0], 'price': pz[60]['exec'][0]}
    nm = '10분'; q = (lock['alert_q'].get(nm) or {}).get('점수: 추린 8개'); a = T.get((nm, ('점수: 추린 8개', q))); b = T.get((nm, ('값만: k틱 되돌림', 2))); qn = (lock['alert_q'].get(nm) or {}).get('입출 지금(300초)'); c_ = T.get((nm, ('입출 지금(300초)', qn)))
    if a and b and a['slip'] is not None and b['slip'] is not None:
        J['P3'] = {'ok': bool(a['slip'] < b['slip'] and (a['x60'] or -9) > (b['x60'] or -9) and a['prec'] >= b['prec'] - 0.05), 'slip': [a['slip'], b['slip']], 'x60': [a['x60'], b['x60']], 'prec': [a['prec'], b['prec']], 'per_day': [a['per_day'], b['per_day']]}
    if a and c_ and a['delay'] is not None and c_['delay'] is not None: J['P4'] = {'ok': bool(a['delay'] < c_['delay'] and a['slip'] < c_['slip']), 'delay': [a['delay'], c_['delay']], 'slip': [a['slip'], c_['slip']], 'per_day': [a['per_day'], c_['per_day']]}
    V['judge'] = J
    json.dump(jkey(V), open(os.path.join(out, 'flowlead_verify.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    open(os.path.join(out, 'flowlead_verify.md'), 'w', encoding='utf-8').write(md_verify(jkey(V), lock))
    log_('검증 끝', days, f'{time.time() - t0:.0f}초', '판정', {k: v['ok'] for k, v in J.items()})
    return V


# ───────────────────────── 같은 횟수로 맞춘 견줌(mode fair) ─────────────────────────
#   잠금의 켜짐 기준은 '값만 2틱 되돌림'의 하루 알림 수에 맞춘 것. 지금 입출 막대는 기준을 가장 낮은 50% 로 둬도 10분·30분 파동에서 그 절반만 켜져 횟수가 다르다.
#   그래서 새 점수의 기준을 올려 지금 입출 막대와 하루 알림 수를 같게 맞춰 견주고(기준은 고르는 날에서만 정함), 둘 다 잡은 같은 전환끼리 짝지어 누가 먼저 알렸는지도 본다.
QF = sorted(set(QS + [0.96, 0.975] + [round(0.98 + i / 1000, 3) for i in range(1, 10)]))
KF = [2, 3]
NOW1, SC8 = ('입출 지금(300초)', 0.5), '점수: 추린 8개'


def fair(inp, out, dev, test, log_=log):
    t0 = time.time(); os.makedirs(out, exist_ok=True); recs = build(inp, dev + test); G = {}
    for r in recs: G.update(r['G'])
    sc, _ = lodo_scores(recs, dev, blocks(G, True, False)['추린 종목 8개'], H_SCORE, test=test); S = {SC8: sc}
    Td, Q = step_turn(recs, dev, S, qs=QF, ks=KF); F = {'dev': dev, 'test': test, 'scale': {}}
    for nm in SCALES:
        q = match(Td, nm, SC8, Td[(nm, NOW1)]['per_day'])[1][1]; qa = match(Td, nm, SC8, Td[(nm, ('값만: k틱 되돌림', 2))]['per_day'])[1][1]
        q30 = match(Td, nm, '입출 30초', Td[(nm, NOW1)]['per_day'])[1][1]                     # 식은 그대로 두고 창만 300초 → 30초
        F['scale'][nm] = {'q_same': q, 'q_lock': qa, 'm': {'입출 지금': NOW1, '입출 30초(같은 횟수)': ('입출 30초', q30), '새 점수(같은 횟수)': (SC8, q), '새 점수(잠금 기준)': (SC8, qa), '값만 2틱': ('값만: k틱 되돌림', 2), '값만 3틱': ('값만: k틱 되돌림', 3)}}
    for tag, days in (('dev', dev), ('test', test)):
        pair = {(nm, k): [] for nm, o in F['scale'].items() for k in o['m'].values()}; T, _ = step_turn(recs, days, S, prevq=Q, qs=QF, ks=KF, pair=pair)
        for nm, o in F['scale'].items():
            o[tag] = {k: T[(nm, key)] for k, key in o['m'].items()}; pr = o.setdefault('pair_' + tag, {})
            for a, b in (('입출 30초(같은 횟수)', '입출 지금'), ('새 점수(같은 횟수)', '입출 지금'), ('값만 3틱', '입출 지금'), ('새 점수(잠금 기준)', '값만 2틱'), ('새 점수(같은 횟수)', '값만 3틱')):
                A1, B1 = pair[(nm, o['m'][a])], pair[(nm, o['m'][b])]; x = np.array([p[1] - q_[1] for p, q_ in zip(A1, B1)]); y = np.array([p[2] - q_[2] for p, q_ in zip(A1, B1)]); d_ = np.array([p[0] for p in A1]); ok = np.isfinite(x)
                pr[f'{a} − {b}'] = {'true': len(x), 'n': int(ok.sum()), 'med': float(np.median(x[ok])), 'first': float((x[ok] < 0).mean()), 'same': float((x[ok] == 0).mean()), 'later': float((x[ok] > 0).mean()), 'slip': float(y[ok].mean()),
                                    'by_day': {d: float(np.median(x[ok & (d_ == d)])) for d in sorted(set(d_[ok]))}}
    json.dump(jkey(F), open(os.path.join(out, 'flowlead_fair.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    open(os.path.join(out, 'flowlead_fair.md'), 'w', encoding='utf-8').write(md_fair(jkey(F))); log_('같은 횟수 견줌 끝', f'{time.time() - t0:.0f}초'); return F


def md_fair(F):
    L_ = ['| 파동 | 방법 | 켜짐 기준 | 하루 알림 | 맞은 % | 잡은 % | 걸린 초 | 놓친 틱 | 뒤 1분(틱) | 확인 날: 하루 알림 | 맞은 % | 잡은 % | 걸린 초 | 놓친 틱 | 뒤 1분(틱) |', '|---' * 15 + '|']
    for nm, o in F['scale'].items():
        for k in ('입출 지금', '입출 30초(같은 횟수)', '새 점수(같은 횟수)', '값만 3틱'):
            crit = '—' if k.startswith('값만') else f"전날 분포 {o['m'][k][1] * 100:.1f}%"
            L_.append(f"| {nm} | {k} | {crit} | {tline(o['dev'][k])} | {tline(o['test'][k])} |")
    L_ += ['', '둘 다 잡은 같은 전환끼리(앞 방법 − 뒤 방법, −면 앞 방법이 먼저·덜 놓침):', '', '| 파동 | 견준 것 | 둘 다 잡은 전환 | 초 차이(가운데 값) | 앞이 먼저 · 같음 · 나중 % | 놓친 틱 차이 | 앞이 먼저인 날 | 확인 날: 둘 다 잡은 전환 | 초 차이 | 먼저 · 같음 · 나중 % | 놓친 틱 차이 |', '|---' * 11 + '|']
    for nm, o in F['scale'].items():
        for k in o['pair_dev']:
            a, b = o['pair_dev'][k], o['pair_test'][k]; f = lambda z: f"{z['med']:+.0f} | {z['first'] * 100:.0f} · {z['same'] * 100:.0f} · {z['later'] * 100:.0f} | {z['slip']:+.2f}"
            L_.append(f"| {nm} | {k} | {a['n']} | {f(a)} | {sum(v < 0 for v in a['by_day'].values())}/{len(a['by_day'])} | {b['n']} | {f(b)} |")
    return '\n'.join(L_) + '\n'


# ───────────────────────── 글(표) ─────────────────────────
KO = {'fl300': '입출 지금(판 식 300초)', 'ti300': '체결 지금(300초)', 'qi10a60': '세력 지금(10호가 잔량 60초 평균)', 'qi1': '잔량 최우선(지금)', 'qi2': '잔량 2단계(지금)', 'qi3': '잔량 3단계', 'qi5': '잔량 5단계',
      'qi10': '잔량 10단계(지금)', 'qtot': '총잔량 비율', 'qi1e10': '잔량 최우선 10초 평균', 'ti5': '체결 5초', 'ti10': '체결 10초', 'ti30': '체결 30초', 'ti60': '체결 60초', 'ti120': '체결 120초', 'tin10': '체결 건수 10초',
      'tiv10': '체결 10초(세기)', 'tiv60': '체결 60초(세기)', 'til30': '큰 체결 30초', 'tid30_300': '체결 30초 − 300초', 'fl10': '입출 10초', 'fl30': '입출 30초', 'fl60': '입출 60초', 'fl120': '입출 120초', 'fla30': '입출 30초(전 단계)',
      'fla300': '입출 300초(전 단계)', 'fl50_60': '입출 60초(5천만 원 이상)', 'fl50_300': '입출 300초(5천만 원 이상)', 'add30': '진입만 30초', 'can30': '취소만 30초', 'ord30': '진입+취소 30초(체결 뺌)', 'ofi1_5': '최우선 주문 흐름 5초',
      'ofi1_30': '최우선 주문 흐름 30초', 'ofi30': '5단계 주문 흐름 30초', 'fld30_300': '입출 30초 − 300초', 'dqi5_30': '잔량 5단계 30초 변화', 'lret30': '대장주 30초 등락', 'lret60': '대장주 60초 등락', 'lofi30': '대장주 주문 흐름 30초',
      'lti30': '대장주 체결 30초', 'lfl60': '대장주 입출 60초', 'gapL30': '대장주 − 종목 30초 등락', 'fret10': '선물 10초 등락', 'fret30': '선물 30초 등락', 'fret60': '선물 60초 등락', 'fofi30': '선물 주문 흐름 30초', 'fti30': '선물 체결 30초',
      'gapF30': '선물 − 종목 30초 등락', 'fqi5': '선물 5단계 잔량', 'pos180': '값: 3분 범위 안 자리', 'pos600': '값: 10분 범위 안 자리', 'ret30': '값: 30초 등락', 'ret60': '값: 1분 등락', 'ret180': '값: 3분 등락', 'volr60': '거래량 1분(평소 대비)'}
SHOW = ['fl300', 'ti300', 'qi10a60', 'qi1', 'qi2', 'qi10', 'ti10', 'tiv10', 'ti30', 'ti60', 'til30', 'fl10', 'fl30', 'fl60', 'fla30', 'fl50_60', 'add30', 'can30', 'ord30', 'ofi1_5', 'ofi1_30', 'ofi30', 'fld30_300',
        'lret30', 'lofi30', 'lti30', 'gapL30', 'fret30', 'fret60', 'fofi30', 'fti30', 'gapF30', 'fqi5', 'pos180', 'pos600', 'ret60', 'ret180', 'volr60']
TGN = {'up': '남은 장 방향(종가가 더 높음)', 'trend': '추세일', 'hh': '남은 장 고가 경신', 'll': '남은 장 저가 경신', 'hf': '고점이 저점보다 먼저'}


def f2(x, nd=2, plus=False): return '—' if x is None else (f'{x:+.{nd}f}' if plus else f'{x:.{nd}f}')
def pc(x, nd=1): return '—' if x is None else f'{x * 100:.{nd}f}'


def tbl_screen(Sd, St):
    L_ = ['| 후보 | 묶음 | 10초 | 30초 | 1분 | 3분 | 값 덜어 낸 뒤 30초 | 0 넘은 종목·날(30초) | 확인 날 30초 · 3분 |', '|---|---|---|---|---|---|---|---|---|']
    gk = {'price': '값·거래량', 'trade': '체결', 'flow': '주문 흐름', 'book': '잔량', 'lead': '대장주', 'fut': '선물'}
    for n in SHOW:
        o = Sd.get(n)
        if not o: continue
        c = [f"{f2(o[str(h)]['ic'][0], 3, True)} ({pc(o[str(h)]['auc'])})" if o.get(str(h)) else '—' for h in HZ]
        x = o.get('30') or {}; t = St.get(n) or {}
        L_.append(f"| {KO.get(n, n)} | {gk[o['g']]} | " + ' | '.join(c) + f" | {f2((x.get('pic') or [None])[0], 3, True) if x.get('pic') else '—'} | {x['ic'][2]}/{x['ic'][3]} | "
                  + (f"{f2(t['30']['ic'][0], 3, True)} · {f2(t['180']['ic'][0], 3, True)}" if t.get('30') and t.get('180') else '—') + ' |')
    return '\n'.join(L_)


def tbl_model(lodo, names, test=None, suffix=''):
    L_ = ['| 묶음 | 후보 수 | 10초 | 30초 | 1분 | 3분 |', '|---|---|---|---|---|---|']
    for bn in names:
        c = []; k_ = None
        for h in HZ:
            o = lodo.get(f'{h}|{bn}')
            if not o: c.append('—'); continue
            k_ = o['k']; c.append(f"{f2(o['ic'][0], 3)} · {pc(o['auc'])} · {f2(o['top'][0], 2, True)}틱")
        if k_ is None: continue
        L_.append(f'| {bn} | {k_} | ' + ' | '.join(c) + ' |')
    if test:
        L_ += ['', '확인 날(고른 날들로 맞춘 계수를 그대로): 순위 상관 · 방향 가리는 힘(%) · 점수 위아래 10% 초에서 지금 사고파는 것이 N초 뒤보다 유리한 폭(실제 호가, 틱)', '', '| 묶음 | 10초 | 30초 | 1분 | 3분 | 양(+)인 종목 |', '|---|---|---|---|---|---|']
        for bn in names:
            c = []; pos = '—'
            for h in HZ:
                o = test.get(f'{bn}|{h}{suffix}')
                if not o: c.append('—'); continue
                c.append(f"{f2(o['ic'][0], 3)} · {pc(o['auc'])} · {f2(o['exec'][0], 2, True)}틱"); pos = f"{o['ic'][2]}/{o['ic'][3]}" if h == 60 else pos
            if any(x != '—' for x in c): L_.append(f'| {bn} | ' + ' | '.join(c) + f' | {pos} |')
    return '\n'.join(L_)


def tline(o):
    if not o or not o.get('al') or o.get('delay') is None: return '— | — | — | — | — | —'
    return f"{o['per_day']:.1f} | {pc(o['prec'])} | {pc(o['rec'])} | {o['delay']:.0f} | {f2(o['slip'])} | {f2(o.get('x60'), 2, True)}"


def tbl_turn(Td, Tt, aq, nm, has_test=True):
    hd = '| 방법 | 켜짐 기준 | 하루 알림 | 맞은 % | 잡은 % | 걸린 초 | 놓친 틱 | 뒤 1분(틱) |' + (' 확인 날: 하루 알림 | 맞은 % | 잡은 % | 걸린 초 | 놓친 틱 | 뒤 1분(틱) |' if has_test else '')
    L_ = [hd, '|---' * (8 + (6 if has_test else 0)) + '|']
    def row(name, crit, key):
        a = Td.get(f'{nm}|{key}'); b = Tt.get(f'{nm}|{key}') if has_test else None
        L_.append(f'| {name} | {crit} | {tline(a)} |' + (f' {tline(b)} |' if has_test else ''))
    for k in (1.5, 2, 3): row(f'값만: 저점·고점에서 {k}틱 되돌림', '—', f'값만: k틱 되돌림|{k}')
    for sn, q in (aq.get(nm) or {}).items():
        if sn == '값만 2틱 하루 알림': continue
        row(sn, f'전날 분포 {q * 100:.0f}%', f'{sn}|{q}')
    if not has_test and nm in ('10분', '30분'):                    # 새 날 검증 글에만 — 잠금 기준은 '값만 2틱' 횟수에 맞춘 것이라 지금 입출 막대와는 횟수가 다름
        for q in (0.98, 0.99): row('점수: 추린 8개(지금 입출 막대와 횟수가 비슷한 기준)', f'전날 분포 {q * 100:.0f}%', f'점수: 추린 8개|{q}')
    return '\n'.join(L_)


def tbl_day(D, cands):
    L_ = ['| 예측 시점 | 후보 | 맞히는 것 | 기대 쪽 | 가리는 힘(AUC) | 날 다시 뽑은 90% 범위 | 같은 날 종목끼리 | 종목·날 · 날 | 견줄 값만 후보의 가리는 힘 |', '|---|---|---|---|---|---|---|---|---|']
    for tn, f, tg, sg, base in cands:
        o = D.get(f'{tn}|{tg}|{f}'); b = D.get(f'{tn}|{tg}|{base}') if base else None
        if not o: L_.append(f'| {tn} | {f} | {TGN[tg]} | {"클수록 참" if sg == "+" else "클수록 거짓"} | 확인 불가 | — | — | — | — |'); continue
        bs = '—' if not b else (f2(b['auc'], 3) if b['auc'] >= 0.5 else f"{f2(1 - b['auc'], 3)}(값이 낮을수록 참)")
        L_.append(f"| {tn} | {f} | {TGN[tg]} | {'클수록 참' if sg == '+' else '클수록 거짓'} | {f2(o['auc'], 3)} | {f2(o['lo'])}~{f2(o['hi'])} | {f2(o.get('within'), 3)} | {o['n']} · {o['days']} | {bs} |")
    return '\n'.join(L_)


def md_research(R, lock):
    Td, Tt = R['turn_dev'], R['turn_test']; has_t = bool(R['test']); F = R['day_facts']; L_ = []
    L_.append(f"# '빠르게 읽기 · 그날 흐름' 연구 — 계산 결과 표\n")
    L_.append(f"고른 날 {', '.join(R['dev'])} (종목·날 {R['n_dev']}) · 확인 날 {', '.join(R['test']) or '없음'} (종목·날 {R['n_test']}) · 선물 원문이 있는 고른 날 {', '.join(R['fut_days']) or '없음'}\n")
    L_.append('## ① 후보 하나씩 — 그 초 값과 뒤 N초 움직임(호가 가운데 값)의 순위 상관, 괄호는 방향 가리는 힘(%) — 고른 날\n'); L_.append(tbl_screen(R['screen_dev'], R['screen_test'])); L_.append('')
    L_.append("## ② 묶어서 — 날 하나씩 빼고 맞춘 점수: 순위 상관 · 방향 가리는 힘(%) · 점수가 센 위 10% 초에서 점수 쪽으로 번 평균(틱)\n"); L_.append(tbl_model(R['lodo'], R['blocks'], R['test_eval'] if has_t else None)); L_.append('')
    if R.get('lodo_fut'):
        L_.append('### 선물 원문이 있는 날만\n'); L_.append(tbl_model(R['lodo_fut'], R['blocks_fut'], R['test_eval'] if has_t else None, '|선물 있는 날')); L_.append('')
    L_.append('## ③ 전환 알아채기 — 같은 횟수로 켜지게 맞춘 뒤 견줌(켜짐 기준은 고른 날에서 값만 2틱 되돌림과 하루 알림 수가 가장 가까운 분위)\n')
    L_.append('맞은 % = 알림 가운데 진짜 그 파동 전환인 비율 · 잡은 % = 진짜 전환 가운데 3분 안에 알린 비율 · 걸린 초·놓친 틱 = 맞은 알림에서 전환 뒤 지난 초(가운데 값)와 전환 값에서 벌어진 폭(평균) · 뒤 1분 = 알림 쪽으로 지금 사고파는 것이 1분 뒤보다 유리한 폭(실제 호가)\n')
    for nm in SCALES:
        b = Td.get(f'{nm}|값만: k틱 되돌림|2') or {}
        L_.append(f"### {nm} 파동 — 진짜 전환 종목당 하루 {b.get('true_per_day', 0):.1f}번\n"); L_.append(tbl_turn(Td, Tt, lock['alert_q'], nm, has_t)); L_.append('')
    L_.append('## ④ 그날 흐름(이 부분만 3분 규칙 예외)\n')
    L_.append(f"종목·날 {F['n']} · 날 {len(F['days'])} · 추세일 {pc(F['trend'], 0)}% · 고점이 저점보다 먼저 {pc(F['hf'], 0)}% · 고점 시간대(시:종목·날) {F['high_hour']} · 저점 시간대 {F['low_hour']}\n")
    L_.append('| 날 | 종목 | 시가보다 종가가 높은 종목 | 시가→종가 평균(만분율) | 추세일 종목 |\n|---|---|---|---|---|')
    for d, o in F['by_day'].items(): L_.append(f"| {d} | {o['n']} | {o['up']} | {o['mean_bp']:+.0f} | {o['trend']} |")
    L_.append(''); L_.append(tbl_day(R['day'], lock['day_cands'])); L_.append('')
    L_.append('## 고정한 것\n')
    L_.append(f"- 만든 때 {lock['made']} · 계수는 고른 날만으로 맞춤 · 점수의 뒤 N초 = {lock['h_score']}초(전환 알아채기용)")
    L_.append('- 켜짐 기준(전날 분포 분위): ' + ' / '.join(f"{nm} {', '.join(f'{k} {v}' for k, v in aq.items() if k != '값만 2틱 하루 알림')}" for nm, aq in lock['alert_q'].items()))
    L_.append('- 판정 기준: ' + ' · '.join(f'{k} {v}' for k, v in lock['pass'].items()))
    return '\n'.join(L_) + '\n'


def md_verify(V, lock):
    L_ = [f"# '빠르게 읽기 · 그날 흐름' 고정 후보 — 새 날 검증 {', '.join(V['days'])}\n", f"잠금 {V['lock_made']} (고른 날 {lock['dev'][0]}~{lock['dev'][-1]} · 확인 날 {', '.join(lock['test'])}) · 새 날 종목·날 {V['n']} · 새로 맞춘 것 없음\n"]
    J = V['judge']; nmj = {'P1': '방향 가리기', 'P2': '실제 호가', 'P3': '전환(값만 대비)', 'P4': '전환(지금 막대 대비)'}
    L_.append('## 판정\n'); L_.append('| 기준 | 결과 | 숫자 |\n|---|---|---|')
    for k in ('P1', 'P2', 'P3', 'P4'):
        if k in J: L_.append(f"| {k} {nmj[k]} — {lock['pass'][k]} | {'통과' if J[k]['ok'] else '미달'} | {json.dumps({a: b for a, b in J[k].items() if a != 'ok'}, ensure_ascii=False)} |")
        else: L_.append(f"| {k} {nmj[k]} | 확인 불가 | — |")
    L_.append("\nP4 는 하루 알림 횟수가 다른 견줌입니다(지금 입출 막대는 기준을 가장 낮춰도 새 점수의 절반쯤만 켜짐). 통과해도 '같은 횟수에서 이만큼 빠르다'는 뜻이 아니며, 같은 횟수에 가까운 견줌은 10분·30분 표의 '횟수가 비슷한 기준' 줄입니다.")
    L_.append(''); L_.append('## 묶음 — 고정 계수: 순위 상관 · 방향 가리는 힘(%) · 실제 호가 유리 폭(틱)\n')
    names = ['값·거래량만', '+지금 막대 셋', '+종목 호가·체결(새 후보)', '+대장주', '추린 종목 8개', '추린 종목 8개 + 값 3개', '추린 종목 8개 + 대장주 2개']
    L_.append('| 묶음 | 10초 | 30초 | 1분 | 3분 | 양(+)인 종목·날 | 잠금 때 확인 날 1분 |\n|---|---|---|---|---|---|---|')
    for suf, nn in (('', names), ('|선물 있는 날', FUT_SETS)):
        for bn in nn:
            c = []; pos = '—'
            for h in HZ:
                o = V['eval'].get(f'{bn}|{h}{suf}')
                if not o: c.append('—'); continue
                c.append(f"{f2(o['ic'][0], 3)} · {pc(o['auc'])} · {f2(o['exec'][0], 2, True)}틱"); pos = f"{o['ic'][2]}/{o['ic'][3]}" if h == 60 else pos
            ref = (lock['ref']['test'] or {}).get(f'{bn}|60{suf}')
            if any(x != '—' for x in c): L_.append(f"| {bn}{' (선물 있는 날)' if suf else ''} | " + ' | '.join(c) + f" | {pos} | {(f2(ref['ic'], 3) + ' · ' + pc(ref['auc'])) if ref else '—'} |")
    L_.append(''); L_.append('## 후보 하나씩 — 순위 상관(방향 가리는 힘 %)\n'); L_.append(tbl_screen(V['screen'], {})); L_.append('')
    L_.append('## 전환 알아채기 — 잠금 때 정한 켜짐 기준 그대로\n')
    for nm in SCALES:
        b = V['turn'].get(f'{nm}|값만: k틱 되돌림|2') or {}
        L_.append(f"### {nm} 파동 — 진짜 전환 종목당 하루 {b.get('true_per_day', 0):.1f}번\n"); L_.append(tbl_turn(V['turn'], {}, lock['alert_q'], nm, False)); L_.append('')
    L_.append(f"## 그날 흐름 후보 — 잠금 뒤 쌓인 새 날 {len(V.get('day_days') or [])}일({', '.join(V.get('day_days') or [])}) · 20거래일 전에는 판정하지 않음\n"); L_.append('| 예측 시점 | 후보 | 맞히는 것 | 기대 쪽 | 새 날 가리는 힘(AUC) | 종목·날 |\n|---|---|---|---|---|---|')
    for tn, f, tg, sg, base in lock['day_cands']:
        d = [(r['X'].get(f), r[tg]) for r in V['day_rows'] if r['tau'] == tn and r['X'].get(f) is not None and r[tg] is not None]
        if len(d) < 4: L_.append(f"| {tn} | {f} | {TGN[tg]} | {'클수록 참' if sg == '+' else '클수록 거짓'} | 확인 불가(값 {len(d)}개) | {len(d)} |"); continue
        x = np.array([abs(a) if tg == 'trend' else a for a, _ in d], float); y = np.array([b for _, b in d], bool); a_ = auc(x, y)
        L_.append(f"| {tn} | {f} | {TGN[tg]} | {'클수록 참' if sg == '+' else '클수록 거짓'} | {f2(None if a_ != a_ else a_, 3)} | {len(d)} |")
    return '\n'.join(L_) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--in', dest='inp', default=''); ap.add_argument('--out', default='lead_res'); ap.add_argument('--mode', default='research')
    ap.add_argument('--dev', default=''); ap.add_argument('--test', default=''); ap.add_argument('--days', default=''); ap.add_argument('--lock', default=''); ap.add_argument('--prev-rows', dest='prev_rows', default='')
    A_ = ap.parse_args(); sp = lambda s: [d.strip() for d in s.split(',') if d.strip()]
    if A_.mode == 'verify':
        lock = json.load(open(A_.lock, encoding='utf-8')); verify(A_.inp, A_.out, lock, sp(A_.days), prev_rows=A_.prev_rows or None); return 0
    if A_.mode == 'fair': fair(A_.inp, A_.out, sp(A_.dev), sp(A_.test)); return 0
    research(A_.inp, A_.out, sp(A_.dev), sp(A_.test)); return 0


if __name__ == '__main__':
    sys.exit(main())

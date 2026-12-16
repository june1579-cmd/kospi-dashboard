#!/usr/bin/env python3
"""고점·저점 예측 연구 — 우리 기준(미래에셋·키움 X-Ray 와 같을 필요 없음).

2026-12-16 사용자: "6번제외 진행, 미래에셋이나 키움등의 x-ray 기준이 중요하지 않고 우리가 새로운 기준으로 고점과 저점의 예측가능성을 늘리기 위한 연구"
(앞서 고른 시험 1~5: ① 고정 후 새 날 검증 ② 구간 고점·저점으로 표본 늘리기 ③ 두 지표 묶기 ④ 엇갈림 ⑤ 장 시작 구간 채우기)
보는 시간은 1초~3분만(5분·30분 '뒤' 등락은 셈하지 않음) — 신호 뒤 30초~3분 안에 고점·저점이 오는가.

종목·날마다(이 파일) — 덩어리 장부(xray/analyze.Stock, flowpeak 의 기록 갈고리)로 큰 주문 사건을 되살린 뒤
  지표(1초마다, 모두 지난 것만 씀):
    흐름   = 세력 기준(전체·1억·5억 원·1,000주) × 5/10호가 × 수량/건수 × 식 7가지 × 창 5~300초 × (모두 | 활동이 최근 30분 평균 이상일 때만)
    잔량   = 걸려 있는 큰 주문 매수 쪽 비율(미분석 포함) × 기준 × 5/10호가 × 평균 1~300초
    가격   = 최근 1·3·10·30분 범위 안 자리, 30초~10분 등락, 시각, 체결 활발도, 10분 새 고가·저가
  고점·저점 = 앞뒤 3분·10분·30분 안에서 가장 높음(낮음) + 양쪽 2틱 이상 되돌림(처음 닿은 때) · 그날 최고가·최저가(처음 닿은 때)
  ① 맞힘 표(y) = 그 뒤 30초~3분 안에 고점(저점)이 옴 → 지표마다 AUC
  ② 구간 시험 = 고점(저점) 앞뒤 구간에서 지표 최대(최소)가 '닿기 3분 전~30초 전'에만 있는가 · 같은 셈을 아무 시각 30번
  ④ 엇갈림 = 10분 새 고가(저가)일 때 지표가 그 전 10분 최대(최소)보다 못 미침 → 30초~3분(0초~3분) 안 고점(저점) 비율
  ⑤ 장 시작 = 통합 기록(08:00~)이면 장 전 사건까지 넣은 지표(warm)와 09:00 부터만(cold)을 09:00:30~09:10 에서 견줌
  ③ 묶기·모형은 모아서(xray/flowpred_agg.py) — 여기서는 10초마다 지표 표(npz)를 남김.
한국투자·KRX 호출 없음, 저장소에 쓰지 않음."""
import argparse, json, multiprocessing, os, sys, time, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')]
import numpy as np                                            # noqa: E402
from scipy.ndimage import maximum_filter1d, minimum_filter1d  # noqa: E402
from scipy.stats import rankdata                              # noqa: E402
import analyze as XA                                          # noqa: E402
import flowstudy as FS                                        # noqa: E402
import flowpeak as FP                                         # noqa: E402  덩어리 장부 갈고리(Rec)·replay·식(FORMS)

LEAD = (30, 180)                       # 신호 뒤 30초~3분
SCALES = (180, 600, 1800)              # 3분·10분·30분 고점·저점
LABELS = [f'{s}{d}' for s in ('180', '600', '1800', 'day') for d in ('hi', 'lo')]
T2_SCALES = (600, 1800, 'day')
TH = [('전체', 0.0, 'won'), ('1억', 1e8, 'won'), ('5억', 5e8, 'won'), ('1,000주', 1000.0, 'sh')]
WINS = (5, 10, 30, 60, 120, 300)
AVGS = (1, 10, 30, 60, 300)
ACT = 1800
WARM = 30
SAMP = 10
NNULL = 30
TOLF = 0.005


def tick(p):
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim: return t
    return 1000


def tmax(x, M): return maximum_filter1d(x, size=M, origin=(M - 1) // 2, mode='nearest')        # [i-M+1, i]
def tmin(x, M): return minimum_filter1d(x, size=M, origin=(M - 1) // 2, mode='nearest')
def fmax(x, M): return tmax(x[::-1], M)[::-1]                                                    # [i, i+M-1]
def fmin(x, M): return tmin(x[::-1], M)[::-1]


def roll_sum(c, w):
    """누적합 c(길이 N+1) → 창 w 합"""
    a = c.copy(); a[w:] -= c[:-w]; return a


# ───────────────────────── 지표 ─────────────────────────
def build(R, Ta, N, ev_from, trades, px0):
    """Ta = 축 시작(절대 초), 축 길이 N+1. ev_from 이전 사건·체결은 넣지 않음(cold). 반환 (이름 목록, (F, N+1) float32)"""
    names, cols = [], []
    sec = np.frombuffer(R.sec, dtype=np.int32).astype(np.int64) - Ta; ch = np.frombuffer(R.ch, dtype=np.int8)
    i5 = np.frombuffer(R.in5, dtype=np.int8) > 0; q = np.frombuffer(R.q, dtype=np.float32).astype(float); o = np.frombuffer(R.o, dtype=np.float32).astype(float)
    ok = (sec >= ev_from - Ta) & (sec <= N)
    ths = [(nm, (v / px0 if kind == 'won' else v)) for nm, v, kind in TH]
    for tn, th in ths:
        mt = ok & (o >= th)
        for lv in (10, 5):
            ml = mt & i5 if lv == 5 else mt
            for unit in ('수량', '건수'):
                cum = []
                for c in range(8):
                    m = ml & (ch == c)
                    cum.append(np.cumsum(np.bincount(sec[m], weights=(q[m] if unit == '수량' else None), minlength=N + 1).astype(float)))
                for fn, up, dn in FP.FORMS:
                    if fn == '체결 건' and lv == 5: continue
                    A = sum(cum[c] for c in up); B = sum(cum[c] for c in dn)
                    for w in WINS:
                        a = roll_sum(A, w); b = roll_sum(B, w); d = a + b
                        r = np.divide(a, d, out=np.full(N + 1, np.nan), where=d > 0)
                        D = np.cumsum(d); n_ = np.minimum(np.arange(1, N + 2), ACT); mean = roll_sum(D, ACT) / n_
                        names.append(f'{tn}·{lv}호가·{unit}·{fn}·{w}초'); cols.append(r.astype(np.float32))
                        names.append(f'{tn}·{lv}호가·{unit}·{fn}·{w}초·활동'); cols.append(np.where(d >= mean, r, np.nan).astype(np.float32))
    # 걸린 주문 잔량
    st = np.frombuffer(R.sb_t, dtype=np.int32).astype(np.int64) - Ta
    if len(st):
        sv = np.frombuffer(R.sb_v, dtype=np.float32).reshape(len(st), -1).astype(float)
        ax = np.arange(N + 1); idx = np.searchsorted(st, ax, 'right') - 1; has = (idx >= 0) & (ax >= ev_from - Ta); idx = np.clip(idx, 0, len(st) - 1)
        for ti, (tn, th) in enumerate(ths):
            for li, lv in enumerate((10, 5)):
                a = sv[idx, ti * 4 + li * 2]; b = sv[idx, ti * 4 + li * 2 + 1]; d = a + b; pos = has & (d > 0)
                r = np.divide(b, d, out=np.zeros(N + 1), where=pos)
                cv = np.concatenate([[0.0], np.cumsum(r)]); cn = np.concatenate([[0.0], np.cumsum(pos.astype(float))])
                for M in AVGS:
                    j0 = np.maximum(0, ax + 1 - M); s_ = cv[ax + 1] - cv[j0]; n_ = cn[ax + 1] - cn[j0]
                    names.append(f'잔량·{tn}·{lv}호가·평균{M}초'); cols.append(np.divide(s_, n_, out=np.full(N + 1, np.nan), where=n_ >= max(1, M / 2)).astype(np.float32))
    else:
        for tn, _ in ths:
            for lv in (10, 5):
                for M in AVGS: names.append(f'잔량·{tn}·{lv}호가·평균{M}초'); cols.append(np.full(N + 1, np.nan, np.float32))
    # 가격
    p, cnt = price_axis(trades, Ta, N, ev_from)
    for M in (60, 180, 600, 1800):
        hi, lo = tmax(p, M), tmin(p, M); rg = hi - lo
        names.append(f'가격·최근{M // 60}분 범위 안 자리'); cols.append(np.divide(p - lo, rg, out=np.full(N + 1, 0.5), where=rg > 0).astype(np.float32))
    for M in (30, 60, 180, 600):
        prev = np.concatenate([np.full(M, p[0]), p[:-M]])
        names.append(f'가격·{M}초 등락'); cols.append((p / prev - 1.0).astype(np.float32))
    names.append('가격·장 시작부터 시각'); cols.append(np.clip((np.arange(N + 1) + Ta - 9 * 3600) / 22800.0, -1, 2).astype(np.float32))
    C = np.cumsum(cnt); c60 = roll_sum(C, 60); m60 = roll_sum(np.cumsum(c60), ACT) / np.minimum(np.arange(1, N + 2), ACT)
    names.append('가격·체결 활발도 60초'); cols.append(np.divide(c60, m60, out=np.ones(N + 1), where=m60 > 0).astype(np.float32))
    prevmax = tmax(np.concatenate([[-np.inf], p[:-1]]), 600); prevmin = tmin(np.concatenate([[np.inf], p[:-1]]), 600)
    names.append('가격·10분 새 고가'); cols.append((p > prevmax).astype(np.float32))
    names.append('가격·10분 새 저가'); cols.append((p < prevmin).astype(np.float32))
    return names, np.stack(cols)


def price_axis(trades, Ta, N, t_from, hl=False):
    """1초마다 마지막 체결가(앞 값으로 채움, 처음 체결 앞은 처음 값) · 초마다 체결 수 · (hl) 초마다 최고·최저(체결 없는 초는 마지막 값)"""
    p = np.full(N + 1, np.nan); cnt = np.zeros(N + 1); H = np.full(N + 1, -np.inf); L = np.full(N + 1, np.inf)
    for t, px, v in trades:
        i = int(t) - Ta
        if i < 0 or i > N or t < t_from or px <= 0: continue
        p[i] = px; cnt[i] += 1
        if px > H[i]: H[i] = px
        if px < L[i]: L[i] = px
    ok = np.isfinite(p)
    if not ok.any(): return (np.zeros(N + 1), cnt) if not hl else (np.zeros(N + 1), cnt, np.zeros(N + 1), np.zeros(N + 1))
    idx = np.where(ok, np.arange(N + 1), 0); np.maximum.accumulate(idx, out=idx); p = p[idx]
    first = int(np.argmax(ok)); p[:first] = p[first]
    if not hl: return p, cnt
    H = np.where(ok, H, p); L = np.where(ok, L, p)
    return p, cnt, H, L


# ───────────────────────── 고점·저점·맞힘 표 ─────────────────────────
def turning(ps, W, side):
    """앞뒤 W초 안에서 가장 높음(처음 닿음) + 양쪽 2틱 이상 되돌림. 반환: 세션 안 위치 배열"""
    tk = np.array([tick(x) for x in ps]) if len(ps) < 2000 else np.vectorize(tick)(ps)
    if side == 'hi':
        prev = tmax(np.concatenate([[-np.inf], ps[:-1]]), W); nxt = fmax(ps, W + 1)
        ok = (ps > prev) & (ps >= nxt) & (ps - tmin(ps, W + 1) >= 2 * tk - 1e-9) & (ps - fmin(ps, W + 1) >= 2 * tk - 1e-9)
    else:
        prev = tmin(np.concatenate([[np.inf], ps[:-1]]), W); nxt = fmin(ps, W + 1)
        ok = (ps < prev) & (ps <= nxt) & (tmax(ps, W + 1) - ps >= 2 * tk - 1e-9) & (fmax(ps, W + 1) - ps >= 2 * tk - 1e-9)
    return np.flatnonzero(ok)


def labels(tps, Ns):
    Y = {}
    for k, idx in tps.items():
        ind = np.zeros(Ns + 1 + LEAD[1] + 2); ind[idx] = 1; c = np.concatenate([[0.0], np.cumsum(ind)])
        t = np.arange(Ns + 1); Y[k] = (c[np.minimum(t + LEAD[1] + 1, len(c) - 1)] - c[np.minimum(t + LEAD[0], len(c) - 1)]) > 0
    return Y


def auc_rows(Xr, Y, samp):
    """Xr = 표본 자리 지표 순위(F, n). 각 맞힘 표 AUC (F, L)"""
    out = np.full((Xr.shape[0], len(LABELS)), np.nan, np.float32)
    for li, k in enumerate(LABELS):
        y = Y[k][samp]; n1 = int(y.sum()); n0 = len(y) - n1
        if n1 < 3 or n0 < 3: continue
        out[:, li] = (Xr[:, y].sum(1) - n1 * (n1 + 1) / 2) / (n1 * n0)
    return out


# ───────────────────────── ② 구간 시험 · ④ 엇갈림 ─────────────────────────
class Sparse:
    def __init__(self, x, fn):
        self.fn = fn; self.st = [x]; k = 1
        while (1 << k) <= len(x):
            pr = self.st[-1]; h = 1 << (k - 1); self.st.append(fn(pr[:-h], pr[h:])); k += 1

    def q(self, l, r, empty):
        out = np.full(len(l), empty, dtype=float); ok = r >= l
        if not ok.any(): return out
        L = (r - l + 1)[ok]; kk = np.floor(np.log2(L)).astype(int); lo = l[ok]; hi = r[ok]; res = np.empty(len(L))
        for k in np.unique(kk):
            m = kk == k; res[m] = self.fn(self.st[k][lo[m]], self.st[k][hi[m] - (1 << k) + 1])
        out[ok] = res; return out


def t2_queries(tps, Ns, rng):
    """구간 시험 질의: (척도, 쪽) → (실제 T 배열, 아무 시각 T' 배열), 창 반폭"""
    Q = {}
    for sc in T2_SCALES:
        for side in ('hi', 'lo'):
            T = np.array([t for t in tps[f'{sc}{side}'] if t - LEAD[0] >= WARM], dtype=int)
            Tn = rng.integers(WARM + LEAD[1], Ns + 1, size=NNULL * max(1, len(T)))
            Q[(sc, side)] = (T, Tn)
    return Q


def t2_eval(x, Q, Ns, tol):
    """한 지표 — 척도·쪽마다 [바로 엄격, 바로 느슨, 거꾸로 엄격, n, 아무 시각 같은 셋, n']"""
    xmax = np.where(np.isfinite(x), x, -np.inf); xmin = np.where(np.isfinite(x), x, np.inf)
    SM, Sm = Sparse(xmax, np.maximum), Sparse(xmin, np.minimum)
    out = np.zeros((len(T2_SCALES), 2, 8), np.int32)
    for si, sc in enumerate(T2_SCALES):
        for di, side in enumerate(('hi', 'lo')):
            T, Tn = Q[(sc, side)]
            for k, TT in enumerate((T, Tn)):
                if not len(TT): continue
                W = Ns if sc == 'day' else sc
                a = np.maximum(WARM, TT - W); b = np.minimum(Ns, TT + W); z0 = np.maximum(WARM, TT - LEAD[1]); z1 = TT - LEAD[0]
                ok = z1 >= z0; a, b, z0, z1 = a[ok], b[ok], z0[ok], z1[ok]
                if not len(a): continue
                zM, zm = SM.q(z0, z1, -np.inf), Sm.q(z0, z1, np.inf)
                rM = np.maximum(SM.q(a, z0 - 1, -np.inf), SM.q(z1 + 1, b, -np.inf)); rm = np.minimum(Sm.q(a, z0 - 1, np.inf), Sm.q(z1 + 1, b, np.inf))
                if side == 'hi': s_, l_, i_ = zM > rM + tol, zM >= rM - tol, zm < rm - tol
                else: s_, l_, i_ = zm < rm - tol, zm <= rm + tol, zM > rM + tol
                out[si, di, k * 4:k * 4 + 4] = [s_.sum(), l_.sum(), i_.sum(), len(a)]
    return out, SM, Sm


def t4_events(pH, pL, Ns):
    """10분 새 고가·저가(30초 안 겹치면 처음 것만)"""
    ev = {}
    for side in ('hi', 'lo'):
        ps = pH if side == 'hi' else pL
        prev = tmax(np.concatenate([[-np.inf], ps[:-1]]), 600) if side == 'hi' else tmin(np.concatenate([[np.inf], ps[:-1]]), 600)
        hit = np.flatnonzero((ps > prev) if side == 'hi' else (ps < prev)); keep = []; last = -10 ** 9
        for t in hit:
            if t < 600 or t > Ns - LEAD[1]: continue
            if t - last >= 30: keep.append(t)
            last = t
        ev[side] = np.array(keep, dtype=int)
    return ev


def t4_eval(x, SM, Sm, ev, tpi, tol):
    """엇갈림 — 쪽 × 고점 척도(180·600) × 앞섬(30~180·0~180) × [사건, 엇갈림, 엇갈림 뒤 맞음, 안 엇갈림 뒤 맞음]"""
    out = np.zeros((2, 2, 2, 4), np.int32)
    for di, side in enumerate(('hi', 'lo')):
        t = ev[side]
        if not len(t): continue
        if side == 'hi': div = x[t] < SM.q(t - 600, t - 60, -np.inf) - tol
        else: div = x[t] > Sm.q(t - 600, t - 60, np.inf) + tol
        div &= np.isfinite(x[t])
        for si, sc in enumerate((180, 600)):
            c = tpi[(sc, side)]
            for li, lo in enumerate((LEAD[0], 0)):
                y = (c[np.minimum(t + LEAD[1] + 1, len(c) - 1)] - c[np.minimum(t + lo, len(c) - 1)]) > 0
                out[di, si, li] = [len(t), div.sum(), (y & div).sum(), (y & ~div).sum()]
    return out


# ───────────────────────── 한 종목·날 ─────────────────────────
def study(A, code, name):
    t_start = time.time(); day, src = A.day, A.src
    T0, T1 = FS.hms(A.t_from.replace(':', '') + '00'), FS.hms(A.t_to.replace(':', '') + '00'); Ns = T1 - T0
    Tw = FS.hms(A.warm.replace(':', '') + '00') if A.warm else None
    msgs, trades = FS.load(A.xd, day, code, src=src)
    tr = [(t, p, v) for t, p, v in trades if T0 <= t <= T1 and p > 0]
    if len(tr) < 300: return {'code': code, 'name': name, 'day': day, 'src': src, 'skip': f'체결 {len(tr)}건'}, None
    px0 = tr[0][1]
    ths_sh = [(v / px0 if kind == 'won' else v) for _, v, kind in TH]
    R, meta = FP.replay(msgs, code, ths_sh); del msgs
    Ta = min(T0 - 60, Tw) if Tw is not None else T0 - 60; N = T1 - Ta; s0 = T0 - Ta
    # 세션 가격·고점·저점
    ps, _, pH, pL = price_axis(tr, T0, Ns, T0, hl=True)            # 고점은 초마다 최고, 저점은 초마다 최저로
    tps = {}
    for W in SCALES:
        tps[f'{W}hi'] = turning(pH, W, 'hi'); tps[f'{W}lo'] = turning(pL, W, 'lo')
    tps['dayhi'] = np.array([int(np.argmax(pH >= pH.max()))]); tps['daylo'] = np.array([int(np.argmax(pL <= pL.min()))])
    Y = labels(tps, Ns)
    tpi = {}
    for sc in (180, 600):
        for side in ('hi', 'lo'):
            ind = np.zeros(Ns + 1 + LEAD[1] + 2); ind[tps[f'{sc}{side}']] = 1; tpi[(sc, side)] = np.concatenate([[0.0], np.cumsum(ind)])
    samp = np.arange(WARM, Ns - LEAD[1] + 1, 2); samp10 = np.arange(WARM, Ns - LEAD[1] + 1, SAMP); sampo = np.arange(30, min(600, Ns - LEAD[1]) + 1)
    rng = np.random.default_rng(zlib.crc32(f'{day}{code}{src}'.encode())); Q = t2_queries(tps, Ns, rng); EV = t4_events(pH, pL, Ns)
    res = {}
    for mode in (['cold', 'warm'] if Tw is not None else ['cold']):
        ev_from = T0 - 60 if mode == 'cold' else Ta
        names, X = build(R, Ta, N, ev_from, trades, px0)
        Xs = X[:, s0:s0 + Ns + 1]
        if mode == 'cold':
            F = len(names); Xr = np.empty((F, len(samp)), np.float32)
            for f in range(F):
                v = Xs[f, samp].astype(float); fin = np.isfinite(v)
                fill = 0.5 if not names[f].startswith('가격') else (np.nanmedian(v) if fin.any() else 0.0)
                Xr[f] = rankdata(np.where(fin, v, fill))
            AUC = auc_rows(Xr, Y, samp); del Xr
            T2 = np.zeros((F, len(T2_SCALES), 2, 8), np.int32); T4 = np.zeros((F, 2, 2, 2, 4), np.int32)
            for f in range(F):
                x = Xs[f].astype(float); fin = np.isfinite(x)
                if fin.sum() < 600: continue
                tol = TOLF * (np.nanmax(x) - np.nanmin(x))
                if tol <= 0: continue
                T2[f], SM, Sm = t2_eval(x, Q, Ns, tol); T4[f] = t4_eval(x, SM, Sm, EV, tpi, tol)
            COV = np.isfinite(Xs[:, WARM:]).mean(1).astype(np.float32)
            res.update(names=names, AUC=AUC, T2=T2, T4=T4, COV=COV, X10=Xs[:, samp10].T.astype(np.float16), Y10=np.stack([Y[k][samp10] for k in LABELS], 1),
                       Xo_cold=Xs[:, sampo].T.astype(np.float16))
        else:
            res['Xo_warm'] = Xs[:, sampo].T.astype(np.float16)
        del X, Xs
    res['Yo'] = np.stack([Y[k][sampo] for k in LABELS], 1)
    hh = lambda t: f'{(t + T0) // 3600:02d}:{(t + T0) % 3600 // 60:02d}:{(t + T0) % 60:02d}'
    info = {'code': code, 'name': name, 'day': day, 'src': src, 'from': A.t_from, 'to': A.t_to, 'warm': A.warm, 'Ns': Ns, 'px0': px0, 'trades': len(tr), 'events': len(R.sec),
            'meta': meta, 'labels': LABELS, 't2_scales': [str(s) for s in T2_SCALES], 'lead': LEAD,
            'tps': {k: [hh(int(t)) for t in v] for k, v in tps.items()}, 'base': {k: round(float(Y[k][samp].mean()), 4) for k in LABELS},
            'ev4': {s: len(v) for s, v in EV.items()}, 'n_feat': len(res['names']), 'sec': round(time.time() - t_start, 1)}
    return info, res


def run(a):
    A, code, name = a
    try: info, res = study(A, code, name)
    except Exception as e:
        import traceback; info, res = {'code': code, 'name': name, 'day': A.day, 'src': A.src, 'skip': f'오류 {type(e).__name__}: {e}', 'tb': traceback.format_exc()[-1500:]}, None
    os.makedirs(A.out, exist_ok=True); base = os.path.join(A.out, f'flowpred_{A.src}_{A.day}_{code}')
    if res is not None:
        names = res.pop('names'); np.savez_compressed(base + '.npz', **res); info['names_file'] = os.path.basename(base) + '.names.json'
        json.dump(names, open(base + '.names.json', 'w'), ensure_ascii=False)
    json.dump(info, open(base + '.json', 'w'), ensure_ascii=False)
    print(code, name, info.get('skip') or f"지표 {info['n_feat']} · 사건 {info['events']} · 3분 고점 {len(info['tps']['180hi'])} 저점 {len(info['tps']['180lo'])} · 10분 {len(info['tps']['600hi'])}/{len(info['tps']['600lo'])} · 30분 {len(info['tps']['1800hi'])}/{len(info['tps']['1800lo'])} · {info['sec']}초", flush=True)
    return code


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xd', default='xd'); ap.add_argument('--day', required=True); ap.add_argument('--src', default='rec', choices=['rec', 'un'])
    ap.add_argument('--codes', default='all'); ap.add_argument('--from', dest='t_from', default='09:00'); ap.add_argument('--to', dest='t_to', default='15:20')
    ap.add_argument('--warm', default=''); ap.add_argument('--jobs', type=int, default=3); ap.add_argument('--out', default='study_out')
    A = ap.parse_args()
    import glob
    paths = sorted(glob.glob(os.path.join(A.xd, A.src, A.day, '*.csv.gz'))); cnt = {}
    for line in XA.read_lines(paths):
        if line[:2] == 'T,':
            c = line.split(',', 3)[2]; cnt[c] = cnt.get(c, 0) + 1
    codes = sorted(cnt, key=lambda c: -cnt[c]) if A.codes == 'all' else [c for c in A.codes.split(',') if c]
    names = {}
    try: names = {x[0]: x[1] for x in json.load(open(os.path.join(ROOT, 'docs', 'watch', 'data', 'master.json'), encoding='utf-8'))['s']}
    except Exception: pass
    print(A.src, A.day, A.t_from, '~', A.t_to, '장 전', A.warm or '없음', '종목', codes, flush=True)
    todo = [(A, c, names.get(c, c)) for c in codes]
    if A.jobs > 1 and len(todo) > 1:
        with multiprocessing.Pool(A.jobs, maxtasksperchild=1) as p: list(p.imap_unordered(run, todo))
    else:
        for x in todo: run(x)
    print('끝.')


if __name__ == '__main__':
    main()

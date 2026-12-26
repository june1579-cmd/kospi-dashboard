#!/usr/bin/env python3
"""연구소 S-1224 덧붙임 9 공통 부분 — 1분봉 읽기, 그날 최고점·지그재그 중간 고점, 꺾임 사건, 매도 손익.
기준은 paper/research/backlog.json S-1224 의 pre '덧붙임 9'. 읽기만 한다."""
import glob, json, math, os
import numpy as np
import pandas as pd

hm = lambda m: f'{int(m) // 60:02d}:{int(m) % 60:02d}'
LATE = {'2026-01-02', '2026-11-19'}                                            # 늦게 연 날(개장식·수능)


class Tgt:
    """한 대상의 1분봉을 날 × 분 표로. m0 = 첫 분, m1 = 연속 거래 마지막 분, mc = 종가(단일가) 분"""
    def __init__(s, name, bars, m0, m1, mc, tick, closes=None):
        s.name, s.m0, s.m1, s.mc, s.tick = name, m0, m1, mc, tick
        s.days = sorted(bars.date.unique()); s.di = {d: i for i, d in enumerate(s.days)}; s.ax = np.arange(m0, mc + 1); nd, nm = len(s.days), len(s.ax)
        s.O, s.H, s.L, s.C, s.V = (np.full((nd, nm), np.nan) for _ in range(5))
        b = bars[(bars.m >= m0) & (bars.m <= mc) & ((bars.m <= m1) | (bars.m == mc))]; r, c = b.date.map(s.di).to_numpy(), (b.m - m0).to_numpy()
        for a, k in ((s.O, 'o'), (s.H, 'h'), (s.L, 'l'), (s.C, 'c'), (s.V, 'v')): a[r, c] = b[k].to_numpy(float)
        if closes is not None:                                                 # 종가 봉이 없는 날은 종가 값으로 채움(거래량 없음)
            for d, i in s.di.items():
                if np.isnan(s.C[i, -1]) and d in closes and not pd.isna(closes[d]): s.O[i, -1] = s.H[i, -1] = s.L[i, -1] = s.C[i, -1] = float(closes[d]); s.V[i, -1] = 0
        s.valid = ~np.isnan(s.C); s.first = np.array([np.flatnonzero(v)[0] if v.any() else -1 for v in s.valid]); s.last = np.array([np.flatnonzero(v)[-1] if v.any() else -1 for v in s.valid])
        s.open = np.array([s.O[i, f] for i, f in enumerate(s.first)]); s.close = np.array([s.C[i, l] for i, l in enumerate(s.last)]); s.prev = np.append(np.nan, s.close[:-1])
        s.late = np.array([d in LATE or s.first[i] > 2 for i, d in enumerate(s.days)])
        vb = pd.DataFrame(s.V).shift(1).rolling(20, min_periods=10).mean().to_numpy(); s.VB = vb       # 앞 20거래일 같은 분 평균 거래량
        s.E = np.nan_to_num(s.V) * np.sign(np.nan_to_num(s.C - s.O))                                    # 추정 순매수(오른 봉 거래량 − 내린 봉 거래량)
        s.half = np.arange(nd) < nd // 2                                                                # 앞 절반 날
        up = np.array([np.nanmax(s.H[i] / np.fmin.accumulate(np.where(s.valid[i], s.L[i], np.inf))) - 1 if s.valid[i].any() else np.nan for i in range(nd)])
        dn = np.array([np.nanmin(s.L[i] / np.fmax.accumulate(np.where(s.valid[i], s.H[i], -np.inf))) - 1 if s.valid[i].any() else np.nan for i in range(nd)])
        s.leg3 = (up >= 0.03) | (dn <= -0.03); s.prevleg = np.append(False, s.leg3[:-1]); s.gap = s.open / s.prev - 1

    def idx(s, i): return np.flatnonzero(s.valid[i])
    def t(s, j): return int(s.ax[j])

    def dayhigh(s, i):
        j = int(np.nanargmax(s.H[i])); return j, float(s.H[i, j])

    def daylow(s, i):
        j = int(np.nanargmin(s.L[i])); return j, float(s.L[i, j])

    def zigzag(s, i, thr=0.01):
        """지그재그: 새 고가 없이 thr 이상 내리면 그 고가가 중간 고점(확정 = thr 내린 분). 한 봉에 둘 다면 봉 방향으로 순서를 정함"""
        O, H, L, C = s.O[i], s.H[i], s.L[i], s.C[i]; J = s.idx(i); out = []
        if not len(J): return out
        j0 = J[0]; hi, ht, lo, lt, st = H[j0], j0, L[j0], j0, 0
        for j in J[1:]:
            if st >= 0:
                if H[j] > hi: hi, ht = H[j], j
                if L[j] <= hi * (1 - thr) and (ht < j or C[j] < O[j]):
                    out.append(dict(kind='H', j=int(ht), p=float(hi), jc=int(j))); st = -1; lo, lt = L[j], j; continue
            if st <= 0:
                if L[j] < lo: lo, lt = L[j], j
                if H[j] >= lo * (1 + thr) and (lt < j or C[j] > O[j]):
                    out.append(dict(kind='L', j=int(lt), p=float(lo), jc=int(j))); st = 1; hi, ht = H[j], j
        end = dict(kind='h' if st >= 0 else 'l', j=int(ht if st >= 0 else lt), p=float(hi if st >= 0 else lo), jc=None)   # 끝까지 확정 안 된 마지막 끝점
        for k, p in enumerate(out):
            nx = out[k + 1] if k + 1 < len(out) else end; pv = out[k - 1] if k else None
            p['next_p'] = nx['p'] if nx['kind'].upper() != p['kind'] else float(s.close[i]); p['next_j'] = nx['j'] if nx['kind'].upper() != p['kind'] else int(s.last[i])
            p['prev_p'] = pv['p'] if pv else float(s.open[i]); p['prev_j'] = pv['j'] if pv else int(s.first[i])
        return out

    def events(s, i, d):
        """꺾임 사건: 그날 새 고가 H(분 h) 뒤 처음 H×(1−d) 이하로 내려온 분 t. 새 고가가 나오면 다시 셈. 새 고가가 난 봉에서는 세지 않음"""
        H, L = s.H[i], s.L[i]; J = s.idx(i); out = []
        if not len(J): return out
        hh, h, armed = H[J[0]], J[0], True
        for j in J[1:]:
            if H[j] > hh: hh, h, armed = H[j], j, True; continue
            if armed and L[j] <= hh * (1 - d): out.append(dict(h=int(h), H=float(hh), t=int(j), k=len(out) + 1)); armed = False
        return out

    def after(s, i, t, Hh, d):
        """사건 뒤 결과: 최고점으로 남았나, 새 고가 전에 꺾인 값에서 0.5% 더 내렸나"""
        H, L = s.H[i], s.L[i]; J = s.idx(i); J = J[J > t]
        if not len(J): return dict(final=True, more=False)
        nh = J[H[J] > Hh]; stop = nh[0] if len(nh) else J[-1] + 1; seg = J[J < stop]; lvl = Hh * (1 - d) * (1 - 0.005)
        return dict(final=not len(nh), more=bool(len(seg) and np.nanmin(L[seg]) <= lvl))

    def short(s, i, t, fee, Hstop=None, exit_mode='close', hold=None):
        """t 분 다음 봉 시가에 불리한 쪽 1칸으로 매도 → 마감(또는 hold 분 뒤·저점에서 0.5% 되오름)에 불리한 쪽 1칸으로 청산. Hstop 을 넘으면 그 값 + 1칸에 손절"""
        O, H, L = s.O[i], s.H[i], s.L[i]; J = s.idx(i); J = J[J > t]
        if not len(J) or s.t(J[0]) > s.m1: return None                          # 연속 거래가 끝난 뒤(종가 단일가뿐)면 들어가지 않음
        je = J[0]; tk = s.tick(O[je]); ent = O[je] - tk; ex, jx, why = None, None, 'close'; low = np.inf
        for j in J:
            if Hstop is not None and H[j] > Hstop: ex, jx, why = max(Hstop, O[j]) + tk, j, 'stop'; break
            if exit_mode == 'hold' and j - je >= hold and j > je: ex, jx, why = O[j] + tk, j, 'hold'; break
            if exit_mode == 'trail':
                if j > je and np.isfinite(low) and H[j] >= low * 1.005: ex, jx, why = max(low * 1.005, O[j]) + tk, j, 'trail'; break
                low = min(low, L[j])
        if ex is None: ex, jx = s.close[i] + s.tick(s.close[i]), int(s.last[i])
        seg = J[J <= jx]
        return dict(je=int(je), jx=int(jx), entry=float(ent), exit=float(ex), why=why, net=float(((ent - ex) / ent - 2 * fee / 100) * 100), mfe=float((1 - np.nanmin(L[seg]) / ent) * 100), mae=float((np.nanmax(H[seg]) / ent - 1) * 100))


def read_bars(pat, code=None, last=None):
    d = pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in sorted(glob.glob(pat))], ignore_index=True)
    if code: d = d[d.code == code]
    if last: d = d[d.date <= last]
    d = d.drop_duplicates(['date', 'code', 'time'], keep='last').copy(); d['m'] = d.time.str[:2].astype(int) * 60 + d.time.str[2:4].astype(int); return d[['date', 'm', 'o', 'h', 'l', 'c', 'v']]


def load(rbars, vp, main, last):
    fut = read_bars(f'{rbars}/bars/fut/*.csv.gz', None, last); stk = read_bars(f'{vp}/bars/stk/*.csv.gz', '005930', last)
    rd = lambda pat: pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(pat))], ignore_index=True)
    e5 = rd(f'{main}/data/after_market/nxt_stock_eod/*.csv.gz'); e5 = e5[e5.code == '005930'].drop_duplicates('date', keep='last').set_index('date').base_prc
    k5 = rd(f'{main}/data/after_market/krx_close/*.csv.gz'); k5 = k5[k5.code == '005930'].drop_duplicates('date', keep='last').set_index('date').close
    sd = sorted(stk.date.unique()); cl = {}
    for n, d in enumerate(sd):                                                 # 15:30 봉이 없는 날: 다음 거래일 넥스트레이드 기준가 → KRX 종가 파일(앞 조사와 같은 순서)
        nx = sd[n + 1] if n + 1 < len(sd) else None
        cl[d] = float(e5[nx]) if nx and nx in e5.index and not pd.isna(e5[nx]) else (float(k5[d]) if d in k5.index else np.nan)
    F = Tgt('선물', fut, 525, 934, 945, lambda p: 0.05); S = Tgt('삼성전자', stk, 540, 919, 930, lambda p: 100 if p < 200000 else 500 if p < 500000 else 1000, cl)
    return F, S


def fisher(a, b, c, d):
    a, b, c, d = int(a), int(b), int(c), int(d); n1, n2, k = a + b, c + d, a + c
    if n1 == 0 or n2 == 0: return 1.0
    Lg = lambda n, r: math.lgamma(n + 1) - math.lgamma(r + 1) - math.lgamma(n - r + 1); lp = lambda x: Lg(n1, x) + Lg(n2, k - x) - Lg(n1 + n2, k)
    return min(1.0, sum(math.exp(lp(x)) for x in range(max(0, k - n2), min(k, n1) + 1) if lp(x) <= lp(a) + 1e-9))


def bh(p):
    p = np.asarray(p, float); ok = ~np.isnan(p); q = np.full(len(p), np.nan); v = p[ok]; n = len(v)
    if n: o = np.argsort(v); r = v[o] * n / np.arange(1, n + 1); r = np.minimum.accumulate(r[::-1])[::-1]; z = np.empty(n); z[o] = np.minimum(r, 1); q[ok] = z
    return q


def binom2(k, n):
    """반반일 때 n 번 중 k 번만큼 치우칠 확률(양쪽)"""
    if n == 0: return 1.0
    pm = lambda x: math.comb(n, x) / 2 ** n; return min(1.0, sum(pm(x) for x in range(n + 1) if pm(x) <= pm(k) + 1e-12))


def norm_p(t): return math.erfc(abs(t) / math.sqrt(2))


def cdiff(x, g, cl):
    """값 x 를 조건 g(참·거짓)로 나눈 평균 차와, 같은 날 사건끼리 얽힌 것을 감안한(날짜 묶음) 확률"""
    x = np.asarray(x, float); g = np.asarray(g, bool); n1, n0 = int(g.sum()), int((~g).sum())
    if n1 < 2 or n0 < 2: return np.nan, np.nan
    m1, m0 = x[g].mean(), x[~g].mean(); r = np.where(g, (x - m1) / n1, -(x - m0) / n0); se = math.sqrt(float((pd.Series(r).groupby(np.asarray(cl)).sum() ** 2).sum()))
    return m1 - m0, (norm_p((m1 - m0) / se) if se > 0 else 1.0)


def slots(g):
    e = [g.m0] + list(range(540 if g.m0 < 540 else 570, 901, 30)) + [g.m1 + 1]; e = sorted(set(e)); lab = [f'{hm(a)}~{hm(b)}' for a, b in zip(e[:-1], e[1:])] + [f'마감({hm(g.mc)})']
    def of(m): return len(e) - 1 if m > g.m1 else int(np.searchsorted(e, m, 'right') - 1)
    return lab, of

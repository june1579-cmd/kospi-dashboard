#!/usr/bin/env python3
"""모의투자 연구소 R-48(2026-12-18 사용자 요청 "스켈핑 매매 기법에 사용할수 있는 모든 대시보드 기법 분석").
1초~3분 보유 스캘핑 시험 — backlog R-48 pre 에 계산 전에 적은 신호·보유 시간·비용·판정 그대로(결과를 본 뒤 고치지 않음).
읽기만 함 — 한국투자·KRX·카카오·비밀값 없음, 장부·설정·웹판을 바꾸지 않음. GitHub Actions(paper-research-1218d 가지)에서만 돈다."""
import argparse, csv, glob, gzip, io, json, math, os, sys, time
from collections import defaultdict

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ap = argparse.ArgumentParser()
for k in ('flow', 'rbars', 'pdata', 'lead', 'us', 'out'): ap.add_argument('--' + k)
a_ = ap.parse_args(); os.makedirs(a_.out, exist_ok=True)
T0 = time.time()
LAST = '2026-12-17'                                    # 오늘(12/18 장중)은 뺌
D_LO, D_HI = 9 * 3600, 15 * 3600 + 10 * 60             # 결정 09:00~15:10
HOLD_S = (10, 30, 60, 180); HOLD_M = (1, 2, 3)
WATCH = ["453340", "086790", "002810", "089860", "033780", "030190", "236200", "012750", "005830", "003230", "093050", "009970", "011560",
         "029460", "175330", "086280", "092730", "029780", "069510", "104700", "005430", "079940", "161890", "086450", "161390", "005180",
         "094840", "021240", "044820", "010280", "251970", "054950", "028050", "192820", "241710", "263860", "093520", "052460", "244920",
         "003570", "121440", "265740", "013580", "002900"]
RC = json.load(open(os.path.join(ROOT, 'paper', 'rules.json'), encoding='utf-8'))['cost']
ETF_PER_K200 = 102.8                                   # KODEX 200 값 ≈ 코스피200 × 102.8(12/17 80,515 ÷ 783.6) — 5초 시험에서 ETF 비용 계산에만 씀


def tick_stock(p):
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim: return t
    return 1000


def tick_etf(p): return 1 if p < 2000 else 5


def cost_pct(prod, px):
    if prod == 'FUT': return 2 * RC['fut']['fee_pct'] + 2 * RC['fut']['slip_ticks'] * RC['fut']['tick'] / px * 100
    if prod == 'MINI': return 2 * RC['fut']['fee_pct'] + 2 * 1 * 0.02 / px * 100
    if prod in ('ETF', 'LEV', 'INV'): return 2 * RC['etf']['fee_pct'] + RC['etf']['sell_tax_pct'] + 2 * RC['etf']['slip_ticks'] * tick_etf(px) / px * 100
    if prod == 'STK': return 2 * RC['stock']['fee_pct'] + RC['stock']['sell_tax_pct'] + 2 * RC['stock']['slip_ticks'] * tick_stock(px) / px * 100
    raise ValueError(prod)


def sec(ts):
    h, m, s = (int(x) for x in str(ts).split(':')); return h * 3600 + m * 60 + s


def hhmmss(v):
    v = int(float(v)); return (v // 10000) * 3600 + (v // 100 % 100) * 60 + v % 100


RES = []          # 모든 시험 결과
TR = defaultdict(list)   # (test, prod, hold, var) → [(date, dir, gross, net)]
NOTE = []


def sim_ts(times, px, events, hold, prod, date, key, px_cost=None, max_lag=15):
    busy = -1
    for t, d in events:
        if t < busy or not (D_LO <= t <= D_HI): continue
        i = int(np.searchsorted(times, t, side='right'))
        if i >= len(times) or times[i] - t > max_lag: continue
        te = times[i] + hold; j = int(np.searchsorted(times, te, side='left'))
        if j >= len(times) or times[j] - te > max(10, hold * 0.5): continue
        pin, pout = float(px[i]), float(px[j])
        if not (pin > 0 and pout > 0): continue
        c = cost_pct(prod, float(px_cost[i]) if px_cost is not None else pin)
        g = d * (pout / pin - 1) * 100
        TR[key].append((date, d, g, g - c)); busy = times[j]


def sim_bars(t, o, c, events, h, prod, date, key, px_cost=None):
    """1분 묶음: 신호 봉 k 다음 봉 시가에 들어가 k+h 봉 종가에 나옴(봉이 이어져 있어야 함)"""
    last = -1
    for k, d in events:
        if k <= last or k + h >= len(t) or not (D_LO <= t[k] <= D_HI): continue
        if t[k + h] - t[k + 1] != (h - 1) * 60: continue
        pin, pout = float(o[k + 1]), float(c[k + h])
        if not (pin > 0 and pout > 0): continue
        cc = cost_pct(prod, float(px_cost) if px_cost else pin)
        g = d * (pout / pin - 1) * 100
        TR[key].append((date, d, g, g - cc)); last = k + h


class Thr:
    """문턱 = 앞의 날들만 쓴 |x| 90% 분위(미래 값 안 씀)"""
    def __init__(s, need, keep=None): s.hist, s.need, s.keep = [], need, keep
    def get(s):
        if len(s.hist) < s.need: return None
        h = s.hist[-s.keep:] if s.keep else s.hist
        return float(np.quantile(np.abs(np.concatenate(h)), 0.9))
    def add(s, x):
        x = np.asarray(x, float); x = x[np.isfinite(x)]
        if len(x): s.hist.append(x)


def lag_diff(times, val, lag):
    """val(t) − val(t − lag)(그 시각 앞 마지막 값)"""
    j = np.searchsorted(times, times - lag, side='right') - 1
    out = np.full(len(val), np.nan); ok = j >= 0
    out[ok] = val[ok] - val[j[ok]]
    return out


# ── 5초 자료(intraday-flow) ─────────────────────────────────────────────────────
def read_csv(p):
    try: return pd.read_csv(p)
    except Exception: return None


fdays = sorted(os.path.basename(p)[:10] for p in glob.glob(os.path.join(a_.flow, 'flow', '20*', '20??-??-??.csv')))
fdays = [d for d in fdays if d <= LAST]
FLOW = {}
for d in fdays:
    df = read_csv(os.path.join(a_.flow, 'flow', d[:7], d + '.csv'))
    if df is None or 'fut' not in df: continue
    df = df[(df['fut'] > 0) & (df['k200'] > 0)].copy()
    if len(df) < 200: continue
    df['t'] = df['ts'].map(sec); df = df.sort_values('t').drop_duplicates('t')
    FLOW[d] = df
print('5초 자료', len(FLOW), '일', min(FLOW) if FLOW else None, '~', max(FLOW) if FLOW else None, flush=True)

thr = {k: Thr(2) for k in ('T1', 'T2', 'T4', 'T9', 'T3')}
for d in sorted(FLOW):
    df = FLOW[d]; t = df['t'].values.astype(float); fut = df['fut'].values.astype(float); k2 = df['k200'].values.astype(float)
    etf_cost_px = k2 * ETF_PER_K200
    for tk, col, sign in (('T1', 'f_frgn_ntby_qty', 1), ('T2', 'f_prsn_ntby_qty', -1)):
        if col not in df: continue
        x = lag_diff(t, df[col].values.astype(float), 60)
        th = thr[tk].get(); win = (t >= D_LO) & (t <= D_HI)
        if th is not None and th > 0:
            ev = [(t[i], int(sign * np.sign(x[i]))) for i in range(len(t)) if win[i] and np.isfinite(x[i]) and abs(x[i]) >= th and x[i] != 0]
            for h in HOLD_S:
                sim_ts(t, fut, ev, h, 'FUT', d, (tk, 'FUT', h, ''))
                sim_ts(t, fut, ev, h, 'MINI', d, (tk, 'MINI', h, ''))
                sim_ts(t, k2, ev, h, 'ETF', d, (tk, 'ETF', h, ''), px_cost=etf_cost_px)
        thr[tk].add(x[win])
    # T5 베이시스 되돌림
    b = pd.Series(fut - k2); m = b.rolling(120, min_periods=60).mean().shift(1); sd = b.rolling(120, min_periods=60).std().shift(1)
    z = ((b - m) / sd).values
    ev = [(t[i], -int(np.sign(z[i]))) for i in range(len(t)) if np.isfinite(z[i]) and abs(z[i]) >= 2]
    for h in HOLD_S:
        sim_ts(t, fut, ev, h, 'FUT', d, ('T5', 'FUT', h, '')); sim_ts(t, fut, ev, h, 'MINI', d, ('T5', 'MINI', h, ''))

# T3 체결 매수−매도(30초 합)
tdays = sorted(os.path.basename(p)[:10] for p in glob.glob(os.path.join(a_.flow, 'flow', '20*', '20??-??-??_tick.csv')))
for d in [x for x in tdays if x <= LAST]:
    df = read_csv(os.path.join(a_.flow, 'flow', d[:7], d + '_tick.csv'))
    if df is None or 'buy' not in df: continue
    df = df[df['fut'] > 0].copy(); df['t'] = df['ts'].map(sec); df = df.sort_values('t')
    t = df['t'].values.astype(float); fut = df['fut'].values.astype(float)
    imb = np.cumsum((df['buy'].fillna(0) - df['sell'].fillna(0)).values.astype(float))
    x = lag_diff(t, imb, 30); win = (t >= D_LO) & (t <= D_HI)
    th = thr['T3'].get()
    if th is not None and th > 0:
        ev = [(t[i], int(np.sign(x[i]))) for i in range(len(t)) if win[i] and np.isfinite(x[i]) and abs(x[i]) >= th and x[i] != 0]
        for h in HOLD_S:
            sim_ts(t, fut, ev, h, 'FUT', d, ('T3', 'FUT', h, '')); sim_ts(t, fut, ev, h, 'MINI', d, ('T3', 'MINI', h, ''))
    thr['T3'].add(x[win])

# T4 프로그램 전체 순매수(60초 변화)
pdays = sorted(os.path.basename(p)[:10] for p in glob.glob(os.path.join(a_.flow, 'flow', '20*', '20??-??-??_prog.csv')))
for d in [x for x in pdays if x <= LAST and x in FLOW]:
    df = read_csv(os.path.join(a_.flow, 'flow', d[:7], d + '_prog.csv'))
    if df is None or 'whol_smtn_ntby_tr_pbmn' not in df: continue
    df['t'] = df['ts'].map(sec); df = df.sort_values('t')
    tp = df['t'].values.astype(float); x = lag_diff(tp, df['whol_smtn_ntby_tr_pbmn'].values.astype(float), 60)
    fl = FLOW[d]; t = fl['t'].values.astype(float); fut = fl['fut'].values.astype(float); k2 = fl['k200'].values.astype(float)
    win = (tp >= D_LO) & (tp <= D_HI); th = thr['T4'].get()
    if th is not None and th > 0:
        ev = [(tp[i], int(np.sign(x[i]))) for i in range(len(tp)) if win[i] and np.isfinite(x[i]) and abs(x[i]) >= th and x[i] != 0]
        for h in HOLD_S:
            sim_ts(t, fut, ev, h, 'FUT', d, ('T4', 'FUT', h, '')); sim_ts(t, fut, ev, h, 'MINI', d, ('T4', 'MINI', h, ''))
            sim_ts(t, k2, ev, h, 'ETF', d, ('T4', 'ETF', h, ''), px_cost=k2 * ETF_PER_K200)
    thr['T4'].add(x[win])

# T8 옵션 벽(월물 미결제 최대 행사가)
odays = sorted(os.path.basename(p)[:10] for p in glob.glob(os.path.join(a_.flow, 'flow', '20*', '20??-??-??_opt.csv')))
for d in [x for x in odays if x <= LAST and x in FLOW]:
    df = read_csv(os.path.join(a_.flow, 'flow', d[:7], d + '_opt.csv'))
    if df is None or 'oi' not in df or 'kind' not in df or 'K' not in df or 'cp' not in df: continue
    df = df[(df['kind'] == 'om') & (df['ts'] >= '09:00:00')]
    if not len(df): continue
    ts0 = df['ts'].min(); s0 = df[df['ts'] == ts0]
    if 'exp' in s0:
        ex = sorted(s0['exp'].astype(str).unique())[0]; s0 = s0[s0['exp'].astype(str) == ex]
    fl = FLOW[d]; t = fl['t'].values.astype(float); fut = fl['fut'].values.astype(float)
    i0 = int(np.searchsorted(t, sec(ts0)))
    if i0 >= len(t): continue
    p0 = fut[i0]
    cw = s0[(s0['cp'] == 'C') & (s0['K'] >= p0)].sort_values('oi', ascending=False).head(1)
    pw = s0[(s0['cp'] == 'P') & (s0['K'] <= p0)].sort_values('oi', ascending=False).head(1)
    ev = []
    if len(cw):
        K = float(cw['K'].iloc[0]); hit = np.where((t > t[i0]) & (fut >= K - 0.25))[0]
        if len(hit): ev.append((t[hit[0]], -1))
    if len(pw):
        K = float(pw['K'].iloc[0]); hit = np.where((t > t[i0]) & (fut <= K + 0.25))[0]
        if len(hit): ev.append((t[hit[0]], 1))
    ev.sort()
    for h in HOLD_S:
        sim_ts(t, fut, ev, h, 'FUT', d, ('T8', 'FUT', h, '')); sim_ts(t, fut, ev, h, 'MINI', d, ('T8', 'MINI', h, ''))

# T9 태양·그림자(10초 선)
rt = defaultdict(dict)
for p in sorted(glob.glob(os.path.join(a_.lead, 'rt', '2026????-????.json.gz'))):
    try: J = json.load(gzip.open(p, 'rt', encoding='utf-8'))
    except Exception: continue
    d = J.get('date'); st = int(J.get('step') or 10); t0 = sec(J.get('t0') or '09:00:00')
    if not d or d > LAST: continue
    for i, (iv, sv) in enumerate(zip(J.get('I') or [], J.get('S') or [])):
        if iv is None or sv is None: continue
        rt[d][t0 + i * st] = (float(iv), float(sv))
for d in sorted(rt):
    if d not in FLOW: continue
    ks = sorted(rt[d]); tt = np.array(ks, float); gap = np.array([rt[d][k][1] - rt[d][k][0] for k in ks])
    x = lag_diff(tt, gap, 60); win = (tt >= D_LO) & (tt <= D_HI); th = thr['T9'].get()
    fl = FLOW[d]; t = fl['t'].values.astype(float); fut = fl['fut'].values.astype(float); k2 = fl['k200'].values.astype(float)
    if th is not None and th > 0:
        ev = [(tt[i], int(np.sign(x[i]))) for i in range(len(tt)) if win[i] and np.isfinite(x[i]) and abs(x[i]) >= th and x[i] != 0]
        for h in HOLD_S:
            sim_ts(t, fut, ev, h, 'FUT', d, ('T9', 'FUT', h, '')); sim_ts(t, fut, ev, h, 'MINI', d, ('T9', 'MINI', h, ''))
            sim_ts(t, k2, ev, h, 'ETF', d, ('T9', 'ETF', h, ''), px_cost=k2 * ETF_PER_K200)
    thr['T9'].add(x[win])
print('5초·10초 시험 끝', round(time.time() - T0), '초 · 태양·그림자 날', len(rt), flush=True)


# T13 통합 결론 '1분 뒤' 모형 재료로 날마다 앞 날들만 써서 다시 맞춘 로지스틱 회귀(체결 자료 _tick)
def feats(df):
    t = df['t'].values.astype(float); f = df['fut'].values.astype(float); k = pd.Series(df['k200'].values.astype(float)).replace(0, np.nan).ffill().values
    b = pd.Series(f - k); bdev = (b - b.rolling(600, min_periods=120).mean().shift(1)).values      # 약 10분(1~2초 줄)
    def ret(x, lag):
        j = np.searchsorted(t, t - lag, side='right') - 1; out = np.full(len(x), np.nan); ok = j >= 0
        out[ok] = (x[ok] / x[j[ok]] - 1) * 100; return out
    X = np.column_stack([bdev, ret(f, 5), ret(f, 30), ret(k, 5)])
    jf = np.searchsorted(t, t + 60, side='left'); y = np.full(len(t), np.nan); ok = jf < len(t)
    y[ok] = np.sign(f[jf[ok]] - f[ok])
    return t, f, X, y


def logit_fit(X, y, it=25, lam=1e-3):
    Xa = np.column_stack([np.ones(len(X)), X]); w = np.zeros(Xa.shape[1])
    for _ in range(it):
        z = np.clip(Xa @ w, -30, 30); p = 1 / (1 + np.exp(-z)); W = p * (1 - p)
        H = (Xa * W[:, None]).T @ Xa + lam * np.eye(len(w)); g = Xa.T @ (y - p) - lam * w
        step = np.linalg.solve(H, g); w += step
        if np.max(np.abs(step)) < 1e-8: break
    return w


T13_D = []
for d in [x for x in tdays if x <= LAST]:
    df = read_csv(os.path.join(a_.flow, 'flow', d[:7], d + '_tick.csv'))
    if df is None or 'fut' not in df or 'k200' not in df: continue
    df = df[df['fut'] > 0].copy(); df['t'] = df['ts'].map(sec); df = df.sort_values('t').drop_duplicates('t')
    T13_D.append((d,) + feats(df))
hist_X, hist_y, hist_conf = [], [], []
mu = sd = None
for d, t, f, X, y in T13_D:
    win = (t >= D_LO) & (t <= D_HI); ok = np.isfinite(X).all(1)
    if len(hist_X) >= 2:
        HX = np.concatenate(hist_X); Hy = np.concatenate(hist_y)
        mu, sd = HX.mean(0), HX.std(0) + 1e-12
        w = logit_fit((HX - mu) / sd, (Hy > 0).astype(float))
        Xs = (np.nan_to_num(X) - mu) / sd; p = 1 / (1 + np.exp(-np.clip(np.column_stack([np.ones(len(Xs)), Xs]) @ w, -30, 30)))
        conf = np.abs(p - 0.5)
        if hist_conf:
            th = float(np.quantile(np.concatenate(hist_conf), 0.9))
            ev = [(t[i], 1 if p[i] > 0.5 else -1) for i in range(len(t)) if win[i] and ok[i] and conf[i] >= th]
            for h in HOLD_S:
                sim_ts(t, f, ev, h, 'FUT', d, ('T13', 'FUT', h, '')); sim_ts(t, f, ev, h, 'MINI', d, ('T13', 'MINI', h, ''))
        hist_conf.append(conf[win & ok])
    m = win & ok & np.isfinite(y) & (y != 0)
    hist_X.append(X[m]); hist_y.append(y[m])
print('T13 체결 자료 날', len(T13_D), flush=True)


# ── 1분 자료 ──────────────────────────────────────────────────────────────────────
def read_bars(pattern, code=None):
    out = []
    for p in sorted(glob.glob(pattern)):
        try: df = pd.read_csv(p, dtype={'code': str})
        except Exception: continue
        if code is not None: df = df[df['code'].astype(str).str.zfill(6) == code]
        out.append(df)
    if not out: return {}
    df = pd.concat(out); df = df[df['date'] <= LAST]
    df['t'] = df['time'].map(hhmmss)
    return {d: g.sort_values('t') for d, g in df.groupby('date')}


B1 = dict(FUT=read_bars(os.path.join(a_.rbars, 'bars', 'fut', '*.csv.gz')), ETF=read_bars(os.path.join(a_.rbars, 'bars', 'etf', '*.csv.gz')),
          LEV=read_bars(os.path.join(a_.pdata, 'bars', 'etfx', '*.csv.gz'), '122630'), INV=read_bars(os.path.join(a_.pdata, 'bars', 'etfx', '*.csv.gz'), '114800'))
print('1분 자료 날 수', {k: len(v) for k, v in B1.items()}, flush=True)
VER = json.load(open(os.path.join(ROOT, 'paper', 'state', 'hist_verdict.json'), encoding='utf-8'))
HITS = json.load(open(os.path.join(ROOT, 'docs', 'reach', 'data', 'hits.json'), encoding='utf-8'))
POST = {r['date']: (r.get('boards') or {}).get('post') for r in HITS.get('rows', []) if (r.get('boards') or {}).get('post')}

for prod, BD in B1.items():
    ds = sorted(BD); th6 = Thr(10, 20); vp_hist = []; prev_close = None
    for d in ds:
        g = BD[d]; t = g['t'].values.astype(int); o = g['o'].values.astype(float); c = g['c'].values.astype(float)
        h_ = g['h'].values.astype(float); l_ = g['l'].values.astype(float); v = g['v'].values.astype(float)
        r = np.where(o > 0, (c / o - 1) * 100, np.nan); win = (t >= D_LO) & (t <= D_HI)
        th = th6.get()
        if th is not None and th > 0:
            ev_f = [(k, int(np.sign(r[k]))) for k in range(len(t)) if win[k] and np.isfinite(r[k]) and abs(r[k]) >= th and r[k] != 0]
            ev_r = [(k, -s) for k, s in ev_f]
            for hm in HOLD_M:
                sim_bars(t, o, c, ev_f, hm, prod, d, ('T6', prod, hm * 60, '따라가기'))
                sim_bars(t, o, c, ev_r, hm, prod, d, ('T6', prod, hm * 60, '거꾸로'))
                if prod == 'FUT':
                    v_ = VER.get(d)
                    if v_ and v_.get('p') is not None:
                        want = 1 if v_['p'] >= 50 else -1
                        sim_bars(t, o, c, [e for e in ev_f if e[1] == want], hm, prod, d, ('T10', prod, hm * 60, '따라가기+통합결론'))
                        sim_bars(t, o, c, [e for e in ev_r if e[1] == want], hm, prod, d, ('T10', prod, hm * 60, '거꾸로+통합결론'))
        th6.add(r[win])
        # T7 매물대(앞 5일)
        if prod in ('FUT', 'ETF') and len(vp_hist) >= 5:
            bw = 0.5 if prod == 'FUT' else 50.0
            hist = pd.concat(vp_hist[-5:]); bins = np.round(hist['c'].values / bw) * bw
            vol = pd.Series(hist['v'].values).groupby(bins).sum().sort_values(ascending=False)
            nodes = list(vol.index[:3])
            ev = []
            for k in range(1, len(t)):
                if not win[k]: continue
                for L in nodes:
                    if c[k - 1] > L >= c[k]: ev.append((k, 1)); break
                    if c[k - 1] < L <= c[k]: ev.append((k, -1)); break
            for hm in HOLD_M: sim_bars(t, o, c, ev, hm, prod, d, ('T7', prod, hm * 60, ''))
        if prod in ('FUT', 'ETF'): vp_hist.append(g[(g['t'] >= D_LO) & (g['t'] <= 15 * 3600 + 30 * 60)][['c', 'v']])
        # T11 09:10판 예상 고가·저가(가운데 값)
        if prod in ('FUT', 'ETF') and prev_close and POST.get(d):
            pb = POST[d]
            if pb.get('hi_q50') is not None and pb.get('lo_q50') is not None:
                Lh = prev_close * (1 + pb['hi_q50'] / 100); Ll = prev_close * (1 + pb['lo_q50'] / 100)
                ev = []
                kh = [k for k in range(len(t)) if t[k] >= 9 * 3600 + 10 * 60 and win[k] and h_[k] >= Lh]
                kl = [k for k in range(len(t)) if t[k] >= 9 * 3600 + 10 * 60 and win[k] and l_[k] <= Ll]
                if kh: ev.append((kh[0], -1))
                if kl: ev.append((kl[0], 1))
                ev.sort()
                for hm in HOLD_M: sim_bars(t, o, c, ev, hm, prod, d, ('T11', prod, hm * 60, ''))
        prev_close = float(c[t <= 15 * 3600 + 45 * 60][-1]) if (t <= 15 * 3600 + 45 * 60).any() else prev_close

# T12 미국 23시간 1분봉(QQQ·SOXX) → 코스피200 선물 1분(한국 11:00~15:10 겹치는 때)
USB = {}
for p in sorted(glob.glob(os.path.join(a_.us or '', 'x', '20*', '*.csv.gz'))):
    try: df = pd.read_csv(p)
    except Exception: continue
    df = df[df['sym'].isin(['QQQ', 'SOXX'])].copy()
    if not len(df): continue
    df['kd'] = df['kst'].str[:10]; df['t'] = df['kst'].str[11:16].map(lambda x: int(x[:2]) * 3600 + int(x[3:5]) * 60)
    for (sym, kd), g in df.groupby(['sym', 'kd']):
        if kd <= LAST: USB.setdefault((sym, kd), []).append(g)
FB = B1['FUT']
for sym in ('QQQ', 'SOXX'):
    th12 = Thr(3)
    for d in sorted(k[1] for k in USB if k[0] == sym):
        if d not in FB: continue
        u = pd.concat(USB[(sym, d)]).sort_values('t').drop_duplicates('t')
        ut = u['t'].values.astype(int); ur = ((u['close'].astype(float) / u['open'].astype(float) - 1) * 100).values
        win_u = (ut >= 11 * 3600) & (ut <= D_HI)
        g = FB[d]; t = g['t'].values.astype(int); o = g['o'].values.astype(float); c = g['c'].values.astype(float)
        pos = {int(x): i for i, x in enumerate(t)}
        th = th12.get()
        if th is not None and th > 0:
            ev = [(pos[int(ut[i])], int(np.sign(ur[i]))) for i in range(len(ut)) if win_u[i] and np.isfinite(ur[i]) and abs(ur[i]) >= th and ur[i] != 0 and int(ut[i]) in pos]
            ev.sort()
            for hm in HOLD_M:
                sim_bars(t, o, c, ev, hm, 'FUT', d, ('T12', 'FUT', hm * 60, sym)); sim_bars(t, o, c, ev, hm, 'MINI', d, ('T12', 'MINI', hm * 60, sym))
        th12.add(ur[win_u])
print('미국 1분봉 날', len({k[1] for k in USB}), flush=True)

# 주식(관심 종목) — 태양·그림자 1분 묶음
npzs = sorted(glob.glob(os.path.join(a_.lead, 'bars', '20*', '2026????.npz')))
th_s = Thr(10, 20); stk_days = 0; stk_codes = set()
for p in npzs:
    d = os.path.basename(p)[:8]; d = f'{d[:4]}-{d[4:6]}-{d[6:]}'
    if d > LAST: continue
    try: Z = np.load(p, allow_pickle=True)
    except Exception: continue
    codes = [str(x) for x in Z['codes']]; tg = Z['t']; px = Z['px']; op = Z['op']
    tsec = np.array([(int(x) // 100) * 3600 + (int(x) % 100) * 60 for x in tg])
    if px.shape[0] != len(codes) and px.shape[1] == len(codes): px, op = px.T, op.T
    rr = []; th = th_s.get(); stk_days += 1
    for ci, cd in enumerate(codes):
        if cd not in WATCH: continue
        stk_codes.add(cd)
        o, c = op[ci].astype(float), px[ci].astype(float)
        r = np.where(o > 0, (c / o - 1) * 100, np.nan); win = (tsec >= D_LO) & (tsec <= D_HI) & (tsec < 15 * 3600 + 20 * 60)
        rr.append(r[win])
        if th is not None and th > 0:
            ev_f = [(k, int(np.sign(r[k]))) for k in range(len(tsec)) if win[k] and np.isfinite(r[k]) and abs(r[k]) >= th and r[k] != 0]
            for hm in HOLD_M:
                sim_bars(tsec, o, c, ev_f, hm, 'STK', d, ('T6', 'STK', hm * 60, '따라가기'))
                sim_bars(tsec, o, c, [(k, -s) for k, s in ev_f], hm, 'STK', d, ('T6', 'STK', hm * 60, '거꾸로'))
    if rr: th_s.add(np.concatenate(rr))
print('주식 1분 묶음', stk_days, '일 · 관심 종목', len(stk_codes), '개', flush=True)

# ── 판정 ──────────────────────────────────────────────────────────────────────────
NAMES = dict(T1='외국인 선물 순매수 60초 변화 따라가기', T2='개인 선물 순매수 60초 변화 거꾸로', T3='선물 체결 매수−매도 30초 합 따라가기',
             T4='프로그램 전체 순매수 60초 변화 따라가기', T5='베이시스(선물−현물) 10분 z ≥ 2 되돌림', T6='1분 등락이 크면(90% 분위)',
             T7='매물대(앞 5일 거래량 상위 3구간)에 닿으면 반등 쪽', T8='옵션 벽(월물 미결제 최대 행사가)에 닿으면 반대로', T9='태양−지수 선 60초 변화 따라가기',
             T10='1분 등락 거래를 통합 결론 방향으로만', T11='09:10판 예상 고가·저가(가운데 값)에 닿으면 반대로', T12='미국 23시간(QQQ·SOXX) 1분 등락 따라 코스피200 선물', T13='통합 결론 1분 뒤 모형 재료(벌어짐·5초·30초 등락) 앞 날들로 다시 맞춘 확률 상위 10%')
for (tk, prod, hold, var), rows in sorted(TR.items()):
    days = sorted({r[0] for r in rows})
    if not days: continue
    half = days[:math.ceil(len(days) / 2)]; hs = set(half)
    h1 = [r for r in rows if r[0] in hs]; h2 = [r for r in rows if r[0] not in hs]
    f = lambda xs, i: round(float(np.mean([x[i] for x in xs])), 4) if xs else None
    res = dict(test=tk, name=NAMES.get(tk, tk), var=var, prod=prod, hold_s=hold, days=len(days), first=days[0], last=days[-1], n=len(rows),
               gross=f(rows, 2), net=f(rows, 3), hit=round(100 * float(np.mean([1.0 if x[3] > 0 else 0.0 for x in rows])), 1),
               hit_gross=round(100 * float(np.mean([1.0 if x[2] > 0 else 0.0 for x in rows])), 1), cost=round(float(np.mean([x[2] - x[3] for x in rows])), 4),
               h1=dict(n=len(h1), net=f(h1, 3), gross=f(h1, 2), days=len(half)), h2=dict(n=len(h2), net=f(h2, 3), gross=f(h2, 2), days=len(days) - len(half)),
               sum_net=round(float(sum(x[3] for x in rows)), 2))
    res['pass'] = bool(res['h1']['n'] >= 30 and res['h2']['n'] >= 30 and (res['h1']['net'] or -1) > 0 and (res['h2']['net'] or -1) > 0)
    RES.append(res)
for r in RES:
    print(f"{r['test']:4s} {r['prod']:4s} {r['hold_s']:4d}s {r['var'][:12]:12s} 날 {r['days']:3d} 건 {r['n']:5d} 비용 전 {r['gross']:+.4f} 비용 {r['cost']:.4f} 비용 뒤 {r['net']:+.4f} "
          f"(앞 {r['h1']['n']}건 {r['h1']['net']} · 뒤 {r['h2']['n']}건 {r['h2']['net']}) 승률 {r['hit']}% {'통과' if r['pass'] else ''}", flush=True)
json.dump(dict(built=time.strftime('%Y-%m-%d %H:%M'), last=LAST, results=RES, names=NAMES, notes=NOTE,
               data=dict(flow_days=len(FLOW), flow_first=min(FLOW) if FLOW else None, lead_rt_days=len(rt), stk_days=stk_days, stk_codes=len(stk_codes),
                         bars_days={k: len(v) for k, v in B1.items()}, bars_first={k: (min(v) if v else None) for k, v in B1.items()}),
               took=round(time.time() - T0)),
          open(os.path.join(a_.out, 'scalp_1218.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('끝', round(time.time() - T0), '초 · 시험', len(RES), '· 통과', sum(1 for r in RES if r['pass']), flush=True)

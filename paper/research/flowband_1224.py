#!/usr/bin/env python3
"""연구소 S-1224 덧붙임 6 — 코스피200 선물 순매수·체결·호가 잔량으로 '패턴이 있는 시간대'를 찾는 조사(2026-12-24 사용자 요청).

08:00~20:00 의 30분 경계로 만들 수 있는 모든 시작·끝(300개) + 14:30~15:35. 기준은 paper/research/backlog.json S-1224 의 pre '덧붙임 6'(계산 전에 적음).
  · 1년 층: 1분봉으로 추정한 순매수(오른 분봉 거래량 − 내린 분봉 거래량) — 실제 순매수가 아니라 추정.
  · 최근 층: 투자자별 순매수(5초 누적) · 체결 매수−매도(1초) · 총잔량·5호가 잔량(호가 원문) · 1호가 잔량(60초) — 실제 기록, 횟수만.
읽기만 한다(주문·한국투자·KRX·카카오 호출 없음, 장부·설정·웹판을 바꾸지 않음).

  python paper/research/flowband_1224.py --rbars _rbars --vp _vp --flow _flow --fx _fx --main . --out out
"""
import argparse, glob, gzip, json, math, os, sys, time
import numpy as np
import pandas as pd

ap = argparse.ArgumentParser()
for a_ in ('rbars', 'vp', 'flow', 'fx', 'main', 'out'): ap.add_argument('--' + a_, required=True)
ap.add_argument('--until', default='')
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
np.seterr(all='ignore')
T0 = time.time(); TH = 0.03; NOTE = []
TODAY = A.until or pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d')
M0, M1, AUC = 540, 919, 930                      # 정규장 09:00~15:19 · 15:30 종가 동시호가
FM0, FM1, FAUC = 525, 934, 945                   # 선물 낮 08:45~15:34 · 15:45 종가 단일가
NM0, NM1 = 1080, 1199                            # 선물 밤 18:00~19:59
Z0, Z1 = 480, 1200                               # 조사 범위 08:00~20:00
hm = lambda m: f"{int(m)//60:02d}:{int(m)%60:02d}"


# ───────────────────────── 읽기(swing_1224.py 와 같은 규칙) ─────────────────────────
def load_bars(pat, code=None):
    fs = sorted(glob.glob(pat)); df = pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in fs], ignore_index=True)
    if code is not None: df = df[df.code == code]
    df = df[df.date < TODAY].drop_duplicates(['date', 'code', 'time'], keep='last').copy()
    df['m'] = df.time.str[:2].astype(int) * 60 + df.time.str[2:4].astype(int)
    return df


def grid(df, m0, m1):
    G = {k: np.full((D, m1 - m0 + 1), np.nan) for k in 'ohlcv'}
    s = df[(df.m >= m0) & (df.m <= m1) & df.date.isin(DI)]; r = s.date.map(DI).to_numpy(); c = (s.m - m0).to_numpy()
    for k in 'ohlcv': G[k][r, c] = s[k].to_numpy(float)
    return G


def at(df, m): return df[df.m == m].drop_duplicates('date', keep='last').set_index('date').c.reindex(days).to_numpy(float)


def last_before(G, m0, b):
    """분 b 앞(b 는 빼고) 마지막 값"""
    c = G['c'][:, :max(0, b - m0)]
    if c.shape[1] == 0: return np.full(D, np.nan)
    ok = ~np.isnan(c); j = c.shape[1] - 1 - np.argmax(ok[:, ::-1], 1); v = c[np.arange(D), j].copy(); v[~ok.any(1)] = np.nan
    return v


def first_open(G, a=0):
    o = G['o'][:, a:]; ok = ~np.isnan(o); j = np.argmax(ok, 1); v = o[np.arange(D), j].copy(); v[~ok.any(1)] = np.nan
    return v


def sh(x, k=1):
    x = np.asarray(x, float); out = np.full(x.shape, np.nan)
    if k > 0: out[..., k:] = x[..., :-k]
    else: out[...] = x
    return out


etf = load_bars(f'{A.rbars}/bars/etf/*.csv.gz'); fut = load_bars(f'{A.rbars}/bars/fut/*.csv.gz'); n20 = load_bars(f'{A.rbars}/bars/n20/*.csv.gz')
stk = load_bars(f'{A.vp}/bars/stk/*.csv.gz', '005930')
cnt = etf[(etf.m >= M0) & (etf.m <= M1)].groupby('date').size()
days = sorted(cnt[cnt >= 60].index); D = len(days); DI = {d: i for i, d in enumerate(days)}
KG, SG, FG, NG = grid(etf, M0, M1), grid(stk, M0, M1), grid(fut, FM0, FM1), grid(n20, NM0, NM1)
kA, sA, fA = at(etf, AUC), at(stk, AUC), at(fut, FAUC)
validK = (~np.isnan(KG['c'])).sum(1) >= 60; validS = (~np.isnan(SG['c'])).sum(1) >= 60
fClose = np.where(~np.isnan(fA), fA, last_before(FG, FM0, FM1 + 1))
AM = f'{A.main}/data/after_market'
rdc = lambda pat: pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(pat))], ignore_index=True)
eod = rdc(f'{AM}/nxt_stock_eod/*.csv.gz').drop_duplicates(['date', 'code'], keep='last'); e5 = eod[eod.code == '005930'].set_index('date')
eBase = pd.to_numeric(e5.base_prc, errors='coerce').reindex(days).to_numpy(float); nBase = np.full(D, np.nan); nBase[:-1] = eBase[1:]
kc = rdc(f'{AM}/krx_close/*.csv.gz'); kc5 = kc[kc.code == '005930'].drop_duplicates('date', keep='last').set_index('date').close.reindex(days).to_numpy(float)
sClose = np.where(~np.isnan(sA), sA, np.where(~np.isnan(nBase), nBase, kc5))
NOTE.append(f"거래일 {D}일({days[0]}~{days[-1]}) · 삼성전자 {int(validS.sum())}일({days[int(np.argmax(validS))]}~)")


# ───────────────────────── 3% 움직임(그 뒤의 봉만으로) ─────────────────────────
def legs_from(G, aP, valid, b):
    """분 b 부터의 봉만으로 새로 난 3% 상승·하락(swing_1224.find_legs 와 같은 정의: 앞선 봉들의 최저(최고)와 그 봉 시가 중 낮은(높은) 값 → 그 봉 고가(저가))"""
    j0 = max(0, b - M0); pad = aP[:, None]
    o, h, l = (np.concatenate([G[k][:, j0:], pad], 1) for k in 'ohl')
    ok = ~np.isnan(np.concatenate([G['c'][:, j0:], pad], 1))
    L, H = np.where(ok, l, np.inf), np.where(ok, h, -np.inf)
    pm = np.concatenate([np.full((D, 1), np.inf), np.minimum.accumulate(L, 1)[:, :-1]], 1); px = np.concatenate([np.full((D, 1), -np.inf), np.maximum.accumulate(H, 1)[:, :-1]], 1)
    lo = np.minimum(pm, np.where(ok, o, np.inf)); hi = np.maximum(px, np.where(ok, o, -np.inf))
    up = (ok & (h / lo - 1 >= TH - 1e-9)).any(1); dn = (ok & (l / hi - 1 <= -TH + 1e-9)).any(1)
    return up & valid, dn & valid


UPK, DNK = legs_from(KG, kA, validK, M0); UPS, DNS = legs_from(SG, sA, validS, M0)

# ───────────────────────── 시간대 ─────────────────────────
EDGE = list(range(Z0, Z1 + 1, 30)); WIN = [(a, b) for a in EDGE for b in EDGE if a < b] + [(870, 935)]
TR = np.zeros(Z1 - Z0, bool); TR[FM0 - Z0:FM1 + 1 - Z0] = True; TR[NM0 - Z0:NM1 + 1 - Z0] = True


def wkey(a, b, auc=False):
    """거래가 있는 분만 남긴 시간대(값이 같은 시간대를 하나로)"""
    m = np.flatnonzero(TR[a - Z0:b - Z0])
    if not len(m): return None
    return (int(m[0]) + a, int(m[-1]) + a + 1) + ((a <= FAUC < b,) if auc else ())


KEYS = sorted({wkey(a, b) for a, b in WIN if wkey(a, b)}); KI = {k: i for i, k in enumerate(KEYS)}
SP = (870, 935)                                                                # 14:30~15:35 — 추정 순매수는 14:30~16:00 과 값이 같음
label = {}
for a, b in WIN:                                                               # 값이 같은 시간대의 대표 이름: 거래가 있는 가장 짧은 30분 경계(14:30~15:35 는 그대로)
    k = wkey(a, b)
    if k is None: continue
    if k == wkey(*SP): label[k] = (870, 935); continue
    if k not in label or (b - a) < (label[k][1] - label[k][0]): label[k] = (a, b)
wl = lambda k: f"{hm(label[k][0])}~{hm(label[k][1])}"
NOTE.append(f"시간대 {len(WIN)}개(30분 경계 300 + 14:30~15:35) · 선물 거래가 없는 때만 든 시간대 {sum(wkey(a, b) is None for a, b in WIN)}개 · 값이 서로 다른 시간대 {len(KEYS)}개")

# ───────────────────────── 1년 층: 추정 순매수 ─────────────────────────
SV = np.full((D, Z1 - Z0), np.nan); VV = SV.copy()
for G, m0 in ((FG, FM0), (NG, NM0)):
    c, o, v = G['c'], G['o'], G['v']; s = np.where(np.isnan(c), np.nan, np.sign(c - o) * v)
    SV[:, m0 - Z0:m0 - Z0 + c.shape[1]] = s; VV[:, m0 - Z0:m0 - Z0 + c.shape[1]] = np.where(np.isnan(c), np.nan, v)
cS = np.concatenate([np.zeros((D, 1)), np.nancumsum(SV, 1)], 1); cN = np.concatenate([np.zeros((D, 1)), np.cumsum(~np.isnan(SV), 1)], 1); cT = np.concatenate([[0], np.cumsum(TR)])
EST = np.full((len(KEYS), D), np.nan)
for i, (a, b) in enumerate(KEYS):
    n = cN[:, b - Z0] - cN[:, a - Z0]; need = 0.6 * (cT[b - Z0] - cT[a - Z0])
    EST[i] = np.where(n >= max(1, need), cS[:, b - Z0] - cS[:, a - Z0], np.nan)
MAG = pd.DataFrame(np.abs(EST).T).rolling(20, min_periods=10).mean().shift(1).to_numpy().T
CN = ['순매수', '순매도', '크게 순매수(평균 크기 이상)', '크게 순매도(평균 크기 이상)']
f_ = lambda c, *v: np.where(np.logical_and.reduce([~np.isnan(x) for x in v]), c.astype(float), np.nan)
COND = np.stack([f_(EST > 0, EST), f_(EST < 0, EST), f_(EST >= MAG, EST, MAG), f_(EST <= -MAG, EST, MAG)], 1)      # 시간대 × 조건 × 날


# ───────────────────────── 견주기 ─────────────────────────
def lch(n, k): return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def fisher(a, b, c, d):
    n1, n2, k = a + b, c + d, a + c; N = n1 + n2
    if n1 == 0 or n2 == 0: return None
    lp = lambda x: lch(n1, x) + lch(n2, k - x) - lch(N, k); p0 = lp(a)
    return min(1.0, sum(math.exp(lp(x)) for x in range(max(0, k - n2), min(k, n1) + 1) if lp(x) <= p0 + 1e-9))


def bh(ps):
    idx = [i for i, p in enumerate(ps) if p is not None]; m = len(idx); q = [None] * len(ps); prev = 1.0
    for r, i in sorted(((r + 1, i) for r, i in enumerate(sorted(idx, key=lambda j: ps[j]))), reverse=True): prev = min(prev, ps[i] * m / r); q[i] = prev
    return q


div = lambda a, b: (a / b) if b else None


def ratio(a, b):
    if a is None or b is None: return None
    if b == 0: return None if a == 0 else float('inf')
    return a / b


def halves(valid):
    ix = np.flatnonzero(valid); h = np.zeros(D, int); h[ix[(len(ix) + 1) // 2]:] = 1
    return h


def zmat(k1, n1, k2, n2, mn):
    p = (k1 + k2) / (n1 + n2); z = (k1 / n1 - k2 / n2) / np.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    return np.where((n1 >= mn) & (n2 >= mn) & np.isfinite(z), z, 0.0)


ENDS = [b for b in range(540, 901, 30)]                                        # 당일 결과를 볼 끝 09:00~15:00
pf = {b: last_before(FG, FM0, b) for b in ENDS}; psS = {b: (first_open(SG) if b == M0 else last_before(SG, M0, b)) for b in ENDS}
TGT = {'코스피': dict(valid=validK, up=UPK, dn=DNK, G=KG, a=kA), '삼성전자': dict(valid=validS, up=UPS, dn=DNS, G=SG, a=sA)}
FAM = []                                                                       # 묶음: 이름, 종목, 전날/당일, 결과 이름, 끝별 (사건, 견줄 날)


def fam(no, tgt, when, ev_name, cmp_name, masks): FAM.append(dict(no=no, target=tgt, when=when, ev=ev_name, cmp=cmp_name, masks=masks))


for t, x in TGT.items():
    v, up, dn = x['valid'], x['up'], x['dn']; nm = v & ~up & ~dn
    x['fresh'] = {b: legs_from(x['G'], x['a'], v, b) for b in ENDS}
    fam(1, t, '전날', '3% 상승이 난 날', '평소 날', {None: (up, nm)}); fam(2, t, '전날', '3% 하락이 난 날', '평소 날', {None: (dn, nm)})
    fam(3, t, '전날', '3% 상승만 난 날', '3% 하락만 난 날', {None: (up & ~dn, dn & ~up)})
    fr = x['fresh']
    fam(4, t, '당일', '그 뒤 새로 3% 상승', '그 뒤 평소', {b: (fr[b][0], v & ~fr[b][0] & ~fr[b][1]) for b in ENDS})
    fam(5, t, '당일', '그 뒤 새로 3% 하락', '그 뒤 평소', {b: (fr[b][1], v & ~fr[b][0] & ~fr[b][1]) for b in ENDS})
    fam(6, t, '당일', '그 뒤 3% 상승만', '그 뒤 3% 하락만', {b: (fr[b][0] & ~fr[b][1], fr[b][1] & ~fr[b][0]) for b in ENDS})
    cl, pb = (fClose, pf) if t == '코스피' else (sClose, psS)
    rb = {b: np.where(v, cl / pb[b] - 1, np.nan) for b in ENDS}; x['rb'] = rb
    fam(7, t, '당일', '그 뒤 마감까지 오른 날', '그 뒤 마감까지 내린 날', {b: (rb[b] > 0, rb[b] < 0) for b in ENDS})
    op = first_open(FG, M0 - FM0) if t == '코스피' else first_open(SG)
    ro = np.where(v, cl / op - 1, np.nan); x['ro'] = ro
    fam(8, t, '전날', '다음 날 시가→종가 오른 날', '다음 날 시가→종가 내린 날', {None: (ro > 0, ro < 0)})


def fam_rows(F, cond, keys, end_of):
    """이 묶음에서 볼 (시간대, 조건)과 결과 이름표. end_of: 시간대 → 끝(당일 묶음은 끝마다 결과가 다름)"""
    if F['when'] == '전날': return [(i, None) for i in range(len(keys))], sh(cond, 1)
    return [(i, end_of(k)) for i, k in enumerate(keys) if end_of(k) in F['masks']], cond


SHIFT = list(range(10, D - 9)); ROWS = []; SCAN = []
for F in FAM:
    lst, C = fam_rows(F, COND, KEYS, lambda k: label[k][1]); half = halves(TGT[F['target']]['valid']); rows = []; Z = []; ZS = []
    for b in F['masks']:
        g = [i for i, e in lst if e == b]
        if not g: continue
        X = C[g].reshape(len(g) * 4, D); one = (X == 1).astype(float); av = (~np.isnan(X)).astype(float); ev, cm = (m.astype(float) for m in F['masks'][b])
        k1, n1, k2, n2 = one @ ev, av @ ev, one @ cm, av @ cm
        h = [[(one @ (m * (half == s))).astype(int) for m in (ev, cm)] + [(av @ (m * (half == s))).astype(int) for m in (ev, cm)] for s in (0, 1)]
        Z.append(zmat(k1, n1, k2, n2, 20))
        evs = np.stack([np.roll(ev, s) for s in SHIFT], 1); cms = np.stack([np.roll(cm, s) for s in SHIFT], 1)
        ZS.append(zmat(one @ evs, av @ evs, one @ cms, av @ cms, 20))
        for r in range(len(X)):
            i, c = g[r // 4], r % 4; a_, b_, c_, d_ = int(k1[r]), int(n1[r]), int(k2[r]), int(n2[r]); pe, pn = div(a_, b_), div(c_, d_)
            row = dict(fam=F['no'], target=F['target'], when=F['when'], ev=F['ev'], cmp=F['cmp'], window=wl(KEYS[i]), a=label[KEYS[i]][0], b=label[KEYS[i]][1], cond=CN[c],
                       k_ev=a_, n_ev=b_, p_ev=pe, k_cmp=c_, n_cmp=d_, p_cmp=pn, diff=(None if pe is None or pn is None else pe - pn), ratio=ratio(pe, pn), pval=fisher(a_, b_ - a_, c_, d_ - c_),
                       n_cond=a_ + c_, p_cond=div(a_, a_ + c_), base=div(b_, b_ + d_),
                       k_ev_h1=h[0][0][r], n_ev_h1=h[0][2][r], k_cmp_h1=h[0][1][r], n_cmp_h1=h[0][3][r], k_ev_h2=h[1][0][r], n_ev_h2=h[1][2][r], k_cmp_h2=h[1][1][r], n_cmp_h2=h[1][3][r])
            row['ratio_h1'] = ratio(div(row['k_ev_h1'], row['n_ev_h1']), div(row['k_cmp_h1'], row['n_cmp_h1'])); row['ratio_h2'] = ratio(div(row['k_ev_h2'], row['n_ev_h2']), div(row['k_cmp_h2'], row['n_cmp_h2']))
            rows.append(row)
    Z = np.concatenate(Z); ZS = np.concatenate(ZS, 0); mx = np.abs(ZS).max(0); top = np.abs(Z).max()
    for r, q in zip(rows, bh([r['pval'] for r in rows])): r['q'] = q
    for j, r in enumerate(rows):
        r['z'] = float(Z[j]); r['p_shift'] = float((1 + (np.abs(ZS[j]) >= abs(Z[j]) - 1e-12).sum()) / (1 + len(SHIFT))) if Z[j] != 0 else None
        r['p_scan'] = float((1 + (mx >= abs(Z[j]) - 1e-12).sum()) / (1 + len(SHIFT))) if Z[j] != 0 else None
        rt, r1, r2 = r['ratio'], r['ratio_h1'], r['ratio_h2']
        if min(r['n_ev'], r['n_cmp']) < 20: r['verdict'] = '표본 적음'
        elif rt is None or r['q'] is None or r['q'] > 0.10 or not (rt >= 1.3 or rt <= 0.77): r['verdict'] = '차이 없음'
        else:
            more = rt >= 1.3; ok = r1 is not None and r2 is not None and ((r1 >= 1.15 and r2 >= 1.15) if more else (r1 <= 0.87 and r2 <= 0.87))
            r['verdict'] = ('뚜렷(앞·뒤 모두)' if ok else '한쪽 반년만') + ('' if more else ' · 덜 나타남')
        r['found'] = '예' if (r['verdict'].startswith('뚜렷') and r['p_scan'] is not None and r['p_scan'] <= 0.10) else '아니오'
    j = int(np.argmax(np.abs(Z))); b_ = rows[j]
    SCAN.append(dict(layer='1년 추정', measure='추정 순매수', fam=F['no'], target=F['target'], when=F['when'], ev=F['ev'], cmp=F['cmp'], n_windows=len(lst), n_rows=len(rows),
                     n_clear=sum(r['verdict'].startswith('뚜렷') for r in rows), n_found=sum(r['found'] == '예' for r in rows), best_window=b_['window'], best_cond=b_['cond'], best_k_ev=b_['k_ev'], best_n_ev=b_['n_ev'],
                     best_k_cmp=b_['k_cmp'], best_n_cmp=b_['n_cmp'], best_p=b_['pval'], best_q=b_['q'], best_verdict=b_['verdict'], p_scan=float((1 + (mx >= top - 1e-12).sum()) / (1 + len(SHIFT))), chance_max_z=float(np.median(mx)), best_z=float(Z[j])))
    ROWS += rows

# 조건이 나온 날 기준: 그 뒤 3% 상승·하락·어느 쪽이든·오름(다음 날 시가→종가 또는 그 시간대 뒤 마감까지) — 모든 거래일이 분모
RT = np.full((len(KEYS), D), np.nan); PX = {'o': np.full((D, Z1 - Z0), np.nan), 'c': np.full((D, Z1 - Z0), np.nan)}
for G, m0 in ((FG, FM0), (NG, NM0)):
    for k in 'oc': PX[k][:, m0 - Z0:m0 - Z0 + G[k].shape[1]] = G[k]
for i, (a, b) in enumerate(KEYS): RT[i] = np.where(np.isnan(EST[i]), np.nan, last_before(PX, 0, b - Z0) / first_open({'o': PX['o'][:, a - Z0:b - Z0]}) - 1)
MR = pd.DataFrame(np.abs(RT).T).rolling(20, min_periods=10).mean().shift(1).to_numpy().T
PCOND = np.stack([f_(RT > 0, RT), f_(RT < 0, RT), f_(RT >= MR, RT, MR), f_(RT <= -MR, RT, MR)], 1)                    # 확인용: 추정 순매수 대신 그 시간대 선물 등락
CD = []; STR = []
FOUND = {(r['fam'], r['target'], r['window'], r['cond']) for r in ROWS if r['verdict'].startswith('뚜렷')}
for t, x in TGT.items():
    v, legday = x['valid'], (x['up'] | x['dn']) & x['valid']; pq = sh(np.where(v, legday.astype(float), np.nan))
    for when in ('전날', '당일'):
        C = sh(COND, 1) if when == '전날' else COND; PC = sh(PCOND, 1) if when == '전날' else PCOND
        for i, k in enumerate(KEYS):
            e_ = label[k][1]
            if when == '당일' and e_ not in ENDS: continue
            up, dn, rr = (x['up'], x['dn'], x['ro']) if when == '전날' else (x['fresh'][e_][0], x['fresh'][e_][1], x['rb'][e_])
            for c in range(4):
                y = C[i, c]; ok = v & ~np.isnan(y); h, n = ok & (y == 1), ok & (y == 0); r = dict(target=t, when=when, window=wl(k), a=label[k][0], b=e_, cond=CN[c])
                for nm, m in (('c', h), ('n', n)):
                    q = m & ~np.isnan(rr); r.update({f'n_{nm}': int(m.sum()), f'up_{nm}': int((m & up).sum()), f'dn_{nm}': int((m & dn).sum()), f'any_{nm}': int((m & (up | dn)).sum()), f'pos_{nm}': int((q & (rr > 0)).sum()), f'neg_{nm}': int((q & (rr < 0)).sum()), f'avg_{nm}': (float(rr[q].mean() * 100) if q.any() else None)})
                CD.append(r)
                for f, ev in ((1, up), (2, dn)) if when == '전날' else ((4, up), (5, dn)):
                    if (f, t, wl(k), CN[c]) not in FOUND: continue
                    if when == '전날': S_ = (('전날 3% 움직임이 없던 날', pq == 0), ('전날 3% 움직임이 있던 날', pq == 1))
                    else:
                        early = legday & ~(up | dn) if e_ > M0 else np.zeros(D, bool); j1 = e_ - M0
                        G_ = {kk: np.where(np.arange(x['G'][kk].shape[1])[None, :] < j1, x['G'][kk], np.nan) for kk in 'ohlc'}; u0, d0 = legs_from(G_, np.full(D, np.nan), v, M0); done = u0 | d0
                        S_ = (('그때까지 3% 움직임이 없던 날', ~done), ('그때까지 3% 움직임이 있던 날', done))
                    q = dict(fam=f, target=t, when=when, window=wl(k), cond=CN[c]); z = PC[i, c]; okp = v & ~np.isnan(z); nmz = v & ~up & ~dn
                    for tag, (nm, m) in zip(('a', 'b'), S_): q.update({f'{tag}_name': nm, f'{tag}_cond_n': int((h & m).sum()), f'{tag}_cond_k': int((h & m & ev).sum()), f'{tag}_not_n': int((n & m).sum()), f'{tag}_not_k': int((n & m & ev).sum())})
                    q.update(price_k_ev=int((okp & ev & (z == 1)).sum()), price_n_ev=int((okp & ev).sum()), price_k_cmp=int((okp & nmz & (z == 1)).sum()), price_n_cmp=int((okp & nmz).sum()), both=int((okp & ok & (z == 1) & (y == 1)).sum()), est_only=int((okp & ok & (z == 0) & (y == 1)).sum()), price_only=int((okp & ok & (z == 1) & (y == 0)).sum()))
                    STR.append(q)

# 움직임 중까지 포함한 같은 시간대(설명용 — 함께 움직인 것)
DUR = []
for t, x in TGT.items():
    v, up, dn = x['valid'], x['up'], x['dn']
    for i, k in enumerate(KEYS):
        r = dict(target=t, window=wl(k), a=label[k][0], b=label[k][1])
        for nm, m in (('up_only', up & ~dn), ('dn_only', dn & ~up), ('both', up & dn), ('normal', v & ~up & ~dn)):
            e = EST[i][m & v]; e = e[~np.isnan(e)]; r[f'k_{nm}'] = int((e > 0).sum()); r[f'n_{nm}'] = int(len(e))
        DUR.append(r)

# ───────────────────────── 최근 층: 실제 기록 ─────────────────────────
MM = np.arange(Z0, 1211)


def secs(ts):
    t = ts.astype(str).str[-8:]; return (t.str[:2].astype(int) * 3600 + t.str[3:5].astype(int) * 60 + t.str[6:8].astype(int)).to_numpy()


REC = {}                                                                       # 날짜 → {'inv': {칸: 분 누적}, 'min': {잰 것: 분 값 배열}}
fdays = sorted({os.path.basename(f)[:10] for f in glob.glob(f'{A.flow}/flow/*/????-??-??.csv')} & set(days))
INV = [('f_frgn_ntby_qty', '외국인 순매수'), ('f_orgn_ntby_qty', '기관 순매수'), ('f_prsn_ntby_qty', '개인 순매수')]
for d in fdays:
    R = REC.setdefault(d, dict(inv={}, buy=np.full(Z1 - Z0, np.nan), sell=np.full(Z1 - Z0, np.nan), tot=np.full(Z1 - Z0, np.nan), five=np.full(Z1 - Z0, np.nan), one=np.full(Z1 - Z0, np.nan)))
    b_ = f'{A.flow}/flow/{d[:7]}/{d}'; df = pd.read_csv(b_ + '.csv'); s = secs(df.ts)
    for c, _ in INV:
        x = pd.to_numeric(df.get(c), errors='coerce') if c in df else pd.Series(dtype=float); live = pd.to_numeric(df.get('f_frgn_shnu_vol'), errors='coerce').fillna(0).to_numpy() > 0 if len(x) else np.array([])
        ok = x.notna().to_numpy() & live if len(x) else np.array([], bool)
        if not ok.any(): continue
        s_, v_ = s[ok], x.to_numpy(float)[ok]; o_ = np.argsort(s_, kind='stable'); s_, v_ = s_[o_], v_[o_]
        j = np.searchsorted(s_, MM * 60, side='left') - 1; arr = np.where(j >= 0, v_[np.clip(j, 0, None)], np.nan)
        arr[MM * 60 > s_[-1] + 120] = np.nan
        if s_[-1] >= 15 * 3600 + 46 * 60: arr[(MM >= 950) & (MM <= NM0)] = v_[-1]        # 15:45 단일가까지 받은 날은 그 뒤(18:00 까지) 끝 값 그대로
        arr[MM <= FM0] = 0.0; R['inv'][c] = arr
    if os.path.exists(b_ + '_tick.csv'):
        z = pd.read_csv(b_ + '_tick.csv'); m = secs(z.ts) // 60 - Z0; ok = (m >= FM0 - Z0) & (m <= FM1 - Z0)
        for c in ('buy', 'sell'):
            g = pd.to_numeric(z[c], errors='coerce').fillna(0)[ok].groupby(m[ok]).sum(); R[c][g.index.to_numpy(int)] = g.to_numpy(float)
    if os.path.exists(b_ + '_spread.csv'):
        z = pd.read_csv(b_ + '_spread.csv'); z = z[z.kind == 'fut']; bq, aq = pd.to_numeric(z.bid_q, errors='coerce'), pd.to_numeric(z.ask_q, errors='coerce'); m = secs(z.ts) // 60 - Z0 if len(z) else np.array([], int)
        r = ((bq - aq) / (bq + aq)).to_numpy(float)
        for mi, v in zip(m, r):
            if 0 <= mi < Z1 - Z0 and not np.isnan(v): R['one'][mi] = v if np.isnan(R['one'][mi]) else (R['one'][mi] + v) / 2

fxn = {}; TK = {}
for f in sorted(glob.glob(f'{A.fx}/fx_*.csv.gz')):                             # 호가·체결 원문: 초마다 마지막 총잔량·5호가 합(비면 10초까지 앞 값) → 분 평균
    d = os.path.basename(f)[3:13]; hh = int(os.path.basename(f).split('_')[-1][:2])
    if d not in DI or not (8 <= hh <= 15 or 18 <= hh <= 19): continue
    Q = TK.setdefault(d, dict(tot={}, five={}, q=None, lp=None, dr=1, buy={}, sell={}))
    with gzip.open(f, 'rt', encoding='utf-8', errors='replace') as fh:
        for ln in fh:
            i = ln.find(','); tr = ln[i + 1:i + 9]
            if tr not in ('H0IFASP0', 'H0MFASP0', 'H0IFCNT0', 'H0MFCNT0') or ln[i + 10:i + 13] != 'A01': continue
            r = ln[i + 10:].rstrip('\n').split('^'); t = r[1]; s = int(t[:2]) * 3600 + int(t[2:4]) * 60 + int(t[4:6])
            if tr[4:] == 'ASP0':
                if len(r) < 36: continue
                ta, tb = float(r[34]), float(r[35]); a5 = sum(map(float, r[22:27])); b5 = sum(map(float, r[27:32]))
                if ta + tb > 0: Q['tot'][s] = (tb - ta) / (tb + ta)
                if a5 + b5 > 0: Q['five'][s] = (b5 - a5) / (b5 + a5)
                Q['q'] = (float(r[2]), float(r[7])); fxn[d] = fxn.get(d, 0) + 1
            else:
                p, v = float(r[5]), float(r[9]); q = Q['q']
                if q and p >= q[0] - 1e-9: k = 1
                elif q and p <= q[1] + 1e-9: k = -1
                elif Q['lp'] is not None and p != Q['lp']: k = 1 if p > Q['lp'] else -1
                else: k = Q['dr']
                Q['dr'] = k; Q['lp'] = p; w = Q['buy'] if k > 0 else Q['sell']; w[s // 60] = w.get(s // 60, 0) + v
for d, Q in TK.items():
    R = REC.setdefault(d, dict(inv={}, buy=np.full(Z1 - Z0, np.nan), sell=np.full(Z1 - Z0, np.nan), tot=np.full(Z1 - Z0, np.nan), five=np.full(Z1 - Z0, np.nan), one=np.full(Z1 - Z0, np.nan)))
    for c in ('tot', 'five'):
        a = np.full((Z1 - Z0) * 60, np.nan)
        for s, v in Q[c].items():
            if Z0 * 60 <= s < Z1 * 60: a[s - Z0 * 60] = v
        a = pd.Series(a).ffill(limit=10).to_numpy().reshape(-1, 60); n = (~np.isnan(a)).sum(1); a = np.where(n >= 20, np.nanmean(a, 1), np.nan); a[~TR] = np.nan; R[c] = a
    for c in ('buy', 'sell'):                                                  # 밤 체결은 원문에서(낮은 1초 기록 그대로)
        for m, v in Q[c].items():
            if NM0 <= m <= NM1: R[c][m - Z0] = v
    nt = np.arange(NM0 - Z0, NM1 + 1 - Z0); has = ~np.isnan(R['buy'][nt]) | ~np.isnan(R['sell'][nt])
    for c in ('buy', 'sell'): R[c][nt] = np.where(has, np.nan_to_num(R[c][nt]), np.nan)
    R['fxbuy'] = {m: v for m, v in Q['buy'].items() if m < 960}; R['fxsell'] = {m: v for m, v in Q['sell'].items() if m < 960}

MEAS = [(lab, 'inv', c) for c, lab in INV] + [('체결 매수−매도', 'exe', None), ('총잔량(매수−매도)', 'tot', None), ('5호가 잔량(매수−매도)', 'five', None), ('1호가 잔량(매수−매도)', 'one', None)]


def real(d, meas, a, b):
    """날짜 d, 시간대 [a, b) 의 실제 값 — 투자자별·체결은 계약 합, 잔량은 (매수−매도)÷합의 시간 평균. 기록이 모자라면 None"""
    R = REC.get(d); lab, kind, c = meas
    if R is None: return None
    if kind == 'inv':
        x = R['inv'].get(c)
        if x is None or b > NM0 or a >= FAUC + 1 or b <= FM0: return None         # 밤 투자자별 기록 없음
        v0, v1 = x[a - Z0], x[b - Z0]
        return None if (np.isnan(v0) or np.isnan(v1)) else float(v1 - v0)
    m = TR[a - Z0:b - Z0]; n = int(m.sum())
    if n == 0: return None
    if kind == 'exe':
        y, w = R['buy'][a - Z0:b - Z0][m], R['sell'][a - Z0:b - Z0][m]; ok = ~np.isnan(y) & ~np.isnan(w)
        return float((y[ok] - w[ok]).sum()) if ok.sum() >= 0.8 * n else None
    y = R[kind][a - Z0:b - Z0][m]; ok = ~np.isnan(y)
    if kind == 'one':
        rng = np.arange(a, b)[m]; n = int(((rng >= 541) & (rng <= 917)).sum())
        if n < 0.6 * len(rng): return None
        return float(np.mean(y[ok])) if ok.sum() >= 0.6 * n else None
    return float(np.mean(y[ok])) if ok.sum() >= 0.8 * n else None


RK = sorted({wkey(a, b, True) for a, b in WIN if wkey(a, b)})                  # 투자자별은 15:45 단일가가 들어가느냐로 한 번 더 갈림
rlab = {}
for a, b in WIN:
    k = wkey(a, b, True)
    if k is None: continue
    if (a, b) == SP: rlab[k] = SP; continue
    if k not in rlab or (rlab[k] != SP and (b - a) < (rlab[k][1] - rlab[k][0])): rlab[k] = (a, b)
rdays = sorted(d for d in REC if d in DI)
RV = {me[0]: np.full((len(RK), D), np.nan) for me in MEAS}
for me in MEAS:
    for i, k in enumerate(RK):
        for d in rdays:
            v = real(d, me, *rlab[k])
            if v is not None: RV[me[0]][i, DI[d]] = v
rng = np.random.default_rng(1224); NP = 2000; RROWS = []; RSCAN = []
for me in MEAS:
    X = RV[me[0]]; same = {}                                                    # 단일가가 없는 재료(체결·잔량)는 값이 같은 시간대가 하나 더 생김 — 첫 것만
    use = []
    for i, k in enumerate(RK):
        kk = k if me[1] == 'inv' else k[:2]
        if kk in same: continue
        same[kk] = i; use.append(i)
    for F in FAM:
        lst = [(i, None) for i in use] if F['when'] == '전날' else [(i, rlab[RK[i]][1]) for i in use if rlab[RK[i]][1] in F['masks']]
        V = sh(X, 1) if F['when'] == '전날' else X; S = np.sign(V); obs = []; mats = []
        dd = np.flatnonzero(~np.isnan(S).all(0))                                 # 이 재료에 값이 하나라도 있는 날
        if not len(dd): continue
        for i, b in lst:
            ev, cm = F['masks'][b]; s = S[i]; av = ~np.isnan(s) & (s != 0); pos = av & (s > 0)
            r = dict(measure=me[0], fam=F['no'], target=F['target'], when=F['when'], ev=F['ev'], cmp=F['cmp'], window=f"{hm(rlab[RK[i]][0])}~{hm(rlab[RK[i]][1])}", a=rlab[RK[i]][0], b=rlab[RK[i]][1],
                     k_ev=int((pos & ev).sum()), n_ev=int((av & ev).sum()), k_cmp=int((pos & cm).sum()), n_cmp=int((av & cm).sum()),
                     med_ev=(float(np.median(V[i][av & ev])) if (av & ev).any() else None), med_cmp=(float(np.median(V[i][av & cm])) if (av & cm).any() else None))
            if r['n_ev'] + r['n_cmp'] == 0: continue
            RROWS.append(r); obs.append(r); mats.append((pos[dd].astype(float), av[dd].astype(float), ev[dd].astype(float), cm[dd].astype(float)))
        if not obs: continue
        P, V_, E, C_ = (np.stack([m[j] for m in mats]) for j in range(4))
        z4 = lambda e, c: ((P * e).sum(1), (V_ * e).sum(1), (P * c).sum(1), (V_ * c).sum(1))
        k_ = z4(E, C_); zz = zmat(*k_, 3); mxs = np.empty(NP); tst = np.empty(NP, bool); obs_t = int(((k_[1] >= 3) & (k_[3] >= 3)).sum())
        for t_ in range(NP):
            pr = rng.permutation(len(dd)); kk = z4(E[:, pr], C_[:, pr]); mxs[t_] = np.abs(zmat(*kk, 3)).max(); tst[t_] = bool(((kk[1] >= 3) & (kk[3] >= 3)).any())
        j = int(np.argmax(np.abs(zz))); o = obs[j]
        RSCAN.append(dict(layer='최근 실제', measure=me[0], fam=F['no'], target=F['target'], when=F['when'], ev=F['ev'], cmp=F['cmp'], n_days=int(len(dd)), n_windows=len(obs), best_window=o['window'], best_k_ev=o['k_ev'], best_n_ev=o['n_ev'],
                          best_k_cmp=o['k_cmp'], best_n_cmp=o['n_cmp'], best_z=(float(zz[j]) if obs_t else None), p_scan=(float((1 + ((mxs >= abs(zz[j]) - 1e-12) & tst).sum()) / (1 + tst.sum())) if obs_t else None), testable=obs_t))

# ───────────────────────── 30분 칸: 날짜별 실제 값 · 함께 움직임 · 추정과 견주기 ─────────────────────────
SLOT = [(FM0, 540)] + [(a, a + 30) for a in range(540, 930, 30)] + [(930, 935)] + [(a, a + 30) for a in range(NM0, Z1, 30)]
CUM = {b: None for _, b in SLOT}; SL = []
for a, b in SLOT:
    G, m0 = (FG, FM0) if a < 960 else (NG, NM0); lo, hi = a - m0, b - m0
    op = first_open({'o': G['o'][:, lo:hi]}); cl = last_before({'c': G['c'][:, lo:hi]}, 0, hi - lo); ret = cl / op - 1
    e = np.where((cN[:, b - Z0] - cN[:, a - Z0]) >= 0.6 * (b - a), cS[:, b - Z0] - cS[:, a - Z0], np.nan)
    for i in range(D):
        r = dict(date=days[i], slot=f'{hm(a)}~{hm(b)}', a=a, b=b, ret_pct=(None if np.isnan(ret[i]) else round(ret[i] * 100, 4)), est=(None if np.isnan(e[i]) else float(e[i])), vol=float(np.nansum(G['v'][i, lo:hi])))
        for me in MEAS:
            r[me[0]] = real(days[i], me, a, b) if days[i] in REC else None
        SL.append(r)
SLD = pd.DataFrame(SL); MN = [m[0] for m in MEAS]; TOG = []; PRX = []
sg = lambda x: np.sign(pd.to_numeric(x, errors='coerce'))
for nm in ['est'] + MN:
    for sl, g in list(SLD.groupby('slot', sort=False)) + [('낮 전체 칸(09:00~15:30)', SLD[(SLD.a >= 540) & (SLD.b <= 930)])]:
        x, y = sg(g[nm]), sg(g.ret_pct); ok = x.notna() & y.notna() & (x != 0) & (y != 0)
        if not ok.any(): continue
        by = (x[ok] == y[ok]).groupby(g.date[ok]).mean()
        TOG.append(dict(measure=('추정 순매수(1년)' if nm == 'est' else nm), slot=sl, k_same=int((x[ok] == y[ok]).sum()), n=int(ok.sum()), n_days=int(by.size), days_over_half=int((by > 0.5).sum()), days_under_half=int((by < 0.5).sum()),
                        corr=float(np.corrcoef(pd.to_numeric(g[nm][ok]), g.ret_pct[ok])[0, 1]) if ok.sum() > 3 else None))
day_sl = SLD[(SLD.a >= FM0) & (SLD.b <= 935)]
for nm in MN:
    for sl, g in list(day_sl.groupby('slot', sort=False)) + [('낮 전체 칸', day_sl)]:
        x, y = pd.to_numeric(g.est, errors='coerce'), pd.to_numeric(g[nm], errors='coerce'); ok = x.notna() & y.notna() & (x != 0) & (y != 0)
        if ok.sum() < 3: continue
        PRX.append(dict(measure=nm, slot=sl, k_same=int((np.sign(x[ok]) == np.sign(y[ok])).sum()), n=int(ok.sum()), corr=float(np.corrcoef(x[ok], y[ok])[0, 1])))
HAB = []
for nm in MN:
    for (a_s, sl), g in SLD.groupby(['a', 'slot']):
        x = pd.to_numeric(g[nm], errors='coerce').dropna(); x = x[x != 0]
        if len(x): HAB.append(dict(measure=nm, slot=sl, a=int(a_s), k_buy=int((x > 0).sum()), n=int(len(x)), median=float(x.median()), mean=float(x.mean()), p=min(1.0, sum(math.comb(len(x), j) for j in range(len(x) + 1) if math.comb(len(x), j) <= math.comb(len(x), int((x > 0).sum())) + 1e-9) / 2 ** len(x))))
# 체결 방향 셈이 맞는지: 원문에서 다시 센 낮 체결과 1초 기록
CHK = []
for d in sorted(TK):
    R = REC[d]
    if not R.get('fxbuy') or np.isnan(R['buy'][FM0 - Z0:FM1 - Z0]).all(): continue
    ms = [m for m in range(FM0, FM1 + 1) if m in R['fxbuy'] or m in R['fxsell']]; ms = [m for m in ms if not np.isnan(R['buy'][m - Z0])]
    n1 = np.array([R['fxbuy'].get(m, 0) - R['fxsell'].get(m, 0) for m in ms]); n2 = np.array([R['buy'][m - Z0] - R['sell'][m - Z0] for m in ms])
    CHK.append(dict(date=d, minutes=len(ms), raw_buy=sum(R['fxbuy'].get(m, 0) for m in ms), raw_sell=sum(R['fxsell'].get(m, 0) for m in ms), sec_buy=float(sum(R['buy'][m - Z0] for m in ms)), sec_sell=float(sum(R['sell'][m - Z0] for m in ms)), corr=float(np.corrcoef(n1, n2)[0, 1]) if len(ms) > 3 else None))
NOTE.append('실제 기록이 있는 날: ' + ' · '.join(f"{me[0]} {int((~np.isnan(RV[me[0]]).all(0)).sum())}일" for me in MEAS))
NOTE.append('호가 원문이 있는 날(낮·밤): ' + ' · '.join(f"{d[5:]} {n:,}줄" for d, n in sorted(fxn.items())))


# ───────────────────────── 저장 ─────────────────────────
def clean(v):
    if isinstance(v, (np.floating, float)): return None if np.isnan(v) else (1e9 if np.isinf(v) else float(v))
    if isinstance(v, np.integer): return int(v)
    return v


def save(rows, nm): pd.DataFrame([{k: clean(v) for k, v in r.items()} for r in rows]).to_csv(f'{A.out}/{nm}.csv', index=False, encoding='utf-8')


save(ROWS, 'fb_year_rows'); save(SCAN + RSCAN, 'fb_scan'); save(DUR, 'fb_during'); save(RROWS, 'fb_recent_rows'); save(TOG, 'fb_together'); save(PRX, 'fb_proxy'); save(CHK, 'fb_check_exec')
save(CD, 'fb_cond'); save(STR, 'fb_strata'); save(HAB, 'fb_habit')
save([r for r in SL if r['date'] in REC], 'fb_slots'); SLD[['date', 'slot', 'a', 'b', 'ret_pct', 'est', 'vol']].to_csv(f'{A.out}/fb_slots_year.csv', index=False)
save([dict(a=hm(a), b=hm(b), note=('거래 없음' if wkey(a, b) is None else ''), same_as=('' if wkey(a, b) is None else wl(wkey(a, b)))) for a, b in WIN], 'fb_windows')
flg = pd.DataFrame({'date': days, 'k_up': UPK, 'k_dn': DNK, 's_valid': validS, 's_up': UPS, 's_dn': DNS})
for b in ENDS:
    for t, p in (('코스피', 'k'), ('삼성전자', 's')): flg[f'{p}_up_{hm(b)}'] = TGT[t]['fresh'][b][0]; flg[f'{p}_dn_{hm(b)}'] = TGT[t]['fresh'][b][1]; flg[f'{p}_ret_{hm(b)}'] = TGT[t]['rb'][b]
flg['k_ro'] = TGT['코스피']['ro']; flg['s_ro'] = TGT['삼성전자']['ro']; flg.to_csv(f'{A.out}/fb_days.csv', index=False)
rm = [dict(date=d, m=hm(Z0 + j), tot=REC[d]['tot'][j], five=REC[d]['five'][j]) for d in sorted(TK) for j in range(Z1 - Z0) if not np.isnan(REC[d]['tot'][j])]; save(rm, 'fb_resid_min')
vc = pd.Series([f"{r['when']}·{r['verdict']}" for r in ROWS]).value_counts().to_dict()
SUM = dict(id='S-1224/6', made=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M KST'), until=TODAY, n_windows=len(WIN), n_distinct=len(KEYS), n_rows=len(ROWS), n_recent_rows=len(RROWS), n_shift=len(SHIFT), n_perm=NP,
           counts=dict(k_up=int(UPK.sum()), k_dn=int(DNK.sum()), k_norm=int((validK & ~UPK & ~DNK).sum()), s_up=int(UPS.sum()), s_dn=int(DNS.sum()), s_norm=int((validS & ~UPS & ~DNS).sum())), verdicts=vc, n_found=sum(r['found'] == '예' for r in ROWS),
           real_days={me[0]: [days[i] for i in np.flatnonzero(~np.isnan(RV[me[0]]).all(0))] for me in MEAS}, notes=NOTE, sec=round(time.time() - T0, 1), versions=dict(python=sys.version.split()[0], pandas=pd.__version__, numpy=np.__version__))
json.dump(SUM, open(f'{A.out}/fb_summary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in SUM.items() if k != 'real_days'}, ensure_ascii=False, indent=1))

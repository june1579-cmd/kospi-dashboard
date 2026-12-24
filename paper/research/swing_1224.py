#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S-1224 — 코스피(KODEX 200)·삼성전자 장중 3% 다리가 난 날에 공통으로 나타난 수급 패턴 (2026-12-24 사용자 요청).

읽기만 한다(주문·한국투자·KRX·비밀값 없음, 장부·설정·웹판을 바꾸지 않음). 기준은 paper/research/backlog.json S-1224 의 pre 에 결과 보기 전에 적어 둔 그대로.

  python paper/research/swing_1224.py --rbars _rbars --vp _vp --deriv _deriv --sp _sp --flow _flow --main . --out /tmp/research

층
  A 1년 · 일 단위 창   : 전날 막판·전날 저녁·장전·장 초반·일별 투자자 — 날마다 예/아니오 하나
  B 1년 · 다리 기준 창 : 다리 시작 전 5·10·30·60분, 시작~도달, 도달 뒤 10·30분 — 같은 시각의 평소 날과 견줌
  C 최근 분 단위 투자자: intraday-flow(선물 투자자 5초 11/26~, 현물 투자자·프로그램 분 기록 12월~) — 횟수만
  D 조합(탐색용)       : 장 시작 전에 알 수 있는 뚜렷한 패턴 둘씩
"""
import argparse, glob, json, math, os, sys, time
from itertools import combinations
import numpy as np, pandas as pd

TH = 0.03
M0, M1, AUC = 540, 919, 930          # 정규장 09:00~15:19(380분) · 15:30 종가 동시호가
FM0, FM1, FAUC = 525, 934, 945       # 선물 08:45~15:34 · 15:45
NM0, NM1 = 1080, 1207                # 야간선물 18:00~20:07
XM0, XM1 = 480, 529                  # 넥스트레이드 프리마켓 08:00~08:49
NK = M1 - M0 + 1
np.seterr(all='ignore')

ap = argparse.ArgumentParser()
for a_ in ('rbars', 'vp', 'deriv', 'sp', 'main', 'out'): ap.add_argument('--' + a_, required=True)
ap.add_argument('--flow', default='')
ap.add_argument('--until', default='')          # 이 날짜 앞까지만(기본: 실행한 날 앞까지 — 장중인 오늘은 뺌)
A = ap.parse_args()
os.makedirs(A.out, exist_ok=True)
T0 = time.time()
TODAY = A.until or pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d')
NOTE = []                                         # 자료 메모(빠진 것·대신 쓴 것)


def hm(m): return f"{int(m)//60:02d}:{int(m)%60:02d}"


def load_bars(pat, code=None):
    fs = sorted(glob.glob(pat))
    if not fs: return pd.DataFrame(columns=['date', 'code', 'time', 'o', 'h', 'l', 'c', 'v', 'm'])
    df = pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in fs], ignore_index=True)
    if code is not None: df = df[df.code == code]
    df = df[df.date < TODAY].drop_duplicates(['date', 'code', 'time'], keep='last').copy()
    df['m'] = df.time.str[:2].astype(int) * 60 + df.time.str[2:4].astype(int)
    return df


def grid(df, days, m0, m1):
    ix = {d: i for i, d in enumerate(days)}
    G = {k: np.full((len(days), m1 - m0 + 1), np.nan) for k in 'ohlcv'}
    s = df[(df.m >= m0) & (df.m <= m1) & df.date.isin(ix)]
    r = s.date.map(ix).to_numpy(); c = (s.m - m0).to_numpy()
    for k in 'ohlcv': G[k][r, c] = s[k].to_numpy(float)
    return G


def at(df, days, m):
    s = df[df.m == m].drop_duplicates('date', keep='last').set_index('date')
    return s.c.reindex(days).to_numpy(float), s.v.reindex(days).to_numpy(float)


def last_valid(G, a=0, b=None):
    c = G['c'][:, a:(None if b is None else b + 1)]
    ok = ~np.isnan(c); j = c.shape[1] - 1 - np.argmax(ok[:, ::-1], 1)
    v = c[np.arange(len(c)), j].copy(); v[~ok.any(1)] = np.nan
    return v


def first_open(G, a=0, b=None):
    o = G['o'][:, a:(None if b is None else b + 1)]
    ok = ~np.isnan(o); j = np.argmax(ok, 1)
    v = o[np.arange(len(o)), j].copy(); v[~ok.any(1)] = np.nan
    return v


def W(G, a, b, need=0.6):
    """열 a..b(포함) 창을 날짜별로: (등락, 거래량, 거래량 방향). 분이 need 비율보다 적게 있으면 빈값."""
    Dn, n = G['c'].shape
    nanv = np.full(Dn, np.nan)
    if a < 0 or b >= n or a > b: return nanv, nanv.copy(), nanv.copy()
    o, c, v = G['o'][:, a:b + 1], G['c'][:, a:b + 1], G['v'][:, a:b + 1]
    ok = ~np.isnan(c); good = ok.sum(1) >= max(1, math.ceil(need * (b - a + 1)))
    rr = np.arange(Dn); f = np.argmax(ok, 1); l = (b - a) - np.argmax(ok[:, ::-1], 1)
    ret = c[rr, l] / o[rr, f] - 1
    vol = np.nansum(v, 1)
    up = np.nansum(np.where(c > o, v, 0.0), 1); dn = np.nansum(np.where(c < o, v, 0.0), 1)
    bal = (up - dn) / vol
    return np.where(good, ret, np.nan), np.where(good, vol, np.nan), np.where(good & (vol > 0), bal, np.nan)


def rel(vol, n=20, minp=10):
    s = pd.Series(np.asarray(vol, float))
    med = s.rolling(n, min_periods=minp).median().shift(1)
    r = np.array(s / med, dtype=float); r[~np.isfinite(r)] = np.nan
    return r


def lch(n, k): return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def fisher(a, b, c, d):
    n1, n2, k = a + b, c + d, a + c; N = n1 + n2
    if n1 == 0 or n2 == 0: return None
    lp = lambda x: lch(n1, x) + lch(n2, k - x) - lch(N, k)
    p0 = lp(a)
    return min(1.0, sum(math.exp(lp(x)) for x in range(max(0, k - n2), min(k, n1) + 1) if lp(x) <= p0 + 1e-9))


def binom2(k, n, p):
    if n == 0 or p is None: return None
    if p <= 0: return 1.0 if k == 0 else 0.0
    if p >= 1: return 1.0 if k == n else 0.0
    lp = lambda x: lch(n, x) + x * math.log(p) + (n - x) * math.log(1 - p)
    p0 = lp(k)
    return min(1.0, sum(math.exp(lp(x)) for x in range(n + 1) if lp(x) <= p0 + 1e-9))


def bh(ps):
    idx = [i for i, p in enumerate(ps) if p is not None]; m = len(idx); q = [None] * len(ps)
    prev = 1.0
    for rank, i in sorted(((r + 1, i) for r, i in enumerate(sorted(idx, key=lambda j: ps[j]))), reverse=True):
        prev = min(prev, ps[i] * m / rank); q[i] = prev
    return q


def div(a, b): return (a / b) if b else None


# ───────────────────────── 자료 읽기 ─────────────────────────
etf = load_bars(f'{A.rbars}/bars/etf/*.csv.gz')
fut = load_bars(f'{A.rbars}/bars/fut/*.csv.gz')
n20 = load_bars(f'{A.rbars}/bars/n20/*.csv.gz')
futn = load_bars(f'{A.rbars}/bars/futn/*.csv.gz')
nxp = load_bars(f'{A.rbars}/bars/nxp/*.csv.gz')
stk = load_bars(f'{A.vp}/bars/stk/*.csv.gz', '005930')
cnt = etf[(etf.m >= M0) & (etf.m <= M1)].groupby('date').size()
days = sorted(cnt[cnt >= 60].index)
D = len(days); DI = {d: i for i, d in enumerate(days)}
KG = grid(etf, days, M0, M1); SG = grid(stk, days, M0, M1); FG = grid(fut, days, FM0, FM1)
NG = grid(n20, days, NM0, NM1); XG = grid(nxp[nxp.code == '005930'], days, XM0, XM1)
kA, kAv = at(etf, days, AUC); sA, sAv = at(stk, days, AUC); fA, fAv = at(fut, days, FAUC)
validK = (~np.isnan(KG['c'])).sum(1) >= 60
validS = (~np.isnan(SG['c'])).sum(1) >= 60
NOTE.append(f"거래일 {D}일({days[0]}~{days[-1]}) · KODEX 200 {int(validK.sum())}일 · 삼성전자 {int(validS.sum())}일({days[int(np.argmax(validS))]}~)")
NOTE.append(f"15:30 종가 봉이 없는 날: KODEX 200 {int((validK & np.isnan(kA)).sum())}일 · 삼성전자 {int((validS & np.isnan(sA)).sum())}일 — 그날 다리는 09:00~15:19 로만 셈")


def rd(path, **kw):
    try: return pd.read_csv(path, encoding='utf-8-sig', **kw)
    except Exception as e:
        NOTE.append(f"읽지 못함: {os.path.basename(path)} ({type(e).__name__})"); return None


def daily(path, cols):
    df = rd(path)
    if df is None: return {c: np.full(D, np.nan) for c in cols}
    df = df.drop_duplicates('date', keep='last').set_index('date')
    return {c: pd.to_numeric(df[c], errors='coerce').reindex(days).to_numpy(float) if c in df else np.full(D, np.nan) for c in cols}


invK = daily(f'{A.vp}/daily/inv_kospi.csv', ['frg', 'ins', 'ind'])
invF = daily(f'{A.vp}/daily/inv_fut.csv', ['frg', 'ins', 'ind'])
invS = daily(f'{A.vp}/daily/inv_005930.csv', ['frg', 'ins', 'ind'])

prog = {k: np.full(D, np.nan) for k in ('전체', '차익', '비차익')}
pg = rd(f'{A.deriv}/deriv/data/program_daily.csv.gz')
if pg is not None:
    pg['v'] = pd.to_numeric(pg['NETBID_TRDVAL'].astype(str).str.replace(',', ''), errors='coerce')
    for k in prog:
        s = pg[pg['ITM_TP_NM'] == k].drop_duplicates('날짜', keep='last').set_index('날짜').v
        prog[k] = s.reindex(days).to_numpy(float)

SPC = ['n_fund', 'n_scrt', 'n_ivtr', 'n_pe', 'p_netv', 's_rt', 'l_bal']
sp = {c: np.full(D, np.nan) for c in SPC}
try:
    base = pd.read_csv(f'{A.sp}/s/005930.csv', dtype={'date': str})
    parts = [base]
    for f in sorted(glob.glob(f'{A.sp}/d/*.csv')):
        d_ = pd.read_csv(f, dtype={'code': str, 'date': str})
        d_ = d_[d_.code == '005930']
        if len(d_): parts.append(d_.drop(columns=['code']))
    spd = pd.concat(parts, ignore_index=True).drop_duplicates('date', keep='last')
    spd['date'] = spd.date.str[:4] + '-' + spd.date.str[4:6] + '-' + spd.date.str[6:8]
    spd = spd.set_index('date')
    for c in SPC: sp[c] = pd.to_numeric(spd[c], errors='coerce').reindex(days).to_numpy(float)
    NOTE.append(f"삼성전자 일별 수급(12구분·공매도·대차·프로그램): {int((~np.isnan(sp['n_fund'])).sum())}일")
except Exception as e:
    NOTE.append(f"삼성전자 일별 수급(stockpat) 읽지 못함: {type(e).__name__}")

AM = f'{A.main}/data/after_market'
ixd = rd(f'{AM}/index_daily.csv')
k2o = k2c = np.full(D, np.nan)
if ixd is not None:
    k2 = ixd[ixd['index'] == 'KPI200'].drop_duplicates('date', keep='last').set_index('date')
    k2o = pd.to_numeric(k2['open'], errors='coerce').reindex(days).to_numpy(float); k2c = pd.to_numeric(k2['close'], errors='coerce').reindex(days).to_numpy(float)
ses = rd(f'{AM}/nxt_daily_sessions.csv'); nxi = rd(f'{AM}/nxt_investor_daily.csv')
sesd = {c: (pd.to_numeric(ses.drop_duplicates('date', keep='last').set_index('date')[c], errors='coerce').reindex(days).to_numpy(float) if ses is not None else np.full(D, np.nan)) for c in ('preAccTrval', 'aftAccTrval')}
nxid = {}
for nm, c in (('frg', 'frgn'), ('ins', 'inst'), ('ind', 'ind')):
    if nxi is not None:
        t = nxi.drop_duplicates('date', keep='last').set_index('date')
        nxid[nm] = (pd.to_numeric(t[f'{c}ValBid'], errors='coerce') - pd.to_numeric(t[f'{c}ValAsk'], errors='coerce')).reindex(days).to_numpy(float)
    else: nxid[nm] = np.full(D, np.nan)
eod = [pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(f'{AM}/nxt_stock_eod/*.csv.gz'))]
eod = pd.concat(eod, ignore_index=True) if eod else pd.DataFrame(columns=['date', 'code', 'base_prc', 'last_prc', 'volume'])
eod = eod.drop_duplicates(['date', 'code'], keep='last')
e5 = eod[eod.code == '005930'].set_index('date')
eLast = pd.to_numeric(e5.last_prc, errors='coerce').reindex(days).to_numpy(float); eVol = pd.to_numeric(e5.volume, errors='coerce').reindex(days).to_numpy(float)
kc = [pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(f'{AM}/krx_close/*.csv.gz'))]
kc = pd.concat(kc, ignore_index=True) if kc else pd.DataFrame(columns=['date', 'code', 'close'])
kc5 = kc[kc.code == '005930'].drop_duplicates('date', keep='last').set_index('date').close.reindex(days).to_numpy(float)
eBase = pd.to_numeric(e5.base_prc, errors='coerce').reindex(days).to_numpy(float)
nBase = np.full(D, np.nan); nBase[:-1] = eBase[1:]              # 다음 거래일의 넥스트레이드 기준가 = 그날 KRX 정규장 종가
# 삼성전자 KRX 정규장 종가: 15:30 봉 → 없으면 다음 날 넥스트레이드 기준가 → 그것도 없으면 KRX 종가 파일(이 파일은 2026-11 에 봉·기준가와 다른 날이 있어 맨 뒤)
sClose = np.where(~np.isnan(sA), sA, np.where(~np.isnan(nBase), nBase, kc5))
NOTE.append(f"삼성전자 종가: 15:30 봉 {int((~np.isnan(sA) & validS).sum())}일 · 다음 날 넥스트레이드 기준가로 채운 날 {int((np.isnan(sA) & ~np.isnan(nBase) & validS).sum())}일 · KRX 종가 파일로 채운 날 {int((np.isnan(sA) & np.isnan(nBase) & ~np.isnan(kc5) & validS).sum())}일 · 없는 날 {int((np.isnan(sClose) & validS).sum())}일")
both_ = ~np.isnan(sA) & ~np.isnan(nBase)
if both_.any(): NOTE.append(f"15:30 봉과 다음 날 넥스트레이드 기준가가 다른 날 {int((sA[both_] != nBase[both_]).sum())}/{int(both_.sum())}일")
both_ = ~np.isnan(sA) & ~np.isnan(kc5)
if both_.any(): NOTE.append(f"15:30 봉과 KRX 종가 파일이 다른 날 {int((sA[both_] != kc5[both_]).sum())}/{int(both_.sum())}일")
kLast = last_valid(KG); sLast = last_valid(SG)
kClose = np.where(~np.isnan(kA), kA, kLast)                     # 설명용(다리 뒤 종가 견주기) — 15:30 봉이 없으면 15:19 값
fLast = last_valid(FG)
fnx = futn[futn.m == FAUC].drop_duplicates('date', keep='last').set_index('date').c.reindex(days).to_numpy(float)
fClose = np.where(~np.isnan(fA), fA, fLast)
fBaseNext = np.where(~np.isnan(fnx), fnx, fClose)                # 다음 거래(그날 저녁 야간·다음 날 주간)의 기준 값 — 만기일은 다음 분기물 15:45


def sh(x, k=1):
    x = np.asarray(x, float); out = np.full(len(x), np.nan)
    if k > 0: out[k:] = x[:-k]
    else: out[:] = x
    return out


# ───────────────────────── 3% 다리 찾기 ─────────────────────────
def find_legs(G, aP, valid):
    Dn, n = G['c'].shape; ev = []
    for i in range(Dn):
        if not valid[i]: continue
        o, h, l, c = G['o'][i], G['h'][i], G['l'][i], G['c'][i]
        seq = [(int(j), o[j], h[j], l[j]) for j in np.flatnonzero(~np.isnan(c))]
        if not np.isnan(aP[i]): seq.append((n, aP[i], aP[i], aP[i]))
        rmin = rmax = None; jmin = jmax = None; up = dn = None
        for j, oo, hh, ll in seq:
            lo, jlo = (oo, j) if (rmin is None or oo < rmin) else (rmin, jmin)
            hi, jhi = (oo, j) if (rmax is None or oo > rmax) else (rmax, jmax)
            if up is None and hh / lo - 1 >= TH - 1e-9: up = (jlo, j, lo)
            if dn is None and ll / hi - 1 <= -TH + 1e-9: dn = (jhi, j, hi)
            if rmin is None or ll < rmin: rmin, jmin = ll, j
            if rmax is None or hh > rmax: rmax, jmax = hh, j
        for d, leg in (('up', up), ('dn', dn)):
            if leg is None: continue
            s, r, p0 = leg
            ext = None                                          # 다리가 이어진 끝(시작 값이 깨지기 전까지의 가장 먼 값)
            for j, oo, hh, ll in seq:
                if j < r: continue
                if d == 'up':
                    if j > r and ll < p0: break
                    ext = hh if ext is None else max(ext, hh)
                else:
                    if j > r and hh > p0: break
                    ext = ll if ext is None else min(ext, ll)
            ev.append(dict(i=i, date=days[i], dir=d, s=s, r=r, p0=float(p0), ms=(M0 + s if s < n else AUC), mr=(M0 + r if r < n else AUC), size=float(ext / p0 - 1)))
    return ev


legsK = find_legs(KG, kA, validK); legsS = find_legs(SG, sA, validS)


def flags(legs):
    up = np.zeros(D, bool); dn = np.zeros(D, bool)
    for e in legs: (up if e['dir'] == 'up' else dn)[e['i']] = True
    return up, dn


UPK, DNK = flags(legsK); UPS, DNS = flags(legsS)

# ───────────────────────── A. 일 단위 패턴 ─────────────────────────
PAT = []
SINK = [PAT]                                      # add() 가 적는 묶음(덧붙임 3 에서 '전날 14:30~15:35 창' 묶음으로 잠깐 바꿈)


def add(key, when, kind, src, name, arr, pre=True, mech=False):
    SINK[0].append(dict(key=key, when=when, kind=kind, src=src, name=name, arr=np.asarray(arr, float), pre=pre, mech=mech))


def B(cond, *vals):
    ok = np.ones(D, bool)
    for v in vals: ok &= ~np.isnan(np.asarray(v, float))
    return np.where(ok, np.asarray(cond, bool).astype(float), np.nan)


def pc(x): return f"{x * 100:g}%"


def add_price(tag, when, src, ret, th, pre=True, lead='', k=0):
    ret = sh(ret, k)
    add(tag + '.up', when, '가격', src, f'{lead}올랐다(0% 초과)', B(ret > 0, ret), pre)
    add(tag + '.dn', when, '가격', src, f'{lead}내렸다(0% 미만)', B(ret < 0, ret), pre)
    for t in th:
        add(f'{tag}.up{t}', when, '가격', src, f'{lead}+{pc(t)} 이상 올랐다', B(ret >= t, ret), pre)
        add(f'{tag}.dn{t}', when, '가격', src, f'{lead}−{pc(t)} 이하로 내렸다', B(ret <= -t, ret), pre)


def add_vol(tag, when, src, vol, pre=True, k=0, lv=(1.5, 2.0), lo=0.7, word='거래량'):
    rv = sh(rel(vol), k)
    for x in lv: add(f'{tag}.v{x}', when, '거래량', src, f'{word}이 평소의 {x:g}배 이상', B(rv >= x, rv), pre)
    add(f'{tag}.vlo', when, '거래량', src, f'{word}이 평소의 {lo:g}배 이하(한산)', B(rv <= lo, rv), pre)


def add_bal(tag, when, src, bal, pre=True, k=0):
    bal = sh(bal, k)
    add(tag + '.bp', when, '거래량 방향', src, '오른 분에 실린 거래량이 20%p 이상 더 많음', B(bal >= 0.2, bal), pre)
    add(tag + '.bm', when, '거래량 방향', src, '내린 분에 실린 거래량이 20%p 이상 더 많음', B(bal <= -0.2, bal), pre)


def add_win(tag, when, src, G, a, b, th, pre=True, k=0):
    r, v, bl = W(G, a, b)
    add_price(tag, when, src, r, th, pre, k=k); add_vol(tag, when, src, v, pre, k=k); add_bal(tag, when, src, bl, pre, k=k)
    return r, v, bl


KL, FL, SL = 'KODEX 200', '코스피200 선물', '삼성전자'
# 전날 막판
w = '전날 14:30~15:19'
rk, _, _ = add_win('p1.K', w, KL, KG, 330, 379, (0.003, 0.007), k=1)
rf, _, _ = add_win('p1.F', w, FL, FG, 345, 394, (0.003, 0.007), k=1)
add_win('p1.S', w, SL, SG, 330, 379, (0.005, 0.01), k=1)
bs = sh(rf - rk)
add('p1.bas+', w, '선물·현물 차이', '선물 − KODEX 200', '선물이 현물보다 0.1%p 이상 강했다', B(bs >= 0.001, bs))
add('p1.bas-', w, '선물·현물 차이', '선물 − KODEX 200', '선물이 현물보다 0.1%p 이상 약했다', B(bs <= -0.001, bs))
w = '전날 15:00~15:19'
add_win('p2.K', w, KL, KG, 360, 379, (0.002, 0.005), k=1)
add_win('p2.S', w, SL, SG, 360, 379, (0.003, 0.007), k=1)
w = '전날 15:20~15:34(선물)'
add_win('p3.F', w, FL, FG, 395, 409, (0.002, 0.005), k=1)
w = '전날 15:30 종가 동시호가'
for tag, lab, aP, aV, lastc, t in (('p4.K', KL, kA, kAv, kLast, 0.002), ('p4.S', SL, sA, sAv, sLast, 0.003)):
    mv = sh(aP / lastc - 1)
    add(tag + '.up', w, '가격', lab, f'15:19 값보다 +{pc(t)} 이상 높게 끝났다', B(mv >= t, mv))
    add(tag + '.dn', w, '가격', lab, f'15:19 값보다 −{pc(t)} 이하로 낮게 끝났다', B(mv <= -t, mv))
    add_vol(tag, w, lab, aV, k=1, word='종가 동시호가 거래량')
mv = sh(fA / last_valid(FG, 0, 409) - 1)
add('p4.F.up', '전날 15:45 선물 종가', '가격', FL, '15:34 값보다 +0.2% 이상 높게 끝났다', B(mv >= 0.002, mv))
add('p4.F.dn', '전날 15:45 선물 종가', '가격', FL, '15:34 값보다 −0.2% 이하로 낮게 끝났다', B(mv <= -0.002, mv))

# 전날 하루
w = '전날 하루'
for tag, lab, up, dn, valid in (('pd.K', KL, UPK, DNK, validK), ('pd.S', SL, UPS, DNS, validS)):
    u = sh(np.where(valid, up.astype(float), np.nan)); d_ = sh(np.where(valid, dn.astype(float), np.nan))
    add(tag + '.legup', w, '가격', lab, '전날에도 3% 상승 다리가 있었다', u)
    add(tag + '.legdn', w, '가격', lab, '전날에도 3% 하락 다리가 있었다', d_)
    add(tag + '.legno', w, '가격', lab, '전날은 3% 다리가 없었다(조용한 날)', B((u == 0) & (d_ == 0), u, d_))
    add(tag + '.legboth', w, '가격', lab, '전날 3% 상승·하락 다리가 둘 다 있었다', B((u == 1) & (d_ == 1), u, d_))
dK = k2c / sh(k2c) - 1; dS = sClose / sh(sClose) - 1
add_price('pd.Kret', w, '코스피200 지수', dK, (0.01, 0.02), k=1, lead='종가가 ')
add_price('pd.Sret', w, SL, dS, (0.015, 0.03), k=1, lead='종가가 ')
r5K = sh(k2c) / sh(k2c, 6) - 1; r5S = sh(sClose) / sh(sClose, 6) - 1
add('pd.K5+', '직전 5거래일', '가격', '코스피200 지수', '5일 동안 +3% 이상 올라 있었다', B(r5K >= 0.03, r5K))
add('pd.K5-', '직전 5거래일', '가격', '코스피200 지수', '5일 동안 −3% 이하로 내려 있었다', B(r5K <= -0.03, r5K))
add('pd.S5+', '직전 5거래일', '가격', SL, '5일 동안 +5% 이상 올라 있었다', B(r5S >= 0.05, r5S))
add('pd.S5-', '직전 5거래일', '가격', SL, '5일 동안 −5% 이하로 내려 있었다', B(r5S <= -0.05, r5S))
for tag, lab, G, aP, aV, cl in (('pd.K', KL, KG, kA, kAv, kClose), ('pd.S', SL, SG, sA, sAv, sClose)):
    dv = np.nansum(G['v'], 1) + np.nan_to_num(aV); dv[np.isnan(G['c']).all(1)] = np.nan
    rv = sh(rel(dv))
    add(tag + '.dv13', w, '거래량', lab, '하루 거래량이 평소의 1.3배 이상', B(rv >= 1.3, rv))
    add(tag + '.dv15', w, '거래량', lab, '하루 거래량이 평소의 1.5배 이상', B(rv >= 1.5, rv))
    add(tag + '.dv08', w, '거래량', lab, '하루 거래량이 평소의 0.8배 이하(한산)', B(rv <= 0.8, rv))
    hi = np.fmax(np.nanmax(G['h'], 1), aP); lo = np.fmin(np.nanmin(G['l'], 1), aP)
    loc = sh((cl - lo) / (hi - lo))
    add(tag + '.loc8', w, '가격', lab, '그날 고가 근처(범위의 위 20%)에서 끝났다', B(loc >= 0.8, loc))
    add(tag + '.loc2', w, '가격', lab, '그날 저가 근처(범위의 아래 20%)에서 끝났다', B(loc <= 0.2, loc))

# 전날 저녁
w = '전날 저녁 야간선물 18:00~20:00'
n2000 = last_valid(NG, 0, 120)
lvN = sh(n2000 / fBaseNext - 1)
add_price('ev.N', w, '야간선물', lvN, (0.003, 0.007), lead='주간 종가보다 ')
rN, vN, bN = W(NG, 0, 120)
add_vol('ev.N', w, '야간선물', vN, k=1); add_bal('ev.N', w, '야간선물', bN, k=1)
rN2, _, _ = W(NG, 90, 120); rN2 = sh(rN2)
add('ev.N.l30+', '전날 저녁 야간선물 19:30~20:00', '가격', '야간선물', '마지막 30분에 +0.2% 이상 올랐다', B(rN2 >= 0.002, rN2))
add('ev.N.l30-', '전날 저녁 야간선물 19:30~20:00', '가격', '야간선물', '마지막 30분에 −0.2% 이하로 내렸다', B(rN2 <= -0.002, rN2))
w = '전날 저녁 넥스트레이드 20:00 마감'
lvE = sh(eLast / sClose - 1)
add_price('ev.S', w, '삼성전자(넥스트레이드 20:05 값)', lvE, (0.003, 0.007), lead='정규장 종가보다 ')
sDayV = np.nansum(SG['v'], 1) + np.nan_to_num(sAv); sDayV[np.isnan(SG['c']).all(1)] = np.nan
shr = sh(rel(eVol / sDayV))
add('ev.S.shr13', w, '거래량', '삼성전자', '넥스트레이드 거래량 ÷ 정규장 거래량이 평소의 1.3배 이상', B(shr >= 1.3, shr))
aft = sh(rel(sesd['aftAccTrval']))
add('ev.aft13', '전날 저녁 넥스트레이드 애프터마켓(15:30~20:00)', '거래량', '넥스트레이드 전체', '애프터마켓 거래대금이 평소의 1.3배 이상', B(aft >= 1.3, aft))
add('ev.aft15', '전날 저녁 넥스트레이드 애프터마켓(15:30~20:00)', '거래량', '넥스트레이드 전체', '애프터마켓 거래대금이 평소의 1.5배 이상', B(aft >= 1.5, aft))
add('ev.aft08', '전날 저녁 넥스트레이드 애프터마켓(15:30~20:00)', '거래량', '넥스트레이드 전체', '애프터마켓 거래대금이 평소의 0.8배 이하(한산)', B(aft <= 0.8, aft))

# 장전
sPrev = sh(sClose)
w1, w2 = '당일 08:00~08:09(넥스트레이드 프리마켓)', '당일 08:10~08:49(넥스트레이드 프리마켓)'
lv09 = last_valid(XG, 0, 9) / sPrev - 1; lv49 = last_valid(XG, 0, 49) / sPrev - 1
add_price('am1.S', w1, SL, lv09, (0.005, 0.01, 0.02), lead='전날 정규장 종가보다 ')
_, v1, b1 = W(XG, 0, 9); add_vol('am1.S', w1, SL, v1); add_bal('am1.S', w1, SL, b1)
r2, v2, b2 = W(XG, 10, 49)
add_price('am2.S', w2, SL, r2, (0.003, 0.007), lead='이 40분 동안 ')
add_vol('am2.S', w2, SL, v2); add_bal('am2.S', w2, SL, b2)
for t in (0.01, 0.02):
    add(f'am2.S.lv+{t}', w2, '가격', SL, f'08:49 값이 전날 정규장 종가보다 +{pc(t)} 이상', B(lv49 >= t, lv49))
    add(f'am2.S.lv-{t}', w2, '가격', SL, f'08:49 값이 전날 정규장 종가보다 −{pc(t)} 이하', B(lv49 <= -t, lv49))
# 대형주 30종목 묶음(코스피 대용) — 기준 값은 넥스트레이드 그날 기준가(= 전날 KRX 종가)
bp = eod.pivot(index='date', columns='code', values='base_prc') if len(eod) else pd.DataFrame()
L09, L49, TV1, TV2 = [], [], [], []
for code, g in nxp.groupby('code'):
    if code not in bp.columns: continue
    Gc = grid(g, days, XM0, XM1); b_ = pd.to_numeric(bp[code], errors='coerce').reindex(days).to_numpy(float)
    L09.append(last_valid(Gc, 0, 9) / b_ - 1); L49.append(last_valid(Gc, 0, 49) / b_ - 1)
    tv = Gc['c'] * Gc['v']; t1 = np.nansum(tv[:, :10], 1); t2 = np.nansum(tv[:, 10:], 1)
    t1[np.isnan(Gc['c'][:, :10]).all(1)] = np.nan; t2[np.isnan(Gc['c'][:, 10:]).all(1)] = np.nan
    TV1.append(t1); TV2.append(t2)
BL = '넥스트레이드 대형주 30종목 묶음'
if L09:
    L09, L49, TV1, TV2 = (np.array(x) for x in (L09, L49, TV1, TV2))
    nb09 = (~np.isnan(L09)).sum(0); nb49 = (~np.isnan(L49)).sum(0)
    bk09 = np.where(nb09 >= 15, np.nanmean(L09, 0), np.nan); bk49 = np.where(nb49 >= 15, np.nanmean(L49, 0), np.nan)
    add_price('am1.B', w1, BL, bk09, (0.005, 0.01), lead='전날 종가보다 평균 ')
    add_price('am2.B', w2, BL, bk49, (0.005, 0.01, 0.02), lead='08:49 값이 전날 종가보다 평균 ')
    tv1 = np.where(nb09 >= 15, np.nansum(TV1, 0), np.nan); tv2 = np.where(nb49 >= 15, np.nansum(TV2, 0), np.nan)
    add_vol('am1.B', w1, BL, tv1, word='거래대금'); add_vol('am2.B', w2, BL, tv2, word='거래대금')
    br = np.where(nb49 >= 15, np.nansum(L49 > 0, 0) / np.maximum(nb49, 1), np.nan)
    add('am2.B.br8', w2, '가격', BL, '30종목 중 80% 이상이 전날 종가 위', B(br >= 0.8, br))
    add('am2.B.br2', w2, '가격', BL, '30종목 중 20% 이하만 전날 종가 위', B(br <= 0.2, br))
    NOTE.append(f"프리마켓 묶음: {L09.shape[0]}종목 · 값이 있는 날 {int((~np.isnan(bk49)).sum())}일")
pre_ = rel(sesd['preAccTrval'])
add('am.pre13', '당일 08:00~08:50(넥스트레이드 프리마켓 전체)', '거래량', '넥스트레이드 전체', '프리마켓 거래대금이 평소의 1.3배 이상', B(pre_ >= 1.3, pre_))
add('am.pre15', '당일 08:00~08:50(넥스트레이드 프리마켓 전체)', '거래량', '넥스트레이드 전체', '프리마켓 거래대금이 평소의 1.5배 이상', B(pre_ >= 1.5, pre_))
add('am.pre08', '당일 08:00~08:50(넥스트레이드 프리마켓 전체)', '거래량', '넥스트레이드 전체', '프리마켓 거래대금이 평소의 0.8배 이하(한산)', B(pre_ <= 0.8, pre_))
w = '당일 08:45~08:59(선물)'
lvF = last_valid(FG, 0, 14) / sh(fBaseNext) - 1
add_price('am3.F', w, FL, lvF, (0.005, 0.01), lead='08:59 값이 전날 종가보다 ')
_, vF, bF = W(FG, 0, 14); add_vol('am3.F', w, FL, vF); add_bal('am3.F', w, FL, bF)

# 장 초반
w = '당일 09:00~09:09'
gapK = k2o / sh(k2c) - 1; gapS = first_open(SG) / sPrev - 1
add_price('op.Kgap', '당일 시가(갭)', '코스피200 지수', gapK, (0.005, 0.01, 0.02), pre=False, lead='시가가 전날 종가보다 ')
add_price('op.Sgap', '당일 시가(갭)', SL, gapS, (0.005, 0.01, 0.02), pre=False, lead='시가가 전날 종가보다 ')
rk, _, _ = add_win('op.K', w, KL, KG, 0, 9, (0.003, 0.007), pre=False)
add_win('op.S', w, SL, SG, 0, 9, (0.005, 0.01), pre=False)
rf, vf, _ = W(FG, 15, 24); add_vol('op.F', w, FL, vf, pre=False)
bs = rf - rk
add('op.bas+', w, '선물·현물 차이', '선물 − KODEX 200', '선물이 현물보다 0.1%p 이상 강했다', B(bs >= 0.001, bs), False)
add('op.bas-', w, '선물·현물 차이', '선물 − KODEX 200', '선물이 현물보다 0.1%p 이상 약했다', B(bs <= -0.001, bs), False)


# 투자자(일별)
def streak(x, pos=True):
    out = np.zeros(len(x)); c = 0
    for i, v in enumerate(x):
        c = c + 1 if (not np.isnan(v) and ((v > 0) if pos else (v < 0))) else 0
        out[i] = c
    return out


def add_inv(tag, src, x, streaks=True):
    x = np.asarray(x, float)
    mag = pd.Series(np.abs(x)).rolling(20, min_periods=10).mean().shift(1).to_numpy()
    big = np.where(np.isnan(mag) | np.isnan(x), np.nan, (np.abs(x) >= 1.5 * mag).astype(float))
    for k, w_, pre in ((1, '전날 투자자(일별)', True), (0, '당일 투자자(일별)', False)):
        xs, bg = sh(x, k), sh(big, k)
        add(f'{tag}.{k}.buy', w_, '투자자', src, '순매수', B(xs > 0, xs), pre)
        add(f'{tag}.{k}.sell', w_, '투자자', src, '순매도', B(xs < 0, xs), pre)
        add(f'{tag}.{k}.bigbuy', w_, '투자자', src, '큰 순매수(평소 크기의 1.5배 이상)', B((xs > 0) & (bg == 1), xs, bg), pre)
        add(f'{tag}.{k}.bigsell', w_, '투자자', src, '큰 순매도(평소 크기의 1.5배 이상)', B((xs < 0) & (bg == 1), xs, bg), pre)
    if streaks:
        xs = sh(x)
        add(f'{tag}.st3b', '전날까지 연속', '투자자', src, '3일 이상 연속 순매수', B(sh(streak(x, True)) >= 3, xs))
        add(f'{tag}.st3s', '전날까지 연속', '투자자', src, '3일 이상 연속 순매도', B(sh(streak(x, False)) >= 3, xs))


for nm, lab in (('frg', '외국인'), ('ins', '기관'), ('ind', '개인')):
    add_inv(f'iv.K.{nm}', f'코스피 현물 {lab}', invK[nm])
    add_inv(f'iv.F.{nm}', f'코스피200 선물 {lab}', invF[nm], streaks=(nm == 'frg'))
    add_inv(f'iv.S.{nm}', f'삼성전자 {lab}', invS[nm], streaks=(nm != 'ind'))
    add_inv(f'iv.N.{nm}', f'넥스트레이드 {lab}', nxid[nm], streaks=False)
for k_, lab in (('전체', '프로그램 매매 전체'), ('차익', '프로그램 차익'), ('비차익', '프로그램 비차익')):
    add_inv(f'iv.P.{k_}', lab, prog[k_], streaks=(k_ == '전체'))
for c, lab in (('n_fund', '삼성전자 연기금'), ('n_scrt', '삼성전자 금융투자'), ('n_ivtr', '삼성전자 투신'), ('n_pe', '삼성전자 사모'), ('p_netv', '삼성전자 프로그램')):
    add_inv(f'iv.S.{c}', lab, sp[c], streaks=False)
srt = sp['s_rt']; srm = pd.Series(srt).rolling(20, min_periods=10).mean().shift(1).to_numpy(); lch_ = sp['l_bal'] - sh(sp['l_bal'])
for k, w_, pre in ((1, '전날 공매도·대차(일별)', True), (0, '당일 공매도·대차(일별)', False)):
    a_, m_, l_ = sh(srt, k), sh(srm, k), sh(lch_, k)
    add(f'ss.{k}.hi', w_, '공매도·대차', '삼성전자 공매도', '공매도 비중이 평소의 1.5배 이상', B(a_ >= 1.5 * m_, a_, m_), pre)
    add(f'ss.{k}.lo', w_, '공매도·대차', '삼성전자 공매도', '공매도 비중이 평소의 0.7배 이하', B(a_ <= 0.7 * m_, a_, m_), pre)
    add(f'ss.{k}.lu', w_, '공매도·대차', '삼성전자 대차잔고', '대차잔고가 늘었다', B(l_ > 0, l_), pre)
    add(f'ss.{k}.ld', w_, '공매도·대차', '삼성전자 대차잔고', '대차잔고가 줄었다', B(l_ < 0, l_), pre)

assert len({p['key'] for p in PAT}) == len(PAT), '패턴 이름 겹침'


def halves(valid):
    ix = np.flatnonzero(valid); h = np.zeros(D, int); h[ix[(len(ix) + 1) // 2]:] = 1
    return h, days[ix[0]], days[ix[(len(ix) + 1) // 2 - 1]], days[ix[(len(ix) + 1) // 2]], days[ix[-1]]


def ratio(pe, pn):
    if pe is None or pn is None: return None
    if pn == 0: return None if pe == 0 else float('inf')
    return pe / pn


def judge(r):
    """S-1224 pre 의 표시 기준 그대로."""
    pe = r['p_ev']
    r['common'] = None if pe is None else ('대부분' if pe >= 0.7 else '절반 이상' if pe >= 0.5 else '가끔' if pe >= 0.2 else '드묾')
    rt, r1, r2, q = r['ratio'], r['ratio_h1'], r['ratio_h2'], r['q']
    if r.get('mech'): r['verdict'] = '정의상'; return
    if r['p_no'] is None: r['verdict'] = '설명용(견줄 평소 값 없음)'; return
    if r['n_ev'] < 20: r['verdict'] = '표본 적음'; return
    if rt is None or q is None or q > 0.10 or not (rt >= 1.3 or rt <= 0.77): r['verdict'] = '평소와 비슷'; return
    more = rt >= 1.3
    ok = (r1 is not None and r2 is not None) and ((r1 >= 1.15 and r2 >= 1.15) if more else (r1 <= 0.87 and r2 <= 0.87))
    r['verdict'] = ('뚜렷(앞·뒤 모두)' if ok else '한쪽 반년만') + ('' if more else ' · 덜 나타남')


def evaluate(tname, UP, DN, valid, pats=None, layer='1년 · 일 단위 창'):
    pats = PAT if pats is None else pats
    half, *hd = halves(valid); rows = []
    NORM = valid & ~UP & ~DN
    # 덧붙임(결과를 본 뒤): '전날에도 3% 다리'가 가장 큰 공통 패턴이라, 전날이 조용했던 날과 흔들린 날로 나눠 조건이 따로도 다리 비율을 바꾸는지 봄
    pa = sh(np.where(valid, (UP | DN).astype(float), np.nan)); QT = valid & (pa == 0); VT = valid & (pa == 1)
    strat = {}
    for dname, EV, OP in (('상승', UP, DN), ('하락', DN, UP)):
        ev = EV & valid; only = ev & ~OP; oonly = OP & valid & ~EV
        strat[dname] = dict(quiet_days=int(QT.sum()), quiet_legs=int((QT & ev).sum()), shaky_days=int(VT.sum()), shaky_legs=int((VT & ev).sum()))
        out = []
        for p in pats:
            a = p['arr']; av = valid & ~np.isnan(a); hit = av & (a == 1)
            kn = lambda m: (int((m & hit).sum()), int((m & av).sum()))
            k_ev, n_ev = kn(ev); k_no, n_no = kn(NORM); k_on, n_on = kn(only); k_op, n_op = kn(oonly)
            h = [(kn(ev & (half == x)), kn(NORM & (half == x))) for x in (0, 1)]
            pe, pn = div(k_ev, n_ev), div(k_no, n_no)
            r = dict(target=tname, dir=dname, layer=layer, when=p['when'], kind=p['kind'], src=p['src'], name=p['name'], key=p['key'], pre=p['pre'], mech=p['mech'],
                     k_ev=k_ev, n_ev=n_ev, p_ev=pe, k_no=k_no, n_no=n_no, p_no=pn, ratio=ratio(pe, pn),
                     pval=fisher(k_ev, n_ev - k_ev, k_no, n_no - k_no),
                     k_ev_h1=h[0][0][0], n_ev_h1=h[0][0][1], k_no_h1=h[0][1][0], n_no_h1=h[0][1][1],
                     k_ev_h2=h[1][0][0], n_ev_h2=h[1][0][1], k_no_h2=h[1][1][0], n_no_h2=h[1][1][1],
                     n_cond=int(hit.sum()), n_avail=int(av.sum()), p_ev_cond=div(k_ev, int(hit.sum())), base_ev=div(n_ev, int(av.sum())),
                     k_only=k_on, n_only=n_on, k_opp=k_op, n_opp=n_op)
            r['ratio_h1'] = ratio(div(r['k_ev_h1'], r['n_ev_h1']), div(r['k_no_h1'], r['n_no_h1']))
            r['ratio_h2'] = ratio(div(r['k_ev_h2'], r['n_ev_h2']), div(r['k_no_h2'], r['n_no_h2']))
            po, pp = div(k_on, n_on), div(k_op, n_op); dr = ratio(po, pp); dp = fisher(k_on, n_on - k_on, k_op, n_op - k_op)
            r['dir_ratio'] = dr; r['dir_p'] = dp
            r['dir_split'] = None if (dr is None or dp is None) else ('방향 구분됨' if (dp <= 0.10 and (dr >= 1.3 or dr <= 0.77)) else '방향 구분 안 됨(변동성 신호)')
            for nm_, X in (('quiet', QT), ('shaky', VT)):
                r[f'{nm_}_n'] = int((hit & X).sum()); r[f'{nm_}_k'] = int((hit & X & ev).sum()); r[f'{nm_}_base'] = div(int((ev & X & av).sum()), int((X & av).sum()))
            lq = ratio(div(r['quiet_k'], r['quiet_n']), r['quiet_base']); lv = ratio(div(r['shaky_k'], r['shaky_n']), r['shaky_base'])
            r['lift_quiet'] = lq; r['lift_shaky'] = lv
            if '.leg' in p['key'] and p['key'].startswith('pd.'): r['apart'] = '해당 없음(전날 다리 자체)'
            elif r['quiet_n'] < 10 or r['shaky_n'] < 10 or lq is None or lv is None: r['apart'] = '표본 적음'
            elif lq >= 1.2 and lv >= 1.2: r['apart'] = '전날 흔들림과 별개로도 높임'
            elif lq <= 0.83 and lv <= 0.83: r['apart'] = '전날 흔들림과 별개로도 낮춤'
            else: r['apart'] = '전날 흔들림을 빼면 뚜렷하지 않음'
            out.append(r)
        for r, q in zip(out, bh([r['pval'] for r in out])): r['q'] = q; judge(r)
        rows += out
    return rows, dict(first=hd[0], h1_end=hd[1], h2_start=hd[2], last=hd[3], n_valid=int(valid.sum()), n_up=int((UP & valid).sum()), n_dn=int((DN & valid).sum()),
                      n_both=int((UP & DN & valid).sum()), n_norm=int(NORM.sum()), after_prev_day=strat)


ROWS = []; SUM = {}
for tname, UP, DN, valid in (('코스피(KODEX 200)', UPK, DNK, validK), ('삼성전자', UPS, DNS, validS)):
    r, s = evaluate(tname, UP, DN, valid); ROWS += r; SUM[tname] = s

# ───────────────────────── B. 다리 기준 창 ─────────────────────────
class Cache:
    def __init__(s): s.w = {}; s.r = {}
    def W(s, gid, G, a, b):
        k = (gid, a, b)
        if k not in s.w: s.w[k] = W(G, a, b, need=0.8)
        return s.w[k]
    def RV(s, gid, G, a, b):
        k = (gid, a, b)
        if k not in s.r: s.r[k] = rel(s.W(gid, G, a, b)[1])
        return s.r[k]


CC = Cache()
DAYRV = {}
for gid_, G_, aV_ in (('K', KG, kAv), ('S', SG, sAv)):
    dv_ = np.nansum(G_['v'], 1) + np.nan_to_num(aV_); dv_[np.isnan(G_['c']).all(1)] = np.nan
    DAYRV[gid_] = rel(dv_)
BURST = '거래량(그날 수준 대비 · 첫 시험 결과를 본 뒤 추가)'
BUCK = ((540, 570, '09:00~09:29'), (570, 660, '09:30~10:59'), (660, 780, '11:00~12:59'), (780, 931, '13:00~15:30'))


def anchored(tname, gid, G, legs, UP, DN, valid, close):
    half, *_ = halves(valid); NORMI = np.flatnonzero(valid & ~UP & ~DN); rows = []
    for dname, dkey, sg in (('상승', 'up', 1.0), ('하락', 'dn', -1.0)):
        acc = {}; meta = {}

        def put(key, when, kind, src, name, cond, i, mech=False, ctl=True):
            a_ = acc.setdefault(key, np.zeros((2, 4)))        # [반년][k_ev, n_ev, k_ct, n_ct]
            meta[key] = (when, kind, src, name, mech, ctl)
            if np.isscalar(cond) or np.ndim(cond) == 0:         # 설명용(견줄 평소 값 없음)
                if cond is not None and not (isinstance(cond, float) and np.isnan(cond)): a_[half[i], 0] += float(cond); a_[half[i], 1] += 1
                return
            v = cond[i]
            if not np.isnan(v): a_[half[i], 0] += v; a_[half[i], 1] += 1
            if ctl:
                c_ = cond[NORMI]; ok = ~np.isnan(c_)
                for x in (0, 1):
                    m = ok & (half[NORMI] == x); a_[x, 2] += c_[m].sum(); a_[x, 3] += m.sum()

        for e in legs:
            if e['dir'] != dkey: continue
            i, s, r = e['i'], e['s'], e['r']
            # 시작 전
            if s < NK:
                for w_ in (5, 10, 30, 60):
                    a, b = s - w_, s - 1
                    if a < 0: continue
                    wn = f'다리 시작 전 {w_}분'
                    ret, vol, bal = CC.W(gid, G, a, b); rv = CC.RV(gid, G, a, b)
                    for x in (1.5, 2.0): put(f'pre{w_}.v{x}', wn, '거래량', tname, f'거래량이 평소(같은 시각)의 {x:g}배 이상', B(rv >= x, rv), i)
                    put(f'pre{w_}.vlo', wn, '거래량', tname, '거래량이 평소(같은 시각)의 0.7배 이하(한산)', B(rv <= 0.7, rv), i)
                    put(f'pre{w_}.burst', wn, BURST, tname, '이 시간대 거래량 배수가 그날 하루 전체 배수의 1.3배 이상(여기에 몰림)', B(rv >= 1.3 * DAYRV[gid], rv, DAYRV[gid]), i)
                    put(f'pre{w_}.b+', wn, '거래량 방향', tname, '다리 방향 쪽 분에 거래량이 20%p 이상 더 실렸다', B(sg * bal >= 0.2, bal), i)
                    put(f'pre{w_}.b-', wn, '거래량 방향', tname, '다리 반대 방향 쪽 분에 거래량이 20%p 이상 더 실렸다', B(sg * bal <= -0.2, bal), i)
                    for t in (0.005, 0.01):
                        put(f'pre{w_}.rev{t}', wn, '가격', tname, f'다리 반대 방향으로 {pc(t)} 이상 움직인 뒤 시작했다', B(-sg * ret >= t, ret), i, mech=True)
                    if gid == 'K':
                        rF, vF_, _ = CC.W('F', FG, a + 15, b + 15); rvF = CC.RV('F', FG, a + 15, b + 15); bs_ = rF - ret
                        put(f'pre{w_}.Fv1.5', wn, '거래량', FL, '선물 거래량이 평소(같은 시각)의 1.5배 이상', B(rvF >= 1.5, rvF), i)
                        put(f'pre{w_}.bas+', wn, '선물·현물 차이', '선물 − KODEX 200', '선물이 다리 방향으로 현물보다 0.05%p 이상 앞섰다', B(sg * bs_ >= 0.0005, bs_), i)
                        put(f'pre{w_}.bas-', wn, '선물·현물 차이', '선물 − KODEX 200', '선물이 다리 반대 방향으로 현물보다 0.05%p 이상 벌어졌다', B(sg * bs_ <= -0.0005, bs_), i)
                    else:
                        rK, _, _ = CC.W('K', KG, a, b); rvK = CC.RV('K', KG, a, b)
                        put(f'pre{w_}.mk+', wn, '가격', KL, 'KODEX 200 이 다리 방향으로 0.2% 이상 움직이고 있었다', B(sg * rK >= 0.002, rK), i)
                        put(f'pre{w_}.mk-', wn, '가격', KL, 'KODEX 200 이 다리 반대 방향으로 0.2% 이상 움직이고 있었다', B(sg * rK <= -0.002, rK), i)
                        put(f'pre{w_}.mkv', wn, '거래량', KL, 'KODEX 200 거래량이 평소(같은 시각)의 1.5배 이상', B(rvK >= 1.5, rvK), i)
            # 시작~도달
            a, b = min(s, NK - 1), min(r, NK - 1); wn = '다리 시작~3% 도달'
            ret, vol, bal = CC.W(gid, G, a, b); rv = CC.RV(gid, G, a, b)
            for x in (1.5, 2.0, 3.0): put(f'leg.v{x}', wn, '거래량', tname, f'거래량이 평소(같은 시각)의 {x:g}배 이상', B(rv >= x, rv), i)
            put('leg.burst', wn, BURST, tname, '이 구간 거래량 배수가 그날 하루 전체 배수의 1.3배 이상(여기에 몰림)', B(rv >= 1.3 * DAYRV[gid], rv, DAYRV[gid]), i)
            put('leg.b+', wn, '거래량 방향', tname, '다리 방향 쪽 분에 거래량이 20%p 이상 더 실렸다', B(sg * bal >= 0.2, bal), i, mech=True)
            if gid == 'K':
                rF, _, _ = CC.W('F', FG, a + 15, b + 15); rvF = CC.RV('F', FG, a + 15, b + 15); bs_ = rF - ret
                for x in (1.5, 2.0): put(f'leg.Fv{x}', wn, '거래량', FL, f'선물 거래량이 평소(같은 시각)의 {x:g}배 이상', B(rvF >= x, rvF), i)
                put('leg.bas+', wn, '선물·현물 차이', '선물 − KODEX 200', '선물이 다리 방향으로 현물보다 0.1%p 이상 더 움직였다', B(sg * bs_ >= 0.001, bs_), i)
                put('leg.bas-', wn, '선물·현물 차이', '선물 − KODEX 200', '선물이 현물보다 0.1%p 이상 덜 움직였다', B(sg * bs_ <= -0.001, bs_), i)
                rS, _, _ = CC.W('S', SG, a, b)
                put('leg.ss+', wn, '가격', SL, '삼성전자도 같은 방향으로 1% 이상 움직였다', B(sg * rS >= 0.01, rS), i)
                put('leg.ss-', wn, '가격', SL, '삼성전자는 같은 방향으로 1% 미만이었다(다른 종목이 끌었다)', B(sg * rS < 0.01, rS), i)
            else:
                rK, _, _ = CC.W('K', KG, a, b)
                put('leg.mk+', wn, '가격', KL, 'KODEX 200 도 같은 방향으로 0.5% 이상 움직였다', B(sg * rK >= 0.005, rK), i)
                put('leg.mk0', wn, '가격', KL, 'KODEX 200 은 거의 그대로였다(±0.5% 안 — 삼성전자 혼자 움직임)', B(np.abs(rK) < 0.005, rK), i)
                put('leg.mk-', wn, '가격', KL, 'KODEX 200 은 반대 방향으로 0.5% 이상 움직였다', B(sg * rK <= -0.005, rK), i)
            dur = e['mr'] - e['ms']
            for lim in (30, 60, 120): put(f'leg.dur{lim}', wn, '시간', tname, f'시작부터 3% 도달까지 {lim}분 안', float(dur <= lim), i, ctl=False)
            put('leg.dur180', wn, '시간', tname, '시작부터 3% 도달까지 3시간 넘게 걸림', float(dur > 180), i, ctl=False)
            for m0, m1, lab in BUCK:
                put(f'leg.s{m0}', '다리 시작 시각', '시간', tname, f'{lab} 에 시작', float(m0 <= e['ms'] < m1), i, ctl=False)
                put(f'leg.r{m0}', '3% 도달 시각', '시간', tname, f'{lab} 에 3% 도달', float(m0 <= e['mr'] < m1), i, ctl=False)
            put('leg.s0900', '다리 시작 시각', '시간', tname, '09:00 시가가 시작점(그날 시가가 곧 저점·고점)', float(e['ms'] == M0), i, ctl=False)
            # 도달 뒤
            if r < NK:
                for w_ in (10, 30):
                    a, b = r + 1, r + w_
                    if b >= NK: continue
                    wn = f'3% 도달 뒤 {w_}분'
                    ret, vol, bal = CC.W(gid, G, a, b); rv = CC.RV(gid, G, a, b)
                    put(f'post{w_}.go', wn, '가격', tname, '같은 방향으로 0.3% 이상 더 갔다', B(sg * ret >= 0.003, ret), i)
                    put(f'post{w_}.back', wn, '가격', tname, '0.3% 이상 되돌렸다', B(sg * ret <= -0.003, ret), i)
                    put(f'post{w_}.back1', wn, '가격', tname, '1% 이상 되돌렸다', B(sg * ret <= -0.01, ret), i)
                    for x in (1.5, 2.0): put(f'post{w_}.v{x}', wn, '거래량', tname, f'거래량이 평소(같은 시각)의 {x:g}배 이상', B(rv >= x, rv), i)
                    put(f'post{w_}.burst', wn, BURST, tname, '이 시간대 거래량 배수가 그날 하루 전체 배수의 1.3배 이상(여기에 몰림)', B(rv >= 1.3 * DAYRV[gid], rv, DAYRV[gid]), i)
                    put(f'post{w_}.b+', wn, '거래량 방향', tname, '다리 방향 쪽 분에 거래량이 20%p 이상 더 실렸다', B(sg * bal >= 0.2, bal), i)
                    put(f'post{w_}.b-', wn, '거래량 방향', tname, '다리 반대 방향 쪽 분에 거래량이 20%p 이상 더 실렸다', B(sg * bal <= -0.2, bal), i)
            # 그날 끝
            cl = close[i]
            if not np.isnan(cl):
                lv3 = e['p0'] * (1 + sg * TH)
                put('end.keep', '그날 종가', '가격', tname, '종가가 3% 도달 값보다 더 나아간 채 끝났다(3% 이상 유지)', float(sg * (cl - lv3) >= 0), i, ctl=False)
                put('end.half', '그날 종가', '가격', tname, '종가가 다리의 절반(1.5%) 이상을 지켰다', float(sg * (cl / e['p0'] - 1) >= TH / 2), i, ctl=False)
                put('end.lost', '그날 종가', '가격', tname, '종가가 시작점으로 다 되돌아갔다(시작 값 밖)', float(sg * (cl - e['p0']) <= 0), i, ctl=False)
        out = []
        for key, a_ in acc.items():
            when, kind, src, name, mech, ctl = meta[key]
            k_ev, n_ev, k_ct, n_ct = (int(round(x)) for x in a_.sum(0))
            pe = div(k_ev, n_ev); pn = div(k_ct, n_ct) if ctl else None
            r_ = dict(target=tname, dir=dname, layer='1년 · 다리 기준 창', when=when, kind=kind, src=src, name=name, key=key, pre=False, mech=mech,
                      k_ev=k_ev, n_ev=n_ev, p_ev=pe, k_no=(k_ct if ctl else None), n_no=(n_ct if ctl else None), p_no=pn, ratio=ratio(pe, pn),
                      pval=(binom2(k_ev, n_ev, pn) if ctl else None),
                      k_ev_h1=int(a_[0, 0]), n_ev_h1=int(a_[0, 1]), k_no_h1=(int(a_[0, 2]) if ctl else None), n_no_h1=(int(a_[0, 3]) if ctl else None),
                      k_ev_h2=int(a_[1, 0]), n_ev_h2=int(a_[1, 1]), k_no_h2=(int(a_[1, 2]) if ctl else None), n_no_h2=(int(a_[1, 3]) if ctl else None),
                      n_cond=None, n_avail=None, p_ev_cond=None, base_ev=None, k_only=None, n_only=None, k_opp=None, n_opp=None, dir_ratio=None, dir_p=None, dir_split=None)
            r_['ratio_h1'] = ratio(div(a_[0, 0], a_[0, 1]), div(a_[0, 2], a_[0, 3])) if ctl else None
            r_['ratio_h2'] = ratio(div(a_[1, 0], a_[1, 1]), div(a_[1, 2], a_[1, 3])) if ctl else None
            out.append(r_)
        for r_, q in zip(out, bh([x['pval'] for x in out])): r_['q'] = q; judge(r_)
        rows += out
    return rows


ROWS += anchored('코스피(KODEX 200)', 'K', KG, legsK, UPK, DNK, validK, kClose)
ROWS += anchored('삼성전자', 'S', SG, legsS, UPS, DNS, validS, sClose)

# ───────────────────────── D. 조합(탐색용) ─────────────────────────
COMBO = []
PK = {p['key']: p for p in PAT}
for tname, UP, DN, valid in (('코스피(KODEX 200)', UPK, DNK, validK), ('삼성전자', UPS, DNS, validS)):
    half, *_ = halves(valid)
    for dname, EV in (('상승', UP), ('하락', DN)):
        cand = [r for r in ROWS if r['target'] == tname and r['dir'] == dname and r['layer'].startswith('1년 · 일') and r['pre'] and r['verdict'] == '뚜렷(앞·뒤 모두)' and r['ratio'] and r['ratio'] > 1]
        cand = sorted(cand, key=lambda r: (-(r['ratio'] if math.isfinite(r['ratio']) else 99), -r['k_ev']))[:10]
        base = div(int((EV & valid).sum()), int(valid.sum()))
        for r1, r2 in combinations(cand, 2):
            a, b = PK[r1['key']]['arr'], PK[r2['key']]['arr']
            av = valid & ~np.isnan(a) & ~np.isnan(b); hit = av & (a == 1) & (b == 1); n = int(hit.sum())
            if n < 15: continue
            k = int((hit & EV).sum()); hh = [(int((hit & EV & (half == x)).sum()), int((hit & (half == x)).sum())) for x in (0, 1)]
            COMBO.append(dict(target=tname, dir=dname, a=f"[{r1['when']}] {r1['src']} — {r1['name']}", b=f"[{r2['when']}] {r2['src']} — {r2['name']}",
                              n_both=n, k_ev=k, p_ev_cond=div(k, n), base_ev=base, k_h1=hh[0][0], n_h1=hh[0][1], k_h2=hh[1][0], n_h2=hh[1][1],
                              p_a=r1['p_ev_cond'], p_b=r2['p_ev_cond']))

# ───────────────────────── C. 최근 분 단위 투자자 ─────────────────────────
RECENT = []; RSUM = {}
if A.flow:
    def cum_file(path, cols, strict=True):
        """분마다 '그 시각(HH:MM:00) 현재' 누적 값. 5초 기록은 그 시각보다 앞선 마지막 줄, 분 기록(_money)은 그 시각 줄."""
        try: df = pd.read_csv(path, usecols=lambda c: c == 'ts' or c in cols)
        except Exception: return None
        if df is None or not len(df) or 'ts' not in df: return None
        t = df.ts.astype(str).str[-8:]
        sec = t.str[:2].astype(int) * 3600 + t.str[3:5].astype(int) * 60 + t.str[6:8].astype(int)
        out = {}
        for c in cols:
            if c not in df: continue
            v = pd.to_numeric(df[c], errors='coerce'); ok = v.notna()
            if not ok.any(): continue
            s_, v_ = sec[ok].to_numpy(), v[ok].to_numpy()
            mm = np.arange(480, 1211) * 60
            j = np.searchsorted(s_, mm, side=('left' if strict else 'right')) - 1
            arr = np.where(j >= 0, v_[np.clip(j, 0, None)], np.nan)
            arr[mm > s_[-1] + 120] = np.nan                     # 기록이 끝난 뒤는 빈값
            out[c] = arr
        return out

    SER = [('main', 'f_frgn_ntby_qty', '선물 외국인(계약)'), ('main', 'f_orgn_ntby_qty', '선물 기관(계약)'), ('main', 'f_prsn_ntby_qty', '선물 개인(계약)'),
           ('money', 'kospi_외국인', '코스피 현물 외국인(억원)'), ('money', 'kospi_기관 합계', '코스피 현물 기관(억원)'), ('money', 'kospi_개인', '코스피 현물 개인(억원)'),
           ('money', 'kospi_금융투자', '코스피 현물 금융투자(억원)'), ('money', 'kospi_연기금', '코스피 현물 연기금(억원)'),
           ('prog', 'whol_smtn_ntby_tr_pbmn', '프로그램 전체(백만원)'), ('prog', 'arbt_smtn_ntby_tr_pbmn', '프로그램 차익(백만원)'), ('prog', 'nabt_smtn_ntby_tr_pbmn', '프로그램 비차익(백만원)'),
           ('money', 'prog_kospi_nxt', '넥스트레이드 프로그램(억원)')]
    FD = {}
    for d in days:
        b_ = f'{A.flow}/flow/{d[:7]}/{d}'
        if not os.path.exists(b_ + '.csv') and not os.path.exists(b_ + '_money.csv'): continue
        FD[d] = dict(main=cum_file(b_ + '.csv', [c for f, c, _ in SER if f == 'main']),
                     money=cum_file(b_ + '_money.csv', [c for f, c, _ in SER if f == 'money'], strict=False),
                     prog=cum_file(b_ + '_prog.csv', [c for f, c, _ in SER if f == 'prog']))
    fdays = sorted(FD)
    RSUM['flow_days'] = fdays

    def net(d, f, c, m0, m1):
        x = (FD.get(d) or {}).get(f) or {}
        if c not in x or m0 < 480 or m1 > 1210: return None
        a, b = x[c][m0 - 480], x[c][m1 - 480]
        if f in ('main', 'prog') or c.startswith('kospi_'):     # 정규장 누적은 09:00 앞이 0 또는 빈값
            if m0 <= 540 and (np.isnan(a)): a = 0.0
        if np.isnan(a) or np.isnan(b): return None
        return float(b - a)

    for tname, legs, UP, DN, valid in (('코스피(KODEX 200)', legsK, UPK, DNK, validK), ('삼성전자', legsS, UPS, DNS, validS)):
        normd = [d for d in fdays if valid[DI[d]] and not UP[DI[d]] and not DN[DI[d]]]
        for dname, dkey in (('상승', 'up'), ('하락', 'dn')):
            evs = [e for e in legs if e['dir'] == dkey and e['date'] in FD]
            RSUM[f'{tname}/{dname}'] = dict(n_events=len(evs), dates=[e['date'] for e in evs], n_normal=len(normd))
            acc = {}; ctl_done = set()
            for e in evs:
                i = e['i']; prev = days[i - 1] if i > 0 else None; ms, mr = e['ms'], e['mr']
                wins = [('전날 14:30~15:30', prev, 870, 930, True), ('당일 08:00~08:10', e['date'], 480, 490, False), ('당일 08:10~08:50', e['date'], 490, 530, False),
                        ('당일 09:00~09:10', e['date'], 540, 550, False), ('다리 시작 전 30분', e['date'], ms - 30, ms, False), ('다리 시작 전 10분', e['date'], ms - 10, ms, False),
                        ('다리 시작~3% 도달', e['date'], ms, min(mr + 1, 930), False), ('3% 도달 뒤 10분', e['date'], mr + 1, mr + 11, False), ('3% 도달 뒤 30분', e['date'], mr + 1, mr + 31, False)]
                for wn, d_, m0, m1, isprev in wins:
                    if d_ is None or m1 <= m0: continue
                    if wn.startswith('다리 시작 전') and m0 < 540: continue
                    if wn.startswith('3% 도달 뒤') and m1 > 930: continue
                    for f, c, lab in SER:
                        pre_only = c == 'prog_kospi_nxt'
                        if pre_only != (m1 <= 530): continue
                        v = net(d_, f, c, m0, m1)
                        a_ = acc.setdefault((wn, lab), [0, 0, 0, 0, 0, 0])   # 순매수 k, 순매도 k, n, 평소 순매수, 평소 순매도, 평소 n
                        if v is not None:
                            a_[0] += v > 0; a_[1] += v < 0; a_[2] += 1
                        fixed = not (wn.startswith('다리') or wn.startswith('3%'))
                        if fixed and (wn, lab) in ctl_done: continue      # 정해진 시각 창은 평소 날을 한 번만 셈(다리 기준 창은 다리마다 같은 시각으로 셈)
                        ctl_done.add((wn, lab))
                        for nd in normd:
                            j = DI[nd]; cd = days[j - 1] if isprev and j > 0 else nd
                            cv = net(cd, f, c, m0, m1)
                            if cv is not None: a_[3] += cv > 0; a_[4] += cv < 0; a_[5] += 1
            for (wn, lab), a_ in acc.items():
                for nm, k, kc_ in (('순매수', a_[0], a_[3]), ('순매도', a_[1], a_[4])):
                    if a_[2] == 0: continue
                    RECENT.append(dict(target=tname, dir=dname, when=wn, src=lab, name=nm, k_ev=int(k), n_ev=int(a_[2]), p_ev=div(k, a_[2]),
                                       k_no=int(kc_), n_no=int(a_[5]), p_no=div(kc_, a_[5])))


# ───────────────────────── E. 전날 14:30~15:35 창(사용자 뒤이은 요청 — 덧붙임 3) ─────────────────────────
# 선물은 14:30~15:34 1분봉(선물 연속 거래가 끝나는 15:35 까지). 현물(KODEX 200·삼성전자)은 14:30~15:19 1분봉 + 15:30 종가 봉 —
# 15:20~15:30 은 종가 동시호가라 분봉이 없고 15:30~15:35 현물 분봉은 1년치가 없다(확인 불가). 묶음을 따로 두어 앞 줄들의 판정은 건드리지 않는다.
PAT2 = []; SINK[0] = PAT2
CWL = '1년 · 전날 14:30~15:35 창'
FA_, FB_ = 870 - FM0, 934 - FM0                  # 선물 14:30~15:34 → 열 345..409
KA_, KB_ = 870 - M0, 919 - M0                    # 현물 14:30~15:19 → 열 330..379
WW = '전날 14:30~15:35 전체'
r_, v_, b_ = W(FG, FA_, FB_); lab_ = FL + ' 14:30~15:34'
add_price('cw.F', WW, lab_, r_, (0.003, 0.007), k=1); add_vol('cw.F', WW, lab_, v_, k=1); add_bal('cw.F', WW, lab_, b_, k=1)
for tag, lab, G, aP, aV, th in (('cw.K', KL, KG, kA, kAv, (0.003, 0.007)), ('cw.S', SL, SG, sA, sAv, (0.005, 0.01))):
    o0 = first_open(G, KA_, KA_ + 4)
    _, vc_, bc_ = W(G, KA_, KB_)
    add_price(tag, WW, lab + ' 14:30 시가→15:30 종가', aP / o0 - 1, th, k=1)
    add_vol(tag, WW, lab + ' 14:30~15:19 + 종가 동시호가', vc_ + aV, k=1)
    add_bal(tag, WW, lab + ' 14:30~15:19', bc_, k=1)


def bucket_pats(tag, lab, G, a0, nb, base_m, pth, cth):
    o0 = first_open(G, a0, a0 + 4)
    for bi in range(nb):
        a, b = a0 + 5 * bi, a0 + 5 * bi + 4
        m = base_m + 5 * bi; wn = f'전날 {hm(m)}~{hm(m + 4)}'
        r, v, bl = W(G, a, b)
        rs, rv, bs = sh(r), sh(rel(v)), sh(bl)
        cum = sh(last_valid(G, a, b) / o0 - 1)
        add(f'{tag}.{bi}.up', wn, '가격', lab, '올랐다(0% 초과)', B(rs > 0, rs)); add(f'{tag}.{bi}.dn', wn, '가격', lab, '내렸다(0% 미만)', B(rs < 0, rs))
        add(f'{tag}.{bi}.up1', wn, '가격', lab, f'+{pc(pth)} 이상 올랐다', B(rs >= pth, rs)); add(f'{tag}.{bi}.dn1', wn, '가격', lab, f'−{pc(pth)} 이하로 내렸다', B(rs <= -pth, rs))
        add(f'{tag}.{bi}.v15', wn, '거래량', lab, '거래량이 평소의 1.5배 이상', B(rv >= 1.5, rv)); add(f'{tag}.{bi}.v20', wn, '거래량', lab, '거래량이 평소의 2배 이상', B(rv >= 2.0, rv))
        add(f'{tag}.{bi}.bp', wn, '거래량 방향', lab, '오른 분에 실린 거래량이 20%p 이상 더 많음', B(bs >= 0.2, bs)); add(f'{tag}.{bi}.bm', wn, '거래량 방향', lab, '내린 분에 실린 거래량이 20%p 이상 더 많음', B(bs <= -0.2, bs))
        add(f'{tag}.{bi}.c+', wn, '가격(14:30부터 누적)', lab, f'14:30 부터 이 칸 끝까지 +{pc(cth)} 이상', B(cum >= cth, cum))
        add(f'{tag}.{bi}.c-', wn, '가격(14:30부터 누적)', lab, f'14:30 부터 이 칸 끝까지 −{pc(cth)} 이하', B(cum <= -cth, cum))


bucket_pats('cb.F', FL, FG, FA_, 13, 870, 0.0015, 0.003)
bucket_pats('cb.K', KL, KG, KA_, 10, 870, 0.0015, 0.003)
bucket_pats('cb.S', SL, SG, KA_, 10, 870, 0.002, 0.005)
wn_ = '전날 15:20~15:30 종가 동시호가'
for tag, lab, aP, aV, lastc, t in (('ca.K', KL, kA, kAv, kLast, 0.0015), ('ca.S', SL, sA, sAv, sLast, 0.002)):
    mv = sh(aP / lastc - 1); rv = sh(rel(aV))
    add(tag + '.up', wn_, '가격', lab, '종가가 15:19 값보다 높았다', B(mv > 0, mv)); add(tag + '.dn', wn_, '가격', lab, '종가가 15:19 값보다 낮았다', B(mv < 0, mv))
    add(tag + '.up1', wn_, '가격', lab, f'종가가 15:19 값보다 +{pc(t)} 이상', B(mv >= t, mv)); add(tag + '.dn1', wn_, '가격', lab, f'종가가 15:19 값보다 −{pc(t)} 이하', B(mv <= -t, mv))
    add(tag + '.v15', wn_, '거래량', lab, '종가 동시호가 거래량이 평소의 1.5배 이상', B(rv >= 1.5, rv)); add(tag + '.v20', wn_, '거래량', lab, '종가 동시호가 거래량이 평소의 2배 이상', B(rv >= 2.0, rv))
assert len({p['key'] for p in PAT2}) == len(PAT2), '14:30~15:35 묶음 패턴 이름 겹침'
CW = []
for tname, UP, DN, valid in (('코스피(KODEX 200)', UPK, DNK, validK), ('삼성전자', UPS, DNS, validS)):
    r_, _ = evaluate(tname, UP, DN, valid, pats=PAT2, layer=CWL); CW += r_
SINK[0] = PAT

# 1분 단위 흐름(설명용 — 판정 없음): 분마다 다음 날 묶음별 거래량 1.5배 이상 날 수·확률, 배수 가운데 값, 그 분에 내린 날 비율, 14:30 부터 누적 등락 가운데 값
GRP = [('k_up', UPK & validK), ('k_dn', DNK & validK), ('k_no', validK & ~UPK & ~DNK), ('s_up', UPS & validS), ('s_dn', DNS & validS), ('s_no', validS & ~UPS & ~DNS)]
CWM = []


def minute_rows(lab, G, a0, a1, base_m, aP=None, aV=None, lastc=None):
    o0 = first_open(G, a0, a0 + 4)
    items = [(hm(base_m + j - a0), G['v'][:, j], B(G['c'][:, j] < G['o'][:, j], G['c'][:, j], G['o'][:, j]), G['c'][:, j] / o0 - 1) for j in range(a0, a1 + 1)]
    if aP is not None: items.append(('15:30 종가', aV, B(aP < lastc, aP, lastc), aP / o0 - 1))
    for mlab, vol, dnc, cum in items:
        rv, dn_, cm = sh(rel(vol)), sh(dnc), sh(cum)
        row = dict(src=lab, minute=mlab)
        for gn, gm in GRP:
            ok = gm & ~np.isnan(rv); n = int(ok.sum()); k = int((ok & (rv >= 1.5)).sum())
            okd = gm & ~np.isnan(dn_); okc = gm & ~np.isnan(cm)
            row.update({f'{gn}_n': n, f'{gn}_k15': k, f'{gn}_p15': div(k, n), f'{gn}_medrv': (float(np.median(rv[ok])) if n else None),
                        f'{gn}_pdn': div(int((okd & (dn_ == 1)).sum()), int(okd.sum())), f'{gn}_medcum': (float(np.median(cm[okc])) if okc.any() else None)})
        CWM.append(row)


minute_rows(FL, FG, FA_, FB_, 870)
minute_rows(KL, KG, KA_, KB_, 870, kA, kAv, kLast)
minute_rows(SL, SG, KA_, KB_, 870, sA, sAv, sLast)

# 최근 분 단위 투자자: 전날 14:30~15:35 전체와 그 안의 네 토막(순매수·순매도 횟수 — 판정 없음)
CWR = []
if A.flow:
    SUBW = [('전날 14:30~15:35 전체', 870, 935), ('전날 14:30~15:00', 870, 900), ('전날 15:00~15:20', 900, 920), ('전날 15:20~15:30(종가 동시호가)', 920, 930), ('전날 15:30~15:35', 930, 935)]
    for tname, legs, UP, DN, valid in (('코스피(KODEX 200)', legsK, UPK, DNK, validK), ('삼성전자', legsS, UPS, DNS, validS)):
        normd = [d for d in days[1:] if valid[DI[d]] and not UP[DI[d]] and not DN[DI[d]] and days[DI[d] - 1] in FD]
        for dname, dkey in (('상승', 'up'), ('하락', 'dn')):
            evd = [e['date'] for e in legs if e['dir'] == dkey and e['i'] > 0 and days[e['i'] - 1] in FD]
            for wn, m0, m1 in SUBW:
                for f, c, lab in SER:
                    if c == 'prog_kospi_nxt': continue
                    ev_v = [x for x in (net(days[DI[d] - 1], f, c, m0, m1) for d in evd) if x is not None]
                    no_v = [x for x in (net(days[DI[d] - 1], f, c, m0, m1) for d in normd) if x is not None]
                    if not ev_v: continue
                    for nm, sg_ in (('순매수', 1), ('순매도', -1)):
                        k = sum(1 for x in ev_v if sg_ * x > 0); kn = sum(1 for x in no_v if sg_ * x > 0)
                        CWR.append(dict(target=tname, dir=dname, when=wn, src=lab, name=nm, k_ev=k, n_ev=len(ev_v), p_ev=div(k, len(ev_v)), k_no=kn, n_no=len(no_v), p_no=div(kn, len(no_v)),
                                        med_ev=float(np.median(ev_v)), med_no=(float(np.median(no_v)) if no_v else None)))
            RSUM[f'{tname}/{dname}/전날창'] = dict(n_event_days_with_prev_flow=len(evd), n_normal_days_with_prev_flow=len(normd))


# ───────────────────────── F. 전날 14:30~15:35·종가 거래량 — 평균 대비(사용자 뒤이은 요청 — 덧붙임 4) ─────────────────────────
# 평균 = 그날을 뺀 앞 20거래일(10일 이상) 같은 시각 창 거래량의 산술 평균. 배수 = 그 창 거래량 ÷ 평균. (앞 묶음들의 '평소'는 가운데 값이었다.)
def relmean(vol, n=20, minp=10):
    s_ = pd.Series(np.asarray(vol, float)); mu = s_.rolling(n, min_periods=minp).mean().shift(1)
    r = np.array(s_ / mu, dtype=float); r[~np.isfinite(r)] = np.nan
    return r


PAT3 = []; SINK[0] = PAT3
CVL = '1년 · 전날 14:30~15:35 거래량(평균 대비)'
SEG = []                                          # (자료, 구간, 단위, 전날로 옮긴 평균 대비 배수)


LAST = []                                         # 가장 최근 거래일 그날의 값(다음 거래일에게는 '전날' 값) — 설명용


def last_(kind, src, item, raw, ratio):
    v_, r_ = float(np.asarray(raw, float)[-1]), float(np.asarray(ratio, float)[-1])
    LAST.append(dict(date=days[-1], kind=kind, src=src, item=item, value=(None if np.isnan(v_) else v_), ratio=(None if not np.isfinite(r_) else round(r_, 3))))


def add_seg(tag, src, wn, vol, unit='구간', judged=True):
    r0 = relmean(vol); rm = sh(r0); SEG.append((src, wn, unit, rm))
    if unit == '구간': last_('거래량(앞 20거래일 평균 대비)', src, wn, vol, r0)
    if not judged: return
    when = '전날 ' + wn
    for x, nm in ((1.0, '거래량이 평균 이상(1배 이상)'), (1.2, '거래량이 평균의 1.2배 이상'), (1.5, '거래량이 평균의 1.5배 이상'), (2.0, '거래량이 평균의 2배 이상')):
        add(f'{tag}.m{x}', when, '거래량(평균 대비)', src, nm, B(rm >= x, rm))
    add(f'{tag}.m0.8', when, '거래량(평균 대비)', src, '거래량이 평균의 0.8배 이하(한산)', B(rm <= 0.8, rm))


add_seg('cv.F.all', FL, '14:30~15:34 전체(선물 연속 거래 끝까지)', W(FG, FA_, FB_)[1])
add_seg('cv.F.a', FL, '14:30~14:59', W(FG, FA_, FA_ + 29)[1])
add_seg('cv.F.b', FL, '15:00~15:19', W(FG, FA_ + 30, FA_ + 49)[1])
add_seg('cv.F.c', FL, '15:20~15:34', W(FG, FA_ + 50, FB_)[1])
add_seg('cv.F.x', FL, '15:45 종가 단일가', fAv)
for tag, lab, G, aV in (('cv.K', KL, KG, kAv), ('cv.S', SL, SG, sAv)):
    vc_ = W(G, KA_, KB_)[1]
    add_seg(tag + '.all', lab, '14:30~15:30 전체(종가 동시호가 포함)', vc_ + aV)
    add_seg(tag + '.ex', lab, '14:30~15:19(종가 제외)', vc_)
    add_seg(tag + '.a', lab, '14:30~14:59', W(G, KA_, KA_ + 29)[1])
    add_seg(tag + '.b', lab, '15:00~15:19', W(G, KA_ + 30, KB_)[1])
    add_seg(tag + '.x', lab, '15:30 종가 동시호가', aV)
for lab, G, a0, nb in ((FL, FG, FA_, 13), (KL, KG, KA_, 10), (SL, SG, KA_, 10)):
    for bi in range(nb):
        m = 870 + 5 * bi; add_seg('', lab, f'{hm(m)}~{hm(m + 4)}', W(G, a0 + 5 * bi, a0 + 5 * bi + 4)[1], unit='5분', judged=False)
    for j in range(a0, a0 + nb * 5):
        add_seg('', lab, hm(870 + j - a0), G['v'][:, j], unit='1분', judged=False)
assert len({p['key'] for p in PAT3}) == len(PAT3)
CV = []
for tname, UP, DN, valid in (('코스피(KODEX 200)', UPK, DNK, validK), ('삼성전자', UPS, DNS, validS)):
    r_, _ = evaluate(tname, UP, DN, valid, pats=PAT3, layer=CVL); CV += r_
SINK[0] = PAT
CVLV = []                                         # 수준(설명용): 다음 날 묶음별 평균 대비 배수의 평균·가운데 값과 1배·1.2배·1.5배·2배 이상 / 0.8배 이하 날 수
for src, wn, unit, rm in SEG:
    row = dict(src=src, seg=wn, unit=unit)
    for gn, gm in GRP:
        v = rm[gm & ~np.isnan(rm)]; n = int(len(v))
        row.update({f'{gn}_n': n, f'{gn}_mean': (float(v.mean()) if n else None), f'{gn}_med': (float(np.median(v)) if n else None),
                    f'{gn}_k10': int((v >= 1.0).sum()), f'{gn}_k12': int((v >= 1.2).sum()), f'{gn}_k15': int((v >= 1.5).sum()), f'{gn}_k20': int((v >= 2.0).sum()), f'{gn}_k08': int((v <= 0.8).sum())})
    CVLV.append(row)

# ───────────────────────── G. 프로그램 매매(사용자 뒤이은 요청 — 덧붙임 5) ─────────────────────────
# G1. 1년 · 일별(하루 합계) 프로그램 매매 — 평균 대비. 분 단위 프로그램 기록은 2026-12-01 부터뿐이라 그 창의 1년치는 없다(확인 불가).
PAT4 = []; SINK[0] = PAT4
PGL = '1년 · 프로그램 매매(일별) 평균 대비'
PGS = []                                          # (꼬리표, 자료, 거래대금, 순매수)
if pg is not None:
    for c in ('ASK_TRDVAL', 'BID_TRDVAL'): pg[c + '_n'] = pd.to_numeric(pg[c].astype(str).str.replace(',', ''), errors='coerce')
    for k_, lab in (('전체', '프로그램 매매 전체(코스피)'), ('차익', '프로그램 차익(코스피)'), ('비차익', '프로그램 비차익(코스피)')):
        t_ = pg[pg['ITM_TP_NM'] == k_].drop_duplicates('날짜', keep='last').set_index('날짜')
        PGS.append((f'pg.{k_}', lab, (t_['ASK_TRDVAL_n'] + t_['BID_TRDVAL_n']).reindex(days).to_numpy(float), t_['v'].reindex(days).to_numpy(float)))
    src_ = pg[pg['ITM_TP_NM'] == '전체'].drop_duplicates('날짜', keep='last').set_index('날짜')['원본'].reindex(days)
    NOTE.append('프로그램 매매 일별 출처(전체 줄): ' + ' · '.join(f"{k} {int(v)}일" for k, v in src_.astype(str).str.split('(').str[0].str.strip().value_counts().items()))
if 'spd' in globals() and all(c in spd for c in ('p_buyv', 'p_selv', 'p_netv')):
    PGS.append(('pg.S', '삼성전자 종목 프로그램', (pd.to_numeric(spd['p_buyv'], errors='coerce') + pd.to_numeric(spd['p_selv'], errors='coerce')).reindex(days).to_numpy(float), sp['p_netv']))
for tag, src, gross, net_ in PGS:
    mag_ = pd.Series(np.abs(net_)).rolling(20, min_periods=10).mean().shift(1).to_numpy()
    last_('프로그램 거래대금(앞 20거래일 평균 대비)', src, '하루 거래대금(매수+매도)', gross, relmean(gross))
    last_('프로그램 순매수(앞 20거래일 평균 크기 대비 · +순매수 −순매도)', src, '하루 순매수', net_, np.asarray(net_, float) / mag_)
    for k, w_, pre in ((1, '전날 프로그램 매매(일별)', True), (0, '당일 프로그램 매매(일별)', False)):
        g = sh(relmean(gross), k)
        for x, nm in ((1.0, '거래대금(매수+매도)이 평균 이상(1배 이상)'), (1.2, '거래대금이 평균의 1.2배 이상'), (1.5, '거래대금이 평균의 1.5배 이상'), (2.0, '거래대금이 평균의 2배 이상')):
            add(f'{tag}.{k}.g{x}', w_, '프로그램 거래대금(평균 대비)', src, nm, B(g >= x, g), pre)
        add(f'{tag}.{k}.g0.8', w_, '프로그램 거래대금(평균 대비)', src, '거래대금이 평균의 0.8배 이하(한산)', B(g <= 0.8, g), pre)
        nt = sh(net_, k); rn = nt / sh(mag_, k)
        add(f'{tag}.{k}.buy', w_, '프로그램 순매수', src, '순매수', B(nt > 0, nt), pre); add(f'{tag}.{k}.sell', w_, '프로그램 순매수', src, '순매도', B(nt < 0, nt), pre)
        for x in (1.0, 1.5, 2.0):
            add(f'{tag}.{k}.b{x}', w_, '프로그램 순매수(평균 크기 대비)', src, f'순매수가 평균 크기의 {x:g}배 이상', B(rn >= x, rn), pre)
            add(f'{tag}.{k}.s{x}', w_, '프로그램 순매수(평균 크기 대비)', src, f'순매도가 평균 크기의 {x:g}배 이상', B(rn <= -x, rn), pre)
assert len({p['key'] for p in PAT4}) == len(PAT4)
PG = []
for tname, UP, DN, valid in (('코스피(KODEX 200)', UPK, DNK, validK), ('삼성전자', UPS, DNS, validS)):
    r_, _ = evaluate(tname, UP, DN, valid, pats=PAT4, layer=PGL); PG += r_
SINK[0] = PAT

# G2. 최근 기록일 · 전날 14:30~15:35 창의 프로그램 매매(분 기록) — 횟수와 배수만, 판정 없음. 단위는 억원(원자료 백만원 ÷ 100).
PGR, PGD = [], []
if A.flow:
    PCOL =['arbt_smtn_seln_tr_pbmn', 'arbt_smtn_shnu_tr_pbmn', 'arbt_smtn_ntby_tr_pbmn', 'nabt_smtn_seln_tr_pbmn', 'nabt_smtn_shnu_tr_pbmn', 'nabt_smtn_ntby_tr_pbmn', 'whol_smtn_ntby_tr_pbmn']
    PDY = {}
    for d in days:
        f_ = f'{A.flow}/flow/{d[:7]}/{d}_prog.csv'
        if os.path.exists(f_):
            c_ = cum_file(f_, PCOL)
            if c_ and all(k in c_ for k in PCOL): PDY[d] = c_
    pdays = sorted(PDY); RSUM['prog_days'] = pdays

    def pval(d, cols, m0, m1):
        tot = 0.0
        for c in cols:
            a_, b_ = PDY[d][c][m0 - 480], PDY[d][c][m1 - 480]
            if np.isnan(a_) or np.isnan(b_): return None
            tot += float(b_ - a_)
        return tot / 100.0

    MEAS = [('프로그램 전체', '거래대금(매수+매도)', PCOL[0:2] + PCOL[3:5]), ('프로그램 차익', '거래대금(매수+매도)', PCOL[0:2]), ('프로그램 비차익', '거래대금(매수+매도)', PCOL[3:5]),
            ('프로그램 전체', '순매수', PCOL[6:7]), ('프로그램 차익', '순매수', PCOL[2:3]), ('프로그램 비차익', '순매수', PCOL[5:6])]
    PW = [('전날 14:30~15:35 전체', 870, 935), ('전날 14:30~15:00', 870, 900), ('전날 15:00~15:20', 900, 920), ('전날 15:20~15:35(종가 동시호가 앞뒤)', 920, 935),
          ('전날 15:20~15:30', 920, 930), ('전날 15:30~15:35', 930, 935), ('전날 하루(09:00~15:35)', 540, 935)]
    for wn, m0, m1 in PW:
        for src, meas, cols in MEAS:
            val = {d: pval(d, cols, m0, m1) for d in pdays}; val = {d: v for d, v in val.items() if v is not None}
            day = {d: pval(d, cols, 540, 935) for d in val}
            isg = meas.startswith('거래대금')
            ratio_ = {d: (v / np.mean([x for e_, x in val.items() if e_ != d]) if len(val) > 1 else None) for d, v in val.items()} if isg else {}
            share = {d: (v / day[d] if (isg and day.get(d)) else None) for d, v in val.items()}
            for tname, legs, UP, DN, valid in (('코스피(KODEX 200)', legsK, UPK, DNK, validK), ('삼성전자', legsS, UPS, DNS, validS)):
                nod = [days[DI[d] - 1] for d in days[1:] if valid[DI[d]] and not UP[DI[d]] and not DN[DI[d]] and days[DI[d] - 1] in val]
                for dname, dkey in (('상승', 'up'), ('하락', 'dn')):
                    evd = [days[e['i'] - 1] for e in legs if e['dir'] == dkey and e['i'] > 0 and days[e['i'] - 1] in val]
                    if not evd: continue
                    row = dict(target=tname, dir=dname, when=wn, src=src, measure=meas, n_ev=len(evd), n_no=len(nod),
                               med_ev=float(np.median([val[d] for d in evd])), med_no=(float(np.median([val[d] for d in nod])) if nod else None),
                               mean_ev=float(np.mean([val[d] for d in evd])), mean_no=(float(np.mean([val[d] for d in nod])) if nod else None))
                    if isg:
                        re_, rn_ = [ratio_[d] for d in evd], [ratio_[d] for d in nod]
                        se_, sn_ = [share[d] for d in evd if share[d] is not None], [share[d] for d in nod if share[d] is not None]
                        row.update(ratio_mean_ev=float(np.mean(re_)), ratio_med_ev=float(np.median(re_)), k10_ev=int(sum(x >= 1.0 for x in re_)), k12_ev=int(sum(x >= 1.2 for x in re_)), k15_ev=int(sum(x >= 1.5 for x in re_)),
                                   ratio_mean_no=(float(np.mean(rn_)) if rn_ else None), ratio_med_no=(float(np.median(rn_)) if rn_ else None), k10_no=int(sum(x >= 1.0 for x in rn_)), k12_no=int(sum(x >= 1.2 for x in rn_)), k15_no=int(sum(x >= 1.5 for x in rn_)),
                                   share_ev=(float(np.mean(se_)) if se_ else None), share_no=(float(np.mean(sn_)) if sn_ else None))
                    else:
                        row.update(k_buy_ev=int(sum(val[d] > 0 for d in evd)), k_sell_ev=int(sum(val[d] < 0 for d in evd)), k_buy_no=int(sum(val[d] > 0 for d in nod)), k_sell_no=int(sum(val[d] < 0 for d in nod)))
                    PGR.append(row)

    # G3. 같은 기록을 날짜별로 그대로(설명용, 판정 없음) — 창 기록이 있는 날마다 그날 14:30~15:35 프로그램 매매와 다음 거래일의 3% 다리. 단위 억원.
    def lab_(UP, DN, valid, j):
        if j >= len(days): return '아직 없음'
        if not valid[j]: return '자료 없음'
        return '상승·하락 둘 다' if (UP[j] and DN[j]) else ('상승' if UP[j] else ('하락' if DN[j] else '평소'))

    GT, GA, GN = PCOL[0:2] + PCOL[3:5], PCOL[0:2], PCOL[3:5]
    gw = {d: pval(d, GT, 870, 935) for d in pdays}; gw = {d: v for d, v in gw.items() if v is not None}
    r1 = lambda v: (None if v is None else round(float(v), 1))
    for d in sorted(gw):
        j = DI[d] + 1; gd = pval(d, GT, 540, 935); oth = [x for e_, x in gw.items() if e_ != d]
        PGD.append(dict(date=d, next_date=(days[j] if j < len(days) else None), k_next=lab_(UPK, DNK, validK, j), s_next=lab_(UPS, DNS, validS, j),
                        gross_win=r1(gw[d]), gross_ratio=(round(gw[d] / float(np.mean(oth)), 3) if oth else None), gross_day=r1(gd), gross_share=(round(gw[d] / gd, 4) if gd else None),
                        gross_arb_win=r1(pval(d, GA, 870, 935)), gross_nab_win=r1(pval(d, GN, 870, 935)), gross_close=r1(pval(d, GT, 930, 935)),
                        net_1430_1500=r1(pval(d, PCOL[6:7], 870, 900)), net_1500_1520=r1(pval(d, PCOL[6:7], 900, 920)), net_1520_1530=r1(pval(d, PCOL[6:7], 920, 930)), net_1530_1535=r1(pval(d, PCOL[6:7], 930, 935)),
                        net_win=r1(pval(d, PCOL[6:7], 870, 935)), net_arb_win=r1(pval(d, PCOL[2:3], 870, 935)), net_arb_close=r1(pval(d, PCOL[2:3], 930, 935)),
                        net_nab_win=r1(pval(d, PCOL[5:6], 870, 935)), net_nab_close=r1(pval(d, PCOL[5:6], 930, 935)), net_day=r1(pval(d, PCOL[6:7], 540, 935))))

# ───────────────────────── 저장 ─────────────────────────
def clean(v):
    if isinstance(v, (np.floating, float)): return None if (np.isnan(v)) else (1e9 if np.isinf(v) else float(v))
    if isinstance(v, (np.integer,)): return int(v)
    if isinstance(v, (np.bool_,)): return bool(v)
    return v


pd.DataFrame([{k: clean(v) for k, v in r.items()} for r in ROWS]).to_csv(f'{A.out}/patterns.csv', index=False, encoding='utf-8')
pd.DataFrame(COMBO).to_csv(f'{A.out}/combos.csv', index=False, encoding='utf-8')
pd.DataFrame(RECENT).to_csv(f'{A.out}/recent.csv', index=False, encoding='utf-8')
pd.DataFrame([{k: clean(v) for k, v in r.items()} for r in CW]).to_csv(f'{A.out}/closewin_patterns.csv', index=False, encoding='utf-8')
pd.DataFrame(CWM).to_csv(f'{A.out}/closewin_minutes.csv', index=False, encoding='utf-8')
pd.DataFrame(CWR).to_csv(f'{A.out}/closewin_recent.csv', index=False, encoding='utf-8')
pd.DataFrame([{k: clean(v) for k, v in r.items()} for r in CV]).to_csv(f'{A.out}/closevol_patterns.csv', index=False, encoding='utf-8')
pd.DataFrame(CVLV).to_csv(f'{A.out}/closevol_levels.csv', index=False, encoding='utf-8')
pd.DataFrame([{k: clean(v) for k, v in r.items()} for r in PG]).to_csv(f'{A.out}/prog_daily_patterns.csv', index=False, encoding='utf-8')
pd.DataFrame(PGR).to_csv(f'{A.out}/prog_window_recent.csv', index=False, encoding='utf-8')
pd.DataFrame(PGD).to_csv(f'{A.out}/prog_window_days.csv', index=False, encoding='utf-8')
pd.DataFrame(LAST).to_csv(f'{A.out}/latest_day.csv', index=False, encoding='utf-8')
EV = []
for tname, legs, close in (('코스피(KODEX 200)', legsK, kClose), ('삼성전자', legsS, sClose)):
    for e in legs:
        EV.append(dict(target=tname, date=e['date'], dir=('상승' if e['dir'] == 'up' else '하락'), start=hm(e['ms']), reach=hm(e['mr']), minutes=e['mr'] - e['ms'],
                       start_price=e['p0'], size_pct=round(e['size'] * 100, 2), close=clean(close[e['i']]),
                       close_vs_start_pct=(None if np.isnan(close[e['i']]) else round((close[e['i']] / e['p0'] - 1) * 100, 2))))
pd.DataFrame(EV).to_csv(f'{A.out}/events.csv', index=False, encoding='utf-8')
day_tab = pd.DataFrame({'date': days, 'k_valid': validK, 'k_up': UPK, 'k_dn': DNK, 's_valid': validS, 's_up': UPS, 's_dn': DNS})
day_tab.to_csv(f'{A.out}/days.csv', index=False)
vc = pd.Series([r['verdict'] for r in ROWS]).value_counts().to_dict()
json.dump(dict(id='S-1224', made=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M KST'), until=TODAY, threshold=TH, n_patterns_day=len(PAT), n_rows=len(ROWS),
               n_combo=len(COMBO), n_recent=len(RECENT), targets=SUM, verdicts=vc, recent=RSUM, notes=NOTE, sec=round(time.time() - T0, 1),
               close_volume_vs_mean=dict(n_patterns=len(PAT3), n_rows=len(CV), verdicts=pd.Series([r['verdict'] for r in CV]).value_counts().to_dict(), n_levels=len(CVLV)),
               program=dict(n_patterns=len(PAT4), n_rows=len(PG), verdicts=(pd.Series([r['verdict'] for r in PG]).value_counts().to_dict() if PG else {}), n_recent=len(PGR), n_days=len(PGD)),
               close_window=dict(n_patterns=len(PAT2), n_rows=len(CW), verdicts=pd.Series([r['verdict'] for r in CW]).value_counts().to_dict(), n_minutes=len(CWM), n_recent=len(CWR)),
               versions=dict(python=sys.version.split()[0], pandas=pd.__version__, numpy=np.__version__)),
          open(f'{A.out}/summary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(dict(targets=SUM, verdicts=vc, rows=len(ROWS), combo=len(COMBO), recent=len(RECENT), notes=NOTE, sec=round(time.time() - T0, 1)), ensure_ascii=False, indent=1))

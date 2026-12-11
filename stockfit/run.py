#!/usr/bin/env python3
"""2026-12-11 사용자 요청 분석: '매수·매도 최적화'와 '야간선물·간밤 미국' 두 기법에 잘 맞는 종목.
- 분봉 있는 기간만: lead-data 의 코스피 거래대금 상위 500종목 1분 묶음(2025-11-17~). ETF 는 뺌.
- 신호 · 시각은 연구소 챔피언과 같게: 매수·매도 최적화 = 전 거래일 신호(매수만/매도만), 09:00→15:15 ·
  야간선물 = 야간선물 등락 ±0.7% 이상, 08:46 진입은 선물만이라 종목은 09:00→11:00.
- 매수 신호 날 = 그 종목을 산 것으로 보고 비용(수수료 0.015%×2 · 매도 거래세 0.20% · 호가 1칸×2) 뺀 수익.
- 매도 신호 날 = 종목은 팔(공매도) 수 없으니 '그날 많이 빠지는(피할) 종목'과 '버티는 종목'을 그날 등락으로 고른다.
- 반대 설명 점검: 시장(KODEX 200) 대비 · 베타 뺀 값 · 신호 없는 날과 비교 · 좋은(나쁜) 3일 뺀 값 · 4구간 ·
  여러 종목을 시험한 운(BH q값, 날짜를 무작위로 고른 2,000번과 비교) · 앞 60%에서 고른 10종목의 뒤 40% 성적.
읽기만 함(장부 · 규칙 · 웹판을 바꾸지 않음)."""
import argparse, csv, glob, json, math, os, warnings
from bisect import bisect_left
import numpy as np
import pandas as pd
from scipy import stats

warnings.filterwarnings('ignore', category=RuntimeWarning)
ap = argparse.ArgumentParser()
ap.add_argument('--lead', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--perm', type=int, default=2000)
ap.add_argument('--cov', type=float, default=0.9)
ap.add_argument('--seed', type=int, default=20261211)
A = ap.parse_args()
os.makedirs(A.out, exist_ok=True)

rules = json.load(open('paper/rules.json', encoding='utf-8'))
cs = rules['cost']['stock']
FEE, TAX, SLIP = cs['fee_pct'] / 100, cs['sell_tax_pct'] / 100, int(cs['slip_ticks'])


def tick_stock(p):  # paper/core.py 와 같음
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim: return t
    return 1000


TICK = np.vectorize(lambda p: tick_stock(p) if np.isfinite(p) else np.nan, otypes=[float])

# ---------------- 신호(연구소와 같은 파일 · 같은 규칙)
qdates = sorted(pd.read_csv('docs/data/q_daily.csv', dtype={'date': str})['date'])
SIG = {}
for f, side in (('buy3.csv', 1), ('sell3.csv', -1)):
    for r in csv.DictReader(open(os.path.join('docs', 'data', f), encoding='utf-8')):
        SIG.setdefault(r['date'], set()).add(side)


def ks_dir(d):
    i = bisect_left(qdates, d) - 1
    s = SIG.get(qdates[i], set()) if i >= 0 else set()
    return 1 if s == {1} else -1 if s == {-1} else 0


ft = pd.read_csv('reach/out/intra_table.csv', dtype={'date': str})
NIGHT = dict(zip(ft['date'], ft['night']))
TH = 0.7


def fo_dir(d):
    v = NIGHT.get(d)
    if v is None or not np.isfinite(v): return 0
    return 1 if v >= TH else -1 if v <= -TH else 0


# ---------------- 종목 명단
TH_ST = json.load(open('theme/data/themes.json', encoding='utf-8'))['stocks']   # 코드: [이름, 시장 K/Q, 기준가, 전일 시가총액(억원), 표시]
kos = {c: v for c, v in TH_ST.items() if v[1] == 'K'}
TOP200 = [c for c, _ in sorted(kos.items(), key=lambda kv: -(kv[1][3] or 0))][:200]
DFN = json.load(open('docs/stocks/stocks.json', encoding='utf-8'))
DFN_K = [x['code'] for x in DFN if x.get('market') == '코스피']
DFN_Q = [x['code'] for x in DFN if x.get('market') != '코스피']
NAME = {c: v[0] for c, v in TH_ST.items()}
for x in DFN: NAME.setdefault(x['code'], x.get('name', ''))
SECT = {x['code']: x.get('sector', '') for x in DFN}
U = sorted(set(TOP200) | set(DFN_K)); UI = {c: i for i, c in enumerate(U)}

# ---------------- 분봉(lead-data): 09:00 · 11:00 · 15:15 의 분 시가
files = sorted(glob.glob(os.path.join(A.lead, '20*', '*.npz')))
days, O, M = [], [], []
for f in files:
    z = np.load(f, allow_pickle=False)
    d8 = str(z['date']); d = f'{d8[:4]}-{d8[4:6]}-{d8[6:]}'
    ti = {int(x): i for i, x in enumerate(z['t'])}
    if not all(k in ti for k in (900, 1100, 1515)): continue
    codes = [str(c) for c in z['codes']]; op = z['op'].astype(float); nb = z['nbar']
    row = np.full((len(U), 3), np.nan)
    for j, c in enumerate(codes):
        if c in UI and nb[j] >= 200:
            row[UI[c]] = (op[j, ti[900]], op[j, ti[1100]], op[j, ti[1515]])
    row[row <= 0] = np.nan
    ec = [str(c) for c in z['etf_codes']]
    if '069500' in ec:
        e = ec.index('069500'); eo = z['etf_op'].astype(float)
        m = (eo[e, ti[900]], eo[e, ti[1100]], eo[e, ti[1515]])
    else: m = (np.nan,) * 3
    days.append(d); O.append(row); M.append(m)
O = np.array(O); M = np.array(M, dtype=float)
D = len(days)
DAYS = np.array(days)
cov = np.isfinite(O[:, :, 0]).mean(0)
KEEP = cov >= A.cov
WIN = {'fo': (0, 1), 'ks': (0, 2)}
DIR = {'fo': np.array([fo_dir(d) for d in days]), 'ks': np.array([ks_dir(d) for d in days])}


def win_arrays(key):
    i, o = WIN[key]
    pin, pout = O[:, :, i], O[:, :, o]
    raw = (pout / pin - 1) * 100
    net = ((pout - TICK(pout) * SLIP) * (1 - FEE - TAX) / ((pin + TICK(pin) * SLIP) * (1 + FEE)) - 1) * 100
    mraw = (M[:, o] / M[:, i] - 1) * 100
    raw[:, ~KEEP] = np.nan; net[:, ~KEEP] = np.nan
    return raw, net, mraw


def colstats(X):
    n = np.sum(np.isfinite(X), 0)
    mean = np.nanmean(X, 0); sd = np.nanstd(X, 0, ddof=1)
    t = mean / (sd / np.sqrt(np.maximum(n, 1)))
    return n, mean, sd, t


def pick(X, kind, nmin, k_front=None):
    """X = 신호 날(날짜 순) × 종목. 앞 60% · 뒤 40% 둘 다 같은 방향인 종목 가운데 t 순 10개"""
    k = X.shape[0]; cut = int(math.ceil(0.6 * k))
    n, mean, sd, t = colstats(X)
    _, mf, _, _ = colstats(X[:cut]); _, mb, _, _ = colstats(X[cut:])
    ok = n >= nmin
    if kind == 'avoid':
        ok &= (mf < 0) & (mb < 0); order = np.argsort(np.where(ok, t, np.inf))
    else:
        ok &= (mf > 0) & (mb > 0); order = np.argsort(-np.where(ok, t, -np.inf))
    sel = [int(i) for i in order[:10] if ok[i]]
    metric = float(np.nansum(mean[sel]) / 10) if sel else 0.0
    return sel, metric, dict(n=n, mean=mean, sd=sd, t=t, mf=mf, mb=mb, ok=ok)


def oos(X, kind, nmin):
    k = X.shape[0]; cut = int(math.ceil(0.6 * k))
    F, B = X[:cut], X[cut:]
    nf, mf, _, tf = colstats(F); nb, mb, _, _ = colstats(B)
    ok = nf >= 0.6 * nmin
    if kind == 'avoid': ok &= mf < 0; order = np.argsort(np.where(ok, tf, np.inf))
    else: ok &= mf > 0; order = np.argsort(-np.where(ok, tf, -np.inf))
    sel = [int(i) for i in order[:10] if ok[i]]
    elig = (nf >= 0.6 * nmin) & (nb >= 1)
    right = int(np.sum((mb[sel] < 0) if kind == 'avoid' else (mb[sel] > 0))) if sel else 0
    return dict(front_days=int(cut), back_days=int(k - cut), picked=[U[i] for i in sel],
                picked_front_mean=r3(np.nanmean(mf[sel])) if sel else None,
                picked_back_mean=r3(np.nanmean(mb[sel])) if sel else None,
                universe_back_mean=r3(np.nanmean(mb[elig])),
                picked_right_dir_in_back=right, picked_n=len(sel))


def r3(x):
    return None if x is None or not np.isfinite(x) else round(float(x), 3)


def bh(p):
    p = np.asarray(p, float); n = np.sum(np.isfinite(p)); q = np.full_like(p, np.nan)
    idx = np.where(np.isfinite(p))[0]
    if not len(idx): return q
    o = idx[np.argsort(p[idx])]; ranked = p[o] * n / (np.arange(len(o)) + 1)
    q[o] = np.minimum.accumulate(ranked[::-1])[::-1].clip(max=1)
    return q


rng = np.random.default_rng(A.seed)
LISTS = [('fo', 1, 'buy'), ('fo', -1, 'avoid'), ('fo', -1, 'hold'), ('ks', 1, 'buy'), ('ks', -1, 'avoid'), ('ks', -1, 'hold')]
TECH = {'fo': '야간선물·간밤 미국(09:00→11:00)', 'ks': '매수·매도 최적화(09:00→15:15)'}
KIND = {'buy': '매수 신호 날 산 것(비용 뒤)', 'avoid': '매도 신호 날 많이 빠지는 종목(피할 종목)', 'hold': '매도 신호 날 버티는 종목'}
out = dict(built=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M'), first=days[0] if days else None, last=days[-1] if days else None,
           n_days=D, cost=dict(fee_pct=FEE * 100, sell_tax_pct=TAX * 100, slip_ticks=SLIP),
           universe=dict(top200=len(TOP200), defensive_kospi=len(DFN_K), defensive_kosdaq_excluded=len(DFN_Q), union=len(U),
                         kept=int(KEEP.sum()), min_cov=A.cov, kept_top200=int(sum(KEEP[UI[c]] for c in TOP200 if c in UI)),
                         kept_def=int(sum(KEEP[UI[c]] for c in DFN_K if c in UI))),
           lists={})
for tech, side, kind in LISTS:
    raw, net, mraw = win_arrays(tech)
    sd_idx = np.where(DIR[tech] == side)[0]
    k = len(sd_idx); key = f'{tech}_{kind}'
    res = dict(tech=TECH[tech], kind=KIND[kind], signal_days=int(k),
               first=days[sd_idx[0]] if k else None, last=days[sd_idx[-1]] if k else None)
    if k < 10:
        res['note'] = f'신호 날이 {k}일뿐이라 종목을 고르지 않음'
        res['market_mean'] = r3(np.nanmean(mraw[sd_idx])) if k else None
        out['lists'][key] = res; continue
    VAL = net if kind == 'buy' else raw
    X = VAL[sd_idx]; nmin = int(math.ceil(0.8 * k))
    sel, metric, S = pick(X, kind, nmin)
    # 반대 설명 점검 값들
    others = np.where(DIR[tech] == 0)[0]
    _, m_oth, sd_oth, _ = colstats(raw[others]); n_oth = np.sum(np.isfinite(raw[others]), 0)
    _, m_sig_raw, sd_sig_raw, _ = colstats(raw[sd_idx]); n_sig = np.sum(np.isfinite(raw[sd_idx]), 0)
    welch = (m_sig_raw - m_oth) / np.sqrt(sd_sig_raw ** 2 / np.maximum(n_sig, 1) + sd_oth ** 2 / np.maximum(n_oth, 1))
    ex = raw[sd_idx] - mraw[sd_idx][:, None]; n_ex, m_ex, _, t_ex = colstats(ex)
    beta = np.full(len(U), np.nan)
    for j in np.where(KEEP)[0]:
        ok = np.isfinite(raw[:, j]) & np.isfinite(mraw)
        if ok.sum() > 30: beta[j] = np.cov(raw[ok, j], mraw[ok])[0, 1] / np.var(mraw[ok], ddof=1)
    ab = raw[sd_idx] - beta[None, :] * mraw[sd_idx][:, None]; _, m_ab, _, t_ab = colstats(ab)
    q4 = [colstats(part)[1] for part in np.array_split(X, 4)]
    q4pos = np.sum([(m < 0) if kind == 'avoid' else (m > 0) for m in q4], 0)
    srt = np.sort(np.where(np.isfinite(X), X, np.nan), 0)
    drop3 = np.array([np.nanmean((srt[:, j][np.isfinite(srt[:, j])][3:] if kind == 'avoid' else srt[:, j][np.isfinite(srt[:, j])][:-3])) if np.sum(np.isfinite(srt[:, j])) > 6 else np.nan for j in range(len(U))])
    hit = np.nanmean((X < 0) if kind == 'avoid' else (X > 0), 0) * 100
    hit[S['n'] == 0] = np.nan
    pv = 2 * stats.t.sf(np.abs(S['t']), np.maximum(S['n'] - 1, 1))
    elig = (S['n'] >= nmin) & KEEP
    q = np.full(len(U), np.nan); q[elig] = bh(pv[elig])
    net_if_bought = colstats(net[sd_idx])[1]
    rows = []
    for j in np.where(elig)[0]:
        rows.append(dict(code=U[j], name=NAME.get(U[j], ''), top200=U[j] in TOP200, defensive=U[j] in DFN_K, sector=SECT.get(U[j], ''),
                         n=int(S['n'][j]), mean=r3(S['mean'][j]), t=r3(S['t'][j]), hit=r3(hit[j]), sum=r3(np.nansum(X[:, j])),
                         front=r3(S['mf'][j]), back=r3(S['mb'][j]), q4=[r3(m[j]) for m in q4], q4_ok=int(q4pos[j]),
                         excess=r3(m_ex[j]), excess_t=r3(t_ex[j]), beta=r3(beta[j]), abnormal=r3(m_ab[j]), abnormal_t=r3(t_ab[j]),
                         other_days=r3(m_oth[j]), sig_minus_other=r3(m_sig_raw[j] - m_oth[j]), sig_minus_other_t=r3(welch[j]),
                         drop3=r3(drop3[j]), q=r3(q[j]), net_if_bought=r3(net_if_bought[j]), passed=bool(S['ok'][j])))
    pd.DataFrame(rows).sort_values('t', ascending=(kind == 'avoid')).to_csv(os.path.join(A.out, f'table_{key}.csv'), index=False, encoding='utf-8-sig')
    top = [r for r in sorted(rows, key=lambda r: (r['t'] if kind == 'avoid' else -r['t'])) if r['passed']][:10]
    # 날짜를 무작위로 고른 경우와 비교(같은 날 수, 같은 고르기 규칙)
    valid_days = np.where(np.isfinite(mraw))[0]
    perm = []
    for _ in range(A.perm):
        idx = np.sort(rng.choice(valid_days, size=k, replace=False))
        perm.append(pick(VAL[idx], kind, nmin)[1])
    perm = np.array(perm)
    p_perm = float(np.mean(perm <= metric) if kind == 'avoid' else np.mean(perm >= metric))
    res.update(nmin=nmin, eligible=int(elig.sum()), passed=int(np.sum(S['ok'] & elig)),
               market_mean=r3(np.nanmean(mraw[sd_idx])), market_front=r3(np.nanmean(mraw[sd_idx][:int(math.ceil(0.6 * k))])),
               market_back=r3(np.nanmean(mraw[sd_idx][int(math.ceil(0.6 * k)):])),
               universe_mean=r3(np.nanmean(S['mean'][elig])), basket_metric=r3(metric),
               perm=dict(n=A.perm, p=round(p_perm, 4), median=r3(np.median(perm)), p05=r3(np.percentile(perm, 5)), p95=r3(np.percentile(perm, 95))),
               n_q_below_10pct=int(np.sum(q[elig] < 0.10)), oos=oos(X, kind, nmin), top=top)
    out['lists'][key] = res
    print(key, 'days', k, 'eligible', int(elig.sum()), 'passed', res['passed'], 'basket', res['basket_metric'], 'perm p', res['perm']['p'], 'oos', res['oos']['picked_back_mean'], res['oos']['universe_back_mean'])
json.dump(out, open(os.path.join(A.out, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
pd.DataFrame(dict(date=days, fo=DIR['fo'], ks=DIR['ks'], night=[NIGHT.get(d) for d in days],
                  k200_fo=(M[:, 1] / M[:, 0] - 1) * 100, k200_ks=(M[:, 2] / M[:, 0] - 1) * 100)).to_csv(os.path.join(A.out, 'days.csv'), index=False)
print('done', D, 'days', int(KEEP.sum()), 'codes kept of', len(U))

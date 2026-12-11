#!/usr/bin/env python3
"""2026-12-11 사용자 요청: '찾은 종목들에서 두 기법으로 시험할 수 있는 날만큼 시험 후 수익률 보고'.
사용자 답: 2025년 11월(분봉 시작)부터, 기간별로 나눠 보고 · 찾은 이유대로 + 반대 신호 날 따로 ·
          피할 종목은 '보유분을 그날 팔았다 되사기'(공매도와 같은 셈) · 같은 날 지수 ETF 와 비교.
- 신호 · 시각은 연구소 챔피언과 같음: 매수·매도 최적화 = 전 거래일 신호, 09:00→15:15 /
  야간선물·간밤 미국 = 야간선물 등락 ±0.7% 이상, 종목은 09:00→11:00(08:46 진입은 선물만이라).
- 신호를 따라 거래: 매수 신호 날 = 산다(09:00 사서 나오는 시각에 판다).
  매도 신호 날 = 피할 종목 · 매수 목록은 '보유분을 09:00에 팔고 나오는 시각에 되산다', 버틸 종목은 피난처로 산다.
- 비용: 수수료 0.015%×2 · 매도 거래세 0.20% · 호가 1칸×2(ETF 는 거래세 없음). 100만원씩 · 단순 합(복리 아님).
- 같은 날 비교: 매수 신호 날 KODEX 200, 매도 신호 날 KODEX 인버스를 같은 시각에 산 것(ETF 비용).
- 자료: 2025-11-17~2026-12-03 은 분봉 묶음(lead-data, 종목을 고른 기간), 12/4~ 은 naver_check.py 가 점검한 값(고른 뒤).
- 정직한 점검: 앞 60% 신호 날로만 다시 고른 목록(앞 분석 summary.json 의 oos.picked)을 뒤 40% 신호 날에 거래.
읽기만 함(장부 · 규칙 · 웹판을 바꾸지 않음)."""
import argparse, csv, glob, json, math, os
from bisect import bisect_left
import numpy as np
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument('--lead', required=True)
ap.add_argument('--sig', required=True, help='main 의 신호 · 규칙 파일을 풀어 둔 곳')
ap.add_argument('--res', required=True, help='앞 분석 결과 summary.json')
ap.add_argument('--after', default='', help='naver_check.py 의 after_prices.csv')
ap.add_argument('--check', default='', help='naver_check.json')
ap.add_argument('--out', required=True)
A = ap.parse_args()
os.makedirs(A.out, exist_ok=True)
P = lambda *x: os.path.join(A.sig, *x)

rules = json.load(open(P('paper', 'rules.json'), encoding='utf-8'))
cs, ce = rules['cost']['stock'], rules['cost']['etf']
FEE, TAX, SLIP = cs['fee_pct'] / 100, cs['sell_tax_pct'] / 100, int(cs['slip_ticks'])
EFEE, ETAX, ESLIP = ce['fee_pct'] / 100, ce['sell_tax_pct'] / 100, int(ce['slip_ticks'])


def tick_stock(p):  # paper/core.py 와 같음
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim: return t
    return 1000


def tick_etf(p): return 1 if p < 2000 else 5


def ret_long(pin, pout, etf=False):
    if not (np.isfinite(pin) and np.isfinite(pout)): return np.nan
    tk, fee, tax, sl = (tick_etf, EFEE, ETAX, ESLIP) if etf else (tick_stock, FEE, TAX, SLIP)
    return ((pout - tk(pout) * sl) * (1 - fee - tax) / ((pin + tk(pin) * sl) * (1 + fee)) - 1) * 100


def ret_sell_rebuy(pin, pout):
    """들고 있던 종목을 09:00에 팔고(호가 1칸 불리 · 수수료 · 거래세) 나오는 시각에 되산다(호가 1칸 불리 · 수수료).
    그냥 들고 있었을 때보다 얼마나 나은지를 09:00 보유 금액 대비 % 로(공매도와 같은 셈)."""
    if not (np.isfinite(pin) and np.isfinite(pout)): return np.nan
    return ((pin - tick_stock(pin) * SLIP) * (1 - FEE - TAX) - (pout + tick_stock(pout) * SLIP) * (1 + FEE)) / pin * 100


# ---------------- 신호(앞 분석 · 연구소와 같은 파일 · 같은 규칙)
qdates = sorted(pd.read_csv(P('docs', 'data', 'q_daily.csv'), dtype={'date': str})['date'])
SIG = {}
for f, side in (('buy3.csv', 1), ('sell3.csv', -1)):
    for r in csv.DictReader(open(P('docs', 'data', f), encoding='utf-8')):
        SIG.setdefault(r['date'], set()).add(side)


def ks_dir(d):
    i = bisect_left(qdates, d) - 1
    s = SIG.get(qdates[i], set()) if i >= 0 else set()
    return 1 if s == {1} else -1 if s == {-1} else 0


ft = pd.read_csv(P('reach', 'out', 'intra_table.csv'), dtype={'date': str})
NIGHT = dict(zip(ft['date'], ft['night']))


def fo_dir(d):
    v = NIGHT.get(d)
    if v is None or not np.isfinite(v): return 0
    return 1 if v >= 0.7 else -1 if v <= -0.7 else 0


# ---------------- 목록(앞 분석에서 찾은 것 그대로)
RES = json.load(open(A.res, encoding='utf-8'))
TH_ST = json.load(open(P('theme', 'data', 'themes.json'), encoding='utf-8'))['stocks']
NAME = {c: v[0] for c, v in TH_ST.items()}
for x in json.load(open(P('docs', 'stocks', 'stocks.json'), encoding='utf-8')): NAME.setdefault(x['code'], x.get('name', ''))
# key: (기법, 찾은 신호 쪽, 찾은 이유대로의 거래, 반대 신호 날의 거래)
SPEC = {'fo_buy': ('fo', 1, 'long', 'sell'), 'fo_avoid': ('fo', -1, 'sell', 'long'), 'fo_hold': ('fo', -1, 'long', 'long'),
        'ks_avoid': ('ks', -1, 'sell', 'long'), 'ks_hold': ('ks', -1, 'long', 'long')}
LABEL = {'fo_buy': '야간선물 · 매수 날 살 종목', 'fo_avoid': '야간선물 · 매도 날 피할 종목', 'fo_hold': '야간선물 · 매도 날 버틸 종목',
         'ks_avoid': '최적화 · 매도 날 피할 종목', 'ks_hold': '최적화 · 매도 날 버틸 종목'}
ACT = {'long': '산다', 'sell': '보유분 팔았다 되사기'}
TECH = {'fo': '야간선물·간밤 미국(09:00→11:00)', 'ks': '매수·매도 최적화(09:00→15:15)'}
WIN = {'fo': (0, 1), 'ks': (0, 2)}  # 가격 칸: 0 = 09:00, 1 = 11:00, 2 = 15:15
LISTS = {k: dict(codes=[t['code'] for t in RES['lists'][k]['top']], oos=RES['lists'][k].get('oos', {}).get('picked', [])) for k in SPEC}
NEED = sorted({c for v in LISTS.values() for c in v['codes'] + v['oos']})

# ---------------- 가격: 분봉 묶음(종목을 고른 기간) + 고른 뒤
days, src, PX = [], [], {c: [] for c in NEED}
EX = {'069500': [], '114800': []}
for fn in sorted(glob.glob(os.path.join(A.lead, '20*', '*.npz'))):
    z = np.load(fn, allow_pickle=False)
    d8 = str(z['date']); d = f'{d8[:4]}-{d8[4:6]}-{d8[6:]}'
    ti = {int(x): i for i, x in enumerate(z['t'])}
    if not all(k in ti for k in (900, 1100, 1515)): continue  # 앞 분석과 같은 날만
    ci = {str(c): j for j, c in enumerate(z['codes'])}
    op, nb = z['op'], z['nbar']
    days.append(d); src.append('lead')
    for c in NEED:
        j = ci.get(c)
        v = [float(op[j, ti[s]]) for s in (900, 1100, 1515)] if j is not None and nb[j] >= 200 else [np.nan] * 3
        PX[c].append([x if x > 0 else np.nan for x in v])
    ec = [str(c) for c in z['etf_codes']]; eop = z['etf_op']  # 한 번만 풀어 읽음
    for e in EX:
        v = [float(eop[ec.index(e), ti[s]]) for s in (900, 1100, 1515)] if e in ec else [np.nan] * 3
        EX[e].append([x if x > 0 else np.nan for x in v])
LEAD_LAST = days[-1]
check = json.load(open(A.check, encoding='utf-8')) if A.check and os.path.exists(A.check) else None
if A.after and os.path.exists(A.after):
    af = pd.read_csv(A.after, dtype={'code': str, 'date': str})
    for d in sorted(set(af['date'])):
        if d <= LEAD_LAST: continue
        g = af[af['date'] == d].set_index('code')
        if not all(e in g.index and np.isfinite(g.loc[e, ['p900', 'p1100', 'p1515']].astype(float)).all() for e in EX): continue
        days.append(d); src.append('after')
        for c in NEED:
            if c in g.index and g.loc[c, 'nbar_naver'] >= 200:
                PX[c].append([float(g.loc[c, k]) if pd.notna(g.loc[c, k]) else np.nan for k in ('p900', 'p1100', 'p1515')])
            else: PX[c].append([np.nan] * 3)
        for e in EX: EX[e].append([float(g.loc[e, k]) for k in ('p900', 'p1100', 'p1515')])
PX = {c: np.array(v, dtype=float) for c, v in PX.items()}
EX = {e: np.array(v, dtype=float) for e, v in EX.items()}
DAYS = np.array(days); SRC = np.array(src); D = len(days)
DIR = {'fo': np.array([fo_dir(d) for d in days]), 'ks': np.array([ks_dir(d) for d in days])}
INS = SRC == 'lead'


def quarter(d): return f'{d[:4]}-{(int(d[5:7]) - 1) // 3 + 1}분기'


# ---------------- 거래 만들기
def trade(code, tech, action, i):
    a, b = WIN[tech]; pin, pout = PX[code][i, a], PX[code][i, b]
    return ret_long(pin, pout) if action == 'long' else ret_sell_rebuy(pin, pout)


def etf_trade(tech, side, i):
    a, b = WIN[tech]; e = EX['069500' if side == 1 else '114800']
    return ret_long(e[i, a], e[i, b], etf=True)


def mkt_raw(tech, i):
    a, b = WIN[tech]; e = EX['069500']
    return (e[i, b] / e[i, a] - 1) * 100


def met(r, e=None):
    r = np.asarray(r, float); ok = np.isfinite(r); r = r[ok]
    out = dict(n=int(len(r)))
    if not len(r): return out
    cum = np.cumsum(r); peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    mdd = float(np.max(peak - cum))
    out.update(mean=round(float(r.mean()), 3), sum=round(float(r.sum()), 2), won=int(round(r.sum() * 10000)),
               win=round(float(np.mean(r > 0) * 100), 1), worst=round(float(r.min()), 2), best=round(float(r.max()), 2),
               mdd=round(mdd, 2), mdd_won=int(round(mdd * 10000)),
               t=round(float(r.mean() / (r.std(ddof=1) / math.sqrt(len(r)))), 2) if len(r) > 2 and r.std(ddof=1) > 0 else None)
    if e is not None:
        e = np.asarray(e, float)[ok]; m = np.isfinite(e)
        if m.any():
            out.update(etf_n=int(m.sum()), etf_mean=round(float(e[m].mean()), 3), etf_sum=round(float(e[m].sum()), 2),
                       etf_won=int(round(e[m].sum() * 10000)), etf_win=round(float(np.mean(e[m] > 0) * 100), 1),
                       diff_sum=round(float((r[m] - e[m]).sum()), 2), diff_won=int(round((r[m] - e[m]).sum() * 10000)),
                       beat=round(float(np.mean(r[m] > e[m]) * 100), 1))
    return out


trades, baskets, prow, srow = [], [], [], []
summary = dict(built=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M'), lead_first=days[0], lead_last=LEAD_LAST,
               after_days=[d for d, s in zip(days, src) if s == 'after'], cost=dict(stock=cs, etf=ce),
               naver_check=check, lists={})


def basket_series(codes, tech, side, action, idx):
    """idx 날마다 목록 종목을 100만원 나눠 같은 금액씩(있는 종목만) → 하루 수익률"""
    out = []
    for i in idx:
        rs = [trade(c, tech, action, i) for c in codes]
        rs = [x for x in rs if np.isfinite(x)]
        out.append((i, float(np.mean(rs)) if rs else np.nan, len(rs)))
    return out


for key, (tech, mside, mact, oact) in SPEC.items():
    codes = LISTS[key]['codes']
    res = dict(label=LABEL[key], tech=TECH[tech], codes=[[c, NAME.get(c, '')] for c in codes], sides={})
    for which, side, act in (('main', mside, mact), ('opp', -mside, oact)):
        sd_all = np.where(DIR[tech] == side)[0]
        sd_in = sd_all[INS[sd_all]]; sd_af = sd_all[~INS[sd_all]]
        k = len(sd_in); cut = int(math.ceil(0.6 * k))
        bs = basket_series(codes, tech, side, act, sd_all)
        bmap = {i: (r, n) for i, r, n in bs}
        er = {i: etf_trade(tech, side, i) for i in sd_all}
        for i, r, n in bs:
            baskets.append(dict(list=key, label=LABEL[key], side=which, action=ACT[act], date=DAYS[i], part='분봉 기간' if INS[i] else '고른 뒤',
                                n_stocks=n, basket=round(r, 4) if np.isfinite(r) else None,
                                etf=round(er[i], 4) if np.isfinite(er[i]) else None, kodex200_raw=round(mkt_raw(tech, i), 4)))
            for c in codes:
                x = trade(c, tech, act, i)
                if np.isfinite(x):
                    a, b = WIN[tech]
                    trades.append(dict(list=key, side=which, date=DAYS[i], part='분봉 기간' if INS[i] else '고른 뒤', code=c, name=NAME.get(c, ''),
                                       action=ACT[act], p_in=PX[c][i, a], p_out=PX[c][i, b], ret=round(x, 4), src=SRC[i]))

        def per(idx, ptype, pname, codes_=None):
            if codes_ is None:
                r = [bmap[i][0] for i in idx]
            else:
                r = [x for _, x, _ in basket_series(codes_, tech, side, act, idx)]
            m = met(r, [er[i] for i in idx])
            m.update(signal_days=int(len(idx)), mkt_raw=round(float(np.nanmean([mkt_raw(tech, i) for i in idx])), 3) if len(idx) else None)
            prow.append(dict(list=key, label=LABEL[key], side=which, action=ACT[act], ptype=ptype, period=pname, **m))
            return m

        sres = dict(signal_days_in=int(k), signal_days_after=int(len(sd_af)), action=ACT[act],
                    etf='KODEX 200' if side == 1 else 'KODEX 인버스')
        sres['all_in'] = per(sd_in, '전체', '분봉 기간(종목을 고른 기간)')
        af_name = f'고른 뒤({DAYS[sd_af[0]][5:]}~{DAYS[sd_af[-1]][5:]})' if len(sd_af) else '고른 뒤(없음)'
        sres['after'] = per(sd_af, '고른 뒤', af_name)
        sres['front'] = per(sd_in[:cut], '앞뒤', '앞 60% 신호 날')
        sres['back'] = per(sd_in[cut:], '앞뒤', '뒤 40% 신호 날')
        if which == 'main' and LISTS[key]['oos']:
            sres['oos'] = per(sd_in[cut:], '정직한 점검', '앞 60%로만 고른 목록의 뒤 40%', LISTS[key]['oos'])
            sres['oos_codes'] = [[c, NAME.get(c, '')] for c in LISTS[key]['oos']]
        q = {}
        for qn in sorted({quarter(DAYS[i]) for i in sd_in}):
            q[qn] = per(np.array([i for i in sd_in if quarter(DAYS[i]) == qn]), '분기', qn)
        sres['quarters'] = q
        mo = {}
        for mn in sorted({DAYS[i][:7] for i in sd_in}):
            mo[mn] = per(np.array([i for i in sd_in if DAYS[i][:7] == mn]), '달', mn)
        sres['months'] = mo
        # 종목별(100만원씩)
        st = []
        for c in codes:
            for part, idx in (('분봉 기간', sd_in), ('고른 뒤', sd_af)):
                r = [trade(c, tech, act, i) for i in idx]
                m = met(r, [er[i] for i in idx])
                srow.append(dict(list=key, label=LABEL[key], side=which, action=ACT[act], part=part, code=c, name=NAME.get(c, ''), **m))
                if part == '분봉 기간': st.append(dict(code=c, name=NAME.get(c, ''), **m))
        sres['stocks'] = st
        res['sides'][which] = sres
        print(key, which, ACT[act], 'days', k, '+', len(sd_af), '| basket', sres['all_in'].get('mean'), sres['all_in'].get('sum'),
              'etf', sres['all_in'].get('etf_sum'), '| after', sres['after'].get('sum'), sres['after'].get('etf_sum'),
              '| oos', sres.get('oos', {}).get('sum'), sres.get('oos', {}).get('etf_sum'))
    summary['lists'][key] = res

json.dump(summary, open(os.path.join(A.out, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
pd.DataFrame(prow).to_csv(os.path.join(A.out, 'periods.csv'), index=False, encoding='utf-8-sig')
pd.DataFrame(srow).to_csv(os.path.join(A.out, 'stocks.csv'), index=False, encoding='utf-8-sig')
pd.DataFrame(trades).to_csv(os.path.join(A.out, 'trades.csv'), index=False, encoding='utf-8-sig')
pd.DataFrame(baskets).to_csv(os.path.join(A.out, 'baskets.csv'), index=False, encoding='utf-8-sig')
print('done', D, 'days (lead', int(INS.sum()), '+ after', int((~INS).sum()), ')')

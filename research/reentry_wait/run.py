#!/usr/bin/env python3
"""재진입 조합 '산 뒤 기다리는 날(지금 10거래일)' 다시 검증(2026-12-02 사용자 요청 "진행").
대시보드 재진입 조합(pkg/reproduce.py reentry)과 같은 규칙에서 기다리는 날 W 만 바꿔 본다. 다른 조건(10일선<104일선 재매도, RSI14>60 재매수,
엄격형 매도·매수 신호)은 그대로, 그리고 104일선·RSI 기준을 조금 흔들어 W 결과가 우연인지도 본다.
매매: 판단 다음 날 시가, 한쪽 0.15%(왕복 0.3%). 성적: 수익·최대 낙폭·매매 수·판단 정확도(그날 보유/현금이 사후 큰 흐름 상승/하락과 맞은 비율, 코스피 10% 전환 기준).
고르기: (1) 2015~2023 로 고르고 2024~2026 확인 (2) 해마다 그 전 해까지로 고르는 걷기 검증(2019~). 결과는 out/ 아래 표와 REPORT.md. 난수 없음."""
import os, sys, json
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'pkg'))
import reproduce as R

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), 'out'); os.makedirs(OUT, exist_ok=True)
D = R.load(os.path.join(ROOT, 'data', '통합_원자료.xlsx'))
K = D['K'][['open', 'close']].dropna(); K = K[K.index >= '2015-01-02']; c, o = K.close, K.open; idx = c.index; T = len(c)
S = R.signal_series(D)
sell = S[('매도', '엄격형')].reindex(idx).fillna(False).values.astype(bool); buy = S[('매수', '엄격형')].reindex(idx).fillna(False).values.astype(bool)
d = c.diff(); g = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean(); l = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean(); rsi = (100 - 100 / (1 + g / l)).values
FEE = 0.0015
# 사후 큰 흐름(10% 전환, 판단 정확도용)
piv = R.zigzag(c, 0.10); leg = pd.Series(np.nan, index=idx)
pts = list(piv) + [((c[piv[-1][0]:].idxmin(), 'T') if piv[-1][1] == 'P' else (c[piv[-1][0]:].idxmax(), 'P'))]
for (d1, t1), (d2, t2) in zip(pts[:-1], pts[1:]): leg[d1:d2] = 1 if t1 == 'T' else 0
leg = leg.values


def sim(W, ml=104, rth=60, ms=10):
    s10, sl = c.rolling(ms).mean(), c.rolling(ml).mean(); rs = ((~(s10 > sl)) & s10.notna() & sl.notna()).values; rb = rsi > rth
    pos, reason, since = 1, 0, 0; P = np.zeros(T, int)
    for t in range(T):
        if t > 0: since += 1
        if pos == 1:
            if sell[t]: pos, reason, since = 0, 1, 0
            else:
                if buy[t]: reason, since = 2, 0
                if reason in (0, 2, 3) and since >= W and not buy[t] and rs[t]: pos, reason, since = 0, 4, 0
        else:
            if buy[t]: pos, reason, since = 1, 2, 0
            else:
                if sell[t]: reason, since = 1, 0
                if reason in (1, 4) and not sell[t] and rb[t]: pos, reason, since = 1, 3, 0
        P[t] = pos
    # 다음 날 시가 매매: t 종가에 정한 P[t] 가 t+1 시가부터 적용
    r = np.zeros(T)
    for t in range(1, T):
        prev, now = P[t - 2] if t >= 2 else 1, P[t - 1]          # t 날 시가에 바뀌는 포지션 = P[t-1]
        if prev == now: r[t] = (c.iloc[t] / c.iloc[t - 1] - 1) if now else 0
        elif now == 1: r[t] = (c.iloc[t] / o.iloc[t] - 1) - FEE                 # 시가에 사서 종가까지
        else: r[t] = (o.iloc[t] / c.iloc[t - 1] - 1) - FEE                      # 전날 종가에서 시가에 팜
    held = pd.Series(np.r_[1, P[:-1]], index=idx)                               # 그날 들고 있던 것(정확도용)
    return pd.Series(r, index=idx), held, pd.Series(P, index=idx)


def stats(r, held, a, b):
    rr = r[a:b]; eq = (1 + rr).cumprod(); h = held[a:b]; lg = pd.Series(leg, index=idx)[a:b]; ok = lg.notna()
    return dict(ret=round((eq.iloc[-1] - 1) * 100, 1), mdd=round(((eq / eq.cummax()) - 1).min() * 100, 1),
                trades=int((h.diff().abs() > 0).sum()), acc=round(((h[ok] == lg[ok]).mean()) * 100, 1))


WS = [0, 3, 5, 7, 10, 12, 15, 18, 20, 25, 30, 40, 60]
PER = {'2015~2023': ('2015', '2023'), '2024~2026': ('2024', '2026'), '2026': ('2026', '2026'), '전체': ('2015', '2026')}
rows, cache = [], {}
for ml in (80, 104, 130):
    for rth in (55, 60, 65):
        for W in WS:
            r, h, P = sim(W, ml, rth); cache[(W, ml, rth)] = (r, h, P)
            row = dict(W=W, ma_long=ml, rsi=rth, now=('보유' if P.iloc[-1] else '현금'))
            for k, (a, b) in PER.items():
                for m, v in stats(r, h, a, b).items(): row[f'{k}_{m}'] = v
            rows.append(row)
G = pd.DataFrame(rows); G.to_csv(os.path.join(OUT, 'grid.csv'), index=False)
base = G[(G.ma_long == 104) & (G.rsi == 60)].reset_index(drop=True)
prev_end = lambda a: c.iloc[0] if a == '2015' else c[:str(int(a) - 1)].iloc[-1]   # 그 기간 바로 앞 날 종가
bh = {k: round((c[:b].iloc[-1] / prev_end(a) - 1) * 100, 1) for k, (a, b) in PER.items()}
# 1) 2015~2023 로 고르기
pick_ret = int(base.loc[base['2015~2023_ret'].idxmax(), 'W']); pick_acc = int(base.loc[base['2015~2023_acc'].idxmax(), 'W'])
# 2) 걷기 검증: 해마다 그 전 해까지(2015~)의 수익으로 W 를 골라 그 해에 씀
wf, wf_ret = [], []
for y in range(2019, int(idx[-1].year) + 1):
    best = max(WS, key=lambda W: stats(*cache[(W, 104, 60)][:2], '2015', str(y - 1))['ret'])
    r = cache[(best, 104, 60)][0][str(y)]; r10 = cache[(10, 104, 60)][0][str(y)]
    wf.append(dict(year=y, picked_W=best, ret_picked=round(((1 + r).prod() - 1) * 100, 1), ret_W10=round(((1 + r10).prod() - 1) * 100, 1),
                   ret_kospi=round((c[str(y)].iloc[-1] / c[:str(y - 1)].iloc[-1] - 1) * 100, 1)))
WF = pd.DataFrame(wf); WF.to_csv(os.path.join(OUT, 'walkforward.csv'), index=False)
cum = lambda s: round((np.prod(1 + s / 100) - 1) * 100, 1)
# 3) 흔들기: 104일선·RSI 를 바꿔도 W 순위가 비슷한지(9개 조합에서 2015~2023 수익 1위 W)
rob = G.loc[G.groupby(['ma_long', 'rsi'])['2015~2023_ret'].idxmax(), ['ma_long', 'rsi', 'W']]
# 4) 이번 12/1 재매도: W 별 지금 상태
L = ['# 재진입 조합 — 기다리는 날 다시 검증', '', f'자료 {idx[0].date()} ~ {idx[-1].date()} · 매매 = 판단 다음 날 시가, 왕복 0.3% · 다른 조건은 대시보드와 같음(10일선<104일선 재매도, RSI14>60 재매수)', '',
     '## 기다리는 날별 성적(104일선·RSI 60 그대로)', '', '| 기다리는 날 | 2015~2023 수익 | 낙폭 | 정확도 | 2024~2026 수익 | 낙폭 | 정확도 | 2026 수익 | 매매(전체) | 지금 |', '|---|---|---|---|---|---|---|---|---|---|']
for _, x in base.iterrows():
    L.append(f"| {x.W}일{' (지금)' if x.W == 10 else ''} | {x['2015~2023_ret']:+.0f}% | {x['2015~2023_mdd']:.0f}% | {x['2015~2023_acc']:.1f}% | {x['2024~2026_ret']:+.0f}% | {x['2024~2026_mdd']:.0f}% | {x['2024~2026_acc']:.1f}% | {x['2026_ret']:+.0f}% | {x['전체_trades']} | {x.now} |")
L += [f"| 그냥 보유 | {bh['2015~2023']:+.0f}% | | | {bh['2024~2026']:+.0f}% | | | {bh['2026']:+.0f}% | | |", '',
      f'## 고르기', '', f'- 2015~2023 수익 1위: **{pick_ret}일** / 정확도 1위: **{pick_acc}일**', '',
      '## 걷기 검증(해마다 그 전 해까지 수익 1위 W 를 그 해에 씀)', '', '| 해 | 고른 W | 그 해 수익 | 10일 고정 | 코스피 |', '|---|---|---|---|---|']
L += [f'| {w.year} | {w.picked_W}일 | {w.ret_picked:+.1f}% | {w.ret_W10:+.1f}% | {w.ret_kospi:+.1f}% |' for w in WF.itertuples()]
L += [f'| 합계 | | {cum(WF.ret_picked)}% | {cum(WF.ret_W10)}% | {cum(WF.ret_kospi)}% |', '', '## 흔들기(장기선·RSI 를 바꿔도 같은 W 가 1위인지, 2015~2023 수익 기준)', '',
      '| 장기선 | RSI | 1위 W |', '|---|---|---|'] + [f'| {x.ma_long}일 | {x.rsi} | {x.W}일 |' for x in rob.itertuples()]
open(os.path.join(OUT, 'REPORT.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n')
json.dump(dict(pick_ret=pick_ret, pick_acc=pick_acc, wf_picked=cum(WF.ret_picked), wf_10=cum(WF.ret_W10), last=str(idx[-1].date())), open(os.path.join(OUT, 'summary.json'), 'w'), ensure_ascii=False)
print('\n'.join(L))

# -*- coding: utf-8 -*-
"""선물옵션 KRX 로그인 자료 대체 시험 2(2026-12-05, U-1201-1 검토 — fosrc_probe.py 다음).

월물 옵션 행사가별 값을 한국투자 '종목별 현재가'로 하나씩 받으면 KRX 수집값(opt_chainx_daily)과 같은지,
그리고 KRX 와 같은 범위(가까운 결제월 4개·기초자산 ±25%)·KRX 공표 풋콜(월물 전 종목)을 채우려면 하루 몇 번 불러야 하는지 센다.
KRX 로그인은 하지 않고 한국투자 조회만 한다. 저장하지 않고 로그만 남긴다('@@ ' 줄).
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS, opt_board, opt_now, weekly_codes  # noqa: E402

DV = '_deriv/deriv/data'
DS = '2026-12-04'
SPOT = 812.65


def say(tag, **kw):
    print('@@ ' + json.dumps(dict(tag=tag, **kw), ensure_ascii=False, default=str)[:6000], flush=True)


def n_(v):
    try:
        s = str(v).replace(',', '').strip()
        return float(s) if s not in ('', '-', 'nan', 'None') else float('nan')
    except Exception:
        return float('nan')


cx = pd.read_csv(os.path.join(DV, 'opt_chainx_daily.csv.gz'), dtype=str, low_memory=False)
c12 = cx[cx['날짜'] == DS].copy()
for c in ('K', 'vol', 'oi', 'close'): c12[c] = c12[c].map(n_)
yms4 = sorted(c12['ym'].unique())

WK = weekly_codes()
om = [x for x in WK if x[0] == 'om']
exps = sorted({x[4] for x in om})
cnt = {e: sum(1 for x in om if x[4] == e) for e in exps}
band = {e: sum(1 for x in om if x[4] == e and SPOT * 0.75 <= x[3] <= SPOT * 1.25) for e in exps}
say('월물 종목 수', 결제월=exps, 전체=cnt, 기초자산25pct안=band, 가까운4개_25pct안=sum(band[e] for e in exps[:4]), 전체_합=len(om), 기존표_결제월=yms4)

k = KIS(gap=0.12)
if not k.ok():
    say('키', ok=False); sys.exit(0)

# 1) 시세판에서 거래량만 달랐던 행 보기(1차 시험 4행)
calls, puts = opt_board(k, yms4[0])
b = pd.DataFrame([dict(cp=cp, ym=yms4[0], K=n_(x.get('acpr')), vol_b=n_(x.get('acml_vol')), oi_b=n_(x.get('hts_otst_stpl_qty'))) for cp, rows in (('C', calls), ('P', puts)) for x in rows])
j = b.merge(c12, on=['cp', 'ym', 'K'], how='inner')
say('시세판 거래량 다른 행', 행=j[j['vol'] != j['vol_b']][['cp', 'ym', 'K', 'vol', 'vol_b', 'oi', 'oi_b']].to_dict('records'))

# 2) 종목별 현재가로 월물 받기: 가장 가까운 결제월 ±8%(전부) + 둘째 결제월 ±5%(전부) + 넷째 결제월 ±3%
plan = []
for e, w in ((exps[0], 0.08), (exps[1], 0.05), (exps[3] if len(exps) > 3 else exps[-1], 0.03)):
    plan += [x for x in om if x[4] == e and abs(x[3] - SPOT) <= SPOT * w]
recs = []
for kd, sc, cp, K, ex in plan:
    q = opt_now(k, sc)
    recs.append(dict(cp=cp, ym=ex, K=K, code=sc, oi_k=q.get('oi'), vol_k=q.get('vol'), cur_k=q.get('cur'), iv_k=q.get('iv'), msg=q.get('msg')))
r = pd.DataFrame(recs)
jj = r.merge(c12[['cp', 'ym', 'K', 'oi', 'vol', 'close']], on=['cp', 'ym', 'K'], how='left')
hit = int(jj['oi'].notna().sum())
eo = int((jj['oi'] == jj['oi_k']).sum()); ev = int((jj['vol'] == jj['vol_k']).sum())
ec = int(((jj['close'] == jj['cur_k']) | (jj['close'].isna() & (jj['vol'] == 0))).sum())
say('월물 종목별 대조', 부른_종목=len(r), 기존과_겹침=hit, 미결제_같음=eo, 거래량_같음=ev, 종가_같음=ec,
    결제월별={e: dict(n=int((jj['ym'] == e).sum()), 미결제_같음=int(((jj['ym'] == e) & (jj['oi'] == jj['oi_k'])).sum())) for e in sorted(jj['ym'].unique())},
    다른_보기=jj[(jj['oi'] != jj['oi_k']) | (jj['vol'] != jj['vol_k'])][['cp', 'ym', 'K', 'oi', 'oi_k', 'vol', 'vol_k', 'close', 'cur_k']].head(8).to_dict('records'),
    응답_보기=list(r['msg'].value_counts().head(3).to_dict().items()))
atm = jj[(jj['ym'] == exps[0])].assign(d=lambda x: (x['K'] - SPOT).abs()).sort_values('d').head(4)
say('등가격 내재변동성(한국투자)', 행=atm[['cp', 'K', 'iv_k']].to_dict('records'))
say('끝', 호출=k.calls, 오류=k.errors)

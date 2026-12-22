#!/usr/bin/env python3
"""관심 100칸 — 시험(2026-12-23 사용자 "매수 매도 최다거래 % 추가 표시 전 20거래일 일 평균 거래량 계산"): 수집 작업이 하루 한 번 하는
국내주식 기간별 시세(FHKST03010100) 조회를 넓은 기간(오늘 앞 140일)으로 해도 '가장 최근 날부터' 최대 100날이 오는지·acml_vol(누적 거래량)이 오는지 본다.
조회만(주문 없음, 웹소켓 없음) · 통합(UN)과 KRX(J) 두 번씩 두 종목 = 네 번."""
import os, sys
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from reach.kis import KIS
KST = timezone(timedelta(hours=9)); Q = '/uapi/domestic-stock/v1/quotations/'
d = datetime.now(KST).date(); z = d - timedelta(days=1); a = d - timedelta(days=140)
print('지금', datetime.now(KST).strftime('%Y-%m-%d %H:%M:%S KST'), '· 기간', a, '~', z)
k = KIS(gap=0.5)
for c in ('005930', '347850'):
    for mk in ('UN', 'J'):
        r = k.get(Q + 'inquire-daily-itemchartprice', 'FHKST03010100', {'FID_COND_MRKT_DIV_CODE': mk, 'FID_INPUT_ISCD': c, 'FID_INPUT_DATE_1': a.strftime('%Y%m%d'),
                  'FID_INPUT_DATE_2': z.strftime('%Y%m%d'), 'FID_PERIOD_DIV_CODE': 'D', 'FID_ORG_ADJ_PRC': '0'}, tries=1)
        xs = [x for x in (r.get('output2') or []) if isinstance(x, dict) and x.get('stck_bsop_date')]
        ds = [x['stck_bsop_date'] for x in xs]
        print(f'{c} {mk}: rt={r.get("rt_cd")} msg={r.get("msg1")} 날 {len(xs)} · 처음 {ds[:2]} · 끝 {ds[-2:]} · 줄 차례 {"최근 먼저" if ds and ds[0] > ds[-1] else "옛날 먼저"}')
        print('   최근 3날', [(x['stck_bsop_date'], x.get('acml_vol'), x.get('acml_tr_pbmn')) for x in sorted(xs, key=lambda x: x['stck_bsop_date'])[-3:]])
        v20 = [float(x.get('acml_vol') or 0) for x in sorted(xs, key=lambda x: x['stck_bsop_date'])[-20:]]
        print(f'   전 20거래일 하루 평균 거래량 {sum(v20) / len(v20):,.0f}주' if v20 else '   거래량 없음', '· 필드', sorted(xs[0]) if xs else None)

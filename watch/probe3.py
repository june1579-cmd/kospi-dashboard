#!/usr/bin/env python3
"""관심 100칸 — 시험 3: 당일 분봉(FHKST03010200) J·UN 이 ETF·NXT 아닌 종목에서 어떻게 오는지(조회만)"""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from reach.kis import KIS
k = KIS(gap=0.5)
for code in ('069500', '035720', '005930'):
    for mkt in ('J', 'UN'):
        r = k.get('/uapi/domestic-stock/v1/quotations/inquire-time-itemchartprice', 'FHKST03010200', {'FID_ETC_CLS_CODE': '', 'FID_COND_MRKT_DIV_CODE': mkt, 'FID_INPUT_ISCD': code, 'FID_INPUT_HOUR_1': '100000', 'FID_PW_DATA_INCU_YN': 'N'}, tries=2)
        o2 = r.get('output2') or []
        print(code, mkt, r.get('rt_cd'), len(o2), [(x.get('stck_bsop_date'), x.get('stck_cntg_hour'), x.get('stck_prpr'), x.get('cntg_vol')) for x in o2[:3]], '…', [(x.get('stck_cntg_hour'), x.get('stck_prpr')) for x in o2[-2:]])
        print('   output1', json.dumps(r.get('output1'), ensure_ascii=False)[:300])

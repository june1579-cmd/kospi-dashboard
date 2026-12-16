#!/usr/bin/env python3
"""선물 월물 시세의 누적 거래대금 단위 확인(로그만, 저장 없음) — 평균 체결가 = 거래대금 ÷ (거래량 × 25만원)를 실시간으로 낼 수 있는지. 키는 환경변수로만 읽고 찍지 않는다."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS
k = KIS(gap=0.6)
for c in ('A01703', 'A01706'):
    r = k.get('/uapi/domestic-futureoption/v1/quotations/inquire-price', 'FHMIF10000000', {'FID_COND_MRKT_DIV_CODE': 'F', 'FID_INPUT_ISCD': c}, tries=2)
    o = r.get('output1') or {}
    if isinstance(o, list): o = o[0] if o else {}
    keep = {x: o.get(x) for x in o if any(s in x for s in ('prpr', 'vol', 'pbmn', 'otst', 'hgpr', 'lwpr', 'oprc'))}
    print(c, r.get('rt_cd'), json.dumps(keep, ensure_ascii=False))
    v, a, p = float(o.get('acml_vol') or 0), float(o.get('acml_tr_pbmn') or 0), float(o.get('futs_prpr') or 0)
    for u, nm in ((1, '원'), (1e3, '천원'), (1e6, '백만원')):
        if v: print(f'   단위가 {nm}이면 평균가 {a * u / v / 250000:.2f} (현재가 {p})')
print('끝')

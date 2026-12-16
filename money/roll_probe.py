#!/usr/bin/env python3
"""선물 롤오버 자료 시험 3차(로그만, 저장 없음) — 2026-12-16 사용자 요청 "선물 롤오버 물량 투자자별 분리, 평균가 표시".
① KRX 공개 API 의 스프레드·월물 줄에 거래대금(평균가를 낼 수 있는지) ② 한국투자 선물 투자자별에 매수·매도 수량·금액이 따로 있는지(투자자별 평균가)
③ 투자자별 일별(과거)이 선물에도 되는지 ④ 스프레드만의 투자자별 자료가 되는 코드가 있는지. 키는 환경변수로만 읽고 찍지 않는다."""
import os, sys, json, datetime as dt, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS
KST = dt.timezone(dt.timedelta(hours=9)); print('시각', dt.datetime.now(KST).strftime('%H:%M:%S'))
print('■ ① KRX 공개 API fut_bydd_trd — 코스피200 선물 줄(스프레드 포함)')
for d in ('20261208', '20261209', '20261210'):
    try:
        js = requests.get('https://data-dbg.krx.co.kr/svc/apis/drv/fut_bydd_trd', params={'basDd': d}, headers={'AUTH_KEY': os.environ.get('KRX_API_KEY', ''), 'User-Agent': 'Mozilla/5.0'}, timeout=40).json()
        rows = [x for x in (js or {}).get('OutBlock_1') or [] if '코스피200' in str(x.get('PROD_NM', '')) and '미니' not in str(x.get('PROD_NM', '')) and ('202612' in str(x.get('ISU_NM')) or '202703' in str(x.get('ISU_NM')))]
        print(' ', d, '줄', len(rows))
        for x in rows: print('    ', json.dumps(x, ensure_ascii=False)[:520])
    except Exception as e: print('  실패', d, type(e).__name__, str(e)[:100])
k = KIS(gap=0.6); Q = '/uapi/domestic-stock/v1/quotations/'
def first(r):
    o = r.get('output'); return (o[0] if o else {}) if isinstance(o, list) else (o or {})
print('■ ② 한국투자 선물 투자자별(시세) K2I/F001 — 받은 칸 전부')
r = k.get(Q + 'inquire-investor-time-by-market', 'FHPTJ04030000', {'FID_INPUT_ISCD': 'K2I', 'FID_INPUT_ISCD_2': 'F001'}, tries=2); print('  ', r.get('rt_cd'), r.get('msg1')); print('  ', json.dumps(first(r), ensure_ascii=False)[:2600])
print('■ ④ 스프레드·월물만의 투자자별 — 코드 짐작')
for a, b in (('K2I', 'F002'), ('K2I', 'F003'), ('K2I', 'FS01'), ('K2I', 'SP01'), ('K2I', 'S001'), ('K2S', 'F001'), ('K2I', 'F101'), ('SPR', 'F001'), ('K2I', 'FSP1'), ('WKI', 'F001'), ('MKI', 'F001')):
    r = k.get(Q + 'inquire-investor-time-by-market', 'FHPTJ04030000', {'FID_INPUT_ISCD': a, 'FID_INPUT_ISCD_2': b}, tries=1); o = first(r)
    print(f'  {a}/{b} → {r.get("rt_cd")} {str(r.get("msg1", ""))[:28]} | 외국인 순 {o.get("frgn_ntby_qty")} 매수 {o.get("frgn_shnu_vol")} 매도 {o.get("frgn_seln_vol")}', flush=True)
print('■ ③ 투자자별 일별(과거) — 선물')
for div, a, b in (('U', 'K2I', 'F001'), ('F', 'K2I', 'F001'), ('U', 'KSP', '0001')):
    for d in ('20261210',):
        r = k.get(Q + 'inquire-investor-daily-by-market', 'FHPTJ04040000', {'FID_COND_MRKT_DIV_CODE': div, 'FID_INPUT_ISCD': b, 'FID_INPUT_DATE_1': d, 'FID_INPUT_ISCD_1': a, 'FID_INPUT_DATE_2': d, 'FID_INPUT_ISCD_2': b}, tries=1)
        o = r.get('output') or []; print(f'  {div} {a}/{b} {d} → {r.get("rt_cd")} {str(r.get("msg1", ""))[:28]} 줄 {len(o) if isinstance(o, list) else 1}'); print('    ', json.dumps(o[0] if isinstance(o, list) and o else o, ensure_ascii=False)[:1500])
print('끝')

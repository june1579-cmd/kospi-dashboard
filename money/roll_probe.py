#!/usr/bin/env python3
"""선물 롤오버 자료 시험 4차(로그만, 저장 없음) — KRX 공개 API 의 코스피200 선물 스프레드 줄에 가격·거래대금이 있는지. 키는 환경변수로만 읽고 찍지 않는다."""
import os, json, requests
for d in ('20261204', '20261207', '20261208', '20261209', '20261210', '20261215'):
    try:
        js = requests.get('https://data-dbg.krx.co.kr/svc/apis/drv/fut_bydd_trd', params={'basDd': d}, headers={'AUTH_KEY': os.environ.get('KRX_API_KEY', ''), 'User-Agent': 'Mozilla/5.0'}, timeout=40).json()
        rows = [x for x in (js or {}).get('OutBlock_1') or [] if str(x.get('PROD_NM', '')) == '코스피200 선물' and 'SP' in str(x.get('ISU_NM'))]
        print(d, '스프레드 줄', len(rows))
        for x in rows[:4]: print('   ', json.dumps(x, ensure_ascii=False)[:520])
    except Exception as e: print('실패', d, type(e).__name__, str(e)[:100])
print('끝')

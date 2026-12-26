# 삼성전자 주식선물 1분봉 조회 시험(2026-12-26 — 모의투자 연구소 '10시 이후 선물' 등록 준비, 사용자 요청). 로그로만 확인하고 저장하지 않는다. 키는 Secrets 이름으로만.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS
from reach.bars import fut_bars, stock_bars, FQ

import socket
try: socket.create_connection(('openapi.koreainvestment.com', 9443), timeout=6).close()
except Exception as e: print('이 러너는 한국투자에 못 붙음 — 바로 끝냄:', repr(e)[:80]); sys.exit(3)
k = KIS(gap=0.3)
if not k.ok(): print('키 없음'); sys.exit(0)


def show(tag, rows):
    if rows is None: print(tag, '→ 응답 오류(None)'); return
    if not rows: print(tag, '→ 0봉'); return
    v = sum(r[5] or 0 for r in rows); print(tag, f'→ {len(rows)}봉 · {rows[0][0]}~{rows[-1][0]} · 첫 {rows[0][1:5]} · 끝 {rows[-1][1:5]} · 거래량 {v:,.0f}')
    for t in ('084500', '090000', '100000', '100100', '152000', '153400', '154500'):
        x = [r for r in rows if r[0] == t]
        if x: print('    ', t, x[0][1:])


for mkt in ('JF',):
    r = k.get(FQ, 'FHKIF03020200', {'FID_COND_MRKT_DIV_CODE': mkt, 'FID_INPUT_ISCD': 'A11701', 'FID_HOUR_CLS_CODE': '60', 'FID_PW_DATA_INCU_YN': 'Y',
                                   'FID_FAKE_TICK_INCU_YN': 'N', 'FID_INPUT_DATE_1': '20261224', 'FID_INPUT_HOUR_1': '154500'}, tries=4)
    o1 = r.get('output1') or {}; o2 = r.get('output2') or []
    print(f'[{mkt}] rt_cd {r.get("rt_cd")} · {r.get("msg_cd")} · {str(r.get("msg1"))[:60]} · output1 이름 {o1.get("hts_kor_isnm")} · output2 {len(o2)}줄', (sorted(o2[0].keys()) if o2 else ''))
    for code, ds in (('A11701', '20261224'), ('A11701', '20261214'), ('A11701', '20261211'), ('A11612', '20261210'), ('A11612', '20261204'), ('A11612', '20261127'), ('A11701', '20261127')):
        try: show(f'{mkt} {code} {ds}', fut_bars(k, code, ds, mkt, '154500', '084500'))
        except Exception as e: print(mkt, code, ds, '오류', repr(e)[:160])
show('주식 005930 20261224', stock_bars(k, '005930', '20261224', 'J', '153000', '090000'))
show('주식 005930 20261127', stock_bars(k, '005930', '20261127', 'J', '153000', '090000'))
print('호출', k.calls, '오류', k.errors)

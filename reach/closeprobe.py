# 삼성전자 1분봉의 마감 동시호가 봉(15:30)이 빠지는 날 시험(2026-12-26 — 모의투자 연구소 '10시 이후 선물', 2026-11-30 하루만 15:30 봉이 없이 받아짐). 로그로만 확인하고 저장하지 않는다.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS
from reach.bars import stock_bars, Q

import socket
try: socket.create_connection(('openapi.koreainvestment.com', 9443), timeout=6).close()
except Exception as e: print('이 러너는 한국투자에 못 붙음 — 바로 끝냄:', repr(e)[:80]); sys.exit(3)
k = KIS(gap=0.3)
if not k.ok(): print('키 없음'); sys.exit(0)


def page(code, ds, hh):
    r = k.get(Q, 'FHKST03010230', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_HOUR_1': hh, 'FID_INPUT_DATE_1': ds, 'FID_PW_DATA_INCU_YN': 'N', 'FID_FAKE_TICK_INCU_YN': ''}, tries=4)
    o2 = [x for x in (r.get('output2') or []) if x.get('stck_cntg_hour')]; same = [x for x in o2 if x.get('stck_bsop_date') == ds]
    ts = sorted(x['stck_cntg_hour'] for x in same); o1 = r.get('output1') or {}
    print(f'   한 쪽 {code} {ds} 끝시각 {hh}: rt_cd {r.get("rt_cd")} · 줄 {len(o2)} · 그날 것 {len(same)} · {ts[0] if ts else None}~{ts[-1] if ts else None} · 15:30 봉 {"있음" if "153000" in ts else "없음"} · 그날 종가(output1) {o1.get("stck_prpr")}')
    for x in same:
        if x['stck_cntg_hour'] >= '151800': print('      ', x['stck_cntg_hour'], x.get('stck_oprc'), x.get('stck_hgpr'), x.get('stck_lwpr'), x.get('stck_prpr'), x.get('cntg_vol'))


for code, ds in (('005930', '20261130'), ('005930', '20261201'), ('005930', '20261224'), ('000660', '20261130'), ('000660', '20261224'), ('035420', '20261130'), ('005380', '20261210')):
    a = stock_bars(k, code, ds, 'J', '153000', '090000'); b = stock_bars(k, code, ds, 'J', '153900', '090000')
    f = lambda r: None if r is None else (f'{len(r)}봉 · {r[0][0]}~{r[-1][0]} · 끝 봉 {r[-1]}' if r else '0봉')
    late = [x for x in (b or []) if x[0] > '152000']
    print(code, ds, '| 지금 방식(15:30 까지):', f(a)); print('      새 방식(15:39 까지):', f(b), '· 15:20 뒤 봉', [(x[0], x[4], x[5]) for x in late], '· 15:20 앞은 같음' if a is not None and b is not None and [x for x in a if x[0] <= '152000'] == [x for x in b if x[0] <= '152000'] else '· 15:20 앞이 다름!')
print('호출', k.calls, '오류', k.errors)

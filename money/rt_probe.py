#!/usr/bin/env python3
"""돈의 흐름 실시간 — 자료 경로 시험(로그만, 저장 안 함). 2026-12-03.
한국투자: 시장별 투자자매매동향(시세) 코스피·코스닥·선물, 프로그램 매매 종합(시간). 넥스트레이드: 당일 투자자별·세션별 거래대금이 장중에 나오는지."""
import datetime as dt, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS, num
KST = dt.timezone(dt.timedelta(hours=9))
def now(): return dt.datetime.now(KST).strftime('%H:%M:%S')
def show(tag, r):
    o = r.get('output') or r.get('output1') or {}
    n = len(o) if isinstance(o, list) else 1
    first = (o[0] if o else {}) if isinstance(o, list) else o
    print(f'[{now()}] {tag} → rt_cd {r.get("rt_cd")} {str(r.get("msg1", ""))[:40]} · 줄 {n} · 칸 {len(first)}', flush=True)
    if first: print('    ', json.dumps(first, ensure_ascii=False)[:1500], flush=True)
    if isinstance(o, list) and n > 1: print('    마지막 줄', json.dumps(o[-1], ensure_ascii=False)[:600], flush=True)
    for k2 in ('output2',):
        if r.get(k2): print('    output2', json.dumps(r[k2] if isinstance(r[k2], dict) else r[k2][:2], ensure_ascii=False)[:800], flush=True)

k = KIS(gap=0.4); Q = '/uapi/domestic-stock/v1/quotations/'
if not k.ok(): print('KIS 키 없음'); sys.exit(0)
for rnd in range(2):
    for a, b in (('KSP', '0001'), ('KSQ', '1001'), ('K2I', 'F001'), ('0001', '0001'), ('1001', '1001'), ('NXT', '0001'), ('KSP', 'S001')):
        show(f'투자자(시세) {a}/{b}', k.get(Q + 'inquire-investor-time-by-market', 'FHPTJ04030000', {'FID_INPUT_ISCD': a, 'FID_INPUT_ISCD_2': b}, tries=2))
    if rnd == 0: time.sleep(20)
d8 = dt.datetime.now(KST).strftime('%Y%m%d')
for a, b in (('KSP', '0001'), ('KSQ', '1001')):
    show(f'투자자(일별) {a}/{b}', k.get(Q + 'inquire-investor-daily-by-market', 'FHPTJ04040000', {'FID_COND_MRKT_DIV_CODE': 'U', 'FID_INPUT_ISCD': b, 'FID_INPUT_DATE_1': d8, 'FID_INPUT_ISCD_1': a, 'FID_INPUT_DATE_2': d8, 'FID_INPUT_ISCD_2': b}, tries=2))
for mk in ('K', 'Q'):
    for div in ('J', 'NX', 'UN'):
        show(f'프로그램 종합(시간) 시장 {mk} 구분 {div}', k.get(Q + 'comp-program-trade-today', 'FHPPG04600101', {'FID_COND_MRKT_DIV_CODE': div, 'FID_MRKT_CLS_CODE': mk, 'FID_SCTN_CLS_CODE': '', 'FID_INPUT_ISCD': '', 'FID_COND_MRKT_DIV_CODE1': '', 'FID_INPUT_HOUR_1': ''}, tries=2))
for code, nm in (('0001', '코스피'), ('1001', '코스닥')):
    show(f'지수 현재 {nm}', k.get(Q + 'inquire-index-price', 'FHPUP02100000', {'FID_COND_MRKT_DIV_CODE': 'U', 'FID_INPUT_ISCD': code}, tries=2))
for div in ('J', 'NX', 'UN'):
    show(f'삼성전자 현재가 구분 {div}', k.get(Q + 'inquire-price', 'FHKST01010100', {'FID_COND_MRKT_DIV_CODE': div, 'FID_INPUT_ISCD': '005930'}, tries=2))
    show(f'삼성전자 투자자 구분 {div}', k.get(Q + 'inquire-investor', 'FHKST01010900', {'FID_COND_MRKT_DIV_CODE': div, 'FID_INPUT_ISCD': '005930'}, tries=2))
print(f'KIS 호출 {k.calls} · 오류 {k.errors}', flush=True)

# 넥스트레이드 — 당일 값이 장중에 나오는지
try:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import after_market as am
    s = am.nxt_session()
    for ep, key in (('/dailyInfo/dailyInfoList.do', None), ('/itpc/itpcList.do', None)):
        js = am.nxt_post(s, ep, {'pageIndex': 1, 'pageUnit': 10, 'sortKey': 'AGG_DD', 'sortType': 'desc', 'scSecuGroup': 'STOCK', 'scBeginDe': (dt.datetime.now(KST) - dt.timedelta(days=5)).strftime('%Y%m%d'), 'scEndDe': d8})
        print(f'[{now()}] 넥스트레이드 {ep} 키 {list(js.keys()) if isinstance(js, dict) else type(js)}', flush=True)
        if isinstance(js, dict):
            for kk, v in js.items():
                if isinstance(v, list) and v: print('    ', kk, len(v), json.dumps(v[:2], ensure_ascii=False)[:900], flush=True)
                elif not isinstance(v, list): print('    ', kk, str(v)[:200], flush=True)
except Exception as e:
    print('넥스트레이드 시험 실패', repr(e)[:200], flush=True)

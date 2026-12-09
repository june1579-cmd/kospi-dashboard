#!/usr/bin/env python3
"""관심 100칸 — 자료 길 시험(2026-12-09). 조회만 한다(주문·계좌 없음). 키는 환경변수로만 읽고 찍지 않는다.
  ① 여러 종목 시세(FHKST11300006)에 호가 잔량 합계가 오는지(J·UN·NX)
  ② 호가(FHKST01010200) 10단계 합계 칸 이름(J·UN·NX)
  ③ 회원사(FHKST01010600) 외국계 합계 칸
  ④ 종목 투자자(FHKST01010900) 오늘 줄이 장중에 채워지는지
  ⑤ 당일 분봉(FHKST03010200) J·UN
  ⑥ 모의 키 웹소켓으로 호가·프로그램·체결 실시간 구독이 되는지(H0STASP0·H0UNASP0·H0NXASP0·H0STPGM0·H0UNCNT0) — 실전 키 웹소켓(지금판)은 건드리지 않는다
"""
import asyncio, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from reach.kis import KIS
Q = '/uapi/domestic-stock/v1/quotations/'


def show(title, r, n=1, keys_only=False):
    print('\n=====', title, '| rt_cd', r.get('rt_cd'), r.get('msg_cd'), str(r.get('msg1', ''))[:50])
    for part in ('output', 'output1', 'output2'):
        o = r.get(part)
        if o is None: continue
        rows = o if isinstance(o, list) else [o]
        print(f' [{part}] 줄 수 {len(rows)}')
        for x in rows[:n]:
            if isinstance(x, dict):
                print('  ' + (', '.join(x.keys()) if keys_only else json.dumps(x, ensure_ascii=False)[:2500]))


def rest():
    k = KIS(gap=0.3)
    codes = ['005930', '000660', '035420']
    for mkt in ('J', 'UN', 'NX'):
        p = {}
        for j, c in enumerate(codes, 1): p[f'FID_COND_MRKT_DIV_CODE_{j}'] = mkt; p[f'FID_INPUT_ISCD_{j}'] = c
        show(f'① 여러 종목 시세 {mkt}', k.get(Q + 'intstock-multprice', 'FHKST11300006', p, tries=2), n=2)
    for mkt in ('J', 'UN', 'NX'):
        r = k.get(Q + 'inquire-asking-price-exp-ccn', 'FHKST01010200', {'FID_COND_MRKT_DIV_CODE': mkt, 'FID_INPUT_ISCD': '005930'}, tries=2)
        show(f'② 호가 {mkt}', r)
    show('③ 회원사 J', k.get(Q + 'inquire-member', 'FHKST01010600', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': '005930'}, tries=2))
    show('③ 회원사 UN', k.get(Q + 'inquire-member', 'FHKST01010600', {'FID_COND_MRKT_DIV_CODE': 'UN', 'FID_INPUT_ISCD': '005930'}, tries=2))
    show('④ 종목 투자자 J', k.get(Q + 'inquire-investor', 'FHKST01010900', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': '005930'}, tries=2), n=2)
    show('④b 가집계 HHPTJ04160200', k.get(Q + 'investor-trend-estimate', 'HHPTJ04160200', {'MKSC_SHRN_ISCD': '005930'}, tries=2), n=6)
    show('④c 종목 프로그램 FHPPG04650101 J', k.get(Q + 'program-trade-by-stock', 'FHPPG04650101', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': '005930'}, tries=2), n=2)
    show('④d 종목 프로그램 FHPPG04650101 UN', k.get(Q + 'program-trade-by-stock', 'FHPPG04650101', {'FID_COND_MRKT_DIV_CODE': 'UN', 'FID_INPUT_ISCD': '005930'}, tries=2), n=2)
    hhmm = time.strftime('%H%M%S')
    for mkt in ('J', 'UN', 'NX'):
        r = k.get(Q + 'inquire-time-itemchartprice', 'FHKST03010200', {'FID_ETC_CLS_CODE': '', 'FID_COND_MRKT_DIV_CODE': mkt, 'FID_INPUT_ISCD': '005930', 'FID_INPUT_HOUR_1': hhmm, 'FID_PW_DATA_INCU_YN': 'N'}, tries=2)
        o2 = r.get('output2') or []
        print(f'\n===== ⑤ 당일 분봉 {mkt} rt_cd {r.get("rt_cd")} {str(r.get("msg1",""))[:40]} 줄 {len(o2)} 처음 {json.dumps(o2[:1], ensure_ascii=False)[:400]} 끝 {json.dumps(o2[-1:], ensure_ascii=False)[:200]}')
    print('\n호출', k.calls, '한도 초과', k.errors)


async def ws_mock():
    import requests, websockets
    key, sec = os.environ.get('KIS_MOCK_APP_KEY'), os.environ.get('KIS_MOCK_APP_SECRET')
    if not (key and sec): print('모의 키 없음'); return
    r = requests.post('https://openapivts.koreainvestment.com:29443/oauth2/Approval', json={'grant_type': 'client_credentials', 'appkey': key, 'secretkey': sec}, timeout=15)
    ak = r.json().get('approval_key'); print('\n⑥ 모의 접속키', '받음' if ak else f'실패 {r.status_code}')
    if not ak: return
    subs = [('H0STASP0', '005930'), ('H0UNASP0', '000660'), ('H0NXASP0', '035420'), ('H0STPGM0', '005930'), ('H0UNCNT0', '000660'), ('H0STCNT0', '035420')]
    seen = {}
    async with websockets.connect('ws://ops.koreainvestment.com:31000', ping_interval=None, open_timeout=15) as ws:
        for tr, c in subs:
            await ws.send(json.dumps({'header': {'approval_key': ak, 'custtype': 'P', 'tr_type': '1', 'content-type': 'utf-8'}, 'body': {'input': {'tr_id': tr, 'tr_key': c}}})); await asyncio.sleep(0.3)
        end = time.time() + 25
        while time.time() < end:
            try: msg = await asyncio.wait_for(ws.recv(), timeout=5)
            except asyncio.TimeoutError: continue
            if msg[0] in '01':
                p = msg.split('|', 3); tr = p[1]; f = p[3].split('^')
                seen[tr] = seen.get(tr, 0) + 1
                if seen[tr] == 1: print(f'  데이터 {tr} 건수 {p[2]} 칸 {len(f)} 앞 {f[:4]} | 43~60칸 {f[42:60]}')
            else:
                j = json.loads(msg); h = j.get('header', {})
                if h.get('tr_id') == 'PINGPONG': await ws.send(msg); continue
                print('  응답', h.get('tr_id'), h.get('tr_key'), (j.get('body') or {}).get('msg1'))
    print('  25초 동안 받은 수', seen)


if __name__ == '__main__':
    rest()
    asyncio.run(ws_mock())

#!/usr/bin/env python3
"""관심 100칸 — 시험 10(2026-12-13 사용자 "종목마다 세력 기준 … 메인 판 잔량 합을 입출강도와 교체"): 조회만, 주문 없음.
  ① 모의 키 웹소켓이 통합 체결(H0UNCNT0)·통합 호가(H0UNASP0) 등록을 받는지(관심 100칸 입출강도용) — 응답 글만 찍고 곧바로 풂.
  ② 일봉(FHKST03010100)의 거래대금(acml_tr_pbmn) 단위 — 거래량×종가와 견줘 원인지 백만원인지, 최근 한 달 하루 평균.
  키·접속 열쇠는 찍지 않는다. 관심 100칸 작업이 도는 시간(평일 07:56~다음 날 01:45)에는 모의 키가 겹치므로 그 밖에만 돌린다."""
import asyncio, json, os, sys, time
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import requests, websockets
from reach.kis import KIS
KST = timezone(timedelta(hours=9))
CODES = ['005930', '000500', '356680']


async def ws_probe():
    key, sec = os.environ.get('KIS_MOCK_APP_KEY'), os.environ.get('KIS_MOCK_APP_SECRET')
    if not (key and sec): print('모의 키 없음'); return
    ak = requests.post('https://openapivts.koreainvestment.com:29443/oauth2/Approval', timeout=15,
                       json={'grant_type': 'client_credentials', 'appkey': key, 'secretkey': sec}).json().get('approval_key')
    if not ak: print('접속 열쇠 못 받음'); return
    sm = lambda tr, c, on='1': json.dumps({'header': {'approval_key': ak, 'custtype': 'P', 'tr_type': on, 'content-type': 'utf-8'}, 'body': {'input': {'tr_id': tr, 'tr_key': c}}})
    subs = [('H0UNCNT0', c) for c in CODES] + [('H0UNASP0', CODES[0])]
    async with websockets.connect('ws://ops.koreainvestment.com:31000', ping_interval=None, open_timeout=15, max_size=None) as ws:
        for tr, c in subs: await ws.send(sm(tr, c)); await asyncio.sleep(0.2)
        end = time.time() + 8; seen = 0
        while time.time() < end:
            try: msg = await asyncio.wait_for(ws.recv(), timeout=max(0.1, end - time.time()))
            except asyncio.TimeoutError: break
            if msg[:1] in ('0', '1'):
                p = msg.split('|'); seen += 1
                if seen <= 3: print('  실시간 자료', p[1], '건수', p[2], '앞 6칸', '^'.join(p[3].split('^')[:6]))
                continue
            try: j = json.loads(msg)
            except Exception: print('  (모르는 글)', msg[:80]); continue
            h, b = j.get('header') or {}, j.get('body') or {}
            if h.get('tr_id') == 'PINGPONG': await ws.send(msg); continue
            print('  등록 응답', h.get('tr_id'), h.get('tr_key'), '·', b.get('rt_cd'), b.get('msg_cd'), b.get('msg1'))
        for tr, c in subs: await ws.send(sm(tr, c, '2')); await asyncio.sleep(0.1)
        print('  실시간 자료 받은 수', seen, '(주말·장 밖이면 0 이 정상)')


def daily_probe():
    k = KIS(gap=0.35)
    if not k.ok(): print('실전 키 없음'); return
    t = datetime.now(KST); d2 = (t - timedelta(days=1)).strftime('%Y%m%d'); d1 = (t - timedelta(days=45)).strftime('%Y%m%d')
    for c in CODES:
        r = k.get('/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice', 'FHKST03010100',
                  {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': c, 'FID_INPUT_DATE_1': d1, 'FID_INPUT_DATE_2': d2, 'FID_PERIOD_DIV_CODE': 'D', 'FID_ORG_ADJ_PRC': '0'}, tries=2)
        rows = [x for x in (r.get('output2') or []) if isinstance(x, dict) and x.get('stck_bsop_date')]
        print(f'■ {c} 일봉 {len(rows)}줄 · rt_cd {r.get("rt_cd")} {r.get("msg1")}')
        for x in rows[:3]:
            vol, cl, val = float(x.get('acml_vol') or 0), float(x.get('stck_clpr') or 0), float(x.get('acml_tr_pbmn') or 0)
            print(f"   {x['stck_bsop_date']} 종가 {cl:,.0f} 거래량 {vol:,.0f} 거래대금 {val:,.0f} · 거래대금 ÷ (거래량×종가) = {val / (vol * cl) if vol and cl else None}")
        cut = (t - timedelta(days=30)).strftime('%Y%m%d')
        m = [float(x.get('acml_tr_pbmn') or 0) for x in rows if cut <= x['stck_bsop_date'] <= d2]
        if m: print(f'   최근 한 달({cut}~{d2}) {len(m)}거래일 · 하루 평균 거래대금 {sum(m) / len(m) / 1e8:,.1f}억(원 단위라면)')


if __name__ == '__main__':
    print('지금', datetime.now(KST).strftime('%Y-%m-%d %H:%M KST'))
    print('① 모의 키 웹소켓 통합 체결·호가 등록'); asyncio.run(ws_probe())
    print('② 일봉 거래대금 단위'); daily_probe()
    print('끝.')

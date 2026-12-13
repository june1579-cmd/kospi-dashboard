#!/usr/bin/env python3
"""KRX 시간외 실시간이 모의 키 웹소켓으로 등록되는지 시험(2026-12-13 사용자 "시간외 nxt 도 자료를 수집할수있나?" → "수집").
  H0STOAA0(시간외 호가)·H0STOUP0(시간외 체결)·H0STOAC0(시간외 예상체결)과 견줄 H0UNASP0·H0NXASP0 를 005930 으로 등록하고 응답·받은 글을 본다.
  조회만 한다(주문·계좌 없음). 키는 환경변수로만 읽고 찍지 않는다. 실전 키 웹소켓은 건드리지 않는다. 관심 100칸 수집 작업이 돌지 않을 때만 쓴다(같은 모의 키 접속).
"""
import asyncio, json, os, time


async def main():
    import requests, websockets
    key, sec = os.environ.get('KIS_MOCK_APP_KEY'), os.environ.get('KIS_MOCK_APP_SECRET')
    if not (key and sec): print('모의 키 없음'); return
    r = requests.post('https://openapivts.koreainvestment.com:29443/oauth2/Approval', json={'grant_type': 'client_credentials', 'appkey': key, 'secretkey': sec}, timeout=15)
    ak = r.json().get('approval_key'); print('모의 접속키', '받음' if ak else f'실패 {r.status_code}')
    if not ak: return
    subs = [('H0STOAA0', '005930'), ('H0STOUP0', '005930'), ('H0STOAC0', '005930'), ('H0UNASP0', '005930'), ('H0NXASP0', '005930')]
    sm = lambda tr, c, on: json.dumps({'header': {'approval_key': ak, 'custtype': 'P', 'tr_type': on, 'content-type': 'utf-8'}, 'body': {'input': {'tr_id': tr, 'tr_key': c}}})
    seen = {}
    async with websockets.connect('ws://ops.koreainvestment.com:31000', ping_interval=None, open_timeout=15) as ws:
        for tr, c in subs: await ws.send(sm(tr, c, '1')); await asyncio.sleep(0.3)
        end = time.time() + 20
        while time.time() < end:
            try: msg = await asyncio.wait_for(ws.recv(), timeout=5)
            except asyncio.TimeoutError: continue
            if msg[0] in '01':
                p = msg.split('|', 3); tr = p[1]; f = p[3].split('^'); seen[tr] = seen.get(tr, 0) + 1
                if seen[tr] == 1: print(f'  데이터 {tr} 칸 {len(f)} 앞 {f[:4]}')
            else:
                j = json.loads(msg); h = j.get('header', {})
                if h.get('tr_id') == 'PINGPONG': await ws.send(msg); continue
                b = j.get('body') or {}
                print('  응답', h.get('tr_id'), h.get('tr_key'), b.get('rt_cd'), b.get('msg_cd'), b.get('msg1'))
        for tr, c in subs: await ws.send(sm(tr, c, '2')); await asyncio.sleep(0.1)
    print('20초 동안 받은 글 수', seen or '없음(장 밖이면 정상)')


if __name__ == '__main__':
    asyncio.run(main())

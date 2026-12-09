#!/usr/bin/env python3
"""관심 100칸 — 시험 2(2026-12-09). 조회만. 실전 키 웹소켓(지금판)은 건드리지 않는다.
  ⑦ 모의 키 웹소켓: 선물 호가(H0IFASP0) 칸 배치 · 모의 접속 2개를 동시에 열 수 있는지
  ⑧ 선물 호가 REST(F·CM) · 지수 현재가(FHPUP02100000) 칸 · 미국 QQQ 호가(HHDFS76200100) · 종목 목록 만들기
"""
import asyncio, json, os, sys, time, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from reach.kis import KIS, front_code


def show(title, r, n=1):
    print('\n=====', title, '| rt_cd', r.get('rt_cd'), r.get('msg_cd'), str(r.get('msg1', ''))[:50])
    for part in ('output', 'output1', 'output2', 'output3'):
        o = r.get(part)
        if o is None: continue
        rows = o if isinstance(o, list) else [o]
        print(f' [{part}] 줄 수 {len(rows)}')
        for x in rows[:n]:
            if isinstance(x, dict): print('  ' + json.dumps(x, ensure_ascii=False)[:2200])


def rest():
    k = KIS(gap=0.4); fc = front_code()[0]; print('최근월물', fc)
    show('⑧ 선물 호가 F', k.get('/uapi/domestic-futureoption/v1/quotations/inquire-asking-price', 'FHMIF10010000', {'FID_COND_MRKT_DIV_CODE': 'F', 'FID_INPUT_ISCD': fc}, tries=2))
    show('⑧ 선물 호가 CM(야간)', k.get('/uapi/domestic-futureoption/v1/quotations/inquire-asking-price', 'FHMIF10010000', {'FID_COND_MRKT_DIV_CODE': 'CM', 'FID_INPUT_ISCD': fc}, tries=2))
    for i in ('0001', '1001', '2001'):
        show(f'⑧ 지수 {i}', k.get('/uapi/domestic-stock/v1/quotations/inquire-index-price', 'FHPUP02100000', {'FID_COND_MRKT_DIV_CODE': 'U', 'FID_INPUT_ISCD': i}, tries=2))
    show('⑧ QQQ 호가', k.get('/uapi/overseas-price/v1/quotations/inquire-asking-price', 'HHDFS76200100', {'AUTH': '', 'EXCD': 'NAS', 'SYMB': 'QQQ'}, tries=2))
    show('⑧ QQQ 현재가', k.get('/uapi/overseas-price/v1/quotations/price', 'HHDFS00000300', {'AUTH': '', 'EXCD': 'NAS', 'SYMB': 'QQQ'}, tries=2))
    print('\n호출', k.calls, '한도 초과', k.errors)
    return fc


async def ws_mock(fc):
    import requests, websockets
    key, sec = os.environ.get('KIS_MOCK_APP_KEY'), os.environ.get('KIS_MOCK_APP_SECRET')
    ak = requests.post('https://openapivts.koreainvestment.com:29443/oauth2/Approval', json={'grant_type': 'client_credentials', 'appkey': key, 'secretkey': sec}, timeout=15).json().get('approval_key')
    print('\n⑦ 모의 접속키', '받음' if ak else '실패')
    if not ak: return
    msg = lambda tr, c, on='1': json.dumps({'header': {'approval_key': ak, 'custtype': 'P', 'tr_type': on, 'content-type': 'utf-8'}, 'body': {'input': {'tr_id': tr, 'tr_key': c}}})
    got = {'A': {}, 'B': {}}; closed = {}
    async def run(tag, subs, secs):
        try:
            async with websockets.connect('ws://ops.koreainvestment.com:31000', ping_interval=None, open_timeout=15) as ws:
                for tr, c in subs: await ws.send(msg(tr, c)); await asyncio.sleep(0.3)
                end = time.time() + secs
                while time.time() < end:
                    try: m = await asyncio.wait_for(ws.recv(), timeout=3)
                    except asyncio.TimeoutError: continue
                    if m[0] in '01':
                        p = m.split('|', 3); tr = p[1]; f = p[3].split('^'); got[tag][tr] = got[tag].get(tr, 0) + 1
                        if got[tag][tr] == 1: print(f'  [{tag}] 데이터 {tr} 칸 {len(f)} 전부 {f[:40]}')
                    else:
                        j = json.loads(m); h = j.get('header', {})
                        if h.get('tr_id') == 'PINGPONG': await ws.send(m); continue
                        print(f'  [{tag}] 응답', h.get('tr_id'), h.get('tr_key'), (j.get('body') or {}).get('msg1'))
        except Exception as e:
            closed[tag] = f'{type(e).__name__} {str(e)[:80]}'; print(f'  [{tag}] 끊김', closed[tag])
    a = asyncio.create_task(run('A', [('H0IFASP0', fc), ('H0UNASP0', '005930')], 30))
    await asyncio.sleep(8)
    b = asyncio.create_task(run('B', [('H0UNASP0', '000660')], 15))     # 같은 모의 키로 두 번째 접속 — A 가 끊기는지 본다
    await asyncio.gather(a, b)
    print('  받은 수', got, '끊김', closed)


if __name__ == '__main__':
    fc = rest()
    asyncio.run(ws_mock(fc))
    subprocess.run([sys.executable, os.path.join(ROOT, 'watch', 'master.py'), '/tmp/master.json'])
    try:
        j = json.load(open('/tmp/master.json')); print('목록 예', j['s'][:3], '…', [x for x in j['s'] if x[0] in ('069500', '005930', '114800')])
    except Exception as e: print('목록 없음', e)

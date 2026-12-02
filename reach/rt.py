# 장중 도달 확률 — 실시간 중계(2026-12-02 사용자 요청 "반영 시간을 최소로 … 더 빠르게 → 진행").
# 한국투자 실시간 체결(웹소켓)로 코스피200 지수·최근월 선물을 받는 즉시 Cloudflare 중계(rtrelay/)로 보내고, 웹판이 바로 받아 화면에서 확률을 다시 계산한다.
#   python reach/rt.py --probe 40                 실시간 항목이 열리는지 시험(받은 건수·간격·표본만 찍음)
#   python reach/rt.py --until 15:46              중계(RT_RELAY_URL·RT_RELAY_KEY 가 있을 때)
# 키는 환경변수(KIS_REAL_APP_KEY·KIS_REAL_APP_SECRET)로만 읽고 찍지 않는다. 주문은 하지 않는다.
import argparse, asyncio, json, os, sys, time
from datetime import datetime, timedelta, timezone
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from reach.kis import front_code

KST = timezone(timedelta(hours=9))
now = lambda: datetime.now(KST)
BASE = 'https://openapi.koreainvestment.com:9443'; WS = 'ws://ops.koreainvestment.com:21000'
# 체결 통보의 칸 순서(한국투자 문서). 시험 실행(--probe)에서 조회 값과 맞는지 확인한다.
IDX = {'t': 1, 'p': 2, 'o': 10, 'h': 11, 'l': 12}          # H0UPCNT0 국내지수 실시간체결
FUT = {'t': 1, 'p': 5, 'o': 6, 'h': 7, 'l': 8}             # H0IFCNT0 지수선물 실시간체결


def approval():
    r = requests.post(BASE + '/oauth2/Approval', json={'grant_type': 'client_credentials', 'appkey': os.environ['KIS_REAL_APP_KEY'], 'secretkey': os.environ['KIS_REAL_APP_SECRET']}, timeout=10)
    k = r.json().get('approval_key')
    if not k: raise RuntimeError('접속키를 받지 못함 ' + str(r.status_code))
    return k


def sub(key, tr_id, tr_key, on=True):
    return json.dumps({'header': {'approval_key': key, 'custtype': 'P', 'tr_type': '1' if on else '2', 'content-type': 'utf-8'}, 'body': {'input': {'tr_id': tr_id, 'tr_key': tr_key}}})


def fnum(x):
    try: return float(x)
    except Exception: return None


def parse(msg, codes):
    """'0|TR|건수|칸^칸…' → ('S' 또는 'F', {p,o,h,l,t}) 목록"""
    out = []
    try:
        _, tr, cnt, body = msg.split('|', 3)
    except ValueError: return out
    f = body.split('^'); n = max(1, int(cnt or 1)); w = len(f) // n
    for i in range(n):
        r = f[i * w:(i + 1) * w]
        m, k = (IDX, 'S') if tr == 'H0UPCNT0' else (FUT, 'F') if tr == 'H0IFCNT0' else (None, None)
        if not m or len(r) <= max(m.values()): continue
        d = {a: (r[b] if a == 't' else fnum(r[b])) for a, b in m.items()}
        if d['p']: out.append((k, d, r))
    return out


async def run(a):
    import websockets
    key = approval(); code = front_code()[0]
    subs = [('H0UPCNT0', '2001'), ('H0IFCNT0', code)] + ([('H0IFCNT0', '101' + code[3:])] if a.probe else [])
    relay = os.environ.get('RT_RELAY_URL'); rkey = os.environ.get('RT_RELAY_KEY')
    end = now() + timedelta(seconds=a.probe) if a.probe else now().replace(hour=int(a.until[:2]), minute=int(a.until[3:]), second=0)
    st = {'S': None, 'F': None}; cnt = {}; gaps = {}; last = {}; samples = {}; sent = 0; dirty = False; acks = []
    rws = None; rlast = 0.0; back = 1
    while now() < end:
        try:
            async with websockets.connect(WS, ping_interval=None, open_timeout=15) as ws:
                for tr, k in subs: await ws.send(sub(key, tr, k)); await asyncio.sleep(0.3)
                back = 1
                while now() < end:
                    try: msg = await asyncio.wait_for(ws.recv(), timeout=1.0)
                    except asyncio.TimeoutError: msg = None
                    if msg and msg[0] in '01':
                        for k, d, raw in parse(msg, subs):
                            st[k] = d; dirty = True; t = time.time()
                            cnt[k] = cnt.get(k, 0) + 1
                            if k in last: gaps.setdefault(k, []).append(t - last[k])
                            last[k] = t
                            if a.probe and len(samples.setdefault(k, [])) < 2: samples[k].append(raw[:14])
                    elif msg:
                        j = json.loads(msg); h = j.get('header', {})
                        if h.get('tr_id') == 'PINGPONG': await ws.send(msg)
                        else: acks.append(f"{h.get('tr_id')} {h.get('tr_key')}: {j.get('body', {}).get('msg1')}"); print('응답', acks[-1], flush=True)
                    # 중계로 보내기: 바뀐 것이 있을 때만, 0.25초에 한 번까지(잠잠해도 15초에 한 번은 보내 살아 있음을 알림)
                    if relay and rkey and ((dirty and time.time() - rlast >= 0.25) or time.time() - rlast >= 15) and (st['S'] or st['F']):
                        try:
                            if rws is None:
                                rws = await websockets.connect(relay.replace('https://', 'wss://') + '/pub', additional_headers={'Authorization': 'Bearer ' + rkey}, open_timeout=10)
                            await rws.send(json.dumps({'ts': int(time.time() * 1000), 'S': st['S'], 'F': st['F'], 'code': code}))
                            sent += 1; rlast = time.time(); dirty = False
                        except Exception as e:
                            print('중계 전송 실패', type(e).__name__, str(e)[:80], flush=True); rws = None; rlast = time.time() + 5
        except Exception as e:
            print('실시간 연결 끊김', type(e).__name__, str(e)[:100], '— 다시 연결', flush=True)
            await asyncio.sleep(back); back = min(back * 2, 30)
    med = lambda v: sorted(v)[len(v) // 2] if v else None
    print('받은 건수', cnt, '· 보통 간격(초)', {k: round(med(v), 2) for k, v in gaps.items()}, '· 중계로 보낸 수', sent)
    if a.probe:
        for k, v in samples.items():
            for r in v: print('표본', k, r)
        print('마지막', st)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--probe', type=int, default=0); ap.add_argument('--until', default='15:46')
    a = ap.parse_args()
    if not a.probe and not (os.environ.get('RT_RELAY_URL') and os.environ.get('RT_RELAY_KEY')): print('중계 주소·키가 없어 실시간 중계를 하지 않음'); sys.exit(0)
    asyncio.run(run(a))

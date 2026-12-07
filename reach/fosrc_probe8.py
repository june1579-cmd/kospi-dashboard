# -*- coding: utf-8 -*-
"""시험 8(2026-12-07): 옵션 장중 수집기 점검 — 종목별 현재가 40번 걸린 시간과 오류, 중계(채널 opt-test)로 작은 글 보내기·되읽기. 저장 없음."""
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fo.opt_live as ol  # noqa: E402
from reach.kis import KIS, index_now  # noqa: E402

k = KIS(gap=ol.BASE_GAP)
spot = index_now(k)['cur']; t0 = time.time()
U, yms, _ = ol.universe(spot, ol.now().date())
t1 = time.time(); got = 0
for x in U[:40]:
    if ol.fetch(k, x[1]): got += 1
t2 = time.time()
print('@@', json.dumps({'종목수': len(U), '범위받기초': round(t1 - t0, 1), '40번초': round(t2 - t1, 1), '받음': got, '오류': k.errors, '호출': k.calls}, ensure_ascii=False), flush=True)
import hmac, hashlib  # noqa: E402
os.environ['RT_RELAY_URL'] = 'https://kospi-rt-relay.june1579.workers.dev'
os.environ['RT_RELAY_KEY'] = hmac.new(os.environ['KIS_REAL_APP_SECRET'].encode(), b'kospi-rt-relay-v1', hashlib.sha256).hexdigest()
r = ol.Relay(); m = {'type': 'chain', 'date': 'test', 't': time.strftime('%H:%M:%S'), 'series': []}
r.url = r.url.replace('?', '')
from websockets.sync.client import connect  # noqa: E402
try:
    ws = connect(r.url.replace('https://', 'wss://') + '/pub?ch=opt-test', additional_headers={'Authorization': 'Bearer ' + r.key}, open_timeout=10)
    ws.send(json.dumps(m)); time.sleep(2); ws.close(); print('@@ 보냄 성공', flush=True)
except Exception as e:
    print('@@ 보냄 실패', type(e).__name__, str(e)[:200], flush=True)
time.sleep(1)
print('@@ 되읽기', urllib.request.urlopen(r.url + '/last?ch=opt-test', timeout=15).read().decode()[:300], flush=True)
print('@@ opt 채널', urllib.request.urlopen(r.url + '/last?ch=opt', timeout=15).read().decode()[:200], flush=True)

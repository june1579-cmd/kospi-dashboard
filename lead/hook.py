# -*- coding: utf-8 -*-
"""테마 강세 실시간(theme/rt.py)이 이미 받는 시세를 태양·그림자(lead)가 함께 쓰게 하는 고리 (2026-12-07).

한국투자 호출을 한 건도 늘리지 않는다. 하는 일은 둘뿐이다.
  order(codes)  태양·그림자 대상 종목(docs/lead/data/lead.json 의 live.uni, 300개)을 한 바퀴의 맨 앞으로 옮긴다
                → 한 바퀴가 시작되고 3~4초 안에 대상 종목을 다 받는다(종목 사이 시각 차이가 40초 → 3초로 줄어든다). 나머지 순서는 그대로.
  push(out, t0, date)  대상 종목을 다 받은 바로 그때 중계 leadpx 채널에 값(px)을 보낸다(화면이 붙는 lead 채널과 따로 — 화면이 종목 값 묶음까지 받지 않게).
어느 쪽이든 실패하면 조용히 넘어간다 — 테마 강세는 영향을 받지 않는다. 표준 라이브러리와 websockets 만 쓴다(theme/core.py 와 이름이 겹치지 않게 lead/core.py 는 읽지 않는다).
"""
import json, os, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_S = {'uni': None, 'ws': None, 'bad_until': 0.0, 'sent': 0, 'fail': 0}


def _uni():
    if _S['uni'] is None:
        try:
            j = json.load(open(os.path.join(ROOT, 'docs', 'lead', 'data', 'lead.json'), encoding='utf-8'))
            _S['uni'] = [str(u[0]) for u in ((j.get('live') or {}).get('uni') or [])]
        except Exception:
            _S['uni'] = []
    return _S['uni']


def order(codes):
    """→ (대상 종목을 앞에 둔 목록, 앞에 둔 개수). 대상이 없으면 받은 그대로와 0"""
    have = set(codes); u = [c for c in _uni() if c in have]
    if not u: return list(codes), 0
    us = set(u)
    return u + [c for c in codes if c not in us], len(u)


def push(out, t0, date):
    """out = {코드: (현재가, 기준가, 누적 거래대금)} (대상 종목을 막 받은 때), t0 = 그 바퀴를 시작한 시각(time.time())"""
    now = time.time()
    if now < _S['bad_until']: return False
    relay = os.environ.get('RT_RELAY_URL'); key = os.environ.get('RT_RELAY_KEY'); u = _uni()
    if not (relay and key and u): return False
    c = [x for x in u if x in out]
    if len(c) < 0.5 * len(u): return False
    m = {'type': 'px', 'date': date, 'ts': round((t0 + now) / 2.0, 1), 'span': round(now - t0, 1), 'c': c,
         'p': [int(round(out[x][0])) for x in c], 'b': [int(round(out[x][1])) for x in c]}
    try:
        if _S['ws'] is None:
            from websockets.sync.client import connect
            _S['ws'] = connect(relay.replace('https://', 'wss://') + '/pub?ch=leadpx', additional_headers={'Authorization': 'Bearer ' + key}, open_timeout=5, close_timeout=2, max_size=None)
        _S['ws'].send(json.dumps(m, separators=(',', ':')))
        _S['sent'] += 1; _S['fail'] = 0
        if _S['sent'] in (1, 5) or _S['sent'] % 300 == 0: print('lead 값 보냄', _S['sent'], '번째 ·', len(c), '종목 · 받는 데', m['span'], '초', flush=True)
        return True
    except Exception as e:
        _S['fail'] += 1; _S['bad_until'] = time.time() + min(600, 30 * _S['fail'])
        if _S['fail'] <= 3: print('lead 값 전송 실패(테마 강세는 그대로):', type(e).__name__, str(e)[:60], flush=True)
        try: _S['ws'] and _S['ws'].close()
        except Exception: pass
        _S['ws'] = None
        return False

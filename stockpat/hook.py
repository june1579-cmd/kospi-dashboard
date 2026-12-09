# -*- coding: utf-8 -*-
"""테마 강세 실시간(theme/rt.py)이 이미 받는 시세·외국인/기관 가집계를 종목 패턴(stockpat)이 함께 쓰게 하는 고리 (2026-12-09).

한국투자 호출을 한 건도 늘리지 않는다(lead/hook.py 와 같은 생각). 하는 일은 하나:
  push(q, gj, gj_at, t0, date, sess)  한 바퀴를 다 받은 뒤 종목 패턴 대상 종목(docs/stockpat/data/stockpat.json 의 rows, 약 880개)의 값만 골라
                                     중계 spatpx 채널로 보낸다 → stockpat/rt.py 가 받아 실시간 추정을 계산하고 spat 채널(화면)로 보낸다.
    q  = {코드: (현재가, 기준가, 누적 거래대금 원)} (통합 시세 — KRX + 넥스트레이드)
    gj = {코드: (외국인 순매수 억원, 기관 순매수 억원)} — 테마 강세가 2분마다 받는 '외국인·기관 가집계 상위' 종목만(받은 종목만, 추정으로 채우지 않음)
어느 쪽이든 실패하면 조용히 넘어간다 — 테마 강세는 영향을 받지 않는다. 표준 라이브러리와 websockets 만 쓴다.
"""
import json, os, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_S = {'uni': None, 'ws': None, 'bad_until': 0.0, 'sent': 0, 'fail': 0, 'last': 0.0}


def _uni():
    if _S['uni'] is None:
        try:
            j = json.load(open(os.path.join(ROOT, 'docs', 'stockpat', 'data', 'stockpat.json'), encoding='utf-8'))
            ic = (j.get('cols') or []).index('code')
            _S['uni'] = [str(r[ic]) for r in (j.get('rows') or [])]
        except Exception:
            _S['uni'] = []
    return _S['uni']


def push(q, gj, gj_at, t0, date, sess):
    now = time.time()
    if now < _S['bad_until'] or now - _S['last'] < 15: return False
    relay = os.environ.get('RT_RELAY_URL'); key = os.environ.get('RT_RELAY_KEY'); u = _uni()
    if not (relay and key and u and q): return False
    c = [x for x in u if x in q]
    if len(c) < 0.5 * len(u): return False
    m = {'type': 'px', 'date': date, 'sess': sess, 'ts': round(now, 1), 'span': round(now - t0, 1), 'c': c,
         'p': [int(round(q[x][0])) for x in c], 'b': [int(round(q[x][1])) for x in c], 'v': [round((q[x][2] or 0) / 1e8, 1) for x in c]}
    if gj:
        g = {x: gj[x] for x in c if x in gj}
        if g: m['gj'] = g; m['gj_at'] = gj_at
    try:
        if _S['ws'] is None:
            from websockets.sync.client import connect
            _S['ws'] = connect(relay.replace('https://', 'wss://') + '/pub?ch=spatpx', additional_headers={'Authorization': 'Bearer ' + key}, open_timeout=5, close_timeout=2, max_size=None)
        s = json.dumps(m, separators=(',', ':'))
        if len(s) > 190000: return False
        _S['ws'].send(s); _S['sent'] += 1; _S['fail'] = 0; _S['last'] = now
        if _S['sent'] in (1, 5) or _S['sent'] % 300 == 0: print('종목 패턴 값 보냄', _S['sent'], '번째 ·', len(c), '종목 ·', len(s), '자', flush=True)
        return True
    except Exception as e:
        _S['fail'] += 1; _S['bad_until'] = time.time() + min(600, 30 * _S['fail'])
        if _S['fail'] <= 3: print('종목 패턴 값 전송 실패(테마 강세는 그대로):', type(e).__name__, str(e)[:60], flush=True)
        try: _S['ws'] and _S['ws'].close()
        except Exception: pass
        _S['ws'] = None
        return False

#!/usr/bin/env python3
"""관심 100칸 — 시험 9(2026-12-11 사용자 "주가 자체가 다르던데, %가 아니고"): 관심 100칸이 지난 20시간 동안 보여 준 미국 값(중계에 남은 선 기록)을
  같은 분의 야후 1분봉(통합 시세)과 세션별로 견주고, 지금 이 순간 값 셋(관심 100칸 · 한국투자 현재가 = HTS 현재가 · 야후 마지막 체결)을 나란히 찍는다. 조회만."""
import json, os, statistics, sys, urllib.request
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from reach.kis import KIS
from usx import sessions as USS
KST = timezone(timedelta(hours=9))
RELAY = 'https://kospi-rt-relay.june1579.workers.dev'
P = '/uapi/overseas-price/v1/quotations/'
get = lambda u: json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=15).read())

last = get(RELAY + '/last?ch=watch')
sa = (last.get('sa') or {}).get('items') or {}; q = (last.get('q') or {}).get('items') or {}
print('지금', datetime.now(KST).strftime('%Y-%m-%d %H:%M:%S KST'), '· 미국 세션', USS.NAMES.get(USS.stage()[0]), '· 관심 100칸 마지막 값', (last.get('q') or {}).get('at'))
k = KIS(gap=0.35)
for sym in ('QQQ', 'NVDA', 'MU', 'SKHY'):
    y = get(f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1m&range=2d&includePrePost=true')['chart']['result'][0]
    yc = {int(t // 60): c for t, c in zip(y.get('timestamp') or [], ((y.get('indicators') or {}).get('quote') or [{}])[0].get('close') or []) if c is not None}
    it = sa.get(sym)
    print(f'■ {sym}')
    if it:
        v = 0; by = {}
        for i, d in enumerate(it['v']):
            v += d; m = it['t0'] + i * it['s']
            if m > it['x1']: break
            px = it['b'] * (1 + v / 10000)
            yy = [yc.get(m + o) for o in (0, -1, 1, -2)]
            yy = [x for x in yy if x]
            if not yy: continue
            near = min(yy, key=lambda x: abs(x - px))           # 봉 시각을 앞뒤 1~2분 너그럽게 맞춤(가장 가까운 것)
            st = USS.NAMES.get(USS.stage(datetime.fromtimestamp(m * 60, KST))[0], '?')
            by.setdefault(st, []).append((near - px) / near * 100)
        for st, xs in by.items():
            a = [abs(x) for x in xs]
            print(f'   {st:6} 점 {len(xs):3}개 · 야후와 차이 중간값 {statistics.median(a):.3f}% · 가장 큰 차이 {max(a):.3f}%')
    o = q.get(sym) or {}
    p = k.get(P + 'price', 'HHDFS00000300', {'AUTH': '', 'EXCD': 'NAS', 'SYMB': sym}, tries=1).get('output') or {}
    ylast = max(yc.items()) if yc else (None, None)
    print(f"   지금: 관심 100칸 {o.get('p')} ({o.get('stg')} · 봉 {o.get('t') or '-'}) · 한국투자 현재가 {p.get('last')} · 야후 마지막 1분봉 {round(ylast[1], 2) if ylast[1] else None} ({datetime.fromtimestamp(ylast[0] * 60, KST):%H:%M} )" if ylast[0] else '')
print('끝.')

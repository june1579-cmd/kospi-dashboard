#!/usr/bin/env python3
"""관심 100칸 — 시험(2026-12-18 사용자 "운영 되는 기준에 맞춰서 실시간 반영, 표시"): 미국 세션별로 한국투자 값이 어디까지 오는지 본다. 조회만(주문·웹소켓 없음).
  · 나스닥(NAS)·대체거래소(BAQ) 호가 — 값·기준가·호가 시각  · 현재가상세 — 필드 전부  · 1분봉·10분봉 — 애프터마켓(뉴욕 16~20시 = 한국 06~10시)이 몇 시까지 오는지
  · 야후 1분봉(프리·애프터 포함) — 같은 시각 값 견주기"""
import json, os, sys, urllib.request
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from reach.kis import KIS
from usx import sessions as USS
KST = timezone(timedelta(hours=9)); P = '/uapi/overseas-price/v1/quotations/'
get = lambda u: json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=15).read())
print('지금', datetime.now(KST).strftime('%Y-%m-%d %H:%M:%S KST'), '· 세션', USS.NAMES.get(USS.stage()[0]), USS.stage())
k = KIS(gap=0.4)
for sym in ('MU', 'QQQ'):
    print(f'\n■ {sym}')
    for ex in ('NAS', 'BAQ'):
        r = k.get(P + 'inquire-asking-price', 'HHDFS76200100', {'AUTH': '', 'EXCD': ex, 'SYMB': sym}, tries=1)
        o1 = r.get('output1') or {}; o1 = o1[0] if isinstance(o1, list) and o1 else o1; o2 = r.get('output2') or {}; o2 = o2[0] if isinstance(o2, list) and o2 else o2
        print(f'  호가 {ex}: rt={r.get("rt_cd")} last={o1.get("last")} base={o1.get("base")} dhms={o1.get("dhms")} 1호가 {o2.get("pask1")}/{o2.get("pbid1")} 잔량 {o2.get("vask1")}/{o2.get("vbid1")} · 필드 {sorted(o1)[:30]}')
    for ex in ('NAS', 'BAQ'):
        r = k.get(P + 'price-detail', 'HHDFS76200200', {'AUTH': '', 'EXCD': ex, 'SYMB': sym}, tries=1)
        o = r.get('output') or {}
        print(f'  현재가상세 {ex}: rt={r.get("rt_cd")} ' + ' '.join(f'{a}={o.get(a)}' for a in ('last', 'base', 'pvol', 'tvol', 'tamt', 'open', 'high', 'low', 'h52p', 'e_ordyn', 'e_parp', 't_xprc', 't_xdif', 't_xrat', 'p_xprc', 'p_xdif', 'p_xrat', 'etyp_nm') if a in o))
        print('     필드', sorted(o))
    r = k.get(P + 'price', 'HHDFS00000300', {'AUTH': '', 'EXCD': 'NAS', 'SYMB': sym}, tries=1)
    print('  현재체결가 NAS:', {a: (r.get('output') or {}).get(a) for a in ('last', 'base', 'diff', 'rate', 'tvol', 'ordy')})
    for nmin in ('1', '10'):
        for ex in ('NAS', 'BAQ'):
            r = k.get(P + 'inquire-time-itemchartprice', 'HHDFS76950200', {'AUTH': '', 'EXCD': ex, 'SYMB': sym, 'NMIN': nmin, 'PINC': '1', 'NEXT': '', 'NREC': '120', 'FILL': '', 'KEYB': ''}, tries=1)
            xs = [(x.get('kymd', '') + ' ' + x.get('khms', ''), x.get('last'), x.get('evol')) for x in r.get('output2') or [] if x.get('kymd')]
            xs.sort()
            ah = [x for x in xs if x[0][:8] == datetime.now(KST).strftime('%Y%m%d') and '060000' <= x[0][9:] <= '110000']
            print(f'  {nmin}분봉 {ex}: rt={r.get("rt_cd")} {len(xs)}개 {xs[0][0] if xs else ""} ~ {xs[-1][0] if xs else ""} · 오늘 06~11시 {len(ah)}개 {ah[:2]} … {ah[-4:]}')
    try:
        y = get(f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1m&range=1d&includePrePost=true')['chart']['result'][0]
        cl = ((y.get('indicators') or {}).get('quote') or [{}])[0].get('close') or []
        ys = [(datetime.fromtimestamp(t, KST).strftime('%H:%M'), c) for t, c in zip(y.get('timestamp') or [], cl) if c is not None]
        tp = (y.get('meta') or {}).get('currentTradingPeriod')
        print(f'  야후 1분봉 {len(ys)}개 {ys[:1]} … {ys[-6:]} · 정규 마지막 {(y.get("meta") or {}).get("regularMarketPrice")}')
    except Exception as e: print('  야후 실패', type(e).__name__)

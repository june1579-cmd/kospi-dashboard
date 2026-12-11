#!/usr/bin/env python3
"""관심 100칸 — 시험 8(2026-12-11 사용자 "미국 종목 주가가 hts 가격과 다른 이유"): 같은 순간 한국투자 해외 시세 갈래들과 야후(통합 시세)를 나란히 찍는다(조회만, 주문 없음)
  ① 호가 HHDFS76200100 — 웹판 미국 칸(U_)이 쓰는 것   ② 현재체결가 HHDFS00000300
  ③ 1분봉 마지막 HHDFS76950200 — QQQ·SOXX·엔비디아·마이크론(usx)이 쓰는 것   ④ 주간거래 거래소(BAQ·BAY·BAA) 호가
  ⑤ 야후 1분봉(프리·애프터 포함) 마지막 값·정규장 값·전일 종가"""
import json, os, sys, urllib.request
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from reach.kis import KIS
from usx import sessions as USS
KST = timezone(timedelta(hours=9))
k = KIS(gap=0.35)
P = '/uapi/overseas-price/v1/quotations/'
DAY = {'NAS': 'BAQ', 'NYS': 'BAY', 'AMS': 'BAA'}
f = lambda v: '-' if v in (None, '') else v


def first(r, name):
    o = r.get(name) or {}
    return (o[0] if o else {}) if isinstance(o, list) else o


def yahoo(sym):
    try:
        u = f'https://query1.finance.yahoo.com/v8/finance/chart/{sym.replace("/", "-")}?interval=1m&range=1d&includePrePost=true'
        j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=10).read())['chart']['result'][0]
        m = j['meta']; ts = j.get('timestamp') or []; cl = ((j.get('indicators') or {}).get('quote') or [{}])[0].get('close') or []
        t, c = next(((t, c) for t, c in zip(reversed(ts), reversed(cl)) if c is not None), (None, None))
        hm = lambda x: datetime.fromtimestamp(x, KST).strftime('%m-%d %H:%M') if x else None
        return f"정규장 값 {m.get('regularMarketPrice')} ({hm(m.get('regularMarketTime'))}) · 전일 종가 {m.get('chartPreviousClose')} · 마지막 1분봉 {round(c, 4) if c else None} ({hm(t)})"
    except Exception as e:
        return '오류 ' + str(e)[:60]


print('지금', datetime.now(KST).strftime('%Y-%m-%d %H:%M:%S KST'), '· 미국 세션', USS.stage())
for sym, ex in (('QQQ', 'NAS'), ('NVDA', 'NAS'), ('MU', 'NAS'), ('SKHY', 'NAS'), ('AAPL', 'NAS'), ('BRK/B', 'NYS'), ('SPY', 'AMS')):
    print(f'■ {sym} ({ex})')
    a = k.get(P + 'inquire-asking-price', 'HHDFS76200100', {'AUTH': '', 'EXCD': ex, 'SYMB': sym}, tries=1); o1 = first(a, 'output1')
    print('  ① 호가       ', a.get('rt_cd'), '값', f(o1.get('last')), '기준', f(o1.get('base')), '시각', f(o1.get('dymd')), f(o1.get('dhms')))
    p = k.get(P + 'price', 'HHDFS00000300', {'AUTH': '', 'EXCD': ex, 'SYMB': sym}, tries=1); o = first(p, 'output')
    print('  ② 현재체결가 ', p.get('rt_cd'), '값', f(o.get('last')), '기준', f(o.get('base')), '등락%', f(o.get('rate')), '실시간코드', f(o.get('rsym')), '거래량', f(o.get('tvol')), '주문', str(o.get('ordy'))[:24])
    b = k.get(P + 'inquire-time-itemchartprice', 'HHDFS76950200', {'AUTH': '', 'EXCD': ex, 'SYMB': sym, 'NMIN': '1', 'PINC': '1', 'NEXT': '', 'NREC': '3', 'FILL': '', 'KEYB': ''}, tries=1)
    o2 = [x for x in (b.get('output2') or []) if isinstance(x, dict)]
    print('  ③ 1분봉 끝   ', b.get('rt_cd'), '값', f(o2[0].get('last') if o2 else None), '봉(한국)', f(o2[0].get('kymd') if o2 else None), f(o2[0].get('khms') if o2 else None))
    d = k.get(P + 'inquire-asking-price', 'HHDFS76200100', {'AUTH': '', 'EXCD': DAY[ex], 'SYMB': sym}, tries=1); od = first(d, 'output1')
    print('  ④ 주간거래   ', d.get('rt_cd'), '값', f(od.get('last')), '기준', f(od.get('base')), '시각', f(od.get('dymd')), f(od.get('dhms')))
    print('  ⑤ 야후       ', yahoo(sym))
print('끝.')

#!/usr/bin/env python3
"""관심 100칸 — 시험 7(2026-12-10 사용자 "미국 종목 추가" · 오늘 흐름 미니 차트): 한국투자 해외주식 분봉 HHDFS76950200(조회만, 주문 없음)
  칸을 막 넣은 미국 종목의 선을 앞부분까지 채울 수 있는지 본다 — 분 간격(NMIN) 1·10 이 되는지, 120개가 몇 시간을 덮는지,
  나스닥·뉴욕·아멕스·'/' 들어간 기호(BRK/B)·주간거래 코드(BAQ)가 되는지, 정규장 밖(프리마켓·애프터·주간거래) 봉도 오는지 찍는다."""
import os, sys
from collections import Counter
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from reach.kis import KIS
KST = timezone(timedelta(hours=9))
k = KIS(gap=0.3)
P = '/uapi/overseas-price/v1/quotations/'
print('지금', datetime.now(KST).strftime('%Y-%m-%d %H:%M:%S KST'))
for sym, ex in (('AAPL', 'NAS'), ('BRK/B', 'NYS'), ('SPY', 'AMS'), ('TSM', 'NYS'), ('AAPL', 'BAQ')):
    for nmin in ('1', '10'):
        r = k.get(P + 'inquire-time-itemchartprice', 'HHDFS76950200', {'AUTH': '', 'EXCD': ex, 'SYMB': sym, 'NMIN': nmin, 'PINC': '1', 'NEXT': '', 'NREC': '120', 'FILL': '', 'KEYB': ''}, tries=1)
        o2 = [x for x in (r.get('output2') or []) if isinstance(x, dict)]
        ks = sorted(x.get('kymd', '') + x.get('khms', '') for x in o2 if x.get('kymd'))
        hrs = Counter(x.get('kymd', '')[4:] + ' ' + x.get('khms', '')[:2] for x in o2 if x.get('kymd'))
        print(f"  {sym:6} {ex} NMIN {nmin:>2}: {r.get('rt_cd')} {str(r.get('msg1'))[:30]} · 봉 {len(o2)}개 · 처음 {ks[0] if ks else '-'} · 끝 {ks[-1] if ks else '-'} · 끝 값 {(o2[0] if o2 else {}).get('last')}")
        print('     한국 시각별 봉 수', dict(sorted(hrs.items())))
        if nmin == '1' and o2: print('     봉 칸', sorted(o2[0].keys()))
print('끝')

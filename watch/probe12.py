#!/usr/bin/env python3
"""관심 100칸 — 시험 12(2026-12-13 "종목명을 찍으면 네이버 차트"): PC 주소(stock.naver.com)도 모든 꼴이 열리는지 · 니프티·선전 코드 후보(조회만)
  차트 화면 제목이 '-' 이면 네이버가 그 코드를 모름."""
import re, time, urllib.request
H = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36', 'Referer': 'https://stock.naver.com/'}
def page(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=12); b = r.read(); final = r.geturl()
        tt = re.search(rb'<title>(.*?)</title>', b, re.S)
        print(f'  {r.status} {u} → {final if final != u else "그대로"} · 제목 {tt.group(1).decode("utf-8", "replace").strip()[:44] if tt else "-"} · {len(b)}바이트')
    except Exception as e:
        print(f'  오류 {u} {str(e)[:80]}')
    time.sleep(0.3)
P = ['domestic/stock/005930', 'domestic/stock/0162Z0', 'domestic/index/KOSDAQ', 'domestic/index/KPI200', 'domestic/index/FUT', 'foreign/stock/QQQ.O', 'foreign/stock/SPY', 'foreign/stock/BRKb',
     'foreign/stock/SOXL.K', 'foreign/index/.INX', 'foreign/index/.DJI', 'foreign/futures/RTYcv1', 'marketindex/exchange/.DXY', 'marketindex/bond/US10YT=RR', 'marketindex/energy/CLcv1', 'marketindex/metals/GCcv1']
print('① PC 주소')
for p in P: page('https://stock.naver.com/fchart/' + p)
print('② 휴대폰 주소(못 본 것만)')
for p in ['marketindex/bond/US10YT=RR', 'marketindex/metals/GCcv1', 'foreign/stock/BRKb', 'foreign/stock/PCG_pd', 'foreign/stock/AAC_u']: page('https://m.stock.naver.com/fchart/' + p)
print('③ 니프티·선전 코드 후보')
for c in ['.NSEI', '.NIFTY', '.BSESN', '.SZSC', '.SZI', '.CSI300', '.KS11']: page('https://m.stock.naver.com/fchart/foreign/index/' + c)
print('④ 검색 주소')
for u in ['https://m.stock.naver.com/search?query=%EB%8B%88%ED%94%84%ED%8B%B0', 'https://stock.naver.com/search?q=PCG', 'https://stock.naver.com/search/stock?query=PCG']: page(u)
print('끝.')

#!/usr/bin/env python3
"""관심 100칸 — 시험 11(2026-12-13 "종목명을 찍으면 네이버 차트"): 시험 10에서 남은 것 확인(조회만)
  ① ETF·선물·환율·원자재·금리 차트 주소 꼴  ② 못 찾은 세계 지수 코드(선전·니프티·ASX·DAX·다우·러셀·미국 10년·금)
  ③ 기호에 '/' 가 든 미국 종목(우선주·클래스·유닛)의 네이버 코드 꼴  ④ 검색 결과 주소  ⑤ 거래소별 종목 목록 한 번에 받는 길이 있는지"""
import json, re, time, urllib.parse, urllib.request
H = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
     'Referer': 'https://m.stock.naver.com/', 'Accept': 'application/json, text/html;q=0.9, */*;q=0.8'}


def get(u, raw=False):
    r = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=12)
    b = r.read()
    return (r.status, r.geturl(), b) if raw else json.loads(b)


def ac(q, target='stock,index,marketindicator'):
    try:
        return get('https://ac.stock.naver.com/ac?' + urllib.parse.urlencode({'q': q, 'target': target})).get('items') or []
    except Exception as e:
        print('  자동완성 오류', q, str(e)[:80]); return []


def page(u):
    try:
        s, final, b = get(u, raw=True)
        tt = re.search(rb'<title>(.*?)</title>', b, re.S)
        print(f'  {s} {u} → {final if final != u else "그대로"} · 제목 {tt.group(1).decode("utf-8", "replace").strip()[:40] if tt else "-"} · {len(b)}바이트')
    except Exception as e:
        print(f'  오류 {u} {str(e)[:80]}')
    time.sleep(0.3)


short = lambda x: f"{x.get('code')} {x.get('name')} [{x.get('typeCode')}] r={x.get('reutersCode')} url={x.get('url')}"
print('① 차트 주소 꼴')
for u in ['https://m.stock.naver.com/fchart/foreign/stock/QQQ.O', 'https://m.stock.naver.com/fchart/foreign/etf/QQQ.O',
          'https://m.stock.naver.com/fchart/foreign/stock/SPY', 'https://m.stock.naver.com/fchart/foreign/stock/SOXL.K',
          'https://m.stock.naver.com/fchart/foreign/stock/KO', 'https://m.stock.naver.com/fchart/foreign/stock/KO.K', 'https://m.stock.naver.com/fchart/foreign/stock/NOPE123.K',
          'https://m.stock.naver.com/fchart/domestic/stock/999999', 'https://m.stock.naver.com/fchart/domestic/index/KOSDAQ', 'https://m.stock.naver.com/fchart/domestic/stock/069500',
          'https://m.stock.naver.com/fchart/foreign/futures/RTYcv1', 'https://m.stock.naver.com/worldstock/futures/RTYcv1',
          'https://m.stock.naver.com/fchart/foreign/index/.INX', 'https://m.stock.naver.com/fchart/foreign/index/.TOPX',
          'https://m.stock.naver.com/fchart/marketindex/exchange/.DXY', 'https://m.stock.naver.com/marketindex/exchange/.DXY',
          'https://m.stock.naver.com/fchart/marketindex/energy/CLcv1', 'https://m.stock.naver.com/marketindex/energy/CLcv1',
          'https://m.stock.naver.com/marketindex/metals/GCcv1', 'https://m.stock.naver.com/marketindex/bond/US10YT=RR',
          'https://stock.naver.com/fchart/foreign/stock/AAPL.O', 'https://stock.naver.com/fchart/domestic/index/KOSPI']:
    page(u)

print('\n② 세계 지수 코드')
for q in ['다우존스', 'DJI', '러셀', 'RUT', '선전', '심천', 'SZSE', '선전종합', 'NIFTY', '니프티 50', 'SENSEX', 'ASX', 'S&P/ASX', '호주', '독일 DAX', 'GDAXI', 'DAX 40',
          '미국 국채', '미 국채 10년', '국채 10년', 'US10Y', '국제 금', '금 선물', 'GOLD', 'COMEX 금', '빅스']:
    its = ac(q)
    print(f'■ {q}: ' + (' | '.join(short(x) for x in its[:5]) or '없음'))
    time.sleep(0.3)

print("\n③ '/' 든 미국 종목")
for q in ['BRK', 'BF', 'HEI', 'LEN', 'MOG', 'ABR', 'AGM', 'PCG', 'AAC', 'ALL', 'GNL', 'AKO', 'CRD', 'BRK.B', 'BRKb', 'BRK B']:
    its = [x for x in ac(q, 'stock') if x.get('nationCode') == 'USA']
    print(f'■ {q}: ' + (' | '.join(f"{x.get('code')}={x.get('reutersCode')}" for x in its[:12]) or '없음'))
    time.sleep(0.3)

print('\n④ 검색 결과 주소')
for u in ['https://m.stock.naver.com/search?query=PCG', 'https://m.stock.naver.com/search/result?query=PCG', 'https://m.stock.naver.com/searchResult?query=PCG',
          'https://stock.naver.com/search?query=PCG']:
    page(u)

print('\n⑤ 거래소별 목록')
for u in ['https://api.stock.naver.com/stock/exchange/NYSE/marketValue?page=1&pageSize=3', 'https://api.stock.naver.com/stock/exchange/AMEX/marketValue?page=1&pageSize=3',
          'https://api.stock.naver.com/stock/exchange/NASDAQ/marketValue?page=1&pageSize=3', 'https://api.stock.naver.com/etf/priceTop?page=1&pageSize=3&nationType=USA',
          'https://api.stock.naver.com/stock/KO/basic', 'https://api.stock.naver.com/stock/KO.K/basic', 'https://api.stock.naver.com/stock/SPY/basic']:
    try:
        j = get(u)
        if isinstance(j, dict):
            ks = list(j)[:12]; arr = next((j[k] for k in j if isinstance(j[k], list)), [])
            print(f'  {u}\n     키 {ks} · 총 {j.get("totalCount")} · 첫 줄 ' + (json.dumps({k: arr[0].get(k) for k in ("reutersCode", "symbolCode", "stockName", "stockExchangeType", "nationType") if k in arr[0]}, ensure_ascii=False) if arr and isinstance(arr[0], dict) else json.dumps({k: j.get(k) for k in ("reutersCode", "symbolCode", "stockName", "stockExchangeType", "stockEndType") if k in j}, ensure_ascii=False)[:300]))
        else:
            print(f'  {u} → 목록 {len(j)}개')
    except Exception as e:
        print(f'  오류 {u} {str(e)[:80]}')
    time.sleep(0.3)
print('끝.')

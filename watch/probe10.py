#!/usr/bin/env python3
"""관심 100칸 — 시험 10(2026-12-13 사용자 "종목명을 찍으면 다음 주식 종목 차트 open" → "네이버로 진행"): 네이버 증권 차트 주소 규칙 찾기(조회만)
  ① 네이버 증권 자동완성(ac.stock.naver.com)으로 국내 종목·ETF·지수·선물·미국 종목·세계 지수·금리·원자재의 코드와 주소 꼴
  ② 미국 목록(docs/watch/data/us_master.json)에서 거래소·종류별 표본을 뽑아 네이버 코드(reutersCode)가 기호·거래소로 정해지는지
  ③ 후보 차트 주소가 열리는지(상태 코드·마지막 주소·제목)"""
import json, os, random, re, sys, time, urllib.parse, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
     'Referer': 'https://m.stock.naver.com/', 'Accept': 'application/json, text/html;q=0.9, */*;q=0.8'}


def get(u, raw=False):
    r = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=12)
    b = r.read()
    return (r.status, r.geturl(), b) if raw else json.loads(b)


def ac(q, target='stock,index,marketindicator'):
    u = 'https://ac.stock.naver.com/ac?' + urllib.parse.urlencode({'q': q, 'target': target})
    try:
        j = get(u)
        return j.get('items') or []
    except Exception as e:
        print('  자동완성 오류', q, str(e)[:80]); return []


short = lambda x: f"{x.get('code')} {x.get('name')} [{x.get('typeCode')}/{x.get('nationCode')}] r={x.get('reutersCode')} url={x.get('url')}"
print('① 자동완성 — 코드와 주소 꼴')
for q in ['삼성전자', '005930', 'KODEX 200', '삼성전자우', '코스피', '코스닥', '코스피200', '코스피200 선물', 'KOSPI200 선물',
          'AAPL', 'QQQ', 'SOXX', 'NVDA', 'MU', 'SKHY', 'KO', 'SPY', 'BRK.B', 'TSM', 'SOXL',
          'S&P 500', '다우', '나스닥 종합', '나스닥 100', '러셀 2000', '필라델피아 반도체', 'VIX', '니케이', '토픽스', '항셍', '상해종합',
          '선전성분', '대만 가권', '니프티', 'ASX 200', '유로스톡스 50', 'DAX', 'FTSE 100', 'CAC 40', '달러인덱스', '미국 10년', 'WTI', '금']:
    its = ac(q)
    print(f'■ {q}: ' + (' | '.join(short(x) for x in its[:4]) or '없음'))
    time.sleep(0.3)

print('\n② 미국 표본 — 네이버 코드 규칙')
M = json.load(open(os.path.join(ROOT, 'docs/watch/data/us_master.json'), encoding='utf-8'))['s']      # [기호, 한국어, 영어, 거래소, 종류]
random.seed(13)
by = {}
for row in M: by.setdefault((row[3], row[4]), []).append(row)
samples = []
for key, rows in sorted(by.items()): samples += random.sample(rows, min(7, len(rows)))
samples += [r for r in M if '/' in r[0] or '.' in r[0]][:12]
seen = set(); stat = {}
for sym, ko, en, x, t in samples:
    if sym in seen: continue
    seen.add(sym)
    q = sym.replace('/', '.')
    its = [i for i in ac(q, 'stock') if i.get('nationCode') == 'USA']
    hit = [i for i in its if (i.get('code') or '').upper() == q.upper()] or [i for i in its if (i.get('code') or '').upper().replace('.', '') == q.upper().replace('.', '')]
    rc = hit[0].get('reutersCode') if hit else None
    suf = (rc[len(q):] if rc and rc.upper().startswith(q.upper()) else ('?' if rc else '없음'))
    stat.setdefault(x, {}).setdefault(suf, 0); stat[x][suf] += 1
    print(f'  {x} {t} {sym:9} → {rc or "-":12} {(hit[0].get("name") if hit else "-")[:24]:24} url={hit[0].get("url") if hit else "-"} 후보 {[i.get("reutersCode") for i in its[:3]]}')
    time.sleep(0.25)
print('거래소별 뒤붙이:', json.dumps(stat, ensure_ascii=False))

print('\n③ 차트 주소가 열리는지')
for u in ['https://m.stock.naver.com/fchart/domestic/stock/005930', 'https://m.stock.naver.com/domestic/stock/005930/total',
          'https://finance.naver.com/item/fchart.naver?code=005930', 'https://finance.naver.com/item/main.naver?code=005930', 'https://stock.naver.com/domestic/stock/005930',
          'https://m.stock.naver.com/fchart/domestic/index/KOSPI', 'https://m.stock.naver.com/fchart/domestic/index/KPI200', 'https://m.stock.naver.com/domestic/index/FUT/total',
          'https://m.stock.naver.com/fchart/domestic/index/FUT', 'https://finance.naver.com/sise/sise_index.naver?code=FUT',
          'https://m.stock.naver.com/fchart/foreign/stock/AAPL.O', 'https://m.stock.naver.com/worldstock/stock/AAPL.O/total',
          'https://m.stock.naver.com/fchart/foreign/index/.DJI', 'https://m.stock.naver.com/worldstock/index/.DJI/total']:
    try:
        s, final, b = get(u, raw=True)
        tt = re.search(rb'<title>(.*?)</title>', b, re.S)
        print(f'  {s} {u} → {final if final != u else "그대로"} · 제목 {tt.group(1).decode("utf-8", "replace").strip()[:40] if tt else "-"} · {len(b)}바이트')
    except Exception as e:
        print(f'  오류 {u} {str(e)[:80]}')
    time.sleep(0.3)
print('끝.')

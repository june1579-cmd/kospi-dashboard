#!/usr/bin/env python3
"""R-30 자료: 방어종목 명단(docs/stocks/stocks.json) 종목의 네이버 금융 공개 일봉(시가·고가·저가·종가·거래량, 수정주가)을 받는다.
로그인 없음 · 읽기만. GitHub Actions(paper-research 워크플로)에서만 돈다. 받은 그대로 종목마다 csv 로 저장(추정으로 채우지 않음)."""
import json, os, re, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
codes = [x['code'] for x in json.load(open(os.path.join(ROOT, 'docs', 'stocks', 'stocks.json'), encoding='utf-8'))]
URL = 'https://fchart.stock.naver.com/sise.nhn?symbol={c}&timeframe=day&count=1400&requestType=0'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)', 'Referer': 'https://finance.naver.com/'}
ok = bad = 0
for i, c in enumerate(codes):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL.format(c=c), headers=UA), timeout=20) as r:
                items = re.findall(r'<item data="([^"]+)"', r.read().decode('euc-kr', 'replace'))
            break
        except Exception as e:
            items = None; time.sleep(2 + 3 * k)
    if not items: bad += 1; continue
    with open(os.path.join(out, f'{c}.csv'), 'w', encoding='utf-8') as f:
        f.write('date,o,h,l,c,v\n')
        for it in items:
            p = it.split('|')
            if len(p) < 6 or 'null' in p[1:6]: continue
            f.write(f'{p[0][:4]}-{p[0][4:6]}-{p[0][6:8]},{p[1]},{p[2]},{p[3]},{p[4]},{p[5]}\n')
    ok += 1; time.sleep(0.25)
    if i % 50 == 0: print(i, c, len(items), flush=True)
print('네이버 일봉', ok, '종목 받음 ·', bad, '실패', flush=True)

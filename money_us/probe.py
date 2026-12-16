# -*- coding: utf-8 -*-
"""money_us/probe.py — 돈의 흐름 미국판이 쓸 공개 자료 주소 확인 2차(시험용, 값은 일부만 찍음)."""
import io, os, re, sys, json, requests
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36', 'Accept': '*/*'}
def get(name, url, method='GET', body=None, hdr=None, to=60):
    print(f'\n===== {name}\n{url}', flush=True)
    try:
        h = dict(UA); h.update(hdr or {})
        r = requests.request(method, url, headers=h, json=body, timeout=to)
        print('status', r.status_code, '| type', r.headers.get('content-type'), '| bytes', len(r.content)); return r
    except Exception as e:
        print('실패', type(e).__name__, str(e)[:160]); return None
r = get('TIC', 'https://ticdata.treasury.gov/resource-center/data-chart-center/tic/Documents/s1_99996.txt')
if r is not None and r.status_code == 200:
    L = r.text.replace('\r', '').split('\n'); print('줄 수', len(L))
    for x in L[:40]: print(x[:200])
    print('...'); [print(x[:200]) for x in L[-12:]]
for s, u in (('IWM', 'https://www.ishares.com/us/products/239710/ishares-russell-2000-etf'), ('IVV', 'https://www.ishares.com/us/products/239726/ishares-core-sp-500-etf')):
    r = get('iShares ' + s, u)
    if r is not None and r.status_code == 200:
        t = r.text
        for m in re.finditer(r'Shares Outstanding', t):
            print(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t[m.start() - 200:m.start() + 500]))[:420]); print('--')
        print('ajax', sorted(set(re.findall(r'/us/products/\d+/[^"\']*?\.ajax\?[^"\']{0,120}', t)))[:8])
for d in ('2026-11-30', '2026-11-13', '2026-12-15'):
    r = get('FINRA 공매도 잔고 ' + d, 'https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest', 'POST',
            {'limit': 5, 'compareFilters': [{'compareType': 'EQUAL', 'fieldName': 'settlementDate', 'fieldValue': d}, {'compareType': 'EQUAL', 'fieldName': 'symbolCode', 'fieldValue': 'SPY'}]}, hdr={'Accept': 'application/json'})
    if r is not None: print(r.text[:1200])
for u in ('https://fred.stlouisfed.org/graph/fredgraph.csv?id=WALCL&cosd=2026-10-01', 'https://www.federalreserve.gov/releases/h41/current/h41.htm', 'https://www.federalreserve.gov/data/intlsumm/current.htm'):
    r = get('연준', u, to=90)
    if r is not None and r.status_code == 200:
        t = r.text
        if 'h41' in u:
            i = t.find('Total assets'); print(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t[i - 100:i + 600]))); j = t.find('Release Date'); print(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t[j:j + 200])))
        else: print(t[:300])
for u in ('https://www.finra.org/sites/default/files/2021-03/margin-statistics.xlsx', 'https://www.finra.org/investors/learn-to-invest/advanced-investing/margin-statistics'):
    r = get('FINRA 신용', u)
    if r is not None: print(r.content[:80])
r = get('Nasdaq RTAT', 'https://data.nasdaq.com/api/v3/datatables/NDAQ/RTAT10.json')
if r is not None: print(r.text[:300])
r = get('Invesco QQQ', 'https://www.invesco.com/qqq-etf/en/about.html')
if r is not None and r.status_code == 200:
    t = r.text
    for m in list(re.finditer(r'(?i)shares outstanding', t))[:3]: print(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t[m.start() - 150:m.start() + 300])))
try:
    from reach.kis import KIS
    from usx import rt as U, sessions as S
    k = KIS(gap=1.2)
    if k.ok():
        print('\n===== 한국투자 해외 시세', S.stage(U.now_ny()))
        for sym, ex in (('SPY', 'AMS'), ('QQQ', 'NAS'), ('DIA', 'AMS'), ('IWM', 'AMS')):
            b = U.last_bar(k, ex, sym); c = U.closes_of(k, ex, sym); print(sym, ex, b, sorted(c.items())[-2:])
        r = k.get('/uapi/overseas-price/v1/quotations/price', 'HHDFS00000300', {'AUTH': '', 'EXCD': 'AMS', 'SYMB': 'SPY'}, tries=2); print({a: b for a, b in (r.get('output') or {}).items()})
    else: print('키 없음')
except Exception as e: print('한국투자 시험 실패', type(e).__name__, str(e)[:200])

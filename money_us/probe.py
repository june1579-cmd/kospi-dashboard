# -*- coding: utf-8 -*-
"""money_us/probe.py — 돈의 흐름 미국판이 쓸 공개 자료 주소가 GitHub 에서 열리는지 한 번 확인(시험용, 값은 머리 부분만 찍음)."""
import io, sys, json, requests
from datetime import datetime, timedelta, timezone
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36', 'Accept': '*/*'}
d1 = (datetime.now(timezone.utc) - timedelta(hours=5)).date()
days = [(d1 - timedelta(days=i)) for i in range(0, 6)]
def show(name, url, method='GET', body=None, n=700, hdr=None, xl=None):
    print(f'\n===== {name}\n{url}', flush=True)
    try:
        h = dict(UA); h.update(hdr or {})
        r = requests.request(method, url, headers=h, json=body, timeout=40)
        print('status', r.status_code, '| type', r.headers.get('content-type'), '| bytes', len(r.content))
        if xl and r.status_code == 200:
            import pandas as pd
            try:
                x = pd.read_excel(io.BytesIO(r.content), sheet_name=None, header=None)
                for k, v in list(x.items())[:3]:
                    print('sheet', k, v.shape); print(v.head(xl).to_string()[:1800]); print(v.tail(3).to_string()[:900])
            except Exception as e: print('엑셀 읽기 실패', type(e).__name__, str(e)[:200])
        else:
            t = r.text
            print(t[:n].replace('\r', ''))
            return t
    except Exception as e:
        print('실패', type(e).__name__, str(e)[:200])
    return None

show('CFTC TFF 선물만', "https://publicreporting.cftc.gov/resource/gpe5-46if.json?$where=cftc_contract_market_code in('13874A','209742','124603','239742')&$order=report_date_as_yyyy_mm_dd DESC&$limit=5", n=2600)
for d in days[:4]:
    t = show(f'FINRA 공매도 거래량 {d}', f'https://cdn.finra.org/equity/regsho/daily/CNMSshvol{d:%Y%m%d}.txt', n=300)
    if t and '|' in t[:200]:
        for ln in t.splitlines():
            if ln.split('|')[1:2] and ln.split('|')[1] in ('SPY', 'QQQ', 'DIA', 'IWM'): print(ln)
        print('마지막 줄', t.strip().splitlines()[-1]); break
show('FINRA 공매도 잔고 API', 'https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest', 'POST',
     {'limit': 3, 'compareFilters': [{'compareType': 'EQUAL', 'fieldName': 'symbolCode', 'fieldValue': 'SPY'}], 'sortFields': ['-settlementDate']}, hdr={'Accept': 'application/json'}, n=1500)
t = show('FINRA 신용 통계', 'https://www.finra.org/rules-guidance/key-topics/margin-accounts/margin-statistics', n=200)
if t:
    i = t.find('Debit Balances'); print('표 위치', i); print(t[i:i + 1500] if i > 0 else '')
    import re; print('파일 링크', re.findall(r'href="([^"]+\.(?:xlsx|xls|csv))"', t)[:6])
show('재무부 TGA', 'https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance?sort=-record_date&page[size]=8', n=2200)
show('뉴욕 연준 역레포', f'https://markets.newyorkfed.org/api/rp/reverserepo/propositions/search.json?startDate={days[5]}&endDate={days[0]}', n=1500)
show('FRED WALCL', 'https://fred.stlouisfed.org/graph/fredgraph.csv?id=WALCL&cosd=2026-10-01', n=400)
t = show('ICI 합산 페이지', 'https://www.ici.org/research/stats/combined_flows', n=200)
if t:
    import re; print('링크', re.findall(r'href="([^"]+\.(?:xlsx|xls|csv))"', t)[:8]); i = t.find('Estimated Fund Flows'); print(re.sub(r'<[^>]+>', ' ', t[i:i + 3000])[:1500] if i > 0 else '')
for u in ('https://www.ici.org/combined_flows_data_2026.xls', 'https://www.ici.org/flows_data_2026.xls', 'https://www.ici.org/etf_flows_data_2026.xls'):
    show('ICI 파일', u, xl=12)
for u in ('https://ticdata.treasury.gov/resource-center/data-chart-center/tic/Documents/s1_99996.txt', 'https://ticdata.treasury.gov/Publish/s1_99996.txt',
          'https://ticdata.treasury.gov/resource-center/data-chart-center/tic/Documents/slt_table1.txt', 'https://home.treasury.gov/data/treasury-international-capital-tic-system'):
    t = show('TIC', u, n=900)
    if t and 'treasury-international' in u:
        import re; print('링크', [x for x in re.findall(r'href="([^"]+)"', t) if any(k in x.lower() for k in ('.txt', '.csv', 'ticdata', 's1_'))][:25])
for s in ('spy', 'dia'):
    show(f'SSGA {s} 좌수 기록', f'https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/navhist-us-en-{s}.xlsx', xl=8)
show('iShares IWM', 'https://www.ishares.com/us/products/239710/ishares-russell-2000-etf/1467271812596.ajax?fileType=csv&fileName=IWM_holdings&dataType=fund', n=700)
show('iShares IVV', 'https://www.ishares.com/us/products/239726/ishares-core-sp-500-etf/1467271812596.ajax?fileType=csv&fileName=IVV_holdings&dataType=fund', n=500)
show('Invesco QQQ', 'https://www.invesco.com/us/financial-products/etfs/product-detail?audienceType=Investor&ticker=QQQ', n=200)
for d in days[1:3]:
    show(f'CME ES 거래량·미결제 {d}', f'https://www.cmegroup.com/CmeWS/mvc/Volume/Details/F/133/{d:%Y%m%d}/P', n=900, hdr={'Accept': 'application/json'})
show('CME 일일 보고서', 'https://www.cmegroup.com/daily_bulletin/current/Section01C_Summary_Volume_And_Open_Interest_Equity_Index_Futures_And_Options.pdf', n=60)

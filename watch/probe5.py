# 관심 100칸 — 세계 지수 자료 길 시험(손으로만, 조회만). 2026-12-10 사용자 "전세계 지수도 추가"
#   야후(여러 종목 한 번: spark / 한 종목: chart / quote + crumb)와 stooq(CSV)를 지수·선물 전부에 대어 보고
#   값·전일 종가·장 상태·현지 시각·지연(분)·걸린 시간을 찍는다. 주문·한국투자 웹소켓은 건드리지 않는다.
import json, time, urllib.parse, urllib.request, http.cookiejar
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))
SYMS = {   # 이름: (지수, 선물 후보들)
    'S&P 500': ('^GSPC', ['ES=F']), '다우': ('^DJI', ['YM=F']), '나스닥 종합': ('^IXIC', ['NQ=F']), '나스닥 100': ('^NDX', ['NQ=F']),
    '러셀 2000': ('^RUT', ['RTY=F']), '필라델피아 반도체': ('^SOX', []), 'VIX': ('^VIX', ['VX=F', '^VIX9D']),
    '닛케이 225': ('^N225', ['NIY=F', 'NKD=F']), '토픽스': ('^TOPX', ['998405.T', '^TPX', '1306.T']), '항셍': ('^HSI', ['HSI=F', 'HTI=F']),
    '상해종합': ('000001.SS', []), '선전성분': ('399001.SZ', []), '대만 가권': ('^TWII', ['TWN=F']), '니프티 50': ('^NSEI', []), 'ASX 200': ('^AXJO', ['AP=F']),
    '유로스톡스 50': ('^STOXX50E', ['FESX=F', 'SX5E=F']), 'DAX': ('^GDAXI', ['FDAX=F', 'DY=F']), 'FTSE 100': ('^FTSE', ['Z=F']), 'CAC 40': ('^FCHI', ['FCE=F']),
    '달러 인덱스': ('DX-Y.NYB', ['DX=F']), '미국 10년물 금리': ('^TNX', ['ZN=F']), 'WTI': ('CL=F', []), '금': ('GC=F', ['XAUUSD=X']),
}
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36', 'Accept': 'application/json,text/plain,*/*'}
allsym = []
for n, (ix, fs) in SYMS.items():
    for s in [ix] + fs:
        if s not in allsym: allsym.append(s)


def get(url, opener=None, timeout=10):
    t = time.time(); req = urllib.request.Request(url, headers=UA)
    try:
        r = (opener.open(req, timeout=timeout) if opener else urllib.request.urlopen(req, timeout=timeout)); b = r.read()
        return r.status, b, time.time() - t
    except urllib.error.HTTPError as e: return e.code, e.read()[:300], time.time() - t
    except Exception as e: return type(e).__name__, b'', time.time() - t


def hm(ts, gmtoff=None, tzname=None):
    if not ts: return '—'
    if gmtoff is not None: return datetime.fromtimestamp(ts, timezone(timedelta(seconds=gmtoff))).strftime('%m-%d %H:%M')
    return datetime.fromtimestamp(ts, KST).strftime('%m-%d %H:%M KST')


print('지금', datetime.now(KST).strftime('%Y-%m-%d %H:%M:%S KST'), '· 종목', len(allsym))
# ── 1) spark(여러 종목 한 번)
print('\n== 1) 야후 v7 spark (20개씩)')
spark = {}
for host in ('query1', 'query2'):
    ok_n = 0
    for i in range(0, len(allsym), 20):
        part = allsym[i:i + 20]
        st, b, dt = get(f'https://{host}.finance.yahoo.com/v7/finance/spark?' + urllib.parse.urlencode({'symbols': ','.join(part), 'range': '1d', 'interval': '5m'}))
        print(f'  {host} {i // 20 + 1}번째 묶음: {st} {dt:.2f}초 {len(b)}바이트')
        if st == 200:
            try:
                j = json.loads(b)
                for r in (j.get('spark') or {}).get('result') or []:
                    resp = (r.get('response') or [{}])[0]; m = resp.get('meta') or {}
                    spark[r['symbol']] = m; ok_n += 1
            except Exception as e: print('   읽기 실패', type(e).__name__, b[:200])
        else: print('   ', b[:200])
    if ok_n: break
for s in allsym:
    m = spark.get(s)
    if m: print(f"  {s:10} 값 {m.get('regularMarketPrice')} 전일 {m.get('chartPreviousClose') or m.get('previousClose')} 시각 {hm(m.get('regularMarketTime'), m.get('gmtoffset'))} {m.get('exchangeTimezoneName')} 지연 {m.get('exchangeDataDelayedBy')} 유형 {m.get('instrumentType')}")
    else: print(f'  {s:10} 없음')
if spark: print('  spark 메타 키:', sorted(next(iter(spark.values())).keys()))

# ── 2) chart(한 종목) — 메타 전부
print('\n== 2) 야후 v8 chart (한 종목씩, 몇 개만)')
for s in ['^GSPC', 'ES=F', '^N225', '^STOXX50E', '^TNX', 'CL=F', '^TOPX', 'HSI=F', 'FDAX=F']:
    st, b, dt = get(f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?interval=1m&range=1d')
    if st == 200:
        m = json.loads(b)['chart']['result'][0]['meta']; ctp = m.get('currentTradingPeriod') or {}
        print(f"  {s:10} {st} {dt:.2f}초 값 {m.get('regularMarketPrice')} 전일 {m.get('chartPreviousClose')} 시각 {hm(m.get('regularMarketTime'), m.get('gmtoffset'))} {m.get('exchangeTimezoneName')} 지연 {m.get('exchangeDataDelayedBy')} 정규장 {hm((ctp.get('regular') or {}).get('start'), m.get('gmtoffset'))}~{hm((ctp.get('regular') or {}).get('end'), m.get('gmtoffset'))} 이름 {m.get('shortName') or m.get('longName')}")
    else: print(f'  {s:10} {st} {dt:.2f}초 {b[:120]}')

# ── 3) quote + crumb(한 번에 전부 — 장 상태·지연·현지 시각)
print('\n== 3) 야후 v7 quote + crumb')
cj = http.cookiejar.CookieJar(); op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
st0, _, _ = get('https://fc.yahoo.com', op)
st1, crumb, _ = get('https://query1.finance.yahoo.com/v1/test/getcrumb', op)
crumb = crumb.decode(errors='replace') if isinstance(crumb, bytes) else ''
print(f'  쿠키 {st0} · crumb {st1} {crumb[:20]!r} · 쿠키 수 {len(cj)}')
quote = {}
if st1 == 200 and crumb:
    for i in range(0, len(allsym), 40):
        part = allsym[i:i + 40]
        st, b, dt = get('https://query1.finance.yahoo.com/v7/finance/quote?' + urllib.parse.urlencode({'symbols': ','.join(part), 'crumb': crumb}), op)
        print(f'  묶음 {i // 40 + 1}: {st} {dt:.2f}초')
        if st == 200:
            for q in json.loads(b)['quoteResponse']['result']: quote[q['symbol']] = q
for s in allsym:
    q = quote.get(s)
    if q: print(f"  {s:10} {q.get('marketState'):8} 값 {q.get('regularMarketPrice')} {q.get('regularMarketChangePercent')}% 전일 {q.get('regularMarketPreviousClose')} 시각 {hm(q.get('regularMarketTime'), (q.get('gmtOffSetMilliseconds') or 0) // 1000)} {q.get('exchangeTimezoneShortName')} 지연 {q.get('exchangeDataDelayedBy')} 이름 {q.get('shortName')}")
    elif quote: print(f'  {s:10} 없음')

# ── 4) stooq(대체 — CSV 여러 종목)
print('\n== 4) stooq CSV')
STQ = ['^spx', '^dji', '^ndq', '^ndx', '^nkx', '^hsi', '^shc', '^dax', '^ukx', '^cac', 'es.f', 'nq.f', 'cl.f', 'gc.f', '10usy.b', 'dx.f']
st, b, dt = get('https://stooq.com/q/l/?' + urllib.parse.urlencode({'s': ' '.join(STQ), 'f': 'sd2t2ohlcp', 'h': '', 'e': 'csv'}))
print(f'  {st} {dt:.2f}초'); print('  ' + (b.decode(errors='replace') if isinstance(b, bytes) else '')[:900].replace('\n', '\n  '))

# ── 5) 15초마다 spark 를 1분간(막히는지)
print('\n== 5) spark 15초 간격 4번(막힘 시험)')
for k in range(4):
    st, b, dt = get('https://query1.finance.yahoo.com/v7/finance/spark?' + urllib.parse.urlencode({'symbols': ','.join(allsym[:20]), 'range': '1d', 'interval': '5m'}))
    st2, b2, dt2 = get('https://query1.finance.yahoo.com/v7/finance/spark?' + urllib.parse.urlencode({'symbols': ','.join(allsym[20:40]), 'range': '1d', 'interval': '5m'}))
    print(f'  {k + 1}: {st}/{st2} {dt:.2f}/{dt2:.2f}초'); time.sleep(15)
print('끝')

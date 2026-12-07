#!/usr/bin/env python3
"""돈의 흐름 — 과거 분 자료를 받을 수 있는 곳 시험(로그만, 저장 안 함). 2026-12-07.
무료 경로(네이버·다음·한국투자)에 지난 날짜를 넣어 보고 '몇 줄이 오는지·어느 시각부터 어느 시각까지인지'만 찍는다."""
import datetime as dt, json, os, re, sys, time
import requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KST = dt.timezone(dt.timedelta(hours=9))
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
S = requests.Session(); S.headers.update({'User-Agent': UA, 'Accept-Language': 'ko-KR,ko;q=0.9'})
DAYS = ['20261207', '20261204', '20261201', '20261102', '20260901', '20260601', '20251201', '20241202', '20211201']

def stage2():
    """2차(2026-12-07): 분 단위가 없을 때 쓸 '일별' 투자자별 과거치가 어디까지 받아지는지 — 주식(코스피·코스닥)과 선물."""
    from reach.kis import KIS
    k = KIS(gap=0.5)
    if not k.ok(): print('KIS 키 없음'); return
    Q = '/uapi/domestic-stock/v1/quotations/'
    print('■ 한국투자 시장별 투자자매매동향(일별) FHPTJ04040000 — 과거 범위', flush=True)
    for a, b, nm in (('KSP', '0001', '코스피'), ('KSQ', '1001', '코스닥'), ('K2I', 'F001', '코스피200 선물'), ('K2I', 'OC01', '콜옵션'), ('K2I', 'OP01', '풋옵션'), ('KQI', 'F002', '코스닥150 선물')):
        for d in ('20261204', '20220103', '20180102', '20150105', '20120102', '20080102', '20040102', '20000104'):
            for div in (('U',) if a in ('KSP', 'KSQ') else ('U', 'F')):
                r = k.get(Q + 'inquire-investor-daily-by-market', 'FHPTJ04040000', {'FID_COND_MRKT_DIV_CODE': div, 'FID_INPUT_ISCD': b, 'FID_INPUT_DATE_1': d, 'FID_INPUT_ISCD_1': a, 'FID_INPUT_DATE_2': d, 'FID_INPUT_ISCD_2': b}, tries=2)
                rs = r.get('output') if isinstance(r.get('output'), list) else []
                ds = sorted({x.get('stck_bsop_date') for x in rs if x.get('stck_bsop_date')})
                ex = ''
                if rs:
                    x = rs[0]; ex = ' · 첫 줄 외국인 %s 개인 %s 기관 %s (백만원)' % (x.get('frgn_ntby_tr_pbmn'), x.get('prsn_ntby_tr_pbmn'), x.get('orgn_ntby_tr_pbmn'))
                print(f'  {nm}({a}/{b}, 구분 {div}) 기준일 {d} → {r.get("rt_cd")} {str(r.get("msg1", "")).strip()[:30]} · {len(rs)}줄 · {ds[:1]}~{ds[-1:]}{ex}', flush=True)
                if rs and d == '20261204': print('     칸:', [c for c in rs[0].keys() if c.endswith('ntby_tr_pbmn')], flush=True)
    print('\n끝', dt.datetime.now(KST).strftime('%H:%M:%S'))

if 'all' not in sys.argv:
    stage2(); sys.exit(0)


def get(url, params=None, ref=None, enc=None):
    time.sleep(1.2)
    try:
        r = S.get(url, params=params, headers={'Referer': ref} if ref else None, timeout=20)
        if enc: r.encoding = enc
        return r.status_code, r.text
    except Exception as e:
        return -1, repr(e)[:150]

def cells(html):
    rows = []
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', html, flags=re.S):
        tds = [re.sub(r'<[^>]+>|&nbsp;|\s+', ' ', x).strip() for x in re.findall(r'<td[^>]*>(.*?)</td>', tr, flags=re.S)]
        if len(tds) >= 4 and re.match(r'^\d{2}[:.]\d{2}', tds[0]): rows.append(tds)
    return rows

def last_page(html):
    m = re.search(r'pgRR.*?page=(\d+)', html, flags=re.S)
    return int(m.group(1)) if m else 1

def naver_table(tag, url, base, pick_last=True):
    print(f'\n■ {tag}', flush=True)
    for d in DAYS:
        p = dict(base(d)); p['page'] = 1
        st, tx = get(url, p, ref='https://finance.naver.com/sise/', enc='euc-kr')
        rows = cells(tx) if st == 200 else []
        lp = last_page(tx) if st == 200 else 0
        line = f'  {d} → HTTP {st} · {len(tx)}자 · 1쪽 {len(rows)}줄 · 마지막 쪽 {lp}'
        if rows: line += f' · 첫 줄 {rows[0][:6]}'
        if rows and lp > 1 and pick_last:
            p['page'] = lp; st2, tx2 = get(url, p, ref='https://finance.naver.com/sise/', enc='euc-kr'); r2 = cells(tx2) if st2 == 200 else []
            if r2: line += f' · 끝 쪽 마지막 줄 {r2[-1][:4]}'
            if lp > 3:
                p['page'] = 2; st3, tx3 = get(url, p, enc='euc-kr'); r3 = cells(tx3) if st3 == 200 else []
                if r3: line += f' · 2쪽 시각 {[x[0] for x in r3][:10]}'
        print(line, flush=True)
        if st != 200 and d == DAYS[0]: print('   응답 앞부분:', tx[:200].replace('\n', ' '), flush=True)

naver_table('네이버 투자자별 시간별 코스피(investorDealTrendTime sosok=01)', 'https://finance.naver.com/sise/investorDealTrendTime.naver', lambda d: {'bizdate': d, 'sosok': '01'})
naver_table('네이버 투자자별 시간별 코스닥(sosok=02)', 'https://finance.naver.com/sise/investorDealTrendTime.naver', lambda d: {'bizdate': d, 'sosok': '02'})
naver_table('네이버 투자자별 시간별 선물(sosok=03)', 'https://finance.naver.com/sise/investorDealTrendTime.naver', lambda d: {'bizdate': d, 'sosok': '03'})
naver_table('네이버 프로그램 매매 시간별 코스피(programDealTrendTime)', 'https://finance.naver.com/sise/programDealTrendTime.naver', lambda d: {'bizdate': d, 'sosok': '01'})
naver_table('네이버 지수 시간별 코스피(sise_index_time)', 'https://finance.naver.com/sise/sise_index_time.naver', lambda d: {'code': 'KOSPI', 'thistime': d + '153000'})
naver_table('네이버 지수 시간별 코스닥(sise_index_time)', 'https://finance.naver.com/sise/sise_index_time.naver', lambda d: {'code': 'KOSDAQ', 'thistime': d + '153000'})

print('\n■ 네이버 차트 자료(JSON)', flush=True)
for d in DAYS:
    st, tx = get('https://api.stock.naver.com/chart/domestic/index/KOSPI/minute', {'startDateTime': d + '0900', 'endDateTime': d + '1530'}, ref='https://m.stock.naver.com/')
    n = '?'; ex = ''
    try:
        j = json.loads(tx); n = len(j) if isinstance(j, list) else len(j.get('priceInfos', j)); ex = json.dumps((j if isinstance(j, list) else j.get('priceInfos', []))[:1], ensure_ascii=False)[:200]
    except Exception: ex = tx[:120].replace('\n', ' ')
    print(f'  api.stock 지수 1분 {d} → HTTP {st} · {n}개 · {ex}', flush=True)
st, tx = get('https://fchart.stock.naver.com/siseJson.nhn', {'symbol': 'KOSPI', 'requestType': 1, 'startTime': '20241101', 'endTime': '20261207', 'timeframe': 'minute'}, ref='https://finance.naver.com/')
ts = re.findall(r'"(\d{12})"', tx)
print(f'  fchart siseJson 지수 분 → HTTP {st} · {len(tx)}자 · 시각 {len(ts)}개 · {ts[:1]} ~ {ts[-1:]}', flush=True)
for path in ('index/KOSPI/trend', 'index/KOSPI/investor', 'index/KOSPI/integration', 'index/KOSPI/dealTrend', 'domestic/index/KOSPI/investor'):
    st, tx = get('https://m.stock.naver.com/api/' + path, {'bizdate': '20261204', 'pageSize': 10}, ref='https://m.stock.naver.com/')
    print(f'  m.stock {path} → HTTP {st} · {len(tx)}자 · {tx[:260]!r}', flush=True)

print('\n■ 다음 금융', flush=True)
for u, p in (('https://finance.daum.net/api/investor/KOSPI/days', {'perPage': 5, 'page': 1}),
             ('https://finance.daum.net/api/investor/KOSPI/time', {'perPage': 5, 'page': 1}),
             ('https://finance.daum.net/api/market_index/times', {'market': 'KOSPI', 'perPage': 5, 'page': 1}),
             ('https://finance.daum.net/api/charts/D0011001/1/minutes', {'limit': 5, 'adjusted': 'true'})):
    st, tx = get(u, p, ref='https://finance.daum.net/domestic/investors')
    print(f'  {u.split("/api/")[1]} → HTTP {st} · {len(tx)}자 · {tx[:300]!r}', flush=True)

print('\n■ 한국투자(KIS)', flush=True)
try:
    from reach.kis import KIS
    k = KIS(gap=0.5)
    if not k.ok(): raise SystemExit('KIS 키 없음')
    Q = '/uapi/domestic-stock/v1/quotations/'
    def rows(r): return r.get('output2') if isinstance(r.get('output2'), list) else (r.get('output') if isinstance(r.get('output'), list) else ([r['output']] if r.get('output') else []))
    def span(rs):
        ds = sorted({x.get('stck_bsop_date') for x in rs if x.get('stck_bsop_date')}); hs = sorted({x.get('stck_cntg_hour') or x.get('bsop_hour') or x.get('bstp_cntg_hour') for x in rs if (x.get('stck_cntg_hour') or x.get('bsop_hour') or x.get('bstp_cntg_hour'))})
        return f'날짜 {ds[:1]}~{ds[-1:]} 시각 {hs[:1]}~{hs[-1:]}'
    def show(tag, r):
        rs = rows(r); print(f'  {tag} → {r.get("rt_cd")} {str(r.get("msg1", "")).strip()[:36]} · {len(rs)}줄 · {span(rs)} · 칸 {list(rs[0].keys())[:8] if rs else []}', flush=True)
    for d in ('20261204', '20261102', '20260601', '20251208'):
        show(f'지수 분봉(FHKUP03500200) 날짜 {d} 넣음', k.get(Q + 'inquire-time-indexchartprice', 'FHKUP03500200', {'FID_COND_MRKT_DIV_CODE': 'U', 'FID_ETC_CLS_CODE': '0', 'FID_INPUT_ISCD': '0001', 'FID_INPUT_HOUR_1': '60', 'FID_PW_DATA_INCU_YN': 'Y', 'FID_INPUT_DATE_1': d}, tries=2))
        for code in ('0001', '1001', '2001'):
            show(f'주식 과거분봉 TR에 지수(U/{code}) {d}', k.get(Q + 'inquire-time-dailychartprice', 'FHKST03010230', {'FID_COND_MRKT_DIV_CODE': 'U', 'FID_INPUT_ISCD': code, 'FID_INPUT_HOUR_1': '153000', 'FID_INPUT_DATE_1': d, 'FID_PW_DATA_INCU_YN': 'N', 'FID_FAKE_TICK_INCU_YN': ''}, tries=2))
        show(f'업종 일자별 분봉(FHKUP03500300?) {d}', k.get(Q + 'inquire-time-dailyindexchartprice', 'FHKUP03500300', {'FID_COND_MRKT_DIV_CODE': 'U', 'FID_INPUT_ISCD': '0001', 'FID_INPUT_HOUR_1': '153000', 'FID_INPUT_DATE_1': d, 'FID_PW_DATA_INCU_YN': 'N'}, tries=1))
        show(f'투자자(시세)에 날짜 {d}', k.get(Q + 'inquire-investor-time-by-market', 'FHPTJ04030000', {'FID_INPUT_ISCD': 'KSP', 'FID_INPUT_ISCD_2': '0001', 'FID_INPUT_DATE_1': d}, tries=2))
        show(f'프로그램 종합(시간)에 날짜 {d}', k.get(Q + 'comp-program-trade-today', 'FHPPG04600101', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_MRKT_CLS_CODE': 'K', 'FID_SCTN_CLS_CODE': '', 'FID_INPUT_ISCD': '', 'FID_COND_MRKT_DIV_CODE1': '', 'FID_INPUT_HOUR_1': '', 'FID_INPUT_DATE_1': d}, tries=2))
    for code, nm in (('069500', 'KODEX 200'), ('229200', 'KODEX 코스닥150')):
        for d in ('20261204', '20260601', '20251215', '20251205', '20251125'):
            show(f'{nm} 과거 1분봉 {d}', k.get(Q + 'inquire-time-dailychartprice', 'FHKST03010230', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_HOUR_1': '153000', 'FID_INPUT_DATE_1': d, 'FID_PW_DATA_INCU_YN': 'N', 'FID_FAKE_TICK_INCU_YN': ''}, tries=2))
except SystemExit as e: print(' ', e)
except Exception as e: print('  KIS 시험 오류:', type(e).__name__, str(e)[:200])
print('\n끝', dt.datetime.now(KST).strftime('%H:%M:%S'))

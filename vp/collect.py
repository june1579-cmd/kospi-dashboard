#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""매물대 — 자료 모으기 (2026-12-09 사용자 요청 "매물대 코스피 선물 대형주 대시보드")

읽기만 하는 곳(로그인·비밀값 없음)
  · deriv-research 가지(워크플로가 --src 에 풀어 줌): kospi_long.csv(코스피 일봉 1996~, 거래량·거래대금) · k200_long.csv(코스피200 일봉)
    · fut_front_daily.csv(코스피200 선물 최근월물 주간·야간 일봉 2008~) · opt_chain_daily.csv.gz(옵션 월물 행사가별 미결제 2015~)
  · reach-bars 가지(--rb): bars/fut(선물 주간 1분봉) · bars/etf(KODEX 200 1분봉) · bars/n20(야간선물 18:00~20:07 1분봉)
  · main: data/idx_ohlc.csv(지수 시가·고가·저가·종가 — 최근 날 보충) · money/data/inv_kospi.csv(코스피 투자자별 순매수, 억원)
          · docs/fo/data/kr_fut.csv(선물 투자자별 순매수 계약) · docs/fo/data/tables.json(오늘의 옵션 벽) · theme/data/themes.json(시가총액)
  · 공개 웹: 네이버 일봉(siseJson, 수정주가) → 야후 → 한국투자 일봉 순 · 네이버 종목별 외국인·기관 순매매(item/frgn)
한국투자(조회만, --kis 일 때만)
  · 대형주 10종목 그날 1분봉(장 마감 뒤, 하루 약 40건) — 지난 7일 안의 빈 날만
  · --backfill 일 때만 지난 1년치 채우기(오래된 날부터, --max-days 까지). PC 분봉 수집기가 끝나기 전에는 워크플로가 이 칼을 넣지 않는다
    (태양·그림자 lead-bars 와 같은 규칙 — 수집기와 한도를 다투지 않게).
쓰는 곳: vp-data 가지(--vd) daily/*.csv · bars/stk/YYYY-MM.csv.gz · state.json
받지 못한 값은 비운다(추정으로 채우지 않음). 주문은 하지 않는다.
"""
import argparse, csv, gzip, io, json, math, os, re, sys, time
import numpy as np
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
HERE = os.path.dirname(os.path.abspath(__file__))
KST = timezone(timedelta(hours=9))
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
LOG = []


def log(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.append(s[:300])


def now():
    return datetime.now(KST)


def holidays():
    try: return set(json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays') or [])
    except Exception: return set()


HOL = holidays()


def is_tday(d):
    return d.weekday() < 5 and d.isoformat() not in HOL


def unfinished(d_iso, close_hm=1545):
    """오늘이고 아직 장이 끝나지 않았으면 True — 그 봉·그 날 값은 쓰지 않는다(장중에 받은 반쪽 값이 쌓이지 않게)"""
    n = now()
    return d_iso >= n.date().isoformat() and (n.hour * 100 + n.minute) < close_hm


def fnum(v):
    try:
        s = str(v).replace(',', '').strip()
        if s in ('', '-', 'nan', 'None'): return None
        return float(s)
    except Exception:
        return None


def http():
    import requests
    s = requests.Session(); s.headers.update({'User-Agent': UA, 'Accept-Language': 'ko-KR,ko;q=0.9'})
    return s


def get(s, url, tries=3, timeout=30, **kw):
    last = None
    for i in range(tries):
        try:
            r = s.get(url, timeout=timeout, **kw)
            if r.status_code == 200: return r
            last = f'HTTP {r.status_code}'
        except Exception as e:
            last = type(e).__name__
        time.sleep(1.5 * (i + 1))
    log('  받기 실패', url[:90], last)
    return None


# ───────────────────────── 파일 도구
def read_csv(path, enc='utf-8-sig'):
    if not os.path.exists(path): return []
    op = gzip.open if path.endswith('.gz') else open
    with op(path, 'rt', encoding=enc, newline='') as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, cols):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    op = gzip.open if path.endswith('.gz') else open
    with op(tmp, 'wt', encoding='utf-8', newline='') as f:
        w = csv.writer(f); w.writerow(cols)
        for r in rows: w.writerow([('' if r.get(c) is None else r.get(c)) for c in cols])
    os.replace(tmp, path)


# ───────────────────────── 대상
def universe(vd_state):
    u = json.load(open(os.path.join(HERE, 'universe.json'), encoding='utf-8'))
    try:
        age = (now().date() - date.fromisoformat(u['asof'])).days
    except Exception:
        age = 999
    if age >= 90:
        try:
            M = json.load(open(os.path.join(ROOT, 'theme', 'data', 'themes.json'), encoding='utf-8'))
            rows = [(c, v) for c, v in M['stocks'].items() if v[1] == 'K' and c.endswith('0') and not re.search(r'우[A-Z]?$|우\(', v[0])]
            rows.sort(key=lambda x: -(x[1][3] or 0))
            new = [{'id': c, 'name': v[0], 'mcap_eok': v[3]} for c, v in rows[:10]]
            old = [s['id'] for s in u['stocks']]
            if [s['id'] for s in new] != old:
                u['notes'] = (u.get('notes') or [])[-9:] + [f"{now():%Y-%m-%d} 시가총액 상위 10 다시 뽑음: 빠짐 {sorted(set(old) - {s['id'] for s in new})} · 들어옴 {sorted({s['id'] for s in new} - set(old))}"]
            u['stocks'] = new; u['asof'] = now().date().isoformat()
            json.dump(u, open(os.path.join(HERE, 'universe.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            log('대상 다시 뽑음', [s['name'] for s in new])
        except Exception as e:
            log('대상 다시 뽑기 실패(그대로 씀)', type(e).__name__)
    return u


# ───────────────────────── 일봉: 코스피·코스피200·선물
def kospi_daily(src):
    rows = read_csv(os.path.join(src, 'kospi_long.csv'))
    out = {}
    for r in rows:
        d = (r.get('날짜') or '').strip()
        if not re.match(r'\d{4}-\d{2}-\d{2}$', d): continue
        o, h, l, c, v, val = (fnum(r.get(k)) for k in ('시가', '고가', '저가', '종가', '거래량', '거래대금'))
        if not (c and h and l): continue
        if not o: o = c
        out[d] = {'date': d, 'o': o, 'h': h, 'l': l, 'c': c, 'v': v if v and v > 0 else None, 'val': val if val and val > 0 else None, 'src': 'deriv:kospi_long'}
    # 최근 날 보충(시가·고가·저가·종가만 — 거래량은 비움)
    for r in read_csv(os.path.join(ROOT, 'data', 'idx_ohlc.csv')):
        if r.get('idx') != 'kospi': continue
        d = r['date']
        if d in out or unfinished(d): continue
        o, h, l, c = (fnum(r.get(k)) for k in ('open', 'high', 'low', 'close'))
        if c and h and l: out[d] = {'date': d, 'o': o or c, 'h': h, 'l': l, 'c': c, 'v': None, 'val': None, 'src': 'main:idx_ohlc(거래량 없음)'}
    return [out[d] for d in sorted(out)]


def k200_daily(src):
    out = {}
    for r in read_csv(os.path.join(src, 'k200_long.csv')):
        d = (r.get('날짜') or '').strip(); c = fnum(r.get('종가'))
        if re.match(r'\d{4}-\d{2}-\d{2}$', d) and c: out[d] = c
    for r in read_csv(os.path.join(ROOT, 'data', 'idx_ohlc.csv')):
        if r.get('idx') == 'k200' and r['date'] not in out and fnum(r.get('close')): out[r['date']] = fnum(r['close'])
    return out


def cm_from_name(nm):
    m = re.search(r'(\d{6})', nm or '')
    return m.group(1) if m else None


def cm_from_code(code):
    """한국투자 선물 단축코드 A01 + 연도 끝자리 + 월(예 A01612 → 202612)"""
    m = re.match(r'A01(\d)(\d{2})$', str(code or ''))
    if not m: return None
    y = 2020 + int(m.group(1))
    return f'{y}{m.group(2)}'


def fut_daily(src, k200):
    """주간·야간 일봉 + 월물별 이어 붙이기 값(adj). 이어 붙이기: 월물이 바뀐 날 t 에 Δ = 베이시스(t) − 베이시스(t−1),
    그 전 날들의 값에 Δ 를 더해(뒤에서 앞으로 누적) 지금 월물 값 눈금으로 맞춘다."""
    day, night = {}, {}
    for r in read_csv(os.path.join(src, 'fut_front_daily.csv')):
        dd = r.get('TRD_DD') or ''
        m = re.match(r'(\d{4})/(\d{2})/(\d{2}) \((주간|야간)\)', dd)
        if not m: continue
        d = f'{m.group(1)}-{m.group(2)}-{m.group(3)}'
        o, h, l, c, v, val, oi = (fnum(r.get(k)) for k in ('TDD_OPNPRC', 'TDD_HGPRC', 'TDD_LWPRC', 'TDD_CLSPRC', 'ACC_TRDVOL', 'ACC_TRDVAL', 'ACC_OPNINT_QTY'))
        if not (c and h and l): continue
        rec = {'date': d, 'cm': cm_from_name(r.get('ISU_NM')), 'o': o or c, 'h': h, 'l': l, 'c': c, 'v': v, 'val': val, 'oi': oi}
        (day if m.group(4) == '주간' else night)[d] = rec
    ds = sorted(day)
    # 월물이 바뀐 날의 Δ
    adj_cm = {}; cum = 0.0; rolls = []
    for i in range(len(ds) - 1, 0, -1):
        a, b = day[ds[i - 1]], day[ds[i]]
        adj_cm.setdefault(b['cm'], cum)
        if a['cm'] != b['cm']:
            # 선물 종가(15:45)와 현물 종가(15:30)의 15분 차이 때문에 하루 베이시스가 흔들려, 바꾸기 앞 5일·뒤 5일의 가운데값으로 잰다
            def med(js):
                v = [day[ds[j]]['c'] - k200[ds[j]] for j in js if 0 <= j < len(ds) and ds[j] in k200]
                return float(np.median(v)) if v else None
            ba = med(range(i - 5, i)); bb = med(range(i, i + 5))
            dlt = (bb - ba) if (ba is not None and bb is not None) else 0.0
            cum += dlt; rolls.append((ds[i], a['cm'], b['cm'], round(dlt, 3)))
            adj_cm.setdefault(a['cm'], cum)
    if ds: adj_cm.setdefault(day[ds[0]]['cm'], cum)
    return day, night, adj_cm, rolls


# ───────────────────────── 일봉: 대형주
def naver_daily(s, code, start):
    url = (f'https://fchart.stock.naver.com/siseJson.nhn?symbol={code}&requestType=1&startTime={start}'
           f'&endTime={now():%Y%m%d}&timeframe=day')
    r = get(s, url)
    if not r: return None
    rows = re.findall(r'\[\s*"(\d{8})"\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)', r.text)
    out = []
    for d, o, h, l, c, v in rows:
        o, h, l, c, v = float(o), float(h), float(l), float(c), float(v)
        if c <= 0 or h <= 0 or l <= 0: continue
        out.append({'date': f'{d[:4]}-{d[4:6]}-{d[6:]}', 'o': o or c, 'h': h, 'l': l, 'c': c, 'v': v, 'src': 'naver'})
    return out


def yahoo_daily(s, code, start):
    p1 = int(datetime.strptime(start, '%Y%m%d').replace(tzinfo=timezone.utc).timestamp()); p2 = int(time.time()) + 86400
    for host in ('query1', 'query2'):
        r = get(s, f'https://{host}.finance.yahoo.com/v8/finance/chart/{code}.KS?period1={p1}&period2={p2}&interval=1d', tries=2)
        if not r: continue
        try:
            j = r.json()['chart']['result'][0]; ts = j['timestamp']; q = j['indicators']['quote'][0]
        except Exception:
            continue
        out = []
        for i, t in enumerate(ts):
            o, h, l, c, v = (q[k][i] for k in ('open', 'high', 'low', 'close', 'volume'))
            if not (c and h and l): continue
            d = datetime.fromtimestamp(t, KST).date().isoformat()
            out.append({'date': d, 'o': o or c, 'h': h, 'l': l, 'c': c, 'v': v or 0, 'src': 'yahoo'})
        if out: return out
    return None


def kis_daily(kis, code, start):
    out = {}; end = now().date()
    st = datetime.strptime(start, '%Y%m%d').date()
    for _ in range(80):
        r = kis.get('/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice', 'FHKST03010100', {
            'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': st.strftime('%Y%m%d'),
            'FID_INPUT_DATE_2': end.strftime('%Y%m%d'), 'FID_PERIOD_DIV_CODE': 'D', 'FID_ORG_ADJ_PRC': '0'}, tries=3)
        rows = [x for x in (r.get('output2') or []) if x.get('stck_bsop_date')]
        if not rows: break
        for x in rows:
            d = x['stck_bsop_date']; o, h, l, c, v, val = (fnum(x.get(k)) for k in ('stck_oprc', 'stck_hgpr', 'stck_lwpr', 'stck_clpr', 'acml_vol', 'acml_tr_pbmn'))
            if c and h and l: out[d] = {'date': f'{d[:4]}-{d[4:6]}-{d[6:]}', 'o': o or c, 'h': h, 'l': l, 'c': c, 'v': v or 0, 'val': val, 'src': 'kis'}
        e2 = datetime.strptime(min(x['stck_bsop_date'] for x in rows), '%Y%m%d').date() - timedelta(days=1)
        if e2 < st or e2 >= end: break
        end = e2
    return [out[k] for k in sorted(out)] or None


def stock_daily(s, kis, code, vd, st):
    path = os.path.join(vd, 'daily', f'stk_{code}.csv'); have = {r['date']: r for r in read_csv(path)}
    start = '19990101' if not have else (date.fromisoformat(max(have)) - timedelta(days=45)).strftime('%Y%m%d')
    got, used = None, None
    for nm, fn in (('naver', lambda: naver_daily(s, code, start)), ('yahoo', lambda: yahoo_daily(s, code, start)),
                   ('kis', lambda: kis_daily(kis, code, start) if kis else None)):
        try: got = fn()
        except Exception as e: log('  ', code, nm, '오류', type(e).__name__); got = None
        if got and len(got) >= (5 if have else 200): used = nm; break
    if not got:
        st['fail'].append(f'일봉 {code}'); return len(have)
    # 수정주가가 바뀌었는지(액면분할 등): 겹치는 날 종가가 2% 넘게 다르면 처음부터 다시 받는다
    if have:
        diff = [abs(float(have[r['date']]['c']) / r['c'] - 1) for r in got if r['date'] in have and float(have[r['date']]['c']) > 0]
        if diff and max(diff) > 0.02:
            log('  ', code, '겹치는 날 값이 달라(수정주가 변경) 처음부터 다시 받음')
            have = {}
            try: got = naver_daily(s, code, '19990101') or yahoo_daily(s, code, '19990101') or got
            except Exception: pass
    for r in got: have[r['date']] = r
    rows = [have[d] for d in sorted(have) if not unfinished(d)]
    write_csv(path, rows, ['date', 'o', 'h', 'l', 'c', 'v', 'src'])
    st['src'][f'stk_{code}'] = used; return len(rows)


# ───────────────────────── 투자자별
def inv_kospi():
    rows = read_csv(os.path.join(ROOT, 'money', 'data', 'inv_kospi.csv'))
    inst = ['금융투자', '보험', '투신', '사모', '은행', '기타금융', '연기금']
    out = []
    for r in rows:
        f = fnum(r.get('외국인')); f2 = fnum(r.get('기타외국인')) or 0.0
        ins = [fnum(r.get(k)) for k in inst]; ind = fnum(r.get('개인'))
        out.append({'date': r['date'], 'frg': (f + f2) if f is not None else None,
                    'ins': sum(x for x in ins if x is not None) if any(x is not None for x in ins) else None, 'ind': ind})
    return out    # 억원


def inv_fut():
    out = []
    for r in read_csv(os.path.join(ROOT, 'docs', 'fo', 'data', 'kr_fut.csv')):
        out.append({'date': r['date'], 'frg': fnum(r.get('foreign_ct')), 'ins': fnum(r.get('inst_ct')), 'ind': fnum(r.get('indiv_ct'))})
    return out    # 계약


def _num(x):
    try: return float(str(x).replace(',', '').replace('+', '').strip())
    except Exception: return None


def naver_m_trend(s, code, max_rows):
    """네이버 증권 모바일 API — 날마다 외국인·기관·개인 순매수 수량(bizdate 로 앞날짜로 넘김)"""
    out = {}; biz = ''; last = None
    for _ in range(max(1, max_rows // 60 + 1)):
        url = f'https://m.stock.naver.com/api/stock/{code}/trend?pageSize=60' + (f'&bizdate={biz}' if biz else '')
        r = get(s, url, tries=2, timeout=20, headers={'Referer': 'https://m.stock.naver.com/', 'Accept': 'application/json'})
        if not r: break
        try: js = r.json()
        except Exception:
            log('  네이버 모바일 응답이 JSON 이 아님', r.text[:120].replace('\n', ' ')); break
        rows = js if isinstance(js, list) else (js.get('result') or js.get('data') or js.get('trends') or [])
        if not rows: break
        for x in rows:
            d = str(x.get('bizdate') or x.get('localTradedAt') or '')[:10].replace('-', '')
            if len(d) != 8: continue
            out[d] = {'date': f'{d[:4]}-{d[4:6]}-{d[6:]}', 'frg': _num(x.get('foreignerPureBuyQuant')), 'ins': _num(x.get('organPureBuyQuant')),
                      'ind': _num(x.get('individualPureBuyQuant'))}
        first = min(out) if out else None
        if not first or first == last or len(out) >= max_rows: break
        last = first; biz = (datetime.strptime(first, '%Y%m%d') - timedelta(days=1)).strftime('%Y%m%d')
        time.sleep(0.2)
    return [out[k] for k in sorted(out)]


def daum_inv(s, code, max_rows):
    """다음 금융 — 종목 투자자별(외국인·기관·개인 순매수 수량)"""
    out = {}; per = 100
    for page in range(1, max(1, max_rows // per) + 2):
        r = get(s, f'https://finance.daum.net/api/investor/days?symbolCode=A{code}&page={page}&perPage={per}&pagination=true', tries=2, timeout=20,
                headers={'Referer': f'https://finance.daum.net/quotes/A{code}', 'Accept': 'application/json'})
        if not r: break
        try: js = r.json()
        except Exception:
            log('  다음 응답이 JSON 이 아님', r.text[:120].replace('\n', ' ')); break
        rows = js.get('data') or []
        if not rows: break
        def pick(x, *keys):
            for k in x:
                kl = k.lower()
                if all(t in kl for t in keys): return _num(x[k])
            return None
        for x in rows:
            d = str(x.get('date', ''))[:10]
            if len(d) != 10: continue
            out[d] = {'date': d, 'frg': pick(x, 'foreign', 'volume'), 'ins': pick(x, 'institution', 'volume'), 'ind': pick(x, 'individual', 'volume')}
        if len(rows) < per or len(out) >= max_rows: break
        time.sleep(0.25)
    return [out[k] for k in sorted(out)]


def naver_frgn_page(s, code, page):
    r = get(s, f'https://finance.naver.com/item/frgn.naver?code={code}&page={page}', tries=2, timeout=20,
            headers={'Referer': f'https://finance.naver.com/item/main.naver?code={code}'})
    if not r: return None
    try: html = r.content.decode('euc-kr', 'replace')
    except Exception: html = r.text
    out = []
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', html, flags=re.S):
        m = re.search(r'(\d{4})\.(\d{2})\.(\d{2})', tr)
        if not m: continue
        cells = re.findall(r'<td[^>]*class="num"[^>]*>(.*?)</td>', tr, flags=re.S)
        vals = []
        for c in cells:
            t = re.sub(r'<[^>]+>', ' ', c); t = re.sub(r'\s+', '', t).replace(',', '').replace('%', '')
            vals.append(t)
        if len(vals) < 6: continue
        out.append({'date': f'{m.group(1)}-{m.group(2)}-{m.group(3)}', 'ins': _num(vals[4]), 'frg': _num(vals[5]), 'ind': None})
    if not out: log('  네이버 frgn 표를 못 읽음 — 길이', len(html), html[:100].replace('\n', ' '))
    return out


def kis_inv_stock(kis, code, start):
    out = {}; d = now().date()
    for _ in range(40):
        r = kis.get('/uapi/domestic-stock/v1/quotations/investor-trade-by-stock-daily', 'FHPTJ04160001', {
            'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': d.strftime('%Y%m%d'), 'FID_ORG_ADJ_PRC': '', 'FID_ETC_CLS_CODE': ''}, tries=2)
        rows = [x for x in (r.get('output2') or []) if x.get('stck_bsop_date')]
        if not rows: break
        for x in rows:
            dd = x['stck_bsop_date']
            out[dd] = {'date': f'{dd[:4]}-{dd[4:6]}-{dd[6:]}', 'frg': fnum(x.get('frgn_ntby_qty')), 'ins': fnum(x.get('orgn_ntby_qty')), 'ind': fnum(x.get('prsn_ntby_qty'))}
        d2 = datetime.strptime(min(x['stck_bsop_date'] for x in rows), '%Y%m%d').date() - timedelta(days=1)
        if d2.strftime('%Y%m%d') < start or d2 >= d: break
        d = d2
    return [out[k] for k in sorted(out)] or None


def stock_inv(s, kis, code, vd, st, max_rows=1300):
    """종목별 외국인·기관(·개인) 순매수 — 네이버 모바일 → 다음 → 네이버 표 → 한국투자 순으로, 처음 되는 곳"""
    path = os.path.join(vd, 'daily', f'inv_{code}.csv'); have = {r['date']: r for r in read_csv(path)}
    want = 60 if len(have) > 200 else max_rows
    got, src = [], None
    tries = [('naver_m', lambda: naver_m_trend(s, code, want)), ('daum', lambda: daum_inv(s, code, want))]
    def frgn():
        rows = []
        for p in range(1, (3 if want <= 60 else want // 20 + 2)):
            x = naver_frgn_page(s, code, p)
            if not x: break
            rows += x; time.sleep(0.25)
            if len(x) < 20: break
        return rows
    tries.append(('naver_frgn', frgn))
    if kis: tries.append(('kis', lambda: kis_inv_stock(kis, code, (now().date() - timedelta(days=5 * 366)).strftime('%Y%m%d')) or []))
    for nm_, fn in tries:
        try: got = fn() or []
        except Exception as e: log('  ', code, nm_, '오류', type(e).__name__, str(e)[:80]); got = []
        got = [r for r in got if r.get('frg') is not None or r.get('ins') is not None]
        if len(got) >= 10: src = nm_; break
        log('  ', code, nm_, '줄', len(got), '— 다음 출처로')
    if not got:
        st['fail'].append(f'투자자별 {code}'); return len(have)
    for r in got:
        have[r['date']] = {'date': r['date'], 'frg': r.get('frg'), 'ins': r.get('ins'), 'ind': r.get('ind'), 'src': src}
    rows = [have[d] for d in sorted(have) if not unfinished(d, 2030)]
    write_csv(path, rows, ['date', 'frg', 'ins', 'ind', 'src'])
    st['src'][f'inv_{code}'] = src; return len(rows)


# ───────────────────────── 옵션 벽
def second_thu(y, m):
    """코스피200 선물·옵션 만기 = 그달 둘째 목요일"""
    d = date(y, m, 1); d += timedelta(days=(3 - d.weekday()) % 7); return d + timedelta(days=7)


def option_walls(src):
    """월물 옵션 행사가별 미결제에서 날마다 최근월물의 콜 벽(콜 미결제가 가장 큰 행사가)·풋 벽(풋 미결제가 가장 큰 행사가)"""
    path = os.path.join(src, 'opt_chain_daily.csv.gz')
    if not os.path.exists(path): return []
    best = {}
    with gzip.open(path, 'rt', encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            d = r.get('날짜'); ym = r.get('ym'); K = fnum(r.get('K')); oi = fnum(r.get('oi')); cp = r.get('cp')
            if not (d and ym and K and oi) or cp not in ('C', 'P'): continue
            try: exp = second_thu(int(ym[:4]), int(ym[4:]))
            except Exception: continue
            if d > exp.isoformat(): continue
            key = (d, ym)
            b = best.setdefault(key, {'C': (0, None), 'P': (0, None), 'spot': fnum(r.get('spot'))})
            if oi > b[cp][0]: b[cp] = (oi, K)
    out = {}
    for (d, ym), b in best.items():
        if d in out and out[d]['ym'] <= ym: continue        # 가장 가까운 월물만
        out[d] = {'date': d, 'ym': ym, 'cw': b['C'][1], 'cw_oi': b['C'][0], 'pw': b['P'][1], 'pw_oi': b['P'][0], 'spot': b['spot'], 'src': 'deriv:opt_chain_daily'}
    # 오늘 값(선물옵션 판의 한국투자 임시값·KRX 확정값)
    try:
        t = json.load(open(os.path.join(ROOT, 'docs', 'fo', 'data', 'tables.json'), encoding='utf-8'))
        m1 = next((x for x in (t.get('kr_strike_top') or []) if x.get('id') == 'm1'), None)
        if m1 and m1.get('기준일'):
            d = m1['기준일']
            out[d] = {'date': d, 'ym': (m1.get('만기') or '').replace('월물 ', '').replace('-', ''), 'cw': m1.get('콜집중1'), 'cw_oi': m1.get('콜집중1_미결제'),
                      'pw': m1.get('풋집중1'), 'pw_oi': m1.get('풋집중1_미결제'), 'spot': m1.get('코스피200'), 'src': '선물옵션 판(' + str(m1.get('출처', ''))[:40] + ')'}
    except Exception as e:
        log('오늘 옵션 벽 읽기 실패', type(e).__name__)
    return [out[d] for d in sorted(out)]


# ───────────────────────── 1분봉: 대형주(한국투자 조회만)
Q = '/uapi/domestic-stock/v1/quotations/'


def minus1(hms):
    return (datetime.strptime(hms, '%H%M%S') - timedelta(minutes=1)).strftime('%H%M%S')


def kis_min_day(kis, code, ds):
    """하루치 KRX 1분봉(09:00~15:30) — lead/bars.py 의 받기와 같은 방식. 실패 None, 거래 없음 []"""
    hh, rows = '153000', {}
    for _ in range(8):
        r = kis.get(Q + 'inquire-time-dailychartprice', 'FHKST03010230', {
            'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_HOUR_1': hh,
            'FID_INPUT_DATE_1': ds, 'FID_PW_DATA_INCU_YN': 'N', 'FID_FAKE_TICK_INCU_YN': ''}, tries=3)
        if not r or r.get('rt_cd') != '0': return None
        allr = [x for x in (r.get('output2') or []) if x.get('stck_cntg_hour')]
        out = [x for x in allr if x.get('stck_bsop_date') == ds]
        if not out: break
        for x in out: rows[x['stck_cntg_hour']] = x
        first = min(x['stck_cntg_hour'] for x in out)
        if first <= '090000' or len(out) < len(allr): break
        hh = minus1(first)
    res = []
    for t in sorted(rows):
        x = rows[t]
        o, h, l, c, v = (fnum(x.get(k)) for k in ('stck_oprc', 'stck_hgpr', 'stck_lwpr', 'stck_prpr', 'cntg_vol'))
        if not c: continue
        res.append({'date': f'{ds[:4]}-{ds[4:6]}-{ds[6:]}', 'code': code, 'time': t, 'o': o or c, 'h': h or c, 'l': l or c, 'c': c, 'v': v or 0})
    return res


def load_month(vd, sub, ym):
    return read_csv(os.path.join(vd, 'bars', sub, f'{ym}.csv.gz'))


def stock_minutes(kis, codes, vd, st, backfill, max_days):
    """지난 7일 안의 빈 날(장 마감 뒤) + (backfill 이면) 1년 안의 빈 날을 오래된 날부터"""
    have = {}   # (code, date) 있음
    bdir = os.path.join(vd, 'bars', 'stk'); os.makedirs(bdir, exist_ok=True)
    for fn in sorted(os.listdir(bdir)):
        if not fn.endswith('.csv.gz'): continue
        for r in read_csv(os.path.join(bdir, fn)): have[(r['code'], r['date'])] = 1
    today = now().date(); hm = now().hour * 100 + now().minute
    days = []
    span = 366 if backfill else 7
    for k in range(span, -1, -1):
        d = today - timedelta(days=k)
        if not is_tday(d): continue
        if k == 0 and hm < 1540: continue
        days.append(d)
    want = [(c, d) for d in days for c in codes if (c, d.isoformat()) not in have]
    recent = [x for x in want if (today - x[1]).days <= 7]
    old = [x for x in want if (today - x[1]).days > 7]
    todo = recent + old[:max(0, max_days * len(codes) - len(recent))]
    log('1분봉(대형주): 빈 칸', len(want), '· 이번에 받을 칸', len(todo), '(최근 7일', len(recent), ')', '· 채우기' if backfill else '')
    if not todo: return 0
    bym = {}; n_ok = 0; n_bad = 0
    for c, d in todo:
        ds = d.strftime('%Y%m%d')
        r = kis_min_day(kis, c, ds)
        if r is None: r = kis_min_day(kis, c, ds)
        if r is None: n_bad += 1; continue
        if r: bym.setdefault(d.strftime('%Y-%m'), []).extend(r); n_ok += 1
        if n_bad >= 25 and n_ok == 0: log('  한국투자 1분봉이 계속 실패 — 멈춤'); break
    for ym, rows in bym.items():
        path = os.path.join(bdir, f'{ym}.csv.gz')
        old_rows = read_csv(path); key = {(r['code'], r['date'], r['time']) for r in rows}
        rows = [r for r in old_rows if (r['code'], r['date'], r['time']) not in key] + rows
        rows.sort(key=lambda r: (r['date'], r['code'], r['time']))
        write_csv(path, rows, ['date', 'code', 'time', 'o', 'h', 'l', 'c', 'v'])
    log('  받은 칸', n_ok, '· 실패', n_bad, '· 호출', getattr(kis, 'calls', '?'))
    st['minute_got'] = n_ok; st['minute_fail'] = n_bad
    return n_ok


def probe_idx_minute(kis, st):
    """코스피 지수 1분봉을 지난 날짜로 받을 수 있는지 한 번 시험(로그·state 에만, 저장 안 함)"""
    d = now().date() - timedelta(days=1)
    while not is_tday(d): d -= timedelta(days=1)
    res = {}
    try:
        r = kis.get(Q + 'inquire-time-indexchartprice', 'FHKUP03500200', {'FID_COND_MRKT_DIV_CODE': 'U', 'FID_ETC_CLS_CODE': '0', 'FID_INPUT_ISCD': '0001',
                                                                          'FID_INPUT_HOUR_1': '60', 'FID_PW_DATA_INCU_YN': 'Y'}, tries=2)
        rows = [x for x in (r.get('output2') or []) if x.get('stck_bsop_date')]
        ds = sorted({x['stck_bsop_date'] for x in rows})
        res['FHKUP03500200'] = {'rt': r.get('rt_cd'), 'rows': len(rows), 'dates': ds[:1] + ds[-1:], 'fields': list(rows[0].keys())[:14] if rows else []}
    except Exception as e:
        res['FHKUP03500200'] = {'err': type(e).__name__}
    st['idx_minute_probe'] = res; log('코스피 지수 1분봉 시험', json.dumps(res, ensure_ascii=False)[:300])


# ───────────────────────── 실행
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--vd', required=True); ap.add_argument('--src', required=True)
    ap.add_argument('--kis', action='store_true', help='한국투자 조회 쓰기(그날 1분봉·일봉 예비)')
    ap.add_argument('--backfill', action='store_true', help='지난 1년치 1분봉 채우기(PC 분봉 수집이 끝난 뒤에만)')
    ap.add_argument('--max-days', type=int, default=260, help='채우기 한 번에 받을 날 수(종목마다)')
    ap.add_argument('--skip-web', action='store_true')
    a = ap.parse_args()
    t0 = time.time()
    st_path = os.path.join(a.vd, 'state.json')
    try: st = json.load(open(st_path, encoding='utf-8'))
    except Exception: st = {}
    st.update({'run': now().strftime('%Y-%m-%d %H:%M'), 'fail': [], 'src': st.get('src') or {}})
    U = universe(st)
    codes = [x['id'] for x in U['stocks']]
    os.makedirs(os.path.join(a.vd, 'daily'), exist_ok=True)

    # 1) 지수·선물 일봉
    kd = kospi_daily(a.src); k2 = k200_daily(a.src)
    write_csv(os.path.join(a.vd, 'daily', 'kospi.csv'), kd, ['date', 'o', 'h', 'l', 'c', 'v', 'val', 'src'])
    day, night, adj_cm, rolls = fut_daily(a.src, k2)
    for nm, D in (('fut', day), ('futn', night)):
        rows = []
        for d in sorted(D):
            r = dict(D[d]); A = adj_cm.get(r['cm'], 0.0)
            r.update({'adj': round(A, 4), 'k200': k2.get(d)})
            rows.append(r)
        write_csv(os.path.join(a.vd, 'daily', f'{nm}.csv'), rows, ['date', 'cm', 'o', 'h', 'l', 'c', 'v', 'val', 'oi', 'adj', 'k200'])
    json.dump({'adj_cm': adj_cm, 'rolls': rolls[:40]}, open(os.path.join(a.vd, 'daily', 'fut_adj.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    log('코스피 일봉', len(kd), kd[0]['date'] if kd else '-', '~', kd[-1]['date'] if kd else '-', '· 선물 주간', len(day), '· 야간', len(night), '· 월물 바꿈', len(rolls))
    st['kospi_daily'] = {'n': len(kd), 'last': kd[-1]['date'] if kd else None}
    st['fut_daily'] = {'n': len(day), 'last': max(day) if day else None, 'night_n': len(night), 'night_last': max(night) if night else None}

    # 2) 투자자별(지수·선물) · 옵션 벽
    ik = inv_kospi(); write_csv(os.path.join(a.vd, 'daily', 'inv_kospi.csv'), ik, ['date', 'frg', 'ins', 'ind'])
    ifu = inv_fut(); write_csv(os.path.join(a.vd, 'daily', 'inv_fut.csv'), ifu, ['date', 'frg', 'ins', 'ind'])
    ow = option_walls(a.src); write_csv(os.path.join(a.vd, 'daily', 'walls.csv'), ow, ['date', 'ym', 'cw', 'cw_oi', 'pw', 'pw_oi', 'spot', 'src'])
    log('투자자별 코스피', len(ik), '· 선물', len(ifu), '· 옵션 벽', len(ow), ow[-1]['date'] if ow else '-')

    # 3) 대형주 일봉·투자자별(공개 웹 — 한국투자는 예비)
    kis = None
    if a.kis:
        try:
            from reach.kis import KIS
            kis = KIS(gap=0.25)
            if not kis.ok(): kis = None; log('한국투자 키 없음 — 한국투자 조회 건너뜀')
        except Exception as e:
            kis = None; log('한국투자 준비 실패', type(e).__name__)
    if not a.skip_web:
        s = http()
        for c in codes:
            n1 = stock_daily(s, kis, c, a.vd, st); n2 = stock_inv(s, kis, c, a.vd, st)
            log('  ', c, '일봉', n1, '· 투자자별', n2, '·', st['src'].get(f'stk_{c}'), st['src'].get(f'inv_{c}'))

    # 4) 대형주 1분봉(한국투자)
    if kis:
        if a.backfill: kis.gap = 0.2      # 1년치 채우기는 초당 5건(다른 수집과 한도를 나눠 씀)
        try: stock_minutes(kis, codes, a.vd, st, a.backfill, a.max_days)
        except Exception as e: log('1분봉 받기 오류', type(e).__name__, str(e)[:120]); st['fail'].append('1분봉')
        if not st.get('idx_minute_probe'):
            try: probe_idx_minute(kis, st)
            except Exception: pass
        st['kis_calls'] = kis.calls; st['kis_errors'] = kis.errors
    st['took_s'] = round(time.time() - t0); st['log'] = LOG[-60:]
    json.dump(st, open(st_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    log('끝 · 걸린 시간', st['took_s'], '초 · 실패', st['fail'])


if __name__ == '__main__':
    main()

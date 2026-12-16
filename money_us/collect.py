# -*- coding: utf-8 -*-
"""money_us/collect.py — 돈의 흐름 미국판: 실시간이 아닌(늦게 나오는) 공개 자료 수집(2026-12-16 사용자 요청
"돈의흐름 미국판을 만들어 실시간 자료는 실시간으로 표기하고 그렇지 않은건 별도 칸을 구성해서 적용기간과 수집시간을 표기").

무엇을: 미국에는 한국의 '투자자별 순매수·프로그램 매매'처럼 장중에 공개되는 자료가 없다 → 하루~한 달 늦게 나오는 공식 자료를 받아
        항목마다 '적용 기간(그 값이 가리키는 날·주·월)'과 '수집 시각(이 저장소가 받은 한국 시각)'을 붙여 docs/money-us/data/money_us.json 에 담는다.
받는 것(모두 무료·로그인 없음):
  etf    ETF 설정·환매 — 좌수 변화 × 순자산가치. SPY·DIA(State Street 일별 기록 파일) · IVV·IWM(iShares 상품 쪽의 그날 좌수 — 받은 날부터 쌓음)
  shvol  장외 공매도 거래량 — FINRA Daily Short Sale Volume(거래일 당일 18:00 동부 전 공개). 거래소 체결분은 들어 있지 않다
  cot    지수 선물 투자자별 포지션 — CFTC Traders in Financial Futures(2026-12-16 부터 주 2회: 월요일 기준 → 수요일, 수요일 기준 → 금요일 15:30 동부)
  shint  공매도 잔고 — FINRA Equity Short Interest(월 2회 결제일 기준, 7영업일 뒤 공개)
  tga    재무부 일반계정 잔고 — Daily Treasury Statement(다음 영업일 16:00 동부)
  rrp    연준 역레포 잔액 — 뉴욕 연준(당일 오후)
  fed    연준 총자산 — H.4.1(매주 목요일 16:30 동부, 수요일 기준)
받지 못하는 것(2026-12-16 GitHub 에서 확인 — 화면에 까닭과 함께 '확인 불가'로 적는다, 추정으로 채우지 않음):
  E-mini 월물별 미결제(CME 가 자동 수집을 약관으로 금지·차단) · 개인 매매 RTAT(Nasdaq Data Link 키 필요) · ICI 주간 펀드 자금(자동 접속 차단) ·
  신용 잔고(FINRA 쪽 자동 접속 차단) · 외국인 TIC(공개 파일이 2023-01 에서 멈춤) · QQQ 좌수(운용사 쪽이 값을 화면에서만 채움) · 13F(분기, 합계 자료 없음)
규칙: 못 받으면 앞 수집 값을 그대로 두고 '이번 수집 실패'를 적는다. 앞 값도 없으면 '확인 불가'. 값은 받은 그대로(반올림만).
사용: python money_us/collect.py            (워크플로 money-us)
"""
import csv, html, io, json, os, re, sys, time
from datetime import date, datetime, timedelta
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from usx import sessions as S                  # noqa: E402 — 미국 거래일·휴장

NY, KST = S.NY, S.KST
DATA = os.path.join(ROOT, 'money_us', 'data'); OUT = os.path.join(ROOT, 'docs', 'money-us', 'data', 'money_us.json')
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36', 'Accept': '*/*'}
WD = '월화수목금토일'
ETFS = [('SPY', 'S&P500 (SPY)'), ('IVV', 'S&P500 (IVV)'), ('QQQ', '나스닥100 (QQQ)'), ('DIA', '다우 (DIA)'), ('IWM', '러셀2000 (IWM)')]
IDX = ['SPY', 'QQQ', 'DIA', 'IWM']
kst_now = lambda: datetime.now(KST)
stamp = lambda: kst_now().strftime('%Y-%m-%d %H:%M')


def log(m): print(f'[{kst_now():%H:%M:%S}] {m}', flush=True)
def dk(d): d = d if isinstance(d, date) else date.fromisoformat(str(d)[:10]); return f'{d.year}-{d.month:02d}-{d.day:02d}({WD[d.weekday()]})'
def fnum(v):
    try:
        x = float(str(v).replace(',', '').replace('$', '')); return x if x == x else None
    except Exception: return None
def http(url, method='GET', body=None, hdr=None, to=60, tries=3):
    last = None
    for i in range(tries):
        try:
            h = dict(UA); h.update(hdr or {})
            r = requests.request(method, url, headers=h, json=body, timeout=to)
            if r.status_code in (200, 204, 403, 404): return r
            last = f'HTTP {r.status_code}'
        except Exception as e: last = type(e).__name__
        time.sleep(2 + 3 * i)
    raise RuntimeError(last or '응답 없음')
def read_csv(name):
    try: return list(csv.DictReader(open(os.path.join(DATA, name), encoding='utf-8')))
    except FileNotFoundError: return []
def write_csv(name, cols, rows):
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, name), 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, cols, lineterminator='\n', extrasaction='ignore'); w.writeheader(); w.writerows(rows)


# ───────────────────────── ETF 설정·환매
def etf():
    rows = {(r['date'], r['sym']): r for r in read_csv('etf_shares.csv')}; notes = []; got = stamp()
    import pandas as pd
    for sym in ('SPY', 'DIA'):
        try:
            r = http(f'https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/navhist-us-en-{sym.lower()}.xlsx')
            if r.status_code != 200: raise RuntimeError(f'HTTP {r.status_code}')
            x = pd.read_excel(io.BytesIO(r.content), header=3).iloc[:140]
            n = 0
            for _, a in x.iterrows():
                try: d = datetime.strptime(str(a['Date']).strip(), '%d-%b-%Y').date().isoformat()
                except Exception: continue
                sh, nav, ta = fnum(a.get('Shares Outstanding')), fnum(a.get('NAV')), fnum(a.get('Total Net Assets'))
                if sh is None or nav is None: continue
                rows[(d, sym)] = {'date': d, 'sym': sym, 'shares': f'{sh:.0f}', 'nav': f'{nav:.4f}', 'assets': f'{ta:.0f}' if ta else '', 'src': 'State Street 일별 기록', 'collected': rows.get((d, sym), {}).get('collected') or got}; n += 1
            log(f'ETF {sym}: State Street 기록 {n}일')
        except Exception as e: notes.append(f'{sym} 이번 수집 실패({str(e)[:40]})'); log(f'ETF {sym} 실패 {e}')
    for sym, url in (('IVV', 'https://www.ishares.com/us/products/239726/ishares-core-sp-500-etf'), ('IWM', 'https://www.ishares.com/us/products/239710/ishares-russell-2000-etf')):
        try:
            r = http(url)
            if r.status_code != 200: raise RuntimeError(f'HTTP {r.status_code}')
            t = html.unescape(html.unescape(r.text))
            kf = {m.group(1): (m.group(2), m.group(3)) for m in re.finditer(r'"(\w+)":\{"visible":(?:true|false),"label":"[^"]*","formattedValue":"([^"]*)"[^{}]*?"formattedAsOfDate":"([^"]*)"', t)}
            if 'sharesOutstanding' not in kf: raise RuntimeError('좌수 칸을 찾지 못함')
            sh = fnum(kf['sharesOutstanding'][0]); d = datetime.strptime(kf['sharesOutstanding'][1], '%b %d, %Y').date().isoformat()
            def money(v):                                       # '$829,115,442,304' · '829.1B' 같은 글 → 달러
                v = str(v).strip(); mul = {'K': 1e3, 'M': 1e6, 'B': 1e9, 'T': 1e12}.get(v[-1:].upper(), 1)
                x = fnum(re.sub(r'[^0-9.\-]', '', v)); return None if x is None else x * mul
            raw = kf.get('totalNetAssetsFundLevel', ('', ''))
            ta = money(raw[0]) if raw[0] and raw[1] == kf['sharesOutstanding'][1] else None        # 좌수와 같은 날짜의 순자산일 때만
            nav = None if not (ta and sh) or not (1 < ta / sh < 100000) else ta / sh
            log(f'ETF {sym}: 순자산 칸 {raw}')
            log(f'ETF {sym}: iShares {d} 좌수 {sh:,.0f} · 순자산가치 {nav} · 칸 이름 {sorted(kf)[:40]}')
            if sh is None: raise RuntimeError('좌수 값 없음')
            if (d, sym) not in rows or (nav and not rows[(d, sym)].get('nav')): rows[(d, sym)] = {'date': d, 'sym': sym, 'shares': f'{sh:.0f}', 'nav': f'{nav:.4f}' if nav else '', 'assets': f'{ta:.0f}' if ta else '', 'src': 'iShares 상품 쪽', 'collected': got}
        except Exception as e: notes.append(f'{sym} 이번 수집 실패({str(e)[:40]})'); log(f'ETF {sym} 실패 {e}')
    allr = sorted(rows.values(), key=lambda r: (r['date'], r['sym']))
    write_csv('etf_shares.csv', ['date', 'sym', 'shares', 'nav', 'assets', 'src', 'collected'], allr)
    by = {}
    for r in allr: by.setdefault(r['sym'], []).append(r)
    flow = {}                                                   # sym → {date: 백만 달러}
    for sym, L in by.items():
        f = {}
        for a, b in zip(L, L[1:]):
            if S.prev_trading_day(date.fromisoformat(b['date'])).isoformat() != a['date']: continue       # 바로 앞 거래일 값이 있어야 하루치 변화다
            nav = fnum(b['nav']); ds = fnum(b['shares']) - fnum(a['shares'])
            f[b['date']] = None if nav is None else round(ds * nav / 1e6, 1)
        flow[sym] = f
    if not any(flow.values()): raise RuntimeError('좌수 기록 없음')
    dates = sorted({d for f in flow.values() for d in f})[-60:]; last = dates[-1]
    cols = ['거래일'] + [n for _, n in ETFS] + ['합계(받은 것)']
    tab = []
    for d in reversed(dates[-12:]):
        v = [flow.get(s, {}).get(d) for s, _ in ETFS]; ok = [x for x in v if x is not None]
        tab.append([dk(d)] + [x if x is not None else ('확인 불가' if s == 'QQQ' else '기록 없음') for x, (s, _) in zip(v, ETFS)] + [round(sum(ok), 1) if ok else None])
    cum = {}
    for s, _ in ETFS:
        acc = 0.0; a = []
        for d in dates:
            x = flow.get(s, {}).get(d)
            if x is None: a.append(None if not a or a[-1] is None else a[-1])
            else: acc += x; a.append(round(acc, 1))
        if any(x is not None for x in a): cum[s] = a
    tiles = []
    for s, n in ETFS:
        ds = sorted(flow.get(s, {})); x = flow[s][ds[-1]] if ds else None
        if s == 'QQQ': tiles.append({'k': n, 'v': None, 'why': '확인 불가 — 운용사 쪽이 좌수를 화면에서만 채움'})
        elif not ds: tiles.append({'k': n, 'v': None, 'why': f"쌓는 중 — 좌수를 {len(by.get(s, []))}일째 받음(이틀 이어 받아야 하루치가 나옴)"})
        else: tiles.append({'k': n, 'v': x, 'unit': '백만 달러', 'd': dk(ds[-1])})
    return {'period': f'{dk(last)} 하루치(그날 장 마감 좌수 − 앞 거래일 좌수)', 'period_to': last, 'collected': got, 'tiles': tiles,
            'table': {'cols': cols, 'rows': tab, 'unit': '백만 달러(+ 설정 = 돈이 들어옴, − 환매 = 돈이 나감)'},
            'series': {'x': dates, 'lines': [{'k': s, 'n': dict(ETFS)[s], 'v': v} for s, v in cum.items()], 'title': f'누적 설정·환매(백만 달러, {dk(dates[0])}부터)'},
            'note': '하루 설정·환매 = (그날 좌수 − 앞 거래일 좌수) × 그날 순자산가치(iShares 는 순자산 총액 ÷ 좌수). 운용사가 다음 영업일 아침(동부)에 올린다. ' + (' · '.join(notes) if notes else '')}


# ───────────────────────── FINRA 장외 공매도 거래량
def shvol():
    rows = {(r['date'], r['sym']): r for r in read_csv('short_vol.csv')}; got = stamp()
    d = datetime.now(NY).date(); want = []
    while len(want) < 25:
        if S.is_trading_day(d): want.append(d)
        d -= timedelta(days=1)
    new = 0
    for d in want:
        ds = d.isoformat()
        if (ds, 'ALL') in rows: continue
        r = http(f'https://cdn.finra.org/equity/regsho/daily/CNMSshvol{d:%Y%m%d}.txt', tries=2)
        if r.status_code != 200 or '|' not in r.text[:200]: log(f'공매도 거래량 {ds}: 아직 없음(HTTP {r.status_code})'); continue
        sv = tv = 0.0; n = 0
        for ln in r.text.splitlines()[1:]:
            p = ln.split('|')
            if len(p) < 5 or p[0] != f'{d:%Y%m%d}': continue
            a, b = fnum(p[2]), fnum(p[4])
            if a is None or b is None: continue
            sv += a; tv += b; n += 1
            if p[1] in IDX: rows[(ds, p[1])] = {'date': ds, 'sym': p[1], 'short': f'{a:.0f}', 'total': f'{b:.0f}', 'collected': got}
        if n < 1000: log(f'공매도 거래량 {ds}: 줄 수 {n} — 온전하지 않아 넣지 않음'); continue
        rows[(ds, 'ALL')] = {'date': ds, 'sym': 'ALL', 'short': f'{sv:.0f}', 'total': f'{tv:.0f}', 'collected': got, 'n': n}; new += 1
    allr = sorted(rows.values(), key=lambda r: (r['date'], r['sym']))
    write_csv('short_vol.csv', ['date', 'sym', 'short', 'total', 'n', 'collected'], allr)
    dates = sorted({r['date'] for r in allr if r['sym'] == 'ALL'})[-60:]
    if not dates: raise RuntimeError('받은 파일 없음')
    R = lambda d, s: (lambda r: None if not r or not fnum(r['total']) else round(100 * fnum(r['short']) / fnum(r['total']), 1))(rows.get((d, s)))
    syms = [('ALL', '전 종목 합계')] + [(s, s) for s in IDX]; last = dates[-1]
    log(f'공매도 거래량: 새로 {new}일 · 가장 새 날 {last}')
    return {'period': f'{dk(last)} 하루 거래분', 'period_to': last, 'collected': rows[(last, 'ALL')]['collected'],
            'tiles': [{'k': n + ' 공매도 비중', 'v': R(last, s), 'unit': '%', 'd': (lambda p: None if p is None or R(last, s) is None else f'앞 거래일 {p}%')(R(dates[-2], s) if len(dates) > 1 else None)} for s, n in syms],
            'table': {'cols': ['거래일'] + [n for _, n in syms] + ['SPY 장외 거래량(만 주)'], 'unit': '공매도 거래량 ÷ 장외 거래량, %',
                      'rows': [[dk(d)] + [R(d, s) for s, _ in syms] + [(lambda r: None if not r else round(fnum(r['total']) / 1e4))(rows.get((d, 'SPY')))] for d in reversed(dates[-12:])]},
            'series': {'x': dates, 'lines': [{'k': s, 'n': n, 'v': [R(d, s) for d in dates]} for s, n in syms], 'title': '장외 공매도 비중(%)', 'pct': True},
            'note': '거래소 밖(증권사 내부 체결·대체거래소)에서 체결돼 FINRA 에 보고된 것만 — 거래소 체결분은 들어 있지 않다. 공매도 거래량에는 시장조성자의 호가 대응이 많이 섞여 있어 "하락에 건 돈"과 같지 않다.'}


# ───────────────────────── CFTC 지수 선물 투자자별 포지션
COT = [('13874A', 'E-mini S&P500'), ('209742', 'E-mini 나스닥100'), ('124603', 'E-mini 다우'), ('239742', 'E-mini 러셀2000')]
CATS = [('dealer', '딜러(증권사·은행)', 'dealer_positions_long_all', 'dealer_positions_short_all'), ('asset', '자산운용사·기관', 'asset_mgr_positions_long', 'asset_mgr_positions_short'),
        ('lev', '레버리지 펀드(헤지펀드)', 'lev_money_positions_long', 'lev_money_positions_short'), ('other', '기타 보고 대상', 'other_rept_positions_long', 'other_rept_positions_short'),
        ('small', '소액(보고 기준 미만)', 'nonrept_positions_long_all', 'nonrept_positions_short_all')]
def cot():
    got = stamp(); H = {}
    for code, name in COT:
        r = http("https://publicreporting.cftc.gov/resource/gpe5-46if.json?$where=cftc_contract_market_code='" + code + "'&$order=report_date_as_yyyy_mm_dd DESC&$limit=40")
        if r.status_code != 200: raise RuntimeError(f'HTTP {r.status_code}')
        L = []
        for x in r.json():
            d = str(x.get('report_date_as_yyyy_mm_dd', ''))[:10]
            if len(d) != 10: continue
            o = {'date': d, 'oi': fnum(x.get('open_interest_all')), 'mkt': x.get('contract_market_name')}
            for k, _, lo, sh in CATS:
                a, b = fnum(x.get(lo)), fnum(x.get(sh)); o[k] = None if a is None or b is None else int(a - b)
            L.append(o)
        L.sort(key=lambda o: o['date']); H[code] = L
        if not L: raise RuntimeError(f'{name} 자료 없음')
    last = max(L[-1]['date'] for L in H.values()); es = H['13874A']
    prev = es[-2]['date'] if len(es) > 1 else None
    rows = []
    for k, n, _, _ in CATS:
        row = [n]
        for code, _ in COT:
            L = H[code]; a = L[-1].get(k); b = L[-2].get(k) if len(L) > 1 else None
            row += [a, None if a is None or b is None else a - b]
        rows.append(row)
    rows.append(['미결제 약정(전체)'] + sum(([L[-1]['oi'] and int(L[-1]['oi']), None if len(L) < 2 or L[-1]['oi'] is None or L[-2]['oi'] is None else int(L[-1]['oi'] - L[-2]['oi'])] for L in (H[c] for c, _ in COT)), []))
    log(f"CFTC: 가장 새 기준일 {last} · 앞 보고 {prev} · S&P500 미결제 {es[-1]['oi']}")
    d = date.fromisoformat(last); wd = d.weekday()
    pub = d + timedelta(days=2 if wd in (0, 2) else 3)          # 월 → 수, 수 → 금(새 일정) · 화 → 금(옛 일정)
    return {'period': f'{dk(last)} 장 마감 포지션' + (f' · 변화는 앞 보고({dk(prev)}) 대비' if prev else ''), 'period_to': last, 'collected': got,
            'published': f'{dk(pub)} 15:30 동부(한국 다음 날 05:30) 공개분',
            'tiles': [{'k': 'S&P500 ' + n.split('(')[0], 'v': es[-1].get(k), 'unit': '계약', 'd': None if len(es) < 2 or es[-1].get(k) is None or es[-2].get(k) is None else f'앞 보고 대비 {es[-1][k] - es[-2][k]:+,}'} for k, n, _, _ in CATS[:3]]
                     + [{'k': 'S&P500 미결제 약정', 'v': es[-1]['oi'] and int(es[-1]['oi']), 'unit': '계약'}],
            'table': {'cols': ['구분'] + sum(([n + ' 순포지션', '변화'] for _, n in COT), []), 'rows': rows, 'unit': '계약(매수 − 매도, + 순매수 · − 순매도)'},
            'series': {'x': [o['date'] for o in es], 'lines': [{'k': k, 'n': n, 'v': [o.get(k) for o in es]} for k, n, _, _ in CATS[:3]], 'title': 'E-mini S&P500 순포지션(계약) — 보고일마다'},
            'note': 'CFTC Traders in Financial Futures(선물만). 2026-12-16 부터 주 2회(월요일 기준 → 수요일, 수요일 기준 → 금요일). 그 전은 주 1회(화요일 기준 → 금요일)라서 보고 사이 간격이 날마다 같지 않다. 한국의 "선물 투자자별 순매수"와 달리 하루 거래가 아니라 그날 남아 있는 포지션이다.'}


# ───────────────────────── FINRA 공매도 잔고
def shint():
    got = stamp(); today = datetime.now(NY).date(); cand = []
    for back in range(0, 4):                                   # 최근 넉 달의 기준 결제일 후보(15일 — 휴일이면 앞 영업일 · 월말 영업일)
        y, m = today.year, today.month - back
        while m < 1: y -= 1; m += 12
        mid = date(y, m, 15)
        while not S.is_trading_day(mid): mid -= timedelta(days=1)
        end = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
        while not S.is_trading_day(end): end -= timedelta(days=1)
        cand += [mid, end]
    cand = sorted({d for d in cand if d <= today}, reverse=True)
    def q(d, sym):
        r = http('https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest', 'POST', {'limit': 5, 'compareFilters': [
            {'compareType': 'EQUAL', 'fieldName': 'settlementDate', 'fieldValue': d.isoformat()}, {'compareType': 'EQUAL', 'fieldName': 'symbolCode', 'fieldValue': sym}]}, hdr={'Accept': 'application/json'})
        return (r.json() or [None])[0] if r.status_code == 200 and r.content else None
    for d in cand:
        a = q(d, 'SPY')
        if not a: continue
        rows = []
        for sym in IDX:
            x = a if sym == 'SPY' else q(d, sym)
            if not x: rows.append([sym, None, None, None, None]); continue
            rows.append([sym, x.get('currentShortPositionQuantity'), x.get('changePercent'), x.get('averageDailyVolumeQuantity'), x.get('daysToCoverQuantity')])
        nxt = next((c for c in sorted(cand) if c > d), None)
        if nxt is None:                                         # 다음 기준일(이번 달 15일 또는 월말)
            y, m = d.year, d.month; mid = date(y, m, 15)
            while not S.is_trading_day(mid): mid -= timedelta(days=1)
            end = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
            while not S.is_trading_day(end): end -= timedelta(days=1)
            nxt = mid if mid > d else end if end > d else None
        log(f'공매도 잔고: 기준일 {d} · SPY {rows[0][1]}')
        return {'period': f'{dk(d)} 결제일 기준 잔고', 'period_to': d.isoformat(), 'collected': got,
                'published': f'{dk(S.next_trading_day(d, 7))} 공개분' + (f' · 다음 기준일 {dk(nxt)} → {dk(S.next_trading_day(nxt, 7))} 공개 예정' if nxt else ''),
                'tiles': [{'k': r[0] + ' 공매도 잔고', 'v': r[1], 'unit': '주', 'd': None if r[2] is None else f'앞 기준일 대비 {r[2]:+.2f}%'} for r in rows],
                'table': {'cols': ['ETF', '공매도 잔고(주)', '앞 기준일 대비(%)', '하루 평균 거래량(주)', '소진 일수(잔고 ÷ 평균 거래량)'], 'rows': rows, 'unit': ''},
                'note': 'FINRA Equity Short Interest — 증권사가 월 2회 결제일 기준으로 보고한 "갚지 않은 공매도 주식 수". ETF 는 헤지·차익거래 물량이 커서 잔고가 크다고 곧 하락 전망은 아니다.'}
    raise RuntimeError('최근 기준일 자료 없음')


# ───────────────────────── 유동성(재무부 계좌 · 역레포 · 연준 총자산)
def tga():
    got = stamp()
    r = http('https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance?sort=-record_date&page[size]=400&filter=record_date:gte:' + (date.today() - timedelta(days=130)).isoformat())
    if r.status_code != 200: raise RuntimeError(f'HTTP {r.status_code}')
    v = {}
    for x in r.json().get('data') or []:
        if 'Closing Balance' not in str(x.get('account_type')): continue
        a = fnum(x.get('close_today_bal')); a = a if a is not None else fnum(x.get('open_today_bal'))
        if a is not None: v[x['record_date']] = a
    ds = sorted(v)[-60:]
    if not ds: raise RuntimeError('마감 잔고 줄 없음')
    last = ds[-1]; b = lambda n: None if len(ds) <= n else round((v[last] - v[ds[-1 - n]]) / 1000, 1)
    log(f'재무부 계좌: {last} {v[last]:,.0f}백만 달러')
    return {'period': f'{dk(last)} 마감 잔고', 'period_to': last, 'collected': got,
            'tiles': [{'k': '재무부 일반계정(TGA) 잔고', 'v': round(v[last] / 1000, 1), 'unit': '십억 달러', 'd': None if b(1) is None else f'앞 영업일 대비 {b(1):+.1f}'},
                      {'k': '20영업일 변화', 'v': b(20), 'unit': '십억 달러', 'd': '+ 늘면 시중 돈이 재무부로 빨려 들어감'}],
            'series': {'x': ds, 'lines': [{'k': 'tga', 'n': 'TGA 잔고', 'v': [round(v[d] / 1000, 1) for d in ds]}], 'title': '재무부 일반계정 잔고(십억 달러)'},
            'note': 'Daily Treasury Statement — 다음 영업일 16:00(동부) 공개. 정부가 세금·국채 발행으로 걷어 연준 계좌에 쌓아 둔 돈. 늘면 은행 지급준비금이 줄고, 줄면 시중으로 풀린다.'}
def rrp():
    got = stamp(); e = datetime.now(NY).date()
    r = http(f'https://markets.newyorkfed.org/api/rp/reverserepo/propositions/search.json?startDate={e - timedelta(days=95)}&endDate={e}')
    if r.status_code != 200: raise RuntimeError(f'HTTP {r.status_code}')
    v = {}
    for x in (r.json().get('repo') or {}).get('operations') or []:
        a = fnum(x.get('totalAmtAccepted'))
        if a is not None and x.get('operationDate'): v[x['operationDate']] = v.get(x['operationDate'], 0) + a
    ds = sorted(v)[-60:]
    if not ds: raise RuntimeError('입찰 기록 없음')
    last = ds[-1]; log(f'역레포: {last} {v[last]:,.0f}달러')
    return {'period': f'{dk(last)} 입찰분(하룻밤)', 'period_to': last, 'collected': got,
            'tiles': [{'k': '연준 역레포 잔액', 'v': round(v[last] / 1e9, 2), 'unit': '십억 달러', 'd': None if len(ds) < 2 else f'앞 영업일 {v[ds[-2]] / 1e9:.2f}'}],
            'series': {'x': ds, 'lines': [{'k': 'rrp', 'n': '역레포 잔액', 'v': [round(v[d] / 1e9, 2) for d in ds]}], 'title': '연준 역레포 잔액(십억 달러)'},
            'note': '뉴욕 연준 역레포 입찰 결과 — 당일 13:15(동부) 무렵 공개. 머니마켓펀드 등이 연준에 하룻밤 맡긴 돈. 0 에 가까우면 남는 돈이 거의 없다는 뜻.'}
def fed():
    got = stamp()
    r = http('https://www.federalreserve.gov/releases/h41/current/h41.htm')
    if r.status_code != 200: raise RuntimeError(f'HTTP {r.status_code}')
    t = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.unescape(r.text)))
    m = re.search(r'Total assets\s*(?:\(\d+\))?\s*([\d,]{7,})\s+([+\-]\s*[\d,]+|0)', t)
    w = re.search(r'Wednesday\s+((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{1,2}, \d{4})', t)
    log('H.4.1 총자산 부근: ' + (t[max(0, m.start() - 60):m.end() + 80] if m else t[t.find('Total assets'):][:200]) + ' | 기준일 ' + str(w and w.group(1)))
    if not m or not w: raise RuntimeError('총자산·기준일을 읽지 못함')
    d = None
    for f in ('%b %d, %Y', '%B %d, %Y', '%b. %d, %Y'):
        try: d = datetime.strptime(w.group(1), f).date(); break
        except ValueError: pass
    if d is None: raise RuntimeError('기준일 형식')
    a = fnum(m.group(1)); ch = fnum(m.group(2).replace(' ', ''))
    return {'period': f'{dk(d)} 기준(주간)', 'period_to': d.isoformat(), 'collected': got,
            'tiles': [{'k': '연준 총자산', 'v': round(a / 1000, 1), 'unit': '십억 달러', 'd': None if ch is None else f'앞 주 대비 {ch / 1000:+.1f}'}],
            'note': 'H.4.1 — 매주 목요일 16:30(동부) 공개, 수요일 기준. 연준이 가진 자산의 합. 줄면 양적 긴축, 늘면 돈 풀기.'}


ITEMS = [   # id, 이름, 묶음(얼마나 늦나), 공개 주기·시각, 출처, 함수
    ('etf', 'ETF 설정·환매(자금 유출입)', '다음 날', '매 거래일 · 다음 영업일 아침(동부) = 한국 그날 밤', 'State Street · iShares 공개 자료', etf),
    ('shvol', '장외 공매도 거래량', '당일 저녁', '매 거래일 · 당일 18:00(동부) 전 = 한국 다음 날 08:00', 'FINRA Daily Short Sale Volume', shvol),
    ('cot', '지수 선물 투자자별 포지션', '주 2회 · 2일 늦음', '수·금 15:30(동부) = 한국 목·토 05:30', 'CFTC Traders in Financial Futures', cot),
    ('shint', '공매도 잔고', '월 2회 · 7영업일 늦음', '15일·월말 결제일 기준 → 7영업일 뒤', 'FINRA Equity Short Interest', shint),
    ('tga', '재무부 일반계정(TGA) 잔고', '다음 날', '매 영업일 · 다음 영업일 16:00(동부) = 한국 모레 06:00', '미국 재무부 Daily Treasury Statement', tga),
    ('rrp', '연준 역레포 잔액', '당일 저녁', '매 영업일 · 당일 13:15(동부) 무렵 = 한국 다음 날 03:15', '뉴욕 연방준비은행', rrp),
    ('fed', '연준 총자산', '주 1회 · 1일 늦음', '목 16:30(동부) = 한국 금 06:30 · 수요일 기준', '연준 H.4.1', fed),
]
MISSING = [  # 받지 못하는 자료 — 2026-12-16 GitHub 에서 직접 확인한 까닭
    {'name': 'E-mini 월물별 미결제 · 롤오버', 'cadence': '매 거래일(다음 날 확정)', 'why': 'CME 누리집이 자동 수집을 약관으로 금지하고 접속을 막음(403). 전체 미결제 약정은 위 CFTC 자료의 주 2회 값으로 대신 봄', 'where': 'CME Daily Bulletin'},
    {'name': '개인 매매(Nasdaq RTAT)', 'cadence': '매 거래일(다음 날, 무료는 상위 10종목)', 'why': 'Nasdaq Data Link 키가 있어야 받음 — 저장소 비밀값에 키가 없음', 'where': 'Nasdaq Data Link'},
    {'name': '나스닥100 ETF(QQQ) 설정·환매', 'cadence': '매 거래일(다음 날)', 'why': '운용사(Invesco) 쪽이 좌수를 화면에서만 채워 자동으로 읽히지 않음', 'where': 'Invesco QQQ'},
    {'name': '펀드·ETF 주간 자금(ICI)', 'cadence': '주 1회(한 주 늦음, 추정치)', 'why': 'ICI 누리집이 자동 접속을 막음(403)', 'where': 'ICI Weekly Estimated Flows'},
    {'name': '신용 잔고·현금 잔고(FINRA Margin Statistics)', 'cadence': '월 1회(다음 달 셋째 주)', 'why': 'FINRA 쪽이 자동 접속을 막음(403) · 데이터 피드 없음', 'where': 'FINRA Margin Statistics'},
    {'name': '외국인 미국 주식 매매(재무부 TIC)', 'cadence': '월 1회(6~7주 늦음)', 'why': '자동으로 받을 수 있는 공개 파일이 2023-01 에서 멈춰 있음(새 값은 보도자료에만)', 'where': '재무부 TIC 보도자료'},
    {'name': '기관 보유(13F)', 'cadence': '분기 1회(분기 끝 45일 뒤)', 'why': '기관별 신고서만 있고 합계 자료가 없어 수집하지 않음', 'where': 'SEC EDGAR'},
    {'name': '투자자별 순매수(외국인·기관·개인) · 프로그램 매매', 'cadence': '없음', 'why': '미국은 공개하지 않음 — 프로그램 매매 보고서는 2016-05 에 끝남', 'where': '—'},
]


def main():
    try: prev = {x['id']: x for x in json.load(open(OUT, encoding='utf-8')).get('delayed', [])}
    except Exception: prev = {}
    out = []
    for i, name, grp, cad, src, fn in ITEMS:
        base = {'id': i, 'name': name, 'group': grp, 'cadence': cad, 'src': src}
        try:
            base.update(fn()); base['status'] = 'ok'
        except Exception as e:
            why = f'{type(e).__name__}: {str(e)[:80]}'; log(f'{name} 실패 — {why}')
            p = prev.get(i)
            if p and p.get('status') in ('ok', 'stale') and p.get('period'):
                base = dict(p); base.update(status='stale', fail_at=stamp(), fail_why=why)
            else: base.update(status='확인 불가', why=why, tried=stamp())
        out.append(base)
    try: rt = json.load(open(os.path.join(DATA, 'rt_last.json'), encoding='utf-8'))
    except Exception: rt = None
    n = kst_now()
    j = {'ok': True, 'built': n.strftime('%Y-%m-%d %H:%M'), 'built_et': n.astimezone(NY).strftime('%Y-%m-%d %H:%M'), 'delayed': out, 'missing': MISSING, 'missing_checked': '2026-12-16', 'rt_last': rt, 'us_holidays': sorted(S.HOLIDAYS), 'us_early': sorted(S.EARLY),
         'note': '미국은 투자자별 순매수·프로그램 매매를 장중에 공개하지 않는다. 실시간은 가격뿐이고, 나머지는 항목마다 적힌 만큼 늦다.'}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(j, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    log('저장 ' + OUT + ' · ' + ' · '.join(f"{x['id']}={x['status']}" for x in out))
    return 0


if __name__ == '__main__':
    sys.exit(main())

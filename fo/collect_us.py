# -*- coding: utf-8 -*-
"""미국·한국 선물옵션 대시보드 — 공개 자료 수집(GitHub Actions 에서 실행, 키 불필요).

받는 것 → fo/data/
  cftc.csv        CFTC Traders in Financial Futures(선물만) ES(13874A)·NQ(209742) 주체별 롱·숏·미결제 (2006~, 주 1회 · 2026-12-16 부터 주 2회)
  cboe_pc.csv     Cboe 풋/콜(전체·지수·개별주식·SPX)과 거래량·미결제약정 합계 (일별, 받은 날은 다시 받지 않음)
  vix.csv         VIX9D·VIX·VIX3M·VIX6M·VIX1Y 종가 (Cboe 공표 이력)
  px.csv          야후 일봉: S&P500·나스닥100·QQQ·DIA·ES·NQ·코스피200·코스피·원/달러
  status.json     출처별 성공 여부·마지막 날짜(대시보드 '자료 설명'에 그대로 실린다)
원칙: 못 받은 값은 추정하지 않는다(빈칸 = 확인 불가). 실패한 출처는 기존 파일을 그대로 두고 status 에 사유를 적는다.
"""
import concurrent.futures as cf
import csv
import datetime as dt
import io
import json
import os
import sys
import time
import zipfile
from zoneinfo import ZoneInfo

import pandas as pd
import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, 'data')
os.makedirs(DATA, exist_ok=True)
KST, NY = ZoneInfo('Asia/Seoul'), ZoneInfo('America/New_York')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36'
STATUS = {}


def log(m): print(f'[{dt.datetime.now(KST):%H:%M:%S}] {m}', flush=True)


def get(url, tries=3, timeout=40, **kw):
    last = None
    for k in range(tries):
        try:
            r = requests.get(url, headers={'User-Agent': UA}, timeout=timeout, **kw)
            if r.status_code == 200: return r
            last = RuntimeError(f'HTTP {r.status_code}')
            if r.status_code in (403, 404): break
        except Exception as e:
            last = e
        time.sleep(2 + 3 * k)
    raise last


def mark(name, ok, last='', note=''):
    STATUS[name] = {'ok': bool(ok), 'last': str(last), 'note': str(note)[:200], 'at': dt.datetime.now(KST).strftime('%Y-%m-%d %H:%M KST')}
    log(f'{"성공" if ok else "실패"} {name} 마지막 {last} {note}'[:260])


# ------------------------------------------------------------------ CFTC
CFTC_MAP = {'date': 'report_date_as_yyyy', 'code': 'cftc_contract_market_code', 'oi': 'open_interest_all',
            'dealer_long': 'dealer_positions_long', 'dealer_short': 'dealer_positions_short',
            'am_long': 'asset_mgr_positions_long', 'am_short': 'asset_mgr_positions_short',
            'lev_long': 'lev_money_positions_long', 'lev_short': 'lev_money_positions_short',
            'other_long': 'other_rept_positions_long', 'other_short': 'other_rept_positions_short',
            'small_long': 'nonrept_positions_long', 'small_short': 'nonrept_positions_short'}
CODES = {'13874A': 'ES', '209742': 'NQ'}


def cftc_norm(df):
    low = {c.lower().strip(): c for c in df.columns}
    out = pd.DataFrame()
    for k, pre in CFTC_MAP.items():
        hit = [c for lc, c in low.items() if lc.startswith(pre)]
        if not hit: raise RuntimeError(f'CFTC 열 없음: {pre} / {list(df.columns)[:12]}')
        out[k] = df[hit[0]]
    out['code'] = out['code'].astype(str).str.strip()
    out = out[out['code'].isin(CODES)].copy()
    out['mkt'] = out['code'].map(CODES)
    out['date'] = pd.to_datetime(out['date'].astype(str).str[:10]).dt.strftime('%Y-%m-%d')
    for c in out.columns:
        if c not in ('date', 'code', 'mkt'): out[c] = pd.to_numeric(out[c].astype(str).str.replace(',', ''), errors='coerce')
    return out.drop(columns='code')


def cftc():
    p = os.path.join(DATA, 'cftc.csv'); parts = []; note = ''
    try:
        url = 'https://publicreporting.cftc.gov/resource/gpe5-46if.csv'
        r = get(url, params={'$where': "cftc_contract_market_code in('13874A','209742')", '$limit': 50000, '$order': 'report_date_as_yyyy_mm_dd'}, timeout=120)
        parts.append(cftc_norm(pd.read_csv(io.StringIO(r.text), low_memory=False))); note = 'CFTC 공개 API'
    except Exception as e:
        log(f'CFTC API 실패 → 연도별 압축 파일로: {e!r}'[:200])
        urls = ['https://www.cftc.gov/files/dea/history/fin_fut_txt_2006_2016.zip'] + [f'https://www.cftc.gov/files/dea/history/fut_fin_txt_{y}.zip' for y in range(2017, dt.date.today().year + 1)]
        for u in urls:
            try:
                z = zipfile.ZipFile(io.BytesIO(get(u, timeout=120).content))
                for n in z.namelist(): parts.append(cftc_norm(pd.read_csv(z.open(n), low_memory=False)))
            except Exception as e2: log(f'  {u.rsplit("/", 1)[-1]} 실패 {e2!r}'[:160])
        note = 'CFTC 연도별 압축 파일'
    if not parts: return mark('cftc', False, note='API·압축 파일 모두 실패 — 기존 파일 유지')
    new = pd.concat(parts, ignore_index=True)
    if os.path.exists(p): new = pd.concat([pd.read_csv(p), new], ignore_index=True)
    new = new.drop_duplicates(['date', 'mkt'], keep='last').sort_values(['mkt', 'date'])
    new.to_csv(p, index=False); mark('cftc', True, new['date'].max(), f'{note} · {len(new)}행 · {new["date"].min()}~')


# ------------------------------------------------------------------ Cboe 풋/콜
PC_RATIO = {'pc_total': 'TOTAL PUT/CALL RATIO', 'pc_index': 'INDEX PUT/CALL RATIO', 'pc_etp': 'EXCHANGE TRADED PRODUCTS PUT/CALL RATIO',
            'pc_equity': 'EQUITY PUT/CALL RATIO', 'pc_vix': 'CBOE VOLATILITY INDEX (VIX) PUT/CALL RATIO'}
PC_SECT = {'all': 'SUM OF ALL PRODUCTS', 'idx': 'INDEX OPTIONS', 'eq': 'EQUITY OPTIONS', 'etp': 'EXCHANGE TRADED PRODUCTS'}
_SAMPLE = [0]


def num(v):
    try: return float(str(v).replace(',', ''))
    except Exception: return None


def cboe_day(d):
    """하루치 Cboe 일별 시장 통계(JSON). 휴장일·미공표는 None."""
    try:
        r = requests.get(f'https://cdn.cboe.com/data/us/options/market_statistics/daily/{d}_daily_options', headers={'User-Agent': UA}, timeout=30)
        if r.status_code != 200: return None
        js = r.json()
    except Exception:
        return None
    if not _SAMPLE[0]:
        _SAMPLE[0] = 1; log(f'Cboe 응답 보기 {d}: 키 {list(js.keys())[:14]}')
    row = {'date': d}
    rat = {str(x.get('name', '')).upper().strip(): num(x.get('value')) for x in js.get('ratios', []) if isinstance(x, dict)}
    for k, nm in PC_RATIO.items(): row[k] = rat.get(nm)
    row['pc_spx'] = next((v for n, v in rat.items() if n.startswith('SPX') and 'PUT/CALL' in n), None)
    for key, val in js.items():
        if not isinstance(val, list): continue
        ku = str(key).upper().strip()
        tag = next((t for t, nm in PC_SECT.items() if ku == nm), 'spx' if ku.startswith('SPX') else None)
        if not tag: continue
        for x in val:
            if not isinstance(x, dict): continue
            n = str(x.get('name', '')).upper()
            kind = 'vol' if n == 'VOLUME' else 'oi' if n == 'OPEN INTEREST' else None
            if kind: row[f'{tag}_{kind}_call'] = num(x.get('call')); row[f'{tag}_{kind}_put'] = num(x.get('put'))
    return row if row.get('pc_total') is not None else None


def cboe_archive():
    """2019-10 이전 이력(Cboe 가 올려 둔 옛 CSV). 파일마다 머리말 줄 수가 달라 'DATE' 로 시작하는 줄을 찾는다."""
    base = 'https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/'
    out = None
    for col, fn in (('pc_total', 'totalpc.csv'), ('pc_index', 'indexpc.csv'), ('pc_equity', 'equitypc.csv'), ('pc_spx', 'spxpc.csv'), ('pc_etp', 'etppc.csv'), ('pc_vix', 'vixpc.csv')):
        try:
            txt = get(base + fn, tries=2).text
            lines = txt.splitlines(); i = next(k for k, s in enumerate(lines) if s.upper().replace(' ', '').startswith('DATE,'))
            df = pd.read_csv(io.StringIO('\n'.join(lines[i:])))
            df.columns = [c.strip().upper() for c in df.columns]
            rc = next(c for c in df.columns if 'RATIO' in c)
            d = pd.DataFrame({'date': pd.to_datetime(df['DATE'], errors='coerce').dt.strftime('%Y-%m-%d'), col: pd.to_numeric(df[rc], errors='coerce')}).dropna()
            if col == 'pc_total':
                cc = next((c for c in df.columns if c.startswith('CALL')), None); pc = next((c for c in df.columns if c.startswith('PUT')), None)
                if cc and pc: d['all_vol_call'] = pd.to_numeric(df[cc], errors='coerce'); d['all_vol_put'] = pd.to_numeric(df[pc], errors='coerce')
            out = d if out is None else out.merge(d, on='date', how='outer')
            log(f'  옛 이력 {fn}: {len(d)}행 {d["date"].min()}~{d["date"].max()}')
        except Exception as e: log(f'  옛 이력 {fn} 없음/실패: {e!r}'[:140])
    return out


def cboe_pc():
    p = os.path.join(DATA, 'cboe_pc.csv')
    have = pd.read_csv(p) if os.path.exists(p) else pd.DataFrame(columns=['date'])
    if len(have) == 0 or have['date'].min() > '2015-01-01':
        arc = cboe_archive()
        if arc is not None and len(arc): have = pd.concat([arc[arc['date'] < '2019-10-07'], have], ignore_index=True).drop_duplicates('date', keep='last')
    done = set(have['date'])
    end = dt.datetime.now(NY).date()
    days = [d.strftime('%Y-%m-%d') for d in pd.bdate_range('2019-10-07', end) if d.strftime('%Y-%m-%d') not in done]
    recent = [d for d in days if d >= (end - dt.timedelta(days=12)).strftime('%Y-%m-%d')]
    old = [d for d in days if d not in recent]
    skip_p = os.path.join(DATA, 'cboe_skip.txt')   # 휴장일 등 자료가 없는 옛 날짜 — 매번 다시 묻지 않게 적어 둔다
    skip = set(open(skip_p).read().split()) if os.path.exists(skip_p) else set()
    old = [d for d in old if d not in skip]
    rows = []; miss = []
    with cf.ThreadPoolExecutor(6) as ex:
        for d, r in zip(old + recent, ex.map(cboe_day, old + recent)):
            if r: rows.append(r)
            elif d in old: miss.append(d)
    if miss and rows:   # 한 건이라도 받았을 때만(전체 장애일 때 휴장일로 잘못 적지 않게)
        with open(skip_p, 'w') as f: f.write('\n'.join(sorted(skip | set(miss))))
    if rows: have = pd.concat([have, pd.DataFrame(rows)], ignore_index=True)
    if len(have) == 0: return mark('cboe_pc', False, note='일별 통계·옛 이력 모두 받지 못함')
    have = have.drop_duplicates('date', keep='last').sort_values('date')
    have.to_csv(p, index=False)
    fresh = have['date'].max() >= (end - dt.timedelta(days=5)).strftime('%Y-%m-%d')    # 주말·휴일에는 새 값이 없는 것이 정상
    mark('cboe_pc', bool(rows) or fresh, have['date'].max(), f'새로 {len(rows)}일 · 전체 {len(have)}일 · {have["date"].min()}~')


# ------------------------------------------------------------------ VIX 기간구조
VIX_SYMS = (('vix9d', 'VIX9D'), ('vix', 'VIX'), ('vix3m', 'VIX3M'), ('vix6m', 'VIX6M'), ('vix1y', 'VIX1Y'))


def vix():
    """2026-11-24: 야후(^VIX 등)를 먼저 받고 Cboe 지수 이력 CSV 는 예비로 쓴다.
    야후는 장 마감 직후 그날 종가가 들어오지만, Cboe CSV 는 늦게 올라와 아침 실행에서 하루씩 밀렸다.
    같은 날짜는 야후 값을 쓰고, 야후에 없는 날짜·종목(예: 옛 이력, VIX1Y)은 Cboe 로 채운다."""
    p = os.path.join(DATA, 'vix.csv'); bad = []; ya = None; cb = None
    for col, sym in VIX_SYMS:
        try:
            d = yahoo('^' + sym, col)[['date', 'close']].rename(columns={'close': col}); time.sleep(0.4)
            ya = d if ya is None else ya.merge(d, on='date', how='outer')
        except Exception as e: bad.append('야후 ' + sym); log(f'  야후 {sym} 실패 {e!r}'[:140])
        try:
            df = pd.read_csv(io.StringIO(get(f'https://cdn.cboe.com/api/global/us_indices/daily_prices/{sym}_History.csv', tries=2).text))
            df.columns = [c.strip().upper() for c in df.columns]
            vc = 'CLOSE' if 'CLOSE' in df.columns else df.columns[-1]
            d = pd.DataFrame({'date': pd.to_datetime(df['DATE'], errors='coerce').dt.strftime('%Y-%m-%d'), col: pd.to_numeric(df[vc], errors='coerce')}).dropna()
            cb = d if cb is None else cb.merge(d, on='date', how='outer')
        except Exception as e: bad.append('Cboe ' + sym); log(f'  Cboe {sym} 실패 {e!r}'[:140])
    if ya is None and cb is None: return mark('vix', False, note='야후·Cboe 모두 실패 — 기존 파일 유지')
    if ya is not None and cb is not None: out = ya.set_index('date').combine_first(cb.set_index('date')).reset_index()   # 야후 먼저, 빈칸은 Cboe
    else: out = ya if ya is not None else cb
    if 'vix' not in out: return mark('vix', False, note='VIX(30일) 값을 받지 못함 — 기존 파일 유지')
    if os.path.exists(p):
        old = pd.read_csv(p); out = pd.concat([old[~old['date'].isin(out['date'])], out], ignore_index=True)
    out = out.sort_values('date'); out.to_csv(p, index=False)
    last = out.dropna(subset=['vix'])['date'].max()
    ylast = ya.dropna(subset=['vix'])['date'].max() if ya is not None and 'vix' in ya else '없음'
    clast = cb.dropna(subset=['vix'])['date'].max() if cb is not None and 'vix' in cb else '없음'
    mark('vix', 'vix' in out, last, f'{len(out)}일 · 마지막 {last}(야후 {ylast} · Cboe {clast})' + (f' · 못 받음 {",".join(bad)}' if bad else ''))


# ------------------------------------------------------------------ 야후 일봉
YH = {'^GSPC': 'spx', '^NDX': 'ndx', 'QQQ': 'qqq', 'DIA': 'dia', 'ES=F': 'es', 'NQ=F': 'nq', '^KS200': 'k200y', '^KS11': 'kospiy', 'KRW=X': 'usdkrw', 'EWY': 'ewy', '^SOX': 'sox'}   # EWY·SOX(2026-12-01): 한국 아침 06:37 예측용 — 뉴욕 마감(06:00 KST)에 확정
CUT = {'America/New_York': (16, 30), 'America/Chicago': (15, 30), 'Asia/Seoul': (15, 50)}   # 시카고 = Cboe 지수(VIX 계열) 시간대


def yahoo(sym, name=None):
    r = get(f'https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(sym)}', params={'period1': 0, 'period2': int(time.time()) + 86400, 'interval': '1d'})
    res = r.json()['chart']['result'][0]; tz = ZoneInfo(res['meta'].get('exchangeTimezoneName') or 'America/New_York')
    now = dt.datetime.now(tz); today = now.strftime('%Y-%m-%d'); cut = CUT.get(str(tz), (23, 59))
    closed = now.hour * 60 + now.minute >= cut[0] * 60 + cut[1]
    q = res['indicators']['quote'][0]; rows = {}
    for i, t in enumerate(res.get('timestamp') or []):
        c = q['close'][i]
        if c is None: continue
        d = dt.datetime.fromtimestamp(t, tz).strftime('%Y-%m-%d')
        if d > today or (d == today and not closed): continue      # 끝나지 않은 날의 값은 종가로 쓰지 않는다
        if d in rows: continue                                      # 같은 날짜에 장중 봉이 하나 더 붙는 경우 첫 일봉만
        rows[d] = (q['open'][i], q['high'][i], q['low'][i], c)
    return pd.DataFrame([(d, name or YH[sym], *v) for d, v in rows.items()], columns=['date', 'sym', 'open', 'high', 'low', 'close'])


# 2026-12-28 사용자 승인 U-1228-8: 야후는 거의 날마다 마지막 미국 날의 일봉을 몇 시간씩 빼고 준다. 받은 것으로 통째로 바꾸면 받아 둔 종가까지 지워져
#   '간밤 등락률'이 이틀치가 된다(12/24 06:50판·통합 결론 +0.40%, 실제 +0.82%). 이번 응답에 없는 최근 날은 앞서 받은 줄을 지키고, 다시 오면 새 값으로 바꾼다.
US_CASH = ('spx', 'ndx', 'sox', 'qqq', 'dia', 'ewy')   # 미국 장이 선 날에만 봉이 있는 종목. 선물(es·nq)은 일요일 저녁 토막이 붙었다 사라지는 것이 정상이라 지키지 않는다
KEEP_DAYS = 10


def held(old, new, today):
    """old 에는 있는데 이번 응답(new)에 없는 최근 KEEP_DAYS 일 안의 줄(US_CASH 만)"""
    o = old[old['sym'].isin(US_CASH) & old['sym'].isin(set(new['sym'])) & (old['date'] >= str(today - dt.timedelta(days=KEEP_DAYS)))]; have = set(zip(new['sym'], new['date']))
    return o[[k not in have for k in zip(o['sym'], o['date'])]]


def px():
    p = os.path.join(DATA, 'px.csv'); parts = []; bad = []; h = None
    for s in YH:
        try: parts.append(yahoo(s)); time.sleep(0.5)
        except Exception as e: bad.append(s); log(f'  야후 {s} 실패 {e!r}'[:140])
    if not parts: return mark('px', False, note='야후 일봉 전부 실패 — 기존 파일 유지')
    new = pd.concat(parts, ignore_index=True)
    if os.path.exists(p):
        old = pd.read_csv(p); got = set(new['sym']); h = held(old, new, dt.datetime.now(NY).date())
        new = pd.concat([old[~old['sym'].isin(got)], new] + ([h] if len(h) else []), ignore_index=True)   # 이번에 못 받은 종목은 기존 값 유지
    new = new[new['date'] >= '1999-01-01'].sort_values(['sym', 'date'])   # 저장소가 불어나지 않게 1999년부터, 소수 4자리
    for c in ('open', 'high', 'low', 'close'): new[c] = new[c].round(4)
    new.to_csv(p, index=False)
    last = new.groupby('sym')['date'].max().to_dict()
    mark('px', not bad, last.get('spx', ''), ' · '.join(f'{k} {v}' for k, v in sorted(last.items())) + (f' · 실패 {",".join(bad)}' if bad else ''))
    STATUS['px']['kept'] = ' · '.join(f'{s} {d[5:]}' for s, d in zip(h['sym'], h['date'])) if h is not None and len(h) else ''      # note 에는 넣지 않음 — us_due.py 가 그 안의 'spx 날짜'를 읽음
    if STATUS['px']['kept']: log(f"  야후가 이번에 빼고 준 날 {len(h)}줄은 앞서 받은 값을 지킴: {STATUS['px']['kept']}")


def open_today():
    """성적표 '개장 직후' 예측용 — S&P500·나스닥100 의 오늘 정규장 첫 1분봉 시가(뉴욕 09:30). 장이 아직 안 열렸으면 기존 값 그대로."""
    p = os.path.join(DATA, 'open_today.json'); old = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}; ny = ZoneInfo('America/New_York'); got = []
    for sym, k in (('^GSPC', 'spx'), ('^NDX', 'ndx')):
        try:
            res = get(f'https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(sym)}', params={'interval': '1m', 'range': '1d'}).json()['chart']['result'][0]
            ts = res.get('timestamp') or []; op = res['indicators']['quote'][0]['open']
            for t, o in zip(ts, op):
                if o is None: continue
                d = dt.datetime.fromtimestamp(t, ny)
                if d.hour * 60 + d.minute >= 570: old[k] = {'date': d.strftime('%Y-%m-%d'), 'open': round(float(o), 4), 'bar': d.strftime('%H:%M') + ' 뉴욕', 'asof': dt.datetime.now(KST).strftime('%Y-%m-%d %H:%M KST')}; got.append(f"{k} {old[k]['date']} {old[k]['open']}")
                break
        except Exception as e: log(f'  시가 {sym} 실패 {e!r}'[:140])
    json.dump(old, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    mark('open', bool(got), note=' · '.join(got) or '받지 못함')


def fx():
    """원/달러 — 한국 거래일마다 15:30(한국 장 마감) 시점 값. 야후 15분봉(KRW=X)에서 그 시각 이전 마지막 봉 종가.
    일봉(런던 자정 기준)은 다음 날 09:00 KST 에야 끝나고 공개 수집 저장소 값은 하루 늦어, 저녁·아침 계산에 그날 환율이 빠지던 문제(2026-12-03 수리). 쌓아 두는 파일: fo/data/fx_1530.csv"""
    p = os.path.join(DATA, 'fx_1530.csv'); old = {}
    if os.path.exists(p):
        for r in csv.DictReader(open(p, encoding='utf-8')): old[r['date']] = r
    res = get('https://query1.finance.yahoo.com/v8/finance/chart/KRW%3DX', params={'interval': '15m', 'range': '1mo'}).json()['chart']['result'][0]
    ts = res.get('timestamp') or []; cl = res['indicators']['quote'][0]['close']; now = dt.datetime.now(KST); by = {}
    for t, c in zip(ts, cl):
        if c is None: continue
        d = dt.datetime.fromtimestamp(t, KST)
        if d.weekday() >= 5 or d.hour * 60 + d.minute > 15 * 60 + 30: continue
        by[d.strftime('%Y-%m-%d')] = (d.strftime('%H:%M'), float(c))
    n = 0
    for d, (hm, c) in by.items():
        if hm < '14:30': continue                                    # 15:30 에 가까운 봉이 없으면(휴일·자료 빈 날) 적지 않는다
        if d == now.strftime('%Y-%m-%d') and now.hour * 60 + now.minute < 15 * 60 + 32: continue   # 오늘 15:30 전이면 아직
        old[d] = {'date': d, 'usdkrw': round(c, 2), 'bar_kst': hm, 'src': '야후 KRW=X 15분봉(15:30 이전 마지막 봉)'}; n += 1
    with open(p, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['date', 'usdkrw', 'bar_kst', 'src']); w.writeheader(); w.writerows(old[k] for k in sorted(old))
    last = max(old) if old else ''
    mark('fx_1530', bool(n), last, f'{n}일 갱신 · 전체 {len(old)}일')


def main():
    todo = sys.argv[1:] or ['cftc', 'cboe_pc', 'vix', 'px', 'open', 'fx']
    for t in todo:
        try: {'cftc': cftc, 'cboe_pc': cboe_pc, 'vix': vix, 'px': px, 'open': open_today, 'fx': fx}[t]()
        except Exception as e: mark(t, False, note=repr(e))
    sp = os.path.join(DATA, 'status.json')
    old = json.load(open(sp, encoding='utf-8')) if os.path.exists(sp) else {}
    old.update(STATUS)
    json.dump(old, open(sp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""돈의 흐름 — 원자료 수집(2026-12-03 추가).

받는 것
  1) KRX 투자자별 순매수 거래대금(상세 12구분) — 코스피·코스닥, 2015-01-02 ~   → money/data/inv_kospi.csv · inv_kosdaq.csv (억원)
  2) KRX 지수 종가·거래대금·상장시가총액 — 코스피(1001)·코스닥(2001)             → money/data/mcap.csv (시가총액·거래대금 조원)
  3) 네이버 증시자금동향(원천 금투협) — 고객예탁금·신용잔고·주식형/혼합형/채권형 펀드 → money/data/funds.csv (억원)

원칙
  · KRX 는 pykrx 로그인(KRX_ID·KRX_PW 환경변수)으로 받고, 워크플로가 krx-lock 줄을 지난 뒤에만 부른다.
  · 처음 한 번은 2015년부터 해 단위로 나눠 받고(조회 사이 3~5초), 그 뒤로는 마지막 날짜 앞 10일부터만 다시 받는다.
  · 당일 값은 18:40(KST) 전에는 잠정치라 넣지 않는다. 받지 못한 값은 비워 두고 status.json 에 적는다(추정으로 채우지 않음).
  · 연달아 두 번 실패하면 그 실행에서는 KRX 를 더 부르지 않는다(계정 보호).
"""
import datetime as dt, io, json, os, random, re, sys, time
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'; DATA.mkdir(exist_ok=True)
KST = dt.timezone(dt.timedelta(hours=9))
START = dt.date(2015, 1, 2)
INV_COLS = ['금융투자', '보험', '투신', '사모', '은행', '기타금융', '연기금', '기타법인', '개인', '외국인', '기타외국인']
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
status = {'at': None, 'krx': {}, 'naver': {}, 'errors': []}


def log(m): print(f'[{dt.datetime.now(KST):%H:%M:%S}] {m}', flush=True)


def read(fn):
    p = DATA / fn
    if not p.exists(): return pd.DataFrame()
    return pd.read_csv(p, dtype={'date': str})


def year_chunks(s, e):
    out = []; a = s
    while a <= e:
        b = min(dt.date(a.year, 12, 31), e); out.append((a, b)); a = dt.date(a.year + 1, 1, 1)
    return out


def merge(old, new):
    if old is None or not len(old): df = new
    else: df = pd.concat([old[~old['date'].isin(set(new['date']))], new], ignore_index=True)
    return df.sort_values('date').drop_duplicates('date', keep='last').reset_index(drop=True)


class KrxStop(Exception): pass


def krx_part(now):
    from pykrx import stock
    today = now.date(); last_ok = today if now.time() >= dt.time(18, 40) else today - dt.timedelta(days=1)
    fails = {'n': 0}; calls = {'n': 0}

    def call(fn, *a, **k):
        if fails['n'] >= 2: raise KrxStop('연달아 두 번 실패 — 이번 실행은 KRX 조회를 멈춤')
        time.sleep(random.uniform(3, 5)); calls['n'] += 1
        try:
            df = fn(*a, **k)
            if df is None or not len(df): raise ValueError('빈 데이터')
            fails['n'] = 0; return df
        except Exception as e:
            fails['n'] += 1; raise e

    def span(old):
        if len(old): s = max(START, dt.date.fromisoformat(old['date'].max()) - dt.timedelta(days=10))
        else: s = START
        return s, last_ok

    # 1) 투자자별 순매수(상세)
    for mk, fn in (('KOSPI', 'inv_kospi.csv'), ('KOSDAQ', 'inv_kosdaq.csv')):
        old = read(fn); s, e = span(old); got = []; err = None
        for a, b in year_chunks(s, e):
            try:
                df = call(stock.get_market_trading_value_by_date, f'{a:%Y%m%d}', f'{b:%Y%m%d}', mk, detail=True, on='순매수').reset_index()
                df = df.rename(columns={df.columns[0]: 'date'}); df['date'] = pd.to_datetime(df['date']).dt.strftime('%Y-%m-%d')
                miss = [c for c in INV_COLS if c not in df.columns]
                if miss: raise ValueError(f'열 없음 {miss}')
                df = df[df['date'] <= last_ok.isoformat()]
                for c in INV_COLS: df[c] = (pd.to_numeric(df[c], errors='coerce') / 1e8).round(1)   # 원 → 억원
                got.append(df[['date'] + INV_COLS]); log(f'{mk} 투자자별 {a}~{b}: {len(df)}일')
            except KrxStop as x: err = str(x); break
            except Exception as x: err = f'{a:%Y}: {x!r}'; status['errors'].append(f'{mk} 투자자별 {err}')
        if got:
            new = merge(old, pd.concat(got, ignore_index=True)); new.to_csv(DATA / fn, index=False)
            status['krx'][fn] = {'rows': len(new), 'first': new['date'].min(), 'last': new['date'].max(), 'error': err}
        else: status['krx'][fn] = {'rows': len(old), 'last': old['date'].max() if len(old) else None, 'error': err or '받은 것 없음'}

    # 2) 지수 종가·거래대금·상장시가총액
    old = read('mcap.csv'); s, e = span(old); parts = {}; err = None
    for code, nm in (('1001', 'kospi'), ('2001', 'kosdaq')):
        got = []
        for a, b in year_chunks(s, e):
            try:
                df = call(stock.get_index_ohlcv, f'{a:%Y%m%d}', f'{b:%Y%m%d}', code).reset_index()
                df = df.rename(columns={df.columns[0]: 'date'}); df['date'] = pd.to_datetime(df['date']).dt.strftime('%Y-%m-%d')
                df = df[df['date'] <= last_ok.isoformat()]
                o = pd.DataFrame({'date': df['date'], f'{nm}': pd.to_numeric(df['종가'], errors='coerce').round(2),
                                  f'{nm}_val_jo': (pd.to_numeric(df['거래대금'], errors='coerce') / 1e12).round(3),
                                  f'{nm}_mcap_jo': (pd.to_numeric(df['상장시가총액'], errors='coerce') / 1e12).round(2)})
                got.append(o); log(f'{nm} 지수 {a}~{b}: {len(o)}일')
            except KrxStop as x: err = str(x); break
            except Exception as x: err = f'{nm} {a:%Y}: {x!r}'; status['errors'].append(f'지수 {err}')
        if got: parts[nm] = pd.concat(got, ignore_index=True)
    if parts:
        new = None
        for nm, df in parts.items(): new = df if new is None else new.merge(df, on='date', how='outer')
        if len(old):
            keep = old[~old['date'].isin(set(new['date']))]
            both = old[old['date'].isin(set(new['date']))].set_index('date')
            new = new.set_index('date').combine_first(both).reset_index()        # 한쪽 지수만 받은 날은 옛 값을 남긴다
            new = pd.concat([keep, new], ignore_index=True)
        cols = ['date'] + [c for c in ['kospi', 'kospi_val_jo', 'kospi_mcap_jo', 'kosdaq', 'kosdaq_val_jo', 'kosdaq_mcap_jo'] if c in new.columns]
        new = new[cols].sort_values('date').drop_duplicates('date', keep='last'); new.to_csv(DATA / 'mcap.csv', index=False)
        status['krx']['mcap.csv'] = {'rows': len(new), 'first': new['date'].min(), 'last': new['date'].max(), 'error': err}
    else: status['krx']['mcap.csv'] = {'rows': len(old), 'last': old['date'].max() if len(old) else None, 'error': err or '받은 것 없음'}
    status['krx']['calls'] = calls['n']
    status['krx']['at'] = dt.datetime.now(KST).isoformat(timespec='seconds')      # KRX 를 실제로 받은 시각(조회를 건너뛴 실행에서는 바뀌지 않는다 — 화면 '수집 현황')


# ---------------------------------------------------------------- 네이버 증시자금동향(원천 금투협)
def parse_naver(html):
    """표에서 (날짜, 예탁금, 신용잔고, 주식형, 혼합형, 채권형) 억원을 뽑는다. 표가 없으면 빈 목록."""
    rows = []
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', html, flags=re.S):
        tds = [re.sub(r'<[^>]+>', ' ', x) for x in re.findall(r'<td[^>]*>(.*?)</td>', tr, flags=re.S)]
        if len(tds) < 11: continue
        m = re.search(r'(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})', tds[0])
        if not m: continue
        vals = []
        for i in (1, 3, 5, 7, 9):
            n = re.search(r'-?[\d,]+', tds[i]); vals.append(float(n.group().replace(',', '')) if n else None)
        rows.append([f'{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}'] + vals)
    return rows


def naver_part(full):
    import requests
    old = read('funds.csv'); pages = range(1, 400) if (full or not len(old)) else range(1, 4)
    s = requests.Session(); s.headers.update({'User-Agent': UA, 'Accept-Language': 'ko-KR,ko;q=0.9', 'Referer': 'https://stock.naver.com/'})
    got = []; err = None; empty = 0
    for p in pages:
        try:
            r = s.get('https://stock.naver.com/market/stock/kr/deposit', params={'page': p}, timeout=25)
            r.raise_for_status(); rows = parse_naver(r.text)
            if not rows:
                empty += 1
                if p == 1: err = f'표를 찾지 못함(HTTP {r.status_code}, {len(r.text)}자)'; (DATA / 'naver_debug.html').write_text(r.text[:200000], encoding='utf-8')
                if empty >= 2 or p == 1: break
                continue
            if got and rows[-1][0] >= got[-1][0]: break            # 마지막 쪽을 지나 같은 내용이 되풀이됨
            got += rows
            if p % 50 == 0: log(f'네이버 증시자금 {p}쪽, {got[-1][0]} 까지')
            time.sleep(random.uniform(0.25, 0.5))
        except Exception as x: err = f'{p}쪽: {x!r}'; break
    if got:
        new = pd.DataFrame(got, columns=['date', 'deposit_eok', 'credit_eok', 'stock_fund_eok', 'mixed_fund_eok', 'bond_fund_eok'])
        new = merge(old, new); new.to_csv(DATA / 'funds.csv', index=False)
        status['naver'] = {'rows': len(new), 'first': new['date'].min(), 'last': new['date'].max(), 'error': err}
    else: status['naver'] = {'rows': len(old), 'last': old['date'].max() if len(old) else None, 'error': err or '받은 것 없음'}
    if err: status['errors'].append(f'네이버 증시자금 {err}')


def main():
    now = dt.datetime.now(KST); status['at'] = now.isoformat(timespec='seconds')
    a = set(sys.argv[1:])
    if '--no-krx' not in a:
        try: krx_part(now)
        except Exception as x: status['errors'].append(f'KRX 전체 {x!r}')
    else: status['krx'] = {'skipped': True}
    if '--no-naver' not in a:
        try: naver_part('--naver-full' in a)
        except Exception as x: status['errors'].append(f'네이버 전체 {x!r}')
    old = {}
    try: old = json.load(open(DATA / 'status.json', encoding='utf-8'))
    except Exception: pass
    if status['krx'].get('skipped') and old.get('krx'): status['krx'] = dict({k: v for k, v in old['krx'].items() if k != 'skipped'}, skipped_now=True)
    if '--no-naver' in a: status['naver'] = {'skipped': True}
    json.dump(status, open(DATA / 'status.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    log(json.dumps(status, ensure_ascii=False))


if __name__ == '__main__':
    main()

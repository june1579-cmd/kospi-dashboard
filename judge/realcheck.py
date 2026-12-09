# -*- coding: utf-8 -*-
"""예측 검증단 — 실제 값 따로 확인(2026-12-09, 업그레이드 요청 U-1206-10 ②안 사용자 승인 — 로그인 없는 GitHub 대조).
채점에 쓰는 코스피200 일별 시가·고가·저가·종가(data/idx_ohlc.csv — 한국투자 업종기간별시세)의 최근 5거래일을
다른 공개 출처(네이버 금융 지수 일별 시세 — 로그인·키 없음)와 견줘 docs/judge/data/realcheck.json 에 적는다.
  · 0.05% 넘게 다른 칸이 있으면 status '다름' + mismatch 목록 → judge/daily.py 가 daily.json 의 checks 에 「실제 값 따로 확인」으로 올린다.
  · 출처를 못 받으면 status '확인 불가'(실패로 끝내지 않음). 원자료(idx_ohlc.csv)는 고치지 않는다 — 견주기만 한다.
  · 오늘 장이 끝나기 전(15:45 전)에는 오늘 줄을 견주지 않는다(장중 값).
  · 채점 기준(judge/criteria.json)·장부(judge/ledger.json)는 건드리지 않는다.
  python judge/realcheck.py [--n 5]
"""
import argparse, csv, json, os, re, urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'docs', 'judge', 'data', 'realcheck.json')
KST = timezone(timedelta(hours=9))
TOL = 0.05                                                          # % — JUDGE_AGENT.md §4-2 와 같은 기준
UA = 'Mozilla/5.0 (kospi-dashboard judge realcheck)'
F = ('open', 'high', 'low', 'close'); FN = {'open': '시가', 'high': '고가', 'low': '저가', 'close': '종가'}


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Referer': 'https://finance.naver.com/'})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def naver_json(d1, d2):
    """네이버 금융 siseJson — 지수 일별 [날짜, 시가, 고가, 저가, 종가, 거래량, …]"""
    t = get(f'https://api.finance.naver.com/siseJson.naver?symbol=KPI200&requestType=1&startTime={d1}&endTime={d2}&timeframe=day').decode('utf-8', 'replace')
    out = {}
    for m in re.finditer(r'\[\s*"(\d{8})"\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)', t):
        d = m.group(1); out[f'{d[:4]}-{d[4:6]}-{d[6:]}'] = tuple(float(m.group(i)) for i in range(2, 6))
    return out


def naver_chart(n):
    """네이버 차트 자료(fchart — 같은 출처의 다른 길, 위가 막혔을 때) 날짜|시가|고가|저가|종가|거래량"""
    t = get(f'https://fchart.stock.naver.com/sise.nhn?symbol=KPI200&timeframe=day&count={n}&requestType=0').decode('euc-kr', 'replace')
    out = {}
    for m in re.finditer(r'data="(\d{8})\|([\d.]+)\|([\d.]+)\|([\d.]+)\|([\d.]+)\|', t):
        d = m.group(1); out[f'{d[:4]}-{d[4:6]}-{d[6:]}'] = tuple(float(m.group(i)) for i in range(2, 6))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--n', type=int, default=5); a = ap.parse_args()
    now = datetime.now(KST); today = now.strftime('%Y-%m-%d')
    ours = {}
    for r in csv.DictReader(open(os.path.join(ROOT, 'data', 'idx_ohlc.csv'), encoding='utf-8')):
        if r.get('idx') != 'k200': continue
        try: ours[r['date']] = tuple(float(r[k]) for k in F)
        except Exception: continue
    dates = sorted(ours)
    if dates and dates[-1] == today and now.strftime('%H%M') < '1545': dates = dates[:-1]   # 장중 값은 견주지 않음
    dates = dates[-a.n:]
    res = dict(built=now.strftime('%Y-%m-%d %H:%M KST'), tol_pct=TOL, ours='data/idx_ohlc.csv(한국투자 업종기간별시세)', dates=dates, src=None, status=None,
               n_compared=0, max_diff=None, rows=[], mismatch=[], errors=[])
    best = None
    if dates:
        d1 = (datetime.strptime(dates[0], '%Y-%m-%d') - timedelta(days=3)).strftime('%Y%m%d'); d2 = dates[-1].replace('-', '')
        for name, fn in (('네이버 금융 지수 일별(siseJson)', lambda: naver_json(d1, d2)), ('네이버 차트(fchart)', lambda: naver_chart(a.n + 10))):
            try: got = fn()
            except Exception as e:
                res['errors'].append(f'{name}: {type(e).__name__} {str(e)[:80]}'); continue
            cov = sum(1 for d in dates if d in got)
            if best is None or cov > best[2]: best = (name, got, cov)
            if cov == len(dates): break
            res['errors'].append(f'{name}: 날짜 {cov}/{len(dates)}개만 있음')
    theirs = {}
    if best and best[2]: res['src'], theirs = best[0], best[1]
    for d in dates:
        o, t = ours[d], theirs.get(d)
        if t is None:
            res['rows'].append(dict(date=d, ours=dict(zip(F, o)), theirs=None, diff_pct=None, max_diff=None)); continue
        diffs = {k: (round(abs(o[i] / t[i] - 1) * 100, 4) if t[i] else None) for i, k in enumerate(F)}
        mx = max([v for v in diffs.values() if v is not None], default=None)
        res['rows'].append(dict(date=d, ours=dict(zip(F, o)), theirs=dict(zip(F, t)), diff_pct=diffs, max_diff=mx))
        bad = [k for k, v in diffs.items() if v is not None and v > TOL]
        if bad:
            res['mismatch'].append(dict(date=d, fields=bad, text=f'{d} 코스피200 ' + ' · '.join(f'{FN[k]} {o[F.index(k)]} ≠ {t[F.index(k)]}({diffs[k]:.3f}%)' for k in bad) + f" — {res['src']}"))
    n = sum(1 for r in res['rows'] if r.get('theirs'))
    res['n_compared'] = n
    res['max_diff'] = max([r['max_diff'] for r in res['rows'] if r.get('max_diff') is not None], default=None)
    res['status'] = '확인 불가' if not n else ('다름' if res['mismatch'] else ('같음' if n == len(dates) else '일부만 같음'))
    res['note'] = {'같음': f'최근 {n}거래일 시가·고가·저가·종가가 모두 {TOL}% 안에서 같음',
                   '일부만 같음': f'{len(dates)}거래일 가운데 {n}거래일만 견줌(나머지는 출처에 없음) — 견준 날은 모두 {TOL}% 안',
                   '다름': f'{len(res["mismatch"])}거래일에서 {TOL}% 넘게 다른 칸이 있음 — daily.json 의 checks 에 올림',
                   '확인 불가': '다른 출처를 받지 못함 — 원자료는 그대로 두고 다음 실행에서 다시 견줌'}[res['status']]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('실제 값 따로 확인:', res['status'], '·', res['note'], '· 출처', res['src'], '· 최대 차이', res['max_diff'], '%', ('· ' + ' / '.join(res['errors'])) if res['errors'] else '', flush=True)


if __name__ == '__main__':
    main()

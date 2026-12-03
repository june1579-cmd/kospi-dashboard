#!/usr/bin/env python3
"""KRX 조회가 필요한지 정한다 — 출력 'krx=true|false'(GITHUB_OUTPUT 용). 이유는 표준오류로.
필요한 때: 자료 파일이 없거나, 코스피 대시보드가 이미 가진 마지막 거래일(out/market_daily.csv)보다 돈의 흐름 자료가 이를 때.
당일 값은 18:40 이후에만 확정치로 본다."""
import csv, datetime as dt, os, sys
from pathlib import Path
R = Path(__file__).resolve().parent
KST = dt.timezone(dt.timedelta(hours=9)); now = dt.datetime.now(KST)
mode = os.environ.get('KRX_MODE', 'auto')
def last(p):
    try:
        with open(p, encoding='utf-8-sig') as f: rows = [r['date'] for r in csv.DictReader(f) if r.get('date')]
        return max(rows) if rows else ''
    except Exception: return ''
have = min(last(R / 'data' / f) for f in ('inv_kospi.csv', 'inv_kosdaq.csv', 'mcap.csv'))
ok = now.date() if now.time() >= dt.time(18, 40) else now.date() - dt.timedelta(days=1)
want = min(last(R.parent / 'out' / 'market_daily.csv') or ok.isoformat(), ok.isoformat())
need = mode == 'force' or (mode != 'skip' and (not have or have < want))
if not (os.environ.get('KRX_ID') and os.environ.get('KRX_PW')) and need: print('KRX 비밀값 없음 — 익명으로 시도', file=sys.stderr)
print(f'가진 날짜 {have or "없음"} · 있어야 할 날짜 {want} · mode {mode} → {"조회" if need else "건너뜀"}', file=sys.stderr)
print('krx=' + ('true' if need else 'false'))

# 모의투자 연구소 — 예비 예약용: 마지막 거래일분을 저녁에 이미 계산했으면 skip=1 을 적는다(2026-12-05)
#   python paper/fresh.py _bars/bars   → GITHUB_ENV 에 skip=1 (이미 함) 또는 아무것도 안 적음
import glob, gzip, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fs = sorted(glob.glob(os.path.join(sys.argv[1], 'etf', '*.csv.gz')))
last = ''
if fs:
    with gzip.open(fs[-1], 'rt') as f:
        for line in f:
            if line[:4].isdigit() and line[:10] > last: last = line[:10]
try: p = json.load(open(os.path.join(ROOT, 'docs', 'paper', 'data', 'paper.json'), encoding='utf-8'))
except Exception: p = {}
done = bool(last) and p.get('last_date') == last and str(p.get('built', ''))[:16] >= last + ' 20:30'
print(f"마지막 분봉 날짜 {last or '없음'} · 웹판 자료 {p.get('last_date')} ({p.get('built')}) → {'이미 함' if done else '계산함'}")
if done and os.environ.get('GITHUB_ENV'): open(os.environ['GITHUB_ENV'], 'a').write('skip=1\n')

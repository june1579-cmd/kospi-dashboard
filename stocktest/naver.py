#!/usr/bin/env python3
"""네이버 금융 공개 차트(fchart.stock.naver.com)에서 1분봉 · 일봉을 받는다(로그인 없음, 읽기만).
- 1분봉: 값은 '그 분의 마지막 체결가'와 '그날 누적 거래량'만 온다(시가 · 고가 · 저가는 null). 최근 약 1주일치만 준다.
- 일봉: 시가 · 고가 · 저가 · 종가 · 거래량.
쓰는 곳: 2026-12-11 '찾은 종목 시험'에서 분봉 묶음(lead-data, 12/3까지) 뒤의 날짜(12/4~)를 시험하려고.
받은 그대로 저장하고, 맞는지는 naver_check.py 가 분봉 묶음 · 연구소 1분봉과 대조해 따로 점검한다."""
import argparse, csv, gzip, json, os, re, time, datetime as dt
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument('--codes', required=True, help='한 줄에 종목코드 하나')
ap.add_argument('--out', required=True)
ap.add_argument('--sleep', type=float, default=0.4)
A = ap.parse_args()
os.makedirs(A.out, exist_ok=True)
codes = [c.strip() for c in open(A.codes, encoding='utf-8') if c.strip()]
URL = 'https://fchart.stock.naver.com/sise.nhn?symbol={c}&timeframe={tf}&count={n}&requestType=0'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)', 'Referer': 'https://finance.naver.com/'}


def get(code, tf, n):
    for k in range(3):
        try:
            req = urllib.request.Request(URL.format(c=code, tf=tf, n=n), headers=UA)
            with urllib.request.urlopen(req, timeout=20) as r:
                x = r.read().decode('euc-kr', 'replace')
            items = re.findall(r'<item data="([^"]+)"', x)
            name = re.search(r'name="([^"]*)"', x)
            return (name.group(1) if name else ''), items
        except Exception as e:  # 잠깐 쉬고 다시
            err = e; time.sleep(2 + 3 * k)
    raise RuntimeError(f'{code} {tf}: {err}')


meta = dict(fetched_kst=(dt.datetime.utcnow() + dt.timedelta(hours=9)).strftime('%Y-%m-%d %H:%M'), source=URL, codes={})
fm = gzip.open(os.path.join(A.out, 'naver_min.csv.gz'), 'wt', encoding='utf-8', newline='')
fd = open(os.path.join(A.out, 'naver_day.csv'), 'w', encoding='utf-8', newline='')
wm, wd = csv.writer(fm), csv.writer(fd)
wm.writerow(['code', 'date', 'hhmm', 'close', 'cumvol']); wd.writerow(['code', 'date', 'open', 'high', 'low', 'close', 'volume'])
for i, c in enumerate(codes):
    info = {}
    try:
        name, items = get(c, 'minute', 5000)
        for it in items:
            p = it.split('|')
            if len(p) < 6 or p[4] in ('null', ''): continue
            wm.writerow([c, p[0][:8], p[0][8:12], p[4], p[5]])
        info.update(name=name, minute_n=len(items), minute_first=items[0].split('|')[0] if items else None,
                    minute_last=items[-1].split('|')[0] if items else None)
        time.sleep(A.sleep)
        _, items = get(c, 'day', 40)
        for it in items:
            p = it.split('|')
            if len(p) < 6: continue
            wd.writerow([c, p[0][:8]] + p[1:6])
        info.update(day_n=len(items), day_last=items[-1].split('|')[0] if items else None)
    except Exception as e:
        info['error'] = str(e)[:200]
    meta['codes'][c] = info
    time.sleep(A.sleep)
    if i % 20 == 0: print(i, c, info.get('name'), info.get('minute_n'), info.get('error', ''), flush=True)
fm.close(); fd.close()
json.dump(meta, open(os.path.join(A.out, 'naver_meta.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('done', len(codes), 'codes,', sum(1 for v in meta['codes'].values() if 'error' in v), 'errors')

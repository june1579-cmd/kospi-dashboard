# -*- coding: utf-8 -*-
# 본 저장소 reach/bars.py 에서 수집에 쓰는 것만 뽑음(quarter_months) — ops/private/bundle.py 가 만듦. 여기서 고치지 않는다.
import json, os
from datetime import date, timedelta
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTRACTS = [('101W12', date(2025, 12, 11)), ('A01603', date(2026, 3, 12)), ('A01606', date(2026, 6, 11)), ('A01609', date(2026, 9, 10)), ('A01612', date(2026, 12, 10)),
             ('A01703', date(2027, 3, 11)), ('A01706', date(2027, 6, 10)), ('A01709', date(2027, 9, 9)), ('A01712', date(2027, 12, 9))]
def quarter_months(d0, n=3):
    """d0 날(같은 날 포함) 이후 만기인 코스피200 선물 분기 월물 n 개 → [(코드, 만기일)] (2026-12-10, 돈의 흐름 '쌓이는 월물' 칸).
    위 표를 먼저 쓰고, 표가 끝나면 둘째 목요일(휴장이면 앞 거래일, pkg/holidays_kr.json)·새 코드 A01{연도 끝자리}{월} 규칙으로 잇는다."""
    out = [(c, e) for c, e in CONTRACTS if e >= d0]
    if len(out) < n:
        try:
            hol = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays') or []
            hol = {(h if isinstance(h, str) else h.get('date', '')) for h in hol}
        except Exception:
            hol = set()
        last = out[-1][1] if out else CONTRACTS[-1][1]
        y, m = last.year, last.month
        while len(out) < n:
            m += 3
            if m > 12: y, m = y + 1, m - 12
            e = date(y, m, 1); e += timedelta(days=(3 - e.weekday()) % 7 + 7)
            while e.isoformat() in hol or e.weekday() >= 5: e -= timedelta(days=1)
            if e >= d0: out.append((f'A01{y % 10}{m:02d}', e))
    return out[:n]

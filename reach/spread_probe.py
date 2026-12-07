# 호가 차이 기록 시험(2026-12-07) — reach/flow.py 에 넣은 것과 같은 함수(ask_bid)·같은 고르기를 한 번 돌려 본다. 저장하지 않고 로그만 남긴다(조회 15번 안팎).
import os, sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS, front_code, weekly_codes, fut_now, ask_bid

k = KIS(gap=0.12)
if not k.ok(): print('키 없음'); sys.exit(0)
tn = datetime.now(ZoneInfo('Asia/Seoul'))


def _exp_date(kind, ex):
    try:
        if kind == "om": y, m_, wd, n_ = int(ex[:4]), int(ex[4:6]), 3, 2
        else: y, m_, wd, n_ = 2000 + int(ex[:2]), int(ex[2:4]), (3 if kind == "owt" else 0), int(ex[5])
        d0 = date(y, m_, 1); d0 += timedelta(days=(wd - d0.weekday()) % 7); return d0 + timedelta(days=7 * (n_ - 1))
    except Exception: return None


for ec in ("069500", "122630", "114800", "252670"): print('etf', ec, ask_bid(k, ec, "J"))
fc = front_code(); code = fc[0] if isinstance(fc, (tuple, list)) else fc
f = fut_now(k, code); print('fut', code, f.get('cur'), ask_bid(k, code, "F"))
WK = weekly_codes(); F = f.get("cur"); best = None
print('만기 표기', {kind: sorted({x[4] for x in WK if x[0] == kind})[:4] for kind in ("om", "owt", "owm")})
for kind in ("om", "owt", "owm"):
    for ex in {x[4] for x in WK if x[0] == kind}:
        ed = _exp_date(kind, ex)
        if ed and ed >= tn.date() and (best is None or ed < best[0]): best = (ed, kind, ex)
print('고른 계열', best)
if F and best:
    g = [x for x in WK if x[0] == best[1] and x[4] == best[2]]
    ks = sorted({x[3] for x in g}, key=lambda v: abs(v - F))[:4]
    for kk, sc, cp, K, ex in [x for x in g if x[3] in ks]: print(kk, sc, cp, K, ex, ask_bid(k, sc, "O"))
print('호출', k.calls, '오류', k.errors)

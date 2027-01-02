# -*- coding: utf-8 -*-
"""usx/sessions.py — 미국 주식시장 23시간 거래(2026-12-07 한국 시각 시행)의 세션 시간표 한 곳(2026-12-08).

왜: 2026-12-06 21:00(뉴욕)부터 나스닥·NYSE 아르카 등 5개 거래소가 '야간 세션'(뉴욕 21:00~04:00)을 더해 하루 23시간·주 5일 거래한다.
    미국 시간에 기대는 코드가 저마다 16:00·16:30 같은 숫자와 휴장일 목록을 따로 들고 있어, 세션 경계가 늘어난 지금은 한 곳에서 묻게 한다.
    (예전 목록은 그대로 두었다 — fo/us_due.py · fo/scorecard.py · dashboard_collect.py · health_check.py · docs/fo/health.js · docs/datahub/judge.js. `python usx/sessions.py --check` 가 서로 같은지 본다.)

하루(거래일 T, 뉴욕 시각)
    야간 세션   T 전날 21:00 ~ T 04:00   (나스닥은 03:55 에 끝냄 · 지정가 주문만 · 체결은 거래일 T 로 집계 · 휴장일 전날 밤에는 열리지 않음)
    프리마켓    T 04:00 ~ 09:30
    정규장      T 09:30 ~ 16:00          (조기 마감일은 13:00) — 공식 시가·종가는 여전히 여기서만 정해진다
    애프터마켓  T 16:00 ~ 20:00          (조기 마감일은 13:00 ~ 17:00)
    쉬는 시간   T 20:00 ~ 21:00          (국내 증권사는 이 한 시간을 대체거래소로 메운다 — 한국투자 '주간거래' 칸)
한국 시각(겨울 / 서머타임): 야간 11:00~18:00 / 10:00~17:00 · 프리 18:00~23:30 / 17:00~22:30 · 정규 23:30~06:00 / 22:30~05:00 · 애프터 06:00~10:00 / 05:00~09:00
    → 한국 날짜 D 의 낮에 열리는 야간 세션은 미국 거래일 D 의 것이다(날짜가 같다).

알아 둘 것
  · 휴장일 다음 거래일의 야간 세션(휴장일 저녁 21:00 출발)은 열리는 것으로 안내돼 있으나 직접 확인한 것은 아니다 → sessions()['overnight_sure'] 가 False.
  · 목록 밖의 해(2028~)는 평일을 모두 거래일로 본다(known=False). 해가 바뀌기 전에 HOLIDAYS·EARLY 를 채울 것(거래소 공지 기준).
쓰는 곳: usx/collect.py(미국 23시간 분봉) — 다른 코드는 필요해질 때 이 파일을 가져다 쓴다.
"""
import sys
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo('America/New_York'); KST = ZoneInfo('Asia/Seoul')
START_235 = date(2026, 12, 7)          # 첫 야간 세션이 속한 거래일(뉴욕 12/6 21:00 출발)
# 뉴욕 증시 휴장일(NYSE 공지 — 2026·2027). 다른 여섯 파일의 목록과 같아야 한다.
HOLIDAYS = {'2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07', '2026-11-26', '2026-12-25',
            '2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26', '2027-05-31', '2027-06-18', '2027-07-05', '2027-09-06', '2027-11-25', '2027-12-24'}
EARLY = {'2026-11-27', '2026-12-24', '2027-11-26'}    # 조기 마감(정규장 13:00 · 애프터마켓 17:00 까지)
KNOWN_YEARS = {2026, 2027}
NAMES = {'overnight': '야간 세션', 'pre': '프리마켓', 'regular': '정규장', 'post': '애프터마켓', 'pause': '쉬는 시간', 'closed': '휴장'}


def _d(x):
    return x if isinstance(x, date) and not isinstance(x, datetime) else date.fromisoformat(str(x)[:10])


def known(d):
    return _d(d).year in KNOWN_YEARS


def is_trading_day(d):
    d = _d(d); return d.weekday() < 5 and d.isoformat() not in HOLIDAYS


def next_trading_day(d, n=1):
    d = _d(d)
    for _ in range(n):
        d += timedelta(days=1)
        while not is_trading_day(d): d += timedelta(days=1)
    return d


def prev_trading_day(d, n=1):
    d = _d(d)
    for _ in range(n):
        d -= timedelta(days=1)
        while not is_trading_day(d): d -= timedelta(days=1)
    return d


def sessions(t):
    """거래일 t 의 세션별 (시작, 끝) — 뉴욕 시각. 거래일이 아니면 None.
    야간 세션은 2026-12-07 거래일부터, 그리고 그 거래일의 전날이 일~목요일일 때만 있다(= 월~금 거래일 모두). 'overnight' 이 None 이면 그날은 야간 세션이 없다."""
    t = _d(t)
    if not is_trading_day(t): return None
    at = lambda d, h, m=0: datetime.combine(d, time(h, m), NY)
    early = t.isoformat() in EARLY; prev = t - timedelta(days=1)
    reg_end = at(t, 13) if early else at(t, 16); post_end = at(t, 17) if early else at(t, 20)
    S = {'pre': (at(t, 4), at(t, 9, 30)), 'regular': (at(t, 9, 30), reg_end), 'post': (reg_end, post_end), 'early_close': early,
         'overnight': (at(prev, 21), at(t, 4)) if t >= START_235 else None,
         'overnight_sure': t >= START_235 and (prev.weekday() == 6 or is_trading_day(prev)), 'known': known(t)}
    return S


def trade_date(ny_dt):
    """뉴욕 시각 ny_dt 의 체결이 속하는 거래일. 20:00 뒤(쉬는 시간·야간 세션 앞부분)는 다음 거래일, 휴일·주말은 다음 거래일."""
    if ny_dt.tzinfo is not None: ny_dt = ny_dt.astimezone(NY)
    d = ny_dt.date()
    if ny_dt.hour >= 20 or not is_trading_day(d): return next_trading_day(d)
    return d


def stage(now=None):
    """지금(없으면 현재 시각)이 어느 세션인지: ('overnight'|'pre'|'regular'|'post'|'pause'|'closed', 거래일 또는 None)"""
    now = (now or datetime.now(NY)).astimezone(NY); t = trade_date(now); S = sessions(t)
    for k in ('overnight', 'pre', 'regular', 'post'):
        if S[k] and S[k][0] <= now < S[k][1]: return k, t
    if now.hour == 20 and is_trading_day(now.date()) and S['overnight'] and S['overnight'][0].date() == now.date(): return 'pause', t
    return 'closed', None


def complete(t, now=None, grace_min=5):
    """거래일 t 의 모든 세션(애프터마켓까지)이 끝났는가"""
    S = sessions(t)
    if not S: return False
    return (now or datetime.now(NY)).astimezone(NY) >= S['post'][1] + timedelta(minutes=grace_min)


# ───────── 한국투자(국내 증권사 HTS) 기준 시간표 — 관심 100칸이 쓰는 것 ─────────
# 2026-12-18 사용자 "운영 되는 기준에 맞춰서 실시간 반영, 표시": 관심 100칸은 값을 한국투자에서 받으므로 한국투자가 실제로 주는 세션에 맞춘다.
#   시험(watch/probe_us2.py, 2026-12-18 한국 10:36): 대체거래소(BAQ) 1분봉이 뉴욕 20:00(한국 10:00)부터 있음 · 나스닥(NAS) 애프터마켓 1분봉은 뉴욕 19:00(한국 09:00)에서 끝남
#   (야후 통합 시세는 애프터마켓이 뉴욕 20:00 까지 — 한국투자는 그 마지막 한 시간을 주지 않음).
#   주간거래   T 전날 20:00 ~ T 04:00   대체거래소(한국투자 BAQ·BAY·BAA) — 기준가 = 앞 정규장 종가
#   프리마켓   T 04:00 ~ 09:30 · 정규장 T 09:30 ~ 16:00(조기 마감일 13:00) · 애프터마켓 T 16:00 ~ 19:00(조기 마감일 13:00 ~ 17:00 — 직접 확인 안 함)
#   쉬는 시간  애프터마켓 끝 ~ 다음 주간거래 시작(보통 뉴욕 19:00~20:00 = 한국 겨울 09:00~10:00) · 그보다 긴 빈 때(주말·휴장일)는 휴장
# 한국 시각(겨울 / 서머타임): 주간거래 10:00~18:00 / 09:00~17:00 · 프리 18:00~23:30 / 17:00~22:30 · 정규 23:30~06:00 / 22:30~05:00 · 애프터 06:00~09:00 / 05:00~08:00
KIS_NAMES = {'overnight': '주간거래', 'pre': '프리마켓', 'regular': '정규장', 'post': '애프터마켓', 'pause': '쉬는 시간', 'closed': '휴장'}


def kis_sessions(t):
    """거래일 t 의 한국투자 기준 세션 (시작, 끝) — 뉴욕 시각. 거래일이 아니면 None"""
    S = sessions(t)
    if not S: return None
    t = _d(t); at = lambda d, h, m=0: datetime.combine(d, time(h, m), NY); prev = t - timedelta(days=1)
    reg = S['regular']; post = (reg[1], at(t, 17) if S['early_close'] else at(t, 19))
    return {'overnight': (at(prev, 20), at(t, 4)) if t >= START_235 else None, 'pre': S['pre'], 'regular': reg, 'post': post,
            'early_close': S['early_close'], 'known': S['known']}


def kis_windows(now=None, back_h=26, fwd_h=8):
    """now 앞뒤로 한국투자 기준 세션 칸 [(시작, 끝, 열쇠)] — 사이 빈 때는 'pause'(61분 이하) 또는 'closed'. 시각은 뉴욕(aware)"""
    now = (now or datetime.now(NY)).astimezone(NY); d = now.date(); a, b = now - timedelta(hours=back_h), now + timedelta(hours=fwd_h)
    t = prev_trading_day(d, 3); seg = []
    while t <= next_trading_day(d, 2):
        S = kis_sessions(t)
        for k in ('overnight', 'pre', 'regular', 'post'):
            if S and S[k]: seg.append((S[k][0], S[k][1], k))
        t = next_trading_day(t)
    seg.sort(); out = []
    for i, (s0, s1, k) in enumerate(seg):
        if i and seg[i - 1][1] < s0: out.append((seg[i - 1][1], s0, 'pause' if s0 - seg[i - 1][1] <= timedelta(minutes=61) else 'closed'))
        out.append((s0, s1, k))
    return [(max(s0, a), min(s1, b), k) for s0, s1, k in out if s1 > a and s0 < b]


def kis_stage(now=None):
    """한국투자 기준 지금 세션: ('overnight'|'pre'|'regular'|'post'|'pause'|'closed', 거래일 또는 None) — 쉬는 시간·휴장은 다음 거래일"""
    now = (now or datetime.now(NY)).astimezone(NY)
    for s0, s1, k in kis_windows(now, 1, 1):
        if s0 <= now < s1:
            if k in ('pause', 'closed'): return k, (trade_date(s1 + timedelta(minutes=1)) if k == 'pause' else None)
            return k, trade_date(now) if k != 'overnight' else trade_date(s1 - timedelta(minutes=1))
    return 'closed', None


def kis_last_post(now=None):
    """now 앞에서 가장 최근에 끝난 애프터마켓 (시작, 끝) — 뉴욕 시각. 없으면 None"""
    now = (now or datetime.now(NY)).astimezone(NY)
    ps = [(s0, s1) for s0, s1, k in kis_windows(now, 96, 1) if k == 'post' and s1 <= now]          # 끝난 것만(지금 열려 있는 애프터는 빼고)
    return ps[-1] if ps else None


def kst_table(t):
    """거래일 t 의 세션을 한국 시각 글로(화면·기록용). 예: {'overnight': '12/09 11:00~18:00', ...}"""
    S = sessions(t); out = {}
    if not S: return out
    for k in ('overnight', 'pre', 'regular', 'post'):
        if not S[k]: continue
        a, b = (x.astimezone(KST) for x in S[k])
        out[k] = f"{a:%m/%d %H:%M}~{b:%H:%M}" + ('' if a.date() == b.date() else f"(다음 날)")
    return out


def _check():
    """예전 휴장일 목록 여섯 곳(파이썬 넷 · 웹판 스크립트 둘)이 이 파일과 같은지 — 다르면 1 로 끝난다(값은 고치지 않는다)."""
    import os, re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); bad = 0
    for f, name in (('fo/us_due.py', 'US_HOL'), ('fo/scorecard.py', 'US_HOL'), ('dashboard_collect.py', 'US_HOLIDAYS'), ('health_check.py', 'US_HOLIDAYS'),
                    ('docs/fo/health.js', 'US_HOL'), ('docs/datahub/judge.js', 'USH')):
        try: t = open(os.path.join(root, f), encoding='utf-8').read()
        except Exception as e: print(f'  {f}: 읽지 못함 {type(e).__name__}'); bad += 1; continue
        m = re.search(name + r'\s*=\s*(?:new\s+Set\s*\()?\s*([\{\[])', t)      # 파이썬 { … } · 자바스크립트 { … } 또는 new Set([ … ])
        if not m: print(f'  {f}: 목록을 찾지 못함'); bad += 1; continue
        i = m.end() - 1; dep = 0; op = t[i]; cl = '}' if op == '{' else ']'
        for j in range(i, len(t)):
            dep += t[j] == op; dep -= t[j] == cl
            if dep == 0: break
        got = {x for x in re.findall(r'\d{4}-\d{2}-\d{2}', re.sub(r'#[^\n]*', '', t[i:j + 1])) if int(x[:4]) in KNOWN_YEARS}
        if got != HOLIDAYS: print(f'  {f}: 다름 — 이 파일에만 {sorted(HOLIDAYS - got)} · 그쪽에만 {sorted(got - HOLIDAYS)}'); bad += 1
        else: print(f'  {f}: 같음({len(got)}일)')
    return bad


if __name__ == '__main__':
    if '--check' in sys.argv:
        b = _check(); print('휴장일 목록', '모두 같음' if not b else f'{b}곳 다름'); sys.exit(1 if b else 0)
    now = datetime.now(NY); st, td = stage(now)
    print(f"지금 뉴욕 {now:%Y-%m-%d %H:%M} · 한국 {now.astimezone(KST):%m-%d %H:%M} → {NAMES[st]}" + (f' (거래일 {td})' if td else ''))
    t = trade_date(now) if st != 'closed' else next_trading_day(now.date())
    for _ in range(4):
        S = sessions(t); print(f"  거래일 {t} {'(조기 마감)' if S['early_close'] else ''} 한국 시각:", ' · '.join(f"{NAMES[k]} {v}" for k, v in kst_table(t).items()), '' if S['overnight_sure'] or not S['overnight'] else '· 야간 세션은 확인 전')
        t = next_trading_day(t)

# -*- coding: utf-8 -*-
"""대시보드 연구소 — 실시간 수집 재기(갈래 2 '빠른 실시간 수집법'의 측정 쪽, 2026-12-07).

장이 끝난 뒤, 그날 쌓인 실시간 기록 파일에서 끊김·늦은 시작·일찍 끝남·기록 간격을 잰다. 수집기를 건드리지 않는다.
  · intraday-flow 가지: 선물 체결 1초(tick)·수급 약 10초(x)·프로그램 매매(prog)·돈의 흐름(money)·야간선물(night)
  · theme-data 가지:    테마 강세 5분 눈금(grp5)
잴 수 없는 것은 추정하지 않고 '확인 불가'로 둔다. 지금 기록에는 '받은 시각'이 따로 없어서
체결에서 화면까지의 늦음(지연)은 확인 불가였다 — 2026-12-15 부터 1초 기록의 lag 칸(받은 시각 − 체결 시각)이 있으면 그 구간만 잰다(중계·화면 쪽은 아직 확인 불가).
"""
import csv
import datetime
import gzip
import io
import json
import os
import statistics

from common import stamp

# 알려진 쉼(2026-12-12, 실험 lab/20261212-rt-known-pause): 수집기가 일부러 쉬거나 실행을 교대하는 시각.
# 끊김이 이 창 안에서 시작하고 끝나면 '알려진 쉼'으로 따로 센다. 끊김 수·합계(gap_n·gap_total_s)는 그대로 두고
# (자기 성적표의 전후 비교가 같은 식으로 재도록), 경고(flags)만 알려진 쉼을 뺀 끊김으로 낸다. 창보다 길게 끊기면 그대로 경고.
#   · 09:06~09:12 — reach/flow.py 첫 줄: 09:07 한국투자 호출 한도 재측정과 겹치지 않게 쉼
#   · 12:00 무렵 — intraday-flow 오전·오후 실행 교대(11:35·11:58 예약) — 매일 96~114초(12-04~12-11)
#   · 23:55 무렵 — night-rt 교대(23:57 예약), 05:49~06:00 — 교대(05:52 예약)·야간 마감 단일가
KNOWN_PAUSES = {
    'tick': [('11:58', '12:05', '오전·오후 실행 교대')],
    'x': [('09:05', '09:13', '09:06~09:12 호출 한도 재측정 피함'), ('11:58', '12:05', '오전·오후 실행 교대')],
    'prog': [('09:05', '09:13', '09:06~09:12 호출 한도 재측정 피함'), ('11:58', '12:05', '오전·오후 실행 교대')],
    'night': [('23:53', '00:02', '밤 실행 교대'), ('05:47', '06:03', '새벽 교대·마감 단일가')],
}
# 분기 선물 만기일(3·6·9·12월 둘째 목요일)에는 만기 월물이 15:20 에 끝난다 — 그날은 끝 시각을 이것으로 본다.
# 휴장으로 만기일이 당겨지는 해는 잡지 못한다(그날은 예전처럼 '일찍 끝남'이 날 수 있음).
EXPIRY_END = {'tick': '15:20'}


def _is_quarter_expiry(date):
    try:
        d = datetime.date.fromisoformat(str(date)[:10])
    except Exception:
        return False
    return d.month in (3, 6, 9, 12) and d.weekday() == 3 and 8 <= d.day <= 14


def _in_win(a_tod, b_tod, w0, w1):
    """끊김(a→b, 하루 안의 초)이 창(w0~w1, 초) 안에서 시작하고 끝나는지. 자정을 넘는 창도 본다."""
    if w1 < w0:
        a_tod = a_tod + 86400 if a_tod < w0 else a_tod
        b_tod = b_tod + 86400 if b_tod < w0 else b_tod
        w1 += 86400
    return w0 <= a_tod <= b_tod <= w1


def _hm(s):
    h, m = s.split(':')[:2]
    return int(h) * 60 + int(m)


def _sec(s):
    a = s.strip().split(':')
    return int(a[0]) * 3600 + int(a[1]) * 60 + (int(float(a[2])) if len(a) > 2 else 0)


def _fmt(sec):
    sec = int(sec) % 86400
    return '%02d:%02d:%02d' % (sec // 3600, sec % 3600 // 60, sec % 60)


def _read_col(path, col, skip_empty=False):
    """col 칸 값 목록. skip_empty=True 면 col 밖의 칸이 모두 빈 줄(값 없이 시각만 찍힌 줄)은 빼고,
    뺀 줄 수를 함께 돌려준다 — (값 목록, 뺀 줄 수).

    2026-12-18: 수집기가 한국투자에 연결하지 못한 동안에도 시각만 찍힌 빈 줄을 몇 분마다 남겨
    (오전 실행 50178991901 — 호출 856 · 오류 856, 끝 24행), 이 재기가 그 빈 줄을 '받음'으로 세었다.
    그래서 수급 기록 오전 3시간 넘는 빠짐이 '끊김 36번'으로만 보이고 '늦게 시작'이 안 잡혔다.
    칸이 시각 하나뿐인 파일은 그대로 센다(뺄 값 칸이 없음)."""
    opener = gzip.open if path.endswith('.gz') else open
    with opener(path, 'rb') as f:
        text = f.read().decode('utf-8', 'replace')
    rows = csv.reader(io.StringIO(text))
    head = next(rows, None)
    if not head:
        return ([], 0) if skip_empty else []
    idx = head.index(col) if col in head else 0
    out, empty = [], 0
    for r in rows:
        if not (len(r) > idx and r[idx]):
            continue
        if skip_empty and len(head) > 1 and not any(v.strip() for i, v in enumerate(r) if i != idx):
            empty += 1
            continue
        out.append(r[idx])
    return (out, empty) if skip_empty else out


LAG_SLOW_S = 2.0   # 늦음 깃발: lag 가운데 값이 이보다 크면(2026-12-15 연구소 — 12-15 첫 날 가운데 0.64초)


def _lag(path):
    """기록에 'lag' 칸(받은 시각 − 거래소 체결 시각, 초 — 2026-12-14 반영 tick-lag)이 있으면 요약, 없으면 None.
    체결 시각이 1초 단위라 값에는 평균 약 0.5초가 단위 탓으로 더해져 있다(추정하지 않고 그대로 적는다)."""
    opener = gzip.open if path.endswith('.gz') else open
    with opener(path, 'rb') as f:
        text = f.read().decode('utf-8', 'replace')
    rows = csv.reader(io.StringIO(text))
    head = next(rows, None) or []
    if 'lag' not in head or 'ts' not in head:
        return None
    li, ti = head.index('lag'), head.index('ts')
    vals, byh = [], {}
    for r in rows:
        if len(r) <= max(li, ti) or not r[li]:
            continue
        try:
            v = float(r[li])
        except ValueError:
            continue
        vals.append(v)
        byh.setdefault(r[ti][:2], []).append(v)
    if not vals:
        return None
    vals.sort()

    def q(p):
        return round(vals[min(len(vals) - 1, int(len(vals) * p))], 2)
    return {'n': len(vals), 'median_s': q(0.5), 'p90_s': q(0.9), 'p99_s': q(0.99), 'max_s': round(vals[-1], 2),
            'over_2s': sum(1 for v in vals if v > 2), 'neg': sum(1 for v in vals if v < 0),
            'by_hour_median_s': {h: round(statistics.median(v), 2) for h, v in sorted(byh.items())}}


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


STALL_RESUME_S = 2.0   # 끊김 뒤 다시 받은 첫 칸의 lag 가 이 이상이면 '멈춤'(받는 쪽이 밀림), 밑이면 '거래 없음으로 보임'
                       # (2026-12-24 연구소 — 12-23 12:19 18초 끊김은 첫 칸 0.14초 = 조용한 장, 12-24 11:36 19초 끊김은 4.89초 =
                       #  중계 다시 붙기(open_timeout 10초)가 체결 받기를 막음. 끊김 수·합계는 그대로 두고 갈래만 붙인다)


def _lag_at(path):
    """1초 기록의 시각(초) → 그 칸의 lag(초). lag 칸이 없으면 빈 dict."""
    opener = gzip.open if path.endswith('.gz') else open
    with opener(path, 'rb') as f:
        text = f.read().decode('utf-8', 'replace')
    rows = csv.reader(io.StringIO(text))
    head = next(rows, None) or []
    if 'lag' not in head or 'ts' not in head:
        return {}
    li, ti = head.index('lag'), head.index('ts')
    out = {}
    for r in rows:
        if len(r) <= max(li, ti) or not r[li]:
            continue
        try:
            out.setdefault(_sec(r[ti]), float(r[li]))
        except Exception:
            continue
    return out


MISS_VOL_N = 20        # 끊김 뒤 다시 받은 첫 칸에서 '누적 거래량 차이 − 그 칸의 매수+매도'가 이 이상(계약)이면 그동안 체결을 못 받은 것 = 멈춤
                       # (2026-12-28 연구소 — 08:50:31~08:51:24 53초 끊김은 첫 칸 lag 0.77초라 '거래 없음'으로 잡혔으나, 누적 거래량이
                       #  1376 → 1423(+47)인데 그 칸 매수+매도는 2 = 45계약을 못 받음. 로그 08:51:16 '선물 시세가 45초 넘게 안 옴 — 다시 연결'.
                       #  12-14~12-28 끊기지 않은 칸 16만여 개에서 이 차이는 0 이 99.98%, 가장 큰 것 11계약)


def _miss_at(path):
    """1초 기록의 시각(초) → 바로 앞 줄 뒤로 그 칸까지 '누적 거래량 차이 − 그 칸의 매수+매도'(받지 못한 체결량, 계약). 칸이 없으면 빈 dict."""
    opener = gzip.open if path.endswith('.gz') else open
    with opener(path, 'rb') as f:
        text = f.read().decode('utf-8', 'replace')
    rows = csv.reader(io.StringIO(text))
    head = next(rows, None) or []
    if not all(c in head for c in ('ts', 'cumvol', 'buy', 'sell')):
        return {}
    ti, ci, bi, si = (head.index(c) for c in ('ts', 'cumvol', 'buy', 'sell'))
    out, prev = {}, None
    for r in rows:
        try:
            cv = int(float(r[ci]))
            bs = int(float(r[bi])) + int(float(r[si]))
            t = _sec(r[ti])
        except Exception:
            continue
        if prev is not None:
            out.setdefault(t, cv - prev - bs)
        prev = cv
    return out


def _resume_tags(row, secs, thr, lag_at, known=(), miss_at=None):
    """끊김마다 '다시 받은 첫 칸'의 lag 를 붙인다. 알려진 쉼은 건너뛴다. 끊김 수·합계·경고 기준은 바꾸지 않는다.
    2026-12-28: 첫 칸 lag 가 정상이어도 그동안의 체결을 못 받았으면(miss_at — 누적 거래량으로 셈) 멈춤으로 가른다."""
    if not lag_at:
        return
    miss_at = miss_at or {}
    times = sorted(set(secs))
    stall, quiet = [], []
    wins = [(_hm(w0) * 60, _hm(w1) * 60) for w0, w1, _ in (known or ())]
    for a, b, c in _gaps(times, thr):
        if any(_in_win(int(a) % 86400, int(b) % 86400, w0, w1) for w0, w1 in wins):
            continue
        v = lag_at.get(b)
        if v is None:
            continue
        m = miss_at.get(b)
        (stall if v >= STALL_RESUME_S or (m is not None and m >= MISS_VOL_N) else quiet).append((a, b, c, v, m))
    row['gap_stall_n'] = len(stall)
    row['gap_stall_total_s'] = int(sum(x[2] for x in stall))
    row['gap_quiet_n'] = len(quiet)
    row['gap_stalls'] = []
    for a, b, c, v, m in sorted(stall, key=lambda x: -x[2])[:5]:
        s = {'from': _fmt(a), 'to': _fmt(b), 'sec': int(c), 'resume_lag_s': round(v, 2)}
        if m is not None:
            s['miss_vol'] = m
        row['gap_stalls'].append(s)
    for g in row.get('gaps') or []:
        if g.get('known'):
            continue
        try:
            t = _sec(g['to'])
        except Exception:
            continue
        v, m = lag_at.get(t), miss_at.get(t)
        if m is not None and v is not None:
            g['miss_vol'] = m
        if v is not None:
            g['resume_lag_s'] = round(v, 2)
            if v >= STALL_RESUME_S:
                g['kind'] = '멈춤(다시 받은 첫 칸이 밀림)'
            elif m is not None and m >= MISS_VOL_N:
                g['kind'] = '멈춤(그동안 체결 %d계약을 못 받음)' % m
            else:
                g['kind'] = '거래 없음으로 보임(첫 칸 늦음 정상)'


def _short_session(date):
    """개장·마감 시각이 바뀐 날(pkg/holidays_kr.json 의 short_sessions — 수능일·새해 첫 거래일 등)이면 그 줄, 아니면 None.
    2026-12-19 실험 lab/20261219-rt-short-session: 2027-01-04(정규 10:00 · 파생 09:45 · NXT 프리마켓 없음)에
    평소 시각으로 재면 체결·수급·프로그램·돈의 흐름이 모두 '늦게 시작', 테마 강세가 '빠진 눈금 24개'로 잘못 잡힌다."""
    try:
        with open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8') as f:
            rows = json.load(f).get('short_sessions') or []
    except Exception:
        return None
    for r in rows:
        if isinstance(r, dict) and r.get('date') == date and r.get('open'):
            return r
    return None


def _expect(sp, ss):
    """기록의 기대 시작·끝(분). 개장이 바뀐 날에는 기록 종류를 평소 시작 시각으로 가른다(설정 파일은 잠금이라 여기서):
    08:45 시작 = 파생(선물 체결·수급) → 파생 개장(deriv_open, 없으면 정규 개장과 같은 만큼) · 09:00 시작 = 정규(프로그램) → 정규 개장 ·
    그보다 이른 시작 = NXT(돈의 흐름·테마 강세) → 프리마켓이 없는 날(nxt_premarket false) 정규 개장(5분 눈금은 +5분), 아니면 정규 개장과 같은 만큼.
    끝은 15:30~16:00 에 끝나는 기록만 마감이 바뀐 만큼 옮기고, NXT 저녁 기록(20:00)은 그대로 둔다."""
    e0, e1 = _hm(sp['expect'][0]), _hm(sp['expect'][1])
    if not ss:
        return e0, e1, None
    d_open = _hm(ss['open']) - _hm('09:00')
    d_close = _hm(ss.get('close') or '15:30') - _hm('15:30')
    if e0 == _hm('08:45'):
        n0 = _hm(ss['deriv_open']) if ss.get('deriv_open') else e0 + d_open
    elif e0 == _hm('09:00'):
        n0 = _hm(ss['open'])
    elif e0 < _hm('09:00'):
        if ss.get('nxt_premarket') is False:
            n0 = _hm(ss['open']) + (5 if sp.get('kind') == 'slot5' else 0)
        else:
            n0 = e0 + d_open
    else:
        n0 = e0 + d_open
    n1 = e1 + d_close if _hm('15:30') <= e1 <= _hm('16:00') else e1
    note = '%s — 기대 %s~%s 로 봄(평소 %s~%s)' % (ss.get('name') or '개장 시각이 바뀐 날', _fmt(n0 * 60)[:5], _fmt(n1 * 60)[:5],
                                             sp['expect'][0], sp['expect'][1])
    return n0, n1, note


def _gaps(times, thr):
    out = []
    for a, b in zip(times, times[1:]):
        if b - a > thr:
            out.append((a, b, b - a))
    return out


def _series(times, thr, to_text, known=(), tod=None):
    """정렬된 초 단위 시각 목록 → 간격 통계. known: [(시작 'HH:MM', 끝 'HH:MM', 까닭)], tod: 시각 → 하루 안의 초."""
    times = sorted(set(times))
    if len(times) < 2:
        return {'n': len(times)}
    steps = [b - a for a, b in zip(times, times[1:])]
    gaps = _gaps(times, thr)
    tod = tod or (lambda x: int(x) % 86400)
    wins = [(_hm(w0) * 60, _hm(w1) * 60, why) for w0, w1, why in (known or ())]

    def _why(g):
        for w0, w1, why in wins:
            if _in_win(tod(g[0]), tod(g[1]), w0, w1):
                return why
        return None

    tags = [_why(g) for g in gaps]
    other = [g for g, t in zip(gaps, tags) if not t]
    gaps_top = sorted(zip(gaps, tags), key=lambda gt: -gt[0][2])[:5]
    out = {
        'n': len(times), 'first': to_text(times[0]), 'last': to_text(times[-1]),
        'step_median_s': round(statistics.median(steps), 1),
        'gap_over_s': thr, 'gap_n': len(gaps), 'gap_max_s': int(max(steps)),
        'gap_total_s': int(sum(g[2] for g in gaps)),
        'gap_known_n': len(gaps) - len(other),
        'gap_other_n': len(other),
        'gap_other_max_s': int(max([g[2] for g in other] or [0])),
        'gap_other_total_s': int(sum(g[2] for g in other)),
        'gaps': []}
    for (a, b, c), t in gaps_top:
        g = {'from': to_text(a), 'to': to_text(b), 'sec': int(c)}
        if t:
            g['known'] = t
        out['gaps'].append(g)
    return out


def measure(rt_dir, date, cfg):
    feeds_cfg = cfg.get('rt_feeds') or {}
    slack = int(cfg.get('rt_slack_min') or 10)
    out = {'date': date, 'built': stamp(), 'feeds': {},
           'latency': '확인 불가 — 기록에 받은 시각이 없어 체결에서 화면까지의 늦음은 잴 수 없음'}
    night_date = None
    try:
        with open(os.path.join(rt_dir, 'night.date'), encoding='utf-8') as f:
            night_date = f.read().strip() or None
    except Exception:
        pass
    ss = _short_session(date)
    if ss:
        out['short_session'] = {k: ss.get(k) for k in ('date', 'name', 'open', 'close', 'deriv_open', 'nxt_premarket')}
    for key, sp in feeds_cfg.items():
        row = {'label': sp.get('label'), 'used_by': sp.get('used_by'), 'expect': sp.get('expect')}
        x0, x1, ss_note = _expect(sp, ss) if sp.get('kind') != 'datetime' else (None, None, None)
        if ss_note:
            row['expect_today'] = [_fmt(x0 * 60)[:5], _fmt(x1 * 60)[:5]]
            row['session_note'] = ss_note
        path = os.path.join(rt_dir, sp.get('file') or '')
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            row['state'] = '기록 없음'
            out['feeds'][key] = row
            continue
        try:
            kind = sp.get('kind')
            if kind == 'slot5':
                slots = sorted({_hm(t) for t in _read_col(path, 't') if ':' in t})
                e0, e1 = x0, x1
                want = list(range(e0, e1 + 1, 5))
                miss = [m for m in want if m not in set(slots)]
                row.update({'n': len(slots), 'first': _fmt(slots[0] * 60)[:5] if slots else None,
                            'last': _fmt(slots[-1] * 60)[:5] if slots else None,
                            'want': len(want), 'missing_n': len(miss),
                            'missing': [_fmt(m * 60)[:5] for m in miss[:12]],
                            'cover_pct': round(100.0 * (len(want) - len(miss)) / len(want), 1) if want else None})
                first_m, last_m = (slots[0], slots[-1]) if slots else (None, None)
            elif kind == 'datetime':
                ts = []
                for t in _read_col(path, 'ts'):
                    try:
                        ts.append(int(datetime.datetime.strptime(t[:19], '%Y-%m-%d %H:%M:%S').timestamp()))
                    except Exception:
                        continue
                base = min(ts) if ts else 0
                def _tod(x):
                    d = datetime.datetime.fromtimestamp(x)
                    return d.hour * 3600 + d.minute * 60 + d.second
                row.update(_series(ts, int(sp.get('gap_s') or 180),
                                   lambda x: datetime.datetime.fromtimestamp(x).strftime('%m-%d %H:%M:%S'),
                                   KNOWN_PAUSES.get(key, ()), _tod))
                row['session'] = night_date
                first_m = last_m = None
                if ts:                                       # 저녁에 시작해 다음 날 새벽에 끝남: 길이로 본다
                    e0, e1 = _hm(sp['expect'][0]), _hm(sp['expect'][1])
                    want_min = (e1 + 1440 - e0) % 1440
                    got_min = (max(ts) - base) / 60.0
                    row['span_min'] = round(got_min, 1)
                    row['early_end'] = got_min < want_min - slack
            else:
                secs = []
                cols, empty_n = _read_col(path, 'ts', skip_empty=True)
                row['empty_n'] = empty_n                     # 값 없이 시각만 찍힌 줄(받지 못한 동안) — 받은 것으로 세지 않음
                for t in cols:
                    try:
                        secs.append(_sec(t))
                    except Exception:
                        continue
                row.update(_series(secs, int(sp.get('gap_s') or 60), _fmt, KNOWN_PAUSES.get(key, ())))
                lag = _lag(path)
                if lag:
                    row['lag'] = lag
                    try:
                        _resume_tags(row, secs, int(sp.get('gap_s') or 60), _lag_at(path), KNOWN_PAUSES.get(key, ()), _miss_at(path))
                    except Exception:
                        pass
                first_m = min(secs) // 60 if secs else None
                last_m = max(secs) // 60 if secs else None
            if sp.get('kind') != 'datetime' and first_m is not None:
                e0, e1 = x0, x1                              # 개장·마감이 바뀐 날이면 옮긴 기대 시각(rt-short-session)
                if key in EXPIRY_END and _is_quarter_expiry(date):
                    e1 = min(e1, _hm(EXPIRY_END[key]))       # 분기 만기일 끝 시각(rt-known-pause)
                    row['expect_end'] = EXPIRY_END[key] + '(분기 만기일)'
                row['late_start'] = first_m > e0 + slack
                row['early_end'] = last_m < e1 - slack
            flags = []
            if row.get('late_start'):
                flags.append('늦게 시작')
            if row.get('early_end'):
                flags.append('일찍 끝남')
            if row.get('gap_other_n'):
                flags.append('끊김 %d번(가장 긴 것 %d초%s%s)' % (
                    row['gap_other_n'], row.get('gap_other_max_s') or 0,
                    ', 알려진 쉼 %d번 뺌' % row['gap_known_n'] if row.get('gap_known_n') else '',
                    ' — 그 가운데 멈춤 %d번 · 거래 없음으로 보임 %d번' % (row['gap_stall_n'], row['gap_quiet_n'])
                    if 'gap_stall_n' in row else ''))
            elif row.get('gap_n') and 'gap_other_n' not in row:
                flags.append('끊김 %d번(가장 긴 것 %d초)' % (row['gap_n'], row.get('gap_max_s') or 0))
            if row.get('missing_n'):
                flags.append('빠진 눈금 %d개' % row['missing_n'])
            if (row.get('lag') or {}).get('median_s', 0) > LAG_SLOW_S:
                flags.append('늦음(받은 시각 − 체결 시각 가운데 %.2f초)' % row['lag']['median_s'])
            if row.get('empty_n'):
                flags.append('값 없는 줄 %d개(시각만 — 받지 못한 동안, 받은 것으로 안 셈)' % row['empty_n'])
            row['flags'] = flags
            row['state'] = '살펴볼 것 있음' if flags else '이상 없음'
        except Exception as e:
            row['state'] = '읽지 못함'
            row['error'] = str(e)[:160]
        out['feeds'][key] = row
    lags = ['%s: 가운데 %.2f초 · 90%% %.2f초 · 가장 큰 %.2f초(%d칸)' % (v.get('label'), v['lag']['median_s'], v['lag']['p90_s'],
                                                                   v['lag']['max_s'], v['lag']['n'])
            for v in out['feeds'].values() if v.get('lag')]
    if lags:   # 2026-12-15: 받은 시각이 있는 기록만 잰다. 중계·화면 쪽 늦음은 아직 기록이 없다
        out['latency'] = '받은 시각 − 거래소 체결 시각(체결 시각이 1초 단위라 약 0.5초가 단위 탓으로 더해짐) — ' + ' / '.join(lags) + \
                         '. 중계·화면 쪽 늦음은 확인 불가'
    return out

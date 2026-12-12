# -*- coding: utf-8 -*-
"""대시보드 연구소 — 실시간 수집 재기(갈래 2 '빠른 실시간 수집법'의 측정 쪽, 2026-12-07).

장이 끝난 뒤, 그날 쌓인 실시간 기록 파일에서 끊김·늦은 시작·일찍 끝남·기록 간격을 잰다. 수집기를 건드리지 않는다.
  · intraday-flow 가지: 선물 체결 1초(tick)·수급 약 10초(x)·프로그램 매매(prog)·돈의 흐름(money)·야간선물(night)
  · theme-data 가지:    테마 강세 5분 눈금(grp5)
잴 수 없는 것은 추정하지 않고 '확인 불가'로 둔다. 지금 기록에는 '받은 시각'이 따로 없어서
체결에서 화면까지의 늦음(지연)은 확인 불가다 — 수집기가 받은 시각을 함께 남기게 하는 것이 이 갈래의 첫 과제다.
"""
import csv
import datetime
import gzip
import io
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


def _read_col(path, col):
    opener = gzip.open if path.endswith('.gz') else open
    with opener(path, 'rb') as f:
        text = f.read().decode('utf-8', 'replace')
    rows = csv.reader(io.StringIO(text))
    head = next(rows, None)
    if not head:
        return []
    idx = head.index(col) if col in head else 0
    return [r[idx] for r in rows if len(r) > idx and r[idx]]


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
    for key, sp in feeds_cfg.items():
        row = {'label': sp.get('label'), 'used_by': sp.get('used_by'), 'expect': sp.get('expect')}
        path = os.path.join(rt_dir, sp.get('file') or '')
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            row['state'] = '기록 없음'
            out['feeds'][key] = row
            continue
        try:
            kind = sp.get('kind')
            if kind == 'slot5':
                slots = sorted({_hm(t) for t in _read_col(path, 't') if ':' in t})
                e0, e1 = _hm(sp['expect'][0]), _hm(sp['expect'][1])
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
                for t in _read_col(path, 'ts'):
                    try:
                        secs.append(_sec(t))
                    except Exception:
                        continue
                row.update(_series(secs, int(sp.get('gap_s') or 60), _fmt, KNOWN_PAUSES.get(key, ())))
                first_m = min(secs) // 60 if secs else None
                last_m = max(secs) // 60 if secs else None
            if sp.get('kind') != 'datetime' and first_m is not None:
                e0, e1 = _hm(sp['expect'][0]), _hm(sp['expect'][1])
                if key in EXPIRY_END and _is_quarter_expiry(date):
                    e1 = min(e1, _hm(EXPIRY_END[key]))
                    row['expect_end'] = EXPIRY_END[key] + '(분기 만기일)'
                row['late_start'] = first_m > e0 + slack
                row['early_end'] = last_m < e1 - slack
            flags = []
            if row.get('late_start'):
                flags.append('늦게 시작')
            if row.get('early_end'):
                flags.append('일찍 끝남')
            if row.get('gap_other_n'):
                flags.append('끊김 %d번(가장 긴 것 %d초%s)' % (
                    row['gap_other_n'], row.get('gap_other_max_s') or 0,
                    ', 알려진 쉼 %d번 뺌' % row['gap_known_n'] if row.get('gap_known_n') else ''))
            elif row.get('gap_n') and 'gap_other_n' not in row:
                flags.append('끊김 %d번(가장 긴 것 %d초)' % (row['gap_n'], row.get('gap_max_s') or 0))
            if row.get('missing_n'):
                flags.append('빠진 눈금 %d개' % row['missing_n'])
            row['flags'] = flags
            row['state'] = '살펴볼 것 있음' if flags else '이상 없음'
        except Exception as e:
            row['state'] = '읽지 못함'
            row['error'] = str(e)[:160]
        out['feeds'][key] = row
    return out

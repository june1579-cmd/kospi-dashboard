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
import os
import statistics

from common import stamp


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


def _gaps(times, thr):
    out = []
    for a, b in zip(times, times[1:]):
        if b - a > thr:
            out.append((a, b, b - a))
    return out


def _series(times, thr, to_text):
    """정렬된 초 단위 시각 목록 → 간격 통계."""
    times = sorted(set(times))
    if len(times) < 2:
        return {'n': len(times)}
    steps = [b - a for a, b in zip(times, times[1:])]
    gaps = _gaps(times, thr)
    gaps_top = sorted(gaps, key=lambda g: -g[2])[:5]
    return {
        'n': len(times), 'first': to_text(times[0]), 'last': to_text(times[-1]),
        'step_median_s': round(statistics.median(steps), 1),
        'gap_over_s': thr, 'gap_n': len(gaps), 'gap_max_s': int(max(steps)),
        'gap_total_s': int(sum(g[2] for g in gaps)),
        'gaps': [{'from': to_text(a), 'to': to_text(b), 'sec': int(c)} for a, b, c in gaps_top]}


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
                row.update(_series(ts, int(sp.get('gap_s') or 180),
                                   lambda x: datetime.datetime.fromtimestamp(x).strftime('%m-%d %H:%M:%S')))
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
                row.update(_series(secs, int(sp.get('gap_s') or 60), _fmt))
                lag = _lag(path)
                if lag:
                    row['lag'] = lag
                first_m = min(secs) // 60 if secs else None
                last_m = max(secs) // 60 if secs else None
            if sp.get('kind') != 'datetime' and first_m is not None:
                e0, e1 = _hm(sp['expect'][0]), _hm(sp['expect'][1])
                row['late_start'] = first_m > e0 + slack
                row['early_end'] = last_m < e1 - slack
            flags = []
            if row.get('late_start'):
                flags.append('늦게 시작')
            if row.get('early_end'):
                flags.append('일찍 끝남')
            if row.get('gap_n'):
                flags.append('끊김 %d번(가장 긴 것 %d초)' % (row['gap_n'], row.get('gap_max_s') or 0))
            if row.get('missing_n'):
                flags.append('빠진 눈금 %d개' % row['missing_n'])
            if (row.get('lag') or {}).get('median_s', 0) > LAG_SLOW_S:
                flags.append('늦음(받은 시각 − 체결 시각 가운데 %.2f초)' % row['lag']['median_s'])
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

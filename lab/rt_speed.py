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
                cols, empty_n = _read_col(path, 'ts', skip_empty=True)
                row['empty_n'] = empty_n                     # 값 없이 시각만 찍힌 줄(받지 못한 동안) — 받은 것으로 세지 않음
                for t in cols:
                    try:
                        secs.append(_sec(t))
                    except Exception:
                        continue
                row.update(_series(secs, int(sp.get('gap_s') or 60), _fmt))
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
            if row.get('empty_n'):
                flags.append('값 없는 줄 %d개(시각만 — 받지 못한 동안, 받은 것으로 안 셈)' % row['empty_n'])
            row['flags'] = flags
            row['state'] = '살펴볼 것 있음' if flags else '이상 없음'
        except Exception as e:
            row['state'] = '읽지 못함'
            row['error'] = str(e)[:160]
        out['feeds'][key] = row
    return out

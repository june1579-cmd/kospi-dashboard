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
import json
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


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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
                first_m = min(secs) // 60 if secs else None
                last_m = max(secs) // 60 if secs else None
            if sp.get('kind') != 'datetime' and first_m is not None:
                e0, e1 = x0, x1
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
            row['flags'] = flags
            row['state'] = '살펴볼 것 있음' if flags else '이상 없음'
        except Exception as e:
            row['state'] = '읽지 못함'
            row['error'] = str(e)[:160]
        out['feeds'][key] = row
    return out

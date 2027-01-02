# -*- coding: utf-8 -*-
"""대시보드 연구소 — 자기 성적표(2026-12-10 사용자 결정). 연구소가 정말 쓸모 있는지 잰다.

잠금 파일이다(lab/config.json 의 locks). 연구소 총괄과 실험 가지는 자기를 재는 이 식을 고치지 못한다 — 바꾸는 것은 사용자만.

재는 것(2026-12-10 사용자 답: 넷 다 · 앞뒤 10거래일 고정 비교 · 연구소 웹판 맨 위 + 일요일 카톡 한 줄 + 총괄 웹판 · 12/07 부터 소급)
  1 넘긴 일의 처리    연구소가 다른 조직에 넘긴 일 — lab-data 의 handoffs.json(총괄이 넘길 때마다 적음)과, 대기열에서 연구소 것으로
                      보이는 항목(넘긴 이가 '대시보드 연구소' 또는 검증단 J-…-L 번호)을 합친다. 처리 상태는 대기열의 실제 상태에서 읽는다.
                      끝 · 처리 중 · 대기 · 승인 대기 · 보류 · 실패·거절, 넘긴 날부터 끝난 날까지 며칠, 끝나지 않은 채 7일 넘게 그대로인 것(묻힘)
                      보류 = 사용자가 멈춰 둔 것(대기열 on_hold) — 묻힘으로 세지 않는다(2026-12-24 사용자 승인 U-1224-10)
  2 고친 뒤 성적 전후 끝난 일 가운데 잴 칸이 정해진 것만. 앞 = 고친 날까지 10거래일, 뒤 = 고친 다음 거래일부터 10거래일(고정).
                      건수가 적어도 숫자를 낸다(사용자 선택). 숫자 옆에 늘 건수와 날 수를 둔다. 뒤 10거래일이 다 차기 전에는 '재는 중'.
                      검증단이 시험해 기준을 넘지 못한 것은 고친 것이 없으므로 '시험해 탈락'으로 따로 센다(2026-12-24 사용자 승인 U-1224-10)
                      잴 칸: cell = 공통 성적표의 판·구분·적중 칸(높을수록 좋음, 확률 점수도 함께) · rt = 실시간 수집 재기의 한 지표(낮을수록 좋음)
  3 실험의 판정·반영  실험 등록부(registry.json) — 통과·보류 · 탈락 · 승인 필요 · 반영 · 되돌림(설치 시험은 뺌)
  4 찾은 문제 종류    수집 · 채점 기록 · 일정 · 모형 · 설정 — 넘긴 일과 실험을 함께 센다
표준 라이브러리만. 키·로그인·한국투자 호출 없음. 저장소와 lab-data 에 이미 있는 자료만 읽는다.
"""
import datetime
import os
import re

from common import jload, num, pct, stamp

WIN = 10                 # 앞뒤 10거래일(고정)
BURY_DAYS = 7            # 끝나지 않은 채 이보다 오래 그대로면 '묻힘'
SAME_RATE = 1.0          # 적중 차이가 이 %p 안이면 '같음'
SAME_REL = 0.05          # 수집 지표 차이가 앞 값의 5% 안이면 '같음'
KINDS = ['수집', '채점 기록', '일정', '모형', '설정']
STATES = ['끝', '처리 중', '대기', '승인 대기', '보류', '실패·거절']
COLLECTORS = ('reach/rt.py', 'reach/flow.py', 'money/rt.py', 'theme/rt.py', 'verdict/night_rt.py')
OPS_STATE = {'done': '끝', 'failed': '실패·거절', 'rejected': '실패·거절', 'withdrawn': '실패·거절',
             'needs_approval': '승인 대기', 'on_hold': '보류', 'approved': '처리 중', 'open': '처리 중', 'in_progress': '처리 중'}
JUDGE_STATE = {'ready': '대기', 'waiting': '처리 중', 'needs_data': '처리 중', 'shadow': '처리 중',
               'tested_fail': '끝', 'tested_pass': '끝', 'passed': '끝', 'adopted': '끝', 'done': '끝'}
EXP_STATE = {'held': '통과·보류', 'fail': '탈락', 'needs_approval': '승인 필요', 'promoted': '반영', 'rolled_back': '되돌림'}
RULE = ('앞 = 고친 날까지 10거래일, 뒤 = 고친 다음 거래일부터 10거래일(고정 — 건수가 적어도 숫자를 냄, 뒤 10거래일이 다 차기 전에는 재는 중). '
        '같음 = 적중 차이 1%p 안 · 수집 지표 차이 5% 안. 시험해 탈락 = 검증단이 시험해 기준을 넘지 못해 반영하지 않은 것(고친 것이 없어 전후를 재지 않음). '
        '묻힘 = 끝나지 않은 채 7일 넘게 그대로(사용자가 멈춰 둔 보류는 빼고 셈). 이 식은 잠겨 있어 연구소가 고치지 못합니다.')


def _d(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _queues(root):
    """대기열 번호 → (받는 곳, 항목, 상태)."""
    out = {}
    q = jload(os.path.join(root, 'ops', 'upgrade_queue.json'), {}) or {}
    for it in q.get('items') or []:
        out[str(it.get('id'))] = ('운영 대기열', it, OPS_STATE.get(it.get('status'), it.get('status') or '모름'))
    jq = jload(os.path.join(root, 'judge', 'queue.json'), {}) or {}
    for it in (jq if isinstance(jq, list) else (jq.get('items') or [])):
        out[str(it.get('id'))] = ('예측 검증단', it, JUDGE_STATE.get(it.get('status'), it.get('status') or '모름'))
    return out


def _is_lab(hid, it):
    return '대시보드 연구소' in str(it.get('by') or '') or bool(re.match(r'^J-\d{4}-L\d+$', hid))


def handoffs(root, prev, today):
    logged = ((jload(os.path.join(prev, 'handoffs.json'), {}) or {}).get('items') or []) if prev else []
    Q = _queues(root)
    auto = [{'id': k, '_auto': True} for k in sorted(Q) if _is_lab(k, Q[k][1])]
    rows, seen = [], set()
    for h in list(logged) + auto:
        hid = str(h.get('id') or '')
        if not hid or hid in seen:
            continue
        seen.add(hid)
        where, it, st = Q.get(hid, (h.get('to') or '모름', {}, h.get('state') or '모름'))
        date = _d(h.get('date') or it.get('created'))
        done = _d(h.get('done') or it.get('done') or it.get('updated') or it.get('tested')) if st == '끝' else None
        fixed = (_d(h.get('fixed')) or done) if st == '끝' else None
        rows.append({
            'id': hid, 'to': where, 'date': date.isoformat() if date else None, 'state': st,
            'status': it.get('status') or h.get('status'), 'kind': h.get('kind') if h.get('kind') in KINDS else '미분류',
            'board': h.get('board'), 'title': str(h.get('title') or it.get('title') or '')[:160], 'auto': bool(h.get('_auto')),
            'done': done.isoformat() if done else None, 'days': (done - date).days if (done and date) else None,
            'open_days': (today - date).days if (date and st not in ('끝', '실패·거절')) else None,
            'fixed': fixed.isoformat() if fixed else None,
            'measure': h.get('measure') or {'type': 'none', 'why': '잴 칸이 정해지지 않음'}, 'note': h.get('note')})
    return rows


def _closed(root):
    """쉬는 날 표(pkg/holidays_kr.json). 못 읽으면 None — 그때는 표 없이 전처럼 셈."""
    h = (jload(os.path.join(root, 'pkg', 'holidays_kr.json'), {}) or {}).get('holidays')
    return set(h) if h else None


def _calendar(recs, market, rt_hist, upto, closed=None):
    """거래일 = 시장 움직임·수집 재기·네 판의 기록에 나온 날을 합친 것(오늘까지).
    closed(쉬는 날 표)가 있으면 주말과 휴장일은 뺀다(2027-01-02 사용자 승인 U-0101-7 ①) — 휴장일에도 직전 밤 야간선물 수집 줄과
    미국 판의 날짜가 있어 거래일로 세었고, '뒤 10거래일'이 실제 7거래일 만에 닫힌 판정이 둘 있었다."""
    ds = set(k for k in (market or {}) if k)
    for x in rt_hist or []:
        if any('n' in (f or {}) for f in (x.get('feeds') or {}).values()):
            ds.add(x.get('date'))
    for r in recs or []:
        if r.get('board') in ('reach', 'verdict', 'fo', 'paper') and r.get('date'):
            ds.add(r['date'])
    ds = sorted(d for d in ds if d and d <= upto)
    return ds if not closed else [d for d in ds if d not in closed and _d(d) and _d(d).weekday() < 5]


def _cell(recs, m, days):
    ck = m.get('check') or '방향'
    sel = [r for r in recs if r.get('board') == m.get('board') and r.get('sub') == m.get('sub') and r.get('date') in days]
    have = [r for r in sel if ck in (r.get('checks') or {})]
    ok = sum(1 for r in have if r['checks'][ck])
    br = [num(r.get('brier')) for r in sel if num(r.get('brier')) is not None]
    return {'days': len(days), 'n': len(have), 'ok': ok, 'rate': pct(ok, len(have)),
            'brier': round(sum(br) / len(br), 4) if br else None, 'brier_n': len(br)}


def _rt(rt_hist, m, days):
    vals = []
    for x in rt_hist or []:
        f = (x.get('feeds') or {}).get(m.get('feed')) or {}
        v = num(f.get(m.get('metric')))
        if x.get('date') in days and 'n' in f and v is not None:
            vals.append(v)
    return {'days': len(days), 'n': len(vals), 'avg': round(sum(vals) / len(vals), 1) if vals else None}


def effect(row, recs, rt_hist, cal):
    m = row.get('measure') or {}
    t = m.get('type')
    if t not in ('cell', 'rt'):
        return {'state': '잴 칸 없음', 'why': m.get('why') or '잴 칸이 정해지지 않음'}
    if row['state'] == '끝' and row.get('status') == 'tested_fail':
        return {'state': '시험해 탈락', 'why': '검증단이 시험해 기준을 넘지 못해 반영하지 않음 — 고친 것이 없어 전후를 재지 않습니다'}
    if row['state'] != '끝' or not row.get('fixed'):
        return {'state': '아직 안 고침', 'why': '넘긴 일이 끝나면 고친 날부터 잽니다'}
    F = row['fixed']
    before = [d for d in cal if d <= F][-WIN:]
    after = [d for d in cal if d > F][:WIN]
    if t == 'cell':
        b, a = _cell(recs, m, set(before)), _cell(recs, m, set(after))
        diff = None if (a['rate'] is None or b['rate'] is None) else round(a['rate'] - b['rate'], 1)
        sign = None if diff is None else (1 if diff >= SAME_RATE else (-1 if diff <= -SAME_RATE else 0))
        label = '%s · %s · %s 적중' % (m.get('label_board') or m.get('board'), m.get('sub'), m.get('check') or '방향')
    else:
        b, a = _rt(rt_hist, m, set(before)), _rt(rt_hist, m, set(after))
        diff = None if (a['avg'] is None or b['avg'] is None) else round(a['avg'] - b['avg'], 1)
        if diff is None:
            sign = None
        elif diff == 0 or (b['avg'] and abs(diff) <= SAME_REL * abs(b['avg'])):
            sign = 0
        else:
            sign = 1 if diff < 0 else -1
        label = m.get('label') or '%s · %s' % (m.get('feed'), m.get('metric'))
    word = {1: '나아짐', -1: '나빠짐', 0: '같음', None: '비교할 값 없음'}[sign]
    return {'state': word if len(after) >= WIN else '재는 중', 'sofar': word if after else None, 'type': t, 'label': label,
            'before': b, 'after': a, 'diff': diff, 'from': before[0] if before else None, 'to': after[-1] if after else None,
            'fixed': F, 'after_days': len(after)}


def merged_ids(root):
    """main 에 실제로 들어간 실험(2026-12-22 사용자 승인 U-1220-12 ①). 등록부의 판정 칸은 시험 문이 쓰는 것이라 사용자 승인·운영 반영으로
    main 에 들어가도 'held' 로 남는다 → 반영한 쪽(승인 대화·수리 에이전트)이 ops/lab_merged.json 에 {id, sha, date, by} 를 적고 여기서 읽는다.
    연구소는 ops/ 를 쓰지 않으므로 자기 점수를 스스로 올리지 못한다. 파일이 없거나 깨졌으면 아무것도 반영으로 세지 않는다."""
    try:
        d = jload(os.path.join(root, 'ops', 'lab_merged.json'), None) or {}
        return {str(m.get('id')) for m in (d.get('merged') or []) if m.get('id') and m.get('sha')}
    except Exception:
        return set()


def experiments(registry, merged=()):
    """실험 가지 하나 = 한 줄. 등록부에는 가지 하나가 두 줄(시험 문 판정 · 전후 시험)로 적히므로 같은 이름은 마지막 줄 하나로 센다(2027-01-02 사용자 승인 U-0101-7 ②)."""
    rows = {}
    for i, x in enumerate((registry or {}).get('experiments') or []):
        xid = str(x.get('id') or '')
        if 'gate-test' in xid:                              # 시험 문 설치 시험은 연구 실험이 아님
            continue
        fs = [str(f) for f in (x.get('files') or [])]
        if x.get('kind') in KINDS:
            kind = x['kind']
        elif any(f in COLLECTORS for f in fs):
            kind = '수집'
        elif any(f.startswith('lab/') for f in fs):
            kind = '채점 기록'
        else:
            kind = '모형'
        state = EXP_STATE.get(x.get('verdict'), x.get('verdict') or '모름')
        if xid in merged and x.get('verdict') in ('held', 'needs_approval'):
            state = '반영'                                   # 시험 문 판정은 그대로 두고(verdict), 실제 반영만 셈
        rows.pop(xid or i, None)
        rows[xid or i] = {'id': xid, 'at': x.get('at'), 'verdict': x.get('verdict'), 'state': state, 'kind': kind, 'files': fs}
    return list(rows.values())


def _join(cnt, keys):
    parts = ['%s %d' % (k, cnt.get(k, 0)) for k in keys if cnt.get(k)]
    return '·'.join(parts) if parts else '없음'


def compute(root, prev, recs, market, rt_hist, registry, date):
    today = _d(date) or datetime.date.today()
    cal = _calendar(recs, market, rt_hist, date, _closed(root))
    ho = handoffs(root, prev, today)
    for r in ho:
        r['effect'] = effect(r, recs, rt_hist, cal)
    ex = experiments(registry, merged_ids(root))
    st = {}
    for r in ho:
        st[r['state']] = st.get(r['state'], 0) + 1
    dd = [r['days'] for r in ho if r.get('days') is not None]
    avg = round(sum(dd) / len(dd), 1) if dd else None
    buried = [{'id': r['id'], 'to': r['to'], 'title': r['title'], 'open_days': r['open_days']}
              for r in ho if r['state'] != '보류' and (r.get('open_days') or 0) > BURY_DAYS]
    xs = {}
    for x in ex:
        xs[x['state']] = xs.get(x['state'], 0) + 1
    meas = [r for r in ho if r['effect']['state'] != '잴 칸 없음']
    ef = {}
    for r in meas:
        ef[r['effect']['state']] = ef.get(r['effect']['state'], 0) + 1
    kinds = {k: {'handoffs': 0, 'experiments': 0} for k in KINDS}
    for r in ho:
        kinds.setdefault(r['kind'], {'handoffs': 0, 'experiments': 0})['handoffs'] += 1
    for x in ex:
        kinds.setdefault(x['kind'], {'handoffs': 0, 'experiments': 0})['experiments'] += 1
    judged = sum(ef.get(k, 0) for k in ('나아짐', '나빠짐', '같음'))
    line = '넘긴 일 %d건(%s · 끝날 때까지 평균 %s일 · 묻힘 %d) · 실험 %d건(%s) · 고친 뒤 전후 %d건(%s)' % (
        len(ho), _join(st, STATES), '—' if avg is None else avg, len(buried),
        len(ex), _join(xs, ['통과·보류', '승인 필요', '반영', '되돌림', '탈락']),
        len(meas), _join(ef, ['나아짐', '나빠짐', '같음', '재는 중', '아직 안 고침', '시험해 탈락', '비교할 값 없음']))
    short = '넘긴 일 %d(끝 %d·묻힘 %d) · 실험 %d(반영 %d) · 고친 뒤 나아짐 %d/잰 것 %d' % (
        len(ho), st.get('끝', 0), len(buried), len(ex), xs.get('반영', 0), ef.get('나아짐', 0), judged)
    return {'built': stamp(), 'date': date, 'rule': RULE, 'line': line, 'short': short,
            'handoffs': {'n': len(ho), 'states': st, 'avg_days': avg, 'days_n': len(dd), 'buried': buried, 'rows': ho},
            'effects': {'n': len(meas), 'states': ef, 'judged': judged},
            'experiments': {'n': len(ex), 'states': xs, 'rows': ex},
            'kinds': kinds, 'calendar': {'n': len(cal), 'first': cal[0] if cal else None, 'last': cal[-1] if cal else None}}

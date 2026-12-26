# -*- coding: utf-8 -*-
"""대시보드 연구소 — 매일 계산(2026-12-07 사용자 요청 "모든 대시보드를 자동으로 연구하고 진화").
GitHub Actions(lab-ledger)에서만 돈다. Claude 를 쓰지 않는다. 숫자를 모으고 가르기만 하고, 판단은 연구소 총괄(LAB_AGENT.md)이 한다.

하는 일
  1 공통 장부   : 네 판의 '낸 값과 실제'를 같은 꼴로 읽어 쌓는다(lab/boards.py) — 한 번 읽은 기록은 지우지 않는다
  2 공통 성적표 : 판·구분별 건수와 적중(방향·범위·수익), 확률 점수. 숫자 옆에 늘 건수를 둔다
  3 실패 원인 장부(갈래 6) : 틀린 건마다 원인 후보를 규칙으로 갈라 붙인다(큰 변동일·확신이 높았는데 틀림·범위를 크게 벗어남·
                  같은 쪽으로 계속 틀림·늦게 나온 기록). 사람이 읽고 쓴 원인(연구소 총괄의 메모)은 따로 두고 덮어쓰지 않는다
  4 수집 재기(갈래 2) : 그날 실시간 기록의 끊김·늦은 시작·일찍 끝남(lab/rt_speed.py)
  5 진단       : 약한 곳과 연구 과제 후보를 여섯 갈래로 나눠 적는다
  6 자기 성적표 : 연구소가 쓸모 있는지 — 넘긴 일의 처리·고친 뒤 10거래일 전후·실험 판정·찾은 문제 종류(lab/selfscore.py — 잠금, 2026-12-10)
  (2026-12-26 2단계: 이 파일 등 연구소 계산 코드를 고친 실험 가지는 전후 시험을 통과하면 스스로 반영되고, 탈이 나면 되돌려진다 — lab/promote.py)

  python3 lab/run.py --prev _ld --rt _rt --out _out --web docs/research/data/lab.json [--date 2026-12-07]
  python3 lab/run.py --dry          (시험 문이 쓰는 시운전 — 아무 데도 쓰지 않는다)
"""
import argparse
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import boards                                              # noqa: E402
import rt_speed                                            # noqa: E402
import selfscore                                           # noqa: E402
from common import ROOT, config, jload, jsave, pct, stamp, today   # noqa: E402

ORDER = ['reach', 'verdict', 'fo', 'paper', 'lead', 'stockpat', 'vp', 'money', 'ai', 'samsung']   # money·ai 2026-12-14 편입(U-1211-12) · samsung 2026-12-27(U-1224-22 — later_boards 에 둔 채 판이 매긴 등급만 읽음)
TRACKS = ['일정과 방식', '빠른 실시간 수집', '문제점 해결', '틀린 결과 개선', '더 필요한 자료', '실패 원인 분석']


def is_miss(r):
    return any(v is False for v in (r.get('checks') or {}).values())


def later_label(cfg):
    """아직 정식 대상이 아니지만(later_boards) 판이 매긴 등급을 읽는 판"""
    return {b.get('id'): b for b in cfg.get('later_boards') or []}


def scorecard(recs, cfg):
    groups = {}
    for r in recs:
        groups.setdefault((r['board'], r['sub']), []).append(r)
    rows = []
    for (board, sub), rs in groups.items():
        rs.sort(key=lambda x: (x.get('date') or '', x['id']))
        row = {'board': board, 'label': ((cfg.get('boards') or {}).get(board) or later_label(cfg).get(board) or {}).get('label') or board,
               'sub': sub, 'n': len(rs), 'n_live': sum(1 for x in rs if x.get('live')),
               'first': rs[0].get('date'), 'last': rs[-1].get('date'), 'checks': {}}
        names = []
        for x in rs:
            for k in (x.get('checks') or {}):
                if k not in names:
                    names.append(k)
        for k in names:
            have = [x for x in rs if k in (x.get('checks') or {})]
            ok = sum(1 for x in have if x['checks'][k])
            row['checks'][k] = {'n': len(have), 'ok': ok, 'rate': pct(ok, len(have))}
        br = [x['brier'] for x in rs if x.get('brier') is not None]
        row['brier'] = round(sum(br) / len(br), 4) if br else None
        row['brier_n'] = len(br)
        row['miss_n'] = sum(1 for x in rs if is_miss(x))
        last5 = rs[-5:]
        row['recent'] = {'n': len(last5), 'miss': sum(1 for x in last5 if is_miss(x))}
        ag = rs[-1].get('agg') if len(rs) == 1 else None
        if ag:                                              # 판이 스스로 낸 묶음 성적(태양·그림자·종목 패턴·매물대) — 그대로 옮긴다
            n = ag.get('n') or 0
            rate = ag.get('rate')
            row['n'], row['n_live'] = n, (n if ag.get('live') else 0)     # 종목 패턴 확정 장부·실시간 추정은 실제로 낸 기록
            row['checks'] = ({ag['check']: {'n': n, 'ok': int(round((rate or 0) * n / 100.0)), 'rate': rate}}
                             if ag.get('check') else {})   # 매물대 묶음 줄은 적중 칸 없이 시험한 이론 수·등급 수만(2026-12-10)
            row['recent'] = {'n': 0, 'miss': 0}
            row['grade'] = ag.get('grade')
            if ag.get('counts') is not None:
                row['counts'] = ag['counts']
            if ag.get('note'):                              # 판마다 다른 설명(종목 패턴 — 2026-12-09 편입)
                row['note'] = ag['note']
            elif ag.get('mean') is not None:
                row['note'] = '[%s] 거래당 순수익 %+.3f%% · 같은 날 무조건 진입 대비 %+.3f%% · 뒤 구간 %s일' % (
                    ag.get('grade'), ag['mean'], ag.get('excess') or 0.0, ag.get('days'))
        if board == 'paper':
            nets = [x['miss'] for x in rs if x.get('miss') is not None]
            row['net_sum'] = round(sum(nets), 2) if nets else None     # 거래별 순수익률의 단순 합계
        rows.append(row)
    nat = lambda t: re.sub(r'\d+', lambda m: m.group().zfill(4), t or '')    # 숫자는 크기 순(1·5·20·60거래일)
    rows.sort(key=lambda x: (ORDER.index(x['board']) if x['board'] in ORDER else 99, nat(x['sub'])))
    return rows


def streak_ids(recs):
    """같은 판·구분·항목에서 범위를 같은 쪽으로 세 번 넘게 잇달아 벗어난 기록의 id."""
    groups, out = {}, set()
    for r in recs:
        m = r.get('miss')
        band = [k for k, v in (r.get('checks') or {}).items() if '범위' in k and v is False]
        if r['board'] == 'paper' or not band or not m:
            continue
        groups.setdefault((r['board'], r['sub'], r['item']), []).append(r)
    for rs in groups.values():
        rs.sort(key=lambda x: x.get('date') or '')
        run = []
        for r in rs:
            if run and (r['miss'] > 0) == (run[-1]['miss'] > 0):
                run.append(r)
            else:
                run = [r]
            if len(run) >= 3:
                out.update(x['id'] for x in run)
    return out


def failures(recs, market, notes):
    streak = streak_ids(recs)
    out = []
    for r in recs:
        if not is_miss(r):
            continue
        failed = [k for k, v in r['checks'].items() if v is False]
        tags, kinds = [], set()
        mk = market.get(r.get('date')) or {}
        hi, lo, close = mk.get('hi'), mk.get('lo'), mk.get('close')
        if close is not None and hi is not None and lo is not None and (abs(close) >= 3.0 or (hi - lo) >= 5.0):
            tags.append('큰 변동일(종가 ±3% 이상 또는 하루 폭 5% 이상)')
            kinds.add('사건')
        p = r.get('p')
        if '방향' in failed and p is not None:
            if abs(p - 50.0) >= 15.0:
                tags.append('확신이 높았는데 틀림(상승 확률 %.0f%%)' % p)
                kinds.add('모형')
            elif abs(p - 50.0) < 5.0:
                tags.append('동전 던지기에 가까운 예측(상승 확률 %.0f%%) — 쓸 정보가 거의 없었음' % p)
                kinds.add('자료')
        m = r.get('miss')
        if any('범위' in k for k in failed) and m is not None:
            tags.append('범위를 크게 벗어남(%.2f%%p)' % abs(m) if abs(m) >= 1.0 else '범위를 조금 벗어남(%.2f%%p)' % abs(m))
            kinds.add('모형')
        if r['id'] in streak:
            tags.append('같은 쪽으로 세 번 넘게 잇달아 틀림(치우침)')
            kinds.add('모형')
        ag = r.get('agg')
        if ag:                                              # 신호 묶음이 통과 기준에 못 미친 까닭을 숫자로 가른다
            tags = []
            g, m, ex = ag.get('gross'), ag.get('mean'), ag.get('excess')
            if g is not None and m is not None and g > 0 > m:
                tags.append('비용에 먹힘(비용 전 %+.3f%% → 비용 뒤 %+.3f%%)' % (g, m)); kinds.add('모형')
            elif g is not None and g <= 0:
                tags.append('방향부터 맞지 않음(비용 전에도 %+.3f%%)' % g); kinds.add('모형')
            if ex is not None:
                tags.append('같은 날 아무 때나 들어간 것보다 %s(%+.3f%%p)' % ('나음' if ex > 0 else '못함', ex))
            if ag.get('test_clean') is False:
                tags.append('뒤 구간을 이미 본 적이 있음 — 새 날짜가 쌓여야 깨끗한 시험이 됨'); kinds.add('자료')
            if ag.get('why'):                               # 판이 잠금 규칙으로 적은 미달 까닭(종목 패턴)
                tags.append('판이 적은 미달 까닭: %s' % ag['why']); kinds.add('모형')
        if r.get('late'):
            tags.append('늦게 나온 기록')
            kinds.add('일정')
        if not r.get('live') and not r.get('agg'):
            tags.append('다시 계산한 기록(실제로 낸 값이 아님)')
        if not tags:
            tags.append('규칙으로 가른 원인 없음 — 총괄이 직접 살필 것')
        e = {k: r.get(k) for k in ('id', 'board', 'sub', 'item', 'date', 'made', 'live', 'pred', 'actual', 'miss', 'p')}
        e.update({'failed': failed, 'tags': tags, 'kinds': sorted(kinds)})
        if r['id'] in notes:
            e['note'] = notes[r['id']]
        out.append(e)
    out.sort(key=lambda x: (x.get('date') or '', x['id']), reverse=True)
    return out


def page_label(docs, name, page):
    """판 이름: 웹판 바로가기 줄(webnav.js)에 적힌 이름 → 없으면 그 페이지의 제목 → 없으면 폴더 이름."""
    import re
    try:
        nav = open(os.path.join(docs, 'webnav.js'), encoding='utf-8').read()
        m = re.search(r"\['%s/',\s*'([^']+)'\]" % re.escape(name), nav)
        if m:
            return m.group(1).strip()
    except Exception:
        pass
    try:
        head = open(page, encoding='utf-8', errors='replace').read(4000)
        m = re.search(r'<title>([^<]+)</title>', head)
        if m:
            return m.group(1).split(' — ')[0].strip()[:40]
    except Exception:
        pass
    return name


def new_pages(cfg, root=None):
    """웹판 폴더 가운데 연구소 설정(pages)에 없는 것 — 새로 생긴 판."""
    known = cfg.get('pages') or {}
    docs = os.path.join(root or ROOT, 'docs')
    out = []
    try:
        for name in sorted(os.listdir(docs)):
            page = os.path.join(docs, name, 'index.html')
            if name not in known and os.path.isfile(page):
                out.append({'id': name, 'label': page_label(docs, name, page)})
    except Exception:
        pass
    return out


def diagnose(score, fails, rt_today, cfg, errors):
    tasks, few = [], 0
    route = lambda b: ((cfg.get('boards') or {}).get(b) or {}).get('route') or '연구소'
    for row in score:
        tag = '%s · %s' % (row['label'], row['sub'])
        for name, c in row['checks'].items():
            n, rate = c['n'], c['rate']
            if n < 5:
                few += 1
                continue
            if '범위' in name and rate <= 60.0:
                tasks.append({'track': '틀린 결과 개선', 'board': row['board'], 'weight': (80.0 - rate) * min(n, 20) / 20.0,
                              'title': '%s — %s 적중 %s%%(%d건), 목표 80%%보다 낮음: 범위가 좁거나 한쪽으로 치우침' % (tag, name, rate, n),
                              'n': n, 'route': route(row['board'])})
            elif '범위' in name and rate >= 95.0 and n >= 10:
                tasks.append({'track': '틀린 결과 개선', 'board': row['board'], 'weight': 5.0,
                              'title': '%s — %s 적중 %s%%(%d건): 범위가 필요 이상으로 넓을 수 있음' % (tag, name, rate, n),
                              'n': n, 'route': route(row['board'])})
            elif name == '방향' and n >= 10 and rate < 50.0:
                tasks.append({'track': '실패 원인 분석', 'board': row['board'], 'weight': (50.0 - rate) * min(n, 30) / 30.0 + 5,
                              'title': '%s — 방향 적중 %s%%(%d건), 절반에 못 미침: 기준선보다 나은지부터 확인' % (tag, rate, n),
                              'n': n, 'route': route(row['board'])})
            elif name == '수익' and n >= 10 and rate < 45.0:
                tasks.append({'track': '틀린 결과 개선', 'board': row['board'], 'weight': (45.0 - rate) / 2.0,
                              'title': '%s — 이긴 거래 %s%%(%d건)' % (tag, rate, n), 'n': n, 'route': route(row['board'])})
    lead = [r for r in score if r['board'] == 'lead' and r.get('grade')]
    if lead:
        cnt = {}
        for r in lead:
            cnt[r['grade']] = cnt.get(r['grade'], 0) + 1
        tasks.append({'track': '틀린 결과 개선', 'board': 'lead', 'weight': 11.0,
                      'title': '태양·그림자 — 신호 %d개 가운데 %s. 미달의 원인(비용에 먹힘 / 방향부터 안 맞음 / 무조건 진입보다 못함)은 실패 원인 장부에 갈라 둠' % (
                          len(lead), ' · '.join('%s %d' % (k, cnt[k]) for k in ('통과', '관찰', '미달') if k in cnt)),
                      'n': len(lead), 'route': route('lead')})
    sp = [r for r in score if r['board'] == 'stockpat' and r.get('grade')]
    if sp:                                                  # 종목 패턴(2026-12-09 편입) — 판이 매긴 걷기 전진 등급 묶음
        cnt = {}
        for r in sp:
            cnt[r['grade']] = cnt.get(r['grade'], 0) + 1
        tasks.append({'track': '틀린 결과 개선', 'board': 'stockpat', 'weight': 11.0,
                      'title': '종목 패턴 — 걷기 전진 성적 %d칸 가운데 %s. 미달 칸의 까닭(판이 적은 것)은 실패 원인 장부에 둠 · 확정 장부와 예측 검증단의 상위·하위 묶음 채점이 쌓이기 전에는 결론을 서두르지 않음' % (
                          len(sp), ' · '.join('%s %d' % (k, cnt[k]) for k in ('통과', '관찰', '미달') if k in cnt)),
                      'n': len(sp), 'route': route('stockpat')})
    vp = [r for r in score if r['board'] == 'vp' and r.get('counts') is not None]
    if vp:                                                  # 매물대(2026-12-10 편입) — 판이 매긴 시간 단위별 이론 등급 묶음
        tot = {}
        for r in vp:
            for k, v in r['counts'].items():
                tot[k] = tot.get(k, 0) + (v or 0)
        n_t = sum(r['n'] or 0 for r in vp)
        hit = [r['sub'] for r in vp if (r['counts'].get('통과') or 0) > 0]
        tasks.append({'track': '틀린 결과 개선', 'board': 'vp', 'weight': 10.0,
                      'title': '매물대 — 시간 단위 %d개에서 이론 %s개를 시험해 통과 %s · 관찰 %s · 미달 %s · 자료 부족 %s. 판이 매긴 등급만 읽음(채점 새로 안 함).%s' % (
                          len(vp), format(n_t, ','), format(tot.get('통과', 0), ','), format(tot.get('관찰', 0), ','),
                          format(tot.get('미달', 0), ','), format(tot.get('자료 부족', 0), ','),
                          (' 통과가 나온 칸(%s)은 여러 이론을 한꺼번에 시험한 가운데 나온 것이라 우연일 수 있음 — 다음 계산에도 남는지 볼 것' % ', '.join(hit)) if hit else ''),
                      'n': n_t, 'route': route('vp')})
    asof = max([f.get('date') or '' for f in fails if f['board'] == 'lead'] + [''])
    seen = set()
    for f in fails:
        if any('치우침' in t for t in f['tags']):
            key = (f['board'], f['sub'], f['item'])
            if key not in seen:
                seen.add(key)
                tasks.append({'track': '실패 원인 분석', 'board': f['board'], 'weight': 12.0,
                              'title': '%s · %s · %s — 범위를 같은 쪽으로 잇달아 벗어남(마지막 %s)' % (
                                  ((cfg.get('boards') or {}).get(f['board']) or {}).get('label') or f['board'],
                                  f['sub'], f['item'], f['date']), 'n': None, 'route': route(f['board'])})
    if rt_today:
        for key, fd in (rt_today.get('feeds') or {}).items():
            if fd.get('flags'):
                tasks.append({'track': '빠른 실시간 수집', 'board': 'rt', 'weight': 15.0 if fd.get('early_end') else 8.0,
                              'title': '%s(%s) — %s' % (fd.get('label'), rt_today.get('date'), ', '.join(fd['flags'])),
                              'n': None, 'route': '연구소(수집 속도) → 수집기 교체는 lab/ 가지의 시험 문'})
            elif fd.get('state') == '기록 없음':
                tasks.append({'track': '빠른 실시간 수집', 'board': 'rt', 'weight': 6.0,
                              'title': '%s(%s) — 그날 기록 파일이 없음(휴장일이면 정상)' % (fd.get('label'), rt_today.get('date')),
                              'n': None, 'route': '연구소(수집 속도)'})
    tasks.append({'track': '빠른 실시간 수집', 'board': 'rt', 'weight': 9.0, 'standing': True,
                  'title': '늦음(지연)을 잴 수 없음 — 수집기가 값마다 받은 시각을 함께 남기게 해야 체결에서 화면까지의 시간을 잴 수 있음',
                  'n': None, 'route': '연구소(수집 속도) — lab/ 가지로 수집기에 기록 한 칸 더하기'})
    read = {r['board']: r for r in score if r.get('counts') is not None}      # 등급만 읽는 판(later_boards)의 조건 묶음 줄
    for b in cfg.get('later_boards') or []:
        if b.get('id') in read:
            c = read[b['id']]['counts']
            tasks.append({'track': '일정과 방식', 'board': b.get('id'), 'weight': 2.0, 'standing': True,
                          'title': '%s — 판이 매긴 등급만 읽음(채점은 새로 만들지 않음, 정식 편입은 %s단계): 조건 %s개 가운데 통과 %s · 관찰 %s' % (
                              b.get('label'), b.get('stage'), format(read[b['id']]['n'] or 0, ','), c.get('통과', 0), c.get('관찰', 0)),
                          'n': None, 'route': '연구소 %d단계' % b.get('stage')})
            continue
        tasks.append({'track': '실패 원인 분석' if b.get('stage') == 3 else '일정과 방식', 'board': b.get('id'),
                      'weight': 3.0 if b.get('stage') == 3 else 2.0, 'standing': True,
                      'title': '%s — 공통 성적표에 아직 없음(%d단계에서 연결). 지금 있는 것: %s' % (b.get('label'), b.get('stage'), b.get('have')),
                      'n': None, 'route': '연구소 %d단계' % b.get('stage')})
    for pg in new_pages(cfg):
        tasks.append({'track': '일정과 방식', 'board': pg['id'], 'weight': 40.0, 'standing': True,
                      'title': '새 판 발견 — 「%s」(웹판 docs/%s/)가 생겼는데 연구소 대상에 없음. 무엇을 내고 어떻게 채점하는지 읽고, 연결부와 채점 방식 초안을 준비할 것(편입은 사용자 승인 뒤)' % (pg['label'], pg['id']),
                      'n': None, 'route': '연구소 — LAB_AGENT.md §12'})
    for e in errors:
        tasks.append({'track': '문제점 해결', 'board': 'lab', 'weight': 30.0, 'title': e, 'n': None,
                      'route': 'ops/upgrade_queue.json (U-번호)'})
    tasks.sort(key=lambda x: -x['weight'])
    for t in tasks:
        t['weight'] = round(t['weight'], 1)
    return {'tasks': tasks, 'few_samples': few,
            'note': '건수가 5건에 못 미쳐 판단을 미룬 칸 %d개 — 건수가 적은 성적으로 결론을 내리지 않는다' % few}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--date', default='')
    ap.add_argument('--root', default=ROOT)
    ap.add_argument('--prev', default='')
    ap.add_argument('--rt', default='')
    ap.add_argument('--out', default='')
    ap.add_argument('--web', default='')
    ap.add_argument('--dry', action='store_true')
    a = ap.parse_args()
    date = a.date or today()
    cfg = config(a.root)
    prev = a.prev if a.prev and os.path.isdir(a.prev) else ''
    out = a.out or tempfile.mkdtemp(prefix='lab_out_')

    new, market_new, errors = boards.collect(a.root)
    store = (jload(os.path.join(prev, 'records.json'), {}) if prev else {}) or {}
    market = (jload(os.path.join(prev, 'market.json'), {}) if prev else {}) or {}
    market.update(market_new)
    added = 0
    for r in new:
        old = store.get(r['id'])
        r['seen'] = (old or {}).get('seen') or stamp()
        added += 0 if old else 1
        store[r['id']] = r
    recs = sorted(store.values(), key=lambda x: (x.get('date') or '', x['id']))

    notes = (jload(os.path.join(prev, 'failures_notes.json'), {}) if prev else {}) or {}
    score = scorecard(recs, cfg)
    fails = failures(recs, market, notes)

    rt_hist = (jload(os.path.join(prev, 'rt_history.json'), []) if prev else []) or []
    rt_today = None
    if a.rt and os.path.isdir(a.rt):
        rt_today = rt_speed.measure(a.rt, date, cfg)
        if any(f.get('state') != '기록 없음' for f in rt_today['feeds'].values()):
            rt_hist = [x for x in rt_hist if x.get('date') != date] + [rt_today]
            rt_hist = sorted(rt_hist, key=lambda x: x.get('date') or '')[-180:]
    la = max([r.get('date') or '' for r in recs if r['board'] == 'lead'] + [''])
    if la and (date > la) and (int(date[:4]) * 372 + int(date[5:7]) * 31 + int(date[8:10])) - (int(la[:4]) * 372 + int(la[5:7]) * 31 + int(la[8:10])) > 30:
        errors.append('태양·그림자 과거 검증 자료가 %s 에서 멈춰 있음(PC 분봉 수집이 끝나면 이어지는 것으로 정해짐 — 그때까지 성적은 그날까지의 것)' % la)
    diag = diagnose(score, fails, rt_today, cfg, errors)

    registry = (jload(os.path.join(prev, 'registry.json'), None) if prev else None) or {'experiments': []}
    notes_idx = (jload(os.path.join(prev, 'notes', 'index.json'), []) if prev else []) or []
    done = (jload(os.path.join(prev, 'state', 'done.json'), {}) if prev else {}) or {}
    try:
        ss = selfscore.compute(a.root, prev, recs, market, rt_hist, registry, date)
    except Exception as e:                                  # 자기 성적표를 못 내도 나머지 계산은 그대로
        ss = {'error': '자기 성적표를 내지 못함: %s' % str(e)[:160]}
        errors.append(ss['error'])
    built = {'built': stamp(), 'date': date, 'stage': cfg.get('stage'), 'records': len(recs), 'added': added,
             'misses': len(fails), 'errors': errors, 'tracks': TRACKS}

    print('연구소 계산 %s — 기록 %d건(새로 %d), 틀린 것 %d건, 과제 후보 %d개, 수집 재기 %s' % (
        date, len(recs), added, len(fails), len(diag['tasks']), '함' if rt_today else '안 함'))
    print('자기 성적표:', ss.get('line') or ss.get('error'))
    for e in errors:
        print('주의:', e)
    if a.dry:
        print('시운전 — 아무 데도 쓰지 않음')
        return 0

    jsave(os.path.join(out, 'records.json'), store)
    jsave(os.path.join(out, 'market.json'), market)
    jsave(os.path.join(out, 'scorecard.json'), {'built': built['built'], 'rows': score})
    jsave(os.path.join(out, 'failures.json'), {'built': built['built'], 'n': len(fails), 'rows': fails})
    jsave(os.path.join(out, 'rt_history.json'), rt_hist)
    jsave(os.path.join(out, 'tasks.json'), dict(diag, built=built['built'], date=date))
    jsave(os.path.join(out, 'registry.json'), registry)
    jsave(os.path.join(out, 'state', 'built.json'), built)
    jsave(os.path.join(out, 'selfscore.json'), ss)
    jsave(os.path.join(out, 'state', 'self.json'), {k: ss.get(k) for k in ('date', 'built', 'line', 'short', 'error')})

    if a.web:
        slim = lambda f: {k: f.get(k) for k in ('board', 'sub', 'item', 'date', 'live', 'pred', 'actual', 'miss', 'failed', 'tags', 'kinds', 'note')}
        labels = {k: v.get('label') for k, v in (cfg.get('boards') or {}).items()}
        have = {r['board'] for r in score}
        labels.update({k: b.get('label') for k, b in later_label(cfg).items() if k in have})
        jsave(a.web, {
            'built': built, 'labels': labels, 'score': score, 'self': ss,
            'failures': [slim(f) for f in fails[:60]], 'failures_n': len(fails),
            'rt': rt_hist[-10:], 'tasks': diag['tasks'][:30], 'tasks_note': diag['note'],
            'registry': (registry.get('experiments') or [])[-30:],
            'notes': notes_idx[-14:], 'done': done,
            'later': [b for b in cfg.get('later_boards') or [] if b.get('id') not in have], 'new_pages': new_pages(cfg, a.root), 'collector_rules': (cfg.get('collector_rules') or {}).get('rules') or []})
    return 0


if __name__ == '__main__':
    sys.exit(main())

# -*- coding: utf-8 -*-
"""대시보드 연구소 — 판마다 '낸 값과 실제'를 같은 꼴로 읽어 온다(공통 장부의 읽기 쪽, 2026-12-07).

1단계 대상은 이미 채점하는 4개 판이다. 여기서는 채점을 새로 하지 않고, 각 조직이 남긴 기록을 읽기만 한다.
  · 장중 도달 확률: docs/judge/data/daily.json (예측 검증단이 얼린 확정 예측 + 그날 고가·저가)
  · 통합 결론:     docs/verdict/data/verdict.json 의 log.rows (방향·80% 범위·Brier)
  · 선물옵션:      docs/fo/data/tables.json 의 score_recent (방향·예상 고점·저점 범위)
  · 모의투자:      docs/paper/data/paper.json (거래별 순수익)

한 줄(기록)의 꼴
  id      판|…  — 같은 예측은 언제 읽어도 같은 id
  board   reach / verdict / fo / paper
  sub     판 안의 구분(몇 시 판, 어느 단계, 어느 에이전트)
  item    무엇을 맞히려 했나
  date    대상 날짜,  made 낸 시각(없으면 None)
  live    실제로 그 시각에 낸 기록이면 True, 과거를 다시 계산한 것이면 False
  checks  {'방향': True/False, '범위': …}  — False 가 하나라도 있으면 '틀림'
  miss    범위 밖이면 벗어난 크기(%p, 부호 있음: +는 실제가 위), 거래면 순수익(%)
  p       상승 확률(%) — 방향 예측일 때
  brier   확률 점수(낮을수록 좋음) — 있는 판만
"""
import os

from common import jload, num


def _reach(root):
    d = jload(os.path.join(root, 'docs/judge/data/daily.json'), {}) or {}
    levels = [num(x) for x in (d.get('levels') or [])]
    out, market = [], {}
    for day in d.get('days') or []:
        date = day.get('date')
        hi, lo, close = num(day.get('hi')), num(day.get('lo')), num(day.get('close'))
        if not date or hi is None or lo is None:
            continue                                    # 아직 결과가 없는 날
        market[date] = {'hi': hi, 'lo': lo, 'close': close}
        for bid, b in (day.get('boards') or {}).items():
            rec = (b or {}).get('rec') or {}
            for side, actual, name in (('up', hi, '고가'), ('dn', lo, '저가')):
                r = rec.get(side) or {}
                p = [num(x) for x in (r.get('p') or [])]
                q = [num(x) for x in (r.get('q') or [])]
                checks, miss, brier, pred = {}, None, None, None
                if len(q) == 3 and None not in q:
                    inb = q[0] <= actual <= q[2]
                    checks['범위'] = inb
                    miss = 0.0 if inb else round(actual - q[2] if actual > q[2] else actual - q[0], 2)
                    pred = '80%% 범위 %+.2f ~ %+.2f%%' % (q[0], q[2])
                if levels and len(p) == len(levels) and None not in p and None not in levels:
                    s = 0.0
                    for lv, pp in zip(levels, p):
                        hit = (actual >= lv) if side == 'up' else (actual <= -lv)
                        s += (pp / 100.0 - (1.0 if hit else 0.0)) ** 2
                    brier = round(s / len(levels), 4)
                if not checks and brier is None:
                    continue
                out.append({
                    'id': 'reach|%s|%s|%s' % (date, bid, side), 'board': 'reach',
                    'sub': b.get('label') or bid, 'item': '그날 ' + name, 'date': date,
                    'made': b.get('built'), 'live': bool(b.get('frozen')), 'late': bool(b.get('late')),
                    'pred': pred, 'actual': round(actual, 2), 'checks': checks, 'miss': miss,
                    'p': None, 'brier': brier})
    return out, market


def _verdict(root):
    v = jload(os.path.join(root, 'docs/verdict/data/verdict.json'), {}) or {}
    out = []
    for r in ((v.get('log') or {}).get('rows') or []):
        if r.get('actual') is None or r.get('hit') is None:
            continue
        base, actual = num(r.get('base_close')), num(r.get('actual'))
        lo80, hi80 = num(r.get('lo80')), num(r.get('hi80'))
        # 2026-12-08 연구소: 기준 종가가 빈 줄(코스피200 '장 마감 뒤')은 판의 채점 식이 실제와 상관없이 '내렸다'로 계산한다(운영 대기열 U-1207-6).
        #   12/08 에 실제로는 맞은 예측 2줄이 '틀림'으로 적혔다. 연구소는 채점을 새로 하지 않으므로 그런 줄은 맞음·틀림으로 세지 않고 '판정 보류'로 둔다
        #   (줄은 남기고 방향·확률 점수에서만 뺀다). 판이 기준 종가를 채우면 저절로 풀린다.
        hold = base is None
        checks = {} if hold else {'방향': bool(r.get('hit'))}
        miss = None
        if r.get('in_band') is not None:
            checks['범위'] = bool(r.get('in_band'))
            if not checks['범위'] and None not in (base, actual, lo80, hi80) and base:
                edge = hi80 if actual > hi80 else lo80
                miss = round((actual - edge) / base * 100.0, 2)
            elif checks['범위']:
                miss = 0.0
        h = r.get('h')
        stage = str(r.get('stage') or '')
        out.append({
            'id': 'verdict|%s|%s|%s|%s' % (r.get('made'), stage, r.get('target'), h), 'board': 'verdict',
            'sub': '%s · %s' % (stage.split(' — ')[0], '1거래일 뒤' if h == 1 else '2~10거래일 뒤'),
            'item': '%s %s거래일 뒤' % (r.get('target'), h), 'date': r.get('target_date'),
            'made': r.get('made'), 'live': True, 'late': False,
            'pred': '상승 확률 %s%%' % r.get('p_up'), 'actual': num(r.get('ret')), 'checks': checks,
            'miss': miss, 'p': num(r.get('p_up')), 'brier': None if hold else num(r.get('brier'))})
        if hold:
            out[-1]['hold'] = '기준 종가 빈칸 — 판정 보류(U-1207-6)'
    return out


def _fo(root):
    t = jload(os.path.join(root, 'docs/fo/data/tables.json'), {}) or {}
    out = []
    ok = {'맞음': True, '틀림': False}
    for r in t.get('score_recent') or []:
        checks = {}
        for key, name in (('dir_hit', '방향'), ('h_hit', '고점 범위'), ('l_hit', '저점 범위')):
            if r.get(key) in ok:
                checks[name] = ok[r.get(key)]
        if not checks:
            continue
        errs = [abs(e) for e, k in ((num(r.get('h_err_pct')), '고점 범위'), (num(r.get('l_err_pct')), '저점 범위'))
                if e is not None and checks.get(k) is False]
        out.append({
            'id': 'fo|%s' % r.get('id'), 'board': 'fo',
            'sub': '%s · %s' % (r.get('tname'), r.get('stage')), 'item': '다음 거래일 방향·고점·저점',
            'date': r.get('date'), 'made': None, 'live': r.get('src') == '실시간 기록', 'late': False,
            'pred': '상승 확률 %s%% · 예상 고점 %s · 저점 %s' % (r.get('p_up'), r.get('pred_h'), r.get('pred_l')),
            'actual': num(r.get('act_ret')), 'checks': checks,
            'miss': round(max(errs), 2) if errs else (0.0 if checks else None),
            'p': num(r.get('p_up')), 'brier': None})
    return out


def _paper(root):
    p = jload(os.path.join(root, 'docs/paper/data/paper.json'), {}) or {}
    names = {a.get('id'): a.get('name') for a in (p.get('agents') or []) if isinstance(a, dict)}
    out = []
    for rows, live in ((p.get('today') or [], False), ((p.get('live') or {}).get('rows') or [], True)):
        for r in rows:
            if not isinstance(r, dict):
                continue
            net = num(r.get('net'))
            if net is None or not r.get('date'):
                continue
            ag = r.get('agent')
            out.append({
                'id': 'paper|%s|%s|%s|%s|%s' % ('live' if live else 'calc', r.get('date'), ag, r.get('name'), r.get('t_in')),
                'board': 'paper', 'sub': names.get(ag) or str(ag),
                'item': '%s %s (%s → %s)' % (r.get('name'), r.get('side'), r.get('t_in'), r.get('t_out')),
                'date': r.get('date'), 'made': None, 'live': live, 'late': False,
                'pred': str(r.get('note') or '')[:120], 'actual': net, 'checks': {'수익': net > 0},
                'miss': round(net, 2), 'p': None, 'brier': None})
    return out


def _lead(root):
    """태양·그림자(2026-12-08 편입). 이 판은 날마다 예측을 내는 판이 아니라, 신호 꼴마다 과거를 걷기 전진으로 시험해
    등급(통과/관찰/미달)을 스스로 매긴다. 그래서 '신호 하나 = 한 줄'로 읽고, 건수·이긴 비율·순수익은 판이 낸 묶음 값(agg)을 그대로 쓴다.
    채점을 새로 하지 않는다 — 잠금 규칙 lead/rules.json 으로 판이 매긴 결과만 읽는다."""
    d = jload(os.path.join(root, 'docs/lead/data/lead.json'), {}) or {}
    asof = str(d.get('asof') or '')
    date = '%s-%s-%s' % (asof[:4], asof[4:6], asof[6:8]) if len(asof) == 8 else None
    data = d.get('data') or {}
    out = []
    for g in d.get('signals') or []:
        t = g.get('test') or {}
        n, mean = t.get('n'), num(t.get('mean'))
        if not n or mean is None:
            continue
        grade = g.get('grade')
        v = g.get('variant') or {}
        checks = {}
        if grade in ('통과', '미달'):
            checks['통과 기준'] = grade == '통과'
        out.append({
            'id': 'lead|sig|%s:%s' % (g.get('fam'), g.get('target')), 'board': 'lead',
            'sub': '%s → %s' % (g.get('fam_label'), g.get('target_label')), 'item': '신호 묶음(뒤 구간 시험)',
            'date': date, 'made': d.get('built'), 'live': False, 'late': False,
            'pred': '꼴 %s' % ' '.join('%s=%s' % (k, v[k]) for k in v),
            'actual': mean, 'checks': checks, 'miss': mean, 'p': None, 'brier': None,
            'agg': {'check': '이긴 거래', 'n': int(n), 'rate': num(t.get('hit')), 'days': t.get('days'), 'grade': grade,
                    'mean': mean, 'gross': num(t.get('gross')), 'base': num(t.get('base')), 'excess': num(t.get('excess')),
                    'pval': num(g.get('p')), 'asof': date, 'test_clean': data.get('test_clean')}})
    for key, name in (('sun', '태양'), ('shadow', '그림자')):
        ps = (d.get('persist') or {}).get(key) or {}
        if ps.get('n') and num(ps.get('same_side')) is not None:
            out.append({
                'id': 'lead|persist|%s' % key, 'board': 'lead',
                'sub': '%s 명단 — 다음 날에도 같은 쪽이었나' % name, 'item': '명단 유지(표본 밖)',
                'date': date, 'made': d.get('built'), 'live': False, 'late': False,
                'pred': '전 20거래일로 고른 명단', 'actual': num(ps.get('same_side')), 'checks': {}, 'miss': None,
                'p': None, 'brier': None,
                'agg': {'check': '명단 유지', 'n': int(ps['n']), 'rate': num(ps.get('same_side')), 'grade': None, 'asof': date}})
    return out


def collect(root):
    """네 판의 기록과 그날 시장 움직임(코스피200 고가·저가·종가 %, 예측 검증단 기록)을 돌려준다."""
    recs, market, errors = [], {}, []
    try:
        recs, market = _reach(root)
    except Exception as e:
        errors.append('장중 도달 확률 기록을 읽지 못함: %s' % str(e)[:120])
    for name, fn in (('통합 결론', _verdict), ('선물옵션', _fo), ('모의투자', _paper), ('태양·그림자', _lead)):
        try:
            recs += fn(root)
        except Exception as e:                            # 한 판을 못 읽어도 나머지는 계속
            errors.append('%s 기록을 읽지 못함: %s' % (name, str(e)[:120]))
    return recs, market, errors

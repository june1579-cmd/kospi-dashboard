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
        checks = {'방향': bool(r.get('hit'))}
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
            'miss': miss, 'p': num(r.get('p_up')), 'brier': num(r.get('brier'))})
    return out


def _band(text):
    """'831.08 ~ 860.15' 같은 범위 글 → (아래 끝, 위 끝). 읽지 못하면 None."""
    try:
        a, b = str(text).replace(',', '').split('~')
        lo, hi = float(a), float(b)
    except Exception:
        return None
    return (lo, hi) if lo <= hi else None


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
        # 범위 밖이면 '예상 범위(80%)의 끝'에서 벗어난 크기(기준 종가의 %p, +는 실제가 위) — 다른 판과 같은 뜻으로 맞춤(2026-12-07).
        # 전에는 예상 고점·저점 가운데 값에서 잰 크기의 절댓값(h_err_pct·l_err_pct)을 써서 '크게 벗어남'이 부풀고,
        # 값이 늘 양수라 위·아래로 번갈아 벗어나도 '같은 쪽으로 잇달아 틀림'이 붙었다.
        base = num(r.get('base_close'))
        outs, errs = [], []
        for act_key, band_key, err_key, name in (('act_h', 'h_band', 'h_err_pct', '고점 범위'), ('act_l', 'l_band', 'l_err_pct', '저점 범위')):
            if checks.get(name) is not False:
                continue
            act, band, e = num(r.get(act_key)), _band(r.get(band_key)), num(r.get(err_key))
            if act is not None and band and base:
                if act > band[1]:
                    outs.append((act - band[1]) / base * 100.0)
                elif act < band[0]:
                    outs.append((act - band[0]) / base * 100.0)
                else:
                    outs.append(0.0)                    # 적힌 범위 글의 반올림 안쪽 — 벗어난 크기는 0 으로 본다
            elif e is not None:
                errs.append(abs(e))                     # 범위 글을 읽지 못하면 전처럼 가운데 값에서 잰 크기
        if outs:
            miss = round(max(outs, key=abs), 2)
        elif errs:
            miss = round(max(errs), 2)
        else:
            miss = 0.0 if checks else None
        out.append({
            'id': 'fo|%s' % r.get('id'), 'board': 'fo',
            'sub': '%s · %s' % (r.get('tname'), r.get('stage')), 'item': '다음 거래일 방향·고점·저점',
            'date': r.get('date'), 'made': None, 'live': r.get('src') == '실시간 기록', 'late': False,
            'pred': '상승 확률 %s%% · 예상 고점 %s · 저점 %s' % (r.get('p_up'), r.get('pred_h'), r.get('pred_l')),
            'actual': num(r.get('act_ret')), 'checks': checks,
            'miss': miss,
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


def collect(root):
    """네 판의 기록과 그날 시장 움직임(코스피200 고가·저가·종가 %, 예측 검증단 기록)을 돌려준다."""
    recs, market, errors = [], {}, []
    try:
        recs, market = _reach(root)
    except Exception as e:
        errors.append('장중 도달 확률 기록을 읽지 못함: %s' % str(e)[:120])
    for name, fn in (('통합 결론', _verdict), ('선물옵션', _fo), ('모의투자', _paper)):
        try:
            recs += fn(root)
        except Exception as e:                            # 한 판을 못 읽어도 나머지는 계속
            errors.append('%s 기록을 읽지 못함: %s' % (name, str(e)[:120]))
    return recs, market, errors

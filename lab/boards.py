# -*- coding: utf-8 -*-
"""대시보드 연구소 — 판마다 '낸 값과 실제'를 같은 꼴로 읽어 온다(공통 장부의 읽기 쪽, 2026-12-07).

1단계 대상은 이미 채점하는 4개 판이다. 여기서는 채점을 새로 하지 않고, 각 조직이 남긴 기록을 읽기만 한다.
  · 장중 도달 확률: docs/judge/data/daily.json (예측 검증단이 얼린 확정 예측 + 그날 고가·저가)
  · 통합 결론:     docs/verdict/data/verdict.json 의 log.rows (방향·80% 범위·Brier)
  · 선물옵션:      docs/fo/data/tables.json 의 score_recent (방향·예상 고점·저점 범위)
  · 모의투자:      docs/paper/data/paper.json (거래별 순수익)
그 뒤 편입: 태양·그림자(docs/lead/data/lead.json, 2026-12-08) · 종목 패턴(docs/stockpat/data/stockpat.json, 2026-12-09) — 판이 매긴 성적을 묶음 한 줄로 읽음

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


SP_KIND = {'eve': '저녁', 'am': '아침'}
SP_KEY = {'p': '보정 전', 'p_adj': '시장 보정'}


def _stockpat(root):
    """종목 패턴(2026-12-09 편입, U-1209-4 사용자 승인). 판이 스스로 채점한 것만 읽는다 — 채점을 새로 하지 않는다.
      · 걷기 전진 성적: grades(보정 전 1·5·20·60거래일 상승 확률) · grades_x(시장보다 강할 확률 1·5·20거래일) · adj(시장 보정 1거래일)
        — 등급은 잠금 규칙 stockpat/rules.json 으로 판이 매긴 것. 칸마다 묶음 한 줄(agg)로 옮긴다(다시 계산한 기록이므로 실제 기록 0건).
      · 확정 장부: ledger.summary(저녁·아침에 얼린 예측을 결과가 난 뒤 판이 채점한 것 — 실제로 낸 기록)
      · 장중 실시간 추정: rt_score(정해진 시각의 추정을 그날 종가로 채점 — 관찰)
    확정 예측의 상위·하위 묶음 채점은 예측 검증단이 따로 한다(docs/judge/data/daily.json 의 stockpat)."""
    d = jload(os.path.join(root, 'docs/stockpat/data/stockpat.json'), {}) or {}
    asof = str(d.get('asof') or '')
    date = '%s-%s-%s' % (asof[:4], asof[4:6], asof[6:8]) if len(asof) == 8 else None
    built = d.get('built')
    out = []
    pc = lambda v: None if num(v) is None else round(num(v) * 100.0, 1)            # 0~1 → %
    sg = lambda v: '—' if num(v) is None else '%+.1f%%' % (num(v) * 100.0)

    def add(rid, sub, item, g, rate, note, live=False, brier=None, check='방향 적중'):
        n = int(num(g.get('n')) or 0)
        if not n or rate is None:
            return
        grade = g.get('grade')
        checks = {'통과 기준': grade == '통과'} if grade in ('통과', '미달') else {}
        out.append({
            'id': rid, 'board': 'stockpat', 'sub': sub, 'item': item, 'date': date, 'made': built,
            'live': live, 'late': False, 'pred': item, 'actual': '%s %s%%' % (check, rate), 'checks': checks, 'miss': None,
            'p': None, 'brier': num(brier),
            'agg': {'check': check, 'n': n, 'rate': rate, 'grade': grade, 'live': live, 'note': note, 'why': g.get('why') if grade == '미달' else None,
                    'asof': date}})

    def span(g):
        a, b = str(g.get('from') or ''), str(g.get('to') or '')
        return '%s일(%s~%s)' % (g.get('n_days'), a[:4] + '-' + a[4:6] + '-' + a[6:8] if len(a) == 8 else a, b[4:6] + '-' + b[6:8] if len(b) == 8 else b)

    for h, g in sorted((d.get('grades') or {}).items(), key=lambda x: int(x[0])):
        add('stockpat|wf|raw|%s' % h, '방향 확률 %s거래일(걷기 전진)' % h, '종목별 %s거래일 뒤 상승 확률' % h, g, pc(g.get('acc')),
            '[%s] 적중 %s%% · 기준선(그때까지 상승 비율) %s%% · Brier 기준선 대비 %s · 같은 날 순위 AUC %s · %s' % (
                g.get('grade'), pc(g.get('acc')), pc(g.get('acc_base')), sg(g.get('bss')), g.get('cs_auc'), span(g)), brier=g.get('brier'))
    for h, g in sorted((d.get('grades_x') or {}).items(), key=lambda x: int(x[0])):
        add('stockpat|wf|excess|%s' % h, '시장보다 강할 확률 %s거래일(걷기 전진)' % h, '종목이 %s거래일 동안 지수보다 강할 확률' % h, g, pc(g.get('acc')),
            '[%s] 적중 %s%% · 기준선 %s%% · Brier 기준선 대비 %s · 같은 날 순위 AUC %s · %s' % (
                g.get('grade'), pc(g.get('acc')), pc(g.get('acc_base')), sg(g.get('bss')), g.get('cs_auc'), span(g)), brier=g.get('brier'))
    a = d.get('adj') or {}
    af, bf = a.get('after') or {}, a.get('before') or {}
    if a:
        ci = a.get('ci') or [None, None]
        add('stockpat|wf|adj|1', '시장 보정 1거래일(걷기 전진)', '통합 결론 지수 확률로 보정한 1거래일 상승 확률', a, pc(af.get('acc')),
            '[%s] 적중 보정 전 %s%% → 보정 뒤 %s%%(기준선 %s%%) · Brier 기준선 대비 %s → %s · 부트스트랩 %s ~ %s · %s' % (
                a.get('grade'), pc(bf.get('acc')), pc(af.get('acc')), pc(af.get('acc_base')), sg(bf.get('bss')), sg(af.get('bss')),
                sg(ci[0]), sg(ci[1]), span(a)))
    for k, s in sorted(((d.get('ledger') or {}).get('summary') or {}).items()):
        try:
            kind, key, h = k.split('|')
        except ValueError:
            continue
        add('stockpat|ledger|%s' % k, '확정 장부 · %s · %s %s거래일' % (SP_KIND.get(kind, kind), SP_KEY.get(key, key), h),
            '%s에 얼린 %s거래일 뒤 상승 확률(%s)' % (SP_KIND.get(kind, kind), h, SP_KEY.get(key, key)), s, pc(s.get('acc')),
            '적중 %s%% · Brier %s(기준선 %s, %s) · 실제로 낸 기록 %s건 · %s일(%s~%s)' % (
                pc(s.get('acc')), s.get('brier'), s.get('brier_base'), sg(s.get('bss')), s.get('n'), s.get('days'), s.get('first'), s.get('last')),
            live=True, brier=s.get('brier'))
    for t, s in sorted((d.get('rt_score') or {}).items()):
        add('stockpat|rt|%s' % t, '장중 실시간 추정 %s(관찰)' % t, '%s 현재가로 다시 낸 그날 상승 확률' % t, s, pc(s.get('acc')),
            '적중 %s%% · Brier %s(저녁 확률 그대로면 %s) · 그 시각 등락 부호만 보면 %s%% · %s일' % (
                pc(s.get('acc')), s.get('brier'), s.get('brier_eve'), pc(s.get('acc_sign')), s.get('days')),
            live=True, brier=s.get('brier'))
    return out


VP_TF = (('m1', '①', '분'), ('h1', '②', '시'), ('d1', '③', '일'), ('mo', '④', '월'), ('qt', '⑤', '분기'))
VP_TARGET = {'react': '매물대 반응', 'next': '다음 매물대 도달', 'dir': '다음 봉 방향', 'big': '큰 변동'}


def _vp_dir(t):
    """매물대 판 웹판과 같은 말로 이론이 가리키는 쪽을 적는다."""
    up = (num(t.get('dir')) or 0) > 0
    if t.get('target') == 'react':
        return '따라가기(돌파)' if up else '되돌림(반응)'
    if t.get('target') == 'next':
        return '위 매물대 먼저' if up else '아래 매물대 먼저'
    return '상승' if up else '하락'


def _vp(root):
    """매물대(2026-12-10 편입, U-1209-5 사용자 승인). 판이 잠금 규칙 vp/rules.json 으로 스스로 매긴 이론 등급만 읽는다 — 채점을 새로 하지 않는다.
      시간 단위(분·시·일·월·분기)마다 묶음 한 줄: 시험한 이론 수, 통과·관찰·미달·자료 부족 수, 통과 이론의 조건과 뒤 구간 성적.
      이론 하나하나는 계산할 때마다 순위·번호가 바뀌므로 줄로 쌓지 않는다(한 번 읽은 기록을 지우지 않는 장부에 묵은 이론이 남지 않게).
      적중 칸이 없는 줄이라 실패 원인 장부에는 들어가지 않는다."""
    d = jload(os.path.join(root, 'docs/vp/data/vp.json'), {}) or {}
    built = d.get('built')
    date = str(built)[:10] if built else None
    counts, tested, tfs = d.get('counts') or {}, d.get('tested') or {}, d.get('tf') or {}
    theories = d.get('theories') or []
    out = []
    for tf, mark, name in VP_TF:
        n = int(num(tested.get(tf)) or 0)
        if not n:
            continue
        c = {k: int(num(v) or 0) for k, v in (counts.get(tf) or {}).items()}
        desc = []
        for t in [x for x in theories if x.get('tf') == tf and x.get('grade') == '통과'][:3]:
            desc.append('%s · %s %s — %s(뒤 구간 %s건·%s일, 적중 %s%%, 거래당 %+.3f%%, 무조건 진입 대비 %+.3f%%p, 우연일 확률 %s)' % (
                t.get('scope_ko') or t.get('scope'), VP_TARGET.get(t.get('target'), t.get('target')), _vp_dir(t),
                ' + '.join(t.get('cond_ko') or []), t.get('n_b'), t.get('days_b'),
                '—' if num(t.get('hit_b')) is None else round(num(t.get('hit_b')) * 100.0, 1),
                num(t.get('ret_b')) or 0.0, num(t.get('ex_b')) or 0.0, t.get('p_b')))
        state = '통과 있음' if c.get('통과') else ('관찰만' if c.get('관찰') else '통과·관찰 없음')
        note = '[%s] 이론 %d개 시험 — 통과 %d · 관찰 %d · 미달 %d · 자료 부족 %d%s' % (
            state, n, c.get('통과', 0), c.get('관찰', 0), c.get('미달', 0), c.get('자료 부족', 0),
            (' · 통과: ' + ' / '.join(desc)) if desc else '')
        out.append({
            'id': 'vp|tf|%s' % tf, 'board': 'vp', 'sub': '%s %s 단위 이론(%s)' % (mark, name, (tfs.get(tf) or {}).get('bar') or tf),
            'item': '이론 등급 묶음', 'date': date, 'made': built, 'live': False, 'late': False,
            'pred': '이론 %d개 시험' % n, 'actual': '통과 %d · 관찰 %d · 미달 %d · 자료 부족 %d' % (
                c.get('통과', 0), c.get('관찰', 0), c.get('미달', 0), c.get('자료 부족', 0)),
            'checks': {}, 'miss': None, 'p': None, 'brier': None,
            'agg': {'check': None, 'n': n, 'rate': None, 'grade': None, 'note': note, 'counts': c, 'asof': date}})
    return out


def _money(root):
    """돈의 흐름(2026-12-14 편입, U-1211-12 사용자 승인). 판이 money/score.py 로 스스로 매긴 채점(docs/money/data/money.json 의 score)만 읽는다.
      주 과제(외국인+기관 순매수 방향 → 다음 거래일 종가 방향 · 시가 갭 방향)마다 묶음 한 줄. 외국인만·기관만 참고 줄은 읽지 않는다."""
    d = jload(os.path.join(root, 'docs/money/data/money.json'), {}) or {}
    sc = d.get('score') or {}
    out = []
    for r in sc.get('rows') or []:
        if not r.get('main'):
            continue
        a, h, rc = r.get('all') or {}, r.get('honest') or {}, r.get('recent250') or {}
        n = int(num(a.get('n')) or 0)
        if not n:
            continue
        note = '[%s] %s → %s · 전 기간 %s일 적중 %s%% (기준선 %s%%, 차 %+.2f%%p, 5%% 하한 %s) · 2023~ %s%% vs %s%% · 최근 250일 %s%% vs %s%% · 통과 문턱 없음(사용자 결정)' % (
            a.get('grade'), r.get('sig'), r.get('target_ko'), n, a.get('hit'), a.get('base_hit'), num(a.get('diff_pp')) or 0.0,
            '—' if a.get('lb5_pp') is None else '%+.2f%%p' % num(a.get('lb5_pp')), h.get('hit'), h.get('base_hit'), rc.get('hit'), rc.get('base_hit'))
        out.append({
            'id': 'money|score|%s' % r.get('target'), 'board': 'money', 'sub': '외국인+기관 순매수 → %s' % r.get('target_ko'),
            'item': '방향 채점 묶음', 'date': sc.get('asof'), 'made': d.get('built'), 'live': False, 'late': False,
            'pred': '순매수 부호', 'actual': '적중 %s%% · 기준선 %s%%' % (a.get('hit'), a.get('base_hit')),
            'checks': {}, 'miss': None, 'p': None, 'brier': None,
            'agg': {'check': '방향', 'n': n, 'rate': num(a.get('hit')), 'grade': a.get('grade'), 'note': note, 'asof': sc.get('asof')}})
    return out


def _ai(root):
    """AI 경고판(2026-12-14 편입, U-1211-12 사용자 승인). 판이 ai_board/score.py 로 매긴 채점(docs/ai/data/score.json)만 읽는다 — 묶음 한 줄."""
    sc = jload(os.path.join(root, 'docs/ai/data/score.json'), {}) or {}
    if not sc:
        return []
    x, lg = sc.get('sox') or {}, sc.get('stage_log') or {}
    n = int(num(x.get('signal_days_done')) or 0)
    note = '[%s] 경고 이상 뒤 60거래일 SOX −15%% — 끝난 신호 날 %s일(큰 하락 %s%%) · 기준선 %s일(%s%%) · 기다리는 날 신호 %s·기준선 %s · 단계 기록 %s부터 %s일(경고 이상 %s일) · 코스피 전기전자 확인 불가 · 통과 문턱 없음(사용자 결정)' % (
        sc.get('grade'), n, x.get('signal_rate') if x.get('signal_rate') is not None else '—', x.get('base_days_done'),
        x.get('base_rate') if x.get('base_rate') is not None else '—', (x.get('pending') or {}).get('signal'), (x.get('pending') or {}).get('base'),
        lg.get('from'), lg.get('days'), lg.get('signal_days'))
    date = (lg.get('now') or {}).get('date')
    return [{'id': 'ai|score|sox60', 'board': 'ai', 'sub': '경고 단계 → 60거래일 안 SOX −15%', 'item': '큰 하락 채점 묶음', 'date': date, 'made': date,
             'live': True, 'late': False, 'pred': '경고 이상 날 %s일' % lg.get('signal_days'),
             'actual': '끝난 신호 날 %s일 · 기준선 %s일' % (n, x.get('base_days_done')), 'checks': {}, 'miss': None, 'p': None, 'brier': None,
             'agg': {'check': None, 'n': n, 'rate': None, 'grade': sc.get('grade'), 'note': note, 'asof': date}}]


SS_FAM = (('A', '하루 ±5%'), ('B', '장중 30분 ±3%'), ('C', '시가 갭 ±3%'))
SS_DIR = (('dn', '급락'), ('up', '급등'))
SS_GRADE = {'pass': '통과', 'watch': '관찰'}


def _samsung(root):
    """삼성전자 분석창(2026-12-27 편입, U-1224-22 사용자 승인). 판이 samsung/events.py 로 스스로 매긴 급락·급등 앞 조건 등급(docs/samsung/data/ev_summary.json)만 읽는다 — 채점을 새로 하지 않는다.
      ① 조건 시험 묶음 한 줄: 시험한 조건 수와 통과·관찰 수  ② 사건(하루 ±5% · 장중 30분 ±3% · 시가 갭 ±3%)과 방향마다 한 줄: 사건 수, 사건 앞에 알 수 있던 조건(pre) 가운데
      으뜸 셋이 뒤 구간(검증)에서 '사건 가운데 그 조건에 든 비율 · 평소 비율 · 배수'(예측 적중률이 아님). 사건 도중의 값(dur)은 앞을 알려 주는 것이 아니라서 읽지 않는다.
      등급은 계산할 때마다 바뀌므로 조건 하나하나를 줄로 쌓지 않는다. 적중 칸이 없는 줄이라 실패 원인 장부에는 들어가지 않는다."""
    d = jload(os.path.join(root, 'docs/samsung/data/ev_summary.json'), {}) or {}
    built, date = d.get('built'), (d.get('range') or {}).get('to')
    out = []

    def add(rid, sub, item, n, note, actual, counts=None):
        agg = {'check': None, 'n': n, 'rate': None, 'grade': None, 'note': note, 'asof': date}
        if counts is not None:
            agg['counts'] = counts
        out.append({'id': rid, 'board': 'samsung', 'sub': sub, 'item': item, 'date': date, 'made': built, 'live': False, 'late': False,
                    'pred': item, 'actual': actual, 'checks': {}, 'miss': None, 'p': None, 'brier': None, 'agg': agg})

    tests, ok, wt = (int(num(d.get(k)) or 0) for k in ('tests', 'pass', 'watch'))
    if tests:
        c = {'통과': ok, '관찰': wt, '그 밖': max(0, tests - ok - wt)}
        add('samsung|tests', '① 급락·급등 공통점 조건 시험', '조건 등급 묶음', tests,
            '조건 %d개 시험 — 통과 %d · 관찰 %d. 판이 %s 를 경계로 앞(발견)·뒤(검증) 구간을 나눠 매긴 등급이며, 여러 조건을 한꺼번에 시험한 가운데 나온 것' % (
                tests, ok, wt, d.get('split') or '경계 날짜 확인 불가'),
            '통과 %d · 관찰 %d' % (ok, wt), c)
    pc = lambda v: '—' if num(v) is None else '%.1f%%' % (num(v) * 100.0)
    for i, (fam, fname) in enumerate(SS_FAM):
        for dr, dname in SS_DIR:
            ev = ((d.get('cnt') or {}).get(fam) or {}).get(dr) or {}
            n = int(num(ev.get('all')) or 0)
            if not n:
                continue
            tops = ((d.get('top') or {}).get('%s.%s.pre' % (fam, dr)) or [])[:3]
            desc = []
            for t in tops:                                   # hit·base·lift = [앞 구간, 뒤 구간, 전체]
                h, b, lf = (list(t.get(k) or []) + [None] * 3 for k in ('hit', 'base', 'lift'))
                desc.append('%s %s %s%s [%s] 뒤 구간 사건의 %s 가 해당(평소 %s, %s배)' % (
                    t.get('name'), {'le': '≤', 'ge': '≥'}.get(t.get('op'), t.get('op')), t.get('thr'), t.get('unit') or '',
                    SS_GRADE.get(t.get('grade'), t.get('grade')), pc(h[1]), pc(b[1]), '—' if num(lf[1]) is None else lf[1]))
            add('samsung|%s|%s' % (fam, dr), '%s %s(%s) 앞 조건' % ('②③④'[i], dname, fname), '으뜸 조건이 뒤 구간 사건에도 잦았나', n,
                '사건 %d건(앞 %s · 뒤 %s) · %s' % (n, ev.get('disc'), ev.get('val'), ' / '.join(desc) or '통과·관찰 조건 없음'),
                '으뜸 조건 %d개' % len(tops))
    return out


def collect(root):
    """여러 판의 기록과 그날 시장 움직임(코스피200 고가·저가·종가 %, 예측 검증단 기록)을 돌려준다."""
    recs, market, errors = [], {}, []
    try:
        recs, market = _reach(root)
    except Exception as e:
        errors.append('장중 도달 확률 기록을 읽지 못함: %s' % str(e)[:120])
    for name, fn in (('통합 결론', _verdict), ('선물옵션', _fo), ('모의투자', _paper), ('태양·그림자', _lead), ('종목 패턴', _stockpat), ('매물대', _vp), ('돈의 흐름', _money), ('AI 경고판', _ai), ('삼성전자 분석창', _samsung)):
        try:
            recs += fn(root)
        except Exception as e:                            # 한 판을 못 읽어도 나머지는 계속
            errors.append('%s 기록을 읽지 못함: %s' % (name, str(e)[:120]))
    return recs, market, errors

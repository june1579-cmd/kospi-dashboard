# -*- coding: utf-8 -*-
"""ops/boards.py — 총괄 웹판 '판별 용도·성적' 칸 자료(2026-12-11 사용자 요청).

사용자 요청: "대시보드 각각 의미를 분석하고 용도를 정리해서 개선점을 찾고, 수정·업그레이드 에이전트가 잘 돌아가고 있는지 평가"
— 보고는 '총괄 웹판에 칸 추가(매일 자동 갱신)'로 받기로 함. 평가 기준은 '처리·효과'(넘긴 일이 끝나고 판 성적이 실제로 좋아졌나).

무엇을 하나
  ① 판마다: ops/hub/boards_meta.json(손으로 쓴 용도) + 판의 자료 파일에서 읽은 검증 상태·핵심 숫자·자료 시각
  ② 모의투자 연구소가 그 판의 신호를 실제 당일 거래로 옮겼을 때의 결과(docs/paper/data/paper.json · paper/ledger/live.csv)
  ③ 에이전트마다 처리(넘긴 일이 끝났나)·효과(판 성적이 좋아졌나): ops/upgrade_queue.json · ops/followups.json(효과 확인 장부) · judge/ · docs/research · paper/
     · 2026-12-24 사용자 승인 U-1224-10·11 로 고침: 사용자가 멈춰 둔 것(on_hold)은 기다림에서 뺌 · 모의투자 '처리'는 최근 14일 기록과 끝난 비율로 ·
       업그레이드·수리 '효과'는 정한 날에 확인한 장부로(기록 글귀는 참고) · 갱신 없는 claude.ai 판을 실제로 셈 · 줄 3개 더함(AI 경고판 수집·자료 수집 현황·총괄 요약)
  ④ 판 정리안(대기열에서 tag 가 '판별 용도·성적' 인 항목 — 승인은 사용자가 대화에서)
  → docs/ops/data/boards.json

부르는 곳: 워크플로 ops-audit(매일 07:17 + 업그레이드 에이전트가 부를 때)의 한 단계. 실패해도 점검은 그대로 끝난다.
읽기만 한다 — 판의 계산·자료는 바꾸지 않는다. 표준 라이브러리만. KRX·한국투자·카카오톡·비밀값 없음.
숫자를 지어내지 않는다 — 파일이 없거나 칸이 없으면 '확인 불가'.
시험: python3 ops/boards.py --out /tmp/boards.json
"""
import argparse, csv, json, os, re, statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def P(*a):
    return os.path.join(ROOT, *a)


def jload(*a):
    try:
        with open(P(*a), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def csv_rows(*a):
    try:
        with open(P(*a), encoding='utf-8') as f:
            return list(csv.DictReader(f))
    except Exception:
        return None


def txt(*a):
    try:
        with open(P(*a), encoding='utf-8') as f:
            return f.read()
    except Exception:
        return None


def fnum(v, nd=1, sign=False):
    try:
        x = float(v)
    except Exception:
        return '—'
    return (f'{x:+.{nd}f}' if sign else f'{x:.{nd}f}')


def pct(a, b):
    return f'{100 * a / b:.0f}%' if b else '—'


def parse_t(s):
    """'2026-12-11 06:32 KST' · '2026-12-11T10:29:30+09:00' · '2026-12-11 08:38' → aware datetime(KST)."""
    if not s:
        return None
    s = str(s).replace('KST', '').strip()
    for fmt in ('%Y-%m-%dT%H:%M:%S%z', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d', '%Y%m%d'):
        try:
            d = datetime.strptime(s[:25], fmt)
            return d.astimezone(KST) if d.tzinfo else d.replace(tzinfo=KST)
        except Exception:
            continue
    return None


def tstr(d):
    return d.strftime('%Y-%m-%d %H:%M') if d else None


NOW = datetime.now(KST)


def last_commit(path):
    """GitHub API 로 그 파일을 마지막으로 바꾼 커밋 시각(KST). 토큰(GH_TOKEN·GITHUB_TOKEN)이 없거나 실패하면 None — 추정하지 않음."""
    import urllib.request
    repo = os.environ.get('GITHUB_REPOSITORY', 'june1579-cmd/kospi-dashboard')
    tok = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
    req = urllib.request.Request(f'https://api.github.com/repos/{repo}/commits?path={path}&per_page=1', headers={'Accept': 'application/vnd.github+json', **({'Authorization': f'Bearer {tok}'} if tok else {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            js = json.load(r)
        return parse_t(js[0]['commit']['committer']['date'].replace('Z', '+0000')) if js else None
    except Exception:
        return None


STALE_H = 30   # 거래일 시간으로 이만큼 지나면 '갱신 안 됨'(요일과 관계없이 하나)


def trading_hours(a, b):
    """a 부터 b 까지 시간 가운데 거래일(토·일·KRX 휴장일이 아닌 날, 한국 날짜 00~24시)에 든 시간만 — 2027-01-01 업그레이드 요청 U-0101-3.
    ops/audit.py 의 trading_hours() 와 같은 식. 불러 쓰지 않는 까닭: audit.py 는 yaml·croniter 를 읽는데 이 파일(과 이 파일을 읽는 effects.py)은 표준 라이브러리만 쓴다.
    휴장일 표를 못 읽으면 평일을 모두 거래일로 본다."""
    hol = set((jload('pkg', 'holidays_kr.json') or {}).get('holidays') or [])
    a, b = a.astimezone(KST), b.astimezone(KST)
    sec = 0.0
    s = a.replace(hour=0, minute=0, second=0, microsecond=0)
    while s <= b:
        e = s + timedelta(days=1)
        if s.weekday() < 5 and s.date().isoformat() not in hol:
            sec += max(0.0, (min(b, e) - max(a, s)).total_seconds())
        s = e
    return sec / 3600


def mk(grade, facts=None, flags=None, fresh=None, src=None):
    return dict(grade=grade, facts=facts or [], flags=flags or [], fresh=tstr(fresh) if isinstance(fresh, datetime) else fresh, src=src or [])


# ---------------------------------------------------------------- 판별 검증 상태
def b_verdict():
    V = jload('docs', 'verdict', 'data', 'verdict.json')
    if not V:
        return mk('확인 불가', flags=['docs/verdict/data/verdict.json 없음'])
    facts, flags = [], []
    T = V.get('targets', {})
    passed = []
    for tk, nm in (('kospi', '코스피'), ('k200', '코스피200'), ('kosdaq', '코스닥')):
        hz = (T.get(tk) or {}).get('h') or []
        ok = [h['h'] for h in hz if h.get('grade') == '통과']
        if ok:
            passed.append(f"{nm} {','.join(str(x) for x in ok)}일")
        if tk == 'kospi' and hz:
            ho = hz[0].get('honest') or {}
            facts.append(['1거래일 방향(정직한 시험)', f"코스피 적중 {fnum(ho.get('acc'))}% · 기준 {fnum(ho.get('acc_base'))}% · {ho.get('n', '—')}일"])
    facts.append(['통과한 지평', ' · '.join(passed) + ' (나머지는 관찰·기준선)' if passed else '없음'])
    # 실제로 무게를 받는 판(코스피 1거래일)
    w = []
    for s in V.get('sources', []):
        o = ((s.get('by') or {}).get('kospi') or {}).get('1') or {}
        if (o.get('w') or 0) > 0:
            w.append((o['w'], s['name']))
    w.sort(reverse=True)
    facts.append(['무게를 받는 판(코스피 1일)', ' · '.join(f'{n} {x:.2f}' for x, n in w) if w else '없음(기준선)'])
    zero = [s['name'] for s in V.get('sources', []) if str(s.get('board', '')).startswith('코스피 대시보드') and not s.get('on')
            and all(((s.get('by') or {}).get('kospi') or {}).get(k, {}).get('w', 0) in (0, None) for k in ((s.get('by') or {}).get('kospi') or {}))]
    # 실전 기록: 아침 판 1거래일(같은 기준일은 마지막 값)
    rows = ((V.get('log') or {}).get('rows')) or []
    for tk, nm in (('kospi', '코스피'), ('k200', '코스피200')):
        last = {}
        for r in rows:
            if r.get('target') == tk and r.get('h') == 1 and str(r.get('stage', '')).startswith('아침') and r.get('hit') is not None:
                last[r['base_date']] = r
        if last:
            n = len(last); k = sum(1 for r in last.values() if r.get('hit'))
            facts.append([f'실전 기록 · {nm} 아침 1일', f'{n}일 중 {k}번 맞음' + (' — 표본 작음' if n < 20 else '')])
    grade = '일부 통과' if passed else '관찰'
    return mk(grade, facts, flags, parse_t(V.get('built')), ['docs/verdict/data/verdict.json']) | {'zero_kospi': zero}


def b_fo():
    T = jload('docs', 'fo', 'data', 'tables.json')
    if not T:
        return mk('확인 불가', flags=['docs/fo/data/tables.json 없음'])
    facts, flags = [], []
    va = T.get('valid') or []
    ok = [v for v in va if v.get('verdict') == '통과']
    facts.append(['보류 구간 시험', f"{len(ok)}/{len(va)} 통과"])
    best = {}
    for v in ok:
        k = (v['tname'], v['h'])
        if k not in best or (v.get('acc_hold') or 0) > (best[k].get('acc_hold') or 0):
            best[k] = v
    for (tn, h), v in sorted(best.items()):
        facts.append([f'{tn} {h}거래일 방향', f"적중 {fnum(v.get('acc_hold'))}% · 기준 {fnum(v.get('acc_base'))}% · {v.get('n_hold')}일"])
    st = {s['id']: s for s in T.get('score_stats') or []}
    b = st.get('k200_b250')
    if b:
        facts.append(['코스피200 아침 예측(250일)', f"고가 범위 안 {fnum(b.get('h_cov'))}% · 저가 {fnum(b.get('l_cov'))}% · 저가 치우침 {fnum(b.get('l_bias'), 1, True)}%"])
        if (b.get('l_bias') or 0) < -0.3:
            flags.append('예상 저점이 실제보다 얕음(실제 저점이 더 낮게 나옴) — 도전자 J-1211-C2')
    lv = st.get('k200_live')
    if lv:
        facts.append(['실전 기록 · 코스피200 아침', f"{lv.get('dir_n')}일 중 {lv.get('dir_k')}번 맞음" + (' — 표본 작음' if (lv.get('dir_n') or 0) < 20 else '')])
    made = max([parse_t(x.get('made')) for x in (T.get('score_next') or []) if x.get('made')] or [None], key=lambda d: d or datetime.min.replace(tzinfo=KST))
    grade = '일부 통과' if ok else '미달'
    return mk(grade, facts, flags, made, ['docs/fo/data/tables.json'])


def b_reach():
    E = jload('docs', 'reach', 'data', 'eval.json')
    if not E:
        return mk('확인 불가', flags=['docs/reach/data/eval.json 없음'])
    facts, flags = [], []
    lab = {'pre': '06:50판', 'fo': '08:50판', 'post': '09:10판', 'eve': '16:20판'}
    agg = defaultdict(lambda: [0, 0])
    for r in E.get('results') or []:
        a = agg[r.get('time')]; a[1] += 1; a[0] += 1 if r.get('passed') else 0
    tot_p = sum(a[0] for a in agg.values()); tot = sum(a[1] for a in agg.values())
    facts.append(['장 전·초반 판 시험(2016~ 두 구간)', ' · '.join(f"{lab.get(k, k)} {a[0]}/{a[1]}" for k, a in sorted(agg.items(), key=lambda x: list(lab).index(x[0]) if x[0] in lab else 9))])
    EI = jload('docs', 'reach', 'data', 'eval_intra.json')
    if EI:
        gs = Counter(str(r.get('grade', '')).split(' · ')[0] for r in EI.get('results') or [])
        facts.append(['장중 새 판(이력 1년)', (f"{sum(gs.values())}칸 모두 {next(iter(gs))}" if len(gs) == 1 else ' · '.join(f'{k} {v}' for k, v in gs.items())) if gs else '—'])
    J = jload('docs', 'judge', 'data', 'daily.json')
    if J:
        bs = J.get('boards') or {}
        cov = [f"{v.get('label')} {fnum(v.get('cover'), 0)}%({v.get('n')}일)" for k, v in bs.items() if k in ('pre', 'post', 'eve', 'b0850')]
        if cov:
            facts.append(['실전 80% 범위 적중(검증단)', ' · '.join(cov)])
        low = [v.get('label') for k, v in bs.items() if (v.get('cover') or 100) < 70 and (v.get('n') or 0) >= 5]
        if low:
            flags.append('80% 범위가 좁게 나옴: ' + '·'.join(low) + ' — 범위 자동 보정(J-1203-5) 그림자 시험 중')
    fr = [parse_t((jload('docs', 'reach', 'data', f + '.json') or {}).get('built')) for f in ('pre', 'post', 'eve')]
    fr = max([d for d in fr if d] or [None], key=lambda d: d or datetime.min.replace(tzinfo=KST))
    grade = '통과' if tot and tot_p / tot >= 0.75 else ('일부 통과' if tot_p else '미달')
    return mk(grade, facts, flags, fr, ['docs/reach/data/eval.json', 'docs/reach/data/eval_intra.json', 'docs/judge/data/daily.json'])


def b_kospi():
    facts, flags = [], []
    qm = csv_rows('out', 'q_models.csv') or []
    auc = {(r['target'], r['model']): r.get('auc') for r in qm}
    if qm:
        facts.append(['위험 판별(걷기 검증)', f"5일 안 급락·청산 AUC {fnum(auc.get(('5일 내 급락·청산', '부스팅')), 2)} · 10일 상승 AUC {fnum(auc.get(('10일 상승', '부스팅')), 2)} (0.5 = 동전)"])
    V = jload('docs', 'verdict', 'data', 'verdict.json')
    if V:
        src = [s for s in V.get('sources', []) if str(s.get('board', '')).startswith('코스피 대시보드') and not s.get('on')
               and any(((o or {}).get('n') or 0) > 0 for o in ((s.get('by') or {}).get('kospi') or {}).values())]
        withw = [s['name'] for s in src if any((o or {}).get('w', 0) for o in ((s.get('by') or {}).get('kospi') or {}).values())]
        facts.append(['방향(통합 결론 채점)', f"판 {len(src)}개 중 무게 받는 것 {len(withw)}개(1~10거래일)"])
    fw = txt('report', 'forward.md') or ''
    m = re.search(r'갈래 A 등록 (\d+)개\(통과 (\d+)\) 갈래 B 등록 (\d+)개\(통과 (\d+)\)', fw)
    if m:
        facts.append(['연구소 기준 통과 조합', f"{int(m.group(2)) + int(m.group(4))}개(과거 시험) — 실전 성적은 아직 없음"])
    fr = csv_rows('out', 'fwd.csv') or []
    sig = [r for r in fr if r.get('kind') == 'row' and r.get('src') == '대시보드' and not r.get('status', '').startswith('취소')]
    if fr:
        facts.append(['알림 나간 매매 신호', f"{len(sig)}건" + (' — 20건 미만이라 판단 보류' if len(sig) < 20 else '')])
    isc = csv_rows('docs', 'data', 'ind_scores.csv') or []
    last = max([r['date'] for r in isc if (r.get('trade_score') or '').strip()] or [''])
    if last:
        age = (NOW.date() - datetime.strptime(last, '%Y-%m-%d').date()).days
        if age > 7:
            try: marked = 'id="ind-stale"' in open(os.path.join(ROOT, 'docs', 'page.html'), encoding='utf-8').read()
            except Exception: marked = False
            flags.append(f'선행 지표 칸(지표 매매·위험 점수)이 {last} 뒤 멈춤 — {age}일째 그대로' + (' · 화면에 멈춤 표시함(U-1211-8), 계산 되살리기는 사용자 결정 대기' if marked else ''))
    M = jload('docs', 'meta.json') or {}
    grade = '일부 통과' if m and (int(m.group(2)) + int(m.group(4))) > 0 else '관찰'
    return mk(grade, facts, flags, parse_t(M.get('built_at')), ['out/q_models.csv', 'docs/verdict/data/verdict.json', 'report/forward.md', 'out/fwd.csv', 'docs/data/ind_scores.csv'])


def b_money():
    D = jload('docs', 'money', 'data', 'money.json')
    if not D:
        return mk('확인 불가', flags=['docs/money/data/money.json 없음'])
    ao = D.get('asof')
    nm = {'market': '시세', 'flows': '투자자별', 'kofia': '금투협', 'foreign': '외국인 보유', 'funds': '펀드'}
    ao = ' · '.join(f"{nm.get(k, k)} {v}" for k, v in ao.items() if v) if isinstance(ao, dict) else str(ao or '—')
    sc = D.get('score') if isinstance(D.get('score'), dict) else None
    if sc and sc.get('grade'):
        # 2026-12-15 U-1215-1: 연구소 편입(U-1211-12) 뒤 money.json 의 score 를 그대로 읽음 — 등급을 새로 매기지 않는다
        facts = []
        for r in sc.get('rows') or []:
            if not r.get('main'):
                continue
            a = r.get('all') or {}
            n = a.get('n')
            ns = f'{n:,}' if isinstance(n, int) else '—'
            facts.append(['채점', f"{r.get('target_ko', '—')} {fnum(a.get('hit'))}% vs 기준선 {fnum(a.get('base_hit'))}%({ns}일)"])
        if not facts:
            facts = [['채점', '확인 불가']]
        facts.append(['자료 기준일', ao])
        return mk(sc['grade'], facts, [], parse_t(D.get('built')), ['docs/money/data/money.json'])
    facts = [['채점', '없음 — 무엇을 맞히는 판인지 정해야 함(연구소 3단계)'], ['자료 기준일', ao]]
    return mk('채점 없음', facts, [], parse_t(D.get('built')), ['docs/money/data/money.json'])


def b_vp():
    D = jload('docs', 'vp', 'data', 'vp.json')
    if not D:
        return mk('확인 불가', flags=['docs/vp/data/vp.json 없음'])
    c = D.get('counts') or {}
    s = Counter()
    for tf in c.values():
        for k, v in tf.items():
            s[k] += v
    facts = [['이론', f"{len(D.get('theories') or [])}개 · 시험 {sum(s.values()):,}건"],
             ['통과 · 관찰 · 미달', f"{s.get('통과', 0)} · {s.get('관찰', 0)} · {s.get('미달', 0) + s.get('자료 부족', 0)}"]]
    flags = []
    if sum(s.values()) > 500 and not s.get('통과'):
        flags.append('시험이 많을수록 우연히 좋아 보이는 것도 늘어남(다중 시험) — 미리 정한 몇 개 이론으로 줄이는 안 제안')
    grade = '일부 통과' if s.get('통과') else ('관찰' if s.get('관찰') else '미달')
    return mk(grade, facts, flags, parse_t(D.get('built')), ['docs/vp/data/vp.json'])


def b_ai():
    ind = jload('docs', 'ai', 'data', 'indicators.json') or []
    runs = jload('docs', 'ai', 'data', 'runs.json') or []
    c = Counter(x.get('stage') for x in ind)
    fr = parse_t(runs[-1].get('at')) if runs else None
    S = jload('docs', 'ai', 'data', 'score.json')
    if isinstance(S, dict) and S.get('grade'):
        # 2026-12-15 U-1215-1: 연구소 편입(U-1211-12) 뒤 score.json 을 그대로 읽음 — 등급을 새로 매기지 않는다
        sd = (S.get('sox') or {}).get('signal_days_done')
        facts = [['지금 단계', ' · '.join(f'{k} {c.get(k, 0)}' for k in ('경고', '주의', '정상'))],
                 ['채점', f"{(S.get('task') or '—')[:40]} · 끝난 신호 날 {sd if sd is not None else '—'}"]]
        return mk(S['grade'], facts, [], fr, ['docs/ai/data/indicators.json', 'docs/ai/data/runs.json', 'docs/ai/data/score.json'])
    facts = [['지금 단계', ' · '.join(f'{k} {c.get(k, 0)}' for k in ('경고', '주의', '정상'))], ['채점', '없음 — 무엇을 미리 알려 주는지 정해야 함(연구소 3단계)']]
    return mk('채점 없음', facts, [], fr, ['docs/ai/data/indicators.json', 'docs/ai/data/runs.json'])


def b_theme():
    D = jload('docs', 'theme', 'data', 'theme.json')
    if not D:
        return mk('확인 불가', flags=['docs/theme/data/theme.json 없음'])
    sc = ((D.get('score') or {}).get('days')) or []
    b30 = [x.get('brier30') for x in sc[-5:] if x.get('brier30') is not None]
    facts = [['강세 유지 확률 채점', f"최근 {len(b30)}일 30분 뒤 Brier 평균 {statistics.mean(b30):.3f}" if b30 else '—'],
             ['기준선 비교', '없음 — 통과 기준을 정해야 함'],
             ['유지 확률에 쓴 날', f"{(D.get('surv') or {}).get('days', '—')}일"]]
    return mk('관찰', facts, [], parse_t(D.get('asof')), ['docs/theme/data/theme.json'])


def b_lead():
    D = jload('docs', 'lead', 'data', 'lead.json')
    if not D:
        return mk('확인 불가', flags=['docs/lead/data/lead.json 없음'])
    d = D.get('data') or {}
    g = Counter(s.get('grade') for s in D.get('signals') or [])
    facts = [['신호', ' · '.join(f'{k} {v}' for k, v in g.most_common()) or '—'],
             ['과거 검증 자료', f"{d.get('days', '—')}일 ({d.get('first', '')}~{d.get('last', '')})"]]
    flags = []
    if d.get('last'):
        age = (NOW.date() - datetime.strptime(str(d['last']), '%Y%m%d').date()).days
        if age > 30:
            flags.append(f"과거 검증 자료가 {d['last'][:4]}-{d['last'][4:6]}-{d['last'][6:]} 에서 멈춤({age}일 전)")
    grade = '일부 통과' if g.get('통과') else ('관찰' if g.get('관찰') else '미달')
    return mk(grade, facts, flags, parse_t(D.get('built')), ['docs/lead/data/lead.json'])


def b_stockpat():
    D = jload('docs', 'stockpat', 'data', 'stockpat.json')
    if not D:
        return mk('확인 불가', flags=['docs/stockpat/data/stockpat.json 없음'])
    G = D.get('grades') or {}
    facts = [['방향 확률 등급', ' · '.join(f"{h}일 {g.get('grade')}" for h, g in G.items())]]
    g1 = G.get('1') or {}
    if g1:
        facts.append(['1거래일', f"적중 {fnum(100 * (g1.get('acc') or 0))}% · 기준 {fnum(100 * (g1.get('acc_base') or 0))}% · BSS {fnum(100 * (g1.get('bss') or 0), 2, True)}% · {g1.get('n_days')}일"])
    best = '통과' if any(g.get('grade') == '통과' for g in G.values()) else ('관찰' if any(g.get('grade') == '관찰' for g in G.values()) else '미달')
    grade = {'통과': '일부 통과'}.get(best, best)
    return mk(grade, facts, [], parse_t(D.get('built')), ['docs/stockpat/data/stockpat.json'])


def b_samsung():
    """2026-12-27 업그레이드 요청 U-1227-2(사용자 승인): 12/24 에 생긴 판이 평가표에 없어 자료 대조가 빈 값으로 덮인 것(U-1227-1)을 하루 늦게 찾음.
    등급은 판이 스스로 매긴 급락·급등 조건이라 따로 채점하기 전까지 '관찰'. 자료 대조가 다르거나 절반 넘게 비면 표시한다"""
    E, S, V = (jload('docs', 'samsung', 'data', n + '.json') or {} for n in ('ev_summary', 'summary', 'verify'))
    if not E and not S:
        return mk('확인 불가', flags=['docs/samsung/data/summary.json · ev_summary.json 없음'])
    facts = [['급락·급등 조건(판이 스스로 매긴 등급)', f"시험 {E.get('tests', '—')} · 통과 {E.get('pass', '—')} · 관찰 {E.get('watch', '—')}"],
             ['자료 대조', f"맞음 {V.get('ok', '—')} · 다름 {V.get('warn', '—')} · 확인 불가 {V.get('na', '—')}"],
             ['자료 끝 날짜', str(S.get('last_date') or '—')]]
    flags = [] if V else ['자료 대조 파일(verify.json) 없음']
    if V.get('warn'):
        flags.append(f"자료 대조 다름 {V['warn']}")
    if (V.get('na') or 0) > len(V.get('checks') or []) / 2:
        flags.append(f"자료 대조 확인 불가 {V['na']}")
    return mk('관찰', facts, flags, parse_t(S.get('built')), ['docs/samsung/data/ev_summary.json', 'docs/samsung/data/summary.json', 'docs/samsung/data/verify.json'])


def b_stocks():
    md = txt('report', 'list_audit.md') or ''
    facts, grade = [], '관찰'
    m = re.search(r'\|\s*급락 구간\s*\|\s*상위 10\s*\|\s*(\d+)\s*\|\s*([+\-−][\d.]+%p)\s*\|\s*([+\-−][\d.]+%p)\s*\|\s*([\d.]+)%\s*\|\s*(\d+/\d+)', md)
    if m:
        facts.append(['과거 급락기 대조(상위 10)', f"초과수익 가운데 값 {m.group(2)} · 무작위 {m.group(3)} · {m.group(1)}구간 · 시장보다 나은 구간 {m.group(5)}"])
        if float(m.group(4)) < 5:
            grade = '통과'
    A = jload('report', 'list_audit.json') or {}
    facts.append(['앞으로의 급락 채점', '아직 없음(명단을 고정해 두고 다음 급락에서 재야 함)'])
    S = jload('docs', 'stocks', 'stocks.json') or []
    facts.append(['명단', f"{len(S)}종목 · 명단 검증 {str(A.get('made') or '—')[:10]}(주 1회)"])
    return mk(grade, facts, [], last_commit('docs/stocks/stocks.json'), ['report/list_audit.md', 'docs/stocks/stocks.json'])


def b_paper():
    D = jload('docs', 'paper', 'data', 'paper.json')
    if not D:
        return mk('확인 불가', flags=['docs/paper/data/paper.json 없음'])
    g = Counter(a.get('grade') for a in D.get('agents') or [] if a.get('grade') != '견줄 대상')
    lv = D.get('live') or {}
    facts = [['에이전트 등급', ' · '.join(f'{k} {v}' for k, v in g.most_common())],
             ['설정이 바뀐 횟수(통과)', f"{len(D.get('promotions') or [])}번"],
             ['실전(당일 청산, 견줄 대상 뺌)', f"{lv.get('n_main', lv.get('n', '—'))}거래 · 합 {fnum(lv.get('sum'), 2, True)}% · {len(lv.get('by_date') or [])}일"]]
    grade = '일부 통과' if g.get('통과') else '관찰'
    return mk(grade, facts, [], parse_t(D.get('built')), ['docs/paper/data/paper.json'])


def b_judge():
    J = jload('docs', 'judge', 'data', 'daily.json')
    if not J:
        return mk('해당 없음', flags=['docs/judge/data/daily.json 없음'])
    facts = [['장부', f"{J.get('ledger_n', '—')}건 · 실전 {J.get('live_days', '—')}일 (시작 {J.get('ledger_start', '—')})"],
             ['잠금 기준', '그대로' if J.get('lock_ok') else '바뀜 — 자동 반영 멈춤']]
    return mk('해당 없음', facts, [], parse_t(J.get('built')), ['docs/judge/data/daily.json'])


def b_research():
    L = jload('docs', 'research', 'data', 'lab.json')
    if not L:
        return mk('해당 없음', flags=['docs/research/data/lab.json 없음'])
    facts = [['자기 성적표', str((L.get('self') or {}).get('short') or '—')], ['편입된 판', f"{len(L.get('labels') or {})}개"]]
    return mk('해당 없음', facts, list((L.get('built') or {}).get('errors') or []), parse_t((L.get('built') or {}).get('built')), ['docs/research/data/lab.json'])


def b_datahub():
    D = jload('docs', 'datahub', 'data', 'status.json')
    if not D:
        return mk('해당 없음')
    return mk('해당 없음', [['자료', f"{len(D.get('ds') or [])}종(하루 한 번 사본 — 실시간 값은 웹판에서)"]], [], parse_t(D.get('gen')), ['docs/datahub/data/status.json'])


def b_ops():
    L = jload('docs', 'ops', 'data', 'latest.json') or {}
    c = L.get('counts') or {}
    return mk('해당 없음', [['업그레이드 점검', ' · '.join(f'{k} {v}' for k, v in c.items()) or '—']], [], parse_t(L.get('at')), ['docs/ops/data/latest.json'])


def b_watch():
    return mk('해당 없음', [['예측·신호', '내지 않음(보기 화면)']])


def b_lab():
    M = jload('docs', 'lab', 'data', 'meta.json') or {}
    return mk('멈춤', [['마지막 자료', str(M.get('at') or '—')]], [], M.get('at'), ['docs/lab/data/meta.json'])


BOARD_FN = dict(verdict=b_verdict, fo=b_fo, reach=b_reach, kospi=b_kospi, money=b_money, vp=b_vp, ai=b_ai, theme=b_theme, lead=b_lead,
                stockpat=b_stockpat, samsung=b_samsung, stocks=b_stocks, paper=b_paper, judge=b_judge, research=b_research, datahub=b_datahub, ops=b_ops, watch=b_watch, lab=b_lab)

# 모의투자 에이전트의 board 칸 → 판 id
PAPER_BOARD = {'장중 도달 확률': 'reach', '통합 결론': 'verdict', '코스피 대시보드': 'kospi', '연구소': 'lab', '선물옵션': 'fo', '돈의 흐름': 'money',
               '테마 강세': 'theme', '방어종목 명단': 'stocks', '종목 패턴': 'stockpat', 'AI 경고판': 'ai', '태양·그림자': 'lead', '매물대': 'vp'}


def trade_view():
    """판별 '실제 매매로 옮기면' — 모의투자 연구소의 에이전트 등급·실전 장부·피드백."""
    D = jload('docs', 'paper', 'data', 'paper.json') or {}
    led = csv_rows('paper', 'ledger', 'live.csv') or []
    ag2b = {}
    out = defaultdict(lambda: dict(agents=0, grades=Counter(), n=0, sum=0.0, notes=[]))
    for a in D.get('agents') or []:
        b = PAPER_BOARD.get(a.get('board'))
        if not b:
            continue
        ag2b[a.get('id')] = b
        o = out[b]; o['agents'] += 1; o['grades'][a.get('grade')] += 1
    for r in led:
        b = ag2b.get(r.get('agent'))
        if not b:
            continue
        try:
            out[b]['n'] += 1; out[b]['sum'] += float(r.get('net') or 0)
        except Exception:
            pass
    for f in D.get('feedback') or []:
        b = PAPER_BOARD.get(f.get('board'))
        if b:
            out[b]['notes'].append(f"{f.get('name')}: {f.get('n')}거래 적중 {fnum(f.get('hit'))}% · 비용 뒤 평균 {fnum(f.get('mean'), 2, True)}%(시험 구간 {fnum(f.get('test_mean'), 2, True)}%) — {f.get('why')}")
    res = {}
    for b, o in out.items():
        g = ' · '.join(f'{k} {v}' for k, v in o['grades'].most_common())
        line = f"모의 에이전트 {o['agents']}개({g})" + (f" · 실전 {o['n']}거래 합 {o['sum']:+.2f}%" if o['n'] else ' · 실전 거래 없음')
        res[b] = dict(line=line, notes=o['notes'][:3])
    return res


# ---------------------------------------------------------------- 에이전트 처리·효과
def hours(a, b):
    da, db = parse_t(a), parse_t(b)
    return (db - da).total_seconds() / 3600 if da and db else None


# 좋음·보통을 가르는 선(2026-12-24 U-1224-11 ①) — 새로 지은 숫자가 아니라 이 표의 다른 줄이 쓰던 것: 80% = 업그레이드·수리의 끝난 비율, 60% = 연구소가 넘긴 일의 끝난 비율, 90% = 게시 성공 비율, 99% = GitHub 7일 성공률
WIN_DAYS, DAY_MIN, DONE_MIN = 14, 0.8, 0.6
ST_KO = {'done': '끝', 'open': '처리 대기', 'approved': '승인됨', 'in_progress': '진행 중', 'needs_approval': '승인 대기', 'on_hold': '보류', 'failed': '실패', 'rejected': '거절', 'withdrawn': '거둠',
         'ready': '시험 대기', 'waiting': '기다림', 'needs_data': '자료 기다림', 'shadow': '그림자', 'tested_fail': '시험해 탈락', 'tested_pass': '시험 통과', 'passed': '시험 통과', 'adopted': '반영', 'on': '반영',
         'doing': '하는 중', 'dropped': '버림', 'todo': '할 일'}
CLOSED = ('done', 'failed', 'rejected', 'withdrawn', 'tested_fail', 'tested_pass', 'passed', 'adopted', 'on')
EFF_WORDS = ('일부 맞음', '일부 미달', '효과 없음', '확인 불가', '해당 없음', '맞음', '미달')
EFF_NAME = {'일부 맞음': '일부', '일부 미달': '일부', '효과 없음': '미달'}


def ko(cnt):
    return ' · '.join(f'{ST_KO.get(k, k)} {v}' for k, v in cnt)


def eff_word(txt_):
    """확인 글에서 맨 먼저 나오는 판정 낱말. 없으면 짐작하지 않고 '판정 낱말 없음'."""
    hit = sorted((txt_.find(w), -len(w), w) for w in EFF_WORDS if w in txt_)
    return EFF_NAME.get(hit[0][2], hit[0][2]) if hit else '판정 낱말 없음'


def eff_checks(Q, F=None):
    """효과 확인 장부(U-1224-11 ②) — 미리 정한 날에 확인한 결과만 센다. 같은 번호·같은 날은 한 번.
    ① ops/followups.json 에서 결과가 적힌 줄(result · checked) ② 장부에 결과 칸이 없던 때(~12/24) 확인해 그 항목 result 에 "(MM/DD 효과 확인: 맞음 — …)" 로 남긴 것.
    돌려주는 값: ({(번호, 'MM/DD'): 판정}, 아직 확인하지 않은 줄 수, 그 가운데 날짜가 지난 줄 수)"""
    got = {}
    for i in Q:
        r = str(i.get('result') or '')
        for m in re.finditer(r'\((\d{1,2})/(\d{1,2})[^():]{0,20}효과 확인\s*[:：]?\s*', r):
            dep, e = 0, m.start()
            for e in range(m.start(), len(r)):          # 이 괄호가 닫히는 데까지만 읽음
                dep += (r[e] == '(') - (r[e] == ')')
                if dep == 0:
                    break
            got[(str(i.get('id')), f'{int(m.group(1)):02d}/{int(m.group(2)):02d}')] = eff_word(r[m.end():e])
    left = late = 0
    for f in F if F is not None else (jload('ops', 'followups.json') or {}).get('items') or []:
        res, due = str(f.get('result') or '').strip(), str(f.get('due') or '')
        if res:
            d = str(f.get('checked') or due)
            got[(str(f.get('id')), f'{d[5:7]}/{d[8:10]}')] = eff_word(res)
        else:
            left += 1
            late += bool(due) and due < NOW.strftime('%Y-%m-%d')
    return got, left, late


def filer(i):
    """올린 곳(by) — 괄호·덧붙인 말을 뺀 이름."""
    b = re.sub(r'[(·—].*', '', str(i.get('by') or '')).strip()
    return '대화' if b in ('Claude', 'Claude 대화', '대화') else (b or '모름')


def a_upgrade():
    Q = (jload('ops', 'upgrade_queue.json') or {}).get('items') or []
    st = Counter(i.get('status') for i in Q)
    closed = sum(st.get(k, 0) for k in ('done', 'rejected', 'withdrawn', 'failed'))
    dur = defaultdict(list)
    for i in Q:
        if i.get('status') == 'done':
            h = hours(i.get('created'), i.get('updated'))
            if h is not None and h >= 0:
                dur[i.get('risk')].append(h)
    wait = [(NOW - parse_t(i.get('created'))).total_seconds() / 86400 for i in Q if i.get('status') == 'needs_approval' and parse_t(i.get('created'))]
    # 효과 확인: ops/log.md 의 '지난 업그레이드 결과' 줄에서 번호 뒤 글귀
    log = txt('ops', 'log.md') or ''
    seg = defaultdict(list)
    for line in log.split('\n'):
        if '지난 업그레이드 결과' not in line[:40]:
            continue
        pos = [(m.start(), m.group(0)) for m in re.finditer(r'U-\d{4}-\d+', line)]
        for k, (p, i) in enumerate(pos):
            seg[i].append(line[p:pos[k + 1][0] if k + 1 < len(pos) else len(line)])
    eff = Counter()
    for i in Q:
        if i.get('status') != 'done':
            continue
        s = ' '.join(seg.get(i['id'], []))
        if not s:
            eff['점검 메모 없음'] += 1
        elif re.search(r'되돌림 —|효과 없음', s):
            eff['효과 없음'] += 1
        elif re.search(r'효과 확인|효과 유지|해소|통과|성공|정상 작동|줄어|좋아|→ 0|0 →', s):
            eff['효과 확인'] += 1
        else:
            eff['결과 메모만'] += 1   # 숫자·경과는 적었지만 '효과 확인/없음' 판정 문구가 없음(재는 중 포함)
    chk, left, late = eff_checks(Q)
    ec = Counter(chk.values())
    med = lambda xs: f'{statistics.median(xs):.1f}시간' if xs else '—'
    who = defaultdict(lambda: [0, 0])                    # 올린 곳마다 [끝, 올림] — 보류는 뺌
    for i in Q:
        if i.get('status') != 'on_hold':
            who[filer(i)][1] += 1; who[filer(i)][0] += i.get('status') in CLOSED
    handled = [['넘긴 일', f"{len(Q)}건 · 끝 {st.get('done', 0)} · 거둠·거절·실패 {closed - st.get('done', 0)} · 남음 {len(Q) - closed}"],
               ['끝날 때까지(가운데 값)', f"위험 낮음 {med(dur.get('낮음', []))} · 위험 높음 {med(dur.get('높음', []))}(사용자 승인 기다림 포함)"],
               ['승인 기다림', f"{st.get('needs_approval', 0)}건" + (f" · 가장 오래 {max(wait):.1f}일" if wait else '')]]
    if st.get('on_hold'):
        handled.append(['보류(사용자가 멈춰 둠)', f"{st['on_hold']}건 — 기다림으로 세지 않음"])
    handled.append(['올린 곳별 끝난 수(보류 뺌)', ' · '.join(f'{k} {v[0]}/{v[1]}' for k, v in sorted(who.items(), key=lambda x: -x[1][1]))])
    effect = [['정한 날에 확인한 효과(장부)', (' · '.join(f'{k} {ec[k]}' for k in ('맞음', '일부', '미달', '확인 불가', '해당 없음', '판정 낱말 없음') if ec.get(k)) + f' — {sum(ec.values())}번 확인(항목 {len(set(k[0] for k in chk))}건)') if ec else '아직 없음'],
              ['확인할 날이 남은 것', f"{left}건" + (f' · 날짜가 지났는데 결과가 없는 것 {late}건' if late else ' · 밀린 것 0')],
              ['참고 — 점검 기록의 글귀로 본 것', f"확인 {eff.get('효과 확인', 0)} · 결과 메모만 {eff.get('결과 메모만', 0)} · 효과 없음 {eff.get('효과 없음', 0)} · 메모 없음 {eff.get('점검 메모 없음', 0)}"],
              ['판 성적 효과', '해당 없음 — 운영만 봄(예측 성적은 예측 검증단 몫)']]
    proc = '좋음' if len(Q) and closed / len(Q) >= 0.8 and (not wait or max(wait) <= 7) else '보통'
    efg = '운영 확인' if ec.get('맞음') and ec.get('미달', 0) < ec['맞음'] else '재는 중'      # 판정은 장부로만(글귀는 참고)
    return dict(proc=proc, effect=efg, handled=handled, eff=effect)


def a_judge():
    Q = (jload('judge', 'queue.json') or {}).get('items') or []
    st = Counter(i.get('status') for i in Q)
    J = jload('docs', 'judge', 'data', 'daily.json') or {}
    S = jload('judge', 'state.json') or {}
    C = jload('judge', 'criteria.json') or {}
    on = [k for k, v in (S.get('stabilizer') or {}).items() if v.get('status') == 'on'] + (['범위 자동 보정'] if (S.get('aci') or {}).get('status') == 'on' else [])
    sh = []
    for k, v in (J.get('shadow') or {}).items():
        if v.get('status') == 'shadow':
            sh.append(f"{v.get('board')} 완충 {v.get('n_live')}/{(C.get('promotion') or {}).get('min_live_days', 10)}일 Brier {fnum(v.get('diff_pct'), 1, True)}%")
    a = J.get('aci_state') or {}
    if a.get('status') == 'shadow':
        sh.append(f"범위 자동 보정 {a.get('n_live')}/{(C.get('aci') or {}).get('min_live_days', 20)}일 범위 점수 {fnum(a.get('diff_pct'), 1, True)}%")
    tested = st.get('tested_fail', 0) + st.get('shadow', 0) + st.get('passed', 0) + st.get('on', 0)
    handled = [['도전자', f"{len(Q)}건 · 시험해 탈락 {st.get('tested_fail', 0)} · 그림자 {st.get('shadow', 0)} · 자료 기다림 {st.get('needs_data', 0)} · 대기 {st.get('waiting', 0)}"],
               ['그림자 시험', ' / '.join(sh) or '없음']]
    effect = [['판에 반영된 개선', f"{len(on)}건" + (f" ({', '.join(on)})" if on else ' — 그림자 시험이 기준 날 수를 채우면 자동 반영')]]
    proc = '좋음' if tested >= max(1, (len(Q) - st.get('needs_data', 0)) // 2) else '보통'
    efg = '반영됨' if on else ('재는 중' if sh else '아직 없음')
    return dict(proc=proc, effect=efg, handled=handled, eff=effect)


def a_lab():
    L = jload('docs', 'research', 'data', 'lab.json') or {}
    s = L.get('self') or {}
    h = s.get('handoffs') or {}
    reg = Counter(r.get('verdict') for r in L.get('registry') or [])
    handled = [['넘긴 일', f"{h.get('n', 0)}건 · " + ' · '.join(f'{k} {v}' for k, v in (h.get('states') or {}).items()) + f" · 묻힘 {len(h.get('buried') or [])}"],
               ['실험 가지', f"{sum(reg.values())}개 · " + ' · '.join(f"{ {'held': '통과·보류', 'fail': '탈락', 'needs_approval': '승인 필요', 'promoted': '반영', 'rolled_back': '되돌림'}.get(k, k)} {v}" for k, v in reg.items())]]
    effect = [['고친 뒤 판 성적', str(s.get('short') or '—')]]
    done = (h.get('states') or {}).get('끝', 0)
    proc = '좋음' if h.get('n') and done / h['n'] >= 0.6 and not h.get('buried') else '보통'
    m = re.search(r'나아짐 (\d+)/잰 것 (\d+)', str(s.get('short') or ''))
    efg = '확인됨' if m and int(m.group(1)) > 0 else ('재는 중' if m and int(m.group(2)) == 0 else '아직 없음')
    return dict(proc=proc, effect=efg, handled=handled, eff=effect)


def a_paper():
    D = jload('docs', 'paper', 'data', 'paper.json') or {}
    log = jload('paper', 'research', 'log.json') or []
    log = log.get('items', log) if isinstance(log, dict) else log
    bl = jload('paper', 'research', 'backlog.json') or []
    bl = bl.get('items', bl) if isinstance(bl, dict) else bl
    bst = Counter(i.get('status') for i in bl)
    JQ = (jload('judge', 'queue.json') or {}).get('items') or []
    UQ = (jload('ops', 'upgrade_queue.json') or {}).get('items') or []
    mine = [i for i in JQ if '모의투자' in str(i.get('by', ''))] + [i for i in UQ if '모의투자' in str(i.get('by', ''))]
    mst = Counter(i.get('status') for i in mine)
    days = {str(r.get('date') or '')[:10] for r in log}
    have = sum((NOW - timedelta(days=k)).strftime('%Y-%m-%d') in days for k in range(1, WIN_DAYS + 1))      # 매일 21:37 에 도는 일이라 어제까지 14일
    act = [i for i in mine if i.get('status') != 'on_hold']
    fin = sum(i.get('status') in CLOSED for i in act)
    need = -(-WIN_DAYS * DAY_MIN // 1)
    handled = [[f'최근 {WIN_DAYS}일 연구 기록', f'{have}/{WIN_DAYS}일 (좋음 = {need:.0f}일 이상)'],
               ['다른 에이전트에 넘긴 것', f"{len(mine)}건 · {ko(mst.items())} — 끝난 비율 {pct(fin, len(act))}(보류 뺌, 좋음 = {DONE_MIN:.0%} 이상)" if mine else '0건'],
               ['쌓인 연구', f"기록 {len(log)}건 · 연구 줄 {len(bl)}개({ko(bst.most_common())})"]]
    effect = [['설정이 바뀐 횟수(잠금 기준 통과)', f"{len(D.get('promotions') or [])}번"],
              ['가장 큰 발견', '판들의 방향 힘은 밤사이 갭에 들어 있어 장중 당일 거래로는 비용을 넘지 못함(16:20·09:10판, 통합 결론 등)']]
    proc = '좋음' if have >= need and (not act or fin / len(act) >= DONE_MIN) else '보통'
    efg = '반영됨' if D.get('promotions') else '아직 없음'
    return dict(proc=proc, effect=efg, handled=handled, eff=effect)


def a_publish():
    C = (jload('docs', 'ops', 'data', 'claude_tasks.json') or {}).get('tasks') or []
    pub = [t for t in C if t.get('enabled') and re.search(r'갱신|게시|통합 명단|쌓기|넓히기', t.get('name', '')) and '대체 실행' not in t.get('name', '')]
    ok = [t for t in pub if t.get('last_status') == 'ROUTINE_RUN_STATUS_SUCCEEDED']
    fail = [t for t in pub if 'FAILED' in str(t.get('last_status'))]
    lim = [t['name'] for t in pub if 'USAGE_LIMIT' in str(t.get('failure_reason')) or ('FAILED' in str(t.get('last_status')) and 'fable' in str(t.get('model')))]
    # claude.ai 판마다 올리는 예약이 실제로 켜져 있는지(ops/systems.json 의 claude_boards — task 는 예약 이름에 든 글, saved 는 지금 값은 웹판이 맡고 claude.ai 에는 저장된 값만 두는 판)
    bs = [b for s_ in (jload('ops', 'systems.json') or {}).get('systems') or [] for b in s_.get('claude_boards') or []]
    saved = [b['t'] for b in bs if b.get('saved')]
    auto = [b for b in bs if not b.get('saved')]
    none = [b['t'] for b in auto if not any(t.get('enabled') and b.get('task') and b['task'] in t.get('name', '') and '대체 실행' not in t.get('name', '') for t in C)]
    handled = [['게시 작업', f"{len(pub)}개 · 마지막 실행 성공 {len(ok)} · 실패 {len(fail)} · 기록 없음 {len(pub) - len(ok) - len(fail)}"],
               ['claude.ai 판', f"{len(bs)}개 · 자동 갱신 {len(auto) - len(none)} · 저장된 값으로 두는 판 {len(saved)}({' · '.join(saved)} — 지금 값은 웹판)" if bs else '확인 불가 — ops/systems.json 에 목록 없음']]
    effect = [['사용량 한도 실패', ' · '.join(lim) if lim else '없음'],
              ['올리는 예약이 없는 판', (' · '.join(none) if none else '없음') if bs and C else '확인 불가']]
    proc = '좋음' if pub and len(ok) / len(pub) >= 0.9 else '보통'
    return dict(proc=proc, effect='해당 없음', handled=handled, eff=effect)


def a_watchdog():
    A = jload('docs', 'ops', 'data', 'audit_7d.json') or {}
    s = A.get('summary') or {}
    R = jload('state', 'repair_request.json') or {}
    wd = txt('report', 'watchdog.md') or ''
    handled = [['7일 GitHub 실행', f"{s.get('completed', '—')}번 · 성공 {s.get('success_rate', '—')}% · 실패 {s.get('failures', '—')}"],
               ['감시가 연 문제', '없음' if '열린 문제 없음' in wd else '있음 — report/watchdog.md'],
               ['수리 요청(열림)', f"{len(R.get('open') or [])}건"]]
    return dict(proc='좋음' if (s.get('success_rate') or 0) >= 99 else '보통', effect='해당 없음', handled=handled, eff=[])


def a_aiboard():
    """AI 경고판 수집(Claude 예약) — 최근 7일 예약 실행 수 / 기대 수. 기대 수는 켜진 예약의 시각 칸 수에서 셈."""
    R = jload('docs', 'ai', 'data', 'runs.json') or []
    C = (jload('docs', 'ops', 'data', 'claude_tasks.json') or {}).get('tasks') or []
    per = 0
    for t in C:
        f = str(t.get('cron') or '').replace('CRON_TZ=Asia/Seoul', '').split()
        if t.get('enabled') and 'AI 선행지표 경고판' in t.get('name', '') and len(f) == 5:
            per += len(f[0].split(',')) * len(f[1].split(','))
    win = [(NOW - timedelta(days=k)).strftime('%Y-%m-%d') for k in range(1, 8)]
    mine = [r for r in R if str(r.get('by') or '').startswith('Claude 예약 작업') and str(r.get('at'))[:10] in win]
    n = Counter(str(r.get('at'))[:10] for r in mine)
    got, want = sum(min(n[d], per) for d in win), per * 7
    unv = sum(str(r.get('unverified') or '없음').strip() not in ('없음', '') for r in mine)
    b = b_ai()
    handled = [['최근 7일 예약 실행', f"{got}/{want}번 · 덜 돈 날 {sum(n[d] < per for d in win)}일" if per else '확인 불가 — 예약 목록에서 찾지 못함'],
               ['확인하지 못해 적어 둔 것이 있던 실행', f"{unv}번(확인 안 된 소식·숫자는 올리지 않음)"]]
    effect = [['경고가 맞았나', f"{b['grade']} — " + ' · '.join(str(f[1]) for f in b['facts'] if f[0] == '채점')]]
    proc = '확인 불가' if not per else '좋음' if got / want >= 0.9 else '보통'
    efg = {'통과': '확인됨', '일부 통과': '확인됨', '미달': '아직 없음', '확인 불가': '확인 불가'}.get(b['grade'], '재는 중')
    return dict(proc=proc, effect=efg, handled=handled, eff=effect)


def gh_job(name):
    """GitHub 작업 하나로 된 조직 — 7일 성공률(운영 점검 숫자 audit_7d.json). 새 실행이 앞 실행을 밀어낸 취소는 뺀 값."""
    A = jload('docs', 'ops', 'data', 'audit_7d.json') or {}
    w = next((x for x in A.get('workflows') or [] if x.get('name') == name), None)
    if not w or not w.get('completed'):
        return dict(proc='확인 불가', effect='확인 불가', handled=[['7일 GitHub 실행', '확인 불가 — audit_7d.json 에 없음']], eff=[])
    handled = [['7일 GitHub 실행', f"{w['completed']}번 · 성공 {w.get('success_rate')}% · 실패 {w['completed'] - (w.get('success') or 0)}"],
               ['마지막 성공', str(w.get('last_success') or '—')]]
    return dict(proc='좋음' if (w.get('success_rate') or 0) >= 99 else '보통', effect='해당 없음', handled=handled, eff=[])


AGENT_FN = dict(upgrade=a_upgrade, judge=a_judge, lab=a_lab, paper=a_paper, aiboard=a_aiboard, publish=a_publish, watchdog=a_watchdog,
                datahub=lambda: gh_job('datahub'), hub=lambda: gh_job('ops-hub'))


def proposals():
    Q = (jload('ops', 'upgrade_queue.json') or {}).get('items') or []
    JQ = (jload('judge', 'queue.json') or {}).get('items') or []
    out = []
    for i in Q:
        if i.get('tag') == '판별 용도·성적':
            out.append(dict(id=i['id'], title=i.get('title'), status=i.get('status'), risk=i.get('risk'), system=i.get('system'), where='ops/upgrade_queue.json'))
    for i in JQ:
        if i.get('tag') == '판별 용도·성적':
            bd = i.get('boards'); bd = bd if isinstance(bd, str) else ', '.join(bd or [])
            out.append(dict(id=i['id'], title=i.get('title'), status=i.get('status'), risk='검증단 시험', system=('예측 검증단 · ' + bd.split('(')[0].strip())[:40], where='judge/queue.json'))
    num = lambda x: [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', x['id'])]
    return sorted(out, key=num)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', default=P('docs', 'ops', 'data', 'boards.json')); a = ap.parse_args()
    meta = jload('ops', 'hub', 'boards_meta.json') or {}
    tv = {}
    try:
        tv = trade_view()
    except Exception as e:
        print('모의투자 결과 읽기 실패:', e)
    boards = []
    for m in meta.get('boards') or []:
        fn = BOARD_FN.get(m['id'])
        try:
            r = fn() if fn else mk('확인 불가', flags=['계산 함수 없음'])
        except Exception as e:
            r = mk('확인 불가', flags=[f'읽기 실패: {type(e).__name__}'])
        fr = parse_t(r.get('fresh'))
        if fr and m.get('kind') in ('pred',) and trading_hours(fr, NOW) > STALE_H:
            r['flags'] = r['flags'] + [f"자료가 {tstr(fr)} 뒤 갱신 안 됨"]
        r.pop('zero_kospi', None)
        boards.append(dict(m, **r, trade=tv.get(m['id'])))
    agents = []
    for m in meta.get('agents') or []:
        try:
            r = AGENT_FN[m['id']]()
        except Exception as e:
            r = dict(proc='확인 불가', effect='확인 불가', handled=[['읽기 실패', type(e).__name__]], eff=[])
        agents.append(dict(m, **r))
    sumg = Counter(b['grade'] for b in boards)
    out = dict(built=NOW.strftime('%Y-%m-%d %H:%M KST'), note='판별 검증 상태·숫자는 판의 자료 파일에서 매일 다시 읽음(ops/boards.py). 용도 글은 ops/hub/boards_meta.json. 투자 권유 아님.',
               groups=meta.get('groups'), grades=meta.get('grades'), summary=dict(sumg), boards=boards, agents=agents, proposals=proposals())
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    old = jload(os.path.relpath(a.out, ROOT)) if os.path.exists(a.out) else None
    if old and {k: v for k, v in old.items() if k != 'built'} == {k: v for k, v in out.items() if k != 'built'}:
        print('내용 같음 — 쓰지 않음'); return
    with open(a.out, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print('판별 용도·성적:', dict(sumg), '· 에이전트', len(agents), '· 정리안', len(out['proposals']), '→', os.path.relpath(a.out, ROOT))


if __name__ == '__main__':
    main()

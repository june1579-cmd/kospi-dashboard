# claude.ai '장중 도달 확률' 대시보드용 CSV 만들기(2026-11-26). docs/reach/data 의 eve·pre·post·eval·hits JSON → OUT 폴더의 CSV 5개.
# 사용: python reach/dash_export.py OUT_DIR   (Claude 예약 작업이 만든 CSV 를 대시보드 자료 파일로 올린다)
import csv, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = os.path.join(ROOT, 'docs', 'reach', 'data')
NM = {'S': '현물', 'F': '선물', 'c': '전날 종가', 'o': '시가', 'n': '지금 가격'}
BL = {'eve': '16:20판', 'pre': '06:50판', 'post': '09:10판'}   # 06:50판 = 옛 08:30판(2026-12-01 이름 변경)
NEW = {'b0810': '08:10판', 'b0850': '08:50판', 'b1000': '10:00판', 'b1300': '13:00판', 'b1450': '14:50판', 'b1540': '15:40판', 'b2010': '20:10판'}   # 새 판(2026-12-01)
ALL = {'eve': '16:20판', 'b2010': '20:10판', 'pre': '06:50판', 'b0810': '08:10판', 'b0850': '08:50판', 'post': '09:10판', 'b1000': '10:00판', 'b1300': '13:00판', 'b1450': '14:50판', 'b1540': '15:40판'}
ET = {'eve': '16:20판', 'pre': '06:50판', 'post': '09:10판', 'fo': '08:50판'}                 # 검증 결과의 time → 판 이름


def rd(n):
    p = os.path.join(R, n)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None


def w(path, rows):
    if not rows: return
    with open(path, 'w', newline='', encoding='utf-8') as f:
        x = csv.DictWriter(f, list(rows[0].keys())); x.writeheader(); x.writerows(rows)


def late_open():
    """2026-12-15 업그레이드 요청 U-1213-8(사용자 승인 (가)): 개장이 늦은 날 = pkg/holidays_kr.json short_sessions 가운데 open 이 09:00 뒤인 날 → {날짜: '10:00(1시간 늦음)'}.
    judge/daily.py late_open() 과 같은 규칙. 그날 장중 판(09:10·10:00판) 정보에 '개장 시각' 한 줄(claude.ai 판 머리 bnote 에 보임)."""
    try: ss = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('short_sessions') or []
    except Exception: return {}
    out = {}
    for x in ss:
        o = str(x.get('open') or '')
        if len(o) != 5 or o <= '09:00': continue
        m = int(o[:2]) * 60 + int(o[3:]) - 540
        out[str(x.get('date'))] = f"{o}({((str(m // 60) + '시간') if m >= 60 else '') + ((' ' if m >= 60 else '') + str(m % 60) + '분' if m % 60 else '')} 늦음)"
    return out


def early_hold():
    """2026-12-22 업그레이드 요청 U-1219-2(사용자 승인 (가)): 아침 판 입력이 없는 날 = pkg/holidays_kr.json short_sessions 가운데
    nxt_premarket 이 false 인 날은 08:10판(NXT 프리마켓 시세로 계산), deriv_open 이 08:45 뒤인 날은 08:50판(08:45 선물 시가로 계산).
    돌려주는 값 {날짜: {'b0810': 까닭, 'b0850': 까닭}}. 그날 그 판은 대신 값으로 계산되므로 채점 '보류'(U-1213-8 과 같은 길 — 채점 기준은 그대로, 제외 날짜만)."""
    try: ss = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('short_sessions') or []
    except Exception: return {}
    out = {}
    for x in ss:
        e = {}
        if x.get('nxt_premarket') is False: e['b0810'] = 'NXT 프리마켓 없음'
        dv = str(x.get('deriv_open') or '')
        if len(dv) == 5 and dv > '08:45': e['b0850'] = f'선물 {dv} 개장'
        if e: out[str(x.get('date'))] = e
    return out


def main(out):
    LATE = late_open()   # 2026-12-15 U-1213-8
    EARLY = early_hold()   # 2026-12-22 U-1219-2
    os.makedirs(out, exist_ok=True); lad, qs, info, ext = [], [], [], []
    for k, b in ALL.items():
        B = rd(f'{k}.json')
        if not B: continue
        isA = 'A_c_up' in B['ladders']                     # 15:40판: 대형주 묶음(오늘 종가 기준) 하나뿐 → 현물·전날 종가 자리에 싣고 '사다리 기준'에 적는다
        for x in B.get('extra') or []:
            ext.append(dict(key=f"{b}|{x['name']}", board=b, name=x['name'], q10=x.get('q10'), q50=x.get('q50'), q90=x.get('q90'), p_label=x.get('p_label') or '', p='' if x.get('p') is None else x['p'],
                            p2_label=x.get('p2_label') or '', p2='' if x.get('p2') is None else x['p2'], note=x.get('note') or ''))
        for inst in 'SF':
            for ref in 'con':
                src = 'A_c' if (isA and inst == 'S' and ref == 'c') else f'{inst}_{ref}'
                U = B['ladders'].get(f'{src}_up'); Dn = B['ladders'].get(f'{src}_dn')
                if not U or not Dn: continue
                rp = B['ref_price'].get(src)
                for i, lv in enumerate(B['levels']):
                    lad.append(dict(key=f'{b}|{NM[inst]}|{NM[ref]}|{lv:.1f}', board=b, inst=NM[inst], ref=NM[ref], level=round(lv, 1), up_p=U['p'][i], dn_p=Dn['p'][i],
                                    up_price=round(rp * (1 + lv / 100), 2) if rp else '', dn_price=round(rp * (1 - lv / 100), 2) if rp else ''))
                for side, L in (('고가', U), ('저가', Dn)):
                    qs.append(dict(key=f'{b}|{NM[inst]}|{NM[ref]}|{side}', board=b, inst=NM[inst], ref=NM[ref], side=side, q10=L['q']['0.1'], q50=L['q']['0.5'], q90=L['q']['0.9'],
                                   seen='' if L.get('seen') is None else L['seen'], ref_price=rp if rp else ''))
        I = lambda item, value, kind='meta', use='y', need='y': info.append(dict(board=b, item=item, value='' if value is None else (round(value, 2) if isinstance(value, float) else value), kind=kind, use=use, need=need))
        src_ = (B.get('observed') if (k == 'post' or k in NEW) else B.get('inputs')) or {}
        miss_ = [kk for kk, v in src_.items() if v is None and not kk.startswith('외국인')]       # 빠진 입력이 있으면 '정상'이라 쓰지 않는다
        st_ = list(B.get('status') or []) + ([f"빠진 입력: {'·'.join(miss_)} (과거 중앙값으로 대신)"] if miss_ and not any('빠진 입력' in s for s in (B.get('status') or [])) else [])
        I('대상 날짜', B['for_date'], 'head'); I('계산 시각', B['built'], 'head'); I('상태', ' / '.join(st_) or '정상', 'head')
        if k in EARLY.get(B['for_date'], {}): I('아침 입력 없음', f"⚠ 이날 {' · '.join(EARLY[B['for_date']].values())} — 이 판은 대신 값으로 계산됨, 채점 보류", 'head', 'n')   # 2026-12-22 U-1219-2
        if k in ('post', 'b1000') and B['for_date'] in LATE: I('개장 시각', f"이날 개장 {LATE[B['for_date']]} — 판 시각은 그대로라 장중 값이 개장 뒤 시간과 어긋남, 채점 보류", 'head', 'n')   # 2026-12-15 U-1213-8
        if k in NEW:
            I('값 기준 시각', B.get('asof')); I('모형 학습 시각', B.get('params_fitted'))
            if B.get('grade'): I('등급', B['grade'], 'meta', 'n')
            if isA: I('사다리 기준', '대형주 30 묶음 · 오늘 종가 대비(20:00 시점 등락)', 'meta', 'n')
            for kk, v in src_.items(): I(kk, v, 'input')
            continue
        if k == 'post': I('고가·저가 기준 시각', B.get('asof')); I('선물 종목 코드', B.get('fut_code'))
        else: I('기준 자료 날짜', B.get('base_date'))
        I('모형 학습 시각', B.get('params_fitted'))
        if k == 'post':                                   # 09:10판은 06:50판 입력(야간선물·간밤 미국 등)을 그대로 쓴다 → 그 날짜와 값
            import re
            m_ = re.search(r'(?:06:50|08:30)판이 오늘 것이 아님\((\d{4}-\d{2}-\d{2})\)', ' '.join(B.get('status') or [])); dep = m_.group(1) if m_ else B['for_date']
            P0 = rd('pre.json'); PI = (P0 or {}).get('inputs') or {} if (P0 or {}).get('for_date') == dep else {}
            I('06:50판 입력 날짜', dep, 'dep')
            for kk in ('야간선물(%)', '간밤 S&P500(%)', '간밤 VIX 변화(%)', '전날 코스피200(%)', '20일 변동성(%)', '20일 평균 하루 폭(%)'): I('06:50판 입력: ' + kk, PI.get(kk), 'dep')
        rp = B.get('ref_price') or {}
        for kk, nm in (('S_c', '기준점: 현물 전날 종가'), ('F_c', '기준점: 선물 전날 종가'), ('S_o', '기준점: 현물 시가'), ('F_o', '기준점: 선물 시가')):
            I(nm, rp.get(kk), 'ref', need='y' if (k == 'post' or kk.endswith('_c')) else 'n')
        for kk, v in ((B.get('observed') if k == 'post' else B.get('inputs')) or {}).items(): I(kk, v, 'input', 'f' if kk.startswith('외국인') else 'y')
        if k == 'pre':
            F = B.get('features') or {}
            I('외국인 전날 선물 평가손익(%)', F.get('pnl1'), 'input', 'f'); I('20일 선물 평균 하루 폭(%)', F.get('fpark20'), 'input', 'n')
    E0 = rd('eval.json')
    if E0:
        m = E0.get('meta') or {}; b = '검증'
        for item, value in (('계산 시각', m.get('built')), ('자료 기간', ' ~ '.join(m.get('data') or []) or None), ('표본 일수', m.get('n')), ('야간선물 있는 날', m.get('night_days'))):
            info.append(dict(board=b, item=item, value='' if value is None else value, kind='head' if item == '계산 시각' else 'meta', use='y', need='y'))
    H0 = rd('hits.json')
    if H0:
        b = '적중표'; rows0 = H0.get('rows') or []
        for item, value in (('계산 시각', H0.get('built')), ('최근 날짜', rows0[0]['date'] if rows0 else None), ('요약 일수', H0.get('n_sum')), ('표에 있는 날', len(rows0))):
            info.append(dict(board=b, item=item, value='' if value is None else value, kind='head' if item == '계산 시각' else 'meta', use='y', need='y'))
    E = rd('eval.json'); evr = []
    for r in (E or {}).get('results', []):
        g = lambda s, k: (r['detail'].get(s) or {}).get(k)
        f = lambda v, n=1: '' if v is None else round(v, n)
        def dv_(r, gname):                                     # 일별 선물·옵션·프로그램 자료 묶음(2026-12-01): '검증 x% · 보류 y% · 통과 여부'
            o = (r.get('deriv_detail') or {}).get(gname)
            if not o: return '시험 안 함'
            return f"검증 {f((o.get('검증') or {}).get('imp'))}% · 보류 {f((o.get('보류') or {}).get('imp'))}% · " + ('통과(사용)' if (r.get('deriv_pass') or {}).get(gname) else '통과 못 함(안 씀)')
        if r['time'] not in ET: continue
        evr.append(dict(key=f"{ET[r['time']]}|{NM[r['inst']]}|{NM[r['ref']]}|{'고가' if r['side'] == 'up' else '저가'}", board=ET[r['time']], inst=NM[r['inst']], ref=NM[r['ref']],
                        side='고가' if r['side'] == 'up' else '저가', passed='통과' if r['passed'] else '통과 못 함', base=r['base_name'], imp_valid=f(g('검증', 'imp')), imp_hold=f(g('보류', 'imp')),
                        p_hold=f(g('보류', 'p'), 3), imp_2026=f(g('2026', 'imp')), imp_krx_night=f(g('KRX 야간 시기', 'imp')), foreign_imp=f((r['foreign_detail'].get('보류') or {}).get('imp')),
                        foreign='통과(사용)' if r['foreign_pass'] else ('시험 안 함' if r['time'] in ('eve', 'fo') else '통과 못 함(안 씀)'),
                        deriv_vol=dv_(r, 'vol'), deriv_flow=dv_(r, 'flow')))
    VN = {'vol': '일별 변동성', 'flow': '일별 수급', 'vol+flow': '일별 둘 다', 'opt_iv': '장중 옵션 프리미엄', 'opt_flow': '장중 옵션 거래량·비대칭', 'opt': '장중 옵션 둘 다'}
    EI = rd('eval_intra.json'); evi = []
    for r in (EI or {}).get('results', []):
        evi.append(dict(key=r['key'], board=ALL.get(r['board'], r['board']), name=r['name'], n=r.get('n', ''), n_test=r.get('n_test', ''), base=r.get('base', ''), imp='' if r.get('imp') is None else r['imp'],
                        p='' if r.get('p') is None else r['p'], cover='' if r.get('cover') is None else r['cover'], grade=r.get('grade', ''),
                        variants=' · '.join(f"{VN.get(k, k)} {v['imp']:+.1f}%" + (' (사용)' if r.get('use') == k else '') for k, v in (r.get('vars') or {}).items()) or '—'))
    if EI:
        m = EI.get('meta') or {}
        for item, value in (('계산 시각', m.get('built')), ('자료 기간', ' ~ '.join(m.get('data') or []) or None), ('표본 일수', m.get('n'))):
            info.append(dict(board='새 판 검증', item=item, value='' if value is None else value, kind='head' if item == '계산 시각' else 'meta', use='y', need='y'))
    H = rd('hits.json'); hr = []
    for r in (H or {}).get('rows', [])[:20]:
        row = dict(date=r['date'], hi=r['hi'], lo=r['lo'])
        for k, b in BL.items():
            v = r['boards'].get(k) or {}
            row[f'{k}_hi'] = '' if 'hi_in' not in v else ('○' if v['hi_in'] else '×')
            row[f'{k}_lo'] = '' if 'lo_in' not in v else ('○' if v['lo_in'] else '×')
            row[f'{k}_src'] = v.get('src', '')
            row[f'{k}_hi_pred'] = v.get('hi_q50', ''); row[f'{k}_lo_pred'] = v.get('lo_q50', '')
            row[f'{k}_hi_diff'] = v.get('hi_diff', ''); row[f'{k}_lo_diff'] = v.get('lo_diff', '')
        hr.append(row)
    hs = [dict(board=BL[k], n=v['n'], hi_in=v['hi_in'], lo_in=v['lo_in'], brier_up1=v['brier_up1'], brier_dn1=v['brier_dn1'], base_up1=v['brier_up1_base'], base_dn1=v['brier_dn1_base'], live=v['live'], mae_hi=v.get('mae_hi', ''), mae_lo=v.get('mae_lo', ''))
          for k, v in ((H or {}).get('summary') or {}).items()]
    # 「확정 예측」 표(2026-12-03 수리 U-1203-6): 웹판 띠(docs/judge/embed.js)와 같은 값을 info.csv 에 board '확정 예측' 줄로 싣는다.
    # 새 자료 문서를 만들지 않고 이미 올리는 info.csv 에 넣어, 예약 작업 본문을 바꾸지 않고도 회차마다 함께 갱신되게 한다. 다른 화면은 board 이름으로 골라 읽으므로 이 줄을 보지 않는다.
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import judge_strip as JS
        jd = JS.pick_day()
        if jd:
            jl, jb = JS.load(jd)
            JB = '확정 예측'; ja = lambda item, value, kind='judge': info.append(dict(board=JB, item=item, value='' if value is None else (round(value, 6) if isinstance(value, float) else value), kind=kind, use='n', need='n'))
            ja('대상 날짜', jd, 'head'); ja('검증 요약 계산 시각', jb.get('built'))
            for r in JS.rows(jd, jl, jb):
                n = r['name']; ja(f'{n}|계산', r['built']); ja(f'{n}|완충 반영', 'y' if r['on'] else '')
                for i, lv in enumerate(('1', '2', '3')): ja(f'{n}|고가 +{lv}%', r['up'][i])
                for i, lv in enumerate(('1', '2', '3')): ja(f'{n}|저가 −{lv}%', r['dn'][i])
                ja(f'{n}|범위 하단', r['lo']); ja(f'{n}|범위 상단', r['hi']); ja(f'{n}|범위 보정', 'y' if r['aci'] else '')
                for i, (t, k) in enumerate(r['trust']): ja(f'{n}|믿을 만한 정도 {i + 1}', t, 'judge-' + k if k else 'judge')
                if r['sub']:
                    s = r['sub']; ja(f'{n}|└ 이름', s['label'])
                    for i, lv in enumerate(('1', '2', '3')): ja(f'{n}|└ 고가 +{lv}%', s['up'][i])
                    for i, lv in enumerate(('1', '2', '3')): ja(f'{n}|└ 저가 −{lv}%', s['dn'][i])
                    ja(f'{n}|└ 설명', s['note'])
    except Exception as e:                                   # 띠를 못 만들어도 나머지 CSV 는 그대로 만든다
        print('확정 예측 줄을 만들지 못함:', e)
    # 「예측 그래프」(2026-12-13): 웹판 docs/reach/path.js 와 같은 값을 info.csv 에 board '예측 그래프' 줄로 싣는다(값 칸 = JSON 글).
    #   날 = 오늘 그림(path.json)과, 실제 경로가 붙은 가장 최근 날(path_log). 곡선은 5분 간격이라 첫 시각(t0)과 값만 적는다.
    try:
        import glob
        PB = '예측 그래프'; pa = lambda item, value: info.append(dict(board=PB, item=item, value=value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, separators=(',', ':')), kind='path', use='n', need='n'))
        sets = []; T = rd('path.json')
        logs = sorted(glob.glob(os.path.join(R, 'path_log', '*.json')))
        if T: sets.append(T)
        if T and T.get('prev_day'):                                  # 16:20 뒤: 다음 거래일 그림 + 오늘(실제가 붙기 전이어도) 그림
            fp = os.path.join(R, 'path_log', T['prev_day'] + '.json')
            if os.path.exists(fp): sets.append(json.load(open(fp, encoding='utf-8')))
        for f in reversed(logs):
            L = json.load(open(f, encoding='utf-8'))
            if any(x.get('for_date') == L.get('for_date') for x in sets[1:]): break
            if L.get('actual'):
                if T and L.get('for_date') == T.get('for_date'): sets[0] = dict(T, actual=L['actual'], hl=L.get('hl'))
                else: sets.append(L)
                break
        def segs(a, I): return [dict(seg=x['seg'], t0=x['t'][0], n=len(x['t']), q10=x['q10'], q50=x['q50'], q90=x['q90']) for x in (a.get(I) or [])]
        pa('날짜 목록', [x['for_date'] for x in sets])
        for L in sets:
            d = L['for_date']; pa(f'{d}|머리', dict(src=L.get('src'), built=L.get('built'), first_built=L.get('first_built'), base=L.get('base'), levels=L.get('levels'), buckets=L.get('buckets'), hl=L.get('hl'), tier=L.get('tier') or {}, tier_late=bool(L.get('tier_late')), miss=L.get('miss') or {},   # 신호 세기·그리지 못한 판(2026-12-28)
                                                   cand=None if not L.get('cand') else dict(id=L['cand'].get('id'), label=L['cand'].get('label')), merged=[dict(id=m['id'], label=m['label']) for m in L.get('merged') or []]))
            for kind, A in [('본', L.get('anchors') or []), ('후보', (L.get('cand') or {}).get('anchors') or [])] + [('승인:' + m['id'], m.get('anchors') or []) for m in L.get('merged') or []]:
                fi = next((i for i, a in enumerate(A) if a['key'] == 'pre'), 0)   # 첫 그림 = 06:50판(있으면), 없으면 전날 그림 가운데 처음 것
                for a in (A if kind == '본' else A[fi:fi + 1]):   # 후보·승인된 후보는 첫 그림만(나란히 채점하는 것이 첫 그림)
                    pa(f"{d}|곡선|{kind}|{a['key']}", dict(key=a['key'], label=a.get('label'), use=a.get('use'), **({'exp': a['exp']} if a.get('exp') else {}), S=segs(a, 'S'), F=segs(a, 'F'), hl=a.get('hl')))
            for I in 'SF':
                for x in (L.get('actual') or {}).get(I) or []:
                    if any(v is not None for v in x['v']): pa(f"{d}|실제|{I}|{x['seg']}", dict(t0=x['t'][0], n=len(x['t']), v=x['v']))
        # 「10:00 이후 예측」 칸(2026-12-28 — reach/ten.py, 그리기는 웹판과 같은 docs/reach/ten.js): 위 날들의 ten 과, 아직 10:00 전이면 ten 이 있는 가장 최근 날의 것
        tens = {x['for_date']: x for x in sets if x.get('ten')}
        if T and not T.get('ten'):
            for f in reversed(logs):
                L = json.load(open(f, encoding='utf-8'))
                if L.get('for_date') and L['for_date'] < T['for_date'] and L.get('ten'): tens.setdefault(L['for_date'], L); break
        for d, L in tens.items():
            pa(f'{d}|10시', L['ten']); pa(f'{d}|10시 실제', {I: next((dict(t0=x['t'][0], v=x['v']) for x in (L.get('actual') or {}).get(I) or [] if x['seg'] == k and any(v is not None for v in x['v'])), None) for I, k in (('S', 'reg'), ('F', 'day'))})
        if tens: pa('10시 날짜', sorted(tens, reverse=True))
        H = rd('ten.json')
        if H: pa('10시 기록', H)
        E = rd('path_eval.json')
        if E:
            pa('채점|머리', dict(built=E['meta'].get('built'), data=E['meta'].get('data'), n=E['meta'].get('n'), grade=E['meta'].get('grade'), top=E['meta'].get('top'), timing=dict(n=(E.get('timing') or {}).get('n'), top2_hi=(E.get('timing') or {}).get('top2_hi'), top2_lo=(E.get('timing') or {}).get('top2_lo'),
                                                                                                                                                              hi=(E.get('timing') or {}).get('hi'), lo=(E.get('timing') or {}).get('lo'), buckets=(E.get('timing') or {}).get('buckets'))))
            top = E['meta'].get('top'); cs = {(r['key'], r['inst']): r for r in (E.get('cand_sum20') or {}).get(top, [])}
            pa('채점|최근 20일', [dict(r, cand=cs.get((r['key'], r['inst']))) for r in E.get('sum20') or []])
            pa('채점|걷기 전진', E.get('results') or [])
            pa('채점|후보', (E.get('cands') or []) + [dict(id=None, label='—', board=n['board'], status='아직 시험 못 함', note=n['note']) for n in E.get('nohist') or []])
            cd = {(r['date'], r['key']): r for r in E.get('cand_days') or [] if r.get('cand') == top}
            pa('채점|날짜별(06:50판)', [dict(date=r['date'], src=r['src'], S=r.get('S'), F=r.get('F'), cS=(cd.get((r['date'], 'pre')) or {}).get('S'), cF=(cd.get((r['date'], 'pre')) or {}).get('F')) for r in (E.get('days') or []) if r['key'] == 'pre'][-15:])
    except Exception as e:
        print('예측 그래프 줄을 만들지 못함:', e)
    w(os.path.join(out, 'ladder.csv'), lad); w(os.path.join(out, 'quantiles.csv'), qs); w(os.path.join(out, 'eval.csv'), evr); w(os.path.join(out, 'info.csv'), info)
    w(os.path.join(out, 'hits.csv'), hr); w(os.path.join(out, 'hits_sum.csv'), hs); w(os.path.join(out, 'extra.csv'), ext); w(os.path.join(out, 'eval_intra.csv'), evi)
    print('CSV', {n: os.path.getsize(os.path.join(out, n)) for n in sorted(os.listdir(out)) if n.endswith('.csv')})


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, '_dash'))

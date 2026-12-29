# 모의투자 연구소 — '10시 이후 선물' 창의 '거래 조건 조합 고르기' 자료(2026-12-27 사용자 요청 "일별 그래프에 거래 조건별 조합 선택 표시 추가").
#   paper/run.py 가 계산 끝에 부른다 — 여기서 틀려도 본 계산·장부 저장은 그대로 간다(run.py 가 감싼다). 계산만 한다: 주문 없음, 한국투자·KRX·카카오 호출 없음, 에이전트·장부·등록 장부·지금 설정을 바꾸지 않음.
#   무엇: 창에서 조건을 어떻게 켜고 꺼도 그 조합의 하루를 바로 그릴 수 있게, 날마다 조건 하나하나가 언제·얼마에 걸리는지를 들어가는 시각 넷(10:01·10:06·10:11·10:16)마다 미리 적는다.
#         창(a10.js 의 a10mDay)과 여기의 pick 은 켠 조건 가운데 가장 먼저 걸린 것을 고르기만 한다.
#   정의는 새로 만들지 않는다: 쉬기·늦게 들어가기·일찍 나오기 = a10r.CANDS, 조합·반대 계약 손절·체결 차례 = a10c.trade. 같은지는 계산할 때마다 a10c 의 18줄과 견줘 chk 에 적는다(다른 칸 0 이어야 함).
#   보기 전용이다 — 어떤 조합을 골라도 장부·에이전트·판정에는 영향이 없다. 판정은 a10c 가 정해 둔 18줄만 한다.
#   만드는 것: docs/paper/data/a10p.json. 12-28 부터의 날은 처음 적은 것을 그대로 둔다(뒤에 자료가 고쳐져도 a10c 의 날마다 기록과 같게).
#   2026-12-29 연구 S-1229D: 10:09 결정(모든 시각을 9분 뒤로)의 같은 자료를 'b' 에 함께 담는다(build9 — 12-30 부터의 날은 처음 적은 그대로).
from bisect import bisect_left, bisect_right
import numpy as np
from paper import agents as A
from paper import a10c as C
from paper import a10lib as L
from paper import a10r as R
from paper import a10y as Y
from paper.after10 import TG, _cost, _won, mm, num
from paper.core import simulate

VER = 1                                                    # 자료 꼴의 번호 — 바꾸면 창(a10.js)도 함께 고친다. 번호가 다르면 앞 기록을 이어 쓰지 않는다
KEEP = 120                                                 # 남기는 거래일 수
T_INS = [100100, 100600, 101100, 101600]                   # 들어가는 시각 넷
NO = {'늦1': 1, '늦2': 2, '늦3': 1, '늦4': 3, '늦5': 3}                 # 늦게 들어가기 조건 → 위 시각의 번호
STOPS = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2, 1.3, 1.5, 2.0]
DAYC = ('쉬1', '쉬2', '쉬3', '쉬4', '늦1', '늦2', '늦3', '늦4', '나1', '나3', '나4', '늦5', '나5')      # 대상과 무관하게 그날 한 번 보는 값
END, r4 = R.END, R.r4
CUTS = {tg: C.CUTS[tg] + [C.COMMON] for tg in C.CUTS}       # 번호 0~6 투자자마다 · 7 세 대상 공통


def _cut_note(J, c, m):
    """반대 계약 손절이 걸린 분의 크기(그 조건이 재는 방식 그대로): 계약·억원 또는 이어진 분"""
    y = c['sg'] * J.D.s * J.mins(c['src']); i = m - J.m0 + 1; k = c['meas']
    if k == 'ten': v = y[0] - y[i]
    elif k == 'best': v = np.nanmax(y[:i + 1]) - y[i]
    elif k == 'last': v = y[i - c['span']] - y[i]
    elif k == 'over': v = -y[i]
    else:                                                  # run: 10시보다 반대인 채 이어진 분(값이 없는 분은 건너뜀 — a10c.cut_min 과 같게)
        v = 0
        for q in y[1:i + 1]:
            if q == q: v = v + 1 if y[0] - q > 0 else 0
    return int(round(float(v)))


def _back_note(J, m):
    """외국인 선물 누적이 10시부터 가장 유리했던 분·값과 신호가 난 분의 값. 10시 값이 가장 유리했으면 분 = 0"""
    x = J.mins('선물 외국인'); s = J.D.s; i = m - J.m0 + 1; y = s * x[:i + 1]; j = int(np.nanargmax(y))
    return [0 if j == 0 else J.m0 + j - 1, int(round(float(x[j]))), m, int(round(float(x[i])))]


def entry(J, tg, mult, t_in, ps=None):
    """그 시각에 들어갔을 때(ps = 값의 방향이 신호와 다를 때만 — 매도하는 날 인버스 ETF 를 사는 paper/top10.py 용. 보통은 비워 둠): p 들어간 값 · r 비용 전 값 · l 10:20·12:00 의 손익(%) · e 나오는 자리(시각 차례, 맨 끝 = 종가) [시각, 값, 순수익 %, 원] · x 조건 → [e 의 번호, 자세한 값 …](안 걸린 조건은 없음). 봉이 없으면 None"""
    D = J.D; T = D.tm; b, s = D.days[tg], D.s if ps is None else ps; i0, end = bisect_left(b.t, t_in), bisect_left(b.t, END[tg])
    if i0 >= end: return None
    raw, m_in = float(b.o[i0]), mm(t_in); at = lambda t: min(max(bisect_left(b.t, t), i0 + 1), end)
    def pl_before(t):
        j = bisect_left(b.t, t); return None if j <= i0 or j >= len(b.t) else s * (float(b.c[j - 1]) / raw - 1) * 100
    def pl_min(m):
        j = bisect_right(b.t, int(L.hms(m * 60)) + 59) - 1; return None if j < i0 else s * (float(b.c[j]) / raw - 1) * 100
    got = {}                                               # 조건 → (열쇠: 봉 × 2 — 시가 0 · 봉 안 1, 봉 안 손절이면 그 값, 자세한 값)
    p20, p12 = pl_before(T.t(102000)), pl_before(T.t(120000))
    if J.n5 and t_in < T.t(101600): got['나5'] = (2 * at(T.t(101600)), None, [])
    if J.n1: got['나1'] = (2 * at(T.t(102100)), None, [])
    if p12 is not None and p12 < 0.3: got['나2'] = (2 * at(T.t(120000)), None, [])
    if J.n3 and p20 is not None and p20 < 0: got['나3'] = (2 * at(T.t(102100)), None, [])
    if J.n4 and t_in < T.t(101000): got['나4'] = (2 * at(T.t(101100)), None, [])
    for z in L.PULL:
        j = L.pull_bar(b.t, b.h, b.l, i0, s, z)
        if j is None: continue
        seg = (b.h if s > 0 else b.l)[i0:j]; i = int(seg.argmax() if s > 0 else seg.argmin()); got[f'p{z:g}'] = (2 * min(j + 1, end), None, [mm(b.t[i0 + i]), num(seg[i])])
    for z in L.BACK:
        m = C.back_min(J, z, m_in)
        if m is not None: got[f'b{z}'] = (2 * at(L.out_after_minute(m, END[tg])), None, _back_note(J, m))
    for i, c in enumerate(CUTS[tg]):
        m = C.cut_min(J, c, m_in, pl_min)
        if m is not None: got[f'c{i}'] = (2 * at(L.out_after_minute(m, END[tg])), None, [m, round(pl_min(m), 2), _cut_note(J, c, m)])
    for z in STOPS:
        lim = raw * (1 - s * z / 100)
        for j in range(i0, end):
            if s * ((float(b.l[j]) if s > 0 else float(b.h[j])) - lim) <= 0: k = 2 * j + (0 if s * (float(b.o[j]) - lim) < 0 else 1); got[f's{z:g}'] = (k, lim if k % 2 else None, []); break
    def out(k, lim):
        if k % 2:                                          # 봉 안에서 손절 값에 닿음(a10c.trade 와 같은 셈)
            e_in, e_out, cc = raw + s * b.slip(raw), lim - s * b.slip(lim), _cost(b)
            return [R.hm(b.t[k // 2]), num(round(e_out, 2)), r4(s * (e_out / e_in - 1) * 100 - cc['fee_pct'] * 2 - cc['sell_tax_pct']), _won(b, dict(px_in=round(e_in, 4), px_out=round(e_out, 4)), s, mult)]
        r = simulate(b, s, t_in, int(b.t[k // 2])); return None if r is None else [R.hm(r['t_out']), num(r['px_out']), r4(r['net']), _won(b, r, s, mult)]
    last = simulate(b, s, t_in, END[tg])
    if last is None: return None
    hit = {k: v for k, v in got.items() if v[0] < 2 * end}; keys = sorted({(v[0], -1.0 if v[1] is None else v[1]) for v in hit.values()}); ev, no = [], {}
    for q in keys:
        o = out(q[0], None if q[1] == -1.0 else q[1])
        if o is not None: no[q] = len(ev); ev.append(o)
    ev.append([R.hm(last['t_out']), num(last['px_out']), r4(last['net']), _won(b, last, s, mult)])
    x = {k: [no[(v[0], -1.0 if v[1] is None else v[1])]] + v[2] for k, v in hit.items() if (v[0], -1.0 if v[1] is None else v[1]) in no}
    return dict(p=num(last['px_in']), r=num(raw), l=[None if p is None else round(p, 3) for p in (p20, p12)], e=ev, x=x)


def t_ins(tm=L.TM0):
    """들어가는 시각 넷(그 결정 시각의 것) — 들어가는 시각보다 이르면 그 시각"""
    return T_INS if tm is L.TM0 else [max(tm.tin, tm.t(q)) for q in T_INS]


def one_day(X, d, tm=L.TM0):
    """그날의 자료(거래가 없던 날은 None): s 방향 · c 그날 한 번 보는 조건 → [걸림 1 · 아님 0 · 값 없음 None, 값(우리 쪽이 +)] · t 대상 → 들어가는 시각 넷의 entry"""
    fl, sub = A.a10_flow(X, d, tm.sig)
    if fl is None or not len(fl[0]): return None
    v0 = L.sig_at(fl[0], fl[1], tm.sig, L.STALE_SUB if sub else L.STALE_SIG)
    if not v0: return None
    s = 1 if v0 > 0 else -1; D = R.Dy(X, d, s, fl, tm); J = C.Judge(D, sub); fn = {c[0]: (c[3], c[4]) for c in R.CANDS}; c, t = {}, {}
    for k in DAYC:
        if k[1] == '5': c[k] = [None if J.v15 is None and k == '나5' else int(J.late[k] if k == '늦5' else J.n5), None if J.v15 is None else round(float(J.v15), 2)]; continue      # 10:15 외국인 선물(S-1229C)
        unit, f = fn[k]
        if k == '나3': v = D.move('', 'F', tm.sig, tm.sec(620 * 60), R.ST10, R.STT); hit = J.n3
        else: v = f(D, 'fut')[2]; hit = {'쉬': J.rest, '늦': J.late}[k[0]][k] if k[0] in '쉬늦' else {'나1': J.n1, '나4': J.n4}[k]
        c[k] = [None if v is None and k[0] != '늦' else int(bool(hit)), None if v is None else round(float(v) / (100 if unit == '백만원' else 1), 2)]
    for tg, nm, mult, unit in TG:
        if (tg == 'sam' and s < 0) or D.days[tg] is None: continue                       # 삼성전자 현물은 매수하는 날만
        if R._res(D.days[tg], tg, s, tm.tin, END[tg], mult) is not None: t[tg] = [entry(J, tg, mult, q) for q in t_ins(tm)]
    return dict(s=s, c=c, t=t) if 'fut' in t else None


def uses(c):
    """켠 나오는 조건: [(자료의 이름, a10c 가 적는 까닭)] — 차례는 a10c.trade 와 같게"""
    cut = c['cut'] if not isinstance(c['cut'], dict) else 7
    return [(k, k) for k in ('나5', '나1', '나2', '나3', '나4') if k in c['out']] + ([(f'p{c["pull"]:g}', '꺾임')] if c['pull'] else []) + ([(f'b{c["back"]}', '외국인 반대')] if c['back'] else []) \
        + ([(f'c{cut}', '손절(반대 계약)')] if cut is not None else []) + ([(f's{c["stop"]:g}', f'손절 {c["stop"]:g}%')] if c['stop'] else [])


def pick(day, tg, c, tm=L.TM0):
    """창과 같은 고르기: 걸린 쉬기·안 맞은 늦게 들어가기가 있으면 쉼 → 가장 늦은 시각에 들어감 → 가장 먼저 걸린 조건으로 나옴. 돌려주는 꼴은 a10c.trade 와 같다"""
    why = [k for k in c['rest'] if day['c'][k][0] == 1] + [k for k in c['late'] if day['c'][k][0] == 0]
    if why: return ['쉼', None, None, '·'.join(why), None, None]
    i = max([0] + [NO[k] for k in c['late']]); e = day['t'][tg][i]
    if e is None: return ['쉼', None, None, '봉 없음', None, None]
    hit = [(e['x'][k][0], nm) for k, nm in uses(c) if k in e['x']]; j = min([h[0] for h in hit] or [len(e['e']) - 1]); o = e['e'][j]
    return ['거래', R.hm(t_ins(tm)[i]), o[0], '·'.join(nm for q, nm in hit if q == j) or '종가', o[2], o[3]]


def cut_list(tm=L.TM0):
    """창에 보일 반대 계약 손절 8개의 이름과 뜻(그 결정 시각의 것)"""
    return {tg: [dict(nm='세 대상 공통' if i == 7 else C.CUT_NM[i], who=c['who'], txt=tm.txt(C.cut_txt(c)), x=c['x'], unit='분' if c['meas'] == 'run' else c['unit'], until=None if c['until'] == '끝까지' else tm.txt(c['until'])) for i, c in enumerate(CUTS[tg])] for tg in CUTS}


def same18(days, a10c_doc, tm=L.TM0):
    """a10c 의 정해 둔 18줄과 견줌 → (견준 칸, 다른 칸, 다른 것)"""
    n = 0; diff = []
    for q in (a10c_doc or {}).get('days') or []:
        for tg, rows in q['r'].items():
            if q['d'] not in days or tg not in days[q['d']]['t']: continue
            for k, z in enumerate(rows):
                n += 1; y = pick(days[q['d']], tg, C.ROWS[tg][k], tm)
                if y != list(z): diff.append(f"{q['d']} {tg} {k + 1}: {y} ≠ {z}")
    return n, len(diff), diff


def build9(X, dates, prev=None, c9=None):
    """10:09 결정의 같은 자료(a10p.json 의 b). prev = 앞 계산의 b, c9 = a10c.build9 의 결과"""
    old = {d: v for d, v in ((prev or {}).get('days') or {}).items() if d >= C.FWD9}; days = {}; tm = L.TM9
    for d in [x for x in dates if x >= A.A10_FROM][-KEEP:]:
        r = old.get(d) or one_day(X, d, tm)
        if r is not None: days[d] = r
    n, bad, diff = same18(days, c9, tm); return dict(tm=R.hm(L.hms(tm.sig)), ck=tm.ck, fwd_from=C.FWD9, tin=[R.hm(t) for t in t_ins(tm)], txt={k: tm.txt(v) for k, v in C.TXT.items()}, cuts=cut_list(tm), chk=dict(n=n, diff=bad), days=days), diff


def build(X, dates, now, prev=None, a10c_doc=None):
    """a10p.json 의 내용. prev = 앞 계산의 a10p.json(12-28 부터의 날은 거기 적힌 것을 그대로 쓴다)"""
    old = {d: v for d, v in ((prev or {}).get('days') or {}).items() if d >= C.FWD} if (prev or {}).get('ver') == VER else {}; days = {}
    for d in [x for x in dates if x >= A.A10_FROM][-KEEP:]:
        r = old.get(d) if '나5' in ((old.get(d) or {}).get('c') or {}) else one_day(X, d)      # 10:15 조건(S-1229C)이 없던 때 적은 날은 한 번 다시 만든다 — 정해 둔 18줄과 같은지는 아래에서 견줌
        if r is not None: days[d] = r
    n, bad, diff = same18(days, a10c_doc); cuts = cut_list()
    doc = dict(built=now.strftime('%Y-%m-%d %H:%M KST'), ver=VER, fwd_from=C.FWD, tin=[R.hm(t) for t in T_INS], sizes=dict(pull=L.PULL, back=L.BACK, stop=STOPS), txt=C.TXT, combos=C.COMBOS, adds={tg: [dict(id=k, c=Y.plus(tg, k)) for k in Y.IDS] for tg in C.COMBOS}, cuts=cuts, chk=dict(n=n, diff=bad), days=days)
    return doc, diff

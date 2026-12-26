# 모의투자 연구소 — 패턴 탐색 S-1226P (2026-12-26 사용자 요청 "지금까지 데이터로 모의투자 연구소에 추가할 수 있는 매수·매도 투자 방식 조건 패턴 10가지 찾아")
#   고른 답: 찾고 등록까지 · 대상 = 코스피200 선물 + 지수 ETF + 개별 종목 + 옵션 · 자료 = 쌓인 것 전부 · 비용 뒤 이익이 10개가 안 되면 등급을 표시해 채움.
#   한 일: 가설 31개(꼴 514가지)와 고르는 기준을 계산 전에 적고(paper/research/s1226p_prereg.json) GitHub 시험용 계산(paper-try 51957645306, 저장 없음)으로
#         연구소 엔진 그대로 시험 → 앞 60% 날짜에서 뽑은 꼴이 뒤 40% 날짜에서도 비용 뒤 이익인 11개 가운데 10개를 여기에 둔다(결과: paper/research/s1226p_result.json).
#         종목 6개·옵션 3개·수급 1개 가설은 뒤 구간에서 비용 뒤 이익인 것이 없어 넣지 않았다(시험한 코드는 가지 paper-research-1226 에 그대로 있다).
#   주의: 모두 지난 자료를 본 뒤 고른 꼴이다 → forward=True(실전만 판정), 큰 흐름 따라 고르기(trend_pick) 후보에서도 뺀다(mined=True).
#         31개를 함께 시험했으므로 가장 좋은 것도 보정 값 q 가 0.39 다(우연으로도 나올 수 있는 크기). 처음 설정(default)은 앞 구간에서 뽑힌 꼴이고, 뒤 구간을 보고 바꾸지 않았다.
#   값 읽기: 선물 1분봉은 X.day('FUT', d), 태양 셋의 1분 값은 X.lead_px(d, …)(태양·그림자 묶음). 모두 '그 시각 전에 끝난 칸'만 쓴다.
from bisect import bisect_left
import numpy as np
import paper.agents as A

sec, hms, T_OUT, G, MODE, flip = A.sec, A.hms, A.T_OUT, A.G, A.MODE, A.flip
hm_ = lambda t: f"{int(t) // 10000:02d}:{int(t) // 100 % 100:02d}"
BOARD = '패턴 탐색'


def _c(X, key, fn):
    m = X.__dict__.setdefault('_mine', {})
    if key not in m: m[key] = fn()
    return m[key]


def _sgn(v, th): return 1 if v >= th else -1 if v <= -th else 0


def _logret(px):
    p = np.asarray(px, dtype=float); r = np.zeros_like(p)
    ok = (p[1:] > 0) & (p[:-1] > 0)
    with np.errstate(divide='ignore', invalid='ignore'): v = np.log(p[1:] / p[:-1])
    r[1:] = np.where(ok, v, 0.0)
    return r


def _roll(x, m):
    """끝이 t 인 m 분 합(앞쪽은 있는 만큼만) — 그 시각까지의 값만 쓴다(lead/core.py roll 과 같음)"""
    c = np.concatenate([[0.0], np.cumsum(x)]); i = np.arange(1, len(x) + 1)
    return c[i] - c[np.maximum(i - m, 0)]


def _no_overlap(idxs, hold):
    out = []; free = -1
    for t in idxs:
        if t >= free: out.append(int(t)); free = t + 1 + hold
    return out


def _after(T, mins=1): return hms(sec(T) + mins * 60)


# ---------------------------------------------------------------- 선물 하루 값
def _fut(X, d):
    """선물 하루: Day · 09:00 봉 자리(i9) · 09:00 시가(o9) · 거래량 배열(v, 없으면 None)"""
    def mk():
        f = X.day('FUT', d)
        if f is None: return None
        i9 = bisect_left(f.t, 90000)
        if i9 >= len(f.t) or f.t[i9] > 100500: return None
        v = None
        try:
            g = X.B['fut'].get(d); code = g.groupby('code')['v'].sum().idxmax(); g = g[g['code'] == code].sort_values('t')
            if len(g) == len(f.t): v = g['v'].to_numpy(float)
        except Exception: v = None
        return dict(f=f, i9=i9, o9=float(f.o[i9]), v=v)
    return _c(X, ('fut', d), mk)


def _fut_prev(X, d):
    """전 거래일의 선물 고가·저가·종가(오늘 가장 많이 거래된 월물의 전 거래일 값 — 월물이 바뀌는 날에도 같은 월물로 본다) → (H, L, C) 또는 None"""
    def mk():
        pv = X.prev.get(d); g = X.B['fut'].get(d); gp = X.B['fut'].get(pv) if pv else None
        if g is None or gp is None: return None
        code = g.groupby('code')['v'].sum().idxmax(); gp = gp[gp['code'] == code]
        if len(gp) < 200: return None
        gp = gp.sort_values('t')
        return float(gp['h'].max()), float(gp['l'].min()), float(gp['c'].iloc[-1])
    return _c(X, ('futprev', d), mk)


def _fut_rng(X, d):
    """선물 하루 폭(고가 ÷ 저가 − 1, %)"""
    def mk():
        f = X.day('FUT', d)
        return None if f is None or len(f.t) < 200 else float((f.h.max() / f.l.min() - 1) * 100)
    return _c(X, ('futrng', d), mk)


def _two(X, d, p, levels, t_from, note_fn, t_last=140000):
    """위·아래 두 자리에 닿으면 들어가는 주문 두 개(순방향 = 닿은 쪽으로, 역방향 = 반대로). levels = ((+1, 값), (−1, 값)) — 선물 값. 14:00 까지 닿지 않으면 쉼"""
    fx = _fut(X, d)
    if fx is None: return []
    f = fx['f']; out = []
    for dn, lv in levels:
        if lv is None: continue
        U = (lv / f.pc - 1) * 100
        pl = A.veh_plan(X, d, flip(dn, p), p['veh'], t_from, T_OUT, sl_und=p.get('sl', 0), touch_level=U, t_last=t_last, note=note_fn(dn, lv))
        if pl: out.append(pl)
    return out


def _timed(X, d, p, dn, T, note, hold=None, t_out=None):
    """정한 시각 T 에 방향을 정하는 꼴의 공통 주문 — T 전에 끝난 봉까지만 보고 1분 뒤 봉 시가에 들어간다"""
    if not dn: return []
    t_in = _after(T)
    if t_out is None: t_out = min(T_OUT, hms(sec(t_in) + hold * 60)) if hold else T_OUT
    if t_out <= t_in: return []
    pl = A.veh_plan(X, d, flip(dn, p), p.get('veh', 'fut'), t_in, t_out, sl_und=p.get('sl', 0), note=note)
    return [pl] if pl else []


# ---------------------------------------------------------------- ① 변동성 돌파(전일 폭)
def vbrk_plans(X, d, p):
    fx = _fut(X, d); pr = _fut_prev(X, d)
    if fx is None or pr is None: return []
    R = pr[0] - pr[1]
    if R <= 0: return []
    o = fx['o9']
    return _two(X, d, p, ((1, o + p['k'] * R), (-1, o - p['k'] * R)), 90100,
                lambda dn, lv: f"09:00 시가 {o:.2f} {'+' if dn > 0 else '−'} 전일 폭 {R:.2f} × {p['k']} = {lv:.2f} 에 닿음")


# ---------------------------------------------------------------- ⑨ 장 초반 범위 돌파 / ⑤ 전일 폭 국면 + 범위 돌파
def _or(X, d, win):
    fx = _fut(X, d)
    if fx is None: return None
    f = fx['f']; T = hms(sec(90000) + win * 60); i1 = bisect_left(f.t, T)
    if i1 - fx['i9'] < win * 0.8: return None
    hi = float(f.h[fx['i9']:i1].max()); lo = float(f.l[fx['i9']:i1].min())
    return None if hi <= lo else (hi, lo, T)


def orb_plans(X, d, p):
    r = _or(X, d, p['win'])
    if r is None: return []
    hi, lo, T = r
    return _two(X, d, p, ((1, hi), (-1, lo)), T, lambda dn, lv: f"장 초반 {p['win']}분 {'고가' if dn > 0 else '저가'} {lv:.2f} 에 닿음")


def rngreg_plans(X, d, p):
    i = bisect_left(X.dates, d)
    if i < 22: return []
    rs = [_fut_rng(X, q) for q in X.dates[i - 21:i]]
    if any(v is None for v in rs): return []
    last = rs[-1]
    if p['cond'] == '전일 폭이 7일 중 가장 좁음':
        if last > min(rs[-7:]) + 1e-12: return []
    elif p['cond'] == '전일 폭이 4일 중 가장 좁음':
        if last > min(rs[-4:]) + 1e-12: return []
    else:                                                                # 전일 폭이 20일 평균의 1.5배 이상
        if last < 1.5 * float(np.mean(rs[:-1])): return []
    r = _or(X, d, p['win'])
    if r is None: return []
    hi, lo, T = r
    return _two(X, d, p, ((1, hi), (-1, lo)), T, lambda dn, lv: f"{p['cond']}(전일 폭 {last:.2f}%) · 장 초반 {p['win']}분 {'고가' if dn > 0 else '저가'} {lv:.2f} 에 닿음")


# ---------------------------------------------------------------- ⑧ 그날 범위 안의 자리(추세일)
def hlpos_plans(X, d, p):
    fx = _fut(X, d)
    if fx is None: return []
    f = fx['f']; i = bisect_left(f.t, p['T'])
    if i - fx['i9'] < 30: return []
    hi = float(f.h[fx['i9']:i].max()); lo = float(f.l[fx['i9']:i].min()); now = float(f.c[i - 1])
    rng = (hi / lo - 1) * 100
    if rng < p['rmin'] or hi <= lo: return []
    pos = (now - lo) / (hi - lo)
    dn = 1 if pos >= 0.9 else -1 if pos <= 0.1 else 0
    return _timed(X, d, p, dn, p['T'], f"{hm_(p['T'])} 값이 그날 범위(폭 {rng:.2f}%)의 {pos * 100:.0f}% 자리")


# ---------------------------------------------------------------- ② 시가 갭 + 첫 5분
def gapdrive_plans(X, d, p):
    fx = _fut(X, d)
    if fx is None: return []
    f = fx['f']; a = f.at(90500)
    if a is None: return []
    gap = (fx['o9'] / f.pc - 1) * 100; r5 = (a / fx['o9'] - 1) * 100
    if abs(gap) < p['g'] or abs(r5) < 0.1: return []
    if (p['cond'] == '갭과 같은 방향') != ((gap > 0) == (r5 > 0)): return []
    return _timed(X, d, p, 1 if r5 > 0 else -1, 90500, f"시가 갭 {gap:+.2f}% · 첫 5분 {r5:+.2f}%({p['cond']})", t_out=p['t_out'])


# ---------------------------------------------------------------- ⑩ 선물과 KODEX 200 의 벌어짐
def basis_plans(X, d, p):
    fx = _fut(X, d); k = X.day('K200', d)
    if fx is None or k is None: return []
    a = fx['f'].at(p['T']); b = k.at(p['T'])
    if a is None or b is None: return []
    dv = ((a / fx['o9']) / (b / float(k.o[0])) - 1) * 100
    return _timed(X, d, p, _sgn(dv, p['th']), p['T'], f"{hm_(p['T'])} 시가 대비 선물이 KODEX 200 보다 {dv:+.2f}%p 더 감", hold=p['hold'])


# ---------------------------------------------------------------- ⑥ 전일 종가 자리 / ⑦ 전일 큰 움직임 뒤
def clv_plans(X, d, p):
    pr = _fut_prev(X, d)
    if pr is None or pr[0] <= pr[1]: return []
    cl = (pr[2] - pr[1]) / (pr[0] - pr[1])
    dn = 1 if cl >= p['cut'] else -1 if cl <= 1 - p['cut'] else 0
    if not dn or p['t_out'] <= p['t_in']: return []
    pl = A.veh_plan(X, d, flip(dn, p), p['veh'], p['t_in'], p['t_out'], note=f"전일 종가가 전일 범위의 {cl * 100:.0f}% 자리")
    return [pl] if pl else []


def prevbig_plans(X, d, p):
    pv = X.prev.get(d); fp = X.day('FUT', pv) if pv else None
    if fp is None: return []
    r = (float(fp.c[-1]) / fp.pc - 1) * 100
    dn = _sgn(r, p['th'])
    if not dn: return []
    pl = A.veh_plan(X, d, flip(dn, p), p['veh'], p['t_in'], T_OUT, note=f"전 거래일 선물 등락 {r:+.2f}%")
    return [pl] if pl else []


# ---------------------------------------------------------------- ③ 거래량이 터진 1분 봉
def _vol_ev(X, d, mult):
    def mk():
        fx = _fut(X, d)
        if fx is None or fx['v'] is None: return []
        f = fx['f']; v = np.nan_to_num(fx['v']); ev = []
        lo = bisect_left(f.t, 92000); hi = bisect_left(f.t, 143100)
        for j in range(max(lo, fx['i9'] + 20), hi):
            med = float(np.median(v[j - 20:j]))
            if med <= 0 or v[j] < mult * med: continue
            r = (float(f.c[j]) / float(f.o[j]) - 1) * 100
            if abs(r) >= 0.1: ev.append((j, 1 if r > 0 else -1, r, float(v[j] / med)))
        return ev
    return _c(X, ('volev', d, mult), mk)


def volspike_plans(X, d, p):
    ev = _vol_ev(X, d, p['mult'])
    if not ev: return []
    f = _fut(X, d)['f']; h = p['hold']
    out = []; free = -1
    for j, dn, r, x in ev:
        if j < free or j + 1 >= len(f.t): continue
        free = j + 1 + h; t_in = int(f.t[j + 1]); t_out = min(T_OUT, hms(sec(t_in) + h * 60))
        if t_out <= t_in: continue
        pl = A.veh_plan(X, d, flip(dn, p), p['veh'], t_in, t_out, note=f"{hm_(f.t[j])} 1분 거래량이 직전 20분 중앙값의 {x:.0f}배 · 그 봉 {r:+.2f}%")
        if pl: out.append(pl)
    return out


# ---------------------------------------------------------------- ④ 오전 태양 급락 뒤 매수(태양·그림자 판 lead/reg.py 에 2026-12-13 얼려 둔 꼴 그대로)
SUN = ('402340', '000660', '105560'); SUN_NM = 'SK스퀘어·SK하이닉스·KB금융'


def _sunS(X, d):
    def mk():
        px = X.lead_px(d, SUN) if hasattr(X, 'lead_px') else None
        if not px or len(px) < 2: return None
        S = np.mean([_roll(_logret(px[c]), 20) for c in SUN if c in px], axis=0); w = S[5:]
        return S, float((w ** 2).sum()), float(len(w))
    return _c(X, ('sunS', d), mk)


def sun_sig(X, d):
    """그날의 신호: [(들어가는 시각, 나오는 시각, 평소의 몇 배)] — 09:05~10:30 에 태양 셋 평균의 20분 등락이 앞 20거래일(묶음이 있는 날) 평소 크기의 −1.5배 이하,
    다음 분에 들어가 60분 뒤 나옴(들고 있는 동안의 신호는 버림)"""
    def mk():
        days = getattr(X, 'lead_days', []); i = bisect_left(days, d)
        if i < 20 or i >= len(days) or days[i] != d: return []
        cur = _sunS(X, d)
        if cur is None: return []
        prev = [x for x in (_sunS(X, q) for q in days[i - 20:i]) if x is not None]
        nn = sum(x[2] for x in prev)
        if nn < 100: return []
        sg = float(np.sqrt(sum(x[1] for x in prev) / nn)); z = cur[0] / sg
        ts = _no_overlap([t for t in range(5, 91) if z[t] <= -1.5 and t + 1 + 60 < 380], 60)
        return [(hms(sec(90000) + (t + 1) * 60), hms(sec(90000) + (t + 61) * 60), float(z[t])) for t in ts]
    return _c(X, ('sunsig', d), mk)


def sunshock_plans(X, d, p):
    out = []
    for t_in, t_out, z in sun_sig(X, d):
        pl = A.veh_plan(X, d, 1, p['veh'], t_in, t_out, note=f"태양 셋({SUN_NM}) 20분 등락이 평소의 {z:+.1f}배 → 60분 매수")
        if pl: pl['alt'].update(uncond=True, t_in=94500, t_out=104500, dn=1); out.append(pl)      # 한쪽만 거래 — 견줄 값은 뒤 구간 모든 날 09:45 매수 → 10:45 매도(신호 시각대의 가운데)
    return out


# ================================================================ 등록한 10개 — 처음 설정 = 앞 구간에서 뽑힌 꼴(뒤 구간을 보고 바꾸지 않음), 시험할 꼴 = 계산 전에 적어 둔 그대로
_WHY = ' 패턴 탐색 S-1226P(2026-12-26)에서 지난 1년 분봉을 본 뒤 고른 꼴이라 지난 성적은 좋게 보일 수 있다 — 판정은 등록 다음 거래일부터의 실전으로만.'


def _a(id_, name, time, plans, desc, default, grid, **kw):
    return dict(id='m_' + id_, board=BOARD, name=name, time=time, plans=plans, desc=desc + _WHY, default=default, grid=grid, forward=True, mined=True, **kw)


FV = ['fut', 'lev']
MINED = [
    _a('vbrk', '① 변동성 돌파(전일 폭)', '09:01~14:00', vbrk_plans,
       '09:00 선물 시가에서 전일 선물 폭(고가−저가)의 k배만큼 오른 자리에 닿으면 사고, k배만큼 내린 자리에 닿으면 판다(역방향은 반대로). 14:00 까지 닿지 않으면 쉬고, 15:15 에 정리한다. '
       '[시험] 앞 120건 +0.24% · 뒤 69건 +0.39%(p 0.025) — 이익 후보. 12년 일별 어림으로는 10년 평균이 거의 0 이고 변동이 큰 해(2020·2026)에만 뚜렷했다.',
       G(k=0.5, veh='fut', sl=1.0, mode='순방향'), G(k=[0.3, 0.5, 0.7], veh=FV, sl=[0, 1.0], mode=MODE)),
    _a('gapdrive', '② 시가 갭 + 첫 5분 되돌림', '09:05', gapdrive_plans,
       '시가 갭이 기준 이상인 날, 첫 5분이 갭과 같은 방향(또는 반대 방향)일 때 첫 5분의 방향(순방향)이나 그 반대(역방향)로 09:06 에 들어간다. '
       '고른 꼴 = 갭과 같은 쪽으로 첫 5분이 더 간 날 그 반대로 들어가 11:00 에 정리. [시험] 앞 46건 +0.28% · 뒤 39건 +0.58%(p 0.043) — 이익 후보. 이익의 절반 넘게가 2026-07 한 달에서 나왔다.',
       G(cond='갭과 같은 방향', g=0.3, t_out=110000, veh='fut', mode='역방향'), G(cond=['갭과 같은 방향', '갭과 반대 방향'], g=[0.3, 1.0], t_out=[110000, T_OUT], veh=['fut'], mode=MODE)),
    _a('volspike', '③ 거래량이 터진 1분 봉 따라가기', '09:20~14:30', volspike_plans,
       '선물 1분 거래량이 직전 20분 중앙값의 3·5배 이상이고 그 봉이 0.1% 이상 움직였을 때, 그 방향(순방향)이나 반대(역방향)로 다음 봉에 들어가 5·15·30분 든다. '
       '고른 꼴 = 5배 · 따라가기 · 30분. [시험] 앞 30건 +0.19% · 뒤 22건 +0.21%(p 0.068) — 관찰 후보(건수 적음).',
       G(mult=5, hold=30, veh='fut', mode='순방향'), G(mult=[3, 5], hold=[5, 15, 30], veh=['fut'], mode=MODE)),
    _a('sunshock', '④ 오전 태양 급락 뒤 매수', '09:05~10:30', sunshock_plans,
       f'09:05~10:30 에 태양 셋({SUN_NM}) 평균의 20분 등락이 앞 20거래일 평소 크기의 −1.5배 이하로 빠지면 다음 분에 사서 60분 뒤 판다(선물·KODEX 레버리지·KODEX 200). '
       '태양·그림자 판에 2026-12-13 얼려 둔 꼴 그대로다(lead/reg.py). [시험] 앞 129건 +0.21% · 뒤 86건 +0.07%(p 0.29) — 관찰 후보. 얼린 뒤(12/11~12/24) 10건은 합계 −0.35%.',
       G(veh='fut'), G(veh=['fut', 'lev', 'etf']), one_side=True),
    _a('rngreg', '⑤ 전일 좁은 폭 뒤 범위 돌파', '09:15~14:00', rngreg_plans,
       '전일 선물 폭이 아주 좁았거나(4·7일 중 가장 좁음) 아주 넓었던(20일 평균의 1.5배 이상) 다음 날에만, 장 초반(15·30분) 고가에 닿으면 사고 저가에 닿으면 판다(역방향은 반대로). 15:15 에 정리. '
       '고른 꼴 = 7일 중 가장 좁은 날 다음 날 · 30분 범위. [시험] 앞 22건 +0.34% · 뒤 21건 +0.73%(p 0.038) — 약한 후보(같은 날 무조건 매도 +0.86% 보다 못함, 이익이 다섯 날에 몰림).',
       G(cond='전일 폭이 7일 중 가장 좁음', win=30, veh='fut', sl=0, mode='순방향'),
       G(cond=['전일 폭이 7일 중 가장 좁음', '전일 폭이 4일 중 가장 좁음', '전일 폭이 20일 평균의 1.5배 이상'], win=[15, 30], veh=['fut'], sl=[0], mode=MODE)),
    _a('clv', '⑥ 전일 종가 자리', '전 거래일', clv_plans,
       '전일 선물 종가가 전일 범위의 위쪽(80·90% 이상)이면 다음 날 사고 아래쪽이면 판다(역방향은 반대로). '
       '고른 꼴 = 09:30 에 들어가 11:00 에 정리. [시험] 앞 73건 +0.15% · 뒤 50건 +0.22%(p 0.15) — 약한 후보(같은 날 무조건 매도보다 못함, 좋은 다섯 날을 빼면 0 아래).',
       G(cut=0.8, t_in=93000, t_out=110000, veh='fut', mode='순방향'), G(cut=[0.8, 0.9], t_in=[90000, 93000], t_out=[110000, T_OUT], veh=['fut'], mode=MODE)),
    _a('prevbig', '⑦ 전일 큰 움직임 뒤 반대로', '전 거래일', prevbig_plans,
       '전 거래일 선물 등락이 기준 이상이면 다음 날 장중에 같은 방향(순방향)이나 반대(역방향)로 15:15 까지 든다. '
       '고른 꼴 = ±1% 이상 · 반대로 · 09:00 진입. [시험] 앞 115건 +0.55% · 뒤 77건 +0.30%(p 0.17) — 약한 후보. '
       '12년 일별 어림에서는 2016~2025 열 해 가운데 아홉 해가 손실(2015~2024 평균 −0.12%)이고 2026년만 이익이라, 올해 장의 쏠림일 가능성이 크다.',
       G(th=1.0, t_in=90000, veh='fut', mode='역방향'), G(th=[1.0, 2.0, 3.0], t_in=[90000, 93000], veh=['fut'], mode=MODE)),
    _a('hlpos', '⑧ 그날 범위 안의 자리(추세일)', '11:00·13:00·14:00', hlpos_plans,
       '정한 시각에 선물 값이 그날 범위의 위 10% 안이면 사고 아래 10% 안이면 판다(역방향은 반대로). 그날 폭이 기준보다 좁으면 쉰다. 15:15 에 정리. '
       '고른 꼴 = 11:00 · 그날 폭 1.5% 이상. [시험] 앞 34건 +0.55% · 뒤 20건 +0.19%(p 0.30) — 약한 후보(건수 적음, 좋은 다섯 날을 빼면 거의 0).',
       G(T=110000, rmin=1.5, veh='fut', mode='순방향'), G(T=[110000, 130000, 140000], rmin=[0.7, 1.5], veh=FV, mode=MODE)),
    _a('orb', '⑨ 장 초반 범위 돌파', '09:15~14:00', orb_plans,
       '장 초반(15·30·60분) 선물 고가에 다시 닿으면 사고 저가에 닿으면 판다(역방향은 반대로). 14:00 까지 닿지 않으면 쉬고, 15:15 에 정리한다. '
       '고른 꼴 = 30분 범위 · 손절 0.7%. [시험] 앞 202건 +0.11% · 뒤 131건 +0.05%(p 0.31) — 약한 후보(적중 33% — 작게 자주 잃고 가끔 크게 얻는 꼴, 좋은 다섯 날을 빼면 0 아래).',
       G(win=30, veh='fut', sl=0.7, mode='순방향'), G(win=[15, 30, 60], veh=FV, sl=[0, 0.7], mode=MODE)),
    _a('basis', '⑩ 선물이 KODEX 200 보다 더 간 쪽', '10:00~14:00', basis_plans,
       '정한 시각에 시가 대비로 선물이 KODEX 200 보다 기준 이상 더 갔으면 그 방향(순방향)이나 반대(역방향)로 들어간다. '
       '고른 꼴 = 14:00 · 0.15%p 이상 · 30분. [시험] 앞 70건 +0.11% · 뒤 31건 +0.04%(p 0.34) — 약한 후보(좋은 다섯 날을 빼면 0 아래).',
       G(T=140000, th=0.15, hold=30, veh='fut', mode='순방향'), G(T=[100000, 110000, 130000, 140000], th=[0.05, 0.15], hold=[30, 0], veh=['fut'], mode=MODE)),
]

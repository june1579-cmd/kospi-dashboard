# 모의투자 연구소 — 패턴 탐색 S-1226 (2026-12-26 사용자 요청 "지금까지 데이터로 모의투자 연구소에 추가할 수 있는 매수·매도 투자 방식 조건 패턴 10가지 찾아")
#   고른 답: 찾고 등록까지 · 대상 = 코스피200 선물 + 지수 ETF + 개별 종목 + 옵션 · 자료 = 쌓인 것 전부 · 모자라면 등급을 표시해 10개를 채움.
#   이 파일의 에이전트는 모두 지난 자료를 본 뒤 만든 꼴이다 → forward=True(실전만 판정), 큰 흐름 따라 고르기(trend_pick) 후보에서도 뺀다(mined=True).
#   가설과 고르는 기준은 계산 전에 paper/research/s1226_prereg.json 에 적어 두었다(결과를 본 뒤 꼴을 고치지 않는다).
#   값 읽기: 선물·ETF 는 X.day(...) 의 1분봉, 종목·시장 폭은 X.lead(d)(태양·그림자 묶음 — 고가·저가 없음), 수급은 X.flow·X.flowx. 모두 '그 시각 전에 끝난 칸'만 쓴다.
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
    """위·아래 두 자리에 닿으면 들어가는 주문 두 개(순방향 = 닿은 쪽으로, 역방향 = 반대로). levels = ((+1, 값), (−1, 값)) — 선물 값"""
    fx = _fut(X, d)
    if fx is None: return []
    f = fx['f']; out = []
    for dn, lv in levels:
        if lv is None: continue
        U = (lv / f.pc - 1) * 100
        pl = A.veh_plan(X, d, flip(dn, p), p['veh'], t_from, T_OUT, sl_und=p.get('sl', 0), touch_level=U, t_last=t_last, note=note_fn(dn, lv))
        if pl: out.append(pl)
    return out


# ---------------------------------------------------------------- 1. 변동성 돌파(전일 폭)
def vbrk_plans(X, d, p):
    fx = _fut(X, d); pr = _fut_prev(X, d)
    if fx is None or pr is None: return []
    R = pr[0] - pr[1]
    if R <= 0: return []
    o = fx['o9']
    return _two(X, d, p, ((1, o + p['k'] * R), (-1, o - p['k'] * R)), 90100,
                lambda dn, lv: f"09:00 시가 {o:.2f} {'+' if dn > 0 else '−'} 전일 폭 {R:.2f} × {p['k']} = {lv:.2f} 에 닿음")


# ---------------------------------------------------------------- 2. 장 초반 범위 돌파 / 16. 전일 폭 국면 + 범위 돌파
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


# ---------------------------------------------------------------- 3. 전일 고가·저가
def pdhl_plans(X, d, p):
    fx = _fut(X, d); pr = _fut_prev(X, d)
    if fx is None or pr is None: return []
    H, L, _ = pr
    if not (L < fx['o9'] < H): return []                                 # 시가가 전일 범위 안일 때만
    return _two(X, d, p, ((1, H), (-1, L)), 90100, lambda dn, lv: f"전일 {'고가' if dn > 0 else '저가'} {lv:.2f} 에 닿음")


# ---------------------------------------------------------------- 20. 전일 종가 회복·이탈(갭이 난 날)
def pcx_plans(X, d, p):
    fx = _fut(X, d)
    if fx is None: return []
    f = fx['f']; gap = (fx['o9'] / f.pc - 1) * 100
    if abs(gap) < p['g']: return []
    dn = 1 if gap < 0 else -1                                            # 갭 하락 뒤 전일 종가를 되찾으면 상승 쪽, 갭 상승 뒤 전일 종가를 내주면 하락 쪽
    return _two(X, d, p, ((dn, f.pc),), 90100, lambda dn_, lv: f"시가 갭 {gap:+.2f}% 뒤 전일 종가 {lv:.2f} 에 닿음")


# ---------------------------------------------------------------- 정한 시각에 방향을 정하는 꼴의 공통 주문
def _timed(X, d, p, dn, T, note, hold=None, t_out=None):
    if not dn: return []
    t_in = _after(T)
    if t_out is None: t_out = min(T_OUT, hms(sec(t_in) + hold * 60)) if hold else T_OUT
    if t_out <= t_in: return []
    pl = A.veh_plan(X, d, flip(dn, p), p.get('veh', 'fut'), t_in, t_out, sl_und=p.get('sl', 0), note=note)
    return [pl] if pl else []


# ---------------------------------------------------------------- 4. 그날 범위 안의 자리(추세일)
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


# ---------------------------------------------------------------- 5. 거래량 가중 평균가(VWAP)와의 거리
def vwap_plans(X, d, p):
    fx = _fut(X, d)
    if fx is None or fx['v'] is None: return []
    f = fx['f']; i = bisect_left(f.t, p['T']); i9 = fx['i9']
    if i - i9 < 30: return []
    v = np.nan_to_num(fx['v'][i9:i]); c = f.c[i9:i]
    if v.sum() <= 0: return []
    vw = float((c * v).sum() / v.sum()); dev = (float(f.c[i - 1]) / vw - 1) * 100
    return _timed(X, d, p, _sgn(dev, p['th']), p['T'], f"{hm_(p['T'])} 값이 거래량 가중 평균가보다 {dev:+.2f}%", hold=p['hold'])


# ---------------------------------------------------------------- 6. 시가 갭 + 첫 5분
def gapdrive_plans(X, d, p):
    fx = _fut(X, d)
    if fx is None: return []
    f = fx['f']; a = f.at(90500)
    if a is None: return []
    gap = (fx['o9'] / f.pc - 1) * 100; r5 = (a / fx['o9'] - 1) * 100
    if abs(gap) < p['g'] or abs(r5) < 0.1: return []
    if (p['cond'] == '갭과 같은 방향') != ((gap > 0) == (r5 > 0)): return []
    return _timed(X, d, p, 1 if r5 > 0 else -1, 90500, f"시가 갭 {gap:+.2f}% · 첫 5분 {r5:+.2f}%({p['cond']})", t_out=p['t_out'])


# ---------------------------------------------------------------- 7. 첫 1분 봉
def firstbar_plans(X, d, p):
    fx = _fut(X, d)
    if fx is None: return []
    f = fx['f']; i9 = fx['i9']
    if f.t[i9] != 90000: return []
    r1 = (float(f.c[i9]) / float(f.o[i9]) - 1) * 100
    return _timed(X, d, p, _sgn(r1, p['th']), 90100, f"09:00 첫 1분 봉 {r1:+.2f}%", hold=p['hold'])


# ---------------------------------------------------------------- 8. 장 끝 흐름
def lasthalf_plans(X, d, p):
    fx = _fut(X, d)
    if fx is None: return []
    f = fx['f']; T = p['T']; now = f.at(T); b = f.at(hms(sec(T) - 1800))
    if now is None or b is None: return []
    rd = (now / fx['o9'] - 1) * 100; r30 = (now / b - 1) * 100
    if p['sig'] == '하루 등락': dn = _sgn(rd, p['th'])
    elif p['sig'] == '직전 30분': dn = _sgn(r30, p['th'] / 2)
    else: dn = _sgn(rd, p['th']) if (rd * r30 > 0 and abs(r30) >= 0.1) else 0            # 둘 다 같은 방향
    return _timed(X, d, p, dn, T, f"{hm_(T)} 까지 하루 등락 {rd:+.2f}% · 직전 30분 {r30:+.2f}%")


# ---------------------------------------------------------------- 18. 오전 흐름 → 점심 눌림 → 오후
def ampm_plans(X, d, p):
    fx = _fut(X, d)
    if fx is None: return []
    f = fx['f']; a = f.at(113000); b = f.at(130000)
    if a is None or b is None: return []
    rm = (a / fx['o9'] - 1) * 100; rl = (b / a - 1) * 100
    dn = _sgn(rm, p['th'])
    if dn and p['pull'] == '눌림 있을 때만' and rl * dn >= 0: dn = 0
    return _timed(X, d, p, dn, 130000, f"오전(09:00→11:30) {rm:+.2f}% · 점심(11:30→13:00) {rl:+.2f}%")


# ---------------------------------------------------------------- 19. 선물과 KODEX 200 의 벌어짐
def basis_plans(X, d, p):
    fx = _fut(X, d); k = X.day('K200', d)
    if fx is None or k is None: return []
    a = fx['f'].at(p['T']); b = k.at(p['T'])
    if a is None or b is None: return []
    dv = ((a / fx['o9']) / (b / float(k.o[0])) - 1) * 100
    return _timed(X, d, p, _sgn(dv, p['th']), p['T'], f"{hm_(p['T'])} 시가 대비 선물이 KODEX 200 보다 {dv:+.2f}%p 더 감", hold=p['hold'])


# ---------------------------------------------------------------- 14. 전일 종가 자리 / 15. 전일 큰 움직임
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


# ---------------------------------------------------------------- 17. 저녁 야간선물 초반 흐름
def eve_plans(X, d, p):
    n = X.day('NFUT', d)
    if n is None or len(n.t) < 30: return []
    if p['ref'] == '시작 갭':
        r = (float(n.o[0]) / n.pc - 1) * 100; T = 180100; note = f"야간선물 시작 갭 {r:+.2f}%(주간 종가 대비)"
    else:
        w = 15 if p['ref'] == '첫 15분 등락' else 30; T = hms(sec(180000) + w * 60); a = n.at(T)
        if a is None: return []
        r = (a / float(n.o[0]) - 1) * 100; note = f"야간선물 첫 {w}분 {r:+.2f}%"
    dn = flip(_sgn(r, p['th']), p)
    t_in = _after(T)
    if not dn or p['t_out'] <= t_in: return []
    return [dict(inst='NFUT', side=dn, t_in=t_in, t_out=p['t_out'], dir=dn, note=note, alt=dict(inst='NFUT', t_out=p['t_out'], sl=0))]


# ---------------------------------------------------------------- 13. 선물 급변 뒤 되돌림(언제든) / 21. 거래량이 터진 1분 봉
def _futS(X, d, m):
    def mk():
        fx = _fut(X, d)
        if fx is None: return None
        f = fx['f']; t = f.t[fx['i9']:]; c = f.c[fx['i9']:][t <= 151900]
        if len(c) < 300: return None
        S = _roll(_logret(c), m); w = S[5:]
        return S, float((w ** 2).sum()), float(len(w))
    return _c(X, ('futS', d, m), mk)


def shock_plans(X, d, p):
    cur = _futS(X, d, p['m']); i = bisect_left(X.dates, d)
    if cur is None or i < 20: return []
    prev = [x for x in (_futS(X, q, p['m']) for q in X.dates[i - 20:i]) if x is not None]
    nn = sum(x[2] for x in prev)
    if nn < 100: return []
    sg = float(np.sqrt(sum(x[1] for x in prev) / nn)); z = cur[0] / sg; h = p['hold']; fx = _fut(X, d); f = fx['f']; i9 = fx['i9']
    both = p['side'] == '양쪽'
    ts0 = [t for t in range(5, min(len(z), 331)) if (z[t] <= -p['z'] or (both and z[t] >= p['z']))]
    out = []
    for t in _no_overlap(ts0, h):
        k = i9 + t + 1
        if k >= len(f.t): continue
        dn = 1 if z[t] < 0 else -1; t_in = int(f.t[k]); t_out = min(T_OUT, hms(sec(t_in) + h * 60))
        if t_out <= t_in: continue
        pl = A.veh_plan(X, d, dn, p['veh'], t_in, t_out, note=f"선물 {p['m']}분 등락이 평소의 {z[t]:+.1f}배 → 되돌림 쪽")
        if pl:
            if not both: pl['alt'].update(uncond=True, t_in=100000, t_out=hms(sec(100000) + h * 60), dn=1)
            out.append(pl)
    return out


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


# ---------------------------------------------------------------- 태양·그림자 묶음(500종목 1분)
def _L(X, d): return X.lead(d) if hasattr(X, 'lead') else None


def _uni(X, d, U):
    """그날 볼 종목: 전 거래일 거래대금 상위 U 가운데 오늘 묶음에도 있고 봉이 300개 이상인 것 → (오늘 행 번호, 코드, 전 거래일 종가)"""
    def mk():
        L = _L(X, d); pv = X.prev.get(d); P = _L(X, pv) if pv else None
        if L is None or P is None: return None
        cs = [P['codes'][i] for i in np.argsort(-P['dval'], kind='stable')[:U]]
        cs = [c for c in cs if c in L['row'] and L['nbar'][L['row'][c]] >= 300]
        if len(cs) < U * 0.5: return None
        return np.array([L['row'][c] for c in cs], int), cs, np.array([float(P['px'][P['row'][c]][-1]) for c in cs])
    return _c(X, ('uni', d, U), mk)


def _ret_open(X, d, T, rows):
    """시가(09:00 칸 시가) 대비 T 전에 끝난 마지막 칸까지의 등락(%)"""
    L = _L(X, d); i = bisect_left(L['t'], T)
    if i < 2: return None
    return (L['px'][rows, i - 1].astype(float) / L['op'][rows, 0].astype(float) - 1) * 100


def _fut_ret(X, d, T):
    fx = _fut(X, d)
    if fx is None: return None
    a = fx['f'].at(T)
    return None if a is None else (a / fx['o9'] - 1) * 100


# ---------------------------------------------------------------- 10. 시장 폭 / 11. 지수와 시장 폭이 엇갈림 / 12. 반도체 두 종목과 나머지
def _adv(X, d, T):
    u = _uni(X, d, 200)
    if u is None: return None
    r = _ret_open(X, d, T, u[0])
    return None if r is None else float((r > 0).mean())


def breadth_plans(X, d, p):
    a = _adv(X, d, p['T'])
    if a is None: return []
    dn = 1 if a >= p['hi'] else -1 if a <= 1 - p['hi'] else 0
    return _timed(X, d, p, dn, p['T'], f"{hm_(p['T'])} 거래대금 상위 200종목 가운데 시가보다 오른 종목 {a * 100:.0f}%", hold=p['hold'])


def diverge_plans(X, d, p):
    a = _adv(X, d, p['T']); rf = _fut_ret(X, d, p['T'])
    if a is None or rf is None: return []
    dn = -1 if (rf >= p['th'] and a <= 0.45) else 1 if (rf <= -p['th'] and a >= 0.55) else 0      # 순방향 = 시장 폭 쪽(지수만 간 것을 되돌린다고 봄)
    return _timed(X, d, p, dn, p['T'], f"{hm_(p['T'])} 선물 {rf:+.2f}% 인데 오른 종목은 {a * 100:.0f}%", hold=p['hold'])


HEAVY = ('005930', '000660')


def heavy2_plans(X, d, p):
    u = _uni(X, d, 100); L = _L(X, d)
    if u is None or any(c not in L['row'] for c in HEAVY): return []
    rows = np.array([i for i, c in zip(u[0], u[1]) if c not in HEAVY], int)
    r = _ret_open(X, d, p['T'], rows); rh = _ret_open(X, d, p['T'], np.array([L['row'][c] for c in HEAVY], int))
    if r is None or rh is None or not len(r): return []
    sp = float(rh.mean() - r.mean())
    return _timed(X, d, p, _sgn(sp, p['th']), p['T'], f"{hm_(p['T'])} 삼성전자·SK하이닉스 평균이 나머지 대형주보다 {sp:+.2f}%p", hold=p['hold'])


# ---------------------------------------------------------------- 9. 오전 태양 급락 뒤 매수(lead/reg.py 의 얼린 꼴 그대로) + 종목·옵션으로 받는 꼴
SUN = ('402340', '000660', '105560'); SUN_NM = 'SK스퀘어·SK하이닉스·KB금융'


def _sunS(X, d):
    def mk():
        L = _L(X, d)
        if L is None: return None
        rows = [L['row'][c] for c in SUN if c in L['row']]
        if len(rows) < 2: return None
        S = np.mean([_roll(_logret(L['px'][i][:380]), 20) for i in rows], axis=0); w = S[5:]
        return S, float((w ** 2).sum()), float(len(w))
    return _c(X, ('sunS', d), mk)


def sun_sig(X, d):
    """그날의 신호: [(들어가는 시각, 나오는 시각, 평소의 몇 배)] — 09:05~10:30 에 태양 셋 평균의 20분 등락이 앞 20거래일 평소 크기의 −1.5배 이하, 다음 분에 들어가 60분 뒤 나옴(겹치면 앞 것만)"""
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
        if pl: pl['alt'].update(uncond=True, t_in=94500, t_out=104500, dn=1); out.append(pl)
    return out


SSHOCK = {'태양 3종목': SUN, 'SK하이닉스': ('000660',), '삼성전자': ('005930',)}


def sshock_plans(X, d, p):
    return [dict(inst='LSTK:' + c, side=1, t_in=t_in, t_out=t_out, dir=1, note=f"태양 셋 20분 등락이 평소의 {z:+.1f}배 → {p['who']} 60분 매수",
                 alt=dict(inst='K200', t_out=t_out, sl=0, long_only=True)) for t_in, t_out, z in sun_sig(X, d) for c in SSHOCK[p['who']]]


def oshock_plans(X, d, p):
    sg = sun_sig(X, d)
    if not sg: return []
    t_in, t_out, z = sg[0]                                               # 그날 첫 신호만
    note = f"태양 셋 20분 등락이 평소의 {z:+.1f}배 → {p['what']} 60분"
    if p['what'] == '콜 매수': return [A.opt_pl('call', 1, t_in, t_out, p['dte'], note, dirn=1, uncond=True)]
    return [A.opt_pl('straddle', -1 if p['what'] == '양매도' else 1, t_in, t_out, p['dte'], note, uncond=True)]


# ---------------------------------------------------------------- 종목(매수만 — 태양·그림자 묶음의 분 시가로 체결, 손절 없음)
def _stk(c, t_in, t_out, note): return dict(inst='LSTK:' + c, side=1, t_in=t_in, t_out=t_out, dir=1, note=note, alt=dict(inst='K200', t_out=t_out, sl=0, long_only=True))


def _gaps(X, d, U):
    u = _uni(X, d, U)
    if u is None: return None
    L = _L(X, d); g = (L['op'][u[0], 0].astype(float) / u[2] - 1) * 100
    return [(c, float(x)) for c, x in zip(u[1], g) if abs(x) <= 20]                       # 20% 넘는 갭은 권리락·병합 등으로 보고 뺀다


def sgap_plans(side):
    def f(X, d, p):
        g = _gaps(X, d, p['U'])
        if not g: return []
        if side < 0: pick = sorted([x for x in g if x[1] <= -p['g']], key=lambda x: (x[1], x[0]))[:p['N']]
        else: pick = sorted([x for x in g if x[1] >= p['g']], key=lambda x: (-x[1], x[0]))[:p['N']]
        return [_stk(c, 90100, p['t_out'], f"시가 갭 {x:+.1f}%(전 거래일 거래대금 상위 {p['U']} 안)") for c, x in pick]
    return f


def searly_plans(X, d, p):
    u = _uni(X, d, 200)
    if u is None: return []
    r = _ret_open(X, d, p['T'], u[0])
    if r is None: return []
    if p['mkt'] != '항상':
        rf = _fut_ret(X, d, p['T'])
        if rf is None or (p['mkt'] == '지수 −0.5% 이하일 때' and rf > -0.5) or (p['mkt'] == '지수 +0.5% 이상일 때' and rf < 0.5): return []
    rr = sorted(zip(u[1], r), key=lambda x: (-x[1], x[0])) if p['side'] == '강한 종목' else sorted(zip(u[1], r), key=lambda x: (x[1], x[0]))
    pick = [(c, float(x)) for c, x in rr if (x >= p['th'] if p['side'] == '강한 종목' else x <= -p['th']) and abs(x) <= 25][:3]
    t_in = _after(p['T']); t_out = 153000 if p['out'] == '15:30 종가' else hms(sec(t_in) + 3600)
    return [_stk(c, t_in, t_out, f"{hm_(p['T'])} 시가 대비 {x:+.1f}%({p['side']})") for c, x in pick]


def _closes(X, d):
    def mk():
        L = _L(X, d)
        return None if L is None else {c: float(L['px'][i][-1]) for c, i in L['row'].items()}
    return _c(X, ('cl', d), mk)


def sover_plans(X, d, p):
    u = _uni(X, d, 200); days = getattr(X, 'lead_days', []); i = bisect_left(days, d); n = p['nday']
    if u is None or i < n + 1 or days[i - 1] != X.prev.get(d): return []
    c1 = _closes(X, days[i - 1]); c0 = _closes(X, days[i - 1 - n])
    if not c1 or not c0: return []
    rr = sorted([(c, (c1[c] / c0[c] - 1) * 100) for c in u[1] if c in c1 and c in c0 and c0[c] > 0], key=lambda x: (x[1], x[0]))
    pick = [(c, x) for c, x in rr if -60 <= x <= -p['th']][:3]
    return [_stk(c, 90100, p['t_out'], f"전 거래일까지 {n}거래일 동안 {x:+.1f}%") for c, x in pick]


def shigh_plans(X, d, p):
    u = _uni(X, d, 200); days = getattr(X, 'lead_days', []); i = bisect_left(days, d); k = p['look']
    if u is None or i < k + 1 or days[i - 1] != X.prev.get(d): return []
    cl = [_closes(X, q) for q in days[i - k:i]]
    if any(c is None for c in cl): return []
    c1, c2 = cl[-1], cl[-2]; cand = []
    for c in u[1]:
        xs = [m[c] for m in cl if c in m]
        if len(xs) < k * 0.9 or c not in c1 or c not in c2 or c2[c] <= 0: continue
        r1 = (c1[c] / c2[c] - 1) * 100
        if c1[c] >= max(xs) and 0 < r1 <= 25: cand.append((c, r1))
    pick = sorted(cand, key=lambda x: (-x[1], x[0]))[:3]
    return [_stk(c, p['t_in'], 153000, f"전 거래일 종가가 {k}거래일 신고가(그날 {x:+.1f}%)") for c, x in pick]


# ---------------------------------------------------------------- 옵션(장부·등급 따로)
def _k200rng(X, d, T):
    def mk():
        k = X.day('K200', d)
        if k is None: return None
        i = bisect_left(k.t, T)
        return None if i < 20 else float((k.h[:i].max() / k.l[:i].min() - 1) * 100)
    return _c(X, ('krng', d, T), mk)


def orange_plans(X, d, p):
    R = _k200rng(X, d, p['T']); i = bisect_left(X.dates, d)
    if R is None or i < 20: return []
    prev = [x for x in (_k200rng(X, q, p['T']) for q in X.dates[i - 20:i]) if x is not None]
    if len(prev) < 14: return []
    rank = float(np.mean(np.array(prev) < R))
    side = 1 if rank <= 1 - p['hi'] else -1 if rank >= p['hi'] else 0      # 순방향 = 좁으면 양매수(넓어진다고 봄), 넓으면 양매도
    if p['mode'] == '역방향': side = -side
    t_in = _after(p['T']); t_out = T_OUT if p['out'] == '15:15' else hms(sec(t_in) + 5400)
    if not side or t_out <= t_in or t_out > T_OUT: return []
    return [A.opt_pl('straddle', side, t_in, t_out, p['dte'], f"{hm_(p['T'])} 까지 폭 {R:.2f}% — 지난 20일 같은 시각 폭 가운데 {rank * 100:.0f}% 자리")]


def ogap_plans(X, d, p):
    k = X.day('K200', d)
    if k is None: return []
    gap = (float(k.o[0]) / k.pc - 1) * 100
    if abs(gap) < p['g'] or p['t_out'] <= 90500: return []
    side = -1 if p['mode'] == '순방향' else 1                              # 순방향 = 큰 갭 뒤 양매도(갭으로 움직임이 이미 나왔다고 봄)
    return [A.opt_pl('straddle', side, 90500, p['t_out'], p['dte'], f"시가 갭 {gap:+.2f}% → 양{'매도' if side < 0 else '매수'}", uncond=True)]


# ---------------------------------------------------------------- 수급(실시간 기록이 있는 날만 — 날 수 적음)
def ffrgn2_plans(X, d, p):
    fl = X.flow(d); sx = X.flowx(d, '_x', 's_frgn_ntby_tr_pbmn')
    if fl is None or sx is None: return []
    T = sec(p['T']); v = []
    for ts, q in (fl, sx):
        i = int(np.searchsorted(ts, T, 'right')) - 1
        if i < 0 or T - ts[i] > 900: return []
        v.append(float(q[i]))
    qf, qs = v[0], v[1] / 100.0                                          # 선물 계약 · 현물 억원
    dn = 1 if (qf >= 300 and qs >= 500) else -1 if (qf <= -300 and qs <= -500) else 0
    return _timed(X, d, p, dn, p['T'], f"{hm_(p['T'])} 외국인 선물 누적 {qf:+,.0f}계약 · 현물 누적 {qs:+,.0f}억")


# ================================================================ 후보 목록(가설) — id · 갈래(fam) · 사는 것(cls) · 처음 설정(계산 전에 정함) · 시험할 꼴
def _a(id_, name, time, plans, desc, default, grid, fam, cls, **kw):
    return dict(id='m_' + id_, board=BOARD, name=name, time=time, plans=plans, desc=desc, default=default, grid=grid, fam=fam, cls=cls, forward=True, mined=True, **kw)


FV = ['fut', 'lev']
CAND = [
    _a('vbrk', '변동성 돌파(전일 폭)', '09:01~14:00', vbrk_plans, '09:00 시가에서 전일 선물 폭(고가−저가)의 k배만큼 오른 자리에 닿으면 사고, k배만큼 내린 자리에 닿으면 판다(역방향은 반대로). 15:15 에 정리.',
       G(k=0.5, veh='fut', sl=0, mode='순방향'), G(k=[0.3, 0.5, 0.7], veh=FV, sl=[0, 1.0], mode=MODE), '돌파', '선물·ETF'),
    _a('orb', '장 초반 범위 돌파', '09:15~14:00', orb_plans, '장 초반(15·30·60분) 선물 고가에 다시 닿으면 사고 저가에 닿으면 판다(역방향은 반대로). 15:15 에 정리.',
       G(win=30, veh='fut', sl=0, mode='순방향'), G(win=[15, 30, 60], veh=FV, sl=[0, 0.7], mode=MODE), '돌파', '선물·ETF'),
    _a('pdhl', '전일 고가·저가', '09:01~14:00', pdhl_plans, '시가가 전일 선물 범위 안에서 시작한 날, 전일 고가에 닿으면 사고 전일 저가에 닿으면 판다(역방향은 반대로 — 되돌림). 15:15 에 정리.',
       G(veh='fut', sl=0, mode='순방향'), G(veh=FV, sl=[0, 0.7], mode=MODE), '돌파', '선물·ETF'),
    _a('pcx', '갭 뒤 전일 종가 회복·이탈', '09:01~14:00', pcx_plans, '시가 갭이 기준 이상인 날, 갭 하락 뒤 전일 종가를 되찾으면 사고 갭 상승 뒤 전일 종가를 내주면 판다(역방향은 반대로). 15:15 에 정리.',
       G(g=0.3, veh='fut', sl=0, mode='순방향'), G(g=[0.3, 0.7], veh=['fut'], sl=[0], mode=MODE), '돌파', '선물·ETF'),
    _a('rngreg', '전일 폭 국면 + 범위 돌파', '09:15~14:00', rngreg_plans, '전일 선물 폭이 아주 좁았거나(4·7일 중 가장 좁음) 아주 넓었던(20일 평균의 1.5배 이상) 다음 날에만 장 초반 범위 돌파를 거래한다.',
       G(cond='전일 폭이 7일 중 가장 좁음', win=30, veh='fut', sl=0, mode='순방향'),
       G(cond=['전일 폭이 7일 중 가장 좁음', '전일 폭이 4일 중 가장 좁음', '전일 폭이 20일 평균의 1.5배 이상'], win=[15, 30], veh=['fut'], sl=[0], mode=MODE), '돌파', '선물·ETF'),
    _a('hlpos', '그날 범위 안의 자리(추세일)', '11:00·13:00·14:00', hlpos_plans, '정한 시각에 선물 값이 그날 범위의 위 10% 안이면 사고 아래 10% 안이면 판다(역방향은 반대로). 그날 폭이 기준보다 좁으면 쉰다. 15:15 에 정리.',
       G(T=130000, rmin=0.7, veh='fut', mode='순방향'), G(T=[110000, 130000, 140000], rmin=[0.7, 1.5], veh=FV, mode=MODE), '흐름', '선물·ETF'),
    _a('vwap', '거래량 가중 평균가와의 거리', '10:00~14:00', vwap_plans, '정한 시각에 선물 값이 그날 거래량 가중 평균가(VWAP)보다 기준 이상 위면 사고 아래면 판다(역방향은 반대로 — 평균으로 돌아온다고 봄).',
       G(T=110000, th=0.3, hold=0, veh='fut', mode='순방향'), G(T=[100000, 110000, 130000, 140000], th=[0.3, 0.7], hold=[60, 0], veh=['fut'], mode=MODE), '흐름', '선물·ETF'),
    _a('gapdrive', '시가 갭 + 첫 5분', '09:05', gapdrive_plans, '시가 갭이 기준 이상인 날, 첫 5분이 갭과 같은 방향(또는 반대 방향)일 때 첫 5분의 방향으로 들어간다(역방향은 반대로).',
       G(cond='갭과 같은 방향', g=0.3, t_out=T_OUT, veh='fut', mode='순방향'), G(cond=['갭과 같은 방향', '갭과 반대 방향'], g=[0.3, 1.0], t_out=[110000, T_OUT], veh=['fut'], mode=MODE), '흐름', '선물·ETF'),
    _a('firstbar', '첫 1분 봉', '09:01', firstbar_plans, '09:00 첫 1분 선물 봉이 기준 이상 움직였을 때 그 방향(순방향)이나 반대(역방향)로 10·30분만 든다.',
       G(th=0.2, hold=10, veh='fut', mode='역방향'), G(th=[0.2, 0.4], hold=[10, 30], veh=['fut'], mode=MODE), '흐름', '선물·ETF'),
    _a('lasthalf', '장 끝 흐름', '14:00·14:50', lasthalf_plans, '14:00(또는 14:50)까지의 하루 등락·직전 30분 등락·둘 다 같은 방향일 때, 그 방향(순방향)이나 반대(역방향)로 15:15 까지 든다.',
       G(T=145000, sig='둘 다 같은 방향', th=0.3, veh='fut', mode='순방향'), G(T=[140000, 145000], sig=['하루 등락', '직전 30분', '둘 다 같은 방향'], th=[0.3, 1.0], veh=['fut'], mode=MODE), '흐름', '선물·ETF'),
    _a('ampm', '오전 흐름 → 점심 눌림 → 오후', '13:00', ampm_plans, '오전(09:00→11:30) 등락이 기준 이상이고 점심(11:30→13:00)에 반대로 눌렸을 때, 13:01 에 오전 방향으로 들어가 15:15 까지 든다(역방향은 반대로).',
       G(th=0.5, pull='눌림 있을 때만', veh='fut', mode='순방향'), G(th=[0.5, 1.0], pull=['눌림 있을 때만', '항상'], veh=['fut'], mode=MODE), '흐름', '선물·ETF'),
    _a('basis', '선물과 KODEX 200 의 벌어짐', '10:00~14:00', basis_plans, '정한 시각에 시가 대비로 선물이 KODEX 200 보다 기준 이상 더 갔으면 그 방향(순방향)이나 반대(역방향)로 들어간다.',
       G(T=100000, th=0.05, hold=30, veh='fut', mode='순방향'), G(T=[100000, 110000, 130000, 140000], th=[0.05, 0.15], hold=[30, 0], veh=['fut'], mode=MODE), '흐름', '선물·ETF'),
    _a('clv', '전일 종가 자리', '전 거래일', clv_plans, '전일 선물 종가가 전일 범위의 위쪽(80·90% 이상)이면 다음 날 장중에 사고 아래쪽이면 판다(역방향은 반대로).',
       G(cut=0.8, t_in=90000, t_out=T_OUT, veh='fut', mode='순방향'), G(cut=[0.8, 0.9], t_in=[90000, 93000], t_out=[110000, T_OUT], veh=['fut'], mode=MODE), '전일', '선물·ETF'),
    _a('prevbig', '전일 큰 움직임 뒤', '전 거래일', prevbig_plans, '전 거래일 선물 등락이 기준 이상이면 다음 날 장중에 같은 방향(순방향)이나 반대(역방향)로 15:15 까지 든다.',
       G(th=2.0, t_in=90000, veh='fut', mode='역방향'), G(th=[1.0, 2.0, 3.0], t_in=[90000, 93000], veh=['fut'], mode=MODE), '전일', '선물·ETF'),
    _a('eve', '저녁 야간선물 초반 흐름', '18:00~', eve_plans, '저녁 야간선물의 시작 갭(주간 종가 대비)이나 첫 15·30분 등락이 기준 이상이면 그 방향(순방향)이나 반대(역방향)로 들어가 19:55 에 정리.',
       G(ref='첫 15분 등락', th=0.1, t_out=195500, mode='순방향'), G(ref=['시작 갭', '첫 15분 등락', '첫 30분 등락'], th=[0.1, 0.3], t_out=[195500], mode=MODE), '저녁', '선물·ETF'),
    _a('shock', '선물 급변 뒤 되돌림', '09:05~14:30', shock_plans, '선물의 5·20분 등락이 앞 20거래일 평소 크기의 −2·−3배 이하로 빠지면 사서 15·60분 든다("양쪽"은 급등 뒤 매도도). 들고 있는 동안의 신호는 버린다.',
       G(m=20, z=2.0, hold=60, side='급락 뒤 매수만', veh='fut'), G(m=[5, 20], z=[2.0, 3.0], hold=[15, 60], side=['급락 뒤 매수만', '양쪽'], veh=['fut']), '급변', '선물·ETF', one_side=lambda p: p.get('side') != '양쪽'),
    _a('volspike', '거래량이 터진 1분 봉', '09:20~14:30', volspike_plans, '선물 1분 거래량이 직전 20분 중앙값의 5·10배 이상이고 그 봉이 0.1% 이상 움직였을 때, 그 방향(순방향)이나 반대(역방향)로 5·15·30분 든다.',
       G(mult=5, hold=15, veh='fut', mode='역방향'), G(mult=[5, 10], hold=[5, 15, 30], veh=['fut'], mode=MODE), '급변', '선물·ETF'),
    _a('sunshock', '오전 태양 급락 뒤 매수', '09:05~10:30', sunshock_plans, f'09:05~10:30 에 태양 셋({SUN_NM}) 평균의 20분 등락이 앞 20거래일 평소 크기의 −1.5배 이하로 빠지면 다음 분에 사서 60분 뒤 판다. 태양·그림자 판에 2026-12-13 얼려 둔 꼴 그대로(lead/reg.py).',
       G(veh='fut'), G(veh=['fut', 'lev', 'etf']), '급변', '선물·ETF', one_side=True),
    _a('breadth', '시장 폭', '09:30~13:00', breadth_plans, '정한 시각에 거래대금 상위 200종목 가운데 시가보다 오른 종목의 비율이 기준 이상이면 사고, 반대로 기준 이하면 판다(역방향은 반대로).',
       G(T=100000, hi=0.65, hold=0, veh='fut', mode='순방향'), G(T=[93000, 100000, 110000, 130000], hi=[0.65, 0.8], hold=[60, 0], veh=['fut'], mode=MODE), '시장 폭', '선물·ETF'),
    _a('diverge', '지수와 시장 폭이 엇갈림', '10:00~13:00', diverge_plans, '선물은 기준 이상 올랐는데 오른 종목이 45% 이하면 팔고, 선물은 내렸는데 오른 종목이 55% 이상이면 산다(순방향 = 시장 폭 쪽, 역방향 = 지수 쪽).',
       G(T=110000, th=0.3, hold=0, veh='fut', mode='순방향'), G(T=[100000, 110000, 130000], th=[0.3, 0.7], hold=[60, 0], veh=['fut'], mode=MODE), '시장 폭', '선물·ETF'),
    _a('heavy2', '반도체 두 종목과 나머지', '09:30~13:00', heavy2_plans, '정한 시각에 삼성전자·SK하이닉스의 시가 대비 등락 평균이 나머지 대형주(전 거래일 거래대금 상위 100) 평균보다 기준 이상 높으면 사고 낮으면 판다(역방향은 반대로).',
       G(T=100000, th=0.5, hold=0, veh='fut', mode='순방향'), G(T=[93000, 100000, 110000, 130000], th=[0.5, 1.0], hold=[60, 0], veh=['fut'], mode=MODE), '시장 폭', '선물·ETF'),
    # ── 종목(매수만) ─────────────────────────────────────────────────────────────
    _a('sgapdn', '갭 하락 대형주 반등', '09:01', sgap_plans(-1), '전 거래일 거래대금 상위 종목 가운데 시가 갭이 기준 이하로 빠진 종목을 갭이 큰 순으로 3개까지 09:01 에 사서 10:00(또는 15:30 종가)에 판다.',
       G(U=200, g=2, t_out=153000, N=3), G(U=[100, 200], g=[2, 4], t_out=[100000, 153000], N=[3]), '종목 갭', '종목', stock=True),
    _a('sgapup', '갭 상승 종목 이어가기', '09:01', sgap_plans(1), '전 거래일 거래대금 상위 종목 가운데 시가 갭이 기준 이상 뜬 종목을 갭이 큰 순으로 3개까지 09:01 에 사서 10:00(또는 15:30 종가)에 판다.',
       G(U=200, g=2, t_out=153000, N=3), G(U=[100, 200], g=[2, 4], t_out=[100000, 153000], N=[3]), '종목 갭', '종목', stock=True),
    _a('searly', '장 초반 강한·약한 종목', '09:30·10:00', searly_plans, '정한 시각에 거래대금 상위 200종목 가운데 시가 대비 가장 강한(또는 가장 약한) 종목 3개까지를 사서 60분 뒤(또는 15:30 종가)에 판다. 지수 조건을 붙일 수 있다.',
       G(side='약한 종목', T=100000, th=3, out='15:30 종가', mkt='항상'), G(side=['강한 종목', '약한 종목'], T=[93000, 100000], th=[3, 5], out=['60분 뒤', '15:30 종가'], mkt=['항상', '지수 −0.5% 이하일 때', '지수 +0.5% 이상일 때']), '종목 흐름', '종목', stock=True),
    _a('sover', '며칠 급락한 종목 반등', '09:01', sover_plans, '전 거래일까지 3·5거래일 동안 기준 이상 빠진 종목(거래대금 상위 200) 가운데 가장 많이 빠진 3개까지를 09:01 에 사서 11:00(또는 15:30 종가)에 판다.',
       G(nday=3, th=10, t_out=153000), G(nday=[3, 5], th=[10, 15], t_out=[110000, 153000]), '종목 흐름', '종목', stock=True),
    _a('shigh', '신고가 종목 다음 날', '09:01·09:30', shigh_plans, '전 거래일 종가가 20·60거래일 신고가인 종목(거래대금 상위 200) 가운데 그날 가장 많이 오른 3개까지를 다음 날 아침에 사서 15:30 종가에 판다.',
       G(look=20, t_in=90100), G(look=[20, 60], t_in=[90100, 93000]), '종목 흐름', '종목', stock=True),
    _a('sshock', '태양 급락 뒤 종목 매수', '09:05~10:30', sshock_plans, '오전 태양 급락 신호(위 「오전 태양 급락 뒤 매수」와 같음)가 나면 태양 3종목(또는 SK하이닉스·삼성전자)을 사서 60분 뒤 판다.',
       G(who='태양 3종목'), G(who=list(SSHOCK)), '급변', '종목', stock=True),
    # ── 옵션(장부·등급 따로) ─────────────────────────────────────────────────────────────
    _a('orange', '그날 폭 → 양매수·양매도', '10:00·13:00', orange_plans, '정한 시각까지의 KODEX 200 폭이 지난 20일 같은 시각 폭 가운데 좁은 쪽이면 등가격 콜+풋을 사고(양매수) 넓은 쪽이면 판다(양매도). 역방향은 거꾸로.',
       G(T=100000, hi=0.67, out='15:15', dte='전부', mode='순방향'), G(T=[100000, 130000], hi=[0.67, 0.8], out=['90분 뒤', '15:15'], dte=['전부', '1일 이하'], mode=MODE), '옵션', '옵션', opt=True),
    _a('ogap', '큰 갭 날 양매도·양매수', '09:05', ogap_plans, '시가 갭이 기준 이상인 날 09:05 에 등가격 콜+풋을 판다(순방향 — 움직임이 갭으로 이미 나왔다고 봄). 역방향은 산다. 견줄 값은 매일 같은 시각 같은 구조.',
       G(g=0.7, t_out=T_OUT, dte='전부', mode='순방향'), G(g=[0.7, 1.5], t_out=[110000, T_OUT], dte=['전부', '1일 이하'], mode=MODE), '옵션', '옵션', opt=True),
    _a('oshock', '태양 급락 뒤 옵션', '09:05~10:30', oshock_plans, '오전 태양 급락 신호가 난 날 첫 신호에 등가격 콜을 사거나(또는 양매도·양매수) 60분 뒤 정리한다. 견줄 값은 매일 같은 시각 같은 구조.',
       G(what='콜 매수', dte='전부'), G(what=['콜 매수', '양매도', '양매수'], dte=['전부', '1일 이하']), '급변', '옵션', opt=True),
    # ── 수급(날 수 적음) ─────────────────────────────────────────────────────────────
    _a('ffrgn2', '외국인 선물·현물이 같은 쪽', '09:30·10:00·11:00', ffrgn2_plans, '정한 시각에 외국인의 선물 누적(300계약 이상)과 코스피 현물 누적(500억 이상)이 같은 방향이면 그 방향으로 15:15 까지 든다(역방향은 반대로). 실시간 기록이 있는 날만.',
       G(T=100000, veh='fut', mode='순방향'), G(T=[93000, 100000, 110000], veh=['fut'], mode=MODE), '수급', '선물·ETF'),
]
MINED = CAND

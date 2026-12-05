# 모의투자 연구소 — 에이전트(대시보드마다 하나 이상). 2026-12-05 사용자 요청
#   에이전트 = ① 방향(그 대시보드의 확률·신호를 그 시각에 알 수 있던 값만으로 읽어 +1 상승 / −1 하락 / 0 쉼)
#             ② 거래 꼴(무엇을·언제 사서·언제 팔고·손절·목표) — grid 의 모든 꼴을 시험하고, 잠금 기준을 통과한 꼴만 '지금 쓰는 설정'이 된다.
#   dir(X, d, p) 는 방향과 한 줄 설명을, plans(X, d, p) 는 가상 주문 목록을 돌려준다. X = core.Data, d = 날짜, p = 설정.
import hashlib
from itertools import product
import numpy as np

T_OUT = 151500          # KODEX 200 분봉이 15:19 까지라 정규장 거래는 15:15 에 정리
sec = lambda t: int(t) // 10000 * 3600 + int(t) // 100 % 100 * 60 + int(t) % 100          # HHMMSS → 초
hms = lambda x: (x // 3600) * 10000 + (x % 3600 // 60) * 100 + x % 60                       # 초 → HHMMSS


def veh_plan(X, d, dirn, veh, t_in, t_out, tp_level=None, sl_und=None, touch_level=None, t_last=None, note=''):
    """방향을 실제 살 것으로 바꾼다. etf = KODEX 200 / 인버스, lev = 레버리지 / 인버스2X, fut = 선물 매수 / 매도.
    tp_level·touch_level = 코스피200 이 전날 종가 대비 몇 % 인 자리(대시보드가 말한 자리) → 그 종목 값으로 환산"""
    if dirn == 0: return None
    if veh == 'fut': inst, side = 'FUT', dirn
    elif veh == 'etf': inst, side = ('K200' if dirn > 0 else 'INV'), 1
    elif veh == 'lev': inst, side = ('LEV' if dirn > 0 else 'INV2'), 1
    else: return None
    day = X.day(inst, d)
    if day is None: return None
    if veh != 'fut' and t_in < 90000: return None
    lvl = lambda U: day.snap(day.pc * (1 + day.L * U / 100))
    pl = dict(inst=inst, side=side, t_in=t_in, t_out=t_out, dir=dirn, note=note, alt=dict(veh=veh, t_out=t_out, sl=sl_und))
    if tp_level is not None: pl['tp_px'] = lvl(tp_level)
    if sl_und: pl['sl_pct'] = sl_und * abs(day.L)
    if touch_level is not None: pl['touch_px'] = lvl(touch_level); pl['t_last'] = t_last
    return pl


def flip(dirn, p): return -dirn if p.get('mode') == '역방향' else dirn


# ---------------------------------------------------------------- 장중 도달 확률(16:20판 · 06:50판 · 09:10판)
def _reach_dir(board):
    def f(X, d, p):
        b = (X.hits.get(d) or {}).get(board)
        if not b: return 0, None
        if p['score'] == '1% 도달 확률 차': s = b['p_up1'] - b['p_dn1']; th = p['th']
        else: s = (b['hi_q50'] + b['lo_q50']) * 10; th = p['th']          # 예상 고가·저가 가운데가 전날 종가에서 치우친 정도(%p × 10)
        dn = 1 if s >= th else -1 if s <= -th else 0
        return flip(dn, p), f"+1% 닿을 확률 {b['p_up1']:.0f}% · −1% 닿을 확률 {b['p_dn1']:.0f}% · 예상 고가 {b['hi_q50']:+.2f}% 저가 {b['lo_q50']:+.2f}%"
    return f


def _reach_plans(board, t0):
    dirf = _reach_dir(board)

    def f(X, d, p):
        dn, note = dirf(X, d, p)
        if not dn: return []
        b = X.hits[d][board]; tp = None
        if p['exit'] == '예상 고가·저가(중간)에서 팔기' and p.get('mode') != '역방향': tp = b['hi_q50'] if dn > 0 else b['lo_q50']
        pl = veh_plan(X, d, dn, p['veh'], max(p['t_in'], t0), T_OUT, tp_level=tp, sl_und=p['sl'], note=note)
        return [pl] if pl else []
    return f


def _reach_fade(board, t0):
    def f(X, d, p):
        b = (X.hits.get(d) or {}).get(board)
        if not b: return []
        hi, lo = (b['hi_q90'], b['lo_q10']) if p['q'] == '90% 자리' else (b['hi_q50'], b['lo_q50'])
        mid = (b['hi_q50'] + b['lo_q50']) / 2
        out = []
        for dn, lv in ((-1, hi), (1, lo)):                               # 예상 고가에 닿으면 하락 쪽, 예상 저가에 닿으면 상승 쪽
            k = X.day('K200', d)
            if k is None: continue
            now = k.at(t0)
            if now is None: now = k.o[0]
            r0 = (now / k.pc - 1) * 100
            if (dn < 0 and r0 >= lv) or (dn > 0 and r0 <= lv): continue    # 결정 시각에 이미 그 자리를 지나 있으면 쉰다
            pl = veh_plan(X, d, dn, p['veh'], t0, T_OUT, tp_level=mid, sl_und=p['sl'], touch_level=lv, t_last=p['t_last'],
                          note=f"예상 {'고가' if dn < 0 else '저가'} {lv:+.2f}% 에 닿으면 반대로 · 목표 {mid:+.2f}%")
            if pl: out.append(pl)
        return out
    return f


# ---------------------------------------------------------------- 통합 결론(코스피200 1거래일 방향 확률)
def verdict_dir(X, d, p):
    v = X.verdict.get(d)
    if not v: return 0, None
    dn = 1 if v['p'] >= 50 + p['th'] else -1 if v['p'] <= 50 - p['th'] else 0
    return flip(dn, p), f"통합 결론 상승 확률 {v['p']:.1f}%({v.get('src', '')})"


# ---------------------------------------------------------------- 코스피 대시보드(정밀 검증 확률 · 매수/매도 최적화 신호)
def kospi_q_dir(X, d, p):
    q = X.q_asof(d, 1)                                                   # 전 거래일 확정 값 — 금투협 자료가 아침(07~08:30)에 들어와 08:23 갱신 뒤에 안다
    if not q or q.get('p_up') != q.get('p_up'): return 0, None
    pu, pr = float(q['p_up']), float(q['p_risk']) if q.get('p_risk') == q.get('p_risk') else 0.0
    dn = -1 if pr >= p['risk'] else 1 if pu >= p['up'] else 0
    return flip(dn, p), f"전 거래일 확정 값: 10일 상승 확률 {pu * 100:.0f}% · 위험 확률 {pr * 100:.0f}% · {q.get('regime', '')}"


def kospi_sig_dir(X, d, p):
    s = X.sig_prev(d)
    dn = 1 if s == {1} else -1 if s == {-1} else 0
    return flip(dn, p), ('전 거래일 매수 최적화 신호' if s == {1} else '전 거래일 매도 최적화 신호' if s == {-1} else None)


def _hold_dir(key, max_days, label):
    def f(X, d, p):
        h = X.holding(key, d, max_days)
        if not h or (p['days'] == '매수일만' and h[1] != 1): return 0, None
        return flip(1, p), f"{label} — 매수일 {h[0]}, 보유 {h[1]}일째"
    return f


lab_dir = _hold_dir('lab', 3, '연구소 통과 신호(분기물 콜벽 아래 + 벽 물량 증가)')
vrp_dir = _hold_dir('vrp', 20, 'VIX − 실현 변동성 상위 20% 신호')


# ---------------------------------------------------------------- 선물옵션(야간선물 · 간밤 미국 → 한국 장)
def fo_dir(X, d, p):
    f = X.feat.get(d)
    if not f: return 0, None
    v = f['night'] if p['src'] == '야간선물' else f['us_on'] if p['src'] == '간밤 S&P500' else np.nanmean([f['night'], f['us_on']])
    if v != v: return 0, None
    dn = 1 if v >= p['th'] else -1 if v <= -p['th'] else 0
    return flip(dn, p), f"야간선물 {f['night']:+.2f}% · 간밤 S&P500 {f['us_on']:+.2f}%"


# ---------------------------------------------------------------- 돈의 흐름(장중 선물 외국인 누적 순매수)
def money_dir(X, d, p):
    fl = X.flow(d)
    if fl is None: return 0, None
    ts, q = fl; T = sec(p['t_in']); i = int(np.searchsorted(ts, T, 'right')) - 1
    if i < 0 or T - ts[i] > 900: return 0, None                          # 그 시각 15분 안에 받은 값이 없으면 쉼
    v = q[i]
    if p['kind'] == '30분 변화':
        j = int(np.searchsorted(ts, T - 1800, 'right')) - 1
        if j < 0 or (T - 1800) - ts[j] > 900: return 0, None
        v = q[i] - q[j]
    dn = 1 if v >= p['th'] else -1 if v <= -p['th'] else 0
    t_ = hms(int(ts[i]))
    return flip(dn, p), f"선물 외국인 누적 순매수 {q[i]:+,.0f}계약({t_ // 10000:02d}:{t_ // 100 % 100:02d} 기준)"


def _dir_plans(dirf, t0=90000):
    def f(X, d, p):
        dn, note = dirf(X, d, p)
        if not dn: return []
        t_in = max(p.get('t_in', t0), t0)
        if p.get('t_out', T_OUT) <= t_in: return []
        pl = veh_plan(X, d, dn, p['veh'], t_in, p.get('t_out', T_OUT), sl_und=p.get('sl', 0), note=note)
        return [pl] if pl else []
    return f


def money_plans(X, d, p):
    dn, note = money_dir(X, d, p)
    if not dn: return []
    pl = veh_plan(X, d, dn, p['veh'], hms(sec(p['t_in']) + 60), T_OUT, sl_und=p['sl'], note=note)
    return [pl] if pl else []


def fo_plans(X, d, p):
    dn, note = fo_dir(X, d, p)
    if not dn or p['t_out'] <= p['t_in'] or (p['t_in'] < 90000 and p['veh'] != 'fut'): return []
    pl = veh_plan(X, d, dn, p['veh'], p['t_in'], p['t_out'], sl_und=p['sl'], note=note)
    return [pl] if pl else []


# ---------------------------------------------------------------- 08:10판(NXT 프리마켓) · 20:10판(야간선물)
def nxt_plans(X, d, p):
    f = X.feat.get(d); day = X.day('NXTB', d)
    if not f or day is None or f.get('pm10') != f.get('pm10'): return []
    v = f['pm10']; dn = 1 if v >= p['th'] else -1 if v <= -p['th'] else 0
    dn = flip(dn, p)
    if dn <= 0: return []                                                # 주식 묶음은 살 수만 있다
    return [dict(inst='NXTB', side=1, t_in=81100, t_out=p['t_out'], dir=1, sl_pct=p['sl'] or None, note=f"NXT 프리마켓 첫 10분 {v:+.2f}%(전날 종가 대비)",
                 alt=dict(inst='NXTB', t_in=81100, t_out=p['t_out'], sl=p['sl'], long_only=True, uncond=True))]


def night_plans(X, d, p):
    fd = X.day('FUT', d); nd = X.day('NFUT', d)
    if fd is None or nd is None: return []
    r = (fd.c[-1] / fd.pc - 1) * 100
    if p['src'] == '오후(13시 뒤)':
        a = fd.at(130000)
        if a is None: return []
        r = (fd.c[-1] / a - 1) * 100
    dn = 1 if r >= p['th'] else -1 if r <= -p['th'] else 0
    dn = flip(dn, p)
    if not dn: return []
    return [dict(inst='NFUT', side=dn, t_in=180100, t_out=p['t_out'], dir=dn, sl_pct=p['sl'] or None, note=f"주간 선물 {p['src']} 등락 {r:+.2f}%",
                 alt=dict(inst='NFUT', t_out=p['t_out'], sl=p['sl']))]


# ---------------------------------------------------------------- 테마 강세(종목) · 방어종목 통합 명단(종목) · AI 경고판
def theme_picks(X, d, p):
    """그 시각 강세(state 2) 세부 테마 가운데 점수 상위 N 개 → 테마마다 시가총액이 가장 큰 종목(이미 고른 종목은 건너뜀)"""
    g = X.theme(d)
    if g is None: return []
    f5 = lambda x: f"{x // 3600:02d}:{x % 3600 // 60:02d}"
    hhmm = f5(sec(p['T']) - 300)                                         # 5분 눈금 'HH:MM' 은 그 5분의 시작 — 고르는 시각 전에 끝난 눈금만 쓴다
    g = g[(g['t'] <= hhmm) & g['gid'].astype(str).str.startswith('T')]
    if not len(g): return []
    last = g[g['t'] == g['t'].max()]
    if last['t'].iloc[0] < f5(sec(p['T']) - 900): return []               # 15분 넘게 묵은 눈금이면 쉼
    last = last[(last['state'] == 2) & (last['n'] >= 3)].sort_values(['score', 'gid'], ascending=[False, True])
    tm = {t['id']: t for t in X.tmap.get('themes', [])}; st = X.tmap.get('stocks', {}); out, used = [], set()
    for _, r in last.iterrows():
        cs = [c for c in tm.get(r['gid'], {}).get('codes', []) if c in st and c not in used and not (len(st[c]) > 4 and st[c][4])]
        if not cs: continue
        c = max(cs, key=lambda c_: (st[c_][3] or 0, c_)); used.add(c)
        out.append((c, f"{tm[r['gid']]['name']} 강세 점수 {r['score']:.0f}({last['t'].iloc[0]})"))
        if len(out) >= p['N']: break
    return out


def theme_plans(X, d, p):
    return [dict(inst='STK:' + c, side=1, t_in=hms(sec(p['T']) + 60), t_out=p['t_out'], dir=1, sl_pct=p['sl'] or None, note=n,
                 alt=dict(inst='K200', t_out=p['t_out'], sl=0, long_only=True)) for c, n in theme_picks(X, d, p)]


def theme_eve_plans(X, d, p):
    return [dict(inst='STKN:' + c, side=1, t_in=hms(sec(p['T']) + 60), t_out=p['t_out'], dir=1, sl_pct=p['sl'] or None, note=n + ' · 저녁') for c, n in theme_picks(X, d, p)]


def stocks_plans(X, d, p):
    sn = X.snap.get(d) or {}
    cs = (sn.get('stocks') or [])[:p['N']]
    if p['gate'] == '통합 결론 50% 이상일 때만':
        v = X.verdict.get(d)
        if not v or v['p'] < 50: return []
    return [dict(inst='STK:' + c['code'], side=1, t_in=p['t_in'], t_out=T_OUT, dir=1, sl_pct=p['sl'] or None, note=f"통합 명단 안정 관찰 {c.get('rank')}위 {c.get('name', '')}",
                 alt=dict(inst='K200', t_out=T_OUT, sl=0, long_only=True)) for c in cs]


def ai_dir(X, d, p):
    sn = X.snap.get(d) or {}; s = sn.get('ai_stage')
    if not s: return 0, None
    dn = -1 if s in ('경고', '위험') else 1 if (s == '정상' and p['long'] == '정상이면 매수') else 0
    return dn, f"전날 저녁 AI 경고판 종합 단계 {s}"


# ---------------------------------------------------------------- 견줄 대상(아무것도 안 봄)
def base_long(X, d, p): return [veh_plan(X, d, 1, 'etf', 90000, T_OUT, note='매일 시가 매수·15:15 매도')]


def base_short(X, d, p): return [veh_plan(X, d, -1, 'etf', 90000, T_OUT, note='매일 시가 인버스 매수·15:15 매도')]


def base_rand(X, d, p):
    dn = 1 if int(hashlib.sha256(('paper' + d).encode()).hexdigest(), 16) % 2 else -1
    return [veh_plan(X, d, dn, 'fut', 90000, T_OUT, note='동전 던지기')]


def G(**kw): return kw


VEH = ['etf', 'lev', 'fut']; SL = [0, 0.7, 1.5]; MODE = ['순방향', '역방향']
AGENTS = [
    dict(id='reach_eve', board='장중 도달 확률', name='16:20판 방향', time='전날 16:20', dir=_reach_dir('eve'), plans=_reach_plans('eve', 90000),
         desc='전날 장 마감 직후 낸 다음 날 예상(+1%·−1% 닿을 확률, 예상 고가·저가)으로 방향을 정해 시가에 들어간다.',
         default=G(score='1% 도달 확률 차', th=5, veh='etf', t_in=90000, exit='15:15 에 팔기', sl=0, mode='순방향'),
         grid=G(score=['1% 도달 확률 차', '예상 범위 치우침'], th=[5, 15, 30], veh=VEH, t_in=[90000, 93000], exit=['15:15 에 팔기', '예상 고가·저가(중간)에서 팔기'], sl=SL, mode=MODE)),
    dict(id='reach_pre', board='장중 도달 확률', name='06:50판 방향', time='06:50', dir=_reach_dir('pre'), plans=_reach_plans('pre', 90000),
         desc='야간선물·간밤 미국까지 넣은 장 전 예상으로 방향을 정해 시가에 들어간다.',
         default=G(score='1% 도달 확률 차', th=15, veh='etf', t_in=90000, exit='15:15 에 팔기', sl=0, mode='순방향'),
         grid=G(score=['1% 도달 확률 차', '예상 범위 치우침'], th=[5, 15, 30], veh=VEH, t_in=[90000, 93000], exit=['15:15 에 팔기', '예상 고가·저가(중간)에서 팔기'], sl=SL, mode=MODE)),
    dict(id='reach_post', board='장중 도달 확률', name='09:10판 방향', time='09:10', dir=_reach_dir('post'), plans=_reach_plans('post', 91100),
         desc='시가까지 본 09:10 예상으로 방향을 정해 09:11 에 들어간다.',
         default=G(score='1% 도달 확률 차', th=15, veh='etf', t_in=91100, exit='15:15 에 팔기', sl=0, mode='순방향'),
         grid=G(score=['1% 도달 확률 차', '예상 범위 치우침'], th=[5, 15, 30], veh=VEH, t_in=[91100, 93000], exit=['15:15 에 팔기', '예상 고가·저가(중간)에서 팔기'], sl=SL, mode=MODE)),
    dict(id='reach_fade', board='장중 도달 확률', name='예상 범위 되돌림(06:50판)', time='06:50', plans=_reach_fade('pre', 90000),
         desc='예상 고가 자리에 닿으면 하락 쪽, 예상 저가 자리에 닿으면 상승 쪽으로 들어가 예상 범위 가운데에서 판다.',
         default=G(q='90% 자리', veh='etf', sl=1.0, t_last=140000),
         grid=G(q=['90% 자리', '중간 자리'], veh=VEH, sl=[0, 0.7, 1.0, 1.5], t_last=[110000, 130000, 143000])),
    dict(id='reach_fade9', board='장중 도달 확률', name='예상 범위 되돌림(09:10판)', time='09:10', plans=_reach_fade('post', 91100),
         desc='09:10판의 예상 고가·저가 자리에 닿으면 반대로 들어가 예상 범위 가운데에서 판다.',
         default=G(q='90% 자리', veh='etf', sl=1.0, t_last=140000),
         grid=G(q=['90% 자리', '중간 자리'], veh=VEH, sl=[0, 0.7, 1.0, 1.5], t_last=[110000, 130000, 143000])),
    dict(id='nxt', board='장중 도달 확률', name='08:10판 NXT 프리마켓', time='08:10', plans=nxt_plans,
         desc='NXT 프리마켓 첫 10분 등락이 클 때 대형주 30 묶음을 08:11 에 사서 프리마켓 안에 판다(주식이라 거래세 0.20%가 붙는다).',
         default=G(th=1.0, t_out=84900, sl=0, mode='순방향'),
         grid=G(th=[0.5, 1.0, 2.0], t_out=[83000, 84900], sl=[0, 0.5], mode=MODE)),
    dict(id='night', board='장중 도달 확률', name='20:10판 야간선물', time='18:00', plans=night_plans,
         desc='주간 선물 등락이 컸던 날 저녁 18:01 에 야간선물로 같은 쪽(순방향)이나 반대쪽(역방향)에 들어가 20시 전에 정리한다.',
         default=G(src='하루', th=1.5, t_out=195500, sl=0, mode='순방향'),
         grid=G(src=['하루', '오후(13시 뒤)'], th=[0.5, 1.5, 3.0], t_out=[190000, 195500], sl=[0, 0.5], mode=MODE)),
    dict(id='verdict', board='통합 결론', name='1거래일 방향 확률', time='장 열기 전', dir=verdict_dir, plans=_dir_plans(verdict_dir),
         desc='통합 결론의 코스피200 다음 거래일 상승 확률이 50%에서 충분히 멀 때 그 방향으로 들어간다.',
         default=G(th=5, veh='etf', t_in=90000, t_out=T_OUT, sl=0, mode='순방향'),
         grid=G(th=[2, 5, 10, 20], veh=VEH, t_in=[90000, 90500, 93000, 100000], t_out=[110000, 130000, T_OUT], sl=SL, mode=MODE)),
    dict(id='kospi_q', board='코스피 대시보드', name='정밀 검증 확률·국면', time='아침 08:23(전 거래일 확정 값)', dir=kospi_q_dir, plans=_dir_plans(kospi_q_dir),
         desc='정밀 검증의 10일 상승 확률이 높으면 상승 쪽, 위험 확률이 높으면 하락 쪽으로 그날 하루만 들어간다(전 거래일 확정 값 — 금투협 자료가 아침에 들어온 뒤에 아는 값).',
         default=G(up=0.7, risk=0.27, veh='etf', t_in=90000, t_out=T_OUT, sl=0, mode='순방향'),
         grid=G(up=[0.6, 0.7, 0.8], risk=[0.27, 0.35, 0.5], veh=VEH, t_in=[90000, 93000, 100000], t_out=[110000, T_OUT], sl=SL, mode=MODE)),
    dict(id='kospi_sig', board='코스피 대시보드', name='매수·매도 최적화 신호', time='아침 08:23(전 거래일 신호)', dir=kospi_sig_dir, plans=_dir_plans(kospi_sig_dir),
         desc='전 거래일에 매수 최적화 신호만 있으면 상승 쪽, 매도 최적화 신호만 있으면 하락 쪽으로 그날 하루만 들어간다.',
         default=G(veh='etf', t_in=90000, t_out=T_OUT, sl=0, mode='순방향'),
         grid=G(veh=VEH, t_in=[90000, 93000, 100000], t_out=[110000, T_OUT], sl=SL, mode=MODE)),
    dict(id='kospi_vrp', board='코스피 대시보드', name='VIX − 실현 변동성 신호', time='전 거래일 저녁', dir=vrp_dir, plans=_dir_plans(vrp_dir),
         desc='VIX − 실현 변동성 신호(다음 날 시가 매수, 20거래일 보유)의 보유 기간에 그날 하루씩 상승 쪽으로 들어간다.',
         default=G(days='보유 기간 내내', veh='etf', t_in=90000, t_out=T_OUT, sl=0, mode='순방향'),
         grid=G(days=['보유 기간 내내', '매수일만'], veh=VEH, t_in=[90000, 93000], t_out=[110000, T_OUT], sl=SL, mode=MODE)),
    dict(id='lab', board='연구소', name='통과 신호(분기물 콜벽)', time='이틀 전 저녁', dir=lab_dir, plans=_dir_plans(lab_dir),
         desc='연구소 통과 신호(분기물 콜벽 아래 1.5% 안 + 벽 물량 5일 증가 → 하루 쉬고 매수, 3거래일 보유)의 보유 기간에 그날 하루씩 상승 쪽으로 들어간다.',
         default=G(days='보유 기간 내내', veh='etf', t_in=90000, t_out=T_OUT, sl=0, mode='순방향'),
         grid=G(days=['보유 기간 내내', '매수일만'], veh=VEH, t_in=[90000, 93000], t_out=[110000, T_OUT], sl=SL, mode=MODE)),
    dict(id='fo', board='선물옵션', name='야간선물·간밤 미국 → 한국 장', time='06:50', dir=fo_dir, plans=fo_plans,
         desc='야간선물·간밤 S&P500 등락이 클 때 그 방향을 따라가거나(순방향) 거꾸로(역방향) 들어간다. 08:46 진입은 선물만.',
         default=G(src='야간선물', th=0.7, veh='fut', t_in=84600, t_out=110000, sl=0, mode='순방향'),
         grid=G(src=['야간선물', '간밤 S&P500', '둘의 평균'], th=[0.3, 0.7, 1.5], veh=['lev', 'fut'], t_in=[84600, 90100, 93000], t_out=[93000, 110000, T_OUT], sl=SL, mode=MODE)),
    dict(id='money', board='돈의 흐름', name='장중 선물 외국인 수급', time='장중', dir=money_dir, plans=money_plans,
         desc='그 시각까지 코스피200 선물 외국인 누적 순매수(또는 30분 변화)가 클 때 그 방향으로 들어간다.',
         default=G(kind='누적', th=300, t_in=100000, veh='fut', sl=0, mode='순방향'),
         grid=G(kind=['누적', '30분 변화'], th=[300, 1000, 3000], t_in=[93000, 100000, 110000, 130000, 140000], veh=['lev', 'fut'], sl=SL, mode=MODE)),
    dict(id='theme', board='테마 강세', name='강세 테마 대장주', time='장중', plans=theme_plans, picks=theme_picks, stock=True,
         desc='그 시각 강세로 판정된 세부 테마 가운데 점수 상위 테마의 시가총액 1위 종목을 사서 그날 판다.',
         default=G(T=93000, N=2, t_out=T_OUT, sl=3.0),
         grid=G(T=[93000, 100000, 103000, 130000], N=[1, 2, 3], t_out=[113000, T_OUT], sl=[0, 2.0, 3.0, 5.0])),
    dict(id='theme_eve', board='테마 강세', name='저녁 강세 테마 대장주', time='저녁', plans=theme_eve_plans, picks=theme_picks, stock=True, eve=True,
         desc='정규장 뒤(16시 이후) 강세로 판정된 세부 테마의 시가총액 1위 종목을 통합 시세(KRX+NXT)로 사서 20시 전에 판다. 저녁 테마 기록이 있는 날(실시간 수집 날)만 계산한다.',
         default=G(T=160000, N=2, t_out=195000, sl=3.0),
         grid=G(T=[160000, 170000, 180000], N=[1, 2, 3], t_out=[190000, 195000], sl=[0, 2.0, 3.0])),
    dict(id='stocks', board='방어종목 명단', name='통합 명단 상위 종목', time='전날 저녁', plans=stocks_plans, stock=True, forward=True,
         desc='전날 저녁 통합 명단의 안정 관찰 상위 종목을 아침에 사서 15:15 에 판다(명단을 전날 찍어 둔 날부터만 계산).',
         default=G(N=3, t_in=90500, sl=0, gate='항상'),
         grid=G(N=[1, 3, 5], t_in=[90500, 93000], sl=[0, 2.0], gate=['항상', '통합 결론 50% 이상일 때만'])),
    dict(id='ai', board='AI 경고판', name='종합 단계', time='전날 저녁', dir=ai_dir, plans=_dir_plans(ai_dir), forward=True,
         desc='전날 저녁 AI 경고판 종합 단계가 경고·위험이면 하락 쪽으로 그날 하루만 들어간다(단계를 전날 찍어 둔 날부터만 계산).',
         default=G(long='쉼', veh='etf', t_in=90000, t_out=T_OUT, sl=0),
         grid=G(long=['쉼', '정상이면 매수'], veh=VEH, t_in=[90000, 93000], t_out=[T_OUT], sl=[0, 1.0])),
    dict(id='base_long', board='견줄 대상', name='매일 시가 매수·15:15 매도', time='-', plans=base_long, base=True, desc='아무것도 보지 않고 매일 KODEX 200 을 시가에 사서 15:15 에 판다.', default=G(), grid=G()),
    dict(id='base_short', board='견줄 대상', name='매일 시가 인버스 매수·15:15 매도', time='-', plans=base_short, base=True, desc='아무것도 보지 않고 매일 KODEX 인버스를 시가에 사서 15:15 에 판다.', default=G(), grid=G()),
    dict(id='base_rand', board='견줄 대상', name='동전 던지기(선물)', time='-', plans=base_rand, base=True, desc='날짜로 정해지는 동전 던지기로 선물을 사거나 판다.', default=G(), grid=G()),
]
BY_ID = {a['id']: a for a in AGENTS}
ENSEMBLE = dict(id='ensemble', board='통합(전 대시보드)', name='방향 합의', time='09:10',
                desc='09:10 까지 방향을 낸 모든 에이전트(지금 쓰는 설정)의 방향을 그 전날까지의 성적으로 무게를 달아 합친다. 합의가 충분할 때만 들어간다.',
                default=G(th=0.5, w='성적 가중', veh='etf', t_in=91100, sl=0), grid=G(th=[0.2, 0.5, 0.8], w=['성적 가중', '같은 무게'], veh=VEH, t_in=[91100, 93000, 100000], sl=SL),
                members=['reach_eve', 'reach_pre', 'reach_post', 'verdict', 'kospi_q', 'kospi_sig', 'kospi_vrp', 'lab', 'fo', 'ai'])


def variants(a):
    ks = list(a['grid'].keys())
    if not ks: return [dict(a['default'])]
    out = [dict(zip(ks, v)) for v in product(*[a['grid'][k] for k in ks])]
    if a['default'] not in out: out.insert(0, dict(a['default']))
    return out


def pkey(p): return '|'.join(f'{k}={p[k]}' for k in sorted(p))

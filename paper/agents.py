# 모의투자 연구소 — 에이전트(대시보드마다 하나 이상). 2026-12-05 사용자 요청
#   에이전트 = ① 방향(그 대시보드의 확률·신호를 그 시각에 알 수 있던 값만으로 읽어 +1 상승 / −1 하락 / 0 쉼)
#             ② 거래 꼴(무엇을·언제 사서·언제 팔고·손절·목표) — grid 의 모든 꼴을 시험하고, 잠금 기준을 통과한 꼴만 '지금 쓰는 설정'이 된다.
#   dir(X, d, p) 는 방향과 한 줄 설명을, plans(X, d, p) 는 가상 주문 목록을 돌려준다. X = core.Data, d = 날짜, p = 설정.
import hashlib
from bisect import bisect_left
from itertools import product
import numpy as np
from paper import a10lib as A10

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
def _hb(X, d, b):
    """그날 결정에 쓸 판 값 — 판을 쓰는 시각 뒤에 만들어진 실제 기록('late')이면 그 시각에 없던 값이라 None(R-50, 2026-12-20)"""
    h = (X.hits.get(d) or {}).get(b)
    return None if (h and h.get('late')) else h


def _reach_dir(board):
    def f(X, d, p):
        b = _hb(X, d, board)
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
        b = _hb(X, d, board)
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


RE_ONE = lambda p: p.get('cash') != '하락 쪽'      # 재진입 조합: 현금일 때 쉬는 꼴만 한쪽(현금일 때 하락 쪽을 사는 꼴은 양쪽)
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


# ---------------------------------------------------------------- 코스피 대시보드 큰 흐름(2026-12-10 사용자 요청 "추세에 따라 거래")
TREND_N = {'vote3': '3개 다수결', 'ema67': '67일선', 'regime_px': '국면(가격)', 'combo': '조합'}
def trend_dir(X, d, p):
    st = X.trend_prev(d, p['sig']) if hasattr(X, 'trend_prev') else 0                  # 전 거래일 종가 기준 상태 — 그날 아침에 아는 값
    if not st: return 0, None
    return flip(st, p), f"{TREND_N[p['sig']]} {'상승' if st > 0 else '하락'} 흐름(전 거래일 종가 기준)"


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


def one_sided(a, p):
    """이 에이전트의 이 꼴이 한쪽 방향만 내는가(신호가 있는 날에만 한 방향으로 거래) — 에이전트 정의의 one_side(True 또는 설정을 받는 함수)"""
    o = a.get('one_side') if isinstance(a, dict) else a
    return bool(o(p)) if callable(o) else bool(o)


def _dir_plans(dirf, t0=90000, one_side=None):
    """one_side: 한쪽 방향만 내는 꼴 표시. 그런 꼴은 '같은 날 무조건 매수(매도)'와 거래가 똑같아 견줄 수 없으므로,
    견줄 값을 '그 구간 모든 거래일에 같은 방향·같은 시각·같은 종목으로 무조건 거래한 것'으로 둔다(잠금 규칙 gate.one_sided — 2026-12-07 사용자 결정 "고치기")."""
    def f(X, d, p):
        dn, note = dirf(X, d, p)
        if not dn: return []
        t_in = max(p.get('t_in', t0), t0)
        if p.get('t_out', T_OUT) <= t_in: return []
        pl = veh_plan(X, d, dn, p['veh'], t_in, p.get('t_out', T_OUT), sl_und=p.get('sl', 0), note=note)
        if pl and one_sided(one_side, p): pl['alt'].update(uncond=True, t_in=t_in, dn=dn)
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


# R-34(2026-12-11 사용자 요청 "연구소 할 일 진행"): 야간선물이 크게 오른 날 아침에 사는 3종목.
#   종목은 2026-12-11 분석(stockfit-1211 가지 — 분봉 1년, 코스피 상위 200·방어종목 245개 가운데 '야간선물 +0.7% 이상 날 09:00→11:00'
#   비용 뒤 성적이 앞 60%·뒤 40% 모두 플러스인 종목)에서 고른 것. 지난 날을 본 뒤 고른 종목이라 판정은 등록 다음 거래일부터의 실전으로만 한다.
FO_STK = [('272210', '한화시스템'), ('009420', '한올바이오파마'), ('079550', 'LIG디펜스앤에어로스페이스')]


def fo_stk_plans(X, d, p):
    f = X.feat.get(d)
    if not f: return []
    v = f['night']
    if v != v or v < p['th'] or p['t_out'] <= p['t_in']: return []
    note = f"야간선물 {v:+.2f}% · 간밤 S&P500 {f['us_on']:+.2f}%"
    return [dict(inst='STK:' + c, side=1, t_in=p['t_in'], t_out=p['t_out'], dir=1, sl_pct=p['sl'] or None, note=f'{note} → {n}',
                 alt=dict(inst='K200', t_out=p['t_out'], sl=0, long_only=True)) for c, n in FO_STK]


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
    lead = ((getattr(X, 'snap', None) or {}).get(d) or {}).get('tlead')      # R-42: 전날 저녁에 찍어 둔 테마별 시가총액 순서가 있으면 그것으로 고른다(지금 구성표는 그 뒤 값)
    for _, r in last.iterrows():
        if lead is not None:
            cs = [c for c in lead.get(r['gid'], []) if c not in used]
            if not cs: continue
            c = cs[0]; used.add(c)
            out.append((c, f"{tm.get(r['gid'], {}).get('name', r['gid'])} 강세 점수 {r['score']:.0f}({last['t'].iloc[0]})"))
            if len(out) >= p['N']: break
            continue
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


def stockpat_plans(X, d, p):
    """종목 패턴(2026-12-09): 전날 저녁 1거래일 상승 확률 상위 종목 → 그날 아침 사서 그날 판다. src '기록만' = 장부에 얼린 날만(재현 날은 쉼)"""
    sp = (getattr(X, 'stockpat', None) or {}).get(d)
    if not sp: return []
    if p['src'] == '기록만' and sp.get('src') != '기록': return []
    cs = [(c, pv) for c, pv in sp.get('picks', []) if pv >= p['th']][:p['N']]
    return [dict(inst='STK:' + c, side=1, t_in=p['t_in'], t_out=p['t_out'], dir=1, sl_pct=p['sl'] or None, note=f"종목 패턴 1일 상승 {round(pv * 100)}%({sp.get('src')})",
                 alt=dict(inst='K200', t_out=p['t_out'], sl=0, long_only=True)) for c, pv in cs]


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


# ================================================================ 2026-12-07 추가 — 밀린 가설 한꺼번에 등록(사용자 지시 "최대로 진행")
#   등록한 다음 거래일부터의 성적만 '등록 뒤 실전'으로 따로 센다(paper/state/registry.json). 지난 날 성적은 참고 값이다.
hm_ = lambda t: f"{int(t) // 10000:02d}:{int(t) // 100 % 100:02d}"


# ---------------------------------------------------------------- 값 흐름(1분봉만 본다): 장 초반 흐름 · 분 단위 흐름
def open_dir(X, d, p):
    k = X.day('K200', d)
    if k is None: return 0, None
    now = k.at(hms(sec(90000) + p['win'] * 60))                           # 그 시각 전에 끝난 봉까지
    if now is None: return 0, None
    r = (now / (float(k.o[0]) if p['ref'] == '시가 대비' else k.pc) - 1) * 100
    dn = 1 if r >= p['th'] else -1 if r <= -p['th'] else 0
    return flip(dn, p), f"장 초반 {p['win']}분 {p['ref']} {r:+.2f}%"


def open_plans(X, d, p):
    dn, note = open_dir(X, d, p)
    if not dn: return []
    if p['when'] == '14:50~15:15': t_in, t_out = 145000, T_OUT
    else: t_in, t_out = hms(sec(90000) + p['win'] * 60 + 60), (110000 if p['when'] == '이어서 11:00 까지' else T_OUT)
    if t_out <= t_in: return []
    pl = veh_plan(X, d, dn, p['veh'], t_in, t_out, sl_und=p['sl'], note=note)
    return [pl] if pl else []


def mom_dir(X, d, p):
    f = X.day('FUT', d)
    if f is None: return 0, None
    a = f.at(p['T']); b = f.at(hms(sec(p['T']) - p['look'] * 60))
    if a is None or b is None: return 0, None
    r = (a / b - 1) * 100
    dn = 1 if r >= p['th'] else -1 if r <= -p['th'] else 0
    return flip(dn, p), f"{hm_(p['T'])} 직전 {p['look']}분 선물 {r:+.2f}%"


def mom_plans(X, d, p):
    dn, note = mom_dir(X, d, p)
    if not dn: return []
    t_in = hms(sec(p['T']) + 60); t_out = min(T_OUT, hms(sec(p['T']) + 60 + p['hold'] * 60)) if p['hold'] else T_OUT
    if t_out <= t_in: return []
    pl = veh_plan(X, d, dn, p['veh'], t_in, t_out, note=note)
    return [pl] if pl else []


# ---------------------------------------------------------------- 코스피 대시보드: 외국인 투매 신호 · 재진입 조합 상태 · 애프터마켓 → 다음 날 / 연구소: 다른 통과 조합
def fpanic_dir(X, d, p):
    x = X.fpanic_recent(d, p['n'])
    return (flip(1, p), f"외국인 투매 신호 {x}(최근 {p['n']}거래일 안)") if x else (0, None)


def reentry_dir(X, d, p):
    st = X.state_asof(d)
    if st is None: return 0, None
    dn = 1 if st == '보유' else (-1 if p['cash'] == '하락 쪽' else 0)
    return flip(dn, p), f"재진입 조합 상태 {st}(전 거래일까지)"


def am_dir(X, d, p):
    pv = X.prev.get(d); v = X.am.get(pv) if pv else None
    if v is None: return 0, None
    dn = 1 if v >= p['th'] else -1 if v <= -p['th'] else 0
    return flip(dn, p), f"전 거래일 애프터마켓 대형 50 {v:+.2f}%"


def labx_dir(X, d, p):
    n = X.labx_open(d)
    return (flip(1, p), f"연구소 통과 조합 {n}개가 보유 기간") if n >= p['n'] else (0, None)


# ---------------------------------------------------------------- 돈의 흐름: 장중 프로그램 매매 · 주식선물 투자자별 · 선물 개인
#   '_x' 파일의 s_* 칸 = 한국투자 시장 코드 999·S001 = 주식선물 시장 전체(코스피 현물이 아님 — 2026-12-27 확인: _money 의 코스피 현물과 크기·부호가 다르고 셋을 더하면 0 에 가까움). 이름만 고쳤고 계산은 그대로다.
def _flow_dir(suffix, cols, scale, unit, label):
    def f(X, d, p):
        fl = X.flowx(d, suffix, cols[p['who']] if isinstance(cols, dict) else cols)
        if fl is None: return 0, None
        ts, q = fl; T = sec(p['t_in']); i = int(np.searchsorted(ts, T, 'right')) - 1
        if i < 0 or T - ts[i] > 900: return 0, None                      # 그 시각 15분 안에 받은 값이 없으면 쉼
        v = q[i]
        if p['kind'] == '30분 변화':
            j = int(np.searchsorted(ts, T - 1800, 'right')) - 1
            if j < 0 or (T - 1800) - ts[j] > 900: return 0, None
            v = q[i] - q[j]
        v = v / scale
        dn = 1 if v >= p['th'] else -1 if v <= -p['th'] else 0
        return flip(dn, p), f"{label}{' ' + p['who'] if isinstance(cols, dict) else ''} {p['kind']} {v:+,.0f}{unit}({hm_(hms(int(ts[i])))} 기준)"
    return f


prog_dir = _flow_dir('_prog', {'비차익': 'nabt_smtn_ntby_tr_pbmn', '전체': 'whol_smtn_ntby_tr_pbmn'}, 100.0, '억', '프로그램 순매수')
spot_dir = _flow_dir('_x', {'외국인': 's_frgn_ntby_tr_pbmn', '기관': 's_orgn_ntby_tr_pbmn', '개인': 's_prsn_ntby_tr_pbmn'}, 100.0, '억', '주식선물 순매수')
ind_dir = _flow_dir('', 'f_prsn_ntby_qty', 1.0, '계약', '선물 개인 순매수')


def _flow_plans(dirf):
    def f(X, d, p):
        dn, note = dirf(X, d, p)
        if not dn: return []
        pl = veh_plan(X, d, dn, p['veh'], hms(sec(p['t_in']) + 60), T_OUT, sl_und=p['sl'], note=note)
        return [pl] if pl else []
    return f


# ---------------------------------------------------------------- 장중 도달 확률: 장중 판(10:00·13:00·14:50)의 '지금보다 높게 끝날 확률'
MIDT = {'10:00판': ('b1000', 100200), '13:00판': ('b1300', 130200), '14:50판': ('b1450', 145200)}


def mid_dir(X, d, p):
    x = (X.mid.get(d) or {}).get(MIDT[p['board']][0])
    if not x: return 0, None
    s_ = x['p'] - 50
    dn = 1 if s_ >= p['th'] else -1 if s_ <= -p['th'] else 0
    return flip(dn, p), f"{p['board']} 지금보다 높게 끝날 확률 {x['p']:.0f}%"


def mid_plans(X, d, p):
    dn, note = mid_dir(X, d, p)
    if not dn: return []
    pl = veh_plan(X, d, dn, p['veh'], MIDT[p['board']][1], T_OUT, sl_und=p['sl'], note=note)
    return [pl] if pl else []


# ================================================================ 옵션(2026-12-07 사용자 답 "옵션까지 진행") — 장부·등급을 따로 둔다
#   구조: straddle = 등가격 콜+풋(양매수·양매도) / strangle = 판이 말한 자리 바깥의 콜+풋 / call·put = 등가격 한쪽 매수.
#   수익률은 기초자산 기준 %(paper/opt.py). 견줄 값 = 같은 날·같은 시각 같은 구조의 무조건 매수·무조건 매도(방향 매수는 콜 매수·풋 매수).
def opt_pl(struct, side, t_in, t_out, dte, note, stop=0, touch=False, dirn=None, kc=None, kp=None, uncond=False):
    o = dict(struct=struct, side=side, dte=dte, stop=stop, touch=touch, kc=kc, kp=kp)
    if struct in ('call', 'put'): alt = dict(optL=dict(o, struct='call', side=1, stop=0), optS=dict(o, struct='put', side=1, stop=0))
    else: alt = dict(optL=dict(o, side=1, stop=0, touch=False), optS=dict(o, side=-1, stop=0, touch=False))
    alt.update(t_in=t_in, t_out=t_out, uncond=uncond)
    return dict(opt=o, inst='OPT', side=side, t_in=t_in, t_out=t_out, dir=(dirn if dirn is not None else side), note=note, alt=alt)


OB = {'06:50판': ('pre', 90500), '09:10판': ('post', 91100)}
_width = lambda h, w: (h['hi_q90'] - h['lo_q10']) if w == '90% 폭' else (h['hi_q50'] - h['lo_q50'])


def opt_width_plans(X, d, p):
    """판이 낸 오늘 예상 폭이 지난 N 거래일의 예상 폭 가운데 넓은 쪽이면 양매수, 좁은 쪽이면 양매도(역방향은 거꾸로)"""
    b, t0 = OB[p['board']]; h = _hb(X, d, b)
    if not h: return []
    W = _width(h, p['span']); i = bisect_left(X.dates, d)
    prev = [_width(X.hits[x][b], p['span']) for x in X.dates[max(0, i - p['nd']):i] if (X.hits.get(x) or {}).get(b)]
    if len(prev) < p['nd'] * 0.7: return []
    rank = float(np.mean(np.array(prev) < W))
    side = 1 if rank >= p['hi'] else -1 if rank <= 1 - p['hi'] else 0
    if p['mode'] == '역방향': side = -side
    t_in = max(p['t_in'], t0)
    if not side or p['t_out'] <= t_in: return []
    return [opt_pl('straddle', side, t_in, p['t_out'], p['dte'], f"{p['board']} 예상 폭 {W:.2f}%p — 지난 {p['nd']}일 가운데 {rank * 100:.0f}% 자리")]


def _impl(X, d, t_in, dte_rule):
    """(옵션 값에 든 폭 % = 등가격 콜+풋 ÷ 기초자산 × 100, 만기까지 날 수) — 그 시각 전에 끝난 봉만 본다(R-02, 2026-12-07)"""
    O = getattr(X, 'O', None)
    if O is None: return None
    pk = O.pick(d, t_in, dte_rule)
    if pk is None: return None
    from paper.opt import CO                                    # 늦게 읽음(core ↔ agents 서로 부르기 피함)
    g, K, F = pk; D = O.day(d); pr = g['ks'][K]
    c = O.last(D['codes'][pr['C']], t_in, CO['fresh_min']); q = O.last(D['codes'][pr['P']], t_in, CO['fresh_min'])
    if c is None or q is None or not F: return None
    return (c + q) / F * 100, g['dte']


def opt_implied_plans(X, d, p):
    """판의 오늘 예상 폭 ÷ 옵션 값에 든 폭(등가격 양매수 값 ÷ 기초자산)을, 지난 nd 거래일 가운데 만기까지 날 수가 같은 날의 비율과 견준다.
    순위가 높으면(판이 옵션 값보다 크게 움직인다고 봄) 양매수, 낮으면 양매도. 역방향은 거꾸로. (R-02)"""
    b, t0 = OB[p['board']]; t_in = max(p['t_in'], t0)
    if p['t_out'] <= t_in: return []
    h = _hb(X, d, b)
    if not h: return []
    now = _impl(X, d, t_in, p['dte'])
    if not now or now[0] <= 0: return []
    R0 = _width(h, p['span']) / now[0]; i = bisect_left(X.dates, d); prev = []
    for x in X.dates[max(0, i - p['nd']):i]:
        hx = (X.hits.get(x) or {}).get(b)
        if not hx: continue
        ix = _impl(X, x, t_in, p['dte'])
        if ix and ix[1] == now[1] and ix[0] > 0: prev.append(_width(hx, p['span']) / ix[0])
    if len(prev) < 6: return []
    rank = float(np.mean(np.array(prev) < R0))
    side = 1 if rank >= p['hi'] else -1 if rank <= 1 - p['hi'] else 0
    if p['mode'] == '역방향': side = -side
    if not side: return []
    return [opt_pl('straddle', side, t_in, p['t_out'], p['dte'], f"{p['board']} 예상 폭 {_width(h, p['span']):.2f}%p ÷ 옵션 값에 든 폭 {now[0]:.2f}%(만기 {now[1]}일 전) = {R0:.2f} — 같은 만기 거리 {len(prev)}일 가운데 {rank * 100:.0f}% 자리")]


def opt_edge_plans(X, d, p):
    """판이 말한 예상 고가·저가 자리 바깥의 콜·풋을 판다(또는 산다). 그 시각에 이미 자리 밖이면 쉰다."""
    b, t0 = OB[p['board']]; h = _hb(X, d, b); k = X.day('K200', d)
    if not h or k is None: return []
    hi, lo = (h['hi_q90'], h['lo_q10']) if p['q'] == '90% 자리' else (h['hi_q50'], h['lo_q50'])
    now = k.at(t0)
    if now is None: return []
    r0 = (now / k.pc - 1) * 100
    if not (lo < r0 < hi): return []
    side = -1 if p['side'] == '바깥 양매도' else 1
    return [opt_pl('strangle', side, t0, p['t_out'], p['dte'], f"{p['board']} 예상 고가 {hi:+.2f}% · 저가 {lo:+.2f}% 바깥(지금 {r0:+.2f}%)",
                   touch=(p['stop'] == '행사가에 닿으면'), kc=(1 + hi / 100) / (1 + r0 / 100), kp=(1 + lo / 100) / (1 + r0 / 100))]


ODIR = {'06:50판': 'reach_pre', '09:10판': 'reach_post', '통합 결론': 'verdict', '야간선물·간밤 미국': 'fo', '매수·매도 신호': 'kospi_sig', '장 초반 30분': 'open30'}


def opt_dir_plans(X, d, p):
    """다른 에이전트의 처음 설정이 낸 방향으로 등가격 콜(상승)·풋(하락)을 산다 — 잃을 수 있는 몫이 프리미엄으로 묶인다"""
    a = BY_ID[ODIR[p['src']]]; dn, note = a['dir'](X, d, a['default'])
    if not dn: return []
    if p['mode'] == '역방향': dn = -dn
    t_in = max(p['t_in'], 93200 if p['src'] == '장 초반 30분' else 91100)
    if p['t_out'] <= t_in: return []
    return [opt_pl('call' if dn > 0 else 'put', 1, t_in, p['t_out'], p['dte'], f"{p['src']}: {note or ''} → {'콜' if dn > 0 else '풋'} 매수", dirn=dn)]


def opt_cal_plans(X, d, p):
    """만기 달력만 본다: 만기일·만기 전날·만기 2일 전에 등가격 양매수·양매도. 견줄 값은 '매일' 같은 시각 같은 구조."""
    if p['t_out'] <= p['t_in']: return []
    return [opt_pl('straddle', 1 if p['side'] == '양매수' else -1, p['t_in'], p['t_out'], p['day'], f"달력: {p['day']} {hm_(p['t_in'])}~{hm_(p['t_out'])}", uncond=True)]


def opt_base(side):
    return lambda X, d, p: [opt_pl('straddle', side, 90500, T_OUT, '전부', '매일 09:05 등가격 양' + ('매수' if side > 0 else '매도') + ' → 15:15')]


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
    dict(id='kospi_vrp', board='코스피 대시보드', name='VIX − 실현 변동성 신호', time='전 거래일 저녁', dir=vrp_dir, plans=_dir_plans(vrp_dir, one_side=True), one_side=True,
         desc='VIX − 실현 변동성 신호(다음 날 시가 매수, 20거래일 보유)의 보유 기간에 그날 하루씩 상승 쪽으로 들어간다.',
         default=G(days='보유 기간 내내', veh='etf', t_in=90000, t_out=T_OUT, sl=0, mode='순방향'),
         grid=G(days=['보유 기간 내내', '매수일만'], veh=VEH, t_in=[90000, 93000], t_out=[110000, T_OUT], sl=SL, mode=MODE)),
    dict(id='lab', board='연구소', name='통과 신호(분기물 콜벽)', time='이틀 전 저녁', dir=lab_dir, plans=_dir_plans(lab_dir, one_side=True), one_side=True,
         desc='연구소 통과 신호(분기물 콜벽 아래 1.5% 안 + 벽 물량 5일 증가 → 하루 쉬고 매수, 3거래일 보유)의 보유 기간에 그날 하루씩 상승 쪽으로 들어간다.',
         default=G(days='보유 기간 내내', veh='etf', t_in=90000, t_out=T_OUT, sl=0, mode='순방향'),
         grid=G(days=['보유 기간 내내', '매수일만'], veh=VEH, t_in=[90000, 93000], t_out=[110000, T_OUT], sl=SL, mode=MODE)),
    dict(id='fo', board='선물옵션', name='야간선물·간밤 미국 → 한국 장', time='06:50', dir=fo_dir, plans=fo_plans,
         desc='야간선물·간밤 S&P500 등락이 클 때 그 방향을 따라가거나(순방향) 거꾸로(역방향) 들어간다. 08:46 진입은 선물만.',
         default=G(src='야간선물', th=0.7, veh='fut', t_in=84600, t_out=110000, sl=0, mode='순방향'),
         grid=G(src=['야간선물', '간밤 S&P500', '둘의 평균'], th=[0.3, 0.7, 1.5], veh=['lev', 'fut'], t_in=[84600, 90100, 93000], t_out=[93000, 110000, T_OUT], sl=SL, mode=MODE)),
    dict(id='fo_stk', board='선물옵션', name='야간선물 매수 날 3종목(R-34)', time='06:50', plans=fo_stk_plans, stock=True,
         desc='야간선물이 기준 이상 오른 날 09:00 에 한화시스템·한올바이오파마·LIG디펜스앤에어로스페이스를 종목마다 사서 그날 판다. '
              '3종목은 2026-12-11 사용자 요청 분석(분봉 1년)에서 고른 것이라 지난 날 성적은 좋게 나오게 되어 있다 — 판정은 등록 다음 거래일부터의 실전으로만(R-34).',
         default=G(th=0.7, t_in=90000, t_out=110000, sl=0),
         grid=G(th=[0.3, 0.7, 1.5], t_in=[90000], t_out=[110000, T_OUT, 153000], sl=[0, 2.0, 3.0])),   # 153000 = 15:30 마감 단일가(R-23 과 같음)
    dict(id='money', board='돈의 흐름', name='장중 선물 외국인 수급', time='장중', dir=money_dir, plans=money_plans, known=lambda p: hms(sec(p['t_in']) + 60),
         desc='그 시각까지 코스피200 선물 외국인 누적 순매수(또는 30분 변화)가 클 때 그 방향으로 들어간다.',
         default=G(kind='누적', th=300, t_in=100000, veh='fut', sl=0, mode='순방향'),
         grid=G(kind=['누적', '30분 변화'], th=[300, 1000, 3000], t_in=[93000, 100000, 110000, 130000, 140000], veh=['lev', 'fut'], sl=SL, mode=MODE)),
    dict(id='theme', board='테마 강세', name='강세 테마 대장주', time='장중', plans=theme_plans, picks=theme_picks, stock=True,
         desc='그 시각 강세로 판정된 세부 테마 가운데 점수 상위 테마의 시가총액 1위 종목을 사서 그날 판다.',
         default=G(T=93000, N=2, t_out=T_OUT, sl=3.0),
         grid=G(T=[93000, 100000, 103000, 130000], N=[1, 2, 3], t_out=[113000, T_OUT, 153000], sl=[0, 2.0, 3.0, 5.0])),   # 153000 = 15:30 마감 단일가(2026-12-10 R-23)
    dict(id='theme_eve', board='테마 강세', name='저녁 강세 테마 대장주', time='저녁', plans=theme_eve_plans, picks=theme_picks, stock=True, eve=True,
         desc='정규장 뒤(16시 이후) 강세로 판정된 세부 테마의 시가총액 1위 종목을 통합 시세(KRX+NXT)로 사서 20시 전에 판다. 저녁 테마 기록이 있는 날(실시간 수집 날)만 계산한다.',
         default=G(T=160000, N=2, t_out=195000, sl=3.0),
         grid=G(T=[160000, 170000, 180000], N=[1, 2, 3], t_out=[190000, 195000], sl=[0, 2.0, 3.0])),
    dict(id='stocks', board='방어종목 명단', name='통합 명단 상위 종목', time='전날 저녁', plans=stocks_plans, stock=True, forward=True,
         desc='전날 저녁 통합 명단의 안정 관찰 상위 종목을 아침에 사서 15:15 에 판다(명단을 전날 찍어 둔 날부터만 계산).',
         default=G(N=3, t_in=90500, sl=0, gate='항상'),
         grid=G(N=[1, 3, 5], t_in=[90500, 93000], sl=[0, 2.0], gate=['항상', '통합 결론 50% 이상일 때만'])),
    dict(id='stockpat', board='종목 패턴', name='1거래일 상승 확률 상위 종목', time='전날 저녁', plans=stockpat_plans, stock=True,
         desc='전날 저녁 종목 패턴이 낸 1거래일 상승 확률(시장 보정 값이 있으면 그것) 상위 종목을 아침에 사서 그날 판다. 재현 = 걷기 전진으로 다시 낸 과거 값, 기록 = 그날 저녁 장부에 얼린 값(2026-12-09 사용자 요청 "모의투자로 신호 전달").',
         default=G(N=3, th=0.55, t_in=90500, t_out=T_OUT, sl=0, src='전부'),
         grid=G(N=[1, 3, 5], th=[0.55, 0.6], t_in=[90500, 93000], t_out=[T_OUT, 153000], sl=[0, 2.0], src=['전부', '기록만'])),   # 153000 = 15:30 마감 단일가(2026-12-10 R-23)
    dict(id='ai', board='AI 경고판', name='종합 단계', time='전날 저녁', dir=ai_dir, plans=_dir_plans(ai_dir), forward=True,
         desc='전날 저녁 AI 경고판 종합 단계가 경고·위험이면 하락 쪽으로 그날 하루만 들어간다(단계를 전날 찍어 둔 날부터만 계산).',
         default=G(long='쉼', veh='etf', t_in=90000, t_out=T_OUT, sl=0),
         grid=G(long=['쉼', '정상이면 매수'], veh=VEH, t_in=[90000, 93000], t_out=[T_OUT], sl=[0, 1.0])),
    # ── 2026-12-07 등록(밀린 가설) ─────────────────────────────────────────────────────────────
    dict(id='open30', board='값 흐름', name='장 초반 흐름', time='09:15~10:00', dir=open_dir, plans=open_plans, known=lambda p: hms(sec(90000) + p['win'] * 60 + 60),
         desc='장 초반(15·30·60분) 등락이 클 때 그 방향을 이어 가거나(순방향) 거꾸로(역방향) 들어간다. "14:50~15:15" 꼴은 초반 방향을 장 끝 25분에 쓴다. 대시보드 값 없이 1분봉만 본다.',
         default=G(win=30, ref='시가 대비', th=0.7, when='이어서 15:15 까지', veh='fut', sl=0, mode='순방향'),
         grid=G(win=[15, 30, 60], ref=['시가 대비', '전날 종가 대비'], th=[0.3, 0.7, 1.5], when=['이어서 11:00 까지', '이어서 15:15 까지', '14:50~15:15'], veh=['lev', 'fut'], sl=[0, 1.0], mode=MODE)),
    dict(id='mom', board='값 흐름', name='분 단위 흐름', time='장중', dir=mom_dir, plans=mom_plans, known=lambda p: hms(sec(p['T']) + 60),
         desc='정한 시각 직전 15·30·60분의 선물 등락이 클 때 그 방향을 이어 가거나 거꾸로 들어가 30분·60분 뒤(또는 15:15)에 나온다. 통합 결론의 분 단위 식과 같은 생김새이고, 계수를 맞추지 않은 고정 꼴이다.',
         default=G(T=100000, look=30, th=0.5, hold=60, veh='fut', mode='순방향'),
         grid=G(T=[100000, 110000, 130000, 140000], look=[15, 30, 60], th=[0.2, 0.5, 1.0], hold=[30, 60, 0], veh=['lev', 'fut'], mode=MODE)),
    dict(id='fpanic', board='코스피 대시보드', name='외국인 투매 신호', time='전 거래일 저녁', dir=fpanic_dir, plans=_dir_plans(fpanic_dir, one_side=True), one_side=True,
         desc='외국인 투매 신호가 최근 1·5·10거래일 안에 켜졌으면 그날 하루 상승 쪽(역방향은 하락 쪽)으로 들어간다.',
         default=G(n=5, veh='etf', t_in=90000, t_out=T_OUT, sl=0, mode='순방향'),
         grid=G(n=[1, 5, 10], veh=VEH, t_in=[90000, 93000], t_out=[110000, T_OUT], sl=SL, mode=MODE)),
    dict(id='reentry', board='코스피 대시보드', name='재진입 조합 상태', time='전 거래일 저녁', dir=reentry_dir, plans=_dir_plans(reentry_dir, one_side=RE_ONE), one_side=RE_ONE,
         desc='재진입 조합의 상태가 "보유"인 날은 상승 쪽, "현금"인 날은 쉬거나 하락 쪽으로 그날 하루만 들어간다.',
         default=G(cash='쉼', veh='etf', t_in=90000, t_out=T_OUT, sl=0, mode='순방향'),
         grid=G(cash=['쉼', '하락 쪽'], veh=VEH, t_in=[90000, 93000], t_out=[110000, T_OUT], sl=SL, mode=MODE)),
    dict(id='trend', board='코스피 대시보드', name='큰 흐름 따라 거래', time='전 거래일 저녁', dir=trend_dir, plans=_dir_plans(trend_dir),
         desc='코스피 대시보드 큰 흐름(3개 다수결·67일선·국면 가격 규칙·조합)의 전 거래일 상태가 상승이면 사고 하락이면 판다(당일 청산). 기본은 사후 추세와 가장 잘 맞은 고정 규칙 3개 다수결(12년 77.8%)과 비용이 가장 싼 선물. 2026-12-10 사용자 요청.',
         default=G(sig='vote3', veh='fut', t_in=90000, t_out=T_OUT, sl=0, mode='순방향'),
         grid=G(sig=list(TREND_N), veh=['etf', 'fut'], t_in=[90000], t_out=[T_OUT], sl=[0, 1.5], mode=MODE)),
    dict(id='am', board='코스피 대시보드', name='애프터마켓 → 다음 날', time='전 거래일 20:23', dir=am_dir, plans=_dir_plans(am_dir),
         desc='전 거래일 애프터마켓(대형 50 종목) 등락이 클 때 다음 날 그 방향을 따라가거나 거꾸로 들어간다.',
         default=G(th=0.5, veh='etf', t_in=90000, t_out=T_OUT, sl=0, mode='순방향'),
         grid=G(th=[0.2, 0.5, 1.0], veh=VEH, t_in=[90000, 93000], t_out=[110000, T_OUT], sl=SL, mode=MODE)),
    dict(id='labx', board='연구소', name='다른 통과 조합', time='전 거래일 저녁', dir=labx_dir, plans=_dir_plans(labx_dir, one_side=True), one_side=True,
         desc='연구소에서 "통과" 등급인 조합(상승 쪽) 가운데 그날 보유 기간에 있는 것이 1·2·4개 이상이면 상승 쪽으로 그날 하루만 들어간다. 통과 목록은 지금 것을 지난 날에도 쓰므로 지난 성적은 좋게 보일 수 있다 — 등록 뒤 성적만 믿는다. 다만 이 목록은 2026-11-24 에 멈춘 연구소 판(보관)의 것이라 그 뒤 새 거래가 나오지 않는다(연구 R-59).',
         default=G(n=1, veh='etf', t_in=90000, t_out=T_OUT, sl=0, mode='순방향'),
         grid=G(n=[1, 2, 4], veh=VEH, t_in=[90000, 93000], t_out=[110000, T_OUT], sl=SL, mode=MODE)),
    dict(id='prog', board='돈의 흐름', name='장중 프로그램 매매', time='장중', dir=prog_dir, plans=_flow_plans(prog_dir), known=lambda p: hms(sec(p['t_in']) + 60),
         desc='그 시각까지 프로그램(비차익 또는 전체) 누적 순매수 금액(또는 30분 변화)이 클 때 그 방향으로 들어간다. 실시간 기록이 있는 날만 계산한다.',
         default=G(who='비차익', kind='누적', th=2000, t_in=100000, veh='fut', sl=0, mode='순방향'),
         grid=G(who=['비차익', '전체'], kind=['누적', '30분 변화'], th=[500, 2000, 5000], t_in=[93000, 100000, 110000, 130000, 140000], veh=['lev', 'fut'], sl=[0, 1.5], mode=MODE)),
    dict(id='spot', board='돈의 흐름', name='장중 주식선물 투자자별', time='장중', dir=spot_dir, plans=_flow_plans(spot_dir), known=lambda p: hms(sec(p['t_in']) + 60),
         desc='그 시각까지 주식선물(시장 전체)의 외국인·기관·개인 누적 순매수 금액(또는 30분 변화)이 클 때 그 방향(역방향은 거꾸로)으로 들어간다. 실시간 기록이 있는 날만 계산한다.',
         default=G(who='외국인', kind='누적', th=1500, t_in=100000, veh='fut', sl=0, mode='순방향'),
         grid=G(who=['외국인', '기관', '개인'], kind=['누적', '30분 변화'], th=[500, 1500, 4000], t_in=[93000, 100000, 110000, 130000, 140000], veh=['lev', 'fut'], sl=[0, 1.5], mode=MODE)),
    dict(id='money_ind', board='돈의 흐름', name='장중 선물 개인 수급', time='장중', dir=ind_dir, plans=_flow_plans(ind_dir), known=lambda p: hms(sec(p['t_in']) + 60),
         desc='그 시각까지 코스피200 선물 개인 누적 순매수(또는 30분 변화)가 클 때 그 방향(역방향은 거꾸로)으로 들어간다. 개인 수급의 힘을 재는 판의 값이다.',
         default=G(kind='누적', th=300, t_in=100000, veh='fut', sl=0, mode='역방향'),
         grid=G(kind=['누적', '30분 변화'], th=[300, 1000, 3000], t_in=[93000, 100000, 110000, 130000, 140000], veh=['lev', 'fut'], sl=SL, mode=MODE)),
    dict(id='reach_mid', board='장중 도달 확률', name='장중 판(10:00·13:00·14:50)', time='10:00·13:00·14:50', dir=mid_dir, plans=mid_plans, known=lambda p: MIDT[p['board']][1],
         desc='장중 판이 낸 "지금보다 높게 끝날 확률"이 50%에서 충분히 멀 때 그 방향으로 판이 나온 2분 뒤에 들어가 15:15 에 판다. 판의 값을 쌓기 시작한 날부터만 계산한다.',
         default=G(board='10:00판', th=8, veh='fut', sl=0, mode='순방향'),
         grid=G(board=['10:00판', '13:00판', '14:50판'], th=[3, 8, 15], veh=['lev', 'fut'], sl=[0, 1.0], mode=MODE)),
    # ── 옵션(장부·등급 따로) ─────────────────────────────────────────────────────────────
    dict(id='opt_width', board='옵션', name='예상 폭 → 양매수·양매도', time='06:50·09:10', plans=opt_width_plans, opt=True,
         desc='장중 도달 확률 판이 낸 오늘 예상 폭이 지난 20·60거래일의 예상 폭 가운데 넓은 쪽이면 등가격 콜+풋을 사고(양매수), 좁은 쪽이면 판다(양매도). 역방향은 거꾸로.',
         default=G(board='06:50판', span='90% 폭', nd=20, hi=0.67, t_in=90500, t_out=T_OUT, dte='전부', mode='순방향'),
         grid=G(board=['06:50판', '09:10판'], span=['90% 폭', '중간 폭'], nd=[20, 60], hi=[0.67, 0.8], t_in=[90500, 93000, 100000], t_out=[130000, T_OUT], dte=['전부', '만기일만', '1일 이하'], mode=MODE)),
    dict(id='opt_implied', board='옵션', name='예상 폭 ÷ 옵션 값에 든 폭', time='06:50·09:10', plans=opt_implied_plans, opt=True,
         desc='판의 오늘 예상 폭을 그 시각 등가격 콜+풋 값에 든 폭(기초자산 대비)으로 나눈 비율을, 지난 거래일 가운데 만기까지 날 수가 같은 날의 비율과 견준다. 높은 쪽이면 양매수(옵션이 싸다고 봄), 낮은 쪽이면 양매도. 역방향은 거꾸로. (2026-12-07 등록, R-02)',
         default=G(board='06:50판', span='90% 폭', nd=60, hi=0.67, t_in=90500, t_out=T_OUT, dte='전부', mode='순방향'),
         grid=G(board=['06:50판', '09:10판'], span=['90% 폭', '중간 폭'], nd=[60, 120], hi=[0.67, 0.8], t_in=[90500, 93000], t_out=[130000, T_OUT], dte=['전부', '만기일만', '1일 이하'], mode=MODE)),
    dict(id='opt_edge', board='옵션', name='예상 범위 바깥 콜·풋', time='06:50·09:10', plans=opt_edge_plans, opt=True,
         desc='판이 말한 예상 고가 자리 위의 콜과 예상 저가 자리 아래의 풋을 판다(바깥 양매도) — 값이 예상 범위 안에 머물면 프리미엄이 남는다. 바깥 양매수는 거꾸로 범위를 벗어나는 쪽에 건다.',
         default=G(board='06:50판', q='90% 자리', side='바깥 양매도', t_out=T_OUT, stop='없음', dte='전부'),
         grid=G(board=['06:50판', '09:10판'], q=['90% 자리', '중간 자리'], side=['바깥 양매도', '바깥 양매수'], t_out=[130000, T_OUT], stop=['없음', '행사가에 닿으면'], dte=['전부', '만기일만', '1일 이하'])),
    dict(id='opt_dir', board='옵션', name='방향 → 콜·풋 매수', time='09:10~', plans=opt_dir_plans, opt=True,
         desc='다른 에이전트(처음 설정)가 낸 방향으로 등가격 콜(상승)이나 풋(하락)을 산다. 잃을 수 있는 몫이 낸 프리미엄으로 묶인다.',
         default=G(src='09:10판', t_in=91100, t_out=T_OUT, dte='전부', mode='순방향'),
         grid=G(src=['06:50판', '09:10판', '통합 결론', '야간선물·간밤 미국', '매수·매도 신호', '장 초반 30분'], t_in=[91100, 93200, 100000], t_out=[110000, 130000, T_OUT], dte=['전부', '만기일만', '1일 이하'], mode=MODE)),
    dict(id='opt_cal', board='옵션', name='만기 달력 양매수·양매도', time='달력', plans=opt_cal_plans, opt=True,
         desc='대시보드 값 없이 만기 달력만 본다: 만기일·만기 전날·만기 2일 전에 정한 시각에 등가격 콜+풋을 사거나 팔아 정한 시각에 나온다. 견줄 값은 매일 같은 시각 같은 구조다.',
         default=G(day='만기일만', side='양매도', t_in=90500, t_out=T_OUT),
         grid=G(day=['만기일만', '만기 전날만', '만기 2일 전만'], side=['양매수', '양매도'], t_in=[90500, 100000, 130000, 140000], t_out=[110000, 130000, 143000, T_OUT])),
    dict(id='base_long', board='견줄 대상', name='매일 시가 매수·15:15 매도', time='-', plans=base_long, base=True, desc='아무것도 보지 않고 매일 KODEX 200 을 시가에 사서 15:15 에 판다.', default=G(), grid=G()),
    dict(id='base_short', board='견줄 대상', name='매일 시가 인버스 매수·15:15 매도', time='-', plans=base_short, base=True, desc='아무것도 보지 않고 매일 KODEX 인버스를 시가에 사서 15:15 에 판다.', default=G(), grid=G()),
    dict(id='base_rand', board='견줄 대상', name='동전 던지기(선물)', time='-', plans=base_rand, base=True, desc='날짜로 정해지는 동전 던지기로 선물을 사거나 판다.', default=G(), grid=G()),
    dict(id='opt_long', board='견줄 대상(옵션)', name='매일 등가격 양매수', time='-', plans=opt_base(1), base=True, opt=True, desc='아무것도 보지 않고 매일 09:05 에 만기가 가장 가까운 등가격 콜+풋을 사서 15:15 에 판다.', default=G(), grid=G()),
    dict(id='opt_short', board='견줄 대상(옵션)', name='매일 등가격 양매도', time='-', plans=opt_base(-1), base=True, opt=True, desc='아무것도 보지 않고 매일 09:05 에 만기가 가장 가까운 등가격 콜+풋을 팔아 15:15 에 되산다.', default=G(), grid=G()),
]

# ================================================================ 10시 이후 선물(2026-12-26 사용자 요청 "모의투자 연구소 상단에 10시 이후 선물 … 정식 모의 에이전트로 등록")
#   신호: 10:00 에 코스피200 선물 외국인 누적 순매수가 플러스면 매수, 마이너스면 매도(0 이거나 기록이 2분 넘게 끊겼으면 쉼) → 10:01 봉 시가에 들어간다.
#     5초 기록이 10:00 에 빈 날은 다른 수집기(돈의 흐름)의 1분 기록으로 대신하고 거래 설명에 적는다(2026-12-27 U-1226-7 가 — 새 꼴이 아니라 같은 에이전트의 자료 보강). 그것도 없으면 쉰다.
#   나오는 법 셋(에이전트를 따로 둬 장부도 따로 쌓는다): 종가까지 · 3번 = 들어간 뒤 고점(매도한 날은 저점)에서 정한 % 꺾이면 · 7번 = 외국인 선물 누적이 들어간 뒤 최고(최저)에서 정한 계약 수만큼 반대로 가면.
#   사는 것 셋: 코스피200 선물 · 삼성전자(현물 — 순매수인 날 매수만) · 삼성전자 주식선물(매수·매도, 잠금 규칙에 cost.sfut 이 있을 때만).
#   연구 S-1224 덧붙임 7·11 을 그대로 옮긴 것이고(계산은 paper/a10lib.py), 2026-11-27~12-24 의 지난 날을 본 뒤 만든 꼴이라 지난 성적은 좋게 나오게 되어 있다 → forward=True, 판정은 등록 다음 거래일부터의 실전으로만.
#   큰 흐름 따라 고르기(trend_pick)의 후보에서는 뺀다(fo_stk 와 같은 까닭).
A10_FROM = '2026-11-26'                                    # 선물 외국인 분 단위 기록이 시작된 날 — 그 앞은 신호를 알 수 없다(분봉 받기도 이날부터)
A10_TGT = {'fut': ('FUT', 154500, '코스피200 선물'), 'sam': ('STK:005930', 153000, '삼성전자'), 'sf': ('SFUT:005930', 154500, '삼성전자 주식선물')}
A10_HOW = {'close': None, 'pull': 'pull', 'back': 'back'}  # 나오는 법 → 크기가 든 설정 이름


def a10_flow(X, d, T=A10.T_SIG):
    """그날 쓸 선물 외국인 누적과 '분 기록으로 대신했나' — 에이전트와 창 자료(paper/after10.py)가 같이 쓴다(2026-12-27 U-1226-7 가)"""
    return A10.pick(X.flow(d), X.flowx(d, '_money', 'fut_f_ct'), T)


def a10_plan_day(day, fl, tgt, how, size, sub=False, T=A10.T_SIG):
    """하루의 가상 주문(없으면 None). T = 결정 시각(하루 중 초 — 10:00 또는 10:09), 들어가는 것은 그 다음 분 봉 시가. day = 그 종목의 하루 1분봉, fl = (하루 중 초, 선물 외국인 누적 계약), sub = fl 이 분 기록(5초 기록이 빈 날)"""
    if day is None or fl is None: return None
    inst, t_end, nm = A10_TGT[tgt]; t_in = A10.T_IN if T == A10.T_SIG else int(A10.hms(T + 60))
    r = A10.decide(day.t, day.h, day.l, fl[0], fl[1], how, size, t_end, allow_short=(tgt != 'sam'), stale=A10.STALE_SUB if sub else A10.STALE_SIG, T=T, t_in=t_in)
    if r is None: return None
    side, v0, k0, t_out, why = r
    note = f"{T // 3600}:{T % 3600 // 60:02d} 선물 외국인 누적 {v0:+,.0f}계약 → {nm} {'매수' if side > 0 else '매도'}" + (' (5초 기록이 비어 분 기록으로 대신함)' if sub else '')
    if tgt == 'fut': alt = dict(veh='fut', t_out=t_out, sl=None)                                      # 견줄 값: 같은 날·같은 시각 선물 무조건 매수·매도
    elif tgt == 'sam': alt = dict(inst=inst, t_out=t_end, sl=0, long_only=True, uncond=True, t_in=t_in, dn=1)   # 매수만: 그 구간 모든 날 같은 시각(10:01 · 10:10) 매수 → 종가(gate.one_sided)
    else: alt = dict(inst=inst, t_out=t_out, sl=0)
    return dict(inst=inst, side=side, t_in=t_in, t_out=t_out, dir=side, note=note, alt=alt, a10=dict(v0=v0, why=why, sub=bool(sub)))


def a10_plan(X, d, tgt, how, size, T=A10.T_SIG):
    if d < A10_FROM: return None
    fl, sub = a10_flow(X, d, T)
    return a10_plan_day(X.day(A10_TGT[tgt][0], d), fl, tgt, how, size, sub, T)


def _a10_plans(tgt, how, T=A10.T_SIG):
    def f(X, d, p):
        pl = a10_plan(X, d, tgt, how, p.get(A10_HOW[how]) if A10_HOW[how] else None, T)
        return [pl] if pl else []
    return f


_A10_WHY = ' 연구 S-1224 덧붙임 7·11 을 옮긴 것으로, 2026-11-27~12-24 의 지난 날을 본 뒤 만든 꼴이라 지난 성적은 좋게 나오게 되어 있다 — 판정은 등록 다음 거래일부터의 실전으로만.'
_A10_SIG = {'fut': '10:00 에 코스피200 선물 외국인 누적 순매수가 플러스면 선물을 사고 마이너스면 판다(10:01 봉 시가).',
            'sam': '10:00 에 코스피200 선물 외국인 누적 순매수가 플러스인 날만 삼성전자를 산다(10:01 봉 시가 — 마이너스인 날은 쉼).',
            'sf': '10:00 에 코스피200 선물 외국인 누적 순매수가 플러스면 삼성전자 주식선물 최근월물을 사고 마이너스면 판다(10:01 봉 시가). 잠금 규칙에 주식선물 비용(cost.sfut)이 있을 때만 거래한다.'}
_A10_OUT = {'close': ('종가까지', ' 종가까지 들고 간다.', G(sig='10:00 선물 외국인 누적'), G()),
            'pull': ('3번 꺾이면 나옴', ' 들어간 뒤 고점(매도한 날은 저점)에서 정한 % 만큼 꺾인 것이 확인되면 다음 봉 시가에 나온다(없으면 종가).', G(pull=A10.PULL0), G(pull=A10.PULL)),
            'back': ('7번 외국인이 반대로 가면 나옴', ' 외국인 선물 누적이 들어간 뒤 최고(매도한 날은 최저)에서 정한 계약 수만큼 반대로 가면 그 분의 다음 다음 봉 시가에 나온다(없으면 종가).', G(back=A10.BACK0), G(back=A10.BACK))}
_A10_NM = {'fut': '코스피200 선물', 'sam': '삼성전자(매수만)', 'sf': '삼성전자 주식선물'}
A10_AGENTS = [dict(id=f'a10_{tg}_{how}', board='10시 이후 선물', name=f'{_A10_NM[tg]} · {o[0]}', time='10:00', plans=_a10_plans(tg, how), known=lambda p: A10.T_IN, forward=True, a10=(tg, how),
                   desc=_A10_SIG[tg] + o[1] + _A10_WHY, default=dict(o[2]), grid=dict(o[3]), **({'one_side': True} if tg == 'sam' else {}))
              for tg in ('fut', 'sam', 'sf') for how, o in _A10_OUT.items()]
AGENTS += A10_AGENTS
# 10:09 결정(2026-12-29 사용자 요청 "10:00 자세히 창에 10:09 비교할수있도록 표기, 교차 검증할것이기에 같은 비중을 둬"): 위와 똑같은 규칙에서 보는 시각만 10:00 → 10:09, 들어가는 시각만 10:01 → 10:10.
#   정의와 확인 기준은 연구 S-1229B(12-29 장이 열리기 전에 적음). 10:00~10:30 을 1분씩 본 뒤 고른 시각이라(S-1229A) 12-28 까지의 성적은 좋게 나오게 되어 있다 → forward=True, 실전으로만 판정.
_A109 = lambda s: s.replace('10:00', '10:09').replace('10:01', '10:10')
_A109_WHY = ' 10:00 규칙과 시각만 다르고 나머지는 똑같다(교차 검증용). 2026-11-27~12-28 을 1분씩 옮겨 본 뒤 고른 시각이라 지난 성적은 좋게 나오게 되어 있다 — 판정은 등록 다음 거래일부터의 실전으로만.'
_A109_OUT = {'close': '종가까지', 'pull': '꺾이면 나옴', 'back': '외국인이 반대로 가면 나옴'}
A109_AGENTS = [dict(id=f'a1009_{tg}_{how}', board='10시 이후 선물', name=f'{_A10_NM[tg]} 10:09 · {_A109_OUT[how]}', time='10:09', plans=_a10_plans(tg, how, A10.T_SIG9), known=lambda p: A10.T_IN9, forward=True, a10=(tg, how),
                    desc=_A109(_A10_SIG[tg]) + o[1] + _A109_WHY, default=dict(o[2], **({'sig': '10:09 선물 외국인 누적'} if how == 'close' else {})), grid=dict(o[3]), **({'one_side': True} if tg == 'sam' else {}))
               for tg in ('fut', 'sam', 'sf') for how, o in _A10_OUT.items()]
AGENTS += A109_AGENTS
# 패턴 탐색 S-1226P(2026-12-26 사용자 요청 "지금까지 데이터로 … 매수·매도 조건 패턴 10가지 찾아" → 찾고 등록까지): 지난 1년 분봉으로 가설 31개를 시험한 뒤 고른 10개.
#   지난 자료를 본 뒤 고른 꼴이라 forward=True(실전만 판정), 큰 흐름 따라 고르기 후보에서도 뺀다(mined). 정의는 paper/mined.py, 가설·기준·결과는 paper/research/s1226_*.json
from paper import mined as _M      # noqa: E402 — 위의 veh_plan·G·MODE 를 쓰므로 여기서 읽는다
AGENTS += _M.MINED
BY_ID = {a['id']: a for a in AGENTS}
ENSEMBLE = dict(id='ensemble', board='통합(전 대시보드)', name='방향 합의', time='09:10',
                desc='09:10 까지 방향을 낸 모든 에이전트(지금 쓰는 설정)의 방향을 그 전날까지의 성적으로 무게를 달아 합친다. 합의가 충분할 때만 들어간다.',
                default=G(th=0.5, w='성적 가중', veh='etf', t_in=91100, sl=0), grid=G(th=[0.2, 0.5, 0.8], w=['성적 가중', '같은 무게'], veh=VEH, t_in=[91100, 93000, 100000], sl=SL),
                members=['reach_eve', 'reach_pre', 'reach_post', 'verdict', 'kospi_q', 'kospi_sig', 'kospi_vrp', 'lab', 'fo', 'ai'])
# 큰 흐름 따라 에이전트 고르기(2026-12-10 사용자 요청): 매달 첫 거래일, 큰 흐름(전 거래일 상태)이 상승인 날·하락인 날을 나눠 그 전 W 거래일의 같은 흐름 날 성적으로
#   에이전트를 고르고(8일 이상 · 평균 > 0 인 위 K개), 그 달에는 그날 흐름에 맞는 에이전트의 거래를 따른다. 미래 값 없음. 후보 = 견줄 대상·옵션·종목 패턴(지난 값이 다시 계산됨)을 뺀 에이전트.
TREND_PICK = dict(id='trend_pick', board='통합(전 대시보드)', name='큰 흐름 따라 에이전트 고르기', time='전 거래일 저녁',
                  desc='매달 첫 거래일에 큰 흐름이 상승인 날과 하락인 날을 나눠, 그 전 W 거래일 동안 같은 흐름의 날에 성적이 좋았던 에이전트 K개(8일 이상 · 평균 > 0)를 고르고, 그 달에는 그날 흐름에 맞는 에이전트의 거래를 그대로 따른다(같은 거래가 겹치면 한 번). 2026-12-10 사용자 요청.',
                  default=G(sig='vote3', K=3, W=120), grid=G(sig=['vote3', 'ema67', 'regime_px'], K=[1, 3], W=[60, 120]),
                  members=[a['id'] for a in AGENTS if not a.get('base') and not a.get('opt') and not a.get('a10') and not a.get('mined') and a['id'] not in ('stockpat', 'fo_stk')])   # fo_stk(R-34)는 지난 날을 본 뒤 고른 종목이라 뺀다


def variants(a):
    ks = list(a['grid'].keys())
    if not ks: return [dict(a['default'])]
    out = [dict(zip(ks, v)) for v in product(*[a['grid'][k] for k in ks])]
    if a['default'] not in out: out.insert(0, dict(a['default']))
    return out


def pkey(p): return '|'.join(f'{k}={p[k]}' for k in sorted(p))

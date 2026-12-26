#!/usr/bin/env python3
"""연구소 S-1224 덧붙임 10 [가] — 3번 확장: 중간 고점이 꺾여 확정된 뒤 매도(1년 1분봉)에 조건을 넓혀 전부 계산.
조건 하나씩 + 서로 다른 조건 두 개의 모든 조합 × 틀(대상 2 × 꺾임 크기 5 × 나오기 10). 기준은 backlog.json S-1224 pre '덧붙임 10'. 읽기만 한다."""
import argparse, json, os, sys, time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from toplib_1224 import Tgt, load, read_bars, bh, hm, norm_p  # noqa: E402
from sellxlib_1224 import MODES, MULT, NM, prep, sim10  # noqa: E402

ap = argparse.ArgumentParser()
for a in ('rbars', 'vp', 'sd', 'deriv', 'main', 'fo', 'rules', 'last', 'out'): ap.add_argument('--' + a, required=True)
ap.add_argument('--flips', type=int, default=500)
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True); T0 = time.time()
FEE = json.load(open(A.rules, encoding='utf-8'))['cost']['fut']['fee_pct']
ZS = (0.5, 0.7, 1.0, 1.5, 2.0)
r4 = lambda x: None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), 4)
log = lambda *a: print(f'[{time.time() - T0:6.1f}s]', *a, flush=True)

F, S = load(A.rbars, A.vp, A.main, A.last)
HX = Tgt('SK하이닉스', read_bars(f'{A.vp}/bars/stk/*.csv.gz', '000660', A.last), 540, 919, 930, lambda p: 1000)
EF = Tgt('KODEX200', read_bars(f'{A.rbars}/bars/etf/*.csv.gz', '069500', A.last), 540, 919, 930, lambda p: 5)


for g in (F, S, HX, EF): prep(g)


# ───────── 날짜 단위 값(장 시작 전 · 전날 일별 수급·파생) ─────────
num = lambda s: pd.to_numeric(s.astype(str).str.replace(',', ''), errors='coerce')
DAYS = F.days; DI = F.di; nd = len(DAYS); DY = pd.DataFrame(index=DAYS); prevday = pd.Series([None] + DAYS[:-1], index=DAYS)
dn = lambda s: s.astype(str).str.slice(0, 10).str.replace('/', '-')


def daily(path, datecol, cols, **kw):
    d = pd.read_csv(path, dtype=str, **kw); d['date'] = dn(d[datecol]); d = d.drop_duplicates('date', keep='last').set_index('date'); return d[cols].apply(num)


def prev_of(tab):
    """그 날의 '전 거래일' 줄을 가져옴(일별 자료는 장 마감 뒤에야 나오므로 전날 값만 씀)"""
    return tab.reindex(prevday.values).set_index(prevday.index)


k2i = daily(f'{A.sd}/daily/k200_inv.csv', 'date', ['frg', 'ins', 'ind']); p = prev_of(k2i); DY['pf_frg'], DY['pf_ins'], DY['pf_ind'] = p.frg, p.ins, p.ind
ksi = daily(f'{A.sd}/daily/kospi_inv.csv', 'date', ['frg', 'ins', 'ind']); p = prev_of(ksi); DY['ps_frg'], DY['ps_ins'], DY['ps_ind'] = p.frg, p.ins, p.ind
pg = pd.read_csv(f'{A.deriv}/program_daily.csv.gz', dtype=str); pg['date'] = dn(pg['날짜']); pg['v'] = num(pg.NETBID_TRDVAL)
for nm_, col in (('전체', 'pp_all'), ('차익', 'pp_arb'), ('비차익', 'pp_nab')):
    DY[col] = prev_of(pg[pg.ITM_TP_NM == nm_].drop_duplicates('date', keep='last').set_index('date')[['v']]).v
i12 = pd.read_csv(f'{A.sd}/daily/inv12.csv', dtype=str); i12['date'] = dn(i12.date); i12 = i12.drop_duplicates('date', keep='last').set_index('date').apply(num)
sm = pd.DataFrame({'frg': i12.n_frgn_reg + i12.n_frgn_nreg, 'ins': i12[['n_scrt', 'n_ivtr', 'n_pe', 'n_bank', 'n_insu', 'n_mrbn', 'n_fund']].sum(axis=1), 'ind': i12.n_prsn}); p = prev_of(sm)
DY['pm_frg'], DY['pm_ins'], DY['pm_ind'] = p.frg, p.ins, p.ind
DY['pm_prog'] = prev_of(daily(f'{A.sd}/daily/prog.csv', 'date', ['p_net'])).p_net; DY['pm_short'] = prev_of(daily(f'{A.sd}/daily/short.csv', 'date', ['s_rt'])).s_rt
kf = pd.read_csv(f'{A.sd}/daily/k200_fut.csv', dtype=str); kf['date'] = dn(kf.date); kf = kf.drop_duplicates('date', keep='last').set_index('date'); kfn = kf[['c', 'k200', 'oi']].apply(num)
kfn['basis'] = kfn.c - kfn.k200; kfn['doi'] = kfn.oi.diff().where(kf.cm == kf.cm.shift(1)); p = prev_of(kfn); DY['p_basis'], DY['p_doi'] = p.basis, p.doi
iv = daily(f'{A.deriv}/iv_daily.csv', 'BAS_DD', ['REP_IMP_VOLT']); iv['d'] = iv.REP_IMP_VOLT.diff(); p = prev_of(iv); DY['p_iv'], DY['p_div'] = p.REP_IMP_VOLT, p.d
DY['p_pcr'] = prev_of(daily(f'{A.deriv}/pcr_daily.csv', 'TRD_DD', ['PCRATIO'])).PCRATIO
cl = pd.Series(F.close, index=DAYS); op = pd.Series(F.open, index=DAYS)
DY['p_ret'] = (cl / cl.shift(1) - 1).shift(1) * 100; DY['p_intra'] = (cl / op - 1).shift(1) * 100; DY['p_ret5'] = (cl.shift(1) / cl.shift(6) - 1) * 100; DY['p_leg3'] = pd.Series(F.prevleg, index=DAYS).astype(float)
px = pd.read_csv(f'{A.fo}/px.csv'); px = px.pivot_table(index='date', columns='sym', values='close', aggfunc='last').sort_index(); pr = px.apply(lambda s_: s_.dropna().pct_change()).reindex(px.index) * 100   # 종목마다 자기 거래일끼리의 등락
vx = pd.read_csv(f'{A.fo}/vix.csv').drop_duplicates('date', keep='last').set_index('date').vix


def before(tab, d):
    """그 날짜보다 앞선 마지막 줄(간밤 미국 장 = 한국 날짜보다 앞선 마지막 미국 거래일)"""
    k = tab.index.searchsorted(d, 'left') - 1; return tab.iloc[k] if k >= 0 else None


for d in DAYS:
    r = before(pr, d)
    if r is not None and (pd.Timestamp(d) - pd.Timestamp(r.name)).days <= 5:
        for s_, c_ in (('spx', 'us_spx'), ('ndx', 'us_ndx'), ('sox', 'us_sox'), ('usdkrw', 'us_krw')): DY.loc[d, c_] = r.get(s_, np.nan)
    v = before(vx, d)
    if v is not None: DY.loc[d, 'us_vix'] = float(v)
nh = pd.read_csv(f'{A.fo}/night_hourly.csv').drop_duplicates('date', keep='last').set_index('date'); nh = nh.last_pct.where(nh.n_bars >= 100); DY['night'] = prev_of(nh.to_frame('v')).v
nx = pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in sorted(__import__('glob').glob(f'{A.rbars}/bars/nxp/*.csv.gz'))]); nx = nx[(nx.code == '005930') & (nx.date <= A.last)].sort_values(['date', 'time'])
sprev = pd.Series(S.prev, index=S.days); DY['pre_ss'] = (nx.groupby('date').c.last().reindex(DAYS) / sprev.reindex(DAYS) - 1) * 100
wd = pd.to_datetime(pd.Series(DAYS, index=DAYS)); DY['wd'] = wd.dt.weekday; DY['exp'] = ((wd.dt.weekday == 3) & (wd.dt.day >= 8) & (wd.dt.day <= 14)).astype(float)
DY['gap_f'] = pd.Series(F.gap, index=DAYS) * 100; DY['gap_s'] = (pd.Series(S.gap, index=S.days) * 100).reindex(DAYS)
H1DAYS = [d for i, d in enumerate(DAYS) if F.half[i]]; ter = lambda c: tuple(np.nanquantile(DY.loc[H1DAYS, c].to_numpy(float), [1 / 3, 2 / 3]))   # 셋으로 나누는 경계는 앞 절반 날짜에서만
TER = {c: ter(c) for c in ('us_vix', 'p_iv', 'p_pcr', 'pm_short')}
log('날짜 단위 값', DY.shape, {c: int(DY[c].notna().sum()) for c in ('pf_frg', 'pp_all', 'pm_frg', 'us_spx', 'us_vix', 'night', 'pre_ss', 'p_iv', 'p_pcr', 'p_basis', 'p_doi')})

# ───────── 사건(중간 고점 확정)과 사건 단위 값 ─────────
SLOT_E = {'선물': [525, 540] + list(range(570, 901, 30)) + [936], '삼성전자': [540] + list(range(570, 901, 30)) + [921]}
SLOT_L = ['08:45~09:00'] + [f'{hm(a)}~{hm(a + 30)}' for a in range(540, 900, 30)] + ['15:00~마감']
slot_of = lambda nm, m: int(np.searchsorted(SLOT_E[nm], m, 'right') - 1) + (0 if nm == '선물' else 1)


def at(X, date, m, arr):
    """다른 종목의 같은 시각 값(그 분까지의 마지막 값)"""
    i = X.di.get(date); j = m - X.m0
    if i is None or j < 0: return np.nan
    return arr[i][min(j, arr.shape[1] - 2)]


def build(T, z):
    nm = T.name; O = F if nm == '삼성전자' else S; rows, R1, R2, EP = [], [], [], []
    for i, d in enumerate(T.days):
        if T.late[i]: continue
        zz = [p_ for p_ in T.zigzag(i, z / 100) if p_['kind'] == 'H']; prevH = None
        for k, p_ in enumerate(zz):
            j, jc, ph = p_['j'], p_['jc'], p_['p']; s = sim10(T, i, jc, ph, z / 100, FEE)
            if s is None: prevH = ph; continue
            je, r1, r2, e1 = s; t, tc = T.t(j), T.t(jc); nb = T.nb[i]; avg = T.cV[i, j] / max(nb[j], 1); cc = T.C[i, jc]; vw = T.cPV[i, jc] / T.cV[i, jc] if T.cV[i, jc] > 0 else np.nan
            orj = min(30, T.C.shape[1] - 2); orok = tc >= T.m0 + 30; j30 = max(j - 30, int(T.first[i])); b5 = slice(max(j - 5, 0), j)
            fo9 = at(F, d, 540, F.O); f_now = at(F, d, tc, F.fC); e_now = at(EF, d, tc, EF.fC); s_now = at(S, d, tc, S.fC); h_now = at(HX, d, tc, HX.fC)
            ei, si, hi = EF.di.get(d), S.di.get(d), HX.di.get(d); oi = O.di.get(d)
            fr9 = f_now / fo9 - 1 if tc > 540 and fo9 == fo9 else np.nan
            row = dict(target=nm, z=z, date=d, i=i, k=k + 1, t_high=t, t_conf=tc, t_entry=T.t(je), price=ph, half1=bool(T.half[i]), slot=slot_of(nm, tc),
                       is_dayhigh=float(ph >= T.rH[i, jc] - 1e-9), rise=(ph / p_['prev_p'] - 1) * 100, rise_min=t - T.t(p_['prev_j']), lag=tc - t, hi_open=(ph / T.open[i] - 1) * 100,
                       c_open=(cc / T.open[i] - 1) * 100, c_prev=(cc / T.prev[i] - 1) * 100 if T.prev[i] == T.prev[i] else np.nan, c_vwap=(cc / vw - 1) * 100 if vw == vw else np.nan,
                       lower_high=np.nan if prevH is None else float(ph < prevH), from_daylow=float(p_['prev_p'] <= T.rL[i, j] + 1e-9),
                       orpos=np.nan if not orok else (1.0 if cc > T.rH[i, orj - 1] else -1.0 if cc < T.rL[i, orj - 1] else 0.0), rng=(T.rH[i, jc] - T.rL[i, jc]) / T.open[i] * 100,
                       pre30=(T.fC[i, j] / T.fC[i, j30] - 1) * 100 if j30 < j else np.nan,
                       v_high=T.V[i, j] / avg if avg > 0 else np.nan, v_pre5=np.nanmean(T.V[i, b5]) / avg if j >= 1 and avg > 0 and np.isfinite(T.V[i, b5]).any() else np.nan,
                       v_pull=np.nanmean(T.V[i, j + 1:jc + 1]) / avg if jc > j and avg > 0 and np.isfinite(T.V[i, j + 1:jc + 1]).any() else np.nan,
                       relvol=T.cV[i, jc] / T.cVB[i, jc] if T.vbok[i] and T.cVB[i, jc] > 0 else np.nan, cume=T.cE[i, jc],
                       o_off=np.nan if oi is None or tc < O.m0 else (1 - at(O, d, tc, O.fC) / at(O, d, tc, O.rH)) * 100, o_r15=np.nan if oi is None or tc - 15 < O.m0 else (at(O, d, tc, O.fC) / at(O, d, tc - 15, O.fC) - 1) * 100,
                       o_open=np.nan if oi is None or tc < O.m0 else (at(O, d, tc, O.fC) / O.open[oi] - 1) * 100,
                       hx_off=np.nan if hi is None or tc < 540 else (1 - h_now / at(HX, d, tc, HX.rH)) * 100,
                       fut_etf=np.nan if ei is None or fr9 != fr9 else (fr9 - (e_now / EF.open[ei] - 1)) * 100, ss_fut=np.nan if si is None or fr9 != fr9 else ((s_now / S.open[si] - 1) - fr9) * 100)
            rows.append(row); R1.append(r1); R2.append(r2); EP.append(e1); prevH = ph
    ev = pd.DataFrame(rows); ev['nth'] = ev.k.clip(upper=3); ev = ev.join(DY.reindex(ev.date).reset_index(drop=True)); ev['gap'] = ev['gap_f' if nm == '선물' else 'gap_s']
    ev['entry'] = EP; return ev, np.array(R1), np.array(R2)


def base(T, z):
    """같은 30분 칸 시작에 조건 없이 매도(손절은 그때까지 그날 고가) — 앞 절반/뒤 절반 따로 평균"""
    nm = T.name; E = SLOT_E[nm]; acc = {}
    for i, d in enumerate(T.days):
        if T.late[i]: continue
        for s_, m in enumerate(E[:-1]):
            t = m - T.m0 - 1; hs = T.rH[i, t] if t >= 0 and np.isfinite(T.rH[i, t]) else np.inf; r = sim10(T, i, t, hs, z / 100, FEE)
            if r is not None and T.t(r[0]) < E[s_ + 1]: acc.setdefault((bool(T.half[i]), s_ + (0 if nm == '선물' else 1)), []).append(r[1])
    return {k: np.mean(v, 0) for k, v in acc.items()}, {k: len(v) for k, v in acc.items()}


# ───────── 조건(수준) 정의 ─────────
LV = []


def add(kind, feat, lev, f): LV.append((kind, feat, lev, f))


def cut(kind, feat, col, edges, names):
    for n_, (a, b) in zip(names, zip([-np.inf] + list(edges), list(edges) + [np.inf])): add(kind, feat, n_, (lambda a, b: lambda e: (e[col] >= a) & (e[col] < b))(a, b))


def sign(kind, feat, col, pos, neg): add(kind, feat, pos, lambda e: e[col] > 0); add(kind, feat, neg, lambda e: e[col] < 0)


def yes(kind, feat, col, y, n): add(kind, feat, y, lambda e: e[col] == 1); add(kind, feat, n, lambda e: e[col] == 0)


K1, K2, K3, K4 = '가격·시간', '장 시작 전', '전날 수급·파생', '거래량·상대 종목'
for s_, l_ in enumerate(SLOT_L): add(K1, '확정 시각', l_, (lambda s_: lambda e: e.slot == s_)(s_))
cut(K1, '확정 시각', 't_conf', [630, 780], ['10:30 이전', '10:30~13:00', '13:00 이후'])
yes(K1, '그날 최고가인가', 'is_dayhigh', '그날 최고가에서 꺾임', '그날 최고가보다 낮은 고점')
for n_, l_ in ((1, '그날 1번째 중간 고점'), (2, '2번째'), (3, '3번째 이상')): add(K1, '몇 번째 고점', l_, (lambda n_: lambda e: e.nth == n_)(n_))
cut(K1, '직전 저점에서 오른 폭', 'rise', [1, 2], ['1% 미만', '1~2%', '2% 이상'])
cut(K1, '오르는 데 걸린 시간', 'rise_min', [16, 61], ['15분 이하', '16~60분', '60분 넘게'])
cut(K1, '고점→확정 걸린 시간', 'lag', [6, 31], ['5분 이하', '6~30분', '30분 넘게'])
cut(K1, '고점이 시가보다', 'hi_open', [0, 1], ['시가 아래 고점', '시가 위 1% 미만', '시가 위 1% 이상'])
sign(K1, '확정 값 vs 시가', 'c_open', '시가 위', '시가 아래'); sign(K1, '확정 값 vs 전날 종가', 'c_prev', '전날 종가 위', '전날 종가 아래'); sign(K1, '확정 값 vs 거래량 가중 평균값', 'c_vwap', '평균값 위', '평균값 아래')
yes(K1, '앞 고점과 견줌', 'lower_high', '앞 고점보다 낮아짐', '앞 고점보다 높음'); yes(K1, '오름의 출발점', 'from_daylow', '그날 최저가에서 오른 것', '최저가가 아닌 곳에서 오른 것')
for v_, l_ in ((1.0, '첫 30분 범위 위'), (0.0, '첫 30분 범위 안'), (-1.0, '첫 30분 범위 아래')): add(K1, '첫 30분 범위', l_, (lambda v_: lambda e: e.orpos == v_)(v_))
cut(K1, '그때까지 그날 변동폭', 'rng', [1.5, 3], ['1.5% 미만', '1.5~3%', '3% 이상']); cut(K1, '고점 앞 30분 등락', 'pre30', [0, 1], ['0% 이하', '0~1%', '1% 이상'])
cut(K2, '시가 갭', 'gap', [-1, -0.3, 0.3, 1], ['-1% 이하', '-1~-0.3%', '-0.3~+0.3%', '+0.3~+1%', '+1% 이상'])
cut(K2, '밤사이 야간선물', 'night', [-0.5, 0.5], ['-0.5% 아래', '-0.5~+0.5%', '+0.5% 위'])
cut(K2, '간밤 S&P500', 'us_spx', [-0.5, 0.5], ['-0.5% 아래', '-0.5~+0.5%', '+0.5% 위']); cut(K2, '간밤 나스닥100', 'us_ndx', [-0.5, 0.5], ['-0.5% 아래', '-0.5~+0.5%', '+0.5% 위'])
cut(K2, '간밤 반도체지수', 'us_sox', [-1, 1], ['-1% 아래', '-1~+1%', '+1% 위']); cut(K2, '간밤 원달러', 'us_krw', [-0.3, 0.3], ['-0.3% 아래(원화 강세)', '-0.3~+0.3%', '+0.3% 위(원화 약세)'])
cut(K2, 'VIX 수준', 'us_vix', TER['us_vix'], ['낮음', '중간', '높음']); cut(K2, '장전 삼성전자(넥스트레이드)', 'pre_ss', [-0.5, 0.5], ['-0.5% 아래', '-0.5~+0.5%', '+0.5% 위'])
for w_, l_ in enumerate(('월', '화', '수', '목', '금')): add(K2, '요일', l_ + '요일', (lambda w_: lambda e: e.wd == w_)(w_))
add(K2, '옵션 만기일', '둘째 목요일(만기일)', lambda e: e.exp == 1)
for c_, l_ in (('pf_frg', '전날 선물 외국인'), ('pf_ins', '전날 선물 기관'), ('pf_ind', '전날 선물 개인'), ('ps_frg', '전날 현물 외국인'), ('ps_ins', '전날 현물 기관'), ('ps_ind', '전날 현물 개인'),
               ('pp_all', '전날 프로그램 전체'), ('pp_arb', '전날 프로그램 차익'), ('pp_nab', '전날 프로그램 비차익'), ('pm_frg', '전날 삼성전자 외국인'), ('pm_ins', '전날 삼성전자 기관'), ('pm_ind', '전날 삼성전자 개인'), ('pm_prog', '전날 삼성전자 프로그램')):
    sign(K3, l_, c_, '순매수', '순매도')
cut(K3, '전날 삼성전자 공매도 비중', 'pm_short', TER['pm_short'], ['낮음', '중간', '높음']); sign(K3, '전날 베이시스', 'p_basis', '선물이 현물보다 높음', '선물이 현물보다 낮음'); sign(K3, '전날 미결제약정', 'p_doi', '늘어남', '줄어듦')
sign(K3, '전날 내재변동성 변화', 'p_div', '오름', '내림'); cut(K3, '전날 내재변동성 수준', 'p_iv', TER['p_iv'], ['낮음', '중간', '높음']); cut(K3, '전날 풋/콜 거래량 비율', 'p_pcr', TER['p_pcr'], ['낮음', '중간', '높음'])
cut(K3, '전날 등락', 'p_ret', [-1, 1], ['-1% 이하', '-1~+1%', '+1% 이상']); sign(K3, '전날 장중 방향', 'p_intra', '시가보다 올라 마감', '시가보다 내려 마감'); cut(K3, '앞 5거래일 등락', 'p_ret5', [-3, 3], ['-3% 이하', '-3~+3%', '+3% 이상'])
yes(K3, '전날 3% 움직임', 'p_leg3', '있었음', '없었음')
cut(K4, '고점 분 거래량', 'v_high', [2], ['평균의 2배 미만', '평균의 2배 이상']); cut(K4, '고점 앞 5분 거래량', 'v_pre5', [1.5], ['평균의 1.5배 미만', '평균의 1.5배 이상']); cut(K4, '꺾이는 동안 거래량', 'v_pull', [1.5], ['평균의 1.5배 미만', '평균의 1.5배 이상'])
cut(K4, '누적 거래량(앞 20일 같은 시각 대비)', 'relvol', [0.8, 1.3], ['0.8배 아래(적음)', '0.8~1.3배', '1.3배 이상(많음)']); sign(K4, '추정 순매수 누적', 'cume', '오른 봉 거래량이 더 많음', '내린 봉 거래량이 더 많음')
add(K4, '상대 종목 동반 꺾임', '상대도 그날 고가에서 같은 크기 넘게 내려와 있음', lambda e: e.o_off >= e.z); add(K4, '상대 종목 동반 꺾임', '상대는 그만큼 내려오지 않음', lambda e: e.o_off < e.z)
sign(K4, '상대 종목 최근 15분', 'o_r15', '상대 종목 오르는 중', '상대 종목 내리는 중'); sign(K4, '상대 종목 vs 시가', 'o_open', '상대 종목 시가 위', '상대 종목 시가 아래')
cut(K4, 'SK하이닉스', 'hx_off', [1], ['그날 고가에서 1% 안쪽', '그날 고가에서 1% 넘게 내려옴']); sign(K4, '선물 vs KODEX200(09:00 뒤)', 'fut_etf', '선물이 더 강함', '선물이 더 약함'); sign(K4, '삼성전자 vs 선물(09:00 뒤)', 'ss_fut', '삼성전자가 더 강함', '삼성전자가 더 약함')
NL = len(LV); GID = pd.factorize(pd.Series([f'{k}|{f}' for k, f, _, _ in LV]))[0]; ia, ib = np.triu_indices(NL, 1); ok = GID[ia] != GID[ib]; ia, ib = np.r_[np.arange(NL), ia[ok]], np.r_[np.arange(NL), ib[ok]]; NC = len(ia); single = np.arange(NC) < NL
pd.DataFrame([dict(id=n, kind=k, feat=f, level=l, group=int(GID[n])) for n, (k, f, l, _) in enumerate(LV)]).to_csv(f'{A.out}/x3_levels.csv', index=False, encoding='utf-8-sig')
log('조건 수준', NL, '· 묶음', int(GID.max() + 1), '· 한 틀의 칸(하나씩 + 두 개 조합)', NC)

# ───────── 틀마다 모든 칸 계산 ─────────
rng = np.random.default_rng(1224); ALLD = sorted(set(F.days) | set(S.days)); EPS = pd.DataFrame(rng.choice(np.array([-1.0, 1.0], np.float32), (A.flips, len(ALLD))), columns=ALLD)
MAXNULL = np.full(A.flips, -np.inf); FR, SG, TOP, OOS, WF, EVS, PAIRS = [], [], [], [], [], [], []; CNT = dict(cells=0, cells_with_trades=0, eligible=0); OOSALL = []
for T in (F, S):
    nm = T.name; days = [d for i, d in enumerate(T.days) if not T.late[i]]; dmap = {d: n for n, d in enumerate(days)}; ndd = len(days); h1 = np.array([T.half[T.di[d]] for d in days]); eps = EPS[days].to_numpy(np.float32)
    mon = pd.Series(days).str.slice(0, 7); mons = sorted(mon.unique()); mi = mon.map({m: n for n, m in enumerate(mons)}).to_numpy(); MO = np.zeros((len(mons), ndd)); MO[mi, np.arange(ndd)] = 1
    for z in ZS:
        ev, R1, R2 = build(T, z); bs, bn = base(T, z); n = len(ev); di = ev.date.map(dmap).to_numpy()
        C = np.column_stack([np.asarray(f(ev), bool) for _, _, _, f in LV]).astype(np.float64); Bx = np.array([bs.get((h, s), np.full(NM, np.nan)) for h, s in zip(ev.half1, ev.slot)]); XS = R1 - Bx
        o = np.argsort(di, kind='stable'); st = np.searchsorted(di[o], np.arange(ndd + 1)); e0 = ev[['target', 'z', 'date', 'k', 't_high', 't_conf', 't_entry', 'price', 'entry', 'half1', 'slot']].copy(); WON = R1 / 100 * ev.entry.to_numpy()[:, None] * MULT[nm]
        for k in range(NM): e0[f'r{k}'] = np.round(R1[:, k], 4); e0[f'x{k}'] = np.round(XS[:, k], 4)
        EVS.append(e0); Ncell = np.zeros((ndd, NC))
        for d in range(ndd):
            r = o[st[d]:st[d + 1]]
            if len(r): cd = C[r]; Ncell[d] = (cd.T @ cd)[ia, ib]
        for k in range(NM):
            mode, stop = MODES[k % 5], '있음' if k >= 5 else '없음'; r1, r2, xs = R1[:, k], R2[:, k], np.nan_to_num(XS[:, k]); wn = (r1 > 0).astype(float); kw = WON[:, k]; Rc, R2c, Xc, Wc, Kc = (np.zeros((ndd, NC)) for _ in range(5))
            for d in range(ndd):
                r = o[st[d]:st[d + 1]]
                if not len(r): continue
                cd = C[r]; ct = cd.T
                for M, v in ((Rc, r1[r]), (R2c, r2[r]), (Xc, xs[r]), (Wc, wn[r]), (Kc, kw[r])): M[d] = (ct @ (cd * v[:, None]))[ia, ib]
            N = Ncell.sum(0); nz = np.maximum(N, 1); dz = (Ncell > 0).sum(0); N1, N2 = Ncell[h1].sum(0), Ncell[~h1].sum(0); mean = Rc.sum(0) / nz; xm = Xc.sum(0) / nz; sx = np.sqrt((Xc ** 2).sum(0)); tx = np.where(sx > 0, Xc.sum(0) / np.maximum(sx, 1e-12), 0.0)
            sr = np.sqrt((Rc ** 2).sum(0)); tr = np.where(sr > 0, Rc.sum(0) / np.maximum(sr, 1e-12), 0.0); m1, m2 = Rc[h1].sum(0) / np.maximum(N1, 1), Rc[~h1].sum(0) / np.maximum(N2, 1); x1, x2 = Xc[h1].sum(0) / np.maximum(N1, 1), Xc[~h1].sum(0) / np.maximum(N2, 1)
            t3 = np.argpartition(-Rc, 3, axis=0)[:3]; cols = np.arange(NC); wo3 = (Rc.sum(0) - Rc[t3, cols].sum(0)) / np.maximum(N - Ncell[t3, cols].sum(0), 1); dbl = R2c.sum(0) / nz
            el = (N >= 40) & (dz >= 25) & (N1 >= 12) & (N2 >= 12); px_ = np.array([norm_p(t) for t in tx]); CNT['cells'] += NC; CNT['cells_with_trades'] += int((N > 0).sum()); CNT['eligible'] += int(el.sum())
            if el.any():
                xe = Xc[:, el].astype(np.float32); MAXNULL = np.maximum(MAXNULL, ((eps @ xe) / np.maximum(sx[el], 1e-12).astype(np.float32)).max(1))
            D = pd.DataFrame(dict(target=nm, z=z, exit=mode, stop=stop, a=ia, b=ib, n=N.astype(int), days=dz, win=Wc.sum(0).astype(int), mean=mean, sum=Rc.sum(0), mean_first=m1, n_first=N1.astype(int), mean_second=m2, n_second=N2.astype(int),
                                  mean_wo3=wo3, mean_dbl=dbl, x_mean=xm, x_first=x1, x_second=x2, t_x=tx, p_x=px_, t_r=tr, won=np.round(Kc.sum(0)).astype(np.int64), elig=el))
            D = D[D.n > 0]; SG.append(D[D.a == D.b]); PAIRS.append(D[D.a != D.b]); TOP.append(D[D.elig])
            b_all = np.concatenate([bs[k_][None, k] * bn[k_] for k_ in bs]).sum() / sum(bn.values()); allx = np.nan_to_num(XS[:, k])
            FR.append(dict(target=nm, z=z, exit=mode, stop=stop, n=n, days=int(ev.date.nunique()), win=int((r1 > 0).sum()), win_rate=r4((r1 > 0).mean() * 100), mean=r4(r1.mean()), sum=r4(r1.sum()), mean_first=r4(r1[ev.half1.to_numpy()].mean()),
                           mean_second=r4(r1[~ev.half1.to_numpy()].mean()), mean_dbl=r4(R2[:, k].mean()), base_mean=r4(b_all), x_mean=r4(allx.mean()), t_x=r4(pd.Series(allx).groupby(di).sum().sum() / np.sqrt((pd.Series(allx).groupby(di).sum() ** 2).sum())),
                           worst=r4(r1.min()), best=r4(r1.max()), won=int(round(kw.sum()))))
            # 앞 절반에서 고르고 뒤 절반에서 확인
            s1 = np.sqrt((Xc[h1] ** 2).sum(0)); t1 = np.where(s1 > 0, Xc[h1].sum(0) / np.maximum(s1, 1e-12), 0.0); e1 = (N1 >= 20) & ((Ncell[h1] > 0).sum(0) >= 12) & (N2 >= 8)
            if e1.any():
                q = pd.DataFrame(dict(target=nm, z=z, exit=mode, stop=stop, a=ia[e1], b=ib[e1], t_first=t1[e1], x_first=x1[e1], mean_first=m1[e1], n_first=N1[e1].astype(int), x_second=x2[e1], mean_second=m2[e1], n_second=N2[e1].astype(int)))
                OOSALL.append(q[['target', 't_first', 'x_second', 'mean_second']].assign(single=(q.a == q.b).to_numpy())); OOS.append(q.nlargest(150, 't_first'))
            # 달마다: 그때까지 가장 좋은 칸을 다음 달에 씀
            Xm, X2m, Nm, Dm, Rm = MO @ Xc, MO @ (Xc ** 2), MO @ Ncell, MO @ (Ncell > 0), MO @ Rc; cX, cX2, cN, cD = (np.cumsum(v, 0) for v in (Xm, X2m, Nm, Dm))
            for m in range(6, len(mons)):
                okc = (cN[m - 1] >= 30) & (cD[m - 1] >= 15); tp = np.where(okc & (cX2[m - 1] > 0), cX[m - 1] / np.sqrt(np.maximum(cX2[m - 1], 1e-18)), -np.inf); c = int(np.argmax(tp))
                if np.isfinite(tp[c]): WF.append(dict(target=nm, month=mons[m], z=z, exit=mode, stop=stop, a=int(ia[c]), b=int(ib[c]), t_before=r4(tp[c]), n_before=int(cN[m - 1, c]), n=int(Nm[m, c]), sum=r4(Rm[m, c]), x_sum=r4(Xm[m, c])))
        log(nm, f'z={z}', '사건', n, '· 날', ev.date.nunique(), '· 마감 평균', r4(R1[:, 0].mean()), '· 이긴 수', int((R1[:, 0] > 0).sum()))

lev = pd.read_csv(f'{A.out}/x3_levels.csv'); nmv = lambda i: lev.kind[i] + ' | ' + lev.feat[i] + ' = ' + lev.level[i]
ALL = pd.concat(TOP, ignore_index=True); ALL['q_x'] = bh(ALL.p_x.to_numpy()); ALL['fw_p'] = [(1 + int((MAXNULL >= t).sum())) / (A.flips + 1) for t in ALL.t_x]
ALL['pass'] = (ALL['mean'] > 0) & (ALL.x_mean > 0) & (ALL.q_x <= 0.10) & (ALL.mean_first > 0) & (ALL.mean_second > 0) & (ALL.x_first > 0) & (ALL.x_second > 0) & (ALL.mean_wo3 > 0) & (ALL.mean_dbl > 0); ALL['strong'] = ALL['pass'] & (ALL.fw_p <= 0.10)
ALL['robust'] = (ALL['mean'] > 0) & (ALL.x_mean > 0) & (ALL.mean_first > 0) & (ALL.mean_second > 0) & (ALL.x_first > 0) & (ALL.x_second > 0) & (ALL.mean_wo3 > 0) & (ALL.mean_dbl > 0)   # 확률 기준만 뺀 나머지 전부
for D_ in (ALL,): D_['cond_a'] = [nmv(i) for i in D_.a]; D_['cond_b'] = ['' if a_ == b_ else nmv(b_) for a_, b_ in zip(D_.a, D_.b)]; D_['win_rate'] = D_.win / D_.n * 100
num_cols = ['mean', 'sum', 'mean_first', 'mean_second', 'mean_wo3', 'mean_dbl', 'x_mean', 'x_first', 'x_second', 't_x', 't_r', 'win_rate']
SGL = pd.concat(SG, ignore_index=True).merge(ALL[['target', 'z', 'exit', 'stop', 'a', 'b', 'q_x', 'fw_p', 'pass', 'strong', 'robust']], how='left', on=['target', 'z', 'exit', 'stop', 'a', 'b'])
SGL['kind'] = lev.kind[SGL.a].to_numpy(); SGL['feat'] = lev.feat[SGL.a].to_numpy(); SGL['level'] = lev.level[SGL.a].to_numpy(); SGL['win_rate'] = SGL.win / SGL.n * 100
rnd = lambda D_: D_.assign(**{c: D_[c].astype(float).round(4) for c in num_cols if c in D_}, p_x=D_.p_x.astype(float).round(6) if 'p_x' in D_ else None)
rnd(SGL).drop(columns=['b']).to_csv(f'{A.out}/x3_single.csv', index=False, encoding='utf-8-sig')
PR = pd.concat(PAIRS, ignore_index=True); rnd(PR).to_csv(f'{A.out}/x3_pairs_all.csv.gz', index=False, encoding='utf-8-sig', compression='gzip')
A1 = rnd(ALL).assign(q_x=ALL.q_x.round(6), fw_p=ALL.fw_p.round(4)); A1.to_csv(f'{A.out}/x3_eligible.csv.gz', index=False, encoding='utf-8-sig', compression='gzip')
keep = pd.concat([A1[A1['pass']], A1[A1.robust].sort_values('t_x', ascending=False).groupby('target').head(400), A1.sort_values('t_x', ascending=False).groupby('target').head(400), A1.sort_values('t_x').groupby('target').head(100)]).drop_duplicates(['target', 'z', 'exit', 'stop', 'a', 'b'])
keep.sort_values(['target', 't_x'], ascending=[True, False]).to_csv(f'{A.out}/x3_top.csv', index=False, encoding='utf-8-sig')
pd.DataFrame(FR).to_csv(f'{A.out}/x3_frames.csv', index=False, encoding='utf-8-sig'); pd.concat(EVS, ignore_index=True).to_csv(f'{A.out}/x3_events.csv.gz', index=False, encoding='utf-8-sig', compression='gzip')
O1 = pd.concat(OOS, ignore_index=True); OA = pd.concat(OOSALL, ignore_index=True); oos_rows = []
for nm in ('선물', '삼성전자'):
    a_ = OA[OA.target == nm]; t_ = O1[O1.target == nm].sort_values('t_first', ascending=False)
    for lab, sel in (('앞 절반에서 볼 수 있었던 모든 칸', a_), ('앞 절반 상위 1%', a_[a_.t_first >= a_.t_first.quantile(0.99)]), ('앞 절반 상위 100칸', t_.head(100)), ('앞 절반 상위 20칸', t_.head(20)), ('앞 절반 하위 1%', a_[a_.t_first <= a_.t_first.quantile(0.01)])):
        oos_rows.append(dict(target=nm, group=lab, cells=len(sel), t_first_min=r4(sel.t_first.min()), x_second_mean=r4(sel.x_second.mean()), x_second_pos_share=r4((sel.x_second > 0).mean() * 100), mean_second_mean=r4(sel.mean_second.mean()), mean_second_pos_share=r4((sel.mean_second > 0).mean() * 100)))
pd.DataFrame(oos_rows).to_csv(f'{A.out}/x3_oos.csv', index=False, encoding='utf-8-sig')
O1['cond_a'] = [nmv(i) for i in O1.a]; O1['cond_b'] = ['' if a_ == b_ else nmv(b_) for a_, b_ in zip(O1.a, O1.b)]; O1.sort_values(['target', 't_first'], ascending=[True, False]).groupby('target').head(200).round(4).to_csv(f'{A.out}/x3_oos_top.csv', index=False, encoding='utf-8-sig')
W = pd.DataFrame(WF); wf = W.sort_values('t_before', ascending=False).groupby(['target', 'month'], as_index=False).first().sort_values(['target', 'month'])
wf['cond_a'] = [nmv(i) for i in wf.a]; wf['cond_b'] = ['' if a_ == b_ else nmv(b_) for a_, b_ in zip(wf.a, wf.b)]; wf.to_csv(f'{A.out}/x3_walk.csv', index=False, encoding='utf-8-sig')
SUM = dict(made=time.strftime('%Y-%m-%d %H:%M:%S'), last=A.last, fee_pct=FEE, levels=NL, groups=int(GID.max() + 1), cells_per_frame=NC, singles_per_frame=NL, pairs_per_frame=NC - NL, frames=len(FR), flips=A.flips, **CNT,
           passed=int(ALL['pass'].sum()), strong=int(ALL.strong.sum()), robust=int(ALL.robust.sum()), q_min=r4(ALL.q_x.min()), fw_p_min=r4(ALL.fw_p.min()), maxnull_q=[r4(v) for v in np.quantile(MAXNULL, [0.5, 0.9, 0.95])], maxnull=[round(float(v), 3) for v in np.sort(MAXNULL)], t_x_max=r4(ALL.t_x.max()),
           by_target={nm: dict(eligible=int((ALL.target == nm).sum()), passed=int(ALL[ALL.target == nm]['pass'].sum()), robust=int(ALL[ALL.target == nm].robust.sum()), q_min=r4(ALL[ALL.target == nm].q_x.min()), t_x_max=r4(ALL[ALL.target == nm].t_x.max()),
                                 walk=dict(months=int((wf.target == nm).sum()), n=int(wf[wf.target == nm].n.sum()), sum=r4(wf[wf.target == nm]['sum'].sum()), x_sum=r4(wf[wf.target == nm].x_sum.sum()))) for nm in ('선물', '삼성전자')},
           ter={k: [r4(v) for v in t_] for k, t_ in TER.items()}, days={'선물': int((~F.late).sum()), '삼성전자': int((~S.late).sum())}, versions=dict(python=sys.version.split()[0], pandas=pd.__version__, numpy=np.__version__))
json.dump(SUM, open(f'{A.out}/x3_summary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1); log('끝', json.dumps({k: SUM[k] for k in ('levels', 'cells_per_frame', 'frames', 'cells', 'cells_with_trades', 'eligible', 'passed', 'strong', 'robust', 'q_min', 'fw_p_min', 't_x_max')}, ensure_ascii=False))

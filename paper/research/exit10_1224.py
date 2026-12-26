#!/usr/bin/env python3
"""연구소 S-1224 덧붙임 11 — 선물 10:00 규칙(10:00 에 외국인 선물 누적이 순매수면 매수·순매도면 매도, 10:01 시가)으로 들어간 뒤
나오는 방식을 견줌: 종가까지 · 3번 기법(들어간 뒤 고점/저점에서 z% 꺾이면) · 7번 기법(수급이 반대로 가면). 기준은 backlog.json S-1224 pre '덧붙임 11'. 읽기만 한다."""
import argparse, glob, json, os, sys, time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from toplib_1224 import Tgt, read_bars, hm  # noqa: E402
from sellxlib_1224 import MODES, NM, prep, sim10  # noqa: E402

ap = argparse.ArgumentParser()
for a_ in ('rbars', 'flow', 'rules', 'last', 'out'): ap.add_argument('--' + a_, required=True)
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
FEE = json.load(open(A.rules, encoding='utf-8'))['cost']['fut']['fee_pct']; TK, MULT = 0.05, 250000
F = Tgt('선물', read_bars(f'{A.rbars}/bars/fut/*.csv.gz', None, A.last), 525, 934, 945, lambda p: TK); prep(F)
AX = F.ax; NX = len(AX); ix = lambda m: int(m - F.m0); r4 = lambda x: None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), 4)


def secs(ts):
    t = ts.astype(str).str.split(' ').str[-1].str.split(':', expand=True).astype(float); return (t[0] * 3600 + t[1] * 60 + (t[2] if 2 in t else 0)).to_numpy().astype(int)


def asof(sec, val, stale=120):
    """분 축마다 그 분이 끝날 때까지의 마지막 값. 그 분 시작보다 stale 초 넘게 오래된 값은 빈칸"""
    sec = np.asarray(sec); val = np.asarray(val, float); ok = ~np.isnan(val); sec, val = sec[ok], val[ok]; out = np.full(NX, np.nan)
    if not len(sec): return out
    o = np.argsort(sec, kind='stable'); sec, val = sec[o], val[o]; cut = (AX + 1) * 60; i = np.searchsorted(sec, cut, 'left') - 1; g = (i >= 0) & (sec[np.clip(i, 0, None)] >= cut - 60 - stale); out[g] = val[i[g]]; return out


num = lambda z, c: pd.to_numeric(z[c], errors='coerce').to_numpy(float) if c in z else np.full(len(z), np.nan)
M = {}
for f in sorted(glob.glob(f'{A.flow}/flow/20??-??/????-??-??.csv')):
    d = os.path.basename(f)[:10]
    if d > A.last or d not in F.di: continue
    z = pd.read_csv(f); z = z[pd.to_numeric(z.get('f_frgn_shnu_vol'), errors='coerce').fillna(0) > 0]
    if not len(z): continue
    R = {'선물 외국인': asof(secs(z.ts), num(z, 'f_frgn_ntby_qty'))}; b = f[:-4]
    if os.path.exists(b + '_tick.csv'):
        k = pd.read_csv(b + '_tick.csv').sort_values('ts'); R['체결 매수−매도'] = asof(secs(k.ts), np.cumsum(np.nan_to_num(num(k, 'buy')) - np.nan_to_num(num(k, 'sell'))))
    if os.path.exists(b + '_money.csv'):
        k = pd.read_csv(b + '_money.csv'); R['현물 외국인'] = asof(secs(k.ts), num(k, 'kospi_외국인'), 180)
    if os.path.exists(b + '_prog.csv'):
        k = pd.read_csv(b + '_prog.csv'); R['프로그램 비차익'] = asof(secs(k.ts), num(k, 'nabt_smtn_ntby_tr_pbmn') / 100, 180)
    M[d] = R
DS = sorted(M); T0 = ix(600)                                                   # 10:00 분의 칸. 신호 값 = 09:59 이 끝날 때(10:00:00)의 누적, 들어가기 = 10:01 시가
UNIT = {'선물 외국인': '계약', '체결 매수−매도': '계약', '현물 외국인': '억원', '프로그램 비차익': '억원'}
METH = [('종가까지', '기준', None)]
METH += [(f'들어간 뒤 고점(매도한 날은 저점)에서 {z}% 꺾이면', '3번', ('zz', z / 100)) for z in (0.5, 0.7, 1.0, 1.5, 2.0)]
METH += [(f'그날 흐름으로 본 중간 고점(매도한 날은 저점)이 {z}% 꺾여 확정되면', '3번(그날 전체 기준)', ('zzday', z / 100)) for z in (0.5, 1.0)]
METH += [(f'외국인 선물 누적이 들어간 뒤 최고(최저)에서 {n:,}계약 반대로 가면', '7번', ('off', '선물 외국인', n)) for n in (300, 500, 700, 1000)]
METH += [('외국인 선물 누적의 부호가 뒤집히면', '7번', ('flip', '선물 외국인', 0))]
METH += [(f'외국인 선물 누적이 그날 최고(매도한 날은 최저)에서 {n:,}계약 반대로 가 있으면', '7번(그날 최고 기준)', ('offday', '선물 외국인', n)) for n in (300, 500, 1000)]
METH += [('현물 외국인 누적이 그날 최저에서 300억원 늘어 있으면(매도한 날은 최고에서 줄어 있으면)', '7번(덧붙임 10 에서 가장 좋았던 칸 — 같은 날들에서 고른 참고)', ('riseday', '현물 외국인', 300))]
METH += [(f'{m} 누적이 들어간 뒤 최고(최저)에서 {n:,}{UNIT[m]} 반대로 가면', '7번(다른 수급)', ('off', m, n)) for m, ns in (('체결 매수−매도', (500, 1000)), ('현물 외국인', (500, 1000)), ('프로그램 비차익', (500, 1000))) for n in ns]
METH += [('1% 꺾임 또는 외국인 선물 500계약 반대, 먼저 오는 쪽', '3번+7번', ('both', 0.01, '선물 외국인', 500))]


def flow_sig(v, s, kind, n):
    """들어간 뒤 수급으로 나오라는 신호가 처음 나온 분의 칸(그 분이 끝날 때 앎). 없으면 None"""
    ref = v[T0 - 1]; fin = np.isfinite(v); rmx = np.maximum.accumulate(np.where(fin, v, -np.inf)); rmn = np.minimum.accumulate(np.where(fin, v, np.inf))
    for j in range(T0, ix(F.m1) + 1):
        x = v[j]
        if not np.isfinite(x): continue
        if kind == 'flip':
            if s * x < 0: return j
        elif kind == 'offday':                                                 # 덧붙임 9·10 의 정의: 그날 처음부터 센 최고(최저)에서 n 만큼 반대로 가 있는 상태
            if (rmx[j] - x if s > 0 else x - rmn[j]) >= n: return j
        elif kind == 'riseday':                                                # 거꾸로 읽는 신호: 그날 최저에서 n 늘어 있으면 매도(매도한 날은 최고에서 n 줄어 있으면 환매)
            if (x - rmn[j] if s > 0 else rmx[j] - x) >= n: return j
        else:
            ref = max(ref, x) if s > 0 else min(ref, x)
            if s * (ref - x) >= n: return j
    return None


def zz_conf(i, J, s, z):
    """들어간 뒤 고점(매수) 또는 저점(매도)에서 z 만큼 반대로 가 확정된 봉. 없으면 None"""
    H, L = F.H[i], F.L[i]; ext = H[J[0]] if s > 0 else L[J[0]]
    for j in J[1:]:
        if (s > 0 and L[j] <= ext * (1 - z)) or (s < 0 and H[j] >= ext * (1 + z)): return int(j)
        ext = max(ext, H[j]) if s > 0 else min(ext, L[j])
    return None


def zzday_conf(i, je, s, z):
    """3번의 원래 정의: 그날 처음부터 그린 지그재그에서 들어간 뒤 처음 확정되는 중간 고점(매수) 또는 중간 저점(매도)의 확정 봉"""
    for p_ in F.zigzag(i, z):
        if p_['kind'] == ('H' if s > 0 else 'L') and p_['jc'] >= je: return int(p_['jc'])
    return None


rows, chk = [], []
for d in DS:
    i = F.di[d]; v0 = M[d]['선물 외국인'][T0 - 1]
    if not np.isfinite(v0) or v0 == 0: continue
    s = 1 if v0 > 0 else -1; O = F.O[i]; J = F.idx(i); J = J[J > T0]
    if not len(J) or F.t(J[0]) > F.m1: continue
    je = int(J[0]); bp = O[je] + s * TK; cl = F.close[i]; fin = np.flatnonzero(np.isfinite(M[d]['선물 외국인'])); data_end = hm(AX[fin[-1]] + 1)

    def out(x_raw, jx, why):
        sp = x_raw - s * TK; return dict(exit_t=hm(F.t(jx)), exit_px=float(x_raw), exit_fill=round(sp, 2), why=why, hold_min=int(F.t(jx) - F.t(je)), net=(s * (sp / bp - 1) - 2 * FEE / 100) * 100, pnl_won=int(round(s * (sp - bp) * MULT - (bp + sp) * MULT * FEE / 100)))

    def at_bar_after(j, why):                                                  # 칸 j 다음에 오는 첫 봉의 시가에 나옴. 없으면 종가
        K = J[J > j]
        return out(O[K[0]], int(K[0]), why) if len(K) else out(cl, int(F.last[i]), '마감')

    for name, grp, spec in METH:
        if spec is None: r = out(cl, int(F.last[i]), '마감')
        else:
            cands = []
            if spec[0] in ('zz', 'both'):
                c = zz_conf(i, J, s, spec[1])
                if c is not None: cands.append((c, '꺾임 확정'))
            if spec[0] == 'zzday':
                c = zzday_conf(i, je, s, spec[1])
                if c is not None: cands.append((c, '꺾임 확정'))
            if spec[0] in ('off', 'flip', 'both', 'offday', 'riseday'):
                m_, n_ = (spec[1], spec[2]) if spec[0] != 'both' else (spec[2], spec[3]); v = M[d].get(m_)
                if v is not None and np.isfinite(v[T0 - 1]):
                    g = flow_sig(v, s, spec[0] if spec[0] != 'both' else 'off', n_)
                    if g is not None: cands.append((g + 1, '수급 신호'))                      # 수급 값은 그 분이 끝나야 알므로 한 봉 늦춤
                elif spec[0] != 'both': cands.append((None, '기록 없음'))
            real = [c for c in cands if c[0] is not None]
            if real: c = min(real, key=lambda t: t[0]); r = at_bar_after(c[0], c[1])
            else: r = out(cl, int(F.last[i]), '기록 없음 → 마감' if cands else '마감')
        rows.append(dict(date=d, side='매수' if s > 0 else '매도', frgn_1000=float(v0), entry_t=hm(F.t(je)), entry_px=float(O[je]), entry_fill=round(bp, 2), group=grp, method=name, flow_until=data_end, **r))
    if s < 0:                                                                  # 매도한 날: 덧붙임 10 의 계산(sim10)과 맞는지 — 종가, 1% 다음 저점 확인
        q = sim10(F, i, T0, np.inf, 0.01, FEE); mine = {r_['method']: r_['net'] for r_ in rows if r_['date'] == d}
        chk.append((d, abs(q[1][0] - mine['종가까지']), abs(q[1][4] - mine['들어간 뒤 고점(매도한 날은 저점)에서 1.0% 꺾이면'])))
T = pd.DataFrame(rows); T['net'] = T.net.round(4); base = T[T.method == '종가까지'].set_index('date').net; T['vs_close'] = (T.net - T.date.map(base)).round(4)
T.to_csv(f'{A.out}/exit10_trades.csv', index=False, encoding='utf-8-sig')
FULL = set(T[(T.method == '종가까지') & (T.flow_until >= '15:30')].date)               # 선물 외국인 기록이 15:30 뒤까지 있는 날
BASIS = [('앞서 본 16번(11-27~12-23)', lambda d: d <= '2026-12-23'), ('12-24 까지 17번', lambda d: True), ('달력으로 최근 16거래일(12-03~12-24)', lambda d: d >= '2026-12-03'), ('앞서 본 16번 중 수급 기록이 마감까지 있는 날만', lambda d: d <= '2026-12-23' and d in FULL)]
S = []
for bn, bf in BASIS:
    tb = T[T.date.map(bf)]
    for sd in ('전체', '매수', '매도'):
        ts = tb if sd == '전체' else tb[tb.side == sd]
        for name, grp, _ in METH:
            g = ts[ts.method == name]; n = len(g)
            if not n: continue
            cb = ts[ts.method == '종가까지']; top = cb.loc[cb.net.idxmax(), 'date']
            S.append(dict(basis=bn, side=sd, group=grp, method=name, n=n, win=int((g.net > 0).sum()), sum_pct=r4(g.net.sum()), mean_pct=r4(g.net.mean()), won_100=int(round(g.net.sum() * 10000)), pnl_won=int(g.pnl_won.sum()), worst=r4(g.net.min()), best=r4(g.net.max()),
                          sum_wo_best=r4(g.net.sum() - g.net.max()), close_best_day=top, sum_wo_close_best=r4(g[g.date != top].net.sum()), by_signal=int((~g.why.str.contains('마감')).sum()), hold_min_median=float(g.hold_min.median()), vs_close_sum=r4(g.vs_close.sum()), better=int((g.vs_close > 1e-9).sum()), worse=int((g.vs_close < -1e-9).sum()), same=int((g.vs_close.abs() <= 1e-9).sum())))
SM = pd.DataFrame(S); SM.to_csv(f'{A.out}/exit10_summary.csv', index=False, encoding='utf-8-sig')
k = SM[(SM.basis == BASIS[0][0]) & (SM.side == '전체')].set_index('method')
J_ = dict(made=time.strftime('%Y-%m-%d %H:%M:%S'), last=A.last, fee_pct=FEE, days=sorted(T.date.unique().tolist()), n_days=int(T.date.nunique()), methods=len(METH), check_vs_sim10=dict(days=len(chk), max_diff=r4(max([max(a, b) for _, a, b in chk]) if chk else 0)),
          close=dict(n=int(k.loc['종가까지'].n), win=int(k.loc['종가까지'].win), sum_pct=float(k.loc['종가까지'].sum_pct), pnl_won=int(k.loc['종가까지'].pnl_won)), best_method=str(k.sum_pct.idxmax()), best_sum=float(k.sum_pct.max()),
          versions=dict(python=sys.version.split()[0], pandas=pd.__version__, numpy=np.__version__))
json.dump(J_, open(f'{A.out}/exit10_summary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(J_, ensure_ascii=False)); print(k[['n', 'win', 'sum_pct', 'pnl_won', 'by_signal', 'sum_wo_close_best', 'vs_close_sum', 'better', 'worse']].to_string())

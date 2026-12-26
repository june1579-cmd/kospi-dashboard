#!/usr/bin/env python3
"""연구소 S-1224 덧붙임 9 (최근 실제 수급 층) — 그날 최고점·중간 고점 앞뒤의 투자자별·체결·미결제·현물·프로그램·옵션·호가 변화, 꺾임 사건 때의 수급별 결과, 수급 매도 규칙(탐색).
기준은 paper/research/backlog.json S-1224 의 pre '덧붙임 9' ⑥⑦. 읽기만 한다. 날이 적어 판정 없이 횟수와 확률만 적는다.
  python paper/research/topflow_1224.py --rbars _rbars --vp _vp --flow _flow --main _main --rules _main/paper/rules.json --last 2026-12-24 --out out
"""
import argparse, glob, json, math, os, sys
import numpy as np
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from toplib_1224 import hm, load, fisher, bh, binom2, cdiff, slots

ap = argparse.ArgumentParser()
for a_ in ('rbars', 'vp', 'flow', 'main', 'rules', 'last', 'out'): ap.add_argument('--' + a_, required=True)
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
F, S = load(A.rbars, A.vp, A.main, A.last); FEE = json.load(open(A.rules, encoding='utf-8'))['cost']['fut']['fee_pct']
AX = F.ax; NM = len(AX); r3 = lambda x: None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), 3)
sv = lambda rows, name: pd.DataFrame(rows).to_csv(f'{A.out}/topflow_{name}.csv', index=False)


def secs(ts):
    t = ts.astype(str).str.split(' ').str[-1].str.split(':', expand=True).astype(float); return (t[0] * 3600 + t[1] * 60 + (t[2] if 2 in t else 0)).to_numpy().astype(int)


def asof(sec, val, stale=120):
    """분 축마다 그 분이 끝날 때까지의 마지막 값. 너무 오래된 값(그 분 시작보다 stale 초 넘게 앞)은 빈칸"""
    sec = np.asarray(sec); val = np.asarray(val, float); ok = ~np.isnan(val); sec, val = sec[ok], val[ok]; out = np.full(NM, np.nan)
    if not len(sec): return out
    o = np.argsort(sec, kind='stable'); sec, val = sec[o], val[o]; cut = (AX + 1) * 60; i = np.searchsorted(sec, cut, 'left') - 1; g = (i >= 0) & (sec[np.clip(i, 0, None)] >= cut - 60 - stale); out[g] = val[i[g]]; return out


num = lambda z, c: pd.to_numeric(z[c], errors='coerce').to_numpy(float) if c in z else np.full(len(z), np.nan)
INV = {'선물 외국인': 'f_frgn_ntby_qty', '선물 개인': 'f_prsn_ntby_qty', '선물 기관': 'f_orgn_ntby_qty', '선물 금융투자': 'f_scrt_ntby_qty', '선물 투신': 'f_ivtr_ntby_qty', '선물 연기금': 'f_fund_ntby_qty'}
UNIT = {**{k: '계약' for k in INV}, '체결 매수−매도': '계약', '미결제약정': '계약', '현물 외국인': '억원', '현물 개인': '억원', '현물 기관': '억원', '프로그램 전체': '억원', '프로그램 차익': '억원', '프로그램 비차익': '억원', '옵션 콜−풋 거래량': '계약', '옵션 등가격 변동성': '%p', '선물 1호가 매수 잔량 비중': '비중'}
LEVEL = {'선물 1호가 매수 잔량 비중'}
M = {}                                                                         # 날짜 → 이름 → 분 축 값(누적 또는 수준)
for f in sorted(glob.glob(f'{A.flow}/flow/20??-??/????-??-??.csv')):
    d = os.path.basename(f)[:10]
    if d > A.last or d not in F.di: continue
    z = pd.read_csv(f); z = z[pd.to_numeric(z.get('f_frgn_shnu_vol'), errors='coerce').fillna(0) > 0]
    if not len(z): continue
    sc = secs(z.ts); R = {k: asof(sc, num(z, c)) for k, c in INV.items()}; b = f[:-4]; i = F.di[d]; CF = pd.Series(F.C[i]).ffill().to_numpy()
    if os.path.exists(b + '_tick.csv'):
        k = pd.read_csv(b + '_tick.csv').sort_values('ts'); R['체결 매수−매도'] = asof(secs(k.ts), np.cumsum(np.nan_to_num(num(k, 'buy')) - np.nan_to_num(num(k, 'sell'))))
    if os.path.exists(b + '_x.csv'):
        k = pd.read_csv(b + '_x.csv'); v = num(k, 'fut_oi').copy(); v[v <= 0] = np.nan; R['미결제약정'] = asof(secs(k.ts), v)
    if os.path.exists(b + '_money.csv'):
        k = pd.read_csv(b + '_money.csv'); sk = secs(k.ts)
        for nm, c in (('현물 외국인', 'kospi_외국인'), ('현물 개인', 'kospi_개인'), ('현물 기관', 'kospi_기관 합계')): R[nm] = asof(sk, num(k, c), 180)
    if os.path.exists(b + '_prog.csv'):
        k = pd.read_csv(b + '_prog.csv'); sk = secs(k.ts)
        for nm, c in (('프로그램 전체', 'whol_smtn_ntby_tr_pbmn'), ('프로그램 차익', 'arbt_smtn_ntby_tr_pbmn'), ('프로그램 비차익', 'nabt_smtn_ntby_tr_pbmn')): R[nm] = asof(sk, num(k, c) / 100, 180)
    if os.path.exists(b + '_opt.csv'):
        k = pd.read_csv(b + '_opt.csv', dtype={'code': str}); k['sec'] = secs(k.ts); k = k.sort_values(['code', 'sec']); k['dv'] = k.groupby('code').vol.diff().clip(lower=0).fillna(0)   # 처음 보인 값은 0 으로(행사가 목록이 바뀔 때의 튐 방지)
        k['sg'] = np.where(k.cp == 'C', 1.0, -1.0); k = k.sort_values('sec'); R['옵션 콜−풋 거래량'] = asof(k.sec.to_numpy(), np.cumsum((k.dv * k.sg).to_numpy()), 180)
        om = k[k.kind == 'om'].copy(); om['b'] = om.sec // 60; iv = om.pivot_table(index='b', columns=['K', 'cp'], values='iv', aggfunc='last').reindex(AX).ffill(limit=3); out = np.full(NM, np.nan)
        if iv.shape[1]:
            Ks = np.array(sorted({c[0] for c in iv.columns}))
            for j in range(NM):
                if np.isnan(CF[j]): continue
                for K in Ks[np.argsort(np.abs(Ks - CF[j]))[:3]]:
                    c_, p_ = iv.get((K, 'C')), iv.get((K, 'P'))
                    if c_ is not None and p_ is not None and not np.isnan(c_.iloc[j]) and not np.isnan(p_.iloc[j]): out[j] = (c_.iloc[j] + p_.iloc[j]) / 2; break
        R['옵션 등가격 변동성'] = out
    if os.path.exists(b + '_spread.csv'):
        k = pd.read_csv(b + '_spread.csv', dtype={'code': str}); k = k[k.kind == 'fut']
        if len(k): bq, aq = num(k, 'bid_q'), num(k, 'ask_q'); R['선물 1호가 매수 잔량 비중'] = asof(secs(k.ts), np.where(bq + aq > 0, bq / (bq + aq), np.nan), 180)
    M[d] = R
DS = sorted(M); NAMES = list(UNIT); print('수급 기록이 있는 날', len(DS), DS[0], DS[-1])
COV = [dict(measure=n, unit=UNIT[n], days=sum(1 for d in DS if n in M[d] and np.isfinite(M[d][n]).sum() > 60), first=next((d for d in DS if n in M[d] and np.isfinite(M[d][n]).sum() > 60), None), full_days=sum(1 for d in DS if n in M[d] and np.isfinite(M[d][n][15:405]).mean() > 0.9)) for n in NAMES]
sv(COV, 'coverage')
CFd = {d: pd.Series(F.C[F.di[d]]).ffill().to_numpy() for d in DS}
toF = lambda g, j: g.t(j) - F.m0                                               # 다른 대상의 분 칸 → 선물 분 축


def delta(d, n, a, b):
    """분 축 a 끝 → b 끝 사이의 변화(누적 값) 또는 그 사이 평균(수준 값)"""
    v = M[d].get(n)
    if v is None or a < 0 or b >= NM or b <= a: return np.nan
    if n in LEVEL:
        s = v[a + 1:b + 1]; return float(np.nanmean(s)) if np.isfinite(s).any() else np.nan
    return float(v[b] - v[a]) if np.isfinite(v[a]) and np.isfinite(v[b]) else np.nan


# ── 가. 고점·저점 목록(최근 날) ────────────────────────────────────────────────
EVT = []
for nm, g in (('선물', F), ('삼성전자', S)):
    for d in DS:
        if d not in g.di: continue
        i = g.di[d]; jh, ph = g.dayhigh(i)
        if g.t(jh) <= g.m1: EVT.append(dict(target=nm, kind='그날 최고점', date=d, j=toF(g, jh), t=hm(g.t(jh)), price=ph))
        for p in g.zigzag(i):
            EVT.append(dict(target=nm, kind='중간 고점(1%)' if p['kind'] == 'H' else '중간 저점(1%)', date=d, j=toF(g, p['j']), t=hm(g.t(p['j'])), price=p['p'], drop_pct=r3((p['next_p'] / p['p'] - 1) * 100)))
EV = pd.DataFrame(EVT)

# ── 나. 고점 앞뒤 창의 변화 — 같은 시각 다른 날과 견줌 ───────────────────────────
WIN = [('30~10분 앞', -30, -10), ('10분 앞~고점', -10, 0), ('고점~10분 뒤', 0, 10), ('10~30분 뒤', 10, 30)]; WR, WD = [], []
for (nm, kind), e in EV.groupby(['target', 'kind']):
    for n in NAMES:
        for wn, a, b in WIN:
            vals, above, cmp_, abm, cmpm, basepos = [], 0, 0, 0, 0, []
            for r in e.itertuples():
                v = delta(r.date, n, r.j + a, r.j + b)
                if np.isnan(v): continue
                oth = [(delta(d2, n, r.j + a, r.j + b), CFd[d2][r.j + b] - CFd[d2][r.j + a] if 0 <= r.j + a and r.j + b < NM else np.nan) for d2 in DS if d2 != r.date]; oth = [(x, y) for x, y in oth if not np.isnan(x)]
                pz = CFd[r.date][r.j + b] - CFd[r.date][r.j + a]; vals.append(v); WD.append(dict(target=nm, kind=kind, date=r.date, t=r.t, measure=n, window=wn, value=r3(v), others=len(oth), others_median=r3(np.median([x for x, _ in oth])) if oth else None, fut_move=r3(pz)))
                if len(oth) >= 5:
                    med = np.median([x for x, _ in oth]); cmp_ += v != med; above += v > med; basepos.append(np.mean([x > (0.5 if n in LEVEL else 0) for x, _ in oth]))
                om_ = [x for x, y in oth if not np.isnan(y) and np.sign(y) == np.sign(pz) and pz != 0]
                if len(om_) >= 3: med = np.median(om_); cmpm += v != med; abm += v > med
            if not vals: continue
            v = np.array(vals); z0 = 0.5 if n in LEVEL else 0
            WR.append(dict(target=nm, kind=kind, measure=n, unit=UNIT[n], window=wn, n=len(v), pos=int((v > z0).sum()), pos_share=r3((v > z0).mean()), base_pos_share=r3(np.mean(basepos)) if basepos else None, mean=r3(v.mean()), median=r3(np.median(v)),
                           above=int(above), compared=int(cmp_), above_share=r3(above / cmp_) if cmp_ else None, p=binom2(int(above), int(cmp_)) if cmp_ else None, above_matched=int(abm), compared_matched=int(cmpm), above_matched_share=r3(abm / cmpm) if cmpm else None, p_matched=binom2(int(abm), int(cmpm)) if cmpm else None))
WRD = pd.DataFrame(WR); WRD['q'] = np.nan
for key, g_ in WRD.groupby(['target', 'kind']): WRD.loc[g_.index, 'q'] = bh(g_.p.to_numpy(float))
WRD.to_csv(f'{A.out}/topflow_windows.csv', index=False); sv(WD, 'window_days')

# ── 다. 누적 순매수의 그날 최고(최저) 시각과 가격 최고 시각 ───────────────────────
LL = []
for nm, g in (('선물', F), ('삼성전자', S)):
    for d in DS:
        if d not in g.di: continue
        i = g.di[d]; jh, _ = g.dayhigh(i); jF = toF(g, jh)
        if g.t(jh) > g.m1: continue
        for n, mode in (('선물 외국인', 'max'), ('선물 기관', 'min'), ('선물 개인', 'min'), ('체결 매수−매도', 'max'), ('미결제약정', 'max'), ('현물 외국인', 'max'), ('프로그램 전체', 'max')):
            v = M[d].get(n)
            if v is None or np.isfinite(v[15:405]).mean() < 0.9: continue        # 09:00~15:30 를 거의 다 덮는 날만
            jp = int(np.nanargmax(v) if mode == 'max' else np.nanargmin(v)); LL.append(dict(target=nm, date=d, measure=n, which='그날 최고' if mode == 'max' else '그날 최저', t_price_high=hm(AX[jF]), t_flow=hm(AX[jp]), lead_min=int(jF - jp)))
LLD = pd.DataFrame(LL); LS = []
for (nm, n, w), x in LLD.groupby(['target', 'measure', 'which']):
    LS.append(dict(target=nm, measure=n, which=w, days=len(x), flow_first_10=int((x.lead_min >= 10).sum()), within_10=int((x.lead_min.abs() < 10).sum()), price_first_10=int((x.lead_min <= -10).sum()), median_lead_min=float(x.lead_min.median())))
LLD.to_csv(f'{A.out}/topflow_leadlag_days.csv', index=False); sv(LS, 'leadlag')

# ── 라. 꺾임 사건(선물) 때의 수급별 결과 ─────────────────────────────────────────
PE = []
for d in DS:
    i = F.di[d]
    for dd in (0.003, 0.005, 0.01):
        for e in F.events(i, dd):
            h, t = e['h'], e['t']; af = F.after(i, t, e['H'], dd); s0 = F.short(i, t, FEE); s1 = F.short(i, t, FEE, Hstop=e['H'])
            x = dict(date=d, d=round(dd * 100, 1), k=e['k'], h=hm(F.t(h)), t=hm(F.t(t)), H=e['H'], lag=t - h, final=af['final'], more=af['more'], net=r3(s0['net']) if s0 else None, net_stop=r3(s1['net']) if s1 else None, e_t=t)
            for n in NAMES:
                x[f'{n} 꺾이는 동안'] = delta(d, n, h, t); x[f'{n} 고점 앞 30분'] = delta(d, n, h - 30, h)
            v = M[d]['선물 외국인']; x['외국인 누적'] = float(v[t]) if np.isfinite(v[t]) else np.nan; x['외국인 누적 그날 최고에서 준 폭'] = float(np.nanmax(v[:t + 1]) - v[t]) if np.isfinite(v[t]) and np.isfinite(v[:t + 1]).any() else np.nan
            PE.append(x)
P = pd.DataFrame(PE); P.drop(columns=['e_t']).to_csv(f'{A.out}/topflow_events.csv', index=False)
CD = [('꺾이는 동안 외국인 순매도', '선물 외국인 꺾이는 동안', -1), ('꺾이는 동안 개인 순매수', '선물 개인 꺾이는 동안', 1), ('꺾이는 동안 기관 순매도', '선물 기관 꺾이는 동안', -1), ('꺾이는 동안 금융투자 순매도', '선물 금융투자 꺾이는 동안', -1), ('꺾이는 동안 체결 매도 우세', '체결 매수−매도 꺾이는 동안', -1),
      ('꺾이는 동안 미결제 늘어남', '미결제약정 꺾이는 동안', 1), ('꺾이는 동안 현물 외국인 순매도', '현물 외국인 꺾이는 동안', -1), ('꺾이는 동안 프로그램 순매도', '프로그램 전체 꺾이는 동안', -1), ('꺾이는 동안 옵션 풋 거래 우세', '옵션 콜−풋 거래량 꺾이는 동안', -1), ('꺾이는 동안 변동성 오름', '옵션 등가격 변동성 꺾이는 동안', 1),
      ('고점 앞 30분 외국인 순매도', '선물 외국인 고점 앞 30분', -1), ('고점 앞 30분 개인 순매수', '선물 개인 고점 앞 30분', 1), ('고점 앞 30분 기관 순매도', '선물 기관 고점 앞 30분', -1), ('고점 앞 30분 체결 매도 우세', '체결 매수−매도 고점 앞 30분', -1), ('고점 앞 30분 미결제 줄어듦', '미결제약정 고점 앞 30분', -1),
      ('고점 앞 30분 현물 외국인 순매도', '현물 외국인 고점 앞 30분', -1), ('고점 앞 30분 프로그램 순매도', '프로그램 전체 고점 앞 30분', -1), ('고점 앞 30분 옵션 풋 거래 우세', '옵션 콜−풋 거래량 고점 앞 30분', -1)]
PF = []
for dd in (0.3, 0.5, 1.0):
    e = P[P.d == dd].reset_index(drop=True); rows = []
    cs = [(lab, (np.sign(e[col]) == sg).where(e[col].notna() & (e[col] != 0))) for lab, col, sg in CD] + [('그때 외국인 누적이 순매도(−)', (e['외국인 누적'] < 0).where(e['외국인 누적'].notna())), ('외국인 누적이 그날 최고에서 500계약 넘게 줄어 있음', (e['외국인 누적 그날 최고에서 준 폭'] >= 500).where(e['외국인 누적 그날 최고에서 준 폭'].notna()))]
    for lab, m in cs:
        m = pd.Series(m).astype('boolean'); ok = m.notna().to_numpy(); c1 = ((m == True) & m.notna()).to_numpy(bool); c0 = ((m == False) & m.notna()).to_numpy(bool)
        if c1.sum() == 0 or c0.sum() == 0: continue
        r = dict(d=dd, cond=lab, n_cond=int(c1.sum()), n_not=int(c0.sum()), days=int(e.date[ok].nunique()))
        for oc, on in (('final', '그날 최고점으로 남음'), ('more', '0.5% 더 내림')):
            y = e[oc].to_numpy(bool); a, b = int((c1 & y).sum()), int((c1 & ~y).sum()); c_, d_ = int((c0 & y).sum()), int((c0 & ~y).sum()); _, pc = cdiff(y[ok].astype(float), c1[ok], e.date.to_numpy()[ok])
            r.update({f'{on} 조건': a, f'{on} 조건 비율': r3(a / (a + b)), f'{on} 아님': c_, f'{on} 아님 비율': r3(c_ / (c_ + d_)), f'{on} 확률': pc})
        okn = ok & e.net.notna().to_numpy(); dm, ps = cdiff(e.net.to_numpy(float)[okn], c1[okn], e.date.to_numpy()[okn])
        r.update(short_mean_cond=r3(e.net[c1].mean()), short_mean_not=r3(e.net[c0].mean()), short_win_cond=r3((e.net[c1].dropna() > 0).mean()), short_win_not=r3((e.net[c0].dropna() > 0).mean()), short_p=ps); rows.append(r)
    for r, q1, q2 in zip(rows, bh([r['그날 최고점으로 남음 확률'] for r in rows]), bh([r['short_p'] for r in rows])): r['그날 최고점으로 남음 q'] = float(q1) if not np.isnan(q1) else None; r['short_q'] = float(q2) if not np.isnan(q2) else None
    PF += rows
sv(PF, 'event_conds')

# ── 마. 외국인 누적 순매수 부호별 '그 시각 → 마감' (15분마다) ───────────────────────
SS = []
for nm, g in (('선물', F), ('삼성전자', S)):
    for t in range(555, 916, 15):
        rows = []
        for d in DS:
            if d not in g.di or g.late[g.di[d]]: continue
            i = g.di[d]; jf = t - F.m0 - 1; v = M[d]['선물 외국인'][jf]; cf = pd.Series(g.C[i]).ffill().to_numpy(); jg = t - g.m0 - 1
            if not np.isfinite(v) or v == 0 or jg < g.first[i] or np.isnan(cf[jg]): continue
            rows.append((np.sign(v), (g.close[i] / cf[jg] - 1) * 100))
        if not rows: continue
        a = np.array(rows); ng_ = a[a[:, 0] < 0]; ps_ = a[a[:, 0] > 0]
        SS.append(dict(target=nm, t=hm(t), days=len(a), sell_days=len(ng_), sell_then_down=int((ng_[:, 1] < 0).sum()), sell_mean_ret=r3(ng_[:, 1].mean()) if len(ng_) else None, buy_days=len(ps_), buy_then_up=int((ps_[:, 1] > 0).sum()), buy_mean_ret=r3(ps_[:, 1].mean()) if len(ps_) else None,
                       hit=int((ng_[:, 1] < 0).sum() + (ps_[:, 1] > 0).sum()), all_down=int((a[:, 1] < 0).sum())))
sv(SS, 'sellside')

# ── 바. 수급 매도 규칙(탐색) ────────────────────────────────────────────────────
RT = []


def add(rule, d, j, note=''):
    """j 분이 끝났을 때 아는 값으로 정하고, 그다음 다음 1분봉 시가에 들어감(값이 그 분 끝에야 모이므로 한 봉 늦춤)"""
    i = F.di[d]; s = F.short(i, j + 1, FEE)
    if s: RT.append(dict(rule=rule, date=d, signal_t=hm(F.t(j)), entry_t=hm(F.t(s['je'])), entry=s['entry'], exit_t=hm(F.t(s['jx'])), exit=s['exit'], net=r3(s['net']), mfe=r3(s['mfe']), mae=r3(s['mae']), pnl_won=int(round((s['entry'] - s['exit']) * 250000 - (s['entry'] + s['exit']) * 250000 * FEE / 100)), note=note))


e5 = P[P.d == 0.5]
for d, x in e5.groupby('date'):
    x = x.sort_values('e_t'); add('꺾임 0.5% (그날 첫 번째, 견주기)', d, int(x.e_t.iloc[0]))
    y = x[x['선물 외국인 꺾이는 동안'] < 0]
    if len(y): add('꺾임 0.5% + 꺾이는 동안 외국인 순매도(그날 첫 번째)', d, int(y.e_t.iloc[0]), f"외국인 {y['선물 외국인 꺾이는 동안'].iloc[0]:+.0f}계약")
    y = x[x['선물 외국인 꺾이는 동안'] > 0]
    if len(y): add('꺾임 0.5% + 꺾이는 동안 외국인 순매수(그날 첫 번째, 견주기)', d, int(y.e_t.iloc[0]), f"외국인 {y['선물 외국인 꺾이는 동안'].iloc[0]:+.0f}계약")
for d in DS:
    v = M[d]['선물 외국인']; i = F.di[d]
    if F.late[i]: continue
    for N in (300, 500, 1000):
        run = -np.inf
        for j in range(15, 405):
            if not np.isfinite(v[j]): continue
            run = max(run, v[j])
            if run - v[j] >= N: add(f'외국인 누적이 그날 최고에서 {N:,}계약 줄어든 첫 시각(09:00 뒤)', d, j, f'최고 {run:+.0f} → {v[j]:+.0f}'); break
    j = 600 - F.m0 - 1
    if np.isfinite(v[j]) and v[j] < 0: add('10:00 외국인 누적 순매도', d, j, f'{v[j]:+.0f}계약')
    if np.isfinite(v[j]) and v[j] > 0: add('10:00 외국인 누적 순매수인데 매도(견주기)', d, j, f'{v[j]:+.0f}계약')
    add('10:00 무조건 매도(견주기)', d, j)
RTD = pd.DataFrame(RT); RTD.to_csv(f'{A.out}/topflow_rule_days.csv', index=False); RS = []
for rule, x in RTD.groupby('rule', sort=False):
    n = len(x); sd = x.net.std(ddof=1) if n > 1 else np.nan; t = x.net.mean() / (sd / math.sqrt(n)) if n > 1 and sd > 0 else np.nan
    RS.append(dict(rule=rule, n=n, win=int((x.net > 0).sum()), win_rate=r3((x.net > 0).mean()), mean=r3(x.net.mean()), sum=r3(x.net.sum()), worst=r3(x.net.min()), best=r3(x.net.max()), sum_wo_best=r3(x.net.sum() - x.net.max()), pnl_won=int(x.pnl_won.sum()), t=r3(t)))
sv(RS, 'rules')

# ── 사. 그래프 자료(날마다 선물·삼성전자 1분봉, 고점·저점, 꺾임, 투자자 누적) ───────────
CH = []
for d in DS:
    i = F.di[d]; fb = [[int(F.t(j)), F.O[i, j], F.H[i, j], F.L[i, j], F.C[i, j]] for j in F.idx(i)]; js = S.di.get(d); sb = [[int(S.t(j)), S.O[js, j], S.H[js, j], S.L[js, j], S.C[js, j]] for j in S.idx(js)] if js is not None else []
    mk = {}
    for nm, g in (('선물', F), ('삼성전자', S)):
        if d not in g.di: continue
        k = g.di[d]; jh, ph = g.dayhigh(k); zz = g.zigzag(k)
        mk[nm] = dict(high=[int(g.t(jh)), ph], sh=[[int(g.t(p['j'])), p['p'], int(g.t(p['jc']))] for p in zz if p['kind'] == 'H'], sl=[[int(g.t(p['j'])), p['p']] for p in zz if p['kind'] == 'L'], ev=[[int(g.t(e['h'])), e['H'], int(g.t(e['t']))] for e in g.events(k, 0.005)])
    CH.append(dict(date=d, fut=fb, sam=sb, mk=mk, inv={n.replace('선물 ', ''): [None if not np.isfinite(x) else int(x) for x in M[d][n]] for n in ('선물 외국인', '선물 기관', '선물 개인')}, m0=int(F.m0)))
json.dump(CH, open(f'{A.out}/topflow_chart.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), default=float)
OUT = dict(id='S-1224/9b', made=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M KST'), days=DS, events={f'{a} {b}': int(n) for (a, b), n in EV.groupby(['target', 'kind']).size().items()}, pullback_events={str(k): int(v) for k, v in P.groupby('d').size().items()},
           rules=RS, versions=dict(python=sys.version.split()[0], pandas=pd.__version__, numpy=np.__version__))
json.dump(OUT, open(f'{A.out}/topflow_summary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float); print(json.dumps(OUT, ensure_ascii=False, indent=1, default=float))

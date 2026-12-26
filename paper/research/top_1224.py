#!/usr/bin/env python3
"""연구소 S-1224 덧붙임 9 (1년 분봉 층) — 매도 포지션: 그날 최고점·중간 고점의 시간별 확률, 꺾임 사건 때 알 수 있는 변화별 확률, 매도 규칙 손익.
기준은 paper/research/backlog.json S-1224 의 pre '덧붙임 9'(계산 전에 적음). 읽기만 한다(주문·한국투자·KRX·카카오 호출 없음, 장부·설정·웹판을 바꾸지 않음).
  python paper/research/top_1224.py --rbars _rbars --vp _vp --main _main --rules _main/paper/rules.json --last 2026-12-24 --out out
"""
import argparse, json, math, os, sys
import numpy as np
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from toplib_1224 import hm, load, fisher, bh, norm_p, cdiff, slots, read_bars

ap = argparse.ArgumentParser()
for a_ in ('rbars', 'vp', 'main', 'rules', 'last', 'out'): ap.add_argument('--' + a_, required=True)
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
F, S = load(A.rbars, A.vp, A.main, A.last); TG = {'선물': F, '삼성전자': S}; OTH = {'선물': S, '삼성전자': F}
FEE = json.load(open(A.rules, encoding='utf-8'))['cost']['fut']['fee_pct']; MULT = {'선물': 250000, '삼성전자': 100}
sv = lambda rows, name: pd.DataFrame(rows).to_csv(f'{A.out}/top_{name}.csv', index=False)
r3 = lambda x: None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), 3)
SUM, CH = {}, {}

# ── 가. 날짜별 기본 값 ─────────────────────────────────────────────────────────
DAYS, ZZ = [], {}
for nm, g in TG.items():
    lab, of = slots(g)
    for i, d in enumerate(g.days):
        if g.valid[i].sum() < 200: continue
        jh, ph = g.dayhigh(i); jl, pl = g.daylow(i); zz = g.zigzag(i); ZZ[nm, d] = zz
        DAYS.append(dict(target=nm, date=d, i=i, late=bool(g.late[i]), half='앞' if g.half[i] else '뒤', open=g.open[i], close=g.close[i], prev=g.prev[i], gap=r3(g.gap[i] * 100), high=ph, jh=jh, t_high=hm(g.t(jh)), slot_high=lab[of(g.t(jh))],
                         low=pl, jl=jl, t_low=hm(g.t(jl)), slot_low=lab[of(g.t(jl))], high_first=bool(jh < jl), ret_open=r3((g.close[i] / g.open[i] - 1) * 100), ret_prev=r3((g.close[i] / g.prev[i] - 1) * 100), range_pct=r3((ph / pl - 1) * 100),
                         leg3=bool(g.leg3[i]), prevleg=bool(g.prevleg[i]), n_swing_high=sum(p['kind'] == 'H' for p in zz), n_swing_low=sum(p['kind'] == 'L' for p in zz)))
D = pd.DataFrame(DAYS); D.drop(columns=['i', 'jh', 'jl']).to_csv(f'{A.out}/top_days.csv', index=False)

# ── 나. 30분 칸별 그날 최고점(과 최저점) ───────────────────────────────────────
SL = []
for nm, g in TG.items():
    lab, _ = slots(g); d0 = D[(D.target == nm) & ~D.late]
    GRP = {'전체': d0, '앞 절반': d0[d0.half == '앞'], '뒤 절반': d0[d0.half == '뒤'], '시가 갭 +0.5% 이상': d0[d0.gap >= 0.5], '시가 갭 −0.5% 이하': d0[d0.gap <= -0.5], '시가 갭 작음': d0[d0.gap.abs() < 0.5],
           '전날 3% 다리 있음': d0[d0.prevleg], '전날 3% 다리 없음': d0[~d0.prevleg], '(지나고 보니) 시가보다 오른 날': d0[d0.ret_open > 0], '(지나고 보니) 시가보다 내린 날': d0[d0.ret_open < 0]}
    for gn, x in GRP.items():
        cum = 0
        for s in lab:
            c = int((x.slot_high == s).sum()); cum += c
            SL.append(dict(target=nm, group=gn, slot=s, days=len(x), high_n=c, high_share=r3(c / len(x)) if len(x) else None, high_cum=r3(cum / len(x)) if len(x) else None, low_n=int((x.slot_low == s).sum()), low_share=r3((x.slot_low == s).mean()) if len(x) else None))
    SUM[f'{nm} 날 수'] = dict(all=int((D.target == nm).sum()), used=len(d0), high_before_low=int(d0.high_first.sum()))
    CH[f'slots {nm}'] = [dict(slot=r['slot'], high=r['high_share'], low=r['low_share'], n=r['high_n']) for r in SL if r['target'] == nm and r['group'] == '전체']
sv(SL, 'slots')

# ── 다. 시각 t 에 '고점이 이미 나왔을 확률'과 그 시각 → 마감 ─────────────────────
BK = [('0.3% 미만', -0.003, 9), ('0.3~0.5%', -0.005, -0.003), ('0.5~1%', -0.01, -0.005), ('1~2%', -0.02, -0.01), ('2% 이상', -9, -0.02)]
AL = []
for nm, g in TG.items():
    d0 = D[(D.target == nm) & ~D.late]; grid = range(540 if nm == '선물' else 545, (930 if nm == '선물' else 915) + 1, 5); acc = {}
    for r in d0.itertuples():
        i = r.i; RM = np.fmax.accumulate(np.where(g.valid[i], g.H[i], -np.inf)); CF = pd.Series(g.C[i]).ffill().to_numpy()
        for t in grid:
            j = t - g.m0 - 1
            if j < g.first[i] or np.isnan(CF[j]): continue
            dd = CF[j] / RM[j] - 1; b = next(k for k, lo, hi in BK if lo < dd <= hi) if dd < 0 else '0.3% 미만'; inn = r.jh <= j; ret = (g.close[i] / CF[j] - 1) * 100
            for key in ((t, '전체'), (t, b)): acc.setdefault(key, []).append((inn, ret, r.half == '앞'))
    for (t, b), v in sorted(acc.items(), key=lambda kv: (kv[0][0], [x[0] for x in BK].index(kv[0][1]) if kv[0][1] != '전체' else -1)):
        v = np.array(v, float); n = len(v); h1 = v[v[:, 2] == 1]; h2 = v[v[:, 2] == 0]
        AL.append(dict(target=nm, t=hm(t), pullback=b, days=n, high_in=int(v[:, 0].sum()), p_high_in=r3(v[:, 0].mean()), down_to_close=int((v[:, 1] < 0).sum()), p_down=r3((v[:, 1] < 0).mean()), mean_ret=r3(v[:, 1].mean()),
                       p_high_in_first=r3(h1[:, 0].mean()) if len(h1) else None, p_high_in_second=r3(h2[:, 0].mean()) if len(h2) else None))
    CH[f'already {nm}'] = [dict(t=r['t'], b=r['pullback'], n=r['days'], p=r['p_high_in'], pd=r['p_down']) for r in AL if r['target'] == nm]
sv(AL, 'already')

# ── 라. 중간 고점(지그재그 1%) ─────────────────────────────────────────────────
SW, SWL = [], []
for nm, g in TG.items():
    lab, of = slots(g)
    for r in D[D.target == nm].itertuples():
        i = r.i; nfirst = 0
        for p in ZZ[nm, r.date]:
            if p['kind'] == 'L': SWL.append(dict(target=nm, date=r.date, i=i, j=p['j'])); continue
            nfirst += 1; ref = p['p'] * 0.99; J = g.idx(i); later = J[J > p['jc']]; s0 = g.short(i, p['jc'], FEE); s1 = g.short(i, p['jc'], FEE, Hstop=p['p'])
            SW.append(dict(target=nm, date=r.date, i=i, late=r.late, half=r.half, order=nfirst, j=p['j'], t=hm(g.t(p['j'])), slot=lab[of(g.t(p['j']))], price=p['p'], is_day_high=bool(p['j'] == r.jh), t_confirm=hm(g.t(p['jc'])), slot_confirm=lab[of(g.t(p['jc']))], lag_min=p['jc'] - p['j'],
                           rise_pct=r3((p['p'] / p['prev_p'] - 1) * 100), rise_min=p['j'] - p['prev_j'], drop_pct=r3((p['next_p'] / p['p'] - 1) * 100), drop_min=p['next_j'] - p['j'], extra_pct=r3((p['next_p'] / ref - 1) * 100),
                           new_high_later=bool(len(later) and np.nanmax(g.H[i, later]) > p['p']), short_net=r3(s0['net']) if s0 else None, short_net_stop=r3(s1['net']) if s1 else None))
W = pd.DataFrame(SW); W.drop(columns=['i', 'j']).to_csv(f'{A.out}/top_swings.csv', index=False); WS = []
for nm, g in TG.items():
    lab, _ = slots(g); w = W[(W.target == nm) & ~W.late]; nd = int(((D.target == nm) & ~D.late).sum())
    for key, col in (('고점이 나온 칸', 'slot'), ('1% 꺾여 확정된 칸', 'slot_confirm')):
        for s in ['전체'] + lab:
            x = w if s == '전체' else w[w[col] == s]
            if not len(x): continue
            t = x.short_net.dropna(); WS.append(dict(target=nm, by=key, slot=s, n=len(x), per_100_days=r3(len(x) / nd * 100), day_high=int(x.is_day_high.sum()), drop2=int((x.drop_pct <= -2).sum()), drop3=int((x.drop_pct <= -3).sum()), med_lag_min=float(x.lag_min.median()),
                                                     med_rise_pct=r3(x.rise_pct.median()), med_drop_pct=r3(x.drop_pct.median()), extra_half=int((x.extra_pct <= -0.5).sum()), extra_one=int((x.extra_pct <= -1).sum()), new_high_later=int(x.new_high_later.sum()),
                                                     short_n=len(t), short_win=int((t > 0).sum()), short_mean=r3(t.mean()) if len(t) else None, short_mean_first=r3(x[x.half == '앞'].short_net.mean()), short_mean_second=r3(x[x.half == '뒤'].short_net.mean())))
    SUM[f'{nm} 중간 고점'] = dict(n=len(w), days=nd, days_with=int(w.date.nunique()), sens={f'{int(th * 1000) / 10}%': int(sum(sum(p['kind'] == 'H' for p in g.zigzag(r.i, th)) for r in D[(D.target == nm) & ~D.late].itertuples())) for th in (0.005, 0.01, 0.02)})
sv(WS, 'swing_slots')

# ── 마. 꺾임 사건과 그때 알 수 있는 변화 ────────────────────────────────────────
EV = []
for nm, g in TG.items():
    o = OTH[nm]; lab, of = slots(g)
    for r in D[D.target == nm].itertuples():
        i = r.i; H, L, O, Cc, V, VB = g.H[i], g.L[i], g.O[i], g.C[i], g.V[i], g.VB[i]; CF = pd.Series(Cc).ffill().to_numpy(); cE = np.cumsum(g.E[i]); f0 = g.first[i]
        io = o.di.get(r.date); oRMt = oCF = oRM = None
        if io is not None and o.valid[io].any():
            oH = np.where(o.valid[io], o.H[io], -np.inf); oRM = np.fmax.accumulate(oH); oRMt = np.array([np.argmax(oH[:k + 1]) for k in range(len(oH))]); oCF = pd.Series(o.C[io]).ffill().to_numpy()
        for d in (0.003, 0.005, 0.01):
            for e in g.events(i, d):
                h, t, Hh = e['h'], e['t'], e['H']; af = g.after(i, t, Hh, d); s0 = g.short(i, t, FEE); s1 = g.short(i, t, FEE, Hstop=Hh)
                x = dict(target=nm, date=r.date, half=r.half, late=r.late, d=round(d * 100, 1), k=e['k'], h=hm(g.t(h)), t=hm(g.t(t)), slot_t=lab[of(g.t(t))], H=Hh, lag=t - h, final=af['final'], more=af['more'],
                         net=r3(s0['net']) if s0 else None, mfe=r3(s0['mfe']) if s0 else None, mae=r3(s0['mae']) if s0 else None, net_stop=r3(s1['net']) if s1 else None,
                         runup_low=(Hh / np.nanmin(L[f0:h + 1]) - 1) * 100, runup30=(Hh / (CF[h - 30] if h - 30 >= f0 and not np.isnan(CF[h - 30]) else g.open[i]) - 1) * 100, above_open=(Hh / g.open[i] - 1) * 100, lvl_below_open=bool(Hh * (1 - d) < g.open[i]),
                         vol_high=(V[h] / VB[h]) if VB[h] > 0 else np.nan, gap=r.gap, prevleg=r.prevleg, prev_down=bool(i > 0 and g.close[i - 1] < g.open[i - 1]))
                a = max(f0, h - 4); x['vol5'] = np.nansum(V[a:h + 1]) / np.nansum(VB[a:h + 1]) if np.nansum(VB[a:h + 1]) > 0 and h - a == 4 else np.nan
                x['vol_pull'] = np.nanmean(V[h + 1:t + 1]) / np.nanmean(V[a:h + 1]) if h - a == 4 and np.nanmean(V[a:h + 1]) > 0 else np.nan
                x['est10'] = float(cE[t] - cE[t - 10]) if t - 10 >= f0 else np.nan; x['est30'] = float(cE[t] - cE[t - 30]) if t - 30 >= f0 else np.nan
                x['diverge'] = bool(cE[h] < np.max(cE[f0:h - 4])) if h - 5 > f0 else np.nan; rng = H[h] - L[h]; x['wick'] = bool((H[h] - max(O[h], Cc[h])) / rng >= 0.5) if rng > 0 else np.nan
                if oRM is not None:
                    jo = g.t(t) - o.m0; ho = g.t(h) - o.m0
                    if 0 <= jo < len(oRM) and np.isfinite(oRM[jo]) and not np.isnan(oCF[jo]): x['oth_new10'] = bool(abs(int(oRMt[jo]) - ho) <= 10); x['oth_broken'] = bool(oCF[jo] / oRM[jo] - 1 <= -0.005)
                EV.append(x)
E = pd.DataFrame(EV); E.to_csv(f'{A.out}/top_events.csv', index=False)
other = {'선물': '삼성전자', '삼성전자': '선물'}


def conds(e, nm):
    lab, _ = slots(TG[nm]); c = {f'꺾인 시각 {s}': e.slot_t == s for s in lab[:-1]}
    c.update({'고점→꺾임 2분 이하': e.lag <= 2, '고점→꺾임 3~10분': (e.lag >= 3) & (e.lag <= 10), '고점→꺾임 11~30분': (e.lag >= 11) & (e.lag <= 30), '고점→꺾임 30분 넘게': e.lag > 30,
              '그날 저점에서 1% 넘게 오른 뒤': e.runup_low >= 1, '그날 저점에서 2% 넘게 오른 뒤': e.runup_low >= 2, '직전 30분에 0.3% 넘게 오른 뒤': e.runup30 >= 0.3, '직전 30분에 1% 넘게 오른 뒤': e.runup30 >= 1,
              '고점이 시가보다 0.5% 넘게 위': e.above_open >= 0.5, '고점이 시가보다 1.5% 넘게 위': e.above_open >= 1.5, '꺾인 값이 시가 아래': e.lvl_below_open,
              '고점 분 거래량 평균의 2배 이상': e.vol_high.ge(2).where(e.vol_high.notna()), '고점 분 거래량 평균의 3배 이상': e.vol_high.ge(3).where(e.vol_high.notna()), '고점 분 거래량 평균 미만': e.vol_high.lt(1).where(e.vol_high.notna()),
              '고점 앞 5분 거래량 평균의 1.5배 이상': e.vol5.ge(1.5).where(e.vol5.notna()), '고점 앞 5분 거래량 평균의 2배 이상': e.vol5.ge(2).where(e.vol5.notna()),
              '꺾이는 동안 거래량이 고점 앞 5분의 1.5배 이상': e.vol_pull.ge(1.5).where(e.vol_pull.notna()), '꺾이는 동안 거래량이 고점 앞 5분의 0.7배 이하': e.vol_pull.le(0.7).where(e.vol_pull.notna()),
              '직전 10분 추정 순매도': e.est10.lt(0).where(e.est10.notna()), '직전 30분 추정 순매도': e.est30.lt(0).where(e.est30.notna()), '새 고가인데 누적 추정 순매수는 앞 최고보다 낮음(엇갈림)': e.diverge, '고점 봉 윗꼬리가 절반 이상': e.wick,
              '그날 첫 번째 꺾임': e.k == 1, '그날 두 번째 꺾임': e.k == 2, '그날 세 번째 이상 꺾임': e.k >= 3, f'{other[nm]}도 같은 10분 안에 그날 새 고가': e.get('oth_new10'), f'{other[nm]}는 이미 고점에서 0.5% 넘게 내려와 있음': e.get('oth_broken'),
              '시가 갭 +0.5% 이상': e.gap >= 0.5, '시가 갭 −0.5% 이하': e.gap <= -0.5, '전날 3% 다리 있음': e.prevleg, '전날 시가보다 내려 마감': e.prev_down})
    return c


FT = []
for nm in TG:
    for d in (0.3, 0.5, 1.0):
        e = E[(E.target == nm) & (E.d == d) & ~E.late].reset_index(drop=True); base = dict(n=len(e), final=int(e.final.sum()), more=int(e.more.sum()), days=int(e.date.nunique()), net_mean=r3(e.net.mean()), net_win=r3((e.net.dropna() > 0).mean()))
        SUM[f'{nm} 꺾임 {d}%'] = base
        for oc in ('final', 'more'):
            rows = []
            for lab_, m in conds(e, nm).items():
                if m is None: continue
                m = pd.Series(m).astype('boolean'); ok = m.notna(); y = e[oc].astype(bool); c1 = (m == True) & ok; c0 = (m == False) & ok; a, b, c_, d_ = int((c1 & y).sum()), int((c1 & ~y).sum()), int((c0 & y).sum()), int((c0 & ~y).sum())
                if a + b == 0 or c_ + d_ == 0: continue
                p1, p0 = a / (a + b), c_ / (c_ + d_); hh = []
                for hf in ('앞', '뒤'):
                    z = e.half == hf; a2, n2, c2, m2 = int((c1 & y & z).sum()), int((c1 & z).sum()), int((c0 & y & z).sum()), int((c0 & z).sum()); hh.append((a2 / n2 if n2 else np.nan, c2 / m2 if m2 else np.nan, n2))
                n1 = e.net[c1].dropna(); n0 = e.net[c0].dropna(); okm = ok.to_numpy(bool); cl = e.date.to_numpy(); _, pc = cdiff(y.to_numpy(float)[okm], c1.to_numpy(bool)[okm], cl[okm])
                okn = okm & e.net.notna().to_numpy(); _, ps = cdiff(e.net.to_numpy(float)[okn], c1.to_numpy(bool)[okn], cl[okn]); hs = [(e.net[c1 & (e.half == hf)].mean(), e.net[c0 & (e.half == hf)].mean()) for hf in ('앞', '뒤')]
                rows.append(dict(target=nm, d=d, outcome='그날 최고점으로 남음' if oc == 'final' else '0.5% 더 내림', cond=lab_, n_cond=a + b, hit_cond=a, p_cond=r3(p1), n_not=c_ + d_, hit_not=c_, p_not=r3(p0), ratio=r3(p1 / p0) if p0 > 0 else None, p=pc, p_fisher=fisher(a, b, c_, d_),
                                 p_cond_first=r3(hh[0][0]), p_not_first=r3(hh[0][1]), n_cond_first=hh[0][2], p_cond_second=r3(hh[1][0]), p_not_second=r3(hh[1][1]), n_cond_second=hh[1][2],
                                 short_mean_cond=r3(n1.mean()), short_mean_not=r3(n0.mean()), short_win_cond=r3((n1 > 0).mean()), short_win_not=r3((n0 > 0).mean()), short_p=ps, short_mean_cond_first=r3(hs[0][0]), short_mean_not_first=r3(hs[0][1]), short_mean_cond_second=r3(hs[1][0]), short_mean_not_second=r3(hs[1][1]), _h=hh, _hs=hs))
            q = bh([r['p'] for r in rows]); qs = bh([r['short_p'] for r in rows])
            for r, qq, q2 in zip(rows, q, qs):
                hh = r.pop('_h'); r['q'] = float(qq); up = r['p_cond'] > r['p_not']
                same = all(not np.isnan(a_) and not np.isnan(b_) and a_ != b_ and ((a_ > b_) == up) for a_, b_, _ in hh)
                big = r['ratio'] is not None and (r['ratio'] >= 1.3 or r['ratio'] <= 0.77)
                r['verdict'] = '뚜렷(앞·뒤 모두)' if (qq <= 0.10 and big and same and min(r['n_cond'], r['n_not']) >= 20) else ('한쪽 반년만' if qq <= 0.10 and big and min(r['n_cond'], r['n_not']) >= 20 else '')
                hs = r.pop('_hs'); r['short_q'] = None if np.isnan(q2) else float(q2); ups = (r['short_mean_cond'] or 0) > (r['short_mean_not'] or 0)
                r['short_verdict'] = '수익 차이 뚜렷(앞·뒤 모두)' if (not np.isnan(q2) and q2 <= 0.10 and min(r['n_cond'], r['n_not']) >= 20 and all(not np.isnan(a_) and not np.isnan(b_) and ((a_ > b_) == ups) for a_, b_ in hs)) else ''
            FT += rows
FTD = pd.DataFrame(FT); FTD.to_csv(f'{A.out}/top_features.csv', index=False)
SUM['수익 차이 뚜렷한 조건 수'] = {f'{nm} {d}%': int(((FTD.target == nm) & (FTD.d == d) & (FTD.outcome == '그날 최고점으로 남음') & (FTD.short_verdict != '')).sum()) for nm in TG for d in (0.3, 0.5, 1.0)}
SUM['뚜렷한 조건 수'] = {f'{nm} {d}% {oc}': int(((FTD.target == nm) & (FTD.d == d) & (FTD.outcome == oc) & (FTD.verdict == '뚜렷(앞·뒤 모두)')).sum()) for nm in TG for d in (0.3, 0.5, 1.0) for oc in ('그날 최고점으로 남음', '0.5% 더 내림')}

# ── 마-2. 조건 점수(탐색): 앞 절반에서 고른 조건으로 점수를 매겨 뒤 절반에서 확인 ───────────
SC = []
for nm in TG:
    e = E[(E.target == nm) & (E.d == 0.5) & ~E.late].reset_index(drop=True); h1 = (e.half == '앞').to_numpy(); y = e.final.to_numpy(bool); cl = e.date.to_numpy(); rows, sel = [], []
    for lab_, m in conds(e, nm).items():
        if m is None: continue
        m = pd.Series(m).astype('boolean'); okm = m.notna().to_numpy(); c1 = (m == True).fillna(False).to_numpy(bool); ok = okm & h1; n1, n0 = int((c1 & ok).sum()), int((~c1 & ok).sum())
        if n1 < 20 or n0 < 20: continue
        p1, p0 = y[c1 & ok].mean(), y[~c1 & ok].mean(); _, pc = cdiff(y[ok].astype(float), c1[ok], cl[ok]); rows.append((lab_, p1, p0, pc, c1, okm, n1))
    for (lab_, p1, p0, pc, c1, okm, n1), qq in zip(rows, bh([r[3] for r in rows])):
        if qq <= 0.10 and p0 > 0 and (p1 / p0 >= 1.3 or p1 / p0 <= 0.77): sel.append((lab_, 1 if p1 > p0 else -1, c1 & okm)); SC.append(dict(target=nm, part='고른 조건(앞 절반에서)', item=lab_, direction='최고점일 때가 많음(+1)' if p1 > p0 else '최고점일 때가 적음(−1)', n=n1, p_cond=r3(p1), p_not=r3(p0), q=float(qq)))
    score = np.sum([sg * c.astype(int) for _, sg, c in sel], axis=0) if sel else np.zeros(len(e), int)
    for hn, hmask in (('앞 절반(조건을 고른 쪽)', h1), ('뒤 절반(확인)', ~h1)):
        for bn, mk in (('−1 이하', score <= -1), ('0', score == 0), ('1', score == 1), ('2 이상', score >= 2), ('전체', score > -99)):
            z = mk & hmask; t = e.net[z].dropna()
            SC.append(dict(target=nm, part=hn, item='점수 ' + bn, n=int(z.sum()), days=int(e.date[z].nunique()), final=int(y[z].sum()), p_cond=r3(y[z].mean()) if z.any() else None, more=int(e.more[z].sum()), p_more=r3(e.more[z].mean()) if z.any() else None, short_mean=r3(t.mean()) if len(t) else None, short_win=r3((t > 0).mean()) if len(t) else None))
    SUM[f'{nm} 점수'] = dict(conds=[(l, sg) for l, sg, _ in sel])
sv(SC, 'score')

# ── 바. 고점 앞뒤 30분의 평균 모습(설명용) ──────────────────────────────────────
PATH = []
for nm, g in TG.items():
    d0 = D[(D.target == nm) & ~D.late]; w = W[(W.target == nm) & ~W.late]; wl = pd.DataFrame(SWL); wl = wl[wl.target == nm]
    sets = {'그날 최고점': [(r.i, r.jh) for r in d0.itertuples()], '중간 고점(1%)': [(r.i, r.j) for r in w.itertuples()], '중간 저점(1%)': [(r.i, r.j) for r in wl.itertuples() if not g.late[r.i]]}
    allr = (g.V / g.VB)[:, :g.m1 - g.m0 + 1]; SUM[f'{nm} 거래량 배수 가운데 값(모든 분)'] = r3(np.nanmedian(allr[np.isfinite(allr)]))
    for sn, lst in sets.items():
        for k in range(-30, 31):
            vr, rt, en = [], [], []
            for i, j in lst:
                q = j + k
                if j > g.m1 - g.m0 or q < g.first[i] or q > g.m1 - g.m0 or np.isnan(g.C[i, q]): continue
                if g.VB[i, q] > 0: vr.append(g.V[i, q] / g.VB[i, q]); en.append(g.E[i, q] / g.VB[i, q])
                rt.append((g.C[i, q] / (g.H[i, j] if sn != '중간 저점(1%)' else g.L[i, j]) - 1) * 100)
            PATH.append(dict(target=nm, kind=sn, offset_min=k, n=len(rt), vol_ratio_median=r3(np.median(vr)) if vr else None, vol_ratio_mean=r3(np.mean(vr)) if vr else None, est_net_mean=r3(np.mean(en)) if en else None, price_vs_extreme_pct=r3(np.mean(rt)) if rt else None))
sv(PATH, 'path'); CH['path'] = PATH

# ── 사. 매도 규칙 30칸(미리 정함) ───────────────────────────────────────────────
RU, RD = [], {}


def stat(x):
    x = np.asarray(x, float); n = len(x)
    if n < 2: return dict(n=n, win=int((x > 0).sum()), mean=r3(x.mean()) if n else None, sum=r3(x.sum()) if n else None, t=None, p=None)
    sd = x.std(ddof=1); t = x.mean() / (sd / math.sqrt(n)) if sd > 0 else 0.0; return dict(n=n, win=int((x > 0).sum()), mean=r3(x.mean()), sum=r3(x.sum()), t=r3(t), p=norm_p(t))


for nm, g in TG.items():
    d0 = D[D.target == nm]; evd = {(r.i, d): g.events(r.i, d) for r in d0.itertuples() for d in (0.003, 0.005, 0.01)}
    for T0 in (g.m0, 570, 600, 660, 780):
        ball = {r.i: g.short(r.i, T0 - g.m0 - 1, FEE) for r in d0.itertuples()}; ball = {i: v['net'] for i, v in ball.items() if v}
        for d in (0.003, 0.005, 0.01):
            for stop in (False, True):
                tr = []
                for r in d0.itertuples():
                    e = next((e for e in evd[r.i, d] if g.t(e['t']) >= T0), None)
                    if e is None: continue
                    s = g.short(r.i, e['t'], FEE, Hstop=e['H'] if stop else None)
                    if s: tr.append(dict(target=nm, date=r.date, i=r.i, half=r.half, h=hm(g.t(e['h'])), H=e['H'], t=hm(g.t(e['t'])), e_t=e['t'], entry_t=hm(g.t(s['je'])), exit_t=hm(g.t(s['jx'])), entry=s['entry'], exit=s['exit'], why=s['why'], net=s['net'], mfe=s['mfe'], mae=s['mae'],
                                         pnl_won=int(round((s['entry'] - s['exit']) * MULT[nm] - (s['entry'] + s['exit']) * MULT[nm] * FEE / 100))))
                t = pd.DataFrame(tr); x = t.net.to_numpy(); st = stat(x); bs = np.array([ball[i] for i in t.i if i in ball]); pair = stat(np.array([a - ball[i] for a, i in zip(t.net, t.i) if i in ball]))
                key = (nm, hm(T0), round(d * 100, 1), stop); RD[key] = t
                RU.append(dict(target=nm, T0='처음부터' if T0 == g.m0 else hm(T0) + ' 뒤', d=round(d * 100, 1), stop='고점 넘으면 손절' if stop else '손절 없음', **st, win_rate=r3(st['win'] / st['n']) if st['n'] else None, pnl_won=int(t.pnl_won.sum()),
                               mean_first=r3(t[t.half == '앞'].net.mean()), n_first=int((t.half == '앞').sum()), mean_second=r3(t[t.half == '뒤'].net.mean()), n_second=int((t.half == '뒤').sum()), worst=r3(x.min()), best=r3(x.max()),
                               base_same_mean=r3(bs.mean()) if len(bs) else None, base_all_mean=r3(np.mean(list(ball.values()))), base_all_n=len(ball), base_all_win=r3(np.mean(np.array(list(ball.values())) > 0)), vs_same_mean=pair['mean'], vs_same_p=pair['p'], _key=key))
    cell = [r for r in RU if r['target'] == nm]; q = bh([r['p'] for r in cell])
    for r, qq in zip(cell, q):
        r['q'] = float(qq); r['verdict'] = '통과(후보)' if (qq <= 0.10 and r['mean'] > 0 and (r['mean_first'] or 0) > 0 and (r['mean_second'] or 0) > 0 and r['mean'] > (r['base_all_mean'] or 0) and r['mean'] > (r['base_same_mean'] or 0)) else ''
RUD = pd.DataFrame([{k: v for k, v in r.items() if k != '_key'} for r in RU]); RUD.to_csv(f'{A.out}/top_rules.csv', index=False)
EX, TRD = [], []
for nm, g in TG.items():
    cell = [r for r in RU if r['target'] == nm]; ok = [r for r in cell if r['verdict']]; best = max(ok or cell, key=lambda r: (r['mean'] if ok else (r['t'] or -9))); key = best['_key']; t = RD[key]
    SUM[f'{nm} 규칙'] = dict(passed=len(ok), chosen=dict(T0=best['T0'], d=best['d'], stop=best['stop'], verdict=best['verdict'] or '통과 못 함(가장 나은 칸)', **{k: best[k] for k in ('n', 'win', 'mean', 'sum', 'p', 'q', 'mean_first', 'mean_second', 'base_all_mean', 'base_same_mean', 'pnl_won', 'worst', 'best')}))
    for mode, kw in (('마감', {}), ('60분 뒤', dict(exit_mode='hold', hold=60)), ('120분 뒤', dict(exit_mode='hold', hold=120)), ('저점에서 0.5% 되오르면', dict(exit_mode='trail'))):
        for stop in (False, True):
            x = [g.short(r.i, r.e_t, FEE, Hstop=r.H if stop else None, **kw) for r in t.itertuples()]; x = [(v, r) for v, r in zip(x, t.itertuples()) if v]; nets = np.array([v['net'] for v, _ in x]); st = stat(nets)
            EX.append(dict(target=nm, rule=f"{best['T0']} · {best['d']}% 꺾임", exit=mode, stop='고점 넘으면 손절' if stop else '손절 없음', **st, win_rate=r3(st['win'] / st['n']), mean_first=r3(np.mean([v['net'] for v, r in x if r.half == '앞'])), mean_second=r3(np.mean([v['net'] for v, r in x if r.half == '뒤'])),
                           worst=r3(nets.min()), best=r3(nets.max()), med_hold_min=float(np.median([v['jx'] - v['je'] for v, _ in x])), pnl_won=int(sum(round((v['entry'] - v['exit']) * MULT[nm] - (v['entry'] + v['exit']) * MULT[nm] * FEE / 100) for v, _ in x))))
    t2 = t.drop(columns=['i', 'e_t']).copy(); t2.insert(1, 'rule', f"{best['T0']} · {best['d']}% 꺾임 · {best['stop']}"); t2['entry_amt'] = (t2.entry * MULT[nm]).round().astype(int); t2['exit_amt'] = (t2.exit * MULT[nm]).round().astype(int); TRD.append(t2)
sv(EX, 'exits'); pd.concat(TRD).to_csv(f'{A.out}/top_rule_days.csv', index=False)
CH['rules'] = [{k: v for k, v in r.items() if k in ('target', 'T0', 'd', 'stop', 'n', 'win', 'mean', 'sum', 'q', 'verdict', 'mean_first', 'mean_second', 'base_all_mean', 'pnl_won')} for r in RU]

# ── 아. 참고: 프리마켓·야간선물 ─────────────────────────────────────────────────
REF = []
pm = read_bars(f'{A.rbars}/bars/nxp/*.csv.gz', '005930', A.last).sort_values(['date', 'm']); lab, of = slots(S); d0 = D[(D.target == '삼성전자') & ~D.late].set_index('date')
P = pm.groupby('date').agg(ph=('h', 'max'), pc=('c', 'last')).join(d0[['high', 'prev', 'slot_high', 'ret_open', 'open']], how='inner').dropna(subset=['prev'])
P['r'] = (P.pc / P.prev - 1) * 100; first = lab[0]
REF.append(dict(topic='삼성전자 프리마켓(08:00~08:50)', item='프리마켓 고가가 정규장 고가보다 높았던 날', n=len(P), hit=int((P.ph > P.high).sum()), share=r3((P.ph > P.high).mean())))
for bn, m in (('프리마켓 +1% 이상(전날 종가 대비)', P.r >= 1), ('프리마켓 −1% 이하', P.r <= -1), ('그 사이', P.r.abs() < 1)):
    x = P[m]; REF.append(dict(topic='삼성전자 프리마켓(08:00~08:50)', item=f'{bn} → 정규장 고점이 {first} 에 나온 날', n=len(x), hit=int((x.slot_high == first).sum()), share=r3((x.slot_high == first).mean()) if len(x) else None, mean_ret_open=r3(x.ret_open.mean()) if len(x) else None))
ng = read_bars(f'{A.rbars}/bars/n20/*.csv.gz', None, A.last).sort_values(['date', 'm']).groupby('date').agg(nc=('c', 'last')); lab, of = slots(F); f0 = D[(D.target == '선물')].set_index('date'); fd = list(f0.index)
N = ng.join(f0[['close']], how='inner'); N['r'] = (N.nc / N.close - 1) * 100; N['next'] = [fd[fd.index(d) + 1] if d in fd and fd.index(d) + 1 < len(fd) else None for d in N.index]; N = N.dropna(subset=['next'])
N = N.join(f0[['slot_high', 'ret_open', 'gap', 'late']].rename(columns=lambda c: 'n_' + c), on='next'); N = N[N.n_late == False]; first = lab[0] + ' 또는 ' + lab[1]
for bn, m in (('야간(18~20시) +0.5% 이상', N.r >= 0.5), ('야간 −0.5% 이하', N.r <= -0.5), ('그 사이', N.r.abs() < 0.5)):
    x = N[m]; REF.append(dict(topic='야간선물(18:00~20:00) → 다음 날 선물', item=f'{bn} → 다음 날 고점이 09:30 앞에 나온 날', n=len(x), hit=int(x.n_slot_high.isin(lab[:2]).sum()), share=r3(x.n_slot_high.isin(lab[:2]).mean()) if len(x) else None, mean_ret_open=r3(x.n_ret_open.mean()) if len(x) else None, mean_gap=r3(x.n_gap.mean()) if len(x) else None))
REF.append(dict(topic='애프터마켓', item='분 단위 기록이 없어 확인 불가', n=0))
sv(REF, 'ref')

OUT = dict(id='S-1224/9a', made=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M KST'), last=A.last, fee_pct=FEE, summary=SUM, versions=dict(python=sys.version.split()[0], pandas=pd.__version__, numpy=np.__version__))
json.dump(OUT, open(f'{A.out}/top_summary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float); json.dump(CH, open(f'{A.out}/top_chart.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), default=float)
print(json.dumps(OUT, ensure_ascii=False, indent=1, default=float))

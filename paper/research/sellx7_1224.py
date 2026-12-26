#!/usr/bin/env python3
"""연구소 S-1224 덧붙임 10 [나] — 7번 확장: 최근 실제 수급 기록으로 만든 매도 규칙을 넓혀 전부 계산.
다른 투자자·현물·프로그램·체결·미결제·옵션·호가, 시각·문턱 촘촘히, 가격 꺾임과 조합, 두 수급 조합, 선물·삼성전자 각각 매도. 날짜 바꿔치기 검정.
기준은 backlog.json S-1224 pre '덧붙임 10'. 읽기만 한다. 날이 적어 통과해도 확정이 아니다."""
import argparse, glob, gzip, json, os, sys, time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from toplib_1224 import load, hm  # noqa: E402
from sellxlib_1224 import MODES, MULT, NM, prep, sim10  # noqa: E402

ap = argparse.ArgumentParser()
for a_ in ('rbars', 'vp', 'flow', 'sd', 'fx', 'sbook', 'main', 'rules', 'last', 'out'): ap.add_argument('--' + a_, required=True)
ap.add_argument('--perms', type=int, default=300)
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True); T0 = time.time(); log = lambda *a: print(f'[{time.time() - T0:6.1f}s]', *a, flush=True)
F, S = load(A.rbars, A.vp, A.main, A.last); prep(F); prep(S); FEE = json.load(open(A.rules, encoding='utf-8'))['cost']['fut']['fee_pct']
AX = F.ax; NX = len(AX); ix = lambda m: int(m - F.m0); r4 = lambda x: None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), 4)


def secs(ts):
    t = ts.astype(str).str.split(' ').str[-1].str.split(':', expand=True).astype(float); return (t[0] * 3600 + t[1] * 60 + (t[2] if 2 in t else 0)).to_numpy().astype(int)


def asof(sec, val, stale=120):
    """분 축마다 그 분이 끝날 때까지의 마지막 값. 그 분 시작보다 stale 초 넘게 오래된 값은 빈칸"""
    sec = np.asarray(sec); val = np.asarray(val, float); ok = ~np.isnan(val); sec, val = sec[ok], val[ok]; out = np.full(NX, np.nan)
    if not len(sec): return out
    o = np.argsort(sec, kind='stable'); sec, val = sec[o], val[o]; cut = (AX + 1) * 60; i = np.searchsorted(sec, cut, 'left') - 1; g = (i >= 0) & (sec[np.clip(i, 0, None)] >= cut - 60 - stale); out[g] = val[i[g]]; return out


def roll(v, w=10, minn=3):
    """앞 w 분 평균(값이 minn 개 이상 있을 때만)"""
    s = pd.Series(v); return s.rolling(w, min_periods=minn).mean().to_numpy()


num = lambda z, c: pd.to_numeric(z[c], errors='coerce').to_numpy(float) if c in z else np.full(len(z), np.nan)
first0 = lambda v: v - v[np.flatnonzero(np.isfinite(v))[0]] if np.isfinite(v).any() else v
FUTINV = {'선물 외국인': 'f_frgn_ntby_qty', '선물 개인': 'f_prsn_ntby_qty', '선물 기관': 'f_orgn_ntby_qty', '선물 금융투자': 'f_scrt_ntby_qty', '선물 투신': 'f_ivtr_ntby_qty', '선물 연기금 등': 'f_fund_ntby_qty', '선물 사모': 'f_pe_fund_ntby_vol',
          '선물 보험': 'f_insu_ntby_qty', '선물 은행': 'f_bank_ntby_qty', '선물 기타법인': 'f_etc_corp_ntby_vol'}
SPOT = {'현물 외국인': 'kospi_외국인', '현물 개인': 'kospi_개인', '현물 기관': 'kospi_기관 합계', '현물 금융투자': 'kospi_금융투자', '현물 연기금': 'kospi_연기금', '현물 투신·사모': 'kospi_투신·사모'}
PROG = {'프로그램 전체': 'whol_smtn_ntby_tr_pbmn', '프로그램 차익': 'arbt_smtn_ntby_tr_pbmn', '프로그램 비차익': 'nabt_smtn_ntby_tr_pbmn'}
# 이름 → (묶음, 단위, 종류 cum=누적/lvl=수준, 문턱들, 음·양을 부르는 말)
ME = {**{k: ('선물 투자자', '계약', 'cum', [200, 300, 500, 700, 1000, 1500], ('순매도', '순매수')) for k in FUTINV}, **{k: ('현물 투자자', '억원', 'cum', [300, 500, 1000, 2000, 3000], ('순매도', '순매수')) for k in SPOT},
      **{k: ('프로그램', '억원', 'cum', [200, 500, 1000, 2000], ('순매도', '순매수')) for k in PROG},
      '체결 매수−매도': ('체결', '계약', 'cum', [300, 500, 1000, 2000], ('매도 체결이 더 많음', '매수 체결이 더 많음')), '큰 체결 매수−매도(초당 20계약 이상)': ('체결', '계약', 'cum', [100, 200, 400], ('큰 매도 체결이 더 많음', '큰 매수 체결이 더 많음')),
      '미결제약정 증감': ('미결제약정', '계약', 'cum', [500, 1000, 2000], ('줄어 있음', '늘어 있음')), '옵션 콜−풋 거래량': ('옵션', '계약', 'cum', [], ('풋 거래가 더 많음', '콜 거래가 더 많음')),
      '옵션 등가격 변동성 변화': ('옵션', '%p', 'cum', [], ('내려 있음', '올라 있음')), '선물 1호가 매수 잔량 비중(10분 평균)': ('호가 잔량', '비중', 'lvl', [], ('매도 잔량 우위(45% 이하)', '매수 잔량 우위(55% 이상)')),
      'KODEX200 1호가 매수 잔량 비중(10분 평균)': ('호가 잔량', '비중', 'lvl', [], ('매도 잔량 우위(45% 이하)', '매수 잔량 우위(55% 이상)'))}
NAMES = list(ME); M = {}
for f in sorted(glob.glob(f'{A.flow}/flow/20??-??/????-??-??.csv')):
    d = os.path.basename(f)[:10]
    if d > A.last or d not in F.di: continue
    z = pd.read_csv(f); z = z[pd.to_numeric(z.get('f_frgn_shnu_vol'), errors='coerce').fillna(0) > 0]
    if not len(z): continue
    sc = secs(z.ts); R = {k: asof(sc, num(z, c)) for k, c in FUTINV.items()}; b = f[:-4]; i = F.di[d]; CF = F.fC[i]
    if os.path.exists(b + '_tick.csv'):
        k = pd.read_csv(b + '_tick.csv').sort_values('ts'); bu, se = np.nan_to_num(num(k, 'buy')), np.nan_to_num(num(k, 'sell')); sk = secs(k.ts)
        R['체결 매수−매도'] = asof(sk, np.cumsum(bu - se)); R['큰 체결 매수−매도(초당 20계약 이상)'] = asof(sk, np.cumsum(np.where(bu + se >= 20, bu - se, 0.0)))
    if os.path.exists(b + '_x.csv'):
        k = pd.read_csv(b + '_x.csv'); v = num(k, 'fut_oi').copy(); v[v <= 0] = np.nan; R['미결제약정 증감'] = first0(asof(secs(k.ts), v))
    if os.path.exists(b + '_money.csv'):
        k = pd.read_csv(b + '_money.csv'); sk = secs(k.ts)
        for nm, c in SPOT.items(): R[nm] = asof(sk, num(k, c), 180)
    if os.path.exists(b + '_prog.csv'):
        k = pd.read_csv(b + '_prog.csv'); sk = secs(k.ts)
        for nm, c in PROG.items(): R[nm] = asof(sk, num(k, c) / 100, 180)
    if os.path.exists(b + '_opt.csv'):
        k = pd.read_csv(b + '_opt.csv', dtype={'code': str}); k['sec'] = secs(k.ts); k = k.sort_values(['code', 'sec']); k['dv'] = k.groupby('code').vol.diff().clip(lower=0).fillna(0)
        k['sg'] = np.where(k.cp == 'C', 1.0, -1.0); k = k.sort_values('sec'); R['옵션 콜−풋 거래량'] = asof(k.sec.to_numpy(), np.cumsum((k.dv * k.sg).to_numpy()), 180)
        om = k[k.kind == 'om'].copy(); om['b'] = om.sec // 60; iv = om.pivot_table(index='b', columns=['K', 'cp'], values='iv', aggfunc='last').reindex(AX).ffill(limit=3); out = np.full(NX, np.nan)
        if iv.shape[1]:
            Ks = np.array(sorted({c[0] for c in iv.columns}))
            for j in range(NX):
                if np.isnan(CF[j]): continue
                for K in Ks[np.argsort(np.abs(Ks - CF[j]))[:3]]:
                    c_, p_ = iv.get((K, 'C')), iv.get((K, 'P'))
                    if c_ is not None and p_ is not None and not np.isnan(c_.iloc[j]) and not np.isnan(p_.iloc[j]): out[j] = (c_.iloc[j] + p_.iloc[j]) / 2; break
        R['옵션 등가격 변동성 변화'] = first0(out)
    if os.path.exists(b + '_spread.csv'):
        k = pd.read_csv(b + '_spread.csv', dtype={'code': str})
        for nm, sel in (('선물 1호가 매수 잔량 비중(10분 평균)', k.kind == 'fut'), ('KODEX200 1호가 매수 잔량 비중(10분 평균)', (k.kind == 'etf') & (k.code == '069500'))):
            q = k[sel]
            if len(q): bq, aq = num(q, 'bid_q'), num(q, 'ask_q'); R[nm] = roll(asof(secs(q.ts), np.where(bq + aq > 0, bq / (bq + aq), np.nan), 180))
    M[d] = R
DS = sorted(M); ND = len(DS); H1 = np.arange(ND) < ND // 2; V = {n: np.vstack([M[d].get(n, np.full(NX, np.nan)) for d in DS]) for n in NAMES}
COV = [dict(measure=n, group=ME[n][0], unit=ME[n][1], days=int((np.isfinite(V[n]).sum(1) > 60).sum()), first=next((d for d, r in zip(DS, V[n]) if np.isfinite(r).sum() > 60), None),
            full_days=int((np.isfinite(V[n][:, ix(540):ix(920)]).mean(1) > 0.9).sum())) for n in NAMES]
pd.DataFrame(COV).to_csv(f'{A.out}/x7_coverage.csv', index=False, encoding='utf-8-sig'); log('수급 기록이 있는 날', ND, DS[0], DS[-1])

# ───────── 신호 분마다의 매도 결과 표(대상 × 날 × 분 × 나오기 10) ─────────
JLO, JHI, JEND = ix(540) - 1, ix(885), ix(870)                                  # 신호는 08:59 끝~14:30 까지, 결과 표는 14:45 까지
TG = {'선물': F, '삼성전자': S}; RT, RW, EP = {}, {}, {}
for nm, T in TG.items():
    a = np.full((ND, NX, NM), np.nan); w_ = np.full((ND, NX, NM), np.nan); ep = np.full((ND, NX), np.nan)
    for n, d in enumerate(DS):
        i = T.di.get(d)
        if i is None: continue
        for j in range(JLO, JHI + 1):
            t = AX[j] + 1 - T.m0; t = max(t, -1); hs = T.rH[i, t] if t >= 0 and np.isfinite(T.rH[i, t]) else np.inf; r = sim10(T, i, t, hs, 0.01, FEE)
            if r is not None: a[n, j] = r[1]; w_[n, j] = r[1] / 100 * r[3] * MULT[nm]; ep[n, j] = r[3]
    RT[nm] = a; RW[nm] = w_; EP[nm] = ep
BASE = {nm: np.nanmean(RT[nm], 0) for nm in TG}; log('결과 표', {nm: int(np.isfinite(RT[nm][:, :, 0]).sum()) for nm in TG})

# ───────── 규칙 만들기 ─────────
META, SIG = [], {'선물': [], '삼성전자': []}


def put(fam, text, m1, m2, par, sf, ss=None):
    META.append(dict(family=fam, rule=text, m1=m1, m2=m2, par=par)); SIG['선물'].append(sf.astype(np.int16)); SIG['삼성전자'].append((sf if ss is None else ss).astype(np.int16))


def first(cond, g, ok):
    c = cond[:, g:JEND + 1]; j = c.argmax(1); return np.where(c.any(1) & ok, j + g, -1)


def states(n):
    """부호 상태 둘(음·양 또는 매도/매수 잔량 우위)"""
    v = V[n]; return ((v <= 0.45, v >= 0.55) if ME[n][2] == 'lvl' else (v < 0, v > 0))


TIMES = list(range(555, 841, 15)); FAM = {'a': '(a) 정한 시각의 누적 부호', 'b': '(b) 그날 최고·최저에서 벌어짐', 'c': '(c) 속도(최근 몇 분의 변화)', 'd': '(d) 가격 꺾임 + 수급 상태', 'e': '(e) 두 수급의 부호 조합'}
for n in NAMES:                                                                # (a)
    lo, hi = states(n); w = ME[n][4]
    for T_ in TIMES:
        j = ix(T_) - 1
        for st, word in ((lo, w[0]), (hi, w[1])): put('a', f'{hm(T_)}에 {n} {word}', n, '', hm(T_), np.where(st[:, j], j, -1))
RUN = {}
for n in NAMES:                                                                # (b) (c)
    g_, u, kind, ths, w = ME[n]
    if kind != 'cum' or not ths: continue
    v = V[n]; fin = np.isfinite(v); vf = np.where(fin, v, -np.inf); rmx = np.maximum.accumulate(vf, 1); rmn = np.minimum.accumulate(np.where(fin, v, np.inf), 1); RUN[n] = (rmx, rmn)
    for gate in (555, 600):
        g = ix(gate) - 1; ok = fin[:, g]
        for N in ths:
            put('b', f'{n} 누적이 그날 최고에서 {N:,}{u} 줄어든 첫 시각({hm(gate)}부터)', n, '', f'{N}|{hm(gate)}', first(fin & (rmx - v >= N), g, ok))
            put('b', f'{n} 누적이 그날 최저에서 {N:,}{u} 늘어난 첫 시각({hm(gate)}부터)', n, '', f'{N}|{hm(gate)}', first(fin & (v - rmn >= N), g, ok))
    g = ix(555) - 1
    for W in (5, 10, 30):
        dv = np.full_like(v, np.nan); dv[:, W:] = v[:, W:] - v[:, :-W]
        for N in ths[:3]:
            put('c', f'{n} 최근 {W}분 동안 {N:,}{u} 넘게 줄어든 첫 시각', n, '', f'{N}|{W}', first(dv <= -N, g, np.ones(ND, bool))); put('c', f'{n} 최근 {W}분 동안 {N:,}{u} 넘게 늘어난 첫 시각', n, '', f'{N}|{W}', first(dv >= N, g, np.ones(ND, bool)))
EVT = {(nm, dd): [np.array([T.t(e['t']) - F.m0 for e in T.events(T.di[d], dd / 100)], int) if d in T.di else np.array([], int) for d in DS] for nm, T in TG.items() for dd in (0.3, 0.5, 1.0)}
for n in NAMES:                                                                # (d)
    g_, u, kind, ths, w = ME[n]; lo, hi = states(n); v = V[n]; d10 = np.full_like(v, np.nan); d10[:, 10:] = v[:, 10:] - v[:, :-10]; sts = [(lo, w[0]), (hi, w[1]), (d10 < 0, '최근 10분 줄어듦'), (d10 > 0, '최근 10분 늘어남')]
    if kind == 'cum' and ths:
        mid = ths[len(ths) // 2 - (1 if len(ths) % 2 == 0 else 0)]; rmx, rmn = RUN[n]; fin = np.isfinite(v); sts += [(fin & (rmx - v >= mid), f'그날 최고에서 {mid:,}{u} 넘게 줄어 있음'), (fin & (v - rmn >= mid), f'그날 최저에서 {mid:,}{u} 넘게 늘어 있음')]
    for dd in (0.3, 0.5, 1.0):
        for st, word in sts:
            sg = {}
            for nm in TG:
                o = np.full(ND, -1)
                for k_, js in enumerate(EVT[nm, dd]):
                    js = js[(js >= JLO + 1) & (js <= JEND)]; hit = js[st[k_, js]] if len(js) else js
                    if len(hit): o[k_] = hit[0]
                sg[nm] = o
            put('d', f'그날 고가에서 {dd}% 꺾인 때 {n} {word}(그날 첫 번)', n, '', f'{dd}', sg['선물'], sg['삼성전자'])
for a_ in range(len(NAMES)):                                                   # (e)
    for b_ in range(a_ + 1, len(NAMES)):
        na, nb = NAMES[a_], NAMES[b_]; sa, sb = states(na), states(nb)
        for T_ in TIMES:
            j = ix(T_) - 1
            for p_ in (0, 1):
                for q_ in (0, 1): put('e', f'{hm(T_)}에 {na} {ME[na][4][p_]} + {nb} {ME[nb][4][q_]}', na, nb, hm(T_), np.where(sa[p_][:, j] & sb[q_][:, j], j, -1))
MT = pd.DataFrame(META); NR = len(MT); SIG = {k: np.vstack(v) for k, v in SIG.items()}; log('규칙', NR, MT.family.value_counts().to_dict())

# ───────── 모든 칸 계산 + 날짜 바꿔치기 ─────────
DAYIX = np.arange(ND)[None, :]


def take(RTt, sig):
    R = RTt[DAYIX, np.where(sig >= 0, sig, 0)]; R[sig < 0] = np.nan; return R       # 규칙 × 날 × 나오기


def tstat(R):
    n = np.isfinite(R).sum(1); m = np.nansum(R, 1) / np.maximum(n, 1); sd = np.sqrt(np.nansum((R - m[:, None, :]) ** 2, 1) / np.maximum(n - 1, 1)); t = np.where((n >= 2) & (sd > 0), m / np.maximum(sd, 1e-12) * np.sqrt(n), 0.0); return n, m, t


import warnings; warnings.filterwarnings('ignore')
OBS = {}
for nm in TG:
    R = take(RT[nm], SIG[nm]); n, m, t = tstat(R); Bx = BASE[nm][np.where(SIG[nm] >= 0, SIG[nm], 0)]; X = R - Bx; win = (R > 0).sum(1); mx = np.nanmax(np.where(np.isfinite(R), R, -np.inf), 1)
    wo = np.where(n >= 2, (np.nansum(R, 1) - mx) / np.maximum(n - 1, 1), np.nan); n1 = np.isfinite(R[:, H1]).sum(1); n2 = n - n1; m1 = np.nansum(R[:, H1], 1) / np.maximum(n1, 1); m2 = np.nansum(R[:, ~H1], 1) / np.maximum(n2, 1)
    OBS[nm] = dict(R=R, n=n, mean=m, t=t, x=np.nansum(X, 1) / np.maximum(n, 1), win=win, wo=wo, n1=n1, n2=n2, m1=np.where(n1 > 0, m1, np.nan), m2=np.where(n2 > 0, m2, np.nan), sum=np.nansum(R, 1), won=np.round(np.nansum(take(RW[nm], SIG[nm]), 1)).astype(np.int64), el=n >= 8, ge=np.zeros(n.shape, np.int32))
rng = np.random.default_rng(1224); MAXN = np.full(A.perms, -np.inf)
for p in range(A.perms):
    pm = rng.permutation(ND)
    for nm in TG:
        n, m, t = tstat(take(RT[nm][pm], SIG[nm])); o = OBS[nm]; o['ge'] += (t >= o['t']) & (n >= 8); e = n >= 8
        if e.any(): MAXN[p] = max(MAXN[p], float(t[e].max()))
log('날짜 바꿔치기', A.perms, '번 · 우연의 최댓값 분위(50·90·95%)', [r4(v) for v in np.quantile(MAXN, [0.5, 0.9, 0.95])])
rows = []
for nm in TG:
    o = OBS[nm]
    for k in range(NM):
        D = MT.copy(); D.insert(0, 'target', nm); D['rid'] = np.arange(NR); D['exit'] = MODES[k % 5]; D['stop'] = '있음' if k >= 5 else '없음'
        for c, a in (('n', o['n'][:, k]), ('win', o['win'][:, k]), ('mean', o['mean'][:, k]), ('sum', o['sum'][:, k]), ('won', o['won'][:, k]), ('mean_wo_best', o['wo'][:, k]), ('x_mean', o['x'][:, k]), ('n_first', o['n1'][:, k]), ('mean_first', o['m1'][:, k]),
                     ('n_second', o['n2'][:, k]), ('mean_second', o['m2'][:, k]), ('t', o['t'][:, k]), ('p_perm', (1 + o['ge'][:, k]) / (A.perms + 1)), ('elig', o['el'][:, k])): D[c] = a
        rows.append(D[D.n > 0])
ALL = pd.concat(rows, ignore_index=True); ALL['win_rate'] = ALL.win / ALL.n * 100; ALL['fw_p'] = [(1 + int((MAXN >= t).sum())) / (A.perms + 1) if e else np.nan for t, e in zip(ALL.t, ALL.elig)]
core = ALL.elig & (ALL['mean'] > 0) & (ALL.mean_wo_best > 0) & (ALL.win_rate >= 60) & (ALL.x_mean > 0) & (ALL.mean_first > 0) & (ALL.mean_second > 0)
ALL['pass'] = core & (ALL.fw_p <= 0.10); ALL['cand'] = core & ~ALL['pass'] & (ALL.p_perm <= 0.05); ALL['core'] = core
for c in ('mean', 'sum', 'mean_wo_best', 'x_mean', 'mean_first', 'mean_second', 't', 'win_rate'): ALL[c] = ALL[c].astype(float).round(4)
ALL['p_perm'] = ALL.p_perm.round(4); ALL['fw_p'] = ALL.fw_p.round(4); ALL.to_csv(f'{A.out}/x7_rules_all.csv.gz', index=False, encoding='utf-8-sig', compression='gzip')
EL = ALL[ALL.elig]; keep = pd.concat([EL[EL['pass'] | EL.cand], EL.sort_values('t', ascending=False).groupby('target').head(300), EL[EL.core].sort_values('mean', ascending=False).groupby('target').head(150)]).drop_duplicates(['target', 'rid', 'exit', 'stop'])
keep.sort_values(['target', 't'], ascending=[True, False]).to_csv(f'{A.out}/x7_top.csv', index=False, encoding='utf-8-sig')
fam = []
for (nm, f_, ex, stp), g in ALL.groupby(['target', 'family', 'exit', 'stop']):
    e = g[g.elig]; fam.append(dict(target=nm, family=FAM[f_], exit=ex, stop=stp, rules=int(MT.family.eq(f_).sum()), with_trades=len(g), eligible=len(e), mean_pos_share=r4((e['mean'] > 0).mean() * 100) if len(e) else None, mean_median=r4(e['mean'].median()) if len(e) else None,
                                x_pos_share=r4((e.x_mean > 0).mean() * 100) if len(e) else None, core=int(e.core.sum()), cand=int(e.cand.sum()), passed=int(e['pass'].sum()), t_max=r4(e.t.max()) if len(e) else None, p_perm_min=r4(e.p_perm.min()) if len(e) else None))
pd.DataFrame(fam).to_csv(f'{A.out}/x7_family.csv', index=False, encoding='utf-8-sig')
# 날짜별 거래: 통과·후보 + 대상마다 t 상위 30 + 앞 조사 규칙
old = MT.index[(MT.rule == '10:00에 선물 외국인 순매도') | (MT.rule == '선물 외국인 누적이 그날 최고에서 500계약 줄어든 첫 시각(09:15부터)') | (MT.rule == '선물 외국인 누적이 그날 최고에서 500계약 줄어든 첫 시각(10:00부터)')].tolist()
pick = pd.concat([EL[EL['pass'] | EL.cand], EL[(EL.exit == '마감') & (EL.stop == '없음')].sort_values('t', ascending=False).groupby('target').head(30), ALL[ALL.rid.isin(old) & (ALL.exit == '마감') & (ALL.stop == '없음')]]).drop_duplicates(['target', 'rid', 'exit', 'stop'])
rd = []
for r in pick.itertuples():
    k = MODES.index(r.exit) + (5 if r.stop == '있음' else 0); sg = SIG[r.target][r.rid]; T = TG[r.target]
    for n_, d in enumerate(DS):
        if sg[n_] < 0 or not np.isfinite(RT[r.target][n_, sg[n_], k]): continue
        rd.append(dict(target=r.target, rid=r.rid, rule=r.rule, exit=r.exit, stop=r.stop, date=d, signal_t=hm(AX[sg[n_]] + 1), entry_t=hm(max(AX[sg[n_]] + 2, T.m0)), entry=r4(EP[r.target][n_, sg[n_]]), net=r4(RT[r.target][n_, sg[n_], k]), pnl_won=int(round(RW[r.target][n_, sg[n_], k])), base_same_min=r4(BASE[r.target][sg[n_], k])))
pd.DataFrame(rd).to_csv(f'{A.out}/x7_rule_days.csv', index=False, encoding='utf-8-sig')

# ───────── 기록이 10일이 안 되는 자료(판정 없이 횟수만): 삼성전자 세력·호가, 선물 호가·체결 원문 ─────────
SH = {}; SHME = {}


def shput(name, src, d, arr, kind, words): SH.setdefault(name, {})[d] = arr; SHME[name] = (src, kind, words)


for f in sorted(glob.glob(f'{A.sd}/d/????-??-??.json.gz')):
    d = os.path.basename(f)[:10]
    if d > A.last or d not in F.di: continue
    j = json.load(gzip.open(f, 'rt', encoding='utf-8')); b = pd.DataFrame(j['bars'], columns=j['cols']); b = b[(b.m >= 540) & (b.m <= 920)]; mm = (b.m - F.m0).to_numpy(int)
    def ax(v, cum):
        o = np.full(NX, np.nan); o[mm] = np.cumsum(np.nan_to_num(v)) if cum else v; return pd.Series(o).ffill().to_numpy() if cum else o
    shput('삼성전자 세력 매수힘−매도힘(누적)', '삼성전자 분석창 하루치', d, ax((b.big_b - b.big_s).to_numpy(float), True), 'cum', ('세력 매도힘이 더 큼', '세력 매수힘이 더 큼'))
    shput('삼성전자 매수 체결−매도 체결(누적)', '삼성전자 분석창 하루치', d, ax((b.bv - b.sv).to_numpy(float), True), 'cum', ('매도 체결이 더 많음', '매수 체결이 더 많음'))
    shput('삼성전자 입출강도(10분 평균)', '삼성전자 분석창 하루치', d, roll(ax(b.fl.to_numpy(float), False)), 'lvl', ('45% 이하', '55% 이상')); shput('삼성전자 체결강도(10분 평균)', '삼성전자 분석창 하루치', d, roll(ax(b.tr.to_numpy(float), False)), 'lvl', ('45% 이하', '55% 이상'))
for f in sorted(glob.glob(f'{A.sbook}/????-??-??_book.parquet')):
    d = os.path.basename(f)[:10]
    if d > A.last or d not in F.di: continue
    b = pd.read_parquet(f); b = b[(b.t >= 540 * 60) & (b.t < 921 * 60) & (b.tot_ask + b.tot_bid > 0)]; mi = (b.t // 60 - F.m0).to_numpy(int)
    a5 = b[[f'aq{i}' for i in range(1, 6)]].sum(axis=1).to_numpy(float); b5 = b[[f'bq{i}' for i in range(1, 6)]].sum(axis=1).to_numpy(float); tot = (b.tot_bid / (b.tot_bid + b.tot_ask)).to_numpy(float)
    for nm, v in (('삼성전자 호가 총잔량 매수 비중(10분 평균)', tot), ('삼성전자 5호가 잔량 매수 비중(10분 평균)', np.where(a5 + b5 > 0, b5 / np.maximum(a5 + b5, 1), np.nan))):
        o = np.full(NX, np.nan); g = pd.Series(v).groupby(mi).mean(); o[g.index.to_numpy(int)] = g.to_numpy(); shput(nm, '삼성전자 호가 기록', d, roll(o), 'lvl', ('매도 잔량 우위(45% 이하)', '매수 잔량 우위(55% 이상)'))
FXD = {}
for f in sorted(glob.glob(f'{A.fx}/fx_????-??-??_1*_??.csv.gz')):
    d = os.path.basename(f)[3:13]; hh = int(os.path.basename(f).split('_')[-1][:2])
    if d > A.last or d not in F.di or not (8 <= hh <= 15): continue
    Q = FXD.setdefault(d, dict(tot={}, five={}, q=None, lp=None, dr=1, cum=-1.0, big={}, all={}))
    with gzip.open(f, 'rt', encoding='utf-8', errors='replace') as fh:
        for ln in fh:
            i = ln.find(','); tr = ln[i + 1:i + 9]
            if tr not in ('H0IFASP0', 'H0IFCNT0') or ln[i + 10:i + 13] != 'A01': continue
            r = ln[i + 10:].rstrip('\n').split('^'); t = r[1]; s = int(t[:2]) * 3600 + int(t[2:4]) * 60 + int(t[4:6])
            if tr[4:] == 'ASP0':
                if len(r) < 36: continue
                ta, tb = float(r[34]), float(r[35]); a5 = sum(map(float, r[22:27])); b5 = sum(map(float, r[27:32]))
                if ta + tb > 0: Q['tot'].setdefault(s // 60, []).append(tb / (tb + ta))
                if a5 + b5 > 0: Q['five'].setdefault(s // 60, []).append(b5 / (b5 + a5))
                Q['q'] = (float(r[2]), float(r[7]))
            else:
                if len(r) < 11: continue
                p, v, cv = float(r[5]), float(r[9]), float(r[10])
                if cv <= Q['cum']: continue                                    # 겹치는 토막은 누적 거래량으로 거름
                Q['cum'] = cv; q = Q['q']
                if q and p >= q[0] - 1e-9: k = 1
                elif q and p <= q[1] + 1e-9: k = -1
                elif Q['lp'] is not None and p != Q['lp']: k = 1 if p > Q['lp'] else -1
                else: k = Q['dr']
                Q['dr'] = k; Q['lp'] = p; Q['all'][s // 60] = Q['all'].get(s // 60, 0) + k * v
                if v >= 10: Q['big'][s // 60] = Q['big'].get(s // 60, 0) + k * v
for d, Q in FXD.items():
    def mk(dic, cum):
        o = np.full(NX, np.nan) if not cum else np.zeros(NX)
        for m_, v in dic.items():
            if F.m0 <= m_ <= F.mc: o[m_ - F.m0] = (np.mean(v) if not cum else v)
        return np.cumsum(o) if cum else o
    if len(Q['tot']) < 200: continue
    shput('선물 호가 총잔량 매수 비중(10분 평균)', '선물 호가·체결 원문', d, roll(mk(Q['tot'], False)), 'lvl', ('매도 잔량 우위(45% 이하)', '매수 잔량 우위(55% 이상)')); shput('선물 5호가 잔량 매수 비중(10분 평균)', '선물 호가·체결 원문', d, roll(mk(Q['five'], False)), 'lvl', ('매도 잔량 우위(45% 이하)', '매수 잔량 우위(55% 이상)'))
    shput('선물 큰 체결(한 번에 10계약 이상) 매수−매도(누적)', '선물 호가·체결 원문', d, mk(Q['big'], True), 'cum', ('큰 매도 체결이 더 많음', '큰 매수 체결이 더 많음')); shput('선물 체결 매수−매도(원문, 누적)', '선물 호가·체결 원문', d, mk(Q['all'], True), 'cum', ('매도 체결이 더 많음', '매수 체결이 더 많음'))
srows = []; DSI = {d: n for n, d in enumerate(DS)}
for name, dd in SH.items():
    src, kind, w = SHME[name]; ds = [d for d in sorted(dd) if d in DSI]; tgts = ['삼성전자'] if name.startswith('삼성전자') else ['선물', '삼성전자']
    for T_ in TIMES:
        j = ix(T_) - 1
        for s_, word in ((0, w[0]), (1, w[1])):
            hit = [d for d in ds if np.isfinite(dd[d][j]) and ((dd[d][j] <= 0.45 if s_ == 0 else dd[d][j] >= 0.55) if kind == 'lvl' else (dd[d][j] < 0 if s_ == 0 else dd[d][j] > 0))]
            for nm in tgts:
                r0 = np.array([RT[nm][DSI[d], j, 0] for d in hit]); r2 = np.array([RT[nm][DSI[d], j, 2] for d in hit]); b0 = np.array([RT[nm][DSI[d], j, 0] for d in ds]); ok = np.isfinite(r0)
                srows.append(dict(source=src, measure=name, days=len(ds), first=ds[0] if ds else None, rule=f'{hm(T_)}에 {word}', target=nm, n=int(ok.sum()), win=int((r0[ok] > 0).sum()), mean_close=r4(r0[ok].mean()) if ok.any() else None, sum_close=r4(r0[ok].sum()) if ok.any() else None,
                                  mean_120=r4(np.nanmean(r2)) if np.isfinite(r2).any() else None, all_days_mean_close=r4(np.nanmean(b0)) if np.isfinite(b0).any() else None, dates=' '.join(d[5:] for d, o_ in zip(hit, ok) if o_)))
pd.DataFrame(srows).to_csv(f'{A.out}/x7_short.csv', index=False, encoding='utf-8-sig')
shcov = [dict(measure=n, source=SHME[n][0], days=len([d for d in dd if d in DSI]), first=min(dd), last=max(dd)) for n, dd in SH.items()]; pd.DataFrame(shcov).to_csv(f'{A.out}/x7_short_coverage.csv', index=False, encoding='utf-8-sig')
SUM = dict(made=time.strftime('%Y-%m-%d %H:%M:%S'), last=A.last, days=DS, n_days=ND, rules=NR, by_family=MT.family.value_counts().to_dict(), measures=len(NAMES), cells=int(NR * NM * 2), cells_with_trades=len(ALL), eligible=int(ALL.elig.sum()),
           core=int(ALL.core.sum()), cand=int(ALL.cand.sum()), passed=int(ALL['pass'].sum()), perms=A.perms, maxnull_q=[r4(v) for v in np.quantile(MAXN, [0.5, 0.9, 0.95])], maxnull=[round(float(v), 3) for v in np.sort(MAXN)], t_max=r4(EL.t.max()), fw_p_min=r4(EL.fw_p.min()),
           by_target={nm: dict(eligible=int((EL.target == nm).sum()), core=int(EL[EL.target == nm].core.sum()), cand=int(EL[EL.target == nm].cand.sum()), passed=int(EL[EL.target == nm]['pass'].sum()), t_max=r4(EL[EL.target == nm].t.max()), fw_p_min=r4(EL[EL.target == nm].fw_p.min())) for nm in TG},
           short_measures=len(SH), short_rows=len(srows), versions=dict(python=sys.version.split()[0], pandas=pd.__version__, numpy=np.__version__))
json.dump(SUM, open(f'{A.out}/x7_summary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1); log('끝', json.dumps({k: SUM[k] for k in ('n_days', 'rules', 'cells', 'cells_with_trades', 'eligible', 'core', 'cand', 'passed', 't_max', 'fw_p_min', 'short_measures')}, ensure_ascii=False))

# -*- coding: utf-8 -*-
"""방어 종목 선정 기준 평가 (2026-12-24) — 지금 세 명단의 '조건 + 점수식'이 목표(안전 · 수익률 · 코스피에 덜 휘둘림)를 이뤘는지 시험

qv.py(식을 고를 때 쓴 검증)와 다른 점
  · 순위상관만이 아니라 실제로 화면에 나오는 '상위 100종목'(20·30·50도)을 같은 금액으로 샀을 때의 결과를 잰다.
  · PBR·배당·외국인 보유율·상장주식수를 기준일 그날 단면(raw/snapq)으로 넣는다. qv.py 는 최대 14개월 앞선 단면을 썼다.
  · 코스피 7% 이상 급락 22번: 고점일까지의 자료로만 뽑아 저점까지 결과를 본다.
  · 점수식 항목을 하나씩 빼 보고, 무작위로 만든 식 1,000개와 견준다.
  · 조건(성장 조건, 회전율 하위 20% 제외, 시가총액)을 바꿔 본다.
모든 점수는 기준일까지의 자료만 쓴다. 수익률은 KRX 수정 등락률(배당 제외), 거래가 멈춘 뒤는 마지막 값으로 둔다.
결과: qv_out/crit/*.json, *.csv
"""
import os, sys, json, math, time
import numpy as np, pandas as pd
import warnings; warnings.filterwarnings('ignore')
ROOT = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, ROOT)
import qv as Q
RAW = Q.RAW; OUT = os.path.join(ROOT, 'qv_out', 'crit'); os.makedirs(OUT, exist_ok=True)
T0 = time.time(); LOG = []
QF = json.load(open(os.path.join(ROOT, 'ref', 'qv_formula.json')))
LST = ('st', 'sc', 'd1'); KEYS = {k: QF[k]['keys'] for k in LST}; LAB = {'st': '안정 관찰', 'sc': '점수 순위', 'd1': '방어 1번'}
CAND = [k for k, _, _ in Q.CAND]; HI = {k: hi for k, hi, _ in Q.CAND}; NMK = {k: nm for k, _, nm in Q.CAND}
RND = int(os.environ.get('CRIT_RANDOM', '1000'))
VAR = {'d1_nogrow': ('d1', 'd1_nogrow'), 'd1_2y': ('d1', 'd1_2y'), 'd1_ytd': ('d1', 'd1_ytd'), 'd1_1y': ('d1', 'd1_1y'), 'd1_26w': ('d1', 'd1_26w'), 'st_1y': ('st', 'st_1y'), 'sc_1y': ('sc', 'sc_1y'), 'st_noturn': ('st', 'st_noturn')}


def log(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.append(s)


def save(name, obj):
    json.dump(obj, open(os.path.join(OUT, name + '.json'), 'w'), ensure_ascii=False, indent=1, default=lambda x: None if pd.isna(x) else float(x))


# ───────── 자료
def merged_snaps(kind):
    S = Q.snaps(kind); d = os.path.join(RAW, 'snapq')
    if os.path.isdir(d):
        add = {}
        for f in os.listdir(d):
            k, m, t = f[:-7].split('_')
            if k == kind: add.setdefault(pd.Timestamp(t), []).append(os.path.join(d, f))
        S.update({t: fs for t, fs in add.items() if len(fs) == 2})
    return dict(sorted(S.items()))


def load_dart():
    D, _ = Q.load_dart(); n = 0
    for f in ('dart_fill.csv.gz', 'dart_fill2.csv.gz'):
        p = os.path.join(RAW, f)
        if not os.path.exists(p): continue
        x = pd.read_csv(p, dtype=str); x = x[x.kind == 'op'].assign(_p=lambda d: (d.fs_div != 'CFS').astype(int)).sort_values('_p')
        for col, dy in (('thstrm_amount', 0), ('frmtrm_amount', 1), ('bfefrmtrm_amount', 2)):
            if col not in x: continue
            for c, y, v in zip(x.stock_code, x.bsns_year, Q.num(x[col])):
                k = (c, int(y) - dy, 'op')
                if pd.notna(v) and k not in D: D[k] = float(v); n += 1
    log('DART: 전체 재무제표로 채운 값', n)
    return D


def pick_cols(U, k):
    x = U[k].astype(float) if k in U else pd.Series(np.nan, index=U.index)
    return x.where(x > 0, 99) if k == 'pbr' else x


def pctl(U, keys):
    return np.column_stack([Q.pct(pick_cols(U, k) if HI[k] else -pick_cols(U, k)).values for k in keys])


def order(s):
    return np.argsort(-np.asarray(s, float), kind='stable')


# ───────── 묶음(포트폴리오) 결과
def port(cum, idx, k):
    """cum: (T+1, n) 누적(1에서 시작), idx: 고른 종목 열 번호, k: 코스피 주간 등락률 (T,)"""
    P = cum[:, idx].mean(1); w = P[1:] / P[:-1] - 1; T = len(k)
    up, dn = k > 0, k < 0
    end = cum[-1, idx]; mdd1 = (cum[:, idx] / np.maximum.accumulate(cum[:, idx], 0) - 1).min(0); kr = np.prod(1 + k) - 1
    return dict(n=len(idx), ret=P[-1] - 1, mdd=(P / np.maximum.accumulate(P) - 1).min(), beta=np.cov(w, k)[0, 1] / np.var(k, ddof=1) if T > 5 else np.nan,
                vol=w.std(ddof=1) * math.sqrt(52), up=w[up].mean() / k[up].mean() if up.any() else np.nan, dn=w[dn].mean() / k[dn].mean() if dn.any() else np.nan,
                i_med=np.median(end) - 1, i_mdd=mdd1.mean(), i_pos=(end > 1).mean(), i_beat=(end - 1 > kr).mean(), i_loss30=(end < 0.7).mean())


def kospi(k):
    P = np.r_[1, np.cumprod(1 + k)]
    return dict(ret=P[-1] - 1, mdd=(P / np.maximum.accumulate(P) - 1).min(), vol=k.std(ddof=1) * math.sqrt(52))


def mean_of(rows):
    d = pd.DataFrame(rows); return {c: float(d[c].mean()) for c in d.columns if d[c].dtype != object}


def main():
    W = Q.load_weekly(); R, C, V, NM, MK = W; IX = Q.load_index(R.index)
    S = {k: merged_snaps(k) for k in ('CAP', 'FUND', 'FR', 'SHORT', 'SECT')}; D = load_dart()
    log('주간', R.shape, R.index[0].date(), '~', R.index[-1].date(), '· 단면', {k: len(v) for k, v in S.items()}, f'{time.time() - T0:.0f}초')

    HOLD = []
    def build(i, cut=None):
        """기준 주 i. cut 이 있으면 단면은 그날(급락 고점일) 이전 것을 쓴다."""
        SS = S
        if cut is not None:   # 급락 고점일: 주간 자료는 그 전 주말까지, 단면은 고점일 그날 것
            SS = {k: {R.index[i]: v[[x for x in v if x <= cut][-1]]} for k, v in S.items()}; HOLD.append(SS)   # (qv.snap_at 이 dict 의 id 로 기억하므로 붙들어 둔다)
        F = Q.features(i, W, IX, SS['CAP'], SS['FUND'], SS['FR'], SS['SHORT'], SS['SECT'], D)
        U = Q.universes(F); nm = F['name'].astype(str)
        base = ~nm.str.contains(Q.EXCL); pf = pd.Series(Q.is_pref(F.index), index=F.index)
        U['all'] = base & ~pf & (F.mcap >= 1e11) & (F.nobs52 >= 40)
        # 조건 바꿔 보기용
        st0 = base & ~pf & (F.mcap >= 1e11) & (F.nobs104 >= 50) & (F.zero13 < 4) & (F.crash_n >= 5) & F.vol1y.notna() & F.beta2y.notna()
        A = U['sc']
        U['st_noturn'] = st0; U['st_5000'] = U['st'] & (F.mcap >= 5e11); U['d1_nogrow'] = A; U['d1_ytd'] = A & (F.ytd > 0)
        r26 = np.nanprod(R.iloc[i - 25:i + 1].reindex(columns=F.index).values + 1, axis=0) - 1
        U['d1_1y'] = A & (F.ret1y > 0); U['d1_26w'] = A & (r26 > 0); U['st_1y'] = U['st'] & (F.ret1y > 0); U['sc_1y'] = A & (F.ret1y > 0)
        U['d1_2y'] = A & (F.ret2y >= 0.30); U['sc_1000'] = A & (F.mcap >= 1e11); U['sc_tv10'] = A & (F.tv20 >= 1e9); U['sc_nopref'] = A & ~pf
        return F, U

    # 기준일
    anc = []
    for q in pd.date_range('2018-03-31', '2026-09-30', freq='QE'):
        i = int(R.index.searchsorted(q, side='right')) - 1
        if i >= 103: anc.append(i)
    DATA = {}
    for i in anc:
        t = R.index[i]; F, U = build(i); fr = R.iloc[i + 1:i + 53].reindex(columns=F.index).values; k = IX['kospi'].iloc[i + 1:i + 53].values
        cum = np.vstack([np.ones(fr.shape[1]), np.cumprod(1 + np.nan_to_num(fr), axis=0)])
        O, kret = Q.outcomes(i, R, IX)
        snap_age = (t - [x for x in S['FUND'] if x <= t][-1]).days
        DATA[t] = dict(i=i, F=F, U={n: np.where(m.reindex(F.index).fillna(False).values)[0] for n, m in U.items()}, cum=cum, k=k, O=O.reindex(F.index), wk=len(k), nobs=(~np.isnan(fr)).sum(0), age=snap_age)
        log('기준일', t.date(), f'다음 {len(k)}주 코스피 {(np.prod(1 + k) - 1) * 100:+.1f}%', {n: len(DATA[t]['U'][n]) for n in LST + ('all',)}, '단면 나이', snap_age, '일', f'{time.time() - T0:.0f}초')
    FULL = [t for t in DATA if DATA[t]['wk'] == 52 and t < pd.Timestamp('2025-10-01')]; DES = [t for t in FULL if t.year <= 2021]; CHK = [t for t in FULL if t.year >= 2022]
    LATE = [t for t in DATA if t > pd.Timestamp('2025-10-01')]; Q3 = [t for t in FULL if t.month in (9, 10)]
    GRP = {'check': CHK, 'design': DES, 'all': FULL}
    log('기준일 묶음', {k: len(v) for k, v in GRP.items()}, '늦은 기준일', [str(t.date()) for t in LATE], '겹치지 않는 3분기 말', len(Q3))
    # 대상별 백분위 미리 계산
    PC = {}
    for t, d in DATA.items():
        for u in LST + ('st_noturn', 'st_5000', 'd1_nogrow', 'd1_ytd', 'd1_2y', 'd1_1y', 'd1_26w', 'st_1y', 'sc_1y', 'sc_1000', 'sc_tv10', 'sc_nopref'):
            ix = d['U'][u]; PC[(t, u)] = pctl(d['F'].iloc[ix], CAND) if len(ix) else np.zeros((0, len(CAND)))
    J = {k: n for n, k in enumerate(CAND)}
    def score(t, u, keys): return PC[(t, u)][:, [J[k] for k in keys]].mean(1)
    def top(t, u, keys, N, keep=None):
        ix = DATA[t]['U'][u]; s = score(t, u, keys)
        if keep is not None: m = keep(DATA[t]['F'].iloc[ix]); ix, s = ix[m], s[m]
        return ix[order(s)[:N]]
    def run(t, idx): d = DATA[t]; return port(d['cum'], idx, d['k'])

    # 1) 평점(qv.py 와 같은 채점, 기준일 그날 단면)
    OR = {}
    def rank_nan(x):
        ok = ~np.isnan(x); r = np.full(len(x), np.nan); r[ok] = pd.Series(x[ok]).rank().values; return r
    for t in FULL:
        for u in LST:
            ix = DATA[t]['U'][u]; o = DATA[t]['O'].iloc[ix]; OR[(t, u)] = np.column_stack([o.fwd_mdd.values, o.fwd_ex.values, -o.fwd_beta.values])
    def ic3(t, u, s):
        Y = OR[(t, u)]; out = []
        for j in range(3):
            ok = ~np.isnan(Y[:, j]); a = pd.Series(s[ok]).rank().values; b = pd.Series(Y[ok, j]).rank().values
            out.append(np.corrcoef(a, b)[0, 1] if ok.sum() >= 20 and a.std() > 0 else np.nan)
        return out
    def rating(anchors, u, sfn, capr=0.15):
        P = []
        for t in anchors:
            if len(DATA[t]['U'][u]) < 30: continue
            P.append(ic3(t, u, sfn(t)) + [np.prod(1 + DATA[t]['k']) - 1])
        P = np.array(P, float); m = np.nanmean(P[:, :3], axis=0)
        safe, ret, ind = 30 * min(1, max(0, m[0] / .40)), 30 * min(1, max(0, m[1] / capr)), 20 * min(1, max(0, m[2] / .40))
        sh = [float((P[g][:, :3] > 0).mean()) for g in (P[:, 3] > 0, P[:, 3] <= 0) if g.any()]
        return dict(total=round(safe + ret + ind + 20 * min(sh), 1), safe=round(safe, 1), ret=round(ret, 1), ind=round(ind, 1), cons=round(20 * min(sh), 1),
                    ic_safe=round(m[0], 3), ic_ret=round(m[1], 3), ic_ind=round(m[2], 3), n=len(P))
    RT = {u: {g: rating(a, u, lambda t, u=u: score(t, u, KEYS[u])) for g, a in GRP.items()} for u in LST}
    for vn, (u0, uu) in VAR.items():       # 조건만 바꾼 명단의 평점(점수식은 그대로, 대상 안의 순서를 잰다)
        for t in FULL:
            ix = DATA[t]['U'][uu]; o = DATA[t]['O'].iloc[ix]; OR[(t, uu)] = np.column_stack([o.fwd_mdd.values, o.fwd_ex.values, -o.fwd_beta.values])
        RT[vn] = {g: rating(a, uu, lambda t, uu=uu, u0=u0: score(t, uu, KEYS[u0])) for g, a in GRP.items()}
    save('rating', RT); log('평점(조건만 바꿈)', {v: RT[v]['check']['total'] for v in VAR})
    for u in LST: log('평점', LAB[u], {g: RT[u][g]['total'] for g in GRP}, RT[u]['check'])

    # 2) 상위 N종목 결과
    per = []; RES = {}
    for u in LST:
        for N in (20, 30, 50, 100):
            for t in DATA:
                idx = top(t, u, KEYS[u], N)
                if len(idx) == 0: continue
                per.append(dict(list=u, N=N, anchor=str(t.date()), weeks=DATA[t]['wk'], n_univ=len(DATA[t]['U'][u]), **run(t, idx)))
    for vn, (u, uu) in VAR.items():        # 조건만 바꾼 명단(점수식은 그대로)
        for N in (20, 30, 100):
            for t in DATA:
                idx = top(t, uu, KEYS[u], N)
                if len(idx): per.append(dict(list=vn, N=N, anchor=str(t.date()), weeks=DATA[t]['wk'], n_univ=len(DATA[t]['U'][uu]), **run(t, idx)))
    for t in DATA:                         # 앞 조건 100종목을 남기고 새 조건 100종목을 더한 명단(2026-12-24 실제 적용한 꼴)
        idx = np.union1d(top(t, 'd1', KEYS['d1'], 100), top(t, 'd1_1y', KEYS['d1'], 100))
        per.append(dict(list='d1_union', N=100, anchor=str(t.date()), weeks=DATA[t]['wk'], n_univ=len(DATA[t]['U']['d1_1y']), **run(t, idx)))
    for nm, u in (('univ_st', 'st'), ('univ_sc', 'sc'), ('univ_d1', 'd1'), ('all', 'all')):
        for t in DATA: per.append(dict(list=nm, N=0, anchor=str(t.date()), weeks=DATA[t]['wk'], n_univ=len(DATA[t]['U'][u]), **run(t, DATA[t]['U'][u])))
    for t in DATA:
        k = DATA[t]['k']; kp = kospi(k)
        P = 0.5 + 0.5 * np.r_[1, np.cumprod(1 + k)]        # 코스피 절반·현금 절반(현금 이자 0)
        per.append(dict(list='kospi', N=0, anchor=str(t.date()), weeks=DATA[t]['wk'], n_univ=0, n=1, beta=1, up=1, dn=1, **kp))
        per.append(dict(list='half', N=0, anchor=str(t.date()), weeks=DATA[t]['wk'], n_univ=0, n=1, ret=P[-1] - 1, mdd=(P / np.maximum.accumulate(P) - 1).min(), beta=.5, up=.5, dn=.5))
    per = pd.DataFrame(per); per.to_csv(os.path.join(OUT, 'per_anchor.csv'), index=False)
    dt = pd.to_datetime(per.anchor); g_of = {'check': set(CHK), 'design': set(DES), 'all': set(FULL), 'q3': set(Q3)}
    for g, a in g_of.items():
        x = per[dt.isin(a)]; RES[g] = {f'{l}_{n}': {c: round(float(v), 4) for c, v in y[['n', 'ret', 'mdd', 'beta', 'vol', 'up', 'dn', 'i_med', 'i_mdd', 'i_pos', 'i_beat', 'i_loss30', 'n_univ']].mean().items()} for (l, n), y in x.groupby(['list', 'N'])}
    save('topn', RES)
    for g in ('check', 'design'):
        log(g, {k: (round(v['ret'] * 100, 1), round(v['mdd'] * 100, 1), round(v['beta'], 2)) for k, v in RES[g].items() if k.endswith('_100') or k.endswith('_0')})

    # 3) 오른 해/내린 해, 이긴 횟수, 겹치지 않는 8년
    X = {l: per[(per.list == l) & (per.N == n)].set_index('anchor') for l, n in [('st', 100), ('sc', 100), ('d1', 100), ('all', 0), ('kospi', 0), ('half', 0), ('d1_union', 100)] + [(v, 100) for v in VAR]}
    WIN = {}
    for g, a in {**GRP, 'q3': Q3}.items():
        ks = [str(t.date()) for t in a]; K = X['kospi'].loc[ks]; AL = X['all'].loc[ks]; o = {'n': len(ks), 'n_up': int((K.ret > 0).sum())}
        for u in LST + tuple(VAR) + ('d1_union',):
            Y = X[u].loc[ks]; up = K.ret > 0
            o[u] = dict(beat_kospi=int((Y.ret > K.ret).sum()), beat_all=int((Y.ret > AL.ret).sum()), mdd_kospi=int((Y.mdd > K.mdd).sum()), mdd_all=int((Y.mdd > AL.mdd).sum()), pos=int((Y.ret > 0).sum()),
                        up_ret=float(Y.ret[up].mean()), dn_ret=float(Y.ret[~up].mean()) if (~up).any() else None, up_beat=int((Y.ret > K.ret)[up].sum()), dn_beat=int((Y.ret > K.ret)[~up].sum()))
        o['kospi'] = dict(up_ret=float(K.ret[K.ret > 0].mean()), dn_ret=float(K.ret[K.ret <= 0].mean()) if (K.ret <= 0).any() else None)
        o['all_'] = dict(up_ret=float(AL.ret[K.ret > 0].mean()), dn_ret=float(AL.ret[K.ret <= 0].mean()) if (K.ret <= 0).any() else None)
        WIN[g] = o
    save('wins', WIN); log('이긴 횟수', json.dumps(WIN['q3'], ensure_ascii=False, default=float)[:600])

    # 4) 급락 22번: 고점일까지 자료로 뽑아 저점까지
    ep = pd.read_csv(os.path.join(ROOT, 'episodes.csv'), dtype={'peak': str, 'trough': str}); ep = ep[ep.peak >= '20180101']
    dix = Q.index_all(); dstr = pd.Index(dix.index.strftime('%Y%m%d')); rows = []
    def daily_mat(a, b):
        cols = []
        for d in [x for x in dstr if a < x <= b]:
            fs = [os.path.join(RAW, 'dailyall', f'{m}_{d}.csv.gz') for m in ('KOSPI', 'KOSDAQ')]
            if not all(os.path.exists(f) for f in fs): return None
            x = pd.concat([pd.read_csv(f, dtype={'티커': str}).drop_duplicates('티커').set_index('티커')['등락률'] for f in fs]); cols.append(pd.to_numeric(x[~x.index.duplicated()], errors='coerce').rename(d) / 100)
        return pd.concat(cols, axis=1)
    eps = [(r.peak, r.trough) for r in ep.itertuples()]
    last = dstr[-1]; tail = dix['kospi'][dix.index >= pd.Timestamp('20260923')]
    eps = [(a, tail.idxmin().strftime('%Y%m%d') if a == '20260923' else b) for a, b in eps]; EXTRA = [('20260923', last), ('20260622', last)]
    EPD = {}
    for a, b in eps + EXTRA:
        i = int(R.index.searchsorted(pd.Timestamp(a), side='right')) - 1
        if a not in EPD: EPD[a] = build(i, pd.Timestamp(a))
        F, U = EPD[a]; kr = float(dix.kospi[pd.Timestamp(b)] / dix.kospi[pd.Timestamp(a)] - 1); r = None
        a1 = dstr[dstr.searchsorted(a, side='right')]
        fs = [os.path.join(RAW, 'period', f'P_{m}_{a1}_{b}.csv.gz') for m in ('KOSPI', 'KOSDAQ')]
        if all(os.path.exists(f) for f in fs):
            x = pd.concat([pd.read_csv(f, dtype=str, index_col=0) for f in fs]); x.index = x.index.astype(str).str.zfill(6); r = pd.to_numeric(x[~x.index.duplicated()]['등락률'], errors='coerce') / 100
        else:
            M = daily_mat(a, b)
            if M is not None: r = (1 + M.fillna(0)).prod(axis=1) - 1
        if r is None: log('급락', a, b, '자료 없음'); continue
        row = dict(peak=a, trough=b, kospi=kr, extra=(a, b) in EXTRA); ra = r.reindex(F.index); al = ra[U['all'].reindex(F.index).fillna(False)]; row['all'] = al.mean(); row['all_n'] = int(al.notna().sum())
        for u in LST:
            UU = F[U[u].reindex(F.index).fillna(False)]; row[u + '_univ'] = len(UU)
            if len(UU) < 20: continue
            s = pctl(UU, KEYS[u]).mean(1); o_ = order(s)
            for N in (20, 100):
                y = ra.reindex(UU.index[o_[:N]]); row[f'{u}_{N}'] = y.mean(); row[f'{u}_{N}_beat'] = (y > kr).mean(); row[f'{u}_{N}_worst'] = y.min()
        for vn, (u, uu) in VAR.items():
            UU = F[U[uu].reindex(F.index).fillna(False)]; row[vn + '_univ'] = len(UU)
            if len(UU) < 20: continue
            o_ = order(pctl(UU, KEYS[u]).mean(1))
            for N in (20, 100): y = ra.reindex(UU.index[o_[:N]]); row[f'{vn}_{N}'] = y.mean(); row[f'{vn}_{N}_beat'] = (y > kr).mean()
        ix2 = [UU.index[order(pctl(UU, KEYS['d1']).mean(1))[:100]] for UU in (F[U[k].reindex(F.index).fillna(False)] for k in ('d1', 'd1_1y')) if len(UU) >= 20]
        y = ra.reindex(ix2[0].union(ix2[1]) if len(ix2) == 2 else ix2[0]); row['d1_union_100'] = y.mean(); row['d1_union_n'] = len(y); row['d1_union_100_beat'] = (y > kr).mean()
        rows.append(row)
    EP = pd.DataFrame(rows); EP.to_csv(os.path.join(OUT, 'crash22.csv'), index=False); E = EP[~EP.extra]
    log('급락', len(E), '번 평균: 코스피', round(E.kospi.mean() * 100, 1), '전체', round(E['all'].mean() * 100, 1), {u: (round(E[u + '_100'].mean() * 100, 1), int((E[u + '_100'] > E.kospi).sum()), int((E[u + '_100'] > E['all']).sum())) for u in LST})
    log('급락(조건 바꾼 명단)', {v: (round(E[v + '_100'].mean() * 100, 1), int((E[v + '_100'] > E.kospi).sum()), int((E[v + '_100'] > E['all']).sum())) for v in tuple(VAR) + ('d1_union',)})
    # 급락 두 번(올해) 일별 경로
    DP = {}
    for a, b in (('20260622', '20260730'), ('20260923', last)):
        M = daily_mat(a, b); F, U = EPD[a]
        if M is None: continue
        cum = (1 + M.reindex(F.index).fillna(0)).cumprod(axis=1); o = {'dates': [a] + list(M.columns), 'kospi': [1.0] + [float(dix.kospi[pd.Timestamp(d)] / dix.kospi[pd.Timestamp(a)]) for d in M.columns]}
        o['all'] = [1.0] + cum[U['all'].reindex(F.index).fillna(False)].mean().tolist()
        for u in LST:
            UU = F[U[u].reindex(F.index).fillna(False)]; o[u] = [1.0] + cum.loc[UU.index[order(pctl(UU, KEYS[u]).mean(1))[:100]]].mean().tolist()
        DP[a] = o
    save('crash_path', DP)

    # 5) 항목별 기여: 하나씩 빼기 / 하나만
    LOO = {}
    def stat(anchors, u, keys, N=100, keep=None, univ=None):
        uu = univ or u; rs = [run(t, top(t, uu, keys, N, keep)) for t in anchors if len(DATA[t]['U'][uu]) >= 20]; m = mean_of(rs); return {c: round(m[c], 4) for c in ('n', 'ret', 'mdd', 'beta', 'dn', 'up', 'i_mdd', 'i_med', 'i_beat')}
    for u in LST:
        LOO[u] = {'full': {g: {**stat(a, u, KEYS[u]), 'rating': rating(a, u, lambda t: score(t, u, KEYS[u]))['total']} for g, a in GRP.items()}}
        for k in KEYS[u]:
            ks = [x for x in KEYS[u] if x != k]
            LOO[u]['-' + k] = {g: {**stat(a, u, ks), 'rating': rating(a, u, lambda t: score(t, u, ks))['total']} for g, a in GRP.items()}
            LOO[u]['=' + k] = {g: {**stat(a, u, [k]), 'rating': rating(a, u, lambda t: score(t, u, [k]))['total']} for g, a in GRP.items()}
        log('하나씩 빼기', LAB[u], {k: (v['check']['rating'], round(v['check']['ret'] * 100, 1), round(v['check']['mdd'] * 100, 1)) for k, v in LOO[u].items()})
    save('loo', LOO)
    # 겹침: 항목끼리 순위상관(기준일 평균)과 첫 성분 비중
    COR = {}
    for u in LST:
        Ms = [np.corrcoef(PC[(t, u)][:, [J[k] for k in KEYS[u]]].T) for t in CHK]; M = np.nanmean(Ms, axis=0); ev = np.sort(np.linalg.eigvalsh(M))[::-1]
        COR[u] = dict(keys=KEYS[u], corr=np.round(M, 3).tolist(), first=round(float(ev[0] / ev.sum()), 3), eff=round(float(ev.sum() ** 2 / (ev ** 2).sum()), 2))
        log('겹침', LAB[u], '첫 성분', COR[u]['first'], '실질 항목 수', COR[u]['eff'])
    allk = list(dict.fromkeys(sum(KEYS.values(), []))); M = np.nanmean([np.corrcoef(PC[(t, 'sc')][:, [J[k] for k in allk]].T) for t in CHK], axis=0); COR['all'] = dict(keys=allk, corr=np.round(M, 3).tolist())
    LC = {}
    for a_, b_ in (('st', 'sc'), ('st', 'd1'), ('sc', 'd1')):   # 세 식을 같은 대상(분석 대상)에 매겼을 때의 닮음
        LC[a_ + '-' + b_] = round(float(np.mean([pd.Series(score(t, 'sc', KEYS[a_])).rank().corr(pd.Series(score(t, 'sc', KEYS[b_])).rank()) for t in CHK])), 3)
    COR['lists'] = LC; save('corr', COR); log('세 식의 닮음', LC)

    # 6) 무작위 식 1,000개와 무작위 점수
    rng = np.random.default_rng(20261224); pool = [k for k in CAND if k != 'chk']; PL = {}; rec = []
    for u in LST:
        cur = rating(CHK, u, lambda t: score(t, u, KEYS[u]))['total']; c100 = stat(CHK, u, KEYS[u]); m = len(KEYS[u])
        for n in range(RND):
            ks = list(rng.choice(pool, m, replace=False)); r = rating(CHK, u, lambda t: score(t, u, ks)); s = stat(CHK, u, ks)
            rec.append(dict(list=u, keys='+'.join(ks), total=r['total'], safe=r['safe'], ret_pt=r['ret'], ind=r['ind'], cons=r['cons'], ret=s['ret'], mdd=s['mdd'], beta=s['beta']))
        nz = [rating(CHK, u, lambda t: rng.random(len(DATA[t]['U'][u])))['total'] for _ in range(200)]
        x = pd.DataFrame([r for r in rec if r['list'] == u]); q = lambda c, p: round(float(x[c].quantile(p)), 4)
        PL[u] = dict(current=cur, n=len(x), pct_total=round(float((x.total < cur).mean() * 100), 1), pct_ret=round(float((x.ret < c100['ret']).mean() * 100), 1), pct_mdd=round(float((x.mdd < c100['mdd']).mean() * 100), 1),
                     pct_beta=round(float((x.beta > c100['beta']).mean() * 100), 1), total={p: q('total', p) for p in (.05, .25, .5, .75, .9, .95, .99)}, ret={p: q('ret', p) for p in (.05, .5, .95)}, mdd={p: q('mdd', p) for p in (.05, .5, .95)},
                     noise_mean=round(float(np.mean(nz)), 1), noise_max=round(float(np.max(nz)), 1), ge90=round(float((x.total >= 90).mean() * 100), 1), ret_full=round(float((x.ret_pt >= 30).mean() * 100), 1), safe_full=round(float((x.safe >= 30).mean() * 100), 1))
        log('무작위 식', LAB[u], PL[u], f'{time.time() - T0:.0f}초')
    pd.DataFrame(rec).to_csv(os.path.join(OUT, 'random.csv.gz'), index=False, compression='gzip'); save('placebo', PL)

    # 7) 조건 바꿔 보기
    CO = {}
    for nm, u, uu, kp in (('st 지금', 'st', 'st', None), ('st 회전율 하위 20%도 넣음', 'st', 'st_noturn', None), ('st 시총 5,000억 이상만', 'st', 'st_5000', None), ('sc 지금', 'sc', 'sc', None), ('sc 시총 1,000억 이상만', 'sc', 'sc_1000', None),
                          ('sc 하루 거래대금 10억 이상만', 'sc', 'sc_tv10', None), ('sc 우선주 제외', 'sc', 'sc_nopref', None), ('d1 지금(성장 조건 3개)', 'd1', 'd1', None), ('d1 성장 조건 없음', 'd1', 'd1_nogrow', None), ('d1 2년 +30%만', 'd1', 'd1_2y', None),
                          ('d1 올해 상승만', 'd1', 'd1_ytd', None), ('d1 최근 1년 상승만', 'd1', 'd1_1y', None), ('d1 최근 6개월 상승만', 'd1', 'd1_26w', None), ('st 최근 1년 오른 종목만', 'st', 'st_1y', None), ('sc 최근 1년 오른 종목만', 'sc', 'sc_1y', None)):
        CO[nm] = {g: {**stat(a, u, KEYS[u], 100, kp, uu), 'univ': round(float(np.mean([len(DATA[t]['U'][uu]) for t in a])))} for g, a in GRP.items()}
        log('조건', nm, {g: (round(v['ret'] * 100, 1), round(v['mdd'] * 100, 1), round(v['beta'], 2), v['univ']) for g, v in CO[nm].items()})
    save('conditions', CO)

    # 8) 미리 정한 대안 식(설계·확인 둘 다 보고)
    AL = {}
    extra = {'+배당·PBR·이익수익률': ['div', 'pbr', 'ey'], '+흑자 연수·이익 안정성': ['profit_years', 'op_stab'], '+1년 수익률': ['ret1y'], '+2년 수익률': ['ret2y'], '+ROA·영업이익률': ['roa', 'opm']}
    for u in LST:
        AL[u + ' 지금'] = {g: {**stat(a, u, KEYS[u]), 'rating': rating(a, u, lambda t: score(t, u, KEYS[u]))['total']} for g, a in GRP.items()}
        for nm, add in extra.items():
            ks = KEYS[u] + [k for k in add if k not in KEYS[u]]
            AL[u + ' ' + nm] = {g: {**stat(a, u, ks), 'rating': rating(a, u, lambda t: score(t, u, ks))['total']} for g, a in GRP.items()}
    def capsect(t, u, keys, N=100, cap=10):
        ix = DATA[t]['U'][u]; o_ = ix[order(score(t, u, keys))]; se = DATA[t]['F']['sector'].values; cnt = {}; out = []
        for j in o_:
            s_ = se[j] if isinstance(se[j], str) else '?'
            if cnt.get(s_, 0) < cap: cnt[s_] = cnt.get(s_, 0) + 1; out.append(j)
            if len(out) == N: break
        return np.array(out)
    for u in LST:
        for cap in (10, 15):
            AL[f'{u} 업종당 {cap}개까지'] = {g: {c: round(v, 4) for c, v in mean_of([run(t, capsect(t, u, KEYS[u], cap=cap)) for t in a]).items() if c in ('n', 'ret', 'mdd', 'beta', 'dn', 'up', 'i_mdd', 'i_med', 'i_beat')} for g, a in GRP.items()}
    both = {g: {c: round(v, 4) for c, v in mean_of([run(t, DATA[t]['U']['sc'][order(np.mean([score(t, 'sc', KEYS[u]) for u in LST], axis=0))[:100]]) for t in a]).items() if c in ('n', 'ret', 'mdd', 'beta', 'dn', 'up', 'i_mdd', 'i_med', 'i_beat')} for g, a in GRP.items()}
    AL['세 식 평균(분석 대상)'] = both
    # 수익률 항목의 만점 기준(순위상관 0.15)을 0.30 으로 올려 설계 구간에서만 다시 고르면
    for u in LST:
        keys = list(Q.START[u]); f = lambda ks: rating(DES, u, lambda t: score(t, u, ks), 0.30)['total']; best = f(keys)
        for _ in range(10):
            tr = [keys + [k] for k in CAND if k not in keys and len(keys) < 7] + [[x for x in keys if x != k] for k in keys if len(keys) > 1]
            sc_ = [(f(ks), ks) for ks in tr]; b_, ks = max(sc_, key=lambda x: x[0])
            if b_ < best + 0.5: break
            best, keys = b_, ks
        AL[f'{u} 다시 고름(수익률 만점 0.30)'] = {'keys': keys, **{g: {**stat(a, u, keys), 'rating': rating(a, u, lambda t: score(t, u, keys))['total'], 'rating30': rating(a, u, lambda t: score(t, u, keys), 0.30)['total']} for g, a in GRP.items()}}
        AL[u + ' 지금']['rating30'] = {g: rating(a, u, lambda t: score(t, u, KEYS[u]), 0.30)['total'] for g, a in GRP.items()}
        log('다시 고름', LAB[u], keys, AL[f'{u} 다시 고름(수익률 만점 0.30)']['check'], f'{time.time() - T0:.0f}초')
    save('alts', AL)
    for nm, v in AL.items(): log('대안', nm, {g: (round(v[g]['ret'] * 100, 1), round(v[g]['mdd'] * 100, 1), round(v[g]['beta'], 2)) for g in GRP})

    # 9) 기간별: 다음 4·13·26·52주
    HZ = {}
    for u in LST:
        HZ[u] = {}
        for h in (4, 13, 26, 52):
            ic, ex = [], []
            for t in CHK:
                d = DATA[t]; ix = d['U'][u]; s = score(t, u, KEYS[u]); c = d['cum'][:h + 1][:, ix]; r = c[-1] - 1; m = (c / np.maximum.accumulate(c, 0) - 1).min(0); rk = lambda x: pd.Series(x).rank().values
                ic.append((np.corrcoef(rk(s), rk(r))[0, 1], np.corrcoef(rk(s), rk(m))[0, 1])); p = port(d['cum'][:h + 1], ix[order(s)[:100]], d['k'][:h]); al = port(d['cum'][:h + 1], d['U']['all'], d['k'][:h]); kp = kospi(d['k'][:h])
                ex.append((p['ret'], al['ret'], kp['ret'], p['mdd'], al['mdd'], kp['mdd']))
            HZ[u][h] = dict(ic_ret=float(np.nanmean([x[0] for x in ic])), ic_mdd=float(np.nanmean([x[1] for x in ic])), **{k: float(v) for k, v in zip(('ret', 'ret_all', 'ret_kospi', 'mdd', 'mdd_all', 'mdd_kospi'), np.mean(ex, axis=0))})
    save('horizon', HZ)

    # 10) 유지율·쏠림·크기
    PS = {}; ts = [t for t in DATA if t in set(FULL) | set(LATE)]
    for u in LST:
        tops = {t: set(DATA[t]['F'].index[top(t, u, KEYS[u], 100)]) for t in ts}; n1 = [len(tops[a] & tops[b]) / max(1, len(tops[a])) for a, b in zip(ts[:-1], ts[1:])]; n4 = [len(tops[a] & tops[b]) / max(1, len(tops[a])) for a, b in zip(ts[:-4], ts[4:])]
        sec, sz, tv, un = [], [], [], []
        for t in ts:
            F = DATA[t]['F']; ix = top(t, u, KEYS[u], 100); vc = F.iloc[ix]['sector'].value_counts(normalize=True); sec.append((float(vc.iloc[0]) if len(vc) else np.nan, float(vc.iloc[:3].sum()) if len(vc) else np.nan)); sz.append(float(F.iloc[ix].mcap.median() / 1e8)); tv.append(float(F.iloc[ix].tv20.median() / 1e8)); un.append(len(DATA[t]['U'][u]))
        PS[u] = dict(keep_q=float(np.mean(n1)), keep_y=float(np.mean(n4)), top1=float(np.nanmean([x[0] for x in sec])), top3=float(np.nanmean([x[1] for x in sec])), mcap_med=float(np.mean(sz)), tv_med=float(np.mean(tv)), univ_min=int(min(un)), univ_lt100=int(sum(x < 100 for x in un)), n=len(un), univ={str(t.date()): n for t, n in zip(ts, un)})
        log('유지율', LAB[u], {k: (round(v, 3) if isinstance(v, float) else v) for k, v in PS[u].items() if k != 'univ'})
    save('persist', PS)

    # 11) 오차 범위: 4분기 묶음 되뽑기(기준일이 겹치므로)
    BT = {}; rng = np.random.default_rng(7)
    def boot(d, B=5000, L=4):
        d = np.asarray(d, float); n = len(d); m = [np.mean(np.concatenate([d[np.arange(s, s + L) % n] for s in rng.integers(0, n, math.ceil(n / L))])[:n]) for _ in range(B)]; return [round(float(x), 4) for x in (d.mean(), *np.percentile(m, [5, 95]))]
    for g, a in GRP.items():
        ks = [str(t.date()) for t in a]; BT[g] = {}
        for u in LST:
            for ref in ('kospi', 'all'): BT[g][f'{u}-{ref}'] = dict(ret=boot(X[u].loc[ks].ret - X[ref].loc[ks].ret), mdd=boot(X[u].loc[ks].mdd - X[ref].loc[ks].mdd))
            for v, (b, _) in VAR.items():
                if b == u: BT[g][f'{v}-{u}'] = dict(ret=boot(X[v].loc[ks].ret - X[u].loc[ks].ret), mdd=boot(X[v].loc[ks].mdd - X[u].loc[ks].mdd))
            BT[g][f'{u}-half'] = dict(ret=boot(X[u].loc[ks].ret - X['half'].loc[ks].ret), mdd=boot(X[u].loc[ks].mdd - X['half'].loc[ks].mdd))
    save('boot', BT); log('오차 범위', json.dumps(BT['all'], ensure_ascii=False))
    meta = dict(made=pd.Timestamp.now('Asia/Seoul').isoformat(timespec='seconds'), keys=KEYS, anchors=[str(t.date()) for t in DATA], full=len(FULL), check=len(CHK), design=len(DES), late=[str(t.date()) for t in LATE], q3=[str(t.date()) for t in Q3], snap_age={str(t.date()): DATA[t]['age'] for t in DATA}, weekly_last=str(R.index[-1].date()), index_last=last, random=RND, seconds=round(time.time() - T0))
    save('meta', meta); log('끝', f'{time.time() - T0:.0f}초')


if __name__ == '__main__':
    try:
        main()
    finally:
        open(os.path.join(OUT, 'log.txt'), 'w', encoding='utf-8').write('\n'.join(LOG))

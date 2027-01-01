# -*- coding: utf-8 -*-
# 예측 검증단 — 과거 재채점(2026-12-03 사용자 요청 "예측을 검증·평가·수정·업그레이드할 에이전트").
#   장중 도달 확률의 판(16:20·20:10·06:50·08:10·08:50·09:10·장중)을 '그 시점까지의 자료'로만 다시 만들어 판과 판 사이를 견준다.
#   ① 단계별 실력: 뒤 판이 앞 판보다 얼마나 나은가(같은 날·같은 칸)
#   ② 수정 폭: 완충 계수 λ(앞 판에서 뒤 판 쪽으로 얼마만큼 옮기는 것이 가장 좋은가), 움직임 대 불확실성 감소
#   ③ 범위·큰 변동 확률: 80% 범위 적중·폭·구간 점수, 맞춤표, 순위 가름(AUC), 범위 자동 보정(ACI)
#   ④ 방향(종가): 시점별로 낼 수 있는 방향 확률의 실력
#   ⑤ 도전자: 새 변수(06시 뒤 나스닥선물·한국 장중 미국선물)와 범위 모형(최근 1·5일 폭)을 지금 꼴과 같은 날·같은 칸에서 견줌
# 계산은 GitHub Actions(judge 워크플로)에서만 돈다. 키·로그인·한국투자 호출 없음 — 저장소에 이미 있는 자료만 읽는다.
#   python judge/audit.py --deriv _deriv/deriv/data --bars _bars/bars --us _deriv/deriv/us/data/us_fut_hourly.csv.gz
import argparse, hashlib, json, os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from reach.model import load, Dist, feats, hits, clim, SCORE_LV, ZQ, SEED

OUT = os.path.join(ROOT, 'docs', 'judge', 'data')
REP = [1.0, 2.0, 3.0]
RJ = [int(np.argmin(np.abs(SCORE_LV - v))) for v in REP]
BOARD = {'eve': '16:20판', 'b2010': '20:10판', 'pre': '06:50판', 'b0810': '08:10판', 'fo': '08:50판', 'post': '09:10판', 'b1000': '10:00판', 'b1300': '13:00판', 'b1450': '14:50판'}


def rn(v, n=3):
    try:
        v = float(v)
    except Exception:
        return None
    return round(v, n) if np.isfinite(v) else None


def crit():
    p = os.path.join(ROOT, 'judge', 'criteria.json'); raw = open(p, 'rb').read()
    return json.loads(raw.decode('utf-8')), hashlib.sha256(raw).hexdigest()


# ------------------------------------------------------------------ 통계 도구
def bidx(k, B=1000, L=20, seed=SEED):
    """블록 부트스트랩 표본의 행 번호(B × k). 연속 L일을 묶어 뽑는다(날짜끼리 닮은 것을 살림)"""
    rng = np.random.default_rng(seed); L = max(1, min(L, k)); nb = int(np.ceil(k / L))
    st = rng.integers(0, k, (B, nb)); return (st[:, :, None] + np.arange(L)[None, None, :]).reshape(B, -1)[:, :k] % k


def hitsn(y, side, lv=SCORE_LV):
    H = hits(np.nan_to_num(np.asarray(y, float)), side, lv); H[np.isnan(np.asarray(y, float))] = np.nan; return H


def brier(P, H):
    return ((P - H) ** 2).mean(1)


def stage(Bn, Bp, m, L=20):
    """뒤 판(Bn)이 앞 판(Bp)보다 얼마나 나은가: 개선 %(양수 = 뒤 판이 나음), p = 낫지 않을 확률(블록 부트스트랩)"""
    mm = m & ~np.isnan(Bn) & ~np.isnan(Bp); k = int(mm.sum())
    if k < 40: return None
    d = Bn[mm] - Bp[mm]; base = float(Bp[mm].mean()); ix = bidx(k, L=L); r = d[ix].mean(1) / base
    return dict(n=k, prev=rn(base, 5), new=rn(Bn[mm].mean(), 5), imp=rn(-d.mean() / base * 100, 1), p=rn(np.mean(r >= 0), 3),
                ci90=[rn(-np.percentile(r, 95) * 100, 1), rn(-np.percentile(r, 5) * 100, 1)])


def lam_fit(Pp, Pn, H, m, L=20):
    """완충 계수 λ: 완충 값 = 앞 판 + λ × (뒤 판 − 앞 판) 의 점수가 가장 좋은 λ. λ<1 이면 뒤 판이 지나치게 움직인 것, 1 이면 알맞음"""
    mm = m & ~np.isnan(Pp[:, 0]) & ~np.isnan(Pn[:, 0]) & ~np.isnan(H[:, 0]); k = int(mm.sum())
    if k < 40: return None
    d = Pn[mm] - Pp[mm]; e = H[mm] - Pp[mm]; num = (d * e).sum(1); den = (d * d).sum(1); ix = bidx(k, L=L)
    bs = num[ix].sum(1) / np.maximum(den[ix].sum(1), 1e-12); lam = float(num.sum() / max(den.sum(), 1e-12))
    return dict(n=k, lam=rn(lam), se=rn(bs.std()), ci90=[rn(np.percentile(bs, 5)), rn(np.percentile(bs, 95))],
                move=rn(100 * np.sqrt(den.mean() / Pp.shape[1]), 2))          # move = 칸마다 평균 수정 폭(%p, 제곱평균제곱근)


def lam_walk(Pp, Pn, H, min_days=120):
    """그날 전까지 끝난 날로만 λ 를 정해(전진) 완충 값을 만든다. λ 는 0~1 로 자른다(줄이기만, 부풀리지 않음)"""
    n = len(Pp); ok = ~np.isnan(Pp[:, 0]) & ~np.isnan(Pn[:, 0]) & ~np.isnan(H[:, 0]); d = Pn - Pp; e = H - Pp
    num = np.where(ok, np.nan_to_num(d * e).sum(1), 0.0); den = np.where(ok, np.nan_to_num(d * d).sum(1), 0.0)
    cn, cd, cc = np.cumsum(num), np.cumsum(den), np.cumsum(ok); lam = np.full(n, np.nan)
    for i in range(1, n):                                      # i 행의 결과는 다음 거래일 마감 뒤에 알 수 있다 → i-1 행까지만
        if cc[i - 1] >= min_days and cd[i - 1] > 0: lam[i] = min(1.0, max(0.0, cn[i - 1] / cd[i - 1]))
    return Pp + lam[:, None] * d, lam


def movement(seq, h, m, L=20):
    """판 순서대로의 확률(seq)과 결과(h=0/1). 합리적으로 고쳤다면 기대 움직임(변화 제곱의 합) = 기대 불확실성 감소(p(1−p) 의 줄어든 양).
    비율 > 1 = 필요 이상으로 움직임. all = 결과 확정까지, boards = 판과 판 사이만"""
    A = np.column_stack(list(seq) + [h]); mm = m & ~np.isnan(A).any(1); k = int(mm.sum())
    if k < 40: return None
    A = A[mm]; u = A * (1 - A); M = (np.diff(A, axis=1) ** 2).sum(1); R = u[:, 0]
    Mb = (np.diff(A[:, :-1], axis=1) ** 2).sum(1); Rb = u[:, 0] - u[:, -2]; ix = bidx(k, L=L)
    def rat(x, y_):
        b = x[ix].sum(1) / np.where(np.abs(y_[ix].sum(1)) < 1e-12, np.nan, y_[ix].sum(1))
        return dict(ratio=rn(x.sum() / y_.sum()) if abs(y_.sum()) > 1e-12 else None, ci90=[rn(np.nanpercentile(b, 5)), rn(np.nanpercentile(b, 95))], move=rn(x.mean(), 5), reduce=rn(y_.mean(), 5))
    return dict(n=k, all=rat(M, R), boards=rat(Mb, Rb), freq=rn(100 * A[:, -1].mean(), 1))


def auc(p, h):
    h = np.asarray(h) > 0.5; n1 = int(h.sum()); n0 = int((~h).sum())
    if n1 < 8 or n0 < 8: return None
    r = pd.Series(p).rank().to_numpy(); return rn((r[h].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def band(Q, y, m, a=0.2):
    """80% 범위(10~90%): 적중률, 폭, 구간 점수(폭 + 벗어난 만큼의 벌점 — 낮을수록 좋음, 좁으면서 맞아야 함), 중간값 오차"""
    mm = m & ~np.isnan(Q[:, 0]) & ~np.isnan(y); k = int(mm.sum())
    if k < 40: return None
    lo, md, hi = Q[mm].T; yy = y[mm]; w = hi - lo
    isc = w + (2 / a) * np.maximum(lo - yy, 0) + (2 / a) * np.maximum(yy - hi, 0)
    return dict(n=k, cover=rn(100 * np.mean((yy >= lo) & (yy <= hi)), 1), below=rn(100 * np.mean(yy < lo), 1), above=rn(100 * np.mean(yy > hi), 1),
                width=rn(w.mean(), 2), iscore=rn(isc.mean(), 3), mae50=rn(np.abs(yy - md).mean(), 2))


def reli(p, h, m):
    mm = m & ~np.isnan(p) & ~np.isnan(h); k = int(mm.sum())
    if k < 60: return None
    p, h = p[mm], h[mm]; rows = []
    for a, b in ((0, .1), (.1, .2), (.2, .35), (.35, .5), (.5, .65), (.65, .8), (.8, 1.01)):
        q = (p >= a) & (p < b)
        if q.sum() >= 15: rows.append([int(q.sum()), rn(100 * p[q].mean(), 1), rn(100 * h[q].mean(), 1)])
    f = float(h.mean())
    return dict(n=k, freq=rn(100 * f, 1), brier=rn(np.mean((p - h) ** 2), 4), brier_base=rn(f * (1 - f), 4), auc=auc(p, h), bins=rows)


def segs(idx):
    idx = np.asarray(idx); n = len(idx)
    return {'검증(2016-01~2021-06)': (idx >= '2016-01-01') & (idx < '2021-06-24'), '보류(2021-06~)': idx >= '2021-06-24',
            '선물 08:45 개장 뒤(2023-07~)': idx >= '2023-07-31', '2026': idx >= '2026-01-01', '최근 250일': np.arange(n) >= n - 251}


# ------------------------------------------------------------------ 판 다시 만들기(전진)
def walk_full(D, ycol, side, mu, sc, inst='S', start=750, step=21, lv=SCORE_LV):
    """걷기 전진: i 행(대상 = 다음 거래일)의 값은 i 행 앞까지의 날로만 맞춘 모형으로. 반환: 사다리 확률, 10·50·90% 값, 위치, 폭, 잔차 분포 번호"""
    n = len(D); y = D[ycol].to_numpy(float); P = np.full((n, len(lv)), np.nan); Q = np.full((n, 3), np.nan)
    LOC = np.full(n, np.nan); SC = np.full(n, np.nan); ZI = np.full(n, -1); Z = []
    for i in range(start, n, step):
        ok = ~np.isnan(y[:i])
        if ok.sum() < 200: continue
        m = Dist(mu, sc, inst).fit(D.iloc[:i][ok], y[:i][ok]); te = D.iloc[i:i + step]
        P[i:i + step] = m.ladder(te, side, lv); loc, s = m.loc_scale(te); LOC[i:i + step] = loc; SC[i:i + step] = s
        Q[i:i + step] = loc[:, None] + s[:, None] * np.interp([0.1, 0.5, 0.9], ZQ, m.z)[None, :]; ZI[i:i + step] = len(Z); Z.append(m.z)
    return dict(P=P, Q=Q, loc=LOC, s=SC, zi=ZI, z=Z)


def aci_run(W, y, m, target=0.2, gamma=0.02):
    """범위 자동 보정(적응형 등각 추론): 어제 범위를 벗어났으면 다음 범위를 넓히고, 안에 있었으면 조금 좁힌다. a(t+1) = a(t) + γ(목표 − 벗어남)"""
    n = len(y); a = target; lo = np.full(n, np.nan); hi = lo.copy()
    for i in range(n):
        if W['zi'][i] < 0 or np.isnan(W['loc'][i]): continue
        z = W['z'][int(W['zi'][i])]; aa = min(0.98, max(0.01, a))
        lo[i] = W['loc'][i] + W['s'][i] * np.interp(aa / 2, ZQ, z); hi[i] = W['loc'][i] + W['s'][i] * np.interp(1 - aa / 2, ZQ, z)
        if not np.isnan(y[i]): a = a + gamma * (target - float(y[i] < lo[i] or y[i] > hi[i]))
    Q = np.column_stack([lo, W['Q'][:, 1], hi]); out = band(Q, y, m) or {}
    mm = m & ~np.isnan(lo) & ~np.isnan(y); c = ((y >= lo) & (y <= hi))[mm].astype(float); c0 = ((y >= W['Q'][:, 0]) & (y <= W['Q'][:, 2]))[mm].astype(float)
    if len(c) >= 250:
        roll = lambda x: pd.Series(x).rolling(250).mean().dropna()
        out.update(worst250=rn(100 * roll(c).min(), 1), worst250_fixed=rn(100 * roll(c0).min(), 1), best250=rn(100 * roll(c).max(), 1), best250_fixed=rn(100 * roll(c0).max(), 1))
    return out


def aci_state(W, y, target=0.2, gamma=0.02):
    """지금의 범위 보정 상태: 끝난 날을 모두 지난 뒤의 a 와, 고정 10~90% 범위의 아래·위 폭에 곱할 값(중간값 기준)"""
    n = len(y); a = target; zl = None
    for i in range(n):
        if W['zi'][i] < 0 or np.isnan(W['loc'][i]): continue
        z = W['z'][int(W['zi'][i])]; zl = z; aa = min(0.98, max(0.01, a))
        if not np.isnan(y[i]):
            lo = W['loc'][i] + W['s'][i] * np.interp(aa / 2, ZQ, z); hi = W['loc'][i] + W['s'][i] * np.interp(1 - aa / 2, ZQ, z)
            a = a + gamma * (target - float(y[i] < lo or y[i] > hi))
    if zl is None: return None
    aa = min(0.98, max(0.01, a)); q = lambda u: float(np.interp(u, ZQ, zl)); d_lo = q(.5) - q(.1); d_hi = q(.9) - q(.5)
    if d_lo <= 0 or d_hi <= 0: return None
    return dict(alpha=rn(a, 4), k_lo=rn((q(.5) - q(aa / 2)) / d_lo, 4), k_hi=rn((q(1 - aa / 2) - q(.5)) / d_hi, 4))


def us_feats(D, path):
    """미국 지수선물 시간봉(야후, 약 17개월)에서 '06:00 뒤' 움직임. 행 i 의 값 = 다음 거래일 아침(06→08시, 06→09시), 그날 한국 장중(09→16시)"""
    for c in ('nq_am', 'nq_am9', 'es_kr'): D[c] = np.nan
    if not os.path.exists(path): return None, '미국 선물 시간봉 파일 없음'
    U = pd.read_csv(path); U['kst'] = pd.to_datetime(U['kst']); G = {}
    for tk, g in U.groupby('ticker'):
        g = g.sort_values('kst'); G[tk] = ((g['kst'] + pd.Timedelta(hours=1)).to_numpy('datetime64[ns]'), g['close'].to_numpy(float))
    def at(tk, t):
        end, c = G[tk]; t = np.asarray(t, dtype='datetime64[ns]'); v = np.full(len(t), np.nan); ok = ~np.isnat(t)
        j = np.clip(np.searchsorted(end, t[ok], side='right') - 1, 0, len(end) - 1); gap = (t[ok] - end[j]) / np.timedelta64(1, 'm')
        w = np.where(ok)[0]; g2 = (gap >= 0) & (gap <= 180); v[w[g2]] = c[j[g2]]; return v
    day = pd.to_datetime(pd.Series(D.index)); nxt = day.shift(-1)
    T = lambda s, h: (s + pd.Timedelta(hours=h)).to_numpy('datetime64[ns]')
    if 'NQ=F' in G:
        b = at('NQ=F', T(nxt, 6)); D['nq_am'] = 100 * (at('NQ=F', T(nxt, 8)) / b - 1); D['nq_am9'] = 100 * (at('NQ=F', T(nxt, 9)) / b - 1)
    if 'ES=F' in G: D['es_kr'] = 100 * (at('ES=F', T(day, 16)) / at('ES=F', T(day, 9)) - 1)
    for c in ('nq_am', 'nq_am9', 'es_kr'): D.loc[D[c].abs() > 8, c] = np.nan; D['abs_' + c] = D[c].abs()
    return (G, at), None


# ------------------------------------------------------------------ 새 판(1분봉 약 1년) — 같은 사다리로 다시 만들기
def intra_boards(D, bars, deriv, us):
    from reach.intra import table, specs, LS, rows_for, VARS
    T, _ = table(bars, D, deriv); S = specs(); n = len(D); pos = {d: i for i, d in enumerate(D.index)}; out = {}; info = {}
    try: use = {r['key']: r.get('use') for r in json.load(open(os.path.join(ROOT, 'docs', 'reach', 'data', 'eval_intra.json'), encoding='utf-8'))['results']}
    except Exception: use = {}
    if us:
        G, at = us; day = pd.to_datetime(pd.Series(T.index)); tt = lambda h: (day + pd.Timedelta(hours=h)).to_numpy('datetime64[ns]')
        if 'ES=F' in G:
            b9 = at('ES=F', tt(9))
            for hh, nm in ((10, '1000'), (13, '1300')): T[nm + '_es'] = 100 * (at('ES=F', tt(hh)) / b9 - 1)
        if 'NQ=F' in G: T['nq_am'] = 100 * (at('NQ=F', tt(8)) / at('NQ=F', tt(6)) - 1); T['abs_nq_am'] = T['nq_am'].abs()
    class LSo(LS):                                                       # J-1213-L1: 프리마켓 값(pm10)을 줄이지 않고 그대로 더함(계수 1 고정)
        def fit(self, df, y): return LS.fit(self, df, np.asarray(y, float) - df['pm10'].to_numpy(float))
        def loc_scale(self, df): mu_, s_ = LS.loc_scale(self, df); return mu_ + df['pm10'].to_numpy(float), s_
    class LSc(LS):                                                       # J-1222-J1: bdev 를 그날 전 학습 구간 1~99% 분위로 자름(학습·시험 모두, 맞출 때마다 새로)
        def _cl(self, df):
            if 'bdev' not in df.columns or not hasattr(self, 'blo'): return df
            df = df.copy(); df['bdev'] = df['bdev'].clip(self.blo, self.bhi); return df
        def fit(self, df, y):
            b = df['bdev'].to_numpy(float) if 'bdev' in df.columns else np.array([np.nan]); b = b[np.isfinite(b)]
            self.blo, self.bhi = (float(np.quantile(b, 0.01)), float(np.quantile(b, 0.99))) if len(b) > 20 else (-np.inf, np.inf)
            return LS.fit(self, self._cl(df), y)
        def loc_scale(self, df): return LS.loc_scale(self, self._cl(df))
    def wf(sp, mu, sc, fn, start=100, step=5, cls=None):
        df = rows_for(T, sp); y = df[sp['y']].to_numpy(float); k = len(df); P = np.full((k, len(SCORE_LV)), np.nan); Q = np.full((k, 3), np.nan)
        for i in range(start, k, step):
            m = (cls or LS)(mu, sc).fit(df.iloc[:i], y[:i]); te = df.iloc[i:i + step]; P[i:i + step] = fn(m, te); Q[i:i + step] = np.column_stack([m.q(te, 0.1), m.q(te, 0.5), m.q(te, 0.9)])
        return df, P, Q
    def put(df, P, Q, shift):
        PD_ = np.full((n, len(SCORE_LV)), np.nan); QD = np.full((n, 3), np.nan)
        for k_, d in enumerate(df.index):
            i = pos.get(d)
            if i is None or i - shift < 0: continue
            PD_[i - shift] = P[k_]; QD[i - shift] = Q[k_]
        return PD_, QD
    up = lambda m, te: m.sf(te, SCORE_LV); dn = lambda m, te: 1 - m.sf(te, -SCORE_LV)
    for board, shift, pre_ in (('b0810', 1, '0810_'), ('b2010', 0, '2010_')):
        for side, yk, fn in (('up', 'S_up', up), ('dn', 'S_dn', dn)):
            key = pre_ + yk
            if key not in S or S[key]['y'] not in T: continue
            sp = S[key]; V = {**VARS, **sp.get('ovars', {})}; mu, sc = list(sp['mu']), list(sp['sc']); u_ = use.get(key)
            if u_ and u_ in V: mu, sc = mu + V[u_][0], sc + V[u_][1]
            df, P, Q = wf(sp, mu, sc, fn); out[(board, side)] = put(df, P, Q, shift); info[key] = dict(n=len(df), n_test=int((~np.isnan(P[:, 0])).sum()), use=u_, first=df.index[0] if len(df) else None)
            if board == 'b0810' and 'nq_am' in T and T['nq_am'].notna().sum() > 150:      # 도전자: 06시 뒤 나스닥선물
                df2, P2, Q2 = wf(dict(sp, need=sp.get('need', []) + ['nq_am']), mu + ['nq_am'], sc, fn); out[('b0810+nq', side)] = put(df2, P2, Q2, shift)
                df3, P3, Q3 = wf(dict(sp, need=sp.get('need', []) + ['nq_am']), mu, sc, fn); out[('b0810@nq', side)] = put(df3, P3, Q3, shift)
            if board == 'b0810':                                             # 도전자 J-1213-L1(2026-12-14 검증단): ② pm10 그대로(계수 1) ③ |pm10|·|night| > 1.5% 인 날만 ②
                try:
                    muo = [c for c in mu if c != 'pm10']; dfo, Po, Qo = wf(sp, muo, sc, fn, cls=LSo); out[('b0810+pmfix', side)] = put(dfo, Po, Qo, shift)
                    big = ((dfo['pm10'].abs() > 1.5) | (dfo['night'].abs() > 1.5)).to_numpy() if 'night' in dfo else (dfo['pm10'].abs() > 1.5).to_numpy()
                    Pm = np.where(big[:, None], Po, P); Qm = np.where(big[:, None], Qo, Q); out[('b0810+pmmix', side)] = put(dfo, Pm, Qm, shift)
                    BIGD = np.zeros(n, bool)
                    for k_, d in enumerate(dfo.index):
                        i = pos.get(d)
                        if i is not None and i - shift >= 0 and big[k_]: BIGD[i - shift] = True
                    info['J1213L1_big'] = BIGD
                except Exception as e: info['J1213L1_err_' + side] = repr(e)[:200]
            if board == 'b0810' and 'bdev' in T and 'vol+flow' in V:          # 도전자 J-1222-J1(2026-12-23 검증단): vol+flow 꼴(12/02~12/21 학습분)에서 bdev 그대로 대 1~99% 분위로 자름
                try:
                    mu_f, sc_f = list(sp['mu']) + list(V['vol+flow'][0]), list(sp['sc']) + list(V['vol+flow'][1])
                    dff, Pf, Qf = wf(sp, mu_f, sc_f, fn); out[('b0810+vf', side)] = put(dff, Pf, Qf, shift)
                    dfc, Pc, Qc = wf(sp, mu_f, sc_f, fn, cls=LSc); out[('b0810+vfclip', side)] = put(dfc, Pc, Qc, shift)
                    if 'J1222J1_clip' not in info:
                        CL = np.zeros(n, bool); b_ = dfc['bdev'].to_numpy(float)
                        for i in range(100, len(dfc), 5):
                            tr = b_[:i]; tr = tr[np.isfinite(tr)]
                            if len(tr) <= 20: continue
                            lo_, hi_ = np.quantile(tr, [0.01, 0.99])
                            for k_ in range(i, min(i + 5, len(dfc))):
                                ii = pos.get(dfc.index[k_])
                                if np.isfinite(b_[k_]) and (b_[k_] < lo_ or b_[k_] > hi_) and ii is not None and ii - shift >= 0: CL[ii - shift] = True
                        RL = np.zeros(n, bool); ix_ = pd.to_datetime(pd.Series(list(D.index)))
                        for p_, d_ in enumerate(ix_):
                            if d_.month in (3, 6, 9, 12) and d_.weekday() == 3 and 8 <= d_.day <= 14: RL[p_:p_ + 10] = True   # 분기 만기일 뒤 10거래일(대상일 = 행 + 1)
                        info['J1222J1_clip'] = CL; info['J1222J1_roll'] = RL
                except Exception as e: info['J1222J1_err_' + side] = repr(e)[:200]
    if '0810_gap' in S and 'gap' in T:                                       # J-1213-L1: 시가 갭 예측 자체(지금 꼴 대 pm10 그대로)
        try:
            sp = S['0810_gap']; z0 = lambda m, te: np.zeros((len(te), len(SCORE_LV)))
            dfg, _, Qg0 = wf(sp, list(sp['mu']), list(sp['sc']), z0); _, _, Qg1 = wf(sp, [c for c in sp['mu'] if c != 'pm10'], list(sp['sc']), z0, cls=LSo)
            yg = dfg['gap'].to_numpy(float); pmv = dfg['pm10'].to_numpy(float); ok = ~np.isnan(Qg0[:, 0]) & ~np.isnan(Qg1[:, 0]) & ~np.isnan(yg)
            isc = lambda Q_: (Q_[:, 2] - Q_[:, 0]) + 10 * np.maximum(Q_[:, 0] - yg, 0) + 10 * np.maximum(yg - Q_[:, 2], 0)
            nightv = dfg['night'].to_numpy(float) if 'night' in dfg else np.full(len(dfg), np.nan); bigg = (np.abs(pmv) > 1.5) | (np.abs(nightv) > 1.5)
            G = dict(n=int(ok.sum()), first=str(dfg.index[ok][0]) if ok.any() else None, last=str(dfg.index[ok][-1]) if ok.any() else None)
            for nm, m in (('전체', ok), ('|pm10|>1.5%', ok & (np.abs(pmv) > 1.5)), ('|pm10|≤1.5%(|pm10|≥0.3%)', ok & (np.abs(pmv) <= 1.5) & (np.abs(pmv) >= 0.3)), ('큰 날(|pm10| 또는 |night|>1.5%)', ok & bigg)):
                if m.sum() < 5: G[nm] = dict(n=int(m.sum())); continue
                G[nm] = dict(n=int(m.sum()), mae0=rn(np.mean(np.abs(Qg0[m, 1] - yg[m])), 3), mae1=rn(np.mean(np.abs(Qg1[m, 1] - yg[m])), 3),
                             is0=rn(np.mean(isc(Qg0)[m]), 3), is1=rn(np.mean(isc(Qg1)[m]), 3),
                             cover0=rn(100 * np.mean((yg[m] >= Qg0[m, 0]) & (yg[m] <= Qg0[m, 2])), 1), cover1=rn(100 * np.mean((yg[m] >= Qg1[m, 0]) & (yg[m] <= Qg1[m, 2])), 1),
                             ratio_pred=rn(np.median(Qg0[m, 1] / pmv[m]), 3), ratio_act=rn(np.median(yg[m] / pmv[m]), 3), diff_act_pm=rn(np.mean(yg[m] - pmv[m]), 3))
                st = stage(np.abs(Qg1[:, 1] - yg), np.abs(Qg0[:, 1] - yg), m, L=5)
                if st: G[nm]['mae_stage'] = st
                st2 = stage(isc(Qg1), isc(Qg0), m, L=5)
                if st2: G[nm]['is_stage'] = st2
            info['J1213L1_gap'] = G
        except Exception as e: info['J1213L1_gap'] = dict(error=repr(e)[:200])
    for Tm in ('1000', '1300', '1450'):                                   # 장중 판: 남은 장 분포 → 하루 고가·저가 사다리(이미 닿은 칸은 100%)
        Pk = f'{Tm}_S_'
        if Pk + 'ru' not in S or Pk + 'ru' not in T: continue
        for side, yk in (('up', 'ru'), ('dn', 'rd')):
            sp = S[Pk + yk]
            def fn(m, te, side=side, Pk=Pk):
                rc = 1 + te[Pk + 'rc0'].to_numpy(float) / 100; L = SCORE_LV[None, :]
                if side == 'up':
                    seen = 100 * (rc * (1 + te[Pk + 'hi'].to_numpy(float) / 100) - 1); thr = 100 * ((1 + L / 100) / rc[:, None] - 1)
                    return np.where(seen[:, None] >= L - 1e-9, 1.0, m.sf(te, thr))
                seen = 100 * (rc * (1 + te[Pk + 'lo'].to_numpy(float) / 100) - 1); thr = 100 * ((1 - L / 100) / rc[:, None] - 1)
                return np.where(seen[:, None] <= -L + 1e-9, 1.0, 1 - m.sf(te, thr))
            sp2 = dict(sp, need=sp.get('need', []) + [Pk + 'rc0', Pk + 'hi', Pk + 'lo'])
            df, P, Q = wf(sp2, sp['mu'], sp['sc'], fn); out[('b' + Tm, side)] = put(df, P, Q, 1)
        ck = Pk + 'cl'
        if ck in S and ck in T:                                              # 2026-12-07 연구소 요청 R-04: 장중 판 '지금보다 높게 끝날 확률'을 지난 날에 대해 걸어가며 다시 냄
            try:
                sp0 = S[ck]; dfc, Pc, _ = wf(sp0, sp0['mu'], sp0['sc'], lambda m, te: m.sf(te, np.zeros((1, 1))) * np.ones((1, len(SCORE_LV))))
                yc0 = dfc[sp0['y']].to_numpy(float); okc = ~np.isnan(Pc[:, 0])
                info.setdefault('close_up', {})[Tm] = dict(n=int(okc.sum()), rows=[[str(d), rn(100 * p_, 1), rn(v_, 3)] for d, p_, v_ in zip(dfc.index[okc], Pc[okc, 0], yc0[okc])])
            except Exception as e: info.setdefault('close_up', {})[Tm] = dict(error=repr(e)[:200])
        # 도전자: 종가 방향에 한국 장중 미국선물(09시→그 시각)
        if ck in S and ck in T and Tm + '_es' in T and T[Tm + '_es'].notna().sum() > 150:
            sp = dict(S[ck], need=S[ck].get('need', []) + [Tm + '_es']); p0 = lambda m, te: m.sf(te, np.zeros((1, 1))) * np.ones((1, len(SCORE_LV)))
            dfa, Pa, _ = wf(sp, sp['mu'], sp['sc'], p0); dfb, Pb, _ = wf(sp, sp['mu'] + [Tm + '_es'], sp['sc'], p0)
            y = dfa[sp['y']].to_numpy(float); h = (y > 0).astype(float); ok = ~np.isnan(Pa[:, 0]); ba = (Pa[:, 0] - h) ** 2; bb = (Pb[:, 0] - h) ** 2
            st = stage(bb, ba, ok, L=5)
            info['chall_' + ck] = dict(st or {}, acc_base=rn(100 * np.mean((Pa[ok, 0] > .5) == (h[ok] > .5)), 1), acc_new=rn(100 * np.mean((Pb[ok, 0] > .5) == (h[ok] > .5)), 1), up=rn(100 * h[ok].mean(), 1))
        # 도전자 J-1206-3(2026-12-08 검증단): 장 초반 움직임(시가→그 시각, Pk+'ro')으로 남은 장(→종가) 방향 — 장중 모멘텀.
        #   판 자료(reach/intra.py)에 09:30 칸이 없어 10:00판은 시가→10:00(첫 60분)으로 대신함. 13:00판은 시가→13:00.
        if ck in S and ck in T and Pk + 'ro' in T and T[Pk + 'ro'].notna().sum() > 120:
            try:
                sp = dict(S[ck], need=S[ck].get('need', []) + [Pk + 'ro']); p0 = lambda m, te: m.sf(te, np.zeros((1, 1))) * np.ones((1, len(SCORE_LV)))
                dfa, Pa, _ = wf(sp, sp['mu'], sp['sc'], p0); dfb, Pb, _ = wf(sp, sp['mu'] + [Pk + 'ro'], sp['sc'], p0)
                y = dfa[sp['y']].to_numpy(float); h = (y > 0).astype(float); ok = ~np.isnan(Pa[:, 0]) & ~np.isnan(Pb[:, 0]); ba = (Pa[:, 0] - h) ** 2; bb = (Pb[:, 0] - h) ** 2
                st = stage(bb, ba, ok, L=5); ro_ = dfa[Pk + 'ro'].to_numpy(float)
                info['mom_' + ck] = dict(st or {}, n_test=int(ok.sum()), acc_base=rn(100 * np.mean((Pa[ok, 0] > .5) == (h[ok] > .5)), 1), acc_new=rn(100 * np.mean((Pb[ok, 0] > .5) == (h[ok] > .5)), 1),
                                         up=rn(100 * h[ok].mean(), 1), follow=rn(100 * np.mean((ro_[ok] > 0) == (h[ok] > .5)), 1), corr=rn(float(np.corrcoef(ro_[ok], y[ok])[0, 1]), 3) if ok.sum() > 10 else None)
            except Exception as e: info['mom_' + ck] = dict(error=repr(e)[:200])
    return out, info, T


# ------------------------------------------------------------------ 본 계산
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--deriv', default=os.path.join(ROOT, '_deriv', 'deriv', 'data')); ap.add_argument('--bars', default=os.path.join(ROOT, '_bars', 'bars'))
    ap.add_argument('--us', default=os.path.join(ROOT, '_deriv', 'deriv', 'us', 'data', 'us_fut_hourly.csv.gz')); ap.add_argument('--out', default=OUT); ap.add_argument('--xc', default=os.environ.get('JUDGE_XC', '')); a = ap.parse_args()
    C, csha = crit(); D = load(a.deriv).copy(); idx = D.index.to_numpy(); n = len(D); SG = segs(idx)
    nx = D.shift(-1); D['S_cc'] = 100 * (nx['c'] / D['c'] - 1); D.loc[D['S_cc'].abs() > 25, 'S_cc'] = np.nan
    D['S_oc'] = 100 * (nx['c'] / nx['o'] - 1); D.loc[D['S_oc'].abs() > 25, 'S_oc'] = np.nan          # J-1205-P1: 시가→종가(장중) 방향
    try:                                                                  # J-1206-2: 달력 규칙 일정 변수(대상일 = 다음 거래일)
        dix = pd.to_datetime(pd.Series(D.index.astype(str))); nxt_d = dix.shift(-1); opx = set(); nfp = []
        for (yy, mo), g in dix.groupby([dix.dt.year, dix.dt.month]):
            first = pd.Timestamp(int(yy), int(mo), 1); th2 = first + pd.Timedelta(days=(3 - first.weekday()) % 7 + 7); fr1 = first + pd.Timedelta(days=(4 - first.weekday()) % 7)
            g2 = g[g <= th2]
            if len(g2): opx.add(g2.iloc[-1])                                  # 둘째 목요일, 휴장이면 앞 거래일
            nfp.append(fr1)
        nfp = np.array(sorted(nfp), dtype='datetime64[ns]'); a0 = dix.to_numpy('datetime64[ns]'); a1 = nxt_d.to_numpy('datetime64[ns]')
        D['ev_opx'] = nxt_d.isin(opx).astype(float).to_numpy()                # 대상일이 월물 옵션 만기일
        j0 = np.searchsorted(nfp, a0, side='left'); jj = np.clip(j0, 0, len(nfp) - 1)
        D['ev_nfp'] = np.where(~np.isnat(a1) & (nfp[jj] >= a0) & (nfp[jj] < a1), 1.0, 0.0)   # 오늘~대상일 사이에 미국 고용 발표(첫 금요일 밤)
    except Exception as e: print('일정 변수 만들기 실패', repr(e)[:200], flush=True); D['ev_opx'] = np.nan; D['ev_nfp'] = np.nan
    D['park1'] = 100 * np.log(D['h'] / D['l']); D['park5'] = D['park1'].rolling(5).mean(); D['absown'] = D['own'].abs()
    try:                                                                  # J-1206-1(2026-12-16 검증단): 옵션 기울기 = 풋 평균 − 콜 평균 내재변동성(KRX, 그날 장 마감 뒤 19시 수집 → 다음 날 아침 판이 아는 값)
        v_ = pd.read_csv(os.path.join(a.deriv, 'iv_daily.csv'), encoding='utf-8-sig', dtype=str); v_['date'] = v_['BAS_DD'].astype(str).str[:10].str.replace('/', '-')
        v_ = v_.drop_duplicates('date', keep='last').set_index('date').sort_index()
        pv_ = pd.to_numeric(v_['PUT_AVG_IMP_VOLT'], errors='coerce').where(lambda x: x > 0); cv_ = pd.to_numeric(v_['CALL_AVG_IMP_VOLT'], errors='coerce').where(lambda x: x > 0)
        sk_ = (pv_ - cv_).reindex(D.index)
        D['skew_d'] = sk_ - sk_.shift(1).rolling(250, min_periods=120).mean()   # '유난히' = 지난 250일 평균(그날 앞까지)보다 얼마나 큰가
        print('옵션 기울기 있는 날', int(D['skew_d'].notna().sum()), flush=True)
    except Exception as e: print('옵션 기울기 만들기 실패', repr(e)[:200], flush=True); D['skew_d'] = np.nan
    us, us_note = us_feats(D, a.us)
    print('자료', idx[0], '~', idx[-1], n, '일 · 미국선물 아침 값 있는 날', int(D['nq_am'].notna().sum()), us_note or '', flush=True)
    res = dict(meta=dict(built=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M KST'), data=[str(idx[0]), str(idx[-1])], n=n, seed=SEED, criteria_sha=csha[:16],
                         versions=f'pandas {pd.__version__} · numpy {np.__version__}', boards=BOARD,
                         note='행 = 대상 거래일 하나. 모든 판은 그 판의 시각까지 알 수 있는 값으로만, 그날 앞까지의 날로만 맞춘 모형으로 다시 만든 값(전진). 점수 = 0.1~5% 50칸 평균 Brier(낮을수록 좋음).'),
               ladder={}, band={}, reli={}, move={}, lam={}, stab={}, aci={}, dir={}, chall=[], intra={})
    W = {}; H = {}; Y = {}; B = {}; XC = {}; XM = []                 # XC·XM = 다른 도구(arch)로 다시 재 볼 날짜별 점수
    for side, yc in (('up', 'S_up_c'), ('dn', 'S_dn_c')):
        Y[side] = D[yc].to_numpy(float); H[side] = hitsn(Y[side], side)
        for t in ('eve', 'pre', 'fo', 'post'):
            mu, sc = feats(t, 'S', False); W[(t, side)] = walk_full(D, yc, side, mu, sc); B[(t, side)] = brier(W[(t, side)]['P'], H[side])
        Pc = clim(D, yc, side); B[('clim', side)] = brier(Pc, H[side]); W[('clim', side)] = dict(P=Pc)
        print(yc, '다시 만들기 끝', flush=True)
    # 새 판(08:10·20:10·장중)
    IB, iinfo, TT = {}, {}, None
    try:
        IB, iinfo, TT = intra_boards(D, a.bars, a.deriv, us)
        for (b, side), (P, Q) in IB.items(): W[(b, side)] = dict(P=P, Q=Q); B[(b, side)] = brier(P, H[side])
        print('새 판 다시 만들기 끝', {k: v.get('n_test') for k, v in iinfo.items() if 'n_test' in v}, flush=True)
    except Exception as e:
        res['intra']['error'] = repr(e)[:300]; print('새 판 다시 만들기 실패:', repr(e)[:300], flush=True)
    J13 = dict(gap=iinfo.pop('J1213L1_gap', None), big=iinfo.pop('J1213L1_big', None), err={k: iinfo.pop(k) for k in [k for k in iinfo if k.startswith('J1213L1_err')]})
    J22 = dict(clip=iinfo.pop('J1222J1_clip', None), roll=iinfo.pop('J1222J1_roll', None), err={k: iinfo.pop(k) for k in [k for k in iinfo if k.startswith('J1222J1_err')]})
    cu = iinfo.pop('close_up', None)
    if cu:                                                               # 장중 판 '지금보다 높게 끝날 확률'(전진) — 모의투자 연구소 reach_mid 지난 성적용(R-04)
        os.makedirs(a.out, exist_ok=True)
        json.dump(dict(built=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M KST'), cols=['date', 'p_up_close(%)', 'y(종가/그 시각 −1, %)'], boards=cu,
                       note='10:00·13:00·14:50판의 그 시각 대비 종가가 높을 확률. 그날 앞까지의 날로만 맞춘 모형(전진, 5일 걸음, 처음 100일은 비움). reach/intra.py 의 종가(지금 대비) 꼴 그대로.'),
                  open(os.path.join(a.out, 'intra_close.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        res['intra']['close_up_n'] = {k: v.get('n') for k, v in cu.items()}
    NM = {'up': '고가(전날 종가 대비 +x% 이상)', 'dn': '저가(전날 종가 대비 −x% 이하)'}
    bars_era = ~np.isnan(B.get(('b0810', 'up'), np.full(n, np.nan))); eve_era = ~np.isnan(B.get(('b2010', 'up'), np.full(n, np.nan)))
    SG2 = dict(SG); SG2['1분봉 시기(08:10판 있는 날)'] = bars_era; SG2['20:10판 있는 날'] = eve_era
    CH = [('eve', 'pre'), ('pre', 'fo'), ('fo', 'post'), ('pre', 'post'), ('eve', 'b2010'), ('b2010', 'pre'), ('pre', 'b0810'), ('b0810', 'fo')]
    for side in ('up', 'dn'):
        L1 = {}; ST = {}; LM = {}; SB = {}
        for nm, m in SG2.items():
            bl = {}
            for t in ('eve', 'b2010', 'pre', 'b0810', 'fo', 'post', 'b1000', 'b1300', 'b1450'):
                if (t, side) not in B: continue
                x = stage(B[(t, side)], B[('clim', side)], m)
                if x: bl[t] = dict(n=x['n'], brier=x['new'], vs_clim=x['imp'], p=x['p'])
            if bl: L1[nm] = bl
            for a_, b_ in CH:
                if (a_, side) not in B or (b_, side) not in B: continue
                key = f'{a_}>{b_}'; x = stage(B[(b_, side)], B[(a_, side)], m, L=20 if nm not in ('1분봉 시기(08:10판 있는 날)', '20:10판 있는 날') else 5)
                if x: ST.setdefault(key, {})[nm] = x
                lf = lam_fit(W[(a_, side)]['P'], W[(b_, side)]['P'], H[side], m, L=20 if nm not in ('1분봉 시기(08:10판 있는 날)', '20:10판 있는 날') else 5)
                if lf: LM.setdefault(key, {})[nm] = lf
        for a_, b_ in CH:                                              # 전진 완충: 그날 전까지의 λ 로 만든 값이 뒤 판 그대로보다 나은가
            if (a_, side) not in B or (b_, side) not in B: continue
            short = a_ in ('b2010', 'b0810') or b_ in ('b2010', 'b0810')
            S_, lam = lam_walk(W[(a_, side)]['P'], W[(b_, side)]['P'], H[side], min_days=40 if short else 250); Bs = brier(S_, H[side]); key = f'{a_}>{b_}'
            XC[f'stab|{key}|{side}'] = Bs
            for nm, m in SG2.items():
                x = stage(Bs, B[(b_, side)], m, L=5 if short else 20)
                if x: SB.setdefault(key, {})[nm] = dict(x, lam_last=rn(lam[~np.isnan(lam)][-1]) if (~np.isnan(lam)).any() else None)
        res['ladder'][side] = dict(name=NM[side], by_seg=L1, stage=ST); res['lam'][side] = LM; res['stab'][side] = SB
        # 범위(10~90%)·맞춤표
        bd = {}; rl = {}
        for t in ('eve', 'b2010', 'pre', 'b0810', 'fo', 'post'):
            if (t, side) not in W or 'Q' not in W[(t, side)]: continue
            Q = W[(t, side)]['Q'] if side == 'up' else W[(t, side)]['Q']; y = Y[side]; bd[t] = {}
            for nm, m in SG2.items():
                x = band(Q, y, m)
                if x: bd[t][nm] = x
            hold = SG['보류(2021-06~)'] & ~np.isnan(D['rv20'].to_numpy(float)) & ~np.isnan(Q[:, 0])
            if hold.sum() > 300:
                rv = D['rv20'].to_numpy(float); c1, c2 = np.quantile(rv[hold], [1 / 3, 2 / 3])
                bd[t]['변동성 낮음·중간·높음(보류)'] = [band(Q, y, hold & (rv <= c1)), band(Q, y, hold & (rv > c1) & (rv <= c2)), band(Q, y, hold & (rv > c2))]
            rl[t] = {str(lv): {nm: reli(W[(t, side)]['P'][:, j], H[side][:, j], SG2[nm]) for nm in ('보류(2021-06~)', '2026', '1분봉 시기(08:10판 있는 날)') if nm in SG2} for lv, j in zip(REP, RJ)}
        res['band'][side] = bd; res['reli'][side] = rl
        # 움직임 대 불확실성 감소
        mv = {}
        for lv, j in zip(REP, RJ):
            col = lambda t: W[(t, side)]['P'][:, j]; h = H[side][:, j]; mv[str(lv)] = {}
            for nm, chain in (('16:20→06:50→08:50→09:10', ['eve', 'pre', 'fo', 'post']), ('06:50→08:10→08:50→09:10', ['pre', 'b0810', 'fo', 'post']),
                              ('09:10→10:00→13:00→14:50', ['post', 'b1000', 'b1300', 'b1450']), ('16:20→20:10→06:50', ['eve', 'b2010', 'pre'])):
                if any((t, side) not in W for t in chain): continue
                for sn in ('보류(2021-06~)', '선물 08:45 개장 뒤(2023-07~)', '1분봉 시기(08:10판 있는 날)'):
                    x = movement([col(t) for t in chain], h, SG2[sn], L=20 if '1분봉' not in sn else 5)
                    if x: mv[str(lv)].setdefault(nm, {})[sn] = x
        res['move'][side] = mv
        # 범위 자동 보정(ACI)
        ac = {}
        for t in ('eve', 'pre', 'post'):
            ac[t] = {'고정(10~90%)': band(W[(t, side)]['Q'], Y[side], SG['보류(2021-06~)'])}
            for g in C['aci']['gammas']: ac[t][f'자동 보정 γ={g}'] = aci_run(W[(t, side)], Y[side], SG['보류(2021-06~)'], target=0.2, gamma=g)
        res['aci'][side] = ac
        print(side, '채점 끝', flush=True)
    # 방향(종가)과 큰 변동 확률: 시점별
    yc = D['S_cc'].to_numpy(float); hu = np.where(np.isnan(yc), np.nan, (yc > 0).astype(float)); DR = {}; WD = {}
    base_up = pd.Series(hu).shift(1).rolling(250, min_periods=120).mean().to_numpy()
    for t in ('eve', 'pre', 'fo', 'post'):
        mu, sc = feats(t, 'S', False); w = walk_full(D, 'S_cc', 'up', mu, sc, lv=np.array([0.0, 2.0, 3.0])); wd = walk_full(D, 'S_cc', 'dn', mu, sc, lv=np.array([2.0, 3.0])); WD[t] = (w, wd)
        pu = w['P'][:, 0]; big2 = w['P'][:, 1] + wd['P'][:, 0]; big3 = w['P'][:, 2] + wd['P'][:, 1]; DR[t] = {}
        for nm, m in SG.items():
            mm = m & ~np.isnan(pu) & ~np.isnan(hu) & ~np.isnan(base_up)
            if mm.sum() < 60: continue
            st = stage((pu - hu) ** 2, (base_up - hu) ** 2, mm)
            DR[t][nm] = dict(n=int(mm.sum()), up=rn(100 * hu[mm].mean(), 1), acc=rn(100 * np.mean((pu[mm] > .5) == (hu[mm] > .5)), 1), acc_base=rn(100 * max(hu[mm].mean(), 1 - hu[mm].mean()), 1),
                             skill=st['imp'] if st else None, p=st['p'] if st else None, auc=auc(pu[mm], hu[mm]),
                             big2=reli(big2, np.where(np.isnan(yc), np.nan, (np.abs(yc) >= 2).astype(float)), mm), big3=reli(big3, np.where(np.isnan(yc), np.nan, (np.abs(yc) >= 3).astype(float)), mm),
                             band=band(w['Q'], yc, mm))
    res['dir'] = dict(by_board=DR, note='종가(전날 종가 대비) 방향. skill = 지난 250일 상승 비율로 찍는 것보다 Brier 가 몇 % 낮은가. big2·big3 = 등락 폭이 2%·3% 이상일 확률의 맞춤표.')
    # 도전자: 같은 날·같은 칸에서 지금 꼴과 견줌
    def chall(name, t, yc_, side, add_mu, add_sc, sub=None, start=750, step=21, why=''):
        X = D if sub is None else D[sub]; mu, sc = feats(t, 'S', False); y = X[yc_].to_numpy(float); ix_ = X.index.to_numpy(); sg = segs(ix_)
        DIRS = ('S_cc', 'S_oc'); lv = SCORE_LV if yc_ not in DIRS else np.array([0.0]); Hh = hitsn(y, side, lv) if yc_ not in DIRS else np.where(np.isnan(y), np.nan, (y > 0).astype(float))[:, None]
        w0 = walk_full(X, yc_, side, mu, sc, start=start, step=step, lv=lv); w1 = walk_full(X, yc_, side, mu + add_mu, sc + add_sc, start=start, step=step, lv=lv)
        b0, b1 = brier(w0['P'], Hh), brier(w1['P'], Hh); o = dict(name=name, board=BOARD.get(t, t), target=yc_, why=why, segs={})
        if sub is not None: sg = {'특징 있는 구간 전체': np.ones(len(X), bool)}
        for nm, m in sg.items():
            x = stage(b1, b0, m, L=20 if sub is None else 5)
            if x: o['segs'][nm] = dict(x, band_base=band(w0['Q'], y, m), band_new=band(w1['Q'], y, m))
        v, h_ = o['segs'].get('검증(2016-01~2021-06)'), o['segs'].get('보류(2021-06~)'); cc = C['challenger']
        if sub is None: o['verdict'] = '통과' if (v and h_ and v['imp'] >= cc['min_imp'] and h_['imp'] >= cc['min_imp'] and h_['p'] < cc['p']) else '통과 못 함'
        else:
            s_ = o['segs'].get('특징 있는 구간 전체')
            o['verdict'] = ('관찰 · 유망' if (s_ and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']) else '관찰 · 뚜렷하지 않음') if s_ else '자료 부족'
        j = len(XM); XM.append(dict(i=j, name=name, board=o['board'], target=yc_, full=sub is None, verdict=o['verdict'])); XC[f'ch|{j}|ix'] = ix_.astype(str); XC[f'ch|{j}|b0'] = b0; XC[f'ch|{j}|b1'] = b1
        res['chall'].append(o); print('도전자', name, o['board'], yc_, o['verdict'], {k: (v_['imp'], v_['p']) for k, v_ in o['segs'].items()}, flush=True)
    for t in ('eve', 'pre', 'fo', 'post'):
        for side, y_ in (('up', 'S_up_c'), ('dn', 'S_dn_c')):
            chall('최근 1·5일 폭을 폭 계산에 추가', t, y_, side, [], ['park1', 'park5'], why='범위를 최근 변동에 더 빨리 맞추기')
    has_nq = D['nq_am'].notna().to_numpy(); has_es = D['es_kr'].notna().to_numpy()
    if has_nq.sum() > 250:
        for t, col in (('fo', 'nq_am'), ('post', 'nq_am9')):
            for side, y_ in (('up', 'S_up_c'), ('dn', 'S_dn_c')):
                chall('06시 뒤 나스닥선물 움직임 추가', t, y_, side, [col], ['abs_' + col], sub=has_nq, start=150, step=5, why='야간선물 마감(06:00) 뒤의 미국 시간외 소식 반영')
            chall('06시 뒤 나스닥선물 움직임 추가(종가 방향)', t, 'S_cc', 'up', [col], [], sub=has_nq, start=150, step=5, why='방향 예측 보강')
    if has_es.sum() > 250:
        for side, y_ in (('up', 'S_up_c'), ('dn', 'S_dn_c')):
            chall('한국 장중(09~16시) 미국선물 움직임 추가', 'eve', y_, side, ['es_kr'], [], sub=has_es, start=150, step=5, why='전날 저녁 판에 방향 정보 넣기')
        chall('한국 장중(09~16시) 미국선물 움직임 추가(종가 방향)', 'eve', 'S_cc', 'up', ['es_kr'], [], sub=has_es, start=150, step=5, why='전날 저녁 방향 예측 보강')
    # 도전자 J-1206-2(2026-12-07 검증단): 일정 변수 1단계 — 월물 옵션 만기일·미국 고용 발표 밤을 폭 계산에 0/1 로 더함
    if D['ev_opx'].notna().all():
        print('일정 변수 날 수 · 옵션 만기', int(D['ev_opx'].sum()), '· 고용 발표', int(D['ev_nfp'].sum()), flush=True)
        for t in ('eve', 'pre'):
            for side, y_ in (('up', 'S_up_c'), ('dn', 'S_dn_c')):
                chall('일정 변수(옵션 만기일·미국 고용 발표 밤) 추가', t, y_, side, [], ['ev_opx', 'ev_nfp'], why='예정된 일이 있는 날의 큰 변동(J-1206-2)')
    # 도전자 J-1206-1(2026-12-16 검증단): 옵션 기울기(풋 − 콜 내재변동성, 지난 250일 평균 대비)를 저가 쪽 폭 계산에 더함 — 아침 판(06:50·08:50·09:10)
    if D['skew_d'].notna().sum() > 1500:
        for t in ('pre', 'fo', 'post'):
            chall('옵션 기울기(풋−콜 변동성, 250일 평균 대비) 저가 폭에 추가', t, 'S_dn_c', 'dn', [], ['skew_d'], why='아래쪽 꼬리를 옵션 시장이 먼저 값을 매기는가(J-1206-1)')
    # 도전자 J-1205-P1(2026-12-07 검증단, 모의투자 연구소 제안): 시가→종가(장중) 방향
    #   ① 판마다 같은 입력으로 목표만 '시가 대비 종가'로 바꾼 방향 확률이 지난 250일 시가→종가 상승 비율(기준선)보다 나은가
    #   ② 06:50판 입력에 시가 갭(크기·방향)을 더한 장중 방향(= 09:10 에 낼 수 있는 값)이 갭 없는 꼴보다 나은가
    try:
        yo = D['S_oc'].to_numpy(float); ho = np.where(np.isnan(yo), np.nan, (yo > 0).astype(float))
        base_oc = pd.Series(ho).shift(1).rolling(250, min_periods=120).mean().to_numpy(); cc = C['challenger']; OC = {}
        for t in ('eve', 'pre', 'fo', 'post'):
            mu, sc = feats(t, 'S', False); w = walk_full(D, 'S_oc', 'up', mu, sc, lv=np.array([0.0])); po = w['P'][:, 0]
            b0 = np.where(np.isnan(base_oc) | np.isnan(ho), np.nan, (base_oc - ho) ** 2); b1 = np.where(np.isnan(po) | np.isnan(ho), np.nan, (po - ho) ** 2)
            o = dict(name='시가→종가(장중) 방향 확률 — 기준선(지난 250일 상승 비율) 대비', board=BOARD[t], target='S_oc', why='모의투자 연구소 진단: 방향 실력이 시가 갭에 몰려 있는지(J-1205-P1 ①)', segs={})
            for nm, m in SG.items():
                mm = m & ~np.isnan(b0) & ~np.isnan(b1)
                x = stage(b1, b0, mm)
                if x: o['segs'][nm] = dict(x, acc=rn(100 * np.mean((po[mm] > .5) == (ho[mm] > .5)), 1), acc_base=rn(100 * max(ho[mm].mean(), 1 - ho[mm].mean()), 1), up=rn(100 * ho[mm].mean(), 1), auc=auc(po[mm], ho[mm]))
            v, h_ = o['segs'].get('검증(2016-01~2021-06)'), o['segs'].get('보류(2021-06~)')
            o['verdict'] = '통과' if (v and h_ and v['imp'] >= cc['min_imp'] and h_['imp'] >= cc['min_imp'] and h_['p'] < cc['p']) else '통과 못 함'
            j = len(XM); XM.append(dict(i=j, name=o['name'], board=o['board'], target='S_oc', full=True, verdict=o['verdict'])); XC[f'ch|{j}|ix'] = idx.astype(str); XC[f'ch|{j}|b0'] = b0; XC[f'ch|{j}|b1'] = b1
            res['chall'].append(o); OC[t] = o['segs'].get('보류(2021-06~)'); print('도전자', o['name'], o['board'], o['verdict'], {k: (v_['imp'], v_['p'], v_.get('acc')) for k, v_ in o['segs'].items()}, flush=True)
        res['dir_oc'] = dict(by_board=OC, note='시가→종가(장중) 방향. J-1205-P1. imp = 기준선(지난 250일 시가→종가 상승 비율)보다 Brier 가 몇 % 낮은가')
        chall('06:50판 입력 + 시가 갭(크기·방향) → 장중 방향', 'pre', 'S_oc', 'up', ['S_gap'], ['abs_gap'], why='09:10 에 아는 시가 갭이 남은 장 방향을 알려 주는가(J-1205-P1 ②)')
    except Exception as e: print('시가→종가 방향 시험 실패', repr(e)[:200], flush=True)
    # 도전자 J-1207-P1(2026-12-08 검증단, 모의투자 연구소 제안): 갭이 큰 날(|갭|≥1%) 갭 방향 도달 확률의 과신
    #   ① 맞춤표: 갭 방향 +1%·+3%(−1%·−3%) 칸의 평균 확률과 실제 도달 비율, Brier — 갭 큰 날 대 작은 날(갭은 사후 분류)
    #   ② 꺾임 항: |갭|≥1% 일 때만 갭 값을 갖는 칸(gbig = 갭·1[|갭|≥1])을 위치에 더해 큰 갭의 기울기를 따로 맞춤(09:10판 = 현물 시가 갭, 08:50판 = 선물 시가 갭)
    try:
        g_ = D['S_gap']; D['gbig'] = g_.where(g_.abs() >= 1, 0.0).where(g_.notna()); fg_ = D['F_gap']; D['fgbig'] = fg_.where(fg_.abs() >= 1, 0.0).where(fg_.notna())
        gv = g_.to_numpy(float); GC = {}
        for t in ('pre', 'b0810', 'fo', 'post'):
            for side in ('up', 'dn'):
                if (t, side) not in W: continue
                P_ = W[(t, side)]['P']; Hs = H[side]; base_m = (SG['보류(2021-06~)'] if t != 'b0810' else np.ones(n, bool)) & ~np.isnan(gv)
                big = base_m & ((gv >= 1) if side == 'up' else (gv <= -1)); small = base_m & (np.abs(gv) < 1)
                for L in (1.0, 3.0):
                    j = int(np.argmin(np.abs(SCORE_LV - L))); p_ = P_[:, j]; hh = Hs[:, j]; ok = ~np.isnan(p_) & ~np.isnan(hh)
                    row = {}
                    for nm, m in (('갭 방향 큰 날', big & ok), ('갭 작은 날', small & ok)):
                        if m.sum() >= 10: row[nm] = dict(n=int(m.sum()), p=rn(100 * p_[m].mean(), 1), hit=rn(100 * hh[m].mean(), 1), brier=rn(float(np.mean((p_[m] - hh[m]) ** 2)), 4))
                    if row: GC[f"{BOARD.get(t, t)} {'+' if side == 'up' else '−'}{L:g}%"] = row
        res['gap_cal'] = dict(rows=GC, note='J-1207-P1 ①. 갭 = 그날 현물 시가 갭(사후 분류). 08:10판 외에는 보류 구간(2021-06~). p = 판이 낸 평균 도달 확률, hit = 실제 도달 비율(%)')
        print('갭 맞춤표', json.dumps(GC, ensure_ascii=False)[:1500], flush=True)
        for t, col in (('post', 'gbig'), ('fo', 'fgbig')):
            for side, y_ in (('up', 'S_up_c'), ('dn', 'S_dn_c')):
                chall('갭 큰 날 꺾임 항(|갭|≥1% 기울기 따로)', t, y_, side, [col], [], why='큰 갭이 장중으로 이어 붙어 갭 방향 도달 확률이 과하게 나오는지(J-1207-P1)')
    except Exception as e: print('갭 큰 날 시험 실패', repr(e)[:200], flush=True)
    # 도전자 J-1203-8(2026-12-03 검증단): 확률 다시 맞추기 — 그날 전 500일의 (낸 확률, 실제)로 칸마다 단조 맞춤표를 만들어 다시 맞춤(전진)
    def pav_fit(x, h):
        o_ = np.argsort(x, kind='mergesort'); V = []; Wt = []; SX = []
        for xv, hv in zip(x[o_], h[o_]):
            V.append(float(hv)); Wt.append(1.0); SX.append(float(xv))
            while len(V) > 1 and V[-2] > V[-1]:
                w_ = Wt[-2] + Wt[-1]; V[-2] = (V[-2] * Wt[-2] + V[-1] * Wt[-1]) / w_; SX[-2] += SX[-1]; Wt[-2] = w_; V.pop(); Wt.pop(); SX.pop()
        return np.array(SX) / np.array(Wt), np.array(V)

    def recal(P, Hm, win=500, min_n=250, step=21):
        R = np.full_like(P, np.nan)
        for i in range(0, len(P), step):
            for j in range(P.shape[1]):
                ii = np.where(~np.isnan(P[:i, j]) & ~np.isnan(Hm[:i, j]))[0][-win:]
                if len(ii) < min_n: continue
                bx, bv = pav_fit(P[ii, j], Hm[ii, j]); R[i:i + step, j] = np.interp(P[i:i + step, j], bx, bv)
        return np.minimum.accumulate(R, axis=1)                          # 칸 사이 순서(+0.5% ≥ +1% ≥ …) 지키기
    try:
        for side, y_ in (('up', 'S_up_c'), ('dn', 'S_dn_c')):
            P1 = recal(W[('pre', side)]['P'], H[side]); b0 = B[('pre', side)]; b1 = brier(P1, H[side])
            o = dict(name='확률 다시 맞추기(단조 보정, 지난 500일)', board='06:50판', target=y_, why='특정 확률대의 지나친 확신을 지난 날들의 맞춤표로 바로잡기(J-1203-8)', segs={})
            for nm, m in SG.items():
                x = stage(b1, b0, m)
                if x: o['segs'][nm] = x
            v, h_ = o['segs'].get('검증(2016-01~2021-06)'), o['segs'].get('보류(2021-06~)'); cc = C['challenger']
            o['verdict'] = '통과' if (v and h_ and v['imp'] >= cc['min_imp'] and h_['imp'] >= cc['min_imp'] and h_['p'] < cc['p']) else '통과 못 함'
            o['reli_new'] = {str(lv): reli(P1[:, j], H[side][:, j], SG['보류(2021-06~)']) for lv, j in zip(REP, RJ)}
            j = len(XM); XM.append(dict(i=j, name=o['name'], board=o['board'], target=y_, full=True, verdict=o['verdict'])); XC[f'ch|{j}|ix'] = idx.astype(str); XC[f'ch|{j}|b0'] = b0; XC[f'ch|{j}|b1'] = b1
            res['chall'].append(o); print('도전자', o['name'], o['board'], y_, o['verdict'], {k: (v_['imp'], v_['p']) for k, v_ in o['segs'].items()}, flush=True)
    except Exception as e: print('확률 다시 맞추기 시험 실패', repr(e)[:200], flush=True)
    # 08:50판을 08:45 개장 뒤 자료로만 맞추면(지금은 2009년부터 전부)
    try:
        sub = idx >= '2023-07-31'; X = D[sub]
        for side, y_ in (('up', 'S_up_c'), ('dn', 'S_dn_c')):
            mu, sc = feats('fo', 'S', False); w1 = walk_full(X, y_, side, mu, sc, start=250, step=21); P1 = np.full((n, len(SCORE_LV)), np.nan); P1[sub] = w1['P']; b1 = brier(P1, H[side])
            x = stage(b1, B[('fo', side)], np.ones(n, bool))
            res['chall'].append(dict(name='08:50판을 선물 08:45 개장 뒤 자료로만 학습', board='08:50판', target=y_, why='2023-07 전에는 선물 시가가 09:00 값이라 성격이 다름',
                                     segs={'08:45 개장 뒤 학습분이 있는 날': x} if x else {}, verdict=('관찰 · 유망' if (x and x['imp'] >= C['challenger']['min_imp'] and x['p'] < C['challenger']['p']) else '관찰 · 뚜렷하지 않음')))
    except Exception as e: print('08:50판 학습 구간 시험 실패', repr(e)[:200], flush=True)
    for k_ in list(iinfo):
        if k_.startswith('chall_'):
            v = iinfo[k_]; res['chall'].append(dict(name='한국 장중 미국선물(09시→그 시각) 추가(남은 장 방향)', board=BOARD.get('b' + k_[6:10], k_), target=k_[6:], why='장중 판에 방향 정보 넣기',
                                                    segs={'1분봉 시기': v}, verdict='관찰 · 유망' if (v.get('imp') is not None and v['imp'] >= C['challenger']['min_imp'] and v.get('p', 1) < C['challenger']['p']) else '관찰 · 뚜렷하지 않음'))
        elif k_.startswith('mom_'):                                       # J-1206-3 장 초반 움직임 → 남은 장 방향(이력 짧음 → 관찰 등급, 시험 150일 이상이어야 '유망')
            v = iinfo[k_]; cc = C['challenger']; ok_ = v.get('imp') is not None and v['imp'] >= cc['min_imp'] and v.get('p', 1) < cc['p'] and v.get('n_test', 0) >= cc['min_days_short']
            res['chall'].append(dict(name='장 초반 움직임(시가→그 시각) 추가(남은 장 방향)', board=BOARD.get('b' + k_[4:8], k_), target=k_[4:], why='장 초반 방향이 남은 장으로 이어지는가(J-1206-3, Gao 2018)',
                                     segs={'1분봉 시기': v}, verdict=('관찰 · 유망' if ok_ else '관찰 · 뚜렷하지 않음') if 'error' not in v else '자료 부족'))
            print('도전자 J-1206-3', k_, v, flush=True)
    for side in ('up', 'dn'):                                            # 08:10판 + 나스닥선물(같은 날끼리)
        if ('b0810+nq', side) in B and ('b0810@nq', side) in B:
            x = stage(B[('b0810+nq', side)], B[('b0810@nq', side)], np.ones(n, bool), L=5)
            res['chall'].append(dict(name='06시 뒤 나스닥선물 움직임 추가', board='08:10판', target='S_up_c' if side == 'up' else 'S_dn_c', why='프리마켓 판에 미국 시간외 소식 반영', segs={'1분봉 시기': x} if x else {},
                                     verdict='관찰 · 유망' if (x and x['imp'] >= C['challenger']['min_imp'] and x['p'] < C['challenger']['p']) else '관찰 · 뚜렷하지 않음'))
    # 도전자 J-1209-L1(2026-12-10 검증단, 대시보드 연구소 제안): 통합 결론의 밤사이 판(야간선물 등락·간밤 S&P500)을
    #   '과거 대비 자리 5칸'(verdict/build.py 의 to_bins + wf_prob 그대로) 대신 걷기 전진 로지스틱 한 줄(연속값)로 읽으면 1거래일 방향·시가 갭 확률이 나아지는가.
    #   판 하나씩(합치기 전 확률)을 같은 날끼리 견줌. 로지스틱은 그날 앞까지 결과가 나온 날로만 5거래일마다 다시 맞춤(값은 지난 값의 1~99% 자리로 자름, 약한 능선 벌점).
    #   야간선물은 기록이 2025-06 부터라 '관찰' 등급만(잠금 기준 rule_short). 따로 두 값의 부호가 엇갈린 날 · 야간선물이 칸 경계 ±0.1%p 안인 날을 건수와 함께 봄.
    try:
        from verdict.build import to_bins as v_bins, wf_prob as v_wf
        rdv = lambda *p_: pd.read_csv(os.path.join(ROOT, *p_), encoding='utf-8-sig')
        mk = rdv('out', 'market_daily.csv'); mk = mk[mk.kospi.notna()].drop_duplicates('date').reset_index(drop=True); vd = mk.date.astype(str).tolist(); vn = len(vd)
        alv = lambda df, col: df.drop_duplicates('date').set_index('date')[col].reindex(vd).to_numpy(float)
        kf = rdv('docs', 'fo', 'data', 'kr_fut.csv'); nf = rdv('out', 'night_fut.csv'); u2 = rdv('docs', 'fo', 'data', 'us2kr_pts.csv')
        oh = rdv('data', 'idx_ohlc.csv'); oh = oh[oh.idx == 'k200'].drop_duplicates('date').set_index('date').reindex(vd)
        xs = {'night': alv(nf, 'night_pct')}; um = dict(zip(u2.date.astype(str), u2.us_on)); xu = np.full(vn, np.nan)
        for i in range(vn - 1): xu[i] = um.get(vd[i + 1], np.nan)
        xs['us_on'] = xu
        def nxt_up(a_, b_):
            y_ = np.full(vn, np.nan); ok_ = ~np.isnan(a_[1:]) & ~np.isnan(b_[:-1]); y_[:-1][ok_] = (a_[1:][ok_] > b_[:-1][ok_]).astype(float); return y_
        ck = mk.kospi.to_numpy(float); c2 = alv(kf, 'k200'); o2 = oh['open'].to_numpy(float); cl2 = oh['close'].to_numpy(float)
        YV = {'kospi 1거래일': nxt_up(ck, ck), 'k200 1거래일': nxt_up(c2, c2), 'k200 시가 갭': nxt_up(o2, cl2)}
        def wf_logit(x, y, base, step=5, ridge=1.0, min_src=120):
            p_ = np.full(vn, np.nan); beta = None
            for i in range(vn):
                if i % step == 0 or beta is None:
                    ok_ = ~np.isnan(x[:i]) & ~np.isnan(y[:i])          # wf_prob(h=1)과 같게: i 행 앞까지 결과가 나온 날만
                    if ok_.sum() < min_src: beta = None; continue
                    xx = x[:i][ok_]; yy = y[:i][ok_]; lo_, hi_ = np.percentile(xx, [1, 99]); sd_ = max(float(np.std(xx)), 1e-9); z_ = np.clip(xx, lo_, hi_) / sd_
                    A_ = np.column_stack([np.ones(len(z_)), z_]); b_ = np.zeros(2)
                    for _ in range(25):
                        pp_ = 1 / (1 + np.exp(-A_ @ b_)); g_ = A_.T @ (yy - pp_) - ridge * np.array([0.0, b_[1]]); Hm_ = (A_ * (pp_ * (1 - pp_))[:, None]).T @ A_ + ridge * np.diag([1e-6, 1.0])
                        b_ = b_ + np.linalg.solve(Hm_, g_)
                    beta = (b_, lo_, hi_, sd_)
                if beta is None or np.isnan(x[i]): continue
                b_, lo_, hi_, sd_ = beta; p_[i] = 1 / (1 + np.exp(-(b_[0] + b_[1] * np.clip(x[i], lo_, hi_) / sd_)))
            p_[np.isnan(base)] = np.nan; return p_
        def near_edge(x, w=0.1):
            import bisect
            r_ = np.zeros(vn, bool); past = []
            for i, v in enumerate(x):
                if np.isnan(v): continue
                if len(past) >= 60:
                    e_ = np.quantile(past, [0.2, 0.4, 0.6, 0.8]); r_[i] = bool(np.min(np.abs(e_ - v)) <= w)
                bisect.insort(past, v)
            return r_
        vda = np.array(vd); VS = segs(vda); VS['통합 결론 보류(2023~)'] = vda >= '2023-01-01'
        both = ~np.isnan(xs['night']) & ~np.isnan(xs['us_on']); flip = both & (np.sign(xs['night']) * np.sign(xs['us_on']) < 0); edge = near_edge(xs['night'])
        cc = C['challenger']; L1 = {}
        for sid, snm in (('night', '야간선물 등락'), ('us_on', '간밤 S&P500 등락')):
            x = xs[sid]; bins_ = v_bins(x, 'cont')
            for tnm, y in YV.items():
                p0, base0, _ = v_wf(bins_, y, 1); p1 = wf_logit(x, y, base0)
                b0 = np.where(np.isnan(p0) | np.isnan(p1) | np.isnan(y), np.nan, (p0 - y) ** 2); b1 = np.where(np.isnan(b0), np.nan, (p1 - y) ** 2)
                o = dict(name='통합 결론 밤사이 판 연속값 읽기(5칸 → 걷기 전진 로지스틱)', board=f'통합 결론 · {snm}', target=tnm, why='칸 경계 근처 값을 옆 칸 비율로 읽는 문제(J-1209-L1)', segs={})
                okd = ~np.isnan(b0); short = sid == 'night'
                sg_ = {'자료 있는 날 전체': okd} if short else dict(VS)
                sg_.update({'두 값 부호 엇갈린 날': okd & flip, '야간선물 칸 경계 ±0.1%p 안': okd & edge})
                for nm, m in sg_.items():
                    x_ = stage(b1, b0, m, L=10)
                    if x_:
                        mm = m & okd; x_['acc0'] = rn(100 * np.mean((p0[mm] > .5) == (y[mm] > .5)), 1); x_['acc1'] = rn(100 * np.mean((p1[mm] > .5) == (y[mm] > .5)), 1); o['segs'][nm] = x_
                    else: o['segs'][nm] = dict(n=int((m & okd).sum()), note='40일 미만 — 점수 안 냄')
                if short:
                    s_ = o['segs'].get('자료 있는 날 전체') or {}
                    o['verdict'] = '관찰 · 유망' if (s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']) else '관찰 · 뚜렷하지 않음'
                elif (o['segs'].get('검증(2016-01~2021-06)') or {}).get('imp') is None:      # 간밤 S&P500 기록(us2kr_pts)이 2022 부터 촘촘 → 검증 구간 없음 = 이력 짧은 변수(잠금 기준 rule_short)
                    s_ = o['segs'].get('보류(2021-06~)') or {}
                    o['verdict'] = '관찰 · 유망' if (s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']) else '관찰 · 뚜렷하지 않음'
                else:
                    v_, h_ = o['segs'].get('검증(2016-01~2021-06)'), o['segs'].get('보류(2021-06~)')
                    o['verdict'] = '통과' if (v_ and h_ and v_.get('imp') is not None and h_.get('imp') is not None and v_['imp'] >= cc['min_imp'] and h_['imp'] >= cc['min_imp'] and h_['p'] < cc['p']) else '통과 못 함'
                j = len(XM); XM.append(dict(i=j, name=o['name'], board=o['board'], target=tnm, full=not short, verdict=o['verdict'])); XC[f'ch|{j}|ix'] = vda; XC[f'ch|{j}|b0'] = b0; XC[f'ch|{j}|b1'] = b1
                res['chall'].append(o); L1[f'{sid}|{tnm}'] = o
                print('도전자 J-1209-L1', o['board'], tnm, o['verdict'], {k: (v_.get('imp'), v_.get('p'), v_.get('n')) for k, v_ in o['segs'].items()}, flush=True)
        res['verdict_cont'] = dict(note='J-1209-L1. imp = 5칸(지금) 대비 로지스틱 연속값의 Brier 개선 %(양수 = 연속값이 나음). acc0·acc1 = 5칸·연속값 적중률(%).', n_flip=int(flip.sum()), n_edge=int(edge.sum()), n_night=int((~np.isnan(xs['night'])).sum()))
        # 도전자 J-1209-L1 ①단계 + J-1222-L1(2026-12-24 검증단): '합친' 1거래일 확률로 다시 잼.
        #   1거래일(h=1)에 가중을 받는 판은 야간선물·간밤 S&P500 둘뿐(verdict.json sources by.k200/kospi '1' 의 s, 12/24 확인) → 두 판만으로 verdict/build.py 의 pool·skill 을 그대로 써서 지금 합친 확률을 다시 만들고,
        #   같은 날·같은 가중 규칙(s = 전체 기간 skill, ρ·K 는 pool 그대로)으로 도전자와 견줌. 시가 갭 확률(build.py 의 gap)은 식이 달라 이번에는 재지 않음.
        #   ①  간밤 S&P500 만 걷기 전진 로지스틱 연속값(J-1209-L1 의 wf_logit)으로 바꿈 · (가) 두 값 부호가 엇갈린 날 간밤 S&P500 을 뺌(그날 K=1)
        #   (나) 간밤 S&P500 대신 '야간선물로 설명되지 않는 몫'(그날 앞까지의 날로 us_on ~ night 회귀, 60일 이상) — 야간선물 없는 날은 지금 값 그대로.
        #   이력: 간밤 S&P500 검증 구간 없음 · 야간선물 2025-06~ → 잠금 기준 rule_short('관찰' 등급만). ①은 보류(2021-06~), (가)·(나)는 두 판이 다른 날(야간선물 있는 날)로 판정.
        try:
            from verdict.build import pool as v_pool, skill as v_skill
            def v_pool_fix(devs, base, svec, rho):      # verdict/build.py pool 과 같은 식, ρ 만 밖에서 받은 값으로 고정(J-1222-L1 다시 재기, 2026-12-25)
                ids = [i for i, s in enumerate(svec) if s > 0]
                if not ids: return base.copy()
                D = np.vstack([devs[i] for i in ids]); V = ~np.isnan(D); K = V.sum(axis=0); W = np.array([svec[i] for i in ids])[:, None]
                b_ = np.clip(base, 0.02, 0.98); L = np.log(b_ / (1 - b_)) + (np.where(V, D, 0.0) * W).sum(axis=0) / (1 + rho * np.maximum(K - 1, 0))
                return np.clip(1 / (1 + np.exp(-L)), 0.02, 0.98)
            ev0v = vda >= '2018-01-01'; xn_, xu_ = xs['night'], xs['us_on']
            res_u = np.full(vn, np.nan)
            for i in range(vn):
                if np.isnan(xn_[i]) or np.isnan(xu_[i]): continue
                ok_ = ~np.isnan(xn_[:i]) & ~np.isnan(xu_[:i])
                if ok_.sum() < 60: continue
                bb_ = np.polyfit(xn_[:i][ok_], xu_[:i][ok_], 1); res_u[i] = xu_[i] - (bb_[0] * xn_[i] + bb_[1])
            dvf = lambda p_, b_: np.log(np.clip(p_, .02, .98) / (1 - np.clip(p_, .02, .98))) - np.log(np.clip(b_, .02, .98) / (1 - np.clip(b_, .02, .98)))
            PL = {}
            for tnm in ('kospi 1거래일', 'k200 1거래일'):
                y = YV[tnm]; pn0, base0, _ = v_wf(v_bins(xn_, 'cont'), y, 1); pu0, _, _ = v_wf(v_bins(xu_, 'cont'), y, 1); pu1 = wf_logit(xu_, y, base0)
                pr_, _, _ = v_wf(v_bins(res_u, 'cont'), y, 1); pu3 = np.where(np.isnan(xn_), pu0, pr_)
                tk_ = tnm.split()[0]; sk = lambda p_, nm_: v_skill(p_, base0, y, ev0v, 1, (nm_, tk_, 1, 'all'))['s']      # 지금 판(night·us_on)은 build.py 와 같은 난수 열쇠
                sn, su0 = sk(pn0, 'night'), sk(pu0, 'us_on')
                P0, rho0, _ = v_pool([dvf(pn0, base0), dvf(pu0, base0)], base0, [sn, su0])
                du0 = dvf(pu0, base0)
                alts = {'① 간밤 S&P500 연속값(로지스틱)': ([dvf(pn0, base0), dvf(pu1, base0)], [sn, sk(pu1, 'us_on_cont')], False),
                        '(가) 부호 엇갈린 날 간밤 S&P500 뺌': ([dvf(pn0, base0), np.where(flip, np.nan, du0)], [sn, su0], True),
                        '(나) 간밤 S&P500 → 야간선물로 설명 안 되는 몫': ([dvf(pn0, base0), dvf(pu3, base0)], [sn, sk(pu3, 'us_res')], True),
                        "(가') 부호 엇갈린 날 간밤 S&P500 뺌 — ρ 지금 값 고정": ([dvf(pn0, base0), np.where(flip, np.nan, du0)], [sn, su0], True, rho0)}   # 2026-12-25 검증단: ρ 를 고정해 엇갈린 날 효과만 잼(안 엇갈린 날 값은 지금과 같음)
                for anm, t_ in alts.items():
                    dv_, sv_, short_n = t_[:3]
                    P1, rho1 = (v_pool_fix(dv_, base0, sv_, t_[3]), t_[3]) if len(t_) > 3 else v_pool(dv_, base0, sv_)[:2]
                    b0 = np.where(np.isnan(P0) | np.isnan(P1) | np.isnan(y) | np.isnan(base0), np.nan, (P0 - y) ** 2); b1 = np.where(np.isnan(b0), np.nan, (P1 - y) ** 2)
                    okd = ~np.isnan(b0); hasn = okd & ~np.isnan(xn_)
                    o = dict(name='통합 결론 합친 1거래일 확률 — ' + anm, board='통합 결론(합친 확률)', target=tnm, why='J-1209-L1 ①단계 · J-1222-L1 — 판 하나씩이 아니라 합친 확률(pool)에서도 나아지는가',
                             s=dict(night=sn, us_now=su0, us_new=sv_[1]), rho=[rn(rho0, 2), rn(rho1, 2)], segs={})
                    sg_ = dict(VS); sg_.update({'통합 결론 보류(2023~)': okd & (vda >= '2023-01-01'), '야간선물 있는 날': hasn, '두 값 부호 엇갈린 날': okd & flip})
                    for nm, m in sg_.items():
                        x_ = stage(b1, b0, m, L=10)
                        if x_:
                            mm = m & okd; x_['acc0'] = rn(100 * np.mean((P0[mm] > .5) == (y[mm] > .5)), 1); x_['acc1'] = rn(100 * np.mean((P1[mm] > .5) == (y[mm] > .5)), 1); o['segs'][nm] = x_
                        else: o['segs'][nm] = dict(n=int((m & okd).sum()), note='40일 미만 — 점수 안 냄')
                    s_ = o['segs'].get('야간선물 있는 날' if short_n else '보류(2021-06~)') or {}
                    o['verdict'] = '관찰 · 유망' if (s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']) else '관찰 · 뚜렷하지 않음'
                    j = len(XM); XM.append(dict(i=j, name=o['name'], board=o['board'], target=tnm, full=False, verdict=o['verdict'])); XC[f'ch|{j}|ix'] = vda; XC[f'ch|{j}|b0'] = b0; XC[f'ch|{j}|b1'] = b1
                    res['chall'].append(o); PL[f'{anm}|{tnm}'] = o
                    print('도전자 J-1209-L1①/J-1222-L1', anm, tnm, o['verdict'], {k: (v_.get('imp'), v_.get('p'), v_.get('n')) for k, v_ in o['segs'].items()}, flush=True)
            # 도전자 J-1227-J2(2026-12-28 검증단): 합친 '시가 갭' 확률(verdict/build.py gap 식 그대로 — yg = us2kr_pts.gap > 0, skill 은 (id, 'gap') 열쇠·전체 날 mask,
            #   가중을 받는 판은 야간선물·간밤 S&P500 둘(verdict.json gap.src 12/28: am·night20 은 s 0)). 도전자 = 두 값 부호가 엇갈린 날만 간밤 S&P500 뺌 — (가') ρ 지금 값 고정 · (가) ρ 다시 셈(대조).
            #   야간선물 2025-06~ → rule_short('관찰' 등급만), 판정은 '야간선물 있는 날'. 앞·뒤 절반과 엇갈린 날을 따로 냄.
            try:
                gm_ = dict(zip(u2.date.astype(str), u2.gap)); yg = np.full(vn, np.nan)
                for i in range(vn - 1):
                    g_ = gm_.get(vd[i + 1]); yg[i] = np.nan if g_ is None or pd.isna(g_) else float(g_ > 0)
                pn_g, base_g, _ = v_wf(v_bins(xn_, 'cont'), yg, 1); pu_g, _, _ = v_wf(v_bins(xu_, 'cont'), yg, 1)
                ones_ = np.ones(vn, bool)
                sn_g = v_skill(pn_g, base_g, yg, ones_, 1, ('night', 'gap'))['s']; su_g = v_skill(pu_g, base_g, yg, ones_, 1, ('us_on', 'gap'))['s']
                dn_g, du_g = dvf(pn_g, base_g), dvf(pu_g, base_g)
                P0, rho0, _ = v_pool([dn_g, du_g], base_g, [sn_g, su_g])
                GP = {}
                for anm, fixed in (("(가') 부호 엇갈린 날 간밤 S&P500 뺌 — ρ 지금 값 고정", True), ('(가) 부호 엇갈린 날 간밤 S&P500 뺌 — ρ 다시 셈(대조)', False)):
                    P1, rho1, _ = v_pool([dn_g, np.where(flip, np.nan, du_g)], base_g, [sn_g, su_g], rho=(rho0 if fixed else None))
                    b0 = np.where(np.isnan(P0) | np.isnan(P1) | np.isnan(yg) | np.isnan(base_g), np.nan, (P0 - yg) ** 2); b1 = np.where(np.isnan(b0), np.nan, (P1 - yg) ** 2)
                    okd = ~np.isnan(b0); hasn = okd & ~np.isnan(xn_); hix = np.where(hasn)[0]; half_ = np.zeros(vn, bool)
                    if len(hix): half_[hix[:len(hix) // 2]] = True
                    o = dict(name='통합 결론 합친 시가 갭 확률 — ' + anm, board='통합 결론(합친 확률)', target='k200 시가 갭(us2kr_pts.gap)', why='J-1227-J2 — J-1222-L1 (가′) 규칙이 갭 확률에서도 통하는가',
                             s=dict(night=sn_g, us_on=su_g), rho=[rn(rho0, 2), rn(rho1, 2)], segs={})
                    sg_ = dict(VS); sg_.update({'야간선물 있는 날': hasn, '야간선물 있는 날 앞 절반': hasn & half_, '야간선물 있는 날 뒤 절반': hasn & ~half_, '두 값 부호 엇갈린 날': okd & flip})
                    for nm, m in sg_.items():
                        x_ = stage(b1, b0, m, L=10)
                        if x_:
                            mm = m & okd; x_['acc0'] = rn(100 * np.mean((P0[mm] > .5) == (yg[mm] > .5)), 1); x_['acc1'] = rn(100 * np.mean((P1[mm] > .5) == (yg[mm] > .5)), 1); o['segs'][nm] = x_
                        else: o['segs'][nm] = dict(n=int((m & okd).sum()), note='40일 미만 — 점수 안 냄')
                    s_ = o['segs'].get('야간선물 있는 날') or {}; a_ = o['segs'].get('야간선물 있는 날 앞 절반') or {}; z_ = o['segs'].get('야간선물 있는 날 뒤 절반') or {}
                    o['verdict'] = '관찰 · 유망' if (s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']
                                                   and (a_.get('imp') or -1) > 0 and (z_.get('imp') or -1) > 0) else '관찰 · 뚜렷하지 않음'
                    j = len(XM); XM.append(dict(i=j, name=o['name'], board=o['board'], target=o['target'], full=False, verdict=o['verdict'])); XC[f'ch|{j}|ix'] = vda; XC[f'ch|{j}|b0'] = b0; XC[f'ch|{j}|b1'] = b1
                    res['chall'].append(o); GP[anm] = o
                    print('도전자 J-1227-J2', anm, o['verdict'], o['rho'], {k: (v_.get('imp'), v_.get('p'), v_.get('n'), v_.get('acc0'), v_.get('acc1')) for k, v_ in o['segs'].items()}, flush=True)
                res['verdict_gap'] = dict(note="J-1227-J2(2026-12-28). 합친 시가 갭 확률(verdict/build.py gap 식) — imp = 지금 합친 확률 대비 Brier 개선 %(양수 = 도전자가 나음). acc0·acc1 = 지금·도전자 적중률(%). 판정 = 야간선물 있는 날(rule_short) + 앞·뒤 절반 모두 양수.",
                                          s=dict(night=sn_g, us_on=su_g), rho0=rn(rho0, 2), n_flip=int((flip & ~np.isnan(yg)).sum()), rows=GP)
            except Exception as e: print('J-1227-J2 시험 실패', repr(e)[:300], flush=True)
            # 도전자 J-1211-C1(2026-12-29 검증단): 선물옵션 아침 판(fo/data/backtest_k200.csv 의 k200 — 06:37 에 아는 값만으로 낸 걷기 전진 상승 확률)을 통합 결론의 판 하나로 더함.
            #   대기열에 미리 적은 꼴 그대로: 과거 대비 자리 5칸(v_bins) + 같은 걷기 전진(v_wf) + 가중 s = skill(전체 기간). (가) ρ 다시 셈 · (가′) ρ 지금 값 고정(12/27 주간 검토가 붙인 대조).
            #   대상: 코스피·코스피200 1·2거래일. 지금 꼴에서 가중을 받는 판은 1거래일 = 야간선물·간밤 S&P500, 2거래일 = 간밤 S&P500 (verdict.json sources by.*.s 12/29 확인) — 두 판을 모두 넣고 s 가 0 이면 저절로 빠짐.
            #   선물옵션 값이 2023-01~ 뿐이라 rule_short('관찰' 등급만), 판정은 '선물옵션 값 있는 날' + 앞·뒤 절반 모두 양수. 더한 판의 s 를 앞 절반으로만 정해 뒤 절반을 채점한 값(honest)도 함께 냄.
            try:
                fb_ = rdv('fo', 'data', 'backtest_k200.csv'); fb_ = fb_[fb_.tkey == 'k200'].drop_duplicates('base_date', keep='last')
                xf_ = pd.to_numeric(fb_.set_index(fb_.base_date.astype(str)).p_up, errors='coerce').reindex(vd).to_numpy(float)
                FP = {}
                for tk_, c_v in (('kospi', ck), ('k200', c2)):
                    for h_v in (1, 2):
                        y = np.full(vn, np.nan); y[:-h_v] = np.where(np.isnan(c_v[h_v:]) | np.isnan(c_v[:-h_v]), np.nan, (c_v[h_v:] > c_v[:-h_v]).astype(float))
                        pn_, base_, _ = v_wf(v_bins(xn_, 'cont'), y, h_v); pu_, _, _ = v_wf(v_bins(xu_, 'cont'), y, h_v); pf_, _, _ = v_wf(v_bins(xf_, 'cont'), y, h_v)
                        sk = lambda p_, nm_, m_=ev0v: v_skill(p_, base_, y, m_, h_v, (nm_, tk_, h_v, 'all'))
                        kf_ = sk(pf_, 'fo_k200'); sn_, su_, sf_ = sk(pn_, 'night')['s'], sk(pu_, 'us_on')['s'], kf_['s']
                        dn_, du_, df_ = dvf(pn_, base_), dvf(pu_, base_), dvf(pf_, base_)
                        P0, rho0, _ = v_pool([dn_, du_], base_, [sn_, su_]); hasf = ~np.isnan(pf_) & ~np.isnan(y) & ~np.isnan(P0); fix_ = np.where(hasf)[0]; hf_ = np.zeros(vn, bool)
                        if len(fix_): hf_[fix_[:len(fix_) // 2]] = True
                        cor_ = lambda a_: rn(np.corrcoef(a_[hasf & ~np.isnan(a_)], df_[hasf & ~np.isnan(a_)])[0, 1], 2) if (hasf & ~np.isnan(a_)).sum() >= 60 else None
                        for anm, fixed in (("(가') 판 더함 — ρ 지금 값 고정", True), ('(가) 판 더함 — ρ 다시 셈', False)):
                            P1, rho1, _ = v_pool([dn_, du_, df_], base_, [sn_, su_, sf_], rho=(rho0 if fixed else None))
                            b0 = np.where(np.isnan(P0) | np.isnan(P1) | np.isnan(y), np.nan, (P0 - y) ** 2); b1 = np.where(np.isnan(b0), np.nan, (P1 - y) ** 2); okd = ~np.isnan(b0); hf = okd & hasf
                            o = dict(name='통합 결론에 선물옵션 아침 판 더하기 — ' + anm, board='통합 결론(합친 확률)', target=f'{tk_} {h_v}거래일', why='J-1211-C1 — 겹침(ρ)을 빼고도 선물옵션 모형에 남는 정보가 있는가',
                                     s=dict(night=sn_, us_on=su_, fo=sf_), fo_alone={k: kf_.get(k) for k in ('n', 'bss', 't', 'acc', 'acc_base')}, corr=dict(night=cor_(dn_), us_on=cor_(du_)), rho=[rn(rho0, 2), rn(rho1, 2)], segs={})
                            sg_ = {'선물옵션 값 있는 날': hf, '앞 절반': hf & hf_, '뒤 절반': hf & ~hf_, '야간선물 있는 날': hf & ~np.isnan(xn_), '야간선물 없는 날': hf & np.isnan(xn_),
                                   '지금 확률과 선물옵션 방향이 엇갈린 날': hf & ((P0 > .5) != (xf_ > 50))}
                            for nm, m in sg_.items():
                                x_ = stage(b1, b0, m, L=max(10, 2 * h_v))
                                if x_:
                                    x_['acc0'] = rn(100 * np.mean((P0[m] > .5) == (y[m] > .5)), 1); x_['acc1'] = rn(100 * np.mean((P1[m] > .5) == (y[m] > .5)), 1); o['segs'][nm] = x_
                                else: o['segs'][nm] = dict(n=int(m.sum()), note='40일 미만 — 점수 안 냄')
                            sh_ = sk(pf_, 'fo_k200', ev0v & hf_)['s']; P2 = v_pool([dn_, du_, df_], base_, [sn_, su_, sh_], rho=(rho0 if fixed else None))[0]
                            z2 = stage(np.where(np.isnan(b0), np.nan, (P2 - y) ** 2), b0, hf & ~hf_, L=max(10, 2 * h_v)); o['honest'] = dict(s_fo=sh_, **(z2 or {}))
                            s_ = o['segs']['선물옵션 값 있는 날']; a_ = o['segs']['앞 절반']; z_ = o['segs']['뒤 절반']
                            o['verdict'] = '관찰 · 유망' if (s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']
                                                           and (a_.get('imp') or -1) > 0 and (z_.get('imp') or -1) > 0) else '관찰 · 뚜렷하지 않음'
                            j = len(XM); XM.append(dict(i=j, name=o['name'], board=o['board'], target=o['target'], full=False, verdict=o['verdict']))
                            XC[f'ch|{j}|ix'] = vda; XC[f'ch|{j}|b0'] = np.where(hf, b0, np.nan); XC[f'ch|{j}|b1'] = np.where(hf, b1, np.nan)
                            res['chall'].append(o); FP[f"{anm}|{o['target']}"] = o
                            print('도전자 J-1211-C1', anm, o['target'], o['verdict'], o['s'], o['rho'], o['corr'], {k: (v_.get('imp'), v_.get('p'), v_.get('n'), v_.get('acc0'), v_.get('acc1')) for k, v_ in o['segs'].items()}, '정직', o['honest'], flush=True)
                res['verdict_fo'] = dict(note="J-1211-C1(2026-12-29). 통합 결론(두 판 합침)에 선물옵션 아침 판을 더했을 때 — imp = 지금 합친 확률 대비 Brier 개선 %(양수 = 더한 쪽이 나음). honest = 더한 판의 가중을 앞 절반으로만 정하고 뒤 절반을 채점.", rows=FP)
            except Exception as e: print('J-1211-C1 시험 실패', repr(e)[:300], flush=True)
            res['verdict_pool'] = dict(note='J-1209-L1 ①단계·J-1222-L1(2026-12-24). 합친 1거래일 확률(verdict/build.py pool·skill 그대로, 1거래일에 가중을 받는 두 판만) — imp = 지금 합친 확률 대비 Brier 개선 %(양수 = 도전자가 나음). acc0·acc1 = 지금·도전자 적중률(%).',
                                       n_flip=int(flip.sum()), n_res=int((~np.isnan(res_u)).sum()), rows=PL)
        except Exception as e: print('J-1209-L1①/J-1222-L1 시험 실패', repr(e)[:300], flush=True)
    except Exception as e: print('J-1209-L1 시험 실패', repr(e)[:300], flush=True)
    # 도전자 J-1211-C2(2026-12-11 검증단, Claude 대화 제안): 선물옵션 코스피200 예상 저점의 치우침 보정.
    #   fo/data/backtest_k200.csv(판 k200e·k200n·k200·k200o, 판마다 약 250일)의 저가 80% 범위(l_lo~l_hi)를
    #   그날 전에 결과가 난 날(target ≤ base_date)의 저가 오차((실제 저점 − 예상 저점) ÷ 기준 종가, %) 가운데 값만큼 옮김(창 20·60·120일, 걷기 전진).
    #   점수 = 잠금 기준 score.range 구간 점수(폭 + 10 × 벗어난 만큼, % 단위). 이력이 짧아 '관찰' 등급만(rule_short). 앞·뒤 절반과 포함률을 함께 적음.
    try:
        fb = pd.read_csv(os.path.join(ROOT, 'fo', 'data', 'backtest_k200.csv'))
        cc = C['challenger']; C2 = {}
        for tk, g in fb.groupby('tkey'):
            g = g.sort_values('target').reset_index(drop=True); bc = g.base_close.to_numpy(float)
            lo = g.l_lo.to_numpy(float) / bc * 100 - 100; hi = g.l_hi.to_numpy(float) / bc * 100 - 100; md = g.pred_l.to_numpy(float) / bc * 100 - 100
            y = g.act_l.to_numpy(float) / bc * 100 - 100; err = y - md; tg = g.target.astype(str).to_numpy().astype('U10'); bd = g.base_date.astype(str).to_numpy().astype('U10'); nn = len(g)
            isc = lambda L_, H_: (H_ - L_) + (2 / 0.2) * np.maximum(L_ - y, 0) + (2 / 0.2) * np.maximum(y - H_, 0)
            b0 = isc(lo, hi)
            for N in (20, 60, 120):
                sh = np.full(nn, np.nan)
                for i in range(nn):
                    past = err[(tg <= bd[i]) & ~np.isnan(err)]
                    if len(past) >= N: sh[i] = float(np.median(past[-N:]))
                b1 = np.where(np.isnan(sh), np.nan, isc(lo + sh, hi + sh)); okd = ~np.isnan(b1) & ~np.isnan(b0)
                o = dict(name='선물옵션 저가 치우침 보정(걷기 전진 가운데 값)', board=f'선물옵션 {tk}', target=f'저가 80% 범위 · 창 {N}일', why='실제 저점이 예상보다 낮게 나오는 치우침(J-1211-C2)', segs={})
                ii = np.where(okd)[0]; half = ii[len(ii) // 2] if len(ii) else 0
                for nm, m in (('시험한 날 전체', okd), ('앞 절반', okd & (np.arange(nn) < half)), ('뒤 절반', okd & (np.arange(nn) >= half))):
                    x_ = stage(b1, b0, m, L=5)
                    if x_:
                        x_['cover0'] = rn(100 * np.mean((y[m] >= lo[m]) & (y[m] <= hi[m])), 1); x_['cover1'] = rn(100 * np.mean((y[m] >= lo[m] + sh[m]) & (y[m] <= hi[m] + sh[m])), 1)
                        x_['shift'] = rn(float(np.mean(sh[m])), 2); o['segs'][nm] = x_
                    else: o['segs'][nm] = dict(n=int(m.sum()), note='40일 미만 — 점수 안 냄')
                s_ = o['segs'].get('시험한 날 전체') or {}; f_ = o['segs'].get('앞 절반') or {}; k_ = o['segs'].get('뒤 절반') or {}
                good = (s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']
                        and (f_.get('imp') or -1) > 0 and (k_.get('imp') or -1) > 0)
                o['verdict'] = '관찰 · 유망' if good else '관찰 · 뚜렷하지 않음'
                j = len(XM); XM.append(dict(i=j, name=o['name'], board=o['board'], target=o['target'], full=False, verdict=o['verdict']))
                XC[f'ch|{j}|ix'] = tg; XC[f'ch|{j}|b0'] = np.where(okd, b0, np.nan); XC[f'ch|{j}|b1'] = np.where(okd, b1, np.nan)
                res['chall'].append(o); C2[f'{tk}|{N}'] = o
                print('도전자 J-1211-C2', tk, N, o['verdict'], {k: (v_.get('imp'), v_.get('p'), v_.get('n'), v_.get('cover0'), v_.get('cover1')) for k, v_ in o['segs'].items()}, flush=True)
        res['fo_lowbias'] = dict(note='J-1211-C2. imp = 지금 범위 대비 옮긴 범위의 구간 점수 개선 %(양수 = 옮긴 쪽이 나음). cover0·cover1 = 옮기기 전·후 80% 범위 포함률(%), shift = 평균 옮긴 폭(%, 음수 = 아래로).', n_rows=int(len(fb)))
    except Exception as e: print('J-1211-C2 시험 실패', repr(e)[:300], flush=True)
    # 도전자 J-1213-L1(2026-12-14 검증단, 대시보드 연구소 제안): 08:10판이 프리마켓 08:10 값(pm10)을 줄여 읽는 것 — ② pm10 그대로(계수 1, 폭은 지금 꼴)
    #   ③ |pm10| 또는 |night| > 1.5% 인 날만 ②. 같은 날·같은 칸(대표 0.1~5% 50칸 Brier)과 80% 범위 구간 점수로 지금 꼴과 견줌. 이력 약 1년이라 '관찰' 등급만(rule_short).
    try:
        cc = C['challenger']; JR = dict(note='J-1213-L1. imp = 지금 꼴 대비 개선 %(양수 = 새 꼴이 나음). gap = 시가 갭 예측 자체(mae = 가운데 값 오차, is = 80% 범위 구간 점수, ratio_pred·ratio_act = 예측 가운데 값·실제 갭 ÷ pm10 의 가운데 값).', gap=J13['gap'], err=J13['err'], boards={})
        bigd = J13['big'] if J13['big'] is not None else np.zeros(n, bool)
        for key_, nm_ in (('b0810+pmfix', '08:10판 프리마켓 값 그대로(계수 1)'), ('b0810+pmmix', '08:10판 프리마켓 값 그대로 — 큰 날(|pm10|·|night|>1.5%)만')):
            for side in ('up', 'dn'):
                if (key_, side) not in B or ('b0810', side) not in B: continue
                b0, b1 = B[('b0810', side)], B[(key_, side)]; okd = ~np.isnan(b0) & ~np.isnan(b1)
                o = dict(name=nm_, board='08:10판', target='S_up_c' if side == 'up' else 'S_dn_c', why='08:10판이 프리마켓 값을 줄여 읽어 갭을 작게 보는지(J-1213-L1)', segs={})
                for sn, m in (('시험한 날 전체', okd), ('큰 날(|pm10|·|night|>1.5%)', okd & bigd), ('그 밖의 날', okd & ~bigd)):
                    x_ = stage(b1, b0, m, L=5)
                    if x_: x_['band_base'] = band(W[('b0810', side)]['Q'], Y[side], m); x_['band_new'] = band(W[(key_, side)]['Q'], Y[side], m); o['segs'][sn] = x_
                    else: o['segs'][sn] = dict(n=int(m.sum()), note='40일 미만 — 점수 안 냄')
                s_ = o['segs'].get('시험한 날 전체') or {}
                o['verdict'] = '관찰 · 유망' if (s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']) else '관찰 · 뚜렷하지 않음'
                j = len(XM); XM.append(dict(i=j, name=nm_, board='08:10판', target=o['target'], full=False, verdict=o['verdict']))
                XC[f'ch|{j}|ix'] = idx.astype(str); XC[f'ch|{j}|b0'] = np.where(okd, b0, np.nan); XC[f'ch|{j}|b1'] = np.where(okd, b1, np.nan)
                res['chall'].append(o); JR['boards'][f'{key_}|{side}'] = o
                print('도전자 J-1213-L1', key_, side, o['verdict'], {k: (v_.get('imp'), v_.get('p'), v_.get('n')) for k, v_ in o['segs'].items()}, flush=True)
        res['pm_gap'] = JR; print('J-1213-L1 갭', json.dumps(J13['gap'], ensure_ascii=False)[:1500], flush=True)
    except Exception as e: print('J-1213-L1 시험 실패', repr(e)[:300], flush=True)
    # 도전자 J-1222-J1(2026-12-23 검증단): 08:10판 vol+flow 꼴(bdev 를 쓰는 꼴, 12/02~12/21 학습분)에서 bdev 를 그날 전 학습 구간 1~99% 분위로 자르면 나아지는가.
    #   본 비교 = 자름(b0810+vfclip) 대 그대로(b0810+vf), 같은 날·같은 칸. 참고 = 자름 대 지금 꼴(b0810, 지금 use). 이력 약 1년 → '관찰' 등급만(rule_short) + 앞·뒤 절반 모두 나아야 '유망'.
    try:
        cc = C['challenger']; JR2 = dict(note='J-1222-J1. imp = 비교 대상 대비 개선 %(양수 = 자른 쪽이 나음). 잘린 날 = 시험 날의 bdev 가 그날 전 학습 구간 1~99% 분위 밖. 교체 뒤 = 분기 만기일 뒤 10거래일 안의 대상일.', err=J22['err'], boards={})
        clipd = J22['clip'] if J22['clip'] is not None else np.zeros(n, bool); rolld = J22['roll'] if J22['roll'] is not None else np.zeros(n, bool)
        for side in ('up', 'dn'):
            for base_, nm_ in (('b0810+vf', '08:10판 bdev 1~99% 분위로 자름(vol+flow 꼴 그대로 대비)'), ('b0810', '08:10판 vol+flow 꼴 + bdev 자름(지금 꼴 대비, 참고)')):
                if ('b0810+vfclip', side) not in B or (base_, side) not in B: continue
                b0, b1 = B[(base_, side)], B[('b0810+vfclip', side)]; okd = ~np.isnan(b0) & ~np.isnan(b1); wi = np.where(okd)[0]
                h1 = np.zeros(n, bool); h2 = np.zeros(n, bool)
                if len(wi): h1[wi[:len(wi) // 2]] = True; h2[wi[len(wi) // 2:]] = True
                o = dict(name=nm_, board='08:10판', target='S_up_c' if side == 'up' else 'S_dn_c', why='월물 교체 직후 베이시스 이상값이 현물 고가 가운데 값을 끌어내림(U-1221-5, J-1222-J1)', segs={})
                for sn, m in (('시험한 날 전체', okd), ('앞 절반', okd & h1), ('뒤 절반', okd & h2), ('잘린 날', okd & clipd), ('교체 뒤 10거래일', okd & rolld)):
                    x_ = stage(b1, b0, m, L=5)
                    if x_: x_['band_base'] = band(W[(base_, side)]['Q'], Y[side], m); x_['band_new'] = band(W[('b0810+vfclip', side)]['Q'], Y[side], m); o['segs'][sn] = x_
                    else: o['segs'][sn] = dict(n=int(m.sum()), note='40일 미만 — 점수 안 냄', new=rn(np.nanmean(b1[m]), 5) if m.any() else None, prev=rn(np.nanmean(b0[m]), 5) if m.any() else None)
                s_ = o['segs'].get('시험한 날 전체') or {}; f_ = o['segs'].get('앞 절반') or {}; g_ = o['segs'].get('뒤 절반') or {}
                ok_ = s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short'] and (f_.get('imp') or -1) > 0 and (g_.get('imp') or -1) > 0
                o['verdict'] = '관찰 · 유망' if ok_ else '관찰 · 뚜렷하지 않음'
                j = len(XM); XM.append(dict(i=j, name=nm_, board='08:10판', target=o['target'], full=False, verdict=o['verdict']))
                XC[f'ch|{j}|ix'] = idx.astype(str); XC[f'ch|{j}|b0'] = np.where(okd, b0, np.nan); XC[f'ch|{j}|b1'] = np.where(okd, b1, np.nan)
                res['chall'].append(o); JR2['boards'][f'{base_}|{side}'] = o
                print('도전자 J-1222-J1', base_, side, o['verdict'], {k: (v_.get('imp'), v_.get('p'), v_.get('n')) for k, v_ in o['segs'].items()}, flush=True)
        res['bdev_clip'] = JR2
    except Exception as e: print('J-1222-J1 시험 실패', repr(e)[:300], flush=True)
    # 도전자 J-1211-L1(2026-12-15 검증단, 대시보드 연구소 제안): 선물옵션 코스피200 고점·저점 80% 범위의 폭을 '밤사이 움직임 크기'에 따라 넓히고 좁힘.
    #   x = |야간선물 등락|(out/night_fut.csv night_pct, 기준일 밤 · 2025-06~), 없으면 |간밤 S&P500|(docs/fo/data/us2kr_pts.csv us_on, 대상일 키).
    #   ① 양쪽: 범위 = 가운데 값 ± s × (지금 반폭), s = a + b·x  ② 움직인 쪽만: 등락 부호 쪽 반폭만 s 배(반대쪽은 그대로).
    #   (a, b)는 그날 전에 결과가 난 날(target ≤ base_date)만으로 격자(a 0.6~1.4, b 0~0.5)에서 구간 점수가 가장 낮은 것(120일 이상, 5일마다 다시 맞춤).
    #   판 k200n·k200·k200o 에 적용. 대조군 k200e(전날 저녁 판)는 밤 값을 모르므로 하루 앞 x(그 저녁에 이미 아는 전날 밤 크기)로 같은 일을 함.
    #   점수 = 잠금 기준 score.range 구간 점수. '유망' = 전체 개선 ≥ min_imp·p < p·날 수 ≥ min_days_short·앞뒤 절반 모두 + · 포함률 78~82% 안. 이력 짧은 변수라 '관찰' 등급만(rule_short).
    try:
        fb = pd.read_csv(os.path.join(ROOT, 'fo', 'data', 'backtest_k200.csv'))
        nfm = pd.read_csv(os.path.join(ROOT, 'out', 'night_fut.csv'), encoding='utf-8-sig').drop_duplicates('date', keep='last'); nfm = dict(zip(nfm.date.astype(str), nfm.night_pct.astype(float)))
        u2m = pd.read_csv(os.path.join(ROOT, 'docs', 'fo', 'data', 'us2kr_pts.csv'), encoding='utf-8-sig'); u2m = dict(zip(u2m.date.astype(str), u2m.us_on.astype(float)))
        cc = C['challenger']; LR = dict(note='J-1211-L1. imp = 지금 범위 대비 폭을 바꾼 범위의 구간 점수 개선 %(양수 = 새 범위가 나음). cover0·cover1 = 바꾸기 전·후 80% 범위 포함률(%). ab = 마지막으로 맞춘 (a, b). 대조군 k200e 는 하루 앞 x.', rows={})
        AG = np.round(np.arange(0.6, 1.41, 0.1), 2); BG = np.round(np.arange(0.0, 0.51, 0.05), 2)
        for tk, g in fb.groupby('tkey'):
            g = g.sort_values('target').reset_index(drop=True); bc = g.base_close.to_numpy(float); nn = len(g)
            tg = g.target.astype(str).to_numpy().astype('U10'); bd = g.base_date.astype(str).to_numpy().astype('U10')
            sx = np.array([nfm.get(b_, np.nan) for b_ in bd]); ux = np.array([u2m.get(t_, np.nan) for t_ in tg]); sx = np.where(np.isnan(sx), ux, sx)
            if tk == 'k200e': sx = np.concatenate([[np.nan], sx[:-1]])
            ax = np.abs(sx)
            for col, nm_side in (('h', '고가'), ('l', '저가')):
                md = getattr(g, f'pred_{col}').to_numpy(float) / bc * 100 - 100; lo = getattr(g, f'{col}_lo').to_numpy(float) / bc * 100 - 100; hi = getattr(g, f'{col}_hi').to_numpy(float) / bc * 100 - 100
                y = getattr(g, f'act_{col}').to_numpy(float) / bc * 100 - 100
                isc = lambda L_, H_: (H_ - L_) + (2 / 0.2) * np.maximum(L_ - y, 0) + (2 / 0.2) * np.maximum(y - H_, 0)
                b0 = isc(lo, hi); dl, du = md - lo, hi - md
                for var, vnm in (('both', '양쪽 폭'), ('side', '움직인 쪽 폭만')):
                    def newb(a_, b_, ii):
                        s_ = a_ + b_ * ax[ii]
                        if var == 'both': return md[ii] - s_ * dl[ii], md[ii] + s_ * du[ii]
                        upw = sx[ii] > 0
                        return np.where(upw, md[ii] - dl[ii], md[ii] - s_ * dl[ii]), np.where(upw, md[ii] + s_ * du[ii], md[ii] + du[ii])
                    L1 = np.full(nn, np.nan); H1 = np.full(nn, np.nan); ab = None; last_fit = -99
                    for i in range(nn):
                        if np.isnan(ax[i]): continue
                        if ab is None or i - last_fit >= 5:
                            past = np.where((tg <= bd[i]) & ~np.isnan(ax) & ~np.isnan(y))[0]
                            if len(past) < 120: continue
                            best = None
                            for a_ in AG:
                                for b_ in BG:
                                    Lp, Hp = newb(a_, b_, past); sc_ = float(np.mean((Hp - Lp) + 10 * np.maximum(Lp - y[past], 0) + 10 * np.maximum(y[past] - Hp, 0)))
                                    if best is None or sc_ < best[0]: best = (sc_, float(a_), float(b_))
                            ab = best[1:]; last_fit = i
                        l_, h_ = newb(ab[0], ab[1], np.array([i])); L1[i], H1[i] = l_[0], h_[0]
                    b1 = np.where(np.isnan(L1), np.nan, isc(L1, H1)); okd = ~np.isnan(b1) & ~np.isnan(b0) & ~np.isnan(y)
                    o = dict(name=f'선물옵션 범위 폭 × 밤사이 움직임 크기({vnm})', board=f'선물옵션 {tk}' + (' (대조군: 하루 앞 x)' if tk == 'k200e' else ''), target=f'{nm_side} 80% 범위', why='큰 변동일에 범위가 좁고 조용한 날에 넓은지(J-1211-L1)', segs={}, ab=ab)
                    ii = np.where(okd)[0]; half = ii[len(ii) // 2] if len(ii) else 0
                    for sn, m in (('시험한 날 전체', okd), ('앞 절반', okd & (np.arange(nn) < half)), ('뒤 절반', okd & (np.arange(nn) >= half)), ('|x|>2% 인 날', okd & (ax > 2))):
                        x_ = stage(b1, b0, m, L=5)
                        if x_:
                            x_['cover0'] = rn(100 * np.mean((y[m] >= lo[m]) & (y[m] <= hi[m])), 1); x_['cover1'] = rn(100 * np.mean((y[m] >= L1[m]) & (y[m] <= H1[m])), 1)
                            x_['width0'] = rn(float(np.mean(hi[m] - lo[m])), 2); x_['width1'] = rn(float(np.mean(H1[m] - L1[m])), 2); o['segs'][sn] = x_
                        else: o['segs'][sn] = dict(n=int(m.sum()), note='40일 미만 — 점수 안 냄')
                    s_ = o['segs'].get('시험한 날 전체') or {}; f_ = o['segs'].get('앞 절반') or {}; k_ = o['segs'].get('뒤 절반') or {}
                    good = (s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']
                            and (f_.get('imp') or -1) > 0 and (k_.get('imp') or -1) > 0 and 78 <= (s_.get('cover1') or 0) <= 82)
                    o['verdict'] = '관찰 · 유망' if good else '관찰 · 뚜렷하지 않음'
                    j = len(XM); XM.append(dict(i=j, name=o['name'], board=o['board'], target=o['target'], full=False, verdict=o['verdict']))
                    XC[f'ch|{j}|ix'] = tg; XC[f'ch|{j}|b0'] = np.where(okd, b0, np.nan); XC[f'ch|{j}|b1'] = np.where(okd, b1, np.nan)
                    res['chall'].append(o); LR['rows'][f'{tk}|{col}|{var}'] = o
                    print('도전자 J-1211-L1', tk, col, var, ab, o['verdict'], {k: (v_.get('imp'), v_.get('p'), v_.get('n'), v_.get('cover0'), v_.get('cover1')) for k, v_ in o['segs'].items()}, flush=True)
        res['fo_width'] = LR
    except Exception as e: print('J-1211-L1 시험 실패', repr(e)[:300], flush=True)
    # 도전자 J-1215-L1(2026-12-17 검증단, 대시보드 연구소 제안): 09:10판 하루 고가·저가 80% 범위에 '09:05 까지 이미 본 고가·저가'를 반영.
    #   본 값 = 대상일 KODEX200 1분봉(reach-bars, 09:00~09:04 봉)의 고가·저가 × (지수 종가 ÷ ETF 종가) 를 전날 지수 종가 대비 %로(reach/intra.py table 과 같은 비율 잡기).
    #   (가) 최소안: 고가 범위 아래 끝 = 본 고가, 위 끝·가운데는 본 고가 아래로 내려가지 않게 / 저가 범위 위 끝 = 본 저가, 아래 끝·가운데는 본 저가 위로 올라가지 않게.
    #   (다) 대조: 본 값을 넘어선 쪽만 자름(고가 아래 끝 = max(아래 끝, 본 고가) 등 — 폭만 줄어듦).  (나) 남은 장 분포안은 이번에 하지 않음(09:05 칸 모형이 판 자료에 없음).
    #   점수 = 잠금 기준 score.range 구간 점수. 1분봉 이력(약 1년)이라 '관찰' 등급만(rule_short): 전체 개선 ≥ min_imp·p < p·날 수 ≥ min_days_short·앞뒤 절반 모두 + · 포함률 78~82%.
    #   판이 계산되는 09:05 에 아는 값만 씀(09:05 전 봉). 08:50판은 본 값이 없어 대상 아님.
    try:
        from reach.intra import rd_bars, etf_k
        etf = rd_bars(a.bars, 'etf'); posD = {d: i for i, d in enumerate(idx)}; cD = D['c'].to_numpy(float)
        SH = np.full(n, np.nan); SL = np.full(n, np.nan); K_last = None
        for d, e in sorted(etf.groupby('date'), key=lambda x: x[0]):
            i = posD.get(d)
            if i is None or i == 0 or np.isnan(cD[i]) or np.isnan(cD[i - 1]): continue
            e = e.sort_values('time'); k_ = None
            # 2026-12-24: 환산 비율 = reach.intra.etf_k(그날 지수 고가·저가·종가 ÷ ETF 의 가운데 값). 전에는 15:30 봉이 없는 날(12/01~)에 11/30 비율을 그대로 써
            # 12월 본 값이 +0.5~0.6%p 높게 잡혔다(1초 지수 기록과 대조) — reach/intra.py table 과 같은 고침
            if len(e) > 300 and e.time.iloc[-1] >= '151500':
                kk = etf_k(e, D.iloc[i], K_last)[0]
                if kk == kk: k_ = kk; K_last = kk
            bf = e[e.time < '090500']
            if k_ is None or not len(bf): continue
            SH[i - 1] = 100 * (float(bf.h.max()) * k_ / cD[i - 1] - 1); SL[i - 1] = 100 * (float(bf.l.min()) * k_ / cD[i - 1] - 1)   # 행 i-1 = 대상일 i
        gapv = D['S_gap'].to_numpy(float); cc = C['challenger']; PS = dict(note='J-1215-L1. imp = 지금 09:10판 범위 대비 새 범위의 구간 점수 개선 %(양수 = 새 범위가 나음). cover0·cover1 = 바꾸기 전·후 80% 범위 포함률(%). width = 평균 폭(%p).',
                                                                          n_seen=int((~np.isnan(SH)).sum()), rows={})
        for side in ('up', 'dn'):
            if ('post', side) not in W: continue
            Q = W[('post', side)]['Q']; y = Y[side]; s = SH if side == 'up' else SL; lo, md, hi = Q[:, 0], Q[:, 1], Q[:, 2]
            isc = lambda L_, H_: (H_ - L_) + (2 / 0.2) * np.maximum(L_ - y, 0) + (2 / 0.2) * np.maximum(y - H_, 0)
            okd = ~np.isnan(s) & ~np.isnan(lo) & ~np.isnan(y); b0 = np.where(okd, isc(lo, hi), np.nan)
            for var, vnm in (('min', '(가) 본 값으로 범위 끝 맞추기'), ('clip', '(다) 본 값을 넘은 쪽만 자르기')):
                if side == 'up': L1 = s if var == 'min' else np.maximum(lo, s); H1 = np.maximum(hi, s)
                else: H1 = s if var == 'min' else np.minimum(hi, s); L1 = np.minimum(lo, s)
                b1 = np.where(okd, isc(L1, H1), np.nan); ii = np.where(okd)[0]; half = ii[len(ii) // 2] if len(ii) else 0
                o = dict(name=f'09:10판 범위에 09:05 본 {"고가" if side == "up" else "저가"} 반영 — {vnm}', board=BOARD['post'], target=f'{"고가" if side == "up" else "저가"} 80% 범위', why='본 값을 쓰지 않아 있을 수 없는 칸에 범위를 두는지(J-1215-L1)', segs={})
                for sn, m in (('시험한 날 전체', okd), ('앞 절반', okd & (np.arange(n) < half)), ('뒤 절반', okd & (np.arange(n) >= half)), ('|갭|>1% 인 날', okd & (np.abs(gapv) > 1))):
                    x_ = stage(b1, b0, m, L=5)
                    if x_:
                        x_['cover0'] = rn(100 * np.mean((y[m] >= lo[m]) & (y[m] <= hi[m])), 1); x_['cover1'] = rn(100 * np.mean((y[m] >= L1[m]) & (y[m] <= H1[m])), 1)
                        x_['width0'] = rn(float(np.mean(hi[m] - lo[m])), 2); x_['width1'] = rn(float(np.mean(H1[m] - L1[m])), 2); o['segs'][sn] = x_
                    else: o['segs'][sn] = dict(n=int(m.sum()), note='40일 미만 — 점수 안 냄')
                s_ = o['segs'].get('시험한 날 전체') or {}; f_ = o['segs'].get('앞 절반') or {}; k2 = o['segs'].get('뒤 절반') or {}
                good = (s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']
                        and (f_.get('imp') or -1) > 0 and (k2.get('imp') or -1) > 0 and 78 <= (s_.get('cover1') or 0) <= 82)
                o['verdict'] = '관찰 · 유망' if good else '관찰 · 뚜렷하지 않음'
                j = len(XM); XM.append(dict(i=j, name=o['name'], board=o['board'], target=o['target'], full=False, verdict=o['verdict']))
                XC[f'ch|{j}|ix'] = idx.astype(str); XC[f'ch|{j}|b0'] = b0; XC[f'ch|{j}|b1'] = b1
                res['chall'].append(o); PS['rows'][f'{side}|{var}'] = o
                print('도전자 J-1215-L1', side, var, o['verdict'], {k: (v_.get('imp'), v_.get('p'), v_.get('n'), v_.get('cover0'), v_.get('cover1')) for k, v_ in o['segs'].items()}, flush=True)
        res['post_seen'] = PS
    except Exception as e: print('J-1215-L1 시험 실패', repr(e)[:300], flush=True)
    # 도전자 J-1217-J1(2026-12-21 검증단): J-1215-L1 (가)(본 값 쪽 끝 = 09:05 본 고가·저가) + 반대쪽 끝만 범위 자동 보정(aci_run 꼴, 잠금 기준 aci.gamma·target).
    #   a(t) 는 본 값이 있는 날만 차례로 걷고, 그날 전까지 '새 범위'를 벗어났는지만으로 갱신(그날 결과는 다음 날부터). 반대쪽 끝 = loc + s × z 분위수(1 − a/2 · 저가는 a/2), 본 값을 넘지 않게.
    #   대조: 지금 꼴(b0)과 (가) 단독(b_ga). 통과 = rule_short(3%·p<0.05·150일) + 앞·뒤 절반 모두 + · 포함률 78~82%(지금 꼴 대비).
    try:
        cc = C['challenger']; ga = C['aci']['gamma']; tgt = C['aci']['target']
        PJ = dict(note=f'J-1217-J1. imp = 지금 09:10판 범위 대비 개선 %(양수 = 새 범위가 나음), imp_vs_ga = (가) 단독 대비. 반대쪽 끝 보정 빠르기 {ga} · 목표 벗어남 {tgt}. cover0·cover1 = 바꾸기 전·후 80% 범위 포함률(%).', rows={})
        for side in ('up', 'dn'):
            if ('post', side) not in W or 'loc' not in W[('post', side)]: continue
            Wp = W[('post', side)]; Q = Wp['Q']; y = Y[side]; s = SH if side == 'up' else SL; lo, hi = Q[:, 0], Q[:, 2]
            isc = lambda L_, H_: (H_ - L_) + (2 / 0.2) * np.maximum(L_ - y, 0) + (2 / 0.2) * np.maximum(y - H_, 0)
            okd = ~np.isnan(s) & ~np.isnan(lo) & ~np.isnan(y) & (Wp['zi'] >= 0) & ~np.isnan(Wp['loc'])
            b0 = np.where(okd, isc(lo, hi), np.nan)
            if side == 'up': Lg, Hg = s, np.maximum(hi, s)
            else: Lg, Hg = np.minimum(lo, s), s
            bg = np.where(okd, isc(Lg, Hg), np.nan)
            L1 = np.full(n, np.nan); H1 = np.full(n, np.nan); a_ = tgt; AT = np.full(n, np.nan)
            for i in np.where(okd)[0]:
                z = Wp['z'][int(Wp['zi'][i])]; aa = min(0.98, max(0.01, a_)); AT[i] = aa
                if side == 'up': L1[i] = s[i]; H1[i] = max(Wp['loc'][i] + Wp['s'][i] * np.interp(1 - aa / 2, ZQ, z), s[i])
                else: H1[i] = s[i]; L1[i] = min(Wp['loc'][i] + Wp['s'][i] * np.interp(aa / 2, ZQ, z), s[i])
                a_ = a_ + ga * (tgt - float(y[i] < L1[i] or y[i] > H1[i]))
            b1 = np.where(okd, isc(L1, H1), np.nan); ii = np.where(okd)[0]; half = ii[len(ii) // 2] if len(ii) else 0
            nm_s = '고가' if side == 'up' else '저가'
            o = dict(name=f'09:10판 {nm_s} 범위: 본 값 쪽 끝 + 반대쪽 끝 자동 보정', board=BOARD['post'], target=f'{nm_s} 80% 범위', why='본 값 반영 뒤 모자란 포함률을 반대쪽 끝 보정으로 맞추면 개선이 남는지(J-1217-J1)', segs={},
                     a_last=rn(float(a_), 4), a_mean=rn(float(np.nanmean(AT)), 4) if okd.any() else None)
            for sn, m in (('시험한 날 전체', okd), ('앞 절반', okd & (np.arange(n) < half)), ('뒤 절반', okd & (np.arange(n) >= half)), ('|갭|>1% 인 날', okd & (np.abs(gapv) > 1))):
                x_ = stage(b1, b0, m, L=5)
                if x_:
                    x_['cover0'] = rn(100 * np.mean((y[m] >= lo[m]) & (y[m] <= hi[m])), 1); x_['cover1'] = rn(100 * np.mean((y[m] >= L1[m]) & (y[m] <= H1[m])), 1)
                    x_['cover_ga'] = rn(100 * np.mean((y[m] >= Lg[m]) & (y[m] <= Hg[m])), 1)
                    x_['width0'] = rn(float(np.mean(hi[m] - lo[m])), 2); x_['width1'] = rn(float(np.mean(H1[m] - L1[m])), 2)
                    v_ga = stage(b1, bg, m, L=5)
                    if v_ga: x_['imp_vs_ga'] = v_ga['imp']; x_['p_vs_ga'] = v_ga['p']
                    o['segs'][sn] = x_
                else: o['segs'][sn] = dict(n=int(m.sum()), note='40일 미만 — 점수 안 냄')
            s_ = o['segs'].get('시험한 날 전체') or {}; f_ = o['segs'].get('앞 절반') or {}; k2 = o['segs'].get('뒤 절반') or {}
            good = (s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']
                    and (f_.get('imp') or -1) > 0 and (k2.get('imp') or -1) > 0 and 78 <= (s_.get('cover1') or 0) <= 82)
            o['verdict'] = '관찰 · 유망' if good else '관찰 · 뚜렷하지 않음'
            j = len(XM); XM.append(dict(i=j, name=o['name'], board=o['board'], target=o['target'], full=False, verdict=o['verdict']))
            XC[f'ch|{j}|ix'] = idx.astype(str); XC[f'ch|{j}|b0'] = b0; XC[f'ch|{j}|b1'] = b1
            res['chall'].append(o); PJ['rows'][side] = o
            print('도전자 J-1217-J1', side, o['verdict'], o['a_last'], {k: (v_.get('imp'), v_.get('p'), v_.get('n'), v_.get('cover0'), v_.get('cover1'), v_.get('imp_vs_ga')) for k, v_ in o['segs'].items()}, flush=True)
        res['post_seen_aci'] = PJ
    except Exception as e: print('J-1217-J1 시험 실패', repr(e)[:300], flush=True)
    # 도전자 J-1217-L1(2026-12-22 검증단, 대시보드 연구소 제안): 선물옵션 코스피200 개장 직후 판(k200o, 09:17~09:20 계산)의 고점·저점 80% 범위에
    #   '그때까지 이미 본 고가·저가'를 반영(J-1215-L1·J-1217-J1 의 선물옵션 판 짝). 본 값 = 대상일 KODEX200 1분봉 09:00~09:16 봉(시각 < 091700)의 고가·저가
    #   × (그날 지수 종가 ÷ ETF 종가) — J-1215-L1 과 같은 비율 잡기, 포인트로 만든 뒤 backtest_k200.csv 의 base_close 대비 %로.
    #   (가) 최소안(연구소 제안): 고점 아래 끝 = max(아래 끝, 본 고가), 위 끝·가운데도 본 고가 아래로 내려가지 않게 / 저점 위 끝 = min(위 끝, 본 저가).
    #   (가') 끝 맞추기: 고점 아래 끝 = 본 고가(J-1215-L1 (가) 꼴) / 저점 위 끝 = 본 저가.  (나) 남은 장 분포안은 이번에 하지 않음(09:17 칸 남은 장 모형이 판 자료에 없음).
    #   대조: 아침 판 k200 은 본 값을 모르므로 바꾸지 않음(시험 대상 아님). 점수 = 잠금 기준 score.range 구간 점수, 1분봉 이력(약 1년)이라 '관찰' 등급만(rule_short)
    #   + 앞·뒤 절반 모두 + · 포함률 78~82%. |갭|>1% 인 날 따로.
    try:
        from reach.intra import rd_bars as _rdb, etf_k as _etfk
        etf2 = _rdb(a.bars, 'etf'); cc = C['challenger']; cD2 = dict(zip(idx.astype(str), D['c'].to_numpy(float))); SPH, SPL = {}, {}; K2 = None; pos2 = {str(d_): i_ for i_, d_ in enumerate(idx)}
        for d, e in sorted(etf2.groupby('date'), key=lambda x: str(x[0])):
            e = e.sort_values('time'); k_ = None; ds = str(d); ds = ds if '-' in ds else f'{ds[:4]}-{ds[4:6]}-{ds[6:8]}'; ci = cD2.get(ds, np.nan)
            if len(e) > 300 and e.time.iloc[-1] >= '151500':   # 2026-12-24: 환산 비율 = reach.intra.etf_k(위 09:10판 본 값과 같은 고침). 그날 지수 값이 아직 없으면 직전 비율
                kk = _etfk(e, D.iloc[pos2[ds]], K2)[0] if (ds in pos2 and not np.isnan(ci)) else (K2 if K2 else np.nan)
                if kk == kk: k_ = kk; K2 = kk
            bf = e[e.time < '091700']
            if k_ is None or not len(bf): continue
            SPH[ds] = float(bf.h.max()) * k_; SPL[ds] = float(bf.l.min()) * k_
        fb = pd.read_csv(os.path.join(ROOT, 'fo', 'data', 'backtest_k200.csv')); g = fb[fb.tkey == 'k200o'].sort_values('target').reset_index(drop=True)
        bc = g.base_close.to_numpy(float); tg = g.target.astype(str).to_numpy().astype('U10'); nn = len(g)
        opn = np.array([np.nan] * nn)
        try:
            oD = dict(zip(idx.astype(str), D['o'].to_numpy(float))); opn = np.array([100 * (oD.get(t_, np.nan) / b_ - 1) for t_, b_ in zip(tg, bc)])
        except Exception: pass
        LO = dict(note='J-1217-L1. 선물옵션 코스피200 개장 직후 판(k200o). imp = 지금 범위 대비 개선 %(양수 = 새 범위가 나음). cover0·cover1 = 바꾸기 전·후 80% 범위 포함률(%). width = 평균 폭(%p). 본 값 = KODEX200 1분봉 09:16 봉까지.',
                  n_rows=int(nn), n_seen=int(sum(t_ in SPH for t_ in tg)), rows={})
        for col, nm_s in (('h', '고점'), ('l', '저점')):
            md = getattr(g, f'pred_{col}').to_numpy(float) / bc * 100 - 100; lo = getattr(g, f'{col}_lo').to_numpy(float) / bc * 100 - 100; hi = getattr(g, f'{col}_hi').to_numpy(float) / bc * 100 - 100
            y = getattr(g, f'act_{col}').to_numpy(float) / bc * 100 - 100
            s = np.array([((SPH if col == 'h' else SPL).get(t_, np.nan)) for t_ in tg]) / bc * 100 - 100
            isc = lambda L_, H_: (H_ - L_) + (2 / 0.2) * np.maximum(L_ - y, 0) + (2 / 0.2) * np.maximum(y - H_, 0)
            okd = ~np.isnan(s) & ~np.isnan(lo) & ~np.isnan(hi) & ~np.isnan(y); b0 = np.where(okd, isc(lo, hi), np.nan)
            for var, vnm in (('clip', '(가) 본 값을 넘은 쪽만 맞추기'), ('min', "(가') 본 값으로 범위 끝 맞추기")):
                if col == 'h': L1 = np.maximum(lo, s) if var == 'clip' else s; H1 = np.maximum(hi, s)
                else: H1 = np.minimum(hi, s) if var == 'clip' else s; L1 = np.minimum(lo, s)
                b1 = np.where(okd, isc(L1, H1), np.nan); ii = np.where(okd)[0]; half = ii[len(ii) // 2] if len(ii) else 0
                o = dict(name=f'선물옵션 개장 직후 판 {nm_s} 범위에 09:16 까지 본 값 반영 — {vnm}', board='선물옵션 k200o', target=f'{nm_s} 80% 범위', why='이미 본 고가·저가를 쓰지 않아 있을 수 없는 칸에 범위를 두는지(J-1217-L1)', segs={})
                for sn, m in (('시험한 날 전체', okd), ('앞 절반', okd & (np.arange(nn) < half)), ('뒤 절반', okd & (np.arange(nn) >= half)), ('|갭|>1% 인 날', okd & (np.abs(opn) > 1))):
                    x_ = stage(b1, b0, m, L=5)
                    if x_:
                        x_['cover0'] = rn(100 * np.mean((y[m] >= lo[m]) & (y[m] <= hi[m])), 1); x_['cover1'] = rn(100 * np.mean((y[m] >= L1[m]) & (y[m] <= H1[m])), 1)
                        x_['width0'] = rn(float(np.mean(hi[m] - lo[m])), 2); x_['width1'] = rn(float(np.mean(H1[m] - L1[m])), 2); o['segs'][sn] = x_
                    else: o['segs'][sn] = dict(n=int(m.sum()), note='40일 미만 — 점수 안 냄')
                s_ = o['segs'].get('시험한 날 전체') or {}; f_ = o['segs'].get('앞 절반') or {}; k2 = o['segs'].get('뒤 절반') or {}
                good = (s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']
                        and (f_.get('imp') or -1) > 0 and (k2.get('imp') or -1) > 0 and 78 <= (s_.get('cover1') or 0) <= 82)
                o['verdict'] = '관찰 · 유망' if good else '관찰 · 뚜렷하지 않음'
                j = len(XM); XM.append(dict(i=j, name=o['name'], board=o['board'], target=o['target'], full=False, verdict=o['verdict']))
                XC[f'ch|{j}|ix'] = tg; XC[f'ch|{j}|b0'] = b0; XC[f'ch|{j}|b1'] = b1
                res['chall'].append(o); LO['rows'][f'{col}|{var}'] = o
                print('도전자 J-1217-L1', col, var, o['verdict'], {k: (v_.get('imp'), v_.get('p'), v_.get('n'), v_.get('cover0'), v_.get('cover1')) for k, v_ in o['segs'].items()}, flush=True)
            # 도전자 J-1227-J1(2026-12-30 검증단): 본 값 쪽 끝 = (가') + 반대쪽 끝만 범위 자동 보정(J-1217-J1 과 같은 a(t) — 잠금 기준 aci.gamma·target).
            #   backtest_k200.csv 에는 10·50·90% 값만 있어 다른 분위의 끝은 정규분포 분위 비로 늘리고 줄임: 가운데 + (끝 − 가운데) × z(1−a/2)/z(0.9) (시험 전에 정함).
            #   a(t) 는 그날 전까지 '새 범위'를 벗어났는지만으로 갱신. 대조: 지금 꼴(b0)과 (가') 단독(bg). 고점·저점을 한 이름으로 묶어 SPA 를 함께 봄.
            try:
                from statistics import NormalDist
                zq_ = NormalDist().inv_cdf; ga = C['aci']['gamma']; tgt = C['aci']['target']; a_ = tgt; L1 = np.full(nn, np.nan); H1 = np.full(nn, np.nan); AT = np.full(nn, np.nan)
                Lg, Hg = (s, np.maximum(hi, s)) if col == 'h' else (np.minimum(lo, s), s); bg = np.where(okd, isc(Lg, Hg), np.nan)
                for i in np.where(okd)[0]:
                    aa = min(0.98, max(0.01, a_)); AT[i] = aa; kf = zq_(1 - aa / 2) / zq_(0.9)
                    if col == 'h': L1[i] = s[i]; H1[i] = max(md[i] + kf * (hi[i] - md[i]), s[i])
                    else: H1[i] = s[i]; L1[i] = min(md[i] - kf * (md[i] - lo[i]), s[i])
                    a_ = a_ + ga * (tgt - float(y[i] < L1[i] or y[i] > H1[i]))
                b1 = np.where(okd, isc(L1, H1), np.nan); ii = np.where(okd)[0]; half = ii[len(ii) // 2] if len(ii) else 0
                o = dict(name="선물옵션 개장 직후 판 범위: 본 값 쪽 끝(가') + 반대쪽 끝 자동 보정", board='선물옵션 k200o', target=f'{nm_s} 80% 범위', why="(가') 의 포함률이 78~82% 를 조금 벗어난 것을 반대쪽 끝 보정으로 맞추면 개선이 남는지(J-1227-J1)", segs={},
                         a_last=rn(float(a_), 4), a_mean=rn(float(np.nanmean(AT)), 4) if okd.any() else None)
                for sn, m in (('시험한 날 전체', okd), ('앞 절반', okd & (np.arange(nn) < half)), ('뒤 절반', okd & (np.arange(nn) >= half)), ('|갭|>1% 인 날', okd & (np.abs(opn) > 1))):
                    x_ = stage(b1, b0, m, L=5)
                    if x_:
                        for k_, l_, h_ in (('cover0', lo, hi), ('cover1', L1, H1), ('cover_ga', Lg, Hg)): x_[k_] = rn(100 * np.mean((y[m] >= l_[m]) & (y[m] <= h_[m])), 1)
                        x_['width0'] = rn(float(np.mean(hi[m] - lo[m])), 2); x_['width1'] = rn(float(np.mean(H1[m] - L1[m])), 2)
                        v_ga = stage(b1, bg, m, L=5)
                        if v_ga: x_['imp_vs_ga'] = v_ga['imp']; x_['p_vs_ga'] = v_ga['p']
                        o['segs'][sn] = x_
                    else: o['segs'][sn] = dict(n=int(m.sum()), note='40일 미만 — 점수 안 냄')
                s_ = o['segs'].get('시험한 날 전체') or {}; f_ = o['segs'].get('앞 절반') or {}; k2 = o['segs'].get('뒤 절반') or {}
                good = (s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']
                        and (f_.get('imp') or -1) > 0 and (k2.get('imp') or -1) > 0 and 78 <= (s_.get('cover1') or 0) <= 82)
                o['verdict'] = '관찰 · 유망' if good else '관찰 · 뚜렷하지 않음'
                j = len(XM); XM.append(dict(i=j, name=o['name'], board=o['board'], target=o['target'], full=False, verdict=o['verdict']))
                XC[f'ch|{j}|ix'] = tg; XC[f'ch|{j}|b0'] = b0; XC[f'ch|{j}|b1'] = b1
                res['chall'].append(o); res.setdefault('fo_open_seen_aci', dict(note="J-1227-J1. imp = 지금 범위 대비 개선 %, imp_vs_ga = (가') 단독 대비. cover0·cover1·cover_ga = 지금·새 범위·(가') 단독의 80% 범위 포함률(%).", rows={}))['rows'][col] = o
                print('도전자 J-1227-J1', col, o['verdict'], o['a_last'], {k: (v_.get('imp'), v_.get('p'), v_.get('n'), v_.get('cover0'), v_.get('cover1'), v_.get('imp_vs_ga')) for k, v_ in o['segs'].items()}, flush=True)
            except Exception as e: print('J-1227-J1 시험 실패', repr(e)[:300], flush=True)
        res['fo_open_seen'] = LO
    except Exception as e: print('J-1217-L1 시험 실패', repr(e)[:300], flush=True)
    # 도전자 J-1215-J1(2026-12-18 검증단): J-1211-L1 의 k200n 개선이 06:00 마감 값(미래 값) 덕인지 확인 — 판 k200n 만,
    #   x = 그 판의 과거 검증 기준 시각 값 |h26|(fo/data/night_hourly.csv, 02:00 야간선물 등락 %, 행 date = 기준일 밤, fo/build.py 가 k200n 과거 검증에 쓰는 값). 없는 날은 뺌.
    #   나머지(격자·걷기 전진 5일·120일 이상·양쪽/움직인 쪽·잠금 기준 score.range·rule_short + 앞뒤 절반 + 포함률 78~82%)는 J-1211-L1 과 같음.
    try:
        fb = pd.read_csv(os.path.join(ROOT, 'fo', 'data', 'backtest_k200.csv')); g = fb[fb.tkey == 'k200n'].sort_values('target').reset_index(drop=True)
        nh = pd.read_csv(os.path.join(ROOT, 'fo', 'data', 'night_hourly.csv'), encoding='utf-8-sig').drop_duplicates('date', keep='last'); nhm = dict(zip(nh.date.astype(str), pd.to_numeric(nh.h26, errors='coerce')))
        cc = C['challenger']; NJ = dict(note='J-1215-J1. imp = 지금 범위 대비 폭을 바꾼 범위의 구간 점수 개선 %(양수 = 새 범위가 나음). x = |02:00 야간선물 등락|. cover0·cover1 = 바꾸기 전·후 80% 범위 포함률(%).', rows={})
        AG = np.round(np.arange(0.6, 1.41, 0.1), 2); BG = np.round(np.arange(0.0, 0.51, 0.05), 2)
        bc = g.base_close.to_numpy(float); nn = len(g); tg = g.target.astype(str).to_numpy().astype('U10'); bd = g.base_date.astype(str).to_numpy().astype('U10')
        sx = np.array([nhm.get(b_, np.nan) for b_ in bd], float); ax = np.abs(sx); NJ['n_x'] = int((~np.isnan(ax)).sum())
        for col, nm_side in (('h', '고가'), ('l', '저가')):
            md = getattr(g, f'pred_{col}').to_numpy(float) / bc * 100 - 100; lo = getattr(g, f'{col}_lo').to_numpy(float) / bc * 100 - 100; hi = getattr(g, f'{col}_hi').to_numpy(float) / bc * 100 - 100
            y = getattr(g, f'act_{col}').to_numpy(float) / bc * 100 - 100
            isc = lambda L_, H_: (H_ - L_) + (2 / 0.2) * np.maximum(L_ - y, 0) + (2 / 0.2) * np.maximum(y - H_, 0)
            b0 = isc(lo, hi); dl, du = md - lo, hi - md
            for var, vnm in (('both', '양쪽 폭'), ('side', '움직인 쪽 폭만')):
                def newb(a_, b_, ii):
                    s_ = a_ + b_ * ax[ii]
                    if var == 'both': return md[ii] - s_ * dl[ii], md[ii] + s_ * du[ii]
                    upw = sx[ii] > 0
                    return np.where(upw, md[ii] - dl[ii], md[ii] - s_ * dl[ii]), np.where(upw, md[ii] + s_ * du[ii], md[ii] + du[ii])
                L1 = np.full(nn, np.nan); H1 = np.full(nn, np.nan); ab = None; last_fit = -99
                for i in range(nn):
                    if np.isnan(ax[i]): continue
                    if ab is None or i - last_fit >= 5:
                        past = np.where((tg <= bd[i]) & ~np.isnan(ax) & ~np.isnan(y))[0]
                        if len(past) < 120: continue
                        best = None
                        for a_ in AG:
                            for b_ in BG:
                                Lp, Hp = newb(a_, b_, past); sc_ = float(np.mean((Hp - Lp) + 10 * np.maximum(Lp - y[past], 0) + 10 * np.maximum(y[past] - Hp, 0)))
                                if best is None or sc_ < best[0]: best = (sc_, float(a_), float(b_))
                        ab = best[1:]; last_fit = i
                    l_, h_ = newb(ab[0], ab[1], np.array([i])); L1[i], H1[i] = l_[0], h_[0]
                b1 = np.where(np.isnan(L1), np.nan, isc(L1, H1)); okd = ~np.isnan(b1) & ~np.isnan(b0) & ~np.isnan(y)
                o = dict(name=f'선물옵션 k200n 범위 폭 × 02:00 야간선물 크기({vnm})', board='선물옵션 k200n', target=f'{nm_side} 80% 범위', why='J-1211-L1 의 k200n 개선이 그 시각에 아는 값으로도 남는지(J-1215-J1)', segs={}, ab=ab)
                ii = np.where(okd)[0]; half = ii[len(ii) // 2] if len(ii) else 0
                for sn, m in (('시험한 날 전체', okd), ('앞 절반', okd & (np.arange(nn) < half)), ('뒤 절반', okd & (np.arange(nn) >= half)), ('|x|>1% 인 날', okd & (ax > 1))):
                    x_ = stage(b1, b0, m, L=5)
                    if x_:
                        x_['cover0'] = rn(100 * np.mean((y[m] >= lo[m]) & (y[m] <= hi[m])), 1); x_['cover1'] = rn(100 * np.mean((y[m] >= L1[m]) & (y[m] <= H1[m])), 1)
                        x_['width0'] = rn(float(np.mean(hi[m] - lo[m])), 2); x_['width1'] = rn(float(np.mean(H1[m] - L1[m])), 2); o['segs'][sn] = x_
                    else: o['segs'][sn] = dict(n=int(m.sum()), note='40일 미만 — 점수 안 냄')
                s_ = o['segs'].get('시험한 날 전체') or {}; f_ = o['segs'].get('앞 절반') or {}; k_ = o['segs'].get('뒤 절반') or {}
                good = (s_.get('imp') is not None and s_['imp'] >= cc['min_imp'] and s_['p'] < cc['p'] and s_['n'] >= cc['min_days_short']
                        and (f_.get('imp') or -1) > 0 and (k_.get('imp') or -1) > 0 and 78 <= (s_.get('cover1') or 0) <= 82)
                o['verdict'] = '관찰 · 유망' if good else '관찰 · 뚜렷하지 않음'
                j = len(XM); XM.append(dict(i=j, name=o['name'], board=o['board'], target=o['target'], full=False, verdict=o['verdict']))
                XC[f'ch|{j}|ix'] = tg; XC[f'ch|{j}|b0'] = np.where(okd, b0, np.nan); XC[f'ch|{j}|b1'] = np.where(okd, b1, np.nan)
                res['chall'].append(o); NJ['rows'][f'{col}|{var}'] = o
                print('도전자 J-1215-J1', col, var, ab, o['verdict'], {k: (v_.get('imp'), v_.get('p'), v_.get('n'), v_.get('cover0'), v_.get('cover1')) for k, v_ in o['segs'].items()}, flush=True)
        res['fo_width_h26'] = NJ
    except Exception as e: print('J-1215-J1 시험 실패', repr(e)[:300], flush=True)
    # 도전자 J-1231-L1(2027-01-01 검증단, 대시보드 연구소 제안): 평일 휴장 뒤 첫 거래일만 80% 범위를 가운데 값에서 m 배로 넓힘. 아래는 모두 결과를 보기 전에 정함.
    #   휴장 뒤 첫날 = 기준일과 대상일 사이에 평일이 하루라도 끼었음(주말만 낀 날은 아님 — 판을 낼 때 미리 아는 값).
    #   m = (지난 휴장 뒤 첫날들의 '나머지 크기' 80% 자리) ÷ (지난 다른 날들의 80% 자리). 나머지 크기 = |실제 − 가운데| ÷ 그쪽 반폭. 판마다 고가·저가를 함께 모아 하나,
    #   그날 앞까지 결과가 난 날만(걷기 전진), 휴장 뒤 첫날이 20일 쌓인 뒤부터, 1~2 로 자름(좁히지 않음).
    #   판정 = 잠금 기준 rule_long 을 '모든 날'에 그대로 적용(통과/통과 못 함). 휴장 뒤 첫날만의 점수는 참고 — 잠금 기준에 '일부 날만으로 통과'가 없으므로,
    #   두 구간 모두 3% 이상 · 보류 p<0.05 · 보류 포함률 75~85% 이면 sub_ok=true 로 적고 사용자 결정으로 넘긴다(통과로 치지 않음).
    #   대조 = 09:10판(같은 일을 해도 나아지지 않아야 함). 선물옵션 판·20:10판은 이력이 짧아 16:20판·06:50판에서 잰 m 을 빌려 참고로만.
    try:
        cc = C['challenger']; d64 = np.array([str(x)[:10] for x in idx], dtype='datetime64[D]'); hol = np.zeros(n, bool)
        hol[:-1] = np.busday_count(d64[:-1] + np.timedelta64(1, 'D'), d64[1:]) > 0
        vs_, hs_ = '검증(2016-01~2021-06)', '보류(2021-06~)'
        HJ = dict(note='J-1231-L1. imp = 지금 범위 대비 구간 점수 개선 %(양수 = 넓힌 범위가 나음). cover0·cover1 = 바꾸기 전·후 80% 범위 포함률(%). 판정은 모든 날(잠금 기준), 휴장 뒤 첫날만은 참고.',
                  n_hol=int(hol.sum()), by_year={k: int(v) for k, v in pd.Series(hol).groupby([str(x)[:4] for x in idx]).sum().items()}, cover={}, rows={}, m_last={}, ref={})
        isc_ = lambda L_, H_, y_: (H_ - L_) + 10 * np.maximum(L_ - y_, 0) + 10 * np.maximum(y_ - H_, 0)
        def resid(Q, y_):
            lo, md, hi = Q.T; return np.where(y_ >= md, (y_ - md) / np.maximum(hi - md, 1e-9), (md - y_) / np.maximum(md - lo, 1e-9))
        def cmp_(Q, y_, mv, m, L):
            lo, md, hi = Q.T; L1, H1 = md - mv * (md - lo), md + mv * (hi - md); b0, b1 = isc_(lo, hi, y_), isc_(L1, H1, y_)
            mm = m & ~np.isnan(b0) & ~np.isnan(b1); k = int(mm.sum())
            if k == 0: return None, b0, b1
            x = stage(b1, b0, mm, L=L) or dict(n=k, note='40일 미만 — 점수 안 냄')
            x['cover0'] = rn(100 * np.mean((y_[mm] >= lo[mm]) & (y_[mm] <= hi[mm])), 1); x['cover1'] = rn(100 * np.mean((y_[mm] >= L1[mm]) & (y_[mm] <= H1[mm])), 1)
            x['width0'] = rn(np.mean(hi[mm] - lo[mm]), 2); x['width1'] = rn(np.mean(H1[mm] - L1[mm]), 2); return x, b0, b1
        MV = {}
        for t in ('eve', 'pre', 'post'):
            R = {sd: resid(W[(t, sd)]['Q'], Y[sd]) for sd in ('up', 'dn')}; mv = np.ones(n); last = None
            for i in np.where(hol)[0]:
                a_ = np.concatenate([R[sd][:i][hol[:i]] for sd in R]); b_ = np.concatenate([R[sd][:i][~hol[:i]] for sd in R])   # i 행 앞 = 대상일이 기준일까지인 날(결과가 난 날)
                a_, b_ = a_[~np.isnan(a_)], b_[~np.isnan(b_)]
                if len(a_) < 40 or len(b_) < 400: mv[i] = np.nan; continue                                                       # 고가·저가 두 값 × 20일
                last = mv[i] = float(np.clip(np.quantile(a_, .8) / np.quantile(b_, .8), 1.0, 2.0))
            MV[t] = mv; HJ['m_last'][t] = rn(last)
            for side in ('up', 'dn'):
                Q, y_ = W[(t, side)]['Q'], Y[side]; o = dict(name='평일 휴장 뒤 첫날 80% 범위 넓히기(모든 날로 잼)', board=BOARD[t], target=('고가' if side == 'up' else '저가') + ' 80% 범위', why='쉬는 동안 쌓인 소식만큼 흔들림이 큼(J-1231-L1)', segs={})
                HJ['cover'][f'{t}|{side}'] = {sn: dict(hol=band(Q, y_, SG[sn] & hol), other=band(Q, y_, SG[sn] & ~hol)) for sn in (vs_, hs_)}
                sub = {}
                for sn in (vs_, hs_):
                    x, b0, b1 = cmp_(Q, y_, mv, SG[sn], 20)
                    if x: o['segs'][sn] = x
                    z, _, _ = cmp_(Q, y_, mv, SG[sn] & hol, 5)
                    if z: sub[sn] = z
                v, h_ = o['segs'].get(vs_) or {}, o['segs'].get(hs_) or {}; sv, sh = sub.get(vs_) or {}, sub.get(hs_) or {}; g_ = lambda q_, k_, d_: q_.get(k_) if q_.get(k_) is not None else d_
                o['verdict'] = '통과' if (g_(v, 'imp', -9) >= cc['min_imp'] and g_(h_, 'imp', -9) >= cc['min_imp'] and g_(h_, 'p', 1) < cc['p']) else '통과 못 함'
                sub_ok = bool(g_(sv, 'imp', -9) >= cc['min_imp'] and g_(sh, 'imp', -9) >= cc['min_imp'] and g_(sh, 'p', 1) < cc['p'] and 75 <= g_(sh, 'cover1', 0) <= 85)
                HJ['rows'][f'{t}|{side}'] = dict(all=o['segs'], hol=sub, verdict=o['verdict'], sub_ok=sub_ok, control=t == 'post')
                print('도전자 J-1231-L1', t, side, o['verdict'], 'sub_ok', sub_ok, {k: (q_.get('imp'), q_.get('p'), q_.get('n'), q_.get('cover0'), q_.get('cover1')) for k, q_ in sub.items()}, flush=True)
                if t == 'post': continue                                                     # 대조는 도전자 목록·SPA 에 넣지 않음
                res['chall'].append(o)
                for nm_, sel in ((o['name'], np.ones(n, bool)), ('평일 휴장 뒤 첫날 80% 범위 넓히기(그날들만 — 참고)', hol)):
                    j = len(XM); XM.append(dict(i=j, name=nm_, board=o['board'], target=o['target'], full=True, verdict=o['verdict'] if sel.all() else '참고'))
                    XC[f'ch|{j}|ix'] = idx.astype(str); XC[f'ch|{j}|b0'] = np.where(sel, b0, np.nan); XC[f'ch|{j}|b1'] = np.where(sel, b1, np.nan)
        for side in ('up', 'dn'):                                                           # 20:10판(약 1년): 16:20판의 m 을 빌림
            if ('b2010', side) in W: HJ['ref'][f'b2010|{side}'] = cmp_(W[('b2010', side)]['Q'], Y[side], MV['eve'], hol, 5)[0]
        fb = pd.read_csv(os.path.join(ROOT, 'fo', 'data', 'backtest_k200.csv')); ds_ = np.array([str(x)[:10] for x in idx])
        for tk, src in (('k200e', 'eve'), ('k200n', 'eve'), ('k200', 'pre'), ('k200o', 'pre')):           # 선물옵션 판: m 은 기준일이 같은 줄에서
            g = fb[fb.tkey == tk].sort_values('target').reset_index(drop=True); bc = g.base_close.to_numpy(float); bd_ = g.base_date.astype(str).str[:10]
            f_ = bd_.map(dict(zip(ds_, hol))).fillna(False).to_numpy(bool); mv_ = bd_.map(dict(zip(ds_, MV[src]))).to_numpy(float)
            for c_ in ('h', 'l'):
                pc = lambda k_: g[k_].to_numpy(float) / bc * 100 - 100
                HJ['ref'][f'{tk}|{c_}'] = cmp_(np.column_stack([pc(f'{c_}_lo'), pc(f'pred_{c_}'), pc(f'{c_}_hi')]), pc(f'act_{c_}'), mv_, f_, 5)[0]
        res['holiday_band'] = HJ
        print('J-1231-L1 휴장 뒤 첫날 수', HJ['n_hol'], HJ['by_year'], 'm', HJ['m_last'], '참고', HJ['ref'], flush=True)
    except Exception as e: print('J-1231-L1 시험 실패', repr(e)[:300], flush=True)
    # 완충 계수 정하기(잠금 기준 judge/criteria.json 의 stabilizer)
    sc_ = C['stabilizer']; use = {}
    for key, seg_nm, grade in (('pre>b0810', '1분봉 시기(08:10판 있는 날)', 'obs'), ('eve>b2010', '20:10판 있는 날', 'obs'), ('pre>fo', '선물 08:45 개장 뒤(2023-07~)', 'ver'), ('fo>post', '선물 08:45 개장 뒤(2023-07~)', 'ver'), ('eve>pre', '보류(2021-06~)', 'ver')):
        o = dict(seg=seg_nm, grade='관찰 등급' if grade == 'obs' else '검증된 판', by_side={}); ls = []
        for side in ('up', 'dn'):
            lf = (res['lam'][side].get(key) or {}).get(seg_nm); sb = (res['stab'][side].get(key) or {}).get(seg_nm)
            if not lf: continue
            if grade == 'obs': lu = min(1.0, max(0.0, lf['lam'] - sc_['obs_se_mult'] * lf['se']))
            else: lu = min(1.0, max(0.0, lf['lam'])) if (lf['ci90'][1] < 1.0 and sb and sb['imp'] > 0 and sb['p'] < sc_['ver_p']) else 1.0
            o['by_side'][side] = dict(lam=lf['lam'], se=lf['se'], ci90=lf['ci90'], n=lf['n'], move=lf['move'], walk_imp=sb['imp'] if sb else None, walk_p=sb['p'] if sb else None, use=rn(lu)); ls.append(lu)
        if ls: o['use'] = rn(float(np.mean(ls))); use[key] = o
    res['stab_use'] = use
    os.makedirs(a.out, exist_ok=True)
    json.dump(res, open(os.path.join(a.out, 'audit.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(dict(built=res['meta']['built'], criteria_sha=csha[:16], rule=sc_, lam={k: v['use'] for k, v in use.items()}, detail=use,
                   note='완충 값 = 앞 판 + λ × (뒤 판 − 앞 판). 관찰 등급 판은 λ 추정값에서 표준오차만큼 뺀 값(검증된 만큼만 반영), 검증된 판은 λ 가 1보다 뚜렷이 작고 전진 시험에서 나을 때만 줄인다.'),
              open(os.path.join(a.out, 'stab.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    g_use = C['aci'].get('gamma', C['aci']['gammas'][len(C['aci']['gammas']) // 2]); AL = {}; BT = dict(val=[], hold=[], cover=[])
    for t in ('eve', 'pre', 'fo', 'post'):
        AL[t] = {}
        for side in ('up', 'dn'):
            x = aci_state(W[(t, side)], Y[side], target=C['aci']['target'], gamma=g_use)
            if x: AL[t][side] = x
            for sn, key in (('검증(2016-01~2021-06)', 'val'), ('보류(2021-06~)', 'hold')):          # 반영 조건 ①(잠금 기준 aci.bt_*)
                f0 = band(W[(t, side)]['Q'], Y[side], SG[sn]); f1 = aci_run(W[(t, side)], Y[side], SG[sn], target=C['aci']['target'], gamma=g_use)
                if f0 and f1: BT[key].append(100 * (f1['iscore'] / f0['iscore'] - 1)); BT['cover'].append(f1['cover'])
    cb = C['aci'].get('bt_cover', [78, 82]); mw = C['aci'].get('bt_max_worse_pct', 1.0)
    bt = dict(is_rel_val=rn(np.mean(BT['val']), 2) if BT['val'] else None, is_rel_hold=rn(np.mean(BT['hold']), 2) if BT['hold'] else None, cover_min=rn(min(BT['cover']), 1) if BT['cover'] else None, cover_max=rn(max(BT['cover']), 1) if BT['cover'] else None)
    bt_ok = bool(BT['val'] and BT['hold'] and cb[0] <= bt['cover_min'] and bt['cover_max'] <= cb[1] and bt['is_rel_val'] <= mw and bt['is_rel_hold'] <= mw)
    json.dump(dict(built=res['meta']['built'], data_end=str(idx[-1]), gamma=g_use, target=C['aci']['target'], boards=AL, backtest=bt, backtest_ok=bt_ok,
                   note='보정 범위 = 중간값 − k_lo × (중간값 − 10% 값) ~ 중간값 + k_hi × (90% 값 − 중간값). data_end 다음 거래일부터의 예측에만 쓴다(그날 결과를 미리 쓰지 않게).'),
              open(os.path.join(a.out, 'aci.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    if a.xc:
        try:
            os.makedirs(a.xc, exist_ok=True); XC['idx'] = idx.astype(str)
            for (t, side), v in B.items():
                if isinstance(t, str): XC[f'board|{t}|{side}'] = v
            np.savez_compressed(os.path.join(a.xc, 'xc.npz'), **XC); json.dump(XM, open(os.path.join(a.xc, 'xc_meta.json'), 'w', encoding='utf-8'), ensure_ascii=False)
            print('교차 검증용 자료 저장', len(XC), flush=True)
        except Exception as e: print('교차 검증용 자료 저장 실패', repr(e)[:200], flush=True)
    print('저장 완료 · 완충 계수', {k: v['use'] for k, v in use.items()}, '· 범위 보정', {t: {sd: v_['alpha'] for sd, v_ in x.items()} for t, x in AL.items()}, flush=True)


if __name__ == '__main__':
    main()

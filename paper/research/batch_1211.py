#!/usr/bin/env python3
"""모의투자 연구소 — 밀린 할 일 묶음 시험(2026-12-11 사용자 요청 "연구소 할 일 진행" → 답 "바로 되는 것 한꺼번에 시험").
backlog.json 에 먼저 적은 방법 그대로 한 번씩만 계산한다(결과를 본 뒤 방법을 고치지 않음). 읽기만 함 — 장부·지금 설정·규칙·웹판을 바꾸지 않는다.
  R-24 부풀림 뺀 샤프(DSR)·과적합 확률(PBO, CSCV 16조각) · R-33 변형 수 기록(기록만)
  R-25 변동성 맞춤 크기 그림자 장부 · R-26 메타 라벨링 거르기 · R-27 HMM 국면 vs 큰 흐름 · R-28 상관 앙상블
  R-29 ① 전날 외국인·기관 순매수 → 다음 날 갭 ② 14:30~15:00 → 마지막 20분 되돌림 · R-30 단기 되돌림(거래세 0.20%)
  R-31 막혔을 주문 기록(예시 한도) · R-32 이벤트 달력
GitHub Actions(paper-research 워크플로, 시험 가지에서만)에서만 돈다. 각 항목은 따로 감싸서 하나가 실패해도 나머지는 계속한다."""
import argparse, glob, itertools, json, math, os, sys, time, traceback
from bisect import bisect_left, bisect_right
from datetime import date as Date
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from paper.core import Data, RULES, jload, HERE, tick_stock
from paper import agents as A
from paper.run import trades_of, run_plans, GATE

ap = argparse.ArgumentParser()
for k in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'sp', 'lead', 'naver', 'out'): ap.add_argument('--' + k, default=None)
a_ = ap.parse_args()
os.makedirs(a_.out, exist_ok=True)
T0 = time.time()
OUT = dict(built=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M'), note='모의 거래 연구 결과이며 투자 권유가 아닙니다. 수익률은 거래별 순수익률(비용 뺀 %)의 단순 합.', items={})
r3 = lambda v: None if v is None or not np.isfinite(v) else round(float(v), 3)
r4 = lambda v: None if v is None or not np.isfinite(v) else round(float(v), 4)


def tstat(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    if len(x) < 3 or x.std(ddof=1) == 0: return None
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))


def welch(a, b):
    a = np.asarray(a, float); b = np.asarray(b, float)
    if len(a) < 3 or len(b) < 3: return None
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    return None if va + vb <= 0 else float((a.mean() - b.mean()) / math.sqrt(va + vb))


def sm(x):
    x = np.asarray(x, float)
    return dict(n=int(len(x)), mean=r3(x.mean()) if len(x) else None, sum=r3(x.sum()) if len(x) else None, t=r3(tstat(x)))


def mdd_of(daily):
    c = np.cumsum(np.asarray(daily, float)); peak = np.maximum.accumulate(np.concatenate([[0.0], c]))[1:]
    return float((peak - c).max()) if len(c) else 0.0


def section(name):
    def deco(fn):
        t0 = time.time()
        try:
            OUT['items'][name] = fn(); OUT['items'][name]['_sec'] = round(time.time() - t0)
            print(f'[{name}] 끝 {time.time() - t0:.0f}초', flush=True)
        except Exception as e:
            OUT['items'][name] = dict(error=repr(e)[:300], trace=traceback.format_exc()[-1500:])
            print(f'[{name}] 실패 {repr(e)[:200]}', flush=True)
        json.dump(OUT, open(os.path.join(a_.out, 'research_1211.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        return fn
    return deco


# ================================================================ 공통: 연구소 자료 · 모든 꼴의 거래(본 계산과 같은 함수)
X = Data(a_.bars, a_.pdata, a_.flow, a_.theme, a_.deriv); dates = X.dates; DI = {d: i for i, d in enumerate(dates)}
print('분봉', dates[0], '~', dates[-1], len(dates), '일', flush=True)
champs_state = jload(os.path.join(HERE, 'state', 'champions.json'), {}) or {}
champs = {a['id']: dict((champs_state.get(a['id']) or {}).get('params') or a['default']) for a in A.AGENTS + [A.ENSEMBLE, A.TREND_PICK]}
AG = [a for a in A.AGENTS if not a.get('base') and a['id'] != 'fo_stk']     # fo_stk(R-34)는 오늘 등록 — 자료가 아직 없음
CT, CUT, VSTAT = {}, {}, {}
for a in AG:
    aid = a['id']; V = A.variants(a); ck = A.pkey(champs[aid])
    daily = np.zeros((len(dates), len(V))); trades = []
    for j, p in enumerate(V):
        tr = trades_of(X, a, p, dates)
        for t in tr: daily[DI[t['date']], j] += t['net']
        trades.append([(t['date'], t['net']) for t in tr])
        if A.pkey(p) == ck: CT[aid] = tr
    if aid not in CT: CT[aid] = trades_of(X, a, champs[aid], dates)
    uni = sorted({d for tr in trades for d, _ in tr})
    CUT[aid] = uni[int(len(uni) * GATE['select_frac'])] if len(uni) >= 5 else None
    VSTAT[aid] = dict(V=V, daily=daily, trades=trades, uni=uni, n_var=len(V), n_var_traded=sum(1 for tr in trades if tr))
    print(f'{aid:11s} 꼴 {len(V):4d} · 거래 난 꼴 {VSTAT[aid]["n_var_traded"]:4d} · 지금 설정 {len(CT[aid]):4d}건 · 나누는 날 {CUT[aid]} · {time.time() - T0:.0f}초', flush=True)
MAIN = [a['id'] for a in AG if not a.get('opt')]; OPT = [a['id'] for a in AG if a.get('opt')]

# 코스피200(KODEX 200) 일별 — 변동성·국면
k2 = pd.read_csv(os.path.join(a_.pdata, 'bars', 'daily', '069500.csv'), dtype={'date': str}).dropna(subset=['c']).sort_values('date')
k2 = k2[k2['c'] > 0].reset_index(drop=True); k2['r'] = k2['c'].pct_change() * 100
k2['vol20'] = k2['r'].rolling(20).std(); k2['vol10'] = k2['r'].rolling(10).std()
KD = list(k2['date']); KV20 = dict(zip(k2['date'], k2['vol20']))


def prev_k(d):
    """d 아침에 아는 마지막 일별 날짜(d 보다 앞)"""
    i = bisect_left(KD, d) - 1
    return KD[i] if i >= 0 else None


def vol_prev(d):
    p = prev_k(d); v = KV20.get(p) if p else None
    return float(v) if v is not None and np.isfinite(v) else np.nan


# ================================================================ R-24 · R-33
@section('R-24')
def r24():
    from scipy.stats import norm, rankdata
    EG = 0.5772156649
    combos = np.array([[1 if c in cmb else 0 for c in range(16)] for cmb in itertools.combinations(range(16), 8)], float)
    rows = []
    for aid in [x['id'] for x in AG]:
        S = VSTAT[aid]; cut = CUT[aid]; ct = [t['net'] for t in CT[aid] if cut and t['date'] >= cut]
        row = dict(agent=aid, name=A.BY_ID[aid]['name'], n_var=S['n_var'], n_var_traded=S['n_var_traded'], cut=cut, champ_test_n=len(ct))
        # DSR — 2026-12-11 첫 실행은 거래별 샤프로 셌으나 거래가 적고 값이 같은 꼴(손절이 모두 같은 값 등)의 표준편차가 0 에 가까워
        #   샤프가 수천이 되는 꼴이 섞여(reach_eve sr0 615 · fpanic 1,536) 뜻을 잃음 → 논문대로 같은 날짜 묶음의 하루 수익으로 다시 셈:
        #   뒤 구간 날짜(나누는 날부터 그 에이전트 거래가 난 마지막 날까지) 모든 날, 거래 없는 날 0. N = 그 구간에 거래가 5일 이상인 꼴 수.
        bd = [d for d in S['uni'] if cut and d >= cut]
        if len(bd) >= 10:
            rows_i = [DI[d] for d in bd]; Mb = S['daily'][rows_i]
            act = [(j, Mb[:, j]) for j in range(S['n_var']) if (Mb[:, j] != 0).sum() >= 5 and Mb[:, j].std(ddof=1) > 0]
            srs = [y.mean() / y.std(ddof=1) for _, y in act]
            cj = next((j for j, p in enumerate(S['V']) if A.pkey(p) == A.pkey(champs[aid])), None)
            x = Mb[:, cj] if cj is not None else np.zeros(len(bd))
            if len(srs) >= 2 and x.std(ddof=1) > 0:
                sr = x.mean() / x.std(ddof=1); mu, sd = x.mean(), x.std(ddof=0)
                g3 = float(((x - mu) ** 3).mean() / sd ** 3); g4 = float(((x - mu) ** 4).mean() / sd ** 4)
                N = len(srs); V = float(np.var(srs, ddof=1))
                sr0 = math.sqrt(max(V, 0)) * ((1 - EG) * norm.ppf(1 - 1 / N) + EG * norm.ppf(1 - 1 / (N * math.e)))
                den = 1 - g3 * sr + (g4 - 1) / 4 * sr ** 2
                dsr = float(norm.cdf((sr - sr0) * math.sqrt(len(x) - 1) / math.sqrt(den))) if den > 0 else None
                row.update(sr=r4(sr), skew=r3(g3), kurt=r3(g4), N_sr=N, var_sr=r4(V), sr0=r4(sr0), dsr=r4(dsr), dsr_days=len(bd),
                           sr_rank=r3(float(np.mean([s <= sr for s in srs]))))
        # PBO — 꼴별 날짜 수익(그날 거래 합, 없으면 0)을 16조각으로 CSCV
        uni = S['uni']; keep = [j for j in range(S['n_var']) if S['trades'][j]]
        if len(uni) >= 32 and len(keep) >= 2:
            M = S['daily'][[DI[d] for d in uni]][:, keep]; parts = np.array_split(np.arange(len(uni)), 16)
            s1 = np.array([M[p].sum(0) for p in parts]); s2 = np.array([(M[p] ** 2).sum(0) for p in parts]); nn = np.array([len(p) for p in parts], float)
            lam = []
            for b0 in range(0, len(combos), 2000):
                B = combos[b0:b0 + 2000]
                def shp(W):
                    n = (W @ nn)[:, None]; m = (W @ s1) / n; v = (W @ s2) / n - m ** 2
                    with np.errstate(divide='ignore', invalid='ignore'):
                        out = np.where(v > 1e-12, m / np.sqrt(np.maximum(v, 1e-12)), -np.inf)
                    return out
                IS, OS = shp(B), shp(1 - B)
                best = IS.argmax(1)
                for i in range(len(B)):
                    rk = rankdata(OS[i])[best[i]] / (OS.shape[1] + 1)
                    lam.append(math.log(rk / (1 - rk)))
            lam = np.array(lam); row.update(pbo=r4(float((lam <= 0).mean())), pbo_combos=len(lam), pbo_days=len(uni), pbo_vars=len(keep))
        row['flag'] = '과적합 의심(PBO 0.5 이상)' if (row.get('pbo') is not None and row['pbo'] >= 0.5) else ''
        rows.append(row)
    pd.DataFrame(rows).to_csv(os.path.join(a_.out, 'r24_dsr_pbo.csv'), index=False, encoding='utf-8-sig')
    with_p = [r for r in rows if r.get('pbo') is not None]
    return dict(method='DSR = 지금 설정의 뒤 구간 하루 수익 샤프(뒤 구간 모든 날, 거래 없는 날 0)를 꼴 수 N·꼴들 하루 샤프 분산·왜도·첨도로 깎은 확률(베일리·로페즈 데 프라도 2014). 첫 실행의 거래별 샤프는 표준편차가 0 에 가까운 꼴 때문에 뜻을 잃어 버림. PBO = 꼴별 날짜 수익 16조각 CSCV(12,870 조합)에서 앞 조각 1등 꼴이 뒤 조각 가운데 아래 절반일 비율(베일리 외 2017). 표시만 — 통과 기준은 그대로.',
                agents=len(rows), pbo_counted=len(with_p), pbo_ge_05=sum(1 for r in with_p if r['pbo'] >= 0.5),
                pbo_median=r3(np.median([r['pbo'] for r in with_p])) if with_p else None, rows=rows)


@section('R-33')
def r33():
    rows = [dict(agent=a['id'], n_var=VSTAT[a['id']]['n_var'], n_var_traded=VSTAT[a['id']]['n_var_traded']) for a in AG]
    tot = sum(r['n_var'] for r in rows)
    return dict(method='에이전트마다 한 번 계산에서 시험하는 꼴 수(기록만 — 통과 기준을 바꾸는 것은 사용자 결정).', total_variants=tot, agents=len(rows), rows=rows,
                bonferroni_note=f'꼴 {tot}개를 모두 하나의 시험으로 보면 본페로니 기준 p 는 0.05÷{tot} = {0.05 / tot:.2e}. 지금 기준 p<0.05 는 에이전트 안의 도전자 1개만 견줌.')


# ================================================================ R-25 변동성 맞춤 크기
@section('R-25')
def r25():
    base = k2[(k2['date'] >= '2015-01-01') & (k2['date'] <= '2024-12-31')]['vol20'].dropna()
    target = float(base.median())
    f = lambda d: float(np.clip(target / vol_prev(d), 0.5, 2.0)) if np.isfinite(vol_prev(d)) else 1.0

    def book(rows):
        by_f, by_s = {}, {}
        for d, net in rows:
            by_f[d] = by_f.get(d, 0) + net; by_s[d] = by_s.get(d, 0) + net * f(d)
        ds = sorted(by_f); xf = np.array([by_f[d] for d in ds]); xs = np.array([by_s[d] for d in ds])
        if not len(ds): return dict(n=0)
        return dict(trades=len(rows), days=len(ds), fixed=dict(sum=r3(xf.sum()), won=int(round(xf.sum() * 10000)), mdd=r3(mdd_of(xf)), worst=r3(xf.min())),
                    sized=dict(sum=r3(xs.sum()), won=int(round(xs.sum() * 10000)), mdd=r3(mdd_of(xs)), worst=r3(xs.min())),
                    mean_size=r3(np.mean([f(d) for d, _ in rows])), floor_share=r3(np.mean([f(d) <= 0.5 + 1e-9 for d, _ in rows])),
                    daily_sharpe_fixed=r3(xf.mean() / xf.std(ddof=1)) if len(xf) > 2 and xf.std(ddof=1) > 0 else None,
                    daily_sharpe_sized=r3(xs.mean() / xs.std(ddof=1)) if len(xs) > 2 and xs.std(ddof=1) > 0 else None,
                    judged=bool(mdd_of(xs) <= 0.8 * mdd_of(xf) and xs.sum() >= xf.sum()))
    live = pd.read_csv(os.path.join(HERE, 'ledger', 'live.csv'), dtype={'date': str})
    live = live[~live['agent'].map(lambda x: bool(A.BY_ID.get(x, {}).get('base')))]
    live_rows = list(zip(live['date'], live['net'].astype(float)))
    lo = os.path.join(HERE, 'ledger', 'live_opt.csv')
    lop = pd.read_csv(lo, dtype={'date': str}) if os.path.exists(lo) else pd.DataFrame(columns=['date', 'net', 'agent'])
    opt_rows = list(zip(lop['date'], lop['net'].astype(float)))
    rep_main = [(t['date'], t['net']) for aid in MAIN for t in CT[aid]]
    rep_back = [(t['date'], t['net']) for aid in MAIN for t in CT[aid] if CUT[aid] and t['date'] >= CUT[aid]]
    return dict(method=f'크기 = 100만원 × (목표 변동성 ÷ 전 거래일까지 20일 KODEX 200 일변동성), 0.5~2배. 목표 변동성 = 2015~2024 20일 일변동성의 중앙값 {target:.3f}%(연구소 기간 밖에서 미리 정함). 그날 거래를 모두 더한 하루 손익으로 합계·최대 낙폭·최악 하루를 견줌. 판정(먼저 적은 것): 실전에서 최대 낙폭이 20% 이상 작고 합계가 같거나 나으면 사용자에게 제안.',
                target_vol=r3(target), live=book(live_rows), live_opt=book(opt_rows), replay_main_all=book(rep_main), replay_main_back=book(rep_back),
                caution='실전 장부는 2026-12-07 부터라 날 수가 적어 판정하지 않음. 재현(지난 날) 값은 참고.')


# ================================================================ R-26 메타 라벨링
@section('R-26')
def r26():
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    def feat(d):
        f = X.feat.get(d) or {}; nv = f.get('night'); nmiss = 0
        if nv is None or nv != nv: nv, nmiss = 0.0, 1
        v = vol_prev(d); wd = Date.fromisoformat(d).weekday()
        return [float(X.trend_prev(d, 'vote3')), v if np.isfinite(v) else 0.0, float(nv), float(nmiss)] + [1.0 if wd == k else 0.0 for k in range(1, 5)]
    names = ['큰 흐름(3개 다수결)', '전날 20일 변동성', '야간선물', '야간선물 없음', '화', '수', '목', '금']
    rows, pool_F, pool_y, pool_back = [], [], [], []
    ids = MAIN + OPT
    for aid in ids:
        cut = CUT[aid]; tr = CT[aid]
        if not cut: continue
        fr = [t for t in tr if t['date'] < cut]; bk = [t for t in tr if t['date'] >= cut]
        for t in fr: pool_F.append(feat(t['date']) + [1.0 if aid == k else 0.0 for k in ids]); pool_y.append(int(t['net'] > 0))
        for t in bk: pool_back.append((aid, feat(t['date']) + [1.0 if aid == k else 0.0 for k in ids], t['net']))
        row = dict(agent=aid, front_n=len(fr), back_n=len(bk), back_mean=r3(np.mean([t['net'] for t in bk])) if bk else None)
        y = np.array([int(t['net'] > 0) for t in fr])
        if len(fr) >= 40 and len(bk) >= 10 and 0 < y.sum() < len(y):
            F = np.array([feat(t['date']) for t in fr]); sc = StandardScaler().fit(F)
            m = LogisticRegression(C=1.0, max_iter=1000).fit(sc.transform(F), y)
            pb = m.predict_proba(sc.transform(np.array([feat(t['date']) for t in bk])))[:, 1]
            xb = np.array([t['net'] for t in bk]); kept = xb[pb >= 0.5]; skip = xb[pb < 0.5]
            row.update(kept_n=int(len(kept)), kept_mean=r3(kept.mean()) if len(kept) else None, skipped_n=int(len(skip)), skipped_mean=r3(skip.mean()) if len(skip) else None,
                       kept_vs_skipped_t=r3(welch(kept, skip)),
                       candidate=bool(len(kept) >= 30 and len(kept) and kept.mean() > xb.mean()),
                       coef={n: r3(c) for n, c in zip(names, m.coef_[0])})
        rows.append(row)
    pooled = {}
    if len(pool_y) >= 100:
        F = np.array(pool_F); sc = StandardScaler().fit(F); m = LogisticRegression(C=1.0, max_iter=2000).fit(sc.transform(F), np.array(pool_y))
        pb = m.predict_proba(sc.transform(np.array([f for _, f, _ in pool_back])))[:, 1]; xb = np.array([x for _, _, x in pool_back])
        pooled = dict(front_n=len(pool_y), back_n=len(xb), back_mean=r3(xb.mean()), kept_n=int((pb >= 0.5).sum()), kept_mean=r3(xb[pb >= 0.5].mean()) if (pb >= 0.5).any() else None,
                      skipped_mean=r3(xb[pb < 0.5].mean()) if (pb < 0.5).any() else None, kept_vs_skipped_t=r3(welch(xb[pb >= 0.5], xb[pb < 0.5])),
                      candidate=bool((pb >= 0.5).sum() >= 30 and xb[pb >= 0.5].mean() > xb.mean()))
    pd.DataFrame(rows).to_csv(os.path.join(a_.out, 'r26_meta.csv'), index=False, encoding='utf-8-sig')
    return dict(method='에이전트마다 지금 설정 거래를 앞 구간(연구소가 나누는 날 앞)으로 로지스틱 회귀(정답 = 순수익 > 0, 특징 8개: 큰 흐름 · 전날 20일 변동성 · 야간선물 · 야간선물 없음 · 요일)를 학습하고 뒤 구간에서 "탈 확률 0.5 미만이면 건너뜀"을 한 번만 평가. 함께 묶은 모형(에이전트 칸 추가)도 한 번. 신호 세기는 에이전트마다 단위가 달라 이번엔 넣지 않음. 시도한 특징 조합: 1개(+묶은 모형 1개).',
                rows=rows, pooled=pooled, candidates=[r['agent'] for r in rows if r.get('candidate')])


# ================================================================ R-27 HMM 국면
@section('R-27')
def r27():
    from hmmlearn.hmm import GaussianHMM
    Z = k2.dropna(subset=['r', 'vol10']).reset_index(drop=True); ZD = list(Z['date']); Xf = Z[['r', 'vol10']].to_numpy()
    st2, st3 = {}, {}
    for d in dates:
        i = bisect_left(ZD, d) - 1                                # d 아침: 전 거래일까지 자료로만
        if i < 500: continue
        tr = Xf[:i + 1]; mu, sd = tr.mean(0), tr.std(0); z = (tr - mu) / sd
        for K, acc in ((2, st2), (3, st3)):
            try:
                m = GaussianHMM(n_components=K, covariance_type='diag', n_iter=200, random_state=0).fit(z)
                s = m.predict(z)[-1]; order = np.argsort(m.means_[:, 0]); acc[d] = int(np.where(order == s)[0][0])     # 0 = 가장 낮은 평균(하락 국면)
            except Exception: pass
    rows = []
    vote = {d: X.trend_prev(d, 'vote3') for d in dates}
    agree = [1 if (st2[d] == 1) == (vote[d] > 0) else 0 for d in dates if d in st2 and vote[d] != 0]
    for aid in MAIN + OPT:
        tr = CT[aid]; cut = CUT[aid]
        for part, sub in (('전체', tr), ('뒤 구간', [t for t in tr if cut and t['date'] >= cut])):
            up = [t['net'] for t in sub if st2.get(t['date']) == 1]; dn = [t['net'] for t in sub if st2.get(t['date']) == 0]
            vu = [t['net'] for t in sub if vote.get(t['date'], 0) > 0]; vd = [t['net'] for t in sub if vote.get(t['date'], 0) < 0]
            b3 = [t['net'] for t in sub if st3.get(t['date']) == 0]; o3 = [t['net'] for t in sub if st3.get(t['date']) in (1, 2)]   # 3상태: 하락 국면 vs 나머지
            th, tv, t3 = welch(up, dn), welch(vu, vd), welch(o3, b3)
            best = max([abs(v) for v in (th, t3) if v is not None], default=None)
            rows.append(dict(agent=aid, part=part, hmm_up=sm(up), hmm_dn=sm(dn), hmm_t=r3(th), hmm3_rest=sm(o3), hmm3_bear=sm(b3), hmm3_t=r3(t3), vote_up=sm(vu), vote_dn=sm(vd), vote_t=r3(tv),
                             candidate=bool(part == '뒤 구간' and best is not None and best >= 2 and (tv is None or best > abs(tv)))))
    flat = [dict(agent=r['agent'], part=r['part'], hmm_up_n=r['hmm_up']['n'], hmm_up_mean=r['hmm_up']['mean'], hmm_dn_n=r['hmm_dn']['n'], hmm_dn_mean=r['hmm_dn']['mean'], hmm_t=r['hmm_t'],
                 hmm3_rest_n=r['hmm3_rest']['n'], hmm3_rest_mean=r['hmm3_rest']['mean'], hmm3_bear_n=r['hmm3_bear']['n'], hmm3_bear_mean=r['hmm3_bear']['mean'], hmm3_t=r['hmm3_t'],
                 vote_up_n=r['vote_up']['n'], vote_up_mean=r['vote_up']['mean'], vote_dn_n=r['vote_dn']['n'], vote_dn_mean=r['vote_dn']['mean'], vote_t=r['vote_t'], candidate=r['candidate']) for r in rows]
    pd.DataFrame(flat).to_csv(os.path.join(a_.out, 'r27_hmm.csv'), index=False, encoding='utf-8-sig')
    pd.DataFrame(dict(date=list(st2), hmm2=list(st2.values()), hmm3=[st3.get(d) for d in st2], vote3=[vote[d] for d in st2])).to_csv(os.path.join(a_.out, 'r27_states.csv'), index=False)
    return dict(method='KODEX 200 일수익·10일 변동성(표준화)으로 2·3상태 가우스 HMM 을 그날 아침(전 거래일까지 자료, 2015~ 늘어나는 창)마다 다시 맞추고, 전 거래일 상태를 평균 수익 순으로 이름 붙임(2상태: 0 하락 · 1 상승). 에이전트 지금 설정 거래를 상태별로 나눠 웰치 t, 큰 흐름(3개 다수결 +1/−1)과 견줌. 3상태는 하락 국면(0) 대 나머지로 나눔. 판정(먼저 적은 것): 뒤 구간에서 |t| 2 이상이고 큰 흐름보다 뚜렷하면 다음 단계 후보(2·3상태 둘 다 봄).',
                days=len(st2), hmm2_up_share=r3(np.mean([v == 1 for v in st2.values()])) if st2 else None, hmm3_share={k: r3(np.mean([v == k for v in st3.values()])) for k in (0, 1, 2)} if st3 else None,
                agree_with_vote3=r3(np.mean(agree)) if agree else None, agree_n=len(agree), rows=rows, candidates=sorted({r['agent'] for r in rows if r['candidate']}))


# ================================================================ R-28 상관 앙상블
@section('R-28')
def r28():
    from scipy.cluster.hierarchy import linkage, fcluster
    from scipy.spatial.distance import squareform
    mem = [m for m in A.ENSEMBLE['members'] if m in CT]

    def ens(p, wfun):
        out = []
        hist = {m: sorted(CT.get(m, []), key=lambda t: (t['date'], t['t_in'])) for m in mem}
        for d in dates:
            num = den = 0.0
            for m in mem:
                try: dn, _ = A.BY_ID[m]['dir'](X, d, champs[m])
                except Exception: dn = 0
                dn = dn or 0; w = wfun(m, d, hist)
                if w <= 0: continue
                num += w * dn; den += w
            if den <= 0: continue
            v = num / den; dn = 1 if v >= p['th'] else -1 if v <= -p['th'] else 0
            if not dn: continue
            out += run_plans(X, d, [A.veh_plan(X, d, dn, p['veh'], p['t_in'], A.T_OUT, sl_und=p['sl'])])
        return out

    def perf_w(m, d, hist):                                       # 지금 ENSEMBLE 과 같은 무게(최근 40건 평균, 0 아래는 0)
        prev = [t['net'] for t in hist[m] if t['date'] < d][-40:]
        return max(0.0, float(np.mean(prev))) if len(prev) >= 5 else 0.0
    pE = champs['ensemble']
    if pE.get('w') == '같은 무게': perf_w = lambda m, d, hist: 1.0
    cur = ens(pE, perf_w)
    # 연구소와 같은 나누는 날: ENSEMBLE 모든 꼴의 거래 날짜 합집합의 60%
    uni = set()
    for p in A.variants(A.ENSEMBLE):
        wf = (lambda m, d, hist: 1.0) if p.get('w') == '같은 무게' else perf_w
        uni |= {t['date'] for t in ens(p, wf)}
    uni = sorted(uni); cut = uni[int(len(uni) * GATE['select_frac'])] if len(uni) >= 5 else None
    front = [d for d in dates if cut and d < cut]
    R = pd.DataFrame(0.0, index=front, columns=mem)
    for m in mem:
        for t in CT[m]:
            if t['date'] in R.index: R.loc[t['date'], m] += t['net']
    act = [m for m in mem if (R[m] != 0).sum() >= 10]
    C = R[act].corr().fillna(0).to_numpy(); np.fill_diagonal(C, 1.0)
    D = squareform(np.clip(1 - C, 0, 2), checks=False); cl = fcluster(linkage(D, 'average'), t=0.5, criterion='distance') if len(act) > 1 else np.ones(len(act), int)
    K = len(set(cl)); size = {c: int((cl == c).sum()) for c in set(cl)}
    w_cl = {m: 1.0 / (K * size[c]) for m, c in zip(act, cl)}
    w_ic = {m: 1.0 / (1.0 + sum(max(C[i, j], 0) for j in range(len(act)) if j != i)) for i, m in enumerate(act)}
    res = {}
    for nm, W in (('묶음 균등', w_cl), ('역상관', w_ic)):
        tr = ens(pE, lambda m, d, hist, W=W: W.get(m, 0.0)); res[nm] = tr
    back = lambda tr: [t['net'] for t in tr if cut and t['date'] >= cut]
    out = dict(cut=cut, members=mem, active=act, clusters={m: int(c) for m, c in zip(act, cl)}, n_clusters=K,
               corr_mean=r3(C[np.triu_indices(len(act), 1)].mean()) if len(act) > 1 else None,
               weights={'묶음 균등': {m: r4(v) for m, v in w_cl.items()}, '역상관': {m: r4(v) for m, v in w_ic.items()}},
               current=dict(params=pE, all=sm([t['net'] for t in cur]), back=sm(back(cur))),
               schemes={nm: dict(all=sm([t['net'] for t in tr]), back=sm(back(tr))) for nm, tr in res.items()})
    cb = out['current']['back']
    out['candidates'] = [nm for nm, s in out['schemes'].items() if s['back']['n'] and cb['n'] and s['back']['mean'] is not None and cb['mean'] is not None
                         and s['back']['mean'] > cb['mean'] and (s['back']['t'] or -9) > (cb['t'] or -9)]
    out['method'] = '앞 구간(ENSEMBLE 꼴 전체의 거래 날짜 60%)에서 회원 에이전트의 하루 수익 상관을 구해, 평균 연결로 상관 0.5 넘는 것끼리 묶고 ① 묶음마다 같은 무게를 회원끼리 나눔 ② 다른 회원과 양(+)의 상관 합이 클수록 무게를 줄임(1 ÷ (1 + 합)). 지금 ENSEMBLE 설정(기준·사는 것·시각)은 그대로 두고 무게만 바꿔 뒤 구간에서 견줌. 시도한 무게 방식 2개.'
    return out


# ================================================================ R-29 한국 연구 패턴 재확인
@section('R-29')
def r29():
    out = {}
    dfn = json.load(open(os.path.join(ROOT, 'docs', 'stocks', 'stocks.json'), encoding='utf-8'))
    codes = [x['code'] for x in dfn]
    inst_cols = ['n_scrt', 'n_ivtr', 'n_pe', 'n_bank', 'n_insu', 'n_mrbn', 'n_fund']
    frames = []
    for c in codes:
        p = os.path.join(a_.sp, f'{c}.csv')
        if not os.path.exists(p): continue
        g = pd.read_csv(p, dtype={'date': str})
        need = ['o', 'c', 'val', 'n_frgn_reg', 'n_frgn_nreg'] + inst_cols
        if not set(need) <= set(g.columns): continue
        g = g.dropna(subset=['o', 'c', 'val']).sort_values('date'); g = g[(g['o'] > 0) & (g['c'] > 0) & (g['val'] > 0)].copy()
        g['gap_next'] = (g['o'].shift(-1) / g['c'] - 1) * 100; g['oc_next'] = (g['c'].shift(-1) / g['o'].shift(-1) - 1) * 100   # 다음 거래일(값이 있는 날) 기준
        g = g[g['date'].shift(-1).notna()]
        g['frgn'] = g['n_frgn_reg'].fillna(0) + g['n_frgn_nreg'].fillna(0); g['inst'] = g[inst_cols].fillna(0).sum(1)
        g = g[g[['n_frgn_reg'] + inst_cols].notna().any(axis=1)].copy()
        for k in ('frgn', 'inst'): g[k + '_int'] = g[k] * 1e6 / g['val']
        g['both_int'] = (g['frgn'] + g['inst']) * 1e6 / g['val']; g['code'] = c
        frames.append(g[['date', 'code', 'frgn_int', 'inst_int', 'both_int', 'gap_next', 'oc_next']])
    F = pd.concat(frames) if frames else pd.DataFrame()
    res1 = {}
    for key in ('both_int', 'frgn_int', 'inst_int'):
        dg, do = [], []
        for d, g in F.groupby('date'):
            g = g.dropna(subset=[key, 'gap_next', 'oc_next'])
            if len(g) < 50: continue
            q = g[key].rank(pct=True); hi, lo = g[q >= 0.8], g[q <= 0.2]
            dg.append(hi['gap_next'].mean() - lo['gap_next'].mean()); do.append(hi['oc_next'].mean() - lo['oc_next'].mean())
        res1[key] = dict(days=len(dg), gap_diff=sm(dg), oc_diff=sm(do), candidate=bool(tstat(dg) is not None and tstat(dg) >= 2))
    out['flow_to_gap'] = dict(method='방어종목 명단(413종목)의 일별 투자자 순매수(stockpat-data, 약 1년)를 거래대금으로 나눈 세기로 날마다 상위 20% − 하위 20% 의 다음 날 갭(전날 종가→시가)·다음 날 장중(시가→종가) 차이를 평균. 판정(먼저 적은 것): 갭 차이 t 2 이상.',
                              stocks=int(F['code'].nunique()) if len(F) else 0, first=F['date'].min() if len(F) else None, last=F['date'].max() if len(F) else None, by=res1)
    # ② 마감 직전 되돌림(lead-data 1분 묶음)
    slopes, mk1, mk2, n_obs = [], [], [], 0
    for fn in sorted(glob.glob(os.path.join(a_.lead, '20*', '*.npz'))):
        z = np.load(fn, allow_pickle=False); ti = {int(x): i for i, x in enumerate(z['t'])}
        if not all(k in ti for k in (1430, 1500, 1510, 1530)): continue
        op = z['op'].astype(float); px = z['px'].astype(float); nb = z['nbar']
        a1, a2, a3 = op[:, ti[1430]], op[:, ti[1500]], op[:, ti[1510]]; c9 = px[:, ti[1530]]
        ok = (nb >= 200) & (a1 > 0) & (a2 > 0) & (a3 > 0) & (c9 > 0)
        if ok.sum() < 50: continue
        r1 = (a2[ok] / a1[ok] - 1) * 100; r2 = (c9[ok] / a3[ok] - 1) * 100
        if r1.std() > 0: slopes.append(np.polyfit(r1, r2, 1)[0])
        mk1.append(r1.mean()); mk2.append(r2.mean()); n_obs += int(ok.sum())
    out['last20_reversal'] = dict(method='코스피 거래대금 상위 500(분봉 묶음, 1분봉 200개 이상)의 14:30→15:00 수익(r1)과 15:10→15:30 마감 단일가 수익(r2): 날마다 종목 횡단면 기울기(r2 를 r1 으로)를 구해 평균(파마–맥베스). R-23(15:15→15:30)과 시간이 겹쳐 R-23 판정에는 쓰지 않음. 판정(먼저 적은 것): 음(−)의 관계 t 2 이상(절대값).',
                                  days=len(slopes), obs=n_obs, slope=sm(slopes), market_corr=r3(np.corrcoef(mk1, mk2)[0, 1]) if len(mk1) > 3 else None,
                                  candidate=bool(tstat(slopes) is not None and tstat(slopes) <= -2))
    return out


# ================================================================ R-30 단기 되돌림(거래세 0.20%)
@section('R-30')
def r30():
    C = RULES['cost']['stock']; FEE, TAX, SL = C['fee_pct'], C['sell_tax_pct'], int(C['slip_ticks'])
    dfn = json.load(open(os.path.join(ROOT, 'docs', 'stocks', 'stocks.json'), encoding='utf-8')); codes = [x['code'] for x in dfn]
    frames = []
    for c in codes:
        p = os.path.join(a_.naver, f'{c}.csv')
        if not os.path.exists(p): continue
        g = pd.read_csv(p, dtype={'date': str}); g = g[(g['o'] > 0) & (g['c'] > 0) & (g['v'] > 0)].sort_values('date')
        g['chg_prev'] = (g['c'].shift(1) / g['c'].shift(2) - 1) * 100
        g['prev_date'] = g['date'].shift(1); g['code'] = c
        frames.append(g)
    F = pd.concat(frames); F = F[(F['date'] >= '2021-11-01') & (F['date'] <= dates[-1])]      # 받은 날 장중 값(그날 미완성 봉)은 뺌
    tk = np.vectorize(tick_stock)
    oin = F['o'].to_numpy(float); cout = F['c'].to_numpy(float)
    ein = oin + tk(oin) * SL; eout = cout - tk(cout) * SL
    F['net'] = ((eout / ein - 1) * 100) - (FEE * 2 + TAX)
    res = {}
    for n in (5, 10, 20):
        picks = F.dropna(subset=['chg_prev']).sort_values(['date', 'chg_prev']).groupby('date').head(n)
        by_y = {y: sm(g['net']) for y, g in picks.groupby(picks['date'].str[:4])}
        pos = sum(1 for y in ('2022', '2023', '2024', '2025', '2026') if by_y.get(y, {}).get('mean') is not None and by_y[y]['mean'] > 0)
        res[n] = dict(all=sm(picks['net']), by_year=by_y, plus_years_2022_2026=pos, candidate=bool(sm(picks['net'])['mean'] is not None and sm(picks['net'])['mean'] > 0 and pos >= 4))
    allm = sm(F['net'])
    return dict(method='방어종목 명단(413종목) 네이버 공개 일봉(수정주가, 2021-11~)에서 날마다 전날 하락률 상위 n 종목을 시가에 사서(호가 1칸 불리) 그날 종가에 팖(호가 1칸 불리), 수수료 0.015%×2 + 매도 거래세 0.20% 뺌. n = 5·10·20 셋을 시험. 공시 제외는 자료가 없어 하지 않음. 지금 명단을 지난 날에 쓴 것이라 살아남은 종목 쏠림이 있음. 판정(먼저 적은 것): 비용 뺀 거래당 평균 > 0 이고 2022~2026 가운데 4해 이상 플러스.',
                stocks=int(F['code'].nunique()), first=F['date'].min(), last=F['date'].max(), every_stock_every_day=allm, by_n=res)


# ================================================================ R-31 막혔을 주문(예시 한도)
@section('R-31')
def r31():
    LIM = dict(band_stock=10.0, band_other=5.0, order_cap_krw=10_000_000, day_cap_krw=30_000_000, day_loss_krw=-500_000, per_trade_krw=1_000_000)

    def check(rows):
        cnt = dict(band=0, order_cap=0, day_cap=0, dup_same_agent=0, same_order_other_agent=0, day_loss=0); ex = {k: [] for k in cnt}; blocked_net = {k: 0.0 for k in cnt}
        by_day = {}
        for r in rows: by_day.setdefault(r['date'], []).append(r)
        for d, rs in by_day.items():
            rs = sorted(rs, key=lambda r: (int(r['t_in']), r['agent'])); spent = 0; seen = set(); seen_o = {}; done = []
            for r in rs:
                why = []
                inst = r['inst']
                if not inst.startswith('OPT'):
                    day = X.day(inst, d)
                    if day is not None and day.pc:
                        band = LIM['band_stock'] if inst.startswith('STK') else LIM['band_other']
                        if abs(float(r['px_in']) / day.pc - 1) * 100 > band: why.append('band')
                if LIM['per_trade_krw'] > LIM['order_cap_krw']: why.append('order_cap')
                if spent + LIM['per_trade_krw'] > LIM['day_cap_krw']: why.append('day_cap')
                k = (r['agent'], inst, int(r['t_in']))
                if k in seen: why.append('dup_same_agent')
                ko = (inst, int(r['t_in']), int(r['side']))
                if ko in seen_o and seen_o[ko] != r['agent']: why.append('same_order_other_agent')
                realized = sum(float(x['net']) * 10000 for x in done if int(x['t_out']) <= int(r['t_in']))
                if realized <= LIM['day_loss_krw']: why.append('day_loss')
                for w in why:
                    cnt[w] += 1; blocked_net[w] += float(r['net'])
                    if len(ex[w]) < 5: ex[w].append(dict(date=d, agent=r['agent'], inst=inst, t_in=int(r['t_in']), net=r3(float(r['net']))))
                if 'day_cap' not in why and 'day_loss' not in why and 'band' not in why: spent += LIM['per_trade_krw']
                seen.add(k); seen_o.setdefault(ko, r['agent']); done.append(r)
        return dict(orders=len(rows), days=len(by_day), counts=cnt, blocked_net_sum={k: r3(v) for k, v in blocked_net.items()}, examples=ex)
    live = pd.read_csv(os.path.join(HERE, 'ledger', 'live.csv'), dtype={'date': str}).to_dict('records')
    live = [r for r in live if not A.BY_ID.get(r['agent'], {}).get('base')]
    rep = [dict(date=t['date'], agent=aid, inst=t['inst'], t_in=t['t_in'], t_out=t['t_out'], px_in=t['px_in'], side=t['side'], net=t['net']) for aid in MAIN for t in CT[aid]]
    return dict(method='모의 거래마다 ① 가격 띠(전 거래일 종가 대비 종목 ±10% · ETF·선물 ±5% 밖에서 들어감) ② 1건 금액 상한 1,000만원 ③ 하루 총액 상한 3,000만원(그날 들어간 순서대로) ④ 같은 에이전트·같은 종목·같은 시각 겹침 ⑤ 다른 에이전트와 같은 주문 겹침 ⑥ 하루 손실 한도 −50만원(그 시각까지 끝난 거래 합)을 검사해 "막혔을 주문"만 셈. 한도는 사용자가 정할 때까지 예시 값. 거래·장부·판정은 바꾸지 않음. 옵션은 가격 띠를 보지 않음.',
                limits=LIM, live=check(live), replay=check(rep))


# ================================================================ R-32 이벤트 달력
@section('R-32')
def r32():
    FOMC_US = ['2025-12-10', '2026-01-28', '2026-03-18', '2026-04-29', '2026-06-17', '2026-07-29', '2026-09-16', '2026-10-28', '2026-12-09']
    CPI_US = ['2025-12-18', '2026-01-13', '2026-02-13', '2026-03-11', '2026-04-10', '2026-05-12', '2026-06-10', '2026-07-14', '2026-08-12', '2026-09-11', '2026-10-14', '2026-11-10', '2026-12-10']
    nxt = lambda us: next((d for d in dates if d > us), None)
    ev = {'FOMC 다음 날': {nxt(u) for u in FOMC_US} - {None}, 'CPI 다음 날': {nxt(u) for u in CPI_US} - {None}}
    exp_m, exp_q = set(), set()
    for y in (2025, 2026):
        for m in range(1, 13):
            first = Date(y, m, 1); th = [Date(y, m, k) for k in range(1, 15) if Date(y, m, k).weekday() == 3][1].isoformat()
            if th < dates[0] or th > dates[-1]: continue
            i = bisect_right(dates, th) - 1                        # 그날이 휴장이면 앞 거래일
            if i < 0: continue
            exp_m.add(dates[i])
            if m in (3, 6, 9, 12): exp_q.add(dates[i])
    ev['옵션 만기일(월물)'] = exp_m; ev['동시 만기일(3·6·9·12월)'] = exp_q
    rows = []
    for aid in MAIN + OPT:
        tr = CT[aid]; cut = CUT[aid]
        for part, sub in (('전체', tr), ('뒤 구간', [t for t in tr if cut and t['date'] >= cut])):
            for nm, S in ev.items():
                on = [t['net'] for t in sub if t['date'] in S]; off = [t['net'] for t in sub if t['date'] not in S]
                tw = welch(on, off)
                rows.append(dict(agent=aid, part=part, event=nm, on_n=len(on), on_mean=r3(np.mean(on)) if on else None, off_n=len(off), off_mean=r3(np.mean(off)) if off else None,
                                 t=r3(tw), flag=bool(tw is not None and tw <= -2)))
    pooled = {}
    for nm, S in ev.items():
        for part in ('전체', '뒤 구간'):
            allt = [t for aid in MAIN for t in CT[aid] if part == '전체' or (CUT[aid] and t['date'] >= CUT[aid])]
            on = [t['net'] for t in allt if t['date'] in S]; off = [t['net'] for t in allt if t['date'] not in S]
            pooled[f'{nm} · {part}'] = dict(on=sm(on), off=sm(off), t=r3(welch(on, off)), on_days=len({t['date'] for t in allt if t['date'] in S}))
    # 같은 날 여러 에이전트 거래는 함께 움직이므로 날 단위로도 본다(그날 거래 평균 하나 = 표본 하나) · 시장(KODEX 200 시가→종가)도 같은 날로
    k2oc = {r.date: (r.c / r.o - 1) * 100 for r in k2.itertuples() if r.o == r.o and r.o > 0}
    daylevel = {}
    for nm, S in ev.items():
        for part in ('전체', '뒤 구간'):
            by = {}
            for aid in MAIN:
                for t in CT[aid]:
                    if part == '전체' or (CUT[aid] and t['date'] >= CUT[aid]): by.setdefault(t['date'], []).append(t['net'])
            dm = {d: float(np.mean(v)) for d, v in by.items()}
            on = [v for d, v in dm.items() if d in S]; off = [v for d, v in dm.items() if d not in S]
            mk_on = [k2oc[d] for d in dm if d in S and d in k2oc]; mk_off = [k2oc[d] for d in dm if d not in S and d in k2oc]
            daylevel[f'{nm} · {part}'] = dict(days_on=len(on), on_mean=r3(np.mean(on)) if on else None, off_mean=r3(np.mean(off)) if off else None, t=r3(welch(on, off)),
                                              kodex200_oc_on=r3(np.mean(mk_on)) if mk_on else None, kodex200_oc_off=r3(np.mean(mk_off)) if mk_off else None)
    n_tests = sum(1 for r in rows if r['t'] is not None)
    pd.DataFrame(rows).to_csv(os.path.join(a_.out, 'r32_events.csv'), index=False, encoding='utf-8-sig')
    return dict(method='미국 FOMC 결정일·CPI 발표일(미국 날짜)의 다음 한국 거래일, 옵션 월물 만기일(둘째 목요일, 휴장이면 앞 거래일)·동시 만기일로 날짜를 표시하고 에이전트 지금 설정 거래를 그날과 다른 날로 나눠 웰치 t. 판정(먼저 적은 것): 그날 손실이 t −2 이하면 "그날 쉬기"를 사용자에게 제안.',
                sources=dict(fomc='federalreserve.gov FOMC 일정(2025-12-09~10 … 2026-12-08~09)', cpi='bls.gov CPI 발표 일정(2025-11월분은 2025-12-18 발표, 2026-01월분은 2026-02-13 으로 늦춰짐)'),
                event_days={k: sorted(v) for k, v in ev.items()}, pooled_main=pooled, daylevel_main=daylevel, n_tests=n_tests, chance_flags=r3(n_tests * 0.025), rows=rows, flags=[(r['agent'], r['part'], r['event'], r['on_n'], r['on_mean'], r['t']) for r in rows if r['flag']])


json.dump(OUT, open(os.path.join(a_.out, 'research_1211.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('모두 끝', f'{time.time() - T0:.0f}초', {k: ('실패' if 'error' in v else '끝') for k, v in OUT['items'].items()}, flush=True)

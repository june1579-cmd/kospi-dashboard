# -*- coding: utf-8 -*-
"""종목 패턴 — 방향 확률 모형과 채점(2026-12-09). numpy 만 쓴다.

  fit_logit / predict      L2 로지스틱 회귀(뉴턴법) — 표준화한 특징
  Scaler                   학습 구간에서만 정한 자르기(1%·99%)·평균·표준편차
  walk_forward             걷기 전진: T 날 종가까지 결과가 난 표본(t + h ≤ T)으로만 학습해 T 부터 다음 학습 전까지 예측
  metrics / bootstrap_bss  Brier·기준선 Brier·BSS·정확도·AUC·같은 날 종목 순위 AUC, 날짜 묶음 부트스트랩
"""
import math
import numpy as np


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def fit_logit(X, y, lam=5.0, w=None, beta0=None, iters=30, tol=1e-7):
    n, d = X.shape
    Xb = np.hstack([np.ones((n, 1)), X])
    sw = np.ones(n) if w is None else w
    if beta0 is not None and len(beta0) == d + 1: b = beta0.copy()
    else:
        b = np.zeros(d + 1); p0 = float(np.clip(np.average(y, weights=sw), 1e-3, 1 - 1e-3)); b[0] = math.log(p0 / (1 - p0))
    R = lam * np.eye(d + 1); R[0, 0] = 0.0
    for _ in range(iters):
        p = sigmoid(Xb @ b)
        W = sw * p * (1 - p)
        g = Xb.T @ (sw * (y - p)) - R @ b
        H = (Xb.T * W) @ Xb + R
        try: step = np.linalg.solve(H, g)
        except np.linalg.LinAlgError: step = np.linalg.lstsq(H, g, rcond=None)[0]
        b += step
        if np.max(np.abs(step)) < tol: break
    return b


def predict(b, X):
    return sigmoid(b[0] + X @ b[1:])


class Scaler:
    def __init__(self, X):
        self.lo = np.nanpercentile(X, 1, axis=0); self.hi = np.nanpercentile(X, 99, axis=0)
        Xc = np.clip(X, self.lo, self.hi)
        self.mu = np.nanmean(Xc, axis=0); sd = np.nanstd(Xc, axis=0)
        self.sd = np.where(np.isfinite(sd) & (sd > 1e-12), sd, 1.0)
        self.mu = np.where(np.isfinite(self.mu), self.mu, 0.0)
        self.lo = np.where(np.isfinite(self.lo), self.lo, -np.inf); self.hi = np.where(np.isfinite(self.hi), self.hi, np.inf)

    def __call__(self, X):
        Z = (np.clip(X, self.lo, self.hi) - self.mu) / self.sd
        return np.where(np.isfinite(Z), Z, 0.0)


def pick_lambda(X, Y, D, tr, h, grid, embargo=None):
    """학습 구간 안에서만: 앞 80% 날짜로 맞추고 뒤 20%(h 일 띄움)로 로그 손실을 재서 가장 나은 λ(학습 표본 수 대비 비율)를 고른다"""
    days = np.unique(D[tr])
    if len(days) < 30: return grid[len(grid) // 2], {}
    cut = days[int(len(days) * 0.8)]; emb = h if embargo is None else embargo
    fit = tr & (D + h <= cut - emb) ; val = tr & (D >= cut)
    if fit.sum() < 500 or val.sum() < 200: return grid[len(grid) // 2], {}
    sc = Scaler(X[fit]); Xf = sc(X[fit]); Xv = sc(X[val]); yf = Y[fit]; yv = Y[val]
    best = None; score = {}; b = None
    for g in grid:
        b = fit_logit(Xf, yf, lam=g * len(yf), beta0=b, iters=12)
        p = np.clip(predict(b, Xv), 1e-4, 1 - 1e-4)
        ll = float(-np.mean(yv * np.log(p) + (1 - yv) * np.log(1 - p))); score[g] = ll
        if best is None or ll < score[best] - 1e-9: best = g
    return best, score


def walk_forward(X, Y, D, n_dates, h, start, step=5, lam_grid=(0.002, 0.01, 0.05, 0.25), min_train_dates=40, burn=0, pick_every=4, log=None):
    """X (N, d) · Y (N,) 0/1/nan · D (N,) 날짜 인덱스 → (예측 p, 그때 기준선 p0, 마지막 계수, 학습 횟수, 고른 λ 기록)
    T 날 종가에 결과가 난 표본(t + h ≤ T)만으로 학습하고 T ~ T+step-1 날을 예측한다. λ 는 학습 구간 안 검증으로만 고른다(pick_every 번마다)."""
    N = len(Y); P = np.full(N, np.nan); B = np.full(N, np.nan); beta = None; fits = 0; lam = lam_grid[len(lam_grid) // 2]; picks = []
    order = np.argsort(D, kind='stable'); Ds = D[order]
    for T in range(start, n_dates, step):
        tr = (D + h <= T) & np.isfinite(Y) & (D >= burn)
        if len(np.unique(D[tr])) < min_train_dates: continue
        lo = np.searchsorted(Ds, T, 'left'); hi = np.searchsorted(Ds, T + step, 'left')
        rows = order[lo:hi]
        if not len(rows): continue
        if fits % pick_every == 0:
            lam, sc_ = pick_lambda(X, Y, D, tr, h, lam_grid); picks.append([int(T), lam])
        sc = Scaler(X[tr]); Xt = sc(X[tr]); yt = Y[tr]
        beta = fit_logit(Xt, yt, lam=lam * len(yt), beta0=beta, iters=10 if beta is not None else 30)
        P[rows] = predict(beta, sc(X[rows])); B[rows] = float(yt.mean()); fits += 1
        if log and fits % 10 == 1: log(f'  h={h} 학습 {fits}번째 · T={T} · 표본 {int(tr.sum())} · λ {lam}')
    return P, B, beta, fits, picks


def auc(p, y):
    m = np.isfinite(p) & np.isfinite(y); p = p[m]; y = y[m]
    n1 = int((y == 1).sum()); n0 = int((y == 0).sum())
    if n1 == 0 or n0 == 0: return np.nan
    order = np.argsort(p, kind='mergesort'); ranks = np.empty(len(p)); ranks[order] = np.arange(1, len(p) + 1)
    # 같은 값은 평균 순위
    ps = p[order]; i = 0
    while i < len(ps):
        j = i
        while j + 1 < len(ps) and ps[j + 1] == ps[i]: j += 1
        if j > i: ranks[order[i:j + 1]] = (i + j + 2) / 2.0
        i = j + 1
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def metrics(p, b, y, D=None):
    m = np.isfinite(p) & np.isfinite(b) & np.isfinite(y)
    if m.sum() == 0: return None
    p = p[m]; b = b[m]; y = y[m]
    br = float(np.mean((p - y) ** 2)); bb = float(np.mean((b - y) ** 2))
    acc = float(np.mean((p > 0.5) == (y == 1))); acc_b = float(np.mean((b > 0.5) == (y == 1)))
    out = {'n': int(m.sum()), 'brier': br, 'brier_base': bb, 'bss': (1 - br / bb) if bb > 0 else np.nan, 'acc': acc, 'acc_base': acc_b, 'auc': auc(p, y),
           'up_rate': float(y.mean()), 'p_mean': float(p.mean())}
    if D is not None:
        Dm = D[m]; out['n_days'] = int(len(np.unique(Dm)))
        cs = []
        for d in np.unique(Dm):
            k = Dm == d
            if k.sum() >= 20:
                a = auc(p[k], y[k])
                if np.isfinite(a): cs.append(a)
        out['cs_auc'] = float(np.mean(cs)) if cs else np.nan; out['cs_days'] = len(cs)
    return out


def bootstrap_bss(p, b, y, D, block=1, reps=400, seed=20261209):
    """날짜 묶음(길이 block) 부트스트랩 → BSS 의 2.5%·97.5% 분위"""
    m = np.isfinite(p) & np.isfinite(b) & np.isfinite(y)
    if m.sum() < 50: return (np.nan, np.nan)
    p = p[m]; b = b[m]; y = y[m]; Dm = D[m]
    days = np.unique(Dm); nd = len(days)
    if nd < 10: return (np.nan, np.nan)
    di = np.searchsorted(days, Dm)
    se = np.bincount(di, weights=(p - y) ** 2, minlength=nd); sb = np.bincount(di, weights=(b - y) ** 2, minlength=nd)
    rng = np.random.default_rng(seed); block = max(1, int(block)); nb = int(math.ceil(nd / block)); out = []
    for _ in range(reps):
        st = rng.integers(0, max(1, nd - block + 1), nb)
        idx = np.concatenate([np.arange(s, min(nd, s + block)) for s in st])[:nd]
        E = se[idx].sum(); Bb = sb[idx].sum()
        if Bb > 0: out.append(1 - E / Bb)
    if not out: return (np.nan, np.nan)
    return (float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5)))


def grade(met, ci, halves, h, rules):
    """잠금 규칙(stockpat/rules.json)으로 등급: 통과 / 관찰 / 미달 / 기록 없음"""
    if not met: return '기록 없음', '걷기 전진 예측이 아직 없음'
    G = rules['grade']; need = G['min_days'].get(str(h), 999)
    why = []
    ok = True
    if met.get('n_days', 0) < need: ok = False; why.append(f"검증 날 {met.get('n_days', 0)}일 < {need}일")
    if not (met['bss'] > G['bss_gt']): ok = False; why.append(f"BSS {met['bss'] * 100:.1f}% ≤ 0")
    if not (np.isfinite(ci[0]) and ci[0] > G['ci_low_gt']): ok = False; why.append('부트스트랩 하한 ≤ 0')
    if G.get('acc_gt_base') and not (met['acc'] > met['acc_base']): ok = False; why.append('정확도가 기준선 이하')
    if any(not (x is not None and np.isfinite(x) and x > G['halves_bss_gt']) for x in halves): ok = False; why.append('앞·뒤 절반 중 BSS ≤ 0')
    cap = (G.get('max_grade') or {}).get(str(h))
    if ok and cap != '관찰': return '통과', '모든 조건 통과'
    if met['bss'] > 0: return '관찰', ' · '.join(why) if why else '지평이 길어 표본이 겹침 — 관찰 등급으로만'
    return '미달', ' · '.join(why)

#!/usr/bin/env python3
"""태양·그림자(선행·후행) — 계산 공통(과거 검증 hist.py · 실시간 rt.py 가 같은 식을 쓴다). 2026-12-07.

사용자 요청(2026-12-07): "실시간으로 하락이나 상승을 먼저 하는 선 반영 주도주를 찾아 선행 그래프를 그려서 늦게 반응하는 종목을 찾아 고점과 저점을 분석.
선행 종목을 태양, 늦게 반응하는 종목을 그림자로 표기. 그 시간차를 이용해서 매수 매도 신호를 찾기 위함."
정한 범위(같은 날 사용자 답): 코스피 거래대금 상위 300 · 실시간은 단계 전환(지금은 추가 호출 0) · 신호 대상 = 그림자 종목 + 코스피 지수 ETF + 코스피200 선물
                              · 과거 검증은 받아 둔 자료로 먼저 · 통과 기준 = 비용을 빼고도 표본 밖에서 이익이 남고 앞·뒤 기간 모두 유지(lead/rules.json), 알림 없음.

용어
  · 분 수익률 r = ln(이번 분 종가 ÷ 앞 분 종가), 정규장 09:00~15:19(380칸). 15:30 종가 한 칸은 시간차 계산에서 뺀다.
  · 지수 = 코스피. 과거 = 합성 코스피(구성 종목 주식수 × 분 종가 합, lead-data 가지 README), 실시간 = 실제 코스피 지수.
  · 자기 자신 빼기: 종목 i 와 견줄 때는 지수에서 그 종목 몫을 뺀 값 (지수 − 비중×종목) ÷ (1 − 비중) 을 쓴다(삼성전자처럼 비중이 큰 종목이 '자기 자신'과 견주어지는 것을 막는다).
  · 시간차 상관 ρ(k) = 종목의 t분 수익률과 지수의 t+k분 수익률의 상관. k > 0 쪽이 크면 종목이 먼저(태양), k < 0 쪽이 크면 종목이 나중(그림자).
  · 앞섬 점수 L = Σ ρ(1..5) − Σ ρ(−1..−5). 날마다 하나씩 내서 창(20거래일) 안의 평균 ÷ 표준오차 = t 값.
  · 먼저 간 몫·늦게 온 몫(%) = 함께 움직인 정도(양인 ρ 의 합, −5~+5분) 가운데 k > 0 쪽·k < 0 쪽이 차지하는 비율, 평균 시간(분) = 그쪽 ρ 로 잰 k 의 평균.
  · '지수와 같은 모양' = 대상 300 가운데 지수와의 5분 수익률 상관이 큰 쪽 절반(150종목)만 태양·그림자 후보로 본다.
  · 베타 = 5분 수익률로 잰 지수 대비 민감도(0.5~2.0 으로 자름). 묶음 선(태양·그림자 평균)은 종목 수익률 ÷ 베타 의 가중 평균이라 '지수 크기'로 맞춰져 있다.
받지 못한 값은 비운다(추정으로 채우지 않음). 주문은 하지 않는다 — 계산만.
"""
import json, math, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
K = 10                    # 시간차 범위(±분)
KL = 5                    # 앞섬 점수에 쓰는 범위(1~5분)
W = 20                    # 태양·그림자를 고르는 창(거래일)
NU = 300                  # 대상: 코스피 거래대금 상위 300(직전 창 평균 — 그날 전까지의 값만)
NREG = 380                # 09:00~15:19
N_SUN, N_SHADOW = 10, 20  # 묶음에 넣는 종목 수(많아야) — t 값이 큰 순
T_MIN_SUN = 1.0           # 태양: t 1 이상인 것 가운데 위에서 10개(1분 단위에서는 지수보다 먼저 가는 종목이 드물어 문턱을 낮춰 두고, 2 이상인지는 따로 표시)
T_MIN = 2.0               # 그림자: t −2 이하(통계로 뚜렷한 것만)
RHO0_MIN = 0.10           # 지수와 같은 분에 함께 움직이는 정도의 하한
SHAPE_TOP = 0.5           # '지수와 같은 모양': 대상 300 가운데 5분 수익률 상관이 큰 쪽 절반만 태양·그림자 후보로 본다(사용자 정의 "코스피 지수의 그래프와 같은 모양" — 첫 계산 뒤 2026-12-07 추가, 신호 성적이 아니라 모양 기준. 고정 값 0.4 는 조용한 장에서 후보가 거의 사라져 순위로 바꿈)
MIN_DAYS = 15             # 창 20일 가운데 자료가 있어야 하는 날 수
BETA_LO, BETA_HI = 0.5, 2.0
ZX = 1.5                  # 그림자 따라잡기: 지수 움직임이 평소의 몇 배 이상일 때만
F1_GRID = [(m, z, h) for m in (3, 5, 10) for z in (1.5, 2.0, 2.5) for h in (5, 10, 20)]       # 선행 격차: 보는 분 · 문턱 · 들고 있는 분
F2_GRID = [(th, h) for th in (0.2, 0.3, 0.4) for h in (10, 20, 30)]                            # 태양 전환: 되돌림 % · 들고 있는 분
F3_GRID = [(m, z, h) for m in (3, 5, 10) for z in (1.0, 1.5, 2.0) for h in (5, 10, 20)]       # 그림자 따라잡기
T_FIRST, T_LAST = 5, 370  # 신호를 내는 구간: 09:05 ~ 15:10 (칸 번호)
ETF_LONG, ETF_LEV, ETF_INV = '069500', '122630', '114800'


def krx_tick(p):
    """주식 호가 단위(2023년 통일 기준)"""
    p = float(p)
    return 1 if p < 2000 else 5 if p < 5000 else 10 if p < 20000 else 50 if p < 50000 else 100 if p < 200000 else 500 if p < 500000 else 1000


def etf_tick(p):
    return 1 if float(p) < 2000 else 5


def load_rules(path=None):
    return json.load(open(path or os.path.join(HERE, 'rules.json'), encoding='utf-8'))


def load_day(path):
    z = np.load(path, allow_pickle=False)
    d = {k: z[k] for k in z.files}
    d['date'] = str(d['date']); d['codes'] = [str(c) for c in d['codes']]; d['etf_codes'] = [str(c) for c in d['etf_codes']]
    return d


def logret(px):
    """[종목, 분] 값 → 같은 꼴의 분 수익률(첫 칸 0). 0 이하 값은 0 수익률로 둔다."""
    p = np.asarray(px, dtype=float); r = np.zeros_like(p)
    ok = (p[..., 1:] > 0) & (p[..., :-1] > 0)
    with np.errstate(divide='ignore', invalid='ignore'):
        v = np.log(p[..., 1:] / p[..., :-1])
    r[..., 1:] = np.where(ok, v, 0.0)
    return r


def loo(r, x, w):
    """자기 자신 빼기: 종목마다의 '나를 뺀 지수' 수익률 [종목, 분]"""
    w = np.clip(np.asarray(w, dtype=float), 0.0, 0.9)[:, None]
    return (x[None, :] - w * r) / (1.0 - w)


def xstats(r, X, kmax=K):
    """종목 수익률 r[종목, 분] 과 그 종목이 견줄 지수 X[종목, 분] 의 시간차 곱합.
    → num[종목, 2K+1](k = −K..K, 종목 t 와 지수 t+k), den_r[종목], den_x[종목]. 하루 안에서 평균을 뺀다."""
    r = r - r.mean(axis=1, keepdims=True); X = X - X.mean(axis=1, keepdims=True)
    n, T = r.shape; num = np.zeros((n, 2 * kmax + 1))
    for k in range(-kmax, kmax + 1):
        if k >= 0: num[:, k + kmax] = (r[:, :T - k] * X[:, k:]).sum(axis=1)
        else: num[:, k + kmax] = (r[:, -k:] * X[:, :T + k]).sum(axis=1)
    return num, (r * r).sum(axis=1), (X * X).sum(axis=1)


def rho_of(num, den_r, den_x):
    d = np.sqrt(np.maximum(den_r, 0) * np.maximum(den_x, 0))
    with np.errstate(divide='ignore', invalid='ignore'):
        return np.where(d[..., None] > 0, num / d[..., None], np.nan)


def lead_score(rho, kl=KL, kmax=K):
    """앞섬 점수 L = Σρ(1..kl) − Σρ(−1..−kl)"""
    return rho[..., kmax + 1:kmax + 1 + kl].sum(axis=-1) - rho[..., kmax - kl:kmax].sum(axis=-1)


def tau_of(rho, kmax=K):
    """앞선 시간(분): 양(+)인 ρ(k) 의 무게중심. 양인 값이 없으면 비움"""
    ks = np.arange(-kmax, kmax + 1); p = np.where(np.isfinite(rho), np.maximum(rho, 0.0), 0.0); s = p.sum(axis=-1)
    with np.errstate(divide='ignore', invalid='ignore'):
        return np.where(s > 0, (p * ks).sum(axis=-1) / s, np.nan)


def beta5(r, X):
    """5분 수익률로 잰 베타·상관의 재료(곱합, 지수 제곱합, 종목 제곱합) — 날마다 더해 쓴다"""
    n, T = r.shape; m = (T // 5) * 5
    a = r[:, :m].reshape(n, -1, 5).sum(axis=2); b = X[:, :m].reshape(n, -1, 5).sum(axis=2)
    return (a * b).sum(axis=1), (b * b).sum(axis=1), (a * a).sum(axis=1)


def shares(rho, kl=KL, kmax=K):
    """함께 움직인 정도(양인 ρ 의 합, −kl~+kl) 가운데 먼저 간 몫·늦게 온 몫(%)과 그 평균 시간(분).
    → (먼저 몫 %, 먼저 평균 분, 늦게 몫 %, 늦게 평균 분). ρ(0) 이 대부분이면 두 몫 다 작다."""
    p = np.where(np.isfinite(rho), np.maximum(rho, 0.0), 0.0)
    lead = p[..., kmax + 1:kmax + 1 + kl]; lag = p[..., kmax - kl:kmax][..., ::-1]; tot = lead.sum(axis=-1) + lag.sum(axis=-1) + p[..., kmax]
    ks = np.arange(1, kl + 1)
    with np.errstate(divide='ignore', invalid='ignore'):
        return (np.where(tot > 0, 100.0 * lead.sum(axis=-1) / tot, np.nan), np.where(lead.sum(axis=-1) > 0, (lead * ks).sum(axis=-1) / lead.sum(axis=-1), np.nan),
                np.where(tot > 0, 100.0 * lag.sum(axis=-1) / tot, np.nan), np.where(lag.sum(axis=-1) > 0, (lag * ks).sum(axis=-1) / lag.sum(axis=-1), np.nan))


def composite(r, betas, weights):
    """묶음 선의 분 수익률 = Σ 가중치 × (종목 수익률 ÷ 베타). r[구성 종목, 분]"""
    if len(r) == 0: return None
    w = np.asarray(weights, dtype=float); w = w / w.sum()
    return (r / np.asarray(betas, dtype=float)[:, None] * w[:, None]).sum(axis=0)


def roll(x, m):
    """끝이 t 인 m 분 합(앞쪽 m−1 칸은 있는 만큼만) — 그 시각까지의 값만 쓴다"""
    c = np.concatenate([[0.0], np.cumsum(x)]); i = np.arange(1, len(x) + 1)
    return c[i] - c[np.maximum(i - m, 0)]


def zigzag(p, thr):
    """되돌림 thr(%p) 로 본 고점·저점. p = 누적 등락(%). → [(극점 칸, +1 고점 / −1 저점, 확인된 칸)] — 확인된 칸에서야 알 수 있다"""
    out = []; state = 0; hi = lo = p[0]; ihi = ilo = 0
    for i in range(1, len(p)):
        v = p[i]
        if state == 0:
            if v > hi: hi, ihi = v, i
            if v < lo: lo, ilo = v, i
            if hi - v >= thr: out.append((ihi, 1, i)); state = -1; lo, ilo = v, i
            elif v - lo >= thr: out.append((ilo, -1, i)); state = 1; hi, ihi = v, i
        elif state == -1:
            if v < lo: lo, ilo = v, i
            elif v - lo >= thr: out.append((ilo, -1, i)); state = 1; hi, ihi = v, i
        else:
            if v > hi: hi, ihi = v, i
            elif hi - v >= thr: out.append((ihi, 1, i)); state = -1; lo, ilo = v, i
    return out


def no_overlap(idxs, hold):
    """앞 신호를 들고 있는 동안(다음 분 진입 + hold 분) 나온 신호는 버린다"""
    out = []; free = -1
    for t in idxs:
        if t >= free: out.append(int(t)); free = t + 1 + hold
    return out


def f1_signals(c, x, s_m, m, z):
    """선행 격차: 태양 묶음이 지수보다 m 분 동안 더 간 폭 G 가 평소 크기 s_m 의 z 배를 넘으면 지수가 따라간다고 본다. → [(칸, 방향, 값)]"""
    if c is None or not s_m or s_m <= 0: return []
    g = roll(c - x, m) / s_m; hi = min(len(g), T_LAST + 1)
    ts = np.nonzero(np.abs(g[T_FIRST:hi]) >= z)[0] + T_FIRST
    return [(int(t), 1 if g[t] > 0 else -1, float(g[t])) for t in ts]


def f2_signals(c, x, th):
    """태양 전환: 태양 묶음의 고점(저점)이 되돌림 th 로 확인된 순간, 지수가 아직 th 의 절반도 되돌리지 않았으면 지수의 고점(저점)이 가깝다고 본다. → [(칸, 방향, 태양 극점 칸)]"""
    if c is None: return []
    ps = 100.0 * np.cumsum(c); pi = 100.0 * np.cumsum(x); out = []
    for iext, kind, ic in zigzag(ps, th):
        if ic < T_FIRST or ic > T_LAST: continue
        a = max(0, iext - 5); seg = pi[a:ic + 1]
        back = (seg.max() - pi[ic]) if kind == 1 else (pi[ic] - seg.min())
        if back < th / 2.0: out.append((ic, -kind, int(iext)))
    return out


def f3_signals(rj, xj, beta, s_gap, s_x, m, z, zx=ZX):
    """그림자 따라잡기: 지수가 m 분 동안 평소의 zx 배 넘게 움직였는데 그림자 종목이 베타만큼 따라가지 못한 폭이 평소의 z 배를 넘으면 뒤따라간다고 본다. → [(칸, 방향, 값)]"""
    if not s_gap or s_gap <= 0 or not s_x or s_x <= 0: return []
    X = roll(xj, m); gap = (beta * X - roll(rj, m)) / s_gap; hi = min(len(X), T_LAST + 1)
    up = (X >= zx * s_x) & (gap >= z); dn = (X <= -zx * s_x) & (gap <= -z)
    ts = np.nonzero((up | dn)[T_FIRST:hi])[0] + T_FIRST
    return [(int(t), 1 if up[t] else -1, float(gap[t])) for t in ts]


def trade_net(op, t, h, d, tick_fn, fee_pct, tax_pct, slip_ticks=1, tick_abs=None):
    """t 칸에서 결정 → t+1 칸 시가에 불리한 쪽으로 호가 slip_ticks 칸, h 분 뒤(t+1+h 칸) 시가에 불리한 쪽으로 정리. → (순수익률 %, 비용 전 수익률 %) 또는 None.
    d = +1 사서 팔기, −1 팔고 되사기(선물만). 수수료는 양쪽, 세금은 판 금액(모의투자 연구소 paper/rules.json 과 같은 식)."""
    i0, i1 = t + 1, t + 1 + h
    if i1 >= len(op) or i0 >= len(op): return None
    a, b = float(op[i0]), float(op[i1])
    if a <= 0 or b <= 0: return None
    ta = tick_abs if tick_abs is not None else tick_fn(a); tb = tick_abs if tick_abs is not None else tick_fn(b)
    if d > 0: ent, ext = a + slip_ticks * ta, b - slip_ticks * tb; gross = ext / ent - 1.0; raw = b / a - 1.0
    else: ent, ext = a - slip_ticks * ta, b + slip_ticks * tb; gross = ent / ext - 1.0; raw = a / b - 1.0
    return 100.0 * gross - 2.0 * fee_pct - tax_pct, 100.0 * raw


# ── 정의를 고친 기록(숨기지 않는다) ──
FROZEN = '2026-12-07'     # 이 날 뒤로는 태양·그림자 정의를 건드리지 않는다
SEEN_LAST = '20260310'    # 정의를 고치는 동안 성적을 본 마지막 날 — 뒤 구간이 이 날보다 뒤에서 시작해야 '깨끗한 표본 밖 시험'
HISTORY = [
    "첫 계산: 태양·그림자 = |t| 2 이상, 많아야 20·30종목",
    "고침 1: '지수와 같은 모양'(5분 수익률 상관 0.4 이상) 조건을 넣고, 태양은 t 1 이상 가운데 큰 순 10종목 · 그림자는 t −2 이하 20종목으로",
    "고침 2: 같은 모양 조건을 고정 값 0.4 → 대상 300종목 가운데 상관이 큰 쪽 절반으로(고정 값에서는 과거를 걸어가며 계산할 때 묶음이 자주 비었다: 태양 평균 3.1종목)",
    "세 번 모두 뒤 구간 성적을 본 뒤에 고쳤다. 그래서 2026-03-10 까지의 뒤 구간 숫자는 깨끗한 표본 밖 시험이 아니다. 2026-12-07 에 정의를 동결했고, 그 뒤에 더해지는 날짜가 시험이다.",
]


def tick_vec(p, kind):
    """값 배열의 호가 단위(kind = 'stock' | 'etf' | 숫자면 그 값 고정)"""
    p = np.asarray(p, dtype=float)
    if kind == 'stock': return np.select([p < 2000, p < 5000, p < 20000, p < 50000, p < 200000, p < 500000], [1, 5, 10, 50, 100, 500], 1000).astype(float)
    if kind == 'etf': return np.where(p < 2000, 1.0, 5.0)
    return np.full(p.shape, float(kind))


def base_net(op, h, d, kind, fee_pct, tax_pct, slip_ticks=1):
    """같은 날 '무조건 진입' 평균(견줌용 — 등급에는 쓰지 않는다): 신호를 낼 수 있는 모든 분(09:05~15:10)에 같은 방향·같은 보유 시간·같은 비용으로 들어갔을 때의 평균 순수익률(%).
    그날 시장이 그냥 오르내린 몫이다. 없으면 None"""
    op = np.asarray(op, dtype=float); t = np.arange(T_FIRST, T_LAST + 1); t = t[t + 1 + h < len(op)]
    if not len(t): return None
    a = op[t + 1]; b = op[t + 1 + h]; ok = (a > 0) & (b > 0)
    if not ok.any(): return None
    a = a[ok]; b = b[ok]; ta = tick_vec(a, kind) * slip_ticks; tb = tick_vec(b, kind) * slip_ticks
    g = ((b - tb) / (a + ta) - 1.0) if d > 0 else ((a - ta) / (b + tb) - 1.0)
    return float(100.0 * g.mean() - 2.0 * fee_pct - tax_pct)


def boot_p(day_vals, B=2000, seed=20261207):
    """날짜 묶음 부트스트랩: 날짜를 복원 추출해 '거래 평균이 0 이하'였던 비율(한쪽 p). day_vals = {날짜: [순수익률…]}"""
    days = [d for d in sorted(day_vals) if len(day_vals[d])]
    if len(days) < 5: return None
    s = np.array([sum(day_vals[d]) for d in days]); n = np.array([len(day_vals[d]) for d in days])
    rng = np.random.default_rng(seed); ix = rng.integers(0, len(days), size=(B, len(days)))
    m = s[ix].sum(axis=1) / n[ix].sum(axis=1)
    return float((m <= 0).mean())


def summarize(tr):
    """거래 [(날짜, 순수익률, 비용 전 수익률, 같은 날 무조건 진입 평균 또는 None)] → 건수·날 수·평균·단순 합계·이긴 비율·비용 전 평균 + 견줌(무조건 진입 평균 · 초과 = 순수익률 − 무조건 진입)"""
    if not tr: return {'n': 0, 'days': 0, 'mean': None, 'sum': 0.0, 'hit': None, 'gross': None, 'base': None, 'excess': None}
    v = np.array([x[1] for x in tr]); g = np.array([x[2] for x in tr])
    bb = [(x[1], x[3]) for x in tr if len(x) > 3 and x[3] is not None]
    return {'n': int(len(v)), 'days': len({x[0] for x in tr}), 'mean': round(float(v.mean()), 4), 'sum': round(float(v.sum()), 2), 'hit': round(100.0 * float((v > 0).mean()), 1),
            'gross': round(float(g.mean()), 4),
            'base': round(float(np.mean([b for _, b in bb])), 4) if bb else None, 'excess': round(float(np.mean([a - b for a, b in bb])), 4) if bb else None}


def grade(front, test, p, rules, p_ex=None):
    """통과 / 관찰 / 미달 (lead/rules.json 의 gate). gate.beat_base 가 켜져 있으면 '같은 날 무조건 진입보다 나을 것'도 본다(2026-12-07 사용자 승인)"""
    g = rules['gate']; bb = bool(g.get('beat_base'))
    if not test['n'] or test['mean'] is None: return '자료 부족'
    if test['mean'] <= 0: return '미달'
    if bb and test.get('excess') is not None and test['excess'] <= 0: return '미달'
    ok = (test['n'] >= g['min_test_trades'] and test['days'] >= g['min_test_days'] and p is not None and p < g['p']
          and front['n'] > 0 and (front['mean'] or 0) > 0)
    if bb: ok = ok and (test.get('excess') or 0) > 0 and p_ex is not None and p_ex < g['p'] and (front.get('excess') or 0) > 0
    return '통과' if ok else '관찰'

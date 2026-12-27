# -*- coding: utf-8 -*-
"""삼성전자 분석창 — 급락·급등 공통점(분 단위)   (2026-12-24 사용자 요청 "과거 큰폭의 하락시 공통 특이점, 상승 공통 특이점 분단위 분석")

선택(질문 카드): 사건 세 갈래 모두 · 전조·진행·이후 모두 · 후보 자료 네 가지 모두 · 표본 밖 검증 + 등급 · 분석창 새 구역 + 매일 갱신 + 실시간 '지금 닮은 정도'

사건(삼성전자 005930, 1분봉이 있는 2025-12-10~):
  A 하루 등락   종가가 전일 종가 대비 ±5% 이상(KRX 공식 종가)
  B 장중 급변   정규장 1분 종가로 30분 안에 ±3% 이상 — 시작 = 그 움직임 직전의 꼭대기(바닥), 기준 통과 = 처음 ±3% 가 된 분,
                끝 = 그 뒤 가장 낮은(높은) 종가(1% 되돌리거나 30분 동안 새 저가(고가)가 없으면 끝). 구간끼리 겹치지 않는다.
  C 시가 갭     시가가 전일 종가 대비 ±3% 이상
특이점 후보 = 그 시각(시작 분의 종가까지) 또는 그날 개장 전에 이미 알 수 있던 값만. 발표가 늦는 자료는 늦는 만큼 뒤로 물려 쓴다
  (공매도 잔고 3거래일 · 신용·대차 2거래일 · 투자자별·프로그램·공매도 거래 1거래일 전 값).
공통이라 부르는 기준(표본 밖 검증 + 등급):
  발견 구간(~SPLIT)의 '평소' 분포에서 문턱 넷(하위 20%·33%, 상위 33%·20%)을 만들고, 사건에서 가장 두드러진 조건 하나를 고른다.
  그 문턱을 그대로 검증 구간(SPLIT 뒤)에 적용한다. 평소 = 사건이 아닌 시점.
    · 하루·갭 사건은 다른 날.
    · 장중 사건은 '직전 15분 최고가(급등은 최저가)를 막 찍은 분' 가운데 사건으로 이어지지 않은 것(시간대 비중을 사건과 맞춤).
      꼭대기는 원래 오른 뒤에 생기므로 아무 시점과 견주면 '직전에 올랐다'가 당연히 특이점으로 잡힌다 — 그래서 여느 꼭대기(바닥)와 견준다.
      같은 날 구간이 여럿이면 날마다 같은 무게로 센다(한 날의 구간들이 서로 닮아 p 가 부풀지 않게).
  통과 = 발견 구간 배수 ≥ 1.5 · p ≤ 0.01 이고 검증 구간에서도 배수 ≥ 1.3 · p ≤ 0.05 (발견 12·검증 8 이상 — 장중은 날 수)
  관찰 = 발견 구간에서는 같은 기준으로 뚜렷했지만 검증에서 유지되지 않았거나 검증 표본이 모자람
  배수 = 사건에서 조건이 맞은 비율 ÷ 평소에 맞는 비율, p = 평소 비율로 그만큼 이상 맞을 확률(이항).
  사건 표지를 무작위 시점으로 바꿔 같은 절차를 되풀이해 '우연만으로 통과하는 개수'도 함께 낸다.
값은 받은 그대로 센다. 없는 자료는 빈칸(확인 불가)으로 두고 채우지 않는다. 투자 권유가 아니다.

읽는 곳(모두 저장소 안 — 새 수집 없음):
  --sd     samsung-data 가지     m1/YYYY-MM.json.gz(1분봉) · daily/*.csv · d/날짜.json.gz(틱·세력 처리, 2026-12-14~)
  --vp     vp-data 가지          bars/stk/YYYY-MM.csv.gz(대형주 10종목 1분봉)
  --reach  reach-bars 가지       bars/fut(코스피200 선물 1분봉) · bars/etf(KODEX 200) · bars/nxp(NXT 프리마켓)
  --flow   intraday-flow 가지    flow/YYYY-MM/날짜*.csv(장중 5초 수급, 2026-11-26~)
  --root   main                  fo/data/px.csv(미국 지수·환율) · fo/data/night_hourly.csv(야간선물) · fo/data/vix.csv · docs/fo/data/kr_fut.csv(선물 투자자·베이시스)
쓰는 곳: <sd>/ev/events.json.gz (웹판 「급락·급등 공통점」 구역) · <docs>/ev_summary.json
실행:  python samsung/events.py --sd _sd --vp _br/vp-data --reach _br/reach-bars --flow _br/intraday-flow --root . --docs docs/samsung/data
"""
import argparse, csv, glob, gzip, json, math, os, sys, time, warnings
from datetime import date, datetime, timedelta, timezone

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as _sw

warnings.filterwarnings('ignore')
KST = timezone(timedelta(hours=9))
CODE = '005930'
M0, M1 = 540, 919                 # 정규장 연속 매매 09:00~15:19 (1분봉 380개)
N = M1 - M0 + 1
SPLIT = '2026-06-30'              # 발견 구간 끝. 고정 — 날이 쌓이면 검증 구간만 늘어난다(사건 수가 양쪽에 고르게 들도록 잡음: 2026-07-31 로 두면 검증 쪽 사건이 7~19건뿐)
TH_DAY, TH_INTRA, TH_GAP, WIN, REB = 5.0, 3.0, 3.0, 30, 1.0
GRID = 5                          # 평소 시점 눈금(분)
PEERS = [('000660', 'SK하이닉스'), ('373220', 'LG에너지솔루션'), ('207940', '삼성바이오로직스'), ('005380', '현대차'), ('105560', 'KB금융'),
         ('068270', '셀트리온'), ('032830', '삼성생명'), ('009150', '삼성전기'), ('402340', 'SK스퀘어')]
P_DISC, P_VAL, L_DISC, L_VAL = 0.01, 0.05, 1.5, 1.3
P_WATCH, L_WATCH = 0.05, 1.3      # '반대 방향 사건에서도 맞는가'(둘 다 표시)를 가르는 느슨한 기준
FRESH = 15                        # 장중 사건 전조의 비교 대상: 직전 15분(자기 포함) 최고가(최저가)를 막 찍은 분
MIN_DISC, MIN_VAL = 12, 8
NULL_B = 60                       # 무작위 표지 되풀이 횟수
T0 = time.time()


def log(*a): print(f'[{time.time() - T0:6.1f}s]', *a, flush=True)


def fnum(x):
    try:
        if x is None or x == '': return None
        v = float(x)
        return None if v != v else v
    except (TypeError, ValueError): return None


def rd_csv(p):
    if not p or not os.path.exists(p): return []
    with open(p, encoding='utf-8', newline='') as f: return list(csv.DictReader(f))


def rd_gz_csv(p):
    with gzip.open(p, 'rt', encoding='utf-8', newline='') as f: return list(csv.reader(f))


def r4(x, n=4):
    if x is None: return None
    try:
        x = float(x)
        if x != x or x in (float('inf'), float('-inf')): return None
        return round(x, n)
    except (TypeError, ValueError): return None


# ───────────────────────── 배열 도구(축 1 = 분) ─────────────────────────
def lag(X, k):
    Y = np.full(X.shape, np.nan)
    if 0 < k < X.shape[1]: Y[:, k:] = X[:, :-k]
    elif k == 0: Y[:] = X
    return Y


def wsum(X, w):
    """i 분까지 w 개 합. 창이 다 차지 않은 앞쪽은 빈칸. X 의 빈칸은 0 으로 센다(창의 유효성은 부르는 쪽이 가격 빈칸으로 가림)"""
    Z = np.nan_to_num(X, nan=0.0); cs = np.concatenate([np.zeros((X.shape[0], 1)), np.cumsum(Z, axis=1)], axis=1)
    out = np.full(X.shape, np.nan); out[:, w - 1:] = cs[:, w:] - cs[:, :-w]
    return out


def wext(X, w, hi=True):
    out = np.full(X.shape, np.nan); v = _sw(X, w, axis=1)
    out[:, w - 1:] = (np.nanmax(v, axis=-1) if hi else np.nanmin(v, axis=-1))
    return out


def ffill(X):
    idx = np.where(~np.isnan(X), np.arange(X.shape[1])[None, :], -1); idx = np.maximum.accumulate(idx, axis=1)
    out = np.take_along_axis(X, np.clip(idx, 0, None), axis=1); out[idx < 0] = np.nan
    return out


def prevmed(X, n=20, minn=5):
    """앞선 n 거래일(그날 제외) 같은 분의 가운데값 — 그날에 이미 알 수 있는 '평소'"""
    out = np.full(X.shape, np.nan)
    for k in range(X.shape[0]):
        if k >= minn: out[k] = np.nanmedian(X[max(0, k - n):k], axis=0)
    return out


def since_ext(X, hi=True):
    out = np.full(X.shape, np.nan)
    for k in range(X.shape[0]):
        best = None; bi = 0; row = X[k]
        for i in range(X.shape[1]):
            x = row[i]
            if x != x: continue
            if best is None or (x >= best if hi else x <= best): best = x; bi = i
            out[k, i] = i - bi
    return out


def krx_tick(p):
    """유가증권시장 호가 단위"""
    return 1.0 if p < 2000 else 5.0 if p < 5000 else 10.0 if p < 20000 else 50.0 if p < 50000 else 100.0 if p < 200000 else 500.0 if p < 500000 else 1000.0


def binom_sf(k, n, p):
    """평소 비율 p 로 n 번 가운데 k 번 이상 맞을 확률"""
    if n <= 0: return 1.0
    p = min(max(float(p), 1e-9), 1 - 1e-9)
    if k <= 0: return 1.0
    s = 0.0
    for j in range(int(k), int(n) + 1): s += math.exp(math.lgamma(n + 1) - math.lgamma(j + 1) - math.lgamma(n - j + 1) + j * math.log(p) + (n - j) * math.log(1 - p))
    return min(1.0, s)


# ───────────────────────── 자료 읽기 ─────────────────────────
def load_m1(sd):
    days = {}
    for p in sorted(glob.glob(os.path.join(sd, 'm1', '20*.json.gz'))):
        with gzip.open(p, 'rt', encoding='utf-8') as f: j = json.load(f)
        for d, rows in (j.get('days') or {}).items(): days[d] = rows
    return days


def stack(days_rows, DAYS):
    """{날짜: [[분, 시, 고, 저, 종, 거래량], …]} → 시·고·저·종·거래량 (날 × 380분). 봉이 없는 분: 가격은 빈칸(뒤에서 앞 종가로 메움), 거래량 0"""
    n = len(DAYS); O = np.full((n, N), np.nan); H = O.copy(); L = O.copy(); C = O.copy(); V = np.zeros((n, N)); has = np.zeros(n, bool)
    for k, d in enumerate(DAYS):
        for r in days_rows.get(d) or []:
            i = int(r[0]) - M0
            if 0 <= i < N and r[4]: O[k, i], H[k, i], L[k, i], C[k, i], V[k, i] = r[1], r[2], r[3], r[4], (r[5] or 0); has[k] = True
    Cf = ffill(C)
    for X in (O, H, L): X[np.isnan(X)] = Cf[np.isnan(X)]
    return O, H, L, Cf, V, has


def load_bars_csv(folder, codes=None):
    """reach-bars·vp-data 의 달별 1분봉(date,code,time,o,h,l,c,v) → {코드: {날짜: [[분, 시, 고, 저, 종, 거래량]]}}"""
    out = {}
    for p in sorted(glob.glob(os.path.join(folder, '20*.csv.gz'))):
        rows = rd_gz_csv(p)
        for r in rows[1:]:
            if len(r) < 8 or (codes and r[1] not in codes): continue
            try: m = int(r[2][:2]) * 60 + int(r[2][2:4]); row = [m, float(r[3]), float(r[4]), float(r[5]), float(r[6]), float(r[7] or 0)]
            except ValueError: continue
            out.setdefault(r[1], {}).setdefault(r[0], []).append(row)
    return out


def front_only(by_code):
    """선물: 날짜마다 그날 거래량이 가장 많은 월물 하나(근월물) → ({날짜: 봉}, {날짜: 코드})"""
    per = {}
    for c, days in by_code.items():
        for d, rows in days.items():
            v = sum(r[5] for r in rows)
            if d not in per or v > per[d][0]: per[d] = (v, rows, c)
    return {d: x[1] for d, x in per.items()}, {d: x[2] for d, x in per.items()}


def col(rows, key, f=fnum): return {r['date']: f(r.get(key)) for r in rows if r.get('date')}


# ───────────────────────── 사건 찾기 ─────────────────────────
def episodes(c, sign, th=TH_INTRA / 100.0, win=WIN, reb=REB / 100.0):
    """1분 종가 줄 c 에서 sign(-1 하락·+1 상승) 방향 급변 구간 [(시작, 기준 통과, 끝)] — 겹치지 않게 앞에서부터"""
    n = len(c); out = []; i = 0
    while i < n and c[i] != c[i]: i += 1
    lo = i
    j = lo + 1
    while j < n:
        a = max(lo, j - win); seg = c[a:j]
        s = a + (len(seg) - 1 - int(np.nanargmax(seg[::-1]) if sign < 0 else np.nanargmin(seg[::-1])))      # 창 안 가장 높은(낮은) 종가 가운데 가장 늦은 분
        if sign * (c[j] / c[s] - 1) >= th:
            e = j; k = j + 1
            while k < n:
                if sign * (c[k] - c[e]) > 0: e = k
                elif sign * (c[k] / c[e] - 1) <= -reb or k - e >= win: break
                k += 1
            out.append((s, j, e)); lo = e + 1; j = lo + 1
        else: j += 1
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sd', required=True); ap.add_argument('--vp', default=''); ap.add_argument('--reach', default=''); ap.add_argument('--flow', default='')
    ap.add_argument('--root', default='.'); ap.add_argument('--docs', default=''); ap.add_argument('--null', type=int, default=NULL_B)
    ap.add_argument('--dump', default='', help='점검용: 날짜:분(예 2026-12-23:810)의 분 단위 후보 값을 찍는다 — 웹판 실시간 계산과 맞춰 볼 때')
    A = ap.parse_args()
    rng = np.random.default_rng(20261224)
    notes = []

    # ── 1분봉 ──
    m1 = load_m1(A.sd)
    DAYS = sorted(m1); nd = len(DAYS)
    if nd < 60: print('1분봉이 60일보다 적어 분석하지 않음:', nd); return 0
    SO, SH, SL, SC, SV, _ = stack(m1, DAYS)
    log('삼성전자 1분봉', nd, '일', DAYS[0], '~', DAYS[-1])
    px = rd_csv(os.path.join(A.sd, 'daily', 'price.csv')); ALLD = [r['date'] for r in px]; PX = {r['date']: r for r in px}; AI = {d: i for i, d in enumerate(ALLD)}
    def prevday(d, n=1):
        i = AI.get(d)
        return ALLD[i - n] if i is not None and i - n >= 0 else None
    def nextday(d, n=1):
        i = AI.get(d)
        return ALLD[i + n] if i is not None and i + n < len(ALLD) else None
    DC = np.array([fnum(PX[d]['c']) if d in PX else np.nan for d in DAYS], float); DO = np.array([fnum(PX[d]['o']) if d in PX else np.nan for d in DAYS], float)
    PCL = np.array([fnum(PX[prevday(d)]['c']) if prevday(d) else np.nan for d in DAYS], float)
    DVOL = np.array([fnum(PX[d]['v']) if d in PX else np.nan for d in DAYS], float)
    OPEN = np.where(np.isnan(DO), SO[:, 0], DO)
    disc = np.array([d <= SPLIT for d in DAYS]); val = ~disc
    first = np.array([int(np.argmax(~np.isnan(SC[k]))) if (~np.isnan(SC[k])).any() else N for k in range(nd)])      # 그날 첫 봉(늦게 여는 날은 0 이 아님)

    # ── 선물·ETF·대형주 ──
    FC = EC = None; PC = {}; futb = {}; fcode = {}
    if A.reach and os.path.isdir(os.path.join(A.reach, 'bars', 'fut')):
        futb = load_bars_csv(os.path.join(A.reach, 'bars', 'fut')); fut, fcode = front_only(futb); FC = stack(fut, DAYS)[3]
        etf = load_bars_csv(os.path.join(A.reach, 'bars', 'etf'), {'069500'}).get('069500', {}); EC = stack(etf, DAYS)[3]
        log('코스피200 선물 1분봉', int((~np.isnan(FC[:, 60])).sum()), '일 · KODEX200', int((~np.isnan(EC[:, 60])).sum()), '일')
    else: notes.append('코스피200 선물·KODEX200 1분봉을 읽지 못해 선물 관련 후보는 확인 불가')
    if A.vp and os.path.isdir(os.path.join(A.vp, 'bars', 'stk')):
        pb = load_bars_csv(os.path.join(A.vp, 'bars', 'stk'), {c for c, _ in PEERS})
        for c, _ in PEERS:
            if c in pb: PC[c] = stack(pb[c], DAYS)[3]
        log('대형주 1분봉', len(PC), '종목')
    else: notes.append('대형주 1분봉을 읽지 못해 대형주 관련 후보는 확인 불가')
    NANM = np.full((nd, N), np.nan)
    if FC is None: FC = NANM.copy()
    if EC is None: EC = NANM.copy()
    HC = PC.get('000660', NANM.copy())

    # ── 분 단위 후보(전조) — 모두 '그 분의 종가까지'로 계산 ──
    with np.errstate(all='ignore'):
        lr = np.log(SC); r1 = np.full((nd, N), np.nan); r1[:, 1:] = lr[:, 1:] - lr[:, :-1]
        cumV = np.cumsum(SV, axis=1); TP = (SH + SL + SC) / 3.0; cumPV = np.cumsum(np.nan_to_num(TP) * SV, axis=1); VWAP = np.where(cumV > 0, cumPV / cumV, np.nan)
        runH = np.fmax.accumulate(SC, axis=1); runL = np.fmin.accumulate(SC, axis=1)
        F = {}
        for w in (5, 10, 30, 60): F[f'pre{w}'] = (SC / lag(SC, w) - 1) * 100
        V60 = np.where(np.isnan(lag(SC, 59)), np.nan, wsum(SV, 60)); V10 = np.where(np.isnan(lag(SC, 9)), np.nan, wsum(SV, 10))
        F['volx60'] = V60 / prevmed(V60); F['volx10'] = V10 / prevmed(V10); F['volacc'] = F['volx10'] / F['volx60']
        RV30 = np.sqrt(np.where(np.isnan(lag(SC, 30)), np.nan, wsum(r1 * r1, 30))); F['rvx30'] = RV30 / prevmed(RV30)
        RG30 = np.where(np.isnan(lag(SC, 29)), np.nan, (wext(SH, 30, True) - wext(SL, 30, False)) / SC * 100); F['range30'] = RG30; F['rangex30'] = RG30 / prevmed(RG30)
        F['vwap_dev'] = (SC / VWAP - 1) * 100
        F['pos_day'] = np.where(runH > runL, (SC - runL) / (runH - runL) * 100, np.nan)
        F['dist_hi'] = (SC / runH - 1) * 100; F['dist_lo'] = (SC / runL - 1) * 100
        F['from_open'] = (SC / OPEN[:, None] - 1) * 100; F['from_prev'] = (SC / PCL[:, None] - 1) * 100
        F['mins_hi'] = since_ext(SC, True); F['mins_lo'] = since_ext(SC, False)
        F['at_hi'] = np.where(np.isnan(SC), np.nan, (F['dist_hi'] >= -1e-9) * 1.0); F['at_lo'] = np.where(np.isnan(SC), np.nan, (F['dist_lo'] <= 1e-9) * 1.0)
        F['up30'] = np.where(np.isnan(lag(SC, 30)), np.nan, wsum((r1 > 0) * 1.0, 30) / 30 * 100)
        F['max1m30'] = np.where(np.isnan(lag(SC, 30)), np.nan, wext(np.abs(r1), 30, True) * 100)
        vn1 = prevmed(SV); F['maxv30'] = np.where(np.isnan(lag(SC, 29)), np.nan, wext(np.where(vn1 > 0, SV / vn1, np.nan), 30, True))
        # 매물대(앞선 5거래일 1분봉의 값별 거래량): 지금 값보다 위에 쌓인 비중 · 지금 값 ±0.5% 안 비중
        vp_over = np.full((nd, N), np.nan); vp_near = np.full((nd, N), np.nan); VP5 = None
        for k in range(nd + 1):
            if k < 5: continue
            p_ = np.concatenate([TP[j][~np.isnan(TP[j])] for j in range(k - 5, k)]); v_ = np.concatenate([SV[j][~np.isnan(TP[j])] for j in range(k - 5, k)])
            tk = krx_tick(float(np.median(p_))); p_ = np.round(p_ / tk) * tk          # 값은 호가 단위로 묶는다(웹판 실시간 계산과 같은 매물대)
            o_ = np.argsort(p_, kind='stable'); p_ = p_[o_]; cv = np.cumsum(v_[o_]); tot = cv[-1]
            if k == nd: VP5 = (p_, v_[o_]); break
            if tot <= 0: continue
            c_ = SC[k]; ok = ~np.isnan(c_)
            below = np.where(np.searchsorted(p_, c_[ok], side='right') > 0, cv[np.clip(np.searchsorted(p_, c_[ok], side='right') - 1, 0, None)], 0.0)
            vp_over[k, ok] = (1 - below / tot) * 100
            a_ = np.searchsorted(p_, c_[ok] * 0.995, side='left'); b_ = np.searchsorted(p_, c_[ok] * 1.005, side='right')
            vp_near[k, ok] = (np.where(b_ > 0, cv[np.clip(b_ - 1, 0, None)], 0.0) - np.where(a_ > 0, cv[np.clip(a_ - 1, 0, None)], 0.0)) / tot * 100
        F['vp_over'] = vp_over; F['vp_near'] = vp_near
        # 선물·시장·대형주
        fr1 = np.full((nd, N), np.nan); lf = np.log(FC); fr1[:, 1:] = lf[:, 1:] - lf[:, :-1]
        for w in (5, 30, 60): F[f'fpre{w}'] = (FC / lag(FC, w) - 1) * 100
        F['rel5'] = F['pre5'] - F['fpre5']; F['rel30'] = F['pre30'] - F['fpre30']; F['rel60'] = F['pre60'] - F['fpre60']
        fH = np.fmax.accumulate(FC, axis=1); fL = np.fmin.accumulate(FC, axis=1); F['fpos_day'] = np.where(fH > fL, (FC - fL) / (fH - fL) * 100, np.nan)
        okc = ~np.isnan(lag(SC, 30)) & ~np.isnan(lag(FC, 30))
        sx, sy, sxy, sxx, syy = wsum(r1, 30), wsum(fr1, 30), wsum(r1 * fr1, 30), wsum(r1 * r1, 30), wsum(fr1 * fr1, 30)
        den = np.sqrt((sxx - sx * sx / 30) * (syy - sy * sy / 30)); F['corr30'] = np.where(okc & (den > 0), (sxy - sx * sy / 30) / den, np.nan)
        F['dbasis30'] = (np.log(FC / EC) - lag(np.log(FC / EC), 30)) * 1e4
        F['hpre30'] = (HC / lag(HC, 30) - 1) * 100; F['relh30'] = F['pre30'] - F['hpre30']
        if PC:
            pr = np.stack([(PC[c] / lag(PC[c], 30) - 1) * 100 for c, _ in PEERS if c in PC])
            F['peers_dn30'] = np.where(np.isnan(pr).all(axis=0), np.nan, np.nansum(pr < 0, axis=0) / np.maximum(1, (~np.isnan(pr)).sum(axis=0)) * 100)
            F['relp30'] = F['pre30'] - np.nanmedian(pr, axis=0)
        else: F['peers_dn30'] = NANM.copy(); F['relp30'] = NANM.copy()
    log('분 단위 후보', len(F), '개')
    if A.dump:
        dd_, mm_ = A.dump.split(':'); kk_ = DAYS.index(dd_); ii_ = int(mm_) - M0
        print('DUMP ' + json.dumps({'date': dd_, 'm': int(mm_), 'c': r4(SC[kk_, ii_], 2), **{k_: r4(v_[kk_, ii_], 6) for k_, v_ in F.items()}}, ensure_ascii=False), flush=True)

    # ── 일 단위 배경(개장 전에 이미 아는 값) ──
    def series(path, key, f=fnum):
        return col(rd_csv(path), key, f)
    sdd = lambda n: os.path.join(A.sd, 'daily', n)
    inv = {r['date']: r for r in rd_csv(sdd('inv12.csv'))}; prog = {r['date']: r for r in rd_csv(sdd('prog.csv'))}; sh = {r['date']: r for r in rd_csv(sdd('short.csv'))}
    cr = {r['date']: r for r in rd_csv(sdd('credit.csv'))}; ln = {r['date']: r for r in rd_csv(sdd('loan.csv'))}; fh = {r['date']: r for r in rd_csv(sdd('frgn_hold.csv'))}
    krf = {r['date']: r for r in rd_csv(os.path.join(A.root, 'docs', 'fo', 'data', 'kr_fut.csv'))}
    nh = {r['date']: r for r in rd_csv(os.path.join(A.root, 'fo', 'data', 'night_hourly.csv'))}
    vix = {r['date']: fnum(r.get('vix')) for r in rd_csv(os.path.join(A.root, 'fo', 'data', 'vix.csv'))}
    usp = {}
    for r in rd_csv(os.path.join(A.root, 'fo', 'data', 'px.csv')):
        c = fnum(r.get('close'))
        if c: usp.setdefault(r['sym'], {})[r['date']] = c
    usd = {s: sorted(v) for s, v in usp.items()}
    sfv = {}
    for r in rd_csv(sdd('stkfut.csv')):
        v = fnum(r.get('v'))
        if v: sfv[r['date']] = sfv.get(r['date'], 0) + v
    earn = {r['date'] for r in rd_csv(sdd('dart.csv')) if '잠정' in (r.get('report_nm') or '') and '실적' in (r.get('report_nm') or '') and (r.get('flr_nm') or '') == '삼성전자'}
    if not usp: notes.append('미국 지수·환율 일별 파일(fo/data/px.csv)을 읽지 못해 해외 후보는 확인 불가')
    if not nh: notes.append('야간선물 시각별 파일(fo/data/night_hourly.csv)을 읽지 못해 야간 후보는 확인 불가')
    pre = {}
    if A.reach and os.path.isdir(os.path.join(A.reach, 'bars', 'nxp')): pre = load_bars_csv(os.path.join(A.reach, 'bars', 'nxp'), {CODE}).get(CODE, {})
    else: notes.append('NXT 프리마켓 1분봉을 읽지 못해 개장 전 후보는 확인 불가')
    import bisect
    try:
        sys.path.insert(0, os.path.abspath(A.root)); from usx.sessions import HOLIDAYS as _USH
    except Exception: _USH = set()
    USH = set(_USH) | {'2025-11-27', '2025-12-25'}; USY = {h[:4] for h in USH}
    def us_prev(dstr):
        """dstr 보다 앞선 마지막 미국 거래일(휴장일 목록이 있는 해만 — 없으면 None)"""
        d = date.fromisoformat(dstr) - timedelta(days=1)
        while d.weekday() >= 5 or d.isoformat() in USH: d -= timedelta(days=1)
        return d.isoformat() if str(d.year) in USY else None
    US_MISS = set()
    def us_pair(tab, D, P):
        """(D 개장 전 마지막 미국 종가, P 개장 전 마지막 미국 종가) — 그 날짜의 값이 원자료에 없으면 None(다른 날 값으로 대신하지 않음)"""
        if not tab or not P: return None
        a = us_prev(D); b = us_prev(P)
        if a is None or b is None:                                   # 휴장일 목록이 없는 해: 원자료에 있는 날짜로
            ds = sorted(tab); ia = bisect.bisect_left(ds, D) - 1; ib = bisect.bisect_left(ds, P) - 1
            if ia < 0 or ib < 0: return None
            a, b = ds[ia], ds[ib]
        if a == b: return None                                       # 그 사이에 미국장이 열리지 않음
        for x in (a, b):
            if tab.get(x) is None: US_MISS.add(x)
        return (tab[a], tab[b]) if tab.get(a) is not None and tab.get(b) is not None else None
    def us_ret(sym, D, P):
        """전 거래일 P 장 마감 뒤 ~ D 개장 전 사이 미국 종가 변화(%)"""
        x = us_pair(usp.get(sym), D, P)
        return (x[0] / x[1] - 1) * 100 if x else None
    def dayctx(D, with_today=True):
        """거래일 D 의 개장 전 배경. with_today=False 면 D 는 아직 오지 않은 다음 거래일(전 거래일 = 마지막 일봉 날짜)"""
        o = {}
        if with_today: P = prevday(D); i = AI.get(D)
        else: P = ALLD[-1]; i = len(ALLD)
        if not P or i is None or i < 25: return o
        H_ = ALLD[:i]                                                # D 앞의 거래일들
        c = [fnum(PX[d]['c']) for d in H_[-61:]]; v = [fnum(PX[d]['v']) or 0 for d in H_[-21:]]
        rets = [(c[j] / c[j - 1] - 1) * 100 for j in range(1, len(c)) if c[j] and c[j - 1]]
        o['prev_ret'] = rets[-1]; o['ret3'] = (c[-1] / c[-4] - 1) * 100; o['ret5'] = (c[-1] / c[-6] - 1) * 100; o['ret20'] = (c[-1] / c[-21] - 1) * 100
        o['ma20_gap'] = (c[-1] / (sum(c[-20:]) / 20) - 1) * 100; o['rv20'] = float(np.std(rets[-20:])); o['rv5'] = float(np.std(rets[-5:])); o['rvx5_20'] = o['rv5'] / o['rv20'] if o['rv20'] else None
        up = [max(x, 0) for x in rets[-14:]]; dn = [max(-x, 0) for x in rets[-14:]]; o['rsi14'] = 100 * sum(up) / (sum(up) + sum(dn)) if sum(up) + sum(dn) > 0 else None
        st = 0
        for x in reversed(rets):
            if x > 0 and st >= 0: st += 1
            elif x < 0 and st <= 0: st -= 1
            else: break
        o['streak'] = st
        hi20 = max(fnum(PX[d]['h']) for d in H_[-20:]); lo20 = min(fnum(PX[d]['l']) for d in H_[-20:]); o['dd_hi20'] = (c[-1] / hi20 - 1) * 100; o['up_lo20'] = (c[-1] / lo20 - 1) * 100
        ph, pl, po = fnum(PX[P]['h']), fnum(PX[P]['l']), fnum(PX[P]['o'])
        o['prev_range'] = (ph - pl) / c[-2] * 100 if c[-2] else None; o['prev_pos'] = (c[-1] - pl) / (ph - pl) * 100 if ph > pl else None; o['prev_oc'] = (c[-1] / po - 1) * 100 if po else None
        o['prev_volx'] = v[-1] / (sum(v[-21:-1]) / 20) if sum(v[-21:-1]) > 0 else None
        if P in DI:
            kp = DI[P]
            if not np.isnan(SC[kp, 349]) and not np.isnan(SC[kp, 379]): o['prev_last30'] = (SC[kp, 379] / SC[kp, 349] - 1) * 100
            if DC[kp] == DC[kp] and not np.isnan(SC[kp, 379]): o['prev_auction'] = (DC[kp] / SC[kp, 379] - 1) * 100       # 동시호가에서 움직인 폭(15:19 종가 → 공식 종가)
        # 수급(전 거래일 값) — 순매수 금액 ÷ 거래대금
        def invp(d, keys):
            r = inv.get(d); tv = fnum(r.get('val')) if r else None
            if not r or not tv: return None
            s = [fnum(r.get(k)) for k in keys]
            return None if any(x is None for x in s) else sum(s) * 1e6 / tv * 100
        FR = ('n_frgn_reg', 'n_frgn_nreg'); INS = ('n_scrt', 'n_ivtr', 'n_pe', 'n_bank', 'n_insu', 'n_mrbn', 'n_fund')
        o['frg_pct'] = invp(P, FR); o['ins_pct'] = invp(P, INS); o['ind_pct'] = invp(P, ('n_prsn',)); o['pen_pct'] = invp(P, ('n_fund',)); o['fin_pct'] = invp(P, ('n_scrt',))
        f5 = [invp(d, FR) for d in H_[-5:]]; o['frg_pct5'] = sum(f5) / 5 if all(x is not None for x in f5) else None
        i5 = [invp(d, ('n_prsn',)) for d in H_[-5:]]; o['ind_pct5'] = sum(i5) / 5 if all(x is not None for x in i5) else None
        st = 0
        for d in reversed(H_[-15:]):
            x = invp(d, FR)
            if x is None: break
            if x > 0 and st >= 0: st += 1
            elif x < 0 and st <= 0: st -= 1
            else: break
        o['frg_streak'] = st
        pr_ = prog.get(P); tv = fnum(inv[P].get('val')) if P in inv else None
        o['prog_pct'] = fnum(pr_.get('p_netv')) / tv * 100 if pr_ and tv and fnum(pr_.get('p_netv')) is not None else None
        s_ = sh.get(P); o['short_rt'] = fnum(s_.get('s_rt')) if s_ else None
        srs = [fnum(sh[d].get('s_rt')) for d in H_[-21:-1] if d in sh and fnum(sh[d].get('s_rt')) is not None]
        o['short_x'] = o['short_rt'] / (sum(srs) / len(srs)) if o['short_rt'] is not None and len(srs) >= 10 and sum(srs) > 0 else None
        def chg(tab, key, lagd, span):                                # 발표가 늦는 자료: lagd 거래일 전 값과 그보다 span 거래일 전 값의 변화(%)
            if len(H_) < lagd + span + 1: return None
            a = tab.get(H_[-lagd]); b = tab.get(H_[-lagd - span]); x = fnum(a.get(key)) if a else None; y = fnum(b.get(key)) if b else None
            return (x / y - 1) * 100 if x and y else None
        o['sbal_chg5'] = chg(sh, 'bal_qty', 3, 5); o['credit_chg5'] = chg(cr, 'c_bal', 2, 5); o['loan_chg5'] = chg(ln, 'l_bal', 2, 5)
        a = fh.get(P); b = fh.get(H_[-6]) if len(H_) >= 6 else None
        o['hold_chg5'] = fnum(a.get('hold_rate')) - fnum(b.get('hold_rate')) if a and b and fnum(a.get('hold_rate')) is not None and fnum(b.get('hold_rate')) is not None else None
        k_ = krf.get(P)
        if k_:
            o['futfrg_ct'] = fnum(k_.get('foreign_ct')); o['basis_pct'] = fnum(k_.get('basis_pct')); o['futfrg_c20'] = fnum(k_.get('foreign_ct_c20'))
            b_ = krf.get(H_[-2]) if len(H_) >= 2 else None; oi1 = fnum(k_.get('fut_oi_all')) or fnum(k_.get('fut_oi_front')); oi0 = (fnum(b_.get('fut_oi_all')) or fnum(b_.get('fut_oi_front'))) if b_ else None
            o['futoi_chg'] = (oi1 / oi0 - 1) * 100 if oi1 and oi0 else None
        sv_ = [sfv.get(d) for d in H_[-21:]]
        o['sf_volx'] = sv_[-1] / (sum(x for x in sv_[:-1] if x) / max(1, sum(1 for x in sv_[:-1] if x))) if sv_[-1] and sum(1 for x in sv_[:-1] if x) >= 10 else None
        # 야간·해외·일정
        n_ = nh.get(P)
        if n_:
            o['night_pct'] = fnum(n_.get('last_pct')) if (fnum(n_.get('n_bars')) or 0) >= 300 else None; o['night_h20'] = fnum(n_.get('h20'))
            if o.get('night_pct') is not None and o.get('night_h20') is not None: o['night_late'] = o['night_pct'] - o['night_h20']
        for s in ('sox', 'ndx', 'spx', 'ewy', 'usdkrw'): o[s + '_ret'] = us_ret(s, D, P)
        x = us_pair(vix, D, P)
        if x: o['vix'] = x[0]; o['vix_chg'] = x[0] - x[1]
        pb_ = pre.get(D)
        if pb_ and c[-1]:
            pb_ = sorted(r for r in pb_ if 480 <= r[0] < 530)
            if pb_:
                o['pre_ret'] = (pb_[-1][4] / c[-1] - 1) * 100; e10 = [r for r in pb_ if r[0] <= 490]; o['pre_ret10'] = (e10[-1][4] / c[-1] - 1) * 100 if e10 else None
                o['pre_vol'] = sum(r[5] for r in pb_)
        dt = date.fromisoformat(D); d1 = date(dt.year, dt.month, 1)
        thu = [d1 + timedelta(days=x) for x in range(31) if (d1 + timedelta(days=x)).month == dt.month and (d1 + timedelta(days=x)).weekday() == 3]
        o['opex'] = 1.0 if len(thu) >= 2 and dt == thu[1] else 0.0
        o['opex_wk'] = 1.0 if len(thu) >= 2 and 0 <= (thu[1] - dt).days <= 3 else 0.0
        o['mon'] = 1.0 if dt.weekday() == 0 else 0.0; o['fri'] = 1.0 if dt.weekday() == 4 else 0.0
        o['earn'] = 1.0 if D in earn else 0.0
        o['mend'] = 1.0 if (nextday(D) and nextday(D)[:7] != D[:7]) or (nextday(D, 2) and nextday(D, 2)[:7] != D[:7]) else 0.0
        return {k: v for k, v in o.items() if v is not None and v == v}
    DI = {d: k for k, d in enumerate(DAYS)}
    CTX = [dayctx(d) for d in DAYS]
    # 프리마켓 거래량 배수(앞선 20일 가운데값 대비)
    pv = [c.get('pre_vol') for c in CTX]
    for k in range(nd):
        hist = [x for x in pv[max(0, k - 20):k] if x]
        if pv[k] and len(hist) >= 5: CTX[k]['pre_volx'] = pv[k] / float(np.median(hist))
        CTX[k].pop('pre_vol', None)
    gap = (OPEN / PCL - 1) * 100; ret = (DC / PCL - 1) * 100
    for k in range(nd):
        if gap[k] == gap[k]: CTX[k]['gap'] = float(gap[k])                 # 갭은 하루·장중 사건의 배경으로만(갭 사건 자신에는 쓰지 않음)
    log('일 단위 배경', len({k for c in CTX for k in c}), '개')

    # ── 사건 ──
    EV = {'A': {'dn': [], 'up': []}, 'B': {'dn': [], 'up': []}, 'C': {'dn': [], 'up': []}}
    for k, d in enumerate(DAYS):
        if ret[k] == ret[k]:
            if ret[k] <= -TH_DAY: EV['A']['dn'].append(k)
            if ret[k] >= TH_DAY: EV['A']['up'].append(k)
        if gap[k] == gap[k]:
            if gap[k] <= -TH_GAP: EV['C']['dn'].append(k)
            if gap[k] >= TH_GAP: EV['C']['up'].append(k)
        for sg, nm in ((-1, 'dn'), (1, 'up')):
            for s, j, e in episodes(SC[k], sg): EV['B'][nm].append((k, s, j, e))
    for fam in 'ABC': log('사건', fam, {x: len(EV[fam][x]) for x in ('dn', 'up')}, '발견/검증', {x: (sum(1 for z in EV[fam][x] if disc[z if fam != 'B' else z[0]]), sum(1 for z in EV[fam][x] if val[z if fam != 'B' else z[0]])) for x in ('dn', 'up')})

    # ── 후보 목록(이름·자료군·읽는 법) ──
    G1, G2, G3, G4 = '가격·거래량', '선물·시장·대형주', '수급·공매도·세력', '야간·해외·일정'
    MIN = [  # 열쇠, 이름, 자료군, 단위, 소수, 실시간 계산 가능
        ('pre10', '직전 10분 등락', G1, '%', 2, 1), ('pre30', '직전 30분 등락', G1, '%', 2, 1), ('pre60', '직전 60분 등락', G1, '%', 2, 1),
        ('volx60', '직전 60분 거래량 ÷ 평소 같은 시간대', G1, '배', 2, 1), ('volx10', '직전 10분 거래량 ÷ 평소 같은 시간대', G1, '배', 2, 1), ('volacc', '거래량 가속(10분 배수 ÷ 60분 배수)', G1, '배', 2, 1),
        ('rvx30', '직전 30분 흔들림 ÷ 평소 같은 시간대', G1, '배', 2, 1), ('range30', '직전 30분 고저 폭', G1, '%', 2, 1), ('rangex30', '직전 30분 고저 폭 ÷ 평소', G1, '배', 2, 0),
        ('vwap_dev', '그날 평균단가(VWAP) 대비 위치', G1, '%', 2, 1), ('pos_day', '그날 고저 범위 안 위치(0 저가~100 고가)', G1, '', 0, 1),
        ('dist_hi', '그날 고점 대비', G1, '%', 2, 1), ('dist_lo', '그날 저점 대비', G1, '%', 2, 1), ('from_open', '시가 대비', G1, '%', 2, 1), ('from_prev', '전일 종가 대비', G1, '%', 2, 1),
        ('mins_hi', '그날 고점 뒤 지난 시간', G1, '분', 0, 1), ('mins_lo', '그날 저점 뒤 지난 시간', G1, '분', 0, 1), ('at_hi', '그날 고점을 새로 쓰는 중', G1, '', 0, 1), ('at_lo', '그날 저점을 새로 쓰는 중', G1, '', 0, 1), ('up30', '직전 30분 가운데 오른 분의 비율', G1, '%', 0, 1),
        ('max1m30', '직전 30분 가장 큰 1분 등락', G1, '%', 2, 1), ('maxv30', '직전 30분 가장 큰 1분 거래량 ÷ 평소', G1, '배', 1, 0),
        ('vp_over', '매물대: 지금 값보다 위에 쌓인 거래량 비중(앞선 5일)', G1, '%', 0, 1), ('vp_near', '매물대: 지금 값 ±0.5% 안 거래량 비중(앞선 5일)', G1, '%', 1, 1),
        ('fpre30', '코스피200 선물 직전 30분 등락', G2, '%', 2, 1), ('fpre60', '코스피200 선물 직전 60분 등락', G2, '%', 2, 1), ('fpre5', '코스피200 선물 직전 5분 등락', G2, '%', 2, 1),
        ('rel5', '삼성전자 − 선물, 직전 5분', G2, '%p', 2, 1), ('rel30', '삼성전자 − 선물, 직전 30분', G2, '%p', 2, 1), ('rel60', '삼성전자 − 선물, 직전 60분', G2, '%p', 2, 1),
        ('fpos_day', '선물의 그날 고저 범위 안 위치', G2, '', 0, 1), ('corr30', '삼성전자·선물 1분 등락 상관(직전 30분)', G2, '', 2, 1), ('dbasis30', '선물 − KODEX200 괴리 변화(직전 30분)', G2, 'bp', 1, 0),
        ('hpre30', 'SK하이닉스 직전 30분 등락', G2, '%', 2, 0), ('relh30', '삼성전자 − SK하이닉스, 직전 30분', G2, '%p', 2, 0),
        ('peers_dn30', '대형주 9종목 가운데 직전 30분 내린 비율', G2, '%', 0, 0), ('relp30', '삼성전자 − 대형주 가운데값, 직전 30분', G2, '%p', 2, 0)]
    DAY = [
        ('gap', '그날 시가 갭', G1, '%', 2), ('prev_ret', '전일 등락', G1, '%', 2), ('ret3', '앞선 3일 등락', G1, '%', 1), ('ret5', '앞선 5일 등락', G1, '%', 1), ('ret20', '앞선 20일 등락', G1, '%', 1),
        ('ma20_gap', '20일 평균 대비(이격)', G1, '%', 1), ('rv20', '20일 하루 등락 흔들림', G1, '%', 2), ('rv5', '5일 하루 등락 흔들림', G1, '%', 2), ('rvx5_20', '최근 5일 흔들림 ÷ 20일 흔들림', G1, '배', 2),
        ('rsi14', 'RSI(14일)', G1, '', 0), ('streak', '연속 상승(+)·하락(−) 일수', G1, '일', 0), ('dd_hi20', '20일 고가 대비', G1, '%', 1), ('up_lo20', '20일 저가 대비', G1, '%', 1),
        ('prev_range', '전일 고저 폭', G1, '%', 2), ('prev_pos', '전일 종가의 고저 안 위치', G1, '', 0), ('prev_oc', '전일 시가→종가', G1, '%', 2), ('prev_volx', '전일 거래량 ÷ 20일 평균', G1, '배', 2),
        ('prev_last30', '전일 막판 30분(14:49→15:19) 등락', G1, '%', 2), ('prev_auction', '전일 마감 동시호가 움직임', G1, '%', 2),
        ('frg_pct', '전일 외국인 순매수 ÷ 거래대금', G3, '%', 1), ('frg_pct5', '외국인 순매수 ÷ 거래대금, 5일 평균', G3, '%', 1), ('frg_streak', '외국인 연속 순매수(+)·순매도(−) 일수', G3, '일', 0),
        ('ins_pct', '전일 기관 순매수 ÷ 거래대금', G3, '%', 1), ('ind_pct', '전일 개인 순매수 ÷ 거래대금', G3, '%', 1), ('ind_pct5', '개인 순매수 ÷ 거래대금, 5일 평균', G3, '%', 1),
        ('pen_pct', '전일 연기금 순매수 ÷ 거래대금', G3, '%', 2), ('fin_pct', '전일 금융투자 순매수 ÷ 거래대금', G3, '%', 1), ('prog_pct', '전일 프로그램 순매수 ÷ 거래대금', G3, '%', 1),
        ('short_rt', '전일 공매도 비중', G3, '%', 2), ('short_x', '전일 공매도 비중 ÷ 20일 평균', G3, '배', 2), ('sbal_chg5', '공매도 잔고 5일 변화(3거래일 전 공표분)', G3, '%', 1),
        ('credit_chg5', '신용잔고 5일 변화(2거래일 전 값)', G3, '%', 1), ('loan_chg5', '대차잔고 5일 변화(2거래일 전 값)', G3, '%', 1), ('hold_chg5', '외국인 보유율 5일 변화', G3, '%p', 2),
        ('futfrg_ct', '전일 외국인 코스피200 선물 순매수', G3, '계약', 0), ('futfrg_c20', '외국인 선물 순매수 20일 누적', G3, '계약', 0), ('basis_pct', '전일 선물 베이시스', G3, '%', 2),
        ('futoi_chg', '전일 선물 미결제 변화', G3, '%', 1), ('sf_volx', '전일 삼성전자 주식선물 거래량 ÷ 20일 평균', G3, '배', 2),
        ('night_pct', '야간선물 등락(18시~다음 날 새벽)', G4, '%', 2), ('night_h20', '야간선물 20시까지 등락', G4, '%', 2), ('night_late', '야간선물 20시 이후 등락', G4, '%', 2),
        ('sox_ret', '미국 반도체 지수(SOX) 밤사이 등락', G4, '%', 2), ('ndx_ret', '나스닥100 밤사이 등락', G4, '%', 2), ('spx_ret', 'S&P500 밤사이 등락', G4, '%', 2),
        ('ewy_ret', '미국 상장 한국 ETF(EWY) 밤사이 등락', G4, '%', 2), ('usdkrw_ret', '원/달러 밤사이 변화', G4, '%', 2), ('vix', 'VIX 수준', G4, '', 1), ('vix_chg', 'VIX 밤사이 변화', G4, 'p', 2),
        ('pre_ret', 'NXT 프리마켓 08:49 값(전일 종가 대비)', G4, '%', 2), ('pre_ret10', 'NXT 프리마켓 08:10 값(전일 종가 대비)', G4, '%', 2), ('pre_volx', 'NXT 프리마켓 거래량 ÷ 20일 가운데값', G4, '배', 2),
        ('mon', '월요일', G4, '', 0), ('fri', '금요일', G4, '', 0), ('opex', '옵션 만기일(둘째 목요일)', G4, '', 0), ('opex_wk', '옵션 만기 주(월~목)', G4, '', 0), ('mend', '월말 2거래일', G4, '', 0),
        ('earn', '잠정 실적 공시일', G4, '', 0)]
    BIN = {'mon', 'fri', 'opex', 'opex_wk', 'mend', 'earn', 'at_hi', 'at_lo'}
    DX = {key: np.array([c.get(key, np.nan) for c in CTX], float) for key, *_ in DAY}

    # ── 하루 사건의 '진행'(그날 장중 모습) — 다른 날과 비교 ──
    with np.errstate(all='ignore'):
        def at(i): return np.array([SC[k, i] if first[k] <= i else np.nan for k in range(nd)])
        lowt = np.array([float(np.nanargmin(SC[k])) + M0 if first[k] < N else np.nan for k in range(nd)]); hight = np.array([float(np.nanargmax(SC[k])) + M0 if first[k] < N else np.nan for k in range(nd)])
        dayH = np.nanmax(SH, axis=1); dayL = np.nanmin(SL, axis=1)
        DUR = {
            'first30': (at(29) / OPEN - 1) * 100, 'first60': (at(59) / OPEN - 1) * 100, 'am': (at(150) / OPEN - 1) * 100, 'pm': (at(379) / at(240) - 1) * 100, 'last30': (at(379) / at(349) - 1) * 100,
            'oc': (DC / OPEN - 1) * 100, 'low_t': lowt, 'high_t': hight, 'close_pos': np.where(dayH > dayL, (DC - dayL) / (dayH - dayL) * 100, np.nan),
            'below_vwap': np.nanmean(np.where(np.isnan(SC), np.nan, (SC < VWAP) * 100.0), axis=1), 'range_d': (dayH - dayL) / PCL * 100,
            'volx_d': np.array([DVOL[k] / np.nanmean(DVOL[max(0, k - 20):k]) if k >= 5 else np.nan for k in range(nd)]),
            'vfront': np.nansum(SV[:, :60], axis=1) / np.nansum(SV, axis=1) * 100, 'vlast': np.nansum(SV[:, 320:], axis=1) / np.nansum(SV, axis=1) * 100,
            'auction': (DC / at(379) - 1) * 100,
            'n_dn': np.array([sum(1 for z in EV['B']['dn'] if z[0] == k) for k in range(nd)], float), 'n_up': np.array([sum(1 for z in EV['B']['up'] if z[0] == k) for k in range(nd)], float)}
        def fut_prev(d):                                              # 같은 월물의 전 거래일 마지막 값(월물이 바뀐 첫날은 빈칸)
            rows = futb.get(fcode.get(d), {}).get(prevday(d)) if fcode.get(d) and prevday(d) else None
            return max(rows, key=lambda r: r[0])[4] if rows else np.nan
        fprev = np.array([fut_prev(d) for d in DAYS], float)
        fret = (FC[:, 379] / fprev - 1) * 100; DUR['fut_ret'] = fret; DUR['rel_fut'] = (at(379) / PCL - 1) * 100 - fret
        hprev = np.array([HC[k - 1, 379] if k > 0 else np.nan for k in range(nd)]); DUR['hyn_ret'] = (HC[:, 379] / hprev - 1) * 100; DUR['rel_hyn'] = (at(379) / PCL - 1) * 100 - DUR['hyn_ret']
        if PC:
            pdn = np.stack([np.concatenate([[np.nan], (PC[c][1:, 379] / PC[c][:-1, 379] - 1) * 100]) for c, _ in PEERS if c in PC]); DUR['peers_dn'] = np.nansum(pdn < 0, axis=0) / np.maximum(1, (~np.isnan(pdn)).sum(axis=0)) * 100
        # 갭 사건의 진행: 갭을 메웠는가(그날 장중에 전일 종가를 건드림) · 시가가 그날 저가(고가)였는가
        DUR['fill'] = np.where(gap < 0, (dayH >= PCL) * 1.0, np.where(gap > 0, (dayL <= PCL) * 1.0, np.nan))
        DUR['fill_half'] = np.where(gap < 0, (dayH >= OPEN + (PCL - OPEN) * 0.5) * 1.0, np.where(gap > 0, (dayL <= OPEN - (OPEN - PCL) * 0.5) * 1.0, np.nan))
        DUR['open_low'] = (OPEN <= dayL * 1.003) * 1.0; DUR['open_high'] = (OPEN >= dayH * 0.997) * 1.0
        DUR['first5'] = (at(4) / OPEN - 1) * 100; DUR['first10'] = (at(9) / OPEN - 1) * 100
        # 이후(다음 날들)
        def fwd(n): return np.array([(fnum(PX[nextday(d, n)]['c']) / DC[k] - 1) * 100 if nextday(d, n) and DC[k] == DC[k] else np.nan for k, d in enumerate(DAYS)])
        AFT = {'n_gap': np.array([(fnum(PX[nextday(d)]['o']) / DC[k] - 1) * 100 if nextday(d) and DC[k] == DC[k] else np.nan for k, d in enumerate(DAYS)]), 'n1': fwd(1), 'n3': fwd(3), 'n5': fwd(5), 'oc': (DC / OPEN - 1) * 100}
    DURN = [('first5', '개장 뒤 5분 등락(시가 대비)', G1, '%', 2), ('first10', '개장 뒤 10분 등락(시가 대비)', G1, '%', 2), ('first30', '개장 뒤 30분 등락(시가 대비)', G1, '%', 2), ('first60', '개장 뒤 60분 등락(시가 대비)', G1, '%', 2),
            ('am', '오전(시가→11:30) 등락', G1, '%', 2), ('pm', '오후(13:00→15:19) 등락', G1, '%', 2), ('last30', '막판 30분 등락', G1, '%', 2), ('auction', '마감 동시호가 움직임', G1, '%', 2), ('oc', '시가→종가', G1, '%', 2),
            ('low_t', '그날 저가 시각(자정부터 분)', G1, '분', 0), ('high_t', '그날 고가 시각(자정부터 분)', G1, '분', 0), ('close_pos', '종가의 고저 안 위치', G1, '', 0), ('below_vwap', '평균단가 아래에 있던 시간 비율', G1, '%', 0),
            ('range_d', '그날 고저 폭', G1, '%', 2), ('volx_d', '그날 거래량 ÷ 20일 평균', G1, '배', 2), ('vfront', '첫 1시간 거래량 비중', G1, '%', 0), ('vlast', '마지막 1시간 거래량 비중', G1, '%', 0),
            ('n_dn', '그날 장중 급락 구간 수', G1, '건', 0), ('n_up', '그날 장중 급등 구간 수', G1, '건', 0),
            ('fut_ret', '코스피200 선물 그날 등락(15:19까지)', G2, '%', 2), ('rel_fut', '삼성전자 − 선물(그날)', G2, '%p', 2), ('hyn_ret', 'SK하이닉스 그날 등락', G2, '%', 2), ('rel_hyn', '삼성전자 − SK하이닉스(그날)', G2, '%p', 2),
            ('peers_dn', '대형주 9종목 가운데 내린 비율', G2, '%', 0), ('fill', '갭을 다 메움(장중 전일 종가 닿음)', G1, '', 0), ('fill_half', '갭을 절반 넘게 메움', G1, '', 0), ('open_low', '시가가 그날 저가(0.3% 안)', G1, '', 0), ('open_high', '시가가 그날 고가(0.3% 안)', G1, '', 0)]
    BIN |= {'fill', 'fill_half', 'open_low', 'open_high'}

    # ── 장중 평소 시점(5분 눈금) ──
    gk, gi = [], []
    for k in range(nd):
        for i in range(GRID, N - 5, GRID):
            if first[k] <= i - 5: gk.append(k); gi.append(i)
    gk = np.array(gk); gi = np.array(gi)
    def inside(nm):
        m = np.zeros((nd, N), bool)
        for k, s, j, e in EV['B'][nm]: m[k, max(0, s - 10):e + 1] = True
        return m
    INS_ = {nm: inside(nm) for nm in ('dn', 'up')}
    with np.errstate(all='ignore'):
        okf = ~np.isnan(lag(SC, FRESH)); FRX = {'dn': okf & (SC >= wext(SC, FRESH + 1, True) - 1e-9), 'up': okf & (SC <= wext(SC, FRESH + 1, False) + 1e-9)}
    for nm in ('dn', 'up'): FRX[nm][:, N - 5:] = False
    FRSH = {}
    for nm in ('dn', 'up'):
        z = [(k, s) for k, s, j, e in EV['B'][nm] if s >= FRESH]; FRSH[nm] = [int(sum(1 for k, s in z if FRX[nm][k, s])), len(z), len(EV['B'][nm]), int(FRX[nm].sum())]
    notes.append(f"장중 사건 전조의 비교 대상(직전 {FRESH}분 최고가·최저가를 막 찍은 분): 급락 시작 {FRSH['dn'][1]}건 가운데 {FRSH['dn'][0]}건, 급등 시작 {FRSH['up'][1]}건 가운데 {FRSH['up'][0]}건이 그 조건에 든다(09:15 전에 시작한 것은 창이 모자라 빼고 셈). 비교 대상 분은 급락 쪽 {FRSH['dn'][3]:,}개 · 급등 쪽 {FRSH['up'][3]:,}개")
    TB = lambda i: np.minimum(np.asarray(i) // 30, 12)                # 30분 시간대 칸
    # 앞으로 30분 안에 ±3% 가 나오는가(실시간 '닮은 정도'의 맞음·틀림 표지)
    with np.errstate(all='ignore'):
        fmin = np.full((nd, N), np.nan); fmax = np.full((nd, N), np.nan)
        v = _sw(np.concatenate([SC, np.full((nd, WIN), np.nan)], axis=1)[:, 1:], WIN, axis=1)
        fmin[:, :] = np.nanmin(v, axis=-1)[:, :N]; fmax[:, :] = np.nanmax(v, axis=-1)[:, :N]
        Y = {'dn': (fmin / SC - 1) * 100 <= -TH_INTRA, 'up': (fmax / SC - 1) * 100 >= TH_INTRA}

    # ── 검정 한 벌 ──
    def conds(xb):
        q = np.nanquantile(xb, [0.2, 1 / 3, 2 / 3, 0.8]) if np.isfinite(xb).sum() >= 20 else None
        return [] if q is None else [('le', q[0]), ('le', q[1]), ('ge', q[2]), ('ge', q[3])]
    def hit(x, op, thr): return (x <= thr) if op == 'le' else (x >= thr)
    def rate(xe, be, xb, bb, op, thr, ge=None):
        """사건 맞은 수·수, 평소 비율(시간대 칸 be·bb 가 있으면 사건의 시간대 비중으로 맞춤). ge(사건의 날 번호)가 있으면 날마다 같은 무게 — 맞은 수 = 날별 맞은 비율의 합, 수 = 날 수"""
        ok = np.isfinite(xe); n = int(ok.sum())
        if n == 0: return 0, 0, None
        h_ = hit(xe[ok], op, thr)
        if ge is None: k = int(h_.sum())
        else:
            g_ = ge[ok]; ug = np.unique(g_); k = float(sum(h_[g_ == u].mean() for u in ug)); n = len(ug)
        okb = np.isfinite(xb)
        if okb.sum() < 10: return k, n, None
        hb = hit(xb[okb], op, thr)
        if be is None: return k, n, float(hb.mean())
        tb = bb[okb]; p = 0.0; w = 0.0; allr = float(hb.mean())
        for t in np.unique(be[ok]):
            wt = float((be[ok] == t).mean()); mb = tb == t
            p += wt * (float(hb[mb].mean()) if mb.sum() >= 5 else allr); w += wt
        return k, n, (p / w if w else allr)
    def test(xe, de, xb, db, be=None, bb=None, binary=False, ge=None):
        """xe 사건 값 · de 사건이 발견 구간인가 · xb 평소 값 · db 평소가 발견 구간인가 → 결과 dict (없으면 None)"""
        cs = [('ge', 0.5)] if binary else conds(xb[db])
        best = None; G = (lambda m: None if ge is None else ge[m])
        for op, thr in cs:
            k, n, p0 = rate(xe[de], None if be is None else be[de], xb[db], None if bb is None else bb[db], op, thr, G(de))
            if not n or p0 is None or p0 <= 0: continue
            if k < 4: continue
            pv_ = binom_sf(math.floor(k + 1e-9), n, p0); lift = (k / n) / p0
            if best is None or pv_ < best['p'][0] - 1e-15 or (abs(pv_ - best['p'][0]) < 1e-15 and lift > best['lift'][0]): best = {'op': op, 'thr': float(thr), 'k': [k], 'n': [n], 'base': [p0], 'p': [pv_], 'lift': [lift]}
        if best is None: return None
        k, n, p0 = rate(xe[~de], None if be is None else be[~de], xb[~db], None if bb is None else bb[~db], best['op'], best['thr'], G(~de))
        best['k'].append(k); best['n'].append(n); best['base'].append(p0); ok = bool(n and p0)
        best['p'].append(binom_sf(math.floor(k + 1e-9), n, p0) if ok else None); best['lift'].append((k / n) / p0 if ok else None)
        k, n, p0 = rate(xe, be, xb, bb, best['op'], best['thr'], ge); best['k'].append(k); best['n'].append(n); best['base'].append(p0); best['lift'].append((k / n) / p0 if n and p0 else None)
        g = 'none'
        if best['lift'][0] >= L_DISC and best['p'][0] <= P_DISC and best['n'][0] >= MIN_DISC:
            g = 'watch'
            if best['n'][1] >= MIN_VAL and best['lift'][1] is not None and best['lift'][1] >= L_VAL and best['p'][1] is not None and best['p'][1] <= P_VAL: g = 'pass'
        best['grade'] = g
        return best
    def auc(a, b):
        a = a[np.isfinite(a)]; b = b[np.isfinite(b)]
        if len(a) < 3 or len(b) < 3: return None
        r = np.argsort(np.argsort(np.concatenate([a, b]), kind='stable'), kind='stable') + 1.0
        return float((r[:len(a)].sum() - len(a) * (len(a) + 1) / 2) / (len(a) * len(b)))

    FE = []                                                           # 후보별 결과 줄
    def add(fam, nm, phase, key, name, grp, unit, dec, xe, de, xb, db, be=None, bb=None, xo=None, live=0, unitlab='사건', ge=None):
        t = test(xe, de, xb, db, be, bb, binary=key in BIN, ge=ge)
        if t is None: return None
        fin = np.isfinite(xe); hh = hit(xe[fin], t['op'], t['thr'])
        row = {'fam': fam, 'dir': nm, 'phase': phase, 'key': key, 'name': name, 'grp': grp, 'unit': unit, 'dec': dec, 'op': t['op'], 'thr': r4(t['thr'], 4), 'bin': int(key in BIN),
               'ev': [int(hh.sum()), int(fin.sum())],
               'k': [r4(x, 1) for x in t['k']], 'n': t['n'], 'hit': [r4(t['k'][j] / t['n'][j], 3) if t['n'][j] else None for j in range(3)], 'base': [r4(x, 3) for x in t['base']], 'lift': [r4(x, 2) for x in t['lift']],
               'p': [float('%.2g' % x) if x is not None else None for x in t['p']], 'grade': t['grade'], 'med': [r4(np.nanmedian(xe), 3) if np.isfinite(xe).any() else None, r4(np.nanmedian(xb), 3) if np.isfinite(xb).any() else None],
               'auc': r4(auc(xe, xb), 3), 'live': live, 'u': unitlab}
        if xo is not None and np.isfinite(xo).sum() >= 5:               # 반대 방향 사건에서 같은 조건이 맞는 비율 — '둘 다'인지 '이쪽만'인지
            ko = int(hit(xo[np.isfinite(xo)], t['op'], t['thr']).sum()); no = int(np.isfinite(xo).sum()); row['oth'] = [ko, no, r4(ko / no, 3), r4((ko / no) / t['base'][2], 2) if t['base'][2] else None]
            row['both'] = int(bool(t['base'][2]) and (ko / no) / t['base'][2] >= L_WATCH and binom_sf(ko, no, t['base'][2]) <= P_WATCH)
        FE.append(row); return row

    def run_all(EVx, tag=True):
        """EVx 로 모든 후보를 검정해 FE 에 쌓는다(무작위 표지 되풀이에서도 같은 함수를 쓴다)"""
        # B 장중: 전조(분 단위) — 사건 시작 분 vs 5분 눈금 평소
        for nm, ot in (('dn', 'up'), ('up', 'dn')):
            ev = EVx['B'][nm]
            if len(ev) < 6: continue
            ek = np.array([z[0] for z in ev]); es = np.array([z[1] for z in ev])
            bk, bi = np.where(FRX[nm] & ~INS_[nm]) if tag else np.where(FRX[nm])                      # 비교 대상 = 막 찍은 꼭대기(바닥) 가운데 사건이 아닌 것
            ok_ = np.array([z[0] for z in EVx['B'][ot]], int); os_ = np.array([z[1] for z in EVx['B'][ot]], int)
            for key, name, grp, unit, dec, lv in MIN:
                X = F[key]
                add('B', nm, 'pre', key, name, grp, unit, dec, X[ek, es], disc[ek], X[bk, bi], disc[bk], TB(es), TB(bi), X[ok_, os_] if len(ok_) else None, lv, ge=ek)
            # B 장중: 그날의 배경 — 사건이 있던 날 vs 없던 날(날 단위)
            ed = np.zeros(nd, bool); ed[np.unique(ek)] = True; od = np.zeros(nd, bool)
            if len(ok_): od[np.unique(ok_)] = True
            for key, name, grp, unit, dec in DAY:
                x = DX[key]
                add('B', nm, 'ctx', key, name, grp, unit, dec, x[ed], disc[ed], x[~ed], disc[~ed], xo=x[od & ~ed], unitlab='날')
        # A 하루·C 갭: 전조(일 단위 배경) · 진행(그날 장중 모습) — 사건 날 vs 다른 날
        for fam in ('A', 'C'):
            for nm, ot in (('dn', 'up'), ('up', 'dn')):
                ed = np.zeros(nd, bool); ed[np.array(EVx[fam][nm], int)] = True; od = np.zeros(nd, bool); od[np.array(EVx[fam][ot], int)] = True
                if ed.sum() < 6: continue
                for key, name, grp, unit, dec in DAY:
                    if key == 'gap' and fam == 'C': continue
                    if fam == 'C' and key in ('pre_ret', 'pre_ret10'): pass
                    x = DX[key]; add(fam, nm, 'pre', key, name, grp, unit, dec, x[ed], disc[ed], x[~ed], disc[~ed], xo=x[od], unitlab='날')
                for key, name, grp, unit, dec in DURN:
                    if fam == 'A' and key in ('fill', 'fill_half'): continue
                    if fam == 'C' and key in ('n_dn', 'n_up'): pass
                    x = DUR.get(key)
                    if x is None: continue
                    add(fam, nm, 'dur', key, name, grp, unit, dec, x[ed], disc[ed], x[~ed], disc[~ed], xo=x[od], unitlab='날')
    run_all(EV)
    log('검정', len(FE), '줄 · 통과', sum(1 for r in FE if r['grade'] == 'pass'), '· 관찰', sum(1 for r in FE if r['grade'] == 'watch'))

    # ── 우연만으로 통과하는 개수(사건 표지를 무작위 시점으로 바꿔 같은 절차) ──
    real = list(FE); nullc = {}
    if A.null > 0:
        cnt = []
        for b in range(A.null):
            FE.clear(); EVr = {'A': {}, 'B': {}, 'C': {}}
            for fam in ('A', 'C'):
                for nm in ('dn', 'up'):
                    e = np.array(EV[fam][nm], int); pick = []
                    for part in (disc, val):
                        n_ = int(part[e].sum()); pool = np.where(part)[0]
                        if n_: pick += list(rng.choice(pool, size=min(n_, len(pool)), replace=False))
                    EVr[fam][nm] = sorted(int(x) for x in pick)
            for nm in ('dn', 'up'):
                pick = []; fk, fi = np.where(FRX[nm]); tbf = TB(fi)
                for part in (disc, val):
                    # 날 수와 날마다의 구간 수를 그대로 두고 날과 분만 바꾼다(같은 시간대 칸의 꼭대기·바닥 가운데서)
                    evp = [z for z in EV['B'][nm] if part[z[0]]]; days_ = sorted({z[0] for z in evp}); pool_d = np.where(part)[0]
                    if not days_: continue
                    newd = rng.choice(pool_d, size=min(len(days_), len(pool_d)), replace=False)
                    for od_, nd_ in zip(days_, newd):
                        for z in evp:
                            if z[0] != od_: continue
                            pool = np.where((fk == nd_) & (tbf == TB(z[1])))[0]
                            if not len(pool): pool = np.where(fk == nd_)[0]
                            if len(pool): x = int(rng.choice(pool)); pick.append((int(fk[x]), int(fi[x]), int(fi[x]), int(fi[x])))
                EVr['B'][nm] = pick
            run_all(EVr, tag=False)
            c = {}
            for r in FE:
                kk = (r['fam'], r['phase'])
                if r['grade'] == 'pass': c[kk] = c.get(kk, 0) + 1
                c[(r['fam'], r['phase'], 'w')] = c.get((r['fam'], r['phase'], 'w'), 0) + (r['grade'] == 'watch')
            cnt.append(c)
        keys = {k for c in cnt for k in c}
        nullc = {'|'.join(k): r4(sum(c.get(k, 0) for c in cnt) / len(cnt), 2) for k in keys}
        FE.clear(); FE.extend(real)
        log('무작위 표지', A.null, '번 — 우연 통과 평균(갈래·구간별)', {k: v for k, v in sorted(nullc.items()) if not k.endswith('|w')})

    # ── B 장중: 진행(구간 자체의 모습) · 이후(기준 통과 분부터) — 설명값 ──
    def bdesc(nm, sg):
        rows = []
        for k, s, j, e in EV['B'][nm]:
            c = SC[k]; dep = (c[e] / c[s] - 1) * 100; o = {'d': DAYS[k], 's': int(s + M0), 'j': int(j + M0), 'e': int(e + M0), 'dep': r4(dep, 2), 'dur': int(e - s), 'trig': int(j - s), 'disc': int(disc[k])}
            vn = np.nansum(vn1[k, s + 1:e + 1]); o['volx'] = r4(np.nansum(SV[k, s + 1:e + 1]) / vn, 2) if vn > 0 else None
            fm = (FC[k, e] / FC[k, s] - 1) * 100 if not np.isnan(FC[k, e]) and not np.isnan(FC[k, s]) else None; o['fut'] = r4(fm, 2); o['fshare'] = r4(fm / dep * 100, 0) if fm is not None and dep else None
            hm = (HC[k, e] / HC[k, s] - 1) * 100 if not np.isnan(HC[k, e]) and not np.isnan(HC[k, s]) else None; o['hyn'] = r4(hm, 2)
            pm = [(PC[c_][k, e] / PC[c_][k, s] - 1) * 100 for c_, _ in PEERS if c_ in PC and not np.isnan(PC[c_][k, e]) and not np.isnan(PC[c_][k, s])]
            o['peers'] = r4(sum(1 for x in pm if sg * x > 0) / len(pm) * 100, 0) if pm else None
            o['newext'] = int((c[e] <= np.nanmin(c[:s + 1])) if sg < 0 else (c[e] >= np.nanmax(c[:s + 1])))           # 그날 저가(고가)를 새로 씀
            o['fromext'] = int(abs(F['dist_hi' if sg < 0 else 'dist_lo'][k, s]) <= 0.5)                               # 그날 고점(저점) 0.5% 안에서 시작
            o['xvwap'] = int((c[s] >= VWAP[k, s] and c[e] < VWAP[k, e]) if sg < 0 else (c[s] <= VWAP[k, s] and c[e] > VWAP[k, e]))
            for key in ('pre30', 'pre60', 'volx60', 'rvx30', 'vwap_dev', 'pos_day', 'from_prev', 'rel30', 'vp_over'): o[key] = r4(F[key][k, s], 2)
            o['gap'] = r4(gap[k], 2); o['day'] = r4(ret[k], 2)
            for h in (5, 10, 30, 60):                                  # 기준 통과 분(j)부터 — 끝(바닥)은 지나고 나서야 알 수 있으므로 기준으로 쓰지 않는다
                o[f'a{h}'] = r4((c[j + h] / c[j] - 1) * 100, 2) if j + h < N and not np.isnan(c[j + h]) else None
            o['aclose'] = r4((c[379] / c[j] - 1) * 100, 2) if not np.isnan(c[379]) else None
            o['more'] = r4((c[e] / c[j] - 1) * 100, 2); o['t2e'] = int(e - j)
            rows.append(o)
        return rows
    BD = {'dn': bdesc('dn', -1), 'up': bdesc('up', 1)}
    def share(rows, f):
        v = [f(r) for r in rows]; v = [x for x in v if x is not None]
        return [int(sum(v)), len(v), r4(sum(v) / len(v), 3)] if v else [0, 0, None]
    def med(rows, key):
        v = [r[key] for r in rows if r.get(key) is not None]
        return [r4(float(np.median(v)), 2), r4(float(np.percentile(v, 25)), 2), r4(float(np.percentile(v, 75)), 2), len(v)] if v else [None, None, None, 0]
    DESC = {}
    for nm, sg in (('dn', -1), ('up', 1)):
        R_ = BD[nm]; parts = {'all': R_, 'disc': [r for r in R_ if r['disc']], 'val': [r for r in R_ if not r['disc']]}
        items = [('dur', '시작→끝 걸린 시간(분)', 'med'), ('trig', '시작→기준(±3%) 통과까지(분)', 'med'), ('dep', '시작→끝 등락(%)', 'med'), ('volx', '구간 거래량 ÷ 평소 같은 시간대(배)', 'med'),
                 ('fut', '같은 구간 코스피200 선물 등락(%)', 'med'), ('fshare', '선물 등락 ÷ 삼성전자 등락(%)', 'med'), ('hyn', '같은 구간 SK하이닉스 등락(%)', 'med'), ('peers', '같은 방향으로 움직인 대형주 비율(%)', 'med'),
                 ('more', '기준 통과 뒤 끝까지 더 간 폭(%)', 'med'), ('t2e', '기준 통과→끝(분)', 'med'),
                 (lambda r: None if r['fut'] is None else int(sg * r['fut'] >= 1.0), '선물도 같은 방향으로 1% 이상', 'share'), (lambda r: None if r['fshare'] is None else int(r['fshare'] < 25), '선물은 거의 안 움직임(삼성전자 폭의 1/4 미만)', 'share'),
                 (lambda r: None if r['hyn'] is None else int(sg * r['hyn'] >= 1.5), 'SK하이닉스도 같은 방향 1.5% 이상', 'share'), (lambda r: None if r['peers'] is None else int(r['peers'] >= 67), '대형주 2/3 이상이 같은 방향', 'share'),
                 (lambda r: r['newext'], '그날 저가를 새로 씀' if sg < 0 else '그날 고가를 새로 씀', 'share'), (lambda r: r['fromext'], '그날 고점 0.5% 안에서 시작' if sg < 0 else '그날 저점 0.5% 안에서 시작', 'share'),
                 (lambda r: r['xvwap'], '평균단가를 위→아래로 뚫음' if sg < 0 else '평균단가를 아래→위로 뚫음', 'share'), (lambda r: int(r['s'] < 570), '시작 시각 09:00~09:30', 'share'), (lambda r: int(570 <= r['s'] < 600), '시작 시각 09:30~10:00', 'share'), (lambda r: int(600 <= r['s'] < 660), '시작 시각 10~11시', 'share'),
                 (lambda r: int(660 <= r['s'] < 780), '시작 시각 11~13시', 'share'), (lambda r: int(780 <= r['s'] < 840), '시작 시각 13~14시', 'share'), (lambda r: int(r['s'] >= 840), '시작 시각 14:00 뒤', 'share'),
                 (lambda r: int(r['trig'] <= 10), '10분 안에 기준 통과', 'share'), (lambda r: None if r['gap'] is None else int(sg * r['gap'] >= 1.0), '그날 갭도 같은 방향 1% 이상', 'share'),
                 (lambda r: None if r['gap'] is None else int(sg * r['gap'] <= -1.0), '그날 갭은 반대 방향 1% 이상', 'share')]
        out = []
        for key, name, kind in items:
            if kind == 'med': out.append({'name': name, 'kind': 'med', 'all': med(parts['all'], key), 'disc': med(parts['disc'], key), 'val': med(parts['val'], key)})
            else: out.append({'name': name, 'kind': 'share', 'all': share(parts['all'], key), 'disc': share(parts['disc'], key), 'val': share(parts['val'], key)})
        DESC[nm] = out
    # 이후: 기준 통과 분부터의 등락 — 같은 시간대 평소(눈금)와 비교
    AFTB = {}
    with np.errstate(all='ignore'):
        for nm, sg in (('dn', -1), ('up', 1)):
            rows = []; ev = EV['B'][nm]; ek = np.array([z[0] for z in ev], int); ej = np.array([z[2] for z in ev], int)
            for h, lab in ((5, '5분 뒤'), (10, '10분 뒤'), (30, '30분 뒤'), (60, '60분 뒤'), (None, '그날 15:19까지')):
                def fw(K, I):
                    out = np.full(len(K), np.nan)
                    if h is None: out = (SC[K, 379] / SC[K, I] - 1) * 100; out[I >= 375] = np.nan
                    else:
                        ok = I + h < N; out[ok] = (SC[K[ok], I[ok] + h] / SC[K[ok], I[ok]] - 1) * 100
                    return out
                x = fw(ek, ej); b = fw(gk, gi); tbb = TB(gi); r = {'h': lab}
                for part, m in (('all', np.ones(len(ek), bool)), ('disc', disc[ek]), ('val', val[ek])):
                    xx = x[m]; xx = xx[np.isfinite(xx)]
                    mb = (np.ones(len(gk), bool) if part == 'all' else disc[gk] if part == 'disc' else val[gk]) & np.isfinite(b)
                    # 평소: 사건의 시간대 비중으로 맞춘 '오른 비율'과 가운데값(시간대별 가운데값의 가중 평균)
                    tbe = TB(ej[m][np.isfinite(x[m])]); pu = 0.0; pm_ = 0.0; w = 0.0
                    for t in np.unique(tbe):
                        mm = mb & (tbb == t)
                        if mm.sum() < 5: continue
                        wt = float((tbe == t).mean()); pu += wt * float((b[mm] > 0).mean()); pm_ += wt * float(np.median(b[mm])); w += wt
                    r[part] = {'n': int(len(xx)), 'med': r4(np.median(xx), 2) if len(xx) else None, 'q1': r4(np.percentile(xx, 25), 2) if len(xx) else None, 'q3': r4(np.percentile(xx, 75), 2) if len(xx) else None,
                               'up': r4(float((xx > 0).mean()), 3) if len(xx) else None, 'cont': r4(float((sg * xx > 0).mean()), 3) if len(xx) else None,
                               'bup': r4(pu / w, 3) if w else None, 'bmed': r4(pm_ / w, 3) if w else None}
                rows.append(r)
            AFTB[nm] = rows
        # 긴 기간 대조: 1분봉이 없는 2000-01-04 ~ (1분봉 시작 전날)의 일봉만으로 같은 사건 정의 — '이후'가 요즘 장세에만 묶인 것인지 보려고(가격제한폭 15% 시절 포함)
        LONG = {}; LFROM = '2000-01-04'
        try:
            li = [i_ for i_, d in enumerate(ALLD) if LFROM <= d < DAYS[0]]; cA = np.array([fnum(PX[d]['c']) or np.nan for d in ALLD], float); oA = np.array([fnum(PX[d]['o']) or np.nan for d in ALLD], float)
            li = np.array([i_ for i_ in li if i_ >= 1 and i_ + 5 < AI[DAYS[0]]], int)
            rL = (cA[li] / cA[li - 1] - 1) * 100; gL = (oA[li] / cA[li - 1] - 1) * 100
            fL = {'oc': (cA[li] / oA[li] - 1) * 100, 'n_gap': (oA[li + 1] / cA[li] - 1) * 100, 'n1': (cA[li + 1] / cA[li] - 1) * 100, 'n3': (cA[li + 3] / cA[li] - 1) * 100, 'n5': (cA[li + 5] / cA[li] - 1) * 100}
            for fam, x_, th_ in (('A', rL, TH_DAY), ('C', gL, TH_GAP)):
                for nm, sg in (('dn', -1), ('up', 1)):
                    ev_ = sg * x_ >= th_
                    for key, y_ in fL.items():
                        xx = y_[ev_]; xx = xx[np.isfinite(xx)]; bb = y_[~ev_]; bb = bb[np.isfinite(bb)]
                        if len(xx) >= 5: LONG[(fam, nm, key)] = {'n': int(len(xx)), 'med': r4(np.median(xx), 2), 'up': r4(float((xx > 0).mean()), 3), 'cont': r4(float((sg * xx > 0).mean()), 3), 'bup': r4(float((bb > 0).mean()), 3), 'bmed': r4(np.median(bb), 3)}
            LONG_RANGE = [ALLD[int(li[0])], ALLD[int(li[-1])]] if len(li) else None
        except Exception as e: LONG_RANGE = None; notes.append(f'긴 기간 대조를 만들지 못함({type(e).__name__})')
        # 하루·갭 사건의 이후(다음 날들)
        AFTD = {}
        for fam in ('A', 'C'):
            AFTD[fam] = {}
            for nm, sg in (('dn', -1), ('up', 1)):
                ed = np.zeros(nd, bool); ed[np.array(EV[fam][nm], int)] = True; rows = []
                labs = [('oc', '그날 시가→종가')] if fam == 'C' else []
                for key, lab in labs + [('n_gap', '다음 날 시가(갭)'), ('n1', '다음 날 종가'), ('n3', '3거래일 뒤 종가'), ('n5', '5거래일 뒤 종가')]:
                    x = AFT[key]; r = {'h': lab}
                    for part, m in (('all', np.ones(nd, bool)), ('disc', disc), ('val', val)):
                        xx = x[ed & m]; xx = xx[np.isfinite(xx)]; bb = x[~ed & m]; bb = bb[np.isfinite(bb)]
                        r[part] = {'n': int(len(xx)), 'med': r4(np.median(xx), 2) if len(xx) else None, 'q1': r4(np.percentile(xx, 25), 2) if len(xx) else None, 'q3': r4(np.percentile(xx, 75), 2) if len(xx) else None,
                                   'up': r4(float((xx > 0).mean()), 3) if len(xx) else None, 'cont': r4(float((sg * xx > 0).mean()), 3) if len(xx) else None,
                                   'bup': r4(float((bb > 0).mean()), 3) if len(bb) else None, 'bmed': r4(np.median(bb), 3) if len(bb) else None}
                    L_ = LONG.get((fam, nm, key))
                    if L_: r['long'] = L_
                    rows.append(r)
                AFTD[fam][nm] = rows

    # ── 평균 경로(사건을 한 점에 맞춰 겹친 가운데값·25~75% 띠) ──
    def band(M):
        if M.shape[0] == 0: return {'med': [], 'q1': [], 'q3': [], 'n': []}
        with np.errstate(all='ignore'):
            n = np.isfinite(M).sum(axis=0); ok = n >= max(5, int(0.3 * M.shape[0]))
            f = lambda q: [r4(x, 3) if o else None for x, o in zip(np.nanpercentile(M, q, axis=0), ok)]
            return {'med': f(50), 'q1': f(25), 'q3': f(75), 'n': [int(x) for x in n]}
    PATH = {'B': {}, 'A': {}, 'C': {}}
    XB_ = list(range(-60, 121))
    for nm in ('dn', 'up'):
        ev = EV['B'][nm]; P_ = np.full((len(ev), len(XB_)), np.nan); Vv = P_.copy(); Fp = P_.copy(); Hp = P_.copy()
        for r, (k, s, j, e) in enumerate(ev):
            for q, t in enumerate(XB_):
                i = s + t
                if 0 <= i < N and not np.isnan(SC[k, i]):
                    P_[r, q] = (SC[k, i] / SC[k, s] - 1) * 100
                    if vn1[k, i] > 0: Vv[r, q] = SV[k, i] / vn1[k, i]
                    if not np.isnan(FC[k, i]) and not np.isnan(FC[k, s]): Fp[r, q] = (FC[k, i] / FC[k, s] - 1) * 100
                    if not np.isnan(HC[k, i]) and not np.isnan(HC[k, s]): Hp[r, q] = (HC[k, i] / HC[k, s] - 1) * 100
        PATH['B'][nm] = {'x': XB_, 'px': band(P_), 'vol': band(Vv), 'fut': band(Fp), 'hyn': band(Hp), 'trig': r4(float(np.median([z[2] - z[1] for z in ev])), 1) if ev else None, 'end': r4(float(np.median([z[3] - z[1] for z in ev])), 1) if ev else None}
    XD_ = list(range(M0, M1 + 1, 2)); XP_ = list(range(480, 530, 2))
    hprev_ = np.array([HC[k - 1, 379] if k > 0 else np.nan for k in range(nd)])
    for fam in ('A', 'C'):
        for nm in ('dn', 'up'):
            ks = np.array(EV[fam][nm], int)
            with np.errstate(all='ignore'):
                P_ = (SC[ks][:, ::2] / PCL[ks][:, None] - 1) * 100; Fp = (FC[ks][:, ::2] / fprev[ks][:, None] - 1) * 100; Hp = (HC[ks][:, ::2] / hprev_[ks][:, None] - 1) * 100
                Vv = np.where(vn1[ks] > 0, SV[ks] / vn1[ks], np.nan); Vv = np.nanmean(Vv.reshape(len(ks), -1, 2), axis=2)
            pm_ = np.full((len(ks), len(XP_)), np.nan)
            for r, k in enumerate(ks):
                pb_ = {int(x[0]): x[4] for x in (pre.get(DAYS[k]) or [])}; last = None
                for q, m in enumerate(XP_):
                    for mm in (m, m + 1):
                        if mm in pb_: last = pb_[mm]
                    if last and PCL[k] == PCL[k]: pm_[r, q] = (last / PCL[k] - 1) * 100
            PATH[fam][nm] = {'x': XD_, 'px': band(P_), 'vol': band(Vv), 'fut': band(Fp), 'hyn': band(Hp), 'xp': XP_, 'pre': band(pm_)}

    # ── 장중 수급(2026-11-26~)·틱 세력(2026-12-14~): 사건 수가 적어 등급 없이 참고만 ──
    REF = {'flow': None, 'force': None}
    try:
        if A.flow and os.path.isdir(os.path.join(A.flow, 'flow')):
            fl = {}
            for p in sorted(glob.glob(os.path.join(A.flow, 'flow', '20*', '20??-??-??.csv'))):
                d = os.path.basename(p)[:10]
                if d not in DI: continue
                ser = {}
                def take(path, cols):
                    if not os.path.exists(path): return
                    with open(path, encoding='utf-8', newline='') as f:
                        rd = csv.DictReader(f)
                        for r in rd:
                            t = r.get('ts') or ''
                            try: m = int(t[:2]) * 60 + int(t[3:5]) - M0
                            except ValueError: continue
                            if not 0 <= m < N: continue
                            for c_ in cols:
                                v = fnum(r.get(c_))
                                if v is not None: ser.setdefault(c_, np.full(N, np.nan))[m] = v
                take(p, ['f_frgn_ntby_qty']); take(p[:-4] + '_prog.csv', ['nabt_smtn_ntby_tr_pbmn', 'arbt_smtn_ntby_tr_pbmn']); take(p[:-4] + '_x.csv', ['s_frgn_ntby_tr_pbmn', 'fut_oi'])
                if ser: fl[d] = {c_: ffill(v[None, :])[0] for c_, v in ser.items()}
            items = [('f_frgn_ntby_qty', '외국인 코스피200 선물 순매수 변화(계약)'), ('nabt_smtn_ntby_tr_pbmn', '프로그램 비차익 순매수 변화(백만원)'), ('arbt_smtn_ntby_tr_pbmn', '프로그램 차익 순매수 변화(백만원)'), ('s_frgn_ntby_tr_pbmn', '주식선물(시장 전체) 외국인 순매수 변화(백만원)')]
            out = {'days': len(fl), 'from': min(fl) if fl else None, 'to': max(fl) if fl else None, 'rows': []}
            for nm in ('dn', 'up'):
                evs = [(k, s, j, e) for k, s, j, e in EV['B'][nm] if DAYS[k] in fl]
                for c_, lab in items:
                    pre_, dur_, base_ = [], [], []
                    for k, s, j, e in evs:
                        v = fl[DAYS[k]].get(c_)
                        if v is None: continue
                        if s >= 30 and np.isfinite(v[s]) and np.isfinite(v[s - 30]): pre_.append(v[s] - v[s - 30])
                        if np.isfinite(v[e]) and np.isfinite(v[s]): dur_.append(v[e] - v[s])
                    for d_, sr in fl.items():
                        v = sr.get(c_)
                        if v is None: continue
                        for i in range(30, N, GRID):
                            if np.isfinite(v[i]) and np.isfinite(v[i - 30]): base_.append(v[i] - v[i - 30])
                    out['rows'].append({'dir': nm, 'name': lab, 'n_ev': len(evs), 'pre30': [r4(np.median(pre_), 1) if pre_ else None, len(pre_), r4(float(np.mean(np.array(pre_) < 0)), 2) if pre_ else None],
                                        'dur': [r4(np.median(dur_), 1) if dur_ else None, len(dur_), r4(float(np.mean(np.array(dur_) < 0)), 2) if dur_ else None],
                                        'base30': [r4(np.median(base_), 1) if base_ else None, len(base_), r4(float(np.mean(np.array(base_) < 0)), 2) if base_ else None]})
            REF['flow'] = out
    except Exception as e: notes.append(f'장중 수급 참고표를 만들지 못함({type(e).__name__})')
    try:
        fd = {}
        for p in sorted(glob.glob(os.path.join(A.sd, 'd', '20*.json.gz'))):
            d = os.path.basename(p)[:10]
            if d not in DI: continue
            with gzip.open(p, 'rt', encoding='utf-8') as f: j = json.load(f)
            cols_ = j.get('cols') or []; ix = {c: n for n, c in enumerate(cols_)}
            if not all(c in ix for c in ('m', 'v', 'bv', 'sv', 'big_b', 'big_s')): continue
            a = {c: np.zeros(N) for c in ('v', 'bv', 'sv', 'big_b', 'big_s')}
            for r in j.get('bars') or []:
                i = int(r[ix['m']]) - M0
                if 0 <= i < N:
                    for c in a: a[c][i] = r[ix[c]] or 0
            fd[d] = a
        out = {'days': len(fd), 'from': min(fd) if fd else None, 'to': max(fd) if fd else None, 'rows': []}
        def imb(a, i0, i1, kind):
            if i0 < 0 or i1 >= N: return None
            if kind == 'tick': b = a['bv'][i0:i1 + 1].sum(); s = a['sv'][i0:i1 + 1].sum()
            else: b = a['big_b'][i0:i1 + 1].sum(); s = a['big_s'][i0:i1 + 1].sum()
            return (b - s) / (b + s) * 100 if b + s > 0 else None
        for nm in ('dn', 'up'):
            evs = [(k, s, j, e) for k, s, j, e in EV['B'][nm] if DAYS[k] in fd]
            for kind, lab in (('tick', '체결 매수−매도 불균형(%)'), ('big', '세력(큰 주문 근처 체결) 매수−매도 불균형(%)')):
                b3 = [imb(fd[DAYS[k]], s - 2, s, kind) for k, s, j, e in evs]; a3 = [imb(fd[DAYS[k]], s + 1, s + 3, kind) for k, s, j, e in evs]
                base = [imb(a, i - 2, i, kind) for a in fd.values() for i in range(5, N, GRID)]
                f = lambda v: [r4(np.median([x for x in v if x is not None]), 1) if any(x is not None for x in v) else None, sum(1 for x in v if x is not None)]
                out['rows'].append({'dir': nm, 'name': lab, 'n_ev': len(evs), 'before3': f(b3), 'after3': f(a3), 'base3': f(base)})
        REF['force'] = out
    except Exception as e: notes.append(f'틱·세력 참고표를 만들지 못함({type(e).__name__})')

    # ── 실시간 '지금 닮은 정도' ──
    # 사건 시작 시점만이 아니라 '어느 시점에서든' 쓸 수 있어야 하므로, 5분 눈금 전부에서 "앞으로 30분 안에 ±3% 가 나왔는가"를 맞음·틀림으로 두고
    # 실시간으로 계산되는 후보의 조건(발견 구간 눈금 분포의 하위 20%·33%, 상위 33%·20%)마다 맞은 비율을 평소와 견준다.
    # 고르는 기준: 발견 구간 배수 ≥ 2 (맞은 눈금 15개·6일 이상) → 같은 문턱으로 검증 구간 배수 ≥ 1.5 (10개·5일 이상). 비슷한 후보는 한 묶음에서 하나만.
    LIVE = {}
    gok = gi <= N - WIN - 1                                           # 뒤로 30분이 온전히 남은 눈금만
    lk, li = gk[gok], gi[gok]; ld = disc[lk]
    fam_of = lambda k: ('pre' if k in ('pre10', 'pre30', 'pre60', 'from_open', 'up30') else 'vol' if k in ('volx60', 'volx10', 'volacc') else 'rng' if k in ('rvx30', 'range30', 'max1m30')
                        else 'pos' if k in ('pos_day', 'dist_hi', 'dist_lo', 'vwap_dev', 'at_hi', 'at_lo', 'mins_hi', 'mins_lo') else 'fpre' if k in ('fpre30', 'fpre60', 'fpre5', 'fpos_day')
                        else 'rel' if k in ('rel5', 'rel30', 'rel60') else 'vp' if k in ('vp_over', 'vp_near') else k)
    for nm in ('dn', 'up'):
        y = Y[nm][lk, li]; b_d = float(y[ld].mean()); b_v = float(y[~ld].mean()); cand = []
        for key, name, grp, unit, dec, lv in MIN:
            if not lv: continue
            x = F[key][lk, li]; fin = np.isfinite(x)
            for op, thr in ([('ge', 0.5)] if key in BIN else conds(x[ld & fin])):
                h = np.where(fin, hit(x, op, thr), False)
                def st(m):
                    mm = h & m; n_ = int(mm.sum()); k_ = int(y[mm].sum()); dy = len(np.unique(lk[mm & y]))
                    return n_, k_, dy, (k_ / n_ if n_ else None)
                nd_, kd_, dd_, rd_ = st(ld); nv_, kv_, dv_, rv_ = st(~ld)
                if not rd_ or not b_d or rd_ / b_d < 2.0 or kd_ < 15 or dd_ < 6: continue
                ok_v = bool(rv_ and b_v and rv_ / b_v >= 1.5 and kv_ >= 10 and dv_ >= 5)
                cand.append({'key': key, 'name': name, 'op': op, 'thr': r4(thr, 4), 'unit': unit, 'dec': dec, 'bin': int(key in BIN), 'grade': 'pass' if ok_v else 'watch',
                             'd': [nd_, kd_, dd_, r4(rd_, 4), r4(rd_ / b_d, 2)], 'v': [nv_, kv_, dv_, r4(rv_, 4), r4(rv_ / b_v, 2) if rv_ and b_v else None]})
        cand.sort(key=lambda c: -c['d'][4]); seen = set(); use = []
        for c in cand:
            if c['grade'] != 'pass': continue
            g = fam_of(c['key']) + ('+' if c['op'] == 'ge' else '-')
            if g in seen: continue
            seen.add(g); use.append(c)
        use = use[:7]; K = np.zeros(len(lk), int)
        for c in use:
            x = F[c['key']][lk, li]; K += np.where(np.isfinite(x), hit(x, c['op'], c['thr']), False).astype(int)
        cal = []
        for kk in range(len(use) + 1):
            row = {'k': kk}
            for part, m in (('d', ld), ('v', ~ld)):
                mm = m & (K >= kk); row[part] = [int(mm.sum()), int(y[mm].sum()), r4(float(y[mm].mean()), 4) if mm.sum() else None, len(np.unique(lk[mm & y]))]
            cal.append(row)
        LIVE[nm] = {'conds': use, 'calib': cal, 'base': {'d': r4(b_d, 4), 'v': r4(b_v, 4)}, 'n_found': len(cand), 'n_pass': sum(1 for c in cand if c['grade'] == 'pass'),
                    'dropped': [{'name': c['name'], 'op': c['op'], 'thr': c['thr'], 'unit': c['unit'], 'dec': c['dec'], 'd': c['d'], 'v': c['v']} for c in cand if c['grade'] != 'pass'][:12]}
        log('실시간 조건', nm, '발견', len(cand), '검증 통과', LIVE[nm]['n_pass'], '쓰는 것', [(c['key'], c['op'], c['thr']) for c in use])
    # 실시간 계산에 쓰는 '평소'(가장 최근 20거래일 같은 분의 가운데값)와 매물대
    with np.errstate(all='ignore'):
        def tail_med(X): return [r4(x, 6) for x in np.nanmedian(X[-20:], axis=0)]
        NORM = {'v60': tail_med(V60), 'v10': tail_med(V10), 'rv30': tail_med(RV30), 'v1': tail_med(SV), 'src': 'KRX 1분봉(최근 20거래일 가운데값)', 'to': DAYS[-1]}
        # 통합(KRX+NXT) 1분봉이 쌓인 날(d/ 파일)로 따로 만든 평소 — 실시간 봉이 통합이므로 이쪽을 먼저 쓴다
        try:
            un = []
            for p in sorted(glob.glob(os.path.join(A.sd, 'd', '20*.json.gz')))[-20:]:
                with gzip.open(p, 'rt', encoding='utf-8') as f: j = json.load(f)
                ix = {c: n for n, c in enumerate(j.get('cols') or [])}; a = np.zeros(N)
                for r in j.get('bars') or []:
                    i = int(r[ix['m']]) - M0
                    if 0 <= i < N: a[i] = r[ix['v']] or 0
                if a.sum() > 0: un.append(a)
            if len(un) >= 5:
                U = np.array(un); NORM['un'] = {'v60': [r4(x, 1) for x in np.nanmedian(wsum(U, 60), axis=0)], 'v10': [r4(x, 1) for x in np.nanmedian(wsum(U, 10), axis=0)], 'days': len(un), 'src': '통합(KRX+NXT) 1분봉'}
        except Exception: pass
        if VP5 is not None:
            p_, v_ = VP5; u_, iv_ = np.unique(p_, return_inverse=True); vv = np.bincount(iv_, weights=v_)
            NORM['vp5'] = [[float(a_), float(round(b2)) ] for a_, b2 in zip(u_, vv) if b2 > 0]
    # 다음 거래일(오늘) 개장 전 점검표: 하루·갭 사건의 통과·관찰 전조가 지금 맞는가
    TODAY = {'for': '다음 거래일(' + ALLD[-1] + ' 다음)', 'asof': datetime.now(KST).strftime('%Y-%m-%d %H:%M'), 'rows': []}
    try:
        nx = date.fromisoformat(ALLD[-1]) + timedelta(days=1)
        while nx.weekday() >= 5: nx += timedelta(days=1)                # 다음 평일(휴장일은 모름 — 표시는 '다음 거래일')
        cx = dayctx(nx.isoformat(), with_today=False)
        for r in FE:
            if r['fam'] in ('A', 'C') and r['phase'] == 'pre' and r['grade'] in ('pass', 'watch'):
                v = cx.get(r['key']); TODAY['rows'].append({'fam': r['fam'], 'dir': r['dir'], 'key': r['key'], 'name': r['name'], 'op': r['op'], 'thr': r['thr'], 'unit': r['unit'], 'dec': r['dec'], 'grade': r['grade'],
                                                         'v': r4(v, 4), 'hit': None if v is None else int(bool(hit(np.array([v]), r['op'], r['thr'])[0])), 'lift': r['lift'][2]})
    except Exception as e: notes.append(f'다음 거래일 점검표를 만들지 못함({type(e).__name__})')

    # ── 사건 목록 ──
    def drow(k, fam):
        d = DAYS[k]; o = {'d': d, 'ret': r4(ret[k], 2), 'gap': r4(gap[k], 2), 'oc': r4(DUR['oc'][k], 2), 'disc': int(disc[k]), 'low_t': r4(DUR['low_t'][k], 0), 'high_t': r4(DUR['high_t'][k], 0),
                               'volx': r4(DUR['volx_d'][k], 2), 'fut': r4(DUR['fut_ret'][k], 2), 'hyn': r4(DUR['hyn_ret'][k], 2), 'n1': r4(AFT['n1'][k], 2), 'n_gap': r4(AFT['n_gap'][k], 2),
                               'night': r4(CTX[k].get('night_pct'), 2), 'sox': r4(CTX[k].get('sox_ret'), 2), 'pre': r4(CTX[k].get('pre_ret'), 2), 'prev': r4(CTX[k].get('prev_ret'), 2),
                               'ndn': int(DUR['n_dn'][k]), 'nup': int(DUR['n_up'][k])}
        if fam == 'C': o['fill'] = r4(DUR['fill'][k], 0)
        return o
    EVL = {'A': {nm: [drow(k, 'A') for k in EV['A'][nm]] for nm in ('dn', 'up')}, 'B': BD, 'C': {nm: [drow(k, 'C') for k in EV['C'][nm]] for nm in ('dn', 'up')}}
    cnt = {fam: {nm: {'all': len(EV[fam][nm]), 'disc': sum(1 for z in EV[fam][nm] if disc[z if fam != 'B' else z[0]]), 'val': sum(1 for z in EV[fam][nm] if val[z if fam != 'B' else z[0]]),
                      'days': len({(z if fam != 'B' else z[0]) for z in EV[fam][nm]})} for nm in ('dn', 'up')} for fam in 'ABC'}
    both = {fam: len(set(EV[fam]['dn'] if fam != 'B' else [z[0] for z in EV['B']['dn']]) & set(EV[fam]['up'] if fam != 'B' else [z[0] for z in EV['B']['up']])) for fam in 'ABC'}
    if US_MISS: notes.append('미국 지수·VIX 일별 파일에 ' + ', '.join(sorted(US_MISS)[-6:]) + ' 값이 없어 그 날짜가 걸린 밤사이 등락은 빈칸(확인 불가)으로 둠 — 다른 날 값으로 대신하지 않음')
    notes += ['1분봉은 KRX 정규장 09:00~15:19(한국투자 과거 분봉 — 1년 치만 남는 자료)라 2025-12-10 이전은 분 단위로 볼 수 없음',
              '뉴스 시각은 2026-12-21 이후만 쌓여 있어 이번 분석에서는 쓰지 않음(확인 불가). 공시는 날짜만 있어 잠정 실적 공시일만 일정으로 씀',
              '미국장 분봉은 2026-11 이후뿐이라 해외는 일별 종가(SOX·나스닥100·S&P500·EWY·원/달러·VIX)로 봄',
              '장중 5초 수급(2026-11-26~)과 틱·세력(2026-12-14~)은 사건 수가 적어 등급 없이 참고표로만 둠. 세력은 사용자 기준(1초~3분)에 맞춰 시작 직전·직후 3분만 봄',
              '같은 날 여러 구간이 생기면 따로 센다 — 날이 겹친 만큼 p 값은 실제보다 좋게 나올 수 있음(날 수를 함께 표시)',
              '발견 구간은 상승장(2025-12~2026-07), 검증 구간은 하락·횡보(2026-08~)라 장세가 다름 — 검증에서 사라진 것은 장세에 묶인 특징일 수 있음']
    OUT = {'v': 1, 'built': datetime.now(KST).strftime('%Y-%m-%d %H:%M'), 'code': CODE, 'range': {'from': DAYS[0], 'to': DAYS[-1], 'days': nd}, 'split': SPLIT,
           'th': {'day': TH_DAY, 'intra': TH_INTRA, 'gap': TH_GAP, 'win': WIN, 'reb': REB, 'grid': GRID},
           'rule': {'p_disc': P_DISC, 'p_val': P_VAL, 'l_disc': L_DISC, 'l_val': L_VAL, 'p_watch': P_WATCH, 'l_watch': L_WATCH, 'min_disc': MIN_DISC, 'min_val': MIN_VAL},
           'cnt': cnt, 'both_days': both, 'days_split': {'disc': int(disc.sum()), 'val': int(val.sum())}, 'feats': FE, 'null': {'b': A.null, 'pass': nullc}, 'desc': DESC, 'after': {'B': AFTB, 'A': AFTD['A'], 'C': AFTD['C']}, 'long_range': LONG_RANGE, 'fresh': FRSH,
           'paths': PATH, 'events': EVL, 'ref': REF, 'live': {'dn': LIVE.get('dn'), 'up': LIVE.get('up'), 'norm': NORM, 'prev_close': r4(DC[-1], 0), 'last': DAYS[-1]}, 'today': TODAY,
           'peers': [{'code': c, 'name': n_} for c, n_ in PEERS if c in PC], 'notes': notes}
    os.makedirs(os.path.join(A.sd, 'ev'), exist_ok=True)
    p = os.path.join(A.sd, 'ev', 'events.json.gz')
    with gzip.open(p, 'wt', encoding='utf-8', compresslevel=9) as f: json.dump(OUT, f, ensure_ascii=False, separators=(',', ':'))
    log('저장', p, os.path.getsize(p) // 1024, 'KB')
    if A.docs:
        os.makedirs(A.docs, exist_ok=True)
        top = lambda fam, nm, ph: [{'name': r['name'], 'op': r['op'], 'thr': r['thr'], 'unit': r['unit'], 'hit': r['hit'], 'base': r['base'], 'lift': r['lift'], 'grade': r['grade']}
                                   for r in sorted((r for r in FE if r['fam'] == fam and r['dir'] == nm and r['phase'] == ph and r['grade'] == 'pass'), key=lambda r: r['p'][0])[:5]]
        S = {'built': OUT['built'], 'range': OUT['range'], 'split': SPLIT, 'cnt': cnt, 'pass': sum(1 for r in FE if r['grade'] == 'pass'), 'watch': sum(1 for r in FE if r['grade'] == 'watch'), 'tests': len(FE),
             'top': {f'{fam}.{nm}.{ph}': top(fam, nm, ph) for fam in 'ABC' for nm in ('dn', 'up') for ph in ('pre', 'ctx', 'dur')}}
        with open(os.path.join(A.docs, 'ev_summary.json'), 'w', encoding='utf-8') as f: json.dump(S, f, ensure_ascii=False, separators=(',', ':'))
    return 0


if __name__ == '__main__':
    sys.exit(main())

# -*- coding: utf-8 -*-
# 장중 도달 확률 — 예측 그래프 '확률을 높이는 실험' · 2026-12-26 사용자 지시 "확률을 높이기 위해 할수있는 실험을 준비해"
#   그날 고른 것(선택 질문 5개): 목표 = 전부(범위 띠 · 장 전 그림 · 개장 뒤 방향 · 고가 저가 시간대) · 통과 기준 = 지금 그대로(개선 3% 이상·p<0.05, 승인은 사용자만)
#     · 자료 = 지금 있는 자료로 바로 시험 + 쌓는 중인 자료는 가설만 미리 적어 두고 일수가 차면 자동 시험(새 수집 없음) · 표시 = 기존 후보 표에 줄로 추가
#     · 더한 것 = "모의투자 연구소의 선물 10:00 기준"(10:00 외국인 선물 누적 부호 — paper/a10lib.py '10시 이후 선물' 판과 같은 신호 값)
# 원칙
#   ① 미리 적어 둔다 — 가설·꼴·숫자(REG)는 REG_DATE 에 정했고 결과를 본 뒤 바꾸지 않는다. 바꾸려면 새 id 로 새 실험을 등록한다(옛 줄은 남긴다).
#   ② 견줄 대상 = 지금 그리는 그 판의 그림(path.fit 의 W: 방향 자료가 통과한 판은 방향+폭, 아니면 폭만). 같은 날·같은 걷기 전진(처음 100일 뒤 5일씩)·같은 점수(분위 손실).
#   ③ 통과 = 개선 3% 이상·p<0.05(블록 부트스트랩) — path.py 의 후보와 같다. 통과해도 본 그래프에는 넣지 않고 '통과 — 승인 대기'로 적어 승인 요청만 보낸다.
#   ④ 실패도 모두 표에 남긴다. 여러 개를 시험하면 하나쯤은 우연히 좋아 보일 수 있어, 시험 개수와 '등록 뒤 성적'(FWD_FROM 부터의 날만)을 함께 적는다.
#   ⑤ 여기서 틀려도 본 채점은 그대로 간다(path.fit 이 감싼다). 실험 하나가 틀리면 그 줄만 '오류'로 적는다. 시간도 정해 둔다(BUDGET 초).
# 쓰는 자료(모두 이미 있는 것): 경로 표(path.build — 1분봉에서 만든 5분 경로) · 후보 자료(cand_cols) · 미국 선물 시간봉·미국 지수 일별(deriv-research 가지 deriv/us/data)
#   · 모의투자 연구소가 만든 10:00 신호 값(docs/paper/data/after10.json 의 sig — 같은 값을 다시 계산하지 않고 그대로 읽는다) · 지수 일별(긴 이력 확인용)
#   · 쌓는 자료(reach/exp_feat.py 가 실시간 수급 기록·미국 주간거래 5분봉에서 판 시각 직전 값만 옮겨 적은 reach/out/exp_feat.csv)
# 쌓는 중인 자료의 시험: 본 그림과 같은 날들로 배우되(같은 걷기 전진 칸), 그 자료가 없던 날의 값은 0(= 정보 없음)으로 둔다. 값이 있는 날이 30일 쌓인 칸부터, 값이 있는 날에서만 견준다.
# 넣지 않은 것: 실시간 호가 잔량·체결 강도(입출강도). 사용자 기준(2026-12-13 "입출강도는 1초~3분 안만 본다")이 있고, 그것으로 그날 흐름을 미리 읽는 연구는
#   2026-12-24 에 xray 쪽 '빠르게 읽기 · 그날 흐름' 연구(xray/flowlead.py)가 맡았다 — 여기서 겹쳐 하지 않는다. 그 연구에서 후보가 잠기면 그 값을 받아 새 실험으로 등록할 수 있다.
# 견줌을 읽는 자(YARD): 방향 신호는 네 번에 세 번쯤 맞아야 분위 손실 3%를 넘는다 — 방향 실험의 개선 %가 작게 나오는 까닭.
# 만드는 것: 후보 표에 들어갈 줄(run 이 돌려줌 → path_eval.json 의 cands) + docs/reach/data/path_exp.json(등록부·판별 값·긴 이력 확인 — 사람과 다른 작업이 읽는 설명서)
import json, os, time
import numpy as np, pandas as pd
from reach import path as PT

REG_DATE = '2026-12-26'                                    # 가설·꼴을 적어 둔 날
FWD_FROM = '2026-12-28'                                    # 이 날부터가 '등록 뒤 성적'(적어 둔 뒤 처음 오는 거래일)
BUDGET = 600                                               # 실험 전체에 쓰는 시간(초) — 넘으면 남은 실험은 '오류 — 시간 넘김'으로 적고 끝낸다
ACC_MIN, ACC_START = 70, 30                                # 쌓는 중인 자료: 값 있는 날이 70일이 되면 정식 시험(처음 30일로 배우고 5일씩)
QZ = np.array(PT.QZ); NQ = len(PT.QZ)
# 참고 눈금(2026-12-26 계산 · 만든 신호 6벌 평균 · 자료 2025-11~2026-12-24): 판 시각 뒤 방향(현물, 그 시각→종가)을 이 비율로 맞히는 부호 신호를 장중 판 가운데 선에 더하면 분위 손실이 얼마나 줄어드나
#   → 통과 기준 3%는 '방향을 네 번에 세 번 가까이 맞히는 신호'라야 넘는 문턱. 방향 실험의 개선 %를 읽을 때 쓰는 자.
YARD = dict(note='방향 신호의 적중률 ↔ 분위 손실 개선(장중 세 판 평균, 만든 신호로 계산한 눈금)', acc=[55, 60, 65, 70, 75, 80, 90], imp=[-0.05, 0.51, 1.21, 2.56, 4.06, 6.23, 12.06], imp_b1000=[-0.07, 0.40, 0.92, 2.29, 3.39, 5.97, 11.58])
EXPF = os.path.join(PT.OUT, 'path_exp.json')
A10F = os.path.join(PT.ROOT, 'docs', 'paper', 'data', 'after10.json')
FEATF = os.path.join(PT.ROOT, 'reach', 'out', 'exp_feat.csv')   # reach/exp_feat.py 가 쌓는 표

# 범위(어느 판에서 견주나): 판마다 현물 정규장·선물 주간 손실을 평균하고, 판들을 다시 평균한다(path.py 장중 후보와 같은 식)
SCOPE = {
    'pre': ('장 전 판(06:50·08:10)', ('pre', 'b0810')),
    'day': ('장중 판(09:10·10:00·13:00·14:50)', ('post', 'b1000', 'b1300', 'b1450')),
    'mid': ('장중 판(10:00·13:00·14:50)', ('b1000', 'b1300', 'b1450')), 'late': ('장중 판(13:00·14:50)', ('b1300', 'b1450')),
    'b0810': ('08:10판', ('b0810',)), 'post': ('09:10판', ('post',)), 'b1000': ('10:00판', ('b1000',)),
}
MAIN = (('S', 'reg'), ('F', 'day'))


# ------------------------------------------------------------------ 모형 꼴(실험용) — path.MLS 와 같은 틀(위치 선형 · 폭 · 표준화 잔차 분위)
class MLSlog(PT.MLS):
    """폭을 곱셈 꼴로: log(|잔차| + 바닥) = 선형(log(폭 자료 + 0.1)) → 폭 = exp(…). 큰 날 몇 개가 폭 식을 끌고 가지 않게."""
    def fit(self, M, S, Y):
        self.mmed = np.nan_to_num(np.nanmedian(M, 0)) if M.shape[1] else np.zeros(0); self.smed = np.nan_to_num(np.nanmedian(S, 0)) if S.shape[1] else np.zeros(0)
        Xm, Xs = self._X(M, S); self.bm = np.linalg.lstsq(Xm, Y, rcond=None)[0]; R = Y - Xm @ self.bm; A = np.abs(R)
        self.floor = np.maximum(0.02, 0.3 * np.median(A, 0)); self.bs = np.linalg.lstsq(Xs, np.log(A + self.floor), rcond=None)[0]
        self.zq = np.quantile(R / self._s(Xs), QZ, axis=0); return self

    def _X(self, M, S):
        M = np.where(np.isnan(M), self.mmed, M) if M.shape[1] else M; S = np.where(np.isnan(S), self.smed, S) if S.shape[1] else S
        return np.c_[np.ones(len(M)), M], np.c_[np.ones(len(S)), np.log(np.maximum(S, 0) + 0.1)]

    def _s(self, Xs): return np.maximum(np.exp(np.clip(Xs @ self.bs, -8, 4)), self.floor)

    def predict(self, M, S):
        Xm, Xs = self._X(M, S); return (Xm @ self.bm)[:, :, None] + self._s(Xs)[:, :, None] * self.zq.T[None]


class MLSridge(PT.MLS):
    """위치를 줄여 맞춤(릿지). 벌점 크기는 학습 구간 안에서만 고른다(앞 70%로 맞추고 뒤 30%로 견줌 → 고른 크기로 학습 구간 전체를 다시 맞춤)."""
    LAMS = (0.0, 0.03, 0.1, 0.3, 1.0)

    @staticmethod
    def _rb(Mi, Y, lam):                                   # 표준화한 자료로 릿지 → 원래 단위의 (절편 + 계수) 행렬(MLS.bm 과 같은 꼴)
        m0 = Mi.mean(0); m1 = Mi.std(0) + 1e-9; Z = (Mi - m0) / m1; y0 = Y.mean(0)
        b = np.linalg.solve(Z.T @ Z + lam * len(Z) * np.eye(Z.shape[1]), Z.T @ (Y - y0)) / m1[:, None]
        return np.vstack([y0 - m0 @ b, b])

    def fit(self, M, S, Y):
        self.mmed = np.nan_to_num(np.nanmedian(M, 0)) if M.shape[1] else np.zeros(0); self.smed = np.nan_to_num(np.nanmedian(S, 0)) if S.shape[1] else np.zeros(0)
        Xm, Xs = self._X(M, S); Mi = Xm[:, 1:]; lam = 0.0
        if Mi.shape[1]:
            k = int(len(Mi) * 0.7); best = None
            for l_ in self.LAMS:
                e = float(((Y[k:] - np.c_[np.ones(len(Mi) - k), Mi[k:]] @ self._rb(Mi[:k], Y[:k], l_)) ** 2).mean())
                if best is None or e < best[0] - 1e-12: best = (e, l_)
            lam = best[1]
            self.bm = self._rb(Mi, Y, lam)
        else: self.bm = Y.mean(0)[None, :]
        self.lam = lam; R = Y - Xm @ self.bm; A = np.abs(R)
        self.floor = np.maximum(0.02, 0.3 * np.median(A, 0)); self.bs = np.linalg.lstsq(Xs, A, rcond=None)[0]
        self.zq = np.quantile(R / np.maximum(Xs @ self.bs, self.floor), QZ, axis=0); return self


class Rank1(PT.MLS):
    """경로 꼴 줄이기: 구간의 첫 시각(현물 정규장이면 시가, 선물이면 08:45)만 자료로 맞추고, 나머지 시각은 '그 예상 값 × 시각별 유지율(+쏠림)'로.
    시각마다 따로 맞추면 자료 4개 × 79시각의 계수가 흔들린다 — '아는 것은 시가까지'라는 가정으로 계수를 79배 줄인다."""
    def fit(self, M, S, Y):
        self.mmed = np.nan_to_num(np.nanmedian(M, 0)) if M.shape[1] else np.zeros(0); self.smed = np.nan_to_num(np.nanmedian(S, 0)) if S.shape[1] else np.zeros(0)
        Xm, Xs = self._X(M, S); b0 = np.linalg.lstsq(Xm, Y[:, :1], rcond=None)[0]; g = Xm @ b0
        c = np.linalg.lstsq(np.c_[np.ones(len(g)), g], Y, rcond=None)[0]; bm = b0 @ c[1:2, :]; bm[0, :] += c[0, :]; self.bm = bm
        R = Y - Xm @ self.bm; A = np.abs(R); self.floor = np.maximum(0.02, 0.3 * np.median(A, 0)); self.bs = np.linalg.lstsq(Xs, A, rcond=None)[0]
        self.zq = np.quantile(R / np.maximum(Xs @ self.bs, self.floor), QZ, axis=0); return self


class ZqG(PT.MLS):
    """위·아래 폭을 갈래마다 따로: 표준화 잔차의 10·50·90% 분위를 갈래(아래 0 · 가운데 1 · 위 2)마다 구하되, 전체 분위 쪽으로 40/(n+40) 만큼 당긴다."""
    KAP = 40

    def fit(self, M, S, Y, g):
        super().fit(M, S, Y); Xm, Xs = self._X(M, S); Z = (Y - Xm @ self.bm) / np.maximum(Xs @ self.bs, self.floor); self.zg = {}
        for k in (0, 1, 2):
            m = g == k; n = int(m.sum())
            self.zg[k] = self.zq if n < 15 else (n / (n + self.KAP)) * np.quantile(Z[m], QZ, axis=0) + (self.KAP / (n + self.KAP)) * self.zq
        return self

    def predict(self, M, S, g):
        Xm, Xs = self._X(M, S); mu = Xm @ self.bm; s = np.maximum(Xs @ self.bs, self.floor)
        zq = np.stack([self.zg[int(k)] if k == k else self.zq for k in g])          # (날, 분위, 시각)
        return mu[:, :, None] + s[:, :, None] * np.transpose(zq, (0, 2, 1))


MODELS = {'log': MLSlog, 'ridge': MLSridge, 'rank1': Rank1, 'zq': ZqG}


def vwalk(P, key, I, sg, ts, dok, mu=(), sc=(), model=None, aux=None, have=None, min_have=0):
    """걷기 전진 예측(날, 시각, 분위) — path.walk 와 같은 식·같은 칸(처음 100일 뒤 5일씩)에 모형 꼴·더할 자료·갈래(aux)만 바꿔 넣는다.
    have = 쌓는 중인 자료가 있는 날(참·거짓): 배우는 날들 안에 그런 날이 min_have 일 쌓인 칸부터 예측하고, 그 자료가 없는 날은 예측하지 않는다."""
    M, S, Y, a, ok, _, _ = PT.xy(P, key, I, sg, ts, (list(mu), list(sc)), base=not dok)
    Q = np.full(Y.shape + (NQ,), np.nan); rows = np.flatnonzero(ok); cls = model or PT.MLS
    for st in range(PT.START, len(rows), PT.STEP):
        tr, te = rows[:st], rows[st:st + PT.STEP]
        if have is not None and int(have[tr].sum()) < min_have: continue
        if aux is None: Q[te] = cls().fit(M[tr], S[tr], Y[tr]).predict(M[te], S[te]) + a[te, None, None]
        else: Q[te] = cls().fit(M[tr], S[tr], Y[tr], aux[tr]).predict(M[te], S[te], aux[te]) + a[te, None, None]
    if have is not None: Q[~have] = np.nan
    return Q


def aci(Qb, Y, gamma=0.1, lo=0.6, hi=2.0, target=0.2):
    """적응형 띠 보정: 어제까지의 띠 밖 비율이 목표(20%)보다 많으면 띠를 넓히고 적으면 좁힌다. 그날 띠는 그 전날까지의 결과만으로 정한다."""
    Q = Qb.copy(); m = 1.0
    for i in range(len(Q)):
        if np.isnan(Qb[i]).any(): continue
        q10 = Qb[i, :, 1] - m * (Qb[i, :, 1] - Qb[i, :, 0]); q90 = Qb[i, :, 1] + m * (Qb[i, :, 2] - Qb[i, :, 1]); Q[i, :, 0] = q10; Q[i, :, 2] = q90
        if not np.isnan(Y[i]).any(): m = float(np.clip(m * np.exp(gamma * (float(((Y[i] < q10) | (Y[i] > q90)).mean()) - target)), lo, hi))
    return Q


def static_cal(Q, Y, start=40):
    """지금 화면이 쓰는 고정 띠 보정(path.calib — 실제 값의 80%가 띠 안에 들게 하는 띠 폭 배수)을 걷기 전진으로:
    그 전날까지의 예측·실제만으로 배수를 정해(5일마다 다시) 그날 띠에 곱한다. 처음 40일은 배수 1."""
    out = Q.copy(); idx = np.flatnonzero(~np.isnan(Q).any((1, 2)) & ~np.isnan(Y).any(1)); k = 1.0
    for n, i in enumerate(idx):
        if n >= start and (n - start) % PT.STEP == 0: k = PT.calib(Q[idx[:n]], Y[idx[:n]])
        out[i, :, 0] = Q[i, :, 1] - k * (Q[i, :, 1] - Q[i, :, 0]); out[i, :, 2] = Q[i, :, 1] + k * (Q[i, :, 2] - Q[i, :, 1])
    return out


# ------------------------------------------------------------------ 자료(실험용 열) — 모두 그 판 시각 전에 알 수 있는 값만
def har_cols(P):
    """xrv1 = 어제의 실현 변동(5분 등락 제곱합의 제곱근, %p) · xrv5 = 최근 5거래일 평균. 현물은 정규장, 선물은 주간."""
    out = {}
    for I, sg in MAIN:
        X = P.reindex(columns=[I + t for t in PT.G[I][sg]]).to_numpy(float); rv = np.sqrt((np.diff(X, axis=1) ** 2).sum(1)); s = pd.Series(rv, index=P.index)
        out[f'xrv1{I}'] = s.shift(1); out[f'xrv5{I}'] = s.shift(1).rolling(5, min_periods=3).mean()
    return pd.DataFrame(out, index=P.index)


def gap_cols(P):
    """굽은 꼴: nbig·pbig = 야간선물·프리마켓 등락이 평소 하루 폭(park)을 넘은 만큼(부호 유지) · gx = 시가 갭, gxa = 갭 크기, gxb = 갭이 평소 폭을 넘은 만큼"""
    big = lambda v, pk: np.sign(v) * np.maximum(np.abs(v) - pk, 0)
    o = dict(nbig=big(P['night'], P['park']), pbig=big(P['pm10'], P['park']))
    for I, c, pk in (('S', 'S0900', 'park'), ('F', 'F0845', 'fpark')): o[f'gx{I}'] = P[c]; o[f'gxa{I}'] = P[c].abs(); o[f'gxb{I}'] = big(P[c], P[pk])
    o['abs_pm50'] = P['S0850'].abs()                         # 프리마켓 08:50 등락의 크기(08:50에 한 번 더 그리기 실험의 폭 자료)
    return pd.DataFrame(o, index=P.index)


def us_cols(us, dates):
    """미국 선물 시간봉(ES·NQ 평균, 한국 시각): us_am = 06:00(야간선물이 끝나는 시각) → 08:00 전에 끝난 마지막 봉까지의 등락(%).
    usd{T} = 09:00 → T 전에 끝난 마지막 봉까지, ush{T} = 그 마지막 한 봉의 등락. 봉이 끝나는 시각 = 시작 + 1시간으로 본다."""
    out = pd.DataFrame(index=pd.Index(dates, name='date'), columns=['us_am'] + [f'{k}{T}' for T in ('1000', '1300', '1450') for k in ('usd', 'ush')], dtype=float)
    u = pd.read_csv(us); u['kst'] = pd.to_datetime(u['kst']); acc = {c: [] for c in out.columns}
    for _, b in u.groupby('ticker'):
        b = b.dropna(subset=['open', 'close']).sort_values('kst'); st = b['kst'].to_numpy('datetime64[s]'); en = st + np.timedelta64(3600, 's'); op = b['open'].to_numpy(float); cl = b['close'].to_numpy(float)
        r = {c: np.full(len(dates), np.nan) for c in out.columns}
        for i, d in enumerate(dates):
            t = lambda hm: np.datetime64(f'{d}T{hm}:00'); last = lambda x: int(np.searchsorted(en, x, 'right')) - 1     # x 까지 끝난 마지막 봉
            j0, j1 = last(t('06:00')), last(t('08:00'))
            if j0 >= 0 and j1 > j0 and en[j0] >= t('03:00'): r['us_am'][i] = 100 * (cl[j1] / cl[j0] - 1)
            j9 = int(np.searchsorted(st, t('09:00'), 'left'))
            if j9 >= len(st) or st[j9] != t('09:00'): continue
            for T, hm in (('1000', '10:00'), ('1300', '13:00'), ('1450', '14:50')):
                j = last(t(hm))
                if j >= j9: r[f'usd{T}'][i] = 100 * (cl[j] / op[j9] - 1); r[f'ush{T}'][i] = 100 * (cl[j] / op[j] - 1)
        for c in out.columns: acc[c].append(r[c])
    for c in out.columns: out[c] = np.nanmean(np.array(acc[c]), 0) if acc[c] else np.nan
    return out


def semi_col(usdir, D, dates):
    """간밤 미국 반도체 지수(SOX)가 S&P500 보다 얼마나 더 움직였나(%p) — 06:50 전에 아는 값. path 표의 us_on 과 같은 날짜 맞춤(전 거래일 저녁~그날 새벽의 미국 장)."""
    from reach.model import overnight
    u = pd.read_csv(os.path.join(usdir, 'us_ohlc.csv.gz'), usecols=['date', 'close', 'ticker']); u = u[u['ticker'].isin(['^SOX', '^GSPC'])]
    pv = u.pivot_table(index='date', columns='ticker', values='close', aggfunc='last').sort_index(); kd = D.index.to_numpy(); o = {}
    for tk in ('^SOX', '^GSPC'):
        x = pv[tk].dropna(); o[tk] = pd.Series(overnight(kd, x.index.to_numpy(), x.to_numpy()), index=D.index)
    return (o['^SOX'] - o['^GSPC']).shift(1)                # 다음 거래일 줄에 싣는다(D 의 us_on 을 path.build 가 전날 줄에서 읽는 것과 같다)


def f10_col(dates):
    """모의투자 연구소 '10시 이후 선물' 판의 신호: 10:00 앞 마지막 코스피200 선물 외국인 누적 순매수(계약)의 부호(+1·−1). 0 이거나 기록이 끊긴 날은 빈칸."""
    sig = json.load(open(A10F, encoding='utf-8')).get('sig') or {}
    return pd.Series({d: (float(np.sign(v)) if v not in (None, 0) else np.nan) for d, v in sig.items()}, dtype=float).reindex(dates).to_numpy(float)


def flow_cols(dates, featf=None):
    """쌓는 자료(reach/exp_feat.py 의 표)에서 실험이 쓰는 값으로: ff{T} = 선물 외국인 누적 순매수의 부호 · sx{T} = 주식선물 외국인+기관 누적 순매수 대금의 부호
    · pn{T} = 프로그램 비차익 누적 순매수 대금의 부호 · us30{T} = 미국 주간거래(QQQ·SPY) 직전 30분 등락(%). 0 이거나 값이 없으면 빈칸."""
    f = pd.read_csv(featf or FEATF, dtype={'date': str}).drop_duplicates('date', keep='last').set_index('date').reindex(dates); o = {}
    sgn = lambda v: np.where(v.isna() | (v == 0), np.nan, np.sign(v))
    for T in ('1000', '1300', '1450'):
        num = lambda c: pd.to_numeric(f[c], errors='coerce') if c in f.columns else pd.Series(np.nan, index=f.index)
        o[f'ff{T}'] = sgn(num(f'ffq{T}')); o[f'sx{T}'] = sgn(num(f'sfa{T}') + num(f'soa{T}')); o[f'pn{T}'] = sgn(num(f'pna{T}')); o[f'us30{T}'] = num(f'us30{T}').to_numpy(float)
    return pd.DataFrame(o, index=pd.Index(dates, name='date'))


def grp_col(P, key, I):
    """갈래(아래 0 · 가운데 1 · 위 2): 그 판이 아는 '지금까지의 등락'이 평소 하루 폭의 ±0.3배를 넘는지"""
    T = PT.ANCH[key]['t0']
    v = P[{'pre': 'night', 'b0810': 'pm10', 'eve': 'own', 'b2010': 'nf20', 'post': 'S0900' if I == 'S' else 'F0845'}.get(key, f'{I}{T}')].to_numpy(float); pk = P['park'].to_numpy(float)
    g = np.where(v < -0.3 * pk, 0.0, np.where(v > 0.3 * pk, 2.0, 1.0)); g[np.isnan(v) | np.isnan(pk)] = np.nan
    return g


# ------------------------------------------------------------------ 등록부: 가설·꼴·범위(2026-12-26 에 적어 둠 — 바꾸지 않는다)
def _bundle(key, I, T):                                    # 폭 자료 묶음: 작지만 우연이 아닌 것으로 나온 폭 자료(내재변동성 +2.0%·실현 변동 +2.1%·하루 폭 +1.8%)를 한꺼번에
    if key in ('pre', 'b0810'): return ['iv', 'ivrv', 'rng_p', f'xrv1{I}', f'xrv5{I}']
    if key == 'post': return ['iv', f'xrv1{I}', f'xrv5{I}']
    return ['iv', f'xrv1{I}', f'rng{I}{T}', f'rv{I}{T}', f'rv30{I}{T}']


REG = [
    dict(id='x_har', grp='폭', name='빠른 변동성 — 어제·최근 5일의 실현 변동을 폭에 더함', scopes=('pre', 'day'), kind='feat', sc=lambda k, I, T: [f'xrv1{I}', f'xrv5{I}'],
         why='범위 적중률이 조용한 때 93%·흔들리는 때 67%로 출렁임 — 지금 폭은 20일 평균 폭(park)이라 변동성이 바뀌는 것을 늦게 따라감. 어제와 최근 5일의 실현 변동은 변동성이 뭉치는 성질을 빨리 잡음(HAR 꼴).',
         live='전날 16:35 계산이 다음 거래일 값을 미리 구해 둘 수 있음(새 수집 없음)'),
    dict(id='x_logsc', grp='폭', name='폭을 곱셈 꼴(로그)로 맞춤', scopes=('pre', 'day'), kind='model', model='log',
         why='폭 식을 |잔차|의 직선으로 맞추면 크게 움직인 며칠이 식을 끌고 감. 변동성은 곱으로 변하므로 로그로 맞추면 평소 날의 폭이 더 고르게 나옴.', live='자료는 그대로 — 식만 바뀜'),
    dict(id='x_bundle', grp='폭', name='폭 자료 묶음 — 내재변동성·전날 폭·실현 변동을 함께', scopes=('pre', 'day'), kind='feat', sc=_bundle,
         why='하나씩은 +1.8~2.1%로 기준(3%)에 못 미쳤지만 우연은 아님(p 0.000~0.05). 서로 다른 면(옵션이 보는 변동·어제 실제 변동·오늘 지금까지의 변동)이라 합치면 넘을 수 있음.',
         live='장 전 판은 전날 값으로 가능 · 장중 판은 그 시각까지의 1분봉 필요(지금판 중계 값으로 계산 가능)'),
    dict(id='x_logbundle', grp='폭', name='로그 꼴 + 폭 자료 묶음', scopes=('pre', 'day'), kind='model', model='log', sc=_bundle,
         why='위 둘을 합친 것 — 자료를 여럿 넣을 때 직선 꼴은 폭이 음수로 가려다 바닥에 걸리는 날이 생기는데 로그 꼴은 그렇지 않음.', live='x_bundle 과 같음'),
    dict(id='x_aci', grp='폭', name='적응형 띠 보정 — 최근 적중률로 띠 폭을 날마다 조절', scopes=('pre', 'day'), kind='aci',
         why='지금 화면은 띠에 고정 배수(전체 이력으로 한 번 정한 값)를 곱함. 이 실험은 띠 밖으로 나간 비율이 목표(20%)보다 많은 날이 이어지면 넓히고 적으면 좁힘(하루 최대 +8%·−2%, 0.6~2.0배) — '
             '변동성이 바뀌는 때에도 80% 적중을 꾸준히 맞추는지 봄. 견줄 대상은 고정 배수를 곱한 지금 띠.',
         live='전날까지의 실제 기록만 있으면 됨'),
    dict(id='x_zq', grp='폭', name='위·아래 비대칭 폭 — 오른 날·내린 날의 띠 모양을 따로', scopes=('pre', 'day'), kind='model', model='zq',
         why='크게 오른 채 시작한 날과 내린 채 시작한 날은 남은 장의 위·아래 여유가 다를 수 있음(갭 뒤 되돌림). 띠의 위·아래 폭을 갈래(아래·가운데·위)마다 따로 잡음.', live='자료는 그대로 — 식만 바뀜'),
    dict(id='x_usam', grp='장 전', name='06~08시 미국 선물 변화를 08:10판에 더함', scopes=('b0810',), kind='feat', mu=lambda k, I, T: ['us_am'], note0='미국 선물 시간봉이 있는 날에서만 견줌',
         why='야간선물은 06:00에 끝나는데 개장은 09:00 — 12/18처럼 그 사이에 뒤집히면 06:50판이 크게 빗나감. 06:00 뒤 미국 선물(ES·NQ) 움직임이 프리마켓 값에 없는 정보를 주는지 봄.',
         live='승인되면 08:05에 미국 선물 값을 읽어 오는 단계가 필요(지금은 시간봉 이력으로 채점만)'),
    dict(id='x_pm50', grp='장 전', name='08:50에 한 번 더 그리기 — 프리마켓 08:50 값을 더함', scopes=('b0810',), kind='feat', t0='0850', mu=lambda k, I, T: ['S0850'], sc=lambda k, I, T: ['abs_pm50'], note0='08:55 뒤 경로만 견줌(현물 09:00~ · 선물 08:55~)',
         why='지금은 08:10판 다음이 09:10판 — 개장 10분 전의 프리마켓 값은 그리는 데 쓰지 않음. 08:10판 자료에 08:50 값을 더한 그림이 08:55 뒤 경로(현물 09:00~·선물 08:55~)를 08:10판보다 3% 이상 잘 맞히면 08:50판을 새로 그릴 만함.',
         live='[2026-12-28 바로잡음] 08:50판은 선물 시가만 읽고 있었음 — 08:50 프리마켓 값은 실시간 접속(reach/rt.py)이 이미 받고 있어, 그 값을 읽어 08:50판 때 그래프를 한 번 더 그림(조회 안 늘림)'),
    dict(id='x_semi', grp='장 전', name='간밤 미국 반도체 지수(SOX)의 상대 등락을 더함', scopes=('pre',), kind='feat', mu=lambda k, I, T: ['sox_rel'],
         why='코스피200은 반도체 비중이 커서, 미국 반도체 지수가 S&P500 보다 더(덜) 오른 밤에는 시가 갭이 미국 지수만 볼 때와 다를 수 있음. 야간선물이 이미 다 반영하는지 봄.',
         live='아침 06:50 전에 받는 미국 종가로 가능(지수 하나 추가 조회)'),
    dict(id='x_rank1', grp='장 전', name='경로 꼴 줄이기 — 시가 예상 × 시각별 유지율', scopes=('pre',), kind='model', model='rank1',
         why='평가에서 장 전 그림은 시가는 잘 맞히지만 종가 오차는 "변화 없음"과 같았음. 시각마다 따로 맞추는 계수(자료 4개 × 79시각)가 흔들리는 탓일 수 있어, "아는 것은 시가까지"로 묶어 계수를 줄임.',
         live='자료는 그대로 — 식만 바뀜'),
    dict(id='x_ridge', grp='장 전', name='위치 식을 줄여 맞춤(릿지)', scopes=('pre',), kind='model', model='ridge',
         why='이력이 1년(약 260일)뿐이라 계수가 과하게 맞춰질 수 있음. 계수를 0 쪽으로 조금 당기면(당기는 세기는 학습 구간 안에서만 고름) 새 날에 더 잘 맞을 수 있음.', live='자료는 그대로 — 식만 바뀜'),
    dict(id='x_gapnl', grp='장 전', name='갭 크기별 되돌림 — 큰 갭과 작은 갭을 다르게', scopes=('post', 'pre'), kind='feat',
         mu=lambda k, I, T: {'pre': ['nbig'], 'b0810': ['nbig', 'pbig']}.get(k, [f'gx{I}', f'gxa{I}', f'gxb{I}']),
         why='갭이 평소 하루 폭을 넘게 크면 되돌리고 작으면 이어진다는 통념을 시험. 09:10판에는 실제 시가 갭의 굽은 꼴을, 장 전 판에는 야간선물·프리마켓 등락이 평소 폭을 넘은 만큼을 더함.',
         live='자료는 그대로 — 식만 바뀜'),
    dict(id='x_imom', grp='개장 뒤', name='장 초반 30분 → 그 뒤 방향(일중 모멘텀)', scopes=('mid',), kind='feat', mu=lambda k, I, T: [f'{I}0930', f'm30{I}{T}'],
         why='전날 종가→09:30 등락이 막판 30분 방향을 예고한다는 연구(미국 ETF, Gao 외 2018)가 있음. 지금 10:00·13:00·14:50판은 방향 없이 폭만 그림 — 09:30까지의 등락과 직전 30분 등락을 더해 봄.',
         live='그 시각까지의 값이라 지금판 중계 값으로 계산 가능'),
    dict(id='x_usint', grp='개장 뒤', name='장중 미국 선물 움직임(09:00 뒤)을 장중 판에 더함', scopes=('mid',), kind='feat', mu=lambda k, I, T: [f'usd{T}', f'ush{T}'],
         why='아시아 시간대 미국 선물(ES·NQ)이 움직이면 코스피200이 조금 늦게 따라가는지 봄(09:00부터의 등락과 직전 한 시간 등락).', live='승인되면 판 시각에 미국 선물 값을 읽어 오는 단계가 필요'),
    dict(id='x_f10', grp='개장 뒤', name="10:00 외국인 선물 누적 부호 — 모의투자 연구소 '10시 이후 선물' 기준", scopes=('b1000',), kind='acc', mu=lambda k, I, T: ['ff10'],
         why="사용자 지시(2026-12-26). 모의투자 연구소가 등록한 신호(10:00에 코스피200 선물 외국인 누적 순매수가 플러스면 위, 마이너스면 아래)를 10:00판 가운데 선에 더해 10:00 뒤 경로가 나아지는지 봄.",
         live='10:00 신호 값은 실시간 수급 기록에 이미 있음'),
    dict(id='x_ff', grp='개장 뒤', name="그 시각 외국인 선물 누적 부호 — '10:00 기준'을 13:00·14:50판으로 넓힘", scopes=('late',), kind='acc', mu=lambda k, I, T: [f'ff{T}'],
         why="10:00 기준이 통하면 같은 값을 13:00·14:50 에 다시 읽어 남은 장의 방향에도 쓸 수 있는지 봄(그 시각 앞의 마지막 값, 2분 넘게 끊긴 날은 뺌 — 10:00 기준과 같은 식).", live='실시간 수급 기록에 이미 있음'),
    dict(id='x_sflow', grp='개장 뒤', name='그 시각 주식선물 외국인+기관 누적 순매수 부호', scopes=('mid',), kind='acc', mu=lambda k, I, T: [f'sx{T}'],
         why='주식선물에서 외국인과 기관이 함께 사는(파는) 날은 개인이 받는 날 — 그 부호가 남은 장의 방향을 말해 주는지 봄. 선물 수급과 다른 정보인지도 함께.', live='실시간 수급 기록에 이미 있음'),
    dict(id='x_prog', grp='개장 뒤', name='그 시각 프로그램 비차익 누적 순매수 부호', scopes=('mid',), kind='acc', mu=lambda k, I, T: [f'pn{T}'],
         why='비차익 프로그램은 바스켓으로 지수를 사고파는 큰손의 주문 — 누적 부호가 남은 장의 방향과 같은지 봄.', live='실시간 수급 기록에 이미 있음(약 35초 간격)'),
    dict(id='x_usmin', grp='개장 뒤', name='미국 주간거래(QQQ·SPY) 직전 30분 등락', scopes=('late',), kind='acc', mu=lambda k, I, T: [f'us30{T}'],
         why='시간봉으로 본 미국 선물(x_usint)은 힘이 없었음 — 더 가까운 값(판 시각 직전 30분, 5분봉)으로 다시 봄. 겨울에는 10:00 에 열려 13:00·14:50판만.',
         live='미국 23시간 분봉 수집(2026-12-08부터 온전)에 이미 있음 · 섞인 체결은 그 시각까지의 값으로 걸러 냄'),
    dict(id='x_tier', grp='신뢰도', name='신호 세기 갈래별 적중률 — 예상 등락이 큰 날만 보면 얼마나 더 맞나', scopes=('t_pre', 't_b0810'), kind='tier',
         why='모형을 바꾸지 않고 확률을 높이는 길: 가운데 선이 말하는 등락이 큰 날(과거 상위 1/3)과 작은 날의 방향 적중률을 따로 센다. 차이가 크면 화면에 그날의 신뢰도(강·중·약)와 과거 적중률을 함께 보여 줄 수 있음.',
         live='지금 그리는 값만으로 그날의 갈래를 정할 수 있음(새 자료 없음)'),
    dict(id='x_tim', grp='시간대', name='고가·저가 시간대 확률을 야간선물 방향별로 따로', scopes=('tim',), kind='timing',
         why='지금 고가·저가 시간대 예상은 날마다 같은 평소 빈도(상위 2칸 적중 고가 5/8·저가 2/8). 야간선물이 오른 날은 고가가 개장 직후에, 내린 날은 저가가 개장 직후에 몰리는지 — 갈래별 빈도로 바꿔 봄.',
         live='06:50판이 아는 값(야간선물 등락)만 씀'),
]


# ------------------------------------------------------------------ 채점
def _stat(L1, L0, dates):
    r = PT.cmp_(L1, L0); m = ~np.isnan(L1) & ~np.isnan(L0); o = dict(n_test=r['n'], imp=r['imp'], p=r['p'], last20=None, fwd_n=0, fwd_imp=None)
    if m.sum() >= 20: o['last20'] = round(100 * (1 - L1[m][-20:].mean() / L0[m][-20:].mean()), 2)
    f = m & (np.array(dates, str) >= FWD_FROM); o['fwd_n'] = int(f.sum())
    if f.sum() >= 5: o['fwd_imp'] = round(100 * (1 - L1[f].mean() / L0[f].mean()), 2)
    return o


def _cover(Q, Y):
    m = ~np.isnan(Q).any((1, 2)) & ~np.isnan(Y).any(1)
    return (float(((Y[m] >= Q[m][:, :, 0]) & (Y[m] <= Q[m][:, :, 2])).mean() * 100), float((Q[m][:, :, 2] - Q[m][:, :, 0]).mean())) if m.sum() else (np.nan, np.nan)


def _clean(o):
    """JSON 에 빈칸(NaN)이 글자로 들어가지 않게 — 웹판이 읽다가 멈춘다"""
    if isinstance(o, dict): return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [_clean(v) for v in o]
    if isinstance(o, (float, np.floating)): return None if o != o or o in (np.inf, -np.inf) else float(o)
    if isinstance(o, np.integer): return int(o)
    return o


def scope_eval(P, W, DOK, x, sid):
    """실험 x 를 범위 sid 의 판들에서 지금 그리는 그림과 견준다 → 통계(판별 값 · 범위 적중 · 값 있는 날 수)"""
    keys = SCOPE[sid][1]; per, hv, cov, dc = {}, [], [], []; dates = list(P.index); acc = x['kind'] == 'acc'; isaci = x['kind'] == 'aci'
    for key in keys:
        T = PT.ANCH[key]['t0']; Ls, L0s = [], []; have = np.ones(len(P), bool)
        for I, sg in MAIN:
            if (key, I, sg) not in W: continue
            Qb, Y = W[(key, I, sg)][0], W[(key, I, sg)][2]; ts = [t for t in PT.G[I][sg] if t > T]; dok = DOK.get((key, I), True)
            if x.get('t0'):                                # 더 늦은 시각의 자료를 쓰는 실험: 그 시각 뒤만 견준다(지금 그림도 같은 시각만 잘라서)
                keep = [j for j, t in enumerate(ts) if t > x['t0']]; ts = [ts[j] for j in keep]; Qb, Y = Qb[:, keep], Y[:, keep]
            mu = x['mu'](key, I, T) if 'mu' in x else []; sc = x['sc'](key, I, T) if 'sc' in x else []
            hv_ = P.reindex(columns=mu + sc).notna().all(1).to_numpy() if mu or sc else np.ones(len(P), bool); have &= hv_
            if isaci: Q = aci(Qb, Y); Qb = static_cal(Qb, Y)     # 견줄 대상 = 화면처럼 고정 배수를 곱한 띠(걷기 전진)
            elif x.get('model') == 'zq': Q = vwalk(P, key, I, sg, ts, dok, mu, sc, ZqG, aux=grp_col(P, key, I))
            elif acc: Q = vwalk(P, key, I, sg, ts, dok, [c + '_z' for c in mu], sc, have=hv_, min_have=ACC_START)   # 없던 날의 값은 0(_z) — 본 그림과 같은 날들로 배움
            else: Q = vwalk(P, key, I, sg, ts, dok, mu, sc, MODELS.get(x.get('model')))
            Q = np.where(hv_[:, None, None], Q, np.nan)          # 더한 자료가 없는 날은 견주지 않는다
            if acc: Qb = np.where(np.isnan(Q), np.nan, Qb)       # 쌓는 중: 실험이 시험한 날에서만 견줌
            both = ~np.isnan(Q).any((1, 2)) & ~np.isnan(Qb).any((1, 2))
            Ls.append(PT.pin(Q, Y)); L0s.append(PT.pin(Qb, Y))
            Qc, Qbc = (Q, Qb) if isaci else (static_cal(Q, Y), static_cal(Qb, Y))     # 범위 적중·띠 폭은 화면과 같게 '보정 뒤' 띠로 센다(적응형 띠는 그 자체가 보정)
            cov.append(_cover(Qc[both], Y[both]) + _cover(Qbc[both], Y[both]))
            ins = lambda q: np.where(both, ((Y >= q[:, :, 0]) & (Y <= q[:, :, 2])).mean(1), np.nan); dc.append((ins(Qc), ins(Qbc)))
        if not Ls: continue
        per[key] = (np.where(have, np.nanmean(np.array(Ls), 0), np.nan), np.nanmean(np.array(L0s), 0)); hv.append(have)
    if not per: return None
    ok = np.all(hv, 0); A1 = np.where(ok, np.nanmean(np.array([v[0] for v in per.values()]), 0), np.nan); A0 = np.nanmean(np.array([v[1] for v in per.values()]), 0)
    st = _stat(A1, A0, dates); st['days'] = int((ok & P['S1000'].notna().to_numpy()).sum())
    st['by'] = {PT.LAB[k]: PT.cmp_(v[0], v[1]).get('imp') for k, v in per.items()}; c = np.array(cov, float)
    st['cover'] = [round(float(np.nanmean(c[:, 2])), 1), round(float(np.nanmean(c[:, 0])), 1)] if (~np.isnan(c[:, 0])).any() else None   # 범위 적중(보정 뒤): [지금 그림, 실험]
    st['width'] = round(float(np.nanmean(c[:, 1]) / np.nanmean(c[:, 3])), 3) if st['cover'] and np.nanmean(c[:, 3]) > 0 else None          # 띠 폭: 실험 ÷ 지금 그림
    # 20일 적중률의 고름: 날마다의 띠 안 비율(판·대상 평균)을 20거래일씩 묶었을 때 80%에서 벗어난 크기(평균)와 70~90% 밖으로 나간 묶음의 비율 — [지금 그림, 실험]
    d1 = np.nanmean(np.array([v[0] for v in dc]), 0); d0 = np.nanmean(np.array([v[1] for v in dc]), 0); m = ok & ~np.isnan(d1) & ~np.isnan(d0)
    if m.sum() >= 40:
        r1 = pd.Series(100 * d1[m]).rolling(20).mean().dropna().to_numpy(); r0 = pd.Series(100 * d0[m]).rolling(20).mean().dropna().to_numpy()
        st['cal20'] = dict(dev=[round(float(np.abs(r0 - 80).mean()), 1), round(float(np.abs(r1 - 80).mean()), 1)], out=[round(float(((r0 < 70) | (r0 > 90)).mean() * 100), 1), round(float(((r1 < 70) | (r1 > 90)).mean() * 100), 1)], n=int(len(r1)))
    return st


def timing_eval(P):
    """고가·저가 시간대(30분 13칸): 평소 빈도(지금 쓰는 것) ↔ 야간선물 방향 갈래별 빈도(평소 빈도 쪽으로 20일치만큼 당김). 점수 = 로그 손실(고가 + 저가)."""
    hi = P['S_hit'].to_numpy(float); lo = P['S_lot'].to_numpy(float); g = grp_col(P, 'pre', 'S'); K, KAP = 13, 20
    ok = ~np.isnan(hi) & ~np.isnan(lo) & ~np.isnan(g); rows = np.flatnonzero(ok); L1 = np.full(len(P), np.nan); L0 = L1.copy(); top = dict(hi=[0, 0, 0], lo=[0, 0, 0])
    for st in range(PT.START, len(rows), PT.STEP):
        tr, te = rows[:st], rows[st:st + PT.STEP]
        for i in te:
            l1 = l0 = 0.0
            for side, b in (('hi', hi), ('lo', lo)):
                bt = b[tr].astype(int); pu = (np.bincount(bt, minlength=K) + 0.5) / (len(bt) + 0.5 * K); m = g[tr] == g[i]
                pc = (np.bincount(bt[m], minlength=K) + KAP * pu) / (m.sum() + KAP); k = int(b[i]); l0 -= np.log(pu[k]); l1 -= np.log(pc[k])
                top[side][0] += 1; top[side][1] += int(k in np.argsort(pu)[-2:]); top[side][2] += int(k in np.argsort(pc)[-2:])
            L1[i], L0[i] = l1, l0
    st = _stat(L1, L0, list(P.index)); st['days'] = int(ok.sum()); st['top2'] = {s: dict(n=v[0], now=v[1], new=v[2]) for s, v in top.items()}
    return st


def _fisher_ge(a, b, c, d):
    """2×2 표(강한 날 맞음 a·틀림 b, 나머지 날 맞음 c·틀림 d)에서 강한 날이 이만큼 이상 더 맞을 확률(한쪽, 초기하)"""
    from math import comb
    n1, n2, k = a + b, c + d, a + c; tot = comb(n1 + n2, k)
    return sum(comb(n1, i) * comb(n2, k - i) for i in range(a, min(n1, k) + 1) if k - i <= n2) / tot if tot else 1.0


def tier_eval(P, W, key):
    """신호 세기 갈래별 방향 적중률 — 모형을 바꾸지 않고 '언제 믿을 수 있나'를 본다. 지금 그리는 그림의 걷기 전진 예측만 쓴다.
    세기 = 가운데 선이 말하는 등락의 크기(전날 종가 대비 %). 갈래 경계 = 그 전날까지 예측한 날들의 세기 3분위(미리 알 수 있는 값). 처음 30일은 경계만 잡는다."""
    out = {}; t0 = PT.ANCH[key]['t0']; dates = np.array(list(P.index), str)
    for I, sg, a0, a1, nm in (('S', 'reg', '0900', '1530', '현물'), ('F', 'day', '0845', '1545', '선물')):
        if (key, I, sg) not in W: continue
        Q, Y = W[(key, I, sg)][0], W[(key, I, sg)][2]; ts = [t for t in PT.G[I][sg] if t > t0]
        for what, j in (('시가', ts.index(a0)), ('종가', ts.index(a1))):
            sig, y = Q[:, j, 1], Y[:, j]; idx = np.flatnonzero(~np.isnan(sig) & ~np.isnan(y) & (y != 0) & (sig != 0)); T = [[0, 0], [0, 0], [0, 0]]; F = [0, 0]
            for k, i in enumerate(idx):
                if k < 30: continue
                q1, q2 = np.quantile(np.abs(sig[idx[:k]]), [1 / 3, 2 / 3]); a = abs(sig[i]); t = 0 if a <= q1 else (1 if a <= q2 else 2); h = int(np.sign(sig[i]) == np.sign(y[i]))
                T[t][0] += 1; T[t][1] += h
                if t == 2 and dates[i] >= FWD_FROM: F[0] += 1; F[1] += h
            n = sum(v[0] for v in T); hit = sum(v[1] for v in T)
            if not n: continue
            rest = [T[0][0] + T[1][0], T[0][1] + T[1][1]]
            out[f'{nm} {what}'] = dict(n=n, all=round(100 * hit / n, 1), weak=T[0], mid=T[1], strong=T[2], strong_pct=round(100 * T[2][1] / T[2][0], 1) if T[2][0] else None,
                                       p=round(float(_fisher_ge(T[2][1], T[2][0] - T[2][1], rest[1], rest[0] - rest[1])), 4) if T[2][0] and rest[0] else None, fwd=F)
        # 시가 뒤 방향(시가→종가): 갈래는 위와 같이 종가 예상의 크기로 나누고, 맞힘은 '예상 종가 − 예상 시가'의 부호와 '실제 종가 − 실제 시가'의 부호로 센다 — 큰 날이라고 개장 뒤까지 맞는지 보는 눈금
        j0, j1 = ts.index(a0), ts.index(a1); sig, mv, ya = Q[:, j1, 1], Q[:, j1, 1] - Q[:, j0, 1], Y[:, j1] - Y[:, j0]
        idx = np.flatnonzero(~np.isnan(sig) & ~np.isnan(ya) & (ya != 0) & (mv != 0) & (sig != 0)); T = [[0, 0], [0, 0], [0, 0]]
        for k, i in enumerate(idx):
            if k < 30: continue
            q1, q2 = np.quantile(np.abs(sig[idx[:k]]), [1 / 3, 2 / 3]); a = abs(sig[i]); t = 0 if a <= q1 else (1 if a <= q2 else 2); T[t][0] += 1; T[t][1] += int(np.sign(mv[i]) == np.sign(ya[i]))
        n = sum(v[0] for v in T)
        if n: out[f'{nm} 시가 뒤'] = dict(n=n, all=round(100 * sum(v[1] for v in T) / n, 1), weak=T[0], mid=T[1], strong=T[2], strong_pct=round(100 * T[2][1] / T[2][0], 1) if T[2][0] else None)
    return out


def sign_ref(P, col, T):
    """쌓는 중인 값의 참고(정식 시험 전): 값의 부호와 그 판 시각 뒤 등락(선물 T→15:45 · 현물 T→15:30)의 방향이 같은 날 수"""
    v = np.sign(P[col].to_numpy(float)); out = {}
    for nm, a, b in (('선물', f'F{T}', 'F1545'), ('현물', f'S{T}', 'S1530')):
        mv = (P[b] - P[a]).to_numpy(float); m = ~np.isnan(v) & (v != 0) & ~np.isnan(mv) & (mv != 0); n = int(m.sum()); h = int((np.sign(mv[m]) == v[m]).sum())
        out[nm] = dict(n=n, hit=h, avg=round(float((v[m] * mv[m]).mean()), 3) if n else None, p=round(float(_binom_ge(h, n)), 3) if n else None)
    return out


def _binom_ge(h, n, p=0.5):
    from math import comb
    return sum(comb(n, k) * p ** k * (1 - p) ** (n - k) for k in range(h, n + 1))


# ------------------------------------------------------------------ 긴 이력 확인(지수 일별 — 참고. 통과 기준에는 쓰지 않는다)
def long_checks(D, sox=None):
    """1분봉 이력은 1년뿐이라, 일별 값으로 말할 수 있는 가설은 긴 이력(일별 지수·야간선물)으로 한 번 더 본다. 걷기 전진: 처음 1,000일 뒤 250일씩."""
    from reach.model import block_ci
    out = {}; d = D.dropna(subset=['o', 'h', 'l', 'c']).copy(); pc = d['c'].shift(1)
    gap = 100 * (d['o'] / pc - 1); oc = 100 * (d['c'] / d['o'] - 1); rng = 100 * (d['h'] - d['l']) / pc; pk = rng.rolling(20).mean().shift(1)

    def wf(X, y, base_cols, new_cols, absval=False):
        Z = pd.concat([X, y.rename('y')], axis=1).dropna(); yv = Z['y'].to_numpy(float); eb = np.full(len(Z), np.nan); en = eb.copy()
        for st in range(1000, len(Z), 250):
            tr, te = slice(0, st), slice(st, st + 250)
            for cols, e in ((base_cols, eb), (base_cols + new_cols, en)):
                A = np.c_[np.ones(len(Z)), Z[cols].to_numpy(float)] if cols else np.ones((len(Z), 1)); b = np.linalg.lstsq(A[tr], yv[tr], rcond=None)[0]; e[te] = np.abs(yv[te] - A[te] @ b)
        m = ~np.isnan(eb)
        if m.sum() < 500: return None
        dd = (en - eb)[m]; return dict(n=int(m.sum()), first=str(Z.index[m][0]), imp=round(100 * (1 - en[m].mean() / eb[m].mean()), 2), p=round(float((block_ci(dd, B=1000, L=10) >= 0).mean()), 4))
    big = np.sign(gap) * np.maximum(gap.abs() - pk, 0)
    out['x_gapnl:post'] = dict(what='시가 뒤 등락(시가→종가)을 갭의 굽은 꼴(갭·갭 크기·평소 폭을 넘은 만큼)로 맞췄을 때 오차가 줄어드는지', **(wf(pd.DataFrame(dict(g=gap, ga=gap.abs(), gb=big)), oc, [], ['g', 'ga', 'gb']) or {}))
    if 'night' in d.columns:                               # D 의 night·us_on·vix_on·own 은 '그날 저녁~다음 날 새벽' 값 → 다음 거래일 갭에 맞춘다(한 줄 내림)
        n1 = d['night'].shift(1); nb = np.sign(n1) * np.maximum(n1.abs() - pk, 0); F4 = pd.DataFrame(dict(n=n1, u=d['us_on'].shift(1), v=d['vix_on'].shift(1), o=d['own'].shift(1)))
        out['x_gapnl:pre'] = dict(what='시가 갭을 야간선물·간밤 미국·VIX·전날 등락으로 맞출 때, 야간선물이 평소 폭을 넘은 만큼을 따로 넣으면 오차가 줄어드는지', **(wf(F4.assign(nb=nb), gap, ['n', 'u', 'v', 'o'], ['nb']) or {}))
        if sox is not None:
            out['x_semi:pre'] = dict(what='시가 갭을 야간선물·간밤 미국·VIX·전날 등락으로 맞출 때, 미국 반도체 지수의 상대 등락을 더하면 오차가 줄어드는지', **(wf(F4.assign(sx=sox.reindex(d.index)), gap, ['n', 'u', 'v', 'o'], ['sx']) or {}))
    r1 = rng.shift(1); r5 = rng.shift(1).rolling(5).mean()
    out['x_har:pre'] = dict(what='그날 하루 폭을 20일 평균 폭으로 맞출 때, 어제 폭·최근 5일 폭을 더하면 오차가 줄어드는지', **(wf(pd.DataFrame(dict(pk=pk, r1=r1, r5=r5)), rng, ['pk'], ['r1', 'r5']) or {}))
    return out


# ------------------------------------------------------------------ 실행(path.fit 이 부른다)
GRPB = {'폭': '실험 · 범위 띠', '장 전': '실험 · 장 전 그림', '개장 뒤': '실험 · 개장 뒤 방향', '시간대': '실험 · 고가·저가 시간대', '신뢰도': '실험 · 신뢰도(언제 믿을 수 있나)'}


def run(P, W, DOK, D, ap=(), us=None, t0=None, featf=None):
    """→ 후보 표에 더할 줄들. P 는 path.fit 의 경로 표(후보 자료까지 붙은 것), W·DOK 는 지금 그리는 그림의 걷기 전진 예측과 방향 통과 여부."""
    t0 = t0 or time.time(); P = P.copy(); notes = []
    P = P.join(har_cols(P)); gc_ = gap_cols(P); P = P.join(gc_[[c for c in gc_.columns if c not in P.columns]]); ACCC = [f'{k}{T}' for T in ('1000', '1300', '1450') for k in ('ff', 'sx', 'pn', 'us30')]
    try: P = P.join(flow_cols(list(P.index), featf))
    except Exception as e:
        for c in ACCC: P[c] = np.nan
        notes.append(f'쌓는 자료 표(exp_feat.csv)를 읽지 못함({type(e).__name__})')
    try:                                                   # 10:00 값은 모의투자 연구소가 낸 값 그대로. 연구소 표에 아직 없는 날만 같은 식으로 뽑은 내 표 값(ff1000)으로 채운다
        sig = json.load(open(A10F, encoding='utf-8')).get('sig') or {}; lab = f10_col(list(P.index)); inlab = np.array([d in sig for d in P.index])
        P['ff10'] = np.where(inlab, lab, P['ff1000'].to_numpy(float))
    except Exception as e: P['ff10'] = P['ff1000']; notes.append(f'모의투자 연구소 10:00 신호 값을 읽지 못해 같은 식으로 뽑은 값으로 대신함({type(e).__name__})')
    for c in ACCC + ['ff10']: P[c + '_z'] = P[c].fillna(0.0)
    try:
        if not us or not os.path.exists(os.path.join(us, 'us_fut_hourly.csv.gz')): raise FileNotFoundError('us_fut_hourly.csv.gz')
        P = P.join(us_cols(os.path.join(us, 'us_fut_hourly.csv.gz'), list(P.index)))
    except Exception as e:
        for c in ['us_am'] + [f'{k}{T}' for T in ('1000', '1300', '1450') for k in ('usd', 'ush')]: P[c] = np.nan
        notes.append(f'미국 선물 시간봉을 읽지 못함({type(e).__name__})')
    sox = None
    try: sox = semi_col(us, D, list(P.index)); P['sox_rel'] = sox.reindex(P.index).to_numpy(float)
    except Exception as e: P['sox_rel'] = np.nan; notes.append(f'미국 지수 일별(SOX)을 읽지 못함({type(e).__name__})')
    try: LC = long_checks(D, sox)
    except Exception as e: LC = {}; notes.append(f'긴 이력 확인 실패({type(e).__name__})')
    rows, reg = [], []
    for x in REG:
        ent = dict(id=x['id'], grp=x['grp'], name=x['name'], why=x['why'], live=x['live'], kind=x['kind'], registered=REG_DATE, scopes=[])
        for sid in x['scopes']:
            rid = f"{x['id']}:{sid}"; sname = {'tim': '06:50판 첫 그림(고가·저가 시간대)', 't_pre': '06:50판', 't_b0810': '08:10판'}.get(sid) or SCOPE[sid][0]
            row = dict(id=rid, exp=x['id'], kind='exp', label=f"{x['name']} — {sname}", board=GRPB[x['grp']], scope=sname, approved=rid in ap, days=0)
            try:
                if time.time() - t0 > BUDGET: raise TimeoutError('시간 넘김')
                if x['kind'] == 'tier':                    # 적중률 실험: 분위 손실 기준(3%)이 맞지 않아 '통과'를 매기지 않고 값만 적는다 — 화면 표시는 사용자 승인 뒤
                    tv = tier_eval(P, W, sid[2:]); c = tv.get('현물 종가') or {}
                    if not c or not c['strong'][0]: raise ValueError('예측한 날이 모자람')
                    f = lambda v: f"{v['strong_pct']:.0f}%({v['strong'][1]}/{v['strong'][0]}일) · 전체 {v['all']:.0f}%"
                    row.update(days=c['n'], n_test=None, imp=None, p=None, last20=None, status=f"관찰 — 예상 등락이 큰 날(과거 상위 1/3) 종가 방향(전날 종가 대비) {f(c)}",
                               note=' · '.join([f"{k}{'(시가→종가 방향)' if k.endswith('시가 뒤') else ''}: 큰 날 {f(v)}" for k in ('현물 시가 뒤', '선물 시가 뒤', '현물 시가', '선물 시가', '선물 종가') for v in [tv.get(k)] if v and v['strong'][0]]
                                               + ['적중률을 보는 실험이라 통과 판정 없음' + (' · 그래프 위 「신호 세기」 줄로 표시 중(승인됨)' if row['approved'] else '(표시는 승인 뒤)'), f"등록 뒤 큰 날 {c['fwd'][1]}/{c['fwd'][0]}일"]))
                    ent['scopes'].append(dict(id=rid, scope=sname, status=row['status'], tiers=tv)); rows.append(row)
                    print('실험', rid, row['status'], '|', row['note'][:200], flush=True); continue
                st = timing_eval(P) if x['kind'] == 'timing' else scope_eval(P, W, DOK, x, sid)
                if st is None: raise ValueError('견줄 판이 없음')
                row.update(days=st['days'], n_test=st['n_test'], imp=st['imp'], p=st['p'], last20=st['last20']); bits = [x['note0']] if x.get('note0') else []
                if x['kind'] == 'timing':
                    t2 = st['top2']; bits.append(f"점수 = 시간대 확률의 로그 손실 · 상위 2칸 적중 고가 {t2['hi']['now']}→{t2['hi']['new']}/{t2['hi']['n']} · 저가 {t2['lo']['now']}→{t2['lo']['new']}/{t2['lo']['n']}")
                else:
                    by = ' · '.join(f"{k} {v:+.1f}%" for k, v in st['by'].items() if v is not None)
                    if len(st['by']) > 1 and by: bits.append(by)
                    if x['grp'] == '폭' and st['cover']:
                        bits.append(('고정 배수를 곱한 지금 띠와 견줌 · ' if x['kind'] == 'aci' else '보정 뒤 ') + f"범위 적중 {st['cover'][0]}→{st['cover'][1]}% · 띠 폭 {st['width']}배")
                        if st.get('cal20'): bits.append(f"20일 적중률이 70~90% 밖인 때 {st['cal20']['out'][0]}→{st['cal20']['out'][1]}%")
                if x['kind'] == 'acc':
                    refs = {PT.LAB[k]: sign_ref(P, x['mu'](k, 'S', PT.ANCH[k]['t0'])[0], PT.ANCH[k]['t0']) for k in SCOPE[sid][1]}; ent.setdefault('ref', {})[rid] = refs
                    one = len(refs) == 1; fmt = lambda v: f"선물 {v['선물']['hit']}/{v['선물']['n']}일" + (f"(평균 {v['선물']['avg']:+.2f}%p, p {v['선물']['p']})" if one and v['선물']['n'] else '') + f" · 현물 {v['현물']['hit']}/{v['현물']['n']}일" + (f"(평균 {v['현물']['avg']:+.2f}%p, p {v['현물']['p']})" if one and v['현물']['n'] else '')
                    bits.append('참고(정식 시험 전) 부호가 그 뒤 방향과 같은 날: ' + ' / '.join((('' if one else b + ' ') + fmt(v)) for b, v in refs.items() if v['선물']['n'] or v['현물']['n']))
                    if x['id'] == 'x_f10':
                      try:
                        cf = json.load(open(A10F, encoding='utf-8')).get('confirm') or {}
                        bits.append(f"모의투자 연구소가 미리 정한 확인({cf.get('start', '')[5:]}부터 {cf.get('days')}거래일, 삼성전자 10:00→종가 방향 {cf.get('need')}일 이상이면 통과): 지금 {cf.get('hits', 0)}/{cf.get('n', 0)}일")
                        ent['paper_confirm'] = {k: cf.get(k) for k in ('start', 'days', 'need', 'hits', 'n', 'f_hits', 'f_n', 'done', 'verdict')}
                      except Exception: pass
                    if st['days'] < ACC_MIN: row.update(status=f"쌓는 중 — 값 있는 날 {st['days']}일({ACC_MIN}일부터 정식 시험)", n_test=None, imp=None, p=None, last20=None)
                    elif st['imp'] is None: row.update(status=f"쌓는 중 — 값 있는 날 {st['days']}일 · 견준 날 {st['n_test']}일(40일부터 판정)", imp=None, p=None, last20=None)
                if 'status' not in row:
                    if st['days'] < 150 and x['kind'] != 'acc': row['status'] = '이력 부족'; bits.insert(0, f"값이 있는 날 {st['days']}일(150일부터 시험)"); row.update(n_test=None, imp=None, p=None, last20=None)
                    elif st['imp'] is None: row['status'] = '이력 부족'; bits.insert(0, f"시험할 날이 모자람({st['n_test']}일)")
                    else: row['status'] = '통과 — 승인 대기' if (st['imp'] >= 3 and st['p'] < 0.05) else '시험 중 — 통과 전'
                    if row['approved']:                    # 승인된 뒤에도 같은 시험을 이어 간다 — 지금 기준을 넘는지 아래인지 함께 적음
                        kb = next((k for k, x_ in PT.EXB.items() if x_ == rid and k in PT.ANCH), None)
                        row['status'] = (f'승인됨 — 본 그래프에 {PT.LAB[kb]}(초록 선)으로 그림' if kb else '승인됨 — 본 그래프에 합쳐 그릴 준비') + (' · 지금도 통과 기준 위' if row['status'].startswith('통과') else ' · 지금은 통과 기준 아래')
                if st['fwd_n']: bits.append(f"등록 뒤 {st['fwd_n']}일" + (f" {st['fwd_imp']:+.1f}%" if st['fwd_imp'] is not None else '(5일부터 표시)'))
                lc = LC.get(rid) or (LC.get(x['id'] + ':pre') if sid == 'pre' else None)
                if lc and lc.get('imp') is not None: bits.append(f"긴 이력(일별 {lc['first'][:4]}~, {lc['n']}일) 참고 {lc['imp']:+.1f}%(p {lc['p']})")
                row['note'] = ' · '.join(bits)
                ent['scopes'].append(dict(id=rid, scope=sname, status=row['status'], **{k: st.get(k) for k in ('days', 'n_test', 'imp', 'p', 'last20', 'fwd_n', 'fwd_imp', 'by', 'cover', 'width', 'cal20', 'top2', 'tiers') if k in st}, long=lc))
            except Exception as e:
                row.update(status='오류 — 다음 계산에서 다시 시도', note=f'{type(e).__name__}: {str(e)[:120]}'); ent['scopes'].append(dict(id=rid, scope=sname, status=row['status'], note=row['note']))
            rows.append(row); print('실험', rid, row.get('status'), row.get('imp'), row.get('p'), '일수', row.get('days'), '|', (row.get('note') or '')[:160], flush=True)
        reg.append(ent)
    nt = sum(1 for r in rows if r.get('imp') is not None)
    json.dump(_clean(dict(meta=dict(built=PT.now().strftime('%Y-%m-%d %H:%M KST'), registered=REG_DATE, fwd_from=FWD_FROM, data=[P.index[0], P.index[-1]], n=len(P), tests=nt, rows=len(rows), notes=notes,
                             rule='견줄 대상 = 지금 그리는 그 판의 그림. 걷기 전진(처음 100일 뒤 5일씩) · 점수 = 분위 손실(시간대 실험만 로그 손실) · 통과 = 개선 3% 이상·p<0.05(블록 부트스트랩). '
                                  f'통과해도 본 그래프에는 넣지 않고 승인 요청만 보낸다. 가설·꼴은 {REG_DATE} 에 적어 두고 바꾸지 않는다. 쌓는 중인 자료는 값 있는 날 {ACC_MIN}일부터 정식 시험(본 그림과 같은 날들로 배우되 그 자료가 없던 날의 값은 0, 값 있는 날이 {ACC_START}일 쌓인 칸부터 값 있는 날에서만 견줌). '
                                  '범위 적중·띠 폭은 화면처럼 고정 띠 보정(걷기 전진)을 곱한 뒤의 값. '
                                  f'여러 개({nt}개 + 기존 후보)를 함께 시험하므로 하나쯤은 우연히 통과할 수 있다 — 등록 뒤({FWD_FROM}~) 성적을 따로 적는다. 긴 이력 확인은 참고(통과 기준 아님).'),
                   exps=reg, long=LC, yard=YARD)), open(EXPF, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    return _clean(rows)

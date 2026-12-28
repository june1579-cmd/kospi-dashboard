# 장중 도달 확률 — 새 판(2026-12-01 사용자 요청: 장 마감까지 움직임·시간외·다음 날 아침 NXT 예측)
#   08:10판  NXT 프리마켓 첫 10분(대형주 30 묶음)  → 프리마켓 끝(08:50)·정규장 시가·오늘 고가/저가
#   10:00판·13:00판·14:50판  그 시각까지의 시가·고가·저가·현재가·선물 괴리 → 남은 장의 고가/저가, 종가
#   15:40판  현물 종가와 마감 직전 선물 괴리 → 저녁(시간외·NXT 애프터마켓 20:00) 대형주 묶음 등락
#   20:10판  저녁 묶음 등락·야간선물 20시 → 다음 날 아침 NXT 프리마켓·시가·고가/저가
#   06:50판 확장  야간선물·간밤 미국 → 아침 NXT 프리마켓(08:50) 묶음 등락
#   (08:50판은 일별 자료가 길어 reach/model.py 의 'fo' 로 따로 학습한다)
# 지수 대용 = NXT 에서 거래되는 코스피 시가총액 상위 30종목 묶음(reach/basket.json, 시가총액 가중).
# 자료: reach-bars 가지의 1분봉(한국투자 API, 약 1년치) → 이력이 짧아 모두 '관찰 등급'으로 표시한다.
# 모형: 위치·폭 선형 + 표준화 잔차의 실제 분포(06:50판·09:10판과 같은 방식). 검증: 걷기 전진(처음 100일 뒤부터 5일씩), 비교 대상 = 지난 분포·변동성만.
#   python reach/intra.py --fit --bars _bars/bars --deriv _deriv/deriv/data     학습·검증(GitHub reach-bars)
import argparse, glob, json, os, sys
from datetime import datetime, date, timedelta, timezone
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from reach.model import load, block_ci, LEVELS, ZQ

OUT = os.path.join(ROOT, 'docs', 'reach', 'data'); PARAMS = os.path.join(ROOT, 'reach', 'out', 'intra_params.json')
LABEL = {'b0810': '08:10판', 'b0850': '08:50판', 'b1000': '10:00판', 'b1300': '13:00판', 'b1450': '14:50판', 'b1540': '15:40판', 'b2010': '20:10판', 'pre': '06:50판'}
TS = ('1000', '1300', '1450'); QS = (0.1, 0.5, 0.9)
DCOL = ['iv', 'ivchg', 'ivrv', 'pcr', 'bdev', 'prog_na', 'prog_ar', 'wall_c', 'wall_p']
# 2026-12-01: 일별 선물·옵션·프로그램 자료 묶음(변형). 기본 꼴보다 같은 날들에서 3% 이상 낫고 p<0.05 일 때만 자동으로 쓴다(사용자 기준).
VARS = {'vol': ([], ['iv', 'ivrv']), 'flow': (['pcr', 'bdev', 'prog_na', 'wall_c', 'wall_p'], []), 'vol+flow': (['pcr', 'bdev', 'prog_na', 'wall_c', 'wall_p'], ['iv', 'ivrv'])}
# 2026-12-01: 장중 옵션(월물·위클리 목·월 등가격 근처 1분봉) 묶음. 그 시각까지의 콜/풋 거래량 비율·등가격 프리미엄(하루 내재 변동)·풋/콜 비대칭·09:30 대비 변화.
VLABEL = {'vol': '일별 변동성', 'flow': '일별 수급', 'vol+flow': '일별 변동성·수급', 'opt_iv': '장중 옵션 프리미엄', 'opt_flow': '장중 옵션 거래량·비대칭', 'opt': '장중 옵션 전부'}
# 2026-12-24 업그레이드 요청 U-1224-16(사용자 결정): 고르기에 버팀 폭 — 20:10판 저가는 옵션 변형의 p 가 문턱 0.05 를 오르내려 거래일마다 꼴이 뒤집혔다(닷새에 3번).
#   쓰던 변형은 '기본 꼴보다 3% 이상 · p < 아래 값'인 동안 그대로 쓴다. 새로 들이는 문턱(3%·p<0.05)은 그대로이고, 새로 들일 수 있는 다른 변형의 개선이 쓰던 것보다 클 때만 갈아탄다. 여기 없는 모형은 전과 같다.
HOLD = {'2010_S_dn': 0.10}
OT = {'1000': '100000', '1300': '130000', '1450': '145000', '1540': '154000'}
OCOLS = ('opcr', 'oimd', 'oimw', 'oskew', 'odimd')


def ovars(T, mu_on=True):
    """그 판의 옵션 변형: opt_iv = 등가격 프리미엄(폭), opt_flow = 콜/풋 거래량 비율·비대칭·프리미엄 변화(방향), opt = 둘 다"""
    P = T + '_'; iv = [P + 'oimd', P + 'oimw']; fl = [P + 'opcr', P + 'oskew', P + 'odimd']
    return {'opt_iv': (iv if mu_on else [], iv), 'opt_flow': (fl, []), 'opt': ((iv if mu_on else []) + fl, iv)}


GRADE = '관찰 등급 — 1분봉 이력이 약 1년뿐이라 06:50판·09:10판과 같은 통과 기준(2016년부터 두 구간)을 적용할 수 없음'
kst_now = lambda: datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)
r4 = lambda v: None if v is None or (isinstance(v, float) and (np.isnan(v) or np.isinf(v))) else round(float(v), 4)


# ------------------------------------------------------------------ 모형
class LS:
    def __init__(self, mu, sc): self.mu, self.sc = list(mu), list(sc)

    def _X(self, df):
        M = df.reindex(columns=self.mu).to_numpy(float); S = df.reindex(columns=self.sc).to_numpy(float)
        M = np.where(np.isnan(M), self.mmed, M); S = np.where(np.isnan(S), self.smed, S)
        return np.c_[np.ones(len(df)), M], np.c_[np.ones(len(df)), S]

    def fit(self, df, y):
        y = np.asarray(y, float)
        self.mmed = np.nan_to_num(np.nanmedian(df.reindex(columns=self.mu).to_numpy(float), 0)) if self.mu else np.zeros(0)
        self.smed = np.nan_to_num(np.nanmedian(df.reindex(columns=self.sc).to_numpy(float), 0)) if self.sc else np.zeros(0)
        Xm, Xs = self._X(df)
        self.bm = np.linalg.lstsq(Xm, y, rcond=None)[0]; res = y - Xm @ self.bm; a = np.abs(res)
        self.floor = float(max(0.02, 0.3 * np.median(a)))
        self.bs = np.linalg.lstsq(Xs, a, rcond=None)[0]; s = np.maximum(Xs @ self.bs, self.floor)
        self.z = np.quantile(res / s, ZQ); return self

    def loc_scale(self, df):
        Xm, Xs = self._X(df); return Xm @ self.bm, np.maximum(Xs @ self.bs, self.floor)

    def sf(self, df, t):                                   # P(y >= t), t: (행, 칸) 또는 (칸,)
        mu, s = self.loc_scale(df); t = np.atleast_2d(np.asarray(t, float))
        return 1 - np.interp((t - mu[:, None]) / s[:, None], self.z, ZQ, left=0.0, right=1.0)

    def q(self, df, qq):
        mu, s = self.loc_scale(df); return mu + s * np.interp(qq, ZQ, self.z)

    def params(self):
        return dict(mu=self.mu, sc=self.sc, mmed=self.mmed.tolist(), smed=self.smed.tolist(), bm=self.bm.tolist(), bs=self.bs.tolist(), floor=self.floor, z=self.z.tolist())

    @classmethod
    def load(cls, p):
        m = cls(p['mu'], p['sc'])
        for k in ('mmed', 'smed', 'bm', 'bs', 'z'): setattr(m, k, np.array(p[k]))
        m.floor = p['floor']; return m


def specs():
    S = {}
    for T in TS:
        for I, pk in (('S', 'park'), ('F', 'fpark')):
            # 2026-12-01 시험(186일): 선물 괴리·시가 대비 위치 등을 넣은 꼴은 비교 대상보다 나빴고(−3~−19%), '20일 평균 하루 폭 + 오늘 지금까지의 폭'만 쓴 꼴이 가장 안정적이었다
            P = f'{T}_{I}_'; sc = [pk, P + 'rng']; nd = [P + 'rng']
            S[P + 'ru'] = dict(board='b' + T, y=P + 'ru', mu=sc, sc=sc, vol=[pk], need=nd, ovars=ovars(T), name=f"{'현물' if I == 'S' else '선물'} 남은 장 고가(지금 대비)")
            S[P + 'rd'] = dict(board='b' + T, y=P + 'rd', mu=sc, sc=sc, vol=[pk], need=nd, ovars=ovars(T), name=f"{'현물' if I == 'S' else '선물'} 남은 장 저가(지금 대비)")
            S[P + 'cl'] = dict(board='b' + T, y=P + 'cl', mu=[], sc=sc, vol=[pk], need=nd, ovars=ovars(T, False), name=f"{'현물' if I == 'S' else '선물'} 종가(지금 대비)")
    a = ['park', 'abs_pm10']
    S['0810_pm50'] = dict(board='b0810', y='pm50', mu=['pm10', 'night'], sc=a, vol=['park'], need=['pm10'], name='NXT 프리마켓 끝(08:50) 묶음 등락')
    S['0810_gap'] = dict(board='b0810', y='gap', mu=['pm10', 'night', 'us_on'], sc=a, vol=['park'], need=['pm10'], name='정규장 시가 갭(현물)')
    for k_, nm in (('S_up', '현물 고가'), ('S_dn', '현물 저가'), ('F_up', '선물 고가'), ('F_dn', '선물 저가')):
        S['0810_' + k_] = dict(board='b0810', y=k_, mu=['pm10', 'night', 'us_on'], sc=a, vol=['park'], need=['pm10'], name=f'오늘 {nm}(전날 종가 대비)')
    S['0650_pm50'] = dict(board='pre', y='pm50', mu=['night', 'us_on', 'vix_on'], sc=['park', 'abs_night'], vol=['park'], need=['night'], name='NXT 프리마켓 끝(08:50) 묶음 등락')
    # 15:40판: 마감 직전 선물 괴리·종가 단일가 움직임·막판 40분 등락을 시험했으나(183일) 방향 예측력이 없어(−0.3~−2.9%) 폭만 맞춘다(20일 평균 하루 폭 + 오늘 하루 폭)
    S['1540_am'] = dict(board='b1540', y='am', mu=[], sc=['park', 'rng_d'], vol=['park'], need=['rng_d', 'fpost'], ovars=ovars('1540', False), name='저녁(20:00) 묶음 등락(오늘 종가 대비)')
    b = ['park', 'rng_d']; n2 = ['am', 'n20']
    o2 = ovars('1540')                                          # 20:10판은 그날 옵션 마감(15:40 직전)까지의 값을 쓴다
    S['2010_pm50'] = dict(board='b2010', y='n_pm50', mu=n2, sc=b, vol=['park'], need=n2, ovars=o2, name='다음 날 NXT 프리마켓 끝(08:50) 묶음 등락')
    S['2010_gap'] = dict(board='b2010', y='n_gap', mu=n2, sc=b, vol=['park'], need=n2, ovars=o2, name='다음 날 정규장 시가 갭(현물)')
    for k_, nm in (('S_up', '현물 고가'), ('S_dn', '현물 저가'), ('F_up', '선물 고가'), ('F_dn', '선물 저가')):
        S['2010_' + k_] = dict(board='b2010', y='n_' + k_, mu=n2, sc=b, vol=['park'], need=n2, ovars=o2, name=f'다음 날 {nm}(오늘 종가 대비)')
    return S


# ------------------------------------------------------------------ 특징표
def rd_bars(bars, kind):
    fs = sorted(glob.glob(os.path.join(bars, kind, '*.csv.gz')))
    if not fs: return pd.DataFrame(columns=['date', 'code', 'time', 'o', 'h', 'l', 'c', 'v'])
    return pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in fs], ignore_index=True).sort_values(['date', 'code', 'time'])


def basket():
    b = json.load(open(os.path.join(ROOT, 'reach', 'basket.json'), encoding='utf-8'))['stocks']
    return {s['code']: s['w'] for s in b}


def wavg(vals, W, min_w=0.6):
    """vals: {code: 값}. 값이 있는 종목 가중치 합이 min_w 미만이면 None"""
    ok = {c: v for c, v in vals.items() if v is not None and not np.isnan(v) and abs(v) < 15}
    w = sum(W[c] for c in ok)
    return (sum(W[c] * v for c, v in ok.items()) / w) if w >= min_w else np.nan


def parts(name):
    fs = sorted(glob.glob(os.path.join(ROOT, 'data', 'after_market', name, '*.csv.gz'))) + [f for f in [os.path.join(ROOT, 'data', 'after_market', name + '.csv.gz')] if os.path.exists(f)]
    return pd.concat([pd.read_csv(f, dtype={'code': str}) for f in fs], ignore_index=True) if fs else pd.DataFrame()


def _mins(t):
    t = str(t).replace(':', '').zfill(6); return int(t[:2]) * 60 + int(t[2:4])


def nth_wd(y, m, wd, n):
    d = date(y, m, 1); d += timedelta(days=(wd - d.weekday()) % 7); return d + timedelta(days=7 * (n - 1))


def exp_date(kind, s):
    """만기 표기 → 날짜. 월물 '202612'(둘째 목요일), 위클리 '2612W1'(그달 n번째 목요일·월요일). 휴일로 미뤄진 만기는 따지지 않는다"""
    try:
        s = str(s).strip()
        if kind == 'om': return nth_wd(int(s[:4]), int(s[4:6]), 3, 2)
        return nth_wd(2000 + int(s[:2]), int(s[2:4]), 3 if kind == 'owt' else 0, int(s.split('W')[1]))
    except Exception: return None


def wk_exp(deriv):
    """(날짜, 종류) → 위클리 만기일. reach/bars.py 가 받은 것과 같게 그날 상장 중 가장 먼 만기(그날 만기인 것이 같이 있으면 다음 것)"""
    E = {}
    for kind, fn in (('owt', 'opt_chainwt_daily.csv.gz'), ('owm', 'opt_chainwm_daily.csv.gz')):
        p = os.path.join(deriv, fn)
        if not os.path.exists(p): continue
        w = pd.read_csv(p, dtype=str, usecols=['날짜', 'ISU_CD', 'exp']); w = w[w.ISU_CD.str[3].isin(['B', 'C'])]
        for d, g in w.groupby('날짜'):
            e = max(g['exp'].dropna()) if g['exp'].notna().any() else None
            if e: E[(d, kind)] = exp_date(kind, e.split()[-1])
    return E


def opt_x(df, t, S, d):
    """df: 종목마다 그 시각 직전 값(kind, cp, K, exp, tl=마지막 체결 분, px, vol=장 시작부터 누적 거래량). S: 그 시각 코스피200. d: 날짜.
    반환: opcr = log(풋 거래량/콜 거래량, 지수 ±1% 안 행사가), oimd = 월물 등가격 프리미엄으로 본 하루 내재 변동(%), oimw = 가장 가까운 위클리(만기 0.25일 넘게 남은 것)의 같은 값,
          oskew = log(등가격 −3칸 풋 / +3칸 콜) 월물"""
    out = dict(opcr=np.nan, oimd=np.nan, oimw=np.nan, oskew=np.nan)
    if df is None or not len(df) or S is None or not np.isfinite(S) or S <= 0: return out
    tm = _mins(t); bd = df[(df.K >= S * 0.99) & (df.K <= S * 1.01)]          # 콜/풋 거래량은 그 시각 지수 ±1% 안 행사가만(받은 행사가가 양쪽에 다 있을 때)
    if len(bd) and df.K.min() <= S * 0.992 and df.K.max() >= S * 1.008:
        vc = float(bd.loc[bd.cp == 'C', 'vol'].sum()); vp = float(bd.loc[bd.cp == 'P', 'vol'].sum())
        if vc + vp >= 50: out['opcr'] = float(np.log((vp + 10) / (vc + 10)))
    im = {}
    for kind, g in df[(df.px > 0) & (tm - df.tl <= 45)].groupby('kind'):
        e = g.exp.iloc[0]
        if e is None or (isinstance(e, float) and np.isnan(e)) or e < d: continue
        c = g[g.cp == 'C'].groupby('K').px.last(); p = g[g.cp == 'P'].groupby('K').px.last(); ks = sorted(set(c.index) & set(p.index))
        if not ks: continue
        K0 = min(ks, key=lambda k: abs(k - S))
        if abs(K0 - S) / S > 0.006: continue                                    # 등가격에서 너무 먼 것뿐이면 버림
        close = 15 * 60 + (20 if e == d else 45)
        tau = max(close - tm, 0) / 390 + (float(np.busday_count(d + timedelta(days=1), e + timedelta(days=1))) if e > d else 0.0)
        if tau < 0.25: continue
        im[kind] = (100 * (c[K0] + p[K0]) / (0.8 * S * np.sqrt(tau)), tau)
        if kind == 'om':
            kk = sorted(set(g.K)); st = float(np.median(np.diff(kk))) if len(kk) > 2 else 2.5; kp, kc = K0 - 3 * st, K0 + 3 * st
            if kp in p.index and kc in c.index and p[kp] > 0 and c[kc] > 0: out['oskew'] = float(np.log(p[kp] / c[kc]))
    if 'om' in im: out['oimd'] = float(im['om'][0])
    w = [v for k_, v in im.items() if k_ != 'om']
    if w: out['oimw'] = float(min(w, key=lambda v: v[1])[0])
    return out


def bar_snap(G, t6):
    """G: 그날 옵션 1분봉(종류·만기 칸 포함) → 종목마다 t6 직전 값"""
    x = G[G.time < t6]
    if not len(x): return None
    a = x.groupby('code', sort=False).agg(kind=('kind', 'last'), cp=('cp', 'last'), K=('K', 'last'), exp=('exp', 'last'), px=('c', 'last'), tl=('time', 'last'), vol=('v', 'sum')).reset_index()
    a['tl'] = a.tl.map(_mins); return a


def opt_bars(bars, deriv):
    """날짜 → 그날 옵션 1분봉(월물·위클리 목·월) + 만기일"""
    E = wk_exp(deriv) if deriv else {}; parts_ = []
    for kx in ('om', 'owt', 'owm', 'omx', 'owtx', 'owmx'):                 # x = 그날 범위 안 나머지 행사가(reach/bars.py)
        b = rd_bars(bars, kx); kind = kx.rstrip('x')
        if not len(b): continue
        b = b.copy(); b['kind'] = kind
        if kind == 'om': b['exp'] = b.code.map(lambda c: exp_date('om', f'{2020 + int(c[3])}{c[4:6]}') if len(c) >= 6 and c[3].isdigit() else None)
        else: b['exp'] = [E.get((d, kind)) for d in b.date]
        parts_.append(b)
    if not parts_: return {}
    B = pd.concat(parts_, ignore_index=True); B['K'] = pd.to_numeric(B['K'], errors='coerce')
    return {d: g for d, g in B.groupby('date')}


def etf_k(e, Dd, K_prev=None):
    """지수 ÷ KODEX200 환산 비율(그날 하나)과 '15:30 봉이 있는지'.
    2026-12-24 고침. 전에는 종가 비율(지수 종가 ÷ ETF 15:30 종가) 하나만 썼고, 그날 받은 1분봉에 15:30 봉이 없는 날(12/01~, 15:19 까지만 옴)은
    '마지막으로 구한 비율'을 그대로 썼다. 그 마지막 비율이 하필 종가 단일가가 크게 어긋난 날(11/30)의 것이어서 12월 내내 장중 값이 실제 지수보다 +0.5~0.6%p 높게
    환산됐다(1초 지수 기록과 대조: 12/03~12/23 매일 +0.47~0.64%p → 고친 뒤 −0.07~+0.05%p).
    이제는 그날 값 세 개의 가운데 값: ① 종가 비율(15:30 봉이 있을 때) ② 지수 고가 ÷ ETF 장중(15:20 전) 고가 ③ 지수 저가 ÷ ETF 장중 저가.
    지수 고가(저가)가 종가에서 난 날은 그 값이 종가 단일가의 것이라 ETF 장중 값과 짝이 아니므로 ②(③)를 뺀다. 그날 값이 셋이 안 되면(15:30 봉 없음·고가나 저가가
    종가에서 남) 직전 거래일 비율을 더해 가운데 값을 잡는다 — 한 값이 튀어도(종가 단일가 어긋남·분배락 다음 날의 직전 비율) 나머지가 잡는다.
    확인: 15:30 봉이 있는 245일에서 장 초반 5분 고가·저가가 그날 고가·저가를 벗어나는 크기의 합이 종가 비율만 쓸 때 7.2 → 4.2(%p), 12월 17일은 2.7 → 0.15."""
    full = e.time.iloc[-1] >= '153000' and pd.notna(Dd['c'])
    c = [Dd['c'] / e.c.iloc[-1]] if full else []
    x = e[e.time < '152000']
    if len(x) and pd.notna(Dd['c']) and pd.notna(Dd.get('h')) and pd.notna(Dd.get('l')) and x.h.max() > 0 and x.l.min() > 0:
        if abs(Dd['h'] / Dd['c'] - 1) > 1e-4: c.append(Dd['h'] / x.h.max())
        if abs(Dd['l'] / Dd['c'] - 1) > 1e-4: c.append(Dd['l'] / x.l.min())
    if len(c) < 3 and K_prev: c.append(K_prev)
    return (float(np.median(c)) if c else np.nan), full


def table(bars, D, deriv=None):
    W = basket(); idx = list(D.index); pos = {d: i for i, d in enumerate(idx)}
    fut, etf, n20, nxp = (rd_bars(bars, k) for k in ('fut', 'etf', 'n20', 'nxp'))
    FG = {d: g for d, g in fut.groupby('date')}; EG = {d: g for d, g in etf.groupby('date')}; NG = {d: g for d, g in n20.groupby('date')}
    OG = opt_bars(bars, deriv)
    # 2026-12-08 업그레이드 요청 U-1208-1: 분기 만기일 저녁장은 다음 분기물이라, 그 월물의 주간 끝 값(reach-bars 가지 bars/futn)을 야간 등락의 기준으로 쓴다
    futn = rd_bars(bars, 'futn'); XB = {kx: float(gx.c.iloc[-1]) for kx, gx in futn[futn.time <= '154500'].groupby(['date', 'code'])} if len(futn) else {}
    kc = parts('krx_close'); kc = kc[kc.code.isin(W)] if len(kc) else kc
    kc['close'] = pd.to_numeric(kc['close'], errors='coerce') if len(kc) else None
    KC = {d: dict(zip(g.code, g.close)) for d, g in kc.groupby('date')} if len(kc) else {}
    eod = parts('nxt_stock_eod'); eod = eod[eod.code.isin(W)] if len(eod) else eod
    AM = {}
    if len(eod):
        eod['last_prc'] = pd.to_numeric(eod['last_prc'], errors='coerce')
        for d, g in eod.groupby('date'):
            k_ = KC.get(d, {}); AM[d] = wavg({c: 100 * (p / k_[c] - 1) for c, p in zip(g.code, g.last_prc) if c in k_ and k_[c] and k_[c] > 0 and p and p > 0}, W)
    PM = {}                                                  # 날짜 → (08:10, 08:50) 묶음 등락(전날 KRX 종가 대비 %)
    for d, g in nxp.groupby('date'):
        if d not in pos and d <= idx[-1]: continue
        p = idx[pos[d] - 1] if d in pos else idx[-1]; k_ = KC.get(p, {}); a, b = {}, {}
        for c, x in g.groupby('code'):
            if c not in k_ or not k_[c] or k_[c] <= 0: continue
            x1 = x[x.time < '081000']; x2 = x[x.time < '085000']
            if len(x1): a[c] = 100 * (x1.c.iloc[-1] / k_[c] - 1)
            if len(x2): b[c] = 100 * (x2.c.iloc[-1] / k_[c] - 1)
        PM[d] = (wavg(a, W), wavg(b, W))
    basis = 100 * (D['fc'] / D['c'] - 1); b5 = basis.rolling(5, min_periods=3).mean()
    K_last = None
    days = sorted((set(FG) | set(EG) | set(PM) | set(NG) | set(AM)) & set(pos)); rows = []
    for d in days:
        i = pos[d]
        if i == 0: continue
        p = idx[i - 1]; Dd, Dp = D.loc[d], D.loc[p]
        r = dict(date=d, park=Dp['park20'], fpark=Dp['fpark20'], rv=Dp['rv20'], night=Dp['night'], us_on=Dp['us_on'], vix_on=Dp['vix_on'], own_p=Dp['own'], own_d=Dd['own'],
                 gap=Dp['S_gap'], S_up=Dp['S_up_c'], S_dn=Dp['S_dn_c'], F_up=Dp['F_up_c'], F_dn=Dp['F_dn_c'],
                 n_gap=Dd['S_gap'], n_S_up=Dd['S_up_c'], n_S_dn=Dd['S_dn_c'], n_F_up=Dd['F_up_c'], n_F_dn=Dd['F_dn_c'])
        r['abs_night'] = abs(r['night']) if pd.notna(r['night']) else np.nan; r['abs_own'] = abs(r['own_d']) if pd.notna(r['own_d']) else np.nan
        r['rng_d'] = 100 * (Dd['h'] - Dd['l']) / Dd['c'] if pd.notna(Dd['c']) else np.nan
        for c in DCOL: r[c] = Dp.get(c, np.nan)                         # 전날 장 마감 뒤 알 수 있는 일별 파생 자료(KRX)
        pm = PM.get(d, (np.nan, np.nan)); r['pm10'], r['pm50'] = pm; r['abs_pm10'] = abs(pm[0]) if pd.notna(pm[0]) else np.nan
        d2 = idx[i + 1] if i + 1 < len(idx) else None
        nx_ = sorted(x for x in PM if x > d); d2 = d2 or (nx_[0] if nx_ else None)
        r['n_pm50'] = PM.get(d2, (np.nan, np.nan))[1] if d2 else np.nan
        r['am'] = AM.get(d, np.nan)
        c_d, o_d, c_p = Dd['c'], Dd['o'], Dp['c']; fprev = Dd['fprev'] if pd.notna(Dd.get('fprev')) else Dp['fc']
        e = EG.get(d); f = FG.get(d); k_ = np.nan
        if e is not None and len(e) > 300 and e.time.iloc[-1] >= '151500' and pd.notna(c_d):
            # 2026-12-13: 12/01부터 그날 받은 KODEX200 1분봉에 종가 단일가(15:30) 봉이 빠져 있어 그 날들이 통째로 학습에서 빠졌다 → 15:30 봉은 지수 종가로 만들어 붙인다.
            # 2026-12-24: 환산 비율은 etf_k(그날 고가·저가·종가 비율의 가운데 값) — 전에는 11/30 비율을 그대로 써 12월 장중 값이 +0.5~0.6%p 높았다.
            kk, full = etf_k(e, Dd, K_last)
            if pd.notna(kk):
                k_ = kk; K_last = k_
                if not full: e = pd.concat([e, pd.DataFrame([dict(date=d, code=e.code.iloc[-1], time='153000', o=c_d / k_, h=c_d / k_, l=c_d / k_, c=c_d / k_, v=0)])], ignore_index=True)
        f_ok = f is not None and len(f) > 300 and f.time.iloc[-1] >= '153000'
        for T in TS:
            t6 = T + '00'; nowS = np.nan
            if pd.notna(k_):
                bf, af = e[e.time < t6], e[e.time >= t6]
                if len(bf) >= 5 and len(af) >= 5:
                    nowS = bf.c.iloc[-1] * k_; hi, lo = max(bf.h.max() * k_, nowS), min(bf.l.min() * k_, nowS); P = f'{T}_S_'
                    r.update({P + 'rc0': 100 * (nowS / c_p - 1), P + 'ro': 100 * (nowS / o_d - 1), P + 'hi': 100 * (hi / nowS - 1), P + 'lo': 100 * (lo / nowS - 1),
                              P + 'rng': 100 * (hi - lo) / nowS, P + 'pos': (nowS - lo) / (hi - lo) if hi > lo else 0.5,
                              P + 'ru': 100 * (af.h.max() * k_ / nowS - 1), P + 'rd': 100 * (af.l.min() * k_ / nowS - 1), P + 'cl': 100 * (c_d / nowS - 1)})
            if f_ok:
                bf, af = f[f.time < t6], f[f.time >= t6]
                if len(bf) >= 5 and len(af) >= 5:
                    nowF = bf.c.iloc[-1]; hi, lo = bf.h.max(), bf.l.min(); P = f'{T}_F_'
                    r.update({P + 'rc0': 100 * (nowF / fprev - 1), P + 'ro': 100 * (nowF / f.o.iloc[0] - 1), P + 'hi': 100 * (hi / nowF - 1), P + 'lo': 100 * (lo / nowF - 1),
                              P + 'rng': 100 * (hi - lo) / nowF, P + 'pos': (nowF - lo) / (hi - lo) if hi > lo else 0.5,
                              P + 'ru': 100 * (af.h.max() / nowF - 1), P + 'rd': 100 * (af.l.min() / nowF - 1), P + 'cl': 100 * (f.c.iloc[-1] / nowF - 1)})
                    if pd.notna(nowS): r[T + '_bdev'] = 100 * (nowF / nowS - 1) - b5.loc[p]
            og = OG.get(d)
            if og is not None and pd.notna(nowS):
                dd = date.fromisoformat(d); ox = opt_x(bar_snap(og, t6), t6, nowS, dd)
                for c_, v_ in ox.items(): r[f'{T}_{c_}'] = v_
                o9 = opt_x(bar_snap(og, '093000'), '093000', e[e.time < '093000'].c.iloc[-1] * k_ if pd.notna(k_) and (e.time < '093000').any() else nowS, dd)
                r[f'{T}_odimd'] = ox['oimd'] - o9['oimd'] if pd.notna(ox['oimd']) and pd.notna(o9['oimd']) else np.nan
        if pd.notna(k_):
            x = e[e.time < '152000']
            if len(x): r['auc'] = 100 * (c_d / (x.c.iloc[-1] * k_) - 1)       # 종가 단일가(15:20~15:30) 동안의 움직임
        og = OG.get(d)
        if og is not None and pd.notna(c_d):                         # 15:40판·20:10판: 그날 옵션 15:40 직전까지(현물 = 종가)
            dd = date.fromisoformat(d); ox = opt_x(bar_snap(og, '154000'), '154000', c_d, dd)
            for c_, v_ in ox.items(): r[f'1540_{c_}'] = v_
            s9 = e[e.time < '093000'].c.iloc[-1] * k_ if (pd.notna(k_) and e is not None and (e.time < '093000').any()) else c_d
            o9 = opt_x(bar_snap(og, '093000'), '093000', s9, dd)
            r['1540_odimd'] = ox['oimd'] - o9['oimd'] if pd.notna(ox['oimd']) and pd.notna(o9['oimd']) else np.nan
        if f_ok and pd.notna(c_d):
            x = f[f.time < '153500']
            if len(x): r['fpost'] = 100 * (x.c.iloc[-1] / c_d - 1) - b5.loc[p]
        g = NG.get(d)
        if g is not None and pd.notna(Dd['fc']):
            x = g[g.time <= '200500']
            if len(x) and x.time.iloc[-1] >= '195000':
                nb_ = XB.get((d, x.code.iloc[-1])) if (f is not None and len(f) and x.code.iloc[-1] != f.code.iloc[-1]) else Dd['fc']   # U-1208-1: 야간 월물이 주간 월물과 다르면(만기일) 같은 월물의 주간 끝 값
                if nb_: r['n20'] = 100 * (x.c.iloc[-1] / nb_ - 1)
        r['abs_n20'] = abs(r['n20']) if pd.notna(r.get('n20', np.nan)) else np.nan
        if pd.notna(k_) and e is not None: r['_chk_hi'] = 100 * (e.h.max() * k_ / Dd['h'] - 1); r['_chk_lo'] = 100 * (e.l.min() * k_ / Dd['l'] - 1)
        rows.append(r)
    T_ = pd.DataFrame(rows).set_index('date').sort_index()
    for c in T_.columns:                                       # 값이 0 등으로 잘못 들어온 날
        if c.endswith(('ru', 'rd', 'cl')) or c in ('pm10', 'pm50', 'n_pm50', 'am', 'n20', 'fpost'): T_.loc[T_[c].abs() > 20, c] = np.nan
    return T_, float(b5.dropna().iloc[-1]) if b5.notna().any() else 0.0


# ------------------------------------------------------------------ 검증
def rows_for(T, sp):
    """목표와 꼭 있어야 하는 입력(need)이 모두 있는 날만"""
    m = T[sp['y']].notna()
    for c in sp.get('need', []): m &= T[c].notna() if c in T else False
    return T[m]


def brier(P, y, thr): return ((P - (y[:, None] >= thr[None, :])) ** 2).mean(1)


def keep_used(key, raw, best, prev):
    """쓰던 변형(prev — 앞 학습의 use)을 그대로 둘지 → (쓸 변형, 버팀 폭 덕에 남았는지). raw = {변형: (개선 %, p)}"""
    if key not in HOLD or prev not in raw or prev == best: return best, False
    ig, p = raw[prev]
    if ig >= 3 and p < HOLD[key] and not (best and raw[best][0] > ig): return prev, True
    return best, False


def evaluate(T, key, sp, start=100, step=5, prev=None):
    df = rows_for(T, sp); y = df[sp['y']].to_numpy(float); n = len(df)
    if n < start + 40: return dict(key=key, board=sp['board'], name=sp['name'], n=n, n_test=0, grade='자료 부족', note=f'학습 100일 + 시험 40일이 안 됨({n}일)')
    thr = np.quantile(y, np.linspace(0.05, 0.95, 19)); Pv = np.full((n, len(thr)), np.nan); Pc = Pv.copy()
    Pm, lo, hi = walkp(df, y, thr, sp['mu'], sp['sc'], start, step)
    for i in range(start, n, step):
        tr, te = df.iloc[:i], df.iloc[i:i + step]; ytr = y[:i]
        v = LS([], sp['vol']).fit(tr, ytr); Pv[i:i + step] = v.sf(te, thr); Pc[i:i + step] = (ytr[:, None] >= thr[None, :]).mean(0)
    ok = ~np.isnan(Pm[:, 0]); Bm, Bv, Bc = brier(Pm[ok], y[ok], thr), brier(Pv[ok], y[ok], thr), brier(Pc[ok], y[ok], thr)
    base_v = Bv.mean() <= Bc.mean(); Bb = Bv if base_v else Bc; d = Bm - Bb; r = block_ci(d, B=1000, L=5) / Bb.mean()
    imp = float(-d.mean() / Bb.mean() * 100); p = float(np.mean(r >= 0)); cover = float(np.mean((y[ok] >= lo[ok]) & (y[ok] <= hi[ok])) * 100)
    grade = '관찰 · 비교 대상보다 나음' if (imp >= 3 and p < 0.05) else ('관찰 · 차이 뚜렷하지 않음' if imp > 0 else '관찰 · 비교 대상보다 못함(참고만)')
    out = dict(key=key, board=sp['board'], name=sp['name'], n=n, n_test=int(ok.sum()), first=df.index[0], last=df.index[-1], base='변동성만' if base_v else '지난 분포',
               imp=round(imp, 1), p=round(p, 3), ci90=[round(float(-np.percentile(r, 95) * 100), 1), round(float(-np.percentile(r, 5) * 100), 1)], cover=round(cover, 1), grade=grade)
    # 변형(일별 파생 자료 묶음): 같은 날·같은 칸에서 기본 꼴과 짝지어 비교
    tried = {}; best = None; BG = {}; raw = {}
    for vn, (am, asc) in (sp.get('vars') or {}).items():
        Pg, lo_g, hi_g = walkp(df, y, thr, sp['mu'] + am, sp['sc'] + asc, start, step); Bg = brier(Pg[ok], y[ok], thr); BG[vn] = Bg
        dg = Bg - Bm; rg = block_ci(dg, B=1000, L=5) / Bm.mean(); ig = float(-dg.mean() / Bm.mean() * 100); pg = float(np.mean(rg >= 0))
        raw[vn] = (ig, pg); tried[vn] = dict(imp=round(ig, 1), p=round(pg, 3), cover=round(float(np.mean((y[ok] >= lo_g[ok]) & (y[ok] <= hi_g[ok])) * 100), 1))
        if ig >= 3 and pg < 0.05 and (best is None or ig > tried[best]['imp']): best = vn
    best, held = keep_used(key, raw, best, prev); out.update(vars=tried, use=best, **({'held': True} if held else {}))
    if best:                                                      # 쓰게 된 꼴로 비교 대상 대비 개선·p·등급을 다시 매긴다
        Bx = BG[best]; dx = Bx - Bb; rx = block_ci(dx, B=1000, L=5) / Bb.mean(); ix = float(-dx.mean() / Bb.mean() * 100); px = float(np.mean(rx >= 0))
        out.update(imp_base=out['imp'], p_base=out['p'], imp=round(ix, 1), p=round(px, 3), cover=tried[best]['cover'],
                   ci90=[round(float(-np.percentile(rx, 95) * 100), 1), round(float(-np.percentile(rx, 5) * 100), 1)])
        g0 = '관찰 · 비교 대상보다 나음' if (ix >= 3 and px < 0.05) else ('관찰 · 차이 뚜렷하지 않음' if ix > 0 else '관찰 · 비교 대상보다 못함(참고만)')
        out['grade'] = g0 + f' · {VLABEL.get(best, best)} 더한 꼴 사용(기본 꼴보다 {tried[best]["imp"]}%, p {tried[best]["p"]}{" — 쓰던 꼴 유지: p<" + str(HOLD[key]) if held else ""})'
    return out


def walkp(df, y, thr, mu, sc, start, step):
    n = len(df); P = np.full((n, len(thr)), np.nan); lo = np.full(n, np.nan); hi = lo.copy()
    for i in range(start, n, step):
        tr, te = df.iloc[:i], df.iloc[i:i + step]; m = LS(mu, sc).fit(tr, y[:i])
        P[i:i + step] = m.sf(te, thr); lo[i:i + step] = m.q(te, 0.1); hi[i:i + step] = m.q(te, 0.9)
    return P, lo, hi


def fit(bars, deriv):
    D = load(deriv); T, b5 = table(bars, D, deriv); S = specs(); models, ev = {}, []
    try: U0 = {k: m.get('use') for k, m in (json.load(open(PARAMS)).get('models') or {}).items()}      # 앞 학습이 쓰던 변형(버팀 폭 — HOLD)
    except Exception: U0 = {}
    oc = [c for c in T.columns if any(c.endswith('_' + x) for x in OCOLS)]
    if oc: print('옵션 특징 있는 날', {c: int(T[c].notna().sum()) for c in oc if c.startswith(('1300', '1540'))}, flush=True)
    print('특징표', T.index[0], '~', T.index[-1], len(T), '일 · 지수 환산 점검(고가/저가 오차 중앙값 %)', round(float(T['_chk_hi'].abs().median()), 3), round(float(T['_chk_lo'].abs().median()), 3), flush=True)
    for key, sp in S.items():
        if sp['y'] not in T: print(key, '목표 없음'); continue
        df = rows_for(T, sp)
        if len(df) < 60: print(key, '자료 부족', len(df)); ev.append(dict(key=key, board=sp['board'], name=sp['name'], n=len(df), n_test=0, grade='자료 부족')); continue
        V = {**VARS, **sp.get('ovars', {})}; sp = dict(sp, vars=V); e = evaluate(T, key, sp, prev=U0.get(key)); ev.append(e); mu, sc = sp['mu'], sp['sc']
        if e.get('use'): mu, sc = mu + V[e['use']][0], sc + V[e['use']][1]
        models[key] = dict(LS(mu, sc).fit(df, df[sp['y']].to_numpy(float)).params(), use=e.get('use'))
        print(f"{LABEL[sp['board']]} {sp['name']}: {e.get('n')}일 · 개선 {e.get('imp')}% (p {e.get('p')}) · 10~90% 범위 적중 {e.get('cover')}% · {e['grade']} · 변형 {e.get('vars')}", flush=True)
    now = pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M KST'); last = D.iloc[-1]
    os.makedirs(os.path.dirname(PARAMS), exist_ok=True); os.makedirs(OUT, exist_ok=True)
    json.dump(dict(fitted=now, last=D.index[-1], n=len(T), basis5=b5, models=models,
                   daily=dict(date=D.index[-1], park=r4(last['park20']), fpark=r4(last['fpark20']), own=r4(last['own']), c=r4(last['c']), fc=r4(last['fc']), h=r4(last['h']), l=r4(last['l']))), open(PARAMS, 'w'))
    json.dump(dict(meta=dict(built=now, data=[T.index[0], T.index[-1]], n=len(T), grade=GRADE,
                             rule='걷기 전진(처음 100일 학습 뒤 5일씩 앞으로). 점수 = 목표값 5~95% 분위 19칸의 평균 Brier. 비교 대상 = 지난 분포·변동성만 쓴 모형 중 나은 쪽. p = 블록 부트스트랩.'), results=ev),
              open(os.path.join(OUT, 'eval_intra.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    T.round(4).to_csv(os.path.join(ROOT, 'reach', 'out', 'intra_table.csv'))
    print('저장 완료', len(models), '개 모형', flush=True)


# ------------------------------------------------------------------ 실시간 계산
def _params():
    return json.load(open(PARAMS))


def _pre():
    try: return json.load(open(os.path.join(OUT, 'pre.json'), encoding='utf-8'))
    except Exception: return {}


def _m(P, key): return LS.load(P['models'][key]) if key in P['models'] else None


def _dist(m, row, name, note=None, zero_label='오를 확률(0% 넘을)'):
    if m is None: return None
    q = [r4(m.q(row, qq)[0]) for qq in QS]
    return dict(name=name, q10=q[0], q50=q[1], q90=q[2], p_label=zero_label, p=round(float(m.sf(row, [0.0])[0][0]) * 100, 1), note=note)


def _lad(m, row, side):
    """목표가 '기준 대비 %' 그대로인 사다리(06:50판과 같은 꼴)"""
    if m is None: return None
    p = m.sf(row, LEVELS)[0] if side == 'up' else 1 - m.sf(row, -LEVELS)[0]
    return dict(p=[round(float(v) * 100, 1) for v in p], q={str(qq): r4(m.q(row, qq)[0]) for qq in QS}, seen=None, foreign=False)


def _rem(mu_, md_, row, now, ref, hi, lo):
    """남은 장 분포(지금 대비)를 '기준점 대비 하루 고가·저가' 사다리로 바꾼다. 이미 닿은 칸은 100%"""
    if mu_ is None or md_ is None or not ref or not now: return None, None
    up_px = ref * (1 + LEVELS / 100); dn_px = ref * (1 - LEVELS / 100)
    pu = np.where(hi >= up_px - 1e-9, 1.0, mu_.sf(row, 100 * (up_px / now - 1))[0])
    pd_ = np.where(lo <= dn_px + 1e-9, 1.0, 1 - md_.sf(row, 100 * (dn_px / now - 1))[0])
    qu = {str(qq): r4(max(100 * (hi / ref - 1), 100 * ((1 + mu_.q(row, qq)[0] / 100) * now / ref - 1))) for qq in QS}
    qd = {str(qq): r4(min(100 * (lo / ref - 1), 100 * ((1 + md_.q(row, qq)[0] / 100) * now / ref - 1))) for qq in QS}
    return (dict(p=[round(float(v) * 100, 1) for v in pu], q=qu, seen=r4(100 * (hi / ref - 1)), foreign=False),
            dict(p=[round(float(v) * 100, 1) for v in pd_], q=qd, seen=r4(100 * (lo / ref - 1)), foreign=False))


def live_opt(t6, S, d=None):
    """오늘 장중 수집 파일(intraday-flow 의 YYYY-MM-DD_opt.csv, 60초마다 등가격 ±5)에서 그 시각 직전 옵션 특징. (값 dict, 상태 문구)"""
    d = d or kst_now().date(); out = {c: np.nan for c in OCOLS}
    p = os.path.join(os.environ.get('REACH_FLOW_DIR', os.path.join(ROOT, '_flow')), 'flow', d.isoformat()[:7], f'{d.isoformat()}_opt.csv')
    if not os.path.exists(p): return out, '옵션 장중 수집 파일이 없어 옵션 값은 과거 중앙값으로 대신'
    try:
        q = pd.read_csv(p, dtype={'code': str, 'ts': str}); ec = 'exp' if 'exp' in q else 'delta'
        q['K'] = pd.to_numeric(q['K'], errors='coerce'); q['px'] = pd.to_numeric(q['cur'], errors='coerce'); q['vol'] = pd.to_numeric(q['vol'], errors='coerce').fillna(0); q['tl'] = q.ts.map(_mins)
        def ex(kind, code, s_):
            if isinstance(s_, str) and s_.strip(): return exp_date(kind, s_)
            if kind == 'om' and len(code) >= 6 and code[3].isdigit(): return exp_date('om', f'{2020 + int(code[3])}{code[4:6]}')
            wd = 3 if kind == 'owt' else 0; return d + timedelta(days=(wd - d.weekday()) % 7)      # 만기 칸이 비었던 12/01 오전분: 가장 가까운 목·월요일
        q['exp'] = [ex(k_, c_, s_) for k_, c_, s_ in zip(q.kind, q.code, q[ec] if ec in q else [None] * len(q))]
        def snap(tt):
            x = q[q.ts.str.replace(':', '') < tt]
            return x.groupby('code', sort=False).agg(kind=('kind', 'last'), cp=('cp', 'last'), K=('K', 'last'), exp=('exp', 'last'), px=('px', 'last'), tl=('tl', 'last'), vol=('vol', 'last')).reset_index() if len(x) else None
        S9 = S                                                                  # 09:30 지수: 같은 날 기본 수집 파일(5초)의 k200
        try:
            b = pd.read_csv(p.replace('_opt.csv', '.csv'), usecols=['ts', 'k200'], dtype={'ts': str}); b = b[(b.ts < '09:30:00') & (pd.to_numeric(b.k200, errors='coerce') > 0)]
            if len(b): S9 = float(b.k200.iloc[-1])
        except Exception: pass
        ox = opt_x(snap(t6), t6, S, d); o9 = opt_x(snap('093000'), '093000', S9, d) if t6 > '093000' else {'oimd': np.nan}
        ox['odimd'] = ox['oimd'] - o9['oimd'] if np.isfinite(ox['oimd']) and np.isfinite(o9['oimd']) else np.nan
        return ox, None
    except Exception as e:
        return out, f'옵션 값 계산 실패({repr(e)[:60]}) — 과거 중앙값으로 대신'


def _uses(P, keys, pref):
    """이 판 모형들이 쓰는 입력 중 pref 로 시작하거나 DCOL 인 것"""
    u = set()
    for k_ in keys:
        m = (P.get('models') or {}).get(k_) or {}
        for c in m.get('mu', []) + m.get('sc', []):
            if c in DCOL or any(c == f'{pref}_{x}' for x in OCOLS): u.add(c)
    return u


def _save(key, res, log=True):
    os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, key + '.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    if log and not any('시험' in x for x in res['status']):
        d = os.path.join(OUT, 'log'); os.makedirs(d, exist_ok=True)
        keep = {k: res[k] for k in ('kind', 'label', 'built', 'asof', 'for_date', 'status', 'ref_price', 'ladders', 'extra') if k in res}
        keep['ladders'] = {k: dict(q=v['q'], seen=v.get('seen'), p_rep={'0.5': v['p'][4], '1.0': v['p'][9], '1.5': v['p'][14], '2.0': v['p'][19], '3.0': v['p'][29]}) for k, v in keep.get('ladders', {}).items()}   # 기록은 가볍게(대표 칸만)
        json.dump(keep, open(os.path.join(d, f"{res['for_date']}_{key}.json"), 'w', encoding='utf-8'), ensure_ascii=False)
    print(res['label'], '저장', res['for_date'], '· 상태', res['status'] or '정상', flush=True)
    _redraw()
    return res


def _redraw():
    """예측 그래프(08:00~20:00 경로, reach/path.py)를 새 판에 맞춰 다시 그린다(2026-12-13). 실패해도 판 계산에는 영향이 없다."""
    try:
        from reach import path as _path; _path.draw()
    except Exception as e: print('예측 그래프 다시 그리기 실패(판 계산에는 영향 없음)', type(e).__name__, str(e)[:80], flush=True)


def _base(key, asof, st, P):
    n = kst_now()
    return dict(kind=key, label=LABEL[key], built=n.strftime('%Y-%m-%d %H:%M KST'), asof=asof or n.strftime('%Y-%m-%d %H:%M'), for_date=n.date().isoformat(), status=st, grade=GRADE,
                levels=[float(x) for x in LEVELS], params_fitted=P.get('fitted'))


def _daily(P, st, today):
    """전날까지의 일별 값(20일 평균 하루 폭 등): 오늘 06:50판에 있으면 그것, 없으면 학습 때 값"""
    pre = _pre(); F = pre.get('features') or {}
    if pre.get('for_date') == today and F.get('park20') is not None:
        return dict(park=F.get('park20'), fpark=F.get('fpark20'), night=F.get('night'), us_on=F.get('us_on'), vix_on=F.get('vix_on'), c=F.get('c'), fc=F.get('fc'), **{c: F.get(c) for c in DCOL})
    st.append(f"06:50판이 오늘 것이 아님({pre.get('for_date')}) — 일별 값은 모형 학습 때({(P.get('daily') or {}).get('date')}) 것으로 계산")
    d = P.get('daily') or {}
    return dict(park=d.get('park'), fpark=d.get('fpark'), night=None, us_on=None, vix_on=None, c=d.get('c'), fc=d.get('fc'), **{c: None for c in DCOL})


def run_intra(T, idx, fut, fut_code=None, asof=None, late=None):
    """10:00·13:00·14:50판. idx·fut = {cur, open, high, low, prev}(한국투자 실시간)"""
    key = 'b' + T; P = _params(); st = []; today = kst_now().date().isoformat(); dl = _daily(P, st, today)
    if late: st.append(late)
    lad, extra, ref, obs = {}, [], {}, {}; nowS = (idx or {}).get('cur'); nowF = (fut or {}).get('cur')
    bdev = (100 * (nowF / nowS - 1) - P.get('basis5', 0.0)) if (nowS and nowF) else np.nan
    ux = _uses(P, [f'{T}_{I}_{y}' for I in 'SF' for y in ('ru', 'rd', 'cl')], T); add = {c: dl.get(c) for c in DCOL}
    ox, why = live_opt(OT[T], nowS) if nowS else ({c: np.nan for c in OCOLS}, '현물 시세가 없어 옵션 값 계산 안 함')   # 옵션 값은 늘 계산해 기록한다(모형이 쓸 때만 확률에 들어가고 입력값 칸에 보임)
    ou = any(c.startswith(T + '_o') for c in ux)
    if why and ou: st.append(why)
    add.update({f'{T}_{c}': v for c, v in ox.items()})
    if ou: obs.update({'옵션 콜/풋 거래량(log 풋÷콜, 등가격 ±1%)': r4(ox['opcr']), '옵션 하루 내재 변동(월물, %)': r4(ox['oimd']), '옵션 하루 내재 변동(위클리, %)': r4(ox['oimw']),
                       '옵션 풋/콜 비대칭(log)': r4(ox['oskew']), '옵션 내재 변동 09:30 대비(%p)': r4(ox['odimd'])})
    for I, q, pk, nm in (('S', idx or {}, dl['park'], '현물'), ('F', fut or {}, dl['fpark'], '선물')):
        now, o, hi, lo, prev = (q.get(k) for k in ('cur', 'open', 'high', 'low', 'prev'))
        if not (now and o and hi and lo): st.append(f'{nm} 시세를 받지 못함'); continue
        prev = prev or dl['c' if I == 'S' else 'fc']; Pk = f'{T}_{I}_'
        row = pd.DataFrame([{Pk + 'ro': 100 * (now / o - 1), Pk + 'hi': 100 * (hi / now - 1), Pk + 'lo': 100 * (lo / now - 1), Pk + 'rng': 100 * (hi - lo) / now,
                             Pk + 'pos': (now - lo) / (hi - lo) if hi > lo else 0.5, T + '_bdev': bdev, 'park': pk, 'fpark': pk, **add}]).astype(float)
        mu_, md_, mc_ = _m(P, Pk + 'ru'), _m(P, Pk + 'rd'), _m(P, Pk + 'cl')
        for rk, rv in (('c', prev), ('o', o), ('n', now)):
            u, d = _rem(mu_, md_, row, now, rv, hi if rk != 'n' else now, lo if rk != 'n' else now)
            if u: lad[f'{I}_{rk}_up'], lad[f'{I}_{rk}_dn'] = u, d
            ref[f'{I}_{rk}'] = r4(rv)
        if mc_ is not None and prev:
            qc = [r4(100 * ((1 + mc_.q(row, qq)[0] / 100) * now / prev - 1)) for qq in QS]
            extra.append(dict(name=f'{nm} 종가 예상(전날 종가 대비 %)', q10=qc[0], q50=qc[1], q90=qc[2], p_label='지금보다 높게 끝날 확률', p=round(float(mc_.sf(row, [0.0])[0][0]) * 100, 1),
                              p2_label='전날 종가보다 높게 끝날 확률', p2=round(float(mc_.sf(row, [100 * (prev / now - 1)])[0][0]) * 100, 1), note=f'지금 {now:.2f} · 전날 종가 {prev:.2f}'))
        obs.update({f'{nm} 지금': r4(now), f'{nm} 시가': r4(o), f'{nm} 고가(지금까지)': r4(hi), f'{nm} 저가(지금까지)': r4(lo), f'{nm} 전날 종가 대비(%)': r4(100 * (now / prev - 1)) if prev else None})
    obs['선물 괴리(평소 대비 %p)'] = r4(bdev); obs['20일 평균 하루 폭(%)'] = r4(dl['park'])
    res = _base(key, asof, st, P); res['opt'] = {c: r4(v) for c, v in ox.items()}
    if T == '1000':                                        # 10:00 이후 예측 칸(2026-12-28 사용자 요청 — reach/ten.py): 10:00 의 외국인 선물 누적을 적어만 둔다(이 판의 확률에는 쓰지 않음)
        try:
            from reach import ten as _ten; res['f10'] = _ten.now_sig(today); print('선물 10:00 신호:', res['f10'], flush=True)
        except Exception as e: print('선물 10:00 신호를 읽지 못함(판 계산에는 영향 없음)', type(e).__name__, str(e)[:80], flush=True)
    res.update(fut_code=fut_code, ref_price=ref, observed=obs, ladders=lad, extra=extra,
                                               note='남은 장의 고가·저가 분포를 하루 고가·저가 확률로 바꿔 보여 줍니다. 이미 닿은 칸은 100%. “지금 가격 기준”은 이 시각 뒤에 지금보다 x% 더 오를·내릴 확률입니다.')
    return _save(key, res)


def nx_basket(k, mkt='NX'):
    """대형주 30 묶음의 지금 등락(기준가 = 전날 KRX 종가 대비 %). 거래가 없는 종목은 뺀다"""
    from reach.kis import stock_now
    W = basket(); v = {}; n = 0
    for c in W:
        q = stock_now(k, c, mkt)
        if q.get('ok') and q.get('base') and (q.get('vol') or 0) > 0: v[c] = 100 * (q['cur'] / q['base'] - 1); n += 1
    return wavg(v, W), n, v


def run_0810(k, asof=None, late=None):
    key = 'b0810'; P = _params(); st = []; today = kst_now().date().isoformat(); dl = _daily(P, st, today)
    if late: st.append(late)
    pm10, n, _ = nx_basket(k, 'NX')
    if pm10 is None or np.isnan(pm10): st.append(f'NXT 프리마켓 시세를 충분히 받지 못함({n}종목) — 과거 중앙값으로 대신')
    # U-1221-5 ①(2026-12-22 수리): 12/21 야간선물 null 인데 상태 문구가 비어 있었음 — 06:50판과 같은 꼴로 적는다(값·식은 그대로, 모형은 야간선물 칸을 과거 중앙값으로 대신)
    if dl['night'] is None or (isinstance(dl['night'], float) and np.isnan(dl['night'])): st.append('야간선물 값이 없어 NXT 프리마켓·간밤 S&P500로 계산(야간선물은 과거 중앙값으로 대신)')
    row = pd.DataFrame([dict(pm10=pm10, abs_pm10=abs(pm10) if pm10 == pm10 else np.nan, night=dl['night'], us_on=dl['us_on'], park=dl['park'], **{c: dl.get(c) for c in DCOL})]).astype(float)
    lad = {}
    for I in 'SF':
        u, d = _lad(_m(P, f'0810_{I}_up'), row, 'up'), _lad(_m(P, f'0810_{I}_dn'), row, 'dn')
        if u and d: lad[f'{I}_c_up'], lad[f'{I}_c_dn'] = u, d
    extra = [x for x in (_dist(_m(P, '0810_pm50'), row, 'NXT 프리마켓 끝(08:50) 대형주 묶음(전날 종가 대비 %)', f'지금(08:10) {pm10:+.2f}%' if pm10 == pm10 else None),
                         _dist(_m(P, '0810_gap'), row, '정규장 시가 갭 — 현물(전날 종가 대비 %)')) if x]
    res = _base(key, asof, st, P); res.update(ref_price={'S_c': r4(dl['c']), 'F_c': r4(dl['fc'])}, ladders=lad, extra=extra,
                                               observed={'NXT 프리마켓 묶음 08:10(%)': r4(pm10), '시세 받은 종목 수(30 중)': n, '야간선물(%)': r4(dl['night']), '간밤 S&P500(%)': r4(dl['us_on']), '20일 평균 하루 폭(%)': r4(dl['park'])},
                                               note='NXT 프리마켓 첫 10분의 대형주 30종목 묶음(시가총액 가중)을 지수 대용으로 씁니다.')
    return _save(key, res)


def pm_board(pm, n=None, frozen=False):
    """프리마켓 지금판(2026-12-02 사용자 요청 "지금판을 8시부터"): 08:10판과 같은 모형에 '08:10 묶음 등락' 대신 지금 묶음 등락을 넣어 다시 본다.
    저장하지 않고 돌려주기만 한다(reach/rt.py 가 중계로 보냄). 모형은 08:10 값으로 맞춘 것이라 다른 시각의 값에는 검증이 없다 — 검증 전·참고용."""
    if pm is None or pm != pm: return None
    P = _params(); st = []; today = kst_now().date().isoformat(); dl = _daily(P, st, today)
    row = pd.DataFrame([dict(pm10=pm, abs_pm10=abs(pm), night=dl['night'], us_on=dl['us_on'], park=dl['park'], **{c: dl.get(c) for c in DCOL})]).astype(float)
    lad = {}
    for I in 'SF':
        u, d = _lad(_m(P, f'0810_{I}_up'), row, 'up'), _lad(_m(P, f'0810_{I}_dn'), row, 'dn')
        if u and d: lad[f'{I}_c_up'], lad[f'{I}_c_dn'] = u, d
    if not lad: return None
    extra = [x for x in (_dist(_m(P, '0810_pm50'), row, 'NXT 프리마켓 끝(08:50) 대형주 묶음(전날 종가 대비 %)', f'지금 {pm:+.2f}%'),
                         _dist(_m(P, '0810_gap'), row, '정규장 시가 갭 — 현물(전날 종가 대비 %)')) if x]
    return dict(for_date=today, asof=kst_now().strftime('%Y-%m-%d %H:%M:%S'), levels_n=len(LEVELS), ref_price={'S_c': r4(dl['c']), 'F_c': r4(dl['fc'])}, ladders=lad, extra=extra, status=st,
                pm=r4(pm), n=n, frozen=bool(frozen))


def run_1540(idx, fut, fut_code=None, asof=None, late=None):
    key = 'b1540'; P = _params(); st = []; today = kst_now().date().isoformat(); dl = _daily(P, st, today)
    if late: st.append(late)
    c, prev, hi, lo = ((idx or {}).get(k) for k in ('cur', 'prev', 'high', 'low')); f = (fut or {}).get('cur')
    if not (c and f): st.append('현물 종가 또는 선물 시세를 받지 못함 — 과거 중앙값으로 대신')
    own = 100 * (c / prev - 1) if (c and prev) else np.nan; fpost = (100 * (f / c - 1) - P.get('basis5', 0.0)) if (c and f) else np.nan
    rng_d = 100 * (hi - lo) / c if (c and hi and lo) else np.nan
    ox, why = live_opt(kst_now().strftime('%H%M%S'), c) if c else ({x: np.nan for x in OCOLS}, '현물 종가가 없어 옵션 값 계산 안 함')
    if why and _uses(P, ['1540_am'], '1540'): st.append(why)
    row = pd.DataFrame([dict(fpost=fpost, own_d=own, rng_d=rng_d, park=dl['park'], **{c_: dl.get(c_) for c_ in DCOL}, **{f'1540_{x}': v for x, v in ox.items()})]).astype(float); m = _m(P, '1540_am'); lad = {}
    u, d = _lad(m, row, 'up'), _lad(m, row, 'dn')
    if u and d: lad['A_c_up'], lad['A_c_dn'] = u, d
    extra = [x for x in [_dist(m, row, '저녁(시간외·NXT 애프터마켓 20:00) 대형주 묶음(오늘 종가 대비 %)', '대형주 30종목 시가총액 가중')] if x]
    res = _base(key, asof, st, P); res['opt'] = {x: r4(v) for x, v in ox.items()}                 # 20:10판이 그날 옵션 값으로 씀
    res.update(fut_code=fut_code, ref_price={'A_c': None, 'S_c': r4(c)}, ladders=lad, extra=extra,
                                               observed={'현물 종가': r4(c), '오늘 코스피200(%)': r4(own), '오늘 하루 폭(%)': r4(rng_d), '마감 직전 선물(15:34)': r4(f), '선물 괴리(평소 대비 %p, 참고)': r4(fpost), '20일 평균 하루 폭(%)': r4(dl['park'])},
                                               note='오늘 종가 대비 저녁 20:00까지 대형주 30종목 묶음이 얼마나 오르내릴지입니다(지수 대용). 사다리는 20:00 시점 등락 기준이며 저녁 중 고가·저가가 아닙니다. 방향을 가리키는 입력은 검증에서 찾지 못해 폭(범위)만 맞춘 판입니다.')
    return _save(key, res)


def run_2010(k, asof=None, late=None):
    """저녁 묶음 등락(NXT 20:00 ÷ KRX 종가)·야간선물 20시 → 다음 거래일"""
    from reach.kis import stock_now, index_now, fut_now
    from reach.bars import fut_bars, front
    from reach.live import holidays, next_trading
    key = 'b2010'; P = _params(); st = []; n = kst_now(); today = n.date()
    if late: st.append(late)
    W = basket(); v = {}
    for c in W:
        a, b = stock_now(k, c, 'NX'), stock_now(k, c, 'J')
        if a.get('ok') and b.get('ok') and b.get('cur') and (a.get('vol') or 0) > 0: v[c] = 100 * (a['cur'] / b['cur'] - 1)
    am = wavg(v, W); i = index_now(k); code = front(today + timedelta(days=1)); f = fut_now(k, code) if code else {}   # 2026-12-08 U-1208-1: 분기 만기일 저녁은 다음 분기물(그 밖의 날은 전과 같은 월물)
    nb = fut_bars(k, code, today.strftime('%Y%m%d'), 'CM', '200700', '180000', maxcalls=2) if code else None
    nb = [x for x in (nb or []) if x[0] <= '200500']; n20 = 100 * (nb[-1][4] / f['cur'] - 1) if (nb and nb[-1][0] >= '195000' and f.get('cur')) else np.nan
    own = 100 * (i['cur'] / i['prev'] - 1) if (i.get('ok') and i.get('prev')) else np.nan
    if am is None or np.isnan(am): st.append(f'저녁 묶음 시세를 충분히 받지 못함({len(v)}종목) — 과거 중앙값으로 대신')
    if np.isnan(n20): st.append('야간선물 20시 값을 받지 못함 — 과거 중앙값으로 대신')
    dly = P.get('daily') or {}
    rng_d = 100 * (i['high'] - i['low']) / i['cur'] if (i.get('ok') and i.get('high') and i.get('low')) else np.nan
    try: b15 = json.load(open(os.path.join(OUT, 'b1540.json'), encoding='utf-8'))
    except Exception: b15 = {}
    oo = (b15.get('opt') or {}) if b15.get('for_date') == today.isoformat() else {}
    ou = _uses(P, [f'2010_{y}' for y in ('pm50', 'gap', 'S_up', 'S_dn', 'F_up', 'F_dn')], '1540')
    if not oo and ou: st.append('오늘 15:40판 옵션 값이 없어 과거 중앙값으로 대신')
    pre = _pre(); F_ = (pre.get('features') or {}) if pre.get('for_date') == today.isoformat() else {}
    row = pd.DataFrame([dict(am=am, n20=n20, own_d=own, rng_d=rng_d, park=dly.get('park'), **{c_: F_.get(c_) for c_ in DCOL}, **{f'1540_{x}': oo.get(x) for x in OCOLS})]).astype(float); lad = {}
    for I in 'SF':
        u, d = _lad(_m(P, f'2010_{I}_up'), row, 'up'), _lad(_m(P, f'2010_{I}_dn'), row, 'dn')
        if u and d: lad[f'{I}_c_up'], lad[f'{I}_c_dn'] = u, d
    extra = [x for x in (_dist(_m(P, '2010_pm50'), row, '다음 날 아침 NXT 프리마켓 끝(08:50) 대형주 묶음(오늘 종가 대비 %)'),
                         _dist(_m(P, '2010_gap'), row, '다음 날 정규장 시가 갭 — 현물(오늘 종가 대비 %)')) if x]
    res = _base(key, asof, st, P); res['for_date'] = next_trading(today, holidays()).isoformat(); res['base_date'] = today.isoformat()
    res.update(fut_code=code, ref_price={'S_c': r4(i.get('cur')), 'F_c': r4(f.get('cur'))}, ladders=lad, extra=extra,
               observed={'저녁 묶음 등락 20:00(%)': r4(am), '시세 받은 종목 수(30 중)': len(v), '야간선물 20시(주간 종가 대비 %)': r4(n20), '오늘 코스피200(%)': r4(own), '오늘 하루 폭(%)': r4(rng_d), '20일 평균 하루 폭(%)': r4(dly.get('park')),
                         **({'오늘 옵션 하루 내재 변동 — 월물(15:36, %)': oo.get('oimd'), '오늘 옵션 하루 내재 변동 — 위클리(15:36, %)': oo.get('oimw')} if ou else {})},
               note='저녁 거래(NXT 애프터마켓 20:00 마감)와 야간선물 첫 2시간으로 다음 거래일을 봅니다. 사다리는 다음 날 고가·저가(오늘 종가 기준).')
    return _save(key, res)


def pre_extra(features):
    """06:50판에 덧붙이는 아침 NXT 프리마켓 예상. features = pre.json 의 features"""
    try:
        P = _params(); m = _m(P, '0650_pm50')
        if m is None: return []
        nv = features.get('night')
        row = pd.DataFrame([dict(night=nv, us_on=features.get('us_on'), vix_on=features.get('vix_on'), park=features.get('park20'), abs_night=abs(nv) if nv is not None else None)]).astype(float)
        x = _dist(m, row, '아침 NXT 프리마켓 끝(08:50) 대형주 묶음(전날 종가 대비 %)', '관찰 등급(이력 약 1년)')
        return [x] if x else []
    except Exception as e:
        print('06:50판 NXT 덧붙이기 실패:', repr(e)[:120], flush=True); return []


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--fit', action='store_true'); ap.add_argument('--bars', default=os.path.join(ROOT, '_bars', 'bars'))
    ap.add_argument('--deriv', default=os.path.join(ROOT, '_deriv', 'deriv', 'data')); ap.add_argument('--board', default=''); a = ap.parse_args()
    if a.fit: fit(a.bars, a.deriv)
    if a.board == 'b2010':
        from reach.kis import KIS
        k = KIS(gap=0.12)
        if not k.ok(): print('KIS 키 없음'); sys.exit(0)
        from reach.live import holidays
        t_ = kst_now().date()
        if t_.weekday() >= 5 or t_.isoformat() in holidays(): print('휴장일 — 20:10판 계산 안 함'); sys.exit(0)
        h = kst_now().hour * 100 + kst_now().minute
        run_2010(k, late=None if 2005 <= h <= 2030 else f'정해진 20:07 계산이 아닌 시험·늦은 계산({kst_now():%H:%M})')

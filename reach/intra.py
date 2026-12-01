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
from datetime import datetime, timedelta, timezone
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
            S[P + 'ru'] = dict(board='b' + T, y=P + 'ru', mu=sc, sc=sc, vol=[pk], need=nd, name=f"{'현물' if I == 'S' else '선물'} 남은 장 고가(지금 대비)")
            S[P + 'rd'] = dict(board='b' + T, y=P + 'rd', mu=sc, sc=sc, vol=[pk], need=nd, name=f"{'현물' if I == 'S' else '선물'} 남은 장 저가(지금 대비)")
            S[P + 'cl'] = dict(board='b' + T, y=P + 'cl', mu=[], sc=sc, vol=[pk], need=nd, name=f"{'현물' if I == 'S' else '선물'} 종가(지금 대비)")
    a = ['park', 'abs_pm10']
    S['0810_pm50'] = dict(board='b0810', y='pm50', mu=['pm10', 'night'], sc=a, vol=['park'], need=['pm10'], name='NXT 프리마켓 끝(08:50) 묶음 등락')
    S['0810_gap'] = dict(board='b0810', y='gap', mu=['pm10', 'night', 'us_on'], sc=a, vol=['park'], need=['pm10'], name='정규장 시가 갭(현물)')
    for k_, nm in (('S_up', '현물 고가'), ('S_dn', '현물 저가'), ('F_up', '선물 고가'), ('F_dn', '선물 저가')):
        S['0810_' + k_] = dict(board='b0810', y=k_, mu=['pm10', 'night', 'us_on'], sc=a, vol=['park'], need=['pm10'], name=f'오늘 {nm}(전날 종가 대비)')
    S['0650_pm50'] = dict(board='pre', y='pm50', mu=['night', 'us_on', 'vix_on'], sc=['park', 'abs_night'], vol=['park'], need=['night'], name='NXT 프리마켓 끝(08:50) 묶음 등락')
    # 15:40판: 마감 직전 선물 괴리·종가 단일가 움직임·막판 40분 등락을 시험했으나(183일) 방향 예측력이 없어(−0.3~−2.9%) 폭만 맞춘다(20일 평균 하루 폭 + 오늘 하루 폭)
    S['1540_am'] = dict(board='b1540', y='am', mu=[], sc=['park', 'rng_d'], vol=['park'], need=['rng_d', 'fpost'], name='저녁(20:00) 묶음 등락(오늘 종가 대비)')
    b = ['park', 'rng_d']; n2 = ['am', 'n20']
    S['2010_pm50'] = dict(board='b2010', y='n_pm50', mu=n2, sc=b, vol=['park'], need=n2, name='다음 날 NXT 프리마켓 끝(08:50) 묶음 등락')
    S['2010_gap'] = dict(board='b2010', y='n_gap', mu=n2, sc=b, vol=['park'], need=n2, name='다음 날 정규장 시가 갭(현물)')
    for k_, nm in (('S_up', '현물 고가'), ('S_dn', '현물 저가'), ('F_up', '선물 고가'), ('F_dn', '선물 저가')):
        S['2010_' + k_] = dict(board='b2010', y='n_' + k_, mu=n2, sc=b, vol=['park'], need=n2, name=f'다음 날 {nm}(오늘 종가 대비)')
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


def table(bars, D):
    W = basket(); idx = list(D.index); pos = {d: i for i, d in enumerate(idx)}
    fut, etf, n20, nxp = (rd_bars(bars, k) for k in ('fut', 'etf', 'n20', 'nxp'))
    FG = {d: g for d, g in fut.groupby('date')}; EG = {d: g for d, g in etf.groupby('date')}; NG = {d: g for d, g in n20.groupby('date')}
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
        if e is not None and len(e) > 300 and e.time.iloc[-1] >= '152000' and pd.notna(c_d): k_ = c_d / e.c.iloc[-1]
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
        if pd.notna(k_):
            x = e[e.time < '152000']
            if len(x): r['auc'] = 100 * (c_d / (x.c.iloc[-1] * k_) - 1)       # 종가 단일가(15:20~15:30) 동안의 움직임
        if f_ok and pd.notna(c_d):
            x = f[f.time < '153500']
            if len(x): r['fpost'] = 100 * (x.c.iloc[-1] / c_d - 1) - b5.loc[p]
        g = NG.get(d)
        if g is not None and pd.notna(Dd['fc']):
            x = g[g.time <= '200500']
            if len(x) and x.time.iloc[-1] >= '195000': r['n20'] = 100 * (x.c.iloc[-1] / Dd['fc'] - 1)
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


def evaluate(T, key, sp, start=100, step=5):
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
    tried = {}; best = None; BG = {}
    for vn, (am, asc) in (sp.get('vars') or {}).items():
        Pg, lo_g, hi_g = walkp(df, y, thr, sp['mu'] + am, sp['sc'] + asc, start, step); Bg = brier(Pg[ok], y[ok], thr); BG[vn] = Bg
        dg = Bg - Bm; rg = block_ci(dg, B=1000, L=5) / Bm.mean(); ig = float(-dg.mean() / Bm.mean() * 100); pg = float(np.mean(rg >= 0))
        tried[vn] = dict(imp=round(ig, 1), p=round(pg, 3), cover=round(float(np.mean((y[ok] >= lo_g[ok]) & (y[ok] <= hi_g[ok])) * 100), 1))
        if ig >= 3 and pg < 0.05 and (best is None or ig > tried[best]['imp']): best = vn
    out.update(vars=tried, use=best)
    if best:
        Bx = BG[best]; out['imp_base'] = out['imp']; out['imp'] = round(float(-(Bx - Bb).mean() / Bb.mean() * 100), 1); out['cover'] = tried[best]['cover']
        out['grade'] = out['grade'] + f' · {best} 묶음 사용(기본 꼴보다 {tried[best]["imp"]}%)'
    return out


def walkp(df, y, thr, mu, sc, start, step):
    n = len(df); P = np.full((n, len(thr)), np.nan); lo = np.full(n, np.nan); hi = lo.copy()
    for i in range(start, n, step):
        tr, te = df.iloc[:i], df.iloc[i:i + step]; m = LS(mu, sc).fit(tr, y[:i])
        P[i:i + step] = m.sf(te, thr); lo[i:i + step] = m.q(te, 0.1); hi[i:i + step] = m.q(te, 0.9)
    return P, lo, hi


def fit(bars, deriv):
    D = load(deriv); T, b5 = table(bars, D); S = specs(); models, ev = {}, []
    print('특징표', T.index[0], '~', T.index[-1], len(T), '일 · 지수 환산 점검(고가/저가 오차 중앙값 %)', round(float(T['_chk_hi'].abs().median()), 3), round(float(T['_chk_lo'].abs().median()), 3), flush=True)
    for key, sp in S.items():
        if sp['y'] not in T: print(key, '목표 없음'); continue
        df = rows_for(T, sp)
        if len(df) < 60: print(key, '자료 부족', len(df)); ev.append(dict(key=key, board=sp['board'], name=sp['name'], n=len(df), n_test=0, grade='자료 부족')); continue
        sp = dict(sp, vars=VARS); e = evaluate(T, key, sp); ev.append(e); mu, sc = sp['mu'], sp['sc']
        if e.get('use'): mu, sc = mu + VARS[e['use']][0], sc + VARS[e['use']][1]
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


def _save(key, res, log=True):
    os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, key + '.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    if log and not any('시험' in x for x in res['status']):
        d = os.path.join(OUT, 'log'); os.makedirs(d, exist_ok=True)
        keep = {k: res[k] for k in ('kind', 'label', 'built', 'asof', 'for_date', 'status', 'ref_price', 'ladders', 'extra') if k in res}
        keep['ladders'] = {k: dict(q=v['q'], seen=v.get('seen'), p_rep={'0.5': v['p'][4], '1.0': v['p'][9], '1.5': v['p'][14], '2.0': v['p'][19], '3.0': v['p'][29]}) for k, v in keep.get('ladders', {}).items()}   # 기록은 가볍게(대표 칸만)
        json.dump(keep, open(os.path.join(d, f"{res['for_date']}_{key}.json"), 'w', encoding='utf-8'), ensure_ascii=False)
    print(res['label'], '저장', res['for_date'], '· 상태', res['status'] or '정상', flush=True)
    return res


def _base(key, asof, st, P):
    n = kst_now()
    return dict(kind=key, label=LABEL[key], built=n.strftime('%Y-%m-%d %H:%M KST'), asof=asof or n.strftime('%Y-%m-%d %H:%M'), for_date=n.date().isoformat(), status=st, grade=GRADE,
                levels=[float(x) for x in LEVELS], params_fitted=P.get('fitted'))


def _daily(P, st, today):
    """전날까지의 일별 값(20일 평균 하루 폭 등): 오늘 06:50판에 있으면 그것, 없으면 학습 때 값"""
    pre = _pre(); F = pre.get('features') or {}
    if pre.get('for_date') == today and F.get('park20') is not None:
        return dict(park=F.get('park20'), fpark=F.get('fpark20'), night=F.get('night'), us_on=F.get('us_on'), vix_on=F.get('vix_on'), c=F.get('c'), fc=F.get('fc'))
    st.append(f"06:50판이 오늘 것이 아님({pre.get('for_date')}) — 일별 값은 모형 학습 때({(P.get('daily') or {}).get('date')}) 것으로 계산")
    d = P.get('daily') or {}
    return dict(park=d.get('park'), fpark=d.get('fpark'), night=None, us_on=None, vix_on=None, c=d.get('c'), fc=d.get('fc'))


def run_intra(T, idx, fut, fut_code=None, asof=None, late=None):
    """10:00·13:00·14:50판. idx·fut = {cur, open, high, low, prev}(한국투자 실시간)"""
    key = 'b' + T; P = _params(); st = []; today = kst_now().date().isoformat(); dl = _daily(P, st, today)
    if late: st.append(late)
    lad, extra, ref, obs = {}, [], {}, {}; nowS = (idx or {}).get('cur'); nowF = (fut or {}).get('cur')
    bdev = (100 * (nowF / nowS - 1) - P.get('basis5', 0.0)) if (nowS and nowF) else np.nan
    for I, q, pk, nm in (('S', idx or {}, dl['park'], '현물'), ('F', fut or {}, dl['fpark'], '선물')):
        now, o, hi, lo, prev = (q.get(k) for k in ('cur', 'open', 'high', 'low', 'prev'))
        if not (now and o and hi and lo): st.append(f'{nm} 시세를 받지 못함'); continue
        prev = prev or dl['c' if I == 'S' else 'fc']; Pk = f'{T}_{I}_'
        row = pd.DataFrame([{Pk + 'ro': 100 * (now / o - 1), Pk + 'hi': 100 * (hi / now - 1), Pk + 'lo': 100 * (lo / now - 1), Pk + 'rng': 100 * (hi - lo) / now,
                             Pk + 'pos': (now - lo) / (hi - lo) if hi > lo else 0.5, T + '_bdev': bdev, 'park': pk, 'fpark': pk}])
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
    res = _base(key, asof, st, P); res.update(fut_code=fut_code, ref_price=ref, observed=obs, ladders=lad, extra=extra,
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
    row = pd.DataFrame([dict(pm10=pm10, abs_pm10=abs(pm10) if pm10 == pm10 else np.nan, night=dl['night'], us_on=dl['us_on'], park=dl['park'])]).astype(float)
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


def run_1540(idx, fut, fut_code=None, asof=None, late=None):
    key = 'b1540'; P = _params(); st = []; today = kst_now().date().isoformat(); dl = _daily(P, st, today)
    if late: st.append(late)
    c, prev, hi, lo = ((idx or {}).get(k) for k in ('cur', 'prev', 'high', 'low')); f = (fut or {}).get('cur')
    if not (c and f): st.append('현물 종가 또는 선물 시세를 받지 못함 — 과거 중앙값으로 대신')
    own = 100 * (c / prev - 1) if (c and prev) else np.nan; fpost = (100 * (f / c - 1) - P.get('basis5', 0.0)) if (c and f) else np.nan
    rng_d = 100 * (hi - lo) / c if (c and hi and lo) else np.nan
    row = pd.DataFrame([dict(fpost=fpost, own_d=own, rng_d=rng_d, park=dl['park'])]).astype(float); m = _m(P, '1540_am'); lad = {}
    u, d = _lad(m, row, 'up'), _lad(m, row, 'dn')
    if u and d: lad['A_c_up'], lad['A_c_dn'] = u, d
    extra = [x for x in [_dist(m, row, '저녁(시간외·NXT 애프터마켓 20:00) 대형주 묶음(오늘 종가 대비 %)', '대형주 30종목 시가총액 가중')] if x]
    res = _base(key, asof, st, P); res.update(fut_code=fut_code, ref_price={'A_c': None, 'S_c': r4(c)}, ladders=lad, extra=extra,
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
    am = wavg(v, W); i = index_now(k); code = front(today); f = fut_now(k, code) if code else {}
    nb = fut_bars(k, code, today.strftime('%Y%m%d'), 'CM', '200700', '180000', maxcalls=2) if code else None
    nb = [x for x in (nb or []) if x[0] <= '200500']; n20 = 100 * (nb[-1][4] / f['cur'] - 1) if (nb and nb[-1][0] >= '195000' and f.get('cur')) else np.nan
    own = 100 * (i['cur'] / i['prev'] - 1) if (i.get('ok') and i.get('prev')) else np.nan
    if am is None or np.isnan(am): st.append(f'저녁 묶음 시세를 충분히 받지 못함({len(v)}종목) — 과거 중앙값으로 대신')
    if np.isnan(n20): st.append('야간선물 20시 값을 받지 못함 — 과거 중앙값으로 대신')
    dly = P.get('daily') or {}
    rng_d = 100 * (i['high'] - i['low']) / i['cur'] if (i.get('ok') and i.get('high') and i.get('low')) else np.nan
    row = pd.DataFrame([dict(am=am, n20=n20, own_d=own, rng_d=rng_d, park=dly.get('park'))]).astype(float); lad = {}
    for I in 'SF':
        u, d = _lad(_m(P, f'2010_{I}_up'), row, 'up'), _lad(_m(P, f'2010_{I}_dn'), row, 'dn')
        if u and d: lad[f'{I}_c_up'], lad[f'{I}_c_dn'] = u, d
    extra = [x for x in (_dist(_m(P, '2010_pm50'), row, '다음 날 아침 NXT 프리마켓 끝(08:50) 대형주 묶음(오늘 종가 대비 %)'),
                         _dist(_m(P, '2010_gap'), row, '다음 날 정규장 시가 갭 — 현물(오늘 종가 대비 %)')) if x]
    res = _base(key, asof, st, P); res['for_date'] = next_trading(today, holidays()).isoformat(); res['base_date'] = today.isoformat()
    res.update(fut_code=code, ref_price={'S_c': r4(i.get('cur')), 'F_c': r4(f.get('cur'))}, ladders=lad, extra=extra,
               observed={'저녁 묶음 등락 20:00(%)': r4(am), '시세 받은 종목 수(30 중)': len(v), '야간선물 20시(주간 종가 대비 %)': r4(n20), '오늘 코스피200(%)': r4(own), '오늘 하루 폭(%)': r4(rng_d), '20일 평균 하루 폭(%)': r4(dly.get('park'))},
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

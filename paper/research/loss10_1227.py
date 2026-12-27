# 연구 S-1227L — 선물 10:00 매매의 손실을 피하거나 줄일 조건 대조(2026-12-27 사용자 요청). 읽기만 한다(주문·저장·외부 호출 없음).
#   정의·고르는 기준은 paper/research/backlog.json S-1227L 의 pre(성적을 보기 전에 적음)와 같다.
#   ① 다른 점: 10:00 에 알 수 있던 값 전부를 손실 5일 ↔ 이긴 13일로 견줌(정확한 순위 검정 + 한꺼번에 본 것 감안)
#   ② 들어간 뒤: 시각마다 투자자별 변화 ↔ 그 시각부터 마감까지 남은 수익   ③ 규칙: 쉬기 · 일찍 나오기 · 늦게 들어가기   ④ 우연 재기 · 긴 이력
import argparse, glob, gzip, itertools, json, math, os, sys
from bisect import bisect_left
import numpy as np, pandas as pd

ap = argparse.ArgumentParser()
for a_ in ('rbars', 'flow', 'lead', 'us', 'deriv', 'main', 'pdata', 'out'): ap.add_argument('--' + a_, required=True)
ap.add_argument('--boards', default=''); ap.add_argument('--perms', type=int, default=10000)
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
sys.path.insert(0, os.path.join(A.main, 'paper')); import a10lib as L10                       # 계산만 있는 파일(신호·나오는 시각)
RULES = json.load(open(f'{A.main}/paper/rules.json', encoding='utf-8'))['cost']; RNG = np.random.default_rng(20261227)
AF = json.load(open(f'{A.main}/docs/paper/data/after10.json', encoding='utf-8')); TG = {t['id']: t for t in AF['targets']}
FUTD = TG['fut']['days']; DAYS = [d['d'] for d in FUTD]; SIDE = np.array([d['side'] for d in FUTD], float); N = len(DAYS); IX = {d: i for i, d in enumerate(DAYS)}
STALE = 400                                                                                # 10:00 앞 값이 이보다 오래됐으면 없음(12-18 은 09:54 값)
WDK = '월화수목금토일'
f1 = lambda x, k=4: None if x is None or not np.isfinite(x) else round(float(x), k)
def ga(w):
    """이/가"""
    c = w.rstrip(')').rstrip()[-1]; return w + ('이' if '가' <= c <= '힣' and (ord(c) - 44032) % 28 else '가')


def rd(pat):
    fs = sorted(glob.glob(pat))
    return pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in fs], ignore_index=True) if fs else pd.DataFrame()


def tick_stock(p):
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim: return t
    return 1000


class Bars:
    """하루 1분봉 — t(HHMMSS) · m(분) · o h l c v, slip = 1칸, cost = 왕복 비용(%)"""
    def __init__(s, g, kind):
        g = g.sort_values('time'); s.t = g['time'].astype(int).to_numpy(); s.m = s.t // 10000 * 60 + s.t // 100 % 100
        s.o, s.h, s.l, s.c = (g[k].to_numpy(float) for k in 'ohlc'); s.v = np.nan_to_num(g['v'].to_numpy(float)); s.kind = kind; s.code = str(g['code'].iloc[0])
        c = RULES[{'fut': 'fut', 'sam': 'stock', 'sf': 'sfut'}.get(kind, 'etf')]; s.cost = c['fee_pct'] * 2 + c['sell_tax_pct']

    def slip(s, px): return 0.05 if s.kind == 'fut' else tick_stock(px)
    def i(s, m): return int(np.searchsorted(s.m, m, 'left'))                                # 분 m 이후 첫 봉

    def net(s, side, i_in, raw_in, i_out, raw_out):
        ein = raw_in + side * s.slip(raw_in); eout = raw_out - side * s.slip(raw_out)
        return round(side * (eout / ein - 1) * 100 - s.cost, 4)

    def leg(s, side, m_in, m_out, raw_in=None, i_in=None):
        """분 m_in 이후 첫 봉 시가에 들어가 분 m_out 이후 첫 봉 시가(없으면 마지막 값)에 나옴 → (순수익, 도중 가장 불리한 폭, 가장 유리한 폭)"""
        i = s.i(m_in) if i_in is None else i_in
        if i >= len(s.t): return None
        j = s.i(m_out); raw = s.o[i] if raw_in is None else raw_in
        if j <= i: return None
        ro = s.o[j] if j < len(s.t) else s.c[-1]; k = min(j, len(s.t))
        adv = (s.l[i:k].min() / raw - 1) * 100 if side > 0 else -(s.h[i:k].max() / raw - 1) * 100
        fav = (s.h[i:k].max() / raw - 1) * 100 if side > 0 else -(s.l[i:k].min() / raw - 1) * 100
        return s.net(side, i, raw, j, ro), adv, fav


def by_day(df, kind, code=None):
    out = {}
    if not len(df): return out
    df = df.dropna(subset=['o', 'h', 'l', 'c'])
    for d, g in df.groupby('date'):
        if code: g = g[g['code'] == code]
        elif g['code'].nunique() > 1: g = g[g['code'] == g.groupby('code')['v'].sum().idxmax()]
        if len(g) >= 60: out[d] = Bars(g, kind)
    return out


FUT = by_day(rd(f'{A.rbars}/bars/fut/*.csv.gz'), 'fut'); ETF = by_day(rd(f'{A.rbars}/bars/etf/*.csv.gz'), 'etf')
SAM = by_day(rd(f'{A.pdata}/bars/stk/*.csv.gz').query("code=='005930'"), 'sam'); SFU = by_day(rd(f'{A.pdata}/bars/sfut/*.csv.gz'), 'sf')
NXP = rd(f'{A.rbars}/bars/nxp/*.csv.gz'); LVX = rd(f'{A.pdata}/bars/etfx/*.csv.gz')
HD = [d for d in sorted(FUT) if len(FUT[d].t) >= 300 and FUT[d].t[-1] >= 151900]            # 긴 이력(선물 1분봉이 온전한 날)
PREV = {d: HD[i - 1] for i, d in enumerate(HD) if i}
INST = dict(fut=FUT, sam=SAM, sf=SFU); T_END = dict(fut=945, sam=930, sf=945); M_IN = 601
print('긴 이력', len(HD), HD[0], HD[-1], '· 거래', N, DAYS[0], DAYS[-1], '· 삼성전자', len(SAM), '· 주식선물', len(SFU))

# ─────────────────────────────── 기준(종가까지 · 꺾임 · 외국인 반대) — 창 자료와 같은지 확인
BASE = dict(close=np.array([d['x']['close'][2] for d in FUTD]), pull=np.array([d['x']['pull']['1.5'][2] for d in FUTD]), back=np.array([d['x']['back']['700'][2] for d in FUTD]))
WON = np.array([d['x']['close'][3] for d in FUTD], float)
chk = np.array([FUT[d].leg(SIDE[i], M_IN, 945)[0] for i, d in enumerate(DAYS)]); print('기준 다시 셈 — 창 자료와 최대 차이', float(np.abs(chk - BASE['close']).max()))
MAE = np.array([FUT[d].leg(SIDE[i], M_IN, 945)[1] for i, d in enumerate(DAYS)]); MFE = np.array([FUT[d].leg(SIDE[i], M_IN, 945)[2] for i, d in enumerate(DAYS)])
LOSS = BASE['close'] < 0; LOSS2 = (BASE['pull'] < 0) | (BASE['back'] < 0); DEEP = MAE <= -1.0; BAD = LOSS | LOSS2 | DEEP
print('손실(종가까지)', [d[5:] for d, x in zip(DAYS, LOSS) if x], '· 꺾임·외국인 반대 손실', [d[5:] for d, x in zip(DAYS, LOSS2) if x], '· 도중 1% 넘게 밀림', [d[5:] for d, x in zip(DAYS, DEEP) if x])


# ─────────────────────────────── 수급 기록 읽기
def secs(ts):
    h = ts.astype(str).str[-8:].str.split(':', expand=True).astype(float); return (h[0] * 3600 + h[1] * 60 + h[2]).to_numpy()


def rcsv(d, sfx):
    p = f'{A.flow}/flow/{d[:7]}/{d}{sfx}.csv'
    if not os.path.exists(p): return None
    try:
        f = pd.read_csv(p, on_bad_lines='skip', dtype={'code': str}); f = f[f['ts'].astype(str).str.len() >= 8].copy(); f['s'] = secs(f['ts']); return f.sort_values('s', kind='stable').reset_index(drop=True)
    except Exception as e: print('못 읽음', p, repr(e)[:80]); return None


FI = [('외국인', 'f_frgn_ntby_qty'), ('개인', 'f_prsn_ntby_qty'), ('기관합계', 'f_orgn_ntby_qty'), ('금융투자', 'f_scrt_ntby_qty'), ('투신', 'f_ivtr_ntby_qty'), ('사모', 'f_pe_fund_ntby_vol'), ('은행', 'f_bank_ntby_qty'),
      ('보험', 'f_insu_ntby_qty'), ('기타금융', 'f_mrbn_ntby_qty'), ('연기금', 'f_fund_ntby_qty'), ('기타단체', 'f_etc_orgt_ntby_vol'), ('기타법인', 'f_etc_corp_ntby_vol')]
MI = ['외국인', '개인', '기관 합계', '금융투자', '투신·사모', '연기금', '보험·은행·기타금융', '기타법인']
SER = {}                                                                                   # 날 → {이름: (초, 누적 값, 묶음, 단위)}


def put(S, nm, s, v, grp, unit):
    v = np.asarray(v, float); ok = np.isfinite(v)
    if ok.sum() >= 5: S[nm] = (np.asarray(s)[ok], v[ok], grp, unit)


OPT = {}; SPR = {}; RAW = {}
for d in DAYS:
    S = SER[d] = {}; f = rcsv(d, ''); RAW[d] = f; num = lambda g, c: pd.to_numeric(g[c], errors='coerce').to_numpy(float) if c in g else np.full(len(g), np.nan)
    for nm, c in FI: put(S, '선물 ' + nm, f.s, num(f, c), '선물 투자자', '계약')
    m = rcsv(d, '_money')
    if m is not None:
        for nm in MI:
            put(S, '코스피 ' + nm.replace(' ', ''), m.s, num(m, 'kospi_' + nm), '현물 투자자(코스피)', '억원'); put(S, '코스닥 ' + nm.replace(' ', ''), m.s, num(m, 'kosdaq_' + nm), '현물 투자자(코스닥)', '억원')
        put(S, '프로그램 코스피 NXT', m.s, num(m, 'prog_kospi_nxt'), '프로그램', '억원'); put(S, '프로그램 코스닥 KRX', m.s, num(m, 'prog_kosdaq_krx'), '프로그램', '억원')
        if d == '2026-12-18': put(S, '선물 외국인', m.s, num(m, 'fut_f_ct'), '선물 투자자', '계약'); put(S, '선물 개인', m.s, num(m, 'fut_p_ct'), '선물 투자자', '계약'); put(S, '선물 기관합계', m.s, num(m, 'fut_i_ct'), '선물 투자자', '계약')
    x = rcsv(d, '_x')
    if x is not None:
        for nm, c in (('주식선물 외국인', 's_frgn_ntby_tr_pbmn'), ('주식선물 기관합계', 's_orgn_ntby_tr_pbmn'), ('주식선물 개인', 's_prsn_ntby_tr_pbmn')): put(S, nm, x.s, num(x, c) / 100, '주식선물 투자자', '억원')   # 한국투자 시장 코드 999·S001 = 주식선물 시장 전체(코스피 현물이 아님: 현물 기록 _money 와 크기·부호가 다르고 셋을 더하면 0 에 가까움)
        put(S, '선물 미결제 증감', x.s, num(x, 'fut_oi_chg'), '체결·호가', '계약')
    p = rcsv(d, '_prog')
    if p is not None:
        for nm, c in (('프로그램 차익', 'arbt_smtn_ntby_tr_pbmn'), ('프로그램 비차익', 'nabt_smtn_ntby_tr_pbmn'), ('프로그램 전체', 'whol_smtn_ntby_tr_pbmn')): put(S, nm, p.s, num(p, c) / 100, '프로그램', '억원')
    k = rcsv(d, '_tick')
    if k is not None:
        bu, se = np.nan_to_num(num(k, 'buy')), np.nan_to_num(num(k, 'sell')); put(S, '체결 매수−매도', k.s, np.cumsum(bu - se), '체결·호가', '계약')
        big = (bu + se) >= 20; put(S, '큰 체결(1초 20계약 이상) 매수−매도', k.s, np.cumsum(np.where(big, bu - se, 0)), '체결·호가', '계약')
    OPT[d] = rcsv(d, '_opt'); SPR[d] = rcsv(d, '_spread')
AT = {}


def asof(d, nm, sec, stale=STALE):
    """sec 앞(< sec)의 마지막 값(없거나 오래됐으면 nan)"""
    z = SER[d].get(nm)
    if z is None: return np.nan
    i = int(np.searchsorted(z[0], sec, 'left')) - 1
    return float(z[1][i]) if i >= 0 and z[0][i] >= sec - stale else np.nan


# 종목 폭(코스피 거래대금 상위 500종목 1분 값) — 긴 이력 포함
LEAD = {}; pvpx = {}
for p in sorted(glob.glob(f'{A.lead}/bars/20??-??/*.npz')):
    b = os.path.basename(p)[:8]; d = f'{b[:4]}-{b[4:6]}-{b[6:]}'; z = np.load(p, allow_pickle=False); tm = z['t'].astype(int); mm = tm // 100 * 60 + tm % 100
    px = z['px'].astype(float); op0 = z['op'][:, 0].astype(float); px[px <= 0] = np.nan; op0[op0 <= 0] = np.nan; codes = z['codes']
    pc = np.array([pvpx.get(c, np.nan) for c in codes]); r0 = px / op0[:, None] - 1; rp = px / pc[:, None] - 1; w = z['w'].astype(float); idx = z['idx']
    LEAD[d] = dict(m=mm, up_o=np.nanmean(r0 > 0, axis=0) * 100, up_p=(np.nansum(rp > 0, axis=0) / max(1, np.isfinite(pc).sum()) * 100) if np.isfinite(pc).sum() > 200 else np.full(len(mm), np.nan),
                   ew=np.nanmean(r0, axis=0) * 100, cw=(idx / idx[0] - 1) * 100, disp=np.nanstd(r0, axis=0) * 100, big=np.nanmean(r0[:10], axis=0) * 100,
                   s5=(px[list(codes).index('005930')] / op0[list(codes).index('005930')] - 1) * 100 if '005930' in codes else None, hx=(px[list(codes).index('000660')] / op0[list(codes).index('000660')] - 1) * 100 if '000660' in codes else None)
    pvpx = dict(zip(codes, px[:, -1]))


def lead_at(d, key, m):
    q = LEAD.get(d)
    if q is None or q[key] is None: return np.nan
    i = int(np.searchsorted(q['m'], m, 'left')) - 1                                          # 분 m 앞 봉까지
    return float(q[key][i]) if i >= 0 else np.nan


for d in DAYS:                                                                             # 들어간 뒤 비교용 분 계열
    q = LEAD.get(d)
    if q is not None:
        for nm, key, u in (('오른 종목 비율(시가 대비)', 'up_o', '%p'), ('500종목 평균 등락', 'ew', '%'), ('삼성전자 등락', 's5', '%'), ('SK하이닉스 등락', 'hx', '%')):
            if q[key] is not None: put(SER[d], nm, (q['m'] + 1) * 60, q[key], '종목 폭·대형주', u)
    b = FUT[d]; put(SER[d], '선물 값', (b.m + 1) * 60, (b.c / b.o[0] - 1) * 100, '값·거래량', '%')
    f = RAW[d]; ks, fu = pd.to_numeric(f.get('k200'), errors='coerce').to_numpy(float), pd.to_numeric(f.get('fut'), errors='coerce').to_numpy(float)
    ok = np.isfinite(ks) & np.isfinite(fu) & (ks > 0) & (f.s.to_numpy() >= 32460)
    if ok.sum() > 50: put(SER[d], '선물−현물 괴리', f.s.to_numpy()[ok], (fu[ok] / ks[ok] - 1) * 100, '체결·호가', '%p')


# ─────────────────────────────── 10:00 에 알 수 있던 값 — F[이름] = dict(kind s 방향 · a 이미 우리 쪽 기준 · m 크기, grp, unit, v = 날 순서 값(원래 값), hist = {날: 값}(긴 이력, s·m), hista = {(날, 방향): 값}(a))
F = {}


def feat(nm, grp, kind, unit, vals, hist=None, hista=None):
    v = np.array([np.nan if x is None else x for x in vals], float)
    if np.isfinite(v).sum() >= 12: F[nm] = dict(grp=grp, kind=kind, unit=unit, v=v, hist=hist, hista=hista)


S10 = 36000
names = sorted({nm for d in DAYS for nm in SER[d]}, key=lambda n: (list(dict.fromkeys(SER[x][k][2] for x in DAYS for k in SER[x])).index(next(SER[x][n][2] for x in DAYS if n in SER[x])), n))
for nm in names:
    g, u = next((SER[d][nm][2], SER[d][nm][3]) for d in DAYS if nm in SER[d])
    if g in ('선물 투자자', '주식선물 투자자', '현물 투자자(코스피)', '현물 투자자(코스닥)', '프로그램') or nm.startswith(('체결', '큰 체결', '선물 미결제')):
        c10 = [asof(d, nm, S10) for d in DAYS]; feat(nm + ' 누적', g, 's', u, c10)
        for lab, a, b in (('첫 30분(~09:30)', 0, 34200), ('09:30→10:00', 34200, S10), ('09:50→10:00', 35400, S10)):
            x = [(asof(d, nm, b) - (asof(d, nm, a) if a else 0.0)) for d in DAYS]; feat(f'{nm} {lab}', g, 's', u, x)
# 외국인 선물: 총량·비중·흔들림
def fr(d):
    f = RAW[d]; q = f[(f.s < S10) & (f.s >= S10 - STALE)]; b = pd.to_numeric(q['f_frgn_shnu_vol'], errors='coerce').dropna(); s = pd.to_numeric(q['f_frgn_seln_vol'], errors='coerce').dropna()
    return (float(b.iloc[-1]), float(s.iloc[-1])) if len(b) and len(s) else (np.nan, np.nan)
FR = [fr(d) for d in DAYS]; feat('외국인 선물 매수+매도 총량', '선물 투자자', 'm', '계약', [a + b for a, b in FR]); feat('외국인 순매수 ÷ 총량', '선물 투자자', 's', '%', [100 * (a - b) / (a + b) if a + b else np.nan for a, b in FR])
feat('외국인 순매수 크기(절대값)', '선물 투자자', 'm', '계약', [abs(d['v0']) for d in FUTD])
def path(d, nm, a, b, step=60):
    return np.array([asof(d, nm, s, 200) for s in range(a, b + 1, step)])
rt, fl, ag, sm = [], [], [], []
for i, d in enumerate(DAYS):
    p = path(d, '선물 외국인', 32700, S10); p = p[np.isfinite(p)]; q = SIDE[i] * p
    rt.append(q[-1] - q.max() if len(q) else np.nan); sg = np.sign(p[p != 0]); fl.append(int((np.diff(sg) != 0).sum()) if len(sg) > 1 else 0)
    k = 0
    for x in q[::-1]:
        if x > 0: k += 1
        else: break
    ag.append(k); dq = np.diff(q); sm.append(100 * float((dq > 0).mean()) if len(dq) else np.nan)
feat('외국인 누적이 아침 최고에서 물러난 정도(우리 쪽 기준)', '선물 투자자', 'a', '계약', rt); feat('외국인 누적 부호가 바뀐 횟수(09:05~10:00)', '선물 투자자', 'm', '번', fl)
feat('외국인 부호가 이어진 시간', '선물 투자자', 'm', '분', ag); feat('외국인이 우리 쪽으로 늘린 분의 비율', '선물 투자자', 'a', '%', sm)
# 호가
def spr(d, w):
    q = SPR[d]
    if q is None: return (np.nan, np.nan)
    q = q[(q.kind == 'fut') & (q.s < S10) & (q.s >= S10 - w)]; b, a = pd.to_numeric(q.bid_q, errors='coerce'), pd.to_numeric(q.ask_q, errors='coerce'); ok = (b + a) > 0
    return (float(((b - a) / (b + a))[ok].mean()) * 100 if ok.sum() else np.nan, float((pd.to_numeric(q.ask, errors='coerce') - pd.to_numeric(q.bid, errors='coerce'))[ok].mean()) if ok.sum() else np.nan)
feat('선물 1호가 잔량 쏠림(최근 5분 평균)', '체결·호가', 's', '%', [spr(d, 300)[0] for d in DAYS]); feat('선물 1호가 잔량 쏠림(최근 30분 평균)', '체결·호가', 's', '%', [spr(d, 1800)[0] for d in DAYS])
feat('선물 호가 벌어짐(최근 30분)', '체결·호가', 'm', 'p', [spr(d, 1800)[1] for d in DAYS])
feat('선물−현물 괴리(10:00)', '체결·호가', 's', '%p', [asof(d, '선물−현물 괴리', S10) for d in DAYS]); feat('선물−현물 괴리 변화 09:30→10:00', '체결·호가', 's', '%p', [asof(d, '선물−현물 괴리', S10) - asof(d, '선물−현물 괴리', 34200) for d in DAYS])


def optv(d, sec):
    q = OPT[d]
    if q is None: return {}
    w = q[(q.s < sec) & (q.s >= sec - STALE)]
    if not len(w): return {}
    w = w.groupby('code').tail(1); k = asof(d, '선물 값', sec); f = RAW[d]; z = f[(f.s < sec) & (f.s >= sec - STALE)]; sp = pd.to_numeric(z['k200'], errors='coerce').dropna()
    if not len(sp): return {}
    sp = float(sp.iloc[-1]); r = {}
    for c in ('vol', 'oi', 'oi_chg', 'iv', 'cur', 'K'): w[c] = pd.to_numeric(w[c], errors='coerce')
    pv, cv = float(w[w.cp == 'P'].vol.sum()), float(w[w.cp == 'C'].vol.sum())
    if pv > 0 and cv > 0: r['cpv'] = math.log(cv / pv)
    r['vol'] = pv + cv; om = w[w.kind == 'om']
    if len(om):
        near = om[(om.K - sp).abs() <= 5]; r['iv'] = float(near.iv[near.iv > 0].mean()) if (near.iv > 0).any() else np.nan
        pp, cc = om[(om.cp == 'P') & (om.K.between(sp * 0.96, sp * 0.985)) & (om.iv > 0)].iv, om[(om.cp == 'C') & (om.K.between(sp * 1.015, sp * 1.04)) & (om.iv > 0)].iv
        if len(pp) and len(cc): r['skew'] = float(pp.mean() - cc.mean())
        r['doi'] = float(om[om.cp == 'C'].oi_chg.sum() - om[om.cp == 'P'].oi_chg.sum())
    return r
O10 = [optv(d, S10) for d in DAYS]; O930 = [optv(d, 34200) for d in DAYS]; gk = lambda o, k: o.get(k, np.nan)
feat('옵션 콜÷풋 거래량(로그)', '옵션', 's', '', [gk(o, 'cpv') for o in O10]); feat('옵션 콜÷풋 거래량 변화 09:30→10:00', '옵션', 's', '', [gk(a, 'cpv') - gk(b, 'cpv') for a, b in zip(O10, O930)])
feat('옵션 내재변동성(월물 등가격)', '옵션', 'm', '%', [gk(o, 'iv') for o in O10]); feat('옵션 내재변동성 변화 09:30→10:00', '옵션', 's', '%p', [-(gk(a, 'iv') - gk(b, 'iv')) for a, b in zip(O10, O930)])
feat('옵션 풋−콜 비대칭(내재변동성)', '옵션', 's', '%p', [-gk(o, 'skew') for o in O10]); feat('옵션 거래량(10:00 까지)', '옵션', 'm', '계약', [gk(o, 'vol') for o in O10]); feat('콜−풋 미결제 증감', '옵션', 's', '계약', [gk(o, 'doi') for o in O10])


# 값·거래량 — 긴 이력까지
def pv10(d, side=None):
    b = FUT[d]; n = b.i(600)
    if n < 30: return None
    o0, c10, hi, lo = b.o[0], b.c[n - 1], b.h[:n].max(), b.l[:n].min(); r = {}; g = lambda m: b.c[max(0, b.i(m) - 1)]
    r['open'] = (c10 / o0 - 1) * 100; r['r0900'] = (c10 / b.o[min(b.i(540), n - 1)] - 1) * 100
    r['r30'] = (c10 / g(570) - 1) * 100; r['r15'] = (c10 / g(585) - 1) * 100; r['r5'] = (c10 / g(595) - 1) * 100; r['f30'] = (g(570) / o0 - 1) * 100
    r['pos'] = ((c10 - lo) / (hi - lo) - 0.5) * 100 if hi > lo else 0.0; r['rng'] = (hi / lo - 1) * 100; w = b.v[:n]; tp = (b.h[:n] + b.l[:n] + b.c[:n]) / 3
    if w.sum() > 0:
        r['vol'] = float(w.sum()); r['vwap'] = (c10 / float((tp * w).sum() / w.sum()) - 1) * 100; r['updn'] = 100 * float(w[b.c[:n] > b.o[:n]].sum() - w[b.c[:n] < b.o[:n]].sum()) / float(w.sum())
        r['v30'] = 100 * float(w[b.i(570):n].sum() / w.sum())
    lr = np.diff(np.log(b.c[:n])); r['rv'] = float(np.sqrt((lr ** 2).sum()) * 100); r['eff'] = 100 * float(abs(lr.sum()) / np.abs(lr).sum()) if np.abs(lr).sum() > 0 else 0.0
    r['rv15'] = float(np.sqrt((lr[-15:] ** 2).sum()) * 100); r['hi_age'] = float(600 - b.m[int(np.argmax(b.h[:n]))]); r['lo_age'] = float(600 - b.m[int(np.argmin(b.l[:n]))])
    r['dhi'] = (c10 / hi - 1) * 100; r['dlo'] = (c10 / lo - 1) * 100; r['turn'] = int((np.diff(np.sign(lr[lr != 0])) != 0).sum()); r['last_body'] = float(((b.c[n - 5:n] - b.o[n - 5:n]) / b.o[n - 5:n]).sum() * 100)
    p = PREV.get(d)
    if p:
        q = FUT[p]
        if q.code == b.code: r['gap'] = (o0 / q.c[-1] - 1) * 100; r['vs_phi'] = (c10 / q.h.max() - 1) * 100; r['vs_plo'] = (c10 / q.l.min() - 1) * 100; r['vs_pc'] = (c10 / q.c[-1] - 1) * 100
        r['p_ret'] = (q.c[-1] / q.o[0] - 1) * 100; r['p_rng'] = (q.h.max() / q.l.min() - 1) * 100; r['p_pos'] = ((q.c[-1] - q.l.min()) / (q.h.max() - q.l.min()) - 0.5) * 100 if q.h.max() > q.l.min() else 0.0
        k = q.i(870); r['p_last'] = (q.c[-1] / q.o[k] - 1) * 100 if k < len(q.t) else np.nan; r['p_10c'] = (q.c[-1] / q.o[q.i(601)] - 1) * 100
        r['p_vol'] = float(q.v.sum())
    return r


PV = {d: pv10(d) for d in HD}; ks_ = [d for d in HD if PV[d]]
for j, d in enumerate(ks_):                                                                # 앞 20일 가운데 값과 견줌
    for k in ('rng', 'vol', 'rv', 'p_vol'):
        h = [PV[x].get(k) for x in ks_[max(0, j - 20):j]]; h = [x for x in h if x is not None]
        if len(h) >= 10 and PV[d].get(k) is not None: PV[d][k + '_rel'] = PV[d][k] / float(np.median(h))
PVN = [('open', '10:00 까지 선물 등락', 's', '%'), ('r0900', '09:00→10:00 선물 등락', 's', '%'), ('f30', '시가→09:30 선물 등락', 's', '%'), ('r30', '09:30→10:00 선물 등락', 's', '%'), ('r15', '09:45→10:00 선물 등락', 's', '%'), ('r5', '09:55→10:00 선물 등락', 's', '%'),
       ('pos', '아침 범위 안 자리(가운데 0)', 's', '%'), ('vwap', '거래량가중평균과의 거리', 's', '%'), ('updn', '오른 분−내린 분 거래량', 's', '%'), ('last_body', '마지막 5분 봉 몸통 합', 's', '%'), ('gap', '밤사이 갭(선물)', 's', '%'), ('vs_pc', '전날 종가와의 거리', 's', '%'),
       ('vs_phi', '전날 고가와의 거리', 's', '%'), ('vs_plo', '전날 저가와의 거리', 's', '%'), ('p_ret', '전날 시가→종가 등락', 's', '%'), ('p_pos', '전날 종가 자리(가운데 0)', 's', '%'), ('p_last', '전날 14:30→마감 등락', 's', '%'), ('p_10c', '전날 10:01→마감 등락', 's', '%'),
       ('rng', '아침 고가−저가 폭', 'm', '%'), ('rng_rel', '아침 폭 ÷ 앞 20일 가운데 값', 'm', '배'), ('vol_rel', '아침 거래량 ÷ 앞 20일 가운데 값', 'm', '배'), ('v30', '09:30 뒤 거래량 비중', 'm', '%'), ('rv', '아침 흔들림(1분 변동성)', 'm', '%'), ('rv_rel', '아침 흔들림 ÷ 앞 20일', 'm', '배'),
       ('rv15', '마지막 15분 흔들림', 'm', '%'), ('eff', '아침 한쪽으로 간 정도(효율)', 'm', '%'), ('turn', '1분 등락이 뒤집힌 횟수', 'm', '번'), ('p_rng', '전날 고가−저가 폭', 'm', '%'), ('p_vol_rel', '전날 거래량 ÷ 앞 20일', 'm', '배')]
for k, nm, kd, u in PVN: feat(nm, '값·거래량', kd, u, [(PV.get(d) or {}).get(k, np.nan) for d in DAYS], hist={d: PV[d][k] for d in ks_ if PV[d].get(k) is not None and np.isfinite(PV[d][k])})
al = lambda d, s, up, dn: PV[d][up] if s > 0 else PV[d][dn]
for nm, u, fn in (('우리 쪽 아침 끝(고점·저점)까지 남은 거리', '%', lambda d, s: -PV[d]['dhi'] if s > 0 else PV[d]['dlo']), ('반대쪽 아침 끝(저점·고점)까지 거리', '%', lambda d, s: PV[d]['dlo'] if s > 0 else -PV[d]['dhi']),
                  ('우리 쪽 아침 끝이 찍힌 뒤 지난 시간', '분', lambda d, s: PV[d]['hi_age'] if s > 0 else PV[d]['lo_age'])):
    feat(nm, '값·거래량', 'a', u, [fn(d, SIDE[i]) for i, d in enumerate(DAYS)], hista={(d, s): fn(d, s) for d in ks_ for s in (1, -1)})

for nm, u, fn in (('전날 반대쪽 끝(매수=저가 · 매도=고가)에서 온 거리', '%', lambda d, s: PV[d]['vs_plo'] if s > 0 else -PV[d]['vs_phi']), ('전날 우리 쪽 끝(매수=고가 · 매도=저가)을 넘은 정도', '%', lambda d, s: PV[d]['vs_phi'] if s > 0 else -PV[d]['vs_plo'])):
    feat(nm, '값·거래량', 'a', u, [fn(d, SIDE[i]) if 'vs_plo' in (PV.get(d) or {}) else np.nan for i, d in enumerate(DAYS)], hista={(d, s): fn(d, s) for d in ks_ if 'vs_plo' in PV[d] for s in (1, -1)})

# 매물대 — KODEX 200 1분봉으로(월물이 바뀌어도 이어짐)
EDS = sorted(ETF)
def vprof(d, n):
    j = EDS.index(d); ds = EDS[max(0, j - n):j]
    if len(ds) < n: return None
    px = np.concatenate([(ETF[x].h + ETF[x].l + ETF[x].c) / 3 for x in ds]); v = np.concatenate([ETF[x].v for x in ds]); st = px.mean() * 0.00125
    b = np.floor(px / st).astype(int); lo = b.min(); h = np.bincount(b - lo, weights=v); return h, lo, st
VPF = {}
for d in EDS:
    b = ETF[d]; n = b.i(600)
    if n < 20: continue
    p = b.c[n - 1]; r = {}
    for w in (1, 5, 20):
        q = vprof(d, w)
        if q is None: continue
        h, lo, st = q; k = int(np.argmax(h)); poc = (k + lo + 0.5) * st; r[f'poc{w}'] = (p / poc - 1) * 100; a, z, tot = k, k, h.sum()
        while h[a:z + 1].sum() < 0.7 * tot:
            l_, r_ = (h[a - 1] if a > 0 else -1), (h[z + 1] if z + 1 < len(h) else -1)
            if r_ >= l_: z += 1
            else: a -= 1
        vah, val = (z + lo + 1) * st, (a + lo) * st; r[f'va{w}'] = (p / vah - 1) * 100 if p > vah else (p / val - 1) * 100 if p < val else 0.0
        c = (np.arange(len(h)) + lo + 0.5) * st; r[f'ovh{w}'] = 100 * float(h[(c > p) & (c <= p * 1.01)].sum() / tot); r[f'und{w}'] = 100 * float(h[(c < p) & (c >= p * 0.99)].sum() / tot)
    if len(EDS[:EDS.index(d)]) >= 20:
        cl = [ETF[x].c[-1] for x in EDS[EDS.index(d) - 20:EDS.index(d)]]; r['ma5'] = (p / np.mean(cl[-5:]) - 1) * 100; r['ma20'] = (p / np.mean(cl) - 1) * 100; r['mom3'] = (cl[-1] / cl[-4] - 1) * 100; r['mom5'] = (cl[-1] / cl[-6] - 1) * 100
    VPF[d] = r
for k, nm in (('poc1', '전날 최대 매물 값과의 거리'), ('poc5', '5일 최대 매물 값과의 거리'), ('poc20', '20일 최대 매물 값과의 거리'), ('va1', '전날 매물 70% 구간 벗어난 정도'), ('va5', '5일 매물 70% 구간 벗어난 정도'), ('va20', '20일 매물 70% 구간 벗어난 정도'),
              ('ma5', '5일 평균과의 거리'), ('ma20', '20일 평균과의 거리'), ('mom3', '앞 3일 등락'), ('mom5', '앞 5일 등락')):
    feat(nm, '매물대·추세', 's', '%', [VPF.get(d, {}).get(k, np.nan) for d in DAYS], hist={d: r[k] for d, r in VPF.items() if k in r})
for w in (5, 20):
    fn = lambda d, s: (VPF[d][f'ovh{w}'] - VPF[d][f'und{w}']) * s
    feat(f'{w}일 매물: 우리 앞 1% 안 − 우리 뒤 1% 안', '매물대·추세', 'a', '%p', [fn(d, SIDE[i]) if f'ovh{w}' in VPF.get(d, {}) else np.nan for i, d in enumerate(DAYS)], hista={(d, s): fn(d, s) for d, r in VPF.items() if f'ovh{w}' in r for s in (1, -1)})

# 종목 폭·대형주 — 긴 이력
for key, nm, kd, u in (('up_o', '오른 종목 비율(시가 대비, 50 기준)', 's', '%p'), ('up_p', '오른 종목 비율(전날 종가 대비, 50 기준)', 's', '%p'), ('ew', '500종목 평균 등락(시가 대비)', 's', '%'), ('cw', '코스피(합성) 등락(시가 대비)', 's', '%'), ('big', '거래대금 상위 10종목 등락', 's', '%'),
                       ('s5', '삼성전자 등락(시가 대비)', 's', '%'), ('hx', 'SK하이닉스 등락(시가 대비)', 's', '%'), ('disp', '종목마다 흩어진 정도', 'm', '%')):
    h = {d: lead_at(d, key, 600) - (50 if key.startswith('up') else 0) for d in LEAD}; h = {d: v for d, v in h.items() if np.isfinite(v)}; feat(nm, '종목 폭·대형주', kd, u, [h.get(d, np.nan) for d in DAYS], hist=h)
h = {d: lead_at(d, 'ew', 600) - lead_at(d, 'cw', 600) for d in LEAD}; feat('작은 종목 − 큰 종목(평균 등락 − 지수 등락)', '종목 폭·대형주', 's', '%p', [h.get(d, np.nan) for d in DAYS], hist=h)
h = {d: lead_at(d, 'up_o', 600) - lead_at(d, 'up_o', 570) for d in LEAD}; feat('오른 종목 비율 변화 09:30→10:00', '종목 폭·대형주', 's', '%p', [h.get(d, np.nan) for d in DAYS], hist=h)
if len(LVX):
    LVX['m'] = LVX.time.astype(int) // 10000 * 60 + LVX.time.astype(int) // 100 % 100; q = LVX[LVX.m < 600].assign(a=lambda x: x.v.astype(float) * x.c.astype(float)).groupby(['date', 'code']).a.sum().unstack()
    r = np.log(q['122630'] / q['252670']); r = r - r.rolling(20, min_periods=10).median().shift(1); feat('레버리지÷인버스2배 거래대금(앞 20일 대비)', '종목 폭·대형주', 's', '', [float(r.get(d, np.nan)) for d in DAYS], hist={d: float(v) for d, v in r.dropna().items()})

# 일별 표(밤사이·프리마켓·전날 옵션·변동성)와 일별 투자자
IT = pd.read_csv(f'{A.main}/reach/out/intra_table.csv').set_index('date')
def tab(c, nm, grp, kd, u, sgn=1.0, cen=None):
    if c not in IT: return
    x = pd.to_numeric(IT[c], errors='coerce').dropna() * sgn
    if cen: x = x - x.rolling(20, min_periods=10).median().shift(1); x = x.dropna()
    feat(nm, grp, kd, u, [float(x.get(d, np.nan)) for d in DAYS], hist={d: float(v) for d, v in x.items()})
for a_ in (('night', '야간선물 등락(간밤)', '밤사이·해외', 's', '%'), ('us_on', '간밤 S&P500', '밤사이·해외', 's', '%'), ('vix_on', '간밤 VIX(반대로)', '밤사이·해외', 's', '%', -1.0), ('gap', '현물 시가 갭', '밤사이·해외', 's', '%'), ('pm10', '프리마켓 08:10 대형주 묶음', '밤사이·해외', 's', '%'),
           ('pm50', '프리마켓 08:50 대형주 묶음', '밤사이·해외', 's', '%'), ('park', '20일 하루 폭(변동성)', '값·거래량', 'm', '%'), ('rv', '20일 실현 변동성', '값·거래량', 'm', '%'), ('iv', '전날 내재변동성(VKOSPI 쪽)', '옵션', 'm', '%'), ('ivchg', '전날 내재변동성 변화(반대로)', '옵션', 's', '%p', -1.0),
           ('ivrv', '내재 ÷ 실현 변동성', '옵션', 'm', '배'), ('1000_oimd', '옵션이 보는 오늘 하루 폭(10:00)', '옵션', 'm', '%'), ('1000_odimd', '옵션이 보는 하루 폭 변화(09:30 대비)', '옵션', 'm', '%p')): tab(*a_)
tab('pcr', '전날 콜÷풋 거래량(앞 20일 대비)', '옵션', 's', '', -1.0, True); tab('1000_opcr', '등가격 콜÷풋 거래량(10:00, 앞 20일 대비)', '옵션', 's', '', -1.0, True); tab('bdev', '전날 선물 괴리(평소 대비)', '체결·호가', 's', '%p', 1.0, True); tab('1000_bdev', '선물 괴리(10:00, 평소 대비)', '체결·호가', 's', '%p')
tab('prog_na', '전날 프로그램 비차익', '전날 투자자', 's', ''); tab('prog_ar', '전날 프로그램 차익', '전날 투자자', 's', '')
PX = pd.read_csv(f'{A.main}/fo/data/px.csv').pivot_table(index='date', columns='sym', values='close'); PXR = PX.pct_change(fill_method=None) * 100; PO = pd.read_csv(f'{A.main}/fo/data/px.csv').pivot_table(index='date', columns='sym', values='open')
def us_prev(sym, sgn=1.0):
    r = PXR[sym].dropna(); ds = list(r.index); out = {}
    for d in HD:
        i = bisect_left(ds, d) - 1
        if i >= 0 and (pd.Timestamp(d) - pd.Timestamp(ds[i])).days <= 5: out[d] = float(r.iloc[i]) * sgn
    return out
for sym, nm, sg in (('ndx', '간밤 나스닥100', 1), ('sox', '간밤 필라델피아 반도체', 1), ('ewy', '간밤 한국 ETF(EWY)', 1), ('dia', '간밤 다우 ETF', 1), ('usdkrw', '전날 원/달러(반대로)', -1)):
    h = us_prev(sym, sg); feat(nm, '밤사이·해외', 's', '%', [h.get(d, np.nan) for d in DAYS], hist=h)
UX = {}
for p in sorted(glob.glob(f'{A.us}/x/20??-??/*.csv.gz')): UX[os.path.basename(p)[:10]] = p
def us_after(d, sym):
    """미국 정규장 끝(한국 06:00)→ 09:00 앞 마지막 값(애프터마켓)"""
    ps = [k for k in UX if k < d]
    if not ps: return np.nan
    k = max(ps)
    if (pd.Timestamp(d) - pd.Timestamp(k)).days > 4: return np.nan
    if k not in AT: AT[k] = pd.read_csv(UX[k])
    q = AT[k]; q = q[q.sym == sym]; a = q[q.ny.str[-5:] <= '15:59']; b = q[q.ny.str[-5:] > '16:00']
    return (float(b.close.iloc[-1]) / float(a.close.iloc[-1]) - 1) * 100 if len(a) and len(b) else np.nan
for sym in ('EWY', 'QQQ', 'NVDA', 'MU'): feat(f'미국 마감 뒤 {sym}(06~09시)', '밤사이·해외', 's', '%', [us_after(d, sym) for d in DAYS])
INV = pd.read_csv(f'{A.deriv}/deriv/data/inv_daily.csv.gz', dtype=str); numc = lambda s: pd.to_numeric(s.astype(str).str.replace(',', ''), errors='coerce'); INV['d'] = INV.TRD_DD.str.replace('/', '-')
CD = [('금융투자', 'A01'), ('보험', 'A02'), ('투신', 'A03'), ('사모', 'A04'), ('은행', 'A05'), ('연기금', 'A06'), ('기타법인', 'A08'), ('개인', 'A09'), ('외국인', 'A10')]
def prevd(ser):
    s = ser.dropna().sort_index(); ds = list(s.index); out = {}
    for d in HD:
        i = bisect_left(ds, d) - 1
        if i >= 0 and (pd.Timestamp(d) - pd.Timestamp(ds[i])).days <= 6: out[d] = float(s.iloc[i])
    return out
DAYINV = {}
q = INV[(INV['상품'] == 'FUK2I') & (INV['장구분'] == '정규') & (INV['상세'] == 'Y')].set_index('d')
for nm, c in CD:
    s = numc(q[c]) / 1e8; DAYINV[nm] = s; h = prevd(s); feat(f'전날 선물 {nm}', '전날 투자자', 's', '억원', [h.get(d, np.nan) for d in DAYS], hist=h)
q = INV[(INV['상품'] == 'FUK2I') & (INV['장구분'] == '야간')].set_index('d')
for nm, c in (('외국인', 'A12'), ('기관합계', 'A07'), ('개인', 'A09')):
    s = numc(q[c]) / 1e8; h = {d: float(s[d]) for d in HD if d in s.index and np.isfinite(s[d])}; feat(f'간밤 야간선물 {nm}', '밤사이·해외', 's', '억원', [h.get(d, np.nan) for d in DAYS], hist=h)
for prod, lab in (('OPK2I', '월물 옵션'), ('OPWKM', '월 위클리 옵션'), ('OPWKI', '목 위클리 옵션')):
    C_, P_ = (INV[(INV['상품'] == prod) & (INV['권리'] == r) & (INV['장구분'] == '정규') & (INV['상세'].isna())].drop_duplicates('d').set_index('d') for r in 'CP')
    for nm, c in (('외국인', 'A12'), ('기관합계', 'A07'), ('개인', 'A09')):
        s = (numc(C_[c]) - numc(P_[c])) / 1e8; h = prevd(s); feat(f'전날 {lab} {nm}(콜−풋)', '전날 투자자', 's', '억원', [h.get(d, np.nan) for d in DAYS], hist=h)
PG = pd.read_csv(f'{A.deriv}/deriv/data/program_daily.csv.gz', dtype=str); s = numc(PG[PG.ITM_TP_NM == '전체'].set_index('날짜').NETBID_TRDVAL) / 1e8; h = prevd(s[~s.index.duplicated()]); feat('전날 프로그램 전체', '전날 투자자', 's', '억원', [h.get(d, np.nan) for d in DAYS], hist=h)
# 달력
HOL = [pd.Timestamp(d) for d in HD]
def cal(d):
    t = pd.Timestamp(d); y, m = t.year, t.month; th = [pd.Timestamp(y, m, x) for x in range(1, 32) if x <= pd.Period(d[:7]).days_in_month and pd.Timestamp(y, m, x).weekday() == 3][1]
    return dict(wd=t.weekday(), wk=float(t.weekday() in (0, 3)), exp=float((th - t).days), gapd=float((t - pd.Timestamp(PREV[d])).days) if d in PREV else np.nan, dom=float(t.day))
CAL = {d: cal(d) for d in HD}
feat('옵션 만기 요일(월·목)', '달력', 'm', '', [CAL[d]['wk'] for d in DAYS], hist={d: CAL[d]['wk'] for d in HD}); feat('그달 둘째 목요일까지 남은 날', '달력', 'm', '일', [CAL[d]['exp'] for d in DAYS], hist={d: CAL[d]['exp'] for d in HD})
feat('앞 거래일과의 날 수(쉰 날)', '달력', 'm', '일', [CAL[d]['gapd'] for d in DAYS], hist={d: CAL[d]['gapd'] for d in HD if np.isfinite(CAL[d]['gapd'])})
for k in range(5): feat(f'{WDK[k]}요일', '달력', 'm', '', [float(CAL[d]['wd'] == k) for d in DAYS], hist={d: float(CAL[d]['wd'] == k) for d in HD})
feat('앞 거래가 손실이었나', '달력', 'm', '', [np.nan] + [float(x) for x in LOSS[:-1]]); feat('앞 거래와 방향이 같은가', '달력', 'm', '', [np.nan] + [float(SIDE[i] == SIDE[i - 1]) for i in range(1, N)]); feat('방향(매수 1 · 매도 0)', '달력', 'm', '', (SIDE > 0).astype(float))
# 다른 판 방향(엔진으로 뽑은 값)
if A.boards and os.path.exists(A.boards):
    BD = json.load(open(A.boards, encoding='utf-8'));
    for k, nm in BD['names'].items():
        h = {d: float(v) for d, v in BD['calls'].get(k, {}).items() if d in PREV and v}; vals = [float(BD['calls'].get(k, {}).get(d, 0) or 0) for d in DAYS]
        if sum(1 for x in vals if x) >= 6: feat('판: ' + nm, '다른 판', 's', '', vals, hist=h if len(h) >= 60 else None)
print('10:00 값', len(F), '가지 ·', pd.Series([f['grp'] for f in F.values()]).value_counts().to_dict())

# ─────────────────────────────── ① 다른 점: 손실 5일 ↔ 이긴 날
FN = list(F); AL = np.array([F[n]['v'] * (SIDE if F[n]['kind'] == 's' else 1) for n in FN]); NET = BASE['close']      # AL = 우리 쪽 기준 값
COMB = np.array([[1 if i in c else 0 for i in range(N)] for c in itertools.combinations(range(N), int(LOSS.sum()))], np.int8)


def ranks(X):
    R = np.full(X.shape, np.nan)
    for i, x in enumerate(X):
        ok = np.isfinite(x); R[i, ok] = pd.Series(x[ok]).rank().to_numpy()
    return R


def ranksum(X, lab, combs):
    """행마다 손실 날의 순위 합 → 표준화 z(자리 묶임 감안). combs 모든 자리바꿈에서의 |z| 최대 분포까지"""
    R = ranks(X); ok = np.isfinite(R); R0 = np.where(ok, R, 0.0); nn = ok.sum(1).astype(float); mu = np.where(nn > 0, R0.sum(1) / np.maximum(nn, 1), 0); var = np.where(ok, (R - mu[:, None]) ** 2, 0).sum(1) / np.maximum(nn - 1, 1)
    def z(Lb):                                                                             # Lb: (경우, 날) 0/1
        n1 = Lb @ ok.T.astype(float); s = Lb @ R0.T; n2 = nn - n1; sd = np.sqrt(np.maximum(var * n1 * n2 / np.maximum(nn, 1), 1e-12)); q = (s - n1 * mu) / sd; q[(n1 < 3) | (n2 < 5) | (var <= 0)] = 0.0; return q
    zo = z(lab[None, :].astype(float))[0]; Z = z(combs.astype(float)); p1 = (np.abs(Z) >= np.abs(zo) - 1e-9).mean(0); mx = np.sort(np.abs(Z).max(1)); pf = np.array([(mx >= abs(v) - 1e-9).mean() for v in zo])
    auc = []
    for i in range(len(X)):
        a, b = X[i][lab & ok[i]], X[i][~lab & ok[i]]; auc.append(np.nan if not len(a) or not len(b) else float(((a[:, None] > b[None, :]).mean() + 0.5 * (a[:, None] == b[None, :]).mean())))
    return zo, p1, pf, np.array(auc), mx


zo, p1, pf, auc, mx = ranksum(AL, LOSS, COMB)
# 수익률과의 순위 상관
def spear(X, y, P):
    R = ranks(X); ok = np.isfinite(R); out, pv, best = [], [], np.zeros(P.shape[0]);
    for i in range(len(X)):
        o = ok[i]; rx = R[i, o] - R[i, o].mean(); sx = math.sqrt((rx ** 2).sum())
        if sx == 0 or o.sum() < 12: out.append(np.nan); pv.append(np.nan); continue
        def cc(Y): ry = Y[:, o]; ry = np.argsort(np.argsort(ry, axis=1), axis=1).astype(float); ry -= ry.mean(1, keepdims=True); return (ry @ rx) / (sx * np.sqrt((ry ** 2).sum(1)))
        c = float(cc(y[None, :])[0]); cp = cc(P); out.append(c); pv.append(float((np.abs(cp) >= abs(c) - 1e-9).mean())); best = np.maximum(best, np.abs(cp) * math.sqrt(o.sum() - 1))
    out = np.array(out); return out, np.array(pv), np.array([np.nan if not np.isfinite(c) else float((best >= abs(c) * math.sqrt(ok[i].sum() - 1) - 1e-9).mean()) for i, c in enumerate(out)])


PM = np.array([RNG.permutation(NET) for _ in range(20000)]); rho, prho, pfrho = spear(AL, NET, PM)
# 긴 이력: 매수·매도 두 방향 모두 → 우리 쪽 값과 우리 쪽 수익(10:01→마감)
Y10 = {d: (FUT[d].c[-1] / FUT[d].o[FUT[d].i(601)] - 1) * 100 for d in HD if FUT[d].i(601) < len(FUT[d].t)}


def longh(f):
    """→ dict(n 날 수, 우리 쪽일 때·반대쪽일 때 평균 수익(우리 쪽 기준), 순위 상관 t, 앞·뒤 절반 부호). 크기만 있는 값은 |움직임| 과의 상관"""
    if f['kind'] == 'm':
        if not f['hist']: return None
        ds = [d for d in f['hist'] if d in Y10 and d < DAYS[0]]
        if len(ds) < 60: return None
        x, y = np.array([f['hist'][d] for d in ds]), np.abs([Y10[d] for d in ds]); r = pd.Series(x).rank().corr(pd.Series(y).rank()); return dict(n=len(ds), kind='크기', r=f1(r, 3), t=f1(r * math.sqrt(len(ds) - 2) / math.sqrt(max(1e-9, 1 - r * r)), 2))
    if f['kind'] == 's':
        if not f['hist']: return None
        ds = [d for d in f['hist'] if d in Y10 and d < DAYS[0]]; x, y = np.array([f['hist'][d] for d in ds], float), np.array([Y10[d] for d in ds])
        if len(ds) < 60: return None
        g = np.sign(x) * y; g = g[x != 0]; hh = len(g) // 2; rr = (np.abs(x) > np.nanmedian(np.abs(x)))[x != 0]
        return dict(n=int(len(g)), kind='방향', with_=f1(g.mean(), 4), t=f1(g.mean() / (g.std(ddof=1) / math.sqrt(len(g))), 2), h1=f1(g[:hh].mean(), 4), h2=f1(g[hh:].mean(), 4), big=f1(g[rr].mean(), 4), win=f1(100 * (g > 0).mean(), 1))
    if f['kind'] == 'a' and f['hista']:
        ks = [k for k in f['hista'] if k[0] in Y10 and k[0] < DAYS[0]]
        if len(ks) < 120: return None
        x, y = np.array([f['hista'][k] for k in ks], float), np.array([k[1] * Y10[k[0]] for k in ks]); r = pd.Series(x).rank().corr(pd.Series(y).rank()); return dict(n=len(ks) // 2, kind='자리', r=f1(r, 3), t=f1(r * math.sqrt(len(ks) / 2 - 2) / math.sqrt(max(1e-9, 1 - r * r)), 2))
    return None


CB2 = np.array([[1 if i in c else 0 for i in range(N)] for c in itertools.combinations(range(N), int(DEEP.sum()))], np.int8); z2, p2, pf2, auc2, _ = ranksum(AL, DEEP, CB2)
LH = {n: longh(F[n]) for n in FN}; CON = []
for i, n in enumerate(FN):
    x = AL[i]; ok = np.isfinite(x); a, b = x[ok & LOSS], x[ok & ~LOSS]; f = F[n]; dirn = f['kind'] in 's'
    CON.append(dict(name=n, grp=f['grp'], kind=f['kind'], unit=f['unit'], n=int(ok.sum()), nl=len(a), loss=f1(np.median(a)) if len(a) else None, win=f1(np.median(b)) if len(b) else None, lmin=f1(a.min()) if len(a) else None, lmax=f1(a.max()) if len(a) else None,
                    lwith=int((a > 0).sum()) if dirn else None, wwith=int((b > 0).sum()) if dirn else None, nw=len(b), auc=f1(auc[i], 3), z=f1(zo[i], 2), p=f1(p1[i], 4), pfam=f1(pf[i], 3), rho=f1(rho[i], 3), prho=f1(prho[i], 4), prhofam=f1(pfrho[i], 3), pdeep=f1(p2[i], 4), pdeepfam=f1(pf2[i], 3), aucdeep=f1(auc2[i], 3), long=LH[n], vals=[f1(v) for v in f['v']]))
CON.sort(key=lambda r: (r['p'] if r['p'] is not None else 9, -abs(r['z'] or 0)))
exp05 = float((np.abs(ranksum(AL, LOSS, COMB[:1])[0]) >= 0).sum())
print('다른 점: 우연 확률 0.05 이하', sum(r['p'] <= 0.05 for r in CON), '/', len(CON), '· 한꺼번에 본 것 감안 0.10 이하', sum(r['pfam'] <= 0.10 for r in CON), '· 수익률 상관 감안 0.10 이하', sum((r['prhofam'] or 9) <= 0.10 for r in CON))
for r in CON[:30]: print(f"  {r['grp']} | {r['name']} | 손실 {r['loss']} 이김 {r['win']} {r['unit']} | 우리 쪽 {r['lwith']}/{r['nl']} · {r['wwith']}/{r['nw']} | AUC {r['auc']} p {r['p']} 감안 {r['pfam']} | 상관 {r['rho']} p {r['prho']} 감안 {r['prhofam']} | 긴 이력 {r['long']}")

# 날마다의 특이점: 그날 값이 이긴 날들의 범위 밖인 것(이긴 날은 자기를 뺀 나머지 이긴 날과 견줌)
ODD = {}; ncnt = []
for i, d in enumerate(DAYS):
    w = ~LOSS.copy(); w[i] = False; r_ = []
    for k, n in enumerate(FN):
        x = AL[k]; v = x[i]; b = x[w & np.isfinite(x)]
        if not np.isfinite(v) or len(b) < 8 or len(set(b)) < 5: continue
        md = float(np.median(b)); sp_ = float(np.quantile(b, 0.75) - np.quantile(b, 0.25)) or float(b.std()) or 1.0
        if v < b.min() or v > b.max(): r_.append((abs(v - md) / sp_, n, f1(F[n]['v'][i]), f1(v), f1(md), f1(b.min()), f1(b.max()), F[n]['grp'], F[n]['unit'], F[n]['kind']))
    r_.sort(reverse=True); ODD[d] = [dict(z=f1(q[0], 1), name=q[1], raw=q[2], v=q[3], med=q[4], lo=q[5], hi=q[6], grp=q[7], unit=q[8], kind=q[9]) for q in r_]; ncnt.append(len(r_))
print('이긴 날 범위를 벗어난 값의 수', {d[5:]: c for d, c in zip(DAYS, ncnt)}, '· 손실 날 평균', round(float(np.mean(np.array(ncnt)[LOSS])), 1), '· 이긴 날 평균', round(float(np.mean(np.array(ncnt)[~LOSS])), 1))
for d, l in zip(DAYS, LOSS):
    if l: print('  ', d, [(q['name'], q['raw'], q['unit'], '이긴 날', q['lo'], '~', q['hi']) for q in ODD[d][:7]])

# ─────────────────────────────── ② 들어간 뒤: 시각마다 투자자별 변화 ↔ 남은 수익
CK = [605, 610, 615, 620, 630, 645, 660, 690, 720, 780, 840]; CKL = [f'{m // 60:02d}:{m % 60:02d}' for m in CK]
REST = np.full((len(CK), N), np.nan)                                                        # 그 시각(다음 분 시가)부터 마감까지 우리 쪽 등락
for i, d in enumerate(DAYS):
    b = FUT[d]
    for k, m in enumerate(CK):
        j = b.i(m + 1)
        if j < len(b.t) and b.m[-1] > m: REST[k, i] = SIDE[i] * (b.c[-1] / b.o[j] - 1) * 100
PN = [n for n in names if n != '선물−현물 괴리']; DLT = {}                                   # 이름 → (시각, 날) 10:00 부터의 변화(우리 쪽 기준)
for n in PN:
    M = np.full((len(CK), N), np.nan)
    for i, d in enumerate(DAYS):
        a = asof(d, n, S10)
        for k, m in enumerate(CK): M[k, i] = SIDE[i] * (asof(d, n, m * 60, 240) - a)
    if np.isfinite(M).sum(1).max() >= 12: DLT[n] = M
UNR = np.array([[SIDE[i] * (FUT[d].c[max(0, FUT[d].i(m) - 1)] / FUT[d].o[FUT[d].i(601)] - 1) * 100 for i, d in enumerate(DAYS)] for m in CK]); DLT['선물 값(들어간 뒤 손익)'] = UNR
POST = []; Xs, Ys, meta = [], [], []
for n, M in DLT.items():
    for k in range(len(CK)):
        ok = np.isfinite(M[k]) & np.isfinite(REST[k])
        if ok.sum() < 12: continue
        x, l = M[k][ok], LOSS[ok]; r = pd.Series(x).rank().corr(pd.Series(REST[k][ok]).rank()); a, b = x[l], x[~l]
        POST.append(dict(name=n, t=CKL[k], n=int(ok.sum()), rho=f1(r, 3), lwith=int((a > 0).sum()), nl=int(l.sum()), wwith=int((b > 0).sum()), nw=int((~l).sum()), lmed=f1(np.median(a)) if len(a) else None, wmed=f1(np.median(b)) if len(b) else None)); Xs.append(M[k]); Ys.append(k); meta.append(len(POST) - 1)
XS = np.array(Xs); zq, pq, pqf, aq, _ = ranksum(XS, LOSS, COMB)
for q, i in enumerate(meta): POST[i].update(p=f1(pq[q], 4), pfam=f1(pqf[q], 3), auc=f1(aq[q], 3))
PK = np.array([RNG.permutation(N) for _ in range(4000)]); prest = []
for q, i in enumerate(meta):                                                               # 남은 수익과의 상관 — 날짜를 바꿔 끼운 것과 견줌
    k = Ys[q]; x, y = XS[q], REST[k]; ok = np.isfinite(x) & np.isfinite(y); rx = pd.Series(x[ok]).rank().to_numpy(); rx = rx - rx.mean(); ry = pd.Series(y[ok]).rank().to_numpy(); n_ = int(ok.sum()); ps = np.array([RNG.permutation(n_) for _ in range(2000)]); c0 = abs((rx * (ry - ry.mean())).sum()); cp = np.abs((ry[ps] - ry.mean()) @ rx); POST[i]['prho'] = f1((cp >= c0 - 1e-9).mean(), 4)
POST.sort(key=lambda r: (r['prho'], r['p'])); print('들어간 뒤 칸', len(POST), '· 남은 수익과 우연 확률 0.05 이하', sum(r['prho'] <= 0.05 for r in POST), f'(우연이면 {len(POST) * 0.05:.0f} 쯤) · 손실 가름 0.05 이하', sum((r['p'] or 9) <= 0.05 for r in POST))
for r in POST[:25]: print('  ', r)

# ─────────────────────────────── ③ 규칙
RL = []                                                                                    # dict(fam, name, key, net (3 대상), mae, flag)


def summ(net, mae=None, base=None, sk=None):
    ok = np.isfinite(net); x = net[ok]; r = dict(n=int(ok.sum()), win=int((x > 0).sum()), loss=int((x < 0).sum()), lsum=f1(x[x < 0].sum()), sum=f1(x.sum()), worst=f1(x.min()) if len(x) else None)
    if mae is not None: q = mae[ok]; r['deep'] = int((q <= -1.0).sum()); r['mae'] = f1(q.min()) if len(q) else None
    return r


BS = {}; BM = {}; TD = {}
for tg in ('fut', 'sam', 'sf'):
    TD[tg] = [d['d'] for d in TG[tg]['days']]; z = [INST[tg][d['d']].leg(d['side'], M_IN, T_END[tg]) for d in TG[tg]['days']]; BS[tg] = np.array([q[0] for q in z]); BM[tg] = np.array([q[1] for q in z])
    print('기준', tg, summ(BS[tg], BM[tg]), '· 창 자료와 최대 차이', float(np.abs(BS[tg] - np.array([d['x']['close'][2] for d in TG[tg]['days']])).max()))
SB = summ(BS['fut'], BM['fut'])


def add(fam, key, name, fn, **kw):
    """fn(대상, 날, 방향, 봉) → None(쉼) 또는 (순수익, 도중 밀린 폭, 달라졌나)"""
    r = dict(fam=fam, key=key, name=name, **kw); r['net'] = {}; r['mae'] = {}; r['chg'] = {}
    for tg in ('fut', 'sam', 'sf'):
        x, y, c = [], [], []
        for i, d in enumerate(TD[tg]):
            q = fn(tg, d, SIDE[IX[d]], INST[tg][d]) if d in INST[tg] else 'na'
            if q == 'na': x.append(BS[tg][i]); y.append(BM[tg][i]); c.append(0)              # 자료가 없으면 기준대로(쉬지 않음)
            elif q is None: x.append(np.nan); y.append(np.nan); c.append(1)
            else: x.append(q[0]); y.append(q[1]); c.append(int(abs(q[0] - BS[tg][i]) > 1e-9))
        r['net'][tg], r['mae'][tg], r['chg'][tg] = np.array(x), np.array(y), np.array(c)
    RL.append(r); return r


def base_leg(tg, d, s, b): return b.leg(s, M_IN, T_END[tg])
# 쉬기
SK = []
for i, n in enumerate(FN):
    x = AL[i]; f = F[n]; V = {d: x[k] for k, d in enumerate(DAYS)}; opts = []
    if f['kind'] in 's': opts += [('≤0', lambda v: v <= 0, f'{n}: 우리 쪽이 아니면 쉼', 0.0, 'lo'), ('>0', lambda v: v > 0, f'{n}: 우리 쪽이면 쉼', 0.0, 'hi')]
    q = x[np.isfinite(x)]; us = sorted(set(np.round(np.quantile(q, [0.2, 0.33, 0.5, 0.67, 0.8]), 6)))
    if len(set(q)) > 2:
        for th in us: opts += [(f'<{th:g}', (lambda v, th=th: v < th), f'{n}: {"우리 쪽 기준 " if f["kind"] != "m" else ""}{th:g}{f["unit"]} 보다 작으면 쉼', th, 'lo'), (f'>{th:g}', (lambda v, th=th: v > th), f'{n}: {"우리 쪽 기준 " if f["kind"] != "m" else ""}{th:g}{f["unit"]} 보다 크면 쉼', th, 'hi')]
    else: opts += [('=0', lambda v: v == 0, f'{n}: 아니면 쉼', 0.5, 'lo'), ('=1', lambda v: v == 1, f'{n}: 이면 쉼', 0.5, 'hi')]
    for k, cond, nm, th, sd in opts:
        fl_ = np.array([bool(np.isfinite(V[d]) and cond(V[d])) for d in DAYS])
        if not fl_.any() or fl_.all(): continue
        fs = {d: fl_[IX[d]] for d in DAYS}; r = add('쉬기', f'S|{n}|{k}', nm, lambda tg, d, s, b, fs=fs: None if fs[d] else base_leg(tg, d, s, b), feat=n, th=th, sd=sd, grp=f['grp']); r['flag'] = fl_; SK.append(r); r['cond'] = cond; r['xs'] = {k_: summ(np.where(fl_, np.nan, BASE[k_])) for k_ in ('pull', 'back')}


# 일찍 나오기
def walk(b, s, i0, raw, m_end, stop=None, be=None, tp=None, m_from=None):
    """들어간 봉부터 1분씩: 손절(stop %)·본전 손절(be % 이익을 본 뒤)·이익 실현(tp %) → (나온 봉, 값) 또는 None"""
    armed = False; sp = raw * (1 - s * stop / 100) if stop else None
    for j in range(i0, len(b.t)):
        if b.m[j] >= m_end: return None
        lo, hi = (b.l[j], b.h[j]) if s > 0 else (b.h[j], b.l[j]); lim = sp
        if armed and be is not None: lim = raw if lim is None else (max(lim, raw) if s > 0 else min(lim, raw))
        if lim is not None and s * (lo - lim) <= 0: return j, (b.o[j] if s * (b.o[j] - lim) < 0 else lim)
        if tp and s * (hi - raw * (1 + s * tp / 100)) >= 0: return j, raw * (1 + s * tp / 100)
        if be is not None and not armed and s * (b.c[j] / raw - 1) * 100 >= be: armed = True
    return None


def fin(b, s, i0, raw, j, ro, k_end=None):
    k = min(j + 1, len(b.t)); adv = (b.l[i0:k].min() / raw - 1) * 100 if s > 0 else -(b.h[i0:k].max() / raw - 1) * 100
    return b.net(s, i0, raw, j, ro), adv


def ex_walk(**kw):
    def fn(tg, d, s, b):
        i0 = b.i(M_IN); raw = b.o[i0]; q = walk(b, s, i0, raw, T_END[tg], **kw)
        if q is None: return base_leg(tg, d, s, b)
        n_, adv = fin(b, s, i0, raw, q[0], q[1]); return n_, max(adv, min(0.0, s * (q[1] / raw - 1) * 100)) if kw.get('stop') and not kw.get('tp') else adv
    return fn


for st in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2, 1.3, 1.5, 2.0): add('나오기', f'E|stop|{st}', f'손절 {st}%', ex_walk(stop=st), sub='손절', th=st)
for be in (0.3, 0.5, 0.7, 1.0): add('나오기', f'E|be|{be}', f'{be}% 이익을 본 뒤에는 본전에 손절', ex_walk(be=be), sub='본전 손절', th=be)
for st in (0.5, 0.7, 1.0):
    for be in (0.5, 0.7, 1.0): add('나오기', f'E|stopbe|{st}|{be}', f'손절 {st}% + {be}% 이익 뒤 본전', ex_walk(stop=st, be=be), sub='손절+본전', th=st, ext=1)
for tp in (0.5, 0.7, 1.0, 1.5, 2.0, 2.5, 3.0): add('나오기', f'E|tp|{tp}', f'이익 실현 {tp}%', ex_walk(tp=tp), sub='이익 실현', th=tp)
for m in (630, 645, 660, 690, 720, 750, 780, 810, 840, 870, 900, 915): add('나오기', f'E|time|{m}', f'{m // 60:02d}:{m % 60:02d} 에 무조건 나오기', lambda tg, d, s, b, m=m: b.leg(s, M_IN, m), sub='정한 시각', th=m)
def ex_loser(m, x):
    def fn(tg, d, s, b):
        i0 = b.i(M_IN); raw = b.o[i0]; j = b.i(m)
        if j >= len(b.t) or j <= i0: return base_leg(tg, d, s, b)
        return b.leg(s, M_IN, m) if s * (b.c[j - 1] / raw - 1) * 100 < x else base_leg(tg, d, s, b)
    return fn
for m in (610, 615, 620, 630, 645, 660, 690, 720, 780, 840):
    for x in (-0.5, -0.3, 0.0, 0.3): add('나오기', f'E|loser|{m}|{x}', f'{m // 60:02d}:{m % 60:02d} 에 손익이 {x:+.1f}% 아래면 나오기', ex_loser(m, x), sub='시각+손익', th=m)
def ex_level(kind, pad):
    """1분 종가가 정한 값(아침 저점·고점, 시가, 거래량가중평균)을 반대로 넘으면 다음 봉 시가에 나오기"""
    def fn(tg, d, s, b):
        i0 = b.i(M_IN); n = b.i(600); raw = b.o[i0]
        if kind == 'morn': lv = b.l[:n].min() if s > 0 else b.h[:n].max()
        elif kind == 'half': a = b.i(570); lv = b.l[a:n].min() if s > 0 else b.h[a:n].max()
        elif kind == 'open': lv = b.o[0]
        tp = (b.h + b.l + b.c) / 3; cv = np.cumsum(b.v); vw = np.cumsum(tp * b.v) / np.maximum(cv, 1e-9)
        for j in range(i0, len(b.t) - 1):
            if b.m[j] >= T_END[tg] - 1: break
            q = vw[j] if kind == 'vwap' else lv
            if kind != 'vwap' and j == i0 and s * (raw - q) <= 0: return base_leg(tg, d, s, b)    # 이미 넘은 채로 들어갔으면 쓰지 않음
            if s * (b.c[j] / q - 1) * 100 < -pad: return fin(b, s, i0, raw, j + 1, b.o[j + 1])
        return base_leg(tg, d, s, b)
    return fn
for k, nm in (('morn', '아침(10시 전) 저점·고점'), ('half', '09:30~10:00 저점·고점'), ('open', '그날 시가'), ('vwap', '거래량가중평균')):
    for pad in (0.0, 0.1, 0.2, 0.3): add('나오기', f'E|lv|{k}|{pad}', f'{nm}이 {pad}% 넘게 깨지면 나오기', ex_level(k, pad), sub='값 깨짐', th=pad)
def ex_l10(how, sz):
    def fn(tg, d, s, b):
        z = SER[d]['선물 외국인']; q = L10.decide(b.t, b.h, b.l, z[0], z[1], how, sz, {'fut': 154500, 'sam': 153000, 'sf': 154500}[tg], allow_short=True, stale=180)
        if q is None: return 'na'
        return b.leg(s, M_IN, q[3] // 10000 * 60 + q[3] // 100 % 100)
    return fn
for z_ in L10.PULL: add('나오기', f'E|pull|{z_}', f'{z_}% 꺾임', ex_l10('pull', z_), sub='꺾임', th=z_)
for z_ in L10.BACK: add('나오기', f'E|back|{z_}', f'외국인 {z_}계약 반대', ex_l10('back', z_), sub='외국인 반대', th=z_)


def chg_at(n, d, s, m, stale=240):
    a, z = asof(d, n, S10), asof(d, n, m * 60, stale); return s * (z - a)


INVN = [n for n in PN if n in DLT and n not in ('선물 값',)]; EV = []
def ex_inv(n, m, both, thr=0.0):
    """분 m 에 투자자 n 의 10:00 뒤 변화가 반대(우리 쪽 기준 < thr)면 분 m+1 봉 시가에 나오기. both = 손익도 마이너스일 때만"""
    def fn(tg, d, s, b):
        v = chg_at(n, d, s, m)
        if not np.isfinite(v): return base_leg(tg, d, s, b)
        i0 = b.i(M_IN); j = b.i(m)
        if j >= len(b.t) or b.i(m + 1) >= len(b.t): return base_leg(tg, d, s, b)
        if v < thr and (not both or s * (b.c[j - 1] / b.o[i0] - 1) < 0): return b.leg(s, M_IN, m + 1)
        return base_leg(tg, d, s, b)
    return fn
for n in INVN:
    for m in (610, 615, 620, 630, 645, 660, 690, 720, 780, 840):
        for both in (0, 1):
            r = add('나오기', f'E|inv|{n}|{m}|{both}', f'{m // 60:02d}:{m % 60:02d} 에 {ga(n)} 10시보다 반대로 갔{"고 손실이" if both else "으"}면 나오기', ex_inv(n, m, both), sub='투자자 반대', th=m, inv=n, both=both, m=m); EV.append(r)
def ex_flip(n, both):
    """투자자 n 의 누적 부호가 우리 쪽에서 반대로 뒤집힌 채 5분 이어지면 나오기(10시에 우리 쪽이었을 때만)"""
    def fn(tg, d, s, b):
        z = SER[d].get(n)
        if z is None or not np.isfinite(asof(d, n, S10)) or s * asof(d, n, S10) <= 0: return base_leg(tg, d, s, b)
        run = 0; i0 = b.i(M_IN)
        for m in range(605, T_END[tg] - 10):
            v = asof(d, n, m * 60, 180)
            if not np.isfinite(v): continue
            run = run + 1 if s * v < 0 else 0
            if run >= 5:
                j = b.i(m)
                if both and s * (b.c[j - 1] / b.o[i0] - 1) >= 0: continue
                return b.leg(s, M_IN, m + 1)
        return base_leg(tg, d, s, b)
    return fn
for n in INVN:
    if n.startswith(('선물 ', '주식선물', '코스피', '코스닥', '프로그램', '체결', '큰 체결')) and '미결제' not in n:
        for both in (0, 1): add('나오기', f'E|flip|{n}|{both}', f'{n} 누적이 반대로 뒤집혀 5분 이어{"지고 손실이면" if both else "지면"} 나오기', ex_flip(n, both), sub='투자자 뒤집힘', th=both, inv=n)
for st in (0.7, 1.0, 1.3, 1.5):                                                            # 손절 + 외국인 반대 · 손절 + 시각
    for bk in (500, 700, 1000):
        def fn(tg, d, s, b, st=st, bk=bk):
            q = ex_l10('back', bk)(tg, d, s, b); i0 = b.i(M_IN); w = walk(b, s, i0, b.o[i0], T_END[tg], stop=st)
            if w is None or q == 'na': return q if q != 'na' else base_leg(tg, d, s, b)
            z = SER[d]['선물 외국인']; k = L10.decide(b.t, b.h, b.l, z[0], z[1], 'back', bk, 154500, stale=180); mo = k[3] // 10000 * 60 + k[3] // 100 % 100
            return q if b.m[w[0]] >= mo else fin(b, s, i0, b.o[i0], w[0], w[1])
        add('나오기', f'E|stback|{st}|{bk}', f'손절 {st}% 또는 외국인 {bk}계약 반대', fn, sub='손절+외국인 반대', th=st, ext=1)

for st in (0.5, 0.7, 1.0, 1.2):                                                            # 꺾임 1.5% + 손절
    def fn(tg, d, s, b, st=st):
        q = ex_l10('pull', 1.5)(tg, d, s, b); i0 = b.i(M_IN); w = walk(b, s, i0, b.o[i0], T_END[tg], stop=st)
        if w is None or q == 'na': return q if q != 'na' else base_leg(tg, d, s, b)
        j = L10.pull_bar(b.t, b.h, b.l, i0, s, 1.5)
        return q if j is not None and w[0] > j else fin(b, s, i0, b.o[i0], w[0], w[1])
    add('나오기', f'E|stpull|{st}', f'꺾임 1.5% + 손절 {st}%', fn, sub='꺾임+손절', th=st, ext=1)


# 늦게 들어가기
def lt_time(m, x=None, sd=1):
    def fn(tg, d, s, b):
        i0 = b.i(M_IN); j = b.i(m)
        if j >= len(b.t): return None
        mv = s * (b.c[j - 1] / b.o[i0] - 1) * 100
        if x is not None and (mv < x if sd > 0 else mv > x): return None
        return b.leg(s, m, T_END[tg])
    return fn
for m in (605, 610, 615, 620, 630, 645, 660, 690, 720):
    add('늦게', f'L|time|{m}', f'{m // 60:02d}:{m % 60:02d} 에 들어가기', lt_time(m), sub='정한 시각', th=m)
    for x in (0.0, 0.1, 0.2, 0.3, 0.5): add('늦게', f'L|conf|{m}|{x}', f'{m // 60:02d}:{m % 60:02d} 까지 우리 쪽으로 {x}% 이상 갔을 때만 들어가기', lt_time(m, x), sub='확인 뒤', th=m, x=x)
    for x in (0.0, -0.2, -0.3): add('늦게', f'L|dip|{m}|{x}', f'{m // 60:02d}:{m % 60:02d} 에 10:01 보다 {"싸면(비싸면)" if x == 0 else f"{-x}% 넘게 눌렸으면"} 들어가기', lt_time(m, x, -1), sub='눌림 뒤', th=m, x=x)
def lt_limit(x, m, other):
    """10:01 시가보다 x% 유리한 값에 지정가(분 m 까지). 안 닿으면 other: None 쉼 · 'go' 그때 들어감"""
    def fn(tg, d, s, b):
        i0 = b.i(M_IN); lim = b.o[i0] * (1 - s * x / 100); e = b.i(m)
        for j in range(i0, min(e, len(b.t))):
            if (b.l[j] <= lim) if s > 0 else (b.h[j] >= lim):
                raw = min(b.o[j], lim) if s > 0 else max(b.o[j], lim); q = b.leg(s, b.m[j], T_END[tg], raw_in=raw, i_in=j); return q
        return b.leg(s, m, T_END[tg]) if other else None
    return fn
for x in (0.2, 0.3, 0.5, 0.7, 1.0):
    for m in (630, 660, 720):
        for o in (0, 1): add('늦게', f'L|limit|{x}|{m}|{o}', f'{x}% 눌리면 들어가기({m // 60:02d}:{m % 60:02d} 까지 안 눌리면 {"그때 들어감" if o else "쉼"})', lt_limit(x, m, o), sub='눌림 지정가', th=x, m=m, o=o)
def lt_break(kind, m):
    """아침 고점(매도는 저점)을 1분 종가로 넘으면 다음 봉 시가에 들어가기(분 m 까지, 이미 넘어 있으면 10:01)"""
    def fn(tg, d, s, b):
        i0 = b.i(M_IN); n = b.i(600); a = 0 if kind == 'morn' else b.i(570); lv = b.h[a:n].max() if s > 0 else b.l[a:n].min()
        for j in range(i0, min(b.i(m), len(b.t) - 1)):
            if s * (b.c[j] - lv) > 0: return b.leg(s, b.m[j + 1], T_END[tg])
        return None
    return fn
for k, nm in (('morn', '아침'), ('half', '09:30~10:00')):
    for m in (630, 660, 720, 780, 840): add('늦게', f'L|brk|{k}|{m}', f'{nm} 고점(저점)을 넘을 때 들어가기({m // 60:02d}:{m % 60:02d} 까지)', lt_break(k, m), sub='고점 넘을 때', th=m, k=k)
def lt_inv(n, m, lev):
    def fn(tg, d, s, b):
        v = s * asof(d, n, m * 60, 240) if lev else chg_at(n, d, s, m)
        if not np.isfinite(v): return b.leg(s, m + 1, T_END[tg])
        return b.leg(s, m + 1, T_END[tg]) if v > 0 else None
    return fn
for n in INVN:
    for m in (605, 610, 615, 620, 630, 645, 660):
        if '등락' not in n and '비율' not in n: add('늦게', f'L|lev|{n}|{m}', f'{m // 60:02d}:{m % 60:02d} 에 {n} 누적이 우리 쪽일 때만 들어가기', lt_inv(n, m, 1), sub='투자자 확인(누적)', th=m, inv=n)
        add('늦게', f'L|chg|{n}|{m}', f'{m // 60:02d}:{m % 60:02d} 까지 {ga(n)} 우리 쪽으로 더 갔을 때만 들어가기', lt_inv(n, m, 0), sub='투자자 확인(변화)', th=m, inv=n)

# ─────────────────────────────── 성적표와 기준
bl = BS['fut']; blsum, bsum = float(bl[bl < 0].sum()), float(bl.sum()); big = int(np.argmax(bl)); sbl = {tg: float(BS[tg].sum()) for tg in BS}
for r in RL:
    x = r['net']['fut']; y = np.nan_to_num(x); s = r['s'] = summ(x, r['mae']['fut']); dl = y - bl; r['dsum'] = f1(dl.sum()); r['dloss'] = f1(s['lsum'] - blsum)
    r['a'] = bool(s['lsum'] >= 0.7 * blsum); r['b'] = bool(s['sum'] >= bsum - 1e-6); r['pass'] = r['a'] and r['b'] and int(r['chg']['fut'].sum()) > 0
    r['c'] = bool(np.delete(y, big).sum() >= np.delete(bl, big).sum() - 1e-6); r['d'] = bool((dl.sum() - dl.max()) >= -1e-6); r['chgn'] = int(r['chg']['fut'].sum()); r['helped'] = int((dl > 1e-9).sum()); r['hurt'] = int((dl < -1e-9).sum())
    r['avoid'] = int(((bl < 0) & (~np.isfinite(x) | (y >= 0))).sum()); r['wl'] = int(((bl > 0) & (~np.isfinite(x) | (y <= 0))).sum())
    r['oth'] = {tg: dict(sum=f1(np.nansum(r['net'][tg])), dsum=f1(np.nansum(r['net'][tg]) - sbl[tg]), lsum=f1(np.nansum(np.where(r['net'][tg] < 0, r['net'][tg], 0)))) for tg in ('sam', 'sf')}; r['f'] = bool(r['oth']['sam']['dsum'] >= -1e-6 and r['oth']['sf']['dsum'] >= -1e-6)
def nb_ok(r):
    """바로 옆 문턱(같은 값·같은 쪽 / 같은 묶음의 앞뒤 문턱)에서도 합계가 줄지 않는가"""
    if r['fam'] == '쉬기': g = sorted((q for q in SK if q['feat'] == r['feat'] and q['sd'] == r['sd']), key=lambda q: q['th'])
    else:
        k = r['key'].split('|'); g = [q for q in RL if q['fam'] == r['fam'] and q.get('sub') == r.get('sub') and q.get('inv') == r.get('inv') and q.get('both') == r.get('both') and q.get('x') == r.get('x') and q.get('o') == r.get('o') and q.get('k') == r.get('k')]
        if r.get('sub') in ('시각+손익', '손절+본전', '손절+외국인 반대', '꺾임+손절', '값 깨짐', '눌림 지정가'): g = [q for q in g if q['key'].split('|')[:2] == k[:2] and (q['key'].split('|')[3:] == k[3:] or q['key'].split('|')[2] == k[2])]
        g = sorted(g, key=lambda q: (q['th'], q['key']))
    i = g.index(r); nb = [g[j] for j in (i - 1, i + 1) if 0 <= j < len(g)]
    return None if not nb else bool(all(q['b'] for q in nb))
for r in RL: r['e'] = nb_ok(r) if r['pass'] else None
def lh_ok(r):
    if r['fam'] != '쉬기': return None
    q = LH.get(r['feat'])
    if not q: return None
    f = F[r['feat']]; H = {}                                                                 # 규칙 그대로: 긴 이력의 모든 날 × 매수·매도 가운데 이 규칙이 쉬라고 할 때와 아닐 때의 수익
    if f['kind'] == 's': H = {(d, s): s * v for d, v in f['hist'].items() for s in (1, -1)}
    elif f['kind'] == 'a': H = f['hista']
    else: return None
    a = [k[1] * Y10[k[0]] for k, v in H.items() if k[0] in Y10 and k[0] < DAYS[0] and r['cond'](v)]; b = [k[1] * Y10[k[0]] for k, v in H.items() if k[0] in Y10 and k[0] < DAYS[0] and not r['cond'](v)]
    if len(a) < 20 or len(b) < 20: return None
    a, b = np.array(a), np.array(b); t = (a.mean() - b.mean()) / math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)); r['hist'] = dict(n=len(a), flag=f1(a.mean()), rest=f1(b.mean()), t=f1(t, 2), win=f1(100 * (a > 0).mean(), 1))
    return bool(t < 0) if abs(t) >= 1 else None
for r in RL: r['g'] = lh_ok(r); r['robust'] = sum(1 for k in 'cdef' if r[k] is True); r['bad'] = sum(1 for k in 'cdefg' if r[k] is False)
PS = [r for r in RL if r['pass']]; print('규칙', len(RL), pd.Series([r['fam'] for r in RL]).value_counts().to_dict(), '· 가)·나) 지킨 것', len(PS), pd.Series([r['fam'] for r in PS]).value_counts().to_dict())

# ─────────────────────────────── ④ 우연 재기
P = A.perms; chance = {}
uf = {}; [uf.setdefault(tuple(r['flag']), []).append(r) for r in SK]; FM = np.array(list(uf), float)       # 쉬는 날이 같은 규칙은 하나로
def crit(FM, G):
    """FM (규칙, 날) 쉬는 날 · G (번, 날) 결과 → 번마다 가)·나) 지킨 규칙 수, 가장 큰 이득"""
    neg = np.minimum(G, 0); tot = G.sum(1); ls = neg.sum(1); d = -(G @ FM.T); l2 = ls[:, None] - neg @ FM.T; ok = (l2 >= 0.7 * ls[:, None]) & (d >= -1e-9); return ok.sum(1), d.max(1), ok, d
c0, m0, ok0, _ = crit(FM, bl[None, :]); G = np.array([RNG.permutation(bl) for _ in range(P)]); cp, mp, _, _ = crit(FM, G)
chance['쉬기'] = dict(rules=len(SK), uniq=len(FM), got=int(c0[0]), mean=f1(cp.mean(), 1), p50=int(np.median(cp)), p95=int(np.quantile(cp, 0.95)), p=f1((cp >= c0[0]).mean(), 4), best=f1(m0[0]), bestp=f1((mp >= m0[0] - 1e-9).mean(), 4), best50=f1(np.median(mp)), best95=f1(np.quantile(mp, 0.95)))
pk = {tuple(k): f1((mp >= -(np.array(k, float) @ bl) - 1e-9).mean(), 4) for k in uf}
for r in SK: r['pfam'] = pk[tuple(r['flag'])]
# 한 조건 · 두 조건을 묶은 것으로 만들 수 있는 '쉬는 날' 묶음을 모두 세고, 손실 5일이 아니라 아무 5일이라도 똑같이 잘 골라지는지 봄
BIT = 1 << np.arange(N); m1 = np.unique(np.array([int((np.array(k, bool) * BIT).sum()) for k in uf], np.int64)); MASKS = {'한 조건': m1}
m2 = np.unique(np.concatenate([np.unique((m1[:, None] | m1[None, :]).ravel()), np.unique((m1[:, None] & m1[None, :]).ravel())])); pc_ = np.array([bin(int(x)).count('1') for x in m2]); MASKS['두 조건'] = m2[(pc_ >= 1) & (pc_ <= 12)]
FIVE = np.array([int((c.astype(bool) * BIT).sum()) for c in COMB], np.int64); lm = int((LOSS * BIT).sum()); PAIR = {}
CF = COMB.T.astype(np.float32); il = int(np.where(FIVE == lm)[0][0]); G2 = np.array([RNG.permutation(bl) for _ in range(300)], np.float32); neg = np.minimum(bl, 0)
for lab, ms in MASKS.items():                                                              # 메모리를 아끼려고 나눠서 셈
    st_ = set(ms.tolist()); has = np.array([int(x) in st_ for x in FIVE]); near = np.zeros(len(FIVE), bool); cnt = np.zeros(len(FIVE)); g_o, ok_o, g_p, ok_p = -9e9, 0, np.full(300, -9e9), np.zeros(300)
    for k0 in range(0, len(ms), 1500):
        B = ((ms[k0:k0 + 1500, None] & BIT) > 0).astype(np.float32); n5 = B @ CF; nr = (n5 >= 4) & ((B.sum(1)[:, None] - n5) <= 1); near |= nr.any(0); cnt += nr.sum(0)
        d_ = -(B @ bl); g_o = max(g_o, float(d_.max())); ok_o += int((((blsum - B @ neg) >= 0.7 * blsum) & (d_ >= -1e-9)).sum()); d_ = -(B @ G2.T); g_p = np.maximum(g_p, d_.max(0)); ok_p += (((blsum - B @ np.minimum(G2, 0).T) >= 0.7 * blsum) & (d_ >= -1e-6)).sum(0)
    PAIR[lab] = dict(sets=len(ms), exact=bool(lm in st_), exact_any=f1(100 * has.mean(), 1), near=int(cnt[il]), near_avg=f1(cnt.mean(), 1), near_any=f1(100 * near.mean(), 1), best=f1(g_o), best_p=f1((g_p >= g_o - 1e-5).mean(), 3), best_med=f1(np.median(g_p)), got=ok_o, got_mean=f1(ok_p.mean(), 1), got_p=f1((ok_p >= ok_o).mean(), 3))
chance['묶음'] = PAIR; print('묶음', json.dumps(PAIR, ensure_ascii=False))
# 투자자로 나오기·들어가기: 투자자 기록의 날짜를 바꿔 끼움. T[규칙, i, j] = i 일의 값 길에 j 일의 투자자 기록(우리 쪽 기준)을 끼웠을 때의 결과
MS = list(range(605, 935)); PXN = np.array([[(SIDE[i] * (FUT[d].c[FUT[d].i(m) - 1] / FUT[d].o[FUT[d].i(M_IN)] - 1) < 0) if FUT[d].i(m) < len(FUT[d].t) else False for m in MS] for i, d in enumerate(DAYS)])
XT = np.array([[(FUT[d].leg(SIDE[i], M_IN, m + 1) or (bl[i],))[0] for m in MS] for i, d in enumerate(DAYS)])                    # i 일에 분 m 뒤 봉에서 나왔을 때
def tab_inv(r):
    k = MS.index(r['m']); fl = np.array([(lambda v: bool(np.isfinite(v) and v < 0))(chg_at(r['inv'], d, SIDE[j], r['m'])) for j, d in enumerate(DAYS)]); g = XT[:, k] if not r['both'] else np.where(PXN[:, k], XT[:, k], bl)
    return np.where(fl[None, :], g[:, None], bl[:, None])
def tab_flip(r):
    T = np.repeat(bl[:, None], N, 1)
    for j, d in enumerate(DAYS):
        n, s = r['inv'], SIDE[j]; v0 = asof(d, n, S10)
        if SER[d].get(n) is None or not np.isfinite(v0) or s * v0 <= 0: continue
        ok, run = np.zeros(len(MS), bool), 0
        for q, m in enumerate(MS):
            v = asof(d, n, m * 60, 180)
            if not np.isfinite(v): continue
            run = run + 1 if s * v < 0 else 0; ok[q] = run >= 5
        for i in range(N):
            z = np.where(ok & (PXN[i] if r['th'] else True))[0]
            if len(z): T[i, j] = XT[i, z[0]]
    return T
def tab_late(r):
    fl = np.zeros(N, bool); g = np.array([FUT[d].leg(SIDE[i], r['th'] + 1, 945)[0] for i, d in enumerate(DAYS)])
    for j, d in enumerate(DAYS): x = SIDE[j] * asof(d, r['inv'], r['th'] * 60, 240) if r['sub'].endswith('(누적)') else chg_at(r['inv'], d, SIDE[j], r['th']); fl[j] = bool(np.isfinite(x) and x <= 0)
    return np.where(fl[None, :], 0.0, g[:, None])
def swap(rs, fn, lab):
    T = np.array([fn(r) for r in rs]); obs = T[:, np.arange(N), np.arange(N)]; e = max(float(np.abs(np.nan_to_num(np.array([r['net']['fut'] for r in rs])) - obs).max()), 0); print('  표의 대각선(제 날짜) = 규칙 결과', lab, '최대 차이', round(e, 6))
    def cr(x): s_ = x.sum(1); l_ = np.minimum(x, 0).sum(1); ok = (l_ >= 0.7 * blsum) & (s_ >= bsum - 1e-9) & (np.abs(x - bl).max(1) > 1e-9); return int(ok.sum()), float((s_ - bsum).max()), s_ - bsum, ok
    o = cr(obs); z = np.zeros((P, 2)); per = np.zeros(len(rs))
    for q in range(P): pi = RNG.permutation(N); c_ = cr(T[:, np.arange(N), pi]); z[q] = c_[:2]; per += (c_[2] >= o[2] - 1e-9)
    for r, v, ga_ in zip(rs, per / P, o[2]): r['pday'] = f1(v, 4); r['pfam'] = f1((z[:, 1] >= ga_ - 1e-9).mean(), 4)
    return dict(rules=len(rs), got=o[0], mean=f1(z[:, 0].mean(), 1), p50=int(np.median(z[:, 0])), p95=int(np.quantile(z[:, 0], 0.95)), p=f1((z[:, 0] >= o[0]).mean(), 4), best=f1(o[1]), bestp=f1((z[:, 1] >= o[1] - 1e-9).mean(), 4), best50=f1(np.median(z[:, 1])), best95=f1(np.quantile(z[:, 1], 0.95)))
chance['투자자 반대로 나오기(한 번 보기)'] = swap(EV, tab_inv, '한 번 보기'); chance['투자자가 뒤집히면 나오기(계속 보기)'] = swap([r for r in RL if r.get('sub') == '투자자 뒤집힘'], tab_flip, '계속 보기')
chance['투자자 확인 뒤 들어가기'] = swap([r for r in RL if r.get('sub') in ('투자자 확인(누적)', '투자자 확인(변화)')], tab_late, '확인 뒤 들어가기'); print('우연 재기', json.dumps(chance, ensure_ascii=False))

# 값만 쓰는 규칙: 긴 이력의 모든 날 · 매수·매도 둘 다(보험료)
LG = []; hd = [d for d in HD if d < DAYS[0]]; B0 = {(d, s): FUT[d].leg(s, M_IN, 945) for d in hd for s in (1, -1)}; b0 = np.array([B0[k][0] for k in B0]); bm0 = np.array([B0[k][1] for k in B0]); half = np.array([k[0] < hd[len(hd) // 2] for k in B0])
for r in RL:
    if r['fam'] == '쉬기' or r.get('inv') or r.get('sub') in ('외국인 반대', '손절+외국인 반대'): continue
    fn = None; k = r['key'].split('|')
    if k[1] == 'stop': fn = ex_walk(stop=float(k[2]))
    elif k[1] == 'be': fn = ex_walk(be=float(k[2]))
    elif k[1] == 'stopbe': fn = ex_walk(stop=float(k[2]), be=float(k[3]))
    elif k[1] == 'tp': fn = ex_walk(tp=float(k[2]))
    elif k[0] == 'E' and k[1] == 'time': fn = lambda tg, d, s, b, m=int(k[2]): b.leg(s, M_IN, m)
    elif k[1] == 'loser': fn = ex_loser(int(k[2]), float(k[3]))
    elif k[1] == 'lv': fn = ex_level(k[2], float(k[3]))
    elif k[1] == 'pull':
        def fn(tg, d, s, b, z=float(k[2])):
            i0 = b.i(M_IN); j = L10.pull_bar(b.t, b.h, b.l, i0, s, z); return b.leg(s, M_IN, 945) if j is None or j + 1 >= len(b.t) else b.leg(s, M_IN, b.m[j + 1])
    elif k[0] == 'L' and k[1] == 'time': fn = lt_time(int(k[2]))
    elif k[1] == 'conf': fn = lt_time(int(k[2]), float(k[3]))
    elif k[1] == 'dip': fn = lt_time(int(k[2]), float(k[3]), -1)
    elif k[1] == 'limit': fn = lt_limit(float(k[2]), int(k[3]), int(k[4]))
    elif k[1] == 'brk': fn = lt_break(k[2], int(k[3]))
    if fn is None: continue
    x = np.array([np.nan if q is None else q[0] for q in (fn('fut', d, s, FUT[d]) for d, s in B0)]); y = np.nan_to_num(x); dd = y - b0; se = pd.Series(dd).groupby([k_[0] for k_ in B0]).mean()
    r['long'] = dict(n=len(hd), diff=f1(dd.mean()), t=f1(se.mean() / (se.std(ddof=1) / math.sqrt(len(se))), 2), h1=f1(dd[half].mean()), h2=f1(dd[~half].mean()), worst=f1(np.nanmin(x)), worst0=f1(b0.min()), lavg=f1(y[y < 0].mean()), lavg0=f1(b0[b0 < 0].mean()), p5=f1(np.quantile(y, 0.05)), p50=f1(np.quantile(b0, 0.05)), traded=f1(100 * np.isfinite(x).mean(), 1))
    LG.append(r)
print('긴 이력으로 본 값 규칙', len(LG), '· 기준: 거래당', f1(b0.mean()), '· 가장 나쁜', f1(b0.min()), '· 손실 난 거래 평균', f1(b0[b0 < 0].mean()))

for sub in ('손절', '본전 손절', '이익 실현', '정한 시각', '꺾임', '외국인 반대', '값 깨짐', '손절+본전', '손절+외국인 반대', '꺾임+손절', '시각+손익', '확인 뒤', '눌림 지정가', '고점 넘을 때', '투자자 뒤집힘'):
    g = sorted((r for r in RL if r.get('sub') == sub), key=lambda r: -r['dsum'])[:6 if sub not in ('손절',) else 20]
    for r in g: print(f"   {sub} | {r['name']} | 손실 {r['s']['loss']}번 {r['s']['lsum']} 합계 {r['s']['sum']} ({r['dsum']:+.2f}) 가장 나쁜 {r['s']['worst']} 도중 {r['s'].get('mae')} | 긴 이력 {r.get('long') and {k: r['long'][k] for k in ('diff', 't', 'worst', 'lavg')}}")
print('\n외국인 선물이 10시보다 반대로 간 날(시각마다)')
FMAP = []
for m in CK:
    fl = np.array([(lambda v: np.nan if not np.isfinite(v) else float(v < 0))(chg_at('선물 외국인', d, SIDE[i], m)) for i, d in enumerate(DAYS)]); k = CK.index(m); un = UNR[k]; ok = np.isfinite(fl)
    FMAP.append(dict(t=CKL[k], loss=int((fl[LOSS & ok] == 1).sum()), nl=int((LOSS & ok).sum()), win=int((fl[~LOSS & ok] == 1).sum()), nw=int((~LOSS & ok).sum()), under_l=int((un[LOSS] < 0).sum()), under_w=int((un[~LOSS] < 0).sum()), both_l=int(((fl == 1) & (un < 0) & LOSS).sum()), both_w=int(((fl == 1) & (un < 0) & ~LOSS).sum()),
                     rest_flag=f1(np.nanmean(REST[k][(fl == 1) & (un < 0)])) if ((fl == 1) & (un < 0)).any() else None, rest_no=f1(np.nanmean(REST[k][~((fl == 1) & (un < 0))])), days=[d[5:] for i, d in enumerate(DAYS) if fl[i] == 1], both=[d[5:] for i, d in enumerate(DAYS) if fl[i] == 1 and un[i] < 0])); print('  ', FMAP[-1])
# ─────────────────────────────── 고르기(미리 적은 차례): 가)·나) → 단단함(나쁜 표시 없음 먼저) → 손실 합계가 많이 준 것 → 이득
def sk_(r): return (r['bad'], -(r['s']['lsum']), -r['dsum'])
def kin(r):
    """같은 갈래: 같은 투자자(시간대만 다른 것)·같은 뜻의 값은 하나만 고른다"""
    n = r.get('feat') or r.get('inv')
    if not n: return r.get('sub')
    for t_ in (' 누적', ' 첫 30분(~09:30)', ' 09:30→10:00', ' 09:50→10:00'): n = n.replace(t_, '')
    for g_ in ('전날 반대쪽 끝(매수=저가 · 매도=고가)에서 온 거리', '전날 우리 쪽 끝(매수=고가 · 매도=저가)을 넘은 정도', '전날 종가와의 거리', '전날 고가와의 거리', '전날 저가와의 거리', '현물 시가 갭', '밤사이 갭(선물)', '프리마켓 08:10 대형주 묶음', '프리마켓 08:50 대형주 묶음', '전날 매물 70% 구간 벗어난 정도', '전날 최대 매물 값과의 거리', '야간선물 등락(간밤)'):
        if n == g_: return '전날 대비 자리'
    return n
PICK = []
for fam in ('쉬기', '나오기', '늦게'):
    seen, sub, k = set(), {}, 0
    for r in sorted((q for q in PS if q['fam'] == fam and not q.get('ext')), key=sk_):
        sig = tuple(np.round(np.nan_to_num(r['net']['fut'], nan=99), 3)); g = kin(r)
        if sig in seen or sub.get(g, 0) >= 1: continue
        seen.add(sig); sub[g] = 1; r['pick'] = k = k + 1; PICK.append(r)
        if k >= 12: break
def pub(r, full=False):
    q = dict(fam=r['fam'], key=r['key'], name=r['name'], grp=r.get('grp') or r.get('sub'), s=r['s'], dsum=r['dsum'], dloss=r['dloss'], chg=r['chgn'], helped=r['helped'], hurt=r['hurt'], avoid=r['avoid'], wl=r['wl'], ok=dict(a=r['a'], b=r['b'], c=r['c'], d=r['d'], e=r['e'], f=r['f'], g=r['g']), bad=r['bad'], oth=r['oth'], long=r.get('long') or r.get('hist'), pfam=r.get('pfam'), xs=r.get('xs'), feat=r.get('feat'), th=r.get('th'), sd=r.get('sd'), sub=r.get('sub'), inv=r.get('inv'), ext=r.get('ext'), pday=r.get('pday'))
    if full: q['net'] = [None if not np.isfinite(v) else f1(v) for v in r['net']['fut']]; q['net_sam'] = [None if not np.isfinite(v) else f1(v) for v in r['net']['sam']]; q['net_sf'] = [None if not np.isfinite(v) else f1(v) for v in r['net']['sf']]
    return q
print('\n고른 차례(방법마다 12개까지)')
for r in PICK: q = pub(r); print(f"  [{r['fam']}] {r['name']} | 거래 {q['s']['n']} 손실 {q['s']['loss']}번 {q['s']['lsum']} 합계 {q['s']['sum']} (이득 {q['dsum']}) 가장 나쁜 {q['s']['worst']} | 피한 손실 {q['avoid']} 잃은 이김 {q['wl']} | {q['ok']} | 삼성 {q['oth']['sam']['dsum']} 주식선물 {q['oth']['sf']['dsum']} | 꺾임 {((q['xs'] or {}).get('pull') or {}).get('sum')} 외국인반대 {((q['xs'] or {}).get('back') or {}).get('sum')} | 우연 {q['pfam']} · {q['pday']} | 긴 {q['long']}")
OUT = dict(study='S-1227L', days=DAYS, side=[int(x) for x in SIDE], v0=[d['v0'] for d in FUTD], base={k: [f1(x) for x in v] for k, v in BASE.items()}, won=[int(x) for x in WON], mae=[f1(x, 3) for x in MAE], mfe=[f1(x, 3) for x in MFE], loss=[bool(x) for x in LOSS], loss2=[bool(x) for x in LOSS2], deep=[bool(x) for x in DEEP],
           bases={tg: summ(BS[tg], BM[tg]) for tg in BS}, tdays=TD, contrast=CON, post=POST, odd={d: ODD[d][:25] for d in DAYS}, oddn=dict(zip(DAYS, ncnt)), fmap=FMAP, rest=[[f1(v) for v in x] for x in REST], unr=[[f1(v) for v in x] for x in UNR], ck=CKL, chance=chance, rules=[pub(r) for r in RL], picks=[pub(r, True) for r in PICK], hist=dict(n=len(HD), first=HD[0], last=HD[-1], base=f1(b0.mean()), worst=f1(b0.min())),
           dayinv={nm: [f1(float(s.get(d, np.nan)), 1) for d in DAYS] for nm, s in DAYINV.items()}, nf=len(F))
# ─────────────────────────────── ⑤ 설명용(고르기에 쓰지 않음): 날마다 투자자별 값 · 어느 시각에 지고 있던 날이 마감에도 졌나 · 길이 두 갈래(처음부터 틀린 날 · 벌었다가 돌려준 날)
TT = [600, 605, 610, 615, 620, 630, 645, 660, 690, 720, 780, 840, 900, 930]; IVT = {n: dict(grp=next(SER[d][n][2] for d in DAYS if n in SER[d]), unit=next(SER[d][n][3] for d in DAYS if n in SER[d]), v=[[f1(asof(d, n, m * 60, STALE if m == 600 else 240), 1) for m in TT] for d in DAYS]) for n in PN}
STT_ = []; hd2 = [d for d in HD if d < DAYS[0]]
for m in (615, 630, 660, 720, 780, 840):
    un = np.array([SIDE[i] * (FUT[d].c[FUT[d].i(m) - 1] / FUT[d].o[FUT[d].i(M_IN)] - 1) * 100 for i, d in enumerate(DAYS)]); en = np.array([SIDE[i] * (FUT[d].c[-1] / FUT[d].o[FUT[d].i(M_IN)] - 1) * 100 for i, d in enumerate(DAYS)]); rs_ = en - un; q = un < 0
    hu, he = [], []
    for d in hd2:
        b = FUT[d]; i0, j = b.i(M_IN), b.i(m)
        if j >= len(b.t) or i0 >= j: continue
        hu.append((b.c[j - 1] / b.o[i0] - 1) * 100); he.append((b.c[-1] / b.o[i0] - 1) * 100)
    hu, he = np.array(hu), np.array(he); k = hu != 0; same = np.sign(hu[k]) == np.sign(he[k]); rest = np.abs(he[k]) * np.where(same, 1, -1) - np.abs(hu[k])      # 앞서던 쪽에서 본 남은 움직임
    STT_.append(dict(t=f'{m // 60:02d}:{m % 60:02d}', under=int(q.sum()), under_loss=int((q & LOSS).sum()), over=int((~q).sum()), over_win=int((~q & ~LOSS).sum()), rest_under=f1(rs_[q].mean()) if q.any() else None, rest_over=f1(rs_[~q].mean()) if (~q).any() else None, days_under=[d[5:] for d, x in zip(DAYS, q) if x], hist=dict(n=int(k.sum()), stay=f1(100 * same.mean(), 1), rest=f1(rest.mean()), t=f1(rest.mean() / (rest.std(ddof=1) / math.sqrt(len(rest))), 2)))); print('  ', STT_[-1])
OUT.update(ivt=dict(t=[f'{m // 60:02d}:{m % 60:02d}' for m in TT], s=IVT), state=STT_)
json.dump(OUT, open(f'{A.out}/loss10.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
pd.DataFrame([{**{k: r[k] for k in ('fam', 'key', 'name', 'dsum', 'dloss', 'chgn', 'helped', 'hurt', 'avoid', 'wl', 'pass', 'a', 'b', 'c', 'd', 'e', 'f', 'g', 'bad')}, **{'s_' + k: v for k, v in r['s'].items()}, **{d[5:]: (None if not np.isfinite(v) else v) for d, v in zip(DAYS, r['net']['fut'])}} for r in RL]).to_csv(f'{A.out}/loss10_rules.csv', index=False)
pd.DataFrame([{**{k: r[k] for k in ('grp', 'name', 'kind', 'unit', 'n', 'nl', 'nw', 'loss', 'win', 'lwith', 'wwith', 'auc', 'p', 'pfam', 'rho', 'prho', 'prhofam')}, **{d[5:]: v for d, v in zip(DAYS, r['vals'])}} for r in CON]).to_csv(f'{A.out}/loss10_contrast.csv', index=False)
print('끝')

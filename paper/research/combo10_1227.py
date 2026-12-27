# 연구 S-1227M — 선물 10:00 매매: ① 손실 중일 때 반대 계약이 늘면 손절하는 최고 조건 ② 찾은 손실 회피법을 모두 조합한 순위(세 대상마다 10위까지). 2026-12-27 사용자 요청.
#   정의·차례·판정은 paper/research/backlog.json S-1227M 의 pre(성적을 보기 전에 적음)와 같다. 읽기만 한다(주문·저장·외부 호출 없음).
#   날·방향·들어가는 값·비용은 '10시 이후 선물' 창(docs/paper/data/after10.json)과 같고, 재료 12개의 정의는 paper/a10r.py 와 같다(계산 끝에 a10r.json 과 맞춰 본다).
import argparse, glob, itertools, json, math, os, sys, time
import numpy as np, pandas as pd

ap = argparse.ArgumentParser()
for a_ in ('rbars', 'flow', 'main', 'pdata', 'out'): ap.add_argument('--' + a_, required=True)
ap.add_argument('--perm_stop', type=int, default=2000); ap.add_argument('--perm_combo', type=int, default=300)
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True); T00 = time.time()
sys.path.insert(0, os.path.join(A.main, 'paper')); import a10lib as L10
RULES = json.load(open(f'{A.main}/paper/rules.json', encoding='utf-8'))['cost']; RNG = np.random.default_rng(20261227)
AF = json.load(open(f'{A.main}/docs/paper/data/after10.json', encoding='utf-8')); TGJ = {t['id']: t for t in AF['targets']}
DAYS = [d['d'] for d in TGJ['fut']['days']]; SIDE = {d['d']: d['side'] for d in TGJ['fut']['days']}; IX = {d: i for i, d in enumerate(DAYS)}; N = len(DAYS)
TGS = ('fut', 'sam', 'sf'); TNM = dict(fut='코스피200 선물', sam='삼성전자', sf='삼성전자 주식선물'); T_END = dict(fut=945, sam=930, sf=945); MULT = dict(fut=250000, sam=100, sf=100)
TD = {tg: [d['d'] for d in TGJ[tg]['days']] for tg in TGS}
ENTRY = [601, 606, 611, 616]                                                               # 들어가는 분: 기준 · 늦1·늦3 · 늦2 · 늦4
S10 = 36000
f4 = lambda x: None if x is None or not np.isfinite(x) else round(float(x), 4)
hm = lambda m: f'{int(m) // 60:02d}:{int(m) % 60:02d}'


# ─────────────────────────────── 봉
def rd(pat):
    fs = sorted(glob.glob(pat)); return pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in fs], ignore_index=True)


def tick_stock(p):
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim: return t
    return 1000


class Bars:
    def __init__(s, g, tg):
        g = g.sort_values('time'); t = g['time'].astype(int).to_numpy(); s.t = t; s.m = t // 10000 * 60 + t // 100 % 100; s.o, s.h, s.l, s.c = (g[k].to_numpy(float) for k in 'ohlc'); s.tg = tg; s.code = str(g['code'].iloc[0])
        s.cc = RULES[{'fut': 'fut', 'sam': 'stock', 'sf': 'sfut'}[tg]]; s.cost = s.cc['fee_pct'] * 2 + s.cc['sell_tax_pct']; s.end = s.i(T_END[tg])

    def slip(s, px): return 0.05 if s.tg == 'fut' else tick_stock(px)
    def i(s, m): return int(np.searchsorted(s.m, m, 'left'))

    def res(s, side, raw_in, raw_out):
        """(순수익 %, 원)"""
        a, b = raw_in + side * s.slip(raw_in), raw_out - side * s.slip(raw_out); k = MULT[s.tg]
        net = round(side * (b / a - 1) * 100 - s.cost, 4); a, b = round(a, 4), round(b, 4)
        return net, int(round(side * (b - a) * k - (a + b) * k * s.cc['fee_pct'] / 100 - b * k * s.cc['sell_tax_pct'] / 100))

    def out_px(s, j): return s.o[j] if j < len(s.t) else s.c[-1]


def by_day(df, tg):
    out = {}; df = df.dropna(subset=['o', 'h', 'l', 'c'])
    for d, g in df.groupby('date'):
        if g['code'].nunique() > 1: g = g[g['code'] == g.groupby('code')['v'].sum().idxmax()]
        if len(g) >= 60: out[d] = Bars(g, tg)
    return out


FUT = by_day(rd(f'{A.rbars}/bars/fut/*.csv.gz'), 'fut'); BAR = dict(fut=FUT, sam=by_day(rd(f'{A.pdata}/bars/stk/*.csv.gz').query("code=='005930'"), 'sam'), sf=by_day(rd(f'{A.pdata}/bars/sfut/*.csv.gz'), 'sf'))
FD = sorted(FUT)


# ─────────────────────────────── 수급 기록
def rcsv(d, sfx):
    p = f'{A.flow}/flow/{d[:7]}/{d}{sfx}.csv'
    if not os.path.exists(p): return None
    f = pd.read_csv(p, on_bad_lines='skip', dtype={'code': str}); f = f[f['ts'].astype(str).str.len() >= 8].copy(); h = f['ts'].astype(str).str[-8:].str.split(':', expand=True).astype(float); f['s'] = h[0] * 3600 + h[1] * 60 + h[2]
    return f.sort_values('s', kind='stable').reset_index(drop=True)


SER = {d: {} for d in DAYS}


def put(d, nm, f, col, k=1.0):
    if f is None or col not in f: return
    v = pd.to_numeric(f[col], errors='coerce').to_numpy(float) * k; ok = np.isfinite(v)
    if ok.sum() >= 5: SER[d][nm] = (f.s.to_numpy()[ok], v[ok])


for d in DAYS:
    f, m, x, p = (rcsv(d, q) for q in ('', '_money', '_x', '_prog'))
    for nm, c in (('외국인', 'f_frgn_ntby_qty'), ('기관합계', 'f_orgn_ntby_qty'), ('금융투자', 'f_scrt_ntby_qty'), ('개인', 'f_prsn_ntby_qty')): put(d, '선물 ' + nm, f, c)
    if d == '2026-12-18':                                                                  # 5초 기록이 09:54~10:05 비어 분 기록으로 대신함(창과 같음)
        for nm, c in (('외국인', 'fut_f_ct'), ('개인', 'fut_p_ct'), ('기관합계', 'fut_i_ct')): put(d, '선물 ' + nm, m, c)
    put(d, '주식선물 외국인', x, 's_frgn_ntby_tr_pbmn', 0.01)                               # 백만원 → 억원 · 한국투자 시장 코드 999·S001 = 주식선물 시장 전체
    for nm, c in (('코스피 외국인', 'kospi_외국인'), ('코스피 개인', 'kospi_개인'), ('코스피 연기금', 'kospi_연기금'), ('코스닥 투신·사모', 'kosdaq_투신·사모'), ('코스닥 연기금', 'kosdaq_연기금'), ('프로그램 NXT', 'prog_kospi_nxt')): put(d, nm, m, c)
    for nm, c in (('프로그램 전체', 'whol_smtn_ntby_tr_pbmn'), ('프로그램 비차익', 'nabt_smtn_ntby_tr_pbmn'), ('프로그램 차익', 'arbt_smtn_ntby_tr_pbmn')): put(d, nm, p, c, 0.01)


def asof(d, nm, sec, stale):
    z = SER[d].get(nm)
    if z is None: return np.nan
    i = int(np.searchsorted(z[0], sec, 'left')) - 1; return float(z[1][i]) if i >= 0 and z[0][i] >= sec - stale else np.nan


# ─────────────────────────────── 손절 조건의 틀: 누구 13 × 재는 법 64 × 손익 문턱 7 × 보는 시간 4
CT = [50, 100, 150, 200, 300, 400, 500, 700, 1000]; EO = [100, 200, 300, 500, 700, 1000, 1500, 2000, 3000]
WHO = [('외국인 선물', '선물 외국인', 1, '계약', '외국인 선물'), ('기관합계 선물', '선물 기관합계', 1, '계약', '기관합계 선물'), ('기관합계 선물', '선물 기관합계', -1, '계약', '기관합계 선물'), ('금융투자 선물', '선물 금융투자', 1, '계약', '금융투자 선물'), ('금융투자 선물', '선물 금융투자', -1, '계약', '금융투자 선물'),
       ('개인 선물', '선물 개인', 1, '계약', '개인 선물'), ('개인 선물', '선물 개인', -1, '계약', '개인 선물'), ('외국인 주식선물', '주식선물 외국인', 1, '억원', '외국인 주식선물'), ('외국인 코스피', '코스피 외국인', 1, '억원', '외국인 코스피'),
       ('프로그램 전체', '프로그램 전체', 1, '억원', '프로그램'), ('프로그램 비차익', '프로그램 비차익', 1, '억원', '프로그램'), ('프로그램 차익', '프로그램 차익', 1, '억원', '프로그램'), ('프로그램 넥스트레이드', '프로그램 NXT', 1, '억원', '프로그램')]
FAMS = list(dict.fromkeys(w[4] for w in WHO)); assert len(WHO) == 13 and len(FAMS) == 7
MEAS = [('ten', 0, k) for k in range(9)] + [('best', 0, k) for k in range(9)] + [('last', w, k) for w in (5, 10, 15, 30) for k in range(9)] + [('over', 0, z) for z in (0, 100, 200, 300, 500)] + [('run', 0, n) for n in (5, 10, 15, 20, 30)]
XS = [0.0, 0.1, 0.2, 0.3, 0.5, 0.7, 1.0]; WIN = [('10:30', 629), ('11:00', 659), ('12:00', 719), ('끝까지', 934)]; assert len(MEAS) == 64
MM = np.arange(599, 935)                                                                   # 599 자리 = 10:00:00 앞의 마지막 값, 그 뒤 = 그 분이 끝났을 때 알 수 있는 값
NR = len(WHO) * len(MEAS) * len(XS) * len(WIN)


def rule(i):
    w, r = divmod(i, 64 * 7 * 4); m, r = divmod(r, 28); x, t = divmod(r, 4); return w, m, x, t


def size_of(w, m): k, a, z = MEAS[m]; return (CT if WHO[w][3] == '계약' else EO)[z] if k in ('ten', 'best', 'last') else z


def nm_rule(i):
    w, m, x, t = rule(i); who, _, sg, u, _ = WHO[w]; k, a, _ = MEAS[m]; z = size_of(w, m); dr = '우리 반대쪽' if sg > 0 else '우리 쪽'
    c = {'ten': f'10시보다 {dr}으로 {z:,}{u} 이상', 'best': f'들어간 뒤 가장 {"유리했던" if sg > 0 else "불리했던"} 때보다 {dr}으로 {z:,}{u} 이상', 'last': f'최근 {a}분에 {dr}으로 {z:,}{u} 이상', 'over': f'누적이 {dr}으로 {"넘어감" if z == 0 else f"{z:,}{u} 이상"}', 'run': f'10시보다 {dr}인 채 {z}분 이어짐'}[k]
    return f'손실{"" if XS[x] == 0 else f" {XS[x]:g}% 이상"} 이고 {who} {c}' + ('' if t == 3 else f' ({WIN[t][0]} 까지만 봄)')


FB = np.zeros((N, 13 * 64, len(MM)), bool); HAS = np.zeros((N, 13), bool)                  # 날(수급) · 누구×재는 법 · 분 → 조건이 참인가
for j, d in enumerate(DAYS):
    for w, (_, ser, sg, u, _) in enumerate(WHO):
        v = np.array([asof(d, ser, S10, 400)] + [asof(d, ser, (m + 1) * 60, 180) for m in MM[1:]]); y = sg * SIDE[d] * v
        if not np.isfinite(y[0]): continue                                                 # 10시 값이 없는 날은 기준대로
        HAS[j, w] = True; ref = np.fmax.accumulate(y); run = np.zeros(len(MM), int); r = 0
        for k in range(1, len(MM)):
            if np.isfinite(y[k]): r = r + 1 if y[0] - y[k] > 0 else 0; run[k] = r
        sz = CT if u == '계약' else EO
        with np.errstate(invalid='ignore'):
            for q, (k, a, z) in enumerate(MEAS):
                if k == 'ten': b = (y[0] - y) >= sz[z]
                elif k == 'best': b = (ref - y) >= sz[z]
                elif k == 'last': b = np.zeros(len(MM), bool); b[a:] = (y[:-a] - y[a:]) >= sz[z]
                elif k == 'over': b = (-y > 0) & (-y >= z)
                else: b = run >= z
                b = b & np.isfinite(y); b[:2] = False; FB[j, w * 64 + q] = b               # 손익을 볼 수 있는 10:01 봉 끝부터

# ─────────────────────────────── 값 길: 대상 · 날 · 들어가는 분마다 나오는 봉과 순수익
PULL, BACK = L10.PULL, L10.BACK; STOP = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2, 1.3, 1.5, 2.0]
P = {}                                                                                     # (대상, 날, 들어가는 번호) → dict
for tg in TGS:
    for d in TD[tg]:
        b = BAR[tg][d]; s = SIDE[d]
        for e, me in enumerate(ENTRY):
            i0 = b.i(me); raw = b.o[i0]; q = dict(i0=i0, raw=raw, end=b.end, b=b, s=s)
            nb = np.full(b.end + 1, np.nan); wn = np.zeros(b.end + 1)
            for j in range(i0 + 1, b.end + 1): nb[j], wn[j] = b.res(s, raw, b.out_px(j))
            q['nb'], q['wn'] = nb, wn
            q['at'] = lambda m, b=b, i0=i0: min(max(b.i(m), i0 + 1), b.end)                 # 분 m 이후 첫 봉(들어간 봉 다음부터, 종가까지)
            k = np.searchsorted(b.m, MM, 'right') - 1; q['pl'] = np.where(k >= i0, s * (b.c[np.clip(k, 0, None)] / raw - 1) * 100, np.nan)   # 그 분 종가로 본 손익
            q['pull'] = []
            for z in PULL: j = L10.pull_bar(b.t, b.h, b.l, i0, s, z); q['pull'].append(b.end if j is None else min(j + 1, b.end))
            q['stop'] = []
            for z in STOP:
                lim = raw * (1 - s * z / 100); hit = None
                for j in range(i0, b.end):
                    lo = b.l[j] if s > 0 else b.h[j]
                    if s * (lo - lim) <= 0: gap = s * (b.o[j] - lim) < 0; hit = (2 * j + (0 if gap else 1),) + b.res(s, raw, b.o[j] if gap else lim); break
                q['stop'].append(hit or (2 * b.end, nb[b.end], wn[b.end]))
            j = b.i(720); q['n2'] = q['at'](720) if (j < len(b.t) and s * (b.c[j - 1] / raw - 1) * 100 < 0.3) else b.end
            j = b.i(620); q['n3'] = bool(j < len(b.t) and s * (b.c[j - 1] / raw - 1) * 100 < 0)
            P[tg, d, e] = q
BASE = {tg: np.array([P[tg, d, 0]['nb'][P[tg, d, 0]['end']] for d in TD[tg]]) for tg in TGS}
for tg in TGS:                                                                             # 창 자료와 맞춰 봄: 종가까지 · 꺾임 5 · 외국인 반대 4
    w = TGJ[tg]['days']; e0 = max(abs(BASE[tg][i] - x['x']['close'][2]) for i, x in enumerate(w)); e1 = max(abs(P[tg, x['d'], 0]['nb'][P[tg, x['d'], 0]['pull'][k]] - x['x']['pull'][f'{z:g}'][2]) for x in w for k, z in enumerate(PULL))
    e2 = max(abs(P[tg, x['d'], 0]['wn'][P[tg, x['d'], 0]['end']] - x['x']['close'][3]) for x in w); print('창 자료와 최대 차이', tg, '종가까지', e0, '· 꺾임', e1, '· 원', e2); assert e0 < 1e-9 and e1 < 1e-9 and e2 < 1

# ─────────────────────────────── 재료 12개 + 외국인 반대: 수급 날 j 가 알려 주는 것
def move(d, nm, a, b, sa=400, sb=400): return SIDE[d] * (asof(d, nm, b, sb) - asof(d, nm, a, sa))
def level(d, nm, t): return SIDE[d] * asof(d, nm, t, 240)
def prev_low(d):
    """10시 앞 마지막 선물 값이 전날 저가(매도하는 날도 저가 — a10r 와 같게 부호만 뒤집음)보다 얼마나 위인가"""
    i = FD.index(d)
    if not i: return np.nan
    a, b = FUT[d], FUT[FD[i - 1]]; k = a.i(600)
    return SIDE[d] * (a.c[k - 1] / b.l.min() - 1) * 100 if a.code == b.code and k >= 30 else np.nan


SK_ = np.array([[bool(np.isfinite(v) and c(v)) for v, c in ((prev_low(d), lambda v: v > 2.2), (move(d, '코스피 연기금', 34200, S10), lambda v: v > 590), (move(d, '코스피 개인', 34200, S10), lambda v: v < -780), (move(d, '프로그램 NXT', 34200, S10), lambda v: v > 440))] for d in DAYS]).T   # 쉬1~4
LT_ = np.array([[not (np.isfinite(v) and v <= 0) for v in (level(d, '코스피 개인', 605 * 60), move(d, '코스닥 투신·사모', S10, 610 * 60, 400, 240), level(d, '코스닥 연기금', 605 * 60), level(d, '프로그램 차익', 615 * 60))] for d in DAYS]).T; LTE = [1, 2, 1, 3]   # 늦1~4: 들어가도 되는가 · 들어가는 번호
neg = lambda v: bool(np.isfinite(v) and v < 0)
N1 = np.array([neg(move(d, '코스피 개인', S10, 620 * 60, 400, 240)) for d in DAYS]); N3 = np.array([neg(move(d, '선물 외국인', S10, 620 * 60, 400, 240)) for d in DAYS]); N4 = np.array([neg(move(d, '코스닥 투신·사모', S10, 610 * 60, 400, 240)) for d in DAYS])
BM = np.full((N, 4, 4), 9999)                                                              # 외국인 반대: 날 · 들어가는 번호 · 크기 → 신호가 난 분
for j, d in enumerate(DAYS):
    z = SER[d]['선물 외국인']; v0 = asof(d, '선물 외국인', S10, 180); ms, x = L10.minute_vals(z[0], z[1])
    if not np.isfinite(v0): continue
    y = SIDE[d] * x; ref = np.fmax(np.fmax.accumulate(np.where(np.isfinite(y), y, -np.inf)), SIDE[d] * v0)
    for e, me in enumerate(ENTRY):
        for k, z_ in enumerate(BACK):
            q = np.where(np.isfinite(y) & (ref - y >= z_) & (ms >= me - 1))[0]
            if len(q): BM[j, e, k] = int(ms[q[0]])
for tg in TGS:
    e = max(abs(P[tg, x['d'], 0]['nb'][P[tg, x['d'], 0]['at'](BM[IX[x['d']], 0, k] + 2)] - x['x']['back'][f'{z}'][2]) for x in TGJ[tg]['days'] for k, z in enumerate(BACK)); print('외국인 반대 — 창 자료와 최대 차이', tg, e); assert e < 1e-9

# ─────────────────────────────── ① 손절 조건: T[규칙, 값 날 i, 수급 날 j] (순수익 × 10000 정수)
I4 = lambda x: np.rint(np.asarray(x) * 1e4).astype(np.int32)
B4 = {tg: I4(BASE[tg]) for tg in TGS}; T = {}


def first_min(tg, d, e, j):
    """손익 문턱마다 · 조건마다 처음으로 둘 다 참인 분의 자리(MM 번호, 없으면 큰 수). 보는 것은 들어간 봉의 끝부터"""
    q = P[tg, d, e]
    with np.errstate(invalid='ignore'): pb = np.array([q['pl'] < -x for x in XS])
    pb[:, :ENTRY[e] - 599] = False; F = np.empty((832, 7), np.int32)
    for x in range(7): a = FB[j] & pb[x]; k = a.argmax(1); F[:, x] = np.where(a[np.arange(832), k], k, 9999)
    return F


def exits(tg, d, e):
    """MM 번호 k 에서 신호가 나면 나오는 봉(k + 2 분 뒤 첫 봉)"""
    q = P[tg, d, e]; return np.array([q['at'](m + 2) for m in MM])


for tg in TGS:
    M = np.empty((NR, len(TD[tg]), N), np.int32)
    for i, d in enumerate(TD[tg]):
        xb = exits(tg, d, 0); nb = I4(np.nan_to_num(P[tg, d, 0]['nb'])); end = P[tg, d, 0]['end']
        for j in range(N):
            F = first_min(tg, d, 0, j); o = np.empty((832, 7, 4), np.int32)
            for t, (_, me) in enumerate(WIN): ok = F <= me - 599; o[:, :, t] = nb[np.where(ok, xb[np.minimum(F, len(MM) - 1)], end)]
            M[:, i, j] = o.reshape(-1)
    T[tg] = M
print('손절 표', {tg: T[tg].shape for tg in TGS}, round(time.time() - T00), '초')
R_META = np.array([(w, m, x, t) for w in range(13) for m in range(64) for x in range(7) for t in range(4)]); R_SIZE = np.array([[size_of(w, m) for m in range(64)] for w in range(13)])[R_META[:, 0], R_META[:, 1]]; R_FAM = np.array([FAMS.index(WHO[w][4]) for w in R_META[:, 0]])


def order(V):
    """V (규칙, 날) → 순위 차례: 합계 큰 순 → 손실 합계 작은 순 → 손익 문턱이 0 에 가까운 순 → 보는 시간이 긴 순 → 크기가 큰 순 → 적은 차례"""
    s = V.sum(1); l = np.minimum(V, 0).sum(1); return np.lexsort((np.arange(len(V)), -R_SIZE, -R_META[:, 3], R_META[:, 2], -l, -s)), s, l


def fam_best(V):
    o, s, l = order(V); return [int(o[np.argmax(R_FAM[o] == k)]) for k in range(7)]


def diag(tg): ii = np.arange(len(TD[tg])); return T[tg][:, ii, [IX[d] for d in TD[tg]]]


def st(x):
    x = np.asarray(x, float) / 1e4 if np.asarray(x).dtype.kind == 'i' else np.asarray(x, float); q = x[np.isfinite(x)]; return dict(n=len(q), win=int((q > 0).sum()), loss=int((q < 0).sum()), lsum=f4(q[q < 0].sum()), sum=f4(q.sum()), worst=f4(q.min()))


DG = {tg: diag(tg) for tg in TGS}                                                          # 제 날짜 기록으로 셈한 결과(규칙, 날)
def near(tg, r):
    """한 칸 옆(크기 · 손익 문턱 · 보는 시간 — 하나씩만 바꿈)의 합계: [옆 칸 수, 기준보다 낮지 않은 칸 수, 가장 낮은 합계]"""
    w, m, x, t = rule(r); k, a, _ = MEAS[m]; same = [q for q, (k2, a2, _z) in enumerate(MEAS) if k2 == k and a2 == a]; i = same.index(m); idx = lambda m, x, t: ((w * 64 + m) * 7 + x) * 4 + t
    nb = [idx(same[q], x, t) for q in (i - 1, i + 1) if 0 <= q < len(same)] + [idx(m, q, t) for q in (x - 1, x + 1) if 0 <= q < 7] + [idx(m, x, q) for q in (t - 1, t + 1) if 0 <= q < 4]; v = DG[tg][nb].sum(1); return [len(nb), int((v >= B4[tg].sum()).sum()), f4(v.min() / 1e4)]


def grid_of(tg, r):
    w, m, x, t = rule(r); k, a, _ = MEAS[m]; same = [q for q, (k2, a2, _z) in enumerate(MEAS) if k2 == k and a2 == a]; V = DG[tg]
    return dict(nm=nm_rule(r), size=[int(size_of(w, q)) for q in same], x=XS, sum=[[f4(V[((w * 64 + q) * 7 + c) * 4 + t].sum() / 1e4) for c in range(7)] for q in same], until=WIN[t][0])


OUT = dict(study='S-1227M', days=DAYS, side=[SIDE[d] for d in DAYS], base={}, stop={}, combo={}); FB7 = {}; rows = []
for tg in TGS:
    V = DG[tg]; o, s, l = order(V); b = B4[tg]; OUT['base'][tg] = dict(st(b), net=[f4(v) for v in BASE[tg]], days=TD[tg]); FB7[tg] = fam_best(V); chg = (V != b).sum(1); n = len(TD[tg]); better = (s > b.sum()); lb = (l > np.minimum(b, 0).sum()) & (s >= b.sum())
    print(f'\n[{TNM[tg]}] 기준 합계 {b.sum() / 1e4:.4f} 손실 {np.minimum(b, 0).sum() / 1e4:.4f} · 손절 규칙 {NR}개 가운데 합계가 는 것 {better.sum()} · 손실도 줄고 합계도 안 준 것 {lb.sum()}')
    def item(r):
        w, m, x, t = rule(r); v = V[r]; ch = np.where(v != b)[0]
        return dict(i=int(r), nm=nm_rule(r), fam=WHO[w][4], who=WHO[w][0], ser=WHO[w][1], sg=WHO[w][2], unit=WHO[w][3], meas=MEAS[m][0], span=MEAS[m][1], size=int(R_SIZE[r]), x=XS[x], until=WIN[t][0], **st(v), ds=f4((v.sum() - b.sum()) / 1e4), dl=f4((np.minimum(v, 0).sum() - np.minimum(b, 0).sum()) / 1e4), chg=len(ch),
                    oth={g: dict(sum=f4(DG[g][r].sum() / 1e4), ds=f4((DG[g][r].sum() - B4[g].sum()) / 1e4), dl=f4((np.minimum(DG[g][r], 0).sum() - np.minimum(B4[g], 0).sum()) / 1e4)) for g in TGS if g != tg}, near=near(tg, r), net=[f4(q / 1e4) for q in v], hit=[dict(d=TD[tg][k], t=(lambda f: hm(MM[f] + 1))(first_min(tg, TD[tg][k], 0, IX[TD[tg][k]])[w * 64 + m, x]), frm=f4(b[k] / 1e4), to=f4(v[k] / 1e4)) for k in ch])
    uniq, top = set(), []
    for r in o:                                                                            # 날마다 결과가 같은 규칙은 앞의 것 하나만
        k = V[r].tobytes()
        if k in uniq: continue
        uniq.add(k); top.append(item(r))
        if len(top) >= 60: break
    fb = [item(r) for r in FB7[tg]]; bw = [item(int(o[np.argmax(R_META[o, 0] == w)])) for w in range(13)]
    r0 = int(o[0])
    # 우연 재기: 수급 기록의 날짜를 바꿔 끼움(삼성전자는 매수하는 날끼리)
    pool = [IX[d] for d in TD[tg]]; U, inv = np.unique(T[tg][:, :, pool].reshape(NR, -1), axis=0, return_inverse=True); U = U.reshape(len(U), n, n); best = np.empty(A.perm_stop); lbest = np.empty(A.perm_stop, int); ii = np.arange(n); s0 = s[r0]; fx = np.zeros(A.perm_stop)
    for q in range(A.perm_stop):
        pi = RNG.permutation(n); v = U[:, ii, pi]; t_ = v.sum(1); best[q] = t_.max(); lbest[q] = int((t_ > b.sum()).sum()); fx[q] = t_[inv.ravel()[r0]]
    uo = U[:, ii, ii].sum(1)
    ch = dict(perms=A.perm_stop, best=f4(s0 / 1e4), p=f4((best >= s0).mean()), med=f4(np.median(best) / 1e4), p95=f4(np.quantile(best, .95) / 1e4), fixed_p=f4((fx >= s0).mean()), fixed_med=f4(np.median(fx) / 1e4), better=int((uo > b.sum()).sum()), better_med=int(np.median(lbest)), uniq=len(U))
    # 하루씩 빼고 고르기
    loo = []
    for q in range(n): keep = np.arange(n) != q; o2 = order(V[:, keep])[0][0]; loo.append((int(o2), int(V[o2, q])))
    bg = int(b.argmax()); ch['loo'] = dict(sum=f4(sum(v for _, v in loo) / 1e4), base=f4(b.sum() / 1e4), big=TD[tg][bg], nobig=[f4(sum(v for k, (_, v) in enumerate(loo) if k != bg) / 1e4), f4((b.sum() - b[bg]) / 1e4)], same=sum(1 for r, _ in loo if (V[r] == V[r0]).all()), picks=[dict(d=TD[tg][q], nm=nm_rule(r), net=f4(v / 1e4), base=f4(b[q] / 1e4)) for q, (r, v) in enumerate(loo)])
    OUT['stop'][tg] = dict(rules=NR, better=int(better.sum()), both=int(lb.sum()), top=top, fam=fb, who=bw, grid=grid_of(tg, r0), chance=ch)
    for r in o[:3000]: w_, m_, x_, t_ = rule(r); rows.append(dict(target=TNM[tg], rank=len([1 for q in rows if q['target'] == TNM[tg]]) + 1, name=nm_rule(r), who=WHO[w_][0], dir=WHO[w_][2], meas=MEAS[m_][0], span=MEAS[m_][1], size=int(R_SIZE[r]), loss_pct=XS[x_], until=WIN[t_][0], total=s[r] / 1e4, loss_sum=l[r] / 1e4, changed=int(chg[r])))
    for q in top[:12]: print('  ', q['sum'], '손실', q['lsum'], '바뀐 날', q['chg'], '|', q['nm'], '|', [(h['d'][5:], h['t'], h['frm'], h['to']) for h in q['hit']])
    print('   갈래마다:'); [print('     ', q['fam'], q['sum'], q['lsum'], q['nm'], [(h['d'][5:], h['t'], h['frm'], h['to']) for h in q['hit']]) for q in fb]
    print('   우연', {k: v for k, v in ch.items() if k != 'loo'}, '\n   하루씩 빼고', {k: v for k, v in ch['loo'].items() if k != 'picks'}, round(time.time() - T00), '초')
pd.DataFrame(rows).to_csv(f'{A.out}/combo10_stops.csv', index=False)
# 덧붙임 1 ③ 세 대상 모두에 같은 규칙을 썼을 때: 세 합계의 늘어난 몫을 더한 값이 가장 큰 규칙(참고 — 순위에는 쓰지 않음)
G3 = {tg: DG[tg].sum(1) - B4[tg].sum() for tg in TGS}; L3 = {tg: np.minimum(DG[tg], 0).sum(1) - np.minimum(B4[tg], 0).sum() for tg in TGS}; g3 = sum(G3.values()); ok3 = np.all([G3[t] > 0 for t in TGS], 0) & np.all([L3[t] > 0 for t in TGS], 0); o3 = np.lexsort((np.arange(NR), -R_SIZE, -R_META[:, 3], R_META[:, 2], -sum(L3.values()), -np.where(ok3, g3, -10 ** 9)))
OUT['stop3'] = dict(all_better=int(ok3.sum()), top=[]); seen3 = set()
for r in o3:
    k = tuple(DG[t][r].tobytes() for t in TGS)
    if k in seen3: continue
    seen3.add(k); w, m, x, t = rule(r); OUT['stop3']['top'].append(dict(i=int(r), nm=nm_rule(r), who=WHO[w][0], gain=f4(g3[r] / 1e4), by={tg: dict(st(DG[tg][r]), ds=f4(G3[tg][r] / 1e4), dl=f4(L3[tg][r] / 1e4), chg=int((DG[tg][r] != B4[tg]).sum()), near=near(tg, r), hit=[dict(d=TD[tg][k], t=(lambda f: hm(MM[f] + 1))(first_min(tg, TD[tg][k], 0, IX[TD[tg][k]])[w * 64 + m, x]), frm=f4(B4[tg][k] / 1e4), to=f4(DG[tg][r][k] / 1e4)) for k in np.where(DG[tg][r] != B4[tg])[0]]) for tg in TGS}))
    if len(OUT['stop3']['top']) >= 20: break
OUT['stop3']['grid'] = {tg: grid_of(tg, OUT['stop3']['top'][0]['i']) for tg in TGS}
BUYI, SELI = np.array([i for i, d in enumerate(DAYS) if SIDE[d] > 0]), np.array([i for i, d in enumerate(DAYS) if SIDE[d] < 0])


def perm_bs():
    """매수하는 날끼리 · 매도하는 날끼리 바꿔 끼운 차례(18일)"""
    p = np.arange(N); p[BUYI] = RNG.permutation(BUYI); p[SELI] = RNG.permutation(SELI); return p


U3 = np.unique(np.concatenate([T[tg][:, :, :].reshape(NR, -1) for tg in TGS], 1), axis=0); cut = [0, 18 * N, 30 * N, 48 * N]; UU = {tg: U3[:, cut[k]:cut[k + 1]].reshape(len(U3), len(TD[tg]), N) for k, tg in enumerate(TGS)}; b3 = sum(int(B4[t].sum()) for t in TGS); best3 = np.empty(A.perm_stop)
for q in range(A.perm_stop):
    p = perm_bs(); t_ = {tg: UU[tg][:, np.arange(len(TD[tg])), p[[IX[d] for d in TD[tg]]]].sum(1) - B4[tg].sum() for tg in TGS}; g_ = sum(t_.values()); best3[q] = np.where(np.all([t_[t] > 0 for t in TGS], 0), g_, -10 ** 9).max()
g0 = OUT['stop3']['top'][0]['gain'] * 1e4; OUT['stop3']['chance'] = dict(perms=A.perm_stop, best=OUT['stop3']['top'][0]['gain'], med=f4(np.median(best3) / 1e4), p95=f4(np.quantile(best3, .95) / 1e4), p=f4((best3 >= g0 - 0.5).mean())); del U3, UU
print('\n세 대상 모두 좋아진 규칙', OUT['stop3']['all_better'], '· 우연', OUT['stop3']['chance'], round(time.time() - T00), '초')
for q in OUT['stop3']['top'][:8]: print('  ', q['gain'], q['nm'], {k: (v['sum'], v['lsum'], v['chg']) for k, v in q['by'].items()})
# 덧붙임 1 ② 쉬기 재료까지 다시 고르기: S-1227L 의 쉬기 규칙 3,252개(쉬는 날 표)를 그때와 같은 차례로 다시 고름
SKP = pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'skip10_1227.csv.gz'), dtype={'flags': str}); SF = np.array([[c == '1' for c in f] for f in SKP['flags']]); KIN = []
SAMEK = ('전날 반대쪽 끝(매수=저가 · 매도=고가)에서 온 거리', '전날 우리 쪽 끝(매수=고가 · 매도=저가)을 넘은 정도', '전날 종가와의 거리', '전날 고가와의 거리', '전날 저가와의 거리', '현물 시가 갭', '밤사이 갭(선물)', '프리마켓 08:10 대형주 묶음', '프리마켓 08:50 대형주 묶음', '전날 매물 70% 구간 벗어난 정도', '전날 최대 매물 값과의 거리', '야간선물 등락(간밤)')
for n_ in SKP.feat:
    for t_ in (' 누적', ' 첫 30분(~09:30)', ' 09:30→10:00', ' 09:50→10:00'): n_ = n_.replace(t_, '')
    KIN.append('전날 대비 자리' if n_ in SAMEK else n_)
NBR = [[] for _ in range(len(SKP))]
for _, g in SKP.groupby(['feat', 'sd'], sort=False):
    ix = g.sort_values('th', kind='stable').index.to_list()
    for a_, r_ in enumerate(ix): NBR[r_] = [ix[k] for k in (a_ - 1, a_ + 1) if 0 <= k < len(ix)]
N1_, N2_ = np.array([(q + [i, i])[0] for i, q in enumerate(NBR)]), np.array([(q + [q[0] if q else i, i])[1] for i, q in enumerate(NBR)]); HASN = np.array([len(q) > 0 for q in NBR]); GB = (SKP.g == 0).to_numpy(); SAMI = np.array([IX[d] for d in TD['sam']])


def pick_skips(F):
    """F (규칙, 값 날) 쉬는 날 → 고른 규칙 넷(S-1227L 의 차례: 손실 합계 30% 넘게 줄고 전체 합계 안 준 것 → 나쁜 표시 적은 것 → 손실 합계 많이 준 것 → 이득)"""
    b = B4['fut']; y = np.where(F, 0, b); s_, l_ = y.sum(1), np.minimum(y, 0).sum(1); B_, L_ = int(b.sum()), int(np.minimum(b, 0).sum()); bg = int(b.argmax()); ok = (l_ >= 0.7 * L_) & (s_ >= B_ - 1) & F.any(1); dl = y - b
    c_, d_ = (s_ - y[:, bg]) >= B_ - b[bg] - 1, (dl.sum(1) - dl.max(1)) >= -1; up = s_ >= B_ - 1; e_ = np.where(HASN, up[N1_] & up[N2_], True); f_ = (-(F[:, SAMI] @ B4['sam']) >= -1) & (-(F @ B4['sf']) >= -1); bad = (~c_).astype(int) + ~d_ + ~e_ + ~f_ + GB
    ix = np.where(ok)[0]; ix = ix[np.lexsort((ix, -dl.sum(1)[ix], -l_[ix], bad[ix]))]; out, sg, kn = [], set(), set()
    for r_ in ix:
        k = y[r_].tobytes()
        if k in sg or KIN[r_] in kn: continue
        sg.add(k); kn.add(KIN[r_]); out.append(int(r_))
        if len(out) == 4: break
    return out


p0 = pick_skips(SF); print('쉬기 다시 고르기 — 제 날짜로 고른 넷이 쉬1~4 와 같은가', [(SKP.feat[r_], SKP.sd[r_], round(SKP.th[r_], 3)) for r_ in p0], bool((SF[p0] == SK_).all())); assert (SF[p0] == SK_).all()

# ─────────────────────────────── ② 조합
SUB = [tuple(k for k in range(4) if g >> k & 1) for g in range(16)]
NA, NP, NB_, NW, NS = 16, 6, 5, 8, 12; NX = NA * NP * NB_ * NW * NS; print('\n나오기 조합', NX, '· 전체', NX * 256); assert NX * 256 == 11796480
def new_key(tg, d, e, j, new7, F=None):
    """새 손절 7개: 나오는 봉(없으면 종가)"""
    F = first_min(tg, d, e, j) if F is None else F; q = P[tg, d, e]; xb = XB[tg, d, e]; r = [q['end']]
    for n_ in new7: w, m, x, t = rule(n_); f = F[w * 64 + m, x]; r.append(int(xb[f]) if f <= WIN[t][1] - 599 else q['end'])
    return np.array(r)


XB = {(tg, d, e): exits(tg, d, e) for tg in TGS for d in TD[tg] for e in range(4)}; FM = {}


def fmin(tg, d, e, j):
    if (tg, d, e, j) not in FM: FM[tg, d, e, j] = first_min(tg, d, e, j)
    return FM[tg, d, e, j]


def day_out(tg, d, e, j, new7, detail=False):
    """값 날 d · 들어가는 번호 e · 수급 날 j → 나오기 조합마다의 순수익(정수) [나 16, 꺾임 6, 외국인 반대 5, 새 손절 8, 손절 12]"""
    q = P[tg, d, e]; end = q['end']; at = q['at']; me = ENTRY[e]
    n = [at(621) if N1[j] else end, q['n2'], at(621) if (N3[j] and q['n3']) else end, at(611) if (N4[j] and me < 610) else end]
    kn = np.array([min([end] + [n[k] for k in g]) for g in SUB]); kp = np.array([end] + q['pull']); kb = np.array([end] + [at(BM[j, e, k] + 2) if BM[j, e, k] < 9999 else end for k in range(4)]); kw = new_key(tg, d, e, j, new7, fmin(tg, d, e, j))
    K = np.minimum(np.minimum(kn[:, None, None, None], kp[None, :, None, None]), np.minimum(kb[None, None, :, None], kw[None, None, None, :])); nb = q['nbi'][K]
    ks = np.array([2 * end] + [z[0] for z in q['stop']]); ns = np.array([q['nbi'][end]] + [int(np.rint(z[1] * 1e4)) for z in q['stop']], np.int32); hit = ks[None, None, None, None, :] < 2 * K[..., None]
    R = np.where(hit, ns, nb[..., None]).astype(np.int32)
    return (R, K, hit, n) if detail else R


for q in P.values(): q['nbi'] = I4(np.nan_to_num(q['nb']))


def patterns(js, sk4=None):
    """쉬기 16 × 늦게 16 → 날마다 들어가는 번호(−1 = 쉼)"""
    Z = np.empty((16, 16, len(js)), np.int8)
    for a, ga in enumerate(SUB):
        sk = np.zeros(len(js), bool)
        for k in ga: sk |= (SK_ if sk4 is None else sk4)[k][js]
        for c, gc in enumerate(SUB):
            e = np.zeros(len(js), np.int8); no = sk.copy()
            for k in gc: e = np.maximum(e, LTE[k]); no |= ~LT_[k][js]
            Z[a, c] = np.where(no, -1, e)
    return Z


def totals(tg, js, new7, w=None, sk4=None):
    """→ (무늬 256 → 고유 무늬 번호, 고유 무늬의 날별 번호, 합계 [고유 무늬, 나오기 조합], 날별 표 R[날, 들어가는 번호])"""
    ds = TD[tg]; R = np.stack([np.stack([day_out(tg, d, e, js[i], new7).reshape(-1) for e in range(4)]) for i, d in enumerate(ds)]); Z = patterns(js, sk4).reshape(256, -1); U, inv = np.unique(Z, axis=0, return_inverse=True); S_ = np.zeros((len(U), NX), np.int32)
    for u, z in enumerate(U):
        for i in range(len(ds)):
            if z[i] >= 0 and (w is None or w[i]): S_[u] += R[i, z[i]]
    return inv.ravel(), U, S_, R


# 방법 묶음: 쉬 16 × 늦 16 × 나 16 × 꺾임 쓰나 2 × 외국인 반대 2 × 새 손절 8 × 손절 2 — 크기는 합계가 가장 큰 것(같으면 느슨한 것)
SZ_P, SZ_B, SZ_S = [[0], [5, 4, 3, 2, 1]], [[0], [4, 3, 2, 1]], [[0], list(range(11, 0, -1))]
CNT = np.array([len(g) for g in SUB])


def methods(S_):
    """S_ [고유 무늬, 나오기 조합] → 방법 묶음마다 가장 큰 합계와 그 크기: (값 [무늬, 나 16, 새 8, 2, 2, 2], 크기 번호)"""
    Q = S_.reshape(len(S_), NA, NP, NB_, NW, NS); best = np.empty((len(S_), NA, NW, 2, 2, 2), np.int32); arg = np.empty((len(S_), NA, NW, 2, 2, 2, 3), np.int8)
    for a in range(2):
        for b in range(2):
            for c in range(2):
                sub = Q[:, :, SZ_P[a]][:, :, :, SZ_B[b]][..., SZ_S[c]]; sub = np.moveaxis(sub, 4, 2); sh = sub.shape; f = sub.reshape(sh[0], NA, NW, -1); k = f.argmax(-1); best[..., a, b, c] = np.take_along_axis(f, k[..., None], -1)[..., 0]   # 느슨한 크기부터 늘어놓아 같은 값이면 앞의 것
                x, y, z = np.unravel_index(k, sh[3:]); arg[..., a, b, c, 0] = np.array(SZ_P[a])[x]; arg[..., a, b, c, 1] = np.array(SZ_B[b])[y]; arg[..., a, b, c, 2] = np.array(SZ_S[c])[z]
    return best, arg


def ranking(tg, js, new7, k=10, w=None):
    """10위까지: 방법 묶음마다 하나 → 날마다 결과가 같은 묶음은 방법이 적은 것 하나 → 합계 큰 순 → 방법이 적은 것 → 손실 합계가 작은 것"""
    inv, U, S_, R = totals(tg, js, new7, w); best, arg = methods(S_); n = len(TD[tg]); G = best[inv].reshape(16, 16, NA, NW, 2, 2, 2)       # [쉬, 늦, 나, 새, 꺾임, 외국인 반대, 손절]
    cnt = (CNT[:, None, None, None, None, None, None] + CNT[None, :, None, None, None, None, None] + CNT[None, None, :, None, None, None, None] + (np.arange(NW) > 0)[None, None, None, :, None, None, None] + np.arange(2)[:, None, None] + np.arange(2)[:, None] + np.arange(2)).astype(np.int8)
    g, c = G.reshape(-1), np.broadcast_to(cnt, G.shape).reshape(-1); vals = np.unique(g)[::-1]; out, seen, kw = [], set(), (np.ones(n, bool) if w is None else np.asarray(w, bool))
    for v in vals:
        cand = np.where(g == v)[0]; cand = cand[np.argsort(c[cand], kind='stable')]; grp = []
        for q in cand:
            a, l_, na, nw, p, b, s_ = np.unravel_index(q, G.shape); u = inv[a * 16 + l_]; sz = arg[u, na, nw, p, b, s_]; xi = np.ravel_multi_index((na, sz[0], sz[1], nw, sz[2]), (NA, NP, NB_, NW, NS)); z = U[u]; dv = np.array([R[i, z[i], xi] if z[i] >= 0 else 10 ** 8 for i in range(n)], np.int64); key = dv[kw].tobytes()
            if key in seen: continue
            seen.add(key); y = np.where(dv == 10 ** 8, 0, dv); grp.append((int(c[q]), -int(np.minimum(y[kw], 0).sum()), int(q), dict(a=int(a), l=int(l_), na=int(na), nw=int(nw), pull=int(sz[0]), back=int(sz[1]), stop=int(sz[2]), xi=int(xi), v=int(v), dv=dv)))
        grp.sort(key=lambda t: t[:3]); out += [t[3] for t in grp]
        if len(out) >= k: break
    return out[:k], S_, inv, R


def nm_combo(tg, c, new7):
    r = [f'쉬{k + 1}' for k in SUB[c['a']]] + [f'늦{k + 1}' for k in SUB[c['l']]] + [f'나{k + 1}' for k in SUB[c['na']]]
    if c['pull']: r.append(f'꺾임 {PULL[c["pull"] - 1]:g}%')
    if c['back']: r.append(f'외국인 반대 {BACK[c["back"] - 1]:,}계약')
    if c['stop']: r.append(f'손절 {STOP[c["stop"] - 1]:g}%')
    if c['nw']: r.append('새 손절[' + nm_rule(new7[c['nw'] - 1]) + ']')
    return ' + '.join(r) or '종가까지'


def detail(tg, d, c, new7):
    """그날 무엇을 했나: 들어간 시각 · 나온 시각 · 까닭 · 순수익 · 원"""
    js = IX[d]; z = patterns([js])[c['a'], c['l'], 0]
    if z < 0:
        why = [f'쉬{k + 1}' for k in SUB[c['a']] if SK_[k][js]] + [f'늦{k + 1}' for k in SUB[c['l']] if not LT_[k][js]]; return dict(d=d, act='쉼', why=why, net=None, won=None)
    e = int(z); R, K, hit, n = day_out(tg, d, e, js, new7, True); q = P[tg, d, e]; ix = (c['na'], c['pull'], c['back'], c['nw'], c['stop']); k = int(K[ix[:4]]); b = q['b']; tin = hm(b.m[q['i0']])
    if hit[ix]: s_ = q['stop'][c['stop'] - 1]; return dict(d=d, act='거래', tin=tin, tout=hm(b.m[s_[0] // 2]), why=[f'손절 {STOP[c["stop"] - 1]:g}%'], net=f4(s_[1]), won=int(s_[2]))
    why = []
    if k < q['end']:
        why += [f'나{g + 1}' for g in SUB[c['na']] if n[g] == k]
        if c['pull'] and q['pull'][c['pull'] - 1] == k: why.append('꺾임')
        if c['back'] and BM[js, e, c['back'] - 1] < 9999 and q['at'](BM[js, e, c['back'] - 1] + 2) == k: why.append('외국인 반대')
        if c['nw'] and new_key(tg, d, e, js, new7, fmin(tg, d, e, js))[c['nw']] == k: why.append('새 손절')
    return dict(d=d, act='거래', tin=tin, tout=hm(b.m[k]) if k < len(b.t) else hm(T_END[tg]), why=why or ['종가'], net=f4(q['nb'][k]), won=int(q['wn'][k]))


print('\n② 조합', round(time.time() - T00), '초')
for tg in TGS:
    js = np.array([IX[d] for d in TD[tg]]); n = len(js); new7 = FB7[tg]; top, S_, inv, R = ranking(tg, js, new7); b = B4[tg]; res = []; cnts = np.bincount(inv, minlength=len(S_)); more = int(((S_ > b.sum()).sum(1) * cnts).sum())
    print(f'\n[{TNM[tg]}] 조합 11,796,480가지 가운데 합계가 는 것 {more:,} · 새 손절 재료', [nm_rule(r) for r in new7], round(time.time() - T00), '초')
    # 우연 재기: 수급·아침 기록의 날짜를 바꿔 끼우고 새 손절도 다시 고름
    pb, fx = np.empty(A.perm_combo), np.empty((A.perm_combo, len(top))); ii = np.arange(n)
    for q in range(A.perm_combo):
        pi = js[RNG.permutation(n)]; n7 = fam_best(T[tg][:, ii, pi]); _, _, S2, _ = totals(tg, pi, n7); pb[q] = S2.max()
    pc = np.empty(A.perm_combo)                                                            # 덧붙임 1 ②: 쉬기 재료 넷도 다시 고름
    for q in range(A.perm_combo):
        p18 = perm_bs() if tg == 'sam' else RNG.permutation(N); pk = pick_skips(SF[:, p18]); sk4 = np.zeros((4, N), bool); sk4[:len(pk)] = SF[pk]; pi = p18[js]; n7 = fam_best(T[tg][:, ii, pi]); _, _, S2, _ = totals(tg, pi, n7, sk4=sk4); pc[q] = S2.max()
    TB = np.zeros((len(top), n, N), np.int32)                                              # 고정한 조합을 다른 날 기록에 끼웠을 때
    for i, d in enumerate(TD[tg]):
        for j in range(N):
            Z = patterns([j])[:, :, 0]; Rj = {}
            for k, c in enumerate(top):
                e = int(Z[c['a'], c['l']])
                if e < 0: continue
                if e not in Rj: Rj[e] = day_out(tg, d, e, j, new7).reshape(-1)
                TB[k, i, j] = Rj[e][c['xi']]
    fx = np.array([[TB[k][ii, pi].sum() for k in range(len(top))] for pi in (js[RNG.permutation(n)] for _ in range(2000))]); print('   우연 재기', round(time.time() - T00), '초')
    # 하루씩 빼고 고르기(새 손절도 다시 고름)
    loo = []; V = DG[tg]
    for q in range(n):
        w = np.arange(n) != q; n7 = fam_best(V[:, w]); t1 = ranking(tg, js, n7, k=1, w=w)[0][0]; v = t1['dv'][q]; loo.append(dict(d=TD[tg][q], nm=nm_combo(tg, t1, n7), net=None if v == 10 ** 8 else f4(v / 1e4), base=f4(b[q] / 1e4), sum17=f4(t1['v'] / 1e4)))
    ls = sum(x['net'] or 0 for x in loo); print('   하루씩 빼고 고른 1위를 뺀 날에 댄 합계', round(ls, 4), '· 기준', b.sum() / 1e4, round(time.time() - T00), '초')
    for r, c in enumerate(top):
        dv = c['dv']; y = np.where(dv == 10 ** 8, 0, dv); q = np.where(dv == 10 ** 8, np.nan, dv / 1e4); dt = [detail(tg, d, c, new7) for d in TD[tg]]; assert abs(sum(x['net'] or 0 for x in dt) - c['v'] / 1e4) < 1e-6, (tg, r)
        ab = []                                                                            # 한 방법씩 빼면
        parts = [('쉬', 'a', k) for k in SUB[c['a']]] + [('늦', 'l', k) for k in SUB[c['l']]] + [('나', 'na', k) for k in SUB[c['na']]] + [(x, x, 0) for x in ('pull', 'back', 'stop', 'nw') if c[x]]
        for lab, fld, k in parts:
            z = dict(c); z[fld] = (c[fld] & ~(1 << k)) if fld in ('a', 'l', 'na') else 0; xi = np.ravel_multi_index((z['na'], z['pull'], z['back'], z['nw'], z['stop']), (NA, NP, NB_, NW, NS)); ab.append(dict(m=f'{lab}{k + 1}' if fld in ('a', 'l', 'na') else {'pull': '꺾임', 'back': '외국인 반대', 'stop': '손절', 'nw': '새 손절'}[lab], sum=f4(S_[inv[z['a'] * 16 + z['l']], xi] / 1e4)))
        big = int(np.argmax(b)); it = dict(rank=r + 1, nm=nm_combo(tg, c, new7), skip=[f'쉬{k + 1}' for k in SUB[c['a']]], late=[f'늦{k + 1}' for k in SUB[c['l']]], leave=[f'나{k + 1}' for k in SUB[c['na']]], pull=PULL[c['pull'] - 1] if c['pull'] else None, back=BACK[c['back'] - 1] if c['back'] else None, stop=STOP[c['stop'] - 1] if c['stop'] else None,
                 new=next(x for x in OUT['stop'][tg]['fam'] if x['i'] == new7[c['nw'] - 1])['i'] if c['nw'] else None, new_nm=nm_rule(new7[c['nw'] - 1]) if c['nw'] else None, **st(q), won=sum(x['won'] or 0 for x in dt), ds=f4((c['v'] - b.sum()) / 1e4), dl=f4((np.minimum(y, 0).sum() - np.minimum(b, 0).sum()) / 1e4), chg=int((y != b).sum() + ((dv == 10 ** 8) & (b == 0)).sum()),
                 avoid=int(((b < 0) & (y >= 0)).sum()), miss=int(((b > 0) & (y <= 0)).sum()), p_fixed=f4((fx[:, r] >= c['v']).mean()), fixed_med=f4(np.median(fx[:, r]) / 1e4), nobig=[f4(np.delete(y, big).sum() / 1e4), f4(np.delete(b, big).sum() / 1e4)], ab=ab, days=dt)
        res.append(it); print(f"   {r + 1}위 합계 {it['sum']} (기준 {b.sum() / 1e4:.4f}, {it['ds']:+.2f}) 손실 {it['loss']}번 {it['lsum']} 가장 나쁜 {it['worst']} 거래 {it['n']} 바뀐 날 {it['chg']} | {it['nm']} | 우연 {it['p_fixed']} | 빼면 {[(x['m'], x['sum']) for x in ab]}")
        if r < 3: print('       ', [(x['d'][5:], x.get('tin'), x.get('tout'), x['why'], x['net']) for x in dt])
    OUT['combo'][tg] = dict(n=NX * 256, more=more, new7=[dict(i=int(r), nm=nm_rule(r)) for r in new7], top=res, chance=dict(perms=A.perm_combo, best=f4(top[0]['v'] / 1e4), med=f4(np.median(pb) / 1e4), p95=f4(np.quantile(pb, .95) / 1e4), p=f4((pb >= top[0]['v']).mean()), med2=f4(np.median(pc) / 1e4), p952=f4(np.quantile(pc, .95) / 1e4), p2=f4((pc >= top[0]['v']).mean())),
                            loo=dict(sum=f4(ls), base=f4(b.sum() / 1e4), big=TD[tg][int(b.argmax())], nobig=[f4(sum(x['net'] or 0 for k, x in enumerate(loo) if k != int(b.argmax()))), f4((b.sum() - b.max()) / 1e4)], rows=loo))
    print('   우연', OUT['combo'][tg]['chance'])

# ─────────────────────────────── 매일 기록 모듈(a10r)과 맞춰 봄: 재료 12개를 하나씩 쓴 결과
try:
    AR = json.load(open(f'{A.main}/docs/paper/data/a10r.json', encoding='utf-8')); D_ = {x['d']: x for x in AR['days']}; bad = tot = 0
    for tg in TGS:
        js = np.array([IX[d] for d in TD[tg]]); R0 = {(i, e): day_out(tg, d, e, js[i], FB7[tg]) for i, d in enumerate(TD[tg]) for e in range(4)}; Z = patterns(js)
        for k in range(12):
            for i, d in enumerate(TD[tg]):
                a, l_, na = (1 << k if k < 4 else 0), (1 << (k - 8) if k >= 8 else 0), (1 << (k - 4) if 4 <= k < 8 else 0); e = int(Z[a, l_, i]); v = None if e < 0 else R0[i, e][na, 0, 0, 0, 0] / 1e4; q = D_[d]['c'][['쉬1', '쉬2', '쉬3', '쉬4', '나1', '나2', '나3', '나4', '늦1', '늦2', '늦3', '늦4'][k]].get(tg); q = q[0] if q else None; tot += 1
                if (v is None) != (q is None) or (v is not None and abs(v - q) > 1e-6): bad += 1; print('다름', tg, k, d, v, q)
    OUT['check'] = dict(a10r=[tot, bad]); print('\n매일 기록 모듈과 견준 칸', tot, '· 다른 칸', bad)
except FileNotFoundError: print('a10r.json 없음')
OUT['mat'] = dict(skip={f'쉬{k + 1}': [DAYS[j] for j in range(N) if SK_[k][j]] for k in range(4)}, late_no={f'늦{k + 1}': [DAYS[j] for j in range(N) if not LT_[k][j]] for k in range(4)}, leave={'나1': [DAYS[j] for j in range(N) if N1[j]], '나3(외국인만)': [DAYS[j] for j in range(N) if N3[j]], '나4': [DAYS[j] for j in range(N) if N4[j]]}, has={f'{w[0]}{"" if w[2] > 0 else " (우리 쪽으로)"}': int(HAS[:, k].sum()) for k, w in enumerate(WHO)})
json.dump(OUT, open(f'{A.out}/combo10.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1); print('끝', round(time.time() - T00), '초')

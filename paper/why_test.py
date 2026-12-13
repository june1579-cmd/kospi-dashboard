# 수익이 나지 않는 이유 가르기 + 나아지는 길 네 방향 시험 (2026-12-13 사용자 요청 — "오늘 나눈 대화에서 수익이 나아지지않는 이유를 찾고 나아지기위해 필요한 것을 찾아")
#   사용자 선택: 범위 = 새 계산으로 원인 가르기 · 나아짐 기준 = 앞·뒤 절반 모두 수익 · 찾을 방향 = 비용 줄이기 / 더 일찍 들어가기 / 더 길게 들고 가기 / 매도·시장 빼기
#               · 자료 = PC 에 있는 자료도 활용(PC 분봉 수집기의 전 종목 1분봉 → paper/pc_extract.py 로 줄여 pc-bars 가지) · 남기기 = 대화 표 + 총괄 웹판
#   하는 일  A 테마 쪽(pc-bars 가 있는 날): 강세 판정을 그날 분봉으로 다시 계산(theme/core.py 그대로) → 강세로 올라선 순간 전부(골라내지 않음)를 사건으로
#              ① 사건 앞뒤 값 흐름(−60분~+120분) ② 들어가는 시각을 15분 앞~6분 뒤로 옮겨 본 손익 ③ 손익을 시장·테마·종목·비용으로 가르기 ④ 네 방향 변형
#            B 지수 쪽(1년): '잘 맞는 부분' 15개 신호를 12월 9일이 아니라 1년 전체에서 같은 꼴로 다시 거래 + 맞힌 것(전날 종가 기준)과 벌 수 있는 구간(판단 시각 뒤) 견주기
#              + 밤사이·장중 나눠 보기(15:15 → 다음 날 시가 / 09:30 → 15:15)
#   읽기만 한다: 가상 체결·비용은 paper/rules.json 값(종목 수수료 0.015%×2 + 매도세 0.2% + 호가 1칸씩)을 그대로 쓴다. 장부·규칙·등급은 건드리지 않고 주문도 내지 않는다.
#   약속: 5분 눈금 g 의 판정은 시각이 g 이하인 1분봉까지 본 값(theme/hist.py) → g+1분에 안다. '바로 들어감' = 눈금 g+5 묶음의 시가(g+1분 1분봉 시가),
#         앞선 시험(theme_combo)의 '눈금 + 5분 뒤' = 그다음 묶음 시가(g+6분). 나갈 때도 같다.
import argparse, csv, glob, gzip, json, math, os, sys
from bisect import bisect_left

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from theme import core as TC                                     # noqa: E402
from paper.core import tick_stock, jload                          # noqa: E402
from paper.theme_combo import members, T_NAME                     # noqa: E402

NG = 79                                                          # 눈금 09:00(0) … 15:30(78)
I0930, I1400, I1515, I1530 = 6, 60, 75, 78
FEE, TAX = 0.015, 0.2
COST = 2 * FEE + TAX
SPLIT = '2026-10-27'                                             # 앞선 시험과 같은 앞·뒤 절반 경계(9/8~10/27 · 10/28~)
P = lambda *a: os.path.join(ROOT, *a)
hm = lambda i: f'{(540 + 5 * i) // 60:02d}:{(540 + 5 * i) % 60:02d}'
r3 = lambda x: None if x is None or x != x else round(float(x), 3)


def ffill(a):
    m = np.isnan(a); idx = np.where(~m, np.arange(a.shape[1]), 0); np.maximum.accumulate(idx, axis=1, out=idx)
    return a[np.arange(a.shape[0])[:, None], idx]


def read_daily(td):
    D = {}
    for f in sorted(glob.glob(os.path.join(td, 'daily', '2*.csv.gz'))):
        with gzip.open(f, 'rt', encoding='utf-8') as fh:
            for r in csv.DictReader(fh):
                try: D.setdefault(r['date'], {})[r['code']] = (float(r['close']), float(r['value']))
                except Exception: pass
    return D


class PDay:
    """pc-bars 하루치: 종목 × 눈금 배열. O·H·L·C = 그 5분 묶음의 시·고·저·종, SC·SCV = 그 눈금까지 마지막 값·누적 거래대금"""
    def __init__(s, d, path):
        t = pd.read_parquet(path); codes = sorted(t['code'].unique()); s.d = d; s.codes = codes; s.ix = {c: i for i, c in enumerate(codes)}; n = len(codes)
        ci = t['code'].map(s.ix).values; gi = ((t['g'].values.astype(int) - 540) // 5)

        def arr(k):
            a = np.full((n, NG), np.nan); a[ci, gi] = t[k].values.astype(float); return a
        s.O, s.H, s.L, s.C, s.CV = arr('o'), arr('h'), arr('l'), arr('c'), arr('cv')
        s.SC = ffill(s.C); s.SCV = ffill(s.CV)
        fo = np.where(~np.isnan(s.O), np.arange(NG), NG).min(axis=1)                 # 그날 첫 거래 묶음
        s.dopen = np.array([s.O[i, f] if f < NG else np.nan for i, f in enumerate(fo)])


def grid_day(d, Pd, D, days, L, Ls, Gh):
    """그날 5분 눈금마다 테마 지표·판정을 다시 계산(theme/hist.py 의 과거 계산과 같은 식·같은 종목 범위)"""
    i = days.index(d); prev = D[days[i - 1]]; base = {}
    tots = [sum(v for c, (cl, v) in D[x].items() if c in Ls) for x in days[i - 20:i]]
    for gid, layer, name, codes in Gh:
        sh = [100.0 * sum(D[x].get(c, (0, 0))[1] for c in codes) / t for x, t in zip(days[i - 20:i], tots) if t]
        if sh and sum(sh) > 0: base[gid] = sum(sh) / len(sh)
    use = []
    for c in L:
        if c not in prev or c not in Pd.ix or not prev[c][0]: continue
        k = Pd.ix[c]; last = Pd.SC[k, -1]
        if last != last: continue
        dl = (D.get(d) or {}).get(c)
        if dl and dl[0] and abs(last / dl[0] - 1) > 0.02: continue               # 분봉 마지막 값과 일봉 종가가 다르면(권리락 등) 그날은 뺀다
        use.append((c, k, prev[c][0]))
    F = {}; MK = np.full(NG, np.nan)
    for gi in range(1, NG):
        snap = {}
        for c, k, pc in use:
            p = Pd.SC[k, gi]; v = Pd.SCV[k, gi]
            if p == p and v == v and v > 0 and p: snap[c] = (100.0 * (p / pc - 1), v)
        if len(snap) < 50: continue
        mkt, R = TC.compute(snap, Gh, base=base)
        if mkt['ret'] is not None: MK[gi] = mkt['ret']
        for gid, r in R.items():
            if r['layer'] != 'T': continue
            a = F.get(gid)
            if a is None: a = F[gid] = {k: np.full(NG, np.nan) for k in ('state', 'score', 'ret', 'breadth', 'conc')}
            a['state'][gi] = r['state']; a['ret'][gi] = r['ret']; a['breadth'][gi] = r['breadth']
            if r['score'] is not None: a['score'][gi] = r['score']
            if r['conc'] is not None: a['conc'][gi] = r['conc']
    return F, MK


def check_grp5(td, d, F):
    """저장소에 이미 있는 과거 계산(theme-data grp5)과 다시 계산한 판정이 같은지"""
    p = os.path.join(td, 'grp5', d + '.csv.gz')
    if not os.path.exists(p): return None
    g = pd.read_csv(p, usecols=['t', 'gid', 'ret', 'state']); g = g[g['gid'].astype(str).str.startswith('T')]
    n = same = s2 = s2same = 0; dif = []
    for t, gid, ret, st in zip(g['t'], g['gid'], g['ret'], g['state']):
        gi = (int(t[:2]) * 60 + int(t[3:]) - 540) // 5; a = F.get(gid)
        if a is None or not (0 <= gi < NG) or a['state'][gi] != a['state'][gi]: continue
        n += 1; same += int(a['state'][gi] == st); dif.append(abs(a['ret'][gi] - ret))
        if st == 2: s2 += 1; s2same += int(a['state'][gi] == 2)
    return dict(n=n, same=same, s2=s2, s2same=s2same, absdiff=float(np.mean(dif)) if dif else None)


# ---------------------------------------------------------------- 사건
def find_events(F, MK):
    """테마마다: on = 09:30~14:00 에 처음 강세로 올라선 눈금(앞선 시험과 같은 뜻) · open = 09:05~09:25 에 이미 강세 · pre = 강세 문턱 아래(점수 70↑·시장보다 0.5%p↑·오름)에 처음 든 눈금
       · rise = 15분 사이 점수 15 오르고 60 이상 · conc = 거래대금 쏠림이 평소의 2배 이상이고 15분 사이 0.5 늘었는데 값은 아직 시장보다 1%p 미만 · weak = 처음 약세(state −2)로 내려선 눈금. pre·rise 는 그 전에 강세였던 적이 없을 때만"""
    ev = []
    for gid, a in F.items():
        s = a['state']; sc = a['score']; rt = a['ret']; cn = a['conc']
        ons = [i for i in range(I0930, I1400 + 1) if s[i] == 2 and s[i - 1] == s[i - 1] and s[i - 1] != 2]
        if ons:
            i = ons[0]; rank = int(sum(1 for g2, b in F.items() if b['score'][i] == b['score'][i] and b['score'][i] > sc[i])) + 1
            ev.append(dict(kind='on', gid=gid, j=i, score=float(sc[i]), rank=rank))
        op = [i for i in range(1, I0930) if s[i] == 2]
        if op: ev.append(dict(kind='open', gid=gid, j=op[0], score=float(sc[op[0]])))
        first2 = next((i for i in range(1, NG) if s[i] == 2), NG)
        for kind, cond in (('pre', lambda i: sc[i] >= 70 and rt[i] > 0 and MK[i] == MK[i] and rt[i] - MK[i] >= 0.5 and s[i] != 2),
                           ('rise', lambda i: i >= 4 and sc[i] >= 60 and sc[i - 3] == sc[i - 3] and sc[i] - sc[i - 3] >= 15 and s[i] != 2),
                           ('conc', lambda i: i >= 4 and cn[i] == cn[i] and cn[i - 3] == cn[i - 3] and cn[i] >= 2.0 and cn[i] - cn[i - 3] >= 0.5 and MK[i] == MK[i] and rt[i] - MK[i] < 1.0 and s[i] != 2)):
            c = [i for i in range(2, I1400 + 1) if i < first2 and sc[i] == sc[i] and rt[i] == rt[i] and cond(i)]
            if c: ev.append(dict(kind=kind, gid=gid, j=c[0], score=float(sc[c[0]]), later2=int(first2 <= I1515)))
        wk = [i for i in range(I0930, I1400 + 1) if s[i] == -2 and s[i - 1] == s[i - 1] and s[i - 1] != -2]
        if wk: ev.append(dict(kind='weak', gid=gid, j=wk[0], score=float(sc[wk[0]])))
    return ev


def cool_idx(a, j, end=I1515):
    """테마 평균 수익이 들어간 뒤 고점보다 0.3%p 밀린 첫 눈금(앞선 시험이 앞 절반에서 고른 식는 기준). 없으면 15:15"""
    r = a['ret']; pk = r[j]
    for i in range(j + 1, end + 1):
        if r[i] != r[i]: continue
        if pk != pk or r[i] > pk: pk = r[i]
        if pk - r[i] >= 0.3: return i
    return end


def pick_members(Pd, gid, j):
    ks = [Pd.ix[c] for c in members(gid) if c in Pd.ix]
    ok = [k for k in ks if Pd.SC[k, j] == Pd.SC[k, j] and Pd.dopen[k] == Pd.dopen[k] and Pd.dopen[k] > 0]
    if len(ok) < 3: return None
    rise = sorted((Pd.SC[k, j] / Pd.dopen[k] - 1, k) for k in ok)
    return dict(lead=[rise[-1][1]], lag=[rise[0][1]], all=ok)


def px_open(Pd, k, b, span=2):
    for x in range(b, min(b + span, NG)):
        if Pd.O[k, x] == Pd.O[k, x]: return x, float(Pd.O[k, x])
    return None


def trade(Pd, k, b_in, x_out, tp=None, sl=None, limit=None):
    """b_in 묶음 시가에 사서(호가 1칸 불리) x_out 눈금을 본 직후(x_out+1 묶음 시가)에 판다. tp·sl = %, limit = 그 값에 지정가 매수(다음 5분 안에 그 값 아래로 거래돼야 체결)"""
    if limit is not None:
        if b_in >= NG or not (Pd.L[k, b_in] == Pd.L[k, b_in]) or not (Pd.L[k, b_in] < limit): return None
        bi, raw_in, ein = b_in, float(limit), float(limit)
    else:
        e = px_open(Pd, k, b_in)
        if e is None: return None
        bi, raw_in = e; ein = raw_in + tick_stock(raw_in)
    if bi > x_out: return None
    raw_out = None; why = 'time'; lim_out = False
    if tp or sl:
        tp_px = None
        if tp:
            tp_px = ein * (1 + tp / 100); tk = tick_stock(tp_px); tp_px = math.ceil(tp_px / tk - 1e-9) * tk
        sl_px = ein * (1 - sl / 100) if sl else None
        for x in range(bi, min(x_out, NG - 1) + 1):
            h, l, o = Pd.H[k, x], Pd.L[k, x], Pd.O[k, x]
            if h != h: continue
            if sl_px is not None and l <= sl_px:
                raw_out = float(o) if (x > bi and o < sl_px) else float(sl_px); why = 'stop'; break
            if tp_px is not None and h >= tp_px:
                raw_out = float(tp_px); why = 'target'; lim_out = True; break
    if raw_out is None:
        e = px_open(Pd, k, x_out + 1, 3)
        if e is not None: raw_out = e[1]
        else:
            v = Pd.SC[k, min(x_out, NG - 1)]
            if v != v: return None
            raw_out = float(v)
    eout = raw_out if lim_out else raw_out - tick_stock(raw_out)
    return dict(net=(eout / ein - 1) * 100 - COST, mid=(raw_out / raw_in - 1) * 100, slip=(raw_out / raw_in - eout / ein) * 100, why=why, ein=ein, raw_in=raw_in, bi=bi)


def net_px(raw_in, raw_out):
    ein = raw_in + tick_stock(raw_in); eout = raw_out - tick_stock(raw_out)
    return (eout / ein - 1) * 100 - COST


def summ(recs):
    if not recs: return None
    v = np.array([x[1] for x in recs], float); by = {}
    for d, x in recs: by.setdefault(d, []).append(x)
    dm = np.array([np.mean(x) for x in by.values()]); sd = dm.std(ddof=1) if len(dm) > 2 else 0
    return dict(n=int(len(v)), days=int(len(dm)), mean=round(float(v.mean()), 3), win=round(100 * float((v > 0).mean()), 1),
                t=round(float(dm.mean() / (sd / math.sqrt(len(dm)))), 2) if sd > 0 else None, dsum=round(float(dm.sum()), 2))


def seg(recs, split=SPLIT, lo='2026-01-01'):
    return dict(all=summ(recs), y25=summ([r for r in recs if r[0] < lo]), front=summ([r for r in recs if lo <= r[0] <= split]), back=summ([r for r in recs if r[0] > split]),
                dec=summ([r for r in recs if r[0] >= '2026-12-01']))


def passed(sg, min_n=15):
    f, b = sg.get('front'), sg.get('back')
    return bool(f and b and f['n'] >= min_n and b['n'] >= min_n and f['mean'] > 0 and b['mean'] > 0)


# ---------------------------------------------------------------- A. 테마 쪽
def theme_part(a, X):
    M, G = TC.load_map(); L = json.load(open(os.path.join(a.td, 'hist', 'leaders.json'), encoding='utf-8'))['codes']; Ls = set(L)
    Gh = [(gid, layer, name, [c for c in codes if c in Ls]) for gid, layer, name, codes in G]
    D = read_daily(a.td); days = sorted(D)
    pdays = sorted(os.path.basename(f)[:10] for f in glob.glob(os.path.join(a.pcb, '2*.parquet')))
    pdays = [d for d in pdays if d in D and days.index(d) >= 21]
    print('pc-bars 날짜', len(pdays), pdays[:1], pdays[-1:], flush=True)
    K = {}                                                      # KODEX 200 그날 분봉(시장 빼기·견줄 값)

    def kday(d):
        if d not in K:
            try: K[d] = X.day('K200', d) if X is not None else None
            except Exception: K[d] = None
        return K[d]

    def kpx(d, gi_after):                                       # 눈금 gi 를 본 직후(+1분) KODEX 200 값
        kd = kday(d)
        if kd is None: return None
        mm = 540 + 5 * gi_after + 1; i = bisect_left(kd.t, (mm // 60) * 10000 + (mm % 60) * 100)
        return float(kd.o[i]) if i < len(kd.t) else float(kd.c[-1])

    def kclose(d):
        kd = kday(d); return None if kd is None else float(kd.c[-1])
    LF = {}

    def lead_fwd(d, h):                                         # 주도 종목 평균의 종가 → h거래일 뒤 종가 수익(%)
        if h == 0: return 0.0
        if (d, h) not in LF:
            i = days.index(d); v = None
            if i + h < len(days):
                a0, a1 = D[d], D[days[i + h]]; xs = [a1[c][0] / a0[c][0] - 1 for c in L if c in a0 and c in a1 and a0[c][0] and abs(a1[c][0] / a0[c][0] - 1) < 0.6]
                v = 100 * float(np.mean(xs)) if len(xs) >= 50 else None
            LF[(d, h)] = v
        return LF[(d, h)]
    OFFS = list(range(-12, 25)); study = {k: {o: [] for o in OFFS} for k in ('theme', 'lead', 'all', 'mkt')}
    V = {}                                                      # 변형 이름 → [(날짜, 순수익 %)]
    add = lambda name, d, x: V.setdefault(name, []).append((d, float(x)))
    dec = {k: [] for k in ('mid', 'mkt', 'rel', 'stock', 'slip', 'fee', 'net', 'run60', 'run_open', 'lead_rise', 'hold_min')}
    valid = dict(n=0, same=0, s2=0, s2same=0, days=0, absdiff=[]); valid_rt = dict(n=0, same=0, s2=0, s2same=0, days=0, absdiff=[]); meta = jload(os.path.join(a.td, 'grp5', 'meta.json'), {}) or {}; counts = {}; conv = {'pre': [0, 0], 'rise': [0, 0], 'conc': [0, 0]}; fills = [0, 0]
    prevP = prevF = None; prevd = None; weak_path = {o: [] for o in (0, 6, 12, 24)}
    for n, d in enumerate(pdays):
        Pd = PDay(d, os.path.join(a.pcb, d + '.parquet')); F, MK = grid_day(d, Pd, D, days, L, Ls, Gh)
        c = check_grp5(a.td, d, F)
        if c and c['n']:
            vv = valid if d in meta else valid_rt
            for k in ('n', 'same', 's2', 's2same'): vv[k] += c[k]
            vv['days'] += 1; vv['absdiff'].append(c['absdiff'])
        ev = find_events(F, MK); di = days.index(d); nxt = days[di + 1] if di + 1 < len(days) else None
        cl = lambda code, h: (D.get(days[di + h]) or {}).get(code, (None,))[0] if di + h < len(days) else None
        for e in ev:
            counts[e['kind']] = counts.get(e['kind'], 0) + 1
            gid, j = e['gid'], e['j']; A = F[gid]
            if e['kind'] == 'weak':
                pk = pick_members(Pd, gid, j)
                if pk:
                    for o in weak_path:
                        if j + o < NG:
                            xs = [Pd.SC[k, j + o] / Pd.SC[k, j] - 1 for k in pk['all'] if Pd.SC[k, j + o] == Pd.SC[k, j + o]]
                            if xs and MK[j + o] == MK[j + o] and MK[j] == MK[j]: weak_path[o].append((d, 100 * float(np.mean(xs)) - (MK[j + o] - MK[j])))
                continue
            pk = pick_members(Pd, gid, j)
            if pk is None: continue
            xc = cool_idx(A, j); code_of = {v: k for k, v in Pd.ix.items()}
            if e['kind'] in ('pre', 'rise', 'conc'): conv[e['kind']][0] += 1; conv[e['kind']][1] += e['later2']
            tag = {'on': '강세로 올라선 순간', 'open': '개장 직후 이미 강세(09:05~09:25)', 'pre': '강세 문턱 아래 단계(점수 70↑)', 'rise': '점수가 빠르게 오르는 중(15분 +15)', 'conc': '거래대금이 먼저 몰림(값은 아직)'}[e['kind']]
            for pn, pl in (('대장주', 'lead'), ('5종목 평균', 'all')):
                ks = pk[pl]

                def avg(fn):
                    xs = [fn(k) for k in ks]; xs = [x for x in xs if x is not None]
                    return (float(np.mean(xs)) if len(xs) >= (1 if pl == 'lead' else 3) else None)
                t0 = avg(lambda k: (trade(Pd, k, j + 1, xc) or {}).get('net'))
                if t0 is not None: add(f'{tag} · 바로 들어감 · 식으면 나옴 | {pn}', d, t0)
                if e['kind'] != 'on':
                    x60 = avg(lambda k: (trade(Pd, k, j + 1, min(j + 12, I1515)) or {}).get('net'))
                    if x60 is not None: add(f'{tag} · 바로 들어감 · 60분 보유 | {pn}', d, x60)
                    x15 = avg(lambda k: (trade(Pd, k, j + 1, I1515) or {}).get('net'))
                    if x15 is not None: add(f'{tag} · 바로 들어감 · 15:15 까지 | {pn}', d, x15)
                    continue
                # ---- 아래는 '강세로 올라선 순간'(on) 사건만
                for off in (-3, -2, -1, 0, 1):
                    x = avg(lambda k: (trade(Pd, k, j + 1 + off, xc) or {}).get('net'))
                    if x is not None: add(f'들어가는 시각 {5 * off + 1:+d}분 · 식으면 나옴 | {pn}', d, x)
                    g = avg(lambda k: (trade(Pd, k, j + 1 + off, xc) or {}).get('mid'))
                    if g is not None: add(f'들어가는 시각 {5 * off + 1:+d}분 · 비용 전 | {pn}', d, g)
                # 비용 줄이는 길
                if t0 is not None: add(f'세금이 없다면(가정: ETF 처럼 매도세 0) | {pn}', d, t0 + TAX)
                lm = []
                for k in ks:
                    fills[0] += 1; r = trade(Pd, k, j + 1, xc, limit=float(Pd.SC[k, j]))
                    if r: fills[1] += 1; lm.append(r['net'])
                if lm: add(f'지정가 매수(판정 때 값에 걸어 5분 안 체결될 때만) · 식으면 나옴 | {pn}', d, float(np.mean(lm)))
                if e['score'] >= 90 and t0 is not None: add(f'점수 90 이상일 때만 | {pn}', d, t0)
                if e['rank'] <= 3 and t0 is not None: add(f'그 시각 점수 1~3위 테마만 | {pn}', d, t0)
                for nm, kw in (('수익 +1% 매도 추가', dict(tp=1.0)), ('손절 −2% 추가', dict(sl=2.0)), ('수익 +2% 매도 · 손절 −1%', dict(tp=2.0, sl=1.0))):
                    x = avg(lambda k: (trade(Pd, k, j + 1, xc, **kw) or {}).get('net'))
                    if x is not None: add(f'{nm} | {pn}', d, x)
                # 더 길게
                for nm, xo in (('60분 보유', min(j + 12, I1515)), ('15:15 까지', I1515)):
                    x = avg(lambda k: (trade(Pd, k, j + 1, xo) or {}).get('net'))
                    if x is not None: add(f'{nm} | {pn}', d, x)
                ins = {k: px_open(Pd, k, j + 1) for k in ks}; k0 = kpx(d, j)

                def hold(fn_out, kout):
                    xs = []
                    for k in ks:
                        if ins[k] is None: continue
                        po = fn_out(k)
                        if po is None or not po == po or po <= 0: continue
                        if abs(po / ins[k][1] - 1) > 0.6: continue
                        xs.append(net_px(ins[k][1], float(po)))
                    if len(xs) < (1 if pl == 'lead' else 3): return None, None
                    x = float(np.mean(xs)); return x, (None if (k0 is None or kout is None) else x - ((kout / k0 - 1) * 100) - 0.02)
                outs = [('종가까지', lambda k: Pd.SC[k, I1530], kclose(d), 0)]
                if nxt and nxt in D:
                    for h, nm in ((1, '다음 날 종가까지'), (3, '3거래일 뒤 종가까지'), (5, '5거래일 뒤 종가까지')):
                        if di + h < len(days): outs.append((nm, (lambda k, h=h: cl(code_of[k], h)), kclose(days[di + h]), h))
                for nm, fo_, ko, h in outs:
                    x, xh = hold(fo_, ko)
                    if x is not None: add(f'{nm} | {pn}', d, x)
                    if xh is not None: add(f'{nm} + 시장 빼기(선물 매도) | {pn}', d, xh)
                    lb = lead_fwd(d, h)                                              # 견줄 값을 KODEX 200 대신 같은 종목 무리(주도 종목 평균)로: 들어간 눈금 → 그날 종가 → h거래일 뒤 종가
                    if x is not None and lb is not None and MK[I1530] == MK[I1530] and MK[j] == MK[j]:
                        add(f'{nm} + 시장 빼기(주도 종목 평균 대비) | {pn}', d, x - (MK[I1530] - MK[j]) - lb - 0.02)
                # 식으면 나옴 + 시장 빼기
                if t0 is not None and k0 is not None:
                    k1 = kpx(d, xc)
                    if k1: add(f'식으면 나옴 + 시장 빼기(선물 매도) | {pn}', d, t0 - (k1 / k0 - 1) * 100 - 0.02)
                # 손익 가르기(대장주 · 앞선 시험과 같은 시각 = 눈금 + 6분)
                if pl == 'lead':
                    k = ks[0]; r = trade(Pd, k, j + 2, xc)
                    if r and MK[j + 1] == MK[j + 1] and MK[xc] == MK[xc] and A['ret'][j + 1] == A['ret'][j + 1]:
                        mk = MK[xc] - MK[j + 1]; th = A['ret'][xc] - A['ret'][j + 1]
                        dec['mid'].append((d, r['mid'])); dec['mkt'].append((d, mk)); dec['rel'].append((d, th - mk)); dec['stock'].append((d, r['mid'] - th))
                        dec['slip'].append((d, -r['slip'])); dec['fee'].append((d, -COST)); dec['net'].append((d, r['net'])); dec['hold_min'].append((d, 5 * (xc - j - 1)))
                        if A['ret'][max(1, j - 12)] == A['ret'][max(1, j - 12)]: dec['run60'].append((d, A['ret'][j] - A['ret'][max(1, j - 12)]))
                        if A['ret'][1] == A['ret'][1]: dec['run_open'].append((d, A['ret'][j] - A['ret'][1]))
                        dec['lead_rise'].append((d, (Pd.SC[k, j] / Pd.dopen[k] - 1) * 100))
            # 사건 앞뒤 값 흐름(비용 전, 판정 눈금의 값 = 0)
            if e['kind'] == 'on':
                for o in OFFS:
                    x = j + o
                    if not (1 <= x < NG): continue
                    if A['ret'][x] == A['ret'][x]: study['theme'][o].append(A['ret'][x] - A['ret'][j])
                    if MK[x] == MK[x] and MK[j] == MK[j]: study['mkt'][o].append(MK[x] - MK[j])
                    for pl in ('lead', 'all'):
                        xs = [Pd.SC[k, x] / Pd.SC[k, j] - 1 for k in pk[pl] if Pd.SC[k, x] == Pd.SC[k, x]]
                        if xs: study[pl][o].append(100 * float(np.mean(xs)))
        # 전날 15:15 에 강세였던 테마 → 오늘
        if prevF is not None and di >= 1 and days[di - 1] == prevd:
            for gid, A0 in prevF.items():
                if A0['state'][I1515] != 2: continue
                pk0 = pick_members(prevP, gid, I1515)
                if pk0 is None: continue
                code0 = {v: k for k, v in prevP.ix.items()}
                for pn, pl in (('대장주', 'lead'), ('5종목 평균', 'all')):
                    a_, b_, c_ = [], [], []
                    for k in pk0[pl]:
                        cd = code0[k]; k2 = Pd.ix.get(cd)
                        if k2 is None: continue
                        e1 = px_open(prevP, k, I1515 + 1); o2 = px_open(Pd, k2, 0, 3)
                        if e1 is None or o2 is None or abs(o2[1] / e1[1] - 1) > 0.35: continue
                        a_.append(net_px(e1[1], o2[1]))                                  # 전날 15:16 매수 → 오늘 시가 매도
                        c2 = Pd.SC[k2, I1530]
                        if c2 == c2: b_.append(net_px(e1[1], float(c2)))                 # → 오늘 종가
                        r = trade(Pd, k2, 0, 12)
                        if r: c_.append(r['net'])                                        # 오늘 시가 매수 → 10:00 뒤 매도
                    need = 1 if pl == 'lead' else 3
                    if len(a_) >= need: add(f'전날 마감 때 강세 테마 · 15:16 매수 → 다음 날 시가 | {pn}', d, float(np.mean(a_)))
                    if len(b_) >= need: add(f'전날 마감 때 강세 테마 · 15:16 매수 → 다음 날 종가 | {pn}', d, float(np.mean(b_)))
                    if len(c_) >= need: add(f'전날 마감 때 강세 테마 · 다음 날 시가 매수 → 10:00 | {pn}', d, float(np.mean(c_)))
        prevP, prevF, prevd = Pd, F, d
        if n % 10 == 0: print(d, '사건', {k: v for k, v in counts.items()}, flush=True)
    rows = []
    for name, recs in V.items():
        nm, pn = name.split(' | '); sg = seg(recs); rows.append(dict(name=nm, pick=pn, **sg, ok=passed(sg)))
    st = {k: {str(o): (r3(np.mean(v)) if v else None) for o, v in study[k].items()} for k in study}
    st['n'] = len(study['theme'][0])
    return dict(days=pdays, counts=counts, valid=dict({k: valid[k] for k in ('n', 'same', 's2', 's2same', 'days')}, absdiff=r3(np.mean(valid['absdiff'])) if valid['absdiff'] else None),
                valid_rt=dict({k: valid_rt[k] for k in ('n', 'same', 's2', 's2same', 'days')}, absdiff=r3(np.mean(valid_rt['absdiff'])) if valid_rt['absdiff'] else None),
                study=st, decomp={k: seg(v) for k, v in dec.items()}, variants=rows, conv=conv, limit_fill=fills,
                weak={str(o): summ(v) for o, v in weak_path.items()})


def daily_long(a):
    """긴 기간(일봉, theme-data daily 전체): 마감 때 강세였던 테마의 대장주·5종목을 종가에 사서 1·3·5거래일 뒤 종가에 판다. 판정에 종가 자체를 쓰므로 실제로는 15:20 직전 값으로 판단해야 한다(주의)"""
    M, G = TC.load_map(); L = json.load(open(os.path.join(a.td, 'hist', 'leaders.json'), encoding='utf-8'))['codes']; Ls = set(L)
    Gh = [(gid, layer, name, [c for c in codes if c in Ls]) for gid, layer, name, codes in G]
    D = read_daily(a.td); days = sorted(D); V = {}
    for i in range(21, len(days) - 5):
        d = days[i]; prev = D[days[i - 1]]; snap = {c: (100 * (D[d][c][0] / prev[c][0] - 1), D[d][c][1]) for c in L if c in D[d] and c in prev and prev[c][0] and D[d][c][1] > 0}
        if len(snap) < 50: continue
        tots = [sum(v for c, (cl, v) in D[x].items() if c in Ls) for x in days[i - 20:i]]; base = {}
        for gid, layer, name, codes in Gh:
            sh = [100.0 * sum(D[x].get(c, (0, 0))[1] for c in codes) / t for x, t in zip(days[i - 20:i], tots) if t]
            if sh and sum(sh) > 0: base[gid] = sum(sh) / len(sh)
        mkt, R = TC.compute(snap, Gh, base=base)
        mk = {h: np.mean([D[days[i + h]][c][0] / D[d][c][0] - 1 for c in snap if c in D[days[i + h]]]) * 100 for h in (1, 3, 5)}
        for gid, r in R.items():
            if r['layer'] != 'T' or r['state'] != 2: continue
            ms = [c for c in members(gid) if c in D[d] and c in prev and prev[c][0]]
            if len(ms) < 3: continue
            lead = max(ms, key=lambda c: D[d][c][0] / prev[c][0])
            for pn, cs in (('대장주', [lead]), ('5종목 평균', ms)):
                for h in (1, 3, 5):
                    xs = []
                    for c in cs:
                        seq = [D[days[i + x]].get(c, (None,))[0] for x in range(0, h + 1)]
                        if any(v is None or not v for v in seq) or any(abs(seq[x + 1] / seq[x] - 1) > 0.31 for x in range(h)): continue
                        xs.append(net_px(seq[0], seq[-1]))
                    if len(xs) >= (1 if pn == '대장주' else 3):
                        x = float(np.mean(xs)); V.setdefault((f'마감 때 강세 테마 · 종가 매수 → {h}거래일 뒤 종가', pn), []).append((d, x))
                        V.setdefault((f'마감 때 강세 테마 · 종가 매수 → {h}거래일 뒤 종가 + 시장 빼기(주도 종목 평균 대비)', pn), []).append((d, x - mk[h] - 0.02))
    out = []; alld = sorted({r[0] for v in V.values() for r in v}); mid = alld[len(alld) // 2] if alld else ''
    for (nm, pn), recs in V.items():
        f, b = summ([r for r in recs if r[0] < mid]), summ([r for r in recs if r[0] >= mid])
        out.append(dict(name=nm, pick=pn, all=summ(recs), front=f, back=b, ok=bool(f and b and f['mean'] > 0 and b['mean'] > 0)))
    return dict(span=[alld[0], alld[-1]] if alld else None, mid=mid, rows=out)


# ---------------------------------------------------------------- B. 지수 쪽(1년)
def index_part(a, X):
    from paper import combo_test as CT
    days = [d for d in X.dates if a.start <= d <= a.end]; mid = days[len(days) // 2]
    S = CT.build_signals(X, days); cache = {}

    def cell(d, side, t, veh, pat):
        k = (d, side, t, veh, pat)
        if k not in cache:
            try: cache[k] = CT.run_opt(X, d, side, t, pat) if veh == 'opt' else CT.run_dir(X, d, side, veh, t, pat)
            except Exception: cache[k] = None
        return cache[k]
    hv = lambda recs: dict(all=summ(recs), front=summ([r for r in recs if r[0] < mid]), back=summ([r for r in recs if r[0] >= mid]))
    okh = lambda h: bool(h['front'] and h['back'] and h['front']['n'] >= 15 and h['back']['n'] >= 15 and h['front']['mean'] > 0 and h['back']['mean'] > 0)
    rows = []; base = []
    for t in sorted({s['t'] for s in S}):
        for veh in CT.VEHS:
            for pat in CT.PATS:
                for side in (1, -1):
                    recs = [(d, c['net']) for d in days for c in [cell(d, side, t, veh, pat)] if c]
                    base.append(dict(t=t, veh=veh, pat=pat, side=side, **hv(recs)))

    def run(keys, by, t):
        for veh in CT.VEHS:
            for pat in CT.PATS:
                recs, exc = [], []
                for d in days:
                    s = by.get(d, 0)
                    if not s: continue
                    c = cell(d, s, t, veh, pat)
                    if not c: continue
                    recs.append((d, c['net'])); o = cell(d, -s, t, veh, pat)
                    if o: exc.append((d, c['net'] - (c['net'] + o['net']) / 2))
                if recs:
                    h = hv(recs); rows.append(dict(keys=keys, t=t, veh=veh, pat=pat, **h, excess=summ(exc), ok=okh(h)))
    for s in S: run([s['key']], s['by'], s['t'])
    for i in range(len(S)):
        for j in range(i + 1, len(S)):
            by = {d: S[i]['by'][d] for d in days if S[i]['by'][d] and S[i]['by'][d] == S[j]['by'][d]}
            if len(by) >= 10: run([S[i]['key'], S[j]['key']], by, max(S[i]['t'], S[j]['t']))
    # 맞힌 것(전날 종가 기준 방향) 과 벌 수 있는 구간(판단 시각 뒤 → 15:15)
    mis = []
    for s in S:
        rec = []; tr = []; before = []; after = []; ds = []
        for d in days:
            sd = s['by'].get(d, 0); kd = X.day('K200', d)
            if not sd or kd is None: continue
            i = bisect_left(kd.t, s['t']); j = bisect_left(kd.t, 151500)
            if i >= len(kd.t) or j <= i: continue
            p0 = float(kd.o[i]); p1 = float(kd.o[j]) if j < len(kd.t) else float(kd.c[-1]); pcl = float(kd.c[-1])
            rec.append(int(sd * (pcl - kd.pc) > 0)); tr.append(int(sd * (p1 - p0) > 0)); before.append(sd * (p0 / kd.pc - 1) * 100); after.append(sd * (p1 / p0 - 1) * 100); ds.append(d)
        if len(ds) >= 5:
            mis.append(dict(key=s['key'], board=s['board'], name=s['name'], t=s['t'], n=len(ds), rec_hit=round(100 * np.mean(rec), 1), trade_hit=round(100 * np.mean(tr), 1),
                            before=r3(np.mean(before)), after=r3(np.mean(after)), after_h=hv(list(zip(ds, after)))))
    # 밤사이·장중 나눠 보기(KODEX 200, 비용 전 %) + 그대로 거래했을 때(ETF 비용 = 수수료 0.03% + 호가 2칸, 선물 비용 = 약 0.02% 로 가정)
    parts = {k: [] for k in ('밤사이(15:15 → 다음 날 시가)', '시가 → 09:30', '09:30 → 15:15', '15:15 → 종가')}; on_etf, on_fut, on930_etf = [], [], []
    for d0, d1 in zip(days[:-1], days[1:]):
        k0, k1 = X.day('K200', d0), X.day('K200', d1)
        if k0 is None or k1 is None: continue
        j = bisect_left(k0.t, 151500)
        if j >= len(k0.t): continue
        pin = float(k0.o[j]); i0 = bisect_left(k1.t, 90000); i9 = bisect_left(k1.t, 93000); j1 = bisect_left(k1.t, 151500)
        if i9 >= len(k1.t) or j1 >= len(k1.t): continue
        po, p9, p15, pc = float(k1.o[i0]), float(k1.o[i9]), float(k1.o[j1]), float(k1.c[-1])
        parts['밤사이(15:15 → 다음 날 시가)'].append((d1, (po / pin - 1) * 100)); parts['시가 → 09:30'].append((d1, (p9 / po - 1) * 100))
        parts['09:30 → 15:15'].append((d1, (p15 / p9 - 1) * 100)); parts['15:15 → 종가'].append((d1, (pc / p15 - 1) * 100))
        tk = 5.0 if pin >= 2000 else 1.0
        on_etf.append((d1, ((po - tk) / (pin + tk) - 1) * 100 - 0.03)); on_fut.append((d1, (po / pin - 1) * 100 - 0.02)); on930_etf.append((d1, ((p9 - tk) / (pin + tk) - 1) * 100 - 0.03))
    over = dict(parts={k: hv(v) for k, v in parts.items()}, trade={'밤사이 매수(15:15 매수 → 다음 날 시가 매도) · KODEX 200': hv(on_etf), '밤사이 매수 · 선물(비용 0.02% 가정)': hv(on_fut),
                                                              '15:15 매수 → 다음 날 09:30 매도 · KODEX 200': hv(on930_etf)})
    for v in over['trade'].values(): v['ok'] = okh(v)
    return dict(start=days[0], end=days[-1], mid=mid, n_days=len(days), signals=[{k: s[k] for k in ('key', 'board', 'name', 't', 'how', 'n')} for s in S],
                rows=rows, base=base, mismatch=mis, overnight=over, pats=CT.PATS, vehs=CT.VEHS)


def main():
    ap = argparse.ArgumentParser()
    for k in ('bars', 'pdata', 'deriv', 'td', 'pcb'): ap.add_argument('--' + k, default=None)
    ap.add_argument('--start', default='2025-12-01'); ap.add_argument('--end', default='2026-12-11'); ap.add_argument('--out', default='why_test.json')
    ap.add_argument('--skip', default='')
    a = ap.parse_args(); out = dict(built=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M'), split=SPLIT, cost=dict(fee=FEE, tax=TAX))
    X = None
    if a.bars:
        from paper.core import Data
        X = Data(a.bars, a.pdata, None, a.td, a.deriv)
    if 'theme' not in a.skip and a.pcb: out['theme'] = theme_part(a, X)
    if 'daily' not in a.skip and a.td: out['daily'] = daily_long(a)
    if 'index' not in a.skip and X is not None: out['index'] = index_part(a, X)
    with open(a.out, 'w', encoding='utf-8') as f: json.dump(out, f, ensure_ascii=False)
    if 'theme' in out:
        v = out['theme']['variants']; print('테마 변형', len(v), '· 앞·뒤 절반 모두 수익', sum(1 for r in v if r['ok']))
    if 'index' in out:
        v = out['index']['rows']; print('지수 꼴', len(v), '· 앞·뒤 절반 모두 수익', sum(1 for r in v if r['ok']))
    return 0


if __name__ == '__main__':
    sys.exit(main())

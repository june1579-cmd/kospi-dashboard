#!/usr/bin/env python3
"""연구소 S-1224 덧붙임 7 — 후보 '08:45~10:00 외국인 코스피200 선물 순매수'를 날짜별로 자세히 보기(2026-12-24 사용자 요청 "자세히").

기준은 paper/research/backlog.json S-1224 의 pre '덧붙임 7'(계산 전에 적음). 읽기만 한다(주문·한국투자·KRX·카카오 호출 없음, 장부·설정·웹판을 바꾸지 않음).
  python paper/research/frgn10_1224.py --rbars _rbars --vp _vp --flow _flow --main _main --sam _sam --rules paper/rules.json --last 2026-12-24 --out out
"""
import argparse, glob, gzip, json, math, os, sys
import numpy as np
import pandas as pd

ap = argparse.ArgumentParser()
for a_ in ('rbars', 'vp', 'flow', 'main', 'sam', 'rules', 'last', 'out'): ap.add_argument('--' + a_, required=True)
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True); NEW = A.last; T = 600
hm = lambda m: f'{m // 60:02d}:{m % 60:02d}'


def bars(pat, code=None):
    d = pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in sorted(glob.glob(pat))], ignore_index=True)
    if code: d = d[d.code == code]
    d = d[d.date <= A.last].drop_duplicates(['date', 'code', 'time'], keep='last').copy(); d['m'] = d.time.str[:2].astype(int) * 60 + d.time.str[2:4].astype(int)
    return d[['date', 'm', 'o', 'h', 'l', 'c', 'v']]


fut, stk = bars(f'{A.rbars}/bars/fut/*.csv.gz'), bars(f'{A.vp}/bars/stk/*.csv.gz', '005930')
if NEW not in set(fut.date):                                                   # 오늘 선물 1분봉은 삼성전자 분석창 기록(체결로 만든 분봉, 15:45 단일가 포함)
    j = json.loads(gzip.open(f'{A.sam}/d/{NEW}.json.gz').read())['fut']['kf']['day']['bars']
    fut = pd.concat([fut, pd.DataFrame([dict(date=NEW, m=b[0], o=b[1], h=b[2], l=b[3], c=b[4], v=b[5]) for b in j])], ignore_index=True)
FB = {d: g.sort_values('m').set_index('m') for d, g in fut[(fut.m >= 525) & (fut.m <= 945)].groupby('date')}
SB = {d: g.sort_values('m').set_index('m') for d, g in stk[(stk.m >= 540) & (stk.m <= 930)].groupby('date')}
rd = lambda pat: pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(pat))], ignore_index=True)
e5 = rd(f'{A.main}/data/after_market/nxt_stock_eod/*.csv.gz'); e5 = e5[e5.code == '005930'].drop_duplicates('date', keep='last').set_index('date').base_prc
k5 = rd(f'{A.main}/data/after_market/krx_close/*.csv.gz'); k5 = k5[k5.code == '005930'].drop_duplicates('date', keep='last').set_index('date').close
days = sorted(d for d in FB if d in SB and len(SB[d]) >= 60)


def s_close(d):                                                                # 15:30 봉 → 다음 거래일 넥스트레이드 기준가 → KRX 종가 파일(앞 조사와 같은 순서)
    if 930 in SB[d].index: return float(SB[d].c[930])
    i = days.index(d); nx = days[i + 1] if i + 1 < len(days) else None
    if nx and nx in e5.index and not pd.isna(e5[nx]): return float(e5[nx])
    return float(k5[d]) if d in k5.index else None


def s_src(d):
    i = days.index(d); nx = days[i + 1] if i + 1 < len(days) else None
    return '15:30 단일가' if 930 in SB[d].index else '다음 거래일 기준가' if nx and nx in e5.index and not pd.isna(e5[nx]) else 'KRX 종가 파일'


f_close = lambda d: float(FB[d].c.iloc[-1])
px = lambda B, d, t: (float(B[d].c[B[d].index < t].iloc[-1]) if (B[d].index < t).any() else None)


def secs(ts):
    t = ts.astype(str).str.split(' ').str[-1].str.split(':', expand=True).astype(float); return (t[0] * 3600 + t[1] * 60 + (t[2] if 2 in t else 0)).to_numpy().astype(int)


num = lambda z, c: pd.to_numeric(z[c], errors='coerce').to_numpy(float) if c in z else np.full(len(z), np.nan)


FL = {}
WHO = {'외국인': 'f_frgn_ntby_qty', '기관': 'f_orgn_ntby_qty', '개인': 'f_prsn_ntby_qty', '금융투자': 'f_scrt_ntby_qty'}
for f in sorted(glob.glob(f'{A.flow}/flow/*/????-??-??.csv')):
    d = os.path.basename(f)[:10]
    if d > A.last or d not in FB: continue
    z = pd.read_csv(f); z = z[pd.to_numeric(z.get('f_frgn_shnu_vol'), errors='coerce').fillna(0) > 0]
    if not len(z): continue
    R = dict(s=secs(z.ts), q={w: num(z, c) for w, c in WHO.items() if c in z}, amt=num(z, 'f_frgn_ntby_tr_pbmn'))
    b = f[:-4]
    if os.path.exists(b + '_tick.csv'):
        k = pd.read_csv(b + '_tick.csv'); R['tick'] = (secs(k.ts), np.nan_to_num(num(k, 'buy')) - np.nan_to_num(num(k, 'sell')))
    if os.path.exists(b + '_money.csv'):
        m = pd.read_csv(b + '_money.csv'); R['money'] = (secs(m.ts), {'코스피 현물 외국인(억원)': num(m, 'kospi_외국인'), '코스피 프로그램(억원)': num(m, 'prog_kospi_krx')})
    FL[d] = R


def cum(d, who, t):
    """t 분 앞 마지막 누적 순매수(계약). 2분 넘게 끊겼으면 None, 장 시작(08:45)은 0"""
    if t <= 525: return 0.0
    R = FL.get(d)
    if R is None or who not in R['q']: return None
    ok = (R['s'] < t * 60) & ~np.isnan(R['q'][who]); i = np.flatnonzero(ok)
    return None if not len(i) or R['s'][i[-1]] < t * 60 - 120 else float(R['q'][who][i[-1]])


def net(d, who, a, b): x, y = cum(d, who, a), cum(d, who, b); return None if x is None or y is None else y - x


def exe(d, a, b):
    R = FL.get(d, {}); k = R.get('tick')
    if k is None: return None
    m = (k[0] >= a * 60) & (k[0] < b * 60); return float(k[1][m].sum()) if len(np.unique(k[0][m] // 60)) >= 0.8 * (b - a) else None


def spot(d, col, t):
    k = FL.get(d, {}).get('money')
    if k is None: return None
    i = np.flatnonzero((k[0] < t * 60) & ~np.isnan(k[1][col])); return None if not len(i) or k[0][i[-1]] < t * 60 - 180 else float(k[1][col][i[-1]])


pc = lambda a, b: None if (a is None or b is None) else round((b / a - 1) * 100, 3)
after = lambda B, d, t, cl: pc(px(B, d, t), cl)

# ① 날짜별
ROW = []
for d in sorted(FL):
    fr = net(d, '외국인', 525, T)
    if fr is None: continue
    s0, f0 = px(SB, d, T), px(FB, d, T); sc, fc = s_close(d), f_close(d); sb, fb = SB[d], FB[d]; i = np.flatnonzero(FL[d]['s'] < T * 60)[-1]; pd_ = days[days.index(d) - 1]
    r = dict(date=d, new=int(d == NEW), frgn=fr, frgn_eok=round(FL[d]['amt'][i] / 100, 1) if not np.isnan(FL[d]['amt'][i]) else None, orgn=net(d, '기관', 525, T), prsn=net(d, '개인', 525, T), scrt=net(d, '금융투자', 525, T), exe=exe(d, 525, T),
             spot_f=spot(d, '코스피 현물 외국인(억원)', T), prog=spot(d, '코스피 프로그램(억원)', T), fut_before=pc(float(fb.o.iloc[0]), f0), s_before=pc(float(sb.o.iloc[0]), s0), gap=pc(s_close(pd_), float(sb.o.iloc[0])), s10=s0, s_close=sc, s_close_src=s_src(d), f10=f0, f_close=fc,
             s_after=pc(s0, sc), f_after=pc(f0, fc), s_up=pc(s0, max(float(sb.h[sb.index >= T].max()), sc)), s_dn=pc(s0, min(float(sb.l[sb.index >= T].min()), sc)), f_up=pc(f0, float(fb.h[fb.index >= T].max())), f_dn=pc(f0, float(fb.l[fb.index >= T].min())))
    for t in (630, 660, 720, 780, 840, 900): r[f's_{hm(t)}'] = pc(s0, px(SB, d, t)); r[f'f_{hm(t)}'] = pc(f0, px(FB, d, t))
    ROW.append(r)
DF = pd.DataFrame(ROW); OLD = DF[DF.new == 0]; ALL = DF
same = lambda x, y: int((np.sign(x) == np.sign(y)).sum())


def tab(df, k, y):
    b, s = df[(df[k] > 0) & (df[y] != 0)], df[(df[k] < 0) & (df[y] != 0)]
    return dict(buy_n=len(b), buy_up=int((b[y] > 0).sum()), sell_n=len(s), sell_up=int((s[y] > 0).sum()), hit=int((b[y] > 0).sum() + (s[y] < 0).sum()), n=len(b) + len(s), buy_avg=(round(float(b[y].mean()), 3) if len(b) else None), sell_avg=(round(float(s[y].mean()), 3) if len(s) else None), buy_med=(round(float(b[y].median()), 3) if len(b) else None), sell_med=(round(float(s[y].median()), 3) if len(s) else None))


def fisher(a, b, c, d):
    n1, n2, k = a + b, c + d, a + c; L = lambda n, r: math.lgamma(n + 1) - math.lgamma(r + 1) - math.lgamma(n - r + 1); lp = lambda x: L(n1, x) + L(n2, k - x) - L(n1 + n2, k)
    return min(1.0, sum(math.exp(lp(x)) for x in range(max(0, k - n2), min(k, n1) + 1) if lp(x) <= lp(a) + 1e-9))


# ② 시각을 옮겨 보기
GR = []
for a in (525, 540, 570):
    for t in range(540, 691, 15):
        if t <= a: continue
        for tg, B, cl in (('삼성전자', SB, s_close), ('코스피200 선물', FB, f_close)):
            q = []
            for d in sorted(FL):
                n = net(d, '외국인', a, t); p0 = px(B, d, t) if not (B is SB and t <= 540) else float(SB[d].o.iloc[0]); r = pc(p0, cl(d))
                if n is None or r is None: continue
                q.append(dict(date=d, k=n, y=r))
            q = pd.DataFrame(q); o = tab(q[q.date != NEW], 'k', 'y'); GR.append(dict(start=hm(a), end=hm(t), target=tg, **o, p=fisher(o['buy_up'], o['buy_n'] - o['buy_up'], o['sell_up'], o['sell_n'] - o['sell_up'])))

# ③ 크기와 그 뒤 등락
rng = np.random.default_rng(7); SZ = {}
rk = lambda x: pd.Series(x).rank().to_numpy()
for nm, y in (('삼성전자', 's_after'), ('코스피200 선물', 'f_after')):
    x_, y_ = rk(OLD.frgn), rk(OLD[y]); c = float(np.corrcoef(x_, y_)[0, 1]); z = np.array([np.corrcoef(x_, rng.permutation(y_))[0, 1] for _ in range(20000)])
    SZ[nm] = dict(rho=round(c, 3), p=round(float((1 + (np.abs(z) >= abs(c) - 1e-12).sum()) / 20001), 4), n=len(OLD))

# ④ 가격을 따라간 것뿐인가
PR = []
for tg, pre, y in (('삼성전자', 'fut_before', 's_after'), ('코스피200 선물', 'fut_before', 'f_after')):
    for pn, pm in (('10:00 까지 선물이 오른 날', OLD[pre] > 0), ('10:00 까지 선물이 내린 날', OLD[pre] < 0)):
        for fn, fm in (('외국인 순매수', OLD.frgn > 0), ('외국인 순매도', OLD.frgn < 0)):
            g = OLD[pm & fm]; PR.append(dict(layer='최근 16일', target=tg, price=pn, frgn=fn, n=len(g), up=int((g[y] > 0).sum()), avg=(round(float(g[y].mean()), 3) if len(g) else None)))
yr = []
for d in days:
    if d == NEW: continue
    f0, s0 = px(FB, d, T), px(SB, d, T); yr.append(dict(date=d, b=pc(float(FB[d].o.iloc[0]), f0), s=pc(s0, s_close(d)), f=pc(f0, f_close(d))))
yr = pd.DataFrame(yr)
for tg, y in (('삼성전자', 's'), ('코스피200 선물', 'f')):
    for pn, pm in (('10:00 까지 선물이 오른 날', yr.b > 0), ('10:00 까지 선물이 내린 날', yr.b < 0), ('모든 날', yr.b.notna())):
        g = yr[pm & yr[y].notna() & (yr[y] != 0)]; PR.append(dict(layer='1년', target=tg, price=pn, frgn='(1년치 기록 없음)', n=len(g), up=int((g[y] > 0).sum()), avg=round(float(g[y].mean()), 3)))

# ⑤ 누가 가장 잘 맞았나 (같은 10:00 기준)
AC = []
for k, nm in (('frgn', '외국인 선물'), ('orgn', '기관 선물'), ('prsn', '개인 선물'), ('scrt', '금융투자 선물'), ('exe', '체결 매수−매도'), ('spot_f', '외국인 코스피 현물'), ('prog', '코스피 프로그램'), ('fut_before', '선물 등락(10:00 까지)'), ('s_before', '삼성전자 등락(10:00 까지)')):
    for tg, y in (('삼성전자', 's_after'), ('코스피200 선물', 'f_after')):
        g = OLD[OLD[k].notna()]; o = tab(g, k, y); AC.append(dict(who=nm, target=tg, **o, p=fisher(o['buy_up'], o['buy_n'] - o['buy_up'], o['sell_up'], o['sell_n'] - o['sell_up']) if o['buy_n'] and o['sell_n'] else None))

# ⑥ 그 뒤 언제 움직였나
PT = []
for tg, p, e in (('삼성전자', 's', 's_after'), ('코스피200 선물', 'f', 'f_after')):
    for nm, g in (('순매수', OLD[OLD.frgn > 0]), ('순매도', OLD[OLD.frgn < 0])):
        r = dict(target=tg, side=nm, n=len(g))
        for t in ('10:30', '11:00', '12:00', '13:00', '14:00', '15:00'): r[t] = round(float(g[f'{p}_{t}'].mean()), 3); r[t + '_up'] = int((g[f'{p}_{t}'] > 0).sum())
        r['마감'] = round(float(g[e].mean()), 3); r['마감_up'] = int((g[e] > 0).sum()); r['가장 오른 폭'] = round(float(g[f'{p}_up'].mean()), 3); r['가장 내린 폭'] = round(float(g[f'{p}_dn'].mean()), 3); PT.append(r)

# ⑦ 참고 손익 — 연구소 비용 그대로(10:01 시가에 불리한 쪽 1칸, 종가에서 불리한 쪽 1칸)
C = json.load(open(A.rules, encoding='utf-8'))['cost']; SIM = []
stick = lambda p: 100 if p < 200000 else 500
for r in ROW:
    d = r['date']; so = SB[d].o[SB[d].index >= T + 1].iloc[0]; fo = FB[d].o[FB[d].index >= T + 1].iloc[0]; e = {}
    if r['frgn'] > 0:
        bp, sp = so + stick(so), r['s_close'] - stick(r['s_close']); e['s_net'] = round(((sp * (1 - (C['stock']['fee_pct'] + C['stock']['sell_tax_pct']) / 100)) / (bp * (1 + C['stock']['fee_pct'] / 100)) - 1) * 100, 3)
    sg = 1 if r['frgn'] > 0 else -1; tk = C['fut']['tick']; bp, sp = fo + sg * tk, r['f_close'] - sg * tk; e['f_net'] = round((sg * (sp / bp - 1) - 2 * C['fut']['fee_pct'] / 100) * 100, 3)
    SIM.append(dict(date=d, new=r['new'], side='순매수' if sg > 0 else '순매도', s_entry=float(so), f_entry=float(fo), **e))
SM = pd.DataFrame(SIM); so_ = SM[SM.new == 0]
agg = lambda x: dict(n=int(x.notna().sum()), win=int((x > 0).sum()), sum_pct=round(float(x.sum()), 2), won=int(round(float(x.sum()) * 10000)), worst=round(float(x.min()), 2), best=round(float(x.max()), 2), sum_wo_best=round(float(x.sum() - x.max()), 2))
SIMS = {'삼성전자(순매수 날만 삼)': agg(so_.s_net), '코스피200 선물(순매수면 매수·순매도면 매도)': agg(so_.f_net), '코스피200 선물(순매수 날만)': agg(so_.f_net[so_.side == '순매수']), '코스피200 선물(순매도 날만)': agg(so_.f_net[so_.side == '순매도']),
        '견주기: 삼성전자 16일 모두 삼': None}
al = []
for r in ROW:
    if r['new']: continue
    so = SB[r['date']].o[SB[r['date']].index >= T + 1].iloc[0]; bp, sp = so + stick(so), r['s_close'] - stick(r['s_close']); al.append(((sp * (1 - (C['stock']['fee_pct'] + C['stock']['sell_tax_pct']) / 100)) / (bp * (1 + C['stock']['fee_pct'] / 100)) - 1) * 100)
SIMS['견주기: 삼성전자 16일 모두 삼'] = agg(pd.Series(al))

# ⑧ 튼튼한지
LOO = {}
for nm, y in (('삼성전자', 's_after'), ('코스피200 선물', 'f_after')):
    ps = []
    for i in range(len(OLD)): o = tab(OLD.drop(OLD.index[i]), 'frgn', y); ps.append((o['hit'], o['n'], fisher(o['buy_up'], o['buy_n'] - o['buy_up'], o['sell_up'], o['sell_n'] - o['sell_up'])))
    a, b = tab(OLD.iloc[:8], 'frgn', y), tab(OLD.iloc[8:], 'frgn', y); w = tab(OLD, 'frgn', y)
    LOO[nm] = dict(all=w, p=fisher(w['buy_up'], w['buy_n'] - w['buy_up'], w['sell_up'], w['sell_n'] - w['sell_up']), p_worst_leave_one=max(p for *_, p in ps), first8=a, last8=b)

# ⑩ 보는 시각을 1분씩 옮겨 보기(16일만)
MV = []
for t in range(585, 616):
    for tg, B, cl in (('삼성전자', SB, s_close), ('코스피200 선물', FB, f_close)):
        q = [dict(k=net(d, '외국인', 525, t), k0=net(d, '외국인', 525, T), y=pc(px(B, d, t), cl(d))) for d in OLD.date]; q = pd.DataFrame([x for x in q if x['k'] is not None and x['y'] is not None])
        MV.append(dict(at=hm(t), target=tg, **tab(q, 'k', 'y'), same_sign_as_10=same(q.k, q.k0), days=len(q)))

# ⑪ 10:00 뒤 외국인이 어떻게 했나(같은 시간의 움직임 — 예측 아님)
AF = []
for r in ROW:
    d = r['date']; sg = np.sign(r['frgn']); m = (FL[d]['s'] >= T * 60) & (FL[d]['s'] < 945 * 60) & ~np.isnan(FL[d]['q']['외국인']); q, s_ = FL[d]['q']['외국인'][m], FL[d]['s'][m]; j = np.flatnonzero(np.sign(q) == -sg)
    e = dict(date=d, new=r['new'], f_10=r['frgn']); e.update({hm(t): cum(d, '외국인', t) for t in (660, 720, 780, 840, 900, 930, 945)})
    e['last'] = float(q[-1]) if len(q) else None; e['last_at'] = hm(int(s_[-1] // 60)) if len(q) else ''; e['flip_at'] = hm(int(s_[j[0]] // 60)) if len(j) else ''; e['opp_share'] = round(float((np.sign(q) == -sg).mean()), 3) if len(q) else None
    e['s_after'], e['f_after'] = r['s_after'], r['f_after']; AF.append(e)
AD = pd.DataFrame(AF); ao = AD[AD.new == 0]; HOLD = {}
for nm, g in (('순매수로 시작', ao[ao.f_10 > 0]), ('순매도로 시작', ao[ao.f_10 < 0])):
    sg = np.sign(g.f_10)
    for lb, h in (('마지막 기록도 같은 쪽', g[np.sign(g['last']) == sg]), ('마지막 기록은 반대쪽', g[np.sign(g['last']) == -sg])):
        HOLD[f'{nm} · {lb}'] = dict(n=len(h), s_up=int((h.s_after > 0).sum()), f_up=int((h.f_after > 0).sum()), s_avg=(round(float(h.s_after.mean()), 3) if len(h) else None), days=list(h.date))

# ⑫ 거의 0 인 날 빼기 · ⑬ 1년 평소 비율로 본 우연 확률
big = OLD[OLD.frgn.abs() >= 130]; SMALL = dict(dropped={r.date: r.frgn for r in OLD[OLD.frgn.abs() < 130].itertuples()}, 삼성전자=tab(big, 'frgn', 's_after'), 선물=tab(big, 'frgn', 'f_after'))
for k_ in ('삼성전자', '선물'): o = SMALL[k_]; o['p'] = fisher(o['buy_up'], o['buy_n'] - o['buy_up'], o['sell_up'], o['sell_n'] - o['sell_up'])
cdf = lambda n, ks, p: sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in ks); BASE = {}
for nm, y, yc in (('삼성전자', 's_after', 's'), ('코스피200 선물', 'f_after', 'f')):
    v = yr[yc][yr[yc].notna() & (yr[yc] != 0)]; p = float((v > 0).mean()); o = tab(OLD, 'frgn', y)
    BASE[nm] = dict(year_up=int((v > 0).sum()), year_n=len(v), rate=round(p, 3), p_buy_side=round(cdf(o['buy_n'], range(o['buy_up'], o['buy_n'] + 1), p), 4), p_sell_side=round(cdf(o['sell_n'], range(0, o['sell_up'] + 1), p), 4))

# ⑨ 앞으로의 기준
bn = lambda n, k, p: sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))
TEST = dict(days=20, need=15, chance=round(bn(20, 15, .5), 4), pass_if={f'{int(p * 100)}%': round(bn(20, 15, p), 3) for p in (.55, .6, .65, .7, .75, .8, .85)})
sv = lambda x, n: pd.DataFrame(x).to_csv(f'{A.out}/{n}.csv', index=False, encoding='utf-8')
sv(ROW, 'f10_days'); sv(GR, 'f10_grid'); sv(PR, 'f10_price'); sv(AC, 'f10_who'); sv(PT, 'f10_path'); sv(SIM, 'f10_sim'); sv(MV, 'f10_minute'); sv(AF, 'f10_after')
miss = [d for d in sorted(FL) if d not in set(DF.date)]
OUT = dict(id='S-1224/7', made=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M KST'), days=list(OLD.date), new=NEW, no_10=miss, size=SZ, sim=SIMS, robust=LOO, small=SMALL, base=BASE, hold=HOLD, test=TEST, today=[r for r in ROW if r['new']], today_sim=[r for r in SIM if r['new']], year_days=len(yr), versions=dict(python=sys.version.split()[0], pandas=pd.__version__, numpy=np.__version__))
json.dump(OUT, open(f'{A.out}/f10_summary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float); print(json.dumps(OUT, ensure_ascii=False, indent=1, default=float))

#!/usr/bin/env python3
"""연구소 S-1224 덧붙임 8 — 외국인 코스피200 선물 누적 순매수 부호를 '보는 시각'을 1분씩 옮겨(08:46~15:30) 당일 마감·다음 거래일·나오는 시각별로
가장 잘 맞은 시각을 찾고, 날짜별 분봉 그래프에 쓸 거래 시점을 만든다(2026-12-26 사용자 요청).

기준은 paper/research/backlog.json S-1224 의 pre '덧붙임 8'(계산 전에 적음). 읽기만 한다(주문·한국투자·KRX·카카오 호출 없음, 장부·설정·웹판을 바꾸지 않음).
  python paper/research/frgnmin_1224.py --rbars _rbars --vp _vp --flow _flow --main _main --rules _main/paper/rules.json --last 2026-12-24 --out out
"""
import argparse, glob, json, math, os, sys
import numpy as np
import pandas as pd

ap = argparse.ArgumentParser()
for a_ in ('rbars', 'vp', 'flow', 'main', 'rules', 'last', 'out'): ap.add_argument('--' + a_, required=True)
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True); NEW = A.last
hm = lambda m: f'{int(m) // 60:02d}:{int(m) % 60:02d}'
M0, M1 = 525, 946                                                              # 분 축 525(08:45)~946. 946 = 선물 마감(15:45 단일가) 뒤, 931 = 삼성전자 종가 뒤
AX = np.arange(M0, M1 + 1); NM = len(AX); ix = lambda m: m - M0
TS = np.arange(526, 931)                                                       # 보는 시각 08:46~15:30
MINN, HOLD = 14, 10


def bars(pat, code=None):
    d = pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in sorted(glob.glob(pat))], ignore_index=True)
    if code: d = d[d.code == code]
    d = d[d.date <= A.last].drop_duplicates(['date', 'code', 'time'], keep='last').copy(); d['m'] = d.time.str[:2].astype(int) * 60 + d.time.str[2:4].astype(int)
    return d[['date', 'm', 'o', 'h', 'l', 'c', 'v']]


fut, stk = bars(f'{A.rbars}/bars/fut/*.csv.gz'), bars(f'{A.vp}/bars/stk/*.csv.gz', '005930')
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
    return float(k5[d]) if d in k5.index else np.nan


def secs(ts):
    t = ts.astype(str).str.split(' ').str[-1].str.split(':', expand=True).astype(float); return (t[0] * 3600 + t[1] * 60 + (t[2] if 2 in t else 0)).to_numpy().astype(int)


WHO = {'외국인': 'f_frgn_ntby_qty', '기관': 'f_orgn_ntby_qty', '개인': 'f_prsn_ntby_qty'}
FL = {}
for f in sorted(glob.glob(f'{A.flow}/flow/*/????-??-??.csv')):
    d = os.path.basename(f)[:10]
    if d > A.last or d not in days: continue
    z = pd.read_csv(f); z = z[pd.to_numeric(z.get('f_frgn_shnu_vol'), errors='coerce').fillna(0) > 0]
    if len(z): FL[d] = dict(s=secs(z.ts), q={w: pd.to_numeric(z[c], errors='coerce').to_numpy(float) for w, c in WHO.items()})
DS = sorted(FL); ND = len(DS); TR = np.array([d != NEW for d in DS])            # TR = 찾는 데 쓰는 날(마지막 날은 빼 둠)


def cumrow(d, who):
    """분 축마다 그 분 앞 마지막 누적 순매수(계약). 2분 넘게 끊겼으면 NaN"""
    R = FL[d]; ok = ~np.isnan(R['q'][who]); s, q = R['s'][ok], R['q'][who][ok]; out = np.full(NM, np.nan)
    if not len(s): return out
    i = np.searchsorted(s, AX * 60, 'left') - 1; g = (i >= 0) & (s[np.clip(i, 0, None)] >= AX * 60 - 120); out[g] = q[i[g]]; return out


Q = {w: np.array([cumrow(d, w) for d in DS]) for w in WHO}                      # 날 × 분


def dense(B, d, last_m, close):
    """px[m] = m 분 앞 마지막 체결 값(등락을 재는 값), fill[m] = m 분부터 처음 나오는 1분봉 시가(들어가고 나오는 값). 마감 뒤 칸은 종가"""
    b = B[d]; b = b[b.index <= last_m]; c = b.c.reindex(AX).ffill().to_numpy(float); o = b.o.reindex(AX).bfill().to_numpy(float)
    px = np.full(NM, np.nan); px[1:] = c[:-1]; fill = o.copy(); px[ix(last_m) + 1:] = close; fill[ix(last_m) + 1:] = close
    return px, fill


FP, FF, SP, SF = (np.full((ND, NM), np.nan) for _ in range(4)); FC, SC, FO, SO = (np.full(ND, np.nan) for _ in range(4))
for i, d in enumerate(DS):
    FC[i], SC[i], FO[i], SO[i] = float(FB[d].c.iloc[-1]), s_close(d), float(FB[d].o.iloc[0]), float(SB[d].o.iloc[0])
    FP[i], FF[i] = dense(FB, d, 934, FC[i]); FF[i, ix(935):] = FC[i]             # 15:35~15:44 는 단일가 접수라 그때 나오면 15:45 값
    SP[i], SF[i] = dense(SB, d, 919, SC[i]); SP[i, :ix(541)] = SO[i]; SF[i, :ix(540)] = SO[i]   # 09:00 앞에 본 신호는 09:00 시가에서 잼
CL = {'선물': ix(946), '삼성전자': ix(931)}; TMAX = {'선물': 930, '삼성전자': 919}; PX = {'선물': FP, '삼성전자': SP}; FILL = {'선물': FF, '삼성전자': SF}
C = json.load(open(A.rules, encoding='utf-8'))['cost']; stick = lambda p: 100 if p < 200000 else 500 if p < 500000 else 1000


def sig(who, sgn=1):
    s = np.sign(Q[who][:, ix(TS[0]):ix(TS[-1]) + 1]) * sgn; s[s == 0] = np.nan; return s


SG = sig('외국인')


def stats(S, Y, tr=TR):
    """S 날×시각 부호, Y 날×시각(또는 날) 등락 % → 시각마다 견준 날·맞은 날·평균"""
    if Y.ndim == 1: Y = np.repeat(Y[:, None], S.shape[1], 1)
    ok = ~np.isnan(S) & ~np.isnan(Y) & (Y != 0) & tr[:, None]; hit = ok & (np.sign(Y) == S); n = ok.sum(0)
    with np.errstate(invalid='ignore', divide='ignore'):
        mean = np.where(n > 0, np.nansum(np.where(ok, S * Y, 0), 0) / np.maximum(n, 1), np.nan)
    return n, hit.sum(0), mean, ok, hit


def pool5(n, h):
    """앞뒤 2분을 묶은 5분의 맞은 날 합 ÷ 견준 날 합(가운데 분이 14일 이상이고 5분이 모두 있을 때만)"""
    k = np.ones(5); N, H = np.convolve(n, k, 'same'), np.convolve(h, k, 'same'); r = np.where(N > 0, H / np.maximum(N, 1), np.nan)
    good = (n >= MINN) & (np.convolve((n >= MINN).astype(float), k, 'same') == 5); r[~good] = np.nan; return r


def pick(n, h, mean):
    r = pool5(n, h)
    if np.all(np.isnan(r)): return None, r
    m5 = np.convolve(np.nan_to_num(mean), np.ones(5), 'same'); best = np.nanmax(r); c = np.flatnonzero(np.isclose(r, best)); j = c[np.argmax(m5[c])]; return int(j), r


rng = np.random.default_rng(1224)


def perm_p(S, Y, obs, n_perm=1000):
    """날짜 짝을 섞어 같은 방법으로 찾았을 때 가장 높은 5분 묶음 비율이 obs 이상인 비율"""
    tr = np.flatnonzero(TR); Y2 = Y if Y.ndim == 2 else np.repeat(Y[:, None], S.shape[1], 1); k = 0
    for _ in range(n_perm):
        Yp = Y2.copy(); Yp[tr] = Y2[rng.permutation(tr)]; n, h, _, _, _ = stats(S, Yp); r = pool5(n, h)
        if not np.all(np.isnan(r)) and np.nanmax(r) >= obs - 1e-12: k += 1
    return (1 + k) / (1 + n_perm)


pct = lambda a, b: (b / a - 1) * 100
ti = ix(TS[0]); NT = len(TS); half = np.zeros(ND, bool); trd = np.flatnonzero(TR); half[trd[:len(trd) // 2]] = True
ROWS, PICK, YS = [], {}, {}
nxt = lambda v: np.append(v[1:], np.nan)
for tg in ('선물', '삼성전자'):
    P = PX[tg][:, ti:ti + NT]; cl, op = (FC, FO) if tg == '선물' else (SC, SO); valid_t = TS <= TMAX[tg]
    same = pct(P, cl[:, None]); same[:, ~valid_t] = np.nan
    HZ = {'당일 그 시각→마감': same, '다음 거래일 종가→종가': pct(cl, nxt(cl)), '다음 거래일 종가→시가(갭)': pct(cl, nxt(op)), '다음 거래일 시가→종가': pct(nxt(op), nxt(cl))}
    for hz, Y in HZ.items():
        YS[tg, hz] = Y; n, h, mean, ok, hit = stats(SG, Y); r = pool5(n, h); j, _ = pick(n, h, mean)
        n1, h1, _, _, _ = stats(SG, Y, TR & half); n2, h2, _, _, _ = stats(SG, Y, TR & ~half)
        Y2 = Y if Y.ndim == 2 else np.repeat(Y[:, None], NT, 1); bn = (ok & (SG > 0)).sum(0); bu = (ok & (SG > 0) & (Y2 > 0)).sum(0); sn = (ok & (SG < 0)).sum(0); su = (ok & (SG < 0) & (Y2 > 0)).sum(0)
        ex = {}
        if hz.startswith('당일'):
            for w, sg_ in (('기관(반대로)', -1), ('개인', 1)): nn_, hh_, _, _, _ = stats(sig(w.split('(')[0], sg_), Y); ex[w + ' 견준 날'] = nn_; ex[w + ' 맞은 날'] = hh_
        for q in range(NT):
            if n[q] == 0: continue
            ROWS.append(dict(target=tg, horizon=hz, t=hm(TS[q]), n=int(n[q]), hit=int(h[q]), rate=round(h[q] / n[q], 4), pool5=(None if np.isnan(r[q]) else round(float(r[q]), 4)), mean_signed=round(float(mean[q]), 3),
                             buy_n=int(bn[q]), buy_up=int(bu[q]), sell_n=int(sn[q]), sell_up=int(su[q]), first_half=f'{int(h1[q])}/{int(n1[q])}', second_half=f'{int(h2[q])}/{int(n2[q])}', **{k: int(v[q]) for k, v in ex.items()}))
        if j is not None:
            PICK[f'{tg} · {hz}'] = dict(t=hm(TS[j]), pool5=round(float(r[j]), 4), n=int(n[j]), hit=int(h[j]), mean_signed=round(float(mean[j]), 3), first_half=f'{int(h1[j])}/{int(n1[j])}', second_half=f'{int(h2[j])}/{int(n2[j])}',
                                        p_scan=round(perm_p(SG, Y, r[j]), 4), at_1000=(lambda q: dict(n=int(n[q]), hit=int(h[q]), pool5=(None if np.isnan(r[q]) else round(float(r[q]), 4))))(int(600 - TS[0])),
                                        top=[dict(t=hm(TS[q]), pool5=round(float(r[q]), 4), hit=int(h[q]), n=int(n[q])) for q in np.argsort(-np.nan_to_num(r, nan=-1))[:12]])
pd.DataFrame(ROWS).to_csv(f'{A.out}/fm_minute.csv', index=False)

# (다) 나오는 시각 u 를 1분씩: 보는 시각 t × 나오는 시각 u
GR, GP = [], {}


def box(a):                                                                    # 5×5 분 묶음 합
    c = np.pad(a, 2).cumsum(0).cumsum(1); c = np.pad(c, ((1, 0), (1, 0))); return c[5:, 5:] - c[:-5, 5:] - c[5:, :-5] + c[:-5, :-5]


def grid(tg, S, order=None):
    P = PX[tg]; us = np.arange(ix(TS[0] + HOLD), CL[tg] + 1); S0 = np.nan_to_num(S) * TR[:, None]
    if order is not None: P = P.copy(); P[trd] = P[order]
    R = np.sign(P[:, None, us] - P[:, ti:ti + NT][:, :, None]); R[np.isnan(R)] = 0
    R *= ((us[None, :] >= (TS[:, None] - M0) + HOLD) & (TS[:, None] <= TMAX[tg]))[None]
    if tg == '선물': R[:, :, (us >= ix(935)) & (us < ix(946))] = 0               # 15:35~15:44 는 따로 나올 수 없음(15:45 와 같음)
    else: R[:, :, (us >= ix(920)) & (us < ix(931))] = 0                          # 삼성전자 15:20~15:29 도 같음
    d_ = np.einsum('dt,dtu->tu', S0, R); n_ = np.einsum('dt,dtu->tu', np.abs(S0), np.abs(R)); h_ = (n_ + d_) / 2
    N, H = box(n_), box(h_); full = box((n_ >= MINN).astype(float)) == 25; r = np.where(full & (n_ >= MINN), H / np.maximum(N, 1), np.nan); return us, n_, h_, r


for tg in ('선물', '삼성전자'):
    us, n_, h_, r = grid(tg, SG); best = np.nanmax(r); a, b = np.unravel_index(np.nanargmax(r), r.shape); k = 0; NP_ = 500
    for _ in range(NP_):
        _, _, _, rp = grid(tg, SG, rng.permutation(trd)); k += (not np.all(np.isnan(rp))) and np.nanmax(rp) >= best - 1e-12
    Pt = PX[tg][:, ti:ti + NT]; ret = pct(Pt[:, a], PX[tg][:, us[b]]); ok = TR & ~np.isnan(SG[:, a]) & ~np.isnan(ret)
    GP[tg] = dict(t=hm(TS[a]), u=('마감' if us[b] == CL[tg] else hm(AX[us[b]])), u_min=int(AX[us[b]]), pool25=round(float(best), 4), n=int(n_[a, b]), hit=int(h_[a, b]), mean_signed=round(float(np.mean(SG[ok, a] * ret[ok])), 3), p_scan=round((1 + k) / (1 + NP_), 4))
    o = np.argsort(-np.nan_to_num(r, nan=-1), None)[:300]
    for q in o:
        x, y = np.unravel_index(q, r.shape)
        if not np.isnan(r[x, y]): GR.append(dict(target=tg, t=hm(TS[x]), u=('마감' if us[y] == CL[tg] else hm(AX[us[y]])), pool25=round(float(r[x, y]), 4), n=int(n_[x, y]), hit=int(h_[x, y])))
    for key, tt in (('찾은 보는 시각', PICK[f'{tg} · 당일 그 시각→마감']['t']), ('10:00', '10:00')):   # 그 시각에 들어가 u 에 나올 때의 줄
        x = int(tt[:2]) * 60 + int(tt[3:]) - TS[0]
        for y in range(len(us)):
            if n_[x, y] >= 1 and ((us[y] - ix(TS[x])) % 5 == 0 or us[y] == CL[tg]):
                GR.append(dict(target=tg, t=tt, u=('마감' if us[y] == CL[tg] else hm(AX[us[y]])), pool25=(None if np.isnan(r[x, y]) else round(float(r[x, y]), 4)), n=int(n_[x, y]), hit=int(h_[x, y]), row=key + '에 들어가 나오는 시각별'))
pd.DataFrame(GR).to_csv(f'{A.out}/fm_exit.csv', index=False)

# 날짜별 거래(참고 손익) — 선물 1계약(값 × 25만원), 삼성전자 100주(순매수 날만 삼)
MULT, SH = 250000, 100; TRD = []


def trade(tg, name, t, u_min):
    q = t - TS[0]
    for i, d in enumerate(DS):
        s = SG[i, q]
        if np.isnan(s): TRD.append(dict(target=tg, rule=name, date=d, new=int(d == NEW), side='기록 없음')); continue
        e_m = min(max(t + 1, 540 if tg == '삼성전자' else 525), 946); ef = FILL[tg][i, ix(e_m)]; xf = FILL[tg][i, ix(u_min)] if u_min else (FC[i] if tg == '선물' else SC[i]); x_lab = hm(u_min) if u_min else ('15:45' if tg == '선물' else '15:30')
        b = B_[tg][d]; em_real = int(b.index[b.index >= e_m][0]) if (b.index >= e_m).any() else None
        r = dict(target=tg, rule=name, date=d, new=int(d == NEW), frgn=float(Q['외국인'][i, ix(t)]), side='순매수' if s > 0 else '순매도', entry_t=hm(em_real if em_real else e_m), exit_t=x_lab, entry_px=float(ef), exit_px=float(xf))
        if tg == '선물':
            tk = C['fut']['tick']; bp, sp = ef + s * tk, xf - s * tk; r.update(action='매수' if s > 0 else '매도', entry_fill=round(bp, 2), exit_fill=round(sp, 2), entry_amt=int(round(bp * MULT)), exit_amt=int(round(sp * MULT)),
                                                                             net_pct=round((s * (sp / bp - 1) - 2 * C['fut']['fee_pct'] / 100) * 100, 3), pnl_won=int(round(s * (sp - bp) * MULT - (bp + sp) * MULT * C['fut']['fee_pct'] / 100)))
        elif s > 0:
            bp, sp = ef + stick(ef), xf - stick(xf); fee, tax = C['stock']['fee_pct'] / 100, C['stock']['sell_tax_pct'] / 100
            r.update(action='매수', entry_fill=bp, exit_fill=sp, entry_amt=int(bp * SH), exit_amt=int(sp * SH), net_pct=round(((sp * (1 - fee - tax)) / (bp * (1 + fee)) - 1) * 100, 3), pnl_won=int(round(sp * SH * (1 - fee - tax) - bp * SH * (1 + fee))))
        else: r.update(action='사지 않음', gross_pct=round(pct(ef, xf), 3))
        TRD.append(r)


B_ = {'선물': FB, '삼성전자': SB}; m_of = lambda s: int(s[:2]) * 60 + int(s[3:])
RULES = {}
for tg in ('선물', '삼성전자'):
    t1 = m_of(PICK[f'{tg} · 당일 그 시각→마감']['t']); g = GP[tg]
    RULES[tg] = {'A 찾은 시각→마감': (t1, None), 'B 찾은 시각→찾은 나오는 시각': (m_of(g['t']), None if g['u'] == '마감' else g['u_min']), 'C 지금 후보 10:00→마감': (600, None)}
    for nm, (t, u) in RULES[tg].items(): trade(tg, nm, t, u)
TD = pd.DataFrame(TRD); TD.to_csv(f'{A.out}/fm_trades.csv', index=False)
SUMT = {}
for (tg, rl), g in TD[TD.side != '기록 없음'].groupby(['target', 'rule']):
    x = g[(g.new == 0) & g.net_pct.notna()].net_pct; nw = g[g.new == 1]
    SUMT[f'{tg} · {rl}'] = dict(n=int(len(x)), win=int((x > 0).sum()), sum_pct=round(float(x.sum()), 2), pnl_won=int(g[(g.new == 0) & g.pnl_won.notna()].pnl_won.sum()), worst=round(float(x.min()), 2), best=round(float(x.max()), 2), sum_wo_best=round(float(x.sum() - x.max()), 2),
                               new_day=(None if not len(nw) else {k: (None if pd.isna(v) else v) for k, v in nw.iloc[0][['side', 'action', 'net_pct', 'pnl_won']].to_dict().items()}))

# 그래프 자료: 날마다 선물·삼성전자 1분봉과 투자자 누적 순매수
CH = []
for i, d in enumerate(DS):
    fb, sb = FB[d], SB[d]; r1 = lambda v: [None if np.isnan(x) else round(float(x), 2) for x in v]
    CH.append(dict(date=d, new=int(d == NEW), fut=[[int(m), o, h, l, c] for m, o, h, l, c in zip(fb.index, fb.o, fb.h, fb.l, fb.c)], sam=[[int(m), o, h, l, c] for m, o, h, l, c in zip(sb.index, sb.o, sb.h, sb.l, sb.c)], sam_close=SC[i],
                   inv={w: [None if np.isnan(x) else int(x) for x in Q[w][i]] for w in WHO}, m0=M0))
json.dump(dict(days=CH, trades=json.loads(TD.to_json(orient='records', force_ascii=False))), open(f'{A.out}/fm_chart.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
OUT = dict(id='S-1224/8', made=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M KST'), days=DS, held_out=NEW, n_train=int(TR.sum()), pick=PICK, grid_pick=GP, rules={k: {a: [hm(t), (hm(u) if u else '마감')] for a, (t, u) in v.items()} for k, v in RULES.items()}, trades=SUMT,
           mult=MULT, shares=SH, min_days=MINN, min_hold=HOLD, versions=dict(python=sys.version.split()[0], pandas=pd.__version__, numpy=np.__version__))
json.dump(OUT, open(f'{A.out}/fm_summary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float); print(json.dumps(OUT, ensure_ascii=False, indent=1, default=float))

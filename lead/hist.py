#!/usr/bin/env python3
"""태양·그림자 — 과거 검증(걷기 전진)과 웹판 자료 만들기. 2026-12-07.

  python lead/hist.py --bars _ld/bars [--fut _rb/bars/fut] [--out docs/lead/data] [--last N]

하는 일(계산 식은 lead/core.py 머리말)
  1) 날마다: 그날 전 20거래일(창)만 보고 코스피 거래대금 상위 300에서 태양(지수보다 먼저)·그림자(지수보다 나중) 종목을 고른다.
  2) 그 명단이 그날(표본 밖)에도 먼저·나중이었는지 잰다 — 종목별, 묶음 선(태양·그림자 평균), 코스피200 선물, KODEX 200.
  3) 지수의 고점·저점(되돌림 0.3%p) 앞뒤 15분에서 태양·지수·그림자가 언제 꺾였는지 잰다(평균 모양과 시간차).
  4) 신호 세 갈래(선행 격차 · 태양 전환 · 그림자 따라잡기)를 미리 정한 꼴 전부로 그날 거래해 보고(다음 분 시가, 호가 1칸 불리, 수수료·세금),
     앞 60% 날짜에서 고른 꼴 하나를 뒤 40% 날짜에서만 시험해 통과/관찰/미달을 매긴다(lead/rules.json — 사용자만 바꿈).
  5) 가장 최근 창으로 '다음 거래일 명단'과 신호 크기 기준을 만들어 실시간 수집(lead/rt.py)이 쓰게 한다.
저장소·자료 가지의 파일만 읽는다(로그인·비밀값·한국투자 호출 없음). 주문은 하지 않는다. 받지 못한 날·값은 비운다(추정으로 채우지 않음).
"""
import argparse, csv, glob, gzip, json, os, sys, time, warnings
from datetime import datetime, timedelta, timezone
import numpy as np
warnings.filterwarnings('ignore', category=RuntimeWarning)      # 자료 없는 종목의 빈 평균(값은 비워 둔다)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'lead'))
import core as C

KST = timezone(timedelta(hours=9))
K, W = C.K, C.W
TH_I = 0.3            # 지수 고점·저점을 정하는 되돌림(%p)
HALF = 15             # 고점·저점 앞뒤로 보는 분
TARGETS = [('etf200', 'KODEX 200 매수', 1), ('lev', 'KODEX 레버리지 매수', 1), ('inv', 'KODEX 인버스 매수', -1), ('futL', '코스피200 선물 매수', 1), ('futS', '코스피200 선물 매도', -1)]
FAM = {'F1': '선행 격차', 'F2': '태양 전환', 'F3': '그림자 따라잡기', 'F4': '선물 따라잡기'}
F4_GRID = C.F3_GRID   # 선물 따라잡기(2026-12-07 사용자 요청으로 더한 별도 갈래): 그림자 따라잡기와 같은 꼴을 지수 대신 코스피200 선물 움직임에 건다. 태양·그림자 정의는 그대로


def r4(v, d=4):
    return None if v is None or not np.isfinite(v) else round(float(v), d)


def clip5(a):
    s = a.std(axis=-1, keepdims=True)
    return np.clip(a, -5 * s, 5 * s)


def load_fut(dirpath, grid):
    """reach-bars 가지 bars/fut/YYYY-MM.csv.gz → {YYYYMMDD: (시가[380], 종가[380])}. 그날 거래량이 가장 많은 월물. 봉이 없는 분은 직전 종가"""
    out = {}
    if not dirpath or not os.path.isdir(dirpath): return out
    pos = {int(t): i for i, t in enumerate(grid[:C.NREG])}
    for fp in sorted(glob.glob(os.path.join(dirpath, '*.csv.gz'))):
        by = {}
        with gzip.open(fp, 'rt', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                try: hm = int(row['time'][:4]); o = float(row['o']); c = float(row['c']); v = float(row.get('v') or 0)
                except Exception: continue
                by.setdefault((row['date'].replace('-', ''), row['code']), []).append((hm, o, c, v))
        best = {}
        for (d, code), rows in by.items():
            vol = sum(x[3] for x in rows)
            if d not in best or vol > best[d][0]: best[d] = (vol, rows)
        for d, (_, rows) in best.items():
            op = np.zeros(C.NREG); px = np.zeros(C.NREG); pre = None
            for hm, o, c, v in sorted(rows):
                if hm < 900: pre = c
                i = pos.get(hm)
                if i is not None: op[i] = o; px[i] = c
            last = pre or 0.0
            for i in range(C.NREG):
                if px[i] > 0: last = px[i]
                else: px[i] = last; op[i] = last
            if (px > 0).sum() >= 300: out[d] = (op, px)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bars', required=True); ap.add_argument('--fut', default=''); ap.add_argument('--out', default=os.path.join(ROOT, 'docs', 'lead', 'data'))
    ap.add_argument('--last', type=int, default=0, help='끝에서 N일만(시험용)'); ap.add_argument('--themes', default=os.path.join(ROOT, 'theme', 'data', 'themes.json'))
    a = ap.parse_args(); t00 = time.time()
    rules = C.load_rules(); cost = rules['cost']; gate = rules['gate']
    try: NAME = {c: v[0] for c, v in json.load(open(a.themes, encoding='utf-8'))['stocks'].items()}
    except Exception: NAME = {}
    files = sorted(glob.glob(os.path.join(a.bars, '*', '*.npz')))
    if a.last: files = files[-a.last:]
    if len(files) < W + 5: print('자료가 모자람 —', len(files), '일'); return 1
    D = [C.load_day(p) for p in files]; nd = len(D); dates = [d['date'] for d in D]
    grid = [int(t) for t in D[0]['t']]
    FUT = load_fut(a.fut, grid)
    allc = sorted({c for d in D for c in d['codes']}); gi = {c: i for i, c in enumerate(allc)}; nc = len(allc)
    NUM = np.zeros((nd, nc, 2 * K + 1)); DR = np.zeros((nd, nc)); DX = np.zeros((nd, nc)); BXY = np.zeros((nd, nc)); BXX = np.zeros((nd, nc)); BYY = np.zeros((nd, nc))
    LD = np.full((nd, nc), np.nan); DV = np.zeros((nd, nc)); PRES = np.zeros((nd, nc), dtype=bool); WT = np.zeros((nd, nc))
    for i, d in enumerate(D):
        px = d['px'][:, :C.NREG].astype(float); d['r'] = C.logret(px); d['x'] = C.logret(d['idx'][:C.NREG].astype(float)); d['row'] = {c: j for j, c in enumerate(d['codes'])}
        g = np.array([gi[c] for c in d['codes']]); d['g'] = g
        rc = clip5(d['r'][:, 1:]); xc = clip5(d['x'][1:]); Xc = C.loo(rc, xc, d['w'])
        num, dr, dx = C.xstats(rc, Xc)
        NUM[i, g] = num; DR[i, g] = dr; DX[i, g] = dx; LD[i, g] = C.lead_score(C.rho_of(num, dr, dx))
        bxy, bxx, byy = C.beta5(rc, Xc); BXY[i, g] = bxy; BXX[i, g] = bxx; BYY[i, g] = byy
        DV[i, g] = d['dval']; PRES[i, g] = d['nbar'] >= 200; WT[i, g] = d['w']
        d['etf'] = {c: j for j, c in enumerate(d['etf_codes'])}
        d['fut'] = FUT.get(d['date'])
    print('날', nd, dates[0], '~', dates[-1], '· 종목(합집합)', nc, '· 선물 분봉이 있는 날', sum(1 for d in D if d['fut'] is not None), '· 읽기', round(time.time() - t00, 1), '초', flush=True)

    def classify(win):
        """창(날 번호들)만 보고 → 태양·그림자 명단과 종목별 값"""
        win = np.array(win); n_ok = PRES[win].sum(axis=0)
        dv = np.where(PRES[win], DV[win], np.nan)
        with np.errstate(invalid='ignore'): adv = np.nanmean(dv, axis=0)
        cand = np.nonzero(n_ok >= C.MIN_DAYS)[0]
        uni = cand[np.argsort(-adv[cand])][:C.NU]
        rho = C.rho_of(NUM[win].sum(axis=0), DR[win].sum(axis=0), DX[win].sum(axis=0))
        ld = LD[win]; n = np.isfinite(ld).sum(axis=0)
        with np.errstate(invalid='ignore', divide='ignore'):
            mu = np.nanmean(ld, axis=0); sd = np.nanstd(ld, axis=0, ddof=1); tt = mu / (sd / np.sqrt(n)); pos = np.nanmean(ld > 0, axis=0)
            beta = np.clip(BXY[win].sum(axis=0) / BXX[win].sum(axis=0), C.BETA_LO, C.BETA_HI)
            c5 = BXY[win].sum(axis=0) / np.sqrt(BXX[win].sum(axis=0) * BYY[win].sum(axis=0))
        beta = np.where(np.isfinite(beta), beta, 1.0); c5 = np.where(np.isfinite(c5), c5, 0.0); tau = C.tau_of(rho); L = C.lead_score(rho); rho0 = rho[:, K]
        sh = C.shares(rho)
        cut = np.sort(c5[uni])[::-1][max(0, int(round(C.SHAPE_TOP * len(uni))) - 1)] if len(uni) else 1.0      # 닮은 정도 상위 절반의 문턱
        ok = np.isfinite(tt[uni]) & (rho0[uni] >= C.RHO0_MIN) & (c5[uni] >= cut)
        u = uni[ok]
        suns = [int(j) for j in u[np.argsort(-tt[u])] if tt[j] >= C.T_MIN_SUN][:C.N_SUN]
        shadows = [int(j) for j in u[np.argsort(tt[u])] if tt[j] <= -C.T_MIN][:C.N_SHADOW]
        wlast = WT[win[-1]]
        tu = tt[u]
        dist = dict(n=int(len(u)), c5_cut=r4(cut, 2), pos=r4(100.0 * float((tu > 0).mean()), 0) if len(u) else None, t2=int((tu >= 2).sum()), tm2=int((tu <= -2).sum()))
        return dict(uni=uni, suns=suns, shadows=shadows, tt=tt, tau=tau, L=L, rho=rho, rho0=rho0, beta=beta, pos=pos, n=n, adv=adv, w=wlast, c5=c5, sh=sh, n_shape=int(ok.sum()), dist=dist)

    def comp_of(d, members, cl):
        """그날 묶음 선의 분 수익률과 '묶음을 뺀 지수'. 그날 자료가 없는 종목은 뺀다"""
        rows = [(d['row'][allc[j]], j) for j in members if allc[j] in d['row']]
        if len(rows) < 3: return None, None, 0
        rr = d['r'][[x[0] for x in rows]]; b = cl['beta'][[x[1] for x in rows]]; wt = np.minimum(np.abs(cl['tt'][[x[1] for x in rows]]), 6.0)
        c = C.composite(rr, b, wt); ww = d['w'][[x[0] for x in rows]].astype(float); sw = min(float(ww.sum()), 0.9)
        xex = (d['x'] - (ww[:, None] * rr).sum(axis=0)) / (1.0 - sw)
        return c, xex, len(rows)

    def fnorms(win, cl):
        """선물 기준 평소 크기: 선물 움직임(s_xf), 그림자별로 선물을 따라가지 못한 폭(s_gf). 선물 분봉이 있는 날만"""
        gx = {m: [] for m in (3, 5, 10)}; gg = {j: {m: [] for m in (3, 5, 10)} for j in cl['shadows']}
        for i in win:
            d = D[i]
            if d['fut'] is None: continue
            fr = C.logret(d['fut'][1])[:len(d['x'])]
            for m in (3, 5, 10): gx[m].append(C.roll(fr, m)[C.T_FIRST:])
            for j in cl['shadows']:
                row = d['row'].get(allc[j])
                if row is None: continue
                rj = d['r'][row]
                for m in (3, 5, 10): gg[j][m].append((cl['beta'][j] * C.roll(fr, m) - C.roll(rj, m))[C.T_FIRST:])
        s_xf = {m: (float(np.concatenate(v).std()) if v else None) for m, v in gx.items()}
        s_gf = {j: {m: (float(np.concatenate(v).std()) if v else None) for m, v in mm.items()} for j, mm in gg.items()}
        return s_xf, s_gf

    def norms(win, cl):
        """그날 전 창에서 잰 평소 크기: 태양−지수 격차(s_m), 지수 움직임(s_x), 그림자별 따라가지 못한 폭(s_gap)"""
        gm = {m: [] for m in (3, 5, 10)}; gx = {m: [] for m in (3, 5, 10)}; gg = {j: {m: [] for m in (3, 5, 10)} for j in cl['shadows']}
        for i in win:
            d = D[i]; c, _, _ = comp_of(d, cl['suns'], cl)
            for m in (3, 5, 10):
                gx[m].append(C.roll(d['x'], m)[C.T_FIRST:])
                if c is not None: gm[m].append(C.roll(c - d['x'], m)[C.T_FIRST:])
            for j in cl['shadows']:
                row = d['row'].get(allc[j])
                if row is None: continue
                rj = d['r'][row]; xj = (d['x'] - d['w'][row] * rj) / (1.0 - min(float(d['w'][row]), 0.9))
                for m in (3, 5, 10): gg[j][m].append((cl['beta'][j] * C.roll(xj, m) - C.roll(rj, m))[C.T_FIRST:])
        s_m = {m: (float(np.concatenate(v).std()) if v else None) for m, v in gm.items()}
        s_x = {m: float(np.concatenate(v).std()) for m, v in gx.items()}
        s_g = {j: {m: (float(np.concatenate(v).std()) if v else None) for m, v in mm.items()} for j, mm in gg.items()}
        return s_m, s_x, s_g

    BASE = {}
    def base_of(d, key, h):
        """그날 대상별 '무조건 진입' 평균(견줌용, 한 번 계산해 둔다)"""
        k = (d['date'], key, h)
        if k not in BASE:
            e = d['etf']; ce = cost['etf']; cf = cost['fut']; v = None
            if key in ('etf200', 'lev', 'inv'):
                code = {'etf200': C.ETF_LONG, 'lev': C.ETF_LEV, 'inv': C.ETF_INV}[key]
                if code in e: v = C.base_net(d['etf_op'][e[code]], h, 1, 'etf', ce['fee_pct'], ce['sell_tax_pct'], ce['slip_ticks'])
            elif d['fut'] is not None:
                v = C.base_net(d['fut'][0], h, 1 if key == 'futL' else -1, cf['tick'], cf['fee_pct'], cf['sell_tax_pct'], cf['slip_ticks'])
            BASE[k] = v
        return BASE[k]

    def idx_trades(d, sigs, h):
        """지수 방향 신호를 대상별로 거래 → {대상: [(순수익률, 비용 전, 무조건 진입 평균)…]}. 한 번에 하나만 든다(겹치는 신호는 버림)"""
        out = {t[0]: [] for t in TARGETS}; keep = set(C.no_overlap([s[0] for s in sigs], h)); used = set()
        for t, dr, _ in sigs:
            if t not in keep or t in used: continue
            used.add(t)
            e = d['etf']
            if dr > 0:
                for key, code in (('etf200', C.ETF_LONG), ('lev', C.ETF_LEV)):
                    if code in e:
                        v = C.trade_net(d['etf_op'][e[code]], t, h, 1, C.etf_tick, cost['etf']['fee_pct'], cost['etf']['sell_tax_pct'], cost['etf']['slip_ticks'])
                        if v is not None: out[key].append(v + (base_of(d, key, h),))
            elif C.ETF_INV in e:
                v = C.trade_net(d['etf_op'][e[C.ETF_INV]], t, h, 1, C.etf_tick, cost['etf']['fee_pct'], cost['etf']['sell_tax_pct'], cost['etf']['slip_ticks'])
                if v is not None: out['inv'].append(v + (base_of(d, 'inv', h),))
            if d['fut'] is not None:
                v = C.trade_net(d['fut'][0], t, h, dr, None, cost['fut']['fee_pct'], cost['fut']['sell_tax_pct'], cost['fut']['slip_ticks'], tick_abs=cost['fut']['tick'])
                if v is not None: out['futL' if dr > 0 else 'futS'].append(v + (base_of(d, 'futL' if dr > 0 else 'futS', h),))
        return out

    TR = {}                                            # (갈래, 대상, 꼴) → [(날짜, 순수익률)]
    def add(fam, tgt, var, date, vals):
        if vals: TR.setdefault((fam, tgt, var), []).extend((date, float(v[0]), float(v[1]), (None if v[2] is None else float(v[2]))) for v in vals)
    LAD = {k: dict(num=np.zeros(2 * K + 1), dr=0.0, dx=0.0, L=[], days=0) for k in ('fut', 'sun', 'etf', 'shadow')}
    PERS = {'sun': [], 'shadow': []}; NMEM = {'sun': [], 'shadow': []}
    TP = {k: np.zeros(2 * HALF + 1) for k in ('idx', 'sun', 'shadow', 'fut')}; TPN = {k: 0 for k in TP}; DEL = {k: [] for k in ('sun', 'shadow', 'fut')}; n_hi = n_lo = 0
    oos = list(range(W, nd)); sample = None; turnover = []; prev_s = None
    for di in oos:
        d = D[di]; win = list(range(di - W, di)); cl = classify(win); s_m, s_x, s_g = norms(win, cl)
        cS, xS, nS = comp_of(d, cl['suns'], cl); cH, xH, nH = comp_of(d, cl['shadows'], cl)
        NMEM['sun'].append(len(cl['suns'])); NMEM['shadow'].append(len(cl['shadows']))
        if prev_s is not None and cl['suns']: turnover.append(len(set(cl['suns']) & prev_s) / max(1, len(cl['suns'])))
        prev_s = set(cl['suns'])
        # ── 표본 밖: 명단이 그날도 먼저·나중이었나 ──
        for key, mem in (('sun', cl['suns']), ('shadow', cl['shadows'])):
            PERS[key].extend(float(LD[di, j]) for j in mem if np.isfinite(LD[di, j]))
        series = {'sun': (cS, xS), 'shadow': (cH, xH)}
        if d['fut'] is not None: series['fut'] = (C.logret(d['fut'][1]), d['x'])
        if C.ETF_LONG in d['etf']: series['etf'] = (C.logret(d['etf_px'][d['etf'][C.ETF_LONG]][:C.NREG].astype(float)), d['x'])
        for key, (c, xx) in series.items():
            if c is None: continue
            num, dr, dx = C.xstats(clip5(c[None, 1:]), clip5(xx[None, 1:]))
            LAD[key]['num'] += num[0]; LAD[key]['dr'] += dr[0]; LAD[key]['dx'] += dx[0]; LAD[key]['days'] += 1
            LAD[key]['L'].append(float(C.lead_score(C.rho_of(num, dr, dx))[0]))
        # ── 지수의 고점·저점 앞뒤 ──
        pI = 100.0 * np.cumsum(d['x']); paths = {'idx': pI}
        if cS is not None: paths['sun'] = 100.0 * np.cumsum(cS)
        if cH is not None: paths['shadow'] = 100.0 * np.cumsum(cH)
        if d['fut'] is not None: paths['fut'] = 100.0 * np.cumsum(C.logret(d['fut'][1]))
        zz = C.zigzag(pI, TH_I)
        for iext, kind, ic in zz:
            if iext < HALF or iext > C.NREG - 1 - HALF: continue
            n_hi += kind == 1; n_lo += kind == -1
            for key, p in paths.items():
                seg = kind * (p[iext - HALF:iext + HALF + 1] - p[iext]); TP[key] += seg; TPN[key] += 1
                if key != 'idx': DEL[key].append(int(np.argmax(seg)) - HALF)
        # ── 신호: 미리 정한 꼴 전부 ──
        f1 = {}; f2 = {}
        if cS is not None:
            for m, z, h in C.F1_GRID:
                sg = f1.get((m, z))
                if sg is None: sg = f1[(m, z)] = C.f1_signals(cS, d['x'], s_m.get(m), m, z)
                for tgt, vals in idx_trades(d, sg, h).items(): add('F1', tgt, (m, z, h), d['date'], vals)
            for th, h in C.F2_GRID:
                sg = f2.get(th)
                if sg is None: sg = f2[th] = C.f2_signals(cS, d['x'], th)
                for tgt, vals in idx_trades(d, sg, h).items(): add('F2', tgt, (th, h), d['date'], vals)
        f3 = {}; sbase = {}
        for j in cl['shadows']:
            row = d['row'].get(allc[j])
            if row is None: continue
            rj = d['r'][row]; xj = (d['x'] - d['w'][row] * rj) / (1.0 - min(float(d['w'][row]), 0.9)); opj = d['op'][row]
            for m, z, h in C.F3_GRID:
                sg = f3.get((j, m, z))
                if sg is None: sg = f3[(j, m, z)] = C.f3_signals(rj, xj, cl['beta'][j], (s_g.get(j) or {}).get(m), s_x.get(m), m, z)
                for dr_, key in ((1, 'stock'), (-1, 'stockS')):
                    ts = C.no_overlap([s[0] for s in sg if s[1] == dr_], h)
                    if not ts: continue
                    bk = (j, h, dr_)
                    if bk not in sbase: sbase[bk] = C.base_net(opj, h, dr_, 'stock', cost['stock']['fee_pct'], cost['stock']['sell_tax_pct'], cost['stock']['slip_ticks'])
                    vals = [C.trade_net(opj, t, h, dr_, C.krx_tick, cost['stock']['fee_pct'], cost['stock']['sell_tax_pct'], cost['stock']['slip_ticks']) for t in ts]
                    add('F3', key, (m, z, h), d['date'], [v + (sbase[bk],) for v in vals if v is not None])
        if d['fut'] is not None:                     # 선물 따라잡기: 선물이 크게 움직였는데 그림자 종목이 따라가지 못했을 때
            s_xf, s_gf = fnorms(win, cl); fr = C.logret(d['fut'][1])[:len(d['x'])]; f4 = {}; fbase = {}
            for j in cl['shadows']:
                row = d['row'].get(allc[j])
                if row is None: continue
                rj = d['r'][row]; opj = d['op'][row]
                for m, z, h in F4_GRID:
                    sg = f4.get((j, m, z))
                    if sg is None: sg = f4[(j, m, z)] = C.f3_signals(rj, fr, cl['beta'][j], (s_gf.get(j) or {}).get(m), s_xf.get(m), m, z)
                    for dr_, key in ((1, 'stock'), (-1, 'stockS')):
                        ts = C.no_overlap([q[0] for q in sg if q[1] == dr_], h)
                        if not ts: continue
                        bk = (j, h, dr_)
                        if bk not in fbase: fbase[bk] = C.base_net(opj, h, dr_, 'stock', cost['stock']['fee_pct'], cost['stock']['sell_tax_pct'], cost['stock']['slip_ticks'])
                        vals = [C.trade_net(opj, t, h, dr_, C.krx_tick, cost['stock']['fee_pct'], cost['stock']['sell_tax_pct'], cost['stock']['slip_ticks']) for t in ts]
                        add('F4', key, (m, z, h), d['date'], [v + (fbase[bk],) for v in vals if v is not None])
        if di == oos[-1]:
            sample = dict(d=d, cl=cl, cS=cS, cH=cH, zz=zz, s_m=s_m, s_x=s_x, s_g=s_g, f1=f1, f2=f2, f3=f3, paths=paths)
    print('걷기 전진', len(oos), '일 · 꼴', len(TR), '개 ·', round(time.time() - t00, 1), '초', flush=True)

    # ── 앞 60% 에서 고르고 뒤 40% 에서만 시험 ──
    od = [dates[i] for i in oos]; nf = int(round(gate['select_frac'] * len(od))); front = set(od[:nf]); test = set(od[nf:])
    SIG = []; SEL = {}
    tg_list = [('F1', t) for t in TARGETS] + [('F2', t) for t in TARGETS] + [('F3', ('stock', '그림자 종목 매수', 1)), ('F3', ('stockS', '그림자 종목 매도(참고 — 공매도 가정)', -1)),
               ('F4', ('stock', '그림자 종목 매수', 1)), ('F4', ('stockS', '그림자 종목 매도(참고 — 공매도 가정)', -1))]
    for fam, (tgt, tlabel, _) in tg_list:
        vs = sorted(v for (f, t, v) in TR if f == fam and t == tgt)
        if not vs:
            SIG.append(dict(fam=fam, fam_label=FAM[fam], target=tgt, target_label=tlabel, grade='자료 부족', variant=None)); continue
        st = {}
        for v in vs:
            tr = TR[(fam, tgt, v)]; st[v] = (C.summarize([x for x in tr if x[0] in front]), C.summarize([x for x in tr if x[0] in test]))
        elig = [v for v in vs if st[v][0]['n'] >= gate['min_front_trades']] or sorted(vs, key=lambda v: -st[v][0]['n'])[:1]
        best = max(elig, key=lambda v: (st[v][0]['mean'] if st[v][0]['mean'] is not None else -9e9))
        fr, te = st[best]; tr = [x for x in TR[(fam, tgt, best)] if x[0] in test]; by = {}; bx = {}
        for dt, v, _g, b_ in tr:
            by.setdefault(dt, []).append(v)
            if b_ is not None: bx.setdefault(dt, []).append(v - b_)
        p = C.boot_p(by, gate['boot'], gate['seed']); p_ex = C.boot_p(bx, gate['boot'], gate['seed'])    # p_ex = 같은 날 무조건 진입보다 낫지 않을 확률
        g = C.grade(fr, te, p, rules, p_ex)                                                    # 등급은 잠금 규칙(lead/rules.json)대로
        beats = None if te['excess'] is None else bool(te['excess'] > 0)
        daily = {}
        for dt, v, _g, b_ in TR[(fam, tgt, best)]:
            if dt in front or dt in test: daily.setdefault(dt, [0.0, 0]); daily[dt][0] += v; daily[dt][1] += 1
        tm = [st[v][1]['mean'] for v in vs if st[v][1]['mean'] is not None]
        var = dict(zip(('m', 'z', 'h'), best)) if fam != 'F2' else dict(zip(('th', 'h'), best))
        SIG.append(dict(fam=fam, fam_label=FAM[fam], target=tgt, target_label=tlabel, variant=var, front=fr, test=te, p=r4(p), grade=g, p_ex=r4(p_ex), beats=beats,
                        daily=[[dt, round(daily[dt][0], 3), daily[dt][1]] for dt in sorted(daily)],
                        grid=dict(n=len(vs), test_pos=int(sum(1 for x in tm if x > 0)), best=r4(max(tm)) if tm else None, median=r4(float(np.median(tm))) if tm else None, worst=r4(min(tm)) if tm else None)))
        SEL[(fam, tgt)] = best
        print(f"  {FAM[fam]} · {tlabel}: 꼴 {var} · 앞 {fr['n']}건 평균 {fr['mean']} · 뒤 {te['n']}건 {te['days']}일 평균 {te['mean']}(비용 전 {te['gross']}) 이긴 비율 {te['hit']} p {r4(p)} → {g} · 견줌: 무조건 진입 {te['base']} 초과 {te['excess']} p초과 {r4(p_ex)}", flush=True)

    # ── 표본 밖 요약 ──
    lad_label = {'fut': '코스피200 선물', 'sun': '태양 묶음', 'etf': 'KODEX 200', 'shadow': '그림자 묶음'}; ladder = []
    for key in ('fut', 'sun', 'etf', 'shadow'):
        a_ = LAD[key]
        if not a_['days']: ladder.append(dict(id=key, label=lad_label[key], days=0)); continue
        rho = C.rho_of(a_['num'][None, :], np.array([a_['dr']]), np.array([a_['dx']]))[0]; Ls = np.array(a_['L']); Ls = Ls[np.isfinite(Ls)]
        tstat = float(Ls.mean() / (Ls.std(ddof=1) / np.sqrt(len(Ls)))) if len(Ls) > 2 and Ls.std(ddof=1) > 0 else None
        sh = C.shares(rho[None, :])
        ladder.append(dict(id=key, label=lad_label[key], days=a_['days'], L=r4(C.lead_score(rho), 3), t=r4(tstat, 1), pos_days=r4(100.0 * float((Ls > 0).mean()), 0),
                           lead_share=r4(sh[0][0], 1), lead_min=r4(sh[1][0], 1), lag_share=r4(sh[2][0], 1), lag_min=r4(sh[3][0], 1), rho=[r4(v, 3) for v in rho]))
    pers = {}
    for key in ('sun', 'shadow'):
        v = np.array(PERS[key]); sgn = 1 if key == 'sun' else -1
        pers[key] = dict(n=int(len(v)), mean_L=r4(float(v.mean()), 3) if len(v) else None, same_side=r4(100.0 * float((sgn * v > 0).mean()), 1) if len(v) else None,
                         members_avg=r4(float(np.mean(NMEM[key])), 1), members_min=int(min(NMEM[key])), members_max=int(max(NMEM[key])))
    pers['sun_keep'] = r4(100.0 * float(np.mean(turnover)), 0) if turnover else None
    ks = list(range(-HALF, HALF + 1))
    turn = dict(thr=TH_I, n_high=int(n_hi), n_low=int(n_lo), t=ks, paths={k: ([r4(v, 4) for v in TP[k] / TPN[k]] if TPN[k] else None) for k in TP}, delta={})
    for key in DEL:
        v = np.array(DEL[key])
        if len(v): turn['delta'][key] = dict(n=int(len(v)), median=float(np.median(v)), mean=r4(float(v.mean()), 2), early=r4(100.0 * float((v < 0).mean()), 0), same=r4(100.0 * float((v == 0).mean()), 0), late=r4(100.0 * float((v > 0).mean()), 0))

    # ── 다음 거래일 명단(가장 최근 창) ──
    cl = classify(list(range(nd - W, nd))); s_m, s_x, s_g = norms(list(range(nd - W, nd)), cl)
    def rowof(j, kind):
        c = allc[j]
        return dict(code=c, name=NAME.get(c, c), L=r4(cl['L'][j], 3), t=r4(cl['tt'][j], 1), pos=r4(100.0 * cl['pos'][j], 0), rho0=r4(cl['rho0'][j], 2), c5=r4(cl['c5'][j], 2), beta=r4(cl['beta'][j], 2),
                    lead_share=r4(cl['sh'][0][j], 1), lead_min=r4(cl['sh'][1][j], 1), lag_share=r4(cl['sh'][2][j], 1), lag_min=r4(cl['sh'][3][j], 1),
                    w=r4(100.0 * cl['w'][j], 2), adv=r4(cl['adv'][j] / 1e8, 0), days=int(cl['n'][j]), rho=[r4(v, 3) for v in cl['rho'][j]])
    suns = [rowof(j, 'sun') for j in cl['suns']]; shadows = [rowof(j, 'shadow') for j in cl['shadows']]
    big = [rowof(int(j), 'big') for j in np.argsort(-cl['w'])[:5] if np.isfinite(cl['tt'][j])]      # 지수 비중이 가장 큰 종목(참고 — 태양·그림자 여부와 상관없이)
    def selvar(fam, tgt):
        v = SEL.get((fam, tgt))
        return None if v is None else list(v)
    live = dict(asof=dates[-1], window=[dates[nd - W], dates[-1]],
                uni=[[allc[int(j)], r4(cl['w'][int(j)], 5), r4(cl['beta'][int(j)], 3) if np.isfinite(cl['beta'][int(j)]) else None, NAME.get(allc[int(j)], allc[int(j)])] for j in cl['uni']],
                suns=[[allc[j], r4(cl['beta'][j], 3), r4(min(abs(cl['tt'][j]), 6.0), 2), r4(cl['w'][j], 5)] for j in cl['suns']],
                shadows=[[allc[j], r4(cl['beta'][j], 3), r4(min(abs(cl['tt'][j]), 6.0), 2), r4(cl['w'][j], 5), {str(m): r4(v, 6) for m, v in (s_g.get(j) or {}).items()}] for j in cl['shadows']],
                s_m={str(m): r4(v, 6) for m, v in s_m.items()}, s_x={str(m): r4(v, 6) for m, v in s_x.items()},
                sel={'F1': selvar('F1', 'etf200'), 'F2': selvar('F2', 'etf200'), 'F3': selvar('F3', 'stock')},
                grades={f"{s['fam']}:{s['target']}": s['grade'] for s in SIG})

    # ── 보기용 하루(가장 최근 표본 밖 날) ──
    smp = None
    if sample:
        d = sample['d']; P = sample['paths']; sig = []
        v = SEL.get(('F1', 'etf200'))
        if v and sample['cS'] is not None:
            for t in C.no_overlap([s[0] for s in sample['f1'].get((v[0], v[1]), [])], v[2]):
                dr = [s[1] for s in sample['f1'][(v[0], v[1])] if s[0] == t][0]; sig.append(dict(t=int(t), fam='F1', d=int(dr)))
        v = SEL.get(('F2', 'etf200'))
        if v and sample['cS'] is not None:
            for t in C.no_overlap([s[0] for s in sample['f2'].get(v[0], [])], v[1]):
                dr = [s[1] for s in sample['f2'][v[0]] if s[0] == t][0]; sig.append(dict(t=int(t), fam='F2', d=int(dr)))
        smp = dict(date=d['date'], t=grid[:C.NREG], idx=[r4(x, 3) for x in P['idx']], sun=[r4(x, 3) for x in P['sun']] if 'sun' in P else None,
                   shadow=[r4(x, 3) for x in P['shadow']] if 'shadow' in P else None, fut=[r4(x, 3) for x in P['fut']] if 'fut' in P else None,
                   turns=[[int(a_), int(b_), int(c_)] for a_, b_, c_ in sample['zz']], sigs=sorted(sig, key=lambda s: s['t']),
                   suns=[NAME.get(allc[j], allc[j]) for j in sample['cl']['suns']][:8], shadows=[NAME.get(allc[j], allc[j]) for j in sample['cl']['shadows']][:8])

    have = set(dates); miss = []
    try:
        hol = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays') or []
        hol = {(h if isinstance(h, str) else h.get('date', '')).replace('-', '') for h in hol}
        dt = datetime.strptime(dates[0], '%Y%m%d'); end = datetime.strptime(dates[-1], '%Y%m%d')
        while dt <= end:
            s = dt.strftime('%Y%m%d')
            if dt.weekday() < 5 and s not in hol and s not in have: miss.append(s)
            dt += timedelta(days=1)
    except Exception: pass
    out = dict(built=datetime.now(KST).strftime('%Y-%m-%d %H:%M'), asof=dates[-1],
               data=dict(first=dates[0], last=dates[-1], days=nd, oos_days=len(od), oos_first=od[0], front_days=nf, test_days=len(od) - nf, front_last=od[nf - 1], test_first=od[nf] if nf < len(od) else None,
                         missing=miss, fut_days=sum(1 for i in oos if D[i]['fut'] is not None),
                         frozen=C.FROZEN, seen_last=C.SEEN_LAST, test_clean=bool(nf < len(od) and od[nf] > C.SEEN_LAST), history=C.HISTORY,
                         src='PC 분봉 수집기(한국투자 API, 조회만)의 전 종목 KRX 1분봉 → lead-data 가지 · 선물 1분봉 = reach-bars 가지'),
               cfg=dict(W=W, NU=C.NU, K=K, KL=C.KL, n_sun=C.N_SUN, n_shadow=C.N_SHADOW, t_min=C.T_MIN, t_min_sun=C.T_MIN_SUN, rho0_min=C.RHO0_MIN, shape_top=C.SHAPE_TOP, n_shape=cl['n_shape'], dist=cl['dist'], th_idx=TH_I, half=HALF, zx=C.ZX,
                        grid=dict(F1=len(C.F1_GRID), F2=len(C.F2_GRID), F3=len(C.F3_GRID))),
               ladder=ladder, persist=pers, turn=turn, suns=suns, shadows=shadows, big=big, signals=SIG, sample=smp, live=live,
               rules=dict(rule=gate['rule'], grade=gate['grade'], fill=cost['fill'], returns=rules['returns'],
                          cost='주식: 수수료 0.015%×2 + 세금 0.20%(매도) + 호가 1칸씩 · ETF: 수수료 0.015%×2 + 호가 1칸씩(세금 없음) · 선물: 수수료 0.003%×2 + 호가 0.05 씩'))
    os.makedirs(a.out, exist_ok=True); p = os.path.join(a.out, 'lead.json')
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('저장', p, os.path.getsize(p), '바이트 · 태양', len(suns), '· 그림자', len(shadows), '· 걸린 시간', round(time.time() - t00, 1), '초')
    print('사다리', [(x['label'], x.get('L'), x.get('t'), x.get('lead_share'), x.get('lag_share'), x.get('lag_min')) for x in ladder])
    print('후보 분포', cl['dist'], '· 비중 큰 종목', [(x['name'], x['w'], x['t'], x['lead_share'], x['lag_share']) for x in big])
    print('같은 모양 후보', cl['n_shape'], '· 태양', [(x['name'], x['t'], x['lead_share'], x['c5']) for x in suns][:20]); print('그림자', [(x['name'], x['t'], x['lag_share'], x['lag_min'], x['c5']) for x in shadows][:30])
    print('표본 밖 유지', pers); print('고점·저점 시간차', turn['delta'], '· 고점', n_hi, '저점', n_lo)
    return 0


if __name__ == '__main__':
    sys.exit(main())

# 통합 결론 — 8시(NXT 프리마켓) 기준 고점·저점: 검증 → 화면에 쓰는 식 → 실제 기록 (2026-12-16 사용자 "8시 동시호가" → "검증하고 개선 진행")
#   8시 기준(= 프리마켓 기준) 식: NXT 대형주 묶음의 지금 등락으로 9시 시가를 추정(직선) → 시가 × 06:50판의 '시가 기준' 고가·저가 중간값(2009년부터의 긴 이력).
#   견주는 대상(지금 웹판이 08:00~08:50 에 보여 주는 것) = 프리마켓 지금판: 08:10판 모형(reach/intra.py, 실제 쓰는 꼴 그대로)에 지금 묶음 등락을 넣은 값.
#   검증(걷기 전진, 처음 100일 뒤 5일마다): 프리마켓 시각마다(08:00 첫 가격·08:01·…·08:50 직전) 두 방식을 같은 날들에서 견준다. 통과 기준 = 3% 이상 낫고 p<0.05(10일 블록 부트스트랩) — 다른 판과 같은 기준.
#   통과한 시각만 화면이 쓴다(live.use) — 통과를 잃은 시각은 학습 끝 날짜가 다른 두 판에서 내리 통과해야 다시 쓴다(use_rule, 2026-12-24 U-1224-5). 띠(80%) = 그날 전 잔차 ÷ 20일 평균 하루 폭의 10·90% 점. 실제 기록 = 전날까지 맞춘 식으로 그날을 채점해 verdict/data/nxt_anchor_log.csv 에 쌓는다.
#   NXT 1분봉이 2025-11-26 부터라 관찰 등급.
#   python verdict/nxt_anchor.py --deriv _deriv/deriv/data --bars _bars/bars       (GitHub reach-bars, 평일 16:35)
import argparse, csv, glob, json, os, sys, warnings
from datetime import datetime, timedelta, timezone
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); warnings.filterwarnings('ignore')
from reach.model import load, feats
from reach.intra import rd_bars, basket, wavg, parts, LS, specs, table, VARS
from verdict.open_anchor import walk_med, boot_p

OUT = os.path.join(ROOT, 'docs', 'verdict', 'data', 'nxt_anchor.json'); LOG = os.path.join(ROOT, 'verdict', 'data', 'nxt_anchor_log.csv'); RLOG = os.path.join(ROOT, 'docs', 'reach', 'data', 'log')
KST = timezone(timedelta(hours=9)); START, STEP = 100, 5
TIMES = [('0800', '080000', True), ('0801', '080100', False), ('0803', '080300', False), ('0805', '080500', False), ('0810', '081000', False), ('0820', '082000', False),
         ('0830', '083000', False), ('0840', '084000', False), ('0850', '085000', False)]      # (이름, 이 시각 전의 마지막 값, 첫 1분봉의 시가인지)
GX = ['night', 'us_on']                                                                          # 시가 추정에 묶음 등락과 함께 넣는 것(없는 날은 묶음 등락만 쓰는 식)


def pm_table(bars, idx):
    """날짜 × 시각: 묶음 등락(전날 KRX 종가 대비 %) — 08:10판과 같은 계산(reach/intra.py table)"""
    W = basket(); pos = {d: i for i, d in enumerate(idx)}; nxp = rd_bars(bars, 'nxp'); kc = parts('krx_close'); kc = kc[kc.code.isin(W)]; kc['close'] = pd.to_numeric(kc['close'], errors='coerce')
    KC = {d: dict(zip(g.code, g.close)) for d, g in kc.groupby('date')}; R = {}
    for d, g in nxp.groupby('date'):
        if d not in pos or pos[d] == 0: continue
        k_ = KC.get(idx[pos[d] - 1], {}); V = {nm: {} for nm, _, _ in TIMES}
        for c, x in g.groupby('code'):
            if c not in k_ or not k_[c] or k_[c] <= 0: continue
            for nm, t6, first in TIMES:
                if first:
                    f = x[x.time == '080000']
                    if len(f): V[nm][c] = 100 * (f.o.iloc[0] / k_[c] - 1)
                else:
                    xx = x[x.time < t6]
                    if len(xx): V[nm][c] = 100 * (xx.c.iloc[-1] / k_[c] - 1)
        R[d] = {'pm' + nm: wavg(V[nm], W) for nm, _, _ in TIMES}
    return pd.DataFrame(R).T


def ls_walk(df, y, mu, sc, sub=None):
    """08:10판 모형의 걷기 전진 10·50·90% 점. sub = 시험할 때 pm10 자리에 넣을 열(프리마켓 지금판이 하는 일)"""
    n = len(df); Q = np.full((n, 3), np.nan); te_df = df if sub is None else df.assign(pm10=df[sub], abs_pm10=df[sub].abs())
    for i in range(START, n, STEP):
        m = LS(mu, sc).fit(df.iloc[:i], y[:i]); te = te_df.iloc[i:i + STEP]
        for j, q in enumerate((0.1, 0.5, 0.9)): Q[i:i + STEP, j] = m.q(te, q)
    return Q


def gfit(A, y):
    ok = ~np.isnan(y) & ~np.isnan(A).any(1); return np.linalg.lstsq(A[ok], y[ok], rcond=None)[0] if ok.sum() >= 60 else None


def anchor_fit(df, col, i):
    """i 번째 날 앞의 자료로: 시가 추정 직선 2개(묶음+야간선물+간밤 미국 / 묶음만), 띠(잔차÷하루 폭의 10·90% 점)"""
    tr = df.iloc[:i]; g = tr['gap'].to_numpy(float); one = np.ones(len(tr)); pm = tr[col].to_numpy(float)
    b3 = gfit(np.c_[one, pm, tr[GX].to_numpy(float)], g); b1 = gfit(np.c_[one, pm], g)
    if b1 is None: return None
    ph, pl = anchor_pred(tr, col, b3, b1); pk = tr['park'].to_numpy(float); rh, rl = (tr['S_up'].to_numpy(float) - ph) / pk, (tr['S_dn'].to_numpy(float) - pl) / pk
    return dict(b3=b3, b1=b1, zh=np.nanquantile(rh, [0.1, 0.9]), zl=np.nanquantile(rl, [0.1, 0.9]))


def gap_est(df, col, b3, b1):
    pm = df[col].to_numpy(float); X = df[GX].to_numpy(float); g1 = b1[0] + b1[1] * pm
    if b3 is None: return g1
    g3 = b3[0] + b3[1] * pm + X @ b3[2:]; return np.where(np.isnan(g3), g1, g3)


def anchor_pred(df, col, b3, b1):
    g = gap_est(df, col, b3, b1); ou = np.fmax(df['o_up'].to_numpy(float), 0); od = np.fmin(df['o_dn'].to_numpy(float), 0)
    return 100 * ((1 + g / 100) * (1 + ou / 100) - 1), 100 * ((1 + g / 100) * (1 + od / 100) - 1)


def anchor_walk(df, col):
    n = len(df); H = np.full((n, 3), np.nan); L = H.copy(); G = np.full(n, np.nan)
    for i in range(START, n, STEP):
        f = anchor_fit(df, col, i)
        if f is None: continue
        te = df.iloc[i:i + STEP]; ph, pl = anchor_pred(te, col, f['b3'], f['b1']); pk = te['park'].to_numpy(float); G[i:i + STEP] = gap_est(te, col, f['b3'], f['b1'])
        H[i:i + STEP] = np.c_[ph + pk * f['zh'][0], ph, ph + pk * f['zh'][1]]; L[i:i + STEP] = np.c_[pl + pk * f['zl'][0], pl, pl + pk * f['zl'][1]]
    return H, L, G


def use_rule(prev, passed, to):
    """화면에 쓸지 정하는 규칙(2026-12-24 업그레이드 요청 U-1224-5, 사용자 승인 (나)) — 통과 기준 숫자는 그대로, 쓰는 규칙만.
    쓰던 시각은 통과하는 동안 그대로 쓰고, 한 판이라도 통과를 잃으면 바로 뺀다. 잃은 시각은 '학습 끝 날짜가 다른' 두 판에서 내리 통과해야 다시 쓴다
    (12/23 16:41 판에서 빠진 08:05·08:10·08:20 이 7시간 반 뒤 뒤 절반 개선 0.00~0.02% 로 되돌아온 일을 막음).
    prev = 앞 판의 그 시각 줄(없으면 처음 보는 시각 — 통과하면 바로 씀), to = 이번 판의 학습 끝 날짜. run = 잃은 뒤 내리 통과한 판 수, run_to = 마지막으로 센 학습 끝 날짜."""
    if not passed: return dict(use=False, run=0, run_to=None)
    if prev is None or prev.get('use'): return dict(use=True, run=0, run_to=None)
    run = int(prev.get('run') or 0) + (1 if prev.get('run_to') != to else 0)
    return dict(use=True, run=0, run_to=None) if run >= 2 else dict(use=False, run=run, run_to=to)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--deriv', required=True); ap.add_argument('--bars', required=True); ap.add_argument('--no-log', action='store_true'); a = ap.parse_args()
    D = load(a.deriv); idx = list(D.index); T, _ = table(a.bars, D, a.deriv); S = specs()
    PM = pm_table(a.bars, idx); T = T.join(PM, how='left')
    for nm, time, yc in (('o_up', 'pre', 'S_up_o'), ('o_dn', 'pre', 'S_dn_o'), ('pre_up', 'pre', 'S_up_c'), ('pre_dn', 'pre', 'S_dn_c'), ('fo_up', 'fo', 'S_up_c'), ('fo_dn', 'fo', 'S_dn_c')):
        mu, sc = feats(time, 'S', False); s = pd.Series(walk_med(D, yc, mu, sc), index=[idx[i + 1] if i + 1 < len(idx) else '9999' for i in range(len(idx))]); T[nm] = s.reindex(T.index).to_numpy()
    df = T[T['pm10'].notna() & T['S_up'].notna() & T['S_dn'].notna() & T['gap'].notna() & T['park'].notna()].copy(); n = len(df)
    up, dn, gap = df['S_up'].to_numpy(float), df['S_dn'].to_numpy(float), df['gap'].to_numpy(float)
    print('표', df.index[0], '~', df.index[-1], n, '일 · 08:10 값 다시 계산과 저장된 표의 차이(평균 절대)', round(float((df['pm0810'] - df['pm10']).abs().mean()), 4), flush=True)
    try: P0 = json.load(open(os.path.join(ROOT, 'reach', 'out', 'intra_params.json'), encoding='utf-8'))['models']
    except Exception: P0 = {}
    def spec(k):                                                                                 # 실제로 쓰는 꼴(기본 + 통과한 변형)
        sp = S[k]; use = (P0.get(k) or {}).get('use'); am, asc = VARS.get(use, ([], [])) if use else ([], []); return sp['mu'] + am, sp['sc'] + asc, use
    mu_u, sc_u, use_u = spec('0810_S_up'); mu_d, sc_d, use_d = spec('0810_S_dn')
    E = lambda ph, pl: (np.abs(ph - up) + np.abs(pl - dn)) / 2
    res = {}; W = {}
    for nm, _, _ in TIMES:
        col = 'pm' + nm; okc = df[col].notna().to_numpy()
        Qu, Qd = ls_walk(df, up, mu_u, sc_u, col), ls_walk(df, dn, mu_d, sc_d, col); H, L, G = anchor_walk(df, col)
        ok = okc & ~np.isnan(Qu[:, 1]) & ~np.isnan(Qd[:, 1]) & ~np.isnan(H[:, 1]) & ~np.isnan(L[:, 1]) & ~np.isnan(df['pre_up'].to_numpy(float)) & ~np.isnan(df['fo_up'].to_numpy(float))
        es, ea = E(Qu[:, 1], Qd[:, 1])[ok], E(H[:, 1], L[:, 1])[ok]; half = ok.sum() // 2
        r = dict(n=int(ok.sum()), since=str(df.index[ok][0]), to=str(df.index[ok][-1]),
                 screen=dict(mae=float(es.mean()), in05=float(100 * ((np.abs(Qu[ok, 1] - up[ok]) <= 0.5).mean() + (np.abs(Qd[ok, 1] - dn[ok]) <= 0.5).mean()) / 2),
                             out_hi=float(100 * (up[ok] > Qu[ok, 1]).mean()), out_lo=float(100 * (dn[ok] < Qd[ok, 1]).mean()),
                             cover=float(100 * (((up[ok] >= Qu[ok, 0]) & (up[ok] <= Qu[ok, 2])).mean() + ((dn[ok] >= Qd[ok, 0]) & (dn[ok] <= Qd[ok, 2])).mean()) / 2)),
                 anchor=dict(mae=float(ea.mean()), in05=float(100 * ((np.abs(H[ok, 1] - up[ok]) <= 0.5).mean() + (np.abs(L[ok, 1] - dn[ok]) <= 0.5).mean()) / 2),
                             out_hi=float(100 * (up[ok] > H[ok, 1]).mean()), out_lo=float(100 * (dn[ok] < L[ok, 1]).mean()),
                             cover=float(100 * (((up[ok] >= H[ok, 0]) & (up[ok] <= H[ok, 2])).mean() + ((dn[ok] >= L[ok, 0]) & (dn[ok] <= L[ok, 2])).mean()) / 2),
                             gap_err=float(np.abs(G[ok] - gap[ok]).mean())),
                 imp=float(100 * (1 - ea.mean() / es.mean())), p=boot_p(ea - es, L=10), imp_h1=float(100 * (1 - ea[:half].mean() / es[:half].mean())), imp_h2=float(100 * (1 - ea[half:].mean() / es[half:].mean())),
                 pre=float(E(df['pre_up'].to_numpy(float), df['pre_dn'].to_numpy(float))[ok].mean()), fo=float(E(df['fo_up'].to_numpy(float), df['fo_dn'].to_numpy(float))[ok].mean()))
        r['passed'] = bool(r['imp'] >= 3 and r['p'] < 0.05 and r['imp_h1'] > 0 and r['imp_h2'] > 0); res[nm] = r; W[nm] = (Qu, Qd, H, L, ok)
        print(f"  {nm} n {r['n']} · 지금판 {r['screen']['mae']:.3f}(바깥 {r['screen']['out_hi']:.0f}/{r['screen']['out_lo']:.0f}, 띠 {r['screen']['cover']:.0f}%) · 8시 기준 {r['anchor']['mae']:.3f}(바깥 {r['anchor']['out_hi']:.0f}/{r['anchor']['out_lo']:.0f}, 띠 {r['anchor']['cover']:.0f}%) "
              f"· 개선 {r['imp']:+.1f}% p {r['p']:.3f} (앞 절반 {r['imp_h1']:+.1f} · 뒤 절반 {r['imp_h2']:+.1f}) · 통과 {r['passed']} · 06:50판 {r['pre']:.3f} · 08:50판 {r['fo']:.3f} · 시가 추정 오차 {r['anchor']['gap_err']:.3f}", flush=True)
    # ---- 실제 발행된 08:10판 기록과 대조(걷기 전진 재현이 실제 판과 같은 값을 내는지, 실제 판의 치우침)
    Qu, Qd, H, L, ok10 = W['0810']; real = []
    for f in sorted(glob.glob(os.path.join(RLOG, '*_b0810.json'))):
        try: b = json.load(open(f, encoding='utf-8')); d = b['for_date']; qu, qd = b['ladders']['S_c_up']['q']['0.5'], b['ladders']['S_c_dn']['q']['0.5']
        except Exception: continue
        if d in df.index and qu is not None and qd is not None:
            i = df.index.get_loc(d); real.append(dict(date=d, up=float(up[i]), dn=float(dn[i]), real_up=float(qu), real_dn=float(qd), rep_up=float(Qu[i, 1]), rep_dn=float(Qd[i, 1]), anc_up=float(H[i, 1]), anc_dn=float(L[i, 1])))
    rc = None
    if real:
        R = pd.DataFrame(real); e = lambda a_, b_: float(((R[a_ + '_up'] - R[b_ + 'up' if b_ == '' else b_ + '_up']).abs().mean() + (R[a_ + '_dn'] - R[b_ + 'dn' if b_ == '' else b_ + '_dn']).abs().mean()) / 2)
        rc = dict(n=len(R), first=R.date.min(), last=R.date.max(), real_mae=float(((R.real_up - R.up).abs().mean() + (R.real_dn - R.dn).abs().mean()) / 2), rep_mae=float(((R.rep_up - R.up).abs().mean() + (R.rep_dn - R.dn).abs().mean()) / 2),
                  anchor_mae=float(((R.anc_up - R.up).abs().mean() + (R.anc_dn - R.dn).abs().mean()) / 2), rep_vs_real=float(((R.rep_up - R.real_up).abs().mean() + (R.rep_dn - R.real_dn).abs().mean()) / 2),
                  real_out_hi=float(100 * (R.up > R.real_up).mean()), real_out_lo=float(100 * (R.dn < R.real_dn).mean()))
        print('실제 08:10판 기록', rc, flush=True)
    # ---- 화면이 쓰는 식(전체 자료로 맞춤) — 통과한 시각만 use
    old = None
    try: old = json.load(open(OUT, encoding='utf-8'))
    except Exception: pass
    prev_t = {t['t']: t for t in ((old or {}).get('live') or {}).get('times') or []}; to_ = str(df.index[-1])
    live = dict(times=[], gx=GX)
    for nm, t6, _ in TIMES:
        f = anchor_fit(df[df['pm' + nm].notna()], 'pm' + nm, int(df['pm' + nm].notna().sum()))
        if f is None: continue
        live['times'].append(dict(t=nm, passed=res[nm]['passed'], **use_rule(prev_t.get(nm), res[nm]['passed'], to_), b3=None if f['b3'] is None else [round(float(x), 5) for x in f['b3']], b1=[round(float(x), 5) for x in f['b1']],
                                  zh=[round(float(x), 4) for x in f['zh']], zl=[round(float(x), 4) for x in f['zl']]))
    # ---- 실제 기록: 전날까지 맞춘 식(어제 파일의 live)으로 그날을 채점. 같은 날의 실제 08:10판·06:50판 기록과 나란히
    logged = {}
    if os.path.exists(LOG):
        for r in csv.DictReader(open(LOG, encoding='utf-8')): logged[r['date']] = r
    add = 0
    if old and old.get('live', {}).get('times') and old.get('fitted_to'):
        Lv = {t['t']: t for t in old['live']['times']}
        for d in T.index:
            if d <= old['fitted_to'] or d in logged or d not in PM.index: continue
            row = T.loc[[d]]
            if row[['S_up', 'S_dn', 'park', 'o_up', 'o_dn']].isna().any(axis=None): continue
            rec = dict(date=d, fitted_to=old['fitted_to'], up=round(float(row['S_up'].iloc[0]), 3), dn=round(float(row['S_dn'].iloc[0]), 3))
            for nm in ('0801', '0810', '0830'):
                t = Lv.get(nm)
                if not t or pd.isna(row['pm' + nm].iloc[0]): continue
                ph, pl = anchor_pred(row, 'pm' + nm, None if t['b3'] is None else np.array(t['b3']), np.array(t['b1'])); rec['a' + nm + '_up'], rec['a' + nm + '_dn'] = round(float(ph[0]), 3), round(float(pl[0]), 3)
            for key in ('pre', 'b0810', 'b0850'):
                try: b = json.load(open(os.path.join(RLOG, f'{d}_{key}.json'), encoding='utf-8')); rec[key + '_up'], rec[key + '_dn'] = b['ladders']['S_c_up']['q']['0.5'], b['ladders']['S_c_dn']['q']['0.5']
                except Exception: pass
            logged[d] = rec; add += 1
    cols = ['date', 'fitted_to', 'up', 'dn'] + [p + s for p in ('a0801', 'a0810', 'a0830', 'pre', 'b0810', 'b0850') for s in ('_up', '_dn')]
    if add and not a.no_log:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, 'w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); w.writeheader()
            for d in sorted(logged): w.writerow(logged[d])
    record = {}
    fl = lambda v: None if v in (None, '') else float(v)
    for p in ('a0801', 'a0810', 'a0830', 'pre', 'b0810', 'b0850'):
        e = [(abs(fl(r[p + '_up']) - float(r['up'])) + abs(fl(r[p + '_dn']) - float(r['dn']))) / 2 for r in logged.values() if fl(r.get(p + '_up')) is not None and fl(r.get(p + '_dn')) is not None]
        if e: record[p] = dict(n=len(e), mae=round(float(np.mean(e)), 3))
    V = dict(built=datetime.now(KST).strftime('%Y-%m-%d %H:%M KST'), fitted_to=str(df.index[-1]), n=n, grade='관찰 등급 — NXT 1분봉 이력이 2025-11-26 부터',
             rule='걷기 전진(처음 100일 뒤 5일마다 다시 맞춤). 값 = 전날 종가 대비 %, 오차 = 고가·저가 중간값 오차의 평균. 견주는 대상 = 프리마켓 지금판(08:10판 모형에 그 시각 묶음 등락). 통과 = 3% 이상 낫고 p<0.05(10일 블록 부트스트랩)이며 앞·뒤 절반 모두 나음. 화면은 통과한 시각만 쓰고, 한 번 통과를 잃은 시각은 학습 끝 날짜가 다른 두 판에서 내리 통과해야 다시 씀(2026-12-24).',
             spec=dict(up=dict(mu=mu_u, sc=sc_u, use=use_u), dn=dict(mu=mu_d, sc=sc_d, use=use_d)), res=res, real=rc, live=live, record=record)
    def clean(o):
        if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)): return [clean(v) for v in o]
        if isinstance(o, (float, np.floating)): return float(o) if np.isfinite(o) else None
        if isinstance(o, np.integer): return int(o)
        if isinstance(o, np.bool_): return bool(o)
        return o
    json.dump(clean(V), open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    print('저장', OUT, '· 쓰는 시각', [t['t'] for t in live['times'] if t['use']], '· 다시 통과 기다림', [f"{t['t']}({t['run']}/2)" for t in live['times'] if t['passed'] and not t['use']], '· 실제 기록 새로', add, record, flush=True)


if __name__ == '__main__': main()

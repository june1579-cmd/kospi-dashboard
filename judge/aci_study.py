# -*- coding: utf-8 -*-
# 예측 검증단 — 범위 자동 보정 기준 연구(2026-12-03 사용자 지시 "범위 자동 조정 기준을 연구해서 최적화").
#   ① 보정 방식·빠르기(γ) 고르기: 검증 구간(2016-01~2021-06)에서만 고르고, 보류 구간(2021-06~)에서 확인한다(결과를 보고 고르지 않게)
#   ② 반영 기준 고르기: '그림자 n일 동안 범위 점수가 그대로보다 x% 넘게 나쁘지 않고 적중률이 80%에 더 가깝다'를 과거의 모든 n일 창에 대 보아,
#      긴 기간의 판정과 같은 답을 내는 비율이 높은 가장 짧은 n 을 찾는다
# 계산은 GitHub Actions 에서만.  python judge/aci_study.py --deriv _deriv/deriv/data
import argparse, json, os, sys
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import judge.audit as A
ZQ = A.ZQ; rn = A.rn
GAM = [0.002, 0.005, 0.01, 0.02, 0.03, 0.05, 0.1]


def run(W, y, gamma, mode, target=0.2):
    """mode sym: 아래·위를 함께(벗어나면 둘 다 넓힘) · asym: 아래·위를 따로(벗어난 쪽만 넓힘) · 반환: 아래, 위"""
    n = len(y); a = target; al = au = target / 2; lo = np.full(n, np.nan); hi = lo.copy()
    for i in range(n):
        if W['zi'][i] < 0 or np.isnan(W['loc'][i]): continue
        z = W['z'][int(W['zi'][i])]
        if mode == 'sym': pl = pu = min(0.49, max(0.005, a / 2))
        else: pl = min(0.49, max(0.005, al)); pu = min(0.49, max(0.005, au))
        lo[i] = W['loc'][i] + W['s'][i] * np.interp(pl, ZQ, z); hi[i] = W['loc'][i] + W['s'][i] * np.interp(1 - pu, ZQ, z)
        if not np.isnan(y[i]):
            if mode == 'sym': a += gamma * (target - float(y[i] < lo[i] or y[i] > hi[i]))
            else: al += gamma * (target / 2 - float(y[i] < lo[i])); au += gamma * (target / 2 - float(y[i] > hi[i]))
    return lo, hi


def stat(lo, hi, y, m):
    mm = m & ~np.isnan(lo) & ~np.isnan(y); k = int(mm.sum())
    if k < 40: return None
    l, h, yy = lo[mm], hi[mm], y[mm]; c = ((yy >= l) & (yy <= h)).astype(float); isc = (h - l) + 10 * np.maximum(l - yy, 0) + 10 * np.maximum(yy - h, 0)
    r = pd.Series(c).rolling(250).mean().dropna()
    return dict(n=k, cover=rn(100 * c.mean(), 1), below=rn(100 * np.mean(yy < l), 1), above=rn(100 * np.mean(yy > h), 1), width=rn((h - l).mean(), 3), iscore=rn(isc.mean(), 4),
                worst250=rn(100 * r.min(), 1) if len(r) else None, best250=rn(100 * r.max(), 1) if len(r) else None)


def windows(lo, hi, lo0, hi0, y, m, ns=(10, 20, 40, 60, 120), thr=(0.0, 1.0, 2.0, 5.0)):
    """n일 창마다 '보정이 그대로보다 x% 넘게 나쁘지 않다'(+ 적중률이 80%에 더 가깝거나 같다)가 성립하는 비율"""
    mm = m & ~np.isnan(lo) & ~np.isnan(lo0) & ~np.isnan(y); yy = y[mm]
    f = lambda l, h: ((h - l) + 10 * np.maximum(l - yy, 0) + 10 * np.maximum(yy - h, 0), ((yy >= l) & (yy <= h)).astype(float))
    ia, ca = f(lo[mm], hi[mm]); i0, c0 = f(lo0[mm], hi0[mm]); out = {}
    for n_ in ns:
        if len(yy) < n_ + 20: continue
        ra = pd.Series(ia).rolling(n_).mean().dropna().to_numpy(); r0 = pd.Series(i0).rolling(n_).mean().dropna().to_numpy()
        ka = pd.Series(ca).rolling(n_).mean().dropna().to_numpy(); k0 = pd.Series(c0).rolling(n_).mean().dropna().to_numpy()
        d = 100 * (ra / r0 - 1); closer = np.abs(ka - .8) <= np.abs(k0 - .8) + 1e-9
        out[str(n_)] = dict(windows=int(len(d)), **{f'is_le_{t:g}': rn(100 * np.mean(d <= t), 1) for t in thr}, **{f'both_le_{t:g}': rn(100 * np.mean((d <= t) & closer), 1) for t in thr},
                            worst=rn(d.max(), 1), p95=rn(np.percentile(d, 95), 1), median=rn(np.median(d), 1))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--deriv', required=True); ap.add_argument('--out', default=A.OUT); a = ap.parse_args()
    D = A.load(a.deriv).copy(); idx = D.index.to_numpy(); SG = A.segs(idx); VAL, HOLD = SG['검증(2016-01~2021-06)'], SG['보류(2021-06~)']
    res = dict(built=pd.Timestamp.now(tz='Asia/Seoul').strftime('%Y-%m-%d %H:%M KST'), data=[str(idx[0]), str(idx[-1])], gammas=GAM, cells={}, pick={}, pooled={}, rule={})
    CE = {}
    for t in ('eve', 'pre', 'fo', 'post'):
        for side, yc in (('up', 'S_up_c'), ('dn', 'S_dn_c')):
            mu, sc = A.feats(t, 'S', False); W = A.walk_full(D, yc, side, mu, sc); y = D[yc].to_numpy(float); lo0, hi0 = W['Q'][:, 0], W['Q'][:, 2]
            cell = dict(fixed=dict(val=stat(lo0, hi0, y, VAL), hold=stat(lo0, hi0, y, HOLD)), runs={})
            for mode in ('sym', 'asym'):
                for g in GAM:
                    lo, hi = run(W, y, g, mode); cell['runs'][f'{mode}|{g}'] = dict(val=stat(lo, hi, y, VAL), hold=stat(lo, hi, y, HOLD)); CE[(t, side, mode, g)] = (lo, hi, lo0, hi0, y)
            res['cells'][f'{t}|{side}'] = cell; print(t, side, '끝', flush=True)
    # ① 고르기: 검증 구간에서 — 판·대상 8칸 평균으로 (범위 점수 ÷ 그대로) 가 가장 낮고, 적중률이 78~82% 인 것
    tab = {}
    for mode in ('sym', 'asym'):
        for g in GAM:
            k = f'{mode}|{g}'; o = {}
            for sgn in ('val', 'hold'):
                rel = []; cov = []; w250 = []; wid = []
                for c in res['cells'].values():
                    r, f0 = c['runs'][k][sgn], c['fixed'][sgn]; rel.append(100 * (r['iscore'] / f0['iscore'] - 1)); cov.append(r['cover']); w250.append(r['worst250']); wid.append(100 * (r['width'] / f0['width'] - 1))
                o[sgn] = dict(is_rel=rn(np.mean(rel), 2), is_rel_worst=rn(np.max(rel), 2), cover=rn(np.mean(cov), 1), cover_min=rn(np.min(cov), 1), cover_max=rn(np.max(cov), 1), worst250=rn(np.min(w250), 1), width_rel=rn(np.mean(wid), 1))
            tab[k] = o
    fx = {sgn: dict(cover=rn(np.mean([c['fixed'][sgn]['cover'] for c in res['cells'].values()]), 1), cover_min=rn(np.min([c['fixed'][sgn]['cover'] for c in res['cells'].values()]), 1),
                    worst250=rn(np.min([c['fixed'][sgn]['worst250'] for c in res['cells'].values()]), 1)) for sgn in ('val', 'hold')}
    ok = {k: v for k, v in tab.items() if 78 <= v['val']['cover_min'] and v['val']['cover_max'] <= 82}
    best = min(ok or tab, key=lambda k: (ok or tab)[k]['val']['is_rel']); res['pooled'] = dict(table=tab, fixed=fx, eligible=list(ok)); res['pick'] = dict(key=best, val=tab[best]['val'], hold=tab[best]['hold'])
    # ② 반영 기준: 고른 방식으로, 보류 구간의 모든 n일 창
    mode, g = best.split('|'); g = float(g); R = {}
    for (t, side, m_, g_), (lo, hi, lo0, hi0, y) in CE.items():
        if m_ == mode and g_ == g: R[f'{t}|{side}'] = windows(lo, hi, lo0, hi0, y, HOLD)
    agg = {}
    for n_ in ('10', '20', '40', '60', '120'):
        xs = [v[n_] for v in R.values() if n_ in v]
        if xs: agg[n_] = {k: rn(np.mean([x[k] for x in xs]), 1) for k in xs[0] if k != 'windows'}
    res['rule'] = dict(by_cell=R, mean=agg, note='is_le_x = n일 창에서 보정 범위 점수가 그대로보다 x% 넘게 나쁘지 않은 창의 비율(%). both = 거기에 적중률이 80%에 더 가깝거나 같다는 조건까지.')
    json.dump(res, open(os.path.join(a.out, 'aci_study.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    print('고른 것', best, res['pick'], flush=True)


if __name__ == '__main__':
    main()

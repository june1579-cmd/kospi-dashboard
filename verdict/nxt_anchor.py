# 통합 결론 — "8시(NXT 프리마켓 개장) 가격을 기준으로 상승·하락 중간값을 적용하면 지금보다 얼마나 나은가" 채점(2026-12-16 사용자 질문 "8시 동시호가")
#   8시 값 = NXT 프리마켓 바구니 30종목(reach/basket.json)의 08:00 첫 가격(첫 1분봉 시가) 가중 평균, 전날 KRX 종가 대비 %. 08:01 값(첫 1분봉 종가)도 함께.
#   지금 화면: 08:00~08:10 = 06:50판, 08:10~08:50 = 08:10판(08:10 NXT 값 사용), 08:50~09:00 = 08:50판, 09:00~09:05 = 08:50판 + 시가, 09:05 뒤 = 09:10판.
#   8시 기준: ① 8시 값으로 시가를 추정(걷기 전진 직선)한 뒤 × 06:50판 '시가 기준' 상승·하락 중간값  ② 08:10판과 같은 꼴의 모형에 8시 값을 넣은 것.
#   모두 걷기 전진. NXT 1분봉이 2025-11-26부터라 시험일이 짧다(관찰 등급). 값 = 전날 종가 대비 %.
#   python verdict/nxt_anchor.py --deriv _deriv/deriv/data --bars _bars/bars
import argparse, json, os, sys, warnings
from datetime import datetime, timedelta, timezone
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); warnings.filterwarnings('ignore')
from reach.model import load, feats, Dist, ZQ
from reach.intra import rd_bars, basket, wavg, parts
from verdict.open_anchor import walk_med, boot_p

OUT = os.path.join(ROOT, 'docs', 'verdict', 'data', 'nxt_anchor.json'); KST = timezone(timedelta(hours=9))


def walk_rows(T, y, mu, sc, start=100, step=5):
    """짧은 표(행 = 그날)의 걷기 전진 중간값 — 08:10판(reach/intra.py)과 같은 시작·간격"""
    n = len(T); out = np.full(n, np.nan)
    for i in range(start, n, step):
        tr = np.arange(i); ok = ~np.isnan(y[tr]) & T.iloc[tr][[c for c in mu + sc if not c.startswith('abs_') and c in T]].notna().all(1).to_numpy()
        if ok.sum() < 60: continue
        m = Dist(mu, sc, 'S').fit(T.iloc[tr[ok]], y[tr[ok]]); a, s = m.loc_scale(T.iloc[i:i + step]); out[i:i + step] = a + s * np.interp(0.5, ZQ, m.z)
    return out


def walk_lin(T, y, X, start=100, step=5):
    n = len(T); out = np.full(n, np.nan); A = np.c_[np.ones(n), T[X].to_numpy(float)]
    for i in range(start, n, step):
        tr = np.arange(i); ok = ~np.isnan(y[tr]) & ~np.isnan(A[tr]).any(1)
        if ok.sum() < 60: continue
        b = np.linalg.lstsq(A[tr[ok]], y[tr[ok]], rcond=None)[0]; out[i:i + step] = A[i:i + step] @ b
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--deriv', required=True); ap.add_argument('--bars', required=True); a = ap.parse_args()
    D = load(a.deriv); idx = list(D.index); pos = {d: i for i, d in enumerate(idx)}
    # ---- 긴 이력 모형(06:50·08:50·09:10판)의 걷기 전진 중간값 → 목표일로 옮김
    M = {}
    for nm, time, yc in (('pre_c_up', 'pre', 'S_up_c'), ('pre_c_dn', 'pre', 'S_dn_c'), ('pre_o_up', 'pre', 'S_up_o'), ('pre_o_dn', 'pre', 'S_dn_o'),
                         ('fo_c_up', 'fo', 'S_up_c'), ('fo_c_dn', 'fo', 'S_dn_c'), ('post_c_up', 'post', 'S_up_c'), ('post_c_dn', 'post', 'S_dn_c'),
                         ('post_o_up', 'post', 'S_up_o'), ('post_o_dn', 'post', 'S_dn_o')):
        mu, sc = feats(time, 'S', False); M[nm] = pd.Series(walk_med(D, yc, mu, sc), index=[idx[i + 1] if i + 1 < len(idx) else None for i in range(len(idx))])
        print('걷기 전진', nm, flush=True)
    # ---- 8시 NXT 바구니 값
    W = basket(); nxp = rd_bars(a.bars, 'nxp'); kc = parts('krx_close'); kc = kc[kc.code.isin(W)]; kc['close'] = pd.to_numeric(kc['close'], errors='coerce')
    KC = {d: dict(zip(g.code, g.close)) for d, g in kc.groupby('date')}; R = []
    for d, g in nxp.groupby('date'):
        if d not in pos or pos[d] == 0: continue
        p = idx[pos[d] - 1]; k_ = KC.get(p, {}); v00, v01, v10, w00 = {}, {}, {}, 0.0
        for c, x in g.groupby('code'):
            if c not in k_ or not k_[c] or k_[c] <= 0: continue
            f = x[x.time == '080000']
            if len(f): v00[c] = 100 * (f.o.iloc[0] / k_[c] - 1); v01[c] = 100 * (f.c.iloc[0] / k_[c] - 1); w00 += W[c]
            x1 = x[x.time < '081000']
            if len(x1): v10[c] = 100 * (x1.c.iloc[-1] / k_[c] - 1)
        Dp = D.loc[p]
        R.append(dict(date=d, pm00=wavg(v00, W), pm01=wavg(v01, W), pm10=wavg(v10, W), w00=w00, night=Dp['night'], us_on=Dp['us_on'], vix_on=Dp['vix_on'], park=Dp['park20'],
                      gap=Dp['S_gap'], up=Dp['S_up_c'], dn=Dp['S_dn_c']))
    T = pd.DataFrame(R).set_index('date').sort_index()
    for c in ('pm00', 'pm01', 'pm10'): T['abs_' + c] = T[c].abs()
    print('8시 값 있는 날', int(T.pm00.notna().sum()), '/', len(T), '· 8시 첫 1분에 거래된 바구니 비중 중앙값', round(float(T.w00.median()), 2), flush=True)
    for k_, s in M.items(): T[k_] = s.reindex(T.index).to_numpy()
    up, dn, gap = T.up.to_numpy(float), T.dn.to_numpy(float), T.gap.to_numpy(float); G = 1 + gap / 100
    # ---- 08:10판(같은 꼴), 8시 판(같은 꼴에 8시 값), 8시 값으로 추정한 시가 × 06:50판 '시가 기준' 중간값
    m10u, m10d = walk_rows(T, up, ['pm10', 'night', 'us_on'], ['park', 'abs_pm10']), walk_rows(T, dn, ['pm10', 'night', 'us_on'], ['park', 'abs_pm10'])
    m00u, m00d = walk_rows(T, up, ['pm00', 'night', 'us_on'], ['park', 'abs_pm00']), walk_rows(T, dn, ['pm00', 'night', 'us_on'], ['park', 'abs_pm00'])
    m01u, m01d = walk_rows(T, up, ['pm01', 'night', 'us_on'], ['park', 'abs_pm01']), walk_rows(T, dn, ['pm01', 'night', 'us_on'], ['park', 'abs_pm01'])
    g00, g01 = walk_lin(T, gap, ['pm00', 'night', 'us_on']), walk_lin(T, gap, ['pm01', 'night', 'us_on'])
    an = lambda g, o: 100 * ((1 + g / 100) * (1 + o / 100) - 1)
    pou, pod = np.fmax(T.pre_o_up.to_numpy(float), 0), np.fmin(T.pre_o_dn.to_numpy(float), 0)
    meth = {
        'pre':       ('지금 08:00~08:10 · 06:50판', T.pre_c_up.to_numpy(float), T.pre_c_dn.to_numpy(float)),
        'nx00_anch': ('8시 기준 · 8시 첫 가격으로 추정한 시가 × 06:50판 시가 기준 중간값', an(g00, pou), an(g00, pod)),
        'nx00_mod':  ('8시 기준 · 08:10판 꼴 모형에 8시 첫 가격', m00u, m00d),
        'nx01_anch': ('8시 1분 기준 · 08:01 값으로 추정한 시가 × 06:50판 시가 기준 중간값', an(g01, pou), an(g01, pod)),
        'nx01_mod':  ('8시 1분 기준 · 08:10판 꼴 모형에 08:01 값', m01u, m01d),
        'b0810':     ('지금 08:10~08:50 · 08:10판(08:10 NXT 값)', m10u, m10d),
        'fo':        ('지금 08:50~09:00 · 08:50판', T.fo_c_up.to_numpy(float), T.fo_c_dn.to_numpy(float)),
        'post_seen': ('지금 09:05 뒤 · 09:10판', np.fmax(T.post_c_up.to_numpy(float), gap), np.fmin(T.post_c_dn.to_numpy(float), gap)),
        'open_post': ('9시 시가 기준 · 시가 × 09:10판 시가 기준 중간값', an(gap, np.fmax(T.post_o_up.to_numpy(float), 0)), an(gap, np.fmin(T.post_o_dn.to_numpy(float), 0))),
    }
    ok = ~np.isnan(up) & ~np.isnan(dn)
    for v in meth.values(): ok &= ~np.isnan(v[1]) & ~np.isnan(v[2])
    E = {k: (np.abs(v[1][ok] - up[ok]) + np.abs(v[2][ok] - dn[ok])) / 2 for k, v in meth.items()}
    res = dict(n=int(ok.sum()), since=str(T.index[ok][0]), to=str(T.index[ok][-1]), methods={})
    gerr = {k: float(np.abs(g[ok] - gap[ok]).mean()) for k, g in (('pm00', g00), ('pm01', g01))}
    for k, (lab, ph, pl) in meth.items():
        eh, el = ph[ok] - up[ok], pl[ok] - dn[ok]
        res['methods'][k] = dict(label=lab, hi=float(np.abs(eh).mean()), lo=float(np.abs(el).mean()), mae=float(E[k].mean()),
                                 in03=float(100 * ((np.abs(eh) <= 0.3).mean() + (np.abs(el) <= 0.3).mean()) / 2), in05=float(100 * ((np.abs(eh) <= 0.5).mean() + (np.abs(el) <= 0.5).mean()) / 2),
                                 out_hi=float(100 * (up[ok] > ph[ok]).mean()), out_lo=float(100 * (dn[ok] < pl[ok]).mean()),
                                 vs_pre=float(100 * (1 - E[k].mean() / E['pre'].mean())), p_vs_pre=boot_p(E[k] - E['pre'], L=10) if k != 'pre' else None,
                                 vs_0810=float(100 * (1 - E[k].mean() / E['b0810'].mean())), p_vs_0810=boot_p(E[k] - E['b0810'], L=10) if k != 'b0810' else None)
    res['gap_err'] = gerr; res['gap_err_base'] = float(np.abs(gap[ok]).mean())
    res['corr'] = {c: float(np.corrcoef(T[c].to_numpy(float)[ok], gap[ok])[0, 1]) for c in ('pm00', 'pm01', 'pm10')}
    V = dict(built=datetime.now(KST).strftime('%Y-%m-%d %H:%M KST'), rule='걷기 전진(짧은 표는 100일 뒤 5일마다 다시 맞춤, 긴 이력 판은 reach/model.py 와 같음). 값 = 전날 종가 대비 %. 적중 = 예상 중간값과 실제 고가·저가 차이 ±0.3%p·±0.5%p 안. p = 10일 블록 부트스트랩. NXT 1분봉 이력이 짧아 관찰 등급.', res=res)
    json.dump(V, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(f"\n시험 {res['n']}일 ({res['since']} ~ {res['to']}) · 시가 추정 오차: 8시 첫 가격 {gerr['pm00']:.3f} · 08:01 {gerr['pm01']:.3f} (전 종가 그대로 {res['gap_err_base']:.3f}) · 시가 갭과 상관 {res['corr']}")
    for k, m in res['methods'].items():
        print(f"  {k:10s} 고 {m['hi']:.3f} 저 {m['lo']:.3f} 평균 {m['mae']:.3f} · ±0.3 {m['in03']:.1f}% ±0.5 {m['in05']:.1f}% · 바깥 {m['out_hi']:.0f}/{m['out_lo']:.0f} · 06:50판 대비 {m['vs_pre']:+.1f}% (p {m['p_vs_pre']}) · 08:10판 대비 {m['vs_0810']:+.1f}% (p {m['p_vs_0810']})")


if __name__ == '__main__': main()

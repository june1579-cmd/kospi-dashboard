# 통합 결론 — "아침 동시호가(9시 시가) 기준으로 예상 고점·저점을 다시 잡으면 지금보다 얼마나 나은가" 채점(2026-12-16 사용자 질문)
#   지금 화면: 장중 도달 확률 판의 '전날 종가 기준' 고가·저가 중간값(장 전 08:50판). 9시 뒤에는 화면이 "지금까지의 고점·저점"과 비교해 바깥쪽을 쓴다.
#   동시호가 기준: 9시 시가(동시호가 결과) × (1 + '시가 기준' 고가·저가 중간값). 중간값은 ① 08:50판 모형 ② 09:10판 모형(시가 갭을 넣음) ③ 지난 250일 실제 중간값.
#   모두 걷기 전진(그날 전 자료로만 맞춤, reach/model.py 와 같은 식·같은 시작점). 값은 전날 종가 대비 %.
#   python verdict/open_anchor.py --deriv _deriv/deriv/data
import argparse, json, os, sys, warnings
from datetime import datetime, timedelta, timezone
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); warnings.filterwarnings('ignore')
from reach.model import load, feats, Dist, ZQ

OUT = os.path.join(ROOT, 'docs', 'verdict', 'data', 'open_anchor.json'); KST = timezone(timedelta(hours=9))
SEGS = (('선물 08:45 개장 뒤', '2023-07-31', None), ('그중 앞 2년 4개월', '2023-07-31', '2025-12-12'), ('최근 1년', None, None), ('2026년', '2026-01-01', None))


def walk_med(D, ycol, mu, sc, inst='S', start=750, step=21):
    """걷기 전진 중간값(그날 전 자료로 맞춘 위치·폭 + 표준화 잔차 분포의 50% 점)"""
    y = D[ycol].to_numpy(float); n = len(D); out = np.full(n, np.nan)
    for i in range(start, n, step):
        tr = np.arange(i); ok = ~np.isnan(y[tr]); m = Dist(mu, sc, inst).fit(D.iloc[tr[ok]], y[tr[ok]])
        a, s = m.loc_scale(D.iloc[i:i + step]); out[i:i + step] = a + s * np.interp(0.5, ZQ, m.z)
    return out


def roll_med(y, win=250):
    s = pd.Series(y); return s.shift(1).rolling(win, min_periods=100).median().to_numpy()


def boot_p(d, B=2000, L=20, seed=20261216):
    """d = 새 방식 오차 − 지금 방식 오차. 새 방식이 낫지 않을(평균 ≥ 0) 확률"""
    rng = np.random.default_rng(seed); n = len(d); k = int(np.ceil(n / L)); r = np.empty(B)
    for b in range(B): st = rng.integers(0, n, k); r[b] = d[(st[:, None] + np.arange(L)[None, :]).ravel() % n][:n].mean()
    return float((r >= 0).mean())


def score(pred, act):
    e = pred - act; ok = ~np.isnan(e); e, a, p = e[ok], act[ok], pred[ok]
    return dict(n=int(ok.sum()), mae=float(np.abs(e).mean()), bias=float(e.mean()), in03=float(100 * (np.abs(e) <= 0.3).mean()), in05=float(100 * (np.abs(e) <= 0.5).mean()))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--deriv', required=True); a = ap.parse_args()
    D = load(a.deriv); idx = D.index; tgt = pd.Series(idx[1:].tolist() + [None], index=idx)          # 행 = 전날, 목표 = 다음 거래일
    gap = D['S_gap'].to_numpy(float); up_c, dn_c = D['S_up_c'].to_numpy(float), D['S_dn_c'].to_numpy(float)
    M = {}
    for nm, time, yc in (('fo_c_up', 'fo', 'S_up_c'), ('fo_c_dn', 'fo', 'S_dn_c'), ('fo_o_up', 'fo', 'S_up_o'), ('fo_o_dn', 'fo', 'S_dn_o'),
                         ('post_o_up', 'post', 'S_up_o'), ('post_o_dn', 'post', 'S_dn_o'), ('post_c_up', 'post', 'S_up_c'), ('post_c_dn', 'post', 'S_dn_c'), ('pre_c_up', 'pre', 'S_up_c'), ('pre_c_dn', 'pre', 'S_dn_c')):
        mu, sc = feats(time, 'S', False); M[nm] = walk_med(D, yc, mu, sc); print('걷기 전진', nm, flush=True)
    G = 1 + gap / 100; to_c = lambda o: 100 * (G * (1 + o / 100) - 1)
    meth = {
        'pre':        ('지금 화면 · 06:50판 중간값(장 전)', M['pre_c_up'], M['pre_c_dn']),
        'fo':         ('지금 화면 · 08:50판 중간값(장 전)', M['fo_c_up'], M['fo_c_dn']),
        'fo_seen':    ('지금 화면 · 9시 시가를 본 뒤(중간값과 시가 중 바깥쪽)', np.fmax(M['fo_c_up'], gap), np.fmin(M['fo_c_dn'], gap)),
        'post_seen':  ('지금 화면 · 09:10판(시가 갭을 넣은 전 종가 기준) 중간값', np.fmax(M['post_c_up'], gap), np.fmin(M['post_c_dn'], gap)),
        'open_fo':    ('동시호가 기준 · 시가 × 08:50판 "시가 기준" 중간값', to_c(np.fmax(M['fo_o_up'], 0)), to_c(np.fmin(M['fo_o_dn'], 0))),
        'open_post':  ('동시호가 기준 · 시가 × 09:10판 "시가 기준" 중간값(시가 갭 반영)', to_c(np.fmax(M['post_o_up'], 0)), to_c(np.fmin(M['post_o_dn'], 0))),
        'open_clim':  ('동시호가 기준 · 시가 × 지난 250일 실제 중간값', to_c(np.fmax(roll_med(D['S_up_o'].to_numpy(float)), 0)), to_c(np.fmin(roll_med(D['S_dn_o'].to_numpy(float)), 0))),
        'open_only':  ('참고 · 시가 그대로(고점=저점=시가)', gap.copy(), gap.copy()),
    }
    # 코스피(지금 화면은 코스피200 등락률 × 배율, 동시호가 기준은 코스피 자기 시가 × 배율 × 코스피200 '시가 기준' 중간값)
    oh = pd.read_csv(os.path.join(ROOT, 'data', 'idx_ohlc.csv')); pv = {c: oh.pivot(index='date', columns='idx', values=c) for c in ('open', 'high', 'low', 'close')}
    kp = pd.DataFrame({c: pv[c]['kospi'] for c in pv}); k2 = pd.DataFrame({c: pv[c]['k200'] for c in pv}); pc_k, pc_2 = kp['close'].shift(1), k2['close'].shift(1)
    K = pd.DataFrame({'kg': 100 * (kp['open'] / pc_k - 1), 'kh': 100 * (kp['high'] / pc_k - 1), 'kl': 100 * (kp['low'] / pc_k - 1), 'kho': 100 * (kp['high'] / kp['open'] - 1), 'klo': 100 * (kp['low'] / kp['open'] - 1),
                      'zh': 100 * (k2['high'] / pc_2 - 1), 'zl': 100 * (k2['low'] / pc_2 - 1), 'zho': 100 * (k2['high'] / k2['open'] - 1), 'zlo': 100 * (k2['low'] / k2['open'] - 1)}).dropna()
    def beta(x, y, win=750):                                                                    # 그날 앞 750거래일로 맞춘 배율(원점을 지나는 직선)
        xy, xx = (x * y).shift(1).rolling(win, min_periods=300).sum(), (x * x).shift(1).rolling(win, min_periods=300).sum(); return xy / xx
    K['b_h'], K['b_l'], K['b_ho'], K['b_lo'] = beta(K.zh, K.kh), beta(K.zl, K.kl), beta(K.zho, K.kho), beta(K.zlo, K.klo)
    Kt = K.reindex(tgt.values); Kt.index = idx                                                  # 행 = 전날(모형과 같은 줄)
    kg = Kt['kg'].to_numpy(float); KG = 1 + kg / 100; kto = lambda o: 100 * (KG * (1 + o / 100) - 1)
    kmeth = {
        'fo':        ('지금 화면 · 08:50판 중간값 × 배율(장 전)', Kt.b_h.to_numpy() * M['fo_c_up'], Kt.b_l.to_numpy() * M['fo_c_dn']),
        'fo_seen':   ('지금 화면 · 9시 시가를 본 뒤', np.fmax(Kt.b_h.to_numpy() * M['fo_c_up'], kg), np.fmin(Kt.b_l.to_numpy() * M['fo_c_dn'], kg)),
        'post_seen': ('지금 화면 · 09:10판 중간값 × 배율', np.fmax(Kt.b_h.to_numpy() * M['post_c_up'], kg), np.fmin(Kt.b_l.to_numpy() * M['post_c_dn'], kg)),
        'open_fo':   ('동시호가 기준 · 코스피 시가 × 08:50판 "시가 기준" 중간값 × 배율', kto(Kt.b_ho.to_numpy() * np.fmax(M['fo_o_up'], 0)), kto(Kt.b_lo.to_numpy() * np.fmin(M['fo_o_dn'], 0))),
        'open_post': ('동시호가 기준 · 코스피 시가 × 09:10판 "시가 기준" 중간값 × 배율', kto(Kt.b_ho.to_numpy() * np.fmax(M['post_o_up'], 0)), kto(Kt.b_lo.to_numpy() * np.fmin(M['post_o_dn'], 0))),
        'open_only': ('참고 · 시가 그대로', kg.copy(), kg.copy()),
    }
    ACT = {'k200': (up_c, dn_c), 'kospi': (Kt.kh.to_numpy(float), Kt.kl.to_numpy(float))}
    res = {}
    last = idx[-2] if len(idx) > 1 else idx[-1]; yr = (pd.Timestamp(last) - pd.Timedelta(days=365)).strftime('%Y-%m-%d')
    for ix, MM in (('k200', meth), ('kospi', kmeth)):
        ah, al = ACT[ix]; res[ix] = {}
        for sname, since, until in SEGS:
            since = since or yr; until = until or '9999'
            ok = np.array([isinstance(t, str) and since <= t <= until for t in tgt.values]) & ~np.isnan(ah) & ~np.isnan(al)
            for v in MM.values(): ok &= ~np.isnan(v[1]) & ~np.isnan(v[2])
            seg = {}
            for k, (lab, ph, pl) in MM.items():
                sh, sl = score(ph[ok], ah[ok]), score(pl[ok], al[ok]); sh['out'] = float(100 * (ah[ok] > ph[ok]).mean()); sl['out'] = float(100 * (al[ok] < pl[ok]).mean())
                seg[k] = dict(label=lab, hi=sh, lo=sl, mae=(sh['mae'] + sl['mae']) / 2, in03=(sh['in03'] + sl['in03']) / 2, in05=(sh['in05'] + sl['in05']) / 2)
            ref = 'post_seen'; e_ref = (np.abs(MM[ref][1][ok] - ah[ok]) + np.abs(MM[ref][2][ok] - al[ok])) / 2
            for k in MM:
                e = (np.abs(MM[k][1][ok] - ah[ok]) + np.abs(MM[k][2][ok] - al[ok])) / 2; seg[k]['imp_vs_seen'] = float(100 * (1 - e.mean() / e_ref.mean())); seg[k]['p_vs_seen'] = boot_p(e - e_ref) if k != ref else None
                e9 = (np.abs(MM['fo_seen'][1][ok] - ah[ok]) + np.abs(MM['fo_seen'][2][ok] - al[ok])) / 2; seg[k]['imp_vs_0900'] = float(100 * (1 - e.mean() / e9.mean())); seg[k]['p_vs_0900'] = boot_p(e - e9) if k != 'fo_seen' else None
            res[ix][sname] = dict(since=since, to=str(tgt.values[np.where(ok)[0][-1]]), n=int(ok.sum()), methods=seg)
    V = dict(built=datetime.now(KST).strftime('%Y-%m-%d %H:%M KST'), rule='걷기 전진(그날 전 자료로만 맞춤, 750일 뒤부터 21일마다 다시 맞춤). 값 = 전날 종가 대비 %. 적중 = 예상 중간값과 실제 고가(저가)의 차이가 ±0.3%p·±0.5%p 안. 개선율·p 는 "09:10판(9시 5분 뒤 지금 화면)"·"9시 화면(08:50판 + 시가)" 대비(고점·저점 평균 오차, 20일 블록 부트스트랩).', res=res)
    json.dump(V, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    for ix in res:
        for sname, r in res[ix].items():
            print(f'\n== {ix} · {sname} ({r["since"]} ~ {r["to"]}, {r["n"]}일)')
            for k, m in r['methods'].items():
                print(f"  {k:10s} 고 {m['hi']['mae']:.3f} 저 {m['lo']['mae']:.3f} 평균 {m['mae']:.3f} · ±0.3 {m['in03']:.1f}% ±0.5 {m['in05']:.1f}% · 바깥 고 {m['hi']['out']:.0f}% 저 {m['lo']['out']:.0f}% · 09:10판 대비 {m['imp_vs_seen']:+.1f}% p {m['p_vs_seen']} · 9시 화면 대비 {m['imp_vs_0900']:+.1f}% p {m['p_vs_0900']}")


if __name__ == '__main__': main()

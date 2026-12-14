# 통합 결론 — 하루 움직임 예측 그래프의 계산·채점(2026-12-14 사용자 요청 "하루 움직임을 예측하는 그래프를 만들고 실제와 비교되도록, 평가하고 분석")
#   고른 것: 코스피200만 · 장중 계속 갱신(장 전 선은 고정해 채점) · 경로 한 줄 + 80% 범위 + 시나리오 3개 · 평가 4가지 · 통합 결론의 장중 그래프에 겹치기
# 무엇을 하나
#   ① 장 전 고정 선 = 장중 도달 확률의 '예측 그래프' 판(06:50판·08:10판, reach/path.py)을 그대로 쓴다(같은 모형을 두 번 만들지 않음). 여기서는 걷기 전진 예측을 다시 받아 네 가지로 채점한다.
#   ② 장중 갱신 = 5분 격자의 모든 시각(09:00~15:25)에서 '지금 값에서 남은 구간'을 다시 그리는 식. 가운데 선 후보 3개(지금 값에서 평평 / 평소 쏠림 / 지금까지의 등락으로 기울임)를
#      걷기 전진으로 비교해, 평평한 선보다 3% 이상·p<0.05 로 나은 것만 쓴다(장중 도달 확률의 통과 기준과 같음). 폭 = 20일 변동·오늘 지금까지의 폭·시가 갭으로 맞춘 원뿔.
#   ③ 시나리오 3개 = 종가가 전 종가보다 +0.5% 이상 / 그 사이 / −0.5% 이하. 확률은 종가 예측 분포에서, 선은 그 경우의 평균 종가까지의 길.
#   ④ 고점·저점 시각 = 장 전에는 규칙 후보를 비교해 나은 것, 장중에는 '지금까지의 고점(저점)이 끝까지 갈 확률'.
#   ⑤ 채점 = 시간대별 방향 적중 · 경로 평균 오차(전 종가 그대로·과거 평균 모양과 비교) · 고점·저점 시각 오차 · 80% 범위 포함률. 걷기 전진(처음 100일 뒤 5일씩).
#   ⑥ 실제 기록 = 그날 전에 저장돼 있던 식·판으로 그날을 채점해 verdict/data/daypath_log.csv 에 쌓는다(사후 계산과 구분).
#   python verdict/daypath.py --bars _bars/bars --deriv _deriv/deriv/data        (GitHub reach-bars, 평일 16:35 — 예측 그래프 학습 바로 뒤)
import argparse, csv, glob, json, math, os, sys, warnings
from datetime import datetime, timedelta, timezone
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
warnings.filterwarnings('ignore'); KST = timezone(timedelta(hours=9))
OUT = os.path.join(ROOT, 'docs', 'verdict', 'data', 'daypath.json'); LOG = os.path.join(ROOT, 'verdict', 'data', 'daypath_log.csv'); PLOG = os.path.join(ROOT, 'docs', 'reach', 'data', 'path_log')
START, STEP, THR, KEEP = 100, 5, 0.5, 30
CK = ['0900', '1000', '1130', '1300', '1430', '1530']                       # 시간대 경계
TAUS = ['0900', '0930', '1000', '1030', '1100', '1130', '1200', '1300', '1400', '1430', '1500']   # 장중 갱신을 채점하는 시각
ncdf = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
mins = lambda t: int(t[:2]) * 60 + int(t[2:])
r3 = lambda x: None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), 3)


def Wprof(Y):
    v = np.nanmean(np.diff(Y, axis=1) ** 2, 0); W = np.r_[0, np.cumsum(v)]; return W / W[-1]


class Live:
    """지금 값에서 남은 구간: 폭 s = max(b·[1, 20일 변동, 지금까지의 폭, |시가 갭|], 바닥), t 시각의 폭 = s·sqrt((W_t − W_i)/(1 − W_i)), 분위 = 표준화 잔차의 10·90%"""
    def fit(self, Y, park):
        n, m = Y.shape; self.W = Wprof(Y); self.tau = []; self.drift = np.zeros((m - 1, m)); self.b2 = np.zeros((m - 1, m, 3))
        for i in range(m - 1):
            h = np.sqrt((self.W[i + 1:] - self.W[i]) / (1 - self.W[i])); D = Y[:, i + 1:] - Y[:, [i]]; vv = h > 1e-4   # 15:20~15:30 은 동시호가라 5분 값이 멈춰 있다 — 폭이 0 인 시각은 맞출 때 뺀다
            Dv, h = D[:, vv], np.where(vv, h, 1.0); hv_ = h[vv]
            u = np.abs(Dv / hv_).mean(1); X = self.X(Y, park, i); b = np.linalg.lstsq(X, u, rcond=None)[0]; fl = 0.3 * float(np.median(u))
            s = np.maximum(X @ b, fl); z = np.quantile(Dv / (s[:, None] * hv_), [0.1, 0.9])
            hi, lo = Y.argmax(1), Y.argmin(1); run_h, run_l = Y[:, :i + 1].argmax(1), Y[:, :i + 1].argmin(1)
            nh, nl = hi[hi > i], lo[lo > i]
            dq = lambda v: (np.quantile(v, np.arange(0.1, 0.95, 0.1)) if len(v) >= 5 else np.linspace(i + 1, m - 1, 9))   # 새 고점(저점)이 나올 때 그 시각의 10~90% 분위
            self.tau.append(dict(b=b, fl=fl, z=z, hi_new=dq(nh), lo_new=dq(nl),
                                 p_hi=float((hi <= i).mean()), p_lo=float((lo <= i).mean())))
            self.drift[i, i + 1:] = D.mean(0)                                                   # 후보 M1: 평소 쏠림
            X2 = np.c_[np.ones(n), Y[:, i], Y[:, i] - Y[:, 0]]; self.b2[i, i + 1:] = np.linalg.lstsq(X2, D, rcond=None)[0].T   # 후보 M2: 지금까지의 등락으로 기울임
        return self

    @staticmethod
    def X(Y, park, i):
        rng = Y[:, :i + 1].max(1) - Y[:, :i + 1].min(1); return np.c_[np.ones(len(Y)), park, rng, np.abs(Y[:, 0])]

    def cone(self, Y, park, i):
        """(날, 남은 시각, [10%, 50%, 90%]) — 가운데 = 지금 값(평평)"""
        t = self.tau[i]; s = np.maximum(self.X(Y, park, i) @ t['b'], t['fl']); h = np.sqrt((self.W[i + 1:] - self.W[i]) / (1 - self.W[i]))
        w = s[:, None] * h[None, :]; c = Y[:, [i]]; return np.stack([c + w * t['z'][0], c + 0 * w, c + w * t['z'][1]], 2), s


def t_pred(stay, run_ix, newq, i, m):
    """고점(저점) 시각의 예측 = 예측 분포의 가운데: '지금까지의 것이 끝까지 간다' 확률이 반을 넘으면 그 시각, 아니면 새로 나올 시각 분포의 (0.5 − 확률)/(1 − 확률) 분위"""
    if stay >= 0.5: return int(run_ix)
    u = (0.5 - stay) / (1 - stay); return int(round(float(np.interp(u, np.r_[0, np.arange(0.1, 0.95, 0.1), 1], np.r_[i + 1, newq, m - 1]))))


def scen_p(q10, q50, q90, thr=THR):
    """종가 분포(두 쪽 정규)에서 상승(≥+thr)·보합·하락(≤−thr) 확률"""
    su, sd = max(q90 - q50, 1e-6) / 1.2816, max(q50 - q10, 1e-6) / 1.2816; F = lambda x: ncdf((x - q50) / (su if x >= q50 else sd))
    return np.array([1 - F(thr), F(thr) - F(-thr), F(-thr)])


def bucket(c, thr=THR): return 0 if c >= thr else (2 if c <= -thr else 1)


def boot_p(d, B=1000, L=10, seed=7):
    """블록 부트스트랩: 평균 차이(d = 후보 − 기준)가 0 이상일 확률"""
    rng = np.random.default_rng(seed); n = len(d); k = int(np.ceil(n / L)); out = np.empty(B)
    for b in range(B): st = rng.integers(0, n, k); out[b] = d[(st[:, None] + np.arange(L)[None, :]).ravel() % n][:n].mean()
    return float((out >= 0).mean())


def frozen_scores(q, y, ts, hl_rule, hist=(3, 3)):
    """하루치: q (시각, 3), y (시각)"""
    m = len(ts); ix = [ts.index(t) for t in CK]; q50 = q[:, 1]; o = dict(mae=float(np.abs(y - q50).mean()), mae_zero=float(np.abs(y).mean()), cover=float(((y >= q[:, 0]) & (y <= q[:, 2])).mean()))
    o['seg'] = [(int(np.sign(q50[b] - q50[a]) == np.sign(y[b] - y[a])) if abs(q50[b] - q50[a]) >= 0.05 else None) for a, b in zip(ix[:-1], ix[1:])]
    o['lvl'] = [(int(np.sign(q50[a]) == np.sign(y[a])) if abs(q50[a]) >= 0.1 else None) for a in ix]
    ph, pl = hl_rule(q50, hist); o['hi_err'] = 5 * abs(ph - int(y.argmax())); o['lo_err'] = 5 * abs(pl - int(y.argmin())); o['hi_pred'], o['lo_pred'] = int(ph), int(pl)
    return o


RULES = {
    'first': lambda q50, h: (3, 3),                                                               # 늘 09:15(가장 흔한 첫 30분 칸 가운데)
    'median': lambda q50, h: h,                                                                # 그날 전까지 고점·저점 시각의 가운데 값
    'path': lambda q50, h: (int(np.argmax(q50)), int(np.argmin(q50))),                            # 예측 선의 가장 높은·낮은 시각
    'open_close': lambda q50, h: ((len(q50) - 1, 0) if q50[-1] - q50[0] >= 0 else (0, len(q50) - 1)),   # 선이 오르면 저점 = 시가·고점 = 종가, 내리면 반대
    'mix': lambda q50, h: ((len(q50) - 1, 3) if q50[-1] - q50[0] >= 0.1 else ((3, len(q50) - 1) if q50[-1] - q50[0] <= -0.1 else (3, 3))),
}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--bars', required=True); ap.add_argument('--deriv', required=True); ap.add_argument('--table'); ap.add_argument('--no-log', action='store_true'); a = ap.parse_args()
    from reach import path as RP
    if a.table and os.path.exists(a.table): P = pd.read_pickle(a.table); D = None
    else:
        from reach.model import load
        D = load(a.deriv); P = RP.build(a.bars, D)
    ts = RP.G['S']['reg']; m = len(ts); cols = ['S' + t for t in ts]; ok = P[cols].notna().all(1) & P['park'].notna(); Pv = P[ok]; Y = Pv[cols].to_numpy(float); park = Pv['park'].to_numpy(float); dates = list(Pv.index); n = len(Y)
    print('하루 경로 표', dates[0], '~', dates[-1], n, '일', flush=True)
    old = None
    try: old = json.load(open(OUT, encoding='utf-8'))
    except Exception: pass

    # ---- ① 장 전 고정 선(06:50판·08:10판) 걷기 전진 — reach/path.py 의 식 그대로, 방향을 쓰는 판만(통과한 판)
    # 2026-12-14 "하루치의 예측을 미리 하고 실제와 비교": 전날 저녁 판(16:20·20:10)도 함께 채점한다. 방향 자료가 통과하지 못해 '폭만' 그리는 판은 발행되는 그대로(폭만) 채점
    FQ = {}; LABS = (('eve', '전날 16:20판'), ('b2010', '전날 20:10판'), ('pre', '06:50판'), ('b0810', '08:10판'))
    try: pm = json.load(open(os.path.join(ROOT, 'reach', 'out', 'path_params.json'), encoding='utf-8'))['models']
    except Exception: pm = {}
    for key, _ in LABS:
        base = (pm.get(f'{key}|S|reg') or {}).get('use', '폭만' if key in ('eve', 'b2010') else '') == '폭만'
        Q, Yf = RP.walk(P, key, 'S', 'reg', ts, base=base); FQ[key] = (base, Q)
    def fq(key, d): Q = FQ[key][1][P.index.get_loc(d)]; return None if np.isnan(Q).any() else Q
    cal = {key: RP.calib(FQ[key][1], P[cols].to_numpy(float)) for key in FQ}                   # 띠 보정 배수(발행할 때 곱하는 값)

    # ---- ② 장중 갱신: 걷기 전진
    tix = [ts.index(t) for t in TAUS]; ev = {i: dict(m0=[], m1=[], m2=[], fz=[], cov=[], sc_b=[], sc_base=[], sc_top=[], sc_top_base=[], hi=[], hi_run=[], lo=[], lo_run=[], bh=[], bh_base=[], d=[], kr=[]) for i in tix}
    scen_cnt = np.ones(3)                                                                      # 기준(그날 전까지의 빈도)
    for st in range(START, n, STEP):
        tr = slice(0, st); te = range(st, min(st + STEP, n)); L = Live().fit(Y[tr], park[tr]); base_p = np.bincount([bucket(c) for c in Y[tr, -1]], minlength=3) + 1.0; base_p /= base_p.sum()
        for i in tix:
            C, s = L.cone(Y[list(te)], park[list(te)], i); T = L.tau[i]
            for k, r in enumerate(te):
                y = Y[r]; rem = y[i + 1:]; e = ev[i]; e['d'].append(dates[r])
                e['m0'].append(np.abs(rem - y[i]).mean()); e['m1'].append(np.abs(rem - y[i] - L.drift[i, i + 1:]).mean())
                e['m2'].append(np.abs(rem - y[i] - (L.b2[i, i + 1:] @ np.array([1, y[i], y[i] - y[0]]))).mean())
                f = fq('b0810', dates[r]); e['fz'].append(np.abs(rem - f[i + 1:, 1]).mean() if f is not None else np.nan)
                e['cov'].append(((rem >= C[k, :, 0]) & (rem <= C[k, :, 2])).mean()); e['kr'].extend(np.maximum((rem - y[i]) / np.maximum(C[k, :, 2] - y[i], 1e-6), (y[i] - rem) / np.maximum(y[i] - C[k, :, 0], 1e-6)).tolist())
                p = scen_p(C[k, -1, 0], C[k, -1, 1], C[k, -1, 2]); bk = bucket(y[-1]); oh = np.eye(3)[bk]
                e['sc_b'].append(((p - oh) ** 2).sum()); e['sc_base'].append(((base_p - oh) ** 2).sum()); e['sc_top'].append(int(p.argmax() == bk)); e['sc_top_base'].append(int(base_p.argmax() == bk))
                for side, ext, arg, z, key_new in (('hi', y[:i + 1].max(), int(y[:i + 1].argmax()), T['z'][1], 'hi_new'), ('lo', y[:i + 1].min(), int(y[:i + 1].argmin()), -T['z'][0], 'lo_new')):
                    sd = max(s[k] * max(z, 1e-6) / 1.2816, 1e-6); stay = 2 * ncdf(abs(ext - y[i]) / sd) - 1
                    act = int(y.argmax() if side == 'hi' else y.argmin()); pred = t_pred(stay, arg, T[key_new], i, m)
                    e[side].append(5 * abs(pred - act)); e[side + '_run'].append(5 * abs(arg - act))
                    if side == 'hi': e['bh'].append((stay - (act <= i)) ** 2); e['bh_base'].append((T['p_hi'] - (act <= i)) ** 2)
    live_eval = []; gate = {}; kcal = {}
    for i in tix:
        e = ev[i]; A = {k: np.array(v, float) for k, v in e.items() if k != 'd'}; kcal[i] = float(min(1.6, max(0.8, np.quantile(A['kr'], 0.8)))); row = dict(tau=ts[i], k=r3(kcal[i]), n=len(e['d']), mae_flat=r3(A['m0'].mean()), mae_drift=r3(A['m1'].mean()), mae_tilt=r3(A['m2'].mean()), mae_frozen=r3(np.nanmean(A['fz'])),
                 cover=r3(100 * A['cov'].mean()), scen_brier=r3(A['sc_b'].mean()), scen_brier_base=r3(A['sc_base'].mean()), scen_top=r3(100 * A['sc_top'].mean()), scen_top_base=r3(100 * A['sc_top_base'].mean()),
                 hi_err=r3(A['hi'].mean()), hi_err_run=r3(A['hi_run'].mean()), lo_err=r3(A['lo'].mean()), lo_err_run=r3(A['lo_run'].mean()), stay_brier=r3(A['bh'].mean()), stay_brier_base=r3(A['bh_base'].mean()))
        for nm in ('m1', 'm2'):
            imp = 100 * (1 - A[nm].mean() / A['m0'].mean()); p = boot_p(A[nm] - A['m0']); row['imp_' + ('drift' if nm == 'm1' else 'tilt')] = r3(imp); row['p_' + ('drift' if nm == 'm1' else 'tilt')] = r3(p); gate.setdefault(nm, []).append((imp, p))
        live_eval.append(row)
    passed = {nm: bool(np.mean([x[0] for x in v]) >= 3 and np.mean([x[1] for x in v]) < 0.05) for nm, v in gate.items()}
    center = 'tilt' if passed.get('m2') else ('drift' if passed.get('m1') else 'flat')
    print('장중 가운데 선 후보: 평소 쏠림', [round(x[0], 1) for x in gate['m1']], '· 기울임', [round(x[0], 1) for x in gate['m2']], '→ 쓰는 것:', center, flush=True)

    # ---- ③ 장 전 고정 선 채점 + 고점·저점 시각 규칙 고르기 + 시나리오
    test_days = [d for d in dates if fq('b0810', d) is not None and fq('pre', d) is not None]
    frozen_eval = []; day_rows = {}; hist_mae = {}
    for d in test_days:                                                                        # 과거 평균 모양(그날 전까지의 평균 경로)
        r = dates.index(d); hist_mae[d] = float(np.abs(Y[r] - Y[:r].mean(0)).mean())
    rule_err = {key: {nm: [] for nm in RULES} for key in FQ}
    for key in FQ:
        for d in test_days:
            y = Y[dates.index(d)]; q = fq(key, d)
            if q is None: continue
            r = dates.index(d); hist = (int(np.median(Y[:r].argmax(1))), int(np.median(Y[:r].argmin(1))))
            for nm, fn in RULES.items(): ph, pl = fn(q[:, 1], hist); rule_err[key][nm].append(5 * (abs(ph - int(y.argmax())) + abs(pl - int(y.argmin()))) / 2)
    best_rule = min(RULES, key=lambda nm: np.mean(rule_err['b0810'][nm]))                       # 규칙은 08:10판 기준으로 하나만 고른다(네 후보를 같은 날들에서 비교 — 고른 뒤의 오차는 조금 좋게 보일 수 있음)
    sc_cnt = None
    for key, lab in LABS:
        S = []; sb, sbb, stp, stb = [], [], [], []; kd = [d for d in test_days if fq(key, d) is not None]
        for d in kd:
            r = dates.index(d); y = Y[r]; q = fq(key, d).copy(); k_ = cal[key]; q[:, 0] = q[:, 1] - k_ * (q[:, 1] - q[:, 0]); q[:, 2] = q[:, 1] + k_ * (q[:, 2] - q[:, 1])
            s = frozen_scores(q, y, ts, RULES[best_rule], (int(np.median(Y[:r].argmax(1))), int(np.median(Y[:r].argmin(1))))); s['cover_raw'] = float(((y >= fq(key, d)[:, 0]) & (y <= fq(key, d)[:, 2])).mean()); S.append(s)
            base_p = np.bincount([bucket(c) for c in Y[:r, -1]], minlength=3) + 1.0; base_p /= base_p.sum(); p = scen_p(*q[-1]); bk = bucket(y[-1]); oh = np.eye(3)[bk]
            sb.append(((p - oh) ** 2).sum()); sbb.append(((base_p - oh) ** 2).sum()); stp.append(int(p.argmax() == bk)); stb.append(int(base_p.argmax() == bk))
            if key == 'b0810': day_rows[d] = (q, s)
        agg = lambda f: float(np.mean([f(s) for s in S])); hit = lambda k, j: [s[k][j] for s in S if s[k][j] is not None]
        mae = agg(lambda s: s['mae']); mz = agg(lambda s: s['mae_zero']); mh = float(np.mean([hist_mae[d] for d in kd]))
        frozen_eval.append(dict(key=key, label=lab, use='폭만(방향 자료가 통과하지 못함)' if FQ[key][0] else '방향+폭', n=len(S), mae=r3(mae), mae_zero=r3(mz), mae_hist=r3(mh), imp_zero=r3(100 * (1 - mae / mz)), p_zero=r3(boot_p(np.array([s['mae'] - s['mae_zero'] for s in S]))),
                                cover=r3(100 * agg(lambda s: s['cover'])), cover_raw=r3(100 * agg(lambda s: s['cover_raw'])), cal=cal[key],
                                seg=[dict(seg=f'{CK[j][:2]}:{CK[j][2:]}~{CK[j + 1][:2]}:{CK[j + 1][2:]}', hit=r3(100 * np.mean(hit('seg', j))) if hit('seg', j) else None, n=len(hit('seg', j))) for j in range(len(CK) - 1)],
                                lvl=[dict(t=f'{CK[j][:2]}:{CK[j][2:]}', hit=r3(100 * np.mean(hit('lvl', j))) if hit('lvl', j) else None, n=len(hit('lvl', j))) for j in range(len(CK))],
                                hi_err=r3(agg(lambda s: s['hi_err'])), lo_err=r3(agg(lambda s: s['lo_err'])), hi_in30=r3(100 * agg(lambda s: s['hi_err'] <= 30)), lo_in30=r3(100 * agg(lambda s: s['lo_err'] <= 30)),
                                rules={nm: r3(np.mean(v)) for nm, v in rule_err[key].items()},
                                scen_brier=r3(np.mean(sb)), scen_brier_base=r3(np.mean(sbb)), scen_top=r3(100 * np.mean(stp)), scen_top_base=r3(100 * np.mean(stb))))
    yact = np.array([Y[dates.index(d)] for d in test_days]); act_hi = yact.argmax(1); act_lo = yact.argmin(1)

    # ---- ④ 전체 자료로 맞춘 최종 식(내일부터 화면이 쓰는 값)
    L = Live().fit(Y, park); bk_all = np.bincount([bucket(c) for c in Y[:, -1]], minlength=3) / n
    live = dict(center=center, grid=ts, W=[round(float(x), 5) for x in L.W], thr=THR,
                tau=[dict(b=[round(float(x), 5) for x in t['b']], fl=round(t['fl'], 4), z=[round(float(x), 4) for x in t['z']], k=round(float(np.interp(i, sorted(kcal), [kcal[x] for x in sorted(kcal)])), 3), hi_new=[round(float(x), 1) for x in t['hi_new']], lo_new=[round(float(x), 1) for x in t['lo_new']]) for i, t in enumerate(L.tau)])
    if center == 'drift': live['drift'] = [[round(float(x), 4) for x in L.drift[i, i + 1:]] for i in range(m - 1)]
    if center == 'tilt': live['tilt'] = [[[round(float(x), 5) for x in r] for r in L.b2[i, i + 1:]] for i in range(m - 1)]
    nxt = None
    if D is not None and 'park20' in D.columns:
        last = D.dropna(subset=['c', 'park20']).iloc[-1]; nxt = dict(base_date=str(last.name), S_c=float(last['c']), park=round(float(last['park20']), 4))

    # ---- ⑤ 실제 기록: 그날 전에 저장돼 있던 판(장중 도달 확률의 기록)·식(어제까지의 daypath.json)으로 그날을 채점
    logged = {}
    if os.path.exists(LOG):
        for r in csv.DictReader(open(LOG, encoding='utf-8')): logged[(r['date'], r['what'])] = r
    add = 0
    for f in sorted(glob.glob(os.path.join(PLOG, '*.json'))):
        try: j = json.load(open(f, encoding='utf-8'))
        except Exception: continue
        d = j.get('for_date')
        if j.get('src') != '기록' or d not in dates: continue
        y = Y[dates.index(d)]
        for an in j.get('anchors') or []:
            if an.get('key') not in ('eve', 'b2010', 'pre', 'b0810') or (d, an['key']) in logged: continue
            sg = next((s for s in an.get('S') or [] if s.get('seg') == 'reg' and s.get('t') == ts), None)
            if not sg: continue
            q = np.c_[sg['q10'], sg['q50'], sg['q90']].astype(float); s = frozen_scores(q, y, ts, RULES[(old or {}).get('hl_rule') or best_rule], tuple((old or {}).get('hl_hist') or (3, 3))); sh = [x for x in s['seg'] if x is not None]
            logged[(d, an['key'])] = dict(date=d, what=an['key'], src='기록(그날 장 전에 발행된 판)', mae=round(s['mae'], 3), mae_zero=round(s['mae_zero'], 3), cover=round(100 * s['cover'], 1), hi_err=s['hi_err'], lo_err=s['lo_err'], seg_hit=sum(sh), seg_n=len(sh), fitted=an.get('asof') or ''); add += 1
    if old and old.get('live') and old.get('meta', {}).get('data'):
        ol = old['live']; last_fit = old['meta']['data'][1]; W = np.array(ol['W'])
        for d in dates:
            if d <= last_fit: continue
            r = dates.index(d); y = Y[r]
            for t0 in ('1000', '1300'):
                if (d, 'live' + t0) in logged: continue
                i = ts.index(t0); T = ol['tau'][i]; x = np.array([1, park[r], y[:i + 1].max() - y[:i + 1].min(), abs(y[0])]); s = max(float(x @ np.array(T['b'])), T['fl']); h = np.sqrt((W[i + 1:] - W[i]) / (1 - W[i])); rem = y[i + 1:]
                kk = T.get('k', 1.0); lo_, hi_ = y[i] + kk * s * h * T['z'][0], y[i] + kk * s * h * T['z'][1]
                logged[(d, 'live' + t0)] = dict(date=d, what='live' + t0, src='기록(전날까지 맞춘 식)', mae=round(float(np.abs(rem - y[i]).mean()), 3), mae_zero='', cover=round(100 * float(((rem >= lo_) & (rem <= hi_)).mean()), 1), hi_err='', lo_err='', seg_hit='', seg_n='', fitted=last_fit); add += 1
    if add and not a.no_log:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, 'w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=['date', 'what', 'src', 'mae', 'mae_zero', 'cover', 'hi_err', 'lo_err', 'seg_hit', 'seg_n', 'fitted']); w.writeheader()
            for k in sorted(logged): w.writerow(logged[k])
    rec = {}
    for (d, what), r in logged.items(): rec.setdefault(what, []).append(r)
    record = [dict(what=k, n=len(v), mae=r3(np.mean([float(x['mae']) for x in v])), cover=r3(np.mean([float(x['cover']) for x in v])), first=min(x['date'] for x in v), last=max(x['date'] for x in v)) for k, v in sorted(rec.items())]

    # ---- ⑥ 지난 날 넘겨보기(최근 30일): 실제 경로 + 08:10판 고정 선(걷기 전진 재계산) + 그날 점수
    days = []
    for d in test_days[-KEEP:]:
        r = dates.index(d); q, s = day_rows[d]; sh = [x for x in s['seg'] if x is not None]
        days.append(dict(date=d, park=round(float(park[r]), 4), y=[round(float(x), 2) for x in Y[r]], q10=[round(float(x), 2) for x in q[:, 0]], q50=[round(float(x), 2) for x in q[:, 1]], q90=[round(float(x), 2) for x in q[:, 2]],
                         mae=round(s['mae'], 2), mae_zero=round(s['mae_zero'], 2), cover=round(100 * s['cover']), hi_err=s['hi_err'], lo_err=s['lo_err'], hi_pred=s['hi_pred'], lo_pred=s['lo_pred'], seg_hit=sum(sh), seg_n=len(sh), src='재계산(걷기 전진)'))
    V = dict(meta=dict(built=datetime.now(KST).strftime('%Y-%m-%d %H:%M KST'), data=[dates[0], dates[-1]], n=n, n_test=len(test_days), test=[test_days[0], test_days[-1]],
                       grade='관찰 등급 — 1분봉 이력이 약 1년뿐',
                       rule='걷기 전진(처음 100일 뒤 5일씩 다시 맞춤). 값은 전 종가 대비 %, 5분 간격(09:00~15:30). 고점·저점 시각은 5분 간격 값 기준. 방향 적중은 예측 선이 그 구간에서 0.05%p 이상 움직인다고 본 날만 셈.'),
             live=live, next=nxt, hl_rule=best_rule, hl_hist=[int(np.median(Y.argmax(1))), int(np.median(Y.argmin(1)))], center_gate=dict(drift=dict(imp=r3(np.mean([x[0] for x in gate['m1']])), p=r3(np.mean([x[1] for x in gate['m1']])), passed=passed['m1']),
                                                                    tilt=dict(imp=r3(np.mean([x[0] for x in gate['m2']])), p=r3(np.mean([x[1] for x in gate['m2']])), passed=passed['m2'])),
             eval=dict(frozen=frozen_eval, live=live_eval, base_scen=[round(float(x), 3) for x in bk_all],
                       hl_actual=dict(hi_first30=r3(100 * (act_hi <= 5).mean()), lo_first30=r3(100 * (act_lo <= 5).mean()), hi_last30=r3(100 * (act_hi >= m - 7).mean()), lo_last30=r3(100 * (act_lo >= m - 7).mean()))),
             record=record, days=days)
    def clean(o):                                                                              # NaN·무한대는 화면이 읽지 못한다 → 빈 값
        if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)): return [clean(v) for v in o]
        if isinstance(o, (float, np.floating)): return float(o) if np.isfinite(o) else None
        if isinstance(o, np.integer): return int(o)
        return o
    os.makedirs(os.path.dirname(OUT), exist_ok=True); json.dump(clean(V), open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    print('저장', OUT, os.path.getsize(OUT) // 1024, 'KB · 시험', len(test_days), '일 · 고점·저점 규칙', best_rule, '· 실제 기록 새로', add, flush=True)
    for fe in frozen_eval: print(' ', fe['label'], '오차', fe['mae'], '(전 종가 그대로', fe['mae_zero'], '· 과거 평균 모양', fe['mae_hist'], ') 포함률', fe['cover'], '시각 오차', fe['hi_err'], fe['lo_err'], '구간 방향', [(s['hit'], s['n']) for s in fe['seg']], flush=True)
    for le in live_eval: print(' ', le['tau'], '평평', le['mae_flat'], '쏠림', le['mae_drift'], '기울임', le['mae_tilt'], '고정선', le['mae_frozen'], '포함률', le['cover'], '시나리오', le['scen_top'], le['scen_top_base'], '시각', le['hi_err'], le['hi_err_run'], flush=True)


if __name__ == '__main__': main()

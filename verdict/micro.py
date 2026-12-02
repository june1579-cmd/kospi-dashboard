# 통합 결론 — 초·분 단위 판(1초·10초·1분 뒤 코스피200 현물 지수 방향, 10분 뒤 선물 방향)과 '오늘 종가 방향' 식의 검증.
# 자료: reach-bars 가지의 선물·KODEX 200 1분봉, intraday-flow 가지의 5초 기록(_tick.csv 1초 기록이 쌓이면 그것을 먼저 씀).
# 규칙(선물옵션 웹판과 같음): 보류 구간에서 기준선(50:50)을 이긴 판만 모형 값을 쓰고, 못 이기면 기준선을 적는다. 웹판은 여기서 낸 계수로 매초 다시 계산한다.
import glob, math, os, sys
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression

ncdf = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))


def ninv(p):
    lo, hi = -8.0, 8.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if ncdf(mid) < p: lo = mid
        else: hi = mid
    return (lo + hi) / 2


def feats(c, looks, H, W):
    """한 날의 가격 줄(고른 간격) → 특징 z(되돌아본 등락 ÷ 그 구간의 평소 폭), 결과 y(+1·0·−1)"""
    lc = np.log(c); n = len(lc); r = np.diff(lc, prepend=np.nan)
    s = pd.Series(r).rolling(W, min_periods=max(5, W // 3)).std().to_numpy()
    t0 = max(max(looks), max(5, W // 3)) + 1; idx = np.arange(t0, n - H)
    if len(idx) <= 0: return None
    with np.errstate(all='ignore'): X = np.column_stack([(lc[idx] - lc[idx - L]) / (s[idx] * math.sqrt(L)) for L in looks])
    y = np.sign(lc[idx + H] - lc[idx]); ok = np.isfinite(X).all(axis=1) & np.isfinite(y) & (s[idx] > 0)
    return X[ok], y[ok]


def fit(days, g, looks_s, H_s, W, rng, name):
    """days: {날짜: 고른 간격 g초의 가격 배열}. 앞 70% 날로 맞추고 뒤 30% 날에 채점."""
    looks = [max(1, L // g) for L in looks_s]; H = max(1, H_s // g); ds = sorted(days); out = {'name': name, 'H': H_s, 'g': g, 'looks': looks_s, 'W': W, 'days': len(ds), 'from': ds[0] if ds else None, 'to': ds[-1] if ds else None}
    F = {}
    for d in ds:
        f = feats(days[d], looks, H, W)
        if f is not None and len(f[1]) > 20: F[d] = f
    ds = sorted(F)
    if len(ds) < 4: out.update({'ok': False, 'verdict': f'자료 부족({len(ds)}일 — 4일 이상 필요)'}); return out
    k = max(1, int(round(len(ds) * 0.7))); k = min(k, len(ds) - 1); tr, te = ds[:k], ds[k:]
    cat = lambda dd: (np.vstack([F[d][0] for d in dd]), np.concatenate([F[d][1] for d in dd]))
    Xa, ya = cat(ds); Xtr, ytr = cat(tr); out['p_flat'] = round(float((ya == 0).mean()), 4)
    mv = ytr != 0
    if mv.sum() < 200: out.update({'ok': False, 'verdict': '자료 부족(움직인 사례 200 미만)'}); return out
    Xc = lambda X: np.clip(X, -6, 6)
    m = LogisticRegression(C=1.0, max_iter=200).fit(Xc(Xtr[mv]), (ytr[mv] > 0).astype(int)); base = float((ytr[mv] > 0).mean())
    dvals = []; hits = 0; nn = 0; bs = 0.0; bsb = 0.0; lastday = None
    for d in te:
        X, y = F[d]; mm = y != 0
        if mm.sum() == 0: continue
        p = m.predict_proba(Xc(X[mm]))[:, 1]; yy = (y[mm] > 0).astype(float)
        dd = (base - yy) ** 2 - (p - yy) ** 2; dvals.append(dd.mean()); h = int(((p > 0.5) == (yy > 0.5)).sum()); hits += h; nn += len(yy); bs += ((p - yy) ** 2).sum(); bsb += ((base - yy) ** 2).sum()
        lastday = {'date': d, 'n': int(len(yy)), 'acc': round(h / len(yy) * 100, 1)}
    dv = np.array(dvals); se = dv.std(ddof=1) / math.sqrt(len(dv)) if len(dv) > 1 else float('nan')
    t = float(dv.mean() / (1.645 * se)) if se and se > 0 else 0.0; bss = float(1 - bs / bsb) if bsb > 0 else 0.0
    ok = bss > 0 and t >= 1 and len(te) >= 2
    mf = LogisticRegression(C=1.0, max_iter=200).fit(Xc(Xa[ya != 0]), (ya[ya != 0] > 0).astype(int))      # 내보내는 계수는 전체 날로 다시 맞춘 것
    out.update({'ok': bool(ok), 'verdict': '통과' if ok else ('약함(기준선 사용)' if bss > 0 else '통과 못 함(기준선 사용)'), 'coef': [round(float(v), 5) for v in mf.coef_[0]], 'icpt': round(float(mf.intercept_[0]), 5),
                'n_train': int(mv.sum()), 'n_test': int(nn), 'days_test': len(te), 'acc': round(hits / max(nn, 1) * 100, 2), 'bss': round(bss * 100, 3), 't': round(t, 2), 'base_up': round(base * 100, 2), 'last_day': lastday})
    return out


def feats_ll(f, s, g, H):
    """선물이 현물 지수보다 먼저 움직이는 것을 쓴다. 특징 4개: ① 선물−현물 벌어짐(최근 10분 평균 대비, 표준화) ② 선물 5초 등락 ③ 선물 30초 등락 ④ 현물 5초 등락(②~④는 현물 5초 등락의 평소 폭으로 나눔)"""
    lf = np.log(f); ls = np.log(s); b = lf - ls; n = len(lf); W = 600 // g; mp = max(10, 200 // g); k5 = max(1, 5 // g); k30 = max(1, 30 // g)
    bm = pd.Series(b).rolling(W, min_periods=mp).mean().to_numpy(); bs = pd.Series(b).rolling(W, min_periods=mp).std().to_numpy()
    r5 = np.full(n, np.nan); r5[k5:] = ls[k5:] - ls[:-k5]; rs = pd.Series(r5).rolling(W, min_periods=mp).std().to_numpy()
    idx = np.arange(W // 4 + k30, n - H)
    if len(idx) <= 0: return None
    with np.errstate(all='ignore'):
        X = np.column_stack([(b[idx] - bm[idx]) / bs[idx], (lf[idx] - lf[idx - k5]) / rs[idx], (lf[idx] - lf[idx - k30]) / (rs[idx] * math.sqrt(6)), (ls[idx] - ls[idx - k5]) / rs[idx]])
    y = np.sign(ls[idx + H] - ls[idx]); ok = np.isfinite(X).all(axis=1) & np.isfinite(y)
    return np.clip(X[ok], -6, 6), y[ok]


def fit_ll(days, g, H_s, name, min_days=4):
    """날마다 걷기 전진: 그 전 날들로만 맞추고 그 날에 채점(처음 한 날은 학습만). 통과 = 채점한 날 3일 이상 · 기준선(학습 구간 상승 비율)보다 Brier 가 낫고 날 단위 t ≥ 1"""
    H = max(1, H_s // g); out = {'name': name, 'H': H_s, 'g': g, 'kind': 'll', 'feat': ['선물−현물 벌어짐', '선물 5초 등락', '선물 30초 등락', '현물 5초 등락']}
    F = {}
    for d in sorted(days):
        f = feats_ll(days[d][0], days[d][1], g, H)
        if f is not None and (f[1] != 0).sum() > 100: F[d] = f
    ds = sorted(F); out.update({'days': len(ds), 'from': ds[0] if ds else None, 'to': ds[-1] if ds else None})
    if len(ds) < min_days: out.update({'ok': False, 'verdict': f'자료 부족({len(ds)}일 — {min_days}일 이상 필요)'}); return out
    cat = lambda dd: (np.vstack([F[d][0] for d in dd]), np.concatenate([F[d][1] for d in dd]))
    dv = []; hits = nn = 0; bs = bsb = 0.0; per = []
    for k in range(1, len(ds)):
        Xt, yt = cat(ds[:k]); mv = yt != 0; m = LogisticRegression(C=1.0, max_iter=300).fit(Xt[mv], (yt[mv] > 0).astype(int)); base = float((yt[mv] > 0).mean())
        X, y = F[ds[k]]; mm = y != 0; p = m.predict_proba(X[mm])[:, 1]; yy = (y[mm] > 0).astype(float)
        h = int(((p > .5) == (yy > .5)).sum()); hits += h; nn += len(yy); bs += ((p - yy) ** 2).sum(); bsb += ((base - yy) ** 2).sum(); dv.append(float(((base - yy) ** 2 - (p - yy) ** 2).mean()))
        per.append({'date': ds[k], 'n': int(len(yy)), 'acc': round(h / len(yy) * 100, 1), 'bss': round(float(1 - ((p - yy) ** 2).sum() / ((base - yy) ** 2).sum()) * 100, 2)})
    dv = np.array(dv); se = dv.std(ddof=1) / math.sqrt(len(dv)) if len(dv) > 1 else float('nan'); t = float(dv.mean() / (1.645 * se)) if se and se > 0 else 0.0
    bss = float(1 - bs / bsb) if bsb > 0 else 0.0; ok = bss > 0 and t >= 1 and len(dv) >= 3
    Xa, ya = cat(ds); mf = LogisticRegression(C=1.0, max_iter=300).fit(Xa[ya != 0], (ya[ya != 0] > 0).astype(int))
    out.update({'ok': bool(ok), 'verdict': '통과' if ok else ('약함(기준선 사용)' if bss > 0 else '통과 못 함(기준선 사용)'), 'coef': [round(float(v), 5) for v in mf.coef_[0]], 'icpt': round(float(mf.intercept_[0]), 5),
                'p_flat': round(float((ya == 0).mean()), 4), 'n_test': int(nn), 'days_test': len(dv), 'acc': round(hits / max(nn, 1) * 100, 2), 'bss': round(bss * 100, 3), 't': round(t, 2), 'base_up': round(float((ya[ya != 0] > 0).mean()) * 100, 2), 'per_day': per[-10:], 'last_day': per[-1]})
    return out


def grid(ts_sec, px, g, t0, t1, stale):
    """불규칙한 (초, 가격) → g초 간격 줄. 마지막 값이 stale 초보다 오래됐으면 빈칸."""
    T = np.arange(t0, t1 + 1, g); i = np.searchsorted(ts_sec, T, side='right') - 1; ok = i >= 0
    out = np.full(len(T), np.nan); out[ok] = px[i[ok]]; age = np.full(len(T), 1e9); age[ok] = T[ok] - ts_sec[i[ok]]; out[age > stale] = np.nan
    return out


def longest_run(c):
    """빈칸 없는 가장 긴 구간만 쓴다(빈칸을 이어 붙이면 가짜 움직임이 생긴다)"""
    ok = np.isfinite(c) & (c > 0); best = (0, 0); s = None
    for i, v in enumerate(np.append(ok, False)):
        if v and s is None: s = i
        elif not v and s is not None:
            if i - s > best[1] - best[0]: best = (s, i)
            s = None
    return c[best[0]:best[1]]


def run(bars_dir, flow_dir, seed, pday):
    rng = np.random.default_rng(seed); M = {'models': {}, 'notes': []}
    hms = lambda t: (int(t) // 10000) * 3600 + (int(t) // 100 % 100) * 60 + int(t) % 100
    # ----- 1분봉(선물): 1분·10분 뒤
    fut = None
    fs = sorted(glob.glob(os.path.join(bars_dir, 'bars', 'fut', '*.csv.gz'))) if bars_dir else []
    if fs:
        fut = pd.concat([pd.read_csv(p) for p in fs], ignore_index=True); days = {}
        for d, x in fut.groupby('date'):
            code = x.groupby('code').v.sum().idxmax(); x = x[(x.code == code) & (x.time >= 90000) & (x.time <= 152000)].sort_values('time')
            if len(x) < 300: continue
            ts = np.array([hms(t) for t in x.time]); c = grid(ts, x.c.to_numpy(float), 60, 9 * 3600, 15 * 3600 + 20 * 60, 300); c = longest_run(c)
            if len(c) > 300: days[d] = c
        M['models']['m600'] = fit(days, 60, [60, 300, 900], 600, 30, rng, '10분 뒤'); M['models']['m600'].update({'kind': 'mom', 'src': '선물 1분봉(되돌아본 1·5·15분 등락)', 'feat': ['1분 등락', '5분 등락', '15분 등락']})
        M['bars'] = {'days': len(days), 'from': min(days) if days else None, 'to': max(days) if days else None, 'src': 'reach-bars 가지 bars/fut(코스피200 선물 근월물 1분봉, 09:00~15:20)'}
    else: M['notes'].append('선물 1분봉을 읽지 못함 — 10분 뒤 판 확인 불가')
    # ----- 5초 기록·1초 기록(선물 + 현물 지수): 1초·10초·1분 뒤 현물 지수 방향
    if flow_dir:
        d5 = {}; d1 = {}; sec = lambda t: int(t[:2]) * 3600 + int(t[3:5]) * 60 + int(t[6:8])
        for p in sorted(glob.glob(os.path.join(flow_dir, 'flow', '*', '????-??-??.csv'))):
            try:
                x = pd.read_csv(p, usecols=['ts', 'fut', 'k200']); x = x[(x.fut > 0) & (x.k200 > 0)]; ts = np.array([sec(t) for t in x.ts])
                a0, a1 = 9 * 3600 + 15 * 60, 15 * 3600 + 20 * 60                                                   # 09:06~09:12 는 수집이 비어 09:15부터
                d5[os.path.basename(p)[:10]] = (grid(ts, x.fut.to_numpy(float), 5, a0, a1, 12), grid(ts, x.k200.to_numpy(float), 5, a0, a1, 12))
            except Exception as e: M['notes'].append(f'5초 기록 {os.path.basename(p)} 읽기 실패')
        for p in sorted(glob.glob(os.path.join(flow_dir, 'flow', '*', '*_tick.csv'))):
            try:
                x = pd.read_csv(p, usecols=['ts', 'fut', 'k200']); x = x[(x.fut > 0) & (x.k200 > 0)]; ts = np.array([sec(t) for t in x.ts])
                a0, a1 = 9 * 3600 + 2 * 60, 15 * 3600 + 20 * 60
                if len(x) > 3000: d1[os.path.basename(p)[:10]] = (grid(ts, x.fut.to_numpy(float), 1, a0, a1, 30), grid(ts, x.k200.to_numpy(float), 1, a0, a1, 30))
            except Exception as e: M['notes'].append(f'1초 기록 {os.path.basename(p)} 읽기 실패')
        use1 = len(d1) >= 4; src5 = '5초 기록(수급 수집 때 같이 적힌 선물·현물 시세)'; src1 = '1초 기록(_tick.csv — 실시간 체결, 2026-12-02 수집기에 추가)'
        for key, H, nm in (('m60', 60, '1분 뒤'), ('m10', 10, '10초 뒤')):
            M['models'][key] = fit_ll(d1 if use1 else d5, 1 if use1 else 5, H, nm); M['models'][key]['src'] = src1 if use1 else src5
        M['models']['m1'] = fit_ll(d1, 1, 1, '1초 뒤'); M['models']['m1']['src'] = src1 + (' — 쌓이는 중' if not use1 else '')
        if not M['models']['m1'].get('coef') and M['models']['m10'].get('coef'):
            M['models']['m1'].update({'borrow': 'm10', 'verdict': f"관찰 등급 — 1초 자료가 {len(d1)}일뿐이라 10초 판의 식을 빌려 씀(검증 전)"})
        M['ticks'] = {'days_5s': len(d5), 'days_1s': len(d1)}
    else: M['notes'].append('5초·1초 기록을 읽지 못함 — 1초·10초·1분 뒤 판 확인 불가')
    # ----- '오늘 종가 방향' 식 검증(KODEX 200 1분봉): P(종가 > 전날 종가 | 지금 가격, 남은 시간)
    es = sorted(glob.glob(os.path.join(bars_dir, 'bars', 'etf', '*.csv.gz'))) if bars_dir else []
    if es:
        e = pd.concat([pd.read_csv(p) for p in es], ignore_index=True); e = e[(e.time >= 90000) & (e.time <= 152000)]
        day = e.sort_values(['date', 'time']).groupby('date'); cl = day.c.last(); op = day.o.first(); dts = list(cl.index)
        c2c = np.log(cl / cl.shift(1)); intr = np.log(cl / op); phi = float(intr.var() / c2c.var()); sd = c2c.rolling(20, min_periods=15).std().shift(1)
        rows = []; byd = {d: x for d, x in e.groupby('date')}
        for cp, lab in ((91000, '09:10'), (100000, '10:00'), (113000, '11:30'), (130000, '13:00'), (143000, '14:30')):
            pr = []; yy = []; nv = []; p0 = []
            for i, d in enumerate(dts[1:], 1):
                s = sd.get(d); x = byd[d]; x = x[x.time <= cp]
                if s is None or not np.isfinite(s) or len(x) == 0: continue
                prev = cl.iloc[i - 1]; now = float(x.c.iloc[-1]); rem = max(1e-6, (15 * 60 + 20 - (cp // 10000 * 60 + cp // 100 % 100)) / 380.0)
                pd0 = min(0.98, max(0.02, pday.get(dts[i - 1], 0.5))); mu = s * ninv(pd0) * (phi * rem)
                pr.append(ncdf((math.log(now / prev) + mu) / (s * math.sqrt(phi * rem)))); yy.append(float(cl.iloc[i] > prev)); nv.append(float(now > prev)); p0.append(pd0)
            pr, yy, nv, p0 = map(np.array, (pr, yy, nv, p0))
            if len(yy) > 30: rows.append({'at': lab, 'n': int(len(yy)), 'acc': round(float(((pr > .5) == (yy > .5)).mean() * 100), 1), 'acc_prior': round(float(((p0 > .5) == (yy > .5)).mean() * 100), 1),
                                          'brier': round(float(((pr - yy) ** 2).mean()), 4), 'brier_prior': round(float(((p0 - yy) ** 2).mean()), 4)})
        M['close_formula'] = {'phi': round(phi, 3), 'rows': rows, 'src': f'KODEX 200 1분봉 {dts[0]}~{dts[-1]} · 종가는 15:19 봉(동시호가 전)', 'rule': 'P = Φ((ln(지금÷전날 종가) + μ남음) ÷ (σ일 × √(φ × 남은 장 비율))) — φ = 장중 분산 ÷ 종가 간 분산'}
    else: M['notes'].append("KODEX 200 1분봉을 읽지 못함 — '오늘 종가 방향' 식 검증 불가")
    try: M['preopen'] = preopen(bars_dir, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) if bars_dir else None
    except Exception as e: M['notes'].append(f'개장 전 식 실패 — {type(e).__name__}: {str(e)[:100]}')
    return M


def preopen(bars_dir, root):
    """개장 전 실시간 추론용 식(2026-12-02 사용자 요청): 그 시각의 값 x 로 오늘 코스피200 종가 등락(전날 종가 대비 %)을 본다 — 등락 = a + b·x, 남는 폭 s.
    · NXT 프리마켓 대형주 묶음 등락(08:05~08:50, 5분 칸)   · 개장 전 선물 등락(08:45~09:00, 전날 선물 종가 대비)
    검증: 처음 100일 뒤부터 5일씩 걷기 전진(그 전 날들로만 맞춤). 1분봉 이력이 약 1년이라 모두 관찰 등급."""
    out = {'N': [], 'F': None, 'notes': []}
    kf = pd.read_csv(os.path.join(root, 'docs', 'fo', 'data', 'kr_fut.csv'), usecols=['date', 'k200']).dropna(); dts = kf.date.tolist(); c = kf.k200.to_numpy(float)
    ret = {dts[i]: 100 * math.log(c[i] / c[i - 1]) for i in range(1, len(dts))}; prev = {dts[i]: dts[i - 1] for i in range(1, len(dts))}

    def fitone(xs, name):
        ds = sorted(d for d in xs if d in ret and np.isfinite(xs[d])); n = len(ds)
        if n < 120: return {'ok': False, 'n': n, 'verdict': f'자료 부족({n}일)'}
        X = np.array([xs[d] for d in ds]); Y = np.array([ret[d] for d in ds]); hit = base = tot = 0
        for k in range(100, n, 5):
            b, a = np.polyfit(X[:k], Y[:k], 1); te = slice(k, min(k + 5, n)); up = Y[:k].mean() > 0
            hit += int((((a + b * X[te]) > 0) == (Y[te] > 0)).sum()); base += int(((Y[te] > 0) == up).sum()); tot += len(Y[te])
        b, a = np.polyfit(X, Y, 1); sd = float(np.std(Y - (a + b * X), ddof=2))
        return {'ok': True, 'a': round(float(a), 4), 'b': round(float(b), 4), 's': round(sd, 4), 'n': n, 'n_test': tot, 'acc': round(hit / tot * 100, 1), 'acc_base': round(base / tot * 100, 1), 'from': ds[0], 'to': ds[-1]}

    try:
        sys.path.insert(0, root); from reach import intra
        W = intra.basket(); kc = intra.parts('krx_close'); kc = kc[kc.code.isin(W)]; kc['close'] = pd.to_numeric(kc['close'], errors='coerce')
        KC = {d: dict(zip(g.code, g.close)) for d, g in kc.groupby('date')}
        nxp = intra.rd_bars(os.path.join(bars_dir, 'bars'), 'nxp'); G = {d: g for d, g in nxp.groupby('date')}
        for until in ('080500', '081000', '081500', '082000', '082500', '083000', '083500', '084000', '084500', '085000'):
            xs = {}
            for d, g in G.items():
                k_ = KC.get(prev.get(d), {}); v = {}
                for code, x in g[g.time < until].groupby('code'):
                    if k_.get(code) and k_[code] > 0 and len(x): v[code] = 100 * (x.c.iloc[-1] / k_[code] - 1)
                xs[d] = intra.wavg(v, W)
            r = fitone(xs, until); r['until'] = until[:2] + ':' + until[2:4]; out['N'].append(r)
    except Exception as e: out['notes'].append(f'NXT 프리마켓 식 실패 — {type(e).__name__}: {str(e)[:100]}')
    try:
        F = pd.concat([pd.read_csv(p_, dtype={'code': str}) for p_ in sorted(glob.glob(os.path.join(bars_dir, 'bars', 'fut', '*.csv.gz')))], ignore_index=True); F['time'] = F.time.astype(int)
        last = {k: g.sort_values('time').c.iloc[-1] for k, g in F[F.time <= 154500].groupby(['date', 'code'])}; xs = {}
        for (d, code), g in F[(F.time >= 84500) & (F.time < 90000)].groupby(['date', 'code']):
            fc = last.get((prev.get(d), code))
            if fc and fc > 0 and len(g) and d not in xs: xs[d] = 100 * (g.sort_values('time').c.iloc[-1] / fc - 1)
        out['F'] = fitone(xs, 'F')
    except Exception as e: out['notes'].append(f'개장 전 선물 식 실패 — {type(e).__name__}: {str(e)[:100]}')
    return out


if __name__ == '__main__':
    import json, sys
    print(json.dumps(run(sys.argv[1], sys.argv[2], 20261202, {}), ensure_ascii=False, indent=1))

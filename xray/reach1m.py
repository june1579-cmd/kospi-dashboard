#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""종목 '1분 안 도달 확률' — 관심 100칸 종목 창(시험용)의 식을 맞추고 채점(손 실행 · 가벼움).

2026-12-28 사용자 "1분만 지금넣어" — 장중 도달 확률 창에 이번 재료를 넣는 시험(개선 0%)에서 종목의 1분 안 도달 확률은 나아지는 것(+5%)을 보고 고름.
  · 표적: 지금 매도 1호가보다 N틱 위(아래는 매수 1호가보다 N틱 아래) 값에 앞으로 60초 안 한 번이라도 체결되는가(그 초에 체결된 모든 가격의 가장 높은·낮은 값 · N = 1·2·3)
  · 재료(화면이 1초마다 받는 값만 — docs/watch/index.html p1* 과 같은 식):
      바탕 = 호가 가운데 값의 최근 60초·300초 변동폭(틱) · 최근 10초·60초 거래대금 ÷ 하루 평균(1초치) · 호가 간격 · 개장 뒤 시간 · 1틱의 크기
      방향 = 새 막대 넷(세력 최우선 호가 · 체결 10초 · 입출 30초 · 선물 30초) — 위·아래는 부호만 바꾼 같은 식
  · 종목마다 치우침은 종목별 보정(off — 로지스틱 절편)으로. 식에 없는 종목은 보정 0
  · 맞춤: 로지스틱(하루씩 빼고 채점한 뒤, 모든 날로 다시 맞춘 값을 docs/watch/data/p1.json 에 적음). 정규장 09:05~15:18 만.
한국투자·KRX 호출·키 없음. 수집기·중계에는 손대지 않음(계산은 화면에서).

  python xray/reach1m.py --in <1초 표 폴더(xray/flowlead.py 결과)> --fit --out docs/watch/data/p1.json
  python xray/reach1m.py --in <1초 표 폴더> --score --model docs/watch/data/p1.json     # 새 날 채점(맞춘 날은 뺌)
  python xray/reach1m.py --selftest
"""
import argparse, glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p_ in (ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')):
    if p_ not in sys.path: sys.path.insert(0, p_)
import numpy as np                    # noqa: E402

H = 60; TH = (1, 2, 3); STEP = 5; LAM = 10.0
BASE = ['상수', 'lrv60', 'lrv300', 'lv10', 'lv60', 'spr', 'open60', 'open10', 'lrel', 'lrv60²', 'lrv300²', 'lv60²', 'lrv60·lrv300', 'tod', 'tod²']
DIR = ['q1', 'tr10', 'fl30', 'fr30', 'q1·lrv300', 'tr10·lrv300', 'fl30·lrv300', 'fr30·lrv300']


def feat(rv60, rv300, v10, v60, spr, h, rel, q1, tr, fl, fr):
    """(바탕 줄, 방향 줄) — 모두 배열. rv = 틱 · v = 하루 평균 1초치의 몇 배 · spr = 틱 · h = 개장 뒤 시간 · rel = 1틱 ÷ 값(만분율) · q1·tr·fl = −1~1 · fr = 선물 30초 등락(만분율)"""
    a, b, c, d = np.log1p(rv60), np.log1p(rv300), np.log1p(v10), np.log1p(v60); t = (np.asarray(h) - 3.25) / 3.25        # t: 하루 가운데 0(점심때 예상이 1~2%p 높고 10시대가 낮던 치우침을 바로잡음)
    B = np.column_stack([np.ones(len(a)), a, b, c, d, np.clip(spr, 0, 5), np.maximum(0, 1 - h), np.exp(-6 * h), np.log(rel), a * a, b * b, d * d, a * b, t, t * t])
    D = np.column_stack([q1, tr, fl, np.clip(fr, -30, 30) / 10.0])
    return B, np.column_stack([D, D * b[:, None]])


def rsum(x, w): c = np.cumsum(np.nan_to_num(x)); o = c.copy(); o[w:] = c[w:] - c[:-w]; return o


def fmax(x, h):
    from numpy.lib.stride_tricks import sliding_window_view as swv
    return swv(np.r_[np.where(np.isfinite(x[1:]), x[1:], -1e12), np.full(h, -1e12)], h)[:len(x)].max(1)


def levels(ap, bp, mid, tk):
    """도달 표적의 바탕 — 매도·매수 1호가. 두 거래소 호가가 엇갈리면(매수가 더 높음) 가운데 값의 위·아래 호가 단위"""
    ok = np.isfinite(ap) & np.isfinite(bp) & (bp > 0) & (ap >= bp) & (ap - bp <= 5 * tk)
    return np.where(ok, ap, np.ceil(mid / tk - 1e-9) * tk), np.where(ok, bp, np.floor(mid / tk + 1e-9) * tk), ok


def load(inp, days=None, tick=None):
    """1초 표 → 종목·날마다 {'B','D','y','d','c'}. 선물이 없는 날(12/14~12/16)은 tick(그날 1초 선물 기록 폴더)에서"""
    import flowlead_agg as FA
    out = []
    ps = sorted(glob.glob(os.path.join(inp, '**', 'flowlead_*.npz'), recursive=True)); seen = set()
    for p in ps:
        day = re.search(r'(\d{4}-\d\d-\d\d)', os.path.basename(p)).group(1)
        if day in seen or (days and day not in days): continue
        seen.add(day); z = np.load(p); meta = json.load(open(p[:-4] + '.json', encoding='utf-8')); F = FA.fut_base(z); fr = None
        if F is not None: fr = FA.ret_bp(np.nan_to_num(F['M'], nan=np.nanmedian(F['M'])), 30)
        elif tick and os.path.exists(os.path.join(tick, day + '_tick.csv')):
            x = np.full(FA.LR, np.nan)
            for ln in open(os.path.join(tick, day + '_tick.csv'), encoding='utf-8').read().split('\n')[1:]:
                q = ln.split(',')
                if len(q) < 2 or not q[1]: continue
                s = sum(int(v) * k for v, k in zip(q[0][-8:].split(':'), (3600, 60, 1))) - 32400
                if 0 <= s < FA.LR: x[s] = float(q[1])
            fr = FA.ret_bp(np.nan_to_num(FA.ffill(x), nan=np.nanmedian(x)), 30)
        else: print(day, '선물 없음 — 뺌'); continue
        for c in meta['codes']:
            b = FA.base(z, c, meta); adv = float((meta['codes'][c] or {}).get('adv') or 0)
            if b is None or adv <= 0: continue
            M, tk = b['M'], b['tk']; P = FA.ffill(np.where(np.isfinite(b['P']), b['P'], np.nan)); d1 = np.nan_to_num(np.diff(M, prepend=M[0]) / tk); per = adv / 23400.0
            up, dn, okq = levels(b['ap'], b['bp'], M, tk); E = b['EV']; e = FA.EVI
            B, D = feat(np.sqrt(rsum(d1 * d1, 60)), np.sqrt(rsum(d1 * d1, 300)), rsum(b['V'], 10) * np.nan_to_num(M) / per / 10, rsum(b['V'], 60) * np.nan_to_num(M) / per / 60, np.where(okq, (b['ap'] - b['bp']) / tk, 1.0),
                        np.arange(FA.LR) / 3600.0, tk / np.nan_to_num(M, nan=np.nanmedian(M)) * 1e4, FA.ratio(b['BQ'][:, 0], b['AQ'][:, 0]), FA.ratio(rsum(b['tb'], 10), rsum(b['ts'], 10)), FA.ratio(rsum(E[:, e['b_in5']], 30), rsum(E[:, e['s_in5']], 30)), np.nan_to_num(fr))
            up_, lo_ = (FA.ffill(np.where(np.isfinite(b[k]), b[k], P)) for k in ('H', 'Lo')); hi, lo = fmax(up_, H), -fmax(-lo_, H); v = b['ok'] & (np.arange(FA.LR) % STEP == 0) & (np.arange(FA.LR) < FA.LR - H - 60)
            y = {(1, n): hi[v] >= (up + n * tk)[v] - 1e-6 for n in TH}; y.update({(-1, n): lo[v] <= (dn - n * tk)[v] + 1e-6 for n in TH})
            out.append({'d': day, 'c': c, 'B': B[v], 'D': D[v], 'y': y})
    return out


def logit(X, y, it=10):
    b = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-np.clip(X @ b, -30, 30))); w = np.maximum(p * (1 - p), 1e-5)
        b += np.linalg.solve((X * w[:, None]).T @ X + LAM * np.eye(X.shape[1]), X.T @ (y - p) - LAM * b)
    return b


def dummies(R, every): return np.vstack([np.eye(len(CODES(R)))[CODES(R).index(o['c'])][None, :].repeat(len(o['B'][::every]), 0) for o in R for _ in (1, -1)])
def CODES(R): return sorted({o['c'] for o in R})


def XX(o, s, dirs=True): return np.column_stack([o['B'], s * o['D']]) if dirs else o['B']
def prob(o, s, w, off=None): X = XX(o, s, len(w) > o['B'].shape[1]); return 1 / (1 + np.exp(-np.clip(X @ np.asarray(w) + ((off or {}).get(o.get('c')) or 0.0), -30, 30)))


def fit(R, dirs=True, every=1):
    """({N: 계수}, {N: {종목: 보정}})"""
    X = np.vstack([XX(o, s, dirs)[::every] for o in R for s in (1, -1)]); k = X.shape[1]; cs = CODES(R); X = np.hstack([X, dummies(R, every)]); W, O = {}, {}
    for n in TH:
        b = logit(X, np.concatenate([o['y'][s, n][::every].astype(float) for o in R for s in (1, -1)])); W[n] = b[:k]; O[n] = {c: float(v) for c, v in zip(cs, b[k:])}
    return W, O


def score(R, WO, WO0):
    """종목·날 평균 — (Brier 새 식, 변동폭만, 맞힌 비율 새 식, 변동폭만, 실제 닿은 비율, 예상 평균)"""
    out = {}; (W, O), (W0, O0) = WO, WO0
    for n in TH:
        r = []
        for o in R:
            for s in (1, -1):
                p, p0, y = prob(o, s, W[n], O[n]), prob(o, s, W0[n], O0[n]), o['y'][s, n]
                r.append((((p - y) ** 2).mean(), ((p0 - y) ** 2).mean(), ((p >= .5) == y).mean(), ((p0 >= .5) == y).mean(), y.mean(), p.mean()))
        out[n] = [float(x) for x in np.mean(r, 0)]
    return out


def selftest():
    rng = np.random.default_rng(1); n = 4000; B, D = feat(rng.gamma(2, 1, n), rng.gamma(4, 1, n), rng.gamma(1, 1, n), rng.gamma(2, .5, n), np.ones(n), rng.uniform(0, 6, n), np.full(n, 6.0), rng.uniform(-1, 1, n), rng.uniform(-1, 1, n), rng.uniform(-1, 1, n), rng.normal(0, 5, n))
    t = {'바탕 칸 수': B.shape[1] == len(BASE), '방향 칸 수': D.shape[1] == len(DIR)}
    w = np.zeros(B.shape[1] + D.shape[1]); w[0] = -1; w[1] = .8; w[len(BASE)] = 1.5; o = {'B': B, 'D': D, 'c': '000000'}; pu, pd = prob(o, 1, w), prob(o, -1, w)
    o['y'] = {(s, k): rng.uniform(size=n) < (pu if s == 1 else pd) for s in (1, -1) for k in TH}
    W, O = fit([o]); t['맞춘 확률이 만든 확률과 가까움'] = float(np.abs(prob(o, 1, W[1], O[1]) - pu).mean()) < .03 and float(np.abs(prob(o, -1, W[1], O[1]) - pd).mean()) < .03
    a, b, ok = levels(np.array([101., 100., 99.]), np.array([100., 100., 101.]), np.array([100.5, 100., 100.]), np.ones(3)); t['호가 엇갈림'] = list(a) == [101, 100, 100] and list(b) == [100, 100, 100] and list(ok) == [True, True, False]
    t['앞 60초 최고'] = fmax(np.array([1., 5., 2., 3.]), 2).tolist() == [5., 3., 3., -1e12]
    for k, v in t.items(): print('  ', '통과' if v else '실패', k)
    print('reach1m 자체 시험', sum(t.values()), '/', len(t)); return all(t.values())


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--in', dest='inp'); ap.add_argument('--tick'); ap.add_argument('--days'); ap.add_argument('--fit', action='store_true'); ap.add_argument('--score', action='store_true'); ap.add_argument('--out'); ap.add_argument('--model'); ap.add_argument('--selftest', action='store_true'); a = ap.parse_args()
    if a.selftest: sys.exit(0 if selftest() else 1)
    R = load(a.inp, set(a.days.split(',')) if a.days else None, a.tick); days = sorted({o['d'] for o in R}); print('날', len(days), days, '종목·날', len(R), '줄', sum(len(o['B']) for o in R))
    if a.score:
        j = json.load(open(a.model, encoding='utf-8')); R = [o for o in R if o['d'] not in j['days']]; W, W0 = (({int(k): v for k, v in j[x].items()}, {int(k): v for k, v in j[y].items()}) for x, y in (('w', 'off'), ('w0', 'off0')))
        if not R: print('새 날 없음'); return
        s = score(R, W, W0); print('새 날', sorted({o['d'] for o in R}))
        for n in TH: print(f'  {n}틱 개선 {100 * (1 - s[n][0] / s[n][1]):+.1f}% · 맞힌 비율 {s[n][3] * 100:.1f} → {s[n][2] * 100:.1f}% · 예상 {s[n][5] * 100:.1f}% / 실제 {s[n][4] * 100:.1f}%')
        return
    acc = {n: [] for n in TH}; cal = {n: [] for n in TH}; bys = {}
    for d in days:                                           # 하루씩 빼고
        tr = [o for o in R if o['d'] != d]; te = [o for o in R if o['d'] == d]; W, W0 = fit(tr, True, 2), fit(tr, False, 2); s = score(te, W, W0)
        for n in TH: acc[n].append(s[n])
        for o in te:
            for sd in (1, -1):
                for n in TH: cal[n].append((prob(o, sd, W[0][n], W[1][n]), o['y'][sd, n]))
                p, p0, y = prob(o, sd, W[0][1], W[1][1]), prob(o, sd, W0[0][1], W0[1][1]), o['y'][sd, 1]; bys.setdefault(o['c'], []).append((((p - y) ** 2).mean(), ((p0 - y) ** 2).mean(), y.mean(), p.mean()))
    perf = {}
    for n in TH:
        m = np.mean(acc[n], 0); perf[n] = {'imp': round(100 * (1 - m[0] / m[1]), 1), 'hit': round(float(m[2]) * 100, 1), 'hit0': round(float(m[3]) * 100, 1), 'real': round(float(m[4]) * 100, 1), 'days_up': int(sum(x[0] < x[1] for x in acc[n]))}
        p = np.concatenate([x for x, _ in cal[n]]); y = np.concatenate([x for _, x in cal[n]]); b = np.minimum((p * 10).astype(int), 9)
        print(f'{n}틱', perf[n], '· 예상→실제', ' '.join(f'{p[b == k].mean() * 100:.0f}→{y[b == k].mean() * 100:.0f}({(b == k).mean() * 100:.0f}%)' for k in range(10) if (b == k).sum() > 300))
    print('종목별 1틱', {c: (f'{100 * (1 - np.mean([x[0] for x in v]) / np.mean([x[1] for x in v])):+.1f}%', f'예상 {np.mean([x[3] for x in v]) * 100:.0f} 실제 {np.mean([x[2] for x in v]) * 100:.0f}') for c, v in bys.items()})
    if a.fit and a.out:
        W, W0 = fit(R), fit(R, False)
        json.dump({'v': 3, 'made': __import__('datetime').datetime.now(__import__('datetime').timezone(__import__('datetime').timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST'), 'h': H, 'days': days, 'codes': sorted({o['c'] for o in R}), 'base': BASE, 'dir': DIR, 'w': {n: [round(float(x), 6) for x in W[0][n]] for n in TH}, 'off': {n: {c: round(v, 5) for c, v in W[1][n].items()} for n in TH}, 'w0': {n: [round(float(x), 6) for x in W0[0][n]] for n in TH}, 'off0': {n: {c: round(v, 5) for c, v in W0[1][n].items()} for n in TH}, 'perf': {n: {k: float(v) for k, v in x.items()} for n, x in perf.items()}}, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        print('적음', a.out, os.path.getsize(a.out))


if __name__ == '__main__':
    main()

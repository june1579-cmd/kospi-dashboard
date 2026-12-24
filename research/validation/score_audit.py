# -*- coding: utf-8 -*-
"""점수 계산 대조 — stocks_daily.py·qv.py 를 부르지 않고, 원자료에서 따로 계산해 게시된 점수와 맞춰 본다.

① 주간 시세·지수에서 변동성·베타·고유 변동성·급락 주 덜 빠진 비율·큰 등락 주·2년 최대 낙폭을 종목마다 다시 계산 → 점수에 들어간 값(score_inputs)과 대조
② 점수에 들어간 PBR·배당·외국인 보유율·흑자 연수·시가총액이 표에 보이는 값과 같은지 대조
③ 그날 대상 안 백분위 평균으로 세 점수를 다시 매겨 게시된 st_score·sc_mix·d1_total 과 대조
④ 방어 1번 조건(최근 1년 상승)을 주간·일별 원자료로 다시 판정하고, 명단 = 새 조건 1~100위 + 남기는 기존 100종목인지, 순위가 점수 순서와 맞는지 확인(2026-12-24)
"""
import os, json, math, gzip, csv, bisect, sys, datetime as dt
ROOT = os.path.dirname(os.path.abspath(__file__)); RAW = os.path.join(ROOT, 'raw'); OUT = os.path.join(ROOT, 'stocks_out')


def rows(p):
    with gzip.open(p, 'rt', encoding='utf-8-sig', newline='') as f: yield from csv.DictReader(f)


def fl(x):
    try: v = float(str(x).replace(',', '')); return None if math.isnan(v) else v
    except Exception: return None


def main(verbose=True):
    # 주간 파일: 한 주에 마지막 것 하나, 최근 104주
    wk = {}
    for f in os.listdir(os.path.join(RAW, 'weekly')):
        d = f[-15:-7]; wk[dt.datetime.strptime(d, '%Y%m%d').isocalendar()[:2]] = max(d, wk.get(dt.datetime.strptime(d, '%Y%m%d').isocalendar()[:2], ''))
    alld = sorted(wk.values()); W104 = alld[-104:]; pre = alld[-105]
    idx = {}
    for f in ('index_daily.csv.gz', 'index_live.csv.gz'):
        for r in rows(os.path.join(RAW, f)): idx[r['date']] = (float(r['kospi']), float(r['kosdaq']))
    days = sorted(idx); at = lambda d: idx[days[bisect.bisect_right(days, d) - 1]]
    if days[-1] < W104[-1]: print('경고: 지수 자료가 주간 자료보다 오래됨', days[-1], W104[-1])
    IR = {m: [at(b)[j] / at(a)[j] - 1 for a, b in zip([pre] + W104[:-1], W104)] for j, m in enumerate(('KOSPI', 'KOSDAQ'))}
    ret, val, mkt = {}, {}, {}
    for n, d in enumerate(W104):
        for m in ('KOSPI', 'KOSDAQ'):
            for r in rows(os.path.join(RAW, 'weekly', f'W_{m}_{d}.csv.gz')):
                c = r['티커']; tv = fl(r['거래대금']) or 0; ch = fl(r['등락률'])
                if n >= 52: val[c] = val.get(c, 0) + tv
                if tv > 0 and ch is not None: ret.setdefault(c, {})[n] = ch / 100
                mkt[c] = m
    def feats(c):
        r = ret.get(c, {}); x = IR[mkt[c]]; o = {}
        y1 = [r[n] for n in range(52, 104) if n in r]
        if len(y1) >= 40:
            mu = sum(y1) / len(y1); o['vol1y'] = math.sqrt(sum((v - mu) ** 2 for v in y1) / (len(y1) - 1)) * math.sqrt(52); o['bigw'] = sum(abs(v) >= 0.15 for v in y1)
        pr = [(x[n], r[n]) for n in sorted(r)]
        if len(pr) >= 30:
            k = len(pr); mx = sum(a for a, _ in pr) / k; my = sum(b for _, b in pr) / k; sxx = sum((a - mx) ** 2 for a, _ in pr); b = sum((a - mx) * (v - my) for a, v in pr) / sxx
            sse = sum((v - my - b * (a - mx)) ** 2 for a, v in pr); o['beta2y'] = b; o['idio2y'] = math.sqrt(sse / (k - 2)) * math.sqrt(52)
        cw = [(a, v) for a, v in pr if a <= -0.02]
        if len(cw) >= 5: o['crash_beat'] = sum(v > a for a, v in cw) / len(cw)
        if len(pr) >= 50:
            p = pk = 1.0; dd = 0.0
            for n in range(104): p *= 1 + r.get(n, 0.0); pk = max(pk, p); dd = min(dd, p / pk - 1)
            o['mdd2y'] = dd
        return o
    inp = {r['code']: r for r in rows(os.path.join(OUT, 'score_inputs.csv.gz'))}; D = json.load(open(os.path.join(OUT, 'stocks.json')))
    Q = json.load(open(os.path.join(ROOT, 'ref', 'qv_formula.json'))); res = {'asof': D[0]['asof'], 'weeks': [W104[0], W104[-1]], 'index_last': days[-1], 'stocks': len(inp), 'rows': len(D)}
    # ①
    F = {c: feats(c) for c in inp if c in mkt}; res['inputs'] = {}
    for k in ('vol1y', 'beta2y', 'idio2y', 'crash_beat', 'bigw', 'mdd2y'):
        n = bad = 0; worst = 0
        for c, r in inp.items():
            a, b = fl(r.get(k)), F.get(c, {}).get(k)
            if a is None and b is None: continue
            n += 1
            if (a is None) != (b is None) or abs(a - b) > 1e-6: bad += 1; worst = max(worst, abs((a or 0) - (b or 0)))
        res['inputs'][k] = dict(n=n, diff=bad, worst=round(worst, 4))
    n = bad = 0
    for c, r in inp.items():
        a, m = fl(r.get('turnover')), fl(r.get('mcap'))
        if a is None or not m: continue
        n += 1; bad += abs(a - val.get(c, 0) / m) > 1e-6 * max(1, a)
    res['inputs']['turnover'] = dict(n=n, diff=int(bad))
    # ②
    res['shown'] = {}
    for k, tol in (('pbr', .006), ('div', .006), ('frgn', .06), ('profit_years', 0), ('mcap', .06)):
        n = 0; bad = []
        for r in D:
            i = inp.get(r['code'])
            if i is None: continue
            a, b = fl(i.get(k)), r.get(k); a = a / 1e8 if (k == 'mcap' and a is not None) else a
            if k == 'pbr' and a is not None and a <= 0: a = None
            if a is None and b is None: continue
            n += 1
            if (a is None) != (b is None) or abs(a - b) > tol + 1e-9: bad.append((r['name'], a, b))
        res['shown'][k] = dict(n=n, diff=len(bad), ex=bad[:5])
    # ③
    def pool(u, k, hi):
        v = []
        for c, r in inp.items():
            if r[u] != '1': continue
            x = fl(r.get(k)); x = 99.0 if (k == 'pbr' and (x is None or x <= 0)) else x
            if x is not None: v.append(x if hi else -x)
        return sorted(v)
    HI = {'crash_beat': 1, 'mdd2y': 1, 'div': 1, 'profit_years': 1, 'frgn': 1}; res['scores'] = {}
    for q, u, col in (('st', 'u_st', 'st_score'), ('sc', 'u_sc', 'sc_mix'), ('d1', 'u_d1', 'd1_total')):
        ks = Q[q]['keys']; P = {k: pool(u, k, HI.get(k, 0)) for k in ks}; n = 0; bad = []
        for r in D:
            i = inp.get(r['code'])
            if i is None or r.get(col) is None: continue
            t = 0
            for k in ks:
                x = fl(i.get(k)); x = 99.0 if (k == 'pbr' and (x is None or x <= 0)) else x
                if x is None: t += 50; continue
                x = x if HI.get(k, 0) else -x; t += (bisect.bisect_left(P[k], x) + bisect.bisect_right(P[k], x)) / 2 / len(P[k]) * 100
            n += 1
            if abs(t / len(ks) - r[col]) > 0.051: bad.append((r['name'], round(t / len(ks), 2), r[col]))
        res['scores'][q] = dict(pool=sum(r[u] == '1' for r in inp.values()), n=n, diff=len(bad), ex=bad[:5])
    # ④
    asof = D[0]['asof'].replace('-', ''); iso = lambda d: dt.datetime.strptime(d, '%Y%m%d').isocalendar()[:2]
    w51 = [d for d in alld if iso(d) < iso(asof)][-51:]; cur = sorted({f.split('_')[1][:8] for f in os.listdir(os.path.join(RAW, 'dailyall'))}); cur = [d for d in cur if iso(d) == iso(asof) and d <= asof]
    g, live, nowk = {}, {}, {}
    for d in w51:
        for m in ('KOSPI', 'KOSDAQ'):
            for r in rows(os.path.join(RAW, 'weekly', f'W_{m}_{d}.csv.gz')): c = r['티커']; g[c] = g.get(c, 1.0) * (1 + (fl(r['등락률']) or 0) / 100); live[c] = live.get(c, 0) + ((fl(r['거래대금']) or 0) > 0)
    for d in cur:
        for m in ('KOSPI', 'KOSDAQ'):
            for r in rows(os.path.join(RAW, 'dailyall', f'{m}_{d}.csv.gz')): c = r['티커']; g[c] = g.get(c, 1.0) * (1 + (fl(r.get('등락률')) or 0) / 100); nowk[c] = 1
    n = bad = flag = 0; worst = 0.0
    for c, r in inp.items():
        if r['u_sc'] != '1': continue
        a = fl(r.get('ret1y')); b = (g[c] - 1) * 100 if (c in g and live.get(c, 0) + nowk.get(c, 0) >= 40) else None; n += 1
        if (a is None) != (b is None): bad += 1; continue
        if a is None: flag += r['u_d1'] == '1'; continue
        worst = max(worst, abs(a - b)); bad += abs(a - b) > 0.15 * max(1, g[c]); flag += (r['u_d1'] == '1') != (a > 0)
    BYC = {r['code']: r for r in D}; ks = Q['d1']['keys']; P = {k: pool('u_d1', k, HI.get(k, 0)) for k in ks}
    def d1(c):
        t = 0
        for k in ks:
            x = fl(inp[c].get(k)); x = 99.0 if (k == 'pbr' and (x is None or x <= 0)) else x
            if x is None: t += 50; continue
            x = x if HI.get(k, 0) else -x; t += (bisect.bisect_left(P[k], x) + bisect.bisect_right(P[k], x)) / 2 / len(P[k]) * 100
        return t / len(ks)
    keep = list(json.load(open(os.path.join(ROOT, 'ref', 'd1_keep.json')))['codes']); sc = sorted((round(d1(c), 1) for c, r in inp.items() if r['u_d1'] == '1'), reverse=True); cut = sc[min(99, len(sc) - 1)]
    lst = [c for c, r in BYC.items() if r.get('in_d1')]; top = [c for c in lst if inp[c]['u_d1'] == '1' and not BYC[c].get('d1_keep')]
    missing = [r['name'] for r in (inp[c] | {'code': c} for c, x in inp.items() if x['u_d1'] == '1' and d1(c) > cut + 0.06) if r['code'] not in lst]
    rk = sorted((r['d1_rank'], -r['d1_total']) for r in D if r.get('d1_rank'))
    res['d1_rule'] = dict(asof=asof, weeks=len(w51), days_this_week=len(cur), n=n, ret1y_diff=int(bad), worst=round(worst, 3), flag_diff=int(flag), passed=sum(r['u_d1'] == '1' for r in inp.values()), list_n=len(lst), new_top=len(top), kept=sum(1 for c in lst if BYC[c].get('d1_keep')),
                          keep_missing=[c for c in keep if c in BYC and not BYC[c].get('in_d1')], keep_no_row=[c for c in keep if c not in BYC], keep_no_rank=[c for c in keep if c in BYC and BYC[c].get('d1_rank') is None],
                          top_missing=missing, below_cut=[BYC[c]['name'] for c in top if d1(c) < cut - 0.06], rank_order_bad=sum(1 for a, b in zip(rk, rk[1:]) if b[1] < a[1] - 1e-9))
    if verbose: print(json.dumps(res, ensure_ascii=False, indent=1))
    return res


if __name__ == '__main__':
    r = main(); json.dump(r, open(os.path.join(OUT, 'score_audit.json'), 'w'), ensure_ascii=False, indent=1)

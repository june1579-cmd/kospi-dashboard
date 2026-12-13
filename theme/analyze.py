#!/usr/bin/env python3
"""테마 강세 — 통계 만들기(2026-12-03). theme-data 가지의 기록 → 웹판 자료 docs/theme/data/theme.json · theme/data/base.json

 1) 일봉 잇기: eod/날짜.csv(theme-rt 가 15:40 에 남긴 KRX 종가·거래대금)를 daily/ 에 붙인다
 2) 평소 비중(base.json): 묶음별 '시장 전체 거래대금에서 차지하는 비중'의 직전 20거래일 평균 — 실시간 '쏠림 배수'의 분모
 3) 강세 유지 표(surv): 5분 눈금 기록에서 '그 시각에 강세였던 묶음이 그 뒤 몇 분 더 강세였나'를 시각 칸 × 이미 이어진 시간(30분 미만·90분 미만·그 이상) × 그때 점수(90 이상·그 밑)별로 센다
    실시간 수집(전 종목, 출처 rt) 날짜가 20일 이상이면 그것만, 모자라면 과거 분봉 근사(출처 hist)를 함께 쓴다
 4) 일별 관계(pairs_day): 어떤 테마가 그날 상위 10% 로 강했던 날, 다른 테마들의 자리(0~100)가 평균 어디였나 → 함께 강했던 테마 · 약했던 테마. 다음 날에도 상위 20% 였던 비율
 5) 장중 흐름(pairs_intra): 어떤 테마가 강세로 올라선 뒤 60분 동안 점수가 가장 많이 오른·내린 테마
 6) 예측 채점(score): pred/ 에 남긴 유지 확률을 그 뒤 실제와 견줌(브라이어 점수 · 확률 칸별 실제 비율 · 예상 종료 시각 오차)
    + 기준선(2026-12-13 U-1211-11 사용자 승인): '그 시각 칸의 과거 평균 유지율'(그날 전 60일의 5분 눈금 기록만)의 브라이어와 견준 개선 % ·
      날짜 묶음 부트스트랩 하한(5%). 통과 문턱은 사용자가 아직 정하지 않아 등급은 관찰·미달·자료 부족까지만(통과 표시 없음).
      2026-12-14 사용자 "통과 기준을 평균화 해서 만든 뒤 보고해" → theme/rules.json(다른 판 통과 기준 7개의 평균): 26일 · 개선 0.9% · 4.2% 하한 > 0 · 앞·뒤 절반 > 0.
      규칙 파일이 잠금 값(워크플로의 THEME_RULES_SHA)과 다르면 통과 표시를 멈추고 관찰까지만 적는다.
 7) 최근 날짜의 강세 시간표(days)
모든 통계는 과거만 본다. 사례가 모자란 칸은 비운다(추정으로 채우지 않음).
  python theme/analyze.py --td _td
"""
import argparse, csv, glob, gzip, hashlib, json, os, sys
from datetime import datetime, timedelta, timezone

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'theme'))
import core
from hist import read_daily, write_daily, fnum
KST = timezone(timedelta(hours=9))
OUT = os.path.join(ROOT, 'docs', 'theme', 'data')


def read_gz(p):
    with gzip.open(p, 'rt', encoding='utf-8') as f: return list(csv.DictReader(f))


def load_grp5(td):
    """→ {날짜: (출처, T5[분], {묶음: [판정]}, {묶음: [점수]})}"""
    mp = os.path.join(td, 'grp5', 'meta.json'); meta = json.load(open(mp, encoding='utf-8')) if os.path.exists(mp) else {}
    out = {}
    for p in sorted(glob.glob(os.path.join(td, 'grp5', '*.csv.gz'))):
        d = os.path.basename(p)[:10]; rs = read_gz(p)
        ts = sorted({r['t'] for r in rs}); ix = {t: i for i, t in enumerate(ts)}; T5 = [core.hm2min(t) for t in ts]
        ST = {}; SC = {}
        for r in rs:
            i = ix[r['t']]; g = r['gid']
            ST.setdefault(g, [0] * len(ts))[i] = int(fnum(r['state']) or 0); SC.setdefault(g, [None] * len(ts))[i] = fnum(r.get('score'))
        out[d] = ((meta.get(d) or {}).get('src', 'rt'), T5, ST, SC)
    return out


def sess_split(T5):
    """눈금을 구간(개장 전·정규장·15:30 이후)으로 나눈 인덱스 묶음과 그 구간의 끝 시각"""
    parts = []
    for a, b, end in ((0, 540, 540), (540, 931, 930), (931, 1441, 1200)):
        ix = [i for i, t in enumerate(T5) if a <= t < b]
        if len(ix) >= 6: parts.append((ix, end))
    return parts


def surv_table(H, layer_of, days):
    tab = {}; n_ep = 0
    for d in days:
        src, T5, ST, SC = H[d]
        for ix, end in sess_split(T5):
            ts = [T5[i] for i in ix]; last = ts[-1]
            for g, st in ST.items():
                s = [st[i] for i in ix]
                if 2 not in s: continue
                sc = [(SC.get(g) or [None] * len(T5))[i] for i in ix]
                eps = core.episodes(ts, s); n_ep += len(eps); L = layer_of.get(g)
                if not L: continue
                for (a, b) in eps:
                    cens = 1 if b >= last else 0
                    for t, x, v in zip(ts, s, sc):
                        if x != 2 or not (a <= t <= b): continue
                        dur = t - a; band = ('s' if dur < 30 else ('m' if dur < 90 else 'l')) + ('h' if (v is not None and v >= 90) else 'o')
                        cell = tab.setdefault(L, {}).setdefault(core.bucket(t), {}).setdefault(band, {'e': [0] * 80, 'z': [0] * 80, 'n': 0})
                        cell['z' if cens else 'e'][min(79, (b - t) // 5)] += 1; cell['n'] += 1
    return tab, n_ep


def day_pairs(D, G, names):
    days = sorted(D); codes = sorted({c for d in days for c in D[d]}); ci = {c: i for i, c in enumerate(codes)}
    P = np.full((len(days), len(codes)), np.nan); V = np.zeros((len(days), len(codes)))
    for i, d in enumerate(days):
        for c, (cl, v) in D[d].items(): P[i, ci[c]] = cl; V[i, ci[c]] = v
    with np.errstate(divide='ignore', invalid='ignore'): R = 100.0 * (P[1:] / P[:-1] - 1)
    R[(V[1:] <= 0) | (np.abs(R) > 31)] = np.nan
    dd = days[1:]; mk = np.nanmean(np.clip(R, -30, 30), axis=1)
    res = {}
    for layer in ('T', 'S'):
        gs = [g for g in G if g[1] == layer]; X = np.full((len(dd), len(gs)), np.nan)
        for j, (gid, _, _, cs) in enumerate(gs):
            ii = [ci[c] for c in cs if c in ci]
            if len(ii) < 3: continue
            sub = np.clip(R[:, ii], -30, 30); cnt = np.sum(~np.isnan(sub), axis=1)
            m = np.nanmean(sub, axis=1) if len(ii) else np.nan; m[cnt < 3] = np.nan; X[:, j] = m - mk
        # 그날 묶음들 사이의 자리(0~100)
        rk = np.full_like(X, np.nan)
        for i in range(len(dd)):
            ok = ~np.isnan(X[i]); n = ok.sum()
            if n >= 10: rk[i, ok] = 100.0 * np.argsort(np.argsort(X[i, ok])) / (n - 1)
        sets = [set(g[3]) for g in gs]
        for j, (gid, _, _, cs) in enumerate(gs):
            hot = np.where(rk[:, j] >= 90)[0]
            if len(hot) < 12: continue
            avg = np.nanmean(rk[hot], axis=0); weak = np.nanmean(rk[hot] <= 30, axis=0) * 100; cntB = np.sum(~np.isnan(rk[hot]), axis=0)
            nxt = [rk[i + 1, j] for i in hot if i + 1 < len(dd) and not np.isnan(rk[i + 1, j])]
            cand = [(b, avg[b]) for b in range(len(gs)) if b != j and cntB[b] >= 0.8 * len(hot) and not np.isnan(avg[b])]
            jac = lambda b: len(sets[j] & sets[b]) / max(1, len(sets[j] | sets[b]))
            anti = sorted(cand, key=lambda x: x[1])[:5]
            wth = [x for x in sorted(cand, key=lambda x: -x[1]) if jac(x[0]) < 0.25][:5]
            res[gid] = {'n': int(len(hot)), 'next80': None if len(nxt) < 10 else round(100.0 * sum(1 for x in nxt if x >= 80) / len(nxt), 1), 'next_n': len(nxt),
                        'anti': [[gs[b][0], round(float(a), 1), round(float(weak[b]), 1)] for b, a in anti], 'with': [[gs[b][0], round(float(a), 1)] for b, a in wth]}
    return res, len(dd), (dd[0] if dd else None), (dd[-1] if dd else None)


def intra_pairs(H, G, days):
    """테마 A 가 강세로 올라선 시각 t → 60분 뒤까지 다른 테마 점수 변화의 평균"""
    gs = [g[0] for g in G if g[1] == 'T']; gi = {g: i for i, g in enumerate(gs)}
    sums = {}; cnt = {}
    for d in days:
        src, T5, ST, SC = H[d]
        for ix, end in sess_split(T5):
            if end != 930: continue
            ts = [T5[i] for i in ix]; S = np.full((len(ts), len(gs)), np.nan)
            for g, sc in SC.items():
                if g in gi: S[:, gi[g]] = [np.nan if sc[i] is None else sc[i] for i in ix]
            for g, st in ST.items():
                if g not in gi: continue
                for (a, b) in core.episodes(ts, [st[i] for i in ix]):
                    if a not in ts: continue
                    i0 = ts.index(a); i1 = i0 + 12
                    if i1 >= len(ts) or i0 == 0: continue                     # 개장 때부터 강세였던 것은 '올라선' 것이 아니다
                    dlt = S[i1] - S[i0]; j = gi[g]
                    if j not in sums: sums[j] = np.zeros(len(gs)); cnt[j] = np.zeros(len(gs))
                    ok = ~np.isnan(dlt); sums[j][ok] += dlt[ok]; cnt[j][ok] += 1
    res = {}
    for j in sums:
        n = int(cnt[j].max())
        if n < 8: continue
        with np.errstate(invalid='ignore', divide='ignore'): m = np.where(cnt[j] >= 0.8 * n, sums[j] / cnt[j], np.nan)
        m[j] = np.nan; order = np.argsort(m); order = [b for b in order if not np.isnan(m[b])]
        res[gs[j]] = {'n': n, 'down': [[gs[b], round(float(m[b]), 1)] for b in order[:5]], 'up': [[gs[b], round(float(m[b]), 1)] for b in order[::-1][:5]]}
    return res


def slot_rates(H):
    """날짜마다 {시각 칸: [30분 사례, 30분 유지, 60분 사례, 60분 유지]} — 그날 강세였던 5분 눈금마다 h 분 뒤에도 같은 강세 구간이었나(채점과 같은 규칙)"""
    out = {}
    for d in sorted(H):
        src, T5, ST, SC = H[d]; acc = {}
        for ix, end in sess_split(T5):
            ts = [T5[i] for i in ix]; last = ts[-1]
            for g, st in ST.items():
                s_ = [st[i] for i in ix]
                if 2 not in s_: continue
                for (a, b) in core.episodes(ts, s_):
                    for t in ts:
                        if t < a or t > b: continue
                        c = acc.setdefault(core.bucket(t), [0, 0, 0, 0])
                        for k, h in ((0, 30), (2, 60)):
                            if t + h > last: continue
                            c[k] += 1; c[k + 1] += 1 if b >= t + h else 0
        out[d] = acc
    return out


def base_rate(SR, d, bk, k, look=60, min_n=30):
    """그날 전 look 일의 같은 시각 칸 유지율(사례 min_n 미만이면 모든 칸) — 그날 자료는 쓰지 않음"""
    prev = [x for x in sorted(SR) if x < d][-look:]
    n = sum(SR[x].get(bk, [0, 0, 0, 0])[k] for x in prev); y = sum(SR[x].get(bk, [0, 0, 0, 0])[k + 1] for x in prev)
    if n >= min_n: return y / n
    n = sum(v[k] for x in prev for v in SR[x].values()); y = sum(v[k + 1] for x in prev for v in SR[x].values())
    return y / n if n >= min_n else None


def load_rules():
    """theme/rules.json(2026-12-14 사용자 결정 — 다른 판 통과 기준의 평균). 잠금 값(THEME_RULES_SHA)과 다르면 통과 규칙을 쓰지 않는다"""
    p = os.path.join(ROOT, 'theme', 'rules.json')
    try: raw = open(p, 'rb').read(); R = json.loads(raw.decode('utf-8'))
    except Exception as e: return None, f'통과 규칙 파일을 읽지 못함({e!r:.80}) — 관찰까지만 표시'
    h = hashlib.sha256(raw).hexdigest(); want = os.environ.get('THEME_RULES_SHA', '').strip()
    if want and h != want: return None, 'theme/rules.json 이 잠금 값과 다름 — 통과 표시를 멈춤(규칙은 사용자만 바꿈)'
    return R, None


def _imp(a, b):
    return 100.0 * (1 - a / b) if b > 0 else None


def vs_base(rows, R=None, boot=2000, seed=20261213, min_days=5):
    """rows = [(날짜, 예측 제곱 오차, 기준선 제곱 오차)] → 브라이어 · 기준선 · 개선 % · 날짜 묶음 부트스트랩 하한 · 앞·뒤 절반 · 등급
    R = theme/rules.json(있으면 통과 판정, 없으면 관찰까지만). imp_lb5 는 예전과 같은 5% 하한(이어 보기용), imp_lb 는 규칙의 하한 위치"""
    P = (R or {}).get('pass') or {}; min_days = int((R or {}).get('watch_min_days', min_days)); boot = int(P.get('boot', boot)); q = float(P.get('lb_q', 5.0))
    if not rows: return {'n': 0, 'days': 0, 'grade': '자료 부족'}
    ds = sorted({r[0] for r in rows}); di = {d: i for i, d in enumerate(ds)}
    sm = np.zeros(len(ds)); sb = np.zeros(len(ds))
    for d, a, b in rows: sm[di[d]] += a; sb[di[d]] += b
    B = float(sm.sum() / len(rows)); Bb = float(sb.sum() / len(rows)); imp = _imp(sm.sum(), sb.sum())
    lb = lb5 = None
    if len(ds) >= 2 and sb.sum() > 0:
        rng = np.random.default_rng(seed); ix = rng.integers(0, len(ds), size=(boot, len(ds)))
        num = sm[ix].sum(1); den = sb[ix].sum(1); v = 100.0 * (1 - num / np.where(den > 0, den, np.nan))
        lb5 = float(np.nanpercentile(v, 5)); lb = float(np.nanpercentile(v, q))
    k = len(ds) // 2; h1 = _imp(sm[:k].sum(), sb[:k].sum()) if k else None; h2 = _imp(sm[k:].sum(), sb[k:].sum()) if len(ds) - k else None
    out = {'n': len(rows), 'days': len(ds), 'from': ds[0], 'to': ds[-1], 'brier': round(B, 4), 'brier_base': round(Bb, 4),
           'imp_pct': None if imp is None else round(imp, 2), 'imp_lb5': None if lb5 is None else round(lb5, 2),
           'imp_lb': None if lb is None else round(lb, 2), 'lb_q': q, 'imp_h1': None if h1 is None else round(h1, 2), 'imp_h2': None if h2 is None else round(h2, 2)}
    if len(ds) < min_days or imp is None: out['grade'] = '자료 부족'; return out
    if P:
        ck = {'days': len(ds) >= int(P['min_days']), 'imp': imp >= float(P['min_imp_pct']),
              'lb': lb is not None and lb > float(P.get('lb_gt', 0.0)),
              'halves': h1 is not None and h2 is not None and h1 > float(P.get('halves_gt', 0.0)) and h2 > float(P.get('halves_gt', 0.0))}
        ck = {k: bool(v) for k, v in ck.items()}; out['checks'] = ck; out['need_days'] = max(0, int(P['min_days']) - len(ds))
        if all(ck.values()): out['grade'] = '통과'; return out
    out['grade'] = '관찰' if imp > 0 else '미달'
    return out


def score_preds(td, H):
    out = []; calib = {}
    SR = slot_rates(H); VB = {'p30': [], 'p60': []}      # 2026-12-13 U-1211-11 기준선
    for p in sorted(glob.glob(os.path.join(td, 'pred', '*.csv.gz'))):
        d = os.path.basename(p)[:10]
        if d not in H: continue
        src, T5, ST, SC = H[d]; ti = {t: i for i, t in enumerate(T5)}; rs = read_gz(p)
        b30 = []; b60 = []; bend = []; err = []; bb = {'p30': [], 'p60': []}
        for r in rs:
            t = core.hm2min(r['t']); st = ST.get(r['gid'])
            if st is None or t not in ti: continue
            end = core.sess_end_of(t); ix = [i for i, x in enumerate(T5) if t <= x <= end]
            if len(ix) < 2: continue
            ts = [T5[i] for i in ix]; eps = core.episodes(ts, [st[i] for i in ix])
            e_end = eps[0][1] if (eps and eps[0][0] == t) else t
            for h, key, acc in ((30, 'p30', b30), (60, 'p60', b60)):
                pv = fnum(r.get(key))
                if pv is None or t + h > ts[-1]: continue
                hit = 1.0 if e_end >= t + h else 0.0; acc.append((pv / 100 - hit) ** 2)
                q = base_rate(SR, d, core.bucket(t), 0 if h == 30 else 2)
                if q is not None: bb[key].append((q - hit) ** 2); VB[key].append((d, (pv / 100 - hit) ** 2, (q - hit) ** 2))
                c = calib.setdefault(key, {}).setdefault(int(min(9, pv // 10)), [0, 0]); c[0] += 1; c[1] += hit
            pv = fnum(r.get('pend'))
            if pv is not None and ts[-1] >= end - 10:           # 그날 기록이 구간 끝까지 있을 때만
                bend.append((pv / 100 - (1.0 if e_end >= ts[-1] else 0.0)) ** 2)
                if r.get('end'): err.append(abs(min(core.hm2min(r['end']), ts[-1]) - e_end))
        if b30 or b60:
            m = lambda xs: None if not xs else round(sum(xs) / len(xs), 4)
            out.append({'date': d, 'n': len(rs), 'brier30': m(b30), 'brier60': m(b60), 'brier_end': m(bend), 'end_err_med': None if not err else sorted(err)[len(err) // 2],
                        'base30': m(bb['p30']), 'base60': m(bb['p60'])})
    cal = {k: [[b * 10, v[0], round(100.0 * v[1] / v[0], 1)] for b, v in sorted(x.items())] for k, x in calib.items()}
    R, rnote = load_rules()
    vb = {'h30': vs_base(VB['p30'], R), 'h60': vs_base(VB['p60'], R),
          'base': '그 시각 칸(09:00~09:30·09:30~10:00·10시대 …)의 과거 평균 유지율 — 그날 전 60일 5분 눈금 기록만(그날 자료 안 씀), 칸 사례 30 미만이면 모든 칸 평균. 기준선을 낼 수 없는 예측(첫날 등)은 견주기에서 뺌',
          'grade_rule': (R or {}).get('text') or '관찰 = 채점 5일 이상이고 기준선보다 브라이어가 낮음(개선 % > 0) · 미달 = 기준선보다 못함 · 자료 부족 = 5일 미만',
          'pass_rule': None if not R else dict((R.get('pass') or {}), how='다른 판 통과 기준 7개의 평균(theme/rules.json derivation — 2026-12-14 사용자 결정)',
                                                boards=[[b['board'], b['min_days'], b['min_imp_pct'], b['lb_q'], b['halves']] for b in ((R.get('derivation') or {}).get('boards') or [])]),
          'rule_note': rnote}
    return out[-30:], cal, vb


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--td', required=True); a = ap.parse_args()
    M, G = core.load_map(); layer_of = {g[0]: g[1] for g in G}; names = {g[0]: g[2] for g in G}
    os.makedirs(OUT, exist_ok=True)
    # 1) 일봉 잇기
    D = read_daily(a.td); added = set()
    for p in sorted(glob.glob(os.path.join(a.td, 'eod', '*.csv'))):
        d = os.path.basename(p)[:10]
        if d in D and len(D[d]) > 2000: continue
        for r in csv.DictReader(open(p, encoding='utf-8')):
            cl = fnum(r['close']); v = fnum(r['value'])
            if cl: D.setdefault(d, {})[r['code']] = (cl, v or 0.0)
        added.add(d[:7])
    if added and D: write_daily(a.td, D, months=added)
    days = sorted(D)
    # 2) 평소 비중
    base = {}
    if len(days) >= 20:
        last = days[-20:]; tots = [sum(v for cl, v in D[d].values()) for d in last]
        for gid, layer, name, codes in G:
            sh = [100.0 * sum(D[d].get(c, (0, 0))[1] for c in codes) / t for d, t in zip(last, tots) if t]
            if sh and sum(sh) > 0: base[gid] = round(sum(sh) / len(sh), 5)
        json.dump({'asof': days[-1], 'days': len(last), 'note': '묶음별 시장 거래대금 비중(%)의 직전 20거래일 평균 — 실시간 쏠림 배수의 분모', 'share': base},
                  open(os.path.join(ROOT, 'theme', 'data', 'base.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    # 3) 강세 유지 표
    H = load_grp5(a.td); rt_days = [d for d in sorted(H) if H[d][0] == 'rt' and len(H[d][1]) >= 60]; hist_days = [d for d in sorted(H) if H[d][0] == 'hist']
    use = rt_days[-60:] if len(rt_days) >= 20 else (hist_days + rt_days)[-40:]
    tab, n_ep = surv_table(H, layer_of, use)
    n_rec = sum(c['n'] for L in tab.values() for b in L.values() for c in b.values())
    # 4)·5) 관계
    pd_, n_dd, d0, d1 = day_pairs(D, G, names) if len(days) >= 60 else ({}, 0, None, None)
    pi = intra_pairs(H, G, use) if use else {}
    # 6) 채점   7) 최근 날짜 시간표
    sc, cal, vb = score_preds(a.td, H)
    recent = []
    for d in sorted(H)[-5:]:
        src, T5, ST, SC = H[d]; rows = []
        for g, st in ST.items():
            if 2 not in st: continue
            ep = [e for ix, end in sess_split(T5) for e in core.episodes([T5[i] for i in ix], [st[i] for i in ix])]
            mins = sum(b - a + 5 for a, b in ep)
            if mins >= 30: rows.append([g, mins, [[int(a), int(b)] for a, b in ep]])
        rows.sort(key=lambda r: -r[1]); recent.append({'date': d, 'src': src, 'from': core.min2hm(T5[0]), 'to': core.min2hm(T5[-1]), 'top': rows[:40]})
    J = {'asof': datetime.now(KST).strftime('%Y-%m-%d %H:%M'), 'map_asof': M.get('theme_asof'),
         'def': {'w': core.W, 'strong': core.STRONG, 'weak': core.WEAK, 'rel': core.REL, 'gap': core.GAP_MIN},
         'groups': {g[0]: [g[2], g[1], len(g[3])] for g in G}, 'stocks': {c: v[0] for c, v in M['stocks'].items()},
         'daily': {'days': len(days), 'from': days[0] if days else None, 'to': days[-1] if days else None},
         'surv': {'days': len(use), 'rt_days': len(rt_days), 'hist_days': len(hist_days), 'used_src': 'rt' if len(rt_days) >= 20 else 'hist+rt', 'from': use[0] if use else None, 'to': use[-1] if use else None,
                  'episodes': n_ep, 'records': n_rec, 'table': tab, 'buckets': core.BUCKET_KO},
         'pairs_day': {'days': n_dd, 'from': d0, 'to': d1, 'by': pd_}, 'pairs_intra': {'days': len(use), 'by': pi},
         'score': {'days': sc, 'calib': cal, 'vs_base': vb}, 'recent': recent}
    p = os.path.join(OUT, 'theme.json'); json.dump(J, open(p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    # 실시간 중계의 마지막 값 사본(last.json) — 중계에 붙지 못하는 화면(claude.ai 대시보드)과 웹판의 첫 그림에 쓴다. 못 받으면 앞의 사본을 그대로 둔다
    try:
        import urllib.request
        lj = json.loads(urllib.request.urlopen(urllib.request.Request('https://kospi-rt-relay.june1579.workers.dev/last?ch=theme', headers={'User-Agent': 'theme-analyze'}), timeout=20).read().decode())
        if (lj.get('tick') or {}).get('rows'):
            json.dump({'saved': datetime.now(KST).strftime('%Y-%m-%d %H:%M'), 'tick': lj['tick'], 'series': lj.get('series')}, open(os.path.join(OUT, 'last.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            print('마지막 실시간 값 사본', lj['tick'].get('date'), lj['tick'].get('at'))
    except Exception as e: print('마지막 실시간 값 사본 실패(앞의 것 유지):', type(e).__name__, str(e)[:80])
    print('일봉', len(days), '일 · 평소 비중', len(base), '묶음 · 유지 표: 날짜', len(use), '(실시간', len(rt_days), '· 과거 분봉', len(hist_days), ') 강세 구간', n_ep, '· 눈금 사례', n_rec,
          '· 일별 관계', len(pd_), '묶음 · 장중 흐름', len(pi), '묶음 · 채점', len(sc), '일 ·', os.path.getsize(p) // 1024, 'KB')


if __name__ == '__main__':
    main()

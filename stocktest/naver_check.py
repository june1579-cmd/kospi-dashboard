#!/usr/bin/env python3
"""네이버 1분봉 · 일봉이 분봉 묶음(lead-data)과 같은 값을 주는지 점검하고, 맞는 읽는 법으로 12/4~ 시험 값을 만든다.
기준 값(분봉 묶음과 같은 뜻: 그 분의 첫 체결가 = 'op'):
  ① lead-data 12/1~12/3 npz 의 op (09:00 = 시가, 11:00 · 15:15 = 그 분 1분봉의 시가)
  ② 연구소 1분봉(paper-data bars/stk 종목 55개, bars/etfx KODEX 인버스)과 reach-bars bars/etf(KODEX 200) 의 '그 분 봉의 시가'
     — 먼저 ①과 12/1~12/3 에 같은지 확인한 뒤에만 12/4~ 기준으로 쓴다.
네이버 후보: 09:00 = 일봉 시가 / 09:00 봉 값, 11:00 · 15:15 = 그 시각 봉 값 / 1분 앞 봉 값.
정확히 같은 비율이 가장 높은 후보를 고른다. 같음 80% 이상 · 1호가 안 95% 이상이면 '같은 값'(exact),
그보다 못해도 1호가 안 85% 이상이면 '근사'(approx: 그 시각 직전 마지막 체결가라 다음 분 첫 체결가와 호가 1칸쯤 다를 수 있음 —
차이를 %로 재서 함께 남김), 그 아래면 '확인 불가'."""
import argparse, csv, glob, gzip, json, os
from collections import defaultdict
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument('--naver', required=True)
ap.add_argument('--lead', required=True)
ap.add_argument('--stk', required=True)
ap.add_argument('--etfx', required=True)
ap.add_argument('--retf', required=True)
ap.add_argument('--codes', required=True, help='시험에 쓸 종목 · ETF 코드(한 줄에 하나)')
ap.add_argument('--first', default='2026-12-04')
ap.add_argument('--last', default='2026-12-10')
ap.add_argument('--out', required=True)
A = ap.parse_args()
SLOTS = (900, 1100, 1515)
ETFS = ('069500', '114800')


def tick(code, p):
    if code in ETFS: return 1 if p < 2000 else 5
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim: return t
    return 1000


def dash(d8): return f'{d8[:4]}-{d8[4:6]}-{d8[6:]}'


def minus1(h):  # HHMM - 1분
    m = (h // 100) * 60 + h % 100 - 1
    return (m // 60) * 100 + m % 60


# ---------- 네이버
NM = defaultdict(list)  # (code, date) -> [(hhmm, close)] 시각 순
with gzip.open(os.path.join(A.naver, 'naver_min.csv.gz'), 'rt', encoding='utf-8') as f:
    for r in csv.DictReader(f):
        NM[(r['code'], dash(r['date']))].append((int(r['hhmm']), float(r['close'])))
for k in NM: NM[k].sort()
ND = {}
for r in csv.DictReader(open(os.path.join(A.naver, 'naver_day.csv'), encoding='utf-8')):
    try: ND[(r['code'], dash(r['date']))] = float(r['open'])
    except ValueError: pass


def at(lst, h):  # 정확히 그 시각 봉의 값
    for t, c in lst:
        if t == h: return c
        if t > h: break
    return None


def le(lst, h):  # 그 시각까지의 마지막 봉 값
    v = None
    for t, c in lst:
        if t <= h: v = c
        else: break
    return v


def nav_cands(code, d):
    lst = NM.get((code, d), [])
    out = {900: {'일봉 시가': ND.get((code, d)), '09:00 봉 값': at(lst, 900)}}
    for s in (1100, 1515):
        out[s] = {f'{s // 100:02d}:{s % 100:02d} 봉까지 마지막 값': le(lst, s),
                  f'{minus1(s) // 100:02d}:{minus1(s) % 100:02d} 봉까지 마지막 값': le(lst, minus1(s))}
    nb = sum(1 for t, _ in lst if 900 <= t <= 1530)
    return out, nb


# ---------- 기준 ① lead-data
REF = {}  # (src, code, date, slot) -> 값
for fn in sorted(glob.glob(os.path.join(A.lead, '*', '*.npz'))):
    z = np.load(fn, allow_pickle=False); d = dash(str(z['date']))
    ti = {int(x): i for i, x in enumerate(z['t'])}
    for j, c in enumerate(z['codes']):
        for s in SLOTS:
            v = float(z['op'][j, ti[s]])
            if v > 0: REF[('lead', str(c), d, s)] = v
    for j, c in enumerate(z['etf_codes']):
        for s in SLOTS:
            v = float(z['etf_op'][j, ti[s]])
            if v > 0: REF[('lead', str(c), d, s)] = v


# ---------- 기준 ② 연구소 · reach 1분봉(그 분 봉의 시가)
def load_bar_open(path, src, only=None):
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if only and r['code'] not in only: continue
            h = int(r['time']) // 100
            if h in SLOTS:
                REF[(src, r['code'], r['date'], h)] = float(r['o'])


load_bar_open(A.stk, 'stk')
load_bar_open(A.etfx, 'etfx', {'114800'})
load_bar_open(A.retf, 'reach', {'069500'})


def cmp(pairs):
    """pairs = [(code, 후보값, 기준값)] → 같음 · 1호가 안 비율"""
    ok = [(c, a, b) for c, a, b in pairs if a is not None and b is not None]
    if not ok: return dict(n=0)
    same = sum(1 for c, a, b in ok if abs(a - b) < 1e-6)
    near = sum(1 for c, a, b in ok if abs(a - b) <= tick(c, b) + 1e-6)
    err = np.array([(a - b) / b * 100 for c, a, b in ok])
    return dict(n=len(ok), same=round(same / len(ok), 4), within_1tick=round(near / len(ok), 4),
                worst_ticks=round(max(abs(a - b) / tick(c, b) for c, a, b in ok), 1),
                err_mean_pct=round(float(err.mean()), 4), err_sd_pct=round(float(err.std(ddof=1)), 4) if len(err) > 1 else None,
                err_absmean_pct=round(float(np.abs(err).mean()), 4), err_abs95_pct=round(float(np.percentile(np.abs(err), 95)), 4))


rep = dict(step1_sources_vs_lead={}, step2_naver={}, chosen={}, rule='exact = 같음 0.80 이상 · 1호가 안 0.95 이상 / approx = 1호가 안 0.85 이상')
lead_days = sorted({k[2] for k in REF if k[0] == 'lead'})
# ① 연구소 · reach 1분봉이 lead 와 같은 뜻인가(12/1~12/3)
for src in ('stk', 'etfx', 'reach'):
    for s in SLOTS:
        pairs = [(k[1], REF[k], REF.get(('lead', k[1], k[2], s))) for k in REF if k[0] == src and k[3] == s and k[2] in lead_days]
        rep['step1_sources_vs_lead'][f'{src} {s}'] = cmp(pairs)
src_ok = {src: all(rep['step1_sources_vs_lead'][f'{src} {s}'].get('same', 0) >= 0.8 for s in SLOTS) for src in ('stk', 'etfx', 'reach')}
rep['step1_ok'] = src_ok

# ② 네이버 후보 vs 기준(lead 날짜는 lead, 그 뒤는 쓸 수 있는 연구소 · reach 1분봉)
cand_pairs = defaultdict(list)
for (code, d), lst in NM.items():
    cands, _ = nav_cands(code, d)
    for s in SLOTS:
        if d in lead_days: ref = REF.get(('lead', code, d, s))
        else:
            ref = None
            for src in ('stk', 'etfx', 'reach'):
                if src_ok[src] and (src, code, d, s) in REF: ref = REF[(src, code, d, s)]; break
        if ref is None: continue
        for name, v in cands[s].items():
            cand_pairs[(s, name)].append((code, v, ref))
for (s, name), pairs in sorted(cand_pairs.items()):
    rep['step2_naver'][f'{s} {name}'] = cmp(pairs)
for s in SLOTS:
    best = max(((name, r) for (ss, name), r in ((k, cmp(v)) for k, v in cand_pairs.items()) if ss == s and r.get('n')),
               key=lambda x: (x[1]['same'], x[1]['within_1tick']), default=(None, {}))
    grade = '' if not best[0] else 'exact' if best[1]['same'] >= 0.8 and best[1]['within_1tick'] >= 0.95 else \
        'approx' if best[1]['within_1tick'] >= 0.85 else ''
    rep['chosen'][str(s)] = dict(candidate=best[0], **best[1], usable=bool(grade), grade=grade)

# ---------- 12/4~ 시험 값: 연구소 · reach 1분봉이 있으면 그것(분봉 묶음과 같은 뜻), 없으면 고른 네이버 후보
codes = [c.strip() for c in open(A.codes, encoding='utf-8') if c.strip()]
dates = sorted({d for (_, d) in NM if A.first <= d <= A.last})
rows = []
for d in dates:
    for c in codes:
        cands, nb = nav_cands(c, d)
        row = dict(date=d, code=c, nbar_naver=nb)
        for s in SLOTS:
            v, src = None, ''
            for sname in ('stk', 'etfx', 'reach'):
                if src_ok[sname] and (sname, c, d, s) in REF: v, src = REF[(sname, c, d, s)], sname; break
            if v is None and rep['chosen'][str(s)]['usable']:
                v = cands[s].get(rep['chosen'][str(s)]['candidate'])
                src = ('naver' if rep['chosen'][str(s)]['grade'] == 'exact' else 'naver~') if v is not None else ''
            row[f'p{s}'] = v; row[f'src{s}'] = src
        rows.append(row)
os.makedirs(A.out, exist_ok=True)
with open(os.path.join(A.out, 'after_prices.csv'), 'w', encoding='utf-8', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
rep.update(after_dates=dates, after_rows=len(rows), after_missing={str(s): sum(1 for r in rows if r[f'p{s}'] is None) for s in SLOTS})
json.dump(rep, open(os.path.join(A.out, 'naver_check.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(rep, ensure_ascii=False, indent=1))

# 연구(보기 전용, 저장 없음) — 2026-12-28 사용자 "오늘 수익이 났던 모의투자 전부 분석"(장부 11건 + 상위 10위 종목 + 시험 중인 후보).
#   정식 엔진 함수로 ① 에이전트마다 시험 중인 변형 전부의 날마다 결과 ② 지금 설정의 거래 전부 ③ 오늘 이익 난 에이전트의 나오는 시각을 바꾼 결과 ④ 오늘의 1분 값 ⑤ 날마다 선물 등락을 뽑아 내려받는다.
import argparse, json, os, sys, time
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
from paper import agents as A, run as R
from paper.core import Data

ap = argparse.ArgumentParser()
for q in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'lead', 'out'): ap.add_argument('--' + q, required=True)
a = ap.parse_args(); t0 = time.time(); X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv, a.lead); dates = X.dates; last = dates[-1]; ix = {d: i for i, d in enumerate(dates)}; print('날', dates[0], '~', last, len(dates), flush=True)
st = json.load(open(os.path.join(ROOT, 'paper', 'state', 'champions.json'), encoding='utf-8')); champs = {q['id']: dict((st.get(q['id']) or {}).get('params') or q['default']) for q in A.AGENTS + [A.ENSEMBLE, A.TREND_PICK]}
WIN = ('reach_post', 'opt_cal', 'opt_short', 'opt_width', 'trend', 'm_basis', 'opt_dir', 'night', 'm_rngreg', 'm_clv', 'stocks'); KEYS = ('date', 'inst', 'name', 'side', 'dir', 't_in', 'px_in', 't_out', 'px_out', 'why', 'gross', 'cost', 'net', 'note', 'prem', 'dte')
meta, net, cnt, dr, today, ctr = [], [], [], [], [], {}
for ag in A.AGENTS + [A.ENSEMBLE, A.TREND_PICK]:
    aid = ag['id']; fn = (lambda p: R.ensemble_trades(X, p, champs, ctr, dates)) if aid == 'ensemble' else (lambda p: R.trend_pick_trades(X, p, ctr, dates)) if aid == 'trend_pick' else (lambda p: R.trades_of(X, ag, p, dates))
    V = A.variants(ag); ck = A.pkey(champs[aid]); done = False
    if ck not in {A.pkey(p) for p in V}: V = V + [champs[aid]]
    for p in V:
        tr = fn(p); x = np.full(len(dates), np.nan, np.float32); n = np.zeros(len(dates), np.uint8); g = np.zeros(len(dates), np.int8)
        for t in tr: i = ix[t['date']]; x[i] = t['net'] if np.isnan(x[i]) else x[i] + t['net']; n[i] += 1; g[i] = t['dir']
        k = len(meta); meta.append([aid, R.ptext(p), int(A.pkey(p) == ck)]); net.append(x); cnt.append(n); dr.append(g); today += [[k] + [t.get(q) for q in KEYS[1:]] for t in tr if t['date'] == last]
        if A.pkey(p) == ck and not done: ctr[aid] = tr; done = True
    print(f"{aid:12s} 변형 {len(V):4d} · 오늘 거래한 변형 {sum(1 for q in range(len(meta) - len(V), len(meta)) if cnt[q][-1]):4d} · 오늘 이익 {sum(1 for q in range(len(meta) - len(V), len(meta)) if cnt[q][-1] and net[q][-1] > 0):4d} · {time.time() - t0:.0f}초", flush=True)
# 나오는 시각을 바꿔 보기(다른 조건 그대로): 낮 15분마다 · 저녁 15분마다
hm = lambda m: m // 60 * 10000 + m % 60 * 100; T_DAY = [hm(m) for m in range(9 * 60 + 15, 15 * 60 + 31, 15)] + [154400]; T_EVE = [hm(m) for m in range(18 * 60 + 15, 20 * 60, 15)] + [195500]; alt = {}
for aid in WIN + ('base_short', 'base_long', 'kospi_sig', 'trend_pick'):
    if aid == 'trend_pick': continue
    ag = A.BY_ID[aid]; p = champs[aid]; alt[aid] = {}
    for T in (T_EVE if aid == 'night' else T_DAY):
        v = [None] * len(dates)
        for i, d in enumerate(dates):
            try: pls = [dict(pl, t_out=T) for pl in (ag['plans'](X, d, p) or []) if pl and pl['t_in'] < T]
            except Exception: pls = []
            r = R.run_plans(X, d, pls)
            if r: v[i] = round(sum(t['net'] for t in r), 4)
        alt[aid][str(T)] = v
    print('나오는 시각', aid, f'{time.time() - t0:.0f}초', flush=True)
bars = {}
for inst in sorted({t['inst'] for tr in ctr.values() for t in tr if t['date'] == last and not t['inst'].startswith('OPT')} | {'FUT', 'NFUT', 'K200', 'INV'}):
    b = X.day(inst, last)
    if b is not None: bars[inst] = dict(name=b.name, pc=b.pc, synth=bool(b.synth), t=[int(v) for v in b.t], o=[float(v) for v in b.o], h=[float(v) for v in b.h], l=[float(v) for v in b.l], c=[float(v) for v in b.c])
D = X.O.day(last); opt = {}
for code, cd in (D or {}).get('codes', {}).items():
    if cd['exp'] == last and cd['K'] in (780., 785., 790., 795., 800.): opt[f"{cd['cp']}{cd['K']:g}"] = dict(kind=cd['kind'], t=[int(v) for v in cd['t']], o=[float(v) for v in cd['o']], c=[float(v) for v in cd['c']], v=[float(v) for v in cd['v']])
day = []
for d in dates:
    f = X.day('FUT', d)
    if f is None: day.append([d] + [None] * 8); continue
    at = lambda T: f.at(T); i0 = int(np.searchsorted(f.t, 90000)); i1 = int(np.searchsorted(f.t, 154500, 'right')); day.append([d, f.pc and float(f.pc), float(f.o[i0]), at(100000), at(151500), float(f.c[i1 - 1]), float(f.h[i0:i1].max()), float(f.l[i0:i1].min()), X.trend_prev(d, 'vote3')])
os.makedirs(a.out, exist_ok=True)
json.dump(dict(dates=dates, meta=meta, today=today, keys=KEYS[1:], champ={k: [[t.get(q) for q in KEYS] for t in v] for k, v in ctr.items()}, ckeys=KEYS, alt=alt, bars=bars, opt=opt, day=day, ctext={k: R.ptext(v) for k, v in champs.items()}), open(os.path.join(a.out, 'winners.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
np.savez_compressed(os.path.join(a.out, 'winners.npz'), net=np.array(net), cnt=np.array(cnt), dir=np.array(dr)); print('끝 — 변형', len(meta), '· 오늘 거래', len(today), f'· {time.time() - t0:.0f}초')

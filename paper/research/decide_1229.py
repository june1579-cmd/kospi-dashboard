# 연구(보기 전용, 저장 없음) S-1229A — 2026-12-29 사용자 "10시가 아니라 10:10분까지 분단위로 결정시각을 조정해서 결과 보고".
#   10시 규칙의 결정 시각 T 를 10:00~10:10 으로 1분씩 옮김: T:00 앞의 마지막 외국인 선물 누적 부호 → T+1분 봉 시가에 한 칸 불리하게 → 정식과 같은 나오는 법.
#   셈은 정식 함수(sig_at · pull_bar · minute_vals · simulate)를 그대로 쓰고 시각만 바꾼다. T = 10:00 은 정식 after10.json · top.json 과 모든 칸을 견준다.
import argparse, json, os, sys, time
from bisect import bisect_left
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
from paper import a10lib as L, agents as A, top10 as TT
from paper.after10 import TG, _day, _won
from paper.core import Data, simulate

ap = argparse.ArgumentParser()
for q in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'lead', 'top', 'out'): ap.add_argument('--' + q, required=True)
ap.add_argument('--to', type=int, default=610); a = ap.parse_args(); t0 = time.time(); say = lambda *x: print(f'[{time.time() - t0:4.0f}초]', *x, flush=True)
MS = list(range(600, a.to + 1))                              # 덧붙임 1: --to 630 이면 10:30 까지
HOW = [('close', None)] + [('pull', z) for z in L.PULL] + [('back', z) for z in L.BACK]; key = lambda h, z: h if z is None else f'{h}:{z:g}'
END = {tg: A.A10_TGT[tg][1] for tg in A.A10_TGT}
X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv, a.lead); ds = [d for d in X.dates if d >= A.A10_FROM]; say('날', ds[0], '~', ds[-1], len(ds))


def one(day, fl, m, ss, sp, end, how, size):
    """한 거래: m = 결정한 분(자정부터), ss = 신호의 방향, sp = 값의 방향(인버스 ETF 를 살 때만 다름). [들어간 시각, 값, 나온 시각, 값, 순수익 %, 까닭] 또는 None"""
    t_in = int(L.hms((m + 1) * 60)); k0 = bisect_left(day.t, t_in)
    if k0 >= len(day.t) - 1: return None
    t_out, why = int(end), 'c'
    if how == 'pull':
        j = L.pull_bar(day.t, day.h, day.l, k0, sp, size)
        if j is not None: t_out, why = L.out_after_bar(day.t, j, end), 'p'
    elif how == 'back':
        ms, x = L.minute_vals(fl[0], fl[1], m0=m); ref = V(fl, m)
        for q, v in zip(ms, x):
            if v != v: continue
            ref = max(ref, v) if ss > 0 else min(ref, v)
            if ss * (ref - v) >= size: t_out, why = L.out_after_minute(int(q), end), 'b'; break
    if t_out <= int(day.t[k0]): return None
    r = simulate(day, sp, t_in, t_out)
    return None if r is None else [r['t_in'], r['px_in'], r['t_out'], r['px_out'], r['net'], why, r]


sub_of = {}
def V(fl, m): return L.sig_at(fl[0], fl[1], T=m * 60, stale=L.STALE_SUB if sub_of.get(id(fl)) else L.STALE_SIG)
S = lambda v: 0 if not v else (1 if v > 0 else -1)

off = {t['id']: {q['d']: q for q in t['days']} for t in json.load(open(os.path.join(ROOT, 'docs', 'paper', 'data', 'after10.json'), encoding='utf-8'))['targets']}
OUT = dict(ms=MS, how=[key(*h) for h in HOW], days={}, px={}, chk={}); bad = n = 0; FL = {}
for d in ds:
    fl, sb = A.a10_flow(X, d)
    if fl is None or not len(fl[0]): say(d, '기록 없음'); continue
    sub_of[id(fl)] = bool(sb); FL[d] = fl; v = {m: V(fl, m) for m in range(585, 651)}; rec = dict(sub=int(bool(sb)), off=int(d in off['fut']), v={str(m): None if q is None else int(round(q)) for m, q in v.items()}, t={})
    for tg, nm, mult, unit in TG:
        day = _day(X, tg, d); rec['t'][tg] = {}
        if day is None: continue
        for m in MS:
            s = S(v[m])
            if not s or (tg == 'sam' and s < 0): rec['t'][tg][str(m)] = None; continue
            o = {}
            for h, z in HOW:
                r = one(day, fl, m, s, s, END[tg], h, z)
                if r is not None: o[key(h, z)] = [r[0], r[1], r[2], r[3], r[4], _won(day, r[6], s, mult), r[5]]
            rec['t'][tg][str(m)] = o
        g = [(int(t), float(p), float(c)) for t, p, c in zip(day.t, day.o, day.c) if 95500 <= t <= 104500]; OUT['px'].setdefault(d, {})[tg] = g + [[int(day.t[-1]), float(day.o[-1]), float(day.c[-1])]]
        w = off[tg].get(d); q = rec['t'][tg].get('600')                                   # 정식과 견줌
        if (w is None) != (not q): bad += 1; say('정식과 거래 유무가 다름', d, tg); continue
        if w:
            for h, z in HOW:
                e = w['x']['close'] if h == 'close' else w['x'][h].get(f'{z:g}'); y = q.get(key(h, z)); n += 1
                if (e is None) != (y is None) or (e and (abs(e[2] - y[4]) > 1e-9 or e[3] != y[5] or abs(e[1] - y[3]) > 1e-9 or w['side'] != S(v[600]))): bad += 1; say('정식과 다름', d, tg, h, z, e, y)
    # 지켜보며 조정하는 방식(종가까지만)
    ad = {}
    for tg, nm, mult, unit in TG:
        day = _day(X, tg, d)
        if day is None or MS[-1] != 610: continue                                        # 10:10 까지일 때만(덧붙임 1 에서는 보지 않음)
        ok = lambda s: s and not (tg == 'sam' and s < 0); I = lambda m: int(L.hms((m + 1) * 60)); sg = {m: S(v[m]) for m in MS}
        def seq(stop):                                     # 갈아타기(stop=False) · 나오기만(stop=True): 거래마다 [방향, 들어감, 나옴, 순수익]
            pos, m0, tr = 0, None, []
            for m in MS:
                s = sg[m]
                if not s or s == pos: continue
                if pos: r = simulate(day, pos, I(m0), I(m)) if ok(pos) else None; tr += [[pos, r['t_in'], r['t_out'], r['net']]] if r else []
                if pos and stop: return tr
                pos, m0 = s, m
            if pos and ok(pos): r = simulate(day, pos, I(m0), END[tg]); tr += [[pos, r['t_in'], r['t_out'], r['net']]] if r else []
            return tr
        def at(m, s):
            r = simulate(day, s, I(m), END[tg]) if ok(s) else None; return [[s, r['t_in'], r['t_out'], r['net']]] if r else []
        z = [q for q in (v[m] for m in MS) if q is not None]; o = dict(갈아타기=seq(False), 나오기만=seq(True), 내내같을때=at(610, sg[610]) if len({sg[m] for m in MS if v[m] is not None}) == 1 and z else [], 평균=at(610, S(float(np.mean(z)))) if z else [])
        for N in (100, 200, 300, 500): m = next((m for m in MS if v[m] is not None and abs(v[m]) >= N), None); o[f'처음{N}'] = at(m, sg[m]) if m else []
        ad[tg] = o
    rec['ad'] = ad; OUT['days'][d] = rec
OUT['chk']['after10'] = dict(n=n, bad=bad); say('정식(after10.json)과 견준 칸', n, '다른 칸', bad)

# 상위 10위 고정 명단
top = json.load(open(os.path.join(ROOT, 'docs', 'paper', 'data', 'top.json'), encoding='utf-8')); N = json.load(open(os.path.join(a.top, 'names.json'), encoding='utf-8')); TN = dict(top['names']) if isinstance(top['names'], list) else top['names']; ck = {f'pull:{z:g}': f'p{z:g}' for z in L.PULL} | {f'back:{z:g}': f'b{z:g}' for z in L.BACK}
B36 = TT.B36; LST = {}; n2 = bad2 = 0
for g in top['g']:
    for k in g['fix']:
        q = TN[k]; LST[k] = dict(g=g['id'], nm=q['nm'], d={})
        for d in top['days']:
            p = os.path.join(a.top, 'days', d[:7], d + '.npz'); fl = FL.get(d)
            if fl is None or not os.path.exists(p): continue
            if d not in OUT.setdefault('_b', {}): b = TT.Bars.load(p); b.close_by(TT.krx(d)); OUT['_b'][d] = b
            b = OUT['_b'][d]; row = {}
            for m in MS:
                s = S(V(fl, m))
                if not s or not TT.trades(g['id'], s): continue
                code = q['code'] if g['id'] != 'inv' or s > 0 else q['inv']; gg = 'inv' if g['id'] == 'inv' and s < 0 else 'etf' if g['id'] == 'inv' else g['id']; day = b.day(code, gg)
                if day is None: continue
                sp = 1 if g['id'] == 'inv' else s; tg = TT.TGT[gg]; o = {}
                for h, z in HOW:
                    r = one(day, fl, m, s, sp, END[tg], h, z)
                    if r is not None: o[key(h, z)] = r[4]
                row[str(m)] = o
            LST[k]['d'][d] = row; w = q['p'][top['days'].index(d)]; w = w and w[0]; y = row.get('600')      # 정식 표와 견줌
            if (not w) != (not y): bad2 += 1; say('표와 거래 유무가 다름', d, k); continue
            if w:
                for h, e in y.items():
                    c = '.' if h == 'close' else w[1][ck_i] if (ck_i := top['ck'].index(ck[h])) >= 0 else '.'; ref = (w[0][-1] if c == '.' else w[0][B36.index(c)]) / 1e4; n2 += 1
                    if abs(ref - round(e, 4)) > 6e-5: bad2 += 1; say('표와 다름', d, k, h, ref, e)
OUT.pop('_b', None); OUT['top'] = LST; OUT['chk']['top'] = dict(n=n2, bad=bad2); say('상위 10위 표(top.json)와 견준 칸', n2, '다른 칸', bad2)
os.makedirs(a.out, exist_ok=True); json.dump(OUT, open(os.path.join(a.out, 'decide.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
for tg in ('fut', 'sam', 'sf'):
    for m in MS:
        z = [r['t'][tg][str(m)]['close'][4] for d, r in OUT['days'].items() if r['off'] and r['t'][tg].get(str(m)) and 'close' in r['t'][tg][str(m)]]; say(tg, f'{m // 60}:{m % 60:02d}', len(z), sum(q > 0 for q in z), round(sum(z), 2))
if bad or bad2: raise SystemExit('정식과 다른 칸이 있음 — 결과를 쓰지 말 것')

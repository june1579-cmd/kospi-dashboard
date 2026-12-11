#!/usr/bin/env python3
"""모의투자 연구소 R-36(2026-12-11 회차): 테마 강세 대장주(theme)는 왜 지는가.
backlog.json R-36 의 pre 에 계산 전에 적은 판정 그대로 계산한다(결과를 본 뒤 방법을 고치지 않음).
읽기만 함 — 장부·지금 설정·규칙·웹판을 바꾸지 않는다. GitHub Actions(paper-research-1211b 가지)에서만 돈다."""
import argparse, json, math, os, sys, time
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from paper.core import Data
from paper import agents as A
from paper.run import trades_of, run_plans

ap = argparse.ArgumentParser()
for k in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'out'): ap.add_argument('--' + k, default=None)
a_ = ap.parse_args(); os.makedirs(a_.out, exist_ok=True)
T0 = time.time()
CUT = '2026-11-06'                          # paper.json 의 theme cut(앞 ~11-05 · 뒤 11-06~)
r3 = lambda v: None if v is None or not np.isfinite(v) else round(float(v), 3)


def tstat(x):
    x = np.asarray(x, float)
    if len(x) < 3 or x.std(ddof=1) == 0: return None
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))


def sm(x):
    x = np.asarray(x, float)
    return dict(n=int(len(x)), mean=r3(x.mean()) if len(x) else None, sum=r3(x.sum()) if len(x) else None,
                hit=r3(100 * (x > 0).mean()) if len(x) else None, t=r3(tstat(x)))


X = Data(a_.bars, a_.pdata, a_.flow, a_.theme, a_.deriv); dates = X.dates
ag = A.BY_ID['theme']; P0 = dict(ag['default'])
print('분봉', dates[0], '~', dates[-1], len(dates), '일 · 처음 설정', P0, flush=True)
OUT = dict(built=time.strftime('%Y-%m-%d %H:%M'), agent='theme', default=P0, cut=CUT,
           note='모의 거래 연구 결과이며 투자 권유가 아닙니다. 수익률은 거래별 %의 단순 평균·합.')

# ① 처음 설정 · ② 손절만 없앤 것
tr3 = trades_of(X, ag, P0, dates)
P_ns = dict(P0, sl=0); tr0 = trades_of(X, ag, P_ns, dates)
print('처음 설정', len(tr3), '건 · 손절 없음', len(tr0), '건', flush=True)

rows = []
for t in tr0:
    d = t['date']; day = X.day(t['inst'], d); k = X.day('K200', d)
    kr = run_plans(X, d, [dict(inst='K200', side=1, t_in=t['t_in'], t_out=P0['t_out'])])
    kg = kr[0]['gross'] if kr else np.nan; kn = kr[0]['net'] if kr else np.nan
    o0 = float(day.o[0]) if day is not None and len(day.o) else np.nan
    pre = day.at(t['t_in']) if day is not None else None
    runup = (pre / o0 - 1) * 100 if (pre and o0 and np.isfinite(o0)) else np.nan          # 그날 시가 → 들어가기 직전 값
    gapk = (float(k.o[0]) / k.pc - 1) * 100 if (k is not None and k.pc) else np.nan          # KODEX 200 갭
    gaps = (o0 / day.pc - 1) * 100 if (day is not None and day.pc and np.isfinite(o0)) else np.nan
    m3 = next((u for u in tr3 if u['date'] == d and u['inst'] == t['inst']), None)
    rows.append(dict(date=d, inst=t['inst'], name=t.get('name'), gross=t['gross'], net=t['net'], cost=t['cost'],
                     k_gross=kg, k_net=kn, ex=t['gross'] - kg if np.isfinite(kg) else np.nan,
                     runup=runup, gap_k=gapk, gap_s=gaps, sl3_net=m3['net'] if m3 else None, sl3_gross=m3['gross'] if m3 else None,
                     sl3_why=m3['why'] if m3 else None, note=t.get('note')))

G = lambda key, rs: [r[key] for r in rs if r[key] is not None and np.isfinite(r[key])]
seg = dict(all=rows, front=[r for r in rows if r['date'] < CUT], back=[r for r in rows if r['date'] >= CUT])
res = {}
for nm, rs in seg.items():
    res[nm] = dict(sl0_gross=sm(G('gross', rs)), sl0_net=sm(G('net', rs)), k200_gross=sm(G('k_gross', rs)), excess=sm(G('ex', rs)),
                   sl3_gross=sm(G('sl3_gross', rs)), sl3_net=sm(G('sl3_net', rs)),
                   stops=sum(1 for r in rs if r['sl3_why'] == 'stop'))
OUT['seg'] = res
# 이미 오른 폭 삼분위
ru = [r for r in rows if np.isfinite(r['runup']) and np.isfinite(r['ex'])]
q = np.quantile([r['runup'] for r in ru], [1 / 3, 2 / 3]) if len(ru) >= 9 else [np.nan, np.nan]
terc = dict(low=[r for r in ru if r['runup'] <= q[0]], mid=[r for r in ru if q[0] < r['runup'] <= q[1]], high=[r for r in ru if r['runup'] > q[1]])
OUT['runup'] = dict(cuts=[r3(q[0]), r3(q[1])], **{k: dict(runup=sm(G('runup', v)), excess=sm(G('ex', v)), gross=sm(G('gross', v)),
                                                         back_excess=sm(G('ex', [r for r in v if r['date'] >= CUT]))) for k, v in terc.items()})
# KODEX 200 갭 부호별(보고만)
OUT['gap_k'] = {k: dict(excess=sm(G('ex', v)), gross=sm(G('gross', v)), k200=sm(G('k_gross', v)))
                for k, v in (('down', [r for r in rows if r['gap_k'] < 0]), ('up', [r for r in rows if r['gap_k'] >= 0]))}
# 종목 자신의 갭(전날 종가 → 시가) 부호별(보고만)
OUT['gap_s'] = {k: dict(excess=sm(G('ex', v)), gross=sm(G('gross', v)))
                for k, v in (('down', [r for r in rows if np.isfinite(r['gap_s']) and r['gap_s'] < 0]), ('up', [r for r in rows if np.isfinite(r['gap_s']) and r['gap_s'] >= 0]))}
print('구간별', json.dumps(res, ensure_ascii=False), flush=True)

# ⑦ 꼴 144개 분포(참고만 — 고르지 않음)
V = A.variants(ag); vs = []
for p in V:
    tr = trades_of(X, ag, p, dates)
    if not tr: vs.append(dict(p=p, n=0)); continue
    x = np.array([u['net'] for u in tr]); g = np.array([u['gross'] for u in tr]); b = np.array([u['net'] for u in tr if u['date'] >= CUT])
    vs.append(dict(p=p, n=len(x), net=r3(x.mean()), gross=r3(g.mean()), back_n=len(b), back=r3(b.mean()) if len(b) else None))
ok = [v for v in vs if v['n']]
OUT['variants'] = dict(n=len(V), traded=len(ok), net_pos=sum(1 for v in ok if v['net'] > 0), gross_pos=sum(1 for v in ok if v['gross'] > 0),
                       back_pos=sum(1 for v in ok if v.get('back') is not None and v['back'] > 0),
                       net_median=r3(np.median([v['net'] for v in ok])) if ok else None,
                       by_T={str(T): r3(np.mean([v['gross'] for v in ok if v['p']['T'] == T])) for T in sorted({v['p']['T'] for v in ok})},
                       by_tout={str(T): r3(np.mean([v['gross'] for v in ok if v['p']['t_out'] == T])) for T in sorted({v['p']['t_out'] for v in ok})},
                       by_sl={str(s): r3(np.mean([v['gross'] for v in ok if v['p']['sl'] == s])) for s in sorted({v['p']['sl'] for v in ok})},
                       top5=sorted(ok, key=lambda v: -v['net'])[:5])
OUT['rows'] = [{k: (r3(v) if isinstance(v, float) else v) for k, v in r.items()} for r in rows]
OUT['took'] = round(time.time() - T0)
json.dump(OUT, open(os.path.join(a_.out, 'r36_1211.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
print('꼴', json.dumps({k: v for k, v in OUT['variants'].items() if k != 'top5'}, ensure_ascii=False))
print('오른 폭', json.dumps(OUT['runup'], ensure_ascii=False))
print('K200 갭', json.dumps(OUT['gap_k'], ensure_ascii=False))
print('종목 갭', json.dumps(OUT['gap_s'], ensure_ascii=False))
print('끝', OUT['took'], '초')

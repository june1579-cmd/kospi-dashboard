# '오늘 코스피200 선물 실시간'(paper/live10.py) 확인 — 지난 날의 5초 기록을 그날의 시각마다 넣어 보고, 끝난 뒤 상태를 정식 자료(docs/paper/data/a10p.json)와 견준다. 저장·주문 없음
#   python paper/research/live10_check.py --flow <flow 폴더> --bars <선물 1분봉 폴더> [--days 2026-12-24,...]
import argparse, csv, glob, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
import pandas as pd
from paper import live10 as V, a10p as P
ap = argparse.ArgumentParser(); ap.add_argument('--flow', required=True); ap.add_argument('--bars', required=True); ap.add_argument('--days', default=''); ap.add_argument('--dump', default='', help='화면 확인용: 시각마다의 글을 이 파일에 남김'); a = ap.parse_args(); DUMP = {}
J = json.load(open(os.path.join(ROOT, 'docs', 'paper', 'data', 'a10p.json'), encoding='utf-8')); J9 = (J.get('b') or {}).get('days') or {}; J = J['days']      # J9 = 10:09 결정의 같은 자료(연구 S-1229D)
fs = sorted(glob.glob(os.path.join(a.bars, '*.csv.gz'))); df = pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in fs], ignore_index=True).dropna(subset=['o', 'h', 'l', 'c']); df['t'] = df['time'].astype(int); ds = sorted(df['date'].unique())
days = [d for d in (a.days.split(',') if a.days else sorted(J)) if d in J]; bad = 0
def store(d, exact):
    p = [x for x in ds if x < d]; p = p[-1] if p else None
    g = df[df['date'] == p] if p else None; dfp = None if g is None else g[g['code'] == g.groupby('code')['v'].sum().idxmax()].copy()
    S = V.Store(d, p, dfp); rd = lambda s: open(os.path.join(a.flow, d[:7], d + s + '.csv'), encoding='utf-8').read() if os.path.exists(os.path.join(a.flow, d[:7], d + s + '.csv')) else None
    for s in ('', '_x', '_prog'):
        t = rd(s)
        if t: S.set_raw(s, t)
    t = rd('_money')
    if t:
        r = list(csv.DictReader(t.splitlines())); cs = [c for c in r[0] if c != 'ts']; S.set_series(dict(t=[x['ts'] for x in r], cols=cs, rows=[[None if x[c] in ('', None) else float(x[c]) for c in cs] for x in r]))
    if exact:                                              # 정식과 같은 1분봉을 넣는다 → 결과가 완전히 같아야 한다
        g = df[df['date'] == d]; g = g[g['code'] == g.groupby('code')['v'].sum().idxmax()]; S.code = str(g['code'].iloc[0]); S.old = {}
        for r in g.itertuples():
            m = r.t // 10000 * 60 + r.t // 100 % 100
            if V.M0 <= m <= V.M1: S.old[m] = [r.o, r.h, r.l, r.c]
        S.rawpx = []
    q = S.raw.get(('', 'f_frgn_ntby_qty')) or []; S.last['f'] = (q[-1][0], int(q[-1][1])) if q else None; S.last['px'] = (56700, 0.0, '확인'); return S
def flat(x, pre=''):
    if isinstance(x, dict): return {k2: v2 for k, v in x.items() for k2, v2 in flat(v, pre + '/' + str(k)).items()}
    if isinstance(x, list): return {k2: v2 for i, v in enumerate(x) for k2, v2 in flat(v, pre + '/' + str(i)).items()}
    return {pre: x}
for d in days:
    off = dict(s=J[d]['s'], c=J[d]['c'], t={'fut': J[d]['t'].get('fut')})
    for exact in (True, False):
        S = store(d, exact); m = V.state(S, 57000, 'x'); sel = m.get('sel') or {}; A, B = flat(off), flat(dict(s=sel.get('s'), c=sel.get('c'), t=sel.get('t')))
        dif = [(k, A.get(k), B.get(k)) for k in sorted(set(A) | set(B)) if A.get(k) != B.get(k)]
        if exact: bad += len(dif)
        if d in J9:                                        # 10:09 결정도 같은 방법으로
            z = m.get('b') or {}; A9, B9 = flat(dict(s=J9[d]['s'], c=J9[d]['c'], t=J9[d]['t']['fut'])), flat(dict(s=z.get('side'), c=z.get('c'), t=[z.get('sel')] + (z.get('ts') or []))); d9 = [(k, A9.get(k), B9.get(k)) for k in sorted(set(A9) | set(B9)) if A9.get(k) != B9.get(k)]
            if exact: bad += len(d9)
            print(d, '  10:09', z.get('ph'), 'v0', z.get('v0'), '· 견준 칸', len(A9), '· 다른 칸', len(d9), d9[:4] if exact or len(d9) < 5 else '', z.get('err') or '')
        e0, e1 = off['t']['fut'][0]['e'][-1], (sel['t']['fut'][0]['e'][-1] if sel else None)
        print(d, '정식 봉' if exact else '5초 봉 ', m['ph'], 'v0', m.get('v0'), '· 견준 칸', len(A), '· 다른 칸', len(dif), '· 종가까지', e0[2], '/', e1 and e1[2], '·', dif[:4] if exact or len(dif) < 5 else '')
    # 시각마다: 앞 시각의 답이 뒤에 뒤집히지 않는지(이미 나온 거래가 바뀌면 안 됨)
    S = store(d, True); seen = {}; seen9 = {}; flips = 0; n = 0; full = dict(S.old); L0 = {k: list(v) for k, v in S.raw.items()}
    for tn in list(range(35400, 36300, 20)) + list(range(36300, 56760, 60)):
        S.old = {k: v for k, v in full.items() if k * 60 <= tn}; m = V.state(S, tn, 'x'); n += 1; z = (m.get('b') or {}).get('sel')
        for k, h in ((z or {}).get('x') or {}).items():
            v = z['e'][h[0]][:3]
            if k in seen9 and seen9[k] != v: flips += 1; print('  10:09 바뀜', d, V.hms(tn), k, seen9[k], '→', v) if flips <= 5 else None
            seen9[k] = v
        if m['ph'] not in ('in', 'end'): assert tn < 36000 + 120 or m['ph'] == 'none', (tn, m['ph']); continue
        E = m['sel']['t']['fut'][0]; last = len(E['e']) - 1
        for k, h in E['x'].items():
            v = E['e'][h[0]][:3]
            if k in seen and seen[k] != v: flips += 1; print('  바뀜', d, V.hms(tn), k, seen[k], '→', v) if flips <= 5 else None
            seen[k] = v
    bad += flips; print('  시각마다', n, '번 · 나온 거래', len(seen), '+', len(seen9), '· 뒤에 바뀐 것', flips)
if a.dump:
    for d in days:
        S = store(d, True); full = dict(S.old); S.px = []
        for tn in (31500, 33000, 35990, 36030, 36120, 36250, 36400, 36570, 36650, 37000, 37300, 37500, 37900, 39700, 43300, 43800, 47000, 52000, 56000, 56820):
            S.old = {k: v for k, v in full.items() if k * 60 <= tn}; q = [x for x in S.raw[('', 'f_frgn_ntby_qty')] if x[0] <= tn]
            if not q or not S.old: continue
            S.last['f'] = (q[-1][0], int(q[-1][1])); S.last['px'] = (tn, float(S.old[max(S.old)][3]), '확인'); DUMP[f'{d} {V.hms(tn)}'] = V.state(S, tn, 'x')
    json.dump(DUMP, open(a.dump, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), allow_nan=False); print('남긴 글', len(DUMP))
print('다른 것 합계(정식 봉 기준)', bad); sys.exit(1 if bad else 0)

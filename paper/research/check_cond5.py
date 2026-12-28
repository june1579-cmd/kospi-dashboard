# 1위 조합 + 조건(S-1229C)을 더한 뒤 앞 자료와 견줌(시험 가지 전용 도우미). python check_cond5.py <앞 data> <새 data> <앞 state> <새 state> <앞 ledger> <새 ledger>
import json, os, sys
A, B, S0, S1, L0, L1 = sys.argv[1:7]; bad = 0; rd = lambda p: json.load(open(p, encoding='utf-8')); ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
from paper import a10c as C, a10p as P, top10 as T
def flat(x, pre=''):
    if isinstance(x, dict): return {k2: v2 for k, v in x.items() for k2, v2 in flat(v, pre + '/' + str(k)).items()} or {pre: {}}
    if isinstance(x, list): return {k2: v2 for i, v in enumerate(x) for k2, v2 in flat(v, pre + '/' + str(i)).items()} or {pre: []}
    return {pre: x}
def cmp(nm, a, b, skip=()):
    global bad; a, b = flat(a), flat(b); ok = lambda k: not any(s in k for s in skip); dif = [(k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if ok(k) and a.get(k) != b.get(k)]; bad += len(dif); print(nm, '견준 칸', sum(ok(k) for k in a), '· 다른 칸', len(dif), dif[:5])
cmp('after10.json', rd(A + '/after10.json'), rd(B + '/after10.json'), ('/built',))
a, b = rd(A + '/a10r.json'), rd(B + '/a10r.json'); add = b.pop('add', None); a.pop('add', None); cmp('a10r.json(앞에 있던 것)', a, b, ('/built',)); cmp('a10x.json', rd(A + '/a10x.json'), rd(B + '/a10x.json'), ('/built',))
a, b = rd(A + '/a10p.json'), rd(B + '/a10p.json'); n = d0 = 0
for d in a['days']:
    p, q = a['days'][d], b['days'][d]; n += 1; d0 += p['s'] != q['s'] or any(q['c'].get(k) != v for k, v in p['c'].items()) or set(p['t']) != set(q['t']) or any(not T.same(p['t'][g], q['t'][g]) for g in p['t'])
print('a10p.json 날', n, '· 앞에 있던 것이 달라진 날', d0, '· 정해 둔 18줄과', b['chk'], '· 더한 조합', {k: len(v) for k, v in b['adds'].items()}); bad += d0 + b['chk']['diff']
a, b = rd(A + '/top.json'), rd(B + '/top.json'); n = d0 = 0
def un(z, ck): return None if not z else {k: z[0][T.B36.index(z[1][i])] for i, k in enumerate(ck) if z[1][i] != '.'} | {'close': z[0][-1]}
for k, v in a['names'].items():
    for w in ('p', 'q'):
        for x, y in zip(v[w], b['names'][k][w]):
            x, y = ([x] if x and w == 'q' else x), ([y] if y and w == 'q' else y)
            if not x: n += 1; d0 += x != y; continue
            for g, h in zip(x, y): m, o = un(g, a['ck']), un(h, b['ck']); n += len(m or {}); d0 += sum(o.get(c) != z for c, z in (m or {}).items()) if o or not m else 1
print('top.json 칸', n, '· 다른 칸', d0, '· 종목 수', len(a['names']), len(b['names']), '· 다시 계산하면 달라지는 칸', b['redo']); bad += d0
n = d0 = 0
for k in a['names']:
    x, y = rd(f'{A}/top/{k}.json'), rd(f'{B}/top/{k}.json')
    for d, v in x['d'].items(): n += 1; q = y['d'][d]; d0 += any(q.get(z) != v[z] for z in v if z != 't') or (v['t'] is None) != (q['t'] is None) or (v['t'] is not None and not T.same(v['t'], q['t']))
print('top/<종목>.json 날', n, '· 앞에 있던 것이 달라진 날', d0); bad += d0
O = rd(os.path.join(ROOT, '_c5.json')) if os.path.exists(os.path.join(ROOT, '_c5.json')) else None
print('더한 기록', {tg: (add['tg'][tg]['base']['past']['sum'], add['tg'][tg]['top']['past']['sum'], {k: (add['tg'][tg]['one'][k]['past']['sum'], add['tg'][tg]['plus'][k]['past']['sum'], add['tg'][tg]['plus'][k]['past']['n'], add['tg'][tg]['plus'][k]['past']['win']) for k in add['tg'][tg]['plus']}) for tg in add['tg']})
n = d0 = 0                                                 # 창이 고르는 방식(a10p.pick)과 기록 모듈(a10y)이 같은가
p = rd(B + '/a10p.json')
for q in add['days']:
    for tg, r in q['r'].items():
        for z in p['adds'][tg]: n += 1; d0 += P.pick(p['days'][q['d']], tg, z['c']) != list(r['p'][z['id']])
        n += 1; d0 += P.pick(p['days'][q['d']], tg, C.COMBOS[tg][0]) != list(r['t'])
print('창의 고르기와 더한 기록을 견준 칸', n, '· 다른 칸', d0); bad += d0
r0, r1 = rd(S0 + '/registry.json'), rd(S1 + '/registry.json'); print('등록 장부 새 에이전트', [(k, v['reg']) for k, v in r1.items() if k not in r0])
for f in ('live.csv', 'live_opt.csv'): x, y = open(f'{L0}/{f}', encoding='utf-8').read(), open(f'{L1}/{f}', encoding='utf-8').read(); print(f, '같음' if x == y else '달라짐'); bad += x != y
print('다른 것 합계', bad); sys.exit(1 if bad else 0)

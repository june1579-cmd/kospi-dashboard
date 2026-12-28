# 10:09 를 더한 뒤 10:00 자료·장부·등록 장부가 앞과 같은지 견줌(시험 가지 전용 도우미). python check_1009.py <앞 data> <새 data> <앞 state> <새 state> <앞 ledger> <새 ledger>
import json, os, sys
A, B, S0, S1, L0, L1 = sys.argv[1:7]; bad = 0; rd = lambda p: json.load(open(p, encoding='utf-8'))
def flat(x, pre=''):
    if isinstance(x, dict): return {k2: v2 for k, v in x.items() for k2, v2 in flat(v, pre + '/' + str(k)).items()} or {pre: {}}
    if isinstance(x, list): return {k2: v2 for i, v in enumerate(x) for k2, v2 in flat(v, pre + '/' + str(i)).items()} or {pre: []}
    return {pre: x}
def cmp(nm, a, b, skip=()):
    global bad; a, b = flat(a), flat(b); ok = lambda k: not any(s in k for s in skip); dif = [(k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if ok(k) and a.get(k) != b.get(k)]; bad += len(dif); print(nm, '견준 칸', sum(ok(k) for k in a), '· 다른 칸', len(dif), dif[:5])
a, b = rd(A + '/after10.json'), rd(B + '/after10.json'); b9 = b.pop('b', None); cmp('after10.json(10:00)', a, b, ('/built', '/agents/'))
for f in ('after10_days.json', 'a10p.json', 'a10r.json', 'a10x.json'): cmp(f, rd(f'{A}/{f}'), rd(f'{B}/{f}'), ('/built',))
a, b = rd(A + '/top.json'), rd(B + '/top.json'); n0 = set(a['names']); more = [b['names'][k]['nm'] for k in b['names'] if k not in n0]
b2 = dict({k: v for k, v in b.items() if k != 'b'}, names={k: {x: y for x, y in v.items() if x not in ('q', 'nr9', 'pr9')} for k, v in b['names'].items() if k in n0}, g=[{k: v for k, v in g.items() if k != 'new9'} for g in b['g']]); cmp('top.json(10:00)', a, b2, ('/built', '/redo')); print('  10:09 새 10위에만 있는 종목', more)
n = d0 = 0
for k in n0:
    x, y = rd(f'{A}/top/{k}.json'), rd(f'{B}/top/{k}.json')
    for d, v in x['d'].items():
        n += 1; w = {z: q for z, q in (y['d'].get(d) or {}).items() if z not in ('b', 'cb')}; d0 += w != v
print('top/<종목>.json 날 수', n, '· 10:00 자료가 달라진 날', d0); bad += d0
if b9:
    print('10:09', {t['id']: (len(t['days']), sum(q['x']['close'][2] > 0 for q in t['days']), round(sum(q['x']['close'][2] for q in t['days']), 2), t['miss']) for t in b9['targets']}, '· 앞으로 시작', b9['live_from'], '· 등록', b9['reg'], '· 확인', b9['confirm']['n'], '· 에이전트', [(g['id'], g['grade'], g['reg'], g['live_from']) for t in b9['targets'] for g in t['agents']])
else: bad += 1; print('10:09 자료 없음')
r0, r1 = rd(S0 + '/registry.json'), rd(S1 + '/registry.json'); print('등록 장부: 새 에이전트', [(k, v['reg']) for k, v in r1.items() if k not in r0], '· 앞 에이전트가 바뀐 것', [k for k in r0 if r0[k] != r1.get(k)])
for f in ('live.csv', 'live_opt.csv'): x, y = open(f'{L0}/{f}', encoding='utf-8').read(), open(f'{L1}/{f}', encoding='utf-8').read(); print(f, '같음' if x == y else f'달라짐: {len(x.splitlines())} → {len(y.splitlines())}줄'); bad += x != y
print('다른 것 합계', bad); sys.exit(1 if bad else 0)

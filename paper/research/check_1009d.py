# 10:09 조합 기록(S-1229D)을 더한 뒤 앞 자료와 견줌(시험 가지 전용 도우미). python check_1009d.py <앞 data> <새 data> <앞 state> <새 state> <앞 ledger> <새 ledger>
import json, os, sys
A, B, S0, S1, L0, L1 = sys.argv[1:7]; bad = 0; rd = lambda p: json.load(open(p, encoding='utf-8')); ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
from paper import a10c as C, a10lib as L, a10p as P, a10y as Y, top10 as T
def flat(x, pre=''):
    if isinstance(x, dict): return {k2: v2 for k, v in x.items() for k2, v2 in flat(v, pre + '/' + str(k)).items()} or {pre: {}}
    if isinstance(x, list): return {k2: v2 for i, v in enumerate(x) for k2, v2 in flat(v, pre + '/' + str(i)).items()} or {pre: []}
    return {pre: x}
def cmp(nm, a, b, skip=('/built',)):
    global bad; a, b = flat(a), flat(b); ok = lambda k: not any(s in k for s in skip); dif = [(k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if ok(k) and a.get(k) != b.get(k)]; bad += len(dif); print(nm, '견준 칸', sum(ok(k) for k in a), '· 다른 칸', len(dif), dif[:5])
# 가. 10:00 쪽은 한 칸도 바뀌지 않아야 함
cmp('after10.json', rd(A + '/after10.json'), rd(B + '/after10.json')); cmp('after10_days.json', rd(A + '/after10_days.json'), rd(B + '/after10_days.json')); cmp('a10x.json', rd(A + '/a10x.json'), rd(B + '/a10x.json'))
a, b = rd(A + '/a10r.json'), rd(B + '/a10r.json'); new = {k: b.pop(k, None) for k in ('combo9', 'add9', 'cross')}; cmp('a10r.json(10:00 쪽)', a, b)
p0, p1 = rd(A + '/a10p.json'), rd(B + '/a10p.json'); p9 = p1.pop('b', None); cmp('a10p.json(10:00 쪽)', p0, p1)
a, b = rd(A + '/top.json'), rd(B + '/top.json'); q2 = {k: v.pop('q2') for k, v in b['names'].items()}; nb = {k: b['b'].pop(k) for k in ('c', 'tins')}; q9 = {k: (v.pop('q'), b['names'][k].pop('q')) for k, v in a['names'].items()}; cmp('top.json(10:00 쪽)', a, b)
# 나. 10:09 의 나오는 법 셋은 앞과 같아야 함(조건이 늘어 자리 번호만 달라짐)
un = lambda z, ck: None if not z else {k: z[0][T.B36.index(z[1][i])] for i, k in enumerate(ck) if z[1][i] != '.'} | {'close': z[0][-1]}; n = d0 = 0
for k, (x, y) in q9.items():
    for g, h in zip(x, y):
        if not g or not h: n += 1; d0 += g != h; continue
        m, o = un(g, a['ck']), un(h, a['ck']); n += len(m); d0 += sum(o.get(c) != z for c, z in m.items())
print('top.json 의 10:09 칸', n, '· 다른 칸', d0); bad += d0; n = d0 = 0; ex = 0
for k in q9:
    x, y = rd(f'{A}/top/{k}.json')['d'], rd(f'{B}/top/{k}.json')['d']; ex += set(x) != set(y)
    for d, v in x.items():
        w = y.get(d) or {}; n += 1; e, f = v.get('b'), w.get('b'); d0 += any(w.get(z) != v[z] for z in v if z != 'b')
        if not e or not f: d0 += e != f; continue
        d0 += e['p'] != f['p'] or e['r'] != f['r'] or e['e'][-1] != f['e'][-1] or any(j not in f['x'] or f['e'][f['x'][j][0]] != e['e'][z[0]] or f['x'][j][1:] != z[1:] for j, z in e['x'].items())
print('top/<종목>.json 날', n, '· 앞에 있던 것이 달라진 날', d0, '· 날짜가 다른 종목', ex); bad += d0 + ex
# 다. 10:09 조합 기록 = 연구에서 셈한 값
Q = new['cross']; n = d0 = 0; cell = lambda s: [s['n'], s['win'], s['sum'], s['lsum'] or 0]
for tg, t in new['add9']['tg'].items():
    c = Q['tg'][tg]['c']; rows = [(c['base'][1], t['base']['past']), (c['top'][1], t['top']['past'])] + [(c['one'][k][1], t['one'][k]['past']) for k in Y.IDS] + [(c['plus'][k][1], t['plus'][k]['past']) for k in Y.IDS]
    for w, s in rows: n += 1; z = [abs(x - y) > 6e-5 for x, y in zip(w, cell(s))]; d0 += any(z); print('  다름', tg, w, cell(s)) if any(z) else None
    c0 = rd(B + '/a10r.json')['add']['tg'][tg]; rows = [(c['base'][0], c0['base']), (c['top'][0], c0['top'])] + [(c['plus'][k][0], c0['plus'][k]) for k in Y.IDS]
    for w, s in rows: n += 1; z = [abs(x - y) > 6e-5 for x, y in zip(w, cell(s['past']))]; d0 += any(z); print('  다름 10:00', tg, w, cell(s['past'])) if any(z) else None
print('연구에서 셈한 값과 견준 줄', n, '· 다른 줄', d0, '· 10:09 날 수', len(new['add9']['days']), len(new['combo9']['days']), '· 앞으로의 첫날', new['add9']['fwd_from'], new['combo9']['fwd_from']); bad += d0
n = d0 = 0
for q in new['add9']['days']:
    for tg, r in q['r'].items():
        for z in p1['adds'][tg]: n += 1; d0 += P.pick(p9['days'][q['d']], tg, z['c'], L.TM9) != list(r['p'][z['id']])
        n += 1; d0 += P.pick(p9['days'][q['d']], tg, C.COMBOS[tg][0], L.TM9) != list(r['t'])
print('창의 고르기(10:09)와 더한 기록을 견준 칸', n, '· 다른 칸', d0, '· 정해 둔 18줄과', p9['chk']); bad += d0 + p9['chk']['diff'] + (p9['chk']['n'] < 700)
print('10:09 글', p9['txt'], p9['tin'], [x['txt'] for x in p9['cuts']['fut']][:3], [x['until'] for x in p9['cuts']['fut']]); print('조건 이름', [(c['nm'], c['sh'], c['proof']) for c in new['add9']['conds']]); print('1위 조합 글', {k: t['top']['txt'] for k, t in new['add9']['tg'].items()}); print('조합 글', [x['parts'] for x in new['combo9']['tg']['fut']['rows'][:2]])
print('종목의 10:09 늦게 들어간 칸', sum(1 for v in q2.values() for z in v if z), '· 조건이 있는 날', sum(1 for v in nb['c'].values() if v), '/', len(nb['c']), nb['tins'])
r0, r1 = rd(S0 + '/registry.json'), rd(S1 + '/registry.json'); print('등록 장부 새 에이전트', [(k, v['reg']) for k, v in r1.items() if k not in r0])
for f in ('live.csv', 'live_opt.csv'): x, y = open(f'{L0}/{f}', encoding='utf-8').read(), open(f'{L1}/{f}', encoding='utf-8').read(); print(f, '같음' if x == y else '달라짐'); bad += x != y
print('다른 것 합계', bad); sys.exit(1 if bad else 0)

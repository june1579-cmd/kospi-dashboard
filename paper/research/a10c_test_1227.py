# 연구 S-1227M 보조 — 기록 모듈(paper/a10c.py) 시험: ① 연구 계산(combo10.json — 다른 방식으로 짠 표 계산)과 날마다 결과가 같은가 ② 한 번 적은 날은 다시 계산해도 그대로인가
#   ③ 결정에 그 시각 뒤의 값이 끼어들지 않는가(나온 시각 뒤의 수급·봉을 엉뚱하게 바꿔도 같은가) ④ 모듈에 적힌 정의가 정식 계산과 같은가. 읽기만 한다.
import argparse, copy, datetime as dt, json, os, sys
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
from paper import a10c, a10r as R, agents as A
from paper.after10 import TG
from paper.core import Data
ap = argparse.ArgumentParser()
for k in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'lead', 'study'): ap.add_argument('--' + k)
a = ap.parse_args(); X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv, a.lead); now = dt.datetime(2026, 12, 27, 13, 0); O = json.load(open(a.study, encoding='utf-8'))
doc, st = a10c.build(X, X.dates, now, {}); assert st['days'] == {} and doc['n'] == dict(past=18, fwd=0), doc['n']; DD = {x['d']: x for x in doc['days']}; n = bad = 0
for tg, nm, mult, unit in TG:
    ds = O['base'][tg]['days']
    for k, c in enumerate(O['combo'][tg]['top']):
        for x in c['days']:
            z = DD[x['d']]['r'][tg][k]; n += 1; ok = z[0] == x['act'] and z[4] == x['net'] and z[5] == x['won'] and z[1] == x.get('tin') and (x['act'] == '쉼' or x['why'] == ['종가'] or z[2] == x['tout'])
            wy = sorted(z[3].split('·')) == sorted('손절(반대 계약)' if w == '새 손절' else w for w in x['why'])
            if not (ok and wy): bad += 1; print('다름', tg, k, x, z)
        p = doc['tg'][tg]['rows'][k]['past']; assert abs(p['sum'] - c['sum']) < 2e-4 and abs((p['lsum'] or 0) - c['lsum']) < 2e-4 and p['won'] == c['won'], (tg, k, p, c['sum'], c['won'])
    for k, c in enumerate(O['stop'][tg]['fam']):
        for d, v in zip(ds, c['net']): z = DD[d]['r'][tg][10 + k]; n += 1; bad += int(z[4] != v); z[4] != v and print('다름', tg, '손절', k, d, v, z)
    c = O['stop3']['top'][0]['by'][tg]; h = {x['d']: x['to'] for x in c['hit']}
    for d, v in zip(ds, O['base'][tg]['net']): z = DD[d]['r'][tg][17]; n += 1; bad += int(z[4] != h.get(d, v)); z[4] != h.get(d, v) and print('다름', tg, '공통', d, h.get(d, v), z)
print('① 연구 계산과 견준 칸', n, '· 다른 칸', bad); assert bad == 0 and n == 3 * 0 + (18 + 12 + 18) * 18
for tg in ('fut', 'sam', 'sf'):                                                            # ④ 정의: 정식 계산에서 다시 뽑아 맞춰 봄
    fam = [q['i'] for q in O['stop'][tg]['fam']]
    for c, m in zip(O['combo'][tg]['top'], a10c.COMBOS[tg]): assert m == dict(rest=c['skip'], late=c['late'], out=c['leave'], pull=c['pull'], back=c['back'], stop=c['stop'], cut=None if c['new'] is None else fam.index(c['new'])), (tg, c['nm'], m)
    for q, m in zip(O['stop'][tg]['fam'], a10c.CUTS[tg]): assert (m['src'], m['sg'], m['meas'], m['span'], m['size'], m['x'], m['until']) == (q['ser'], q['sg'], q['meas'], q['span'], q['size'], q['x'], q['until']), (tg, m, q['nm'])
    s = a10c.STUDY['tg'][tg]; c = O['combo'][tg]; assert (s['p'], s['p2'], s['loo'], s['more'], s['stop_p'], s['stop_loo']) == (c['chance']['p'], c['chance']['p2'], c['loo']['sum'], c['more'], O['stop'][tg]['chance']['p'], O['stop'][tg]['chance']['loo']['sum']), (tg, s)
print('④ 모듈의 정의·우연 정도 = 정식 계산')
real = a10c.FWD; a10c.FWD = '2026-12-21'
d1, s1 = a10c.build(X, X.dates, now, {}); assert sorted(s1['days']) == ['2026-12-21', '2026-12-22', '2026-12-23', '2026-12-24']
d2, s2 = a10c.build(X, X.dates, now + dt.timedelta(hours=9), json.loads(json.dumps(s1))); assert d2['redo'] == 0 and json.loads(json.dumps(s1)) == json.loads(json.dumps(s2)) and d1['n'] == dict(past=14, fwd=4)
s3 = copy.deepcopy(s1); s3['days']['2026-12-22']['r']['fut'][0][4] = 9.99; d4, s4 = a10c.build(X, X.dates, now, s3); assert d4['redo'] == 1 and s4['days']['2026-12-22']['r']['fut'][0][4] == 9.99 and d4['tg']['fut']['rows'][0]['fwd']['sum'] > 9
a10c.FWD = real; print('② 한 번 적은 기록은 그대로 — 통과')


class FB:
    def __init__(s, X, d, T): s.X, s.d, s.T = X, d, T

    def get(s, x):
        g = s.X.B['fut'].get(x)
        if g is None or x != s.d: return g
        g = g.copy(); m = g['t'] >= s.T // 3600 * 10000 + s.T % 3600 // 60 * 100
        for k in 'ohlc': g.loc[m, k] = 1.0
        return g


class Fake:
    """X 를 감싸 시각 T(초) 이후의 수급 기록을 엉뚱한 값으로 바꿔 돌려준다"""
    def __init__(s, X, d, T): s.X, s.T, s.prev, s.B = X, T, X.prev, {'fut': FB(X, d, T)}

    def _m(s, r):
        if r is None: return None
        q = np.array(r[1], float); q[np.asarray(r[0]) >= s.T] = 9e6 * (-1) ** int(s.T // 60); return r[0], q

    def flowx(s, d, sfx, c): return s._m(s.X.flowx(d, sfx, c))


def garbled(d, r, tg, T, k_out, inside, fl, sub):
    """수급은 T 초 이후, 봉은 k_out 번째(봉 안에서 나온 것이면 그 다음)부터 엉뚱하게"""
    F = Fake(X, d, T); D = R.Dy(X, d, r['side'], F._m(fl)); D.X = F; b = copy.copy(D.days[tg])
    for q in 'ohlc':
        z = np.array(getattr(b, q), float); z[k_out + (1 if inside or q == 'o' else 0):] = 1.0; setattr(b, q, z)
    D.days[tg] = b; return a10c.Judge(D, sub)


m = ch = 0
for d in DD:
    fl, sub = A.a10_flow(X, d); r = DD[d]
    for tg, nm, mult, unit in TG:
        if tg not in r['r']: continue
        b = R.Dy(X, d, r['side'], fl).days[tg]
        for k, c in enumerate(a10c.ROWS[tg]):
            z = r['r'][tg][k]
            if z[0] == '쉼': T, ko, ins = {'쉬': 36000, '늦': 36000}[z[3][0]], len(b.t), False; T = 36000 if not c['late'] or any(w[0] == '쉬' for w in z[3].split('·')) and len(z[3].split('·')) == sum(w[0] == '쉬' for w in z[3].split('·')) else 36900
            else:
                if z[3] == '종가': continue
                t = int(z[2][:2]) * 10000 + int(z[2][3:]) * 100; ko = int(np.searchsorted(b.t, t)); ins = z[3].startswith('손절 ') and '%' in z[3]; T = int(z[2][:2]) * 3600 + int(z[2][3:]) * 60 - (0 if ins else 60)
            y = a10c.trade(garbled(d, r, tg, T, ko, ins, fl, sub), tg, mult, c); m += 1
            if z[0] == '쉼': assert y[0] == '쉼' and (set(z[3].split('·')) & set(y[3].split('·'))), (d, tg, k, z, y)
            else: assert y == z, (d, tg, k, z, y)
            w = a10c.trade(garbled(d, r, tg, max(32400, T - 3600), max(ko - 60, 0), ins, fl, sub), tg, mult, c); ch += int(w != z)
print('③ 결정에 뒤의 값이 끼어들지 않음 — 통과', m, '번 견줌 · (거꾸로 한 시간 앞부터 바꾸면 달라지는 칸', ch, ')'); assert m > 200 and ch > 100
f = lambda chg, nn, dl, ds: R.verdict(dict(chg=chg, dl=dl, ds=ds, base=dict(n=nn))); assert f(9, 60, 1, 1) == '쌓는 중' and f(10, 40, 0.1, 0) == '쓸 만함' and f(10, 40, 0.1, -0.01) == '미달'
print('판정 문턱 — 통과'); print('\n'.join(a10c.summary(doc)))
json.dump(doc, open(os.path.join(os.path.dirname(a.study), 'a10c_doc.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); print('자료 크기', len(json.dumps(doc, ensure_ascii=False).encode('utf-8')))

# '상위 10위 종목'(paper/top10.py)의 바탕 자료 만들기 — 연구 S-1228A 가 받은 지난 18일의 1분 값을 그대로 옮기고, 옮긴 값으로 다시 셈한 결과가 연구와 같은지 확인한다(한 번만 돌림). 주문·알림·로그인 없음
#   만드는 것: <out>/names.json(후보·고정 명단) · <out>/days/YYYY-MM/날짜.npz. 확인: 후보 전부의 종가까지 · 고정 33줄의 정해 둔 방법 합계 · 짝 합계 · 야후 값과 네이버 값의 차이(앞으로는 네이버를 쓰므로)
import argparse, glob, json, os, re, sys, time
import numpy as np, pandas as pd, requests
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
from paper import top10 as T, a10c as C, a10p as P, a10lib as L
from paper.core import Data
ap = argparse.ArgumentParser()
for q in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'lead', 'stk', 'pc', 'res', 'res2', 'out'): ap.add_argument('--' + q)
a = ap.parse_args(); t0 = time.time(); say = lambda *x: print(f'[{time.time() - t0:5.0f}초]', *x, flush=True); find = lambda d, n: json.load(open(glob.glob(os.path.join(d, '**', n), recursive=True)[0], encoding='utf-8'))
OLD, B2 = find(a.res, 'stk10.json'), find(a.res2, 'stk10b.json'); S, DS, SD, FU = OLD['stocks'], OLD['days'], OLD['side'], OLD['fut']
ses = requests.Session(); ses.headers['User-Agent'] = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36'
iso = lambda n: f'{int(n) // 10000}-{int(n) // 100 % 100:02d}-{int(n) % 100:02d}'
# ── 후보와 고정 명단
G = dict(st=[c for c, q in S.items() if '현물' in q and q['mk'] != 'ETF' and (q['am'] or 0) >= 50], etf=[c for c, q in S.items() if '현물' in q and q['mk'] == 'ETF' and (q['am'] or 0) >= 10], sf=[c for c, q in S.items() if '주식선물' in q and (q['am'] or 0) >= 50])
W = dict(st='현물', etf='현물', sf='주식선물'); tot = lambda c, g: sum(S[c][W[g]]['close']); fix = {g: sorted(G[g], key=lambda c: (-tot(c, g), c))[:10] for g in G}; say('후보', {g: len(v) for g, v in G.items()}, '· 고정 1위', {g: (S[v[0]]['name'], round(tot(v[0], g), 2)) for g, v in fix.items()})
gs, gb, gd = sum(f * s for f, s in zip(FU, SD)), sum(f for f, s in zip(FU, SD) if s > 0), sum(f for f, s in zip(FU, SD) if s < 0); nb, nd = sum(s > 0 for s in SD), sum(s < 0 for s in SD); beta = lambda c: (S[c].get('yr') or B2['yr'].get(c) or {}).get('beta')
def yr(c, g): b = beta(c); return None if b is None else round(b * gs - len(DS) * .02, 2) if g == 'sf' else round(b * gb - nb * T.FEE[g], 2)      # 1년치 배수(선물 1% 에 몇 %)로 본 그 기간의 기대 합계
names = {}
for g in G:
    for c in G[g]: q = names.setdefault(c, dict(nm=S[c]['name'], mk=S[c]['mk'], am=S[c]['am'], g=[], yr={})); q['g'].append(g); q['yr'][g] = yr(c, g)
PAIR = [('0193T0', '0197X0', 'SK하이닉스 레버리지 + 인버스2X'), ('0193W0', '0193L0', '삼성전자 레버리지 + 인버스2X'), ('122630', '252670', '코스피200 레버리지 + 인버스2X')]
pairs = {l: dict(inv=v, nm=nm, nml=S[l]['name'], nmi=S[v]['name'], fr=i + 1, yr=None if beta(l) is None or beta(v) is None else round(beta(l) * gb - nb * .03 + beta(v) * gd - nd * .03, 2)) for i, (l, v, nm) in enumerate(PAIR)}
for l, v, nm in PAIR: assert l in names and v in names, (l, v)
os.makedirs(a.out, exist_ok=True); json.dump(dict(note='연구 S-1228A(2026-12-28)에서 뽑은 명단 — 바꾸지 않음. 후보 = 11/27~12/24 하루 거래대금 가운뎃값이 기준을 넘은 종목', pick=[DS[0], DS[-1]], min=dict(sf='하루 거래대금 50억 원 이상', st='하루 거래대금 50억 원 이상', etf='하루 거래대금 10억 원 이상'), fix=fix, pairs=pairs, names=names), open(os.path.join(a.out, 'names.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
# ── 지난 18일의 1분 값(연구의 다시 확인 코드와 같은 규칙, 09:00 부터)
lead = {os.path.basename(p)[:8]: p for p in glob.glob(os.path.join(a.lead, '**', '2*.npz'), recursive=True)}; codes = sorted(names); n = len(codes); K = {}
for d in DS:
    z = np.load(lead[d.replace('-', '')], allow_pickle=False); tt = [int(x) for x in z['t']]; w = [tt.index(T.hhmm(T.G0 + i)) for i in range(T.NG)]
    for cs, px, op in ((z['codes'], z['px'], z['op']), (z['etf_codes'], z['etf_px'], z['etf_op'])):
        for i, c in enumerate(cs):
            if str(c) in names and S[str(c)]['src'] == 'K': K[str(c), d] = (op[i][w], px[i][w], int(px[i, -1]))
Y = {}
for p in glob.glob(os.path.join(a.stk, '**', 'part*.npz'), recursive=True):
    z = np.load(p, allow_pickle=False); [Y.setdefault(k[:6], {}).__setitem__(k[7:], z[k]) for k in z.files if k[:6] in names and S[k[:6]]['src'] == 'Y']
KX = {}
for p in ('2026-11', '2026-12'):
    k = pd.read_csv(f'data/after_market/krx_close/{p}.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'close']); KX.update({(c, d): float(x) for d, c, x in zip(k.date, k.code, k.close)})
pc = pd.read_parquet(os.path.join(a.pc, '2026-11-27.parquet')); pc = {c: float(o) for c, g, o in zip(pc.code, pc.g, pc.o) if g == 605}; ND = {}
for c in Y:
    if S[c]['mk'] != 'ETF': continue
    for k in range(3):
        try: ND[c] = {iso(m[0]): float(m[4]) for m in (q.split('|') for q in re.findall(r'data="([^"]+)"', ses.get(f'https://fchart.stock.naver.com/sise.nhn?symbol={c}&timeframe=day&count=60&requestType=0', timeout=20).text))}; break
        except Exception: time.sleep(2)
    time.sleep(.06)
say('값 모음: 한국투자 묶음', len({c for c, _ in K}), '종목 · 야후', len(Y), '종목 · ETF 종가', len(ND)); BD = {}
for d in DS:
    o, c_, x, last, src = np.full((n, T.NG), -1, np.int64), np.full((n, T.NG), -1, np.int64), np.full(n, -1, np.int64), np.full(n, T.NG - 1), ['-'] * n; num = int(d.replace('-', ''))
    for j, c in enumerate(codes):
        if (c, d) in K: o[j], c_[j], x[j] = K[c, d]; src[j] = 'K'; continue
        q = Y.get(c)
        if q is None: continue
        rows = {}
        for z in [q[k] for k in sorted(q) if k.startswith('1m')]:
            for i in np.where(z[0] == num)[0]:
                if z[1, i] < 900 and z[5, i] == z[5, i]: rows[int(z[1, i])] = (float(z[2, i]), float(z[5, i]))
        if len(rows) < 60:                                  # 2분 묶음뿐인 날(11-27): 앞 분은 시가, 뒤 분은 종가
            rows = {}; z = q['2m']
            for i in np.where(z[0] == num)[0]:
                if z[1, i] < 900 and z[5, i] == z[5, i]: rows[int(z[1, i])] = (float(z[2, i]), float(z[2, i])); rows[int(z[1, i]) + 1] = (float(z[5, i]), float(z[5, i]))
        lv = None
        for m in range(540, 900):
            if m in rows: op, cl = rows[m]; lv = cl if cl == cl else lv; op = op if op == op else lv
            elif lv is None: continue
            else: op = lv
            o[j, m - T.G0], c_[j, m - T.G0] = int(round(op)), int(round(lv))
        if d == '2026-11-27' and c in pc: o[j, 601 - T.G0] = int(round(pc[c]))
        v = ND.get(c, {}).get(d) if S[c]['mk'] == 'ETF' else KX.get((c, d)); x[j] = -1 if v is None else int(round(v)); last[j] = 359; src[j] = 'Y'
    b = T.Bars(codes, o, c_, x, last, src); p = os.path.join(a.out, 'days', d[:7], d + '.npz'); b.save(p); BD[d] = T.Bars.load(p)
say('날마다 묶음 저장', len(BD), '일 · 크기', sum(os.path.getsize(p) for p in glob.glob(os.path.join(a.out, 'days', '*', '*.npz'))) // 1024, 'KB')
# ── 확인 ① 후보 전부의 종가까지
k = bad = 0
for g in G:
    for c in G[g]:
        ds = [(d, s) for d, s in zip(DS, SD) if g == 'sf' or s > 0]
        for (d, s), v in zip(ds, S[c][W[g]]['close']):
            k += 1; y = BD[d].net(c, g, s)
            if y is None or abs(y - v) > 2e-4: bad += 1; bad < 12 and print('종가까지 다름', c, S[c]['name'], g, d, v, y)
say('확인 ① 종가까지 견준 칸', k, '· 다른 칸', bad); fail = bad
# ── 확인 ② 고정 명단의 정해 둔 방법 합계(정식 함수로 다시) · 짝
X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv, a.lead); J = {d: T.judge(X, d) for d in DS}; assert all(J[d] and J[d]['s'] == s for d, s in zip(DS, SD)); ONE = dict(rest=[], late=[], out=[], pull=None, back=None, stop=None, cut=None); k = bad = 0
FX = [('종가까지', ONE)] + [(f'꺾임 {z:g}%', dict(ONE, pull=z)) for z in L.PULL] + [(f'외국인 반대 {z}', dict(ONE, back=z)) for z in L.BACK]
for g in G:
    tg = T.TGT[g]; fx = FX + [(f"{'주식선물' if tg == 'sf' else '삼성전자'} {i + 1}위 조합", dict(ONE, **c)) for i, c in enumerate(C.COMBOS[tg])] + [(f'손절 {OLD["cuts"].index(C.cut_txt(c))}: ' + C.cut_txt(c), dict(ONE, cut=i)) for i, c in enumerate(P.CUTS[tg])]
    for c in fix[g]:
        ds = [d for d, s in zip(DS, SD) if g == 'sf' or s > 0]; E = {d: T.entries(J[d], BD[d], c, g) for d in ds}
        for nm, q in fx:
            v = sum((P.pick(dict(c=J[d]['c'], t={tg: E[d]}), tg, q)[4] or 0.) for d in ds); w = S[c][W[g]]['fx'][nm]; k += 1
            if abs(v - w) > 4e-3: bad += 1; bad < 12 and print('합계 다름', g, S[c]['name'], nm, w, round(v, 4))
        for d in ds:                                       # 표용 줄임에서 되살린 값이 같은지
            for e, z in zip(E[d], T.pack(E[d])):
                if e is None: assert z == 0; continue
                assert all(e['x'][q][0] == T.B36.index(ch) for q, ch in zip(T.CK, z[1]) if ch != '.') and sum(ch != '.' for ch in z[1]) == len(e['x']) and [round(v * 1e4) for v in (q[2] for q in e['e'])] == z[0], (c, d)
say('확인 ② 고정 30종목 · 방법마다 합계', k, '· 다른 칸', bad); fail += bad
for l, v, nm in PAIR:
    r = [T.entries(J[d], BD[d], l if s > 0 else v, 'etf' if s > 0 else 'inv')[0]['e'][-1][2] for d, s in zip(DS, SD)]; w = [T.entries(J[d], BD[d], l if s > 0 else v, 'etf' if s > 0 else 'inv') for d, s in zip(DS, SD)]
    say('짝', nm, '매수일', round(sum(x for x, s in zip(r, SD) if s > 0), 2), '· 매도일', round(sum(x for x, s in zip(r, SD) if s < 0), 2), '· 합', round(sum(r), 2), '· 1년치 기대', pairs[l]['yr'], '· 매도일 조건 수', [len(q[0]['x']) for q, s in zip(w, SD) if s < 0])
# ── 확인 ③ 앞으로 쓸 네이버 분봉과 지금까지 쓴 값의 차이(12-17 부터 받을 수 있는 날)
al = []; got = 0; cl = 0; cln = 0
for i, c in enumerate(sorted(Y)):
    for d in DS[-4:]:
        q = T.naver(ses, c, d); time.sleep(.12)
        if not q: continue
        o, e, end = T.grid_of(q[0]); g = 'etf' if S[c]['mk'] == 'ETF' else 'st'; z = T.Bars([c], o[None], e[None], np.array([int(q[1] or e[-1])]), np.array([T.NG - 1]), ['N']); u, v = z.net(c, g, 1), BD[d].net(c, g, 1); got += 1; cln += 1; cl += int(z.x[0] == BD[d].x[BD[d].i[c]])
        if u is not None and v is not None: al.append((abs(u - v), S[c]['name'], d, u, v))
    if i % 60 == 0: say('③', i, '/', len(Y))
al.sort(reverse=True); m = np.array([x[0] for x in al]); say('확인 ③ 네이버로 셈한 종가까지: 견준 칸', len(m), '· 같은 칸(0.01%p 안)', int((m < .01).sum()), '· 차이 가운뎃값', round(float(np.median(m)), 4), '· 평균', round(float(m.mean()), 4), '· 종가가 같은 칸', cl, '/', cln, '· 가장 큰 차이', al[:6])
sys.exit(1 if fail else 0)

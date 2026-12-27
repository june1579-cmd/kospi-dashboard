# 연구 S-1228A 다시 확인(덧붙임 2·3) — stk10_1228.py 의 결과(첨부 stk10)를 다른 코드·다른 출처로 견준다. 읽기만: 저장·주문·알림 없음, 비밀값·한국투자·KRX 로그인 없음
#   ① 값 모으기를 새로 짜서 모든 종목의 '종가까지'를 다시 셈  ② 위에 오른 종목의 정해 둔 방법 58가지와 가장 좋은 조합을 연구소의 정식 계산 a10c.trade 에 그 종목 값을 넣어 견줌
#   ③ 10:01 시가와 종가를 다른 출처(야후 1분 · 네이버 1분과 일봉)로 받음  ④ 1년치가 비어 있던 종목을 네이버 일봉 종가와 야후 1시간 값으로 채움(정의는 같음)
import argparse, glob, json, os, re, sys, time
from bisect import bisect_left
from datetime import datetime, timedelta, timezone
import numpy as np, pandas as pd, requests
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT)
KST = timezone(timedelta(hours=9)); ap = argparse.ArgumentParser()
for q in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'lead', 'stk', 'pc', 'res', 'out'): ap.add_argument('--' + q)
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); t0 = time.time(); say = lambda *x: print(f'[{time.time() - t0:5.0f}초]', *x, flush=True)
from paper import a10c as C, a10r as R, agents as A, a10lib as L
from paper.after10 import _day, SFUT_TRY
from paper.core import Data, Day
X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv, a.lead); OLD = json.load(open(glob.glob(os.path.join(a.res, '**', 'stk10.json'), recursive=True)[0], encoding='utf-8')); S = OLD['stocks']; DS, SD = OLD['days'], OLD['side']; FEE = dict(stock=.23, etf=.03, sfut=.02)
ses = requests.Session(); ses.headers['User-Agent'] = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36'; CNT = dict(yok=0, ybad=0, nok=0, nbad=0)
iso = lambda n: f'{int(n) // 10000}-{int(n) // 100 % 100:02d}-{int(n) % 100:02d}'; ep = lambda s: int(datetime.strptime(s, '%Y%m%d').replace(tzinfo=KST).timestamp())
def tk(p, etf):
    if etf: return 1 if p < 2000 else 5
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim: return t
    return 1000
def yh(sym, **p):
    for k in range(4):
        time.sleep(.3)
        try: r = ses.get(f'https://query{1 + k % 2}.finance.yahoo.com/v8/finance/chart/{sym}', params=dict(p, includePrePost='false'), timeout=25)
        except Exception: time.sleep(3); continue
        if r.status_code == 429: time.sleep(20 * (k + 1)); continue
        try: j = r.json()['chart']['result'][0]; ts = j['timestamp']; q = j['indicators']['quote'][0]
        except Exception: CNT['ybad'] += 1; return []
        CNT['yok'] += 1; return [(datetime.fromtimestamp(x, KST), o, c) for x, o, c in zip(ts, q['open'], q['close'])]
    return []
def naver_day(c):
    try: r = {iso(m[0]): float(m[4]) for m in (q.split('|') for q in re.findall(r'data="([^"]+)"', ses.get(f'https://fchart.stock.naver.com/sise.nhn?symbol={c}&timeframe=day&count=420&requestType=0', timeout=20).text))}
    except Exception: r = {}
    CNT['nok' if r else 'nbad'] += 1; time.sleep(.05); return r
def naver_min(c):
    try: j = ses.get(f'https://api.stock.naver.com/chart/domestic/item/{c}/minute', params=dict(startDateTime='202612170900', endDateTime='202612241530'), timeout=20).json()
    except Exception: j = []
    out = {}
    for x in j if isinstance(j, list) else []:
        s = str(x.get('localDateTime') or ''); 
        if s[8:12] == '1001': out[f'{s[:4]}-{s[4:6]}-{s[6:8]}'] = float(x['openPrice'])
    time.sleep(.05); return out
# ── ① 값 모으기(새 코드): 종목 · 날마다 [(시각 HHMM, 시가, 종가)] 과 정규장 종가
lead = {os.path.basename(p)[:8]: p for p in glob.glob(os.path.join(a.lead, '**', '2*.npz'), recursive=True)}; B = {}
for d in DS:
    z = np.load(lead[d.replace('-', '')], allow_pickle=False); tt = [int(x) for x in z['t']]; w = [i for i, x in enumerate(tt) if 1000 <= x <= 1519]
    for cs, px, op in ((z['codes'], z['px'], z['op']), (z['etf_codes'], z['etf_px'], z['etf_op'])):
        for i, c in enumerate(cs):
            if S.get(str(c), {}).get('src') == 'K': B[str(c), d] = ([(tt[k], float(op[i, k]), float(px[i, k])) for k in w], float(px[i, -1]))
Y = {}
for p in glob.glob(os.path.join(a.stk, '**', 'part*.npz'), recursive=True):
    z = np.load(p, allow_pickle=False); [Y.setdefault(k[:6], {}).__setitem__(k[7:], z[k]) for k in z.files if S.get(k[:6], {}).get('src') == 'Y']
KX = {}
for p in ('2026-11', '2026-12'):
    k = pd.read_csv(f'data/after_market/krx_close/{p}.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'close'])
    for d, c, x in zip(k.date, k.code, k.close): KX[c, d] = float(x)
pc = pd.read_parquet(os.path.join(a.pc, '2026-11-27.parquet')); pc = {c: float(o) for c, g, o in zip(pc.code, pc.g, pc.o) if g == 605}; ND = {}
for c, q in Y.items():
    etf = S[c]['mk'] == 'ETF'
    if etf: ND[c] = naver_day(c)
    for d in DS:
        n = int(d.replace('-', '')); rows = {}; src = [q[k] for k in sorted(q) if k.startswith('1m')]
        for z in src:
            for i in np.where(z[0] == n)[0]:
                if z[1, i] < 900 and z[5, i] == z[5, i]: rows[int(z[1, i])] = (float(z[2, i]), float(z[5, i]))
        if len(rows) < 60:                                  # 2분 묶음뿐인 날(11-27): 앞 분은 시가, 뒤 분은 종가
            rows = {}; z = q['2m']
            for i in np.where(z[0] == n)[0]:
                if z[1, i] < 900 and z[5, i] == z[5, i]: rows[int(z[1, i])] = (float(z[2, i]), float(z[2, i])); rows[int(z[1, i]) + 1] = (float(z[5, i]), float(z[5, i]))
        last = None; out = []
        for m in range(540, 900):
            if m in rows: o, cl = rows[m]; last = cl if cl == cl else last; o = o if o == o else last
            elif last is None: continue
            else: o = last
            if m >= 600: out.append((m // 60 * 100 + m % 60, o, last))
        if d == '2026-11-27' and c in pc: out = [(t, pc[c] if t == 1001 else o, x) for t, o, x in out]
        x = (ND[c].get(d) if etf else KX.get((c, d)))
        if out and x: B[c, d] = (out, x)
def m0(c, d, s, kind):                                      # 종가까지: 10:01 시가에 한 칸 불리하게 들어가 종가에 한 칸 불리하게 나옴
    r, x = B[c, d]; o = next(o for t, o, _ in r if t == 1001); e = kind == 'etf'; return s * ((x - s * tk(x, e)) / (o + s * tk(o, e)) - 1) * 100 - FEE[kind]
n = bad = 0
for c, q in S.items():
    for w in ('현물', '주식선물'):
        if w not in q: continue
        kind = 'sfut' if w == '주식선물' else 'etf' if q['mk'] == 'ETF' else 'stock'; ds = [(d, s) for d, s in zip(DS, SD) if w == '주식선물' or s > 0]
        for (d, s), v in zip(ds, q[w]['close']):
            n += 1; y = m0(c, d, s, kind) if (c, d) in B else None
            if y is None or abs(y - v) > 2e-4: bad += 1; bad < 12 and print('종가까지 다름', c, q['name'], w, d, v, y)
say('① 종가까지 다시 셈: 견준 칸', n, '· 다른 칸', bad)
# ── ② 위에 오른 종목을 정식 계산으로
mn = lambda q: 10 if q['mk'] == 'ETF' else 50; TOP = {}
for w in ('현물', '주식선물'):
    for f in (lambda q: q['mk'] != 'ETF', lambda q: q['mk'] == '코스피', lambda q: q['mk'] == 'ETF'):
        z = [(c, q) for c, q in S.items() if w in q and (q['am'] or 0) >= mn(q) and f(q)]
        for c, q in sorted(z, key=lambda t: -sum(t[1][w]['close']))[:25] + sorted(z, key=lambda t: -t[1][w]['best']['sum'])[:25]: TOP.setdefault(c, set()).add(w)
for c in ('005930', '000660', '069500', '122630', '114800', '252670'): [TOP.setdefault(c, set()).add(w) for w in ('현물', '주식선물') if w in S.get(c, {})]
CD = []
for z in sum((C.CUTS[t] for t in ('fut', 'sam', 'sf')), []) + [C.COMMON]:
    if z not in CD: CD.append(z)
assert [C.cut_txt(z) for z in CD] == OLD['cuts']; ONE = dict(rest=[], late=[], out=[], pull=None, back=None, stop=None, cut=None); FX = {'종가까지': ONE}
for z in (.5, .7, 1., 1.5, 2.): FX[f'꺾임 {z:g}%'] = dict(ONE, pull=z)
for z in (300, 500, 700, 1000): FX[f'외국인 반대 {z}'] = dict(ONE, back=z)
for t, nm in (('fut', '선물'), ('sam', '삼성전자'), ('sf', '주식선물')):
    for i, z in enumerate(C.COMBOS[t]): FX[f'{nm} {i + 1}위 조합'] = dict(ONE, **dict(z, cut=None if z.get('cut') is None else C.CUTS[t][z['cut']]))
for i, z in enumerate(CD): FX[f'손절 {i}: ' + C.cut_txt(z)] = dict(ONE, cut=z)
assert set(FX) == set(OLD['fixed']); J = {}
for d, s in zip(DS, SD): fl, sub = A.a10_flow(X, d); J[d] = C.Judge(R.Dy(X, d, s, fl), sub)
def bars(c, d, kind):
    r, x = B[c, d]; t = np.array([k * 100 for k, _, _ in r] + [153000]); o = np.array([k for _, k, _ in r] + [x], float); cl = np.array([k for _, _, k in r] + [x], float)
    return Day(t, o, np.maximum(o, cl), np.minimum(o, cl), cl, None, None, kind, name=c, cost=SFUT_TRY if kind == 'sfut' else None)
nb = bb = nf = bf = 0
for c, ws in TOP.items():
    for w in ws:
        q = S[c]; kind = 'sfut' if w == '주식선물' else 'etf' if q['mk'] == 'ETF' else 'stock'; tg = 'sf' if w == '주식선물' else 'sam'; ds = [(i, d) for i, (d, s) in enumerate(zip(DS, SD)) if w == '주식선물' or s > 0]; tot = {k: 0. for k in FX}; b = q[w]['best']; cb = dict(ONE, **dict(b['combo'], cut=None if b['combo']['cut'] is None else CD[b['combo']['cut']]))
        for j, (i, d) in enumerate(ds):
            keep = J[d].D.days[tg]; J[d].D.days[tg] = bars(c, d, kind)
            y = C.trade(J[d], tg, 1, cb)[4]; v = b['days'][j]; nb += 1
            if (y is None) != (v is None) or (y is not None and abs(y - v) > 3e-4): bb += 1; bb < 12 and print('조합 다름', c, q['name'], w, d, v, y, b['combo'])
            for k, z in FX.items(): tot[k] += C.trade(J[d], tg, 1, z)[4] or 0.
            J[d].D.days[tg] = keep
        for k, v in q[w]['fx'].items():
            nf += 1
            if abs(tot[k] - v) > 4e-3: bf += 1; bf < 12 and print('정해 둔 방법 다름', c, q['name'], w, k, v, tot[k])
say('② 위에 오른 종목', len(TOP), '· 가장 좋은 조합의 날마다 칸', nb, '다름', bb, '· 정해 둔 방법 58가지의 합계', nf, '다름', bf)
# ── ③ 다른 출처의 10:01 시가와 종가
OUT = dict(days=DS, src={}, yr={}, fr={}); inv = ['0197X0', '0193L0', '252710', '123310', '0197W0']; names = list(TOP) + [c for c in inv if c in S and c not in TOP]
for i, c in enumerate(names):
    q = S[c]; e = dict(mine=[next((o for t, o, _ in B[c, d][0] if t == 1001), None) for d in DS], close=[B[c, d][1] for d in DS]); nd = ND.get(c) or naver_day(c); e['nclose'] = [nd.get(d) for d in DS]; nm = naver_min(c); e['nmin'] = [nm.get(d) for d in DS]
    if q['src'] == 'K':
        y = {}
        for b0, e0 in (('20261130', '20261206'), ('20261207', '20261213'), ('20261214', '20261220'), ('20261221', '20261226')):
            for t, o, x in yh(f'{c}.KS', interval='1m', period1=ep(b0), period2=ep(e0)):
                if t.hour == 10 and t.minute == 1 and o: y[t.strftime('%Y-%m-%d')] = float(o)
        e['ymin'] = [y.get(d) for d in DS]
    OUT['src'][c] = e
    if i % 40 == 0: say('③', i, '/', len(names), CNT)
# ── ④ 1년치 채우기: 선물 10:01 → 종가 1% 에 종목은(10시 시가 → 종가)
FR = {}
for p in sorted(lead):
    d = iso(p)
    if d >= '2026-11-27': continue
    try: b = _day(X, 'fut', d)
    except Exception: b = None
    if b is None: continue
    i = bisect_left(b.t, 100100)
    if i < len(b.t) and int(b.t[i]) < 100500: FR[d] = (float(b.c[-1]) / float(b.o[i]) - 1) * 100
OUT['fr'] = {d: round(v, 4) for d, v in FR.items()}; need = [c for c, q in S.items() if not q['yr']]; say('④ 1년치 날', len(FR), '· 채울 종목', len(need)); chk = [c for c, q in S.items() if q['yr'] and q['src'] == 'Y'][:12]
for i, c in enumerate(need + chk):
    q = S[c]; nd = ND.get(c) or naver_day(c); h = {}
    if '60m' in Y.get(c, {}):
        z = Y[c]['60m']
        for dd, t, o in zip(z[0], z[1], z[2]):
            if t == 600 and o == o: h[iso(dd)] = float(o)
    if len(h) < 100:
        for sfx in (['.KQ'] if q['mk'] == '코스닥' else ['.KS']):
            for t, o, x in yh(c + sfx, interval='60m', period1=ep('20251114'), period2=ep('20261227')):
                if t.hour == 10 and o: h[t.strftime('%Y-%m-%d')] = float(o)
    r = [(FR[d], (nd[d] / h[d] - 1) * 100) for d in sorted(FR) if d in h and nd.get(d) and abs(nd[d] / h[d] - 1) < .35]; out = dict(n=len(r), listed=min(nd) if nd else None)
    if len(r) >= 100:
        x, y = np.array(r).T; b = float((x * y).sum() / (x * x).sum()); big = np.abs(x) >= .3; out.update(beta=round(b, 3), r=round(float(np.corrcoef(x, y)[0, 1]), 3), same=round(float((np.sign(x) == np.sign(y))[big].mean() * 100), 1), cap=round(float((np.sign(x) * y).mean()), 3))
    OUT['yr'][c] = out
    if c in chk: print('앞서 있던 값과 견줌', c, q['name'], q['yr'], out)
    if i % 60 == 0: say('④', i, '/', len(need), CNT)
json.dump(OUT, open(os.path.join(a.out, 'stk10b.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); say('끝', CNT, '· 1년치를 채운 종목', sum('beta' in x for x in OUT['yr'].values()), '· 100일이 안 되는 종목', sum('beta' not in x for x in OUT['yr'].values()))

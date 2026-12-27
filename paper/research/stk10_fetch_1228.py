# 선물 10:00 매매법이 잘 맞는 종목 찾기(2026-12-28) — 코스닥 전 종목과 국내 ETF의 분 값을 로그인 없는 공개 시세(야후 차트, 네이버 ETF 목록)에서 받는다. 읽기만, 비밀값 없음.
#   2분 묶음(최근 60일 요청 → 30거래일) 한 번으로 거래대금을 보고, 하루 거래대금 가운뎃값이 기준(코스닥 20억·ETF 3억) 이상인 것만 1분 값(최근 30일, 네 번)과 1시간 값(2년)을 더 받는다 — 고르는 기준은 거래대금뿐(수익률은 보지 않음).
import argparse, io, json, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
import numpy as np, requests
KST = timezone(timedelta(hours=9)); UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36'}
ap = argparse.ArgumentParser(); ap.add_argument('--part', type=int); ap.add_argument('--parts', type=int); ap.add_argument('--out'); ap.add_argument('--gap', type=float, default=0.3); a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
S = requests.Session(); S.headers.update(UA); CNT = dict(ok=0, bad=0, wait=0)
def yh(sym, **p):
    for k in range(5):
        time.sleep(a.gap)
        try: r = S.get(f'https://query{1 + k % 2}.finance.yahoo.com/v8/finance/chart/{sym}', params=dict(p, includePrePost='false'), timeout=25)
        except Exception: time.sleep(3); continue
        if r.status_code == 429: CNT['wait'] += 1; time.sleep(20 * (k + 1)); continue
        try: j = r.json()['chart']['result']
        except Exception: j = None
        if not j: CNT['bad'] += 1; return None
        j = j[0]; t = j.get('timestamp') or []; q = (j.get('indicators', {}).get('quote') or [{}])[0]
        if not t or not q.get('close'): CNT['bad'] += 1; return None
        CNT['ok'] += 1; f = lambda k: np.array([np.nan if v is None else v for v in q.get(k) or [None] * len(t)], float)
        d = [datetime.fromtimestamp(x, KST) for x in t]; return np.array([x.year * 10000 + x.month * 100 + x.day for x in d]), np.array([x.hour * 60 + x.minute for x in d]), f('open'), f('high'), f('low'), f('close'), f('volume')
    return None
m = json.load(open('docs/watch/data/master.json', encoding='utf-8'))['s']; kq = sorted(x[0] for x in m if x[2] == 'Q' and x[3] == '주식'); nm = {x[0]: x[1] for x in m}
et = json.loads(S.get('https://finance.naver.com/api/sise/etfItemList.nhn', timeout=30).content.decode('cp949', 'replace'))['result']['etfItemList']
ef = sorted(x['itemcode'] for x in et if x.get('etfTabCode') in (1, 2, 3) and (x.get('amonut') or 0) >= 100); tab = {x['itemcode']: x.get('etfTabCode') for x in et}      # 1 국내 지수 · 2 국내 업종/테마 · 3 국내 파생 · 하루 1억 이상
todo = [(c, 'KQ') for c in kq] + [(c, 'KS') for c in ef]; mine = todo[a.part::a.parts]; print('코스닥', len(kq), '· 국내 ETF', len(ef), '· 내 몫', len(mine), flush=True)
ep = lambda s: int(datetime.strptime(s, '%Y%m%d').replace(tzinfo=KST).timestamp()); W = [('20261130', '20261206'), ('20261207', '20261213'), ('20261214', '20261220'), ('20261221', '20261226')]
R = {}; info = []; t0 = time.time()
for i, (c, ex) in enumerate(mine):
    q = yh(f'{c}.{ex}', interval='2m', range='60d')
    if q is None: info.append([c, ex, None, 0]); continue
    d, t, o, h, l, x, v = q; ds = [z for z in np.unique(d) if 20261127 <= z <= 20261224]; am = [float(np.nansum(x[d == z] * v[d == z])) for z in ds]; med = float(np.median(am)) if am else 0.0; info.append([c, ex, round(med / 1e8, 2), len(ds)])
    if med < (20e8 if ex == 'KQ' else 3e8) or len(ds) < 15: continue
    R[f'{c}_2m'] = np.array([d, t, o, h, l, x, v], float)
    for k, (b, e) in enumerate(W):
        z = yh(f'{c}.{ex}', interval='1m', period1=ep(b), period2=ep(e))
        if z is not None: R[f'{c}_1m{k}'] = np.array(z, float)
    z = yh(f'{c}.{ex}', interval='60m', range='730d')
    if z is not None: R[f'{c}_60m'] = np.array(z, float)
    if i % 25 == 0: print(i, '/', len(mine), '남긴 종목', len({k[:6] for k in R}), CNT, f'{time.time() - t0:.0f}초', flush=True)
np.savez_compressed(os.path.join(a.out, f'part{a.part}.npz'), **R)
json.dump(dict(info=info, cnt=CNT, etf={c: [nm.get(c) or next((x['itemname'] for x in et if x['itemcode'] == c), c), tab[c]] for c in ef}), open(os.path.join(a.out, f'part{a.part}.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print('끝', len(mine), '남긴 종목', len({k[:6] for k in R}), '못 받음', sum(x[2] is None for x in info), CNT, f'{time.time() - t0:.0f}초')

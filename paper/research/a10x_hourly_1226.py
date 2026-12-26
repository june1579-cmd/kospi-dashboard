#!/usr/bin/env python3
"""연구 S-1226H — 더 긴 무료 시간봉으로 'D8 과 같은 꼴'만 참고로 본다(판정에는 넣지 않음 — backlog.json S-1226H pre 의 T2 끝 문장).

  KODEX 200(069500.KS) 60분봉 약 2년(야후 공개 차트 — 로그인·키 없음, 읽기만).
  으뜸 꼴: 09:00 봉 시가 → 10:00 봉 시가 등락의 부호로, 10:00 봉 시가 → 그날 마지막 종가를 따라감. 비용은 왕복 0.04% 가정.
  곁에 적는 탐색 줄(판정 없음): 전날 종가 → 10:00 부호 / 삼성전자(005930.KS) 09:00→10:00 부호로 KODEX 200 의 10:00→종가.
  받아 둔 1분봉(reach-bars bars/etf)과 겹치는 날로 야후 값이 맞는지 대조한다. 주문·한국투자·KRX·카카오 호출 없음, 저장소에 쓰지 않음(결과물만).
  python paper/research/a10x_hourly_1226.py --bars _bars/bars --out out
"""
import argparse, glob, json, math, os, sys, time
import numpy as np
import pandas as pd
import requests

ap = argparse.ArgumentParser(); ap.add_argument('--bars', required=True); ap.add_argument('--out', required=True)
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36', 'Accept': 'application/json'}
COST = 0.04
LOG = []


def say(*a):
    s = ' '.join(str(x) for x in a); LOG.append(s); print(s, flush=True)


def yahoo(sym):
    """야후 60분봉(최대 730일). 직접 조회 → 안 되면 yfinance 꾸러미. 못 받으면 (None, 까닭)"""
    why = []
    for host in ('query1', 'query2'):
        url = f'https://{host}.finance.yahoo.com/v8/finance/chart/{sym}?range=730d&interval=60m&includePrePost=false'
        for k in range(3):
            try:
                r = requests.get(url, headers=UA, timeout=30)
                if r.status_code == 200:
                    j = r.json()['chart']['result'][0]; q = j['indicators']['quote'][0]
                    df = pd.DataFrame(dict(ts=j['timestamp'], o=q['open'], h=q['high'], l=q['low'], c=q['close'], v=q['volume']))
                    return df, f'야후 차트({host}) 직접 조회'
                why.append(f'{host} HTTP {r.status_code}')
            except Exception as e: why.append(f'{host} {type(e).__name__}')
            time.sleep(4 + 4 * k)
    try:
        import yfinance as yf
        h = yf.Ticker(sym).history(period='730d', interval='60m', auto_adjust=False)
        if len(h):
            df = pd.DataFrame(dict(ts=(h.index.tz_convert('UTC').astype('int64') // 10 ** 9).to_numpy(), o=h['Open'].to_numpy(), h=h['High'].to_numpy(), l=h['Low'].to_numpy(), c=h['Close'].to_numpy(), v=h['Volume'].to_numpy()))
            return df, 'yfinance 꾸러미'
        why.append('yfinance 0줄')
    except Exception as e: why.append(f'yfinance {type(e).__name__}: {str(e)[:80]}')
    return None, ' · '.join(why)


def days_of(df):
    """날마다 (09:00 봉 시가, 10:00 봉 시가, 마지막 종가, 전날 마지막 종가). 09:00·10:00 봉이 모두 있고 마지막 봉이 14시 이후인 날만"""
    df = df.dropna(subset=['o', 'c']).copy(); k = pd.to_datetime(df['ts'], unit='s', utc=True).dt.tz_convert('Asia/Seoul')
    df['d'] = k.dt.strftime('%Y-%m-%d'); df['hh'] = k.dt.hour; df['mm'] = k.dt.minute
    out = {}; prev = None
    for d, g in df.sort_values('ts').groupby('d'):
        g9, g10 = g[(g.hh == 9) & (g.mm == 0)], g[(g.hh == 10) & (g.mm == 0)]
        if len(g9) and len(g10) and g.hh.max() >= 14:
            out[d] = dict(o9=float(g9.o.iloc[0]), p10=float(g10.o.iloc[0]), cl=float(g.c.iloc[-1]), pc=prev, bars=len(g))
        prev = float(g.c.iloc[-1])
    return out


def binom_p(k, n): return None if n <= 0 else sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n


def score(rows, name):
    """rows = [(날짜, 부름 ±1, 10:00→종가 %)]"""
    rows = [r for r in rows if r[1]]
    n = len(rows)
    if not n: return dict(name=name, n=0)
    hit = sum(1 for _, c, r in rows if c * r > 0); net = np.array([c * r - COST for _, c, r in rows]); bl = np.array([r - COST for _, _, r in rows]); bs = np.array([-r - COST for _, _, r in rows])
    h = n // 2; se = float(net.std(ddof=1) / math.sqrt(n)) if n > 1 else None
    by = {}
    for (d, c, r), x in zip(rows, net): by.setdefault(d[:4], []).append((1 if c * r > 0 else 0, x))
    return dict(name=name, n=n, hit=hit, pct=round(100 * hit / n, 1), p=round(binom_p(hit, n), 5), mean=round(float(net.mean()), 4), t=None if not se else round(float(net.mean()) / se, 2),
                bl=round(float(bl.mean()), 4), bs=round(float(bs.mean()), 4), first=rows[0][0], last=rows[-1][0],
                h1=dict(n=h, mean=round(float(net[:h].mean()), 4) if h else None, pct=round(100 * sum(1 for _, c, r in rows[:h] if c * r > 0) / h, 1) if h else None),
                h2=dict(n=n - h, mean=round(float(net[h:].mean()), 4), pct=round(100 * sum(1 for _, c, r in rows[h:] if c * r > 0) / (n - h), 1)),
                years={y: dict(n=len(v), pct=round(100 * sum(a for a, _ in v) / len(v), 1), mean=round(float(np.mean([b for _, b in v])), 4)) for y, v in sorted(by.items())},
                longs=sum(1 for _, c, _ in rows if c > 0))


sg = lambda x: 0 if x is None or x != x or x == 0 else (1 if x > 0 else -1)
res = dict(study='S-1226H', what='더 긴 무료 시간봉 — D8 과 같은 꼴(참고, 판정 없음)', cost_pct=COST, src={}, lines=[], check={})
k, src_k = yahoo('069500.KS'); res['src']['069500.KS'] = src_k
if k is None:
    say('KODEX 200 60분봉을 받지 못함:', src_k); res['ok'] = False
else:
    K = days_of(k); ds = sorted(K); res['ok'] = True
    say(f'KODEX 200 60분봉: {len(k)}줄 · 쓸 수 있는 날 {len(ds)}일({ds[0]}~{ds[-1]}) · 받은 길: {src_k}')
    rest = {d: (K[d]['cl'] / K[d]['p10'] - 1) * 100 for d in ds}
    res['lines'].append(dict(kind='으뜸 꼴(D8 과 같음)', **score([(d, sg(K[d]['p10'] / K[d]['o9'] - 1), rest[d]) for d in ds], '09:00 시가→10:00 부호로 10:00→종가')))
    res['lines'].append(dict(kind='탐색', **score([(d, sg(K[d]['p10'] / K[d]['pc'] - 1) if K[d]['pc'] else 0, rest[d]) for d in ds], '전날 종가→10:00 부호로 10:00→종가')))
    s, src_s = yahoo('005930.KS'); res['src']['005930.KS'] = src_s
    if s is not None:
        S_ = days_of(s)
        res['lines'].append(dict(kind='탐색(D10 과 같은 생각)', **score([(d, sg(S_[d]['p10'] / S_[d]['o9'] - 1), rest[d]) for d in ds if d in S_], '삼성전자 09:00→10:00 부호로 KODEX 200 10:00→종가')))
    else: say('삼성전자 60분봉을 받지 못함:', src_s)
    for ln in res['lines']:
        if ln.get('n'): say(f"  [{ln['kind']}] {ln['name']}: {ln['hit']}/{ln['n']}({ln['pct']}%) p={ln['p']} · 거래당 {ln['mean']:+.4f}%(t {ln['t']}) · 무조건 매수 {ln['bl']:+.4f}% · 매도 {ln['bs']:+.4f}% · 앞 절반 {ln['h1']['mean']:+.4f}%({ln['h1']['pct']}%) · 뒤 절반 {ln['h2']['mean']:+.4f}%({ln['h2']['pct']}%) · 해마다 {ln['years']}")
    # ── 받아 둔 1분봉과 대조(겹치는 날)
    fs = sorted(glob.glob(os.path.join(A.bars, 'etf', '*.csv.gz')))
    if fs:
        m = pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in fs], ignore_index=True)
        if 'code' in m.columns and (m['code'] == '069500').any(): m = m[m['code'] == '069500']
        m['t'] = m['time'].astype(int); dif = []; same1 = same2 = n = 0
        for d, g in m.groupby('date'):
            if d not in K: continue
            g = g.sort_values('t'); a, b = g[g.t == 90000], g[g.t == 100000]
            if not len(a) or not len(b): continue
            o9, p10, cl = float(a.o.iloc[0]), float(b.o.iloc[0]), float(g.c.iloc[-1]); y = K[d]; n += 1
            dif.append([abs(y['o9'] / o9 - 1) * 100, abs(y['p10'] / p10 - 1) * 100, abs(y['cl'] / cl - 1) * 100])
            same1 += sg(p10 / o9 - 1) == sg(y['p10'] / y['o9'] - 1); same2 += sg(cl / p10 - 1) == sg(y['cl'] / y['p10'] - 1)
        if n:
            dd = np.array(dif)
            res['check'] = dict(n=n, med_abs_diff_pct=dict(o9=round(float(np.median(dd[:, 0])), 4), p10=round(float(np.median(dd[:, 1])), 4), cl=round(float(np.median(dd[:, 2])), 4)),
                                max_abs_diff_pct=dict(o9=round(float(dd[:, 0].max()), 3), p10=round(float(dd[:, 1].max()), 3), cl=round(float(dd[:, 2].max()), 3)), same_sign_first=int(same1), same_sign_rest=int(same2))
            say('1분봉과 대조:', json.dumps(res['check'], ensure_ascii=False))
        else: say('1분봉과 겹치는 날이 없음')
    pd.DataFrame([dict(d=d, **K[d]) for d in ds]).to_csv(os.path.join(A.out, 'kodex200_hourly_days.csv'), index=False)
res['log'] = LOG
json.dump(res, open(os.path.join(A.out, 'a10x_hourly_1226.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('끝', flush=True)

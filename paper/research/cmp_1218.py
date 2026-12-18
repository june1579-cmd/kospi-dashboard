#!/usr/bin/env python3
"""2026-12-18 사용자 요청 "통합 명단 상위 종목과 방어종목 명단 안에 관심 종목 수익률 비교".
두 묶음 — ① 통합 명단 상위 종목(연구소 에이전트 stocks: 전날 저녁 명단 안정 관찰 상위 3종목, paper/state/snap.json)
② 방어종목 명단 ★관심목록 44종목(사용자 Chrome 에 저장된 목록, 2026-12-18 11:15 읽음).
기간 — 11/19~12/17(명단을 찍어 둔 21거래일) 전체와 실전 12/07~12/17(9거래일).
방식 — 하루 단타(시가 매수 → 종가 매도, 관심 종목은 분봉이 없어 두 묶음 모두 일봉으로 같게 셈) · 기간 보유(첫날 시가 → 마지막 날 종가).
비용 — 연구소 규칙(paper/rules.json) 그대로: 수수료 0.015%×2 + 매도 거래세 0.20% + 사고팔 때 호가 1칸씩 불리하게.
가격 — 네이버 금융 공개 일봉(로그인 없음, 수정주가). 없는 값은 채우지 않고 '확인 불가'로 셈.
읽기만 — 장부·설정·웹판을 바꾸지 않는다. GitHub Actions(paper-research-1218 가지)에서만 돈다."""
import json, os, re, sys, time, urllib.request
from statistics import mean

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
P = lambda *a: os.path.join(ROOT, *a)
WATCH = ["453340", "086790", "002810", "089860", "033780", "030190", "236200", "012750", "005830", "003230", "093050", "009970", "011560",
         "029460", "175330", "086280", "092730", "029780", "069510", "104700", "005430", "079940", "161890", "086450", "161390", "005180",
         "094840", "021240", "044820", "010280", "251970", "054950", "028050", "192820", "241710", "263860", "093520", "052460", "244920",
         "003570", "121440", "265740", "013580", "002900"]
D0, D1, LIVE0 = '2026-11-19', '2026-12-17', '2026-12-07'
R = json.load(open(P('paper', 'rules.json'), encoding='utf-8'))['cost']['stock']
FEE2_TAX = R['fee_pct'] * 2 + R['sell_tax_pct']; SLIP = R['slip_ticks']


def tick(p):
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim: return t
    return 1000


def net_pct(buy, sell):
    """연구소 계산과 같은 꼴: 사고팔 때 호가 1칸씩 불리하게 + 수수료·세금"""
    eb, es = buy + SLIP * tick(buy), sell - SLIP * tick(sell)
    return (es / eb - 1) * 100 - FEE2_TAX


SNAP = json.load(open(P('paper', 'state', 'snap.json'), encoding='utf-8'))
DAYS = [d for d in sorted(SNAP) if D0 <= d <= D1 and (SNAP[d].get('stocks') or [])]
PICK = {d: [(c['code'], c.get('name', '')) for c in SNAP[d]['stocks'][:3]] for d in DAYS}
NAME = {x['code']: x['name'] for x in json.load(open(P('docs', 'stocks', 'stocks.json'), encoding='utf-8'))}
for d in DAYS:
    for c, n in PICK[d]: NAME.setdefault(c, n)
codes = sorted(set(WATCH) | {c for d in DAYS for c, _ in PICK[d]})
print('날', len(DAYS), DAYS[0], '~', DAYS[-1], '· 종목', len(codes), flush=True)

URL = 'https://fchart.stock.naver.com/sise.nhn?symbol={c}&timeframe=day&count=80&requestType=0'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)', 'Referer': 'https://finance.naver.com/'}
PX, MISS = {}, []
for c in codes:
    items = None
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL.format(c=c), headers=UA), timeout=20) as r:
                items = re.findall(r'<item data="([^"]+)"', r.read().decode('euc-kr', 'replace'))
            break
        except Exception:
            time.sleep(2 + 3 * k)
    if not items: MISS.append(c); continue
    PX[c] = {}
    for it in items:
        p = it.split('|')
        if len(p) < 6 or 'null' in p[1:6]: continue
        d = f'{p[0][:4]}-{p[0][4:6]}-{p[0][6:8]}'
        o, cl = float(p[1]), float(p[4])
        if o > 0 and cl > 0: PX[c][d] = (o, cl)
    time.sleep(0.25)
print('일봉 받은 종목', len(PX), '· 못 받음', MISS, flush=True)


def day_trades(d, cs):
    out, miss = [], []
    for c in cs:
        v = PX.get(c, {}).get(d)
        if v is None: miss.append(c); continue
        out.append(dict(code=c, name=NAME.get(c, c), net=net_pct(*v), raw=(v[1] / v[0] - 1) * 100))
    return out, miss


def period(days, label):
    res = {}
    for g in ('top', 'watch'):
        per_day, trades, miss = [], [], 0
        for d in days:
            cs = [c for c, _ in PICK[d]] if g == 'top' else WATCH
            tr, ms = day_trades(d, cs); miss += len(ms)
            if tr:
                per_day.append(dict(date=d, avg=mean(t['net'] for t in tr), n=len(tr), raw=mean(t['raw'] for t in tr)))
                trades += [dict(t, date=d) for t in tr]
        # 기간 보유(첫날 시가 → 마지막 날 종가)
        first, last = days[0], days[-1]
        hold_cs = [c for c, _ in PICK[first]] if g == 'top' else WATCH
        hs = []
        for c in hold_cs:
            a, b = PX.get(c, {}).get(first), PX.get(c, {}).get(last)
            if a is None or b is None: continue
            hs.append(dict(code=c, name=NAME.get(c, c), net=net_pct(a[0], b[1]), raw=(b[1] / a[0] - 1) * 100))
        res[g] = dict(
            days=len(per_day), trades=len(trades), miss=miss,
            trade_mean=round(mean(t['net'] for t in trades), 3) if trades else None,
            trade_sum=round(sum(t['net'] for t in trades), 2),
            trade_hit=round(100 * mean(1.0 if t['net'] > 0 else 0.0 for t in trades), 1) if trades else None,
            day_sum=round(sum(x['avg'] for x in per_day), 2), day_mean=round(mean(x['avg'] for x in per_day), 3) if per_day else None,
            day_hit=round(100 * mean(1.0 if x['avg'] > 0 else 0.0 for x in per_day), 1) if per_day else None,
            day_worst=min(per_day, key=lambda x: x['avg']) if per_day else None, day_best=max(per_day, key=lambda x: x['avg']) if per_day else None,
            best_trade=max(trades, key=lambda t: t['net']) if trades else None, worst_trade=min(trades, key=lambda t: t['net']) if trades else None,
            day_sum_wo_best=round(sum(x['avg'] for x in per_day) - (max(trades, key=lambda t: t['net'])['net'] / next(x['n'] for x in per_day if x['date'] == max(trades, key=lambda t: t['net'])['date'])), 2) if trades else None,
            hold=dict(first=first, last=last, n=len(hs), of=len(hold_cs), mean=round(mean(h['net'] for h in hs), 2) if hs else None,
                      raw=round(mean(h['raw'] for h in hs), 2) if hs else None, hit=round(100 * mean(1.0 if h['net'] > 0 else 0.0 for h in hs), 1) if hs else None,
                      stocks=sorted([dict(code=h['code'], name=h['name'], net=round(h['net'], 2)) for h in hs], key=lambda h: -h['net'])),
            per_day=[dict(date=x['date'], avg=round(x['avg'], 3), n=x['n']) for x in per_day])
    # 실제 기록(09:05 → 15:15, 연구소 장부·재연) — 통합 명단 쪽만
    pj = json.load(open(P('docs', 'paper', 'data', 'paper.json'), encoding='utf-8'))
    a = [x for x in pj['agents'] if x['id'] == 'stocks'][0]
    prev, eqd = 0.0, {}
    for d, v in a['eq']: eqd[d] = float(v) - prev; prev = float(v)
    act = [eqd[d] for d in days if d in eqd]
    res['top_actual'] = dict(days=len(act), trade_sum=round(sum(act), 2), day_sum=round(sum(v / 3 for v in act), 2))
    print(label, json.dumps({g: {k: res[g][k] for k in ('days', 'trades', 'miss', 'trade_mean', 'trade_sum', 'trade_hit', 'day_sum', 'day_mean', 'day_hit', 'day_sum_wo_best')} for g in ('top', 'watch')}, ensure_ascii=False), flush=True)
    print(label, '보유', json.dumps({g: {k: res[g]['hold'][k] for k in ('first', 'last', 'n', 'of', 'mean', 'raw', 'hit')} for g in ('top', 'watch')}, ensure_ascii=False), '· 실제 기록', res['top_actual'], flush=True)
    return res


OUTJ = dict(built=time.strftime('%Y-%m-%d %H:%M'), watch=[dict(code=c, name=NAME.get(c, c)) for c in WATCH], picks={d: PICK[d] for d in DAYS},
            cost=dict(fee2_tax=FEE2_TAX, slip_ticks=SLIP), missing_codes=MISS,
            full=period(DAYS, '전체'), live=period([d for d in DAYS if d >= LIVE0], '실전'),
            note='모의 계산이며 투자 권유가 아닙니다. 수익률은 단순 합(복리 아님). 관심 종목은 분봉이 없어 두 묶음 모두 시가→종가 일봉으로 셈.')
# 관심 종목 종목별(전체 기간 단타 합 · 보유)
per = []
for c in WATCH:
    tr = [net_pct(*PX[c][d]) for d in DAYS if c in PX and d in PX[c]]
    a, b = PX.get(c, {}).get(DAYS[0]), PX.get(c, {}).get(DAYS[-1])
    per.append(dict(code=c, name=NAME.get(c, c), n=len(tr), day_sum=round(sum(tr), 2) if tr else None,
                    hold=round(net_pct(a[0], b[1]), 2) if (a and b) else None))
OUTJ['watch_each'] = per
json.dump(OUTJ, open(os.path.join(OUT, 'cmp_1218.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('끝 · 관심 종목 종목별 보유 상위', sorted([p for p in per if p['hold'] is not None], key=lambda p: -p['hold'])[:5], flush=True)
print('하위', sorted([p for p in per if p['hold'] is not None], key=lambda p: p['hold'])[:5], flush=True)

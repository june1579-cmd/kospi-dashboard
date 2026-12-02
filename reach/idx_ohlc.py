# 지수 일별 시가·고가·저가·종가 수집(2026-12-03 사용자 지시 "코스피 장중 고가·저가를 수집해 코스피 전용으로 검증").
# 한국투자 '국내주식업종기간별시세'(조회만)로 코스피(0001)·코스피200(2001)·코스닥(1001)을 받아 data/idx_ohlc.csv 에 쌓는다.
#   · 처음에는 2015년부터 뒤에서 앞으로 받아 채우고, 그 뒤로는 마지막 날 10일 전부터만 다시 받는다(하루 몇 번 호출).
#   · 받은 값만 적는다. 못 받은 날은 비워 둔다(추정으로 채우지 않음).
#   python reach/idx_ohlc.py [--out data/idx_ohlc.csv] [--start 20150101]
import os, sys, csv, argparse
from datetime import date, datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kis import KIS, num

IDX = [('kospi', '0001'), ('k200', '2001'), ('kosdaq', '1001')]


def fetch(k, iscd, d1, d2):
    """d1~d2 구간을 뒤에서 앞으로 받는다(한 번에 주는 줄 수가 정해져 있어 가장 이른 날 앞으로 옮겨 가며 반복)"""
    out = {}; end = d2; first = True
    while end >= d1:
        r = k.get('/uapi/domestic-stock/v1/quotations/inquire-daily-indexchartprice', 'FHKUP03500100',
                  {'FID_COND_MRKT_DIV_CODE': 'U', 'FID_INPUT_ISCD': iscd, 'FID_INPUT_DATE_1': d1.strftime('%Y%m%d'), 'FID_INPUT_DATE_2': end.strftime('%Y%m%d'), 'FID_PERIOD_DIV_CODE': 'D'})
        rows = [x for x in (r.get('output2') or []) if x.get('stck_bsop_date')]
        if first: print(' ', iscd, '응답', r.get('rt_cd'), str(r.get('msg1', ''))[:40], '· 줄', len(rows), '· 칸', list(rows[0].keys())[:8] if rows else '-', flush=True); first = False
        if not rows: break
        new = 0
        for x in rows:
            d = x['stck_bsop_date']; o, h, l, c = (num(x.get('bstp_nmix_' + s)) for s in ('oprc', 'hgpr', 'lwpr', 'prpr'))
            if d in out or not (o and h and l and c) or not (l <= min(o, c) + 1e-6 and h >= max(o, c) - 1e-6): continue
            out[d] = (o, h, l, c); new += 1
        e2 = datetime.strptime(min(x['stck_bsop_date'] for x in rows), '%Y%m%d').date() - timedelta(days=1)
        if not new or e2 >= end: break
        end = e2
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', default='data/idx_ohlc.csv'); ap.add_argument('--start', default='20150101'); a = ap.parse_args()
    k = KIS(gap=0.12)
    if not k.ok(): print('KIS 키 없음 — 건너뜀'); return
    have = {}
    if os.path.exists(a.out):
        for r in csv.DictReader(open(a.out, encoding='utf-8')): have[(r['date'], r['idx'])] = (r['open'], r['high'], r['low'], r['close'])
    today = date.today(); add = 0
    for name, iscd in IDX:
        mine = sorted(d for d, i in have if i == name)
        d1 = (datetime.strptime(mine[-1], '%Y-%m-%d').date() - timedelta(days=10)) if mine else datetime.strptime(a.start, '%Y%m%d').date()
        got = fetch(k, iscd, d1, today)
        for d, v in got.items():
            key = (f'{d[:4]}-{d[4:6]}-{d[6:]}', name)
            if key[0] == today.isoformat() and datetime.now().hour * 60 + datetime.now().minute < 15 * 60 + 40: continue      # 장이 끝나기 전의 오늘 값은 적지 않는다
            nv = tuple(f'{x:.2f}' for x in v)
            if have.get(key) != nv: have[key] = nv; add += 1
        print(name, '받음', len(got), '· 보유', sum(1 for _, i in have if i == name), flush=True)
    if add:
        os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
        with open(a.out, 'w', encoding='utf-8', newline='') as f:
            w = csv.writer(f); w.writerow(['date', 'idx', 'open', 'high', 'low', 'close'])
            for (d, i) in sorted(have): w.writerow([d, i, *have[(d, i)]])
    print('새로 적거나 고친 줄', add, '· 호출', k.calls, '· 오류', k.errors)


if __name__ == '__main__': main()

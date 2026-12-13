# -*- coding: utf-8 -*-
"""장 마감 뒤 그날 1분봉 받기 → 태양·그림자용 1분 묶음 (2026-12-07 사용자 승인)

PC 분봉 수집기는 과거 1년치를 한 번 받고 멈춘다. 그 뒤의 날은 이 스크립트가 평일 저녁마다 하루씩 잇는다.
  · 코스피 전 종목(theme/data/themes.json) + 지수 ETF 4개의 KRX 1분봉(09:00~15:30)을 한국투자 '주식일별분봉조회'로 받는다(조회만, 종목당 4번쯤).
  · 받은 것을 PC 수집기와 같은 열의 parquet 로 적고 lead/pc2bars.py 로 묶는다 → 묶음 형식·계산이 과거 날과 똑같다.
  · 최근 7일 안의 평일 가운데 묶음이 없는 날을 오래된 날부터 받는다(한 번에 --max 일까지). 실패한 종목이 5%를 넘으면 그날은 적지 않는다(다음 날 다시 시도).
  · 하루를 다 받으면 바로 묶음을 만든다(2026-12-14) — 시간 제한에 걸려도 끝난 날은 남는다. 하루 약 18분(912종목 · 초당 3~4건, 12/11 실측).

  python lead/bars.py --out _ld/bars [--max 3] [--gap 0.15]
"""
import argparse, json, os, subprocess, sys, tempfile, time
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
KST = timezone(timedelta(hours=9)); Q = '/uapi/domestic-stock/v1/quotations/'
ETF = ['069500', '122630', '114800', '252670']


def minus1(hms):
    t = datetime.strptime(hms, '%H%M%S') - timedelta(minutes=1)
    return t.strftime('%H%M%S')


def fetch(kis, code, ds):
    """하루치 KRX 1분봉(09:00~15:30). 실패 None, 거래 없음 []"""
    hh, rows = '153000', {}
    for _ in range(8):
        r = kis.get(Q + 'inquire-time-dailychartprice', 'FHKST03010230', {
            'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_HOUR_1': hh,
            'FID_INPUT_DATE_1': ds, 'FID_PW_DATA_INCU_YN': 'N', 'FID_FAKE_TICK_INCU_YN': ''}, tries=3)
        if not r or r.get('rt_cd') != '0': return None
        allr = [x for x in (r.get('output2') or []) if x.get('stck_cntg_hour')]
        out = [x for x in allr if x.get('stck_bsop_date') == ds]
        if not out: break
        for x in out: rows[x['stck_cntg_hour']] = x
        first = min(x['stck_cntg_hour'] for x in out)
        if first <= '090000' or len(out) < len(allr): break
        hh = minus1(first)
    return list(rows.values())


def want_days(out, today, hol, n_max, now_hm):
    """최근 7일 안의 평일(휴장일 빼고) 가운데 묶음이 없는 날. 오늘은 15:40 뒤에만"""
    days = []
    for k in range(7, -1, -1):
        d = today - timedelta(days=k)
        if d.weekday() >= 5 or d.isoformat() in hol: continue
        if k == 0 and now_hm < 1540: continue
        ds = d.strftime('%Y%m%d')
        if not os.path.exists(os.path.join(out, f'{ds[:4]}-{ds[4:6]}', ds + '.npz')): days.append(ds)
    return days[:n_max]


def collect(kis, ds, codes, src):
    import pandas as pd
    rows = []; bad = []; empty = 0
    for c in codes:
        r = fetch(kis, c, ds)
        if r is None: r = fetch(kis, c, ds)
        if r is None: bad.append(c); continue
        if not r: empty += 1; continue
        for x in r:
            try: rows.append((c, x['stck_cntg_hour'], int(float(x['stck_prpr'])), int(float(x['stck_oprc'])), int(float(x.get('acml_tr_pbmn') or 0))))
            except Exception: pass
    print(ds, '· 종목', len(codes), '· 받지 못함', len(bad), '· 거래 없음', empty, '· 봉', len(rows), flush=True)
    if len(bad) > 0.05 * len(codes) or not rows: return False
    df = pd.DataFrame(rows, columns=['code', 'stck_cntg_hour', 'stck_prpr', 'stck_oprc', 'acml_tr_pbmn'])
    d = os.path.join(src, f'{ds[:4]}-{ds[4:6]}'); os.makedirs(d, exist_ok=True); df.to_parquet(os.path.join(d, ds + '.parquet'), index=False)
    return True


def main(kis=None, now=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--out', required=True); ap.add_argument('--max', type=int, default=3); ap.add_argument('--gap', type=float, default=0.15); ap.add_argument('--days', default='', help='받을 날을 직접 지정(YYYYMMDD,쉼표) — 한 번 돌려 볼 때')
    ap.add_argument('--themes', default=os.path.join(ROOT, 'theme', 'data', 'themes.json')); a = ap.parse_args()
    n = now or datetime.now(KST)
    try: hol = set(json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays') or [])
    except Exception: hol = set()
    days = [x for x in a.days.split(',') if x] if a.days else want_days(a.out, n.date(), hol, a.max, n.hour * 100 + n.minute)
    if not days: print('받을 날 없음'); return 0
    M = json.load(open(a.themes, encoding='utf-8')); codes = sorted(c for c, v in M['stocks'].items() if v[1] == 'K') + ETF
    if kis is None:
        from reach.kis import KIS
        kis = KIS(gap=a.gap)
    src = tempfile.mkdtemp(prefix='leadbars_'); t0 = time.time(); ok = 0; rc = 0
    for ds in days:
        if not collect(kis, ds, codes, src): continue
        ok += 1
        # 2026-12-14(사용자 "오늘부터 수집은?"): 하루 받을 때마다 바로 묶는다 — 12/11 첫 실행이 사흘째 받다가 40분 제한에 걸려
        #   다 받은 이틀(12/04·12/07)도 묶지 못하고 끝남. pc2bars 는 이미 묶인 날을 건너뛰므로 날마다 불러도 같은 결과
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'lead', 'pc2bars.py'), '--src', src, '--out', a.out, '--themes', a.themes]); rc = rc or r.returncode
        print('묶음까지 끝난 날', ds, '· 지금까지', round(time.time() - t0), '초', flush=True)
    print('받은 날', ok, '/', len(days), days, '· 걸린 시간', round(time.time() - t0), '초 · 호출', getattr(kis, 'calls', '?'), flush=True)
    if not ok: return 2
    return rc


if __name__ == '__main__':
    sys.exit(main())

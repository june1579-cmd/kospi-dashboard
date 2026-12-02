# -*- coding: utf-8 -*-
"""코스피200 야간선물 시각별 값 — 한국투자 Open API 1분봉(시장 CM) → fo/data/night_hourly.csv   (2026-12-03 사용자 요청: 야간선물이 수집되는 대로 예측에 반영)

세션일 d(= 한국 거래일, 그날 18:00 ~ 다음 날 06:00)마다 근월물 1분봉을 받아
  h19 … h29, h30 : 19:00 … 다음 날 05:00, 06:00(끝) 시점의 값(그날 주간 종가 대비 %)   — '그 시각 이전 마지막 1분봉 종가', 그 봉이 90분 넘게 오래됐으면 빈칸
  last_t·last_pct : 지금까지 받은 마지막 봉(진행 중인 세션은 '지금 값')
대비 기준 = 같은 종목의 그날 주간 종가(일봉 시장 F) — kis/night.py·KRX 화면의 '대비'와 같은 정의.
쓰는 곳: fo/build.py 성적표(코스피200 저녁 20:17·야간 갱신·아침 06:37 예측의 중심 이동).
실행:  python fo/night_bars.py            최근 세션만(진행 중 포함). 야간장이 아니고 마지막 끝난 세션이 이미 차 있으면 API 를 부르지 않는다
       python fo/night_bars.py --backfill 260   과거 260 세션(GitHub Actions 에서 한 번)
키: GitHub Secrets KIS_REAL_APP_KEY·KIS_REAL_APP_SECRET 에서만 읽는다. 받지 못한 값은 빈칸으로 둔다(추정으로 채우지 않음).
"""
import argparse, csv, os, sys
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path: sys.path.insert(0, ROOT)
from kis.night import contracts, daily, holidays, P_MIN      # noqa: E402
from reach.kis import KIS, num                               # noqa: E402

KST = timezone(timedelta(hours=9)); OUT = os.path.join(ROOT, 'fo', 'data', 'night_hourly.csv')
HS = list(range(19, 31)); COLS = ['date', 'code', 'day_close'] + [f'h{h}' for h in HS] + ['last_t', 'last_px', 'last_pct', 'n_bars', 'asof']


def bars(k, code, d, lo='180000'):
    seen, hh = {}, '300000'; ds = d.strftime('%Y%m%d')
    for _ in range(12):
        r = k.get(P_MIN, 'FHKIF03020200', {'FID_COND_MRKT_DIV_CODE': 'CM', 'FID_INPUT_ISCD': code, 'FID_HOUR_CLS_CODE': '60', 'FID_PW_DATA_INCU_YN': 'Y',
                                          'FID_FAKE_TICK_INCU_YN': 'N', 'FID_INPUT_DATE_1': ds, 'FID_INPUT_HOUR_1': hh})
        rows = [x for x in (r.get('output2') or []) if x.get('stck_bsop_date') == ds and x.get('stck_cntg_hour')]
        new = [x for x in rows if x['stck_cntg_hour'] not in seen]
        for x in new: seen[x['stck_cntg_hour']] = x
        if not new: break
        t0 = min(x['stck_cntg_hour'] for x in new)
        if t0 <= lo: break
        h, m = int(t0[:2]), int(t0[2:4]) - 1
        if m < 0: h, m = h - 1, 59
        hh = f'{h:02d}{m:02d}00'
    return sorted((t, num(x.get('futs_prpr')), num(x.get('cntg_vol')) or 0) for t, x in seen.items() if num(x.get('futs_prpr')))


def mins(t): return int(t[:2]) * 60 + int(t[2:4])


def session_row(k, d, dcache, now):
    best = None
    for code, _ in contracts(d):
        if code not in dcache: dcache[code] = daily(k, code, 'F', d - timedelta(days=400), date.today())[0]
        dc = num((dcache[code].get(d) or {}).get('futs_prpr'))
        if not dc: continue
        b = bars(k, code, d)
        if not b: continue
        vol = sum(x[2] for x in b)
        if best is None or vol > best[0]: best = (vol, code, dc, b)
    if best is None: return None
    _, code, dc, b = best
    row = {'date': d.isoformat(), 'code': code, 'day_close': dc, 'n_bars': len(b), 'asof': now.strftime('%Y-%m-%d %H:%M')}
    for h in HS:
        prev = [x for x in b if mins(x[0]) <= h * 60]
        row[f'h{h}'] = round(100 * (prev[-1][1] / dc - 1), 4) if prev and mins(b[-1][0]) >= h * 60 - 1 and h * 60 - mins(prev[-1][0]) <= 90 else ''
    row.update(last_t=b[-1][0], last_px=b[-1][1], last_pct=round(100 * (b[-1][1] / dc - 1), 4))
    return row


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--backfill', type=int, default=0); a = ap.parse_args()
    now = datetime.now(KST); H = holidays(); old = {}
    if os.path.exists(OUT):
        for r in csv.DictReader(open(OUT, encoding='utf-8')): old[r['date']] = r
    days = []; d = now.date()
    while len(days) < max(a.backfill, 3) + 5 and d > date(2025, 6, 1):
        if d.weekday() < 5 and d.isoformat() not in H and now.replace(tzinfo=None) >= datetime(d.year, d.month, d.day, 18, 3): days.append(d)
        d -= timedelta(days=1)
    if a.backfill: todo = [x for x in days[:a.backfill] if not (old.get(x.isoformat()) or {}).get('h30')]
    else:
        todo = [x for x in days[:2] if not (old.get(x.isoformat()) or {}).get('h30')]
        if not todo: print('야간선물: 마지막 세션까지 이미 차 있음 — 받지 않음'); return
    k = KIS(gap=0.25)
    if not k.ok(): print('야간선물: 한국투자 키 없음 — 건너뜀'); return
    dcache = {}; got = 0
    for d in todo:
        try: r = session_row(k, d, dcache, now)
        except Exception as e: print('  실패', d, repr(e)[:120]); continue
        if r is None: print('  값 없음', d); continue
        old[r['date']] = {c: r.get(c, '') for c in COLS}; got += 1
        if got % 20 == 0: print(f'  {got}/{len(todo)} {d} 호출 {k.calls}', flush=True)
    rows = [old[x] for x in sorted(old)]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    last = rows[-1] if rows else {}
    print(f"야간선물 시각별: 받은 세션 {got}/{len(todo)} · 전체 {len(rows)}일 · 마지막 {last.get('date')} {last.get('last_t')} {last.get('last_pct')}% · 호출 {k.calls}번")


if __name__ == '__main__': main()

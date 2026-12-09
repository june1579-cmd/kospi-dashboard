#!/usr/bin/env python3
"""테마 강세 — 과거 자료 받기(한국투자 조회만, 로그인 없음). 2026-12-03.

  daily  : 전 종목 일봉(수정주가 종가·거래대금) 약 250거래일 → theme-data 가지 daily/YYYY-MM.csv.gz
           (평소 거래대금 비중, '어떤 테마가 강한 날 어떤 테마가 약했나' 일별 관계에 쓴다. 한 번 받으면 그 뒤로는 theme-rt 의 15:40 기록(eod/)으로 이어 붙인다)
  minute : 과거 1분봉(KRX 정규장 09:00~15:30)으로 5분 눈금 묶음 지표를 다시 계산 → grp5/날짜.csv.gz (출처 hist)
           전 종목을 다 받으면 호출이 너무 많아(하루 1만 건), 묶음마다 거래대금 상위 종목만 받는다(테마 상위 5 · 업종 상위 8, 합쳐 최대 800종목) — 그래서 '근사'다.
           실시간 수집(theme-rt, 전 종목)이 쌓이면 통계는 그쪽 날짜를 먼저 쓴다. 날짜 하나를 끝낼 때마다 저장하므로 중간에 끊겨도 다음 실행이 이어 받는다.
  python theme/hist.py daily  --td _td [--days 250] [--limit 0]
  python theme/hist.py daily  --td _td --dates 2026-07-07,2026-07-08   (빠진 날짜만 다시 받기 — 평일 20:10 뒤, 2026-12-09 U-1208-2)
  python theme/hist.py minute --td _td [--days 20] [--budget-min 280] [--max-stocks 800] [--limit 0]
키는 환경변수로만 읽고 찍지 않는다."""
import argparse, csv, glob, gzip, json, os, subprocess, sys, time
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'theme'))
import core
KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
Q = '/uapi/domestic-stock/v1/quotations/'


def fnum(v):
    try: return float(str(v).replace(',', ''))
    except Exception: return None


def read_daily(td):
    """→ {날짜: {코드: (종가, 거래대금)}}"""
    D = {}
    for p in sorted(glob.glob(os.path.join(td, 'daily', '*.csv.gz'))):
        with gzip.open(p, 'rt', encoding='utf-8') as f:
            for r in csv.DictReader(f):
                c = fnum(r['close']); v = fnum(r['value'])
                if c: D.setdefault(r['date'], {})[r['code']] = (c, v or 0.0)
    return D


def write_daily(td, D, months=None):
    os.makedirs(os.path.join(td, 'daily'), exist_ok=True)
    by = {}
    for d in D: by.setdefault(d[:7], []).append(d)
    for m, ds in by.items():
        if months and m not in months: continue
        with gzip.open(os.path.join(td, 'daily', m + '.csv.gz'), 'wt', newline='', encoding='utf-8') as f:
            w = csv.writer(f); w.writerow(['date', 'code', 'close', 'value'])
            for d in sorted(ds):
                for c in sorted(D[d]): w.writerow([d, c, int(D[d][c][0]), int(D[d][c][1])])


def push(td, msg):
    if not os.path.isdir(os.path.join(td, '.git')): return
    run = lambda *a: subprocess.run(['git', '-C', td] + list(a), capture_output=True, text=True)
    run('config', 'user.name', 'dashboard-bot'); run('config', 'user.email', 'dashboard-bot@users.noreply.github.com')
    run('add', '-A')
    if run('commit', '-q', '-m', msg).returncode != 0: return
    for i in range(4):
        run('pull', '-q', '--rebase', 'origin', 'theme-data')
        if run('push', '-q', 'origin', 'HEAD:theme-data').returncode == 0: return
        time.sleep(8 * (i + 1))
    print('저장(push) 실패 —', msg, flush=True)


def do_daily(a, k, M):
    D = read_daily(a.td)
    if len(D) >= a.days * 0.8 and not a.force: print('일봉이 이미 있음', len(D), '일 — 건너뜀'); return
    codes = sorted(M['stocks'], key=lambda c: -M['stocks'][c][3]); codes = codes[:a.limit] if a.limit else codes
    end = now().date(); n_win = (a.days + 99) // 100        # 한 번에 100줄까지 — 날짜 창(150일)을 뒤로 옮겨 가며 받음
    t0 = time.time(); ok = 0
    for n, c in enumerate(codes, 1):
        e = end
        for _ in range(n_win):
            # 2026-12-09 업그레이드 요청 U-1208-2: 창을 150일씩 고정해 옮기면 창 안 거래일이 100일을 넘을 때 앞쪽 며칠이 잘려 빠졌다
            #   (12/03 처음 받기 — 07-07~12-03 창이 102거래일이라 07-07·07-08 이 통째로 빠짐) → 다음 창은 받은 가장 이른 날 하루 전에서 끝낸다(호출 수·간격 그대로)
            s = e - timedelta(days=149)
            r = k.get(Q + 'inquire-daily-itemchartprice', 'FHKST03010100', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': c, 'FID_INPUT_DATE_1': s.strftime('%Y%m%d'), 'FID_INPUT_DATE_2': e.strftime('%Y%m%d'),
                                                                           'FID_PERIOD_DIV_CODE': 'D', 'FID_ORG_ADJ_PRC': '0'}, tries=3)
            rows = [x for x in (r.get('output2') or []) if x.get('stck_bsop_date')]
            if not rows: break
            ok += 1
            for x in rows:
                d = x['stck_bsop_date']; d = f'{d[:4]}-{d[4:6]}-{d[6:]}'; cl = fnum(x.get('stck_clpr')); v = fnum(x.get('acml_tr_pbmn'))
                if cl: D.setdefault(d, {})[c] = (cl, v or 0.0)
            e = datetime.strptime(min(x['stck_bsop_date'] for x in rows), '%Y%m%d').date() - timedelta(days=1)
        if n % 300 == 0: print(f'일봉 {n}/{len(codes)} 종목 · {time.time() - t0:.0f}초 · 호출 {k.calls} · 한도·오류 {k.errors}', flush=True)
    today = now().strftime('%Y-%m-%d')
    if now().hour < 16 and today in D: del D[today]        # 장중에 받은 오늘 값은 하루가 끝나지 않은 값 — 버린다
    write_daily(a.td, D); print('일봉', len(D), '일 ·', min(D), '~', max(D), '· 성공한 호출', ok, flush=True)
    push(a.td, f'테마 강세 일봉 {len(D)}일 {now():%Y-%m-%d %H:%M}')


def do_daily_dates(a, k, M):
    """2026-12-09 업그레이드 요청 U-1208-2: 빠진 날짜만 전 종목 다시 받아 그 달 파일에 더한다(다른 날짜는 받지 않고 그대로 둠).
    한국투자 조회 한도를 실시간 수집기와 나눠 쓰므로 평일 07:50~20:10 에는 받지 않는다. 호출 간격은 평소(--gap)와 같다."""
    want = sorted({x.strip() for x in a.dates.split(',') if x.strip()})
    t = now()
    if t.weekday() < 5 and '0750' <= t.strftime('%H%M') < '2010': print('평일 07:50~20:10 — 실시간 수집기가 도는 시간이라 받지 않음(20:10 뒤에 다시)'); return
    D = read_daily(a.td)
    codes = sorted(M['stocks'], key=lambda c: -M['stocks'][c][3]); codes = codes[:a.limit] if a.limit else codes
    s, e = want[0].replace('-', ''), want[-1].replace('-', '')
    got = {d: {} for d in want}; t0 = time.time(); ok = 0
    print('빠진 날 다시 받기:', ', '.join(want), '· 종목', len(codes), '· 전에 있던 종목', {d: len(D.get(d, {})) for d in want}, flush=True)
    for n, c in enumerate(codes, 1):
        r = k.get(Q + 'inquire-daily-itemchartprice', 'FHKST03010100', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': c, 'FID_INPUT_DATE_1': s, 'FID_INPUT_DATE_2': e,
                                                                       'FID_PERIOD_DIV_CODE': 'D', 'FID_ORG_ADJ_PRC': '0'}, tries=3)
        rows = [x for x in (r.get('output2') or []) if x.get('stck_bsop_date')]
        if rows: ok += 1
        for x in rows:
            d = x['stck_bsop_date']; d = f'{d[:4]}-{d[4:6]}-{d[6:]}'
            if d not in got: continue                       # 고른 날짜만(범위 안의 다른 날은 버림)
            cl = fnum(x.get('stck_clpr')); v = fnum(x.get('acml_tr_pbmn'))
            if cl: got[d][c] = (cl, v or 0.0)
        if n % 300 == 0: print(f'빠진 날 {n}/{len(codes)} 종목 · {time.time() - t0:.0f}초 · 호출 {k.calls} · 한도·오류 {k.errors}', flush=True)
    for d in want:
        print(d, '받은 종목', len(got[d]), flush=True)
        if got[d]: D.setdefault(d, {}).update(got[d])
    months = {d[:7] for d in want if got[d]}
    if not months: print('받은 것 없음 — 저장하지 않음', flush=True); return
    write_daily(a.td, D, months=months)
    print('저장', sorted(months), '· 성공한 호출', ok, '· 한도·오류', k.errors, flush=True)
    push(a.td, f'테마 강세 일봉 빠진 날 다시 받음 {",".join(d for d in want if got[d])} {now():%Y-%m-%d %H:%M}')


def leaders(M, G, D, top_t=5, top_s=8, cap=800):
    ds = sorted(D)[-20:]; avg = {}
    for d in ds:
        for c, (cl, v) in D[d].items(): avg[c] = avg.get(c, 0.0) + v / len(ds)
    pick = set()
    for gid, layer, name, codes in G:
        pick |= set(sorted((c for c in codes if avg.get(c, 0) > 0), key=lambda c: -avg[c])[:top_t if layer == 'T' else top_s])
    return sorted(pick, key=lambda c: -avg.get(c, 0))[:cap]


def minute_day(k, code, ds):
    """그날 KRX 1분봉 → [(HHMM, 종가, 누적 거래대금)] 오름차순. 실패 None"""
    hh = '153000'; rows = {}
    for _ in range(6):
        r = k.get(Q + 'inquire-time-dailychartprice', 'FHKST03010230', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_HOUR_1': hh, 'FID_INPUT_DATE_1': ds,
                                                                      'FID_PW_DATA_INCU_YN': 'N', 'FID_FAKE_TICK_INCU_YN': ''}, tries=3)
        if r.get('rt_cd') != '0': return None
        allr = [x for x in (r.get('output2') or []) if x.get('stck_cntg_hour')]
        out = [x for x in allr if x.get('stck_bsop_date') == ds]
        if not out: break
        for x in out: rows[x['stck_cntg_hour']] = x
        first = min(x['stck_cntg_hour'] for x in out)
        if first <= '090000' or len(out) < len(allr): break
        t = int(first[:2]) * 60 + int(first[2:4]) - 1; hh = f'{t // 60:02d}{t % 60:02d}00'
    return [(h[:4], fnum(rows[h].get('stck_prpr')), fnum(rows[h].get('acml_tr_pbmn')) or 0.0) for h in sorted(rows)]


def do_minute(a, k, M, G):
    D = read_daily(a.td)
    if len(D) < 30: print('일봉이 없음 — daily 먼저'); return
    days = sorted(D); today = now().strftime('%Y-%m-%d')
    hp = os.path.join(a.td, 'hist', 'leaders.json'); os.makedirs(os.path.dirname(hp), exist_ok=True)
    if os.path.exists(hp) and not a.limit: L = json.load(open(hp, encoding='utf-8'))['codes']
    else:
        L = leaders(M, G, D, cap=a.max_stocks)
        if a.limit: L = L[:a.limit]
        else: json.dump({'at': now().strftime('%Y-%m-%d %H:%M'), 'codes': L}, open(hp, 'w', encoding='utf-8'))
    Ls = set(L); Gh = [(gid, layer, name, [c for c in codes if c in Ls]) for gid, layer, name, codes in G]
    mp = os.path.join(a.td, 'grp5', 'meta.json'); os.makedirs(os.path.dirname(mp), exist_ok=True)
    meta = json.load(open(mp, encoding='utf-8')) if os.path.exists(mp) else {}
    want = [d for d in reversed(days) if d < today][:a.days]
    todo = [d for d in want if not os.path.exists(os.path.join(a.td, 'grp5', d + '.csv.gz'))]
    print('과거 분봉: 종목', len(L), '· 받을 날짜', len(todo), '/', len(want), flush=True)
    t_start = time.time(); grid = list(range(545, 931, 5))                      # 09:05 ~ 15:30
    for d in todo:
        if (time.time() - t_start) / 60 > a.budget_min: print('시간 한도 — 다음 실행이 이어 받음', flush=True); break
        i = days.index(d)
        if i < 21: continue
        prev = D[days[i - 1]]; ds = d.replace('-', ''); t0 = time.time(); c0 = k.calls
        # 평소 비중(같은 종목 범위에서, 직전 20거래일)
        base = {}; tots = [sum(v for c, (cl, v) in D[x].items() if c in Ls) for x in days[i - 20:i]]
        for gid, layer, name, codes in Gh:
            sh = [100.0 * sum(D[x].get(c, (0, 0))[1] for c in codes) / t for x, t in zip(days[i - 20:i], tots) if t]
            if sh and sum(sh) > 0: base[gid] = sum(sh) / len(sh)
        bars = {}; fail = drop = 0
        for c in L:
            if c not in prev: continue
            b = minute_day(k, c, ds)
            if b is None: fail += 1; continue
            if not b: continue
            dl = D[d].get(c)                               # 분봉 마지막 값과 일봉 종가가 다르면(권리락·액면 변경 등) 그날은 뺀다
            if dl and abs(b[-1][1] / dl[0] - 1) > 0.02: drop += 1; continue
            bars[c] = b
        rows = []
        for g in grid:
            hm = f'{g // 60:02d}{g % 60:02d}'; snap = {}
            for c, b in bars.items():
                last = None
                for t, p, v in b:
                    if t <= hm: last = (p, v)
                    else: break
                if last and last[1] > 0 and last[0]: snap[c] = (100.0 * (last[0] / prev[c][0] - 1), last[1])
            if len(snap) < 50: continue
            mkt, R = core.compute(snap, Gh, base=base)
            for gid, r in R.items():
                rows.append({'t': core.min2hm(g), 'gid': gid, 'n': r['n'], 'ret': round(r['ret'], 3), 'breadth': round(r['breadth'], 1), 'value': round(r['value'], 1),
                             'share': None if r['share'] is None else round(r['share'], 4), 'conc': None if r['conc'] is None else round(r['conc'], 3), 'flow': None,
                             'score': None if r['score'] is None else round(r['score'], 1), 'state': r['state']})
        if not rows: print(d, '자료 없음(실패', fail, ')', flush=True); continue
        with gzip.open(os.path.join(a.td, 'grp5', d + '.csv.gz'), 'wt', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, ['t', 'gid', 'n', 'ret', 'breadth', 'value', 'share', 'conc', 'flow', 'score', 'state']); w.writeheader(); w.writerows(rows)
        meta[d] = {'src': 'hist', 'stocks': len(bars), 'fail': fail, 'drop': drop}
        json.dump(meta, open(mp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
        print(f'{d} 끝 · 종목 {len(bars)} · 실패 {fail} · 뺀 종목 {drop} · 줄 {len(rows)} · {time.time() - t0:.0f}초 · 호출 {k.calls - c0} · 한도·오류 누적 {k.errors}', flush=True)
        push(a.td, f'테마 강세 과거 5분 기록 {d}')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('what', choices=['daily', 'minute']); ap.add_argument('--td', required=True); ap.add_argument('--days', type=int, default=0)
    ap.add_argument('--limit', type=int, default=0); ap.add_argument('--budget-min', type=float, default=280); ap.add_argument('--max-stocks', type=int, default=800)
    ap.add_argument('--gap', type=float, default=0.26); ap.add_argument('--force', action='store_true')
    ap.add_argument('--dates', default='', help='daily 와 함께: 빠진 날짜만 다시 받기(쉼표로, 예: 2026-07-07,2026-07-08) — 2026-12-09 U-1208-2'); a = ap.parse_args()
    from reach.kis import KIS
    k = KIS(gap=a.gap)
    if not k.ok(): print('한국투자 키 없음 — 끝'); return
    M, G = core.load_map()
    if a.what == 'daily' and a.dates: do_daily_dates(a, k, M)
    elif a.what == 'daily': a.days = a.days or 250; do_daily(a, k, M)
    else: a.days = a.days or 20; do_minute(a, k, M, G)


if __name__ == '__main__':
    main()

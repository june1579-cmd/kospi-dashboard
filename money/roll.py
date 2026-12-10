#!/usr/bin/env python3
"""돈의 흐름 — 선물 만기 롤오버 수집(2026-12-10 사용자 요청 "선물만기일에 롤오버를 하는 물량을 판에 표시, 반영").

만기 주간(만기일을 포함한 5거래일 — 달력으로 만기 6일 전부터 만기일까지)의 08:45~15:50 에 30초마다 받는 것:
  · 근월물(이번에 만기되는 월물)과 차월물(다음 분기물)의 미결제약정·오늘 증감·거래량·현재가
  · 스프레드(SP 근월-차월 — 근월물을 팔고 차월물을 사는 거래를 한 번에 하는 종목) 거래량
→ 실시간 중계(채널 money, 종류 'roll')로 보내 웹판이 바로 그리고, 그날 기록은 intraday-flow 가지 flow/roll/날짜.csv 에 남긴다.

롤오버율 = 차월물 미결제 ÷ (근월물 미결제 + 차월물 미결제). '전날 마감' 값은 지금 미결제 − 오늘 증감.
투자자별(외국인 등)로 나눈 월물별 자료는 한국투자·KRX 공개 자료에 없다(시험: 월물 코드로 부르면 0) — 확인 불가로 둔다.
한국투자는 조회만(30초에 3건), KRX·금투협 로그인 없음, 주문 없음. 기존 실시간 수집(money/rt.py)과 따로 돈다.

쓰는 법: python money/roll.py --until 15:50 --flow _flow [--force]     (만기 주간이 아니면 바로 끝남 — --force 는 시험용)
         python money/roll.py --merge _roll/날짜.csv --flow _flow        (작업이 끝나거나 끊겼을 때 기록을 가지에 합쳐 올림)
"""
import argparse, csv, datetime as dt, io, json, os, subprocess, sys, time, zipfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KST = dt.timezone(dt.timedelta(hours=9))
now = lambda: dt.datetime.now(KST)
COLS = ['ts', 'near_oi', 'near_chg', 'near_vol', 'near_px', 'next_oi', 'next_chg', 'next_vol', 'next_px', 'sp_vol', 'sp_px']
P = '/uapi/domestic-futureoption/v1/quotations/inquire-price'


def contracts(today):
    from reach.bars import CONTRACTS               # (코드, 만기일) — 만기일 = 둘째 목요일(휴장이면 앞당긴 날로 고쳐 둔 표)
    for i, (c, e) in enumerate(CONTRACTS):
        if e >= today and i + 1 < len(CONTRACTS):
            return (c, e), CONTRACTS[i + 1]
    return None, None


def spread_code(near_e, next_e):
    """한국투자 선물 종목 마스터에서 'SP 근월-차월'(코스피200) 코드를 찾는다. 못 찾으면 None."""
    import requests
    want = f'SP {near_e:%y%m}-{next_e:%y%m}'
    try:
        b = requests.get('https://new.real.download.dws.co.kr/common/master/fo_idx_code_mts.mst.zip', timeout=30).content
        z = zipfile.ZipFile(io.BytesIO(b))
        for nm in z.namelist():
            for line in z.read(nm).decode('cp949', 'replace').splitlines():
                f = line.split('|')
                if len(f) > 8 and f[3].strip() == want and f[8].strip() == 'KOSPI200': return f[1].strip(), want
    except Exception as e:
        print('종목 마스터 읽기 실패', type(e).__name__, str(e)[:80], flush=True)
    return None, want


def num(v):
    try:
        x = float(str(v).replace(',', ''))
        return int(x) if x == int(x) else x
    except Exception: return None


def quote(k, code):
    r = k.get(P, 'FHMIF10000000', {'FID_COND_MRKT_DIV_CODE': 'F', 'FID_INPUT_ISCD': code}, tries=3)
    o = r.get('output1') or r.get('output') or {}
    if isinstance(o, list): o = o[0] if o else {}
    if r.get('rt_cd') != '0' or not o: return None
    px = num(o.get('futs_prpr') or o.get('prpr'))
    return {'oi': num(o.get('hts_otst_stpl_qty')), 'chg': num(o.get('otst_stpl_qty_icdc')), 'vol': num(o.get('acml_vol')), 'px': px, 'keys': list(o.keys())}


def daily_oi(k, code, d0, d1):
    """한국투자 기간별 시세(일)에 미결제가 있으면 {날짜: 미결제}. 없으면 {} (첫 실행 때 칸 이름을 로그로 남김)."""
    r = k.get('/uapi/domestic-futureoption/v1/quotations/inquire-daily-fuopchartprice', 'FHKIF03020100',
              {'FID_COND_MRKT_DIV_CODE': 'F', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': f'{d0:%Y%m%d}', 'FID_INPUT_DATE_2': f'{d1:%Y%m%d}', 'FID_PERIOD_DIV_CODE': 'D'}, tries=2)
    rows = r.get('output2') or []
    if rows: print('  기간별 시세 칸:', list(rows[0].keys())[:30], flush=True)
    out = {}
    for x in rows:
        d = x.get('stck_bsop_date'); v = num(x.get('hts_otst_stpl_qty') or x.get('otst_stpl_qty'))
        if d and v is not None: out[f'{d[:4]}-{d[4:6]}-{d[6:]}'] = v
    return out


def read_rows(fp):
    if not os.path.exists(fp): return []
    with open(fp, encoding='utf-8') as f: return [r for r in csv.DictReader(f) if r.get('ts')]


def merged(rows_a, rows_b):
    m = {r['ts']: r for r in rows_a}
    m.update({r['ts']: r for r in rows_b})
    return [m[t] for t in sorted(m)]


def write_rows(fp, rows):
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    with open(fp, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction='ignore'); w.writeheader(); [w.writerow(r) for r in rows]


def save_branch(flow, local_fp, day):
    """intraday-flow 가지의 flow/roll/날짜.csv 와 합쳐 올린다(다른 수집기와 같은 가지 — 내 파일만 다시 쓴다)."""
    if not (flow and os.path.isdir(os.path.join(flow, '.git'))): return False
    rel = f'flow/roll/{day}.csv'
    g = lambda *a: subprocess.run(['git', '-C', flow, *a], capture_output=True, text=True)
    g('config', 'user.name', 'dashboard-bot'); g('config', 'user.email', 'dashboard-bot@users.noreply.github.com')
    for i in range(3):
        g('fetch', '-q', 'origin', 'intraday-flow'); g('reset', '-q', '--hard', 'origin/intraday-flow')
        write_rows(os.path.join(flow, rel), merged(read_rows(os.path.join(flow, rel)), read_rows(local_fp)))
        g('add', rel)
        if g('commit', '-q', '-m', f'선물 롤오버 기록 {now():%Y-%m-%d %H:%M}').returncode != 0: return True   # 바뀐 것 없음
        if g('push', '-q', 'origin', 'HEAD:intraday-flow').returncode == 0:
            print('가지에 올림', rel, now().strftime('%H:%M:%S'), flush=True); return True
        time.sleep(8 + 4 * i)
    print('가지에 올리지 못함', rel, flush=True); return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--until', default='15:50'); ap.add_argument('--flow', default=''); ap.add_argument('--force', action='store_true')
    ap.add_argument('--every', type=float, default=30); ap.add_argument('--merge', default='')
    a = ap.parse_args()
    today = now().date(); day = f'{today}'
    if a.merge:
        ok = save_branch(a.flow, a.merge, os.path.basename(a.merge)[:10]) if os.path.exists(a.merge) else False
        print('합치기', 'OK' if ok else '할 것 없음/실패'); return
    cn, cx = contracts(today)
    if not cn: print('월물 표에 없음 — 끝'); return
    (near_c, near_e), (next_c, next_e) = cn, cx
    dte = (near_e - today).days
    if not (0 <= dte <= 6) and not a.force:
        print(f'만기 주간이 아님(만기 {near_e}, {dte}일 남음) — 끝'); return
    if today.weekday() >= 5: print('주말 — 끝'); return
    relay, rkey = os.environ.get('RT_RELAY_URL', ''), os.environ.get('RT_RELAY_KEY', '')
    PID = os.environ.get('GITHUB_RUN_ID') or str(os.getpid())
    hh, mm = map(int, a.until.split(':')); end = now().replace(hour=hh, minute=mm, second=0, microsecond=0)
    def other_alive():
        if not relay: return False
        try:
            import requests
            r = requests.get(relay + '/last?ch=money', timeout=10).json().get('roll')
            return bool(r and r.get('date') == day and r.get('pid') != PID and time.time() * 1000 - (r.get('ts') or 0) < 75000)
        except Exception: return False
    waited = False
    while now() < end and other_alive():
        if not waited: print('다른 롤오버 수집기가 돌고 있어 기다림(멈추면 이어받음)', now().strftime('%H:%M:%S'), flush=True); waited = True
        time.sleep(30)
    if now() >= end: print('끝 시각까지 다른 수집기가 돌았음 — 끝'); return
    if waited:
        print('이어받음', now().strftime('%H:%M:%S'), flush=True)
        if a.flow and os.path.isdir(os.path.join(a.flow, '.git')):
            subprocess.run(['git', '-C', a.flow, 'fetch', '-q', 'origin', 'intraday-flow'], capture_output=True); subprocess.run(['git', '-C', a.flow, 'reset', '-q', '--hard', 'origin/intraday-flow'], capture_output=True)
    from reach.kis import KIS
    k = KIS(gap=0.5)
    if not k.ok(): print('한국투자 키 없음 — 끝'); return
    sp_c, sp_name = spread_code(near_e, next_e)
    print(f'근월물 {near_c}(만기 {near_e}) · 차월물 {next_c}(만기 {next_e}) · 스프레드 {sp_name} → {sp_c or "코드 못 찾음"}', flush=True)
    # 만기 5거래일 전 마감의 차월물 미결제(이월 물량 기준) — 한국투자 기간별 시세에 미결제가 있으면 쓴다
    base5 = None
    try:
        hist = daily_oi(k, next_c, today - dt.timedelta(days=14), today)
        past = sorted(d for d in hist if d < day)
        if len(past) >= 5: base5 = {'date': past[-5], 'next_oi': hist[past[-5]]}
        print('  차월물 일별 미결제:', {d: hist[d] for d in past[-6:]} or '없음', flush=True)
    except Exception as e: print('  기간별 시세 실패', type(e).__name__, str(e)[:80], flush=True)

    ws = None
    def send(m):
        nonlocal ws
        if not (relay and rkey): return
        try:
            if ws is None:
                from websockets.sync.client import connect
                ws = connect(relay.replace('https://', 'wss://') + '/pub?ch=money', additional_headers={'Authorization': 'Bearer ' + rkey}, open_timeout=10, max_size=None)
            ws.send(json.dumps(m, ensure_ascii=False, separators=(',', ':')))
        except Exception as e:
            print('중계 전송 실패', now().strftime('%H:%M:%S'), type(e).__name__, str(e)[:60], flush=True)
            try: ws and ws.close()
            except Exception: pass
            ws = None

    local = os.path.join('_roll', day + '.csv')
    rows = merged(read_rows(os.path.join(a.flow, f'flow/roll/{day}.csv')) if a.flow else [], read_rows(local))   # 앞 작업이 남긴 그날 기록 이어받기
    os.makedirs('_roll', exist_ok=True); write_rows(local, rows)
    start = now().replace(hour=8, minute=45, second=0, microsecond=0)
    if now() < start: time.sleep(max(0, (start - now()).total_seconds()))
    first_keys = True; last_save = time.time(); n = 0; fails = 0
    while now() < end:
        t0 = time.time()
        qn, qx = quote(k, near_c), quote(k, next_c)
        qs = quote(k, sp_c) if sp_c else None
        if first_keys and qs is not None: print('  스프레드 시세 칸:', qs.get('keys', [])[:30], flush=True)
        if first_keys and sp_c and qs is None: print('  스프레드 시세 응답 없음(코드', sp_c, ')', flush=True)
        first_keys = False
        if qn and qx and qn['oi'] is not None and qx['oi'] is not None:
            fails = 0
            r = {'ts': now().strftime('%H:%M:%S'), 'near_oi': qn['oi'], 'near_chg': qn['chg'], 'near_vol': qn['vol'], 'near_px': qn['px'],
                 'next_oi': qx['oi'], 'next_chg': qx['chg'], 'next_vol': qx['vol'], 'next_px': qx['px'],
                 'sp_vol': qs['vol'] if qs else '', 'sp_px': qs['px'] if qs else ''}
            rows.append({c: ('' if r[c] is None else str(r[c])) for c in COLS})
            with open(local, 'a', newline='', encoding='utf-8') as f: csv.DictWriter(f, fieldnames=COLS).writerow(rows[-1])
            # 화면용 — 분마다 마지막 값만(크기 작게)
            per = {}
            for x in rows: per[x['ts'][:5]] = x
            T = sorted(per)
            iv = lambda c: [num(per[t][c]) for t in T]
            npv = (qn['oi'] - qn['chg']) if qn['chg'] is not None else None; xpv = (qx['oi'] - qx['chg']) if qx['chg'] is not None else None
            ratio = round(100 * qx['oi'] / (qn['oi'] + qx['oi']), 3) if (qn['oi'] + qx['oi']) else None
            ratio_prev = round(100 * xpv / (npv + xpv), 3) if npv is not None and xpv is not None and (npv + xpv) else None
            msg = {'type': 'roll', 'v': 1, 'pid': PID, 'ts': int(time.time() * 1000), 'date': day, 'asof': r['ts'], 'exp': f'{near_e}', 'dte': dte, 'every': a.every,
                   'near': {'code': near_c, 'ym': f'{near_e:%Y%m}', 'oi': qn['oi'], 'chg': qn['chg'], 'prev': npv, 'vol': qn['vol'], 'px': qn['px']},
                   'next': {'code': next_c, 'ym': f'{next_e:%Y%m}', 'oi': qx['oi'], 'chg': qx['chg'], 'prev': xpv, 'vol': qx['vol'], 'px': qx['px']},
                   'sp': ({'code': sp_c, 'name': sp_name, 'vol': qs['vol'], 'px': qs['px']} if qs else None),
                   'ratio': ratio, 'ratio_prev': ratio_prev, 'base5': base5,
                   's': {'t': T, 'near': iv('near_oi'), 'next': iv('next_oi'), 'sp': iv('sp_vol')}}
            send(msg); n += 1
            if n in (1, 3) or n % 60 == 0:
                print(f"{r['ts']} 근월 {qn['oi']}({qn['chg']}) 차월 {qx['oi']}({qx['chg']}) 롤오버율 {ratio}% (전날 {ratio_prev}%) 스프레드 {qs['vol'] if qs else '-'}", flush=True)
        else:
            fails += 1
            if fails in (1, 10) or fails % 60 == 0: print('조회 실패', now().strftime('%H:%M:%S'), fails, '번째', flush=True)
        if time.time() - last_save > 1200: save_branch(a.flow, local, day); last_save = time.time()
        time.sleep(max(1.0, a.every - (time.time() - t0)))
    save_branch(a.flow, local, day)
    print('끝', now().strftime('%H:%M:%S'), '보낸 수', n)


if __name__ == '__main__':
    main()

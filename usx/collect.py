# -*- coding: utf-8 -*-
"""usx/collect.py — 미국 23시간 분봉 수집 + 세션 요약(2026-12-08, 사용자 요청 "미국장 운영시간 변화로 업그레이드할 내용 분석 → 진행").

무엇을: 미국 주식·ETF 12종목의 1분봉을 한국투자 해외 시세(무료 시세, 이미 쓰는 키)로 받아 `us-bars` 가지에 쌓고,
        한국 거래일마다 '미국 정규장 종가 뒤로 얼마나 움직였는지'를 세션별로 요약해 main 에 둔다.
왜:     2026-12-07(한국)부터 미국 거래소가 야간 세션(한국 11:00~18:00, 서머타임 10:00~17:00)을 열어 한국 장중에도 미국 시세가 생겼다.
        야후 분봉에는 이 구간이 없고(2026-12-08 확인), 한국투자 분봉에는 있다(정규 거래소 칸 NAS·NYS·AMS 에 이어서 들어옴, 주간거래 칸 BAQ·BAY·BAA 는 대체거래소 값 — 10~11시 쉬는 시간 포함).

받는 것
  x  정규 거래소 칸 1분봉 — 야간 세션·프리마켓·정규장·애프터마켓이 한 줄로 이어진다. 12종목 모두.
  d  주간거래 칸 5분봉 — 뉴욕 20:00~04:00(한국 겨울 10~18시)의 대체거래소 값. 핵심 4종목만(쉬는 시간 메우기·12/7 전 기록용).
  일별 공식 종가(해외주식 기간별시세) — 등락의 기준(정규장 종가). 분봉의 16:00 봉은 장 마감 뒤 체결이 섞여 공식 종가와 다르다.
저장
  us-bars 가지  x/YYYY-MM/<미국 거래일>.csv.gz · d/YYYY-MM/<한국 날짜>.csv.gz(뉴욕 20:00~04:00 창만)  (칸: kst,ny,sym,open,high,low,close,vol,amt)
                x 파일은 그 거래일의 애프터마켓까지 끝난 뒤, d 파일은 그날 18시(야간 세션 끝) 뒤에 한 번 쓴다(받는 중인 날은 요약에만 쓰고 가지에는 안 올림).
  main          usx/data/sessions.csv(한국 날짜 = 미국 거래일마다 종목별 한 줄) · docs/fo/data/usx.json(선물옵션 웹판 12절이 읽음)
요약 칸(sessions.csv) — 전부 '값'(달러)이고 등락률은 ref 로 나눠 읽는 쪽이 낸다
  ref_date·ref·ref_src  기준 = 앞 거래일 정규장 공식 종가(없으면 정규장 마지막 1분봉)
  post                  앞 거래일 애프터마켓 끝 값(한국 06~10시 구간의 끝)
  ov_open·p1300·p1450·p1530(+t1530)·ov_last·ov_hi·ov_lo·ov_vol·ov_n   야간 세션: 첫 값 · 한국 13:00·14:50·15:30 시점 값(그 시각 이전 마지막 봉) · 끝 값 · 고가·저가·거래량·봉 수
  pre2000·pre_last      프리마켓: 한국 20:00 시점 값 · 끝 값
  reg_close             그 거래일 정규장 공식 종가(다음 날 아침에 채워짐)
  d_pause·d1530·d_last·d_n  주간거래 칸(대체거래소): 쉬는 시간(뉴욕 20~21시) 끝 값 · 한국 15:30 시점 값 · 끝 값 · 봉 수
규칙: 지나지 않은 시각의 칸은 비워 둔다(추정으로 채우지 않음). 조회가 끊겨 덜 받은 종목은 그 실행에서 파일을 쓰지 않고 다음 실행이 이어 받는다.
      주문·계좌 조회 없음(시세만). 키는 Secrets 이름으로만 읽는다. 한국투자 토큰은 보관함 것을 쓴다(reach/kis.py).
사용: python usx/collect.py --bars _usb [--since 2026-11-16] [--dry]
"""
import argparse, csv, gzip, io, json, math, os, sys, time
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from reach.kis import KIS          # noqa: E402
from usx import sessions as S      # noqa: E402

NY, KST = S.NY, S.KST
P = '/uapi/overseas-price/v1/quotations/'
# 종목 · 이름 · 정규 거래소 칸 · 주간거래 칸 · 주간거래 5분봉도 받는가
SYMS = [('QQQ', '나스닥100 ETF', 'NAS', 'BAQ', True), ('SPY', 'S&P500 ETF', 'AMS', 'BAA', True), ('SOXX', '반도체 ETF', 'NAS', 'BAQ', True), ('NVDA', '엔비디아', 'NAS', 'BAQ', True),
        ('MU', '마이크론', 'NAS', 'BAQ', False), ('TSM', 'TSMC(ADR)', 'NYS', 'BAY', False), ('AMD', 'AMD', 'NAS', 'BAQ', False), ('AVGO', '브로드컴', 'NAS', 'BAQ', False),
        ('TSLA', '테슬라', 'NAS', 'BAQ', False), ('EWY', '한국 ETF(EWY)', 'AMS', 'BAA', False), ('TQQQ', '나스닥100 3배 ETF', 'NAS', 'BAQ', False), ('SOXL', '반도체 3배 ETF', 'AMS', 'BAA', False)]
COLS = ['kst', 'ny', 'sym', 'open', 'high', 'low', 'close', 'vol', 'amt']
SCOLS = ['date', 'sym', 'ref_date', 'ref', 'ref_src', 'post', 'ov_open', 'p1300', 'p1450', 'p1530', 't1530', 'ov_last', 'ov_hi', 'ov_lo', 'ov_vol', 'ov_n',
         'pre2000', 'pre_last', 'reg_close', 'd_pause', 'd1530', 'd_last', 'd_n', 'asof']
SESS_CSV = os.path.join(ROOT, 'usx', 'data', 'sessions.csv'); PAGE_JSON = os.path.join(ROOT, 'docs', 'fo', 'data', 'usx.json')
MAX_BACK = 6          # 평소 실행이 거슬러 올라가는 거래일 수(빠진 날 이어 받기)


def log(m): print(f'[{datetime.now(KST):%H:%M:%S}] {m}', flush=True)


def fnum(v):
    try:
        x = float(str(v).replace(',', ''))
        return x if math.isfinite(x) else None
    except Exception: return None


def fs(x, n=4):
    return '' if x is None else (f'{x:.{n}f}'.rstrip('0').rstrip('.') if n else str(int(round(x))))


def fetch(k, ex, sym, nmin, since_ny, max_pages):
    """뉴욕 벽시계 since_ny 뒤의 봉을 최신부터 거슬러 받는다 → ({'YYYYMMDDHHMMSS'(뉴욕): 봉}, 끝까지 받았는가, since_ny 앞까지 닿았는가).
    이어 받기의 KEYB 는 '뉴욕 시각'이다(한국 시각을 넣으면 같은 쪽이 다시 온다 — 2026-12-08 시험).
    닿지 못하고 끝났으면(한국투자가 가진 기록이 거기까지) 가장 이른 거래일은 덜 찬 날일 수 있다 — 부르는 쪽이 그날을 쓰지 않는다."""
    rows = {}; keyb = ''; nxt = ''; stop = since_ny.strftime('%Y%m%d%H%M%S')
    for _ in range(max_pages):
        for a in range(4):
            r = k.get(P + 'inquire-time-itemchartprice', 'HHDFS76950200', {'AUTH': '', 'EXCD': ex, 'SYMB': sym, 'NMIN': str(nmin), 'PINC': '1', 'NEXT': nxt, 'NREC': '120', 'FILL': '', 'KEYB': keyb}, tries=3)
            if r.get('rt_cd') == '0': break
            time.sleep(1.5 + a)
        else:
            return rows, False, False                              # 조회가 끝내 안 됨 — 덜 받음
        keys = [x.get('xymd', '') + x.get('xhms', '') for x in (r.get('output2') or [])]
        good = [(kk, x) for kk, x in zip(keys, r.get('output2') or []) if len(kk) == 14 and kk.isdigit()]
        if not good: return rows, True, False                      # 더 없음(기록의 끝)
        new = 0
        for kk, x in good:
            if kk not in rows: rows[kk] = x; new += 1
        first = min(kk for kk, _ in good)
        if first < stop: return rows, True, True                   # 원하는 데까지 옴
        if not new: return rows, True, False                       # 더 거슬러 가지 않음(기록의 끝)
        keyb = (datetime.strptime(first, '%Y%m%d%H%M%S') - timedelta(minutes=nmin)).strftime('%Y%m%d%H%M%S'); nxt = '1'
    return rows, False, False                                      # 쪽 수 한도에 걸림 — 덜 받음


def norm(sym, x):
    d = lambda s: f'{s[:4]}-{s[4:6]}-{s[6:8]}'; t = lambda s: f'{s[:2]}:{s[2:4]}'
    o, h, l, c = (fnum(x.get(a)) for a in ('open', 'high', 'low', 'last'))
    if c is None or len(x.get('kymd', '')) != 8 or len(x.get('xymd', '')) != 8: return None
    ny = d(x['xymd']) + ' ' + t(x['xhms'])
    td = d(x['tymd']) if len(x.get('tymd', '')) == 8 else S.trade_date(datetime.strptime(ny, '%Y-%m-%d %H:%M').replace(tzinfo=NY)).isoformat()   # 거래일 칸이 비면 뉴욕 시각으로(20시 뒤는 다음 거래일)
    return {'kst': d(x['kymd']) + ' ' + t(x['khms']), 'ny': ny, 'td': td, 'sym': sym, 'open': fs(o), 'high': fs(h), 'low': fs(l), 'close': fs(c),
            'vol': fs(fnum(x.get('evol')), 0), 'amt': fs(fnum(x.get('eamt')), 0)}


def daily(k, ex, sym):
    """일별 공식 종가 {거래일: 종가} — 최근 100거래일. 수정주가 아님(분봉과 같은 값)."""
    r = k.get(P + 'dailyprice', 'HHDFS76240000', {'AUTH': '', 'EXCD': ex, 'SYMB': sym, 'GUBN': '0', 'BYMD': '', 'MODP': '0'}, tries=3); out = {}
    for x in r.get('output2') or []:
        d, c = x.get('xymd', ''), fnum(x.get('clos'))
        if len(d) == 8 and c: out[f'{d[:4]}-{d[4:6]}-{d[6:]}'] = c
    return out


def read_gz(p):
    if not os.path.exists(p): return []
    with gzip.open(p, 'rt', encoding='utf-8', newline='') as f: return list(csv.DictReader(f))


def write_gz(p, rows):
    """같은 내용이면 다시 쓰지 않는다(바이트가 같게: 정렬·고정 mtime)."""
    rows = sorted(rows, key=lambda r: (r['sym'], r['ny'])); buf = io.StringIO(); w = csv.DictWriter(buf, COLS, extrasaction='ignore', lineterminator='\n'); w.writeheader(); w.writerows(rows)
    raw = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0, compresslevel=9) as g: g.write(buf.getvalue().encode('utf-8'))
    data = raw.getvalue()
    if os.path.exists(p) and open(p, 'rb').read() == data: return False
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(data); return True


def nyt(r): return datetime.strptime(r['ny'], '%Y-%m-%d %H:%M').replace(tzinfo=NY)


def summarize(D, sym, xD, x0, dD, closes, now):
    """거래일 D(= 한국 날짜 D) 한 줄. xD: D 의 정규 거래소 봉 · x0: 앞 거래일 봉 · dD: 한국 날짜 D 의 주간거래 봉. 지나지 않은 칸은 빈칸."""
    Sd = S.sessions(D); T0 = S.prev_trading_day(D); S0 = S.sessions(T0); row = {c: '' for c in SCOLS}; row.update(date=D, sym=sym, ref_date=T0.isoformat())
    last = lambda b: fnum(b[-1]['close']) if b else None
    inside = lambda bars, a, b: [r for r in bars if a <= nyt(r) < b]
    ref = closes.get(T0.isoformat()) if now >= S0['regular'][1] + timedelta(minutes=20) else None; src = '공식 종가'
    if ref is None:
        reg = inside(x0, *S0['regular']); ref = last(reg); src = '정규장 마지막 1분봉'
    if ref is None: return None
    row.update(ref=fs(ref), ref_src=src)
    if now >= S0['post'][1]: row['post'] = fs(last(inside(x0, *S0['post'])))
    if Sd['overnight']:
        ov = inside(xD, *Sd['overnight'])
        if ov:
            row['ov_open'] = fs(fnum(ov[0]['open']))
            for col, hm in (('p1300', '13:00'), ('p1450', '14:50'), ('p1530', '15:30')):
                if now.astimezone(KST).strftime('%Y-%m-%d %H:%M') >= f'{D} {hm}':
                    b = [r for r in ov if r['kst'] <= f'{D} {hm}']
                    row[col] = fs(last(b))
                    if col == 'p1530' and b: row['t1530'] = b[-1]['kst'][11:]
            if now >= Sd['overnight'][1]:
                row.update(ov_last=fs(last(ov)), ov_hi=fs(max(fnum(r['high']) or 0 for r in ov)), ov_lo=fs(min(fnum(r['low']) or 9e9 for r in ov)),
                           ov_vol=fs(sum(fnum(r['vol']) or 0 for r in ov), 0), ov_n=str(len(ov)))
    pre = inside(xD, *Sd['pre'])
    if pre:
        if now.astimezone(KST).strftime('%Y-%m-%d %H:%M') >= f'{D} 20:00': row['pre2000'] = fs(last([r for r in pre if r['kst'] <= f'{D} 20:00']))
        if now >= Sd['pre'][1]: row['pre_last'] = fs(last(pre))
    if now >= Sd['regular'][1] + timedelta(minutes=20) and closes.get(D): row['reg_close'] = fs(closes[D])
    if dD:
        kn = now.astimezone(KST).strftime('%Y-%m-%d %H:%M'); dd = S._d(D); d21 = datetime(dd.year, dd.month, dd.day, tzinfo=NY) - timedelta(hours=3); d04 = datetime(dd.year, dd.month, dd.day, 4, tzinfo=NY)
        if now >= d21: row['d_pause'] = fs(last([r for r in dD if nyt(r) < d21]))                 # 쉬는 시간(뉴욕 20~21시) 끝 값
        if kn >= f'{D} 15:30': row['d1530'] = fs(last([r for r in dD if r['kst'] <= f'{D} 15:30']))
        if now >= d04: row['d_last'] = fs(last(dD)); row['d_n'] = str(len(dD))
    row['asof'] = now.astimezone(KST).strftime('%Y-%m-%d %H:%M')
    return row


def pct(a, b):
    a, b = fnum(a), fnum(b)
    return None if a is None or not b else round(100 * (a / b - 1), 3)


def page_json(rows, live, now, notes):
    """선물옵션 웹판 12절용. rows: sessions.csv 전체(dict 목록) · live: {sym: 가장 늦은 봉}."""
    dates = sorted({r['date'] for r in rows}); D = dates[-1] if dates else None; names = {s[0]: s[1] for s in SYMS}; st, td = S.stage(now)
    R = lambda r: {'sym': r['sym'], 'name': names.get(r['sym'], r['sym']), 'ref_date': r['ref_date'], 'ref': fnum(r['ref']), 'ref_src': r['ref_src'],
                   'r_post': pct(r['post'], r['ref']), 'r_open': pct(r['ov_open'], r['ref']), 'r_1300': pct(r['p1300'], r['ref']), 'r_1450': pct(r['p1450'], r['ref']),
                   'r_1530': pct(r['p1530'], r['ref']), 't1530': r['t1530'], 'r_ov': pct(r['ov_last'], r['ref']), 'ov_vol': fnum(r['ov_vol']), 'ov_n': fnum(r['ov_n']),
                   'r_pre2000': pct(r['pre2000'], r['ref']), 'r_pre': pct(r['pre_last'], r['ref']), 'r_reg': pct(r['reg_close'], r['ref']), 'r_d1530': pct(r['d1530'], r['ref'])}
    order = [s[0] for s in SYMS]; cur = sorted((R(r) for r in rows if r['date'] == D), key=lambda x: order.index(x['sym']) if x['sym'] in order else 99)
    for x in cur:
        lv = live.get(x['sym'])
        if lv and lv['td'] == D and x['ref']:
            x['last'] = {'px': fnum(lv['close']), 'kst': lv['kst'], 'stage': S.NAMES[S.stage(nyt(lv))[0]], 'r': pct(lv['close'], x['ref'])}
    hist = []
    for d in dates[-25:]:
        h = {'date': d}
        for r in rows:
            if r['date'] == d and r['sym'] in ('QQQ', 'SOXX', 'NVDA', 'SPY'): x = R(r); h[r['sym']] = {a: x[a] for a in ('r_post', 'r_open', 'r_1530', 'r_ov', 'r_pre', 'r_reg', 'r_d1530')}
        hist.append(h)
    t = S.trade_date(now) if st != 'closed' else S.next_trading_day(now.astimezone(NY).date())
    return {'built': now.astimezone(KST).strftime('%Y-%m-%d %H:%M KST'), 'src': '한국투자 해외 시세(무료 시세) 1분봉 — usx/collect.py · 워크플로 usx(화~토 07:27 · 평일 15:49·18:07)',
            'date': D, 'stage': {'now': S.NAMES[st], 'trade_date': td.isoformat() if td else None}, 'times': S.kst_table(t), 'times_date': t.isoformat(),
            'summer': now.astimezone(NY).utcoffset() == timedelta(hours=-4), 'rows': cur, 'hist': hist, 'notes': notes}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--bars', required=True, help='us-bars 가지를 받아 둔 폴더'); ap.add_argument('--since', default='', help='이 미국 거래일부터 다시 받기(과거 채우기)')
    ap.add_argument('--dry', action='store_true', help='받아서 로그만(파일을 쓰지 않음)'); ap.add_argument('--syms', default='', help='시험용: 쉼표로 고른 종목만'); a = ap.parse_args()
    k = KIS(gap=0.5)             # 같은 키 한도(오류 없는 범위 초당 10건)를 실시간 수집기들과 나눠 쓴다 — 이 수집은 초당 2건 안쪽, 장중(09:00~15:47)에는 돌지 않는다
    if not k.ok(): log('키 없음 — 끝'); return 0
    now = datetime.now(NY); notes = []; syms = [s for s in SYMS if not a.syms or s[0] in a.syms.split(',')]
    xdir = os.path.join(a.bars, 'x'); ddir = os.path.join(a.bars, 'd')
    have = sorted(f[:10] for _, _, fs_ in os.walk(xdir) for f in fs_ if f.endswith('.csv.gz')) if os.path.isdir(xdir) else []
    cur = S.trade_date(now) if S.stage(now)[0] != 'closed' else S.prev_trading_day(S.next_trading_day(now.date()))   # 지금 열려 있거나 가장 늦게 열렸던 거래일
    floor = S.prev_trading_day(cur, MAX_BACK)
    try: pending = dict(json.load(open(os.path.join(a.bars, 'state.json'), encoding='utf-8')).get('pending') or {})   # {거래일: [덜 받은 종목]} — 지난 실행이 남긴 숙제
    except Exception: pending = {}
    pending = {d: v for d, v in pending.items() if d >= floor.isoformat()}                                   # 너무 오래된 것은 포기(한국투자가 더는 주지 않을 수 있음)
    if a.since: start = S._d(a.since); start = start if S.is_trading_day(start) else S.next_trading_day(start)
    else:
        start = S.next_trading_day(have[-1]) if have else S.prev_trading_day(cur, 2)
        start = max(min([start, cur] + [S._d(d) for d in pending]), floor)
    Ss = S.sessions(start); since = (Ss['overnight'] or Ss['pre'])[0].replace(tzinfo=None)
    t0 = S.prev_trading_day(start)                                    # 첫 줄의 기준(앞 거래일) — 파일이 없으면 그날 정규장부터 받는다
    if t0.isoformat() not in have: since = S.sessions(t0)['regular'][0].replace(tzinfo=None)
    mins = (now.replace(tzinfo=None) - since).total_seconds() / 60
    log(f"지금 뉴욕 {now:%m-%d %H:%M} · {S.NAMES[S.stage(now)[0]]} · 받을 범위: 거래일 {start} ~ {cur} (뉴욕 {since:%m-%d %H:%M} 부터, 약 {mins / 60:.0f}시간) · 가지에 있는 날 {len(have)}개" + (f"(끝 {have[-1]})" if have else ''))
    X = {}; Dm = {}; closes = {}; short = []; live = {}; skip = set(); dskip = set()     # skip: (종목, 거래일) — 한국투자 기록이 거기서 시작해 덜 찬 날(쓰지 않음)
    for sym, name, ex, dx, dfeed in syms:
        rows, whole, reached = fetch(k, ex, sym, 1, since, max_pages=int(mins / 120) + 6)
        bars = [b for b in (norm(sym, x) for x in rows.values()) if b]
        if not whole: short.append(sym)
        elif not reached and bars: skip.add((sym, min(b['td'] for b in bars)))
        X[sym] = (sorted(bars, key=lambda r: r['ny']), whole)
        if bars: live[sym] = max(bars, key=lambda r: r['ny'])
        try: closes[sym] = daily(k, ex, sym)
        except Exception as e: closes[sym] = {}; log(f'  {sym} 일별 종가 실패 {type(e).__name__}')
        dn = 0
        if dfeed:
            drows, dwhole, dreached = fetch(k, dx, sym, 5, since, max_pages=int(mins / 600) + 4)
            db = [b for b in (norm(sym, x) for x in drows.values()) if b]; Dm[sym] = (sorted(db, key=lambda r: r['ny']), dwhole); dn = len(db)
            if dwhole and not dreached and db: dskip.add((sym, min(b['kst'][:10] for b in db)))
        seg = {}
        for b in bars: seg[b['td']] = seg.get(b['td'], 0) + 1
        part = [d for s_, d in skip if s_ == sym]
        log(f"  {sym:5s} {ex}: 1분봉 {len(bars)}개{'' if whole else ' (덜 받음)'} · 거래일 {len(seg)}일({min(seg) if seg else '-'}~) · 최근 {dict(sorted(seg.items())[-3:])} · 일별 종가 {len(closes[sym])}일"
            + (f' · 주간거래 5분봉 {dn}개' if dfeed else '') + (f' · 기록 시작일 {part[0]} 은 덜 찬 날이라 쓰지 않음' if part else ''))
    if short: notes.append('조회가 끊겨 덜 받은 종목: ' + ', '.join(short) + ' — 다음 실행이 이어 받음')
    empty = [sym for sym in X if X[sym][1] and not X[sym][0]]
    if empty: notes.append('봉이 하나도 오지 않은 종목: ' + ', '.join(empty) + ' — 거래소 칸을 확인할 것')
    # ── 가지에 쓰기: 끝난 거래일(x) · 18시가 지난 한국 날짜(d). 덜 받은 종목의 그 실행분은 쓰지 않는다
    tds = sorted({b['td'] for sym in X for b in X[sym][0] if b['td'] >= start.isoformat()}); wrote = []
    pool = {}                                                         # (거래일) → 봉 목록(가지 파일 + 이번에 받은 것)
    for td in sorted(set(tds) | {t0.isoformat()}):
        p = os.path.join(xdir, td[:7], td + '.csv.gz'); old = read_gz(p); m = {(r['sym'], r['ny']): r for r in old}
        for sym in X:
            for b in X[sym][0]:
                if b['td'] == td: m[(sym, b['ny'])] = b
        pool[td] = list(m.values())
        ok_syms = {sym for sym in X if X[sym][1]}
        if td in tds and S.complete(td, now) and not a.dry:
            oldk = {(o['sym'], o['ny']) for o in old}; keep = [r for r in pool[td] if (r['sym'] in ok_syms and (r['sym'], td) not in skip) or (r['sym'], r['ny']) in oldk]
            if keep and write_gz(p, keep): wrote.append('x ' + td)
            miss = sorted(set(pending.get(td, [])) - ok_syms | {sym for sym in X if not X[sym][1]})         # 이번에도 덜 받은 종목은 숙제로 남긴다(다음 실행이 이 거래일부터 다시 받음)
            if miss: pending[td] = miss
            else: pending.pop(td, None)
    daytime = lambda b: b['ny'][11:13] >= '20' or b['ny'][11:13] < '04'      # 주간거래 창 = 뉴욕 20:00~04:00(한국 겨울 10~18시 · 서머타임 09~17시)
    kd = sorted({b['kst'][:10] for sym in Dm for b in Dm[sym][0] if daytime(b)}); dpool = {}
    for d in kd:
        p = os.path.join(ddir, d[:7], d + '.csv.gz'); old = read_gz(p); m = {(r['sym'], r['ny']): r for r in old}
        for sym in Dm:
            for b in Dm[sym][0]:
                if b['kst'][:10] == d and daytime(b) and (sym, d) not in dskip: m[(sym, b['ny'])] = b
        dpool[d] = list(m.values()); dd = S._d(d)
        if dpool[d] and now >= datetime(dd.year, dd.month, dd.day, 4, tzinfo=NY) and not a.dry and all(Dm[s][1] for s in Dm):
            if write_gz(p, dpool[d]): wrote.append('d ' + d)
    # ── 요약: 이번에 봉이 있는 거래일마다 종목별 한 줄
    old = list(csv.DictReader(open(SESS_CSV, encoding='utf-8'))) if os.path.exists(SESS_CSV) else []; M = {(r['date'], r['sym']): {c: r.get(c, '') for c in SCOLS} for r in old}; n_new = 0
    for td in tds:
        if not S.is_trading_day(td): continue
        T0 = S.prev_trading_day(td).isoformat()
        for sym, *_ in syms:
            xD = sorted((r for r in pool.get(td, []) if r['sym'] == sym), key=lambda r: r['ny']); x0 = sorted((r for r in pool.get(T0, []) if r['sym'] == sym), key=lambda r: r['ny'])
            if T0 not in pool: x0 = sorted((r for r in read_gz(os.path.join(xdir, T0[:7], T0 + '.csv.gz')) if r['sym'] == sym), key=lambda r: r['ny'])
            dD = sorted((r for r in dpool.get(td, []) if r['sym'] == sym), key=lambda r: r['ny'])
            if (sym, td) in skip: continue
            row = summarize(td, sym, xD, x0, dD, closes.get(sym, {}), now)
            if not row: continue
            prev = M.get((td, sym))
            if prev:                                                  # 이미 채운 칸은 지우지 않는다(이번 실행이 덜 받았을 때)
                for c in SCOLS:
                    if row[c] == '' and prev.get(c, '') != '' and c != 'asof': row[c] = prev[c]
                if all(row[c] == prev.get(c, '') for c in SCOLS if c != 'asof'): row['asof'] = prev.get('asof', row['asof'])
            if row != prev: n_new += 1
            M[(td, sym)] = row
    order = [s[0] for s in SYMS]; rows = sorted(M.values(), key=lambda r: (r['date'], order.index(r['sym']) if r['sym'] in order else 99))
    PJ = page_json(rows, live, now, notes)
    cur_rows = [r for r in PJ['rows'] if r['sym'] in ('QQQ', 'NVDA', 'SOXX')]
    log(f"요약 {len(rows)}줄(바뀐 줄 {n_new}) · 최신 {PJ['date']} · " + ' · '.join(f"{r['sym']} 애프터 {r['r_post']} 15:30 {r['r_1530']} 야간끝 {r['r_ov']} 지금 {(r.get('last') or {}).get('r')}" for r in cur_rows))
    if a.dry: log('시험 실행 — 파일을 쓰지 않음'); log(f'끝 — 조회 {k.calls}번 · 오류 {k.errors}'); return 0
    if n_new or not os.path.exists(SESS_CSV):
        os.makedirs(os.path.dirname(SESS_CSV), exist_ok=True)
        with open(SESS_CSV, 'w', encoding='utf-8', newline='') as f: w = csv.DictWriter(f, SCOLS, lineterminator='\n'); w.writeheader(); w.writerows(rows)
    os.makedirs(os.path.dirname(PAGE_JSON), exist_ok=True); json.dump(PJ, open(PAGE_JSON, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    st = {'asof': now.astimezone(KST).strftime('%Y-%m-%d %H:%M KST'), 'x_days': len(sorted(f for _, _, fs_ in os.walk(xdir) for f in fs_ if f.endswith('.csv.gz'))) if os.path.isdir(xdir) else 0,
          'wrote': wrote, 'short': short, 'pending': pending, 'calls': k.calls, 'errors': k.errors, 'syms': [s[0] for s in syms]}
    json.dump(st, open(os.path.join(a.bars, 'state.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    log(f"가지에 쓴 파일 {len(wrote)}개: {wrote[:12]}{' …' if len(wrote) > 12 else ''} · 끝 — 조회 {k.calls}번 · 오류 {k.errors}")
    return 0


if __name__ == '__main__':
    sys.exit(main())

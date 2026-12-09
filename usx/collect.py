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
                실행마다 그때까지 받은 봉을 더해 올린다 — 받는 중인 날의 파일도 있다(state.json 의 partial). 애프터마켓까지 끝난 날은 complete 로 넘어간다.
  main          usx/data/sessions.csv(한국 날짜 = 미국 거래일마다 종목별 한 줄) · docs/fo/data/usx.json(선물옵션 웹판 12절이 읽음)
한국투자 분봉의 버릇 — '자정 전 창'(2026-12-08 확인, 이 수집의 저장 방식이 여기서 나옴)
  뉴욕 20:00~23:59(한국 겨울 10:00~13:59)의 봉은 다음 날 같은 시각의 체결이 들어오면 그 봉에 섞인다: 시가는 그날 것으로 남고 고가·저가·종가(·거래량)에 다음 날 것이 들어간다.
  정규 거래소 칸·주간거래 칸이 모두 같다. 2026-11-13~12-08 의 17일 가운데 다음 날 세션이 지나간 11일(월~목)이 전부 그랬고, 금요일·휴장 전날(다음 날 세션이 없음)과 아직 다음 날이 오지 않은 날은 멀쩡했다.
  그래서 ① 이 창의 봉은 그 거래일의 뉴욕 20:00(한국 다음 날 10:00) 전에 받은 것만 가지에 넣고 ② 한 번 넣은 것은 다시 받은 값으로 바꾸지 않으며 ③ 늦게 받은 것은 버린다(빈칸으로 둠).
  당일 15:49·18:07 과 다음 날 07:27 실행이 모두 빠지면 그날 야간 세션 앞 3시간(한국 11:00~13:59)은 되살릴 수 없다 — 그 칸(야간 첫 값·13:00·고가·저가·거래량)은 빈칸이 된다.
  state.json 의 win(정규 거래소 칸)·dwin(주간거래 칸)이 '이 창을 제때 다 받은 종목'이고, 요약의 그 칸들은 여기에 든 종목만 채운다.
요약 칸(sessions.csv) — 전부 '값'(달러)이고 등락률은 ref 로 나눠 읽는 쪽이 낸다
  ref_date·ref·ref_src  기준 = 앞 거래일 정규장 공식 종가(없으면 정규장 마지막 1분봉). 일별 시세의 그날 종가는 그 거래일 애프터마켓이 끝나고 2시간 뒤(CLOSE_OK)부터만
                        공식 종가로 쓴다 — 그 전에는 애프터마켓 체결가가 들어 있다(2026-12-09 확인). 그래서 아침 07:27·토 10:12 실행의 기준은 정규장 마지막 1분봉이다
  post                  앞 거래일 애프터마켓 끝 값 — 한국투자 분봉은 애프터마켓을 뉴욕 19:00(한국 겨울 09:00)까지만 준다(20:00 까지가 아님, 2026-12-08 확인)
  ov_open·p1300·p1450·p1530(+t1530)·ov_last·ov_hi·ov_lo·ov_vol·ov_n·ov_amt   야간 세션: 첫 값 · 한국 13:00·14:50·15:30 시점 값(그 시각 이전 마지막 봉) · 끝 값 · 고가·저가·거래량(주)·봉 수·거래대금(달러, 1분봉 거래대금 합 — 2026-12-09 추가)
  pre2000·pre_last      프리마켓: 한국 20:00 시점 값 · 끝 값
  reg_close             그 거래일 정규장 공식 종가(애프터마켓이 끝나고 2시간 뒤부터 = 다음 날 15:49 실행에서 채워짐. 그 전에는 빈칸)
  d_pause·d1530·d_last·d_n  주간거래 칸(대체거래소): 쉬는 시간(뉴욕 20~21시) 끝 값 · 한국 15:30 시점 값 · 끝 값 · 봉 수
  정규장이 끝나면 다음 거래일 줄을 미리 만든다(기준만 채움) — 아침 07:27 실행이 '종가 뒤 애프터마켓 지금'을 화면에 내도록.
  ov_open·p1300(겨울)·ov_hi·ov_lo·ov_vol·ov_n·ov_amt·d_pause·d_n 은 '자정 전 창'을 제때 받은 종목만 채운다(위 버릇).
규칙: 지나지 않은 시각의 칸은 비워 둔다(추정으로 채우지 않음). 조회가 끊겨 덜 받은 종목은 받은 데까지만 넣고 다음 실행이 이어 받는다(그동안 그 거래일은 complete 로 넘어가지 않음).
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
SCOLS = ['date', 'sym', 'ref_date', 'ref', 'ref_src', 'post', 'ov_open', 'p1300', 'p1450', 'p1530', 't1530', 'ov_last', 'ov_hi', 'ov_lo', 'ov_vol', 'ov_n', 'ov_amt',
         'pre2000', 'pre_last', 'reg_close', 'd_pause', 'd1530', 'd_last', 'd_n', 'asof']
SESS_CSV = os.path.join(ROOT, 'usx', 'data', 'sessions.csv'); PAGE_JSON = os.path.join(ROOT, 'docs', 'fo', 'data', 'usx.json')
MAX_BACK = 6          # 평소 실행이 거슬러 올라가는 거래일 수(빠진 날 이어 받기)
CLOSE_OK = timedelta(hours=2)   # 일별 시세의 그날 종가(clos)를 공식 종가로 믿는 때 = 그 거래일 애프터마켓이 끝나고 2시간 뒤(뉴욕 22:00 · 겨울 한국 12:00).
                                # 그 전에는 애프터마켓 체결가가 들어 있다(2026-12-09 확인: QQQ 07:27 648.98 · 07:59 648.96 → 12:00·15:49 649.73 = 공식 종가)
WIN_F = ('ov_open', 'p1300', 'ov_hi', 'ov_lo', 'ov_vol', 'ov_n', 'ov_amt')      # '자정 전 창'을 제때 받았을 때만 채우는 칸(정규 거래소 칸) — 주간거래 칸은 d_pause·d_n
in_win = lambda r, td: r['ny'][11:13] >= '20' and r['ny'][:10] < str(td)[:10]   # 자정 전 창: 거래일 td 의 앞머리 — 뉴욕 전날 20:00~23:59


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


def trusted(td, now):
    """거래일 td 의 '자정 전 창' 봉을 지금 받아도 믿을 수 있는가 — 섞이는 때는 뉴욕 달력으로 td 날 20:00 뒤(다음 세션이 그 창을 지나갈 때). 다음 날이 거래일이 아니면 섞이지 않는다."""
    t = S._d(td)
    return now < datetime(t.year, t.month, t.day, 20, tzinfo=NY) or not S.is_trading_day(t + timedelta(days=1))


def win_done(td, now):
    """거래일 td 의 '자정 전 창'이 다 지났는가(뉴욕 td 날 00:00)."""
    t = S._d(td); return now >= datetime(t.year, t.month, t.day, tzinfo=NY)


def merge(old, new, td, now):
    """가지에 있던 봉 + 이번에 받은 봉 → (합친 봉, 늦어서 버린 봉 수, [저장분과 견준 창 봉 수, 그중 종가가 달라진 수]).
    창 밖은 새 값으로 바꾸고(받는 중이던 마지막 봉 때문), 창 안은 먼저 받아 둔 것을 지키며 늦게 받은 것은 버린다.
    늦게 다시 받은 창 봉이 저장분과 얼마나 다른지도 센다 — 한국투자가 여전히 섞는지 날마다 보는 눈금(값은 저장분 그대로 둠)."""
    m = {(r['sym'], r['ny']): r for r in old}; ok = trusted(td, now); late = 0; cmp_ = [0, 0]
    for b in new:
        kk = (b['sym'], b['ny'])
        if in_win(b, td):
            if kk in m:
                if not ok: cmp_[0] += 1; cmp_[1] += fnum(m[kk]['close']) != fnum(b['close'])
                continue
            if not ok: late += 1; continue
        m[kk] = b
    return list(m.values()), late, cmp_


def summarize(D, sym, xD, x0, dD, closes, now, head, dhead):
    """거래일 D(= 한국 날짜 D) 한 줄. xD: D 의 정규 거래소 봉 · x0: 앞 거래일 봉 · dD: 한국 날짜 D 의 주간거래 봉 · head·dhead: 그 종목이 '자정 전 창'을 제때 다 받았는가.
    지나지 않은 칸, 창을 제때 못 받아 믿을 수 없는 칸은 빈칸."""
    Sd = S.sessions(D); T0 = S.prev_trading_day(D); S0 = S.sessions(T0); row = {c: '' for c in SCOLS}; row.update(date=D, sym=sym, ref_date=T0.isoformat())
    last = lambda b: fnum(b[-1]['close']) if b else None
    inside = lambda bars, a, b: [r for r in bars if a <= nyt(r) < b]
    kn = now.astimezone(KST).strftime('%Y-%m-%d %H:%M'); dd = S._d(D)
    in_w = lambda hm: datetime.strptime(f'{D} {hm}', '%Y-%m-%d %H:%M').replace(tzinfo=KST).astimezone(NY).hour >= 20      # 그 한국 시각이 자정 전 창 안인가(겨울 13:00 은 안, 서머타임에는 밖)
    ref = closes.get(T0.isoformat()) if now >= S0['post'][1] + CLOSE_OK else None; src = '공식 종가'     # 그 전(아침 07:27·토 10:12 실행)은 아래 정규장 마지막 1분봉
    if ref is None:
        reg = inside(x0, *S0['regular']); ref = last(reg); src = '정규장 마지막 1분봉'
    if ref is None: return None
    row.update(ref=fs(ref), ref_src=src)
    if now >= S0['post'][1]: row['post'] = fs(last(inside(x0, *S0['post'])))
    if Sd['overnight']:
        ov = inside(xD, *Sd['overnight'])
        if ov:
            if head: row['ov_open'] = fs(fnum(ov[0]['open']))
            for col, hm in (('p1300', '13:00'), ('p1450', '14:50'), ('p1530', '15:30')):
                if kn >= f'{D} {hm}' and (head or not in_w(hm)):
                    b = [r for r in ov if r['kst'] <= f'{D} {hm}']
                    row[col] = fs(last(b))
                    if col == 'p1530' and b: row['t1530'] = b[-1]['kst'][11:]
            if now >= Sd['overnight'][1]:
                row['ov_last'] = fs(last(ov))
                if head: row.update(ov_hi=fs(max(fnum(r['high']) or 0 for r in ov)), ov_lo=fs(min(fnum(r['low']) or 9e9 for r in ov)), ov_vol=fs(sum(fnum(r['vol']) or 0 for r in ov), 0), ov_n=str(len(ov)),
                                    ov_amt=fs(sum(fnum(r['amt']) or 0 for r in ov), 0) if all(r.get('amt', '') != '' for r in ov) else '')
    pre = inside(xD, *Sd['pre'])
    if pre:
        if kn >= f'{D} 20:00': row['pre2000'] = fs(last([r for r in pre if r['kst'] <= f'{D} 20:00']))
        if now >= Sd['pre'][1]: row['pre_last'] = fs(last(pre))
    if now >= Sd['post'][1] + CLOSE_OK and closes.get(D): row['reg_close'] = fs(closes[D])          # 공식 종가로 믿을 수 있을 때만(그 전에는 빈칸)
    if dD:
        d21 = datetime(dd.year, dd.month, dd.day, tzinfo=NY) - timedelta(hours=3); d04 = datetime(dd.year, dd.month, dd.day, 4, tzinfo=NY)
        if now >= d21 and dhead: row['d_pause'] = fs(last([r for r in dD if nyt(r) < d21]))                    # 쉬는 시간(뉴욕 20~21시) 끝 값
        if kn >= f'{D} 15:30' and (dhead or not in_w('15:30')): row['d1530'] = fs(last([r for r in dD if r['kst'] <= f'{D} 15:30']))
        if now >= d04:
            row['d_last'] = fs(last(dD))
            if dhead: row['d_n'] = str(len(dD))
    row['asof'] = kn
    return row


def pct(a, b):
    a, b = fnum(a), fnum(b)
    return None if a is None or not b else round(100 * (a / b - 1), 3)


def page_json(rows, live, now, notes):
    """선물옵션 웹판 12절용. rows: sessions.csv 전체(dict 목록) · live: {sym: 가장 늦은 봉}. 등락률은 전부 기준(앞 거래일 정규장 종가) 대비 %."""
    dates = sorted({r['date'] for r in rows}); names = {s[0]: s[1] for s in SYMS}; order = [s[0] for s in SYMS]; st, td = S.stage(now)
    by = {(r['date'], r['sym']): r for r in rows}

    def R(r, with_live):
        x = {'sym': r['sym'], 'name': names.get(r['sym'], r['sym']), 'ref_date': r['ref_date'], 'ref': fnum(r['ref']), 'ref_src': r['ref_src'],
             'r_post': pct(r['post'], r['ref']), 'r_open': pct(r['ov_open'], r['ref']), 'r_1300': pct(r['p1300'], r['ref']), 'r_1450': pct(r['p1450'], r['ref']),
             'r_1530': pct(r['p1530'], r['ref']), 't1530': r['t1530'], 'r_ov': pct(r['ov_last'], r['ref']), 'ov_vol': fnum(r['ov_vol']), 'ov_n': fnum(r['ov_n']),
             'r_pre2000': pct(r['pre2000'], r['ref']), 'r_pre': pct(r['pre_last'], r['ref']), 'r_reg': pct(r['reg_close'], r['ref']), 'r_d1530': pct(r['d1530'], r['ref'])}
        p0 = by.get((r['ref_date'], r['sym']))                                    # 기준일 줄 — 그날 정규장이 앞 종가 대비 얼마였나(화면 '그날 +x%')
        x['ref_chg'] = pct(p0['reg_close'] or r['ref'], p0['ref']) if p0 else None   # 공식 종가가 아직이면 이 줄의 기준(정규장 마지막 1분봉 — 화면에 '(1분봉)' 표시)으로
        lv = live.get(r['sym']); S0 = S.sessions(r['ref_date'])
        if with_live and lv and x['ref'] and S0 and nyt(lv) >= S0['regular'][1] and lv['td'] in (r['date'], r['ref_date']):   # 기준 종가 뒤의 가장 늦은 봉(가장 새 날짜 줄에만)
            x['last'] = {'px': fnum(lv['close']), 'kst': lv['kst'], 'stage': S.NAMES[S.stage(nyt(lv))[0]], 'r': pct(lv['close'], x['ref'])}
        return x
    days = [{'date': d, 'rows': sorted((R(r, d == dates[-1]) for r in rows if r['date'] == d), key=lambda x: order.index(x['sym']) if x['sym'] in order else 99)} for d in dates[-5:]]
    hist = []
    for d in dates[-25:]:
        h = {'date': d}
        for r in rows:
            if r['date'] == d and r['sym'] in ('QQQ', 'SPY', 'SOXX', 'NVDA'): x = R(r, False); h[r['sym']] = {a: x[a] for a in ('r_post', 'r_open', 'r_1530', 'r_ov', 'r_pre', 'r_reg', 'r_d1530')}
        hist.append(h)
    t = S.trade_date(now) if st != 'closed' else S.next_trading_day(now.astimezone(NY).date())
    if dates and S.is_trading_day(dates[-1]) and S._d(dates[-1]) > t: t = S._d(dates[-1])       # 다음 거래일 줄을 이미 만들었으면 시간표도 그날 것으로
    return {'built': now.astimezone(KST).strftime('%Y-%m-%d %H:%M KST'), 'src': '한국투자 해외 시세(무료 시세) 1분봉 — usx/collect.py · 워크플로 usx(화~금 07:27 · 토 10:12 · 평일 15:49·18:07)',
            'date': dates[-1] if dates else None, 'stage': {'now': S.NAMES[st], 'trade_date': td.isoformat() if td else None}, 'times': S.kst_table(t), 'times_date': t.isoformat(),
            'summer': now.astimezone(NY).utcoffset() == timedelta(hours=-4), 'cal': {'start': S.START_235.isoformat(), 'holidays': sorted(S.HOLIDAYS), 'early': sorted(S.EARLY)},
            'days': days, 'hist': hist, 'notes': notes}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--bars', required=True, help='us-bars 가지를 받아 둔 폴더'); ap.add_argument('--since', default='', help='이 미국 거래일부터 다시 받기(과거 채우기)')
    ap.add_argument('--dry', action='store_true', help='받아서 로그만(파일을 쓰지 않음)'); ap.add_argument('--syms', default='', help='시험용: 쉼표로 고른 종목만'); a = ap.parse_args()
    k = KIS(gap=0.5)             # 같은 키 한도(오류 없는 범위 초당 10건)를 실시간 수집기들과 나눠 쓴다 — 이 수집은 초당 2건 안쪽, 장중(09:00~15:47)에는 돌지 않는다
    if not k.ok(): log('키 없음 — 끝'); return 0
    now = datetime.now(NY); notes = []; syms = [s for s in SYMS if not a.syms or s[0] in a.syms.split(',')]
    xdir = os.path.join(a.bars, 'x'); ddir = os.path.join(a.bars, 'd'); spath = os.path.join(a.bars, 'state.json')
    files = lambda d: sorted(os.path.join(r, f) for r, _, fs_ in os.walk(d) for f in fs_ if f.endswith('.csv.gz')) if os.path.isdir(d) else []
    fday = lambda p: os.path.basename(p)[:10]
    have = [fday(p) for p in files(xdir)]
    try: st0 = json.load(open(spath, encoding='utf-8'))
    except Exception: st0 = {}
    v2 = st0.get('v', 1) >= 2; win = {d: list(v) for d, v in (st0.get('win') or {}).items()}; dwin = {d: list(v) for d, v in (st0.get('dwin') or {}).items()}; wrote = []
    # 한 번만(v1 → v2): 2026-12-08 22:09 과거 채우기 때 늦게 받아 섞여 있는 '자정 전 창' 봉을 지운다 — 다음 날이 거래일인 날짜만(금요일·휴장 전날 것은 멀쩡)
    stale = lambda d: (not v2) and S.is_trading_day(S._d(d) + timedelta(days=1))
    load = lambda p: [r for r in read_gz(p) if not (stale(fday(p)) and in_win(r, fday(p)))]
    if not v2:
        n_s = 0
        for p in files(xdir) + files(ddir):
            if not S.is_trading_day(fday(p)):                         # 미국 거래일이 아닌 날짜의 파일(일요일 날짜로 찍혀 온 주간거래 봉 몇 개) — 어느 세션 것인지 알 수 없어 지운다
                if not a.dry: os.remove(p); wrote.append(('x ' if p.startswith(xdir) else 'd ') + fday(p) + '(거래일 아님 — 지움)')
                continue
            raw = read_gz(p); keep = load(p)
            if len(keep) != len(raw):
                n_s += len(raw) - len(keep)
                if not a.dry and write_gz(p, keep): wrote.append(('x ' if p.startswith(xdir) else 'd ') + fday(p) + '(섞인 봉 지움)')
        log(f'저장 방식 바꿈(v2): 늦게 받아 섞인 자정 전 창 봉 {n_s:,}개를 지움' + (' — 시험 실행이라 파일은 그대로' if a.dry else ''))
    cur = S.trade_date(now) if S.stage(now)[0] != 'closed' else S.prev_trading_day(S.next_trading_day(now.date()))   # 지금 열려 있거나 가장 늦게 열렸던 거래일
    floor = S.prev_trading_day(cur, MAX_BACK)
    comp = st0.get('complete') or max([d for d in have if S.complete(d, now)], default=None)             # 애프터마켓까지 다 받아 마감한 마지막 거래일
    if a.since: start = S._d(a.since); start = start if S.is_trading_day(start) else S.next_trading_day(start)
    else: start = max(min(S.next_trading_day(comp) if comp else S.prev_trading_day(cur, 2), cur), floor)
    since = datetime.combine(start - timedelta(days=1), datetime.min.time()).replace(hour=20)            # 그 거래일의 주간거래 시작(뉴욕 전날 20:00)
    t0 = S.prev_trading_day(start)                                    # 첫 줄의 기준(앞 거래일) — 파일이 없으면 그날 정규장부터 받는다
    if t0.isoformat() not in have: since = S.sessions(t0)['regular'][0].replace(tzinfo=None)
    mins = (now.replace(tzinfo=None) - since).total_seconds() / 60
    log(f"지금 뉴욕 {now:%m-%d %H:%M} · {S.NAMES[S.stage(now)[0]]} · 받을 범위: 거래일 {start} ~ {cur} (뉴욕 {since:%m-%d %H:%M} 부터, 약 {mins / 60:.0f}시간) · 가지에 있는 날 {len(have)}개 · 마감한 날 {comp or '없음'}")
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
    # ── 가지에 쓰기: 받은 데까지 실행마다 더한다. '자정 전 창' 봉은 제때 받은 것만 넣고, 넣은 것은 바꾸지 않는다(merge)
    tds = sorted({b['td'] for sym in X for b in X[sym][0] if b['td'] >= start.isoformat() and S.is_trading_day(b['td'])}); pool = {}; late_n = 0; mixed = [0, 0]
    for td in sorted(set(tds) | {t0.isoformat()}):
        p = os.path.join(xdir, td[:7], td + '.csv.gz')
        pool[td], late, c_ = merge(load(p), [b for sym in X for b in X[sym][0] if b['td'] == td and (sym, td) not in skip], td, now); late_n += late; mixed = [mixed[0] + c_[0], mixed[1] + c_[1]]
        if td not in tds: continue
        if trusted(td, now) and win_done(td, now):                    # 창이 다 지났고 아직 섞이기 전에 끝까지 받은 종목 = 그 창을 제때 다 받은 종목
            win[td] = sorted(set(win.get(td, [])) | {sym for sym in X if X[sym][1] and (sym, td) not in skip and any(b['td'] == td for b in X[sym][0])})
        if not a.dry and write_gz(p, pool[td]): wrote.append('x ' + td)
    daytime = lambda b: b['ny'][11:13] >= '20' or b['ny'][11:13] < '04'      # 주간거래 창 = 뉴욕 20:00~04:00(한국 겨울 10~18시 · 서머타임 09~17시)
    kd = sorted({b['kst'][:10] for sym in Dm for b in Dm[sym][0] if daytime(b) and b['kst'][:10] >= start.isoformat() and S.is_trading_day(b['kst'][:10])}); dpool = {}   # 한국 날짜 = 미국 거래일인 날만(일요일 날짜로 찍혀 오는 봉은 버림)
    for d in kd:
        p = os.path.join(ddir, d[:7], d + '.csv.gz')
        dpool[d], late, c_ = merge(load(p), [b for sym in Dm for b in Dm[sym][0] if b['kst'][:10] == d and daytime(b) and (sym, d) not in dskip], d, now); late_n += late; mixed = [mixed[0] + c_[0], mixed[1] + c_[1]]
        if trusted(d, now) and win_done(d, now):
            dwin[d] = sorted(set(dwin.get(d, [])) | {sym for sym in Dm if Dm[sym][1] and (sym, d) not in dskip and any(b['kst'][:10] == d and in_win(b, d) for b in Dm[sym][0])})
        if dpool[d] and not a.dry and write_gz(p, dpool[d]): wrote.append('d ' + d)
    if late_n: log(f'자정 전 창 봉 {late_n:,}개는 늦게 받아(다음 날 체결과 섞였을 수 있어) 버림')
    if mixed[0]: log(f'섞임 눈금: 먼저 받아 둔 자정 전 창 봉 {mixed[0]:,}개를 늦게 다시 받아 보니 종가가 달라진 것 {mixed[1]:,}개({100 * mixed[1] / mixed[0]:.0f}%) — 저장분은 그대로 둠')
    for td in tds:                                                    # 마감: 애프터마켓까지 끝났고 덜 받은 종목이 없으면(또는 이어 받기 범위를 벗어났으면) 순서대로 넘긴다
        if comp and td <= comp: continue
        if S.complete(td, now) and (not short or td < floor.isoformat()): comp = td
        else: break
    # ── 요약: 이번에 봉이 있는 거래일마다 종목별 한 줄
    old = list(csv.DictReader(open(SESS_CSV, encoding='utf-8'))) if os.path.exists(SESS_CSV) else []; M = {(r['date'], r['sym']): {c: r.get(c, '') for c in SCOLS} for r in old}; n_new = 0
    if not v2:                                                        # 한 번만: 섞인 봉으로 채웠던 칸을 비운다(위에서 지운 봉과 같은 날짜)
        for (d, sym), r in M.items():
            if stale(d):
                for c in WIN_F + ('d_pause', 'd_n'):
                    if r.get(c): r[c] = ''; n_new += 1
    sum_days = list(tds)
    if now >= S.sessions(cur)['regular'][1] and cur.isoformat() in tds:           # 정규장이 끝났으면 다음 거래일 줄을 미리 만든다(기준 = 방금 끝난 정규장 종가) — 아침에 '종가 뒤 애프터마켓 지금'을 보려는 것
        nx = S.next_trading_day(cur).isoformat()
        if nx not in sum_days: sum_days.append(nx)
    for td in sum_days:
        if not S.is_trading_day(td): continue
        T0 = S.prev_trading_day(td).isoformat()
        for sym, *_ in syms:
            if (sym, td) in skip: continue
            xD = sorted((r for r in pool.get(td, []) if r['sym'] == sym), key=lambda r: r['ny']); x0 = sorted((r for r in pool.get(T0, []) if r['sym'] == sym), key=lambda r: r['ny'])
            if T0 not in pool: x0 = sorted((r for r in load(os.path.join(xdir, T0[:7], T0 + '.csv.gz')) if r['sym'] == sym), key=lambda r: r['ny'])
            dD = sorted((r for r in dpool.get(td, []) if r['sym'] == sym), key=lambda r: r['ny'])
            head = sym in win.get(td, []); dhead = sym in dwin.get(td, [])
            row = summarize(td, sym, xD, x0, dD, closes.get(sym, {}), now, head, dhead)
            if not row: continue
            prev = M.get((td, sym))
            if prev:                                                  # 이미 채운 칸은 지우지 않는다(이번 실행이 덜 받았을 때) — 창을 제때 못 받은 칸은 예외로 비운다
                for c in SCOLS:
                    if c in WIN_F and not head: continue
                    if c in ('d_pause', 'd_n') and not dhead: continue
                    if row[c] == '' and prev.get(c, '') != '' and c != 'asof': row[c] = prev[c]
                if all(row[c] == prev.get(c, '') for c in SCOLS if c != 'asof'): row['asof'] = prev.get('asof', row['asof'])
            if row != prev: n_new += 1
            M[(td, sym)] = row
    order = [s[0] for s in SYMS]; rows = sorted(M.values(), key=lambda r: (r['date'], order.index(r['sym']) if r['sym'] in order else 99))
    lost = sorted({td for td in tds if S.sessions(td)['overnight'] and win_done(td, now) and not trusted(td, now) and any(s_[0] not in win.get(td, []) for s_ in syms)})
    if lost: notes.append('야간 세션 앞부분(한국 11:00~13:59)을 제때 받지 못한 날: ' + ', '.join(d[5:].replace('-', '/') for d in lost[-5:]) + ' — 그 칸은 빈칸')
    PJ = page_json(rows, live, now, notes)
    cur_rows = [r for r in (PJ['days'][-1]['rows'] if PJ['days'] else []) if r['sym'] in ('QQQ', 'NVDA', 'SOXX')]
    log(f"요약 {len(rows)}줄(바뀐 줄·칸 {n_new}) · 최신 {PJ['date']} · " + ' · '.join(f"{r['sym']} 애프터 {r['r_post']} 13:00 {r['r_1300']} 15:30 {r['r_1530']} 야간끝 {r['r_ov']} 지금 {(r.get('last') or {}).get('r')}" for r in cur_rows))
    if a.dry: log('시험 실행 — 파일을 쓰지 않음'); log(f'끝 — 조회 {k.calls}번 · 오류 {k.errors}'); return 0
    if n_new or not os.path.exists(SESS_CSV):
        os.makedirs(os.path.dirname(SESS_CSV), exist_ok=True)
        with open(SESS_CSV, 'w', encoding='utf-8', newline='') as f: w = csv.DictWriter(f, SCOLS, lineterminator='\n'); w.writeheader(); w.writerows(rows)
    os.makedirs(os.path.dirname(PAGE_JSON), exist_ok=True); json.dump(PJ, open(PAGE_JSON, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    keep = lambda m: {d: m[d] for d in sorted(m)[-40:]}
    st = {'v': 2, 'asof': now.astimezone(KST).strftime('%Y-%m-%d %H:%M KST'), 'complete': comp, 'partial': [td for td in tds if not comp or td > comp], 'x_days': len(files(xdir)), 'd_days': len(files(ddir)),
          'win': keep(win), 'dwin': keep(dwin), 'wrote': wrote[-60:], 'short': short, 'late_dropped': late_n, 'mixed_check': {'compared': mixed[0], 'changed': mixed[1]}, 'calls': k.calls, 'errors': k.errors, 'syms': [s[0] for s in syms],
          '_note': 'complete = 애프터마켓까지 다 받아 마감한 마지막 미국 거래일 · partial = 받는 중인 날(파일이 덜 참) · win·dwin = 자정 전 창(뉴욕 20:00~23:59)을 제때 다 받은 종목(정규 거래소 칸·주간거래 칸) · mixed_check = 먼저 받아 둔 창 봉을 늦게 다시 받았을 때 종가가 달라진 수(섞임이 계속되는지 보는 눈금) — usx/collect.py 머리말'}
    json.dump(st, open(spath, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    log(f"가지에 쓴 파일 {len(wrote)}개: {wrote[:10]}{' …' if len(wrote) > 10 else ''} · 마감한 날 {comp} · 받는 중 {st['partial']} · 끝 — 조회 {k.calls}번 · 오류 {k.errors}")
    return 0


if __name__ == '__main__':
    sys.exit(main())

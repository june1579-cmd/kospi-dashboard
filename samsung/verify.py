#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""삼성전자 분석창 — 자료 내용 자동 대조(2026-12-24 사용자 요청 "화면 확인 검증, 자료 내용 확인 검증, 시안성 평가 후 개선").

매일 수집이 끝난 뒤(samsung-daily·samsung-intraday) 자료 가지의 값을 서로 다른 출처끼리 맞춰 보고 결과를 docs/samsung/data/verify.json 에 남긴다 → 웹판 「자료 검증」 표.
  · 맞음(ok=true) / 다름(ok=false, 다른 날을 적음) / 확인 불가(ok=null, 이유를 적음) 세 가지로만 적는다. 값을 고치지 않는다(고치는 일은 daily.py·intraday.py).
  · 바깥 대조는 로그인 없는 네이버 증권 공개 화면 2~3건뿐(실패하면 '확인 불가'). 한국투자·KRX 호출 없음, 주문·로그인 없음.
  python samsung/verify.py --sd _sd --docs docs/samsung/data [--no-net]
표준 라이브러리만 쓴다.
"""
import argparse, csv, glob, gzip, json, os, sys, urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
CODE = os.environ.get('SAM_CODE', '005930')
UA = {'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1', 'Referer': 'https://m.stock.naver.com/', 'Accept': 'application/json'}
SPLIT = '2018-05-04'                       # 액면분할(1:50) 재상장일
IV0 = '2026-12-24'                         # 장중 투자자 기록(samsung/hook.py)을 시작한 날
GAP21 = (lambda d: d == '2026-12-21', '그날 08:00~12:00 실시간 기록이 남아 있지 않음 — 화면은 그 구간을 통합 1분봉으로 채우고 매수·매도 구분 없음으로 표시함')
C = []                                     # 검사 결과


def log(*a): print(f'[{now():%H:%M:%S}]', *a, flush=True)
def f(v):
    try: return None if v in (None, '') else float(str(v).replace(',', ''))
    except (TypeError, ValueError): return None
def load(sd, name):
    p = os.path.join(sd, 'daily', name + '.csv')
    if not os.path.exists(p): return []
    with open(p, encoding='utf-8', newline='') as fh: return list(csv.DictReader(fh))
def won(x): return f'{x:,.0f}' if x is not None else '—'


def add(grp, name, how, total, bad, unit='일', tol='', note='', ok=None, show=4, known=None):
    """total 가운데 bad(설명 문자열 목록 — 날짜로 시작)이 다름. total 이 0 이면 확인 불가.
    known = (판정 함수, 까닭): 이미 조사해 출처 쪽 값이 그런 것으로 확인한 날 — '다름'으로 세지 않고 따로 적는다(새로 생긴 문제가 묻히지 않게)"""
    kn = [x for x in bad if known and known[0](x[:10])]; bad = [x for x in bad if x not in kn]
    if kn: note = (note + ' · ' if note else '') + f'알려진 예외 {len(kn)}{unit}({", ".join(x[:10] for x in kn[-3:][::-1])}{" 등" if len(kn) > 3 else ""}): {known[1]}'
    r = {'grp': grp, 'name': name, 'how': how, 'n': total, 'bad': len(bad), 'kn': len(kn), 'unit': unit, 'tol': tol, 'ex': bad[-show:][::-1], 'note': note}
    r['ok'] = ok if ok is not None else (None if not total else not bad)
    C.append(r); log(f"  {'✓' if r['ok'] else '확인 불가' if r['ok'] is None else '⚠'} {grp} · {name}: {total - len(bad)}/{total}{unit} {note} {r['ex'] if bad else ''}")
    return r


def net(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r: return json.loads(r.read().decode('utf-8'))


def limit_of(d):
    """그날의 가격제한폭(%) — 1995-04 앞은 가격대별 정액제라 넉넉히 8%"""
    return 8 if d < '1995-04-01' else 6 if d < '1996-11-25' else 8 if d < '1998-03-02' else 12 if d < '1998-12-07' else 15 if d < '2015-06-15' else 30


# ───────────────────────── 일별 ─────────────────────────
def un_day(sd, d):
    """그날 우리 실시간 기록의 통합 시가(08:00 첫 봉)와 누적 거래량 — 없으면 None"""
    try: j = json.load(gzip.open(os.path.join(sd, 'd', d + '.json.gz'), 'rt', encoding='utf-8'))
    except Exception: return None
    c = j.get('cols') or []; v = (j.get('sum') or {}).get('cum')
    return (j['bars'][0][c.index('o')], v) if j.get('bars') and v and 'o' in c else None


def check_price(sd, use_net):
    from samsung.daily import px_adjusted
    raw = load(sd, 'price'); px = px_adjusted(raw); P = {r['date']: r for r in raw}
    bad = []; dup = len(px) - len(P)
    for r in px:
        o, h, l, c = (f(r[k]) for k in 'ohlc')
        if None in (o, h, l, c) or not (l <= min(o, c) + 1e-9 and max(o, c) <= h + 1e-9): bad.append(f"{r['date']} 시{won(o)} 고{won(h)} 저{won(l)} 종{won(c)}")
    if dup: bad.append(f'같은 날짜 {dup}개 겹침')
    add('일봉', '시·종가가 고가와 저가 사이', '1987~ 모든 일봉', len(px), bad)
    bad = []; n = 0; prev = None
    for r in px:
        c = f(r['c'])
        if prev and c:
            n += 1; ch = (c / prev - 1) * 100; lim = limit_of(r['date']); tol = 100 / prev + 0.4          # 수정주가가 1원 단위로 반올림돼 생기는 차이
            if abs(ch) > lim + tol: bad.append(f"{r['date']} {ch:+.1f}%(그때 제한 ±{lim}%)")
        prev = c or prev
    add('일봉', '하루 변화가 그때의 가격제한폭 안', '1995-03-11 수정주가 끊김을 이은 뒤', n, bad)
    S = load(sd, 'short'); bad = []; n = 0
    for r in S:
        m, sh = f(r.get('mktcap')), f(r.get('list_shrs')); c = f((P.get(r['date']) or {}).get('c'))
        if not m or not sh or not c: continue
        n += 1; k = m / sh / (50 if r['date'] < SPLIT else 1)
        if abs(k / c - 1) > 0.0006: bad.append(f"{r['date']} 일봉 {won(c)} · KRX {won(k)}")
    add('일봉', '종가 = KRX 시가총액 ÷ 상장주식수', '한국투자 일봉 ↔ KRX 공매도 잔고 원본 파일(2016~)', n, bad)
    bad = []; n = 0
    for r in raw:
        a, b, c = f(r.get('v_un')), f(r.get('v')), f(r.get('v_nx'))
        if a is None or b is None or c is None: continue
        n += 1
        if abs(a - b - c) > 1: bad.append(f"{r['date']} 통합 {won(a)} · KRX+넥스트레이드 {won(b + c)}")
    add('일봉', '통합 거래량 = KRX + 넥스트레이드', '2025-03 넥스트레이드 개장 뒤', n, bad)
    if use_net:
        try:
            bad = []; n = 0; nt = ''; first = True
            for p in (1, 2):
                for x in net(f'https://m.stock.naver.com/api/stock/{CODE}/price?pageSize=60&page={p}'):
                    r = P.get(str(x.get('localTradedAt'))[:10]); top = first; first = False
                    if not r: continue
                    n += 1; a, b = (f(x.get('openPrice')), f(x.get('accumulatedTradingVolume'))), (f(r['o']), f(r['v']))
                    if a == b: continue
                    u = un_day(sd, r['date']) if top else None                                            # 네이버의 가장 새 줄은 다음 날 장이 열릴 무렵까지 통합(KRX+넥스트레이드) 기준 — 그때는 우리 통합 기록과 견준다(2026-12-29)
                    if u and a[0] == u[0] and a[1] and abs(a[1] / u[1] - 1) <= 0.003: nt = f"가장 새 줄 {r['date']} 은 네이버가 아직 통합 기준으로 보여 줘 통합끼리 견줌 — 네이버 시{won(a[0])} 거래량{won(a[1])} · 실시간 기록 시{won(u[0])} 거래량{won(u[1])}"; continue
                    bad.append(f"{r['date']} 네이버 시{won(a[0])} 거래량{won(a[1])} · 우리 {won(b[0])} {won(b[1])}")
            add('일봉', '시가·거래량 = 네이버 증권', '바깥 대조(최근 약 120거래일). 네이버 종가는 시간외까지 친 값이라 비교하지 않음', n, bad, note=nt)
        except Exception as e: add('일봉', '시가·거래량 = 네이버 증권', '바깥 대조', 0, [], note='네이버 응답 없음 ' + type(e).__name__)
    return P, [r['date'] for r in raw]


def check_misc(sd, P, days):
    last250 = days[-250:]
    # 공매도 비중·잔고
    S = load(sd, 'short'); bad = []; n = 0
    for r in S[-750:]:
        q, t, rt = f(r.get('s_qty')), f(r.get('total_vol')), f(r.get('s_rt'))
        if q is None or not t or rt is None: continue
        n += 1
        if abs(q / t * 100 - rt) > 0.02: bad.append(f"{r['date']} 비중 {rt} · 계산 {q / t * 100:.2f}")
    add('공매도', '비중 = 공매도 ÷ 거래량', 'KRX 공시 파일(넥스트레이드 포함) — 최근 3년', n, bad)
    bad = []; n = 0
    for r in S[-250:]:
        a, b = f(r.get('k_qty')), f(r.get('s_qty'))
        if a is None or b is None or r.get('src') == 'kis': continue
        n += 1
        if a > b * 1.0001: bad.append(f"{r['date']} KRX 만 {won(a)} · 통합 {won(b)}")
    if n: add('공매도', 'KRX 단독 수량 ≤ 통합 수량', '한국투자(KRX 만) ↔ KRX 공시 파일(통합)', n, bad)
    bad = []; n = 0
    for r in S[-750:]:
        q, v, p = f(r.get('s_qty')), f(r.get('s_val')), P.get(r['date'])
        if not q or not v or not p: continue
        n += 1; a = v / q; lo, hi = f(p['l']), f(p['h'])
        if not (lo * 0.985 <= a <= hi * 1.015): bad.append(f"{r['date']} 평균가 {won(a)} · 하루 {won(lo)}~{won(hi)}")
    add('공매도', '평균 공매도 가격이 그날 고·저 안', '금액 ÷ 수량', n, bad)
    # 대차 잔고 이어짐
    L = load(sd, 'loan')[-251:]; bad = []; n = 0
    for a, b in zip(L, L[1:]):
        x = [f(a.get('l_bal')), f(b.get('l_new')), f(b.get('l_rdmp')), f(b.get('l_bal'))]
        if None in x: continue
        n += 1; d = x[3] - (x[0] + x[1] - x[2])
        if abs(d) > x[3] * 0.001: bad.append(f"{b['date']} {d:+,.0f}주({d / x[3] * 100:+.2f}%)")
    add('대차', '어제 잔고 + 신규 − 상환 = 오늘 잔고', '한국투자 대차 일별(최근 1년)', n, bad, tol='±0.1%', known=(lambda d: d in ('2026-01-02', '2026-05-06'), '출처 잔고가 신규·상환 합보다 0.3~0.6% 작음, 까닭 확인 불가'))
    # 프로그램 순매수
    G = load(sd, 'prog')[-250:]; bad = []; n = 0
    for r in G:
        x = [f(r.get('p_netv')), f(r.get('p_buyv')), f(r.get('p_selv'))]
        if None in x: continue
        n += 1
        if abs(x[0] - (x[1] - x[2])) > max(2, abs(x[0]) * 1e-6): bad.append(f"{r['date']} {x[0] / 1e8:,.0f}억 · 매수−매도 {(x[1] - x[2]) / 1e8:,.0f}억")
    add('프로그램', '순매수 금액 = 매수 − 매도', '한국투자 프로그램 일별(최근 1년)', n, bad)
    # 액면분할(2018-05-04) 앞뒤가 이어지는지 — 화면용으로 고친 수량의 앞뒤 60거래일 가운데값
    from samsung.daily import SPLIT_QTY, split_adjusted
    bad = []; n = 0
    for nm, c, t in (('short', 'total_vol', '공매도 기준 거래량'), ('short', 'bal_qty', '공매도 잔고'), ('loan', 'l_bal', '대차 잔고'), ('credit', 'c_bal', '신용 잔고'), ('frgn_hold', 'vol_nv', '외국인 표 거래량')):
        rows = split_adjusted(nm, load(sd, nm)); a = sorted(v for v in (f(r.get(c)) for r in [r for r in rows if r['date'] < '2018-04-26'][-60:]) if v); b = sorted(v for v in (f(r.get(c)) for r in [r for r in rows if r['date'] >= '2018-05-04'][:60]) if v)
        if not a or not b: continue
        n += 1; k = b[len(b) // 2] / a[len(a) // 2]
        if not 0.2 <= k <= 5: bad.append(f'{t} 분할 뒤 ÷ 앞 = {k:.2f}배')
    add('수량', '액면분할(2018-05-04) 앞뒤가 이어짐', '50을 곱한 옛 수량 ↔ 분할 뒤 수량, 앞뒤 60거래일 가운데값', n, bad, '가지', '0.2~5배')
    # 빠진 날
    lag = {'inv12': ('투자자별', '투자자 12구분', 1), 'short': ('공매도', '공매도 거래', 1), 'prog': ('프로그램', '프로그램 일별', 1), 'loan': ('대차', '대차', 3), 'credit': ('신용', '신용', 4), 'frgn_hold': ('외국인 보유', '외국인 보유율', 2)}
    kv = {'short': 's_qty'}
    for nm, (g, t, lg) in lag.items():
        R = {r['date'] for r in load(sd, nm) if nm not in kv or r.get(kv[nm])}
        if not R: add(g, '빠진 날 없음', t, 0, [], note='자료 없음'); continue
        lo = min(R); want = [d for d in last250[:-lg] if d >= lo]; miss = [d for d in want if d not in R]
        add(g, '빠진 날 없음', f'{t} — 최근 1년 거래일마다 줄이 있는지(마지막 {max(R)})', len(want), miss, known=(lambda d: nm == 'frgn_hold' and d[5:7] in ('03', '06', '09', '12') and int(d[8:]) >= 26, '분기 말 배당락 무렵 하루를 네이버가 주지 않음') if nm == 'frgn_hold' else None)


# ───────────────────────── 하루치(틱·분봉) ─────────────────────────
def check_days(sd, P):
    SF = defaultdict(dict)
    for r in load(sd, 'stkfut'): SF[r['date']][r['code']] = f(r.get('v'))
    KF = {r['date']: f(r.get('v')) for r in load(sd, 'k200_fut')}
    VC = {r['date']: r for r in load(sd, 'volcmp')}                                                      # 시장별 1분봉 하루 합(samsung/daily.py volcmp)
    out = []; today = now().strftime('%Y-%m-%d'); FIN = {}
    for p in sorted(glob.glob(os.path.join(sd, 'd', '*.json.gz')))[-40:]:
        d = os.path.basename(p)[:10]
        try: j = json.load(gzip.open(p, 'rt', encoding='utf-8'))
        except Exception as e: log('  하루치 못 읽음', d, type(e).__name__); continue
        s = j.get('sum') or {}; ix = {c: i for i, c in enumerate(j.get('cols') or [])}; r = P.get(d) or {}
        vbar = sum(b[ix['v']] or 0 for b in j['bars']); vpv = sum(v[0] for v in (j.get('vp') or {}).values()) if isinstance(j.get('vp'), dict) else sum(x[1] for x in (j.get('vp') or []))
        off = f(r.get('v_un')); kc = None
        i, x = ix['m'], ix['c']
        reg = [b for b in j['bars'] if b[i] <= 15 * 60 + 30 and b[x]]
        if reg: kc = reg[-1][x]
        g = [y for y in (s.get('gaps') or []) if y[2] >= 1000]; fl = j.get('fill') or {}; vc = VC.get(d); m1 = {k: sum(f(vc.get(k + '_' + q)) or 0 for q in z) for k, z in (('j', ('reg', 'close', 'after')), ('nx', ('pre', 'reg', 'after')))} if vc else None
        o = {'d': d, 'vol': round(vbar), 'cum': s.get('cum'), 'off': off, 'cov': s.get('cov'), 'cov_bar': s.get('cov_bar'), 'vp': round(vpv), 'tick': s.get('tick_vol'), 'close': kc, 'off_close': None if f(r.get('c_tmp')) else f(r.get('c')), 'c_tmp': f(r.get('c_tmp')), 'gaps': g, 'bars': len(j['bars']),
             'match': s.get('match'), 'part': d == today and now().hour < 20, 'fill': fl.get('added'), 'miss': fl.get('miss'), 'm1': m1['j'] + m1['nx'] if m1 else None,
             'xo': round((f(r.get('v')) or 0) - m1['j']) if m1 and f(r.get('v')) else None, 'xn': round((f(r.get('v_nx')) or 0) - m1['nx']) if m1 and f(r.get('v_nx')) else None}
        sf = (j.get('fut') or {}).get('sf') or {}; c = max(sf, key=lambda q: sf[q].get('vol') or 0) if sf else None
        if c: o['sf'] = {'c': c, 'vol': sf[c].get('vol'), 'cum': sf[c].get('cum'), 'off': SF.get(d, {}).get(c)}
        kd = ((j.get('fut') or {}).get('kf') or {}).get('day')
        if kd: o['kf'] = {'c': kd.get('code'), 'vol': kd.get('vol'), 'cum': kd.get('cum'), 'off': KF.get(d)}
        iv = j.get('inv') or {}; o['inv'] = {k: len(iv.get(k) or []) for k in ('fg', 'pg', 'es')}
        o['inv'].update({'st': (j.get('split') or {}).get('n_fg_stale'), 'fn': bool(iv.get('fn')), 'fin': bool(iv.get('fin'))}); FIN[d] = {k: iv.get(k) for k in ('fn', 'fin') if iv.get(k)}
        out.append(o)
    full = [o for o in out if not o['part']]
    bad = [f"{o['d']} {won(o['close'])} · 공식 {won(o['off_close'])}" for o in full if o['close'] and o['off_close'] and o['close'] != o['off_close']]
    tm = [o for o in full if o['c_tmp']]
    add('하루치(틱)', '15:30 종가 = KRX 공식 종가', '우리가 받은 체결 ↔ 일봉', sum(1 for o in full if o['close'] and o['off_close']), bad,
        note=f"가장 새 거래일 {tm[-1]['d']} 은 아직 견주지 않음 — 한국투자가 다음 거래일 아침까지 종가 칸에 시간외 마지막 값({won(tm[-1]['c_tmp'])})을 줘서 15:30 체결가({won(tm[-1]['close'])})로 넣어 두었고, 공식 값이 오면 견줌" if tm else '')
    cmp_ = [o for o in full if o['cum'] and o['m1']]
    bad = [f"{o['d']} 누적 {won(o['cum'])} · 1분봉 합 {won(o['m1'])}({o['cum'] / o['m1'] * 100:.2f}%)" for o in cmp_ if abs(o['cum'] / o['m1'] - 1) > 0.002]
    add('하루치(틱)', '누적 거래량 = 시장별 1분봉 합', '실시간 누적 ↔ 한국투자 1분봉 하루 합(KRX 09:00~18:00 + 넥스트레이드 08:00~20:00)', len(cmp_), bad, tol='±0.2%')
    bad = []; big = []
    for o in cmp_:
        if o['xo'] is None or o['xn'] is None: continue
        if abs(o['xn']) > 0.001 * o['m1'] or o['xo'] < -0.001 * o['m1']: bad.append(f"{o['d']} 공식 − 1분봉 합: KRX {o['xo']:+,.0f}주 · 넥스트레이드 {o['xn']:+,.0f}주")
        elif o['off'] and o['xo'] > 0.01 * o['off']: big.append((o['xo'], f"{o['d'][5:].replace('-', '/')} {o['xo'] / 1e4:,.1f}만주({o['xo'] / o['off'] * 100:.1f}%)"))
    add('하루치(틱)', '공식 거래량이 더 큰 몫은 KRX 쪽뿐', '넥스트레이드는 공식 = 1분봉 합, KRX 는 공식 ≥ 1분봉 합 — 실시간 기록이 빠진 것이 아님', sum(1 for o in cmp_ if o['xo'] is not None and o['xn'] is not None), bad, tol='±0.1%',
        note=('체결·분봉에 없이 공식 값에만 있는 KRX 거래가 1%를 넘은 날: ' + ' · '.join(x[1] for x in big[::-1][:4]) + ' — 장중·장 마감 뒤 대량매매로 보이나 확인 불가') if big else '')
    gp_ = lambda o: ', '.join(f"{a // 60:02d}:{a % 60:02d}~{b // 60:02d}:{b % 60:02d}({won(q)}주)" for a, b, q in o['gaps'][:3])
    bad = [f"{o['d']} 분봉 {won(o['vol'] + (o['fill'] or 0))} · 누적 {won(o['cum'])} — 빠진 구간 {gp_(o)}" for o in full if o['cum'] and (not 0.99 * o['cum'] <= o['vol'] + (o['fill'] or 0) <= 1.005 * o['cum'] or (o['fill'] and o['miss'] and abs(o['fill'] / o['miss'] - 1) > 0.02))]
    fd_ = [o for o in full if o['fill']]
    add('하루치(틱)', '분봉 거래량 합 = 누적 거래량', '실시간 기록이 빈 구간은 한국투자 통합 1분봉으로 채워 더함', sum(1 for o in full if o['cum']), bad, tol='99~100.5%',
        note='채운 구간: ' + ' · '.join(f"{o['d'][5:].replace('-', '/')} {gp_(o)} → {o['fill'] / o['miss'] * 100:.1f}% 채움" for o in fd_[::-1][:3]) + '. 그 구간은 매수·매도 구분과 세력이 없음' if fd_ else '')
    bad = [f"{o['d']} 받은 체결 {(o['cov'] or 0) * 100:.1f}%" for o in full if o['cov'] is not None and o['cov'] < 0.95]
    add('하루치(틱)', '매수·매도 구분이 되는 체결 95% 이상', '받은 체결 ÷ 누적 — 매물대·세력·체결강도는 이 몫만 센 값', sum(1 for o in full if o['cov'] is not None), bad, known=GAP21)
    # 장중 투자자 기록(2026-12-24 12:00 부터) — 2026-12-24 16:22 점검에서 마감 확정이 빠지던 것을 찾은 뒤 매일 보게 함
    IQ = {r['date']: r for r in load(sd, 'invq')}                                                        # 하루 확정 수량(일별 수집) — 화면은 하루치 기록에 확정이 없으면 이 값으로 끝 구간을 잇는다
    for o in out:
        r = IQ.get(o['d'])
        if r and f(r.get('q_frgn')) is not None: o['inv']['fin'] = True; FIN.setdefault(o['d'], {}).setdefault('fin', {k: f(r.get('q_' + k)) for k in ('frgn', 'orgn', 'prsn')})
    for d, r in IQ.items():
        if d not in FIN and f(r.get('q_frgn')) is not None: FIN[d] = {'fin': {k: f(r.get('q_' + k)) for k in ('frgn', 'orgn', 'prsn')}}
    ivd = [o for o in full if o['d'] >= IV0]; first = (lambda d: d == IV0, '기록을 그날 12:00 에 시작'); nt = '' if ivd else f'기록 첫날({IV0})이 끝난 뒤부터 맞춰 봄'
    add('장중 투자자', '외국인·기관 가집계 다섯 번 모두 받음', '09:30 · 10:00 · 11:20 · 13:20 · 14:30', len(ivd), [f"{o['d']} {o['inv']['es']}번" for o in ivd if o['inv']['es'] < 5], note=nt)
    add('장중 투자자', '프로그램 누적값이 분마다 있음', '한국투자 종목 프로그램 시간대 표', len(ivd), [f"{o['d']} {o['inv']['pg']}분" for o in ivd if o['inv']['pg'] < 350], tol='350분 이상', note=nt, known=first)
    add('장중 투자자', '마감 확정 외국인·기관이 있음', '시간대별 추정을 그날 확정에 맞추는 데 필요', len(ivd), [f"{o['d']} 없음" for o in ivd if not (o['inv']['fn'] or o['inv']['fin'])], note=nt)
    R = {r['date']: r for r in load(sd, 'inv12')}; bad = []; n = 0; org = ('scrt', 'ivtr', 'pe', 'bank', 'insu', 'mrbn', 'fund')
    for d, z in sorted(FIN.items()):
        r = R.get(d); val, vol = (f(r.get('val')), f(r.get('vol'))) if r else (None, None)
        if not val or not vol: continue
        day = {'frgn': (f(r['n_frgn_reg']) or 0) + (f(r['n_frgn_nreg']) or 0), 'orgn': sum(f(r['n_' + k]) or 0 for k in org), 'prsn': f(r['n_prsn']) or 0}
        for src, lim in (('fin', 1.0), ('fn', 3.0)):                                                     # fn 은 마감 직후 값이라 시간외(~18:00) 몫만큼 다를 수 있음
            if src not in z: continue
            n += 1; e = {k: abs((z[src].get(k) or 0) * val / vol / 1e6 - day[k]) / (val / 1e6) * 100 for k in day}; k = max(e, key=e.get)
            if e[k] > lim: bad.append(f"{d} {'확정' if src == 'fin' else '마감 직후'} {({'frgn': '외국인', 'orgn': '기관', 'prsn': '개인'})[k]} 하루 대금의 {e[k]:.1f}% 차이")
    add('장중 투자자', '마감 확정 수량 × 평균가 = 투자자별 일별 금액', '한국투자 투자자별 하루 수량 ↔ 투자자 12구분 금액(최근 30일 시험에서 차이 0.5% 안)', n, bad, '건', '하루 대금의 1%(마감 직후 값은 3%)', note='' if n else '일별 금액이 나오는 다음 날부터 맞춰 봄')
    return out


def check_m1(sd, P):
    """과거 1분봉(vp-data) — 하루 고·저가 일봉 안, 하루 거래량 합이 KRX 거래량보다 크지 않은지(최근 두 달 파일)"""
    n = 0; bad = []; ratios = []
    for p in sorted(glob.glob(os.path.join(sd, 'm1', '????-??.json.gz')))[-3:]:
        try: days = json.load(gzip.open(p, 'rt', encoding='utf-8'))['days']
        except Exception: continue
        for d, rows in days.items():
            r = P.get(d)
            if not r or not rows: continue
            n += 1; h, l, v = max(x[2] for x in rows), min(x[3] for x in rows), sum(x[5] or 0 for x in rows); H, L, V = f(r['h']), f(r['l']), f(r['v'])
            if V: ratios.append(v / V)
            if h > H or l < L or (V and v > V * 1.0005): bad.append(f'{d} 분봉 {won(l)}~{won(h)} · 일봉 {won(L)}~{won(H)} · 거래량 {v / V * 100:.0f}%')
    ratios.sort()
    add('과거 1분봉', '하루 고·저·거래량이 일봉 안', '09:00~15:19 정규장 1분봉(최근 세 달) ↔ KRX 일봉', n, bad, note=f'분봉 합 ÷ KRX 하루 거래량 가운데값 {ratios[len(ratios) // 2] * 100:.0f}%(나머지는 마감 동시호가)' if ratios else '')


def check_fut(sd, P):
    R = load(sd, 'stkfut'); bad = []; n = 0; bad2 = []; n2 = 0; by = defaultdict(list)
    for r in R:
        v, c, val = f(r.get('v')), f(r.get('c')), f(r.get('val'))
        if v and c and val:
            n += 1; k = val / (v * c * 10)
            if not 0.85 <= k <= 1.15: bad.append(f"{r['date']} {r['code']} 거래대금 {val / 1e8:,.0f}억 · 계약×가격 {v * c * 10 / 1e8:,.0f}억")
        if v and c: by[r['date']].append((v, r['code'], c))
    add('주식선물', '거래대금 = 계약 × 가격 × 10주', '한국투자 주식선물 전 월물 일별', n, bad, '줄', '±15%')
    for d, xs in sorted(by.items()):
        s = f((P.get(d) or {}).get('c')); v, code, c = max(xs)
        if not s or v < 10000: continue                               # 근월물이 있는 날만(2026-07-27~)
        n2 += 1
        if abs(c / s - 1) > 0.04: bad2.append(f'{d} {code} {won(c)} · 현물 {won(s)}({(c / s - 1) * 100:+.1f}%)')
    add('주식선물', '근월물 종가가 현물과 4% 안', '선물 종가(15:45) ↔ KRX 종가(15:30)', n2, bad2, known=(lambda d: d == '2026-07-31', '현물 +26.8% 날 선물은 +20% 언저리에서 멈춤'))


def check_more(sd, use_net):
    D = load(sd, 'dart'); k = [r.get('rcept_no') for r in D]
    add('공시', '접수번호 겹침 없음', 'OpenDART 공시 목록', len(k), [f'{x} 겹침' for x in sorted({y for y in k if k.count(y) > 1})] if len(k) != len(set(k)) else [], '건')
    F = {r['date']: r for r in load(sd, 'fin_q') if r.get('fs') == 'CFS'}
    if not use_net or not F: return
    try:
        fi = net(f'https://m.stock.naver.com/api/stock/{CODE}/finance/quarter')['financeInfo']; ts = fi['trTitleList']; rows = {r['title']: r['columns'] for r in fi['rowList']}
        cum = lambda y, q, key: f((F.get(f'{y}-Q{q}') or {}).get(key))
        bad = []; n = 0
        for t in ts:
            if t.get('isConsensus') == 'Y': continue
            y, m = t['title'].split('.')[:2]; q = int(m) // 3
            for nm, key in (('매출액', 'sales'), ('영업이익', 'op'), ('당기순이익', 'ni')):
                nv = f((rows.get(nm, {}).get(t['key']) or {}).get('value')); v = cum(y, q, key)
                if q == 4:
                    a, b = cum(y, 4, key), cum(y, 3, key + '_cum'); v = a - b if a is not None and b is not None else None
                if nv is None or v is None: continue
                n += 1
                if abs(v / 1e8 - nv) > max(1.5, abs(nv) * 0.001): bad.append(f"{t['title']} {nm} 우리 {v / 1e8:,.0f}억 · 네이버 {nv:,.0f}억")
        add('실적', '분기 매출·영업이익·순이익 = 네이버 증권', 'OpenDART 연결 재무 ↔ 바깥 대조', n, bad, '칸')
    except Exception as e: add('실적', '분기 매출·영업이익·순이익 = 네이버 증권', '바깥 대조', 0, [], '칸', note='네이버 응답 없음 ' + type(e).__name__)


def check_investors(sd, P):
    """투자자 12구분(칸: n_* 순매수, g_* 매수+매도 — 백만원) — KRX 기준 값"""
    R = load(sd, 'inv12')
    if not R: add('투자자별', '순매수 합계 0', '한국투자 투자자 12구분', 0, [], note='자료 없음'); return
    N = [c for c in R[0] if c.startswith('n_')]; G = [c for c in R[0] if c.startswith('g_')]
    R = [r for r in R if any(f(r[c]) for c in N)]                      # 2005-10 앞은 투자자 칸이 모두 0(자료 없음)
    b0, b1, b2 = [], [], []; n1 = n2 = 0
    for r in R:
        t = sum(f(r[c]) or 0 for c in N)
        if abs(t) > 6: b0.append(f"{r['date']} 합 {t:,.0f}백만원")
        val = f(r.get('val'))
        if val:
            n1 += 1; k = sum(f(r[c]) or 0 for c in G) / 2 / (val / 1e6)
            if abs(k - 1) > 0.002: b1.append(f"{r['date']} {k * 100:.2f}%")
        q_ = P.get(r['date']) or {}; c, p = f(r.get('c')), f(q_.get('c_tmp')) or f(q_.get('c'))
        if c and p:
            n2 += 1
            if c != p and abs(c / p - 50) > 0.01: b2.append(f"{r['date']} {won(c)} · 일봉 {won(p)}")
    old = lambda d: d < '2009-01-01'
    add('투자자별', '모든 투자자의 순매수 합계 0', f"한국투자 투자자 12구분 확정치({R[0]['date']}~)", len(R), b0, tol='±6백만원(반올림)', known=(old, '2005~2008년 출처 값이 조금 어긋남'))
    add('투자자별', '(매수 + 매도) ÷ 2 = 하루 거래대금', '투자자별 금액 ↔ KRX 거래대금', n1, b1, tol='±0.2%', known=(lambda d: old(d) or d == '2022-08-08', '출처 값이 1.4%(2022-08-08)~27%(2005~2008년 몇 날) 모자람'))
    add('투자자별', '투자자별 자료의 종가 = 일봉 종가', '다른 조회로 받은 같은 날 값', n2, b2)


def check_flow(sd):
    """시장별(KRX·넥스트레이드·통합) 하루 값과 시간대별 투자자 추정(samsung/flow.py)에 쓰는 코스피 투자자 분 기록(2026-12-29)"""
    MK = {r['date']: r for r in load(sd, 'mkt')}; IQ = {r['date']: r for r in load(sd, 'invq')}; PG = {r['date']: r for r in load(sd, 'prog')}; bad = []; n = 0
    for d, m in MK.items():
        for nm, a, b, c in [(nm, f((IQ.get(d) or {}).get('q_' + q)), f(m.get(k + '_nx')), f(m.get(k + '_un'))) for nm, q, k in (('외국인', 'frgn', 'f'), ('기관', 'orgn', 'o'), ('개인', 'prsn', 'p'))] + [('프로그램', f((PG.get(d) or {}).get('p_net')), f(m.get('pg_nx')), f(m.get('pg_un')))]:
            if None in (a, b, c): continue
            n += 1
            if abs(a + b - c) > 1: bad.append(f'{d} {nm} KRX {won(a)} + 넥스트레이드 {won(b)} ≠ 통합 {won(c)}')
    add('시장별', 'KRX + 넥스트레이드 = 통합(외국인·기관·개인·프로그램)', '따로 부른 세 값(2025-03-04~)', n, sorted(bad), '건')
    bad = []; n = 0
    for p in sorted(glob.glob(os.path.join(sd, 'd', '*.json.gz')))[-40:]:
        d = os.path.basename(p)[:10]; u = f((MK.get(d) or {}).get('pg_un'))
        if u is None: continue
        pg = [x for x in (json.load(gzip.open(p, 'rt', encoding='utf-8')).get('inv') or {}).get('pg') or [] if x[1] is not None]
        if not pg or pg[-1][0] < '19:50': continue
        n += 1
        if abs(pg[-1][1] - u) > max(5000, abs(u) * 0.01): bad.append(f'{d} 장중 마지막 {won(pg[-1][1])} · 하루 {won(u)}')
    add('시장별', '프로그램 장중 누적의 마지막 값 = 통합 하루 값', '분마다 받은 누적 ↔ 일별 조회', n, bad, tol='1%(5천주)', note='' if n else '저녁까지 기록한 날이 아직 없음')
    K = {r['date']: r for r in load(sd, 'kospi_inv')}; bad = []; n = 0; miss = []
    from samsung.flow import INS, load_mk
    for d in sorted(K)[-40:]:
        if d < '2026-12-03': continue
        j = load_mk(sd, d)
        if not j: miss.append(d); continue
        z = dict(zip(j['cols'], j['rows'][-1])); n += 1; e = {'외국인': (z['frg'] or 0) - (f(K[d]['frg']) or 0), '기관': sum(z[q] or 0 for q in INS) - (f(K[d]['ins']) or 0), '개인': (z['ind'] or 0) - (f(K[d]['ind']) or 0)}; k = max(e, key=lambda q: abs(e[q]))
        if abs(e[k]) > 2000: bad.append(f'{d} {k} {e[k]:+,.0f}억원 차이')
    add('시장별', '코스피 투자자 분 기록의 마지막 값 = 하루 확정', '시간대별 외국인·기관·개인 추정의 바탕(돈의 흐름 판 ↔ 코스피 투자자별 일별)', n, bad, tol='±2,000억원', note=f'기록이 없는 날 {len(miss)}일({", ".join(miss[-3:])})' if miss else '')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--sd', required=True); ap.add_argument('--docs', default=None); ap.add_argument('--no-net', action='store_true')
    A = ap.parse_args(); use_net = not A.no_net
    log('자료 대조 시작'); P, days = check_price(A.sd, use_net)
    for fn in (lambda: check_investors(A.sd, P), lambda: check_misc(A.sd, P, days), lambda: check_fut(A.sd, P), lambda: check_m1(A.sd, P), lambda: check_flow(A.sd), lambda: check_more(A.sd, use_net)):
        try: fn()
        except Exception as e:
            import traceback; traceback.print_exc(); C.append({'grp': '검사', 'name': '검사 도중 오류', 'how': '', 'n': 0, 'bad': 0, 'ok': None, 'ex': [], 'note': type(e).__name__, 'unit': '', 'tol': ''})
    try: dd = check_days(A.sd, P)
    except Exception as e:
        import traceback; traceback.print_exc(); dd = []; C.append({'grp': '하루치(틱)', 'name': '검사 도중 오류', 'how': '', 'n': 0, 'bad': 0, 'ok': None, 'ex': [], 'note': type(e).__name__, 'unit': '', 'tol': ''})
    out = {'built': now().strftime('%Y-%m-%d %H:%M:%S'), 'ok': sum(1 for c in C if c['ok']), 'warn': sum(1 for c in C if c['ok'] is False), 'na': sum(1 for c in C if c['ok'] is None), 'checks': C, 'days': dd}
    if A.docs:
        os.makedirs(A.docs, exist_ok=True)
        with open(os.path.join(A.docs, 'verify.json'), 'w', encoding='utf-8') as fh: json.dump(out, fh, ensure_ascii=False, separators=(',', ':'))
    log(f"끝 — 맞음 {out['ok']} · 다름 {out['warn']} · 확인 불가 {out['na']} · 하루치 {len(dd)}일")
    return 0


if __name__ == '__main__': sys.exit(main())

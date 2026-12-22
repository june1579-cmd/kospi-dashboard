#!/usr/bin/env python3
"""돈의 흐름 — 실시간 수집·중계(2026-12-03 사용자 요청 "돈의 흐름을 실시간으로 8시 장 마감까지 표시").

평일 08:00 ~ 20:00(넥스트레이드 애프터마켓 마감) 동안 한국투자 조회(주문 없음, 실시간 연결 없이 조회만)로 받아 실시간 중계(rtrelay/, 채널 money)로 보낸다.
  · 2초마다: 코스피·코스닥 지수 현재가(거래소 값은 약 10초에 한 번 바뀐다)
  · 3초마다: 코스피200 선물 투자자별(시장별 투자자매매동향(시세) FHPTJ04030000)
  · 5초마다: 코스피·코스닥 투자자별(같은 조회) — 거래소가 내보내는 주기가 이보다 느려, 값이 바뀐 간격을 재서 tick.inv_every 로 함께 보낸다
  · 10초마다: 프로그램 매매 종합(시간) 코스피·코스닥 × KRX(J)·넥스트레이드(NX)
  · 60초마다(프리마켓 08:00~09:00 · 15:30 이후): 넥스트레이드 대형주 30종목 묶음 등락(reach/basket.json — 지수 대용)
  · 20:02 이후: 넥스트레이드가 공표하는 그날 투자자별(개인·기관·외국인 하루 합계)을 2분마다 확인해 나오면 바로 보냄

보내는 글(채널 money, 종류별로 마지막 글을 중계가 기억한다)
  tick   : 지금 값(값이 바뀌었을 때 — 지수가 1초마다 바뀌므로 장중에는 거의 1초마다, 안 바뀌면 30초마다)        series : 그날 1분 단위 누적(60초마다)        nxt : 넥스트레이드 투자자별 공표값(나왔을 때)
단위: 순매수 금액은 억원(한국투자 원자료는 백만원), 선물은 계약 수와 억원. 받지 못한 값은 비워 둔다(추정으로 채우지 않음).

과거와 견주기(관찰 등급)
  · '하루 합계 기준 자리': 지금까지의 순매수(시가총액 대비)가 직전 750거래일의 하루 합계 가운데 몇 번째인지(money/data/inv_*.csv — 과거만 봄).
    장중 값은 아직 하루가 끝나지 않은 값이라 하루 합계와 견주면 낮게 나오는 쪽으로 치우친다 — 그대로 밝힌다.
  · '같은 시각 기준 자리': 이 수집기가 쌓는 분 기록(intraday-flow 가지 flow/YYYY-MM/날짜_money.csv)이 20일 넘게 쌓이면 같은 시각의 과거 값과 견준다. 그 전에는 쌓인 날 수만 적는다.

  python money/rt.py --until 12:00 [--log _flow] [--out _rtout]      (--log 는 과거 분 기록을 읽는 곳, --out 은 오늘 기록을 쓰는 곳)
  python money/rt.py --merge _rtout/날짜_money.csv _flow/flow/YYYY-MM/날짜_money.csv
  python money/rt.py --once                한 번 조회해 값만 찍음(시험)
키는 환경변수로만 읽고 찍지 않는다.
"""
import argparse, csv, glob, json, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
Q = '/uapi/domestic-stock/v1/quotations/'
MK = {'kospi': ('KSP', '0001', '0001', 'K'), 'kosdaq': ('KSQ', '1001', '1001', 'Q')}   # 투자자 시장·업종 코드, 지수 코드, 프로그램 시장 코드
GROUPS = {'외국인': ['frgn'], '개인': ['prsn'], '기관 합계': ['orgn'], '금융투자': ['scrt'], '투신·사모': ['ivtr', 'pe_fund'], '연기금': ['fund'],
          '보험·은행·기타금융': ['insu', 'bank', 'mrbn'], '기타법인': ['etc_orgt', 'etc_corp']}
MAIN = ['외국인', '개인', '기관 합계']
LOGCOLS = ['ts', 'kospi', 'kosdaq'] + [f'{m}_{g}' for m in MK for g in GROUPS] + ['fut_f_ct', 'fut_p_ct', 'fut_i_ct', 'fut_f_eok'] + \
          [f'prog_{m}_{v}' for m in MK for v in ('krx', 'nxt')] + ['nx_basket'] + \
          ['oi_1', 'oi_2', 'oi_3']   # 2026-12-10: 코스피200 선물 분기 월물 미결제(그날 기준 만기가 가까운 순 1·2·3번째 — reach.bars.quarter_months(그날, 3))
FQ = '/uapi/domestic-futureoption/v1/quotations/inquire-price'


def num(v):
    try: return float(str(v).replace(',', ''))
    except Exception: return None


def first(r):
    o = r.get('output') or r.get('output1') or {}
    return (o[0] if o else {}) if isinstance(o, list) else o


def inv_now(k, a, b):
    """시장별 투자자매매동향(시세) → {묶음: 순매수 억원}. 모든 칸이 0 이면(장 시작 전) None"""
    o = first(k.get(Q + 'inquire-investor-time-by-market', 'FHPTJ04030000', {'FID_INPUT_ISCD': a, 'FID_INPUT_ISCD_2': b}, tries=2))
    if not o: return None
    out = {}
    for g, keys in GROUPS.items():
        vs = [num(o.get(f'{x}_ntby_tr_pbmn')) for x in keys]
        if any(v is None for v in vs): return None
        out[g] = round(sum(vs) / 100, 1)
    gross = sum(abs(num(o.get(f'{x}_{s}_tr_pbmn')) or 0) for x in ('frgn', 'prsn', 'orgn') for s in ('seln', 'shnu'))
    return out if gross > 0 else None


def fut_inv(k):
    o = first(k.get(Q + 'inquire-investor-time-by-market', 'FHPTJ04030000', {'FID_INPUT_ISCD': 'K2I', 'FID_INPUT_ISCD_2': 'F001'}, tries=2))
    if not o: return None
    ct = {'외국인': num(o.get('frgn_ntby_qty')), '개인': num(o.get('prsn_ntby_qty')), '기관 합계': num(o.get('orgn_ntby_qty'))}
    ek = {'외국인': num(o.get('frgn_ntby_tr_pbmn')), '개인': num(o.get('prsn_ntby_tr_pbmn')), '기관 합계': num(o.get('orgn_ntby_tr_pbmn'))}
    if any(v is None for v in ct.values()) or not sum(abs(num(o.get(f'{x}_{s}_vol')) or 0) for x in ('frgn', 'prsn', 'orgn') for s in ('seln', 'shnu')): return None
    # 투자자별 매수·매도 수량과 금액(2026-12-16 사용자 요청 "선물 롤오버 물량 투자자별 분리, 평균가 표시") — 평균가 = 금액(백만원) × 4 ÷ 계약 수(코스피200 선물 1포인트 = 25만원).
    #   전 월물 합계(월물별·스프레드만의 투자자 자료는 한국투자·KRX 어디에도 없음 — 2026-12-10·12-16 확인). bq·sq 계약, ba·sa 억원, buy·sell 평균 체결가(포인트).
    gross = {}
    for g, x in (('외국인', 'frgn'), ('개인', 'prsn'), ('기관 합계', 'orgn')):
        bq, sq, ba, sa = (num(o.get(f'{x}_{c}')) for c in ('shnu_vol', 'seln_vol', 'shnu_tr_pbmn', 'seln_tr_pbmn'))
        if None in (bq, sq, ba, sa): gross = None; break
        gross[g] = {'bq': int(bq), 'sq': int(sq), 'ba': round(ba / 100, 1), 'sa': round(sa / 100, 1), 'buy': round(ba * 4 / bq, 2) if bq else None, 'sell': round(sa * 4 / sq, 2) if sq else None}
    return {'ct': {g: int(v) for g, v in ct.items()}, 'eok': {g: (None if v is None else round(v / 100, 1)) for g, v in ek.items()}, 'gross': gross}


def oi_now(k, code):
    """선물 월물 하나의 지금 미결제(2026-12-10 '쌓이는 월물' 칸) — 선물옵션 시세 FHMIF10000000. 미결제·전일 대비 증감·누적 거래량·현재가"""
    r = k.get(FQ, 'FHMIF10000000', {'FID_COND_MRKT_DIV_CODE': 'F', 'FID_INPUT_ISCD': code}, tries=2)
    o = r.get('output1') or r.get('output') or {}
    if isinstance(o, list): o = o[0] if o else {}
    if r.get('rt_cd') != '0' or not o: return None
    oi = num(o.get('hts_otst_stpl_qty'))
    if oi is None: return None
    vol, amt = num(o.get('acml_vol')), num(o.get('acml_tr_pbmn'))       # 누적 거래대금은 천원 단위(2026-12-16 확인: 3월물 15,730,076,050 ÷ 83,832계약 ÷ 25만원 × 1000 = 750.55, 그날 저가~고가 안)
    return {'oi': int(oi), 'chg': (lambda v: None if v is None else int(v))(num(o.get('otst_stpl_qty_icdc'))),
            'vol': None if vol is None else int(vol), 'px': num(o.get('futs_prpr')),
            'avg': round(amt * 1000 / vol / 250000, 2) if (vol and amt) else None}   # 그날 평균 체결가(2026-12-16 사용자 요청 — 선물 칸마다 평균가)


def idx_now(k, code):
    o = first(k.get(Q + 'inquire-index-price', 'FHPUP02100000', {'FID_COND_MRKT_DIV_CODE': 'U', 'FID_INPUT_ISCD': code}, tries=2))
    p = num(o.get('bstp_nmix_prpr')); r = num(o.get('bstp_nmix_prdy_ctrt')); v = num(o.get('acml_tr_pbmn'))
    if not p: return None
    return {'p': p, 'r': r, 'val_jo': (None if v is None else round(v / 1e6, 2))}


def prog_now(k, mk, div):
    """프로그램 매매 종합(시간) 가장 최근 줄 → {시각, 차익·비차익·전체 순매수 억원}"""
    o = first(k.get(Q + 'comp-program-trade-today', 'FHPPG04600101', {'FID_COND_MRKT_DIV_CODE': div, 'FID_MRKT_CLS_CODE': mk, 'FID_SCTN_CLS_CODE': '', 'FID_INPUT_ISCD': '',
                                                                      'FID_COND_MRKT_DIV_CODE1': '', 'FID_INPUT_HOUR_1': ''}, tries=2))
    a, n, w = num(o.get('arbt_smtn_ntby_tr_pbmn')), num(o.get('nabt_smtn_ntby_tr_pbmn')), num(o.get('whol_smtn_ntby_tr_pbmn'))
    if w is None or not o.get('bsop_hour'): return None
    gross = (num(o.get('nabt_smtn_seln_tr_pbmn')) or 0) + (num(o.get('nabt_smtn_shnu_tr_pbmn')) or 0) + (num(o.get('arbt_smtn_seln_tr_pbmn')) or 0) + (num(o.get('arbt_smtn_shnu_tr_pbmn')) or 0)
    if not gross: return None
    h = o['bsop_hour']
    return {'at': f'{h[:2]}:{h[2:4]}', 'arb': round((a or 0) / 100, 1), 'non': round((n or 0) / 100, 1), 'all': round(w / 100, 1)}


def basket_now(k, B):
    """넥스트레이드 대형주 묶음 등락(%) = Σ 가중치 × (지금 값 ÷ 기준가 − 1). 가중치의 80% 넘게 받았을 때만"""
    from reach.kis import stock_now
    s = w = 0.0; n = 0
    for b in B:
        x = stock_now(k, b['code'], 'NX')
        if x.get('ok') and x.get('base'): s += b['w'] * (x['cur'] / x['base'] - 1); w += b['w']; n += 1
    return {'r': round(100 * s / w, 3), 'n': n} if w >= 0.8 else None


def sess_of(n):
    hm = n.hour * 60 + n.minute
    if hm < 8 * 60: return 'wait'
    if hm < 8 * 60 + 50: return 'pre'
    if hm < 9 * 60: return 'open'
    if hm < 15 * 60 + 30: return 'reg'
    if hm < 15 * 60 + 40: return 'close'
    if hm < 18 * 60: return 'after'       # KRX 시간외 + 넥스트레이드 애프터마켓
    if hm < 20 * 60: return 'nxt'         # 넥스트레이드 애프터마켓만
    return 'done'


def read_csv(p):
    try:
        with open(p, encoding='utf-8-sig') as f: return list(csv.DictReader(f))
    except Exception: return []


class DayDist:
    """직전 750거래일 하루 합계 순매수 ÷ 시가총액(%)의 분포 — 지금 값이 그 가운데 몇 번째인지(과거만 봄)"""
    def __init__(self):
        self.d = {}; self.cap = {}
        mc = read_csv(os.path.join(ROOT, 'money', 'data', 'mcap.csv'))
        raw = {'외국인': ['외국인', '기타외국인'], '개인': ['개인'], '기관 합계': ['금융투자', '보험', '투신', '사모', '은행', '기타금융', '연기금'], '금융투자': ['금융투자'], '투신·사모': ['투신', '사모'],
               '연기금': ['연기금'], '보험·은행·기타금융': ['보험', '은행', '기타금융'], '기타법인': ['기타법인']}
        for m in MK:
            caps = {r['date']: num(r.get(f'{m}_mcap_jo')) for r in mc}
            last = [c for _, c in sorted(caps.items()) if c]
            self.cap[m] = last[-1] if last else None
            rows = read_csv(os.path.join(ROOT, 'money', 'data', f'inv_{m}.csv'))[-750:]
            for g, cols in raw.items():
                xs = []
                for r in rows:
                    c = caps.get(r['date']); vs = [num(r.get(x)) for x in cols]
                    if c and all(v is not None for v in vs): xs.append(sum(vs) / 1e4 / c * 100)
                self.d[(m, g)] = sorted(xs)
        self.asof = mc[-1]['date'] if mc else None

    def rank(self, m, g, eok):
        xs = self.d.get((m, g)) or []; c = self.cap.get(m)
        if len(xs) < 250 or not c or eok is None: return None
        x = eok / 1e4 / c * 100
        import bisect
        return round(100 * bisect.bisect_left(xs, x) / len(xs))


class TimeHist:
    """쌓인 분 기록으로 '같은 시각의 과거 값'과 견준다. 20일이 안 되면 날 수만 돌려준다(관찰 등급)"""
    def __init__(self, logdir, today):
        self.days = {}
        if not logdir: return
        for p in sorted(glob.glob(os.path.join(logdir, 'flow', '*', '*_money.csv'))):
            d = os.path.basename(p)[:10]
            if d >= today: continue
            rows = read_csv(p)
            if len(rows) > 200: self.days[d] = {r['ts'][:5]: r for r in rows}

    def rank(self, hm, col, v):
        xs = sorted(x for x in (num(d.get(hm, {}).get(col)) for d in self.days.values()) if x is not None)
        if len(xs) < 20 or v is None: return None
        import bisect
        return round(100 * bisect.bisect_left(xs, v) / len(xs))


def nxt_investor(day):
    """넥스트레이드 공표 투자자별(그날 하루 합계, 개인·기관·외국인) — 그날 줄이 아직 없으면 None"""
    import after_market as am
    s = am.nxt_session(); d8 = day.replace('-', '')
    js = am.nxt_post(s, '/itpc/itpcList.do', {'pageIndex': 1, 'pageUnit': 5, 'sortKey': 'AGG_DD', 'sortType': 'desc', 'scSecuGroup': 'STOCK', 'scBeginDe': d8, 'scEndDe': d8}, tries=1)
    for r in (js or {}).get('investorInfoList') or []:
        if str(r.get('trdDe', '')).replace('-', '') == d8:
            f = lambda a, b: round((float(r[b]) - float(r[a])) / 1e8, 1)
            return {'date': day, '개인': f('indValAsk', 'indValBid'), '기관 합계': f('instValAsk', 'instValBid'), '외국인': f('frgnValAsk', 'frgnValBid')}
    return None


def merge(src, dst):
    """오늘 분 기록 src 를 dst(가지에 이미 있는 같은 날 파일)와 합친다 — 같은 시각은 src 값, 없는 시각은 dst 값을 남긴다"""
    A = {r['ts']: r for r in read_csv(dst)}; A.update({r['ts']: r for r in read_csv(src)})
    if not A: print('합칠 줄 없음'); return
    os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
    with open(dst, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=LOGCOLS, extrasaction='ignore'); w.writeheader()
        for t in sorted(A): w.writerow(A[t])
    print('분 기록', len(A), '줄 →', dst)


class DeadWatch:
    """2026-12-22 사용자 물음 '돈의 흐름 실시간이 멈춘 이유는?' — 12/22 07:57 토막(50919912726)의 러너가 한국투자에 붙지 못해 조회 1,691번 가운데 1,690번이 오류,
    4시간 내내 빈 값만 보내고 '성공'으로 끝남(시작 때 연결 확인은 그 뒤에 들어갔고, 도는 도중 끊기는 것은 그 확인으로도 못 막음).
    5분 칸마다 조회·오류 수를 보고, 조회 10번 이상인 칸의 오류가 90% 이상인 일이 두 칸(약 10분) 이어지면 True — 수집을 끝내고(끝 코드 3) 워크플로가 새 러너로 넘긴다.
    조회 간격·호출 수는 그대로(세기만 함)."""
    WIN, MIN_CALLS, RATE, NEED = 300, 10, 0.9, 2

    def __init__(self, calls, errors, t): self.c, self.e, self.t, self.bad = calls, errors, t, 0

    def step(self, calls, errors, t):
        if t - self.t < self.WIN: return False
        dc, de = calls - self.c, errors - self.e; self.c, self.e, self.t = calls, errors, t
        if dc >= self.MIN_CALLS: self.bad = self.bad + 1 if de >= dc * self.RATE else 0
        return self.bad >= self.NEED


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--until', default='20:12');     ap.add_argument('--log', default=''); ap.add_argument('--out', default=''); ap.add_argument('--once', action='store_true')
    ap.add_argument('--merge', nargs=2, metavar=('SRC', 'DST')); a = ap.parse_args()
    if a.merge: return merge(*a.merge)
    from reach.kis import KIS
    n0 = now(); today = n0.strftime('%Y-%m-%d')
    try: hol = set(json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays') or [])
    except Exception: hol = set()
    hol = {(h if isinstance(h, str) else h.get('date', '')) for h in hol}
    if not a.once and (n0.weekday() >= 5 or today in hol): print('거래일이 아님 — 끝', today); return
    k = KIS(gap=0.2)                            # 지수 1초 조회가 밀리지 않게(이 수집기 평균 초당 3건 안팎 — 한도는 머리말)
    if not k.ok(): print('한국투자 키 없음 — 끝'); return
    try:
        from reach.bars import quarter_months
        CS = [(c, f'{e:%Y%m}', f'{e}') for c, e in quarter_months(n0.date(), 3)]   # 그날 만기가 가까운 분기 월물 3개(만기일엔 만기 월물 포함)
    except Exception as e:
        CS = []; print('월물 표 읽기 실패 — 미결제 조회 없이:', type(e).__name__, flush=True)
    B = json.load(open(os.path.join(ROOT, 'reach', 'basket.json'), encoding='utf-8'))['stocks']
    dist = DayDist(); th = TimeHist(a.log, today)
    end = n0.replace(hour=int(a.until[:2]), minute=int(a.until[3:]), second=0, microsecond=0)
    relay = os.environ.get('RT_RELAY_URL'); rkey = os.environ.get('RT_RELAY_KEY')

    # 그날 1분 기록 — 앞 작업이 보낸 것을 중계에서 이어받는다(오전 → 오후 → 저녁 작업이 한 줄로 이어지게)
    S = {'t': [], 'rows': []}
    if relay:
        try:
            j = json.loads(urllib.request.urlopen(urllib.request.Request(relay + '/last?ch=money', headers={'User-Agent': 'money-rt'}), timeout=15).read().decode())
            s0 = j.get('series') or {}; FD0 = (j.get('tick') or {}).get('fut_day') or None
            if not (FD0 and FD0.get('date') == today): FD0 = None
            if s0.get('date') == today and s0.get('t') and s0.get('cols') == LOGCOLS[1:]:
                S = {'t': list(s0['t']), 'rows': [list(r) for r in s0['rows']]}; print('앞 작업의 분 기록', len(S['t']), '줄 이어받음', flush=True)
        except Exception as e: print('앞 기록 읽기 실패(새로 시작):', type(e).__name__, flush=True)
    if a.log:                                   # 중계에 없거나 더 짧으면 가지(intraday-flow)에 저장된 오늘 파일에서 — 앞 작업이 끝나며 저장한 것
        rows = read_csv(os.path.join(a.log, 'flow', n0.strftime('%Y-%m'), today + '_money.csv'))
        if len(rows) > len(S['t']):
            def cv(x):
                v = num(x); return None if v is None else (int(v) if v == int(v) and '.' not in str(x) else v)
            S = {'t': [r['ts'][:5] for r in rows], 'rows': [[cv(r.get(c)) for c in LOGCOLS[1:]] for r in rows]}; print('가지에 저장된 분 기록', len(rows), '줄 이어받음', flush=True)
    logf = None
    if a.out:                                   # 오늘 분 기록 파일(이어받은 줄 포함) — 작업이 끝나면 워크플로가 intraday-flow 가지의 같은 날 파일과 합친다(--merge)
        os.makedirs(a.out, exist_ok=True); logf = open(os.path.join(a.out, today + '_money.csv'), 'w', buffering=1, newline='', encoding='utf-8')
        logf.write(','.join(LOGCOLS) + '\n')
        for t, r in zip(S['t'], S['rows']): logf.write(','.join([t + ':00'] + ['' if v is None else str(v) for v in r]) + '\n')

    ws = None; sent = 0
    def send(m):
        nonlocal ws, sent
        if not (relay and rkey): return
        try:
            if ws is None:
                from websockets.sync.client import connect
                ws = connect(relay.replace('https://', 'wss://') + '/pub?ch=money', additional_headers={'Authorization': 'Bearer ' + rkey}, open_timeout=10, max_size=None)
            ws.send(json.dumps(m, ensure_ascii=False, separators=(',', ':'))); sent += 1
            if sent in (1, 20) or sent % 500 == 0: print('중계로 보냄', sent, '번째', now().strftime('%H:%M:%S'), m.get('type'), flush=True)
        except Exception as e:
            print('중계 전송 실패', now().strftime('%H:%M:%S'), type(e).__name__, str(e)[:80], flush=True)
            try: ws and ws.close()
            except Exception: pass
            ws = None

    # 조회 간격(2026-12-03 "최대한 빠르게" → 진행): 지수 2초 · 선물 투자자별 3초 · 주식 투자자별 5초(거래소가 내보내는 주기를 재서 함께 적는다) · 프로그램 10초 · 넥스트레이드 묶음 60초.
    # 한국투자 호출 한도는 같은 키로 초당 10건까지 오류 없음(12/03 재측정) — 다른 수집기와 나눠 쓰므로 이 수집기는 평균 초당 3건, 순간 최대 7건 안쪽으로 둔다.
    import threading
    inv = {m: None for m in MK}; inv_at = {m: None for m in MK}; idx = {m: None for m in MK}; fut = None
    prog = {m: {'krx': None, 'nxt': None} for m in MK}; ST = {'nx': None, 'nxt_pub': None, 'stop': False, 'slow_fail': 0, 'oi': None, 'fut_day': locals().get('FD0')}
    GOT = {'idx': None, 'fut': None, 'fut_chg': None, 'inv': {m: None for m in MK}, 'prog': None, 'nx': None, 'nxt_try': None, 'oi': None}   # 항목별 마지막으로 받은 시각(HH:MM:SS) — 화면 '수집 현황'(2026-12-03)
    hms = lambda: now().strftime('%H:%M:%S')
    chg = {m: [] for m in MK}; chg_t = {m: None for m in MK}        # 주식 투자자별 값이 바뀐 간격(초) — 거래소 갱신 주기 재기
    ivl = {'idx': [], 'fut': []}; ivl_t = {'idx': None, 'fut': None}; loops = []   # 지수·선물 값이 바뀐 간격(초)과 한 바퀴 도는 데 걸린 시간
    k2 = KIS(gap=0.35); k2.tok = k.token()                           # 느린 조회(프로그램·묶음)는 따로 — 지수 1초 조회가 밀리지 않게

    def slow():
        t_prog = t_nx = t_pub = t_oi = 0.0
        while not ST['stop']:
            n = now(); ss = sess_of(n)
            try:
                # 선물 월물 미결제(2026-12-10 사용자 요청 "3월물로 쌓이는 물량 추가 표시, 매번 물이 바뀔때마다 교체 표시"):
                #   주간 선물 시간(08:44~15:52)에는 30초마다, 그 밖(장 전·마감 뒤)에는 10분마다 — 월물 3개, 한 번에 3건.
                hm = n.hour * 60 + n.minute; win = 8 * 60 + 44 <= hm <= 15 * 60 + 52
                if CS and ss not in ('wait', 'done') and time.time() - t_oi >= (30 if win else 600):
                    t_oi = time.time(); cs = []
                    for c, ym, ex in CS:
                        v = oi_now(k2, c)
                        cs.append(dict(v, code=c, ym=ym, exp=ex) if v else {'code': c, 'ym': ym, 'exp': ex, 'oi': None})
                    if any(x.get('oi') is not None for x in cs): ST['oi'] = {'asof': now().strftime('%H:%M:%S'), 'c': cs}; GOT['oi'] = hms()
                if ss not in ('wait', 'done') and time.time() - t_prog >= 10:
                    t_prog = time.time()
                    for m, (_, _, _, pc) in MK.items():
                        for nm, div in (('krx', 'J'), ('nxt', 'NX')):
                            v = prog_now(k2, pc, div)
                            if v is not None: prog[m][nm] = v; GOT['prog'] = hms()
                if ss in ('pre', 'open', 'close', 'after', 'nxt') and time.time() - t_nx >= 60:
                    t_nx = time.time(); v = basket_now(k2, B)
                    if v is not None: ST['nx'] = dict(v, at=now().strftime('%H:%M:%S'))
                    if v is not None: GOT['nx'] = hms()
                if ss == 'done' and ST['nxt_pub'] is None and time.time() - t_pub >= 120:
                    t_pub = time.time(); GOT['nxt_try'] = hms(); v = nxt_investor(today)
                    if v: ST['nxt_pub'] = dict(v, got=now().strftime('%H:%M:%S')); print('넥스트레이드 투자자별 공표 확인', v, flush=True)
                ST['slow_fail'] = 0
            except Exception as e:
                ST['slow_fail'] += 1
                if ST['slow_fail'] in (1, 10) or ST['slow_fail'] % 60 == 0: print('느린 조회 실패', ST['slow_fail'], '번', type(e).__name__, str(e)[:80], flush=True)
                time.sleep(5)
            time.sleep(1)
    if not a.once: threading.Thread(target=slow, daemon=True).start()

    def med(xs):
        xs = sorted(xs); return None if len(xs) < 5 else round(xs[len(xs) // 2], 1)

    inv_poll = 5.0
    t_idx = 0.0
    ne = lambda: getattr(k, 'neterr', k.errors) + getattr(k2, 'neterr', k2.errors)      # 연결 오류(응답을 못 받은 것)만 — 한도 초과 응답은 세지 않음
    dw_on = os.environ.get('KIS_DEADWATCH_OFF') != '1'                                    # 여러 번 넘겨받은 마지막 실행은 끝까지 수집(감지 끔)
    dw = DeadWatch(k.calls + k2.calls, ne(), time.time()); dead = False
    t_inv = t_fut = t_ser = t_tick = t_stat = 0.0; last_sig = None; last_min = S['t'][-1] if S['t'] else None; fails = 0; nxt_sent = False
    print('돈의 흐름 실시간 시작', today, n0.strftime('%H:%M'), '→', end.strftime('%H:%M'), '· 하루 합계 분포 기준일', dist.asof, '· 쌓인 분 기록', len(th.days), '일', flush=True)
    while True:
        n = now(); t0 = time.time(); ss = sess_of(n)
        if not a.once and n >= end: break
        if ss == 'wait' and not a.once: time.sleep(min(20, max(1, (n.replace(hour=8, minute=0, second=0) - n).total_seconds()))); continue
        try:
            if (ss != 'done' and time.time() - t_idx >= 2) or a.once:    # 지수 — 2초(거래소 값은 약 10초에 한 번 바뀜: 12/03 46번 잰 가운데 값. 1초·간격 0.12초로 돌렸더니 호출의 4%가 한도 오류라 늦춤)
                t_idx = time.time()
                for m, (_, _, ic, _) in MK.items():
                    v = idx_now(k, ic)
                    if v is not None:
                        if m == 'kospi' and idx[m] is not None and v['p'] != idx[m]['p'] and ss == 'reg':
                            if ivl_t['idx']: ivl['idx'] = (ivl['idx'] + [time.time() - ivl_t['idx']])[-300:]
                            ivl_t['idx'] = time.time()
                        idx[m] = v; GOT['idx'] = hms()
            if (ss in ('open', 'reg', 'close', 'after') or a.once):      # KRX 투자자별 — 09:00 ~ 18:00(시간외 단일가 종료)
                if time.time() - t_fut >= 3:
                    t_fut = time.time(); f = fut_inv(k)
                    if f is not None:
                        if '15:46:00' <= hms() < '17:55:00' and f.get('gross'): ST['fut_day'] = {'date': today, 'asof': hms(), 'gross': f['gross'], 'ct': f['ct']}   # 정규장 마감 뒤 그날 최종(야간 거래가 섞이기 전)
                        if (f.get('ct'), f.get('eok')) != ((fut or {}).get('ct'), (fut or {}).get('eok')):
                            GOT['fut_chg'] = hms()
                            if fut is not None and ss == 'reg':
                                if ivl_t['fut']: ivl['fut'] = (ivl['fut'] + [time.time() - ivl_t['fut']])[-300:]
                                ivl_t['fut'] = time.time()
                        fut = f; GOT['fut'] = hms()
                if time.time() - t_inv >= inv_poll:
                    t_inv = time.time()
                    for m, (c1, c2, _, _) in MK.items():
                        v = inv_now(k, c1, c2)
                        if v is not None:
                            GOT['inv'][m] = hms()
                            if v != inv[m]:
                                if chg_t[m] and ss == 'reg': chg[m] = (chg[m] + [time.time() - chg_t[m]])[-200:]      # 앞의 '바뀐 때'부터 이번 '바뀐 때'까지
                                chg_t[m] = time.time() if inv[m] is not None else None                                 # 처음 받은 값은 바뀐 때가 아니다
                                inv_at[m] = n.strftime('%H:%M:%S')
                            inv[m] = v
            if a.once:
                for m, (_, _, _, pc) in MK.items():
                    for nm, div in (('krx', 'J'), ('nxt', 'NX')): prog[m][nm] = prog_now(k, pc, div)
                cs = [dict(oi_now(k, c) or {'oi': None}, code=c, ym=ym, exp=ex) for c, ym, ex in CS]
                ST['oi'] = {'asof': now().strftime('%H:%M:%S'), 'c': cs}
            fails = 0
        except Exception as e:
            fails += 1
            if fails in (1, 10) or fails % 60 == 0: print('조회 실패', fails, '번', type(e).__name__, str(e)[:80], n.strftime('%H:%M:%S'), flush=True)
            time.sleep(5); continue
        mds = [x for x in (med(chg[m]) for m in MK) if x]
        inv_poll = 2.0 if (mds and min(mds) < 12) else 5.0              # 거래소가 12초보다 자주 내보내는 것으로 재어지면 2초 조회로 바꾼다
        nx = ST['nx']; nxt_pub = ST['nxt_pub']
        if nxt_pub and not nxt_sent: send({'type': 'nxt', 'v': 1, 'ts': int(time.time() * 1000), **nxt_pub}); nxt_sent = True

        hm = n.strftime('%H:%M')
        oic = (ST['oi'] or {}).get('c') or []
        row = [idx['kospi'] and idx['kospi']['p'], idx['kosdaq'] and idx['kosdaq']['p']] + [(inv[m] or {}).get(g) for m in MK for g in GROUPS] + \
              [fut and fut['ct']['외국인'], fut and fut['ct']['개인'], fut and fut['ct']['기관 합계'], fut and fut['eok']['외국인']] + \
              [(prog[m][v] or {}).get('all') for m in MK for v in ('krx', 'nxt')] + [nx and nx['r']] + \
              [(oic[i].get('oi') if i < len(oic) else None) for i in range(3)]
        rank_day = {m: {g: dist.rank(m, g, (inv[m] or {}).get(g)) for g in GROUPS} for m in MK if inv[m]}
        rank_time = {m: {g: th.rank(hm, f'{m}_{g}', (inv[m] or {}).get(g)) for g in MAIN} for m in MK if inv[m]} if len(th.days) >= 20 else None
        tick = {'type': 'tick', 'v': 2, 'ts': int(time.time() * 1000), 'date': today, 'asof': n.strftime('%H:%M:%S'), 'sess': ss, 'idx': idx, 'inv': inv, 'inv_at': inv_at, 'fut': fut, 'fut_day': ST.get('fut_day'), 'prog': prog, 'nx': nx, 'oi': ST['oi'],
                'rank_day': rank_day, 'rank_day_asof': dist.asof, 'rank_time': rank_time, 'hist_days': len(th.days),
                'every': {'idx': 2, 'fut': 3, 'inv': inv_poll, 'prog': 10, 'nx': 60, 'oi': 30}, 'got': GOT, 'inv_every': {m: {'sec': med(chg[m]), 'n': len(chg[m])} for m in MK},
                'src_every': {x: {'sec': med(ivl[x]), 'n': len(ivl[x])} for x in ivl}, 'loop_sec': med(loops)}
        if a.once: print(json.dumps(tick, ensure_ascii=False, indent=1)); print('조회', k.calls, '번 · 오류', k.errors); return
        sig = json.dumps([idx, inv, fut, prog, nx, ST['oi']], sort_keys=True)
        if sig != last_sig or time.time() - t_tick >= 30: send(tick); last_sig = sig; t_tick = time.time()
        if hm != last_min and any(v is not None for v in row):
            last_min = hm; S['t'].append(hm); S['rows'].append(row)
            if logf: logf.write(','.join([hm + ':00'] + ['' if v is None else str(v) for v in row]) + '\n')
        if time.time() - t_ser >= 60 and S['t']:
            t_ser = time.time(); send({'type': 'series', 'v': 1, 'ts': int(time.time() * 1000), 'date': today, 'cols': LOGCOLS[1:], 't': S['t'], 'rows': S['rows']})
        if time.time() - t_stat >= 1800:
            t_stat = time.time(); print(n.strftime('%H:%M'), '조회', k.calls + k2.calls, '번 · 오류', k.errors + k2.errors, '· 보낸 글', sent, '· 값이 바뀐 간격(초, 중앙값·횟수)',
                                        {**{m: (med(chg[m]), len(chg[m])) for m in MK}, **{x: (med(ivl[x]), len(ivl[x])) for x in ivl}}, '· 한 바퀴', med(loops), '초', flush=True)
        if ss == 'done' and nxt_sent: break
        if dw_on and dw.step(k.calls + k2.calls, ne(), time.time()):
            dead = True; print(n.strftime('%H:%M'), '한국투자에 붙지 못함 — 최근 10분 조회 대부분 오류 · 수집을 끝내고 새 러너로 넘김(끝 코드 3)', flush=True); break
        loops = (loops + [time.time() - t0])[-120:]
        time.sleep(max(0.15, (1.0 if ss != 'done' else 30) - (time.time() - t0)))
    ST['stop'] = True
    print('지수·선물 값이 바뀐 간격(초, 중앙값·횟수):', {x: (med(ivl[x]), len(ivl[x])) for x in ivl}, '· 한 바퀴', med(loops), '초', flush=True)
    print('주식 투자자별 값이 바뀐 간격(초): ', {m: {'중앙값': med(chg[m]), '가장 짧음': (round(min(chg[m]), 1) if chg[m] else None), '횟수': len(chg[m])} for m in MK}, flush=True)
    if S['t']: send({'type': 'series', 'v': 1, 'ts': int(time.time() * 1000), 'date': today, 'cols': LOGCOLS[1:], 't': S['t'], 'rows': S['rows']})
    print('끝 — 보낸 수', sent, '· 조회', k.calls + k2.calls, '번 · 오류', k.errors + k2.errors, '· 분 기록', len(S['t']), '줄', flush=True)
    return 3 if dead else 0


if __name__ == '__main__':
    sys.exit(main() or 0)

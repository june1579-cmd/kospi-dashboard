#!/usr/bin/env python3
"""종목 패턴 — 자료 받기(2026-12-09 사용자 요청 "개별 종목 패턴 분석 대시보드, 1년간의 주가 흐름 분석, 수급의 주체를 찾아 패턴을 분석하고
주가의 방향을 예상하고 검증"). 한국투자 조회만(주문·KRX 로그인 없음). 키는 환경변수로만 읽고 찍지 않는다.

대상(universe.json): 코스피·코스닥 합산 거래대금 상위 500(최근 60거래일 평균, theme-data 일봉) + 방어종목 통합 명단 + 태양·그림자 대상
                     + 직접 추가(stockpat/watch.json). 사용자 선택(2026-12-09): "상위500·명단·직접추가".
종목마다 1년치 일별 자료를 자료 가지(stockpat-data)에 날짜별 한 줄로 쌓는다(받지 못한 칸은 비움 — 추정으로 채우지 않음).
  저장(2026-12-11 U-1211-3): s/<코드>.csv 는 12/11 저녁 상태로 얼린 바탕이고, 새로 생기거나 바뀐 줄만 d/YYYYMMDD.csv 에 적는다(stockpat/store.py).
  · 투자자 12구분(FHPTJ04160001, 한 번에 30거래일): 개인·외국인(등록)·기타외국인(비등록)·금융투자·투신·사모·은행·보험·기타금융(종금)·연기금(기금)·
    기타법인·기타단체 — 순매수 금액(n_, 백만원)과 매수+매도 금액(g_, 백만원) + 그날 시가·고가·저가·종가(수정주가)·등락률·거래량·거래대금(원)
  · 공매도(FHPST04830000, 한 번에 100거래일): 수량·금액(원)·거래량 비중(%)
  · 대차(HHPST074500C0, 100거래일): 새로 빌림·갚음·잔고(주)·잔고 금액(백만원)
  · 신용(FHPST04760000, 30거래일, 매매일 기준): 융자 잔고(주)·잔고율(%)·잔고 금액(한국투자 단위 그대로)·신규·상환·대주 잔고(주)
  · 프로그램(FHPPG04650201, 30거래일): 순매수 수량·순매수/매수/매도 금액(원)
이어받기: 이미 있는 마지막 날 앞뒤로 조금 겹쳐 받아 최근 며칠의 정정(공매도·대차·신용은 하루~사흘 늦게 확정)을 덮어쓴다.
처음 받는 종목은 1년(--days, 기본 372일)을 거슬러 받는다. --budget-min 이 지나면 받은 데까지 저장하고 끝낸다(다음 실행이 이어 받음).
  python stockpat/collect.py --sd _sd --td _td [--codes 005930,247540] [--limit 30] [--gap 0.35] [--budget-min 150] [--only inv,short,loan,credit,prog]
"""
import argparse, csv, glob, gzip, json, os, subprocess, sys, time
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
Q = '/uapi/domestic-stock/v1/quotations/'
BRANCH = 'stockpat-data'

# 투자자 12구분 — (저장 이름, 한국투자 순매수 금액 칸, 매수 금액 칸, 매도 금액 칸). 금액 단위 백만원.
GROUPS = [('prsn', 'prsn_ntby_tr_pbmn', 'prsn_shnu_tr_pbmn', 'prsn_seln_tr_pbmn'),
          ('frgn_reg', 'frgn_reg_ntby_pbmn', 'frgn_reg_bidp_pbmn', 'frgn_reg_askp_pbmn'),
          ('frgn_nreg', 'frgn_nreg_ntby_pbmn', 'frgn_nreg_bidp_pbmn', 'frgn_nreg_askp_pbmn'),
          ('scrt', 'scrt_ntby_tr_pbmn', 'scrt_shnu_tr_pbmn', 'scrt_seln_tr_pbmn'),
          ('ivtr', 'ivtr_ntby_tr_pbmn', 'ivtr_shnu_tr_pbmn', 'ivtr_seln_tr_pbmn'),
          ('pe', 'pe_fund_ntby_tr_pbmn', 'pe_fund_shnu_tr_pbmn', 'pe_fund_seln_tr_pbmn'),
          ('bank', 'bank_ntby_tr_pbmn', 'bank_shnu_tr_pbmn', 'bank_seln_tr_pbmn'),
          ('insu', 'insu_ntby_tr_pbmn', 'insu_shnu_tr_pbmn', 'insu_seln_tr_pbmn'),
          ('mrbn', 'mrbn_ntby_tr_pbmn', 'mrbn_shnu_tr_pbmn', 'mrbn_seln_tr_pbmn'),
          ('fund', 'fund_ntby_tr_pbmn', 'fund_shnu_tr_pbmn', 'fund_seln_tr_pbmn'),
          ('etc_corp', 'etc_corp_ntby_tr_pbmn', 'etc_corp_shnu_tr_pbmn', 'etc_corp_seln_tr_pbmn'),
          ('etc_orgt', 'etc_orgt_ntby_tr_pbmn', 'etc_orgt_shnu_tr_pbmn', 'etc_orgt_seln_tr_pbmn')]
GNAME = {'prsn': '개인', 'frgn_reg': '외국인', 'frgn_nreg': '기타외국인', 'scrt': '금융투자', 'ivtr': '투신', 'pe': '사모', 'bank': '은행', 'insu': '보험',
         'mrbn': '기타금융', 'fund': '연기금', 'etc_corp': '기타법인', 'etc_orgt': '기타단체'}
PX = ['o', 'h', 'l', 'c', 'chg', 'vol', 'val']
COLS = (['date'] + PX + ['n_' + g[0] for g in GROUPS] + ['g_' + g[0] for g in GROUPS]
        + ['s_qty', 's_val', 's_rt', 'l_new', 'l_rdmp', 'l_bal', 'l_amt', 'c_bal', 'c_rate', 'c_amt', 'c_new', 'c_rdmp', 'st_bal', 'p_net', 'p_netv', 'p_buyv', 'p_selv'])
SRC_COLS = {'inv': PX + ['n_' + g[0] for g in GROUPS] + ['g_' + g[0] for g in GROUPS], 'short': ['s_qty', 's_val', 's_rt'], 'loan': ['l_new', 'l_rdmp', 'l_bal', 'l_amt'],
            'credit': ['c_bal', 'c_rate', 'c_amt', 'c_new', 'c_rdmp', 'st_bal'], 'prog': ['p_net', 'p_netv', 'p_buyv', 'p_selv']}


def fnum(v):
    try:
        s = str(v).replace(',', '').strip()
        if s == '': return None
        x = float(s)
        return int(x) if x == int(x) and abs(x) < 1e15 else x
    except Exception: return None


def d8(d): return d.strftime('%Y%m%d')
def p8(s): return date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def holidays():
    try: h = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays') or []
    except Exception: h = []
    return {(x if isinstance(x, str) else x.get('date', '')).replace('-', '') for x in h}


def last_session(n=None):
    """자료를 받을 수 있는 마지막 거래일(YYYYMMDD) — 15:40 전이면 전 거래일(투자자 일별은 그날 15:40 뒤에만 열림)"""
    n = n or now(); hol = holidays(); d = n.date()
    if n.hour * 60 + n.minute < 15 * 60 + 45: d -= timedelta(days=1)
    while d.weekday() >= 5 or d8(d) in hol: d -= timedelta(days=1)
    return d8(d)


# ─────────────────────────────── 대상 종목
def build_universe(td, top_n=500, out=None):
    """→ [{code, name, mk(K/Q), why[...], vrank, v60(억원)}] (직접 추가 → 상위 → 명단 → 태양·그림자 순서 — 받는 순서이기도 하다)"""
    tm = json.load(open(os.path.join(ROOT, 'theme', 'data', 'themes.json'), encoding='utf-8')); st = tm.get('stocks') or {}
    D = {}
    for p in sorted(glob.glob(os.path.join(td, 'daily', '*.csv.gz'))):
        with gzip.open(p, 'rt', encoding='utf-8') as f:
            for r in csv.DictReader(f): D.setdefault(r['date'], {})[r['code']] = fnum(r['value']) or 0
    for p in sorted(glob.glob(os.path.join(td, 'eod', '*.csv'))):
        with open(p, encoding='utf-8') as f:
            for r in csv.DictReader(f): D.setdefault(r['date'], {})[r['code']] = fnum(r['value']) or 0
    days = sorted(D)[-60:]; avg = {}
    for d in days:
        for c, v in D[d].items(): avg[c] = avg.get(c, 0) + v / max(1, len(days))
    ranked = [c for c in sorted(avg, key=lambda c: -avg[c]) if c in st]
    vr = {c: i + 1 for i, c in enumerate(ranked)}
    try: watch = [str(x['code']) for x in (json.load(open(os.path.join(ROOT, 'stockpat', 'watch.json'), encoding='utf-8')).get('stocks') or [])]
    except Exception: watch = []
    try: lst = [str(x['code']) for x in json.load(open(os.path.join(ROOT, 'docs', 'stocks', 'stocks.json'), encoding='utf-8'))]
    except Exception: lst = []
    try: lead = [str(u[0]) for u in ((json.load(open(os.path.join(ROOT, 'docs', 'lead', 'data', 'lead.json'), encoding='utf-8')).get('live') or {}).get('uni') or [])]
    except Exception: lead = []
    U = {}; order = []
    def add(c, why):
        if c not in U:
            s = st.get(c) or []
            U[c] = {'code': c, 'name': s[0] if s else c, 'mk': s[1] if len(s) > 1 else '', 'why': [], 'vrank': vr.get(c), 'v60': round(avg.get(c, 0) / 1e8, 1) if c in avg else None}
            order.append(c)
        if why not in U[c]['why']: U[c]['why'].append(why)
    for c in watch: add(c, 'watch')
    for c in ranked[:top_n]: add(c, 'top')
    for c in lst: add(c, 'list')
    for c in lead: add(c, 'lead')
    res = [U[c] for c in order]
    meta = {'built': now().strftime('%Y-%m-%d %H:%M'), 'value_days': [days[0], days[-1]] if days else None, 'top_n': top_n, 'n': len(res),
            'n_by': {w: sum(1 for x in res if w in x['why']) for w in ('watch', 'top', 'list', 'lead')}, 'stocks': res}
    if out:
        json.dump(meta, open(out, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    return meta


# ─────────────────────────────── 저장
def load_rows(path):
    R = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            for r in csv.DictReader(f): R[r['date']] = {k: r.get(k, '') for k in COLS}
    return R


def save_rows(path, R):
    os.makedirs(os.path.dirname(path), exist_ok=True); tmp = path + '.tmp'
    with open(tmp, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, COLS, extrasaction='ignore'); w.writeheader()
        for d in sorted(R): w.writerow({k: ('' if R[d].get(k) is None else R[d].get(k)) for k in COLS})
    os.replace(tmp, path)


def put(R, d, vals):
    r = R.setdefault(d, {k: '' for k in COLS}); r['date'] = d
    for k, v in vals.items():
        if v is not None: r[k] = v


def last_date(R, col):
    ds = [d for d, r in R.items() if str(r.get(col, '')).strip() != '']
    return max(ds) if ds else None


# ─────────────────────────────── 받기(출처별)
def _call(k, src, code, cur, lo):
    """출처 하나를 한 번 부른다 → (줄 목록[(날짜, 값 dict, 이어받기 기준 날짜)], 성공 여부). cur = 이 날짜까지(포함) 거슬러 받음, lo = 아래 끝(일부 출처만 씀)"""
    if src == 'inv':
        r = k.get(Q + 'investor-trade-by-stock-daily', 'FHPTJ04160001', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': cur, 'FID_ORG_ADJ_PRC': '', 'FID_ETC_CLS_CODE': ''}, tries=3)
        out = []
        for x in (r.get('output2') or []):
            if not isinstance(x, dict) or not x.get('stck_bsop_date'): continue
            v = {'o': fnum(x.get('stck_oprc')), 'h': fnum(x.get('stck_hgpr')), 'l': fnum(x.get('stck_lwpr')), 'c': fnum(x.get('stck_clpr')), 'chg': fnum(x.get('prdy_ctrt')),
                 'vol': fnum(x.get('acml_vol')), 'val': fnum(x.get('acml_tr_pbmn'))}
            if not v['c']: continue
            for g, n, b, s_ in GROUPS:
                v['n_' + g] = fnum(x.get(n)); bb, ss = fnum(x.get(b)), fnum(x.get(s_))
                v['g_' + g] = (bb or 0) + (ss or 0) if (bb is not None or ss is not None) else None
            out.append((x['stck_bsop_date'], v, x['stck_bsop_date']))
        return out, r.get('rt_cd') == '0', 25
    if src == 'short':
        r = k.get(Q + 'daily-short-sale', 'FHPST04830000', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': lo, 'FID_INPUT_DATE_2': cur}, tries=3)
        out = [(x['stck_bsop_date'], {'s_qty': fnum(x.get('ssts_cntg_qty')), 's_val': fnum(x.get('ssts_tr_pbmn')), 's_rt': fnum(x.get('ssts_vol_rlim'))}, x['stck_bsop_date'])
               for x in (r.get('output2') or []) if isinstance(x, dict) and x.get('stck_bsop_date')]
        return out, r.get('rt_cd') == '0', 90
    if src == 'loan':
        r = k.get(Q + 'daily-loan-trans', 'HHPST074500C0', {'MRKT_DIV_CLS_CODE': '3', 'MKSC_SHRN_ISCD': code, 'START_DATE': lo, 'END_DATE': cur, 'CTS': ''}, tries=3)
        out = [(x['bsop_date'], {'l_new': fnum(x.get('new_stcn')), 'l_rdmp': fnum(x.get('rdmp_stcn')), 'l_bal': fnum(x.get('rmnd_stcn')), 'l_amt': fnum(x.get('rmnd_amt'))}, x['bsop_date'])
               for x in (r.get('output1') or []) if isinstance(x, dict) and x.get('bsop_date')]
        return out, r.get('rt_cd') == '0', 90
    if src == 'credit':      # 결제일 기준 조회 — 줄은 매매일로 저장, 이어받기는 결제일로
        r = k.get(Q + 'daily-credit-balance', 'FHPST04760000', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_COND_SCR_DIV_CODE': '20476', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': cur}, tries=3)
        out = [(x['deal_date'], {'c_bal': fnum(x.get('whol_loan_rmnd_stcn')), 'c_rate': fnum(x.get('whol_loan_rmnd_rate')), 'c_amt': fnum(x.get('whol_loan_rmnd_amt')),
                                 'c_new': fnum(x.get('whol_loan_new_stcn')), 'c_rdmp': fnum(x.get('whol_loan_rdmp_stcn')), 'st_bal': fnum(x.get('whol_stln_rmnd_stcn'))}, x.get('stlm_date') or x['deal_date'])
               for x in (r.get('output') or []) if isinstance(x, dict) and x.get('deal_date')]
        return out, r.get('rt_cd') == '0', 25
    if src == 'prog':
        r = k.get(Q + 'program-trade-by-stock-daily', 'FHPPG04650201', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': cur}, tries=3)
        out = [(x['stck_bsop_date'], {'p_net': fnum(x.get('whol_smtn_ntby_qty')), 'p_netv': fnum(x.get('whol_smtn_ntby_tr_pbmn')), 'p_buyv': fnum(x.get('whol_smtn_shnu_tr_pbmn')),
                                      'p_selv': fnum(x.get('whol_smtn_seln_tr_pbmn'))}, x['stck_bsop_date']) for x in (r.get('output') or []) if isinstance(x, dict) and x.get('stck_bsop_date')]
        return out, r.get('rt_cd') == '0', 25
    raise ValueError(src)


def pager(k, src, code, R, hi, lo, end, max_calls=14):
    """hi(포함)부터 lo 까지 거슬러 받는다 → (호출 수, 넣은 줄 수, 받은 가장 이른 날짜)"""
    calls = got = 0; oldest = None; cur = hi
    if src == 'credit': cur = d8(p8(hi) + timedelta(days=4))     # 결제일은 매매일보다 2영업일 늦다
    for _ in range(max_calls):
        rows, ok, full = _call(k, src, code, cur, lo); calls += 1
        if not ok or not rows: break
        for d, v, _c in rows:
            if d > end: continue                                   # 아직 확정 전인 오늘 줄(장중 부분 값)은 넣지 않는다
            put(R, d, v); got += 1
        first = min(d for d, _v, _c in rows); oldest = first if oldest is None else min(oldest, first)
        if first <= lo or len(rows) < full: break
        cur = d8(p8(min(c for _d, _v, c in rows)) - timedelta(days=1))
    return calls, got, oldest


OVERLAP = {'inv': 3, 'short': 21, 'loan': 14, 'credit': 10, 'prog': 7}      # 마지막 날 앞으로 겹쳐 받는 날 수(늦게 확정되는 자료)


def fill(k, src, code, R, start, end, ent):
    """종목 하나·출처 하나: 뒤쪽 잇기(마지막 날 − 겹침 ~ end) + 앞쪽 채우기(처음 날 앞 ~ start, 끝까지 받은 적 없을 때)"""
    col = SRC_COLS[src][3] if src == 'inv' else SRC_COLS[src][0]
    ds = sorted(d for d, r in R.items() if str(r.get(col, '')).strip() != '')
    calls = got = 0
    if not ds:
        c_, g_, old = pager(k, src, code, R, end, start, end); calls += c_; got += g_
        if old is None or old > d8(p8(start) + timedelta(days=12)): ent.setdefault('complete', {})[src] = True     # 상장이 늦음·자료가 거기까지
        return calls, got
    if ds[-1] < end:
        lo = d8(max(p8(start), p8(ds[-1]) - timedelta(days=OVERLAP[src])))
        c_, g_, _ = pager(k, src, code, R, end, lo, end, max_calls=4); calls += c_; got += g_
    if ds[0] > d8(p8(start) + timedelta(days=12)) and not (ent.get('complete') or {}).get(src):
        c_, g_, old = pager(k, src, code, R, d8(p8(ds[0]) - timedelta(days=1)), start, end); calls += c_; got += g_
        if old is None or old > d8(p8(start) + timedelta(days=12)): ent.setdefault('complete', {})[src] = True
    return calls, got


FETCH = ['inv', 'short', 'loan', 'prog', 'credit']
DEAD_CALLS, DEAD_RATE = 60, 0.9          # 처음부터 거의 모든 호출이 오류면 러너 연결 문제로 봄(2026-12-22)


def push(sd, msg):
    if not os.path.isdir(os.path.join(sd, '.git')): return False
    run = lambda *a: subprocess.run(['git', '-C', sd] + list(a), capture_output=True, text=True)
    run('config', 'user.name', 'dashboard-bot'); run('config', 'user.email', 'dashboard-bot@users.noreply.github.com')
    run('add', '-A')
    if run('commit', '-q', '-m', msg).returncode != 0: return False
    for i in range(5):
        run('pull', '-q', '--rebase', 'origin', BRANCH)
        if run('push', '-q', 'origin', 'HEAD:' + BRANCH).returncode == 0: print('자료 가지 저장:', msg, flush=True); return True
        time.sleep(8 * (i + 1))
    print('저장(push) 실패 —', msg, flush=True); return False


def adapt_gap(k, win, every=40, hi=0.03, top=1.2):
    """다른 작업과 한국투자 초당 한도를 나눠 쓰므로, 40번 부를 때마다 한도 초과·오류 비율을 보고 호출 간격을 늘리거나(3% 넘으면 +0.1초, 1.2초까지)
    깨끗하면 처음 간격으로 천천히 돌린다(-0.05초). 2026-12-10 저녁 다른 실시간 수집과 겹쳐 4,948번 중 421번이 한도·오류였음 — 모의투자 분봉 받기도 10% 오류"""
    dc, de = k.calls - win['c'], k.errors - win['e']
    if dc < every: return
    if de / dc > hi and k.gap < top:
        k.gap = round(min(top, k.gap + 0.1), 2); win['max'] = max(win['max'], k.gap)
        print(f'한도 초과·오류가 잦음({de}/{dc}) — 호출 간격 {k.gap}초로 늘림', flush=True)
    elif de == 0 and k.gap > win['gap0']:
        k.gap = round(max(win['gap0'], k.gap - 0.05), 2)
    win['c'], win['e'] = k.calls, k.errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sd', required=True, help='자료 가지(stockpat-data) 폴더'); ap.add_argument('--td', default='', help='theme-data 가지(daily/·eod/) — 거래대금 순위')
    ap.add_argument('--codes', default=''); ap.add_argument('--limit', type=int, default=0); ap.add_argument('--gap', type=float, default=0.35)
    ap.add_argument('--budget-min', type=float, default=150); ap.add_argument('--days', type=int, default=372); ap.add_argument('--only', default='inv,short,loan,prog,credit')
    ap.add_argument('--commit-min', type=float, default=12); ap.add_argument('--no-push', action='store_true'); ap.add_argument('--top', type=int, default=500)
    a = ap.parse_args()
    from reach.kis import KIS
    k = KIS(gap=a.gap)
    if not k.ok(): print('한국투자 키 없음 — 끝'); return 0
    t0 = time.time()
    from stockpat.store import Store
    store = Store(a.sd)                                                 # 2026-12-11 U-1211-3: 바탕 s/ + 바뀐 줄만 d/날짜.csv
    if a.td and os.path.isdir(os.path.join(a.td, 'daily')):
        U = build_universe(a.td, a.top, os.path.join(a.sd, 'universe.json'))
    else:
        try: U = json.load(open(os.path.join(a.sd, 'universe.json'), encoding='utf-8'))
        except Exception: U = {'stocks': []}
    codes = [x['code'] for x in U['stocks']]
    if a.codes: codes = [c.strip() for c in a.codes.split(',') if c.strip()]
    if a.limit: codes = codes[:a.limit]
    end = last_session(); start = d8(p8(end) - timedelta(days=a.days)); only = [s for s in a.only.split(',') if s]
    stp = os.path.join(a.sd, 'state.json')
    try: S = json.load(open(stp, encoding='utf-8'))
    except Exception: S = {}
    S.setdefault('stocks', {})
    print(f'종목 패턴 자료 받기 · 대상 {len(codes)}종목(전체 {U.get("n", len(codes))}) · 기간 {start}~{end} · 출처 {only} · 간격 {a.gap}초 · 예산 {a.budget_min}분', flush=True)
    # 받는 순서: 출처마다 '아직 하나도 없는 종목'을 먼저(처음 실행 때 투자자 일별을 전 종목에 먼저 채움) → 앞쪽이 덜 찬 종목 → 뒤쪽 잇기
    plan = []
    for src in FETCH:
        if src not in only: continue
        full, head, tail = [], [], []
        for c in codes:
            ent = S['stocks'].get(c) or {}; fd = (ent.get('first') or {}).get(src); ld = (ent.get('last') or {}).get(src)
            if not ld: full.append(c)
            else:
                if fd and fd > d8(p8(start) + timedelta(days=12)) and not (ent.get('complete') or {}).get(src): head.append(c)
                if ld < end: tail.append(c)
        plan += [(src, c) for c in full] + [(src, c) for c in head] + [(src, c) for c in tail if c not in head]
    print('할 일', len(plan), '건(종목×출처)', flush=True)
    last_commit = time.time(); n_done = 0; empty = 0; cache = {}; win = {'gap0': k.gap, 'c': k.calls, 'e': k.errors, 'max': k.gap}
    dead = False; S0 = json.loads(json.dumps(S['stocks']))          # 붙지 못한 실행이 남긴 '오늘은 그만·자료 없음' 표시를 되돌리려고 시작 때 상태를 떠 둠
    for src, c in plan:
        if (time.time() - t0) / 60 > a.budget_min: print('예산 시간 다 씀 — 받은 데까지 저장', flush=True); break
        R = cache.get(c) or store.rows(c, COLS); before = Store.sig(R, COLS)
        ent = S['stocks'].setdefault(c, {'first': {}, 'last': {}, 'complete': {}})
        try:
            calls, got = fill(k, src, c, R, start, end, ent)
        except Exception as e:
            print('오류', c, src, type(e).__name__, str(e)[:80], flush=True); continue
        store.update(c, R, COLS, before); cache = {c: R}
        col = SRC_COLS[src][3] if src == 'inv' else SRC_COLS[src][0]
        ds = sorted(d for d, r in R.items() if str(r.get(col, '')).strip() != '')
        if ds: ent['first'][src] = ds[0]; ent['last'][src] = max(ds[-1], (ent.get('last') or {}).get(src) or '')
        else: empty += 1; ent['last'][src] = end; ent.setdefault('complete', {})[src] = True     # 자료 없음(거래정지·신규 등) — 오늘은 더 부르지 않음
        if got == 0 and ds and ds[-1] < end: ent['last'][src] = end                               # 새 줄이 없으면(그 출처가 아직 안 냄) 오늘은 그만
        n_done += 1
        adapt_gap(k, win)
        # 2026-12-22 사용자 지시("문제는 해결"): 12/21 저녁 실행(50792856416)의 러너가 한국투자에 붙지 못해 호출 705번이 모두 오류인 채 200분을 돌고 '성공'으로 끝남
        # (자료 asof 12/18 그대로). 처음 60번 넘게 불렀는데 90% 이상이 오류면 이 러너로는 안 되는 것 — 바로 멈추고 3 으로 끝내 워크플로가 새 러너로 넘기게 한다.
        if k.calls >= DEAD_CALLS and getattr(k, 'neterr', k.errors) >= k.calls * DEAD_RATE:      # 2026-12-22: 연결 오류(응답을 못 받은 것)만 — 한도 초과 응답은 세지 않음
            dead = True; print(f'한국투자에 붙지 못함 — 호출 {k.calls} 가운데 오류 {k.errors} · 받기를 멈춤(새 러너로 넘김)', flush=True); break
        if n_done in (1, 5, 20) or n_done % 200 == 0:
            el = time.time() - t0
            print(f'{n_done}/{len(plan)} · {c} {src} {got}줄 · {el / 60:.1f}분 · 호출 {k.calls} · 한도·오류 {k.errors} · 초당 {k.calls / max(1, el):.2f}', flush=True)
        if not a.no_push and (time.time() - last_commit) / 60 > a.commit_min:
            store.flush(); S['updated'] = now().strftime('%Y-%m-%d %H:%M'); json.dump(S, open(stp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            push(a.sd, f'종목 패턴 자료 {n_done}/{len(plan)} {now():%Y-%m-%d %H:%M}'); last_commit = time.time()
    if dead: S['stocks'] = S0; n_done = 0
    store.flush(); S['updated'] = now().strftime('%Y-%m-%d %H:%M'); S['end'] = end; S['left'] = max(0, len(plan) - n_done); S['calls'] = k.calls; S['errors'] = k.errors
    json.dump(S, open(stp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    el = time.time() - t0
    print(f'끝 · 한 일 {n_done}/{len(plan)} · 자료 없음 {empty} · 남은 일 {S["left"]} · {el / 60:.1f}분 · 호출 {k.calls} · 한도·오류 {k.errors} · 호출 간격 처음 {win["gap0"]}초·가장 길 때 {win["max"]}초', flush=True)
    if not a.no_push: push(a.sd, f'종목 패턴 자료 {end} · 한 일 {n_done} · 남음 {S["left"]}')
    return 3 if dead else 0


if __name__ == '__main__':
    sys.exit(main())

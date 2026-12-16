#!/usr/bin/env python3
"""돈의 흐름 — 계산(2026-12-03).

읽는 것(저장소 파일만 — 로그인·비밀값 없음, 다시 돌려도 같은 값)
  money/data/inv_kospi.csv · inv_kosdaq.csv  KRX 투자자별 순매수(억원, 상세 12구분)
  money/data/mcap.csv                        KRX 지수 종가·거래대금·상장시가총액(조원)
  money/data/funds.csv                       네이버 증시자금동향(원천 금투협): 예탁금·신용잔고·주식형/혼합형/채권형 펀드(억원)
  out/credit.csv · out/liq_daily.csv         금투협 신용융자·예탁금·미수금·반대매매(코스피 대시보드가 매일 갱신)
  data/통합_원자료.xlsx                       금투협 RP·파생예수금, 코스피 외국인 보유 비중·시총(2024.10~)
  money/holdings.json                        보유 기준 통계(느린 통계 — 예탁원 연 1회, 금감원 월 1회, 국민연금 월 1회. 손으로 갱신)
  usx/data/sessions.csv                      미국 23시간 세션 요약(워크플로 usx) — 한국 낮 시간(미국 야간 세션) 거래대금·거래량(2026-12-09 추가, U-1208-7 ④)
쓰는 것
  docs/money/data/money.json                 웹판·claude.ai 대시보드가 읽는 자료

영향 분석 방법
  · 변수 x = 최근 w거래일 순매수 합 ÷ 그날 시가총액(%) — 투자자 묶음별, 코스피·코스닥 따로. 잔고 변수(예탁금·신용·주식형 펀드)는 w거래일 변화율.
  · 금투협 잔고는 다음 영업일에 공표되므로 하루 늦춰 쓴다(그날 알 수 있던 값만).
  · '자리' = 그날 x 가 직전 750거래일(약 3년) 안에서 몇 번째인지(과거만 봄 — 미리 보기 없음). 상위 20%·하위 20% 일 때 뒤 h거래일 지수 등락을 평소와 견준다.
  · 겹치는 구간이라 표본 수는 일수 ÷ h 로 줄여 t 값을 낸다. |t| ≥ 2 뚜렷, ≥ 1.3 약함, 그 밖은 '구분 안 됨'.
  · 동행 상관 = 같은 w거래일의 순매수와 지수 등락의 상관(누가 지수와 같이 움직였나 — 원인·결과를 가리지는 못함).
"""
import datetime as dt, json, math, sys
from pathlib import Path
import numpy as np, pandas as pd

R = Path(__file__).resolve().parent; TOP = R.parent
OUT = TOP / 'docs' / 'money' / 'data'; OUT.mkdir(parents=True, exist_ok=True)
KST = dt.timezone(dt.timedelta(hours=9))
RAW = ['금융투자', '보험', '투신', '사모', '은행', '기타금융', '연기금', '기타법인', '개인', '외국인', '기타외국인']
GROUPS = {  # 표시 묶음 ← 원자료 열
    '외국인': ['외국인', '기타외국인'], '개인': ['개인'],
    '기관 합계': ['금융투자', '보험', '투신', '사모', '은행', '기타금융', '연기금'],
    '금융투자': ['금융투자'], '투신·사모': ['투신', '사모'], '연기금': ['연기금'], '보험·은행·기타금융': ['보험', '은행', '기타금융'], '기타법인': ['기타법인'],
}
MAIN = ['외국인', '개인', '기관 합계']
HORIZ = [('단기', 1, 1), ('단기', 5, 5), ('중기', 20, 20), ('중기', 60, 60), ('장기', 120, 120), ('장기', 250, 250)]
LOOK, MINP = 750, 250
notes = []


def rd(p, **k):
    try: return pd.read_csv(p, dtype={'date': str}, **k)
    except Exception as e: notes.append(f'{Path(p).name} 읽기 실패: {e!r}'); return pd.DataFrame()


def r(v, n=2):
    if v is None: return None
    try:
        v = float(v)
        return None if (math.isnan(v) or math.isinf(v)) else round(v, n)
    except Exception: return None


def arr(s, n=2): return [r(v, n) for v in s]


def pct_rank(x):
    """직전 LOOK 거래일(자기 포함) 안에서의 자리 0~1. 과거만 본다."""
    return x.rolling(LOOK, min_periods=MINP).apply(lambda a: (a[:-1] < a[-1]).mean() if len(a) > 1 else np.nan, raw=True)


def impact(x, px, w, h):
    rk = pct_rank(x); fwd = px.shift(-h) / px - 1
    ok = rk.notna() & fwd.notna()
    if ok.sum() < 300: return None
    f = fwd[ok] * 100; k = rk[ok]; base = f.mean(); sd = f.std()
    res = {'n': int(ok.sum()), 'base': r(base), 'base_up': r((f > 0).mean() * 100, 1)}
    for nm, m in (('top', k >= 0.8), ('bot', k <= 0.2)):
        g = f[m]; ne = max(1.0, len(g) / h)
        t = (g.mean() - base) / (sd / math.sqrt(ne)) if len(g) > 5 and sd > 0 else float('nan')
        res[nm] = {'n': int(len(g)), 'n_eff': r(ne, 0), 'mean': r(g.mean()), 'up': r((g > 0).mean() * 100, 1), 'diff': r(g.mean() - base), 't': r(t)}
    same = px / px.shift(w) - 1
    res['corr_same'] = r(x.corr(same), 2)
    res['rank_now'] = r(rk.dropna().iloc[-1] * 100, 0) if rk.notna().any() else None
    res['x_now'] = r(x.dropna().iloc[-1], 3) if x.notna().any() else None
    return res


def verdict(m, kind='순매수'):
    """상위·하위 20% 뒤 성적으로 한 줄 판정. 서로 겹치지 않는 표본이 5번이 안 되면 판정하지 않는다."""
    hi, lo = ('많이 들어온 뒤', '많이 빠진 뒤') if kind == '순매수' else ('많이 늘어난 뒤', '많이 줄어든 뒤')
    def lv(o):
        t = o.get('t')
        if t is None or (o.get('n_eff') or 0) < 5: return 0
        return 2 if abs(t) >= 2 else (1 if abs(t) >= 1.3 else 0)
    a, b = lv(m['top']), lv(m['bot'])
    if not a and not b:
        return ('표본 부족(겹치지 않는 사례 5번 미만)' if min(m['top'].get('n_eff') or 0, m['bot'].get('n_eff') or 0) < 5 else '구분 안 됨'), 0
    parts = []
    if a: parts.append(f"{hi} {'더 오름' if m['top']['t'] > 0 else '덜 오름·내림'}{'(뚜렷)' if a == 2 else '(약함)'}")
    if b: parts.append(f"{lo} {'더 오름' if m['bot']['t'] > 0 else '덜 오름·내림'}{'(뚜렷)' if b == 2 else '(약함)'}")
    return ' · '.join(parts), max(a, b)


def roll_prices(notes):
    """선물 롤오버 평균가(2026-12-16 사용자 요청 "선물 롤오버 물량 투자자별 분리, 평균가 표시") — 가장 최근 만기의 만기일까지 5거래일.
    KRX 공개 API(fut_bydd_trd, 주간 줄)에서: 월물별 평균 체결가 = 거래대금 ÷ (거래량 × 25만원) · 스프레드(차월물 − 근월물) 거래량과 시가·고가·저가·종가.
    스프레드 줄의 거래대금은 두 다리(근월물 + 차월물) 금액의 합이다(2026-12-10: 12조 8,440억 ÷ 31,204계약 ÷ 25만원 = 1,646.46 = 두 월물 가격의 합) →
      두 다리 평균가의 중간값 mid = 거래대금 ÷ 거래량 ÷ 25만원 ÷ 2 는 정확히 나오고, 스프레드 평균가는 따로 공개되지 않아 차월물 쪽 평균가는
      mid + 스프레드/2 에 그날 스프레드 저가~고가를 넣은 '범위'로만 적는다(추정으로 한 값을 찍지 않음).
    투자자별로 나눈 롤오버 물량은 원자료가 없다(KRX 정보데이터시스템은 상품 단위만, 한국투자 투자자별은 전 월물 합계만 — 월물·스프레드 코드 시험 2026-12-10·12-16).
    한 번 다 받은 만기는 money/data/roll_px.json 에 두고 다시 묻지 않는다."""
    import os, requests
    fp = R / 'data' / 'roll_px.json'
    try: cache = json.load(open(fp, encoding='utf-8'))
    except Exception: cache = {}
    try: cyc = json.load(open(R / 'data' / 'roll_cycles.json', encoding='utf-8'))
    except Exception: return None
    today = dt.datetime.now(KST).date()
    exps = sorted(e for e in cyc if e <= f'{today}' and cyc[e].get('ym') and cyc[e].get('next'))
    if not exps: return None
    e = exps[-1]; ym, nx = cyc[e]['ym'], cyc[e]['next']; got = cache.get(e)
    if got and got.get('complete'): return got
    if not os.environ.get('KRX_API_KEY'): return got
    fv = lambda v: (lambda t: float(t) if t not in ('', '-') else None)(str(v).replace(',', '').strip())
    days = []; d = dt.date.fromisoformat(e); n_try = 0
    while len(days) < 5 and n_try < 12:
        n_try += 1
        if d.weekday() < 5 and d < today:
            try:
                js = requests.get('https://data-dbg.krx.co.kr/svc/apis/drv/fut_bydd_trd', params={'basDd': f'{d:%Y%m%d}'}, headers={'AUTH_KEY': os.environ['KRX_API_KEY'], 'User-Agent': 'Mozilla/5.0'}, timeout=40).json()
                rw = {str(x.get('ISU_NM', '')).strip(): x for x in (js or {}).get('OutBlock_1') or [] if x.get('PROD_NM') == '코스피200 선물' and x.get('MKT_NM') == '정규'}
                def leg(nm):
                    x = rw.get(nm)
                    if not x: return None
                    v, a = fv(x.get('ACC_TRDVOL')), fv(x.get('ACC_TRDVAL'))
                    return {'vol': int(v) if v is not None else None, 'avg': round(a / v / 250000, 2) if v and a else None, 'close': fv(x.get('TDD_CLSPRC'))}
                a_, b_ = leg(f'코스피200 F {ym} (주간)'), leg(f'코스피200 F {nx} (주간)'); sx = rw.get(f'코스피200 SP {ym[2:]}-{nx[2:]} (주간)')
                if a_ or b_:
                    sp = None
                    if sx:
                        v, a = fv(sx.get('ACC_TRDVOL')), fv(sx.get('ACC_TRDVAL')); lo, hi = fv(sx.get('TDD_LWPRC')), fv(sx.get('TDD_HGPRC'))
                        mid = a / v / 250000 / 2 if v and a else None
                        sp = {'vol': int(v) if v is not None else None, 'open': fv(sx.get('TDD_OPNPRC')), 'high': hi, 'low': lo, 'close': fv(sx.get('TDD_CLSPRC')), 'mid': round(mid, 2) if mid else None,
                              'next_lo': round(mid + lo / 2, 2) if mid and lo is not None else None, 'next_hi': round(mid + hi / 2, 2) if mid and hi is not None else None,
                              'near_lo': round(mid - hi / 2, 2) if mid and hi is not None else None, 'near_hi': round(mid - lo / 2, 2) if mid and lo is not None else None}
                    days.append({'date': f'{d}', 'near': a_, 'next': b_, 'sp': sp})
            except Exception as ex: notes.append(f'선물 롤오버 평균가: KRX 공개 API {d} 읽기 실패 {ex!r}'[:160])
        d -= dt.timedelta(days=1)
    if not days: return got
    days.sort(key=lambda x: x['date'])
    W = [x['sp'] for x in days if x.get('sp') and x['sp'].get('vol') and x['sp'].get('mid')]
    tv = sum(x['vol'] for x in W)
    wavg = lambda k: round(sum(x[k] * x['vol'] for x in W) / tv, 2) if tv and all(x.get(k) is not None for x in W) else None
    def legw(k):
        L = [x[k] for x in days if x.get(k) and x[k].get('vol') and x[k].get('avg')]; t = sum(x['vol'] for x in L)
        return {'vol': t, 'avg': round(sum(x['avg'] * x['vol'] for x in L) / t, 2)} if t else None
    out = {'exp': e, 'ym': ym, 'next': nx, 'days': days, 'complete': any(x['date'] == e for x in days) and len(days) >= 5, 'got': dt.datetime.now(KST).strftime('%Y-%m-%d %H:%M'),
           'week': {'from': days[0]['date'], 'to': days[-1]['date'], 'sp_vol': tv or None, 'mid': wavg('mid'), 'next_lo': wavg('next_lo'), 'next_hi': wavg('next_hi'), 'near_lo': wavg('near_lo'), 'near_hi': wavg('near_hi'),
                    'sp_lo': min((x['low'] for x in W if x.get('low') is not None), default=None), 'sp_hi': max((x['high'] for x in W if x.get('high') is not None), default=None), 'near': legw('near'), 'next_leg': legw('next')},
           'inv': None, 'inv_why': '확인 불가 — 투자자별로 나눈 스프레드(롤오버)·월물별 거래 자료가 공개되지 않음(KRX 는 상품 단위만, 한국투자는 전 월물 합계만). 아래 투자자별 값은 스프레드를 뺀 전 월물 합계',
           'src': 'KRX 공개 API 일별(주간 거래) — 평균가 = 거래대금 ÷ (거래량 × 25만원)'}
    cache[e] = out
    try:
        with open(fp, 'w', encoding='utf-8') as fo: json.dump(cache, fo, ensure_ascii=False, indent=1)
    except Exception: pass
    return out


def fut_inv_days(notes):
    """선물 투자자별 매수·매도 수량·금액의 그날 최종값을 날마다 쌓는다(money/data/fut_inv_daily.csv) — 투자자별 평균 매수가·매도가(전 월물 합계, 스프레드 제외 여부는 한국투자 문서에 없음).
    값은 실시간 수집(money/rt.py)이 정규장 마감 뒤(15:46~) 중계에 남긴 fut_day. 한국투자는 지난 날을 다시 주지 않아 2026-12-16 앞 날짜는 확인 불가."""
    import csv, urllib.request
    fp = R / 'data' / 'fut_inv_daily.csv'; cols = ['date', 'asof', 'group', 'bq', 'ba', 'sq', 'sa', 'net']
    try: rows = list(csv.DictReader(open(fp, encoding='utf-8')))
    except Exception: rows = []
    try:
        j = json.loads(urllib.request.urlopen(urllib.request.Request('https://kospi-rt-relay.june1579.workers.dev/last?ch=money', headers={'User-Agent': 'money-analyze'}), timeout=15).read().decode())
        fd = (j.get('tick') or {}).get('fut_day')
        if fd and fd.get('date') and fd.get('gross'):
            rows = [r for r in rows if r['date'] != fd['date']]
            for g, v in fd['gross'].items(): rows.append({'date': fd['date'], 'asof': fd.get('asof'), 'group': g, 'bq': v['bq'], 'ba': v['ba'], 'sq': v['sq'], 'sa': v['sa'], 'net': (fd.get('ct') or {}).get(g)})
            rows.sort(key=lambda r: (r['date'], r['group']))
            with open(fp, 'w', encoding='utf-8', newline='') as fo:
                w = csv.DictWriter(fo, cols, lineterminator='\n'); w.writeheader(); w.writerows(rows)
    except Exception as ex: notes.append(f'선물 투자자별 평균가: 중계 읽기 실패 {ex!r}'[:140])
    if not rows: return {'days': [], 'since': None, 'why': '쌓는 중 — 2026-12-16 부터 그날 최종값을 받음(지난 날은 한국투자가 다시 주지 않아 확인 불가)'}
    by = {}
    for r in rows:
        try:
            bq, sq, ba, sa = float(r['bq']), float(r['sq']), float(r['ba']), float(r['sa'])
            by.setdefault(r['date'], {'date': r['date'], 'asof': r.get('asof'), 'g': {}})['g'][r['group']] = {'bq': int(bq), 'sq': int(sq), 'net': int(bq - sq), 'buy': round(ba * 400 / bq, 2) if bq else None, 'sell': round(sa * 400 / sq, 2) if sq else None}
        except Exception: continue
    ds = sorted(by)
    return {'days': [by[d] for d in ds[-30:]], 'since': ds[0], 'src': '한국투자 선물 투자자별(전 월물 합계) 그날 최종 — 평균가 = 금액 ÷ (계약 × 25만원)'}


def main():
    inv = {'kospi': rd(R / 'data' / 'inv_kospi.csv'), 'kosdaq': rd(R / 'data' / 'inv_kosdaq.csv')}
    mc = rd(R / 'data' / 'mcap.csv')
    fu = rd(R / 'data' / 'funds.csv') if (R / 'data' / 'funds.csv').exists() else pd.DataFrame()
    if not len(fu): notes.append('펀드 설정액(주식형·혼합형·채권형): 확인 불가 — 자동으로 받을 수 있는 공개 경로를 아직 찾지 못함')
    cr = rd(TOP / 'out' / 'credit.csv'); lq = rd(TOP / 'out' / 'liq_daily.csv')
    try: st = json.load(open(R / 'data' / 'status.json', encoding='utf-8'))
    except Exception: st = {}
    try: hold = json.load(open(R / 'holdings.json', encoding='utf-8'))
    except Exception as e: hold = {}; notes.append(f'holdings.json 읽기 실패: {e!r}')
    if not len(mc) or not len(inv['kospi']):
        json.dump({'ok': False, 'status': st, 'notes': notes + ['KRX 자료가 아직 없음']}, open(OUT / 'money.json', 'w', encoding='utf-8'), ensure_ascii=False)
        print('KRX 자료 없음 — 상태만 기록'); return

    mc = mc.set_index('date').sort_index()
    D = mc.index
    # 금투협(코스피 대시보드 자료) — 조원
    kof = pd.DataFrame(index=D)
    if len(cr):
        c = cr.set_index('date')
        for a, b in (('deposit_jo', 'deposit'), ('credit_jo', 'credit'), ('kospi_jo', 'credit_kospi'), ('kosdaq_jo', 'credit_kosdaq')):
            if a in c: kof[b] = pd.to_numeric(c[a], errors='coerce').reindex(D)
    if len(lq):
        l = lq.set_index('date')
        if 'misu_eok' in l: kof['misu'] = (pd.to_numeric(l['misu_eok'], errors='coerce') / 1e4).reindex(D)
        if 'liq_eok' in l: kof['liq'] = (pd.to_numeric(l['liq_eok'], errors='coerce') / 1e4).reindex(D)
    fore = pd.DataFrame(index=D)
    try:
        x = pd.read_excel(TOP / 'data' / '통합_원자료.xlsx', sheet_name=None, engine='openpyxl')
        s = x.get('증시자금추이_금투협')
        if s is not None:
            s = s.copy(); s['date'] = pd.to_datetime(s['일자'], errors='coerce').dt.strftime('%Y-%m-%d'); s = s.dropna(subset=['date']).set_index('date')
            for c in s.columns:
                if 'RP' in str(c): kof['rp'] = (pd.to_numeric(s[c], errors='coerce') / 1e6).reindex(D)
                if '장내파생상품 거래예수금' in str(c): kof['deriv_dep'] = (pd.to_numeric(s[c], errors='coerce') / 1e6).reindex(D)
        s = next((v for k, v in x.items() if k.startswith('참고_공개수집')), None)
        if s is not None:
            s = s.copy(); s['date'] = pd.to_datetime(s['일자'], errors='coerce').dt.strftime('%Y-%m-%d'); s = s.dropna(subset=['date']).set_index('date')
            for c in s.columns:
                if '외국인 보유 비중' in str(c): fore['ratio'] = pd.to_numeric(s[c], errors='coerce').reindex(D)
                if '외국인 보유 시총' in str(c): fore['cap_jo'] = (pd.to_numeric(s[c], errors='coerce') / 1e4).reindex(D)
    except Exception as e: notes.append(f'통합 원자료 읽기 실패: {e!r}')
    if len(fu):
        f = fu.set_index('date')
        for a, b in (('stock_fund_eok', 'stock_fund'), ('mixed_fund_eok', 'mixed_fund'), ('bond_fund_eok', 'bond_fund'), ('deposit_eok', 'deposit_nv'), ('credit_eok', 'credit_nv')):
            if a in f: kof[b] = (pd.to_numeric(f[a], errors='coerce') / 1e4).reindex(D)
    # 금투협 PC 사본(data/kofia_pc — 한국 PC 가 30분마다 읽어 바뀌면 보냄)이 코스피 대시보드 자료(out/)보다 새 날짜를 갖고 있으면 그 값을 먼저 쓴다(2026-12-03 "수집되는 대로 빠르게")
    kofia_meta = {}
    try:
        kofia_meta = json.load(open(TOP / 'data' / 'kofia_pc' / 'meta.json', encoding='utf-8'))
        def pc(fn, cols):
            d = pd.read_csv(TOP / 'data' / 'kofia_pc' / fn, encoding='utf-8-sig', dtype=str); d['date'] = pd.to_datetime(d['일자'], format='%Y%m%d', errors='coerce').dt.strftime('%Y-%m-%d')
            d = d.dropna(subset=['date']).set_index('date')
            for src, dst in cols.items():
                v = (pd.to_numeric(d[src], errors='coerce') / 1e6).reindex(D)
                kof[dst] = v.combine_first(kof[dst]) if dst in kof else v
        pc('07_금투협_증시자금추이.csv', {'TMPV2': 'deposit', 'TMPV4': 'rp', 'TMPV5': 'misu'})
        pc('08_금투협_신용공여잔고추이.csv', {'TMPV2': 'credit', 'TMPV3': 'credit_kospi', 'TMPV4': 'credit_kosdaq'})
    except Exception as e: notes.append(f'금투협 PC 사본 읽기 실패: {e!r}')
    for a, b in (('deposit', 'deposit_nv'), ('credit', 'credit_nv')):      # 금투협 파일이 비는 날은 네이버(같은 원천) 값
        if b in kof:
            kof[a] = kof[a].fillna(kof[b]) if a in kof else kof[b]

    # 투자자 묶음별 순매수(조원)
    G = {}
    for mk in ('kospi', 'kosdaq'):
        df = inv[mk]
        if not len(df): continue
        df = df.set_index('date').reindex(D)
        G[mk] = pd.DataFrame({g: df[cols].sum(axis=1, min_count=1) / 1e4 for g, cols in GROUPS.items()})
    last = max(G[m].dropna(how='all').index.max() for m in G)
    year0 = f'{last[:4]}-01-01'

    def window_sums(g):
        s = g.dropna(how='all'); out = {}
        for nm, n in (('1일', 1), ('5일', 5), ('20일', 20), ('60일', 60), ('250일', 250)):
            out[nm] = {c: r(s[c].tail(n).sum()) for c in s}
        out['올해'] = {c: r(s.loc[s.index >= year0, c].sum()) for c in s}
        return out

    flows = {mk: {'asof': G[mk].dropna(how='all').index.max(), 'sums': window_sums(G[mk])} for mk in G}
    if len(G) == 2:
        both = G['kospi'].fillna(0) + G['kosdaq'].fillna(0); both[G['kospi'].isna().all(axis=1) & G['kosdaq'].isna().all(axis=1)] = np.nan
        flows['all'] = {'asof': last, 'sums': window_sums(both)}; G['all'] = both

    # ---------------- 영향 분석
    px = {'kospi': mc['kospi'], 'kosdaq': mc.get('kosdaq')}; cap = {'kospi': mc['kospi_mcap_jo'], 'kosdaq': mc.get('kosdaq_mcap_jo')}
    rows = []
    for mk in ('kospi', 'kosdaq'):
        if mk not in G or px[mk] is None: continue
        for g in GROUPS:
            for cls, w, h in HORIZ:
                x = G[mk][g].rolling(w, min_periods=w).sum() / cap[mk] * 100
                m = impact(x, px[mk], w, h)
                if not m: continue
                v, lvl = verdict(m, '순매수')
                rows.append(dict(m, market=mk, kind='순매수', var=g, cls=cls, w=w, h=h, verdict=v, level=lvl, unit='시총 대비 %'))
    stock_vars = [('고객예탁금', 'deposit'), ('신용융자 잔고', 'credit'), ('위탁매매 미수금', 'misu'), ('주식형 펀드 설정액', 'stock_fund')]
    for nm, k in stock_vars:
        if k not in kof or kof[k].notna().sum() < 600: continue
        s = kof[k].ffill(limit=3).shift(1)                                  # 다음 영업일 공표 — 하루 늦춤
        for cls, w, h in HORIZ:
            if w == 1: x = s.pct_change(1) * 100
            else: x = s.pct_change(w) * 100
            m = impact(x, px['kospi'], w, h)
            if not m: continue
            v, lvl = verdict(m, '잔고 변화')
            rows.append(dict(m, market='kospi', kind='잔고 변화', var=nm, cls=cls, w=w, h=h, verdict=v, level=lvl, unit='변화율 %'))

    # 지금 자리 요약: 뚜렷·약함 판정이 있는 줄 가운데 지금 상위/하위 20% 에 들어 있는 것
    now = []
    for m in rows:
        rk = m.get('rank_now')
        if rk is None or not m['level']: continue
        side = 'top' if rk >= 80 else ('bot' if rk <= 20 else None)
        if not side: continue
        t = m[side].get('t')
        if t is None or abs(t) < 1.3 or (m[side].get('n_eff') or 0) < 5: continue
        now.append({'market': m['market'], 'var': m['var'], 'kind': m['kind'], 'cls': m['cls'], 'w': m['w'], 'h': m['h'], 'rank': rk, 'side': side,
                    'mean': m[side]['mean'], 'up': m[side]['up'], 'base': m['base'], 'base_up': m['base_up'], 't': t, 'n_eff': m[side]['n_eff']})
    now.sort(key=lambda a: -abs(a['t']))

    # 누가 지수와 같이 움직였나(동행 상관) — 구간별 1위
    drive = {}
    for mk in ('kospi', 'kosdaq'):
        for cls, w, h in HORIZ:
            c = [(m['var'], m['corr_same']) for m in rows if m['market'] == mk and m['kind'] == '순매수' and m['w'] == w and m['var'] in MAIN and m['corr_same'] is not None]
            if c: drive.setdefault(mk, []).append({'cls': cls, 'w': w, 'corr': {k: v for k, v in c}})

    # ---------------- 지금 들어와 있는 돈(한눈에)
    def lastv(s):
        s = s.dropna()
        return (s.index[-1], float(s.iloc[-1])) if len(s) else (None, None)

    def tile(key, label, s, unit='조원', n=1, src=''):
        s = s.dropna()
        if not len(s): return {'key': key, 'label': label, 'value': None, 'note': '확인 불가', 'src': src}
        v = float(s.iloc[-1]); o = {'key': key, 'label': label, 'value': r(v, n), 'unit': unit, 'asof': s.index[-1], 'src': src}
        for nm, k in (('d1', 1), ('d20', 20), ('d250', 250)):
            if len(s) > k: o[nm] = r(v - float(s.iloc[-1 - k]), n); o[nm + '_pct'] = r((v / float(s.iloc[-1 - k]) - 1) * 100, 1) if float(s.iloc[-1 - k]) else None
        return o

    tot = mc['kospi_mcap_jo'] + mc['kosdaq_mcap_jo'] if 'kosdaq_mcap_jo' in mc else mc['kospi_mcap_jo']
    tiles = [tile('mcap', '시가총액(코스피+코스닥)', tot, src='KRX'), tile('mcap_kospi', '코스피 시가총액', mc['kospi_mcap_jo'], src='KRX')]
    if 'kosdaq_mcap_jo' in mc: tiles.append(tile('mcap_kosdaq', '코스닥 시가총액', mc['kosdaq_mcap_jo'], src='KRX'))
    if 'cap_jo' in fore: tiles.append(tile('fore_cap', '외국인 보유액(코스피)', fore['cap_jo'], src='KRX(공개 수집)'))
    if 'ratio' in fore: tiles.append(tile('fore_ratio', '외국인 보유 비중(코스피)', fore['ratio'], unit='%', n=2, src='KRX(공개 수집)'))
    for k, lb in (('deposit', '고객예탁금'), ('credit', '신용융자 잔고'), ('misu', '위탁매매 미수금'), ('rp', '대고객 RP 매도잔고'), ('stock_fund', '주식형 펀드 설정액'), ('mixed_fund', '혼합형 펀드 설정액'), ('bond_fund', '채권형 펀드 설정액')):
        if k in kof: tiles.append(tile(k, lb, kof[k], n=2 if k == 'misu' else 1, src='금투협'))
    ratios = {}
    dv, cv = lastv(kof['deposit']) if 'deposit' in kof else (None, None), lastv(kof['credit']) if 'credit' in kof else (None, None)
    tv = lastv(tot)
    if dv[1] and tv[1]: ratios['deposit_to_mcap'] = r(dv[1] / tv[1] * 100, 2)
    if cv[1] and tv[1]: ratios['credit_to_mcap'] = r(cv[1] / tv[1] * 100, 2)
    if cv[1] and dv[1]: ratios['credit_to_deposit'] = r(cv[1] / dv[1] * 100, 1)

    nxt_inv = None
    try:
        nx = pd.read_csv(TOP / 'data' / 'after_market' / 'nxt_investor_daily.csv', encoding='utf-8-sig').iloc[-1]
        nxt_inv = {'date': str(nx['date']), '개인': r((nx['indValBid'] - nx['indValAsk']) / 1e8, 1), '기관 합계': r((nx['instValBid'] - nx['instValAsk']) / 1e8, 1), '외국인': r((nx['frgnValBid'] - nx['frgnValAsk']) / 1e8, 1)}
    except Exception as e: notes.append(f'넥스트레이드 투자자별 읽기 실패: {e!r}')

    # 실시간 분 기록(intraday-flow 가지 flow/*/날짜_money.csv — 워크플로가 _flow 로 받아 둠)의 하루 마지막 값: 선물 외국인·프로그램 매매·넥스트레이드 묶음의 일별 값(2026-12-03 부터만 있음)
    rt_daily = None; min_days = sorted(x.stem for x in (OUT / 'min').glob('*.csv')) if (OUT / 'min').exists() else []
    _had = list(min_days); min_days = []
    try:
        import glob
        RC = ['fut_f_ct', 'prog_kospi_krx', 'prog_kospi_nxt', 'prog_kosdaq_krx', 'prog_kosdaq_nxt', 'nx_basket', 'fut_p_ct', 'fut_i_ct']   # 선물 개인·기관(2026-12-10 '쌓이는 월물' 투자자별)
        rrows = []
        for fp in sorted(glob.glob(str(TOP / '_flow' / 'flow' / '*' / '*_money.csv'))):
            x = pd.read_csv(fp)
            if len(x) < 200: continue                      # 하루를 거의 다 받은 날만
            (OUT / 'min').mkdir(exist_ok=True); (OUT / 'min' / (Path(fp).name[:10] + '.csv')).write_text(Path(fp).read_text(encoding='utf-8'), encoding='utf-8'); min_days.append(Path(fp).name[:10])   # 웹판 분 그래프가 읽는 사본
            rrows.append([Path(fp).name[:10]] + [r(x[c].dropna().iloc[-1], 3) if c in x and x[c].notna().any() else None for c in RC])
        min_days = sorted(set(min_days) | set(_had))
        if rrows: rt_daily = {'dates': [w[0] for w in rrows], 'cols': {c: [w[i + 1] for w in rrows] for i, c in enumerate(RC)}}
    except Exception as e: notes.append(f'실시간 분 기록 읽기 실패: {e!r}'); min_days = sorted(set(min_days) | set(_had))

    # ---------------- 한국 낮 시간의 미국 거래(참고) — 업그레이드 요청 U-1208-7 ④(2026-12-09 사용자 승인). 새 조회 없음(이미 받는 usx 요약을 읽기만 함)
    #   미국 야간 세션(한국 11:00~18:00, 서머타임 10:00~17:00) 거래대금·거래량. 모든 나라 투자자 합계이고 매수·매도 방향이 없다 —
    #   서학개미(한국 개인)만의 거래나 순매수가 아니다(국적별 거래는 공개되지 않음 — 확인 불가). 한국투자 시세에 장외(대체거래소) 체결이 얼마나 들어 있는지도 확인 불가.
    usx_ov = None
    try:
        fp = TOP / 'usx' / 'data' / 'sessions.csv'
        if fp.exists():
            ux = pd.read_csv(fp, dtype=str).fillna('')
            OVS = [['TSLA', '테슬라'], ['NVDA', '엔비디아'], ['TQQQ', '나스닥100 3배'], ['SOXL', '반도체 3배'], ['QQQ', '나스닥100 ETF'], ['SOXX', '반도체 ETF']]
            ux = ux[(ux['date'] >= '2026-12-07') & ux['sym'].isin([x[0] for x in OVS])]
            def fnum(v):
                try: x = float(v); return x if math.isfinite(x) else None
                except Exception: return None
            urows = []
            for d in sorted(ux['date'].unique()):
                g = ux[ux['date'] == d]
                if not (g['ov_last'] != '').any(): continue                       # 야간 세션이 아직 끝나지 않은 날(미리 만든 줄)은 뺀다
                o = {'date': d}
                for sym, _ in OVS:
                    sr = g[g['sym'] == sym]                                             # (이름 r 은 이 파일의 반올림 함수 — 쓰지 않는다)
                    if not len(sr): continue
                    # (이름 last 도 쓰지 않는다 — 위에서 '투자자별 순매수 마지막 날'로 쓰고 아래 asof.flows 에 들어감. 2026-12-09 이 이름이 덮여 asof.flows 가 숫자가 되며 웹판 전체가 멈췄음)
                    sr = sr.iloc[-1]; ref = fnum(sr['ref']); ovl = fnum(sr['ov_last']); amt = fnum(sr['ov_amt']) if 'ov_amt' in sr else None; n_ = fnum(sr['ov_n'])
                    o[sym] = {'amt': round(amt / 1e6, 1) if amt else None, 'vol': fnum(sr['ov_vol']), 'n': int(n_) if n_ else None,
                              'r': round(100 * (ovl / ref - 1), 2) if ovl and ref else None}
                urows.append(o)
            usx_ov = {'syms': OVS, 'four': ['TSLA', 'NVDA', 'TQQQ', 'SOXL'], 'rows': urows[-20:], 'full_n': 420,
                      'note': '한국투자 해외 시세 1분봉(워크플로 usx)의 미국 야간 세션 거래대금 합(백만 달러)·거래량·봉 수와 야간 세션 끝 값의 등락(앞 정규장 종가 대비). '
                              '모든 나라 투자자 합계·방향 없음 — 서학개미 거래·순매수가 아님(국적별 거래는 확인 불가).'}
    except Exception as e: notes.append(f'미국 야간 세션 거래 읽기 실패: {e!r}')

    # ---------------- 선물 만기 롤오버(2026-12-10 사용자 요청 "선물만기일에 롤오버를 하는 물량을 판에 표시, 반영")
    #   롤오버율 = 차월물 미결제 ÷ (근월물 + 차월물 미결제) — 만기 전날 마감 기준(만기일 KRX 마감 값은 만기 월물 미결제가 정산으로 0 이라 쓸 수 없다).
    #   이월 물량(5거래일) = 차월물 미결제가 만기 5거래일 전 마감 → 만기일 마감 사이 늘어난 양.
    #   과거: KRX 월물별 일별 시세(선물옵션 연구 가지 deriv/data/fut_roll_daily.csv.gz — 워크플로가 _deriv 로 받아 둠, 2008~).
    #   이번 만기: 장중 기록(money/roll.py → intraday-flow flow/roll/날짜.csv, 워크플로가 _flow 로 받아 둠). 투자자별 롤오버는 월물별 투자자 자료가 없어 확인 불가.
    roll = None
    try:
        import glob, os
        hist = []
        fp = TOP / '_deriv' / 'fut_roll_daily.csv.gz'
        if fp.exists():
            fr = pd.read_csv(fp, dtype={'ym': str}); fr = fr[fr['ym'].str[-2:].isin(['03', '06', '09', '12'])]
            fdates = sorted(fr['날짜'].unique()); fpos = {x: i for i, x in enumerate(fdates)}
            oi_of = {(a, b): int(c) for a, b, c in zip(fr['날짜'], fr['ym'], fr['oi']) if c == c}
            def nq(ym):
                y, m = int(ym[:4]), int(ym[4:]) + 3
                return f'{y + (1 if m > 12 else 0)}{(m - 12 if m > 12 else m):02d}'
            for ym, g in fr.groupby('ym'):
                lv = g[g['vol'] > 0]
                if lv.empty: continue
                Dx = lv['날짜'].max(); i = fpos[Dx]
                if Dx == fdates[-1] or i < 6: continue                           # 자료 끝 날은 아직 만기 전일 수 있다
                D1, D5, nx = fdates[i - 1], fdates[i - 5], nq(ym)
                n1, x1 = oi_of.get((D1, ym)), oi_of.get((D1, nx))
                if not n1 or x1 is None: continue
                x5, xD = oi_of.get((D5, nx)), oi_of.get((Dx, nx))
                hist.append({'exp': Dx, 'ym': ym, 'next': nx, 'near_d1': n1, 'next_d1': x1, 'ratio': round(100 * x1 / (n1 + x1), 1),
                             'next_d5': x5, 'next_d': xD, 'rolled': (xD - x5) if (xD is not None and x5 is not None) else None,
                             # 이월 비율(만기일 마감) = 만기일 마감 차월물 ÷ 만기 전날 마감 두 월물 합 — 만기 월물 최종 미결제 없이도 지난 만기와 견줄 수 있는 만기일 마감 기준
                             'carry': round(100 * xD / (n1 + x1), 1) if xD is not None else None})
        # 이번(또는 막 지난) 만기 — 장중 기록. 만기일 = 분기 월 둘째 목요일(월물 표가 있으면 그 표 — 휴장으로 앞당긴 만기 반영)
        def exps_from(d0):
            try:
                from reach.bars import CONTRACTS
                return [e for c, e in CONTRACTS]
            except Exception:
                out = []
                for y in (d0.year, d0.year + 1):
                    for m in (3, 6, 9, 12):
                        d = dt.date(y, m, 1); d += dt.timedelta(days=(3 - d.weekday()) % 7 + 7); out.append(d)
                return out
        cur = None
        rf = sorted(glob.glob(str(TOP / '_flow' / 'flow' / 'roll' / '*.csv')))
        if rf:
            ld = dt.date.fromisoformat(os.path.basename(rf[-1])[:10]); EX = sorted(exps_from(ld))
            ne = next((e for e in EX if e >= ld), None); xe = next((e for e in EX if ne and e > ne), None)
            fz = lambda v: float(v) if v not in ('', None) else None
            days = []
            for f in rf:
                d = os.path.basename(f)[:10]
                if not ne or not (ne - dt.timedelta(days=7) <= dt.date.fromisoformat(d) <= ne): continue
                RW = pd.read_csv(f, dtype=str).fillna(''); RW = RW[(RW['near_oi'] != '') & (RW['next_oi'] != '')]   # (이름 R 은 이 파일의 폴더 경로 — 쓰지 않는다)
                if RW.empty: continue
                a0, a1 = RW.iloc[0], RW.iloc[-1]
                npv = fz(a0['near_oi']) - fz(a0['near_chg']) if a0['near_chg'] != '' else None
                xpv = fz(a0['next_oi']) - fz(a0['next_chg']) if a0['next_chg'] != '' else None
                nl, xl = fz(a1['near_oi']), fz(a1['next_oi'])
                day = {'date': d, 'asof': a1['ts'], 'near_prev': npv, 'next_prev': xpv, 'near': nl, 'next': xl, 'sp_vol': fz(a1['sp_vol']),
                       'near_vol': fz(a1['near_vol']), 'next_vol': fz(a1['next_vol']),
                       'ratio': round(100 * xl / (nl + xl), 3) if nl is not None and xl is not None and nl + xl else None,
                       'ratio_prev': round(100 * xpv / (npv + xpv), 3) if npv is not None and xpv is not None and npv + xpv else None}
                if ne and d == f'{ne}':   # 만기일 — 미결제·거래량이 마지막으로 바뀐 뒤 첫 조회 시각(근월물 최종 거래 15:20, 차월물 마감 15:45)
                    def fixed_at(co, cv):
                        same = (RW[co] == a1[co]) & (RW[cv] == a1[cv]); k = len(RW) - 1
                        while k > 0 and same.iloc[k - 1]: k -= 1
                        return RW.iloc[k]['ts']
                    day['near_fix'], day['next_fix'] = fixed_at('near_oi', 'near_vol'), fixed_at('next_oi', 'next_vol')
                days.append(day)
            if days and ne:
                ex = next((x for x in days if x['date'] == f'{ne}'), None); first = days[0]
                cur = {'exp': f'{ne}', 'ym': f'{ne:%Y%m}', 'next': f'{xe:%Y%m}' if xe else None, 'days': days,
                       'ratio_d1': ex['ratio_prev'] if ex else None, 'near_d1': ex['near_prev'] if ex else None, 'next_d1': ex['next_prev'] if ex else None,
                       'next_d5': first['next_prev'] if (ne - dt.date.fromisoformat(first['date'])).days >= 6 else None}   # 만기 주간 첫날(금) 아침 값 = 5거래일 전 마감
        # 이번 만기의 5거래일 전 마감 차월물 미결제(이월 물량 기준)와 만기 전 5거래일의 근월·차월 미결제 — KRX 공개 API(인증키 방식, 로그인 아님) 선물 일별.
        #   D 일 자료는 D+1 아침에 열린다. 받지 못하면 '확인 불가'로 둔다. 한 번 다 받은 만기는 roll_cycles.json 에 둔 값을 다시 쓴다(매 실행 다시 묻지 않기).
        #   만기일 자체 행(다음 날 아침 공개)은 차월물 마감 미결제의 KRX 확정값 — 만기 월물 미결제는 정산으로 0 이라 쓰지 않는다.
        cyc_fp = R / 'data' / 'roll_cycles.json'
        try: cyc = json.load(open(cyc_fp, encoding='utf-8')) if cyc_fp.exists() else {}
        except Exception as e: cyc = {}; notes.append(f'선물 롤오버: 지난 만기 기록 읽기 실패 {e!r}')
        if cur:
            old = cyc.get(cur['exp']) or {}; ne_d = dt.date.fromisoformat(cur['exp']); today_k = dt.datetime.now(KST).date()
            kdays, kexp, kat = old.get('krx_days') or [], old.get('krx_exp'), old.get('krx_at')
            pw = ne_d - dt.timedelta(days=1)
            while pw.weekday() >= 5: pw -= dt.timedelta(days=1)
            need_days = not (len(kdays) >= 5 and (kdays[-1]['date'] == f'{pw}' or (kat or '') > cur['exp']))
            need_exp = today_k > ne_d and not (kexp and kexp.get('next') is not None)
            if (need_days or need_exp) and os.environ.get('KRX_API_KEY'):
              try:
                import re, requests
                fi = lambda v: (lambda t: int(float(t)) if t not in ('', '-') else None)(str(v).replace(',', '').strip())
                def krx_day(d_):
                    js = requests.get('https://data-dbg.krx.co.kr/svc/apis/drv/fut_bydd_trd', params={'basDd': f'{d_:%Y%m%d}'},
                                      headers={'AUTH_KEY': os.environ['KRX_API_KEY'], 'User-Agent': 'Mozilla/5.0'}, timeout=40).json()
                    o_, spv = {}, None
                    for x in (js or {}).get('OutBlock_1') or []:
                        nm = str(x.get('ISU_NM', '')).strip()
                        m_ = re.fullmatch(r'코스피200 F (\d{6}) \(주간\)', nm)
                        if m_ and x.get('PROD_NM') == '코스피200 선물': o_[m_.group(1)] = fi(x.get('ACC_OPNINT_QTY'))
                        elif 'SP' in nm and cur['ym'][2:] in nm.replace('-', '') and (cur['next'] or '')[2:] in nm.replace('-', '') and '(주간)' in nm: spv = fi(x.get('ACC_TRDVOL'))
                    return {'near': o_.get(cur['ym']), 'next': o_.get(cur['next']), 'sp_vol': spv} if o_ else None
                if need_days:
                    kd = {}
                    for back in range(1, 13):
                        d_ = ne_d - dt.timedelta(days=back)
                        if d_.weekday() >= 5: continue
                        try: v_ = krx_day(d_)
                        except Exception: continue
                        if v_: kd[f'{d_}'] = v_
                        if len(kd) >= 5: break
                    if kd: kdays = [dict(date=d, **kd[d]) for d in sorted(kd)]; kat = f'{today_k}'
                if need_exp:
                    try:
                        v_ = krx_day(ne_d)
                        if v_ and v_.get('next') is not None: kexp = dict(date=cur['exp'], **v_)
                    except Exception: pass
              except Exception as e: notes.append(f'선물 롤오버: KRX 공개 API 읽기 실패 {e!r} — 이월 물량 확인 불가')
            cur['krx_days'] = kdays
            if kexp: cur['krx_exp'] = kexp
            if len(kdays) >= 5 and cur.get('next_d5') is None and kdays[-5].get('next') is not None: cur['next_d5'] = kdays[-5]['next']; cur['d5_date'] = kdays[-5]['date']
            if not kdays: notes.append('선물 롤오버: KRX 공개 API 에서 만기 전 5거래일 미결제를 받지 못함 — 이월 물량 확인 불가')
            # 장 마감 기준(2026-12-10 사용자 요청 "장마감기준으로 다시 계산") — 만기일 기록이 근월물 최종 거래(15:20) 뒤까지 있으면 계산.
            #   근월물 최종 미결제 = 현금 정산 물량(KRX 일별은 0 으로 나오므로 장중 기록만 가능), 차월물 마감 = 15:45 마감 뒤 값 → 다음 날 아침 KRX 확정값이 열리면 그 값.
            #   롤오버율(장 마감) = 차월물 마감 ÷ (근월물 최종 + 차월물 마감) · 이월 비율(만기일 마감) = 차월물 마감 ÷ 만기 전날 마감 두 월물 합(지난 만기와 견주는 값).
            ex = next((x for x in cur['days'] if x['date'] == cur['exp']), None)
            if ex and ex.get('near') is not None and ex['asof'] >= '15:21':
                nf = ex['near']; n1, x1, x5 = cur.get('near_d1'), cur.get('next_d1'), cur.get('next_d5')
                xc, xsrc, xat, xrt = (ex['next'], '한국투자 장중 조회 마지막 값', ex.get('next_fix'), None) if ex['asof'] >= '15:45' and ex.get('next') is not None else (None, None, None, None)
                ke = cur.get('krx_exp') or {}
                if ke.get('next') is not None: xrt, xc, xsrc, xat = xc, ke['next'], 'KRX 확정(다음 날 아침 공개)', None
                spd = ke['sp_vol'] if ke.get('sp_vol') is not None else ex.get('sp_vol')
                kdl = [k for k in kdays if k['date'] < cur['exp']]
                cur['close'] = {'near_final': nf, 'near_at': ex.get('near_fix'), 'near_chg': (nf - n1) if n1 is not None else None,
                                'next_close': xc, 'next_at': xat, 'next_src': xsrc, 'next_close_rt': xrt,
                                'next_chg': (xc - x1) if (xc is not None and x1 is not None) else None,
                                'ratio': round(100 * xc / (nf + xc), 3) if (xc is not None and nf + xc) else None,
                                'carry': round(100 * xc / (n1 + x1), 3) if (xc is not None and n1 and x1 is not None) else None,
                                'rolled': (xc - x5) if (xc is not None and x5 is not None) else None,
                                'sp_day': spd, 'sp_week': (sum(k.get('sp_vol') or 0 for k in kdl) + (spd or 0)) if kdl else None, 'sp_n': len(kdl) + 1}
        # 지난 만기도 남긴다 — 장중 기록으로 계산한 만기는 KRX 월물별 과거 파일에 없을 수 있어 money/data/roll_cycles.json 에 쌓는다(워크플로가 커밋)
        try:
            if cur and cur.get('ratio_d1') is not None:
                cl = cur.get('close') or {}; r1 = lambda v: round(v, 1) if v is not None else None
                cyc[cur['exp']] = {'exp': cur['exp'], 'ym': cur['ym'], 'next': cur['next'], 'near_d1': cur['near_d1'], 'next_d1': cur['next_d1'], 'ratio': cur['ratio_d1'],
                                   'next_d5': cur.get('next_d5'), 'next_d': cl.get('next_close'), 'rolled': cl.get('rolled'),
                                   'carry': r1(cl.get('carry')), 'ratio_close': r1(cl.get('ratio')), 'near_final': cl.get('near_final'), 'close': cl or None,
                                   'krx_days': cur.get('krx_days'), 'krx_exp': cur.get('krx_exp'), 'krx_at': kat, 'src': '장중 기록'}
                with open(cyc_fp, 'w', encoding='utf-8') as fo: json.dump(cyc, fo, ensure_ascii=False, indent=1)
            known = {h['exp'] for h in hist}
            for e_ in sorted(cyc):
                if e_ not in known and e_ != (cur or {}).get('exp'):
                    hist.append({k_: cyc[e_].get(k_) for k_ in ('exp', 'ym', 'next', 'near_d1', 'next_d1', 'ratio', 'next_d5', 'next_d', 'rolled', 'carry', 'ratio_close', 'near_final', 'src')})
            hist.sort(key=lambda h: h['exp'])
        except Exception as e: notes.append(f'선물 롤오버: 지난 만기 기록 저장 실패 {e!r}')
        rr = [h['ratio'] for h in hist]; cc = [h['carry'] for h in hist if h.get('carry') is not None]; rl = [h['rolled'] for h in hist if h.get('rolled') is not None]
        av = lambda a, k, dg=1: (round(sum(a[-k:]) / len(a[-k:]), dg) if dg else int(round(sum(a[-k:]) / len(a[-k:])))) if a else None
        roll = {'hist': hist[-40:], 'n': len(hist), 'avg4': av(rr, 4), 'avg12': av(rr, 12), 'cur': cur,
                'carry_avg4': av(cc, 4), 'carry_avg12': av(cc, 12), 'rolled_avg4': av(rl, 4, 0), 'rolled_avg12': av(rl, 12, 0),
                'src': 'KRX 월물별 일별 시세(2008년부터, 선물옵션 연구 자료) · 이번 만기는 한국투자 장중 조회(30초)'}
    except Exception as e: notes.append(f'선물 롤오버 계산 실패: {e!r}')

    # ---------------- 선물 월물 미결제 — 지금 쌓이는 월물(2026-12-10 사용자 요청 "3월물로 쌓이는 물량 추가 표시, 매번 물이 바뀔때마다 교체 표시")
    #   쌓이는 월물 = 만기 주간(근월물 만기 0~6일 전)에는 차월물(롤오버를 받는 월물), 그 밖에는 근월물. 만기 주간이 시작되거나 만기가 지나면 저절로 다음 월물로 바뀐다.
    #   만기일 15:45(차월물 마감) 뒤에는 만기 월물을 끝난 것으로 본다. 그래프는 앞 월물·쌓이는 월물·다음 월물 셋, 앞 만기 25거래일 전부터.
    #   날마다 마감 값: KRX 공개 API 선물 일별(D 일 자료는 D+1 아침 — money/data/fut_oi_daily.csv 에 쌓아 다시 묻지 않음) · 선물옵션 연구 자료 · 롤오버 칸이 받은 KRX 값.
    #   KRX 값이 아직 없는 날(오늘 등): 실시간 수집기(money/rt.py) 분 기록 oi_1~3 의 마지막 값, 만기 주간이면 롤오버 수집기 기록.
    #   만기 월물의 만기일 값은 KRX 가 0(정산)으로 적으므로 장중 기록의 최종 값(최종 거래 뒤 미결제)을 쓴다. 못 받은 날은 비워 둔다(추정 없음).
    oim = None
    try:
        import glob, os, re
        if str(TOP) not in sys.path: sys.path.insert(0, str(TOP))          # reach.bars(월물 표) — 저장소 맨 위에서 찾는다(sys 는 파일 맨 위에서 가져옴)
        from reach.bars import quarter_months, CONTRACTS
        nowk = dt.datetime.now(KST); tdy = nowk.date()
        try:
            HOLS = json.load(open(TOP / 'pkg' / 'holidays_kr.json', encoding='utf-8')).get('holidays') or []
            HOLS = {(h if isinstance(h, str) else h.get('date', '')) for h in HOLS}
        except Exception: HOLS = set()
        is_td = lambda d: d.weekday() < 5 and f'{d}' not in HOLS
        qs = quarter_months(tdy, 4)
        if qs and qs[0][1] == tdy and nowk.time() >= dt.time(15, 45): qs = qs[1:]
        roll_wk = (qs[0][1] - tdy).days <= 6
        subj, aft = (qs[1], qs[2]) if roll_wk else (qs[0], qs[1])
        prv = max((x for x in set(CONTRACTS) | set(quarter_months(tdy, 4)) if x[1] < subj[1]), key=lambda x: x[1])
        ymo = lambda x: f'{x[1]:%Y%m}'
        Y = [ymo(prv), ymo(subj), ymo(aft)]
        w0 = prv[1]; k_ = 0
        while k_ < 25:
            w0 -= dt.timedelta(days=1); k_ += 1 if is_td(w0) else 0
        fp_oi = R / 'data' / 'fut_oi_daily.csv'; OC = ['date', 'ym', 'oi', 'vol', 'close', 'src', 'avg']   # avg = 그날 주간 평균 체결가(거래대금 ÷ 거래량 ÷ 25만원, 2026-12-16 추가)
        fo = pd.read_csv(fp_oi, dtype={'date': str, 'ym': str, 'src': str}, keep_default_na=False, na_values=['']) if fp_oi.exists() else pd.DataFrame(columns=OC)
        fo['ym'] = fo['ym'].fillna('').astype(str)
        if 'avg' not in fo: fo['avg'] = np.nan
        full = set(fo.loc[fo['src'].isin(['KRX', '휴장']), 'date'])          # 하루 전체(모든 월물)를 받은 날
        have = set(zip(fo['date'], fo['ym'])); add = []
        fpd = TOP / '_deriv' / 'fut_roll_daily.csv.gz'                        # 선물옵션 연구 자료(KRX 월물별 일별)
        if fpd.exists():
            fr = pd.read_csv(fpd, dtype={'ym': str}); fr = fr[(fr['날짜'] >= f'{w0}') & fr['ym'].str[-2:].isin(['03', '06', '09', '12'])]
            for a in fr.itertuples():
                if (a.날짜, a.ym) not in have: add.append({'date': a.날짜, 'ym': a.ym, 'oi': a.oi, 'vol': a.vol, 'close': a.close, 'src': 'KRX'}); have.add((a.날짜, a.ym))
            full |= set(fr['날짜'])
        try: cyc2 = json.load(open(R / 'data' / 'roll_cycles.json', encoding='utf-8'))
        except Exception: cyc2 = {}
        for c_ in cyc2.values():                                                # 롤오버 칸이 받아 둔 KRX 만기 주간 값(근월·차월만)
            for kd_ in c_.get('krx_days') or []:
                for y_, v_ in ((c_.get('ym'), kd_.get('near')), (c_.get('next'), kd_.get('next'))):
                    if y_ and v_ is not None and (kd_['date'], y_) not in have and kd_['date'] >= f'{w0}':
                        add.append({'date': kd_['date'], 'ym': y_, 'oi': v_, 'vol': None, 'close': None, 'src': 'KRX 롤오버칸'}); have.add((kd_['date'], y_))
        noavg = set(fo.loc[(fo['src'] == 'KRX') & fo['ym'].isin(Y) & fo['avg'].isna() & (fo['date'] >= f'{w0}') & (pd.to_numeric(fo['vol'], errors='coerce') > 0), 'date'])   # 평균가가 없는 날은 한 번 다시 받는다
        need = []; d_ = w0
        while d_ < tdy:
            if is_td(d_) and (f'{d_}' not in full or f'{d_}' in noavg): need.append(d_)
            d_ += dt.timedelta(days=1)
        if need and os.environ.get('KRX_API_KEY'):
            import requests
            fi = lambda v: (lambda t: float(t) if t not in ('', '-') else None)(str(v).replace(',', '').strip())
            got_n = 0
            import time as _t
            for d_ in need[-40:]:
                _t.sleep(0.2)                                                   # 공개 API 를 몰아서 부르지 않게
                try:
                    js = requests.get('https://data-dbg.krx.co.kr/svc/apis/drv/fut_bydd_trd', params={'basDd': f'{d_:%Y%m%d}'},
                                      headers={'AUTH_KEY': os.environ['KRX_API_KEY'], 'User-Agent': 'Mozilla/5.0'}, timeout=40).json()
                except Exception: continue
                got = False
                for x in (js or {}).get('OutBlock_1') or []:
                    m_ = re.fullmatch(r'코스피200 F (\d{6}) \(주간\)', str(x.get('ISU_NM', '')).strip())
                    if m_ and x.get('PROD_NM') == '코스피200 선물':
                        add = [r_ for r_ in add if not (r_['date'] == f'{d_}' and r_['ym'] == m_.group(1))]
                        v1, a1 = fi(x.get('ACC_TRDVOL')), fi(x.get('ACC_TRDVAL'))
                        add.append({'date': f'{d_}', 'ym': m_.group(1), 'oi': fi(x.get('ACC_OPNINT_QTY')), 'vol': v1, 'close': fi(x.get('TDD_CLSPRC')), 'src': 'KRX',
                                    'avg': round(a1 / v1 / 250000, 2) if (v1 and a1) else None}); got = True
                if got: got_n += 1
                elif (tdy - d_).days >= 4: add.append({'date': f'{d_}', 'ym': '', 'oi': None, 'vol': None, 'close': None, 'src': '휴장'})   # 오래된 빈 날은 다시 묻지 않게
            if got_n == 0 and need: notes.append(f'선물 월물 미결제: KRX 공개 API 에서 {len(need)}일을 받지 못함(D 일 자료는 D+1 아침) — 그날 값은 장중 기록만')
        if add:
            fo = pd.concat([fo, pd.DataFrame(add, columns=OC)], ignore_index=True)
            fo['_r'] = fo['src'].map({'KRX': 0, '휴장': 1}).fillna(2); fo['_a'] = fo['avg'].isna().astype(int)
            fo = fo.sort_values(['date', 'ym', '_r', '_a'], kind='stable').drop_duplicates(['date', 'ym'], keep='first').drop(columns=['_r', '_a'])   # KRX 일별이 롤오버칸 값보다, 평균가 있는 줄이 없는 줄보다 앞선다
            fo = fo[fo['date'] >= f'{tdy - dt.timedelta(days=400)}'].sort_values(['date', 'ym'])
            fo.to_csv(fp_oi, index=False, columns=OC)
        kv = {(a.date, a.ym): a.oi for a in fo.itertuples() if a.ym and a.oi == a.oi}
        kav = {(a.date, a.ym): (float(a.avg), int(float(a.vol))) for a in fo.itertuples() if a.ym and a.src == 'KRX' and a.avg == a.avg and a.vol == a.vol and float(a.vol) > 0}
        live = {}                                                               # (날짜, 월물) → (미결제, '장중 HH:MM')
        for fp in sorted(glob.glob(str(TOP / '_flow' / 'flow' / '*' / '*_money.csv'))):
            dd = os.path.basename(fp)[:10]
            if dd < f'{w0}': continue
            x = pd.read_csv(fp)
            if 'oi_1' not in x: continue
            qm = [f'{e:%Y%m}' for c, e in quarter_months(dt.date.fromisoformat(dd), 3)]
            for i, col in enumerate(('oi_1', 'oi_2', 'oi_3')):
                s = x[col].dropna() if col in x else []
                if len(s): live[(dd, qm[i])] = (float(s.iloc[-1]), str(x.loc[s.index[-1], 'ts'])[:5])
        for fp in sorted(glob.glob(str(TOP / '_flow' / 'flow' / 'roll' / '*.csv'))):
            dd = os.path.basename(fp)[:10]
            if dd < f'{w0}': continue
            x = pd.read_csv(fp, dtype=str).fillna(''); x = x[(x['near_oi'] != '') & (x['next_oi'] != '')]
            if x.empty: continue
            qm = [f'{e:%Y%m}' for c, e in quarter_months(dt.date.fromisoformat(dd), 2)]; a1 = x.iloc[-1]
            for y_, v_ in ((qm[0], a1['near_oi']), (qm[1], a1['next_oi'])):
                if (dd, y_) not in live or live[(dd, y_)][1] <= a1['ts'][:5]: live[(dd, y_)] = (float(v_), a1['ts'][:5])
        vals = {}
        exp_of = {f'{e:%Y%m}': f'{e}' for c, e in set(CONTRACTS) | set(quarter_months(tdy, 4))}
        for (dd, y_), v_ in kv.items():
            if y_ in Y and dd >= f'{w0}' and not (v_ == 0 and exp_of.get(y_) == dd): vals[(dd, y_)] = (v_, 'KRX')
        for (dd, y_), (v_, t_) in live.items():
            if y_ in Y and (dd, y_) not in vals: vals[(dd, y_)] = (v_, '장중 ' + t_)
        dates = sorted({dd for dd, _ in vals})
        if dates:
            cp = cyc2.get(f'{prv[1]}') or {}; kdp = [k for k in (cp.get('krx_days') or []) if k['date'] < f'{prv[1]}']
            bse = vals.get((f'{prv[1]}', Y[1]))
            oim = {'subject': {'ym': Y[1], 'exp': f'{subj[1]}', 'code': subj[0]}, 'prev': {'ym': Y[0], 'exp': f'{prv[1]}', 'code': prv[0]},
                   'next': {'ym': Y[2], 'exp': f'{aft[1]}', 'code': aft[0]}, 'roll_week': roll_wk, 'dates': dates,
                   'oi': {y_: [vals.get((dd, y_), (None, ''))[0] for dd in dates] for y_ in Y},
                   'src': [vals.get((dd, Y[1]), (None, ''))[1] for dd in dates],
                   'avg': {y_: [kav.get((dd, y_), (None, None))[0] for dd in dates] for y_ in Y},     # 그날 주간 평균 체결가(KRX) — 2026-12-16 사용자 요청 "평균값을 낼 수 있는 선물 칸에 전부 표시"
                   'vol': {y_: [kav.get((dd, y_), (None, None))[1] for dd in dates] for y_ in Y},
                   'base': {'date': f'{prv[1]}', 'oi': bse[0], 'src': bse[1]} if (bse and prv[1] <= tdy) else None,
                   'rolled': cp.get('rolled'), 'rolled_from': {'date': kdp[-5]['date'], 'oi': cp.get('next_d5')} if (len(kdp) >= 5 and cp.get('next_d5') is not None) else None,
                   'krx_last': max((dd for (dd, y_) in kv if y_ in Y), default=None),
                   'src_note': 'KRX 공개 자료(선물 일별, 다음 날 아침 확정) · 오늘·KRX 미공개 날은 한국투자 장중 조회(30초)의 마지막 값'}
            # 투자자별(2026-12-10 사용자 요청 "투자자별로"): 월물별 투자자 자료가 공개되지 않아 쌓이는 월물의 투자자별 미결제(보유 물량)는 확인 불가.
            #   대신 코스피200 선물 전체(모든 월물)의 투자자별 순매수(계약 — 실시간 수집기 하루 마지막 값)를 마지막 만기 다음 거래일부터 이어 더한다.
            #   만기 뒤에는 거래 대부분이 새 근월물이라 그 월물에 어느 쪽이 쌓는지 가늠할 수 있다(그날 근월물 거래량 비중을 함께 적음).
            #   만기 주간 값은 따로 — 롤오버(근월 매도+차월 매수)는 순매수에서 서로 지워진다. 순매수 누적은 포지션 변화(매수−매도)이지 미결제가 아니다.
            def _oim_inv():                                                     # (이름이 main 의 다른 값을 덮지 않게 함수 안에서 계산)
                allq = sorted(set(CONTRACTS) | set(quarter_months(tdy, 4)), key=lambda x: x[1])
                done = [e for c, e in allq if e < tdy or (e == tdy and nowk.time() >= dt.time(15, 45))]
                lx = max(done) if done else None; st = None
                if lx:
                    st = lx + dt.timedelta(days=1)
                    while not is_td(st): st += dt.timedelta(days=1)
                fym = next((f'{e:%Y%m}' for c, e in allq if lx and e > lx), None)
                RD = rt_daily or {'dates': [], 'cols': {}}; nd = len(RD['dates'])
                GC = {'외국인': 'fut_f_ct', '기관 합계': 'fut_i_ct', '개인': 'fut_p_ct'}
                pick = lambda lo, hi: [i for i, dd in enumerate(RD['dates']) if lo <= dd <= hi]
                col = lambda c, ii: [(RD['cols'].get(c) or [None] * nd)[i] for i in ii]
                ix = pick(f'{st}', '9999') if st else []
                cp2 = cyc2.get(f'{lx}') or {}; kd2 = [k for k in (cp2.get('krx_days') or []) if k['date'] < f'{lx}']
                rw_from = kd2[-5]['date'] if len(kd2) >= 5 else None
                iw = pick(rw_from, f'{lx}') if rw_from else []
                shr = None
                vd = fo[(fo['date'] >= f'{st}') & (fo['src'] == 'KRX')] if st else fo.iloc[0:0]
                if len(vd):
                    dd = vd['date'].max(); v_ = vd[vd['date'] == dd]; tot = pd.to_numeric(v_['vol'], errors='coerce').sum()
                    fv = pd.to_numeric(v_.loc[v_['ym'] == fym, 'vol'], errors='coerce').sum()
                    if tot: shr = {'date': dd, 'pct': round(100 * fv / tot, 1), 'ym': fym}
                return {'start': f'{st}' if st else None, 'front_ym': fym, 'last_exp': f'{lx}' if lx else None, 'groups': list(GC),
                              'days': [RD['dates'][i] for i in ix], 'net': {g: col(c, ix) for g, c in GC.items()},
                              'rw': {'from': rw_from, 'to': f'{lx}', 'days': [RD['dates'][i] for i in iw], 'net': {g: col(c, iw) for g, c in GC.items()}} if iw else None,
                              'share': shr, 'src': '한국투자 시장별 투자자매매동향(코스피200 선물 전체, 실시간 수집기의 하루 마지막 값)'}
            try: oim['inv'] = _oim_inv()
            except Exception as e: notes.append(f'쌓이는 월물 투자자별 계산 실패: {e!r}')
    except Exception as e: notes.append(f'선물 월물 미결제 계산 실패: {e!r}')

    # ---------------- 그래프용 시계열
    ser = {'dates': list(D), 'kospi': arr(mc['kospi']), 'kosdaq': arr(mc['kosdaq']) if 'kosdaq' in mc else None,
           'mcap_kospi': arr(mc['kospi_mcap_jo'], 0), 'mcap_kosdaq': arr(mc['kosdaq_mcap_jo'], 0) if 'kosdaq_mcap_jo' in mc else None,
           'net': {mk: {g: arr(G[mk][g], 3) for g in GROUPS} for mk in G},
           'kof': {k: arr(kof[k], 2) for k in kof if k not in ('deposit_nv', 'credit_nv')},
           'fore': {k: arr(fore[k], 2) for k in fore}}

    # ---------------- 채점(2026-12-14 업그레이드 U-1211-12): 외국인·기관 순매수 방향 → 다음 거래일 방향·시가 갭, 걷기 전진 기준선 대비 — money/score.py
    try:
        sys.path.insert(0, str(R)); import score as _score
        sc = _score.build(G['kospi'], TOP / 'data' / 'idx_ohlc.csv')
    except Exception as e:
        sc = {'grade': '확인 불가', 'error': repr(e)[:200]}; notes.append(f'채점 계산 실패: {e!r}'[:200])

    try: roll_px = roll_prices(notes)
    except Exception as e: roll_px = None; notes.append(f'선물 롤오버 평균가 계산 실패: {e!r}'[:160])
    try: fut_px = fut_inv_days(notes)
    except Exception as e: fut_px = None; notes.append(f'선물 투자자별 평균가 계산 실패: {e!r}'[:160])
    out = {'ok': True, 'built': dt.datetime.now(KST).isoformat(timespec='seconds'), 'asof': {'market': D.max(), 'flows': last, 'kofia': lastv(kof['deposit'])[0] if 'deposit' in kof else None,
                                                                                          'funds': fu['date'].max() if len(fu) else None, 'foreign': lastv(fore['ratio'])[0] if 'ratio' in fore else None},
           'tiles': tiles, 'ratios': ratios, 'holdings': hold, 'flows': flows, 'groups': list(GROUPS), 'main': MAIN,
           'impact': rows, 'now': now[:12], 'drive': drive, 'series': ser, 'status': st, 'notes': notes, 'nxt_inv': nxt_inv, 'rt_daily': rt_daily, 'min_days': min_days, 'usx_ov': usx_ov, 'roll': roll, 'roll_px': roll_px, 'fut_px': fut_px, 'oim': oim, 'kofia_got': kofia_meta.get('fetched_at_pc'),
           'method': {'look': LOOK, 'minp': MINP, 'first': D.min(), 'days': len(D)}, 'score': sc}
    txt = json.dumps(out, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    p = OUT / 'money.json'
    try:
        old = json.load(open(p, encoding='utf-8')); old.pop('built', None); new = json.loads(txt); new.pop('built', None)
        if old == new and '--force' not in sys.argv: print('값이 같아 다시 쓰지 않음'); return
    except Exception: pass
    p.write_text(txt, encoding='utf-8')
    print(f'money.json {len(txt) / 1024:.0f}KB · 영향 분석 {len(rows)}줄 · 지금 자리 {len(now)}건 · 참고 {notes}')


if __name__ == '__main__':
    main()

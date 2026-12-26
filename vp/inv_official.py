#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""매물대 — 외국인 평단 검증·보유 물량 평단에 쓰는 공식 자료 (2026-12-26 사용자 요청 "외국인 평단이 정확한지 검증해")

사용자 선택(2026-12-26): 대상 전부(코스피·선물·10종목) · 대조 4가지(계산 재현·공식 순매수 금액·실제 보유 주식 수·증권사식 기간 평단)
  · 허용 오차 0.2% · 고칠 방향 '보유 물량 평단' · 대시보드 검증 칸 + 답변.

쓰는 곳: vp-data 가지(--vd) daily/
  kinv_{code}.csv   한국투자 종목별 투자자매매동향(일별) FHPTJ04160001 — 응답 칸 전부(투자자별 순매수·매수·매도 수량·금액, 시·고·저·종·거래량·거래대금)
  fhold_{code}.csv  네이버 증권 모바일 trend — 외국인 보유율(%)·외국인 순매수(주)·종가
  shares_{code}.csv KRX 공매도 잔고 파일(main data/short/balance + short-history 가지)에 같이 실린 상장주식수·시가총액
  kinv_kospi.csv    한국투자 시장별 투자자매매동향(일별) FHPTJ04040000 코스피(KSP/0001) — 응답 칸 전부
  kospi_fhold.csv   main data/통합_원자료.xlsx '참고_공개수집_2024.10~' — 코스피 외국인 보유 비중·보유 시총·시가총액(KRX 공개 수집)
  inv_official.json 받은 줄 수·처음·마지막 날·호출 수·응답 칸 이름
받지 못한 값은 비운다(추정으로 채우지 않음). 주문·로그인 없음. 비밀값은 환경변수로만 읽고 찍지 않는다.
한국투자 조회는 워크플로가 장 마감 뒤(15:40~07:30)·주말에만 --kis 를 넣는다. 간격 0.35초(초당 3건 이하 — 다른 수집과 한도를 나눔).
  python vp/inv_official.py --vd _vd [--kis] [--backfill] [--sh _sh] [--since 20160601]
"""
import argparse, csv, glob, gzip, json, os, sys, time
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
from collect import log, now, fnum, http, get, is_tday  # noqa: E402  (같은 판의 도구 그대로)

Q = '/uapi/domestic-stock/v1/quotations/'
ST = {'calls': 0, 'notes': [], 'files': {}, 'fields': {}}


def d8(d): return d.strftime('%Y%m%d')
def p8(s): return datetime.strptime(str(s)[:8].replace('-', ''), '%Y%m%d').date()
def iso(s): s = str(s).replace('-', ''); return f'{s[:4]}-{s[4:6]}-{s[6:8]}'


def load_tab(path):
    R = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8-sig', newline='') as f:
            for r in csv.DictReader(f):
                if r.get('date'): R[r['date']] = {k: v for k, v in r.items() if k != 'date' and v not in ('', None)}
    return R


def save_tab(path, R, first=()):
    cols = list(first)
    for r in R.values():
        for c in r:
            if c not in cols: cols.append(c)
    os.makedirs(os.path.dirname(path), exist_ok=True); tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f); w.writerow(['date'] + cols)
        for d in sorted(R): w.writerow([d] + ['' if R[d].get(c) is None else R[d].get(c) for c in cols])
    os.replace(tmp, path)
    ds = sorted(R); ST['files'][os.path.basename(path)] = {'rows': len(R), 'first': ds[0] if ds else None, 'last': ds[-1] if ds else None}


def final_ok(d_iso, hm=1800):
    """오늘 줄은 확정 시각(투자자별 자료는 18시) 뒤에만 넣는다 — 장중 부분 값이 확정치처럼 보이지 않게"""
    n = now()
    return d_iso < n.date().isoformat() or (n.hour * 100 + n.minute) >= hm


# ───────────────────────── 한국투자 종목별 투자자 일별
def kis_stock(k, code, vd, since, backfill, max_calls=170):
    path = os.path.join(vd, 'daily', f'kinv_{code}.csv'); R = load_tab(path); have = sorted(R); today = now().date()
    segs = []
    if backfill:
        segs.append((today, have[-1] if have else iso(since)))
        if have and have[0] > iso(since): segs.append((p8(have[0]) - timedelta(days=1), iso(since)))
    else:
        segs.append((today, iso(d8(p8(have[-1]) - timedelta(days=12))) if have else iso(d8(today - timedelta(days=45)))))
    calls = 0; got = 0
    for hi, lo in segs:
        cur = hi
        while calls < max_calls:
            r = k.get(Q + 'investor-trade-by-stock-daily', 'FHPTJ04160001', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': d8(cur),
                                                                             'FID_ORG_ADJ_PRC': '', 'FID_ETC_CLS_CODE': ''}, tries=3)
            calls += 1; ST['calls'] += 1
            rows = [x for x in (r.get('output2') or []) if isinstance(x, dict) and x.get('stck_bsop_date') and fnum(x.get('stck_clpr'))]
            if not rows:
                if calls == 1: log(f'  {code} 투자자 일별: 첫 호출 줄 없음 — {str(getattr(k, "last_err", ""))[:100]}')
                break
            if code not in ST['fields']: ST['fields'][f'kinv_{code}'] = sorted(rows[0].keys())
            for x in rows:
                dd = iso(x['stck_bsop_date'])
                if not final_ok(dd): continue
                v = {kk: fnum(vv) for kk, vv in x.items() if kk != 'stck_bsop_date'}
                R.setdefault(dd, {}).update({kk: vv for kk, vv in v.items() if vv is not None}); got += 1
            mn = min(x['stck_bsop_date'] for x in rows)
            if iso(mn) <= lo: break
            nxt = p8(mn) - timedelta(days=1)
            if nxt >= cur: break
            cur = nxt
    save_tab(path, R, first=('stck_clpr', 'acml_vol', 'acml_tr_pbmn', 'frgn_ntby_qty', 'frgn_ntby_tr_pbmn'))
    log(f'  {code} 투자자 일별(한국투자): 호출 {calls} · 받은 줄 {got} · 모두 {len(R)}줄 {min(R) if R else None}~{max(R) if R else None}')


# ───────────────────────── 한국투자 시장별 투자자 일별(코스피·선물)
def kis_market(k, name, a, b, divs, vd, since, backfill, max_calls=420):
    path = os.path.join(vd, 'daily', f'kinv_{name}.csv'); R = load_tab(path); have = sorted(R); today = now().date()
    if backfill: lo = have[-1] if have else iso(since)
    else: lo = iso(d8(p8(have[-1]) - timedelta(days=12))) if have else iso(d8(today - timedelta(days=45)))
    hi = today
    if backfill and have and have[0] > iso(since):           # 앞쪽이 비었으면 가장 이른 날 앞에서부터
        hi_old = p8(have[0]) - timedelta(days=1)
    else: hi_old = None
    calls = 0; got = 0; div_ok = None

    def call(d1, d2, div):
        nonlocal calls
        r = k.get(Q + 'inquire-investor-daily-by-market', 'FHPTJ04040000', {'FID_COND_MRKT_DIV_CODE': div, 'FID_INPUT_ISCD': b, 'FID_INPUT_DATE_1': d8(d1),
                                                                            'FID_INPUT_ISCD_1': a, 'FID_INPUT_DATE_2': d8(d2), 'FID_INPUT_ISCD_2': b}, tries=3)
        calls += 1; ST['calls'] += 1
        rows = r.get('output') if isinstance(r.get('output'), list) else (r.get('output1') if isinstance(r.get('output1'), list) else [])
        return [x for x in rows if isinstance(x, dict) and x.get('stck_bsop_date')]

    for start, end in ([(hi, lo)] + ([(hi_old, iso(since))] if hi_old else [])):
        cur = start
        while calls < max_calls and iso(d8(cur)) >= end:
            rows = []
            for div in ([div_ok] if div_ok else divs):
                rows = call(cur, cur, div)                             # 기준일(DATE_1)까지 거슬러 300줄쯤 줌(2026-12-26 확인)
                if rows: div_ok = div; break
            if not rows:
                if calls <= len(divs): log(f'  {name} 시장별 투자자 일별: 줄 없음 — {str(getattr(k, "last_err", ""))[:100]}')
                # 하루치만 주는 조회일 수 있어 하루 앞으로 물려 한 번 더(휴일)
                cur = cur - timedelta(days=1)
                if calls > max_calls // 2 and not R: break
                continue
            if f'kinv_{name}' not in ST['fields']: ST['fields'][f'kinv_{name}'] = sorted(rows[0].keys())
            for x in rows:
                dd = iso(x['stck_bsop_date'])
                if not final_ok(dd): continue
                v = {kk: fnum(vv) for kk, vv in x.items() if kk != 'stck_bsop_date'}
                R.setdefault(dd, {}).update({kk: vv for kk, vv in v.items() if vv is not None}); got += 1
            mn = p8(min(x['stck_bsop_date'] for x in rows))
            nxt = mn - timedelta(days=1)
            if nxt >= cur: nxt = cur - timedelta(days=1)
            cur = nxt
    save_tab(path, R)
    log(f'  {name} 시장별 투자자 일별(한국투자, 구분 {div_ok}): 호출 {calls} · 받은 줄 {got} · 모두 {len(R)}줄 {min(R) if R else None}~{max(R) if R else None}')


# ───────────────────────── 네이버 외국인 보유율
def naver_hold(s, code, vd, since, backfill, max_pages=60):
    path = os.path.join(vd, 'daily', f'fhold_{code}.csv'); R = load_tab(path); have = sorted(R)
    stop_at = iso(since) if (backfill or not have) else have[-1]
    biz = ''; pages = 0; first = None; n = 0
    starts = [''] + ([d8(p8(have[0]) - timedelta(days=1))] if (backfill and have and have[0] > iso(since)) else [])
    for st0 in starts:
        biz = st0; first = None
        while pages < max_pages:
            r = get(s, f'https://m.stock.naver.com/api/stock/{code}/trend?pageSize=60' + (f'&bizdate={biz}' if biz else ''), tries=2, timeout=20,
                    headers={'Referer': 'https://m.stock.naver.com/', 'Accept': 'application/json'})
            pages += 1
            if r is None: break
            try:
                js = r.json(); rows = js if isinstance(js, list) else (js.get('result') or js.get('data') or [])
            except Exception: break
            if not rows: break
            for x in rows:
                d = str(x.get('bizdate') or '')[:8]
                if len(d) != 8: continue
                dd = iso(d)
                if not final_ok(dd, 2030): continue                  # 네이버 일별 투자자는 저녁에 확정(같은 판 규칙)
                rate = fnum(str(x.get('foreignerHoldRatio') or '').replace('%', ''))
                R.setdefault(dd, {}).update({kk: vv for kk, vv in {'hold_rate': rate, 'frg_net': fnum(x.get('foreignerPureBuyQuant')),
                                                                     'close_nv': fnum(x.get('closePrice'))}.items() if vv is not None}); n += 1
            f0 = min(str(x.get('bizdate') or '99999999')[:8] for x in rows)
            if f0 == first or iso(f0) <= stop_at: break
            first = f0; biz = d8(p8(f0) - timedelta(days=1)); time.sleep(0.3)
    save_tab(path, R, first=('hold_rate', 'frg_net', 'close_nv'))
    log(f'  {code} 외국인 보유율(네이버): {pages}쪽 · {n}줄 · 모두 {len(R)}줄 {min(R) if R else None}~{max(R) if R else None}')


# ───────────────────────── KRX 공매도 잔고 파일의 상장주식수·시가총액
def shares(codes, vd, dirs):
    R = {c: load_tab(os.path.join(vd, 'daily', f'shares_{c}.csv')) for c in codes}
    last = min((max(R[c]) if R[c] else '0000-00-00') for c in codes)
    files = {}
    for dd in dirs:
        for f in glob.glob(os.path.join(dd, 'data', 'short', 'balance', '*.csv.gz')):
            files.setdefault(os.path.basename(f)[:8], f)                  # 앞 목록(main)이 먼저
    todo = sorted(k for k in files if iso(k) > last); n = 0
    for k8 in todo:
        try:
            with gzip.open(files[k8], 'rt', encoding='utf-8') as f:
                for r in csv.DictReader(f):
                    c = r.get('code')
                    if c in R:
                        R[c][iso(k8)] = {kk: vv for kk, vv in {'list_shrs': fnum(r.get('list_shrs')), 'mktcap': fnum(r.get('mktcap'))}.items() if vv is not None}; n += 1
        except Exception as e: ST['notes'].append(f'잔고 파일 {k8} 못 읽음 {type(e).__name__}')
    for c in codes: save_tab(os.path.join(vd, 'daily', f'shares_{c}.csv'), R[c], first=('list_shrs', 'mktcap'))
    log(f'  상장주식수(KRX 잔고 파일): 새 파일 {len(todo)}개 · {n}줄')


# ───────────────────────── 코스피 외국인 보유(통합_원자료.xlsx)
def kospi_hold(vd):
    p = os.path.join(ROOT, 'data', '통합_원자료.xlsx')
    if not os.path.exists(p): log('  통합_원자료.xlsx 없음'); return
    try:
        import openpyxl, warnings; warnings.filterwarnings('ignore')
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        ws = next((w for w in wb.worksheets if w.title.startswith('참고_공개수집')), None)
        if ws is None: log('  공개수집 시트 없음'); return
        want = {'일자': 'date', '코스피(pt)': 'kospi', '코스피 외국인 보유 비중(%)': 'ratio', '코스피 외국인 보유 시총(억원)': 'cap_eok',
                '코스피 시가총액(억원)': 'mcap_eok', '코스피 외국인(억원)': 'frg_eok', '코스피 기타외국인(억원)': 'frg2_eok'}
        idx = None; R = {}
        for row in ws.iter_rows(values_only=True):
            if idx is None:
                if row and any(str(c).strip() == '일자' for c in row if c is not None):
                    idx = {want[str(c).strip()]: i for i, c in enumerate(row) if c is not None and str(c).strip() in want}
                continue
            dv = row[idx['date']] if idx.get('date') is not None and idx['date'] < len(row) else None
            if dv is None: continue
            ds = dv.date().isoformat() if hasattr(dv, 'date') else iso(str(dv).strip()[:10]) if len(str(dv).strip()) >= 8 else None
            if not ds or not ds[:4].isdigit(): continue
            R[ds] = {k2: fnum(row[i]) for k2, i in idx.items() if k2 != 'date' and i < len(row) and fnum(row[i]) is not None}
        R = {d: v for d, v in R.items() if v}
        save_tab(os.path.join(vd, 'daily', 'kospi_fhold.csv'), R, first=('kospi', 'ratio', 'cap_eok', 'mcap_eok', 'frg_eok', 'frg2_eok'))
        log(f'  코스피 외국인 보유(통합_원자료): {len(R)}줄 {min(R) if R else None}~{max(R) if R else None}')
    except Exception as e:
        log('  통합_원자료 읽기 실패', type(e).__name__, str(e)[:100]); ST['notes'].append(f'통합_원자료 실패 {type(e).__name__}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--vd', required=True); ap.add_argument('--sh', default='')
    ap.add_argument('--kis', action='store_true'); ap.add_argument('--backfill', action='store_true')
    ap.add_argument('--since', default='20160601'); ap.add_argument('--only', default='')
    a = ap.parse_args(); t0 = time.time()
    U = json.load(open(os.path.join(HERE, 'universe.json'), encoding='utf-8'))
    codes = [s['id'] for s in U['stocks']]
    if a.only: codes = [c for c in codes if c in a.only.split(',')]
    os.makedirs(os.path.join(a.vd, 'daily'), exist_ok=True)
    log(f'외국인 평단 공식 자료 — 대상 {len(codes)}종목 · 한국투자 {"켬" if a.kis else "끔"} · 처음부터 채우기 {"켬" if a.backfill else "끔"} · 시작 {a.since}')
    s = http()
    for c in codes: naver_hold(s, c, a.vd, a.since, a.backfill)
    shares(codes, a.vd, [ROOT] + ([a.sh] if a.sh else []))
    kospi_hold(a.vd)
    if a.kis:
        try:
            from reach.kis import KIS
            k = KIS(gap=0.35)
            if not k.ok(): log('  한국투자 키 없음 — 건너뜀'); k = None
        except Exception as e:
            log('  한국투자 도구 못 만듦', type(e).__name__); k = None
        if k:
            for c in codes: kis_stock(k, c, a.vd, a.since, a.backfill)
            kis_market(k, 'kospi', 'KSP', '0001', ['U'], a.vd, '20240901', a.backfill)      # 코스피 순매수 금액 두 출처 대조용(돈의 흐름 KRX 값 ↔ 한국투자)
            # 코스피200 선물(K2I/F001)은 이 조회로 줄이 오지 않음(2026-12-26 212번 시험) — 선물 단가 확인은 돈의 흐름 fut_inv_daily.csv 로
    ST['took_s'] = round(time.time() - t0, 1); ST['at'] = now().strftime('%Y-%m-%d %H:%M')
    json.dump(ST, open(os.path.join(a.vd, 'daily', 'inv_official.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    log(f'끝 · 한국투자 호출 {ST["calls"]} · {ST["took_s"]}초')


if __name__ == '__main__':
    main()

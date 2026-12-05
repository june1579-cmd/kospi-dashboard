# -*- coding: utf-8 -*-
"""선물옵션 KRX 로그인 자료를 로그인 없이 받을 수 있는지 시험(2026-12-05, 사용자 지시 "진행" — 업그레이드 U-1201-1 검토).

KRX 로그인은 하지 않는다. KRX 공개 API(인증키 방식, data-dbg.krx.co.kr)와 한국투자 API(조회만)만 부른다.
아무것도 저장하지 않고 로그만 남긴다. 결과 줄은 '@@ ' 로 시작하는 JSON 한 줄이다.
대조 기준: 같은 날(마지막 거래일)의 기존 KRX 로그인 자료(deriv-research 가지 deriv/data, 선물옵션 대시보드 19:17 수집분).
실행: reach-probe 워크플로, script = fosrc_probe.py (PROBE_DATE 로 대조 날짜를 바꿀 수 있음, 기본 20261204).
"""
import json
import os
import sys
import time
from datetime import date

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS, front_code, opt_board, opt_now, weekly_codes  # noqa: E402

DV = '_deriv/deriv/data'
D = os.environ.get('PROBE_DATE', '20261204')
DS = f'{D[:4]}-{D[4:6]}-{D[6:]}'
DSL = DS.replace('-', '/')
Q = '/uapi/domestic-stock/v1/quotations/'
QF = '/uapi/domestic-futureoption/v1/quotations/'
SUM = []


def say(tag, **kw):
    print('@@ ' + json.dumps(dict(tag=tag, **kw), ensure_ascii=False, default=str)[:6000], flush=True)


def verdict(item, src, ok, why):
    SUM.append(dict(item=item, src=src, ok=ok, why=why))
    say('판정', item=item, src=src, ok=ok, why=why)


def n_(v):
    try:
        s = str(v).replace(',', '').strip()
        return float(s) if s not in ('', '-', 'nan', 'None') else float('nan')
    except Exception:
        return float('nan')


def rd(f, **kw):
    p = os.path.join(DV, f)
    return pd.read_csv(p, dtype=str, low_memory=False, **kw) if os.path.exists(p) else None


def eq(a, b, tol):
    return (np.isnan(a) and np.isnan(b)) or (not np.isnan(a) and not np.isnan(b) and abs(a - b) <= tol)


# ------------------------------------------------------------------ 기존 KRX 로그인 자료
k200 = rd('k200_long.csv', encoding='utf-8-sig')
ff = rd('fut_front_daily.csv', encoding='utf-8-sig')
inv = rd('inv_daily.csv.gz')
pcr = rd('pcr_daily.csv', encoding='utf-8-sig')
ivd = rd('iv_daily.csv', encoding='utf-8-sig')
prog = rd('program_daily.csv.gz')
cx = rd('opt_chainx_daily.csv.gz')
cwt = rd('opt_chainwt_daily.csv.gz')
cwm = rd('opt_chainwm_daily.csv.gz')
say('기존 자료', 날짜=DS, 파일={nm: (None if df is None else len(df)) for nm, df in
                           (('k200', k200), ('front', ff), ('inv', inv), ('pcr', pcr), ('iv', ivd), ('program', prog), ('chainx', cx), ('chainwt', cwt), ('chainwm', cwm))})
cx12 = cx[cx['날짜'] == DS].copy() if cx is not None else pd.DataFrame()
for c in ('K', 'vol', 'oi', 'close'):
    if len(cx12): cx12[c] = cx12[c].map(n_)
SPOT = n_(k200.drop_duplicates('날짜', keep='last').set_index('날짜').loc[DS, '종가']) if k200 is not None and DS in set(k200['날짜']) else float('nan')
say('기초자산', 코스피200_종가=SPOT)

# ------------------------------------------------------------------ A. KRX 공개 API(인증키, 로그인 없음)
key = os.environ.get('KRX_API_KEY', '')
S = requests.Session()
S.headers.update({'AUTH_KEY': key, 'User-Agent': 'Mozilla/5.0'})
OPEN = {}


def kopen(path, d):
    try:
        r = S.get('https://data-dbg.krx.co.kr/svc/apis/' + path, params={'basDd': d}, timeout=40)
        try:
            js = r.json()
        except Exception:
            return dict(http=r.status_code, err='JSON 아님: ' + r.text[:160]), []
        rows = js.get('OutBlock_1') or []
        return dict(http=r.status_code, resp=js.get('respCode'), msg=str(js.get('respMsg') or '')[:120], n=len(rows)), rows
    except Exception as e:
        return dict(err=repr(e)[:160]), []


if not key:
    say('A 키', ok=False, note='KRX_API_KEY 없음 — KRX 공개 API 시험 건너뜀')
else:
    for path in ('idx/drvprod_dd_trd', 'idx/kospi_dd_trd', 'drv/fut_bydd_trd', 'drv/opt_bydd_trd'):
        for d in (D, '20200102'):
            info, rows = kopen(path, d)
            if rows:
                info['cols'] = list(rows[0].keys())
                for c in ('PROD_NM', 'IDX_NM', 'MKT_NM', 'RGHT_TP_NM'):
                    if c in rows[0]:
                        info[c] = sorted({str(x.get(c)) for x in rows})[:40]
                info['sample'] = rows[:2]
            if d == D:
                OPEN[path] = rows
            say(f'A {path} {d}', **info)
            time.sleep(0.4)
    # A-1 코스피200 지수
    try:
        rows = [x for x in OPEN.get('idx/kospi_dd_trd', []) if str(x.get('IDX_NM', '')).replace(' ', '') == '코스피200']
        if rows and k200 is not None:
            x = rows[0]; kk = k200.drop_duplicates('날짜', keep='last').set_index('날짜').loc[DS]
            pairs = {c: (n_(x.get(a)), n_(kk[b])) for c, a, b in (('시가', 'OPNPRC_IDX', '시가'), ('고가', 'HGPRC_IDX', '고가'), ('저가', 'LWPRC_IDX', '저가'), ('종가', 'CLSPRC_IDX', '종가'))}
            ok = all(eq(a, b, 0.006) for a, b in pairs.values())
            say('A-1 코스피200 지수 대조', 값=pairs, 같음=ok)
            verdict('코스피200 지수 일별', 'KRX 공개 API kospi_dd_trd', ok, f'{DS} 시가·고가·저가·종가 {"모두 같음" if ok else "다름"}')
        else:
            verdict('코스피200 지수 일별', 'KRX 공개 API kospi_dd_trd', False, '응답 없음(미승인이거나 경로 다름)')
    except Exception as e:
        say('A-1 오류', err=repr(e)[:200])
    # A-2 선물 근월물
    try:
        ym = front_code(date(int(D[:4]), int(D[4:6]), int(D[6:])))[1]
        rows = [x for x in OPEN.get('drv/fut_bydd_trd', []) if ym in str(x.get('ISU_NM', '')) and '코스피200' in str(x.get('ISU_NM', '')).replace(' ', '') and '미니' not in str(x.get('ISU_NM', ''))]
        if rows and ff is not None:
            say('A-2 선물 행', 행=rows[:4])
            fr = ff[ff['TRD_DD'].str.startswith(DSL) & ff['TRD_DD'].str.contains('주간') & ff['ISU_NM'].str.contains(ym)]
            if len(fr):
                f0 = fr.iloc[0]
                best = None
                for x in rows:
                    pairs = {c: (n_(x.get(c)), n_(f0[c])) for c in ('TDD_OPNPRC', 'TDD_HGPRC', 'TDD_LWPRC', 'TDD_CLSPRC', 'ACC_TRDVOL', 'ACC_OPNINT_QTY') if c in x and c in f0}
                    good = sum(eq(a, b, 0.006) for a, b in pairs.values())
                    if best is None or good > best[0]: best = (good, pairs, x.get('ISU_NM'), x.get('MKT_NM'))
                ok = best is not None and best[0] == len(best[1]) and len(best[1]) >= 5
                say('A-2 선물 근월물 대조', 이름=best[2], 시장=best[3], 값=best[1], 같음=ok)
                verdict('선물 근월물 일별(주간)', 'KRX 공개 API fut_bydd_trd', ok, f'{DS} {ym} 주간 시가~미결제 {best[0]}/{len(best[1])}칸 같음')
        else:
            verdict('선물 근월물 일별(주간)', 'KRX 공개 API fut_bydd_trd', False, '응답 없음(미승인이거나 경로 다름)')
    except Exception as e:
        say('A-2 오류', err=repr(e)[:200])
    # A-3 옵션 행사가별(월물·위클리)·풋콜 비율
    try:
        rows = OPEN.get('drv/opt_bydd_trd', [])
        if rows:
            o = pd.DataFrame(rows)
            say('A-3 옵션 이름 보기', 상품=sorted(o['PROD_NM'].astype(str).unique())[:40] if 'PROD_NM' in o else None, 이름=list(o['ISU_NM'].astype(str).head(6)) if 'ISU_NM' in o else None)
            nm = o['ISU_NM'].astype(str).str.replace(r'\s*\([^)]*\)\s*$', '', regex=True)
            night = o['ISU_NM'].astype(str).str.contains(r'\(야간\)')
            m = nm.str.extract(r'\s([CP])\s+(\d{6})\s+([\d.,]+)$')
            o = o.assign(cp=m[0], ym=m[1], K=pd.to_numeric(m[2].str.replace(',', ''), errors='coerce'), vol=o['ACC_TRDVOL'].map(n_), oi=o['ACC_OPNINT_QTY'].map(n_),
                         close=o['TDD_CLSPRC'].map(n_), iv=o['IMP_VOLT'].map(n_) if 'IMP_VOLT' in o else np.nan)
            mo = o[o['cp'].notna() & ~night & ~nm.str.contains('미니|위클리|코스닥')]
            j = cx12.merge(mo[['cp', 'ym', 'K', 'vol', 'oi', 'close']], on=['cp', 'ym', 'K'], how='left', suffixes=('', '_o'))
            hit = j['oi_o'].notna().sum()
            eq_oi = int((j['oi'] == j['oi_o']).sum()); eq_vol = int((j['vol'] == j['vol_o']).sum())
            say('A-3 월물 대조', 기존_행=len(cx12), 찾음=int(hit), 미결제_같음=eq_oi, 거래량_같음=eq_vol, 다른_보기=j[(j['oi'] != j['oi_o']) & j['oi_o'].notna()].head(5).to_dict('records'))
            verdict('옵션 행사가별(월물)', 'KRX 공개 API opt_bydd_trd', hit == len(cx12) and eq_oi == len(cx12) and eq_vol == len(cx12), f'{DS} {len(cx12)}행 중 찾음 {hit} · 미결제 같음 {eq_oi} · 거래량 같음 {eq_vol}')
            for lab, cw in (('목', cwt), ('월', cwm)):
                if cw is None: continue
                w = cw[cw['날짜'] == DS].copy()
                if not len(w): say(f'A-3 위클리({lab})', note='기존 자료에 그날 없음'); continue
                w['K'] = w['K'].map(n_); w['vol'] = w['vol'].map(n_); w['oi'] = w['oi'].map(n_); w['code'] = w['exp'].astype(str).str.extract(r'(\d{4}W\d)')[0]
                wo = o[~night & nm.str.contains('위클리')].copy()
                wo['cp2'] = nm[wo.index].str.extract(r'(?:^|\s)([CP])(?:\s|$)')[0]
                wo['K2'] = pd.to_numeric(nm[wo.index].str.extract(r'(\d[\d,]*(?:\.\d+)?)\s*$')[0].str.replace(',', ''), errors='coerce')
                wo['code'] = nm[wo.index].str.extract(r'(\d{4}W\d)')[0]
                wo['M'] = nm[wo.index].str.contains(r'위클리M|위클리\(월\)|월요일')
                wo = wo[wo['M'] == (lab == '월')]                                   # 목·월 위클리는 만기 표기(예 2612W1)가 겹칠 수 있어 따로 맞춘다
                jj = w.merge(wo[['cp2', 'code', 'K2', 'vol', 'oi']].rename(columns={'cp2': 'cp', 'K2': 'K'}), on=['cp', 'code', 'K'], how='left', suffixes=('', '_o'))
                h2 = int(jj['oi_o'].notna().sum()); e2 = int((jj['oi'] == jj['oi_o']).sum()); v2 = int((jj['vol'] == jj['vol_o']).sum())
                say(f'A-3 위클리({lab}) 대조', 기존_행=len(w), 찾음=h2, 미결제_같음=e2, 거래량_같음=v2, 위클리_이름=list(nm[wo.index].head(4)))
                verdict(f'옵션 행사가별(위클리 {lab})', 'KRX 공개 API opt_bydd_trd', h2 == len(w) and e2 == len(w) and v2 == len(w), f'{DS} {len(w)}행 중 찾음 {h2} · 미결제 같음 {e2} · 거래량 같음 {v2}')
            if pcr is not None:
                p0 = pcr[pcr['TRD_DD'].str.startswith(DSL)]
                if len(p0):
                    pv, cv = n_(p0.iloc[0]['PVOL']), n_(p0.iloc[0]['CVOL'])
                    full = o[o['cp'].notna() & ~night & ~nm.str.contains('미니|위클리|코스닥')]
                    mp, mc = full.loc[full.cp == 'P', 'vol'].sum(), full.loc[full.cp == 'C', 'vol'].sum()
                    say('A-3 풋콜 비율', KRX_PVOL=pv, KRX_CVOL=cv, 공개API_월물_P=mp, 공개API_월물_C=mc, 비율=round(mp / mc, 2) if mc else None, KRX_비율=p0.iloc[0]['PCRATIO'])
                    verdict('풋콜 비율(KRX 공표)', 'KRX 공개 API opt_bydd_trd 로 계산', eq(mp, pv, 0) and eq(mc, cv, 0), f'월물 풋 {mp:,.0f}/콜 {mc:,.0f} — KRX {pv:,.0f}/{cv:,.0f}')
            if 'IMP_VOLT' in o and ivd is not None:
                v0 = ivd[ivd['BAS_DD'].str.startswith(DSL)]
                fm = mo[mo['ym'] == mo['ym'].min()]
                atm = fm.iloc[(fm['K'] - SPOT).abs().argsort()[:2]] if len(fm) and not np.isnan(SPOT) else fm.head(0)
                say('A-3 내재변동성', KRX_대표=v0.iloc[0]['REP_IMP_VOLT'] if len(v0) else None, KRX_콜평균=v0.iloc[0]['CALL_AVG_IMP_VOLT'] if len(v0) else None,
                    KRX_풋평균=v0.iloc[0]['PUT_AVG_IMP_VOLT'] if len(v0) else None, 등가격_행=atm[['cp', 'K', 'iv']].to_dict('records'))
        else:
            verdict('옵션 행사가별(월물)', 'KRX 공개 API opt_bydd_trd', False, '응답 없음(미승인이거나 경로 다름)')
    except Exception as e:
        say('A-3 오류', err=repr(e)[:300])

# ------------------------------------------------------------------ B. 한국투자 API(조회만)
k = KIS(gap=0.2)
if not k.ok():
    say('B 키', ok=False, note='한국투자 키 없음')
    sys.exit(0)

# B-1 코스피200 지수 일별
try:
    r = k.get(Q + 'inquire-daily-indexchartprice', 'FHKUP03500100', {'FID_COND_MRKT_DIV_CODE': 'U', 'FID_INPUT_ISCD': '2001', 'FID_INPUT_DATE_1': '20261101', 'FID_INPUT_DATE_2': D, 'FID_PERIOD_DIV_CODE': 'D'})
    rows = [x for x in (r.get('output2') or []) if x.get('stck_bsop_date')]
    kk = k200.drop_duplicates('날짜', keep='last').set_index('날짜')
    m = e = 0; bad = []
    for x in rows:
        d = x['stck_bsop_date']; d = f'{d[:4]}-{d[4:6]}-{d[6:]}'
        if d not in kk.index: continue
        m += 1
        pairs = [(n_(x.get('bstp_nmix_' + a)), n_(kk.loc[d, b])) for a, b in (('oprc', '시가'), ('hgpr', '고가'), ('lwpr', '저가'), ('prpr', '종가'))]
        if all(eq(a, b, 0.006) for a, b in pairs): e += 1
        elif len(bad) < 3: bad.append((d, pairs))
    say('B-1 코스피200 지수 일별', 응답=f"{r.get('rt_cd')} {str(r.get('msg1', ''))[:40]}", 줄=len(rows), 겹친_날=m, 같은_날=e, 다른_보기=bad)
    verdict('코스피200 지수 일별', '한국투자 FHKUP03500100', m > 0 and e == m, f'11/01~{DS} 겹친 {m}일 중 시가·고가·저가·종가 같은 날 {e}')
except Exception as ex:
    say('B-1 오류', err=repr(ex)[:200])

# B-2 선물 근월물 일별(주간)
try:
    code, ym = front_code(date(int(D[:4]), int(D[4:6]), int(D[6:])))
    r = k.get(QF + 'inquire-daily-fuopchartprice', 'FHKIF03020100', {'FID_COND_MRKT_DIV_CODE': 'F', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': '20261101', 'FID_INPUT_DATE_2': D, 'FID_PERIOD_DIV_CODE': 'D'})
    rows = [x for x in (r.get('output2') or []) if x.get('stck_bsop_date')]
    o1 = r.get('output1') or {}
    if isinstance(o1, list): o1 = o1[0] if o1 else {}
    fr = ff[ff['TRD_DD'].str.contains('주간') & ff['ISU_NM'].str.contains(ym)].copy()
    fr['d'] = fr['TRD_DD'].str[:10].str.replace('/', '-'); fr = fr.drop_duplicates('d', keep='last').set_index('d')
    m = e = ev = 0; bad = []; ratio = []
    for x in rows:
        d = x['stck_bsop_date']; d = f'{d[:4]}-{d[4:6]}-{d[6:]}'
        if d not in fr.index: continue
        m += 1; f0 = fr.loc[d]
        pairs = [(n_(x.get('futs_' + a)), n_(f0[b])) for a, b in (('oprc', 'TDD_OPNPRC'), ('hgpr', 'TDD_HGPRC'), ('lwpr', 'TDD_LWPRC'), ('prpr', 'TDD_CLSPRC'))]
        if all(eq(a, b, 0.006) for a, b in pairs): e += 1
        elif len(bad) < 3: bad.append((d, pairs))
        if eq(n_(x.get('acml_vol')), n_(f0['ACC_TRDVOL']), 0): ev += 1
        tv, kv = n_(x.get('acml_tr_pbmn')), n_(f0['ACC_TRDVAL'])
        if tv and not np.isnan(tv): ratio.append(round(kv / tv, 3))
    say('B-2 선물 근월물 일별', 코드=code, 응답=f"{r.get('rt_cd')} {str(r.get('msg1', ''))[:40]}", 줄=len(rows), 칸=list(rows[0].keys()) if rows else None, 앞칸=list(o1.keys())[:60],
        겹친_날=m, 시고저종_같은_날=e, 거래량_같은_날=ev, 거래대금_비율=sorted(set(ratio))[:5], 다른_보기=bad, 미결제_앞칸=o1.get('hts_otst_stpl_qty'))
    verdict('선물 근월물 일별(주간)', '한국투자 FHKIF03020100', m > 0 and e == m and ev == m, f'11/01~{DS} 겹친 {m}일 중 시·고·저·종 같은 날 {e} · 거래량 같은 날 {ev} (미결제는 일봉에 없음 → 그날 현재가 응답으로 받음)')
except Exception as ex:
    say('B-2 오류', err=repr(ex)[:200])

# B-3 선물 투자자별 순매수(정규장)
try:
    r = k.get(Q + 'inquire-investor-time-by-market', 'FHPTJ04030000', {'FID_INPUT_ISCD': 'K2I', 'FID_INPUT_ISCD_2': 'F001'})
    o = r.get('output') or {}
    if isinstance(o, list): o = o[0] if o else {}
    say('B-3 투자자(시세) K2I/F001 전체 칸', 응답=f"{r.get('rt_cd')} {str(r.get('msg1', ''))[:40]}", 값=o)
    g = inv[inv['TRD_DD'].str.startswith(DSL) & (inv['상품'] == 'FUK2I') & (inv['권리'] == 'ALL') & (inv['장구분'] == '정규')]
    det = g[g['상세'] == 'Y']; tot = g[g['상세'] != 'Y']
    if len(det) and len(tot):
        a = det.iloc[0]; b = tot.iloc[0]
        mp = [('외국인', 'frgn_ntby_tr_pbmn', a['A11']), ('개인', 'prsn_ntby_tr_pbmn', a['A09']), ('기관계', 'orgn_ntby_tr_pbmn', b['A07']), ('금융투자', 'scrt_ntby_tr_pbmn', a['A01']),
              ('보험', 'insu_ntby_tr_pbmn', a['A02']), ('투신', 'ivtr_ntby_tr_pbmn', a['A03']), ('사모', 'pe_fund_ntby_tr_pbmn', a['A04']), ('은행', 'bank_ntby_tr_pbmn', a['A05']),
              ('기타금융', 'mrbn_ntby_tr_pbmn', a['A06']), ('기타법인', 'etc_corp_ntby_tr_pbmn', a['A08'])]
        rows = [(nm, n_(o.get(kk)), round(n_(v) / 1e6, 1) if not np.isnan(n_(v)) else None) for nm, kk, v in mp]
        good = sum(1 for _, x, y in rows if y is not None and not np.isnan(x) and abs(x - y) <= 1)
        say('B-3 투자자 대조(백만원)', 줄=rows, 같음=good)
        verdict('선물 투자자별 순매수(그날)', '한국투자 FHPTJ04030000(장 마감 뒤 그날 누계)', all(y is not None and not np.isnan(x) and abs(x - y) <= 1 for _, x, y in rows[:3]),
                f'{DS} 외국인·개인·기관 등 {good}/{len(rows)}개 같음(1백만원 안)')
    for a1, b1, c1, d1 in (('U', '0001', 'KSP', '0001'), ('U', 'F001', 'K2I', 'F001'), ('U', 'K2I', 'K2I', 'F001'), ('F', 'K2I', 'K2I', 'F001')):
        rr = k.get(Q + 'inquire-investor-daily-by-market', 'FHPTJ04040000', {'FID_COND_MRKT_DIV_CODE': a1, 'FID_INPUT_ISCD': b1, 'FID_INPUT_DATE_1': '20261120', 'FID_INPUT_ISCD_1': c1,
                                                                             'FID_INPUT_DATE_2': D, 'FID_INPUT_ISCD_2': d1}, tries=2)
        oo = rr.get('output') or rr.get('output1') or []
        if isinstance(oo, dict): oo = [oo]
        say(f'B-3 투자자(일별) {a1}/{b1}/{c1}/{d1}', 응답=f"{rr.get('rt_cd')} {str(rr.get('msg1', ''))[:50]}", 줄=len(oo), 첫줄=oo[0] if oo else None)
except Exception as ex:
    say('B-3 오류', err=repr(ex)[:200])

# B-4 프로그램 매매 일별(코스피)
try:
    r = k.get(Q + 'comp-program-trade-daily', 'FHPPG04600001', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_MRKT_CLS_CODE': 'K', 'FID_INPUT_DATE_1': '20261120', 'FID_INPUT_DATE_2': D})
    rows = r.get('output') or r.get('output1') or []
    if isinstance(rows, dict): rows = [rows]
    keys = list(rows[0].keys()) if rows else []
    pick = lambda pre: next((c for c in keys if c.startswith(pre) and 'smtn' in c and 'ntby' in c and 'pbmn' in c and 'rate' not in c), None)
    kmap = {'차익': pick('arbt'), '비차익': pick('nabt'), '전체': pick('whol')}
    pg = prog.copy(); pg = pg.drop_duplicates(['날짜', 'ITM_TP_NM'], keep='last').set_index(['날짜', 'ITM_TP_NM'])
    m = e = 0; bad = []
    for x in rows:
        d = str(x.get('stck_bsop_date', '')); d = f'{d[:4]}-{d[4:6]}-{d[6:]}'
        for nm, kk in kmap.items():
            if not kk or (d, nm) not in pg.index: continue
            m += 1; a_, b_ = n_(x.get(kk)), round(n_(pg.loc[(d, nm), 'NETBID_TRDVAL']) / 1e6, 1)
            if abs(a_ - b_) <= 1: e += 1
            elif len(bad) < 4: bad.append((d, nm, a_, b_))
    say('B-4 프로그램 일별', 응답=f"{r.get('rt_cd')} {str(r.get('msg1', ''))[:40]}", 줄=len(rows), 칸=keys, 고른_칸=kmap, 겹친=m, 같음=e, 다른_보기=bad)
    verdict('프로그램 매매 일별(차익·비차익 순매수)', '한국투자 FHPPG04600001', m > 0 and e == m, f'11/20~{DS} {m}칸 중 같음 {e}(1백만원 안)')
except Exception as ex:
    say('B-4 오류', err=repr(ex)[:200])

# B-5 옵션 월물 시세판(행사가별 미결제·거래량·내재변동성)
BOARD = []
try:
    yms = sorted(cx12['ym'].astype(str).unique()) if len(cx12) else []
    for ym in yms:
        calls, puts = opt_board(k, ym)
        for cp, rows in (('C', calls), ('P', puts)):
            for x in rows:
                BOARD.append(dict(cp=cp, ym=ym, K=n_(x.get('acpr')), vol=n_(x.get('acml_vol')), oi=n_(x.get('hts_otst_stpl_qty')), close=n_(x.get('optn_prpr')), iv=n_(x.get('hts_ints_vltl'))))
        say(f'B-5 시세판 {ym}', 콜=len(calls), 풋=len(puts), 행사가_범위=[min((n_(x.get('acpr')) for x in calls), default=None), max((n_(x.get('acpr')) for x in calls), default=None)])
    b = pd.DataFrame(BOARD)
    if len(b) and len(cx12):
        j = cx12.merge(b, on=['cp', 'ym', 'K'], how='left', suffixes=('', '_b'))
        hit = int(j['oi_b'].notna().sum()); eo = int((j['oi'] == j['oi_b']).sum()); ev = int((j['vol'] == j['vol_b']).sum())
        live = j[(j['oi'] > 0) | (j['vol'] > 0)]; live_hit = int(live['oi_b'].notna().sum())
        say('B-5 월물 대조', 기존_행=len(cx12), 찾음=hit, 미결제_같음=eo, 거래량_같음=ev, 미결제나_거래있는_행=len(live), 그중_찾음=live_hit,
            못찾은_보기=live[live['oi_b'].isna()][['cp', 'ym', 'K', 'oi', 'vol']].head(6).to_dict('records'), 다른_보기=j[(j['oi'] != j['oi_b']) & j['oi_b'].notna()][['cp', 'ym', 'K', 'oi', 'oi_b', 'vol', 'vol_b']].head(5).to_dict('records'))
        verdict('옵션 행사가별(월물)', '한국투자 옵션 시세판 FHPIF05030100(그날 값만)', live_hit == len(live) and eo == hit and ev == hit,
                f'{DS} 거래·미결제 있는 {len(live)}행 중 찾음 {live_hit} · 찾은 {hit}행 중 미결제 같음 {eo}·거래량 같음 {ev}')
        if pcr is not None:
            p0 = pcr[pcr['TRD_DD'].str.startswith(DSL)]
            if len(p0):
                pv, cv = n_(p0.iloc[0]['PVOL']), n_(p0.iloc[0]['CVOL'])
                say('B-5 풋콜 비율', KRX_PVOL=pv, KRX_CVOL=cv, 시세판_P=b.loc[b.cp == 'P', 'vol'].sum(), 시세판_C=b.loc[b.cp == 'C', 'vol'].sum(),
                    기존행사가표_P=cx12.loc[cx12.cp == 'P', 'vol'].sum(), 기존행사가표_C=cx12.loc[cx12.cp == 'C', 'vol'].sum())
        if ivd is not None:
            v0 = ivd[ivd['BAS_DD'].str.startswith(DSL)]
            fm = b[b['ym'] == min(yms)]
            atm = fm.iloc[(fm['K'] - SPOT).abs().argsort()[:4]] if len(fm) and not np.isnan(SPOT) else fm.head(0)
            near = fm[(fm['K'] - SPOT).abs() <= SPOT * 0.05]
            say('B-5 내재변동성', KRX_대표=v0.iloc[0]['REP_IMP_VOLT'] if len(v0) else None, KRX_콜평균=v0.iloc[0]['CALL_AVG_IMP_VOLT'] if len(v0) else None, KRX_풋평균=v0.iloc[0]['PUT_AVG_IMP_VOLT'] if len(v0) else None,
                등가격=atm[['cp', 'K', 'iv']].to_dict('records'), 근처5pct_콜평균=round(near.loc[near.cp == 'C', 'iv'].mean(), 2), 근처5pct_풋평균=round(near.loc[near.cp == 'P', 'iv'].mean(), 2))
except Exception as ex:
    say('B-5 오류', err=repr(ex)[:300])

# B-6 위클리 옵션 종목별(종목 마스터 → 한 종목씩)
try:
    WK = weekly_codes()
    say('B-6 종목 마스터', 종류={kd: sum(1 for x in WK if x[0] == kd) for kd in ('om', 'owt', 'owm')}, 위클리_만기={kd: sorted({x[4] for x in WK if x[0] == kd}) for kd in ('owt', 'owm')})
    k.gap = 0.15
    for kind, cw, lab in (('owt', cwt, '목'), ('owm', cwm, '월')):
        if cw is None: continue
        w = cw[cw['날짜'] == DS].copy()
        if not len(w): say(f'B-6 위클리({lab})', note='기존 자료에 그날 없음'); continue
        for c in ('K', 'vol', 'oi', 'close'): w[c] = w[c].map(n_)
        w['code'] = w['exp'].astype(str).str.extract(r'(\d{4}W\d)')[0]
        codes_have = sorted(w['code'].dropna().unique())
        g = [x for x in WK if x[0] == kind and x[4] in codes_have]
        if not g: say(f'B-6 위클리({lab})', note='마스터에 같은 만기 없음', 기존_만기=codes_have); continue
        e0 = sorted({x[4] for x in g})[0]
        sel = [x for x in g if x[4] == e0 and not np.isnan(SPOT) and abs(x[3] - SPOT) <= SPOT * 0.08]
        recs = []
        for kd, sc, cp, K, ex in sel:
            q = opt_now(k, sc); recs.append(dict(cp=cp, code=ex, K=K, oi_k=q.get('oi'), vol_k=q.get('vol'), cur_k=q.get('cur'), iv_k=q.get('iv')))
        kq = pd.DataFrame(recs)
        jj = kq.merge(w[['cp', 'code', 'K', 'oi', 'vol', 'close']], on=['cp', 'code', 'K'], how='left')
        hit = int(jj['oi'].notna().sum()); eo = int((jj['oi'] == jj['oi_k']).sum()); ev = int((jj['vol'] == jj['vol_k']).sum())
        say(f'B-6 위클리({lab}) 대조', 만기=e0, 부른_종목=len(sel), 기존에_있음=hit, 미결제_같음=eo, 거래량_같음=ev, 다른_보기=jj[(jj['oi'] != jj['oi_k']) & jj['oi'].notna()].head(5).to_dict('records'))
        verdict(f'옵션 행사가별(위클리 {lab})', '한국투자 종목별 현재가 FHMIF10000000(그날 값만)', hit > 0 and eo == hit and ev == hit, f'{DS} {e0} 등가격 ±8% {len(sel)}종목 중 기존과 겹친 {hit} · 미결제 같음 {eo} · 거래량 같음 {ev}')
except Exception as ex:
    say('B-6 오류', err=repr(ex)[:300])

say('끝', 한국투자_호출=k.calls, 한국투자_오류=k.errors, 판정=SUM)

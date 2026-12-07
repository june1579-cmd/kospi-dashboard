# -*- coding: utf-8 -*-
"""선물옵션 KRX 로그인 자료 대체 시험 3(2026-12-07, 사용자 "krx 승인 완료" 뒤) — KRX 공개 API(인증키, 로그인 아님)만 부른다.

승인된 서비스가 실제로 받아지는지, 값이 기존 KRX 로그인 자료(deriv-research 가지 deriv/data)와 같은지 여러 날로 대조한다.
  · 코스피 시리즈 일별(idx/kospi_dd_trd)  ↔ k200_long.csv(pykrx, KRX 로그인)
  · 선물 일별매매정보(drv/fut_bydd_trd)   ↔ fut_front_daily.csv(근월물 주간)
  · 옵션 일별매매정보(drv/opt_bydd_trd)   ↔ opt_chainx_daily(월물 4개 ±25%)·opt_chainwt/wm(위클리)·pcr_daily(KRX 공표 풋콜)
한국투자는 부르지 않는다(장중 실시간 수집과 겹치지 않게). 저장하지 않고 로그만 남긴다('@@ ' 줄).
"""
import json
import os
import time

import numpy as np
import pandas as pd
import requests

DV = '_deriv/deriv/data'
DAYS = ['20261204', '20261203', '20261202', '20261201', '20261127', '20260602', '20200102', '20100104', '20261207']


def say(tag, **kw):
    print('@@ ' + json.dumps(dict(tag=tag, **kw), ensure_ascii=False, default=str)[:6000], flush=True)


def n_(v):
    try:
        s = str(v).replace(',', '').strip()
        return float(s) if s not in ('', '-', 'nan', 'None') else float('nan')
    except Exception:
        return float('nan')


def rd(f, **kw):
    p = os.path.join(DV, f)
    return pd.read_csv(p, dtype=str, low_memory=False, **kw) if os.path.exists(p) else None


S = requests.Session()
S.headers.update({'AUTH_KEY': os.environ.get('KRX_API_KEY', ''), 'User-Agent': 'Mozilla/5.0'})


def kopen(path, d):
    for k in range(3):
        try:
            r = S.get('https://data-dbg.krx.co.kr/svc/apis/' + path, params={'basDd': d}, timeout=60)
            js = r.json()
            return dict(http=r.status_code, resp=js.get('respCode'), msg=str(js.get('respMsg') or '')[:100]), (js.get('OutBlock_1') or [])
        except Exception as e:
            last = repr(e)[:150]; time.sleep(2 + 3 * k)
    return dict(err=last), []


k200 = rd('k200_long.csv', encoding='utf-8-sig')
ff = rd('fut_front_daily.csv', encoding='utf-8-sig')
pcr = rd('pcr_daily.csv', encoding='utf-8-sig')
cx = rd('opt_chainx_daily.csv.gz')
cwt = rd('opt_chainwt_daily.csv.gz')
cwm = rd('opt_chainwm_daily.csv.gz')
kk = k200.drop_duplicates('날짜', keep='last').set_index('날짜') if k200 is not None else None
TOT = {}


def tally(item, ok, n=1):
    t = TOT.setdefault(item, [0, 0]); t[0] += n; t[1] += (n if ok is True else (ok if isinstance(ok, int) and ok is not False else 0))


first = {}
for d in DAYS:
    ds = f'{d[:4]}-{d[4:6]}-{d[6:]}'; dsl = ds.replace('-', '/')
    # ---------- 코스피 시리즈
    info, rows = kopen('idx/kospi_dd_trd', d)
    if 'idx' not in first and rows: first['idx'] = 1; say('kospi_dd_trd 열', cols=list(rows[0].keys()), 지수=sorted({x.get('IDX_NM') for x in rows})[:60], 보기=rows[:2])
    x = next((r for r in rows if str(r.get('IDX_NM', '')).replace(' ', '') == '코스피200'), None)
    if x is not None and kk is not None and ds in kk.index:
        k0 = kk.loc[ds]
        pairs = {c: (n_(x.get(a)), n_(k0[b])) for c, a, b in (('시가', 'OPNPRC_IDX', '시가'), ('고가', 'HGPRC_IDX', '고가'), ('저가', 'LWPRC_IDX', '저가'), ('종가', 'CLSPRC_IDX', '종가'),
                                                              ('거래량', 'ACC_TRDVOL', '거래량'), ('거래대금', 'ACC_TRDVAL', '거래대금'), ('시총', 'MKTCAP', '상장시가총액'))}
        bad = {c: v for c, v in pairs.items() if not (abs(v[0] - v[1]) <= (0.006 if c in ('시가', '고가', '저가', '종가') else 0))}
        say(f'코스피200 {ds}', 응답=info, 다른칸=bad); tally('코스피200 지수', not bad)
    else:
        say(f'코스피200 {ds}', 응답=info, n=len(rows), note='행 없음 또는 기존 자료 없음')
    time.sleep(0.3)
    # ---------- 선물
    info, rows = kopen('drv/fut_bydd_trd', d)
    if 'fut' not in first and rows: first['fut'] = 1; say('fut_bydd_trd 열', cols=list(rows[0].keys()), 상품=sorted({x.get('PROD_NM') for x in rows})[:40], 시장=sorted({str(x.get('MKT_NM')) for x in rows}), 보기=[r for r in rows if '코스피200' in str(r.get('ISU_NM', '')).replace(' ', '')][:3])
    if ff is not None:
        fr = ff[ff['TRD_DD'].str.startswith(dsl) & ff['TRD_DD'].str.contains('주간')]
        if len(fr):
            f0 = fr.iloc[0]; nm0 = str(f0['ISU_NM'])
            cand = [r for r in rows if str(r.get('ISU_NM', '')).strip() == nm0.strip() or str(r.get('ISU_CD', '')) in (str(f0['ISU_CD']), str(f0['ISU_SRT_CD']))]
            res = []
            for r in cand:
                pairs = {c: (n_(r.get(c)), n_(f0[c])) for c in ('TDD_CLSPRC', 'CMPPREVDD_PRC', 'TDD_OPNPRC', 'TDD_HGPRC', 'TDD_LWPRC', 'SETL_PRC', 'ACC_TRDVOL', 'ACC_TRDVAL', 'ACC_OPNINT_QTY') if c in r}
                bad = {c: v for c, v in pairs.items() if not (abs(v[0] - v[1]) <= 0.0001 or (np.isnan(v[0]) and np.isnan(v[1])))}
                res.append(dict(이름=r.get('ISU_NM'), 시장=r.get('MKT_NM'), 칸=len(pairs), 다른칸=bad))
            say(f'선물 근월물 {ds}', 응답=info, 기존=nm0, 찾은행=res); tally('선물 근월물(주간)', any(not z['다른칸'] and z['칸'] >= 8 for z in res))
        else:
            say(f'선물 근월물 {ds}', 응답=info, n=len(rows), note='기존 자료에 그날 없음')
    time.sleep(0.3)
    # ---------- 옵션
    info, rows = kopen('drv/opt_bydd_trd', d)
    if not rows:
        say(f'옵션 {ds}', 응답=info, n=0); continue
    o = pd.DataFrame(rows)
    if 'opt' not in first:
        first['opt'] = 1
        say('opt_bydd_trd 열', cols=list(o.columns), 상품=sorted(o['PROD_NM'].astype(str).unique())[:40] if 'PROD_NM' in o else None,
            권리=sorted(o['RGHT_TP_NM'].astype(str).unique()) if 'RGHT_TP_NM' in o else None, 이름보기=list(o['ISU_NM'].astype(str).head(4)), 위클리보기=list(o.loc[o['ISU_NM'].astype(str).str.contains('위클리'), 'ISU_NM'].astype(str).head(4)))
    nm = o['ISU_NM'].astype(str).str.strip()
    night = nm.str.contains(r'\(야간\)\s*$', regex=True)
    nm2 = nm.str.replace(r'\s*\([^)]*\)\s*$', '', regex=True).str.strip()
    o = o.assign(vol=o['ACC_TRDVOL'].map(n_), oi=o['ACC_OPNINT_QTY'].map(n_), close=o['TDD_CLSPRC'].map(n_))
    # 월물(코스피200 옵션) — 기존 compact_chain_n 과 같은 이름 규칙
    m = nm2.str.extract(r'\s([CP])\s+(\d{6})\s+([\d.,]+)$')
    mon = o.assign(cp=m[0], ym=m[1], K=pd.to_numeric(m[2].str.replace(',', ''), errors='coerce'))
    mon = mon[mon['cp'].notna() & ~night & nm2.str.startswith('코스피200')]
    if cx is not None:
        c0 = cx[cx['날짜'] == ds].copy()
        if len(c0):
            for c in ('K', 'vol', 'oi', 'close'): c0[c] = c0[c].map(n_)
            j = c0.merge(mon[['cp', 'ym', 'K', 'vol', 'oi', 'close']], on=['cp', 'ym', 'K'], how='left', suffixes=('', '_o'))
            hit = int(j['oi_o'].notna().sum()); eo = int((j['oi'] == j['oi_o']).sum()); ev = int((j['vol'] == j['vol_o']).sum())
            ec = int(((j['close'] == j['close_o']) | (j['close'].isna() & j['close_o'].isna()) | (j['close'].isna() & (j['close_o'] == 0))).sum())
            say(f'옵션 월물 {ds}', 응답=info, 기존행=len(c0), 찾음=hit, 미결제같음=eo, 거래량같음=ev, 종가같음=ec,
                다른보기=j[(j['oi'] != j['oi_o']) | (j['vol'] != j['vol_o'])][['cp', 'ym', 'K', 'oi', 'oi_o', 'vol', 'vol_o']].head(5).to_dict('records'))
            tally('옵션 월물(미결제·거래량)', hit == len(c0) and eo == hit and ev == hit)
    # 위클리
    wk = o[~night & nm2.str.contains('위클리')].copy()
    if len(wk):
        w2 = nm2[wk.index]
        wk['cp'] = w2.str.extract(r'(?:^|\s)([CP])(?:\s|$)')[0]
        wk['K'] = pd.to_numeric(w2.str.extract(r'(\d[\d,]*(?:\.\d+)?)\s*$')[0].str.replace(',', ''), errors='coerce')
        wk['exp'] = w2.str.replace(r'(?:^|\s)[CP](?:\s|$)', ' ', regex=True).str.replace(r'\d[\d,]*(?:\.\d+)?\s*$', '', regex=True).str.strip()
        for lab, cw in (('목', cwt), ('월', cwm)):
            if cw is None: continue
            c0 = cw[cw['날짜'] == ds].copy()
            if not len(c0): continue
            for c in ('K', 'vol', 'oi'): c0[c] = c0[c].map(n_)
            j = c0.merge(wk[['cp', 'exp', 'K', 'vol', 'oi']], on=['cp', 'exp', 'K'], how='left', suffixes=('', '_o'))
            hit = int(j['oi_o'].notna().sum()); eo = int((j['oi'] == j['oi_o']).sum()); ev = int((j['vol'] == j['vol_o']).sum())
            say(f'옵션 위클리({lab}) {ds}', 기존행=len(c0), 찾음=hit, 미결제같음=eo, 거래량같음=ev, 기존만기=sorted(c0['exp'].unique())[:4], 공개만기=sorted(wk['exp'].unique())[:6])
            tally(f'옵션 위클리({lab})', hit == len(c0) and eo == hit and ev == hit)
    # KRX 공표 풋콜(월물 거래량)
    if pcr is not None:
        p0 = pcr[pcr['TRD_DD'].str.startswith(dsl)]
        if len(p0):
            pv, cv = n_(p0.iloc[0]['PVOL']), n_(p0.iloc[0]['CVOL'])
            cand = {}
            base = o[~night].assign(cp=nm2[~night].str.extract(r'(?:^|\s)([CP])(?:\s|$)')[0])
            cand['코스피200 월물 주간'] = mon.groupby('cp')['vol'].sum().to_dict()
            cand['코스피200 월물 주간+야간'] = o.assign(cp=m[0])[m[0].notna() & nm2.str.startswith('코스피200')].groupby('cp')['vol'].sum().to_dict()
            cand['월물+위클리 주간'] = base[nm2[~night].str.contains('코스피200|위클리') & ~nm2[~night].str.contains('미니')].groupby('cp')['vol'].sum().to_dict()
            hitk = [kname for kname, v in cand.items() if v.get('P') == pv and v.get('C') == cv]
            say(f'풋콜 {ds}', KRX=(pv, cv, p0.iloc[0]['PCRATIO']), 후보={kname: (v.get('P'), v.get('C')) for kname, v in cand.items()}, 같은후보=hitk)
            tally('KRX 공표 풋콜', bool(hitk))
    if 'IMP_VOLT' in o and 'iv' not in first:
        first['iv'] = 1; say('옵션 내재변동성 칸 있음', 보기=mon.assign(iv=o.loc[mon.index, 'IMP_VOLT']).head(3)[['cp', 'ym', 'K', 'iv']].to_dict('records'))
    time.sleep(0.3)

say('합계', 결과={k: f'{v[1]}/{v[0]}' for k, v in TOT.items()})

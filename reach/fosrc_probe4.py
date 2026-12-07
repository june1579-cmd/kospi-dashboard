# -*- coding: utf-8 -*-
"""시험 4(2026-12-07, 사용자 지시 "한투에서 할수있는건 하고 krx 승인 완료"): fo/collect_open.py 가 만들 줄을 기존 KRX 로그인 자료와 칸마다 대조.

KRX 로그인은 하지 않는다(공개 API 인증키·한국투자 조회만). 아무것도 저장하지 않고 '@@ ' JSON 줄만 남긴다.
대조 기준: deriv-research 가지 deriv/data 의 확정 줄(수집시각 날짜가 그 줄 날짜보다 뒤 — 다음 날 다시 받은 값).
  A. 공개 API → fut_front_daily(근월물 주간, 월물이 바뀌는 날 포함) / opt_chainx·wt·wm(행사가별, 표준코드는 확인 숫자 규칙으로 계산)
  B. 한국투자 → k200_long·kospi_long(시·고·저·종) / fut_front_daily(시·고·저·종·거래량·거래대금) / program_daily(6칸)
실행: reach-probe 워크플로, script = fosrc_probe4.py
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fo.collect_open as co  # noqa: E402

DV = '_deriv/deriv/data'


def say(tag, **kw):
    print('@@ ' + json.dumps(dict(tag=tag, **kw), ensure_ascii=False, default=str)[:7000], flush=True)


def n_(v):
    x = co.num(v)
    return np.nan if x is None else x


def final(df, dcol):
    d = df[dcol].astype(str).str[:10].str.replace('/', '-')
    return df[df['수집시각'].astype(str).str[:10] > d]


ff, _ = co.rd(DV, 'fut_front_daily')
ffd = final(ff[ff['TRD_DD'].str.contains('주간')], 'TRD_DD').copy(); ffd['d'] = ffd['TRD_DD'].str[:10].str.replace('/', '-')
ffd = ffd.drop_duplicates('d', keep='last').set_index('d')
tabs = {nm: co.rd(DV, nm)[0] for nm, _ in co.CHAINS}

# ------------------------------------------------------------------ A. 공개 API
ROLL = ['2025-12-11', '2025-12-12', '2026-03-12', '2026-03-13', '2026-06-11', '2026-06-12', '2026-09-10', '2026-09-11']
CH = ['2026-06-02', '2026-11-27', '2026-12-01', '2026-12-02', '2026-12-03', '2026-12-04']
FCOLS = ['ISU_SRT_CD', 'ISU_NM', 'TDD_CLSPRC', 'CMPPREVDD_PRC', 'TDD_OPNPRC', 'TDD_HGPRC', 'TDD_LWPRC', 'SETL_PRC', 'ACC_TRDVOL', 'ACC_TRDVAL', 'ACC_OPNINT_QTY', 'ISU_CD']
ftally = {c: [0, 0] for c in FCOLS}; fbad = []
ctally = {}; cbad = []
for ds in sorted(set(ROLL + CH)):
    fut, why = co.kopen('drv/fut_bydd_trd', ds.replace('-', ''))
    if not fut: say('공개 API 선물 응답 없음', 날짜=ds, why=why); continue
    r = co.open_front_row(fut, ds)
    if r is not None and ds in ffd.index:
        r['ISU_CD'] = co.isin('KR4' + r['ISU_SRT_CD'])
        for c in FCOLS:
            a, b = str(r[c]), str(ffd.loc[ds, c]); same = a == b or (c not in ('ISU_SRT_CD', 'ISU_NM', 'ISU_CD') and n_(a) == n_(b))
            ftally[c][0] += 1; ftally[c][1] += int(same)
            if not same and len(fbad) < 12: fbad.append((ds, c, a, b))
    elif ds in ffd.index: fbad.append((ds, '근월물 줄 못 만듦', '', ''))
    if ds not in CH: continue
    opt, why = co.kopen('drv/opt_bydd_trd', ds.replace('-', ''))
    if not opt: say('공개 API 옵션 응답 없음', 날짜=ds, why=why); continue
    spot = co.open_spot(fut)
    if ds == CH[0]:
        say('공개 API 옵션 원문 보기', 날짜=ds, 보기=[x for x in opt if str(x.get('ISU_NM', '')).startswith(('코스피200 C', '코스피위클리'))][:4], 기초자산=spot)
    for name, (new, kcols) in zip([c[0] for c in co.CHAINS], [(t, k) for t, k in zip(co.open_chains(opt, ds, spot), (['cp', 'ym', 'K'], ['ISU_CD'], ['ISU_CD']))]):
        old = tabs[name]
        if old is None or new is None: continue
        old = final(old[old['날짜'].str[:10] == ds], '날짜')
        if not len(old): say('대조할 확정 줄 없음', 파일=name, 날짜=ds); continue
        nt = co.chain_text(new).drop(columns='수집시각')
        for c in ('K',): nt[c] = nt[c].map(lambda v: repr(float(v)) if v != '' else v); old = old.assign(K=old['K'].map(lambda v: repr(float(v)) if v != '' else v))
        a = nt.set_index(kcols); b = old.set_index(kcols)
        both = a.index.intersection(b.index)
        t = ctally.setdefault(name, {'기존': 0, '새것': 0, '겹침': 0, '칸': {}})
        t['기존'] += len(b); t['새것'] += len(a); t['겹침'] += len(both)
        for c in [c for c in a.columns if c in b.columns]:
            x, y = a.loc[both, c].astype(str), b.loc[both, c].astype(str)
            eq = (x == y) | (pd.to_numeric(x, errors='coerce').sub(pd.to_numeric(y, errors='coerce')).abs() < 1e-9)
            cc = t['칸'].setdefault(c, [0, 0]); cc[0] += len(both); cc[1] += int(eq.sum())
            if (~eq).any() and len(cbad) < 30: cbad.append((name, ds, c, x[~eq].head(2).tolist(), y[~eq].head(2).tolist(), [str(i) for i in x[~eq].head(2).index]))
        only_a = a.index.difference(b.index); only_b = b.index.difference(a.index)
        if len(only_a) or len(only_b): cbad.append((name, ds, '행 차이', [str(i) for i in only_a[:3]], [str(i) for i in only_b[:3]], [len(only_a), len(only_b)]))
say('A 선물 근월물(공개 API) 칸별 같음', 칸=ftally, 다른_보기=fbad)
say('A 옵션 행사가별(공개 API) 칸별 같음', 표=ctally, 다른_보기=cbad)

# ------------------------------------------------------------------ B. 한국투자
k = co.kis_client()
if k:
    for iscd, name in (('2001', 'k200_long'), ('0001', 'kospi_long')):
        got, msg = co.kis_index_get(k, iscd, days=90)
        kk, _ = co.rd(DV, name); kk = kk[kk['원본'].str.startswith('KRX')].drop_duplicates('날짜', keep='last').set_index('날짜')
        m = e = 0; bad = []
        for d, v in got.items():
            if d not in kk.index: continue
            m += 1; w = [n_(kk.loc[d, c]) for c in ('시가', '고가', '저가', '종가')]
            if all(abs(a - b) < 0.005 for a, b in zip(v, w)): e += 1
            elif len(bad) < 3: bad.append((d, v, w))
        say(f'B 지수 {name}', 응답=msg, 겹친날=m, 같은날=e, 다른_보기=bad)
    code, ym, rows, o1, msg = co.kis_fut_get(k)
    fr = ffd[ffd['ISU_NM'].str.endswith(ym)]
    m = 0; eqs = {c: 0 for c in ('o', 'h', 'l', 'c', 'vol', 'val천원x1000', 'val차이최대')}; mx = 0
    for d, x in rows.items():
        if d not in fr.index: continue
        m += 1; f0 = fr.loc[d]
        for a, b, key in (('oprc', 'TDD_OPNPRC', 'o'), ('hgpr', 'TDD_HGPRC', 'h'), ('lwpr', 'TDD_LWPRC', 'l'), ('prpr', 'TDD_CLSPRC', 'c')):
            eqs[key] += int(abs(n_(x.get('futs_' + a)) - n_(f0[b])) < 0.005)
        eqs['vol'] += int(n_(x.get('acml_vol')) == n_(f0['ACC_TRDVOL']))
        dv_ = abs(n_(x.get('acml_tr_pbmn')) * 1000 - n_(f0['ACC_TRDVAL'])); eqs['val천원x1000'] += int(dv_ < 1000); mx = max(mx, dv_)
    eqs['val차이최대'] = mx
    say('B 선물 근월물(한국투자 일봉)', 코드=code, 응답=msg, 겹친날=m, 같은수=eqs, 지금값={c: o1.get(c) for c in ('futs_prpr', 'futs_prdy_vrss', 'prdy_vrss_sign', 'futs_prdy_clpr', 'hts_otst_stpl_qty', 'acml_vol', 'futs_shrn_iscd')},
        오늘일봉=rows.get(co.TODAY.isoformat()))
    got, msg = co.kis_program_get(k, days=45)
    pg, _ = co.rd(DV, 'program_daily'); pg = final(pg, '날짜').drop_duplicates(['날짜', 'ITM_TP_NM'], keep='last').set_index(['날짜', 'ITM_TP_NM'])
    res = {c: {'겹침': 0, '같음': 0, '백만원안': 0, '반올림같음': 0, '버림같음': 0} for c in co.PROG_COLS}; bad = []
    for key, v in got.items():
        if key not in pg.index: continue
        for c in co.PROG_COLS:
            a, b = v[c], n_(pg.loc[key, c])
            if a is None or np.isnan(b): continue
            r_ = res[c]; r_['겹침'] += 1; r_['같음'] += int(a == b)
            if co.PROG_COLS[c][1] > 1:
                r_['백만원안'] += int(abs(a - b) < 1e6); r_['반올림같음'] += int(a == round(b / 1e6) * 1e6); r_['버림같음'] += int(a == np.trunc(b / 1e6) * 1e6)
            if a != b and co.PROG_COLS[c][1] == 1 and len(bad) < 6: bad.append((key, c, a, b))
    say('B 프로그램 일별(한국투자)', 응답=msg, 칸별=res, 다른_보기=bad, 날짜수=len({k_[0] for k_ in got}))
    say('한국투자 호출', 번=k.calls, 오류=k.errors)

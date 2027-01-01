# -*- coding: utf-8 -*-
"""fo/collect_open.py — 선물옵션 자료 가운데 'KRX 로그인 없이 같은 값'을 받을 수 있는 것을 받아 deriv-research 가지의
같은 파일·같은 칸에 넣는다(2026-12-07, 사용자 지시 "한투에서 할수있는건 하고 krx 승인 완료", 업그레이드 U-1201-1).

왜: 같은 KRX 계정으로 동시에 로그인하면 서로 끊기고, 계정·IP 가 막힐 수 있다. 저녁 19:17 선물옵션 수집은 KRX 에 약 10분
    로그인해 있었다(대시보드 시간대에 멈춰 기다리는 동안에도 로그인과 KRX 줄을 쥐고 있음). 같은 값을 주는 다른 곳
    (한국투자 조회 API, KRX 공개 API 인증키)으로 옮겨 KRX 로그인 시간을 줄인다.

  kis  — 한국투자 조회 API(저녁, 장 마감 뒤). 시험(2026-12-05·07)에서 KRX 로그인 자료와 같았던 칸만 채운다.
         · k200_long.csv / kospi_long.csv : 없는 날의 시가·고가·저가·종가. 거래량·거래대금·상장시가총액은 빈칸(확인 불가).
         · fut_front_daily.csv : 오늘 근월물 주간 한 줄(임시). 미결제 = 16:20 뒤 값, 거래대금 = 한투 천원 단위 ×1000,
                                 정산가·등락 구분 = 빈칸. 다음 날 아침 open 이 KRX 공개 API 확정값으로 바꾼다.
         · program_daily.csv.gz : 코스피 프로그램 매매 일별(차익·비차익·전체) 매도·매수·순매수 금액. 한투는 백만원 단위(KRX 값을
                                  백만원에서 반올림한 것과 90/90칸 같음) → ×1,000,000. 수량은 한투가 천주 단위라 빈칸(확인 불가).
                                  그날 저녁 값은 잠정일 수 있어 최근 날짜의 한투 줄은 실행마다 다시 받아 바꾼다.
         시험 4(2026-12-07): 지수 시·고·저·종 49/49일(코스피200·코스피), 선물 시·고·저·종·거래량 40/40일, 거래대금 차이 최대 500원.
  open — KRX 공개 API(data-dbg.krx.co.kr, 인증키 — 로그인 아님). D 일 자료는 D+1 아침에 열린다.
         · opt_chainx_daily / opt_chainwt_daily / opt_chainwm_daily.csv.gz : 옵션 행사가별(월물 결제월 4개 ±25%, 위클리 목·월 ±20%)
           시험 4: 월물 5,804줄·위클리 목 1,128줄·위클리 월 1,128줄 모든 칸 같음(정산가 = 공개 API '다음 날 기준가', 기초자산 = 선물 표의 코스피200).
           단 만기 당일 위클리의 정산가는 KRX 가 0, 공개 API 는 빈칸이라 빈칸으로 둔다(214줄, 쓰는 곳 없음).
         · fut_front_daily.csv : 근월물 주간 줄(정산가 포함 확정값) — 한투 임시 줄·KRX 저녁(잠정) 줄을 바꾼다.
           시험 4: 월물이 바뀌는 날 8일 포함 13일 모든 칸 같음(표준코드는 확인 숫자 규칙으로 계산, 등락 구분 칸만 빈칸).
         · k200_long.csv / kospi_long.csv : 거래량·거래대금·상장시가총액(KOSPI 시리즈 일별시세, 2026-12-07 승인) — 확정 KRX 줄과 세 칸이 같은 지수 이름만 씀.
KRX 로그인으로 남는 것(deriv/collect.py): 투자자별(inv), 베이시스(basis), 대표 내재변동성(iv), KRX 공표 풋/콜(pcr), 옵션 행사가별(그날 저녁 잠정).
있던 KRX 확정 줄은 건드리지 않는다. 값이 없으면 빈칸으로 둔다(추정으로 채우지 않음). 비밀값은 로그에 찍지 않는다.

실행: python fo/collect_open.py kis open --deriv <deriv-research 의 deriv/data>      (check: 쓰지 않고 대조만 — reach/fosrc_probe4.py)
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time

import pandas as pd
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path: sys.path.insert(0, ROOT)

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(KST); TODAY = NOW.date(); HM = NOW.hour * 100 + NOW.minute
STAMP = NOW.strftime('%Y-%m-%d %H:%M KST')
SRC_KIS = '한국투자'
SRC_OPEN = 'KRX 공개 API'
Q = '/uapi/domestic-stock/v1/quotations/'
QF = '/uapi/domestic-futureoption/v1/quotations/'
OPEN_URL = 'https://data-dbg.krx.co.kr/svc/apis/'
LOG = []
CHANGED = []          # 바뀐 파일(요약)


def log(m):
    s = f'[{dt.datetime.now(KST):%H:%M:%S}] {m}'
    print(s, flush=True); LOG.append(s)


# ------------------------------------------------------------------ 공통
def num(v):
    try:
        s = str(v).replace(',', '').strip()
        return float(s) if s not in ('', '-', 'nan', 'None', 'NaN') else None
    except Exception:
        return None


def iso(d8): d8 = str(d8); return f'{d8[:4]}-{d8[4:6]}-{d8[6:8]}'
def fp(v): return '' if v is None else repr(round(float(v), 2))                     # pykrx 지수 값처럼(예 830.5)
def f2(v): return '' if v is None else f'{float(v):,.2f}'                            # KRX 화면 값처럼(예 1,234.50)
def fi(v): return '' if v is None else f'{int(round(float(v))):,}'


def rd(dv, name):
    """(글자 그대로 읽은 표, 경로). 없으면 (None, None)"""
    for ext in ('.csv', '.csv.gz'):
        p = os.path.join(dv, name + ext)
        if os.path.exists(p):
            return pd.read_csv(p, dtype=str, keep_default_na=False, encoding='utf-8-sig'), p
    return None, None


def wr(df, p, what):
    df.to_csv(p, index=False, encoding='utf-8' if p.endswith('.gz') else 'utf-8-sig')
    CHANGED.append(f'{os.path.basename(p)}: {what}'); log(f'저장 {os.path.basename(p)} {len(df)}행 — {what}')


def isin(body11):
    """KRX 표준코드 끝 확인 숫자(ISIN 규칙). 저장된 옵션 표준코드 44,480개·현재 선물 코드 모두 이 규칙과 같음(2026-12-07 대조)"""
    s = ''.join(str(int(c, 36)) if c.isalpha() else c for c in body11); tot = 0
    for i, ch in enumerate(reversed(s)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2; d = d - 9 if d > 9 else d
        tot += d
    return body11 + str((10 - tot % 10) % 10)


def trading_days(dv, back):
    """최근 거래일(오늘 포함, 오래된 것부터). 코스피 일별(kospi_long)에 있는 날 + 그 뒤 평일 중 휴장일(pkg/holidays_kr.json) 아닌 날"""
    k, _ = rd(dv, 'kospi_long'); known = set(k['날짜'].str[:10]) if k is not None else set()
    try: hol = set(json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays', []))
    except Exception: hol = set()
    last = max(known) if known else ''
    out = []
    for i in range(back * 2 + 14, -1, -1):
        d = TODAY - dt.timedelta(days=i); s = d.isoformat()
        if d.weekday() >= 5: continue
        if s in known or (s > last and s not in hol): out.append(d)
    return out[-back:]


# ------------------------------------------------------------------ 한국투자(저녁)
def kis_client():
    from reach.kis import KIS
    k = KIS(gap=0.4)
    if not k.ok(): log('한국투자 키 없음 — kis 건너뜀'); return None
    return k


def kis_rows(r, key='output2'):
    rows = r.get(key) or []
    if isinstance(rows, dict): rows = [rows]
    return [x for x in rows if str(x.get('stck_bsop_date', '')).strip()]


def kis_index_get(k, iscd, days=60):
    r = k.get(Q + 'inquire-daily-indexchartprice', 'FHKUP03500100', {'FID_COND_MRKT_DIV_CODE': 'U', 'FID_INPUT_ISCD': iscd,
              'FID_INPUT_DATE_1': (TODAY - dt.timedelta(days=days)).strftime('%Y%m%d'), 'FID_INPUT_DATE_2': TODAY.strftime('%Y%m%d'), 'FID_PERIOD_DIV_CODE': 'D'})
    out = {}
    for x in kis_rows(r):
        d = iso(x['stck_bsop_date']); v = [num(x.get('bstp_nmix_' + a)) for a in ('oprc', 'hgpr', 'lwpr', 'prpr')]
        if None not in v and v[3] > 0: out[d] = v
    return out, f"{r.get('rt_cd')} {str(r.get('msg1', ''))[:50]}"


def kis_index(k, dv):
    for iscd, name in (('2001', 'k200_long'), ('0001', 'kospi_long')):
        got, msg = kis_index_get(k, iscd)
        if not got: log(f'{name}: 한국투자 응답 없음 ({msg})'); continue
        df, p = rd(dv, name)
        if df is None: log(f'{name}: 파일 없음 — 건너뜀(처음부터 받는 것은 KRX index 작업)'); continue
        day = df['날짜'].str[:10]; kisrow = df['원본'].str.startswith(SRC_KIS)
        krx_days = set(day[~kisrow])
        add = {}
        for d, (o, h, l, c) in got.items():
            if d in krx_days or d > TODAY.isoformat() or (d == TODAY.isoformat() and HM < 1540): continue
            add[d] = {'날짜': d, '시가': fp(o), '고가': fp(h), '저가': fp(l), '종가': fp(c), '거래량': '', '거래대금': '', '상장시가총액': '',
                      '수집시각': STAMP, '원본': '한국투자(지수 시가·고가·저가·종가만 — 거래량·거래대금·상장시가총액은 확인 불가)'}
        old = df[kisrow & day.isin(add)]
        same = [d for d in add if ((old['날짜'].str[:10] == d) & (old['종가'] == add[d]['종가']) & (old['시가'] == add[d]['시가'])
                                   & (old['고가'] == add[d]['고가']) & (old['저가'] == add[d]['저가'])).any()]
        add = {d: v for d, v in add.items() if d not in same}
        if not add: log(f'{name}: 더하거나 바꿀 날 없음'); continue
        df = df[~(kisrow & day.isin(add))]
        df = pd.concat([df, pd.DataFrame(list(add.values()))], ignore_index=True).sort_values('날짜', kind='stable')
        wr(df, p, f"한국투자 {', '.join(sorted(add))}")


def front_srt(ym):
    y, m = int(ym[:4]), int(ym[4:])
    return f'A01{y % 10}{"123456789ABC"[m - 1]}000'


def kis_fut_get(k, d=None):
    from reach.kis import front_code
    d = d or TODAY
    code, ym = front_code(d)
    r = k.get(QF + 'inquire-daily-fuopchartprice', 'FHKIF03020100', {'FID_COND_MRKT_DIV_CODE': 'F', 'FID_INPUT_ISCD': code,
              'FID_INPUT_DATE_1': (d - dt.timedelta(days=60)).strftime('%Y%m%d'), 'FID_INPUT_DATE_2': d.strftime('%Y%m%d'), 'FID_PERIOD_DIV_CODE': 'D'})
    o1 = r.get('output1') or {}
    if isinstance(o1, list): o1 = o1[0] if o1 else {}
    return code, ym, {iso(x['stck_bsop_date']): x for x in kis_rows(r)}, o1, f"{r.get('rt_cd')} {str(r.get('msg1', ''))[:50]}"


def kis_front(k, dv):
    if TODAY not in trading_days(dv, 3): log('fut_front: 오늘은 거래일이 아님 — 건너뜀'); return
    if HM < 1620: log('fut_front: 16:20 전 — 미결제가 확정되지 않아 건너뜀'); return
    code, ym, rows, o1, msg = kis_fut_get(k)
    t = rows.get(TODAY.isoformat())
    if not t: log(f'fut_front: 한국투자 오늘 일봉 없음 ({code} {msg})'); return
    o, h, l, c = (num(t.get('futs_' + a)) for a in ('oprc', 'hgpr', 'lwpr', 'prpr'))
    vol, val = num(t.get('acml_vol')), num(t.get('acml_tr_pbmn'))
    oi = num(o1.get('hts_otst_stpl_qty')); chg = num(o1.get('futs_prdy_vrss')); sign = str(o1.get('prdy_vrss_sign', '')).strip()
    if chg is not None and sign in ('4', '5') and chg > 0: chg = -chg               # 4 하한·5 하락
    if num(o1.get('futs_prpr')) != c or num(o1.get('acml_vol')) != vol:
        log('fut_front: 한국투자 현재값과 오늘 일봉이 달라(같은 때 값이 아님) 미결제·전일대비를 비움'); oi = chg = None
    if None in (o, h, l, c) or not c: log('fut_front: 한국투자 값이 비어 건너뜀'); return
    srt = front_srt(ym)
    row = {'TRD_DD': f'{TODAY:%Y/%m/%d} (주간)', 'ISU_CD': None, 'ISU_SRT_CD': srt, 'ISU_NM': f'코스피200 F {ym}', 'TDD_CLSPRC': f2(c), 'FLUC_TP_CD': '',
           'CMPPREVDD_PRC': f2(chg), 'TDD_OPNPRC': f2(o), 'TDD_HGPRC': f2(h), 'TDD_LWPRC': f2(l), 'SETL_PRC': '', 'ACC_TRDVOL': fi(vol),
           'ACC_TRDVAL': fi(val * 1000 if val is not None else None), 'ACC_OPNINT_QTY': fi(oi), '수집시각': STAMP,
           '원본': '한국투자(임시 — 다음 날 아침 KRX 공개 API 확정값으로 바뀜 · 거래대금은 천원 단위 · 정산가 확인 불가)'}
    put_front(dv, {TODAY.isoformat(): row}, SRC_KIS)


def put_front(dv, rows, src):
    """rows: 날짜 → 줄. 한투(임시)는 그날 줄이 없거나 한투 줄일 때만, 공개 API 는 없거나·한투·KRX 저녁(잠정) 줄일 때 바꾼다."""
    df, p = rd(dv, 'fut_front_daily')
    if df is None: log('fut_front_daily.csv 없음 — 건너뜀'); return
    d = df['TRD_DD'].str[:10].str.replace('/', '-'); day = df['TRD_DD'].str.contains('주간')
    kisrow = df['원본'].str.startswith(SRC_KIS); prov = (df['수집시각'].str[:10] == d) & ~kisrow & ~df['원본'].str.startswith(SRC_OPEN)
    code_map = dict(zip(df['ISU_SRT_CD'], df['ISU_CD']))
    put, drop = [], pd.Series(False, index=df.index)
    for ds, row in sorted(rows.items()):
        cur = df[day & (d == ds)]
        if src == SRC_KIS: ok = cur.empty or kisrow[cur.index].all()
        else: ok = cur.empty or (kisrow[cur.index] | prov[cur.index]).all()
        if not ok: continue
        if src == SRC_OPEN and len(cur) and prov[cur.index].any() and not row.get('FLUC_TP_CD'):
            row['FLUC_TP_CD'] = cur['FLUC_TP_CD'].iloc[0]                             # KRX 잠정 줄의 등락 구분은 그대로 둔다
        row['ISU_CD'] = code_map.get(row['ISU_SRT_CD']) or isin('KR4' + row['ISU_SRT_CD'])
        if len(cur) == 1 and all(str(cur.iloc[0][c_]) == str(row[c_]) for c_ in row if c_ not in ('수집시각', '원본', 'FLUC_TP_CD')) and cur['원본'].iloc[0].startswith(src):
            continue                                                                     # 같은 값이면 다시 쓰지 않음
        drop |= day & (d == ds); put.append(row)
    if not put: log(f'fut_front_daily: 바꿀 줄 없음({src})'); return
    df = pd.concat([df[~drop], pd.DataFrame(put)], ignore_index=True)
    key = df['TRD_DD'].str[:10]
    df = df.assign(_k=key).sort_values('_k', ascending=False, kind='stable').drop(columns='_k')
    wr(df, p, f"{src} {', '.join(r['TRD_DD'][:10] for r in put)}")


PROG = {'차익': 'arbt', '비차익': 'nabt', '전체': 'whol'}
# KRX 칸 ← 한국투자 칸(꼬리), 곱할 수. 시험(2026-12-07 fosrc_probe4) 에서 확정된 날 KRX 값과 같았던 칸만 채운다(나머지는 빈칸).
PROG_COLS = {'ASK_TRDVOL': ('smtn_seln_vol', 1), 'BID_TRDVOL': ('smtn_shnu_vol', 1), 'NETBID_TRDVOL': ('smtn_ntby_qty', 1),
             'ASK_TRDVAL': ('smtn_seln_tr_pbmn', 1e6), 'BID_TRDVAL': ('smtn_shnu_tr_pbmn', 1e6), 'NETBID_TRDVAL': ('smtn_ntby_tr_pbmn', 1e6)}
PROG_OK = {'ASK_TRDVAL', 'BID_TRDVAL', 'NETBID_TRDVAL'}   # 시험 4: 금액 3칸만 같음(백만원 반올림), 수량 3칸은 한투가 천주 단위라 빈칸


def kis_program_get(k, days=45, day=None):
    """day 를 주면 그 하루만 묻는다"""
    a, b = (day, day) if day else (TODAY - dt.timedelta(days=days), TODAY)
    r = k.get(Q + 'comp-program-trade-daily', 'FHPPG04600001', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_MRKT_CLS_CODE': 'K',
              'FID_INPUT_DATE_1': a.strftime('%Y%m%d'), 'FID_INPUT_DATE_2': b.strftime('%Y%m%d')})
    rows = r.get('output') or r.get('output1') or []
    if isinstance(rows, dict): rows = [rows]
    out = {}
    for x in rows:
        d8 = str(x.get('stck_bsop_date', '')).strip()
        if len(d8) != 8: continue
        for nm, pre in PROG.items():
            out[(iso(d8), nm)] = {col: (None if num(x.get(f'{pre}_{tail}')) is None else num(x.get(f'{pre}_{tail}')) * mul) for col, (tail, mul) in PROG_COLS.items()}
    return out, f"{r.get('rt_cd')} {str(r.get('msg1', ''))[:50]}"


def kis_program(k, dv):
    got, msg = kis_program_get(k)
    if not got and msg.startswith('E'): log(f'program_daily: 한국투자 응답 없음 ({msg})'); return      # 연결 안 됨 — 하루씩 물어도 같음
    df, p = rd(dv, 'program_daily')
    if df is None: log('program_daily 없음 — 건너뜀'); return
    if '원본' not in df: df['원본'] = 'KRX 정보데이터시스템'                              # 2026-12-07: 한투 줄과 구분하려고 원본 칸을 더함(있던 줄은 모두 KRX)
    d = df['날짜'].str[:10]; kisrow = df['원본'].str.startswith(SRC_KIS); prov = (df['수집시각'].str[:10] == d) & ~kisrow
    # 2027-01-02 수리(evolve:shape-all|빈칸|reach/out/intra_table.csv): 12/29 저녁부터 한국투자가 기간으로 물어도 첫날 한 줄만 준다(시험 53214053361) — 12/29·12/30 이
    # '바꿀 날 없음'으로 조용히 빠짐. 최근 10거래일 가운데 줄이 없거나 그날 저녁 잠정값뿐인 날만 하루씩 다시 묻는다. 기간 응답이 예전처럼 오면 더 묻지 않는다.
    late = set(d[df['수집시각'].str[:10] > d]); miss = []
    for day in trading_days(dv, 10):
        ds = day.isoformat()
        if ds in late or (ds, '전체') in got or (day == TODAY and HM < 1540): continue
        one, msg = kis_program_get(k, day=day); one = {k_: v for k_, v in one.items() if k_[0] == ds}
        got.update(one)
        if not one: miss.append(f'{ds}({msg})')
        if msg.startswith('E'): break                                                    # 도중에 연결이 끊기면 더 묻지 않음(다음 실행이 이어 받음)
    if miss: log(f"program_daily: 한국투자에서 받지 못한 날 {', '.join(miss)} — 비워 둠(추정으로 채우지 않음)"); print('::warning::프로그램 매매 일별을 받지 못한 날이 있음', flush=True)
    put, drop = [], pd.Series(False, index=df.index)
    for ds in sorted({k_[0] for k_ in got}):
        if ds > TODAY.isoformat() or (ds == TODAY.isoformat() and HM < 1540): continue
        cur = df[d == ds]
        if len(cur) and not (kisrow[cur.index] | prov[cur.index]).all(): continue        # KRX 확정 줄은 그대로
        rows = []
        for nm in ('차익', '비차익', '전체'):
            v = got.get((ds, nm))
            if not v: continue
            rows.append({'날짜': ds, 'ITM_TP_NM': nm, **{c_: (fi(v[c_]) if c_ in PROG_OK else '') for c_ in PROG_COLS}, '수집시각': STAMP,
                         '원본': '한국투자(금액은 백만원 단위' + ('' if PROG_OK == set(PROG_COLS) else ' · 빈칸은 KRX 와 달라 확인 불가') + ')'})
        if len(rows) != 3: continue
        if len(cur) == 3 and kisrow[cur.index].all() and all(
                (cur[cur['ITM_TP_NM'] == r_['ITM_TP_NM']][list(PROG_COLS)].astype(str).values.tolist() == [[r_[c_] for c_ in PROG_COLS]]) for r_ in rows):
            continue
        drop |= d == ds; put += rows
    if not put: log('program_daily: 바꿀 날 없음'); return
    df = pd.concat([df[~drop], pd.DataFrame(put)], ignore_index=True).sort_values('날짜', kind='stable')
    wr(df, p, f"한국투자 {', '.join(sorted({r_['날짜'] for r_ in put}))}")


# ------------------------------------------------------------------ KRX 공개 API(아침)
def kopen(path, d8):
    """(행 목록 또는 None=오류, 사유). 빈 목록 = 아직 안 열림(D 일 자료는 D+1 아침)"""
    key = os.environ.get('KRX_API_KEY', ''); why = ''
    for i in range(3):
        try:
            r = requests.get(OPEN_URL + path, params={'basDd': d8}, headers={'AUTH_KEY': key, 'User-Agent': 'Mozilla/5.0'}, timeout=60)
            js = r.json()
            if r.status_code == 200 and isinstance(js, dict) and 'OutBlock_1' in js: return js.get('OutBlock_1') or [], ''
            why = f"http {r.status_code} {js.get('respCode') if isinstance(js, dict) else ''} {str(js.get('respMsg') if isinstance(js, dict) else '')[:60]}"
            if r.status_code in (401, 403): return None, why
        except Exception as e:
            why = repr(e)[:120]
        time.sleep(2 + 3 * i)
    return None, why


def open_front_row(fut, ds):
    """공개 API 선물 일별 → KRX fut_front_daily 한 줄(근월물 = 그날 상장된 코스피200 선물 가운데 가장 가까운 결제월, 주간)"""
    c = []
    for x in fut:
        m = re.fullmatch(r'코스피200 F (\d{6}) \(주간\)', str(x.get('ISU_NM', '')).strip())
        if m and x.get('PROD_NM') == '코스피200 선물' and x.get('MKT_NM') == '정규': c.append((m.group(1), x))
    if not c: return None
    ym, x = min(c, key=lambda t: t[0])
    return {'TRD_DD': f"{ds.replace('-', '/')} (주간)", 'ISU_CD': None, 'ISU_SRT_CD': str(x.get('ISU_CD', '')).strip(), 'ISU_NM': f'코스피200 F {ym}',
            'TDD_CLSPRC': f2(num(x.get('TDD_CLSPRC'))), 'FLUC_TP_CD': '', 'CMPPREVDD_PRC': f2(num(x.get('CMPPREVDD_PRC'))),
            'TDD_OPNPRC': f2(num(x.get('TDD_OPNPRC'))), 'TDD_HGPRC': f2(num(x.get('TDD_HGPRC'))), 'TDD_LWPRC': f2(num(x.get('TDD_LWPRC'))),
            'SETL_PRC': f2(num(x.get('SETL_PRC'))), 'ACC_TRDVOL': fi(num(x.get('ACC_TRDVOL'))), 'ACC_TRDVAL': fi(num(x.get('ACC_TRDVAL'))),
            'ACC_OPNINT_QTY': fi(num(x.get('ACC_OPNINT_QTY'))), '수집시각': STAMP, '원본': SRC_OPEN}


def open_spot(fut):
    v = [num(x.get('SPOT_PRC')) for x in fut if x.get('PROD_NM') == '코스피200 선물']
    v = [a for a in v if a]
    return v[0] if v and all(a == v[0] for a in v) else None


# deriv/collect.py 의 compact_chain_n · compact_chainw 와 같은 규칙(그 파일은 import 하는 순간 KRX 에 로그인하므로 옮겨 적음)
def compact_chain_n(df, n_exp=4, band=0.25):
    nm = df['ISU_NM'].astype(str)
    m = nm.str.extract(r'\s([CP])\s+(\d{6})\s+([\d.,]+)')
    df = df.assign(cp=m[0], ym=m[1], K=pd.to_numeric(m[2].str.replace(',', ''), errors='coerce'))
    df = df[df['cp'].notna()]
    n = lambda c: pd.to_numeric(df[c].astype(str).str.replace(',', '').replace({'-': None}), errors='coerce')
    df = df.assign(settle=n('SETL_PRC'), close=n('TDD_CLSPRC'), vol=n('ACC_TRDVOL'), oi=n('ACC_OPNINT_QTY'), spot=n('SPOT_PRC'))
    yms = sorted(df['ym'].dropna().unique())[:n_exp]
    for c in ('settle', 'spot'):
        if (df[c].fillna(0) == 0).all(): df[c] = float('nan')
    S = df['spot'].median()
    keep = df['ym'].isin(yms)
    if pd.notna(S) and S > 0: keep &= (df['K'] >= S * (1 - band)) & (df['K'] <= S * (1 + band))
    return df[keep][['날짜', 'cp', 'ym', 'K', 'settle', 'close', 'vol', 'oi', 'spot']]


def compact_chainw(df):
    nm = df['ISU_NM'].astype(str).str.strip()
    night = nm.str.contains(r'\(야간\)\s*$', regex=True)
    df = df[~night]; nm = nm[~night].str.replace(r'\s*\([^)]*\)\s*$', '', regex=True).str.strip()
    cp = nm.str.extract(r'(?:^|\s)([CP])(?:\s|$)')[0]
    K = pd.to_numeric(nm.str.extract(r'(\d[\d,]*(?:\.\d+)?)\s*$')[0].str.replace(',', ''), errors='coerce')
    exp = nm.str.replace(r'(?:^|\s)[CP](?:\s|$)', ' ', regex=True).str.replace(r'\d[\d,]*(?:\.\d+)?\s*$', '', regex=True).str.strip()
    df = df.assign(cp=cp, exp=exp, K=K)
    df = df[df['cp'].notna() & df['K'].notna()]
    n = lambda c: pd.to_numeric(df[c].astype(str).str.replace(',', '').replace({'-': None}), errors='coerce') if c in df else float('nan')
    df = df.assign(settle=n('SETL_PRC'), close=n('TDD_CLSPRC'), vol=n('ACC_TRDVOL'), oi=n('ACC_OPNINT_QTY'), spot=n('SPOT_PRC'))
    S = pd.to_numeric(df['spot'], errors='coerce').median() if len(df) else float('nan')
    if pd.notna(S) and S > 0: df = df[(df['K'] >= S * 0.8) & (df['K'] <= S * 1.2)]
    return df[['날짜', 'ISU_CD', 'ISU_NM', 'cp', 'exp', 'K', 'settle', 'close', 'vol', 'oi', 'spot']]


SETTLE_FROM = 'NXTDD_BAS_PRC'     # 공개 API 옵션에는 정산가 칸이 없다 — '다음 날 기준가'가 KRX 정산가와 같은지 fosrc_probe4 로 확인(다르면 None → 빈칸)
CHAINS = (('opt_chainx_daily', 'mon'), ('opt_chainwt_daily', 'wt'), ('opt_chainwm_daily', 'wm'))


def open_chains(opt, ds, spot, code_map=None):
    """공개 API 옵션 일별 → (월물, 위클리 목, 위클리 월) 표 — KRX 화면을 받아 정리하던 것과 같은 칸"""
    code_map = code_map or {}; rows = []
    for x in opt:
        nm = str(x.get('ISU_NM', '')).strip()
        if nm.endswith('(야간)'): continue
        srt = str(x.get('ISU_CD', '')).strip()
        rows.append({'날짜': ds, 'ISU_CD': code_map.get(srt) or (isin('KR4' + srt) if len(srt) == 8 else srt), 'ISU_NM': re.sub(r'\(정규\)\s*$', '(주간)', nm),
                     'TDD_CLSPRC': x.get('TDD_CLSPRC'), 'ACC_TRDVOL': x.get('ACC_TRDVOL'), 'ACC_OPNINT_QTY': x.get('ACC_OPNINT_QTY'),
                     'SETL_PRC': x.get(SETTLE_FROM) if SETTLE_FROM else '', 'SPOT_PRC': '' if spot is None else str(spot)})
    if not rows: return None, None, None
    raw = pd.DataFrame(rows); nm = raw['ISU_NM']
    return (compact_chain_n(raw[nm.str.startswith('코스피200 ')], 4, 0.25), compact_chainw(raw[nm.str.startswith('코스피위클리 ')]),
            compact_chainw(raw[nm.str.startswith('코스피위클리M ')]))


def chain_text(df):
    """dayloop 이 쓰던 글자 모양(거래량·미결제 정수, 나머지 실수, 빈 값은 빈칸)"""
    out = df.copy()
    for c in out.columns:
        if c in ('날짜', 'cp', 'ym', 'ISU_CD', 'ISU_NM', 'exp'): out[c] = out[c].astype(str); continue
        isint = c in ('vol', 'oi')
        out[c] = [('' if pd.isna(v) else (str(int(v)) if isint and float(v).is_integer() else repr(float(v)))) for v in out[c]]
    out['수집시각'] = STAMP
    return out


def chain_status(df, days):
    """날짜 → 'ok' / 'prov'(그날 저녁에 받은 잠정 줄) / 없음"""
    if df is None or not len(df): return {}
    d = df['날짜'].str[:10]; prov = df['수집시각'].str[:10] == d
    st = {}
    for ds in {x.isoformat() for x in days}:
        m = d == ds
        if m.any(): st[ds] = 'prov' if prov[m].all() else 'ok'
    return st


def open_fill(dv):
    if not os.environ.get('KRX_API_KEY'): log('KRX 공개 API 인증키 없음 — open 건너뜀'); return
    days = [d for d in trading_days(dv, 15) if d < TODAY]                               # D 일 자료는 D+1 아침에 열림
    ff, _ = rd(dv, 'fut_front_daily')
    fd = ff['TRD_DD'].str[:10].str.replace('/', '-') if ff is not None else pd.Series(dtype=str)
    fday = ff['TRD_DD'].str.contains('주간') if ff is not None else pd.Series(dtype=bool)
    need_f = []
    for x in days:
        ds = x.isoformat(); cur = ff[fday & (fd == ds)] if ff is not None else pd.DataFrame()
        if cur.empty or cur['원본'].str.startswith(SRC_KIS).any() or ((cur['수집시각'].str[:10] == ds) & ~cur['원본'].str.startswith(SRC_OPEN)).any():
            need_f.append(ds)
    tabs = {name: rd(dv, name) for name, _ in CHAINS}
    st = {name: chain_status(tabs[name][0], days) for name, _ in CHAINS}
    need_c = [x.isoformat() for x in days if st['opt_chainx_daily'].get(x.isoformat()) != 'ok'
              or 'prov' in (st['opt_chainwt_daily'].get(x.isoformat()), st['opt_chainwm_daily'].get(x.isoformat()))]
    todo = sorted(set(need_f) | set(need_c))
    log(f'공개 API 받을 날: 선물 근월물 {need_f or "없음"} · 옵션 행사가별 {need_c or "없음"}')
    if not todo: return
    code_map = {}
    for name in ('opt_chainwt_daily', 'opt_chainwm_daily'):
        t = tabs[name][0]
        if t is not None: code_map.update(dict(zip(t['ISU_CD'].str[3:11], t['ISU_CD'])))
    fronts, new = {}, {name: [] for name, _ in CHAINS}
    for ds in todo:
        fut, why = kopen('drv/fut_bydd_trd', ds.replace('-', ''))
        if fut is None: log(f'공개 API 선물 {ds} 오류 — 멈춤 ({why})'); break
        if not fut: log(f'공개 API {ds} 아직 안 열림 — 다음 실행에서'); break
        if ds in need_f:
            r = open_front_row(fut, ds)
            if r: fronts[ds] = r
            else: log(f'공개 API {ds} 코스피200 선물 주간 줄 없음')
        if ds in need_c:
            opt, why = kopen('drv/opt_bydd_trd', ds.replace('-', ''))
            if opt is None: log(f'공개 API 옵션 {ds} 오류 ({why})'); continue
            mon, wt, wm = open_chains(opt, ds, open_spot(fut), code_map)
            if mon is None or not len(mon): log(f'공개 API 옵션 {ds} 월물 행 없음 — 건너뜀'); continue
            for (name, _), t in zip(CHAINS, (mon, wt, wm)):
                s = st[name].get(ds)
                if name == 'opt_chainx_daily' or s in (None, 'prov'):
                    if t is not None and len(t): new[name].append((ds, chain_text(t)))
            log(f'공개 API 옵션 {ds}: 월물 {len(mon)} · 위클리 목 {0 if wt is None else len(wt)} · 위클리 월 {0 if wm is None else len(wm)}행')
        time.sleep(0.5)
    if fronts: put_front(dv, fronts, SRC_OPEN)
    for name, _ in CHAINS:
        if not new[name]: continue
        df, p = tabs[name]
        dates = [ds for ds, _ in new[name]]
        add = pd.concat([t for _, t in new[name]], ignore_index=True)
        if df is None: df = add.iloc[0:0]; p = os.path.join(dv, name + '.csv.gz')
        df = pd.concat([df[~df['날짜'].str[:10].isin(dates)], add[df.columns if len(df.columns) else add.columns]], ignore_index=True).sort_values('날짜', kind='stable')
        wr(df, p, f"{SRC_OPEN} {', '.join(dates)}")


IDX_CAND = {'k200_long': ['코스피200'], 'kospi_long': ['코스피', '코스피(외국주포함)']}


def open_index(dv):
    """2026-12-07(사용자 "kospi 시리즈 일별시세정보 신청완료" → 승인 확인): KRX 공개 API idx/kospi_dd_trd(D 일 자료는 D+1 아침)로
    k200_long·kospi_long 의 거래량·거래대금·상장시가총액을 채운다 — 한국투자 줄(빈칸)과 그날 저녁에 받은 KRX 잠정 줄이 대상.
    어느 지수 이름이 기존 KRX(pykrx) 값과 같은지는 실행마다 '확정된 KRX 줄' 하나와 세 칸을 대조해 정한다(같은 이름이 없으면 채우지 않음).
    시험 7(2026-12-07): 코스피200 은 확정된 날 세 칸 모두 같음(2020-01-02·11-27·12-03). 시·고·저·종도 공개 API 와 같은지 확인한 줄만 바꾼다."""
    days = [d for d in trading_days(dv, 15) if d < TODAY]
    for name, cands in IDX_CAND.items():
        df, p = rd(dv, name)
        if df is None: continue
        d = df['날짜'].str[:10]; kisrow = df['원본'].str.startswith(SRC_KIS); prov = (df['수집시각'].str[:10] == d) & ~kisrow & ~df['원본'].str.startswith(SRC_OPEN)
        need = [x.isoformat() for x in days if ((d == x.isoformat()) & (kisrow | prov)).any()]
        if not need: continue
        ref = df[~kisrow & ~prov & ~df['원본'].str.startswith(SRC_OPEN) & (d >= days[0].isoformat())]
        if not len(ref): log(f'{name}: 대조할 확정 KRX 줄이 없어 채우지 않음'); continue
        r0 = ref.iloc[-1]; rows, why = kopen('idx/kospi_dd_trd', r0['날짜'][:10].replace('-', ''))
        if rows is None: log(f'{name}: 공개 API 지수 일별 응답 없음({why}) — 승인 전이면 다음 실행에서'); return
        pick_nm = None
        for nm in cands:
            x = next((y for y in rows if str(y.get('IDX_NM', '')).replace(' ', '') == nm), None)
            if x and all(num(x.get(a)) == num(r0[c]) for a, c in (('ACC_TRDVOL', '거래량'), ('ACC_TRDVAL', '거래대금'), ('MKTCAP', '상장시가총액'))): pick_nm = nm; break
        if not pick_nm: log(f'{name}: 공개 API 이름 {cands} 가운데 {r0["날짜"][:10]} 확정 값과 같은 것이 없어 채우지 않음'); continue
        put = 0
        for ds in need:
            rows, why = kopen('idx/kospi_dd_trd', ds.replace('-', ''))
            if rows is None: log(f'{name} {ds}: 응답 없음({why})'); break
            if not rows: log(f'{name} {ds}: 아직 안 열림'); break
            x = next((y for y in rows if str(y.get('IDX_NM', '')).replace(' ', '') == pick_nm), None)
            px = next((y for y in rows if str(y.get('IDX_NM', '')).replace(' ', '') == cands[0]), None)   # 시·고·저·종 대조는 지수 이름 그대로(코스피는 거래량 등만 '외국주포함' 값과 같음 — 시험 7)
            i = df.index[(d == ds) & (kisrow | prov)]
            if x is None or px is None or not len(i): continue
            i = i[-1]
            if not all(abs((num(px.get(a)) or -1) - (num(df.at[i, c]) or -2)) < 0.006 for a, c in (('OPNPRC_IDX', '시가'), ('HGPRC_IDX', '고가'), ('LWPRC_IDX', '저가'), ('CLSPRC_IDX', '종가'))):
                log(f'{name} {ds}: 시·고·저·종이 공개 API 와 달라 채우지 않음'); continue
            for a_, c in (('ACC_TRDVOL', '거래량'), ('ACC_TRDVAL', '거래대금'), ('MKTCAP', '상장시가총액')): df.at[i, c] = str(int(num(x.get(a_))))
            df.at[i, '수집시각'] = STAMP; df.at[i, '원본'] = f'{SRC_OPEN}(거래량·거래대금·시가총액 — {pick_nm}) · 시가·고가·저가·종가 같음 확인'; put += 1
            time.sleep(0.3)
        if put: wr(df, p, f'{SRC_OPEN} 거래량·거래대금·시가총액 {put}일({pick_nm})')


# ------------------------------------------------------------------ 실행
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('modes', nargs='+', choices=['kis', 'open'])
    ap.add_argument('--deriv', required=True)
    a = ap.parse_args()
    log(f'시작 {a.modes} · {STAMP} · KRX 로그인 없음')
    if 'kis' in a.modes:
        k = kis_client()
        if k:
            for f in (kis_index, kis_front, kis_program):
                try: f(k, a.deriv)
                except Exception as e: log(f'{f.__name__} 실패: {e!r}'[:300])
            log(f'한국투자 호출 {k.calls}번 · 오류 {k.errors}')
    if 'open' in a.modes:
        try: open_fill(a.deriv)
        except Exception as e: log(f'open 실패: {e!r}'[:300])
        try: open_index(a.deriv)
        except Exception as e: log(f'open_index 실패: {e!r}'[:300])
    log('바뀐 파일: ' + ('; '.join(CHANGED) if CHANGED else '없음'))
    out = os.path.join(a.deriv, '..', 'out')
    if os.path.isdir(out):
        with open(os.path.join(out, f'log_open_{NOW:%Y%m%d_%H%M}.txt'), 'w', encoding='utf-8') as f: f.write('\n'.join(LOG))


if __name__ == '__main__':
    main()

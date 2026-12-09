#!/usr/bin/env python3
"""종목 패턴 — 자료 출처 시험(2026-12-09). 한국투자 조회만(주문·로그인 없음). 호출 약 60건, 초당 2건 이하.
무엇을 보나: 종목별 투자자 일별(12구분)·공매도 일별·대차 일별·신용 일별·프로그램 일별·일봉·장중 가집계·회원사 — 한 번에 몇 줄, 얼마나 거슬러 가는지, 이어받기(tr_cont) 되는지, 칸 이름.
결과는 로그와 /tmp/spprobe.json(작업 묶음)로만 남기고 저장소에는 쓰지 않는다. 키는 찍지 않는다."""
import json, os, sys, time
from datetime import date, timedelta
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from reach.kis import KIS, BASE
Q = '/uapi/domestic-stock/v1/quotations/'
OUT = {}


def raw(k, path, tr, params, cont=''):
    """헤더(tr_cont)까지 보는 조회 — 이어받기 시험용"""
    wait = k.gap - (time.time() - k._last)
    if wait > 0: time.sleep(wait)
    k._last = time.time(); k.calls += 1
    h = {"content-type": "application/json; charset=utf-8", "authorization": f"Bearer {k.token()}", "appkey": k.key, "appsecret": k.secret, "tr_id": tr, "custtype": "P"}
    if cont: h['tr_cont'] = cont
    try:
        r = k.s.get(BASE + path, timeout=20, params=params, headers=h)
        return r.json(), r.headers.get('tr_cont', '')
    except Exception as e:
        return {'rt_cd': 'E', 'msg1': repr(e)[:80]}, ''


def summ(name, j, cont=''):
    s = {'rt': j.get('rt_cd'), 'msg': (str(j.get('msg_cd', '')) + ' ' + str(j.get('msg1', '')))[:70], 'cont': cont, 'top': [x for x in j.keys() if x not in ('rt_cd', 'msg_cd', 'msg1')]}
    for key in ('output', 'output1', 'output2'):
        o = j.get(key)
        if o is None: continue
        rows = o if isinstance(o, list) else [o]
        rows = [r for r in rows if isinstance(r, dict)]
        if not rows: s[key] = {'rows': 0}; continue
        f = list(rows[0].keys()); dk = [x for x in f if x in ('stck_bsop_date', 'bsop_date', 'deal_date', 'stlm_date') or x.endswith('_date')]
        ds = sorted({r.get(dk[0]) for r in rows if dk and r.get(dk[0])}) if dk else []
        s[key] = {'rows': len(rows), 'date_key': dk[:3], 'first': ds[0] if ds else None, 'last': ds[-1] if ds else None, 'fields': f, 'sample0': rows[0], 'sample_last': rows[-1] if len(rows) > 1 else None}
    OUT[name] = s
    brief = {kk: ({x: v for x, v in vv.items() if x in ('rows', 'first', 'last', 'date_key')} if isinstance(vv, dict) else vv) for kk, vv in s.items() if kk not in ('top',)}
    print(f'■ {name}: {json.dumps(brief, ensure_ascii=False)}', flush=True)
    return s


def main():
    k = KIS(gap=0.55)
    if not k.ok(): print('키 없음'); return
    today = date.today(); d8 = today.strftime('%Y%m%d'); y1 = (today - timedelta(days=372)).strftime('%Y%m%d'); m3 = (today - timedelta(days=100)).strftime('%Y%m%d')
    codes = [('005930', '삼성전자'), ('247540', '에코프로비엠'), ('100250', '진양홀딩스')]
    for code, nm in codes:
        # 1) 종목별 투자자 일별(12구분) — 오늘 기준, 그리고 가장 이른 날 바로 앞 날짜로 이어받기
        j, c = raw(k, Q + 'investor-trade-by-stock-daily', 'FHPTJ04160001', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': d8, 'FID_ORG_ADJ_PRC': '', 'FID_ETC_CLS_CODE': ''})
        s = summ(f'{nm} 투자자일별 오늘', j, c)
        o2 = s.get('output2') or s.get('output1') or {}
        if o2.get('first'):
            prev = (date(int(o2['first'][:4]), int(o2['first'][4:6]), int(o2['first'][6:])) - timedelta(days=1)).strftime('%Y%m%d')
            j2, c2 = raw(k, Q + 'investor-trade-by-stock-daily', 'FHPTJ04160001', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': prev, 'FID_ORG_ADJ_PRC': '', 'FID_ETC_CLS_CODE': ''})
            summ(f'{nm} 투자자일별 이어받기({prev})', j2, c2)
            j3, c3 = raw(k, Q + 'investor-trade-by-stock-daily', 'FHPTJ04160001', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': d8, 'FID_ORG_ADJ_PRC': '', 'FID_ETC_CLS_CODE': ''}, cont='N')
            summ(f'{nm} 투자자일별 tr_cont=N', j3, c3)
        j, c = raw(k, Q + 'investor-trade-by-stock-daily', 'FHPTJ04160001', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': y1, 'FID_ORG_ADJ_PRC': '', 'FID_ETC_CLS_CODE': ''})
        summ(f'{nm} 투자자일별 1년전({y1})', j, c)
        # 2) 공매도 일별(기간)
        j, c = raw(k, Q + 'daily-short-sale', 'FHPST04830000', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': y1, 'FID_INPUT_DATE_2': d8})
        summ(f'{nm} 공매도 1년', j, c)
        j, c = raw(k, Q + 'daily-short-sale', 'FHPST04830000', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': y1, 'FID_INPUT_DATE_2': m3})
        summ(f'{nm} 공매도 1년전~100일전', j, c)
        # 3) 대차 일별(기간·이어받기 키)
        j, c = raw(k, Q + 'daily-loan-trans', 'HHPST074500C0', {'MRKT_DIV_CLS_CODE': '3', 'MKSC_SHRN_ISCD': code, 'START_DATE': y1, 'END_DATE': d8, 'CTS': ''})
        s = summ(f'{nm} 대차 1년', j, c)
        # 4) 신용 일별(결제일 기준)
        j, c = raw(k, Q + 'daily-credit-balance', 'FHPST04760000', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_COND_SCR_DIV_CODE': '20476', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': d8})
        s = summ(f'{nm} 신용 오늘', j, c)
        j, c = raw(k, Q + 'daily-credit-balance', 'FHPST04760000', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_COND_SCR_DIV_CODE': '20476', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': m3})
        summ(f'{nm} 신용 100일전', j, c)
        # 5) 프로그램 일별
        j, c = raw(k, Q + 'program-trade-by-stock-daily', 'FHPPG04650201', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': d8})
        summ(f'{nm} 프로그램 오늘', j, c)
        j, c = raw(k, Q + 'program-trade-by-stock-daily', 'FHPPG04650201', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': m3})
        summ(f'{nm} 프로그램 100일전', j, c)
        if code != '005930': continue
        # 6) 일봉(수정주가) — 한 번에 몇 줄
        j, c = raw(k, Q + 'inquire-daily-itemchartprice', 'FHKST03010100', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': y1, 'FID_INPUT_DATE_2': d8, 'FID_PERIOD_DIV_CODE': 'D', 'FID_ORG_ADJ_PRC': '0'})
        summ(f'{nm} 일봉 1년', j, c)
        # 7) 장중 외국인·기관 가집계(종목) · 회원사 · 투자자(최근 30일)
        j, c = raw(k, Q + 'investor-trend-estimate', 'HHPTJ04160200', {'MKSC_SHRN_ISCD': code})
        summ(f'{nm} 가집계', j, c)
        j, c = raw(k, Q + 'inquire-member', 'FHKST01010600', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code})
        summ(f'{nm} 회원사', j, c)
        j, c = raw(k, Q + 'inquire-investor', 'FHKST01010900', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code})
        summ(f'{nm} 투자자 최근', j, c)
        j, c = raw(k, Q + 'program-trade-by-stock', 'FHPPG04650101', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code})
        summ(f'{nm} 프로그램 장중', j, c)
    json.dump(OUT, open('/tmp/spprobe.json', 'w'), ensure_ascii=False, indent=1)
    print('호출', k.calls, '· 한도·오류', k.errors)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""테마 강세 — 자료 경로 시험(로그만 남김, 저장 없음). 손으로 부르거나 이 파일이 바뀌어 올라올 때만 돈다.
한국투자 여러 종목 시세(30종목 한 번에)·업종별 투자자·외국인/기관 가집계·일봉·과거 분봉이 어떤 칸으로 오는지, 전 종목 한 바퀴에 몇 초 걸리는지 본다. 키는 찍지 않는다."""
import json, os, sys, time, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from reach.kis import KIS
Q = '/uapi/domestic-stock/v1/quotations/'
M = json.load(open(os.path.join(ROOT, 'theme', 'data', 'themes.json'), encoding='utf-8'))
codes = sorted(M['stocks'], key=lambda c: -M['stocks'][c][3])
k = KIS(gap=0.3)


def show(tag, r, n=2):
    print('==', tag, '· rt_cd', r.get('rt_cd'), r.get('msg_cd'), str(r.get('msg1', ''))[:60], flush=True)
    for key in ('output', 'output1', 'output2'):
        o = r.get(key)
        if isinstance(o, dict): print('  ', key, 'dict', json.dumps(o, ensure_ascii=False)[:1500])
        elif isinstance(o, list):
            print('  ', key, 'list', len(o))
            for x in o[:n]: print('     ', json.dumps(x, ensure_ascii=False)[:1500])


def mult(cs, mkt):
    p = {}
    for i, c in enumerate(cs, 1): p[f'FID_COND_MRKT_DIV_CODE_{i}'] = mkt; p[f'FID_INPUT_ISCD_{i}'] = c
    return k.get(Q + 'intstock-multprice', 'FHKST11300006', p, tries=2)


for mkt in ('J', 'NX', 'UN'):
    r = mult(codes[:30], mkt); show('여러 종목 시세 ' + mkt, r, 2)
r = mult(['005930', '0004Y0', '999999', '086520'], 'J'); show('여러 종목 시세(없는 코드 섞음)', r, 4)
t0 = time.time(); ok = bad = rows = 0; c0 = k.calls; e0 = k.errors
for i in range(0, len(codes), 30):
    r = mult(codes[i:i + 30], 'J'); o = r.get('output') or []
    if r.get('rt_cd') == '0': ok += 1; rows += len(o)
    else: bad += 1
print(f'== 전 종목 한 바퀴: 종목 {len(codes)} · 성공 {ok}번 · 실패 {bad}번 · 받은 줄 {rows} · {time.time() - t0:.1f}초 · 호출 {k.calls - c0} · 한도 오류 {k.errors - e0}', flush=True)
for a, b in (('KSP', '0013'), ('KSQ', '1028'), ('KSP', '0001')):
    show(f'업종별 투자자 {a} {b}', k.get(Q + 'inquire-investor-time-by-market', 'FHPTJ04030000', {'FID_INPUT_ISCD': a, 'FID_INPUT_ISCD_2': b}, tries=2))
for code in ('0013', '1028'):
    show('업종 지수 ' + code, k.get(Q + 'inquire-index-price', 'FHPUP02100000', {'FID_COND_MRKT_DIV_CODE': 'U', 'FID_INPUT_ISCD': code}, tries=2))
for etc, srt in (('1', '0'), ('1', '1'), ('2', '0')):
    show(f'외국인·기관 가집계 구분{etc} 정렬{srt}', k.get(Q + 'foreign-institution-total', 'FHPTJ04400000', {'FID_COND_MRKT_DIV_CODE': 'V', 'FID_COND_SCR_DIV_CODE': '16449', 'FID_INPUT_ISCD': '0000',
                                                                                              'FID_DIV_CLS_CODE': '1', 'FID_RANK_SORT_CLS_CODE': srt, 'FID_ETC_CLS_CODE': etc}, tries=2), 2)
show('일봉 100개', k.get(Q + 'inquire-daily-itemchartprice', 'FHKST03010100', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': '005930', 'FID_INPUT_DATE_1': '20260601', 'FID_INPUT_DATE_2': '20261203',
                                                                             'FID_PERIOD_DIV_CODE': 'D', 'FID_ORG_ADJ_PRC': '0'}, tries=2), 2)
show('과거 분봉', k.get(Q + 'inquire-time-dailychartprice', 'FHKST03010230', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': '005930', 'FID_INPUT_HOUR_1': '153000', 'FID_INPUT_DATE_1': '20261201',
                                                                          'FID_PW_DATA_INCU_YN': 'N', 'FID_FAKE_TICK_INCU_YN': ''}, tries=2), 2)
show('당일 분봉', k.get(Q + 'inquire-time-itemchartprice', 'FHKST03010200', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': '005930', 'FID_INPUT_HOUR_1': '153000', 'FID_PW_DATA_INCU_YN': 'N', 'FID_ETC_CLS_CODE': ''}, tries=2), 2)
try:
    j = json.loads(urllib.request.urlopen(urllib.request.Request('https://m.stock.naver.com/api/stocks/theme?page=1&pageSize=100', headers={'User-Agent': 'Mozilla/5.0'}), timeout=20).read().decode())
    print('== 네이버 테마 목록(GitHub 서버에서):', len(j.get('groups') or []), '개 /', j.get('totalCount'), j.get('marketStatus'), (j.get('groups') or [{}])[0])
except Exception as e: print('== 네이버 테마 목록 실패', type(e).__name__, str(e)[:100])
print('호출 합계', k.calls, '한도·오류', k.errors)

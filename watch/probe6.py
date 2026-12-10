#!/usr/bin/env python3
"""관심 100칸 — 시험 6(2026-12-10 사용자 "전세계 지수도 추가"): 한국투자 해외지수(조회만, 주문 없음)
  야후에 없는 토픽스·지연 비교용. 해외지수 분봉 FHKST03030200(지금 값·체결 시각)·기간별 FHKST03030100(이름·전일 종가)에
  여러 코드 후보를 대어 보고 되는 코드만 찍는다."""
import os, sys, time
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from reach.kis import KIS
KST = timezone(timedelta(hours=9))
k = KIS(gap=0.25)
P = '/uapi/overseas-price/v1/quotations/'
C = ['.DJI', 'COMP', 'SPX', 'NDX', 'RUT', 'SOX', 'VIX', 'N225', 'NI225', 'NII@NI225', 'TPX', 'TOPIX', 'TPXN', 'JP#TPX', 'HSI', 'HSCE', 'SHANG', 'SHI',
     'SSEC', '000001', 'SZI', '399001', 'TWII', 'TWSE', 'NIFTY', 'SENSEX', 'AXJO', 'XJO', 'SX5E', 'STOXX50E', 'DAX', 'GDAXI', 'FTSE', 'UKX', 'CAC', 'FCHI', 'DXY', 'USDX']
print('지금', datetime.now(KST).strftime('%Y-%m-%d %H:%M:%S KST'))
today = datetime.now(KST).strftime('%Y%m%d'); ago = (datetime.now(KST) - timedelta(days=10)).strftime('%Y%m%d')
for c in C:
    r = k.get(P + 'inquire-daily-chartprice', 'FHKST03030100', {'FID_COND_MRKT_DIV_CODE': 'N', 'FID_INPUT_ISCD': c, 'FID_INPUT_DATE_1': ago, 'FID_INPUT_DATE_2': today, 'FID_PERIOD_DIV_CODE': 'D'}, tries=1)
    o1 = r.get('output1') or {}; o2 = r.get('output2') or []
    nm = o1.get('hts_kor_isnm'); px = o1.get('ovrs_nmix_prpr')
    if r.get('rt_cd') == '0' and (nm or (px and px not in ('0', '0.00'))):
        line = f"  {c:10} 이름 {nm} 지금 {px} 전일 {o1.get('ovrs_nmix_prdy_clpr')} {o1.get('prdy_ctrt')}% 일봉 {len(o2)} 최근 {(o2[0] if o2 else {}).get('stck_bsop_date')}"
        r2 = k.get(P + 'inquire-time-indexchartprice', 'FHKST03030200', {'FID_COND_MRKT_DIV_CODE': 'N', 'FID_INPUT_ISCD': c, 'FID_HOUR_CLS_CODE': '0', 'FID_PW_DATA_INCU_YN': 'Y'}, tries=1)
        b2 = r2.get('output2') or []
        line += f" · 분봉 {r2.get('rt_cd')} {len(b2)}개 첫 {(b2[0] if b2 else {}).get('stck_bsop_date')} {(b2[0] if b2 else {}).get('stck_cntg_hour')} {(b2[0] if b2 else {}).get('optn_prpr')}"
        print(line)
    else: print(f"  {c:10} 안 됨 {r.get('rt_cd')} {str(r.get('msg1'))[:40]}")
print('끝')

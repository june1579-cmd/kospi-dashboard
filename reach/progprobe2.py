# 2026-12-02 시험 2: 한국투자 종목별 프로그램 매매 — 시간대별에 날짜·시각 칸을 다르게 넣어 보고, 일별은 얼마나 거슬러 가는지(로그만, 저장 안 함)
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS
from reach.progprobe import show
k = KIS(gap=0.3); Q = '/uapi/domestic-stock/v1/quotations/'
sb = {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': '005930'}
for extra in ({'FID_INPUT_DATE_1': '20261127'}, {'FID_INPUT_DATE_1': '20261127', 'FID_INPUT_HOUR_1': '100000'}, {'FID_INPUT_HOUR_1': '100000'}, {'FID_ORG_ADJ_PRC': '', 'FID_INPUT_DATE_1': '2026-11-27'}):
    show(f'B 종목(시간대별) {extra}', k.get(Q + 'program-trade-by-stock', 'FHPPG04650101', dict(sb, **extra)))
for d in ('20261127', '20250102', '20200102', '20150102'):
    show(f'E 종목(일별) 기준일 {d}', k.get(Q + 'program-trade-by-stock-daily', 'FHPPG04650201', dict(sb, FID_INPUT_DATE_1=d)))

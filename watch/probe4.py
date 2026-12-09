#!/usr/bin/env python3
"""관심 100칸 — 시험 4(2026-12-10 사용자 "하이닉스 adr"): SK하이닉스 ADR(나스닥 SKHY)이 한국투자 해외 시세로 어떻게 오는지 + 원달러 값(조회만, 주문 없음)
  ① 해외 호가 HHDFS76200100(EXCD NAS) — last·base·dhms·10단계 잔량
  ② 해외 1분봉 HHDFS76950200 — 가장 새 봉 시각·값(한국 낮 야간 세션 체결이 오는지)
  ③ 해외 현재가상세 HHDFS76200200 — t_rate(당일환율)·t_xprc(원환산 가격)
  ④ 야후 KRW=X 1분 — 지금 원달러
  ⑤ 국내 SK하이닉스(000660) 지금 값 — 원화 환산 ADR(×10)과의 차이"""
import json, os, sys, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from reach.kis import KIS
k = KIS(gap=0.5)
P = '/uapi/overseas-price/v1/quotations/'
for ex in ('NAS', 'BAQ'):
    r = k.get(P + 'inquire-asking-price', 'HHDFS76200100', {'AUTH': '', 'EXCD': ex, 'SYMB': 'SKHY'}, tries=1)
    o1, o2 = r.get('output1') or {}, r.get('output2') or {}
    if isinstance(o2, list): o2 = o2[0] if o2 else {}
    print('① 호가', ex, r.get('rt_cd'), r.get('msg1'), {kk: o1.get(kk) for kk in ('rsym', 'last', 'base', 'dhms', 'curr', 'zdiv')},
          'bid', [o2.get(f'vbid{i}') for i in range(1, 11)], 'ask', [o2.get(f'vask{i}') for i in range(1, 11)], 'p1', o2.get('pbid1'), o2.get('pask1'))
for ex in ('NAS', 'BAQ'):
    r = k.get(P + 'inquire-time-itemchartprice', 'HHDFS76950200', {'AUTH': '', 'EXCD': ex, 'SYMB': 'SKHY', 'NMIN': '1', 'PINC': '1', 'NEXT': '', 'NREC': '5', 'FILL': '', 'KEYB': ''}, tries=1)
    o2 = r.get('output2') or []
    print('② 1분봉', ex, r.get('rt_cd'), r.get('msg1'), len(o2), [(x.get('kymd'), x.get('khms'), x.get('xymd'), x.get('xhms'), x.get('last'), x.get('evol')) for x in o2[:5]])
for ex in ('NAS', 'BAQ'):
    r = k.get(P + 'price-detail', 'HHDFS76200200', {'AUTH': '', 'EXCD': ex, 'SYMB': 'SKHY'}, tries=1)
    o = r.get('output') or {}
    print('③ 현재가상세', ex, r.get('rt_cd'), r.get('msg1'), {kk: o.get(kk) for kk in ('last', 'base', 'tvol', 't_xprc', 't_xdif', 't_xrat', 'p_xprc', 't_rate', 'p_rate', 'curr', 'e_icod', 'etyp_nm', 'shar')})
try:
    j = json.loads(urllib.request.urlopen(urllib.request.Request('https://query1.finance.yahoo.com/v8/finance/chart/KRW=X?interval=1m&range=1d', headers={'User-Agent': 'Mozilla/5.0'}), timeout=15).read())
    m = j['chart']['result'][0]['meta']; ts = j['chart']['result'][0].get('timestamp') or []
    print('④ 야후 KRW=X', m.get('regularMarketPrice'), m.get('regularMarketTime'), 'prev', m.get('chartPreviousClose'), '봉', len(ts), ts[-1] if ts else None)
except Exception as e: print('④ 야후 실패', type(e).__name__, str(e)[:120])
r = k.get('/uapi/domestic-stock/v1/quotations/inquire-price', 'FHKST01010100', {'FID_COND_MRKT_DIV_CODE': 'UN', 'FID_INPUT_ISCD': '000660'}, tries=1)
o = r.get('output') or {}
print('⑤ 000660', r.get('rt_cd'), o.get('stck_prpr'), o.get('prdy_ctrt'), o.get('stck_sdpr'))

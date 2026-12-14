#!/usr/bin/env python3
"""관심 100칸 — 시험(2026-12-14 09:28 점검): 통합 호가·체결(H0UNASP0·H0UNCNT0)이 한 줄도 안 오는 종목이 넥스트레이드에 없는 종목인지.
  조회만(REST). 웹소켓은 열지 않는다(모의 키 = 관심 100칸 수집, 실전 키 = 지금판이 쓰는 중).
  ① 종목 현재가를 시장 구분 J(KRX)·NX(넥스트레이드)·UN(통합)으로 — 넥스트레이드에 없는 종목이 NX 에서 어떻게 오는지
  ② 한국투자 넥스트레이드 종목 마스터(공개 파일)에 그 종목이 있는지"""
import io, os, sys, urllib.request, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from reach.kis import KIS

OK5 = ['005930', '000660', '009150', '000500', '042700']          # 통합 값이 오는 종목
NO5 = ['036930', '005935', '347850', '456010', '356680']          # 통합 값이 안 오는 종목
k = KIS(gap=0.4)
print('① 현재가 — 시장 구분별')
for c in OK5 + NO5:
    for mk in ('J', 'NX', 'UN'):
        r = k.get('/uapi/domestic-stock/v1/quotations/inquire-price', 'FHKST01010100', {'FID_COND_MRKT_DIV_CODE': mk, 'FID_INPUT_ISCD': c}, tries=1)
        o = r.get('output') or {}
        if not isinstance(o, dict): o = {}
        print(f"  {'오는' if c in OK5 else '안오는'} {c} {mk:2s} rt_cd {r.get('rt_cd')} {r.get('msg_cd')} {str(r.get('msg1', '')).strip()[:36]} · 현재가 {o.get('stck_prpr')} 시가 {o.get('stck_oprc')} 거래량 {o.get('acml_vol')} 필드 {len(o)}")
print('호출', k.calls, '한도 초과', k.errors)
print('② 넥스트레이드 종목 마스터')
for nm in ('nxt_kospi_code.mst.zip', 'nxt_kosdaq_code.mst.zip'):
    u = 'https://new.real.download.dws.co.kr/common/master/' + nm
    try:
        raw = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'watch-probe'}), timeout=60).read()
        z = zipfile.ZipFile(io.BytesIO(raw)); t = z.read(z.namelist()[0]).decode('cp949', errors='replace'); L = t.splitlines()
        codes = {x[0:9].strip() for x in L}
        print(f'  {nm}: {len(raw)}바이트 · {len(L)}줄 · 줄 길이 {sorted({len(x) for x in L})[:4]}')
        print('    오는 종목 있음', [c for c in OK5 if c in codes], '· 안오는 종목 있음', [c for c in NO5 if c in codes])
    except Exception as e:
        print(f'  {nm}: 못 받음 {type(e).__name__} {str(e)[:60]}')
print('끝.')

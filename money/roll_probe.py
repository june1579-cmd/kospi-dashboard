#!/usr/bin/env python3
"""선물 롤오버 자료 시험(로그만, 저장 없음) — 2026-12-10 만기일. 12월물·3월물 시세(거래량·미결제), 한국투자 선물 종목 마스터의 스프레드 코드, 스프레드 시세."""
import io, os, sys, zipfile, datetime as dt, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS, pick
KST = dt.timezone(dt.timedelta(hours=9)); print('시각', dt.datetime.now(KST).strftime('%H:%M:%S'))
k = KIS(gap=0.5)
P = '/uapi/domestic-futureoption/v1/quotations/inquire-price'
def q(code, div='F'):
    r = k.get(P, 'FHMIF10000000', {'FID_COND_MRKT_DIV_CODE': div, 'FID_INPUT_ISCD': code}, tries=2)
    o = r.get('output1') or r.get('output') or {}
    if isinstance(o, list): o = o[0] if o else {}
    keys = {kk: o.get(kk) for kk in o if any(s in kk for s in ('prpr', 'vol', 'otst', 'tr_pbmn', 'name', 'prdt', 'mrkt_basis', 'dprt', 'hts_kor'))}
    print(f'  {code}({div}) → {r.get("rt_cd")} {str(r.get("msg1",""))[:30]} | {keys}', flush=True)
    return o
print('■ 근월물·차월물 시세'); [q(c) for c in ('A01612', 'A01703', 'A01706')]
print('■ 한국투자 선물 종목 마스터')
for url in ('https://new.real.download.dws.co.kr/common/master/fo_idx_code_mts.mst.zip',):
    try:
        b = requests.get(url, timeout=30).content; z = zipfile.ZipFile(io.BytesIO(b))
        for nm in z.namelist():
            tx = z.read(nm).decode('cp949', 'replace').splitlines(); print(' ', nm, len(tx), '줄 | 앞 3줄:'); [print('    ', repr(l[:120])) for l in tx[:3]]
            hit = [l for l in tx if ('SP' in l or '스프레드' in l or l[:1] in ('4', 'D') or '|4' in l[:12] or 'D01' in l[:16])]
            print('  스프레드 후보', len(hit), '줄'); [print('    ', repr(l[:140])) for l in hit[:25]]
            k2 = [l for l in tx if 'A01612' in l or 'A01703' in l or '202612' in l]; print('  12월·3월물 줄'); [print('    ', repr(l[:140])) for l in k2[:8]]
    except Exception as e: print('  마스터 실패', type(e).__name__, str(e)[:120])
print('■ 스프레드 코드 짐작 시험')
for c in ('D01612703', 'D016C7030', 'D016C703', 'D0161273', '4016C703', 'D01612'):
    q(c)
print('■ 월물별 투자자 자료가 있는지(시장별 투자자 시세에 월물 코드)')
for a, b in (('K2I', 'A01612'), ('K2I', 'A01703'), ('K2I', 'F001')):
    r = k.get('/uapi/domestic-stock/v1/quotations/inquire-investor-time-by-market', 'FHPTJ04030000', {'FID_INPUT_ISCD': a, 'FID_INPUT_ISCD_2': b}, tries=2)
    o = r.get('output'); o = o[0] if isinstance(o, list) and o else (o or {})
    print(f'  {a}/{b} → {r.get("rt_cd")} {str(r.get("msg1",""))[:30]} | 외국인 계약 {o.get("frgn_ntby_qty")} 금액 {o.get("frgn_ntby_tr_pbmn")}', flush=True)
print('끝', dt.datetime.now(KST).strftime('%H:%M:%S'))

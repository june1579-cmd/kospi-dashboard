# 호가(매도 1·매수 1 호가와 잔량) 조회 시험 — 2026-12-07. 저장하지 않고 로그만 남긴다(조회 12번 안팎).
#   ETF: 주식현재가 호가/예상체결(FHKST01010200) · 선물·옵션: 선물옵션 시세호가(FHMIF10010000)
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS, front_code, weekly_codes, fut_now

k = KIS(gap=0.3)
if not k.ok(): print('키 없음'); sys.exit(0)


def show(tag, r):
    print('==', tag, '| rt_cd', r.get('rt_cd'), r.get('msg1', '')[:40])
    for nm in ('output', 'output1', 'output2'):
        o = r.get(nm)
        if isinstance(o, list): o = o[0] if o else {}
        if not o: continue
        ks = [x for x in o.keys() if any(s in x for s in ('askp', 'bidp', 'prpr', 'rsqn', 'hour', 'aspr'))]
        print('  ', nm, len(o), '칸 ·', {x: o[x] for x in ks[:16]})


for code in ('069500', '122630', '114800', '252670'):
    show('ETF ' + code, k.get('/uapi/domestic-stock/v1/quotations/inquire-asking-price-exp-ccn', 'FHKST01010200', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code}))
fc = front_code(); f = fut_now(k, fc); print('선물', fc, f.get('cur'))
show('선물 ' + str(fc), k.get('/uapi/domestic-futureoption/v1/quotations/inquire-asking-price', 'FHMIF10010000', {'FID_COND_MRKT_DIV_CODE': 'F', 'FID_INPUT_ISCD': fc}))
try:
    WK = weekly_codes(); F = f.get('cur') or 0
    for kind in ('owt', 'owm', 'om'):
        g = [x for x in WK if x[0] == kind]
        if not g: print(kind, '종목 없음'); continue
        e0 = min(x[4] for x in g); g = [x for x in g if x[4] == e0]
        K = min({x[3] for x in g}, key=lambda v: abs(v - F))
        for kk, sc, cp, K_, ex in [x for x in g if x[3] == K]:
            show(f'옵션 {kind} {sc} {cp} {K_} {ex}', k.get('/uapi/domestic-futureoption/v1/quotations/inquire-asking-price', 'FHMIF10010000', {'FID_COND_MRKT_DIV_CODE': 'O', 'FID_INPUT_ISCD': sc}))
except Exception as e:
    print('옵션 시험 실패', repr(e)[:200])
print('호출', k.calls, '오류', k.errors)

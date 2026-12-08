# 미국 23시간 거래(2026-12-07~) 시험 — 한국투자 해외 시세가 세션마다(야간 11~18시 · 프리 18~23:30 · 정규 · 애프터 06~10시, 한국 겨울 시각) 무엇을 주는지 본다.
# 저장하지 않고 로그만 남긴다(조회 60번 안팎, 읽기만 — 주문·계좌 조회 없음). 워크플로 reach-probe 에서 script=usx_probe.py 로 손으로만 돌린다.
#   ① 해외주식 현재체결가(HHDFS00000300): 거래소 칸 EXCD 를 정규(NAS·NYS·AMS)와 주간거래(BAQ·BAY·BAA) 둘 다로 불러 값·시각이 어떻게 다른지
#   ② 해외주식 분봉(HHDFS76950200, 5분): 오늘 한국 11~18시(미국 야간 세션) 봉이 들어 있는지, 어느 거래소 칸에 들어 있는지
#   ③ 해외선물 현재가(HHDFC55010000): 미국 지수 선물(ES·NQ)을 이 키로 받을 수 있는지(안 되면 '받을 수 없음'으로 적기만)
import os, sys
from datetime import datetime
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS

KST = ZoneInfo('Asia/Seoul'); NY = ZoneInfo('America/New_York')
k = KIS(gap=0.25)
if not k.ok(): print('키 없음'); sys.exit(0)
now = datetime.now(KST); print('지금', now.strftime('%Y-%m-%d %H:%M:%S KST'), '·', datetime.now(NY).strftime('%m-%d %H:%M 뉴욕'))
SYMS = [('QQQ', 'NAS', 'BAQ'), ('NVDA', 'NAS', 'BAQ'), ('SOXX', 'NAS', 'BAQ'), ('MU', 'NAS', 'BAQ'), ('SPY', 'AMS', 'BAA'), ('TSM', 'NYS', 'BAY')]
P = '/uapi/overseas-price/v1/quotations/'


def short(r): return f"rt_cd={r.get('rt_cd')} {r.get('msg_cd', '')} {str(r.get('msg1', '')).strip()[:60]}"


print('\n① 현재체결가(정규 칸 ↔ 주간거래 칸)')
for sym, ex, dx in SYMS:
    for e in (ex, dx):
        r = k.get(P + 'price', 'HHDFS00000300', {'AUTH': '', 'EXCD': e, 'SYMB': sym}, tries=2); o = r.get('output') or {}
        print(f"  {sym:5s} {e}: {short(r)} | 지금 {o.get('last')} · 기준(전일) {o.get('base')} · 등락률 {o.get('rate')} · 거래량 {o.get('tvol')} · 주문가능 {o.get('ordy')} · 소수 {o.get('zdiv')}")
    r = k.get(P + 'price-detail', 'HHDFS76200200', {'AUTH': '', 'EXCD': dx, 'SYMB': sym}, tries=2); o = r.get('output') or {}
    print(f"        상세({dx}): {short(r)} | 지금 {o.get('last')} · 시가 {o.get('open')} · 고가 {o.get('high')} · 저가 {o.get('low')} · 전일 {o.get('base')} · 칸 수 {len(o)}")

print('\n② 5분봉 — 오늘 한국 11~18시(미국 야간 세션) 봉이 있는지')
today = now.strftime('%Y%m%d')
for sym, ex, dx in SYMS[:3] + SYMS[4:5]:
    for e in (ex, dx):
        r = k.get(P + 'inquire-time-itemchartprice', 'HHDFS76950200', {'AUTH': '', 'EXCD': e, 'SYMB': sym, 'NMIN': '5', 'PINC': '1', 'NEXT': '', 'NREC': '120', 'FILL': '', 'KEYB': ''}, tries=2)
        b = r.get('output2') or []; o1 = r.get('output1') or {}
        if not b: print(f"  {sym:5s} {e}: {short(r)} | 봉 없음 · output1 {dict(list(o1.items())[:6])}"); continue
        ks = sorted((x.get('kymd', '') + x.get('khms', ''), x.get('xymd', '') + x.get('xhms', ''), x.get('last'), x.get('evol')) for x in b)
        day = [x for x in ks if x[0][:8] == today and '110000' <= x[0][8:] < '180000']
        seg = {}
        for x in ks:
            h = x[0][8:10]; seg[x[0][4:8] + ' ' + h + '시'] = seg.get(x[0][4:8] + ' ' + h + '시', 0) + 1
        print(f"  {sym:5s} {e}: {short(r)} | 봉 {len(ks)}개 · 한국 {ks[0][0][4:12]} ~ {ks[-1][0][4:12]} (현지 {ks[0][1][4:12]} ~ {ks[-1][1][4:12]}) · 오늘 11~18시 봉 {len(day)}개"
              + (f" [{day[0][0][8:12]} {day[0][2]} → {day[-1][0][8:12]} {day[-1][2]}, 거래량 합 {sum(int(float(x[3] or 0)) for x in day)}]" if day else ''))
        print('        시간대별 봉 수:', ' '.join(f'{a}:{n}' for a, n in sorted(seg.items())[-14:]))

print('\n③ 해외선물 현재가(이 키로 받을 수 있는지)')
for code in ('ESZ26', 'NQZ26', 'ESH27'):
    r = k.get('/uapi/overseas-futureoption/v1/quotations/inquire-price', 'HHDFC55010000', {'SRS_CD': code}, tries=1); o = r.get('output1') or r.get('output') or {}
    print(f"  {code}: {short(r)} | 지금 {o.get('last_price')} · 전일 {o.get('prev_price')} · 체결 시각 {o.get('last_date', '')} {o.get('last_time', '')} · 칸 수 {len(o)}")
print('\n끝 — 조회', k.calls, '번 · 오류', k.errors)

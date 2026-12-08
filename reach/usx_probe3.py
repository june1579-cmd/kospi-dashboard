# -*- coding: utf-8 -*-
"""미국 낮 시세 실시간 중계(U-1208-7 ①)에 쓸 조회 시험(2026-12-09) — 조회만, 저장·중계 없음.
  ① 분봉 조회에서 NREC 를 줄이면 가장 새 봉만 오는가 ② 현재체결가(HHDFS00000300)가 주는 값과 시각 ③ 한 번 조회에 걸리는 시간"""
import os, sys, time, json
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS
KST = timezone(timedelta(hours=9)); P = '/uapi/overseas-price/v1/quotations/'
k = KIS(gap=0.5)
if not k.ok(): print('키 없음'); sys.exit(0)
print('지금', datetime.now(KST).strftime('%Y-%m-%d %H:%M:%S KST'))
for sym, ex in (('QQQ', 'NAS'), ('SOXX', 'NAS'), ('NVDA', 'NAS'), ('MU', 'NAS')):
    for nrec in ('2', '1', '120'):
        t0 = time.time()
        r = k.get(P + 'inquire-time-itemchartprice', 'HHDFS76950200', {'AUTH': '', 'EXCD': ex, 'SYMB': sym, 'NMIN': '1', 'PINC': '1', 'NEXT': '', 'NREC': nrec, 'FILL': '', 'KEYB': ''}, tries=3)
        o2 = r.get('output2') or []; o1 = r.get('output1') or {}
        print(f"{sym} 분봉 NREC={nrec}: rt_cd {r.get('rt_cd')} · {len(o2)}봉 · {time.time() - t0:.2f}초 · 응답 {len(json.dumps(r))}자 · 첫 봉 { {a: o2[0].get(a) for a in ('tymd', 'xymd', 'xhms', 'kymd', 'khms', 'open', 'last', 'evol')} if o2 else None}")
        if nrec == '2' and len(o2) > 1: print('      둘째 봉', {a: o2[1].get(a) for a in ('xhms', 'khms', 'last', 'evol')}, '· output1', {a: o1.get(a) for a in ('stim', 'etim', 'sktm', 'ektm', 'next', 'more', 'nrec')})
    t0 = time.time(); r = k.get(P + 'price', 'HHDFS00000300', {'AUTH': '', 'EXCD': ex, 'SYMB': sym}, tries=3); o = r.get('output') or {}
    print(f"{sym} 현재체결가: rt_cd {r.get('rt_cd')} · {time.time() - t0:.2f}초 · { {a: o.get(a) for a in ('last', 'base', 'rate', 'diff', 'tvol', 'tamt', 'ordy', 'zdiv', 'rsym')} }")
    t0 = time.time(); r = k.get(P + 'price-detail', 'HHDFS76200200', {'AUTH': '', 'EXCD': ex, 'SYMB': sym}, tries=3); o = r.get('output') or {}
    print(f"{sym} 현재가상세: rt_cd {r.get('rt_cd')} · {time.time() - t0:.2f}초 · { {a: o.get(a) for a in ('last', 'base', 'open', 'high', 'low', 'tvol', 't_xprc', 't_xdif', 't_xrat', 'p_xprc', 'p_xrat', 'e_ordyn', 'e_hogau', 'curr')} }")
print('조회', k.calls, '번 · 한도 초과 응답', k.errors)

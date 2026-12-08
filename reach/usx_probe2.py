# 미국 23시간 거래 시험 2 — 한국투자 해외 분봉의 이어 받기(NEXT·KEYB) 방식, 1분봉이 며칠 전까지 있는지, 거래일 칸(tymd) 뜻, 정규장 마감 봉 모양을 본다. 저장 없음·읽기만.
import os, sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS

k = KIS(gap=0.25)
if not k.ok(): print('키 없음'); sys.exit(0)
U = '/uapi/overseas-price/v1/quotations/inquire-time-itemchartprice'


def page(ex, sym, nmin, keyb='', nxt=''):
    r = k.get(U, 'HHDFS76950200', {'AUTH': '', 'EXCD': ex, 'SYMB': sym, 'NMIN': str(nmin), 'PINC': '1', 'NEXT': nxt, 'NREC': '120', 'FILL': '', 'KEYB': keyb}, tries=2)
    return r, (r.get('output2') or []), (r.get('output1') or {})


def span(b):
    ks = sorted(x['kymd'] + x['khms'] for x in b); xs = sorted(x['xymd'] + x['xhms'] for x in b)
    return f"{len(b)}개 · 한국 {ks[0][4:12]}~{ks[-1][4:12]} · 현지 {xs[0][4:12]}~{xs[-1][4:12]}"


r, b, o1 = page('NAS', 'QQQ', 1)
print('① 1분봉 첫 쪽:', r.get('rt_cd'), span(b) if b else '없음', '| output1', {a: o1.get(a) for a in ('stim', 'etim', 'sktm', 'ektm', 'next', 'more', 'nrec')})
print('   봉 칸 이름:', sorted(b[0].keys()) if b else None)
print('   맨 앞 두 줄:', [{a: x.get(a) for a in ('tymd', 'xymd', 'xhms', 'kymd', 'khms', 'open', 'high', 'low', 'last', 'evol', 'eamt')} for x in b[:2]])
first = min(b, key=lambda x: x['xymd'] + x['xhms']) if b else None
for name, key in (('현지 시각 − 1분', None), ('한국 시각 − 1분', None)):
    if not first: break
    if name.startswith('현지'): t = datetime.strptime(first['xymd'] + first['xhms'], '%Y%m%d%H%M%S') - timedelta(minutes=1)
    else: t = datetime.strptime(first['kymd'] + first['khms'], '%Y%m%d%H%M%S') - timedelta(minutes=1)
    r2, b2, o2 = page('NAS', 'QQQ', 1, keyb=t.strftime('%Y%m%d%H%M%S'), nxt='1')
    print(f'② 둘째 쪽(KEYB = {name} = {t:%Y%m%d%H%M%S}):', r2.get('rt_cd'), r2.get('msg1', '')[:40], span(b2) if b2 else '없음')

print('③ 1분봉을 현지 시각 KEYB 로 거슬러 올라가기(QQQ · 최대 60쪽)')
cur = first; allb = list(b); n = 1
while cur and n < 60:
    t = datetime.strptime(cur['xymd'] + cur['xhms'], '%Y%m%d%H%M%S') - timedelta(minutes=1)
    r2, b2, o2 = page('NAS', 'QQQ', 1, keyb=t.strftime('%Y%m%d%H%M%S'), nxt='1')
    if not b2: print('   더 없음 —', r2.get('rt_cd'), r2.get('msg1', '')[:50]); break
    nb = min(b2, key=lambda x: x['xymd'] + x['xhms'])
    if nb['xymd'] + nb['xhms'] >= cur['xymd'] + cur['xhms']: print('   더 거슬러 가지 않음(같은 쪽이 다시 옴)'); break
    allb += b2; cur = nb; n += 1
days = {}
for x in allb: days[x['kymd']] = days.get(x['kymd'], 0) + 1
print('   받은 쪽', n, '· 봉', len(allb), '· 한국 날짜별 봉 수', dict(sorted(days.items())))
ty = {}
for x in allb:
    h = int(x['xhms'][:2]); seg = '야간(21~04)' if h >= 21 or h < 4 else '프리' if (h, int(x['xhms'][2:4])) < (9, 30) else '정규' if h < 16 else '애프터' if h < 20 else '쉬는(20~21)'
    key = (x['xymd'], seg, x['tymd']); ty[key] = ty.get(key, 0) + 1
print('④ 현지 날짜·세션별 거래일 칸(tymd):')
for (xd, seg, td), c in sorted(ty.items()): print(f'   현지 {xd} {seg:9s} → 거래일 {td} · {c}봉')
print('⑤ 정규장 마감 무렵 봉(현지 15:57~16:03):')
for x in sorted(allb, key=lambda x: x['xymd'] + x['xhms']):
    if '155700' <= x['xhms'] <= '160300': print('   ', x['xymd'], x['xhms'], '종가', x['last'], '거래량', x['evol'])
print('⑥ 5분봉을 멀리 거슬러 올라가기(NVDA · 며칠 전까지 있는지, 최대 45쪽)')
r, b, o1 = page('NAS', 'NVDA', 5); cur = min(b, key=lambda x: x['xymd'] + x['xhms']) if b else None; n = 1; oldest = cur
while cur and n < 45:
    t = datetime.strptime(cur['xymd'] + cur['xhms'], '%Y%m%d%H%M%S') - timedelta(minutes=5)
    r2, b2, o2 = page('NAS', 'NVDA', 5, keyb=t.strftime('%Y%m%d%H%M%S'), nxt='1')
    if not b2: print('   더 없음 —', r2.get('rt_cd'), r2.get('msg1', '')[:50]); break
    nb = min(b2, key=lambda x: x['xymd'] + x['xhms'])
    if nb['xymd'] + nb['xhms'] >= cur['xymd'] + cur['xhms']: print('   더 거슬러 가지 않음'); break
    cur = nb; n += 1
print('   받은 쪽', n, '· 가장 오래된 봉: 한국', cur['kymd'] if cur else None, cur['khms'] if cur else None)
print('끝 — 조회', k.calls, '번 · 오류', k.errors)

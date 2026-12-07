# 옵션 '그날 만기 계열' 지난 분봉이 한국투자에 남아 있는지 시험(2026-12-07). 저장하지 않고 로그만 남긴다(조회 40번 안쪽, 천천히).
#   paper/collect_opt0.py 가 지난 1년치 만기일 계열을 받기 전에, 이미 만기가 지난 종목 코드로도 분봉이 나오는지 확인한다.
#   날짜 6개(오늘·가장 가까운 만기일·한 달 전·석 달 전·여섯 달 전·가장 오래된 날) × 가운데 행사가의 콜·풋.
import json, os, sys
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from reach.kis import KIS
from reach.bars import fut_bars, FQ
from paper.collect_opt0 import plan

k = KIS(gap=0.35)
if not k.ok(): print('키 없음'); sys.exit(0)
now = datetime.now(ZoneInfo('Asia/Seoul')); today = now.date().isoformat()
hol = set(json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8'))['holidays'])
P = plan(os.path.join(ROOT, '_deriv', 'deriv', 'data'), hol)
ds = sorted(d for d in P if P[d]); past = [d for d in ds if d < today]      # 종목을 만들 수 없는 날(행사가 1000 이상 월물)은 뺀다
print('만기일', len(ds), '일', ds[0], '~', ds[-1], '| 지금', now.strftime('%Y-%m-%d %H:%M'))


def near(target):
    return min(past, key=lambda d: abs((datetime.fromisoformat(d) - datetime.fromisoformat(target)).days))


from datetime import timedelta
pick = []
if today in ds: pick.append(today)
pick.append(past[-1])
for back in (30, 90, 180): pick.append(near((now.date() - timedelta(days=back)).isoformat()))
pick.append(past[0])
seen = []
for d in pick:
    if d in seen: continue
    seen.append(d)
    rows = P[d]; Ks = sorted({r[3] for r in rows}); mid = Ks[len(Ks) // 2]
    kinds = sorted({r[0] for r in rows})
    print(f"\n{d} · 계열 {kinds} · 종목 {len(rows)} · 행사가 {Ks[0]}~{Ks[-1]} · 가운데 {mid}")
    for kind in kinds:
        for knd, code, cp, K in [r for r in rows if r[0] == kind and r[3] == mid]:
            r = k.get(FQ, 'FHKIF03020200', {'FID_COND_MRKT_DIV_CODE': 'O', 'FID_INPUT_ISCD': code, 'FID_HOUR_CLS_CODE': '60', 'FID_PW_DATA_INCU_YN': 'Y',
                                            'FID_FAKE_TICK_INCU_YN': 'N', 'FID_INPUT_DATE_1': d.replace('-', ''), 'FID_INPUT_HOUR_1': '154500'}, tries=2)
            o2 = [x for x in (r.get('output2') or []) if x.get('stck_cntg_hour')]
            same = [x for x in o2 if x.get('stck_bsop_date') == d.replace('-', '')]
            dates = sorted({x.get('stck_bsop_date') for x in o2})
            print(f"  {knd} {code} {cp} {K}: rt_cd {r.get('rt_cd')} {r.get('msg_cd')} {str(r.get('msg1'))[:40]} | output2 {len(o2)}줄 · 그날 {len(same)}줄 · 들어 있는 날짜 {dates[:3]}{'…' if len(dates) > 3 else ''}"
                  + (f" · 시각 {min(x['stck_cntg_hour'] for x in same)}~{max(x['stck_cntg_hour'] for x in same)} · 마지막 값 {same[0].get('futs_prpr')}" if same else ''))
            b = fut_bars(k, code, d.replace('-', ''), 'O', '154500', '084500', maxcalls=2)
            print(f"     fut_bars → {'None(오류)' if b is None else str(len(b)) + '봉'}" + (f" {b[0][0]}~{b[-1][0]} 거래량 합 {sum(x[5] or 0 for x in b):.0f}" if b else ''))
print('\n호출', k.calls, '오류', k.errors)

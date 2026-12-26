# 모의투자 연구소 — '10시 이후 선물' 창 자료(2026-12-26 사용자 요청 "상단에 10시 이후 선물 … 자세히 볼수 있는 창 · 지금까지 모의 거래 내역 그래프와 매일 그래프 · 수익률 비교 평가 ·
#   삼성전자와 삼성전자 주식 선물도 선택해서"). paper/run.py 가 계산 끝에 부른다 — 여기서 틀려도 본 계산·장부 저장은 그대로 간다(run.py 가 감싼다).
#   만드는 것 ① after10.json = 날마다의 신호·들어간 값·나오는 법마다(종가 · 3번 크기 5 · 7번 크기 4)의 결과, 등록·실전 시작일, 실전 장부 줄, 정해 둔 확인(연구 S-1224 덧붙임 7 ⑨),
#                날마다 10:00 의 외국인 선물 매수·매도 계약 수(vol10 — 첫 그래프 말풍선과 날짜 카드에 보임)
#             ② after10_days.json = 최근 KEEP 거래일의 분 단위 값(그래프용): 선물 외국인 누적과 대상마다의 1분 종가
#   계산은 에이전트와 같은 함수(agents.a10_plan_day → core.simulate)라 장부에 적히는 값과 같다. 다만 장부는 '지금 쓰는 설정' 하나만 적고, 여기는 모든 크기를 함께 보여 준다.
#   등록 전(실전 시작일 앞) 날짜는 지난 자료로 계산한 값이며 실전 기록이 아니다 — 그 구분(live)을 날마다 적는다.
import numpy as np
from paper import agents as A
from paper import a10lib as L
from paper.core import C, simulate

KEEP = 60                                                  # 그래프용 분 단위 값을 남기는 거래일 수(거래 기록은 모두 남긴다)
# 주식선물 임시 비용: 잠금 규칙(rules.json)에 cost.sfut 이 아직 없을 때 창에 '확인 중'으로만 보이는 값(장부·등급에는 쓰지 않음 — core.Data._mk 가 규칙 없이는 거래하지 않는다).
SFUT_TRY = dict(fee_pct=0.01, sell_tax_pct=0.0, slip_ticks=1, src='온라인 주식선물 수수료 0.005~0.0098%(증권사 수수료 안내) 가운데 0.01% · 거래세 없음 · 호가 단위는 주식과 같은 표')
TG = [('fut', '코스피200 선물', 250000, '1계약'), ('sam', '삼성전자', 100, '100주'), ('sf', '삼성전자 주식선물', 100, '10계약(100주)')]
CONFIRM = dict(start='2026-12-28', days=20, need=15, skip=['2027-01-04'],
               rule='연구 S-1224 덧붙임 7 ⑨(2026-12-24 에 미리 정함 — 바꾸지 않음): 12-28 부터 20거래일 동안 10:00 의 외국인 선물 누적 부호와 삼성전자 10:00→종가 방향이 15일 이상 같으면 통과, 아니면 버림. '
                    '2027-01-04(개장식으로 늦게 여는 날)는 빼고, 10:00 기록이 끊긴 날도 빼고 그만큼 뒤로 미룸. 코스피200 선물은 참고로 같이 셈.')
hm = lambda t: f'{int(t) // 10000:02d}:{int(t) // 100 % 100:02d}'
mm = lambda t: int(t) // 10000 * 60 + int(t) // 100 % 100                # HHMMSS → 자정부터 센 분
r2 = lambda v: None if v is None or v != v else round(float(v), 2)
r4 = lambda v: None if v is None or v != v else round(float(v), 4)
num = lambda v: None if v is None else (int(v) if float(v).is_integer() else round(float(v), 2))      # 그래프용 값: 정수면 정수로(파일을 작게)


def _day(X, tg, d):
    inst = A.A10_TGT[tg][0]
    if tg == 'sf' and 'sfut' not in C: return X.sfut_day(inst[5:], d, cost=SFUT_TRY)
    return X.day(inst, d)


def _cost(day): return day.cost or C['fut' if day.cls == 'fut' else day.cls]


def _won(day, r, side, mult):
    """정한 수량(mult)으로 거래했을 때의 손익(원): 값 차이 − 수수료(들어갈 때·나올 때) − 거래세(나올 때)"""
    cc = _cost(day)
    return int(round(side * (r['px_out'] - r['px_in']) * mult - (r['px_in'] + r['px_out']) * mult * cc['fee_pct'] / 100 - r['px_out'] * mult * cc['sell_tax_pct'] / 100))


def _exit(day, fl, tg, how, size, mult, sub=False):
    """나오는 법 하나의 결과: [나온 시각, 나온 값, 순수익 %, 손익 원, 까닭(c 종가 · p 꺾임 확인 · b 수급 신호), 기준이 된 시각, 기준 값] 또는 None"""
    pl = A.a10_plan_day(day, fl, tg, how, size, sub)
    if pl is None: return None
    r = simulate(day, pl['side'], pl['t_in'], pl['t_out'])
    if r is None: return None
    side = pl['side']; why = {'close': 'c', 'pull': 'p', 'back': 'b'}[pl['a10']['why']]; et = ev = None
    k0 = int(np.searchsorted(day.t, L.T_IN, 'left'))
    if why == 'p':                                           # 꺾임의 기준이 된 고점(저점)과 그 시각
        j = L.pull_bar(day.t, day.h, day.l, k0, side, size); seg = (day.h if side > 0 else day.l)[k0:j]
        i = int(seg.argmax() if side > 0 else seg.argmin()); et, ev = hm(day.t[k0 + i]), float(seg[i])
    elif why == 'b':                                         # 수급의 기준이 된 최고(최저) 누적과 그 분
        m = L.back_minute(fl[0], fl[1], side, size, pl['a10']['v0']); ms, x = L.minute_vals(fl[0], fl[1], L.M_START, m)
        xs = np.where(np.isnan(x), -np.inf if side > 0 else np.inf, x); i = int(xs.argmax() if side > 0 else xs.argmin())
        ref = float(xs[i]); v0 = pl['a10']['v0']
        if (side > 0 and v0 >= ref) or (side < 0 and v0 <= ref): et, ev = '10:00', float(v0)
        else: et, ev = f'{int(ms[i]) // 60:02d}:{int(ms[i]) % 60:02d}', ref
    return (pl, r, [hm(r['t_out']), r['px_out'], r['net'], _won(day, r, side, mult), why, et, ev])


def _stat(rows):
    """[(날짜, 순수익 %, 원)] → 거래 수 · 이긴 수 · 합계 · 원 합계 · 가장 나쁜·좋은 거래"""
    if not rows: return dict(n=0, win=0, sum=0.0, won=0, worst=None, best=None)
    x = [r[1] for r in rows]
    return dict(n=len(x), win=int(sum(1 for v in x if v > 0)), sum=r4(sum(x)), won=int(sum(r[2] for r in rows)), worst=r4(min(x)), best=r4(max(x)))


def build(X, dates, now, reg, frm_agent, agents_out, live):
    """돌려주는 것: (after10.json 내용, after10_days.json 내용)"""
    ds = [d for d in dates if d >= A.A10_FROM]; last = dates[-1]
    ids = [a['id'] for a in A.A10_AGENTS]; info = {a['id']: a for a in agents_out if a['id'] in ids}
    live_from = max([frm_agent.get(i) for i in ids if frm_agent.get(i)] or ['9999-12-31'])          # 이 판의 실전 시작일(등록 다음 거래일)
    sig, flow_until, miss = {}, {}, {t[0]: [] for t in TG}; tdays = {t[0]: [] for t in TG}; acc = {t[0]: {} for t in TG}
    vol10 = {}                                             # 날짜 → [10:00 의 외국인 선물 매수 계약, 매도 계약](그날 그때까지의 누적)
    series = {}; subs = {}                                 # subs: 5초 기록이 비어 분 기록으로 대신한 날 → 그 신호 값(2026-12-27 U-1226-7 가). sig(정해 둔 확인이 쓰는 값)에는 넣지 않는다
    for d in ds:
        fl = X.flow(d)
        v0 = L.sig_at(fl[0], fl[1]) if fl is not None else None
        sig[d] = None if v0 is None else int(round(v0))
        if v0 is not None:                                 # 2026-12-26 사용자 요청 "날짜마다 10시에 선물계약거래량 표시": 신호와 같은 기준(10:00 앞의 마지막 기록, 2분 넘게 끊겼으면 없음)으로 읽은 외국인 선물 매수·매도 계약 수. 매수 − 매도 = 순매수(신호 값)
            try:
                bq, sq = X.flowx(d, '', 'f_frgn_shnu_vol'), X.flowx(d, '', 'f_frgn_seln_vol')
                bv = L.sig_at(bq[0], bq[1]) if bq is not None else None; sv = L.sig_at(sq[0], sq[1]) if sq is not None else None
                if bv is not None and sv is not None: vol10[d] = [int(round(bv)), int(round(sv))]
            except Exception: pass                             # 없으면 창은 순매수만 보여 준다(확인 불가를 채우지 않음)
        fl, sb = A.a10_flow(X, d)                          # 여기부터 거래·그래프: 에이전트와 같은 기록(빈 날만 분 기록)
        if sb: v0 = L.sig_at(fl[0], fl[1], stale=L.STALE_SUB); subs[d] = int(round(v0))
        if fl is not None and len(fl[0]): flow_until[d] = f'{int(fl[0][-1]) // 3600:02d}:{int(fl[0][-1]) % 3600 // 60:02d}'
        if d in ds[-KEEP:]:
            S = {}
            if fl is not None and len(fl[0]):
                ms, x = L.minute_vals(fl[0], fl[1], 525, 945); S['f'] = [None if v != v else int(round(v)) for v in x]
            for tg, nm, mult, unit in TG:
                day = _day(X, tg, d)
                if day is None: continue
                mp = {mm(t): float(c) for t, c in zip(day.t, day.c)}; m0, m1 = min(mp), max(mp)
                S[tg] = dict(m0=m0, c=[num(mp.get(m)) for m in range(m0, m1 + 1)])
            if S: series[d] = S
        if not v0: continue
        side0 = 1 if v0 > 0 else -1
        for tg, nm, mult, unit in TG:
            day = _day(X, tg, d)
            if day is None: miss[tg].append(d); continue
            base = _exit(day, fl, tg, 'close', None, mult, sb)
            if base is None:
                if not (tg == 'sam' and side0 < 0): miss[tg].append(d)
                continue
            pl, r, xc = base; rec = dict(d=d, v0=int(round(v0)), side=pl['side'], tin=hm(r['t_in']), pin=r['px_in'], live=int(d >= live_from), x=dict(close=xc, pull={}, back={}), **({'sub': 1} if sb else {}))
            for how, sizes in (('pull', L.PULL), ('back', L.BACK)):
                for z in sizes:
                    e = _exit(day, fl, tg, how, z, mult, sb)
                    if e is not None: rec['x'][how][f'{z:g}'] = e[2]                # 크기 이름은 0.5 · 1 · 1.5 · 300 꼴(웹판이 숫자를 글로 바꾼 것과 같게)
            tdays[tg].append(rec)
            for key, e in [('close', xc)] + [(f'pull:{z:g}', rec['x']['pull'].get(f'{z:g}')) for z in L.PULL] + [(f'back:{z:g}', rec['x']['back'].get(f'{z:g}')) for z in L.BACK]:
                if e is not None: acc[tg].setdefault(key, []).append((d, e[2], e[3]))
    targets = []
    for tg, nm, mult, unit in TG:
        formal = tg != 'sf' or 'sfut' in C
        cc = SFUT_TRY if (tg == 'sf' and 'sfut' not in C) else C[{'fut': 'fut', 'sam': 'stock', 'sf': 'sfut'}[tg]]
        summ = {k: dict(all=_stat(v), pre=_stat([r for r in v if r[0] < live_from]), live=_stat([r for r in v if r[0] >= live_from])) for k, v in acc[tg].items()}
        targets.append(dict(id=tg, name=nm, mult=mult, unit=unit, formal=bool(formal), both=tg != 'sam',
                            cost=dict(fee_pct=cc['fee_pct'], sell_tax_pct=cc['sell_tax_pct'], slip_ticks=cc['slip_ticks'], tick=(C['fut']['tick'] if tg == 'fut' else '주식 호가 단위 표'), src=cc.get('src', ''), locked=bool(formal)),
                            days=tdays[tg], miss=miss[tg], sum=summ,
                            agents=[dict(id=i, name=info[i]['name'], grade=info[i].get('grade'), reg=info[i].get('reg'), live_from=info[i].get('live_from'), now=(info[i].get('champ') or {}).get('text'),
                                         live=info[i].get('live')) for i in ids if i.startswith(f'a10_{tg}_') and i in info]))
    # 정해 둔 확인(덧붙임 7 ⑨) — 삼성전자 10:00→종가 방향이 신호와 같은 날 수
    cf = dict(CONFIRM, rows=[], hits=0, n=0, f_hits=0, f_n=0, done=False, verdict=None)
    for d in [x for x in ds if x >= CONFIRM['start'] and x not in CONFIRM['skip']]:
        if cf['n'] >= CONFIRM['days']: break
        v0 = sig.get(d)
        if not v0: continue
        sd = 1 if v0 > 0 else -1; row = dict(d=d, v0=v0, side=sd)
        for key, inst in (('s', 'STK:005930'), ('f', 'FUT')):
            day = X.day(inst, d); p0 = day.at(100000) if day is not None else None
            if day is None or not p0 or (key == 's' and int(day.t[-1]) < 153000): row[key] = None; continue      # 삼성전자 15:30 종가 봉이 없으면 세지 않는다(확인 불가)
            row[key] = r4((float(day.c[-1]) / p0 - 1) * 100)
        if row.get('s') is None: row['hit'] = None; cf['rows'].append(row); continue                     # 삼성전자 값이 없으면 세지 않는다(확인 불가)
        row['hit'] = int(sd * row['s'] > 0); cf['n'] += 1; cf['hits'] += row['hit']
        if row.get('f') is not None: cf['f_n'] += 1; cf['f_hits'] += int(sd * row['f'] > 0)
        cf['rows'].append(row)
    cf['done'] = cf['n'] >= CONFIRM['days']
    if cf['done']: cf['verdict'] = '통과' if cf['hits'] >= CONFIRM['need'] else '버림'
    led = [[r['date'], r['agent'], int(r['side']), int(r['t_in']), float(r['px_in']), int(r['t_out']), float(r['px_out']), float(r['net']), r.get('params'), int(r.get('late') or 0)]
           for r in sorted(live, key=lambda r: (r['date'], r['agent'])) if str(r['agent']).startswith('a10_')]
    doc = dict(built=now.strftime('%Y-%m-%d %H:%M KST'), last=last, first=ds[0] if ds else None, live_from=live_from, reg=min([reg[i]['reg'] for i in ids if i in reg] or [None], key=lambda v: v or '9'),
               rule=dict(sig='10:00 에 코스피200 선물 외국인 누적 순매수가 플러스면 매수, 마이너스면 매도(0 이면 쉼. 기록이 2분 넘게 끊긴 날은 다른 수집기의 1분 기록으로 대신하고, 그것도 없으면 쉼)', t_in='10:01 봉 시가에 불리한 쪽 호가 1칸',
                         close='종가까지 들고 감', pull='3번: 들어간 뒤 고점(매도한 날은 저점)에서 정한 % 꺾인 것이 확인되면 다음 봉 시가', back='7번: 외국인 선물 누적이 들어간 뒤 최고(매도한 날은 최저)에서 정한 계약 수만큼 반대로 가면 그 분의 다음 다음 봉 시가',
                         pull_sizes=L.PULL, back_sizes=L.BACK, pull0=L.PULL0, back0=L.BACK0,
                         size_note='기본 크기(1.5% · 700계약)는 등록 전 16번(11-27~12-23)에서 이긴 횟수가 가장 많았던 크기 — 지난 날을 보고 고른 것이라 등록 전 성적은 좋게 나온다'),
               sig=sig, sub=subs, vol10=vol10, flow_until=flow_until, targets=targets, confirm=cf, ledger=led, keep=KEEP,
               notes=['등록 전(실전 시작일 앞) 날짜는 지난 자료로 계산한 값이며 실전 기록이 아닙니다. 지난 날을 본 뒤 만든 규칙이라 등록 전 성적은 좋게 나오게 되어 있습니다.',
                      '수익률은 거래별 순수익률(수수료·세금·호가 1칸씩 뺀 값)의 단순 합계입니다.',
                      '삼성전자(현물)는 순매수 신호인 날만 삽니다. 주식선물은 잠금 규칙에 비용이 들어가기 전에는 임시 비용으로 계산한 확인 중 기록이며 장부에 쓰지 않습니다.' if 'sfut' not in C else '삼성전자(현물)는 순매수 신호인 날만 삽니다.',
                      '10:00 의 5초 기록이 빈 날은 다른 수집기(돈의 흐름)의 1분 기록으로 신호를 대신 씁니다(2026-12-27 부터, 그날 줄에 \'분 기록\' 표시). 미리 정해 둔 20거래일 확인에는 그런 날을 세지 않습니다.',
                      '12월물 만기일(2026-12-10)은 선물이 15:19 에 끝납니다. 선물 외국인 기록이 낮에 끊긴 날은 그 뒤 7번 신호가 없어 종가로 나옵니다.'])
    return doc, dict(built=doc['built'], m0=525, m1=945, days=series)

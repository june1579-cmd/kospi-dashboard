#!/usr/bin/env python3
"""모의투자 연구소 R-45·R-46(2026-12-18 사용자 요청 "실적이 나쁜 모의투자를 분석하고 이유를 정의").
backlog R-45·R-46 의 pre 에 계산 전에 적은 이유 목록·판정 그대로 계산한다(결과를 본 뒤 방법을 고치지 않음).
읽기만 함 — 장부·지금 설정·규칙·웹판을 바꾸지 않는다. GitHub Actions(paper-research-1218 가지)에서만 돈다.
결과: --out 아래 why_1218.json(전부) · why.json(웹판 '부진 이유' 표용 요약)."""
import argparse, bisect, csv, json, math, os, sys, time
from collections import defaultdict

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from paper.core import Data                                   # noqa: E402
from paper import agents as A                                 # noqa: E402
from paper.run import trades_of, run_plans                    # noqa: E402

ap = argparse.ArgumentParser()
for k in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'out'): ap.add_argument('--' + k, default=None)
a_ = ap.parse_args(); os.makedirs(a_.out, exist_ok=True)
T0 = time.time()
LIVE0 = '2026-12-07'
BAD = ['reach_pre', 'reach_post', 'theme', 'verdict', 'fo', 'ensemble', 'opt_dir', 'opt_implied', 'kospi_q', 'kospi_vrp',
       'reach_eve', 'reentry', 'night', 'fo_stk', 'mom', 'nxt', 'am', 'money_ind', 'opt_width']
BAD_DAYS = ['2026-12-10', '2026-12-11', '2026-12-14', '2026-12-16', '2026-12-17']
IDX = ('K200', 'LEV', 'INV', 'INV2', 'FUT', 'NFUT')
P = lambda *a: os.path.join(ROOT, *a)
fin = lambda v: v is not None and isinstance(v, (int, float)) and math.isfinite(v)
r2 = lambda v: round(float(v), 2) if fin(v) else None
r3 = lambda v: round(float(v), 3) if fin(v) else None
mean = lambda x: float(np.mean(x)) if len(x) else None

REASON = dict(
    A='원래 약함 — 1년 재연에서도 수익이 없음',
    B='한 방향만 거래 — 결과가 그 시간 시장 움직임과 같음',
    C='밤사이 방향(갭)을 따라감 — 시가에 이미 반영돼 되돌림 날에 짐',
    D='비용이 손익을 넘음',
    E='큰 손실 한두 번',
    F='손절에 많이 걸림',
    G='큰 움직임 장세에 약함',
    I='설정이 바뀌는 사이 손해',
    J='다른 부진 에이전트와 같은 내기',
    K='자료가 늦게 들어와 늦게 적힘')
DAYR = dict(D1='갭 되돌림 — 밤사이 방향과 장중이 반대', D2='장중 큰 하락', D3='장중 큰 상승', D4='종목 손절 몰림', D5='옵션 손실',
            D6='방향 쏠림 — 대부분 같은 쪽이 짐')
TEST = dict(T1='큰 갭 날 쉬기(|갭| ≥ 0.5%)', T2='갭과 같은 방향이면 쉬기', T3='고변동 날 쉬기(전날 VKOSPI 252일 상위 20%)',
            T4='연속 손실 뒤 쉬기(직전 5거래일 합 < 0)', T5='ETF 대신 선물', T6='시장 몫 빼기(같은 시각 KODEX 인버스로 헤지)')
ORDER = 'CFBGEDI'


def jl(p): return json.load(open(p, encoding='utf-8'))


PJ = jl(P('docs', 'paper', 'data', 'paper.json')); AG = {a['id']: a for a in PJ['agents']}
CH = jl(P('paper', 'state', 'champions.json'))
BASE = {a['id'] for a in PJ['agents'] if a.get('base')}
TRUE = ('1', 'true', 'True', '1.0')


def read_ledger(p, opt):
    out = []
    for r in csv.DictReader(open(p, encoding='utf-8')):
        o = dict(r); o['opt'] = opt
        for k in ('net', 'gross', 'cost'):
            try: o[k] = float(r[k])
            except (TypeError, ValueError): o[k] = float('nan')
        for k in ('side', 'dir', 't_in', 't_out'):
            try: o[k] = int(float(r[k]))
            except (TypeError, ValueError): o[k] = 0
        o['late'] = 1 if str(r.get('late', '')).strip() in TRUE else 0
        o['nondir'] = opt and ('양매수' in (r.get('name') or '') or '양매도' in (r.get('name') or ''))
        out.append(o)
    return out


LV = read_ledger(P('paper', 'ledger', 'live.csv'), False) + read_ledger(P('paper', 'ledger', 'live_opt.csv'), True)
LV = [r for r in LV if r['date'] >= LIVE0 and fin(r['net'])]
LIVE_DATES = sorted({r['date'] for r in LV})
print('실전 장부', len(LV), '줄 ·', LIVE_DATES[0], '~', LIVE_DATES[-1], len(LIVE_DATES), '일', flush=True)

# ── 날의 시장 값 ─────────────────────────────────────────────────────────────────
X = Data(a_.bars, a_.pdata, a_.flow, a_.theme, a_.deriv); dates = X.dates
MK = {}
for d in dates:
    k = X.day('K200', d)
    if k is None or not k.pc or not len(k.o): continue
    o = float(k.o[0]); c = k.at(151600) or float(k.c[-1])
    MK[d] = dict(gap=(o / k.pc - 1) * 100, oc=(c / o - 1) * 100, rng=(float(k.h.max()) - float(k.l.min())) / o * 100)
VK = {}
for r in csv.DictReader(open(P('docs', 'data', 'market_daily.csv'), encoding='utf-8-sig')):
    try: VK[r['date']] = float(r['vkospi'])
    except (TypeError, ValueError, KeyError): pass
vkd = sorted(VK)
for d, m in MK.items():
    i = bisect.bisect_left(vkd, d)
    hist = [VK[x] for x in vkd[max(0, i - 252):i]]
    m['vk'] = VK[vkd[i - 1]] if i else None
    m['hv'] = bool(m['vk'] >= np.quantile(hist, 0.8)) if (i and len(hist) >= 120) else None
    m['rev'] = abs(m['gap']) >= 0.5 and m['gap'] * m['oc'] < 0
    m['big'] = abs(m['oc']) >= 1.0
print('시장 값', len(MK), '일 · VKOSPI', len(VK), '일 · 실전 날', {d: {k: r2(v) if isinstance(v, float) else v for k, v in MK[d].items()} for d in LIVE_DATES if d in MK}, flush=True)


def eq_daily(a):
    out, prev = {}, 0.0
    for d, v in a.get('eq') or []:
        out[d] = float(v) - prev; prev = float(v)
    return out


def seg_of(d, cut): return 'live' if d >= LIVE0 else ('sel' if d < cut else 'test')


# ── 지금 설정 재연(본 계산과 같은 함수) ────────────────────────────────────────────
REP, ERR, MATCH = {}, {}, {}
for aid in BAD:
    ag = A.BY_ID.get(aid)
    if ag is None: ERR[aid] = '본 계산 밖 에이전트(합의형) — 재연 거래는 paper.json eq 로만 봄'; continue
    p = (CH.get(aid) or {}).get('params') or ag['default']
    try:
        tr = trades_of(X, ag, p, dates); REP[aid] = tr
        by = defaultdict(float)
        for t in tr: by[t['date']] += t['net']
        eqd = eq_daily(AG[aid]); ds = sorted(set(by) | set(eqd))
        MATCH[aid] = dict(days=len(ds), same=sum(1 for d in ds if abs(by.get(d, 0) - eqd.get(d, 0)) <= 0.02))
        print(aid, '재연', len(tr), '건 · eq 와 같은 날', MATCH[aid], flush=True)
    except Exception as e:
        ERR[aid] = repr(e)[:200]; print(aid, '재연 오류', ERR[aid], flush=True)


def window_pct(series, k, s):
    """날짜순 거래한 날 k 개를 이어 묶은 구간 합계가 s 이하인 비율(%)"""
    x = np.array(series, float)
    if k < 1 or len(x) < k + 5: return None, 0
    cs = np.concatenate([[0.0], np.cumsum(x)]); w = cs[k:] - cs[:-k]
    return float(100 * (w <= s + 1e-9).mean()), int(len(w))


def is_dir_trade(r): return bool(r['dir']) and not r.get('nondir')


# ── 에이전트별 이유 ───────────────────────────────────────────────────────────────
AGV = {}
LIVE_DIR = {}
for aid in BAD:
    a = AG[aid]; c = a['champ']; cut = a['cut']; eqd = eq_daily(a)
    L = [r for r in LV if r['agent'] == aid]
    n = len(L); s = sum(r['net'] for r in L)
    by_day = defaultdict(float)
    for r in L: by_day[r['date']] += r['net']
    days = sorted(by_day)
    dl = [r for r in L if is_dir_trade(r)]
    up = mean([1.0 if r['dir'] > 0 else 0.0 for r in dl]) if dl else None
    gf_rows = [r for r in dl if r['date'] in MK and abs(MK[r['date']]['gap']) >= 0.1]
    gap_follow = mean([1.0 if r['dir'] * MK[r['date']]['gap'] > 0 else 0.0 for r in gf_rows]) if gf_rows else None
    cost_sum = sum(r['cost'] for r in L if fin(r['cost'])); gross_sum = sum(r['gross'] for r in L if fin(r['gross']))
    stops = [r for r in L if r['why'] == 'stop']
    losses = sorted(r['net'] for r in L if r['net'] < 0); loss_sum = sum(losses); top2 = sum(losses[:2])
    late = sum(r['late'] for r in L)
    rev_loss = sum(min(0.0, by_day[d]) for d in days if d in MK and MK[d]['rev'])
    big_loss = sum(min(0.0, by_day[d]) for d in days if d in MK and MK[d]['big'])
    mkt = sum(r['dir'] * MK[r['date']]['oc'] for r in dl if r['date'] in MK)
    fwd = (c.get('fwd') or {}).get('sum')
    # 진단(갭 적중 − 장중 적중)
    dg = a.get('diag') or {}
    if dg.get('gap') is not None and dg.get('oc') is not None:
        diag_gap, diag_oc, diag_src = dg['gap'], dg['oc'], '본 계산 진단'
    else:
        tr = [t for t in REP.get(aid, []) if t['date'] < LIVE0 and t['date'] in MK and t.get('dir') and not str(t.get('inst', '')).startswith('OPT:')]
        tr = [t for t in tr if abs(MK[t['date']]['gap']) >= 0.1]
        diag_gap = 100 * mean([1.0 if t['dir'] * MK[t['date']]['gap'] > 0 else 0.0 for t in tr]) if len(tr) >= 20 else None
        diag_oc = 100 * mean([1.0 if t['dir'] * MK[t['date']]['oc'] > 0 else 0.0 for t in tr]) if len(tr) >= 20 else None
        diag_src = f'재연 거래 {len(tr)}건' if diag_gap is not None else None
    # 재연(실전 전) 날별 손익
    pre = [(d, v) for d, v in sorted(eqd.items()) if d < LIVE0]
    luck, nwin = window_pct([v for _, v in pre], len(days), s)
    bigv = [v for d, v in pre if d in MK and MK[d]['big']]; othv = [v for d, v in pre if d in MK and not MK[d]['big']]
    rep_big_share = mean([1.0 if MK[d]['big'] else 0.0 for d, _ in pre if d in MK])
    live_big_share = mean([1.0 if MK[d]['big'] else 0.0 for d in days if d in MK])
    base_best = max([v for v in ((c.get('base') or {}).get('long'), (c.get('base') or {}).get('short')) if v is not None], default=None)
    weak = ((c.get('test') or {}).get('mean') is not None and c['test']['mean'] <= 0) or \
           (base_best is not None and (c.get('all') or {}).get('mean') is not None and c['all']['mean'] <= base_best)
    codes, contrib = [], {}
    if len(dl) >= 3 and up is not None and (up >= 0.9 or up <= 0.1): codes.append('B'); contrib['B'] = mkt
    if gap_follow is not None and gap_follow >= 0.7 and diag_gap is not None and diag_oc is not None and diag_gap - diag_oc >= 15:
        codes.append('C'); contrib['C'] = rev_loss
    if n and ((s < 0 and cost_sum >= 0.5 * abs(s)) or (s < 0 and gross_sum > 0)): codes.append('D'); contrib['D'] = -cost_sum
    if n >= 4 and loss_sum < 0 and top2 / loss_sum >= 0.7: codes.append('E'); contrib['E'] = top2
    if n and len(stops) / n >= 0.3 and sum(r['net'] for r in stops) < 0: codes.append('F'); contrib['F'] = sum(r['net'] for r in stops)
    if len(bigv) >= 20 and len(othv) >= 20 and mean(bigv) - mean(othv) <= -0.3 and live_big_share is not None and rep_big_share \
            and live_big_share >= 1.5 * rep_big_share:
        codes.append('G'); contrib['G'] = big_loss
    if fwd is not None and abs(s - fwd) >= 1.0: codes.append('I'); contrib['I'] = s - fwd
    if n and late / n >= 0.5: codes.append('K')
    cand = [k for k in codes if k in contrib and contrib[k] < 0]
    primary = min(cand, key=lambda k: (contrib[k], ORDER.index(k))) if cand else None
    if primary is None:
        primary_text = '뚜렷한 이유 없음(작은 표본의 흔들림)' if (luck is not None and luck >= 10) else '확인 불가'
    else:
        primary_text = REASON[primary]
    label = None if luck is None else ('흔한 나쁜 구간' if luck >= 10 else '드문 나쁨(고장 의심)' if luck < 2 else '드문 편')
    LIVE_DIR[aid] = {}
    for d in days:
        ds_ = [r['dir'] for r in L if r['date'] == d and is_dir_trade(r)]
        if ds_: LIVE_DIR[aid][d] = 1 if sum(ds_) > 0 else -1 if sum(ds_) < 0 else 0
    AGV[aid] = dict(id=aid, name=a['name'], board=a['board'], grade=a.get('grade'), group=a.get('group'), n=n, sum=r2(s), days=len(days),
                    hit=r2(100 * mean([1.0 if r['net'] > 0 else 0.0 for r in L])) if n else None, worst=r2(min((r['net'] for r in L), default=None)),
                    up_share=r2(None if up is None else 100 * up), gap_follow=r2(None if gap_follow is None else 100 * gap_follow),
                    cost_sum=r2(cost_sum), gross_sum=r2(gross_sum), stops=len(stops), stop_sum=r2(sum(r['net'] for r in stops)),
                    top2=r2(top2), loss_sum=r2(loss_sum), late=late, rev_loss=r2(rev_loss), big_loss=r2(big_loss), mkt=r2(mkt), fwd=r2(fwd),
                    diag_gap=r2(diag_gap), diag_oc=r2(diag_oc), diag_src=diag_src,
                    rep=dict(all=c.get('all'), test=c.get('test'), base=c.get('base'), p=c.get('p'), text=c.get('text')),
                    weak=bool(weak), luck=r2(luck), luck_windows=nwin, luck_label=label,
                    big=dict(rep_big_mean=r3(mean(bigv)), rep_other_mean=r3(mean(othv)), n_big=len(bigv), n_other=len(othv),
                             rep_big_share=r2(None if rep_big_share is None else 100 * rep_big_share),
                             live_big_share=r2(None if live_big_share is None else 100 * live_big_share)),
                    codes=codes, contrib={k: r2(v) for k, v in contrib.items()}, primary=primary, primary_text=primary_text,
                    replay_match=MATCH.get(aid), replay_err=ERR.get(aid))

# J — 같은 날 같은 방향(4일 이상, 80% 이상)
for aid in BAD:
    mates = []
    for bid in BAD:
        if bid == aid: continue
        com = [d for d in LIVE_DIR.get(aid, {}) if d in LIVE_DIR.get(bid, {}) and LIVE_DIR[aid][d] and LIVE_DIR[bid][d]]
        if len(com) >= 4 and mean([1.0 if LIVE_DIR[aid][d] == LIVE_DIR[bid][d] else 0.0 for d in com]) >= 0.8: mates.append(bid)
    if mates: AGV[aid]['codes'].append('J'); AGV[aid]['mates'] = mates
for aid in BAD:
    v = AGV[aid]
    print(f"{aid:12s} 실전 {v['n']:3d}건 {v['sum']:7.2f} · 이유 {''.join(v['codes']) or '-':8s} 주된 {v['primary'] or '-'} · 몫 {v['contrib']} · 운 {v['luck']}% · 약함 {v['weak']}", flush=True)


# ── R-46 고칠 방향 시험 ───────────────────────────────────────────────────────────
def judge(items, keep, per='day'):
    """items = [(seg, 값)], keep = [bool]. 앞(sel)·뒤(test)·실전(live) 값 · 통과 판정(pre 그대로)"""
    out = {}
    for sg in ('sel', 'test', 'live'):
        b = [v for (g, v) in items if g == sg]; f = [v for (g, v), k in zip(items, keep) if g == sg and k]
        out[sg] = dict(n0=len(b), n1=len(f), m0=r3(mean(b)), m1=r3(mean(f)), s0=r2(sum(b)), s1=r2(sum(f)))
    ok = True
    for sg in ('sel', 'test'):
        o = out[sg]
        if not (o['n0'] and o['n1'] >= 20 and o['n1'] >= 0.4 * o['n0'] and o['m1'] is not None and o['m0'] is not None and o['m1'] > o['m0']): ok = False
    if not (out['test']['m1'] is not None and out['test']['m1'] > 0): ok = False
    out['pass'] = ok; out['per'] = per
    return out


def judge_swap(before, after, per='trade'):
    """같은 날 다른 거래(T5·T6): before/after = [(seg, 값)]"""
    out = {}
    for sg in ('sel', 'test', 'live'):
        b = [v for (g, v) in before if g == sg]; f = [v for (g, v) in after if g == sg]
        out[sg] = dict(n0=len(b), n1=len(f), m0=r3(mean(b)), m1=r3(mean(f)), s0=r2(sum(b)), s1=r2(sum(f)))
    ok = all(out[sg]['n1'] >= 20 and out[sg]['m1'] is not None and out[sg]['m0'] is not None and out[sg]['m1'] > out[sg]['m0'] for sg in ('sel', 'test')) \
        and out['test']['m1'] is not None and out['test']['m1'] > 0
    out['pass'] = bool(ok); out['per'] = per
    return out


TESTS = defaultdict(dict)
for aid in BAD:
    a = AG[aid]; cut = a['cut']; eqd = sorted(eq_daily(a).items())
    items = [(seg_of(d, cut), v) for d, v in eqd]
    TESTS[aid]['T1'] = judge(items, [not (d in MK and abs(MK[d]['gap']) >= 0.5) for d, _ in eqd])
    TESTS[aid]['T3'] = judge(items, [not (d in MK and MK[d]['hv']) for d, _ in eqd])
    keep4 = []
    for i in range(len(eqd)):
        prev5 = [v for _, v in eqd[max(0, i - 5):i]]
        keep4.append(len(prev5) < 5 or sum(prev5) >= 0)
    TESTS[aid]['T4'] = judge(items, keep4)
    tr = REP.get(aid)
    if not tr: continue
    if any(k in AGV[aid]['codes'] for k in 'BC'):
        dtr = [t for t in tr if t.get('dir') and not str(t.get('inst', '')).startswith('OPT:') and t['date'] in MK]
        if dtr:
            TESTS[aid]['T2'] = judge([(seg_of(t['date'], cut), t['net']) for t in dtr],
                                     [not (t['dir'] * MK[t['date']]['gap'] > 0 and abs(MK[t['date']]['gap']) >= 0.1) for t in dtr], per='trade')
    p = (CH.get(aid) or {}).get('params') or A.BY_ID[aid]['default']
    if p.get('veh') == 'etf':
        try:
            tr5 = trades_of(X, A.BY_ID[aid], dict(p, veh='fut'), dates)
            TESTS[aid]['T5'] = judge_swap([(seg_of(t['date'], cut), t['net']) for t in tr], [(seg_of(t['date'], cut), t['net']) for t in tr5])
        except Exception as e: TESTS[aid]['T5'] = dict(err=repr(e)[:160])
    stk = [t for t in tr if t.get('inst') not in IDX and not str(t.get('inst', '')).startswith('OPT:') and t.get('side', 1) > 0]
    if stk and len(stk) == len(tr):
        hb, ha = [], []
        for t in stk:
            try: hr = run_plans(X, t['date'], [dict(inst='INV', side=1, t_in=int(t['t_in']), t_out=int(t['t_out']))])
            except Exception: hr = []
            if not hr: continue
            hb.append((seg_of(t['date'], cut), t['net'])); ha.append((seg_of(t['date'], cut), t['net'] + hr[0]['net']))
        if hb: TESTS[aid]['T6'] = judge_swap(hb, ha)
for aid in BAD:
    print(aid, '시험', {k: ('통과' if v.get('pass') else '아님') if 'err' not in v else '오류' for k, v in TESTS[aid].items()},
          {k: (v.get('sel', {}).get('m0'), v.get('sel', {}).get('m1'), v.get('test', {}).get('m0'), v.get('test', {}).get('m1')) for k, v in TESTS[aid].items() if 'err' not in v}, flush=True)

# ── 나쁜 날 ───────────────────────────────────────────────────────────────────────
DAYS = []
for d in LIVE_DATES:
    rows = [r for r in LV if r['date'] == d and r['agent'] not in BASE]
    grp = defaultdict(float)
    for r in rows: grp['opt' if r['opt'] else ('index' if r['inst'] in IDX else 'stock')] += r['net']
    di = [r for r in rows if not r['opt'] and r['inst'] in IDX and r['dir']]
    up_n = sum(1 for r in di if r['dir'] > 0); dn_n = sum(1 for r in di if r['dir'] < 0)
    up_s = sum(r['net'] for r in di if r['dir'] > 0); dn_s = sum(r['net'] for r in di if r['dir'] < 0)
    stops = sum(1 for r in rows if r['why'] == 'stop')
    m = MK.get(d, {})
    codes = []
    if m and m['rev'] and abs(m['oc']) >= 1.0: codes.append('D1')
    if m and m['oc'] <= -1.0: codes.append('D2')
    if m and m['oc'] >= 1.0: codes.append('D3')
    if stops >= 3: codes.append('D4')
    if grp.get('opt', 0) <= -1.0: codes.append('D5')
    if di and max(up_n, dn_n) / len(di) >= 0.8 and ((up_n >= dn_n and up_s < 0) or (dn_n > up_n and dn_s < 0)): codes.append('D6')
    worst_g = min(grp, key=lambda g: grp[g]) if grp else None
    pick = {'index': ['D1', 'D6', 'D2', 'D3'], 'stock': ['D4', 'D2', 'D3'], 'opt': ['D5']}.get(worst_g, [])
    primary = next((k for k in pick if k in codes), None)
    per = defaultdict(float)
    for r in rows: per[r['agent']] += r['net']
    top = sorted(per.items(), key=lambda x: x[1])[:3]
    DAYS.append(dict(date=d, bad=d in BAD_DAYS, n=len(rows), sum=r2(sum(r['net'] for r in rows)), gap=r2(m.get('gap')), oc=r2(m.get('oc')), rng=r2(m.get('rng')),
                     vk=r2(m.get('vk')), hv=m.get('hv'), rev=m.get('rev'), groups={k: r2(v) for k, v in grp.items()},
                     dir=dict(up=up_n, dn=dn_n, up_sum=r2(up_s), dn_sum=r2(dn_s)), stops=stops, codes=codes, primary=primary,
                     worst_group=worst_g, top=[dict(id=k, name=AG.get(k, {}).get('name', k), sum=r2(v)) for k, v in top]))
    print('날', d, '합', r2(sum(r['net'] for r in rows)), '갭', r2(m.get('gap')), '장중', r2(m.get('oc')), '이유', codes, '주된', primary, '묶음', {k: r2(v) for k, v in grp.items()}, flush=True)

# ── 장세 요약(판정 밖 보고) ─────────────────────────────────────────────────────
pre_d = [d for d in sorted(MK) if d < LIVE0]; live_d = [d for d in LIVE_DATES if d in MK]
revs = np.array([1 if MK[d]['rev'] else 0 for d in pre_d]); kk = len(live_d)
wins = np.convolve(revs, np.ones(kk, int), 'valid') if len(revs) >= kk else np.array([])
rev_live = sum(1 for d in live_d if MK[d]['rev'])
gp = [(MK[d]['gap'], MK[d]['oc']) for d in pre_d if abs(MK[d]['gap']) >= 0.5]; gl = [(MK[d]['gap'], MK[d]['oc']) for d in live_d if abs(MK[d]['gap']) >= 0.5]
MSUM = dict(year_from=pre_d[0] if pre_d else None, year_days=len(pre_d), live_days=kk,
            rev_year_share=r2(100 * revs.mean()) if len(revs) else None, rev_live=rev_live,
            rev_windows=int(len(wins)), rev_windows_ge=r2(100 * (wins >= rev_live).mean()) if len(wins) else None, rev_windows_max=int(wins.max()) if len(wins) else None,
            gapfollow_hit_year=r2(100 * mean([1.0 if g * o > 0 else 0.0 for g, o in gp])) if gp else None, gapfollow_n_year=len(gp),
            gapfollow_hit_live=r2(100 * mean([1.0 if g * o > 0 else 0.0 for g, o in gl])) if gl else None, gapfollow_n_live=len(gl),
            big_year_share=r2(100 * mean([1.0 if MK[d]['big'] else 0.0 for d in pre_d])), big_live=sum(1 for d in live_d if MK[d]['big']),
            abs_gap_year=r2(mean([abs(MK[d]['gap']) for d in pre_d])), abs_gap_live=r2(mean([abs(MK[d]['gap']) for d in live_d])),
            oc_down_live=sum(1 for d in live_d if MK[d]['oc'] < 0), vk_live=[r2(MK[d]['vk']) for d in live_d],
            weak=sum(1 for v in AGV.values() if v['weak']), agents=len(AGV))
print('장세 요약', MSUM, flush=True)

# ── 저장 ─────────────────────────────────────────────────────────────────────────
built = time.strftime('%Y-%m-%d %H:%M')
OUT = dict(built=built, asof=LIVE_DATES[-1], live_from=LIVE0, paper_built=PJ.get('built'), reasons=REASON, day_reasons=DAYR, tests=TEST,
           market={d: {k: (r3(v) if isinstance(v, float) else v) for k, v in MK[d].items()} for d in sorted(MK) if d >= '2025-11-01'},
           agents=AGV, test_results=TESTS, days=DAYS, msum=MSUM, replay_err=ERR, took=round(time.time() - T0),
           note='모의 거래 연구 결과이며 투자 권유가 아닙니다. 수익률은 거래별 %의 단순 합(복리 아님).')
json.dump(OUT, open(os.path.join(a_.out, 'why_1218.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)


def tsum(t):
    if 'err' in t: return dict(err=t['err'])
    return dict(pass_=t['pass'], per=t['per'], sel=[t['sel']['m0'], t['sel']['m1'], t['sel']['n1'], t['sel']['n0']],
                test=[t['test']['m0'], t['test']['m1'], t['test']['n1'], t['test']['n0']], live=[t['live']['s0'], t['live']['s1'], t['live']['n1'], t['live']['n0']])


WEB = dict(built=built, asof=LIVE_DATES[-1], live_from=LIVE0, reasons=REASON, day_reasons=DAYR, tests=TEST, msum=MSUM,
           agents=[dict(id=v['id'], name=v['name'], board=v['board'], grade=v['grade'], n=v['n'], days=v['days'], sum=v['sum'], hit=v['hit'], worst=v['worst'],
                        codes=v['codes'], primary=v['primary'], primary_text=v['primary_text'], contrib=v['contrib'], weak=v['weak'],
                        luck=v['luck'], luck_label=v['luck_label'], up_share=v['up_share'], gap_follow=v['gap_follow'], cost_sum=v['cost_sum'],
                        stops=v['stops'], stop_sum=v['stop_sum'], late=v['late'], rev_loss=v['rev_loss'], diag_gap=v['diag_gap'], diag_oc=v['diag_oc'], top2=v['top2'], mates=v.get('mates'), rep_test=(v['rep']['test'] or {}).get('mean'), rep_all=(v['rep']['all'] or {}).get('mean'),
                        tests={k: tsum(t) for k, t in TESTS[v['id']].items()}) for v in sorted(AGV.values(), key=lambda v: v['sum'])],
           days=[dict(date=x['date'], bad=x['bad'], n=x['n'], sum=x['sum'], gap=x['gap'], oc=x['oc'], vk=x['vk'], codes=x['codes'], primary=x['primary'],
                      groups=x['groups'], dir=x['dir'], top=x['top']) for x in DAYS],
           note=OUT['note'])
json.dump(WEB, open(os.path.join(a_.out, 'why.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), default=str)
print('끝', OUT['took'], '초 · 이유 붙은 에이전트', sum(1 for v in AGV.values() if v['codes']), '/', len(AGV),
      '· 시험 통과', sum(1 for a in TESTS.values() for t in a.values() if t.get('pass')), flush=True)

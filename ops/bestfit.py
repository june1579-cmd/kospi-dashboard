# 판마다 '예측이 가장 잘 맞는 부분'(2026-12-13 사용자 요청 — "모든 대시보드 마다 예측이 가장 잘맞는 부분을 보고해")
#   사용자 선택: 고르는 기준 = 실시간·분·시·일·월·년 단위로 70% 이상 맞히는 부분, 판마다 적중률 상위 3개 · 근거 = 정직한 시험과 실전을 따로
#               · 조건별까지 새로 나눔 · 예측을 내지 않거나 채점이 없는 판은 뺌 · 결과는 총괄 웹판 판별 칸(docs/ops/data/bestfit.json)
#   적중 = 예측한 쪽이 실제로 일어남(방향·도달·사건·유지·매매 이김). 기준선 = 그 칸에서 많이 나온 쪽만 찍었을 때 맞는 비율(매매는 50%).
#   조건(그날 알 수 있던 값만): 확률 강도 · 예측 방향 · 국면(정밀 검증) · VKOSPI 3등분(그 자료 기간 안에서) · 요일 · 간밤 S&P500 등락 크기.
#   조건별 칸을 70% 이상으로 인정하는 조건: 날 수 30 이상(실전 20) · 앞·뒤 절반이 모두 70% 이상 · 적중률이 그 칸의 기준선보다 높음.
#   여러 칸을 나눠 보면 우연히 좋아 보이는 칸이 생기므로(다중 시험) 앞·뒤 절반 조건을 둔다. 원자료는 읽기만 한다(KRX·한국투자·카톡·비밀값 없음).
#   계산은 GitHub Actions(bestfit 워크플로). 장중 도달 확률의 실제 고가·저가는 deriv 자료(--deriv)가 있으면 그 전체로, 없으면 적중표 30일로.
import argparse, bisect, csv, datetime as dt, json, math, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
MIN_H, MIN_L, HALF = 30, 20, 15          # 조건별 칸 최소 날 수(정직한 시험 · 실전), 절반 최소
HZ = ('실시간', '분', '시', '일', '월', '년')
WD = '월화수목금토일'


def P(*a):
    return os.path.join(ROOT, *a)


def jload(*a):
    try:
        with open(P(*a), encoding='utf-8') as f: return json.load(f)
    except Exception: return None


def rows(*a):
    try:
        with open(P(*a), encoding='utf-8') as f: return list(csv.DictReader(f))
    except Exception: return []


def num(v):
    try:
        x = float(v); return x if math.isfinite(x) else None
    except Exception: return None


def wilson(k, n, z=1.96):
    if not n: return None
    p = k / n; d = 1 + z * z / n
    return round(100 * (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / d, 1)


# ---------------------------------------------------------------- 조건 재료(그날 알 수 있던 값)
MK = {r['date']: r for r in rows('docs', 'data', 'market_daily.csv')}
KD = sorted(MK)
REG = {r['date']: r.get('regime') or None for r in rows('docs', 'data', 'q_daily.csv')}
SPX = sorted((r['date'], num(r['close'])) for r in rows('fo', 'data', 'px.csv') if r.get('sym') == 'spx' and num(r.get('close')))
SPX_D = [d for d, _ in SPX]


def prev_kd(d):
    i = bisect.bisect_left(KD, d); return KD[i - 1] if i > 0 else None


def us_move(target):
    """목표일 한국 장 전 마지막 미국 장(목표일보다 앞선 날짜)의 S&P500 종가 등락(%)"""
    i = bisect.bisect_left(SPX_D, target) - 1
    if i < 1: return None
    return 100 * (SPX[i][1] / SPX[i - 1][1] - 1)


def cond_vals(base, target, p, call, us=True, wd='target'):
    """base = 예측을 낸 날(그날 장 마감 값까지 앎), target = 맞힐 날. us=False: 예측을 낸 때 간밤 미국 장을 몰랐던 판(저녁 판·장 마감 판)"""
    c = {}
    if p is not None:
        s = abs(p - 50); c['확률 강도'] = '강함(70% 이상·30% 이하)' if s >= 20 else ('보통(60~70%·30~40%)' if s >= 10 else '약함(40~60%)')
    if call is not None: c['예측 방향'] = '오른다/일어난다 쪽' if call else '내린다/안 일어난다 쪽'
    if base and REG.get(base): c['국면'] = REG[base]
    if base and num((MK.get(base) or {}).get('vkospi')) is not None: c['_vk'] = num(MK[base]['vkospi'])
    wdd = target if wd == 'target' else base
    if wdd:
        try: c['요일'] = WD[dt.date.fromisoformat(wdd).weekday()] + ('요일(맞힐 날)' if wd == 'target' else '요일(낸 날)')
        except Exception: pass
    if target and us:
        m = us_move(target)
        if m is not None: c['간밤 S&P500'] = '작음(0.5% 미만)' if abs(m) < 0.5 else ('보통(0.5~1.5%)' if abs(m) < 1.5 else '큼(1.5% 이상)')
    return c


MODEL_CONDS = ('확률 강도', '예측 방향', '위험 확률 구간')


def stat(recs, gmaj=None):
    """gmaj: 전체 자료에서 많이 나온 결과(0/1). 주면 기준선 = 이 칸에서 그 결과가 나온 비율(모형이 정한 칸용)"""
    n = len(recs); k = sum(r['hit'] for r in recs)
    ys = [r['y'] for r in recs if r.get('y') is not None]
    if not ys: base = None
    elif gmaj is None: base = round(100 * max(sum(ys), len(ys) - sum(ys)) / len(ys), 1)
    else: base = round(100 * sum(1 for y in ys if y == gmaj) / len(ys), 1)
    rs = sorted(recs, key=lambda r: r['date']); h = n // 2
    a, b = rs[:h], rs[h:]
    hr = lambda L: round(100 * sum(r['hit'] for r in L) / len(L), 1) if L else None
    return dict(n=n, k=k, rate=round(100 * k / n, 1) if n else None, base=base, lb=wilson(k, n), h1=hr(a), h2=hr(b),
                span=f"{rs[0]['date']}~{rs[-1]['date']}" if rs else '')


def judge(pt, live=False, halves=True):
    """70% 인정 · 실력(기준선보다 나음) · 안정(앞·뒤 절반 모두 기준선 이상)"""
    n, r, b = pt.get('n') or 0, pt.get('rate'), pt.get('base')
    mn = MIN_L if live else (20 if pt.get('unit') == '구간' else MIN_H)
    if pt.get('lb') is None and r is not None and n: pt['lb'] = wilson(round(n * r / 100), n)
    pt['skill'] = bool(r is not None and (b is None or (pt.get('lb') or 0) > b))
    pt['replay'] = '재현' in pt.get('src', '')
    if halves and pt.get('h1') is not None:
        hb = b if b is not None else 50
        pt['stable'] = bool(min(pt['h1'], pt['h2']) >= hb and n >= 2 * HALF)
        pt['ok70'] = bool(n >= mn and r is not None and r >= 70 and min(pt['h1'], pt['h2']) >= 70 and pt['skill'])
    else:
        pt['stable'] = None
        pt['ok70'] = bool(n >= mn and r is not None and r >= 70 and pt['skill'])
    if pt['replay'] and pt['ok70']: pt['ok70'] = False; pt['why'] = '재현값(지금 설정을 지난 날에 적용) — 정직한 시험이 아니라 70% 인정에서 뺌'
    elif n < mn: pt['why'] = f'표본 작음({n}{pt.get("unit", "일")})'
    elif r is not None and r >= 70 and not pt['skill']: pt['why'] = '기준선과 차이가 확실하지 않음(많이 나온 쪽만 찍어도 비슷하게 맞음)'
    elif r is not None and r >= 70 and halves and pt.get('h1') is not None and min(pt['h1'], pt['h2']) < 70: pt['why'] = f"앞·뒤 절반 중 한쪽이 70% 아래({pt['h1']}·{pt['h2']})"
    return pt


def part(board, name, cond, hz, src, kind, unit='일', **kw):
    return dict(board=board, part=name, cond=cond, hz=hz, src=src, kind=kind, unit=unit, **kw)


def sliced(board, name, hz, src, kind, recs, live=False, us=True, wd='target', note=None):
    """recs: date(맞힐 날)·base(낸 날)·hit·y(실제 결과 0/1)·p(확률 %)·call(예측 쪽 0/1) → 전체 + 조건별 칸"""
    out = []
    if not recs: return out
    for r in recs:
        r['c'] = cond_vals(r.get('base'), r['date'], r.get('p'), r.get('call'), us, wd); r['c'].update(r.get('xc') or {})
    ys = [r['y'] for r in recs if r.get('y') is not None]
    gm = (1 if sum(ys) * 2 >= len(ys) else 0) if ys else None
    vk = sorted(r['c']['_vk'] for r in recs if '_vk' in r['c'])
    if len(vk) >= 9:
        t1, t2 = vk[len(vk) // 3], vk[2 * len(vk) // 3]
        for r in recs:
            v = r['c'].pop('_vk', None)
            if v is not None: r['c']['VKOSPI'] = f'낮음({t1:.0f} 미만)' if v < t1 else (f'가운데({t1:.0f}~{t2:.0f})' if v < t2 else f'높음({t2:.0f} 이상)')
    out.append(judge(part(board, name, '전체', hz, src, kind, note=note, **stat(recs)), live))
    mn = MIN_L if live else MIN_H
    keys = sorted({k for r in recs for k in r['c']})
    for k in keys:
        lv = sorted({r['c'][k] for r in recs if k in r['c']})
        for v in lv:
            g = [r for r in recs if r['c'].get(k) == v]
            if len(g) < mn or len(g) == len(recs): continue
            out.append(judge(part(board, name, f'{k} = {v}', hz, src, kind, note=note, **stat(g, gm if k in MODEL_CONDS else None)), live))
    return out


# ---------------------------------------------------------------- 판별 자료 → 칸
def b_verdict():
    V = jload('docs', 'verdict', 'data', 'verdict.json') or {}; out = []
    for tk, T in (V.get('targets') or {}).items():
        for h in T.get('h') or []:
            ho = h.get('honest') or {}
            if not ho.get('n'): continue
            out.append(judge(part('verdict', f"{T.get('name', tk)} {h['h']}거래일 방향", '전체', '일', '정직한 시험(2023~, 가중치는 그 전 자료로만)', '방향',
                                  n=ho['n'], rate=ho.get('acc'), base=ho.get('acc_base'), lb=wilson(round(ho['n'] * ho.get('acc', 0) / 100), ho['n'])), halves=False))
    B = jload('docs', 'verdict', 'data', 'back_long.json') or {}
    NM = {'kospi': '코스피', 'k200': '코스피200', 'kosdaq': '코스닥'}
    for tk, L in (B.get('rows') or {}).items():
        recs = [dict(date=r['target_date'], base=r['base_date'], hit=int(bool(r['hit'])), y=int((r.get('ret') or 0) > 0), p=num(r.get('p')), call=int((num(r.get('p')) or 50) >= 50))
                for r in L if r.get('hit') is not None and num(r.get('p')) is not None]
        out += sliced('verdict', f'{NM.get(tk, tk)} 1거래일 방향', '일', '재현(지금 구성을 지난 날에 적용 — 정직한 시험 아님)', '방향', recs)
    lg = (V.get('log') or {}).get('rows') or []
    groups = {}
    for r in lg:
        if r.get('hit') is None: continue
        groups.setdefault((r.get('target'), r.get('h'), r.get('stage')), []).append(r)
    for (tk, h, stg), L in groups.items():
        recs = [dict(date=r['target_date'], base=r.get('base_date'), hit=int(bool(r['hit'])), y=int((r.get('ret') or 0) > 0), p=num(r.get('p_up')), call=int((num(r.get('p_up')) or 50) >= 50)) for r in L]
        out.append(judge(part('verdict', f'{NM.get(tk, tk)} {h}거래일 방향 · {stg}', '전체', '일', '실전(실제로 낸 예측)', '방향', **stat(recs)), live=True))
        rb = [dict(date=r['target_date'], hit=int(bool(r.get('in_band'))), y=None) for r in L if r.get('in_band') is not None]
        if rb: out.append(judge(part('verdict', f'{NM.get(tk, tk)} {h}거래일 80% 범위 · {stg}', '전체', '일', '실전(실제로 낸 예측)', '범위', **dict(stat(rb), base=None)), live=True))
    return out


def b_kospi():
    """정밀 검증(걷기 검증 2018~): 10거래일 상승(부스팅, 50% 기준) · 5거래일 안 급락·청산(27% 기준) — 정답은 pkg/quant.py 정의대로 다시 계산"""
    q = rows('docs', 'data', 'q_daily.csv'); liq = {r['date']: num(r.get('liq_eok')) for r in rows('docs', 'data', 'liq_daily.csv')}
    d = KD; close = [num(MK[x].get('kospi')) for x in d]; chg = [num(MK[x].get('kospi_chg_pct')) for x in d]; vk = [num(MK[x].get('vkospi')) for x in d]
    lq = [liq.get(x) for x in d]
    ev = []
    for i in range(len(d)):
        hist = [v for v in lq[max(0, i - 249):i + 1] if v is not None]
        p95 = sorted(hist)[int(0.95 * (len(hist) - 1))] if len(hist) >= 120 else None
        e = (chg[i] is not None and chg[i] <= -3) or (lq[i] is not None and p95 is not None and lq[i] >= p95) or \
            (i > 0 and vk[i] is not None and vk[i - 1] and vk[i] / vk[i - 1] - 1 >= 0.20)
        ev.append(1 if e else 0)
    pos = {x: i for i, x in enumerate(d)}; up, rk = [], []
    for r in q:
        i = pos.get(r['date']); pu, pr = num(r.get('p_up')), num(r.get('p_risk'))
        if i is None: continue
        if pu is not None and i + 10 < len(d) and close[i] and close[i + 10]:
            y = int(close[i + 10] > close[i]); c = int(pu >= 0.5)
            up.append(dict(date=d[i + 10], base=d[i], hit=int(c == y), y=y, p=100 * pu, call=c))
        if pr is not None and i + 5 < len(d):
            y = max(ev[i + 1:i + 6]); c = int(pr >= 0.27)
            band = '경보 높음(50% 이상)' if pr >= 0.5 else ('경보(27~50%)' if pr >= 0.27 else ('조용(10~27%)' if pr >= 0.10 else '아주 조용(10% 미만)'))
            rk.append(dict(date=d[i + 5], base=d[i], hit=int(c == y), y=y, p=None, call=c, xc={'위험 확률 구간': band}))
    out = sliced('kospi', '10거래일 상승(부스팅, 50% 넘으면 오른다)', '일', '정직한 시험(걷기 검증 2018~)', '방향', up, us=False, wd='base')
    out += sliced('kospi', '5거래일 안 급락·청산(27% 넘으면 온다)', '일', '정직한 시험(걷기 검증 2018~)', '사건', rk, us=False, wd='base')
    return out


def b_fo():
    T = jload('docs', 'fo', 'data', 'tables.json') or {}; out = []
    for r in T.get('valid') or []:
        if not r.get('n_hold') or r.get('chosen_txt') != '선택': continue
        out.append(judge(part('fo', f"{r.get('tname')} {r.get('h')}거래일 방향({r.get('model')})", '전체', '일', '정직한 시험(보류 구간)', '방향', n=r['n_hold'],
                              rate=round(num(r.get('acc_hold')) or 0, 1), base=round(num(r.get('acc_base')) or 0, 1), note=r.get('verdict')), halves=False))
    for r in T.get('prob') or []:
        if r.get('n_hold') and r['n_hold'] < 400:
            out.append(judge(part('fo', f"{r.get('tname')} {r.get('h')}거래일 방향(야간선물 넣은 판, {r.get('model')})", '전체', '일', '정직한 시험(보류 구간, 2025-06~)', '방향',
                                  n=r['n_hold'], rate=round(num(r.get('acc_hold')) or 0, 1), base=round(num(r.get('acc_base')) or 0, 1), note=r.get('verdict')), halves=False))
    STG = {'k200e': '전날 저녁', 'k200n': '야간 갱신', 'k200': '아침 06:37', 'k200o': '개장 직후'}
    bt = rows('fo', 'data', 'backtest_k200.csv'); by = {}
    for r in bt: by.setdefault(r['tkey'], []).append(r)
    for tk, L in by.items():
        recs, rh, rl = [], [], []
        for r in L:
            bc, pu, ac = num(r['base_close']), num(r['p_up']), num(r['act_c'])
            if None in (bc, pu, ac): continue
            y = int(ac > bc); c = int(pu >= 50)
            recs.append(dict(date=r['target'], base=r['base_date'], hit=int(c == y), y=y, p=pu, call=c))
            ah, al = num(r['act_h']), num(r['act_l'])
            if ah is not None: rh.append(dict(date=r['target'], hit=int(num(r['h_lo']) <= ah <= num(r['h_hi'])), y=None))
            if al is not None: rl.append(dict(date=r['target'], hit=int(num(r['l_lo']) <= al <= num(r['l_hi'])), y=None))
        nm = f'코스피200 1거래일 방향 · {STG.get(tk, tk)}'
        out += sliced('fo', nm, '일', '정직한 시험(걷기 전진 250일)', '방향', recs, us=tk in ('k200', 'k200o'), note='시가를 본 뒤 낸 값 — 전날 종가 대비 방향은 갭으로 이미 상당 부분 정해짐(시가 이후 장중 방향과는 다른 질문)' if tk == 'k200o' else None)
        for lab, R in (('고가', rh), ('저가', rl)):
            if R: out.append(judge(part('fo', f'코스피200 {lab} 80% 범위 · {STG.get(tk, tk)}', '전체', '일', '정직한 시험(걷기 전진 250일)', '범위', **dict(stat(R), base=None))))
    live = {}
    for r in T.get('score_recent') or []:
        if '실시간' not in str(r.get('src', '')): continue
        live.setdefault((r.get('tname'), r.get('stage'), r.get('when')), []).append(r)
    for (tn, stg, wh), L in live.items():
        recs = [dict(date=r['date'], hit=int(r.get('dir_hit') == '맞음'), y=int((num(r.get('act_ret')) or 0) > 0), p=num(r.get('p_up'))) for r in L if r.get('dir_hit') in ('맞음', '틀림')]
        if recs: out.append(judge(part('fo', f'{tn} 1거래일 방향 · {stg} {wh}', '전체', '일', '실전(실제로 낸 예측)', '방향', **stat(recs)), live=True))
    return out


def reach_actual(deriv):
    """날짜(맞힐 날) → (실제 고가 %, 실제 저가 %) — 코스피200 현물, 전날 종가 기준"""
    act = {}
    for r in (jload('docs', 'reach', 'data', 'hits.json') or {}).get('rows') or []:
        act[r['date']] = (r['hi'], r['lo'])
    if deriv:
        try:
            from reach.model import load
            D = load(deriv); idx = [str(x)[:10] for x in D.index]
            up, dn = D['S_up_c'].tolist(), D['S_dn_c'].tolist()
            for i in range(len(idx) - 1):
                if up[i] == up[i] and dn[i] == dn[i]: act[idx[i + 1]] = (round(float(up[i]), 2), round(float(dn[i]), 2))
            print('장중 도달 확률 실제 고가·저가', len(act), '일(deriv)')
        except Exception as e:
            print('deriv 자료로 실제 값을 못 읽음 — 적중표 30일만:', repr(e)[:160])
    return act


def b_reach(deriv):
    H = jload('paper', 'state', 'hist_hits.json') or {}; act = reach_actual(deriv); out = []
    NM = {'eve': '16:20판(전날 오후 → 다음 거래일)', 'pre': '06:50판(장 전)', 'post': '09:10판(시가 뒤)'}
    for b, nm in NM.items():
        for live in (False, True):
            up, dn, rh, rl = [], [], [], []
            for d in sorted(H):
                x = (H[d] or {}).get(b); a = act.get(d)
                if not x or not a: continue
                if (x.get('src') == '기록') != live: continue
                base = prev_kd(d); hi, lo = a
                yu, yd = int(hi >= 1), int(lo <= -1); cu, cd = int(x['p_up1'] >= 50), int(x['p_dn1'] >= 50)
                up.append(dict(date=d, base=base, hit=int(cu == yu), y=yu, p=x['p_up1'], call=cu))
                dn.append(dict(date=d, base=base, hit=int(cd == yd), y=yd, p=x['p_dn1'], call=cd))
                rh.append(dict(date=d, hit=int(x['hi_q10'] <= hi <= x['hi_q90']), y=None)); rl.append(dict(date=d, hit=int(x['lo_q10'] <= lo <= x['lo_q90']), y=None))
            src = '실전(실제로 낸 예측)' if live else '정직한 시험(그날 전 자료로만 다시 계산)'
            if live:
                for lab, R in (('고가 +1% 닿음', up), ('저가 −1% 닿음', dn)):
                    if R: out.append(judge(part('reach', f'{nm} {lab}', '전체', '일', src, '도달', **stat(R)), live=True))
            else:
                nt = '시가를 본 뒤 낸 값 — 전날 종가 대비 방향은 갭으로 이미 상당 부분 정해짐(시가 이후 장중 방향과는 다른 질문)' if b == 'post' else None
                out += sliced('reach', f'{nm} 고가 +1% 닿음', '일', src, '도달', up, us=b != 'eve', note=nt)
                out += sliced('reach', f'{nm} 저가 −1% 닿음', '일', src, '도달', dn, us=b != 'eve', note=nt)
            for lab, R in (('고가', rh), ('저가', rl)):
                if R: out.append(judge(part('reach', f'{nm} {lab} 10~90% 범위', '전체', '일', src, '범위', **dict(stat(R), base=None)), live=live))
    E = jload('docs', 'reach', 'data', 'eval_intra.json') or {}
    for r in E.get('results') or []:
        cv, nt = num(r.get('cover')), r.get('n_test')
        if cv is None or not nt: continue
        hz = '시' if str(r.get('board', '')) in ('b1000', 'b1300', 'b1450') else '일'
        out.append(judge(part('reach', f"{r.get('board', '').replace('b', '')}판 {r.get('name')} 10~90% 범위", '전체', hz, '정직한 시험(걷기 전진, 관찰 등급)', '범위',
                              n=nt, rate=cv, base=None, lb=wilson(round(nt * cv / 100), nt)), halves=False))
    return out


def b_vp():
    D = jload('docs', 'vp', 'data', 'vp.json') or {}; out = []
    TF = {'m1': ('분', '1분봉'), 'h1': ('시', '60분봉'), 'd1': ('일', '일봉'), 'mo': ('월', '월봉'), 'qt': ('월', '분기봉')}
    TG = {'react': '매물대 닿은 뒤 반응', 'next': '다음 매물대 도달', 'big': '큰 움직임', 'dir': '방향'}
    for t in D.get('theories') or []:
        hb, nb = num(t.get('hit_b')), t.get('n_b') or 0
        if hb is None or not nb: continue
        hz, bar = TF.get(t.get('tf'), ('일', t.get('tf')))
        out.append(judge(part('vp', f"{t.get('scope_ko')} {bar} {TG.get(t.get('target'), t.get('target'))}({'오름' if (t.get('dir') or 0) > 0 else '내림'} 쪽)",
                              ' + '.join(t.get('cond_ko') or []) or '전체', hz, '정직한 시험(뒤 구간 40%)', '매매 이김', unit='건',
                              n=nb, rate=round(100 * hb, 1), base=50.0, lb=wilson(round(nb * hb), nb), days=t.get('days_b'), grade=t.get('grade')), halves=False))
    return out


def b_theme():
    T = jload('docs', 'theme', 'data', 'theme.json') or {}; S = T.get('score') or {}; out = []
    days = len(S.get('days') or [])
    for key, lab in (('p30', '30분 뒤'), ('p60', '60분 뒤')):
        B = (S.get('calib') or {}).get(key) or []
        if not B: continue
        N = sum(b[1] for b in B); keep = sum(b[1] * b[2] / 100 for b in B)
        acc = sum(b[1] * (b[2] if b[0] >= 50 else 100 - b[2]) / 100 for b in B)
        base = round(100 * max(keep, N - keep) / N, 1)
        out.append(judge(part('theme', f'강세 테마가 {lab}에도 강세 유지', '전체', '분', f'실전(실시간 채점, 최근 {days}일)', '유지', unit='건',
                              n=N, rate=round(100 * acc / N, 1), base=base, lb=wilson(round(acc), N), days=days), live=True, halves=False))
        for p0, n, a in B:
            if n < 100: continue
            hit = a if p0 >= 50 else 100 - a
            out.append(judge(part('theme', f'강세 테마가 {lab}에도 강세 유지', f'유지 확률 {p0}%대', '분', f'실전(실시간 채점, 최근 {days}일)', '유지', unit='건',
                                  n=n, rate=round(hit, 1), base=round(max(a, 100 - a), 1), lb=wilson(round(n * hit / 100), n), days=days), live=True, halves=False))
    return out


def b_lead():
    L = jload('docs', 'lead', 'data', 'lead.json') or {}; out = []
    for s in L.get('signals') or []:
        t = s.get('test') or {}
        if not t.get('n'): continue
        v = s.get('variant') or {}
        out.append(judge(part('lead', f"{s.get('fam_label')} → {s.get('target_label')}", ' · '.join(f'{k}={v[k]}' for k in v) or '전체', '분',
                              '정직한 시험(뒤 구간)', '매매 이김', unit='건', n=t['n'], rate=round(num(t.get('hit')) or 0, 1), base=50.0,
                              lb=wilson(round(t['n'] * (num(t.get('hit')) or 0) / 100), t['n']), days=t.get('days'), grade=s.get('grade')), halves=False))
    return out


def b_stockpat():
    S = jload('docs', 'stockpat', 'data', 'stockpat.json') or {}; out = []
    for h, g in (S.get('grades') or {}).items():
        if not g.get('n_days'): continue
        hz = '일' if int(h) <= 5 else '월'
        out.append(judge(part('stockpat', f'종목 {h}거래일 방향(확률 50% 기준)', '전체', hz, '정직한 시험(걷기 전진)', '방향', unit='일',
                              n=g['n_days'], rate=round(100 * g['acc'], 1), base=round(100 * g['acc_base'], 1), lb=None, cases=g.get('n'), grade=g.get('grade')), halves=False))
    PB = S.get('pattern_base') or {}
    for pt in S.get('patterns') or []:
        for h, x in (pt.get('h') or {}).items():
            if not x.get('n'): continue
            hz = '일' if int(h) <= 5 else '월'
            p = judge(part('stockpat', f'종목 {h}거래일 오름(초과수익 기준)', f"무리 = {pt.get('name')}", hz, '과거 검증(전체 기간)', '방향', unit='건',
                           n=x['n'], rate=round(100 * x['hit'], 1), base=round(100 * (PB.get(h) or {}).get('hit', 0.5), 1), lb=wilson(round(x['n'] * x['hit']), x['n'])), halves=False)
            p['stable'] = bool((x.get('front') or 0) > 0 and (x.get('back') or 0) > 0); out.append(p)
    return out


def b_stocks():
    A = jload('report', 'list_audit.json') or {}; out = []
    WHEN = {'crash': ('급락 구간 동안', '월'), 'f63': ('고점 뒤 3개월', '월'), 'f126': ('고점 뒤 6개월', '월'), 'f252': ('고점 뒤 12개월', '년')}
    SRC = {'전체': '과거 대조(명단은 고점까지 자료로 · 2025~ 구간은 점수 식을 정할 때 본 표본 안 — 재현 성격)',
           '2024년까지 고점': '과거 대조(명단은 고점까지 자료로 · 점수 식이 보지 않은 2024년까지 구간)'}
    for sub, src in SRC.items():
        for cell, s in ((A.get('agg') or {}).get(sub) or {}).items():
            if not isinstance(s, dict) or '_' not in cell: continue
            n = s.get('n_ep') or 0; kind, top = cell.split('_', 1); wl, hz = WHEN.get(kind, (kind, '월'))
            if not n: continue
            out.append(judge(part('stocks', f"명단 {top.replace('top', '상위 ')} — {wl} 시장보다 나음", sub, hz, src, '시장 이김', unit='구간',
                                  n=n, rate=round(100 * s['better_than_market'] / n, 1), base=50.0, lb=wilson(s['better_than_market'], n),
                                  note=f"초과수익 가운데 값 {s.get('median_of_medians')}%p · 무작위 명단 {s.get('rand_median_of_medians')}%p"), halves=False))
    return out


def b_paper():
    L = jload('docs', 'paper', 'data', 'long.json') or {}; out = []
    for a in L.get('agents') or []:
        t = (a.get('default') or {}).get('test') or {}
        if not t.get('n'): continue
        out.append(judge(part('paper', f"{a.get('board')} · {a.get('name')}", '기본 설정', '시', '정직한 시험(뒤 구간, 비용 뺀 뒤)', '매매 이김', unit='거래',
                              n=t['n'], rate=round(num(t.get('hit')) or 0, 1), base=50.0, lb=wilson(round(t['n'] * (num(t.get('hit')) or 0) / 100), t['n'])), halves=False))
    by = {}
    for r in rows('paper', 'ledger', 'live.csv'):
        if num(r.get('net')) is None: continue
        by.setdefault(r.get('agent'), []).append(dict(date=r['date'], hit=int(num(r['net']) > 0), y=None))
    for ag, R in by.items():
        p = judge(part('paper', f'에이전트 {ag}', '실전 전체', '시', '실전(모의 거래, 비용 뺀 뒤)', '매매 이김', unit='거래', **dict(stat(R), base=50.0)), live=True)
        p['days'] = len({r['date'] for r in R}); out.append(p)
    return out


NAMES = {'verdict': '통합 결론', 'kospi': '코스피 대시보드', 'fo': '선물옵션', 'reach': '장중 도달 확률', 'vp': '매물대', 'theme': '테마 강세',
         'lead': '태양·그림자', 'stockpat': '종목 패턴', 'stocks': '방어종목 명단', 'paper': '모의투자 연구소'}
EXCLUDED = {'watch': '관심 100칸 — 자체 예측 없음', 'money': '돈의 흐름 — 채점 없음', 'ai': 'AI 경고판 — 채점 없음', 'judge': '예측 검증단 — 다른 판을 채점함',
            'research': '연구소 — 자체 예측 없음', 'datahub': '자료 수집 — 예측 없음', 'ops': '총괄 — 예측 없음', 'lab': '대시보드 연구소 — 멈춤·자체 예측 없음'}
LIVE = lambda p: p['src'].startswith('실전')


def pick(parts, k=3):
    """상위 k: 범위 칸 제외 · 표본 충분 · (조건별이면) 앞·뒤 절반 모두 기준선 이상 · 실력 있는 칸 먼저 → 적중률 → 하한. 같은 부분은 2칸까지.
    요일 칸은 뺌(5갈래로 나눠 우연히 좋아 보이기 가장 쉽고 까닭을 대기 어려움 — 70% 목록에는 남김)"""
    c = [p for p in parts if p['kind'] != '범위' and p.get('rate') is not None and not p.get('replay') and not p['cond'].startswith('요일')
         and p['n'] >= (MIN_L if LIVE(p) else (20 if p.get('unit') == '구간' else MIN_H)) and p.get('stable') is not False]
    c.sort(key=lambda p: (not p['skill'], -(p['rate'] or 0), -(p.get('lb') or 0)))
    out, seen = [], {}
    for p in c:
        if seen.get(p['part'], 0) >= 2: continue
        out.append(p); seen[p['part']] = seen.get(p['part'], 0) + 1
        if len(out) >= k: break
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--deriv', default=None); ap.add_argument('--out', default=P('docs', 'ops', 'data', 'bestfit.json')); a = ap.parse_args()
    FN = dict(verdict=b_verdict, kospi=b_kospi, fo=b_fo, reach=lambda: b_reach(a.deriv), vp=b_vp, theme=b_theme, lead=b_lead, stockpat=b_stockpat, stocks=b_stocks, paper=b_paper)
    boards, allp = [], []
    for bid, fn in FN.items():
        try: ps = fn()
        except Exception as e:
            print(bid, '실패:', repr(e)[:200]); boards.append(dict(id=bid, name=NAMES[bid], error=repr(e)[:200])); continue
        allp += ps
        hon = [p for p in ps if not LIVE(p)]; liv = [p for p in ps if LIVE(p)]
        boards.append(dict(id=bid, name=NAMES[bid], n_parts=len(ps), n_cond=sum(1 for p in ps if p['cond'] not in ('전체', '실전 전체', '기본 설정')),
                           top3=pick(hon), live3=pick(liv), over70=[p for p in ps if p['ok70'] and p['kind'] != '범위'],
                           replay3=pick([dict(p, replay=False) for p in ps if p.get('replay')]),
                           live_small=sorted([p for p in liv if p['kind'] != '범위' and p['n'] >= 5], key=lambda p: (-p['n'], -(p['rate'] or 0)))[:4],
                           range=[p for p in ps if p['kind'] == '범위' and p['n'] >= (MIN_L if LIVE(p) else MIN_H)][:6]))
        print(f"{NAMES[bid]}: 칸 {len(ps)} · 70% 인정 {sum(p['ok70'] for p in ps if p['kind'] != '범위')}")
    hz = {}
    for h in HZ:   # 단위마다: 요일 칸은 뒤로, 한 판에서 3칸까지, 모두 12칸까지
        xs = sorted([p for p in allp if p['ok70'] and p['kind'] != '범위' and p['hz'] == h], key=lambda p: (p['cond'].startswith('요일'), -p['rate'], -(p.get('lb') or 0)))
        cnt, keep = {}, []
        for p in xs:
            if cnt.get(p['board'], 0) >= 3: continue
            keep.append(p); cnt[p['board']] = cnt.get(p['board'], 0) + 1
        hz[h] = keep[:12]
    out = dict(built=dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST'),
               rule=dict(hit='적중 = 예측한 쪽이 실제로 일어남(방향·도달·사건·유지·매매 이김). 범위 칸(80%·10~90%)은 맞는 비율이 80% 근처면 설계대로라 순위에서 뺌',
                         base='기준선 = 그 칸에서 많이 나온 쪽만 찍었을 때 맞는 비율(매매·시장 이김은 50%)',
                         ok70=f'70% 인정 = 표본 {MIN_H}일 이상(실전 {MIN_L}) · 적중률 70% 이상 · 기준선보다 높음 · 조건별 칸은 앞·뒤 절반 모두 70% 이상',
                         cond='조건 = 확률 강도 · 예측 방향 · 국면 · VKOSPI 3등분(그 자료 기간) · 요일 · 간밤 S&P500 등락 크기(모두 예측을 낸 때 알 수 있던 값)',
                         note='조건을 많이 나눌수록 우연히 좋아 보이는 칸이 생김(다중 시험) — 앞·뒤 절반 조건이 그것을 거름. 투자 권유 아님'),
               boards=boards, horizons=hz, excluded=EXCLUDED, n_parts=len(allp), n_ok70=sum(1 for p in allp if p['ok70'] and p['kind'] != '범위'))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, 'w', encoding='utf-8') as f: json.dump(out, f, ensure_ascii=False, indent=1)
    print('판별 가장 잘 맞는 부분:', len(allp), '칸 · 70% 인정', out['n_ok70'], '→', os.path.relpath(a.out, ROOT))
    return 0


if __name__ == '__main__':
    sys.exit(main())

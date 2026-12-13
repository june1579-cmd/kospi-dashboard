# 잘 맞는 부분만 조합한 모의 투자 시험(2026-12-13 사용자 요청 — "잘 맞는것 으로만 조합해서 모의 투자 패턴 전부 시험, 기간은 12월")
#   사용자 선택: 기간 = 12월 지난 9거래일(12/1~12/11) · 넣을 부분 = 판마다 상위 3개 전부(docs/ops/data/bestfit.json) · 상품 = ETF + 코스피200 선물 + 위클리 옵션
#               · 조합 = 단독·2개·3개 겹침 전부(같은 날 같은 쪽일 때만 거래) + '수익 1%만 보고 매도' 패턴 추가 · 보고 = 대화 표만
#   읽기만 한다: 모의투자 연구소의 창고(paper.core.Data)·가상 체결(simulate)·비용 규칙(paper/rules.json)을 그대로 쓴다. 장부·규칙·등급은 건드리지 않는다.
#   주의(결과와 함께 적음): 12/1~12/11 은 '잘 맞는 부분'을 고를 때 이미 본 기간이고, 9거래일에 수천 꼴을 시험하므로 우연히 좋은 꼴이 반드시 나온다 → 무작위 비교를 함께 낸다.
#   패턴: A 시간 청산(15:15) · B 수익 +1% 지정가 매도(못 닿으면 15:15) · C +1% 매도 / −1% 손절 · D 전일 종가 ±1% 자리 지정가(도달 목표)
#   상품: etf = KODEX 200 / 인버스 · lev = 레버리지 / 인버스2X · fut = 선물 매수 / 매도 · opt = 가장 가까운 만기 등가격 콜 매수 / 풋 매수
import argparse, csv, itertools, json, math, os, random, sys
from bisect import bisect_left

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from paper.core import Data, simulate, jload                     # noqa: E402
from paper.agents import veh_plan, T_OUT                         # noqa: E402
from paper.opt import CO, tick, sec, hms                         # noqa: E402

PATS = {'A': '시간 청산(15:15)', 'B': '수익 +1% 매도', 'C': '+1% 매도 / −1% 손절', 'D': '전일 종가 ±1% 자리 매도'}
VEHS = {'etf': 'KODEX 200 / 인버스', 'lev': '레버리지 / 인버스2X', 'fut': '코스피200 선물', 'opt': '위클리 옵션(등가격 콜·풋 매수)'}
T0, T_POST, T_FO = 90000, 91100, 93000      # 장 전 값 = 09:00 · 09:10판 = 09:11(연구소 관례) · 선물옵션 개장 직후 판 = 09:30(실제로 09:20~09:28 에 나옴)
P = lambda *a: os.path.join(ROOT, *a)


def rows(*a):
    try:
        with open(P(*a), encoding='utf-8') as f: return list(csv.DictReader(f))
    except Exception: return []


def num(v):
    try:
        x = float(v); return x if math.isfinite(x) else None
    except Exception: return None


# ---------------------------------------------------------------- 신호(판마다 상위 3개) → 날마다 (쪽, 알 수 있던 시각)
def build_signals(X, days):
    reg = lambda d: (X.q.get(X.prev.get(d) or '') or {}).get('regime')       # 전 거래일 국면(가장 잘 맞는 부분을 고를 때 쓴 조건과 같은 뜻)
    qv = lambda d, k: num((X.q.get(X.prev.get(d) or '') or {}).get(k))
    V = jload(P('docs', 'verdict', 'data', 'verdict.json'), {}) or {}; BL = jload(P('docs', 'verdict', 'data', 'back_long.json'), {}) or {}
    logs = (V.get('log') or {}).get('rows') or []
    kospi_p = {r['target_date']: (r['p'], '재현') for r in (BL.get('rows') or {}).get('kospi') or []}
    for r in sorted(logs, key=lambda r: r.get('made', '')):
        if r.get('target') == 'kospi' and r.get('h') == 1 and r.get('made', '') < r['target_date'] + ' 09:00': kospi_p[r['target_date']] = (r['p_up'], '기록')

    def p8(d):                                                   # 그날 장 열기 전까지 나온 8거래일 방향 가운데 가장 늦게 낸 것
        c = [r for r in logs if r.get('target') == 'k200' and r.get('h') == 8 and r.get('made', '') < d + ' 09:00' and r['target_date'] >= d]
        return max(c, key=lambda r: r['made'])['p_up'] if c else None
    fo = {}
    for r in rows('fo', 'data', 'backtest_k200.csv'): fo[(r['tkey'], r['target'])] = num(r['p_up'])
    for r in rows('fo', 'data', 'pred_log.csv'): fo.setdefault((r['tkey'], r['target']), num(r['p_up']))
    sg = lambda p, lo=50, hi=50: 0 if p is None else (1 if p >= hi else (-1 if p < lo or (lo != hi and p <= lo) else 0))
    S = []

    def add(key, board, name, t, fn, how):
        by = {}
        for d in days:
            try: s = fn(d)
            except Exception: s = 0
            by[d] = int(s or 0)
        S.append(dict(key=key, board=board, name=name, t=t, how=how, by=by, n=sum(1 for v in by.values() if v)))
    add('V1', '통합 결론', '코스피 1거래일 방향', T0, lambda d: sg((kospi_p.get(d) or (None,))[0]), '확률 50% 이상 = 매수 쪽, 미만 = 매도 쪽')
    add('V2', '통합 결론', '코스피200 1거래일 방향', T0, lambda d: sg((X.verdict.get(d) or {}).get('p')), '확률 50% 이상 = 매수 쪽, 미만 = 매도 쪽')
    add('V3', '통합 결론', '코스피200 8거래일 방향', T0, lambda d: sg(p8(d)), '그날 장 전까지 나온 8거래일 확률 50% 이상 = 매수 쪽(기록은 12/2 저녁부터)')
    add('K1', '코스피 대시보드', '5일 안 급락·청산 — 상승 추세 국면', T0, lambda d: 0 if reg(d) != '상승 추세' or qv(d, 'p_risk') is None else (-1 if qv(d, 'p_risk') >= 0.27 else 1),
        '전 거래일 국면이 상승 추세인 날만 · 위험 확률 27% 이상 = 매도 쪽, 미만 = 매수 쪽')
    add('K2', '코스피 대시보드', '5일 안 급락·청산 — VKOSPI 높음', T0, lambda d: 0 if qv(d, 'p_risk') is None or (qv(d, 'vkospi') or 99) < 22 else (-1 if qv(d, 'p_risk') >= 0.27 else 1),
        'VKOSPI 22 이상인 날(12월은 모든 날) · 위험 확률 27% 이상 = 매도 쪽, 미만 = 매수 쪽')
    add('K3', '코스피 대시보드', '10거래일 상승 — 고변동 청산 국면', T0, lambda d: 0 if reg(d) != '고변동 청산' or qv(d, 'p_up') is None else (1 if qv(d, 'p_up') >= 0.5 else -1),
        '전 거래일 국면이 고변동 청산인 날만 · 상승 확률 50% 이상 = 매수 쪽')
    add('F1', '선물옵션', '코스피200 개장 직후 방향 — 확률 강한 날', T_FO, lambda d: sg(fo.get(('k200o', d)), 30, 70), '확률 70% 이상 = 매수 쪽 · 30% 이하 = 매도 쪽 · 그 사이는 쉼')
    add('F2', '선물옵션', '코스피200 아침 06:37 방향 — 하락 추세 국면', T0, lambda d: 0 if reg(d) != '하락 추세' else sg(fo.get(('k200', d))), '전 거래일 국면이 하락 추세인 날만')
    add('F3', '선물옵션', '코스피200 개장 직후 방향 — 하락 추세 국면', T_FO, lambda d: 0 if reg(d) != '하락 추세' else sg(fo.get(('k200o', d))), '전 거래일 국면이 하락 추세인 날만')
    hit = lambda d, b, k: ((X.hits.get(d) or {}).get(b) or {}).get(k)
    add('R1', '장중 도달 확률', '09:10판 고가 +1% 닿음 — 하락 추세 국면', T_POST, lambda d: 0 if reg(d) != '하락 추세' else sg(hit(d, 'post', 'p_up1')), '전 거래일 국면이 하락 추세인 날만')
    add('R2', '장중 도달 확률', '06:50판 고가 +1% 닿음 — 하락 추세 국면', T0, lambda d: 0 if reg(d) != '하락 추세' else sg(hit(d, 'pre', 'p_up1')), '전 거래일 국면이 하락 추세인 날만')
    add('R3', '장중 도달 확률', '09:10판 저가 −1% 닿음 — 확률 강한 날', T_POST, lambda d: -sg(hit(d, 'post', 'p_dn1'), 30, 70),
        '닿을 확률 70% 이상 = 매도 쪽 · 30% 이하(안 닿는다) = 매수 쪽 · 그 사이는 쉼')
    add('P1', '모의투자 연구소', '연구소 통과 신호(분기물 콜벽)', T0, lambda d: 1 if X.holding('lab', d, 3) else 0, '보유 기간(3거래일)인 날 매수 쪽')
    add('P2', '모의투자 연구소', '연구소 다른 통과 조합', T0, lambda d: 1 if X.labx_open(d) >= 1 else 0, '통과 조합이 1개 이상 보유 기간인 날 매수 쪽')
    add('P3', '모의투자 연구소', '애프터마켓 → 다음 날', T0, lambda d: 0 if X.am.get(X.prev.get(d) or '') is None else (1 if X.am[X.prev[d]] >= 0.5 else (-1 if X.am[X.prev[d]] <= -0.5 else 0)),
        '전 거래일 애프터마켓 대형 50 등락 +0.5% 이상 = 매수 쪽 · −0.5% 이하 = 매도 쪽')
    return S


# ---------------------------------------------------------------- 하루 한 번의 가상 거래
def run_dir(X, d, side, veh, t, pat):
    pl = veh_plan(X, d, side, veh, t, T_OUT, tp_level=(1.0 * side if pat == 'D' else None))
    if not pl: return None
    day = X.day(pl['inst'], d); tp = pl.get('tp_px'); sl = None
    if pat in ('B', 'C'):
        i = bisect_left(day.t, t)
        if i >= len(day.t): return None
        raw = float(day.o[i]); ein = raw + pl['side'] * day.slip(raw)
        tp = day.snap(ein * (1 + 0.01 * pl['side']))             # 그 상품 값으로 들어간 값보다 1% 유리한 자리에 지정가
        if pat == 'C': sl = 1.0
    r = simulate(day, pl['side'], t, T_OUT, tp_px=tp, sl_pct=sl)
    if r: r['name'] = day.name
    return r


def run_opt(X, d, side, t, pat):
    """가장 가까운 만기 등가격 콜(매수 쪽)·풋(매도 쪽) 매수. 수익률은 기초자산 기준 %(잠금 규칙 cost.opt.ret)"""
    O = X.O; pk = O.pick(d, t, '전부')
    if pk is None: return None
    g, K, F = pk; D = O.day(d); code = (g['ks'].get(K) or {}).get('C' if side > 0 else 'P')
    if code is None: return None
    cd = D['codes'][code]
    if O.last(cd, t, CO['fresh_min']) is None: return None
    e = O.enter(cd, t, CO['max_wait_min'])
    if e is None: return None
    i, raw_in = e; t_ent = int(cd['t'][i]); n = len(cd['t'])
    if t_ent >= T_OUT: return None
    fin = raw_in + tick(raw_in); j_time = bisect_left(cd['t'], T_OUT)
    t_trig = None; f = X.day('FUT', d)
    if pat in ('C', 'D') and f is not None:                      # 기초자산(선물)으로 보는 손절·도달
        t1 = hms(sec(t_ent) + 60); i0 = bisect_left(f.t, t1); i1 = bisect_left(f.t, T_OUT)
        if i1 > i0:
            f0 = f.at(t1) or float(f.o[i0])
            if pat == 'C': m = (f.l[i0:i1] <= f0 * 0.99) if side > 0 else (f.h[i0:i1] >= f0 * 1.01)
            else:
                lv = f.pc * (1 + 0.01 * side); m = (f.h[i0:i1] >= lv) if side > 0 else (f.l[i0:i1] <= lv)
                if side * (f0 - lv) >= 0: m = m & False            # 들어갈 때 이미 그 자리를 지나 있으면 목표 없이 시간으로만 나온다(ETF·선물 쪽 가상 체결과 같은 약속)
            if m.any(): t_trig = hms(sec(int(f.t[i0 + int(m.argmax())])) + 60)
    kt = tp = None
    if pat in ('B', 'C'):                                        # 비용을 빼고도 기초자산 기준 +1% 가 남는 프리미엄에 지정가 매도
        tp = (fin * (1 + CO['fee_pct'] / 100) + 0.01 * F) / (1 - CO['fee_pct'] / 100)
        tk = tick(tp); tp = round(math.ceil(tp / tk - 1e-9) * tk, 4)
        end = min(j_time, n)
        if end > i + 1:
            m = cd['h'][i + 1:end] >= tp
            if m.any(): kt = i + 1 + int(m.argmax())
    why, fout, tj = 'time', None, None
    if kt is not None and (t_trig is None or int(cd['t'][kt]) < t_trig): why, fout, tj = 'target', tp, int(cd['t'][kt])
    else:
        t_exit = T_OUT
        if t_trig is not None: t_exit, why = t_trig, ('stop' if pat == 'C' else 'target')
        j = max(bisect_left(cd['t'], t_exit), i + 1)
        if j < n: raw_out, tj = float(cd['o'][j]), int(cd['t'][j])
        else:
            raw_out, tj = float(cd['c'][-1]), int(cd['t'][-1])
            if why == 'time': why = 'close'
        fout = max(0.0, raw_out - tick(raw_out))
    fee = CO['fee_pct'] / 100 * (fin + fout); net_pts = fout - fin - fee
    return dict(t_in=t_ent, px_in=round(fin, 2), t_out=tj, px_out=round(fout, 2), why=why, net=round(net_pts / F * 100, 4),
                prem=round(net_pts / fin * 100, 1) if fin > 0 else None,
                name=f"{'콜' if side > 0 else '풋'} {K:g} · 만기 {g['dte']}일 전" if g['dte'] else f"{'콜' if side > 0 else '풋'} {K:g} · 만기일")


def main():
    ap = argparse.ArgumentParser()
    for k in ('bars', 'pdata', 'flow', 'theme', 'deriv'): ap.add_argument('--' + k, default=None)
    ap.add_argument('--start', default='2026-12-01'); ap.add_argument('--end', default='2026-12-11'); ap.add_argument('--out', default='combo_test.json')
    a = ap.parse_args()
    X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv)
    days = [d for d in X.dates if a.start <= d <= a.end]
    print('거래일', len(days), days)
    S = build_signals(X, days)
    for s in S: print(s['key'], s['name'], '|', ' '.join(f"{d[5:]}:{'+' if v > 0 else '-' if v < 0 else '·'}" for d, v in s['by'].items()))
    live = [s for s in S if s['n']]
    # 날·쪽·시각·상품·패턴마다 한 번씩만 가상 거래
    cache = {}

    def cell(d, side, t, veh, pat):
        k = (d, side, t, veh, pat)
        if k not in cache:
            try: cache[k] = run_opt(X, d, side, t, pat) if veh == 'opt' else run_dir(X, d, side, veh, t, pat)
            except Exception as e:
                cache[k] = None; print('거래 계산 실패', k, repr(e)[:120])
        return cache[k]
    times = sorted({s['t'] for s in S})
    base = {}                                                    # 견줄 값: 9거래일 내내 무조건 매수 쪽 / 매도 쪽
    for t in times:
        for veh in VEHS:
            for pat in PATS:
                for side in (1, -1):
                    v = [cell(d, side, t, veh, pat) for d in days]; ok = [x['net'] for x in v if x]
                    base[f'{t}|{veh}|{pat}|{side}'] = dict(n=len(ok), sum=round(sum(ok), 3), win=sum(1 for x in ok if x > 0), by=[None if x is None else x['net'] for x in v])
    rng = random.Random(20261213); res = []
    for k in (1, 2, 3):
        for M in itertools.combinations(live, k):
            t = max(m['t'] for m in M)
            act = [(d, M[0]['by'][d]) for d in days if M[0]['by'][d] and all(m['by'][d] == M[0]['by'][d] for m in M)]
            if not act: continue
            for veh in VEHS:
                for pat in PATS:
                    tr = [(d, s, cell(d, s, t, veh, pat)) for d, s in act]; ok = [(d, s, r) for d, s, r in tr if r]
                    if not ok: continue
                    nets = [r['net'] for _, _, r in ok]; tot = sum(nets)
                    pool = [d for d in days if cell(d, 1, t, veh, pat) and cell(d, -1, t, veh, pat)]
                    ge = cnt = 0
                    if len(pool) >= len(ok):
                        for _ in range(1000):
                            pick = rng.sample(pool, len(ok)); cnt += 1
                            ge += sum(cell(d, rng.choice((1, -1)), t, veh, pat)['net'] for d in pick) >= tot - 1e-9
                    res.append(dict(keys=[m['key'] for m in M], size=k, t=t, veh=veh, pat=pat, n=len(ok), skipped=len(tr) - len(ok), win=sum(1 for x in nets if x > 0),
                                    sum=round(tot, 3), mean=round(tot / len(ok), 3), worst=round(min(nets), 3), best=round(max(nets), 3),
                                    tp_hit=sum(1 for _, _, r in ok if r['why'] == 'target'), stop_hit=sum(1 for _, _, r in ok if r['why'] == 'stop'),
                                    p_rand=round(ge / cnt, 3) if cnt else None,
                                    tr=[[d[5:], s, r['net'], r['why'], r.get('t_in'), r.get('t_out'), r.get('name', '')] for d, s, r in ok]))
    # 태양·그림자(분 단위 신호): 그 판이 스스로 적어 둔 날짜별 순수익(자기 비용 규칙) — 단독과, 일 단위 신호가 같은 쪽인 날만
    lead = []
    L = jload(P('docs', 'lead', 'data', 'lead.json'), {}) or {}
    want = [('태양 전환', '코스피200 선물 매도', -1, {'th': 0.4, 'h': 10}), ('선행 격차', '코스피200 선물 매수', 1, {'m': 3, 'z': 2.5, 'h': 10}),
            ('선행 격차', 'KODEX 레버리지 매수', 1, {'m': 3, 'z': 2.5, 'h': 10})]
    for fam, tgt, dr, var in want:
        c = [s for s in L.get('signals') or [] if s.get('fam_label') == fam and s.get('target_label') == tgt and (s.get('variant') or {}) == var]
        if not c: continue
        s = c[0]
        dl = {f'{x[0][:4]}-{x[0][4:6]}-{x[0][6:]}': (x[1], x[2]) for x in s.get('daily') or []}
        dd = [(d, dl[d][0], dl[d][1]) for d in days if d in dl]
        row = dict(name=f'{fam} → {tgt}', variant=s.get('variant'), dir=dr, asof=(L.get('live') or {}).get('asof'), days=len(dd), trades=sum(x[2] for x in dd), sum=round(sum(x[1] for x in dd), 3),
                   by=[[d[5:], v, n] for d, v, n in dd], filt=[])
        for m in live:
            f = [(d, v, n) for d, v, n in dd if m['by'][d] == dr]
            if f: row['filt'].append(dict(key=m['key'], days=len(f), trades=sum(x[2] for x in f), sum=round(sum(x[1] for x in f), 3)))
        lead.append(row)
    out = dict(start=a.start, end=a.end, days=days, pats=PATS, vehs=VEHS, signals=[{k: s[k] for k in ('key', 'board', 'name', 't', 'how', 'by', 'n')} for s in S],
               base=base, results=res, lead=lead, notes=X.notes[:20],
               opt_fills={d: {str(t): {sd: (cell(d, sd, t, 'opt', 'A') or {}).get('name') for sd in (1, -1)} for t in times} for d in days})
    with open(a.out, 'w', encoding='utf-8') as f: json.dump(out, f, ensure_ascii=False)
    sig = [r for r in res if r['n'] >= 3 and r['p_rand'] is not None]
    print('시험한 꼴', len(res), '· 거래 3번 이상', len(sig), '· 그 가운데 무작위 상위 5% 안', sum(1 for r in sig if r['p_rand'] <= 0.05))
    return 0


if __name__ == '__main__':
    sys.exit(main())

# 테마 강세 종목 조합 시험(2026-12-13 사용자 요청 — "이 기준으로 종목을 테마 강세 종목을 선택해서 조합해봐 · 모의투자에 저장되어있는 것만 이용하지 말고 더 다양한 조합과 다양한 방향으로")
#   사용자 선택: 기간 = 9/8부터 전체 + 12월 따로 · 종목 고르기 = 대장주 / 상위 3종목 고루 / 덜 오른 종목 / 막 강세로 올라선 테마
#               · 방향 = 따라가기 / 되돌림 / 종목 매수 + 선물 매도 / 지수 신호가 매도 쪽인 날은 인버스·선물 매도 · 지수 기준 3가지는 전부 시험해 비교
#               · 진입 = 강세로 올라선 순간, 청산 = "테마가 식는 기준을 분석해서 정하고 기준에 닿으면 바로 손절" · 보고 = 대화 표만
#   두 단계:  collect — 시험할 사건(테마가 강세로 올라선 순간)의 구성 종목 1분봉을 한국투자(조회만)에서 받아 theme-bars 가지에 쌓는다(모의투자 창고에는 없는 종목들)
#             test    — ① 식는 기준을 앞 절반 날짜에서 고르고 ② 그 기준으로 종목 가상 거래(뒤 절반·12월은 처음 보는 구간) ③ 지수 기준·방향·종목 고르기를 겹쳐 비교
#   읽기만 한다: 모의투자 연구소의 가상 체결(simulate)·비용 규칙(paper/rules.json)을 그대로 쓰고 장부·규칙·등급·웹판은 건드리지 않는다. 주문은 내지 않는다.
#   약속: 5분 눈금 't' 는 그 5분의 시작 → 그 눈금의 값은 5분 뒤에 안다(진입·청산 결정 시각 = 눈금 + 5분, 체결은 그다음 1분봉 시가).
import argparse, csv, glob, gzip, json, math, os, random, subprocess, sys, time
from bisect import bisect_left

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
T_END = 151500
BUCKETS = (('09:30', '10:25'), ('10:30', '11:55'), ('12:00', '14:00'))      # 시간대마다 먼저 올라선·점수 높은 순으로 2개씩 = 하루 최대 6번
PER_BUCKET, K_MEMBERS = 2, 5
known = lambda hhmm: (int(hhmm[:2]) * 60 + int(hhmm[3:]) + 5) // 60 * 10000 + (int(hhmm[:2]) * 60 + int(hhmm[3:]) + 5) % 60 * 100      # 눈금 → 알 수 있는 시각(HHMMSS)
P = lambda *a: os.path.join(ROOT, *a)


def jload(p, default=None):
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except Exception: return default


def num(v):
    try:
        x = float(v); return x if math.isfinite(x) else None
    except Exception: return None


# ---------------------------------------------------------------- 테마 5분 눈금 → 사건(강세로 올라선 순간)
TM = jload(P('theme', 'data', 'themes.json'), {}) or {}
T_CODES = {t['id']: t.get('codes', []) for t in TM.get('themes', [])}
T_NAME = {t['id']: t.get('name', t['id']) for t in TM.get('themes', [])}
ST = TM.get('stocks', {})


def members(gid):
    """구성 종목 가운데 시가총액 큰 순 5개(관리·경고 표시 종목 제외) — 종목 지도는 지금 것을 지난 날에도 쓴다(주의로 적음)"""
    cs = [c for c in T_CODES.get(gid, []) if c in ST and not (len(ST[c]) > 4 and ST[c][4])]
    return sorted(cs, key=lambda c: (-(ST[c][3] or 0), c))[:K_MEMBERS]


def frames(td, d):
    p = os.path.join(td, 'grp5', d + '.csv.gz')
    if not os.path.exists(p): return None
    g = pd.read_csv(p, usecols=['t', 'gid', 'n', 'ret', 'breadth', 'score', 'state'])
    g = g[g['gid'].astype(str).str.startswith('T') & (g['n'] >= 3) & (g['t'] >= '09:00') & (g['t'] <= '15:15')]
    if not len(g): return None
    return {k: g.pivot(index='t', columns='gid', values=k).sort_index() for k in ('state', 'score', 'ret', 'breadth')}


def day_events(F):
    """테마마다 그날 처음 강세(state 2)로 올라선 눈금(09:30~14:00). re = 식었다가 다시 올라선 두 번째 눈금"""
    T = list(F['state'].index); out = []
    for gid in F['state'].columns:
        s = F['state'][gid].values; sc = F['score'][gid].values
        ons = [i for i in range(1, len(T)) if s[i] == 2 and s[i - 1] == s[i - 1] and s[i - 1] != 2 and '09:30' <= T[i] <= '14:00']
        if not ons: continue
        i = ons[0]; row = F['score'].iloc[i]
        out.append(dict(gid=gid, i=i, t0=T[i], score=float(sc[i]), rise15=float(sc[i] - sc[max(0, i - 3)]) if sc[max(0, i - 3)] == sc[max(0, i - 3)] else None,
                        rank=int((row > sc[i]).sum()) + 1, re=ons[1] if len(ons) > 1 else None))
    return out, T


def pick_slots(ev):
    out = []
    for lo, hi in BUCKETS:
        c = sorted([e for e in ev if lo <= e['t0'] <= hi and len(members(e['gid'])) >= 3], key=lambda e: (e['t0'], -e['score'], e['gid']))
        out += c[:PER_BUCKET]
    return out


# 식는 기준 후보: (이름, 함수(값 묶음 a, 진입 눈금부터 센 번호 i) → 그 눈금에서 식었다고 보는가)
RULES = [
    ('강세 판정에서 벗어나면(바로)', lambda a, i: a['state'][i] < 2),
    ('강세 판정에서 10분 연속 벗어나면', lambda a, i: i >= 2 and a['state'][i] < 2 and a['state'][i - 1] < 2),
    ('판정이 보통 이하로 내려가면', lambda a, i: a['state'][i] <= 0),
    ('점수 70 아래', lambda a, i: a['score'][i] < 70), ('점수 60 아래', lambda a, i: a['score'][i] < 60),
    ('점수가 고점보다 10 내려가면', lambda a, i: np.nanmax(a['score'][:i + 1]) - a['score'][i] >= 10),
    ('점수가 고점보다 20 내려가면', lambda a, i: np.nanmax(a['score'][:i + 1]) - a['score'][i] >= 20),
    ('오른 종목 비율 50% 아래', lambda a, i: a['breadth'][i] < 50), ('오른 종목 비율 60% 아래', lambda a, i: a['breadth'][i] < 60),
    ('테마 수익이 고점보다 0.3%p 밀리면', lambda a, i: np.nanmax(a['ret'][:i + 1]) - a['ret'][i] >= 0.3),
    ('테마 수익이 고점보다 0.5%p 밀리면', lambda a, i: np.nanmax(a['ret'][:i + 1]) - a['ret'][i] >= 0.5),
    ('테마 수익이 고점보다 1.0%p 밀리면', lambda a, i: np.nanmax(a['ret'][:i + 1]) - a['ret'][i] >= 1.0),
    ('진입 때보다 0.3%p 내려가면', lambda a, i: a['ret'][i] <= a['ret'][0] - 0.3), ('진입 때보다 0.5%p 내려가면', lambda a, i: a['ret'][i] <= a['ret'][0] - 0.5),
]
RULE = dict(RULES)


def arrays(F, gid, i): return {k: F[k][gid].values[i:] for k in F}


def trig(a, fn):
    """진입 눈금 뒤 처음 기준에 닿는 눈금 번호(없으면 None)"""
    for i in range(1, len(a['ret'])):
        try:
            if fn(a, i): return i
        except Exception: pass
    return None


# ---------------------------------------------------------------- collect: 구성 종목 1분봉 받기(한국투자, 조회만)
def git(cwd, *a): return subprocess.run(['git', *a], cwd=cwd, capture_output=True, text=True)


def cmd_collect(a):
    from reach.kis import KIS
    from reach.bars import stock_bars
    k = KIS(gap=a.gap)
    if not k.ok(): print('KIS 키 없음 — 받지 못함'); return 1
    days = sorted(os.path.basename(f)[:10] for f in glob.glob(os.path.join(a.td, 'grp5', '2*.csv.gz')))
    os.makedirs(os.path.join(a.tb, 'bars'), exist_ok=True); t_start = time.time(); done = fail = 0

    def push(msg):
        git(a.tb, 'add', '-A', 'bars')
        if git(a.tb, 'diff', '--cached', '--quiet').returncode == 0: return
        git(a.tb, 'commit', '-q', '-m', msg)
        for _ in range(3):
            if git(a.tb, 'push', '-q', 'origin', 'HEAD:theme-bars').returncode == 0: return
            time.sleep(5)
        print('theme-bars push 실패')
    for n, d in enumerate(days):
        out = os.path.join(a.tb, 'bars', d + '.csv.gz')
        if os.path.exists(out): continue
        if time.time() - t_start > a.max_min * 60: print('시간 제한 — 다음 실행에서 이어 받음', d); break
        F = frames(a.td, d)
        if F is None: continue
        ev, _ = day_events(F); codes = sorted({c for e in pick_slots(ev) for c in members(e['gid'])}); rows = []
        for c in codes:
            r = None
            for _ in range(2):
                try: r = stock_bars(k, c, d.replace('-', ''), 'J', '153000', '090000')
                except Exception as ex: r = None; print('받기 오류', d, c, repr(ex)[:80])
                if r: break
            if not r: fail += 1; continue
            rows += [(d, c, t, o, h, l, cl, v) for t, o, h, l, cl, v in r if None not in (o, h, l, cl)]
        with gzip.open(out, 'wt', newline='', encoding='utf-8') as f:
            w = csv.writer(f); w.writerow(['date', 'code', 'time', 'o', 'h', 'l', 'c', 'v']); w.writerows(rows)
        done += 1; print(d, '종목', len(codes), '봉', len(rows), '· 호출', k.calls, flush=True)
        if done % 8 == 0: push(f'테마 조합 시험 분봉 ~{d}')
    push('테마 조합 시험 분봉(끝)')
    print('받은 날', done, '· 못 받은 종목·날', fail, '· 한국투자 호출', k.calls)
    return 0


# ---------------------------------------------------------------- test
def cmd_test(a):
    from paper.core import Data, Day, simulate
    X = Data(a.bars, a.pdata, None, a.td, a.deriv)
    days = sorted(os.path.basename(f)[:10] for f in glob.glob(os.path.join(a.td, 'grp5', '2*.csv.gz')))
    days = [d for d in days if d in set(X.dates)]
    half = len(days) // 2; H = {d: ('앞' if i < half else '뒤') for i, d in enumerate(days)}
    print('거래일', len(days), days[0], '~', days[-1], '· 앞 절반 끝', days[half - 1])
    FR = {d: frames(a.td, d) for d in days}

    # ── ① 식는 기준: 모든 사건(테마 평균 수익, 비용 전)으로 앞 절반에서 고른다
    cool = []
    for d in days:
        if FR[d] is None: continue
        ev, T = day_events(FR[d])
        for e in ev:
            ar = arrays(FR[d], e['gid'], e['i'])
            if ar['ret'][0] != ar['ret'][0]: continue
            last = len(ar['ret']) - 1
            for nm, fn in RULES + [('60분 보유', lambda a_, i: i >= 12), ('끝까지 보유(15:15)', lambda a_, i: False)]:
                kx = trig(ar, fn); kx = last if kx is None else kx
                if ar['ret'][kx] != ar['ret'][kx]: continue
                cool.append((d, H[d], nm, ar['ret'][kx] - ar['ret'][0], kx * 5, ar['ret'][last] - ar['ret'][kx]))
    C = pd.DataFrame(cool, columns=['d', 'half', 'rule', 'pl', 'hold', 'after'])
    ctab = []
    for nm, g in C.groupby('rule'):
        r = dict(rule=nm)
        for h in ('앞', '뒤'):
            x = g[g['half'] == h]; r[h] = dict(n=int(len(x)), pl=round(float(x['pl'].mean()), 3), win=round(float((x['pl'] > 0.25).mean()) * 100, 1), hold=float(x['hold'].median()), after=round(float(x['after'].mean()), 3))
        x = g[g['d'] >= '2026-12-01']; r['12월'] = dict(n=int(len(x)), pl=round(float(x['pl'].mean()), 3), after=round(float(x['after'].mean()), 3)) if len(x) else None
        ctab.append(r)
    cand = [r for r in ctab if r['rule'] in RULE]
    best = max(cand, key=lambda r: r['앞']['pl'])['rule']
    print('식는 기준(앞 절반에서 고름):', best)

    # ── ② 지수 기준(날마다): 선물옵션 개장 직후 · 장중 도달 09:10판 · 급락·청산 위험
    fo = {}
    for f in ('backtest_k200.csv', 'pred_log.csv'):
        try:
            for r in csv.DictReader(open(P('fo', 'data', f), encoding='utf-8')): fo.setdefault((r['tkey'], r['target']), num(r['p_up']))
        except Exception: pass
    IDX = {}
    for d in days:
        pv = X.prev.get(d) or ''; q = X.q.get(pv) or {}; hp = (X.hits.get(d) or {}).get('post') or {}
        pf, pr = fo.get(('k200o', d)), num(q.get('p_risk')); dn, up = num(hp.get('p_dn1')), num(hp.get('p_up1'))
        IDX[d] = dict(fo=pf, risk=pr, dn=dn, up=up, lo50=num(hp.get('lo_q50')),
                      F=0 if pf is None else (1 if pf >= 70 else (-1 if pf <= 30 else 0)), R=0 if dn is None else (1 if dn <= 30 else (-1 if dn >= 70 else 0)),
                      U=0 if up is None else (1 if up >= 70 else 0), K=None if pr is None else (1 if pr < 0.27 else -1))
    GATES = {'지수 기준 안 씀': lambda x: True, '선물옵션 개장 직후 매수 쪽(70%↑)': lambda x: x['F'] == 1, '09:10판 저가 −1% 안 닿는다(30%↓)': lambda x: x['R'] == 1,
             '09:10판 고가 +1% 닿는다(70%↑)': lambda x: x['U'] == 1, '급락·청산 위험 낮음(27%↓)': lambda x: x['K'] == 1, '세 기준 모두 매수 쪽': lambda x: x['F'] == 1 and x['R'] == 1 and x['K'] == 1,
             '선물옵션 개장 직후 매도 쪽(30%↓)': lambda x: x['F'] == -1, '급락·청산 위험 높음(27%↑)': lambda x: x['K'] == -1}

    # ── ③ 종목 가상 거래
    def stock_days(d):
        p = os.path.join(a.tb, 'bars', d + '.csv.gz')
        if not os.path.exists(p): return {}
        df = pd.read_csv(p, dtype={'code': str, 'time': str}).dropna(subset=['o', 'h', 'l', 'c'])
        out = {}
        for c, g in df.groupby('code'):
            g = g.assign(t=g['time'].astype(int)).sort_values('t')
            if len(g) < 200: continue
            out[c] = Day(g['t'].to_numpy(), g['o'].to_numpy(float), g['h'].to_numpy(float), g['l'].to_numpy(float), g['c'].to_numpy(float), float(g['o'].iloc[0]), 1.0, 'stock', name=(ST.get(c) or [c])[0])
        return out
    EXITS = ['식는 기준', '강세 판정 벗어남', '60분 보유', '15:15 까지', '식는 기준 + 수익 1% 매도', '식는 기준 + 손절 −2%', '식는 기준 또는 지수가 예상 저가 아래']
    trades = []; n_ev = n_sel = 0; miss = 0

    def t_exit(ar, T, i0, rule_fn, cap=None):
        kx = trig(ar, rule_fn)
        if cap is not None and (kx is None or kx > cap): kx = cap if cap < len(ar['ret']) else None
        return T_END if kx is None else min(T_END, known(T[i0 + kx]))
    for d in days:
        F = FR[d]
        if F is None: continue
        ev, T = day_events(F); n_ev += len(ev); sel = pick_slots(ev); SD = stock_days(d)
        fut = X.day('FUT', d); k2 = X.day('K200', d); ix = IDX[d]
        for e in sel:
            mem = [c for c in members(e['gid']) if c in SD]
            if len(mem) < 3: miss += 1; continue
            n_sel += 1; ar = arrays(F, e['gid'], e['i']); t_in = known(e['t0'])
            rets = {}
            for c in mem:
                px = SD[c].at(t_in)
                if px: rets[c] = px / SD[c].o[0] - 1
            if len(rets) < 3: continue
            order = sorted(rets, key=lambda c: -rets[c])
            picks = {'대장주(가장 많이 오른 종목)': order[:1], '상위 3종목 고루': order[:3], '덜 오른 종목': order[-1:], '구성 5종목 전부(견줄 값)': order}
            tx = {'식는 기준': t_exit(ar, T, e['i'], RULE[best]), '강세 판정 벗어남': t_exit(ar, T, e['i'], RULES[0][1]), '60분 보유': t_exit(ar, T, e['i'], lambda a_, i: i >= 12), '15:15 까지': T_END}
            tx['식는 기준 + 수익 1% 매도'] = tx['식는 기준 + 손절 −2%'] = tx['식는 기준']
            t_ix = tx['식는 기준']                                  # 지수(KODEX 200)가 09:10판 예상 저가(중간값) 아래로 내려가면 그때 나온다
            if k2 is not None and ix['lo50'] is not None:
                lv = k2.pc * (1 + ix['lo50'] / 100); j0 = bisect_left(k2.t, t_in); j1 = bisect_left(k2.t, t_ix)
                if j1 > j0:
                    m = k2.l[j0:j1] <= lv
                    if m.any(): t_ix = int(k2.t[j0 + int(m.argmax())]) + 100
            tx['식는 기준 또는 지수가 예상 저가 아래'] = t_ix
            base = dict(d=d, half=H[d], gid=e['gid'], t0=e['t0'], rank=e['rank'], rise=e['rise15'], score=e['score'])

            def one(c, mode, ex, t_i=None, t_o=None):
                day = SD[c]; ti = t_i or t_in; to = t_o or tx[ex]
                if to <= ti: return None
                kw = {}
                if ex == '식는 기준 + 수익 1% 매도':
                    j = bisect_left(day.t, ti)
                    if j >= len(day.t): return None
                    raw = float(day.o[j]); kw['tp_px'] = day.snap((raw + day.slip(raw)) * 1.01)
                if ex == '식는 기준 + 손절 −2%': kw['sl_pct'] = 2.0
                if mode == '되돌림(1% 눌리면 매수)':
                    px = day.at(ti)
                    if not px: return None
                    kw.update(touch_px=day.snap(px * 0.99), t_last=to)
                    if 'tp_px' in kw: kw['tp_px'] = day.snap(kw['touch_px'] * 1.01)       # 눌려서 산 값보다 1% 위에 지정가
                return simulate(day, 1, ti, to, **kw)
            for pk, cs in picks.items():
                for ex in EXITS:
                    # 따라가기 + 시장 빼기(같은 시각 선물 매도)
                    rs = [one(c, '따라가기', ex) for c in cs]; rs = [r for r in rs if r]
                    if rs:
                        net = sum(r['net'] for r in rs) / len(rs)
                        trades.append(dict(base, pick=pk, mode='따라가기', exit=ex, net=round(net, 4), hold=round(sum((r['t_out'] // 10000 * 60 + r['t_out'] // 100 % 100) - (r['t_in'] // 10000 * 60 + r['t_in'] // 100 % 100) for r in rs) / len(rs)),
                                           tp=sum(r['why'] == 'target' for r in rs), sl=sum(r['why'] == 'stop' for r in rs), codes=','.join(cs[:3])))
                        if fut is not None:
                            hs = [simulate(fut, -1, r['t_in'], max(r['t_out'], r['t_in'] + 100)) for r in rs]; hs = [h for h in hs if h]
                            if len(hs) == len(rs):
                                trades.append(dict(base, pick=pk, mode='종목 매수 + 선물 매도', exit=ex, net=round(net + sum(h['net'] for h in hs) / len(hs), 4), hold=0, tp=0, sl=0, codes=','.join(cs[:3])))
                        if k2 is not None and pk.startswith('구성') and ex in ('식는 기준', '15:15 까지'):       # 같은 시각 KODEX 200 을 산 것(시장만)
                            ms = [simulate(k2, 1, r['t_in'], max(r['t_out'], r['t_in'] + 100)) for r in rs]; ms = [m for m in ms if m]
                            if ms: trades.append(dict(base, pick='KODEX 200(시장만)', mode='따라가기', exit=ex, net=round(sum(m['net'] for m in ms) / len(ms), 4), hold=0, tp=0, sl=0, codes=''))
                    if ex in ('식는 기준', '15:15 까지', '식는 기준 + 수익 1% 매도'):
                        rs = [one(c, '되돌림(1% 눌리면 매수)', ex) for c in cs]; rs = [r for r in rs if r]
                        if rs: trades.append(dict(base, pick=pk, mode='되돌림(1% 눌리면 매수)', exit=ex, net=round(sum(r['net'] for r in rs) / len(rs), 4), hold=0, tp=0, sl=0, codes=','.join(cs[:3])))
                # 되돌림 2: 식었다가 다시 강세로 올라설 때 매수(그때부터 다시 식는 기준)
                if e['re'] is not None:
                    ar2 = arrays(F, e['gid'], e['re']); ti2 = known(T[e['re']])
                    for ex, fn in (('식는 기준', RULE[best]), ('15:15 까지', None)):
                        to2 = T_END if fn is None else t_exit(ar2, T, e['re'], fn)
                        rs = [one(c, '따라가기', '15:15 까지', t_i=ti2, t_o=to2) for c in cs]; rs = [r for r in rs if r]
                        if rs: trades.append(dict(base, pick=pk, mode='되돌림(식었다 다시 올라설 때)', exit=ex, net=round(sum(r['net'] for r in rs) / len(rs), 4), hold=0, tp=0, sl=0, codes=','.join(cs[:3])))
    print('사건 전체', n_ev, '· 시험한 사건', n_sel, '· 분봉이 모자라 뺀 사건', miss, '· 거래 줄', len(trades))
    TR = pd.DataFrame(trades)
    TFS = {'모든 올라선 테마': lambda t: pd.Series(True, index=t.index), '그 시각 점수 1~3위 테마': lambda t: t['rank'] <= 3, '급히 올라선 테마(15분 새 점수 +20↑)': lambda t: t['rise'] >= 20}

    def summ(x):
        if not len(x): return None
        dm = x.groupby('d')['net'].mean(); se = dm.std(ddof=1) / math.sqrt(len(dm)) if len(dm) > 1 else None
        return dict(n=int(len(x)), days=int(len(dm)), mean=round(float(x['net'].mean()), 3), win=round(float((x['net'] > 0).mean()) * 100, 1), sum=round(float(x['net'].sum()), 2),
                    worst=round(float(x['net'].min()), 2), t=round(float(dm.mean() / se), 2) if se and se > 0 else None)
    res = []
    for gk, gf in GATES.items():
        okd = {d for d in days if gf(IDX[d])}; G = TR[TR['d'].isin(okd)]
        for tk, tf in TFS.items():
            G2 = G[tf(G)]
            for (pk, md, ex), x in G2.groupby(['pick', 'mode', 'exit']):
                res.append(dict(gate=gk, theme=tk, pick=pk, mode=md, exit=ex, all=summ(x), front=summ(x[x['half'] == '앞']), back=summ(x[x['half'] == '뒤']), dec=summ(x[x['d'] >= '2026-12-01'])))
    # ── ④ 지수 신호가 매도 쪽인 날: 인버스·선물 매도(09:30 → 15:15, 수익 1% 매도도)
    from paper.agents import veh_plan
    bear = []
    for nm, fn in (('선물옵션 개장 직후 매도 쪽(30%↓)', lambda x: x['F'] == -1), ('09:10판 저가 −1% 닿는다(70%↑)', lambda x: x['R'] == -1), ('급락·청산 위험 높음(27%↑)', lambda x: x['K'] == -1),
                   ('둘 다(선물옵션 매도 쪽 + 저가 닿는다)', lambda x: x['F'] == -1 and x['R'] == -1), ('견줄 값: 모든 날', lambda x: True)):
        for veh in ('etf', 'lev', 'fut'):
            for pat in ('15:15 까지', '수익 1% 매도'):
                rows = []
                for d in days:
                    if not fn(IDX[d]): continue
                    pl = veh_plan(X, d, -1, veh, 93000, T_END)
                    if not pl: continue
                    day = X.day(pl['inst'], d); tp = None
                    if pat != '15:15 까지':
                        j = bisect_left(day.t, 93000)
                        if j >= len(day.t): continue
                        raw = float(day.o[j]); tp = day.snap((raw + pl['side'] * day.slip(raw)) * (1 + 0.01 * pl['side']))
                    r = simulate(day, pl['side'], 93000, T_END, tp_px=tp)
                    if r: rows.append(dict(d=d, half=H[d], net=r['net']))
                x = pd.DataFrame(rows)
                if len(x): bear.append(dict(gate=nm, veh=veh, pat=pat, all=summ(x), front=summ(x[x['half'] == '앞']), back=summ(x[x['half'] == '뒤']), dec=summ(x[x['d'] >= '2026-12-01'])))
    out = dict(days=days, half_end=days[half - 1], n_events=n_ev, n_tested=n_sel, n_missing=miss, cool=ctab, cool_best=best,
               idx={d: {k: IDX[d][k] for k in ('F', 'R', 'U', 'K')} for d in days}, gate_days={k: sum(1 for d in days if f(IDX[d])) for k, f in GATES.items()},
               results=res, bear=bear, sample=TR[(TR['pick'].str.startswith('대장주')) & (TR['mode'] == '따라가기') & (TR['exit'] == '식는 기준')].tail(40).to_dict('records'),
               names={g: T_NAME.get(g, g) for g in TR['gid'].unique()} if len(TR) else {})
    with open(a.out, 'w', encoding='utf-8') as f: json.dump(out, f, ensure_ascii=False)
    print('꼴', len(res), '→', a.out)
    return 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('cmd', choices=['collect', 'test', 'plan'])
    for k in ('td', 'tb', 'bars', 'pdata', 'deriv'): ap.add_argument('--' + k, default=None)
    ap.add_argument('--gap', type=float, default=0.35); ap.add_argument('--max-min', type=float, default=150); ap.add_argument('--out', default='theme_combo.json')
    a = ap.parse_args()
    if a.cmd == 'plan':                                           # 받을 양만 센다(한국투자 호출 없음)
        days = sorted(os.path.basename(f)[:10] for f in glob.glob(os.path.join(a.td, 'grp5', '2*.csv.gz'))); n = e_n = 0
        for d in days:
            F = frames(a.td, d)
            if F is None: continue
            ev, _ = day_events(F); sel = pick_slots(ev); e_n += len(sel); n += len({c for e in sel for c in members(e['gid'])})
        print('날', len(days), '· 시험할 사건', e_n, '· 받을 종목·날', n, '· 예상 호출', n * 4); return 0
    return cmd_collect(a) if a.cmd == 'collect' else cmd_test(a)


if __name__ == '__main__':
    sys.exit(main())

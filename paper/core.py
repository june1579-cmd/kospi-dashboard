# 모의투자 연구소 — 자료 읽기 · 가상 체결 · 비용 (2026-12-05 사용자 요청)
#   모든 대시보드의 확률·신호를 그 시각에 알 수 있던 값만으로 읽어, 1분봉 위에서 당일 청산 모의 거래를 계산한다.
#   규칙(비용·통과 기준)은 paper/rules.json 에 잠겨 있다. 이 파일은 규칙을 읽기만 한다.
import csv, glob, gzip, json, os
from bisect import bisect_left
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, 'paper')
RULES = json.load(open(os.path.join(HERE, 'rules.json'), encoding='utf-8'))
C = RULES['cost']
LEVX = {'LEV': ('122630', 2.0), 'INV': ('114800', -1.0), 'INV2': ('252670', -2.0)}
NAMES = {'K200': 'KODEX 200', 'LEV': 'KODEX 레버리지', 'INV': 'KODEX 인버스', 'INV2': 'KODEX 200선물인버스2X', 'FUT': '코스피200 선물',
         'NFUT': '코스피200 야간선물', 'NXTB': 'NXT 프리마켓 대형주 30 묶음'}
SFUT = {'005930': ('A11', '삼성전자 주식선물')}    # 주식선물(2026-12-26 '10시 이후 선물'): 기초 종목 → (월물 코드 머리, 이름). 분봉은 paper-data 가지 bars/sfut


def jload(p, default=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return default


def jsave(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=False)


def tick_stock(p):
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim: return t
    return 1000


def tick_etf(p): return 1 if p < 2000 else 5


class Day:
    """한 종목의 하루 1분봉. t = HHMMSS 정수, pc = 전 거래일 마지막 값, L = 코스피200 대비 배수, cls = 비용 구분.
    cost = 잠금 규칙에 아직 없는 비용 구분을 창에 '확인 중'으로만 보일 때 쓰는 임시 비용(보통은 None — 잠금 규칙 값을 씀. 장부에 쓰는 계산에는 넣지 않는다)"""
    __slots__ = ('t', 'o', 'h', 'l', 'c', 'pc', 'L', 'cls', 'synth', 'name', 'cost')

    def __init__(s, t, o, h, l, c, pc, L, cls, synth=False, name='', cost=None):
        s.t, s.o, s.h, s.l, s.c, s.pc, s.L, s.cls, s.synth, s.name, s.cost = t, o, h, l, c, pc, L, cls, synth, name, cost

    def slip(s, px):
        if s.synth: return px * C['synth_slip_pct'] / 100
        if s.cls == 'fut': return C['fut']['tick'] * C['fut']['slip_ticks']
        if s.cls == 'etf': return tick_etf(px) * C['etf']['slip_ticks']
        if s.cls == 'sfut': return tick_stock(px) * (s.cost or C['sfut'])['slip_ticks']       # 주식선물: 호가 단위는 주식과 같은 표(받아 둔 삼성전자 주식선물 값이 100원 단위)
        return tick_stock(px) * C['stock']['slip_ticks']

    def snap(s, px):
        """조건·목표 값을 호가 단위에 맞춘다(합성 값은 그대로)"""
        if s.synth: return px
        t = C['fut']['tick'] if s.cls == 'fut' else tick_etf(px) if s.cls == 'etf' else tick_stock(px)
        return round(round(px / t) * t, 4)

    def at(s, hhmmss):
        """그 시각까지(그 시각 봉은 빼고) 끝난 마지막 봉의 종가 — 그 시각에 알 수 있던 값"""
        i = bisect_left(s.t, hhmmss)
        return None if i == 0 else float(s.c[i - 1])

    def seen(s, hhmmss):
        i = bisect_left(s.t, hhmmss)
        return (None, None) if i == 0 else (float(s.h[:i].max()), float(s.l[:i].min()))


def simulate(day, side, t_in, t_out, tp_px=None, sl_pct=None, touch_px=None, t_last=None):
    """가상 체결. side +1 매수 / −1 매도(선물만). t_in 이후 첫 봉 시가에 들어가고 t_out 이후 첫 봉 시가(없으면 마지막 종가)에 나온다.
    touch_px 가 있으면 t_in~t_last 사이 그 값에 닿은 봉에서 그 값으로 들어간다(지정가·조건 주문). 비용은 net 에서 뺀다."""
    t = day.t; n = len(t)
    i = bisect_left(t, t_in)
    if i >= n: return None
    j_out = bisect_left(t, t_out)
    if touch_px is None:
        if i >= j_out: return None
        raw_in = float(day.o[i]); k0 = i
    else:
        lim = bisect_left(t, t_last or t_out); k0 = None
        for k in range(i, min(lim, n)):
            if day.l[k] <= touch_px <= day.h[k]: k0 = k; break
        if k0 is None or k0 >= j_out: return None
        raw_in = float(touch_px)
    ein = raw_in + side * day.slip(raw_in)
    sl_px = ein * (1 - side * sl_pct / 100) if sl_pct else None
    if tp_px is not None and side * (tp_px - ein) <= 0: tp_px = None     # 들어갈 때 이미 목표가를 지나 있으면 목표가 없이 시간으로만 나온다
    why, raw_out, k_out, limit_out = 'time', None, None, False
    start = k0 if touch_px is None else k0 + 1                 # 조건 주문으로 들어간 봉의 뒤부터 본다(같은 봉 안의 순서는 알 수 없음)
    end = min(j_out, n)
    if end > start and (sl_px is not None or tp_px is not None):
        H, Lw = day.h[start:end], day.l[start:end]; ks = kt = None
        if sl_px is not None:
            m = (Lw <= sl_px) if side > 0 else (H >= sl_px)
            if m.any(): ks = int(m.argmax())
        if tp_px is not None:
            m = (H >= tp_px) if side > 0 else (Lw <= tp_px)
            if m.any(): kt = int(m.argmax())
        if ks is not None and (kt is None or ks <= kt):         # 한 봉에 둘 다 닿으면 손절 먼저
            k_out = start + ks; why = 'stop'
            o_ = float(day.o[k_out])                            # 봉이 손절 값보다 불리하게 시작했으면(갭) 그 시가에 나간 것으로 본다
            raw_out = o_ if side * (o_ - sl_px) < 0 else float(sl_px)
        elif kt is not None:
            raw_out, why, k_out, limit_out = float(tp_px), 'target', start + kt, True
    if raw_out is None:
        if j_out < n: raw_out, k_out = float(day.o[j_out]), j_out
        else: raw_out, k_out, why = float(day.c[-1]), n - 1, 'close'
    eout = raw_out if limit_out else raw_out - side * day.slip(raw_out)
    cc = day.cost or C['fut' if day.cls == 'fut' else day.cls]
    gross = side * (eout / ein - 1) * 100
    cost = cc['fee_pct'] * 2 + cc['sell_tax_pct']
    slip_cost = side * (raw_out / raw_in - 1) * 100 - gross       # 슬리피지로 깎인 몫(%)
    return dict(t_in=int(t[k0]), px_in=round(ein, 4), t_out=int(t[k_out]), px_out=round(eout, 4), why=why,
                gross=round(side * (raw_out / raw_in - 1) * 100, 4), cost=round(cost + slip_cost, 4), net=round(gross - cost, 4))


HITS_USE = {'eve': 90000, 'pre': 90000, 'post': 91100}   # R-50: 판 값을 그날 처음 쓰는 시각 — 이 시각 뒤에 만들어진 기록은 그날 결정에 쓰지 않음


class Data:
    """자료 창고. bars = reach-bars 가지 bars/, pdata = paper-data 가지(레버리지·인버스·종목 분봉), flow = intraday-flow 가지, theme = theme-data 가지"""

    def __init__(s, bars, pdata=None, flow=None, theme=None, deriv=None, lead=None):
        s.bars_dir, s.pdata, s.flow_dir, s.theme_dir, s.deriv_dir = bars, pdata, flow, theme, deriv
        s.B = {}; s.notes = []
        # 태양·그림자 묶음(lead-data 가지 bars/ — 날마다 코스피 거래대금 상위 500종목의 정규장 1분 값, 2026-12-26 패턴 탐색 S-1226). 없으면 그 값을 쓰는 에이전트만 쉰다.
        s.lead_dir = lead or os.environ.get('PAPER_LEAD') or (os.path.join('_lead', 'bars') if os.path.isdir(os.path.join('_lead', 'bars')) else None)
        s._lead = {}
        s.lead_days = sorted(f"{os.path.basename(q)[:4]}-{os.path.basename(q)[4:6]}-{os.path.basename(q)[6:8]}" for q in glob.glob(os.path.join(s.lead_dir, '*', '*.npz'))) if s.lead_dir else []
        s._load_bars()
        s.dates = sorted(s.B['etf'].keys())
        s.prev = {d: (s.dates[i - 1] if i else None) for i, d in enumerate(s.dates)}
        s.nxt = {d: (s.dates[i + 1] if i + 1 < len(s.dates) else None) for i, d in enumerate(s.dates)}
        s._load_signals()
        s._day = {}; s._flow = {}; s._theme = {}; s._flowx = {}
        from paper.opt import Opt                                # 옵션 1분봉 창고(2026-12-07) — 달마다 처음 쓸 때 읽는다
        s.O = Opt(bars, pdata, deriv, s.dates)

    # ---------------------------------------------------------------- 분봉
    def _read(s, base, kind):
        fs = sorted(glob.glob(os.path.join(base, kind, '*.csv.gz'))) if base else []
        if not fs: return {}
        df = pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in fs], ignore_index=True)
        df = df.dropna(subset=['o', 'h', 'l', 'c']); df['t'] = df['time'].astype(int)
        return {d: g for d, g in df.groupby('date')}

    def _load_bars(s):
        for k in ('etf', 'fut', 'n20', 'nxp'): s.B[k] = s._read(s.bars_dir, k)
        pb = os.path.join(s.pdata, 'bars') if s.pdata else None
        s.B['etfx'] = s._read(pb, 'etfx'); s.B['stk'] = s._read(pb, 'stk'); s.B['stkn'] = s._read(pb, 'stkn')    # stkn = KRX+NXT 통합 1분봉(08:00~20:00, 저녁 거래용)
        s.B['sfut'] = s._read(pb, 'sfut')                                                                        # 주식선물 최근월물 1분봉(2026-12-26 '10시 이후 선물')
        s.basket = {x['code']: x['w'] for x in jload(os.path.join(ROOT, 'reach', 'basket.json'), {'stocks': []})['stocks']}

    def _arr(s, g):
        g = g.sort_values('t'); return g['t'].to_numpy(), g['o'].to_numpy(float), g['h'].to_numpy(float), g['l'].to_numpy(float), g['c'].to_numpy(float)

    def _last_close(s, kind, d, code=None):
        g = s.B.get(kind, {}).get(d)
        if g is None: return None
        if code is not None: g = g[g['code'] == code]
        if not len(g): return None
        g = g.sort_values('t'); return float(g['c'].iloc[-1])

    def day(s, inst, d):
        key = (inst, d)
        if key in s._day: return s._day[key]
        r = s._mk(inst, d); s._day[key] = r; return r

    def _mk(s, inst, d):
        p = s.prev.get(d)
        if inst == 'K200':
            g = s.B['etf'].get(d); pc = s._last_close('etf', p) if p else None
            if g is None or pc is None: return None
            return Day(*s._arr(g), pc, 1.0, 'etf', name=NAMES[inst])
        if inst in LEVX:
            code, L = LEVX[inst]; g = s.B['etfx'].get(d)
            if g is not None and p:
                g = g[g['code'] == code]; pc = s._last_close('etfx', p, code)
                if len(g) > 300 and pc: return Day(*s._arr(g), pc, L, 'etf', name=NAMES[inst])
            k = s.day('K200', d)                                # 실제 분봉이 없으면 KODEX 200 분봉으로 만든 '합성' 값
            if k is None: return None
            f = lambda x: 10000 * (1 + L * (x / k.pc - 1))
            hi, lo = (f(k.h), f(k.l)) if L > 0 else (f(k.l), f(k.h))
            return Day(k.t, f(k.o), hi, lo, f(k.c), 10000.0, L, 'etf', synth=True, name=NAMES[inst] + '(합성)')
        if inst in ('FUT', 'NFUT'):
            kind = 'fut' if inst == 'FUT' else 'n20'; g = s.B[kind].get(d)
            if g is None: return None
            code = g.groupby('code')['v'].sum().idxmax(); g = g[g['code'] == code]
            if inst == 'NFUT':
                pc = s._last_close('fut', d, code)              # 야간선물의 기준 = 그날 주간 선물 마지막 값
            else:
                pc = s._last_close('fut', p, code) if p else None
                if pc is None:                                  # 월물이 바뀐 날: KODEX 200 갭으로 전날 값을 되짚는다
                    k = s.day('K200', d); gg = g.sort_values('t')
                    hit = gg[gg['t'] >= 90000]
                    pc = float(hit['o'].iloc[0]) / (float(k.o[0]) / k.pc) if (k is not None and len(hit)) else None
            if pc is None: return None
            return Day(*s._arr(g), pc, 1.0, 'fut', name=NAMES[inst])
        if inst == 'NXTB':
            g = s.B['nxp'].get(d); gp = s.B['etf'].get(p) if p else None
            if g is None: return None
            piv = g.pivot_table(index='t', columns='code', values=['o', 'h', 'l', 'c'], aggfunc='last')
            codes = [c for c in s.basket if c in piv['c'].columns and piv['c'][c].notna().sum() >= 20]
            if len(codes) < 15: return None
            w = np.array([s.basket[c] for c in codes]); w = w / w.sum()
            cl = piv['c'][codes].ffill(); op = piv['o'][codes].fillna(cl.shift(1)).fillna(cl); hi = piv['h'][codes].fillna(cl); lo = piv['l'][codes].fillna(cl)
            base = cl.bfill().iloc[0]                           # 묶음 값 = 100 × Σ w × (값 ÷ 그날 첫 값) — 전날 종가는 이 자료에 없어 pc 는 첫 값
            f = lambda x: (100 * (x / base * w).sum(axis=1)).to_numpy()
            d_ = Day(piv.index.to_numpy(), f(op.bfill()), f(hi.bfill()), f(lo.bfill()), f(cl.bfill()), 100.0, 1.0, 'stock', name=NAMES[inst])
            d_.synth = True                                     # 30종목 묶음: 종목마다 호가가 달라 슬리피지는 합성 가정(0.02%)을 쓴다
            return d_
        if inst.startswith('STKN:'):
            code = inst[5:]; g = s.B['stkn'].get(d)
            if g is None: return None
            g = g[g['code'] == code]
            if len(g) < 60 or not (g['t'] >= 160000).any(): return None       # 저녁 봉이 없으면(NXT 에서 거래되지 않는 종목) 쉼
            return Day(*s._arr(g), float(g.sort_values('t')['o'].iloc[0]), 1.0, 'stock', name=s.stock_name(code) + '(통합)')
        if inst.startswith('STK:'):
            code = inst[4:]; g = s.B['stk'].get(d)
            if g is None: return None
            g = g[g['code'] == code]
            if len(g) < 60: return None
            pc = s._last_close('stk', p, code) if p else None
            return Day(*s._arr(g), pc or float(g.sort_values('t')['o'].iloc[0]), 1.0, 'stock', name=s.stock_name(code))
        if inst.startswith('SFUT:'):                            # 주식선물: 잠금 규칙에 cost.sfut 이 있을 때만 거래한다(규칙은 사용자만 넣는다 — 없으면 쉼)
            return s.sfut_day(inst[5:], d) if 'sfut' in C else None
        if inst.startswith('LSTK:'):                            # 태양·그림자 묶음의 종목(2026-12-26 패턴 탐색): 분 시가·종가만 있어 고가·저가는 둘 중 큰·작은 값 — 손절·목표가·조건 주문에는 쓰지 않는다
            code = inst[5:]; L = s.lead(d)
            if L is None or code not in L['row']: return None
            i = L['row'][code]
            if L['nbar'][i] < 60: return None
            o = L['op'][i].astype(float); c = L['px'][i].astype(float)
            P = s.lead(p) if p else None
            pc = float(P['px'][P['row'][code]][-1]) if (P is not None and code in P['row']) else float(o[0])
            return Day(L['t'], o, np.maximum(o, c), np.minimum(o, c), c, pc, 1.0, 'stock', name=s.stock_name(code))
        return None

    def lead(s, d):
        """태양·그림자 묶음 하루치: t(HHMMSS) · codes · row(코드→행) · px(분 종가) · op(분 시가) · dval(그날 거래대금) · nbar(실제 봉 수). 없으면 None.
        09:00~15:19 380칸 + 15:30 종가 1칸. 그날 장이 끝난 뒤에 만들어지는 값이라, 쓰는 쪽에서 '그 시각 전에 끝난 칸'만 읽는다."""
        if d in s._lead: return s._lead[d]
        r = None
        if s.lead_dir:
            q = os.path.join(s.lead_dir, d[:7], d.replace('-', '') + '.npz')
            if os.path.exists(q):
                try:
                    z = np.load(q); codes = [str(c) for c in z['codes']]
                    r = dict(t=z['t'].astype(int) * 100, codes=codes, row={c: i for i, c in enumerate(codes)}, px=z['px'], op=z['op'], dval=z['dval'].astype(float), nbar=z['nbar'].astype(int))
                except Exception: r = None
        s._lead[d] = r; return r

    def sfut_day(s, und, d, cost=None):
        """주식선물 하루 1분봉(그날 가장 많이 거래된 월물). cost 를 주면 그 임시 비용으로 계산한다 — 창의 '확인 중' 기록 전용(paper/after10.py), 장부·등급 계산은 _mk 를 거쳐 잠금 규칙으로만."""
        g = s.B.get('sfut', {}).get(d); meta = SFUT.get(und)
        if g is None or not meta: return None
        g = g[g['code'].str.startswith(meta[0])]
        if len(g) < 60: return None
        code = g.groupby('code')['v'].sum().idxmax(); g = g[g['code'] == code]
        p = s.prev.get(d); pc = s._last_close('sfut', p, code) if p else None
        return Day(*s._arr(g), pc or float(g.sort_values('t')['o'].iloc[0]), 1.0, 'sfut', name=meta[1], cost=cost)

    def stock_name(s, code):
        return (s.tmap.get('stocks', {}).get(code) or [code])[0]

    # ---------------------------------------------------------------- 대시보드 신호(그 시각에 알 수 있던 값만)
    def _load_signals(s):
        D = os.path.join(ROOT, 'docs'); st = os.path.join(HERE, 'state')
        # 장중 도달 확률: 날짜별 적중표의 판별 예측(16:20판 eve · 06:50판 pre · 09:10판 post). 30일만 남는 파일이라 state 에 쌓아 둔다.
        s.hits = jload(os.path.join(st, 'hist_hits.json'), {})
        for r in (jload(os.path.join(D, 'reach', 'data', 'hits.json'), {}) or {}).get('rows', []):
            s.hits[r['date']] = {b: {k: v for k, v in x.items() if k in ('src', 'p_up1', 'p_dn1', 'hi_q10', 'hi_q50', 'hi_q90', 'lo_q10', 'lo_q50', 'lo_q90')} for b, x in r.get('boards', {}).items()}
        # R-50(2026-12-20): 실제 기록 값이 그 판을 쓰는 시각(16:20판·06:50판 09:00 · 09:10판 09:11) 뒤에 만들어졌으면 'late' 표시 — 그날 결정에는 쓰지 않는다
        #   (2026-12-18 09:10판은 09:20 에 만들어짐). 지난 날 폭 평균 같은 다음 날 쓰임은 그대로. 판 파일이 없으면 지금 표시를 그대로 둔다.
        for d_, bs in s.hits.items():
            for b, x in bs.items():
                if not isinstance(x, dict) or x.get('src') != '기록' or b not in HITS_USE: continue
                lg = jload(os.path.join(D, 'reach', 'data', 'log', f'{d_}_{b}.json'), None)
                bt = str((lg or {}).get('built') or '')
                if len(bt) < 16: continue
                hm = int(bt[11:13]) * 10000 + int(bt[14:16]) * 100
                if bt[:10] > d_ or (bt[:10] == d_ and hm >= HITS_USE[b]): x['late'] = bt[:16]
                else: x.pop('late', None)
        # 통합 결론: 코스피200 1거래일 방향 확률. back 은 과거 재현, log 는 실제 기록(장 열기 전 마지막 값)
        s.verdict = jload(os.path.join(st, 'hist_verdict.json'), {})
        v = jload(os.path.join(D, 'verdict', 'data', 'verdict.json'), {}) or {}
        bl = jload(os.path.join(D, 'verdict', 'data', 'back_long.json'), {}) or {}      # 과거 재현 260거래일치(2026-12-05~, verdict/build.py 가 따로 내보냄)
        for r in list((bl.get('rows') or {}).get('k200') or []) + list(((v.get('back') or {}).get('k200') or {}).get('rows', [])):
            if (s.verdict.get(r['target_date']) or {}).get('src') != '기록': s.verdict[r['target_date']] = dict(p=r['p'], src='재현')
        for r in (v.get('log') or {}).get('rows', []):
            if r.get('target') == 'k200' and r.get('h') == 1 and r.get('made', '') < r['target_date'] + ' 09:00':
                cur = s.verdict.get(r['target_date'])
                if cur is None or cur.get('src') != '기록' or r['made'] >= cur.get('made', ''):
                    s.verdict[r['target_date']] = dict(p=r['p_up'], src='기록', made=r['made'])
        # 코스피 대시보드: 정밀 검증 확률·국면(금투협 자료가 하루 늦어 2거래일 전 값만 씀), 매수·매도 최적화 신호(전 거래일 저녁 값)
        try:
            q = pd.read_csv(os.path.join(D, 'data', 'q_daily.csv')); s.q = {r['date']: r for r in q.to_dict('records')}; s.qdates = sorted(s.q)
        except Exception: s.q, s.qdates = {}, []
        # 코스피 대시보드 큰 흐름(2026-12-10 사용자 요청 "신뢰할 수 있는 대시보드의 코스피 추세로 거래·에이전트 고르기"): 그날 종가 기준 상태 +1 상승 · -1 하락 · 0 없음.
        #   쓰는 값은 반드시 전 거래일 것(trend_prev) — 그날 아침에 아는 값. 3개 다수결·67일선은 고정 규칙, 조합은 2015~ 자료로 고른 규칙(값은 그날까지 자료만).
        #   국면(가격) = 정밀 검증 국면의 가격 부분(코스피 > 20일선 이고 20일 수익 > 3% 상승 · < 20일선 이고 < -3% 하락). 신용 자료가 섞인 '고변동 청산'은 하루 늦게 나와 뺐다.
        s.trend = {}
        try:
            tc = pd.read_csv(os.path.join(D, 'data', 'combo.csv'), dtype={'date': str})
            kc = pd.Series({d: float(r['kospi']) for d, r in s.q.items() if r.get('kospi') == r.get('kospi')}).sort_index()
            m20 = kc.rolling(20).mean(); r20 = kc / kc.shift(20) - 1
            rpx = {d: (1 if (kc[d] > m20[d] and r20[d] > 0.03) else -1 if (kc[d] < m20[d] and r20[d] < -0.03) else 0) for d in kc.index}
            for r in tc.to_dict('records'):
                s.trend[r['date']] = {k: (int(r[k]) if r.get(k) == r.get(k) else 0) for k in ('vote3', 'ema67', 'combo', 'fast')}
                s.trend[r['date']]['regime_px'] = rpx.get(r['date'], 0)
        except Exception as e:
            s.trend = {}; s.notes.append(f'큰 흐름 자료(docs/data/combo.csv)를 읽지 못함 {repr(e)[:80]}')
        s.trend_days = sorted(s.trend)
        s.sig = {}
        for f, side in (('buy3.csv', 1), ('sell3.csv', -1)):
            try:
                for r in csv.DictReader(open(os.path.join(D, 'data', f), encoding='utf-8')): s.sig.setdefault(r['date'], set()).add(side)
            except Exception: pass
        # 선물옵션·야간선물·간밤 미국: 장중 도달 확률이 쓰는 일별 표(야간선물 %, 간밤 S&P500 %, VIX 변화)
        try:
            ft = pd.read_csv(os.path.join(ROOT, 'reach', 'out', 'intra_table.csv')); s.feat = {r['date']: r for r in ft[['date', 'night', 'us_on', 'vix_on', 'park', 'pm10']].to_dict('records')}
        except Exception: s.feat = {}
        # 연구소 통과 신호(분기물 콜벽 — 하루 쉬고 매수, 3거래일 보유) · VIX − 실현 변동성 신호(다음 날 시가 매수, 20거래일 보유): (매수일, 매도일) 목록
        s.hold = {}
        for key, f in (('lab', 'lab_sig.csv'), ('vrp', 'vrp_sig.csv')):
            try: s.hold[key] = sorted((r['buy'], r.get('sell') or '') for r in csv.DictReader(open(os.path.join(D, 'data', f), encoding='utf-8')) if r.get('buy'))
            except Exception: s.hold[key] = []
        s.tmap = jload(os.path.join(ROOT, 'theme', 'data', 'themes.json'), {}) or {}
        # 종목 패턴(2026-12-09 사용자 요청 "모의투자로 신호 전달"): 전날 저녁 1거래일 상승 확률 상위 종목. 키 = 사고파는 날(기준일의 다음 거래일).
        #   기록 = 그날 저녁 장부에 얼린 값(그날 08:00 전에 나온 것만) · 재현 = 걷기 전진으로 다시 낸 과거 값(verdict 의 재현과 같은 뜻)
        s.stockpat = {}
        try:
            from datetime import date, timedelta
            hol = set((jload(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), {}) or {}).get('holidays', []))
            def _nd(b):
                x = date.fromisoformat(b) + timedelta(days=1)
                while x.weekday() >= 5 or x.isoformat() in hol: x += timedelta(days=1)
                return x.isoformat()
            for b8, v in ((jload(os.path.join(D, 'stockpat', 'data', 'signals.json'), {}) or {}).get('days') or {}).items():
                b = f'{b8[:4]}-{b8[4:6]}-{b8[6:8]}'; nd = s.nxt.get(b) or _nd(b)
                if v.get('src') == '기록' and str(v.get('made') or '') >= nd + ' 08:00': continue
                s.stockpat[nd] = dict(src=v.get('src'), picks=[(str(c), float(pv)) for c, pv in (v.get('picks') or [])])
        except Exception: s.stockpat = {}
        s.snap = jload(os.path.join(st, 'snap.json'), {})         # 전날 저녁에 찍어 둔 값(통합 명단 상위·AI 경고판 단계) — 날짜는 '쓸 날'
        # ── 2026-12-07 추가(밀린 가설 등록). 모두 '전 거래일 저녁까지 나온 값'만 쓴다(읽는 쪽에서 날짜 < 그날 로 자른다).
        try:
            fp = pd.read_csv(os.path.join(D, 'data', 'fpanic.csv'), usecols=['date', 'on']); s.fpanic = sorted(fp[fp['on'] > 0]['date'].tolist())      # 외국인 투매 신호가 켜진 날
        except Exception: s.fpanic = []
        try:
            re_ = pd.read_csv(os.path.join(D, 'data', 'reentry.csv'), usecols=['date', 'state']); s.reentry = sorted((str(a), str(b)) for a, b in zip(re_['date'], re_['state']))   # 재진입 조합: (바뀐 날, 보유·현금)
        except Exception: s.reentry = []
        try:
            am = pd.read_csv(os.path.join(D, 'data', 'am_daily.csv'), usecols=['date', 'am_cw_top50']).dropna(); s.am = {str(a): float(b) * 100 for a, b in zip(am['date'], am['am_cw_top50'])}   # 애프터마켓 대형 50 등락(%)
        except Exception: s.am = {}
        s.labx = []                                                # 연구소의 통과 조합(상승 쪽)들의 (매수일, 매도일, 조합)
        try:
            cb = jload(os.path.join(D, 'lab', 'data', 'combos.json'), []) or []; tr = jload(os.path.join(D, 'lab', 'data', 'trades.json'), {}) or {}
            for c in cb:
                if c.get('grade') == '통과' and c.get('dir', 1) == 1:
                    s.labx += [(t[1], t[3] or '', c['key']) for t in tr.get(c['key'], []) if t and len(t) > 3 and t[1]]
            s.labx.sort()
        except Exception: s.labx = []
        # 장중 판(10:00·13:00·14:50)의 '지금보다 높게 끝날 확률' — 판 파일은 그날 것만 남아서 state 에 쌓아 둔다(그 시각에 나온 값 그대로)
        s.mid = jload(os.path.join(st, 'hist_mid.json'), {}) or {}
        for b in ('b1000', 'b1300', 'b1450'):
            x = jload(os.path.join(D, 'reach', 'data', b + '.json'), {}) or {}
            ex = next((e for e in (x.get('extra') or []) if isinstance(e, dict) and e.get('p') is not None and '종가' in str(e.get('name', ''))), None)
            fd = x.get('for_date'); asof = str(x.get('asof') or '')
            if ex and fd and asof[:10] == fd and not x.get('status'):
                s.mid.setdefault(fd, {})[b] = dict(p=float(ex['p']), q10=ex.get('q10'), q50=ex.get('q50'), q90=ex.get('q90'), asof=asof)

    def q_asof(s, d, lag=2):
        i = bisect_left(s.qdates, d) - lag
        return s.q[s.qdates[i]] if i >= 0 else None

    def trend_prev(s, d, sig):
        """큰 흐름: d 의 전 거래일(그날 아침에 아는 마지막 날) 종가 기준 상태(+1·-1·0). 자료가 없으면 0"""
        i = bisect_left(s.trend_days, d) - 1
        return s.trend[s.trend_days[i]].get(sig, 0) if i >= 0 else 0

    def sig_prev(s, d):
        i = bisect_left(s.qdates, d) - 1
        return s.sig.get(s.qdates[i], set()) if i >= 0 else set()

    def holding(s, key, d, max_days):
        """그날이 그 신호의 보유 기간 안인가 → (매수일, 며칠째) 또는 None. 매도일이 아직 안 적힌 신호는 매수일부터 max_days 거래일까지로 본다."""
        for buy, sell in reversed(s.hold.get(key, [])):
            if buy > d: continue
            i0 = bisect_left(s.dates, buy); i1 = bisect_left(s.dates, d)
            if (sell and d <= sell) or (not sell and i1 - i0 < max_days): return buy, i1 - i0 + 1
            if buy < d: break
        return None

    def state_asof(s, d):
        """재진입 조합: 그날 장이 열리기 전(전 거래일까지)의 상태 — '보유' / '현금' / None"""
        i = bisect_left(s.reentry, (d, '')) - 1
        return s.reentry[i][1] if i >= 0 else None

    def fpanic_recent(s, d, n):
        """외국인 투매 신호: 전 거래일까지 최근 n 거래일 안에 켜진 날(없으면 None)"""
        i = bisect_left(s.dates, d)
        lo = s.dates[max(0, i - n)] if i > 0 else None
        if lo is None: return None
        j = bisect_left(s.fpanic, d) - 1
        return s.fpanic[j] if j >= 0 and s.fpanic[j] >= lo else None

    def labx_open(s, d):
        """연구소 통과 조합 가운데 그날 보유 기간(매수일 ≤ 그날 ≤ 매도일)에 있는 조합 수. 매도일이 아직 없는 것은 매수일부터 5거래일까지"""
        ks = set(); i1 = bisect_left(s.dates, d)
        for buy, sell, key in s.labx:
            if buy > d: break
            if (sell and d <= sell) or (not sell and i1 - bisect_left(s.dates, buy) < 5): ks.add(key)
        return len(ks)

    def flowx(s, d, suffix, col):
        """돈의 흐름 실시간 기록의 다른 칸: suffix '' = 선물 투자자별(계약) · '_x' = 현물 투자자별(백만원) · '_prog' = 프로그램 매매(백만원) → (하루 중 초, 값)"""
        key = (d, suffix, col)
        if key in s._flowx: return s._flowx[key]
        r = None
        if s.flow_dir:
            p = os.path.join(s.flow_dir, 'flow', d[:7], d + suffix + '.csv')
            if os.path.exists(p):
                try:
                    f = pd.read_csv(p, usecols=['ts', col]).dropna()
                    hh = f['ts'].str.split(':', expand=True).astype(int); f['s'] = hh[0] * 3600 + hh[1] * 60 + hh[2]
                    f = f.sort_values('s'); r = (f['s'].to_numpy(), f[col].to_numpy(float))
                except Exception: r = None
        s._flowx[key] = r; return r

    def flow(s, d):
        """돈의 흐름(실시간 수급): 코스피200 선물 외국인 누적 순매수(계약) — (하루 중 초, 값) 배열"""
        if d in s._flow: return s._flow[d]
        r = None
        if s.flow_dir:
            p = os.path.join(s.flow_dir, 'flow', d[:7], d + '.csv')
            if os.path.exists(p):
                try:
                    f = pd.read_csv(p, usecols=['ts', 'f_frgn_ntby_qty']).dropna()
                    hh = f['ts'].str.split(':', expand=True).astype(int); f['s'] = hh[0] * 3600 + hh[1] * 60 + hh[2]
                    f = f.sort_values('s'); r = (f['s'].to_numpy(), f['f_frgn_ntby_qty'].to_numpy(float))      # (초, 누적 순매수 계약)
                except Exception: r = None
        s._flow[d] = r; return r

    def theme(s, d):
        """테마 강세: 5분 눈금 묶음 점수·판정(t 'HH:MM', gid, score, state)"""
        if d in s._theme: return s._theme[d]
        r = None
        if s.theme_dir:
            p = os.path.join(s.theme_dir, 'grp5', d + '.csv.gz')
            if os.path.exists(p):
                try: r = pd.read_csv(p, usecols=['t', 'gid', 'n', 'ret', 'value', 'score', 'state'])
                except Exception: r = None
        s._theme[d] = r; return r

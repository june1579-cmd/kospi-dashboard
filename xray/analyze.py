#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""키움 [1401] X-Ray 현재가 신호 검증(2026-12-11 사용자 요청 '화면 읽는 법·활용법 정리 + 신호 검증', 자료 '한국투자 실시간 호가·체결').

키움 X-Ray 는 호가 10단계가 바뀔 때마다 그 차이를 주문 한 건씩으로 쪼개 세력분포(큰 주문의 위치·순서)·입출분석(진입·취소·체결)·세력합을 보여 주고,
세력강도·입출강도·체결강도 막대로 줄여 보여 준다(키움 분석엔진의 추정치). 여기서는 같은 생각을 한국투자 실시간 호가·체결 기록으로 다시 계산한다.
  · 기록: xray-data 가지 rec/날짜/*.csv.gz (watch/rt.py — 관심 100칸 모의 키 웹소켓 남는 칸, 검증 종목 xray/codes.json)
  · 사건 나누기: 같은 종목의 앞·뒤 호가 사이에 누적 거래량이 늘어난 구간의 체결(체결 줄을 누적 거래량으로 맞춤 — 도착 순서와 무관)을 빼고
      남는 잔량 변화 = 진입(+) 또는 취소(−). 처음 보는 잔량·화면 밖에서 바뀐 잔량은 '미분석'(키움도 회색으로 따로 둠).
  · 덩어리: 가격마다 들어온 순서대로 쌓고, 체결은 앞에서부터(가격·시간 우선), 취소는 같은 크기 덩어리를 뒤에서 찾아 뺌(없으면 뒤에서부터).
  · 세력 = 덩어리 금액 ≥ 세력값(잠금 규칙 xray/rules.json — 5천만 원, 견줘 보기로 2천만·1억).
  · 1분마다(09:05~15:19) 신호를 적고, 1·5·15·30분 뒤 중간값(매도1·매수1 평균)과 당일 공식 종가 방향으로 채점. 신호는 0~1(0.5 위 = 오름 쪽).
  · 비교용: 누구나 보는 단순 잔량 비율(imb)과 최근 5분 등락(mom).
결과: xray/results/score.json(main) · 분 단위 신호 xray-data 가지 sig/날짜.csv.gz · 날마다 기록 상태 xray/results/days.json. 한국투자 호출 없음.

  python xray/analyze.py --xd <xray-data 사본>            새 날만 신호 만들고 전체 채점
  python xray/analyze.py --xd <사본> --days 2026-12-11    그날 신호 다시 만듦
  python xray/analyze.py --selftest                        가짜 호가로 사건 나누기 시험
"""
import argparse, glob, gzip, io, json, math, os, sys
from collections import defaultdict, deque

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES = json.load(open(os.path.join(ROOT, 'xray', 'rules.json'), encoding='utf-8'))
CODES = json.load(open(os.path.join(ROOT, 'xray', 'codes.json'), encoding='utf-8'))
NAME = {s['code']: s['name'] for s in CODES['stocks']}
V_BIG = float(RULES['big_value_krw']); V_ALT = [float(v) for v in RULES['big_value_alt']]
W = int(RULES['window_min']) * 60
T_FROM = sum(int(x) * m for x, m in zip(RULES['sample_from'].split(':'), (3600, 60)))
T_TO = sum(int(x) * m for x, m in zip(RULES['sample_to'].split(':'), (3600, 60)))
T_END = sum(int(x) * m for x, m in zip(RULES['session_end'].split(':'), (3600, 60)))
HZ = [int(h) for h in RULES['horizons_min']]
SIGS = ['force', 'force2', 'force5', 'flow', 'flow5', 'trade', 'trade_cum', 'imb', 'mom', 'force_lo', 'force_hi', 'flow_lo', 'flow_hi']
COLS = ['date', 'code', 'min', 'mid', *SIGS, 'n_big_b', 'n_big_a', 'u_share']


def log(*a): print(*a, flush=True)


def hms(s):
    s = str(s).strip().zfill(6)
    try: return int(s[:2]) * 3600 + int(s[2:4]) * 60 + int(s[4:6])
    except ValueError: return None


def fnum(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError): return None


# ───────────────────────── 기록 읽기 ─────────────────────────
def read_lines(paths):
    """파트(작업)마다 첫 줄의 받은 ms 순으로 이어 읽음. 잘린 gzip(작업이 끊김)은 읽은 데까지"""
    first = []
    for p in paths:
        try:
            with gzip.open(p, 'rt', encoding='utf-8', errors='replace') as f:
                line = f.readline(); parts = line.split(',', 3)
                first.append((int(parts[1]) if len(parts) > 2 and parts[1].isdigit() else 0, p))
        except Exception as e: log('  읽기 실패', os.path.basename(p), type(e).__name__)
    for _, p in sorted(first):
        try:
            with gzip.open(p, 'rt', encoding='utf-8', errors='replace') as f:
                for line in f: yield line.rstrip('\n')
        except (EOFError, OSError) as e: log('  파트 끝이 잘림(읽은 데까지 씀)', os.path.basename(p), type(e).__name__)


def parse_lv(s):
    out = {}
    for tok in (s.split(';') if s else []):
        try:
            k, p, q = tok.split(':'); out[(k[0], int(k[1:]))] = (float(p), float(q))
        except ValueError: continue
    return out


# ───────────────────────── 덩어리(주문) 장부 ─────────────────────────
class Stock:
    """한 종목의 호가 덩어리 장부. 덩어리 = [남은 수량, 'n'(나눠 본 주문)|'u'(미분석), 처음 수량]"""

    def __init__(self, code):
        self.code = code; self.lv = None; self.acml = None; self.t = None; self.ms = None; self.hcls = None
        self.tot_a = self.tot_b = None
        self.ch = {'a': defaultdict(list), 'b': defaultdict(list)}
        self.ev = deque()                     # (t, 매수 쪽 힘, 매도 쪽 힘, 문턱별) 큰 주문 사건 — 입출강도용
        self.tr = deque()                     # (t, 매수 체결량, 매도 체결량) — 체결강도용
        self.cum_b = self.cum_s = 0.0
        self.mids = {}                        # 분 → 중간값(등락·채점용)
        self.q = {'snap': 0, 'resync': 0, 'trade_vol': 0.0, 'acml_vol': 0.0, 'first': None, 'last': None}

    # 덩어리 조작
    def _add(self, s, p, x, kind='n'):
        self.ch[s][p].append([x, kind, x])

    def _consume(self, s, p, f):
        """체결 f 를 앞에서부터 — 소멸한 덩어리 크기 목록(n 만)"""
        L = self.ch[s].get(p) or []; out = []
        while f > 1e-9 and L:
            c = L[0]; take = min(c[0], f); c[0] -= take; f -= take
            if c[1] == 'n': out.append((take, c[2]))
            if c[0] <= 1e-9: L.pop(0)
        return out

    def _cancel(self, s, p, c):
        """취소 c — 같은 크기의 나눠 본 덩어리를 뒤에서 찾고, 없으면 뒤에서부터 덜어 냄. 반환: 취소된 n 덩어리 (수량, 처음 수량) 목록"""
        L = self.ch[s].get(p) or []; out = []
        for j in range(len(L) - 1, -1, -1):
            if L[j][1] == 'n' and abs(L[j][0] - c) < 1e-9:
                out.append((L[j][0], L[j][2])); L.pop(j); return out
        while c > 1e-9 and L:
            x = L[-1]; take = min(x[0], c); x[0] -= take; c -= take
            if x[1] == 'n': out.append((take, x[2]))
            if x[0] <= 1e-9: L.pop()
        return out

    def _reconcile(self, s, p, q):
        """보이는 잔량과 덩어리 합을 맞춤 — 모자라면 미분석 덩어리를 뒤에, 넘치면 뒤에서 덜어 냄"""
        L = self.ch[s][p]; tot = sum(c[0] for c in L)
        if q > tot + 1e-9: L.append([q - tot, 'u', q - tot])
        elif q < tot - 1e-9:
            d = tot - q
            while d > 1e-9 and L:
                x = L[-1]; take = min(x[0], d); x[0] -= take; d -= take
                if x[0] <= 1e-9: L.pop()
        if not L: self.ch[s].pop(p, None)

    def resync(self, lv):
        """끊김·동시호가·VI 뒤: 보이는 잔량을 그대로 받아들임(모르는 부분은 미분석)"""
        self.q['resync'] += 1
        for s in ('a', 'b'):
            m = side(lv, s)
            for p in list(self.ch[s].keys()):
                if p in m: continue
                if s == 'a' and m and min(m) <= p <= max(m): self.ch[s].pop(p, None)     # 보이는 범위 안인데 없음 → 사라짐
                if s == 'b' and m and min(m) <= p <= max(m): self.ch[s].pop(p, None)
            for p, q in m.items(): self._reconcile(s, p, q)

    def step(self, lv, fb, fs, t):
        """앞 호가(self.lv) → 새 호가(lv), 그 사이 체결(fb 매수 쪽이 매도호가를 먹음, fs 그 반대). 큰 주문 사건을 self.ev 에"""
        big = [0.0] * 8          # 기본 문턱 매수힘·매도힘, 낮은 문턱 매수·매도, 높은 문턱 매수·매도, 기본 문턱 5호가 안 매수·매도(키움 도움말: 5호가까지 분석)
        thr = (V_BIG, V_ALT[0], V_ALT[1])

        def put(buy, qty, orig, p, in5):
            v = orig * p
            for i, th in enumerate(thr):
                if v >= th: big[2 * i + (0 if buy else 1)] += qty
            if in5 and v >= V_BIG: big[6 + (0 if buy else 1)] += qty

        for s, fills in (('a', fb), ('b', fs)):
            m0, m1 = side(self.lv, s), side(lv, s)
            if not m0 or not m1:
                for p, q in m1.items(): self._reconcile(s, p, q)
                continue
            if s == 'a':
                lo, hi = min(min(m0), min(m1)), min(max(m0), max(m1))
                k5 = max(sorted(m0)[:5][-1], sorted(m1)[:5][-1]); in5 = lambda p: p <= k5            # 앞·뒤 호가 중 한쪽에서라도 5호가 안
            else:
                lo, hi = max(min(m0), min(m1)), max(max(m0), max(m1))
                k5 = min(sorted(m0, reverse=True)[:5][-1], sorted(m1, reverse=True)[:5][-1]); in5 = lambda p: p >= k5
            for p in set(m0) | set(m1) | set(fills):
                if not (lo <= p <= hi): continue
                d = m1.get(p, 0.0) - m0.get(p, 0.0); f = fills.get(p, 0.0)
                if f > 0:
                    for take, orig in self._consume(s, p, f): put(s == 'a', take, orig, p, in5(p))        # 매도 덩어리가 체결되면 매수 쪽 힘
                x = d + f
                if x > 1e-9:
                    self._add(s, p, x); put(s == 'b', x, x, p, in5(p))                                    # 매수호가 진입 = 매수 쪽 힘
                elif x < -1e-9:
                    for take, orig in self._cancel(s, p, -x): put(s == 'a', take, orig, p, in5(p))       # 매도호가 취소 = 매수 쪽 힘
            for p in list(self.ch[s].keys()):                                                       # 범위 안에서 사라진 가격
                if lo <= p <= hi and p not in m1: self.ch[s].pop(p, None)
            for p, q in m1.items(): self._reconcile(s, p, q)                                       # 새로 보이게 된 가격·어긋남은 미분석으로
        if any(big): self.ev.append((t, *big))

    def force(self, lv, th, top=None):
        """보이는 호가 안 큰 덩어리(n) 매수 쪽 잔량 비율"""
        tot = {'a': 0.0, 'b': 0.0}
        for s in ('a', 'b'):
            m = side(lv, s); ps = sorted(m) if s == 'a' else sorted(m, reverse=True)
            if top: ps = ps[:top]
            for p in ps:
                tot[s] += sum(c[0] for c in self.ch[s].get(p, []) if c[1] == 'n' and c[2] * p >= th)
        d = tot['a'] + tot['b']
        return (tot['b'] / d if d > 0 else None), tot

    def u_share(self, lv):
        a = u = 0.0
        for s in ('a', 'b'):
            for p in side(lv, s):
                for c in self.ch[s].get(p, []):
                    a += c[0]; u += c[0] if c[1] == 'u' else 0.0
        return u / a if a > 0 else None


def side(lv, s):
    return {p: q for (k, i), (p, q) in (lv or {}).items() if k == s and p > 0}


# ───────────────────────── 하루 처리 ─────────────────────────
def day_signals(xd, day, close_map):
    paths = sorted(glob.glob(os.path.join(xd, 'rec', day, '*.csv.gz')))
    if not paths: return None, None
    # 1차: 체결을 종목별·누적 거래량 순으로(호가 줄보다 늦게 와도 맞출 수 있게)
    trades = defaultdict(list); n_lines = 0; bad = 0
    for line in read_lines(paths):
        n_lines += 1
        if not line.startswith('T,'): continue
        f = line.split(',')
        if len(f) < 11: bad += 1; continue
        t, px, v, ac = hms(f[3]), fnum(f[4]), fnum(f[5]), fnum(f[6])
        if None in (t, px, v, ac): bad += 1; continue
        trades[f[2]].append((ac, t, px, v, f[7].strip()))
    for c in trades: trades[c].sort()
    ptr = defaultdict(int)
    st = {}; rows = []
    for line in read_lines(paths):
        if not (line.startswith('F,') or line.startswith('A,')): continue
        f = line.split(',', 8)
        if len(f) < 8: bad += 1; continue
        c = f[2]; S_ = st.get(c) or st.setdefault(c, Stock(c))
        ms, t, hcls, ac = int(f[1]) if f[1].isdigit() else None, hms(f[3]), f[4].strip(), fnum(f[5])
        if t is None or ac is None or ms is None: bad += 1; continue
        if f[0] == 'F': lv = parse_lv(f[8] if len(f) > 8 else '')
        else:
            if S_.lv is None: continue
            lv = dict(S_.lv); lv.update(parse_lv(f[8] if len(f) > 8 else ''))
        # 분이 바뀌면 앞 분 끝 상태로 신호를 적음
        if S_.lv is not None and S_.t is not None and t // 60 > S_.t // 60:
            for mm in range(S_.t // 60 + 1, t // 60 + 1):
                if T_FROM <= mm * 60 <= T_TO: rows.append(sample(day, S_, mm))
                S_.mids.setdefault(mm, mid(S_.lv))
        # 체결 구간
        fb, fs = defaultdict(float), defaultdict(float)
        L = trades.get(c, []); i = ptr[c]
        while i < len(L) and L[i][0] <= ac:
            a_, tt, px, v, cls = L[i]
            if S_.acml is not None and a_ > S_.acml:
                if cls == '1': fb[px] += v; S_.cum_b += v; S_.tr.append((tt, v, 0.0))
                elif cls == '5': fs[px] += v; S_.cum_s += v; S_.tr.append((tt, 0.0, v))
                S_.q['trade_vol'] += v
            i += 1
        ptr[c] = i
        gap = (ms - S_.ms) if S_.ms is not None else None
        if S_.lv is None or hcls != '0' or S_.hcls != '0' or gap is None or gap > 5000 or gap < 0 or (S_.acml is not None and ac < S_.acml):
            if hcls == '0': S_.resync(lv)
        else:
            S_.q['acml_vol'] += max(0.0, ac - S_.acml)
            S_.step(lv, fb, fs, t)
        S_.lv, S_.acml, S_.t, S_.ms, S_.hcls = lv, ac, t, ms, hcls
        S_.tot_a, S_.tot_b = fnum(f[6]), fnum(f[7])
        S_.q['snap'] += 1; S_.q['first'] = S_.q['first'] or f[3]; S_.q['last'] = f[3]
        while S_.ev and S_.ev[0][0] < t - W: S_.ev.popleft()
        while S_.tr and S_.tr[0][0] < t - W: S_.tr.popleft()
    # 마지막 분
    for c, S_ in st.items():
        if S_.lv is not None and S_.t is not None:
            mm = S_.t // 60 + 1
            if T_FROM <= mm * 60 <= T_TO: rows.append(sample(day, S_, mm))
    # 채점용 앞날 중간값·종가
    qual = {}
    for c, S_ in st.items():
        q = S_.q
        qual[c] = {'name': NAME.get(c, c), 'snap': q['snap'], 'resync': q['resync'], 'trades': len(trades.get(c, [])),
                   'match': round(q['trade_vol'] / q['acml_vol'], 3) if q['acml_vol'] > 0 else None,
                   'first': q['first'], 'last': q['last'], 'close': close_map.get((day, c))}
    return rows, {'lines': n_lines, 'bad': bad, 'codes': qual}


def mid(lv):
    a, b = side(lv, 'a'), side(lv, 'b')
    return (min(a) + max(b)) / 2.0 if a and b else None


def sample(day, S_, mm):
    lv = S_.lv; md = mid(lv); t0 = mm * 60
    f1, tot = S_.force(lv, V_BIG); f2, _ = S_.force(lv, V_BIG, top=2); f5, _ = S_.force(lv, V_BIG, top=5); flo, _ = S_.force(lv, V_ALT[0]); fhi, _ = S_.force(lv, V_ALT[1])
    sm = [0.0] * 8
    for e in S_.ev:
        if e[0] > t0 - W:
            for i in range(8): sm[i] += e[1 + i]
    fl = lambda b, s: (b / (b + s)) if (b + s) > 0 else None
    tb = sum(x[1] for x in S_.tr if x[0] > t0 - W); ts = sum(x[2] for x in S_.tr if x[0] > t0 - W)
    m5 = S_.mids.get(mm - 5)
    mom = None if (md is None or m5 is None) else (0.6 if md > m5 else 0.4 if md < m5 else 0.5)
    imb = (S_.tot_b / (S_.tot_a + S_.tot_b)) if (S_.tot_a and S_.tot_b is not None and S_.tot_a + S_.tot_b > 0) else None
    r = {'date': day, 'code': S_.code, 'min': f'{mm // 60:02d}:{mm % 60:02d}', 'mid': md,
         'force': f1, 'force2': f2, 'force5': f5, 'flow': fl(sm[0], sm[1]), 'flow5': fl(sm[6], sm[7]), 'trade': fl(tb, ts), 'trade_cum': fl(S_.cum_b, S_.cum_s),
         'imb': imb, 'mom': mom, 'force_lo': flo, 'force_hi': fhi, 'flow_lo': fl(sm[2], sm[3]), 'flow_hi': fl(sm[4], sm[5]),
         'n_big_b': tot['b'], 'n_big_a': tot['a'], 'u_share': S_.u_share(lv)}
    return r


def write_sig(xd, day, rows):
    d = os.path.join(xd, 'sig'); os.makedirs(d, exist_ok=True)
    with gzip.open(os.path.join(d, f'{day}.csv.gz'), 'wt', encoding='utf-8') as f:
        f.write(','.join(COLS) + '\n')
        for r in rows:
            f.write(','.join('' if r.get(k) is None else (f'{r[k]:.2f}' if k == 'mid' else f'{r[k]:.5g}' if isinstance(r[k], float) else str(r[k])) for k in COLS) + '\n')


def read_sig(xd):
    import pandas as pd
    fs = sorted(glob.glob(os.path.join(xd, 'sig', '*.csv.gz')))
    if not fs: return None
    return pd.concat([pd.read_csv(p, dtype={'code': str, 'date': str, 'min': str}) for p in fs], ignore_index=True)


def close_prices():
    """KRX 정규장 공식 종가(data/after_market/krx_close — 대시보드 수집 15:53)"""
    import pandas as pd
    out = {}
    for fp in sorted(glob.glob(os.path.join(ROOT, 'data', 'after_market', 'krx_close', '*.csv.gz')))[-3:]:
        try:
            f = pd.read_csv(fp, dtype={'code': str}, encoding='utf-8-sig')
            f = f[f['basis'].astype(str).str.contains('pykrx')]
            for d_, c_, v in zip(f['date'].astype(str), f['code'].astype(str).str.zfill(6), pd.to_numeric(f['close'], errors='coerce')):
                if v and v > 0: out[(d_, c_)] = float(v)
        except Exception as e: log('공식 종가 파일 못 읽음', os.path.basename(fp), type(e).__name__)
    return out


# ───────────────────────── 채점 ─────────────────────────
def auc(x, y):
    """y(1 오름·0 내림)에 대한 x 의 AUC — 같은 값은 평균 순위"""
    n1 = int(y.sum()); n0 = len(y) - n1
    if n1 == 0 or n0 == 0: return None
    order = np.argsort(x, kind='mergesort'); xs = x[order]; r = np.empty(len(x)); i = 0
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and xs[j + 1] == xs[i]: j += 1
        r[order[i:j + 1]] = (i + j) / 2.0 + 1; i = j + 1
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def targets(df):
    """분 신호마다 h분 뒤 중간값 등락과 공식 종가까지 등락"""
    import pandas as pd
    df = df.copy(); df['t'] = df['min'].str.slice(0, 2).astype(int) * 60 + df['min'].str.slice(3, 5).astype(int)
    out = []
    for (d, c), g in df.groupby(['date', 'code']):
        g = g.sort_values('t'); s = pd.Series(g['mid'].values, index=g['t'].values)
        s = s[~s.index.duplicated(keep='last')]
        for h in HZ:
            tt = g['t'].values + h
            ok = tt <= T_END // 60
            fut = s.reindex(tt).values
            g[f'r{h}'] = np.where(ok, fut / g['mid'].values - 1.0, np.nan)
        g['rc'] = (g['close'].values / g['mid'].values - 1.0) if 'close' in g else np.nan
        out.append(g)
    return pd.concat(out, ignore_index=True) if out else df


def score(df, close_map):
    import pandas as pd
    df['close'] = [close_map.get((d, c)) for d, c in zip(df['date'], df['code'])]
    df['close'] = pd.to_numeric(df['close'], errors='coerce')
    df = targets(df)
    days = sorted(df['date'].unique()); nd = len(days); G = RULES['grade']
    rng = np.random.default_rng(int(G['seed'])); B = int(G['boot'])
    boot_days = [rng.integers(0, nd, nd) for _ in range(B)] if nd >= 2 else []
    day_idx = {d: np.where(df['date'].values == d)[0] for d in days}
    res = {}
    for sname in SIGS:
        res[sname] = {}
        for h in [*HZ, 'close']:
            rc = 'rc' if h == 'close' else f'r{h}'
            x = pd.to_numeric(df[sname], errors='coerce').values - 0.5; r = df[rc].values
            ok = np.isfinite(x) & np.isfinite(r) & (r != 0)
            if ok.sum() < 30: res[sname][str(h)] = {'n': int(ok.sum())}; continue
            xx, rr = x[ok], r[ok]; yy = (rr > 0).astype(int)
            a = auc(xx, yy); nz = xx != 0
            hit = float(np.mean(np.sign(xx[nz]) == np.sign(rr[nz]))) if nz.any() else None
            stg = np.abs(xx) >= float(RULES['strong'])
            o = {'n': int(ok.sum()), 'days': nd, 'auc': round(a, 4) if a is not None else None, 'hit': round(hit, 4) if hit is not None else None,
                 'up_rate': round(float(yy.mean()), 4),
                 'strong_n': int(stg.sum()), 'strong_hit': round(float(np.mean(np.sign(xx[stg]) == np.sign(rr[stg]))), 4) if stg.any() else None,
                 'strong_ret_bp': round(float(np.mean(np.sign(xx[stg]) * rr[stg])) * 1e4, 2) if stg.any() else None}
            # 날짜 묶음 부트스트랩
            if boot_days and a is not None:
                okd = {d: day_idx[d][ok[day_idx[d]]] for d in days}
                vals = []
                for bd in boot_days:
                    ix = np.concatenate([okd[days[k]] for k in bd]) if len(bd) else np.array([], int)
                    if len(ix) < 30: continue
                    v = auc(x[ix], (r[ix] > 0).astype(int))
                    if v is not None: vals.append(v)
                if vals:
                    lo, hi = np.quantile(vals, [(1 - G['ci']) / 2, 1 - (1 - G['ci']) / 2]); o['ci'] = [round(float(lo), 4), round(float(hi), 4)]
            # 앞·뒤 절반
            if nd >= 2:
                hd = set(days[: nd // 2]); m1 = np.array([d in hd for d in df['date'].values])[ok]
                a1 = auc(xx[m1], yy[m1]) if m1.sum() >= 30 else None; a2 = auc(xx[~m1], yy[~m1]) if (~m1).sum() >= 30 else None
                o['halves'] = [round(a1, 4) if a1 is not None else None, round(a2, 4) if a2 is not None else None]
            o['grade'] = grade(o, nd)
            res[sname][str(h)] = o
    # 비교: 주 신호 − 단순 잔량 비율 AUC 차이(같은 줄끼리)
    cmp = {}
    for sname in RULES['primary']:
        cmp[sname] = {}
        for h in [*HZ, 'close']:
            rc = 'rc' if h == 'close' else f'r{h}'
            x = pd.to_numeric(df[sname], errors='coerce').values - 0.5; b = pd.to_numeric(df[RULES['baseline']], errors='coerce').values - 0.5; r = df[rc].values
            ok = np.isfinite(x) & np.isfinite(b) & np.isfinite(r) & (r != 0)
            if ok.sum() < 30: continue
            y = (r[ok] > 0).astype(int); d0 = (auc(x[ok], y) or 0) - (auc(b[ok], y) or 0)
            o = {'n': int(ok.sum()), 'diff': round(d0, 4)}
            if boot_days:
                okd = {d: day_idx[d][ok[day_idx[d]]] for d in days}; vals = []
                for bd in boot_days[:500]:
                    ix = np.concatenate([okd[days[k]] for k in bd])
                    if len(ix) < 30: continue
                    yy = (r[ix] > 0).astype(int); a1, a2 = auc(x[ix], yy), auc(b[ix], yy)
                    if a1 is not None and a2 is not None: vals.append(a1 - a2)
                if vals: o['ci'] = [round(float(np.quantile(vals, 0.025)), 4), round(float(np.quantile(vals, 0.975)), 4)]
            cmp[sname][str(h)] = o
    return res, cmp, days


def grade(o, nd):
    G = RULES['grade']; a = o.get('auc'); ci = o.get('ci'); hv = o.get('halves') or [None, None]
    if a is None: return '자료 모자람'
    if nd < int(G['min_days_grade']): return f'관찰(채점 {nd}일 < {G["min_days_grade"]}일)'
    if a <= 0.5: return '미달'
    if ci and ci[0] > 0.5 and all(v is not None and v > 0.5 for v in hv): return '통과'
    return '관찰'


# ───────────────────────── 시험 ─────────────────────────
def selftest():
    """가짜 호가: 매도1 에 큰 주문 진입 → 일부 체결 → 취소, 매수 쪽 새 가격 진입. 사건이 맞게 나뉘는지"""
    S_ = Stock('000000')
    def lv_of(asks, bids):
        d = {('a', i + 1): (p, q) for i, (p, q) in enumerate(asks)}; d.update({('b', i + 1): (p, q) for i, (p, q) in enumerate(bids)}); return d
    a0 = [(10100 + 100 * i, 100.0) for i in range(10)]; b0 = [(10000 - 100 * i, 100.0) for i in range(10)]
    L0 = lv_of(a0, b0); S_.resync(L0); S_.lv = L0
    a1 = list(a0); a1[0] = (10100, 100.0 + 6000.0); L1 = lv_of(a1, b0)          # 매도1 에 6,000주(6,060만 원) 진입 → 큰 주문(매도 쪽 힘)
    S_.step(L1, {}, {}, 33000); S_.lv = L1
    assert S_.ev[-1][2] == 6000.0 and S_.ev[-1][1] == 0.0 and S_.ev[-1][8] == 6000.0 and S_.ev[-1][7] == 0.0, S_.ev
    a2 = list(a1); a2[0] = (10100, 100.0 + 6000.0 - 1100.0); L2 = lv_of(a2, b0)   # 1,100주 체결(앞의 미분석 100 먼저, 그다음 큰 덩어리 1,000)
    S_.step(L2, {10100: 1100.0}, {}, 33001); S_.lv = L2
    assert abs(S_.ev[-1][1] - 1000.0) < 1e-9 and abs(S_.ev[-1][7] - 1000.0) < 1e-9, S_.ev   # 큰 매도 덩어리 체결 = 매수 쪽 힘 1,000
    a3 = a2[1:] + [(11100, 100.0)]                                                # 남은 5,000 취소 → 매도1(10,100) 사라지고 11,100 이 새로 보임
    L3 = lv_of(a3, b0); S_.step(L3, {}, {}, 33002); S_.lv = L3
    assert abs(S_.ev[-1][1] - 5000.0) < 1e-9 and abs(S_.ev[-1][7] - 5000.0) < 1e-9, S_.ev   # 큰 매도 취소 = 매수 쪽 힘
    b4 = [(10050, 7000.0)] + b0[:9]; L4 = lv_of(a3, b4)                           # 매수 쪽 새 가격 7,000주 진입(7,035만 원)
    S_.step(L4, {}, {}, 33003); S_.lv = L4
    assert abs(S_.ev[-1][1] - 7000.0) < 1e-9, S_.ev
    f1, tot = S_.force(L4, V_BIG)
    assert f1 == 1.0 and tot['b'] == 7000.0, (f1, tot)
    a5 = list(a3); a5[6] = (a3[6][0], 100.0 + 6000.0); L5 = lv_of(a5, b4)         # 매도 7호가(10,800)에 6,000주(6,480만 원) — 5호가 밖
    S_.step(L5, {}, {}, 33004); S_.lv = L5
    assert abs(S_.ev[-1][2] - 6000.0) < 1e-9 and S_.ev[-1][8] == 0.0, S_.ev        # 전체 호가판엔 들어가고 5호가판엔 안 들어감
    f1, _ = S_.force(L5, V_BIG); f5, _ = S_.force(L5, V_BIG, top=5)
    assert abs(f1 - 7000.0 / 13000.0) < 1e-9 and f5 == 1.0, (f1, f5)
    print('시험 통과 — 진입·체결·취소·새 가격·세력강도·5호가판', [tuple(round(v) for v in e) for e in S_.ev])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xd', default=None, help='xray-data 가지 사본'); ap.add_argument('--days', default=None)
    ap.add_argument('--out', default=os.path.join(ROOT, 'xray', 'results')); ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--redo', action='store_true', help='신호를 모든 날 다시 만듦')
    a = ap.parse_args()
    if a.selftest: selftest(); return 0
    if not a.xd: log('--xd 필요'); return 2
    cm = close_prices(); os.makedirs(a.out, exist_ok=True)
    days_rec = sorted(os.path.basename(p) for p in glob.glob(os.path.join(a.xd, 'rec', '*')) if os.path.isdir(p))
    have = {os.path.basename(p)[:10] for p in glob.glob(os.path.join(a.xd, 'sig', '*.csv.gz'))}
    todo = a.days.split(',') if a.days else [d for d in days_rec if a.redo or d not in have]
    dq_path = os.path.join(a.out, 'days.json')
    try: DQ = json.load(open(dq_path, encoding='utf-8'))
    except Exception: DQ = {}
    for d in todo:
        rows, q = day_signals(a.xd, d, cm)
        if rows is None: log(d, '기록 없음'); continue
        write_sig(a.xd, d, rows); DQ[d] = q
        log(d, '신호', len(rows), '줄 · 기록', q['lines'], '줄 · 못 읽은 줄', q['bad'], '·', {c: (v['snap'], v['trades'], v['match']) for c, v in q['codes'].items()})
    json.dump(DQ, open(dq_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True)
    df = read_sig(a.xd)
    if df is None or not len(df): log('채점할 신호 없음'); return 0
    res, cmp, days = score(df, cm)
    import datetime as _dt
    out = {'built': (_dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(hours=9)).strftime('%Y-%m-%d %H:%M KST'), 'version': RULES['version'], 'days': days, 'n_days': len(days),
           'codes': [s['code'] for s in CODES['stocks']], 'score': res, 'vs_baseline': cmp,
           'note': '키움 X-Ray 와 같은 생각을 한국투자 실시간 호가·체결로 다시 계산한 추정치 — 키움 화면 값과 똑같지 않음. 투자 권유 아님.'}
    json.dump(out, open(os.path.join(a.out, 'score.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for s in RULES['primary'] + [RULES['baseline']]:
        log(s, {h: (v.get('auc'), v.get('hit'), v.get('grade')) for h, v in res[s].items()})
    return 0


if __name__ == '__main__':
    sys.exit(main())

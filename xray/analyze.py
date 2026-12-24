#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""키움 [1401] X-Ray 현재가 신호 검증(2026-12-11 사용자 요청 '화면 읽는 법·활용법 정리 + 신호 검증', 자료 '한국투자 실시간 호가·체결').

키움 X-Ray 는 호가 10단계가 바뀔 때마다 그 차이를 주문 한 건씩으로 쪼개 세력분포(큰 주문의 위치·순서)·입출분석(진입·취소·체결)·세력합을 보여 주고,
세력강도·입출강도·체결강도 막대로 줄여 보여 준다(키움 분석엔진의 추정치). 여기서는 같은 생각을 한국투자 실시간 호가·체결 기록으로 다시 계산한다.
  · 기록: xray-data 가지 rec/날짜/*.csv.gz (watch/rt.py — 관심 100칸 모의 키 웹소켓 남는 칸, 검증 종목 xray/codes.json)
  · 사건 나누기: 같은 종목의 앞·뒤 호가 사이에 누적 거래량이 늘어난 구간의 체결(체결 줄을 누적 거래량으로 맞춤 — 도착 순서와 무관)을 빼고
      남는 잔량 변화 = 진입(+) 또는 취소(−). 처음 보는 잔량·화면 밖에서 바뀐 잔량은 '미분석'(키움도 회색으로 따로 둠).
  · 덩어리: 가격마다 들어온 순서대로 쌓고, 체결은 앞에서부터(가격·시간 우선), 취소는 같은 크기 덩어리를 뒤에서 찾아 뺌(없으면 뒤에서부터).
  · 세력 = 덩어리(주문 한 건) 금액 ≥ 종목별 자동 세력값(잠금 규칙 xray/rules.json v3 — 그 종목에서 나눠 본 진입 금액의 상위 1% 경계,
      앞선 기록 날(최대 5일)로 정하고 앞선 날이 모자라면 그날 그 시각까지의 진입으로). 고정 5천만·2천만·1억 원은 견줘 보기.
  · 1분마다(09:05~15:19) 신호를 적고, 1·5·15·30분 뒤 중간값(매도1·매수1 평균)과 당일 공식 종가 방향으로 채점. 신호는 0~1(0.5 위 = 오름 쪽).
  · 비교용: 누구나 보는 단순 잔량 비율(imb)과 최근 5분 등락(mom).
결과: xray/results/score.json(main) · 분 단위 신호 xray-data 가지 sig/날짜.csv.gz · 날마다 기록 상태 xray/results/days.json. 한국투자 호출 없음.

  python xray/analyze.py --xd <xray-data 사본>            새 날만 신호 만들고 전체 채점
  python xray/analyze.py --xd <사본> --days 2026-12-11    그날 신호 다시 만듦
  python xray/analyze.py --selftest                        가짜 호가로 사건 나누기 시험
"""
import argparse, glob, gzip, io, json, math, os, sys
from collections import defaultdict, deque

try: import numpy as np
except ImportError: np = None        # 관심 100칸 실시간 계산(watch/rt.py)은 numpy 없이 Stock·sample 만 씀

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES = json.load(open(os.path.join(ROOT, 'xray', 'rules.json'), encoding='utf-8'))
CODES = json.load(open(os.path.join(ROOT, 'xray', 'codes.json'), encoding='utf-8'))
NAME = {s['code']: s['name'] for s in CODES['stocks']}
V_FIX = float(RULES['big_value_krw']); V_ALT = [float(v) for v in RULES['big_value_alt']]
BIG = RULES['big']; TOP = float(BIG['top_pct']) / 100.0; HIST_DAYS = int(BIG['hist_days'])
MIN_HIST = int(BIG['min_hist']); MIN_WARM = int(BIG['min_warm'])
B_FROM = float(BIG['bin_log10_from']); B_W = float(BIG['bin_log10_width']); B_N = int(BIG['bins'])
W = int(RULES['window_min']) * 60
T_FROM = sum(int(x) * m for x, m in zip(RULES['sample_from'].split(':'), (3600, 60)))
T_TO = sum(int(x) * m for x, m in zip(RULES['sample_to'].split(':'), (3600, 60)))
T_END = sum(int(x) * m for x, m in zip(RULES['session_end'].split(':'), (3600, 60)))
HZ = [int(h) for h in RULES['horizons_min']]
SIGS = ['force', 'force2', 'force5', 'flow', 'flow5', 'trade', 'trade_cum', 'imb', 'mom',
        'force_fix', 'flow_fix', 'force_lo', 'force_hi', 'flow_lo', 'flow_hi']
COLS = ['date', 'code', 'min', 'mid', *SIGS, 'thr', 'n_big_b', 'n_big_a', 'u_share']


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


def hbin(v):
    """진입 금액(원) → 로그 칸 번호(1만 원부터 0.05 자리씩)"""
    if not v or v <= 0: return 0
    return min(max(int(math.floor((math.log10(v) - B_FROM) / B_W + 1e-9)), 0), B_N - 1)


def hq(h, top=None):
    """칸별 건수 h 에서 위쪽 top(규칙: 상위 1%) 경계 금액 — 경계 칸 안은 로그 눈금으로 나눔"""
    top = TOP if top is None else top; tot = float(sum(h))
    if tot <= 0: return None
    need = top * tot; acc = 0.0
    for k in range(len(h) - 1, -1, -1):
        n = h[k]
        if n <= 0: continue
        if acc + n >= need: return 10 ** (B_FROM + (k + 1) * B_W - (need - acc) / n * B_W)
        acc += n
    return 10 ** B_FROM


def hist_for(DQ, day):
    """그날 앞의 기록 날(최대 HIST_DAYS 일)의 종목별 진입 금액 칸을 더함 — 그날 이후 자료는 안 씀"""
    prev = sorted(k for k in DQ if k < day); out = {}
    for c in NAME:
        h = [0] * B_N; used = 0
        for k in reversed(prev):
            e = ((DQ[k].get('codes') or {}).get(c) or {}).get('eh')
            if not e: continue
            for b, n in e.items(): h[int(b)] += int(n)
            used += 1
            if used >= HIST_DAYS: break
        out[c] = h if used else None
    return out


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
        self.th = None; self.th_src = None    # 종목별 자동 세력값(원) · 'h' 앞선 기록 날들로 · 'w' 그날 그 시각까지로 · 'u' 사용자가 정함(관심 100칸)
        self.lvn = 5                          # '5호가판'(force5·flow5 칸) 호가 수 — 검증은 5(키움 도움말), 관심 100칸 입출강도는 사용자가 1~10
        self.eh = [0] * B_N; self.n_ent = 0   # 그날 나눠 본 진입 금액 칸별 건수(다음 날 기준의 재료)
        self.pth = None                       # 관심 100칸 기본 조건 '전체'(2026-12-16)일 때만: 세력 매수 가격 장부에 담을 주문 금액 기준(원). None 이면 self.th 그대로
        self.fast = None                      # 관심 100칸 빠른 입출(2026-12-24)만 씀: 붙일 곳을 주면 (t, 매수 쪽 힘, 매도 쪽 힘) — 세력 기준·호가 설정과 상관없이 5호가 안 모든 주문. None 이면 아무것도 안 함(검증·연구 값 그대로)
        self.pb = None; self.pbt = [0.0] * 4  # 관심 100칸 '세력 매수 가격'(2026-12-14)만 씀: 가격 → [세력 매수 주문 체결량, 세력 매도 주문 체결량] · 합 [매수 수량, 매수 금액, 매도 수량, 매도 금액]. 검증에서는 None(아무것도 안 함)

    def set_hist(self, h):
        if h and sum(h) >= MIN_HIST: self.th, self.th_src = hq(h), 'h'
        else: self.th, self.th_src = None, 'w'

    def update_th(self):
        if self.th_src == 'w': self.th = hq(self.eh) if self.n_ent >= MIN_WARM else None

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
        big = [0.0] * 10         # 자동 문턱 매수힘·매도힘, 고정 5천만·2천만·1억 원 매수·매도, 자동 문턱 5호가 안 매수·매도(키움 도움말: 5호가까지 분석)
        thr = (self.th, V_FIX, V_ALT[0], V_ALT[1])
        fa = None if self.fast is None else [0.0, 0.0]; inF = None

        def put(buy, qty, orig, p, in5, fill=False):
            v = orig * p
            if fa is not None and inF(p): fa[0 if buy else 1] += qty
            for i, th in enumerate(thr):
                if th is not None and v >= th: big[2 * i + (0 if buy else 1)] += qty
            if in5 and self.th is not None and v >= self.th:
                big[8 + (0 if buy else 1)] += qty
                if fill and self.pb is not None and (self.pth is None or v >= self.pth):          # 깔려 있던 세력 주문이 체결됨 — buy(매수 쪽 힘) = 매도 주문이 체결(세력이 판 값), 아니면 매수 주문이 체결(세력이 산 값)
                    row = self.pb.setdefault(p, [0.0, 0.0]); k = 1 if buy else 0
                    row[k] += qty; self.pbt[2 * k] += qty; self.pbt[2 * k + 1] += qty * p

        for s, fills in (('a', fb), ('b', fs)):
            m0, m1 = side(self.lv, s), side(lv, s)
            if not m0 or not m1:
                for p, q in m1.items(): self._reconcile(s, p, q)
                continue
            if s == 'a':
                lo, hi = min(min(m0), min(m1)), min(max(m0), max(m1))
                k5 = max(sorted(m0)[:self.lvn][-1], sorted(m1)[:self.lvn][-1]); in5 = lambda p: p <= k5            # 앞·뒤 호가 중 한쪽에서라도 5호가(lvn) 안
                if fa is not None: kF = max(sorted(m0)[:5][-1], sorted(m1)[:5][-1]); inF = lambda p: p <= kF
            else:
                lo, hi = max(min(m0), min(m1)), max(max(m0), max(m1))
                k5 = min(sorted(m0, reverse=True)[:self.lvn][-1], sorted(m1, reverse=True)[:self.lvn][-1]); in5 = lambda p: p >= k5
                if fa is not None: kF = min(sorted(m0, reverse=True)[:5][-1], sorted(m1, reverse=True)[:5][-1]); inF = lambda p: p >= kF
            for p in set(m0) | set(m1) | set(fills):
                if not (lo <= p <= hi): continue
                d = m1.get(p, 0.0) - m0.get(p, 0.0); f = fills.get(p, 0.0)
                if f > 0:
                    for take, orig in self._consume(s, p, f): put(s == 'a', take, orig, p, in5(p), True)  # 매도 덩어리가 체결되면 매수 쪽 힘
                x = d + f
                if x > 1e-9:
                    self._add(s, p, x); self.eh[hbin(x * p)] += 1; self.n_ent += 1; put(s == 'b', x, x, p, in5(p))                                    # 매수호가 진입 = 매수 쪽 힘
                elif x < -1e-9:
                    for take, orig in self._cancel(s, p, -x): put(s == 'a', take, orig, p, in5(p))       # 매도호가 취소 = 매수 쪽 힘
            for p in list(self.ch[s].keys()):                                                       # 범위 안에서 사라진 가격
                if lo <= p <= hi and p not in m1: self.ch[s].pop(p, None)
            for p, q in m1.items(): self._reconcile(s, p, q)                                       # 새로 보이게 된 가격·어긋남은 미분석으로
        if any(big): self.ev.append((t, *big))
        if fa is not None and (fa[0] or fa[1]): self.fast.append((t, fa[0], fa[1]))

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
def day_signals(xd, day, close_map, hist=None):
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
        c = f[2]; S_ = st.get(c)
        if S_ is None: S_ = st[c] = Stock(c); S_.set_hist((hist or {}).get(c))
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
        fb, fs = defaultdict(float), defaultdict(float); tv = 0.0
        L = trades.get(c, []); i = ptr[c]
        while i < len(L) and L[i][0] <= ac:
            a_, tt, px, v, cls = L[i]
            if S_.acml is not None and a_ > S_.acml:
                if cls == '1': fb[px] += v; S_.cum_b += v; S_.tr.append((tt, v, 0.0))
                elif cls == '5': fs[px] += v; S_.cum_s += v; S_.tr.append((tt, 0.0, v))
                tv += v
            i += 1
        ptr[c] = i
        gap = (ms - S_.ms) if S_.ms is not None else None
        # 5초 넘게 조용했던 것은 호가가 안 바뀐 것뿐 — 그 사이 누적 거래량이 체결로 다 설명되면 그대로 잇고, 모자라면(끊겨서 놓침) 다시 맞춤(2026-12-11 첫날: 조용한 종목이 자꾸 미분석으로 돌아감)
        lost = gap is None or gap < 0 or (gap > 5000 and S_.acml is not None and ac - S_.acml > tv + 1e-6)
        if S_.lv is None or hcls != '0' or S_.hcls != '0' or lost or (S_.acml is not None and ac < S_.acml):
            if hcls == '0': S_.resync(lv)
        else:                                                    # match = 접속매매 구간의 체결 ÷ 누적 거래량 증가(동시호가·끊김 구간은 둘 다 뺌)
            S_.q['acml_vol'] += max(0.0, ac - S_.acml); S_.q['trade_vol'] += tv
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
    qual = {}; nrow = defaultdict(int); nfor = defaultdict(int); nflo = defaultdict(int)
    for r_ in rows:
        nrow[r_['code']] += 1; nfor[r_['code']] += r_['force'] is not None; nflo[r_['code']] += r_['flow'] is not None
    for c, S_ in st.items():
        q = S_.q
        qual[c] = {'name': NAME.get(c, c), 'snap': q['snap'], 'resync': q['resync'], 'trades': len(trades.get(c, [])),
                   'match': round(q['trade_vol'] / q['acml_vol'], 3) if q['acml_vol'] > 0 else None,
                   'first': q['first'], 'last': q['last'], 'close': close_map.get((day, c)),
                   'th': round(S_.th) if S_.th else None, 'th_src': S_.th_src, 'n_entries': S_.n_ent,
                   'rows': nrow[c], 'force_ok': round(nfor[c] / nrow[c], 3) if nrow[c] else None, 'flow_ok': round(nflo[c] / nrow[c], 3) if nrow[c] else None,
                   'eh': {str(k): v for k, v in enumerate(S_.eh) if v}}
    return rows, {'lines': n_lines, 'bad': bad, 'codes': qual}


def mid(lv):
    a, b = side(lv, 'a'), side(lv, 'b')
    return (min(a) + max(b)) / 2.0 if a and b else None


def sample(day, S_, mm, t0=None):
    """분 끝 상태로 신호 한 줄(t0 를 주면 그 초까지 5분 창 — 관심 100칸 실시간 표시)"""
    S_.update_th()
    lv = S_.lv; md = mid(lv); t0 = mm * 60 if t0 is None else t0; th = S_.th
    if th is not None: f1, tot = S_.force(lv, th); f2, _ = S_.force(lv, th, top=2); f5, _ = S_.force(lv, th, top=5)
    else: f1 = f2 = f5 = None; tot = {'a': None, 'b': None}
    ffix, _ = S_.force(lv, V_FIX); flo, _ = S_.force(lv, V_ALT[0]); fhi, _ = S_.force(lv, V_ALT[1])
    sm = [0.0] * 10
    for e in S_.ev:
        if e[0] > t0 - W:
            for i in range(10): sm[i] += e[1 + i]
    fl = lambda b, s: (b / (b + s)) if (b + s) > 0 else None
    tb = sum(x[1] for x in S_.tr if x[0] > t0 - W); ts = sum(x[2] for x in S_.tr if x[0] > t0 - W)
    m5 = S_.mids.get(mm - 5)
    mom = None if (md is None or m5 is None) else (0.6 if md > m5 else 0.4 if md < m5 else 0.5)
    imb = (S_.tot_b / (S_.tot_a + S_.tot_b)) if (S_.tot_a and S_.tot_b is not None and S_.tot_a + S_.tot_b > 0) else None
    return {'date': day, 'code': S_.code, 'min': f'{mm // 60:02d}:{mm % 60:02d}', 'mid': md,
            'force': f1, 'force2': f2, 'force5': f5, 'flow': fl(sm[0], sm[1]), 'flow5': fl(sm[8], sm[9]),
            'trade': fl(tb, ts), 'trade_cum': fl(S_.cum_b, S_.cum_s), 'imb': imb, 'mom': mom,
            'force_fix': ffix, 'flow_fix': fl(sm[2], sm[3]), 'force_lo': flo, 'force_hi': fhi, 'flow_lo': fl(sm[4], sm[5]), 'flow_hi': fl(sm[6], sm[7]),
            'thr': th, 'n_big_b': tot['b'], 'n_big_a': tot['a'], 'u_share': S_.u_share(lv)}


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
class AucW:
    """한 번 정렬해 두고 날짜별 뽑힌 횟수(가중)로 AUC 를 빠르게 셈 — 같은 값은 반씩(평균 순위와 같음).
    날짜 묶음 부트스트랩에서 '날짜 k 를 m_k 번 이어 붙인 표본'의 AUC 와 같다."""

    def __init__(self, x, y, dix):
        x = np.asarray(x, float); o = np.argsort(x, kind='mergesort'); xs = x[o]
        new = np.r_[True, xs[1:] != xs[:-1]] if len(xs) else np.zeros(0, bool)
        self.g = np.cumsum(new) - 1; self.ng = int(self.g[-1]) + 1 if len(xs) else 0
        self.y = np.asarray(y, float)[o]; self.d = np.asarray(dix, int)[o]

    def __call__(self, m):
        if not self.ng: return None
        w = np.asarray(m, float)[self.d]; wp = w * self.y; wn = w - wp
        gp = np.bincount(self.g, weights=wp, minlength=self.ng); gn = np.bincount(self.g, weights=wn, minlength=self.ng)
        n1, n0 = gp.sum(), gn.sum()
        if n1 <= 0 or n0 <= 0: return None
        return float((gp * (np.cumsum(gn) - 0.5 * gn)).sum() / (n1 * n0))


def auc(x, y):
    """y(1 오름·0 내림)에 대한 x 의 AUC — 같은 값은 평균 순위"""
    y = np.asarray(y)
    if len(y) == 0 or y.sum() == 0 or y.sum() == len(y): return None
    return AucW(x, y, np.zeros(len(y), int))(np.ones(1))


def _auc_rank(x, y):
    """시험용 기준(순위로 직접 셈)"""
    x = np.asarray(x, float); y = np.asarray(y); n1 = int(y.sum()); n0 = len(y) - n1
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
    M = [np.bincount(rng.integers(0, nd, nd), minlength=nd) for _ in range(B)] if nd >= 2 else []   # 날짜별 뽑힌 횟수
    dpos = {d: i for i, d in enumerate(days)}; dix_all = np.array([dpos[d] for d in df['date'].values], int)
    half = np.array([1.0 if i < nd // 2 else 0.0 for i in range(nd)]); one = np.ones(nd)
    q_lo, q_hi = (1 - G['ci']) / 2, 1 - (1 - G['ci']) / 2
    R = {h: df['rc' if h == 'close' else f'r{h}'].values for h in [*HZ, 'close']}
    res = {}
    for sname in SIGS:
        res[sname] = {}; x_all = pd.to_numeric(df[sname], errors='coerce').values - 0.5
        for h in [*HZ, 'close']:
            r = R[h]; ok = np.isfinite(x_all) & np.isfinite(r) & (r != 0)
            if ok.sum() < 30: res[sname][str(h)] = {'n': int(ok.sum())}; continue
            xx, rr = x_all[ok], r[ok]; yy = (rr > 0).astype(int); dd = dix_all[ok]
            A = AucW(xx, yy, dd); a = A(one); nz = xx != 0
            hit = float(np.mean(np.sign(xx[nz]) == np.sign(rr[nz]))) if nz.any() else None
            stg = np.abs(xx) >= float(RULES['strong'])
            o = {'n': int(ok.sum()), 'days': nd, 'auc': round(a, 4) if a is not None else None, 'hit': round(hit, 4) if hit is not None else None,
                 'up_rate': round(float(yy.mean()), 4),
                 'strong_n': int(stg.sum()), 'strong_hit': round(float(np.mean(np.sign(xx[stg]) == np.sign(rr[stg]))), 4) if stg.any() else None,
                 'strong_ret_bp': round(float(np.mean(np.sign(xx[stg]) * rr[stg])) * 1e4, 2) if stg.any() else None}
            cnt = np.bincount(dd, minlength=nd)
            if M and a is not None:                                  # 날짜 묶음 부트스트랩
                vals = [v for v in (A(m) for m in M if (m * cnt).sum() >= 30) if v is not None]
                if vals:
                    lo, hi = np.quantile(vals, [q_lo, q_hi]); o['ci'] = [round(float(lo), 4), round(float(hi), 4)]
            if nd >= 2:                                              # 앞·뒤 절반
                a1 = A(half) if (half * cnt).sum() >= 30 else None; a2 = A(1 - half) if ((1 - half) * cnt).sum() >= 30 else None
                o['halves'] = [round(a1, 4) if a1 is not None else None, round(a2, 4) if a2 is not None else None]
            o['grade'] = grade(o, nd)
            res[sname][str(h)] = o
    # 비교: 주 신호 − 단순 잔량 비율 AUC 차이(같은 줄끼리)
    cmp = {}; b_all = pd.to_numeric(df[RULES['baseline']], errors='coerce').values - 0.5
    for sname in RULES['primary']:
        cmp[sname] = {}; x_all = pd.to_numeric(df[sname], errors='coerce').values - 0.5
        for h in [*HZ, 'close']:
            r = R[h]; ok = np.isfinite(x_all) & np.isfinite(b_all) & np.isfinite(r) & (r != 0)
            if ok.sum() < 30: continue
            y = (r[ok] > 0).astype(int); dd = dix_all[ok]
            A1, A2 = AucW(x_all[ok], y, dd), AucW(b_all[ok], y, dd)
            o = {'n': int(ok.sum()), 'diff': round((A1(one) or 0) - (A2(one) or 0), 4)}
            if M:
                vals = []
                for m in M[:500]:
                    v1, v2 = A1(m), A2(m)
                    if v1 is not None and v2 is not None: vals.append(v1 - v2)
                if vals: o['ci'] = [round(float(np.quantile(vals, 0.025)), 4), round(float(np.quantile(vals, 0.975)), 4)]
            cmp[sname][str(h)] = o
    # 묶음별·종목별(부트스트랩 없이 AUC·적중률만)
    keep = list(dict.fromkeys(RULES['primary'] + [RULES['baseline'], 'force_fix', 'flow_fix']))
    X = {k: pd.to_numeric(df[k], errors='coerce').values - 0.5 for k in keep}

    def brief(mask):
        out = {}
        for sname in keep:
            out[sname] = {}
            for h in [*HZ, 'close']:
                r = R[h]; ok = mask & np.isfinite(X[sname]) & np.isfinite(r) & (r != 0)
                if ok.sum() < 30: out[sname][str(h)] = {'n': int(ok.sum())}; continue
                xx, rr = X[sname][ok], r[ok]; a = auc(xx, (rr > 0).astype(int)); nz = xx != 0
                out[sname][str(h)] = {'n': int(ok.sum()), 'auc': round(a, 4) if a is not None else None,
                                      'hit': round(float(np.mean(np.sign(xx[nz]) == np.sign(rr[nz]))), 4) if nz.any() else None}
        return out
    codes_arr = df['code'].astype(str).str.zfill(6).values
    by_group = {g: brief(np.isin(codes_arr, list(cs))) for g, cs in (RULES.get('groups') or {}).items()}
    by_code = {c: brief(codes_arr == c) for c in sorted(set(codes_arr))}
    return res, cmp, days, by_group, by_code


def grade(o, nd):
    G = RULES['grade']; a = o.get('auc'); ci = o.get('ci'); hv = o.get('halves') or [None, None]
    if a is None: return '자료 모자람'
    if nd < int(G['min_days_grade']): return f'관찰(채점 {nd}일 < {G["min_days_grade"]}일)'
    if a <= 0.5: return '미달'
    if ci and ci[0] > 0.5 and all(v is not None and v > 0.5 for v in hv): return '통과'
    return '관찰'


# ───────────────────────── 시험 ─────────────────────────
def write_board(path, out, DQ, df):
    """관심 100칸 칸 자세히 창의 'X-Ray 검증 현황'(2026-12-11 사용자 선택 '실시간 막대 + 검증 현황 · 칸 자세히 창 · 검증 중 표시') — 작게"""
    import pandas as pd
    r4 = lambda v: None if v is None else round(float(v), 4)
    keep = list(dict.fromkeys(RULES['primary'] + [RULES['baseline'], 'force_fix', 'flow_fix']))
    hz = [str(h) for h in HZ] + ['close']
    sc = {k: {h: [(out['score'].get(k, {}).get(h) or {}).get(x) for x in ('auc', 'hit', 'grade', 'n')] for h in hz} for k in keep}
    bg = {g: {k: {h: [(v.get(k, {}).get(h) or {}).get('auc'), (v.get(k, {}).get(h) or {}).get('n')] for h in hz} for k in keep} for g, v in (out.get('by_group') or {}).items()}
    codes = {}
    last_day = max(DQ) if DQ else None
    for c, nm in NAME.items():
        e = {'name': nm}
        for d in sorted(DQ, reverse=True):
            q = (DQ[d].get('codes') or {}).get(c)
            if q:
                e.update({'day': d, 'th': q.get('th'), 'th_src': q.get('th_src'), 'n_entries': q.get('n_entries'), 'snap': q.get('snap'), 'trades': q.get('trades'),
                          'match': q.get('match'), 'force_ok': q.get('force_ok'), 'flow_ok': q.get('flow_ok'), 'close': q.get('close')})
                break
        bc = (out.get('by_code') or {}).get(c) or {}
        e['score'] = {k: {h: [(bc.get(k, {}).get(h) or {}).get('auc'), (bc.get(k, {}).get(h) or {}).get('n')] for h in hz} for k in RULES['primary'] + [RULES['baseline']]}
        if last_day is not None and df is not None and len(df):                       # 그날 마지막 분 값(장 마감 뒤 자세히 창에)
            g = df[(df['date'] == e.get('day', last_day)) & (df['code'].astype(str).str.zfill(6) == c)]
            if len(g):
                z = g.sort_values('min').iloc[-1]; val = lambda k: (None if pd.isna(z.get(k)) else r4(z.get(k)))
                e['last'] = {'min': str(z['min']), 'f': val('force'), 'f5': val('force5'), 'f2': val('force2'), 'fl': val('flow'), 'fl5': val('flow5'), 'tr': val('trade'), 'tc': val('trade_cum'),
                             'ff': val('force_fix'), 'flf': val('flow_fix'), 'sb': val('n_big_b'), 'sa': val('n_big_a'), 'th': val('thr'), 'u': val('u_share'), 'p': val('mid')}
        codes[c] = e
    j = {'built': out['built'], 'version': out['version'], 'days': out['days'], 'n_days': out['n_days'], 'min_days_grade': RULES['grade']['min_days_grade'],
         'top_pct': RULES['big']['top_pct'], 'hist_days': RULES['big']['hist_days'], 'horizons': hz, 'score': sc, 'by_group': bg, 'codes': codes,
         'note': '키움 X-Ray 와 같은 생각을 한국투자 실시간 호가·체결로 다시 계산한 추정치(검증 중 — 2026-12-24 2차 보고). 투자 권유 아님.'}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(j, open(path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    log('관심 100칸 요약', path, os.path.getsize(path), 'B')


def selftest():
    """가짜 호가: 매도1 에 큰 주문 진입 → 일부 체결 → 취소, 매수 쪽 새 가격 진입, 5호가 밖 진입 — 사건 나누기 + 종목별 자동 기준 + 빠른 AUC"""
    S_ = Stock('000000'); S_.th, S_.th_src = V_FIX, 'x'          # 시험에선 자동 기준을 5천만 원에 맞춰 둠(고정 5천만 칸과 같은 값이 나와야 함)
    def lv_of(asks, bids):
        d = {('a', i + 1): (p, q) for i, (p, q) in enumerate(asks)}; d.update({('b', i + 1): (p, q) for i, (p, q) in enumerate(bids)}); return d
    a0 = [(10100 + 100 * i, 100.0) for i in range(10)]; b0 = [(10000 - 100 * i, 100.0) for i in range(10)]
    L0 = lv_of(a0, b0); S_.resync(L0); S_.lv = L0
    a1 = list(a0); a1[0] = (10100, 100.0 + 6000.0); L1 = lv_of(a1, b0)          # 매도1 에 6,000주(6,060만 원) 진입 → 큰 주문(매도 쪽 힘)
    S_.step(L1, {}, {}, 33000); S_.lv = L1; e = S_.ev[-1]
    assert e[2] == 6000.0 and e[1] == 0.0 and e[4] == 6000.0 and e[10] == 6000.0 and e[9] == 0.0, S_.ev
    a2 = list(a1); a2[0] = (10100, 100.0 + 6000.0 - 1100.0); L2 = lv_of(a2, b0)   # 1,100주 체결(앞의 미분석 100 먼저, 그다음 큰 덩어리 1,000)
    S_.step(L2, {10100: 1100.0}, {}, 33001); S_.lv = L2; e = S_.ev[-1]
    assert abs(e[1] - 1000.0) < 1e-9 and abs(e[3] - 1000.0) < 1e-9 and abs(e[9] - 1000.0) < 1e-9, S_.ev   # 큰 매도 덩어리 체결 = 매수 쪽 힘 1,000
    a3 = a2[1:] + [(11100, 100.0)]                                                # 남은 5,000 취소 → 매도1(10,100) 사라지고 11,100 이 새로 보임
    L3 = lv_of(a3, b0); S_.step(L3, {}, {}, 33002); S_.lv = L3; e = S_.ev[-1]
    assert abs(e[1] - 5000.0) < 1e-9 and abs(e[9] - 5000.0) < 1e-9, S_.ev       # 큰 매도 취소 = 매수 쪽 힘
    b4 = [(10050, 7000.0)] + b0[:9]; L4 = lv_of(a3, b4)                           # 매수 쪽 새 가격 7,000주 진입(7,035만 원)
    S_.step(L4, {}, {}, 33003); S_.lv = L4; e = S_.ev[-1]
    assert abs(e[1] - 7000.0) < 1e-9 and abs(e[9] - 7000.0) < 1e-9, S_.ev
    f1, tot = S_.force(L4, S_.th)
    assert f1 == 1.0 and tot['b'] == 7000.0, (f1, tot)
    a5 = list(a3); a5[6] = (a3[6][0], 100.0 + 6000.0); L5 = lv_of(a5, b4)         # 매도 7호가(10,800)에 6,000주(6,480만 원) — 5호가 밖
    S_.step(L5, {}, {}, 33004); S_.lv = L5; e = S_.ev[-1]
    assert abs(e[2] - 6000.0) < 1e-9 and e[10] == 0.0, S_.ev                     # 전체 호가판엔 들어가고 5호가판엔 안 들어감
    f1, _ = S_.force(L5, S_.th); f5, _ = S_.force(L5, S_.th, top=5)
    assert abs(f1 - 7000.0 / 13000.0) < 1e-9 and f5 == 1.0, (f1, f5)
    assert S_.n_ent == 3 and sum(S_.eh) == 3, (S_.n_ent, S_.eh)                   # 진입 3번(6,000·7,000·6,000주)이 자동 기준 재료로
    # 종목별 자동 기준: 100만 원 990건 + 1억 원 10건 → 상위 1% 경계 = 1억
    h = [0] * B_N; h[hbin(1e6)] += 990; h[hbin(1e8)] += 10
    assert abs(hq(h) / 1e8 - 1.0) < 1e-6, hq(h)
    H_ = Stock('000001'); H_.set_hist(h); assert H_.th_src == 'h' and abs(H_.th / 1e8 - 1.0) < 1e-6, (H_.th_src, H_.th)
    W_ = Stock('000002'); W_.set_hist(None); assert W_.th_src == 'w' and W_.th is None
    W_.eh[hbin(1e6)] = MIN_WARM - 1; W_.n_ent = MIN_WARM - 1; W_.update_th(); assert W_.th is None, W_.th      # 진입이 모자라면 신호 없음
    W_.eh[hbin(3e7)] += 5; W_.n_ent += 5; W_.update_th(); assert W_.th is not None and 2.8e7 <= W_.th <= 3.17e7, W_.th
    small = [0] * B_N; small[hbin(1e6)] = MIN_HIST - 1; T_ = Stock('000003'); T_.set_hist(small); assert T_.th_src == 'w'   # 앞선 날 진입이 모자라면 그날 것으로
    # 빠른 AUC = 순위 AUC(같은 값 포함), 날짜 가중 = 그 날을 그만큼 이어 붙인 표본
    rg = np.random.default_rng(1); x = np.round(rg.normal(size=600), 1); y = (rg.random(600) < 1 / (1 + np.exp(-x))).astype(int); d = rg.integers(0, 4, 600)
    assert abs(auc(x, y) - _auc_rank(x, y)) < 1e-12, (auc(x, y), _auc_rank(x, y))
    m = np.array([2, 0, 1, 3]); ix = np.concatenate([np.where(d == k)[0] for k in range(4) for _ in range(m[k])])
    assert abs(AucW(x, y, d)(m) - _auc_rank(x[ix], y[ix])) < 1e-12
    print('시험 통과 — 진입·체결·취소·새 가격·세력강도·5호가판·종목별 자동 기준·빠른 AUC', [tuple(round(v) for v in e) for e in S_.ev])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xd', default=None, help='xray-data 가지 사본'); ap.add_argument('--days', default=None)
    ap.add_argument('--out', default=os.path.join(ROOT, 'xray', 'results')); ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--redo', action='store_true', help='신호를 모든 날 다시 만듦')
    ap.add_argument('--board', default=os.path.join(ROOT, 'docs', 'watch', 'data', 'xray.json'), help='관심 100칸 자세히 창 요약(빈 값이면 안 씀)')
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
    for d in sorted(todo):
        rows, q = day_signals(a.xd, d, cm, hist_for(DQ, d))
        if rows is None: log(d, '기록 없음'); continue
        write_sig(a.xd, d, rows); DQ[d] = q
        log(d, '신호', len(rows), '줄 · 기록', q['lines'], '줄 · 못 읽은 줄', q['bad'], '·', {c: (v['snap'], v['trades'], v['match'], v['th'], v['th_src']) for c, v in q['codes'].items()})
    json.dump(DQ, open(dq_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True)
    df = read_sig(a.xd)
    if df is None or not len(df): log('채점할 신호 없음'); return 0
    res, cmp, days, by_group, by_code = score(df, cm)
    thr = {c: {d: ((DQ[d].get('codes') or {}).get(c) or {}).get('th') for d in sorted(DQ) if c in (DQ[d].get('codes') or {})} for c in NAME}
    import datetime as _dt
    out = {'built': (_dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(hours=9)).strftime('%Y-%m-%d %H:%M KST'), 'version': RULES['version'], 'days': days, 'n_days': len(days),
           'codes': [s['code'] for s in CODES['stocks']], 'score': res, 'vs_baseline': cmp, 'by_group': by_group, 'by_code': by_code, 'thr': thr,
           'note': '키움 X-Ray 와 같은 생각을 한국투자 실시간 호가·체결로 다시 계산한 추정치 — 키움 화면 값과 똑같지 않음. 투자 권유 아님.'}
    json.dump(out, open(os.path.join(a.out, 'score.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if a.board:
        try: write_board(a.board, out, DQ, df)
        except Exception as e: log('관심 100칸 요약 못 씀', type(e).__name__, str(e)[:80])
    for s in RULES['primary'] + [RULES['baseline']]:
        log(s, {h: (v.get('auc'), v.get('hit'), v.get('grade')) for h, v in res[s].items()})
    return 0


if __name__ == '__main__':
    sys.exit(main())

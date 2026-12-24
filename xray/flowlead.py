#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""'빠르게 읽기 · 그날 흐름' 연구용 1초 표 — 그날 통합 원문을 처음부터 다시 읽어 호가·체결·주문 흐름을 1초마다 그대로 적음(손 실행만).

2026-12-24 사용자 "세력 입출 체결의 목적은 조금이라도 빨르게 흐름을 읽는 것이고 그날의 흐름도 미리 예측하기 위함 / 목적에 맞는 결과물이 나올수 있도록 연구"
→ 고른 것: 그날 흐름 = 남은 장 방향 + 추세일 여부 + 고점·저점 시간대(이 부분만 3분 규칙 예외) · 예측 시점 = 장 시작 전(08:00~09:00) + 장 초반(09:05~09:30) + 매시
  · 빠르게 읽기 = 3분·10분·30분 파동 전환 · 입력 = 그 종목 + 코스피200 선물 + 대장주 · 결과 = 보고 + 후보 고정 + 주간 검증(판은 그대로).
이 파일은 값만 내놓는다(후보 만들기·채점은 xray/flowlead_agg.py). 판·수집기·중계에는 손대지 않고, 한국투자·KRX 호출·키도 없다(중계 공개 읽기 /last — 평균 거래대금만, 안 되면 저장된 값).

  · 시간: 08:00:00 ~ 15:40:00(27,600초). 모든 칸은 '수집기가 그 초 끝까지 받은 것'(받은 때 기준 — 판이 그 초에 알 수 있던 것만).
  · 스스로 읽는 것(통합 원문 F·A·T 줄 — 정규장·넥스트레이드 프리마켓 가리지 않음):
      P·H·Lo 체결 마지막·최고·최저 · V 체결량(동시호가 체결 포함) · tb·ts 매수·매도 체결량(체결 구분 1·5 만) · nb·ns 건수 · tbL·tsL 한 번에 5천만 원 넘게 긁은 체결량(같은 쪽이 5ms 안에 이어진 체결을 한 덩어리로) · swb·sws 그 초 가장 큰 덩어리
      bp1·ap1 최우선 매수·매도호가 · BQ·AQ 호가 1~10단계 잔량 · TA·TB 총매도·총매수잔량 · hc 시간 구분(0 = 정규장) · ofi1·ofi5 최우선·5단계 주문 흐름 불균형(호가가 바뀔 때마다 더함)
  · 판과 같은 덩어리 장부(watch/rt.py XRBoard ← xray/analyze.Stock, 모든 종목 새 기본 '전체' · 작업이 넘어가면 장부를 새로 — xray/flowhit.replay_day 와 같은 순서):
      EV 28칸 = 판 사건 10칸(전 단계 매수·매도 힘, 5천만·2천만·1억 원 이상 매수·매도, 5호가 안 매수·매도 — 판 입출강도의 재료) +
                갈래 18칸(5호가 안 / 보이는 전 단계 / 5천만 원 이상 × 매수 진입·매도 진입·매수 취소·매도 취소·매수 체결(매도호가 소진)·매도 체결).
                갈래를 얻으려고 장부의 한 걸음(step)만 같은 식으로 다시 적은 Stock2 를 쓴다 — 앞 10칸은 원래 식 그대로라 판 값(fl)은 같다(--check 로 대 봄 · floweval 결과와도 대 봄).
      fl·f·tr 판이 그 초에 보여 줄 입출·세력·체결강도(천분율, 없음 −1) · age 마지막 호가 뒤 지난 초(판 규칙: 120초 넘으면 값 없음)
  · 선물(--fx): 릴리스 futrec 의 fx_날짜_작업_시.csv.gz 에서 코스피200 선물 근월물 호가(H0IFASP0)·체결(H0IFCNT0)만 스스로 읽어 같은 시간 눈금으로
      (P·bp1·ap1·bq1·aq1·bq5·aq5·tb·ts·ofi1·ofi5 — 체결 쪽은 그때 최우선 호가와 견줌: 매도호가 이상 = 매수, 매수호가 이하 = 매도, 사이면 앞 체결 값과 견줌).
  · 내놓는 것: <out>/flowlead_<날짜>.npz(종목마다 위 배열, 선물은 K200F_*) · <out>/flowlead_<날짜>.json(작업 수·판 새로 시작한 때·체결 맞춤·대 본 결과·선물 코드)

  python xray/flowlead.py --days 2026-12-16 --un <통합 원문 폴더> [--fx <선물 원문 폴더>] [--codes a,b] [--check 600] [--out lead_out]
  python xray/flowlead.py --selftest
"""
import argparse, glob, gzip, json, os, sys, time
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p_ in (ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')):
    if p_ not in sys.path: sys.path.insert(0, p_)
import vph                            # noqa: E402
vph.load_rt()
import numpy as np                    # noqa: E402
import analyze as XA                  # noqa: E402
import flowhit as FH                  # noqa: E402
import floweval as FE                 # noqa: E402

T0, T1 = 8 * 3600, 15 * 3600 + 40 * 60               # 08:00:00 ~ 15:40:00
L = T1 - T0
BIG = XA.V_FIX                                        # 5천만 원 — '큰 주문'(판 사건 2·3칸과 같은 값)
SWEEP_MS = 5
NE = 28                                               # EV 칸 수 = 판 사건 10 + 갈래 18
EV_NAMES = ['b_all', 's_all', 'b_50', 's_50', 'b_20', 's_20', 'b_100', 's_100', 'b_in5', 's_in5',
            'addB5', 'addA5', 'canB5', 'canA5', 'filA5', 'filB5',
            'addB', 'addA', 'canB', 'canA', 'filA', 'filB',
            'addBL', 'addAL', 'canBL', 'canAL', 'filAL', 'filBL']
HC = {'0': 0}                                         # 시간 구분 글자 → 작은 수(0 = 정규장, 그 밖은 나온 차례로 1, 2, …)


def log(*a): print(*a, flush=True)


class Stock2(XA.Stock):
    """analyze.Stock 과 같은 덩어리 장부 — 사건 줄 끝에 갈래 18칸을 덧붙임. 앞 11칸(t + 판 사건 10칸)은 원래 step 과 같은 식"""

    def step(self, lv, fb, fs, t):
        big = [0.0] * 10; cp = [0.0] * 18
        thr = (self.th, XA.V_FIX, XA.V_ALT[0], XA.V_ALT[1]); side = XA.side

        def put(buy, qty, orig, p, in5, fill=False):
            v = orig * p
            for i, th in enumerate(thr):
                if th is not None and v >= th: big[2 * i + (0 if buy else 1)] += qty
            if in5 and self.th is not None and v >= self.th:
                big[8 + (0 if buy else 1)] += qty
                if fill and self.pb is not None and (self.pth is None or v >= self.pth):
                    row = self.pb.setdefault(p, [0.0, 0.0]); k = 1 if buy else 0
                    row[k] += qty; self.pbt[2 * k] += qty; self.pbt[2 * k + 1] += qty * p

        for s, fills in (('a', fb), ('b', fs)):
            m0, m1 = side(self.lv, s), side(lv, s)
            if not m0 or not m1:
                for p, q in m1.items(): self._reconcile(s, p, q)
                continue
            if s == 'a':
                lo, hi = min(min(m0), min(m1)), min(max(m0), max(m1))
                k5 = max(sorted(m0)[:self.lvn][-1], sorted(m1)[:self.lvn][-1]); in5 = lambda p: p <= k5
            else:
                lo, hi = max(min(m0), min(m1)), max(max(m0), max(m1))
                k5 = min(sorted(m0, reverse=True)[:self.lvn][-1], sorted(m1, reverse=True)[:self.lvn][-1]); in5 = lambda p: p >= k5
            ia = 1 if s == 'a' else 0                       # 진입·취소 칸: 매수 쪽 0, 매도 쪽 1
            fi = 0 if s == 'a' else 1                       # 체결 칸: 매도호가 소진(매수 체결) 0, 매수호가 소진(매도 체결) 1
            for p in set(m0) | set(m1) | set(fills):
                if not (lo <= p <= hi): continue
                d = m1.get(p, 0.0) - m0.get(p, 0.0); f = fills.get(p, 0.0); i5 = in5(p)
                if f > 0:
                    cp[10 + fi] += f
                    if i5: cp[4 + fi] += f
                    for take, orig in self._consume(s, p, f):
                        put(s == 'a', take, orig, p, i5, True)
                        if orig * p >= BIG: cp[16 + fi] += take
                x = d + f
                if x > 1e-9:
                    self._add(s, p, x); self.eh[XA.hbin(x * p)] += 1; self.n_ent += 1; put(s == 'b', x, x, p, i5)
                    cp[6 + ia] += x
                    if i5: cp[0 + ia] += x
                    if x * p >= BIG: cp[12 + ia] += x
                elif x < -1e-9:
                    cp[8 + ia] += -x
                    if i5: cp[2 + ia] += -x
                    for take, orig in self._cancel(s, p, -x):
                        put(s == 'a', take, orig, p, i5)
                        if orig * p >= BIG: cp[14 + ia] += take
            for p in list(self.ch[s].keys()):
                if lo <= p <= hi and p not in m1: self.ch[s].pop(p, None)
            for p, q in m1.items(): self._reconcile(s, p, q)
        if any(big) or any(cp): self.ev.append((t, *big, *cp))


class Own:
    """한 종목 — 원문에서 스스로 읽는 1초 표(받은 때 기준)"""
    F32 = ('P', 'H', 'Lo', 'V', 'tb', 'ts', 'tbL', 'tsL', 'swb', 'sws', 'bp1', 'ap1', 'TA', 'TB', 'ofi1', 'ofi5')

    def __init__(self):
        for k in self.F32: setattr(self, k, np.zeros(L, np.float32))
        for k in ('P', 'H', 'Lo', 'bp1', 'ap1', 'TA', 'TB'): getattr(self, k)[:] = np.nan
        self.nb = np.zeros(L, np.uint16); self.ns = np.zeros(L, np.uint16)
        self.BQ = np.zeros((L, 10), np.float32); self.AQ = np.zeros((L, 10), np.float32)
        self.hc = np.full(L, -1, np.int8); self.age = np.full(L, -1, np.int16)
        self.EV = np.zeros((L, NE), np.float32)
        self.fl = np.full(L, -1, np.int16); self.f = np.full(L, -1, np.int16); self.tr = np.full(L, -1, np.int16)
        self.lv = {}; self.b = None; self.hcur = -1; self.tot = (np.nan, np.nan); self.last = np.nan
        self.sw = None; self.n_t = 0; self.n_b = 0
        self._zero()

    def _zero(self):
        self.a_hi = self.a_lo = None; self.a_v = self.a_tb = self.a_ts = self.a_tbL = self.a_tsL = self.a_swb = self.a_sws = self.a_o1 = self.a_o5 = 0.0; self.a_nb = self.a_ns = 0

    def _close_sweep(self):
        w = self.sw; self.sw = None
        if w is None: return
        _ms, cls, q, amt = w
        if cls == '1':
            if amt >= BIG: self.a_tbL += q
            if q > self.a_swb: self.a_swb = q
        elif cls == '5':
            if amt >= BIG: self.a_tsL += q
            if q > self.a_sws: self.a_sws = q

    def trade(self, ms, px, v, cls):
        self.n_t += 1; self.last = px; self.a_v += v
        self.a_hi = px if self.a_hi is None else max(self.a_hi, px); self.a_lo = px if self.a_lo is None else min(self.a_lo, px)
        if cls == '1': self.a_tb += v; self.a_nb += 1
        elif cls == '5': self.a_ts += v; self.a_ns += 1
        w = self.sw
        if w is not None and w[1] == cls and ms - w[0] <= SWEEP_MS: w[0] = ms; w[2] += v; w[3] += v * px
        else:
            self._close_sweep(); self.sw = [ms, cls, v, v * px]

    def book(self, full, toks, hcls, ta, tb):
        self.n_b += 1
        if full: self.lv = {}
        lv = self.lv
        for tok in toks:
            try: kk, pp, qq = tok.split(':'); lv[kk] = (float(pp), float(qq))
            except ValueError: continue
        bp = [0.0] * 10; bq = [0.0] * 10; ap = [0.0] * 10; aq = [0.0] * 10
        for i in range(10):
            x = lv.get(f'a{i + 1}')
            if x: ap[i], aq[i] = x
            x = lv.get(f'b{i + 1}')
            if x: bp[i], bq[i] = x
        o = self.b
        if o is not None:
            obp, obq, oap, oaq = o
            for i in range(5):
                e = 0.0
                if bp[i] > 0 and obp[i] > 0:
                    e += bq[i] if bp[i] > obp[i] else (bq[i] - obq[i]) if bp[i] == obp[i] else -obq[i]
                if ap[i] > 0 and oap[i] > 0:
                    e -= aq[i] if ap[i] < oap[i] else (aq[i] - oaq[i]) if ap[i] == oap[i] else -oaq[i]
                if i == 0: self.a_o1 += e
                self.a_o5 += e
        self.b = (bp, bq, ap, aq)
        h = HC.get(hcls)
        if h is None: h = HC[hcls] = len(HC)
        self.hcur = h
        try: self.tot = (float(ta), float(tb))
        except ValueError: pass

    def sample(self, i):
        self._close_sweep()
        if self.a_hi is not None: self.H[i] = self.a_hi; self.Lo[i] = self.a_lo
        else: self.H[i] = self.Lo[i] = self.last
        self.P[i] = self.last
        self.V[i] = self.a_v; self.tb[i] = self.a_tb; self.ts[i] = self.a_ts; self.nb[i] = min(self.a_nb, 65535); self.ns[i] = min(self.a_ns, 65535)
        self.tbL[i] = self.a_tbL; self.tsL[i] = self.a_tsL; self.swb[i] = self.a_swb; self.sws[i] = self.a_sws
        self.ofi1[i] = self.a_o1; self.ofi5[i] = self.a_o5
        b = self.b
        if b is not None:
            if b[0][0] > 0: self.bp1[i] = b[0][0]
            if b[2][0] > 0: self.ap1[i] = b[2][0]
            self.BQ[i] = b[1]; self.AQ[i] = b[3]; self.hc[i] = self.hcur; self.TA[i], self.TB[i] = self.tot
        self._zero()


def new_board(rt, clk, adv, want, own, cur):
    """flowhit.new_board 와 같은 판(모든 종목 새 기본 '전체') — 사건이 붙을 때마다 300초 창(판 fl)과 1초 표(EV, 그 초 = 판이 안 초)에 함께 넣음"""
    XB = rt.XRBoard(clock=lambda: clk[0]); XB.boot()
    if not XB.ok: raise RuntimeError(XB.why)
    rt.XB = XB; rt.XS['xs'] = {}; XB.want = want; XB.adv = {c: {'adv': a} for c, a in (adv or {}).items() if a}
    wins = {}; orig = XB._new

    def _new(c):
        orig(c); w = wins[c] = FH.Win(); S_ = XB.st[c]
        o = own.get(c)
        if o is None: o = own[c] = Own()

        def sink(e, w=w, o=o):
            w.add(e)
            i = cur[0] - T0
            if 0 <= i < L: o.EV[i] += e[1:1 + NE]
        S_.ev = FH.Tap(sink); S_.tr = FE.TrWin(S_.tr)
    XB._new = _new
    return XB, wins


def replay(rt, groups, adv, codes=None, check=0):
    """하루 → 종목마다 Own(1초 표) · 메타"""
    XA.Stock = Stock2
    own = {}; clk = [0.0]; cur = [T0]; want = set(codes) if codes else vph.Any()
    XB, wins = new_board(rt, clk, adv, want, own, cur); W = XB.XA.W
    n = {'T': 0, 'A': 0, 'F': 0}; chk = {'n': 0, 'bad_fl': 0, 'bad_f': 0, 'bad_tr': 0, 'ex': []}
    resets = []; reset_s = []; qual = {}

    def keep_q():
        for c, S_ in XB.st.items():
            q = S_.q; o = qual.setdefault(c, {'tv': 0.0, 'av': 0.0, 'rs': 0})
            o['tv'] += q['trade_vol']; o['av'] += q['acml_vol']; o['rs'] += q['resync']

    def sample(s):
        i = s - T0; clk[0] = s + 1.0
        for c in list(XB.st):
            S_ = XB.st[c]; o = own[c]
            try: XB.drain(c)
            except Exception as e: XB.on_err(e); continue
            if S_.lv is None or S_.t is None: continue
            o.age[i] = min(max(s - S_.t, 0), 32000)
            try: fv = FE.f_now(rt, XB, c, S_)
            except Exception: fv = None
            if s - S_.t > FH.STALE: continue
            v = wins[c].val(S_.t, W); tv = S_.tr.val(S_.t, W)
            if v is not None: o.fl[i] = int(round(round(float(v), 3) * 1000))
            if fv is not None: o.f[i] = int(round(round(float(fv), 3) * 1000))
            if tv is not None: o.tr[i] = int(round(round(float(tv), 3) * 1000))
            if check and i % check == 0 and S_.hcls == '0':
                x = XB.one(c); chk['n'] += 1
                g = lambda k: None if x is None or x.get(k) is None else int(round(x[k] * 1000))
                b1 = g('fl') != (None if v is None else int(o.fl[i])); b2 = g('f') != (None if fv is None else int(o.f[i])); b3 = g('tr') != (None if tv is None else int(o.tr[i]))
                chk['bad_fl'] += b1; chk['bad_f'] += b2; chk['bad_tr'] += b3
                if (b1 or b2 or b3) and len(chk['ex']) < 8: chk['ex'].append([c, FH.hm(s), int(o.fl[i]), g('fl'), int(o.f[i]), g('f'), int(o.tr[i]), g('tr')])
        for o in own.values(): o.sample(i)

    nxt = T0; done = False
    for gi, (first, job, ps) in enumerate(groups):
        cut = groups[gi + 1][0] if gi + 1 < len(groups) else None
        if gi > 0:
            keep_q(); XB, wins = new_board(rt, clk, adv, want, own, cur); resets.append(FH.hm(first // 1000)); reset_s.append(first // 1000)
            for o in own.values(): o.b = None; o.lv = {}                      # 새 작업의 첫 호가는 전부(F) — 앞 작업 호가와 견줘 불균형을 내지 않게
        for p in ps:
            try:
                with gzip.open(p, 'rt', encoding='utf-8', errors='replace') as f:
                    for line in f:
                        a2 = line.split(',', 2)
                        if len(a2) < 3 or not a2[1].isdigit(): continue
                        ms = int(a2[1])
                        if cut is not None and ms >= cut: break
                        while nxt < T1 and (nxt + 1) * 1000 <= ms: cur[0] = nxt; sample(nxt); nxt += 1
                        cur[0] = nxt
                        if ms >= (T1 + 2) * 1000: done = True; break
                        pre = ms < T0 * 1000                                   # 08:00 전 줄 — 판과 호가 상태에는 넣고(맞힘 점수 작업과 같게) 1초 표의 체결·불균형에는 안 넣음
                        k = line[:2]
                        if k == 'T,':
                            fx = line.rstrip('\n').split(',')
                            if len(fx) < 8: continue
                            c = fx[2]
                            if codes and c not in want: continue
                            r = [''] * 47; r[0], r[1], r[2], r[12], r[13], r[21] = c, fx[3], fx[4], fx[5], fx[6], fx[7]
                            clk[0] = ms / 1000.0; XB.on('H0UNCNT0', r); n['T'] += 1
                            o = own.get(c)
                            if o is None: o = own[c] = Own()
                            try:
                                px_, vq_ = float(fx[4]), float(fx[5])
                                if px_ > 0 and vq_ > 0 and not pre: o.trade(ms, px_, vq_, fx[7].strip())
                            except (ValueError, IndexError): pass
                        elif k in ('F,', 'A,'):
                            fx = line.rstrip('\n').split(',', 8)
                            if len(fx) < 8: continue
                            c = fx[2]
                            if codes and c not in want: continue
                            o = own.get(c)
                            if o is None: o = own[c] = Own()
                            if k == 'A,' and not o.lv: continue
                            o.book(k == 'F,', fx[8].split(';') if len(fx) > 8 and fx[8] else [], fx[4].strip(), fx[6], fx[7])
                            if pre: o.a_o1 = o.a_o5 = 0.0
                            lv = o.lv
                            r = [''] * 60; r[0], r[1], r[2], r[53], r[43], r[44] = c, fx[3], fx[4], fx[5], fx[6], fx[7]
                            for i in range(10):
                                aa = lv.get(f'a{i + 1}') or (0.0, 0.0); bb = lv.get(f'b{i + 1}') or (0.0, 0.0)
                                r[3 + i], r[23 + i], r[13 + i], r[33 + i] = aa[0], aa[1], bb[0], bb[1]
                            clk[0] = ms / 1000.0; XB.on('H0UNASP0', r); n[k[0]] += 1
            except (EOFError, OSError) as e: log('  파일 끝이 잘림(읽은 데까지)', os.path.basename(p), type(e).__name__)
            if done: break
        if done: break
    while nxt < T1: cur[0] = nxt; sample(nxt); nxt += 1
    keep_q()
    for o in qual.values(): o['ok'] = round(o['tv'] / o['av'], 4) if o['av'] > 0 else None
    return own, {'n': n, 'check': chk, 'resets': resets, 'reset_s': reset_s, 'qual': qual, 'err': XB.err, 'hc': dict(HC)}


# ───────────────────────── 선물(코스피200 근월물) ─────────────────────────
FUT_AI = {'ap': 2, 'bp': 7, 'aq': 22, 'bq': 27}      # watch/rt.py FutBoard.AI 와 같은 자리(호가 5단계)
FUT_CI = (5, 9)                                       # 체결: 현재가·체결량


def fut_panel(fx_dir, day):
    """그날 낮 선물 원문 → 코스피200 선물 근월물 1초 표(없으면 None). 작업이 겹치는 때 같은 체결 줄은 하나만(원문에 누적 거래량이 있어 같은 줄 = 같은 체결)"""
    files = sorted(p for h in range(8, 16) for p in glob.glob(os.path.join(fx_dir, f'fx_{day}_*_{h:02d}.csv.gz')))
    if not files: return None, {'files': 0}
    rows = []; seen = set(); cnt = {}; real_n = {}
    for fi, p in enumerate(files):
        b_ = os.path.basename(p); real = b_.count('_') >= 3 and b_.split('_')[2].startswith('r')     # 작업 이름이 r 로 시작 = 실전 접속 기록(xray/flowfut.load 와 같은 규칙)
        try:
            with gzip.open(p, 'rt', encoding='utf-8', errors='replace') as f:
                for k, line in enumerate(f):
                    a = line.rstrip('\n').split(',', 2)
                    if len(a) < 3 or a[1] not in ('H0IFASP0', 'H0IFCNT0'): continue
                    try: ms = int(a[0])
                    except ValueError: continue
                    raw = a[2]; j = raw.find('^'); c = raw[:j] if j > 0 else raw
                    if not c.startswith('A01'): continue                     # 코스피200 선물(미니 A05 는 뺌)
                    if a[1] == 'H0IFCNT0':
                        if (real, raw) in seen: continue
                        seen.add((real, raw)); cnt[c] = cnt.get(c, 0) + 1
                    if real: real_n[c] = real_n.get(c, 0) + 1
                    rows.append((ms, fi, k, a[1], c, raw, real))
        except (EOFError, OSError) as e: log('  선물 파일 끝이 잘림', os.path.basename(p), type(e).__name__)
    if not cnt: return None, {'files': len(files), 'codes': {}}
    code = max(cnt, key=cnt.get)                                             # 체결이 가장 많은 코드 = 근월물
    use_real = real_n.get(code, 0) > 0                                         # 실전·모의 기록을 섞지 않음(같은 호가가 두 번 들어가면 불균형이 어긋남)
    rows = [x[:6] for x in rows if x[4] == code and x[6] == use_real]; rows.sort(key=lambda x: (x[0], x[1], x[2]))
    ks = ('P', 'bp1', 'ap1', 'bq1', 'aq1', 'bq5', 'aq5', 'tb', 'ts', 'ofi1', 'ofi5')
    A = {k: np.zeros(L, np.float32) for k in ks}
    for k in ('P', 'bp1', 'ap1'): A[k][:] = np.nan
    st = {'last': np.nan, 'b': None, 'tb': 0.0, 'ts': 0.0, 'o1': 0.0, 'o5': 0.0, 'dir': 0, 'prev': None}
    nxt = T0; dupb = None; nb = nt = 0

    def sample(i):
        A['P'][i] = st['last']; b = st['b']
        if b is not None:
            if b[0][0] > 0: A['bp1'][i] = b[0][0]
            if b[2][0] > 0: A['ap1'][i] = b[2][0]
            A['bq1'][i] = b[1][0]; A['aq1'][i] = b[3][0]; A['bq5'][i] = sum(b[1]); A['aq5'][i] = sum(b[3])
        A['tb'][i] = st['tb']; A['ts'][i] = st['ts']; A['ofi1'][i] = st['o1']; A['ofi5'][i] = st['o5']
        st['tb'] = st['ts'] = st['o1'] = st['o5'] = 0.0

    for ms, _fi, _k, tr, _c, raw in rows:
        while nxt < T1 and (nxt + 1) * 1000 <= ms: sample(nxt - T0); nxt += 1
        if ms >= T1 * 1000: break
        if ms < T0 * 1000: continue
        r = raw.split('^')
        if tr == 'H0IFASP0':
            if raw == dupb: continue                                         # 두 연결이 같은 호가를 잇달아 적은 것
            dupb = raw
            try:
                ap = [float(r[FUT_AI['ap'] + i] or 0) for i in range(5)]; bp = [float(r[FUT_AI['bp'] + i] or 0) for i in range(5)]
                aq = [float(r[FUT_AI['aq'] + i] or 0) for i in range(5)]; bq = [float(r[FUT_AI['bq'] + i] or 0) for i in range(5)]
            except (ValueError, IndexError): continue
            o = st['b']; nb += 1
            if o is not None:
                obp, obq, oap, oaq = o
                for i in range(5):
                    e = 0.0
                    if bp[i] > 0 and obp[i] > 0: e += bq[i] if bp[i] > obp[i] else (bq[i] - obq[i]) if bp[i] == obp[i] else -obq[i]
                    if ap[i] > 0 and oap[i] > 0: e -= aq[i] if ap[i] < oap[i] else (aq[i] - oaq[i]) if ap[i] == oap[i] else -oaq[i]
                    if i == 0: st['o1'] += e
                    st['o5'] += e
            st['b'] = (bp, bq, ap, aq)
        else:
            try: px = float(r[FUT_CI[0]]); v = float(r[FUT_CI[1]])
            except (ValueError, IndexError): continue
            if px <= 0 or v <= 0: continue
            b = st['b']; d = 0; nt += 1
            if b is not None and b[2][0] > 0 and px >= b[2][0]: d = 1
            elif b is not None and b[0][0] > 0 and px <= b[0][0]: d = -1
            elif st['prev'] is not None: d = 1 if px > st['prev'] else -1 if px < st['prev'] else st['dir']
            if d > 0: st['tb'] += v
            elif d < 0: st['ts'] += v
            st['dir'] = d or st['dir']; st['prev'] = px; st['last'] = px
    while nxt < T1: sample(nxt - T0); nxt += 1
    return A, {'files': len(files), 'code': code, 'codes': cnt, 'real': bool(use_real), 'book': nb, 'trades': nt}


# ───────────────────────── 실행 ─────────────────────────
def run(days, un, fx, out, codes=None, check=0):
    rt = vph.load_rt(); adv = FE.adv_now(); os.makedirs(out, exist_ok=True)
    for day in days:
        paths = sorted(glob.glob(os.path.join(un, f'un_{day}_*.csv.gz'))) if un else []
        groups = vph.job_groups(paths, lambda b: b.split('_')[2])
        if not groups: log(day, '통합 원문 없음 — 확인 불가'); continue
        t0 = time.time(); own, meta = replay(rt, groups, adv, codes, check)
        arr = {}; info = {'day': day, 'T0': T0, 'T1': T1, 'ev': EV_NAMES, 'jobs': len(groups), 'resets': meta['resets'], 'reset_s': [int(x) for x in meta['reset_s']],
                          'lines': meta['n'], 'err': meta['err'], 'check': {k: meta['check'][k] for k in ('n', 'bad_fl', 'bad_f', 'bad_tr')}, 'check_ex': meta['check']['ex'], 'hc': meta['hc'], 'codes': {}}
        for c in sorted(own):
            o = own[c]
            if o.n_t == 0: continue
            for k in Own.F32 + ('nb', 'ns', 'BQ', 'AQ', 'hc', 'age', 'EV', 'fl', 'f', 'tr'): arr[f'{c}_{k}'] = getattr(o, k)
            q_ = meta['qual'].get(c) or {}
            info['codes'][c] = {'trades': o.n_t, 'book': o.n_b, 'ok': q_.get('ok'), 'rs': q_.get('rs'), 'adv': adv.get(c),
                                'n': {k: int((getattr(o, k) >= 0).sum()) for k in ('fl', 'f', 'tr')}}
        if fx:
            A, fm = fut_panel(fx, day); info['fut'] = fm
            if A is not None:
                for k, v in A.items(): arr[f'K200F_{k}'] = v
        np.savez_compressed(os.path.join(out, f'flowlead_{day}.npz'), **arr)
        json.dump(info, open(os.path.join(out, f'flowlead_{day}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        log(day, '종목', len(info['codes']), '· 작업', len(groups), '· 판 새로', meta['resets'], '· 줄', meta['n'], '· 계산 오류', meta['err'], '· 판 값과 대 봄', info['check'], meta['check']['ex'][:3],
            '· 선물', info.get('fut'), f'· {time.time() - t0:.0f}초')
        for c, o in info['codes'].items(): log('   ', c, '체결', o['trades'], '호가', o['book'], '맞춤', o['ok'], '다시 맞춤', o['rs'], '값 있는 초', o['n'])
    return 0


def selftest():
    R_ = []
    def ok(c, m): R_.append(bool(c)); print(('PASS ' if c else 'FAIL ') + m)
    # ① Stock2 = analyze.Stock(앞 11칸) — 무작위 호가·체결 걸음 400번
    rng = np.random.default_rng(11); Orig = XA.Stock if XA.Stock is not Stock2 else Stock2.__mro__[1]
    A_, B_ = Orig('X'), Stock2('X')
    for S_ in (A_, B_): S_.th = 1.0; S_.th_src = 'u'; S_.lvn = 5; S_.pb = {}

    def mk(mid):
        lv = {}
        for i in range(10):
            lv[('a', i + 1)] = (float(mid + 100 * (i + 1)), float(rng.integers(0, 40) * 10)); lv[('b', i + 1)] = (float(mid - 100 * i), float(rng.integers(0, 40) * 10))
        return lv
    mid = 50000; lv0 = mk(mid)
    for S_ in (A_, B_): S_.resync(lv0); S_.lv = lv0
    same = True; nev = 0
    for k in range(400):
        mid += int(rng.integers(-1, 2)) * 100; lv1 = mk(mid); fb, fs = {}, {}
        if rng.random() < 0.5:
            a0 = XA.side(lv0, 'a'); p = min(a0); fb[p] = float(min(a0[p], rng.integers(1, 20) * 10)) if a0[p] > 0 else 0.0
        if rng.random() < 0.5:
            b0 = XA.side(lv0, 'b'); p = max(b0); fs[p] = float(min(b0[p], rng.integers(1, 20) * 10)) if b0[p] > 0 else 0.0
        fb = {p: v for p, v in fb.items() if v > 0}; fs = {p: v for p, v in fs.items() if v > 0}
        for S_ in (A_, B_): S_.step(lv1, dict(fb), dict(fs), 1000 + k); S_.lv = lv1
        lv0 = lv1
    ea = {e[0]: e[1:11] for e in A_.ev}; eb = {e[0]: e[1:11] for e in B_.ev if any(e[1:11])}
    same = ea == eb; nev = len(ea)
    ok(same and nev > 100, f'Stock2 앞 11칸 = analyze.Stock ({nev}걸음에서 사건)')
    ok(A_.pbt == B_.pbt and {p: v for p, v in A_.pb.items()} == {p: v for p, v in B_.pb.items()}, '세력 체결 장부도 같음')
    # ② 갈래 합 = 판 사건: '전체'(기준 1원)에서 5호가 안 매수 힘 ≤ 진입B5 + 취소A5 + 체결A5(미분석 덩어리의 취소·체결은 갈래에만 들어감)
    E = np.array([e[1:] for e in B_.ev]); s_ = E.sum(0)
    ok(s_[8] <= s_[10] + s_[13] + s_[14] + 1e-6 and s_[9] <= s_[11] + s_[12] + s_[15] + 1e-6, f'갈래 합 ≥ 판 사건(5호가 안) {s_[8]:.0f} ≤ {s_[10] + s_[13] + s_[14]:.0f}')
    ok(s_[10] > 0 and s_[11] > 0 and s_[10] <= s_[16] + 1e-6 and s_[11] <= s_[17] + 1e-6 and s_[14] <= s_[20] + 1e-6, '5호가 안 갈래 ≤ 전 단계 갈래')
    # ③ Own — 체결·덩어리·불균형
    o = Own(); o.book(True, ['a1:101:50', 'b1:100:30', 'a2:102:10', 'b2:99:10'], '0', '60', '40'); o.sample(0)
    ok(o.bp1[0] == 100 and o.ap1[0] == 101 and o.BQ[0, 0] == 30 and o.AQ[0, 1] == 10 and o.hc[0] == 0 and o.TA[0] == 60, '호가 스냅')
    o.book(False, ['b1:100:50'], '0', '60', '60'); o.book(False, ['a1:101:20'], '0', '30', '60'); o.trade(1000, 101.0, 30.0, '1'); o.trade(1003, 101.0, 5.0, '1'); o.trade(1020, 100.0, 7.0, '5'); o.sample(1)
    ok(o.V[1] == 42 and o.ofi1[1] == 50 and o.tb[1] == 35 and o.ts[1] == 7 and o.nb[1] == 2 and o.swb[1] == 35 and o.sws[1] == 7 and o.P[1] == 100 and o.H[1] == 101 and o.Lo[1] == 100, f'불균형·체결·덩어리 {o.ofi1[1]} {o.swb[1]}')
    o.book(False, ['b1:101:10', 'b2:100:50'], '0', '30', '70'); o.sample(2)
    ok(o.ofi1[2] == 10 and o.P[2] == 100 and o.H[2] == 100 and o.tb[2] == 0, '매수호가가 올라서면 새 잔량만큼 +')
    o.trade(5000, 100.0, 600000.0, '5'); o.sample(3); ok(o.tsL[3] == 600000 and o.tbL[3] == 0, '5천만 원 넘는 덩어리')
    # ④ 선물 체결 쪽 가리기는 fut_panel 안 — 원문 없이도 돌아가는지만
    A, fm = fut_panel('/nonexistent', '2026-12-17'); ok(A is None and fm['files'] == 0, '선물 원문 없으면 없음')
    ok(len(EV_NAMES) == NE and L == 27600, '칸 수·길이')
    print(f'{sum(R_)}/{len(R_)}')
    return 0 if all(R_) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--days', default=''); ap.add_argument('--un', default=''); ap.add_argument('--fx', default=''); ap.add_argument('--out', default='lead_out')
    ap.add_argument('--codes', default=''); ap.add_argument('--check', type=int, default=0); ap.add_argument('--selftest', action='store_true')
    A = ap.parse_args()
    if A.selftest: return selftest()
    days = [d.strip() for d in A.days.split(',') if d.strip()]
    codes = {c.strip() for c in A.codes.split(',') if c.strip()} or None
    if not days: log('날짜 없음'); return 0
    return run(days, A.un, A.fx, A.out, codes, A.check)


if __name__ == '__main__':
    sys.exit(main())

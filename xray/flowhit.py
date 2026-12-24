#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""관심 100칸 입출강도 맞힘 점수 — 날마다 채점해 쌓음.

2026-12-17 사용자 "X-RAY 세력분석 제거, 임출강도 세력 주문 흐름에 맞힘 점수 % 로 추가, 매일 가장 잘맞았던 분 시 를 기록"
→ 선택: 점수 = 가리는 힘(AUC)을 % 로(50% = 동전 던지기) · 기록 = 그날 가장 잘 맞은 시각 + 시간대(시) + 몇 분 안 · 켜짐 기준 70·80·90% 셋 다.
보는 시간은 1초~3분만(5분·30분 뒤 등락은 계산하지 않는다 — 사용자 규칙 2026-12-13).

  · 2026-12-24 사용자 "바꿔": 판의 입출강도가 최근 30초(5호가 안 모든 주문)로 바뀌어 채점도 그 값(fl30 — watch/rt.py XRBoard.fast)으로. 앞 날(12/14~)도 같은 값으로 다시 채점(칸에 d = 2).
      아래 300초 창 설명은 앞 정의(d 없음 — 2026-12-23 까지 채점한 값, 저장소 기록에 남음)와 연구 코드(xray/floweval·flowlead)가 쓰는 길.
  · 입출강도 = 판(관심 100칸 칸·자세히 창)이 그 초에 보여 준 값 그대로.
      그날 통합 원문(릴리스 rtrec-YYYY-MM 의 un_날짜_*.csv.gz — 2026-12-14부터)을 수집 작업의 입출강도 계산
      (watch/rt.py XRBoard ← xray/analyze.Stock)에 처음부터 다시 넣고, 1초마다(그 초 끝) 판이 안 사건으로 지난 300초 창의
      매수 쪽 ÷ 양쪽(판 XRBoard.one 의 fl 과 같은 식 · 소수 셋째 자리)을 낸다. 사건이 붙을 때마다 따로 받아 두고 300초 창을 밀어 가며 더해서 빠름.
      수집 작업이 토막을 넘길 때(11:58 등)는 실제 판처럼 장부를 새로 시작한다(원문 작업이 바뀌는 때 · xray/vph.py lines 와 같은 자르기).
      세력 기준은 종목별 지금 설정(중계 /xs — 없으면 판 기본 '전체·5호가'). --check 면 몇 초마다 판 계산(XRBoard.one)과 값이 같은지 대 봄.
  · 고점·저점 = 3분 고점·저점(앞선 1초~3분 연구 xray/flowturn.py 와 같은 정의·함수): 그 초의 체결가가 앞뒤 3분 안 최고(최저)이고
      앞·뒤 3분 안에 2틱 이상 되돌림이 있는 곳(같은 값이 이어지면 처음). 체결가 = 통합 체결(KRX+넥스트레이드) 09:00~15:20(종가 동시호가 전).
  · 맞힘 점수(%) = 가리는 힘(AUC × 100): 아무 두 초를 골랐을 때 '뒤 N초 안에 3분 고점이 온 초'의 입출강도(매수 쪽 %)가
      '안 온 초'보다 높을 확률. 50% = 동전 던지기, 100% = 늘 가림, 50% 아래 = 거꾸로. 저점은 매도 쪽(100 − 매수 쪽)으로 같게.
      N = 10초·30초·1분·2분·3분. 채점하는 초 = 09:02:59~15:14:00(앞뒤 3분을 알아야 고점·저점을 정할 수 있음 — flowturn 과 같은 범위).
  · 시간대(09~15시)마다 같은 점수(그 시간대에 그 쪽 고점·저점이 2개 이상일 때만).
  · 켜짐 = 매수 쪽(매도 쪽)이 70·80·90% 이상으로 올라선 초(10%p 넘게 내려가거나 값이 없으면 꺼짐 — xray/flowsec.starts 와 같음).
      켜짐마다 N초 안에 3분 고점(저점)이 온 비율과, 아무 초에서 그럴 비율(우연)을 나란히.
  · 그날 가장 잘 맞은 때: 몇 분 안 = 하루 점수(고점·저점 평균)가 가장 높은 N · 시간대 = 그 N 으로 잰 시간대 점수가 가장 높은 시 ·
      시각 = 3분 안에 맞은 켜짐 가운데 그 고점(저점) 뒤 3분 되돌림이 가장 컸던 켜짐(같으면 높은 기준, 짧은 시간).
결과: docs/watch/data/fh/<종목>.json {code, days: {날짜: {...}}} · index.json. 한국투자·KRX 호출 없음(중계 공개 읽기 /xs·/last 만).

  python xray/flowhit.py --days 2026-12-16 --un <원문 폴더> [--codes a,b] [--check] [--out docs/watch/data/fh]
  python xray/flowhit.py --selftest
"""
import argparse, glob, gzip, heapq, json, os, sys, time
from collections import deque
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p_ in (ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')):
    if p_ not in sys.path: sys.path.insert(0, p_)
import vph                            # noqa: E402  원문 읽기·작업 나누기·중계 읽기·평균 거래대금(날짜별 기록과 같은 것)
vph.load_rt()                         # 수집 작업 모듈을 먼저 환경값과 함께 불러 둠(flowturn → flowstudy 가 rt 를 부름)
import numpy as np                    # noqa: E402
import flowturn as FT                 # noqa: E402  tick · secbars · turning · next_delay — 앞선 1초~3분 연구와 같은 고점·저점

OUT = os.path.join(ROOT, 'docs', 'watch', 'data', 'fh')
T_FROM, T_TO = 9 * 3600, 15 * 3600 + 20 * 60          # 09:00:00 ~ 15:20:00(종가 동시호가 전)
R, K = 180, 2                                          # 3분 고점·저점: 앞뒤 180초 · 2틱 되돌림
HZ = [10, 30, 60, 120, 180]                            # 뒤 N초 안 — 3분까지만
LVLS = [0.7, 0.8, 0.9]
GAP = 0.10
HOURS = list(range(9, 16))
MIN_EP = 2                                             # 시간대 점수: 그 시간대에 그 쪽 고점·저점이 2개 이상일 때만
KEEP = 60                                              # 종목마다 남길 날 수
STALE = 120                                            # 새 호가가 이만큼(초) 없으면 그 초는 값 없음
WARM = 300                                             # 장 시작·판을 새로 시작한 뒤 이만큼(초)은 채점에서 뺌 — 앞 정의는 300초 창이 덜 차 값이 튀었음. 30초 창에서도 앞 정의와 같은 초로 견주려고 그대로 둠(2026-12-17 첫 채점에서 12:00 직후 100% 가 '가장 잘 맞은 시각'으로 뽑힘)


def log(*a): print(*a, flush=True)
def hm(t): t = int(t); return f'{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}'
def pct(x, nd=1): return None if x is None else round(float(x) * 100, nd)


# ───────────────────────── 판과 같은 1초 입출강도 ─────────────────────────
class Win:
    """판 XRBoard.one 의 fl 과 같은 300초 창 — 사건이 '판이 안' 차례로 들어오고, 거래소 초가 (지금 마지막 호가 초 − 300) 이하인 것은 빠짐.
    수량은 주식 수(정수)라 더하고 빼도 어긋나지 않음. 판 식: (b / (b + s)) if (b + s) > 0 else None"""
    def __init__(self): self.h = []; self.b = 0.0; self.s = 0.0; self.n = 0

    def add(self, e):
        b, s = e[9], e[10]
        if b or s: heapq.heappush(self.h, (e[0], self.n, b, s)); self.n += 1; self.b += b; self.s += s

    def val(self, t0, W):
        cut = t0 - W
        while self.h and self.h[0][0] <= cut:
            _, _, b, s = heapq.heappop(self.h); self.b -= b; self.s -= s
        d = self.b + self.s
        return (self.b / d) if d > 0 else None


class Tap(deque):
    """S_.ev 자리에 — 판의 사건 목록과 똑같이 움직이고(popleft·반복 그대로), 붙을 때마다 Win 에도 넣음"""
    def __init__(self, sink): super().__init__(); self.sink = sink
    def append(self, e): super().append(e); self.sink(e)


def new_board(rt, clk, xs, adv, want):
    XB = rt.XRBoard(clock=lambda: clk[0]); XB.boot()
    if not XB.ok: raise RuntimeError(XB.why)
    rt.XB = XB; rt.XS['xs'] = xs or {}; XB.want = want; XB.adv = {c: {'adv': a} for c, a in (adv or {}).items() if a}
    wins = {}; orig = XB._new

    def _new(c):
        orig(c); w = wins[c] = Win(); S_ = XB.st[c]; S_.ev = Tap(w.add)
    XB._new = _new
    return XB, wins


def replay_day(rt, groups, xs, adv, codes=None, check=0, on_sec=None, bar='fl'):
    """그날 원문 → 종목마다 1초 입출강도(09:00:00~15:19:59, 그 초 끝 값)와 체결(거래소 초, 가격, 수량). 작업이 바뀌면 판을 새로
    on_sec(s, XB) — 2026-12-18 xray/fxfill.py(날짜별 추이 다시 계산)가 쓰는 갈고리: 매 초 판을 다 비운 뒤 부름(없으면 예전 그대로)
    bar — 'fl' 앞 정의(300초 창) · 'fl30' 2026-12-24 부터 판에 보이는 빠른 입출(30초)"""
    L = T_TO - T_FROM; fl = {}; trades = {}; book = {}; clk = [0.0]; want = set(codes) if codes else vph.Any()
    XB, wins = new_board(rt, clk, xs, adv, want); XA = XB.XA; nxt = T_FROM; n = {'T': 0, 'A': 0, 'F': 0}; chk = {'n': 0, 'bad': 0, 'ex': []}
    resets = []; reset_s = []; cfg = {}; qual = {}

    def keep_q():
        for c, S_ in XB.st.items():
            q = S_.q; o = qual.setdefault(c, {'tv': 0.0, 'av': 0.0, 'rs': 0})
            o['tv'] += q['trade_vol']; o['av'] += q['acml_vol']; o['rs'] += q['resync']
            if c in XB.cfg: cfg[c] = XB.cfg[c]

    def sample(s):
        clk[0] = s + 1.0
        for c in list(XB.st):
            S_ = XB.st[c]
            try: XB.drain(c)
            except Exception as e: XB.on_err(e); continue
            if S_.lv is None or S_.t is None or s - S_.t > STALE: continue          # 2분 넘게 새 호가가 없으면 값 없음(판 알림 al_snap 과 같은 규칙)
            v = wins[c].val(S_.t, XA.W) if bar == 'fl' else XB.fast(c)[bar]
            if v is None: continue
            v = round(float(v), 3); a = fl.get(c)
            if a is None: a = fl[c] = np.full(L, np.nan)
            a[s - T_FROM] = v
            if check and (s - T_FROM) % check == 0:
                o = XB.one(c); chk['n'] += 1
                if o is None or o.get(bar) != v:
                    chk['bad'] += 1
                    if len(chk['ex']) < 5: chk['ex'].append((c, hm(s), v, None if o is None else o.get(bar)))
        if on_sec is not None: on_sec(s, XB)

    done = False
    for gi, (first, job, ps) in enumerate(groups):
        cut = groups[gi + 1][0] if gi + 1 < len(groups) else None
        if gi > 0:                                                    # 수집 작업이 넘어감 — 실제 판처럼 장부를 새로(1초 값은 이어서 적음)
            keep_q(); XB, wins = new_board(rt, clk, xs, adv, want); book = {}; resets.append(hm(first // 1000)); reset_s.append(first // 1000)
        for p in ps:
            try:
                with gzip.open(p, 'rt', encoding='utf-8', errors='replace') as f:
                    for line in f:
                        a2 = line.split(',', 2)
                        if len(a2) < 3 or not a2[1].isdigit(): continue
                        ms = int(a2[1])
                        if cut is not None and ms >= cut: break
                        while nxt < T_TO and (nxt + 1) * 1000 <= ms: sample(nxt); nxt += 1
                        if ms >= (T_TO + 2) * 1000: done = True; break
                        k = line[:2]
                        if k == 'T,':
                            fx = line.rstrip('\n').split(',')
                            if len(fx) < 8: continue
                            if codes and fx[2] not in want: continue
                            r = [''] * 47; r[0], r[1], r[2], r[12], r[13], r[21] = fx[2], fx[3], fx[4], fx[5], fx[6], fx[7]
                            clk[0] = ms / 1000.0; XB.on('H0UNCNT0', r); n['T'] += 1
                            try:
                                ts_, px_, vq_ = int(fx[3][:2]) * 3600 + int(fx[3][2:4]) * 60 + int(fx[3][4:6]), float(fx[4]), float(fx[5])
                                if px_ > 0 and T_FROM <= ts_ <= T_TO: trades.setdefault(fx[2], []).append((ts_, px_, vq_))
                            except (ValueError, IndexError): pass
                        elif k in ('F,', 'A,'):
                            fx = line.rstrip('\n').split(',', 8)
                            if len(fx) < 8: continue
                            c = fx[2]
                            if codes and c not in want: continue
                            if k == 'F,': lv = book[c] = {}
                            else:
                                lv = book.get(c)
                                if lv is None: continue
                            for tok in (fx[8].split(';') if len(fx) > 8 and fx[8] else []):
                                try: kk, pp, qq = tok.split(':')
                                except ValueError: continue
                                lv[kk] = (pp, qq)
                            r = [''] * 60; r[0], r[1], r[2], r[53], r[43], r[44] = c, fx[3], fx[4], fx[5], fx[6], fx[7]
                            for i in range(10):
                                aa = lv.get(f'a{i + 1}') or ('0', '0'); bb = lv.get(f'b{i + 1}') or ('0', '0')
                                r[3 + i], r[23 + i], r[13 + i], r[33 + i] = aa[0], aa[1], bb[0], bb[1]
                            clk[0] = ms / 1000.0; XB.on('H0UNASP0', r); n[k[0]] += 1
            except (EOFError, OSError) as e: log('  파일 끝이 잘림(읽은 데까지)', os.path.basename(p), type(e).__name__)
            if done: break
        if done: break
    while nxt < T_TO: sample(nxt); nxt += 1
    keep_q()
    for o in qual.values(): o['ok'] = round(o['tv'] / o['av'], 3) if o['av'] > 0 else None
    return fl, trades, {'n': n, 'check': chk, 'resets': resets, 'reset_s': reset_s, 'cfg': cfg, 'qual': qual, 'err': XB.err}


# ───────────────────────── 채점 ─────────────────────────
def auc(x, y):
    """가리는 힘 — y=1 인 초의 x 가 y=0 인 초의 x 보다 클 확률(같으면 반). 양쪽이 다 있어야"""
    y = np.asarray(y, bool); n1 = int(y.sum()); n0 = len(y) - n1
    if n1 == 0 or n0 == 0: return None
    u, inv, cnt = np.unique(np.asarray(x, float), return_inverse=True, return_counts=True)
    cum = np.cumsum(cnt); rk = ((cum - cnt + 1) + cum) / 2.0
    r = rk[inv]
    return float((r[y].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def starts(x, lvl, gap=GAP):
    """lvl 이상으로 켜진 칸들 — 값이 없거나(NaN) lvl-gap 아래로 내려가면 꺼짐(xray/flowsec.starts 와 같음)"""
    out, on = [], False
    for i, v in enumerate(x.tolist()):
        if v != v: on = False; continue
        if not on and v >= lvl - 1e-9: out.append(i); on = True
        elif on and v < lvl - gap: on = False
    return out


def n_ep(idx, d, H, y):
    """y(=뒤 H초 안에 고점·저점) 인 초들이 가리키는 서로 다른 고점·저점 수"""
    if not y.any(): return 0
    return int(len(np.unique(idx[y] + d[idx][y])))


def score(f, trades, warm=None):
    """한 종목 하루 — f: 1초 입출강도(매수 쪽 0~1, 없으면 NaN, 길이 L) · trades: (거래소 초, 가격, 수량) · warm: 뺄 구간 [(시작 초, 끝 초)]
    (장 시작·판을 새로 시작한 뒤 WARM 초 — 300초 창이 덜 차 값이 튐). 채점할 수 없으면 None"""
    L = T_TO - T_FROM
    if f is None or not trades: return None
    f = np.array(f, dtype=float, copy=True)
    for s0, s1 in [(T_FROM, T_FROM + WARM)] + list(warm or []):
        i0, i1 = max(0, int(s0) - T_FROM), min(L, int(s1) - T_FROM)
        if i1 > i0: f[i0:i1] = np.nan
    H, Lo, P = FT.secbars(trades, T_FROM, L)
    if np.isnan(P).all(): return None
    hs, ls = FT.turning(H, Lo, R, K)
    dh, dl = FT.next_delay(hs, L), FT.next_delay(ls, L)
    a, b = R - 1, L - R - max(HZ)
    idx = np.arange(a, b); x = f[a:b]; m = ~np.isnan(x)
    if m.sum() < 600: return None
    idx_m, xb, xs_ = idx[m], x[m], 1.0 - x[m]
    out = {'n': int(m.sum()), 'cov': pct(m.mean()), 'span': [hm(T_FROM + a), hm(T_FROM + b - 1)],
           'tp': [int(sum(1 for t in hs if a <= t < b + max(HZ))), int(sum(1 for t in ls if a <= t < b + max(HZ)))],
           'auc': {'hi': [], 'lo': [], 'both': []}, 'base': {'hi': [], 'lo': []}, 'hour': {}, 'lvl': {}}
    for Hn in HZ:
        yh, yl = dh[idx_m] <= Hn, dl[idx_m] <= Hn
        ah, al = auc(xb, yh), auc(xs_, yl)
        out['auc']['hi'].append(pct(ah)); out['auc']['lo'].append(pct(al))
        out['auc']['both'].append(pct((ah + al) / 2) if ah is not None and al is not None else pct(ah if al is None else al))
        out['base']['hi'].append(pct(yh.mean())); out['base']['lo'].append(pct(yl.mean()))
    hr = (T_FROM + idx_m) // 3600
    for h in HOURS:
        sel = hr == h
        if sel.sum() < 300: continue
        row = {'n': int(sel.sum()), 'both': [], 'ep': []}
        for Hn in HZ:
            yh, yl = dh[idx_m[sel]] <= Hn, dl[idx_m[sel]] <= Hn
            eh, el = n_ep(idx_m[sel], dh, Hn, yh), n_ep(idx_m[sel], dl, Hn, yl)
            ah = auc(xb[sel], yh) if eh >= MIN_EP else None
            al = auc(xs_[sel], yl) if el >= MIN_EP else None
            row['both'].append(pct((ah + al) / 2) if ah is not None and al is not None else None); row['ep'].append([eh, el])
        out['hour'][str(h)] = row
    for lvl in LVLS:
        row = {}
        for side, xx, d in (('b', f, dh), ('s', 1.0 - f, dl)):
            st = np.array([i for i in starts(xx, lvl) if a <= i < b], dtype=int)
            row[side] = {'n': int(len(st)), 'hit': [pct((d[st] <= Hn).mean()) if len(st) else None for Hn in HZ]}
        out['lvl'][str(int(round(lvl * 100)))] = row
    # 그날 가장 잘 맞은 시각 — 3분 고점(저점) 가운데 그 앞 1초~3분 입출강도 최고(매도 쪽은 최저)가 그날 값 중 가장 위쪽(상위 %가 가장 작은) 때.
    #   (2026-12-17 판 값이 대개 40~60% 안이라 70·80·90% 켜짐은 하루 거의 0번 — 켜짐에 기대지 않고 연구 목표 '가장 높은 수치가 고점에'와 같은 뜻으로)
    #   같으면 고점 뒤 3분 되돌림(고점 뒤 하락·저점 뒤 상승)이 큰 것. 상위 % = 그날 채점한 초 가운데 그 값 이상(매도 쪽은 그 값 이하)인 초의 비율.
    srt_b = np.sort(xb); cands = []
    for side, tps, own in (('b', hs, f), ('s', ls, 1.0 - f)):
        srt = srt_b if side == 'b' else np.sort(xs_)
        for j in tps:
            if not (a <= j < b + max(HZ)) or j - 180 < 0: continue
            seg = own[j - 180:j]                                          # 1초~3분 앞(고점·저점 그 초는 뺌)
            if not np.isfinite(seg).any(): continue
            k = len(seg) - 1 - int(np.nanargmax(seg[::-1])); v = float(seg[k]); ago = 180 - k
            top = float((len(srt) - np.searchsorted(srt, v - 1e-12, 'left')) / len(srt) * 100)
            aft = slice(j + 1, min(L, j + R + 1))
            if side == 'b':
                if not np.isfinite(H[j]) or not np.isfinite(Lo[aft]).any(): continue
                px = float(H[j]); mv = float(H[j] - np.nanmin(Lo[aft]))
            else:
                if not np.isfinite(Lo[j]) or not np.isfinite(H[aft]).any(): continue
                px = float(Lo[j]); mv = float(np.nanmax(H[aft]) - Lo[j])
            lv_ = max([int(round(l_ * 100)) for l_ in LVLS if v >= l_ - 1e-9], default=None)
            cands.append(((round(top, 4), -round(mv / px, 6)), {'t': hm(T_FROM + j - ago), 'side': side, 'v': pct(v), 'top': round(top, 2), 'ago': ago, 'lvl': lv_,
                                                               'tp': hm(T_FROM + j), 'px': px, 'ret': round(mv / px * 100, 2), 'tk': int(round(mv / FT.tick(px)))}))
    cands.sort(key=lambda z: z[0]); out['top'] = [o for _, o in cands[:3]]
    best = out['top'][0] if out['top'] else None
    out['dist'] = [pct(v_) for v_ in np.percentile(xb, [1, 5, 25, 50, 75, 95, 99])]
    bh = [(v, i) for i, v in enumerate(out['auc']['both']) if v is not None]
    hz_i = max(bh)[1] if bh else None
    hb = [(r_['both'][hz_i], int(h)) for h, r_ in out['hour'].items() if hz_i is not None and r_['both'][hz_i] is not None]
    out['best'] = {'hz': None if hz_i is None else HZ[hz_i], 'hz_v': None if hz_i is None else out['auc']['both'][hz_i],
                   'hour': max(hb)[1] if hb else None, 'hour_v': max(hb)[0] if hb else None, 'moment': best}
    return out


# ───────────────────────── 저장 ─────────────────────────
class Store:
    def __init__(self, out=OUT): self.out = out; self.files = {}; self.changed = set()

    def code(self, c):
        if c not in self.files:
            try: j = json.load(open(os.path.join(self.out, f'{c}.json'), encoding='utf-8'))
            except Exception: j = None
            self.files[c] = j if isinstance(j, dict) and isinstance(j.get('days'), dict) else {'code': c, 'days': {}}
        return self.files[c]

    def put(self, c, day, ent):
        f = self.code(c)
        if f['days'].get(day) == ent: return 'same'
        f['days'][day] = ent; self.changed.add(c); return 'put'

    def save(self):
        os.makedirs(self.out, exist_ok=True); idx = {}
        for p in glob.glob(os.path.join(self.out, '*.json')):
            c = os.path.basename(p)[:-5]
            if c != 'index': self.code(c)
        for c, f in self.files.items():
            for d in sorted(f['days'])[:-KEEP]: f['days'].pop(d, None); self.changed.add(c)
            if not f['days']: continue
            idx[c] = sorted(f['days'])
            if c in self.changed: json.dump(f, open(os.path.join(self.out, f'{c}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        new = {'days': sorted({d for v in idx.values() for d in v}), 'codes': dict(sorted(idx.items())), 'hz': HZ, 'lvls': [int(round(x * 100)) for x in LVLS]}
        try: old = json.load(open(os.path.join(self.out, 'index.json'), encoding='utf-8'))
        except Exception: old = {}
        if self.changed or {k: old.get(k) for k in new} != new:
            new['asof'] = datetime.now(vph.KST).strftime('%Y-%m-%d %H:%M:%S')
            json.dump(new, open(os.path.join(self.out, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        return len(self.changed), new['days']


def settings():
    """종목별 세력 기준(중계 /xs)과 평균 거래대금(중계 지금 값 → 날짜별 기록 목록 adv) — xray/vph.py replay 와 같은 곳"""
    xs = (vph.get(f'/xs?ch={vph.CH}').get('xs')) or {}
    q = vph.get(f'/last?ch={vph.CH}').get('q') or {}
    adv = {c: v for c, v in ((((q.get('st') or {}).get('xb') or {}).get('advv')) or {}).items() if v}
    adv.update({c: v.get('adv') for c, v in (q.get('xf') or {}).items() if isinstance(v, dict) and v.get('adv')})
    for c, (v, _d) in vph.Store(vph.OUT).adv.items():
        if not adv.get(c): adv[c] = float(v)
    return xs, adv


def run(days, un, out, codes=None, check=0):
    rt = vph.load_rt(); xs, adv = settings(); st = Store(out)
    log('세력 기준', xs, '· 평균 거래대금 아는 종목', sum(1 for v in adv.values() if v))
    for day in days:
        paths = sorted(glob.glob(os.path.join(un, f'un_{day}_*.csv.gz'))) if un else []
        groups = vph.job_groups(paths, lambda b: b.split('_')[2])
        if not groups: log(day, '통합 원문 없음 — 채점 못 함(확인 불가)'); continue
        t0 = time.time(); fl, trades, meta = replay_day(rt, groups, xs, adv, codes, check, bar='fl30')
        log(day, '원문', len(paths), '· 작업', len(groups), '· 판 새로', meta['resets'], '· 줄', meta['n'], '· 계산 오류', meta['err'], f'· {time.time() - t0:.0f}초')
        if check: log('  판 계산과 대 봄', meta['check']['n'], '번 · 다름', meta['check']['bad'], meta['check']['ex'])
        nn = {}
        for c in sorted(set(fl) | set(trades)):
            if codes and c not in codes: continue
            wm = [(r_, r_ + WARM) for r_ in meta['reset_s']]
            s = score(fl.get(c), trades.get(c), wm)
            if s is None: log('  ', c, '채점 못 함(값·체결 부족)'); continue
            q_ = meta['qual'].get(c) or {}
            s.update(at=datetime.now(vph.KST).strftime('%Y-%m-%d %H:%M'), d=rt.XF_DEF, set=meta['cfg'].get(c), warm=[f'{hm(a_)}~{hm(b_)}' for a_, b_ in [(T_FROM, T_FROM + WARM)] + wm], q={'ok': q_.get('ok'), 'rs': q_.get('rs'), 'jobs': len(groups), 'new': meta['resets']},
                     chk=None if not check else {'n': meta['check']['n'], 'bad': meta['check']['bad']})
            r_ = st.put(c, day, s); nn[r_] = nn.get(r_, 0) + 1
            b_ = s['best']; m_ = b_.get('moment') or {}
            log('  ', c, '고점·저점', s['tp'], '· 점수(둘 평균)', dict(zip(HZ, s['auc']['both'])), '· 가장 잘 맞은 몇 분 안', b_['hz'], b_['hz_v'], '· 시간대', b_['hour'], b_['hour_v'],
                '· 시각', m_.get('t'), m_.get('side'), m_.get('lvl'), m_.get('d'), m_.get('ret'))
        log(day, '저장', nn)
    n, alld = st.save(); log('바뀐 종목', n, '· 채점된 날', alld)
    return 0


# ───────────────────────── 시험 ─────────────────────────
def selftest():
    R_ = []
    def ok(c, m): R_.append(bool(c)); print(('PASS ' if c else 'FAIL ') + m)
    ok(auc([1, 2, 3, 4], [0, 0, 1, 1]) == 1.0 and auc([4, 3, 2, 1], [0, 0, 1, 1]) == 0.0, 'AUC 끝값')
    ok(auc([1, 1, 1, 1], [0, 1, 0, 1]) == 0.5 and auc([1, 2], [1, 1]) is None, 'AUC 같은 값·한쪽만')
    ok(abs(auc([0.1, 0.4, 0.35, 0.8], [0, 0, 1, 1]) - 0.75) < 1e-12, 'AUC 0.75(교과서 예)')
    rng = np.random.default_rng(7); xx = rng.random(500); yy = rng.random(500) < 0.3
    brute = np.mean([(1.0 if xi > xj else 0.5 if xi == xj else 0.0) for xi in xx[yy] for xj in xx[~yy]])
    ok(abs(auc(xx, yy) - brute) < 1e-12, 'AUC = 짝 비교(무작위 500)')
    xq = np.round(xx, 1); brute = np.mean([(1.0 if xi > xj else 0.5 if xi == xj else 0.0) for xi in xq[yy] for xj in xq[~yy]])
    ok(abs(auc(xq, yy) - brute) < 1e-12, 'AUC 같은 값 많을 때 = 짝 비교')
    ok(starts(np.array([0.5, 0.71, 0.75, 0.65, 0.72, 0.55, 0.7, np.nan, 0.9]), 0.7) == [1, 6, 8], '켜짐(10%p 내려가야 꺼짐·NaN 꺼짐)')
    w = Win(); ev = []
    for i in range(300):
        t = int(rng.integers(0, 2000)); b = float(rng.integers(0, 5)) * 100; s = float(rng.integers(0, 5)) * 100
        e = (t, 0, 0, 0, 0, 0, 0, 0, 0, b, s); ev.append(e); w.add(e)
    allok = True
    for t0 in sorted(rng.integers(0, 2600, 40)):
        sm = [0.0, 0.0]
        for e in ev:
            if e[0] > t0 - 300: sm[0] += e[9]; sm[1] += e[10]
        exp = (sm[0] / (sm[0] + sm[1])) if sm[0] + sm[1] > 0 else None
        got = w.val(int(t0), 300)
        allok &= (exp is None and got is None) or (exp is not None and got is not None and abs(exp - got) < 1e-12)
    ok(allok, '300초 창(밀어 가며 더하기) = 판 식(그때마다 다 더하기)')
    w2 = Win(); w2.add((100, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)); ok(w2.val(100, 300) is None and not w2.h, '빈 사건은 안 넣음')
    tp = Tap(lambda e: ev.append(('tap', e))); n0 = len(ev); tp.append((1,)); tp.append((2,)); tp.popleft()
    ok(list(tp) == [(2,)] and len(ev) == n0 + 2, 'Tap: 판 목록 그대로 + 따로 받음')
    # 채점 — 가짜 하루: 30분마다 3분 고점 하나, 고점 앞 60초 동안 매수 쪽 90%, 그 밖 50% → 고점 점수 높고 켜짐이 맞음
    L = T_TO - T_FROM; tr = []; f = np.full(L, 0.5); base = 50000.0
    for i in range(0, L):
        k_ = i % 1800; px = base + (min(k_, 900) - max(0, k_ - 900)) // 30 * 50      # 15분 오르고 15분 내림 — 900초에 고점(되돌림 큼)
        tr.append((T_FROM + i, px, 1.0))
        if 840 <= k_ < 900: f[i] = 0.9
    s = score(f, tr)
    ok(s is not None and s['tp'][0] >= 10, f"가짜 하루 고점 {s and s['tp']}")
    ok(s['auc']['hi'][-1] > 60 and s['auc']['hi'][2] > s['auc']['hi'][-1] - 50, f"고점 점수 {s['auc']['hi']}")
    ok(s['lvl']['90']['b']['n'] >= 10 and s['lvl']['90']['b']['hit'][2] == 100.0, f"90% 켜짐 1분 안 맞힘 {s['lvl']['90']['b']}")
    m_ = s['best']['moment']
    ok(m_ and m_['side'] == 'b' and m_['v'] == 90.0 and m_['lvl'] == 90 and m_['ago'] == 1 and 3.0 < m_['top'] < 3.4 and m_['ret'] > 0, f'가장 잘 맞은 시각 {m_}')
    ok(len(s['top']) == 3 and s['dist'][3] == 50.0, f"다음 후보·값 분포 {s['top'][1:]} {s['dist']}")
    ok(s['best']['hz'] in HZ and s['best']['hour'] in HOURS, f"가장 잘 맞은 몇 분 안·시간대 {s['best']['hz']} {s['best']['hour']}")
    ok(score(np.full(L, np.nan), tr) is None, '입출강도 값이 없으면 채점 안 함')
    f2 = f.copy(); r0 = 3 * 3600 + 840 - 60; f2[r0:r0 + 60] = 1.0                 # 판을 새로 시작한 12:13 직후 100% — 12:15 고점 앞
    s2 = score(f2, tr); s3 = score(f2, tr, [(T_FROM + r0, T_FROM + r0 + WARM)])
    ok(s2['best']['moment']['v'] == 100.0 and s3['best']['moment']['v'] == 90.0 and s3['n'] == s['n'] - WARM, f"판을 새로 시작한 뒤 5분은 뺌 {s2['best']['moment']['t']} → {s3['best']['moment']['t']}")
    f3 = f.copy(); f3[0:WARM] = 1.0; ok(score(f3, tr)['best']['moment']['v'] == 90.0, '장 시작 뒤 5분도 뺌')
    import tempfile
    d = tempfile.mkdtemp(); st = Store(d); ok(st.put('X', '2026-12-16', s) == 'put' and st.put('X', '2026-12-16', s) == 'same', '저장·같으면 그대로')
    n, days = st.save(); idx = json.load(open(os.path.join(d, 'index.json')))
    ok(n == 1 and idx['codes'] == {'X': ['2026-12-16']} and idx['hz'] == HZ and os.path.exists(os.path.join(d, 'X.json')), f'파일·목록 {idx}')
    print(f'{sum(R_)}/{len(R_)}')
    return 0 if all(R_) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--days', default=''); ap.add_argument('--un', default=''); ap.add_argument('--out', default=OUT)
    ap.add_argument('--codes', default=''); ap.add_argument('--check', type=int, default=0, help='N초마다 판 계산(XRBoard.one)과 값이 같은지 대 봄(0 = 안 함)')
    ap.add_argument('--selftest', action='store_true')
    A = ap.parse_args()
    if A.selftest: return selftest()
    days = [d.strip() for d in A.days.split(',') if d.strip()]
    codes = {c.strip() for c in A.codes.split(',') if c.strip()} or None
    if not days: log('날짜 없음'); return 0
    return run(days, A.un, A.out, codes, A.check)


if __name__ == '__main__':
    sys.exit(main())

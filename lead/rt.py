# -*- coding: utf-8 -*-
"""태양·그림자 실시간 (2026-12-07 사용자 요청)

코스피 지수 · 태양 묶음(먼저 움직이는 종목) · 그림자 묶음(늦게 따라오는 종목)의 오늘 선을 만들어 중계(lead 채널)로 보낸다.
  값이 오는 길
    ① 지수      = 돈의 흐름 실시간(money 채널)이 이미 받는 코스피 지수(약 2초 간격, 거래소 값은 약 10초마다 바뀜)
    ② 종목 값   = 테마 강세 실시간(theme-rt)이 이미 받는 시세를 lead/hook.py 가 leadpx 채널로 함께 보낸 것(대상 300종목, 약 40초 간격)
    ③ (2단계)   = PC 분봉 수집이 끝난 뒤에만: 태양·그림자 30종목을 한 호출로 5초마다 직접 조회(LEAD_POLL=1) — 그 전에는 한국투자 호출 0
  하는 계산(과거 검증 lead/hist.py 와 같은 함수 lead/core.py)
    · 태양·그림자 선 = Σ 가중치 × ln(현재가 ÷ 기준가) ÷ 베타  (가중치·베타·명단은 docs/lead/data/lead.json 의 live — 전 20거래일로 정한 것)
    · 지수의 고점·저점(되돌림 0.3%p)과 그때 태양·그림자가 몇 초 먼저·나중에 꺾였는지
    · 신호 세 갈래(선행 격차·태양 전환·그림자 따라잡기)를 1분 눈금에서 — 등급(통과/관찰/미달)은 과거 검증 결과를 그대로 붙인다. 주문은 내지 않는다
    · 오늘 순위(참고) = 최근 약 60분 값으로 본 '지금 먼저 가는 종목 / 늦게 오는 종목'
  두 시간대로 나눠 돈다(GitHub 작업 한 번은 6시간까지): 뒤 시간대는 미리 떠서 조용히 값을 모으다가 앞 시간대가 끝나면(또는 2분 넘게 소식이 없으면) 이어받는다.

  python lead/rt.py --until 12:20 --out _out
  python lead/rt.py --from 12:20 --until 15:40 --out _out
"""
import argparse, collections, gzip, json, math, os, sys, threading, time
from datetime import datetime, timedelta, timezone
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
import core as C

KST = timezone(timedelta(hours=9))
STEP = 10; N = 23400 // STEP              # 안쪽 눈금 10초, 09:00:00~15:30:00
SER = 3                                    # 화면으로 보내는 선은 30초 눈금
TH_I = 0.3; HALF = 90                      # 지수 고점·저점 되돌림(%p) · 앞뒤 15분(칸) — lead/hist.py 와 같은 값
RANK_WIN = 90; RANK_MIN = 45; RANK_K = 5   # 오늘 순위: 최근 90번 받은 값(약 60분), 45번부터, 시간차 ±5번
Q = '/uapi/domestic-stock/v1/quotations/'


def now(): return datetime.now(KST)
def hms(ts): return datetime.fromtimestamp(ts, KST).strftime('%H:%M:%S')
def r3(v): return None if v is None or not np.isfinite(v) else round(float(v), 3)


def late_open(date):
    """개장이 09:00 보다 늦은 날(pkg/holidays_kr.json short_sessions — 예: 2027-01-04 10:00)이면 늦은 분, 아니면 0(표를 못 읽어도 0 = 평소대로).
    2026-12-30 연구소 실험: 개장 전의 '등락 0' 이 선에 들어가면 시가 갭이 장중 움직임으로 잡혀 헛 신호가 난다(과거 검증은 첫 체결 전을 첫 시가로 채워 갭이 없음)"""
    try:
        for r in json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('short_sessions') or []:
            if r.get('date') == date and r.get('open'): return max(0, int(r['open'][:2]) * 60 + int(r['open'][3:5]) - 540)
    except Exception as e: print('개장 시각 표를 못 읽음(09:00 으로 봄):', type(e).__name__, flush=True)
    return 0


def ffill(a):
    a = np.asarray(a, dtype=float); ix = np.where(np.isfinite(a), np.arange(len(a)), -1); ix = np.maximum.accumulate(ix)
    out = a[np.maximum(ix, 0)]; out[ix < 0] = np.nan
    return out


class Day:
    """하루치 상태. 시각은 모두 '값을 받은 시각'의 칸에 적는다(도착이 늦어도 제자리에 들어간다)."""

    def __init__(self, live, date, t0, who='x', late=0):
        self.live = live; self.date = date; self.t0 = t0; self.who = who
        self.uni = [u[0] for u in live['uni']]; self.uw = np.array([float(u[1]) for u in live['uni']]); self.uix = {c: i for i, c in enumerate(self.uni)}
        self.name = {u[0]: (u[3] if len(u) > 3 else u[0]) for u in live['uni']}
        self.sun = [(s[0], float(s[1]), float(s[2])) for s in live['suns']]
        self.sha = [(s[0], float(s[1]), float(s[2]), float(s[3]), (s[4] if len(s) > 4 else {})) for s in live['shadows']]
        self.I = np.full(N + 1, np.nan); self.S = np.full(N + 1, np.nan); self.H = np.full(N + 1, np.nan)
        self.MP = {s[0]: np.full(N + 1, np.nan) for s in self.sha}
        self.last = {}; self.snap = []; self.ibuf = collections.deque(maxlen=600)
        self.prev = None; self.isrc = None; self.ioff = 0.0; self.anchor = None; self.hi = -1; self.first = None
        self.n_px = 0; self.n_poll = 0; self.n_idx = 0; self.px_ts = None; self.px_span = None; self.idx_ts = None; self.poll_ts = None
        self.k_sun = 0; self.k_sha = 0; self.old_sigs = []; self.own_min = 0; self.restored = 0
        self.late = int(late); self.s_open = (self.late + 1) * 60 // STEP if self.late else 0      # 늦은 개장 날만: 개장 1분 뒤 칸부터 받는다(그날은 넥스트레이드 프리마켓이 없어 시가가 나기 전 첫 바퀴가 전일 종가일 수 있음)
        self.sync = True          # True = 지수도 종목 값이 온 순간에만 적는다(1단계: 약 40초마다 같은 순간의 값끼리 견줌). False = 지수 값이 올 때마다 적는다(2단계)
        self.lock = threading.RLock()

    def slot(self, ts):
        s = int((ts - self.t0) // STEP)
        return s if self.s_open <= s <= N else None

    def _mark(self, s):
        self.hi = max(self.hi, s)
        if self.first is None or s < self.first: self.first = s

    def _set_I(self, s, lvl, src):
        if src != self.isrc:                                  # 지수 출처가 바뀌면 끊기지 않게 이어 붙인다
            f = ffill(self.I[:s + 1]); last = f[-1] if len(f) and np.isfinite(f[-1]) else None
            self.ioff = (last - lvl) if (last is not None and self.isrc is not None) else 0.0; self.isrc = src
        self.I[s] = lvl + self.ioff; self._mark(s)

    def on_idx(self, ts, p, r=None):
        """코스피 지수 값(p)과 등락률(r %, 처음 한 번 기준값을 잡는 데만 씀)"""
        with self.lock:
            if not p or p <= 0: return
            if self.prev is None:
                if r is None: return
                self.prev = p / (1.0 + r / 100.0)
            lvl = 100.0 * math.log(p / self.prev); self.ibuf.append((ts, lvl)); self.n_idx += 1; self.idx_ts = ts
            s = self.slot(ts)
            if s is not None and not self.sync: self._set_I(s, lvl, 'kospi')

    def level_at(self, ts):
        for t, v in reversed(self.ibuf):
            if t <= ts + 3: return v if ts - t < 60 else None
        return None

    def _line(self, mem):
        num = 0.0; den = 0.0; k = 0
        for m in mem:
            v = self.last.get(m[0])
            if v and m[1] > 0: num += m[2] * 100.0 * math.log(v[0] / v[1]) / m[1]; den += m[2]; k += 1
        return (num / den if (k >= 3 and den > 0) else None), k

    def on_prices(self, ts, d):
        """d = {코드: (현재가, 기준가)} → 묶음 선을 그 시각 칸에 적는다"""
        with self.lock:
            for c, v in d.items():
                if v[0] and v[1] and v[0] > 0 and v[1] > 0: self.last[c] = (float(v[0]), float(v[1]))
            s = self.slot(ts)
            if s is None: return
            v, self.k_sun = self._line(self.sun)
            if v is not None: self.S[s] = v
            v, self.k_sha = self._line(self.sha)
            if v is not None: self.H[s] = v
            for m in self.sha:
                x = self.last.get(m[0])
                if x: self.MP[m[0]][s] = 100.0 * math.log(x[0] / x[1])
            self._mark(s)

    def on_px(self, m):
        """테마 강세가 보낸 대상 300종목 값"""
        with self.lock:
            ts = float(m['ts'])
            if self.px_ts is not None and ts <= self.px_ts: return False
            d = {c: (p, b) for c, p, b in zip(m['c'], m['p'], m['b'])}
            self.on_prices(ts, d); self.n_px += 1; self.px_ts = ts; self.px_span = m.get('span')
            lp = np.full(len(self.uni), np.nan)
            for c, (p, b) in d.items():
                i = self.uix.get(c)
                if i is not None and p > 0 and b > 0: lp[i] = math.log(p / b)
            lvl = self.level_at(ts); src = 'kospi'
            if lvl is None:                                    # 지수 값이 끊겼으면 대상 종목의 시가총액 가중 등락으로 대신(표시에 '대신 계산'이라고 나간다)
                ok = np.isfinite(lp); lvl = None; src = 'synthetic'
                if ok.sum() >= 0.8 * len(lp):
                    lvl = 100.0 * float((self.uw[ok] * lp[ok]).sum() / self.uw[ok].sum()); s = self.slot(ts)
                    if s is not None: self._set_I(s, lvl, src)
            s = self.slot(ts)
            if s is not None:
                if src == 'kospi' and self.sync: self._set_I(s, lvl, 'kospi')
                self.snap.append((ts, lp, lvl, src))
            return True

    # ── 선 ──
    def lines(self):
        """→ (칸 수, [지수, 태양, 그림자]) 처음 셋이 다 있는 칸(닻)을 0으로 놓은 선. 아직 없으면 (칸 수, None)"""
        with self.lock:
            n = self.hi + 1
            if n <= 0: return 0, None
            F = [ffill(a[:n]) for a in (self.I, self.S, self.H)]
            if self.anchor is None:
                ok = np.isfinite(F[0]) & np.isfinite(F[1]) & np.isfinite(F[2])
                if not ok.any(): return n, None
                a = int(np.argmax(ok)); self.anchor = [a, float(F[0][a]), float(F[1][a]), float(F[2][a])]
            a = self.anchor; L = [F[i] - a[i + 1] for i in range(3)]
            for x in L: x[:a[0]] = np.nan
            return n, L

    def turns(self, n, L):
        """지수의 고점·저점과, 그 앞뒤 15분 안에서 태양·그림자가 꺾인 때(초, 음수 = 지수보다 먼저)"""
        I, S, H = L; a = self.anchor[0]; out = []
        if n - a < 12: return out
        p = I[a:n].copy(); p[~np.isfinite(p)] = 0.0
        for iext, kind, ic in C.zigzag(p, TH_I):
            iext += a; ic += a; row = [iext, kind, r3(I[iext]), None, None, ic, bool(iext + HALF < n)]
            for q, X in ((3, S), (4, H)):
                lo = max(a, iext - HALF); hi = min(n, iext + HALF + 1); seg = kind * X[lo:hi]
                if np.isfinite(seg).sum() >= 6:
                    j = int(np.nanargmax(seg)) + lo
                    if lo < j < hi - 1 or j == iext: row[q] = int((j - iext) * STEP)      # 창의 끝에 걸리면(그 안에서 꺾이지 않았으면) 비워 둔다
            out.append(row)
        return out

    def signals(self, n, L):
        """1분 눈금 신호(과거 검증과 같은 함수). → [[분, 갈래, 방향, 등급, 종목 코드 또는 None, 보유 분]]"""
        nm = n // 6
        if nm < C.T_FIRST + 2: return list(self.old_sigs)
        def mins(x):
            v = np.array(x[5:nm * 6:6], dtype=float); v[~np.isfinite(v)] = 0.0
            return v
        Im, Sm = mins(L[0]), mins(L[1]); x = np.diff(Im, prepend=Im[0]) / 100.0; c = np.diff(Sm, prepend=Sm[0]) / 100.0
        lv = self.live; sel = lv.get('sel') or {}; g = lv.get('grades') or {}; out = []
        f1, f2, f3 = sel.get('F1'), sel.get('F2'), sel.get('F3')
        if f1:
            m_, z_, h_ = int(f1[0]), float(f1[1]), int(f1[2]); sg = C.f1_signals(c, x, (lv.get('s_m') or {}).get(str(m_)), m_, z_); keep = set(C.no_overlap([s[0] for s in sg], h_))
            out += [[t, 'F1', d, g.get('F1:etf200' if d > 0 else 'F1:inv'), None, h_] for t, d, _ in sg if t in keep]
        if f2:
            th_, h_ = float(f2[0]), int(f2[1]); sg = C.f2_signals(c, x, th_); keep = set(C.no_overlap([s[0] for s in sg], h_))
            out += [[t, 'F2', d, g.get('F2:etf200' if d > 0 else 'F2:inv'), None, h_] for t, d, _ in sg if t in keep]
        if f3:
            m_, z_, h_ = int(f3[0]), float(f3[1]), int(f3[2]); s_x = (lv.get('s_x') or {}).get(str(m_))
            for code, beta, _wt, w, sgap in self.sha:
                f = ffill(self.MP[code][:n]); ok = np.isfinite(f)
                if not ok.any(): continue
                f = np.where(ok, f, f[int(np.argmax(ok))]); pm = f[5:nm * 6:6]; rj = np.diff(pm, prepend=pm[0]) / 100.0
                xj = (x - w * rj) / (1.0 - min(w, 0.9)); sg = C.f3_signals(rj, xj, beta, (sgap or {}).get(str(m_)), s_x, m_, z_)
                for dr in (1, -1):
                    out += [[t, 'F3', dr, g.get('F3:stock' if dr > 0 else 'F3:stockS'), code, h_] for t in C.no_overlap([s[0] for s in sg if s[1] == dr], h_)]
        lo = max(self.own_min, self.late + C.T_FIRST) if self.late else self.own_min      # 늦은 개장 날은 개장 5분 뒤부터(평소 09:05 와 같음)
        out = [r for r in out if r[0] >= lo]
        return sorted(list(self.old_sigs) + out, key=lambda r: (r[0], r[1]))

    def rank(self):
        """오늘 순위(참고): 최근 받은 값들로 본 종목별 앞섬 점수. 받은 간격(약 40초)이 한 칸이다"""
        with self.lock: sn = self.snap[-(RANK_WIN + 1):]
        if len(sn) < RANK_MIN + 1: return None
        ts = np.array([s[0] for s in sn]); LP = np.array([s[1] for s in sn]); lv = np.array([np.nan if s[2] is None else s[2] for s in sn]) / 100.0; src = [s[3] for s in sn]
        okt = np.isfinite(np.diff(lv)) & np.array([src[i] == src[i + 1] for i in range(len(src) - 1)]) & (np.diff(ts) < 150)
        R = np.diff(LP, axis=0).T[:, okt]; X = np.diff(lv)[okt]
        if R.shape[1] < RANK_MIN: return None
        good = np.isfinite(R).all(axis=1) & ((np.abs(np.nan_to_num(R)) > 0).mean(axis=1) >= 0.5)
        R0 = np.nan_to_num(R); w = np.minimum(self.uw, 0.9)[:, None]; XX = (X[None, :] - w * R0) / (1.0 - w)
        num, dr, dx = C.xstats(R0, XX, RANK_K); rho = C.rho_of(num, dr, dx); Ls = C.lead_score(rho, RANK_K, RANK_K); r0 = rho[:, RANK_K]
        ok = good & np.isfinite(Ls) & np.isfinite(r0) & (r0 >= 0.2); idx = np.nonzero(ok)[0]
        if len(idx) < 20: return None
        o = idx[np.argsort(-Ls[idx])]; suns = {s[0] for s in self.sun}; shas = {s[0] for s in self.sha}
        row = lambda i: [self.uni[i], self.name.get(self.uni[i], self.uni[i]), round(float(Ls[i]), 3), round(float(r0[i]), 2), ('sun' if self.uni[i] in suns else 'shadow' if self.uni[i] in shas else '')]
        top = set(self.uni[i] for i in o[:30]); bot = set(self.uni[i] for i in o[-30:])
        return dict(n=int(R.shape[1]), n_ok=int(len(idx)), win_min=int(round((ts[-1] - ts[0]) / 60.0)), step=int(round(float(np.median(np.diff(ts))))),
                    lead=[row(i) for i in o[:8]], lag=[row(i) for i in o[::-1][:8]],
                    sun_in_top=len(top & suns), shadow_in_bot=len(bot & shas), n_sun=len(suns), n_shadow=len(shas))

    # ── 보내는 글 ──
    def _hm(self, minute): return '%02d:%02d' % (9 + minute // 60, minute % 60)

    def pack(self, mode, extra=None):
        """→ (tick, series) 또는 (None, None)"""
        n, L = self.lines()
        if L is None: return None, None
        with self.lock:
            tn = [[hms(self.t0 + r[0] * STEP), r[1], r[2], r[3], r[4], hms(self.t0 + r[5] * STEP), r[6]] for r in self.turns(n, L)]
            sg = [[self._hm(r[0]), r[1], r[2], r[3], r[4], (self.name.get(r[4]) if r[4] else None), r[5], r[0]] for r in self.signals(n, L)]
            last = lambda x: r3(x[-1]) if len(x) and np.isfinite(x[-1]) else None
            mem = {m[0]: round(100.0 * (self.last[m[0]][0] / self.last[m[0]][1] - 1.0), 2) for m in list(self.sun) + list(self.sha) if m[0] in self.last}
            at = self.t0 + (n - 1) * STEP; nowt = time.time() if extra is None else extra
            head = {'date': self.date, 'at': hms(min(nowt, self.t0 + N * STEP + 600)), 'who': self.who}
            tick = dict(head, type='tick', ts=int(nowt * 1000), mode=mode,
                        src={'idx': self.isrc, 'idx_at': self.idx_ts and hms(self.idx_ts), 'px_at': self.px_ts and hms(self.px_ts), 'px_span': self.px_span, 'poll_at': self.poll_ts and hms(self.poll_ts),
                             'n_px': self.n_px, 'n_poll': self.n_poll, 'n_idx': self.n_idx},
                        now={'t': hms(at), 'idx': last(L[0]), 'sun': last(L[1]), 'shadow': last(L[2]), 'n_sun': self.k_sun, 'n_shadow': self.k_sha},
                        anchor=hms(self.t0 + self.anchor[0] * STEP), turns=tn, sigs=sg, rank=self.rank(), mem=mem)
            enc = lambda x: [None if not np.isfinite(v) else int(round(v * 1000)) for v in x[SER - 1:n:SER]]
            series = dict(head, type='series', t0='09:00:00', step=STEP * SER, i=enc(L[0]), s=enc(L[1]), h=enc(L[2]), anchor=[self.anchor[0]] + [round(v, 4) for v in self.anchor[1:]],
                          turns=tn, sigs=sg, names={m[0]: self.name.get(m[0], m[0]) for m in list(self.sun) + list(self.sha)})
        return tick, series

    def restore(self, ser):
        """앞 시간대가 보낸 선(series)으로 내 값이 없는 앞쪽을 채운다 → 채운 칸 수"""
        with self.lock:
            a = ser.get('anchor')
            if not a or ser.get('date') != self.date: return 0
            step = max(1, int(ser.get('step', STEP * SER)) // STEP); first = self.first if self.first is not None else N + 1; cnt = 0
            own = [ffill(x) for x in (self.I, self.S, self.H)]
            for key, arr, ai in (('i', self.I, 1), ('s', self.S, 2), ('h', self.H, 3)):
                v = ser.get(key) or []; pts = [(k * step + step - 1, x / 1000.0 + a[ai]) for k, x in enumerate(v) if x is not None]
                if not pts: continue
                off = 0.0                                          # 이어받는 자리에서 두 값이 어긋나면 그만큼 옮겨 붙인다
                near = [(s, val) for s, val in pts if first <= s <= N and np.isfinite(own[ai - 1][s])]
                if near: off = float(own[ai - 1][near[0][0]] - near[0][1])
                for s, val in pts:
                    if s < first: arr[s] = val + off; cnt += 1
                a[ai] = float(a[ai]) + off
            if cnt:
                self.anchor = [int(a[0]), float(a[1]), float(a[2]), float(a[3])]; self.own_min = (first + 5) // 6 + 1
                self.old_sigs = [[r[7], r[1], r[2], r[3], r[4], r[6]] for r in (ser.get('sigs') or []) if len(r) > 7 and r[7] < self.own_min]; self.restored = cnt
                for arr in (self.I, self.S, self.H):
                    ok = np.isfinite(arr)
                    if ok.any(): self.first = min(self.first if self.first is not None else N + 1, int(np.argmax(ok)))
            return cnt


def subscribe(url, on_msg, stop, label):
    """중계 구독(끊기면 다시 붙는다)"""
    from websockets.sync.client import connect
    n = 0
    while not stop.is_set():
        try:
            with connect(url, open_timeout=10, close_timeout=2, max_size=None) as ws:
                n += 1
                if n in (1, 2) or n % 20 == 0: print('구독', label, n, '번째 연결', now().strftime('%H:%M:%S'), flush=True)
                idle = 0
                while not stop.is_set():
                    try: s = ws.recv(timeout=20)
                    except TimeoutError:
                        idle += 1; ws.send('ping')
                        if idle >= 6: break
                        continue
                    idle = 0
                    if s == 'pong' or not isinstance(s, str): continue
                    try: on_msg(json.loads(s))
                    except Exception as e: print('글 처리 실패', label, type(e).__name__, str(e)[:80], flush=True)
        except Exception as e:
            if n <= 2: print('구독 끊김', label, type(e).__name__, str(e)[:60], flush=True)
        stop.wait(3)


class Pub:
    def __init__(self, relay, key, ch): self.url = relay.replace('https://', 'wss://') + '/pub?ch=' + ch if relay else None; self.key = key; self.ws = None; self.sent = 0; self.fail = 0
    def send(self, m):
        if not (self.url and self.key): return False
        try:
            if self.ws is None:
                from websockets.sync.client import connect
                self.ws = connect(self.url, additional_headers={'Authorization': 'Bearer ' + self.key}, open_timeout=10, close_timeout=2, max_size=None)
            s = json.dumps(m, ensure_ascii=False, separators=(',', ':'))
            if len(s) > 195000: print('글이 너무 큼 —', m.get('type'), len(s), flush=True); return False
            self.ws.send(s); self.sent += 1
            if self.sent in (1, 3) or self.sent % 500 == 0: print('중계로 보냄', self.sent, '번째', now().strftime('%H:%M:%S'), m.get('type'), len(s), '자', flush=True)
            return True
        except Exception as e:
            self.fail += 1
            if self.fail <= 5 or self.fail % 50 == 0: print('중계 전송 실패', now().strftime('%H:%M:%S'), type(e).__name__, str(e)[:80], flush=True)
            try: self.ws and self.ws.close()
            except Exception: pass
            self.ws = None
            return False


def make_poller(codes):
    """2단계: 태양·그림자 종목(30개까지)을 한 호출로 받는 함수. 조회만 한다"""
    from reach.kis import KIS
    k = KIS(gap=0.2)
    def fnum(v):
        try: return float(v)
        except Exception: return None
    def poll():
        p = {}
        for j, c in enumerate(codes[:30], 1): p[f'FID_COND_MRKT_DIV_CODE_{j}'] = 'UN'; p[f'FID_INPUT_ISCD_{j}'] = c
        r = k.get(Q + 'intstock-multprice', 'FHKST11300006', p, tries=2)
        if r.get('rt_cd') != '0': return None
        out = {}
        for o in r.get('output') or []:
            c = o.get('inter_shrn_iscd'); pr = fnum(o.get('inter2_prpr')); sd = fnum(o.get('inter2_sdpr'))
            if c and pr and sd: out[c] = (pr, sd)
        return out or None
    return poll, k


def save(day, out, tick, series, tag):
    os.makedirs(os.path.join(out, 'rt'), exist_ok=True); d8 = day.date.replace('-', '')
    if tick and series:
        json.dump({'saved': now().strftime('%Y-%m-%d %H:%M'), 'tick': tick, 'series': series}, open(os.path.join(out, 'last.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    n = day.hi + 1
    if n > 0:
        enc = lambda x: [None if not np.isfinite(v) else round(float(v), 4) for v in x[:n]]
        with gzip.open(os.path.join(out, 'rt', f'{d8}-{tag}.json.gz'), 'wt', encoding='utf-8') as f:
            json.dump({'date': day.date, 'step': STEP, 't0': '09:00:00', 'I': enc(day.I), 'S': enc(day.S), 'H': enc(day.H), 'anchor': day.anchor, 'tick': tick,
                       'live_asof': day.live.get('asof'), 'suns': [s[0] for s in day.sun], 'shadows': [s[0] for s in day.sha]}, f, ensure_ascii=False, separators=(',', ':'))
    if day.snap:
        ts = np.array([s[0] for s in day.snap]); LP = np.array([s[1] for s in day.snap], dtype=np.float32); lv = np.array([np.nan if s[2] is None else s[2] for s in day.snap])
        np.savez_compressed(os.path.join(out, 'rt', f'{d8}-{tag}-px.npz'), ts=ts, codes=np.array(day.uni), lp=LP, idx=lv, src=np.array([s[3] for s in day.snap]))
    print('저장', out, '· 선', n, '칸 · 받은 값', len(day.snap), '번', flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--until', default='15:40'); ap.add_argument('--from', dest='frm', default=''); ap.add_argument('--out', default='_out')
    ap.add_argument('--force', action='store_true', help='휴장일·시간 확인을 건너뜀(시험)'); a = ap.parse_args()
    n0 = now(); today = n0.strftime('%Y-%m-%d')
    try: hol = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays') or []
    except Exception: hol = []
    if not a.force and (n0.weekday() >= 5 or today in hol): print('거래일이 아님 — 끝', today); return
    live = json.load(open(os.path.join(ROOT, 'docs', 'lead', 'data', 'lead.json'), encoding='utf-8'))['live']
    t0 = n0.replace(hour=9, minute=0, second=0, microsecond=0).timestamp()
    end = n0.replace(hour=int(a.until[:2]), minute=int(a.until[3:]), second=0, microsecond=0)
    frm = n0.replace(hour=int(a.frm[:2]), minute=int(a.frm[3:]), second=0, microsecond=0) if a.frm else None
    who = (os.environ.get('GITHUB_RUN_ID') or str(int(time.time())))[-8:]
    late = late_open(today); day = Day(live, today, t0, who, late)
    if late: print('개장이 늦은 날 —', '%02d:%02d' % (9 + late // 60, late % 60), '부터 선을 그림', flush=True)
    relay = os.environ.get('RT_RELAY_URL'); key = os.environ.get('RT_RELAY_KEY'); pub = Pub(relay, key, 'lead'); stop = threading.Event()
    st = {'foreign': 0.0, 'series': None}
    def on_money(m):
        if m.get('type') != 'tick' or m.get('date') != today: return
        k = (m.get('idx') or {}).get('kospi') or {}
        if k.get('p'): day.on_idx((m.get('ts') or time.time() * 1000) / 1000.0, float(k['p']), k.get('r'))
    def on_px(m):
        if m.get('type') == 'px' and m.get('date') == today: day.on_px(m)
    def on_lead(m):
        if m.get('date') != today or m.get('who') == who: return
        if m.get('type') == 'tick' and abs(time.time() - (m.get('ts') or 0) / 1000.0) < 60: st['foreign'] = time.time()
        elif m.get('type') == 'series': st['series'] = m
    if relay:
        base = relay.replace('https://', 'wss://')
        for ch, fn in (('money', on_money), ('leadpx', on_px), ('lead', on_lead)):
            threading.Thread(target=subscribe, args=(base + '/sub?ch=' + ch, fn, stop, ch), daemon=True).start()
    poll = None; kis = None; poll_bad = 0; poll_off = 0.0
    if os.environ.get('LEAD_POLL') == '1':
        try: poll, kis = make_poller([s[0] for s in day.sun] + [s[0] for s in day.sha]); print('2단계: 태양·그림자', len(day.sun) + len(day.sha), '종목을 5초마다 직접 조회', flush=True)
        except Exception as e: print('2단계 준비 실패(1단계로 돈다):', type(e).__name__, str(e)[:80], flush=True)
    pub.send({'type': 'hello', 'date': today, 'at': n0.strftime('%H:%M:%S'), 'who': who, 'until': a.until, 'from': a.frm or None, 'asof': live.get('asof'), 'poll': bool(poll)})
    print('태양·그림자 실시간 시작', today, n0.strftime('%H:%M'), '→', end.strftime('%H:%M'), '· 이어받는 시각', a.frm or '바로', '· 명단 기준일', live.get('asof'), '· 태양', len(day.sun), '· 그림자', len(day.sha),
          '· 방식', '2단계(5초 조회)' if poll else '1단계(약 40초, 호출 0)', flush=True)
    import faulthandler; faulthandler.dump_traceback_later(max(60, (end - now()).total_seconds()) + 240, exit=True)
    started = time.time(); t_tick = 0.0; t_ser = 0.0; t_poll = 0.0; pubon = False; tick = series = None; seen = (-1, 0, 0, 0); n_loop = 0
    while now() < end:
        t = time.time(); n_loop += 1
        if poll and t >= poll_off and t0 <= t <= t0 + N * STEP + 60 and t - t_poll >= 5:
            t_poll = t
            try:
                d = poll()
                if d: day.on_prices(time.time(), d); day.n_poll += 1; day.poll_ts = time.time(); poll_bad = 0
                else: poll_bad += 1
            except Exception as e:
                poll_bad += 1
                if poll_bad <= 3: print('직접 조회 실패', type(e).__name__, str(e)[:80], flush=True)
            if poll_bad >= 6: poll_off = time.time() + 600; poll_bad = 0; print('직접 조회를 10분 쉼(그동안 1단계 값으로 돈다)', now().strftime('%H:%M:%S'), flush=True)
        # 보내기 시작: 정해진 이어받는 시각이 됐거나, 다른 실행이 보내는 글이 2분 넘게 없을 때만(같은 시간대에 두 실행이 함께 보내지 않게)
        if not pubon and t >= t0 + 15 and ((frm is not None and now() >= frm) or (t - max(st['foreign'], started) > 120)):
            pubon = True
            if st['series']: print('앞 시간대의 선을 이어받음:', day.restore(st['series']), '칸', flush=True)
            print('보내기 시작', now().strftime('%H:%M:%S'), flush=True)
        mode = 'poll' if (poll and day.poll_ts and t - day.poll_ts < 30) else 'px'; day.sync = mode != 'poll'
        cur = (day.hi, day.n_px, day.n_poll, day.n_idx)
        if pubon and ((cur != seen and t - t_tick >= 5) or t - t_tick >= 20):
            try:
                tick, series = day.pack(mode)
                if tick:
                    pub.send(tick); t_tick = t; seen = cur
                    if t - t_ser >= 60: pub.send(series); t_ser = t
            except Exception as e: print('계산 실패', now().strftime('%H:%M:%S'), type(e).__name__, str(e)[:120], flush=True); t_tick = t
        if n_loop % 600 == 1:
            nw = (tick or {}).get('now') or {}
            print(now().strftime('%H:%M:%S'), '· 보내는 중' if pubon else '· 모으는 중', '· 지수', day.n_idx, '· 받은 값', day.n_px, '· 직접 조회', day.n_poll, '· 지금', nw.get('idx'), nw.get('sun'), nw.get('shadow'),
                  '· 꺾임', len((tick or {}).get('turns') or []), '· 신호', len((tick or {}).get('sigs') or []), '· KIS', (kis.calls if kis else 0), flush=True)
        time.sleep(1.0)
    stop.set()
    try:
        tick, series = day.pack('poll' if poll and day.n_poll else 'px')
        if pubon and tick: pub.send(tick); pub.send(series)
        save(day, a.out, tick if pubon else None, series if pubon else None, n0.strftime('%H%M'))
    except Exception as e: print('마무리 실패', type(e).__name__, str(e)[:120], flush=True)
    faulthandler.cancel_dump_traceback_later()
    print('끝', now().strftime('%H:%M:%S'), '· 지수', day.n_idx, '· 받은 값', day.n_px, '· 직접 조회', day.n_poll, '· 보낸 글', pub.sent, '· 전송 실패', pub.fail, flush=True)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""선물 입출강도 1초~3분 연구(2026-12-16 사용자 "선물 입출강도" — 빈 실시간 20칸 → 선택: 코스피200 선물 원자료 기록 · 미니 코스피200 선물 ·
주식선물(★ 관리 목록 종목), 세력 기준 '자동과 고정 둘 다', 보는 방식 '1초~3분 연구만' — 5분·30분 뒤 등락은 계산하지 않는다).

  · 기록: 릴리스 futrec-YYYY-MM 의 fx_날짜_작업_시.csv.gz(watch/rt.py FutRec — 받은ms,TR,원문 · 작업이 r 로 시작하면 실전 접속 reach/fxrec.py 의 주식선물, 같은 코드는 실전 기록만 씀). 관심 100칸과 같은 계산
    (watch/rt.py FutBoard·MiniFutBoard·StkFutBoard ← xray/analyze.py Stock)으로 처음부터 다시 돌린다. 세션: 낮 08:45~15:45 · 밤 18:00~다음 날 06:00.
  · 세력 기준: 자동(그 세션 진입 금액 상위 1% — 판의 선물 칸과 같음) + 고정 계약 수(종류마다 여러 개).
  · 입출강도 = 1초마다 창 N초(5·10·20·30·60초) 세력 주문의 (매수 진입 + 매도 취소 + 매도 덩어리 체결) ÷ 양쪽 합 — 판이 그 초에 안 사건만(xray/flowsec.py 와 같음),
    그대로 또는 지난 M초(30·60초) 평균(xray/flowpick.avg).
  · A. 하루 한 번: 세션 최고가에 처음 닿은 초의 3분 앞 ~ 1분 뒤 = 최고점 구역. 매수 쪽이 X%(기본 85%) 아래에서 위로 넘은 때(60초 안 다시 넘음은 같은 번)가
       세션 전체에서 딱 한 번이고 그 한 번이 구역 안이면 '딱 한 번', 넘은 것이 모두 구역 안이면 '구역 안만'. 여유 = X − 구역 밖 최고값. 저점은 매도 쪽·최저점 구역으로 같게.
  · B. 3분 고점·저점(앞뒤 3분 안 최고·최저 + 앞·뒤에 2틱 이상 되돌림): 매수 쪽(매도 쪽)이 X% 이상으로 켜진 초부터 10·30·60·120·180초 안에 고점(저점)이 왔는지를
       아무 초에서의 비율과 견줌. 우연 가려내기: 켜진 초를 통째로 밀어(구간 안에서 돌려) 2,000번, 여러 번 본 것은 Benjamini–Hochberg q.
  · 결과: --out 폴더의 flowfut.json·flowfut.md. 한국투자·KRX 호출·비밀값 없음(기록만 읽음).

  python xray/flowfut.py --src fx --day 2026-12-17 --session day --instr all --out study_out
"""
import argparse, glob, gzip, json, os, sys, time
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')]
import numpy as np                    # noqa: E402
from numpy.lib.stride_tricks import sliding_window_view as swv   # noqa: E402
import analyze as XA                  # noqa: E402
import rt                             # noqa: E402  관심 100칸 수집기의 선물 입출강도 계산을 그대로 씀
import flowsec as FSC                 # noqa: E402
import flowpick as FP                 # noqa: E402
import flowturn as FT                 # noqa: E402

WINS = [5, 10, 20, 30, 60]
AVGS = [0, 30, 60]
HZ = [10, 30, 60, 120, 180]
PRE, POST = 180, 60
NPERM = 2000
FIXED = {'K200F': [5, 10, 20, 50, 100], 'K200MF': [10, 20, 50, 100], 'STK': [50, 100, 300, 1000]}      # 고정 세력 기준(계약 수)
# 2026-12-20 연구 개선 2건(사용자 승인 "나머지는 승인" — 12/17 첫 결과 보고에서 제안):
#  ① WARM: 세션 첫 2분은 창(5~60초)·평균(30·60초)이 덜 차 입출강도가 몇 건만으로 튄다 → 'A. 하루 한 번'의 넘음·구역 안/밖 최고에서 뺌
#     (B. 3분 고점·저점 검정은 그대로 — 아무 초와 견주는 우연 가려내기라 앞부분 튐이 결과를 한쪽으로 몰지 않음).
#  ② 주식선물 고정 기준: 종목마다 체결 크기가 달라 한 줄(50·100·300·1000계약)로는 대부분 사건 0개 → 그 세션 체결 한 건 크기 중앙값의
#     2·5·10·20배에 가장 가까운 1·2·3·5×10^k 값(같은 종목은 날마다 거의 같은 값이 나오게). 지수선물(K200F·K200MF)은 지금 고정값 그대로.
WARM = 120
STK_MULT = (2, 5, 10, 20)


def stk_grid(qs):
    """주식선물 고정 기준(계약 수) — 체결 한 건 크기 중앙값 m 의 2·5·10·20배를 가장 가까운 1·2·3·5×10^k(로그 거리)로(최소 2계약, 겹치면 하나)"""
    m = float(np.median(qs)) if len(qs) else 1.0
    nice = [s_ * 10 ** e for e in range(0, 6) for s_ in (1, 2, 3, 5)]
    out = []
    for k in STK_MULT:
        v = max(2.0, m * k)
        nv = int(min(nice, key=lambda c: abs(np.log(c / v))))
        if nv not in out: out.append(nv)
    return out, m
TICK = {'K200F': 0.05, 'K200MF': 0.02}
NAMES = {'K200F': '코스피200 선물', 'K200MF': '미니 코스피200 선물'}


def hm(s):
    s = int(s) % 86400; return f'{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}'


def instruments(day, session, want, msgs):
    """(열쇠, 이름, 판 만들기, 받을 코드 묶음, TR 묶음) — 코드는 수집기와 같은 규칙(watch/rt.py front_code·mini_code)으로 정하되,
    그 코드 기록이 없으면 기록에 실제로 있는 같은 상품 코드(앞 3자리: 코스피200 A01 · 미니 A05)를 씀(월물 바뀌는 날 어긋남 대비).
    주식선물은 기록에 있는 코드 모두(★ 종목은 바뀔 수 있음) — 하나도 없으면 '기록 0줄' 한 칸(모의 키가 주식선물 실시간을 안 주는 경우가 드러나게)"""
    d = date.fromisoformat(day); d1 = d + timedelta(days=1)
    seen = {}
    for _, tr, c, _r in msgs:
        if c: seen[(tr[:4], c)] = seen.get((tr[:4], c), 0) + 1

    def pick(fam, code, pre):
        if (fam, code) in seen: return code
        c = [k[1] for k in seen if k[0] == fam and k[1].startswith(pre)]
        return max(c, key=lambda x: seen[(fam, x)]) if c else code

    stk = lambda u_: (lambda clock: rt.StkFutBoard(u_, clock))
    out = []
    if session == 'day':
        out.append(('K200F', NAMES['K200F'], lambda clock: rt.FutBoard(clock), {pick('H0IF', rt.front_code(d)[0], 'A01')}, ('H0IFASP0', 'H0IFCNT0')))
        out.append(('K200MF', NAMES['K200MF'], lambda clock: rt.MiniFutBoard(clock), {pick('H0IF', rt.mini_code(d), 'A05')}, ('H0IFASP0', 'H0IFCNT0')))
        rev = {v: u for u, v in rt.STKF_PROD.items()}
        zc = sorted({k[1] for k in seen if k[0] == 'H0ZF'})
        if not zc: out.append(('FSTK', '주식선물(★ 종목)', stk('000000'), {'-'}, ('H0ZFASP0', 'H0ZFCNT0')))
        for c in zc:
            u = rev.get(c[1:3]) or c
            out.append(('F' + u, f'{u} 주식선물({c})', stk(u), {c}, ('H0ZFASP0', 'H0ZFCNT0')))
    else:
        out.append(('K200F', NAMES['K200F'] + '(야간)', lambda clock: rt.FutBoard(clock), {pick('H0MF', rt.front_code(d1)[0], 'A01')}, ('H0MFASP0', 'H0MFCNT0')))
        out.append(('K200MF', NAMES['K200MF'] + '(야간)', lambda clock: rt.MiniFutBoard(clock), {pick('H0MF', rt.mini_code(d1), 'A05')}, ('H0MFASP0', 'H0MFCNT0')))
    return [x for x in out if want in ('all', x[0])], {f'{k[0]} {k[1]}': v for k, v in sorted(seen.items())}


def load(src, day, session):
    """세션 안의 선물 원문 줄을 받은 때 순서로 — [(절대 ms, TR, 코드, 원문)] (필드는 다시 돌릴 때 나눔 — 하루치를 메모리에 다 펴지 않게).
    작업이 넘어가는 때 두 연결이 같은 체결을 둘 다 적었으면 하나만(체결 원문은 누적 거래량이 있어 같은 줄 = 같은 체결).
    2026-12-16 사용자 "실전키로 진행해야 맞는 것 아닌가?": 파일 이름의 작업이 r 로 시작하면 실전 접속 기록(reach/fxrec.py — 주식선물). 같은 코드에 실전 기록이 있으면
    그것만 쓴다(모의 접속 기록과 섞지 않음 — 같은 호가가 두 번 들어가면 계산이 어긋남). 코드별 실전·모의 줄 수는 srcs 로 돌려줌(모의가 주식선물을 주는지 보는 용도)"""
    d = date.fromisoformat(day); files = []
    if session == 'day': hours = [(d, h) for h in range(8, 16)]
    else: hours = [(d, h) for h in range(18, 24)] + [(d + timedelta(days=1), h) for h in range(0, 7)]
    for dd, h in hours:
        files += [(dd, p) for p in glob.glob(os.path.join(src, f'fx_{dd.isoformat()}_*_{h:02d}.csv.gz'))]
    rows, seen_cnt, dup, srcs = [], set(), 0, {}
    for fi, (dd, p) in enumerate(sorted(files)):
        base = (dd - d).days * 86400000
        job = os.path.basename(p).split('_')[2] if os.path.basename(p).count('_') >= 3 else ''
        real = job.startswith('r')
        with gzip.open(p, 'rt', encoding='utf-8', errors='replace') as f:
            for k, line in enumerate(f):
                a = line.rstrip('\n').split(',', 2)
                if len(a) < 3: continue
                try: ms = int(a[0])
                except ValueError: continue
                tr, raw = a[1], a[2]
                if tr.endswith('CNT0'):
                    if (real, tr, raw) in seen_cnt: dup += 1; continue
                    seen_cnt.add((real, tr, raw))
                j = raw.find('^'); c = raw[:j] if j > 0 else raw
                o = srcs.setdefault(f'{tr[:4]} {c}', {'real': 0, 'mock': 0}); o['real' if real else 'mock'] += 1
                rows.append((base + ms, fi, k, tr, c, raw, real))
    has_real = {k for k, v in srcs.items() if v['real'] > 0}
    rows = [x for x in rows if x[6] or f'{x[3][:4]} {x[4]}' not in has_real]
    rows.sort(key=lambda x: (x[0], x[1], x[2]))
    return [(ms, tr, c, raw) for ms, _, _, tr, c, raw, _ in rows], len(files), dup, {k: srcs[k] for k in sorted(srcs)}


def replay(msgs, key, mk, basis):
    """한 세력 기준으로 처음부터 — 사건 배열 [거래소 초, 판이 안 초, 판 매수, 판 매도, 전 단계 매수, 전 단계 매도] · 체결 [(초, 가격, 수량)] · 맞추기 상태"""
    clk, cur, sink, mm = [0.0], [-1], [], [None]
    rt.XS['xs'] = {} if basis == 'auto' else {key: {'m': 'q', 'v': basis, 'n': 5}}
    W0 = XA.W; XA.W = 10 ** 7                                       # 사건을 지우지 않게(세션 전체를 남김)
    trades = []

    def live_at(ss, n=None):
        """판은 받은 순간의 시계로 연속 매매인지 가림(아니면 사건 없이 다시 맞춤) — 다시 돌릴 때는 그 줄을 받은 시각으로(지금 시계가 아니라)"""
        m = mm[0]
        if m is None: return False
        return (rt.FUT_DAY[0] <= m < rt.FUT_DAY[1]) if ss == 'day' else (m >= rt.FUT_NIGHT[0] or m < rt.FUT_NIGHT[1])
    try:
        B = mk(lambda: clk[0]); B.boot()
        if not B.ok: return None, [], {'why': B.why}
        B.live = live_at
        S_ = None
        for ms, tr, raw in msgs:
            r = raw.split('^'); clk[0] = ms / 1000.0; mm[0] = int(ms // 60000) % 1440
            ss = 'night' if tr.startswith('H0MF') else 'day'
            t = B.tsec(r[1], ss) if len(r) > 1 and r[1] else None
            if t is not None and t > cur[0]: cur[0] = t
            if tr in B.CNT and t is not None:
                cp, cv, _ = B.CI
                try: trades.append((t, float(r[cp]), float(r[cv])))
                except (ValueError, IndexError): pass
            B.on(tr, r)
            s = (B.st or {}).get(key)
            if s is not None and not isinstance(s.ev, FSC._Rec): s.ev = FSC._Rec(s.ev, sink, cur); S_ = s
        clk[0] += 10
        if B.st and key in B.st: B.drain(key, force=True)
        E = np.array([[x[0], tk, x[9], x[10], x[1], x[2]] for x, tk in sink], dtype=float).reshape(-1, 6)
        q = S_.q if S_ is not None else {}
        return E, trades, {'match': round(q['trade_vol'] / q['acml_vol'], 4) if q and q.get('acml_vol') else None, 'err': B.err, 'bad': B.bad,
                           'n_ev': int(((E[:, 2] + E[:, 3]) > 0).sum()) if len(E) else 0, 'th': round(S_.th) if (S_ is not None and S_.th) else None}
    finally:
        XA.W = W0


def sums(E, tf, L, N, full=False):
    """1초마다 창 N초 세력 매수·매도 합(판이 그 초에 안 사건만) — xray/flowonce.sums 와 같은 셈"""
    if not len(E): return np.zeros(L), np.zeros(L)
    b = E[:, 4] if full else E[:, 2]; s = E[:, 5] if full else E[:, 3]
    st = np.clip(E[:, 1] - tf, 0, L).astype(int); en = np.clip(E[:, 0] + N - tf, 0, L).astype(int); ok = st < en
    db, ds = np.zeros(L + 1), np.zeros(L + 1)
    np.add.at(db, st[ok], b[ok]); np.add.at(db, en[ok], -b[ok]); np.add.at(ds, st[ok], s[ok]); np.add.at(ds, en[ok], -s[ok])
    return np.round(np.cumsum(db)[:L], 4), np.round(np.cumsum(ds)[:L], 4)


def tick_of(key, msgs, cp):
    if key in TICK: return TICK[key]
    ps = set()
    for _, tr, raw in msgs:
        if tr.endswith('CNT0'):
            r = raw.split('^')
            if len(r) > cp and r[cp].replace('.', '', 1).isdigit(): ps.add(float(r[cp]))
    ps = sorted(ps)
    d = np.diff(ps) if len(ps) > 1 else np.array([1.0])
    d = d[d > 0]
    return float(np.min(d)) if len(d) else 1.0


def turning(H, Lo, R, k, tk):
    """R초 고점·저점(flowturn.turning 과 같고 틱만 선물 것)"""
    L = len(H); hs, ls = [], []
    if L <= 2 * R: return hs, ls
    cmax = swv(np.concatenate([np.full(R, -np.inf), H, np.full(R, -np.inf)]), 2 * R + 1).max(1)
    cmin = swv(np.concatenate([np.full(R, np.inf), Lo, np.full(R, np.inf)]), 2 * R + 1).min(1)
    g = k * tk - tk * 1e-6                                          # 소수 가격(0.05·0.02 틱) 반올림 오차 여유
    for t in range(R, L - R):
        if H[t] >= cmax[t] and H[t] > H[t - R:t].max() and Lo[t + 1:t + R + 1].min() <= H[t] - g and Lo[t - R:t].min() <= H[t] - g: hs.append(t)
        if Lo[t] <= cmin[t] and Lo[t] < Lo[t - R:t].min() and H[t + 1:t + R + 1].max() >= Lo[t] + g and H[t - R:t].max() >= Lo[t] + g: ls.append(t)
    return hs, ls


def study(key, name, mk, codes, trs, msgs_all, session, levels, rng):
    msgs = [(ms, tr, raw) for ms, tr, c, raw in msgs_all if tr in trs and c in codes]
    if key == 'FSTK': return {'key': key, 'name': name, 'why': '주식선물 기록 0줄 — 실전 접속(reach/rt.py --fx)·모의 접속 어느 쪽에서도 주식선물(H0ZF) 글이 안 옴(확인 불가)'}
    if len(msgs) < 200: return {'key': key, 'name': name, 'why': f'기록 {len(msgs)}줄 — 너무 적음(확인 불가)'}
    fx = FIXED.get(key); bases = ['auto'] + (fx or [])             # 주식선물은 첫 회(자동) 체결 크기를 보고 고정 기준을 붙임(②)
    lo_t, hi_t = (8 * 3600 + 45 * 60, 15 * 3600 + 45 * 60) if session == 'day' else (18 * 3600, 30 * 3600)
    res = {'key': key, 'name': name, 'n_msgs': len(msgs), 'codes': sorted(codes), 'bases': {}, 'A': [], 'B': []}
    t0 = time.time(); cpi = None; tk = None; tf = L = None; H = Lo = P = None
    bi = 0
    while bi < len(bases):
        basis = bases[bi]; bi += 1
        E, trades, mt = replay(msgs, key, mk, basis)
        if E is None: res['why'] = mt.get('why'); return res
        if tf is None:
            tr_in = [x for x in trades if lo_t <= x[0] < hi_t]
            if len(tr_in) < 50: res['why'] = f'세션 안 체결 {len(tr_in)}건 — 너무 적음(확인 불가)'; return res
            tf = int(tr_in[0][0]); L = int(tr_in[-1][0]) - tf + 1
            H, Lo, P = FT.secbars(tr_in, tf, L)
            cpi = mk(time.time).CI[0]; tk = tick_of(key, msgs, cpi)
            hi_i = int(np.nanargmax(H)); lo_i = int(np.nanargmin(Lo))
            zone = {'b': np.zeros(L, bool), 's': np.zeros(L, bool)}
            zone['b'][max(0, hi_i - PRE):min(L, hi_i + POST + 1)] = True; zone['s'][max(0, lo_i - PRE):min(L, lo_i + POST + 1)] = True
            hs, ls = turning(H, Lo, 180, 2, tk)
            nd = {'b': FT.next_delay(hs, L), 's': FT.next_delay(ls, L)}
            res.update({'from': hm(tf), 'to': hm(tf + L - 1), 'tick': tk, 'hi': float(np.nanmax(H)), 'hi_t': hm(tf + hi_i), 'lo': float(np.nanmin(Lo)), 'lo_t': hm(tf + lo_i),
                        'n_hi3': len(hs), 'n_lo3': len(ls), 'n_trades': len(tr_in), 'warm': WARM,
                        'hi_in_warm': bool(hi_i < WARM), 'lo_in_warm': bool(lo_i < WARM)})
            warm_ok = np.arange(L) >= WARM
            if fx is None:
                g, m = stk_grid([x[2] for x in tr_in]); bases += g
                res['fixed_from'] = f'체결 한 건 중앙값 {m:g}계약 × {"·".join(map(str, STK_MULT))} → {"·".join(map(str, g))}계약'
        res['bases'][str(basis)] = mt
        if not mt.get('n_ev'): continue
        for N in WINS:
            Bs, Ss = sums(E, tf, L, N); T = Bs + Ss
            with np.errstate(invalid='ignore', divide='ignore'): f = np.where(T > 1e-6, Bs / np.maximum(T, 1e-9), np.nan)
            for side in ('b', 's'):
                x0 = f if side == 'b' else 1 - f; Z = zone[side]
                for M in AVGS:
                    x = FP.avg(x0, M); xv = np.nan_to_num(x, nan=-1.0); ok = np.isfinite(x)
                    for X in levels:
                        st = FP.starts(x, X)
                        sa = [i for i in st if i >= WARM]                        # ① A 판정은 세션 첫 2분 넘음을 뺌
                        inz = [i for i in sa if Z[i]]; outz = [i for i in sa if not Z[i]]
                        zo, zi = ~Z & warm_ok, Z & warm_ok
                        mx_out = float(xv[zo].max()) if zo.any() else -1.0; mx_in = float(xv[zi].max()) if zi.any() else -1.0
                        a = {'basis': basis, 'win': N, 'avg': M, 'side': side, 'level': X, 'n': len(sa), 'n_in': len(inz), 'once': len(sa) == 1 and len(inz) == 1,
                             'only': len(sa) >= 1 and not outz, 'margin': round(X - max(mx_out, 0.0), 4), 'peak_in': round(max(mx_in, 0.0), 4), 'max_out': round(max(mx_out, 0.0), 4),
                             'n_warm': len(st) - len(sa)}
                        if inz: a['t'] = hm(tf + inz[0])
                        res['A'].append(a)
                        if not st or not ok.any(): continue
                        sig = np.array(st); base_idx = np.where(ok)[0]
                        for h in HZ:
                            hit = float((nd[side][sig] <= h).mean()); base = float((nd[side][base_idx] <= h).mean())
                            offs = rng.integers(1, L, size=NPERM)
                            sh = (sig[None, :] + offs[:, None]) % L
                            pr = (nd[side][sh] <= h).mean(1)
                            p = float((np.sum(pr >= hit) + 1) / (NPERM + 1))
                            res['B'].append({'basis': basis, 'win': N, 'avg': M, 'side': side, 'level': X, 'h': h, 'n_sig': len(st), 'hit': round(hit, 4), 'base': round(base, 4),
                                             'lift': round(hit / base, 3) if base > 0 else None, 'p': round(p, 5)})
        print(f'  {name} · 기준 {basis} 끝 · {time.time() - t0:.0f}초', flush=True)
    q = FT.bh([b['p'] for b in res['B']])
    for b, qq in zip(res['B'], q): b['q'] = round(qq, 5)
    return res


def md(R, A_, meta):
    sd = lambda s: '매수' if s == 'b' else '매도'; bs = lambda b: '자동(상위 1%)' if b == 'auto' else f'{b}계약'
    L_ = [f"# 선물 입출강도 1초~3분 연구 — {A_.day} {'낮' if A_.session == 'day' else '밤'} 세션 · 기준 {', '.join(f'{x * 100:.0f}%' for x in A_.lv)}", '',
          '5분·30분 뒤 등락은 계산하지 않음(2026-12-13 사용자 결정). 여유 = 기준 − 구역 밖 최고값(클수록 단단함). 표의 % 는 입출강도(매수 쪽, 저점은 매도 쪽).',
          f"'A. 하루 한 번'은 세션 첫 {WARM // 60}분(창·평균이 덜 찬 구간)의 넘음을 빼고 판정(2026-12-20 개선). 주식선물 고정 기준은 종목 체결 크기에 맞춤.",
          f"기록 파일 {meta['files']}개 · 쓰는 줄 {meta['lines']:,} · 코드별 줄: " + (' · '.join(f'{k} {v:,}' for k, v in meta['codes'].items()) or '없음(확인 불가)'),
          '받은 접속별 줄(실전 = 장중 도달 확률 수집기 접속 · 모의 = 관심 100칸 접속 — 같은 코드에 실전 기록이 있으면 실전만 씀): '
          + (' · '.join(f"{k} 실전 {v['real']:,}·모의 {v['mock']:,}" for k, v in (meta.get('srcs') or {}).items()) or '없음'), '']
    for r in R:
        L_ += [f"## {r['name']}", '']
        if r.get('why'): L_ += [f"- {r['why']}", '']; continue
        L_ += [f"- 구간 {r['from']}~{r['to']} · 체결 {r['n_trades']:,}건 · 최고 {r['hi']:g}({r['hi_t']}) · 최저 {r['lo']:g}({r['lo_t']}) · 3분 고점 {r['n_hi3']}개 · 3분 저점 {r['n_lo3']}개 · 틱 {r['tick']:g}",
               (f"- 고정 기준: {r['fixed_from']}" if r.get('fixed_from') else '- 고정 기준: 지수선물 고정값') + (' · 최고가가 첫 2분 안(구역이 덜 봄)' if r.get('hi_in_warm') else '') + (' · 최저가가 첫 2분 안' if r.get('lo_in_warm') else ''),
               '- 세력 기준별 맞추기: ' + ' · '.join(f"{bs(k if k == 'auto' else int(k))} 사건 {v.get('n_ev', 0):,}개(체결 맞춤 {v.get('match')})" for k, v in r['bases'].items()), '']
        for side, nm in (('b', '최고점(매수 쪽)'), ('s', '최저점(매도 쪽)')):
            A = [a for a in r['A'] if a['side'] == side]
            once = sorted([a for a in A if a['once']], key=lambda a: -a['margin']); only = sorted([a for a in A if a['only'] and not a['once']], key=lambda a: -a['margin'])
            L_ += [f"### {nm} — 딱 한 번 {len(once)}개 · 구역 안만 {len(only)}개 / 조합 {len(A)}개", '']
            if once or only:
                L_ += ['| 결과 | 세력 기준 | 창 | 평균 | 기준 | 넘은 때 | 넘은 수 | 구역 안 최고 | 구역 밖 최고 | 여유 |', '|' + '---|' * 10]
                for tag, lst in (('딱 한 번', once[:12]), ('구역 안만', only[:8])):
                    for a in lst:
                        L_.append(f"| {tag} | {bs(a['basis'])} | {a['win']}초 | {'그대로' if not a['avg'] else str(a['avg']) + '초'} | {a['level'] * 100:.0f}% | {a.get('t', '—')} | {a['n']} | "
                                  f"{a['peak_in'] * 100:.0f}% | {a['max_out'] * 100:.0f}% | {a['margin'] * 100:+.0f}%p |")
                L_.append('')
            else:
                best = sorted(A, key=lambda a: -(a['peak_in'] - a['max_out']))[:3]
                L_ += ['- 없음. 구역 안 최고가 구역 밖 최고보다 가장 높았던 조합: ' + '; '.join(f"{bs(a['basis'])}·{a['win']}초·{'그대로' if not a['avg'] else str(a['avg']) + '초'} 구역 안 {a['peak_in'] * 100:.0f}% vs 밖 {a['max_out'] * 100:.0f}%" for a in best), '']
        B = sorted([b for b in r['B'] if b['lift'] and b['lift'] > 1 and b['q'] < 0.10], key=lambda b: (b['q'], -b['lift']))
        L_ += [f"### 켜진 뒤 3분 안 고점·저점(우연 가려내기 q < 0.10) — {len(B)}개 / 검정 {len(r['B'])}개", '']
        if B:
            L_ += ['| 쪽 | 세력 기준 | 창 | 평균 | 기준 | 몇 초 안 | 켜짐 | 맞힘 | 아무 초 | 배수 | q |', '|' + '---|' * 11]
            for b in B[:15]:
                L_.append(f"| {sd(b['side'])} | {bs(b['basis'])} | {b['win']}초 | {'그대로' if not b['avg'] else str(b['avg']) + '초'} | {b['level'] * 100:.0f}% | {b['h']}초 | {b['n_sig']} | "
                          f"{b['hit'] * 100:.0f}% | {b['base'] * 100:.0f}% | {b['lift']:.2f} | {b['q']:.3f} |")
            L_.append('')
        else: L_ += ['- 없음(하루치로는 우연과 가르기 어려움)', '']
    return L_


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default='fx'); ap.add_argument('--day', required=True); ap.add_argument('--session', choices=['day', 'night'], default='day')
    ap.add_argument('--instr', default='all'); ap.add_argument('--levels', default='0.85'); ap.add_argument('--out', default='study_out'); ap.add_argument('--seed', type=int, default=20261216)
    A_ = ap.parse_args(); os.makedirs(A_.out, exist_ok=True)
    A_.lv = [float(x) for x in A_.levels.split(',') if x.strip()]
    rt.stkf_load()
    msgs, nf, dup, srcs = load(A_.src, A_.day, A_.session)
    print('기록 파일', nf, '· 쓰는 줄', len(msgs), '· 겹친 체결 뺌', dup, '· 코드별 실전·모의 줄', srcs, flush=True)
    rng = np.random.default_rng(A_.seed); R = []
    ins, seen = instruments(A_.day, A_.session, A_.instr, msgs)
    print('기록에 있는 코드(TR 앞 4자리 · 코드: 줄)', seen, flush=True)
    for key, name, mk, codes, trs in ins:
        R.append(study(key, name, mk, codes, trs, msgs, A_.session, A_.lv, rng))
    out = {'day': A_.day, 'session': A_.session, 'levels': A_.lv, 'files': nf, 'lines': len(msgs), 'dup': dup, 'codes': seen, 'srcs': srcs, 'res': R, 'built': time.strftime('%Y-%m-%d %H:%M:%S')}
    json.dump(out, open(os.path.join(A_.out, 'flowfut.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    L_ = md(R, A_, out); open(os.path.join(A_.out, 'flowfut.md'), 'w', encoding='utf-8').write('\n'.join(L_) + '\n')
    print('\n'.join(L_[:3]))


if __name__ == '__main__':
    main()

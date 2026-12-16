#!/usr/bin/env python3
"""입출강도 — 하루 가장 높은 수치가 장중 최고가에, 가장 낮은 수치가 장중 최저가에 나오는 조합 찾기.

2026-12-16 사용자: "목적은 실제 고점과 저점을 찾는 것, 가장 높은수치가 고점에 나오고 가장 낮은 수치가 저점에 나올수 있도록 조합을 찾아서 보고해"
(5분·30분 뒤 등락은 계산하지 않는다 — 보는 시간은 1초~3분: 최고가·최저가에 닿기 180초 전 ~ 닿은 뒤 60초를 '고점 자리'·'저점 자리'로 본다.)

하는 일(종목·날마다):
  ① 기록(rec = KRX, un = 통합)을 관심 100칸과 같은 덩어리 장부(xray/analyze.Stock)로 되돌려 큰 주문 사건을 종류별로 남김
     — 매도호가(a)·매수호가(b) × 진입(E)·취소(C)·덩어리 체결(T)·체결 건(F), 수량·처음 크기·5호가 안 여부. 초마다 걸려 있는 큰 주문 잔량(미분석 포함)도.
  ② 조합 = 세력 기준(전체·0.3·1·2·5·10억 원·1,000주) × 5/10호가 × 수량/건수 × 식 7가지 × 창 5~300초 × 창 안 활동 하한 3가지 + 잔량 비율(평균 1~300초)
     마다 1초 간격 '매수 쪽 %' 를 만들고
  ③ 그날 최댓값(±0.5%p 안 모든 초)이 전부 고점 자리 안인지(엄격), 한 번이라도 고점 자리에서 났는지(느슨), 고점 자리 최댓값보다 높은 초가 하루의 몇 %인지.
     최솟값·저점 자리도 같게. 같은 셈을 자리만 40번 아무 데로 옮겨서도(우연 기준) 함께 남김.
결과: study_out/flowpeak_<src>_<day>_<code>.json — 모으기·우연 가려내기는 받아서 따로.
한국투자·KRX 호출 없음, 저장소에 쓰지 않음."""
import argparse, array, json, multiprocessing, os, sys, time, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')]
import numpy as np                    # noqa: E402
import analyze as XA                  # noqa: E402
import rt                             # noqa: E402
import flowstudy as FS                # noqa: E402

LEAD, TAIL = 180, 60                  # 고점·저점 자리: 닿기 180초 전 ~ 닿은 뒤 60초(--lead·--tail 로 바꿈. 2026-12-16 사용자 "앞 30초 ~ 3분까지 다시 계산" → --lead 180 --tail -30 = 닿기 3분 전 ~ 30초 전)
TOUCH = 'all'                         # all = 그 값에 닿은 모든 때 · first = 처음 닿은 때만
K_SHIFT = 40                          # 자리를 아무 데로 옮겨 보는 횟수(우연 기준)
WARM = 30                             # 시작 뒤 30초는 보지 않음
TOL = 0.005                           # 최댓값·최솟값과 0.5%p 안이면 같은 값으로
WON = [0.0, 0.3e8, 1e8, 2e8, 5e8, 10e8]
TH_LAB = ['전체', '0.3억', '1억', '2억', '5억', '10억', '1,000주']
WINS = [5, 10, 20, 30, 60, 120, 180, 300]
MINQ = [0.0, 0.25, 0.5]
AVGS = [1, 5, 10, 30, 60, 120, 300]
# 통로: 0 aE 1 aC 2 aT 3 aF 4 bE 5 bC 6 bT 7 bF (a 매도호가 · b 매수호가 · E 진입 C 취소 T 큰 덩어리 체결 F 체결 건)
FORMS = [('판 식(진입+반대쪽 취소·체결)', [4, 1, 2], [0, 5, 6]), ('진입만', [4], [0]), ('진입+체결', [4, 2], [0, 6]), ('세력 주문 체결', [2], [6]),
         ('체결 건', [3], [7]), ('취소만', [1], [5]), ('진입+취소', [4, 1], [0, 5])]

REC = None
_step, _add, _consume, _cancel = XA.Stock.step, XA.Stock._add, XA.Stock._consume, XA.Stock._cancel


class Rec:
    def __init__(self, ths):
        self.ths = ths; self.nth = len(ths)
        self.sec = array.array('i'); self.ch = array.array('b'); self.in5 = array.array('b'); self.q = array.array('f'); self.o = array.array('f')
        self.t = 0; self.last = -1; self.k5 = {'a': None, 'b': None}; self.on = False
        self.sb_t = array.array('i'); self.sb_v = array.array('f')

    def add(self, s, kind, q, o, p):
        k = self.k5[s]
        i5 = 0 if k is None else int(p <= k if s == 'a' else p >= k)
        self.sec.append(self.t); self.ch.append((0 if s == 'a' else 4) + kind); self.in5.append(i5); self.q.append(q); self.o.append(o)

    def state(self, st, sec):
        """지금(이 걸음 전) 걸려 있는 큰 주문 잔량 — 문턱별 × (10호가, 5호가) × (매도, 매수). 미분석 덩어리도 넣음(미래에셋 세력 막대와 같게)"""
        n = self.nth; v = [0.0] * (n * 4); ths = self.ths
        if st.lv:
            for si, s in enumerate(('a', 'b')):
                m = XA.side(st.lv, s); ps = (sorted(m) if s == 'a' else sorted(m, reverse=True))[:10]
                for r_, p in enumerate(ps):
                    for c in st.ch[s].get(p, ()):
                        rem = c[0]
                        for ti in range(n):
                            if rem < ths[ti]: continue
                            v[ti * 4 + si] += rem
                            if r_ < 5: v[ti * 4 + 2 + si] += rem
        self.sb_t.append(sec); self.sb_v.extend(v)


def step(self, lv, fb, fs, t):
    R = REC
    if R is None: return _step(self, lv, fb, fs, t)
    sec = max(int(t), R.last)
    if sec > R.last:
        if R.last >= 0: R.state(self, R.last)
        R.last = sec
    R.t = sec
    for s in ('a', 'b'):
        m0, m1 = XA.side(self.lv, s), XA.side(lv, s)
        if not m0 or not m1: R.k5[s] = None
        elif s == 'a': R.k5[s] = max(sorted(m0)[:5][-1], sorted(m1)[:5][-1])
        else: R.k5[s] = min(sorted(m0, reverse=True)[:5][-1], sorted(m1, reverse=True)[:5][-1])
    for s, fills in (('a', fb), ('b', fs)):
        for p, f in fills.items():
            if f > 0: R.add(s, 3, f, f, p)
    R.on = True
    try: return _step(self, lv, fb, fs, t)
    finally: R.on = False


def add(self, s, p, x, kind='n'):
    R = REC
    if R is not None and R.on and kind == 'n': R.add(s, 0, x, x, p)
    return _add(self, s, p, x, kind)


def consume(self, s, p, f):
    out = _consume(self, s, p, f); R = REC
    if R is not None and R.on:
        for take, orig in out: R.add(s, 2, take, orig, p)
    return out


def cancel(self, s, p, c):
    out = _cancel(self, s, p, c); R = REC
    if R is not None and R.on:
        for take, orig in out: R.add(s, 1, take, orig, p)
    return out


XA.Stock.step, XA.Stock._add, XA.Stock._consume, XA.Stock._cancel = step, add, consume, cancel


def replay(msgs, code, ths):
    global REC
    clk = [0.0]; rt.XS['xs'] = {code: {'m': 'q', 'v': 1000, 'n': 5}}
    XB = rt.XRBoard(clock=lambda: clk[0]); XB.boot(); XB.set_want({code})
    REC = R = Rec(ths)
    try:
        for ms, tr, r in msgs:
            clk[0] = ms / 1000.0; XB.on(tr, r)
        clk[0] += 10
        if code in XB.st: XB.drain(code, force=True)
        st = XB.st.get(code)
        if st is not None and R.last >= 0: R.state(st, R.last)
    finally: REC = None
    q = st.q if st is not None else {}
    meta = {'match': round(q['trade_vol'] / q['acml_vol'], 4) if q and q.get('acml_vol') else None, 'resync': q.get('resync') if q else None, 'hc': dict(XB.hc), 'err': XB.err}
    return R, meta


def zone(ts, T0, N):
    d = np.zeros(N + 2)
    for t in ts:
        a = max(0, t - T0 - LEAD); b = min(N, t - T0 + TAIL)
        if b >= a: d[a] += 1; d[b + 1] -= 1
    return np.cumsum(d)[:N + 1] > 0


def bits(a): return int(sum(1 << i for i, x in enumerate(a) if x))


def study(args_, code, name):
    t_start = time.time(); day, src = args_.day, args_.src
    T0, T1 = FS.hms(args_.t_from.replace(':', '') + '00'), FS.hms(args_.t_to.replace(':', '') + '00'); N = T1 - T0
    msgs, trades = FS.load(args_.xd, day, code, src=src)
    tr = [(t, p, v) for t, p, v in trades if T0 <= t <= T1 and p > 0]
    if len(tr) < 300: return {'code': code, 'name': name, 'day': day, 'src': src, 'skip': f'체결 {len(tr)}건'}
    px0 = tr[0][1]; ths = [w / px0 for w in WON] + [1000.0]
    R, meta = replay(msgs, code, ths); del msgs
    P = np.array([p for _, p, _ in tr]); TT = np.array([t for t, _, _ in tr])
    H, L = float(P.max()), float(P.min()); th_ = sorted(set(TT[P == H].tolist())); tl_ = sorted(set(TT[P == L].tolist()))
    zh, zl = zone(th_ if TOUCH == 'all' else th_[:1], T0, N), zone(tl_ if TOUCH == 'all' else tl_[:1], T0, N)
    rng = np.random.default_rng(zlib.crc32(f'{day}{code}{src}'.encode())); offs = [0] + rng.integers(900, N + 1 - 900, K_SHIFT).tolist()
    ZHb = np.stack([np.roll(zh, o) for o in offs]); ZLb = np.stack([np.roll(zl, o) for o in offs]); ZHf, ZLf = ZHb.astype(np.float32), ZLb.astype(np.float32)
    EV = np.arange(N + 1) >= WARM
    NI, PI = -np.inf, np.inf

    def ev(x):
        v = np.isfinite(x) & EV; nv = int(v.sum())
        if nv < 600: return None
        xs = np.sort(x[v]); mx, mn = float(xs[-1]), float(xs[0])
        if mx - mn < 1e-9: return None
        top = v & (x >= mx - TOL); bot = v & (x <= mn + TOL); tc, bc = float(top.sum()), float(bot.sum()); tf, bf = top.astype(np.float32), bot.astype(np.float32)
        ih, il, jh, jl = ZHf @ tf, ZLf @ bf, ZHf @ bf, ZLf @ tf                       # 바로(최대→고점 자리, 최소→저점 자리) · 거꾸로(최소→고점 자리, 최대→저점 자리)
        xh, xl = np.where(v, x, NI), np.where(v, x, PI); vf = v.astype(np.float32); nzh, nzl = ZHf @ vf, ZLf @ vf

        def rank_(Zb, nz, hi):
            """자리 안 최댓값(hi) 또는 최솟값 이상(이하)인 '자리 밖' 초의 비율 — 0 이면 자리 값이 그날 으뜸. 같은 값(100%·0% 로 붙는 조합)은 넘은 것으로 셈"""
            if hi: z = np.where(Zb, xh, NI).max(1); allc = nv - np.searchsorted(xs, z, 'left'); inc = (Zb & (xh >= z[:, None])).sum(1)
            else: z = np.where(Zb, xl, PI).min(1); allc = np.searchsorted(xs, z, 'right'); inc = (Zb & (xl <= z[:, None])).sum(1)
            e = np.where(nz > 0, (allc - inc) / np.maximum(1.0, nv - nz), 1.0)
            return [round(float(e[0]), 4), round(float((e[1:] <= e[0] + 1e-12).mean()), 3), round(float(np.median(e[1:])), 4)]
        eh, el, fh, fl = rank_(ZHb, nzh, True), rank_(ZLb, nzl, False), rank_(ZHb, nzh, False), rank_(ZLb, nzl, True)
        return [bits(ih >= tc - 0.5), bits(ih > 0.5), eh[0], eh[1], bits(il >= bc - 0.5), bits(il > 0.5), el[0], el[1],
                nv, int(np.argmax(top)) + T0, int(np.argmax(bot)) + T0, round(mx, 4), round(mn, 4), int(tc), int(bc),
                bits(jh >= bc - 0.5), bits(jl >= tc - 0.5), fh[0], fh[1], fl[0], fl[1], eh[2], el[2], fh[2], fl[2]]

    sec = np.frombuffer(R.sec, dtype=np.int32) - T0; ch = np.frombuffer(R.ch, dtype=np.int8); i5 = np.frombuffer(R.in5, dtype=np.int8) > 0
    q = np.frombuffer(R.q, dtype=np.float32).astype(float); o = np.frombuffer(R.o, dtype=np.float32).astype(float)
    ok = (sec >= 0) & (sec <= N); keys, rows = [], []
    for ti, th in enumerate(ths):
        m_th = ok & (o >= th)
        for lv in (10, 5):
            m_lv = m_th & (i5 if lv == 5 else True)
            for unit in ('수량', '건수'):
                cum = []
                for c in range(8):
                    m = m_lv & (ch == c)
                    cum.append(np.cumsum(np.bincount(sec[m], weights=(q[m] if unit == '수량' else None), minlength=N + 1).astype(float)))
                for fi, (fn, up, dn) in enumerate(FORMS):
                    if fn == '체결 건' and lv == 5: continue                      # 체결은 늘 맨 앞 호가 — 10호가와 같음
                    A = sum(cum[c] for c in up); B = sum(cum[c] for c in dn)
                    for w in WINS:
                        a = A.copy(); a[w:] -= A[:-w]; b = B.copy(); b[w:] -= B[:-w]; d = a + b; pos = d > 0
                        if pos.sum() < 600: continue
                        dq = np.quantile(d[pos], MINQ[1:]); r_ = np.divide(a, d, out=np.full(N + 1, np.nan), where=pos)
                        for mi, mq in enumerate(MINQ):
                            x = r_ if mi == 0 else np.where(d >= dq[mi - 1], r_, np.nan)
                            e = ev(x)
                            if e: keys.append([ti, lv, unit, fi, w, mq]); rows.append(e)
    # 잔량 비율(걸려 있는 큰 주문 매수 쪽 ÷ 양쪽)
    if len(R.sb_t):
        st_ = np.frombuffer(R.sb_t, dtype=np.int32) - T0; sv = np.frombuffer(R.sb_v, dtype=np.float32).reshape(len(st_), -1).astype(float)
        idx = np.searchsorted(st_, np.arange(N + 1), 'right') - 1; has = idx >= 0; idx = np.clip(idx, 0, len(st_) - 1)
        for ti in range(len(ths)):
            for li, lv in enumerate((10, 5)):
                a = sv[idx, ti * 4 + li * 2]; b = sv[idx, ti * 4 + li * 2 + 1]; d = a + b; pos = has & (d > 0)
                r_ = np.divide(b, d, out=np.full(N + 1, np.nan), where=pos)
                cv = np.concatenate([[0.0], np.cumsum(np.where(pos, r_, 0.0))]); cn = np.concatenate([[0.0], np.cumsum(pos.astype(float))])
                for M in AVGS:
                    j = np.arange(N + 1); j0 = np.maximum(0, j + 1 - M); s_ = cv[j + 1] - cv[j0]; n_ = cn[j + 1] - cn[j0]
                    x = np.divide(s_, n_, out=np.full(N + 1, np.nan), where=n_ >= max(1, M / 2))
                    e = ev(x)
                    if e: keys.append([ti, lv, '잔량', -1, M, 0.0]); rows.append(e)
    hh = lambda t: f'{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}'
    return {'code': code, 'name': name, 'day': day, 'src': src, 'from': args_.t_from, 'to': args_.t_to, 'N': N, 'T0': T0, 'px0': px0, 'ths': [round(x, 1) for x in ths],
            'hi': {'px': H, 'first': hh(th_[0]), 'last': hh(th_[-1]), 'touch_sec': len(th_), 'zone': int(zh.sum())}, 'lo': {'px': L, 'first': hh(tl_[0]), 'last': hh(tl_[-1]), 'touch_sec': len(tl_), 'zone': int(zl.sum())},
            'lead': LEAD, 'tail': TAIL, 'touch': TOUCH, 'trades': len(tr), 'events': len(R.sec), 'meta': meta, 'K': K_SHIFT, 'keys': keys, 'rows': rows, 'sec': round(time.time() - t_start, 1)}


def run(a):
    args_, code, name = a
    try: out = study(args_, code, name)
    except Exception as e:
        import traceback; out = {'code': code, 'name': name, 'day': args_.day, 'src': args_.src, 'skip': f'오류 {type(e).__name__}: {e}', 'tb': traceback.format_exc()[-800:]}
    os.makedirs(args_.out, exist_ok=True)
    json.dump(out, open(os.path.join(args_.out, f'flowpeak_{args_.src}_{args_.day}_{code}.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print(code, name, out.get('skip') or f"조합 {len(out['keys'])} · 사건 {out['events']} · 고점 {out['hi']['px']:.0f} {out['hi']['first']} · 저점 {out['lo']['px']:.0f} {out['lo']['first']} · {out['sec']}초", flush=True)
    return code


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xd', default='xd'); ap.add_argument('--day', required=True); ap.add_argument('--src', default='rec', choices=['rec', 'un'])
    ap.add_argument('--codes', default='all'); ap.add_argument('--from', dest='t_from', default='09:00'); ap.add_argument('--to', dest='t_to', default='15:20')
    ap.add_argument('--jobs', type=int, default=4); ap.add_argument('--out', default='study_out')
    ap.add_argument('--lead', type=int, default=180); ap.add_argument('--tail', type=int, default=60); ap.add_argument('--touch', default='all', choices=['all', 'first'])
    A = ap.parse_args()
    global LEAD, TAIL, TOUCH
    LEAD, TAIL, TOUCH = A.lead, A.tail, A.touch
    import glob
    paths = sorted(glob.glob(os.path.join(A.xd, A.src, A.day, '*.csv.gz'))); cnt = {}
    for line in XA.read_lines(paths):
        if line[:2] == 'T,':
            c = line.split(',', 3)[2]; cnt[c] = cnt.get(c, 0) + 1
    codes = sorted(cnt, key=lambda c: -cnt[c]) if A.codes == 'all' else [c for c in A.codes.split(',') if c]
    names = {}
    try: names = {x[0]: x[1] for x in json.load(open(os.path.join(ROOT, 'docs', 'watch', 'data', 'master.json'), encoding='utf-8'))['s']}
    except Exception: pass
    print(A.src, A.day, A.t_from, '~', A.t_to, '자리', -LEAD, '~', TAIL, TOUCH, '종목', codes, flush=True)
    todo = [(A, c, names.get(c, c)) for c in codes]
    if A.jobs > 1 and len(todo) > 1:
        with multiprocessing.Pool(A.jobs, maxtasksperchild=1) as p: list(p.imap_unordered(run, todo))
    else:
        for x in todo: run(x)
    print('끝.')


if __name__ == '__main__':
    main()

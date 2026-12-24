#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""입출·세력·체결강도 기능 평가용 — 판 계산을 원문으로 다시 돌려 세 막대의 1초 값을 그대로 내놓음(손 실행만).

2026-12-24 사용자 "입출 세력 체결 강도 기능 평가" → 선택: 전부(예측력 · 화면 읽기·알림 · 가동률·정확도 + 신호 뒤 3분 안 값 움직임)
  · 새 날 6거래일(12/16~12/23) · 채점 기준 둘 다(판에 보이는 값 그대로 + 10종목 모두 새 기본 '전체') · 종목만(선물 뺌).
보는 시간은 1초~3분만(5분·30분 뒤 등락은 계산하지 않는다 — 사용자 규칙 2026-12-13). 이 파일은 값만 내놓고 채점은 따로(xray/floweval_agg.py).

  · 다시 돌리기 = 맞힘 점수 작업과 같은 것(xray/flowhit.replay_day — 그날 통합 원문을 판 XRBoard 에 처음부터 다시 넣고, 수집 작업이 넘어간 때는 장부를 새로).
      매 초(그 초 끝) 판 XRBoard.one 과 같은 식으로 세 값을 적음:
        입출강도 fl = flowhit 의 300초 창 그대로(판 fl 과 같음)
        세력강도 f  = '전체' 조건이면 10호가 전체 잔량 매수 쪽 비율의 60초 평균(호가가 바뀐 초마다 하나, 안 바뀐 초는 앞 값), 그 밖은 기준 넘는 주문 잔량의 매수 쪽 비율
        체결강도 tr = 최근 300초 체결 가운데 매수 체결 비율(체결 목록에 붙을 때마다 받아 두고 300초 창을 밀어 가며 더함)
      2분 넘게 새 호가가 없던 초는 값 없음(판의 낡은 값 규칙 · flowhit 과 같음). --check N 이면 N초마다 판 one() 값과 같은지 대 봄.
  · 조건 묶음(--scn): cur = 그날 판 설정 그대로(맞힘 점수 기록 docs/watch/data/fh 의 set — 종목별로 따로 정한 기준 포함)
                      a   = 모든 종목 새 기본 '전체'(입출 5호가 300초 · 세력 10호가 잔량 60초 평균)
                      old = 모든 종목 옛 기본(전 한 달 하루 평균 거래대금의 0.05% 이상 주문 · 10호가)
  · 내놓는 것: <out>/floweval_<날짜>_<scn>.npz — 종목마다 fl·f·tr(1초, 천분율 int16, 없음 −1) · H·L·P(1초 체결 최고·최저·마지막) · V(1초 체결량)
               <out>/floweval_<날짜>_<scn>.json — 종목별 설정·체결 맞춤·다시 맞춤·판을 새로 시작한 때·판 값과 대 본 결과
한국투자·KRX 호출·키 없음(중계 공개 읽기 /last 만 — 평균 거래대금, 안 되면 날짜별 기록 목록 값), 저장소에 쓰지 않음, 수집 작업(watch-rt)에는 손대지 않음.

  python xray/floweval.py --days 2026-12-16 --un <원문 폴더> --scn cur,a,old [--codes a,b] [--check 600] [--out eval_out]
  python xray/floweval.py --selftest
"""
import argparse, glob, heapq, json, os, sys, time
from collections import deque

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p_ in (ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')):
    if p_ not in sys.path: sys.path.insert(0, p_)
import vph                            # noqa: E402
vph.load_rt()
import numpy as np                    # noqa: E402
import flowhit as FH                  # noqa: E402
import flowturn as FT                 # noqa: E402

T_FROM, T_TO = FH.T_FROM, FH.T_TO     # 09:00:00 ~ 15:20:00
L = T_TO - T_FROM
FH_DIR = os.path.join(ROOT, 'docs', 'watch', 'data', 'fh')


def log(*a): print(*a, flush=True)


class TrWin(deque):
    """S_.tr 자리에 — 판의 체결 목록과 똑같이 움직이고(popleft·반복 그대로), 붙을 때마다 300초 합에도 넣음.
    판 식: tb = Σ 매수 체결(거래소 초 > t0 − W), ts = Σ 매도 체결 → tb / (tb + ts). 수량은 주식 수라 더하고 빼도 어긋나지 않음."""
    def __init__(self, it=()):
        super().__init__(); self.h = []; self.b = 0.0; self.s = 0.0; self.n = 0
        for e in it: self.append(e)

    def append(self, e):
        super().append(e); heapq.heappush(self.h, (e[0], self.n, e[1], e[2])); self.n += 1; self.b += e[1]; self.s += e[2]

    def val(self, t0, W):
        cut = t0 - W
        while self.h and self.h[0][0] <= cut:
            _, _, b, s = heapq.heappop(self.h); self.b -= b; self.s -= s
        d = self.b + self.s
        return (self.b / d) if d > 0 else None


def f_now(rt, XB, c, S_):
    """세력강도 — 판 XRBoard.one 과 같은 식(전체 조건이면 fq 에 이 초 값을 적고 60초 평균)"""
    o = XB.cfg.get(c) or rt.XB_DEF; t0 = S_.t
    if o['m'] != 'a':
        if not S_.th: return None
        return S_.force(S_.lv, S_.th, top=S_.lvn)[0]
    XA = XB.XA; tot = {}
    for s_ in ('a', 'b'):
        m = XA.side(S_.lv, s_); tot[s_] = sum(m[k] for k in sorted(m, reverse=(s_ == 'b'))[:10])
    d_ = tot['a'] + tot['b']; fq = S_.fq; A_ = rt.XB_FAVG
    if d_ > 0 and (not fq or fq[-1][0] < t0): fq.append((t0, tot['b'] / d_))
    while len(fq) > 1 and fq[1][0] <= t0 - A_: fq.popleft()
    w_ = v_ = 0.0
    for i_, (ts_, r_) in enumerate(fq):
        e_ = fq[i_ + 1][0] if i_ + 1 < len(fq) else t0 + 1; d1 = e_ - max(ts_, t0 - A_ + 1)
        if d1 > 0: w_ += d1; v_ += r_ * d1
    return v_ / w_ if w_ >= A_ // 2 else None


def day_xs(day, scn, codes_all):
    """조건 묶음 → 중계 /xs 꼴 설정. cur = 그날 맞힘 점수 기록의 set(없으면 그 종목은 기본 '전체')"""
    if scn == 'a': return {}
    if scn == 'old': return {c: dict(vph.load_rt().XB_OLD) for c in codes_all}
    xs = {}
    for p in glob.glob(os.path.join(FH_DIR, '[0-9A-Z]*.json')):
        c = os.path.basename(p)[:-5]
        if c == 'index': continue
        try: st = (json.load(open(p, encoding='utf-8'))['days'].get(day) or {}).get('set')
        except Exception: st = None
        if isinstance(st, dict) and st.get('m') in ('p', 'w', 'q'): xs[c] = {'m': st['m'], 'v': st['v'], 'n': st['n']}
    return xs


def adv_now():
    """평균 거래대금 — 맞힘 점수 작업과 같은 곳(중계 지금 값 → 날짜별 기록 목록). 중계에 못 닿으면 목록 값만"""
    try: return FH.settings()[1]
    except Exception as e:
        log('중계에 못 닿음 — 날짜별 기록 목록의 평균 거래대금만 씀', type(e).__name__)
        return {c: float(v) for c, (v, _d) in vph.Store(vph.OUT).adv.items()}


def replay(rt, groups, xs, adv, codes=None, check=0):
    """하루 → 종목마다 fl·f·tr(1초, 0~1, 없으면 NaN) · 체결 · 메타"""
    f_ = {}; tr_ = {}; chk = {'n': 0, 'bad_f': 0, 'bad_tr': 0, 'ex': []}

    def on_sec(s, XB):
        W = XB.XA.W; i = s - T_FROM
        for c, S_ in list(XB.st.items()):
            if not isinstance(S_.tr, TrWin): S_.tr = TrWin(S_.tr)
            if S_.lv is None or S_.t is None: continue
            try: fv = f_now(rt, XB, c, S_)                     # 판은 매 초 one() 을 불러 fq 를 채움 — 낡은 초에도 그대로
            except Exception: fv = None
            if s - S_.t > FH.STALE: continue
            tv = S_.tr.val(S_.t, W)
            if fv is not None:
                a = f_.get(c)
                if a is None: a = f_[c] = np.full(L, np.nan)
                a[i] = round(float(fv), 3)
            if tv is not None:
                a = tr_.get(c)
                if a is None: a = tr_[c] = np.full(L, np.nan)
                a[i] = round(float(tv), 3)
            if check and i % check == 0:
                o = XB.one(c); chk['n'] += 1
                rf = None if fv is None else round(float(fv), 3); rt_ = None if tv is None else round(float(tv), 3)
                bf = o is None or o.get('f') != rf; bt = o is None or o.get('tr') != rt_
                chk['bad_f'] += bf; chk['bad_tr'] += bt
                if (bf or bt) and len(chk['ex']) < 8: chk['ex'].append((c, FH.hm(s), rf, None if o is None else o.get('f'), rt_, None if o is None else o.get('tr')))
    fl, trades, meta = FH.replay_day(rt, groups, xs, adv, codes, check, on_sec)
    meta['check2'] = chk
    return fl, f_, tr_, trades, meta


def secvol(trades):
    V = np.zeros(L, np.float32)
    for t, _p, v in trades:
        i = t - T_FROM
        if 0 <= i < L: V[i] += v
    return V


def pm(a):
    """0~1 값(NaN 없음) → 천분율 int16(없음 −1)"""
    if a is None: return np.full(L, -1, np.int16)
    x = np.where(np.isfinite(a), np.round(np.nan_to_num(a) * 1000), -1)
    return x.astype(np.int16)


def run(days, un, out, scns, codes=None, check=0):
    rt = vph.load_rt(); adv = adv_now(); os.makedirs(out, exist_ok=True)
    log('평균 거래대금 아는 종목', sum(1 for v in adv.values() if v))
    for day in days:
        paths = sorted(glob.glob(os.path.join(un, f'un_{day}_*.csv.gz'))) if un else []
        groups = vph.job_groups(paths, lambda b: b.split('_')[2])
        if not groups: log(day, '통합 원문 없음 — 확인 불가'); continue
        try: idx_codes = (json.load(open(os.path.join(FH_DIR, 'index.json'), encoding='utf-8')).get('codes') or {})
        except Exception: idx_codes = {}
        want = set(codes) if codes else ({c for c, ds in idx_codes.items() if day in ds} or None)
        for scn in scns:
            xs = day_xs(day, scn, sorted(want) if want else sorted(adv))
            t0 = time.time(); fl, f_, tr_, trades, meta = replay(rt, groups, xs, adv, want, check)
            arr = {}; info = {'day': day, 'scn': scn, 'resets': meta['resets'], 'reset_s': [int(x) for x in meta['reset_s']], 'jobs': len(groups), 'lines': meta['n'], 'err': meta['err'],
                              'check_fl': {k: meta['check'][k] for k in ('n', 'bad')}, 'check_f_tr': {k: meta['check2'][k] for k in ('n', 'bad_f', 'bad_tr')}, 'check_ex': [list(x) for x in meta['check']['ex']] + [list(x) for x in meta['check2']['ex']],
                              'codes': {}}
            for c in sorted(set(fl) | set(f_) | set(tr_) | set(trades)):
                if want and c not in want: continue
                tr = trades.get(c) or []
                if not tr: continue
                H, Lo, P = FT.secbars(tr, T_FROM, L)
                arr[f'{c}_fl'] = pm(fl.get(c)); arr[f'{c}_f'] = pm(f_.get(c)); arr[f'{c}_tr'] = pm(tr_.get(c))
                arr[f'{c}_H'] = H.astype(np.float32); arr[f'{c}_L'] = Lo.astype(np.float32); arr[f'{c}_P'] = P.astype(np.float32); arr[f'{c}_V'] = secvol(tr)
                q_ = meta['qual'].get(c) or {}
                info['codes'][c] = {'set': meta['cfg'].get(c), 'adv': adv.get(c), 'ok': q_.get('ok'), 'rs': q_.get('rs'), 'trades': len(tr),
                                    'n': {k: int((arr[f'{c}_{k}'] >= 0).sum()) for k in ('fl', 'f', 'tr')}}
            np.savez_compressed(os.path.join(out, f'floweval_{day}_{scn}.npz'), **arr)
            json.dump(info, open(os.path.join(out, f'floweval_{day}_{scn}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            log(day, scn, '종목', len(info['codes']), '· 작업', len(groups), '· 판 새로', meta['resets'], '· 계산 오류', meta['err'],
                '· 판 값과 대 봄 fl', meta['check']['n'], '다름', meta['check']['bad'], '· f·tr', meta['check2']['n'], '다름', meta['check2']['bad_f'], meta['check2']['bad_tr'], meta['check2']['ex'][:3], f'· {time.time() - t0:.0f}초')
            for c, o in info['codes'].items(): log('   ', c, o['set'], '맞춤', o['ok'], '다시 맞춤', o['rs'], '값 있는 초', o['n'])
    return 0


def selftest():
    R_ = []
    def ok(c, m): R_.append(bool(c)); print(('PASS ' if c else 'FAIL ') + m)
    rng = np.random.default_rng(3); w = TrWin(); ev = []
    for i in range(400):
        t = int(rng.integers(0, 2000)); b = float(rng.integers(0, 4)) * 10; s = float(rng.integers(0, 4)) * 10
        e = (t, b, s); ev.append(e); w.append(e)
    allok = True
    for t0 in sorted(rng.integers(0, 2600, 50)):
        tb = sum(x[1] for x in ev if x[0] > t0 - 300); ts = sum(x[2] for x in ev if x[0] > t0 - 300)
        exp = (tb / (tb + ts)) if tb + ts > 0 else None; got = w.val(int(t0), 300)
        allok &= (exp is None and got is None) or (exp is not None and got is not None and abs(exp - got) < 1e-12)
    ok(allok, '체결강도 300초 창(밀어 가며 더하기) = 판 식(그때마다 다 더하기)')
    ok(len(w) == 400 and list(w)[:3] == ev[:3], 'TrWin: 판 목록 그대로')
    w.popleft(); ok(len(w) == 399, 'TrWin: popleft 그대로')
    a = np.array([0.5, np.nan, 0.0, 1.0, 0.1234]); p = pm(np.concatenate([a, np.full(L - 5, np.nan)]))
    ok(p[:5].tolist() == [500, -1, 0, 1000, 123] and p.dtype == np.int16 and int((p[5:] == -1).all()), '천분율 저장(없음 −1)')
    ok(pm(None).shape == (L,) and int((pm(None) == -1).all()), '값 없는 종목')
    v = secvol([(T_FROM, 100.0, 5.0), (T_FROM, 100.0, 2.0), (T_FROM + 3, 101.0, 1.0), (T_TO + 5, 1.0, 9.0)]); ok(v[0] == 7 and v[3] == 1 and v.sum() == 8, '1초 체결량')
    ok(day_xs('2026-12-16', 'a', ['X']) == {} and day_xs('2026-12-16', 'old', ['X', 'Y']) == {'X': {'m': 'p', 'v': 0.05, 'n': 10}, 'Y': {'m': 'p', 'v': 0.05, 'n': 10}}, "조건 묶음 a · old")
    print(f'{sum(R_)}/{len(R_)}')
    return 0 if all(R_) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--days', default=''); ap.add_argument('--un', default=''); ap.add_argument('--out', default='eval_out')
    ap.add_argument('--scn', default='cur,a,old'); ap.add_argument('--codes', default=''); ap.add_argument('--check', type=int, default=0)
    ap.add_argument('--selftest', action='store_true')
    A = ap.parse_args()
    if A.selftest: return selftest()
    days = [d.strip() for d in A.days.split(',') if d.strip()]
    scns = [s.strip() for s in A.scn.split(',') if s.strip() in ('cur', 'a', 'old')]
    codes = {c.strip() for c in A.codes.split(',') if c.strip()} or None
    if not days or not scns: log('날짜·조건 묶음 없음'); return 0
    return run(days, A.un, A.out, scns, codes, A.check)


if __name__ == '__main__':
    sys.exit(main())

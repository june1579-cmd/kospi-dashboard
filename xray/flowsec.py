"""초 단위 입출강도(2026-12-13 사용자 "초단위로 다시계산" → 답 "5초 10초 20초 30초 40초 50초 60초 내에 최대 %, 주식수별").

  · 기록·계산은 xray/flowstudy.py 와 같다(관심 100칸 XRBoard ← analyze.Stock, 세력 기준 'q' 주식 수, 5호가 안·10호가 전체).
    세력 주문 사건을 하루치 모두 모으되(analyze.W 를 하루보다 길게 두어 지우지 않음) 사건마다 '판이 그 사건을 안 초'
    (그때까지 받은 글의 가장 늦은 거래소 시각 — 체결이 늦게 오면 최대 1.5초 기다림)도 함께 적는다.
  · 초 t 의 N초 창 입출강도 = t초 끝까지 판이 안 사건 중 거래소 시각이 (t-N, t] 인 것의 (매수 쪽 ÷ 양쪽 합).
    N = 5·10·20·30·40·50·60초(비교용 300초 = 앞 계산의 5분 창).
  · 검산: 같은 사건으로 앞 계산(flowstudy.replay, 10초마다·5분 창)의 값을 다시 만들어 한 기준에서 맞는지 본다.
  · 고점·저점(구간 안 체결가 최고·최저에 처음 닿은 초) 직전 60초(그 초 바로 앞까지)에서 N초 창의 최대 %(고점은 매수 쪽,
    저점은 매도 쪽)와 몇 초 전, 같은 % 이상이 오후 동안 몇 번 켜졌는지(읽을 값이 없거나 10%p 넘게 내려가면 꺼짐).
  · 90% 이상 쏠림이 켜진 초부터 N초 안 중간값 등락(끝·최대 상승·최대 하락, bp) — 우연 가려내기: 켜진 초들을 통째로 밀어(구간 안에서 돌려)
    1,000번, 여러 번 본 것은 Benjamini–Hochberg 로 다시 봄.
  · 결과: --out 폴더의 flowsec.json·flowsec.md. 한국투자·KRX 호출 없음.
"""
import argparse, collections, json, math, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')]
import numpy as np                    # noqa: E402
import analyze as XA                  # noqa: E402
import rt                             # noqa: E402
import flowstudy as FS                # noqa: E402

SHARES = [100, 300, 500, 1000, 2000, 3000, 5000, 7600, 9200, 12000, 15000, 20000, 30000, 50000]
WINS = [5, 10, 20, 30, 40, 50, 60, 300]
SHORT = [w for w in WINS if w <= 60]
LEAD = 60                             # 고점·저점 직전 60초 안에서 최대
HI = 0.90                             # 쏠림 = 90% 이상
GAP = 0.10                            # 10%p 넘게 내려가면 꺼짐
CHECK = 9200                          # 검산할 기준


class _Rec(collections.deque):
    """S_.ev 대신 — 사건이 들어온 순간의 '판의 지금 초'를 함께 적는다"""
    def __init__(self, it, sink, cur):
        super().__init__(it); self.sink = sink; self.cur = cur

    def append(self, x):
        super().append(x); self.sink.append((x, self.cur[0]))


def events(msgs, code, shares):
    """한 세력 기준으로 처음부터 — 사건 배열 [거래소 초, 판이 안 초, 5호가 매수, 5호가 매도, 10호가 매수, 10호가 매도]"""
    clk, cur, sink = [0.0], [-1], []
    rt.XS['xs'] = {code: {'m': 'q', 'v': shares, 'n': 5}}
    W0 = XA.W; XA.W = 10 ** 7                                  # 사건을 지우지 않게(하루치 다 남김)
    try:
        XB = rt.XRBoard(clock=lambda: clk[0]); XB.boot(); XB.set_want({code})
        hooks = [0]

        def hook():
            s = XB.st.get(code)
            if s is not None and not isinstance(s.ev, _Rec): s.ev = _Rec(s.ev, sink, cur); hooks[0] += 1
            return s
        S_ = hook()
        for ms, tr, r in msgs:
            clk[0] = ms / 1000.0
            if r[1]:
                t = FS.hms(r[1])
                if t > cur[0]: cur[0] = t
            XB.on(tr, r)
            s = XB.st.get(code)
            if s is not S_ or (s is not None and not isinstance(s.ev, _Rec)): S_ = hook()
        clk[0] += 10
        if code in XB.st: XB.drain(code, force=True)
        E = np.array([[x[0], tk, x[9], x[10], x[1], x[2]] for x, tk in sink], dtype=float).reshape(-1, 6)
        q = S_.q if S_ else {}
        return E, {'match': round(q['trade_vol'] / q['acml_vol'], 4) if q and q.get('acml_vol') else None, 'err': XB.err, 'hooks': hooks[0],
                   'n5': int(((E[:, 2] + E[:, 3]) > 0).sum()), 'n5_b': int((E[:, 2] > 0).sum()), 'n5_s': int((E[:, 3] > 0).sum()),
                   'n10': int(((E[:, 4] + E[:, 5]) > 0).sum())}
    finally:
        XA.W = W0


def series(E, tf, L, lv, N, s_off=0, e_off=0):
    """1초마다 N초 창 입출강도(매수 쪽 0~1, 사건이 없으면 NaN). 칸 i = 초 tf+i 끝까지 판이 안 사건 중 거래소 초가 (t-N, t] 인 것.
    (s_off=1, N=300 이면 앞 계산 replay 의 '그 초가 되기 전' 값)"""
    if not len(E): return np.full(L, np.nan)
    b = E[:, 2] if lv == 5 else E[:, 4]; s = E[:, 3] if lv == 5 else E[:, 5]
    st = np.clip(E[:, 1] + s_off - tf, 0, L).astype(int); en = np.clip(E[:, 0] + N + e_off - tf, 0, L).astype(int); ok = st < en
    db, ds = np.zeros(L + 1), np.zeros(L + 1)
    np.add.at(db, st[ok], b[ok]); np.add.at(db, en[ok], -b[ok]); np.add.at(ds, st[ok], s[ok]); np.add.at(ds, en[ok], -s[ok])
    B, S = np.round(np.cumsum(db)[:L], 4), np.round(np.cumsum(ds)[:L], 4)
    with np.errstate(invalid='ignore', divide='ignore'):
        return np.where(B + S > 1e-6, B / (B + S), np.nan)


def starts(x, lvl, gap=GAP):
    """lvl 이상으로 켜진 칸들 — 읽을 값이 없거나(NaN) lvl-gap 아래로 내려가면 꺼짐"""
    out, on = [], False
    for i, v in enumerate(x.tolist()):
        if v != v: on = False; continue
        if not on and v >= lvl - 1e-9: out.append(i); on = True
        elif on and v < lvl - gap: on = False
    return out


def mids(msgs, tf, L):
    """1초마다 중간값(그 초 마지막 최우선 매도·매수 호가 가운데, 없으면 앞 값)"""
    m = np.full(L, np.nan)
    for ms, tr, r in msgs:
        if tr != 'H0UNASP0' or not r[1]: continue
        i = FS.hms(r[1]) - tf
        if i >= L: continue
        try: a, b = float(r[3]), float(r[13])
        except ValueError: continue
        if a > 0 and b > 0: m[max(0, i)] = (a + b) / 2.0
    for i in range(1, L):
        if m[i] != m[i]: m[i] = m[i - 1]
    return m


def fwd(mid, N):
    """칸 i 에서 N초 뒤 — 끝 등락, 그 사이 최대 상승, 최대 하락(bp)"""
    L = len(mid); end, up, dn = (np.full(L, np.nan) for _ in range(3))
    if L > N:
        w = np.lib.stride_tricks.sliding_window_view(mid[1:], N); base = mid[:L - N]
        with np.errstate(invalid='ignore'):
            end[:L - N] = (mid[N:] / base - 1) * 1e4; up[:L - N] = (w.max(axis=1) / base - 1) * 1e4; dn[:L - N] = (1 - w.min(axis=1) / base) * 1e4
    return end, up, dn


def bh(ps):
    """Benjamini–Hochberg q 값"""
    p = np.asarray(ps, float); n = len(p)
    if not n: return []
    o = np.argsort(p); q = np.empty(n); prev = 1.0
    for k in range(n - 1, -1, -1):
        i = o[k]; prev = min(prev, p[i] * n / (k + 1)); q[i] = prev
    return q.tolist()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xd', required=True); ap.add_argument('--day', default='2026-12-11'); ap.add_argument('--code', default='005930')
    ap.add_argument('--name', default='삼성전자'); ap.add_argument('--from', dest='t_from', default='12:00'); ap.add_argument('--to', dest='t_to', default='15:20')
    ap.add_argument('--perm', type=int, default=1000); ap.add_argument('--out', default='study_out'); ap.add_argument('--shares', default='')
    ap.add_argument('--check', type=int, default=CHECK)
    ap.add_argument('--src', default='rec', help="rec = X-Ray 검증 기록(KRX) · un = ★ 종목 통합(KRX+넥스트레이드) 기록")
    A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
    shares = [int(x) for x in A.shares.split(',') if x.strip()] if A.shares.strip() else SHARES
    tf = FS.hms(A.t_from.replace(':', '') + '00'); tt = FS.hms(A.t_to.replace(':', '') + '00')
    t0 = time.time(); msgs, trades = FS.load(A.xd, A.day, A.code, A.src)
    tr_in = [x for x in trades if tf <= x[0] < tt]
    if tr_in[0][0] > tf: tf = tr_in[0][0]
    L = tt - tf + 1
    hi = max(x[1] for x in tr_in); lo = min(x[1] for x in tr_in)
    hi_t = next(x[0] for x in tr_in if x[1] == hi); lo_t = next(x[0] for x in tr_in if x[1] == lo)
    print(f'기록 {len(msgs):,}줄 · 구간 {FS.hm(tf)}~{FS.hm(tt)} · 최고 {hi:,.0f} {FS.hm(hi_t)} · 최저 {lo:,.0f} {FS.hm(lo_t)} · {time.time() - t0:.0f}초', flush=True)
    mid = mids(msgs, tf, L)
    F = {N: fwd(mid, N) for N in SHORT}
    base = {N: {'end': round(float(np.nanmean(F[N][0])), 3), 'up': round(float(np.nanmean(F[N][1])), 3), 'dn': round(float(np.nanmean(F[N][2])), 3)} for N in SHORT}
    rng = np.random.default_rng(20261213); K = rng.integers(1, L, size=A.perm)
    res = {'day': A.day, 'code': A.code, 'name': A.name, 'from': FS.hm(tf), 'to': FS.hm(tt), 'hi': {'p': hi, 't': FS.hm(hi_t)}, 'lo': {'p': lo, 't': FS.hm(lo_t)},
           'wins': WINS, 'lead': LEAD, 'hi_lvl': HI, 'gap': GAP, 'shares': shares, 'base': base, 'rows': [], 'meta': {}, 'check': None, 'delay': None}
    tests = []
    for sh in shares:
        t1 = time.time(); E, mt = events(msgs, A.code, sh); res['meta'][str(sh)] = mt
        if sh == A.check:                                     # 검산 — 앞 계산(10초마다·5분 창)과 같은 값인지
            old, _ = FS.replay(msgs, A.code, sh, tf, tt); o5 = series(E, tf, L, 5, 300, s_off=1)
            n = same = nan_bad = 0; worst = 0.0
            for r_ in old:
                i = r_[0] - tf
                if not 0 <= i < L: continue
                n += 1; a_ = r_[1]; b_ = o5[i]
                if a_ is None or b_ != b_:
                    nan_bad += (a_ is None) != (b_ != b_); continue
                d = abs(a_ - b_); worst = max(worst, d); same += d < 1e-9
            res['check'] = {'shares': sh, 'marks': int(n), 'same': int(same), 'nan_mismatch': int(nan_bad), 'max_diff': float(worst)}
            d_ = E[:, 1] - E[:, 0]
            res['delay'] = {'n': int(len(d_)), 'same_sec': round(float((d_ == 0).mean()), 4), 'le1': round(float((d_ <= 1).mean()), 4), 'max': int(d_.max()) if len(d_) else None}
            print(f'  검산 {sh:,}주: 10초 칸 {n}개 중 같음 {same} · 빈칸 어긋남 {nan_bad} · 가장 큰 차이 {worst:.2e}', flush=True)
        for lv in (5, 10):
            for N in WINS:
                f = series(E, tf, L, lv, N)
                row = {'shares': sh, 'lv': lv, 'win': N, 'cover': round(float(np.isfinite(f).mean()), 4)}
                for key, t_turn, side in (('top', hi_t, 'b'), ('bot', lo_t, 's')):
                    x = f if side == 'b' else 1 - f
                    i1 = t_turn - tf - 1; i0 = max(0, i1 - LEAD + 1); seg = x[i0:i1 + 1]
                    if i1 < 0 or not np.isfinite(seg).any(): row[key] = None; continue
                    j0 = int(np.nanargmax(seg)); j = len(seg) - 1 - int(np.nanargmax(seg[::-1]))       # 최대가 처음·마지막으로 보인 칸(같은 값이 이어지면 마지막 = 고점에 가장 가까운 때)
                    mx = float(seg[j]); lvl = math.floor(mx * 100 + 1e-9) / 100.0
                    st = starts(x, lvl)
                    row[key] = {'max': round(mx, 4), 'ago': int(t_turn - (tf + i0 + j)), 'ago_first': int(t_turn - (tf + i0 + j0)), 'at': None if x[i1] != x[i1] else round(float(x[i1]), 4),
                                'lvl': lvl, 'eps': len(st), 'per_h': round(len(st) / (L / 3600.0), 1),
                                'time': round(float((np.nan_to_num(x, nan=-1) >= lvl - 1e-9).mean()), 4)}
                if N in SHORT:                                     # 90% 이상 쏠림이 켜진 뒤 N초
                    end, up, dn = F[N]; mu = float(np.nanmean(end))
                    for side in ('b', 's'):
                        x = f if side == 'b' else 1 - f
                        st = np.array([i for i in starts(x, HI) if end[i] == end[i]], dtype=int)
                        d = {'n': int(len(st))}
                        if len(st) >= 3:
                            e_ = end[st]; m = float(e_.mean())
                            M = (st[None, :] + K[:, None]) % L; nl = np.nanmean(end[M], axis=1)
                            p = float((np.abs(nl - mu) >= abs(m - mu) - 1e-12).mean())
                            d.update({'end': round(m, 3), 'up': round(float(up[st].mean()), 3), 'dn': round(float(dn[st].mean()), 3),
                                      'n_up': int((e_ > 0).sum()), 'n_dn': int((e_ < 0).sum()), 'p': round(p, 4)})
                            if lv == 5 and len(st) >= 10: tests.append((len(res['rows']), 'after_' + side, p))
                        row['after_' + side] = d
                res['rows'].append(row)
        print(f'  기준 {sh:>6,}주: 5호가 세력 사건 {mt["n5"]:,}개(매수 {mt["n5_b"]:,}·매도 {mt["n5_s"]:,}) · 체결 맞춤 {mt["match"]} · {time.time() - t1:.0f}초', flush=True)
    for (ri, k, _), q in zip(tests, bh([t[2] for t in tests])): res['rows'][ri][k]['q'] = round(q, 4)
    res['n_tests'] = len(tests); res['n_p05'] = sum(t[2] < 0.05 for t in tests)
    res['built'] = time.strftime('%Y-%m-%d %H:%M:%S')
    json.dump(res, open(os.path.join(A.out, 'flowsec.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    # 표
    R = {(r['shares'], r['lv'], r['win']): r for r in res['rows']}
    c_ = lambda d: '—' if not d else f"{d['max'] * 100:.0f}% {d['ago']}초 전 · {d['eps']}번"
    L_ = [f'# {A.name} {A.day} 초 단위 입출강도({FS.hm(tf)}~{FS.hm(tt)}) · 최고 {hi:,.0f} {FS.hm(hi_t)} · 최저 {lo:,.0f} {FS.hm(lo_t)}', '']
    if res['check']: L_ += [f"검산(앞 계산 10초마다·5분 창, {res['check']['shares']:,}주): {res['check']['marks']}칸 중 같음 {res['check']['same']} · 빈칸 어긋남 {res['check']['nan_mismatch']} · 가장 큰 차이 {res['check']['max_diff']:.1e}", '']
    for key, title in (('top', '고점 직전 60초 — 매수 쪽 최대 %(몇 초 전 · 같은 % 이상이 오후에 켜진 횟수)'), ('bot', '저점 직전 60초 — 매도 쪽 최대 %(몇 초 전 · 같은 % 이상이 오후에 켜진 횟수)')):
        L_ += [f'## {title} · 5호가', '', '| 기준 | ' + ' | '.join(f'{N}초' for N in WINS) + ' |', '|' + '---|' * (1 + len(WINS))]
        for sh in shares: L_.append(f'| {sh:,}주 | ' + ' | '.join(c_(R[(sh, 5, N)][key]) for N in WINS) + ' |')
        L_.append('')
    L_ += [f"## 90% 이상 쏠림이 켜진 뒤 N초(끝 등락 평균 bp · 최대↑/최대↓ · p · q) · 5호가 · 평소: " + ' · '.join(f"{N}초 끝 {base[N]['end']:+.2f} ↑{base[N]['up']:.2f} ↓{base[N]['dn']:.2f}" for N in SHORT), '',
           '| 기준 | 창 | 매수 쏠림 뒤 | 매도 쏠림 뒤 |', '|---|---|---|---|']
    g_ = lambda d: f"{d['n']}번" if 'end' not in d else f"{d['n']}번 {d['end']:+.2f}bp ↑{d['up']:.2f}/↓{d['dn']:.2f} p={d['p']:.2f}" + (f" q={d['q']:.2f}" if 'q' in d else '')
    for sh in shares:
        for N in SHORT:
            r = R[(sh, 5, N)]; L_.append(f"| {sh:,}주 | {N}초 | {g_(r['after_b'])} | {g_(r['after_s'])} |")
    L_ += ['', f"여러 번 본 것: {res['n_tests']}개 중 p<0.05 {res['n_p05']}개(우연이면 {res['n_tests'] * 0.05:.0f}개 안팎)"]
    open(os.path.join(A.out, 'flowsec.md'), 'w', encoding='utf-8').write('\n'.join(L_) + '\n')
    print('\n'.join(L_))


if __name__ == '__main__':
    main()

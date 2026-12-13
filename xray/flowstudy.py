"""한 종목 하루 기록으로 입출강도 기준 찾기(2026-12-13 사용자 "지난 금요일 삼성전자 입출강도 데이터가 저장되 있나? 실제로 주가의 흐름에 예측이
얼마나 되는지 확인 · 기준은 몇프로에 도달하면 (~%이상일때) 고점을 찍는지 저점을 찍는지 그리고 몇 주로 계산했을때 유의미한지"
→ 선택 "금요일 오후만 지금 분석" · 고점·저점 "자료가 있는 한도에서 최고 고점과 최고 저점" · 결과 "대화 답변 — 표 2~3개").

  · 기록: xray-data 가지 rec/날짜/*.csv.gz (KRX 호가 10단계·체결 — 관심 100칸 수집 작업이 남김).
  · 세력 기준(주식 수)마다 관심 100칸 칸과 같은 계산(watch/rt.py XRBoard ← xray/analyze.py Stock — 'q' 주식 수 기준)을 처음부터 다시 돌려
    10초마다 5호가 안(lvn=5)과 10호가 전체 입출강도(매수 쪽 %)를 남긴다. 창은 최근 5분(검증 규칙과 같음).
  · 고점·저점: 기록이 있는 정규장 구간(--from ~ 15:20) 안 체결가 최고·최저(처음 닿은 때).
  · 보는 것: ① 고점·저점 앞 10분과 그때 입출강도 ② 그 % 이상이 구간 안에서 몇 번 나왔는지(10%p 넘게 내려가야 다음 번으로 셈)
    ③ 입출강도와 1·5·15·30분 뒤 등락의 순위 상관 — 우연 가려내기: 입출강도 줄 전체를 시간축으로 통째로 밀어(30분 이상) 1,000번 다시 셈,
       기준·호가·시간 전부 가운데 가장 큰 상관과 비교(여러 기준을 한꺼번에 본 것까지 감안) ④ 단순 잔량 비율(매수 잔량 ÷ 전체)과 견줌.
  · 결과: --out 폴더의 flowstudy.json(10초 줄 전부·요약)과 flowstudy.md(표). 한국투자·KRX 호출 없음(기록만 읽음).
"""
import argparse, glob, json, math, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')]
import numpy as np                    # noqa: E402
import analyze as XA                  # noqa: E402
import rt                             # noqa: E402  관심 100칸 수집기의 XRBoard(입출강도 계산)를 그대로 씀

SHARES = [100, 300, 500, 1000, 2000, 3000, 5000, 7600, 9200, 12000, 15000, 20000, 30000, 50000]
HORIZONS = [1, 5, 15, 30]             # 분 뒤
STEP = 10                             # 초마다 한 줄
PRE = 600                             # 고점·저점 앞 10분


def hms(s): return int(s[:2]) * 3600 + int(s[2:4]) * 60 + int(s[4:6])
def hm(t): return f'{int(t) // 3600:02d}:{int(t) % 3600 // 60:02d}:{int(t) % 60:02d}'


def load(xd, day, code, src='rec'):
    """기록을 한 번 읽어 (ms, TR, 필드 배열) 줄과 체결(시각초, 가격, 수량)로.
    src 'rec' = X-Ray 검증 기록(KRX, xray-data 가지 rec/날짜/), 'un' = ★ 종목 통합(KRX+넥스트레이드) 기록(릴리스 rtrec-YYYY-MM 을 un/날짜/ 에 받아 둔 것, 2026-12-14~)"""
    paths = sorted(glob.glob(os.path.join(xd, src, day, '*.csv.gz')))
    msgs, trades, last = [], [], {}
    for line in XA.read_lines(paths):
        f = line.split(',')
        if f[0] not in ('F', 'A', 'T') or len(f) < 4 or f[2] != code: continue
        try: ms = int(f[1])
        except ValueError: continue
        if f[0] == 'T':
            r = [''] * 47; r[0] = code; r[1] = f[3]; r[2] = f[4]; r[12] = f[5]; r[13] = f[6]; r[21] = f[7]
            msgs.append((ms, 'H0UNCNT0', r)); trades.append((hms(f[3]), float(f[4]), float(f[5]))); continue
        g = line.split(',', 8); lvs = XA.parse_lv(g[8] if len(g) > 8 else '')
        if f[0] == 'F': cur = {}
        else:
            if code not in last: continue
            cur = dict(last[code])
        cur.update(lvs); last[code] = cur
        r = [''] * 66; r[0] = code; r[1] = g[3]; r[2] = g[4]; r[53] = g[5]; r[43] = g[6]; r[44] = g[7]
        for i in range(1, 11):
            pa, qa = cur.get(('a', i), (0, 0)); pb, qb = cur.get(('b', i), (0, 0))
            r[2 + i] = str(pa); r[22 + i] = str(qa); r[12 + i] = str(pb); r[32 + i] = str(qb)
        msgs.append((ms, 'H0UNASP0', r))
    return msgs, trades


def replay(msgs, code, shares, t_from, t_to):
    """한 세력 기준(주식 수)으로 처음부터 — 10초마다 (시각, 5호가 매수%, 10호가 매수%, 5분 세력 매수·매도 횟수, 중간값, 잔량 매수%)"""
    clk = [0.0]
    rt.XS['xs'] = {code: {'m': 'q', 'v': shares, 'n': 5}}
    XB = rt.XRBoard(clock=lambda: clk[0]); XB.boot(); XB.set_want({code})
    marks = list(range(t_from, t_to + 1, STEP)); mi = 0; rows = []; imb = None
    W = XA.W
    for ms, tr, r in msgs:
        t = hms(r[1]) if r[1] else None
        while t is not None and mi < len(marks) and t >= marks[mi]:      # 이 글을 넣기 전 상태 = 그 시각까지의 값
            m = marks[mi]; S_ = XB.st.get(code); row = [m, None, None, 0, 0, None, imb]
            if S_ is not None and S_.lv is not None:
                sm = [0.0] * 10; nb = ns = 0
                for e in S_.ev:
                    if m - W < e[0] <= m:
                        for i in range(10): sm[i] += e[1 + i]
                        nb += e[9] > 0; ns += e[10] > 0
                row[1] = sm[8] / (sm[8] + sm[9]) if sm[8] + sm[9] > 0 else None
                row[2] = sm[0] / (sm[0] + sm[1]) if sm[0] + sm[1] > 0 else None
                row[3], row[4] = nb, ns; row[5] = XA.mid(S_.lv)
            rows.append(row); mi += 1
        clk[0] = ms / 1000.0
        if tr == 'H0UNASP0':
            try:
                a, b = float(r[43]), float(r[44]); imb = b / (a + b) if a + b > 0 else imb
            except ValueError: pass
        XB.on(tr, r)
    st = XB.st.get(code); q = st.q if st else {}
    return rows, {'match': round(q['trade_vol'] / q['acml_vol'], 4) if q and q.get('acml_vol') else None, 'resync': q.get('resync') if q else None,
                  'hc': dict(XB.hc), 'err': XB.err}


def rank(a):
    """평균 순위(같은 값은 같은 순위)"""
    o = np.argsort(a, kind='mergesort'); s = a[o]
    _, first, cnt = np.unique(s, return_index=True, return_counts=True)
    r = np.empty(len(a)); r[o] = np.repeat(first + (cnt - 1) / 2.0, cnt)
    return r


def spear(x, y):
    m = np.isfinite(x) & np.isfinite(y)
    if m.sum() < 20: return None, int(m.sum())
    a, b = rank(x[m]), rank(y[m]); a -= a.mean(); b -= b.mean()
    d = math.sqrt((a * a).sum() * (b * b).sum())
    return (float((a * b).sum() / d) if d > 0 else None), int(m.sum())


def episodes(v, lvl, gap=0.10):
    """lvl 이상이 몇 번 — 한 번 닿으면 lvl-gap 아래로 내려가야 다음 번"""
    n, on = 0, False
    for x in v:
        if x is None or not math.isfinite(x): continue
        if not on and x >= lvl: n += 1; on = True
        elif on and x < lvl - gap: on = False
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xd', required=True); ap.add_argument('--day', default='2026-12-11'); ap.add_argument('--code', default='005930')
    ap.add_argument('--name', default='삼성전자'); ap.add_argument('--from', dest='t_from', default='12:00'); ap.add_argument('--to', dest='t_to', default='15:20')
    ap.add_argument('--perm', type=int, default=1000); ap.add_argument('--out', default='out')
    ap.add_argument('--shares', default='', help='세력 기준 주식 수(쉼표) — 비우면 기본 14단계')
    ap.add_argument('--src', default='rec', help="rec = X-Ray 검증 기록(KRX) · un = ★ 종목 통합(KRX+넥스트레이드) 기록")
    A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
    global SHARES
    if A.shares.strip(): SHARES = [int(x) for x in A.shares.split(',') if x.strip()]
    tf = hms(A.t_from.replace(':', '') + '00'); tt = hms(A.t_to.replace(':', '') + '00')
    t0 = time.time(); msgs, trades = load(A.xd, A.day, A.code, A.src)
    print(f'기록 {len(msgs):,}줄(체결 {len(trades):,}) 읽음 {time.time() - t0:.0f}초', flush=True)
    tr_in = [x for x in trades if tf <= x[0] < tt]
    if not tr_in: print('구간 안 체결 없음'); return
    if tr_in[0][0] > tf: tf = (tr_in[0][0] // 60) * 60          # 기록이 늦게 시작하면 그 분부터
    hi = max(tr_in, key=lambda x: x[1]); lo = min(tr_in, key=lambda x: x[1])
    hi_t = next(x[0] for x in tr_in if x[1] == hi[1]); lo_t = next(x[0] for x in tr_in if x[1] == lo[1])
    hi_last = max(x[0] for x in tr_in if x[1] == hi[1]); lo_last = max(x[0] for x in tr_in if x[1] == lo[1])
    print(f'구간 {hm(tf)}~{hm(tt)} · 최고 {hi[1]:,.0f}원 {hm(hi_t)}(마지막 {hm(hi_last)}) · 최저 {lo[1]:,.0f}원 {hm(lo_t)}(마지막 {hm(lo_last)})', flush=True)
    series, meta = {}, {}
    for sh in SHARES:
        t1 = time.time(); rows, mt = replay(msgs, A.code, sh, tf, tt); series[sh] = rows; meta[sh] = mt
        print(f'  기준 {sh:>6,}주: {len(rows)}줄 · 체결 맞춤 {mt["match"]} · 다시 맞춤 {mt["resync"]} · {time.time() - t1:.0f}초', flush=True)
    T = np.array([r[0] for r in series[SHARES[0]]], dtype=float)
    mid = np.array([np.nan if r[5] is None else r[5] for r in series[SHARES[0]]], dtype=float)
    imb = np.array([np.nan if r[6] is None else r[6] for r in series[SHARES[0]]], dtype=float)
    fut = {}
    for h in HORIZONS:
        k = h * 60 // STEP; f = np.full(len(T), np.nan)
        f[:-k] = (mid[k:] / mid[:-k] - 1) * 1e4; fut[h] = f                     # 그 뒤 h분 중간값 등락(bp)
    # ── 예측력: 순위 상관 + 통째로 밀기 1,000번(여러 기준·호가·시간을 한꺼번에 본 것까지 감안) ──
    keys, X = [], []
    for sh in SHARES:
        for li, lab in ((1, '5호가'), (2, '10호가')):
            keys.append((sh, lab)); X.append(np.array([np.nan if r[li] is None else r[li] for r in series[sh]], dtype=float))
    keys.append(('잔량 비율', '10호가')); X.append(imb)
    obs = {}
    for (key, x) in zip(keys, X):
        for h in HORIZONS: obs[(key, h)] = spear(x, fut[h])
    rng = np.random.default_rng(20261211); n = len(T); lo_k = min(30 * 60 // STEP, n // 4); hi_k = max(lo_k + 1, n - lo_k)   # 30분 이상 밀기(짧은 구간은 1/4)
    mx_flow, mx_all = [], []
    for _ in range(A.perm):
        k = int(rng.integers(lo_k, hi_k)); best_f = best_a = 0.0
        for i, x in enumerate(X):
            xs = np.roll(x, k)
            for h in HORIZONS:
                r_, _n = spear(xs, fut[h])
                if r_ is None: continue
                if keys[i][0] != '잔량 비율': best_f = max(best_f, abs(r_))
                best_a = max(best_a, abs(r_))
        mx_flow.append(best_f); mx_all.append(best_a)
    mx_flow = np.array(mx_flow)
    pred = []
    for (key, h), (r_, nn) in obs.items():
        if r_ is None: pred.append({'key': list(key), 'h': h, 'rho': None, 'n': nn}); continue
        p_fw = float((mx_flow >= abs(r_)).mean()) if key[0] != '잔량 비율' else None
        pred.append({'key': list(key), 'h': h, 'rho': round(r_, 3), 'n': nn, 'p_fw': p_fw})
    # ── 고점·저점 앞뒤 ──
    turns = []
    for sh in SHARES:
        for li, lab in ((1, '5호가'), (2, '10호가')):
            v = np.array([np.nan if r[li] is None else r[li] for r in series[sh]], dtype=float)
            def at(t):
                i = int(np.searchsorted(T, t, side='right') - 1)
                return None if i < 0 or not math.isfinite(v[i]) else float(v[i])
            def win(t):
                m = (T >= t - PRE) & (T <= t) & np.isfinite(v)
                if not m.any(): return None, None, None, None
                w = v[m]; tw = T[m]; ib = int(np.argmax(w)); isl = int(np.argmin(w))
                return float(w[ib]), float(tw[ib]), float(1 - w[isl]), float(tw[isl])
            fin = v[np.isfinite(v)]
            pct = lambda x, side: None if x is None or not len(fin) else float(((fin if side == 'b' else 1 - fin) <= x).mean())
            hb, hbt, hs, hst = win(hi_t); lb, lbt, ls, lst = win(lo_t)
            rec = {'shares': sh, 'lvl': lab, 'n_valid': int(len(fin)),
                   'top': {'at': at(hi_t), 'pre_buy_max': hb, 'pre_buy_t': hbt, 'pre_sell_max': hs, 'pre_sell_t': hst},
                   'bot': {'at': at(lo_t), 'pre_buy_max': lb, 'pre_buy_t': lbt, 'pre_sell_max': ls, 'pre_sell_t': lst}}
            for side_key, val, side in (('top_buy', hb, 'b'), ('top_sell', hs, 's'), ('bot_buy', lb, 'b'), ('bot_sell', ls, 's')):
                if val is None: rec[side_key] = None; continue
                lvl = math.floor(val * 100 + 1e-9) / 100.0                         # 1% 단위로 내림 — 고점·저점 앞에서 닿은 그 %
                arr = [x for x in (v if side == 'b' else 1 - v)]
                rec[side_key] = {'lvl': lvl, 'eps': episodes(arr, lvl), 'pct': pct(val, side)}
            turns.append(rec)
    out = {'day': A.day, 'code': A.code, 'name': A.name, 'from': hm(tf), 'to': hm(tt), 'n_rows': len(T),
           'hi': {'p': hi[1], 't': hm(hi_t), 't_last': hm(hi_last)}, 'lo': {'p': lo[1], 't': hm(lo_t), 't_last': hm(lo_last)},
           'shares': SHARES, 'horizons': HORIZONS, 'perm': A.perm, 'meta': {str(k): v for k, v in meta.items()},
           'pred': pred, 'turns': turns, 'null_max_rho': {'p50': float(np.median(mx_flow)), 'p95': float(np.quantile(mx_flow, 0.95))},
           'series': {str(sh): rows for sh, rows in series.items()}, 'built': time.strftime('%Y-%m-%d %H:%M:%S')}
    json.dump(out, open(os.path.join(A.out, 'flowstudy.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    # ── 사람이 읽는 표 ──
    L = [f'# {A.name} {A.day} 입출강도 기준 찾기({hm(tf)}~{hm(tt)}, 10초 줄 {len(T)}개)', '',
         f'최고 {hi[1]:,.0f}원 {hm(hi_t)} · 최저 {lo[1]:,.0f}원 {hm(lo_t)} · 우연 가려내기 {A.perm}번(통째로 밀었을 때 가장 큰 상관 95% = {np.quantile(mx_flow, 0.95):.3f})', '',
         '| 기준 | 호가 | 고점 앞10분 매수 최고 | 그 % 이상 횟수 | 고점 앞10분 매도 최고 | 그 % 이상 횟수 | 저점 앞10분 매도 최고 | 그 % 이상 횟수 | 저점 앞10분 매수 최고 | 그 % 이상 횟수 |', '|' + '---|' * 10]
    f_ = lambda x: '—' if x is None else f'{x * 100:.0f}%'
    for r in turns:
        cell = lambda k: '—' if not r[k] else f"{r[k]['eps']}번(상위 {max(0.0, 1 - r[k]['pct']) * 100:.0f}%)"
        L.append(f"| {r['shares']:,}주 | {r['lvl']} | {f_(r['top']['pre_buy_max'])} | {cell('top_buy')} | {f_(r['top']['pre_sell_max'])} | {cell('top_sell')} | {f_(r['bot']['pre_sell_max'])} | {cell('bot_sell')} | {f_(r['bot']['pre_buy_max'])} | {cell('bot_buy')} |")
    L += ['', '| 기준 | 호가 | ' + ' | '.join(f'{h}분 뒤 상관(우연 p)' for h in HORIZONS) + ' |', '|' + '---|' * (2 + len(HORIZONS))]
    by = {}
    for p in pred: by.setdefault(tuple(p['key']), {})[p['h']] = p
    for key in keys:
        cells = []
        for h in HORIZONS:
            p = by[tuple(key)][h]
            cells.append('—' if p['rho'] is None else f"{p['rho']:+.2f}" + (f" ({p['p_fw']:.2f})" if p.get('p_fw') is not None else ''))
        L.append(f"| {key[0] if isinstance(key[0], str) else f'{key[0]:,}주'} | {key[1]} | " + ' | '.join(cells) + ' |')
    open(os.path.join(A.out, 'flowstudy.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()

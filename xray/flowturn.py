"""입출강도와 3분 안 고점·저점(2026-12-13 사용자 "입출강도에서 5분뒤 30분뒤는 전혀 쓸수가 없음 다시는 계산하지마 /
1초에서 최대 3분안 고점이던 저점이던 / 다시 고점과 저점에 대한 수치를 계산해").

  · 5분·15분·30분 뒤는 계산하지 않는다 — 보는 시간은 1초~3분(180초)뿐.
  · 고점·저점 = 3분 고점·저점: 그 초의 체결가가 앞뒤 3분 안 최고(최저)이고, 앞·뒤 3분 안에 2틱 이상 되돌림이 있는 곳(같은 값이 이어지면 처음).
    비교용으로 1분 고점·저점(앞뒤 1분, 2틱)도 낸다.
  · 입출강도 = xray/flowsec.py 와 같은 1초 계산(세력 기준 주식 수 · 5호가 · 창 5~60초, 판이 그 초에 안 사건만).
  · A. 고점·저점 쪽에서: 각 고점(저점) 앞 1초~3분 안 매수 쪽(매도 쪽) 최대 %와 몇 초 전 — 아무 초에서 잰 같은 값과 견줌.
  · B. 신호 쪽에서: 매수(매도) 쪽이 X% 이상으로 켜진 초부터 10·30·60·120·180초 안에 고점·저점이 왔는지 — 아무 초에서의 비율과 견줌.
    우연 가려내기: 켜진 초들을 통째로 밀어(구간 안에서 돌려) 2,000번, 여러 번 본 것은 Benjamini–Hochberg q.
  · 결과: --out 폴더의 flowturn.json·flowturn.md. 한국투자·KRX 호출 없음.
"""
import argparse, json, math, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')]
import numpy as np                    # noqa: E402
from numpy.lib.stride_tricks import sliding_window_view as swv     # noqa: E402
import flowstudy as FS                # noqa: E402
import flowsec as FSC                 # noqa: E402

SHARES = [100, 300, 500, 1000, 2000, 3000, 5000, 7600, 9200, 12000, 15000, 20000, 30000, 50000]
WINS = [5, 10, 20, 30, 40, 50, 60]
LEVELS = [0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 1.0]
HZ = [10, 30, 60, 120, 180]           # 신호 뒤 보는 시간(초) — 3분까지만
LEAD = 180                            # 고점·저점 앞 1초~3분
TP_DEFS = {'3m': (180, 2), '1m': (60, 2)}   # 고점·저점 정의: (앞뒤 초, 되돌림 틱)
NPERM = 2000


def tick(p):
    """KRX 호가 단위(2023-01~)"""
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim: return t
    return 1000


def secbars(trades, tf, L):
    """1초마다 체결 최고·최저·마지막(체결 없으면 앞 마지막 값)"""
    H, Lo, P = (np.full(L, np.nan) for _ in range(3))
    for t, p, v in trades:
        i = t - tf
        if 0 <= i < L:
            H[i] = p if H[i] != H[i] else max(H[i], p); Lo[i] = p if Lo[i] != Lo[i] else min(Lo[i], p); P[i] = p
    for i in range(L):
        if H[i] != H[i]:
            H[i] = Lo[i] = P[i] = P[i - 1] if i else np.nan
    return H, Lo, P


def turning(H, Lo, R, k):
    """R초 고점·저점(앞뒤 R초 안 최고·최저 + 앞·뒤 R초 안에 k틱 이상 되돌림, 같은 값이 이어지면 처음)"""
    L = len(H); hs, ls = [], []
    cmax = swv(np.concatenate([np.full(R, -np.inf), H, np.full(R, -np.inf)]), 2 * R + 1).max(1)
    cmin = swv(np.concatenate([np.full(R, np.inf), Lo, np.full(R, np.inf)]), 2 * R + 1).min(1)
    for t in range(R, L - R):
        g = k * tick(H[t])
        if H[t] >= cmax[t] and H[t] > H[t - R:t].max() and Lo[t + 1:t + R + 1].min() <= H[t] - g and Lo[t - R:t].min() <= H[t] - g: hs.append(t)
        g = k * tick(Lo[t])
        if Lo[t] <= cmin[t] and Lo[t] < Lo[t - R:t].min() and H[t + 1:t + R + 1].max() >= Lo[t] + g and H[t - R:t].max() >= Lo[t] + g: ls.append(t)
    return hs, ls


def next_delay(tps, L):
    """칸 i 에서 다음(i 보다 뒤) 고점·저점까지 초(없으면 큰 값)"""
    d = np.full(L, 10 ** 9); nxt = 10 ** 9
    s = set(tps)
    for i in range(L - 1, -1, -1):
        d[i] = nxt - i if nxt < 10 ** 9 else 10 ** 9
        if i in s: nxt = i
    return d


def bh(ps):
    p = np.asarray(ps, float); n = len(p)
    if not n: return []
    o = np.argsort(p); q = np.empty(n); prev = 1.0
    for k in range(n - 1, -1, -1):
        i = o[k]; prev = min(prev, p[i] * n / (k + 1)); q[i] = prev
    return q.tolist()


def lead_max(x, t, lead=LEAD):
    """t 앞 1초~lead초(그 초 포함) 안 x 최대와 몇 초 전(같은 값이면 가장 가까운 때). 값이 없으면 (None, None)"""
    a = max(0, t - lead); seg = x[a:t + 1]
    if not np.isfinite(seg).any(): return None, None
    j = len(seg) - 1 - int(np.nanargmax(seg[::-1])); return float(seg[j]), int(t - (a + j))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xd', required=True); ap.add_argument('--day', default='2026-12-11'); ap.add_argument('--code', default='005930')
    ap.add_argument('--name', default='삼성전자'); ap.add_argument('--from', dest='t_from', default='12:00'); ap.add_argument('--to', dest='t_to', default='15:20')
    ap.add_argument('--perm', type=int, default=NPERM); ap.add_argument('--out', default='study_out'); ap.add_argument('--shares', default='')
    ap.add_argument('--src', default='rec', help="rec = X-Ray 검증 기록(KRX) · un = ★ 종목 통합(KRX+넥스트레이드) 기록")
    A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
    shares = [int(x) for x in A.shares.split(',') if x.strip()] if A.shares.strip() else SHARES
    tf = FS.hms(A.t_from.replace(':', '') + '00'); tt = FS.hms(A.t_to.replace(':', '') + '00')
    t0 = time.time(); msgs, trades = FS.load(A.xd, A.day, A.code, A.src)
    tr_in = [x for x in trades if tf <= x[0] < tt]
    if tr_in[0][0] > tf: tf = tr_in[0][0]
    L = tt - tf
    H, Lo, P = secbars(trades, tf, L)
    TP = {}
    for nm, (R, k) in TP_DEFS.items():
        hs, ls = turning(H, Lo, R, k)
        TP[nm] = {'R': R, 'k': k, 'hi': hs, 'lo': ls, 'dh': next_delay(hs, L), 'dl': next_delay(ls, L), 'va': (R - 1, L - R - max(HZ))}
    m3 = TP['3m']
    print(f"기록 {len(msgs):,}줄 · 구간 {FS.hm(tf)}~{FS.hm(tt)} · 3분 고점 {len(m3['hi'])}개 · 저점 {len(m3['lo'])}개 · 1분 고점 {len(TP['1m']['hi'])} · 저점 {len(TP['1m']['lo'])} · {time.time() - t0:.0f}초", flush=True)
    res = {'day': A.day, 'code': A.code, 'name': A.name, 'from': FS.hm(tf), 'to': FS.hm(tt), 'src': A.src, 'wins': WINS, 'levels': LEVELS, 'hz': HZ, 'lead': LEAD,
           'tp': {nm: {'R': d['R'], 'k': d['k'], 'hi': [FS.hm(tf + t) for t in d['hi']], 'lo': [FS.hm(tf + t) for t in d['lo']],
                       'hi_p': [float(H[t]) for t in d['hi']], 'lo_p': [float(Lo[t]) for t in d['lo']]} for nm, d in TP.items()},
           'base': {}, 'before': [], 'after': [], 'meta': {}}
    for nm, d in TP.items():                                         # 아무 초에서 뒤 h초 안에 고점·저점이 올 비율
        a, b = d['va']; dh, dl = d['dh'][a:b], d['dl'][a:b]
        res['base'][nm] = {str(h): {'hi': round(float((dh <= h).mean()), 4), 'lo': round(float((dl <= h).mean()), 4), 'any': round(float((np.minimum(dh, dl) <= h).mean()), 4)} for h in HZ}
    rng = np.random.default_rng(20261213); tests = []
    for sh in shares:
        t1 = time.time(); E, mt = FSC.events(msgs, A.code, sh); res['meta'][str(sh)] = mt
        if not mt['n5']:
            print(f'  기준 {sh:>6,}주: 5호가 세력 사건 없음', flush=True); continue
        for N in WINS:
            f = FSC.series(E, tf, L, 5, N); xb, xs = f, 1 - f
            # A. 고점·저점 앞 1초~3분
            for nm in ('3m', '1m'):
                d = TP[nm]; a, b = d['va']
                rnd = np.arange(max(a, LEAD), b, 7)                       # 견줄 아무 초(7초 간격)
                for kind, tps, own, opp in (('hi', d['hi'], xb, xs), ('lo', d['lo'], xs, xb)):
                    mo = [lead_max(own, t) for t in tps]; mp = [lead_max(opp, t) for t in tps]
                    ro = [lead_max(own, int(t))[0] for t in rnd]; ro = np.array([v for v in ro if v is not None])
                    v = np.array([m for m, _ in mo if m is not None]); ag = np.array([g for m, g in mo if m is not None])
                    vp = np.array([m for m, _ in mp if m is not None])
                    res['before'].append({'shares': sh, 'win': N, 'tp': nm, 'kind': kind, 'n': len(tps), 'n_val': int(len(v)),
                                          'own_med': None if not len(v) else round(float(np.median(v)), 4), 'own_ago_med': None if not len(ag) else int(np.median(ag)),
                                          'opp_med': None if not len(vp) else round(float(np.median(vp)), 4),
                                          'rnd_med': None if not len(ro) else round(float(np.median(ro)), 4),
                                          'own_ge': {str(l): round(float((v >= l - 1e-9).mean()), 3) if len(v) else None for l in LEVELS},
                                          'rnd_ge': {str(l): round(float((ro >= l - 1e-9).mean()), 3) if len(ro) else None for l in LEVELS},
                                          'each': [[FS.hm(tf + t), None if m is None else round(m, 3), g] for t, (m, g) in zip(tps, mo)] if nm == '3m' else None})
            # B. 신호가 켜진 뒤 1초~3분
            for side, x in (('b', xb), ('s', xs)):
                for lvl in LEVELS:
                    st_all = np.array(FSC.starts(x, lvl), dtype=int)
                    for nm in ('3m', '1m'):
                        d = TP[nm]; a, b = d['va']; st = st_all[(st_all >= a) & (st_all < b)]
                        row = {'shares': sh, 'win': N, 'side': side, 'lvl': lvl, 'tp': nm, 'n': int(len(st))}
                        if len(st):
                            dh, dl = d['dh'][st], d['dl'][st]; dm = np.minimum(dh, dl)
                            row.update({str(h): {'hi': round(float((dh <= h).mean()), 4), 'lo': round(float((dl <= h).mean()), 4), 'any': round(float((dm <= h).mean()), 4)} for h in HZ})
                            first = [(int(dh[j]), 'hi') if dh[j] <= dl[j] else (int(dl[j]), 'lo') for j in range(len(st))]
                            hit = [(g, k_, int(st[j])) for j, (g, k_) in enumerate(first) if g <= 180]
                            row['delay_med'] = int(np.median([g for g, _, _ in hit])) if hit else None
                            row['ticks_med'] = round(float(np.median([(H[i + g] - P[i]) / tick(P[i]) if k_ == 'hi' else (P[i] - Lo[i + g]) / tick(P[i]) for g, k_, i in hit])), 1) if hit else None
                            row['times'] = [FS.hm(tf + int(i)) for i in st] if len(st) <= 12 else None
                            if len(st) >= 5 and nm == '3m':
                                M = b - a; K = rng.integers(1, M, size=A.perm); sh_ = a + ((st[None, :] - a + K[:, None]) % M)
                                for key, arr in (('any', np.minimum(d['dh'], d['dl'])), ('hi', d['dh']), ('lo', d['dl'])):
                                    obs = row['180'][key]; null = (arr[sh_] <= 180).mean(axis=1)
                                    p = float((null >= obs - 1e-12).mean()); row['p_' + key] = round(p, 4)
                                    if len(st) >= 10: tests.append((len(res['after']), 'q_' + key, p))
                        res['after'].append(row)
        print(f'  기준 {sh:>6,}주: 5호가 세력 사건 {mt["n5"]:,}개 · 체결 맞춤 {mt["match"]} · {time.time() - t1:.0f}초', flush=True)
    for (ri, k, _), q in zip(tests, bh([t[2] for t in tests])): res['after'][ri][k] = round(q, 4)
    res['n_tests'] = len(tests); res['n_q10'] = sum(1 for r in res['after'] for k in ('q_any', 'q_hi', 'q_lo') if r.get(k, 1) <= 0.10)
    res['built'] = time.strftime('%Y-%m-%d %H:%M:%S')
    json.dump(res, open(os.path.join(A.out, 'flowturn.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    # 표
    B3 = res['base']['3m']
    L_ = [f"# {A.name} {A.day} 입출강도와 3분 안 고점·저점({FS.hm(tf)}~{FS.hm(tt)}) · 5분·30분 뒤는 계산하지 않음", '',
          f"3분 고점 {len(m3['hi'])}개: " + ' '.join(res['tp']['3m']['hi']), '', f"3분 저점 {len(m3['lo'])}개: " + ' '.join(res['tp']['3m']['lo']), '',
          '아무 초에서 뒤 N초 안에 3분 고점·저점이 올 비율: ' + ' · '.join(f"{h}초 고점 {B3[str(h)]['hi'] * 100:.0f}% 저점 {B3[str(h)]['lo'] * 100:.0f}% 둘 중 하나 {B3[str(h)]['any'] * 100:.0f}%" for h in HZ), '']
    for kind, title in (('hi', '3분 고점 앞 1초~3분 — 매수 쪽 최대 % 중간값(몇 초 전) / 아무 초 중간값'), ('lo', '3분 저점 앞 1초~3분 — 매도 쪽 최대 % 중간값(몇 초 전) / 아무 초 중간값')):
        L_ += [f'## {title} · 5호가', '', '| 기준 | ' + ' | '.join(f'{N}초' for N in WINS) + ' |', '|' + '---|' * (1 + len(WINS))]
        for sh in shares:
            cells = []
            for N in WINS:
                r = next((r for r in res['before'] if r['shares'] == sh and r['win'] == N and r['tp'] == '3m' and r['kind'] == kind), None)
                cells.append('—' if not r or r['own_med'] is None else f"{r['own_med'] * 100:.0f}%({r['own_ago_med']}초) / {r['rnd_med'] * 100:.0f}%")
            L_.append(f'| {sh:,}주 | ' + ' | '.join(cells) + ' |')
        L_.append('')
    L_ += ['## 신호(X% 이상 켜짐) 뒤 3분 안 3분 고점·저점 — 5번 이상 · 둘 중 하나 비율이 아무 초보다 높은 순', '',
           '| 기준 | 창 | 쪽 | 수준 | 횟수 | 3분 안 고점 | 3분 안 저점 | 둘 중 하나(아무 초 ' + f"{B3['180']['any'] * 100:.0f}%)" + ' | 걸린 초 중간 | 틱 거리 중간 | p(둘·고·저) | q |', '|' + '---|' * 12]
    rows = [r for r in res['after'] if r['tp'] == '3m' and r['n'] >= 5]
    rows.sort(key=lambda r: -(r['180']['any'] - B3['180']['any']))
    for r in rows[:60]:
        q = min(r.get('q_any', 1), r.get('q_hi', 1), r.get('q_lo', 1))
        L_.append(f"| {r['shares']:,}주 | {r['win']}초 | {'매수' if r['side'] == 'b' else '매도'} | {r['lvl'] * 100:.0f}% | {r['n']} | {r['180']['hi'] * 100:.0f}% | {r['180']['lo'] * 100:.0f}% | {r['180']['any'] * 100:.0f}% | {r['delay_med']} | {r['ticks_med']} | "
                  f"{r.get('p_any', float('nan')):.2f}·{r.get('p_hi', float('nan')):.2f}·{r.get('p_lo', float('nan')):.2f} | {'' if q == 1 else f'{q:.2f}'} |")
    L_ += ['', f"여러 번 본 것(10번 이상 켜진 것 × 둘·고·저): {res['n_tests']}개 중 q≤0.10 {res['n_q10']}개"]
    open(os.path.join(A.out, 'flowturn.md'), 'w', encoding='utf-8').write('\n'.join(L_) + '\n')
    print('\n'.join(L_[:12]))


if __name__ == '__main__':
    main()

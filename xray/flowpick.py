"""사용자가 고른 시각(매도·매수 포인트)에 입출강도 X% 이상이 나오는 조합 찾기
(2026-12-13 사용자 "12:36,13:27,14:18 매도포인트에 매도 80%이상 수치가 나오는 조합 1분이내 다시 80% 진입은 제외 or 30초~3분간 시간별 평균값 적용").

  · 입출강도 = xray/flowsec.py 와 같은 1초 계산(세력 기준 주식 수 · 5호가/10호가 · 창 N초, 판이 그 초에 안 사건만).
  · 두 가지 값: ① 그대로(창 N초) ② 평균 — 창 N초 값을 지난 M초(30·60·90·120·180초) 동안 평균(값이 있는 초만).
  · 켜짐 = X% 아래(또는 값 없음)에서 X% 이상으로 올라선 초. 앞 켜짐 뒤 60초 안에 다시 올라선 것은 세지 않음(사용자: "1분이내 다시 80% 진입은 제외").
  · 맞힘 = 고른 시각의 그 1분(HH:MM:00~59) 안에 X% 이상인 초가 있음(넓게: 1분 앞~1분 뒤까지 3분).
  · 같이 보는 것(모두 3분 안만 — 5분·30분 뒤는 계산하지 않음): 오후 전체 켜짐 수, 그중 다른 3분 고점(저점) 앞 3분 안에 든 것, 나머지(헛 켜짐),
    아무 1분에 X% 이상이 나올 비율 q(우연히 셋 다 맞을 확률 ≈ q³), 맞힌 초부터 3분 안 최대 하락·상승(틱).
  · 결과: --out 폴더의 flowpick.json·flowpick.md. 한국투자·KRX 호출 없음.
"""
import argparse, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')]
import numpy as np                    # noqa: E402
import flowstudy as FS                # noqa: E402
import flowsec as FSC                 # noqa: E402
import flowturn as FT                 # noqa: E402

SHARES = [100, 300, 500, 1000, 2000, 3000, 5000, 7600, 9200, 12000, 15000, 20000]
WINS = [5, 10, 20, 30, 40, 50, 60, 90, 120, 180]
AVGS = [0, 30, 60, 90, 120, 180]      # 0 = 그대로
REFRACT = 60                          # 앞 켜짐 뒤 60초 안 다시 켜짐은 세지 않음
NEAR = 180                            # 다른 3분 고점·저점 앞 3분


def avg(x, M):
    """지난 M초(그 초 포함) 평균 — 값이 있는 초만, 하나도 없으면 NaN"""
    if not M: return x
    v = np.nan_to_num(x, nan=0.0); c = np.isfinite(x).astype(float)
    cv = np.concatenate([[0.0], np.cumsum(v)]); cc = np.concatenate([[0.0], np.cumsum(c)])
    i = np.arange(len(x)); lo = np.maximum(0, i + 1 - M)
    s = cv[i + 1] - cv[lo]; n = cc[i + 1] - cc[lo]
    with np.errstate(invalid='ignore', divide='ignore'): return np.where(n > 0, s / np.maximum(n, 1), np.nan)


def starts(x, lvl, refract=REFRACT):
    on = np.nan_to_num(x, nan=-1.0) >= lvl - 1e-9
    up = np.where(on & ~np.concatenate([[False], on[:-1]]))[0]
    out, last = [], -10 ** 9
    for i in up.tolist():
        if i - last >= refract: out.append(i); last = i
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xd', required=True); ap.add_argument('--day', default='2026-12-11'); ap.add_argument('--code', default='005930')
    ap.add_argument('--name', default='삼성전자'); ap.add_argument('--from', dest='t_from', default='12:00'); ap.add_argument('--to', dest='t_to', default='15:20')
    ap.add_argument('--perm', type=int, default=0); ap.add_argument('--out', default='study_out'); ap.add_argument('--src', default='rec')
    ap.add_argument('--points', default='12:36,13:27,14:18'); ap.add_argument('--side', default='s', choices=['s', 'b']); ap.add_argument('--level', type=float, default=0.8)
    ap.add_argument('--shares', default='')
    A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
    shares = [int(x) for x in A.shares.split(',') if x.strip()] if A.shares.strip() else SHARES
    tf = FS.hms(A.t_from.replace(':', '') + '00'); tt = FS.hms(A.t_to.replace(':', '') + '00')
    msgs, trades = FS.load(A.xd, A.day, A.code, A.src)
    tr_in = [x for x in trades if tf <= x[0] < tt]
    if tr_in[0][0] > tf: tf = tr_in[0][0]
    L = tt - tf
    H, Lo, P = FT.secbars(trades, tf, L)
    hs, ls = FT.turning(H, Lo, 180, 2); tps = hs if A.side == 's' else ls        # 매도 쪽은 고점, 매수 쪽은 저점과 견줌
    pts = [p.strip() for p in A.points.split(',') if p.strip()]
    P0 = [FS.hms(p.replace(':', '') + '00') - tf for p in pts]
    other = [t for t in tps if not any(p0 - 60 <= t <= p0 + 240 for p0 in P0)]                  # 고른 시각 근처가 아닌 3분 고점(저점)
    near_other = np.zeros(L, bool)
    for t in other: near_other[max(0, t - NEAR):t + 1] = True
    near_pt = np.zeros(L, bool)
    for p0 in P0: near_pt[max(0, p0 - 60):min(L, p0 + 120)] = True
    lvl = A.level; t0 = time.time()
    pinfo = []
    for p, p0 in zip(pts, P0):
        nh = [t for t in tps if p0 - 60 <= t <= p0 + 240]
        pinfo.append({'pt': p, 'hi': float(H[p0:p0 + 60].max()), 'lo': float(Lo[p0:p0 + 60].min()),
                      'next_tp': [FS.hm(tf + t) for t in nh], 'next_tp_p': [float(H[t] if A.side == 's' else Lo[t]) for t in nh]})
    res = {'day': A.day, 'code': A.code, 'name': A.name, 'from': FS.hm(tf), 'to': FS.hm(tt), 'points': pinfo, 'side': A.side, 'level': lvl,
           'refract': REFRACT, 'tp_n': len(tps), 'tp_other': [FS.hm(tf + t) for t in other], 'rows': [], 'meta': {}}
    minutes = np.arange(0, L - 59, 60)
    for sh in shares:
        E, mt = FSC.events(msgs, A.code, sh); res['meta'][str(sh)] = mt
        if not mt['n5']: continue
        for hv in (5, 10):
            for N in WINS:
                f = FSC.series(E, tf, L, hv, N); x0 = (1 - f) if A.side == 's' else f
                for M in AVGS:
                    x = avg(x0, M); on = np.nan_to_num(x, nan=-1.0) >= lvl - 1e-9
                    hits = []
                    for p0 in P0:
                        a, b = p0, min(L, p0 + 60); w = np.where(on[a:b])[0]
                        a2, b2 = max(0, p0 - 60), min(L, p0 + 120); w2 = np.where(on[a2:b2])[0]
                        h = {'in': bool(len(w)), 'wide': bool(len(w2))}
                        if len(w2):
                            i = a2 + int(w2[0]); h['t'] = FS.hm(tf + i); h['v'] = round(float(np.nanmax(x[a2:b2])), 3)
                            seg_lo = Lo[i + 1:i + 181]; seg_hi = H[i + 1:i + 181]; tk = FT.tick(P[i])
                            h['dn3'] = round(float((P[i] - seg_lo.min()) / tk), 1) if len(seg_lo) else None      # 3분 안 최대 하락(틱)
                            h['up3'] = round(float((seg_hi.max() - P[i]) / tk), 1) if len(seg_hi) else None      # 3분 안 최대 상승(틱)
                        hits.append(h)
                    st = starts(x, lvl)
                    n_pt = sum(1 for i in st if near_pt[i]); n_oth = sum(1 for i in st if near_other[i] and not near_pt[i])
                    q = float(np.mean([on[m:m + 60].any() for m in minutes]))
                    res['rows'].append({'shares': sh, 'hv': hv, 'win': N, 'avg': M, 'hits': hits, 'n_in': sum(h['in'] for h in hits), 'n_wide': sum(h['wide'] for h in hits),
                                        'eps': len(st), 'eps_pt': n_pt, 'eps_tp': n_oth, 'eps_else': len(st) - n_pt - n_oth,
                                        'tp_hit': int(sum(1 for t in other if on[max(0, t - NEAR):t + 1].any())), 'q': round(q, 4)})
        print(f'  기준 {sh:>6,}주 끝 · {time.time() - t0:.0f}초', flush=True)
    R = res['rows']; k = len(P0)
    res['chance3'] = round(float(sum(r['q'] ** k for r in R)), 2); res['n_combo'] = len(R)
    res['built'] = time.strftime('%Y-%m-%d %H:%M:%S')
    json.dump(res, open(os.path.join(A.out, 'flowpick.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    sd = '매도' if A.side == 's' else '매수'; tpn = '고점' if A.side == 's' else '저점'
    L_ = [f"# {A.name} {A.day} {sd} {lvl * 100:.0f}% 이상이 고른 시각({', '.join(pts)})에 나오는 조합 · 60초 안 다시 켜짐 제외 · 5분·30분 뒤 계산 없음", '']
    for p in pinfo: L_.append(f"- {p['pt']}: 그 1분 체결 {p['lo']:,.0f}~{p['hi']:,.0f} · 가까운 3분 {tpn} {', '.join(f'{t} {v:,.0f}' for t, v in zip(p['next_tp'], p['next_tp_p'])) or '없음'}")
    L_ += ['', f"조합 {len(R)}개(기준 × 5/10호가 × 창 × 그대로/평균) · 우연히 셋 다 맞을 조합 수 기대값 {res['chance3']}개 · 다른 3분 {tpn} {len(other)}개", '']
    hdr = '| 기준 | 호가 | 창 | 평균 | ' + ' | '.join(pts) + f' | 켜짐(오후) | 다른 {tpn} 앞 | 헛 켜짐 | 다른 {tpn} 맞힘 | 아무 1분 q |'
    for title, key, need in (('그 1분 안에 모두', 'n_in', k), ('앞뒤 1분까지 넓혀 모두', 'n_wide', k), (f'앞뒤 1분까지 넓혀 {k - 1}개', 'n_wide', k - 1)):
        rows = sorted([r for r in R if r[key] == need], key=lambda r: (r['eps_else'], r['eps']))
        L_ += [f'## {title} — {len(rows)}개(헛 켜짐 적은 순)', '', hdr, '|' + '---|' * (9 + k)]
        for r in rows[:40]:
            cell = lambda h: '—' if 't' not in h else f"{h['t']} {h['v'] * 100:.0f}% ↓{h['dn3']}↑{h['up3']}" + ('' if h['in'] else '(넓게)')
            L_.append(f"| {r['shares']:,}주 | {r['hv']} | {r['win']}초 | {'그대로' if not r['avg'] else str(r['avg']) + '초'} | " + ' | '.join(cell(h) for h in r['hits'])
                      + f" | {r['eps']} | {r['eps_tp']} | {r['eps_else']} | {r['tp_hit']}/{len(other)} | {r['q'] * 100:.0f}% |")
        L_.append('')
    open(os.path.join(A.out, 'flowpick.md'), 'w', encoding='utf-8').write('\n'.join(L_) + '\n')
    print('\n'.join(L_[:8]))


if __name__ == '__main__':
    main()

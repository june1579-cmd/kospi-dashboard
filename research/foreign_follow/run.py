#!/usr/bin/env python3
"""'바닥 뒤 외국인 연속 순매수' 매수 신호 검증(2026-12-03 사용자 요청 "5일부터 20일까지 전부 검증해").
두 가지 '5~20일'을 모두 본다: (1) 외국인 순매수를 재는 기간 N = 5~20거래일(누적), 연속 순매수 일수 k = 2~20, (2) 산 뒤 보유 기간 H = 5~20거래일.
신호 = [바닥 뒤] 그리고 [외국인 조건]이 처음 함께 맞은 날(앞 10거래일 안에 같은 신호가 없을 때만 새 신호).
  바닥 뒤: 최근 M거래일(5·10·15) 안에 60일 최저 종가가 있고, 그 저점이 120일 최고 종가보다 DD%(10·15·20) 넘게 낮다.
  외국인 A: k일 연속 순매수 / 외국인 B: N일 누적 순매수가 플러스(q0), 또는 그 값이 최근 250일 중 상위 20%(q80)·10%(q90).
매매: 신호 다음 날 시가에 사서 H거래일째 종가에 팜, 왕복 0.3%. 비교 기준 = 같은 '바닥 뒤' 구간의 모든 날(외국인 조건 없이).
고르기: 2015~2023 신호만으로 고르고(6번 이상, 5~20일 평균 수익 1위) 2024~ 는 확인용. 무작위 비교는 난수 고정(seed 7). 자료를 추정으로 채우지 않는다."""
import os, sys, json
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'pkg'))
import reproduce as R
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), 'out'); os.makedirs(OUT, exist_ok=True)
D = R.load(os.path.join(ROOT, 'data', '통합_원자료.xlsx'))
K = D['K'][['open', 'close']].dropna(); K = K[K.index >= '2015-01-02']; c, o = K.close, K.open; idx = c.index; T = len(c)
fo = D['F'].foreign.reindex(idx) / 1000.0                      # 조원
HS = list(range(5, 21)); FEE = 0.003; SPLIT = pd.Timestamp('2024-01-01')
cv, ov = c.values, o.values
fwd = {H: np.array([cv[t + H] / ov[t + 1] - 1 - FEE if t + H < T else np.nan for t in range(T)]) for H in HS}
# 바닥 뒤
# 저점 위치와, 그 저점까지의 고점 대비 하락폭(저점 뒤에 생긴 새 고점은 세지 않는다)
since = np.full(T, 999); ddlow = np.full(T, np.nan)
for t in range(59, T):
    w = cv[t - 59:t + 1]; p = t - 59 + (len(w) - 1 - int(np.argmin(w[::-1])))        # 60일 최저 종가의 위치(같은 값이면 가장 최근)
    since[t] = t - p; ddlow[t] = (cv[p] / cv[max(0, p - 119):p + 1].max() - 1) * 100
consec = np.zeros(T, int)
for t in range(T): consec[t] = (consec[t - 1] + 1 if t else 1) if fo.iloc[t] > 0 else 0
sumN = {N: fo.rolling(N).sum() for N in HS}
qN = {(N, q): sumN[N].rolling(250, min_periods=120).quantile(q) for N in HS for q in (0.8, 0.9)}

def starts(raw):
    raw = np.asarray(raw, bool); s = np.zeros(T, bool); last = -99
    for t in range(T):
        if raw[t]:
            if t - last > 10: s[t] = True
            last = t
    return s

def stat(r):
    r = r[~np.isnan(r)]
    return dict(n=len(r), win=round((r > 0).mean() * 100, 1) if len(r) else np.nan, mean=round(r.mean() * 100, 2) if len(r) else np.nan,
                med=round(np.median(r) * 100, 2) if len(r) else np.nan, worst=round(r.min() * 100, 1) if len(r) else np.nan)

tr = (idx < SPLIT); te = ~tr
rows, SIG = [], {}
for M in (5, 10, 15):
    for DDv in (10, 15, 20):
        base = (since >= 1) & (since <= M) & (ddlow <= -DDv)
        conds = {f'A_k{k}': consec >= k for k in range(2, 21)}
        for N in HS:
            conds[f'B_N{N}_q0'] = (sumN[N] > 0).values
            for q in (0.8, 0.9): conds[f'B_N{N}_q{int(q * 100)}'] = ((sumN[N] > 0) & (sumN[N] >= qN[(N, q)])).values
        for name, cnd in conds.items():
            s = starts(base & cnd); key = f'M{M}_DD{DDv}_{name}'; SIG[key] = (s, base)
            row = dict(key=key, M=M, DD=DDv, foreign=name, n_all=int(s.sum()), n_train=int((s & tr).sum()), n_test=int((s & te).sum()), on_now=bool((base & cnd)[-1]),
                       last_start=str(idx[np.where(s)[0][-1]].date()) if s.any() else '')
            for H in HS:
                for lab, m in (('tr', tr), ('te', te)):
                    st = stat(fwd[H][s & m]); row[f'{lab}_mean_H{H}'] = st['mean']; row[f'{lab}_win_H{H}'] = st['win']
            row['tr_avg'] = np.nanmean([row[f'tr_mean_H{H}'] for H in HS]) if row['n_train'] else np.nan
            row['te_avg'] = np.nanmean([row[f'te_mean_H{H}'] for H in HS]) if row['n_test'] else np.nan
            rows.append(row)
G = pd.DataFrame(rows); G.to_csv(os.path.join(OUT, 'grid.csv'), index=False)
ok = G[(G.n_train >= 6) & (G.n_test >= 3)].sort_values('tr_avg', ascending=False)   # 횟수 조건만(성적은 2015~2023 것만 봄)
best = ok.iloc[0]; s, base = SIG[best.key]
rng = np.random.default_rng(7)

def table(s, base, mask, lab):
    out = []
    for H in HS:
        r = fwd[H][s & mask]; st = stat(r); b = stat(fwd[H][base & mask]); a = stat(fwd[H][mask])
        pool = fwd[H][base & mask]; pool = pool[~np.isnan(pool)]; pct = np.nan
        if st['n'] >= 3 and len(pool) > st['n']:
            sims = np.array([rng.choice(pool, st['n'], replace=False).mean() for _ in range(2000)]); pct = round((sims < np.nanmean(r)).mean() * 100)
        out.append(dict(period=lab, H=H, n=st['n'], win=st['win'], mean=st['mean'], med=st['med'], worst=st['worst'], base_win=b['win'], base_mean=b['mean'], all_win=a['win'], all_mean=a['mean'], pct_vs_base=pct))
    return out
TB = pd.DataFrame(table(s, base, tr, '2015~2023') + table(s, base, te, '2024~')); TB.to_csv(os.path.join(OUT, 'best_by_H.csv'), index=False)
# 신호 날짜 목록(고른 설정)
ev = [dict(date=str(idx[t].date()), kospi=round(cv[t], 2), foreign5_jo=round(float(sumN[5].iloc[t]), 2), consec=int(consec[t]),
           **{f'r{H}': (round(fwd[H][t] * 100, 1) if not np.isnan(fwd[H][t]) else '') for H in (5, 10, 15, 20)}) for t in np.where(s)[0]]
EV = pd.DataFrame(ev); EV.to_csv(os.path.join(OUT, 'best_events.csv'), index=False)
# 외국인 기간 N 별(같은 M·DD, q0 과 q80), 연속 k 별: 보유 20일·10일
side = G[(G.M == best.M) & (G.DD == best.DD)].copy()
# 전체 설정 중 확인 구간에서도 기준보다 나은 비율(여러 번 시험한 영향 보기)
chk = []
for _, g in ok.iterrows():
    s2, b2 = SIG[g.key]
    if (s2 & te).sum() < 3: continue
    d = np.nanmean([np.nanmean(fwd[H][s2 & te]) - np.nanmean(fwd[H][b2 & te]) for H in HS]) * 100
    dtr = np.nanmean([np.nanmean(fwd[H][s2 & tr]) - np.nanmean(fwd[H][b2 & tr]) for H in HS]) * 100
    chk.append((g.key, dtr, d))
CH = pd.DataFrame(chk, columns=['key', 'train_edge', 'test_edge']); CH.to_csv(os.path.join(OUT, 'edge_all.csv'), index=False)
top20 = CH.head(20)
summ = dict(asof=str(idx[-1].date()), configs=len(G), usable=len(ok), best=best.key, best_n_train=int(best.n_train), best_n_test=int(best.n_test), best_on_now=bool(best.on_now), best_last_start=best.last_start,
            share_train_pos=round((CH.train_edge > 0).mean() * 100), share_test_pos=round((CH.test_edge > 0).mean() * 100), top20_test_pos=int((top20.test_edge > 0).sum()),
            corr=round(float(CH.train_edge.corr(CH.test_edge)), 2), on_now=int(G.on_now.sum()))
json.dump(summ, open(os.path.join(OUT, 'summary.json'), 'w'), ensure_ascii=False, indent=1)
L = ['# 바닥 뒤 외국인 순매수 신호 검증', '', f"자료 ~{summ['asof']} · 설정 {summ['configs']}개 중 2015~2023 신호 6번 이상·2024~ 3번 이상 {summ['usable']}개 · 고른 설정 **{best.key}** (2015~2023 {best.n_train}번, 2024~ {best.n_test}번)", '',
     '## 고른 설정: 보유 기간 5~20일', '', '| 기간 | 보유 | 횟수 | 오른 비율 | 평균 | 중앙 | 최악 | 바닥 뒤 전체 평균 | 아무 날 평균 | 무작위 대비 |', '|---|---|---|---|---|---|---|---|---|---|']
L += [f"| {r.period} | {r.H}일 | {r.n} | {r.win}% | {r['mean']:+.2f}% | {r.med:+.2f}% | {r.worst:+.1f}% | {r.base_mean:+.2f}% | {r.all_mean:+.2f}% | {'' if pd.isna(r.pct_vs_base) else str(int(r.pct_vs_base)) + '%'} |" for _, r in TB.iterrows()]
L += ['', '## 신호 날짜(고른 설정)', '', EV.to_markdown(index=False) if len(EV) else '없음', '', '## 여러 설정을 한꺼번에 본 결과(바닥 뒤 전체 대비 초과 수익, 5~20일 평균)', '',
      f"- 2015~2023 에 기준보다 나은 설정 {summ['share_train_pos']}% → 2024~ 에도 나은 설정 {summ['share_test_pos']}%", f"- 2015~2023 상위 20개 중 2024~ 에도 나은 것 {summ['top20_test_pos']}개 · 두 기간 초과 수익의 상관 {summ['corr']}",
      f"- 지금({summ['asof']}) 조건이 맞은 설정 {summ['on_now']}개 / {summ['configs']}개"]
# 생각 그대로의 단순 설정(고르지 않고 미리 정함): 바닥 뒤 10일 안·고점 대비 15% 넘게 하락 + 외국인 조건
L += ['', '## 미리 정한 단순 설정(M10·DD15) — 고르지 않은 결과', '', '| 외국인 조건 | 기간 | 횟수 | 5일 평균(오른 비율) | 10일 | 15일 | 20일 | 바닥 뒤 전체 20일 |', '|---|---|---|---|---|---|---|---|']
for nm in ['A_k3', 'A_k5', 'B_N5_q0', 'B_N5_q80', 'B_N10_q80', 'B_N20_q80']:
    s3, b3 = SIG[f'M10_DD15_{nm}']
    for lab, m in (('2015~2023', tr), ('2024~', te)):
        c5, c10, c15, c20 = (stat(fwd[H][s3 & m]) for H in (5, 10, 15, 20)); bb = stat(fwd[20][b3 & m]); f = lambda x: '—' if not x['n'] else f"{x['mean']:+.1f}%({x['win']:.0f}%)"
        L.append(f"| {nm} | {lab} | {c5['n']} | {f(c5)} | {f(c10)} | {f(c15)} | {f(c20)} | {bb['mean']:+.1f}%({bb['win']:.0f}%) |")
ev5 = [str(idx[t].date()) for t in np.where(SIG['M10_DD15_A_k5'][0])[0]]; L += ['', 'A_k5(5일 연속 순매수) 신호 날짜: ' + ', '.join(ev5)]
open(os.path.join(OUT, 'REPORT.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n'); side.to_csv(os.path.join(OUT, 'same_base.csv'), index=False)
print('\n'.join(L))

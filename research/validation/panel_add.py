# -*- coding: utf-8 -*-
"""과거 급락 기록(stable/panel.csv.gz) 보충 — 이름 규칙 때문에 잘못 빠졌던 일반 회사의 급락 구간 기록.

stable.py 는 이름에 '리츠'·'인프라'·'스팩'이 들어가거나 '우'로 끝나면 걸렀기 때문에 메리츠금융지주·NICE인프라(이름을 바꾼 뒤)·
성우·에코글로우 등이 급락 기록(겪은 급락 수·덜 빠진 비율·6/22·9/23 급락 수익률)에서 빠져 있었다(2026-12-24 확인).
원래 기록(panel.csv.gz)은 그대로 두고, 고친 규칙(screen.EXCL·is_pref)으로는 들어가야 하는 종목만 같은 조건으로 계산해
stable/panel_add.csv.gz 에 따로 둔다. 조건은 stable.py 와 같다:
  고점일 시총 300억 원 이상, 최근 104주 중 50주 이상 주간 자료, 최근 13주 중 등락 0 인 주 4개 미만, 그 구간 등락률이 있고 0 이 아님.
  초과 수익(x) = 구간 등락률 − 그 구간 같은 시장 보통 종목 등락률(원래 기록의 med_ret 그대로), 덜 빠짐(beat) = x > 0.
받아 둔 raw/(주간·구간 등락률·고점일 시총 단면)만 읽는다. KRX 접속 없음.
  python panel_add.py            # 보충 파일을 만들고, 원래 기록에 있는 종목 몇 개로 같은 값이 나오는지 대조
"""
import os, glob
import numpy as np, pandas as pd
import screen as SCR

ROOT = os.path.dirname(os.path.abspath(__file__)); RAW = os.path.join(ROOT, 'raw'); OUT = os.path.join(ROOT, 'stable')
MK = ('KOSPI', 'KOSDAQ')
OLD_EXCL = '스팩|SPAC|리츠|ETN|ETF|KODEX|TIGER|기업인수목적|인프라|맥쿼리|선박|부동산투자'   # stable.py 가 쓴 규칙
OLD_PREF = r'우$|우B$|우C$|\d우'


def rd(p):
    f = os.path.join(RAW, p)
    if not os.path.exists(f): return None
    try: d = pd.read_csv(f, compression='gzip', index_col=0)
    except Exception: return None
    d.index = d.index.astype(str).str.zfill(6); return d


def main():
    ix = pd.read_csv(os.path.join(RAW, 'index_daily.csv.gz'), dtype={'date': str}).sort_values('date')
    days = pd.Index(ix['date'].astype(str))
    nxt = lambda d: (days[days.searchsorted(d, side='right')] if days.searchsorted(d, side='right') < len(days) else None)
    ep = pd.read_csv(os.path.join(ROOT, 'episodes.csv'), dtype={'peak': str, 'trough': str}).sort_values('peak').reset_index(drop=True)
    P0 = pd.read_csv(os.path.join(OUT, 'panel.csv.gz'), dtype={'code': str, 'peak': str, 'trough': str}); P0['code'] = P0['code'].str.zfill(6)
    med0 = P0.groupby(['peak', 'market']).med_ret.first().to_dict()
    have = set(zip(P0.code, P0.peak))
    W, NAME = {}, {}
    for m in MK:
        R = {}
        for f in sorted(glob.glob(os.path.join(RAW, 'weekly', f'W_{m}_*.csv.gz'))):
            df = rd(os.path.relpath(f, RAW))
            if df is None or df.empty: continue
            R[os.path.basename(f)[-15:-7]] = df['등락률'].astype(float) / 100
            NAME.update(df['종목명'].to_dict())
        W[m] = pd.DataFrame(R)
    add, chk = [], []
    for i, e in ep.iterrows():
        T, TR = str(e['peak']), str(e['trough']); a = nxt(T)
        for m in MK:
            cols = [c for c in W[m].columns if c <= T]
            if len(cols) < 60 or (T, m) not in med0: continue
            P = rd(f'period/P_{m}_{a}_{TR}.csv.gz'); CAP = rd(f'snap/CAP_{m}_{T}.csv.gz')
            if P is None or CAP is None: continue
            U = pd.DataFrame(index=CAP.index)
            U['name'] = P['종목명'].reindex(U.index).fillna(pd.Series(NAME)).reindex(U.index)
            U['mcap'] = CAP['시가총액'].astype(float)
            nm = U['name'].astype(str)
            old_out = nm.str.contains(OLD_EXCL, na=False) | nm.str.contains(OLD_PREF, na=False)
            new_out = nm.str.contains(SCR.EXCL, na=False) | SCR.is_pref(U.index)
            U['sel'] = np.where(old_out & ~new_out, 'add', np.where(~old_out & ~new_out, 'same', 'out'))
            U = U[(U['mcap'] >= 3e10) & (U['sel'] != 'out') & U.index.isin(W[m].index)]
            w = W[m].loc[U.index, cols]
            U = U[(w[cols[-104:]].notna().sum(axis=1) >= 50) & ((w[cols[-13:]] == 0).sum(axis=1) < 4)]
            U['ret'] = (P['등락률'].astype(float) / 100).reindex(U.index)
            U = U[U['ret'].notna() & (U['ret'] != 0)]
            med = med0[(T, m)]
            U['x'] = U['ret'] - med; U['beat'] = (U['x'] > 0).astype(int)
            U['market'] = m; U['peak'] = T; U['trough'] = TR; U['med_ret'] = med
            A = U[U['sel'] == 'add']
            A = A[[(c, T) not in have for c in A.index]]
            add.append(A.rename_axis('code').reset_index()[['code', 'name', 'market', 'peak', 'trough', 'mcap', 'ret', 'med_ret', 'x', 'beat']])
            # 대조: 원래 기록에 있는 종목은 같은 값이 나와야 한다
            S_ = U[U['sel'] == 'same']
            o = P0[(P0.peak == T) & (P0.market == m)].set_index('code')
            j = S_.index.intersection(o.index)
            chk.append(dict(peak=T, market=m, mine=len(S_), orig=len(o), both=len(j), only_mine=len(S_.index.difference(o.index)), only_orig=len(o.index.difference(S_.index)),
                            ret_diff=float((S_.loc[j, 'ret'] - o.loc[j, 'ret']).abs().max()) if len(j) else np.nan, beat_diff=int((S_.loc[j, 'beat'] != o.loc[j, 'beat']).sum()) if len(j) else 0))
    A = pd.concat(add, ignore_index=True)
    A.to_csv(os.path.join(OUT, 'panel_add.csv.gz'), index=False, compression='gzip')
    C = pd.DataFrame(chk)
    print('원래 기록과 대조(같은 규칙 종목): 구간·시장', len(C), '· 겹친 종목 수 합', int(C.both.sum()), '· 내 쪽에만', int(C.only_mine.sum()), '· 원래에만', int(C.only_orig.sum()),
          '· 등락률 차이 최대', float(C.ret_diff.max()), '· 덜 빠짐 판정 다른 건수', int(C.beat_diff.sum()))
    print('보충 줄', len(A), '· 종목', A.code.nunique())
    g = A.groupby('code').agg(name=('name', 'last'), n=('x', 'size'), rate=('beat', 'mean'), first=('peak', 'min'), last=('peak', 'max'))
    print(g.sort_values('n', ascending=False).to_string())


if __name__ == '__main__':
    main()

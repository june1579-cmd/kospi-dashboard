# -*- coding: utf-8 -*-
"""PC 분봉 수집기의 전 종목 1분봉(parquet) → 태양·그림자용 1분 묶음(npz) (2026-12-07)

  python lead/pc2bars.py --src <…/data/krx> --out <lead-data 가지>/bars [--themes theme/data/themes.json] [--force]

  · --src 아래의 YYYY-MM/YYYYMMDD.parquet 를 읽는다(열: code, stck_cntg_hour, stck_prpr, stck_oprc, acml_tr_pbmn).
  · 날마다 코스피 종목 가운데 그날 거래대금 상위 500 의 분 종가·시가, 거래대금, 지수 비중과
    전 코스피 종목 시가총액 합으로 만든 합성 지수, 지수 ETF 4개(069500·122630·114800·252670)를 bars/YYYY-MM/YYYYMMDD.npz 로 적는다.
  · 이미 있는 날은 건너뛴다(--force 로 다시 만듦). bars/summary.csv 에 날마다 한 줄.
  · 상장주식수 근사 = theme/data/themes.json 의 전일 시가총액 ÷ 기준가(구성표 기준일의 값을 모든 날에 쓴다 — 증자·감자가 있었던 종목은 비중이 조금 어긋난다).
  첫 67일(2025-11-17 ~ 2026-03-10)을 만든 계산과 같은 식이다. pandas·pyarrow 가 필요하다. 값은 읽기만 한다 — 한국투자·KRX 호출 없음.
"""
import argparse, glob, json, os, sys, time
import numpy as np, pandas as pd, pyarrow.parquet as pq

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ETF = ['069500', '122630', '114800', '252670']                        # KODEX 200 · 레버리지 · 인버스 · 200선물인버스2X
GRID = [h * 100 + m for h in range(9, 16) for m in range(60) if 900 <= h * 100 + m <= 1519] + [1530]
GS = set(GRID); NTOP = 500


def one(fp, SH):
    """하루치 parquet → (npz 에 넣을 것, 요약 한 줄)"""
    d = os.path.basename(fp)[:8]
    df = pq.read_table(fp, columns=['code', 'stck_cntg_hour', 'stck_prpr', 'stck_oprc', 'acml_tr_pbmn']).to_pandas()
    df = df[df['code'].isin(SH) | df['code'].isin(ETF)]
    df['hm'] = df['stck_cntg_hour'].str.slice(0, 4).astype(int)
    df = df[df['hm'].isin(GS)].drop_duplicates(['code', 'hm'], keep='last')
    px = df.pivot(index='code', columns='hm', values='stck_prpr').reindex(columns=GRID)
    op = df.pivot(index='code', columns='hm', values='stck_oprc').reindex(columns=GRID)
    nbar = px.notna().sum(axis=1)
    dval = df.groupby('code')['acml_tr_pbmn'].max()
    first_open = op.bfill(axis=1).iloc[:, 0]                      # 그날 첫 봉의 시가(첫 체결 전 구간을 채우는 값)
    pxf = px.ffill(axis=1)
    pxf = pxf.apply(lambda col: col.fillna(first_open))           # 첫 체결 전 = 그날 첫 시가
    opf = op.where(op.notna(), pxf.shift(1, axis=1))              # 봉이 없는 분의 시가 = 직전 종가
    opf = opf.apply(lambda col: col.fillna(first_open))
    ks = [c for c in pxf.index if c in SH]
    if len(ks) < 300: raise RuntimeError(f'{d}: 코스피 종목이 {len(ks)}개뿐 — 아직 다 받지 않은 날일 수 있음')
    sh = np.array([SH[c] for c in ks])
    P = pxf.loc[ks].to_numpy(dtype=float)
    cap = P * sh[:, None]
    idx = cap.sum(axis=0)                                         # 합성 코스피(시가총액 합, 원)
    w0 = cap[:, 0] / idx[0]
    order = dval.reindex(ks).fillna(0).sort_values(ascending=False).index[:NTOP]
    pos = {c: i for i, c in enumerate(ks)}
    sel = [pos[c] for c in order]
    e_ok = [c for c in ETF if c in pxf.index]
    arrs = dict(date=np.array(d), t=np.array(GRID, dtype=np.int16), codes=np.array(list(order)),
                px=pxf.loc[list(order)].to_numpy(dtype=np.int32), op=opf.loc[list(order)].to_numpy(dtype=np.int32),
                dval=dval.reindex(order).to_numpy(dtype=np.int64), w=w0[sel].astype(np.float32), nbar=nbar.reindex(order).to_numpy(dtype=np.int16),
                idx=idx / 1e12, n_all=np.array(len(ks)),
                etf_codes=np.array(e_ok), etf_px=pxf.loc[e_ok].to_numpy(dtype=np.int32), etf_op=opf.loc[e_ok].to_numpy(dtype=np.int32))
    summ = dict(date=d, n_all=len(ks), idx_open=idx[0] / 1e12, idx_1519=idx[-2] / 1e12, idx_close=idx[-1] / 1e12,
                top300_share=float(np.sort(w0)[::-1][:300].sum()), w_max=float(w0.max()), n_etf=len(e_ok),
                val300_eok=float(dval.reindex(order[:300]).sum() / 1e8), min_val300_eok=float(dval.reindex(order[:300]).min() / 1e8),
                nbar_p10_top300=float(nbar.reindex(order[:300]).quantile(0.1)))
    return arrs, summ


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--src', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--themes', default=os.path.join(ROOT, 'theme', 'data', 'themes.json')); ap.add_argument('--force', action='store_true'); a = ap.parse_args()
    M = json.load(open(a.themes, encoding='utf-8'))
    K = {c: v for c, v in M['stocks'].items() if v[1] == 'K'}            # 이름, 시장, 기준가, 전일 시가총액(억원), 표시
    SH = {c: v[3] * 1e8 / v[2] for c, v in K.items() if v[2] and v[3]}   # 상장주식수 근사
    files = sorted(glob.glob(os.path.join(a.src, '*', '*.parquet')))
    print('구성표 기준', M.get('asof'), '· 코스피 종목', len(K), '· 받은 날', len(files), flush=True)
    sp = os.path.join(a.out, 'summary.csv'); S = pd.read_csv(sp, dtype={'date': str}) if os.path.exists(sp) else pd.DataFrame()
    new = []; bad = []; t0 = time.time()
    for fp in files:
        d = os.path.basename(fp)[:8]; ym = f'{d[:4]}-{d[4:6]}'; dst = os.path.join(a.out, ym, d + '.npz')
        if os.path.exists(dst) and not a.force: continue
        try: arrs, summ = one(fp, SH)
        except Exception as e: bad.append(d); print('건너뜀', d, type(e).__name__, str(e)[:100], flush=True); continue
        os.makedirs(os.path.dirname(dst), exist_ok=True); np.savez_compressed(dst, **arrs); new.append(summ)
    if new:
        S = pd.concat([S[~S['date'].isin([x['date'] for x in new])] if len(S) else S, pd.DataFrame(new)], ignore_index=True).sort_values('date'); S.to_csv(sp, index=False)
    print('새로 만든 날', len(new), [x['date'] for x in new][:12], '· 건너뛴 날', bad, '· 걸린 시간', round(time.time() - t0, 1), '초 · 묶음 전체', len(glob.glob(os.path.join(a.out, '*', '*.npz'))), '일', flush=True)
    return 0 if not bad else 2


if __name__ == '__main__':
    sys.exit(main())

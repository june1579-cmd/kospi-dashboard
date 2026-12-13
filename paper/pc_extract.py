# PC 분봉 수집기(C:\Users\Stan\Desktop\stocks\data\krx\연-월\날짜.parquet — 전 종목 1분봉)에서 시험에 쓸 만큼만 덜어 내 5분 묶음으로 줄인다.
#   2026-12-13 사용자 요청("수익이 나아지지 않는 이유를 찾고 나아지기 위해 필요한 것을 찾아 · pc에 있는 자료도 활용").
#   PC 파일은 하루 15MB(1년 3.9GB)라 저장소에 그대로 올릴 수 없다 → 테마 계산에 쓰는 주도 종목 + 테마마다 시가총액 큰 5종목(지금 837개)만,
#   09:00~15:30 을 5분 묶음(시가·고가·저가·종가·거래량·누적 거래대금)으로 줄여 pc-bars 가지의 b5/날짜.parquet 로 올린다(하루 약 0.5MB).
#   묶음 눈금 g(09:00, 09:05 … 15:30) = 1분봉 시각이 (g−5분, g] 인 것. 그래서
#     · 눈금 g 의 종가·누적 거래대금 = 테마 강세 과거 계산(theme/hist.py)이 그 눈금에서 본 값(시각이 g 이하인 마지막 1분봉)과 같고
#     · 눈금 g+5 의 시가 = g 를 본 직후 살 수 있는 첫 값(g+1분 1분봉 시가)이다.
#   쓰는 법(PC 파일을 받아 둔 곳에서): python paper/pc_extract.py --src <krx 폴더> --td <theme-data 가지> --out <pc-bars 가지>/b5
import argparse, glob, json, os, sys

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
K_MEMBERS = 5


def universe(td):
    M = json.load(open(os.path.join(ROOT, 'theme', 'data', 'themes.json'), encoding='utf-8')); ST = M.get('stocks', {})
    L = json.load(open(os.path.join(td, 'hist', 'leaders.json'), encoding='utf-8'))['codes']
    U = set(L)
    for t in M['themes']:
        cs = [c for c in t.get('codes', []) if c in ST and not (len(ST[c]) > 4 and ST[c][4])]
        U |= set(sorted(cs, key=lambda c: (-(ST[c][3] or 0), c))[:K_MEMBERS])
    return U


def one(path, U):
    df = pq.read_table(path, columns=['code', 'stck_cntg_hour', 'stck_oprc', 'stck_hgpr', 'stck_lwpr', 'stck_prpr', 'cntg_vol', 'acml_tr_pbmn']).to_pandas()
    df = df[df['code'].isin(U)]
    hh = df['stck_cntg_hour'].astype(str).str.zfill(6)
    m = hh.str[:2].astype(int) * 60 + hh.str[2:4].astype(int)
    df = df.assign(m=m.values)[(m.values >= 540) & (m.values <= 930)]
    df = df[(df['stck_prpr'] > 0) & (df['stck_oprc'] > 0)].sort_values(['code', 'm'])
    df['g'] = (540 + 5 * np.ceil((df['m'] - 540) / 5.0)).astype('int16')
    a = df.groupby(['code', 'g'], sort=True).agg(o=('stck_oprc', 'first'), h=('stck_hgpr', 'max'), l=('stck_lwpr', 'min'), c=('stck_prpr', 'last'),
                                                v=('cntg_vol', 'sum'), cv=('acml_tr_pbmn', 'last')).reset_index()
    for k in ('o', 'h', 'l', 'c'): a[k] = a[k].astype('int32')
    return a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True); ap.add_argument('--td', required=True); ap.add_argument('--out', required=True); ap.add_argument('--rm', action='store_true')
    a = ap.parse_args()
    U = universe(a.td); os.makedirs(a.out, exist_ok=True)
    files = sorted(glob.glob(os.path.join(a.src, '**', '2*.parquet'), recursive=True)); done = 0
    for f in files:
        ds = os.path.basename(f)[:8]; d = f'{ds[:4]}-{ds[4:6]}-{ds[6:]}'; out = os.path.join(a.out, d + '.parquet')
        if not os.path.exists(out):
            try: t = one(f, U)
            except Exception as e:
                print('읽기 실패', f, repr(e)[:120]); continue
            pq.write_table(pa.Table.from_pandas(t, preserve_index=False), out, compression='zstd', compression_level=9, use_dictionary=['code'])
            done += 1
        if a.rm: os.remove(f)
    print('종목', len(U), '· 만든 날', done, '· 전체', len(glob.glob(os.path.join(a.out, '2*.parquet'))))


if __name__ == '__main__':
    sys.exit(main())

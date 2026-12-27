# -*- coding: utf-8 -*-
# 장중 도달 확률 — 실험용 '쌓는 자료' 값 뽑기 · 2026-12-26 사용자 지시 "확률을 높이기 위해 할수있는 실험을 준비해"(자료 = 있는 자료 + 쌓는 자료 등록)
#   새 수집이 아니다. 이미 쌓이고 있는 기록을 '읽기만' 해서, 판 시각(10:00·13:00·14:50) 바로 앞에 알 수 있던 값을 하루 한 줄로 옮겨 적는다.
#     · 실시간 수급 기록(intraday-flow 가지 flow/YYYY-MM/날짜.csv · 날짜_x.csv · 날짜_prog.csv — 약 6초·35초 간격, 2026-11-26~)
#     · 미국 주간거래 5분봉(us-bars 가지 d/YYYY-MM/날짜.csv.gz — 뉴욕 20:00~04:00 = 한국 겨울 10:00~18:00, 2026-12-08부터 온전)
#   만드는 것: reach/out/exp_feat.csv (date + 아래 값들). reach/exp.py 의 '쌓는 중' 실험이 이 표를 읽어, 값 있는 날이 70일이 되면 정식 시험한다.
#   값의 뜻(모두 판 시각 T 의 00초 '앞'에 받은 마지막 값 — 그 시각에 화면으로 볼 수 있던 것. 오래된 값(STALE 초 넘음)은 빈칸):
#     ffq{T} 코스피200 선물 외국인 누적 순매수(계약)   — 모의투자 연구소 '10시 이후 선물' 판의 신호와 같은 열·같은 식(paper/a10lib.sig_at)
#     sfa{T} 주식선물(시장 전체) 외국인 누적 순매수 대금 · soa{T} 주식선물 기관 누적 순매수 대금(한국투자가 주는 단위 그대로 — 부호만 쓴다. 시장 코드 999·S001 이라 코스피 현물이 아님 — 2026-12-27 이름만 바로잡음)
#     pna{T} 프로그램 비차익 누적 순매수 대금
#     us30{T} 미국 주간거래(QQQ·SPY 평균): T 앞 30분의 등락(%) — 끝난 5분봉만(봉 시작 + 5분 ≤ T).
#             이 5분봉에는 다른 날 체결이 섞인 봉이 가끔 있어(us-bars README), T 까지의 최근 12봉 종가 중앙값에서 1% 넘게 벗어난 봉은 버린다(그 시각까지의 값만으로 거름).
#   지난 날 값은 바뀌지 않는다: 표에 없는 날과 가장 최근 3일만 다시 읽는다(장중에 돌려 덜 찬 날을 다음 실행이 채우게).
#   하지 않는 것: 실시간 호가 잔량·체결 강도는 넣지 않는다 — 사용자 기준(2026-12-13 "입출강도는 1초~3분 안만 본다")에 따라 긴 시간 뒤 경로에 쓰지 않음.
import argparse, glob, os
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTF = os.path.join(ROOT, 'reach', 'out', 'exp_feat.csv')
TS = ('1000', '1300', '1450')
STALE, STALE_PROG = 120, 420                               # 초: 수급(약 6초 간격)은 2분, 프로그램(약 35초 간격·가끔 6분 비는 구간)은 7분 넘게 오래됐으면 빈칸
COLS = ['date'] + [f'{k}{T}' for T in TS for k in ('ffq', 'sfa', 'soa', 'pna', 'us30')]
US_SYMS, US_JUMP = ('QQQ', 'SPY'), 0.01
sec = lambda T: int(T[:2]) * 3600 + int(T[2:]) * 60


def _ser(path, col):
    """(하루 중 초, 값) — 파일이 없거나 못 읽으면 None"""
    if not os.path.exists(path): return None
    try:
        f = pd.read_csv(path, usecols=['ts', col]).dropna(); hh = f['ts'].str.split(':', expand=True).astype(int)
        f['s'] = hh[0] * 3600 + hh[1] * 60 + hh[2]; f = f.sort_values('s'); return f['s'].to_numpy(), f[col].to_numpy(float)
    except Exception: return None


def at(r, T, stale):
    """T 앞(ts < T)의 마지막 값. 없거나 stale 초 넘게 오래됐으면 빈칸 — paper/a10lib.sig_at 과 같은 식"""
    if r is None: return np.nan
    ts, q = r; i = int(np.searchsorted(ts, T, 'left')) - 1
    if i < 0 or ts[i] < T - stale: return np.nan
    return float(q[i])


def day_flow(flowdir, d):
    b = os.path.join(flowdir, d[:7], d); o = {}
    src = (('ffq', b + '.csv', 'f_frgn_ntby_qty', STALE), ('sfa', b + '_x.csv', 's_frgn_ntby_tr_pbmn', STALE), ('soa', b + '_x.csv', 's_orgn_ntby_tr_pbmn', STALE), ('pna', b + '_prog.csv', 'nabt_smtn_ntby_tr_pbmn', STALE_PROG))
    for k, p, col, st in src:
        r = _ser(p, col)
        for T in TS: o[f'{k}{T}'] = at(r, sec(T), st)
    return o


def day_us(usdir, d):
    """미국 주간거래 5분봉(QQQ·SPY): T 앞 30분 등락(%)의 평균. 끝난 봉만 쓰고, 섞인 봉을 거른 뒤 마지막 봉·기준 봉이 각각 15분 넘게 오래됐으면 그 종목은 뺀다."""
    o = {f'us30{T}': np.nan for T in TS}; p = os.path.join(usdir, d[:7], d + '.csv.gz')
    if not os.path.exists(p): return o
    try:
        x = pd.read_csv(p, usecols=['kst', 'sym', 'close']); x = x[x['kst'].astype(str).str.startswith(d)].dropna()
        for T in TS:
            t = sec(T); rs = []
            for sym in US_SYMS:
                q = x[x['sym'] == sym]
                if not len(q): continue
                hm = q['kst'].astype(str).str[11:16]; en = (hm.str[:2].astype(int) * 3600 + hm.str[3:5].astype(int) * 60 + 300).to_numpy(); cl = q['close'].to_numpy(float); k = np.argsort(en); en, cl = en[k], cl[k]
                m = en <= t; en, cl = en[m], cl[m]
                if len(cl) < 4: continue
                med = np.median(cl[-12:]); g = np.abs(cl / med - 1) <= US_JUMP; en, cl = en[g], cl[g]
                j1 = len(en) - 1; j0 = int(np.searchsorted(en, t - 1800, 'right')) - 1
                if j0 >= 0 and j1 > j0 and en[j1] >= t - 900 and en[j0] >= t - 1800 - 900 and cl[j0] > 0: rs.append(100 * (cl[j1] / cl[j0] - 1))
            if rs: o[f'us30{T}'] = round(float(np.mean(rs)), 4)
    except Exception: pass
    return o


def build(flowdir=None, usdir=None, out=OUTF, redo=3):
    try: old = pd.read_csv(out, dtype={'date': str}).drop_duplicates('date', keep='last').set_index('date')
    except Exception: old = pd.DataFrame(columns=COLS[1:])
    old = old.reindex(columns=COLS[1:]); have = set(old.index)
    days = set()
    if flowdir: days |= {os.path.basename(f)[:10] for f in glob.glob(os.path.join(flowdir, '*', '????-??-??.csv'))}
    if usdir: days |= {os.path.basename(f)[:10] for f in glob.glob(os.path.join(usdir, '*', '????-??-??.csv.gz'))}
    todo = sorted(d for d in days if d not in have) + sorted(d for d in days if d in have)[-redo:]
    rows = {}
    for d in sorted(set(todo)):
        r = {}
        if flowdir: r.update(day_flow(flowdir, d))
        if usdir: r.update(day_us(usdir, d))
        prev = old.loc[d].to_dict() if d in have else {}
        rows[d] = {c: (r[c] if c in r and r[c] == r[c] else prev.get(c, np.nan)) for c in COLS[1:]}     # 새로 읽지 못한 칸은 전에 적어 둔 값을 지키고(원자료 범위가 줄어도 지우지 않음), 읽은 칸만 바꾼다
    new = pd.DataFrame.from_dict(rows, orient='index', columns=COLS[1:]) if rows else pd.DataFrame(columns=COLS[1:])
    allr = pd.concat([old[~old.index.isin(new.index)], new]).sort_index(); allr = allr[allr.notna().any(axis=1)]; allr.index.name = 'date'
    os.makedirs(os.path.dirname(out), exist_ok=True); allr.reset_index().to_csv(out, index=False, lineterminator='\n')
    print('실험용 쌓는 자료', len(allr), '일', (allr.index[0], allr.index[-1]) if len(allr) else '', '· 이번에 읽은 날', len(rows), '· 값 있는 날:', {c: int(allr[c].notna().sum()) for c in ('ffq1000', 'ffq1300', 'sfa1000', 'pna1000', 'us301300', 'us301450')}, flush=True)
    return allr


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--flow', default=''); ap.add_argument('--usb', default=''); ap.add_argument('--out', default=OUTF)
    a = ap.parse_args()
    build(a.flow if a.flow and os.path.isdir(a.flow) else None, a.usb if a.usb and os.path.isdir(a.usb) else None, a.out)

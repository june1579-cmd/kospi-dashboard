#!/usr/bin/env python3
"""연구소 S-1224 덧붙임 10 공통 부분 — 달리는 고가·저가 등 미리 셈하기, 매도 한 번에 나오기 10가지 손익. 읽기만 한다."""
import numpy as np
import pandas as pd

MODES = ('마감', '60분 뒤', '120분 뒤', '0.5% 되오르면', '다음 저점 확인'); NM = 10; MULT = {'선물': 250000, '삼성전자': 100}   # 선물 1계약 · 삼성전자 100주          # 나오기 5가지 × 손절 없음(0~4)/있음(5~9)


def prep(T):
    Hn, Ln = np.where(T.valid, T.H, -np.inf), np.where(T.valid, T.L, np.inf); V0 = np.nan_to_num(T.V)
    T.rH, T.rL = np.maximum.accumulate(Hn, 1), np.minimum.accumulate(Ln, 1); T.cV = np.cumsum(V0, 1); T.nb = np.cumsum(T.valid, 1)
    T.cPV = np.cumsum(np.nan_to_num((T.H + T.L + T.C) / 3) * V0, 1); T.cE = np.cumsum(T.E, 1); T.cVB = np.cumsum(np.nan_to_num(T.VB), 1); T.vbok = ~np.isnan(T.VB).all(1)
    T.fC = pd.DataFrame(T.C).ffill(axis=1).to_numpy()


def sim10(T, i, t, Hs, zx, FEE):
    """t 분 다음 봉 시가에 불리한 쪽 1칸으로 매도 → 나오기 10가지(5가지 × 손절 없음/있음)의 순수익률(%), 비용 2배(2칸) 순수익률, 들어간 값. 덧붙임 9 short() 와 같은 순서"""
    O, H, L = T.O[i], T.H[i], T.L[i]; J = T.idx(i); J = J[J > t]
    if not len(J) or T.t(J[0]) > T.m1: return None
    je = int(J[0]); oe = O[je]; tk = T.tick(oe); X = [None] * NM; TK = [tk] * NM; low = np.inf; zp = [False, False]; left = NM
    for j in J:
        o, h = O[j], H[j]
        for s in (0, 1):
            k = 4 + 5 * s
            if zp[s] and X[k] is None: X[k] = o; left -= 1
        if h > Hs:
            px = max(Hs, o)
            for k in range(5, NM):
                if X[k] is None: X[k] = px; left -= 1
        if j > je:
            d = j - je
            if d >= 60:
                for k in (1, 6):
                    if X[k] is None: X[k] = o; left -= 1
            if d >= 120:
                for k in (2, 7):
                    if X[k] is None: X[k] = o; left -= 1
            if low < np.inf:
                if h >= low * 1.005:
                    px = max(low * 1.005, o)
                    for k in (3, 8):
                        if X[k] is None: X[k] = px; left -= 1
                if h >= low * (1 + zx): zp = [True, True]
        if L[j] < low: low = L[j]
        if left <= 1 and X[5] is not None: break
    cl = T.close[i]; tkc = T.tick(cl)
    for k in range(NM):
        if X[k] is None: X[k] = cl; TK[k] = tkc
    X = np.array(X, float); TK = np.array(TK, float); e1, e2 = oe - tk, oe - 2 * tk
    return je, ((e1 - (X + TK)) / e1 - 2 * FEE / 100) * 100, ((e2 - (X + 2 * TK)) / e2 - 2 * FEE / 100) * 100, float(e1)

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""매물대 — 투자자 평단 (2026-12-26 사용자 요청 "외국인 평단이 정확한지 검증해" → 고칠 방향 '보유 물량 평단', 허용 오차 0.2%)

  외국인(종목)   보유 물량 평단 — 실제 외국인 보유 주수(네이버 보유율 × KRX 상장주식수)에 맞춘 평균 단가.
                 날마다 ① 한국투자 공식 매도 수량만큼 평단 그대로 덜어 내고 ② 공식 매수 수량·금액을 더한 뒤 ③ 실제 보유 주수로 크기를 맞춘다(③은 평단을 바꾸지 않음).
  외국인(코스피)  보유 물량 평단 — KRX 외국인 보유 시총 ÷ 코스피 종가(= 지수 1pt 단위 물량)에 맞춤. 보유 자료가 2024-10-02 부터라 그 앞은 비움.
  외국인(선물)   포지션 평단 — 투자자별 보유(미결제)는 공개되지 않아, 공식 순매수 계약·금액으로 매수·매도 포지션을 모두 쌓는다(반감기 120·500·750거래일).
  기관·개인      최근 순매수 평단 — 공식 순매수 수량·금액(반감기 120·500·750거래일). 순매도는 평단 그대로 비율로 덜어 냄. 코스피는 금액 ÷ 그날 지수로 물량 단위를 맞춤.
공통: 가격 칸마다 수량과 '산 금액'을 함께 쌓아 평단 = 금액 합 ÷ 수량 합(칸 가운데 값으로 반올림하지 않음). 칸은 25%·75% 구간·이익 비율에만 쓴다.
검증(verify): 같은 입력을 칸 없이 따로 계산(독립 재계산)·공식 순매수 금액 대조·보유 주수 대조·증권사식 기간 평단(20·60·120일).
"""
import json, os
import numpy as np
import pandas as pd

NB = 480
TOL = 0.2                      # 사용자 선택 허용 오차(%)
FUT_MULT_CHANGE = '2017-03-27'  # 코스피200 선물 거래승수 50만 → 25만


def rd(path, **kw):
    if not os.path.exists(path): return None
    try: return pd.read_csv(path, **kw)
    except Exception: return None


def pick(df, *names):
    """있는 칸 이름 가운데 처음 것(한국투자 응답 칸 이름이 조회마다 조금 다름)"""
    for n in names:
        if df is not None and n in df.columns: return pd.to_numeric(df[n], errors='coerce')
    return None


# ═════════════════════════ 장부
class Book:
    """가격 칸(로그 nb칸)별 수량·산 금액 — 한 방향(side +1 매수 물량, -1 매도 포지션)"""

    def __init__(self, lo, hi, nb=NB):
        self.a = float(np.log(max(lo, 1e-9))) - 1e-3; self.b = float(np.log(max(hi, lo * 1.0001))) + 1e-3; self.nb = nb
        self.st = (self.b - self.a) / nb; self.ctr = np.exp(self.a + (np.arange(nb) + 0.5) * self.st)
        self.q = np.zeros(nb); self.v = np.zeros(nb); self.side = 0

    def idx(self, p):
        return int(min(self.nb - 1, max(0, (np.log(p) - self.a) // self.st)))

    def add(self, qty, val, p):
        if not (np.isfinite(qty) and np.isfinite(val)) or qty <= 0: return
        if not (np.isfinite(p) and p > 0): p = val / qty
        if not (np.isfinite(p) and p > 0): return
        k = self.idx(p); self.q[k] += qty; self.v[k] += val

    def scale(self, f):
        self.q *= f; self.v *= f

    def reset(self):
        self.q[:] = 0.0; self.v[:] = 0.0; self.side = 0

    def Q(self):
        return float(self.q.sum())

    def stats(self, px):
        Q = float(self.q.sum())
        if not (Q > 0 and np.isfinite(Q)): return (np.nan,) * 5
        cost = float(self.v.sum() / Q)
        pb = np.where(self.q > 0, self.v / np.where(self.q > 0, self.q, 1.0), self.ctr)
        cdf = np.cumsum(self.q) / Q
        q25 = float(pb[min(self.nb - 1, int(np.searchsorted(cdf, 0.25)))]); q75 = float(pb[min(self.nb - 1, int(np.searchsorted(cdf, 0.75)))])
        if np.isfinite(px): prof = float(self.q[pb < px].sum() / Q) if self.side >= 0 else float(self.q[pb > px].sum() / Q)
        else: prof = np.nan
        return cost, q25, q75, prof, Q * (1.0 if self.side >= 0 else -1.0)


def _rng(*arrs):
    v = np.concatenate([np.asarray(a, float)[np.isfinite(np.asarray(a, float)) & (np.asarray(a, float) > 0)] for a in arrs if a is not None])
    return (float(v.min()) * 0.7, float(v.max()) * 1.3) if len(v) else (1.0, 2.0)


# ═════════════════════════ 보유 물량 평단(종목·코스피 외국인)
def holdings_path(px, vwap, ba, sa, bq, sq, H, lo, hi):
    """px 종가(이익 비율) · vwap 그날 평균 단가(금액 → 수량, 공식 수량이 없을 때) · ba/sa 공식 매수·매도 금액 · bq/sq 공식 매수·매도 수량
    H 실제 보유 물량(없는 날 nan → 크기 맞춤 건너뜀). 시작 = H 가 처음 있는 날, 그날 보유 물량을 그날 평균 단가로 둔다(가정 — 처음 물량 비중을 함께 돌려줌).
    → res(n×5: 평단·25%·75%·이익 비율·물량), info"""
    px = np.asarray(px, float); n = len(px); res = np.full((n, 5), np.nan); bk = Book(lo, hi); bk.side = 1
    iq = iv = 0.0; t0 = None; gl = []
    for t in range(n):
        if t0 is None:
            if np.isfinite(H[t]) and H[t] > 0 and np.isfinite(px[t]):
                p0 = vwap[t] if (np.isfinite(vwap[t]) and vwap[t] > 0) else px[t]
                bk.add(H[t], H[t] * p0, p0); iq, iv, t0 = H[t], H[t] * p0, t
                res[t] = bk.stats(px[t])
            continue
        Q = bk.Q()
        s = sq[t] if np.isfinite(sq[t]) else (sa[t] / vwap[t] if (np.isfinite(sa[t]) and np.isfinite(vwap[t]) and vwap[t] > 0) else 0.0)
        if s > 0 and Q > 0:
            f = max(0.0, 1.0 - s / Q); bk.scale(f); iq *= f; iv *= f
        b = bq[t] if np.isfinite(bq[t]) else (ba[t] / vwap[t] if (np.isfinite(ba[t]) and np.isfinite(vwap[t]) and vwap[t] > 0) else 0.0)
        if b > 0:
            val = ba[t] if np.isfinite(ba[t]) else b * vwap[t]
            bk.add(b, val, val / b)
        if np.isfinite(H[t]) and H[t] > 0:
            Q2 = bk.Q()
            if Q2 > 0:
                g = H[t] / Q2; bk.scale(g); iq *= g; iv *= g; gl.append(g)
        res[t] = bk.stats(px[t])
    V = float(bk.v.sum()); Q = bk.Q()
    info = {'start': t0, 'init_q_share': (iq / Q) if Q > 0 else None, 'init_v_share': (iv / V) if V > 0 else None,
            'rescale_med_pct': float(np.median(np.abs(np.array(gl) - 1)) * 100) if gl else None}
    return res, info


def holdings_scalar(px, vwap, ba, sa, bq, sq, H):
    """독립 재계산(칸 없이 수량·금액 두 숫자만) — 같은 정의를 따로 짠 것. 장부 평단과 0.2% 안이어야 '정확'"""
    n = len(px); out = np.full(n, np.nan); Q = V = 0.0; on = False
    for t in range(n):
        if not on:
            if np.isfinite(H[t]) and H[t] > 0 and np.isfinite(px[t]):
                p0 = vwap[t] if (np.isfinite(vwap[t]) and vwap[t] > 0) else px[t]; Q, V, on = H[t], H[t] * p0, True; out[t] = V / Q
            continue
        s = sq[t] if np.isfinite(sq[t]) else (sa[t] / vwap[t] if (np.isfinite(sa[t]) and np.isfinite(vwap[t]) and vwap[t] > 0) else 0.0)
        if s > 0 and Q > 0: c = V / Q; Q = max(0.0, Q - s); V = c * Q
        b = bq[t] if np.isfinite(bq[t]) else (ba[t] / vwap[t] if (np.isfinite(ba[t]) and np.isfinite(vwap[t]) and vwap[t] > 0) else 0.0)
        if b > 0: Q += b; V += ba[t] if np.isfinite(ba[t]) else b * vwap[t]
        if np.isfinite(H[t]) and H[t] > 0 and Q > 0: V *= H[t] / Q; Q = H[t]
        out[t] = V / Q if Q > 0 else np.nan
    return out


# ═════════════════════════ 최근 순매수 평단(기관·개인) · 포지션 평단(선물 외국인)
def flow_path(px, nq, nv, pq, lo, hi, halflife, signed=False):
    """nq 순매수 수량(부호) · nv 순매수 금액(부호, 수량과 같은 단위 — 평단 = 금액 ÷ 수량) · pq 칸 자리용 단가(nan 이면 금액 ÷ 수량)
    signed=False: 매수 물량만(순매도는 평단 그대로 비율로 덜어 냄) · signed=True: 매수·매도 포지션 모두(반대로 넘치면 뒤집힘)"""
    px = np.asarray(px, float); n = len(px); res = np.full((n, 5), np.nan); bk = Book(lo, hi); dec = 0.5 ** (1.0 / max(1.0, halflife))
    if not signed: bk.side = 1
    for t in range(n):
        bk.scale(dec)
        q = nq[t]
        if np.isfinite(q) and q != 0:
            v = abs(nv[t]) if np.isfinite(nv[t]) else np.nan
            p = pq[t] if (np.isfinite(pq[t]) and pq[t] > 0) else (v / abs(q) if np.isfinite(v) else np.nan)
            if not np.isfinite(v): v = abs(q) * p
            sg = 1 if q > 0 else -1
            if not signed:
                if q > 0: bk.add(q, v, p)
                else:
                    Q = bk.Q()
                    if Q > 0: bk.scale(max(0.0, 1.0 + q / Q))
            else:
                if bk.side == 0 or bk.side == sg:
                    bk.add(abs(q), v, p); bk.side = sg
                else:
                    Q = bk.Q()
                    if abs(q) < Q: bk.scale(1.0 - abs(q) / Q)
                    else:
                        rem = abs(q) - Q; bk.reset()
                        if rem > 0: bk.add(rem, v * rem / abs(q), p); bk.side = sg
        if bk.Q() > 0: res[t] = bk.stats(px[t])
    return res


def flow_scalar(nq, nv, pq, halflife, signed=False):
    """독립 재계산(칸 없이) — flow_path 와 같은 정의"""
    n = len(nq); out = np.full(n, np.nan); Q = V = 0.0; side = 1 if not signed else 0; dec = 0.5 ** (1.0 / max(1.0, halflife))
    for t in range(n):
        Q *= dec; V *= dec
        q = nq[t]
        if np.isfinite(q) and q != 0:
            v = abs(nv[t]) if np.isfinite(nv[t]) else abs(q) * pq[t]
            sg = 1 if q > 0 else -1
            if not signed:
                if q > 0: Q += q; V += v
                elif Q > 0: c = V / Q; Q = max(0.0, Q + q); V = c * Q
            elif side == 0 or side == sg: Q += abs(q); V += v; side = sg
            elif abs(q) < Q: c = V / Q; Q -= abs(q); V = c * Q
            else: rem = abs(q) - Q; Q, V = rem, v * rem / abs(q); side = sg if rem > 0 else 0
        out[t] = V / Q if Q > 0 else np.nan
    return out


def period_avg(nq, nv, N):
    """증권사식 기간 평단: 최근 N일 순매수 금액 합 ÷ 순매수 수량 합(수량 합이 + 면 순매수 평단, − 면 순매도 평단)"""
    q = pd.Series(nq, dtype=float).rolling(N, min_periods=max(5, N // 2)).sum().to_numpy()
    v = pd.Series(nv, dtype=float).rolling(N, min_periods=max(5, N // 2)).sum().to_numpy()
    with np.errstate(divide='ignore', invalid='ignore'): p = np.where(np.abs(q) > 0, v / q, np.nan)
    return p, q


# ═════════════════════════ 공식 자료 → 날짜별 입력
def stock_frame(vd, code, d):
    """d: 일봉(date,h,l,c — 수정주가). → 날짜별 외국인·기관·개인 공식 입력과 실제 보유 주수(모두 수정 주수)
    한국투자 투자자 일별: 외국인 합계(등록+비등록) 매수·매도·순매수 수량과 금액(백만원) · 기관·개인 순매수 수량·금액.
    한국투자 시세·거래량은 수정 주가지만 투자자 수량은 원래 주수(삼성전자 2018-05-04 50:1 분할 앞) → 외국인 매수 단가 ÷ 그날 평균 단가로 배수를 찾아 맞춘다."""
    x = d[['date', 'h', 'l', 'c']].copy(); x['typ'] = (x['h'] + x['l'] + x['c']) / 3
    M = 1e6                                                                           # 투자자 금액 단위 백만원
    k = rd(os.path.join(vd, 'daily', f'kinv_{code}.csv'), dtype={'date': str})
    if k is not None and len(k):
        k['date'] = k['date'].astype(str)
        cols = {'date': k['date'], 'k_c': pick(k, 'stck_clpr'), 'k_vol': pick(k, 'acml_vol'), 'k_val': pick(k, 'acml_tr_pbmn'),
                'f_nq': pick(k, 'frgn_ntby_qty'), 'f_bq': pick(k, 'frgn_shnu_vol'), 'f_sq': pick(k, 'frgn_seln_vol'),
                'f_nv': pick(k, 'frgn_ntby_tr_pbmn'), 'f_bv': pick(k, 'frgn_shnu_tr_pbmn'), 'f_sv': pick(k, 'frgn_seln_tr_pbmn'),
                'i_nq': pick(k, 'orgn_ntby_qty'), 'i_nv': pick(k, 'orgn_ntby_tr_pbmn'), 'p_nq': pick(k, 'prsn_ntby_qty'), 'p_nv': pick(k, 'prsn_ntby_tr_pbmn')}
        g = pd.DataFrame({kk: (vv if vv is not None else np.nan) for kk, vv in cols.items()})
        for c in ('f_nv', 'f_bv', 'f_sv', 'i_nv', 'p_nv'): g[c] = g[c] * M
        x = x.merge(g, on='date', how='left')
    for c in ('k_c', 'k_vol', 'k_val', 'f_nv', 'f_bv', 'f_sv', 'f_nq', 'f_bq', 'f_sq', 'i_nq', 'i_nv', 'p_nq', 'p_nv'):
        if c not in x: x[c] = np.nan
    o = rd(os.path.join(vd, 'daily', f'inv_{code}.csv'), dtype={'date': str})          # 네이버 순매수 수량(고치기 전 판이 쓰던 출처)
    if o is not None and len(o): x = x.merge(o[['date', 'frg', 'ins', 'ind']].astype({'date': str}), on='date', how='left')
    h = rd(os.path.join(vd, 'daily', f'fhold_{code}.csv'), dtype={'date': str})
    if h is not None and len(h): x = x.merge(h[['date', 'hold_rate']].astype({'date': str}), on='date', how='left')
    s = rd(os.path.join(vd, 'daily', f'shares_{code}.csv'), dtype={'date': str})
    if s is not None and len(s): x = x.merge(s[['date', 'list_shrs', 'mktcap']].astype({'date': str}), on='date', how='left')
    for c in ('frg', 'ins', 'ind', 'hold_rate', 'list_shrs', 'mktcap'):
        if c not in x: x[c] = np.nan
    # 그날 평균 체결가(수정 주가) = 거래대금 ÷ 수정 거래량
    x['vwap'] = (x['k_val'] / x['k_vol']).where((x['k_vol'] > 0) & (x['k_val'] > 0))
    # 수정 주가 배수(원래 주수 → 수정 주수): 한국투자 시세·거래량은 수정 주가지만 투자자 수량은 원래 주수다
    #   (삼성전자 2018-05-04 앞 50 · 삼성바이오로직스 2025-11 분할 앞 0.68~0.69 · 셀트리온 무상증자·합병 1.40 → 1.00).
    #   ① 외국인 매수 금액 ÷ 원래 주수 ÷ 그날 수정 평균 체결가의 11일 가운데 값(그날 단가 차이 ±0.6% 는 1로) ② KRX 실제 종가(시가총액 ÷ 상장주식수) ÷ 수정 종가와
    #   1% 안이면 KRX 값(정확한 배수)으로. 같은 배수로 보유 주수(보유율 × 상장주식수)도 수정 주수로 맞춘다.
    raw = x['mktcap'] / x['list_shrs']
    krx = (raw / x['c']).where(np.isfinite(raw) & (x['c'] > 0))
    rr = ((x['f_bv'] / x['f_bq']) / x['vwap']).where((x['f_bq'] > 0) & (x['f_bv'] > 0))
    fac = rr.rolling(11, center=True, min_periods=3).median()
    fac = fac.where(~((fac - 1).abs() < 0.006), 1.0)
    near = np.isfinite(krx) & np.isfinite(fac) & (fac != 1.0) & ((fac / krx - 1).abs() < 0.01)
    fac = fac.where(~near, krx)
    x['fac'] = fac.ffill().bfill().fillna(1.0)
    x['f_nq_raw'] = x['f_nq']                                                          # 네이버(원래 주수)와 견줄 때 쓰는 값
    for c in ('f_nq', 'f_bq', 'f_sq', 'i_nq', 'p_nq'): x[c] = x[c] * x['fac']
    # 확인용: 외국인 매수 단가 ÷ 그날 평균 체결가(1 근처여야 함)
    x['chk_r'] = ((x['f_bv'] / x['f_bq']) / x['vwap']).where((x['f_bq'] > 0) & (x['f_bv'] > 0))
    L = x['list_shrs'].ffill()                                                         # 상장주식수는 바뀌는 날에만 바뀜 → 마지막 확인 값(잔고 파일이 하루 늦게 옴)
    x['H'] = x['hold_rate'] / 100.0 * L * x['fac']
    return x


def kospi_frame(vd, d):
    """코스피: 날짜별 지수·외국인 보유 시총(억원)·투자자 순매수(억원) — 물량 단위는 '지수 1pt' (억원 ÷ pt)"""
    x = d[['date', 'h', 'l', 'c']].copy(); x['typ'] = (x['h'] + x['l'] + x['c']) / 3
    h = rd(os.path.join(vd, 'daily', 'kospi_fhold.csv'), dtype={'date': str})
    if h is not None and len(h): x = x.merge(h[['date', 'ratio', 'cap_eok', 'mcap_eok']].astype({'date': str}), on='date', how='left')
    for c in ('ratio', 'cap_eok', 'mcap_eok'):
        if c not in x: x[c] = np.nan
    x['H'] = x['cap_eok'] / x['c']
    i = rd(os.path.join(vd, 'daily', 'inv_kospi.csv'), dtype={'date': str})
    if i is not None and len(i): x = x.merge(i[['date', 'frg', 'ins', 'ind']].astype({'date': str}), on='date', how='left')
    for c in ('frg', 'ins', 'ind'):
        if c not in x: x[c] = np.nan
    k = rd(os.path.join(vd, 'daily', 'kinv_kospi.csv'), dtype={'date': str})          # 한국투자 시장별 투자자 일별(순매수 금액만) — 두 출처 대조용
    x['k_frg'] = np.nan
    if k is not None and len(k):
        k['date'] = k['date'].astype(str); nv = pick(k, 'frgn_ntby_tr_pbmn')
        if nv is not None: x = x.drop(columns=['k_frg']).merge(pd.DataFrame({'date': k['date'], 'k_frg': nv / 100.0}), on='date', how='left')   # 백만원 → 억원
    return x


def fut_frame(vd, d_raw, src_fo):
    """선물: 날짜별 공식 순매수 계약(docs/fo/data/kr_fut.csv — KRX 공개 수집 2024-10~)과 단가(이어 붙인 가격 pt).
    단가 = 돈의 흐름이 받는 코스피200 선물 외국인 매수·매도 계약·금액(money/data/fut_inv_daily.csv, 2026-12-16~)이 있으면 그날 외국인 평균 체결가,
    없으면 그날 (고가+저가+종가)÷3. kr_fut 의 투자자 '금액'은 계약 수와 범위가 달라(나누면 하루 단가 -54~3,623pt) 쓰지 않음."""
    x = d_raw[['date', 'h', 'l', 'c', 'adj']].copy()
    x['typ'] = (x['h'] + x['l'] + x['c']) / 3 + x['adj'].fillna(0)                     # 이어 붙인 가격
    x['c_adj'] = x['c'] + x['adj'].fillna(0)
    f = rd(src_fo, dtype={'date': str})
    if f is not None and len(f):
        f = f[['date', 'foreign_ct', 'inst_ct', 'indiv_ct']].astype({'date': str})
        x = x.merge(f, on='date', how='left')
    for c in ('foreign_ct', 'inst_ct', 'indiv_ct'):
        if c not in x: x[c] = np.nan
    x['px_src'] = 'typ'; x['ptrade'] = x['typ']
    m = rd(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'money', 'data', 'fut_inv_daily.csv'), dtype={'date': str})
    if m is not None and len(m):
        m = m[m['group'].astype(str).str.contains('외국인')].drop_duplicates('date', keep='last')
        m = m.assign(fvw=(m['ba'] + m['sa']) * 1e8 / 250000.0 / (m['bq'] + m['sq']))[['date', 'fvw']]
        x = x.merge(m, on='date', how='left')
        ok = np.isfinite(x['fvw']) & (x['fvw'] > 0)
        x.loc[ok, 'ptrade'] = x.loc[ok, 'fvw'] + x.loc[ok, 'adj'].fillna(0); x.loc[ok, 'px_src'] = 'kis'
    for who, ct in (('f', 'foreign_ct'), ('i', 'inst_ct'), ('p', 'indiv_ct')):
        x[f'{who}_nq'] = x[ct].astype(float)
    return x


# ═════════════════════════ 검증 묶음
def pct(a, b):
    return float((a / b - 1) * 100) if (a is not None and b is not None and np.isfinite(a) and np.isfinite(b) and b != 0) else None


def last_ok(arr):
    a = np.asarray(arr, float); i = np.where(np.isfinite(a))[0]
    return (int(i[-1]), float(a[i[-1]])) if len(i) else (None, None)


# ═════════════════════════ 판 전체(study.py 의 INV 와 같은 꼴) + 검증 묶음
def _fill(primary, fallback):
    p = np.asarray(primary, float).copy(); f = np.asarray(fallback, float)
    m = ~np.isfinite(p) & np.isfinite(f); p[m] = f[m]
    return p


def _clip(p, lo_a, hi_a):
    p = np.asarray(p, float); return np.where(np.isfinite(p), np.minimum(np.maximum(p, lo_a), hi_a), np.nan)


def _match(a, b, tol=0.5, n=20):
    """두 출처 순매수 수량이 같은 날 비율(최근 n일, 둘 다 있는 날)"""
    a = np.asarray(a, float); b = np.asarray(b, float); m = np.isfinite(a) & np.isfinite(b)
    idx = np.where(m)[0][-n:]
    if not len(idx): return None, 0
    return float(np.mean(np.abs(a[idx] - b[idx]) <= tol)), int(len(idx))


def _periods(nq, nv, lo_a=None, hi_a=None):
    """증권사식 기간 평단(20·60·120일) — side +1 순매수 평단 · -1 순매도 평단 · out = 그 기간 가격 범위 밖(사고판 단가가 달라 나눗셈이 범위를 벗어남 — 참고만)"""
    out = {}
    for N in (20, 60, 120):
        p, q = period_avg(nq, nv, N); i, v = last_ok(p)
        o = None
        if i is not None and lo_a is not None and hi_a is not None:
            lo_ = np.nanmin(np.asarray(lo_a, float)[max(0, i - N + 1):i + 1]); hi_ = np.nanmax(np.asarray(hi_a, float)[max(0, i - N + 1):i + 1])
            o = bool(v < lo_ or v > hi_)
        out[str(N)] = {'p': v, 'q': float(q[i]) if i is not None else None, 'side': (1 if (i is not None and q[i] > 0) else -1 if i is not None else 0), 'out': o}
    return out


def build_all(vd, U, D, fo_path, hl):
    """→ INV(대상 → {'dates', (tf, who): n×5 배열, 'frg5'}), CHK(검증 칸), KIND(누구 평단이 무슨 뜻인지)"""
    INV, CHK = {}, {}
    KIND = {'frg': '보유 물량 평단', 'ins': '최근 순매수 평단', 'ind': '최근 순매수 평단'}
    names = {x['id']: x['name'] for x in U['index']}; names.update({s['id']: s['name'] for s in U['stocks']})
    tfs = list(hl.items())

    # ── 코스피: 외국인 = 매수·매도 포지션 평단(공식 순매수 금액 ÷ 그날 지수 = 물량, 반감기)
    #   보유 물량 평단은 확인 불가 — KRX 외국인 보유 시총이 2024-10-02 부터라 그 앞 보유분의 단가를 모르고, 시장 전체 매수·매도 금액이 따로 없어(순매수만)
    #   처음 물량이 평단을 거의 정함(검증 칸에 처음 물량 비중·민감도를 그대로 보임)
    if 'kospi' in D:
        x = kospi_frame(vd, D['kospi']); px = x['c'].to_numpy(float); typ = x['typ'].to_numpy(float)
        lo, hi = _rng(x['l'], x['h']); frg = x['frg'].to_numpy(float)
        INV['kospi'] = {'dates': x['date'].values}
        for tf, H_ in tfs:
            if np.isfinite(frg).sum() >= 60: INV['kospi'][(tf, 'frg')] = flow_path(px, frg / typ, frg, typ, lo, hi, H_, signed=True)
            for who in ('ins', 'ind'):
                nv = x[who].to_numpy(float)
                if np.isfinite(nv).sum() < 60: continue
                INV['kospi'][(tf, who)] = flow_path(px, nv / typ, nv, typ, lo, hi, H_)
        INV['kospi']['frg5'] = pd.Series(frg).rolling(5, min_periods=3).sum().to_numpy()
        rf = INV['kospi'].get(('d1', 'frg'))
        if rf is not None:
            sc = flow_scalar(frg / typ, frg, typ, hl['d1'], signed=True)
            i, c = last_ok(rf[:, 0]); j, cs = last_ok(sc)
            H = x['H'].to_numpy(float); nanv = np.full(len(x), np.nan)
            _, hinfo = holdings_path(px, typ, np.where(np.isfinite(frg), np.maximum(frg, 0), np.nan), np.where(np.isfinite(frg), np.maximum(-frg, 0), np.nan), nanv, nanv, H, lo, hi)
            hi_ = np.where(np.isfinite(H))[0]
            CHK['kospi'] = {'name': names.get('kospi', '코스피'), 'kind': '포지션 평단(반감기 120일)', 'unit': 'pt', 'asof': str(x['date'].iloc[i]) if i is not None else None,
                            'cost': c, 'q25': float(rf[i, 1]) if i is not None else None, 'q75': float(rf[i, 2]) if i is not None else None,
                            'profit': float(rf[i, 3]) if i is not None else None, 'pos': float(rf[i, 4]) if i is not None else None, 'px': float(px[i]) if i is not None else None,
                            'indep': {'cost': cs, 'diff_pct': pct(c, cs) if (c and cs) else None},
                            'hold': {'ratio': float(x['ratio'].iloc[hi_[-1]]) if len(hi_) else None, 'cap_jo': float(x['cap_eok'].iloc[hi_[-1]] / 1e4) if len(hi_) else None,
                                     'date': str(x['date'].iloc[hi_[-1]]) if len(hi_) else None, 'start': str(x['date'].iloc[hinfo['start']]) if hinfo['start'] is not None else None,
                                     'hold_cost': '확인 불가', 'init_q_share': hinfo['init_q_share'], 'init_v_share': hinfo['init_v_share'],
                                     'why': 'KRX 외국인 보유 시총이 2024-10-02 부터라 그 앞 보유분 단가를 모름 · 시장 전체 외국인 매수·매도 금액이 따로 없음(순매수만)'},
                            'flows': '공식 순매수 금액(KRX — 돈의 흐름 수집, 외국인+기타외국인) ÷ 그날 지수(고가+저가+종가)÷3 = 지수 1pt 물량',
                            'src': dict(zip(('match20', 'n'), _match(frg, x['k_frg'].to_numpy(float), tol=0.6))),
                            'period': _periods(frg / typ, frg, x['l'].to_numpy(float), x['h'].to_numpy(float))}

    # ── 선물(주간, 이어 붙인 가격): 외국인 = 매수·매도 포지션 평단(공식 순매수 계약, 반감기) — 투자자별 보유(미결제)·금액은 공개되지 않음
    #   단가 = 그날 (고가+저가+종가)÷3(이어 붙인 가격). docs/fo kr_fut 의 투자자 금액은 계약 수와 범위가 달라(나누면 하루 단가가 -54~3,623pt) 쓰지 않음.
    #   돈의 흐름이 2026-12-16 부터 받는 코스피200 선물 투자자별 매수·매도 계약·금액(money/data/fut_inv_daily.csv)으로 그 단가 오차를 검증 칸에 보임.
    fr = rd(os.path.join(vd, 'daily', 'fut.csv'), dtype={'cm': str, 'date': str})
    if fr is not None and len(fr) and 'fut' in D:
        fr = fr.drop_duplicates('date', keep='last').sort_values('date').reset_index(drop=True)
        x = fut_frame(vd, fr, fo_path); px = x['c_adj'].to_numpy(float); ty = x['ptrade'].to_numpy(float)
        la = (x['l'] + x['adj'].fillna(0)).to_numpy(float); ha = (x['h'] + x['adj'].fillna(0)).to_numpy(float)
        lo, hi = _rng(la, ha); out = {'dates': x['date'].values}
        for who in ('f', 'i', 'p'):
            nq = x[f'{who}_nq'].to_numpy(float)
            if np.isfinite(nq).sum() < 60: continue
            for tf, H_ in tfs:
                out[(tf, {'f': 'frg', 'i': 'ins', 'p': 'ind'}[who])] = flow_path(px, nq, np.abs(nq) * ty, ty, lo, hi, H_, signed=True)
        out['frg5'] = pd.Series(x['f_nq'].to_numpy(float)).rolling(5, min_periods=3).sum().to_numpy()
        for k in ('fut', 'futn'):
            if k not in D: continue
            pos = pd.Index(out['dates']).get_indexer(D[k]['date'].values)
            m = {'dates': D[k]['date'].values}
            for kk, v in out.items():
                if kk == 'dates': continue
                arr = np.asarray(v, float)
                m[kk] = np.where((pos >= 0)[:, None] if arr.ndim == 2 else (pos >= 0), arr[np.clip(pos, 0, len(arr) - 1)], np.nan)
            INV[k] = m
        rf = out.get(('d1', 'frg'))
        if rf is not None:
            nq = x['f_nq'].to_numpy(float)
            sc = flow_scalar(nq, np.abs(nq) * ty, ty, hl['d1'], signed=True)
            i, c = last_ok(rf[:, 0]); j, cs = last_ok(sc)
            chk_px = fut_price_check(x)
            CHK['fut'] = {'name': names.get('fut', '코스피200 선물'), 'kind': '포지션 평단(반감기 120일)', 'unit': 'pt', 'asof': str(x['date'].iloc[i]) if i is not None else None,
                          'cost': c, 'q25': float(rf[i, 1]) if i is not None else None, 'q75': float(rf[i, 2]) if i is not None else None,
                          'profit': float(rf[i, 3]) if i is not None else None, 'pos': float(rf[i, 4]) if i is not None else None, 'px': float(px[i]) if i is not None else None,
                          'indep': {'cost': cs, 'diff_pct': pct(c, cs) if (c and cs) else None},
                          'hold': {'hold_cost': '확인 불가', 'why': '투자자별 보유(미결제) 계약이 공개되지 않음'},
                          'flows': '공식 순매수 계약(KRX 공개 수집, 2024-10~) × 단가(2026-12-16 부터 외국인 실제 평균 체결가, 그 앞은 그날 (고가+저가+종가)÷3)',
                          'exact_days': int((x['px_src'] == 'kis').sum()),
                          'price_check': chk_px, 'start': _firstdate(x, 'f_nq'),
                          'period': _periods(nq, np.where(np.isfinite(nq), nq * ty, np.nan), la, ha)}

    # ── 종목
    for s in U['stocks']:
        k = s['id']
        if k not in D: continue
        x = stock_frame(vd, k, D[k]); px = x['c'].to_numpy(float); vw = _fill(x['vwap'], x['typ'])
        lo, hi = _rng(x['l'], x['h']); la, ha = x['l'].to_numpy(float), x['h'].to_numpy(float)
        H = x['H'].to_numpy(float); out = {'dates': x['date'].values}
        bq = x['f_bq'].to_numpy(float); sq = x['f_sq'].to_numpy(float)
        ba = x['f_bv'].to_numpy(float); sa = x['f_sv'].to_numpy(float)
        has_off = np.isfinite(ba).sum() > 60 and np.isfinite(H).sum() > 60
        if has_off:
            rf, info = holdings_path(px, vw, ba, sa, bq, sq, H, lo, hi)
            for tf, _ in tfs: out[(tf, 'frg')] = rf
        for who, kq, kv, nav in (('ins', 'i_nq', 'i_nv', 'ins'), ('ind', 'p_nq', 'p_nv', 'ind')):
            nq = _fill(x[kq], x[nav]); nv = _fill(x[kv], nq * x['typ'].to_numpy(float))
            if np.isfinite(nq).sum() < 60: continue
            pq = _clip(nv / np.where(nq != 0, nq, np.nan), la, ha)
            for tf, H_ in tfs: out[(tf, who)] = flow_path(px, nq, nv, pq, lo, hi, H_)
        fn = _fill(x['f_nq'], x['frg'])
        out['frg5'] = pd.Series(fn).rolling(5, min_periods=3).sum().to_numpy()
        INV[k] = out
        if not has_off:
            CHK[k] = {'name': names.get(k, k), 'kind': '보유 물량 평단', 'unit': '원', 'cost': None, 'note': '공식 자료(한국투자 투자자 일별·보유 주수)가 아직 없음 — 확인 불가'}
            continue
        sc = holdings_scalar(px, vw, ba, sa, bq, sq, H)
        i, c = last_ok(rf[:, 0]); j, cs = last_ok(sc)
        hi_ = np.where(np.isfinite(H))[0]
        mt, mn = _match(x['frg'].to_numpy(float), x['f_nq_raw'].to_numpy(float))
        # 보유 주수 변화 ↔ 공식 순매수 수량(최근 20일 합)
        dh = np.nan; sn = np.nan
        if len(hi_) > 21:
            a_, b_ = hi_[-21], hi_[-1]; dh = float(H[b_] - H[a_]); sn = float(np.nansum(x['f_nq'].to_numpy(float)[a_ + 1:b_ + 1]))
        CHK[k] = {'name': names.get(k, k), 'kind': '보유 물량 평단', 'unit': '원', 'asof': str(x['date'].iloc[i]) if i is not None else None,
                  'cost': c, 'q25': float(rf[i, 1]) if i is not None else None, 'q75': float(rf[i, 2]) if i is not None else None,
                  'profit': float(rf[i, 3]) if i is not None else None, 'px': float(px[i]) if i is not None else None,
                  'indep': {'cost': cs, 'diff_pct': pct(c, cs) if (c and cs) else None},
                  'hold': {'shares': float(H[hi_[-1]]) if len(hi_) else None, 'rate': float(x['hold_rate'].iloc[hi_[-1]]) if len(hi_) else None,
                           'date': str(x['date'].iloc[hi_[-1]]) if len(hi_) else None, 'start': str(x['date'].iloc[info['start']]) if info['start'] is not None else None,
                           'dh20': dh, 'net20': sn},
                  'src': {'match20': mt, 'n': mn, 'kis_last': _lastdate(x, 'f_nv'), 'naver_last': _lastdate(x, 'frg'), 'hold_last': _lastdate(x, 'hold_rate'),
                          'shares_last': _lastdate(x, 'list_shrs')},
                  'flows': '공식 외국인(등록+비등록) 매수·매도 수량·금액(한국투자 종목별 투자자 일별)',
                  'period': _periods(x['f_nq'].to_numpy(float), x['f_nv'].to_numpy(float), la, ha),
                  'init': {'q_share': info['init_q_share'], 'v_share': info['init_v_share'],
                           'sens_pct': (0.2 * info['init_v_share'] * 100) if info['init_v_share'] is not None else None},
                  'rescale_med_pct': info['rescale_med_pct']}
    for k, v in CHK.items(): verdict(k, v)
    return INV, CHK, KIND


def verdict(k, v):
    """판정(허용 오차 0.2%): 정확 = 독립 재계산 0.2% 안 · 처음 가정 영향 0.2% 안 · 공식 자료가 그날까지 있음 / 근사 = 정의상 공식 자료로 끝까지 맞출 수 없는 부분이 있음 / 확인 불가"""
    why = []
    if not v.get('cost'):
        v['verdict'] = '확인 불가'; v['why'] = [v.get('note') or '평단을 낼 공식 자료가 없음']; return
    d = (v.get('indep') or {}).get('diff_pct')
    ok_i = d is not None and abs(d) <= TOL
    if not ok_i: why.append(f'독립 재계산과 {d:+.3f}% 차이' if d is not None else '독립 재계산 값 없음')
    if k == 'kospi':
        why.append('보유 물량 평단은 확인 불가 — 외국인 보유 시총이 2024-10-02 부터라 그 앞 보유분 단가를 모르고, 시장 전체 매수·매도 금액이 따로 없음')
        why.append('그래서 공식 순매수 금액으로 쌓은 매수·매도 포지션 평단을 씀(금액 ÷ 그날 (고가+저가+종가)÷3 지수 = 물량)')
        v['verdict'] = '근사' if ok_i else '확인 필요'; v['why'] = why; return
    if k == 'fut':
        pc = v.get('price_check') or {}
        why.append('투자자별 보유(미결제)가 공개되지 않아 공식 순매수 계약으로 쌓은 매수·매도 포지션 평단')
        why.append(f"단가: 외국인 실제 평균 체결가 {v.get('exact_days', 0)}일(2026-12-16~), 그 앞은 그날 평균값" + (f" — 실제와 하루 중앙 {pc['med_abs_pct']:.2f}% 차이(최대 {pc['max_abs_pct']:.2f}%)" if pc.get('med_abs_pct') is not None else ''))
        v['verdict'] = '근사' if ok_i else '확인 필요'; v['why'] = why; return
    sens = (v.get('init') or {}).get('sens_pct')
    if sens is None or sens > TOL: why.append(f'처음 물량 단가 가정이 ±20% 틀리면 평단이 {sens:.3f}% 움직임(허용 0.2%)' if sens is not None else '처음 물량 비중 모름')
    src = v.get('src') or {}; asof = v.get('asof')
    for nm, key in (('한국투자 투자자 일별', 'kis_last'), ('외국인 보유율', 'hold_last')):
        if not src.get(key) or (asof and src[key] < asof): why.append(f'{nm} 자료가 {src.get(key) or "없음"} 까지(평단 날짜 {asof})')
    v['verdict'] = '정확' if not why else '확인 필요'; v['why'] = why or ['독립 재계산 일치 · 처음 가정 영향 0.2% 안 · 공식 자료가 평단 날짜까지 있음']


def _firstdate(x, col):
    m = np.isfinite(pd.to_numeric(x[col], errors='coerce').to_numpy(float)); i = np.where(m)[0]
    return str(x['date'].iloc[i[0]]) if len(i) else None


def fut_price_check(x):
    """돈의 흐름 money/data/fut_inv_daily.csv(코스피200 선물 투자자별 매수·매도 계약·금액, 2026-12-16~)로 외국인 실제 매수·매도 단가 ↔ 그날 (고가+저가+종가)÷3"""
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'money', 'data', 'fut_inv_daily.csv')
    f = rd(p, dtype={'date': str})
    if f is None or not len(f): return None
    f = f[f['group'].astype(str).str.contains('외국인')].drop_duplicates('date', keep='last')
    if not len(f): return None
    m = x[['date', 'h', 'l', 'c']].merge(f, on='date', how='inner')
    if not len(m): return None
    ty = (m['h'] + m['l'] + m['c']) / 3                                                  # 실제 월물 가격(이어 붙이기 전)
    vb = m['ba'] * 1e8 / 250000.0 / m['bq']; vs = m['sa'] * 1e8 / 250000.0 / m['sq']; va = (m['ba'] + m['sa']) * 1e8 / 250000.0 / (m['bq'] + m['sq'])
    dev = (va / ty - 1) * 100
    return {'days': int(len(m)), 'first': str(m['date'].iloc[0]), 'last': str(m['date'].iloc[-1]), 'med_abs_pct': float(np.median(np.abs(dev))),
            'max_abs_pct': float(np.max(np.abs(dev))), 'rows': [{'date': str(d), 'buy': float(b), 'sell': float(s_), 'typ': float(t)} for d, b, s_, t in zip(m['date'], vb, vs, ty)][-7:]}


def _lastdate(x, col):
    m = np.isfinite(pd.to_numeric(x[col], errors='coerce').to_numpy(float))
    i = np.where(m)[0]
    return str(x['date'].iloc[i[-1]]) if len(i) else None

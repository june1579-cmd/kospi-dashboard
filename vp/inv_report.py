#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""매물대 — '외국인 평단이 정확한지' 한 번 검증한 보고(2026-12-26). 고치기 전 판 자료(--old vp.json)와 같은 입력으로 네 가지를 대조한다.
  ① 계산 재현: 고치기 전 정의(최근 순매수 물량·반감기 120/500/750·가격 240칸 가운데 값)를 따로 다시 짜서 판 값과 맞는지 + 칸 가운데 값 대신 정확한 단가면 얼마나 다른지
  ② 공식 순매수 금액: 같은 정의를 한국투자 공식 순매수 수량·금액으로 다시 셈(허용 오차 0.2%)
  ③ 실제 보유 주식 수: 고치기 전 모형이 쌓은 물량 ÷ 실제 외국인 보유 주수
  ④ 증권사식 기간 평단: 최근 20·60·120일 공식 순매수 금액 ÷ 수량
그리고 새 '보유 물량 평단'(vp/invcost.py)과 비교. 결과 JSON 을 --out 에 쓴다.
  python vp/inv_report.py --vd _vd --old vp_old.json --out report.json
"""
import argparse, json, os, sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import invcost as IC  # noqa: E402
import study as S  # noqa: E402  (일봉 읽기 그대로)

HL = {'d1': 120, 'mo': 500, 'qt': 750}


def old_reimpl(px, net, halflife, nb=240, exact=False):
    """고치기 전 정의를 따로 다시 짠 것(engine.inventory_path 를 쓰지 않음).
    exact=False: 칸 가운데 값으로 평단(판과 같은 정의) · exact=True: 칸마다 산 금액을 함께 쌓아 정확한 단가로"""
    px = np.asarray(px, float); net = np.asarray(net, float); n = len(px); out = np.full((n, 5), np.nan)
    ok = np.isfinite(px) & (px > 0)
    if ok.sum() < 10: return out
    lg = np.log(np.where(ok, px, np.nan)); a = np.nanmin(lg) - 1e-3; b = np.nanmax(lg) + 1e-3; w = (b - a) / nb
    ctr = np.exp(a + (np.arange(nb) + 0.5) * w); q = np.zeros(nb); v = np.zeros(nb); dec = 0.5 ** (1.0 / max(1.0, halflife))
    for t in range(n):
        q *= dec; v *= dec
        if ok[t] and np.isfinite(net[t]) and net[t] != 0:
            k = int(min(nb - 1, max(0, (lg[t] - a) // w)))
            if net[t] > 0: q[k] += net[t]; v[k] += net[t] * px[t]
            else:
                T = q.sum()
                if T > 0: f = max(0.0, 1.0 + net[t] / T); q *= f; v *= f
        T = q.sum()
        if T <= 0 or not ok[t]: continue
        cost = (v.sum() / T) if exact else float((q * ctr).sum() / T)
        cdf = np.cumsum(q) / T
        out[t] = (cost, ctr[min(nb - 1, int(np.searchsorted(cdf, 0.25)))], ctr[min(nb - 1, int(np.searchsorted(cdf, 0.75)))], q[ctr < px[t]].sum() / T, T)
    return out


def at(arr, dates, d):
    i = np.where(np.asarray(dates).astype(str) == d)[0]
    if not len(i): return None
    v = np.asarray(arr, float)[i[0]]
    return float(v) if np.isfinite(v) else None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--vd', required=True); ap.add_argument('--old', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--fo', default=os.path.join(ROOT, 'docs', 'fo', 'data', 'kr_fut.csv'))
    a = ap.parse_args()
    U = json.load(open(os.path.join(HERE, 'universe.json'), encoding='utf-8'))
    D = S.load_daily(a.vd, U); I = S.load_investors(a.vd, U, D)
    old = json.load(open(a.old, encoding='utf-8'))
    INV, CHK, KIND = IC.build_all(a.vd, U, D, a.fo, HL)
    R = {'old_built': old.get('built'), 'items': {}}
    for k, d in D.items():
        if k == 'futn': continue
        src_k = k
        if src_k not in I: continue
        x = d[['date', 'h', 'l', 'c']].merge(I[src_k], on='date', how='left')
        typ = ((x['h'] + x['l'] + x['c']) / 3).to_numpy(float)
        asof = (old.get('now', {}).get(k, {}).get('d1', {}) or {}).get('inv_asof')
        it = {'name': CHK.get(k, {}).get('name', k), 'asof': asof, 'old': {}, 'reimpl': {}, 'exact': {}, 'official': {}, 'model_vs_hold': None}
        net = x['frg'].to_numpy(float)
        for tf, H in HL.items():
            ov = ((old.get('now', {}).get(k, {}).get(tf, {}) or {}).get('inv') or {}).get('외국인')
            it['old'][tf] = ov
            r1 = old_reimpl(typ, net, H); r2 = old_reimpl(typ, net, H, exact=True)
            it['reimpl'][tf] = {'cost': at(r1[:, 0], x['date'], asof) if asof else None, 'q25': at(r1[:, 1], x['date'], asof) if asof else None,
                                'q75': at(r1[:, 2], x['date'], asof) if asof else None, 'tot': at(r1[:, 4], x['date'], asof) if asof else None}
            it['exact'][tf] = {'cost': at(r2[:, 0], x['date'], asof) if asof else None}
            if k == 'kospi':                                                    # 단위 고침: 억원 ÷ 지수 = 물량 → 산 금액 ÷ 물량
                q = net / typ; r3 = IC.flow_path(x['c'].to_numpy(float), q, net, typ, *IC._rng(x['l'], x['h']), H)
                it['official'][tf] = {'cost': at(r3[:, 0], x['date'], asof) if asof else None, 'what': '공식 순매수 금액(억원) ÷ 그날 지수로 물량 단위를 맞춤'}
        # ② 공식 순매수 금액(종목: 한국투자 수량·금액 / 선물: kr_fut 계약·금액)
        if k not in ('kospi', 'fut'):
            sf = IC.stock_frame(a.vd, k, d)
            nq = sf['f_nq'].to_numpy(float); nv = sf['f_nv'].to_numpy(float); px = sf['c'].to_numpy(float)
            la, ha = sf['l'].to_numpy(float), sf['h'].to_numpy(float)
            pq = IC._clip(nv / np.where(nq != 0, nq, np.nan), la, ha)
            m = np.isfinite(nq) & np.isfinite(net); diff = np.abs(nq[m] - net[m])
            it['src'] = {'days': int(m.sum()), 'same': int((diff <= 0.5).sum()), 'max_abs': float(diff.max()) if m.any() else None}
            # 순매수 평균 체결가(공식 금액 ÷ 수량) ↔ 판이 쓴 (고가+저가+종가)÷3
            mm = np.isfinite(nq) & np.isfinite(nv) & (np.abs(nv) >= 5e9)               # 하루 순매수 50억원 넘는 날만(작은 날은 나눗셈이 흔들림)
            dv = (nv[mm] / nq[mm]) / typ[mm] - 1 if mm.any() else np.array([])
            it['price_dev'] = {'days': int(mm.sum()), 'med_abs_pct': float(np.median(np.abs(dv)) * 100) if len(dv) else None,
                               'p90_abs_pct': float(np.percentile(np.abs(dv), 90) * 100) if len(dv) else None}
            # 고치기 전 정의를 공식 금액으로(같은 기간 — 네이버 자료가 시작한 날부터)
            st = np.where(np.isfinite(net))[0]
            nq2 = nq.copy(); nv2 = nv.copy()
            if len(st): nq2[:st[0]] = np.nan; nv2[:st[0]] = np.nan
            for tf, H in HL.items():
                r4 = IC.flow_path(px, nq2, nv2, pq, *IC._rng(la, ha), H)
                it['official'][tf] = {'cost': at(r4[:, 0], sf['date'], asof) if asof else None, 'tot': at(r4[:, 4], sf['date'], asof) if asof else None,
                                      'what': '같은 정의 · 한국투자 공식 순매수 수량·금액'}
            Hh = sf['H'].to_numpy(float)
            it['hold'] = {'actual': at(Hh, sf['date'], asof) if asof else None, 'rate': at(sf['hold_rate'].to_numpy(float), sf['date'], asof) if asof else None}
            tot = (it['reimpl']['d1'] or {}).get('tot')
            it['model_vs_hold'] = (tot / it['hold']['actual'] * 100) if (tot and it['hold']['actual']) else None
            if it['model_vs_hold'] is None and it['hold']['actual']: it['model_vs_hold'] = 0.0
        if k == 'fut':
            it['official'] = {tf: {'cost': None, 'what': '확인 불가 — 코스피200 선물만의 투자자별 금액은 2026-12-16 부터(돈의 흐름 수집)만 있음. docs/fo kr_fut 의 금액은 계약 수와 범위가 달라 나누면 -54~3,623pt'} for tf in HL}
            it['price_dev'] = (CHK.get('fut') or {}).get('price_check')
        it['new'] = CHK.get(k)
        R['items'][k] = it
    json.dump(R, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=lambda o: None)
    print('보고 저장', a.out)


if __name__ == '__main__':
    main()

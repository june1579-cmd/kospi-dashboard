# -*- coding: utf-8 -*-
"""ind_scores.py — 코스피 대시보드 「7. 보조지표 검증」의 매매 점수·위험 점수를 매일 다시 계산한다.
   (2026-12-14 업그레이드 U-1211-18, 사용자 승인 12/13 — U-1211-8 의 ①. 전에는 2026-10-20 에 한 번 만든 고정 파일만 있었다.)

사용:  python pkg/ind_scores.py data/통합_원자료.xlsx out
출력:  out/ind_scores.csv (date,kospi,trade_score,risk_score,kospi_basis — 옛 파일과 같은 칸)
       out/ind_now.csv    (현재 값 표 — 옛 파일과 같은 줄·같은 경고 기준)
       out/ind_check.json (옛 값(pkg/datasets/ind_scores.csv, 10/20까지)과 대조한 결과)

식은 page.html 7절 설명 그대로(지표·문턱을 바꾸지 않는다):
  매매 점수(-100~+100) = 외국인 20일 순매수(+) · VKOSPI(−) · 신용/예탁금 비율(−) · MACD 히스토그램(+) 의 백분위 평균을 -100~+100 으로
  위험 점수(0~100)     = 외국인 20일 순매도 · VKOSPI · 미수 반대매매 5일 합계 · 거래대금/예탁금 의 백분위 평균
  백분위 = 2026-01-02 부터 그날까지(그날 포함) 가운데 자리(같은 값은 반으로 셈) — 화면 설명 '1월부터 그날까지 중 위치'. 값이 21개 모이기 전에는 빈칸(옛 파일처럼 1/30 부터).
  금투협(신용·예탁금·반대매매)은 다음 날 공시되므로 하루 늦춰 쓴다(옛 설명 그대로).
  MACD 히스토그램 = (12·26 지수이동평균 차 − 그 9일 지수이동평균) ÷ 종가 × 100, 2025-10-17(옛 계산의 1년 자료 시작)부터 계산 — 이렇게 해야 옛 값과 가장 가깝게 나온다.
  문턱(매매 ±30, 위험 70, 지표별 경고 기준)은 1~6월로 정한 옛 값(pkg/datasets/ind_now.csv·ind_risk.csv)을 그대로 쓴다.
원자료를 추정으로 채우지 않는다: 그날 원자료가 없으면 그 지표는 빈칸, 네 지표가 다 있어야 점수를 낸다.
"""
import json, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import reproduce as R

START = pd.Timestamp('2026-01-02')   # 백분위 기준 시작(화면 설명 '1월부터')
MINP = 21                             # 백분위를 내기 전에 모을 값 수(옛 파일처럼 1/30 부터)
MACD_FROM = pd.Timestamp('2025-10-17')
OLD_END = '2026-10-20'                # 옛 고정 파일의 마지막 날


def pct_exp(s):
    """START 부터 그날까지(그날 포함) 가운데 그날 값의 자리(%) — 같은 값은 반으로 센다. MINP 개 미만이면 빈칸."""
    s = s[s.index >= START]; out = pd.Series(np.nan, index=s.index); vals = []
    for d, v in s.items():
        if pd.isna(v): continue
        vals.append(float(v))
        if len(vals) < MINP: continue
        a = np.asarray(vals); out[d] = ((a < v).sum() + 0.5 * (a == v).sum()) / len(a) * 100
    return out


def components(D):
    K, V, F, L, C = D['K'], D['V'], D['F'], D['L'], D['C']
    idx = K.index; dep = L.deposit.reindex(idx)
    k = K.close[K.index >= MACD_FROM]
    m = k.ewm(span=12, adjust=True).mean() - k.ewm(span=26, adjust=True).mean()
    tr = R.true_range(K.close, K.high, K.low)
    return pd.DataFrame({
        'f20': (F.foreign.rolling(20).sum() / 1000).reindex(idx),             # 외국인 20일 순매수(조원)
        'vk': V.close.reindex(idx),                                           # VKOSPI
        'crd': (C.credit / L.deposit * 100).reindex(idx).shift(1),            # 신용/예탁금 비율(%) — 금투협 하루 늦춤
        'macd': ((m - m.ewm(span=9, adjust=True).mean()) / k * 100).reindex(idx),
        'liq5': (L.liq / 100).rolling(5).sum().reindex(idx).shift(1),         # 미수 반대매매 5일 합계(억원) — 하루 늦춤
        'tv': K.val / dep.shift(1) * 100,                                     # 거래대금/예탁금(%) — 예탁금 하루 늦춤
        'i20': (F.indiv.rolling(20).sum() / 1000).reindex(idx),               # 개인 20일 순매수(현재 값 표만)
        'atr': tr.rolling(14).mean() / K.close * 100,                         # ATR14/종가(현재 값 표만)
    }, index=idx)


def main():
    wb, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    D = R.load(wb); K = D['K']
    X = components(D); P = pd.DataFrame({c: pct_exp(X[c]) for c in X})
    trade = (((P.f20 + (100 - P.vk) + (100 - P.crd) + P.macd) / 4 - 50) * 2).round(1)
    risk = (((100 - P.f20) + P.vk + P.liq5 + P.tv) / 4).round(1)
    k = K[K.index >= START]
    S = pd.DataFrame({'date': k.index.strftime('%Y-%m-%d'), 'kospi': k.close.values,
                      'trade_score': trade.reindex(k.index).values, 'risk_score': risk.reindex(k.index).values, 'kospi_basis': 'KRX 원자료'})
    S.to_csv(os.path.join(out, 'ind_scores.csv'), index=False)

    # 현재 값 표: 옛 파일의 줄·단위·경고 기준 그대로, 값·백분위·상태만 마지막 날로
    old_now = pd.read_csv(os.path.join(HERE, 'datasets', 'ind_now.csv'))
    last = S.dropna(subset=['trade_score', 'risk_score']).iloc[-1]; d = pd.Timestamp(last['date'])
    key = {'외국인 20일 순매수': ('f20', 'low'), 'VKOSPI': ('vk', 'high'), '신용/예탁금 비율': ('crd', None), 'MACD히스토그램': ('macd', None),
           '미수 반대매매 5일 합계': ('liq5', 'high'), '거래대금/예탁금': ('tv', 'high'), '개인 20일 순매수': ('i20', 'high'), 'ATR14/종가': ('atr', 'high')}
    rows = []
    for _, r in old_now.iterrows():
        nm, th = r['name'], r['threshold']
        if nm in key:
            c, dirn = key[nm]; v = X[c].get(d, np.nan); p = P[c].get(d, np.nan)
            st = '' if (dirn is None or pd.isna(th) or pd.isna(v)) else ('경고' if ((v <= th) if dirn == 'low' else (v >= th)) else '정상')
            rows.append({'name': nm, 'unit': r['unit'], 'value': None if pd.isna(v) else round(float(v), 2), 'pct': None if pd.isna(p) else round(float(p)), 'threshold': th, 'status': st})
        elif nm.startswith('매매 점수'):
            v = float(last['trade_score']); rows.append({'name': nm, 'unit': r['unit'], 'value': v, 'pct': None, 'threshold': th, 'status': '강세' if v >= th else ('약세' if v <= -th else '중립')})
        elif nm.startswith('위험 점수'):
            v = float(last['risk_score']); rows.append({'name': nm, 'unit': r['unit'], 'value': v, 'pct': None, 'threshold': th, 'status': '경고' if v >= th else '정상'})
    pd.DataFrame(rows, columns=list(old_now.columns)).to_csv(os.path.join(out, 'ind_now.csv'), index=False)

    # 옛 값과 대조(10/20까지)
    old = pd.read_csv(os.path.join(HERE, 'datasets', 'ind_scores.csv'))
    J = old.merge(S, on='date', suffixes=('_old', ''))
    J = J[J.date <= OLD_END]
    chk = {'asof': last['date'], 'until': OLD_END}
    for c in ('trade_score', 'risk_score'):
        x = J[[c + '_old', c]].dropna(); dd = (x[c + '_old'] - x[c]).abs()
        chk[c] = {'n_old': int(J[c + '_old'].notna().sum()), 'n_both': int(len(x)), 'same_0_1': int((dd <= 0.1001).sum()), 'within_0_5': int((dd <= 0.5001).sum()),
                  'mae': round(float(dd.mean()), 3) if len(x) else None, 'max': round(float(dd.max()), 1) if len(x) else None,
                  'last_old': None if not len(x) else float(x[c + '_old'].iloc[-1]), 'last_new': None if not len(x) else float(x[c].iloc[-1])}
    json.dump(chk, open(os.path.join(out, 'ind_check.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('선행 지표 점수', last['date'], '매매', last['trade_score'], '위험', last['risk_score'], '· 옛 값 대조', json.dumps(chk, ensure_ascii=False))


if __name__ == '__main__':
    main()

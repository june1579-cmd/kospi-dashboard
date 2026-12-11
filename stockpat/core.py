# -*- coding: utf-8 -*-
"""종목 패턴 — 공통 계산(2026-12-09). 표준 라이브러리 + numpy 만 쓴다(결과가 실행마다 같게).

  load_stock(path|rows)     s/코드.csv 또는 store.Store.list_rows(코드)(바탕 s/ + d/, 2026-12-11) → 날짜 정렬 배열(수정주가 이어 붙이기 포함)
  derive(S, mkt)            수급 정규화(평소 거래대금 대비)·누적·z 점수·평균단가·공매도·대차·신용·프로그램·가격 특징
  owners(S, a, b)           구간 [a, b] 의 수급 주체 판별 — 동시 영향력·선행성·거래 비중·추정 평균단가
  patterns(S)               날짜별 패턴 조건(그날 종가까지 알 수 있는 값만) → {패턴 id: bool 배열}
모든 '그날' 값은 그날 장 마감 뒤(20시 확정 수급)까지 알 수 있는 것만 쓴다. 앞날 수익률은 라벨·채점에만 쓴다.
"""
import csv, math, os
import numpy as np

G12 = ['prsn', 'frgn_reg', 'frgn_nreg', 'scrt', 'ivtr', 'pe', 'bank', 'insu', 'mrbn', 'fund', 'etc_corp', 'etc_orgt']
AGG = {'frgn': ['frgn_reg', 'frgn_nreg'], 'orgn': ['scrt', 'ivtr', 'pe', 'bank', 'insu', 'mrbn', 'fund']}
GA = ['frgn', 'orgn', 'prsn', 'frgn_reg', 'frgn_nreg', 'scrt', 'ivtr', 'pe', 'bank', 'insu', 'mrbn', 'fund', 'etc_corp', 'etc_orgt']
GN = {'frgn': '외국인 합계', 'orgn': '기관 합계', 'prsn': '개인', 'frgn_reg': '외국인', 'frgn_nreg': '기타외국인', 'scrt': '금융투자', 'ivtr': '투신', 'pe': '사모',
      'bank': '은행', 'insu': '보험', 'mrbn': '기타금융', 'fund': '연기금', 'etc_corp': '기타법인', 'etc_orgt': '기타단체'}
# 주체 판별 후보(합계와 그 안의 세부가 겹치므로, '누가'를 말할 때는 세부 + 개인 + 기타법인을 쓰고 합계는 따로 보인다)
WHO = ['frgn_reg', 'frgn_nreg', 'scrt', 'ivtr', 'pe', 'bank', 'insu', 'mrbn', 'fund', 'etc_corp', 'etc_orgt', 'prsn']
FEAT_G = ['frgn', 'orgn', 'prsn', 'frgn_nreg', 'scrt', 'ivtr', 'pe', 'insu', 'fund', 'etc_corp']   # 모형 특징에 쓰는 묶음


def fnum(v):
    try:
        s = str(v).strip()
        return float(s) if s != '' else np.nan
    except Exception:
        return np.nan


def fix_last(rows, fix):
    """마지막 날 줄의 시가·종가·등락률을 KRX 정규장 공식 값으로 바로잡는다(2026-12-10 고침).
    한국투자 일별 투자자 조회(FHPTJ04160001)는 저녁에 부르면 그날 줄의 종가·저가·등락률을 저녁 통합 값(NXT 시간외 포함)으로 준다 —
    2026-12-09 저녁 첫 계산에서 852종목 중 754종목이 공식 종가와 달랐다(중앙값 0.42%, 큰 것 9.6%). 지난 날 줄은 다음 저녁 겹쳐 받기에서 공식 값으로 바뀐다.
    fix = {날짜8: (공식 시가, 공식 종가)}(data/after_market/krx_close — 대시보드 수집이 15:53 에 올림). 반환: 무엇을 했는지 dict"""
    last = rows[-1]; d = last['date']; f = (fix or {}).get(d)
    if not f or not f[1]: return {'date': d, 'missing': True}
    o_new, c_new = f; c_old, chg_old = fnum(last.get('c')), fnum(last.get('chg'))
    # 기준가(전날 공식 종가 — 권리락이면 조정된 값) = 받은 종가 ÷ (1 + 받은 등락률). 등락률이 없으면 전날 줄의 종가
    base = c_old / (1.0 + chg_old / 100.0) if (np.isfinite(c_old) and np.isfinite(chg_old) and chg_old > -99) else (fnum(rows[-2].get('c')) if len(rows) > 1 else np.nan)
    last['c'] = c_new
    if o_new: last['o'] = o_new
    if np.isfinite(base) and base > 0: last['chg'] = (c_new / base - 1.0) * 100.0
    h, l = fnum(last.get('h')), fnum(last.get('l')); lo_ = min(c_new, o_new or c_new); hi_ = max(c_new, o_new or c_new)
    if np.isfinite(h): last['h'] = max(h, hi_)                      # 고가·저가는 공식 값이 없어 받은 값을 공식 시가·종가 범위로만 맞춤
    if np.isfinite(l): last['l'] = min(l, lo_)
    return {'date': d, 'c_before': c_old, 'c_after': c_new, 'changed': bool(np.isfinite(c_old) and abs(c_old - c_new) > 1e-9)}


def load_stock(path, fix=None):
    """→ dict(배열). 투자자 일별(종가)이 있는 날만 쓴다. 수정주가: 마지막 종가에서 거꾸로 등락률(전일 대비율, 기준가 기준 — 권리락·분할 반영)로 이어 붙임.
    fix: 마지막 날 KRX 공식 시가·종가(fix_last 참고). 주면 S['px_fix'] 에 한 일을 남긴다"""
    rows = []
    if isinstance(path, list):                                          # 2026-12-11 U-1211-3: 저장 방식이 바뀌어 줄 목록으로도 받는다
        rows = [r for r in path if str(r.get('c', '')).strip() != '']
    else:
        with open(path, encoding='utf-8') as f:
            for r in csv.DictReader(f):
                if str(r.get('c', '')).strip() != '': rows.append(r)
    rows.sort(key=lambda r: r['date'])
    if len(rows) < 30: return None
    px_fix = fix_last(rows, fix) if fix is not None else None
    S = {'dates': [r['date'] for r in rows], 'px_fix': px_fix}
    for k in rows[0].keys():
        if k == 'date': continue
        S[k] = np.array([fnum(r.get(k)) for r in rows], dtype=float)
    c = S['c']; chg = S['chg']; n = len(c)
    raw_r = np.full(n, np.nan); raw_r[1:] = c[1:] / c[:-1] - 1
    r = np.where(np.isfinite(chg), chg / 100.0, raw_r)
    r[0] = np.nan
    # 등락률이 소수 둘째 자리에서 반올림돼 있어 원래 종가 비율과 0.05%p 안쪽이면 원래 비율을 쓴다(작은 반올림 오차가 쌓이지 않게)
    close_enough = np.isfinite(raw_r) & np.isfinite(r) & (np.abs(raw_r - r) < 0.0006)
    r = np.where(close_enough, raw_r, r)
    P = np.empty(n); P[-1] = c[-1]
    for t in range(n - 1, 0, -1):
        rt = r[t] if np.isfinite(r[t]) else 0.0
        P[t - 1] = P[t] / (1.0 + rt)
    adj = P / c
    S['r'] = r; S['P'] = P; S['adj'] = adj
    S['O'] = S['o'] * adj; S['H'] = S['h'] * adj; S['L'] = S['l'] * adj
    S['corp_action'] = [S['dates'][t] for t in range(1, n) if np.isfinite(raw_r[t]) and np.isfinite(r[t]) and abs(raw_r[t] - r[t]) > 0.01]
    for g, parts in AGG.items():
        S['n_' + g] = np.nansum(np.vstack([S['n_' + p] for p in parts]), axis=0)
        S['n_' + g][np.all(np.isnan(np.vstack([S['n_' + p] for p in parts])), axis=0)] = np.nan
        S['g_' + g] = np.nansum(np.vstack([S['g_' + p] for p in parts]), axis=0)
    return S


def _cs(v):
    return np.concatenate([[0.0], np.cumsum(v)])


def roll_sum(x, w, minp=None):
    """뒤로 w 개(오늘 포함) 합 — 빈 값은 0 으로 세고, 유효 개수가 minp 보다 적으면 nan"""
    minp = w if minp is None else minp
    x = np.asarray(x, float); fin = np.isfinite(x)
    cs = _cs(np.where(fin, x, 0.0)); cm = _cs(fin.astype(float))
    idx = np.arange(len(x)); a = np.maximum(0, idx - w + 1)
    s = cs[idx + 1] - cs[a]; c = cm[idx + 1] - cm[a]
    return np.where(c >= minp, s, np.nan)


def roll_mean(x, w, minp=None):
    minp = w if minp is None else minp
    x = np.asarray(x, float); fin = np.isfinite(x)
    cs = _cs(np.where(fin, x, 0.0)); cm = _cs(fin.astype(float))
    idx = np.arange(len(x)); a = np.maximum(0, idx - w + 1)
    s = cs[idx + 1] - cs[a]; c = cm[idx + 1] - cm[a]
    return np.where(c >= max(1, minp), s / np.where(c > 0, c, 1), np.nan)


def roll_z(x, w=60, minp=30):
    """그날 값의 과거 w 개(오늘 포함) 대비 z 점수(모표준편차)"""
    x = np.asarray(x, float); fin = np.isfinite(x)
    v = np.where(fin, x, 0.0); cs = _cs(v); cq = _cs(v * v); cm = _cs(fin.astype(float))
    idx = np.arange(len(x)); a = np.maximum(0, idx - w + 1)
    c = cm[idx + 1] - cm[a]; s = cs[idx + 1] - cs[a]; q = cq[idx + 1] - cq[a]
    with np.errstate(invalid='ignore', divide='ignore'):
        mu = s / c; var = q / c - mu * mu; sd = np.sqrt(np.maximum(var, 0))
        z = (x - mu) / sd
    return np.where(fin & (c >= minp) & (sd > 1e-12), z, np.nan)


def roll_max(x, w):
    n = len(x); out = np.full(n, np.nan)
    for t in range(n):
        seg = x[max(0, t - w + 1):t + 1]
        if np.isfinite(seg).any(): out[t] = np.nanmax(seg)
    return out


def roll_min(x, w):
    n = len(x); out = np.full(n, np.nan)
    for t in range(n):
        seg = x[max(0, t - w + 1):t + 1]
        if np.isfinite(seg).any(): out[t] = np.nanmin(seg)
    return out


def roll_corr_end(x, y, win, minn):
    """i 에서 끝나는 뒤로 win 개 창의 상관(짝이 둘 다 있는 날만) — 끝 인덱스별 배열"""
    m = np.isfinite(x) & np.isfinite(y); xv = np.where(m, x, 0.0); yv = np.where(m, y, 0.0)
    C = [_cs(m.astype(float)), _cs(xv), _cs(yv), _cs(xv * xv), _cs(yv * yv), _cs(xv * yv)]
    idx = np.arange(len(x)); a = np.maximum(0, idx - win + 1)
    n, sx, sy, sxx, syy, sxy = [c[idx + 1] - c[a] for c in C]
    with np.errstate(invalid='ignore', divide='ignore'):
        cov = sxy / n - (sx / n) * (sy / n); vx = sxx / n - (sx / n) ** 2; vy = syy / n - (sy / n) ** 2
        r = cov / np.sqrt(vx * vy)
    return np.where((n >= minn) & (vx > 1e-14) & (vy > 1e-14), r, np.nan)


def fwd_ret(P, h):
    n = len(P); out = np.full(n, np.nan)
    if n > h: out[:n - h] = P[h:] / P[:-h] - 1
    return out


def past_ret(P, h):
    n = len(P); out = np.full(n, np.nan)
    if n > h: out[h:] = P[h:] / P[:-h] - 1
    return out


def cost_basis(n_amt, vwap):
    """수급 주체의 '1년 안에 쌓은 순매수 물량'의 평균 단가(수정주가 기준).
    pos(주, 처음 날 0 부터) · cost(지금 들고 있는 순물량의 평균 진입가 — 순매도 쪽이면 평균 매도가). 같은 쪽으로 늘면 가중 평균, 줄면 단가 그대로, 뒤집히면 그날 평균가."""
    n = len(n_amt); pos = np.zeros(n); cost = np.full(n, np.nan); p = 0.0; c = np.nan
    for t in range(n):
        if np.isfinite(n_amt[t]) and np.isfinite(vwap[t]) and vwap[t] > 0:
            q = n_amt[t] * 1e6 / vwap[t]
            if p == 0 or np.sign(q) == np.sign(p):
                c = (0 if not np.isfinite(c) else c * abs(p)) + vwap[t] * abs(q)
                c = c / (abs(p) + abs(q)) if (abs(p) + abs(q)) > 0 else np.nan
                p += q
            else:
                p2 = p + q
                if p2 == 0: c = np.nan
                elif np.sign(p2) != np.sign(p): c = vwap[t]
                p = p2
        pos[t] = p; cost[t] = c
    return pos, cost


def derive(S, mkt=None):
    """특징·주체 판별에 쓰는 파생 값을 S 에 더한다. mkt = {'r': 시장 지수 일 수익률(같은 날짜 정렬), 'flow5': {묶음: 시장 5일 순매수 / 시장 거래대금}}"""
    n = len(S['P']); P = S['P']
    val_m = S['val'] / 1e6                                         # 거래대금(백만원)
    adv20 = roll_mean(val_m, 20, 10); S['adv20'] = adv20
    vwap = np.where((S['vol'] > 0) & np.isfinite(S['val']), S['val'] / np.where(S['vol'] > 0, S['vol'], np.nan), np.nan) * S['adj']
    S['vwap'] = vwap
    S['f1'] = {}; S['f5'] = {}; S['f20'] = {}; S['z5'] = {}; S['cum'] = {}; S['pos'] = {}; S['cost'] = {}
    for g in GA:
        x = S['n_' + g]
        S['f1'][g] = x / adv20
        S['f5'][g] = roll_sum(x, 5, 4) / adv20
        S['f20'][g] = roll_sum(x, 20, 15) / adv20
        S['z5'][g] = roll_z(S['f5'][g], 60, 30)
        S['cum'][g] = np.nancumsum(np.where(np.isfinite(x), x, 0.0))
        S['pos'][g], S['cost'][g] = cost_basis(x, vwap)
    gross_tot = 2 * val_m
    S['share20'] = {g: roll_sum(S['g_' + g], 20, 10) / roll_sum(gross_tot, 20, 10) for g in GA}
    # 공매도·대차·신용·프로그램
    S['s_rt5'] = roll_mean(S['s_rt'], 5, 3); S['s_rt_z'] = roll_z(S['s_rt5'], 60, 30)
    lb = S['l_bal']
    S['l_chg5'] = np.full(n, np.nan); S['l_chg20'] = np.full(n, np.nan)
    for t in range(n):
        for w, key in ((5, 'l_chg5'), (20, 'l_chg20')):
            if t - w >= 0 and np.isfinite(lb[t]) and np.isfinite(lb[t - w]) and lb[t - w] > 0: S[key][t] = lb[t] / lb[t - w] - 1
    vol20 = roll_mean(S['vol'], 20, 10)
    S['l_days'] = lb / vol20                                       # 대차 잔고 ÷ 평소 거래량(며칠치)
    cb = S['c_bal']; S['c_chg5'] = np.full(n, np.nan)
    for t in range(5, n):
        if np.isfinite(cb[t]) and np.isfinite(cb[t - 5]) and cb[t - 5] > 0: S['c_chg5'][t] = cb[t] / cb[t - 5] - 1
    S['c_rate_z'] = roll_z(S['c_rate'], 120, 40)
    S['p5'] = roll_sum(S['p_netv'] / 1e6, 5, 4) / adv20
    S['p_z5'] = roll_z(S['p5'], 60, 30)
    S['p_cum'] = np.nancumsum(np.where(np.isfinite(S['p_netv']), S['p_netv'] / 1e8, 0.0))    # 억원
    # 가격
    r = S['r']
    for h in (1, 5, 20, 60): S[f'R{h}'] = past_ret(P, h)
    ma20 = roll_mean(P, 20, 15); ma60 = roll_mean(P, 60, 40)
    S['ma20'] = P / ma20 - 1; S['ma60'] = P / ma60 - 1
    hi = roll_max(S['H'], 250); lo = roll_min(S['L'], 250)
    S['hi52'] = P / hi - 1; S['lo52'] = P / lo - 1
    rr = np.where(np.isfinite(r), r, np.nan); mu20 = roll_mean(rr, 20, 10); q20 = roll_mean(rr * rr, 20, 10); S['vol20'] = np.sqrt(np.maximum(q20 - mu20 * mu20, 0))
    S['vr'] = roll_mean(S['vol'], 5, 3) / roll_mean(S['vol'], 60, 30)
    rng = S['H'] - S['L']; S['clv'] = np.where(rng > 0, (P - S['L']) / np.where(rng > 0, rng, 1) * 2 - 1, 0.0)
    S['gap'] = np.full(n, np.nan); S['gap'][1:] = S['O'][1:] / P[:-1] - 1
    if mkt is not None:
        mr = mkt['r']; S['mr'] = mr
        S['mR5'] = np.array([np.nanprod(1 + mr[max(0, t - 4):t + 1]) - 1 if t >= 4 else np.nan for t in range(n)])
        S['mR20'] = np.array([np.nanprod(1 + mr[max(0, t - 19):t + 1]) - 1 if t >= 19 else np.nan for t in range(n)])
        # 베타(뒤로 120일)·시장 대비 초과 수익
        beta = np.full(n, np.nan)
        for t in range(40, n):
            a = max(1, t - 119); x = mr[a:t + 1]; y = r[a:t + 1]; m = np.isfinite(x) & np.isfinite(y)
            if m.sum() >= 40:
                vx = np.var(x[m])
                if vx > 1e-12: beta[t] = np.cov(x[m], y[m], bias=True)[0, 1] / vx
        S['beta'] = beta
        for k, v in (mkt.get('flow5') or {}).items(): S['mflow5_' + k] = v
    return S


def _corr(x, y):
    m = np.isfinite(x) & np.isfinite(y)
    if m.sum() < 15: return np.nan, int(m.sum())
    a = x[m]; b = y[m]
    sa = a.std(); sb = b.std()
    if sa < 1e-12 or sb < 1e-12: return np.nan, int(m.sum())
    return float(((a - a.mean()) * (b - b.mean())).mean() / (sa * sb)), int(m.sum())


def tstat(rho, n_eff):
    if not np.isfinite(rho) or n_eff <= 3: return np.nan
    return float(rho * math.sqrt(max(1.0, n_eff - 2)) / math.sqrt(max(1e-9, 1 - rho * rho)))


def owners(S, a, b):
    """구간 [a, b](인덱스, b 포함)의 수급 주체 판별. 선행성은 라벨이 구간 안에서 끝나는 날만 쓴다(b 이후 값을 보지 않음).
    → (주체별 표, 요약 dict)"""
    P = S['P']; r = S['r']; n = len(P)
    R5 = fwd_ret(P, 5); R20 = fwd_ret(P, 20); r1f = np.full(n, np.nan); r1f[:-1] = r[1:]
    idx = np.arange(n); win = (idx >= a) & (idx <= b)
    val_m = S['val'] / 1e6; tot = np.nansum(val_m[win]) * 2
    rows = []
    for g in GA:
        f1 = S['f1'][g]; f5 = S['f5'][g]; f20 = S['f20'][g]
        imp, ni = _corr(np.where(win, r, np.nan), np.where(win, f1, np.nan))
        m1 = win & (idx + 1 <= b); l1, n1 = _corr(np.where(m1, f1, np.nan), np.where(m1, r1f, np.nan))
        m5 = win & (idx + 5 <= b); l5, n5 = _corr(np.where(m5, f5, np.nan), np.where(m5, R5, np.nan))
        m20 = win & (idx + 20 <= b); l20, n20 = _corr(np.where(m20, f20, np.nan), np.where(m20, R20, np.nan))
        share = float(np.nansum(S['g_' + g][win]) / tot) if tot > 0 else np.nan
        net = float(np.nansum(S['n_' + g][win]))
        pos = float(S['pos'][g][b]); cost = float(S['cost'][g][b]) if np.isfinite(S['cost'][g][b]) else np.nan
        gap = (P[b] / cost - 1) if np.isfinite(cost) and cost > 0 else np.nan
        rows.append({'g': g, 'imp': imp, 't_imp': tstat(imp, ni), 'lead1': l1, 't1': tstat(l1, n1), 'lead5': l5, 't5': tstat(l5, n5 / 5.0), 'lead20': l20, 't20': tstat(l20, n20 / 20.0),
                     'share': share, 'net': net, 'pos': pos, 'cost': cost, 'gap': gap,
                     'f5': float(S['f5'][g][b]) if np.isfinite(S['f5'][g][b]) else np.nan, 'f20': float(S['f20'][g][b]) if np.isfinite(S['f20'][g][b]) else np.nan,
                     'z5': float(S['z5'][g][b]) if np.isfinite(S['z5'][g][b]) else np.nan})
    by = {x['g']: x for x in rows}
    who = [by[g] for g in WHO if g in by]
    # 가격 주체: 같은 날 순매수와 등락이 가장 같이 움직이는 주체(거래 비중 3% 이상, 개인 제외) · 역행 주체: 가장 반대로 움직이는 주체
    drv = [x for x in who if x['g'] != 'prsn' and np.isfinite(x['imp']) and (x['share'] or 0) >= 0.03]
    driver = max(drv, key=lambda x: x['imp']) if drv else None
    con = [x for x in who if np.isfinite(x['imp']) and (x['share'] or 0) >= 0.03]
    contra = min(con, key=lambda x: x['imp']) if con else None
    # 선행 주체: 5일 순매수가 다음 5일 수익과 같은 쪽으로 가장 뚜렷한 주체(t ≥ 2, 거래 비중 1% 이상)
    lds = [x for x in who if np.isfinite(x['t5']) and (x['share'] or 0) >= 0.01]
    lead = max(lds, key=lambda x: x['t5']) if lds else None
    if lead is not None and not (lead['t5'] >= 2.0): lead = None
    summ = {'driver': driver['g'] if driver else None, 'contra': contra['g'] if contra else None, 'lead': lead['g'] if lead else None,
            'lead_t': lead['t5'] if lead else None, 'driver_imp': driver['imp'] if driver else None}
    return rows, summ


def rolling_lead(S, win=120, h=5, minn=40):
    """날마다(그날까지 알 수 있는 값만) 뒤로 win 일에서 '5일 순매수 → 다음 5일 수익' 상관이 가장 큰(절댓값) 주체와 그 상관.
    t 날에 쓸 수 있는 짝은 i + h ≤ t 인 날뿐이라, t 의 값은 i = t − h 에서 끝나는 창으로 낸다. → (WHO 안 인덱스 배열, 상관 배열)"""
    P = S['P']; n = len(P); Rf = fwd_ret(P, h)
    RC = np.vstack([roll_corr_end(S['f5'][g], Rf, win, minn) for g in WHO])    # (주체, 끝 인덱스)
    best_g = np.full(n, -1); best_c = np.full(n, np.nan)
    for t in range(h, n):
        col = RC[:, t - h]
        if np.all(np.isnan(col)): continue
        gi = int(np.nanargmax(np.abs(col))); best_g[t] = gi; best_c[t] = col[gi]
    return best_g, best_c


# ─────────────────────────────── 패턴(그날 종가까지 알 수 있는 값만)
PATTERNS = [
    ('double_buy', '쌍끌이 매수', '외국인·기관 5일 순매수가 둘 다 평소보다 1σ 넘게 많음'),
    ('double_sell', '쌍끌이 매도', '외국인·기관 5일 순매도가 둘 다 평소보다 1σ 넘게 많음'),
    ('frgn_accum', '외국인 매집(가격 정체)', '외국인 20일 순매수가 평소 거래대금의 15% 넘게 쌓였는데 20일 등락은 ±5% 안'),
    ('orgn_accum', '기관 매집(가격 정체)', '기관 20일 순매수가 평소 거래대금의 15% 넘게 쌓였는데 20일 등락은 ±5% 안'),
    ('pension_streak', '연기금 5일 연속 순매수', '연기금이 5거래일 내리 순매수'),
    ('pe_surge', '사모 집중 매수', '사모 5일 순매수가 평소보다 2σ 넘게 많음'),
    ('corp_surge', '기타법인 대량 매수', '기타법인 5일 순매수가 평소보다 2σ 넘게 많음(자사주·계열사 매수가 흔함)'),
    ('retail_absorb', '개인 물량받이', '개인 5일 순매수 +1.5σ 넘게 많은데 외국인 −1σ·기관 −0.5σ 넘게 팖'),
    ('retail_capit', '개인 투매를 큰손이 받음', '개인 5일 순매도 −1.5σ 넘게 많은데 외국인이나 기관이 +1σ 넘게 삼'),
    ('short_spike', '공매도 급증', '공매도 거래량 비중(5일 평균)이 평소보다 2σ 넘게 높음'),
    ('loan_cover', '대차 잔고 급감 + 상승', '대차 잔고가 20일 새 10% 넘게 줄고 20일 등락이 오름(빌린 주식 갚기)'),
    ('loan_build', '대차 잔고 급증', '대차 잔고가 20일 새 15% 넘게 늘어남(공매도 준비 물량)'),
    ('credit_hot', '신용 과열', '신용 잔고율이 그 종목 평소보다 1.5σ 넘게 높고 5일 새 더 늘어남'),
    ('credit_flush', '신용 급감', '신용 잔고가 5일 새 10% 넘게 줄어듦(반대매매·상환)'),
    ('prog_buy', '프로그램 집중 순매수', '프로그램 5일 순매수가 평소보다 1.5σ 넘게 많음'),
    ('lead_buy', '선행 주체 매수', '그 종목에서 앞서 움직여 온 주체(그날까지 120일로 찾은)가 지금 평소보다 1σ 넘게 사는 중'),
    ('lead_sell', '선행 주체 매도', '그 종목에서 앞서 움직여 온 주체가 지금 평소보다 1σ 넘게 파는 중'),
    ('dip_inst', '급락 뒤 기관 매수', '5일 새 10% 넘게 빠졌는데 기관 5일 순매수가 +1σ 넘게 많음'),
    ('breakout_frgn', '신고가 + 외국인 매수', '52주 신고가 부근(−2% 안)에서 외국인 5일 순매수 +1σ 넘게 많음'),
]
PNAME = {p[0]: p[1] for p in PATTERNS}
PDESC = {p[0]: p[2] for p in PATTERNS}


def patterns(S, lead_g=None, lead_c=None):
    n = len(S['P']); z = S['z5']; f20 = S['f20']; R20 = S['R20']; R5 = S['R5']
    gt = lambda x, v: np.isfinite(x) & (x > v)
    lt = lambda x, v: np.isfinite(x) & (x < v)
    E = {}
    E['double_buy'] = gt(z['frgn'], 1) & gt(z['orgn'], 1)
    E['double_sell'] = lt(z['frgn'], -1) & lt(z['orgn'], -1)
    E['frgn_accum'] = gt(f20['frgn'], 0.15) & np.isfinite(R20) & (np.abs(R20) < 0.05)
    E['orgn_accum'] = gt(f20['orgn'], 0.15) & np.isfinite(R20) & (np.abs(R20) < 0.05)
    fund = S['n_fund']; st = np.zeros(n, bool)
    for t in range(4, n): st[t] = bool(np.all(np.isfinite(fund[t - 4:t + 1]) & (fund[t - 4:t + 1] > 0)))
    E['pension_streak'] = st
    E['pe_surge'] = gt(z['pe'], 2)
    E['corp_surge'] = gt(z['etc_corp'], 2)
    E['retail_absorb'] = gt(z['prsn'], 1.5) & lt(z['frgn'], -1) & lt(z['orgn'], -0.5)
    E['retail_capit'] = lt(z['prsn'], -1.5) & (gt(z['frgn'], 1) | gt(z['orgn'], 1))
    E['short_spike'] = gt(S['s_rt_z'], 2)
    E['loan_cover'] = lt(S['l_chg20'], -0.10) & gt(R20, 0)
    E['loan_build'] = gt(S['l_chg20'], 0.15)
    E['credit_hot'] = gt(S['c_rate_z'], 1.5) & gt(S['c_chg5'], 0)
    E['credit_flush'] = lt(S['c_chg5'], -0.10)
    E['prog_buy'] = gt(S['p_z5'], 1.5)
    lb = np.zeros(n, bool); ls = np.zeros(n, bool)
    if lead_g is not None:
        for t in range(n):
            gi = lead_g[t]
            if gi < 0 or not np.isfinite(lead_c[t]) or abs(lead_c[t]) < 0.15: continue
            zz = z[WHO[gi]][t]
            if not np.isfinite(zz): continue
            s = np.sign(lead_c[t]) * zz                              # 선행 주체가 '오르는 쪽'으로 움직이는 정도
            lb[t] = s > 1; ls[t] = s < -1
    E['lead_buy'] = lb; E['lead_sell'] = ls
    E['dip_inst'] = lt(R5, -0.10) & gt(z['orgn'], 1)
    E['breakout_frgn'] = gt(S['hi52'], -0.02) & gt(z['frgn'], 1)
    return E


def onsets(mask, gap=5):
    """조건이 새로 켜진 날만(앞 gap 일 동안 꺼져 있다가 켜진 날) — 같은 사건을 여러 번 세지 않게"""
    out = np.zeros(len(mask), bool); last = -10 ** 9
    for t in range(len(mask)):
        if mask[t]:
            if t - last > gap: out[t] = True
            last = t
    return out

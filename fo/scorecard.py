# -*- coding: utf-8 -*-
"""예측 성적표 — 대시보드가 낸 '다음 거래일' 예측을 실제 값과 견줘 매일 채점한다(build.py 가 부른다).

예측 세 가지(지수마다: S&P500·나스닥100·코스피200)
  · 방향: 1번 구역 '다음 1거래일' 상승 확률(모형이 검증을 통과하면 모형 값, 못 하면 기준선). 50% 이상이면 '상승' 예상
  · 예상 고점·저점: 기준일 종가 × (1 + 중심 + 변동성 × 분위수)
      변동성 = sqrt(직전 10거래일 평균 고저 폭 × 내재변동성÷√252)   (2026-12-01 검증 전: 직전 20거래일 종가 등락 표준편차)
      분위수 = 직전 500거래일의 '(고점 등락 − 중심) ÷ 그날 변동성'의 10·50·90% 값 → 50% 값이 예상치, 10~90% 가 80% 범위
      중심 = 미국 0, 코스피200 은 '간밤 미국 장 → 시초가 갭' 회귀(직전 1000거래일)로 옮긴 값
  · 채점: 방향 맞음/틀림, 고점·저점이 80% 범위 안이면 맞음, 차이 = 실제 − 예상(포인트·기준가 대비 %)
두 가지 기록
  · 실시간 기록: 대상일 장이 열리기 전에 낸 마지막 예측을 fo/data/pred_log.csv 에 남기고, 장이 끝난 뒤 채점(고치지 않음)
  · 과거 검증: 같은 규칙을 지난날에 그날까지의 자료만으로 적용한 값(방향은 걷기 전진 예측 — 21거래일마다 다시 학습)
원칙: 실제 값이 없으면 채점하지 않는다(빈칸). 추정으로 채우지 않는다.
"""
import datetime as dt
import os
from statistics import NormalDist
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

KST = ZoneInfo('Asia/Seoul'); NY = ZoneInfo('America/New_York')
US_HOL = {'2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07', '2026-11-26', '2026-12-25',
          '2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26', '2027-05-31', '2027-06-18', '2027-07-05', '2027-09-06', '2027-11-25', '2027-12-24'}
# (키, 지수, 시장, 예측 시점, 계산 시각 KST) — 한 지수를 여러 시점에 예측하고 시점마다 따로 기록·채점한다(갱신 전 값도 남음)
TARGETS = (('spx', 'S&P500', '미국', '장 전', '06:37'), ('spxo', 'S&P500', '미국', '개장 직후', '23:36'), ('ndx', '나스닥100', '미국', '장 전', '06:37'), ('ndxo', '나스닥100', '미국', '개장 직후', '23:36'),
           ('k200e', '코스피200', '한국', '전날 저녁', '20:17'), ('k200n', '코스피200', '한국', '야간 갱신', '22:36~05:17'), ('k200', '코스피200', '한국', '아침', '06:37'), ('k200o', '코스피200', '한국', '개장 직후', '09:17'))
WQ, WB, WV, BT, CAL = 500, 1000, 20, 250, 250            # 분위수 창 · 갭 회귀 창 · 변동성 창 · 과거 검증 일수
QS = (0.10, 0.50, 0.90)
LOGCOLS = ['target', 'tkey', 'made_kst', 'base_date', 'base_close', 'p_up', 'pred_h', 'h_lo', 'h_hi', 'pred_l', 'l_lo', 'l_hi', 'x_us', 'note']
WD = '월화수목금토일'


def wilson(k, n):
    if not n: return (np.nan, np.nan)
    z = 1.959964; p = k / n; c = (p + z * z / (2 * n)) / (1 + z * z / n); w = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (100 * (c - w), 100 * (c + w))


def next_day(d, mkt, krhol):
    x = pd.Timestamp(d) + pd.Timedelta(days=1)
    while x.weekday() >= 5 or x.strftime('%Y-%m-%d') in (US_HOL if mkt == '미국' else krhol): x += pd.Timedelta(days=1)
    return x.strftime('%Y-%m-%d')


def open_at(d, mkt):
    y, m, dd = map(int, d.split('-'))
    return dt.datetime(y, m, dd, 9, 0, tzinfo=KST) if mkt == '한국' else dt.datetime(y, m, dd, 9, 30, tzinfo=NY).astimezone(KST)


def md(d): return f'{int(d[5:7])}/{int(d[8:10])}({WD[pd.Timestamp(d).weekday()]})'


def ranges(df, iv=None, X=None, x_next=None, night=None, night_next=np.nan, open_mode=False, open_next=np.nan, p_dist=False, bt=BT):
    """df: 날짜 색인, o·h·l·c. 돌려줌: 과거 검증 대상일(마지막 bt일 — 화면은 BT=250, 내보내기 전용 긴 창은 2023-01-02부터) + 다음 거래일('NEXT')의 예상 고점·저점.
    변동성 = sqrt(직전 10거래일 평균 고저 폭 × 내재변동성(VIX·VKOSPI)÷√252)  ← 2026-12-01 검증에서 종가 등락 표준편차보다 오차가 작았음
    중심   = 시초가 갭 회귀. X(간밤 미국 장 지표 여러 개)로 맞추고, 야간선물 값이 있는 날은 야간선물 하나로 맞춘 값을 쓴다(검증에서 오차가 가장 작았음)."""
    df = df[(df['c'] > 0)].copy()
    bad = ~((df['h'] > 0) & (df['l'] > 0) & (df['h'] >= df['l']))
    df.loc[bad, ['h', 'l']] = np.nan
    c = df['c'].to_numpy(float); pc = np.r_[np.nan, c[:-1]]; h = df['h'].to_numpy(float); l = df['l'].to_numpy(float)
    rh = 100 * (h / pc - 1); rl = 100 * (l / pc - 1); rg = 100 * (h - l) / pc; rc = 100 * (c / pc - 1)
    o = df['o'].to_numpy(float) if 'o' in df else np.full(len(df), np.nan); go = 100 * (np.where(o > 0, o, np.nan) / pc - 1); go[np.abs(go) >= 15] = np.nan
    r10 = pd.Series(rg).rolling(10, min_periods=7).mean()
    if iv is not None:
        ivd = iv.reindex(df.index).ffill(limit=3) / np.sqrt(252)
        sig = np.sqrt(r10.shift(1).to_numpy() * ivd.shift(1).to_numpy(float)); sig_next = float(np.sqrt(r10.iloc[-1] * ivd.iloc[-1]))
    else: sig = r10.shift(1).to_numpy(); sig_next = float(r10.iloc[-1])
    n = len(df); idx = df.index.to_numpy(); out = []
    Xs = None if X is None else np.nan_to_num(X.reindex(df.index).to_numpy(float)); nt = None if night is None else night.reindex(df.index).to_numpy(float)
    xs0 = np.full(n, np.nan) if X is None else X.reindex(df.index).iloc[:, 0].to_numpy(float)
    for j in list(range(max(WQ + 30, n - bt - CAL), n)) + [n]:
        lo = max(1, j - WB); w0 = max(1, j - WQ); base = c[j - 1] if j < n else c[-1]; s_j = sig[j] if j < n else sig_next
        cen_h = np.zeros(j - w0); cen = 0.0; kind = ''; p_up = np.nan; p_n = 0
        if open_mode:   # 개장 직후: 중심 = 실제 시초가 갭. 고점·저점은 '시가에서 얼마나 더 갔나', 방향은 '시가에서 종가까지'의 과거 분포로
            cen = go[j] if j < n else (100 * (open_next / base - 1) if np.isfinite(open_next) and np.isfinite(base) else np.nan)
            if not np.isfinite(cen): continue
            cen_h = go[w0:j]; kind = '시가'; zc = (rc[w0:j] - cen_h) / sig[w0:j]; zc = zc[np.isfinite(zc)]
            if len(zc) >= 150 and np.isfinite(s_j): p_up = float(100 * np.mean(zc > -cen / s_j))
        else:
            g = np.isfinite(go[lo:j])
            if Xs is not None and g.sum() >= 200:
                bm = np.linalg.lstsq(np.column_stack([np.ones(g.sum()), Xs[lo:j][g]]), go[lo:j][g], rcond=None)[0]
                cen_h = bm[0] + Xs[w0:j] @ bm[1:]; xj = Xs[j] if j < n else np.nan_to_num(np.asarray(x_next, float)); cen = float(bm[0] + xj @ bm[1:]); kind = '간밤 미국 장'
            if nt is not None:
                gn = np.isfinite(go[lo:j]) & np.isfinite(nt[lo:j]); nj = nt[j] if j < n else night_next
                if gn.sum() >= 120:
                    bn = np.polyfit(nt[lo:j][gn], go[lo:j][gn], 1); cen_h = np.where(np.isfinite(nt[w0:j]), bn[1] + bn[0] * nt[w0:j], cen_h)
                    if np.isfinite(nj): cen = float(bn[1] + bn[0] * nj); kind = '야간선물'
        zh = (rh[w0:j] - cen_h) / sig[w0:j]; zl = (rl[w0:j] - cen_h) / sig[w0:j]
        if kind == '야간선물' and (np.isfinite(nt[w0:j]) & np.isfinite(zh)).sum() >= 150: zh = zh[np.isfinite(nt[w0:j])]; zl = zl[np.isfinite(nt[w0:j])]   # 야간선물로 중심을 잡은 날끼리만 견준다
        if np.isfinite(zh).sum() < 150 or not np.isfinite(s_j) or not np.isfinite(base): continue
        if p_dist and not open_mode:   # 방향: 중심을 옮긴 뒤 '종가가 기준가 위에 있을' 과거 비율
            zc = (rc[w0:j] - cen_h) / sig[w0:j]
            if kind == '야간선물' and (np.isfinite(nt[w0:j]) & np.isfinite(zc)).sum() >= 150: zc = zc[np.isfinite(nt[w0:j])]
            zc = zc[np.isfinite(zc)]; p_up = float(100 * np.mean(zc > -cen / s_j)) if len(zc) >= 150 else np.nan; p_n = len(zc)
        qh = np.nanquantile(zh[np.isfinite(zh)], QS); ql = np.nanquantile(zl[np.isfinite(zl)], QS)
        P = lambda q: base * (1 + (cen + s_j * q) / 100)
        out.append(dict(target='NEXT' if j == n else idx[j], base_date=idx[j - 1] if j < n else idx[-1], base_close=base, pred_h=P(qh[1]), h_lo=P(qh[0]), h_hi=P(qh[2]),
                        pred_l=P(ql[1]), l_lo=P(ql[0]), l_hi=P(ql[2]), _ah=(h[j] if j < n else np.nan), _al=(l[j] if j < n else np.nan), x_us=(xs0[j] if j < n else (np.nan if x_next is None else float(np.asarray(x_next, float)[0]))), sig=s_j, cen_kind=kind, p_open=p_up, p_n=p_n, open_px=base * (1 + cen / 100) if open_mode else np.nan))
    # 범위 보정: 직전 CAL(250)거래일에 실제 값이 범위를 벗어난 정도를 보고, 80% 가 들어오도록 범위를 넓히거나 좁힌다(그날 전 자료만)
    R = pd.DataFrame(out)
    if not len(R): return R, df
    for k in ('h', 'l'):
        lo_, hi_, a_ = R[f'{k}_lo'].to_numpy(float), R[f'{k}_hi'].to_numpy(float), R[f'_a{k}'].to_numpy(float); hw = (hi_ - lo_) / 2; sc = np.maximum(lo_ - a_, a_ - hi_) / hw
        nl, nh = lo_.copy(), hi_.copy()
        for i in range(len(R)):
            p_ = sc[max(0, i - CAL):i]; p_ = p_[np.isfinite(p_)]
            if len(p_) < 100: continue
            d = float(np.quantile(p_, 0.8)) * hw[i]; nl[i] = min(lo_[i] - d, R[f'pred_{k}'].iloc[i]); nh[i] = max(hi_[i] + d, R[f'pred_{k}'].iloc[i])
        R[f'{k}_lo'] = nl; R[f'{k}_hi'] = nh
    R = R.drop(columns=['_ah', '_al']); keep = R['target'].isin(set(idx[-bt:])) | (R['target'] == 'NEXT')
    return R[keep].reset_index(drop=True), df


def grade(r, act):
    """예측 한 줄 + 그날 실제(o·h·l·c, 전일 종가) → 채점."""
    g = dict(act_h=np.nan, act_l=np.nan, act_c=np.nan, act_ret=np.nan, dir_pred='', dir_hit='', h_err=np.nan, h_err_pct=np.nan, h_hit='', l_err=np.nan, l_err_pct=np.nan, l_hit='')
    if r.get('p_up') is not None and np.isfinite(r.get('p_up', np.nan)): g['dir_pred'] = '상승' if r['p_up'] >= 50 else '하락'
    if act is None: return g
    base = r['base_close']; g['act_c'] = act['c']; g['act_ret'] = 100 * (act['c'] / base - 1)
    if g['dir_pred'] and g['act_ret'] != 0: g['dir_hit'] = '맞음' if (g['act_ret'] > 0) == (g['dir_pred'] == '상승') else '틀림'
    for k, a in (('h', act['h']), ('l', act['l'])):
        if not (np.isfinite(a) and a > 0) or not np.isfinite(r[f'pred_{k}']): continue
        g[f'act_{k}'] = a; g[f'{k}_err'] = a - r[f'pred_{k}']; g[f'{k}_err_pct'] = 100 * (a - r[f'pred_{k}']) / base
        g[f'{k}_hit'] = '맞음' if r[f'{k}_lo'] <= a <= r[f'{k}_hi'] else '틀림'
    return g


# 2026-12-11 기록 보강(대화 — 판별 용도·성적 평가): 성적표가 메모리에서만 쓰던 코스피200 '과거 검증' 행(걷기 전진 방향 확률 · 예상 고가·저가와 범위 · 실제)을
# 파일로 남긴다 — 예측 검증단이 '통합 결론에 선물옵션 모형 판 더하기'(J-1211-C1)·'예상 저점 치우침 보정'(J-1211-C2)을 같은 자료로 시험할 수 있게.
# 화면·확률·카톡은 바뀌지 않는다(읽기 전용 사본). 실패해도 성적표 계산은 그대로 끝난다. 내용이 같으면 쓰지 않는다.
BT_KEYS, BT_N = ('k200e', 'k200n', 'k200', 'k200o'), 500
# 2026-12-14 업그레이드 요청 U-1211-19(사용자 승인 12-13 16:58): 통합 결론의 정직한 시험 구간(2023~)을 덮도록 내보내기만 긴 창으로 따로 계산한다.
# 같은 ranges()·같은 범위 보정(CAL=250)·같은 방향 확률 규칙 — 판마다 날짜별 값은 짧은 창과 같고 앞쪽 날만 더 생긴다. 화면 통계(최근 20·60·250거래일)는 짧은 창 그대로.
BT_FROM = '2023-01-02'


def bt_p(R, pmap, use_dist, mix):
    """ranges() 결과 → 과거 검증 행(방향 확률 p_up 포함). 장 전 시점은 걷기 전진 모형 값, 개장 직후·분포 방식은 p_open, 아침(mix)은 야간선물 있는 날만 분포 방식."""
    bt = R[R['target'] != 'NEXT'].copy(); pmod = [100 * pmap[b] if b in pmap and np.isfinite(pmap[b]) else np.nan for b in bt['base_date']]
    bt['p_up'] = bt['p_open'] if use_dist else pmod
    if mix:
        nk = (bt['cen_kind'] == '야간선물') & bt['p_open'].notna(); bt['p_up'] = np.where(nk, bt['p_open'], pmod); bt['p_model'] = pmod
    return bt
BT_COLS = ['tkey', 'base_date', 'target', 'base_close', 'p_up', 'pred_h', 'h_lo', 'h_hi', 'pred_l', 'l_lo', 'l_hi', 'act_h', 'act_l', 'act_c']


def export_bt(rows, path):
    try:
        if not rows: return
        df = pd.DataFrame([{k: r.get(k) for k in BT_COLS} for r in rows])
        for k in BT_COLS[3:]: df[k] = pd.to_numeric(df[k], errors='coerce').round(4)
        new = df.to_csv(index=False)
        if os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                if f.read() == new: return
        with open(path, 'w', encoding='utf-8') as f: f.write(new)
        print(f'과거 검증 행 내보냄: {os.path.basename(path)} {len(df)}줄')
    except Exception as e:   # 기록 보강이 성적표를 멈추게 하지 않는다
        print('과거 검증 행 내보내기 실패(성적표는 그대로):', type(e).__name__, e)


# 2026-12-30 업그레이드 요청 U-1230-3(예측 검증단 J-1227-J1 — 관찰 · 유망): 코스피200 개장 직후 판(k200o)의 고점·저점 '새 범위'를 그림자 값으로만 적는다.
# 09:05 까지 본 고가·저가를 한쪽 끝으로 쓰고, 반대쪽 끝은 검증단이 맞춘 a 로 넓히거나 좁힌다. 화면·판의 범위·확률·pred_log.csv 는 그대로다. 채점은 judge/daily.py 가 한다.
SA_COLS = ['target', 'made_kst', 'base_close', 'seen_h', 'seen_l', 'seen_built', 'a_h', 'a_l', 'h_lo', 'h_mid', 'h_hi', 'l_lo', 'l_mid', 'l_hi']


def log_seen(nr, post, audit, path):
    """nr: k200o 판 한 줄(범위 보정까지 끝난 값), post: docs/reach/data/post.json, audit: docs/judge/data/audit.json. 값이 하나라도 없으면 적지 않는다(추정으로 채우지 않음). 같은 대상일은 처음 값 한 줄만."""
    try:
        tgt = nr['target']
        if str(post.get('for_date', '')) != tgt or not (post.get('ref_price') or {}).get('S_o'): print(f'개장 직후 새 범위(그림자): {tgt} 본 값 없음 — 적지 않음'); return
        ob = post.get('observed') or {}; rw = (audit.get('fo_open_seen_aci') or {}).get('rows') or {}
        num = lambda v: float(v) if v is not None else np.nan
        sh, sl = num(ob.get('현물 고가(지금까지)')), num(ob.get('현물 저가(지금까지)')); ah, al = (num((rw.get(k) or {}).get('a_last')) for k in ('h', 'l'))
        base, ph, hh, pl, ll = (num(nr.get(k)) for k in ('base_close', 'pred_h', 'h_hi', 'pred_l', 'l_lo')); built = str(post.get('built') or '')
        if not np.isfinite([sh, sl, ah, al, base, ph, hh, pl, ll]).all() or min(sh, sl) <= 0 or not built: print(f'개장 직후 새 범위(그림자): {tgt} 빠진 값이 있어 적지 않음'); return
        old = pd.read_csv(path, dtype=str) if os.path.exists(path) else pd.DataFrame(columns=SA_COLS)
        if (old['target'] == tgt).any(): return
        ah, al = min(max(ah, 0.01), 0.98), min(max(al, 0.01), 0.98); z = NormalDist().inv_cdf; k = lambda a: z(1 - a / 2) / z(0.9)
        r = dict(target=tgt, made_kst=nr['made_kst'], base_close=base, seen_h=sh, seen_l=sl, seen_built=built, a_h=ah, a_l=al,
                 h_lo=sh, h_mid=max(ph, sh), h_hi=max(ph + k(ah) * (hh - ph), sh), l_lo=min(pl - k(al) * (pl - ll), sl), l_mid=min(pl, sl), l_hi=sl)
        row = pd.DataFrame([{c: str(round(r[c], 4)) if isinstance(r[c], float) else r[c] for c in SA_COLS}])
        pd.concat([old, row], ignore_index=True)[SA_COLS].to_csv(path, index=False)
        print(f"개장 직후 새 범위(그림자) 적음: {tgt} 고점 {r['h_lo']:.2f} ~ {r['h_hi']:.2f} · 저점 {r['l_lo']:.2f} ~ {r['l_hi']:.2f}")
    except Exception as e:   # 그림자 기록이 판 계산을 멈추게 하지 않는다
        print('개장 직후 새 범위(그림자) 적기 실패(판은 그대로):', type(e).__name__, e)


def stats(rows, tname, period, pid):
    rows = list(rows); d = [r for r in rows if r['dir_hit']]; k = sum(r['dir_hit'] == '맞음' for r in d); lo, hi = wilson(k, len(d))
    up = [r for r in rows if np.isfinite(r['act_ret']) and r['act_ret'] != 0]
    s = dict(id=pid, tname=tname, period=period, n=len(rows), dir_n=len(d), dir_k=k, dir_acc=100 * k / len(d) if d else None, dir_lo=lo, dir_hi=hi,
             base_acc=100 * np.mean([r['act_ret'] > 0 for r in up]) if up else None, avg_p=float(np.mean([r['p_up'] for r in d])) if d else None)
    for key in ('h', 'l'):
        e = [r for r in rows if r[f'{key}_hit']]; kk = sum(r[f'{key}_hit'] == '맞음' for r in e); a, b = wilson(kk, len(e))
        s.update({f'{key}_n': len(e), f'{key}_cov': 100 * kk / len(e) if e else None, f'{key}_cov_lo': a, f'{key}_cov_hi': b,
                  f'{key}_mae': float(np.mean([abs(r[f'{key}_err_pct']) for r in e])) if e else None, f'{key}_bias': float(np.mean([r[f'{key}_err_pct'] for r in e])) if e else None})
    ci = lambda a, b: '' if not np.isfinite(a) else f'{a:.1f} ~ {b:.1f}%'
    s['dir_ci'] = ci(lo, hi); s['h_ci'] = ci(s['h_cov_lo'], s['h_cov_hi']); s['l_ci'] = ci(s['l_cov_lo'], s['l_cov_hi'])
    both = [r for r in rows if r['h_hit'] and r['l_hit']]
    s['both_cov'] = 100 * np.mean([r['h_hit'] == '맞음' and r['l_hit'] == '맞음' for r in both]) if both else None
    return s


def run(T, frames, paths, prob, krhol, log_path, now=None, meta=None):
    """frames: {tkey: (ohlc DataFrame[o,h,l,c], x Series 또는 None, x_next)}, paths: {tkey: {'dates','p'}}, prob: tables.json 의 prob 줄."""
    now = now or dt.datetime.now(KST); meta = meta or {}
    P1 = {r['tkey']: r for r in prob if r['h'] == 1}
    log = pd.read_csv(log_path, dtype={'target': str, 'base_date': str}) if os.path.exists(log_path) else pd.DataFrame(columns=LOGCOLS)
    nxt, recent, st = [], [], []
    BT_ROWS = []   # 2026-12-11 코스피200 과거 검증 행 내보내기(아래 export_bt) — 전역 상수 BT(과거 검증 일수 250)와 다른 이름
    for tkey, tname, mkt, stage, when in TARGETS:
        if tkey not in frames: continue
        is_open = bool(frames[tkey].get('open_mode')); use_dist = is_open or bool(frames[tkey].get('p_dist')); mix = False
        R, df = ranges(**frames[tkey])
        if not len(R): continue
        act = {d: dict(h=r.h, l=r.l, c=r.c) for d, r in df.iterrows()}
        # 과거 검증: 방향 확률 — 장 전 시점은 걷기 전진 모형 값(기준일 p → 다음 거래일), 개장 직후는 시가 기준 분포 값
        pth = paths.get(tkey); pmap = dict(zip(pth['dates'], pth['p'])) if pth else {}
        mix = tkey == 'k200' and bool(frames[tkey].get('p_dist'))   # 아침 예측의 방향: 야간선물 끝 값이 있는 날은 야간선물 분포 방식, 없는 날은 모형(2026-12-03 검증: 241일 72.6% 대 66.0%)
        use_dist0 = use_dist; bt = bt_p(R, pmap, use_dist, mix)
        if mix:
            use_dist = False; nk = (bt['cen_kind'] == '야간선물') & bt['p_open'].notna()
            g = bt[nk & bt['p_model'].notna()].copy(); g['ret'] = [100 * (act[t]['c'] / b - 1) if t in act else np.nan for t, b in zip(g['target'], g['base_close'])]; g = g[g['ret'].notna() & (g['ret'] != 0)]
            if len(g): T['_k200_night'] = dict(n=int(len(g)), acc=float(100 * ((g['p_open'] >= 50) == (g['ret'] > 0)).mean()), acc_model=float(100 * ((g['p_model'] >= 50) == (g['ret'] > 0)).mean()), base=float(100 * (g['ret'] > 0).mean()), frm=str(g['target'].iloc[0]))
        tgt = next_day(df.index[-1], mkt, krhol); p1 = P1.get(tkey, {}); opened = now >= open_at(tgt, mkt)
        NR = R[R['target'] == 'NEXT']
        base_nx = dict(id=tkey, mkt=mkt, tname=tname, stage=stage, when=when, target=tgt, target_md=md(tgt), base_date=df.index[-1], base_md=md(df.index[-1]))
        if not len(NR):   # 개장 직후 시점: 아직 시가가 없음
            nxt.append(dict(base_nx, base_close=float(df['c'].iloc[-1]), p_up=None, dir_pred='', pred_h=None, pred_l=None, h_band='', l_band='', state=f'{when} 계산 대기', note='시가가 들어온 뒤 계산'))
        else:
            nr = NR.iloc[0].to_dict()
            by_night = mix and nr.get('cen_kind') == '야간선물' and np.isfinite(nr['p_open'])
            if by_night: T['_k200_night_now'] = dict(p=float(nr['p_open']), n=int(nr['p_n']), model=p1.get('up'))
            nr.update(target=tgt, p_up=nr['p_open'] if (use_dist or by_night) else p1.get('up', np.nan), tkey=tkey, made_kst=now.strftime('%Y-%m-%d %H:%M'))
            wait = tkey == 'k200' and not np.isfinite(nr['x_us'])   # 아침 예측은 간밤 미국 장이 끝나야 낸다
            nh = meta.get('night_hour'); frozen = tkey == 'k200n' and (meta.get('us_in') or not nh)   # 야간 갱신: 야간장 21시부터, 미국 장이 끝나기 전까지만 고친다
            note = ''
            if tkey == 'k200': note = '06:37 계산 대기' if wait else ('간밤 미국 장 + 야간선물 반영' if nr.get('cen_kind') == '야간선물' else '간밤 미국 장 반영(야간선물 값은 아직 없음)')
            if tkey == 'k200e': note = '야간선물 20시 값 반영(미국 장 결과는 모름)' if nr.get('cen_kind') == '야간선물' else '미국 장 결과 없이 낸 예측 — 야간선물 20시 값은 20:17 계산 때 반영'
            if tkey == 'k200n': note = f"야간선물 {meta.get('night_t', '')} 값 {meta.get('night_v', float('nan')):+.2f}% 반영(미국 장 마감 전)" if nh else '야간장 21시 뒤 첫 계산(22:36) 대기'
            if is_open: note = f"시가 {nr['open_px']:,.2f} 반영"
            if wait:
                for k_ in ('p_up', 'pred_h', 'h_lo', 'h_hi', 'pred_l', 'l_lo', 'l_hi'): nr[k_] = np.nan
            nr['note'] = note
            has = ((log['tkey'] == tkey) & (log['target'] == tgt)).any()
            if is_open:   # 개장 직후 값은 처음 한 번만 적는다(그 뒤 계산은 같은 시가를 쓰므로 값이 같다)
                do = opened and not has and now < open_at(tgt, mkt) + dt.timedelta(hours=6)
            else: do = not opened and not wait and not frozen
            if do:
                log = log[~((log['tkey'] == tkey) & (log['target'] == tgt))]
                log = pd.concat([log, pd.DataFrame([{k: nr.get(k) for k in LOGCOLS}])], ignore_index=True); has = True
                if is_open and tkey == 'k200o': log_seen(nr, meta.get('post') or {}, meta.get('audit') or {}, os.path.join(os.path.dirname(log_path), 'k200o_sa.csv'))   # 그림자 값(U-1230-3)
            if not do and has and not is_open:   # 더는 고치지 않는 시점: 적어 둔 값을 그대로 보여 준다
                lr = log[(log['tkey'] == tkey) & (log['target'] == tgt)].iloc[-1]
                for k_ in ('p_up', 'pred_h', 'h_lo', 'h_hi', 'pred_l', 'l_lo', 'l_hi'): nr[k_] = float(lr[k_]) if pd.notna(lr[k_]) else np.nan
                nr['made_kst'] = str(lr['made_kst']); note = str(lr['note']) if pd.notna(lr['note']) else note; wait = False
            elif frozen and not has: wait = True; note = '이번 야간장 기록 없음 — 다음 야간장 22:36 계산부터'
            if wait and tkey == 'k200n':
                for k_ in ('p_up', 'pred_h', 'h_lo', 'h_hi', 'pred_l', 'l_lo', 'l_hi'): nr[k_] = np.nan
            state = f'{when} 계산 대기' if wait else ('기록됨' if is_open and has else '기록 안 됨(장 마감 뒤 계산)' if is_open else '장 시작 — 기록 고정' if opened else '장 전(기록 중)')
            fin = lambda v: None if not np.isfinite(v) else float(v)
            nxt.append(dict(base_nx, base_close=nr['base_close'], p_up=fin(nr['p_up']), dir_pred=('상승' if nr['p_up'] >= 50 else '하락') if np.isfinite(nr['p_up']) else '', p_kind=p1.get('kind', ''),
                            pred_h=fin(nr['pred_h']), pred_l=fin(nr['pred_l']), h_band='' if wait else f"{nr['h_lo']:,.2f} ~ {nr['h_hi']:,.2f}", l_band='' if wait else f"{nr['l_lo']:,.2f} ~ {nr['l_hi']:,.2f}",
                            x_us=fin(nr['x_us']), made=nr['made_kst'], state=state, note=note))
        # 채점
        live = log[log['tkey'] == tkey]
        L = []
        for _, r in live.iterrows():
            r = r.to_dict()
            for k in ('base_close', 'p_up', 'pred_h', 'h_lo', 'h_hi', 'pred_l', 'l_lo', 'l_hi'): r[k] = float(r[k]) if pd.notna(r[k]) else np.nan
            L.append({**r, **grade(r, act.get(r['target'])), 'src': '실시간 기록'})
        B = [{**r, **grade(r, act.get(r['target'])), 'src': '과거 검증'} for r in bt.to_dict('records')]
        if tkey in BT_KEYS:   # 내보내기 전용 긴 창(U-1211-19) — 실패하면 짧은 창 행을 그대로 내보낸다
            BL = B[-BT_N:]
            try:
                nl = int((df.index >= BT_FROM).sum())
                if nl > BT:
                    RL, _ = ranges(**frames[tkey], bt=nl)
                    BL = [{**r, **grade(r, act.get(r['target']))} for r in bt_p(RL, pmap, use_dist0, mix).to_dict('records') if str(r['target']) >= BT_FROM]
            except Exception as e: print('과거 검증 긴 창 계산 실패(짧은 창으로 내보냄):', tkey, type(e).__name__, e)
            BT_ROWS.extend(dict(r, tkey=tkey) for r in BL)
        livedone = {r['target']: r for r in L if np.isfinite(r['act_c'])}
        merged = {r['target']: r for r in B}; merged.update(livedone)
        days = sorted(d for d in merged if np.isfinite(merged[d]['act_c']))[-7:]
        for d in reversed(days):
            r = merged[d]
            recent.append(dict(id=f'{tkey}_{d}', mkt=mkt, tname=tname, stage=stage, when=when, date=d, date_md=md(d), src=r['src'], base_close=r['base_close'], p_up=r['p_up'], dir_pred=r['dir_pred'], act_ret=r['act_ret'], dir_hit=r['dir_hit'],
                               pred_h=r['pred_h'], h_band=f"{r['h_lo']:,.2f} ~ {r['h_hi']:,.2f}", act_h=r['act_h'], h_err=r['h_err'], h_err_pct=r['h_err_pct'], h_hit=r['h_hit'],
                               pred_l=r['pred_l'], l_band=f"{r['l_lo']:,.2f} ~ {r['l_hi']:,.2f}", act_l=r['act_l'], l_err=r['l_err'], l_err_pct=r['l_err_pct'], l_hit=r['l_hit']))
        Bd = [r for r in B if np.isfinite(r['act_c'])]
        for nd, lab in ((20, '최근 20거래일'), (60, '최근 60거래일'), (250, '최근 250거래일')):
            st.append(stats(Bd[-nd:], tname, f'{lab} · 과거 검증', f'{tkey}_b{nd}'))
        Ld = [r for r in L if np.isfinite(r['act_c'])]
        st.append(stats(Ld, tname, '실시간 기록 전체' + (f' ({md(Ld[0]["target"])}~)' if Ld else ' (아직 채점된 날 없음)'), f'{tkey}_live'))
    log = log.sort_values(['target', 'tkey']).reset_index(drop=True)
    for k in LOGCOLS[4:13]: log[k] = pd.to_numeric(log[k], errors='coerce').round(4)
    log.to_csv(log_path, index=False)
    export_bt(BT_ROWS, os.path.join(os.path.dirname(log_path), 'backtest_k200.csv'))
    T['score_next'] = nxt; T['score_recent'] = recent; T['score_stats'] = st
    first = log['target'].min() if len(log) else ''
    T['score_meta'] = [dict(id='meta', live_from=first, live_n=int(len(log)), made=now.strftime('%Y-%m-%d %H:%M KST'),
                            rule=f'예상 고점·저점 = 기준일 종가 × (1 + 중심 + 변동성 × 직전 {WQ}거래일 분위수), 변동성 = sqrt(직전 10거래일 평균 고저 폭 × 내재변동성), 80% 범위 = 10~90% 분위수')]

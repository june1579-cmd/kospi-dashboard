# -*- coding: utf-8 -*-
"""예측 성적표 — 대시보드가 낸 '다음 거래일' 예측을 실제 값과 견줘 매일 채점한다(build.py 가 부른다).

예측 세 가지(지수마다: S&P500·나스닥100·코스피200)
  · 방향: 1번 구역 '다음 1거래일' 상승 확률(모형이 검증을 통과하면 모형 값, 못 하면 기준선). 50% 이상이면 '상승' 예상
  · 예상 고점·저점: 기준일 종가 × (1 + 중심 + 변동성 × 분위수)
      변동성 = 직전 20거래일 종가 등락의 표준편차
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
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

KST = ZoneInfo('Asia/Seoul'); NY = ZoneInfo('America/New_York')
US_HOL = {'2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07', '2026-11-26', '2026-12-25',
          '2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26', '2027-05-31', '2027-06-18', '2027-07-05', '2027-09-06', '2027-11-25', '2027-12-24'}
TARGETS = (('spx', 'S&P500', '미국'), ('ndx', '나스닥100', '미국'), ('k200e', '코스피200(전날 저녁)', '한국'), ('k200', '코스피200(아침)', '한국'))
WQ, WB, WV, BT = 500, 1000, 20, 250            # 분위수 창 · 갭 회귀 창 · 변동성 창 · 과거 검증 일수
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


def ranges(df, x=None, x_next=np.nan):
    """df: 날짜 색인, o·h·l·c. 돌려줌: 과거 검증 대상일(마지막 BT일) + 다음 거래일('NEXT')의 예상 고점·저점."""
    df = df[(df['c'] > 0)].copy()
    bad = ~((df['h'] > 0) & (df['l'] > 0) & (df['h'] >= df['l']))
    df.loc[bad, ['h', 'l']] = np.nan
    c = df['c'].to_numpy(float); pc = np.r_[np.nan, c[:-1]]
    rh = 100 * (df['h'].to_numpy(float) / pc - 1); rl = 100 * (df['l'].to_numpy(float) / pc - 1); rc = 100 * (c / pc - 1)
    o = df['o'].to_numpy(float) if 'o' in df else np.full(len(df), np.nan); go = 100 * (np.where(o > 0, o, np.nan) / pc - 1)
    sig = pd.Series(rc).rolling(WV, min_periods=15).std().shift(1).to_numpy()        # 그날 전까지의 변동성
    xs = np.full(len(df), np.nan) if x is None else x.reindex(df.index).to_numpy(float)
    idx = df.index.to_numpy(); n = len(df); out = []
    for j in list(range(max(WQ + WV + 2, n - BT), n)) + [n]:
        if j < n: base, s_j, x_j = c[j - 1], sig[j], xs[j]
        else: base, s_j, x_j = c[-1], float(np.nanstd(rc[-WV:], ddof=1)), (np.nan if x is None else x_next)
        a = b = 0.0
        if x is not None:
            lo = max(1, j - WB); g = ~np.isnan(xs[lo:j]) & ~np.isnan(go[lo:j]) & (np.abs(go[lo:j]) < 15)
            if g.sum() >= 200: b, a = np.polyfit(xs[lo:j][g], go[lo:j][g], 1)
        cen_hist = a + b * np.nan_to_num(xs[max(1, j - WQ):j], nan=0.0) if x is not None else 0.0
        sh = sig[max(1, j - WQ):j]
        zh = (rh[max(1, j - WQ):j] - cen_hist) / sh; zl = (rl[max(1, j - WQ):j] - cen_hist) / sh
        if np.isfinite(zh).sum() < 200 or not np.isfinite(s_j) or not np.isfinite(base): continue
        qh = np.nanquantile(zh[np.isfinite(zh)], QS); ql = np.nanquantile(zl[np.isfinite(zl)], QS)
        cen = a + b * (x_j if np.isfinite(x_j) else 0.0)
        P = lambda q: base * (1 + (cen + s_j * q) / 100)
        out.append(dict(target='NEXT' if j == n else idx[j], base_date=idx[j - 1] if j < n else idx[-1], base_close=base, pred_h=P(qh[1]), h_lo=P(qh[0]), h_hi=P(qh[2]),
                        pred_l=P(ql[1]), l_lo=P(ql[0]), l_hi=P(ql[2]), x_us=x_j if x is not None else np.nan, sig=s_j))
    return pd.DataFrame(out), df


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


def stats(rows, tname, period, pid):
    d = [r for r in rows if r['dir_hit']]; k = sum(r['dir_hit'] == '맞음' for r in d); lo, hi = wilson(k, len(d))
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


def run(T, frames, paths, prob, krhol, log_path, now=None):
    """frames: {tkey: (ohlc DataFrame[o,h,l,c], x Series 또는 None, x_next)}, paths: {tkey: {'dates','p'}}, prob: tables.json 의 prob 줄."""
    now = now or dt.datetime.now(KST)
    P1 = {r['tkey']: r for r in prob if r['h'] == 1}
    log = pd.read_csv(log_path, dtype={'target': str, 'base_date': str}) if os.path.exists(log_path) else pd.DataFrame(columns=LOGCOLS)
    nxt, recent, st = [], [], []
    for tkey, tname, mkt in TARGETS:
        if tkey not in frames: continue
        ohlc, x, x_next = frames[tkey]
        R, df = ranges(ohlc, x, x_next)
        if not len(R): continue
        act = {d: dict(h=r.h, l=r.l, c=r.c) for d, r in df.iterrows()}
        # 과거 검증: 방향 확률(걷기 전진) — 예측일(기준일) p → 다음 거래일
        pth = paths.get(tkey); pmap = dict(zip(pth['dates'], pth['p'])) if pth else {}
        bt = R[R['target'] != 'NEXT'].copy(); bt['p_up'] = [100 * pmap[b] if b in pmap and np.isfinite(pmap[b]) else np.nan for b in bt['base_date']]
        # 다음 거래일 예측 → 실시간 기록(장 열리기 전에만 덮어씀)
        nr = R[R['target'] == 'NEXT'].iloc[0].to_dict(); tgt = next_day(nr['base_date'], mkt, krhol); p1 = P1.get(tkey, {})
        nr.update(target=tgt, p_up=p1.get('up', np.nan), tkey=tkey, made_kst=now.strftime('%Y-%m-%d %H:%M'))
        note = ''
        wait = tkey == 'k200' and not np.isfinite(nr['x_us'])   # 아침 예측은 간밤 미국 장이 끝나야 낸다
        if tkey == 'k200': note = '아침 06:37 계산 때 나옴' if wait else '간밤 미국 장 반영'
        if tkey == 'k200e': note = '미국 장 결과 없이 낸 예측'
        if wait:
            for k_ in ('p_up', 'pred_h', 'h_lo', 'h_hi', 'pred_l', 'l_lo', 'l_hi'): nr[k_] = np.nan
        nr['note'] = note
        opened = now >= open_at(tgt, mkt)
        if not opened and not wait:
            log = log[~((log['tkey'] == tkey) & (log['target'] == tgt))]
            log = pd.concat([log, pd.DataFrame([{k: nr.get(k) for k in LOGCOLS}])], ignore_index=True)
        nxt.append(dict(id=tkey, mkt=mkt, tname=tname, target=tgt, target_md=md(tgt), base_date=nr['base_date'], base_md=md(nr['base_date']), base_close=nr['base_close'], p_up=nr['p_up'],
                        dir_pred=('상승' if nr['p_up'] >= 50 else '하락') if np.isfinite(nr['p_up']) else '', p_kind=p1.get('kind', ''), pred_h=nr['pred_h'], h_lo=nr['h_lo'], h_hi=nr['h_hi'],
                        pred_l=nr['pred_l'], l_lo=nr['l_lo'], l_hi=nr['l_hi'], h_pct=100 * (nr['pred_h'] / nr['base_close'] - 1), l_pct=100 * (nr['pred_l'] / nr['base_close'] - 1),
                        h_band='' if wait else f"{nr['h_lo']:,.2f} ~ {nr['h_hi']:,.2f}", l_band='' if wait else f"{nr['l_lo']:,.2f} ~ {nr['l_hi']:,.2f}", x_us=nr['x_us'], made=nr['made_kst'], state='아침 계산 대기' if wait else '장 시작 — 기록 고정' if opened else '장 전(기록 중)', note=note))
        # 채점
        live = log[log['tkey'] == tkey]
        L = []
        for _, r in live.iterrows():
            r = r.to_dict()
            for k in ('base_close', 'p_up', 'pred_h', 'h_lo', 'h_hi', 'pred_l', 'l_lo', 'l_hi'): r[k] = float(r[k]) if pd.notna(r[k]) else np.nan
            L.append({**r, **grade(r, act.get(r['target'])), 'src': '실시간 기록'})
        B = [{**r, **grade(r, act.get(r['target'])), 'src': '과거 검증'} for r in bt.to_dict('records')]
        livedone = {r['target']: r for r in L if np.isfinite(r['act_c'])}
        merged = {r['target']: r for r in B}; merged.update(livedone)
        days = sorted(d for d in merged if np.isfinite(merged[d]['act_c']))[-7:]
        for d in reversed(days):
            r = merged[d]
            recent.append(dict(id=f'{tkey}_{d}', mkt=mkt, tname=tname, date=d, date_md=md(d), src=r['src'], base_close=r['base_close'], p_up=r['p_up'], dir_pred=r['dir_pred'], act_ret=r['act_ret'], dir_hit=r['dir_hit'],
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
    T['score_next'] = nxt; T['score_recent'] = recent; T['score_stats'] = st
    first = log['target'].min() if len(log) else ''
    T['score_meta'] = [dict(id='meta', live_from=first, live_n=int(len(log)), made=now.strftime('%Y-%m-%d %H:%M KST'),
                            rule=f'예상 고점·저점 = 기준일 종가 × (1 + 중심 + 직전 {WV}거래일 변동성 × 직전 {WQ}거래일 분위수), 80% 범위 = 10~90% 분위수')]

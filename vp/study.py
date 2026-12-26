#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""매물대 — 과거 매물대별 변동 분석 · 패턴 찾기 · 이론 만들기·검증 · 웹판 자료 (2026-12-09)

사용자 요청(2026-12-09): "매물대 코스피 선물 대형주 대시보드, 수치와 그래프로 표시하고 과거 매물대별로 생겼던 변동을 분석해서 패턴을 찾고
상승과 하락을 예측 분, 시, 일, 월, 분기. 각각 지수별 작용하는 패턴과 조합으로 이론을 만들어 검증"
정한 범위(같은 날 사용자 답): 대형주 = 시가총액 상위 10 · 매물대 = 거래량·거래대금·투자자별·옵션 벽 겹침
  · 예측 = 매물대 반응 확률 · 다음 매물대 도달 확률 · 다음 봉 방향 · 큰 변동 전 공통점 · 통과 기준 = 시간 단위별로 다르게(vp/rules.json, 잠금)

흐름
  1) 시간 단위마다(분·시·일·월·분기) 봉을 만들고, 봉마다 '그 봉 전까지의 자료만으로' 매물대를 만든다(미리 보기 없음).
  2) 봉마다 매물대 상태(가치영역 위·안·아래, POC 와의 거리, 두꺼운·얇은 매물대, 미터치 POC, 모양, 투자자 평단, 옵션 벽,
     다른 지수의 위치·대형주 폭, 위 시간 단위 매물대와 겹침)를 0/1 특징으로 적는다.
  3) 예측 네 갈래의 결과(다음 봉 방향, 다음 매물대 먼저 닿기, 매물대에 닿은 뒤 반응, 큰 변동)를 적는다.
  4) 미리 정한 이론(vp/theories.json, 11개 — 2026-12-13 U-1211-9)만 시간 단위 × 묶음 2개에서 시험해 등급을 매긴다(앞 60%·뒤 40%).
     (2026-12-09~12-13 에는 특징 하나·둘의 조합을 앞 60% 기간에서 골랐다 — 시험 2,826건·통과 0 → 다중 시험을 줄이려고 바꿈. search() 는 남겨 둠.)
     분·시 = 태양·그림자 판과 같은 비용 차감 기준, 일·월·분기 = 연구소 기준(35건·85%·앞뒤 각 12건 80%·반증).
  5) 지금 상태(현재 매물대·확률·켜진 이론)와 그림 자료를 docs/vp/data/vp.json 으로 낸다.
받지 못한 값은 비운다(추정으로 채우지 않음). 주문은 하지 않는다 — 계산만.
"""
import argparse, glob, json, math, os, sys, time
from datetime import datetime, timedelta, timezone
import warnings
import numpy as np
import pandas as pd
warnings.filterwarnings('ignore')

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
import engine as E
import invcost as IC

KST = timezone(timedelta(hours=9))
R = json.load(open(os.path.join(HERE, 'rules.json'), encoding='utf-8'))
PCFG = R['profile']; TF = R['timeframes']; EV = R['events']
# 2026-12-13 U-1211-9(사용자 승인): 미리 정한 이론만 시험 — 통과 기준(rules.json)은 그대로
PRE = json.load(open(os.path.join(HERE, 'theories.json'), encoding='utf-8'))
TFS = ['m1', 'h1', 'd1', 'mo', 'qt']
NOTES = []


def clean(o):
    """JSON 으로 쓸 수 있게: nan·inf → None, numpy 값 → 파이썬 값"""
    if isinstance(o, dict): return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [clean(v) for v in o]
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, (np.floating, float)):
        v = float(o); return v if math.isfinite(v) else None
    if isinstance(o, (np.bool_,)): return bool(o)
    if isinstance(o, np.ndarray): return clean(o.tolist())
    return o


def note(s):
    print(s, flush=True); NOTES.append(s)


def now():
    return datetime.now(KST)


# ═════════════════════════ 1. 자료 읽기
def rd(path, **kw):
    try: return pd.read_csv(path, **kw)
    except Exception as e:
        note(f'읽기 실패 {os.path.basename(path)} {type(e).__name__}'); return None


def load_daily(vd, U):
    D = {}
    k = rd(os.path.join(vd, 'daily', 'kospi.csv'))
    if k is not None and len(k): D['kospi'] = k[['date', 'o', 'h', 'l', 'c', 'v']].copy()
    for nm in ('fut', 'futn'):
        f = rd(os.path.join(vd, 'daily', f'{nm}.csv'), dtype={'cm': str})
        if f is None or not len(f): continue
        for c in ('o', 'h', 'l', 'c'): f[c] = f[c] + f['adj'].fillna(0)
        D[nm] = f[['date', 'o', 'h', 'l', 'c', 'v']].copy()
    for s in U['stocks']:
        f = rd(os.path.join(vd, 'daily', f"stk_{s['id']}.csv"))
        if f is not None and len(f) > 60: D[s['id']] = f[['date', 'o', 'h', 'l', 'c', 'v']].copy()
    for k2, f in D.items():
        f['date'] = f['date'].astype(str); f.sort_values('date', inplace=True); f.drop_duplicates('date', keep='last', inplace=True)
        f.reset_index(drop=True, inplace=True)
    return D


def load_minutes(vd, rb, D):
    """1분봉: 선물 주간·야간(reach-bars, 월물 이어 붙이기), 코스피(KODEX 200 → 그날 코스피 종가 눈금), 대형주(vp-data)"""
    M = {}
    try: adj = json.load(open(os.path.join(vd, 'daily', 'fut_adj.json'), encoding='utf-8')).get('adj_cm') or {}
    except Exception: adj = {}

    def rbread(sub):
        fs = sorted(glob.glob(os.path.join(rb, 'bars', sub, '*.csv.gz')))
        if not fs: return None
        x = pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in fs], ignore_index=True)
        x['time'] = x['time'].astype(str).str.zfill(6); x['date'] = x['date'].astype(str)
        return x.drop_duplicates(['date', 'time'], keep='last').sort_values(['date', 'time']).reset_index(drop=True)

    def cm(code):
        s = str(code or '')
        return f'202{s[3]}{s[4:6]}' if (len(s) >= 6 and s.startswith('A01') and s[3].isdigit()) else None

    for sub, nm in (('fut', 'fut'), ('n20', 'futn')):
        x = rbread(sub)
        if x is None: continue
        a = x['code'].map(lambda c: adj.get(cm(c) or '', 0.0)).astype(float)
        for c in ('o', 'h', 'l', 'c'): x[c] = x[c] + a
        M[nm] = x[['date', 'time', 'o', 'h', 'l', 'c', 'v']]
    x = rbread('etf')
    if x is not None and 'kospi' in D:
        kc = D['kospi'].set_index('date')['c']
        last = x.groupby('date')['c'].last()
        fac = (kc.reindex(last.index) / last).dropna()
        x = x[x['date'].isin(fac.index)].copy()
        f = x['date'].map(fac)
        for c in ('o', 'h', 'l', 'c'): x[c] = x[c] * f
        x = x[(x['time'] >= '090000') & (x['time'] <= '153000')]
        M['kospi'] = x[['date', 'time', 'o', 'h', 'l', 'c', 'v']].reset_index(drop=True)
    fs = sorted(glob.glob(os.path.join(vd, 'bars', 'stk', '*.csv.gz')))
    if fs:
        y = pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in fs], ignore_index=True)
        y['time'] = y['time'].astype(str).str.zfill(6); y['date'] = y['date'].astype(str)
        for code, g in y.groupby('code'):
            g = g.drop_duplicates(['date', 'time'], keep='last').sort_values(['date', 'time'])
            if g['date'].nunique() >= 3: M[code] = g[['date', 'time', 'o', 'h', 'l', 'c', 'v']].reset_index(drop=True)
    for k, x in M.items():
        for c in ('o', 'h', 'l', 'c', 'v'): x[c] = pd.to_numeric(x[c], errors='coerce')
        M[k] = x[(x['c'] > 0) & (x['h'] >= x['l'])].reset_index(drop=True)
    return M


def load_investors(vd, U, D):
    """날짜별 (가격, 외국인·기관·개인 순매수) — 코스피 억원 · 선물 계약 · 종목 주"""
    I = {}
    k = rd(os.path.join(vd, 'daily', 'inv_kospi.csv'))
    if k is not None: I['kospi'] = k
    f = rd(os.path.join(vd, 'daily', 'inv_fut.csv'))
    if f is not None: I['fut'] = f
    for s in U['stocks']:
        x = rd(os.path.join(vd, 'daily', f"inv_{s['id']}.csv"))
        if x is not None and len(x): I[s['id']] = x
    for k2, x in I.items():
        x['date'] = x['date'].astype(str)
        for c in ('frg', 'ins', 'ind'):
            if c not in x: x[c] = np.nan
            x[c] = pd.to_numeric(x[c], errors='coerce')
    return I


def load_walls(vd):
    w = rd(os.path.join(vd, 'daily', 'walls.csv'), dtype={'ym': str})
    if w is None: return None
    w['date'] = w['date'].astype(str)
    for c in ('cw', 'pw', 'cw_oi', 'pw_oi'): w[c] = pd.to_numeric(w[c], errors='coerce')
    return w.drop_duplicates('date', keep='last').set_index('date')


# ═════════════════════════ 2. 시간 단위 봉
SESS0 = {'fut': '084500', 'futn': '180000'}


def hour_bars(m, inst):
    t0 = SESS0.get(inst, '090000')
    hh = m['time'].str[:2].astype(int); mm = m['time'].str[2:4].astype(int)
    mins = hh * 60 + mm - (int(t0[:2]) * 60 + int(t0[2:4]))
    mins = mins.where(mins >= 0, mins + 24 * 60)
    b = (mins // 60).astype(int)
    g = m.assign(b=b).groupby(['date', 'b'], sort=True)
    out = g.agg(o=('o', 'first'), h=('h', 'max'), l=('l', 'min'), c=('c', 'last'), v=('v', 'sum'), time=('time', 'first')).reset_index()
    return out[['date', 'time', 'o', 'h', 'l', 'c', 'v']]


def period_bars(d, kind):
    dt = pd.to_datetime(d['date'])
    key = dt.dt.to_period('M' if kind == 'mo' else 'Q').astype(str)
    g = d.assign(p=key).groupby('p', sort=True)
    out = g.agg(date=('date', 'last'), o=('o', 'first'), h=('h', 'max'), l=('l', 'min'), c=('c', 'last'), v=('v', 'sum')).reset_index()
    return out, key


# ═════════════════════════ 3. 매물대(봉마다 그 전 자료로)
ZCOLS = ['poc', 'vah', 'val', 'tpoc', 'shape_p', 'shape_b', 'h0', 'h1', 'h2', 'h3', 'h4', 'l0', 'l1', 'l2', 'l3', 'vawid']


def zrow(z):
    if not z: return [np.nan] * len(ZCOLS)
    hv = (z['hvn'] + [np.nan] * 5)[:5]; lv = (z['lvn'] + [np.nan] * 4)[:4]
    return [z['poc'], z['vah'], z['val'], z.get('tpoc', np.nan), 1.0 if z['shape'] == 'P' else 0.0, 1.0 if z['shape'] == 'b' else 0.0] + hv + lv + [z['vah'] - z['val']]


def zones_intraday(m, sess_n, min_prev):
    """하루마다: 직전 sess_n 거래일 1분봉으로 만든 매물대(그날 고정) → {date: zone}"""
    days = sorted(m['date'].unique()); out = {}
    idx = {d: g for d, g in m.groupby('date')}
    for j, d in enumerate(days):
        prev = days[max(0, j - sess_n):j]
        if len(prev) < min_prev: continue
        g = pd.concat([idx[p] for p in prev])
        z = E.build(g['l'].values, g['h'].values, g['v'].values, PCFG)
        if z: out[d] = z
    return out


def zones_rolling_daily(d, look, min_prev):
    out = [None] * len(d)
    L, H, V = d['l'].values, d['h'].values, d['v'].values
    for t in range(len(d)):
        a = max(0, t - look)
        if t - a < min_prev: continue
        out[t] = E.build(L[a:t], H[a:t], V[a:t], PCFG)
    return out


def zones_period(d, key, pbars, look, min_prev):
    """월·분기 봉 t 마다: 그 전 look 개 기간의 일봉으로 만든 매물대"""
    keys = list(pbars['p']); pos = {k: i for i, k in enumerate(keys)}
    pi = key.map(pos).values
    out = [None] * len(pbars)
    L, H, V = d['l'].values, d['h'].values, d['v'].values
    for t in range(len(pbars)):
        a = t - look
        if t - max(0, a) < min_prev: continue
        mask = (pi >= max(0, a)) & (pi < t)
        if mask.sum() < 10: continue
        out[t] = E.build(L[mask], H[mask], V[mask], PCFG)
    return out


def period_pocs(src, key):
    """기간(날·주·달·분기·해)마다 그 기간 봉으로 만든 POC → [(기간, poc)]"""
    out = []
    for k, g in src.groupby(key, sort=True):
        z = E.build(g['l'].values, g['h'].values, g['v'].values, PCFG)
        if z: out.append((k, z['poc']))
    return out


def naked_levels(bars, bar_period, pocs):
    """봉마다 가장 가까운 '아직 닿지 않은' 지난 기간 POC 위·아래(없으면 nan). 기간이 끝난 뒤 첫 봉부터 처음 닿기 전 봉까지 살아 있음"""
    n = len(bars); up = np.full(n, np.inf); dn = np.full(n, -np.inf)
    if not pocs or not n: return np.full(n, np.nan), np.full(n, np.nan)
    per = np.asarray(bar_period).astype(str); h = bars['h'].values.astype(float); l = bars['l'].values.astype(float); c = bars['c'].values.astype(float)
    uniq, first = np.unique(per, return_index=True)
    for k, poc in pocs:
        j = np.searchsorted(uniq, str(k), side='right')
        if j >= len(uniq): continue
        s0 = int(first[j])
        tch = np.nonzero((l[s0:] <= poc) & (h[s0:] >= poc))[0]
        ft = s0 + int(tch[0]) if len(tch) else n
        if ft <= s0: continue
        cs = c[s0:ft]
        up[s0:ft] = np.where(poc > cs, np.minimum(up[s0:ft], poc), up[s0:ft])
        dn[s0:ft] = np.where(poc < cs, np.maximum(dn[s0:ft], poc), dn[s0:ft])
    up[~np.isfinite(up)] = np.nan; dn[~np.isfinite(dn)] = np.nan
    return up, dn


# ═════════════════════════ 4. 특징·결과
FEATS_KO = {
    'va_above': '가치영역 위', 'va_in': '가치영역 안', 'va_below': '가치영역 아래',
    'poc_up2': 'POC 보다 2ATR 넘게 위', 'poc_up': 'POC 보다 0.5~2ATR 위', 'poc_near': 'POC 근처(±0.5ATR)', 'poc_dn': 'POC 보다 0.5~2ATR 아래', 'poc_dn2': 'POC 보다 2ATR 넘게 아래',
    'shape_P': '모양 P(위에 물량)', 'shape_b': '모양 b(아래에 물량)', 'shape_D': '모양 D(가운데)',
    'at_hvn': '두꺼운 매물대 위(±0.3ATR)', 'in_lvn': '얇은 매물대 안', 'hvn_up_near': '1ATR 위에 두꺼운 매물대', 'hvn_dn_near': '1ATR 아래에 두꺼운 매물대',
    'air_up': '위 3ATR 안에 두꺼운 매물대 없음', 'air_dn': '아래 3ATR 안에 두꺼운 매물대 없음',
    'va_narrow': '가치영역 좁음(2.5ATR 미만)', 'va_wide': '가치영역 넓음(8ATR 넘음)',
    'brk_up': '이번 봉에 VAH 위로 돌파', 'brk_dn': '이번 봉에 VAL 아래로 이탈', 'reent_up': '위에서 가치영역 안으로 복귀', 'reent_dn': '아래에서 가치영역 안으로 복귀',
    'naked_up': '2ATR 위에 미터치 POC', 'naked_dn': '2ATR 아래에 미터치 POC',
    'trend_up': '최근 흐름 오름', 'trend_dn': '최근 흐름 내림', 'rvol_hi': '거래량 평소의 1.8배 넘음', 'rvol_lo': '거래량 평소의 0.6배 미만',
    'tpoc_above': '거래대금 POC 가 거래량 POC 보다 위', 'tpoc_below': '거래대금 POC 가 거래량 POC 보다 아래',
    'frg_above': '외국인 평단 위', 'frg_below': '외국인 평단 아래', 'frg_near': '외국인 평단 근처(±0.5ATR)', 'frg_hi': '외국인 물량 80% 넘게 이익', 'frg_lo': '외국인 물량 80% 넘게 손실',
    'ins_above': '기관 평단 위', 'ins_below': '기관 평단 아래', 'ins_near': '기관 평단 근처', 'ind_above': '개인 평단 위', 'ind_below': '개인 평단 아래', 'ind_near': '개인 평단 근처',
    'frg_buy5': '외국인 5일 순매수', 'frg_sell5': '외국인 5일 순매도',
    'cw_near': '콜 벽 1% 아래', 'pw_near': '풋 벽 1% 위', 'cw_hvn': '콜 벽이 두꺼운 매물대와 겹침', 'pw_hvn': '풋 벽이 두꺼운 매물대와 겹침', 'above_cw': '콜 벽 위', 'below_pw': '풋 벽 아래',
    'x_kospi_above': '코스피가 가치영역 위', 'x_kospi_below': '코스피가 가치영역 아래', 'x_fut_above': '선물이 가치영역 위', 'x_fut_below': '선물이 가치영역 아래',
    'x_breadth_hi': '대형주 6종목 이상 가치영역 위', 'x_breadth_lo': '대형주 6종목 이상 가치영역 아래', 'mtf_conf': '위 시간 단위 매물대와 겹침',
}
ZT_KO = {'poc': 'POC', 'vah': 'VAH(가치영역 위끝)', 'val': 'VAL(가치영역 아래끝)', 'hvn': '두꺼운 매물대', 'lvn': '얇은 매물대', 'naked': '미터치 POC',
         'frg': '외국인 평단', 'cw': '콜 벽', 'pw': '풋 벽'}


def fwd(c, k, same):
    n = len(c); out = np.full(n, np.nan)
    if k >= n: return out
    out[:n - k] = c[k:] / c[:n - k] - 1
    if same is not None:
        ok = np.zeros(n, bool); ok[:n - k] = same[k:] == same[:n - k]; out[~ok] = np.nan
    return out


def first_touch(h, l, c, U, Dn, K, same):
    n = len(c); res = np.zeros(n, np.int8); ret = np.full(n, np.nan); ex = np.full(n, -1)
    valid = np.isfinite(U) & np.isfinite(Dn)
    open_ = valid.copy()
    for k in range(1, K + 1):
        if not open_.any(): break
        i = np.where(open_)[0]; j = i + k
        ok = j < n
        if same is not None: ok &= np.where(ok, same[np.minimum(j, n - 1)] == same[i], False)
        stop = i[~ok]
        if len(stop):
            jj = np.minimum(stop + k - 1, n - 1)
            ret[stop] = c[jj] / c[stop] - 1; ex[stop] = jj; open_[stop] = False
        i = i[ok]; j = j[ok]
        hu = h[j] >= U[i]; hd = l[j] <= Dn[i]
        both = hu & hd; onlyu = hu & ~hd; onlyd = hd & ~hu
        res[i[onlyu]] = 1; ret[i[onlyu]] = U[i[onlyu]] / c[i[onlyu]] - 1
        res[i[onlyd]] = -1; ret[i[onlyd]] = Dn[i[onlyd]] / c[i[onlyd]] - 1
        ret[i[both]] = c[j[both]] / c[i[both]] - 1
        done = hu | hd
        ex[i[done]] = j[done]; open_[i[done]] = False
        if k == K:
            rest = i[~done]; ret[rest] = c[j[~done]] / c[rest] - 1; ex[rest] = j[~done]; open_[rest] = False
    res[~valid] = 0
    return res, ret, ex


def react_outcome(h, l, c, z, appr, A, K, same):
    """닿은 뒤 K 봉 안에: 접근 반대쪽으로 0.75ATR 물러나면 반응(+1), 뚫고 0.5ATR 넘게 마감하면 돌파(−1), 둘 다 아니면 0"""
    n = len(c); out = np.zeros(n, np.int8)
    ev = np.where(np.isfinite(z) & (appr != 0) & np.isfinite(A))[0]
    if not len(ev): return out
    open_ = np.ones(len(ev), bool)
    bb = EV['touch_bounce_atr']; bk = EV['touch_break_atr']
    for k in range(1, K + 1):
        i = ev[open_]
        if not len(i): break
        j = i + k; ok = j < n
        if same is not None: ok &= np.where(ok, same[np.minimum(j, n - 1)] == same[i], False)
        idx_open = np.where(open_)[0]
        open_[idx_open[~ok]] = False
        i = i[ok]; j = j[ok]; io = idx_open[ok]
        a = appr[i]
        # 위로 다가옴(a=+1): 반응 = 저가가 z − 0.75ATR 이하 / 돌파 = 종가가 z + 0.5ATR 넘음
        bounce = np.where(a > 0, l[j] <= z[i] - bb * A[i], h[j] >= z[i] + bb * A[i])
        brk = np.where(a > 0, c[j] > z[i] + bk * A[i], c[j] < z[i] - bk * A[i])
        first_b = bounce & ~brk; first_k = brk
        out[i[first_b]] = 1; out[i[first_k]] = -1
        open_[io[first_b | first_k]] = False
    return out


def build_table(inst, kind, tf, bars, Z, extra):
    """봉 표 + 매물대 상태 특징 + 결과"""
    cfg = TF[tf]; n = len(bars)
    zz = np.array([zrow(z) for z in Z], dtype=float) if n else np.zeros((0, len(ZCOLS)))
    T = bars.copy().reset_index(drop=True)
    for i, c in enumerate(ZCOLS): T[c] = zz[:, i] if n else []
    h, l, c, v = (T[k].values.astype(float) for k in ('h', 'l', 'c', 'v'))
    A = E.atr(h, l, c, cfg['atr_n']); T['atr'] = A
    same = T['date'].values if tf == 'm1' else None
    P = c; vah, val, poc = T['vah'].values, T['val'].values, T['poc'].values
    has = np.isfinite(poc) & np.isfinite(A) & (A > 0)
    F = {}
    F['va_above'] = has & (P > vah); F['va_below'] = has & (P < val); F['va_in'] = has & ~F['va_above'] & ~F['va_below']
    dp = (P - poc) / A
    F['poc_up2'] = has & (dp > 2); F['poc_up'] = has & (dp > 0.5) & (dp <= 2); F['poc_near'] = has & (np.abs(dp) <= 0.5)
    F['poc_dn'] = has & (dp < -0.5) & (dp >= -2); F['poc_dn2'] = has & (dp < -2)
    F['shape_P'] = has & (T['shape_p'].values == 1); F['shape_b'] = has & (T['shape_b'].values == 1); F['shape_D'] = has & ~F['shape_P'] & ~F['shape_b']
    HV = T[['h0', 'h1', 'h2', 'h3', 'h4']].values; LV = T[['l0', 'l1', 'l2', 'l3']].values
    with np.errstate(invalid='ignore'):
        dh = (HV - P[:, None]) / A[:, None]
        upd = np.nanmin(np.where(dh > 0, dh, np.nan), axis=1) if n else np.array([])
        dnd = np.nanmin(np.where(dh < 0, -dh, np.nan), axis=1) if n else np.array([])
        adh = np.nanmin(np.abs(dh), axis=1) if n else np.array([])
        dl = np.nanmin(np.abs((LV - P[:, None]) / A[:, None]), axis=1) if n else np.array([])
    F['at_hvn'] = has & (adh <= 0.3); F['in_lvn'] = has & (dl <= 0.25)
    F['hvn_up_near'] = has & (upd <= 1); F['hvn_dn_near'] = has & (dnd <= 1)
    F['air_up'] = has & ~(upd <= 3); F['air_dn'] = has & ~(dnd <= 3)
    vw = T['vawid'].values / A
    F['va_narrow'] = has & (vw < 2.5); F['va_wide'] = has & (vw > 8)
    pc = np.r_[np.nan, c[:-1]]
    F['brk_up'] = has & (pc <= vah) & (P > vah); F['brk_dn'] = has & (pc >= val) & (P < val)
    F['reent_up'] = has & (pc > vah) & (P <= vah) & (P >= val); F['reent_dn'] = has & (pc < val) & (P >= val) & (P <= vah)
    nu, nd = extra.get('naked', (np.full(n, np.nan), np.full(n, np.nan)))
    T['nk_up'] = nu; T['nk_dn'] = nd
    F['naked_up'] = has & ((nu - P) / A <= 2); F['naked_dn'] = has & ((P - nd) / A <= 2)
    k = cfg['trend_k']; pk = np.r_[np.full(k, np.nan), c[:-k]] if n > k else np.full(n, np.nan)
    F['trend_up'] = has & (c > pk); F['trend_dn'] = has & (c < pk)
    vm = pd.Series(v).rolling(20, min_periods=5).mean().shift(1).values
    F['rvol_hi'] = has & (v > 1.8 * vm); F['rvol_lo'] = has & (v < 0.6 * vm)
    tp = T['tpoc'].values; step = (T['vawid'].values / 20)
    F['tpoc_above'] = has & (tp - poc > np.abs(step)); F['tpoc_below'] = has & (poc - tp > np.abs(step))
    # 투자자 평단(그 전 날까지의 값)
    for who, nm in (('frg', 'frg'), ('ins', 'ins'), ('ind', 'ind')):
        inv = extra.get('inv_' + who)
        if inv is None: continue
        cost, prof = inv
        F[f'{nm}_above'] = has & np.isfinite(cost) & (P > cost); F[f'{nm}_below'] = has & np.isfinite(cost) & (P < cost)
        F[f'{nm}_near'] = has & np.isfinite(cost) & (np.abs(P - cost) <= 0.5 * extra.get('atr_d', A))
        if who == 'frg':
            F['frg_hi'] = has & (prof > 0.8); F['frg_lo'] = has & (prof < 0.2)
            T['frg_cost'] = cost
    fb = extra.get('frg5')
    if fb is not None: F['frg_buy5'] = has & (fb > 0); F['frg_sell5'] = has & (fb < 0)
    W = extra.get('walls')
    if W is not None:
        cw, pw = W
        F['cw_near'] = has & np.isfinite(cw) & (P <= cw) & (P >= cw * 0.99); F['pw_near'] = has & np.isfinite(pw) & (P >= pw) & (P <= pw * 1.01)
        F['above_cw'] = has & np.isfinite(cw) & (P > cw); F['below_pw'] = has & np.isfinite(pw) & (P < pw)
        with np.errstate(invalid='ignore'):
            F['cw_hvn'] = has & (np.nanmin(np.abs(HV - cw[:, None]) / cw[:, None], axis=1) <= 0.005)
            F['pw_hvn'] = has & (np.nanmin(np.abs(HV - pw[:, None]) / pw[:, None], axis=1) <= 0.005)
        T['cw'] = cw; T['pw'] = pw
    # 결과
    T['r1'] = fwd(c, 1, same)
    T['rb'] = fwd(c, cfg['big_h'], same)
    md = EV['zone_min_dist_atr']
    cand_up = np.column_stack([HV, poc, vah, val, nu]); cand_dn = cand_up
    with np.errstate(invalid='ignore'):
        U = np.nanmin(np.where(cand_up > P[:, None] + md * A[:, None], cand_up, np.nan), axis=1) if n else np.array([])
        Dn = np.nanmax(np.where(cand_dn < P[:, None] - md * A[:, None], cand_dn, np.nan), axis=1) if n else np.array([])
    T['zU'] = U; T['zD'] = Dn
    with np.errstate(invalid='ignore', divide='ignore'):
        T['p0'] = (P - Dn) / (U - Dn)        # 무작위 걸음이면 위에 먼저 닿을 확률
    res, ret, ex = first_touch(h, l, c, U, Dn, cfg['next_h'], same)
    T['nout'] = res; T['nret'] = ret; T['nex'] = ex
    T['rr'] = fwd(c, cfg['react_h'], same)
    T['sess'] = pd.factorize(T['date'])[0]
    T['inst'] = inst; T['kind'] = kind
    T['cost'] = E.cost_pct(kind, c, R)
    return T, F


def react_events(T, tf):
    """매물대에 닿은 봉(직전 봉은 닿지 않음) → 사건 표"""
    cfg = TF[tf]; n = len(T)
    if not n: return []
    h, l, c, A = (T[k].values.astype(float) for k in ('h', 'l', 'c', 'atr'))
    same = T['date'].values if tf == 'm1' else None
    pc = np.r_[np.nan, c[:-1]]; ph = np.r_[np.nan, h[:-1]]; pl = np.r_[np.nan, l[:-1]]
    out = []
    cols = [('poc', 'poc'), ('vah', 'vah'), ('val', 'val'), ('hvn', 'h1'), ('hvn', 'h2'), ('hvn', 'h3'), ('hvn', 'h4'), ('hvn', 'h0'), ('lvn', 'l0'), ('lvn', 'l1'),
            ('naked', 'nk_up'), ('naked', 'nk_dn'), ('frg', 'frg_cost'), ('cw', 'cw'), ('pw', 'pw')]
    seen = set()
    for zt, col in cols:
        if col not in T: continue
        z = T[col].values.astype(float)
        if zt == 'hvn': z = np.where(np.abs(z - T['poc'].values) < 1e-9, np.nan, z)      # POC 와 같은 칸은 POC 로만 셈
        if col in ('nk_up', 'nk_dn'):    # 미터치 POC 는 그 전 봉 기준 위·아래 값이 바뀌므로 그 전 봉의 값으로
            z = np.r_[np.nan, z[:-1]]
        touch = np.isfinite(z) & (l <= z) & (h >= z) & ~((pl <= z) & (ph >= z))
        appr = np.where(touch & (pc < z), 1, np.where(touch & (pc > z), -1, 0)).astype(np.int8)
        zz = np.where(appr != 0, z, np.nan)
        o = react_outcome(h, l, c, zz, appr, A, cfg['react_h'], same)
        for i in np.where(appr != 0)[0]:
            key = (i, round(float(z[i]), 6))
            if key in seen: continue
            seen.add(key)
            out.append((i, zt, int(appr[i]), int(o[i]), float(z[i])))
    return out


# ═════════════════════════ 5. 이론 찾기·검증
def wilson_lb(k, n, z=1.645):
    if n <= 0: return 0.0
    p = k / n; d = 1 + z * z / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / d


def nonoverlap(inst, t, hold):
    """같은 대상 안에서 보유 중에 난 신호는 건너뜀 → 고른 위치(순서대로 들어온 배열 기준)"""
    keep = np.zeros(len(t), bool); free = {}
    order = np.lexsort((t, inst))
    for i in order:
        if t[i] >= free.get(inst[i], -1):
            keep[i] = True; free[inst[i]] = t[i] + max(1, hold[i])
    return keep


def boot_p(vals, days, n=2000, seed=0):
    """날짜 묶음 부트스트랩 — 평균이 0 이하일 확률"""
    if len(vals) == 0: return 1.0
    rng = np.random.default_rng(seed)
    u, inv = np.unique(days, return_inverse=True)
    s = np.bincount(inv, weights=vals); cnt = np.bincount(inv)
    k = len(u); m = 0
    idx = rng.integers(0, k, size=(n, k))
    tot = s[idx].sum(1); cn = cnt[idx].sum(1)
    mean = tot / np.maximum(cn, 1)
    return float((mean <= 0).mean())


def perm_p(hit_rows, blocks, obs, n=1000, seed=0):
    """결과 순서를 묶음째 섞어(묶음 길이 = 보유 봉 수) 같은 적중 이상이 나올 확률"""
    if len(hit_rows) < 5: return 1.0
    rng = np.random.default_rng(seed)
    nb = int(blocks.max()) + 1
    cnt = 0
    for _ in range(n):
        perm = rng.permutation(nb)
        hr = hit_rows[np.argsort(perm[blocks], kind='stable')]
        cnt += hr[:len(hit_rows)].mean() >= obs
    return cnt / n


class Table:
    """한 시간 단위 · 한 묶음(대상들)의 행 표: 특징 행렬 + 예측 갈래별 수익률"""

    def __init__(self, rows, feats, tf):
        self.tf = tf; self.R = rows.reset_index(drop=True); self.names = feats
        self.F = np.column_stack([self.R['f_' + f].values.astype(bool) for f in feats]) if feats else np.zeros((len(rows), 0), bool)
        d = self.R['date'].values
        cut = np.quantile(pd.to_datetime(pd.Series(np.unique(d))).values.astype('int64'), R['gate_lab']['select_frac'])
        self.disc = pd.to_datetime(self.R['date']).values.astype('int64') <= cut
        self.split_date = str(pd.to_datetime(cut).date())
        self.inst = pd.factorize(self.R['inst'])[0]; self.t = self.R['t'].values.astype(np.int64)
        self.day = pd.factorize(self.R['inst'].astype(str) + '|' + self.R['date'].astype(str))[0]


def target_arrays(T, target, tf):
    """→ (원 수익률 r(롱 기준), 비용, 보유 봉 수, 결과(다음 매물대)), 유효"""
    R_ = T.R; cost = R_['cost'].values
    if target == 'dir':
        r = R_['r1'].values; hold = np.ones(len(r), np.int64); out = None
    elif target == 'big':
        r = R_['rb'].values; hold = np.full(len(r), TF[tf]['big_h'], np.int64); out = None
    elif target == 'next':
        r = R_['nret'].values; hold = np.maximum(1, R_['nex'].values - R_['t'].values); out = R_['nout'].values
    else:   # react — r 는 '접근 방향' 기준(따라가기 = +1)
        r = R_['rr'].values * R_['appr'].values; hold = np.full(len(r), TF[tf]['react_h'], np.int64); out = None
    ok = np.isfinite(r) & np.isfinite(cost)
    if target == 'next': ok &= (out != 0) | np.isfinite(r)
    return r, cost, hold, out, ok


def trades_stats(T, mask, d, target, tf, r, cost, hold, out, bench=None):
    m = mask & np.isfinite(r)
    if not m.any(): return None
    idx = np.where(m)[0]
    keep = nonoverlap(T.inst[idx], T.t[idx], hold[idx])
    idx = idx[keep]
    ret = d * r[idx] * 100 - cost[idx]
    hit = (out[idx] == d) if (target == 'next' and out is not None) else (ret > 0)
    disc = T.disc[idx]
    res = {'idx': idx, 'ret': ret, 'hit': hit, 'disc': disc, 'days': T.day[idx]}
    if target == 'next' and 'p0' in T.R:
        p0 = T.R['p0'].values[idx].astype(float)
        res['exp'] = np.clip(p0 if d > 0 else 1 - p0, 0, 1)
    if bench is not None: res['ex'] = ret - bench[idx]
    return res


def grade_intraday(st, G):
    if st is None or not len(st['ret']): return '자료 부족', {}
    b = ~st['disc']; f = st['disc']
    if b.sum() == 0: return '자료 부족', {}
    nb, nd = int(b.sum()), len(np.unique(st['days'][b]))
    mb = float(st['ret'][b].mean()); xb = float(st['ex'][b].mean())
    mf = float(st['ret'][f].mean()) if f.any() else float('nan'); xf = float(st['ex'][f].mean()) if f.any() else float('nan')
    pb = boot_p(st['ret'][b], st['days'][b], G['boot'], G['seed']); px = boot_p(st['ex'][b], st['days'][b], G['boot'], G['seed'] + 1)
    info = {'n_f': int(f.sum()), 'n_b': nb, 'days_b': nd, 'ret_f': round(mf, 4) if mf == mf else None, 'ret_b': round(mb, 4), 'ex_f': round(xf, 4) if xf == xf else None,
            'ex_b': round(xb, 4), 'p_b': round(pb, 4), 'p_ex': round(px, 4), 'hit_b': round(float(st['hit'][b].mean()), 4), 'sum_b': round(float(st['ret'][b].sum()), 3)}
    if mb <= 0 or xb <= 0: return '미달', info
    if nb < G.get('watch_min_trades', 30) or nd < G.get('watch_min_days', 5): return '미달', info
    ok = nb >= G['min_test_trades'] and nd >= G['min_test_days'] and pb < G['p'] and px < G['p'] and mf > 0 and xf > 0
    return ('통과' if ok else '관찰'), info


def null_p(T, d, target, tf, r, cost, hold, out, k, obs, G):
    """같은 묶음의 모든 행에서 같은 수의 거래를 '묶음째'(보유 봉 수만큼 이어진 행) 무작위로 뽑았을 때 같은 적중 이상이 나올 확률"""
    ok = np.isfinite(r) & np.isfinite(cost)
    idx = np.where(ok)[0]
    if len(idx) < 3 * k or k <= 0: return 1.0
    ret = d * r[idx] * 100 - cost[idx]
    hit = ((out[idx] == d) if (target == 'next' and out is not None) else (ret > 0)).astype(float)
    blk = max(1, int(np.median(hold[idx]))); nblk = len(hit) // blk
    if nblk < 3: return 1.0
    ah = hit[:nblk * blk].reshape(nblk, blk)[:, 0]          # 묶음마다 첫 행(겹치지 않게 고른 것과 같은 간격)
    rng = np.random.default_rng(G['seed'])
    draws = rng.integers(0, len(ah), size=(G['perm'], k))
    m = ah[draws].mean(1)
    return float((m >= obs).mean())


def grade_lab(T, st, G, d, target, tf, r, cost, hold, out, mask, pooled):
    if st is None or not len(st['ret']): return '자료 부족', {}
    f = st['disc']; b = ~st['disc']; n = len(st['hit'])
    hit = float(st['hit'].mean()); nf, nb = int(f.sum()), int(b.sum())
    hf = float(st['hit'][f].mean()) if nf else 0.0; hb = float(st['hit'][b].mean()) if nb else 0.0
    periods = len(np.unique(T.R['date'].values[st['idx']]))
    info = {'n': n, 'hit': round(hit, 4), 'n_f': nf, 'hit_f': round(hf, 4), 'n_b': nb, 'hit_b': round(hb, 4), 'periods': periods,
            'ret_sum': round(float(st['ret'].sum()), 3), 'ret_mean': round(float(st['ret'].mean()), 4)}
    base_ok = n >= G['min_total'] and hit >= G['min_hit'] and nf >= G['min_part'] and hf >= G['min_part_hit'] and nb >= G['min_part'] and hb >= G['min_part_hit']
    if pooled and periods < G['pooled_min_periods']: base_ok = False
    rw_ok = True
    if target == 'next' and 'exp' in st:
        # 위·아래 매물대까지의 거리가 다르면 무작위로 움직여도 가까운 쪽에 먼저 닿는다 → 같은 거래의 '무작위 걸음 기대 적중'보다 나아야 함
        e = st['exp']; ex_hit = float(np.nanmean(e)); var = float(np.nansum(e * (1 - e)))
        z = (float(st['hit'].sum()) - float(np.nansum(e))) / math.sqrt(var) if var > 0 else 0.0
        rw_p = 0.5 * math.erfc(z / math.sqrt(2))
        info.update({'rw_exp': round(ex_hit, 4), 'rw_p': round(rw_p, 4)})
        rw_ok = rw_p < G['perm_p'] and hit - ex_hit >= 0.05
        ef = float(np.nanmean(e[f])) if nf else 0.0; eb = float(np.nanmean(e[b])) if nb else 0.0
        info.update({'rw_exp_f': round(ef, 4), 'rw_exp_b': round(eb, 4)})
    if base_ok or (n >= G['watch_total'] and hit >= G['watch_hit']):
        rev = trades_stats(T, mask, -d, target, tf, r, cost, hold, out)
        rh = float(rev['hit'].mean()) if rev is not None and len(rev['hit']) else 0.0
        pp = null_p(T, d, target, tf, r, cost, hold, out, n, hit, G) if target != 'next' else info.get('rw_p', 1.0)
        info.update({'rev_hit': round(rh, 4), 'perm_p': round(pp, 4)})
        if base_ok:
            return ('통과' if (rh < 0.5 and pp < G['perm_p'] and rw_ok) else '관찰'), info
        if target == 'next' and not rw_ok:
            return '미달', info
    w_ok = n >= G['watch_total'] and hf >= G['watch_hit'] and hb >= G['watch_hit'] and nf >= 5 and nb >= 5
    return ('관찰' if w_ok else '미달'), info


def search(T, tf, scope, targets=('dir', 'next', 'big', 'react'), top=12, keep=6):
    intraday = tf in R['gate_intraday']['applies_to']
    G = R['gate_intraday'] if intraday else R['gate_lab']
    out = []
    pooled = scope.startswith('묶음')
    for target in targets:
        if target == 'react':
            TT = T.get('react')
        else:
            TT = T.get('main')
        if TT is None or not len(TT.R): continue
        r, cost, hold, outc, ok = target_arrays(TT, target, tf)
        if ok.sum() < 30: continue
        names = TT.names; Fm = TT.F
        disc = TT.disc & ok
        bench = {}
        if intraday:
            for d in (1, -1):
                ret_all = np.where(ok, d * r * 100 - cost, np.nan)
                s = pd.Series(ret_all).groupby(TT.day).transform('mean').values
                bench[d] = s
        p0a = TT.R['p0'].values.astype(float) if (target == 'next' and 'p0' in TT.R) else None
        for d in (1, -1):
            ret_d = d * r * 100 - cost
            hit_d = (outc == d) if (target == 'next') else (ret_d > 0)
            scores = []
            sup = Fm[disc].mean(0) if disc.any() else np.zeros(len(names))
            cand = [i for i in range(len(names)) if 0.01 <= sup[i] <= 0.95]
            def score(mask):
                m = mask & disc
                nn = int(m.sum())
                if intraday:
                    if nn < G['min_front_trades']: return None
                    x = ret_d[m]; nd = len(np.unique(TT.day[m]))
                    s = x.std()
                    return float(x.mean() / (s / math.sqrt(max(2, nd)))) if s > 0 else None
                if nn < G['min_part']: return None
                lb = wilson_lb(int(hit_d[m].sum()), nn)
                if target == 'next' and p0a is not None:
                    e = p0a[m] if d > 0 else 1 - p0a[m]
                    return lb - float(np.nanmean(e))
                return lb
            for i in cand:
                sc = score(Fm[:, i])
                if sc is not None: scores.append((sc, (i,)))
            scores.sort(reverse=True)
            tops = [s[1][0] for s in scores[:top]]
            for a_ in range(len(tops)):
                for b_ in range(a_ + 1, len(tops)):
                    i, j = tops[a_], tops[b_]
                    sc = score(Fm[:, i] & Fm[:, j])
                    if sc is not None: scores.append((sc, (i, j)))
            scores.sort(reverse=True)
            picked = []; seen = set()
            for sc, comb in scores:
                if comb in seen: continue
                seen.add(comb); picked.append((sc, comb))
                if len(picked) >= keep: break
            for sc, comb in picked:
                mask = np.ones(len(TT.R), bool)
                for i in comb: mask &= Fm[:, i]
                mask &= ok
                st = trades_stats(TT, mask, d, target, tf, r, cost, hold, outc, bench.get(d))
                if intraday: grade, info = grade_intraday(st, G)
                else: grade, info = grade_lab(TT, st, G, d, target, tf, r, cost, hold, outc, mask, pooled)
                cond = [names[i] for i in comb]
                out.append({'tf': tf, 'scope': scope, 'target': target, 'dir': d, 'cond': cond, 'score': round(float(sc), 4), 'grade': grade, **info,
                            'split': TT.split_date, '_mask_last': None})
    return out


def preset(T, tf, scope, theories):
    """미리 정한 이론(vp/theories.json)만 시험 — 고르는 단계 없음(2026-12-13 U-1211-9). 등급 함수·기준은 search() 와 같다."""
    intraday = tf in R['gate_intraday']['applies_to']
    G = R['gate_intraday'] if intraday else R['gate_lab']
    pooled = scope.startswith('묶음')
    out = []; cache = {}
    for th in theories:
        target, d = th['target'], int(th['dir'])
        TT = T.get('react') if target == 'react' else T.get('main')
        base = {'tf': tf, 'scope': scope, 'target': target, 'dir': d, 'cond': list(th['cond']), 'pid': th['id'], 'pname': th['name'], 'score': None, '_mask_last': None}
        if TT is None or not len(TT.R) or any(c not in TT.names for c in th['cond']):
            out.append({**base, 'grade': '자료 부족', 'split': TT.split_date if TT is not None and len(TT.R) else None}); continue
        if target not in cache:
            r, cost, hold, outc, ok = target_arrays(TT, target, tf)
            bench = {}
            if intraday:
                for dd in (1, -1):
                    ret_all = np.where(ok, dd * r * 100 - cost, np.nan)
                    bench[dd] = pd.Series(ret_all).groupby(TT.day).transform('mean').values
            cache[target] = (r, cost, hold, outc, ok, bench)
        r, cost, hold, outc, ok, bench = cache[target]
        mask = ok.copy()
        for c in th['cond']: mask &= TT.F[:, TT.names.index(c)]
        st = trades_stats(TT, mask, d, target, tf, r, cost, hold, outc, bench.get(d))
        if intraday: grade, info = grade_intraday(st, G)
        else: grade, info = grade_lab(TT, st, G, d, target, tf, r, cost, hold, outc, mask, pooled)
        out.append({**base, 'grade': grade, **info, 'split': TT.split_date})
    return out


# ═════════════════════════ 6. 실행
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--vd', required=True); ap.add_argument('--rb', required=True)
    ap.add_argument('--out', default=os.path.join(ROOT, 'docs', 'vp', 'data', 'vp.json'))
    ap.add_argument('--full', default='', help='모든 이론 표를 따로 적을 곳(vp-data out/)')
    a = ap.parse_args()
    t0 = time.time()
    U = json.load(open(os.path.join(HERE, 'universe.json'), encoding='utf-8'))
    INST = [{'id': x['id'], 'name': x['name'], 'kind': x['kind']} for x in U['index']] + [{'id': s['id'], 'name': s['name'], 'kind': 'stock'} for s in U['stocks']]
    KIND = {x['id']: x['kind'] for x in INST}; NAME = {x['id']: x['name'] for x in INST}
    D = load_daily(a.vd, U); M = load_minutes(a.vd, a.rb, D); I = load_investors(a.vd, U, D); W = load_walls(a.vd)
    note(f"일봉 {', '.join(f'{k}:{len(v)}' for k, v in D.items())}")
    note(f"1분봉(거래일) {', '.join(f'{k}:{v.date.nunique()}' for k, v in M.items())}")

    # 투자자 평단(2026-12-26 고침 — vp/invcost.py · 사용자 요청 "외국인 평단이 정확한지 검증해" → '보유 물량 평단', 허용 오차 0.2%)
    #   외국인: 종목 = 실제 보유 주수에 맞춘 보유 물량 평단(한국투자 공식 매수·매도 수량·금액) · 코스피·선물 = 공식 순매수로 쌓은 매수·매도 포지션 평단(반감기)
    #   기관·개인: 공식 순매수 수량·금액으로 쌓은 최근 순매수 평단(반감기 120·500·750) — 평단 = 산 금액 ÷ 수량(가격 칸 가운데 값 쓰지 않음)
    INV, INVCHK, INVKIND = IC.build_all(a.vd, U, D, os.path.join(ROOT, 'docs', 'fo', 'data', 'kr_fut.csv'), {'d1': 120, 'mo': 500, 'qt': 750})
    note('투자자 평단: ' + ' · '.join(f"{v['name']} {v.get('verdict')}" for v in INVCHK.values()))

    def inv_for(inst, dates, tf, lag=1):
        """봉 날짜에 맞춘 그 전 날까지의 평단·이익 비율(investor 자료는 장 마감 뒤에 나오므로 하루 늦춤)"""
        src = INV.get(inst)
        if not src: return {}
        key = 'd1' if tf in ('m1', 'h1') else tf
        dd = pd.Index(src['dates'])
        pos = dd.searchsorted(np.asarray(dates), side='left') - lag
        out = {}
        for who in ('frg', 'ins', 'ind'):
            p = src.get((key, who))
            if p is None: continue
            okp = pos >= 0
            cost = np.where(okp, p[np.clip(pos, 0, len(p) - 1), 0], np.nan); prof = np.where(okp, p[np.clip(pos, 0, len(p) - 1), 3], np.nan)
            out['inv_' + who] = (cost, prof)
        f5 = src.get('frg5')
        if f5 is not None:
            okp = pos >= 0; out['frg5'] = np.where(okp, f5[np.clip(pos, 0, len(f5) - 1)], np.nan)
        return out

    def walls_for(dates, lag=1):
        if W is None: return None
        dd = pd.Index(W.index)
        pos = dd.searchsorted(np.asarray(dates), side='left') - lag
        okp = pos >= 0
        cw = np.where(okp, W['cw'].values[np.clip(pos, 0, len(W) - 1)], np.nan); pw = np.where(okp, W['pw'].values[np.clip(pos, 0, len(W) - 1)], np.nan)
        return cw, pw

    # 일봉 ATR(투자자 평단 '근처' 판정용 — 분·시 봉에서도 일 단위 거리로)
    ATRD = {k: pd.Series(E.atr(d['h'].values, d['l'].values, d['c'].values, 14), index=d['date'].values) for k, d in D.items()}

    TABLES = {tf: {} for tf in TFS}; EVENTS = {tf: {} for tf in TFS}; NOWZ = {tf: {} for tf in TFS}; SERIES = {tf: {} for tf in TFS}
    COV = {}
    for inst in [x['id'] for x in INST]:
        kind = KIND[inst]; COV[inst] = {}
        # ── 분·시
        m = M.get(inst)
        if m is not None and m['date'].nunique() >= 6:
            for tf in ('m1', 'h1'):
                cfg = TF[tf]
                Zd = zones_intraday(m, cfg['lookback_sessions'], 3 if tf == 'm1' else 8)
                bars = m.copy() if tf == 'm1' else hour_bars(m, inst)
                Z = [Zd.get(d) for d in bars['date']]
                if tf == 'm1':
                    pocs = period_pocs(m, m['date']); per = bars['date'].values
                else:
                    wk = pd.to_datetime(m['date']).dt.strftime('%G-W%V'); pocs = period_pocs(m, wk)
                    per = pd.to_datetime(bars['date']).dt.strftime('%G-W%V').values
                extra = {'naked': naked_levels(bars, per, pocs)}
                extra.update(inv_for(inst, bars['date'].values, tf))
                ad = ATRD.get(inst)
                if ad is not None:
                    pos = pd.Index(ad.index).searchsorted(bars['date'].values) - 1
                    extra['atr_d'] = np.where(pos >= 0, ad.values[np.clip(pos, 0, len(ad) - 1)], np.nan)
                if inst == 'fut': extra['walls'] = walls_for(bars['date'].values)
                T, F = build_table(inst, kind, tf, bars, Z, extra)
                T['t'] = np.arange(len(T))
                for f, v in F.items(): T['f_' + f] = v
                TABLES[tf][inst] = T
                EVENTS[tf][inst] = react_events(T, tf)
                # 지금(다음 거래일용) 매물대: 마지막 n 거래일 포함
                days = sorted(m['date'].unique())[-cfg['lookback_sessions']:]
                g = m[m['date'].isin(days)]
                NOWZ[tf][inst] = E.build(g['l'].values, g['h'].values, g['v'].values, PCFG, keep_hist=True)
                if NOWZ[tf][inst] is not None:
                    NOWZ[tf][inst]['naked'] = [x for x in (extra['naked'][0][-1], extra['naked'][1][-1]) if np.isfinite(x)]
                tail = bars.tail(800 if tf == 'm1' else 70)
                if tf == 'm1':
                    last2 = sorted(bars['date'].unique())[-2:]; tail = bars[bars['date'].isin(last2)]
                SERIES[tf][inst] = tail
                COV[inst][tf] = {'from': str(bars['date'].iloc[0]), 'to': str(bars['date'].iloc[-1]), 'days': int(m['date'].nunique()), 'bars': int(len(bars))}
        else:
            for tf in ('m1', 'h1'):
                COV[inst][tf] = {'days': int(m['date'].nunique()) if m is not None else 0, 'note': '1분봉 수집 중' if kind == 'stock' else '1분봉 없음'}
        # ── 일·월·분기
        d = D.get(inst)
        if inst == 'futn':      # 지금 야간장(2025~)의 일봉 기록이 없고, 2009~2020 옛 야간장(해외 거래소 연계)은 다른 시장이라 쓰지 않는다
            for tf in ('d1', 'mo', 'qt'): COV[inst][tf] = {'note': '지금 야간장 일봉 기록 없음(확인 불가) — 2009~2020 옛 야간장 자료는 다른 시장이라 쓰지 않음'}
            continue
        if d is None or len(d) < 80:
            for tf in ('d1', 'mo', 'qt'): COV[inst][tf] = {'note': '일봉 없음'}
            continue
        for tf in ('d1', 'mo', 'qt'):
            cfg = TF[tf]
            if tf == 'd1':
                bars = d.copy(); Z = zones_rolling_daily(d, cfg['lookback'], 30)
                pkey = pd.to_datetime(d['date']).dt.to_period('M').astype(str); pocs = period_pocs(d, pkey); per = pkey.values
            else:
                pb, key = period_bars(d, tf)
                if len(pb) < cfg['lookback'] // 2 + 6:
                    COV[inst][tf] = {'note': '봉 부족', 'bars': int(len(pb))}; continue
                Z = zones_period(d, key, pb, cfg['lookback'], cfg['lookback'] // 2)
                bars = pb[['date', 'o', 'h', 'l', 'c', 'v']].copy()
                if tf == 'mo':
                    k2 = pd.to_datetime(d['date']).dt.to_period('Q').astype(str); pocs = period_pocs(d, k2)
                    per = pd.to_datetime(bars['date']).dt.to_period('Q').astype(str).values
                else:
                    k2 = pd.to_datetime(d['date']).dt.year.astype(str); pocs = period_pocs(d, k2)
                    per = pd.to_datetime(bars['date']).dt.year.astype(str).values
            extra = {'naked': naked_levels(bars, per, pocs)}
            extra.update(inv_for(inst, bars['date'].values, tf))
            ad = ATRD.get(inst)
            if ad is not None:
                pos = pd.Index(ad.index).searchsorted(bars['date'].values) - 1
                extra['atr_d'] = np.where(pos >= 0, ad.values[np.clip(pos, 0, len(ad) - 1)], np.nan)
            if inst == 'fut': extra['walls'] = walls_for(bars['date'].values)
            T, F = build_table(inst, kind, tf, bars, Z, extra)
            T['t'] = np.arange(len(T))
            for f, v in F.items(): T['f_' + f] = v
            TABLES[tf][inst] = T
            EVENTS[tf][inst] = react_events(T, tf)
            look = {'d1': 60, 'mo': None, 'qt': None}[tf]
            if tf == 'd1': g = d.tail(look)
            else:
                pk = pd.to_datetime(d['date']).dt.to_period('M' if tf == 'mo' else 'Q')
                last = sorted(pk.unique())[-cfg['lookback']:]; g = d[pk.isin(last)]
            NOWZ[tf][inst] = E.build(g['l'].values, g['h'].values, g['v'].values, PCFG, keep_hist=True)
            if NOWZ[tf][inst] is not None:
                NOWZ[tf][inst]['naked'] = [x for x in (extra['naked'][0][-1], extra['naked'][1][-1]) if np.isfinite(x)]
            SERIES[tf][inst] = bars.tail({'d1': 250, 'mo': 120, 'qt': 60}[tf])
            COV[inst][tf] = {'from': str(bars['date'].iloc[0]), 'to': str(bars['date'].iloc[-1]), 'bars': int(len(bars))}
    note(f'표 만들기 {round(time.time() - t0)}초')

    # ── 다른 지수·대형주와의 조합 특징(같은 시각·같은 날로 맞춤) + 위 시간 단위 겹침
    STK = [s['id'] for s in U['stocks']]
    for tf in TFS:
        tabs = TABLES[tf]
        if not tabs: continue
        keycols = ['date', 'time'] if tf in ('m1', 'h1') else ['date']
        def state(inst):
            T = tabs.get(inst)
            if T is None: return None
            s = T[keycols].copy(); s['ab'] = T['f_va_above'].values; s['be'] = T['f_va_below'].values
            return s.drop_duplicates(keycols, keep='last')
        sk, sf = state('kospi'), state('fut')
        br = [state(x) for x in STK]; br = [x for x in br if x is not None]
        bsum = None
        if len(br) >= 5:
            allb = pd.concat([x.assign(_k=i) for i, x in enumerate(br)])
            bsum = allb.groupby(keycols).agg(nab=('ab', 'sum'), nbe=('be', 'sum'), cnt=('ab', 'size')).reset_index()
        for inst, T in tabs.items():
            base = T[keycols].copy()
            for nm, s in (('kospi', sk), ('fut', sf)):
                if s is None or inst == nm:
                    T['f_x_' + nm + '_above'] = False; T['f_x_' + nm + '_below'] = False; continue
                if tf == 'd1' and nm == 'fut':      # 선물 주간장은 15:45 에 끝나 15:30 에 끝나는 대상에는 전 거래일 상태를 붙인다(미리 보기 막기)
                    s = s.copy(); s[['ab', 'be']] = s[['ab', 'be']].shift(1).fillna(False)
                j = base.merge(s, on=keycols, how='left')
                T['f_x_' + nm + '_above'] = j['ab'].fillna(False).astype(bool).values; T['f_x_' + nm + '_below'] = j['be'].fillna(False).astype(bool).values
            if bsum is not None:
                j = base.merge(bsum, on=keycols, how='left')
                T['f_x_breadth_hi'] = (j['nab'].fillna(0) >= 6).values; T['f_x_breadth_lo'] = (j['nbe'].fillna(0) >= 6).values
            else:
                T['f_x_breadth_hi'] = False; T['f_x_breadth_lo'] = False
        # 위 시간 단위 매물대와 겹침(가장 가까운 두꺼운 매물대가 위 단위의 POC·HVN 과 0.5ATR 안)
        up = {'m1': 'h1', 'h1': 'd1', 'd1': 'mo', 'mo': 'qt'}.get(tf)
        for inst, T in tabs.items():
            T['f_mtf_conf'] = False
            if not up or inst not in TABLES[up]: continue
            U2 = TABLES[up][inst][['date', 'poc', 'h0', 'h1', 'h2', 'h3', 'h4']].drop_duplicates('date', keep='last').set_index('date')
            if tf == 'd1': key = pd.to_datetime(T['date']).dt.to_period('M').astype(str); U2.index = pd.to_datetime(U2.index).to_period('M').astype(str)
            elif tf == 'mo': key = pd.to_datetime(T['date']).dt.to_period('Q').astype(str); U2.index = pd.to_datetime(U2.index).to_period('Q').astype(str)
            else: key = T['date']
            U2 = U2[~U2.index.duplicated(keep='last')]
            lv = U2.reindex(key.values).values
            HV = T[['h0', 'h1', 'h2', 'h3', 'h4']].values; P = T['c'].values; A = T['atr'].values
            with np.errstate(invalid='ignore'):
                dh = np.abs(HV - P[:, None]); near = np.nanargmin(np.where(np.isfinite(dh), dh, np.inf), axis=1)
                hv_near = HV[np.arange(len(T)), near]
                dd = np.nanmin(np.abs(lv - hv_near[:, None]), axis=1) / A
            T['f_mtf_conf'] = np.isfinite(dd) & (dd <= 0.5)

    # ── 이론 찾기·검증
    THEO = []; TESTED = {}
    for tf in TFS:
        tabs = TABLES[tf]
        if not tabs: continue
        feats = sorted({c[2:] for T in tabs.values() for c in T.columns if c.startswith('f_')})
        def mk(insts, scope):
            ts = [tabs[i] for i in insts if i in tabs]
            if not ts: return None
            main_ = pd.concat(ts, ignore_index=True)
            for f in feats:
                if 'f_' + f not in main_: main_['f_' + f] = False
                main_['f_' + f] = main_['f_' + f].fillna(False).astype(bool)
            T = {'main': Table(main_, feats, tf)}
            ev = []
            for i in insts:
                if i not in tabs: continue
                Ti = tabs[i]
                for (bi, zt, appr, o, z) in EVENTS[tf].get(i, []):
                    ev.append((i, bi, zt, appr, o))
            if ev:
                e = pd.DataFrame(ev, columns=['inst', 't', 'zt', 'appr', 'rout'])
                parts = []
                for i, g in e.groupby('inst'):
                    Ti = tabs[i].set_index('t', drop=False)
                    x = Ti.loc[g['t'].values].reset_index(drop=True)
                    x['zt'] = g['zt'].values; x['appr'] = g['appr'].values; x['rout'] = g['rout'].values
                    parts.append(x)
                er = pd.concat(parts, ignore_index=True)
                for zt in ZT_KO:
                    er['f_z_' + zt] = er['zt'] == zt
                er['f_from_below'] = er['appr'] > 0; er['f_from_above'] = er['appr'] < 0
                for f in feats:
                    if 'f_' + f not in er: er['f_' + f] = False
                    er['f_' + f] = er['f_' + f].fillna(False).astype(bool)
                rf = feats + ['z_' + z for z in ZT_KO] + ['from_below', 'from_above']
                T['react'] = Table(er, rf, tf)
            return T
        groups = [(i, [i]) for i in tabs] + [('묶음:지수·선물', [i for i in ('kospi', 'fut') if i in tabs]), ('묶음:대형주', [i for i in STK if i in tabs]),
                                             ('묶음:전체', list(tabs))]
        groups = [g for g in groups if g[0] in PRE['scopes']]      # 2026-12-13 U-1211-9: 미리 정한 묶음에서만
        nt = 0
        for scope, insts in groups:
            if scope.startswith('묶음') and len(insts) < 2: continue
            T = mk(insts, scope)
            if T is None: continue
            res = preset(T, tf, scope, PRE['theories'])
            # 지금 켜져 있는지: 각 대상의 마지막 봉
            latest = max(str(tabs[i]['date'].iloc[-1]) for i in insts if i in tabs and len(tabs[i]))
            for th in res:
                act = []
                for i in insts:
                    Ti = tabs.get(i)
                    if Ti is None or not len(Ti): continue
                    if str(Ti['date'].iloc[-1]) < str((pd.Timestamp(latest) - pd.Timedelta(days=10)).date()): continue
                    last = Ti.iloc[-1]
                    if th['target'] == 'react': continue
                    if all(bool(last.get('f_' + c, False)) for c in th['cond']): act.append(i)
                th['active'] = act
                th['asof'] = {i: str(tabs[i]['date'].iloc[-1]) + (' ' + str(tabs[i]['time'].iloc[-1]) if 'time' in tabs[i] else '') for i in act}
            THEO += res; nt += len(res)
        TESTED[tf] = nt
        note(f'{tf} 이론 시험 {nt}개 · {round(time.time() - t0)}초')

    # ── 요약: 반응 통계 · 큰 변동 전 공통점 · 실시간 표
    REACT = {}; COMMON = {}; LIVE = {}
    for tf in TFS:
        tabs = TABLES[tf]
        if not tabs: continue
        rows = []
        for i, evs in EVENTS[tf].items():
            T = tabs[i]
            for (bi, zt, appr, o, z) in evs:
                rr = T['rr'].values[bi]
                rows.append((i, zt, appr, o, -appr * rr * 100 - T['cost'].values[bi] if np.isfinite(rr) else np.nan))
        if rows:
            e = pd.DataFrame(rows, columns=['inst', 'zt', 'appr', 'o', 'fade'])
            out = []
            for (zt, ap), g in e.groupby(['zt', 'appr']):
                out.append({'zt': zt, 'side': '아래에서' if ap > 0 else '위에서', 'n': int(len(g)), 'bounce': round(float((g['o'] == 1).mean()), 4),
                            'brk': round(float((g['o'] == -1).mean()), 4), 'fade_ret': round(float(g['fade'].mean()), 4) if g['fade'].notna().any() else None})
            REACT[tf] = sorted(out, key=lambda x: (list(ZT_KO).index(x['zt']), x['side']))
        # 큰 변동 전 공통점(묶음 전체 + 코스피 + 선물)
        COMMON[tf] = {}
        for scope, insts in (('전체', list(tabs)), ('코스피', ['kospi']), ('선물', ['fut'])):
            ts = [tabs[i] for i in insts if i in tabs]
            if not ts: continue
            X = pd.concat(ts, ignore_index=True)
            rb = X['rb'].values
            if np.isfinite(rb).sum() < 100: continue
            q_hi = X.groupby('inst')['rb'].transform(lambda s: s.quantile(0.95)).values
            q_lo = X.groupby('inst')['rb'].transform(lambda s: s.quantile(0.05)).values
            bu = np.isfinite(rb) & (rb >= q_hi); bd = np.isfinite(rb) & (rb <= q_lo)
            fcols = [c for c in X.columns if c.startswith('f_')]
            res = {}
            for nm, mask in (('up', bu), ('dn', bd)):
                if mask.sum() < 15: continue
                lst = []
                for c in fcols:
                    v = X[c].fillna(False).values.astype(bool)
                    base = v[np.isfinite(rb)].mean()
                    if base < 0.02 or base > 0.9: continue
                    sup = v[mask].mean(); lift = sup / base if base > 0 else 0
                    if sup >= 0.15 and lift >= 1.2: lst.append({'f': c[2:], 'ko': FEATS_KO.get(c[2:], c[2:]), 'lift': round(float(lift), 3), 'sup': round(float(sup), 3), 'base': round(float(base), 3)})
                lst.sort(key=lambda x: -x['lift'])
                res[nm] = {'n': int(mask.sum()), 'top': lst[:8]}
            COMMON[tf][scope] = res
        # 실시간·지금 표(대상마다)
        LIVE[tf] = {}
        for i, T in tabs.items():
            P = T['c'].values; A = T['atr'].values
            pos = np.where(T['f_va_above'], 1, np.where(T['f_va_below'], -1, 0))
            dp = (P - T['poc'].values) / A
            pb = np.digitize(dp, [-2, -0.5, 0.5, 2])
            tr = T['f_trend_up'].values.astype(int)
            ok = np.isfinite(T['r1'].values) & np.isfinite(dp)
            key = pd.Series(pos.astype(str)) + '|' + pd.Series(pb.astype(str)) + '|' + pd.Series(tr.astype(str))
            dtab = {}
            df = pd.DataFrame({'k': key.values, 'u': T['r1'].values > 0})[ok]
            for k, g in df.groupby('k'):
                dtab[k] = [round(float((g['u'].sum() + 1) / (len(g) + 2)), 4), int(len(g))]
            U_, D_ = T['zU'].values, T['zD'].values
            okn = np.isfinite(U_) & np.isfinite(D_) & (T['nout'].values != 0)
            ratio = (P - D_) / (U_ - D_)
            rb_ = np.digitize(ratio, [0.2, 0.4, 0.6, 0.8])
            ntab = {}
            df = pd.DataFrame({'k': pd.Series(pos.astype(str)) + '|' + pd.Series(rb_.astype(str)), 'u': T['nout'].values == 1, 'p0': ratio})[okn]   # 무작위 걸음이면 위에 먼저 닿을 확률 = (지금 − 아래) ÷ (위 − 아래)
            for k, g in df.groupby('k'):
                ntab[k] = [round(float((g['u'].sum() + 1) / (len(g) + 2)), 4), round(float(g['p0'].mean()), 4), int(len(g))]
            rtab = {}
            ev = EVENTS[tf].get(i, [])
            if ev:
                e = pd.DataFrame(ev, columns=['t', 'zt', 'appr', 'o', 'z'])
                for (zt, ap), g in e.groupby(['zt', 'appr']):
                    rtab[f"{zt}|{'u' if ap > 0 else 'd'}"] = [round(float((g['o'] == 1).mean()), 4), round(float((g['o'] == -1).mean()), 4), int(len(g))]
            LIVE[tf][i] = {'dir': dtab, 'next': ntab, 'react': rtab}

    # ── 지금 상태
    NOW = {}
    for inst in [x['id'] for x in INST]:
        NOW[inst] = {}
        for tf in TFS:
            z = NOWZ[tf].get(inst); T = TABLES[tf].get(inst)
            if not z or T is None or not len(T): continue
            last = T.iloc[-1]; P = float(last['c']); A = float(last['atr']) if np.isfinite(last['atr']) else None
            pos = 'above' if P > z['vah'] else ('below' if P < z['val'] else 'in')
            cand = [x for x in z['hvn'] + [z['poc'], z['vah'], z['val']] + z.get('naked', [])]
            md = EV['zone_min_dist_atr'] * (A or 0)
            ups = sorted([x for x in cand if x > P + md]); dns = sorted([x for x in cand if x < P - md], reverse=True)
            U_ = ups[0] if ups else None; D_ = dns[0] if dns else None
            item = {'price': round(P, 4), 'date': str(last['date']) + (' ' + str(last['time']) if 'time' in T else ''), 'atr': round(A, 4) if A else None,
                    'poc': z['poc'], 'vah': z['vah'], 'val': z['val'], 'hvn': z['hvn'], 'hvn_w': z['hvn_w'], 'lvn': z['lvn'], 'naked': z.get('naked', []),
                    'tpoc': z.get('tpoc'), 'tvah': z.get('tvah'), 'tval': z.get('tval'), 'shape': z['shape'], 'pos': pos,
                    'hist': {'lo': z['lo'], 'hi': z['hi'], 'hv': z['hv'], 'ht': z['ht']}, 'up': U_, 'dn': D_}
            lv = LIVE.get(tf, {}).get(inst, {})
            if A:
                pb = int(np.digitize((P - z['poc']) / A, [-2, -0.5, 0.5, 2])); tr = int(bool(last.get('f_trend_up', False)))
                pk = {'above': 1, 'in': 0, 'below': -1}[pos]
                dt = lv.get('dir', {}).get(f'{pk}|{pb}|{tr}')
                if dt: item['p_up'] = dt
                if U_ and D_:
                    ratio = (P - D_) / (U_ - D_); rbk = int(np.digitize(ratio, [0.2, 0.4, 0.6, 0.8]))
                    nt = lv.get('next', {}).get(f'{pk}|{rbk}')
                    if nt: item['p_next'] = nt
            # 투자자 평단(외국인 종목 = 보유 물량 평단 · 코스피·선물 = 포지션 평단 · 기관·개인 = 최근 순매수 평단(일·월·분기 = 그 반감기, 분·시 = 일 기준))
            src = INV.get(inst); key = 'd1' if tf in ('m1', 'h1') else tf
            if src:
                invd = {}; asof = None
                for who, ko in (('frg', '외국인'), ('ins', '기관'), ('ind', '개인')):
                    p = src.get((key, who))
                    if p is None: continue
                    ok_ = np.where(np.isfinite(p[:, 0]))[0]
                    if not len(ok_) or ok_[-1] < len(p) - 6: continue          # 마지막 값이 엿새 넘게 지났으면 쓰지 않음(확인 불가)
                    row = p[ok_[-1]]; d_ = str(src['dates'][ok_[-1]])
                    kind = INVKIND.get(who, '')
                    if inst in ('kospi', 'fut', 'futn') and who == 'frg': kind = '포지션 평단'
                    if inst in ('fut', 'futn') and who != 'frg': kind = '포지션 평단'
                    invd[ko] = {'cost': round(float(row[0]), 4), 'q25': round(float(row[1]), 4), 'q75': round(float(row[2]), 4), 'profit': round(float(row[3]), 4),
                                'pos': round(float(row[4]), 2), 'kind': kind, 'asof': d_}
                    asof = max(asof or d_, d_)
                if invd: item['inv'] = invd; item['inv_asof'] = asof
            if inst == 'fut' and W is not None and len(W):
                wl = W.iloc[-1]; item['walls'] = {'date': str(W.index[-1]), 'cw': None if pd.isna(wl['cw']) else float(wl['cw']), 'pw': None if pd.isna(wl['pw']) else float(wl['pw']),
                                                   'cw_oi': None if pd.isna(wl['cw_oi']) else float(wl['cw_oi']), 'pw_oi': None if pd.isna(wl['pw_oi']) else float(wl['pw_oi']), 'src': str(wl.get('src', ''))}
            item['react'] = lv.get('react', {})
            NOW[inst][tf] = item

    # ── 그림 자료(봉)
    SER = {}
    for tf in TFS:
        SER[tf] = {}
        for inst, b in SERIES[tf].items():
            r4 = (lambda x: [round(float(v), 2 if KIND[inst] in ('stock',) else 3) for v in x])
            SER[tf][inst] = {'t': [str(d)[2:] + ((' ' + str(t)[:4]) if tf in ('m1', 'h1') else '') for d, t in zip(b['date'], b['time'] if 'time' in b else [''] * len(b))],
                             'o': r4(b['o']), 'h': r4(b['h']), 'l': r4(b['l']), 'c': r4(b['c']), 'v': [int(x) if np.isfinite(x) else 0 for x in b['v'].astype(float)]}

    # ── 이론 정리: 통과·관찰 전부 + 미달은 시간 단위마다 점수 위 30개
    for th in THEO:
        th.pop('_mask_last', None)
        th['cond_ko'] = [FEATS_KO.get(c, ('닿은 매물대: ' + ZT_KO.get(c[2:], c[2:])) if c.startswith('z_') else ('아래에서 닿음' if c == 'from_below' else ('위에서 닿음' if c == 'from_above' else c))) for c in th['cond']]
        th['scope_ko'] = NAME.get(th['scope'], th['scope'].replace('묶음:', '묶음 · '))
    gorder = {'통과': 0, '관찰': 1, '미달': 2, '자료 부족': 3}
    uniq = {}; dup = 0
    for th in THEO:
        k = (th['tf'], th.get('pid'), th['target'], th['dir'], tuple(th['cond']), th.get('n', th.get('n_b')), th.get('hit', th.get('hit_b')), th.get('n_f'))
        if k in uniq:
            uniq[k].setdefault('also', []).append(th['scope_ko']); dup += 1; continue
        uniq[k] = th
    THEO_U = list(uniq.values())
    keep = []
    for tf in TFS:
        L = [t for t in THEO_U if t['tf'] == tf]
        L.sort(key=lambda t: (gorder.get(t['grade'], 9), -(t.get('score') or 0)))
        good = [t for t in L if t['grade'] in ('통과', '관찰')]; bad = [t for t in L if t['grade'] not in ('통과', '관찰')][:30]
        keep += good + bad
    for i, t in enumerate(keep): t['id'] = f"{t['tf']}-{i + 1:04d}"
    counts = {tf: {g: sum(1 for t in THEO_U if t['tf'] == tf and t['grade'] == g) for g in gorder} for tf in TFS}
    note(f'같은 조건·같은 성적으로 겹친 이론 {dup}개는 하나로 묶음(also 칸에 다른 묶음 이름)')

    J = {'built': now().strftime('%Y-%m-%d %H:%M'), 'rules_note': {'intraday': R['gate_intraday']['grade'], 'lab': R['gate_lab']['grade'], 'hit': R['gate_lab']['hit'], 'cost': R['cost']['fill']},
         'tf': {k: {'label': v['label'], 'bar': v['bar'], 'profile': v['profile'], 'react_h': v['react_h'], 'next_h': v['next_h'], 'big_h': v['big_h']} for k, v in TF.items()},
         'inst': INST, 'universe_asof': U['asof'], 'cov': COV, 'now': NOW, 'series': SER, 'theories': keep, 'counts': counts, 'tested': TESTED,
         'preset': {'note': PRE['_note'], 'scopes': PRE['scopes'], 'list': [{k: t[k] for k in ('id', 'name', 'why', 'target', 'dir', 'cond')} for t in PRE['theories']], 'since': '2026-12-13',
                    'before': '2026-12-09~12-13 특징 조합 탐색: 마지막 계산(12-13 16:51) 시험 3,500건 → 통과 0 · 관찰 83'},
         'react': REACT, 'common': COMMON, 'live': LIVE, 'feats_ko': FEATS_KO, 'zt_ko': ZT_KO, 'notes': NOTES[-40:], 'took_s': round(time.time() - t0),
         'invchk': {'tol_pct': IC.TOL, 'since': '2026-12-26', 'items': INVCHK}}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    s = json.dumps(clean(J), ensure_ascii=False, separators=(',', ':'), allow_nan=False, default=str)
    open(a.out, 'w', encoding='utf-8').write(s)
    if a.full:
        os.makedirs(os.path.dirname(a.full), exist_ok=True)
        json.dump(clean(THEO), open(a.full, 'w', encoding='utf-8'), ensure_ascii=False, default=str)
    note(f'끝 · {len(s) // 1024}KB · 이론 {len(THEO)}개(보관 {len(keep)}) · {round(time.time() - t0)}초')
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == '__main__':
    main()

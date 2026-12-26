# -*- coding: utf-8 -*-
"""매물대 계산 공통 (2026-12-09) — 과거 분석(study.py)과 현재 판(같은 파일)이 같은 식을 쓴다.

용어
  · 매물대(거래량 프로파일) = 정해 둔 기간의 봉마다 거래량을 그 봉의 저가~고가 사이 가격 칸에 고르게 나눠 쌓은 막대.
    가격 칸은 기간의 최저가~최고가를 로그 눈금으로 70칸(rules.profile.bins)으로 나눈다(가격대가 달라도 같은 해상도).
  · 거래대금 매물대 = 같은 칸에 (나눈 거래량 × 칸 가운데 가격)을 쌓은 것.
  · POC(최다 거래 가격) = 막대(이웃 칸과 1:2:1 로 고른 값)가 가장 높은 칸.
  · 가치영역(VA) 70% = POC 에서 시작해 위·아래 이웃 칸 가운데 큰 쪽을 하나씩 더해 전체의 70% 가 될 때까지 넓힌 구간. 위끝 VAH · 아래끝 VAL.
  · 두꺼운 매물대(HVN) = 앞뒤 2칸 안에서 가장 높고 평균의 1.2배 이상인 칸(큰 순 5개까지, 4칸 이상 떨어진 것만, POC 포함).
  · 얇은 매물대(LVN) = 이웃한 두 HVN 사이에서 가장 낮은 칸이 두 봉우리 가운데 낮은 쪽의 절반 이하일 때.
  · 모양 = POC 가 기간 가격 범위의 위 1/3 이면 P(위에 물량), 아래 1/3 이면 b(아래에 물량), 가운데면 D.
  · 투자자별 매물대 = 투자자의 날마다 순매수를 그날 평균가 칸에 쌓고(산 만큼 더함), 순매도는 쌓인 물량을 고르게 줄인다(평균 단가 방식).
    오래된 물량은 반감기(일 120 · 월 500 · 분기 750 거래일)로 천천히 지운다. 평단 = 쌓인 물량의 가중 평균 가격.
받지 못한 값은 비운다(추정으로 채우지 않음).
"""
import math
import numpy as np

NB = 70


def spread(L, H, W, a, step, nb):
    """로그 가격 L~H 사이 칸에 무게 W 를 고르게 나눠 더한 막대(nb칸)"""
    i0 = np.clip(np.floor((L - a) / step).astype(np.int64), 0, nb - 1)
    i1 = np.clip(np.floor((H - a) / step).astype(np.int64), 0, nb - 1)
    i1 = np.maximum(i1, i0)
    per = W / (i1 - i0 + 1)
    d = np.zeros(nb + 1)
    np.add.at(d, i0, per)
    np.add.at(d, i1 + 1, -per)
    return np.cumsum(d)[:nb]


def zones(h, a, step, cfg):
    """막대 h → POC·VA·HVN·LVN·모양(가격 값)"""
    nb = len(h); tot = float(h.sum())
    if tot <= 0: return None
    k = np.array(cfg.get('smooth', [1, 2, 1]), dtype=float); k /= k.sum()
    s = np.convolve(h, k, mode='same')
    pi = int(np.argmax(s))
    lo = hi = pi; acc = float(h[pi]); need = cfg.get('value_area', 0.7) * tot
    while acc < need and (lo > 0 or hi < nb - 1):
        up = h[hi + 1] if hi < nb - 1 else -1.0
        dn = h[lo - 1] if lo > 0 else -1.0
        if up >= dn: hi += 1; acc += up
        else: lo -= 1; acc += dn
    ctr = np.exp(a + (np.arange(nb) + 0.5) * step)
    nz = s[s > 0]; mean = float(nz.mean()) if len(nz) else 0.0
    cand = [i for i in range(nb) if s[i] > 0 and s[i] >= s[max(0, i - 2):i + 3].max() - 1e-12 and s[i] >= cfg.get('hvn_min_ratio', 1.2) * mean]
    cand.sort(key=lambda i: -s[i])
    sel = [pi]
    for i in cand:
        if len(sel) >= cfg.get('hvn_max', 5): break
        if all(abs(i - j) >= cfg.get('hvn_sep_bins', 4) for j in sel): sel.append(i)
    sel_sorted = sorted(sel)
    lvn = []
    for i1, i2 in zip(sel_sorted[:-1], sel_sorted[1:]):
        if i2 - i1 < 2: continue
        j = i1 + 1 + int(np.argmin(s[i1 + 1:i2]))
        if s[j] <= cfg.get('lvn_max_ratio', 0.5) * min(s[i1], s[i2]): lvn.append(j)
    r = (pi + 0.5) / nb
    return {'poc': float(ctr[pi]), 'vah': float(math.exp(a + (hi + 1) * step)), 'val': float(math.exp(a + lo * step)),
            'hvn': [float(ctr[i]) for i in sel_sorted], 'hvn_w': [float(s[i] / s[pi]) for i in sel_sorted],
            'lvn': [float(ctr[j]) for j in lvn], 'shape': 'P' if r > 0.66 else ('b' if r < 0.34 else 'D'),
            'poc_i': pi, 'va_i': (lo, hi)}


def build(lo, hi, vol, cfg, nb=None, keep_hist=False):
    """봉들의 저가·고가·거래량 → 거래량·거래대금 매물대. 봉이 모자라거나 거래량이 없으면 None"""
    nb = nb or cfg.get('bins', NB)
    lo = np.asarray(lo, dtype=float); hi = np.asarray(hi, dtype=float); vol = np.asarray(vol, dtype=float)
    ok = np.isfinite(lo) & np.isfinite(hi) & np.isfinite(vol) & (lo > 0) & (hi >= lo) & (vol > 0)
    if ok.sum() < 3: return None
    L = np.log(lo[ok]); H = np.log(hi[ok]); V = vol[ok]
    a = float(L.min()); b = float(H.max())
    if b - a < 1e-4: a -= 5e-4; b += 5e-4
    step = (b - a) / nb
    hv = spread(L, H, V, a, step, nb)
    ctr = np.exp(a + (np.arange(nb) + 0.5) * step)
    ht = hv * ctr
    zv = zones(hv, a, step, cfg)
    if zv is None: return None
    zt = zones(ht, a, step, cfg)
    out = {'a': a, 'step': step, 'nb': nb, **zv}
    if zt: out.update({'tpoc': zt['poc'], 'tvah': zt['vah'], 'tval': zt['val']})
    if keep_hist:
        tv = float(hv.sum()); tt = float(ht.sum())
        out['hv'] = [round(float(x) / tv * 1000, 2) for x in hv]           # 천분율(전체 = 1000)
        out['ht'] = [round(float(x) / tt * 1000, 2) for x in ht]
        out['lo'] = float(math.exp(a)); out['hi'] = float(math.exp(b))
    return out


def inventory_path(px, net, halflife, nb=240):
    """(2026-12-26 부터 판에서 쓰지 않음 — vp/invcost.py 로 바꿈. 고치기 전 정의를 남겨 둠: 코스피 억원을 수량처럼 쌓고 칸 가운데 값으로 평단을 냈음)
    날마다 순매수(net, 단위 그대로)를 그날 가격 칸에 쌓는 평균 단가 방식 재고 → 날마다 (평단, 25%, 75%, 이익 비율, 재고).
    가격 칸은 전체 기간 로그 범위를 nb칸으로(넓은 범위면 칸이 굵어짐 — 표시는 평단·사분위만 씀)."""
    px = np.asarray(px, dtype=float); net = np.asarray(net, dtype=float)
    n = len(px); res = np.full((n, 5), np.nan)
    okp = np.isfinite(px) & (px > 0)
    if okp.sum() < 10: return res
    L = np.log(np.where(okp, px, np.nan)); a = float(np.nanmin(L)) - 1e-3; b = float(np.nanmax(L)) + 1e-3
    step = (b - a) / nb; ctr = np.exp(a + (np.arange(nb) + 0.5) * step)
    inv = np.zeros(nb); dec = 0.5 ** (1.0 / max(1.0, halflife))
    for t in range(n):
        inv *= dec
        if okp[t] and np.isfinite(net[t]) and net[t] != 0:
            i = int(min(nb - 1, max(0, (L[t] - a) // step)))
            if net[t] > 0: inv[i] += net[t]
            else:
                tot = inv.sum()
                if tot > 0: inv *= max(0.0, 1.0 + net[t] / tot)
        tot = inv.sum()
        if tot <= 0 or not okp[t]: continue
        cdf = np.cumsum(inv) / tot
        cost = float((inv * ctr).sum() / tot)
        q25 = float(ctr[min(nb - 1, int(np.searchsorted(cdf, 0.25)))]); q75 = float(ctr[min(nb - 1, int(np.searchsorted(cdf, 0.75)))])
        prof = float(inv[ctr < px[t]].sum() / tot)
        res[t] = (cost, q25, q75, prof, tot)
    return res


def atr(h, l, c, n=14):
    """평균 실제 범위(단순 이동평균, 앞쪽은 있는 만큼 — 최소 3봉)"""
    import pandas as pd
    h = np.asarray(h, float); l = np.asarray(l, float); c = np.asarray(c, float)
    pc = np.r_[np.nan, c[:-1]]
    tr = np.nanmax(np.vstack([h - l, np.abs(h - pc), np.abs(l - pc)]), axis=0)
    return pd.Series(tr).rolling(n, min_periods=min(3, n)).mean().to_numpy()


def krx_tick(p):
    p = float(p)
    return 1 if p < 2000 else 5 if p < 5000 else 10 if p < 20000 else 50 if p < 50000 else 100 if p < 200000 else 500 if p < 500000 else 1000


def cost_pct(kind, price, rules):
    """한 번 사고판 비용(%, 들어갈 때·나올 때 합) — 모의투자 연구소 잠금 규칙과 같은 값"""
    C = rules['cost']
    p = np.asarray(price, dtype=float)
    if kind == 'stock':
        c = C['stock']; tick = np.vectorize(krx_tick)(np.where(np.isfinite(p) & (p > 0), p, 1.0))
        return 2 * c['fee_pct'] + c['sell_tax_pct'] + 2 * c['slip_ticks'] * tick / p * 100
    if kind in ('fut', 'futn'):
        c = C['fut']; return 2 * c['fee_pct'] + 2 * c['slip_ticks'] * c['tick'] / p * 100
    c = C['etf']                                     # 코스피 지수 = KODEX 200 으로 셈(호가 단위 2,000원 이상 5원)
    etf_px = np.full_like(p, 82000.0)
    return 2 * c['fee_pct'] + 2 * c['slip_ticks'] * 5.0 / etf_px * 100

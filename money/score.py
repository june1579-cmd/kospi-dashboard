# -*- coding: utf-8 -*-
"""돈의 흐름 채점(2026-12-14 업그레이드 U-1211-12, 사용자 승인 12/13 — 연구소 3단계 앞당김).

맞힐 것(사용자가 정함): "외국인·기관 순매수 방향이 다음 거래일 지수 방향·시가 갭을 기준선보다 잘 맞히는가"
  예측  t일 코스피 외국인 + 기관 합계 순매수(KRX 확정, 장 마감 뒤 앎)가 + 이면 '오름', − 이면 '내림'(0 은 빼고 셈)
  실제  ① 다음 거래일 코스피 종가 방향(t+1 종가 ÷ t 종가)  ② 다음 거래일 시가 갭 방향(t+1 시가 ÷ t 종가)
  기준선 그날까지 이미 나온 실제(t 이전)에서 오른 날이 절반 이상이면 '오름', 아니면 '내림' — 늘 같은 쪽을 찍는 셈(걷기 전진)
  규칙에 맞출 숫자가 없으므로(부호만 봄) 모든 날이 '앞을 보지 않은' 시험이다.
등급  자료 부족 = 채점 250일 미만 · 관찰 = 적중률이 기준선보다 높고, 10일 묶음 부트스트랩 5% 하한도 0 위 · 미달 = 그 밖
      통과 문턱은 사용자가 아직 정하지 않아 등급은 관찰까지만(pass_rule: null — 테마 강세 U-1211-11 과 같은 꼴).
판 등급은 미리 정한 주 과제(외국인+기관, 두 실제) 줄만 본다. 외국인만·기관만은 참고 줄(등급을 판 등급에 쓰지 않음).
원자료를 추정으로 채우지 않는다: 시가가 없는 날은 갭 채점에서 빠진다.
"""
import numpy as np, pandas as pd

MIN_N = 250
BLOCK = 10
BOOT = 2000
SEED = 20261214
HONEST = '2023-01-01'   # 통합 결론의 정직한 시험 구간 시작과 같게 나눠 보여 줌
RULE = '관찰 = 채점 250일 이상이고 적중률이 기준선보다 높으며 10일 묶음 부트스트랩 5% 하한도 0 위 · 미달 = 그 밖 · 자료 부족 = 250일 미만'


def _lb5(d, rng):
    n = len(d)
    if n < 3 * BLOCK: return None
    k = int(np.ceil(n / BLOCK)); st = rng.integers(0, n - BLOCK + 1, size=(BOOT, k))
    idx = (st[:, :, None] + np.arange(BLOCK)[None, None, :]).reshape(BOOT, -1)[:, :n]
    return float(np.quantile(d[idx].mean(axis=1), 0.05))


def _eval(sig, y, dates, since=None):
    """sig·y: +1/−1 (np.nan = 빠짐). 기준선은 걷기 전진 다수 쪽."""
    ok_y = ~np.isnan(y)
    ups = np.cumsum(np.where(ok_y, y > 0, 0)); cnt = np.cumsum(ok_y.astype(int))
    prev_up = np.concatenate([[0], ups[:-1]]); prev_n = np.concatenate([[0], cnt[:-1]])
    base = np.where(prev_n > 0, np.where(prev_up * 2 >= prev_n, 1.0, -1.0), np.nan)
    m = ok_y & ~np.isnan(sig) & ~np.isnan(base)
    if since: m &= np.array([d >= since for d in dates])
    n = int(m.sum())
    if not n: return {'n': 0, 'hit': None, 'base_hit': None, 'diff_pp': None, 'lb5_pp': None, 'grade': '자료 부족'}
    h = (sig[m] == y[m]).astype(float); hb = (base[m] == y[m]).astype(float); d = h - hb
    lb = _lb5(d, np.random.default_rng(SEED + n))
    diff = float(d.mean())
    grade = '자료 부족' if n < MIN_N else ('관찰' if diff > 0 and lb is not None and lb > 0 else '미달')
    return {'n': n, 'from': [x for x, k in zip(dates, m) if k][0], 'to': [x for x, k in zip(dates, m) if k][-1],
            'hit': round(h.mean() * 100, 1), 'base_hit': round(hb.mean() * 100, 1), 'diff_pp': round(diff * 100, 2),
            'lb5_pp': None if lb is None else round(lb * 100, 2), 'grade': grade}


def build(G_kospi, ohlc_path):
    """G_kospi: 날짜(문자) 색인, '외국인'·'기관 합계' 열(조원). ohlc_path: data/idx_ohlc.csv(코스피 시가·종가)."""
    px = pd.read_csv(ohlc_path)
    px = px[px['idx'] == 'kospi'].set_index('date').sort_index()
    dates = [d for d in G_kospi.index if d in px.index]
    G = G_kospi.reindex(dates); P = px.reindex(dates)
    c = P['close'].astype(float).values; o = P['open'].astype(float).values
    nxt_c = np.append(c[1:], np.nan); nxt_o = np.append(o[1:], np.nan)
    y_dir = np.sign(nxt_c / c - 1); y_gap = np.sign(nxt_o / c - 1)
    for y in (y_dir, y_gap): y[y == 0] = np.nan
    sigs = {'외국인+기관': G['외국인'].values + G['기관 합계'].values, '외국인': G['외국인'].values, '기관 합계': G['기관 합계'].values}
    rows = []
    for nm, x in sigs.items():
        s = np.sign(np.asarray(x, float)); s[s == 0] = np.nan
        for tk, tl, y in (('dir', '다음 거래일 종가 방향', y_dir), ('gap', '다음 거래일 시가 갭 방향', y_gap)):
            rows.append({'sig': nm, 'target': tk, 'target_ko': tl, 'main': nm == '외국인+기관',
                         'all': _eval(s, y, dates), 'honest': _eval(s, y, dates, HONEST),
                         'recent250': _eval(s, y, dates, dates[-251] if len(dates) > 251 else None)})
    main = [r for r in rows if r['main']]
    gs = [r['all']['grade'] for r in main]
    grade = '자료 부족' if '자료 부족' in gs else ('관찰' if all(g == '관찰' for g in gs) else ('관찰(일부)' if '관찰' in gs else '미달'))
    last = dates[-1] if dates else None
    now = None
    if last is not None:
        v = float(G['외국인'].iloc[-1] + G['기관 합계'].iloc[-1]) if not G.iloc[-1][['외국인', '기관 합계']].isna().any() else None
        now = {'date': last, 'net_jo': None if v is None else round(v, 3), 'call': None if v is None or v == 0 else ('오름' if v > 0 else '내림'),
               'for': '다음 거래일 종가·시가 갭 방향'}
    return {'task': '외국인·기관 순매수 방향이 다음 거래일 지수 방향·시가 갭을 기준선보다 잘 맞히는가', 'set_by': '사용자(2026-12-13 승인, U-1211-12)',
            'predict': 't일 코스피 외국인 + 기관 합계 순매수 부호(장 마감 뒤 앎) → t+1 방향', 'baseline': '그때까지 실제에서 많은 쪽을 늘 찍음(걷기 전진)',
            'grade': grade, 'grade_rule': RULE, 'pass_rule': None, 'rows': rows, 'now': now, 'asof': last,
            'note': '규칙에 맞춘 숫자가 없어(부호만) 전 기간이 앞을 보지 않은 시험. 판 등급은 주 과제(외국인+기관) 두 줄로만 — 외국인만·기관만은 참고.'}

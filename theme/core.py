#!/usr/bin/env python3
"""테마 강세 — 계산 공통(실시간 수집 rt.py · 과거 계산 hist.py · 통계 analyze.py 가 같은 식을 쓴다). 2026-12-03.

묶음(세부 테마 = 네이버 테마, 업종 = KRX 지수업종)마다, 그 시각까지의 종목 값으로
  · ret     : 구성 종목 등락률의 단순 평균(%). 거래된 종목만, 한 종목은 ±30% 안으로
  · breadth : 오른 종목 비율(%)
  · value   : 거래대금 합(억원),  share = 시장 전체 거래대금에서 차지하는 비중(%)
  · conc    : 쏠림 배수 = share ÷ 평소 비중(직전 20거래일 하루 합계 기준). 평소 비중이 없으면 비움
  · flow    : (외국인 + 기관 순매수) ÷ 거래대금(%). 업종 = 거래소 업종별 투자자, 테마 = 외국인·기관 가집계 상위 종목만(받은 종목 수를 함께 적음). 없으면 비움
종합 점수(0~100) = 같은 층(테마끼리·업종끼리) 안에서의 백분위 자리를 가중 평균: 등락률 40 · 오른 종목 비율 20 · 쏠림 25 · 수급 15 (없는 항목은 빼고 나머지로 다시 나눔)
판정: 강세 = 점수 80 이상 + 시장 평균보다 1%p 이상 높음 + 등락률 0 초과 / 상대 강세 = 점수 80 이상 + 1%p 이상 높지만 등락률 0 이하(덜 내림)
      약세 = 점수 20 이하 + 시장 평균보다 1%p 이상 낮음 + 등락률 0 미만 / 상대 약세 = 같은 조건이지만 등락률 0 이상(덜 오름) / 나머지 = 보통.  거래된 구성 종목이 3개 미만이면 판정하지 않는다.
강세 구간(에피소드) = 강세 판정이 이어진 시간. 중간에 10분 이하로 끊긴 것은 이어진 것으로 본다.
"""
import bisect, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
W = {'ret': 0.40, 'breadth': 0.20, 'conc': 0.25, 'flow': 0.15}
STRONG, WEAK, REL = 80.0, 20.0, 1.0
GAP_MIN = 10            # 강세가 이만큼(분) 이하로 끊기면 같은 구간
MIN_TRADED = 3


def load_map(path=None):
    M = json.load(open(path or os.path.join(HERE, 'data', 'themes.json'), encoding='utf-8'))
    G = []                                              # (묶음 id, 층 T/S, 이름, 종목들)
    for t in M['themes']: G.append((t['id'], 'T', t['name'], t['codes']))
    for s in M['sectors']: G.append((s['id'], 'S', ('코스피 ' if s['mk'] == 'K' else '코스닥 ') + s['name'], s['codes']))
    return M, G


def pct_rank(vals):
    """값들의 백분위 자리(0~100, 같은 값은 가운데 자리). None 은 None"""
    xs = sorted(v for v in vals if v is not None); n = len(xs)
    if n < 2: return [None if v is None else 50.0 for v in vals]
    out = []
    for v in vals:
        if v is None: out.append(None); continue
        lo = bisect.bisect_left(xs, v); hi = bisect.bisect_right(xs, v)
        out.append(100.0 * ((lo + hi) / 2 - 0.5) / (n - 1) if n > 1 else 50.0)
    return [None if o is None else max(0.0, min(100.0, o)) for o in out]


def compute(snap, G, base=None, flow=None, universe=None):
    """snap = {코드: (등락률 %, 누적 거래대금 원)} — 거래대금이 0 인 종목은 '거래 전'으로 본다.
    base = {묶음: 평소 비중 %}, flow = {묶음: (순매수 억원, 받은 종목 수 또는 None)}, universe = 시장 합계에 넣을 종목(없으면 snap 전부)
    → (시장 요약, {묶음: 지표 dict})"""
    tr = {c: v for c, v in snap.items() if v[1] and v[1] > 0 and v[0] is not None and (universe is None or c in universe)}
    tot = sum(v[1] for v in tr.values())
    n = len(tr)
    mret = (sum(max(-30.0, min(30.0, v[0])) for v in tr.values()) / n) if n else None
    mkt = {'n': n, 'ret': None if mret is None else round(mret, 3), 'value_eok': round(tot / 1e8, 1),
           'up': sum(1 for v in tr.values() if v[0] > 0), 'down': sum(1 for v in tr.values() if v[0] < 0)}
    rows = {}
    for gid, layer, name, codes in G:
        ms = [(c, tr[c]) for c in codes if c in tr]
        if len(ms) < MIN_TRADED: continue
        rs = [max(-30.0, min(30.0, v[0])) for _, v in ms]; val = sum(v[1] for _, v in ms)
        share = 100.0 * val / tot if tot else None
        b = (base or {}).get(gid)
        f = (flow or {}).get(gid)
        lead = sorted(ms, key=lambda x: -(x[1][1] * max(x[1][0], 0.0)))[:3]      # 주도 종목 = 오른 폭 × 거래대금이 큰 순
        rows[gid] = {'layer': layer, 'n': len(ms), 'N': len(codes), 'ret': sum(rs) / len(rs), 'breadth': 100.0 * sum(1 for r in rs if r > 0) / len(rs),
                     'value': val / 1e8, 'share': share, 'conc': (share / b) if (b and share is not None and b > 0) else None,
                     'flow': (100.0 * f[0] / (val / 1e8)) if (f and val > 0 and f[0] is not None) else None, 'flow_eok': f[0] if f else None, 'flow_n': f[1] if f else None,
                     'lead': [c for c, v in lead if v[0] > 0]}
    for layer in ('T', 'S'):
        ids = [g for g in rows if rows[g]['layer'] == layer]
        pr = {k: pct_rank([rows[g][k] for g in ids]) for k in W}
        for i, g in enumerate(ids):
            num = den = 0.0
            for k, w in W.items():
                if pr[k][i] is not None: num += w * pr[k][i]; den += w
            r = rows[g]; r['score'] = num / den if den else None
            rel = r['ret'] - mret if mret is not None else None; r['rel'] = rel
            st = 0
            if r['score'] is not None and rel is not None:
                if r['score'] >= STRONG and rel >= REL: st = 2 if r['ret'] > 0 else 1
                elif r['score'] <= WEAK and rel <= -REL: st = -2 if r['ret'] < 0 else -1
            r['state'] = st                               # 2 강세 · 1 상대 강세(덜 내림) · 0 보통 · -1 상대 약세(덜 오름) · -2 약세
    return mkt, rows


def hm2min(s):
    return int(s[:2]) * 60 + int(s[3:5]) if ':' in s else int(s[:2]) * 60 + int(s[2:4])


def min2hm(m):
    return f'{m // 60:02d}:{m % 60:02d}'


def episodes(times, states, gap=GAP_MIN, strong=(2,)):
    """times = 분(자정부터) 오름차순, states = 그 시각 판정 → 강세 구간 [(시작 분, 끝 분)] (끝 = 마지막으로 강세였던 시각)"""
    out = []; s = e = None
    for t, st in zip(times, states):
        if st in strong:
            if s is None: s = e = t
            elif t - e <= gap: e = t                      # 끊긴 시간이 gap 이하면 같은 구간
            else: out.append((s, e)); s = e = t
    if s is not None: out.append((s, e))
    return out


BUCKETS = [(0, 540, 'pre'), (540, 570, '0900'), (570, 600, '0930'), (600, 660, '10'), (660, 720, '11'), (720, 780, '12'), (780, 840, '13'), (840, 900, '14'), (900, 931, '15'), (931, 1440, 'after')]   # 15:30 눈금은 정규장에 넣는다
BUCKET_KO = {'pre': '개장 전(~09:00)', '0900': '09:00~09:30', '0930': '09:30~10:00', '10': '10시대', '11': '11시대', '12': '12시대', '13': '13시대', '14': '14시대', '15': '15:00~15:30', 'after': '15:30 이후'}


def bucket(mn):
    for a, b, k in BUCKETS:
        if a <= mn < b: return k
    return 'after'


def sess_end_of(mn):
    """그 시각이 속한 구간의 끝(분): 개장 전 → 09:00, 정규장 → 15:30, 그 뒤 → 20:00"""
    return 540 if mn < 540 else (930 if mn <= 930 else 1200)


class Survival:
    """과거 강세 기록으로, 지금 강세인 묶음이 앞으로 얼마나 더 이어질지 본다.
    table = {층: {시각 칸: {이미 이어진 시간 띠 s·m·l: {'e': [남은 시간 5분 칸별 '강세가 끝난' 사례 수 × 80], 'z': [같은 칸별 '구간 끝까지 가서 더 볼 수 없는' 사례 수 × 80], 'n': 사례 수}}}}
    사례 하나 = '과거 어느 날 그 시각 칸의 5분 눈금에서 강세였던 묶음 하나'. 구간 끝(09:00·15:30·20:00)에 걸려 끝을 못 본 사례는 '그때까지는 이어졌다'로만 쓴다
    (카플란-마이어 방식 — 장 마감이 가까운 눈금이 섞여도 확률이 낮게 치우치지 않는다)."""
    def __init__(self, table, min_n=30):
        self.t = table or {}; self.min_n = min_n

    def look(self, layer, now_min, dur_min, sess_end, score=None):
        """→ {'n', 'band', 'p30'·'p60': 30·60분 뒤에도 강세일 확률(%, 구간 끝을 넘으면 None), 'pend': 구간 끝까지 갈 확률(%), 'med': 남은 시간 가운데 값(분), 'end': 예상 종료 시각}  사례가 모자라면 None
        칸 = 이미 이어진 시간 띠(s 30분 미만·m 90분 미만·l 그 이상) + 점수 띠(h 90 이상·o 그 밑). 사례가 30건 미만이면 같은 점수 띠 전체 → 그 시각 칸 전체 순으로 넓힌다
        (점수 띠는 2026-12-04 추가: 과거 20일에서 60분 뒤에도 강세였던 비율이 90점 이상은 80~95%, 80~90점은 53~70%로 크게 달랐다)."""
        cells = ((self.t.get(layer) or {}).get(bucket(now_min)) or {})
        sb = 'h' if (score is not None and score >= 90) else 'o'
        band = ('s' if dur_min < 30 else ('m' if dur_min < 90 else 'l')) + sb
        c = cells.get(band)
        if not c or c['n'] < self.min_n:
            for pick, name in ((lambda k: k.endswith(sb), 'x' + sb), (lambda k: True, 'all')):
                e = [0] * 80; z = [0] * 80; n = 0
                for k, x in cells.items():
                    if not pick(k): continue
                    n += x['n']; e = [a + b for a, b in zip(e, x['e'])]; z = [a + b for a, b in zip(z, x['z'])]
                c = {'e': e, 'z': z, 'n': n}; band = name
                if n >= self.min_n: break
        n = c['n']
        if n < self.min_n: return None
        left = max(0, sess_end - now_min); S = [1.0]; risk = n       # S[i] = 남은 시간이 5·i 분 이상일 확률
        for i in range(80):
            S.append(S[-1] * (1.0 - c['e'][i] / risk) if risk > 0 else S[-1]); risk -= c['e'][i] + c['z'][i]
        p = lambda m: None if m > left else round(100.0 * S[m // 5], 1)
        k = left // 5; med = left
        for i in range(1, k + 1):
            if S[i] < 0.5: med = (i - 1) * 5; break
        return {'n': n, 'band': band, 'p30': p(30), 'p60': p(60), 'pend': round(100.0 * S[min(80, k)], 1), 'med': med, 'end': min2hm(min(sess_end, now_min + med))}

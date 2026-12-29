# 통합 결론 — 지수 방향을 다루는 모든 판의 분석 결과를 같은 잣대로 채점하고 하나의 확률로 합친다.
# (2026-12-02 사용자 요청: "지수예측 분석을 전부 평가하고 확률을 기록 … 1초 뒤 ~ 10일 뒤까지 예측 … 매초 계산되며 갱신")
#   python verdict/build.py                     일 단위(1~10거래일 뒤) 계산 + 기록 + 채점 → docs/verdict/data/
#   python verdict/build.py --bars _bars --flow _flow   초·분 단위 판(verdict/micro.py)까지
# 규칙: 원자료를 추정으로 채우지 않는다(없는 값은 '아직 없음'·'확인 불가'). 같은 입력이면 같은 결과(시드 고정). KRX·금투협에 로그인하지 않는다(저장소 파일만 읽음 — 간밤 미국 마감 직후 값만 verdict/us_fast.py 가 공개 일봉을 따로 받아 파일로 둔다).
# 뺀 것(사용자 지정): 장중 도달 확률(reach/)의 확률표, 연구소 조합(lab_sig·갈래 A~U). 실시간 시세 중계(rtrelay)는 시세 통로로만 쓴다.
import argparse, csv, hashlib, json, math, os, sys
from datetime import datetime, timedelta, timezone, date as Date
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'docs', 'verdict', 'data'); LOGD = os.path.join(ROOT, 'verdict', 'data')
KST = timezone(timedelta(hours=9)); SEED = 20261202
HS = list(range(1, 11)); SPLIT = '2023-01-01'      # 가중치 산정 구간(이 날 전) / 보류 구간(이 날부터)
P = lambda *a: os.path.join(ROOT, *a)
logit = lambda p: np.log(p / (1 - p)); expit = lambda x: 1 / (1 + np.exp(-x))
ncdf = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))


def ninv(p):
    """표준정규 분위수(이분법 — 외부 의존 없이 같은 값)"""
    lo, hi = -8.0, 8.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if ncdf(mid) < p: lo = mid
        else: hi = mid
    return (lo + hi) / 2


def rd(path, **kw):
    try: return pd.read_csv(path, encoding='utf-8-sig', **kw)
    except Exception as e:
        print('읽지 못함', os.path.relpath(path, ROOT), type(e).__name__, str(e)[:80]); return None


def exp_rank(x):
    """그날 값이 그 전까지의 값들 가운데 몇 % 자리인지(과거만 봄). 과거 60개 미만이면 빈칸."""
    x = np.asarray(x, float); r = np.full(len(x), np.nan); past = []
    import bisect
    for i, v in enumerate(x):
        if np.isnan(v): continue
        if len(past) >= 60: r[i] = bisect.bisect_left(past, v) / len(past)
        bisect.insort(past, v)
    return r


def to_bins(x, kind):
    """판의 값 → 칸 번호(-1 = 값 없음). cont: 과거 대비 자리 5칸 · state: 값 그대로"""
    x = np.asarray(x, float); b = np.full(len(x), -1, int)
    if kind == 'cont':
        r = exp_rank(x); ok = ~np.isnan(r); b[ok] = np.minimum((r[ok] * 5).astype(int), 4)
    else:
        ok = ~np.isnan(x); vals = sorted(set(x[ok].tolist())); m = {v: i for i, v in enumerate(vals)}
        b[ok] = [m[v] for v in x[ok]]
    return b


def wf_prob(b, y, h, m=8.0, min_all=250, min_src=120):
    """걷기 전진 조건부 확률: t일의 확률은 t−h일까지 끝난 사례(결과가 이미 나온 것)만으로 센다.
    겹치는 구간(h일)만큼 표본을 줄여(÷h) 기준선 쪽으로 당긴다. 돌려주는 것: p, base(그때까지의 상승 비율), 그 칸의 사례 수"""
    n = len(y); yv = ~np.isnan(y); y0 = np.where(yv, y, 0.0)
    cK = np.cumsum(y0); cN = np.cumsum(yv.astype(float))
    lag = lambda c: np.concatenate([np.zeros(h), c[:-h]]) if h < n else np.zeros(n)
    aK, aN = lag(cK), lag(cN)
    base = np.where(aN >= min_all, aK / np.maximum(aN, 1), np.nan)
    p = np.full(n, np.nan); cnt = np.zeros(n)
    srcN = lag(np.cumsum(((b >= 0) & yv).astype(float)))
    for c in sorted(set(b[b >= 0].tolist())):
        sel = (b == c)
        K = lag(np.cumsum(np.where(sel & yv, y0, 0.0))); N = lag(np.cumsum((sel & yv).astype(float)))
        pc = (K / h + m * base) / (N / h + m)
        p[sel] = pc[sel]; cnt[sel] = N[sel]
    p[(srcN < min_src) | np.isnan(base)] = np.nan
    return p, base, cnt


def rng_for(*key):
    """부르는 순서와 상관없이 같은 칸이면 같은 난수(판을 더하거나 빼도 다른 칸의 값이 흔들리지 않게)"""
    return np.random.default_rng(int(hashlib.sha256(('|'.join(map(str, key)) + f'|{SEED}').encode()).hexdigest()[:12], 16))


def block_se(d, L, rng, reps=1000):
    n = len(d)
    if n < 3 * L: return np.nan
    k = int(math.ceil(n / L)); starts = rng.integers(0, n - L + 1, size=(reps, k))
    idx = (starts[:, :, None] + np.arange(L)[None, None, :]).reshape(reps, -1)[:, :n]
    return float(d[idx].mean(axis=1).std(ddof=1))


def skill(p, base, y, mask, h, key):
    """기준선(그때까지의 상승 비율) 대비 실력. BSS > 0 이면 기준선보다 낫다. t = 평균 개선 ÷ (1.645 × 묶음 부트스트랩 표준오차) — t ≥ 1 이면 한쪽 5% 유의.
    가중 s = t − 1 을 0~1 로 자름: 5% 유의 전에는 0, 그 두 배(t ≥ 2)에서 1. 판 여러 개 × 지평 10개를 한꺼번에 보므로 우연히 통과하는 칸을 줄이려고 문턱을 높게 둔다."""
    ok = mask & ~np.isnan(p) & ~np.isnan(y) & ~np.isnan(base)
    n = int(ok.sum())
    if n < 60: return {'n': n, 'bss': None, 's': 0.0, 'acc': None, 'acc_base': None, 'note': '표본 부족(60 미만)'}
    pp, bb, yy = p[ok], base[ok], y[ok]
    d = (bb - yy) ** 2 - (pp - yy) ** 2
    bs_b = float(((bb - yy) ** 2).mean()); bss = float(d.mean() / bs_b) if bs_b > 0 else 0.0
    se = block_se(d, max(10, 2 * h), rng_for(*key)); t = float(d.mean() / (1.645 * se)) if se and se > 0 else 0.0
    s = 0.0 if bss <= 0 else float(min(1.0, max(0.0, t - 1.0)))
    acc = float(((pp > 0.5) == (yy > 0.5)).mean()); accb = float(((bb > 0.5) == (yy > 0.5)).mean())
    return {'n': n, 'bss': round(bss * 100, 2), 's': round(s, 3), 'acc': round(acc * 100, 1), 'acc_base': round(accb * 100, 1), 't': round(t, 2)}


def pool(devs, base, svec, rho=None):
    """로그 오즈 합치기: 기준선 + Σ s_i × (판의 로그 오즈 − 기준선 로그 오즈) ÷ (1 + ρ(K−1)).
    ρ = 실력이 있는 판들끼리 평균 상관(같은 얘기를 여러 번 세지 않게). K = 그날 값이 있는 실력 판 수
    rho 를 주면 다시 세지 않고 그 값을 쓴다(2026-12-25 U-1225-3 그림자 값 p_flip — 같은 tk·h 의 pool 이 낸 ρ 고정)"""
    ids = [i for i, s in enumerate(svec) if s > 0]
    n = len(base)
    if not ids: return base.copy(), (0.0 if rho is None else float(rho)), np.zeros(n)
    D = np.vstack([devs[i] for i in ids]); V = ~np.isnan(D)
    fixed = rho is not None; rho = float(rho) if fixed else 0.0
    if len(ids) > 1 and not fixed:
        cs = []
        for a in range(len(ids)):
            for c in range(a + 1, len(ids)):
                ok = V[a] & V[c]
                if ok.sum() >= 120 and D[a, ok].std() > 0 and D[c, ok].std() > 0: cs.append(np.corrcoef(D[a, ok], D[c, ok])[0, 1])
        rho = float(min(0.9, max(0.0, np.mean(cs)))) if cs else 0.0
    K = V.sum(axis=0); W = np.array([svec[i] for i in ids])[:, None]
    tot = np.where(V, D, 0.0) * W
    L = logit(np.clip(base, 0.02, 0.98)) + tot.sum(axis=0) / (1 + rho * np.maximum(K - 1, 0))
    return np.clip(expit(L), 0.02, 0.98), rho, K


def night20_cache(bars_dir, path):
    """야간선물 첫 2시간(18:00~20:05) 등락(주간 선물 종가 대비 %)의 날짜별 값. 1분봉(reach-bars 가지)이 있을 때 다시 만들어 verdict/data/night20.csv 에 둔다.
    정의는 장중 도달 확률 20:10판의 입력값과 같다(reach/intra.py n20) — 확률표가 아니라 원자료만 쓴다."""
    import glob
    old = rd(path) if os.path.exists(path) else None; out = dict(zip(old.date, old.n20)) if old is not None and len(old) else {}
    fn = sorted(glob.glob(os.path.join(bars_dir, 'bars', 'n20', '*.csv.gz'))) if bars_dir else []; ff = (sorted(glob.glob(os.path.join(bars_dir, 'bars', 'fut', '*.csv.gz'))) + sorted(glob.glob(os.path.join(bars_dir, 'bars', 'futn', '*.csv.gz')))) if bars_dir else []   # 2026-12-08 U-1208-1: futn = 분기 만기일의 다음 분기물 주간 끝 분봉
    if fn and ff:
        N = pd.concat([pd.read_csv(x, dtype={'code': str}) for x in fn], ignore_index=True); F = pd.concat([pd.read_csv(x, dtype={'code': str}) for x in ff], ignore_index=True)
        N['time'] = N.time.astype(int); F['time'] = F.time.astype(int); FG = {k: g for k, g in F.groupby(['date', 'code'])}
        for d, g in N.groupby('date'):
            g = g[g.time <= 200500].sort_values('time')
            if not len(g) or g.time.iloc[-1] < 195000: continue
            f = FG.get((d, g.code.iloc[-1]))
            if f is None or not len(f): continue
            fc = f.sort_values('time').c.iloc[-1]
            if fc and fc > 0: out[d] = round(100 * (float(g.c.iloc[-1]) / float(fc) - 1), 4)
        pd.DataFrame(sorted(out.items()), columns=['date', 'n20']).to_csv(path, index=False)
    return out


def next_days(d0, n, hol):
    out = []; d = Date.fromisoformat(d0)
    while len(out) < n:
        d += timedelta(days=1)
        if d.weekday() < 5 and d.isoformat() not in hol: out.append(d.isoformat())
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--bars', default=''); ap.add_argument('--flow', default=''); ap.add_argument('--no-log', action='store_true'); ap.add_argument('--asof', default='', help='시험용: 이 날까지의 자료만 쓴 것처럼 계산(기록하지 않음)'); ap.add_argument('--out', default=''); ap.add_argument('--force', action='store_true', help='값이 안 바뀌어도 파일을 다시 씀')
    a = ap.parse_args(); os.makedirs(OUT, exist_ok=True); os.makedirs(LOGD, exist_ok=True)
    now = datetime.now(KST); notes = []
    mk = rd(P('out', 'market_daily.csv')); mk = mk[mk.kospi.notna()].reset_index(drop=True)
    if a.asof: mk = mk[mk.date <= a.asof].reset_index(drop=True); a.no_log = True
    dates = mk.date.tolist(); n = len(dates); D0 = dates[-1]; di = {d: i for i, d in enumerate(dates)}
    al = lambda df, col, key='date': (df.drop_duplicates(key).set_index(key)[col].reindex(dates).to_numpy(float) if df is not None and col in df else np.full(n, np.nan))
    hol = set(json.load(open(P('pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays', [])) if os.path.exists(P('pkg', 'holidays_kr.json')) else set()
    fut_days = next_days(D0, 10, hol)

    # ---------- 대상 지수
    kf = rd(P('docs', 'fo', 'data', 'kr_fut.csv'))
    tg = {'kospi': ('코스피', mk.kospi.to_numpy(float)), 'k200': ('코스피200', al(kf, 'k200')), 'kosdaq': ('코스닥', mk.kosdaq.to_numpy(float))}
    labels = {}
    for tk, (_, c) in tg.items():
        for h in HS:
            y = np.full(n, np.nan); y[:-h] = np.where(np.isnan(c[h:]) | np.isnan(c[:-h]), np.nan, (c[h:] > c[:-h]).astype(float)); labels[tk, h] = y

    # ---------- 판(자료원) — 값은 그날 장 마감 뒤 알 수 있는 것만. hs = 평가하는 지평(거래일)
    S = []   # dict(id,name,board,kind,x,hs,asof,now_txt,why)
    LAG = '금투협 자료(신용·예탁금·반대매매)가 다음 영업일에 들어와 그날 값이 나중에 바뀌므로, 확정된 전 거래일 값으로 채점·반영(하루 늦춤)'
    def add(id, name, board, kind, x, hs=HS, txt=None, how='', hind='', on=False, lag=0):
        x0 = np.asarray(x, float); x = x0.copy(); fm = lambda v: None if np.isnan(v) else (txt(v) if txt else f'{v:g}')
        if lag: x[lag:] = x0[:-lag]; x[:lag] = np.nan
        last = np.where(~np.isnan(x))[0]; asof = dates[last[-1]] if len(last) else None
        now_txt = fm(x[-1]) if not lag else (None if np.isnan(x[-1]) else f'{fm(x[-1])}(확정된 전 거래일 값)' + (f' · 오늘 잠정 {fm(x0[-1])}' if not np.isnan(x0[-1]) else ''))
        S.append({'id': id, 'name': name, 'board': board, 'kind': kind, 'x': x, 'hs': hs, 'asof': asof, 'how': how + (' · ' + LAG if lag else ''), 'hind': hind, 'on': on, 'lag': lag, 'now_txt': now_txt})
    q = rd(P('out', 'q_daily.csv'))
    add('q_up', '10일 상승 확률(부스팅)', '코스피 대시보드 · 정밀 검증', 'cont', al(q, 'p_up'), txt=lambda v: f'{v * 100:.1f}%', how='q_daily.p_up — 과거 대비 자리 5칸', lag=1)
    add('q_risk', '5일 내 급락·청산 확률(부스팅)', '코스피 대시보드 · 정밀 검증', 'cont', al(q, 'p_risk'), txt=lambda v: f'{v * 100:.1f}%', how='q_daily.p_risk — 과거 대비 자리 5칸', lag=1)
    if q is not None:
        rg = {'상승 추세': 0, '횡보': 1, '하락 추세': 2, '고변동 청산': 3}; rgi = {v: k for k, v in rg.items()}
        add('regime', '코스피 국면', '코스피 대시보드 · 9. 결론', 'state', al(q.assign(r=q.regime.map(rg)), 'r'), txt=lambda v: rgi.get(int(v), '?'), how='q_daily.regime 네 국면', lag=1)
    cb = rd(P('out', 'combo.csv')); ud = lambda v: '상승 쪽' if v > 0 else '하락 쪽'
    add('t_fast', '큰 흐름 · 빠른 전환', '코스피 대시보드 · 큰 흐름', 'state', al(cb, 'fast'), txt=ud, how='combo.fast(2015~2023에서 고른 규칙)')
    add('t_ema67', '큰 흐름 · 67일선', '코스피 대시보드 · 큰 흐름', 'state', al(cb, 'ema67'), txt=ud, how='combo.ema67(고정 규칙)')
    add('t_vote3', '큰 흐름 · 3개 다수결', '코스피 대시보드 · 큰 흐름', 'state', al(cb, 'vote3'), txt=ud, how='combo.vote3(고정 규칙)')
    tc = rd(P('out', 'trend_champ.csv'))
    if tc is not None:
        tc = tc.drop_duplicates('date').set_index('date').reindex(dates); cols = [c for c in tc.columns if c.startswith('y')]
        M = tc[cols].to_numpy(float); yr = np.array([int(d[:4]) for d in dates]); own = np.array([[int(c[1:]) == y for c in cols] for y in yr])
        Mx = np.where(own, np.nan, M); share = np.nanmean(Mx > 0, axis=1); share[np.isnan(Mx).all(axis=1)] = np.nan
        add('champ', "큰 흐름 · '그해 1위' 합의(그해 것 제외)", '코스피 대시보드 · 큰 흐름', 'cont', share, txt=lambda v: f'상승 쪽 {v * 100:.0f}%', how='trend_champ 12줄 중 그해에 맞춘 줄을 뺀 나머지의 상승 비율(사후 선택 줄 제외)')
    fp = rd(P('out', 'fpanic.csv')); add('fpanic', '외국인 투매 신호', '코스피 대시보드 · 외국인 투매', 'state', al(fp, 'on'), txt=lambda v: '켜짐' if v > 0 else '꺼짐', how='fpanic.on')
    alr = rd(P('out', 'alarms.csv'))
    if alr is not None:
        for side, nm in (('매수', 'sig_buy'), ('매도', 'sig_sell')):
            x = np.zeros(n); x[:di.get(alr.date.min(), 0)] = np.nan
            for d in alr[alr.side == side].date:
                if d in di: x[di[d]:di[d] + 5] = 1.0          # 신호일부터 5거래일 동안 '최근 신호 있음'
            add(nm, f'대시보드 {side} 신호(최근 5거래일)', '코스피 대시보드 · 매매 신호', 'state', x, txt=lambda v: '있음' if v > 0 else '없음', how='alarms.csv 신호일부터 5거래일(대시보드도 신호 다음 날 종가를 진입가로 봄)', lag=1)
    re = rd(P('out', 'reentry.csv'))
    if re is not None and len(re):
        x = np.full(n, np.nan); re = re.sort_values('date')
        for d, st in zip(re.date, re.state):
            if d in di: x[di[d]:] = 1.0 if st == '보유' else 0.0
        add('reentry', '재진입 조합 상태(보유·현금)', '코스피 대시보드 · 재진입', 'state', x, txt=lambda v: '보유' if v > 0 else '현금', how='reentry.csv 상태를 다음 변경일까지 이어 붙임', hind='규칙을 과거 전체를 보고 고름(기다리는 날 10→20, 2026-12-02) — 채점만 하고 합치지 않음')
    vr = rd(P('out', 'vrp_sig.csv'))
    if vr is not None and len(vr):
        x = np.zeros(n); x[:di.get(vr.cond.min(), 0)] = np.nan
        for c0 in vr.cond:
            if c0 in di: x[di[c0]:di[c0] + 20] = 1.0
        add('vrp', 'VIX − 실현 변동성 상위 20% 신호', '선물옵션 · 10절', 'state', x, txt=lambda v: '보유 구간' if v > 0 else '해당 없음', how='vrp_sig 조건일부터 20거래일')
    isc = rd(P('docs', 'data', 'ind_scores.csv'))
    add('ind_trade', '지표 매매 점수', '코스피 대시보드 · 선행 지표', 'cont', al(isc, 'trade_score'), txt=lambda v: f'{v:+.1f}', how='ind_scores.trade_score(2026년분만 있음)', lag=1)
    add('ind_risk', '지표 위험 점수', '코스피 대시보드 · 선행 지표', 'cont', al(isc, 'risk_score'), txt=lambda v: f'{v:.1f}', how='ind_scores.risk_score(2026년분만 있음)', lag=1)
    # 밤사이 판(on=True): 값이 기준일 장 마감 뒤 ~ 다음 날 아침 사이에 생긴다. 장이 열리면 시가에 반영되므로 '남은 구간 기울기'에서는 뺀다
    am = rd(P('out', 'am_daily.csv'))
    add('am', '애프터마켓 등락(대형50)', '코스피 대시보드 · 애프터마켓 → 다음 날', 'cont', al(am, 'am_cw_top50') * 100, on=True, txt=lambda v: f'{v:+.2f}%', how='am_daily.am_cw_top50 — 20:23 확정 실행 뒤 생김')
    nf = rd(P('out', 'night_fut.csv'))
    xn = al(nf, 'night_pct').copy(); early = {}
    try:
        pj = json.load(open(P('docs', 'reach', 'data', 'pre.json'), encoding='utf-8')); pf = pj.get('features') or {}
        if pj.get('for_date') == fut_days[0] and not a.asof: early = {k_: pf.get(k_) for k_ in ('night', 'us_on', 'c', 'fc')}; early['built'] = pj.get('built')
    except Exception: pass
    # 2026-12-05 사용자 요청 "쓰이는 자료는 실시간으로 최대한 빠르게 추가": 기준일 밤 야간장(18:00~다음 날 06:00)이 끝난 값을 08:23 코스피 대시보드 수집까지 기다리지 않는다.
    #   먼저 온 것부터: ① 코스피 대시보드 확정(night_fut, 평일 08:23) ② 선물옵션이 받은 한국투자 1분봉 06:00 끝 값(fo/data/night_hourly.csv h30, 06:37 화~토)
    #   ③ 06:50판 입력값(pre.json, 평일 06:32) ④ 야간 실시간 중계가 마감 직후 적은 끝 값(intraday-flow 가지 _night.csv 의 bar=300000 줄, 06:02 화~토 — 가장 빠름).
    #   뒤에 더 확정된 값이 오면 그 값으로 바뀐다. 끝나지 않은 야간장의 값은 넣지 않는다(추정으로 채우지 않음).
    #   (그 전에는 ①③뿐이라 금요일 밤 야간장 값이 토요일~월요일 아침 사이에 들어올 길이 없었다 — 12/5(토) 간밤 미국 −1.47% 만 반영돼 12/7 상승 26.3% 로 나온 원인)
    if np.isnan(xn[-1]) and not a.asof:
        nh = rd(P('fo', 'data', 'night_hourly.csv')) if os.path.exists(P('fo', 'data', 'night_hourly.csv')) else None
        if nh is not None and len(nh) and 'h30' in nh:
            r_ = nh.drop_duplicates('date', keep='last').set_index('date'); v_ = pd.to_numeric(r_['h30'], errors='coerce').get(D0, np.nan)
            if not np.isnan(v_): xn[-1] = float(v_); notes.append(f"야간선물 마감 값은 한국투자 1분봉 06:00 끝 값({r_['asof'].get(D0, '')} 수집)을 먼저 씀 — 코스피 대시보드 확정(08:23)이 오면 그 값으로 바뀜")
    if early.get('night') is not None and np.isnan(xn[-1]): xn[-1] = float(early['night']); notes.append(f"야간선물 값은 06:50판({early.get('built')}) 것을 먼저 씀")
    if np.isnan(xn[-1]) and not a.asof and a.flow:
        try:
            fl = list(csv.DictReader(open(os.path.join(a.flow, 'flow', D0[:7], D0 + '_night.csv'), encoding='utf-8')))
            fin = [r_ for r_ in fl if (r_.get('bar') or '') >= '300000' and r_.get('pct') not in (None, '')]
            if fin: xn[-1] = float(fin[-1]['pct']); notes.append(f"야간선물 마감 값은 야간 실시간 중계가 마감 직후 적은 끝 값({fin[-1]['ts'][5:16]})을 먼저 씀 — 06:37 한국투자 1분봉·08:23 확정 값이 오면 그 값으로 바뀜")
        except FileNotFoundError: pass
        except Exception as e: print('야간 분 기록을 읽지 못함', type(e).__name__, str(e)[:80])
    add('night', '야간선물 등락', '코스피 대시보드 · 야간선물', 'cont', xn, on=True, txt=lambda v: f'{v:+.2f}%', how='night_fut.night_pct(평일 08:23 확정) — 그 전에는 먼저 온 값: 야간 실시간 중계의 마감 직후 끝 값(06:02) → 한국투자 1분봉 06:00 끝 값(06:37) · 06:50판 입력값(06:32)')
    n20 = night20_cache(a.bars, os.path.join(LOGD, 'night20.csv')); x20 = np.array([n20.get(d, np.nan) for d in dates], float)
    try:
        b20 = json.load(open(P('docs', 'reach', 'data', 'b2010.json'), encoding='utf-8')); v20 = (b20.get('observed') or {}).get('야간선물 20시(주간 종가 대비 %)')
        if b20.get('base_date') == D0 and v20 is not None and np.isnan(x20[-1]): x20[-1] = float(v20)      # 오늘 저녁 값(20:07 수집) — 1분봉이 더해지기 전
    except Exception: pass
    add('night20', '야간선물 20시(첫 2시간) 등락', '야간선물 18:00~20:05 · 원자료만', 'cont', x20, on=True, txt=lambda v: f'{v:+.2f}%', how='reach-bars 가지 bars/n20 ÷ 주간 선물 종가(verdict/data/night20.csv) · 오늘 값은 20:07 수집분(b2010.json 의 입력값) — 확률표는 쓰지 않음')
    u2 = rd(P('docs', 'fo', 'data', 'us2kr_pts.csv')); us = np.full(n, np.nan)
    if u2 is not None:
        um = dict(zip(u2.date, u2.us_on))
        for i in range(n - 1): us[i] = um.get(dates[i + 1], np.nan)      # us2kr_pts 의 행은 '그날 장' 기준 — 전 거래일 저녁 값으로 당겨 놓는다
    T = {}
    try: T = json.load(open(P('docs', 'fo', 'data', 'tables.json'), encoding='utf-8'))
    except Exception as e: notes.append('선물옵션 tables.json 을 읽지 못함 — 간밤 미국 장 값 확인 불가')
    nowu = (T.get('us2kr_now') or [{}])[0]
    if nowu.get('kr_date') == D0 and nowu.get('us_on') is not None: us[-1] = float(nowu['us_on'])
    if np.isnan(us[-1]) and early.get('us_on') is not None: us[-1] = float(early['us_on']); notes.append(f"간밤 미국 값은 06:50판({early.get('built')}) 것을 먼저 씀")
    if np.isnan(us[-1]) and not a.asof:           # 2026-12-05: 뉴욕 장 마감 직후 잠정 값(verdict/us_fast.py — 이 계산 바로 앞에서 받음). 선물옵션 06:37 확정 값이 오면 위에서 그 값이 먼저 잡힌다
        try:
            uf = json.load(open(os.path.join(LOGD, 'us_fast.json'), encoding='utf-8'))
            if uf.get('kr_date') == D0 and uf.get('us_on') is not None: us[-1] = float(uf['us_on']); notes.append(f"간밤 미국 값은 뉴욕 장 마감 직후 잠정 값({uf.get('asof', '')} · 야후)을 먼저 씀 — 선물옵션 확정(06:37)이 오면 그 값으로 바뀜")
        except FileNotFoundError: pass
        except Exception as e: print('us_fast.json 을 읽지 못함', type(e).__name__, str(e)[:80])
    add('us_on', '간밤 S&P500 등락', '선물옵션 · 미국 → 한국', 'cont', us, on=True, txt=lambda v: f'{v:+.2f}%', how='us2kr_pts.us_on(지난 날) · tables.json us2kr_now(오늘, 06:37 확정) — 그 전에는 뉴욕 장 마감 직후 잠정 값(verdict/us_fast.py, 06:02 무렵)')
    # 2026-12-08 사용자 요청 "미국장 운영시간 변화로 업그레이드": 미국 거래소 23시간 거래(2026-12-07~)로 한국 장중에도 미국 주식이 거래된다(야간 세션, 한국 11:00~18:00).
    #   기준일 한국 15:30 시점의 나스닥100 ETF(QQQ) 값 ÷ 앞 미국 거래일 정규장 공식 종가 − 1. 기준일 장 마감 때 이미 아는 값이라 밤사이 판이 아니다(on=False).
    #   기록이 12/07 부터라 표본이 찰 때까지(걷기 전진 120일 · 채점 60일) 가중 0 — 화면에는 '표본 부족'으로 나오고 확률에는 들어가지 않는다(관찰만).
    #   미국 휴장일(야간 세션 없음)·수집이 빠진 날은 빈칸으로 둔다(추정으로 채우지 않음). 자료: usx/data/sessions.csv(워크플로 usx, 평일 15:49).
    ux = rd(P('usx', 'data', 'sessions.csv')) if os.path.exists(P('usx', 'data', 'sessions.csv')) else None; xd = np.full(n, np.nan)
    if ux is not None and len(ux) and {'date', 'sym', 'ref', 'p1530'} <= set(ux.columns):
        uq = ux[ux.sym == 'QQQ'].drop_duplicates('date', keep='last')
        ud_ = dict(zip(uq.date, (pd.to_numeric(uq.p1530, errors='coerce') / pd.to_numeric(uq.ref, errors='coerce') - 1) * 100)); xd = np.array([ud_.get(d, np.nan) for d in dates], float)
    add('us_day', '미국 낮 시세(나스닥100 ETF, 한국 15:30)', '선물옵션 · 12. 미국 23시간', 'cont', xd, hs=[1, 2, 3], txt=lambda v: f'{v:+.2f}%',
        how='usx/data/sessions.csv — QQQ 의 한국 15:30 시점 값 ÷ 앞 미국 거래일 정규장 공식 종가(한국투자 1분봉 · 워크플로 usx 평일 15:49). 미국 야간 세션이 생긴 2026-12-07 부터의 기록이라 표본이 찰 때까지 가중 0(관찰만)')

    # ---------- 판별 걷기 전진 확률·채점, 합치기
    ev0 = np.array([d >= '2018-01-01' for d in dates]); pre = np.array([d < SPLIT for d in dates]); post = ~pre
    for s in S: s['b'] = to_bins(s['x'], s['kind'])
    res = {tk: {} for tk in tg}; pooled_now = {}; src_out = {s['id']: {} for s in S}
    # 2026-12-29 U-1229-4(예측 검증단 J-1211-C1 관찰 · 그림자 값 p_fo 의 재료): 선물옵션 코스피200 아침 판(06:37 에 아는 값으로 낸 상승 확률 %)을 기준일 순서로 놓는다.
    #   지난 날 = fo/data/backtest_k200.csv, 기준일(D0) = fo/data/pred_log.csv 의 그 기준일·다음 거래일 줄(없으면 빈칸 — 추정하지 않음). 판 목록 S 에는 넣지 않는다(본값 p 가 바뀌지 않게).
    x_fo = np.full(n, np.nan)
    try:
        fb = rd(P('fo', 'data', 'backtest_k200.csv'))
        if fb is not None: x_fo = pd.to_numeric(fb[fb.tkey == 'k200'].drop_duplicates('base_date', keep='last').set_index('base_date').p_up, errors='coerce').reindex(dates).to_numpy(float).copy()
        if np.isnan(x_fo[-1]) and not a.asof:
            fl_ = rd(P('fo', 'data', 'pred_log.csv'))
            if fl_ is not None:
                v_ = pd.to_numeric(fl_[(fl_.tkey == 'k200') & (fl_.base_date == D0) & (fl_.target == fut_days[0])].p_up, errors='coerce').dropna()
                if len(v_): x_fo[-1] = float(v_.iloc[-1])
    except Exception as e: x_fo = np.full(n, np.nan); print('선물옵션 아침 판을 읽지 못함(그림자 값 p_fo 만 비움)', type(e).__name__, str(e)[:80])
    b_fo = to_bins(x_fo, 'cont')
    for tk in tg:
        for h in HS:
            y = labels[tk, h]; ps = []; base = None; devs = []; sv = []; sv_pre = []; rows = []
            for s in S:
                if h not in s['hs']:
                    ps.append(None); devs.append(np.full(n, np.nan)); sv.append(0.0); sv_pre.append(0.0); continue
                p, b0, cnt = wf_prob(s['b'], y, h); base = b0 if base is None else base
                sk = skill(p, b0, y, ev0, h, (s['id'], tk, h, 'all')); skp = skill(p, b0, y, ev0 & pre, h, (s['id'], tk, h, 'pre'))
                dv = logit(np.clip(p, 0.02, 0.98)) - logit(np.clip(b0, 0.02, 0.98))
                if s['hind']: sk['s_raw'] = sk['s']; sk['s'] = 0.0; skp['s'] = 0.0
                ps.append(p); devs.append(dv); sv.append(sk['s']); sv_pre.append(skp['s'])
                fresh = s['asof'] == D0
                src_out[s['id']].setdefault(tk, {})[h] = {'p': None if (np.isnan(p[-1]) or not fresh) else round(float(p[-1]) * 100, 1), 'cases': int(cnt[-1]) if fresh else None, **sk}
            if base is None: base = wf_prob(np.full(n, -1), y, h)[1]
            # 정직한 시험: 가중치(s)·상관(ρ)을 SPLIT 전 자료로만 정하고 SPLIT 뒤에 채점
            fr = [S[i]['asof'] == D0 for i in range(len(S))]
            pp_pre, rho_pre, _ = pool(devs, base, [v if fr[i] else 0.0 for i, v in enumerate(sv_pre)]); honest = skill(pp_pre, base, y, ev0 & post, h, ('pool-now', tk, h))   # 지금 값이 있는 판만으로
            pp_all, _, _ = pool(devs, base, sv_pre); honest_all = skill(pp_all, base, y, ev0 & post, h, ('pool-all', tk, h))                                                # 모든 판이 다 들어왔을 때(아침)
            k_pre = sum(1 for i, v in enumerate(sv_pre) if v > 0 and fr[i])
            # 지금 쓰는 값: 전체 기간으로 정한 가중치. 기준일에 값이 없는 판은 뺀다
            pp, rho, K = pool(devs, base, sv); insample = skill(pp, base, y, ev0, h, ('pool-in', tk, h))
            ppn, _, Kn = pool([dv if fr[i] else np.full(n, np.nan) for i, dv in enumerate(devs)], base, sv)
            for i, s in enumerate(S):
                if h in s['hs'] and tk in src_out[s['id']]:
                    o = src_out[s['id']][tk][h]; act = sv[i] > 0 and o['p'] is not None
                    o['w'] = round(sv[i] / (1 + rho * max(int(Kn[-1]) - 1, 0)), 3) if act else 0.0
            b_now = float(base[-1]) if not np.isnan(base[-1]) else None
            res[tk][h] = {'base': None if b_now is None else round(b_now * 100, 1), 'p': None if (b_now is None or np.isnan(ppn[-1])) else round(float(ppn[-1]) * 100, 1),
                          'k': int(Kn[-1]), 'k_pre': k_pre, 'rho': round(rho, 2), 'honest': honest, 'honest_all': honest_all, 'insample': insample}
            # 장이 열린 뒤 쓰는 '남은 구간 기울기': 밤사이 판(애프터마켓·야간선물·간밤 미국)은 시가에 이미 반영되므로 빼고 합친 값
            ppd, _, _ = pool([dv if (fr[i] and not S[i]['on']) else np.full(n, np.nan) for i, dv in enumerate(devs)], base, sv)
            ppd_hist, _, _ = pool([dv if not S[i]['on'] else np.full(n, np.nan) for i, dv in enumerate(devs)], base, sv)
            res[tk][h]['p_drift'] = None if np.isnan(ppd[-1]) else round(float(ppd[-1]) * 100, 1)
            # 2026-12-25 U-1225-3(예측 검증단 J-1222-L1 관찰 · 그림자 값만): 1거래일만. 야간선물·간밤 S&P500 이 다 기준일 값이고 부호가 엇갈리면
            #   간밤 S&P500 을 그날만 빼고(ρ 는 위 pool 이 낸 값 그대로) 합친 확률. 엇갈리지 않으면 p 와 같음, 두 판 가운데 하나라도 없으면 None.
            #   화면 본값(p·p_drift·band·grade)·pred_log·알림에는 쓰지 않는다.
            if h == 1:
                i_n = next((i for i, s_ in enumerate(S) if s_['id'] == 'night'), None); i_u = next((i for i, s_ in enumerate(S) if s_['id'] == 'us_on'), None)
                pf = None
                if i_n is not None and i_u is not None and fr[i_n] and fr[i_u] and not np.isnan(S[i_n]['x'][-1]) and not np.isnan(S[i_u]['x'][-1]):
                    if np.sign(S[i_n]['x'][-1]) * np.sign(S[i_u]['x'][-1]) < 0:
                        dfl = [dv.copy() if fr[i] else np.full(n, np.nan) for i, dv in enumerate(devs)]; dfl[i_u][-1] = np.nan
                        ppf, _, _ = pool(dfl, base, sv, rho=rho)
                        pf = None if (b_now is None or np.isnan(ppf[-1])) else round(float(ppf[-1]) * 100, 1)
                    else: pf = res[tk][h]['p']
                res[tk][h]['p_flip'] = pf
                # 2026-12-29 U-1229-4(예측 검증단 J-1211-C1 관찰 · 그림자 값만): 코스피·코스피200 1거래일만. 선물옵션 아침 판을 판 하나로 더해(ρ 는 위 pool 이 낸 값 그대로) 합친 확률.
                #   선물옵션 값·야간선물·간밤 S&P500 이 다 기준일 값일 때만, 아니면 None. 화면 본값(p·p_flip·p_drift·band·grade)·pred_log·알림에는 쓰지 않는다.
                if tk in ('kospi', 'k200'):
                    pfo = None
                    if b_now is not None and not np.isnan(x_fo[-1]) and i_n is not None and i_u is not None and fr[i_n] and fr[i_u]:
                        p_f, b0_f, _ = wf_prob(b_fo, y, 1); s_f = skill(p_f, b0_f, y, ev0, 1, ('fo_k200', tk, 1, 'all'))['s']
                        d_f = logit(np.clip(p_f, 0.02, 0.98)) - logit(np.clip(b0_f, 0.02, 0.98))
                        if not np.isnan(d_f[-1]):
                            ppo, _, _ = pool([dv if fr[i] else np.full(n, np.nan) for i, dv in enumerate(devs)] + [d_f], base, sv + [s_f], rho=rho)
                            pfo = None if np.isnan(ppo[-1]) else round(float(ppo[-1]) * 100, 1)
                    res[tk][h]['p_fo'] = pfo
            pooled_now[tk, h] = (ppn, base, ppd_hist, pp)

    # ---------- 밤사이 값에 따라 다음 거래일 확률이 어떻게 되는지(실력이 확인된 밤사이 판만, 그 판 하나만 들어왔을 때)
    whatif = {}
    for tk in tg:
        y = labels[tk, 1]; yv = ~np.isnan(y); base_now = pooled_now[tk, 1][1][-1]; lst = []
        if np.isnan(base_now): whatif[tk] = lst; continue
        for s in S:
            o = (src_out[s['id']].get(tk) or {}).get(1) or {}
            if not s['on'] or s['kind'] != 'cont' or not o.get('s'): continue
            xv = s['x'][~np.isnan(s['x'])]; edges = np.quantile(xv, [0.2, 0.4, 0.6, 0.8]); rows = []
            for c in range(5):
                sel = (s['b'] == c) & yv; sel[-1:] = False; K = float(y[sel].sum()); N = float(sel.sum())
                pc = (K + 8.0 * base_now) / (N + 8.0); pl = float(expit(logit(np.clip(base_now, .02, .98)) + o['s'] * (logit(np.clip(pc, .02, .98)) - logit(np.clip(base_now, .02, .98)))))
                rows.append({'lo': None if c == 0 else round(float(edges[c - 1]), 2), 'hi': None if c == 4 else round(float(edges[c]), 2), 'p_src': round(pc * 100, 1), 'p': round(pl * 100, 1), 'cases': int(N)})
            lst.append({'id': s['id'], 'name': s['name'], 's': o['s'], 'acc': o.get('acc'), 'acc_base': o.get('acc_base'), 'n': o.get('n'), 'rows': rows})
        whatif[tk] = lst
    # ---------- 과거 검증: 같은 식을 지난 날들에 적용한 '아침 단계'(밤사이 판까지 들어온 뒤) 값과 실제. 실시간 기록(pred_log)과 구분한다
    back = {}; back_long = {}
    for tk in tg:
        c = tg[tk][1]; pp = pooled_now[tk, 1][3]; b0 = pooled_now[tk, 1][1]; y = labels[tk, 1]; rows = []; st = {}
        ok = ~np.isnan(pp) & ~np.isnan(y)
        for w in (20, 60, 250):
            ix = np.where(ok)[0][-w:]
            if len(ix) >= min(w, 20): st[w] = {'n': int(len(ix)), 'acc': round(float(((pp[ix] > .5) == (y[ix] > .5)).mean() * 100), 1), 'acc_base': round(float(((b0[ix] > .5) == (y[ix] > .5)).mean() * 100), 1),
                                               'avg_p': round(float(pp[ix].mean() * 100), 1), 'up': round(float(y[ix].mean() * 100), 1), 'from': dates[ix[0]], 'to': dates[ix[-1]]}
        for i in np.where(ok)[0][-30:]:
            rows.append({'base_date': dates[i], 'target_date': dates[i + 1], 'p': round(float(pp[i]) * 100, 1), 'ret': round(float(c[i + 1] / c[i] - 1) * 100, 2), 'hit': bool((pp[i] > .5) == (y[i] > .5))})
        back[tk] = {'stats': st, 'rows': rows}
        # 2026-12-05(모의투자 연구소, 사용자 지시 "250일치 진행"): 같은 값을 260거래일치로 따로 내보낸다 — 화면·verdict.json 은 그대로(30줄)
        back_long[tk] = [{'base_date': dates[i], 'target_date': dates[i + 1], 'p': round(float(pp[i]) * 100, 1), 'ret': round(float(c[i + 1] / c[i] - 1) * 100, 2), 'hit': bool((pp[i] > .5) == (y[i] > .5))} for i in np.where(ok)[0][-260:]]
    # ---------- 폭(80% 범위): 표준화한 h일 수익률의 과거 분위수 × 지금 변동성
    vol = {}
    for tk, (nm, c) in tg.items():
        lr = np.diff(np.log(c)); ok = ~np.isnan(lr)
        if ok.sum() < 300: vol[tk] = None; continue
        s20 = pd.Series(np.concatenate([[np.nan], lr])).rolling(20, min_periods=15).std().to_numpy()
        hz = {}
        for h in HS:
            r = np.full(n, np.nan); r[:-h] = np.log(c[h:] / c[:-h]); z = r / (s20 * math.sqrt(h)); okz = ~np.isnan(z)
            tr = okz & pre; te = okz & post
            if tr.sum() < 200: tr = okz
            q10, q50, q90 = np.quantile(z[tr], [0.1, 0.5, 0.9]); cov = float(((z[te] >= q10) & (z[te] <= q90)).mean() * 100) if te.sum() > 60 else None
            qa = np.quantile(z[okz], [0.1, 0.5, 0.9]); hz[h] = {'z10': round(float(qa[0]), 3), 'z50': round(float(qa[1]), 3), 'z90': round(float(qa[2]), 3), 'cov_test': None if cov is None else round(cov, 1)}
        vol[tk] = {'sigma_d': round(float(s20[-1]) * 100, 3), 'by_h': hz}

    # ---------- 다음 거래일 시가 갭(코스피200 기준): 애프터마켓·야간선물·간밤 미국
    gap = {'target_date': fut_days[0], 'p': None, 'base': None, 'k': 0, 'src': []}
    if u2 is not None:
        gm = dict(zip(u2.date, u2.gap)); yg = np.full(n, np.nan)
        for i in range(n - 1):
            g = gm.get(dates[i + 1]); yg[i] = np.nan if g is None or np.isnan(g) else float(g > 0)
        devs = []; sv = []; base = None; gix = {}
        for s in S:
            if not s['on']: continue
            p, b0, cnt = wf_prob(s['b'], yg, 1); base = b0; sk = skill(p, b0, yg, np.ones(n, bool), 1, (s['id'], 'gap'))
            fresh = s['asof'] == D0; devs.append((logit(np.clip(p, .02, .98)) - logit(np.clip(b0, .02, .98))) if fresh else np.full(n, np.nan)); sv.append(sk['s'])
            gix[s['id']] = (len(devs) - 1, fresh, s['x'][-1])
            gap['src'].append({'id': s['id'], 'name': s['name'], 'p': None if (not fresh or np.isnan(p[-1])) else round(float(p[-1]) * 100, 1), **sk})
        if base is not None and not np.isnan(base[-1]):
            pg, rho, K = pool(devs, base, sv); gap.update({'p': round(float(pg[-1]) * 100, 1), 'base': round(float(base[-1]) * 100, 1), 'k': int(K[-1]), 'rho': round(rho, 2)})
            # 2026-12-28 U-1228-9(예측 검증단 J-1227-J2 관찰 · 그림자 값만): 야간선물·간밤 S&P500 이 다 기준일 값이고 부호가 엇갈리면
            #   간밤 S&P500 줄을 빼고(ρ 는 위 pool 이 낸 값 그대로 — 1거래일 p_flip(U-1225-3)과 같은 방식) 합친 갭 확률. 엇갈리지 않으면 p 와 같음,
            #   두 판 가운데 하나라도 기준일 값이 아니면 None. 화면 본값(p·base·k·rho·src)·pred_log·알림에는 쓰지 않는다.
            jn, ju = gix.get('night'), gix.get('us_on'); pfg = None
            if jn and ju and jn[1] and ju[1] and not np.isnan(jn[2]) and not np.isnan(ju[2]):
                if np.sign(jn[2]) * np.sign(ju[2]) < 0:
                    devs2 = [d.copy() for d in devs]; devs2[ju[0]] = np.full(n, np.nan)
                    pgf, _, _ = pool(devs2, base, sv, rho=rho)
                    pfg = None if np.isnan(pgf[-1]) else round(float(pgf[-1]) * 100, 1)
                else: pfg = gap['p']
            gap['p_flip'] = pfg

    # ---------- 평가만 하고 합치지 않는 판(이력이 없거나 사용자 지정으로 뺌)
    info = []
    for r in (T.get('prob') or []):
        if r.get('tkey') == 'k200': info.append({'name': f"선물옵션 방향 확률 · 코스피200 {r['h']}거래일", 'state': f"{r.get('up')}% ({r.get('kind')})", 'eval': f"보류 구간 적중 {r.get('acc_hold', 0):.1f}% · 기준선 {r.get('acc_base', 0):.1f}% · {r.get('verdict')}",
                                                 'use': '간밤 미국 장 값은 「간밤 S&P500 등락」 판으로 같은 잣대에 넣음 — 모형 값 자체는 날짜별 이력이 저장소에 없어 참고만'})
    for r in (T.get('score_next') or []):
        if r.get('mkt') == '한국' and r.get('p_up') is not None: info.append({'name': f"선물옵션 예측 성적표 · {r['tname']} {r['stage']}({r['when']})", 'state': f"{r['target_md']} 상승 {r['p_up']}% · 예상 고점 {r['pred_h']:.2f} · 저점 {r['pred_l']:.2f}", 'eval': r.get('p_kind', ''), 'use': '참고(성적표는 선물옵션 웹판에서 채점)'})
    cn = rd(P('out', 'combo_now.csv'))
    if cn is not None and len(cn): r = cn.iloc[-1]; info.append({'name': '조합 묶음(750일·상위 5개)', 'state': f"보유 {r.get('ens_hold_n')}/{r.get('ens_n')} · {r.get('ens_states')}", 'eval': '날짜별 보유 비율 이력이 저장소에 없어 채점 불가', 'use': '상태만 표시'})
    try:
        ind = json.load(open(P('docs', 'ai', 'data', 'indicators.json'), encoding='utf-8')); cntg = {}
        for r in ind: cntg[r.get('stage')] = cntg.get(r.get('stage'), 0) + 1
        info.append({'name': 'AI 선행지표 경고판', 'state': ' · '.join(f'{k} {v}' for k, v in cntg.items()), 'eval': '단계의 날짜별 이력이 없어 채점 불가(지수 방향 확률을 내는 판이 아님)', 'use': '상태만 표시'})
    except Exception: info.append({'name': 'AI 선행지표 경고판', 'state': '확인 불가', 'eval': '', 'use': ''})
    info.append({'name': '개인 수급력 측정판', 'state': '확인 불가', 'eval': '저장소에 자료 파일이 없음(claude.ai 대시보드에만 있음)', 'use': '합치지 않음'})
    info.append({'name': '반대매매 당일 예정치', 'state': (lambda L: f"{L.date.iloc[-1]} 예정 {L.pred_eok.iloc[-1]}억" if L is not None and len(L) else '확인 불가')(rd(P('out', 'liq_nowcast.csv'))), 'eval': '지수 방향이 아니라 반대매매 금액 예측', 'use': '합치지 않음(반대매매 5일 합계는 정밀 검증 모형 안에 이미 들어 있음)'})
    info.append({'name': '장중 도달 확률 · 연구소 조합', 'state': '—', 'eval': '', 'use': '사용자 지정으로 뺌(2026-12-02)'})

    risk = None
    try:
        qn = rd(P('out', 'q_now.csv')); qm = rd(P('out', 'q_models.csv')); rr = qn[qn.item.str.startswith('5일 내 급락')].iloc[0]; mm = qm[(qm.target == '5일 내 급락·청산') & (qm.model == '부스팅')].iloc[0]
        risk = {'p': float(rr.value), 'text': str(rr.text), 'auc': float(mm.auc), 'precision': float(mm.precision), 'recall': float(mm.recall), 'base': float(mm.base), 'asof': q.date.iloc[-1]}
    except Exception as e: notes.append('급락 위험(정밀 검증) 값을 읽지 못함')
    # ---------- 야간선물 실시간용 식(2026-12-02): 다음 거래일 코스피200 종가 등락(%) = a + b × 야간선물 등락(%). 야간장이 끝난 값으로 맞추고, 장중에는 웹판이 남은 야간 시간만큼 폭을 넓혀 쓴다
    night_rt = {'ok': False}
    try:
        ck = tg['k200'][1]; yv_ = np.full(n, np.nan); yv_[:-1] = 100 * np.log(ck[1:] / ck[:-1]); xv_ = al(nf, 'night_pct'); okn = ~np.isnan(xv_) & ~np.isnan(yv_); X_, Y_ = xv_[okn], yv_[okn]
        if len(X_) >= 150:
            hit = bs_ = tot = 0
            for k_ in range(100, len(X_), 5):
                b_, a_ = np.polyfit(X_[:k_], Y_[:k_], 1); te = slice(k_, min(k_ + 5, len(X_))); up_ = Y_[:k_].mean() > 0
                hit += int((((a_ + b_ * X_[te]) > 0) == (Y_[te] > 0)).sum()); bs_ += int(((Y_[te] > 0) == up_).sum()); tot += len(Y_[te])
            b_, a_ = np.polyfit(X_, Y_, 1)
            night_rt = {'ok': True, 'a': round(float(a_), 4), 'b': round(float(b_), 4), 's': round(float(np.std(Y_ - (a_ + b_ * X_), ddof=2)), 4), 'sd_x': round(float(np.std(X_, ddof=1)), 4),
                        'n': int(len(X_)), 'n_test': tot, 'acc': round(hit / tot * 100, 1), 'acc_base': round(bs_ / tot * 100, 1)}
    except Exception as e: notes.append(f'야간선물 실시간 식 실패 — {type(e).__name__}')
    # ---------- 초·분 단위 판
    micro = None
    if a.bars or a.flow:
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import micro as MI
            pk = pooled_now.get(('k200', 1)); micro = MI.run(a.bars, a.flow, SEED, {d: float(v) for d, v in zip(dates, pk[2]) if not np.isnan(v)} if pk else {})
        except Exception as e:
            notes.append(f'초·분 단위 판 계산 실패 — {type(e).__name__}: {str(e)[:120]}'); print(notes[-1])
    if micro and not a.no_log:
        # 초·분 판의 날짜별 성적 기록(그날 채점은 그 전 날들로만 맞춘 식으로 한 것)
        mp_ = os.path.join(LOGD, 'micro_log.csv'); mc = ['date', 'model', 'n', 'acc', 'bss']; ml = rd(mp_) if os.path.exists(mp_) else None; ml = ml if ml is not None else pd.DataFrame(columns=mc)
        have = set(zip(ml.date.astype(str), ml.model.astype(str))); addm = []
        for k_, m_ in (micro.get('models') or {}).items():
            for r_ in (m_.get('per_day') or ([m_['last_day']] if m_.get('last_day') else [])):
                if (r_['date'], k_) not in have: addm.append([r_['date'], k_, r_['n'], r_['acc'], r_.get('bss')])
        if addm: ml = pd.concat([ml, pd.DataFrame(addm, columns=mc)], ignore_index=True).sort_values(['date', 'model']); ml.to_csv(mp_, index=False)
        micro['log'] = ml.tail(120).to_dict('records')
    if micro is None and os.path.exists(os.path.join(OUT, 'verdict.json')):
        try: micro = json.load(open(os.path.join(OUT, 'verdict.json'), encoding='utf-8')).get('micro'); notes.append('초·분 단위 판은 이번 실행에서 다시 계산하지 않고 앞 실행 값을 그대로 둠')
        except Exception: pass

    # ---------- 내보내기
    frs = {s['id'] for s in S if s['asof'] == D0}
    onn = [nm for k_, nm in (('am', '애프터마켓'), ('night20', '야간선물 20시'), ('us_on', '간밤 미국'), ('night', '야간선물 마감')) if k_ in frs]
    stage = '장 마감 뒤 — 밤사이 판 전' if not onn else (('아침' if ({'us_on', 'night'} & frs) else '저녁') + ' — ' + '·'.join(onn) + ' 반영')
    targets = {}
    for tk, (nm, c) in tg.items():
        c0 = float(c[-1]) if not np.isnan(c[-1]) else None; v = vol[tk]; hz = []
        for i, h in enumerate(HS):
            r = res[tk][h]; band = None
            if c0 and v and r['p'] is not None:
                sd = v['sigma_d'] / 100 * math.sqrt(h); z = v['by_h'][h]
                band = {'lo': round(c0 * math.exp(z['z10'] * sd), 2), 'mid': round(c0 * math.exp(z['z50'] * sd), 2), 'hi': round(c0 * math.exp(z['z90'] * sd), 2), 'cov_test': z['cov_test']}
            ho = r['honest']
            if r['k'] == 0: grade = '기준선(실력이 확인된 판이 지금 없음)'
            elif r['k_pre'] == 0: grade = '관찰 등급(이력이 짧은 판만 반영 — 정직한 시험 구간 없음)'
            elif ho.get('bss') is None: grade = '채점 불가'
            else: grade = '통과' if (ho['bss'] > 0 and ho.get('t', 0) >= 1) else ('약함' if ho['bss'] > 0 else '기준선보다 못함')
            hz.append({'h': h, 'target_date': fut_days[i], **{k: r[k] for k in ('base', 'p', 'p_drift', 'k', 'rho')}, **({'p_flip': r['p_flip']} if 'p_flip' in r else {}), **({'p_fo': r['p_fo']} if 'p_fo' in r else {}), 'band': band, 'grade': grade, 'honest': ho, 'honest_all': r['honest_all'], 'insample': r['insample']})
        targets[tk] = {'name': nm, 'base_date': D0 if c0 else None, 'close': c0, 'sigma_d': v['sigma_d'] if v else None, 'h': hz}
    src_list = []
    for s in S:
        fresh = s['asof'] == D0
        src_list.append({'id': s['id'], 'name': s['name'], 'board': s['board'], 'kind': '과거 대비 자리 5칸' if s['kind'] == 'cont' else '상태별', 'hs': s['hs'], 'on': s['on'], 'asof': s['asof'], 'fresh': fresh,
                         'hind': s['hind'] or None, 'now': s['now_txt'] if fresh else None, 'why': None if fresh else (f"기준일({D0}) 값이 아직 없음 — 마지막 {s['asof'] or '없음'}"), 'how': s['how'], 'by': src_out[s['id']]})
    V = {'built': now.strftime('%Y-%m-%d %H:%M KST'), 'built_ts': int(now.timestamp() * 1000), 'stage': stage, 'base_date': D0, 'split': SPLIT, 'seed': SEED, 'horizons': HS, 'future_days': fut_days,
         'ref': {'date': D0, 'F_c': (lambda v: None if np.isnan(v) else round(float(v), 2))(al(kf, 'fut')[-1])}, 'night_rt': night_rt, 'targets': targets, 'gap': gap, 'risk': risk, 'back': back, 'whatif': whatif, 'sources': src_list, 'info': info, 'micro': micro, 'notes': notes,
         'method': {'pool': '로그 오즈 = 기준선 + Σ s×(판 − 기준선) ÷ (1 + ρ(K−1))', 's': 't = 기준선 대비 개선 ÷ (1.645 × 묶음 부트스트랩 표준오차), 가중 s = t − 1 을 0~1 로 자름(5% 유의 전에는 0)', 'wf': '판별 확률 = 그 칸(과거 대비 자리 5칸·상태)의 과거 상승 비율, t−h일까지 끝난 사례만, 표본 ÷h 로 줄여 기준선 쪽으로 당김',
                    'honest': f'정직한 시험 = 가중치·상관을 {SPLIT} 전 자료로만 정하고 그 뒤 기간에 채점', 'versions': f'pandas {pd.__version__} · numpy {np.__version__}'}}
    # ---------- 기록(한 시간에 한 번까지)·채점
    # 장중 고점·저점 예상(2026-12-03 사용자 요청 "최상단에 장중 상승률·하락률, 고점과 저점") — 장중 도달 확률 판 가운데 가장 새 판의 값을 그대로 옮긴다(합치기에는 넣지 않음, 표시만)
    rng = None
    for f in ('pre', 'post', 'eve', 'b0810', 'b0850', 'b1000', 'b1300', 'b1450', 'b2010'):
        try:
            bj = json.load(open(P('docs', 'reach', 'data', f + '.json'), encoding='utf-8')); L = bj.get('ladders') or {}; u, d_ = L.get('S_c_up'), L.get('S_c_dn'); sc = (bj.get('ref_price') or {}).get('S_c')
            if not (u and d_ and u.get('q') and d_.get('q') and sc and bj.get('for_date') and bj.get('built')): continue
            c = {'label': bj.get('label'), 'built': bj['built'], 'for_date': bj['for_date'], 'S_c': sc, 'up': {'q': u['q'], 'seen': u.get('seen')}, 'dn': {'q': d_['q'], 'seen': d_.get('seen')}}
            if rng is None or (c['for_date'], c['built']) > (rng['for_date'], rng['built']): rng = c
        except Exception: pass
    V['range'] = rng
    # 코스피200 등락률 → 코스피 환산 배율(2026-12-03 사용자 지시 "1·2번 진행"). 지수 일별 고가·저가(data/idx_ohlc.csv)가 있으면 고점·저점 실측으로, 없으면 종가 등락률로 구한다.
    #   배율은 원점을 지나는 직선(코스피 % = b × 코스피200 %), 오차는 그날 앞의 자료로만 정한 배율로 잰다(최근 500거래일, 배율은 그 앞 750거래일).
    def _conv(x, y):
        ok = ~np.isnan(x) & ~np.isnan(y); x, y = x[ok], y[ok]; m = len(x)
        if m < 300: return None
        b = float((x[-750:] * y[-750:]).sum() / (x[-750:] ** 2).sum()); e1, eb = [], []
        for i in range(max(250, m - 500), m):
            xs, ys = x[max(0, i - 750):i], y[max(0, i - 750):i]; bi = float((xs * ys).sum() / (xs ** 2).sum())
            e1.append(abs(y[i] - x[i])); eb.append(abs(y[i] - bi * x[i]))
        return {'b': round(b, 3), 'n': int(min(m, 750)), 'n_test': len(eb), 'mae': round(float(np.mean(eb)), 3), 'mae_11': round(float(np.mean(e1)), 3), 'p90': round(float(np.quantile(eb, .9)), 3)}
    conv = None
    try:
        oh = pd.read_csv(P('data', 'idx_ohlc.csv')); pv = {c: oh.pivot(index='date', columns='idx', values=c) for c in ('high', 'low', 'close')}
        pc_ = pv['close'].shift(1); hi = 100 * (pv['high'] / pc_ - 1); lo = 100 * (pv['low'] / pc_ - 1); hi, lo = hi.dropna(subset=['kospi', 'k200']), lo.dropna(subset=['kospi', 'k200'])
        ch, cl = _conv(hi.k200.to_numpy(float), hi.kospi.to_numpy(float)), _conv(lo.k200.to_numpy(float), lo.kospi.to_numpy(float))
        if ch and cl: conv = {'kospi': {'src': '장중 고가·저가 실측', 'from': str(hi.index[-ch['n']]), 'to': str(hi.index[-1]), 'hi': ch, 'lo': cl}}
    except Exception: pass
    if conv is None:
        ck, c2 = tg['kospi'][1], tg['k200'][1]; cc = _conv(100 * (c2[1:] / c2[:-1] - 1), 100 * (ck[1:] / ck[:-1] - 1))
        if cc: conv = {'kospi': {'src': '종가 등락률(고가·저가 자료가 아직 없음)', 'from': None, 'to': D0, 'hi': cc, 'lo': cc}}
    V['conv'] = conv
    logp = os.path.join(LOGD, 'pred_log.csv'); cols = ['made_kst', 'stage', 'base_date', 'target', 'h', 'target_date', 'base_close', 'base_rate', 'p_up', 'lo80', 'hi80', 'k']
    old = rd(logp) if os.path.exists(logp) else None; old = old if old is not None else pd.DataFrame(columns=cols)
    # 2026-12-29 사용자 승인 U-1227-10 (가): 한 단계에서 처음 낸 값이 그 단계의 기록 — 같은 단계·기준일·대상·며칠 뒤 줄이 이미 있으면 더 쌓지 않고,
    #   첫 대상일의 장이 열린 뒤에 다시 만든 값도 적지 않는다(12/24 10:51 에 다시 만든 '아침' 9줄이 또 채점되던 것). 화면의 지금 값은 전처럼 새로 계산해 보여 준다.
    #   이미 겹쳐 쌓인 줄은 파일에 그대로 두고 아래 채점에서만 뺀다('re' — 다시 냄). 같은 규칙: judge/daily.py 의 통합 결론 채점
    try: op1 = {s_['date']: s_['open'] for s_ in json.load(open(P('pkg', 'holidays_kr.json'), encoding='utf-8')).get('short_sessions', []) if s_.get('open')}.get(fut_days[0], '09:00')
    except Exception: op1 = '09:00'
    late = now.strftime('%Y-%m-%d %H:%M') >= f'{fut_days[0]} {op1}'
    if late and not a.no_log: print(f'예측 기록: {fut_days[0]} {op1} 장이 열린 뒤 다시 만든 값이라 기록에 쌓지 않음')
    if not a.no_log and not late:
        last = {(r.base_date, r.target, int(r.h)): (float(r.p_up), int(r.k)) for r in old.itertuples()}      # 뒤에 적힌 줄이 남는다
        have = {(r.stage, r.base_date, r.target, int(r.h)) for r in old.itertuples()}
        add_rows = []
        for tk, t in targets.items():
            if t['close'] is None: continue      # 2026-12-09 업그레이드 요청 U-1207-6: 기준 종가를 아직 모르면(15:5x 에 코스피200 종가가 늦게 옴) 이 대상 줄을 적지 않음 — 뒤이은 계산이 기준 종가·범위가 온전한 줄을 적게
            for r in t['h']:
                if r['p'] is None or last.get((D0, tk, r['h'])) == (float(r['p']), int(r['k'])): continue
                if (stage, D0, tk, r['h']) in have: continue
                add_rows.append([now.strftime('%Y-%m-%d %H:%M'), stage, D0, tk, r['h'], r['target_date'], t['close'], r['base'], r['p'], (r['band'] or {}).get('lo'), (r['band'] or {}).get('hi'), r['k']])
        if add_rows: old = pd.concat([old, pd.DataFrame(add_rows, columns=cols)], ignore_index=True); old.to_csv(logp, index=False, quoting=csv.QUOTE_MINIMAL)
    sc = []; summ = {}; seen_ = set(); n_re = 0
    cl = {tk: dict(zip(dates, c)) for tk, (_, c) in tg.items()}
    for r in old.itertuples():
        # 채점은 달력 추정 날짜가 아니라 실제 거래일 순서로 한다(기준일에서 h번째 거래일)
        i0 = di.get(r.base_date); act_d = dates[i0 + int(r.h)] if (i0 is not None and i0 + int(r.h) < n) else None
        act = cl[r.target].get(act_d) if act_d else None; done = act is not None and not (isinstance(act, float) and np.isnan(act))
        # 2026-12-09 업그레이드 요청 U-1207-6: 기록의 기준 종가가 빈칸이면(12/03·12/04·12/07·12/08 15:5x 코스피200 줄) 그 기준일의 실제 종가로 채워 채점한다
        #   (빈칸이면 act > 빈값 이 늘 거짓이라 오른 날도 '틀림'). 기록 파일(pred_log.csv)은 그대로 두고, 범위(lo80·hi80)는 만들지 않음. 끝내 모르면 채점하지 않음
        bc = r.base_close; bfill = False
        if not pd.notna(bc): bc = cl[r.target].get(r.base_date); bfill = True
        if bc is None or not pd.notna(bc): bc = None; done = False
        row = {'made': r.made_kst, 'stage': r.stage, 'base_date': r.base_date, 'target': r.target, 'h': int(r.h), 'target_date': act_d or r.target_date, 'base_close': bc, 'p_up': r.p_up, 'lo80': r.lo80, 'hi80': r.hi80}
        if bfill and bc is not None: row['base_fill'] = True      # 기준 종가를 채점 때 채움(기록에는 빈칸)
        k_ = (r.stage, r.base_date, r.target, int(r.h)); again = k_ in seen_; seen_.add(k_)
        if again:                                                 # 다시 낸 값 — 실제 값만 적고 맞음·틀림은 매기지 않는다(U-1227-10)
            row['re'] = True; n_re += 1
            if done: row.update({'actual': round(float(act), 2), 'ret': round((act / bc - 1) * 100, 2)})
        if done and not again:
            up = act > bc; hit = (r.p_up > 50) == up; inb = (r.lo80 <= act <= r.hi80) if pd.notna(r.lo80) else None
            row.update({'actual': round(float(act), 2), 'ret': round((act / bc - 1) * 100, 2), 'hit': bool(hit), 'in_band': None if inb is None else bool(inb), 'brier': round((r.p_up / 100 - float(up)) ** 2, 4)})
            k = (r.target, int(r.h)); z = summ.setdefault(k, {'n': 0, 'hit': 0, 'band_n': 0, 'band_in': 0, 'brier': 0.0, 'brier_base': 0.0})
            z['n'] += 1; z['hit'] += int(hit); z['brier'] += (r.p_up / 100 - float(up)) ** 2; z['brier_base'] += (r.base_rate / 100 - float(up)) ** 2
            if inb is not None: z['band_n'] += 1; z['band_in'] += int(inb)
        sc.append(row)
    V['log'] = {'n': len(sc), 'rows': sc[-400:], 'summary': [{'target': k[0], 'h': k[1], **{a_: (round(b_, 4) if isinstance(b_, float) else b_) for a_, b_ in z.items()}} for k, z in sorted(summ.items())], 'live_from': (sc[0]['made'] if sc else None), 're': n_re}
    def clean(o):
        if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)): return [clean(v) for v in o]
        if isinstance(o, (np.floating, float)): return None if (o != o or o in (float('inf'), float('-inf'))) else float(o)
        if isinstance(o, np.integer): return int(o)
        if isinstance(o, np.bool_): return bool(o)
        return o
    V = clean(V); dst = a.out or os.path.join(OUT, 'verdict.json')
    dig = lambda o: hashlib.sha256(json.dumps({k: v for k, v in o.items() if k not in ('built', 'built_ts', 'digest')}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    V['digest'] = dig(V); same = False
    try: same = (not a.force) and json.load(open(dst, encoding='utf-8')).get('digest') == V['digest']
    except Exception: pass
    if same: print('값이 앞 계산과 같아 파일을 다시 쓰지 않음(digest', V['digest'] + ')')
    else: json.dump(V, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    if not a.out and not a.asof:                            # 과거 재현 260거래일치(모의투자 연구소가 읽음). 내용이 바뀐 날만 다시 쓴다
        bl = {'note': "지금의 판 구성·무게를 지난 날에 적용한 '아침 단계' 재현값(판별 확률은 그날까지 끝난 사례만). 실시간 기록(pred_log)이 아니다.", 'rows': clean(back_long)}; blp = os.path.join(OUT, 'back_long.json')
        try: same_bl = json.load(open(blp, encoding='utf-8')).get('rows') == bl['rows']
        except Exception: same_bl = False
        if not same_bl: json.dump(bl, open(blp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    t = targets['kospi']; print('기준일', D0, '코스피', t['close'], '· 단계', stage)
    for r in t['h']: print(f"  {r['h']:>2}거래일({r['target_date']}) 상승 {r['p']}% · 기준선 {r['base']}% · 실력 판 {r['k']}개 · 정직한 시험 BSS {r['honest'].get('bss')} 적중 {r['honest'].get('acc')}/{r['honest'].get('acc_base')} n={r['honest'].get('n')} · {r['grade']}")
    print('갭', gap['p'], gap['base'], gap['k'], '· 기록', len(sc), '줄 ·', '초·분 판', '있음' if micro else '없음', '·', notes)


if __name__ == '__main__':
    main()

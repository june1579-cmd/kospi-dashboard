# 모의투자 연구소 — 선물 10:00 '도움 신호 후보' 기록·채점(연구 S-1226H · 2026-12-26 사용자 요청
#   "선물 10:00 매매법을 확인하고 추가해서 예측에 도움되는 모든 방법을 찾을 준비와 조사 후 진행").
#   paper/run.py 가 계산 끝에 부른다 — 여기서 틀려도 본 계산·장부 저장은 그대로 간다(run.py 가 감싼다). 계산만 한다(주문 없음, 한국투자·KRX·카카오 호출 없음).
#   정의·문턱·판정 기준은 paper/research/backlog.json S-1226H 의 pre(성적을 보기 전에 적음)와 같다 — 있던 후보의 정의·문턱·기준은 고치지 않는다.
#   새 후보는 번호를 새로 받아 CANDS 끝에 더한다(가설을 backlog 에 먼저 적고, 더한 날부터 새로 셈).
#   아는 시각: 모든 값은 10:00:00 앞(ts < 10:00:00)의 마지막 기록, 1분봉은 09:59 봉까지(봉 시각 = 시작 시각). 결과: 10:01 봉 시가 → 그날 마지막 값(core.simulate, 잠금 규칙 비용).
#   만드는 것: docs/paper/data/a10x.json(후보마다 세 갈래 성적·판정 + 최근 날짜별 부름) · paper/state/a10x.json(12-28 부터의 날마다 부름·결과 — 한 번 적으면 고치지 않는 기록).
import json, math, os
from bisect import bisect_left
from datetime import date as _date
import numpy as np
import pandas as pd
from paper import a10lib as L
from paper.after10 import CONFIRM
from paper.core import simulate

T10, T0930, T0845 = L.T_SIG, 34200, 31500              # 10:00:00 · 09:30:00 · 08:45:00(하루 중 초)
PAST = ('2026-11-26', '2026-12-24')                    # 지난 날(이미 본 날) — T1
FWD = '2026-12-28'                                     # 앞으로 쌓이는 날의 첫날 — T3
LATE = frozenset(CONFIRM['skip'] + ['2026-12-30'])                      # 2027-01-02 사용자 승인 U-0101-4: 개장이 늦은 날(20거래일 확인과 같은 목록) — 기록과 화면에는 두고 T3(앞으로 쌓이는 날) 성적·판정에서만 뺀다. 긴 이력(T2)은 그대로
fwd_ok = lambda d: d >= FWD and d not in LATE
LAM = (0.1, 0.2, 0.3, 0.4, 0.5); ALPHA = 0.10          # 내기 점수의 거는 크기들 · e-BH 수준
N_FWD_MIN, N_FWD_END = 20, 120                         # T3: 통과에 필요한 부른 날 · 이 날 수까지 통과 못 하면 미달(S-1226H 덧붙임 1: 60 → 120)
T1_N, T1_PCT = 12, 70.0                                # T1: 부른 날 · 맞은 비율(%)
KEEP = 40                                              # 웹판에 날짜별로 보일 최근 날 수
BOARDS = [('reach_eve', '16:20판 방향'), ('reach_pre', '06:50판 방향'), ('reach_post', '09:10판 방향'), ('verdict', '통합 결론 방향'), ('kospi_q', '정밀 검증 확률·국면'),
          ('kospi_sig', '매수·매도 신호'), ('fo', '야간선물·간밤 미국'), ('trend', '큰 흐름'), ('am', '애프터마켓 → 다음 날'), ('open30', '장 초반 흐름(30분)'), ('ai', 'AI 경고판')]
_C = {}


def sgn(v):
    if v is None: return 0
    try: v = float(v)
    except Exception: return 0
    return 0 if v != v or v == 0 else (1 if v > 0 else -1)


def _csv(X, d, suffix):
    """intraday-flow 기록 한 파일 → 표(하루 중 초 s 칸을 더함). 없거나 못 읽으면 None"""
    k = (d, suffix)
    if k in _C: return _C[k]
    r = None
    if getattr(X, 'flow_dir', None):
        p = os.path.join(X.flow_dir, 'flow', d[:7], d + suffix + '.csv')
        if os.path.exists(p):
            try:
                f = pd.read_csv(p, on_bad_lines='skip')
                hh = f['ts'].astype(str).str[-8:].str.split(':', expand=True)
                s = pd.to_numeric(hh[0], errors='coerce') * 3600 + pd.to_numeric(hh[1], errors='coerce') * 60 + pd.to_numeric(hh[2], errors='coerce')
                f = f[s.notna()].copy(); f['s'] = s[s.notna()].astype(int)
                r = f.sort_values('s', kind='stable').reset_index(drop=True)
            except Exception: r = None
    _C[k] = r; return r


def _last(f, col, T=T10, stale=120, rows=None):
    """T 앞(s < T)의 마지막 값. 없거나 stale 초 넘게 오래됐으면 None"""
    if f is None or col not in f.columns: return None
    g = f if rows is None else f[rows]
    v = pd.to_numeric(g[col], errors='coerce'); ok = v.notna().to_numpy()
    s = g['s'].to_numpy()[ok]; v = v.to_numpy(float)[ok]
    i = int(np.searchsorted(s, T, 'left')) - 1
    if i < 0 or s[i] < T - stale: return None
    return float(v[i])


def _fut(X, d):
    g = X.B['fut'].get(d)
    if g is None or not len(g): return None
    code = g.groupby('code')['v'].sum().idxmax(); g = g[g['code'] == code].sort_values('t')
    return g['t'].to_numpy(), g['o'].to_numpy(float), g['h'].to_numpy(float), g['l'].to_numpy(float), g['c'].to_numpy(float), np.nan_to_num(g['v'].to_numpy(float))


def _ret10(day):
    """09:00 봉 시가 → 09:59 봉 종가 등락(%). 10:00 앞 봉이 30개 미만이면 None"""
    if day is None: return None
    i9 = bisect_left(day.t, 90000); i10 = bisect_left(day.t, 100000)
    if i10 - i9 < 30 or not day.o[i9]: return None
    return (float(day.c[i10 - 1]) / float(day.o[i9]) - 1) * 100


def values(X, d):
    """그날 10:00 에 알 수 있던 값들(없는 것은 None). 미래 값을 읽지 않는다"""
    v = {}
    # ── 선물 1분봉(값·거래량)
    b = _fut(X, d); day = X.day('FUT', d)
    if b is not None:
        t, o, h, l, c, vol = b; i10 = bisect_left(t, 100000)
        if i10 >= 30:
            o0, c10 = float(o[0]), float(c[i10 - 1]); hi, lo = float(h[:i10].max()), float(l[:i10].min())
            v['r_open'] = (c10 / o0 - 1) * 100
            i9, i930 = bisect_left(t, 90000), bisect_left(t, 93000)
            if i9 < i10: v['r_0900'] = (c10 / float(o[i9]) - 1) * 100
            if i930 < i10: v['r_30'] = (c10 / float(o[i930]) - 1) * 100
            if day is not None and day.pc: v['gap'] = (o0 / float(day.pc) - 1) * 100
            if hi > lo: v['pos'] = (c10 - lo) / (hi - lo)
            v['rng'] = (hi / lo - 1) * 100
            w = vol[:i10]; tot = float(w.sum())
            if tot > 0:
                v['vol10'] = tot
                v['vwap_d'] = (c10 / float(((h[:i10] + l[:i10] + c[:i10]) / 3 * w).sum() / tot) - 1) * 100
                v['updn'] = float(w[c[:i10] > o[:i10]].sum() - w[c[:i10] < o[:i10]].sum()) / tot
    v['r_k'] = _ret10(X.day('K200', d)); v['r_s'] = _ret10(X.day('STK:005930', d))
    if v.get('r_k') is not None and v.get('r_s') is not None: v['s_rel'] = v['r_s'] - v['r_k']
    # ── 전날
    p = X.prev.get(d)
    if p:
        bp = _fut(X, p); dp = X.day('FUT', p)
        if bp is not None and dp is not None and dp.pc:
            v['p_ret'] = (float(bp[4][-1]) / float(dp.pc) - 1) * 100; v['p_rng'] = (float(bp[2].max()) / float(bp[3].min()) - 1) * 100
        fl = X.flow(p)
        if fl is not None and len(fl[0]):
            i = int(np.searchsorted(fl[0], 56700, 'right')) - 1                    # 15:45 까지의 마지막 값 — 15:30 뒤까지 기록이 있을 때만
            if i >= 0 and fl[0][i] >= 55800: v['p_ff'] = float(fl[1][i])
    ft = getattr(X, 'feat', {}).get(d) or {}
    for k_, n_ in (('ngt', 'night'), ('us', 'us_on')):
        x = ft.get(n_)
        if x is not None and x == x: v[k_] = float(x)
    v['wd'] = _date(int(d[:4]), int(d[5:7]), int(d[8:10])).weekday()
    # ── 선물 투자자(계약) — D1 은 에이전트와 같은 함수로
    fl = X.flow(d)
    if fl is not None: v['ff'] = L.sig_at(fl[0], fl[1])
    v['ff_m'] = _last(_csv(X, d, '_money'), 'fut_f_ct', stale=180)          # 다른 수집기(돈의 흐름 분 기록)의 같은 값 — 후보에는 쓰지 않고, 5초 기록이 빈 날을 알리는 데만 씀
    f = _csv(X, d, '')
    for k_, col in (('fi', 'f_orgn_ntby_qty'), ('fp', 'f_prsn_ntby_qty'), ('fs', 'f_scrt_ntby_qty'), ('ft', 'f_ivtr_ntby_qty'), ('fn', 'f_fund_ntby_qty')):
        v[k_] = _last(f, col)
    for k_, col in (('ff', 'f_frgn_ntby_qty'), ('fi', 'f_orgn_ntby_qty'), ('fp', 'f_prsn_ntby_qty')):
        a = _last(f, col, T=T0930)
        if a is not None and v.get(k_) is not None: v[k_ + '30'] = v[k_] - a
    # ── 주식선물 투자자별·미결제(_x — 한국투자 시장 코드 999·S001 = 주식선물 시장 전체, 코스피 현물이 아님. 2026-12-27 이름만 바로잡음) · 프로그램(_prog)
    x = _csv(X, d, '_x')
    for k_, col in (('sf', 's_frgn_ntby_tr_pbmn'), ('si', 's_orgn_ntby_tr_pbmn'), ('sp', 's_prsn_ntby_tr_pbmn'), ('oi', 'fut_oi_chg')): v[k_] = _last(x, col)
    pg = _csv(X, d, '_prog')
    for k_, col in (('pn', 'nabt_smtn_ntby_tr_pbmn'), ('pa', 'arbt_smtn_ntby_tr_pbmn')): v[k_] = _last(pg, col, stale=180)
    # ── 선물 체결(_tick): 매수 체결량 − 매도 체결량
    tk = _csv(X, d, '_tick')
    if tk is not None and {'buy', 'sell'} <= set(tk.columns):
        s = tk['s'].to_numpy(); bs = (pd.to_numeric(tk['buy'], errors='coerce').fillna(0) - pd.to_numeric(tk['sell'], errors='coerce').fillna(0)).to_numpy(float)
        for k_, t0, need in (('tb', T0845, 2700), ('tb30', T0930, 1080)):
            m = (s >= t0) & (s < T10); u = np.unique(s[m])
            if len(u) >= need and float(np.diff(np.concatenate(([t0], u, [T10]))).max()) <= 180: v[k_] = float(bs[m].sum())
    # ── 선물 최우선 호가(_spread) · 옵션 거래량(_opt)
    sp = _csv(X, d, '_spread')
    if sp is not None and 'kind' in sp.columns:
        m = (sp['kind'] == 'fut').to_numpy()
        bq, aq = _last(sp, 'bid_q', stale=180, rows=m), _last(sp, 'ask_q', stale=180, rows=m)
        if bq is not None and aq is not None and bq + aq > 0: v['imb'] = (bq - aq) / (bq + aq)
    op = _csv(X, d, '_opt')
    if op is not None and {'cp', 'vol', 'code'} <= set(op.columns):
        w = op[(op['s'] < T10) & (op['s'] >= T10 - 180)]
        if len(w):
            w = w.groupby('code').tail(1); vv = pd.to_numeric(w['vol'], errors='coerce').fillna(0)
            pv, cv = float(vv[w['cp'] == 'P'].sum()), float(vv[w['cp'] == 'C'].sum())
            if pv > 0 and cv > 0: v['pcr'] = pv / cv
    return v


def board_calls(X, d, AG):
    """기존 판의 처음 설정 방향(모두 10:00 전에 아는 값) — 에이전트의 dir 함수를 그대로 씀"""
    out = {}
    for aid, _ in BOARDS:
        a = AG.get(aid)
        if a is None or 'dir' not in a: continue
        try: dn = a['dir'](X, d, dict(a['default']))[0]
        except Exception: dn = 0
        out['b_' + aid] = int(dn) if dn in (1, -1) else 0
    return out


def outcome(X, d):
    """결과: 선물 10:01 봉 시가 → 그날 마지막 값. up = 오름 +1 · 내림 −1 · 같음 0, nl·ns = 매수·매도했을 때 순수익(%)"""
    day = X.day('FUT', d)
    if day is None: return None
    rl, rs = simulate(day, 1, L.T_IN, 154500), simulate(day, -1, L.T_IN, 154500)
    if rl is None or rs is None: return None
    o = dict(up=sgn(rl['gross']), g=rl['gross'], nl=rl['net'], ns=rs['net'], sam=None)
    ds = X.day('STK:005930', d)
    if ds is not None:
        r = simulate(ds, 1, L.T_IN, 153000)
        if r is not None: o['sam'] = sgn(r['gross'])
    return o


# ── 후보 목록 ────────────────────────────────────────────────────────────────────────────────
def S(k): return lambda v: sgn(v.get(k))
def N(k): return lambda v: -sgn(v.get(k))


def W(cond):
    """거르기: D1(외국인 선물 누적 부호)을 따르되 조건이 참인 날만"""
    def f(v):
        s = sgn(v.get('ff'))
        if not s: return 0
        try: ok = cond(v, s)
        except Exception: ok = False
        return s if ok else 0
    return f


def _pos3(v): return 0 if v.get('pos') is None else (1 if v['pos'] >= 2 / 3 else -1 if v['pos'] <= 1 / 3 else 0)
def _gt(k, th): return lambda v, s: v.get(k) is not None and v[k] > th


def _vote(keys, need):
    def f(v):
        xs = [x for x in (k(v) if callable(k) else sgn(v.get(k)) for k in keys) if x]
        return sgn(sum(xs)) if len(xs) >= need else 0
    return f


def _gap_same(v):
    g = sgn(v.get('gap')); return g if g and g == sgn(v.get('r_open')) else 0


# (번호, 이름, 묶음, 종류 dir 방향·filt 거르기, 으뜸(판정함), 긴 이력을 볼 수 있음, 부름 함수)
CANDS = [
    ('D1', '외국인 선물 누적 부호(지금 규칙)', '선물 수급', 'dir', 1, 0, S('ff')),
    ('D2', '기관 선물 누적의 반대', '선물 수급', 'dir', 1, 0, N('fi')),
    ('D3', '개인 선물 누적의 반대', '선물 수급', 'dir', 1, 0, N('fp')),
    ('D4', '외국인 선물 09:30→10:00 변화 부호', '선물 수급', 'dir', 1, 0, S('ff30')),
    ('D5', '주식선물 외국인 누적 부호', '주식선물·프로그램', 'dir', 1, 0, S('sf')),
    ('D6', '프로그램 비차익 누적 부호', '주식선물·프로그램', 'dir', 1, 0, S('pn')),
    ('D7', '선물 체결 매수−매도 부호(첫 체결~10:00)', '체결·호가', 'dir', 1, 0, S('tb')),
    ('D8', '10:00 까지 선물 등락 부호', '값·거래량', 'dir', 1, 1, S('r_open')),
    ('D9', '아침 범위 안 자리(위 1/3 오름·아래 1/3 내림)', '값·거래량', 'dir', 1, 1, _pos3),
    ('D10', '삼성전자 09:00→10:00 등락 부호', '값·거래량', 'dir', 1, 1, S('r_s')),
    ('F1', '거르기: 외국인 부호와 10:00 까지 등락이 같은 날만', '거르기', 'filt', 1, 0, W(lambda v, s: sgn(v.get('r_open')) == s)),
    ('F2', '거르기: 외국인 누적 300계약 이상인 날만', '거르기', 'filt', 1, 0, W(lambda v, s: abs(v['ff']) >= 300)),
    # ── 탐색(기록·성적만, 판정 없음)
    ('X01', '금융투자 선물 누적의 반대', '선물 수급', 'dir', 0, 0, N('fs')),
    ('X02', '투신 선물 누적의 반대', '선물 수급', 'dir', 0, 0, N('ft')),
    ('X03', '연기금 선물 누적의 반대', '선물 수급', 'dir', 0, 0, N('fn')),
    ('X04', '기관 선물 09:30→10:00 변화의 반대', '선물 수급', 'dir', 0, 0, N('fi30')),
    ('X05', '개인 선물 09:30→10:00 변화의 반대', '선물 수급', 'dir', 0, 0, N('fp30')),
    ('X06', '주식선물 기관 누적 부호', '주식선물·프로그램', 'dir', 0, 0, S('si')),
    ('X07', '주식선물 개인 누적의 반대', '주식선물·프로그램', 'dir', 0, 0, N('sp')),
    ('X08', '프로그램 차익 누적 부호', '주식선물·프로그램', 'dir', 0, 0, S('pa')),
    ('X09', '선물 체결 매수−매도 부호(09:30~10:00)', '체결·호가', 'dir', 0, 0, S('tb30')),
    ('X10', '미결제가 늘었을 때 10:00 까지 등락 방향', '체결·호가', 'dir', 0, 0, lambda v: sgn(v.get('r_open')) if (v.get('oi') or 0) > 0 else 0),
    ('X11', '선물 최우선 호가 잔량 쏠림(매수 잔량이 많으면 오름)', '체결·호가', 'dir', 0, 0, S('imb')),
    ('X12', '옵션 풋÷콜 거래량(1 미만 오름·1 초과 내림)', '체결·호가', 'dir', 0, 0, lambda v: 0 if v.get('pcr') is None else (1 if v['pcr'] < 1 else -1 if v['pcr'] > 1 else 0)),
    ('X13', '09:00→10:00 선물 등락 부호', '값·거래량', 'dir', 0, 1, S('r_0900')),
    ('X14', '09:30→10:00 선물 등락 부호', '값·거래량', 'dir', 0, 1, S('r_30')),
    ('X15', '밤사이 갭 부호', '값·거래량', 'dir', 0, 1, S('gap')),
    ('X16', '갭과 10:00 까지 등락이 같은 쪽일 때 그 방향', '값·거래량', 'dir', 0, 1, _gap_same),
    ('X18', '거래량가중평균보다 위면 오름·아래면 내림', '값·거래량', 'dir', 0, 1, S('vwap_d')),
    ('X19', '오른 분 거래량 − 내린 분 거래량 부호', '값·거래량', 'dir', 0, 1, S('updn')),
    ('X20', 'KODEX 200 09:00→10:00 등락 부호', '값·거래량', 'dir', 0, 1, S('r_k')),
    ('X21', '삼성전자 − KODEX 200 상대 등락 부호', '값·거래량', 'dir', 0, 1, S('s_rel')),
    ('X22', '전날 선물 등락 부호', '값·거래량', 'dir', 0, 1, S('p_ret')),
    ('X23', '전날 외국인 선물 누적(마감) 부호', '선물 수급', 'dir', 0, 0, S('p_ff')),
    ('X24', '야간선물 방향', '밤사이', 'dir', 0, 0, S('ngt')),
    ('X25', '간밤 미국(S&P500) 방향', '밤사이', 'dir', 0, 0, S('us')),
] + [('X%d' % (30 + i), '기존 판: ' + nm, '기존 판', 'dir', 0, 0, (lambda k: lambda v: v.get(k) or 0)('b_' + aid)) for i, (aid, nm) in enumerate(BOARDS)] + [
    ('X41', '수급 다수결(선물 외국인·주식선물 외국인·프로그램 비차익·체결, 3개 이상 있을 때)', '묶음', 'dir', 0, 0, _vote(['ff', 'sf', 'pn', 'tb'], 3)),
    ('X42', '값 다수결(10:00 까지 등락·범위 가운데 위아래·거래량가중평균, 3개 모두 있을 때)', '묶음', 'dir', 0, 1,
     _vote(['r_open', lambda v: 0 if v.get('pos') is None else sgn(v['pos'] - 0.5), 'vwap_d'], 3)),
    ('G01', '거르기: 외국인 누적 700계약 이상', '거르기', 'filt', 0, 0, W(lambda v, s: abs(v['ff']) >= 700)),
    ('G02', '거르기: 주식선물 외국인도 같은 쪽', '거르기', 'filt', 0, 0, W(lambda v, s: sgn(v.get('sf')) == s)),
    ('G03', '거르기: 프로그램 비차익도 같은 쪽', '거르기', 'filt', 0, 0, W(lambda v, s: sgn(v.get('pn')) == s)),
    ('G04', '거르기: 선물 체결도 같은 쪽', '거르기', 'filt', 0, 0, W(lambda v, s: sgn(v.get('tb')) == s)),
    ('G05', '거르기: 기관이 반대편', '거르기', 'filt', 0, 0, W(lambda v, s: sgn(v.get('fi')) == -s)),
    ('G06', '거르기: 09:30→10:00 에도 같은 쪽으로 늘어남', '거르기', 'filt', 0, 0, W(lambda v, s: sgn(v.get('ff30')) == s)),
    ('G07', '거르기: 밤사이 갭도 같은 쪽', '거르기', 'filt', 0, 0, W(lambda v, s: sgn(v.get('gap')) == s)),
    ('G08', '거르기: 10:00 까지 등락과 반대인 날만', '거르기', 'filt', 0, 0, W(lambda v, s: sgn(v.get('r_open')) == -s)),
    ('G09', '거르기: 아침 범위가 앞 20일 가운데 값보다 큼', '거르기', 'filt', 0, 0, W(_gt('rng_rel', 1))),
    ('G10', '거르기: 아침 거래량이 앞 20일 가운데 값보다 큼', '거르기', 'filt', 0, 0, W(_gt('vol_rel', 1))),
    ('G11', '거르기: 전날 고가÷저가 3% 이상(흔들린 날 다음)', '거르기', 'filt', 0, 0, W(lambda v, s: v.get('p_rng') is not None and v['p_rng'] >= 3)),
    ('G12', '거르기: 전날 고가÷저가 3% 미만(조용한 날 다음)', '거르기', 'filt', 0, 0, W(lambda v, s: v.get('p_rng') is not None and v['p_rng'] < 3)),
    ('G13', '거르기: 옵션 만기 요일(월·목)', '거르기', 'filt', 0, 0, W(lambda v, s: v.get('wd') in (0, 3))),
    ('G14', '거르기: 옵션 만기 요일이 아님(화·수·금)', '거르기', 'filt', 0, 0, W(lambda v, s: v.get('wd') in (1, 2, 4))),
] + [('G%d' % (15 + i), '거르기: %s요일' % w_, '거르기', 'filt', 0, 0, W((lambda i_: lambda v, s: v.get('wd') == i_)(i))) for i, w_ in enumerate('월화수목금')] + [
    ('G20', '거르기: 09:10판 방향도 같은 쪽', '거르기', 'filt', 0, 0, W(lambda v, s: v.get('b_reach_post') == s)),
    ('G21', '거르기: 야간선물도 같은 쪽', '거르기', 'filt', 0, 0, W(lambda v, s: sgn(v.get('ngt')) == s)),
]
SHOW = ['ff', 'fi', 'fp', 'ff30', 'sf', 'pn', 'tb', 'r_open', 'pos', 'r_s']        # 웹판 날짜별 줄에 같이 적는 값


# ── 성적·판정 ────────────────────────────────────────────────────────────────────────────────
def binom_p(k, n):
    """맞을 확률이 50% 일 때 n 번 중 k 번 이상 맞을 확률(한쪽)"""
    return None if n <= 0 else sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n


def bh(ps):
    """벤저미니–호크버그 보정 q(순서 그대로 돌려줌). None 은 빼고 셈"""
    idx = [i for i, p in enumerate(ps) if p is not None]; m = len(idx); q = [None] * len(ps); prev = 1.0
    for rank, i in reversed(list(enumerate(sorted(idx, key=lambda i: ps[i]), 1))):
        prev = min(prev, ps[i] * m / rank); q[i] = prev
    return q


def stat(rows):
    """rows = [(날짜, 부름 ±1, 결과)] → 부른 날·맞은 수·거래당 순수익 평균·같은 날 무조건 매수/매도 평균"""
    n = len(rows)
    if not n: return dict(n=0)
    hit = sum(1 for _, c, o in rows if c == o['up']); nets = [o['nl'] if c > 0 else o['ns'] for _, c, o in rows]
    return dict(n=n, hit=hit, pct=round(100 * hit / n, 1), mean=round(float(np.mean(nets)), 4), sum=round(float(np.sum(nets)), 2),
                bl=round(float(np.mean([o['nl'] for _, _, o in rows])), 4), bs=round(float(np.mean([o['ns'] for _, _, o in rows])), 4), lg=sum(1 for _, c, _ in rows if c > 0))


def evalue(rows):
    """내기 점수: 맞으면 (1+λ)배·틀리면 (1−λ)배, 거는 크기 λ 다섯 가지의 평균. 우연(맞을 확률 50% 이하)이면 평균적으로 1 을 넘지 못한다"""
    w = [1.0] * len(LAM)
    for _, c, o in rows:
        x = 1 if c == o['up'] else -1
        w = [wi * (1 + lam * x) for wi, lam in zip(w, LAM)]
    return float(np.mean(w))


def better(s): return s.get('n', 0) > 0 and s['mean'] > 0 and s['mean'] > max(s['bl'], s['bs'])


def build(X, dates, now, state=None, AG=None):
    """(웹판 자료, 새 기록) — state = paper/state/a10x.json 의 내용(없으면 빈 것). 12-28 부터의 날은 처음 계산한 부름·결과를 그대로 둔다(뒤에 자료가 고쳐져도 기록은 안 바뀜)."""
    _C.clear()
    if AG is None:
        from paper import agents as A
        AG = {a['id']: a for a in A.AGENTS}
    state = dict(state or {}); frozen = dict(state.get('days') or {}); stamp = now.strftime('%Y-%m-%d %H:%M')
    vals, outs = {}, {}
    for d in dates:
        o = outcome(X, d)
        if o is None: continue
        v = values(X, d); v.update(board_calls(X, d, AG)); vals[d] = v; outs[d] = o
    ds = sorted(vals); hist = {'rng': [], 'vol10': []}
    for d in ds:                                               # 앞 20일(값이 있는 날, 10일 이상) 가운데 값과 견줌 — 그날보다 앞의 날만 씀
        for k, rk in (('rng', 'rng_rel'), ('vol10', 'vol_rel')):
            x = vals[d].get(k); h = hist[k][-20:]
            if x is not None and len(h) >= 10 and float(np.median(h)) > 0: vals[d][rk] = x / float(np.median(h))
            if x is not None: hist[k].append(x)
    calls = {d: {c[0]: int(c[6](vals[d])) for c in CANDS} for d in ds}
    redo = 0
    for d in ds:                                               # 앞으로 쌓이는 날: 처음 계산한 값을 기록으로 굳힘
        if d < FWD: continue
        now_c = {k: x for k, x in calls[d].items() if x}; now_o = {k: outs[d][k] for k in ('up', 'g', 'nl', 'ns', 'sam')}
        if d in frozen:
            fz = frozen[d]; ids = set(fz.get('ids') or [])
            if any(now_c.get(k, 0) != fz['c'].get(k, 0) for k in ids) or now_o['up'] != fz['o']['up']: redo += 1     # 다시 계산하면 달라지는 날 수(기록은 그대로 둠)
            calls[d] = {k: (fz['c'].get(k, 0) if k in ids else 0) for k in calls[d]}       # 그 뒤에 더한 후보는 더한 날부터만 기록됨(지난 기록에 끼워 넣지 않음)
            outs[d] = dict(outs[d], **fz['o'])
        else:
            frozen[d] = dict(o=now_o, c=now_c, ids=[c[0] for c in CANDS], at=stamp)
    first_fwd = {c[0]: None for c in CANDS}
    for d in sorted(frozen):
        for k in frozen[d].get('ids') or []:
            if k in first_fwd and first_fwd[k] is None: first_fwd[k] = d
    rows_of = lambda cid, f: [(d, calls[d][cid], outs[d]) for d in ds if calls[d][cid] and f(d)]
    d1 = {d: calls[d]['D1'] for d in ds}
    out = []
    for cid, nm, grp, kind, pri, lh, _ in CANDS:
        past = stat(rows_of(cid, lambda d: PAST[0] <= d <= PAST[1])); allr = rows_of(cid, lambda d: True); fw = rows_of(cid, fwd_ok)
        long_ = stat(allr); h = len(allr) // 2
        long_['h1'] = {k: stat(allr[:h]).get(k) for k in ('n', 'mean')}; long_['h2'] = {k: stat(allr[h:]).get(k) for k in ('n', 'mean')}
        long_['p'] = None if not long_['n'] else round(binom_p(long_['hit'], long_['n']), 5)
        if allr: long_['from'], long_['to'] = allr[0][0], allr[-1][0]
        fwd = stat(fw); fwd['e'] = round(evalue(fw), 4); fwd['one'] = None if not fwd['n'] else round(100 * max(fwd['lg'], fwd['n'] - fwd['lg']) / fwd['n'], 1)
        item = dict(id=cid, nm=nm, grp=grp, kind=kind, pri=pri, lh=lh, past=past, long=long_, fwd=fwd, fwd_from=first_fwd.get(cid))
        if kind == 'filt':                                     # 걸러 낸 날(D1 은 불렀는데 이 거르기는 쉰 날)의 D1 성적
            for key, f in (('past', lambda d: PAST[0] <= d <= PAST[1]), ('fwd', fwd_ok)):
                r = [(d, d1[d], outs[d]) for d in ds if d1[d] and not calls[d][cid] and f(d)]
                item[key]['out'] = {k: stat(r).get(k) for k in ('n', 'hit', 'mean')}
        ld = [d for d in ds if calls[d][cid]]
        item['last'] = None if not ld else [ld[-1], calls[ld[-1]][cid]]
        out.append(item)
    # T1 지난 날
    for it in out:
        s = it['past']
        it['t1'] = '자료 모자람' if s['n'] < T1_N else ('지난 날 좋음(이미 본 날)' if s['pct'] >= T1_PCT and better(s) else '지난 날 미달')
    # T2 긴 이력(값·거래량 후보만)
    lhs = [it for it in out if it['lh'] and it['long']['n']]
    for it, q in zip(lhs, bh([it['long']['p'] for it in lhs])):
        s = it['long']; s['q'] = None if q is None else round(q, 5)
        ok = (s['h1']['mean'] or 0) > 0 and (s['h2']['mean'] or 0) > 0 and q is not None and q <= ALPHA and better(s)
        it['t2'] = '긴 이력 통과' if ok else ('긴 이력 미달' if s['n'] >= 100 else '긴 이력 미달(날 수 적음)')      # 판정은 그대로(통과 못 함) — 날 수가 100 미만이면 그 까닭을 곁에 적을 뿐
    for it in out:
        if 't2' not in it: it['t2'] = '긴 이력 없음' if not it['lh'] else '자료 모자람'
    # T3 앞으로 쌓이는 날 — 으뜸 12개를 함께 보정(e-BH)
    pri = sorted([it for it in out if it['pri']], key=lambda it: -it['fwd']['e']); m = len(pri); k_ok = 0
    for k, it in enumerate(pri, 1):
        if it['fwd']['e'] >= m / (ALPHA * k): k_ok = k
    passed = [it['id'] for it in pri[:k_ok]]
    for it in out:
        s = it['fwd']
        if not it['pri']: it['t3'] = '탐색(판정 없음)'; continue
        ok = it['id'] in passed and s['n'] >= N_FWD_MIN and better(s) and (s['one'] or 100) < 90
        it['t3'] = '통과' if ok else ('미달' if s['n'] >= N_FWD_END else '쌓는 중')
        s['need'] = round(m / (ALPHA * (pri.index(it) + 1)), 1)
    days = []
    for d in [x for x in ds if x >= PAST[0]][-KEEP:]:
        v = vals[d]; o = outs[d]
        days.append(dict(d=d, live=d >= FWD, **({'late': 1} if d in LATE else {}), up=o['up'], g=round(o['g'], 2), sam=o['sam'], c={k: x for k, x in calls[d].items() if x and k[0] in 'DF'},
                         v={k: (None if v.get(k) is None else round(float(v[k]), 3 if k == 'pos' else 2)) for k in SHOW}))
    nf = len([d for d in ds if fwd_ok(d)])
    gaps = [dict(d=d, ff_m=vals[d].get('ff_m'), up=outs[d]['up'], g=round(outs[d]['g'], 2)) for d in ds if d >= PAST[0] and vals[d].get('ff') is None]     # 10:00 값(5초 기록)이 빈 날과, 분 기록에 남은 값
    hourly = None
    try:                                                       # 더 긴 무료 시간봉 시험(한 번 돌린 결과 — 참고 줄, 판정에 넣지 않음)
        hj = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'research', 'a10x_hourly_1226.json'), encoding='utf-8'))
        hourly = dict(lines=hj.get('lines'), check=hj.get('check'), cost_pct=hj.get('cost_pct'), src=hj.get('src'), run=hj.get('run'))
    except Exception: pass
    doc = dict(built=now.strftime('%Y-%m-%d %H:%M KST'), study='S-1226H', first=ds[0] if ds else None, last=ds[-1] if ds else None, past=list(PAST), fwd_from=FWD,
               n=dict(long=len(ds), flow=len([d for d in ds if vals[d].get('ff') is not None]), past=len([d for d in ds if PAST[0] <= d <= PAST[1]]), fwd=nf),
               ebh=dict(m=m, alpha=ALPHA, k=k_ok, passed=passed, lam=list(LAM), n_min=N_FWD_MIN, n_end=N_FWD_END), t1=dict(n=T1_N, pct=T1_PCT),
               cands=out, days=days, redo=redo, gaps=gaps, hourly=hourly,
               notes=['지난 날(%s~%s)은 이미 여러 번 살펴본 날이라 그 성적은 좋게 나오기 쉽습니다 — 참고로만 봅니다.' % (PAST[0][5:], PAST[1][5:]),
                      '긴 이력은 선물 1분봉이 있는 모든 날(값·거래량 후보만). 선물 투자자 분 단위 기록은 2026-11-26 부터라 수급 후보에는 긴 이력이 없습니다.',
                      '확정 판정은 %s 부터 쌓이는 날로만 내립니다. 내기 점수는 맞으면 늘고 틀리면 줄며, 우연이면 평균적으로 1 을 넘지 못합니다. 으뜸 %d개 가운데 가장 높은 점수가 %d 이상이어야 통과입니다.' % (FWD[5:], m, round(m / ALPHA)),
                      '수익률은 선물을 10:01 봉 시가에 들어가 그날 마지막 값에 나온 순수익(수수료·호가 1칸)의 거래당 평균·단순 합계입니다. 모의 계산이며 실제 주문은 없습니다.'])
    state['days'] = {d: frozen[d] for d in sorted(frozen)}; state['v'] = 1; state['updated'] = stamp
    return doc, state


def summary(doc):
    """로그용 한 줄씩(으뜸만)"""
    L_ = []
    for it in doc['cands']:
        if not it['pri']: continue
        p, g, f = it['past'], it['long'], it['fwd']
        L_.append(f"  {it['id']:<4}{it['nm'][:26]:<28} 지난 {p.get('hit', 0)}/{p['n']} {p.get('mean', 0):+.3f}% [{it['t1']}] · 긴 {g.get('hit', 0)}/{g['n']} {g.get('mean', 0):+.3f}% q={g.get('q')} [{it['t2']}] · 앞으로 {f.get('hit', 0)}/{f['n']} E={f['e']} [{it['t3']}]")
    return L_

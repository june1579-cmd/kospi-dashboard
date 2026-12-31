# 모의투자 연구소 — 계산 본체(2026-12-05 사용자 요청). GitHub Actions(paper 워크플로)에서만 돌린다.
#   ① 모든 에이전트의 모든 꼴(변형)을 분봉이 있는 전 기간에 가상 거래 → ② 앞 60% 날짜에서 고른 도전자 1개를 뒤 40% 날짜에서 시험,
#   잠금 기준(paper/rules.json)을 통과하면 '지금 쓰는 설정'을 자동으로 바꿈 → ③ 통합 에이전트 → ④ 시각별 지도·진단 →
#   ⑤ 실전 기록(2026-12-07~, 그날 장이 열리기 전의 설정으로만) → ⑥ 다음 거래일용 값 찍어 두기 → ⑦ 웹판 자료(docs/paper/data/paper.json)
#   python paper/run.py --bars _bars/bars --pdata _pdata --flow _flow --theme _theme --deriv _deriv/deriv/data
#   2026-12-07(사용자 지시 '최대로 진행 · 옵션까지'): 옵션 에이전트(장부·등급 따로) · 등록일 기록(paper/state/registry.json)과 '등록 뒤 실전 확인' ·
#     시험 횟수 보정 p(표시만) · 장중 판 값 쌓기(hist_mid.json). 기존 에이전트의 거래 계산은 그대로다.
import argparse, csv, hashlib, json, os, sys, time
from datetime import datetime, timedelta, timezone, date
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from paper.core import Data, simulate, RULES, jload, jsave, HERE, NAMES
from paper import agents as A

GATE = RULES['gate']; ST = os.path.join(HERE, 'state'); LIVE = os.path.join(HERE, 'ledger', 'live.csv'); LIVE_OPT = os.path.join(HERE, 'ledger', 'live_opt.csv')
LC = GATE.get('live_confirm') or dict(min_days=10, min_trades=5)
LIVE_COLS = ['date', 'agent', 'inst', 'name', 'side', 'dir', 't_in', 'px_in', 't_out', 'px_out', 'why', 'gross', 'cost', 'net', 'synth', 'late', 'params', 'note', 'made']
OPT_COLS = LIVE_COLS + ['prem', 'dte']                    # 옵션 장부: 프리미엄 대비 %(참고)·만기까지 거래일
kst_now = lambda: datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)
r2 = lambda v: None if v is None or v != v else round(float(v), 2)
r3 = lambda v: None if v is None or v != v else round(float(v), 3)
hm = lambda t: f'{int(t) // 10000:02d}:{int(t) // 100 % 100:02d}'
LAB = {'t_in': '들어가는 시각', 't_out': '나오는 시각', 'veh': '사는 것', 'sl': '손절(코스피200 기준 %)', 'th': '기준', 'mode': '방향', 'score': '방향 잣대', 'exit': '나오는 법',
       'up': '상승 확률 기준', 'risk': '위험 확률 기준', 'src': '보는 값', 'kind': '보는 값', 'q': '들어가는 자리', 't_last': '들어갈 수 있는 마지막 시각', 'T': '고르는 시각',
       'N': '종목 수', 'gate': '조건', 'long': '정상 단계', 'w': '무게', 'days': '거래하는 날',
       'win': '보는 구간(분)', 'ref': '기준 값', 'when': '거래 구간', 'look': '되돌아보는 분', 'hold': '들고 있는 분(0 = 15:15 까지)', 'n': '기준 수', 'cash': '현금 상태일 때', 'who': '누구',
       'board': '판', 'pull': '꺾이면 나오는 크기(%)', 'back': '외국인이 반대로 간 계약 수', 'sig': '신호', 'hi': '폭 순위 기준', 'side': '사는·파는 쪽', 'day': '거래하는 날', 'dte': '만기', 'stop': '손절', 'span': '폭 재는 법', 'nd': '견주는 날 수',
       'k': '전일 폭의 배수', 'cond': '조건', 'g': '갭 기준(%)', 'mult': '거래량 배수', 'cut': '종가 자리 기준', 'rmin': '그날 폭 기준(%)'}      # 2026-12-26 패턴 탐색 S-1226P
VEHN = {'etf': 'KODEX 200 / 인버스', 'lev': '레버리지 / 인버스2X', 'fut': '코스피200 선물 매수 / 매도'}


def ptext(p):
    out = []
    for k, v in p.items():
        if k in ('t_in', 't_out', 't_last', 'T'): v = hm(v)
        elif k == 'veh': v = VEHN.get(v, v)
        elif k == 'sl': v = '없음' if not v else f'{v}%'
        out.append(f'{LAB.get(k, k)} {v}')
    return ' · '.join(out)


def run_plans(X, d, plans, tag=None):
    out = []
    for pl in plans or []:
        if pl is None: continue
        assert int(RULES['session']['first_in']) <= pl['t_in'] and pl['t_out'] <= int(RULES['session']['flat_by']), '당일 청산 규칙 밖의 주문'
        if pl.get('opt'):                                    # 옵션 구조 거래(paper/opt.py) — 수익률은 기초자산 기준 %
            r = X.O.trade(X, d, pl)
            if r is None: continue
            r.update(date=d, inst='OPT:' + pl['opt']['struct'], side=pl['side'], dir=pl.get('dir', pl['side']), note=pl.get('note') or '', alt=pl.get('alt'))
            out.append(r); continue
        day = X.day(pl['inst'], d)
        if day is None: continue
        r = simulate(day, pl['side'], pl['t_in'], pl['t_out'], tp_px=pl.get('tp_px'), sl_pct=pl.get('sl_pct'), touch_px=pl.get('touch_px'), t_last=pl.get('t_last'))
        if r is None: continue
        r.update(date=d, inst=pl['inst'], name=day.name, side=pl['side'], dir=pl.get('dir', pl['side']), note=pl.get('note') or '', synth=bool(day.synth), alt=pl.get('alt'))
        out.append(r)
    return out


def trades_of(X, a, p, dates):
    out = []
    for d in dates:
        try: pls = a['plans'](X, d, p)
        except Exception as e:
            X.notes.append(f"{a['id']} {d} 계산 오류 {repr(e)[:80]}"); pls = []
        out += run_plans(X, d, pls)
    return out


def stats(tr):
    if not tr: return dict(n=0)
    x = np.array([t['net'] for t in tr], float); cum = np.cumsum(x); peak = np.maximum.accumulate(np.maximum(cum, 0))
    return dict(n=len(x), days=len({t['date'] for t in tr}), hit=r2(100 * (x > 0).mean()), mean=r3(x.mean()), sum=r2(x.sum()), best=r2(x.max()), worst=r2(x.min()),
                mdd=r2((peak - cum).max()), cost=r3(np.mean([t['cost'] for t in tr])), gross=r3(np.mean([t['gross'] for t in tr])))


def boot_p(tr, seed):
    """평균 순수익률이 0 이하일 확률 — 날짜 묶음 부트스트랩(같은 날 거래는 함께 뽑는다)"""
    if len(tr) < 5: return None
    by = {}
    for t in tr: by.setdefault(t['date'], []).append(t['net'])
    s = np.array([sum(v) for v in by.values()]); c = np.array([len(v) for v in by.values()]); n = len(s)
    if n < 5: return None
    rng = np.random.RandomState(seed % (2 ** 31)); idx = rng.randint(0, n, size=(GATE['boot'], n))
    m = s[idx].sum(axis=1) / c[idx].sum(axis=1)
    return round(float((m <= 0).mean()), 4)


def seed_of(aid): return GATE['seed'] + int(hashlib.sha256(aid.encode()).hexdigest()[:6], 16)


def split(tr, cut): return [t for t in tr if t['date'] < cut], [t for t in tr if t['date'] >= cut]


def base_alts(X, tr, period_dates):
    """견줄 값: 같은 날·같은 시각·같은 종목으로 '무조건 매수'·'무조건 매도'를 했을 때의 평균 순수익률(%).
    방향을 고르는 눈이 없어도 얻는 몫(그 기간의 장중 쏠림)을 걸러 내려고 둔다. 살 수만 있는 묶음(NXT)은 그 기간 모든 날에 샀을 때와 견준다.
    한쪽만 거래하는 꼴(alt.uncond · alt.dn — 잠금 규칙 gate.one_sided, 2026-12-07)도 그 기간 모든 날에 같은 방향으로 무조건 거래한 것과 견준다:
    같은 날 무조건 매수(매도)와는 거래가 똑같아 '날을 고른 눈'을 잴 수 없기 때문이다. 돌려주는 uncond = 모든 날 기준인지."""
    if not tr or not any(t.get('alt') for t in tr): return dict(long=None, short=None, best=None)
    L, S = [], []
    a0 = next(t['alt'] for t in tr if t.get('alt'))
    if a0.get('optL'):                                       # 옵션: 같은 구조의 무조건 매수·무조건 매도(달력 에이전트는 그 기간 '매일'과 견줌)
        opl = lambda o_, alt: dict(opt=o_, inst='OPT', side=o_['side'], t_in=alt['t_in'], t_out=alt['t_out'])
        if a0.get('uncond'):
            for d in period_dates:
                for o_, acc in ((dict(a0['optL'], dte='전부'), L), (dict(a0['optS'], dte='전부'), S)):
                    r = run_plans(X, d, [opl(o_, a0)])
                    if r: acc.append(r[0]['net'])
        else:
            for t in tr:
                alt = t.get('alt')
                if not alt or not alt.get('optL'): continue
                for o_, acc in ((alt['optL'], L), (alt['optS'], S)):
                    r = run_plans(X, t['date'], [opl(o_, alt)])
                    if r: acc.append(r[0]['net'])
        ml = float(np.mean(L)) if L else None; ms = float(np.mean(S)) if S else None
        c = [v for v in (ml, ms) if v is not None]
        return dict(long=r3(ml), short=r3(ms), best=r3(max(c)) if c else None, uncond=bool(a0.get('uncond')))
    if a0.get('uncond'):
        dn0 = 1 if a0.get('inst') else (-1 if (a0.get('dn') or 1) < 0 else 1)
        for d in period_dates:
            if a0.get('inst'): pl = dict(inst=a0['inst'], side=1, t_in=a0['t_in'], t_out=a0['t_out'], sl_pct=a0.get('sl') or None)
            else: pl = A.veh_plan(X, d, dn0, a0['veh'], a0['t_in'], a0['t_out'], sl_und=a0.get('sl'))      # 한쪽만 거래하는 꼴: 같은 방향·같은 시각·같은 종목·같은 손절로 매일
            r = run_plans(X, d, [pl]) if pl else None
            if r: (L if dn0 > 0 else S).append(r[0]['net'])
    else:
        for t in tr:
            alt = t.get('alt')
            if not alt: continue
            for dn, acc in ((1, L), (-1, S)):
                if alt.get('inst'):
                    if alt.get('long_only') and dn < 0: continue
                    pl = dict(inst=alt['inst'], side=dn, t_in=t['t_in'], t_out=alt['t_out'], sl_pct=alt.get('sl') or None)
                else: pl = A.veh_plan(X, t['date'], dn, alt['veh'], t['t_in'], alt['t_out'], sl_und=alt.get('sl'))
                r = run_plans(X, t['date'], [pl])
                if r: acc.append(r[0]['net'])
    ml = float(np.mean(L)) if L else None; ms = float(np.mean(S)) if S else None
    c = [v for v in (ml, ms) if v is not None]
    return dict(long=r3(ml), short=r3(ms), best=r3(max(c)) if c else None, uncond=bool(a0.get('uncond')))


def vs_k200(X, tr, cut, live):
    """R-37(2026-12-16, 표시만 — 등급·통과 기준·장부에 쓰지 않음): 종목을 사는 에이전트의 거래마다 같은 날·같은 시각
    (들어간 시각 → 그 꼴의 나오는 시각, 견줄 값과 같은 자리)에 KODEX 200 을 샀을 때의 순수익률을 빼서 '시장 대비 초과'를 본다.
    비용 뺀 값끼리 뺀다(같은 돈으로 KODEX 200 을 샀을 때보다 얼마나 나았나). 실전 줄은 같은 날·종목·들어간 시각의 계산 거래가 가진
    나오는 시각을 쓰고, 없으면 15:15 로 본다. live_ex1 = 실전 합계에서 절댓값이 가장 큰 한 건을 뺀 값(한 건에 기댄 성적인지 보려고)."""
    memo = {}
    def k(d, t_in, t_out):
        key = (d, t_in, t_out)
        if key not in memo:
            try: r = run_plans(X, d, [dict(inst='K200', side=1, t_in=t_in, t_out=t_out)])
            except Exception: r = None
            memo[key] = r[0]['net'] if r else None
        return memo[key]
    def summ(pairs):
        if not pairs: return dict(n=0)
        ex = [a - b for a, b in pairs]; m = float(np.mean(ex)); sd = float(np.std(ex, ddof=1)) if len(ex) > 1 else 0.0
        return dict(n=len(ex), own=r3(float(np.mean([a for a, _ in pairs]))), k200=r3(float(np.mean([b for _, b in pairs]))), mean=r3(m),
                    t=r2(m / (sd / np.sqrt(len(ex)))) if sd > 0 else None, beat=r2(100 * float(np.mean([e > 0 for e in ex]))), sum=r2(sum(ex)))
    out_of = {(t['date'], t['inst'], int(t['t_in'])): (t.get('alt') or {}).get('t_out') for t in tr}
    P = []
    for t in tr:
        b = k(t['date'], int(t['t_in']), (t.get('alt') or {}).get('t_out') or 151500)
        if b is not None: P.append((t['date'], t['net'], b))
    Lp = []
    for r in live:
        b = k(r['date'], int(r['t_in']), out_of.get((r['date'], r['inst'], int(r['t_in']))) or 151500)
        if b is not None: Lp.append((float(r['net']), b))
    ln = [float(r['net']) for r in live]
    has_cut = bool(cut) and cut != '9999'
    res = dict(all=summ([(a, b) for _, a, b in P]), test=summ([(a, b) for d, a, b in P if d >= cut]) if has_cut else dict(n=0), live=summ(Lp),
               live_sum=r2(sum(ln)) if ln else None, live_ex1=r2(sum(ln) - max(ln, key=abs)) if len(ln) > 1 else None)
    try: res['beta'] = vs_beta(X, tr, cut if has_cut else None, live)
    except Exception as e: print(f"β 맞춘 초과(R-51) 계산 건너뜀: {e}", flush=True)
    return res


def vs_beta(X, tr, cut, live):
    """R-51(2026-12-25, 표시만 — 등급·통과 기준·장부에 쓰지 않음): 종목 에이전트의 장중 β 는 1 보다 낮아(R-06: 0.02~0.69)
    1:1 KODEX 200 초과는 지수가 내린 기간에 낮은 β 종목을 기계적으로 좋게 보이게 한다. 그래서 거래마다 같은 들어간→나오는 시각
    (그 거래의 실제 t_in·t_out)의 코스피200 선물 비용 전 수익 fg·비용 fc 를 붙이고, 앞 구간(date<cut) 거래로 β(종목 비용 전 수익을
    fg 에 회귀한 기울기)를 추정해 'β 맞춘 초과 = 순수익 − β×fg − |β|×fc' 를 본다. 앞 구간 짝이 10건 못 되면 None.
    t_day = 같은 날 거래를 평균한 뒤 날별 t(같은 날 묶음 때문에 건별 t 가 부풀지 않게)."""
    if not cut: return None
    fm = {}
    def fu(d, t_in, t_out):
        key = (d, t_in, t_out)
        if key not in fm:
            try: r = run_plans(X, d, [dict(inst='FUT', side=1, t_in=t_in, t_out=t_out)])
            except Exception: r = None
            fm[key] = (float(r[0]['gross']), float(r[0]['cost'])) if r else None
        return fm[key]
    rep = []
    for t in tr:
        try: f_ = fu(t['date'], int(t['t_in']), int(t['t_out']))
        except Exception: f_ = None
        if f_ and t.get('gross') is not None: rep.append((t['date'], float(t['gross']), float(t['net']), f_[0], f_[1]))
    fr = [r for r in rep if r[0] < cut]; te = [r for r in rep if r[0] >= cut]
    def slope(rows):
        if len(rows) < 10: return None
        xs = np.array([r[3] for r in rows]); ys = np.array([r[1] for r in rows]); vx = float(np.sum((xs - xs.mean()) ** 2))
        return float(np.sum((xs - xs.mean()) * (ys - ys.mean())) / vx) if vx > 0 else None
    b = slope(fr)
    if b is None: return None
    def summ(rows):
        if not rows: return dict(n=0)
        x = [r[2] - b * r[3] - abs(b) * r[4] for r in rows]; by = {}
        for r, v in zip(rows, x): by.setdefault(r[0], []).append(v)
        dv = [float(np.mean(v)) for v in by.values()]; sd = float(np.std(dv, ddof=1)) if len(dv) > 2 else 0.0
        return dict(n=len(x), days=len(dv), own=r3(float(np.mean([r[2] for r in rows]))), fut=r3(float(np.mean([r[3] for r in rows]))),
                    mean=r3(float(np.mean(x))), sum=r2(float(np.sum(x))), t_day=r2(float(np.mean(dv)) / (sd / np.sqrt(len(dv)))) if sd > 0 else None)
    lv = []
    for r in live:
        try:
            if r.get('gross') in (None, '') or r.get('t_out') in (None, ''): continue
            f_ = fu(r['date'], int(r['t_in']), int(r['t_out']))
            if f_: lv.append((r['date'], float(r['gross']), float(r['net']), f_[0], f_[1]))
        except Exception: continue
    bt = slope(te)
    return dict(b=r2(b), b_test=r2(bt) if bt is not None else None, n_front=len(fr), test=summ(te), live=summ(lv))


def grade_of(st_sel, st_test, p, base_best, fwd_ok=True):
    if not st_test.get('n'): return '기록 없음'
    if st_test['mean'] <= 0: return '미달'
    if (st_test['n'] >= GATE['min_test_trades'] and p is not None and p < GATE['p'] and (base_best is None or st_test['mean'] > base_best)
            and st_sel.get('n') and st_sel['mean'] > 0 and fwd_ok): return '통과'
    return '관찰'


def fwd_stats(tr, frm, dates):
    """등록 뒤 실전 확인(잠금 규칙 gate.live_confirm): frm(등록 다음 거래일 · 실전 시작일 뒤)부터의 거래만 센다"""
    x = [t['net'] for t in tr if t['date'] >= frm]; days = sum(1 for d in dates if d >= frm)
    sm = float(np.sum(x)) if x else 0.0
    return dict(frm=frm, days=days, n=len(x), sum=r2(sm), mean=r3(np.mean(x)) if x else None, need_days=LC['min_days'], need_n=LC['min_trades'],
                ok=bool(days >= LC['min_days'] and len(x) >= LC['min_trades'] and sm > 0))


def live_tot(rows):
    """실전 장부 합계(견줄 대상 제외) — 웹판에는 최근 200줄만 보내므로 합계·건수는 여기서 전체로 센다(2026-12-07)."""
    x = [float(r['net']) for r in rows if not A.BY_ID.get(r['agent'], {}).get('base')]
    return dict(n_main=len(x), sum=r2(float(np.sum(x))) if x else 0.0)


LIVE_KEYS = ('date', 'agent', 'name', 'side', 't_in', 't_out', 'px_in', 'px_out', 'why', 'net', 'late')
LIVE_NUM = {'side': int, 't_in': int, 't_out': int, 'late': int, 'dte': int, 'px_in': float, 'px_out': float, 'net': float, 'prem': float}


def live_pack(rows, keys):
    """실전 장부 전체(웹판 달력·종류별 성적 표용, 2026-12-16 사용자 요청) — 장부 줄 그대로, 숫자 칸만 숫자로. 줄을 고치거나 다시 계산하지 않는다."""
    out = []
    for r in sorted(rows, key=lambda r: (r['date'], r['agent'], str(r.get('t_in')))):
        row = []
        for k in keys:
            v = r.get(k)
            if v == '': v = None
            if v is not None and k in LIVE_NUM:
                try: v = LIVE_NUM[k](float(v))
                except (TypeError, ValueError): pass
            row.append(v)
        out.append(row)
    return out


def bh_q(ps):
    """시험 횟수 보정(벤저미니–호흐버그): 여러 에이전트를 함께 시험했을 때의 보정 p. 표시만 하고 기준에는 쓰지 않는다."""
    xs = sorted((p, i) for i, p in ps if p is not None); m = len(xs); q = {}; prev = 1.0
    for rank in range(m, 0, -1):
        p, i = xs[rank - 1]; prev = min(prev, p * m / rank); q[i] = round(prev, 4)
    return q, m


def evolve(X, aid, V, tr_fn, champ_p, dates, frm_of=None):
    """한 에이전트: 모든 꼴 계산 → 앞 구간에서 도전자 1개 고르기 → 뒤 구간에서 시험 → (잠금 기준 통과하면) 바꿀 설정.
    돌려주는 것: 요약 dict, 지금 설정의 거래, 새 설정(없으면 None), 구간을 나눈 날짜"""
    res = [(p, tr_fn(p)) for p in V]
    uni = sorted({t['date'] for _, tr in res for t in tr})
    cut = uni[int(len(uni) * GATE['select_frac'])] if len(uni) >= 5 else '9999'
    sel_dates = [d for d in dates if d < cut]; test_dates = [d for d in dates if d >= cut]
    ck = A.pkey(champ_p); champ_tr = next((tr for p, tr in res if A.pkey(p) == ck), None)
    if champ_tr is None: champ_tr = tr_fn(champ_p)
    best, best_s = None, None
    for p, tr in res:
        sel, _ = split(tr, cut)
        if len(sel) < 8: continue
        x = np.array([t['net'] for t in sel]); m = x.mean(); sd = x.std(ddof=1)
        if m <= 0 or sd <= 0: continue
        s = m / (sd / np.sqrt(len(x)))
        if best is None or s > best_s + 1e-12 or (abs(s - best_s) <= 1e-12 and A.pkey(p) < A.pkey(best[0])): best, best_s = (p, tr), s
    c_sel, c_test = split(champ_tr, cut); csl, cst = stats(c_sel), stats(c_test); cp = boot_p(c_test, seed_of(aid)); cb = base_alts(X, c_test, test_dates)
    info = dict(n_var=len(V), n_var_traded=sum(1 for _, tr in res if tr), cut=cut if cut != '9999' else None, first=uni[0] if uni else None, last=uni[-1] if uni else None, days=len(uni))
    new_p, chal = None, None
    if best is not None and A.pkey(best[0]) != ck:
        hp, htr = best; h_sel, h_test = split(htr, cut); hst = stats(h_test); hpv = boot_p(h_test, seed_of(aid + 'c')); hb = base_alts(X, h_test, test_dates)
        why = []; c_mean = (cst.get('mean') or 0) if cst.get('n') else 0
        if hst.get('n', 0) < GATE['min_test_trades']: why.append(f"시험 구간 거래 {hst.get('n', 0)}건(기준 {GATE['min_test_trades']}건)")
        if hst.get('n') and hst['mean'] <= 0: why.append(f"시험 구간 평균 {hst['mean']:+.3f}%(0 이하)")
        if hst.get('n') and (hpv is None or hpv >= GATE['p']): why.append(f"p {hpv if hpv is not None else '계산 불가'}(기준 {GATE['p']} 미만)")
        if hst.get('n') and hst['mean'] < c_mean + GATE['min_edge_pct']: why.append('지금 설정보다 0.02%p 이상 낫지 않음')
        if hst.get('n') and hb['best'] is not None and hst['mean'] < hb['best'] + GATE['min_edge_pct']: why.append(f"{'그 구간 모든 날 무조건 거래' if hb.get('uncond') else '같은 날 무조건 매수·매도'}({hb['best']:+.3f}%)보다 0.02%p 이상 낫지 않음")
        hf = fwd_stats(htr, frm_of(hp), dates) if frm_of else None
        if hf is not None and not hf['ok']: why.append(f"등록 뒤 실전 확인 {hf['days']}일 · {hf['n']}건 · 합계 {hf['sum']:+.2f}%(기준 {LC['min_days']}일 · {LC['min_trades']}건 · 합계 0 초과)")
        ok = not why
        chal = dict(params=hp, text=ptext(hp), sel=stats(h_sel), test=hst, p=hpv, base=hb, fwd=hf, passed=ok, why='통과 — 자동 반영' if ok else ' · '.join(why))
        if ok: new_p = hp
    cf = fwd_stats(champ_tr, frm_of(champ_p), dates) if frm_of else None
    info.update(champ=dict(params=champ_p, text=ptext(champ_p), all=stats(champ_tr), sel=csl, test=cst, p=cp, base=cb, fwd=cf), chal=chal)
    info['grade'] = grade_of(csl, cst, cp, cb['best'], cf['ok'] if cf else True)
    return info, champ_tr, new_p, cut


def ensemble_trades(X, p, champs, ctr, dates):
    """통합: 09:10 까지 방향을 낸 에이전트들의 방향을 그 전날까지의 성적(최근 40건 평균 순수익률, 0 아래는 0)으로 무게를 달아 합친다"""
    out = []; hist = {m: sorted(ctr.get(m, []), key=lambda t: (t['date'], t['t_in'])) for m in A.ENSEMBLE['members']}
    for d in dates:
        num = den = 0.0; said = []
        for m in A.ENSEMBLE['members']:
            a = A.BY_ID[m]
            try: dn, _ = a['dir'](X, d, champs[m])
            except Exception: dn = 0
            if dn is None: dn = 0
            if p['w'] == '같은 무게': w = 1.0
            else:
                prev = [t['net'] for t in hist[m] if t['date'] < d][-40:]
                w = max(0.0, float(np.mean(prev))) if len(prev) >= 5 else 0.0
            if w <= 0: continue
            num += w * dn; den += w
            if dn: said.append(f"{a['name']} {'상승' if dn > 0 else '하락'}")
        if den <= 0: continue
        v = num / den
        dn = 1 if v >= p['th'] else -1 if v <= -p['th'] else 0
        if not dn: continue
        pl = A.veh_plan(X, d, dn, p['veh'], p['t_in'], A.T_OUT, sl_und=p['sl'], note=f"합의 {v:+.2f} — " + ', '.join(said))
        out += run_plans(X, d, [pl])
    return out


def trend_pick_trades(X, p, ctr, dates):
    """큰 흐름 따라 에이전트 고르기(2026-12-10 사용자 요청): 매달 첫 거래일에 큰 흐름(전 거래일 상태)별로, 그 전 p['W'] 거래일 가운데 같은 흐름이던 날의
    '그날 수익'(같은 날 여러 건이면 평균) 평균이 0 보다 큰 에이전트를 8일 이상인 것만 위에서 p['K']개 고른다. 그 달에는 그날 흐름에 맞게 고른 에이전트의 거래를
    그대로 따르고, 같은 거래(종목·들어가는 시각·방향)가 겹치면 한 번만 적는다. 고를 때는 그달 첫날 전의 거래만 본다(미래 값 없음)."""
    mem = [m for m in A.TREND_PICK['members'] if m in ctr]
    adr, byday = {}, {}
    for m in mem:
        dd = {}
        for t in ctr[m]: dd.setdefault(t['date'], []).append(t['net']); byday.setdefault((m, t['date']), []).append(t)
        adr[m] = {d: float(np.mean(v)) for d, v in dd.items()}
    st = {d: X.trend_prev(d, p['sig']) for d in dates}
    out, picks, cur = [], {}, None
    for i, d in enumerate(dates):
        if d[:7] != cur:
            cur = d[:7]; hist = set(dates[max(0, i - p['W']):i]); picks = {}
            for r in (1, -1):
                sc = []
                for m in mem:
                    xs = [x for dd, x in adr[m].items() if dd in hist and st.get(dd) == r]
                    if len(xs) >= 8 and np.mean(xs) > 0: sc.append((-float(np.mean(xs)), m))
                picks[r] = [m for _, m in sorted(sc)[:p['K']]]
        r = st.get(d, 0)
        if not r: continue
        seen = set()
        for m in picks.get(r, []):
            for t in sorted(byday.get((m, d), []), key=lambda t: t['t_in']):
                k = (t['inst'], t['t_in'], t['side'])
                if k in seen: continue
                seen.add(k); tt = dict(t)
                tt['note'] = f"{A.BY_ID[m]['name']} ← {'상승' if r > 0 else '하락'} 흐름에서 고름" + (f" · {t['note']}" if t.get('note') else '')
                out.append(tt)
    return sorted(out, key=lambda t: (t['date'], t['t_in']))


def timing(X, champs, dates, cuts):
    """시각별 지도: (들어가는 시각 × 나오는 시각)마다 KODEX 200(하락 쪽은 인버스)으로 같은 방향을 거래했을 때의 성적. 비용 포함"""
    TI = [90000, 91000, 93000, 100000, 110000, 130000, 140000]; TO = [93000, 100000, 110000, 130000, 143000, 151500]
    out = []
    srcs = [('always', '아무것도 안 봄(매일 매수)', lambda d: 1)] + [(a['id'], f"{a['board']} · {a['name']}", (lambda a_: lambda d: (a_['dir'](X, d, champs[a_['id']])[0] or 0))(a)) for a in A.AGENTS if a.get('dir')]
    known = {a['id']: a['known'](champs[a['id']]) for a in A.AGENTS if a.get('known')}       # 방향이 장중에 정해지는 에이전트: 그 시각 뒤에 들어가는 칸만 계산한다(그 전 칸은 미래 값을 보는 셈)
    for sid, nm, f in srcs:
        dirs = {}
        for d in dates:
            try: dirs[d] = f(d)
            except Exception: dirs[d] = 0
        cut = cuts.get(sid) or (dates[int(len(dates) * GATE['select_frac'])] if dates else '9999')
        rows = []
        for ti in TI:
            if ti < known.get(sid, 0): continue
            for to in TO:
                if to <= ti: continue
                tr = []
                for d, dn in dirs.items():
                    if dn: tr += run_plans(X, d, [A.veh_plan(X, d, dn, 'etf', ti, to)])
                if len(tr) < 5: continue
                s1, s2 = split(tr, cut); a1, a2 = stats(s1), stats(s2)
                rows.append(dict(t_in=hm(ti), t_out=hm(to), n=len(tr), hit=stats(tr)['hit'], mean=stats(tr)['mean'], sel_n=a1.get('n', 0), sel_mean=a1.get('mean'), test_n=a2.get('n', 0), test_mean=a2.get('mean'), test_hit=a2.get('hit')))
        if rows: out.append(dict(id=sid, name=nm, rows=rows))
    return out


def tod(X, dates):
    """하루 중 고가·저가가 나온 시각 분포와 시가 대비 평균 흐름(KODEX 200) — 무엇도 보지 않은 바탕 값"""
    bins = [90000, 93000, 100000, 103000, 110000, 113000, 120000, 123000, 130000, 133000, 140000, 143000, 150000]
    hi = np.zeros(len(bins)); lo = np.zeros(len(bins)); n = 0; path = {b: [] for b in bins[1:] + [151500]}
    for d in dates:
        k = X.day('K200', d)
        if k is None or len(k.t) < 300: continue
        n += 1; th = k.t[int(k.h.argmax())]; tl = k.t[int(k.l.argmin())]
        hi[max(0, np.searchsorted(bins, th, 'right') - 1)] += 1; lo[max(0, np.searchsorted(bins, tl, 'right') - 1)] += 1
        for b in path:
            v = k.at(b)
            if v: path[b].append((v / k.o[0] - 1) * 100)
    if not n: return None
    return dict(n=n, bins=[hm(b) for b in bins], hi=[r2(100 * v / n) for v in hi], lo=[r2(100 * v / n) for v in lo],
                path=[dict(t=hm(b), mean=r3(np.mean(v)), up=r2(100 * np.mean(np.array(v) > 0))) for b, v in path.items() if v])


def diag(X, a, p, dates):
    """방향 진단: 그 방향이 ① 전날 종가→오늘 종가 ② 전날 종가→시가(갭) ③ 시가→15:15 로 각각 얼마나 맞았나(비용 없음)"""
    cc = gp = oc = n = 0
    for d in dates:
        try: dn = a['dir'](X, d, p)[0]
        except Exception: dn = 0
        k = X.day('K200', d)
        if not dn or k is None: continue
        c = k.at(151600) or k.c[-1]; n += 1
        cc += (c / k.pc - 1) * dn > 0; gp += (k.o[0] / k.pc - 1) * dn > 0; oc += (c / k.o[0] - 1) * dn > 0
    return dict(n=n, cc=r2(100 * cc / n), gap=r2(100 * gp / n), oc=r2(100 * oc / n)) if n else None


def next_trading_day(d):
    hol = set((jload(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), {}) or {}).get('holidays', []))
    x = date.fromisoformat(d) + timedelta(days=1)
    while x.weekday() >= 5 or x.isoformat() in hol: x += timedelta(days=1)
    return x.isoformat()


def take_snapshot(X, nd, now):
    """다음 거래일(nd)에 쓸 값 찍어 두기 — 통합 명단 안정 관찰 상위 10종목, AI 경고판 종합 단계. nd 08:00 전에만 찍는다(늦으면 그날은 쉼)."""
    if now.strftime('%Y-%m-%d %H:%M') >= nd + ' 08:00': return False
    s = {'made': now.strftime('%Y-%m-%d %H:%M')}
    st = jload(os.path.join(ROOT, 'docs', 'stocks', 'stocks.json'), []) or []
    top = sorted([x for x in st if isinstance(x, dict) and x.get('st_rank')], key=lambda x: x['st_rank'])[:10]
    s['stocks'] = [dict(code=x['code'], name=x.get('name'), rank=x['st_rank'], market=x.get('market')) for x in top]
    ai = jload(os.path.join(ROOT, 'ai_board', 'status.json'), {}) or {}
    s['ai_stage'] = (ai.get('composite') or {}).get('stage'); s['ai_built'] = ai.get('built_at')
    # R-42(2026-12-15): 테마별 시가총액 순서(상위 4, 표시 종목 제외) — 테마 대장주를 지난 날 다시 고를 때 '그 뒤 구성표'를 쓰지 않게 찍어 둔다
    tst = X.tmap.get('stocks', {}) or {}
    s['tlead'] = {th['id']: sorted([c for c in th.get('codes', []) if c in tst and not (len(tst[c]) > 4 and tst[c][4])], key=lambda c: (tst[c][3] or 0, c), reverse=True)[:4]
                  for th in X.tmap.get('themes', []) if th.get('id')}
    s['tlead_asof'] = X.tmap.get('asof')
    X.snap[nd] = s
    for k in sorted(X.snap)[:-120]: X.snap.pop(k)
    jsave(os.path.join(ST, 'snap.json'), X.snap); return True


def read_live(path=None):
    path = path or LIVE
    if not os.path.exists(path): return []
    rows = list(csv.DictReader(open(path, encoding='utf-8')))
    for r in rows:
        for k in ('gross', 'cost', 'net', 'px_in', 'px_out'): r[k] = float(r[k])
        for k in ('t_in', 't_out', 'side', 'dir'): r[k] = int(float(r[k]))
    return rows


def write_live(rows, path=None, cols=None):
    path = path or LIVE; cols = cols or LIVE_COLS
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for r in sorted(rows, key=lambda r: (r['date'], r['agent'], int(r['t_in']), r['inst'])): w.writerow({k: r.get(k, '') for k in cols})


def load_registry(champs_state, now):
    """등록일 장부: {에이전트: {'reg': 등록일, 'by': {날짜: [꼴 지문…]}}}. 처음 만들 때는 그때까지 있던 에이전트(champions.json)와 그 꼴을 설치일 2026-12-05 로 적는다.
    그 뒤에 처음 나타난 에이전트·꼴은 그 계산을 한 날짜로 적는다 → 실전 확인은 그 다음 거래일부터 센다."""
    reg = jload(os.path.join(ST, 'registry.json'), None); today = now.strftime('%Y-%m-%d'); first = reg is None
    reg = reg or {}
    hk = lambda p: hashlib.sha1(A.pkey(p).encode()).hexdigest()[:10]
    look = {}
    for a in A.AGENTS + [A.ENSEMBLE, A.TREND_PICK]:
        aid = a['id']; r = reg.get(aid)
        if r is None: r = reg[aid] = dict(reg='2026-12-05' if (first and aid in champs_state) else today, by={})
        seen = {h: dt for dt, hs in r['by'].items() for h in hs}; new = []
        for p in A.variants(a) + [champs_state.get(aid, {}).get('params') or a['default']]:
            h = hk(p)
            if h not in seen: seen[h] = r['reg'] if not r['by'] else today; new.append(h)
        for h in new: r['by'].setdefault(seen[h], []).append(h)
        look[aid] = seen
    return reg, look, hk


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--bars', required=True); ap.add_argument('--pdata', default=None); ap.add_argument('--flow', default=None); ap.add_argument('--theme', default=None)
    ap.add_argument('--deriv', default=None, help='deriv-research 가지의 deriv/data(옵션 계열 만기일을 읽는 데 씀)')
    ap.add_argument('--out', default=os.path.join(ROOT, 'docs', 'paper', 'data')); ap.add_argument('--dry', action='store_true', help='상태·기록을 저장하지 않음(시험용)')
    ap.add_argument('--only', default='', help='쉼표로 에이전트 id(시험용)')
    ap.add_argument('--lead', default=None, help='lead-data 가지의 bars(태양·그림자 500종목 1분 묶음 — 비우면 _lead/bars 가 있을 때 그것)'); a_ = ap.parse_args()
    t0 = time.time(); now = kst_now()
    X = Data(a_.bars, a_.pdata, a_.flow, a_.theme, a_.deriv, a_.lead); dates = X.dates; last = dates[-1]
    print('태양·그림자 묶음', len(X.lead_days), '일' + (f" ({X.lead_days[0]} ~ {X.lead_days[-1]})" if X.lead_days else ' — 없음(그 값을 쓰는 에이전트는 쉼)'), flush=True)
    print('분봉', dates[0], '~', last, len(dates), '일', flush=True)
    champs_state = jload(os.path.join(ST, 'champions.json'), {}) or {}
    champs = {a['id']: dict((champs_state.get(a['id']) or {}).get('params') or a['default']) for a in A.AGENTS + [A.ENSEMBLE, A.TREND_PICK]}
    prior = {k: dict(v) for k, v in champs.items()}                      # 이 실행이 보기 전의 설정 — 실전 기록은 이것으로만 적는다
    reg, reg_look, hk = load_registry(champs_state, now)                 # 등록일 장부(에이전트·꼴이 계산에 처음 나타난 날)
    _ntd = {}
    def frm_date(regdate):                                               # 등록 다음 거래일(실전 시작일보다 앞이면 실전 시작일)
        if regdate not in _ntd: _ntd[regdate] = max(RULES['start_live'], next_trading_day(regdate))
        return _ntd[regdate]
    frm_agent = {aid: frm_date(r['reg']) for aid, r in reg.items()}
    agents_out, ctr, cuts, promos, tried = [], {}, {}, [], 0
    todo = [a for a in A.AGENTS if not a_.only or a['id'] in a_.only.split(',')]
    for a in todo + ([] if a_.only else [A.ENSEMBLE, A.TREND_PICK]):
        aid = a['id']
        if aid == 'ensemble': tr_fn = lambda p: ensemble_trades(X, p, prior, ctr, dates)
        elif aid == 'trend_pick': tr_fn = lambda p: trend_pick_trades(X, p, ctr, dates)      # 다른 에이전트의 '지금 설정' 거래를 다 계산한 뒤에 돈다
        else: tr_fn = (lambda a__: lambda p: trades_of(X, a__, p, dates))(a)
        info, ctr_a, new_p, cut = evolve(X, aid, A.variants(a), tr_fn, champs[aid], dates, frm_of=(lambda aid_: lambda p: frm_date(reg_look[aid_].get(hk(p), now.strftime('%Y-%m-%d'))))(aid))
        ctr[aid] = ctr_a; cuts[aid] = cut; tried += info['n_var']
        if new_p is not None and not a.get('base'):
            promos.append(dict(at=now.strftime('%Y-%m-%d %H:%M'), agent=aid, name=f"{a['board']} · {a['name']}", before=ptext(champs[aid]), after=ptext(new_p),
                               test=info['chal']['test'], p=info['chal']['p'], old_test=info['champ']['test']))
            champs[aid] = dict(new_p)
        info.update(id=aid, board=a['board'], name=a['name'], time=a['time'], desc=a['desc'], base=bool(a.get('base')), forward=bool(a.get('forward')), stock=bool(a.get('stock')),
                    group='opt' if a.get('opt') else 'main', reg=reg[aid]['reg'], live_from=frm_agent[aid])
        if a.get('base'): info['grade'] = '견줄 대상'
        if a.get('dir') and not (a.get('known') and aid != 'money'): info['diag'] = diag(X, a, prior[aid], dates)      # 장중에 방향이 정해지는 새 에이전트는 '시가→15:15' 진단이 미래 값을 보는 셈이라 뺀다
        agents_out.append(info)
        print(f"{aid:11s} 꼴 {info['n_var']:4d} · 날 {info['days']:3d} · 지금 설정 {info['champ']['all'].get('n', 0):3d}건 평균 {info['champ']['all'].get('mean')} · 등급 {info['grade']}"
              + (f" · 도전자 {'통과' if info['chal']['passed'] else '탈락'}" if info.get('chal') else '') + f" · {time.time() - t0:.0f}초", flush=True)

    agents_out.sort(key=lambda x: (0 if x['id'] == 'ensemble' else 2 if x['base'] else 1))      # 통합 → 대시보드별 → 견줄 대상(파이썬 정렬은 같은 값끼리 순서를 지킨다)
    # 실전 기록(잠금 규칙의 start_live 부터) — 이 실행이 보기 전의 설정(prior)으로 낸 거래만, 한 번 적은 줄은 다시 계산하지 않는다
    sha_p = os.path.join(ST, 'ledger.sha'); sha_po = os.path.join(ST, 'ledger_opt.sha')
    sha_of = lambda f=LIVE: hashlib.sha256(open(f, 'rb').read()).hexdigest() if os.path.exists(f) else ''
    def sha_read(f):
        try: return open(f).read().strip()
        except Exception: return None
    sha_prev, sha_prev_o = sha_read(sha_p), sha_read(sha_po)
    ledger_ok = (sha_prev is None or sha_prev == sha_of()) and (sha_prev_o is None or sha_prev_o == sha_of(LIVE_OPT))      # 앞 실행 뒤로 누가 장부를 고쳤으면 False — 카카오톡으로 알린다
    is_opt = lambda aid: bool(A.BY_ID.get(aid, {}).get('opt'))
    live = read_live(); live_o = read_live(LIVE_OPT); added = added_o = 0
    have = {(r['date'], r['agent'], r['inst'], int(r['t_in'])) for r in live + live_o}
    # R-42(2026-12-15): 종목을 고르는 에이전트가 지난 날을 다시 계산하며 다른 종목을 고르면(구성표·시가총액 순서가 그 뒤 바뀜) 같은 결정의 줄이 두 번 생긴다
    #   → 늦은 줄은 ① 같은 날·같은 에이전트·같은 근거(note) 줄이 이미 있거나 ② 그날 줄이 이미 N 개면 더하지 않는다. 자료가 늦게 들어온 진짜 늦은 줄(야간선물·옵션)은 그대로.
    have_note = {(r['date'], r['agent'], r.get('note')) for r in live + live_o}
    n_day = {}
    for r in live + live_o: n_day[(r['date'], r['agent'])] = n_day.get((r['date'], r['agent']), 0) + 1
    skip_late = []
    for aid, tr in ctr.items():
        if A.BY_ID.get(aid, {}).get('base') and aid == 'base_rand': continue
        frm = frm_agent.get(aid, RULES['start_live'])                     # 실전 기록은 그 에이전트가 등록된 다음 거래일부터만(지난 날을 본 뒤 만든 에이전트의 지난 거래는 실전이 아니다)
        for t in tr:
            if t['date'] < frm or (t['date'], aid, t['inst'], t['t_in']) in have: continue
            if t['date'] < last and A.BY_ID.get(aid, {}).get('stock'):
                nmax = (prior.get(aid) or {}).get('N')
                if (t['date'], aid, t.get('note')) in have_note or (nmax and n_day.get((t['date'], aid), 0) >= nmax):
                    skip_late.append(f"{t['date']} {aid} {t['name']}"); continue
            row = dict(t, agent=aid, late=int(t['date'] < last), params=A.pkey(prior[aid]), made=now.strftime('%Y-%m-%d %H:%M'), synth=int(t['synth']))
            if is_opt(aid): live_o.append(row); added_o += 1
            else: live.append(row); added += 1
    if skip_late: print(f"늦은 줄 건너뜀(같은 결정이 이미 장부에 있음 — R-42) {len(skip_late)}건: " + ' · '.join(skip_late[:10]), flush=True)
    live_by = {}
    for r in live + live_o: live_by.setdefault(r['agent'], []).append(r)

    # 웹판 자료
    for info in agents_out:
        tr = ctr[info['id']]; by = {}
        for t in tr: by[t['date']] = by.get(t['date'], 0) + t['net']
        cum = 0; eq = []
        for d in sorted(by): cum += by[d]; eq.append([d, r2(cum)])
        info['eq'] = eq; info['live'] = stats(live_by.get(info['id'], []))
        info['recent'] = [dict(date=t['date'], name=t['name'], side='매수' if t['side'] > 0 else '매도', t_in=hm(t['t_in']), px_in=t['px_in'], t_out=hm(t['t_out']), px_out=t['px_out'],
                               why={'time': '시간', 'stop': '손절', 'target': '목표가', 'close': '마감'}[t['why']], net=t['net'], cost=t['cost'], note=t['note'], synth=t['synth']) for t in tr[-8:]][::-1]
        info['by_dir'] = {k: stats([t for t in tr if t['dir'] == v]) for k, v in (('up', 1), ('dn', -1))}
        info['synth_share'] = r2(100 * np.mean([t['synth'] for t in tr])) if tr else None
        if info.get('stock') and not info.get('base'):
            try: info['vs_k200'] = vs_k200(X, tr, cuts.get(info['id']), live_by.get(info['id'], []))      # R-37 표시만
            except Exception as e: print(f"KODEX 200 대비 초과(R-37) 계산 건너뜀 {info['id']}: {e}", flush=True)
    qv, qm = bh_q([(x['id'], x['champ'].get('p')) for x in agents_out if not x['base'] and (x['champ']['test'] or {}).get('n')])
    for info in agents_out: info['champ']['q'] = qv.get(info['id'])
    fb = []
    for info in agents_out:
        if info['base'] or info['id'] in ('ensemble', 'trend_pick', 'fo_stk') or info['board'] in ('옵션', '값 흐름', '패턴 탐색'): continue      # 옵션·값 흐름·패턴 탐색(S-1226P)은 돌려보낼 대시보드가 없다 · fo_stk(R-34)는 판이 아니라 고른 종목의 문제
        ts = info['champ']['test']; al = info['champ']['all']
        if info['grade'] == '미달' and (al.get('n') or 0) >= GATE['feedback_min_trades']:
            dg = info.get('diag') or {}
            why = ('방향 자체가 장중(시가→15:15)에 맞지 않음' if dg and (dg.get('oc') or 0) < 50 else '방향은 절반 넘게 맞지만 비용을 넘지 못함' if dg
                   else '비용을 빼기 전에도 손실 — 신호가 난 뒤 값이 반대로 감' if (al.get('gross') or 0) <= 0 else '비용 전에는 이익이지만 비용을 넘지 못함')
            fb.append(dict(board=info['board'], agent=info['id'], name=info['name'], n=al['n'], hit=al.get('hit'), mean=al.get('mean'), test_n=ts.get('n', 0), test_mean=ts.get('mean'), diag=dg, why=why,
                           ask='이 판의 값이 장중 방향(시가→15:15)을 가리키도록 따로 채점·보정하거나, 갭에 이미 반영되는 몫을 뺀 값을 내도록 도전자 시험' if dg and (dg.get('gap') or 0) > (dg.get('oc') or 0) + 5
                           else '신호가 난 뒤의 값(30분·1시간·마감)이 어떻게 됐는지 따로 채점하고, 신호 시점을 앞당기거나 식는 신호를 가려낼 수 있는지 시험' if not dg and (al.get('gross') or 0) <= 0
                           else '이 판의 확률이 높은 날만 골라도 장중 수익이 나는지(확률 구간별 성적) 시험'))
    cov = dict(bars=dict(first=dates[0], last=last, days=len(dates)),
               etfx_days=len(X.B.get('etfx', {})), stk_days=len(X.B.get('stk', {})), hits_days=len(X.hits), verdict_days=len(X.verdict),
               verdict_live=sum(1 for v in X.verdict.values() if v.get('src') == '기록'), hits_live=sum(1 for v in X.hits.values() if any((b or {}).get('src') == '기록' for b in v.values())),
               stkn_days=len(X.B.get('stkn', {})), snap_hist=sum(1 for v in X.snap.values() if v.get('src') == '저장소 이력'), flow_days=sum(1 for d in dates if X.flow(d) is not None), theme_days=sum(1 for d in dates if X.theme(d) is not None), snap_days=len(X.snap),
               opt_days=sum(1 for d in dates if X.O.day(d)), opt_liquid_days=sum(1 for t in ctr.get('opt_long', [])), mid_days=len(X.mid),
               prog_days=sum(1 for d in dates if X.flowx(d, '_prog', 'whol_smtn_ntby_tr_pbmn') is not None))
    notes = ['저녁 구간(15:30~20:00)은 야간선물(18:00~)과 저녁 테마 종목(KRX+NXT 통합 시세)만 거래한다. ETF 는 저녁에 이어지는 거래가 없어 거래하지 않는다.',
             'KODEX 레버리지·인버스·인버스2X 는 실제 1분봉이 있는 날은 그 값으로, 없는 날은 KODEX 200 분봉으로 만든 합성 값(슬리피지 0.02% 가정)으로 계산한다. 에이전트 표의 "합성" 칸이 그 비율이다.',
             '장중 도달 확률의 지난 값은 실제로 낸 기록이 있으면 그 값, 없으면 그날 전까지 자료로만 다시 학습해 낸 값(재계산)이다. 09:10판 재계산은 시가까지만 반영한다.',
             '통합 결론의 지난 값은 지금의 판 구성·무게를 지난 날에 적용한 재현값이다(판별 확률은 그날까지 끝난 사례만). 어떤 판을 쓸지 고르는 데 뒤 기간이 섞여 있어, 재현 기간의 성적은 실제보다 좋게 보일 수 있다 — 실제 기록은 2026-12-02 부터다.',
             '통합 명단·AI 경고판 에이전트는 전날 저녁 값만 쓴다. 지난 날은 저장소 이력에 남은 그날 아침 8시 전 파일로 되살렸다(지금 값으로 대신하지 않는다).',
             '저녁 테마 에이전트는 저녁 테마 기록이 있는 날(실시간 수집을 시작한 2026-12-03 부터)만 계산한다. 종목 값은 KRX+NXT 통합 1분봉이다.',
             '테마 강세 에이전트의 테마 구성·시가총액은 지금 지도(theme/data/themes.json)를 지난 날에도 그대로 쓴다.',
             '2026-12-07 에 등록한 에이전트(값 흐름·외국인 투매·재진입·애프터마켓·연구소 다른 조합·프로그램·주식선물 투자자·선물 개인·장중 판·옵션)는 지난 날을 본 뒤 만든 것이다. 지난 성적은 참고 값이고, 통과에는 등록 다음 거래일부터의 실전 확인(10거래일 이상 · 5건 이상 · 합계 0 초과)이 더 필요하다.',
             '2026-12-10 에 등록한 큰 흐름 따라 거래·큰 흐름 따라 에이전트 고르기도 지난 1년·12년 자료를 본 뒤 만든 것이다(사용자 요청 분석). 큰 흐름 상태는 전 거래일 종가까지의 값(docs/data/combo.csv)만 쓰고, 에이전트 고르기는 그달 첫날 전의 성적만 본다. 실전 확인은 2026-12-11 부터다.',
             '2026-12-11 에 등록한 야간선물 매수 날 3종목(R-34)은 지난 1년 분봉을 본 뒤 고른 종목이다(사용자 요청 분석). 지난 날 성적은 고른 기간이라 좋게 나오게 되어 있어 참고 값이고, 판정은 등록 다음 거래일부터의 실전으로만 한다. 큰 흐름 따라 에이전트 고르기의 후보에서도 뺀다.',
             '2026-12-26 에 등록한 패턴 탐색 10개(S-1226P, 사용자 요청 "매수·매도 조건 패턴 10가지")는 지난 1년 분봉으로 가설 31개(꼴 514가지)를 시험한 뒤 고른 것이다. 지난 성적은 고른 기간이 섞여 있어 참고 값이고(31개를 함께 시험한 보정 값 q 는 가장 좋은 것도 0.39), 판정은 등록 다음 거래일(2026-12-28)부터의 실전으로만 한다. 큰 흐름 따라 에이전트 고르기의 후보에서도 뺀다.',
             '옵션은 체결이 있던 분의 1분봉만 있다. 직전 5분 안에 콜·풋이 모두 체결된 행사가만 등가격 후보로 보고, 들어갈 때 3분 안에 체결이 없으면 그 거래는 하지 않는다. 만기일(월·목) 당일 계열은 따로 받기 시작한 날부터만 있다 — 그 전 만기일은 다음 계열(거래가 적음)만 있어 대부분 쉰다.',
             '옵션의 순수익률은 기초자산 기준 %(프리미엄 손익 ÷ 등가격 행사가 + 콜 − 풋)라서 선물 거래와 같은 눈금이다. 매도 구조는 손실이 한없이 커질 수 있고 증거금은 셈하지 않았다.',
             '보정 p 는 여러 에이전트를 함께 시험한 횟수를 반영한 값(벤저미니–호흐버그)이다. 표시만 하고 등급 기준에는 쓰지 않는다.'] + X.notes[:20]
    hist = (jload(os.path.join(ST, 'promotions.json'), []) or []) + promos
    rounds = (jload(os.path.join(ST, 'rounds.json'), {}) or {}); rounds = dict(n=int(rounds.get('n', 0)) + (0 if a_.dry else 1), tried=int(rounds.get('tried', 0)) + (0 if a_.dry else tried), first=rounds.get('first') or now.strftime('%Y-%m-%d'))
    today_tr = [dict(agent=aid, date=t['date'], name=t['name'], side='매수' if t['side'] > 0 else '매도', t_in=hm(t['t_in']), t_out=hm(t['t_out']), px_in=t['px_in'], px_out=t['px_out'], net=t['net'], note=t['note'])
                for aid, tr in ctr.items() for t in tr if t['date'] == last and not A.BY_ID.get(aid, {}).get('base')]
    nd = next_trading_day(last)
    out = dict(built=now.strftime('%Y-%m-%d %H:%M KST'), last_date=last, next_date=nd, start_live=RULES['start_live'], rules=dict(cost=RULES['cost'], gate=GATE, session=RULES['session'], returns=RULES['returns'], capital=RULES['capital_krw']),
               cov=cov, rounds=rounds, tried_now=tried, agents=agents_out, promotions=hist[-60:][::-1], feedback=fb, today=today_tr,
               live=dict(n=len(live), added=added, ledger_ok=bool(ledger_ok), **live_tot(live), by_date=sorted({r['date'] for r in live}), rows=[{k: r.get(k) for k in ('date', 'agent', 'name', 'side', 't_in', 't_out', 'px_in', 'px_out', 'why', 'net', 'late')} for r in sorted(live, key=lambda r: (r['date'], r['agent']))[-200:]][::-1]),
               live_opt=dict(n=len(live_o), added=added_o, **live_tot(live_o), by_date=sorted({r['date'] for r in live_o}), rows=[{k: r.get(k) for k in ('date', 'agent', 'name', 'side', 't_in', 't_out', 'px_in', 'px_out', 'why', 'net', 'late', 'prem', 'dte')} for r in sorted(live_o, key=lambda r: (r['date'], r['agent']))[-200:]][::-1]),
               family=dict(m=qm, method='벤저미니–호흐버그 보정 p — 뒤 구간 거래가 있는 에이전트(견줄 대상 제외)를 함께 시험한 횟수를 반영. 표시만 함'),
               live_confirm=LC,
               tod=tod(X, dates), timing=timing(X, prior, dates, cuts) if not a_.only else [], notes=notes,
               versions=f"numpy {np.__version__}", took=round(time.time() - t0))
    ok_ = LIVE_KEYS + ('prem', 'dte')
    live_doc = dict(built=out['built'], start_live=RULES['start_live'], cols=list(LIVE_KEYS), rows=live_pack(live, LIVE_KEYS), opt_cols=list(ok_), opt_rows=live_pack(live_o, ok_))
    print(f"실전 기록 전체 파일: 본 장부 {len(live_doc['rows'])}줄 · 옵션 장부 {len(live_doc['opt_rows'])}줄 · 날짜 {len({r[0] for r in live_doc['rows'] + live_doc['opt_rows']})}일", flush=True)
    try:                                                     # '10시 이후 선물' 창 자료(2026-12-26 사용자 요청) — 여기서 틀려도 본 계산·장부 저장은 그대로 간다
        from paper import after10
        a10_doc, a10_days = after10.build(X, dates, now, reg, frm_agent, agents_out, live)
        print(f"10시 이후 선물 창 자료: " + ' · '.join(f"{t['name']} {len(t['days'])}일" for t in a10_doc['targets']) + f" · 실전 시작 {a10_doc['live_from']} · 그래프 {len(a10_days['days'])}일", flush=True)
    except Exception as e:
        a10_doc = a10_days = None; print('10시 이후 선물 창 자료 건너뜀:', repr(e)[:300], flush=True)
    try:                                                     # 선물 10:00 '도움 신호 후보' 기록·채점(연구 S-1226H, 2026-12-26 사용자 요청) — 여기서 틀려도 본 계산·장부 저장은 그대로 간다
        from paper import a10x
        a10x_doc, a10x_state = a10x.build(X, dates, now, jload(os.path.join(ST, 'a10x.json'), {}))
        print(f"10시 도움 신호 후보: {len(a10x_doc['cands'])}개 · 날 수 {a10x_doc['n']} · 앞으로 쌓이는 날 통과 {a10x_doc['ebh']['passed']} · 다시 계산하면 달라지는 날 {a10x_doc['redo']}", flush=True)
        for ln_ in a10x.summary(a10x_doc): print(ln_, flush=True)
    except Exception as e:
        a10x_doc = a10x_state = None; print('10시 도움 신호 후보 건너뜀:', repr(e)[:300], flush=True)
    try:                                                     # 선물 10:00 매매의 '손실 줄이기 후보' 기록(연구 S-1227L, 2026-12-27 사용자 요청) — 여기서 틀려도 본 계산·장부 저장은 그대로 간다
        from paper import a10r
        a10r_doc, a10r_state = a10r.build(X, dates, now, jload(os.path.join(ST, 'a10r.json'), {}))
        print(f"10시 손실 줄이기 후보: {len(a10r_doc['cands'])}개 · 날 수 {a10r_doc['n']} · 다시 계산하면 달라지는 날 {a10r_doc['redo']}", flush=True)
        for ln_ in a10r.summary(a10r_doc): print(ln_, flush=True)
    except Exception as e:
        a10r_doc = a10r_state = None; print('10시 손실 줄이기 후보 건너뜀:', repr(e)[:300], flush=True)
    try:                                                     # 손실 회피법 조합 10위까지 · 손실 중 반대 계약 손절 기록(연구 S-1227M, 2026-12-27 사용자 요청) — 창 자료는 a10r.json 의 combo 에 함께 담는다. 여기서 틀려도 위 후보 기록과 본 계산은 그대로 간다
        from paper import a10c
        a10c_doc, a10c_state = a10c.build(X, dates, now, jload(os.path.join(ST, 'a10c.json'), {}))
        print(f"10시 손실 회피법 조합: 날 수 {a10c_doc['n']} · 다시 계산하면 달라지는 날 {a10c_doc['redo']}", flush=True)
        for ln_ in a10c.summary(a10c_doc): print(ln_, flush=True)
    except Exception as e:
        a10c_doc = (jload(os.path.join(a_.out, 'a10r.json'), {}) or {}).get('combo'); a10c_state = None; print('10시 손실 회피법 조합 건너뜀(화면에는 앞 계산을 그대로 둠):', repr(e)[:300], flush=True)
    if a10r_doc is not None and a10c_doc: a10r_doc['combo'] = a10c_doc
    try:                                                     # 1위 조합에 조건 하나 더하기(연구 S-1229C, 2026-12-29 사용자 요청) — 창 자료는 a10r.json 의 add. 앞 기록도 거기서 이어받는다(따로 상태 파일 없음). 여기서 틀려도 본 계산은 그대로
        from paper import a10y
        prev_ = (jload(os.path.join(a_.out, 'a10r.json'), {}) or {}).get('add'); a10y_doc = a10y.build(X, dates, now, prev_)
        print(f"1위 조합 + 조건: {len(a10y_doc['days'])}일 · 다시 계산하면 달라지는 날 {a10y_doc['redo']}", flush=True)
        for ln_ in a10y.summary(a10y_doc): print(ln_, flush=True)
    except Exception as e:
        a10y_doc = (jload(os.path.join(a_.out, 'a10r.json'), {}) or {}).get('add'); print('1위 조합 + 조건 건너뜀(화면에는 앞 계산을 그대로 둠):', repr(e)[:300], flush=True)
    if a10r_doc is not None and a10y_doc: a10r_doc['add'] = a10y_doc
    try:                                                     # 창의 '거래 조건 조합 고르기' 자료(2026-12-27 사용자 요청 "일별 그래프에 거래 조건별 조합 선택 표시 추가") — 보기 전용(장부·판정과 무관). 여기서 틀리면 앞 자료(a10p.json)가 그대로 남는다
        from paper import a10p
        a10p_doc, a10p_diff = a10p.build(X, dates, now, jload(os.path.join(a_.out, 'a10p.json'), {}), a10c_doc)
        print(f"10시 조합 고르기 자료: {len(a10p_doc['days'])}일 · 기록 모듈과 견준 칸 {a10p_doc['chk']['n']} · 다른 칸 {a10p_doc['chk']['diff']}", flush=True)
        for ln_ in a10p_diff[:5]: print('  다름', ln_, flush=True)
    except Exception as e:
        a10p_doc = None; print('10시 조합 고르기 자료 건너뜀(화면에는 앞 계산을 그대로 둠):', repr(e)[:300], flush=True)
    was_r, was_p = jload(os.path.join(a_.out, 'a10r.json'), {}) or {}, (jload(os.path.join(a_.out, 'a10p.json'), {}) or {}).get('b')
    try:                                                     # 10:09 결정(모든 시각을 9분 뒤로)의 같은 기록 — 조합 18줄 · 1위 조합 + 조건 · 조합 고르기 자료(연구 S-1229D, 2026-12-29 사용자 요청 "10:09 으로도 비교 분석"). 10:00 것을 모두 만든 뒤에 따로 셈하므로 여기서 틀려도 위 것들은 그대로 간다
        from paper import a10c, a10p, a10y
        c9_, y9_ = a10c.build9(X, dates, now, was_r.get('combo9')), a10y.build9(X, dates, now, was_r.get('add9')); p9_, d9_ = a10p.build9(X, dates, was_p, c9_)
        if a10r_doc is not None: a10r_doc.update(combo9=c9_, add9=y9_, cross=a10y.cross())
        if a10p_doc is not None: a10p_doc['b'] = p9_
        print(f"10:09 조합 기록: {len(p9_['days'])}일 · 기록 모듈과 견준 칸 {p9_['chk']['n']} · 다른 칸 {p9_['chk']['diff']} · 다시 계산하면 달라지는 날 {c9_['redo']} / {y9_['redo']}", flush=True)
        for ln_ in a10y.summary(y9_) + ['  다름 ' + q for q in d9_[:5]]: print(ln_, flush=True)
    except Exception as e:
        if a10r_doc is not None: a10r_doc.update({k: was_r[k] for k in ('combo9', 'add9', 'cross') if was_r.get(k)})
        if a10p_doc is not None and was_p: a10p_doc['b'] = was_p
        print('10:09 조합 기록 건너뜀(화면에는 앞 계산을 그대로 둠):', repr(e)[:300], flush=True)
    def a10p_save(folder, tail=''):
        if a10p_doc is not None: json.dump(a10p_doc, open(os.path.join(folder, f'a10p{tail}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    def a10r_save(folder, tail='', st=None):
        if a10r_doc is None: return
        json.dump(a10r_doc, open(os.path.join(folder, f'a10r{tail}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        if st: jsave(os.path.join(st, 'a10r.json'), a10r_state)          # 12-28 부터의 날마다 기록(한 번 적으면 고치지 않음)
    def a10x_save(folder, tail='', st=None):
        if a10x_doc is None: return
        json.dump(a10x_doc, open(os.path.join(folder, f'a10x{tail}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        if st: jsave(os.path.join(st, 'a10x.json'), a10x_state)          # 12-28 부터의 날마다 부름·결과 기록(한 번 적으면 고치지 않음)
    def a10_save(folder, tail=''):
        if a10_doc is None: return
        for nm, o in (('after10', a10_doc), ('after10_days', a10_days)): json.dump(o, open(os.path.join(folder, f'{nm}{tail}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    if a_.dry:
        a10_save('/tmp', '_dry')
        import importlib.util as _iu                       # 연구 R-57(시험 가지에서만)
        _sp = _iu.spec_from_file_location('late57', os.path.join(HERE, 'research', 'lateopen_1231.py')); _m = _iu.module_from_spec(_sp); _sp.loader.exec_module(_m)
        try: _m.run(X, dates, sys.modules[__name__], A, prior, ctr, lambda aid_: (lambda p: frm_date(reg_look[aid_].get(hk(p), now.strftime('%Y-%m-%d')))), {x['id']: x for x in agents_out})
        except Exception:
            import traceback; traceback.print_exc()
        try: a10x_save('/tmp', '_dry')
        except Exception as e: print('10시 도움 신호 후보 시험 저장 실패:', repr(e)[:200], flush=True)
        try: a10r_save('/tmp', '_dry')
        except Exception as e: print('10시 손실 줄이기 후보 시험 저장 실패:', repr(e)[:200], flush=True)
        try: a10p_save('/tmp', '_dry')
        except Exception as e: print('10시 조합 고르기 자료 시험 저장 실패:', repr(e)[:200], flush=True)
        jsave(os.path.join('/tmp', 'paper_dry.json'), out); json.dump(live_doc, open(os.path.join('/tmp', 'paper_live_dry.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); print('시험 실행 — 저장하지 않음(/tmp/paper_dry.json)', flush=True); return 0
    jsave(os.path.join(a_.out, 'paper.json'), out); json.dump(live_doc, open(os.path.join(a_.out, 'live.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))   # 웹판 달력·종류별 성적 표(2026-12-16) — 장부 전체
    try: a10_save(a_.out)                                    # '10시 이후 선물' 창 자료(after10.json · after10_days.json)
    except Exception as e: print('10시 이후 선물 창 자료 저장 실패:', repr(e)[:200], flush=True)
    try: a10x_save(a_.out, st=ST)                           # 선물 10:00 도움 신호 후보(a10x.json) + 기록(paper/state/a10x.json)
    except Exception as e: print('10시 도움 신호 후보 저장 실패:', repr(e)[:200], flush=True)
    try: a10r_save(a_.out, st=ST)                           # 선물 10:00 손실 줄이기 후보(a10r.json) + 기록(paper/state/a10r.json)
    except Exception as e: print('10시 손실 줄이기 후보 저장 실패:', repr(e)[:200], flush=True)
    try:
        if a10c_state is not None: jsave(os.path.join(ST, 'a10c.json'), a10c_state)      # 손실 회피법 조합의 12-28 부터 날마다 기록(한 번 적으면 고치지 않음)
    except Exception as e: print('10시 손실 회피법 조합 기록 저장 실패:', repr(e)[:200], flush=True)
    try: a10p_save(a_.out)                                   # 창의 '거래 조건 조합 고르기' 자료(a10p.json)
    except Exception as e: print('10시 조합 고르기 자료 저장 실패:', repr(e)[:200], flush=True)
    write_live(live); open(sha_p, 'w').write(sha_of() + '\n')
    if live_o or os.path.exists(LIVE_OPT): write_live(live_o, LIVE_OPT, OPT_COLS); open(sha_po, 'w').write(sha_of(LIVE_OPT) + '\n')
    jsave(os.path.join(ST, 'registry.json'), reg); jsave(os.path.join(ST, 'hist_mid.json'), {k: X.mid[k] for k in sorted(X.mid)[-400:]})
    for aid, p in champs.items():
        cs = champs_state.setdefault(aid, {}); cs['params'] = p; cs.setdefault('since', now.strftime('%Y-%m-%d'))
        if any(x['agent'] == aid for x in promos): cs['since'] = now.strftime('%Y-%m-%d')
    jsave(os.path.join(ST, 'champions.json'), champs_state); jsave(os.path.join(ST, 'promotions.json'), hist[-300:]); jsave(os.path.join(ST, 'rounds.json'), rounds)
    jsave(os.path.join(ST, 'feedback.json'), dict(built=out['built'], items=fb))
    jsave(os.path.join(ST, 'hist_hits.json'), {k: X.hits[k] for k in sorted(X.hits)[-400:]}); jsave(os.path.join(ST, 'hist_verdict.json'), {k: X.verdict[k] for k in sorted(X.verdict)[-400:]})
    snap_ok = take_snapshot(X, nd, now)
    if promos or not ledger_ok:
        os.makedirs(os.path.join(ROOT, 'alerts'), exist_ok=True); L = []
        if not ledger_ok: L += [f"[모의투자 연구소] 실전 장부가 앞 계산 뒤에 바뀌어 있습니다 ({now.strftime('%m/%d %H:%M')})", '· paper/ledger/live.csv 를 계산 밖에서 누가 고쳤습니다. 저장소 이력(git log -p)으로 확인이 필요합니다.']
        if promos: L.append(f"[모의투자 연구소] 설정 자동 변경 {len(promos)}건 ({now.strftime('%m/%d %H:%M')})")
        for x in promos[:6]: L += [f"· {x['name']}", f"  전: {x['before']}", f"  후: {x['after']}", f"  시험 구간 {x['test']['n']}건 · 평균 {x['test']['mean']:+.3f}% · 적중 {x['test']['hit']}% · p {x['p']}"]
        L.append('모의 거래 결과이며 투자 권유가 아닙니다.')
        open(os.path.join(ROOT, 'alerts', 'paper.txt'), 'w', encoding='utf-8').write('\n'.join(L) + '\n')
    print(f"끝: 꼴 {tried}개 · 설정 변경 {len(promos)}건 · 실전 기록 +{added}줄(모두 {len(live)}줄) · 옵션 장부 +{added_o}줄(모두 {len(live_o)}줄) · 다음 거래일 {nd} 값 찍기 {'함' if snap_ok else '안 함(늦음)'} · {time.time() - t0:.0f}초", flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())

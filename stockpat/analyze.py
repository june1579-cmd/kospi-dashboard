#!/usr/bin/env python3
"""종목 패턴 — 분석·예측·검증·장부·웹판 자료(2026-12-09). 저장소 파일과 자료 가지만 읽는다(한국투자·KRX·카카오 호출 없음).

  evening : 종목마다 1년 흐름·수급 주체·패턴 → 걷기 전진 방향 확률(1·5·20·60거래일)·채점·등급 → 오늘 예측을 장부에 얼림 → 웹판 자료
  morning : 저녁에 남긴 모형 상태로 통합 결론 아침 값만 넣어 '시장 보정' 1거래일 확률을 다시 내고 장부에 얼림(종목 자료는 그대로)
  analyze : evening 과 같되 장부에 쓰지 않음(시험)
  python stockpat/analyze.py --sd _sd --mode evening --out docs/stockpat/data [--web _sw]
결과: --out/stockpat.json(요약 — 모든 판이 읽는 것) · --out/signals.json(모의투자로 넘기는 종목 신호) · --web/s/코드.json.gz(종목 상세 — stockpat-web 가지로 올림)
"""
import argparse, csv, glob, gzip, hashlib, json, math, os, sys, time
from datetime import datetime, timedelta, timezone
import numpy as np
np.seterr(all='ignore')
import warnings; warnings.filterwarnings('ignore')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'stockpat'))
import core as C
from store import Store
import model as M

KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
T0 = time.time()
def log(*a): print(f'[{time.time() - T0:6.1f}s]', *a, flush=True)
def jl(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d
def r_(x, k=3):
    try:
        if x is None or not np.isfinite(x): return None
        return round(float(x), k)
    except Exception: return None
def d8(s): return s.replace('-', '')
VER = 'sp-2026-12-09a'


# ─────────────────────────────── 시장 자료(코스피·코스닥 지수, 시장 투자자별)
def load_market():
    idx = {'kospi': {}, 'kosdaq': {}}
    with open(os.path.join(ROOT, 'data', 'idx_ohlc.csv'), encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if r['idx'] in idx:
                try: idx[r['idx']][d8(r['date'])] = float(r['close'])
                except Exception: pass
    ret = {}
    for m, cl in idx.items():
        ds = sorted(cl); ret[m] = {}
        for a, b in zip(ds[:-1], ds[1:]): ret[m][b] = cl[b] / cl[a] - 1
    flows = {}
    mc = {}
    try:
        with open(os.path.join(ROOT, 'money', 'data', 'mcap.csv'), encoding='utf-8') as f:
            for r in csv.DictReader(f): mc[d8(r['date'])] = {'kospi': float(r['kospi_val_jo'] or 'nan') * 1e4, 'kosdaq': float(r['kosdaq_val_jo'] or 'nan') * 1e4}
    except Exception: pass
    MAP = {'frgn': ['외국인', '기타외국인'], 'orgn': ['금융투자', '보험', '투신', '사모', '은행', '기타금융', '연기금'], 'prsn': ['개인']}
    for m in ('kospi', 'kosdaq'):
        rows = []
        try:
            with open(os.path.join(ROOT, 'money', 'data', f'inv_{m}.csv'), encoding='utf-8') as f: rows = list(csv.DictReader(f))
        except Exception: pass
        ds = [d8(r['date']) for r in rows]; flows[m] = {'dates': ds, 'raw': rows}
        for k, cols in MAP.items():
            net = np.array([sum(float(r.get(c) or 0) for c in cols) for r in rows]); val = np.array([mc.get(d, {}).get(m, np.nan) for d in ds])
            f5 = C.roll_sum(net, 5, 4) / C.roll_sum(val, 5, 4)
            flows[m][k] = dict(zip(ds, f5))
    return idx, ret, flows


GROUP2MKT = {'frgn_reg': '외국인', 'frgn_nreg': '기타외국인', 'scrt': '금융투자', 'ivtr': '투신', 'pe': '사모', 'bank': '은행', 'insu': '보험', 'mrbn': '기타금융', 'fund': '연기금',
             'etc_corp': '기타법인', 'prsn': '개인'}


def market_flow_now(flows, m, g, last):
    """시장 전체에서 그 주체의 최근 5일 순매수(억원)와 그 부호"""
    raw = flows.get(m, {}).get('raw') or []; col = GROUP2MKT.get(g)
    if not raw or not col: return None
    ds = [d8(r['date']) for r in raw]; k = [i for i, d in enumerate(ds) if d <= last]
    if len(k) < 5: return None
    tail = raw[k[-5]:k[-1] + 1]
    try: return round(sum(float(r.get(col) or 0) for r in tail), 0)
    except Exception: return None


# ─────────────────────────────── 특징
def features(S):
    """→ (이름 목록, 한글 이름 목록, 배열 (n, d))"""
    F = []
    for g in C.FEAT_G:
        nm = C.GN[g]
        F += [('f5_' + g, f'{nm} 5일 순매수(평소 대금 대비)', S['f5'][g]), ('f20_' + g, f'{nm} 20일 순매수(평소 대금 대비)', S['f20'][g]), ('z5_' + g, f'{nm} 5일 순매수 z', S['z5'][g])]
    for g in ('frgn', 'orgn', 'prsn'): F.append(('f1_' + g, f'{C.GN[g]} 오늘 순매수', S['f1'][g]))
    for g in ('frgn', 'orgn', 'prsn'): F.append(('sh_' + g, f'{C.GN[g]} 거래 비중(20일)', S['share20'][g]))
    P = S['P']
    for g in ('frgn', 'orgn', 'prsn'):
        cost = S['cost'][g]; pos = S['pos'][g]
        gap = np.where(np.isfinite(cost) & (cost > 0), (P / np.where(cost > 0, cost, 1) - 1) * np.sign(pos), np.nan)
        F.append(('gap_' + g, f'{C.GN[g]} 평균단가 대비(순매수 쪽 +)', gap))
    for g in ('frgn', 'orgn'):
        F.append(('pos_' + g, f'{C.GN[g]} 1년 순물량(평소 대금 대비)', S['pos'][g] * S['vwap'] / 1e6 / S['adv20']))
    F += [('lead_sig', '선행 주체가 오르는 쪽으로 사는 정도', S['lead_sig']), ('lead_abs', '선행 주체 상관 크기', S['lead_abs'])]
    F += [('s_rt5', '공매도 비중(5일)', S['s_rt5']), ('s_rt_z', '공매도 비중 z', S['s_rt_z']), ('l_chg5', '대차 잔고 5일 변화', S['l_chg5']), ('l_chg20', '대차 잔고 20일 변화', S['l_chg20']),
          ('l_days', '대차 잔고(거래량 며칠치)', S['l_days']), ('c_rate', '신용 잔고율', S['c_rate']), ('c_rate_z', '신용 잔고율 z', S['c_rate_z']), ('c_chg5', '신용 잔고 5일 변화', S['c_chg5']),
          ('p5', '프로그램 5일 순매수', S['p5']), ('p_z5', '프로그램 5일 순매수 z', S['p_z5'])]
    F += [('R1', '오늘 등락', S['R1']), ('R5', '5일 등락', S['R5']), ('R20', '20일 등락', S['R20']), ('R60', '60일 등락', S['R60']), ('ma20', '20일선 이격', S['ma20']), ('ma60', '60일선 이격', S['ma60']),
          ('hi52', '52주 고점 대비', S['hi52']), ('lo52', '52주 저점 대비', S['lo52']), ('vol20', '20일 변동성', S['vol20']), ('vr', '거래량 5일/60일', S['vr']), ('clv', '그날 고저 안 종가 위치', S['clv']),
          ('gap', '시가 갭', S['gap'])]
    F += [('mr', '시장 오늘 등락', S['mr']), ('mR5', '시장 5일 등락', S['mR5']), ('mR20', '시장 20일 등락', S['mR20']), ('beta', '베타(120일)', S['beta']), ('bmR5', '베타 × 시장 5일', S['beta'] * S['mR5']),
          ('mf_frgn', '시장 외국인 5일 순매수', S['mflow5_frgn']), ('mf_orgn', '시장 기관 5일 순매수', S['mflow5_orgn']), ('mf_prsn', '시장 개인 5일 순매수', S['mflow5_prsn'])]
    names = [x[0] for x in F]; labels = [x[1] for x in F]
    X = np.column_stack([np.asarray(x[2], float) for x in F])
    return names, labels, X


# ─────────────────────────────── 다른 판(교차검증·연결)
def other_boards():
    O = {}
    tm = jl(os.path.join(ROOT, 'theme', 'data', 'themes.json'), {}) or {}
    th = jl(os.path.join(ROOT, 'docs', 'theme', 'data', 'theme.json'), {}) or {}
    names = {t['id']: t['name'] for t in tm.get('themes', [])}
    st2t = {}
    for t in tm.get('themes', []):
        for c in t.get('codes', []): st2t.setdefault(c, []).append(t['id'])
    rec = (th.get('recent') or [])
    strong = {}
    if rec:
        last = rec[-1]
        for i, x in enumerate(last.get('top') or []): strong[x[0]] = i + 1
        O['theme_day'] = last.get('date')
    O['st2t'] = st2t; O['tname'] = names; O['tstrong'] = strong; O['tmap_stocks'] = tm.get('stocks') or {}
    ld = jl(os.path.join(ROOT, 'docs', 'lead', 'data', 'lead.json'), {}) or {}
    lv = ld.get('live') or {}
    O['sun'] = {str(x[0]): i + 1 for i, x in enumerate(lv.get('suns') or [])}; O['shadow'] = {str(x[0]): i + 1 for i, x in enumerate(lv.get('shadows') or [])}
    O['lead_asof'] = lv.get('asof')
    sl = jl(os.path.join(ROOT, 'docs', 'stocks', 'stocks.json'), []) or []
    O['list'] = {str(x['code']): {'st': x.get('st_rank'), 'sc': x.get('sc_rank'), 'd1': x.get('d1_rank'), 'sector': x.get('sector')} for x in sl}
    bal = {}; bdate = None
    fs = sorted(glob.glob(os.path.join(ROOT, 'data', 'short', 'balance', '*.csv.gz')))
    if fs:
        bdate = os.path.basename(fs[-1])[:8]
        with gzip.open(fs[-1], 'rt', encoding='utf-8') as f:
            for r in csv.DictReader(f):
                try: bal[r['code']] = float(r['bal_ratio'])
                except Exception: pass
    O['short_bal'] = bal; O['short_bal_date'] = bdate
    v = jl(os.path.join(ROOT, 'docs', 'verdict', 'data', 'verdict.json'), {}) or {}
    O['verdict'] = v
    bl = jl(os.path.join(ROOT, 'docs', 'verdict', 'data', 'back_long.json'), {}) or {}
    back = {}
    for m in ('kospi', 'kosdaq'):
        rows = list((bl.get('rows') or {}).get(m) or []) + list(((v.get('back') or {}).get(m) or {}).get('rows') or [])
        back[m] = {d8(r['base_date']): r['p'] / 100.0 for r in rows if r.get('p') is not None}
    O['vback'] = back
    O['vnow'] = {}
    for m in ('kospi', 'kosdaq'):
        t = (v.get('targets') or {}).get(m) or {}
        O['vnow'][m] = {'base': d8(t.get('base_date') or ''), 'h': {x['h']: {'p': x.get('p'), 'grade': x.get('grade'), 'target': x.get('target_date')} for x in (t.get('h') or [])}}
    O['vbuilt'] = v.get('built'); O['vstage'] = v.get('stage')
    return O


# ─────────────────────────────── 장부(얼린 확정 예측)
LCOLS = ['made', 'kind', 'base', 'code', 'h', 'p', 'p0', 'p_adj', 'p_mkt', 'ver']


def ledger_load(sd):
    """장부 전부(달마다 나눈 ledger/pred/YYYY-MM.csv — 기준일의 달)"""
    R = []
    for p in sorted(glob.glob(os.path.join(sd, 'ledger', 'pred', '*.csv'))):
        with open(p, encoding='utf-8') as f: R += list(csv.DictReader(f))
    return R


def ledger_append(sd, rows):
    """덧붙이기만 — 같은 (종류·기준일·종목·지평)이 이미 있으면 쓰지 않는다(처음 얼린 값을 지킴)"""
    have = {(r['kind'], r['base'], r['code'], r['h']) for r in ledger_load(sd)}
    new = [r for r in rows if (r['kind'], r['base'], r['code'], str(r['h'])) not in have]
    by = {}
    for r in new: by.setdefault(f"{r['base'][:4]}-{r['base'][4:6]}", []).append(r)
    for ym, rs in by.items():
        p = os.path.join(sd, 'ledger', 'pred', ym + '.csv'); os.makedirs(os.path.dirname(p), exist_ok=True)
        first = not os.path.exists(p)
        with open(p, 'a', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, LCOLS)
            if first: w.writeheader()
            for r in rs: w.writerow({k: r.get(k, '') for k in LCOLS})
    return len(new)


LIM = (1.305, 0.695)      # 하루 가격 제한 ±30%(호가 단위로 생기는 작은 넘침까지)


def away_y(AW, code, base, h):
    """대상에서 빠진 종목의 결과: 기준일과 h거래일 뒤의 KRX 공식 종가를 견줌(U-1229-6) → (오름 1·내림 0, 결과일, 등락) · 아직이면 None · 채점하지 못하면 까닭 글
    기준일~결과일 사이에 하루 가격 제한(±30%)을 넘게 벌어진 날이 끼어 있으면 액면분할·병합 등으로 값의 뜻이 바뀐 것으로 보고 채점하지 않는다(여러 날에 걸쳐 쌓인 등락은 그대로 채점)"""
    pos, days, KM = AW; i = pos.get(base)
    if i is None or i + h >= len(days): return None
    m = KM.get(code) or {}; q = [(k, m[d][1]) for k, d in enumerate(days[i:i + h + 1]) if d in m]
    if len(q) < 2 or q[0][0] != 0 or q[-1][0] != h: return '종가 없음'
    for (k0, a), (k1, b) in zip(q, q[1:]):
        if not LIM[1] ** (k1 - k0) <= b / a <= LIM[0] ** (k1 - k0): return '하루 30% 넘게 벌어짐'
    return (1.0 if q[-1][1] > q[0][1] else 0.0), days[i + h], q[-1][1] / q[0][1] - 1


def away_closes(R):
    """장부의 첫 기준일부터의 KRX 공식 종가 → (거래일 → 번호, 거래일 목록, {코드: {날짜8: (시가, 종가)}})"""
    b = min(r['base'] for r in R); KM = krx_close_map(since=f'{b[:4]}-{b[4:6]}'); n = {}
    for m in KM.values():
        for d in m: n[d] = n.get(d, 0) + 1
    days = sorted(d for d, k in n.items() if k >= 1000)
    return {d: i for i, d in enumerate(days)}, days, KM


def ledger_score(sd, SD):
    """장부의 예측마다 결과가 났으면 채점 → (종류·지평별 요약, 최근 줄)
    2027-01-02 U-1229-6(사용자 승인 (가)): 예측을 낸 뒤 대상(universe.json — 날마다 바뀜)에서 빠진 종목도 KRX 공식 종가로 채점한다. 전에는 건너뛰어 '남은 종목만'의 성적이었고, 빠진 쪽이 더 많이 내린 종목들이었다.
      요약의 away = 그렇게 채점한 건수 · away_skip = 채점하지 못한 건수(까닭마다). 장부·통과 기준은 그대로"""
    R = ledger_load(sd); out = {}; recent = []; IX = {}; AW = None; gone = {}; skip = {}
    for r in R:
        S = SD.get(r['code'])
        if S is None:
            if AW is None: AW = away_closes(R)
            h = int(r['h']); z = away_y(AW, r['code'], r['base'], h)
            if z is None: continue
            for key in ('p', 'p_adj'):
                try: p = float(r.get(key))
                except Exception: continue
                try: p0 = float(r.get('p0'))
                except Exception: p0 = np.nan
                k = f"{r['kind']}|{key}|{h}"
                if isinstance(z, str): q = skip.setdefault(k, {}); q[z] = q.get(z, 0) + 1; continue
                out.setdefault(k, []).append((p, p0, z[0], r['base'])); gone[k] = gone.get(k, 0) + 1
            if r['kind'] == 'eve' and h == 1 and not isinstance(z, str): recent.append([r['base'], r['code'], r_(float(r['p']), 3), r_(float(r['p_adj']), 3) if r.get('p_adj') else None, int(z[0]), z[1], r_(z[2], 4)])
            continue
        ix = IX.get(r['code'])
        if ix is None: ix = IX[r['code']] = {d: i for i, d in enumerate(S['dates'])}
        i = ix.get(r['base'])
        if i is None: continue
        h = int(r['h']); j = i + h
        if j >= len(S['P']): continue
        y = 1.0 if S['P'][j] > S['P'][i] else 0.0
        for key, pv in (('p', r.get('p')), ('p_adj', r.get('p_adj'))):
            try: p = float(pv)
            except Exception: continue
            try: p0 = float(r.get('p0'))
            except Exception: p0 = np.nan
            k = f"{r['kind']}|{key}|{h}"
            out.setdefault(k, []).append((p, p0, y, r['base']))
        if r['kind'] == 'eve' and h == 1: recent.append([r['base'], r['code'], r_(float(r['p']), 3), r_(float(r['p_adj']), 3) if r.get('p_adj') else None, int(y), S['dates'][j], r_(S['P'][j] / S['P'][i] - 1, 4)])
    summ = {}
    for k, v in out.items():
        a = np.array(v, dtype=object); p = a[:, 0].astype(float); p0 = a[:, 1].astype(float); y = a[:, 2].astype(float)
        br = float(np.mean((p - y) ** 2)); m0 = np.isfinite(p0); bb = float(np.mean((p0[m0] - y[m0]) ** 2)) if m0.any() else np.nan
        summ[k] = {'n': len(v), 'days': len(set(a[:, 3])), 'acc': r_(np.mean((p > 0.5) == (y == 1)), 4), 'brier': r_(br, 4), 'brier_base': r_(bb, 4),
                   'bss': r_(1 - br / bb, 4) if np.isfinite(bb) and bb > 0 else None, 'up_rate': r_(y.mean(), 4), 'first': min(a[:, 3]), 'last': max(a[:, 3]), 'away': gone.get(k, 0)}
        if skip.get(k): summ[k]['away_skip'] = skip[k]
    recent.sort(key=lambda x: (x[0], -(x[2] or 0)), reverse=True)
    return summ, recent[:200], len(R)


def rt_score(sd, SD):
    """장중 실시간 추정(stockpat/rt.py 가 정해진 시각에 남긴 것)을 그날 KRX 종가 결과로 채점 — 관찰 등급(확정 예측과 따로)"""
    by = {}; IX = {}
    for p in sorted(glob.glob(os.path.join(sd, 'rt', '*.csv')))[-60:]:
        with open(p, encoding='utf-8') as f:
            for r in csv.DictReader(f):
                S = SD.get(r['code']); d = d8(r['date'])
                if S is None: continue
                ix = IX.get(r['code'])
                if ix is None: ix = IX[r['code']] = {dd: i for i, dd in enumerate(S['dates'])}
                i = ix.get(d)
                if i is None: continue
                if i == 0: continue
                y = 1.0 if S['P'][i] > S['P'][i - 1] else 0.0
                try: e = float(r['est']); pm = float(r['p_model']); rr = float(r['r'])
                except Exception: continue
                by.setdefault(r['t'], []).append((e, pm, rr, y, d))
    out = {}
    for t, v in sorted(by.items()):
        a = np.array([x[:4] for x in v], float)
        e, pm, rr, y = a[:, 0], a[:, 1], a[:, 2], a[:, 3]
        out[t] = {'n': len(v), 'days': len({x[4] for x in v}), 'acc': r_(np.mean((e > 0.5) == (y == 1)), 4), 'brier': r_(np.mean((e - y) ** 2), 4),
                  'brier_eve': r_(np.mean((pm - y) ** 2), 4), 'acc_sign': r_(np.mean((rr > 0) == (y == 1)), 4)}
    return out


# ─────────────────────────────── 본 계산
def krx_close_map(months=2, since=None):
    """KRX 정규장 공식 시가·종가(data/after_market/krx_close/YYYY-MM.csv.gz — 대시보드 수집이 평일 15:53 에 올림, pykrx 전종목 시세) 최근 달
    → {코드: {날짜8: (시가, 종가)}}. 마지막 날(저녁에 받은 줄) 종가를 바로잡는 데(core.fix_last)와, 대상에서 빠진 종목의 채점(since = 'YYYY-MM' 부터 모두, U-1229-6)에만 쓴다"""
    d = os.path.join(ROOT, 'data', 'after_market', 'krx_close'); out = {}
    try: fs = sorted(f for f in os.listdir(d) if f.endswith('.csv.gz')); fs = [f for f in fs if f[:7] >= since] if since else fs[-months:]
    except Exception: return out
    for f in fs:
        try:
            with gzip.open(os.path.join(d, f), 'rt', encoding='utf-8-sig') as h:
                for r in csv.DictReader(h):
                    if 'pykrx' not in str(r.get('basis', '')): continue                 # 다음날 NXT 기준가로 보충한 줄은 쓰지 않음
                    c, o = C.fnum(r.get('close')), C.fnum(r.get('open'))
                    if not np.isfinite(c) or c <= 0: continue
                    out.setdefault(str(r['code']).zfill(6), {})[str(r['date']).replace('-', '')] = (o if np.isfinite(o) and o > 0 else None, c)
        except Exception as e: log('KRX 공식 종가 파일을 못 읽음', f, repr(e)[:80])
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--sd', required=True); ap.add_argument('--mode', default='evening'); ap.add_argument('--out', default=os.path.join(ROOT, 'docs', 'stockpat', 'data'))
    ap.add_argument('--web', default=''); ap.add_argument('--limit', type=int, default=0)
    a = ap.parse_args()
    rules = jl(os.path.join(ROOT, 'stockpat', 'rules.json'))
    os.makedirs(a.out, exist_ok=True)
    if a.mode == 'morning': return morning(a, rules)
    WF = rules['walk_forward']; HS = rules['horizons']
    U = jl(os.path.join(a.sd, 'universe.json'), {'stocks': []}) or {'stocks': []}
    ST = jl(os.path.join(a.sd, 'state.json'), {}) or {}
    uni = U.get('stocks') or []
    if a.limit: uni = uni[:a.limit]
    info = {x['code']: x for x in uni}
    idx, mret, mflows = load_market(); O = other_boards(); KC = krx_close_map()
    log('대상', len(uni), '종목 · 시장 자료', {m: max(v) if v else None for m, v in idx.items()}, '· KRX 공식 종가', len(KC), '종목')

    # 1) 종목별 계산
    SD = {}; skipped = {}; SP = Store(a.sd)                            # 2026-12-11 U-1211-3: 바탕 s/코드.csv + 바뀐 줄 d/날짜.csv 를 모아 읽음
    for x in uni:
        c = x['code']; rows_ = SP.list_rows(c)
        if rows_ is None: skipped[c] = '자료 없음'; continue
        S = C.load_stock(rows_, KC.get(c, {}))
        if S is None or len(S['P']) < 80: skipped[c] = '1년 자료 부족(80거래일 미만)'; continue
        m = 'kosdaq' if x.get('mk') == 'Q' else 'kospi'
        mr = np.array([mret[m].get(d, np.nan) for d in S['dates']])
        fl = {k: np.array([mflows[m][k].get(d, np.nan) for d in S['dates']]) for k in ('frgn', 'orgn', 'prsn')}
        C.derive(S, {'r': mr, 'flow5': fl})
        lg, lc = C.rolling_lead(S); S['lead_g'] = lg; S['lead_c'] = lc
        lead_sig = np.full(len(S['P']), np.nan)
        for t in range(len(S['P'])):
            if lg[t] >= 0 and np.isfinite(lc[t]):
                zz = S['z5'][C.WHO[lg[t]]][t]
                if np.isfinite(zz): lead_sig[t] = np.sign(lc[t]) * zz
        S['lead_sig'] = lead_sig; S['lead_abs'] = np.abs(lc)
        S['E'] = C.patterns(S, lg, lc); S['mkt'] = m
        SD[c] = S
    log('계산한 종목', len(SD), '· 건너뜀', len(skipped))
    pf = [S_.get('px_fix') or {} for S_ in SD.values()]
    PXF = {'fixed': sum(1 for x_ in pf if x_.get('changed')), 'same': sum(1 for x_ in pf if 'c_after' in x_ and not x_.get('changed')),
           'missing': sum(1 for x_ in pf if x_.get('missing')), 'src': 'KRX 정규장 공식 시가·종가(data/after_market/krx_close)'}
    log('마지막 날 종가: KRX 공식 종가로 고침', PXF['fixed'], '· 원래 같음', PXF['same'], '· 공식 종가 없음', PXF['missing'])
    if not SD:
        json.dump({'ok': False, 'built': now().strftime('%Y-%m-%d %H:%M'), 'note': '자료가 아직 없음 — 첫 수집이 끝나면 채워짐', 'skipped': skipped}, open(os.path.join(a.out, 'stockpat.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        return 0
    cal = sorted({d for S in SD.values() for d in S['dates']}); di = {d: i for i, d in enumerate(cal)}; last = cal[-1]; nD = len(cal)

    # 2) 특징·라벨 행렬(앞 burn 일은 뺌)
    HX = [h for h in HS if h <= 20]
    Xs = []; Ys = {h: [] for h in HS}; YXs = {h: [] for h in HX}; Dl = []; Cl = []; Tl = []; names = labels = None
    for c, S in SD.items():
        nm, lb, X = features(S)
        if names is None: names, labels = nm, lb
        n = len(S['P']); keep = np.arange(n) >= WF['burn_days']
        if not keep.any(): continue
        Xs.append(X[keep]); Dl += [di[S['dates'][t]] for t in range(n) if keep[t]]; Cl += [c] * int(keep.sum()); Tl += [t for t in range(n) if keep[t]]
        mr = S['mr']; cm = np.concatenate([[0.0], np.cumsum(np.log1p(np.where(np.isfinite(mr), mr, 0.0)))]); fin = np.concatenate([[0], np.cumsum(np.isfinite(mr).astype(int))])
        for h in HS:
            R = C.fwd_ret(S['P'], h); y = np.where(np.isfinite(R), (R > 0).astype(float), np.nan); Ys[h].append(y[keep])
            if h in HX:
                mR = np.full(n, np.nan)
                for t in range(n - h):
                    if fin[t + h + 1] - fin[t + 1] == h: mR[t] = math.exp(cm[t + h + 1] - cm[t + 1]) - 1     # 시장 지수 값이 그 h 일 모두 있을 때만
                ex = R - mR; YXs[h].append(np.where(np.isfinite(ex), (ex > 0).astype(float), np.nan)[keep])
    X = np.vstack(Xs); D = np.array(Dl); CODE = np.array(Cl); TT = np.array(Tl)
    Y = {h: np.concatenate(Ys[h]) for h in HS}; YX = {h: np.concatenate(YXs[h]) for h in HX}
    log('표본', X.shape, '· 날짜', nD, cal[0], '~', last)

    # 3) 걷기 전진
    res = {}; oos = {}
    for h in HS:
        P, B, beta, fits, picks = M.walk_forward(X, Y[h], D, nD, h, start=WF['burn_days'] + WF['min_train_dates'], step=WF['retrain_every'], lam_grid=tuple(WF['lambda_grid']),
                                                 min_train_dates=WF['min_train_dates'], log=log)
        oos[h] = (P, B)
        met = M.metrics(P, B, Y[h], D)
        if met:
            m = np.isfinite(P) & np.isfinite(Y[h]); days = np.unique(D[m]); half = days[len(days) // 2] if len(days) else 0
            fr = M.metrics(np.where(D < half, P, np.nan), B, Y[h], D); bk = M.metrics(np.where(D >= half, P, np.nan), B, Y[h], D)
            ci = M.bootstrap_bss(P, B, Y[h], D, block=max(1, h))
            g, why = M.grade(met, ci, [fr['bss'] if fr else None, bk['bss'] if bk else None], h, rules)
            res[h] = {'grade': g, 'why': why, 'fits': fits, 'lam': picks[-1][1] if picks else None, **{k: r_(v, 4) for k, v in met.items() if k not in ('n', 'n_days', 'cs_days')}, 'n': met['n'], 'n_days': met.get('n_days'),
                      'cs_days': met.get('cs_days'), 'ci': [r_(ci[0], 4), r_(ci[1], 4)], 'front': r_(fr['bss'], 4) if fr else None, 'back': r_(bk['bss'], 4) if bk else None,
                      'from': cal[int(days[0])] if len(days) else None, 'to': cal[int(days[-1])] if len(days) else None}
        else:
            res[h] = {'grade': '기록 없음', 'why': '걷기 전진 예측이 아직 없음(자료 기간이 짧음)', 'fits': fits}
        log(f'h={h}', res[h].get('grade'), 'BSS', res[h].get('bss'), '정확도', res[h].get('acc'), '기준', res[h].get('acc_base'), '날', res[h].get('n_days'))

    # 3b) 시장 대비(초과 수익이 0 보다 큰가) — 수급으로 '종목 고르기'를 하는 힘을 따로 본다
    resx = {}; oosx = {}
    for h in HX:
        P, B, beta, fits, picks = M.walk_forward(X, YX[h], D, nD, h, start=WF['burn_days'] + WF['min_train_dates'], step=WF['retrain_every'], lam_grid=tuple(WF['lambda_grid']),
                                                 min_train_dates=WF['min_train_dates'])
        oosx[h] = (P, B); met = M.metrics(P, B, YX[h], D)
        if met:
            m = np.isfinite(P) & np.isfinite(YX[h]); days = np.unique(D[m]); half = days[len(days) // 2]
            fr = M.metrics(np.where(D < half, P, np.nan), B, YX[h], D); bk = M.metrics(np.where(D >= half, P, np.nan), B, YX[h], D)
            ci = M.bootstrap_bss(P, B, YX[h], D, block=max(1, h))
            g, why = M.grade(met, ci, [fr['bss'] if fr else None, bk['bss'] if bk else None], h, rules)
            resx[h] = {'grade': g, 'why': why, 'fits': fits, 'lam': picks[-1][1] if picks else None, **{k: r_(v, 4) for k, v in met.items() if k not in ('n', 'n_days', 'cs_days')},
                       'n': met['n'], 'n_days': met.get('n_days'), 'ci': [r_(ci[0], 4), r_(ci[1], 4)], 'front': r_(fr['bss'], 4) if fr else None, 'back': r_(bk['bss'], 4) if bk else None}
        else: resx[h] = {'grade': '기록 없음', 'why': '걷기 전진 예측이 아직 없음', 'fits': fits}
        log(f'시장 대비 h={h}', resx[h].get('grade'), 'BSS', resx[h].get('bss'), '정확도', resx[h].get('acc'), '같은 날 순위 AUC', resx[h].get('cs_auc'))

    # 4) 지금 예측(결과가 난 표본 전부로 학습) + 무엇이 확률을 움직였나
    now_p = {h: {} for h in HS}; coefs = {}; contrib = {h: {} for h in HS}; base_now = {}
    is_last = D == di[last]
    for h in HS:
        tr = (D + h <= di[last]) & np.isfinite(Y[h])
        if len(np.unique(D[tr])) < WF['min_train_dates'] or not is_last.any(): continue
        lam_h, _ = M.pick_lambda(X, Y[h], D, tr, h, tuple(WF['lambda_grid']))
        sc = M.Scaler(X[tr]); b = M.fit_logit(sc(X[tr]), Y[h][tr], lam=lam_h * int(tr.sum())); base_now[h] = float(Y[h][tr].mean())
        XL = X[is_last]; Z = sc(XL); p = M.predict(b, Z)
        for j, (c, pv, z) in enumerate(zip(CODE[is_last], p, Z)):
            now_p[h][c] = float(pv)
            eff = z * b[1:]; o = np.argsort(-np.abs(eff))[:6]
            contrib[h][c] = [[labels[i], r_(float(XL[j][i]), 4), r_(float(eff[i]), 3)] for i in o]
        coefs[h] = sorted([[labels[i], names[i], r_(float(b[1 + i]), 4)] for i in range(len(names))], key=lambda x: -abs(x[2]))
    now_px = {h: {} for h in HX}
    for h in HX:
        tr = (D + h <= di[last]) & np.isfinite(YX[h])
        if len(np.unique(D[tr])) < WF['min_train_dates'] or not is_last.any(): continue
        lam_h, _ = M.pick_lambda(X, YX[h], D, tr, h, tuple(WF['lambda_grid']))
        sc = M.Scaler(X[tr]); b = M.fit_logit(sc(X[tr]), YX[h][tr], lam=lam_h * int(tr.sum()))
        for c, pv in zip(CODE[is_last], M.predict(b, sc(X[is_last]))): now_px[h][c] = float(pv)
    log('지금 예측', {h: len(v) for h, v in now_p.items()}, '· 시장 대비', {h: len(v) for h, v in now_px.items()})

    # 5) 시장 보정(통합 결론 1거래일 지수 방향 확률과 걷기 전진으로 합침) — 보정 전·후를 같은 날들로 채점
    MA = rules['market_adjust']; adj = {}; adj_state = None; p1a_now = {}
    if 1 in HS:
        P1, B1 = oos[1]; PX1 = oosx[1][0] if 1 in oosx else np.full(len(P1), np.nan)
        pm = np.array([O['vback'][SD[c]['mkt']].get(cal[d], np.nan) for c, d in zip(CODE, D)])
        beta_t = np.array([SD[c]['beta'][t] for c, t in zip(CODE, TT)])
        lpm = M.logit(np.where(np.isfinite(pm), pm, 0.5))
        F2 = np.column_stack([M.logit(np.where(np.isfinite(P1), P1, 0.5)), M.logit(np.where(np.isfinite(PX1), PX1, 0.5)), lpm, np.where(np.isfinite(beta_t), beta_t, 1.0) * lpm])
        ok = np.isfinite(P1) & np.isfinite(pm) & np.isfinite(PX1)
        PA = np.full(len(P1), np.nan); BA = np.full(len(P1), np.nan); b2 = None
        days_ok = np.unique(D[ok])
        for T in days_ok[::5]:
            tr = ok & (D + 1 <= T) & np.isfinite(Y[1])
            if len(np.unique(D[tr])) < MA['min_days']: continue
            rows = ok & (D >= T) & (D < T + 5)
            b2 = M.fit_logit(F2[tr], Y[1][tr], lam=MA['lambda'] * int(tr.sum()), beta0=b2)
            PA[rows] = M.predict(b2, F2[rows]); BA[rows] = B1[rows]
        both = np.isfinite(PA) & np.isfinite(Y[1])
        if both.sum() > 100:
            mb = M.metrics(np.where(both, P1, np.nan), B1, Y[1], D); ma_ = M.metrics(np.where(both, PA, np.nan), BA, Y[1], D)
            ci_a = M.bootstrap_bss(np.where(both, PA, np.nan), BA, Y[1], D); dd = np.unique(D[both]); half = dd[len(dd) // 2]
            fr = M.metrics(np.where(both & (D < half), PA, np.nan), BA, Y[1], D); bk = M.metrics(np.where(both & (D >= half), PA, np.nan), BA, Y[1], D)
            g, why = M.grade(ma_, ci_a, [fr['bss'] if fr else None, bk['bss'] if bk else None], 1, rules)
            adj = {'grade': g, 'why': why, 'n': ma_['n'], 'n_days': ma_.get('n_days'), 'before': {k: r_(mb[k], 4) for k in ('bss', 'acc', 'acc_base', 'auc', 'cs_auc')},
                   'after': {k: r_(ma_[k], 4) for k in ('bss', 'acc', 'acc_base', 'auc', 'cs_auc')}, 'ci': [r_(ci_a[0], 4), r_(ci_a[1], 4)],
                   'from': cal[int(dd[0])], 'to': cal[int(dd[-1])]}
        # 지금: 전 기간으로 다시 맞춘 계수 + 통합 결론 지금 값
        tr = ok & np.isfinite(Y[1])
        if len(np.unique(D[tr])) >= MA['min_days']:
            b2 = M.fit_logit(F2[tr], Y[1][tr], lam=MA['lambda'] * int(tr.sum()))
            adj_state = {'b': [float(x) for x in b2], 'base': last}
            for c in now_p[1]:
                m = SD[c]['mkt']; vn = O['vnow'][m]
                if vn['base'] != last or 1 not in vn['h'] or vn['h'][1]['p'] is None: continue
                pmk = vn['h'][1]['p'] / 100.0; bt = SD[c]['beta'][-1]; bt = bt if np.isfinite(bt) else 1.0
                lp = M.logit(np.array([pmk]))[0]
                f2 = np.array([M.logit(np.array([now_p[1][c]]))[0], M.logit(np.array([now_px.get(1, {}).get(c, 0.5)]))[0], lp, bt * lp])
                p1a_now[c] = float(M.predict(b2, f2[None, :])[0])
        log('시장 보정', adj.get('grade'), '전', (adj.get('before') or {}).get('bss'), '후', (adj.get('after') or {}).get('bss'), '· 지금 보정', len(p1a_now))

    # 6) 패턴 — 켜진 첫날 기준 그 뒤 수익(종목 전체를 모아서) + 종목별 사건
    PR = rules['patterns']; pool = {}; base_ret = {h: [] for h in PR['horizons']}; ev_by_stock = {}; active = {}
    half_day = cal[nD // 2]
    for c, S in SD.items():
        n = len(S['P']); R = {h: C.fwd_ret(S['P'], h) for h in PR['horizons']}
        mR = {}
        for h in PR['horizons']:
            mr = S['mr']; cm = np.concatenate([[0.0], np.cumsum(np.log1p(np.where(np.isfinite(mr), mr, 0.0)))])
            out = np.full(n, np.nan)
            for t in range(n - h): out[t] = math.exp(cm[t + h + 1] - cm[t + 1]) - 1
            mR[h] = out
        for h in PR['horizons']:
            ok = np.isfinite(R[h]) & (np.arange(n) >= 20)
            base_ret[h] += [(S['dates'][t], R[h][t], R[h][t] - mR[h][t] if np.isfinite(mR[h][t]) else np.nan) for t in np.where(ok)[0]]
        evs = []
        for pid, mask in S['E'].items():
            on = C.onsets(mask, PR['onset_gap'])
            if mask[-1]: active.setdefault(c, []).append(pid)
            for t in np.where(on)[0]:
                if t < 20: continue
                rec = {'id': pid, 'i': int(t)}
                for h in PR['horizons']:
                    rv = R[h][t]; rec['r' + str(h)] = r_(rv, 4)
                    if np.isfinite(rv): pool.setdefault((pid, h), []).append((S['dates'][t], rv, rv - mR[h][t] if np.isfinite(mR[h][t]) else np.nan))
                evs.append(rec)
        ev_by_stock[c] = evs
    def clus_t(rows):
        by = {}
        for d, rv, ex in rows:
            if np.isfinite(ex): by.setdefault(d, []).append(ex)
        v = np.array([np.mean(x) for x in by.values()])
        if len(v) < 5 or v.std() < 1e-12: return np.nan
        return float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v))))
    pat_out = []
    for pid, pn, pdsc in C.PATTERNS:
        row = {'id': pid, 'name': pn, 'desc': pdsc, 'h': {}, 'now': [c for c, l in active.items() if pid in l]}
        for h in PR['horizons']:
            rows = pool.get((pid, h), [])
            if not rows: row['h'][str(h)] = {'n': 0}; continue
            rv = np.array([x[1] for x in rows]); ex = np.array([x[2] for x in rows]); exf = ex[np.isfinite(ex)]
            fr = [x[2] for x in rows if x[0] < half_day and np.isfinite(x[2])]; bk = [x[2] for x in rows if x[0] >= half_day and np.isfinite(x[2])]
            rep = None
            if len(fr) >= 10 and len(bk) >= 10: rep = bool(np.sign(np.mean(fr)) == np.sign(np.mean(bk)))
            row['h'][str(h)] = {'n': len(rows), 'hit': r_(np.mean(rv > 0), 4), 'mean': r_(np.mean(rv), 5), 'ex': r_(np.mean(exf), 5) if len(exf) else None, 't': r_(clus_t(rows), 2),
                                'front': r_(np.mean(fr), 5) if fr else None, 'back': r_(np.mean(bk), 5) if bk else None, 'rep': rep}
        pat_out.append(row)
    base_pat = {}
    for h in PR['horizons']:
        v = np.array([x[1] for x in base_ret[h]]); e = np.array([x[2] for x in base_ret[h]]); e = e[np.isfinite(e)]
        base_pat[str(h)] = {'n': len(v), 'hit': r_(np.mean(v > 0), 4) if len(v) else None, 'mean': r_(np.mean(v), 5) if len(v) else None, 'ex': r_(np.mean(e), 5) if len(e) else None}
    log('패턴', len(pat_out), '· 오늘 켜진 종목', len(active))

    # 7) 종목별 OOS 성적(종목 하나의 적중률 — 참고)
    stock_oos = {}
    for h in HS:
        P, B = oos[h]; m = np.isfinite(P) & np.isfinite(Y[h])
        for c in np.unique(CODE[m]):
            k = m & (CODE == c); n = int(k.sum())
            if n < 10: continue
            yy = Y[h][k]; pp = P[k]; acc = float(np.mean((pp > 0.5) == (yy == 1))); maj = max(yy.mean(), 1 - yy.mean())
            # 이항 검정(정규 근사): 적중 수가 다수 쪽 비율보다 유의하게 많은가
            z = (acc - maj) / math.sqrt(max(1e-9, maj * (1 - maj) / n))
            pv = 0.5 * math.erfc(z / math.sqrt(2))
            stock_oos.setdefault(c, {})[h] = {'n': n, 'acc': r_(acc, 4), 'maj': r_(maj, 4), 'pv': r_(pv, 4), 'ok': bool(n >= rules['stock_grade']['min_n'] and pv < rules['stock_grade']['p_value'])}

    # 8) 장부: 오늘 확정 예측 얼리기 + 채점
    made = now().strftime('%Y-%m-%d %H:%M'); led_rows = []
    for h in HS:
        for c, p in now_p[h].items():
            if SD[c]['dates'][-1] != last: continue
            pm = None; pa = None
            if h == 1 and c in p1a_now:
                pa = r_(p1a_now[c], 4); pm = O['vnow'][SD[c]['mkt']]['h'][1]['p']
            led_rows.append({'made': made, 'kind': 'eve', 'base': last, 'code': c, 'h': h, 'p': r_(p, 4), 'p0': r_(base_now.get(h), 4), 'p_adj': '' if pa is None else pa,
                             'p_mkt': '' if pm is None else pm, 'ver': VER})
    n_new = ledger_append(a.sd, led_rows) if a.mode == 'evening' else 0
    led_sum, led_recent, led_n = ledger_score(a.sd, SD)
    rts = rt_score(a.sd, SD)
    log('장부: 새로 얼린 줄', n_new, '· 전체', led_n)
    if adj_state is not None:
        adj_state['p1'] = {c: r_(p, 5) for c, p in now_p[1].items()}; adj_state['px1'] = {c: r_(p, 5) for c, p in now_px.get(1, {}).items()}; adj_state['beta'] = {c: r_(SD[c]['beta'][-1], 4) for c in now_p[1]}
        adj_state['mkt'] = {c: SD[c]['mkt'] for c in now_p[1]}; adj_state['p0'] = r_(base_now.get(1), 4); adj_state['made'] = made
        json.dump(adj_state, open(os.path.join(a.sd, 'model_state.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

    # 9) 요약·종목 상세
    COLS = ['code', 'name', 'mk', 'why', 'c', 'r1', 'r5', 'r20', 'r60', 'r250', 'vol20', 'adv', 'lead', 'lead_t', 'driver', 'contra', 'state', 'z_main', 'gap_main',
            'p1', 'p1a', 'p5', 'p20', 'p60', 'x1', 'x5', 'x20', 'acc1', 'n1', 'ok1', 'pat', 'theme', 'tstrong', 'sun', 'st_rank', 'short_bal', 'last', 'agree']
    rows = []; web = {}; owners_cnt = {}
    vnow = O['vnow']
    for x in uni:
        c = x['code']; S = SD.get(c)
        why = ''.join(k for k, w in (('W', 'watch'), ('T', 'top'), ('L', 'list'), ('S', 'lead')) if w in x.get('why', []))
        if S is None:
            r0 = [c, x.get('name'), x.get('mk'), why] + [None] * (len(COLS) - 4); r0[COLS.index('last')] = skipped.get(c, '자료 없음'); rows.append(r0); continue
        n = len(S['P']); b = n - 1; a0 = max(0, n - 250)
        orow, summ = C.owners(S, a0, b)
        main_g = summ['lead'] or summ['driver']
        zmain = S['z5'][main_g][b] if main_g else np.nan
        state = None
        if main_g and np.isfinite(zmain): state = '매집' if zmain > 1 else ('분산' if zmain < -1 else '중립')
        gm = None
        if main_g:
            cost = S['cost'][main_g][b]; pos = S['pos'][main_g][b]
            if np.isfinite(cost) and cost > 0: gm = (S['P'][b] / cost - 1) * (1 if pos >= 0 else -1)
        if summ['lead']: owners_cnt[summ['lead']] = owners_cnt.get(summ['lead'], 0) + 1
        ths = O['st2t'].get(c, []); best_t = None; tstrong = None
        if ths:
            st_ = [(O['tstrong'][t], t) for t in ths if t in O['tstrong']]
            if st_: tstrong, t_ = min(st_); best_t = O['tname'].get(t_)
            else: best_t = O['tname'].get(ths[0])
        sun = 'sun' if c in O['sun'] else ('shadow' if c in O['shadow'] else None)
        so = stock_oos.get(c, {}).get(1, {})
        p1 = now_p.get(1, {}).get(c); p1a = p1a_now.get(c)
        # 교차검증 일치: 종목 1일 방향 · 통합 결론 지수 방향 · 시장의 같은 주체 5일 수급 · 테마 강세 · 태양
        agree = None
        if p1 is not None:
            sgn = 1 if p1 > 0.5 else -1; votes = []
            vm = vnow[S['mkt']]['h'].get(1, {}).get('p') if vnow[S['mkt']]['base'] == last else None
            if vm is not None: votes.append(1 if (vm > 50) == (sgn > 0) else 0)
            if main_g:
                mf = market_flow_now(mflows, S['mkt'], main_g, last)
                if mf is not None and mf != 0: votes.append(1 if (mf > 0) == (sgn > 0) else 0)
            if tstrong is not None: votes.append(1 if sgn > 0 else 0)
            if votes: agree = [sum(votes), len(votes)]
        r250 = S['P'][b] / S['P'][a0] - 1
        row = [c, x.get('name'), x.get('mk'), why, r_(S['P'][b], 1), r_(S['R1'][b], 4), r_(S['R5'][b], 4), r_(S['R20'][b], 4), r_(S['R60'][b], 4), r_(r250, 4), r_(S['vol20'][b], 4),
               r_(S['adv20'][b] / 100, 1), summ['lead'], r_(summ['lead_t'], 2), summ['driver'], summ['contra'], state, r_(zmain, 2), r_(gm, 4),
               r_(p1, 4), r_(p1a, 4), r_(now_p.get(5, {}).get(c), 4), r_(now_p.get(20, {}).get(c), 4), r_(now_p.get(60, {}).get(c), 4),
               r_(now_px.get(1, {}).get(c), 4), r_(now_px.get(5, {}).get(c), 4), r_(now_px.get(20, {}).get(c), 4), so.get('acc'), so.get('n'), so.get('ok'),
               active.get(c, []), best_t, tstrong, sun, (O['list'].get(c) or {}).get('st'), r_(O['short_bal'].get(c), 3), S['dates'][-1], agree]
        rows.append(row)
        # 종목 상세(웹판에서 종목을 누르면 읽음)
        k0 = max(0, n - 260); sl = slice(k0, n)
        Dd = [d[2:] for d in S['dates'][k0:]]
        det = {'code': c, 'name': x.get('name'), 'mk': x.get('mk'), 'why': x.get('why'), 'asof': S['dates'][-1], 'built': made, 'd': Dd,
               'o': [r_(v, 1) for v in S['O'][sl]], 'h': [r_(v, 1) for v in S['H'][sl]], 'l': [r_(v, 1) for v in S['L'][sl]], 'c': [r_(v, 1) for v in S['P'][sl]],
               'v': [None if not np.isfinite(v) else int(v) for v in S['vol'][sl]],
               'cum': {g: [r_((S['cum'][g][t] - (S['cum'][g][k0 - 1] if k0 > 0 else 0.0)) / 100.0, 1) for t in range(k0, n)] for g in C.GA},
               'cost': {g: [r_(v, 1) for v in S['cost'][g][sl]] for g in sorted({'frgn_reg', 'orgn', 'prsn', 'fund', 'pe', 'etc_corp'} | {x_ for x_ in (main_g, summ['driver'], summ['lead']) if x_}) if g in S['cost']},
               'sr': [r_(v, 2) for v in S['s_rt'][sl]], 'lb': [None if not np.isfinite(v) else int(v) for v in S['l_bal'][sl]], 'cr': [r_(v, 2) for v in S['c_rate'][sl]],
               'pg': [r_(v, 1) for v in (S['p_cum'][sl] - (S['p_cum'][k0 - 1] if k0 > 0 else 0))],
               'owners': [{k: (r_(v, 4) if isinstance(v, float) else v) for k, v in o.items()} for o in orow], 'summ': {k: (r_(v, 3) if isinstance(v, float) else v) for k, v in summ.items()},
               'state': state, 'main': main_g, 'gap_main': r_(gm, 4),
               'events': [dict(e, i=e['i'] - k0) for e in ev_by_stock.get(c, []) if e['i'] >= k0], 'active': active.get(c, []),
               'oos': {}, 'stats': stock_oos.get(c, {}), 'now': {}, 'corp': S['corp_action'],
               'ctx': {'themes': [O['tname'].get(t) for t in ths][:8], 'tstrong': tstrong, 'tbest': best_t, 'theme_day': O.get('theme_day'), 'sun': sun,
                       'sun_rank': O['sun'].get(c) or O['shadow'].get(c), 'lead_asof': O.get('lead_asof'), 'list': O['list'].get(c),
                       'short_bal': O['short_bal'].get(c), 'short_bal_date': O.get('short_bal_date'), 'mkt': S['mkt'],
                       'verdict': {str(h): vnow[S['mkt']]['h'].get(h, {}).get('p') for h in (1, 2, 3, 5, 10)} if vnow[S['mkt']]['base'] == last else None,
                       'mflow': {g: market_flow_now(mflows, S['mkt'], g, last) for g in ('frgn_reg', 'prsn', 'fund', 'ivtr', 'pe', 'scrt', 'etc_corp')}, 'agree': agree}}
        for h in HS:
            P, B = oos[h]; k = (CODE == c) & np.isfinite(P)
            if k.any():
                tt = TT[k]; pp = P[k]; yy = Y[h][k]
                sel = tt >= k0
                det['oos'][str(h)] = {'i': [int(t - k0) for t in tt[sel]], 'p': [r_(v, 3) for v in pp[sel]], 'y': [None if not np.isfinite(v) else int(v) for v in yy[sel]]}
            if c in now_p.get(h, {}):
                det['now'][str(h)] = {'p': r_(now_p[h][c], 4), 'base': r_(base_now.get(h), 4), 'contrib': contrib[h].get(c), 'px': r_(now_px.get(h, {}).get(c), 4)}
        if c in p1a_now: det['now']['1']['p_adj'] = r_(p1a_now[c], 4)
        web[c] = det
    # 모의투자로 넘기는 신호: 날마다 1거래일 확률 상위(기록 = 그날 저녁 장부에 얼린 값 · 재현 = 걷기 전진으로 다시 낸 과거 값). 키는 '기준일'(예측을 낸 날) — 사고파는 날은 그다음 거래일
    sig = {'built': made, 'note': '종목 패턴 1거래일 상승 확률 상위 종목(거래대금 20일 평균 30억 이상, 확률 55% 이상, 최대 5개). 기록 = 그날 저녁 장부에 얼린 값(시장 보정 값이 있으면 그것), 재현 = 그날까지의 자료로만 학습한 걷기 전진 예측(나중에 다시 계산). 다음 거래일 매수·매도 꼴로 쓰라고 내는 것(실제 주문 없음).',
           'days': {}}
    liq = {c: (SD[c]['adv20'][-1] if np.isfinite(SD[c]['adv20'][-1]) else 0) for c in SD}
    P1, _ = oos.get(1, (None, None))
    if P1 is not None:
        for d in np.unique(D[np.isfinite(P1)]):
            k = (D == d) & np.isfinite(P1)
            cs = CODE[k]; ps = P1[k]; o = np.argsort(-ps)
            sig['days'][cal[int(d)]] = {'src': '재현', 'picks': [[str(cs[i]), r_(float(ps[i]), 4)] for i in o if ps[i] >= 0.55 and liq.get(cs[i], 0) >= 3000][:5]}
    led = {}
    for r in ledger_load(a.sd):
        if r.get('kind') != 'eve' or str(r.get('h')) != '1': continue
        try: pv = float(r['p_adj']) if str(r.get('p_adj', '')).strip() != '' else float(r['p'])
        except Exception: continue
        e = led.setdefault(r['base'], {'made': r['made'], 'rows': []}); e['made'] = min(e['made'], r['made']); e['rows'].append((r['code'], pv))
    for b, e in led.items():
        rs = sorted(e['rows'], key=lambda x: -x[1])
        sig['days'][b] = {'src': '기록', 'made': e['made'], 'picks': [[c, r_(pv, 4)] for c, pv in rs if pv >= 0.55 and liq.get(c, 0) >= 3000][:5]}
    sig['days'] = dict(sorted(sig['days'].items())[-260:])
    json.dump(sig, open(os.path.join(a.out, 'signals.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

    status = {}
    for src, col in (('inv', 'c'), ('short', 's_qty'), ('loan', 'l_bal'), ('credit', 'c_bal'), ('prog', 'p_netv')):
        lasts = [((ST.get('stocks') or {}).get(c) or {}).get('last', {}).get(src) for c in info]
        lasts = [x for x in lasts if x]
        status[src] = {'n': len(lasts), 'last': max(lasts) if lasts else None, 'min_last': min(lasts) if lasts else None}
    out = {'ok': True, 'built': made, 'mode': a.mode, 'ver': VER, 'asof': last, 'cal': [cal[0], last], 'n_days': nD,
           'universe': {'n': len(uni), 'n_ok': len(SD), 'by': U.get('n_by'), 'value_days': U.get('value_days'), 'skipped': len(skipped)}, 'px_fix': PXF,
           'status': status, 'collect': {'updated': ST.get('updated'), 'left': ST.get('left'), 'calls': ST.get('calls'), 'errors': ST.get('errors'), 'end': ST.get('end')},
           'grades': {str(h): res[h] for h in HS}, 'grades_x': {str(h): resx[h] for h in HX}, 'adj': adj, 'patterns': pat_out, 'pattern_base': base_pat, 'owners_cnt': owners_cnt,
           'coefs': {str(h): v[:20] for h, v in coefs.items()}, 'base_now': {str(h): r_(v, 4) for h, v in base_now.items()},
           'ledger': {'n': led_n, 'new': n_new, 'summary': led_sum, 'recent': led_recent[:60]}, 'rt_score': rts,
           'verdict': {'built': O.get('vbuilt'), 'stage': O.get('vstage'), 'now': {m: {'base': v['base'], 'h': {str(h): x for h, x in v['h'].items()}} for m, v in vnow.items()}},
           'boards': {'theme_day': O.get('theme_day'), 'lead_asof': O.get('lead_asof'), 'short_bal_date': O.get('short_bal_date'), 'list_n': len(O['list'])},
           'gname': C.GN, 'pname': C.PNAME, 'cols': COLS, 'rows': rows, 'rules': {'grade': rules['grade']['text'], 'adj': rules['market_adjust']['text'], 'pat': rules['patterns']['text']}}
    s = json.dumps(out, ensure_ascii=False, separators=(',', ':'))
    open(os.path.join(a.out, 'stockpat.json'), 'w', encoding='utf-8').write(s)
    log('요약 크기', len(s) // 1024, 'KB')
    if a.web:
        os.makedirs(os.path.join(a.web, 's'), exist_ok=True)
        for c, det in web.items():
            with gzip.open(os.path.join(a.web, 's', c + '.json.gz'), 'wt', encoding='utf-8', compresslevel=9) as f: f.write(json.dumps(det, ensure_ascii=False, separators=(',', ':')))
        open(os.path.join(a.web, 'sum.json'), 'w', encoding='utf-8').write(s)
        # claude.ai 대시보드용 묶음(art/): 그 화면은 바깥 주소를 못 읽어 종목 상세를 파일로 함께 올린다 — 내 종목 + 확률이 크게 쏠린 종목 + 거래대금 상위 + 명단 상위(최대 100)
        ic = {k: i for i, k in enumerate(COLS)}; R_ = [r for r in rows if r[ic['c']] is not None]
        pick = [r[0] for r in R_ if 'W' in (r[ic['why']] or '')]
        pv = lambda r: r[ic['p1a']] if r[ic['p1a']] is not None else (r[ic['p1']] if r[ic['p1']] is not None else 0.5)
        pick += [r[0] for r in sorted([r for r in R_ if (r[ic['adv']] or 0) >= 30], key=lambda r: -abs(pv(r) - 0.5))[:45]]
        pick += [r[0] for r in sorted(R_, key=lambda r: -(r[ic['adv']] or 0))[:30]]
        pick += [r[0] for r in sorted([r for r in R_ if r[ic['st_rank']]], key=lambda r: r[ic['st_rank']])[:15]]
        pick = [c for c in dict.fromkeys(pick) if c in web][:100]
        art = os.path.join(a.web, 'art', 's'); os.makedirs(art, exist_ok=True)
        for f_ in glob.glob(os.path.join(art, '*.json')): os.remove(f_)
        for c in pick: open(os.path.join(art, c + '.json'), 'w', encoding='utf-8').write(json.dumps(web[c], ensure_ascii=False, separators=(',', ':')))
        json.dump({'built': made, 'codes': pick}, open(os.path.join(art, 'list.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        log('종목 상세', len(web), '개 →', a.web, '· claude.ai 묶음', len(pick), '개')
    log('끝')
    return 0


def morning(a, rules):
    """통합 결론 아침 값으로 1거래일 '시장 보정' 확률만 다시 낸다(종목 자료·모형은 저녁 것 그대로). 장부에 kind=am 으로 얼림."""
    st = jl(os.path.join(a.sd, 'model_state.json'))
    sp = os.path.join(a.out, 'stockpat.json'); out = jl(sp)
    if not st or not out or not out.get('ok'): log('저녁 모형 상태가 없음 — 끝'); return 0
    O = other_boards(); b2 = np.array(st['b']); base = st['base']; made = now().strftime('%Y-%m-%d %H:%M'); rows = []; pa = {}
    for c, p1 in st['p1'].items():
        m = st['mkt'][c]; vn = O['vnow'][m]
        if vn['base'] != base or 1 not in vn['h'] or vn['h'][1]['p'] is None: continue
        pmk = vn['h'][1]['p'] / 100.0; bt = st['beta'].get(c); bt = bt if bt is not None else 1.0; lp = M.logit(np.array([pmk]))[0]
        f2 = np.array([M.logit(np.array([p1]))[0], M.logit(np.array([(st.get('px1') or {}).get(c) or 0.5]))[0], lp, bt * lp])
        pa[c] = float(M.predict(b2, f2[None, :])[0])
        rows.append({'made': made, 'kind': 'am', 'base': base, 'code': c, 'h': 1, 'p': r_(p1, 4), 'p0': st.get('p0'), 'p_adj': r_(pa[c], 4), 'p_mkt': vn['h'][1]['p'], 'ver': VER})
    n_new = ledger_append(a.sd, rows)
    cols = out['cols']; ic = cols.index('code'); ia = cols.index('p1a')
    for r in out['rows']:
        if r[ic] in pa: r[ia] = r_(pa[r[ic]], 4)
    out['morning'] = {'made': made, 'verdict_built': O.get('vbuilt'), 'stage': O.get('vstage'), 'n': len(pa), 'new': n_new}
    out['verdict'] = {'built': O.get('vbuilt'), 'stage': O.get('vstage'), 'now': {m: {'base': v['base'], 'h': {str(h): x for h, x in v['h'].items()}} for m, v in O['vnow'].items()}}
    s = json.dumps(out, ensure_ascii=False, separators=(',', ':')); open(sp, 'w', encoding='utf-8').write(s)
    if a.web:
        os.makedirs(a.web, exist_ok=True); open(os.path.join(a.web, 'sum.json'), 'w', encoding='utf-8').write(s)
    log('아침 보정', len(pa), '종목 · 장부 새 줄', n_new)
    return 0


if __name__ == '__main__':
    sys.exit(main())

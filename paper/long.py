# 모의투자 연구소 — 12년 일별 사전 시험(2026-12-07 사용자 지시 "최대로 진행"). GitHub Actions(paper-long 워크플로)에서만 돌린다.
#   왜: 1분봉은 약 1년(251일)뿐이라 채점에 쓰는 뒤 구간이 100일이다. 지난 1년은 장중 변동이 하루 2.6%쯤이어서, 그 날 수로는
#       거래당 +0.4~0.5%가 넘는 큰 실력만 운과 구분된다. 일별 신호가 긴 에이전트는 '시가에 사서 종가에 파는' 꼴을 일별 시가·종가로
#       2015년부터 미리 시험할 수 있다(뒤 구간 1,000일 이상).
#   무엇: 에이전트의 방향 함수(dir)를 그대로 쓰고, 그날 KODEX 200(하락 쪽은 KODEX 인버스)의 시가→종가 수익률에서 잠금 규칙의 비용을 뺀다.
#         시각·손절·레버리지 같은 장중 꼴은 일별 자료로 가릴 수 없어 '09:00 진입 · 장 끝 정리 · ETF · 손절 없음'으로 묶고, 방향을 바꾸는 값(기준·순방향/역방향)만 꼴로 본다.
#   주의: 공식 등급은 분봉 기준 그대로다. 이 표는 걸러내는 용도 — 여기서 뒤 구간이 0 이하인 방향 신호는 지난 1년 분봉 성적이 좋아도 그 기간의 쏠림일 가능성이 크다.
#         분봉의 15:15 정리 대신 종가(15:30 단일가)를 쓴다. 지수 시가는 첫 체결이 늦은 종목 때문에 전날 값에 끌려 있어 쓰지 않고, 실제로 살 수 있는 ETF 의 시가를 쓴다.
#   python paper/long.py --pdata _pdata --deriv _deriv/deriv/data [--out docs/paper/data/long.json] [--boards 2700]
import argparse, json, os, sys, time
from datetime import datetime, timedelta, timezone
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from paper.core import Data, RULES, C, tick_etf, jload
from paper import agents as A
from paper import run as R

T0 = '2015-01-02'; CODES = {'K200': '069500', 'INV': '114800'}
LONG_IDS = ['kospi_q', 'kospi_sig', 'kospi_vrp', 'fpanic', 'reentry', 'trend', 'am', 'lab', 'labx', 'reach_eve', 'reach_pre', 'm_prevbig', 'm_clv']      # 같은 대시보드끼리 붙여 둔다(화면 묶음)
FIX = dict(t_in=90000, t_out=A.T_OUT, sl=0, veh='etf', exit='15:15 에 팔기')       # 일별 자료로 가릴 수 없는 장중 꼴은 이 값으로 묶는다


# ---- 분봉 없이 도는 방향 함수(에이전트에 dir 이 없는 일별 신호 — 연구 R-53, 2026-12-27). X.fd = {날짜: (시가, 고가, 저가, 종가, 전일 대비)} — 최근월 선물 주간(futd_hlc).
#      에이전트 정의(paper/mined.py)와 같은 규칙을 일별 값으로 다시 적은 것. 월물이 바뀌는 날의 전 거래일 값은 그날 최근월(만기 월물) 것이라 분봉판과 조금 다를 수 있다.
def _ld_prevbig(X, d, p):
    pv = X.prev.get(d); x = X.fd.get(pv) if pv else None
    if not x or x[3] - x[4] <= 0: return 0, ''
    r = x[4] / (x[3] - x[4]) * 100
    dn = 1 if r >= p['th'] else -1 if r <= -p['th'] else 0
    return A.flip(dn, p), f'전 거래일 선물 등락 {r:+.2f}%'


def _ld_clv(X, d, p):
    pv = X.prev.get(d); x = X.fd.get(pv) if pv else None
    if not x or x[1] <= x[2]: return 0, ''
    cl = (x[3] - x[2]) / (x[1] - x[2])
    dn = 1 if cl >= p['cut'] else -1 if cl <= 1 - p['cut'] else 0
    return A.flip(dn, p), f'전일 종가가 전일 범위의 {cl * 100:.0f}% 자리'


LONG_DIR = {'m_prevbig': _ld_prevbig, 'm_clv': _ld_clv}


def _fix(a):
    """이 에이전트의 꼴을 묶는 값 — LONG_DIR 에이전트는 선물 꼴만 있어 거래 수단(veh)으로 거르지 않는다(시험은 똑같이 ETF·선물로 다시 셈)"""
    return {k: v for k, v in FIX.items() if not (k == 'veh' and a['id'] in LONG_DIR)}


class LongData(Data):
    """분봉 없이 일별 신호만 읽는 창고(방향 함수가 쓰는 것만)"""
    def __init__(s, dates):
        s.notes = []; s.dates = dates
        s.prev = {d: (dates[i - 1] if i else None) for i, d in enumerate(dates)}
        s.nxt = {d: (dates[i + 1] if i + 1 < len(dates) else None) for i, d in enumerate(dates)}
        s.pdata = s.flow_dir = s.theme_dir = s.deriv_dir = None
        s.B = {}                                                # 분봉 없음 — _load_signals 의 늦은 개장 처리(R-57)가 분봉을 보므로 빈 창고를 둔다(없으면 2027-01-02 처럼 멈춤). 여기서는 09:10판을 쓰지 않아 결과에 영향 없음
        s._load_signals(); s._day = {}; s._flow = {}; s._theme = {}; s._flowx = {}


def daily(pdata, k):
    """KODEX 200·인버스 일별 시가·고가·저가·종가(한국투자 원주가). paper-data 가지 bars/daily 에 쌓아 두고 모자란 날만 받는다."""
    from paper.verify import kis_daily
    out = {}; dd = os.path.join(pdata, 'bars', 'daily'); os.makedirs(dd, exist_ok=True); today = (datetime.now(timezone.utc) + timedelta(hours=9)).strftime('%Y-%m-%d'); got = 0
    for nm, code in CODES.items():
        p = os.path.join(dd, code + '.csv')
        try: cur = pd.read_csv(p, dtype={'date': str})
        except Exception: cur = pd.DataFrame(columns=['date', 'o', 'h', 'l', 'c'])
        last = cur['date'].max() if len(cur) else None
        if k is not None and (last is None or last < today):
            new = kis_daily(k, code, (datetime.fromisoformat(last) - timedelta(days=5)).strftime('%Y-%m-%d') if last else T0, today)
            if new:
                add = pd.DataFrame([(d, *v) for d, v in new.items()], columns=['date', 'o', 'h', 'l', 'c'])
                cur = pd.concat([cur, add]).drop_duplicates('date', keep='last').sort_values('date'); cur.to_csv(p, index=False); got += len(add)
        out[nm] = {r.date: (float(r.o), float(r.c)) for r in cur.itertuples() if r.o == r.o and r.c == r.c and float(r.o) > 0}
    return out, got


def cost_pct(px):
    c = C['etf']; return c['fee_pct'] * 2 + c['sell_tax_pct'] + 2 * tick_etf(px) * c['slip_ticks'] / px * 100


def trade(P, d, dn):
    inst = 'K200' if dn > 0 else 'INV'; x = P[inst].get(d)
    if not x: return None
    o, c = x; g = (c / o - 1) * 100; k = cost_pct(o)
    return dict(date=d, net=round(g - k, 4), gross=round(g, 4), cost=round(k, 4), dir=dn)


def futd(deriv):
    """코스피200 최근월 선물 일별 시가(08:45)·종가(15:45) — deriv-research fut_front_daily.csv. 없으면 빈 dict(조용히 건너뜀). R-16(2026-12-08)"""
    try:
        f = pd.read_csv(os.path.join(deriv, 'fut_front_daily.csv'), dtype=str, encoding='utf-8-sig')
        num = lambda v: pd.to_numeric(v.astype(str).str.replace(',', ''), errors='coerce')
        f['d'] = f['TRD_DD'].astype(str).str[:10].str.replace('/', '-'); f['o'] = num(f['TDD_OPNPRC']); f['c'] = num(f['TDD_CLSPRC'])
        f = f[f['TRD_DD'].astype(str).str.contains('주간') & (f['o'] > 0) & (f['c'] > 0)].drop_duplicates('d', keep='first')      # 야간 줄(2009-11~2020-12)이 같은 날짜로 섞여 있음 — 주간만
        return {r.d: (float(r.o), float(r.c)) for r in f.itertuples()}
    except Exception: return {}


def futd_hlc(deriv):
    """최근월 선물 주간 일별 (시가, 고가, 저가, 종가, 전일 대비) — LONG_DIR 방향 함수용. 없으면 빈 dict(그 에이전트는 신호 없음 → '30일 미만'). R-53"""
    try:
        f = pd.read_csv(os.path.join(deriv, 'fut_front_daily.csv'), dtype=str, encoding='utf-8-sig')
        num = lambda v: pd.to_numeric(v.astype(str).str.replace(',', ''), errors='coerce')
        f = f[f['TRD_DD'].astype(str).str.contains('주간')].copy(); f['d'] = f['TRD_DD'].astype(str).str[:10].str.replace('/', '-')
        for k, c in (('o', 'TDD_OPNPRC'), ('h', 'TDD_HGPRC'), ('l', 'TDD_LWPRC'), ('c', 'TDD_CLSPRC'), ('g', 'CMPPREVDD_PRC')): f[k] = num(f[c])
        f = f[(f['c'] > 0) & (f['h'] > 0) & (f['l'] > 0)].drop_duplicates('d', keep='first')
        return {r.d: (float(r.o), float(r.h), float(r.l), float(r.c), float(r.g) if r.g == r.g else 0.0) for r in f.itertuples()}
    except Exception: return {}


def trade_fut(FU, d, dn):
    """같은 날 같은 방향을 선물로(상승 = 매수, 하락 = 매도). 비용 = 수수료 × 2 + 호가 1칸 × 2(잠금 규칙 cost.fut)"""
    x = FU.get(d)
    if not x: return None
    o, c = x; g = dn * (c / o - 1) * 100; cf = C['fut']; k = cf['fee_pct'] * 2 + cf['sell_tax_pct'] + 2 * cf['tick'] * cf['slip_ticks'] / o * 100
    return dict(date=d, net=round(g - k, 4), gross=round(g, 4), cost=round(k, 4), dir=dn)


def trades_of(X, P, a, p, dates):
    out = []
    fn = a.get('dir') or LONG_DIR.get(a['id'])
    for d in dates:
        try: dn = fn(X, d, p)[0]
        except Exception: dn = 0
        if dn:
            t = trade(P, d, dn)
            if t: out.append(t)
    return out


def variants(a):
    """방향을 바꾸는 값만 다른 꼴들(장중 꼴은 FIX 로 묶음)"""
    seen, out = set(), []; fx = _fix(a)
    for p in A.variants(a):
        if any(k in p and p[k] != v for k, v in fx.items()): continue
        key = A.pkey(p)
        if key not in seen: seen.add(key); out.append(p)
    d = dict(a['default']); d.update({k: v for k, v in fx.items() if k in d})
    if A.pkey(d) not in seen: out.insert(0, d)
    return out, d


def years(tr):
    by = {}
    for t in tr: by.setdefault(t['date'][:4], []).append(t['net'])
    return [dict(y=y, n=len(v), mean=R.r3(np.mean(v)), hit=R.r2(100 * np.mean(np.array(v) > 0)), sum=R.r2(np.sum(v))) for y, v in sorted(by.items())]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--pdata', default='_pdata', help='paper-data 가지를 받아 둔 폴더(시험 계산 paper-try 도 이 이름으로 받음)'); ap.add_argument('--deriv', required=True)
    ap.add_argument('--out', default=os.path.join(ROOT, 'docs', 'paper', 'data', 'long.json')); ap.add_argument('--boards', type=int, default=2700, help='장중 도달 확률 판을 다시 계산할 날 수(0 = 하지 않음)')
    a_ = ap.parse_args(); t0 = time.time(); now = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)
    k = None
    try:
        from reach.kis import KIS
        k = KIS(gap=0.3); k = k if k.ok() else None
    except Exception: k = None
    P, got = daily(a_.pdata, k)
    kd = pd.read_csv(os.path.join(a_.deriv, 'k200_long.csv'), encoding='utf-8-sig'); alld = sorted(set(kd['날짜'].astype(str).str[:10]))
    dates = [d for d in alld if d >= T0 and d in P['K200']]
    if len(dates) < 500: print('일별 시세가 모자람', len(dates)); return 1
    X = LongData(dates); notes = []
    if a_.boards:                                               # 장중 도달 확률 16:20판·06:50판의 지난 값(그날 전까지 자료로만 다시 학습)
        try:
            from reach.model import load
            from reach import hits
            tb = time.time(); H = hits.build(load(a_.deriv), n_days=a_.boards, n_sum=20); n = 0
            for r in H['rows']:
                if r['date'] in X.hits and any((b or {}).get('src') == '기록' for b in X.hits[r['date']].values()): continue
                X.hits[r['date']] = {b: x for b, x in (r.get('boards') or {}).items()}; n += 1
            print(f'판 재계산 {n}일 · {time.time() - tb:.0f}초', flush=True)
        except Exception as e:
            notes.append('장중 도달 확률 판의 긴 재계산을 하지 못함: ' + repr(e)[:120]); print(notes[-1], flush=True)
    cutf = RULES['gate']['select_frac']; out = []
    base = {nm: [t for t in (trade(P, d, dn) for d in dates) if t] for nm, dn in (('long', 1), ('short', -1))}
    X.fd = futd_hlc(a_.deriv)
    FU = futd(a_.deriv); base_f = {nm: [t for t in (trade_fut(FU, d, dn) for d in dates) if t] for nm, dn in (('long', 1), ('short', -1))}
    print(f'선물 일별 {len(FU)}일(이 가운데 시험 날짜 {sum(1 for d in dates if d in FU)}일)', flush=True)
    for aid in LONG_IDS:
        a = A.BY_ID[aid]; V, dflt = variants(a)
        res = [(p, trades_of(X, P, a, p, dates)) for p in V]
        uni = sorted({t['date'] for _, tr in res for t in tr})
        if len(uni) < 30: out.append(dict(id=aid, board=a['board'], name=a['name'], n_var=len(V), days=len(uni), note='신호가 난 날이 30일 미만')); continue
        cut = uni[int(len(uni) * cutf)]
        dtr = next(tr for p, tr in res if A.pkey(p) == A.pkey(dflt))
        best = None
        for p, tr in res:
            sel = [t['net'] for t in tr if t['date'] < cut]
            if len(sel) < 20: continue
            x = np.array(sel); m, sd = x.mean(), x.std(ddof=1)
            if m <= 0 or sd <= 0: continue
            s_ = m / (sd / np.sqrt(len(x)))
            if best is None or s_ > best[2]: best = (p, tr, s_)

        def pack(p, tr):
            sel, test = R.split(tr, cut); td = {t['date'] for t in test}
            bl = [t['net'] for t in base['long'] if t['date'] in td]; bs = [t['net'] for t in base['short'] if t['date'] in td]
            unc = A.one_sided(a, p)                                 # 한쪽만 거래하는 꼴: 같은 날이 아니라 뒤 구간 모든 날에 같은 방향으로 산 것과 견줌(잠금 규칙 gate.one_sided)
            if unc:
                dn_ = next((t['dir'] for t in tr), 1)
                bl = [t['net'] for t in base['long'] if t['date'] >= cut] if dn_ > 0 else []; bs = [t['net'] for t in base['short'] if t['date'] >= cut] if dn_ < 0 else []
            rec = [t for t in tr if t['date'] >= dates[-251]]
            return dict(text=R.ptext({k_: v for k_, v in p.items() if k_ not in FIX}) or '고정', all=R.stats(tr), sel=R.stats(sel), test=R.stats(test), p=R.boot_p(test, R.seed_of(aid + 'long')),
                        base=dict(long=R.r3(np.mean(bl)) if bl else None, short=R.r3(np.mean(bs)) if bs else None, uncond=bool(unc)), years=years(tr), recent=R.stats(rec))
        def pack_fut(p, tr):                                    # 같은 방향·같은 날을 선물로 다시 셈(하락 쪽 인버스 ETF 비용이 커서 방향 실력이 묻히는지 보려는 것 — 표시만)
            if not FU: return None
            ft = [t for t in (trade_fut(FU, x['date'], x['dir']) for x in tr) if t]
            if not ft: return None
            sel, test = R.split(ft, cut); td = {t['date'] for t in test}
            unc = A.one_sided(a, p); dn_ = next((t['dir'] for t in ft), 1)
            bl = [t['net'] for t in base_f['long'] if (t['date'] >= cut if unc else t['date'] in td)] if not (unc and dn_ < 0) else []
            bs = [t['net'] for t in base_f['short'] if (t['date'] >= cut if unc else t['date'] in td)] if not (unc and dn_ > 0) else []
            return dict(all=R.stats(ft), sel=R.stats(sel), test=R.stats(test), p=R.boot_p(test, R.seed_of(aid + 'longfut')),
                        base=dict(long=R.r3(np.mean(bl)) if bl else None, short=R.r3(np.mean(bs)) if bs else None, uncond=bool(unc)), years=years(ft))
        info = dict(id=aid, board=a['board'], name=a['name'], n_var=len(V), first=uni[0], last=uni[-1], days=len(uni), cut=cut, default=pack(dflt, dtr))
        info['default']['fut'] = pack_fut(dflt, dtr)
        if best is not None and A.pkey(best[0]) != A.pkey(dflt): info['chal'] = pack(best[0], best[1]); info['chal']['fut'] = pack_fut(best[0], best[1])
        out.append(info)
        dt_ = info['default']['test']
        fq = (info['default'].get('fut') or {}).get('test') or {}
        print(f"{aid:10s} 꼴 {len(V):3d} · 날 {len(uni):4d} · 처음 설정 뒤 구간 {dt_.get('n', 0)}건 평균 {dt_.get('mean')} p {info['default']['p']} · 선물로 {fq.get('n', 0)}건 {fq.get('mean')}" + (f" · 도전자 뒤 구간 {info['chal']['test'].get('n', 0)}건 평균 {info['chal']['test'].get('mean')} p {info['chal']['p']}" if info.get('chal') else ''), flush=True)
    sd_all = float(np.std([t['gross'] for t in base['long']], ddof=1)); sd_rec = float(np.std([t['gross'] for t in base['long'][-251:]], ddof=1))
    res = dict(built=now.strftime('%Y-%m-%d %H:%M KST'), first=dates[0], last=dates[-1], days=len(dates), agents=out,
               base=dict(long=dict(all=R.stats(base['long']), years=years(base['long'])), short=dict(all=R.stats(base['short']), years=years(base['short']))),
               vol=dict(sd_all=R.r2(sd_all), sd_recent=R.r2(sd_rec), note='KODEX 200 시가→종가 하루 수익률의 표준편차(%) — 전체 기간 / 최근 251거래일'),
               notes=['시가에 사서 종가에 파는 꼴만 본다(KODEX 200, 하락 쪽은 KODEX 인버스). 시각·손절·레버리지 꼴은 분봉이 있어야 해서 여기서는 가리지 못한다.',
                      '방향 함수는 모의투자 연구소의 에이전트와 같은 것이다. 꼴은 방향을 바꾸는 값(기준·순방향/역방향)만 다르게 본다. 앞 60% 날짜에서 고른 꼴 1개를 뒤 40% 날짜에서 시험한다.',
                      '연구소 통과 조합·대시보드 신호처럼 지난 자료로 고른 규칙은 고른 기간의 성적이 좋게 보인다. 뒤 구간과 연도별 값을 함께 본다.',
                      '공식 등급과 설정 자동 변경에는 쓰지 않는다(분봉 기준 그대로). 걸러내고 방향을 잡는 용도다.',
                      '선물로 다시 셈(fut, 2026-12-08~): 같은 날·같은 방향을 코스피200 최근월 선물 시가(08:45)→종가(15:45)로 — 하락 쪽 인버스 ETF 비용(호가 1칸이 큼)에 방향 실력이 묻히는지 보는 표시용. 시각이 ETF(09:00→15:30)와 조금 다르다.'] + notes, took=round(time.time() - t0))
    os.makedirs(os.path.dirname(a_.out), exist_ok=True); json.dump(res, open(a_.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f"끝: {dates[0]} ~ {dates[-1]} {len(dates)}일 · 에이전트 {len(out)}개 · 일별 시세 새로 받은 줄 {got} · {time.time() - t0:.0f}초", flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())

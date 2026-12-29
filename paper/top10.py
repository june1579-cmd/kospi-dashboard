# 모의투자 연구소 — '10시 이후 선물' 창의 '상위 10위 종목' 표와 그래프 자료(2026-12-28 사용자 요청 "상위 10위 안에 있는 주식선물, 주식종목, etf 전부 결과 표로 정리하고 그래프까지 볼수 있도록 추가해 매일 업데이트 진행").
#   명단 = 연구 S-1228A 에서 뽑아 고정한 30종목(주식선물 10 · 주식 10 · ETF 10)과 ETF 인버스 짝 3, 그리고 날마다 다시 매기는 '그날 기준 새 10위'(같은 후보 묶음 — 거래대금 기준을 넘은 주식선물 141 · 주식 330 · ETF 161).
#   방법 = 코스피200 선물의 10:00 외국인 신호를 그대로 쓰고(주식·ETF 는 매수하는 날만, ETF 짝은 매도하는 날 인버스 ETF 를 삼), 나오는 법·조건·조합의 셈은 정식 함수(paper/a10p.entry)에 종목의 1분 값을 넣어 얻는다 — 정의를 새로 만들지 않는다.
#   보기 전용: 장부·에이전트·판정·카카오톡과 무관, 주문 없음, 한국투자·KRX 로그인 없음. 그날 1분 값은 lead-data 가지(코스피)와 네이버 공개 분봉(코스닥·ETF — 로그인 없음, 하루 한 번 종목마다 한 번)에서 읽는다.
#   만드는 것 ① paper-top 가지: days/YYYY-MM/날짜.npz(후보 전부의 1분 값) · names.json(후보와 고정 명단) · nets.json(후보 전부의 날마다 종가까지)  ② docs/paper/data/top.json(표) · docs/paper/data/top/<열쇠>.json(종목마다 날짜 그래프와 조건 자료)
#   12-28 부터의 날은 처음 적은 것을 그대로 둔다(뒤에 자료가 고쳐져도 바꾸지 않음).
#   평일 16:50 에 그날 것을 만든다(2026-12-28 사용자 "장마감은 15:30 인데 늦게 하는 이유는?" — 앞서는 20:52). 이때는 lead-data 의 그날 묶음(20:07 부터 받음)이 아직 없어 코스피 종목도 네이버 분봉으로 읽는다.
#     그날 기록이 장 끝까지 올라와 있지 않으면(paper/early10.ready) 그날은 셈하지 않고 20:52 예비 실행에 맡긴다. 코스피200 선물의 그날 기록도 함께 만들어 정식 계산(21:11) 전에 먼저 보인다(paper/early10.write → early.json).
#   2026-12-29 사용자 요청 "10:09 비교할수있도록 … 교차 검증할것이기에 같은 비중을 둬": 결정 시각만 10:09 로 바꾼 같은 값을 함께 만든다 — 종목마다 날짜 자료의 'b'(paper/after10.entry_at) · 표의 'q' · 후보 전부에서 다시 매긴 '새 10위'의 new9.
#   python paper/top10.py --bars _bars/bars --pdata _pdata --flow _flow --theme _theme --deriv _deriv/deriv/data --lead _lead/bars --top _top
import argparse, csv, glob, gzip, json, os, sys, time
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import numpy as np
from paper import a10c as C, a10lib as L, a10p as P, a10r as R, agents as A, early10 as E10
from paper.after10 import FWD9, SFUT_TRY, entry_at
from paper.core import Day

KST = timezone(timedelta(hours=9)); VER = 1; KEEP = 120; KEEP_B = 60; FWD = C.FWD; PICK_TO = '2026-12-24'      # FWD = 2026-12-28(이 날부터가 뽑은 뒤) · PICK_TO = 10위를 뽑은 기간의 끝
G0, NG = 540, 380                                          # 분 눈금 09:00 ~ 15:19 (15:30 종가는 따로 x)
FEE = dict(sf=.02, st=.23, etf=.03); KIND = dict(sf='sfut', st='stock', etf='etf', inv='etf'); TGT = dict(sf='sf', st='sam', etf='sam', inv='sam')
NM = dict(sf='주식선물', st='주식', etf='ETF', inv='ETF 인버스 짝'); UNIT = dict(sf='1계약(10주)', st='100만원', etf='100만원', inv='100만원')
CK = ['나1', '나2', '나3', '나4'] + [f'p{z:g}' for z in L.PULL] + [f'b{z}' for z in L.BACK] + [f'c{i}' for i in range(8)] + [f's{z:g}' for z in P.STOPS] + ['나5']      # 표에 싣는 조건의 차례
B36 = '0123456789abcdefghijklmnopqrstuvwxyz'; r4 = lambda v: None if v is None or v != v else round(float(v), 4); mon = lambda d: d[:7]
hhmm = lambda m: (m // 60) * 100 + m % 60


def tick(p, etf):
    if etf: return 1 if p < 2000 else 5
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim: return t
    return 1000


# ── 1분 값 묶음 ────────────────────────────────────────────────────────────
class Bars:
    """하루 · 후보 전부: o · c = [종목][분 눈금](없으면 −1, 거래 없던 분은 앞 값) · x = 정규장 종가(15:30) · last = 값이 있는 마지막 눈금 · src = K 태양·그림자 묶음(한국투자) / Y 야후(12-24 까지) / N 네이버"""
    def __init__(s, codes, o, c, x, last, src): s.codes, s.o, s.c, s.x, s.last, s.src = list(codes), o, c, x, last, list(src); s.i = {k: j for j, k in enumerate(s.codes)}
    @staticmethod
    def load(p): z = np.load(p, allow_pickle=False); return Bars([str(k) for k in z['codes']], z['o'], z['c'], z['x'], z['last'], [str(k) for k in z['src']])
    def close_by(s, K):
        """종가 단일가가 변동성완화로 2분쯤 늦어진 종목은 15:30 값이 없어 15:19 값이 들어 있다 → KRX 정규장 종가로 바꾼다. 바꾼 종목을 돌려줌(2026-12-28 안랩 412,500 → 410,000)"""
        bad = [c for c in s.codes if K.get(c, 0) > 0 and s.x[s.i[c]] > 0 and K[c] != int(s.x[s.i[c]])]
        for c in bad: s.x[s.i[c]] = K[c]
        return bad
    def save(s, p): os.makedirs(os.path.dirname(p), exist_ok=True); np.savez_compressed(p, codes=np.array(s.codes), o=s.o.astype(np.int32), c=s.c.astype(np.int32), x=s.x.astype(np.int32), last=s.last.astype(np.int16), src=np.array(s.src))
    def ok(s, code):
        j = s.i.get(code)
        if j is None or s.x[j] <= 0 or s.o[j, 601 - G0] <= 0: return None
        return None if abs(s.x[j] / s.o[j, 601 - G0] - 1) > .45 else j      # 하루에 45% 넘게 어긋난 값(액면 분할 따위)은 쓰지 않는다
    def day(s, code, g):
        """정식 계산에 넣는 하루(10:00 부터, 고가·저가는 시가·종가로 — 연구와 같음). 끝 봉 = 15:30 종가"""
        j = s.ok(code)
        if j is None: return None
        k = [i for i in range(600 - G0, int(s.last[j]) + 1) if s.o[j, i] > 0 and s.c[j, i] > 0]; t = np.array([hhmm(G0 + i) * 100 for i in k] + [153000]); o = np.array([s.o[j, i] for i in k] + [s.x[j]], float); c = np.array([s.c[j, i] for i in k] + [s.x[j]], float)
        return Day(t, o, np.maximum(o, c), np.minimum(o, c), c, None, None, KIND[g], name=code, cost=SFUT_TRY if g == 'sf' else None)
    def net(s, code, g, side, m=601):
        """종가까지의 순수익 %(m 분 — 10:01 또는 10:10 — 시가에 한 칸 불리하게 들어가 종가에 한 칸 불리하게 나옴 − 비용)"""
        j = s.ok(code)
        if j is None: return None
        o, x, e = float(s.o[j, m - G0]), float(s.x[j]), g != 'sf' and g != 'st'
        return None if o <= 0 else round(side * ((x - side * tick(x, e)) / (o + side * tick(o, e)) - 1) * 100 - FEE['etf' if e else g], 4)


def grid_of(rows):
    """[(분, 시가, 종가)] → 눈금 배열(거래 없던 분은 앞 값) · 마지막 눈금"""
    o, c = np.full(NG, -1, np.int64), np.full(NG, -1, np.int64); got = {m: (a, b) for m, a, b in rows if G0 <= m < G0 + NG}; last = None; end = -1
    for i in range(NG):
        q = got.get(G0 + i)
        if q: o[i], c[i] = q; last = q[1]; end = i
        elif last is not None: o[i] = c[i] = last
    return o, c, end


KRX = {}
def krx(day):
    """KRX 정규장 종가(저장소 data/after_market/krx_close — 대시보드 갱신이 장 마감 뒤 적음. ETF 는 없음): 종목 → 종가"""
    m = mon(day)
    if m not in KRX:
        KRX[m] = {}; p = os.path.join(ROOT, 'data', 'after_market', 'krx_close', m + '.csv.gz')
        if os.path.exists(p):
            with gzip.open(p, 'rt', encoding='utf-8') as f:
                for r in csv.DictReader(f):
                    try: KRX[m].setdefault(r['date'], {})[r['code']] = int(float(r['close']))
                    except ValueError: pass
    return KRX[m].get(day, {})


def naver(ses, code, day):
    """네이버 공개 분봉(로그인 없음): [(분, 시가, 종가)] 와 정규장 종가(15:30, 변동성완화로 늦어지면 15:32 쯤). 못 받으면 None"""
    d = day.replace('-', '')
    for k in range(4):
        try:
            r = ses.get(f'https://api.stock.naver.com/chart/domestic/item/{code}/minute', params=dict(startDateTime=d + '0900', endDateTime=d + '1535'), timeout=20)
            if r.status_code == 429: time.sleep(8 * (k + 1)); continue
            j = r.json(); break
        except Exception: time.sleep(1.5 * (k + 1))
    else: return None
    rows, x, xm = [], None, 0
    for q in j if isinstance(j, list) else []:
        s = str(q.get('localDateTime') or '')
        if s[:8] != d: continue
        m = int(s[8:10]) * 60 + int(s[10:12])
        try: a, b = float(q['openPrice']), float(q['currentPrice'])
        except (KeyError, TypeError, ValueError): continue
        if 930 <= m <= 935:
            if m >= xm: x, xm = b, m
        elif m < G0 + NG: rows.append((m, a, b))
    return (rows, x) if rows else None


def collect(day, names, lead, say):
    """그날 후보 전부의 1분 값: 코스피 = lead-data 묶음(그날 것이 없으면 네이버), 코스닥·ETF = 네이버"""
    import requests
    ses = requests.Session(); ses.headers['User-Agent'] = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36'
    f = glob.glob(os.path.join(lead, '**', day.replace('-', '') + '.npz'), recursive=True); K = {}
    if f:
        z = np.load(f[0], allow_pickle=False); t = [int(v) for v in z['t']]; w = [t.index(hhmm(G0 + i)) for i in range(NG)]
        for cs, px, op in ((z['codes'], z['px'], z['op']), (z['etf_codes'], z['etf_px'], z['etf_op'])):
            for i, c in enumerate(cs): K[str(c)] = (op[i][w].astype(np.int64), px[i][w].astype(np.int64), int(px[i][-1]))
    codes = sorted(names); n = len(codes); o, c = np.full((n, NG), -1, np.int64), np.full((n, NG), -1, np.int64); x, last, src = np.full(n, -1, np.int64), np.full(n, NG - 1), ['-'] * n; bad = []
    for j, code in enumerate(codes):
        if code in K: o[j], c[j], x[j] = K[code]; src[j] = 'K'; continue
        q = naver(ses, code, day); time.sleep(.18)
        if q is None: bad.append(code); continue
        a, b, end = grid_of(q[0]); o[j], c[j] = a, b; x[j] = int(q[1]) if q[1] else (int(b[-1]) if b[-1] > 0 else -1); src[j] = 'N'
        if j % 100 == 0: say('네이버 분봉', j, '/', n)
    say(day, '1분 값', n, '종목 · 태양·그림자 묶음', src.count('K'), '· 네이버', src.count('N'), '· 못 받음', len(bad), bad[:12]); return Bars(codes, o, c, x, last, src)


# ── 하루의 판단(선물 신호·수급) ───────────────────────────────────────────────
def judge(X, d):
    """정식과 같은 신호와 그날 조건. 신호가 없던 날은 None"""
    fl, sub = A.a10_flow(X, d)
    if fl is None or not len(fl[0]): return None
    v0 = L.sig_at(fl[0], fl[1], stale=L.STALE_SUB if sub else L.STALE_SIG)
    if not v0: return None
    s = 1 if v0 > 0 else -1; o = P.one_day(X, d)
    if o is None: return None
    f9, sb9 = A.a10_flow(X, d, L.T_SIG9); v9 = L.sig_at(f9[0], f9[1], L.T_SIG9, L.STALE_SUB if sb9 else L.STALE_SIG) if f9 is not None and len(f9[0]) else None
    b = dict(v0=None if v9 is None else int(round(v9)), s=0 if not v9 else 1 if v9 > 0 else -1, sub=int(bool(sb9)), fl=f9)
    if b['s']:                                             # 10:09 결정의 그날 조건(연구 S-1229D) — 못 만들면 그날은 나오는 법 셋만
        try: q = P.one_day(X, d, L.TM9); b.update(c=q['c'], J=C.Judge(R.Dy(X, d, b['s'], f9, L.TM9), sb9)) if q else None
        except Exception as e: print(f'::warning::{d} 10:09 조건을 만들지 못함 —', repr(e)[:200], flush=True)
    return dict(d=d, s=s, v0=int(round(v0)), sub=int(bool(sub)), c=o['c'], J=C.Judge(R.Dy(X, d, s, fl), sub), b=b)


def entry9(j, bars, key, meta):
    """10:09 에 정했을 때의 종목 하나 · 하루: None 쉼(신호 없음 · 매도 신호인 날의 주식·ETF) · 0 값 없음 · 아니면 들어가는 시각 넷의 자료(10:10 · 10:15 · 10:20 · 10:25, 쓰일 수 없는 시각은 None)"""
    b, q = j['b'], meta[key]; s, g = b['s'], q['g']
    if not s or not trades(g, s): return None
    gg = 'inv' if g == 'inv' and s < 0 else 'etf' if g == 'inv' else g
    if b.get('J') is not None: return entries(j, bars, codes_of(key, meta, s), gg, L.TM9) or 0
    day = bars.day(codes_of(key, meta, s), gg)
    e = None if day is None else entry_at(day, b['fl'], b['sub'], L.T_SIG9, s, 1 if g == 'inv' else s, TGT[gg], 10 if g == 'sf' else 1)
    if e is None: return 0
    if g != 'sf':
        for z in e['e']: z[3] = int(round(z[2] * 10000))
    return [e, None, None, None]


def need(c, i):
    """들어가는 시각 i 가 쓰일 수 있는 날인가: 그 시각이 되는 늦게 들어가기 조건 가운데 '안 맞음'이 아닌 것이 있어야 함"""
    return i == 0 or any(c[k][0] != 0 for k, n in P.NO.items() if n == i)


def entries(J, bars, code, g, tm=L.TM0):
    """종목 하나의 그날 자료: 들어가는 시각 넷의 entry(쓰일 수 없는 시각은 None). 주식·ETF 의 금액 = 100만원어치, 주식선물 = 1계약(10주). tm = 결정 시각 묶음(비우면 10:00)"""
    b = bars.day(code, g)
    if b is None: return None
    if tm is not L.TM0: J = J['b']
    tg = TGT[g]; j = J['J']; keep = j.D.days[tg]; j.D.days[tg] = b
    try: t = [P.entry(j, tg, 10 if g == 'sf' else 1, q, **({'ps': 1} if g == 'inv' else {})) if need(J['c'], i) else None for i, q in enumerate(P.t_ins(tm))]
    finally: j.D.days[tg] = keep
    if t[0] is None: return None
    if g != 'sf':
        for e in t:
            for q in (e or {}).get('e', []): q[3] = int(round(q[2] * 10000))
    return t


def same(a, b):
    """앞에 적은 자료(a)에 있던 것이 새 자료(b)에도 모두 그대로인가(새 조건 때문에 나온 자리가 하나 늘어난 것은 같은 것으로 본다)"""
    if len(a) != len(b): return False
    for p, q in zip(a, b):
        if p is None: continue                                 # 앞에는 쓰일 수 없어 비워 두었던 시각
        if q is None or any(p[k] != q[k] for k in ('p', 'r', 'l')) or p['e'][-1] != q['e'][-1]: return False
        if any(k not in q['x'] or q['e'][q['x'][k][0]] != p['e'][v[0]] or q['x'][k][1:] != v[1:] for k, v in p['x'].items()): return False
        if set(q['x']) - set(p['x']) - {'나5'}: return False
    return True


def pack(t):
    """표용 줄임: 시각마다 [나온 자리의 순수익(만분의 1 %) …, 조건 차례대로 자리 번호 글자] — 안 걸린 조건은 '.'"""
    return [0 if e is None else [[int(round(q[2] * 10000)) for q in e['e']], ''.join(B36[e['x'][k][0]] if k in e['x'] else '.' for k in CK)] for e in t]


def closes(bars, code):
    """그래프용 1분 종가: [첫 값, 앞 분과의 차이 …](09:00 부터 마지막 눈금까지) · 종가"""
    j = bars.i[code]; v = [int(q) for q in bars.c[j][:int(bars.last[j]) + 1]]; k = next(i for i, q in enumerate(v) if q > 0); v = v[k:]
    return dict(m0=G0 + k, c=[v[0]] + [b - a for a, b in zip(v, v[1:])], x=int(bars.x[j]))


def codes_of(key, meta, s):
    """그날 사는 종목: 짝은 매수하는 날 레버리지·매도하는 날 인버스"""
    q = meta[key]; return q['code'] if q['g'] != 'inv' or s > 0 else q['inv']


def trades(g, s): return g in ('sf', 'inv') or s > 0


def bundle(out):
    """종목 파일을 하나로(claude.ai 게시용 — main 에는 넣지 않고 paper-top 가지의 top_b.json 에 둠). 표에 있는 종목만, 최근 KEEP_B 거래일"""
    base = os.path.join(ROOT, 'docs', 'paper', 'data'); T = json.load(open(os.path.join(base, 'top.json'), encoding='utf-8')); use = set(T['days'][-KEEP_B:]); B = {}
    for k in T['names']:
        j = json.load(open(os.path.join(base, 'top', k + '.json'), encoding='utf-8')); B[k] = dict(j, d={d: v for d, v in j['d'].items() if d in use})
    json.dump(B, open(out, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), allow_nan=False); print('묶음', len(B), '종목 ·', len(use), '일 ·', os.path.getsize(out) // 1024, 'KB')


def main():
    if '--bundle' in sys.argv: return bundle(sys.argv[sys.argv.index('--bundle') + 1])
    ap = argparse.ArgumentParser()
    for q in ('bars', 'pdata', 'flow', 'theme', 'deriv', 'lead', 'top'): ap.add_argument('--' + q, required=True)
    ap.add_argument('--out', default=os.path.join(ROOT, 'docs', 'paper', 'data')); ap.add_argument('--no-collect', action='store_true'); a = ap.parse_args(); t0 = time.time(); say = lambda *x: print(f'[{time.time() - t0:5.0f}초]', *x, flush=True)
    from paper.core import Data
    now = datetime.now(KST); X = Data(a.bars, a.pdata, a.flow, a.theme, a.deriv, a.lead); say('정식 자료 읽음')
    N = json.load(open(os.path.join(a.top, 'names.json'), encoding='utf-8')); names = N['names']; fix = N['fix']; pairs = {k: v for k, v in N['pairs'].items()}
    today = now.strftime('%Y-%m-%d'); mi = now.hour * 60 + now.minute; last_ok = today if mi >= 16 * 60 else (now - timedelta(days=1)).strftime('%Y-%m-%d')      # 장이 끝난 날까지만
    if last_ok == today and now.weekday() < 5:
        ok, why = E10.ready(X, today); say(today, '자료:', why)
        if not ok and mi < 20 * 60 + 30: last_ok = (now - timedelta(days=1)).strftime('%Y-%m-%d'); print(f'::warning::{today} 것은 아직 셈하지 않음 — {why}. 20:52 예비 실행이 넣음', flush=True)
    try: E10.write(X, [d for d in X.dates if d <= last_ok], now, a.out, say)
    except Exception as e: print('::warning::코스피200 선물 먼저 보이기 자료를 만들지 못함(표는 그대로 계산) —', repr(e)[:400], flush=True)
    JD = [j for j in (judge(X, d) for d in sorted(X.B['fut']) if A.A10_FROM <= d <= last_ok) if j]; say('신호가 있던 날', len(JD), JD[0]['d'], '~', JD[-1]['d'])
    od = json.load(open(os.path.join(ROOT, 'docs', 'paper', 'data', 'after10.json'), encoding='utf-8')); off, off9 = ({q['d']: q['side'] for q in t[0]['days']} for t in (od['targets'], (od.get('b') or {}).get('targets') or [dict(days=[])]))
    dif = [j['d'] for j in JD if j['d'] in off and off[j['d']] != j['s']] + ['10:09 ' + j['d'] for j in JD if j['d'] in off9 and off9[j['d']] != j['b']['s']]
    if dif: raise SystemExit(f'정식 기록과 방향이 다른 날 {dif} — 멈춤')
    path = lambda d: os.path.join(a.top, 'days', mon(d), d + '.npz'); BD = {}
    for j in JD:
        if not os.path.exists(path(j['d'])):
            if a.no_collect or (now - datetime.fromisoformat(j['d'] + 'T00:00:00+09:00')).days > 6: say('1분 값 없음(받을 수 있는 기간 지남)', j['d']); continue
            b = collect(j['d'], names, a.lead, say)
            if sum(q != '-' for q in b.src) < .9 * len(names): raise SystemExit(f"{j['d']} 1분 값을 90% 넘게 받지 못함 — 다음 실행에서 다시")
            b.save(path(j['d']))
        BD[j['d']] = Bars.load(path(j['d'])); bad = BD[j['d']].close_by(krx(j['d']))
        if bad: say(j['d'], '종가를 KRX 정규장 종가로 바꾼 종목', [names[c]['nm'] for c in bad][:8])
    JD = [j for j in JD if j['d'] in BD]; DS = [j['d'] for j in JD]; SD = [j['s'] for j in JD]
    # ── 후보 전부의 종가까지(순위용). 12-28 부터는 처음 적은 값을 그대로
    npath = os.path.join(a.top, 'nets.json'); old = json.load(open(npath, encoding='utf-8')) if os.path.exists(npath) else dict(days={}); nets = dict(ver=VER, days={})
    for j in JD:
        d, s = j['d'], j['s']; b = BD[d]
        if d >= FWD and d in old['days'] and old['days'][d]['s'] == s: nets['days'][d] = old['days'][d]; continue
        nets['days'][d] = dict(s=s, v0=j['v0'], **{g: {c: b.net(c, g, s) for c, q in names.items() if g in q['g']} for g in ('sf', 'st', 'etf') if trades(g, s)})
    nets['days9'] = {}                                     # 10:09 결정의 같은 값. 12-29 부터는 처음 적은 값을 그대로
    for j in JD:
        d, s = j['d'], j['b']['s']
        if d >= FWD9 and d in (old.get('days9') or {}): nets['days9'][d] = old['days9'][d]; continue
        if s: nets['days9'][d] = dict(s=s, v0=j['b']['v0'], **{g: {c: BD[d].net(c, g, s, 610) for c, q in names.items() if g in q['g']} for g in ('sf', 'st', 'etf') if trades(g, s)})
    def rank(g, ds, k='days'):                             # 그날까지 모두 값이 있는 후보의 합계 차례
        use = [nets[k][d][g] for d in ds if g in nets[k].get(d, {})]; S = {c: sum(u[c] for u in use) for c in (use[0] if use else {}) if all(u.get(c) is not None for u in use)}
        return sorted(S, key=lambda c: (-S[c], c)), S
    new, prev, cnt = {}, {}, {}
    for g in ('sf', 'st', 'etf'):
        R1, S1 = rank(g, DS); R0, _ = rank(g, DS[:-1]); new[g] = R1[:10]; prev[g] = {c: R0.index(c) + 1 if c in R0 else None for c in R1[:10]}; cnt[g] = len(R1)
        rk = {c: i + 1 for i, c in enumerate(R1)}; prev[g + '_fix'] = {c: rk.get(c) for c in fix[g]}
    new9, prev9 = {}, {}
    for g in ('sf', 'st', 'etf'): R1, _ = rank(g, DS, 'days9'); R0, _ = rank(g, DS[:-1], 'days9'); new9[g] = R1[:10]; prev9[g] = {c: R0.index(c) + 1 if c in R0 else None for c in R1[:10]}
    say('새 10위', {g: [names[c]['nm'] for c in new[g]][:4] for g in new}, '· 10:09', {g: [names[c]['nm'] for c in new9[g]][:4] for g in new9})
    # ── 종목마다 날짜 자료
    meta = {}
    for g in ('sf', 'st', 'etf'):
        for c in dict.fromkeys(fix[g] + new[g] + new9[g]): meta[f'{g}_{c}'] = dict(nr9=new9[g].index(c) + 1 if c in new9[g] else None, pr9=prev9[g].get(c), g=g, code=c, nm=names[c]['nm'], mk=names[c]['mk'], am=names[c]['am'], yr=(names[c].get('yr') or {}).get(g), fr=fix[g].index(c) + 1 if c in fix[g] else None, nr=new[g].index(c) + 1 if c in new[g] else None, pr=prev[g].get(c), rk=prev[g + '_fix'].get(c))
    for k, v in pairs.items(): meta['inv_' + k] = dict(g='inv', code=k, inv=v['inv'], nm=v['nm'], nml=v['nml'], nmi=v['nmi'], mk='ETF', fr=v['fr'], yr=v.get('yr'))
    os.makedirs(os.path.join(a.out, 'top'), exist_ok=True); use = DS[-KEEP:]; TOP = {}; redo = 0
    for key, q in meta.items():
        f = os.path.join(a.out, 'top', key + '.json'); was = json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {}; was = was.get('d') or {} if was.get('ver') == VER else {}; D = {}; row = []; row9 = []; late9 = []
        for j in JD:
            d, s, g = j['d'], j['s'], q['g']
            if d not in use: continue
            w9 = was.get(d, {}) if d >= FWD9 and 'b' in was.get(d, {}) else None      # 12-29 부터는 처음 적은 것 그대로(b = 10:10 에 들어간 것, bt = 늦게 들어가는 세 시각)
            t9 = entry9(j, BD[d], key, meta) if w9 is None else w9['b'] and [w9['b']] + (w9.get('bt') or [None] * 3); e9 = t9[0] if t9 else t9; row9.append(e9 if not e9 else pack([e9])[0]); late9.append(pack(t9[1:]) if t9 and any(t9[1:]) else 0)
            if not trades(g, s):                           # 10:00 은 쉰 날 — 10:09 에 거래했으면 그 자료만 적는다
                row.append(None)
                if e9: D[d] = dict(t=None, **closes(BD[d], codes_of(key, meta, j['b']['s'])), src=BD[d].src[BD[d].i[codes_of(key, meta, j['b']['s'])]], b=e9, bt=t9[1:])
                continue
            c = codes_of(key, meta, s); cb = codes_of(key, meta, j['b']['s'] or s); t = entries(j, BD[d], c, 'inv' if g == 'inv' and s < 0 else 'etf' if g == 'inv' else g)
            if d >= FWD and d in was:                      # 처음 적은 것을 그대로(다시 계산해 달라졌으면 수만 센다)
                D[d] = dict(was[d]); t2 = None if t is None else json.loads(json.dumps(t))
                if t2 != was[d]['t']:
                    if t2 and 'n5' not in was[d] and same(was[d]['t'], t2): D[d]['t'] = t2      # 10:15 조건(S-1229C)이 없던 때 적은 날 — 적혀 있던 것은 모두 같고 새 조건만 늘었다
                    else: redo += 1
                if t2 == D[d]['t']: D[d]['n5'] = 1
            elif t is None: row.append(0); continue        # 값이 없는 날(확인 불가)
            else: D[d] = dict(t=t, n5=1, **closes(BD[d], c), src=BD[d].src[BD[d].i[c]])
            D[d]['b'] = e9
            if t9: D[d]['bt'] = t9[1:]
            if cb != c and e9: D[d]['cb'] = {k: v for k, v in closes(BD[d], cb).items()}      # 짝: 두 시각의 방향이 달라 산 ETF 가 다르면 그 ETF 의 1분 종가도
            row.append(pack(D[d]['t']))
        TOP[key] = dict({k: v for k, v in q.items() if v is not None}, p=row, q=row9, q2=late9); json.dump(dict(ver=VER, k=key, **{k: q[k] for k in ('g', 'code', 'nm') if k in q}, d=D), open(f, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    for f in glob.glob(os.path.join(a.out, 'top', '*.json')):      # 새 10위에서 빠진 종목의 파일은 비워 둔다(지우지 않음 — 화면은 표에 있는 것만 읽음)
        k = os.path.basename(f)[:-5]
        if k not in meta and os.path.getsize(f) > 200: json.dump(dict(ver=VER, k=k, d={}, out=DS[-1]), open(f, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(nets, open(npath, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    doc = dict(built=now.strftime('%Y-%m-%d %H:%M KST'), ver=VER, study='S-1228A', pick=[N['pick'][0], N['pick'][1]], fwd=FWD, last=DS[-1], days=use, side=[j['s'] for j in JD if j['d'] in use], b=dict(tm='10:09', tin='10:10', fwd=FWD9, side=[j['b']['s'] for j in JD if j['d'] in use], v0=[j['b']['v0'] for j in JD if j['d'] in use], sub=[j['d'] for j in JD if j['b']['sub'] and j['d'] in use], tins=[R.hm(t) for t in P.t_ins(L.TM9)], c={j['d']: j['b'].get('c') for j in JD if j['d'] in use}), v0=[j['v0'] for j in JD if j['d'] in use], c={j['d']: j['c'] for j in JD if j['d'] in use}, ck=CK, tin=[R.hm(t) for t in P.T_INS], b36=B36,
               g=[dict(id=g, nm=NM[g], unit=UNIT[g], tg=TGT[g], both=int(g in ('sf', 'inv')), n=cnt.get(g), min=None if g == 'inv' else N['min'][g], fix=[f'{g}_{c}' for c in (fix[g] if g != 'inv' else pairs)], new=[f'{g}_{c}' for c in new.get(g, [])], new9=[f'{g}_{c}' for c in new9.get(g, [])]) for g in ('sf', 'st', 'etf', 'inv')], names=TOP, redo=redo)
    json.dump(doc, open(os.path.join(a.out, 'top.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    say('끝 — 날', len(DS), '· 종목', len(meta), '· 표 자료', os.path.getsize(os.path.join(a.out, 'top.json')) // 1024, 'KB · 종목 자료', sum(os.path.getsize(p) for p in glob.glob(os.path.join(a.out, 'top', '*.json'))) // 1024, 'KB · 다시 계산하면 달라지는 날', redo)


if __name__ == '__main__': main()

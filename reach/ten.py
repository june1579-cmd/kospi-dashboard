# 장중 도달 확률 — 「10:00 이후 예측」 칸 · 2026-12-28 사용자 요청 "선물 10:00 기법을 추가로 이용한 10:00 이후 예측 칸 추가"
#   고른 답: 합치지 않고 나란히 · 오를·내릴 확률 + 10:00 뒤 경로와 범위 + 신호를 거두는 조건 + 날짜별 맞음·틀림 · 예측은 10:00 에 고정하고 진행만 실시간 · 예측 그래프 바로 아래(웹판·claude.ai 판)
# 왼쪽(m) = 10:00판 예측: reach/path.py 의 10:00판 선·띠를 10:00 값 기준으로 옮긴 것 + 10:00판이 낸 '지금보다 높게 끝날 확률'(없던 날은 띠에서 셈).
# 오른쪽(g) = 선물 10:00 신호: 모의투자 연구소 「10시 이후 선물」 판과 같은 정의(paper/a10lib.py) — 10:00:00 앞 마지막 코스피200 선물 외국인 누적 순매수의 부호, 2분 넘게 끊겼으면 없음.
#   확률 = 그 전날까지 같은 신호가 맞은 비율(깎거나 합치지 않음 — 사용자 결정), 경로·범위 = 그 전날까지 신호 날들의 실제 움직임을 신호 쪽으로 맞춰 놓은 것의 가운데값과 10~90%.
# 거두는 조건 = 연구소의 두 나오는 법(고점에서 1.5% 꺾임 · 외국인 선물 700계약 반대). 여기서 새로 셈하지 않는다 — 지난 날은 연구소 정식 기록, 그날은 웹판이 연구소 실시간 채널(paper)을 듣는다.
# 본 그래프·10:00판·실험 등록부(x_f10)·모의투자 장부는 건드리지 않는다. 한국투자 조회도 늘지 않는다(이미 받는 5초 기록을 읽기만).
#   now_sig  : 10:00판을 계산할 때(reach/intra.py) 그날 신호 값을 읽음 → b1000.json 의 f10
#   today    : 판을 그릴 때(reach/path.py draw) 그날 예측을 한 번 만들어 path.json·path_log 의 ten 에 고정
#   push     : 막 만든 그날 예측을 중계소의 따로 둔 채널(reach10)로 하루 한 번 보냄(reach/flow.py 가 뒤에서 따로 부름) — 웹판 배포가 10분쯤 걸려서. 실패해도 배포되면 그대로 보임
#   prep·attach·finish : 저녁 학습(reach/path.py fit)이 지난 날 채점과 날짜별 기록(docs/reach/data/ten.json)을 만듦
import csv, glob, hashlib, hmac, json, math, os, time, urllib.request
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'docs', 'reach', 'data'); FILE = os.path.join(OUT, 'ten.json'); LOGD = os.path.join(OUT, 'path_log')
LAB = os.path.join(ROOT, 'docs', 'paper', 'data', 'after10.json'); EARLY = os.path.join(ROOT, 'docs', 'paper', 'data', 'early.json')
RELAY = 'https://kospi-rt-relay.june1579.workers.dev'
T_SIG, STALE = 36000, 120                                  # 10:00:00 · 신호 값이 이보다 오래됐으면 없음(연구소 a10lib 와 같은 값)
CL = {'S': ('reg', '1530'), 'F': ('day', '1545')}          # 대상마다 구간과 종가 시각
MIN_N, MIN_P, LAST = 5, 10, 10                             # 지난 신호 날이 MIN_N 보다 적으면 경로·범위를, MIN_P 보다 적으면 비율(%)을 내지 않음(3일 중 3일을 100%로 적지 않게) · '최근 며칠'의 날 수
FWD, START = '2026-12-28', '2026-12-29'                    # 연구소가 규칙을 정한 뒤 처음 맞은 거래일(그 앞은 규칙을 찾을 때 이미 본 날) · 이 칸을 10:00 에 실제로 내기 시작한 날
PULL, BACK = '1.5', '700'                                  # 연구소 기본 크기(after10.json 의 pull0·back0)
r2 = lambda v: None if v is None or v != v else round(float(v), 2)


def _j(p):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return None


def late_days():
    """개장이 09:00 보다 늦은 날 {날짜: [정규장 개장, 파생 개장]} — pkg/holidays_kr.json short_sessions(예: 2027-01-04 10:00 · 09:45). 표를 못 읽으면 빈 묶음(평소대로).
    2027-01-02 사용자 승인 U-1230-2: 그날의 10:00 신호는 평소 75분치가 아니라 개장 뒤 몇 분치라 뜻이 다르다 — 예측은 그대로 내되 '보류'로 적고, 맞은 날·평균 차이와 뒷날의 비율·경로에는 넣지 않는다"""
    out = {}
    for x in (_j(os.path.join(ROOT, 'pkg', 'holidays_kr.json')) or {}).get('short_sessions') or []:
        o = str(x.get('open') or '')
        if len(o) == 5 and o > '09:00': m = int(o[:2]) * 60 + int(o[3:]) - 15; out[str(x.get('date'))] = [o, str(x.get('deriv_open') or f'{m // 60:02d}:{m % 60:02d}')]
    return out


HOLD = late_days()


# ------------------------------------------------------------------ 그날 10:00 의 신호 값
def _sec(s): return int(s[:2]) * 3600 + int(s[3:5]) * 60 + int(s[6:8])


def now_sig(d, base=None, relay=RELAY, tries=2, wait=6.0):
    """오늘 10:00 의 외국인 선물 누적(계약). 이 작업이 5초마다 적는 기록(flow/날짜.csv)에서 읽고, 없을 때만 연구소 실시간 채널의 값을 한두 번 읽어 본다. 못 받으면 v0=None 과 까닭(값을 지어내지 않음)"""
    why = []; p = os.path.join(base or os.environ.get('REACH_FLOW_DIR', os.path.join(ROOT, '_flow')), 'flow', d[:7], d + '.csv')
    try:
        best = None
        with open(p, encoding='utf-8') as f:
            for r in csv.DictReader(f):
                ts = r.get('ts') or ''
                if len(ts) == 8 and '09:57:00' < ts < '10:00:00' and r.get('f_frgn_ntby_qty') not in (None, '') and (best is None or ts >= best['ts']): best = r
        if best and T_SIG - _sec(best['ts']) <= STALE:
            n = lambda c: None if best.get(c) in (None, '') else int(round(float(best[c])))
            return dict(v0=n('f_frgn_ntby_qty'), bq=n('f_frgn_shnu_vol'), sq=n('f_frgn_seln_vol'), t=best['ts'], src='5초 기록')
        why.append('5초 기록에 10:00 앞 2분 안의 값이 없음')
    except Exception as e: why.append(f'5초 기록을 못 읽음({type(e).__name__})')
    for i in range(tries):
        try:
            a = (json.loads(urllib.request.urlopen(urllib.request.Request(relay + '/last?ch=paper', headers={'User-Agent': 'reach-ten'}), timeout=6).read()) or {}).get('a10') or {}
            if a.get('date') == d and a.get('v0') is not None:
                v = a.get('v10') or [None, None]; return dict(v0=int(a['v0']), bq=v[0], sq=v[1], src='연구소 실시간 채널', **({'sub': 1} if a.get('sub') else {}))
            if a.get('date') == d and a.get('ph') == 'none': why.append('연구소 채널도 기록 없음'); break
            why.append('연구소 채널에 오늘 신호가 아직 없음')
        except Exception as e: why.append(f'연구소 채널을 못 읽음({type(e).__name__})')
        if i < tries - 1: time.sleep(wait)
    return dict(v0=None, why='10:00의 외국인 선물 기록을 받지 못함', detail=' · '.join(why)[:200])


# ------------------------------------------------------------------ 지난 날의 신호와 움직임
def _exits(x):
    """연구소 기록의 나온 때: {pull·back: [나온 시각, 기준이 된 고점(가장 많았던 때)의 시각, 그 값]} — 종가까지 간 것은 빈칸"""
    o = {}
    for k, z in (('pull', PULL), ('back', BACK)):
        e = ((x or {}).get(k) or {}).get(z)
        if e and len(e) >= 7 and e[4] != 'c': o[k] = [e[0], e[5], e[6]]
    return o


def signals():
    """{날짜: v0 · bq · sq · sub(분 기록으로 대신한 날) · ex(나온 때)} — 연구소 정식 기록 → 그날 먼저 낸 기록(16:50) → 이 칸이 10:00 에 적어 둔 값. 0 이거나 기록이 없는 날은 넣지 않는다"""
    A = {}; q = _j(LAB) or {}
    for d, v in (q.get('sig') or {}).items():
        if v: A[d] = dict(v0=int(v))
    for d, v in (q.get('sub') or {}).items():
        if v: A[d] = dict(v0=int(v), sub=1)
    for d, v in (q.get('vol10') or {}).items():
        if d in A and v: A[d].update(bq=v[0], sq=v[1])
    for r in next((t.get('days') or [] for t in q.get('targets') or [] if t.get('id') == 'fut'), []):
        if r['d'] in A: A[r['d']]['ex'] = _exits(r.get('x'))
    e = _j(EARLY) or {}; d = e.get('d')
    if d and d not in A and (e.get('sig') or e.get('sub')):
        A[d] = dict(v0=int(e.get('sig') or e['sub']), ex=_exits((e.get('rec') or {}).get('x')), **({} if e.get('sig') else {'sub': 1}))
        if e.get('vol10'): A[d].update(bq=e['vol10'][0], sq=e['vol10'][1])
    for f in glob.glob(os.path.join(LOGD, '*.json')):
        t = (_j(f) or {}).get('ten') or {}; s = t.get('sig') or {}
        if t.get('src') == '기록' and s.get('v0') and t.get('d') and t['d'] not in A: A[t['d']] = {k: s[k] for k in ('v0', 'bq', 'sq', 'sub') if k in s}
    return A


def moves(P, bars=None, days=()):
    """10:00 값에서 그 시각까지의 움직임(%): {S·F: 날짜 × 시각}. 선물 만기일은 15:20 에 끝나 경로 표에 없으므로 1분봉에서 직접 읽고, 끝난 뒤는 마지막 값으로 둔다(맞음·틀림에서 빠지지 않게).
    선물 종가는 15:45 동시호가 값(1분봉의 마지막) — 경로 표의 15:45 칸은 그 직전 값이라 종가와 조금 다르다(12/29: 801.52 와 802.45). 연구소도 동시호가 값을 종가로 쓴다"""
    from reach.path import G
    out = {}
    for I, (sg, te) in CL.items():
        ts = [t for t in G[I][sg] if t > '1000']; a = P[I + '1000'].to_numpy(float); X = P.reindex(columns=[I + t for t in ts]).to_numpy(float)
        out[I] = pd.DataFrame(100 * ((1 + X / 100) / (1 + a[:, None] / 100) - 1), index=P.index, columns=ts)
    F = out['F']; ds = {d for d in days if d in F.index}; px = {}
    if bars and ds:
        from reach.intra import rd_bars
        f = rd_bars(bars, 'fut')
        for d, g in f[f.date.isin(ds)].groupby('date'):
            if len(g) < 200: continue
            tt, cc = g.time.to_numpy(str), g.c.to_numpy(float); i0 = int(np.searchsorted(tt, '100000')) - 1
            if i0 < 0 or tt[-1] < '150000': continue
            if F.loc[d].isna().all(): F.loc[d] = [100 * (cc[max(int(np.searchsorted(tt, t + '00')) - 1, i0)] / cc[i0] - 1) for t in F.columns]; px[d] = float(cc[i0])
            elif tt[-1] >= '154500': F.loc[d, F.columns[-1]] = 100 * (cc[-1] / cc[i0] - 1)
    return out, px


def wilson(h, n, z=1.96):
    """맞은 비율의 95% 범위(%) — 날이 적을수록 넓다"""
    p = h / n; c = (p + z * z / (2 * n)) / (1 + z * z / n); w = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(100 * (c - w)), round(100 * (c + w))]


def stat(M, sig, before=None):
    """before 앞의 신호 날들만으로: 날 수 · 맞은 날 · 최근 · 신호 쪽으로 맞춘 움직임의 10·50·90%"""
    out = {}
    for I in 'SF':
        X = M[I]; te = X.columns[-1]; ds = [d for d in sorted(sig) if d not in HOLD and (before is None or d < before) and d in X.index and X.loc[d, te] == X.loc[d, te]]
        if not ds: continue
        Z = X.loc[ds].to_numpy(float) * np.array([1.0 if sig[d]['v0'] > 0 else -1.0 for d in ds])[:, None]; ok = (Z[:, -1] > 0).astype(int); n, h = len(ds), int(ok.sum())
        o = dict(n=n, h=h, r=[int(ok[-LAST:].sum()), min(LAST, n)], ci=wilson(h, n), last=ds[-1])
        if n >= MIN_N: o['q'] = np.round(np.nanquantile(Z, (0.1, 0.5, 0.9), axis=0), 3).tolist()
        out[I] = o
    return out


# ------------------------------------------------------------------ 하루치 예측
def _up(q10, q50, q90):
    """띠에서 셈한 '10:00 값보다 높게 끝날 확률'(위·아래 폭이 다른 정규분포로 봄)"""
    s = (q50 - q10) / 1.2816 if q50 > 0 else (q90 - q50) / 1.2816
    return 50.0 if s <= 0 else 100 * (1 - 0.5 * (1 + math.erf((0 - q50) / s / math.sqrt(2))))


def build(d, src, f, a, px, up, st, built):
    """f = 신호 값(now_sig 꼴), a = 그날 10:00판 선(전날 종가 대비 %), px = {대상: (10:00 값, 전날 종가 대비 %)}, up = {대상: 10:00판이 낸 확률}, st = 그 전날까지의 stat"""
    v0 = (f or {}).get('v0'); s = 0 if not v0 else (1 if v0 > 0 else -1)
    T = dict(d=d, src=src, built=built, sig={**{k: v for k, v in (f or {}).items() if v is not None and k not in ('ex', 'detail')}, 'side': s}, **({'hold': HOLD[d]} if d in HOLD else {}))
    for I in 'SF':
        p0, a0 = px.get(I) or (None, None); sg = next((x for x in (a or {}).get(I) or [] if x['seg'] == CL[I][0]), None)
        if a0 is None or a0 != a0: continue
        o = dict(p0=r2(p0), a=round(float(a0), 4))
        if sg:
            rel = lambda v: [r2(100 * ((1 + x / 100) / (1 + a0 / 100) - 1)) for x in v]
            m = dict(q10=rel(sg['q10']), q50=rel(sg['q50']), q90=rel(sg['q90'])); u = (up or {}).get(I)
            m['up'] = round(float(u), 1) if u is not None else round(_up(m['q10'][-1], m['q50'][-1], m['q90'][-1]), 1)
            if a.get('use'): m['use'] = a['use']
            o.update(t0=sg['t'][0], n=len(sg['t']), m=m)
        g = (st or {}).get(I)
        if s and g:
            hit = 100 * g['h'] / g['n']; x = dict(n=g['n'], h=g['h'], r=g['r'], ci=g['ci'], **({'up': round(hit if s > 0 else 100 - hit, 1)} if g['n'] >= MIN_P else {}))
            if g.get('q'):
                lo, md, hi = g['q'] if s > 0 else [[-v for v in g['q'][k]] for k in (2, 1, 0)]
                x.update(q10=[r2(v) for v in lo], q50=[r2(v) for v in md], q90=[r2(v) for v in hi]); o.setdefault('t0', '1005'); o.setdefault('n', len(md))
            o['g'] = x
        if 'm' in o or 'g' in o: T[I] = o
    return T if 'S' in T or 'F' in T else None


def _bup(b):
    """10:00판 파일(기록)의 '지금보다 높게 끝날 확률': {S·F: %}"""
    o = {}
    for x in (b or {}).get('extra') or []:
        if x.get('p') is not None and '종가 예상' in str(x.get('name')): o['S' if str(x['name']).startswith('현물') else 'F'] = x['p']
    return o


def today(d, st, b, a, old, built):
    """그날 예측(10:00판이 나온 때 한 번). 이미 낸 것이 있으면 그대로 돌려준다 — 고정"""
    if old and old.get('src') == '기록': return old
    if not b or not a: return None
    rp = b.get('ref_price') or {}; px = {}
    for I in 'SF':
        n, c = rp.get(I + '_n'), rp.get(I + '_c')
        if n and c: px[I] = (n, 100 * (n / c - 1))
    f = b.get('f10') or dict(v0=None, why='10:00 신호 값을 읽지 못함')
    T = build(d, '기록', f, a, px, _bup(b), st, built)
    if T: T['asof'] = b.get('asof')
    return T


def push(relay=RELAY, test=False, tries=3):
    """막 만든 오늘 예측을 웹판에 바로 알림 — 웹판 배포는 목록의 다른 작업이 끝날 때라 12/28 에는 10:09 에야 되었다. 중계소의 따로 둔 채널(reach10)에 글 하나만 보내고 끊는다.
    한국투자 조회·접속 없음. 실패해도 예측은 이미 저장돼 있어 배포되면 보인다. 열쇠는 찍지 않는다(오류도 종류 이름만). test = 길만 시험(종류 이름이 달라 웹판은 보지 않음)"""
    err = ''
    try:
        J = _j(os.path.join(OUT, 'path.json')) or {}; T = J.get('ten') or {}; d = T.get('d'); td = time.strftime('%Y-%m-%d', time.gmtime(time.time() + 32400))
        if not test and (T.get('src') != '기록' or d != td): print('10:00 이후 예측 알림: 오늘 것이 없어 보내지 않음', d, T.get('src'), flush=True); return False
        key = os.environ.get('RT_RELAY_KEY') or hmac.new(os.environ['KIS_REAL_APP_SECRET'].encode(), b'kospi-rt-relay-v1', hashlib.sha256).hexdigest()      # 다른 작업들과 같은 식
        from websockets.sync.client import connect
        msg = json.dumps(dict(type='test' if test else 'ten', ts=int(time.time() * 1000), d=d, T=T), ensure_ascii=False, separators=(',', ':'))
        for i in range(tries):
            try:
                with connect(relay.replace('https://', 'wss://') + '/pub?ch=reach10', additional_headers={'Authorization': 'Bearer ' + key}, open_timeout=8, close_timeout=3) as ws: ws.send(msg)
                print('10:00 이후 예측을 웹판에 알림', d, f'{len(msg):,}자', time.strftime('%H:%M:%S', time.gmtime(time.time() + 32400)), '(시험)' if test else '', flush=True); return True
            except Exception as e:
                err = type(e).__name__
                if i < tries - 1: time.sleep(3)
    except Exception as e: err = type(e).__name__
    print('10:00 이후 예측을 바로 알리지 못함(웹판이 배포되면 보임):', err, flush=True); return False


# ------------------------------------------------------------------ 저녁 학습: 지난 날 채점과 날짜별 기록
def anchors():
    """10:00 에 실제로 낸 날의 10:00 값 {날짜: {S·F: 값}} — 그래프 기록이 지워진 뒤에는 날짜별 기록(ten.json)에 남긴 값"""
    A = {r['d']: {I: r[I]['p'] for I in 'SF' if (r.get(I) or {}).get('p')} for r in (_j(FILE) or {}).get('rows') or [] if r.get('src') == '기록'}
    for f in glob.glob(os.path.join(LOGD, '*.json')):
        t = (_j(f) or {}).get('ten') or {}
        if t.get('src') == '기록' and t.get('d'): A[t['d']] = {I: t[I]['p0'] for I in 'SF' if (t.get(I) or {}).get('p0')}
    return A


def prep(P, bars):
    sig = signals(); M, px = moves(P, bars, list(sig)); s0 = min(sig) if sig else None
    for d, q in anchors().items():                          # 실제로 낸 날은 칸에 적힌 10:00 값에서 잰다(1분봉의 10:00 값과 조금 다름 — 12/29 현물 793.74 와 793.11. 안 맞추면 실제 종가가 틀리게 적힘)
        for I, p0 in q.items():
            if d not in M[I].index or d not in P.index: continue
            b = px[d] if I == 'F' and d in px else P.loc[d, 'c_p' if I == 'S' else 'fprev'] * (1 + P.loc[d, I + '1000'] / 100)
            if b == b and b > 0: M[I].loc[d] = 100 * ((1 + M[I].loc[d] / 100) * b / p0 - 1)
    return dict(P=P, sig=sig, M=M, px=px, s0=s0, now=stat(M, sig))


def wants(TT, L, d): return TT is not None and TT['s0'] is not None and d >= TT['s0'] and not (L or {}).get('ten')


def attach(TT, L, d, built):
    """그날 그래프 기록(L)에 ten 을 붙인다. 10:00 에 실제로 낸 것(기록)은 그대로 두고, 그 전 날은 그날 전까지의 값만으로 다시 셈해 붙인다"""
    if TT is None or TT['s0'] is None or d < TT['s0'] or d not in TT['P'].index: return
    if (L.get('ten') or {}).get('src') == '기록': return
    P = TT['P']; a = next((x for x in L.get('anchors') or [] if x['key'] == 'b1000'), None); px = {}
    for I in 'SF':
        c, v = (L.get('base') or {}).get(I + '_c'), P.loc[d, I + '1000']
        if v == v and c: px[I] = (c * (1 + v / 100), float(v))
        elif I == 'F' and d in TT['px'] and c: px[I] = (TT['px'][d], 100 * (TT['px'][d] / c - 1))
    f = TT['sig'].get(d) or dict(v0=None, why='10:00의 외국인 선물 기록이 없음')
    T = build(d, '재계산', f, a, px, _bup(_j(os.path.join(OUT, 'log', f'{d}_b1000.json'))), stat(TT['M'], TT['sig'], d), built)
    if T: L['ten'] = T
    else: L.pop('ten', None)


def _row(TT, T, d):
    s = (T.get('sig') or {}).get('side') or 0; g = T.get('sig') or {}; o = dict(d=d, src=T.get('src'), v0=g.get('v0'), side=s, **({'sub': 1} if g.get('sub') else {}), **({'hold': 1} if d in HOLD else {})); ex = (TT['sig'].get(d) or {}).get('ex')
    if ex is not None: o['ex'] = ex                        # {} = 두 조건 다 안 걸려 종가까지 · 줄 자체가 없으면 연구소 기록이 아직 없음
    for I in 'SF':
        X = TT['M'][I]; y = X.iloc[X.index.get_loc(d), -1] if d in X.index else np.nan; q = T.get(I)
        if y != y or not q: continue
        c = dict(y=r2(y), **({'p': q['p0']} if T.get('src') == '기록' and q.get('p0') else {}))
        if s: c['ok'] = int(y * s > 0)
        for k, z in (('m', q.get('m')), ('g', q.get('g'))):
            if not z: continue
            if 'up' in z: c[k + 'u'] = z['up']
            if z.get('q50'): c[k + 'e'] = z['q50'][-1]; c[k + 'i'] = int(z['q10'][-1] <= y <= z['q90'][-1])
        o[I] = c
    return o if 'S' in o or 'F' in o else None


def finish(TT, built):
    """날짜별 기록(ten.json): 그래프 기록이 남아 있는 날은 다시 셈하고, 지워진 옛 날은 지난 파일의 줄을 그대로 둔다"""
    if TT is None: return None
    R = {r['d']: r for r in (_j(FILE) or {}).get('rows') or []}
    for f in sorted(glob.glob(os.path.join(LOGD, '*.json'))):
        L = _j(f) or {}; T = L.get('ten')
        if T and L.get('for_date'):
            r = _row(TT, T, L['for_date'])
            if r: R[L['for_date']] = r
    rows = [R[d] for d in sorted(R)]; S = {}
    for I in 'SF':
        x = [r for r in rows if I in r and 'ok' in r[I] and not r.get('hold')]; b = [r[I] for r in rows if I in r and 'ge' in r[I] and 'me' in r[I] and not r.get('hold')]      # 늦게 연 날(hold)은 표에만 남기고 셈에서 뺌
        if not x: continue
        cnt = lambda q: [sum(r[I]['ok'] for r in q), len(q)]
        S[I] = dict(all=cnt(x), last=cnt(x[-LAST:]), fwd=cnt([r for r in x if r['d'] >= FWD]), rec=cnt([r for r in x if r['src'] == '기록']), both=len(b),
                    **({} if not b else dict(mm=round(float(np.mean([abs(c['y'] - c['me']) for c in b])), 2), gm=round(float(np.mean([abs(c['y'] - c['ge']) for c in b])), 2), mi=int(sum(c['mi'] for c in b)), gi=int(sum(c['gi'] for c in b)))))
    out = dict(built=built, fwd=FWD, start=START, size=dict(pull=float(PULL), back=int(BACK)), sum=S, rows=rows)
    json.dump(out, open(FILE, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    for I in S: print('10:00 이후 예측', '현물' if I == 'S' else '선물', '신호 맞음', S[I]['all'], '· 최근', S[I]['last'], '· 새 날', S[I]['fwd'], '· 종가 차이(10:00판·신호)', S[I].get('mm'), S[I].get('gm'), '%p', S[I]['both'], '일', flush=True)
    return out


if __name__ == '__main__':
    import sys
    if '--push-test' in sys.argv: sys.exit(0 if push(test=True) else 1)      # 중계소로 가는 길만 시험(rt-test 워크플로 mode=ten)

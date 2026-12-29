# 모의투자 연구소 — '10시 이후 선물' 창 맨 위의 '오늘 코스피200 선물' 실시간(2026-12-28 사용자 요청 "코스피200 선물은 실시간으로 당일 모의투자상황 창 최상위에 표시").
#   계산만 한다: 주문 없음 · 장부·에이전트·판정·카카오톡과 무관 · 새 한국투자 등록·조회 없음(이미 도는 수집기들이 중계로 보내는 글만 듣는다 — 수집기는 건드리지 않음).
#   값이 오는 길  선물 값 = 장중 도달 확률 지금판(기본 채널 px.F, 15초 넘게 끊기면 관심 100칸의 마지막 값) · 외국인·개인·기관 선물 누적 = 돈의 흐름(money 채널 tick, 3초마다) ·
#                 주식·프로그램 투자자별 = money 채널 series(1분마다) · 지나간 시간과 중계에 없는 값(금융투자 선물 · 주식선물 외국인 · 프로그램 차익) = intraday-flow 가지의 5초 기록(30분마다 올라옴 — 바뀌면 다시 읽음)
#   셈: 정식 기록과 같은 함수(paper/a10p.one_day)에 '지금까지의 값'을 넣는다 — 신호·꺾임·외국인 반대·조합의 정의를 새로 만들지 않는다. 아직 안 나온 거래의 마지막 칸 = 지금 값에 나온다면(비용 뺀 값).
#         실시간 값으로 만든 1분봉이라 저녁 21:11 정식 계산과 조금 다를 수 있다(정식 값이 나오면 창의 표·달력은 그것만 쓴다).
#   10:09 결정(2026-12-29 사용자 요청 "10:09 비교할수있도록 표기 … 같은 비중을 둬"): 같은 상태를 시각만 바꿔 셈해 'b' 에 함께 싣는다. 조합·조건도 10:00 과 똑같이(정식 함수 paper/a10p.one_day 에 결정 시각만 바꿔 넣음 — 연구 S-1229D). 여기서 틀려도 10:00 상태는 그대로 나간다.
#   보내는 글(중계 채널 paper): a10 = 지금 상태 전부(바뀌면 5초마다, 새로 붙은 화면에는 중계가 마지막 글을 보냄) · _p = 지금 값과 외국인 누적(1초마다, 기억 안 함)
#   끝나면 마지막 상태를 --out 에 live10.json 으로 남긴다(워크플로가 docs/paper/data/ 에 올림 — claude.ai 대시보드와 연결이 안 되는 화면이 읽음).
#   python paper/live10.py --until 12:10 [--from HH:MM] --prev <선물 1분봉 csv.gz 폴더> --ch paper --out _out
import argparse, csv, glob, io, json, os, sys, threading, time, urllib.error, urllib.request
from bisect import bisect_left
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import numpy as np, pandas as pd
from paper import a10c as C, a10lib as L, a10p as P, a10r as R, after10 as O, agents as A
from paper.core import C as COST, Day

KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
REPO = os.environ.get('GITHUB_REPOSITORY') or 'june1579-cmd/kospi-dashboard'
M0, M1 = 525, 945                                          # 그래프 칸: 08:45 ~ 15:45
CT = {'외국인': 'f_frgn_ntby_qty', '개인': 'f_prsn_ntby_qty', '기관 합계': 'f_orgn_ntby_qty'}      # 돈의 흐름 이름 → 5초 기록의 칸
sec = lambda s: int(s[:2]) * 3600 + int(s[3:5]) * 60 + (int(s[6:8]) if len(s) >= 8 else 0)          # 'HH:MM[:SS]' → 하루 중 초
hms = lambda s: f'{int(s) // 3600:02d}:{int(s) % 3600 // 60:02d}:{int(s) % 60:02d}'
hm = lambda m: f'{int(m) // 60:02d}:{int(m) % 60:02d}'
num = lambda v: None if v is None or v != v else (int(v) if float(v).is_integer() else round(float(v), 2))
WHEN = {'늦1': 605, '늦2': 610, '늦3': 605, '늦4': 615, '나1': 620, '나2': 720, '나3': 620, '나4': 610, '늦5': 615, '나5': 615}      # 조건을 보는 시각(분) — 그 전에는 보내지 않는다(지금 값으로 미리 셈하면 엉뚱한 답이 됨)


class Store:
    """오늘 들어온 값: 선물 값(초, 값) · 칸마다의 누적(초, 값). 5초 기록(raw)이 있는 시각까지는 그것을, 그 뒤는 중계 값을 쓴다"""
    def __init__(s, today, prev, dfp):
        s.d, s.p, s.dfp = today, prev, dfp; s.lock = threading.Lock(); s.px = []; s.live = {}; s.raw = {}; s.rawpx = []; s.ser = {}; s.code = None; s.last = {}; s.dh = s.dl = None; s.old = {}; s.oldfl = {}; s.n = dict(px=0, flow=0, ser=0, raw=0)      # old = 앞 실행이 만든 1분봉· oldfl = 앞 실행이 들은 투자자별 값(중계의 bars — 이어받을 때)

    def add_px(s, t, p, h=None, l=None, src='지금판'):
        with s.lock:
            if s.px and t < s.px[-1][0] - 2: return
            if s.px and s.px[-1] == (t, float(p)): return      # 새 체결이 없으면 그대로
            for v, k in ((h, 1), (l, -1)):                 # 하루 고가·저가가 새로 바뀌었으면 그 사이에 찍힌 값도 넣는다(1초 사이의 꼭짓점을 놓치지 않게)
                if v is None: continue
                q = s.dh if k > 0 else s.dl
                if q is not None and k * (v - q) > 1e-9 and k * (v - p) > 1e-9: s.px.append((t, float(v)))
                if q is None or k * (v - q) > 0:
                    if k > 0: s.dh = v
                    else: s.dl = v
            s.px.append((t, float(p))); s.last['px'] = (t, float(p), src); s.n['px'] += 1

    def add_flow(s, t, ct, gross):
        with s.lock:
            for nm, col in CT.items():
                v = ct.get(nm)
                if v is None: continue
                q = s.live.setdefault(('', col), [])
                if not q or t > q[-1][0]: q.append((t, float(v)))
            g = (gross or {}).get('외국인') or {}
            for k, col in (('bq', 'f_frgn_shnu_vol'), ('sq', 'f_frgn_seln_vol')):
                if g.get(k) is not None:
                    q = s.live.setdefault(('', col), [])
                    if not q or t > q[-1][0]: q.append((t, float(g[k])))
            if ct.get('외국인') is not None: s.last['f'] = (t, int(ct['외국인']))
            s.n['flow'] += 1

    def set_series(s, m):
        t = [sec(x) for x in m['t']]; cols = m['cols']; ok = {}
        for i, c in enumerate(cols):
            q = [(a, float(r[i])) for a, r in zip(t, m['rows']) if i < len(r) and r[i] is not None]
            if q: ok[c] = q
        with s.lock: s.ser = ok; s.n['ser'] += 1

    def set_raw(s, sfx, text):
        rows = list(csv.DictReader(io.StringIO(text)))
        if not rows: return 0
        with s.lock:
            for c in rows[0]:
                if c in ('ts', 'part', 'fut_code', 'bsop_hour'): continue
                q = []
                for r in rows:
                    try: q.append((sec(r['ts']), float(r[c])))
                    except (TypeError, ValueError): pass
                if q: s.raw[(sfx, c)] = q
            if not sfx:
                cs = [r['fut_code'] for r in rows if r.get('fut_code')]
                if cs: s.code = cs[-1]
                s.rawpx = []; dh = dl = None               # 5초 기록의 값: 하루 고가·저가가 바뀐 줄에는 그 값도 넣는다
                for r in rows:
                    try: t, p, h, l = sec(r['ts']), float(r['fut']), float(r['fut_high']), float(r['fut_low'])
                    except (TypeError, ValueError, KeyError): continue
                    if t < M0 * 60: continue
                    if dh is not None and h > dh + 1e-9 and h > p: s.rawpx.append((t, h))
                    if dl is not None and l < dl - 1e-9 and l < p: s.rawpx.append((t, l))
                    dh, dl = h, l; s.rawpx.append((t, p))
            s.n['raw'] += 1
        return len(rows)

    def view(s, t_now):
        """지금까지의 값으로 만든 자료 창고(정식 계산 함수가 읽는 꼴)"""
        with s.lock:
            live, raw = {}, {}
            for g, src in ((live, s.px), (raw, s.rawpx)):
                for t, p in src: g.setdefault(t // 60, []).append((t, p))
            b, full = {}, set()                            # 1분봉: 중계 값이 그 분을 빠짐없이(처음 3초 안부터, 15초 넘는 틈 없이) 담았으면 그것만 → 앞 실행의 봉 → 둘을 시각 차례로 합친 것
            for m in range(M0, M1 + 1):
                q = live.get(m) or []; ts = [m * 60 + 3] + [t for t, _ in q] + [min(t_now, m * 60 + 59)]; ok = bool(q) and q[0][0] <= m * 60 + 3 and all(y - x <= 15 for x, y in zip(ts[1:], ts[2:]))
                if ok and t_now >= (m + 1) * 60: full.add(m)
                if not ok and m in s.old: b[m] = list(s.old[m]); full.add(m); continue
                z = q if ok else sorted(q + raw.get(m, []), key=lambda v: v[0])
                if z: v = [p for _, p in z]; b[m] = [v[0], max(v), min(v), v[-1]]
            f = {}
            for key in set(s.raw) | set(s.live):
                a = s.raw.get(key) or []; z = a[-1][0] if a else -1; v = s.live.get(key, []); w = v[0][0] if v else 1e9
                f[key] = a + ([tuple(q) for q in s.oldfl.get(key[1], []) if z < q[0] < w] if not key[0] else []) + [q for q in v if q[0] > z]      # 5초 기록 → 앞 실행이 들은 값 → 이 실행이 들은 값
            f.update({('_money', c): q for c, q in s.ser.items()})
        return View(s, b, full, {k: [q for q in v if q[0] <= t_now] for k, v in f.items()})


class View:
    """paper/core.Data 의 자리에 넣는 오늘 하루치 — 정식 계산 함수가 쓰는 것만 갖춘다(flow · flowx · day · sfut_day · B['fut'] · prev)"""
    def __init__(s, st, b, full, f):
        s.d = st.d; s.prev = {st.d: st.p}; s.f = f; s.b = b; s.full = full; ms = sorted(b); arr = [np.array([b[m][k] for m in ms], float) for k in range(4)]; t = np.array([m // 60 * 10000 + m % 60 * 100 for m in ms], int); s.ms = ms
        s._day = Day(t, *arr, None, 1.0, 'fut', name='코스피200 선물') if len(ms) else None
        s.B = {'fut': {st.d: pd.DataFrame(dict(code=st.code or '?', t=t, o=arr[0], h=arr[1], l=arr[2], c=arr[3], v=1)), **({st.p: st.dfp} if st.p else {})}}
    def flowx(s, d, sfx, col):
        q = s.f.get((sfx, col)); return None if not q else (np.array([a for a, _ in q]), np.array([v for _, v in q], float))
    def flow(s, d): return s.flowx(d, '', 'f_frgn_ntby_qty')
    def day(s, inst, d): return s._day if inst == 'FUT' else None
    def sfut_day(s, und, d, cost=None): return None


def conds(X, d, side, fl, sub, tm=L.TM0):
    """10:00~10:01 사이처럼 아직 봉이 없을 때의 그날 조건(쉬기 등) — a10p.one_day 의 c 와 같은 꼴. tm = 결정 시각 묶음(비우면 10:00)"""
    D = R.Dy(X, d, side, fl, tm); out = {c[0]: [None, None] for c in R.CANDS}
    for cid, m, nm, unit, fn in R.CANDS:
        if cid[0] != '쉬': continue
        a, t, v = fn(D, 'fut'); out[cid] = [None if v is None else int(a == 'r'), None if v is None else round(float(v), 2)]
    return out


def nears(day, ms_, fl, v0, side, T, t_in, tm, lf):
    """꺾임·외국인 반대까지 얼마나 남았나: pull [들어간 뒤 고점(저점)의 시각, 값, 지금 꺾인 크기 %] · back [가장 유리했던 때의 시각, 누적, 지금 반대로 간 계약 수]"""
    i0 = bisect_left(day.t, t_in); seg = (day.h if side > 0 else day.l)[i0:]; k = int(seg.argmax() if side > 0 else seg.argmin()); ref = float(seg[k]); cur = float(day.c[-1])
    ms, x = L.minute_vals(fl[0], fl[1], T // 60, min(L.M_END, tm)); ys = [side * v0] + [side * v for v in x if v == v]; at = [hm(T // 60)] + [hm(a) for a, v in zip(ms, x) if v == v]; j = int(np.argmax(ys))
    return dict(pull=[hm(ms_[i0 + k]), num(ref), round(side * (ref - cur) / ref * 100, 2)], back=[at[j], int(round(side * ys[j])), int(round(max(ys) - side * (lf[1] if lf else side * ys[-1])))])


def state9(X, d, t_now, lf):
    """10:09 결정의 지금 상태 — ph(pre 정해지기 전 · none 쉼 · wait 들어갈 봉을 기다림 · in 들고 있음 · end 끝) · v0 · side · v10 · sel(10:10 에 들어간 것, a10p.entry 꼴) · ts(늦게 들어가는 세 시각의 것) · c(그날 한 번 보는 조건 — 볼 시각이 지난 것만) · near"""
    T, tq = L.T_SIG9, L.TM9
    if t_now < T: return dict(ph='pre')
    fl, sub = A.a10_flow(X, d, T); v0 = L.sig_at(fl[0], fl[1], T, L.STALE_SUB if sub else L.STALE_SIG) if fl is not None and len(fl[0]) else None
    if v0 is None or v0 == 0: return dict(ph='none', why='10:09 의 외국인 선물 기록이 없어 오늘은 쉽니다' if v0 is None else '10:09 의 외국인 선물 누적이 0 이라 오늘은 쉽니다')
    side = 1 if v0 > 0 else -1; b = dict(v0=int(round(v0)), side=side, **({'sub': 1} if sub else {})); w = O._read(X, d, T)[4]; day = X._day
    if w: b['v10'] = w
    E = None
    if day is not None and int(day.t[-1]) >= L.T_IN9:
        try:
            q = P.one_day(X, d, tq)
            if q is not None: E = q['t']['fut'][0]; b.update(ts=q['t']['fut'][1:], c={k: [None, None] if t_now < (WHEN.get(k, 0) + tq.ck) * 60 else v for k, v in q['c'].items()})
        except Exception as e: b['err'] = type(e).__name__ + ' ' + str(e)[:80]
        if E is None: E = O.entry_at(day, fl, sub, T, side, side, 'fut', 250000)      # 조합 자료를 만들지 못하면 나오는 법 셋만
    if E is None: return dict(b, ph='wait', c=conds(X, d, side, fl, sub, tq))
    return dict(b, ph='end' if int(day.t[-1]) >= 154500 or t_now >= M1 * 60 + 60 else 'in', sel=E, near=nears(day, X.ms, fl, v0, side, T, L.T_IN9, t_now // 60, lf))


def state(S, t_now, who):
    """지금 상태(보내는 글 a10)"""
    X = S.view(t_now); d = S.d; day = X._day; fl = X.flow(d); lp = S.last.get('px'); lf = S.last.get('f'); tm = t_now // 60; rz = S.raw.get(('', 'f_frgn_ntby_qty'))
    m = dict(type='a10', v=1, id=who, ts=int(time.time() * 1000), date=d, at=hms(t_now), p=lp and num(lp[1]), pt=lp and hms(lp[0]), src=lp and lp[2], f=lf and lf[1], ft=lf and hms(lf[0]),
             pc=float(S.dfp.sort_values('t')['c'].iloc[-1]) if S.dfp is not None and S.code and (S.dfp['code'] == S.code).all() and len(S.dfp) else None, code=S.code, cost=dict(fee=COST['fut']['fee_pct'], tax=COST['fut']['sell_tax_pct'], tick=COST['fut']['tick'] * COST['fut']['slip_ticks'], mult=250000), raw=rz and hms(rz[-1][0]))
    if day is not None: m['c'] = [num(X.b[k][3]) if k in X.b else None for k in range(M0, min(M1, max(X.ms)) + 1)]
    if fl is not None:
        ms, x = L.minute_vals(fl[0], fl[1], M0, min(M1, tm)); m['fs'] = [None if v != v else int(round(v)) for v in x]
    try: m['b'] = state9(X, d, t_now, lf)
    except Exception as e: m['b'] = dict(ph='err', why=type(e).__name__ + ' ' + str(e)[:80])
    if t_now < L.T_SIG: m['ph'] = 'pre'; return m
    fl, sub = A.a10_flow(X, d); v0 = L.sig_at(fl[0], fl[1], stale=L.STALE_SUB if sub else L.STALE_SIG) if fl is not None and len(fl[0]) else None
    if v0 is None or v0 == 0: m.update(ph='none', why='10:00 의 외국인 선물 기록이 없어 오늘은 쉽니다' if v0 is None else '10:00 의 외국인 선물 누적이 0 이라 오늘은 쉽니다'); return m
    side = 1 if v0 > 0 else -1; m.update(v0=int(round(v0)), side=side, **({'sub': 1} if sub else {}))
    try:
        bq, sq = X.flowx(d, '', 'f_frgn_shnu_vol'), X.flowx(d, '', 'f_frgn_seln_vol'); bv, sv = (L.sig_at(q[0], q[1]) if q is not None else None for q in (bq, sq))
        if bv is not None and sv is not None: m['v10'] = [int(bv), int(sv)]
    except Exception: pass
    sel = P.one_day(X, d) if day is not None and int(day.t[-1]) >= L.T_IN else None
    if sel is None: m.update(ph='wait', c0=conds(X, d, side, fl, sub)); return m
    for k, w in WHEN.items():
        if t_now < w * 60 and k in sel['c']: sel['c'][k] = [None, None]
    m.update(ph='end' if int(day.t[-1]) >= 154500 or t_now >= M1 * 60 + 60 else 'in', sel=sel)
    i0 = bisect_left(day.t, L.T_IN); seg = (day.h if side > 0 else day.l)[i0:]; k = int(seg.argmax() if side > 0 else seg.argmin()); ref = float(seg[k]); cur = float(day.c[-1])
    near = dict(pull=[hm(X.ms[i0 + k]), num(ref), round(side * (ref - cur) / ref * 100, 2)])          # 꺾임까지: 들어간 뒤 고점(저점)의 시각·값과 지금 꺾인 크기(%)
    ms, x = L.minute_vals(fl[0], fl[1], L.M_START, min(L.M_END, tm)); ys = [side * v0] + [side * v for v in x if v == v]; at = ['10:00'] + [hm(a) for a, v in zip(ms, x) if v == v]; j = int(np.argmax(ys))
    near['back'] = [at[j], int(round(side * ys[j])), int(round(max(ys) - side * (lf[1] if lf else side * ys[-1])))]        # 외국인 반대까지: 가장 유리했던 때의 시각·누적과 지금 반대로 간 계약 수
    m['near'] = near; return m


def subscribe(url, on_msg, stop, label):
    """중계 구독(끊기면 3초 뒤 다시 붙는다)"""
    from websockets.sync.client import connect
    n = 0
    while not stop.is_set():
        try:
            with connect(url, open_timeout=10, close_timeout=2, max_size=None) as ws:
                n += 1; idle = 0
                if n in (1, 2) or n % 20 == 0: print('구독', label, n, '번째 연결', now().strftime('%H:%M:%S'), flush=True)
                while not stop.is_set():
                    try: s = ws.recv(timeout=20)
                    except TimeoutError:
                        idle += 1; ws.send('ping')
                        if idle >= 6: break
                        continue
                    idle = 0
                    if s == 'pong' or not isinstance(s, str): continue
                    try: on_msg(json.loads(s))
                    except Exception as e: print('글 처리 실패', label, type(e).__name__, str(e)[:80], flush=True)
        except Exception as e:
            if n <= 2: print('구독 끊김', label, type(e).__name__, str(e)[:60], flush=True)
        stop.wait(3)


class Pub:
    def __init__(s, relay, key, ch): s.url = relay.replace('https://', 'wss://') + '/pub?ch=' + ch; s.key = key; s.ws = None; s.sent = s.fail = 0; s.off = 0.0
    def send(s, m):
        if not s.key or time.time() < s.off: return False
        try:
            if s.ws is None:
                from websockets.sync.client import connect
                s.ws = connect(s.url, additional_headers={'Authorization': 'Bearer ' + s.key}, open_timeout=10, close_timeout=2, max_size=None)
            t = json.dumps(m, ensure_ascii=False, separators=(',', ':'), allow_nan=False); s.ws.send(t); s.sent += 1
            if s.sent in (1, 3) or s.sent % 3000 == 0: print('중계로 보냄', s.sent, '번째', now().strftime('%H:%M:%S'), m.get('type'), len(t), '자', flush=True)
            return True
        except Exception as e:
            s.fail += 1; s.off = time.time() + 3
            if s.fail <= 5 or s.fail % 50 == 0: print('중계 전송 실패', now().strftime('%H:%M:%S'), type(e).__name__, str(e)[:80], flush=True)
            try: s.ws and s.ws.close()
            except Exception: pass
            s.ws = None; return False


def get(url, token=None, raw=False, timeout=20):
    h = {'User-Agent': 'paper-live10', **({'Authorization': 'Bearer ' + token} if token else {}), **({'Accept': 'application/vnd.github.raw'} if raw else {})}
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout).read().decode('utf-8')


def raw_loop(S, stop, token):
    """intraday-flow 가지가 바뀌면(약 30분마다) 오늘의 5초 기록을 다시 읽는다 — 1분마다 가지 끝만 확인"""
    head = None; api = f'https://api.github.com/repos/{REPO}'
    while not stop.is_set():
        try:
            h = json.loads(get(f'{api}/git/ref/heads/intraday-flow', token))['object']['sha']
            if h != head:
                got = {}
                for sfx in ('', '_x', '_prog'):
                    try: got[sfx or '선물'] = S.set_raw(sfx, get(f'{api}/contents/flow/{S.d[:7]}/{S.d}{sfx}.csv?ref={h}', token, raw=True, timeout=40))
                    except urllib.error.HTTPError as e: got[sfx or '선물'] = e.code
                head = h; print('5초 기록 읽음', now().strftime('%H:%M:%S'), got, flush=True)
        except Exception as e: print('5초 기록 읽기 실패', now().strftime('%H:%M:%S'), type(e).__name__, str(e)[:80], flush=True)
        stop.wait(60)


def prev_fut(folder, today):
    """전 거래일 선물 1분봉(거래가 가장 많은 월물) — '전날 저가에서 2.2%' 조건과 등락률에 쓴다"""
    fs = sorted(glob.glob(os.path.join(folder or '', '*.csv.gz')))[-2:]
    if not fs: return None, None
    df = pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in fs], ignore_index=True).dropna(subset=['o', 'h', 'l', 'c']); df['t'] = df['time'].astype(int); ds = sorted(x for x in df['date'].unique() if x < today)
    if not ds: return None, None
    g = df[df['date'] == ds[-1]]; c = g.groupby('code')['v'].sum().idxmax(); return ds[-1], g[g['code'] == c].copy()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--until', default='15:50'); ap.add_argument('--from', dest='frm', default=''); ap.add_argument('--prev', default=''); ap.add_argument('--ch', default='paper'); ap.add_argument('--out', default='_out'); ap.add_argument('--force', action='store_true')
    a = ap.parse_args(); n0 = now(); today = n0.strftime('%Y-%m-%d'); at = lambda q: n0.replace(hour=int(q[:2]), minute=int(q[3:]), second=0, microsecond=0)
    try: hol = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays') or []
    except Exception: hol = []
    if not a.force and (n0.weekday() >= 5 or today in hol): print('거래일이 아님 — 끝', today); return
    p, dfp = prev_fut(a.prev, today); S = Store(today, p, dfp); who = (os.environ.get('GITHUB_RUN_ID') or str(int(time.time())))[-9:]; stop = threading.Event(); st = dict(foreign=0.0)
    relay = os.environ.get('RT_RELAY_URL') or 'https://kospi-rt-relay.june1579.workers.dev'; key = os.environ.get('RT_RELAY_KEY'); pub = Pub(relay, key, a.ch); base = relay.replace('https://', 'wss://')
    def on_px(m):
        F = (m.get('px') or {}).get('F'); q = str(m.get('asof') or '')
        if not F or not F.get('p') or q[:10] != today or not F.get('t'): return
        t = str(F['t']).zfill(6); t = int(t[:2]) * 3600 + int(t[2:4]) * 60 + int(t[4:6]); n = now()
        if t <= n.hour * 3600 + n.minute * 60 + n.second + 5: S.add_px(t, F['p'], F.get('h'), F.get('l'))      # 장 전에 남아 있는 전날 시각의 값은 버림
    def on_money(m):
        if m.get('date') != today: return
        if m.get('type') == 'tick':
            f = m.get('fut') or {}; g = (m.get('got') or {}).get('fut')
            if f.get('ct') and g: S.add_flow(sec(g), f['ct'], f.get('gross'))
        elif m.get('type') == 'series' and m.get('t'): S.set_series(m)
    def on_self(m):
        if m.get('type') == 'bars' and m.get('date') == today and m.get('id') != who:
            with S.lock: S.old = {m['m0'] + i: [m[k][i] for k in 'ohlc'] for i, q in enumerate(m['q']) if q}; S.oldfl = m.get('fl') or {}
        if m.get('type') in ('a10', '_p') and m.get('id') != who and abs(time.time() * 1000 - (m.get('ts') or 0)) < 60e3: st['foreign'] = time.time()
    for ch, fn in (('', on_px), ('money', on_money), (a.ch, on_self)): threading.Thread(target=subscribe, args=(base + '/sub' + ('?ch=' + ch if ch else ''), fn, stop, ch or '지금판'), daemon=True).start()
    threading.Thread(target=raw_loop, args=(S, stop, os.environ.get('GH_TOKEN')), daemon=True).start()
    end = at(a.until); frm = at(a.frm) if a.frm else None; started = time.time(); on = False; t_full = t_fb = t_log = t_bar = 0.0; seen = None; last = None; bad = 0; slow = 0.0
    print('오늘 코스피200 선물 실시간 시작', today, n0.strftime('%H:%M'), '→', a.until, '· 이어받는 시각', a.frm or '바로', '· 전 거래일', p, '· 채널', a.ch, flush=True)
    import faulthandler; faulthandler.dump_traceback_later(max(60, (end - now()).total_seconds()) + 240, exit=True)
    while now() < end:
        t = time.time(); n = now(); t_now = n.hour * 3600 + n.minute * 60 + n.second
        lp = S.last.get('px')
        if (lp is None or t_now - lp[0] > 15) and (M0 * 60 <= t_now <= 56100 or t_now >= M1 * 60) and t - t_fb >= 4 and t - started > 8:      # 지금판이 끊기면 관심 100칸의 마지막 값으로
            t_fb = t
            try:
                q = ((json.loads(get(relay + '/last?ch=watch', timeout=8)).get('q') or {}).get('items') or {}).get('K200F') or {}
                if q.get('p') and q.get('ss') == 'day' and q.get('t') and t_now - sec(q['t']) < 30: S.add_px(sec(q['t']), q['p'], q.get('h'), q.get('l'), '관심 100칸'); S.code = S.code or q.get('code')
            except Exception as e: print('관심 100칸 값 읽기 실패', type(e).__name__, str(e)[:60], flush=True)
        if not on and ((frm is not None and n >= frm) or t - max(st['foreign'], started) > (25 if frm is None else 60)) : on = True; print('보내기 시작', n.strftime('%H:%M:%S'), flush=True)
        cur = (S.last.get('px'), S.last.get('f'))
        if on:
            if t - t_full >= 5 and (cur != seen or t - t_full >= 20):
                try: k = time.time(); last = state(S, t_now, who); slow = max(slow, time.time() - k); pub.send(last); t_full = t
                except Exception as e:
                    bad += 1; t_full = t
                    if bad <= 5 or bad % 60 == 0: print('계산 실패', n.strftime('%H:%M:%S'), type(e).__name__, str(e)[:160], flush=True)
            elif cur != seen and cur[0]: pub.send(dict(type='_p', id=who, ts=int(t * 1000), at=hms(t_now), p=num(cur[0][1]), pt=hms(cur[0][0]), f=cur[1] and cur[1][1], ft=cur[1] and hms(cur[1][0])))
            seen = cur
        if on and t - t_bar >= 60 and M0 * 60 < t_now < M1 * 60 + 300:      # 만든 1분봉 전부(다음 토막이 이어받는 것) — 1분마다
            t_bar = t
            try:
                X = S.view(t_now); ks = list(range(M0, max(X.ms) + 1)) if X.ms else []
                fl, lo = {}, t_now - 2700                  # 지난 45분 동안 들은 투자자별 값(5초에 하나) — 5초 기록이 30분마다 올라와 이어받는 쪽에 빈 곳이 생기지 않게
                with S.lock:
                    for (sfx, col), q in S.live.items():
                        w, last_t = [], -9
                        for a_, v_ in q:
                            if a_ >= lo and a_ - last_t >= 5: w.append([a_, num(v_)]); last_t = a_
                        if w: fl[col] = w
                if ks: pub.send(dict(type='bars', v=1, id=who, ts=int(t * 1000), date=today, m0=M0, **{c: [num(X.b[k][i]) if k in X.b else None for k in ks] for i, c in enumerate('ohlc')}, q=[int(k in X.full) for k in ks], fl=fl))
            except Exception as e: print('봉 보내기 실패', type(e).__name__, str(e)[:120], flush=True)
        if t - t_log >= 600:
            t_log = t; print(n.strftime('%H:%M:%S'), '· 보내는 중' if on else '· 모으는 중', S.n, '· 상태', last and (last.get('ph'), last.get('v0'), last.get('p'), last.get('f')), '· 보낸 글', pub.sent, '· 실패', pub.fail, bad, f'· 계산 가장 오래 {slow:.2f}초', flush=True)
        time.sleep(1.0)
    stop.set(); n = now()
    try:
        last = state(S, n.hour * 3600 + n.minute * 60 + n.second, who)
        if on: pub.send(last)
        if last.get('c'): os.makedirs(a.out, exist_ok=True); json.dump(dict(last, saved=n.strftime('%Y-%m-%d %H:%M KST')), open(os.path.join(a.out, 'live10.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    except Exception as e: print('마무리 실패', type(e).__name__, str(e)[:160], flush=True)
    faulthandler.cancel_dump_traceback_later(); print('끝', n.strftime('%H:%M:%S'), S.n, '· 보낸 글', pub.sent, '· 실패', pub.fail, bad, '· 상태', last and (last.get('ph'), last.get('v0'), last.get('side'), last.get('p')), flush=True)


if __name__ == '__main__': main()

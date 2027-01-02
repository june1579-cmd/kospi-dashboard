# 장중 도달 확률 — 실시간 중계(2026-12-02 사용자 요청 "반영 시간을 최소로 … 더 빠르게 → 진행").
# 한국투자 실시간 체결(웹소켓)로 코스피200 지수·최근월 선물을 받는 즉시 Cloudflare 중계(rtrelay/)로 보내고, 웹판이 바로 받아 화면에서 확률을 다시 계산한다.
#   python reach/rt.py --probe 40                 실시간 항목이 열리는지 시험(받은 건수·간격·표본만 찍음)
#   python reach/rt.py --until 15:46              중계(RT_RELAY_URL·RT_RELAY_KEY 가 있을 때)
# 2026-12-02 추가(사용자 요청 "지금판을 8시부터"): 9:10판이 나오기 전에도 시세를 바로 보내고, 프리마켓(~08:50) 동안은 NXT 대형주 30종목 체결로 묶음 등락을 만들어
#   08:10판 모형으로 다시 본 '프리마켓 지금판'을 같은 꼴로 보낸다(검증 전). 작업이 08:02~08:20 에 켜지므로 실제 시작은 그 무렵이다. --no-nxt 로 끌 수 있다.
# 키는 환경변수(KIS_REAL_APP_KEY·KIS_REAL_APP_SECRET)로만 읽고 찍지 않는다. 주문은 하지 않는다.
import argparse, asyncio, json, os, sys, time
from datetime import datetime, timedelta, timezone
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from reach.kis import front_code

KST = timezone(timedelta(hours=9))
now = lambda: datetime.now(KST)
BASE = 'https://openapi.koreainvestment.com:9443'; WS = 'ws://ops.koreainvestment.com:21000'
# 체결 통보의 칸 순서(한국투자 문서). 시험 실행(--probe)에서 조회 값과 맞는지 확인한다.
IDX = {'t': 1, 'p': 2, 'o': 10, 'h': 11, 'l': 12}          # H0UPCNT0 국내지수 실시간체결
FUT = {'t': 1, 'p': 5, 'o': 6, 'h': 7, 'l': 8}             # H0IFCNT0 지수선물 실시간체결
# 2026-12-02 사용자 요청 "지금판을 8시부터 → 진행": NXT 프리마켓(08:00~08:50) 동안 대형주 30종목(reach/basket.json) 체결을 받아 묶음 등락을 만든다.
NXS = {'t': 1, 'p': 2, 'r': 5}                              # H0NXCNT0 국내주식 실시간체결가(NXT): 2 = 현재가, 5 = 전일 대비율(%)
NX_END = 8 * 60 + 50                                        # 프리마켓 끝. 이때 NXT 구독을 푼다


def live_win(day=None):
    """시세가 쉬지 않고 와야 하는 시간(분) — 이 안에서만 '45초 넘게 안 옴'을 보고 다시 붙는다 → {'S': (처음, 끝), 'F': (처음, 끝)}
    2026-12-29 대시보드 연구소 lab/20261229-rt-live-window: ① 선물은 15:35 부터 마감 단일가라 15:45 까지 체결이 없는 것이 정상인데 15:44 까지 봐서
    날마다 47초마다 12번 다시 붙었다 → 15:34 까지만 봄. ② 개장·마감 시각이 바뀐 날(pkg/holidays_kr.json short_sessions — 예: 2027-01-04 파생 09:45 · 정규장 10:00)은 그만큼 옮김.
    표를 못 읽으면 평소 시각 그대로."""
    w = {'S': (9 * 60 + 1, 15 * 60 + 29), 'F': (8 * 60 + 46, 15 * 60 + 34)}
    try:
        day = day or now().strftime('%Y-%m-%d'); hm = lambda x: int(x[:2]) * 60 + int(x[3:5])
        with open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8') as f: ss = json.load(f).get('short_sessions') or []
        x = next((r for r in ss if r.get('date') == day and r.get('open')), None)
        if x:
            do = hm(x['open']) - 9 * 60; dc = hm(x.get('close') or '15:30') - (15 * 60 + 30); df = hm(x['deriv_open']) - (8 * 60 + 45) if x.get('deriv_open') else do
            w = {'S': (w['S'][0] + do, w['S'][1] + dc), 'F': (w['F'][0] + df, w['F'][1] + dc)}
            print('개장·마감 시각이 바뀐 날 — 시세 멈춤을 보는 시간', {k: f'{a // 60:02d}:{a % 60:02d}~{b // 60:02d}:{b % 60:02d}' for k, (a, b) in w.items()}, flush=True)
    except Exception as e: print('개장 시각 표를 못 읽음 — 평소 시각으로 봄', type(e).__name__, flush=True)
    return w


def approval():
    r = requests.post(BASE + '/oauth2/Approval', json={'grant_type': 'client_credentials', 'appkey': os.environ['KIS_REAL_APP_KEY'], 'secretkey': os.environ['KIS_REAL_APP_SECRET']}, timeout=10)
    k = r.json().get('approval_key')
    if not k: raise RuntimeError('접속키를 받지 못함 ' + str(r.status_code))
    return k


def sub(key, tr_id, tr_key, on=True):
    return json.dumps({'header': {'approval_key': key, 'custtype': 'P', 'tr_type': '1' if on else '2', 'content-type': 'utf-8'}, 'body': {'input': {'tr_id': tr_id, 'tr_key': tr_key}}})


def fnum(x):
    try: return float(x)
    except Exception: return None


def parse(msg, codes):
    """'0|TR|건수|칸^칸…' → ('S' 또는 'F', {p,o,h,l,t}) 목록"""
    out = []
    try:
        _, tr, cnt, body = msg.split('|', 3)
    except ValueError: return out
    f = body.split('^'); n = max(1, int(cnt or 1)); w = len(f) // n
    for i in range(n):
        r = f[i * w:(i + 1) * w]
        if tr == 'H0NXCNT0':
            if len(r) > 5 and fnum(r[2]) and fnum(r[5]) is not None: out.append(('N:' + r[0], {'t': r[1], 'p': fnum(r[2]), 'r': fnum(r[5])}, r))
            continue
        m, k = (IDX, 'S') if tr == 'H0UPCNT0' else (FUT, 'F') if tr == 'H0IFCNT0' else (None, None)
        if not m or len(r) <= max(m.values()): continue
        d = {a: (r[b] if a == 't' else fnum(r[b])) for a, b in m.items()}
        if d['p']: out.append((k, d, r))
    return out


DATA = os.path.join(ROOT, 'docs', 'reach', 'data')
CLOSE_MIN = 15 * 60 + 30
rem = lambda hm: max(CLOSE_MIN - hm, 1)


def interp(p, y):
    """0.1% 간격 사다리 p(%) 에서 y% 칸의 확률(사이 값은 직선)"""
    if y <= 0: return 100.0
    i = y / 0.1
    if i < 1: return 100 + (p[0] - 100) * i
    j = int(i)
    if j >= len(p): return p[-1]
    return p[j - 1] + (p[j] - p[j - 1]) * (i - j)


class Boards:
    """오늘 계산된 판(09:10·10:00·13:00·14:50) 가운데 지금 시각 이전의 가장 최근 것을 바탕으로 쓴다. 30초마다 파일을 다시 본다."""
    def __init__(self): self.t = 0; self.b = None
    def get(self):
        if time.time() - self.t < 30: return self.b
        self.t = time.time(); n = now(); best = None
        for k in ('post', 'b1000', 'b1300', 'b1450'):
            try: d = json.load(open(os.path.join(DATA, k + '.json'), encoding='utf-8'))
            except Exception: continue
            if d.get('for_date') != n.strftime('%Y-%m-%d') or not d.get('asof'): continue
            if d['asof'] > n.strftime('%Y-%m-%d %H:%M'): continue
            if best is None or d['asof'] > best['asof']: best = d
        self.b = best; return best


def nx_basket_now(nxv, W):
    """받은 종목만으로 시가총액 가중 등락(%)을 낸다. 받은 종목의 가중치 합이 0.6 미만이면 None(08:10판과 같은 기준)"""
    ok = {c: v for c, v in nxv.items() if c in W and v is not None and abs(v) < 15}
    w = sum(W[c] for c in ok)
    return (sum(W[c] * v for c, v in ok.items()) / w, len(ok), w) if w >= 0.6 else (None, len(ok), w)


PMW = [0.0]


def pm_save(d, v, force=False):
    """08:50판 그래프(2026-12-28 사용자 승인 「08:50에 한 번 더 그리기」)가 읽을 값: 이미 받고 있는 NXT 대형주 묶음의 지금 등락을 이 러너 안 파일 하나(_ticks/pm.json)에 적어 둔다.
    조회 작업(reach/flow.py)이 08:50 에 읽는다 — 한국투자 조회·구독은 늘지 않는다. 0.5초에 한 번까지, 실패해도 중계·기록은 그대로."""
    if not d or not v or (not force and time.time() - PMW[0] < 0.5): return
    PMW[0] = time.time()
    try:
        os.makedirs(d, exist_ok=True); p = os.path.join(d, 'pm.json')
        with open(p + '.tmp', 'w', encoding='utf-8') as f: json.dump(dict(v, d=now().strftime('%Y-%m-%d')), f)
        os.replace(p + '.tmp', p)
    except Exception: pass


class PreBoard:
    """프리마켓 지금판: 묶음 등락이 0.01%p 넘게 바뀌었고 3초가 지났을 때만 다시 계산한다(08:10판 모형 — reach/intra.py pm_board)"""
    def __init__(self): self.t = 0; self.x = None; self.b = None; self.off = False
    def get(self, pm, n, frozen):
        if self.off or pm is None: return None if self.off else self.b
        if self.b is not None and (time.time() - self.t < 3 or abs(pm - self.x) < 0.01) and self.b.get('frozen') == bool(frozen): return self.b
        try:
            from reach import intra
            self.b = intra.pm_board(pm, n, frozen); self.t = time.time(); self.x = pm
        except Exception as e:
            print('프리마켓 판 계산 실패 — 시세만 보냄', type(e).__name__, str(e)[:100], flush=True); self.off = True; self.b = None
        return self.b


def premsg(st, age, rc, PB):
    """9:10판이 나오기 전에 보내는 것: 시세(px)는 늘, 프리마켓 판이 있으면 확률표도(장중 지금판과 같은 꼴 — 웹판이 그대로 그린다)"""
    n = now(); m = {'v': 1, 'ts': int(time.time() * 1000), 'asof': n.strftime('%Y-%m-%d %H:%M:%S'), 'for_date': n.strftime('%Y-%m-%d'), 'px': {k: v for k, v in st.items() if v}, 'age': age or {}, 'rc': rc}
    if PB and PB.get('for_date') == m['for_date']:
        m.update(base='프리마켓(NXT 대형주 묶음)', base_asof=PB['asof'][:16], scale=1, has_n=False, levels_n=PB['levels_n'], ref_price=dict(PB['ref_price']),
                 ladders={k: {'p': v['p'], 'q': v['q'], 'seen': None} for k, v in PB['ladders'].items()},
                 pm={'x': PB['pm'], 'n': PB['n'], 'frozen': PB['frozen'], 'extra': PB['extra'], 'status': PB['status']})
    return m


def quant(levels, p, sign):
    """사다리에서 10·50·90% 값(기준 대비 %). 사다리가 닿지 않는 쪽은 None"""
    out = {}
    for qq, target in (('0.1', 90.0), ('0.5', 50.0), ('0.9', 10.0)):
        v = None
        if p[0] >= target:
            for i in range(1, len(p)):
                if p[i] < target:
                    v = levels[i - 1] + (levels[i] - levels[i - 1]) * (p[i - 1] - target) / max(p[i - 1] - p[i], 1e-9); break
            else: v = levels[-1]
        out[qq if sign > 0 else {'0.1': '0.9', '0.5': '0.5', '0.9': '0.1'}[qq]] = None if v is None else round(sign * v, 2)
    return out


class Live:
    """2026-12-09(사용자 "지금판 실시간이 변동이 없음"): 09:10판만 있을 때는 고가·저가가 바뀔 때만 표가 바뀌었다.
    장중 판(10:00·13:00·14:50판)과 같은 모형 — 남은 장에 지금보다 얼마나 더 오를·내릴지(20일 평균 하루 폭·지금까지의 하루 폭으로 위치·폭) — 을
    지금 시세로 바로 계산해, 가격·고가·저가·남은 시간이 바뀔 때마다 표가 바뀌게 한다. 10:00 전에는 10:00판 모형을 남은 시간 비율로 늘려 쓴다(검증 전)."""
    TT = (('1000', 600), ('1300', 780), ('1450', 890))
    def __init__(self): self.t = 0.0; self.M = None; self.park = {}; self.why = ''
    def models(self):
        if self.M is not None and time.time() - self.t < 600: return self.M
        self.t = time.time()
        try:
            from reach.intra import LS, PARAMS
            P = json.load(open(PARAMS)); self.M = {k: LS.load(v) for k, v in P['models'].items() if k.endswith(('_ru', '_rd'))}
            pre = {}
            try: pre = json.load(open(os.path.join(DATA, 'pre.json'), encoding='utf-8'))
            except Exception: pass
            F = pre.get('features') or {}; d = P.get('daily') or {}
            ok = pre.get('for_date') == now().strftime('%Y-%m-%d') and F.get('park20') is not None
            self.park = {'S': F.get('park20') if ok else d.get('park'), 'F': (F.get('fpark20') if ok else d.get('fpark')) or (F.get('park20') if ok else d.get('park'))}
            self.why = '' if ok else f"06:50판이 오늘 것이 아니라 20일 폭은 학습 때({d.get('date')}) 값"
        except Exception as e:
            print('실시간 모형을 읽지 못함 — 예전 방식으로 계산', type(e).__name__, str(e)[:80], flush=True); self.M = {}
        return self.M


def live_ladders(B, st, age, rc, LV):
    """Live 모형으로 지금 바로 계산한 지금판. 모형이 없으면 None(예전 방식으로 돌아감)"""
    M = LV.models()
    if not M: return None
    import numpy as np, pandas as pd
    n = now(); hm = n.hour * 60 + n.minute + n.second / 60
    T, t0 = '1000', 600
    for k, m0 in LV.TT:
        if hm >= m0: T, t0 = k, m0
    sc = min(1.2, max(0.05, (rem(hm) / rem(t0)) ** 0.5))
    lv = np.array(B['levels'], float); lvl = [float(x) for x in lv]; out = {}; rp = {}; used = False
    for I in ('S', 'F'):
        d = st.get(I); mu_, md_ = M.get(f'{T}_{I}_ru'), M.get(f'{T}_{I}_rd')
        if not d or not d.get('h') or not d.get('l') or mu_ is None or md_ is None: continue
        p, hi, lo = d['p'], d['h'], d['l']; pk = LV.park.get(I)
        row = pd.DataFrame([{('park' if I == 'S' else 'fpark'): pk, f'{T}_{I}_rng': 100 * (hi - lo) / p}]).astype(float)
        up = lambda y: mu_.sf(row, np.asarray(y, float) / sc)[0]            # P(남은 장 고가가 지금보다 y% 이상)
        dn = lambda y: 1 - md_.sf(row, np.asarray(y, float) / sc)[0]        # P(남은 장 저가가 지금보다 y% 이하), y < 0
        refs = {'c': (B.get('ref_price') or {}).get(I + '_c'), 'o': d.get('o') or (B.get('ref_price') or {}).get(I + '_o')}
        rp[I + '_n'] = p
        for r, ref in refs.items():
            if not ref: continue
            rp[f'{I}_{r}'] = ref
            upx = ref * (1 + lv / 100); dnx = ref * (1 - lv / 100)
            pu = np.where(hi >= upx - 1e-9, 1.0, up(100 * (upx / p - 1))); pd_ = np.where(lo <= dnx + 1e-9, 1.0, dn(100 * (dnx / p - 1)))
            for side, pr, sign, ext in (('up', pu, 1, hi), ('dn', pd_, -1, lo)):
                pr = [round(float(max(0.0, min(1.0, v))) * 100, 1) for v in pr]
                out[f'{I}_{r}_{side}'] = {'p': pr, 'seen': round((ext / ref - 1) * 100, 1), 'q': {k: (None if v is None else float(v)) for k, v in quant(lvl, pr, sign).items()}}
        out[f'{I}_n_up'] = {'p': [round(float(v) * 100, 1) for v in up(lv)]}
        out[f'{I}_n_dn'] = {'p': [round(float(v) * 100, 1) for v in dn(-lv)]}
        used = True
    if not used: return None
    lab = {'1000': '10:00판', '1300': '13:00판', '1450': '14:50판'}[T]
    return {'v': 1, 'ts': int(time.time() * 1000), 'asof': n.strftime('%Y-%m-%d %H:%M:%S'), 'for_date': B['for_date'], 'base': f'{lab} 모형(지금 시세로 바로 계산)', 'base_asof': n.strftime('%Y-%m-%d %H:%M:%S'),
            'scale': round(sc, 3), 'has_n': True, 'live': True, 'live_note': LV.why, 'levels_n': len(lv), 'ref_price': rp, 'ladders': out,
            'px': {k: v for k, v in st.items() if v}, 'age': age or {}, 'rc': rc}


def ladders(B, st, age=None, rc=0):
    """지금판: 바탕 판의 분포를 지금 가격·지금까지의 고가·저가·남은 시간으로 다시 본 확률표(검증 전).
    · 10:00판 이후: 바탕 판의 '지금 가격 기준' 분포(남은 장에 x% 더 오를·내릴 확률)를 남은 시간의 제곱근만큼 줄여 지금 가격에서 다시 잰다.
    · 09:10판만 있을 때: 09:10판 사다리를 지금까지의 고가·저가에서 잘라 다시 나눈다(09:10판 계산과 같은 방식)."""
    n = now(); hm = n.hour * 60 + n.minute + n.second / 60; lv = B['levels']; L = B['ladders']; out = {}; rp = {}
    a = B['asof'][-5:]; hm0 = int(a[:2]) * 60 + int(a[3:])
    sc = min(1.2, max(0.05, (rem(hm) / rem(hm0)) ** 0.5))
    for I in ('S', 'F'):
        d = st.get(I)
        if not d: continue
        nl = (L.get(I + '_n_up') or {}).get('p'), (L.get(I + '_n_dn') or {}).get('p')
        refs = {'c': (B.get('ref_price') or {}).get(I + '_c'), 'o': d.get('o') or (B.get('ref_price') or {}).get(I + '_o')}
        rp[I + '_n'] = d['p']
        for r, ref in refs.items():
            if not ref: continue
            rp[f'{I}_{r}'] = ref
            for side, sign, ext, npl in (('up', 1, d['h'], nl[0]), ('dn', -1, d['l'], nl[1])):
                seen = sign * (ext / ref - 1) * 100
                base = (L.get(f'{I}_{r}_{side}') or {}).get('p')
                if npl: pr = [100.0 if x <= seen + 1e-9 else interp(npl, sign * (ref * (1 + sign * x / 100) / d['p'] - 1) * 100 / sc) for x in lv]
                elif base:
                    den = interp(base, seen)
                    pr = [100.0 if x <= seen + 1e-9 else (min(100.0, interp(base, x) / den * 100) if den > 0 else 0.0) for x in lv]
                else: continue
                pr = [round(max(0.0, min(100.0, v)), 1) for v in pr]
                out[f'{I}_{r}_{side}'] = {'p': pr, 'seen': round(sign * seen, 1), 'q': quant(lv, pr, sign)}
        for side, npl in (('up', nl[0]), ('dn', nl[1])):
            if npl: out[f'{I}_n_{side}'] = {'p': [round(interp(npl, x / sc), 1) for x in lv]}
    return {'v': 1, 'ts': int(time.time() * 1000), 'asof': n.strftime('%Y-%m-%d %H:%M:%S'), 'for_date': B['for_date'], 'base': B.get('label'), 'base_asof': B['asof'],
            'scale': round(sc, 3), 'has_n': bool(L.get('S_n_up')), 'levels_n': len(lv), 'ref_price': rp, 'ladders': out,
            'px': {k: v for k, v in st.items() if v}, 'age': age or {}, 'rc': rc}   # px(시세)는 중계가 등록된 기기에만 보낸다


PATH = {}; PATHF = {}; PATH_T = [0.0]   # PATHF = 선물 1분 경로(예측 그래프의 실제 선, 2026-12-13)


def path_restore(relay):
    """다시 시작했을 때(오전→오후 교대) 앞 실행이 보내던 오늘 경로를 중계에서 되받는다 — 못 받으면 지금부터 쌓는다"""
    for _ in range(4):
        try:
            j = requests.get(relay.rstrip('/') + '/last', timeout=8).json() or {}; p = j.get('path') or {}
            if p.get('d') == now().strftime('%Y-%m-%d') and p.get('t') and p.get('S'):
                for t, v in zip(p['t'], p['S']): PATH.setdefault(t, v)
                for t, v in zip(p.get('tF') or [], p.get('F') or []): PATHF.setdefault(t, v)
                print('오늘 1분 경로 되받음', len(PATH), '개', flush=True); return
        except Exception: pass
        time.sleep(3)


class RelayOut:
    """중계로 보내는 길(2026-12-28 업그레이드 요청 U-1224-21 (가), 사용자 승인 12/27).
    전에는 시세를 받는 반복 안에서 중계에 붙기를 기다려(한 번에 최대 10초), 중계가 안 받는 동안 선물 체결 1초 기록도 같이 멈췄다(12/24 11:36~11:37 — 19초 끊김).
    이제 붙기와 보내기는 뒤에서 하고 반복은 기다리지 않는다. 가장 새 글 하나만 들고 있고, 못 붙는 동안 나온 글은 버린다(다음 글이 덮음). 실패하면 5초 뒤 다시 붙는다.
    한국투자 접속·등록·조회와는 상관없다."""
    def __init__(self, url, key):
        self.url = url.replace('https://', 'wss://') + '/pub'; self.hdr = {'Authorization': 'Bearer ' + key}
        self.st = 'idle'; self.msg = None; self.busy = False; self.sent = 0; self.ev = asyncio.Event(); self.task = asyncio.create_task(self._run())

    def ok(self): return self.st in ('idle', 'up')      # 붙는 중·쉬는 중이면 보낼 글을 만들지 않는다

    def put(self, text, label): self.msg = (text, label); self.ev.set()

    async def _run(self):
        import websockets
        while True:
            await self.ev.wait(); self.st = 'open'; t0 = time.time()      # 보낼 것이 생기면 그때 붙는다(전과 같음)
            try:
                async with websockets.connect(self.url, additional_headers=self.hdr, open_timeout=10) as ws:
                    try:
                        if time.time() - t0 > 1: self.msg = None          # 붙는 데 오래 걸렸으면 그 글은 옛 값
                        self.st = 'up'
                        while True:
                            await self.ev.wait(); self.ev.clear(); m, self.msg = self.msg, None
                            if not m: continue
                            self.busy = True; await ws.send(m[0]); self.busy = False; self.sent += 1
                            if self.sent in (1, 100) or self.sent % 5000 == 0: print('중계로 보냄', self.sent, '번째', now().strftime('%H:%M:%S'), '바탕', m[1], flush=True)
                    finally: self.st = 'rest'; self.busy = False
            except Exception as e: print('중계 전송 실패', type(e).__name__, str(e)[:80], flush=True)
            self.st = 'rest'; await asyncio.sleep(5); self.msg = None; self.ev.clear(); self.st = 'idle'

    async def close(self):
        """끝낼 때 — 아직 못 나간 마지막 글을 2초까지 기다려 준다"""
        t0 = time.time()
        while self.st == 'up' and (self.ev.is_set() or self.busy) and time.time() - t0 < 2: await asyncio.sleep(0.02)
        self.task.cancel(); await asyncio.wait({self.task}, timeout=2)


async def run(a):
    import websockets
    key = approval(); code = front_code()[0]
    subs = [('H0UPCNT0', '2001'), ('H0IFCNT0', code)] + ([('H0IFCNT0', '101' + code[3:])] if a.probe else [])
    relay = os.environ.get('RT_RELAY_URL'); rkey = os.environ.get('RT_RELAY_KEY')
    if relay: path_restore(relay)
    end = now() + timedelta(seconds=a.probe) if a.probe else now().replace(hour=int(a.until[:2]), minute=int(a.until[3:]), second=0)
    st = {'S': None, 'F': None, 'N': None}; cnt = {}; gaps = {}; last = {}; samples = {}; dirty = False; acks = []
    # NXT 프리마켓 묶음: 08:50 전에 시작했을 때만 30종목을 더 구독하고, 08:50 에 푼다. 구독 뒤 20초 안에 연결이 두 번 끊기면 그날은 NXT 를 끈다(원래 중계를 지키기 위해).
    W = {}; nxv = {}; nx_on = False; nx_fail = 0; nx_t = 0.0; pre = PreBoard(); hmn_ = lambda: now().hour * 60 + now().minute
    if not a.no_nxt:
        try: W = {x['code']: x['w'] for x in json.load(open(os.path.join(ROOT, 'reach', 'basket.json'), encoding='utf-8'))['stocks']}
        except Exception as e: print('묶음 종목을 읽지 못해 NXT 를 받지 않음', type(e).__name__, flush=True)
    pub = RelayOut(relay, rkey) if relay and rkey else None; rlast = 0.0; back = 1; boards = Boards(); nob = 0; rc = -1; LV = Live()
    # 1초 기록(2026-12-02 사용자 요청 "1초 단위로 확인" — 투자자별 수급은 30초마다만 바뀌어 초 단위 시험에는 체결 자료가 필요):
    # 선물 체결을 1초마다 묶어 가격·누적 거래량·오른 체결량(buy)·내린 체결량(sell)·체결 수와 지수 값을 적는다. 방향은 직전 체결가 대비(같으면 앞 방향).
    tk = None; sec = None; agg = None; lastp = None; dirn = 0; shown = False
    WIN = live_win()                                                                        # 시세 멈춤을 보는 시간(그날 한 번 정함)
    if a.ticks:
        day = now().strftime('%Y-%m-%d'); tp = os.path.join(a.ticks, 'flow', day[:7], day + '_tick.csv'); os.makedirs(os.path.dirname(tp), exist_ok=True)
        nw = not os.path.exists(tp); tk = open(tp, 'a', buffering=1)
        if nw: tk.write('ts,fut,cumvol,buy,sell,n,k200,lag\n')   # lag(2026-12-07 대시보드 연구소): 그 1초 동안 받은 선물 체결의 (받은 시각 − 거래소 체결 시각) 평균(초). 호출을 늘리지 않는다 — 이미 받는 체결 통보의 체결 시각 칸만 읽음
    # 주식선물 원자료 기록(2026-12-16 사용자 "실전키로 진행해야 맞는 것 아닌가?") — 이 접속에 등록만 더하고 원문을 파일에 적는다(reach/fxrec.py).
    # 지수·선물 계산은 H0ZF 글을 보지 않는다. 준비는 뒤에서 하고(시작을 늦추지 않게), 어떤 오류든 기록만 끄고 중계는 그대로 둔다.
    FX = None; fx_task = None; fx_err = 0; fx_body = 0.0
    if getattr(a, 'fx', '') and not a.probe:
        try:
            from reach import fxrec
            fx_task = asyncio.create_task(asyncio.to_thread(fxrec.make, a.fx))
        except Exception as e: print('주식선물 원자료 기록을 못 켬 — 중계는 그대로', type(e).__name__, flush=True)
    while now() < end:
        try:
            async with websockets.connect(WS, ping_interval=None, open_timeout=15) as ws:
                for tr, k in subs: await ws.send(sub(key, tr, k)); await asyncio.sleep(0.3)
                back = 1; rc += 1; t_conn = time.time()
                if FX is not None: FX.connected()
                if W and nx_fail < 2 and hmn_() < NX_END and now().hour >= 7:
                    try:
                        for c in W: await ws.send(sub(key, 'H0NXCNT0', c)); await asyncio.sleep(0.1)
                        nx_on = True; nx_t = time.time(); print('NXT 프리마켓', len(W), '종목 구독', now().strftime('%H:%M:%S'), flush=True)
                    except Exception as e: print('NXT 구독 실패', type(e).__name__, str(e)[:80], flush=True); nx_on = False
                while now() < end:
                    try: msg = await asyncio.wait_for(ws.recv(), timeout=1.0)
                    except asyncio.TimeoutError: msg = None
                    if FX is not None and msg and msg[0] == '0' and msg[2:6] == 'H0ZF':      # 주식선물 원문 → 파일에만(아래 계산은 안 봄)
                        FX.on(msg)
                        if time.time() - fx_body < 0.2: continue                              # 아래 할 일(스스로 고치기·중계 살아 있음·등록 풀기)은 0.2초에 한 번은 꼭 돎 — 주식선물 글만 계속 와도
                        msg = None
                    fx_body = time.time()
                    if fx_task is not None and fx_task.done():
                        try: FX = fx_task.result()
                        except Exception as e: print('주식선물 원자료 기록을 못 켬 — 중계는 그대로', type(e).__name__, flush=True)
                        fx_task = None
                    if FX is not None and not FX.dead:
                        try: await FX.tick(ws, key, sub, nx_on, asyncio.sleep, used=len(subs) + (len(W) if nx_on else 0))
                        except Exception as e:
                            FX.on_ = False; fx_err += 1
                            if fx_err >= 3: FX.dead = True
                            print('주식선물 등록 오류', fx_err, type(e).__name__, str(e)[:80], '— 기록만 끔' if FX.dead else '— 다시 해 봄', flush=True)
                    if msg and msg[0] in '01':
                        for k, d, raw in parse(msg, subs):
                            if k[0] == 'N' and len(k) > 1:                 # NXT 종목 체결 → 묶음 등락만 고친다
                                if hmn_() < NX_END:
                                    nxv[k[2:]] = d['r']; x, n_, w_ = nx_basket_now(nxv, W); cnt['N'] = cnt.get('N', 0) + 1; last['N'] = time.time()
                                    if x is not None: st['N'] = {'p': round(x, 4), 'n': n_, 'w': round(w_, 3), 't': d['t']}; dirty = True; pm_save(a.ticks, st['N'])
                                continue
                            st[k] = d; dirty = True; t = time.time()
                            if tk and k == 'F':
                                try:
                                    if not shown: shown = True; print('선물 체결 한 줄(칸 수', len(raw), ')', raw[:40], flush=True)
                                    v = fnum(raw[9]) or 0.0
                                    if lastp is not None and d['p'] != lastp: dirn = 1 if d['p'] > lastp else -1
                                    lastp = d['p']; n1 = now(); s1 = n1.strftime('%H:%M:%S')
                                    if s1 != sec:
                                        if agg: tk.write(f"{sec},{agg[0]},{agg[1]},{agg[2]:.0f},{agg[3]:.0f},{agg[4]},{(st['S'] or {}).get('p', '')},{(f'{agg[5] / agg[6]:.2f}' if agg[6] else '')}\n")
                                        sec = s1; agg = [d['p'], raw[10], 0.0, 0.0, 0, 0.0, 0]
                                    agg[0] = d['p']; agg[1] = raw[10]; agg[4] += 1
                                    tt = str(d.get('t') or '')                      # 거래소 체결 시각 HHMMSS(초 단위로 잘려 있어 늦음이 평균 0.5초쯤 크게 나온다)
                                    if len(tt) >= 6 and tt[:6].isdigit():
                                        lg = (n1.hour * 3600 + n1.minute * 60 + n1.second + n1.microsecond / 1e6) - (int(tt[:2]) * 3600 + int(tt[2:4]) * 60 + int(tt[4:6]))
                                        if -3600 < lg < 3600: agg[5] += lg; agg[6] += 1
                                    if dirn > 0: agg[2] += v
                                    elif dirn < 0: agg[3] += v
                                except Exception as e:
                                    print('1초 기록 오류 — 기록만 끔', type(e).__name__, str(e)[:80], flush=True); tk = None
                            cnt[k] = cnt.get(k, 0) + 1
                            if k in last: gaps.setdefault(k, []).append(t - last[k])
                            last[k] = t
                            if a.probe and len(samples.setdefault(k, [])) < 2: samples[k].append(raw[:14])
                    # 스스로 고치기(2026-12-02 오류 감시): 장중인데 한쪽 시세가 45초 넘게 안 오면 연결을 끊고 다시 붙는다
                    hmn = now().hour * 60 + now().minute
                    for k, (a0, a1) in WIN.items():                       # 보는 시간은 live_win() — 마감 단일가·늦은 개장 날에는 다시 붙지 않음
                        if not a.probe and a0 <= hmn <= a1 and time.time() - max(last.get(k, 0), t_conn) > 45:
                            raise RuntimeError(('지수' if k == 'S' else '선물') + ' 시세가 45초 넘게 안 옴')
                    if nx_on and hmn_() >= NX_END:                        # 프리마켓 끝: 구독을 풀고 마지막 묶음 값은 그대로 둔다
                        nx_on = False; pm_save(a.ticks, st['N'], True)
                        try:
                            for c in W: await ws.send(sub(key, 'H0NXCNT0', c, on=False)); await asyncio.sleep(0.05)
                            print('NXT 구독 풂', now().strftime('%H:%M:%S'), '· 마지막 묶음', st.get('N'), flush=True)
                        except Exception as e: print('NXT 구독 풀기 실패(다음 연결부터는 구독하지 않음)', type(e).__name__, flush=True)
                    if msg and msg[0] in '01': pass
                    elif msg:
                        j = json.loads(msg); h = j.get('header', {})
                        if h.get('tr_id') == 'PINGPONG': await ws.send(msg)
                        else:
                            acks.append(f"{h.get('tr_id')} {h.get('tr_key')}: {j.get('body', {}).get('msg1')}"); print('응답', acks[-1], flush=True)
                            if FX is not None and 'MAX SUBSCRIBE' in str(j.get('body', {}).get('msg1', '')).upper():      # 한도 넘음 — 주식선물을 바로 풀고 그날 끔(원래 수집이 먼저)
                                FX.over()
                                try: await FX.off(ws, key, sub, asyncio.sleep, '한도 넘음 응답')
                                except Exception: FX.on_ = False
                    # 중계로 보내기: 바뀐 것이 있을 때만, 0.5초에 한 번까지(잠잠해도 15초에 한 번은 보내 살아 있음을 알림). 시세 값은 보내지 않고 확률표만 보낸다.
                    if pub is not None and pub.ok() and ((dirty and time.time() - rlast >= 0.5) or time.time() - rlast >= 15) and (st['S'] or st['F'] or st['N']):
                        try:
                            B = boards.get()
                            ages = {k: round(time.time() - v, 1) for k, v in last.items()}
                            if B is None:                                 # 9:10판 전: 시세는 바로 보내고(통합 결론이 개장부터 씀), 프리마켓 판이 있으면 확률표도 보낸다
                                PB = pre.get((st['N'] or {}).get('p'), (st['N'] or {}).get('n'), hmn_() >= NX_END) if st['N'] else None
                                out = premsg(st, ages, rc, PB); nob += 1
                                if nob % 600 == 1: print('9:10판 전 — 시세' + ('·프리마켓 판' if 'ladders' in out else '만') + ' 보냄', now().strftime('%H:%M:%S'), st.get('N'), flush=True)
                            else:
                                out = None
                                if B.get('asof', '')[-5:] >= '09:05':
                                    try: out = live_ladders(B, st, ages, rc, LV)
                                    except Exception as e:
                                        if not getattr(LV, 'err', 0): print('실시간 모형 계산 오류 — 예전 방식', type(e).__name__, str(e)[:80], flush=True)
                                        LV.err = 1
                                if out is None: out = ladders(B, st, ages, rc)
                            # 오늘 1분 경로(코스피200 현물) — 통합 결론의 장중 그래프용(2026-12-03). 5초에 한 번만 붙인다
                            mm_ = now().strftime('%H%M')
                            if st['S'] and st['S'].get('p') and '0900' <= mm_ <= '1530': PATH[mm_] = st['S']['p']
                            if st['F'] and st['F'].get('p') and '0845' <= mm_ <= '1545': PATHF[mm_] = st['F']['p']
                            if PATH and time.time() - PATH_T[0] >= 5:
                                PATH_T[0] = time.time(); ks_ = sorted(PATH); kf_ = sorted(PATHF); out['path'] = {'d': now().strftime('%Y-%m-%d'), 't': ks_, 'S': [PATH[x] for x in ks_], 'tF': kf_, 'F': [PATHF[x] for x in kf_]}
                            pub.put(json.dumps(out, ensure_ascii=False, separators=(',', ':')), (B or {}).get('label', '9:10판 전(시세·프리마켓)'))      # 붙기·보내기는 뒤에서(RelayOut)
                            rlast = time.time(); dirty = False
                        except Exception as e:
                            print('중계로 보낼 글을 만들지 못함', type(e).__name__, str(e)[:80], flush=True); rlast = time.time() + 5
        except Exception as e:
            if nx_on and time.time() - nx_t < 20:
                nx_fail += 1
                if nx_fail >= 2: print('NXT 구독 직후 연결이 두 번 끊김 — 오늘은 NXT 를 받지 않음(지수·선물 중계는 그대로)', flush=True)
            nx_on = False
            if FX is not None: FX.dropped()
            print('실시간 연결 끊김', type(e).__name__, str(e)[:100], '— 다시 연결', flush=True)
            await asyncio.sleep(back); back = min(back * 2, 30)
    if FX is not None: FX.close()
    if pub is not None: await pub.close()
    med = lambda v: sorted(v)[len(v) // 2] if v else None
    print('받은 건수', cnt, '· 보통 간격(초)', {k: round(med(v), 2) for k, v in gaps.items()}, '· 중계로 보낸 수', pub.sent if pub else 0)
    if a.probe:
        for k, v in samples.items():
            for r in v: print('표본', k, r)
        print('마지막', st)


async def listen(sec):
    """중계를 받는 쪽에서 시험: 몇 건이 오고, 계산부터 도착까지 얼마나 걸리는지"""
    import websockets
    url = os.environ.get('RT_RELAY_URL', 'https://kospi-rt-relay.june1579.workers.dev').replace('https://', 'wss://') + '/sub' + (('?d=' + os.environ['RT_DEV']) if os.environ.get('RT_DEV') else '')
    lat = []; n = 0; t0 = time.time(); last = None
    async with websockets.connect(url, open_timeout=15) as ws:
        while time.time() - t0 < sec:
            try: m = await asyncio.wait_for(ws.recv(), timeout=1.0)
            except asyncio.TimeoutError: continue
            try: j = json.loads(m)
            except Exception: continue
            if j.get('type') == 'role': print('역할', j, flush=True); continue
            if 'ladders' not in j: continue
            n += 1; last = j
            if n > 1: lat.append(time.time() * 1000 - j['ts'])   # 첫 건은 저장돼 있던 옛 값일 수 있다
    lat.sort()
    print('받은 건수', n, '· 계산→도착(ms) 보통', round(lat[len(lat) // 2]) if lat else None, '· 느린 5%', round(lat[int(len(lat) * 0.95)]) if lat else None)
    if last: print('시세 포함', 'px' in last, '· 시세 나이', last.get('age'), '· 다시 연결', last.get('rc'), '· 현물', (last.get('px') or {}).get('S'))
    if last: print('마지막', last.get('asof'), '바탕', last.get('base'), 'scale', last.get('scale'), '칸', list(last.get('ladders', {}))[:12], 'S_c_up', (last['ladders'].get('S_c_up') or {}).get('p', [])[:40:5])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--probe', type=int, default=0); ap.add_argument('--until', default='15:46'); ap.add_argument('--listen', type=int, default=0); ap.add_argument('--ticks', default=''); ap.add_argument('--no-nxt', action='store_true', help='NXT 프리마켓 구독을 끔')
    ap.add_argument('--fx', default='', help='주식선물 호가·체결 원자료를 적을 폴더(reach/fxrec.py) — 비우면 안 받음')
    a = ap.parse_args()
    if a.listen: asyncio.run(listen(a.listen)); sys.exit(0)
    if not a.probe and not (os.environ.get('RT_RELAY_URL') and os.environ.get('RT_RELAY_KEY')): print('중계 주소·키가 없어 실시간 중계를 하지 않음'); sys.exit(0)
    asyncio.run(run(a))

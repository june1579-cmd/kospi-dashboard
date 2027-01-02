#!/usr/bin/env python3
"""종목 패턴 — 장중 실시간 추정·중계(2026-12-09 사용자 선택 "장중 실시간까지").

값이 오는 길(한국투자 호출을 거의 늘리지 않는다):
  · 시세·외국인/기관 가집계(상위 종목) = 테마 강세 실시간(theme/rt.py)이 받는 값을 stockpat/hook.py 가 중계 spatpx 채널로 보낸 것(약 40초)
  · 관심 종목(내 종목 + 확률이 한쪽으로 크게 쏠린 종목, 최대 60개)만 이 작업이 직접: 종목 외국인·기관 가집계(10분마다) · 종목 프로그램 매매(10분마다, 5분 엇갈림)
    → 평균 초당 0.2건 안팎(같은 키 한도 실측 초당 18건 안팎 — 테마 강세·돈의 흐름 실시간과 나눠 씀). 정규장(09:00~15:30)에만 부른다.
실시간 추정(관찰 — 확정 예측과 섞지 않음): 오늘 KRX 종가가 어제 종가보다 높을 확률.
  저녁 확정 확률 p(시장 보정 값이 있으면 그것)를 하루 기울기 μ = σ·Φ⁻¹(p) 로 바꾸고(σ = 20일 일간 변동성), 남은 장 비율 f 로
  P = Φ((지금 등락 + μ·f) / (σ·√f)). 장 시작 전에는 f = 1(넥스트레이드 프리마켓 등락을 지금 등락으로), 15:30 뒤에는 KRX 종가로 결론.
보내는 글(spat 채널): tick(약 40초마다 — 종목별 현재가·기준가·실시간 추정·가집계·프로그램) → 웹판 docs/stockpat/ 가 받는다.
기록(--out): rt/날짜.csv — 09:30·10:30·11:30·13:00·14:00·15:00·15:20 에 낸 실시간 추정(저녁 분석이 채점) · last.json(마지막 tick — 중계에 못 붙는 화면용)
  python stockpat/rt.py --until 12:00 --out _out
"""
import argparse, csv, json, math, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
Q = '/uapi/domestic-stock/v1/quotations/'
CHECK = ['09:30', '10:30', '11:30', '13:00', '14:00', '15:00', '15:20']


def ncdf(x): return 0.5 * math.erfc(-x / math.sqrt(2))


def nppf(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    # Acklam 근사
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    if p < 0.02425:
        q = math.sqrt(-2 * math.log(p)); return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > 1 - 0.02425:
        q = math.sqrt(-2 * math.log(1 - p)); return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    q = p - 0.5; r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def sess_hm(date):
    """그날 정규장 개장·마감(분). 보통 09:00·15:30, 바뀐 날은 pkg/holidays_kr.json short_sessions(예: 2027-01-04 10:00 개장). 표를 못 읽으면 평소 시각.
    2026-12-30 연구소 실험: 10:00 에 여는 날 09:30 기록이 거래 없는 값(등락 0)으로 남아 채점에 섞이지 않게"""
    o, c = 9 * 60, 15 * 60 + 30
    try:
        for r in json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('short_sessions') or []:
            if r.get('date') == date:
                if r.get('open'): o = int(r['open'][:2]) * 60 + int(r['open'][3:5])
                if r.get('close'): c = int(r['close'][:2]) * 60 + int(r['close'][3:5])
    except Exception as e: print('개장 시각 표를 못 읽음(09:00~15:30 으로 봄):', type(e).__name__, flush=True)
    return o, c


def f_rem(n, o=9 * 60, c=15 * 60 + 30):
    hm = n.hour * 60 + n.minute + n.second / 60.0
    if hm < o: return 1.0
    if hm >= c: return 0.0
    return max(0.0, (c - hm) / float(c - o))


def est(r, p, sig, fr):
    if r is None or p is None or not sig or sig <= 0: return None
    mu = sig * nppf(p)
    if fr <= 1e-6: return 1.0 if r > 0 else 0.0
    return ncdf((r + mu * fr) / (sig * math.sqrt(fr)))


def rget(url):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'stockpat-rt'}), timeout=15).read().decode())


def fnum(v):
    try: return float(str(v).replace(',', '').strip())
    except Exception: return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--until', default='20:00'); ap.add_argument('--out', default='_out'); ap.add_argument('--gap', type=float, default=0.6)
    ap.add_argument('--focus', type=int, default=60); a = ap.parse_args()
    n0 = now(); today = n0.strftime('%Y-%m-%d')
    try: hol = set(json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays') or [])
    except Exception: hol = set()
    if n0.weekday() >= 5 or today in hol: print('거래일이 아님 — 끝', today); return 0
    try: S = json.load(open(os.path.join(ROOT, 'docs', 'stockpat', 'data', 'stockpat.json'), encoding='utf-8'))
    except Exception: S = {}
    if not S.get('ok'): print('종목 패턴 요약이 아직 없음 — 끝'); return 0
    C = {k: i for i, k in enumerate(S['cols'])}; R = {r[C['code']]: r for r in S['rows'] if r[C['c']] is not None}
    asof = S.get('asof'); s_o, s_c = sess_hm(today)
    if (s_o, s_c) != (540, 930): print(f'개장·마감이 바뀐 날 — {s_o // 60:02d}:{s_o % 60:02d}~{s_c // 60:02d}:{s_c % 60:02d}', flush=True)
    model = {}
    for c, r in R.items():
        p = r[C['p1a']] if r[C['p1a']] is not None else r[C['p1']]
        sig = r[C['vol20']]
        if p is not None and sig: model[c] = (p, sig)
    # 관심 종목: 내 종목 + 확률이 한쪽으로 크게 쏠린 종목(거래대금 30억 넘는 것) — 최대 --focus
    mine = [c for c, r in R.items() if 'W' in (r[C['why']] or '')]
    liquid = [c for c, r in R.items() if (r[C['adv']] or 0) >= 30 and c in model]
    tilt = sorted(liquid, key=lambda c: -abs(model[c][0] - 0.5))
    focus = list(dict.fromkeys(mine + tilt))[:a.focus]
    end = n0.replace(hour=int(a.until[:2]), minute=int(a.until[3:]), second=0, microsecond=0)
    relay = os.environ.get('RT_RELAY_URL'); rkey = os.environ.get('RT_RELAY_KEY')
    if not relay: print('중계 주소 없음 — 끝'); return 0
    from reach.kis import KIS
    k = KIS(gap=a.gap); use_kis = k.ok()
    print(f'종목 패턴 실시간 시작 {today} {n0:%H:%M} → {a.until} · 모형 {len(model)}종목(기준일 {asof}) · 관심 {len(focus)}종목 · 한국투자 {"씀" if use_kis else "안 씀"}', flush=True)
    os.makedirs(os.path.join(a.out, 'rt'), exist_ok=True)
    rec_path = os.path.join(a.out, 'rt', today + '.csv'); done_chk = set()
    if os.path.exists(rec_path):
        with open(rec_path, encoding='utf-8') as f: done_chk = {r['t'] for r in csv.DictReader(f)}
    import faulthandler; faulthandler.dump_traceback_later(max(60, (end - now()).total_seconds()) + 240, exit=True)
    from websockets.sync.client import connect
    sub = None; pub = None; px = None; px_t = 0.0; sent = 0
    own_f = {}; own_at = None; prog = {}; prog_at = None; t_inv = 0.0; t_prog = time.time() - 300; last_tick = None
    try:
        j = rget(relay + '/last?ch=spatpx')
        if (j.get('px') or {}).get('date') == today: px = j['px']; px_t = time.time()
    except Exception: pass

    def send(m):
        nonlocal pub, sent
        try:
            if pub is None: pub = connect(relay.replace('https://', 'wss://') + '/pub?ch=spat', additional_headers={'Authorization': 'Bearer ' + rkey}, open_timeout=10, max_size=None)
            s = json.dumps(m, ensure_ascii=False, separators=(',', ':'))
            if len(s) > 190000: print('글이 너무 큼', len(s), flush=True); return
            pub.send(s); sent += 1
            if sent in (1, 5) or sent % 200 == 0: print('중계로 보냄', sent, '번째', now().strftime('%H:%M:%S'), len(s), '자', flush=True)
        except Exception as e:
            print('중계 전송 실패', type(e).__name__, str(e)[:60], flush=True)
            try: pub and pub.close()
            except Exception: pass
            pub = None

    # 2026-12-22: 12/22 08:01 토막(50920613724)의 러너가 한국투자에 붙지 못해 가집계 호출 540번이 모두 오류(4시간). 돈의 흐름(money/rt.py DeadWatch)과 같은 식 —
    # 조회가 10번 넘게 있던 5분 칸의 오류가 90% 이상인 일이 두 번 이어지면 수집을 끝내고(끝 코드 3) 워크플로가 새 러너로 넘긴다. 호출 수·간격 그대로(세기만 함).
    ne = lambda: getattr(k, 'neterr', k.errors)                         # 연결 오류(응답을 못 받은 것)만 — 한도 초과 응답은 세지 않음
    dw = {'c': k.calls, 'e': ne(), 't': time.time(), 'bad': 0}; dead = False; dw_on = os.environ.get('KIS_DEADWATCH_OFF') != '1'
    while now() < end:
        n = now(); hm = n.hour * 60 + n.minute
        if hm >= 20 * 60 + 2: break
        if dw_on and time.time() - dw['t'] >= 300:
            dc, de = k.calls - dw['c'], ne() - dw['e']; dw.update(c=k.calls, e=ne(), t=time.time())
            if dc >= 10: dw['bad'] = dw['bad'] + 1 if de >= dc * 0.9 else 0
            if dw['bad'] >= 2:
                dead = True; print('한국투자에 붙지 못함 — 조회가 계속 오류 · 수집을 끝내고 새 러너로 넘김(끝 코드 3)', n.strftime('%H:%M:%S'), flush=True); break
        # 1) spatpx 받기(최대 20초 기다림)
        try:
            if sub is None: sub = connect(relay.replace('https://', 'wss://') + '/sub?ch=spatpx', open_timeout=10, max_size=None)
            msg = sub.recv(timeout=20)
            if msg and msg != 'pong':
                m = json.loads(msg)
                if m.get('type') == 'px' and m.get('date') == today: px = m; px_t = time.time()
        except TimeoutError: pass
        except Exception as e:
            print('받기 연결 끊김', type(e).__name__, str(e)[:60], flush=True)
            try: sub and sub.close()
            except Exception: pass
            sub = None; time.sleep(3)
        # 2) 관심 종목 직접 조회(정규장만)
        if use_kis and s_o + 5 <= hm < s_c + 1:
            if time.time() - t_inv >= 600:
                t_inv = time.time(); got = 0
                for c in focus:
                    r = k.get(Q + 'investor-trend-estimate', 'HHPTJ04160200', {'MKSC_SHRN_ISCD': c}, tries=1)
                    rows = [x for x in (r.get('output2') or []) if isinstance(x, dict)]
                    if not rows: continue
                    lastr = max(rows, key=lambda x: str(x.get('bsop_hour_gb')))
                    fq = fnum(lastr.get('frgn_fake_ntby_qty')); oq = fnum(lastr.get('orgn_fake_ntby_qty'))
                    pr = None
                    if px and c in px.get('c', []): pr = px['p'][px['c'].index(c)]
                    if pr and fq is not None and oq is not None: own_f[c] = (round(fq * pr / 1e8, 1), round(oq * pr / 1e8, 1), str(lastr.get('bsop_hour_gb'))); got += 1
                own_at = now().strftime('%H:%M:%S'); print('가집계(관심 종목)', got, '/', len(focus), own_at, '· 호출', k.calls, '· 한도·오류', k.errors, flush=True)
            if time.time() - t_prog >= 600:
                t_prog = time.time(); got = 0
                for c in focus:
                    r = k.get(Q + 'program-trade-by-stock', 'FHPPG04650101', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': c}, tries=1)
                    rows = [x for x in (r.get('output') or []) if isinstance(x, dict) and x.get('bsop_hour')]
                    if not rows: continue
                    lastr = max(rows, key=lambda x: x['bsop_hour'])
                    v = fnum(lastr.get('whol_smtn_ntby_tr_pbmn'))
                    if v is not None: prog[c] = round(v / 1e8, 1); got += 1
                prog_at = now().strftime('%H:%M:%S'); print('종목 프로그램(관심 종목)', got, '/', len(focus), prog_at, flush=True)
        # 3) 계산·보내기(새 값이 왔거나 30초 지났을 때)
        if not px or (last_tick and px_t <= last_tick and time.time() - last_tick < 30): continue
        fr = f_rem(n, s_o, s_c); cs = px['c']; ps = px['p']; bs = px['b']
        gj = px.get('gj') or {}
        E = []; Ff = []; Oo = []; G = []
        for c, p, b in zip(cs, ps, bs):
            r = (p / b - 1) if (p and b) else None
            mm = model.get(c)
            e = est(r, mm[0], mm[1], fr) if (mm and r is not None and hm < s_c + 1) else None
            E.append(None if e is None else round(e, 3))
            if c in own_f: Ff.append(own_f[c][0]); Oo.append(own_f[c][1])
            elif c in gj: Ff.append(gj[c][0]); Oo.append(gj[c][1])
            else: Ff.append(None); Oo.append(None)
            G.append(prog.get(c))
        tick = {'type': 'tick', 'date': today, 'at': n.strftime('%H:%M:%S'), 'ts': round(time.time(), 1), 'sess': px.get('sess'), 'px_at': datetime.fromtimestamp(px['ts'], KST).strftime('%H:%M:%S'),
                'f_rem': round(fr, 3), 'asof': asof, 'c': cs, 'p': ps, 'b': bs, 'e': E, 'f': Ff, 'o': Oo, 'g': G,
                'flow_at': px.get('gj_at'), 'own_at': own_at, 'prog_at': prog_at, 'focus': focus,
                'cad': {'시세': '약 40초(테마 강세 실시간)', '가집계(상위)': '약 2분(테마 강세)', '가집계(관심)': '10분', '프로그램(관심)': '10분'}}
        send(tick); last_tick = time.time()
        json.dump({'tick': tick}, open(os.path.join(a.out, 'last.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        # 4) 정해진 시각의 실시간 추정 기록(저녁에 채점)
        hhmm = n.strftime('%H:%M')
        for t in CHECK:
            if int(t[:2]) * 60 + int(t[3:]) < s_o: continue            # 개장 전 시각은 기록하지 않음(늦은 개장 날만 걸림)
            if t in done_chk or hhmm < t or hm > int(t[:2]) * 60 + int(t[3:]) + 9: continue
            new = not os.path.exists(rec_path)
            with open(rec_path, 'a', newline='', encoding='utf-8') as f:
                w = csv.writer(f)
                if new: w.writerow(['date', 't', 'at', 'code', 'cur', 'base', 'r', 'est', 'p_model', 'sig', 'f_rem'])
                for c, p, b, e in zip(cs, ps, bs, E):
                    if e is None: continue
                    mm = model.get(c)
                    w.writerow([today, t, hhmm, c, p, b, round(p / b - 1, 5), e, round(mm[0], 4), round(mm[1], 5), round(fr, 3)])
            done_chk.add(t); print('실시간 추정 기록', t, flush=True)
    faulthandler.cancel_dump_traceback_later()
    print('끝', now().strftime('%H:%M:%S'), '· 보냄', sent, '· 호출', k.calls, '· 한도·오류', k.errors, flush=True)
    return 3 if dead else 0


if __name__ == '__main__':
    sys.exit(main())

# -*- coding: utf-8 -*-
"""money_us/rt.py — 돈의 흐름 미국판 실시간(2026-12-16 사용자 요청 "돈의흐름 미국판을 만들어 실시간 자료는 실시간으로 표기").

무엇을: 미국에서 실시간으로 받을 수 있는 것은 가격뿐이다 → 지수 ETF 넷(SPY S&P500 · QQQ 나스닥100 · DIA 다우 · IWM 러셀2000)의 가장 새 1분봉을
        10초마다 한 바퀴 받아(한국투자 해외 시세, 초당 0.4건) 실시간 중계(rtrelay 채널 moneyus)로 보낸다. 웹판 돈의 흐름 미국판 맨 위 '지금(실시간)'이 그 값을 그린다.
언제:   한국 밤(20:11 ~ 08:00, 세 토막) = 미국 프리마켓 끝 · 정규장 · 애프터마켓 앞. 한국 낮(08:00~20:10)은 이미 도는 usx-rt(채널 usx)가 QQQ 를 보내므로 조회를 늘리지 않고 화면이 그 값을 읽는다.
보내는 글(채널 moneyus — 중계가 종류별 마지막 글을 기억한다)
  tick   : 지금 값 — {ts, td(미국 거래일), stage, stage_ko, live, ref_date, t: {종목: {n, p, ref, rs, r 등락%, bar 봉 시각(한국), age 초, live, tvol 거래량, tamt 거래대금(달러), vat, day_r}}}
           기준 종가는 usx/rt.py 와 같은 방식(애프터마켓 중에는 방금 끝난 정규장 종가, 그 밖에는 앞 거래일 정규장 종가 · 공식 종가가 나오기 전에는 정규장 마지막 1분봉).
           tvol·tamt 는 한국투자 무료 시세의 그날 누적 값 — 전체 시장 값이 아니다(무료 시세는 일부 체결만 담음). 1분에 한 번만 받는다.
  series : 그 거래일의 분별 등락(1분에 한 번) — {td, x: [한국 시각], v: {종목: [등락%]}}. 뒤 토막은 중계의 마지막 series 를 이어받는다.
규칙: 조회만(주문·계좌·실시간 연결 없음). 값이 없으면 비운다(추정으로 채우지 않음). 키는 환경변수로만 읽고 찍지 않는다.
      거절된 조회는 다시 부르지 않는다(다음 바퀴에). 지난 5분 거절이 8% 를 넘으면 20초 간격으로 늦춘다.
토막이 끝날 때 money_us/data/rt_log.csv 에 한 줄, rt_last.json 에 마지막 값(중계에 붙지 못하는 화면용)을 남긴다.
사용: python money_us/rt.py --until 00:10      (워크플로 money-us-rt — 20:11→00:10 · 00:11→04:10 · 04:11→08:00)
      python money_us/rt.py --once             한 바퀴만 조회해 찍음(시험)
"""
import argparse, csv, json, os, sys, time, urllib.request
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from usx import sessions as S                  # noqa: E402
from usx import rt as U                        # noqa: E402 — 1분봉·기준 종가 조회 함수를 같이 쓴다(그 파일은 바꾸지 않음)

NY, KST = S.NY, S.KST
TICK = [('SPY', 'S&P500', 'AMS'), ('QQQ', '나스닥100', 'NAS'), ('DIA', '다우', 'AMS'), ('IWM', '러셀2000', 'AMS')]
POLL, POLL_SLOW = 10.0, 20.0
LOG_CSV = os.path.join(ROOT, 'money_us', 'data', 'rt_log.csv'); LAST_JSON = os.path.join(ROOT, 'money_us', 'data', 'rt_last.json')
LCOLS = ['date', 'time', 'start', 'td', 'stage', 'calls', 'errors', 'err_pct', 'sent', 'SPY', 'QQQ', 'DIA', 'IWM']
SRC = '한국투자 해외 시세 1분봉의 가장 새 값 · 기준 종가 대비 % · 거래대금은 무료 시세 기준(전체 시장 값 아님)'


def log(m): print(f'[{datetime.now(KST):%H:%M:%S}] {m}', flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--until', default='08:00'); ap.add_argument('--once', action='store_true'); ap.add_argument('--test', action='store_true')
    a = ap.parse_args()
    from reach.kis import KIS
    n0 = datetime.now(KST)
    end = n0.replace(hour=int(a.until[:2]), minute=int(a.until[3:]), second=0, microsecond=0)
    if end <= n0: end += timedelta(days=1)
    if not a.once and end - n0 > timedelta(hours=5): log(f'끝낼 시각({a.until})까지 5시간이 넘음 — 이 토막의 시간이 아님, 끝'); return 0
    if not a.once:                              # 끝낼 때까지 열리는 미국 세션이 하나도 없으면(주말·휴장) 돌지 않는다
        t = n0; opened = False
        while t <= end:
            if S.stage(t.astimezone(NY))[0] not in ('closed', 'pause'): opened = True; break
            t += timedelta(minutes=20)
        if not opened: log('이 토막 동안 미국 시장이 열리지 않음 — 끝'); return 0
    k = KIS(gap=2.4)
    if not k.ok(): log('한국투자 키 없음 — 끝'); return 0
    relay = os.environ.get('RT_RELAY_URL'); rkey = os.environ.get('RT_RELAY_KEY'); ch = 'moneyus-test' if a.test else 'moneyus'
    ws = None; sent = 0
    def send(m):
        nonlocal ws, sent
        if a.once or not (relay and rkey): return
        try:
            if ws is None:
                from websockets.sync.client import connect
                ws = connect(relay.replace('https://', 'wss://') + '/pub?ch=' + ch, additional_headers={'Authorization': 'Bearer ' + rkey}, open_timeout=10, max_size=None)
            ws.send(json.dumps(m, ensure_ascii=False, separators=(',', ':'))); sent += 1
            if sent in (1, 10) or sent % 360 == 0: log(f"중계로 보냄 {sent}번째 · {m.get('type')}")
        except Exception as e:
            log(f'중계 전송 실패 {type(e).__name__} {str(e)[:80]}')
            try: ws and ws.close()
            except Exception: pass
            ws = None

    ser = {'td': None, 'x': [], 'v': {s: [] for s, _, _ in TICK}}
    if relay and not a.once:
        try:
            j = json.loads(urllib.request.urlopen(urllib.request.Request(relay + '/last?ch=' + ch, headers={'User-Agent': 'money-us-rt'}), timeout=15).read().decode())
            s0 = j.get('series') or {}
            if s0.get('td') and isinstance(s0.get('x'), list) and all(len(s0.get('v', {}).get(s, [])) == len(s0['x']) for s, _, _ in TICK):
                ser = {'td': s0['td'], 'x': s0['x'], 'v': {s: s0['v'][s] for s, _, _ in TICK}}; log(f"앞 토막의 분 기록 이어받음 — 거래일 {ser['td']} · {len(ser['x'])}분")
        except Exception as e: log(f'중계의 앞 상태 읽기 실패(새로 시작) {type(e).__name__}')
    vals = {s: {'n': n, 'p': None, 'ref': None, 'rs': None, 'r': None, 'bar': None, 'age': None, 'live': False, 'tvol': None, 'tamt': None, 'vat': None, 'day_r': None} for s, n, _ in TICK}
    closes, closes_at, regbar, tried = {}, {}, {}, {}
    def ref_of(sym, ex, dd, now):
        """(기준 종가, 출처) — usx/rt.py 의 ref_of 와 같은 규칙."""
        d = dd.isoformat(); ok_at = S.sessions(dd)['post'][1] + U.CLOSE_OK
        if now >= ok_at:
            fresh = closes_at.get(sym) is not None and closes_at[sym] >= ok_at
            if not (fresh and d in closes.get(sym, {})) and time.time() - tried.get((sym, 'd'), 0) >= 300:
                tried[(sym, 'd')] = time.time()
                try: closes[sym] = U.closes_of(k, ex, sym); closes_at[sym] = U.now_ny()
                except Exception as e: log(f'{sym} 일별 종가 실패 {type(e).__name__}')
            if closes_at.get(sym) is not None and closes_at[sym] >= ok_at and closes.get(sym, {}).get(d): return closes[sym][d], '공식 종가'
        if not regbar.get((sym, d)) and time.time() - tried.get((sym, 'b', d), 0) >= 60:
            tried[(sym, 'b', d)] = time.time()
            try: regbar[(sym, d)] = U.reg_last(k, ex, sym, dd)
            except Exception as e: log(f'{sym} {U.REG_SRC} 실패 {type(e).__name__}')
        return (regbar[(sym, d)], U.REG_SRC) if regbar.get((sym, d)) else (None, None)
    def day_vol(sym, ex):
        r = k.get(U.P + 'price', 'HHDFS00000300', {'AUTH': '', 'EXCD': ex, 'SYMB': sym}, tries=1)
        o = r.get('output') or {}
        return (U.fnum(o.get('tvol')), U.fnum(o.get('tamt'))) if r.get('rt_cd') == '0' else (None, None)

    log(f"돈의 흐름 미국판 실시간 시작 {n0:%Y-%m-%d %H:%M} → {end:%m-%d %H:%M} · 채널 {ch}")
    poll = POLL; err0 = k.errors; call0 = k.calls; t_err = time.time(); last = None; t_hb = t_log = t_ser = 0.0; loops = 0; last_stage = None; vi = 0
    dead = False                                                       # 2026-12-22: 도는 도중 한국투자에 못 붙게 되면(reach/kis.py dead 표시) 끝 코드 3 → 워크플로가 새 러너로 넘김
    while True:
        t0 = time.time(); now = U.now_ny()
        if not a.once and datetime.now(KST) >= end: break
        if not a.once and getattr(k, 'dead', False): dead = True; log('한국투자에 붙지 못함 — 조회가 계속 연결 오류 · 수집을 끝내고 새 러너로 넘김(끝 코드 3)'); break
        st, td = S.stage(now); live = bool(td) and U.has_data(st, td, now)
        if st != last_stage: log(f'미국 세션: {S.NAMES.get(st, st)}' + (f' · 거래일 {td}' if td else '') + ('' if live else ' — 분봉이 오지 않는 시간이라 받지 않음')); last_stage = st
        tds = td.isoformat() if td else None
        if tds and ser['td'] != tds: ser = {'td': tds, 'x': [], 'v': {s: [] for s, _, _ in TICK}}
        if live:
            rdd = U.ref_day(st, td)
            for sym, name, ex in TICK:
                v = vals[sym]
                try:
                    b = U.last_bar(k, ex, sym); ref, rs = ref_of(sym, ex, rdd, now)
                    if b: v.update(p=b['p'], bar=b['kst'][11:], bar_date=b['kst'][:10], kst=b['kst'], ref=ref, rs=rs, ref_d=rdd, r=None if not ref else round(100 * (b['p'] / ref - 1), 3))
                    elif ref and v.get('p') and v.get('ref') != ref: v.update(ref=ref, rs=rs, ref_d=rdd, r=None)
                    if st == 'post' and ref:                    # 애프터마켓 중: 그날 정규장 등락(정규장 종가 ÷ 앞 거래일 공식 종가)도 함께
                        pc = closes.get(sym, {}).get(S.prev_trading_day(td).isoformat()); v['day_r'] = None if not pc else round(100 * (ref / pc - 1), 3)
                    else: v['day_r'] = None
                except Exception as e:
                    if loops % 30 == 0: log(f'{sym} 조회 실패 {type(e).__name__} {str(e)[:60]}')
                if v.get('kst'):
                    v['age'] = max(0, int((datetime.now(KST) - datetime.strptime(v['kst'], '%Y-%m-%d %H:%M').replace(tzinfo=KST)).total_seconds())); v['live'] = v['age'] <= 180
                else: v['live'] = False
            if loops % 2 == 0:                                   # 그날 누적 거래량·거래대금 — 두 바퀴에 한 종목(종목마다 80초에 한 번)
                sym, _, ex = TICK[vi % len(TICK)]; vi += 1
                try:
                    tv, ta = day_vol(sym, ex)
                    if tv is not None: vals[sym].update(tvol=tv, tamt=ta, vat=datetime.now(KST).strftime('%H:%M'))
                except Exception: pass
            # 분 기록 — 새 분이면 한 칸 더하고, 같은 분이면 그 칸을 새 값으로
            mk = datetime.now(KST).strftime('%Y-%m-%d %H:%M')
            if not ser['x'] or ser['x'][-1] != mk:
                ser['x'].append(mk)
                for s, _, _ in TICK: ser['v'][s].append(None)
            for s, _, _ in TICK:
                if vals[s].get('live') and vals[s].get('r') is not None: ser['v'][s][-1] = vals[s]['r']
        else:
            for v in vals.values(): v['live'] = False
        nk = datetime.now(KST)
        msg = {'type': 'tick', 'ts': nk.strftime('%Y-%m-%d %H:%M:%S'), 'at': nk.strftime('%H:%M:%S'), 'et': now.strftime('%m-%d %H:%M'), 'stage': st, 'stage_ko': S.NAMES.get(st, st), 'live': live,
               'td': tds, 'ref_date': U.ref_day(st, td).isoformat() if td else None,
               't': {s: {x: v.get(x) for x in ('n', 'p', 'ref', 'rs', 'r', 'bar', 'bar_date', 'age', 'live', 'tvol', 'tamt', 'vat', 'day_r')} for s, v in vals.items()}, 'src': SRC}
        last = msg
        if live or time.time() - t_hb >= 60: send(msg); t_hb = time.time()
        if live and time.time() - t_ser >= 60: send({'type': 'series', 'td': ser['td'], 'x': ser['x'], 'v': ser['v'], 'ts': msg['ts']}); t_ser = time.time()
        loops += 1
        if a.once or time.time() - t_log >= 600:
            t_log = time.time()
            log(f"{S.NAMES.get(st, st)}{'' if live else '(멈춤)'} · " + ' · '.join(f"{s} {v['p']}({v['r']:+.2f}% {v['bar']})" if v.get('r') is not None else f'{s} —' for s, v in vals.items()) + f" · 분 기록 {len(ser['x'])} · 조회 {k.calls} · 한도 초과 {k.errors} · 간격 {poll:.0f}초")
        if a.once: break
        if time.time() - t_err >= 300:
            d_err = k.errors - err0; d_call = k.calls - call0; err0 = k.errors; call0 = k.calls; t_err = time.time()
            rate = d_err / d_call if d_call else 0.0; np_ = POLL_SLOW if rate > 0.08 else POLL if rate < 0.04 else poll
            if np_ != poll: log(f'조회 간격 {poll:.0f}초 → {np_:.0f}초(지난 5분 거절 {d_err}/{d_call}건)'); poll = np_
        time.sleep(max(1.0, (poll if live else 20.0) - (time.time() - t0)))
    if ser['x']: send({'type': 'series', 'td': ser['td'], 'x': ser['x'], 'v': ser['v'], 'ts': last and last['ts']})
    try: ws and ws.close()
    except Exception: pass
    log(f'끝 — 보낸 글 {sent} · 조회 {k.calls}번 · 한도 초과 응답 {k.errors}')
    if not (a.once or a.test) and loops and last:
        n1 = datetime.now(KST)
        row = {'date': n1.strftime('%Y-%m-%d'), 'time': n1.strftime('%H:%M'), 'start': n0.strftime('%H:%M'), 'td': last.get('td') or '', 'stage': S.NAMES.get(last_stage, last_stage or ''), 'calls': k.calls, 'errors': k.errors,
               'err_pct': f'{100 * k.errors / k.calls:.1f}' if k.calls else '', 'sent': sent, **{s: (f"{v['r']:.3f}" if v.get('r') is not None else '') for s, v in vals.items()}}
        try:
            os.makedirs(os.path.dirname(LOG_CSV), exist_ok=True); new = not os.path.exists(LOG_CSV)
            with open(LOG_CSV, 'a', encoding='utf-8', newline='') as f:
                w = csv.DictWriter(f, LCOLS, lineterminator='\n')
                if new: w.writeheader()
                w.writerow(row)
            step = max(1, len(ser['x']) // 400)             # 저장본의 분 기록은 400칸 안쪽으로 솎는다(화면용)
            idx = list(range(0, len(ser['x']), step)); idx = idx + ([len(ser['x']) - 1] if ser['x'] and idx[-1] != len(ser['x']) - 1 else [])
            json.dump({'saved': n1.strftime('%Y-%m-%d %H:%M:%S'), 'note': '실시간 중계(채널 moneyus)의 이 토막 마지막 값 — 중계에 붙지 못하는 화면용', 'tick': last,
                       'series': {'td': ser['td'], 'x': [ser['x'][i] for i in idx], 'v': {s: [ser['v'][s][i] for i in idx] for s in ser['v']}}},
                      open(LAST_JSON, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            log(f"토막 기록: 조회 {k.calls} · 한도 초과 {k.errors}({row['err_pct']}%)")
        except Exception as e: log(f'토막 기록 실패 {type(e).__name__} {str(e)[:80]}')
    return 3 if dead else 0


if __name__ == '__main__':
    sys.exit(main())

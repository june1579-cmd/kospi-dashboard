# 통합 결론 — 야간선물 실시간 중계(2026-12-02 사용자 요청 "밤사이에도 숫자가 움직이게 → 진행").
# 야간장(18:00 ~ 다음 날 06:00) 동안 코스피200 야간선물 근월물의 지금 값을 5초마다 조회해(한국투자 선물 1분봉, 시장 CM — kis/night.py·reach/bars.py 와 같은 조회)
# 실시간 중계(rtrelay/)로 보낸다. 웹판 통합 결론이 받아 다음 거래일 확률을 바로 다시 본다. 주문은 하지 않는다. 키는 환경변수로만 읽고 찍지 않는다.
#   python verdict/night_rt.py --until 23:57 [--log _flow]      (--until 은 KST, 지금보다 이르면 다음 날로 봄)
#   python verdict/night_rt.py --once                           한 번 조회해 값만 찍음(시험)
import argparse, asyncio, csv, json, os, sys, time
from datetime import datetime, timedelta, timezone, date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'kis'))
KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
P_MIN = '/uapi/domestic-futureoption/v1/quotations/inquire-time-fuopchartprice'


def session_date(n, hol):
    """지금이 속한 야간장의 세션일(시작일). 야간장 시간이 아니거나 그날이 거래일이 아니면 None"""
    if n.hour >= 18: d = n.date()
    elif n.hour < 6 or (n.hour == 6 and n.minute < 3): d = n.date() - timedelta(days=1)
    else: return None
    return d if d.weekday() < 5 and d.isoformat() not in hol else None


def day_close(d):
    """세션일 d 의 주간 선물 종가(코스피 대시보드가 16:47 무렵 올린 값). 없으면 None — 추정으로 채우지 않는다"""
    import csv as _c
    try:
        for r in reversed(list(_c.DictReader(open(os.path.join(ROOT, 'docs', 'fo', 'data', 'kr_fut.csv'), encoding='utf-8-sig')))):
            if r['date'] == d.isoformat(): return float(r['fut']) if r.get('fut') else None
    except Exception: pass
    return None


def kis_close(k, code, d):
    """같은 월물의 그날 주간 종가 — 한국투자 일봉(시장 F)을 한 번 조회. kis/night.py 가 '대비'를 셈할 때와 같은 조회·같은 정의(15:45 동시호가 종가). 그날 줄이 없거나 못 받으면 (None, 까닭).
    2027-01-02 사용자 승인 U-1230-1: 저장소의 kr_fut.csv 는 19:22 까지 동시호가 전 값이라 18:00 토막이 밤 12시까지 어긋난 기준을 씀(12월 20밤 가운데 16밤, 많게는 0.25%p · 분기 만기일 밤은 만기된 월물 종가라 약 1%p)"""
    from night import daily
    try: rows, msg = daily(k, code, 'F', d, d); v = float(rows[d]['futs_prpr']) if d in rows else None
    except Exception as e: return None, type(e).__name__
    return (v, '') if v and v > 0 else (None, f'{msg} · 그날 줄 없음')


def quote(k, code, d):
    """야간장 가장 최근 1분봉 → (시각 'HHMMSS'(자정 뒤는 24시 넘김 표기), 값). 못 받으면 (None, 사유)"""
    r = k.get(P_MIN, 'FHKIF03020200', {'FID_COND_MRKT_DIV_CODE': 'CM', 'FID_INPUT_ISCD': code, 'FID_HOUR_CLS_CODE': '60', 'FID_PW_DATA_INCU_YN': 'Y',
                                      'FID_FAKE_TICK_INCU_YN': 'N', 'FID_INPUT_DATE_1': d.strftime('%Y%m%d'), 'FID_INPUT_HOUR_1': '300000'}, tries=2)
    rows = [x for x in (r.get('output2') or []) if x.get('stck_bsop_date') == d.strftime('%Y%m%d') and x.get('stck_cntg_hour')]
    if not rows: return None, f"{r.get('rt_cd')} {str(r.get('msg1', ''))[:40]} 받은 {len(r.get('output2') or [])}"
    x = max(rows, key=lambda v: v['stck_cntg_hour'])
    try: return x['stck_cntg_hour'], float(x.get('futs_prpr'))
    except Exception: return None, '값 없음'


async def run(a):
    from reach.kis import KIS
    from night import contracts, holidays
    hol = holidays(); n0 = now(); d = session_date(n0, hol)
    if d is None: print('야간장 시간이 아니거나 거래일이 아님 — 끝', n0.strftime('%F %H:%M')); return
    k = KIS(gap=0.5)
    if not k.ok(): print('한국투자 키 없음 — 끝'); return
    code = contracts(d)[0][0]; fr = day_close(d); fk, why = kis_close(k, code, d); fc = fr if fk is None else fk      # 기준 = 한국투자 일봉의 그날 종가, 못 받으면 저장소 값
    src = f'저장소 kr_fut.csv — 한국투자 일봉은 못 받음({why})' if fk is None else '한국투자 일봉' + ('' if fr is None or abs(fr - fk) < 0.005 else f' — 저장소 값 {fr}')
    if a.once:
        t, p = quote(k, code, d); print('세션', d, '종목', code, '주간 종가', fc, f'({src})', '→', t, p, '' if (fc is None or t is None) else f'{100 * (p / fc - 1):+.2f}%'); return
    if fc is None: print(f'{d} 주간 선물 종가가 저장소에 아직 없음(코스피 대시보드 갱신 전) — 5분마다 다시 확인', flush=True)
    end = n0.replace(hour=int(a.until[:2]), minute=int(a.until[3:]), second=0, microsecond=0)
    if end <= n0: end += timedelta(days=1)
    sess_end = datetime(d.year, d.month, d.day, tzinfo=KST) + timedelta(days=1, hours=6, minutes=2); end = min(end, sess_end)
    sess_close = sess_end - timedelta(seconds=90)      # 06:00:30 — 이 뒤에 받은 마지막 봉 값을 '끝 값'으로 본다(2026-12-05)
    relay = os.environ.get('RT_RELAY_URL'); rkey = os.environ.get('RT_RELAY_KEY'); rws = None
    logf = None
    if a.log:
        lp = os.path.join(a.log, 'flow', d.strftime('%Y-%m'), d.isoformat() + '_night.csv'); os.makedirs(os.path.dirname(lp), exist_ok=True)
        nw = not os.path.exists(lp); logf = open(lp, 'a', buffering=1, newline='')
        if nw: logf.write('ts,bar,price,pct\n')
    lastp = None; lastt = None; lsent = 0.0; t_fc = time.time(); sent = fail = 0; lastlog = None
    t_re = n0.replace(hour=19, minute=30, second=0, microsecond=0); recheck = fk is None and 18 <= n0.hour and n0 < t_re      # 저장소 값으로 시작한 18:00 토막만: 확정치가 올라온 뒤(19:22 무렵) 한 번 다시 봄
    print('야간선물 실시간 시작', d, code, '주간 종가', fc, f'({src})', '→', end.strftime('%m-%d %H:%M'), '까지', flush=True)
    import websockets
    dead = False                                                       # 2026-12-22: 도는 도중 한국투자에 못 붙게 되면(reach/kis.py dead 표시) 끝 코드 3 → 워크플로가 새 러너로 넘김
    while now() < end:
        t0 = time.time()
        if getattr(k, 'dead', False): dead = True; print('한국투자에 붙지 못함 — 조회가 계속 연결 오류 · 수집을 끝내고 새 러너로 넘김(끝 코드 3)', now().strftime('%H:%M:%S'), flush=True); break
        if fc is None and time.time() - t_fc > 300:
            t_fc = time.time()
            try:
                import subprocess; subprocess.run(['git', '-C', ROOT, 'pull', '-q', '--rebase'], timeout=60); fc = day_close(d)
            except Exception: pass
        if recheck and now() >= t_re:
            recheck = False
            try:
                import subprocess; subprocess.run(['git', '-C', ROOT, 'pull', '-q', '--rebase'], timeout=60); v = day_close(d)
                if v is not None and v != fc: print('기준 바로잡음', fc, '→', v, now().strftime('%H:%M:%S'), flush=True); fc = v
            except Exception as e: print('기준을 다시 보지 못함 — 그대로 씀', type(e).__name__, flush=True)
        try: t, p = await asyncio.to_thread(quote, k, code, d)
        except Exception as e: t, p = None, type(e).__name__
        if t is None:
            fail += 1
            if fail in (1, 10) or fail % 120 == 0: print('조회 실패', fail, '번', p, now().strftime('%H:%M:%S'), flush=True)
            await asyncio.sleep(10 if fail > 5 else 5); continue
        fail = 0; ch = (p != lastp or t != lastt); lastp, lastt = p, t
        pct = None if fc is None else round(100 * (p / fc - 1), 4)
        if logf and t != lastlog and pct is not None: logf.write(f"{now().strftime('%Y-%m-%d %H:%M:%S')},{t},{p},{pct}\n"); lastlog = t
        if relay and rkey and pct is not None and (ch or time.time() - lsent >= 15):
            m = {'v': 1, 'ts': int(time.time() * 1000), 'asof': now().strftime('%Y-%m-%d %H:%M:%S'), 'for_date': now().strftime('%Y-%m-%d'), 'night': True,
                 'px': {'G': {'p': p, 'r': pct, 'fc': fc, 'sess': d.isoformat(), 'bar': t, 'code': code}}, 'age': {'G': 0}}
            try:
                if rws is None: rws = await websockets.connect(relay.replace('https://', 'wss://') + '/pub', additional_headers={'Authorization': 'Bearer ' + rkey}, open_timeout=10)
                await rws.send(json.dumps(m, separators=(',', ':'))); sent += 1; lsent = time.time()
                if sent in (1, 50) or sent % 1000 == 0: print('중계로 보냄', sent, '번째', now().strftime('%H:%M:%S'), p, f'{pct:+.2f}%', flush=True)
            except Exception as e:
                print('중계 전송 실패', type(e).__name__, str(e)[:80], flush=True); rws = None; lsent = time.time() + 5
        await asyncio.sleep(max(0.5, a.every - (time.time() - t0)))
    # 야간장이 끝났으면(06:00:30 뒤) 마지막 봉을 한 번 더 받아 '끝 값'으로 적고 보낸다(2026-12-05 사용자 요청 "쓰이는 자료는 실시간으로 최대한 빠르게 추가").
    #   · 분 기록 마지막 줄 bar=300000 → 통합 결론 계산(verdict/build.py)이 06:37 선물옵션·08:23 코스피 대시보드 수집을 기다리지 않고 바로 읽는다
    #   · 중계 글 G.fin=true → 웹판 통합 결론이 새 계산이 올라올 때까지 이 끝 값을 그대로 쥐고 있는다. 끝 값을 못 받았으면 아무것도 적지 않는다(추정으로 채우지 않음)
    if fc is not None and now() >= sess_close:
        try: t, p = await asyncio.to_thread(quote, k, code, d)
        except Exception as e: t, p = None, type(e).__name__
        if t is None and lastt is not None and lastt >= '295900': t, p = lastt, lastp          # 방금 조회만 실패 — 06:00 직전 마지막 봉을 이미 받았으면 그 값
        if t is not None and t >= '295900':
            pct = round(100 * (p / fc - 1), 4)
            if logf: logf.write(f"{now().strftime('%Y-%m-%d %H:%M:%S')},300000,{p},{pct}\n")
            if relay and rkey:
                m = {'v': 1, 'ts': int(time.time() * 1000), 'asof': now().strftime('%Y-%m-%d %H:%M:%S'), 'for_date': now().strftime('%Y-%m-%d'), 'night': True,
                     'px': {'G': {'p': p, 'r': pct, 'fc': fc, 'sess': d.isoformat(), 'bar': t, 'code': code, 'fin': True}}, 'age': {'G': 0}}
                try:
                    if rws is None: rws = await websockets.connect(relay.replace('https://', 'wss://') + '/pub', additional_headers={'Authorization': 'Bearer ' + rkey}, open_timeout=10)
                    await rws.send(json.dumps(m, separators=(',', ':'))); await asyncio.sleep(11)
                    m['ts'] = int(time.time() * 1000); await rws.send(json.dumps(m, separators=(',', ':'))); await asyncio.sleep(1)      # 중계는 10초에 한 번만 저장한다 — 11초 뒤 한 번 더 보내 끝 값이 꼭 남게
                except Exception as e: print('끝 값 중계 전송 실패', type(e).__name__, str(e)[:80], flush=True)
            print('야간장 끝 값', t, p, f'{pct:+.2f}%', flush=True)
        else: print('야간장 끝 값을 받지 못함 — 적지 않음', t, p, flush=True)
    print('끝 — 보낸 수', sent, '· 조회', k.calls, '번', flush=True)
    return 3 if dead else None


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--until', default='06:02'); ap.add_argument('--every', type=float, default=5.0); ap.add_argument('--log', default=''); ap.add_argument('--once', action='store_true')
    sys.exit(3 if asyncio.run(run(ap.parse_args())) == 3 else 0)

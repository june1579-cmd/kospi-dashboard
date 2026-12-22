# -*- coding: utf-8 -*-
"""usx/rt.py — 미국 낮 시세 실시간 중계 + 급변 알림(2026-12-09, 업그레이드 요청 U-1208-7 ①②③ — 사용자 승인 "U-1208-7 모든 대시보드 승인").

무엇을: 한국 거래일 08:00~20:10 에 QQQ·SOXX·NVDA·MU 의 가장 새 1분봉을 10초마다 한 바퀴 받아(한국투자 해외 시세, 초당 0.4건) 실시간 중계(rtrelay 채널 usx)에 싣는다.
        웹판(통합 결론·장중 도달 확률·테마 강세·AI 경고판)이 그 값을 '미국 낮 시세(참고)' 줄로 보인다 — 확률 계산에는 넣지 않는다.
왜 따로 도나: 승인 글에는 'money-rt 안에서'라고 적었지만, 돈의 흐름 실시간 수집(money/rt.py)에 손을 대지 않으려고 같은 조회량을 따로 떼었다(이 작업이 멈춰도 다른 수집에 영향 없음).

보내는 글(채널 usx — 중계가 종류별 마지막 글을 기억한다)
  px    : 지금 값 — {ts, date, stage(야간 세션·프리마켓·애프터마켓…), live(지금 받는 중인가), td, ref_date, t: {종목: {n 이름, p 값, ref 기준 종가, rs 기준 출처, r 등락%, bar 봉 시각(한국), age 초}}}
          기준 종가 = 애프터마켓 중에는 방금 끝난 정규장의 종가, 그 밖에는 앞 거래일 정규장의 종가.
          출처(rs): 그 거래일 애프터마켓이 끝나고 2시간(뉴욕 22:00 · 겨울 한국 12:00)이 지나야 한국투자 일별 시세의 종가를 '공식 종가'로 쓴다 —
          그 전에는 일별 시세의 그날 종가가 애프터마켓 체결가라서(2026-12-09 확인: QQQ 07:59 648.96 → 12:00 649.73) '정규장 마지막 1분봉' 종가를 쓴다
          (12/04·12/07·12/08 의 12종목에서 공식 종가와 차이 −0.09%~+0.11%).
  alert : 급변 알림 상태 — {date, sym, th, up, down(알린 시각 또는 null), log}
급변 알림(③): 미국 야간 세션이 열려 있고 한국 정규장(09:00~15:30) 중일 때, QQQ 가 기준 종가 대비 ±1.5% 를 넘은 채로 2분 넘게 이어지고
        그 사이 1분봉이 셋 이상이면(한 번 튄 체결로는 알리지 않음) alerts/usx.txt 를 main 에 올리고 워크플로 usx-alert 를 부른다 → 카카오톡 한 통.
        하루에 방향마다 한 번(오른 쪽 한 번, 내린 쪽 한 번)까지. 세션이 열린 뒤 15분(겨울 11:15) 전에는 판정하지 않는다 — 대체거래소 체결이 늦게 보고되고 첫 몇 분 값이 튄다.
        조사(2026-12-09 「한국 낮 미국 시세 활용법」): 과거 NQ 로 보면 이런 날의 71% 는 11시에 이미 넘어 있었고, 창 안에서 새로 넘은 날에도 코스피200 은 이미 크게 움직인 뒤였다 —
        그래서 이 알림은 '조기 경보'가 아니라 '확인 알림'이다. 글에 야간 세션 첫 값(이미 넘어 있었는지)과 같은 시각 코스피 등락(중계 money 채널)을 함께 적는다.
화면 표시: 세션이 열린 뒤 5분(겨울 11:05) 전에는 hold 를 켜 값 대신 '막 열림'으로 보이게 한다(첫 체결이 기준 대비 몇 % 씩 튀었다 돌아오는 일이 있음).
        기록은 usx/data/alerts.csv. 작업이 다시 시작돼도 그 파일과 중계의 마지막 alert 글로 '이미 알렸는지'를 이어받는다.
토막이 끝날 때(11:58·15:58·20:10) usx/data/rt_log.csv 에 한 줄(조회 수·한도 초과 수·보낸 글·알림·마지막 등락)을 더하고 usx/data/rt_last.json 에 마지막 값을 남긴다
        — 한도 초과가 전날보다 늘었는지 보는 근거이자, 중계에 붙지 못하는 화면(claude.ai 대시보드)이 읽는 '저장된 마지막 값'.
한국투자 자료의 범위: 애프터마켓 봉은 뉴욕 19:00(한국 09:00, 서머타임 08:00)까지만 온다 → 그 뒤 ~ 야간 세션 시작 전에는 받지 않고 마지막 값을 '멈춤'으로 보인다.
규칙: 조회만(주문·계좌 없음). 값이 없으면 비워 둔다(추정으로 채우지 않음). 키는 환경변수로만 읽고 찍지 않는다.
한도 배려(같은 키를 실시간 수집기 넷·사용자 PC 분봉 수집기와 나눠 쓴다): 네 종목을 한꺼번에 부르지 않고 약 2.5초 간격으로 고르게 나눠 부른다(초당 0.4건, 어느 1초에도 1건 이하).
        한도 초과로 거절된 조회는 다시 부르지 않고(그 종목은 앞 값 그대로 — 봉 시각이 3분 넘게 지나면 '멈춤'으로 보임) 다음 바퀴에 받는다.
        지난 5분 거절 비율이 8% 를 넘으면 스스로 20초 간격(초당 0.2건)으로 늦추고, 4% 아래로 내려오면 10초로 돌아온다.
사용: python usx/rt.py --until 11:58            (워크플로 usx-rt — 하루 세 토막: ~11:58 · ~15:58 · ~20:10)
      python usx/rt.py --once                   한 바퀴 조회해 값만 찍음(시험 — 중계·알림 없음)
      python usx/rt.py --until HH:MM --test     시험: 중계 채널 usx-test 로 보내고 알림 파일은 쓰지 않음
"""
import argparse, csv, json, os, subprocess, sys, time, urllib.request
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from usx import sessions as S                  # noqa: E402

NY, KST = S.NY, S.KST
P = '/uapi/overseas-price/v1/quotations/'
TICK = [('QQQ', '나스닥100 ETF', 'NAS'), ('SOXX', '반도체 ETF', 'NAS'), ('NVDA', '엔비디아', 'NAS'), ('MU', '마이크론', 'NAS')]
POLL, POLL_SLOW = 10.0, 20.0                   # 한 바퀴 간격(초) — 한도 초과 응답이 잦으면 느린 쪽으로
CLOSE_OK = timedelta(hours=2)                  # 일별 시세의 그날 종가를 공식 종가로 믿는 때 = 그 거래일 애프터마켓이 끝나고 이만큼 뒤(그 전에는 애프터마켓 체결가 — 2026-12-09 확인)
REG_SRC = '정규장 마지막 1분봉'
ALERT_SYM, ALERT_PCT, ALERT_HOLD_S, ALERT_BARS = 'QQQ', 1.5, 120, 3     # 알림: 이 종목이 ±1.5% 를 넘은 채 120초 넘게 이어지고, 그 사이 1분봉이 3개 이상일 때
HOLD_SHOW_MIN, HOLD_ALERT_MIN = 5, 15                                  # 세션이 열린 뒤 화면 표시를 미루는 분 · 알림 판정을 미루는 분
ALERT_TXT = os.path.join(ROOT, 'alerts', 'usx.txt'); ALERT_CSV = os.path.join(ROOT, 'usx', 'data', 'alerts.csv')
ACOLS = ['date', 'time', 'sym', 'dir', 'pct', 'price', 'ref', 'ref_date', 'stage', 'others']
LOG_CSV = os.path.join(ROOT, 'usx', 'data', 'rt_log.csv'); LAST_JSON = os.path.join(ROOT, 'usx', 'data', 'rt_last.json')
LCOLS = ['date', 'time', 'start', 'stage', 'calls', 'errors', 'err_pct', 'sent', 'alert_up', 'alert_down', 'QQQ', 'SOXX', 'NVDA', 'MU']
now_ny = lambda: datetime.now(NY)


def log(m): print(f'[{datetime.now(KST):%H:%M:%S}] {m}', flush=True)


def fnum(v):
    try:
        x = float(str(v).replace(',', ''))
        return x if x == x and abs(x) != float('inf') else None
    except Exception: return None


def has_data(st, td, now):
    """지금 한국투자 분봉이 들어오는 세션인가 — 야간 세션·프리마켓·정규장은 전부, 애프터마켓은 시작 뒤 3시간(뉴욕 19:00)까지."""
    if st in ('overnight', 'pre', 'regular'): return True
    if st == 'post': return now < S.sessions(td)['post'][0] + timedelta(hours=3)
    return False


def ref_day(st, td):
    """등락의 기준일 — 애프터마켓 중에는 방금 끝난 그 거래일, 그 밖에는 앞 거래일."""
    return td if st == 'post' else S.prev_trading_day(td)


def kr_regular(now):
    k = now.astimezone(KST); return '09:00' <= k.strftime('%H:%M') < '15:30'


def last_bar(k, ex, sym):
    """가장 새 1분봉 하나 → {p, kst 'YYYY-MM-DD HH:MM', td} 또는 None."""
    r = k.get(P + 'inquire-time-itemchartprice', 'HHDFS76950200', {'AUTH': '', 'EXCD': ex, 'SYMB': sym, 'NMIN': '1', 'PINC': '1', 'NEXT': '', 'NREC': '1', 'FILL': '', 'KEYB': ''}, tries=1)   # 거절되면 다시 부르지 않음(다음 바퀴에)
    if r.get('rt_cd') != '0': return None
    o = (r.get('output2') or [None])[0]
    if not o: return None
    p = fnum(o.get('last')); ky, kh, ty = o.get('kymd', ''), o.get('khms', ''), o.get('tymd', '')
    if p is None or len(ky) != 8 or len(kh) < 4: return None
    return {'p': p, 'kst': f'{ky[:4]}-{ky[4:6]}-{ky[6:]} {kh[:2]}:{kh[2:4]}', 'td': f'{ty[:4]}-{ty[4:6]}-{ty[6:]}' if len(ty) == 8 else ''}


def closes_of(k, ex, sym):
    r = k.get(P + 'dailyprice', 'HHDFS76240000', {'AUTH': '', 'EXCD': ex, 'SYMB': sym, 'GUBN': '0', 'BYMD': '', 'MODP': '0'}, tries=3); out = {}
    for x in r.get('output2') or []:
        d, c = x.get('xymd', ''), fnum(x.get('clos'))
        if len(d) == 8 and c: out[f'{d[:4]}-{d[4:6]}-{d[6:]}'] = c
    return out


def reg_last(k, ex, sym, d):
    """거래일 d 정규장의 마지막 1분봉 종가 — 가장 새 봉부터 120개씩 거슬러 받아(이어 받기 KEYB = 뉴욕 시각, usx/collect.py fetch 와 같은 방식) 정규장 안의 가장 늦은 봉.
    많아야 4쪽. 못 찾으면 None(추정으로 채우지 않음)."""
    a, b = (t.strftime('%Y%m%d%H%M%S') for t in S.sessions(d)['regular']); keyb = nxt = ''
    for _ in range(4):
        r = k.get(P + 'inquire-time-itemchartprice', 'HHDFS76950200', {'AUTH': '', 'EXCD': ex, 'SYMB': sym, 'NMIN': '1', 'PINC': '1', 'NEXT': nxt, 'NREC': '120', 'FILL': '', 'KEYB': keyb}, tries=2)
        if r.get('rt_cd') != '0': return None
        got = [(x.get('xymd', '') + x.get('xhms', ''), x) for x in (r.get('output2') or [])]
        got = [(kk, x) for kk, x in got if len(kk) == 14 and kk.isdigit()]
        if not got: return None
        reg = [(kk, x) for kk, x in got if a <= kk < b]
        if reg: return fnum(max(reg, key=lambda t: t[0])[1].get('last'))
        first = min(kk for kk, _ in got)
        if first < a: return None                                   # 정규장 앞까지 거슬러 왔는데 정규장 봉이 없음
        keyb = (datetime.strptime(first, '%Y%m%d%H%M%S') - timedelta(minutes=1)).strftime('%Y%m%d%H%M%S'); nxt = '1'
    return None


def read_alerts(day):
    """오늘 이미 알린 방향 {'up': 'HH:MM', 'down': 'HH:MM'} — 기록 파일에서."""
    out = {'up': None, 'down': None}
    try:
        for r in csv.DictReader(open(ALERT_CSV, encoding='utf-8')):
            if r.get('date') == day and r.get('dir') in out and not out[r['dir']]: out[r['dir']] = r.get('time') or '?'
    except FileNotFoundError: pass
    return out


def kospi_now(relay, day):
    """같은 시각 코스피 등락(%, 전일 대비) — 실시간 중계 money 채널의 마지막 글(돈의 흐름 실시간). 못 읽거나 5분 넘게 묵었으면 None"""
    if not relay: return None
    try:
        j = json.loads(urllib.request.urlopen(urllib.request.Request(relay + '/last?ch=money', headers={'User-Agent': 'usx-rt'}), timeout=6).read().decode())
        t = j.get('tick') or {}; k = ((t.get('idx') or {}).get('kospi') or {})
        if t.get('date') != day or k.get('r') is None: return None
        if t.get('ts') and abs(time.time() * 1000 - float(t['ts'])) > 300000: return None
        return float(k['r'])
    except Exception: return None


def alert_text(day, hm, d, q, vals, stage, r_open=None, kospi=None):
    """카카오톡 한 통(200자 안). 숫자는 받은 값 그대로. '확인 알림'임을 적고, 야간 세션 첫 값(이미 넘어 있었는지)과 같은 시각 코스피 등락을 함께."""
    sg = lambda v: f'{v:+.2f}%'
    sign = '+' if d == 'up' else '−'
    oth = ' · '.join(f'{s} {sg(v["r"])}' for s, v in vals.items() if s in ('NVDA', 'SOXX') and v.get('r') is not None and v.get('live'))
    early = r_open is not None and ((d == 'up' and r_open >= ALERT_PCT) or (d == 'down' and r_open <= -ALERT_PCT))
    t = (f"[AI 경고판 · 미국 낮 시세] {day[5:].replace('-', '/')} {hm} QQQ {sg(q['r'])}(앞 정규장 종가 대비, {stage}) — {sign}{ALERT_PCT}% 넘은 채 2분 넘게 유지. "
         + (f"야간 세션 첫 값 {sg(r_open)}{' — 이미 넘어 있었음(아침 판 반영분)' if early else ''}. " if r_open is not None else '')
         + (f'같은 시각 코스피 {sg(kospi)}. ' if kospi is not None else '') + (f'{oth}. ' if oth else '')
         + '확인 알림 — 예측·매매 신호 아님. 투자 권유 아님')
    return t if len(t) <= 200 else t.replace(f'{oth}. ', '')[:200]


def push_alert(row, text, dry):
    """알림 기록 한 줄 + alerts/usx.txt → main 에 올림(→ usx-alert 워크플로가 카카오톡). 실패해도 중계는 계속."""
    os.makedirs(os.path.dirname(ALERT_CSV), exist_ok=True); new = not os.path.exists(ALERT_CSV)
    with open(ALERT_CSV, 'a', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, ACOLS, lineterminator='\n')
        if new: w.writeheader()
        w.writerow(row)
    os.makedirs(os.path.dirname(ALERT_TXT), exist_ok=True); open(ALERT_TXT, 'w', encoding='utf-8').write(text + '\n')
    if dry: log('시험 실행 — 알림 파일을 올리지 않음'); return True
    g = lambda *a: subprocess.run(['git', '-C', ROOT, *a], capture_output=True, text=True, timeout=90)
    try:
        g('config', 'user.name', 'dashboard-bot'); g('config', 'user.email', 'dashboard-bot@users.noreply.github.com')
        g('add', '-A', 'alerts/usx.txt', 'usx/data/alerts.csv')
        c = g('commit', '-q', '-m', f"미국 낮 시세 급변 알림 {row['date']} {row['time']} {row['sym']} {row['pct']}%")
        if c.returncode != 0: log('알림 커밋 실패: ' + (c.stderr or c.stdout).strip()[:120]); return False
        for i in range(4):
            if g('pull', '-q', '--rebase', 'origin', 'main').returncode == 0 and g('push', '-q', 'origin', 'HEAD:main').returncode == 0: break
            g('rebase', '--abort'); time.sleep(5 + 5 * i)
        else:
            log('알림 파일을 올리지 못함(되풀이 실패) — 기록은 이 작업 폴더에만 있음'); return False
        # Actions 가 올린 파일로는 'push 로 뜨는 워크플로'가 뜨지 않는다 → 카카오톡 워크플로를 직접 부른다(ai-board 와 같은 방식)
        r = subprocess.run(['gh', 'workflow', 'run', 'usx-alert.yml', '--ref', 'main'], cwd=ROOT, capture_output=True, text=True, timeout=60)
        log('알림 파일 올림 → 카카오톡 워크플로 ' + ('부름' if r.returncode == 0 else '부르기 실패: ' + (r.stderr or r.stdout).strip()[:120]))
        return r.returncode == 0
    except Exception as e:
        log(f'알림 올리기 오류 {type(e).__name__} {str(e)[:80]}'); return False


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--until', default='20:10'); ap.add_argument('--once', action='store_true'); ap.add_argument('--test', action='store_true')
    a = ap.parse_args()
    from reach.kis import KIS
    n0 = datetime.now(KST); today = n0.strftime('%Y-%m-%d')
    try: hol = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays') or []
    except Exception: hol = []
    hol = {(h if isinstance(h, str) else h.get('date', '')) for h in hol}
    if not a.once and not a.test and (n0.weekday() >= 5 or today in hol): log(f'한국 거래일이 아님 — 끝 {today}'); return 0
    k = KIS(gap=2.4)                       # 조회 사이 최소 2.4초 — 네 종목이 10초 바퀴에 고르게 퍼진다
    if not k.ok(): log('한국투자 키 없음 — 끝'); return 0
    end = n0.replace(hour=int(a.until[:2]), minute=int(a.until[3:]), second=0, microsecond=0)
    if not a.once and n0 >= end: log(f'끝낼 시각({a.until})이 이미 지남 — 끝'); return 0
    relay = os.environ.get('RT_RELAY_URL'); rkey = os.environ.get('RT_RELAY_KEY'); ch = 'usx-test' if a.test else 'usx'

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

    # 오늘 이미 알린 방향 — 기록 파일이 먼저, 없으면 중계의 마지막 alert 글(앞 작업이 알렸지만 내 checkout 이 그 전 것일 때)
    al = read_alerts(today); r_open0 = (None, None)
    if relay and not a.once:
        try:
            j = json.loads(urllib.request.urlopen(urllib.request.Request(relay + '/last?ch=' + ch, headers={'User-Agent': 'usx-rt'}), timeout=15).read().decode())
            a0 = j.get('alert') or {}
            if a0.get('date') == today:
                for d in ('up', 'down'): al[d] = al[d] or a0.get(d)
            p0 = j.get('px') or {}
            if p0.get('r_open') is not None and p0.get('td'): r_open0 = (float(p0['r_open']), S._d(p0['td']))     # 앞 토막이 잡아 둔 야간 세션 첫 값
        except Exception as e: log(f'중계의 앞 상태 읽기 실패(새로 시작) {type(e).__name__}')
    alog = []; hold = {'up': None, 'down': None}; hbars = {'up': set(), 'down': set()}; r_open, r_open_td = r_open0
    vals = {s: {'n': n, 'p': None, 'ref': None, 'rs': None, 'r': None, 'bar': None, 'age': None, 'live': False} for s, n, _ in TICK}
    closes, closes_at, regbar, tried = {}, {}, {}, {}
    def ref_of(sym, ex, dd, now):
        """(기준 종가, 출처) — 거래일 dd 의 종가. 그날 애프터마켓이 끝나고 CLOSE_OK 가 지나기 전에는 정규장 마지막 1분봉,
        그 뒤에는 그 뒤에 새로 받은 일별 시세 종가(공식 종가). 일별 시세는 5분에 한 번, 1분봉은 1분에 한 번까지만 다시 받는다(조회를 늘리지 않게)."""
        d = dd.isoformat(); ok_at = S.sessions(dd)['post'][1] + CLOSE_OK
        if now >= ok_at:
            fresh = closes_at.get(sym) is not None and closes_at[sym] >= ok_at       # 애프터마켓 중에 받아 둔 값(애프터마켓 체결가)은 다시 받는다
            if not (fresh and d in closes.get(sym, {})) and time.time() - tried.get((sym, 'd'), 0) >= 300:
                tried[(sym, 'd')] = time.time()
                try: closes[sym] = closes_of(k, ex, sym); closes_at[sym] = now_ny()
                except Exception as e: log(f'{sym} 일별 종가 실패 {type(e).__name__}')
            if closes_at.get(sym) is not None and closes_at[sym] >= ok_at and closes.get(sym, {}).get(d): return closes[sym][d], '공식 종가'
        if not regbar.get((sym, d)) and time.time() - tried.get((sym, 'b', d), 0) >= 60:
            tried[(sym, 'b', d)] = time.time()
            try: regbar[(sym, d)] = reg_last(k, ex, sym, dd)
            except Exception as e: log(f'{sym} {REG_SRC} 실패 {type(e).__name__}')
        return (regbar[(sym, d)], REG_SRC) if regbar.get((sym, d)) else (None, None)

    log(f"미국 낮 시세 실시간 시작 {today} {n0:%H:%M} → {end:%H:%M} · 채널 {ch} · 오늘 이미 알린 방향 {al}")
    poll = POLL; err0 = k.errors; call0 = k.calls; t_err = time.time(); last_px = None; t_hb = 0.0; t_log = 0.0; loops = 0; last_stage = None
    dead = False                                                       # 2026-12-22: 도는 도중 한국투자에 못 붙게 되면(reach/kis.py dead 표시) 끝 코드 3 → 워크플로가 새 러너로 넘김
    while True:
        t0 = time.time(); now = now_ny()
        if not a.once and datetime.now(KST) >= end: break
        if not a.once and getattr(k, 'dead', False): dead = True; log('한국투자에 붙지 못함 — 조회가 계속 연결 오류 · 수집을 끝내고 새 러너로 넘김(끝 코드 3)'); break
        st, td = S.stage(now); live = bool(td) and has_data(st, td, now)
        if st != last_stage: log(f'미국 세션: {S.NAMES.get(st, st)}' + (f' · 거래일 {td}' if td else '') + ('' if live else ' — 분봉이 오지 않는 시간이라 받지 않음')); last_stage = st
        if live:
            rdd = ref_day(st, td)
            for sym, name, ex in TICK:
                v = vals[sym]
                try:
                    b = last_bar(k, ex, sym); ref, rs = ref_of(sym, ex, rdd, now)
                    if ref and v.get('ref') and v.get('ref_d') == rdd and (v['ref'], v.get('rs')) != (ref, rs):
                        log(f"{sym} 기준 바뀜 {v['ref']}({v.get('rs')}) → {ref}({rs})")          # 같은 기준일에서 1분봉 → 공식 종가로 넘어갈 때
                    if b:
                        v.update(p=b['p'], bar=b['kst'][11:], bar_date=b['kst'][:10], kst=b['kst'], ref=ref, rs=rs, ref_d=rdd, r=None if not ref else round(100 * (b['p'] / ref - 1), 3))
                    elif ref and v.get('p') and v.get('ref') != ref:          # 기준이 바뀌었는데 이번 조회가 거절됐으면 앞 값으로 다시 계산하지 않고 비운다
                        v.update(ref=ref, rs=rs, ref_d=rdd, r=None)
                except Exception as e:
                    if loops % 30 == 0: log(f'{sym} 조회 실패 {type(e).__name__} {str(e)[:60]}')
                if v.get('kst'):                                            # 받은 봉의 나이 — 거절돼 앞 값을 쓰는 동안에도 늘어난다
                    v['age'] = max(0, int((datetime.now(KST) - datetime.strptime(v['kst'], '%Y-%m-%d %H:%M').replace(tzinfo=KST)).total_seconds()))
                    v['live'] = v['age'] <= 180
                else: v['live'] = False
        else:
            for v in vals.values(): v['live'] = False
        nk = datetime.now(KST)
        ss = S.sessions(td) if td else {}
        s0 = ss[st][0] if st in ('overnight', 'pre', 'regular') and ss.get(st) else None      # 지금 세션이 열린 시각(뉴욕 시각으로 계산 — 서머타임에도 맞음)
        since = (now - s0).total_seconds() / 60 if s0 else 999.0
        if st == 'overnight' and HOLD_SHOW_MIN <= since < HOLD_SHOW_MIN + 10 and r_open_td != td and vals[ALERT_SYM].get('live') and vals[ALERT_SYM].get('r') is not None:
            r_open, r_open_td = vals[ALERT_SYM]['r'], td      # 야간 세션 첫 값(열린 뒤 5~15분 사이 첫 값) — 알림 글의 '이미 넘어 있었는지'. 뒤 토막은 중계의 px.r_open 을 이어받음
        msg = {'type': 'px', 'ts': nk.strftime('%Y-%m-%d %H:%M:%S'), 'at': nk.strftime('%H:%M:%S'), 'date': today,
               'hold': bool(live and since < HOLD_SHOW_MIN), 'open_at': s0.astimezone(KST).strftime('%H:%M') if s0 else None, 'r_open': r_open if (td and r_open_td == td) else None, 'stage': st, 'stage_ko': S.NAMES.get(st, st), 'live': live,
               'td': td.isoformat() if td else None, 'ref_date': ref_day(st, td).isoformat() if td else None,
               't': {s: {x: v.get(x) for x in ('n', 'p', 'ref', 'rs', 'r', 'bar', 'bar_date', 'age', 'live')} for s, v in vals.items()},
               'src': '한국투자 해외 시세 1분봉의 가장 새 값 · 기준 종가 대비 % · 확률 계산에는 쓰지 않음'}
        last_px = msg
        if live or time.time() - t_hb >= 60: send(msg); t_hb = time.time()
        # ── 급변 알림(③): 야간 세션 + 한국 정규장 중 · QQQ ±1.5% 가 세 번 이어질 때 · 방향마다 하루 한 번
        q = vals[ALERT_SYM]
        if live and st == 'overnight' and since >= HOLD_ALERT_MIN and kr_regular(now) and q.get('live') and q.get('r') is not None:
            for d, hit in (('up', q['r'] >= ALERT_PCT), ('down', q['r'] <= -ALERT_PCT)):
                if hit: hold[d] = hold[d] or time.time(); hbars[d].add(q.get('bar'))
                else: hold[d] = None; hbars[d] = set()
                if hit and time.time() - hold[d] >= ALERT_HOLD_S and len(hbars[d]) >= ALERT_BARS and not al[d]:
                    hm = datetime.now(KST).strftime('%H:%M'); al[d] = hm
                    row = {'date': today, 'time': hm, 'sym': ALERT_SYM, 'dir': d, 'pct': f"{q['r']:.3f}", 'price': f"{q['p']}", 'ref': f"{q['ref']}", 'ref_date': msg['ref_date'], 'stage': S.NAMES.get(st, st),
                           'others': ' '.join(f"{s}:{v['r']:+.2f}" for s, v in vals.items() if s != ALERT_SYM and v.get('r') is not None and v.get('live'))}
                    text = alert_text(today, hm, d, q, vals, S.NAMES.get(st, st), r_open if r_open_td == td else None, kospi_now(relay, today)); log('급변 알림: ' + text)
                    alog.append({'at': hm, 'dir': d, 'r': q['r'], 'p': q['p']})
                    push_alert(row, text, a.test or a.once)
                    send({'type': 'alert', 'date': today, 'sym': ALERT_SYM, 'th': ALERT_PCT, 'up': al['up'], 'down': al['down'], 'log': alog[-4:]})
        else: hold = {'up': None, 'down': None}; hbars = {'up': set(), 'down': set()}
        if loops == 0: send({'type': 'alert', 'date': today, 'sym': ALERT_SYM, 'th': ALERT_PCT, 'up': al['up'], 'down': al['down'], 'log': alog[-4:]})
        loops += 1
        if a.once or time.time() - t_log >= 600:
            t_log = time.time()
            log(f"{S.NAMES.get(st, st)}{'' if live else '(멈춤)'} · " + ' · '.join(f"{s} {v['p']}({v['r']:+.2f}% {v['bar']})" if v.get('r') is not None else f'{s} —' for s, v in vals.items()) + f" · 기준 {q.get('ref')}({msg['ref_date']}{' · 1분봉' if q.get('rs') == REG_SRC else ''}) · 조회 {k.calls} · 한도 초과 {k.errors} · 간격 {poll:.0f}초")
        if a.once: break
        if time.time() - t_err >= 300:               # 5분마다: 거절 비율 8% 초과 → 20초 간격, 4% 미만 → 10초(그 사이면 그대로)
            d_err = k.errors - err0; d_call = k.calls - call0; err0 = k.errors; call0 = k.calls; t_err = time.time()
            rate = d_err / d_call if d_call else 0.0
            np_ = POLL_SLOW if rate > 0.08 else POLL if rate < 0.04 else poll
            if np_ != poll: log(f'조회 간격 {poll:.0f}초 → {np_:.0f}초(지난 5분 거절 {d_err}/{d_call}건 = {100 * rate:.1f}%)'); poll = np_
        time.sleep(max(1.0, (poll if live else 20.0) - (time.time() - t0)))
    try: ws and ws.close()
    except Exception: pass
    log(f'끝 — 보낸 글 {sent} · 조회 {k.calls}번 · 한도 초과 응답 {k.errors} · 오늘 알림 {al}')
    if not (a.once or a.test) and loops:                         # 토막 기록(워크플로가 main 에 올림)
        n1 = datetime.now(KST)
        row = {'date': today, 'time': n1.strftime('%H:%M'), 'start': n0.strftime('%H:%M'), 'stage': S.NAMES.get(last_stage, last_stage or ''), 'calls': k.calls, 'errors': k.errors,
               'err_pct': f'{100 * k.errors / k.calls:.1f}' if k.calls else '', 'sent': sent, 'alert_up': al['up'] or '', 'alert_down': al['down'] or '',
               **{s: (f"{v['r']:.3f}" if v.get('r') is not None else '') for s, v in vals.items()}}
        try:
            os.makedirs(os.path.dirname(LOG_CSV), exist_ok=True); new = not os.path.exists(LOG_CSV)
            with open(LOG_CSV, 'a', encoding='utf-8', newline='') as f:
                w = csv.DictWriter(f, LCOLS, lineterminator='\n')
                if new: w.writeheader()
                w.writerow(row)
            json.dump({'saved': n1.strftime('%Y-%m-%d %H:%M:%S'), 'note': '실시간 중계(채널 usx)의 이 토막 마지막 값 — 중계에 붙지 못하는 화면용. 확률 계산에는 쓰지 않음',
                       'px': last_px, 'alert': {'date': today, 'sym': ALERT_SYM, 'th': ALERT_PCT, 'up': al['up'], 'down': al['down'], 'log': alog[-4:]},
                       'seg': {k_: row[k_] for k_ in ('start', 'time', 'calls', 'errors', 'err_pct', 'sent')}},
                      open(LAST_JSON, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            log(f"토막 기록: 조회 {k.calls} · 한도 초과 {k.errors}({row['err_pct']}%) → usx/data/rt_log.csv · rt_last.json")
        except Exception as e: log(f'토막 기록 실패 {type(e).__name__} {str(e)[:80]}')
    return 3 if dead else 0


if __name__ == '__main__':
    sys.exit(main())

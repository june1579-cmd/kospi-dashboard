# -*- coding: utf-8 -*-
"""fo/opt_live.py — 코스피200 옵션 행사가별(월물 가까운 결제월 4개 ±25%, 위클리 목·월 ±20%)을 한국투자 조회로 받아 '그날 임시값'을 만든다.

2026-12-07 사용자 결정("옵션 행사가별 바로 보기"): 방법 둘 다 · 범위 전부 · 거래량은 표기하되 임시값 · 16:25 와 19:17 둘 다 · 장중 가능한 자주.
  live  (장중 09:00~15:45): 종목별 현재가를 계속 돈다 — 지수 ±5% 안 행사가는 한 바퀴마다, 나머지는 몇 바퀴에 한 번.
        바퀴마다 실시간 중계(rtrelay, 채널 opt)로 보내 웹판이 바로 다시 그리고, 10분마다·끝날 때 opt-live 가지 live/today.csv.gz 에 저장.
  final (장 마감 뒤 16:20): 전체를 한 바퀴 돌아 그날 마지막 임시값을 live/today.csv.gz · final/날짜.csv.gz 에 저장 → fo-dashboard 가 반영.
값의 뜻: 미결제는 KRX 와 같음(2026-12-05 시험 190/190종목), 거래량은 협의대량이 빠져 KRX 보다 적을 수 있음(190종목 중 11종목) → 화면에 '임시'.
  거래가 없는 종목의 종가는 빈칸(KRX 와 같게). 저녁 19:17 KRX(로그인) 값이 들어오면 그 값을 쓰고, 다음 날 아침 KRX 공개 API 확정값으로 바뀐다.
한국투자 조회만 쓴다(주문 없음). 같은 키 한도(오류 없는 범위 초당 10건, 2026-12-07 재측정)를 theme-rt·money-rt·intraday-flow 와 나눠 쓰므로
  초당 3건 안쪽(3줄 동시, 시작 간격으로 묶음)으로 부르고, 한도 초과 응답(EGW00201)이 늘면 스스로 늦춘다(최저 초당 1.5건). KRX·금투협에 로그인하지 않는다. 비밀값은 찍지 않는다.
실행: python fo/opt_live.py --mode live --until 12:25 --repo _ol   /   --mode final --repo _ol   /   --mode test(한 바퀴 일부만, 저장 없음)
"""
import argparse
import csv
import datetime as dt
import gzip
import io
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path: sys.path.insert(0, ROOT)
from reach.kis import KIS, index_now, num, pick, second_thursday, weekly_codes  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
now = lambda: dt.datetime.now(KST)
QF = '/uapi/domestic-futureoption/v1/quotations/'
COLS = ['날짜', 'kind', 'code', 'cp', 'ym', 'exp', 'K', 'close', 'vol', 'oi', 'doi', 'iv', 't', 'spot']
RPS_MAX, RPS_MIN = 3.0, 1.5      # 초당 호출 — 3줄 동시로 부르되 시작 간격으로 묶음. 2026-12-07 시험: 한 줄은 응답 0.5초라 초당 1.8건뿐, 초당 3.5건에선 한도 초과 응답 9%(다른 수집기와 겹침) → 3건
WORKERS = 3
NEAR = 0.05                      # 지수 ±5% 안 = 한 바퀴마다
FAR_CHUNK = 160                  # 바퀴마다 먼 행사가를 이만큼씩
BASE_GAP = 0.25                  # (시험 스크립트 호환)
START_WAIT = 600                 # 시작할 때 지수를 못 받으면 이만큼(초)까지 다시 물음


class Limiter:
    """호출 시작 간격을 1/rps 초로 묶는다(여러 줄이 동시에 불러도 초당 rps 건을 넘지 않게)"""
    def __init__(self, rps): self.rps = rps; self.lock = threading.Lock(); self.nxt = 0.0

    def wait(self):
        with self.lock:
            t = time.time(); s = max(0.0, self.nxt - t); self.nxt = max(t, self.nxt) + 1.0 / self.rps
        if s: time.sleep(s)


def log(*a):
    print(now().strftime('[%H:%M:%S]'), *a, flush=True)


def nth_wd(y, m, wd, n):
    d = dt.date(y, m, 1); d += dt.timedelta(days=(wd - d.weekday()) % 7)
    return d + dt.timedelta(days=7 * (n - 1))


def expiry(kind, exp):
    try:
        if kind == 'om': return second_thursday(int(exp[:4]), int(exp[4:6]))
        y, m, n = 2000 + int(exp[:2]), int(exp[2:4]), int(exp.split('W')[1])
        return nth_wd(y, m, 3 if kind == 'owt' else 0, n)
    except Exception: return None


def trading_day(d):
    try: hol = set(json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays', []))
    except Exception: hol = set()
    return d.weekday() < 5 and d.isoformat() not in hol


def universe(spot, today, master=None):
    """[(kind, code, cp, K, exp)] — KRX 행사가별 저장과 같은 범위: 월물 가까운 결제월 4개 ±25%, 위클리(목·월) 상장 종목 ±20%"""
    wk = master or weekly_codes()
    om = [x for x in wk if x[0] == 'om' and len(x[4]) == 6]
    yms = sorted({x[4] for x in om if (expiry('om', x[4]) or today) >= today})[:4]
    U = [x for x in om if x[4] in yms and spot * 0.75 <= x[3] <= spot * 1.25]
    for kind in ('owt', 'owm'):
        U += [x for x in wk if x[0] == kind and (expiry(kind, x[4]) or today) >= today and spot * 0.8 <= x[3] <= spot * 1.2]
    return U, yms, wk


def fetch(k, code):
    r = k.get(QF + 'inquire-price', 'FHMIF10000000', {'FID_COND_MRKT_DIV_CODE': 'O', 'FID_INPUT_ISCD': code}, tries=3)
    o = r.get('output1') or r.get('output') or {}
    if isinstance(o, list): o = o[0] if o else {}
    oi = num(o.get('hts_otst_stpl_qty'))
    if oi is None: return None
    vol = num(o.get('acml_vol')); cur = pick(o, 'optn_prpr', '_prpr')
    return {'close': cur if vol else None, 'vol': vol, 'oi': oi, 'doi': num(o.get('otst_stpl_qty_icdc')), 'iv': pick(o, 'hts_ints_vltl', 'ints_vltl'), 't': now().strftime('%H:%M:%S')}


def rows_of(U, got, today, spot):
    out = []
    for kind, code, cp, K, exp in U:
        g = got.get(code)
        if not g: continue
        out.append({'날짜': today, 'kind': kind, 'code': code, 'cp': cp, 'ym': exp if kind == 'om' else '', 'exp': exp, 'K': K, **g, 'spot': spot})
    return out


def message(U, got, today, spot, tag):
    """중계로 보낼 글(만기별 행사가 배열) — 웹판 '장중 실시간(임시)'이 그린다"""
    ser = {}
    for kind, code, cp, K, exp in U:
        g = got.get(code)
        if not g: continue
        key = ('m' if kind == 'om' else kind) + exp
        s = ser.setdefault(key, {'kind': kind, 'exp': exp, 'd': {}})
        e = s['d'].setdefault(K, {})
        e[cp] = g
    out = []
    lab = {'om': '월물', 'owt': '위클리(목)', 'owm': '위클리(월)'}
    for key in sorted(ser, key=lambda x: ({'m': 0, 'o': 1}[x[0]], x)):
        s = ser[key]; Ks = sorted(s['d']); ed = expiry(s['kind'], s['exp'])
        name = f"월물 {s['exp'][:4]}-{s['exp'][4:]}" if s['kind'] == 'om' else f"{lab[s['kind']]} {s['exp']}"
        col = lambda cp, f: [(s['d'][K].get(cp) or {}).get(f) for K in Ks]
        out.append({'id': key, 'name': name, 'expiry': ed.isoformat() if ed else '', 'K': Ks, 'oiC': col('C', 'oi'), 'oiP': col('P', 'oi'), 'dC': col('C', 'doi'), 'dP': col('P', 'doi'),
                    'vC': col('C', 'vol'), 'vP': col('P', 'vol'), 'tC': col('C', 't'), 'tP': col('P', 't')})
    return {'type': 'chain', 'date': today, 't': now().strftime('%H:%M:%S'), 'tag': tag, 'spot': spot, 'n': len(got), 'of': len(U), 'series': out,
            'note': '한국투자 조회 임시값 — 미결제는 KRX 와 같음, 거래량은 협의대량이 빠져 적을 수 있음. 저녁 19:17 KRX 값·다음 날 아침 확정값으로 바뀜.'}


class Relay:
    def __init__(self):
        self.url = os.environ.get('RT_RELAY_URL'); self.key = os.environ.get('RT_RELAY_KEY'); self.ws = None; self.sent = 0

    def send(self, m):
        if not (self.url and self.key): return
        try:
            if self.ws is None:
                from websockets.sync.client import connect
                self.ws = connect(self.url.replace('https://', 'wss://') + '/pub?ch=opt', additional_headers={'Authorization': 'Bearer ' + self.key}, open_timeout=10, max_size=None)
            self.ws.send(json.dumps(m, ensure_ascii=False, separators=(',', ':'))); self.sent += 1
            if self.sent in (1, 10) or self.sent % 100 == 0: log('중계로 보냄', self.sent, '번째', m.get('tag'), f"{len(json.dumps(m)) // 1024}KB")
        except Exception as e:
            log('중계 전송 실패', type(e).__name__, str(e)[:80])
            try: self.ws and self.ws.close()
            except Exception: pass
            self.ws = None


def save(repo, rows, meta, final=False):
    """opt-live 가지에 한 커밋짜리로 덮어쓴다(기록이 쌓이지 않게). final 이면 final/날짜.csv.gz 도 남긴다(나중 검증용)."""
    if not repo: return
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=COLS); w.writeheader(); w.writerows(rows)
    data = gzip.compress(buf.getvalue().encode('utf-8'), mtime=0)
    os.makedirs(os.path.join(repo, 'live'), exist_ok=True)
    open(os.path.join(repo, 'live', 'today.csv.gz'), 'wb').write(data)
    json.dump(meta, open(os.path.join(repo, 'live', 'meta.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if final:
        os.makedirs(os.path.join(repo, 'final'), exist_ok=True); open(os.path.join(repo, 'final', meta['date'] + '.csv.gz'), 'wb').write(data)
    if not os.path.exists(os.path.join(repo, 'README.md')):
        open(os.path.join(repo, 'README.md'), 'w', encoding='utf-8').write('# opt-live\n코스피200 옵션 행사가별 한국투자 임시값(fo/opt_live.py). live/ = 오늘 마지막 값, final/ = 날마다 장 마감 뒤 값. 한 커밋짜리로 덮어씀.\n')
    g = lambda *a: subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True, timeout=120)
    g('add', '-A'); tree = g('write-tree').stdout.strip()
    c = subprocess.run(['git', '-C', repo, '-c', 'user.name=dashboard-bot', '-c', 'user.email=dashboard-bot@users.noreply.github.com', 'commit-tree', tree, '-m',
                        f"옵션 행사가별 임시값 {meta['date']} {meta['t']} ({meta['tag']})"], capture_output=True, text=True, timeout=60).stdout.strip()
    if not c: log('저장 실패: 커밋을 만들지 못함'); return
    for i in range(3):
        r = g('push', '-q', '-f', 'origin', f'{c}:refs/heads/opt-live')
        if r.returncode == 0: g('reset', '-q', '--soft', c); log('opt-live 가지에 저장', meta['t'], f"{len(rows)}종목"); return
        time.sleep(5 + 5 * i)
    log('저장 실패(push):', r.stderr[:120])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=['live', 'final', 'test'], default='test')
    ap.add_argument('--until', default='15:47')
    ap.add_argument('--repo', default='')
    a = ap.parse_args()
    t0 = now(); today = t0.date(); ts = today.isoformat()
    if a.mode != 'test' and not trading_day(today): log('거래일이 아님 — 끝'); return
    end = t0.replace(hour=int(a.until[:2]), minute=int(a.until[3:]), second=0, microsecond=0)
    if a.mode == 'live' and t0 >= end: log('끝낼 시각이 이미 지남 — 끝', a.until); return
    # 2026-12-07: GitHub 예약은 몇 시간씩 늦게 올 수 있다(ops/wake/README.md). 다음 날 장 전에 돌면 전날 마감 값을 오늘 날짜로 적게 되므로 시각을 본다.
    hm = t0.strftime('%H:%M')
    if a.mode == 'live' and hm < '08:40': log('장중 수집은 08:40 뒤에만 시작 — 끝(늦게 온 실행)', hm); return
    if a.mode == 'final' and hm < '15:45': log('마감 뒤 수집은 15:45 뒤에만 — 끝(늦게 온 실행)', hm); return
    k = KIS(gap=0.0); lim = Limiter(RPS_MAX)
    if not k.ok(): log('한국투자 키 없음 — 끝'); return
    ix = index_now(k); spot = ix.get('cur')                          # 토큰을 먼저 한 줄로 받아 둔다(동시 호출 전)
    # 2026-12-28: 08:56 에 출발한 실행이 한국투자가 답 없이 끊는 때(08:51~08:58)를 만나 네 번(65초) 만에 '성공'으로 끝났고, 토막 지킴이가 09:03 에 다시 띄울 때까지 비어 첫 글이 약 8분 늦음.
    #   → 많아야 10분 동안 15초마다 다시 묻는다. 장중 수집은 그래도 안 되면 끝 코드 3(새 러너로 넘김 — 도는 도중 못 붙을 때와 같은 길).
    t1 = time.time(); again = 0
    while not spot and a.mode != 'test' and time.time() - t1 < START_WAIT and (a.mode == 'final' or now() < end - dt.timedelta(minutes=5)):
        again += 1; log(f'코스피200 지수를 못 받음({ix.get("msg")}) — 15초 뒤 다시 물음({again}번째)'); time.sleep(15)
        ix = index_now(k); spot = ix.get('cur')
    if not spot: log('코스피200 지수를 못 받음 — 끝', ix.get('msg')); return 3 if a.mode == 'live' else None
    if again: log(f'코스피200 지수를 받음 — {again}번 더 물음 · {time.time() - t1:.0f}초 늦게 시작')
    U, yms, master = universe(spot, today)
    log(f'시작 {a.mode} · 코스피200 {spot} · 월물 {yms} · 종목 {len(U)}개(월물 {sum(1 for x in U if x[0] == "om")} · 위클리 목 {sum(1 for x in U if x[0] == "owt")} · 월 {sum(1 for x in U if x[0] == "owm")})')
    rel = Relay(); got = {}; bad = 0; last_save = time.time(); err0 = 0; calm = 0

    def one(c):
        lim.wait(); return c, fetch(k, c)

    def tick(codes):
        nonlocal bad
        with ThreadPoolExecutor(WORKERS) as ex:
            for c, g in ex.map(one, codes):
                if g: got[c] = g
                else: bad += 1

    def tune():
        nonlocal err0, calm
        new = k.errors - err0; err0 = k.errors
        if new > 3: lim.rps = max(RPS_MIN, lim.rps * 0.75); calm = 0; log(f'한도 초과 응답 {new}번 — 초당 {lim.rps:.1f}건으로 늦춤')
        else:
            calm += 1
            if calm >= 3 and lim.rps < RPS_MAX: lim.rps = min(RPS_MAX, lim.rps + 0.25); calm = 0

    def snapshot(tag):
        return {'date': ts, 't': now().strftime('%H:%M:%S'), 'tag': tag, 'spot': spot, 'n': len(got), 'of': len(U), 'yms': yms, 'calls': k.calls, 'errors': k.errors, 'bad': bad}

    if a.mode in ('final', 'test'):
        codes = [x[1] for x in U] if a.mode == 'final' else [x[1] for x in sorted(U, key=lambda x: abs(x[3] / spot - 1))[:60]]
        tick(codes)
        if a.mode == 'final':
            ix = index_now(k); spot = ix.get('cur') or spot
            meta = snapshot('장 마감 뒤'); rows = rows_of(U, got, ts, spot)
            rel.send(message(U, got, ts, spot, '장 마감 뒤')); save(a.repo, rows, meta, final=True)
        else:
            m = message(U, got, ts, spot, '시험')
            log('시험: 받은 종목', len(got), '/', len(codes), '· 실패', bad, '· 글 크기', len(json.dumps(m)) // 1024, 'KB · 보기', json.dumps(m['series'][0] if m['series'] else {}, ensure_ascii=False)[:600])
        log(f'끝 — 호출 {k.calls}번 · 한도 초과 등 오류 {k.errors} · 못 받은 종목 {bad}')
        return

    # live: 가까운 행사가는 바퀴마다, 먼 행사가는 FAR_CHUNK 씩 돌아가며
    rnd = 0; fi = 0; uni_at = time.time()
    dead = False                                                       # 2026-12-22: 도는 도중 한국투자에 못 붙게 되면(reach/kis.py dead 표시) 끝 코드 3 → 워크플로가 새 러너로 넘김
    while now() < end:
        if getattr(k, 'dead', False): dead = True; log('한국투자에 붙지 못함 — 조회가 계속 연결 오류 · 수집을 끝내고 새 러너로 넘김(끝 코드 3)'); break
        near = [x[1] for x in U if abs(x[3] / spot - 1) <= NEAR]; far = [x[1] for x in U if abs(x[3] / spot - 1) > NEAR]
        if rnd == 0:                                                   # 첫 바퀴: 가까운 행사가 먼저 보내고, 먼 행사가는 나눠 받으며 보냄
            tick(near); rel.send(message(U, got, ts, spot, '장중(첫 바퀴)'))
            for j in range(0, len(far), 400): tick(far[j:j + 400]); rel.send(message(U, got, ts, spot, '장중(첫 바퀴)'))
        else:
            chunk = far[fi:fi + FAR_CHUNK]; fi = fi + FAR_CHUNK if fi + FAR_CHUNK < len(far) else 0; tick(chunk); tick(near)
        rnd += 1
        ix = index_now(k); spot = ix.get('cur') or spot
        rel.send(message(U, got, ts, spot, '장중'))
        if time.time() - last_save > 600: save(a.repo, rows_of(U, got, ts, spot), snapshot('장중')); last_save = time.time()
        if time.time() - uni_at > 1800:                               # 30분마다 범위 다시(지수가 움직이면 새 행사가를 더함 — 있던 것은 그대로 둠)
            U2, _, _ = universe(spot, today, master); have = {x[1] for x in U}; add = [x for x in U2 if x[1] not in have]
            if add: U += add; log('범위에 더함', len(add), '종목 — 지금', len(U))
            uni_at = time.time()
        tune()
        if rnd in (1, 2) or rnd % 20 == 0: log(f'{rnd}바퀴 · 받은 종목 {len(got)}/{len(U)} · 호출 {k.calls} · 오류 {k.errors} · 초당 {lim.rps:.1f}건')
    save(a.repo, rows_of(U, got, ts, spot), snapshot('장중 끝'))
    log(f'끝 — {rnd}바퀴 · 호출 {k.calls}번 · 오류 {k.errors} · 못 받은 종목 {bad}')
    return 3 if dead else None


if __name__ == '__main__':
    sys.exit(3 if main() == 3 else 0)

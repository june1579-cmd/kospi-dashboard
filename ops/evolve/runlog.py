# -*- coding: utf-8 -*-
"""ops/evolve/runlog.py — GitHub 실행 기록에서만 보이는 고장을 찾는다(2026-12-28 사용자 승인 U-1228-3). evolve.py 의 규칙 꼴 'runs' 가 부른다.

왜: 하루 넘게 늦게 찾고 규칙도 없던 고장 16건 가운데 넷은 값이 아니라 실행 기록에 남아 있었다. 감시(watchdog)는 '마지막 실행이 실패했나'를 보므로 아래 네 가지는 보지 못한다.
무엇(what):
  after  취소로 끝난 실행 안에서 작업이 끝까지 성공함 — 취소가 듣지 않아 계산·커밋이 겹침(U-1213-2)
  twice  이미 다 돌린 칸을 늦게 온 GitHub 예약이 또 돎(U-1203-3 · U-1226-2)
  limit  작업 시간 제한에 걸려 끊김 — GitHub 는 '취소'로 적어 실패로 세지 않음(U-1205-1 · U-1203-2)
  flaky  하루 안에 두 번 넘게 실패했는데 마지막 실행이 성공이라 감시가 열지 않음(U-1226-1)
어디서: 총괄 요약이 이미 모아 둔 지난 26시간 실행 목록(hub-data 가지 runs.json, 10~15분마다 새로 씀)을 읽는다 — 목록을 따로 부르지 않는다.
        after 만 그 실행의 작업 목록을 GitHub 에 물어본다(하루 한두 번, 많아야 한 번에 20건). 비밀값·KRX·한국투자·알림 없음, 실행을 멈추거나 다시 돌리지 않는다.
시험: 지난 사건은 cases.json 의 runs(그때 실행 목록 파일)로 다시 푼다.
"""
import datetime as dt, json, os, re, subprocess

KST = dt.timezone(dt.timedelta(hours=9))
UTC = dt.timezone.utc
REPO = os.environ.get('GITHUB_REPOSITORY') or 'june1579-cmd/kospi-dashboard'
ID, WF, CODE, EV, START, SEC, WAKE, TRY = range(8)           # runs.json 한 줄의 자리. 결과: s 성공 f 실패 t 시간 초과 x 취소 k 건너뜀 u 시작 실패 / 계기: S 예약 D 부름 R 이어서 P 올림


def rows(s):
    """실행 목록 — 지난 사건이면 그때 목록, 지금이면 hub-data 의 것. 세 시간 넘게 묵었거나 없으면 None(보지 않음)"""
    if s.runs is not None: return s.runs
    if s.refs is not None: return None                                       # 실행 목록이 없는 지난 판
    h, R = now_list(s); return R if h is not None and h <= OLD_H else None

OLD_H = 3
def now_list(s):
    """(몇 시간 전 것인가, 줄들) — hub-data 를 읽지 못했으면 (None, [])"""
    try: d = json.loads(s.git('show', 'origin/hub-data:runs.json') or ''); return (s.now - dt.datetime.fromtimestamp(d['gen_ts'] / 1000, KST)).total_seconds() / 3600, d.get('rows') or []
    except (ValueError, KeyError, TypeError): return None, []


class Flow:
    """워크플로 파일에서 읽는 것: 예약 식 · 작업 시간 제한(분) · 겹치면 앞 실행을 취소하는가"""
    def __init__(s, text):
        t = text or ''; s.ok = bool(t); s.cron = [c for c in re.findall(r"^\s*-\s*cron:\s*['\"]([^'\"]+)['\"]", t, re.M) if len(c.split()) == 5]
        s.limit = sorted({int(x) for x in re.findall(r'^ {4}timeout-minutes:\s*(\d+)', t, re.M)}); s.drop = bool(re.search(r'cancel-in-progress:\s*true', t))

def field(spec, lo, hi):
    o = set()
    for p in spec.split(','):
        st = 1
        if '/' in p: p, x = p.split('/'); st = int(x)
        a, b = (lo, hi) if p == '*' else map(int, p.split('-')) if '-' in p else (int(p), int(p))
        o |= set(range(a, b + 1, st))
    return o

def ticks(crons, a, b):
    """a~b(UTC) 사이의 예약 시각"""
    out = set()
    for e in crons:
        try: mi, ho, dm, mo, dw = (field(x, lo, hi) for x, (lo, hi) in zip(e.split(), ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))))
        except ValueError: continue
        dw = {x % 7 for x in dw}; f = e.split(); d = a.date()
        while d <= b.date():
            w = (d.weekday() + 1) % 7; ok = (d.day in dm and w in dw) if '*' in (f[2], f[4]) else (d.day in dm or w in dw)
            if ok and d.month in mo: out |= {t for h in ho for m in mi for t in [dt.datetime(d.year, d.month, d.day, h, m, tzinfo=UTC)] if a <= t <= b}
            d += dt.timedelta(days=1)
    return sorted(out)

def jobs(row):
    """그 실행의 작업 [(결과, 걸린 초)] — 지난 사건은 줄 끝에 적어 둔 것, 지금은 GitHub 에 물어봄. 못 물어보면 None"""
    if len(row) > 8: return row[8]
    try:
        r = subprocess.run(['gh', 'api', f'repos/{REPO}/actions/runs/{row[ID]}/jobs?per_page=50'], capture_output=True, text=True, timeout=60)
        P = lambda x: dt.datetime.fromisoformat(x.replace('Z', '+00:00'))
        return [(j.get('conclusion'), int((P(j['completed_at']) - P(j['started_at'])).total_seconds()) if j.get('completed_at') and j.get('started_at') else 0) for j in json.loads(r.stdout)['jobs']] if r.returncode == 0 else None
    except (OSError, ValueError, KeyError, subprocess.SubprocessError): return None


def find(s, r):
    """[(워크플로 파일, 글, 마지막으로 그런 때)] — 같은 워크플로는 한 줄로 묶음"""
    R = rows(s)
    if R is None: return []
    what, by, fl, first = r['what'], {}, {}, min((x[START] for x in R), default=0)
    for x in R: by.setdefault(x[WF], []).append(x)
    flow = lambda w: fl.setdefault(w, Flow(s.text('.github/workflows/' + w)))
    at = lambda sec: dt.datetime.fromtimestamp(sec, KST); hm = lambda x: f'{at(x[START]):%m/%d %H:%M}'; out, asked = [], 0
    for w, L in sorted(by.items()):
        L.sort(key=lambda x: x[START]); hit, why = [], ''
        if what == 'limit':
            c = [x for x in L if x[CODE] in 'xt' and (x[SEC] or 0) >= 300]
            if c and flow(w).ok and not flow(w).drop:
                hit = [x for x in c if x[CODE] == 't' or any(-30 <= x[SEC] - 60 * m <= 240 for m in flow(w).limit)]
                why = f"작업 시간 제한({'·'.join(map(str, flow(w).limit))}분)에 걸려 끊김"
        elif what == 'after':
            c = [x for x in L if x[CODE] == 'x' and (x[SEC] or 0) >= 60 * r.get('min', 5)]
            if c and flow(w).ok and not flow(w).drop:
                for x in c[-20:]:
                    if asked >= 20: break
                    j = jobs(x); asked += len(x) <= 8
                    if any(a == 'success' and b >= 60 for a, b in j or []): hit.append(x)
                why = '취소로 끝났는데 안의 작업은 끝까지 성공함 — 취소가 듣지 않음'
        elif what == 'twice':
            c = [x for x in L if x[EV] == 'S' and x[CODE] == 's' and (x[SEC] or 0) >= 60 * r.get('min', 1)]
            if c and flow(w).cron:
                D = [x[START] for x in L if x[EV] == 'D' and x[CODE] in 'sr']
                for x in c:
                    e = dt.datetime.fromtimestamp(x[START], UTC); T = ticks(flow(w).cron, e - dt.timedelta(hours=14), e)
                    if T and T[0].timestamp() >= first and all(any(-240 <= d - t.timestamp() <= 3600 for d in D) for t in T): hit.append(x)      # 앞 14시간의 모든 칸을 깨우기가 이미 돌렸을 때만
                why = '이미 다 돌린 칸을 늦게 온 예약이 또 돎'
        elif what == 'flaky':
            c = [x for x in L if x[CODE] in 'ftu' and x[EV] in 'SDR']; done = [x for x in L if x[CODE] in 'sftu']
            if len(c) >= r.get('n', 2) and done[-1][CODE] == 's': hit = c; why = f'하루 안에 {len(c)}번 실패(마지막 실행은 성공이라 감시는 열지 않음)'
        if hit: out.append((w, f"{w}: {why} — {', '.join(hm(x) for x in hit[-3:])}{f' 등 {len(hit)}번' if len(hit) > 3 else ''}(실행 {hit[-1][ID]})", at(hit[-1][START] + (hit[-1][SEC] or 0))))
    return out

# -*- coding: utf-8 -*-
"""ops/audit.py — 업그레이드 에이전트용 운영 점검 자료 만들기(2026-11-26 추가).
GitHub 가 돌린다(.github/workflows/ops-audit.yml). Claude 를 쓰지 않는다. 숫자만 모으고 판단은 하지 않는다.

모으는 것(기간 AUDIT_DAYS 일, 기본 7)
  1 워크플로마다: 실행 수·결과별 수·성공률·연속 실패·마지막 성공·걸린 시간(중앙값·p90·합계)·다시 돌린 수·
    예약(schedule) 지킴률(예정 횟수 대비 실제)·예약 지연(중앙값·최대)·걸린 시간 추세
  2 자료 최신성: ops/systems.json 의 fresh 목록(파일·폴더·가지 끝) 마지막 커밋 시각
  3 가지(branch)마다 마지막 커밋 시각·최신 파일 크기 합·파일 수, main 맨 위 폴더별 크기(main_dirs) — 2026-12-08 U-1208-6
  4 저장소: 크기, 큰 파일, 웹판 페이지 크기(아티팩트 256KB 한도 대비)
  5 감시·수리: 열린 수리 요청, 기간 안 수리 기록 수, 업그레이드 대기열 상태별 수
  6 Claude 예약 작업: ops/out/claude_tasks.json(업그레이드 에이전트가 적어 둔 것)이 있으면 요약만 옮김
결과: ops/out/audit_<기간>d.json → docs/ops/data/audit_<기간>d.json(웹판 '운영 점검')
비밀값은 읽지 않는다(GitHub 가 준 실행 토큰만 쓴다). 다른 코드를 실행하지 않는다.
"""
import datetime as dt
import glob
import json
import os
import re
import statistics
import subprocess
import sys
import time
from collections import Counter

import yaml
from croniter import croniter

KST = dt.timezone(dt.timedelta(hours=9))
UTC = dt.timezone.utc
REPO = os.environ.get('GITHUB_REPOSITORY', 'june1579-cmd/kospi-dashboard')
DAYS = int(os.environ.get('AUDIT_DAYS') or 7)
NOW = dt.datetime.now(UTC)
SINCE = NOW - dt.timedelta(days=DAYS)
BAD = {'failure', 'timed_out', 'startup_failure'}
SKIP = {'cancelled', 'skipped', 'neutral', 'action_required', 'stale'}
# 2026-12-03 업그레이드 요청 U-1203-4: cfclock/worker.js SLOTS 가 부르는 워크플로 — GitHub 예약은 예비
CLOCK = {'reach.yml', 'reach-bars.yml', 'reach-night.yml', 'intraday-flow.yml'}
ERRS = []


# 2026-12-07 업그레이드 요청 U-1207-2: GitHub 일시 오류(HTTP 5xx·timeout·connection)면 20초·40초 쉬고 두 번 더(모두 3번), 그래도 안 되면 RuntimeError
RETRY_WAITS = (20, 40)


def _transient(msg):
    m = (msg or '').lower()
    return 'http 5' in m or 'timeout' in m or 'connection' in m


def _gh_run(args, timeout):
    for i in range(len(RETRY_WAITS) + 1):   # 2026-12-07 업그레이드 요청 U-1207-2
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as ex:
            if i < len(RETRY_WAITS): time.sleep(RETRY_WAITS[i]); continue
            raise RuntimeError(f'시간 초과({timeout}초): {ex}'[:200])
        if r.returncode == 0: return r
        msg = (r.stderr or r.stdout).strip()
        if _transient(msg) and i < len(RETRY_WAITS): time.sleep(RETRY_WAITS[i]); continue
        raise RuntimeError(msg[:200])


def gh_json(path):
    r = _gh_run(['gh', 'api', path], 90)   # 2026-12-07 업그레이드 요청 U-1207-2
    return json.loads(r.stdout)


def gh_lines(path, jq):
    r = _gh_run(['gh', 'api', '--paginate', path, '--jq', jq], 600)   # 2026-12-07 업그레이드 요청 U-1207-2
    return [json.loads(x) for x in r.stdout.splitlines() if x.strip()]


RUNS_JQ = '.workflow_runs[] | {id,name,path,head_branch,event,status,conclusion,created_at,run_started_at,updated_at,run_attempt,display_title}'
RUNS_CAP = 1000   # GitHub actions/runs 는 created 같은 거르기 조건이 있으면 한 번에 최대 1,000개만 돌려준다


RUNS_JQ_TC = '(.total_count | {_tc: .}), (' + RUNS_JQ + ')'   # 2026-12-20 U-1220-5: 쪽마다 total_count 도 함께 받음(받은 수와 맞춰 봄)
MIN_SPAN = dt.timedelta(minutes=15)   # 2026-12-20 U-1220-5: 한도에 닿은 구간을 반으로 나누는 가장 작은 크기


def fetch_runs(since, now, get=None):
    """기간 안 실행 목록을 UTC 하루 단위 구간으로 나눠 받아 id 로 겹침 없이 합친다.
    2026-11-29 고침(U-1128-1): 한 번에 받으면 1,000개 한도에 잘려 7일 창 앞부분(11/28 기준 약 7시간)이 빠지고 28일 점검은 약 7일치만 봤다.
    2026-12-20 고침(U-1220-5): 한 구간이 한도(1,000개)에 닿으면 1,000 아래가 될 때까지 되풀이해 반으로 나눈다(가장 작게 15분 — 12/17 09:00~20:59 KST 반 구간이 1,005번이라 한 번 나누기로는 모자랐다).
    그래도 닿거나, 첫 쪽 total_count 가 받은 수보다 크면 ERRS 에 '몇 번 빠짐'으로 적는다. get(a, b) 은 목록 또는 (목록, total_count) 를 돌려준다."""
    def iso(d): return d.strftime('%Y-%m-%dT%H:%M:%SZ')
    if get is None:
        def get(a, b):
            rows = gh_lines(f'repos/{REPO}/actions/runs?per_page=100&created={iso(a)}..{iso(b)}', RUNS_JQ_TC)
            return [r for r in rows if '_tc' not in r], next((r['_tc'] for r in rows if '_tc' in r), None)
    sec = dt.timedelta(seconds=1)

    def fetch(a, b):
        res = get(a, b)
        part, tc = res if isinstance(res, tuple) else (res, None)
        got = len({r['id'] for r in part})
        if len(part) >= RUNS_CAP:
            if b - a >= 2 * MIN_SPAN:
                mid = a + dt.timedelta(seconds=int((b - a).total_seconds() // 2))
                return fetch(a, mid) + fetch(mid + sec, b)
            ERRS.append(f'실행 목록 한도({RUNS_CAP}) — {k(a)}~{k(b)} 일부 빠짐' + (f'({tc - got}번 빠짐)' if tc and tc > got else ''))
        elif tc is not None and tc > got:
            ERRS.append(f'실행 목록 — {k(a)}~{k(b)} {tc - got}번 빠짐(total_count {tc} · 받음 {got})')
        return part

    a = since.replace(microsecond=0); end = now.replace(microsecond=0) + sec
    spans = []        # [시작, 끝] — created 범위는 양 끝을 포함하므로 끝은 다음 구간 시작 1초 전
    while a < end:
        b = min((a + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0), end)
        spans.append((a, b - sec)); a = b
    seen = {}
    for a, b in spans:
        for r in fetch(a, b): seen.setdefault(r['id'], r)
    return sorted(seen.values(), key=lambda r: (r['created_at'], r['id']), reverse=True)


# 2026-12-20 업그레이드 요청 U-1220-5: 작업 시간 제한(timeout-minutes)에 걸려 끊긴 실행은 GitHub 가 결론을 'cancelled' 로 줘서 실패 수·성공률에서 빠졌다
# (예: usx 12/19 10:12 깨우기 50423658323 — 45분 제한). 취소된 실행 가운데 1분 넘게 돈 것만, 그리고 그 워크플로(기본 가지 파일)의 가장 짧은 작업 제한
# (없으면 GitHub 기본 360분)보다 1분 덜 돈 것까지만 골라(시간 초과라면 반드시 그만큼 돌았으므로 빠뜨리지 않음 — 취소 약 2,260건/7일을 다 보지 않으려고)
# 그 실행 작업의 주석(check-run annotations)에 'exceeded the maximum execution time' 이 있으면 결론을 'timed_out' 으로 바꿔 실패로 센다.
# 기본 가지가 아닌 실행·파일이 없는 워크플로는 1분 조건만 본다. 확인이 TIMEOUT_CHECK_MAX 건을 넘거나 읽기가 실패하면 ERRS 에 적는다.
TIMEOUT_MSG = 'exceeded the maximum execution time'
TIMEOUT_CHECK_MAX = 300


def job_timeout_min(path, cache={}):
    if path not in cache:
        v = None
        try:
            y = yaml.safe_load(open(path, encoding='utf-8')) or {}
            ts = [j.get('timeout-minutes', 360) for j in (y.get('jobs') or {}).values() if isinstance(j, dict)]
            ts = [x for x in ts if isinstance(x, (int, float))]
            v = min(ts) if ts else 360
        except Exception: v = None
        cache[path] = v
    return cache[path]


def mark_timed_out(runs):
    cand = []
    for r in runs:
        if r.get('conclusion') != 'cancelled': continue
        d = mins(t(r.get('run_started_at')), t(r.get('updated_at')))
        if d is None or d <= 1: continue
        lim = job_timeout_min(r['path']) if r.get('head_branch') == 'main' and os.path.exists(r['path']) else None
        if lim is not None and d < lim - 1: continue
        cand.append(r)
    if len(cand) > TIMEOUT_CHECK_MAX:
        ERRS.append(f'시간 초과 확인 — 후보 {len(cand)}건 가운데 최근 {TIMEOUT_CHECK_MAX}건만 봄')
        cand = sorted(cand, key=lambda r: r['created_at'], reverse=True)[:TIMEOUT_CHECK_MAX]
    n = 0; fails = 0
    for r in cand:
        try:
            jobs = gh_json(f"repos/{REPO}/actions/runs/{r['id']}/jobs?per_page=50").get('jobs', [])
            hit = False
            for j in jobs:
                if j.get('conclusion') != 'cancelled': continue
                if any(TIMEOUT_MSG in (a.get('message') or '') for a in gh_json(f"repos/{REPO}/check-runs/{j['id']}/annotations?per_page=50")):
                    hit = True; break
            if hit: r['conclusion'] = 'timed_out'; r['cut_by_timeout'] = True; n += 1
        except Exception as ex:
            fails += 1
            if fails <= 3: ERRS.append(f"시간 초과 확인 실패 {r['id']}: {str(ex)[:80]}")
    if fails > 3: ERRS.append(f'시간 초과 확인 실패 모두 {fails}건')
    return dict(candidates=len(cand), found=n, check_failed=fails)


def t(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(UTC) if s else None


def k(d):
    return d.astimezone(KST).strftime('%Y-%m-%d %H:%M') if d else None


def mins(a, b):
    return round((b - a).total_seconds() / 60, 1) if a and b else None


def pct(a, b):
    return round(100 * a / b, 1) if b else None


def load_workflow_files():
    """기본 가지(main)의 워크플로 파일 → {경로: {name, crons, triggers}}. 예약은 기본 가지 파일만 돈다."""
    out = {}
    for f in sorted(glob.glob('.github/workflows/*.yml') + glob.glob('.github/workflows/*.yaml')):
        try:
            y = yaml.safe_load(open(f, encoding='utf-8')) or {}
            on = y.get('on', y.get(True))        # pyyaml 은 키 on 을 True 로 읽는다
            trig = list(on.keys()) if isinstance(on, dict) else ([on] if isinstance(on, str) else list(on or []))
            sch = (on.get('schedule') if isinstance(on, dict) else None) or []
            out[f] = dict(name=y.get('name') or os.path.basename(f), crons=[s['cron'] for s in sch if isinstance(s, dict) and s.get('cron')], triggers=trig)
        except Exception as ex:
            ERRS.append(f'워크플로 파일 읽기 실패 {f}: {str(ex)[:80]}')
    return out


def cron_ticks(expr, a, b):
    out = []; it = croniter(expr, a)
    for _ in range(5000):
        x = it.get_next(dt.datetime)
        if x > b: break
        out.append(x)
    return out


def last_tick(exprs, at):
    best = None
    for e in exprs:
        try:
            x = croniter(e, at).get_prev(dt.datetime)
            if best is None or x > best: best = x
        except Exception: pass
    return best


def analyze_runs(runs, files, sysmap, api):
    by = {}
    for r in runs: by.setdefault(r['path'], []).append(r)
    paths = set(by) | set(files)
    res = []
    for p in sorted(paths):
        rs = sorted(by.get(p, []), key=lambda r: r['created_at'], reverse=True)
        f = files.get(p, {})
        name = api.get(p, {}).get('name') or f.get('name') or (rs[0]['name'] if rs else None) or p   # 실행 이름(run-name)이 아니라 워크플로 이름
        born = t(api.get(p, {}).get('created_at')) or SINCE
        concl = Counter((r['conclusion'] or r['status']) for r in rs)
        done = [r for r in rs if r['status'] == 'completed' and r['conclusion'] not in SKIP]
        ok = [r for r in done if r['conclusion'] == 'success']
        streak = 0
        for r in done:
            if r['conclusion'] in BAD: streak += 1
            else: break
        durs = [d for d in (mins(t(r.get('run_started_at')), t(r['updated_at'])) for r in done) if d is not None and d >= 0]
        recent = [mins(t(r.get('run_started_at')), t(r['updated_at'])) for r in done if t(r['created_at']) > NOW - dt.timedelta(hours=48)]
        older = [mins(t(r.get('run_started_at')), t(r['updated_at'])) for r in done if t(r['created_at']) <= NOW - dt.timedelta(hours=48)]
        recent = [x for x in recent if x is not None]; older = [x for x in older if x is not None]
        w = dict(name=name, path=p, on_main=p in files, triggers=f.get('triggers', []), crons=f.get('crons', []),
                 system=sysmap.get(name), runs=len(rs), by_result=dict(concl), completed=len(done), success=len(ok),
                 success_rate=pct(len(ok), len(done)), fail_streak=streak,
                 reruns=sum(1 for r in rs if (r.get('run_attempt') or 1) > 1),
                 events=dict(Counter(r['event'] for r in rs)), handed=sum(1 for r in rs if r['event'] == 'workflow_dispatch' and '넘겨받음' in (r.get('display_title') or '')),   # 2026-12-24 U-1224-6: 다른 러너에서 넘겨받은 실행 수(실행 이름은 12/24 저녁부터)
                 last=dict(at=k(t(rs[0]['created_at'])), result=rs[0]['conclusion'] or rs[0]['status'], event=rs[0]['event'], branch=rs[0]['head_branch'], id=rs[0]['id']) if rs else None,
                 last_success=k(t(ok[0]['updated_at'])) if ok else None,
                 last_failure=dict(at=k(t(next(r for r in done if r['conclusion'] in BAD)['updated_at'])), id=next(r for r in done if r['conclusion'] in BAD)['id']) if any(r['conclusion'] in BAD for r in done) else None,
                 dur_median=round(statistics.median(durs), 1) if durs else None,
                 dur_p90=round(sorted(durs)[int(0.9 * (len(durs) - 1))], 1) if durs else None,
                 dur_total=round(sum(durs), 1) if durs else 0,
                 dur_recent_median=round(statistics.median(recent), 1) if recent else None,
                 dur_older_median=round(statistics.median(older), 1) if older else None,
                 branches=dict(Counter(r['head_branch'] for r in rs)))
        # 예약 지킴률·지연(기본 가지 파일의 예약만)
        if w['crons']:
            ticks = []; gap = None
            for e in w['crons']:
                try:
                    ticks += cron_ticks(e, max(SINCE, born), NOW - dt.timedelta(hours=1))     # 워크플로가 생긴 뒤의 예정만 센다
                    d = cron_ticks(e, NOW - dt.timedelta(days=8), NOW)
                    g = min((b - a).total_seconds() / 60 for a, b in zip(d, d[1:])) if len(d) > 1 else None
                    if g is not None: gap = g if gap is None else min(gap, g)
                except Exception as ex: ERRS.append(f'예약 식 해석 실패 {name} {e}: {ex}')
            # 2026-11-26: 깨우기 장치(ops/wake)가 부른 실행(이름에 '깨우기')도 예약 실행으로 센다. 늦게 와서 스스로 취소한 예약 실행(중복)은 빼고 따로 센다
            # 2026-12-03 업그레이드 요청 U-1203-4: 이름에 '정시 시계'가 든 workflow_dispatch(cfclock 이 부른 실행)도 함께 센다
            # 2026-12-24 업그레이드 요청 U-1224-6: 못 붙는 러너에서 넘겨받은 실행(이름에 '넘겨받음 N')은 예약 하나가 둘로 세어지지 않게 빼고 w['handed'] 에 따로 센다
            wake = [r for r in rs if r['event'] == 'workflow_dispatch' and ('깨우기' in (r.get('display_title') or '') or '정시 시계' in (r.get('display_title') or '')) and '넘겨받음' not in (r.get('display_title') or '')]
            dup = [r for r in rs if r['event'] == 'schedule' and r.get('conclusion') == 'cancelled' and wake]
            sch = [r for r in rs if r['event'] == 'schedule' and r not in dup] + wake
            delays = []
            for r in sch:
                c = t(r['created_at']); lt = last_tick(w['crons'], c)
                if lt: delays.append(mins(lt, c))
            w['schedule'] = dict(expected=len(ticks), actual=len(sch), coverage=pct(len(sch), len(ticks)) if ticks else None,
                                 delay_median=round(statistics.median(delays), 1) if delays else None,
                                 delay_max=max(delays) if delays else None,
                                 delay_over60=sum(1 for d in delays if d >= 60), min_gap=gap, woken=len(wake), dup_cancelled=len(dup),
                                 delay_note='예약 간격이 짧아 지연은 간격보다 작게만 보임(지킴률을 볼 것)' if gap is not None and gap < 120 else None)
            # 2026-12-03 업그레이드 요청 U-1203-4: 정시 시계가 부르는 워크플로는 GitHub 예약이 예비라 지킴률·지연을 재지 않는다(원래 숫자는 backup 에 남김)
            if os.path.basename(p) in CLOCK:
                bk = dict(w['schedule'])
                w['schedule'] = dict(bk, expected=0, actual=0, coverage=None, delay_median=None, delay_max=None, clock=True,
                                     delay_note='정시 시계(cfclock)가 부름 — GitHub 예약은 예비(늦게 오면 스스로 멈춤)', backup=bk)
            # 2026-12-06 업그레이드 요청 U-1206-4: GitHub 에서 꺼진 워크플로는 예약 지킴률을 재지 않는다(원래 숫자는 backup 에 남김)
            if (api.get(p) or {}).get('state', 'active') != 'active':
                bk = dict(w['schedule'])
                w['schedule'] = dict(bk, expected=0, actual=0, coverage=None, delay_median=None, delay_max=None, disabled=True,
                                     delay_note='GitHub 에서 꺼진 워크플로 — 예약 지킴률을 재지 않음', backup=bk)
        off = bool((w.get('schedule') or {}).get('disabled'))   # 2026-12-06 업그레이드 요청 U-1206-4: 예약이 있는데 GitHub 에서 꺼진 워크플로
        flags = []
        if off: flags.append('꺼짐(GitHub)')
        if streak >= 2: flags.append(f'연속 실패 {streak}번')
        elif streak == 1: flags.append('마지막 실행 실패')
        if len(done) >= 3 and (w['success_rate'] or 0) < 80: flags.append(f"성공률 {w['success_rate']}%")
        s = w.get('schedule')
        if s and s['expected'] >= 3 and (s['coverage'] or 0) < 70: flags.append(f"예약 지킴 {s['coverage']}%({s['actual']}/{s['expected']})")
        if s and (s['delay_max'] or 0) >= 60: flags.append(f"예약 지연 최대 {s['delay_max']:.0f}분")
        if w['on_main'] and w['crons'] and not rs and not off: flags.append('예약이 있는데 실행 없음')   # 꺼진 워크플로에는 붙이지 않음(U-1206-4)
        if not w['crons'] and not rs: flags.append(f'{DAYS}일 동안 실행 없음')
        if w['dur_recent_median'] and w['dur_older_median'] and w['dur_recent_median'] > 2 and w['dur_recent_median'] > 1.5 * w['dur_older_median']:
            flags.append(f"걸린 시간 늘어남({w['dur_older_median']}→{w['dur_recent_median']}분)")
        if (w['dur_p90'] or 0) >= 60: flags.append(f"오래 걸림(p90 {w['dur_p90']}분)")
        if w['reruns'] >= 2: flags.append(f"다시 돌림 {w['reruns']}번")
        if not w['system']: flags.append('분류 안 됨(ops/systems.json)')
        w['flags'] = flags
        res.append(w)
    return res


def trading_day(d):
    """거래일인가(토·일·KRX 휴장일이 아닌 날) — watchdog.py 의 trading_day() 와 같은 방식(2026-11-29 U-1129-2 로 옮겨 옴)."""
    try: hol = set(json.load(open('pkg/holidays_kr.json', encoding='utf-8')).get('holidays', []))
    except Exception: hol = set()
    return d.weekday() < 5 and d.isoformat() not in hol


def trading_hours(a, b):
    """a 부터 b 까지 시간 가운데 거래일(한국 날짜 기준 00~24시)에 든 시간만 센다 — 토·일·휴장일의 시간은 뺀다(U-1129-2)."""
    a = a.astimezone(KST); b = b.astimezone(KST); sec = 0.0; d = a.date()
    while d <= b.date():
        s = dt.datetime.combine(d, dt.time(0), KST); e = s + dt.timedelta(days=1)
        if trading_day(d): sec += max(0.0, (min(b, e) - max(a, s)).total_seconds())
        d += dt.timedelta(days=1)
    return sec / 3600


def freshness(systems):
    """2026-11-29 고침(U-1129-2): ops/systems.json 의 fresh 줄에 trading_only 가 있으면(평일에만 갱신되는 자료) 지난 시간에서 토·일·휴장일의 시간을 빼고 멈춤을 가린다.
    그 줄에는 원래 달력 시간을 age_cal_h 로 함께 적는다. trading_only 가 없는 줄은 전과 똑같다. max_h 숫자는 그대로."""
    out = []; tips = {}
    for s in systems:
        for fr in s.get('fresh', []):
            try:
                if fr.get('path'):
                    cm = gh_json(f"repos/{REPO}/commits?sha={fr['br']}&path={fr['path']}&per_page=1")
                    last = t(cm[0]['commit']['committer']['date']) if cm else None
                else:
                    if fr['br'] not in tips: tips[fr['br']] = t(gh_json(f"repos/{REPO}/branches/{fr['br']}")['commit']['commit']['committer']['date'])
                    last = tips[fr['br']]
                age = round((NOW - last).total_seconds() / 3600, 1) if last else None
                cal = None
                if fr.get('trading_only') and last: cal = age; age = round(trading_hours(last, NOW), 1)
                out.append(dict(system=s['id'], label=fr['label'], br=fr['br'], path=fr.get('path') or '(가지 끝)', last=k(last), age_h=age,
                                max_h=fr.get('max_h'), stale=bool(age is None or (fr.get('max_h') and age > fr['max_h']))))
                if cal is not None: out[-1]['age_cal_h'] = cal
            except Exception as ex:
                out.append(dict(system=s['id'], label=fr['label'], br=fr['br'], path=fr.get('path'), last=None, age_h=None, max_h=fr.get('max_h'), stale=None, error=str(ex)[:100]))
    return out


def branches():
    out = []
    try:
        for b in gh_lines(f'repos/{REPO}/branches?per_page=100', '.[] | {name, sha: .commit.sha}'):
            try:
                c = gh_json(f"repos/{REPO}/commits/{b['sha']}")
                d = t(c['commit']['committer']['date'])
                out.append(dict(name=b['name'], last=k(d), age_d=round((NOW - d).total_seconds() / 86400, 1), msg=(c['commit']['message'] or '').splitlines()[0][:80]))
            except Exception as ex:
                out.append(dict(name=b['name'], error=str(ex)[:80]))
    except Exception as ex:
        ERRS.append(f'가지 목록 실패: {str(ex)[:100]}')
    out = sorted(out, key=lambda x: x.get('age_d') or 0)
    branch_sizes(out)   # 2026-12-08 업그레이드 요청 U-1208-6
    branch_pushes(out)   # 2026-12-15 업그레이드 요청 U-1213-10
    return out


# 2026-12-08 업그레이드 요청 U-1208-6: 가지마다 최신 파일(blob) 크기 합·파일 수·truncated 를 branches[i] 에 넣고, main 은 맨 위 폴더별 합을 MAIN_DIRS 에 둔다.
# 가지가 40개를 넘으면 최근 30일에 움직인 가지만 잰다. 호출이 실패하면 그 가지만 null + ERRS 한 줄(다시 시도는 gh_json 의 U-1207-2 규칙) — 실행 전체는 계속.
MAIN_DIRS = {}


def branch_sizes(blist):
    many = len(blist) > 40
    for b in blist:
        if 'error' in b: continue
        if many and (b.get('age_d') is None or b['age_d'] > 30): continue
        try:
            tr = gh_json(f"repos/{REPO}/git/trees/{b['name']}?recursive=1")
            blobs = [x for x in tr.get('tree', []) if x.get('type') == 'blob']
            b['size_mb'] = round(sum(x.get('size') or 0 for x in blobs) / 1048576, 1)
            b['files'] = len(blobs)
            b['truncated'] = bool(tr.get('truncated'))
            if b['name'] == 'main':
                dirs = Counter()
                for x in blobs: dirs[x['path'].split('/')[0] if '/' in x['path'] else '(맨 위)'] += x.get('size') or 0
                MAIN_DIRS.update({d: round(s / 1048576, 1) for d, s in dirs.most_common(15)})
        except Exception as ex:
            b['size_mb'] = None; b['files'] = None
            ERRS.append(f"가지 크기 실패 {b['name']}: {str(ex)[:80]}")


# 2026-12-15 업그레이드 요청 U-1213-10: 커밋이 하나뿐인 가지(덮어쓰기 가지 — commits?sha=<가지>&per_page=2 의 길이가 1)에 한해
# 지난 하루 올림(activity_type 이 force_push·push) 횟수를 branches[i].pushes_24h 로 넣는다(읽기 전용, Link 머리 next 로 최대 5쪽).
# 호출이 실패하면 그 칸만 null + ERRS 한 줄(다시 시도는 _gh_run 의 U-1207-2 규칙) — 실행 전체는 계속.
def _activity_page(path):
    r = _gh_run(['gh', 'api', '-i', path], 90)
    raw = r.stdout.replace('\r\n', '\n')
    head, _, body = raw.partition('\n\n')
    nxt = None
    for line in head.splitlines():
        if line.lower().startswith('link:'):
            for part in line.split(':', 1)[1].split(','):
                if 'rel="next"' in part:
                    nxt = part.split('<', 1)[1].split('>', 1)[0].replace('https://api.github.com/', '')
                    if 'per_page=' not in nxt: nxt += '&per_page=100'
    return json.loads(body), nxt


def branch_pushes(blist):
    for b in blist:
        if 'error' in b: continue
        try:
            if len(gh_json(f"repos/{REPO}/commits?sha={b['name']}&per_page=2")) != 1: continue
            path, n = f"repos/{REPO}/activity?ref=refs/heads/{b['name']}&time_period=day&per_page=100", 0
            for _ in range(5):
                rows, path = _activity_page(path)
                n += sum(1 for x in rows if x.get('activity_type') in ('force_push', 'push'))
                if not path: break
            b['pushes_24h'] = n
        except Exception as ex:
            b['pushes_24h'] = None
            ERRS.append(f"가지 올림 횟수 실패 {b['name']}: {str(ex)[:80]}")


def repo_files():
    big = []; dirs = Counter()
    for root, ds, fs in os.walk('.'):
        if '/.git' in root or root.startswith('./.git'): continue
        for fn in fs:
            p = os.path.join(root, fn)[2:]
            try: sz = os.path.getsize(p)
            except OSError: continue
            big.append((sz, p)); dirs[p.split('/')[0] if '/' in p else '(맨 위)'] += sz
    big.sort(reverse=True)
    # 2026-12-06 업그레이드 요청 U-1206-8: 고정 7쪽 목록 → docs/ 아래 모든 .html(새 웹판이 생겨도 자동으로 잼), 큰 순
    pages = dict(sorted(((p, os.path.getsize(p)) for p in glob.glob('docs/**/*.html', recursive=True)), key=lambda x: -x[1]))
    return dict(largest=[dict(path=p, kb=round(s / 1024)) for s, p in big[:15]],
                dirs_mb={d: round(s / 1048576, 1) for d, s in dirs.most_common(12)},
                total_mb=round(sum(dirs.values()) / 1048576, 1),
                pages_kb={p: round(s / 1024, 1) for p, s in pages.items()},
                over_50mb=[p for s, p in big if s > 50 * 1048576])


# 2026-12-06 업그레이드 요청 U-1206-8: 감시(watchdog.py)·README 에서 빠진 워크플로를 자동으로 센다(찾기만 함 — 고치지 않음).
# unwatched: 예약·push·workflow_run 으로 스스로 도는데 watchdog.py 에 wf='<파일명>' 이 없는 것(workflow_dispatch 만 있는 손 실행 전용은 뺌,
#            ops/systems.json 의 no_watch 에 까닭과 함께 적힌 것도 뺌). readme_missing: SYSTEM.md(시스템 설명서 — 2026-12-13 README.md 에서 옮김)에 워크플로 name 이 없는 것.
def coverage(main_files, no_watch):
    try: wd = open('watchdog.py', encoding='utf-8').read()
    except Exception as ex: wd = ''; ERRS.append(f'watchdog.py 읽기 실패: {str(ex)[:80]}')
    rd = ''
    for doc in ('SYSTEM.md', 'README.md'):  # 2026-12-13: 설명서가 SYSTEM.md 로 옮겨짐(README.md 는 짧은 안내만)
        try: rd = open(doc, encoding='utf-8').read(); break
        except Exception as ex: ERRS.append(f'{doc} 읽기 실패: {str(ex)[:80]}')
    unwatched, readme_missing = [], []
    for p, v in sorted(main_files.items()):
        fn = os.path.basename(p)
        auto = any(x in ('schedule', 'push', 'workflow_run') for x in v.get('triggers', []))
        if auto and fn not in no_watch and f"wf='{fn}'" not in wd and f'wf="{fn}"' not in wd: unwatched.append(fn)
        if v.get('name') and v['name'] not in rd: readme_missing.append(v['name'])
    return dict(unwatched=unwatched, readme_missing=readme_missing, no_watch=sorted(no_watch))


def ops_state():
    o = {}
    try: o['repair_open'] = json.load(open('state/repair_request.json', encoding='utf-8')).get('open', [])
    except Exception: o['repair_open'] = None
    try:
        heads = re.findall(r'^## (\d{4}-\d{2}-\d{2})', open('state/repair_log.md', encoding='utf-8').read(), re.M)
        o['repair_log_in_window'] = sum(1 for h in heads if h >= SINCE.astimezone(KST).strftime('%Y-%m-%d'))
        o['repair_log_total'] = len(heads)
    except Exception: pass
    try:
        q = json.load(open('ops/upgrade_queue.json', encoding='utf-8')).get('items', [])
        o['upgrade_queue'] = dict(Counter(i.get('status') for i in q))
    except Exception: o['upgrade_queue'] = None
    try:
        ct = json.load(open('ops/out/claude_tasks.json', encoding='utf-8'))
        tasks = ct.get('tasks', [])
        o['claude_tasks'] = dict(at=ct.get('at'), total=len(tasks), enabled=sum(1 for x in tasks if x.get('enabled')),
                                 failed_recent=[x.get('name') for x in tasks if x.get('enabled') and 'FAILED' in str(x.get('last_status', ''))])
    except Exception: o['claude_tasks'] = None
    return o


def main():
    sysjson = json.load(open('ops/systems.json', encoding='utf-8'))
    systems = sysjson['systems']
    no_watch = sysjson.get('no_watch', {})   # 2026-12-06 업그레이드 요청 U-1206-8
    sysmap = {w: s['id'] for s in systems for w in s.get('workflows', [])}
    files = load_workflow_files()
    try:
        runs = fetch_runs(SINCE, NOW)      # 하루 단위로 나눠 받는다(1,000개 한도 — U-1128-1)
    except Exception as ex:
        # 2026-12-07 업그레이드 요청 U-1207-2: 다시 시도 뒤에도 실패하면 결과 파일을 쓰지 않고(앞 자료 유지) 실패로 끝냄
        print(f'실행 목록 실패 — 결과 파일을 쓰지 않음: {str(ex)[:150]}', flush=True); sys.exit(1)
    tmo = mark_timed_out(runs)   # 2026-12-20 업그레이드 요청 U-1220-5: 시간 제한에 끊긴 취소 실행 → timed_out(실패)
    # 기본 가지 파일에 없고 기간 안 실행도 없는 워크플로(다른 가지에만 있는 것 포함)도 목록에 넣는다
    api = {}
    try:
        for w in gh_lines(f'repos/{REPO}/actions/workflows?per_page=100', '.workflows[] | {name, path, state, created_at}'):
            api[w['path']] = w
            if w['path'] not in files and not any(r['path'] == w['path'] for r in runs):
                files.setdefault(w['path'], dict(name=w['name'], crons=[], triggers=['(기본 가지에 파일 없음)'], off_main=True))
    except Exception as ex:
        ERRS.append(f'워크플로 목록 실패: {str(ex)[:100]}')
    main_files = {p: v for p, v in files.items() if not v.get('off_main')}
    wf = analyze_runs(runs, main_files, sysmap, api)
    for p, v in files.items():
        if v.get('off_main') and not any(x['path'] == p for x in wf):
            wf.append(dict(name=v['name'], path=p, on_main=False, triggers=v['triggers'], crons=[], system=sysmap.get(v['name']), runs=0, by_result={}, completed=0, success=0,
                           success_rate=None, fail_streak=0, reruns=0, events={}, last=None, last_success=None, last_failure=None, dur_median=None, dur_p90=None, dur_total=0,
                           dur_recent_median=None, dur_older_median=None, branches={},
                           flags=[f'{DAYS}일 동안 실행 없음', '기본 가지에 파일 없음'] + ([] if sysmap.get(v['name']) else ['분류 안 됨(ops/systems.json)'])))
    fresh = freshness(systems)
    sys_sum = []
    for s in systems + [dict(id=None, label='분류 안 됨')]:
        ws = [w for w in wf if w['system'] == s['id']]
        if s['id'] is None and not ws: continue
        comp = sum(w['completed'] for w in ws); succ = sum(w['success'] for w in ws)
        sys_sum.append(dict(id=s['id'] or 'unmapped', label=s['label'], workflows=len(ws), runs=sum(w['runs'] for w in ws), completed=comp, success=succ,
                            success_rate=pct(succ, comp), failures=sum(sum(v for c, v in w['by_result'].items() if c in BAD) for w in ws),
                            run_minutes=round(sum(w['dur_total'] for w in ws), 1), flagged=[w['name'] for w in ws if w['flags']],
                            stale=[f['label'] for f in fresh if f['system'] == s['id'] and f.get('stale')]))
    comp = sum(w['completed'] for w in wf); succ = sum(w['success'] for w in wf)
    cov = coverage(main_files, no_watch)   # 2026-12-06 업그레이드 요청 U-1206-8
    out = dict(generated_at=k(NOW), days=DAYS, since=k(SINCE), repo=REPO,
               summary=dict(workflows=len(wf), active=sum(1 for w in wf if w['runs']), runs=len(runs), runs_first=k(min((t(r['created_at']) for r in runs), default=None)), completed=comp, success=succ, success_rate=pct(succ, comp),
                            failures=sum(1 for r in runs if r['conclusion'] in BAD),
                            timed_out=sum(1 for r in runs if r['conclusion'] == 'timed_out'), timed_out_check=tmo,   # 2026-12-20 U-1220-5: 시간 제한에 끊긴 실행 수(실패에 포함)
                            run_minutes=round(sum(w['dur_total'] for w in wf), 1),
                            flagged_workflows=sum(1 for w in wf if w['flags']), stale_data=sum(1 for f in fresh if f.get('stale')),
                            unwatched=len(cov['unwatched']), readme_missing=len(cov['readme_missing']),
                            handed=sum(w.get('handed') or 0 for w in wf if w['name'] != 'netmove-test')),   # 2026-12-24 U-1224-6: 한국투자에 못 붙는 러너에서 새 러너로 넘긴 수(시험 작업 빼고)
               systems=sys_sum, workflows=sorted(wf, key=lambda w: (-len(w['flags']), -(w['runs'] or 0))), freshness=fresh,
               branches=branches(), main_dirs=MAIN_DIRS, repo_files=repo_files(), coverage=cov, ops=ops_state(), errors=ERRS)   # main_dirs: 2026-12-08 U-1208-6
    try: out['repo_size_mb'] = round(gh_json(f'repos/{REPO}').get('size', 0) / 1024, 1)
    except Exception as ex: ERRS.append(f'저장소 정보 실패: {str(ex)[:80]}')
    os.makedirs('ops/out', exist_ok=True); os.makedirs('docs/ops/data', exist_ok=True)
    for p in (f'ops/out/audit_{DAYS}d.json', f'docs/ops/data/audit_{DAYS}d.json'):
        json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    S = out['summary']
    print(f"운영 점검 {DAYS}일: 워크플로 {S['workflows']}개(돈 것 {S['active']}) · 실행 {S['runs']} · 성공률 {S['success_rate']}% · 실패 {S['failures']} · "
          f"표시된 워크플로 {S['flagged_workflows']} · 멈춘 자료 {S['stale_data']} · 오류 {len(ERRS)}")
    for e in ERRS: print('  !', e)
    return 0


if __name__ == '__main__':
    sys.exit(main())

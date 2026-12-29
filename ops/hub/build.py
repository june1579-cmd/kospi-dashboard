# -*- coding: utf-8 -*-
"""총괄 웹판(docs/ops/) 자료 만들기 — 2026-12-09 사용자 요청
"총괄 웹판에 워크플로·에이전트·도구 각각 하는 일과 예약 시간, 실시간 업무 상황을 볼 수 있게".

두 가지를 만든다(표준 라이브러리만 씀, 비밀값 없음 — GitHub 가 준 실행 토큰만):
  hub.json  목록 — 워크플로(하는 일·예약 시각·실행 계기·쓰는 도구·7일 성적), Claude 예약 작업, 에이전트, 도구, 자료 흐름도
            → main 의 docs/ops/data/hub.json (내용이 바뀔 때만 커밋 — 웹판 배포를 늘리지 않음)
  live.json 실시간 요약 — 에이전트 진행 표시(ops/live/*.json · lab-data 의 state/live.json·done.json),
            업그레이드 대기열·수리 요청·수리 기록, 지난 26시간 실행, 최근 커밋
            → hub-data 가지(한 커밋으로 덮어씀). 총괄 실시간 창구(ops/hub/worker)가 읽어 웹판에 전달한다.

쓰는 법:  python3 ops/hub/build.py --out <폴더> [--no-api]
손으로 쓴 설명은 ops/hub/catalog.json. 없는 워크플로는 파일 머리글을 대신 쓴다.
"""
import datetime as dt
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(KST)
REPO = os.environ.get('GITHUB_REPOSITORY', 'june1579-cmd/kospi-dashboard')
TOKEN = os.environ.get('GITHUB_TOKEN') or os.environ.get('GH_TOKEN') or ''
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOW = '일월화수목금토'
SECRET_TOOL = [('KRX_ID', 'krx'), ('KRX_PW', 'krx'), ('KRX_API_KEY', 'krxapi'), ('KIS_REAL_APP_KEY', 'kis'), ('KIS_MOCK_APP_KEY', 'kis'),
               ('KAKAO_', 'kakao'), ('CLOUDFLARE_', 'cloudflare'), ('CF_GH_DISPATCH_TOKEN', 'cloudflare'), ('WAKE_GITHUB_TOKEN', 'cloudflare'),
               ('TWELVEDATA', 'open'), ('TAVILY', 'open'), ('DART', 'open')]
QUEUE_LIVE = ('open', 'needs_approval', 'approved', 'in_progress', 'on_hold')   # on_hold = 사용자가 멈춰 둔 것(2026-12-24 U-1224-10) — 오래돼도 늘 싣는다
API_CALLS = [0]


def rd(path, default=None):
    p = os.path.join(ROOT, path)
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f) if path.endswith('.json') else f.read()
    except Exception:
        return default


def kst(ms_or_iso):
    if ms_or_iso is None:
        return None
    if isinstance(ms_or_iso, (int, float)):
        return dt.datetime.fromtimestamp(ms_or_iso / 1000, KST).strftime('%Y-%m-%d %H:%M')
    try:
        return dt.datetime.fromisoformat(ms_or_iso.replace('Z', '+00:00')).astimezone(KST).strftime('%Y-%m-%d %H:%M')
    except Exception:
        return None


def ms(iso):
    try:
        return int(dt.datetime.fromisoformat(iso.replace('Z', '+00:00')).timestamp() * 1000)
    except Exception:
        return None


def cut(s, n):
    s = re.sub(r'\s+', ' ', str(s or '')).strip()
    return s if len(s) <= n else s[:n - 1] + '…'


# ───────────── cron → 사람이 읽는 한국 시각 ─────────────
def _field(spec, lo, hi):
    out = set()
    for part in spec.split(','):
        step = 1
        if '/' in part:
            part, s = part.split('/')
            step = int(s)
        if part == '*':
            a, b = lo, hi
        elif '-' in part:
            a, b = (int(x) for x in part.split('-'))
        else:
            a = b = int(part)
        if b == 7 and hi == 6:
            out.add(0)
            b = 6
        out.update(v for v in range(a, b + 1) if (v - a) % step == 0)
    return out


def cron_week(expr, tz_off_min):
    """5칸 cron(시각대 tz_off_min 기준)을 한국 시각 한 주로 펼친다 → {(요일0=일, 분)}. 날짜·달이 정해진 식은 None."""
    f = expr.split()
    if len(f) != 5:
        return None
    mi, ho, dom, mon, dow = f
    if dom != '*' or mon != '*':
        return None
    M, H, W = _field(mi, 0, 59), _field(ho, 0, 23), _field(dow, 0, 6)
    out = set()
    shift = 540 - tz_off_min            # 한국 시각으로 옮기는 분
    for w in W:
        for h in H:
            for m in M:
                t = w * 1440 + h * 60 + m + shift
                t %= 7 * 1440
                out.add((t // 1440, t % 1440))
    return out


def task_tz(raw, next_kst):
    """Claude 예약 목록의 cron 이 어느 시각대로 적혔는지(UTC 에서 몇 분). 접두어 CRON_TZ=Asia/Seoul 이 있으면 540.
    접두어를 빼고 적은 목록이면(2026-12-24 아침 29줄이 그래서 화면이 9시간 어긋남 — U-1224-8) '다음 실행'(한국 시각)과 견준다:
    한국 시각으로 읽은 예약 칸 바로 뒤 10분 안에 다음 실행이 있으면(예약은 몇 분 늦게 잡히기도 함) 한국 시각이고, 아니면 전처럼 UTC 로 읽는다."""
    if 'CRON_TZ=Asia/Seoul' in raw:
        return 540
    try:
        n = dt.datetime.strptime(str(next_kst)[:16], '%Y-%m-%d %H:%M')
        slots = cron_week(raw.strip(), 540) or set()
    except Exception:
        return 0
    at = ((n.weekday() + 1) % 7) * 1440 + n.hour * 60 + n.minute
    return 540 if any((at - d * 1440 - m) % (7 * 1440) <= 10 for d, m in slots) else 0


def dayset_label(ds):
    ds = tuple(sorted(ds))
    named = {(0, 1, 2, 3, 4, 5, 6): '매일', (1, 2, 3, 4, 5): '평일', (0, 6): '주말', (2, 3, 4, 5, 6): '화~토', (1, 2, 3, 4, 5, 6): '월~토', (0, 1, 2, 3, 4): '일~목'}
    if ds in named:
        return named[ds]
    return '·'.join(DOW[d] for d in ds)


def hm(m):
    return '%02d:%02d' % (m // 60, m % 60)


def human_sched(crons, tz_off_min=0):
    """여러 cron → ['평일 08:23 · 09:23 …', '매시 37분', '12/07 21:47(한 번)']"""
    week, special = set(), []
    for c in crons:
        w = cron_week(c, tz_off_min)
        if w is None:
            f = c.split()
            try:
                mi, ho, dom, mon = int(f[0]), int(f[1]), f[2], f[3]
                base = dt.datetime(NOW.year, int(mon) if mon != '*' else NOW.month, int(dom) if dom != '*' else 1, ho, mi,
                                   tzinfo=dt.timezone(dt.timedelta(minutes=tz_off_min))).astimezone(KST)
                special.append(('%d/%d %s' % (base.month, base.day, base.strftime('%H:%M'))) + ('(해마다)' if mon != '*' else '(달마다)'))
            except Exception:
                special.append(c)
            continue
        week |= w
    out = []
    if week:
        by_min = {}
        for d, m in week:
            by_min.setdefault(m, set()).add(d)
        groups = {}
        for m, ds in by_min.items():
            groups.setdefault(tuple(sorted(ds)), []).append(m)
        for ds, mins in sorted(groups.items(), key=lambda kv: (-len(kv[0]), min(kv[1]))):
            mins.sort()
            hours = {m // 60 for m in mins}
            mm = sorted({m % 60 for m in mins})
            if len(hours) >= 20 and len(mins) == len(hours) * len(mm):
                txt = ('매시 %s분' % '·'.join(str(x) for x in mm)) if len(mm) <= 3 else ('%d분마다' % (60 // len(mm)))
            elif len(mins) > 10:
                txt = ' · '.join(hm(m) for m in mins[:8]) + ' 외 %d칸' % (len(mins) - 8)
            else:
                txt = ' · '.join(hm(m) for m in mins)
            lab = dayset_label(ds)
            out.append(txt if (lab == '매일' and (txt.startswith('매시') or txt.endswith('분마다'))) else lab + ' ' + txt)
    return out + special


# ───────────── 워크플로 파일 읽기(표준 라이브러리만) ─────────────
def parse_workflow(path):
    src = open(path, encoding='utf-8').read()
    lines = src.splitlines()
    head = []
    for ln in lines:
        if ln.startswith('#'):
            head.append(ln[1:].strip())
        elif head or ln.strip():
            break
    name = None
    for ln in lines:
        m = re.match(r'^name:\s*(.+?)\s*$', ln)
        if m:
            name = m.group(1).strip('\'"')
            break
    crons = []
    for ln in lines:
        m = re.match(r'^\s*-?\s*cron:\s*[\'"]([^\'"]+)[\'"]', ln)
        if m:
            crons.append(m.group(1).strip())
    # on: 칸
    trig, after, paths, dispatch, push = [], [], [], False, False
    i0 = None
    for i, ln in enumerate(lines):
        if re.match(r'^(on|"on"|\'on\'):\s*(#.*)?$', ln):
            i0 = i
            break
        m = re.match(r'^(on|"on"|\'on\'):\s*\[(.*)\]', ln)
        if m:
            trig = [x.strip() for x in m.group(2).split(',')]
            break
    if i0 is not None:
        cur = sub = None
        for ln in lines[i0 + 1:]:
            if ln and not ln.startswith((' ', '\t', '#')):
                break
            s = ln.strip()
            if not s or s.startswith('#'):
                continue
            ind = len(ln) - len(ln.lstrip(' '))
            m = re.match(r'([\w-]+):\s*(.*)$', s)
            if ind == 2 and m:
                cur, sub = m.group(1), None
                trig.append(cur)
                continue
            if ind == 4 and m:
                sub = m.group(1)
                mm = re.match(r'\[(.*)\]', m.group(2).split(' #')[0].strip())
                if mm:
                    vals = [x.strip().strip('\'"') for x in mm.group(1).split(',') if x.strip()]
                    if cur == 'workflow_run' and sub == 'workflows':
                        after += vals
                    if cur == 'push' and sub == 'paths':
                        paths += vals
                continue
            if s.startswith('- '):
                v = s[2:].split(' #')[0].strip().strip('\'"')
                if cur == 'workflow_run' and sub == 'workflows':
                    after.append(v)
                if cur == 'push' and sub == 'paths':
                    paths.append(v)
    dispatch = 'workflow_dispatch' in trig
    push = 'push' in trig
    m = re.search(r'^concurrency:\s*\n\s+group:\s*(.+)$', src, re.M) or re.search(r'^concurrency:\s*(\S.+)$', src, re.M) \
        or re.search(r'\n\s+concurrency:\s*\n\s+group:\s*(.+)', src)
    conc = cut(m.group(1).split(' #')[0].strip().strip('\'"'), 60) if m else None
    secrets = sorted(set(re.findall(r'secrets\.([A-Z_][A-Z0-9_]*)', src)))
    tools = []
    for s in secrets:
        for pre, t in SECRET_TOOL:
            if s.startswith(pre) and t not in tools:
                tools.append(t)
    return dict(file=os.path.basename(path), name=name or os.path.basename(path)[:-4], header=cut(' '.join(head), 700),
                crons=crons, trig=[t for t in trig if t not in ('schedule',)], after=after, paths=paths[:6], dispatch=dispatch,
                push=push, conc=conc, tools=tools)


def first_sentence(text):
    t = re.sub(r'\(20\d\d-\d\d-\d\d[^)]*\)', '', text or '').strip()
    t = re.split(r' · |\. ', t, maxsplit=1)[0]
    return cut(t, 120)


# ───────────── 목록(hub.json) ─────────────
def build_catalog():
    cat = rd('ops/hub/catalog.json', {})
    systems = rd('ops/systems.json', {}) or {}
    audit = rd('docs/ops/data/audit_7d.json', None) or rd('ops/out/audit_7d.json', {}) or {}
    tasks = rd('docs/ops/data/claude_tasks.json', None) or rd('ops/out/claude_tasks.json', {}) or {}
    wake_t = rd('ops/wake/targets.json', {}) or {}
    wake_a = rd('ops/wake/active.json', {}) or {}
    sys_of, sys_list = {}, []
    for s in systems.get('systems', []):
        sys_list.append(dict(id=s['id'], t=s.get('label'), wf=s.get('workflows', [])))
        for w in s.get('workflows', []):
            sys_of[w] = (s['id'], s.get('label'))
    no_watch = systems.get('no_watch', {})
    aw = {w.get('name'): w for w in audit.get('workflows', [])}
    wake_set = set(wake_t.get('targets', []) or wake_a.get('workflows', []))
    wstate = {}
    for pg in (1, 2, 3):                                  # 켜짐·꺼짐(GitHub 화면에서 끈 것) — 다른 가지 것까지 100개가 넘음
        j = api('/actions/workflows?per_page=100&page=%d' % pg) or {}
        for x in j.get('workflows', []):
            if (x.get('path') or '').startswith('.github/workflows/'):
                wstate[os.path.basename(x['path'])] = x.get('state')
        if len(j.get('workflows', [])) < 100:
            break
    wfs = []
    for p in sorted(glob.glob(os.path.join(ROOT, '.github/workflows/*.y*ml'))):
        w = parse_workflow(p)
        c = (cat.get('wf') or {}).get(w['file'], {})
        a = aw.get(w['name']) or {}
        sid, slabel = sys_of.get(w['name'], ('', '분류 안 됨'))
        sch = a.get('schedule') or {}
        wfs.append(dict(
            file=w['file'], name=w['name'], sys=sid, sysT=slabel, state=wstate.get(w['file']),
            do=c.get('do') or first_sentence(w['header']), described=bool(c.get('do')), kind=c.get('kind') or ('test' if not w['crons'] and not w['push'] and not w['after'] else 'calc'),
            header=w['header'], crons=w['crons'], sched=human_sched(w['crons']), trig=w['trig'], after=w['after'], paths=w['paths'],
            dispatch=w['dispatch'], push=w['push'], conc=w['conc'], tools=w['tools'], wake=w['file'] in wake_set,
            clock=w['file'] in ('intraday-flow.yml', 'reach.yml', 'reach-bars.yml', 'reach-night.yml'),
            nowatch=no_watch.get(w['file']),
            st7=dict(runs=a.get('runs'), ok=a.get('success'), rate=a.get('success_rate'), dur=a.get('dur_median'), p90=a.get('dur_p90'),
                     cov=sch.get('coverage'), delay=sch.get('delay_median'), last=(a.get('last') or {}).get('at'),
                     lastRes=(a.get('last') or {}).get('result'), flags=a.get('flags', [])[:6]) if a else None))
    # Claude 예약 작업
    agents = cat.get('agents', [])
    ctasks = []
    for t in tasks.get('tasks', []):
        nm = t.get('name') or ''
        once = '한 번' in nm or not t.get('cron')
        fb = '대체 실행' in nm
        ag = None
        for a in agents:
            if any(pat in nm for pat in a.get('tasks', [])):
                ag = a['id']
                break
        cron = (t.get('cron') or '').replace('CRON_TZ=Asia/Seoul', '').strip()
        tz = task_tz(t.get('cron') or '', t.get('next_run_kst')) if cron else 0
        ls = str(t.get('last_status') or '')
        st = 'ok' if 'SUCCEEDED' in ls else 'fail' if ('FAILED' in ls or 'FAIL' in ls) else 'run' if ('RUNNING' in ls or 'PENDING' in ls) else 'none'
        ctasks.append(dict(name=nm, on=bool(t.get('enabled')), model=(t.get('model') or '').replace('claude-', '').replace('-5-6', ' 5.6').replace('-5-5', ' 5.5').replace('-5-2', ' 5.2').replace('opus', 'Opus').replace('fable', 'Fable').replace('sonnet', 'Sonnet'),
                           cron=cron, tz=tz, sched=human_sched([cron], tz) if cron else [], next=t.get('next_run_kst'), st=st,
                           stT=cut(ls.replace('ROUTINE_RUN_STATUS_', ''), 70), why=cut(t.get('failure_reason'), 80), fired=t.get('fired_kst'),
                           fin=t.get('finished_kst'), min=t.get('minutes'), agent=ag, once=once, fb=fb))
    # 에이전트에 지시 문서 첫 줄 붙이기
    for a in agents:
        if a.get('doc'):
            txt = rd(a['doc'], '') or ''
            a['docT'] = cut(txt.splitlines()[0].lstrip('# ') if txt else '', 120)
    # 도구 — 정시 시계 일정·깨우기 상태
    tools = cat.get('tools', [])
    toml = rd('cfclock/wrangler.toml', '') or ''
    cf_crons = re.findall(r'"([^"]+)"', (re.search(r'crons\s*=\s*\[(.*?)\]', toml, re.S) or [None, ''])[1] if re.search(r'crons\s*=\s*\[(.*?)\]', toml, re.S) else '')
    for t in tools:
        if t['id'] == 'wake':
            t['info'] = dict(active=wake_a.get('active'), entries=wake_a.get('entries'), since=wake_a.get('since'), n=len(wake_a.get('workflows', [])))
        if t['id'] == 'cfclock':
            t['info'] = dict(crons=cf_crons)
    out = dict(v=1, gen=NOW.strftime('%Y-%m-%d %H:%M'), repo=REPO, kinds=cat.get('kinds', {}), wf=wfs, claude=dict(at=tasks.get('at'), tasks=ctasks),
               agents=agents, tools=tools, flow=cat.get('flow', {}), relay=cat.get('relay_channels', []), systems=sys_list,
               audit=dict(at=audit.get('generated_at'), summary=audit.get('summary')))
    body = json.dumps({k: v for k, v in out.items() if k != 'gen'}, ensure_ascii=False, sort_keys=True)
    out['cv'] = hashlib.sha1(body.encode('utf-8')).hexdigest()[:12]
    return out


# ───────────── 실시간 요약(live.json) ─────────────
def api(path):
    if not TOKEN:
        return None
    req = urllib.request.Request('https://api.github.com/repos/' + REPO + path,
                                 headers={'Authorization': 'Bearer ' + TOKEN, 'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'ops-hub'})
    try:
        API_CALLS[0] += 1
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode('utf-8'))
    except Exception as e:
        print('API 실패', path, e, file=sys.stderr)
        return None


CC = {'success': 's', 'failure': 'f', 'cancelled': 'x', 'skipped': 'k', 'timed_out': 't', 'neutral': 'n', 'action_required': 'a', 'startup_failure': 'u', 'stale': 'x'}
EV = {'schedule': 'S', 'workflow_dispatch': 'D', 'push': 'P', 'workflow_run': 'R', 'dynamic': 'Y'}


def run_row(r):
    """실행 하나 → [번호, 파일, 상태(q 대기·r 도는 중·완료면 결과 글자), 계기, 시작(초), 걸린 초, 깨우기 1/0, 시도]"""
    st = r.get('status')
    code = CC.get(r.get('conclusion'), 'n') if st == 'completed' else ('r' if st == 'in_progress' else 'q')
    a, b = ms(r.get('run_started_at') or r.get('created_at')), ms(r.get('updated_at'))
    f = (r.get('path') or '').split('/')[-1].split('@')[0] or (r.get('name') or '')
    return [r.get('id'), f, code, EV.get(r.get('event'), (r.get('event') or '?')[:1].upper()), (a or 0) // 1000,
            ((b - a) // 1000) if (st == 'completed' and a and b) else None, 1 if '깨우기' in (r.get('name') or '') else 0, r.get('run_attempt') or 1]


def runs_since(hours=26):
    since = NOW - dt.timedelta(hours=hours)
    out, page, seen = [], 1, set()
    while page <= 12:
        j = api('/actions/runs?per_page=100&page=%d&created=%%3E%s' % (page, since.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')))
        if not j:
            break
        rs = j.get('workflow_runs', [])
        for r in rs:
            if r.get('id') not in seen:
                seen.add(r.get('id'))
                out.append(run_row(r))
        if len(rs) < 100:
            break
        page += 1
    return out


def git_show(ref_path):
    try:
        return subprocess.run(['git', '-C', ROOT, 'show', ref_path], capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return ''


def build_live(use_api=True):
    lv = {}
    for p in sorted(glob.glob(os.path.join(ROOT, 'ops/live/*.json'))):
        try:
            j = json.load(open(p, encoding='utf-8'))
            lv[os.path.basename(p)[:-5]] = {k: cut(v, 160) if isinstance(v, str) else v for k, v in j.items()}
        except Exception:
            pass
    lab = {}
    for f in ('live', 'done', 'self'):                    # self = 연구소 자기 성적표 한 줄(2026-12-10)
        t = git_show('origin/lab-data:state/%s.json' % f)
        try:
            lab[f] = json.loads(t) if t.strip() else None
        except Exception:
            lab[f] = None
    if lab.get('live') or lab.get('done'):
        lv['lab'] = dict(lab.get('live') or {}, done=lab.get('done'), self=lab.get('self'))
    q = rd('ops/upgrade_queue.json', {}) or {}
    items = q.get('items', [])
    counts = {}
    for it in items:
        counts[it.get('status')] = counts.get(it.get('status'), 0) + 1
    edge = (NOW - dt.timedelta(hours=72)).strftime('%Y-%m-%d %H:%M')
    qitems = []
    for it in items:
        st = it.get('status')
        upd = it.get('updated') or it.get('created') or ''
        if st in QUEUE_LIVE or upd >= edge:
            qitems.append(dict(id=it.get('id'), st=st, risk=it.get('risk'), sys=it.get('system'), kind=it.get('kind'), t=cut(it.get('title'), 150),
                               created=it.get('created'), upd=upd, by=cut(it.get('by'), 40), dby=cut(it.get('done_by'), 40) or None, res=cut(it.get('result'), 180),
                               do=cut(it.get('do'), 220) if st in QUEUE_LIVE else None))
    rq = rd('state/repair_request.json', {}) or {}
    ropen = [dict(key=x.get('key'), t=cut(x.get('label'), 90), since=x.get('since')) for x in rq.get('open', [])]
    log = rd('state/repair_log.md', '') or ''
    rlog = []
    for m in re.finditer(r'^## (\d{4}-\d\d-\d\d \d\d:\d\d)(?:~\d\d:\d\d)? KST · (.+)$', log, re.M):
        seg = log[m.end():m.end() + 1600]
        first = re.search(r'^- \*\*([^*]+)\*\*:?\s*(.+)$', seg, re.M)
        rlog.append(dict(at=m.group(1), t=cut(m.group(2), 140), line=cut((first.group(1) + ': ' + first.group(2)) if first else '', 170)))
        if len(rlog) >= 6:
            break
    lat = rd('docs/ops/data/latest.json', {}) or {}
    ks = rd('state/kakao_sent.json', {}) or {}
    wake_a = rd('ops/wake/active.json', {}) or {}
    # 2026-12-26 사용자 승인 U-1224-27: 진화 장치(ops/evolve)가 찾은 조용한 고장과 찾는·고치는 시간을 총괄 웹판에 보임. 파일이 없으면 칸을 싣지 않는다
    ev = None
    fd, ms_, sc, rf = (rd('ops/evolve/out/found.json', None), rd('ops/evolve/out/measure.json', None), rd('ops/evolve/out/score.json', None), rd('state/repair_fire.json', None))
    if isinstance(fd, dict):
        ev = dict(at=fd.get('at'), rules=fd.get('rules'),
                  items=[dict(id=x.get('id'), rule=x.get('rule'), say=cut(x.get('say'), 220), since=x.get('since'), known=x.get('known'), wait=x.get('wait'), reopen=cut(x.get('reopen'), 80) or None) for x in (fd.get('items') or [])[:30]])
        # 2026-12-28 사용자 승인 U-1228-4: 매주 고장을 심어 몇 % 를 잡는지(ops/evolve/out/plant.json)
        pl = rd('ops/evolve/out/plant.json', None)
        if isinstance(pl, dict) and pl.get('n'):
            pv = [h for h in pl.get('history') or [] if h.get('at') != pl.get('at')][-1:]
            ev['plant'] = dict({k: pl.get(k) for k in ('at', 'n', 'caught', 'by_rules', 'files', 'style')}, moved=[f"{m.get('k')} {m.get('from')} → {m.get('to')}" for m in pl.get('moved') or []], prev=dict(at=pv[0].get('at'), n=pv[0].get('n'), caught=pv[0].get('caught')) if pv else None)
        if isinstance(ms_, dict):
            d, fx = ms_.get('detect_h') or {}, ms_.get('fix_h') or {}
            ev['m'] = dict(at=ms_.get('at'), n=ms_.get('incidents'), med=d.get('median'), over=d.get('over_24h'), cnt=d.get('n'), lo=(fx.get('낮음') or {}).get('median'), hi=(fx.get('높음') or {}).get('median'), again=ms_.get('again'))
        if isinstance(sc, dict) and isinstance(sc.get('score'), dict):
            s = sc['score']; ev['score'] = dict(at=sc.get('at'), inc=s.get('사건'), brk=s.get('망가뜨리기'), fal=s.get('정상 판에서 거짓'))
        if isinstance(rf, dict): ev['fire'] = sorted(rf.get('log') or [])[-3:]
    out = dict(v=1, gen=NOW.strftime('%Y-%m-%d %H:%M'), gen_ts=int(NOW.timestamp() * 1000), agents=lv,
               queue=dict(counts=counts, items=qitems), repair=dict(open=ropen, log=rlog),
               upgrade=dict(at=lat.get('at'), mode=lat.get('mode'), model=lat.get('model'), headline=cut(lat.get('headline'), 300), counts=lat.get('counts'), next=lat.get('next')),
               kakao=dict(last=max(ks.values()) if ks else None), wake=dict(active=wake_a.get('active'), since=wake_a.get('since'), entries=wake_a.get('entries')))
    if use_api and TOKEN:
        cm = api('/commits?sha=main&per_page=40') or []
        out['commits'] = [[c['sha'][:7], kst((c.get('commit', {}).get('committer') or {}).get('date')), cut((c.get('commit', {}).get('message') or '').splitlines()[0], 110),
                           (c.get('commit', {}).get('author') or {}).get('name')] for c in cm]
    if ev: out['evolve'] = ev
    out['api_calls'] = API_CALLS[0]
    return out


def main():
    a = sys.argv[1:]
    od = a[a.index('--out') + 1] if '--out' in a else os.path.join(ROOT, 'out', 'hub')
    os.makedirs(od, exist_ok=True)
    cat = build_catalog()
    use_api = '--no-api' not in a
    live = build_live(use_api=use_api)
    live['cv'] = cat['cv']
    runs = dict(v=1, gen=live['gen'], gen_ts=live['gen_ts'], hours=26, cols=['id', 'file', 'code', 'ev', 'start', 'sec', 'wake', 'attempt'],
                rows=runs_since(26) if (use_api and TOKEN) else [])
    live['runs_n'] = len(runs['rows'])
    for nm, obj in (('hub.json', cat), ('live.json', live), ('runs.json', runs)):
        with open(os.path.join(od, nm), 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
    print('hub.json %d KB · live.json %d KB · runs.json %d KB · 워크플로 %d · Claude 예약 %d · 실행 %d · API %d번' % (
        os.path.getsize(os.path.join(od, 'hub.json')) // 1024, os.path.getsize(os.path.join(od, 'live.json')) // 1024,
        os.path.getsize(os.path.join(od, 'runs.json')) // 1024, len(cat['wf']), len(cat['claude']['tasks']), len(runs['rows']), API_CALLS[0]))
    nodesc = [w['file'] for w in cat['wf'] if not w['described']]
    if nodesc:
        print('설명 없음(ops/hub/catalog.json 에 더할 것):', ', '.join(nodesc))


if __name__ == '__main__':
    main()

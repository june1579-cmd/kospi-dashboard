# -*- coding: utf-8 -*-
"""ops/evolve/evolve.py — 진화 장치(2026-12-24 사용자 지시 "에이전트를 진화시키고 자동으로 성장하고 문제점 빠르게 찾고 스스로 답을 찾고 안정적인 운영").

왜: 실행이 '성공'으로 끝났는데 값·뜻이 틀린 '조용한 고장'은 감시(watchdog.py)에 잡히지 않아, 하루 한 번 도는 Claude 점검이 며칠 뒤에 찾았다.
무엇: ① 지난 사건에서 만든 규칙(rules.json)으로 저장소의 값 파일을 한 시간마다 본다 ② 규칙은 지난 사건의 실제 파일(커밋)을 다시 풀어 보는 시험(cases.json)으로 채점한다
      ③ 새 규칙 후보(cand.json)는 시험을 통과한 것만 스스로 rules.json 에 들어가고, 거짓이 두 번 이상이고 맞음보다 많은 규칙은 스스로 빠진다 ④ 배운 점(lessons.json)의 '찾는 꼴'이 코드에 다시 나오는지 본다.
      ⑤ 2026-12-28(사용자 승인 U-1228-3~5): 살아 있는 자료 모두를 '늘 그렇던 모양'과 견주고(shape.py), 실행 기록에서만 보이는 고장을 찾고(runlog.py), 매주 고장을 심어 몇 % 를 잡는지 재고,
         거짓으로 판정된 걸림은 기준을 맞춰 다시 시험한 뒤 바꾼다(규칙을 통째로 빼기 전에)
안 하는 것: 비밀값·KRX·한국투자 접속 없음 · 화면·계산·신호·기준을 바꾸지 않음 · 카카오톡·알림함 글 없음(결과 파일만 — 수리·업그레이드 에이전트가 읽음) · 규칙은 정해진 꼴(아래 KINDS)의 값만 받고 코드를 실행하지 않는다.

사용: python3 ops/evolve/evolve.py check            지금 main 을 규칙으로 봄 → out/found.json(목록이 바뀐 때만 씀)
      python3 ops/evolve/evolve.py replay           지난 사건 다시 풀기 → out/score.json
      python3 ops/evolve/evolve.py gate             후보 시험 → 통과한 것만 rules.json·cases.json 에 넣음, 거짓이 쌓인 규칙은 뺌
      python3 ops/evolve/evolve.py code             배운 점의 '찾는 꼴'이 코드에 새로 생겼나 → out/code.json(--ext <폴더> = 다른 검사 도구 결과도 함께)
      python3 ops/evolve/evolve.py measure          찾는 시간·고치는 시간·되풀이·규칙이 생긴 비율 → out/measure.json
      python3 ops/evolve/evolve.py plant            지난 4주를 다시 배우고 고장을 심어 잰다 → profile.json · out/plant.json (--if-due = 토요일 새벽 첫 실행에서만)
옵션: --repo <git 폴더>(기본 .)  --rev <커밋>(기본 HEAD)  --now 'YYYY-MM-DD HH:MM'(한국 시각)  --dry(파일을 쓰지 않음)  --home <규칙이 있는 저장소>(시험용)
파일 설명·고치는 법은 ops/evolve/README.md.
"""
import csv, datetime as dt, fnmatch, io, json, os, random, re, statistics, subprocess, sys

import runlog, shape                        # 같은 폴더

KST = dt.timezone(dt.timedelta(hours=9))
D = 'ops/evolve/'
EMPTY = ('', 'nan', 'NaN', 'None', 'null')
PROF = {}                                   # 배운 모양(profile.json) — main() 이 채움


# ── 저장소 한 시점 ─────────────────────────────────────────────
class Snap:
    """커밋 하나를 그 시각의 저장소로 읽는다(작업 폴더를 고치지 않음). patch = 시험 때 갈아 끼우는 파일 {길: 글 또는 None(없는 셈)} · runs = 지난 사건의 실행 목록"""
    def __init__(s, repo, rev, now, patch=None, refs=None, runs=None):
        s.repo, s.rev, s.now, s.patch, s._h, s.refs, s.runs = repo, rev, now, patch or {}, {}, refs, runs

    def at(s, branch):
        """같은 시각의 다른 가지. 지금 판(refs 없음)은 origin/<가지>, 지난 사건은 cases 의 refs 에 적힌 커밋 — 없으면 None(그 규칙은 보지 않음)"""
        if not branch: return s
        rev = f'origin/{branch}' if s.refs is None else s.refs.get(branch)
        return Snap(s.repo, rev, s.now, refs={}) if rev and s.git('rev-parse', '-q', '--verify', rev + '^{commit}') else None

    def git(s, *a):
        r = subprocess.run(['git', '-C', s.repo, *a], capture_output=True, timeout=300)
        return r.stdout.decode('utf-8', 'replace') if r.returncode == 0 else None

    TREE, BLOB = {}, {}                      # 커밋 → {길: 내용 번호} · 내용 번호 → 글 (여러 시점이 같은 파일을 볼 때 다시 읽지 않게)

    def tree(s):
        k = (s.repo, s.rev)
        if k not in Snap.TREE: Snap.TREE[k] = {l.split('\t', 1)[1]: l.split()[2] for l in (s.git('-c', 'core.quotepath=off', 'ls-tree', '-r', s.rev) or '').split('\n') if '\t' in l}
        return Snap.TREE[k]

    def text(s, path):
        if path in s.patch: return s.patch[path]
        o = s.tree().get(path)
        if o is None: return None
        if o not in Snap.BLOB:
            if len(Snap.BLOB) > 900: Snap.BLOB.clear()
            Snap.BLOB[o] = s.git('cat-file', 'blob', o)
        return Snap.BLOB[o]

    def ls(s, folder):
        f = folder.rstrip('/') + '/'; gone = {k for k, v in s.patch.items() if v is None}
        return sorted(({k for k in s.tree() if k.startswith(f) and '/' not in k[len(f):]} | {k for k, v in s.patch.items() if v is not None and os.path.dirname(k) == folder.rstrip('/')}) - gone)

    def mtime(s, path):
        """그 파일이 마지막으로 바뀐 때(커밋 시각). 모르면 None"""
        t = (s.git('log', '-1', '--format=%ct', s.rev, '--', path) or '').strip()
        return dt.datetime.fromtimestamp(int(t), KST) if t else None

    def newest(s):
        """이름의 날짜·번호만 다른 파일은 한 가지로 보고 가장 새 것 하나 — {꼴: 길}"""
        out = {}
        for f in (set(s.tree()) | set(s.patch)) - {k for k, v in s.patch.items() if v is None}:
            if f.endswith(('.csv', '.json')):
                p = shape.pat(f)
                if f > out.get(p, ''): out[p] = f
        return out

    def hist(s, path, hours):
        """이 시점에서 hours 시간 안에 바뀐 판들과 그 바로 앞 판 — [(시각, 글)] 오래된 것부터"""
        k = (path, hours)
        if k not in s._h:
            since = int((s.now - dt.timedelta(hours=hours)).timestamp())
            rows = [x.split() for x in (s.git('log', '--format=%H %ct', '-n', '60', s.rev, '--', path) or '').split('\n') if x]
            keep = [i for i, x in enumerate(rows) if int(x[1]) < since][:1]; rows = rows[:keep[0] + 1] if keep else rows
            try: warm(s.repo, [(h, path) for h, _ in rows])
            except Exception: pass
            got = [(dt.datetime.fromtimestamp(int(ct), KST), s.git('show', f'{h}:{path}')) for h, ct in rows]
            s._h[k] = [x for x in got if x[1] is not None][::-1]
        h = list(s._h[k])
        if path in s.patch and s.patch[path] is not None: h.append((s.now, s.patch[path]))
        return h


def warm(repo, want):
    """want = [(커밋, 길)] — 아직 받지 않은 파일 내용을 한 번에 받아 둔다(--filter=blob:none 복제용). 다 있으면 아무것도 안 함"""
    g = lambda *a: subprocess.run(['git', '-C', repo, *a], capture_output=True, timeout=600)
    by, oid = {}, set()
    for rev, f in want: by.setdefault(rev, set()).add(f)
    for rev, fs in by.items():
        for l in g('ls-tree', rev, *sorted(fs)).stdout.decode('utf-8', 'replace').split('\n'):
            c = l.split()
            if len(c) >= 3 and c[1] == 'blob': oid.add(c[2])
    return pull(repo, oid)

def pull(repo, oid):
    """내용 번호들 가운데 아직 없는 것을 한 번에 받는다(4,000개씩)"""
    g = lambda *a, inp=None: subprocess.run(['git', '-C', repo, *a], input=inp, capture_output=True, timeout=600)
    if not oid: return 0
    have = set(g('cat-file', '--batch-all-objects', '--unordered', '--batch-check=%(objectname)').stdout.decode().split())
    miss = sorted(set(oid) - have)
    for i in range(0, len(miss), 4000): g('-c', 'fetch.negotiationAlgorithm=noop', 'fetch', 'origin', '--no-tags', '--no-write-fetch-head', '--recurse-submodules=no', '--filter=blob:none', '--stdin', inp='\n'.join(miss[i:i + 4000]).encode())
    return len(miss)

def files_of(s, rules):
    """규칙들이 이 시점에서 읽는 파일"""
    out = {'docs/data/market_daily.csv'}
    for r in rules:
        if r.get('branch'): continue                         # 다른 가지의 글은 몇 개뿐이라 볼 때 받음
        if r.get('file'): out.add(r['file'])
        out |= {x[0] for x in r.get('items') or []}
        if r['kind'] == 'rows': out |= set([f for f in s.ls(r['dir']) if day(os.path.basename(f))][-(r.get('base', 5) + 1):])
        if r['kind'] == 'phrase': out |= set([f for f in s.ls(r['dir']) if re.search(r.get('name', '.'), os.path.basename(f))][-r.get('last', 2):])
        if r['kind'] in ('json', 'weekday'): out |= {f for g in r['files'] for f in (s.ls(os.path.dirname(g)) if '*' in g else [g]) if fnmatch.fnmatch(f, g)}
        if r['kind'] == 'shape': out.add('pkg/holidays_kr.json')      # 자료는 볼 때 fill() 이 한 번에 받음
        if r['kind'] == 'runs': out |= {'.github/workflows/' + x[runlog.WF] for x in runlog.rows(s) or [] if x[runlog.CODE] in 'xtf' or x[runlog.EV] == 'S'}
    return out


# ── 읽는 도구 ──────────────────────────────────────────────────
def rows_of(t):
    return list(csv.DictReader(io.StringIO((t or '').lstrip('\ufeff'))))

def day(x):
    m = re.search(r'(20\d\d)-?(\d\d)-?(\d\d)', str(x or ''))
    try: return dt.date(int(m[1]), int(m[2]), int(m[3])) if m else None
    except ValueError: return None

def dig(o, path):
    for k in path.split('.'):
        try: o = o[int(k)] if isinstance(o, list) else o.get(k)
        except (ValueError, IndexError, AttributeError): return None
        if o is None: return None
    return o

def last_day(s, f, col=None, need=None):
    """그 자료의 마지막 날짜. f 가 .json 이면 col = 점으로 이은 자리, .csv 면 날짜 칸 이름(need = 값이 차 있어야 하는 칸)"""
    t = s.text(f)
    if t is None: return None
    if f.endswith('.json'): return day(dig(json.loads(t), col))
    ds = [day(r.get(col)) for r in rows_of(t) if not need or (r.get(need) or '').strip() not in EMPTY]
    ds = [d for d in ds if d]
    return max(ds) if ds else None

def trading_days(s, f='docs/data/market_daily.csv'):
    """실제로 장이 선 날(코스피 종가가 있는 날) — 달력 대신 자료로 셈"""
    return sorted({day(r['date']) for r in rows_of(s.text(f)) if (r.get('kospi') or '').strip() not in EMPTY} - {None})

def done_days(s):
    """끝난 거래일 — 오늘은 밤 9시가 지나야 끝난 날로 봄"""
    return [d for d in trading_days(s) if d < s.now.date() or (d == s.now.date() and s.now.hour >= 21)]

def hms(x):
    m = re.search(r'(\d{1,2}):(\d{2})', str(x or '')); return int(m[1]) * 60 + int(m[2]) if m else None


# ── 규칙 꼴 — 저마다 [(열쇠, 글)] 을 돌려준다 ─────────────────────
def k_blank(s, r):
    """최근 며칠 안에 적힌 줄에 비어 있으면 안 되는 칸이 빔"""
    t = s.text(r['file']); 
    if t is None: return []
    lo = (s.now - dt.timedelta(days=r.get('days', 2))).date(); bad = {}
    for x in rows_of(t):
        d = day(x.get(r['date']))
        if not d or d < lo or any(str(x.get(k)) != str(v) for k, v in (r.get('where') or {}).items()): continue
        e = [c for c in r['cols'] if (x.get(c) or '').strip() in EMPTY]
        if e: bad.setdefault(str(x.get(r.get('by') or r['date'])), set()).update(e); bad['_n'] = bad.get('_n', 0) + 1
    n = bad.pop('_n', 0)
    return [(r['file'], f"{r['file']} 최근 줄 {n}개에 빈칸({'·'.join(sorted(set().union(*bad.values())))}) — {', '.join(sorted(bad)[:4])}")] if n >= r.get('min', 1) else []

def k_age(s, r):
    """자료의 마지막 날짜가 장이 선 날 기준으로 몇 거래일 뒤처졌나 — items: [파일, 날짜 칸(또는 json 자리), 허용 거래일, 이름, 값 칸]"""
    td = trading_days(s); out = []
    for f, col, lim, name, *need in r['items']:
        d = last_day(s, f, col, need[0] if need else None)
        if d is None:
            if s.text(f) is not None: out.append((f, f'{name}: 마지막 날짜를 읽을 수 없음({f})'))
            continue
        lag = sum(1 for x in td if x > d)
        if lag > lim: out.append((f, f'{name}: 마지막 {d} — 장이 선 날 {lag}일 뒤처짐(보통 {lim}일 안)'))
    return out

def k_gap(s, r):
    """자료가 나오는 간격이 바뀜 — 개수로 세는 계산의 뜻이 달라지는 때"""
    t = s.text(r['file'])
    if t is None: return []
    ds = sorted({day(x.get(r['date'])) for x in rows_of(t)} - {None})
    if r.get('reset') and s.now.date() >= dt.date.fromisoformat(r['reset'][0]): ds = [d for d in ds if d >= dt.date.fromisoformat(r['reset'][1])]      # 바뀐 간격을 계산에 반영한 뒤: 새 간격이 시작된 날부터만 봄(다음 바뀜을 다시 찾게)
    g = [(b - a).days for a, b in zip(ds, ds[1:])]
    if len(g) < 12: return []
    base, new = statistics.median(g[-22:-2]), statistics.median(g[-2:])
    return [(r['file'], f"{r['file']} 기준일 간격이 {base:g}일 → {new:g}일로 바뀜(마지막 {ds[-3]} · {ds[-2]} · {ds[-1]}) — 'N개 앞'·'N개 백분위'로 세는 계산 확인")] if base and not 0.67 <= new / base <= 1.5 else []

def k_persist(s, r):
    """자료 점검의 같은 주의·오류가 오래 그대로(알림은 나갔는데 아무도 안 고침).
    2026-12-28 사용자 승인 U-1227-3 (가): 첫 표시 뒤 점검이 한 번 넘게 다시 돌았는데도 남았을 때만 셈 — 주말·휴장에 점검이 쉰 시간은 고장이 이어진 시간이 아님(L-11)"""
    first, last, n = {}, None, {}
    for at, t in s.hist(r['file'], r['hours'] + 12):
        try: d = json.loads(t)
        except ValueError: continue
        cur = {x.get('key'): f"{x.get('status')} {x.get('name')}" for x in d.get('issues', []) if x.get('status') in r.get('status', ['오류', '주의'])}
        first = {k: first.get(k, at) for k in cur}; n = {k: n.get(k, 0) + 1 for k in cur}; last = cur
    return [(k, f"자료 점검 '{last[k]}' 이 {(s.now - a).total_seconds() / 3600:.0f}시간째 그대로(첫 표시 {a:%m/%d %H:%M} · 점검 {n[k]}번)", {'file': r['file']}) for k, a in sorted(first.items()) if (s.now - a).total_seconds() >= r['hours'] * 3600 and n[k] >= 2]

def k_level2(s, r):
    """자료 점검이 '오류' 수준으로 내리 n번(실행은 성공이라 감시에는 안 보임)"""
    h = []
    for at, t in s.hist(r['file'], 30):
        try: h.append((at, json.loads(t)))
        except ValueError: pass
    k = 0
    for at, d in reversed(h):
        if d.get('level') != 'error': break
        k += 1
    if k < r['n']: return []
    return [(r['file'], f"자료 점검 '오류' 가 {k}번 내리(첫 {h[-k][0]:%m/%d %H:%M}) — {h[-1][1].get('line')}")]

def k_rows(s, r):
    """날짜별 분 기록이 같은 시각까지의 평소 줄 수보다 크게 적음(반쪽 자료)"""
    fs = [f for f in s.ls(r['dir']) if day(os.path.basename(f))][-(r.get('base', 5) + 1):]
    try: odd = json.dumps(json.loads(s.text('pkg/holidays_kr.json') or '{}').get('short_sessions') or [])
    except ValueError: odd = ''
    fs = [f for f in fs if str(day(os.path.basename(f))) not in odd]          # 늦게 열거나 일찍 닫는 날은 보지 않음
    if len(fs) < 4: return []
    def cnt(f, upto=None):
        a = [hms(x.get(r['ts'])) for x in rows_of(s.text(f))]; a = [x for x in a if x is not None]
        return (len(a), max(a), min(a)) if a and upto is None else sum(1 for x in a if x <= (upto or 0))
    cur = cnt(fs[-1])
    if not cur: return [(fs[-1], f'{fs[-1]}: 줄이 없음')]
    if not isinstance(cur, tuple): return []
    usual = statistics.median(cnt(f, cur[1]) for f in fs[:-1])
    if usual < 30 or cur[0] >= usual * r.get('ratio', 0.8): return []
    return [(fs[-1], f"{fs[-1]}: {cur[1] // 60:02d}:{cur[1] % 60:02d} 까지 {cur[0]}줄(평소 {usual:.0f}줄) — 첫 줄 {cur[2] // 60:02d}:{cur[2] % 60:02d}, 중간이 비었거나 늦게 시작")]

def k_slots(s, r):
    """하루에 몇 판씩 나와야 하는 파일 가운데 빠진 판 — 끝난 거래일 하나를 앞 네 거래일에 모두 있던 이름과 견줌"""
    td = done_days(s)[-5:]; have = {}
    for f in s.ls(r['dir']):
        m = re.match(r'(20\d\d-\d\d-\d\d)_(\w+)\.', os.path.basename(f))
        if m: have.setdefault(day(m[1]), set()).add(m[2])
    if len(td) < 5: return []
    want = set.intersection(*[have.get(d, set()) for d in td[:4]]); gone = sorted(want - have.get(td[4], set()))
    return [(f"{r['dir']}:{td[4]}", f"{r['dir']}: {td[4]} 판 {len(gone)}개 없음({', '.join(gone)})")] if gone else []

def k_phrase(s, r):
    """가장 새 결과 글에 '빈 결과'를 뜻하는 말이 있음"""
    fs = [f for f in s.ls(r['dir']) if re.search(r.get('name', '.'), os.path.basename(f))][-r.get('last', 2):]
    return [(f, f"{f}: '{r['say_word']}'") for f in fs if re.search(r['find'], s.text(f) or '')]

def k_json(s, r):
    """화면이 읽는 JSON 이 엄격한 꼴이 아님(NaN·끊김 — 브라우저에서 칸이 통째로 빔)"""
    def no(c): raise ValueError('숫자가 아닌 값 ' + c)
    out = []
    for g in r['files']:
        for f in (s.ls(os.path.dirname(g)) if '*' in g else [g]):
            if not fnmatch.fnmatch(f, g): continue
            t = s.text(f)
            if t is None: continue
            try: json.loads(t, parse_constant=no)
            except ValueError as e: out.append((f, f'{f}: JSON 을 읽을 수 없음({str(e)[:60]})'))
    return out

QUOTED = r"""'[^'\n]{1,80}'|\\"[^"\\\n]{1,80}\\"|“[^”\n]{1,80}”|「[^」\n]{1,80}」"""      # 따옴표로 옮긴 글

def k_weekday(s, r):
    """에이전트가 쓴 글의 날짜와 요일이 달력과 다름(예: 토요일을 '금'으로 적어 없는 거래일을 기다림). 따옴표 안은 남의 글을 옮긴 것(바로잡은 기록)이라 보지 않음"""
    b = s.at(r.get('branch')); out = []
    if b is None: return []
    for f in named(b, r):
        bad = []; t = re.sub(QUOTED if f.endswith('.json') else QUOTED + r'|"[^"\n]{1,80}"', '', b.text(f) or '')
        for m in re.finditer(r'(?<![\d.])(?:(20\d\d)[-./])?(\d{1,2})[-/.](\d{1,2})\s?\(([월화수목금토일])\)', t):
            try: ds = [dt.date(int(m[1]), int(m[2]), int(m[3]))] if m[1] else [dt.date(s.now.year + k, int(m[2]), int(m[3])) for k in (-1, 0, 1)]
            except ValueError: continue
            d = min(ds, key=lambda x: abs((x - s.now.date()).days)); w = '월화수목금토일'[d.weekday()]
            if w != m[4]: bad.append(f'{m[0]} → 실제 {w}요일')
        if bad: out.append((f, f"{r.get('branch') + ':' if r.get('branch') else ''}{f}: 날짜와 요일이 다름 — {', '.join(bad[:3])}"))
    return out

def named(s, r):
    """규칙의 files(별표 가능)에 맞는 파일 — last 가 있으면 이름 순서로 끝의 몇 개만"""
    out = []
    for g in r['files']:
        fs = [f for f in (s.ls(os.path.dirname(g)) if '*' in g else [g]) if fnmatch.fnmatch(f, g)]; out += fs[-r['last']:] if r.get('last') else fs
    return out

def seen(s):
    """배운 모양으로 볼 수 있는 판인가 — 배운 기간보다 앞선 판은 보지 않는다"""
    return bool(PROF.get('items')) and str(s.now.date()) >= PROF['from']

FEAT = {}                                    # 내용 번호 → 모양(여러 시점이 같은 파일을 볼 때 다시 읽지 않게)

def fill(repo, need):
    """need = {내용 번호: 길} 가운데 아직 모르는 것의 모양을 한 번에 읽어 FEAT 에 채운다"""
    need = {o: f for o, f in need.items() if o not in FEAT}
    if not need: return
    pull(repo, set(need)); q = subprocess.Popen(['git', '-C', repo, 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    for o, f in need.items():
        q.stdin.write((o + '\n').encode()); q.stdin.flush(); h = q.stdout.readline().split(); FEAT[o] = None
        if len(h) < 3: continue
        b = q.stdout.read(int(h[2])); q.stdout.read(1)
        try: FEAT[o] = shape.feat(f, b.decode('utf-8', 'replace'))
        except Exception as e: print('모양을 읽지 못함', f, type(e).__name__, str(e)[:80])
    q.stdin.close(); q.wait()

def shapes(s):
    """배운 자료마다 (꼴, 길, 배운 것, 지금 모양)"""
    T = s.tree(); N = {p: f for p, f in s.newest().items() if p in PROF['items']}; fill(s.repo, {T[f]: f for f in N.values() if f not in s.patch})
    for p, f in sorted(N.items()):
        x = shape.feat(f, s.patch[f]) if f in s.patch else FEAT.get(T[f])
        if x: yield p, f, PROF['items'][p], x

def k_shape(s, r):
    """살아 있는 자료가 늘 그렇던 모양에서 벗어남(shape.py · 배운 것 profile.json). 같은 일이 넷 넘으면 한 줄로 묶음"""
    if s.refs is None and not PROF.get('items'): raise LookupError('배운 모양(profile.json)이 없음 — 고장 심기(plant)를 한 번 돌려야 함')      # 지금 판에서 조용히 아무것도 안 보는 일이 없게
    if not seen(s): return []
    P = dict(shape.P0, **(PROF.get('P') or {})); cal = shape.Cal(s.text('pkg/holidays_kr.json')); fresh = f'{s.now:%Y-%m-%d %H:%M}' >= PROF['learned']; by = {}
    rest = lambda what, p: any(eased(r, f'{what}|{x}', s.now) for x in ((p, 'docs/data/' + p[4:]) if p.startswith('out/') else (p,)))      # out/ 은 docs/data/ 의 사본 — 짝이 쉬는 중이면 함께 쉼(U-1231-2)
    for p, f, q, x in shapes(s):
        for what, say in shape.check(q, x, s.now, cal, P, fresh):
            if not rest(what, p): by.setdefault(what, {})[p] = (f, say)
    out = []
    for what, m in sorted(by.items()):
        m = {p: v for p, v in m.items() if not (p.startswith('out/') and 'docs/data/' + p[4:] in m)}      # out/ 과 docs/data/ 는 같은 자료의 사본
        if len(m) > 3: out.append((f'{what}|여럿', f"{what}: 자료 {len(m)}가지가 한꺼번에 — {', '.join(v[0] for v in list(m.values())[:5])}{' 외' if len(m) > 5 else ''} · 첫째: {next(iter(m.values()))[1]}", {'file': next(iter(m.values()))[0]}))
        else: out += [(f'{what}|{p}', f'{f}: {what} — {say}', {'file': f}) for p, (f, say) in m.items()]
    return out

def k_runs(s, r):
    """실행 기록에서만 보이는 고장(runlog.py)"""
    return [(w, say, {'seen': at.strftime('%Y-%m-%d %H:%M')}) for w, say, at in runlog.find(s, r)]

KINDS = {'weekday': k_weekday, 'blank': k_blank, 'age': k_age, 'gap': k_gap, 'persist': k_persist, 'level2': k_level2, 'rows': k_rows, 'slots': k_slots, 'phrase': k_phrase, 'json': k_json, 'shape': k_shape, 'runs': k_runs}
NEED = {'weekday': ('files',), 'blank': ('file', 'date', 'cols'), 'age': ('items',), 'gap': ('file', 'date'), 'persist': ('file', 'hours'), 'level2': ('file', 'n'), 'rows': ('dir', 'ts'), 'slots': ('dir',), 'phrase': ('dir', 'find', 'say_word'), 'json': ('files',), 'shape': ('say',), 'runs': ('what',)}
WIDE = ('shape', 'runs')                     # 사건 하나가 아니라 모두를 보는 규칙


def run(s, rules):
    """규칙마다 한 번씩. 규칙이 스스로 멈추면 그것도 발견으로 남긴다(조용히 넘어가지 않음)"""
    out = []
    for r in rules:
        try:
            for key, say, *more in KINDS[r['kind']](s, r):
                if not eased(r, key, s.now): out.append({'id': f"{r['id']}|{key}", 'rule': r['id'], 'say': say, **(more[0] if more else {})})
        except Exception as e:
            out.append({'id': f"{r['id']}|규칙 오류", 'rule': r['id'], 'say': f'규칙이 돌지 못함: {type(e).__name__} {str(e)[:100]}'})
    return out

def eased(r, key, now):
    """거짓으로 판정돼 잠시 보지 않기로 한 대상인가(settle 이 적음 — 28일, 되풀이되면 곱절)"""
    return any(e['k'] == key and e['from'] <= str(now.date()) <= e['until'] for e in r.get('ease') or [])


# ── 지난 사건 다시 풀기 ────────────────────────────────────────
def breaks(s, name):
    """일부러 망가뜨리기(지금 정상인 판에서) — 감시가 정말 잡는지 보는 시험"""
    p = {}
    if name.startswith('빈칸 '):
        f = name[3:]; L = s.text(f).rstrip('\n').split('\n'); h = next(csv.reader([L[0]])); i = h.index('base_close')
        for n in range(max(1, len(L) - 5), len(L)):
            c = next(csv.reader([L[n]])); c[i] = ''; b = io.StringIO(); csv.writer(b, lineterminator='').writerow(c); L[n] = b.getvalue()
        p[f] = '\n'.join(L) + '\n'
    elif name.startswith('멈춤 '):
        f, n = name[3:].rsplit(' ', 1); L = s.text(f).rstrip('\n').split('\n'); p[f] = '\n'.join(L[:-int(n)]) + '\n'
    elif name.startswith('반쪽 '):
        d = name[3:]; f = [x for x in s.ls(d) if day(os.path.basename(x))][-1]; L = s.text(f).rstrip('\n').split('\n'); p[f] = '\n'.join([L[0]] + L[1 + len(L) // 3:]) + '\n'
    elif name.startswith('빠진 판 '):
        d = name[5:]; dd = str(done_days(s)[-1]); p.update({f: None for f in s.ls(d) if os.path.basename(f).startswith(dd + '_b1300')})
    elif name.startswith('NaN '):
        f = name[4:]; t = s.text(f); p[f] = re.sub(r'":\s*-?\d+(\.\d+)?(?=\s*[,}])', '": NaN', t, count=1)
    elif name.startswith('끊김 '):
        f = name[3:]; t = s.text(f); p[f] = t[:len(t) // 2]
    elif name.startswith('요일 '):
        f = name[3:]; W = '월화수목금토일'; p[f] = re.sub(r'(\d{1,2}[-/.]\d{1,2}\s?\()([월화수목금토일])\)', lambda m: m[1] + W[(W.index(m[2]) + 1) % 7] + ')', s.text(f), count=1)
    else: raise ValueError('모르는 망가뜨리기 ' + name)
    return p

def replay(repo, rules, cases):
    """cases 마다 그때 저장소에서 규칙을 돌려 want(걸려야 하는 규칙)와 견준다. 모두를 보는 규칙(WIDE)은 제 사건 판과 아무것도 걸리면 안 되는 깨끗한 판에서만 돌린다(딴 사건이 난 날에는 진짜로 함께 걸릴 수 있어 헛걸림으로 셀 수 없음)"""
    res, S, wide = [], {}, {r['id'] for r in rules if r['kind'] in WIDE}
    for c in cases:
        s = S[c['id']] = Snap(repo, c['rev'], dt.datetime.strptime(c['now'], '%Y-%m-%d %H:%M').replace(tzinfo=KST), refs=c.get('refs') or {}, runs=runs_of(c))
    try: warm(repo, [(c['rev'], f) for c in cases for f in files_of(S[c['id']], rules)])
    except Exception as e: print('한 번에 받기 실패 — 하나씩 받음', type(e).__name__)
    for c in cases:
        s = S[c['id']]
        if s.git('cat-file', '-e', c['rev'] + '^{commit}') is None: res.append({'id': c['id'], 'err': '커밋을 찾을 수 없음'}); continue
        if c.get('break'): s.patch = breaks(s, c['break'])
        w = set(c.get('want', [])); clean = not (c.get('from') or c.get('break') or w)
        got = run(s, [r for r in rules if clean or r['id'] in w or r['id'] not in wide]); g = {x['rule'] for x in got}
        if not seen(s): w -= {r['id'] for r in rules if r['kind'] == 'shape'}      # 배운 기간보다 앞선 판에서는 모양을 볼 수 없음 — 놓친 것으로 세지 않음
        res.append({'id': c['id'], 'kind': '망가뜨리기' if c.get('break') else ('사건' if c.get('from') else '정상'), 'miss': sorted(w - g), 'false': sorted(g - w), 'say': [x['say'] for x in got if x['rule'] not in w][:3]})
    return res

def runs_of(c):
    """그때 실행 목록(ops/evolve/runs/<이름>.json) — 없으면 None"""
    if not c.get('runs'): return None
    return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'runs', c['runs'] + '.json'), encoding='utf-8'))['rows']

def red(res, rules):
    """실패로 표시할 판의 이름들. 모양 규칙은 배운 것이 매주 바뀌므로(그때 이상하던 것이 나중에 원래 그런 자료로 배워질 수 있음) 여기서는 세지 않음 — 후보로 들어올 때와 매주 고장 심기에서 따로 잰다"""
    soft = {r['id'] for r in rules if r['kind'] == 'shape'}
    return [r['id'] for r in res if r.get('err') or set(r['miss']) - soft or (r['kind'] == '정상' and set(r['false']) - soft)]

def score(res):
    bad = [r for r in res if r.get('kind') in ('사건', '망가뜨리기')]; good = [r for r in res if r.get('kind') == '정상']
    f = lambda k: [r for r in bad if r['kind'] == k]
    return {'사건': [sum(not r['miss'] for r in f('사건')), len(f('사건'))], '망가뜨리기': [sum(not r['miss'] for r in f('망가뜨리기')), len(f('망가뜨리기'))],
            '정상 판에서 거짓': [sum(bool(r['false']) for r in good), len(good)], '사건 판에서 딴 규칙': sum(len(r['false']) for r in bad), '못 읽음': sum('err' in r for r in res)}


# ── 후보 시험(통과한 것만 스스로 반영) ───────────────────────────
def valid(r):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,40}', str(r.get('id'))): return '번호 꼴이 맞지 않음(영어 소문자·숫자·-)'
    if r.get('kind') not in KINDS: return f"모르는 꼴 {r.get('kind')}"
    miss = [k for k in NEED[r['kind']] if not r.get(k)]
    if miss: return '빠진 칸 ' + ', '.join(miss)
    if not r.get('from') or not r.get('say'): return "'from'(어느 사건에서 배웠나)·'say'(무엇을 보나) 필요"
    return ''

def looser(r, key):
    """이 규칙의 기준을 한 칸씩 푼 것들(적게 푼 것부터). 숫자 기준이 없는 꼴이면 빈 목록"""
    k = r['kind']
    if k == 'persist': return [dict(r, hours=h) for h in (36, 48, 72, 96) if h > r['hours']]
    if k == 'level2': return [dict(r, n=r['n'] + d) for d in (1, 2, 3)]
    if k == 'rows': return [dict(r, ratio=x) for x in (0.7, 0.6, 0.5) if x < r.get('ratio', 0.8)]
    if k == 'blank': return [dict(r, min=n) for n in (2, 3, 5) if n > r.get('min', 1)]
    if k == 'age': return [dict(r, items=[[f, c, lim + d if f == key else lim, *more] for f, c, lim, *more in r['items']]) for d in (1, 2, 3)]
    return []

MANY = ('age', 'json', 'shape', 'runs', 'persist', 'weekday', 'phrase')      # 한 규칙이 여러 대상을 보는 꼴 — 대상 하나만 쉬게 할 수 있음

def settle(repo, now, rules, cases, fb, found, done):
    """2026-12-28 사용자 승인 U-1228-5 — '거짓'으로 판정된 걸림마다 규칙을 통째로 빼기 전에 먼저 기준을 맞춘다.
    ① 기준을 한 칸씩 풀어 보고, 제 사건을 하나도 놓치지 않으면서 그때 그 판에서 더는 걸리지 않는 첫 번째 것으로 바꾼다 ② 그런 기준이 없고 여러 대상을 보는 규칙이면 그 대상만 28일(되풀이되면 곱절) 쉰다
    ③ 둘 다 안 되면 그대로 두고, 전처럼 거짓이 쌓이면 규칙을 뺀다. 바꾼 규칙이 다시 거짓을 내지 않게 그 판을 사건 판에 '헛걸림'으로 더한다"""
    log = []; H = (found.get('items') or []) + (found.get('closed') or [])
    for x in fb:
        r = next((r for r in rules if r['id'] == x.get('rule')), None); tag = f"{x.get('rule')}|{x.get('id') or ''}|{x.get('at')}"
        if x.get('verdict') != '거짓' or tag in done or not r: continue
        c = [h for h in H if (h['id'] == x['id'] if x.get('id') else h['rule'] == r['id'] and str(h.get('since'))[:10] <= str(x.get('at'))[:10])]
        h = c[0] if c and len({y['id'] for y in c}) == 1 else None          # id 없이 적혔는데 그 규칙에 걸린 것이 여럿이면 짐작하지 않음
        if not h: done[tag] = {'at': str(now.date()), 'do': '못 맞춤', 'why': '어느 걸림인지 알 수 없음(feedback 의 id 칸에 found.json 의 id 를 그대로 적음)'}; log.append({'id': r['id'], 'do': '기준 못 맞춤', 'why': done[tag]['why']}); continue
        key = h['id'].split('|', 1)[1]; then = dt.datetime.strptime(h['since'], '%Y-%m-%d %H:%M').replace(tzinfo=KST); own = [c for c in cases if r['id'] in c.get('want', [])]; pick = None
        snap = lambda: Snap(repo, h['rev'], then)
        if h.get('rev'):
            for v in looser(r, key):
                if any(y['id'] == h['id'] for y in run(snap(), [v])): continue
                if not any(y.get('err') or y['miss'] for y in replay(repo, [v], own)): pick = v; break
        if pick:
            ch = next(k for k in pick if pick[k] != r.get(k)); do, why = '기준 맞춤', f"{ch} {json.dumps(r.get(ch), ensure_ascii=False)[:60]} → {json.dumps(pick[ch], ensure_ascii=False)[:60]}" if ch != 'items' else f'{key} 의 허용 날 수를 늘림'
            r.update({ch: pick[ch], 'tuned': (r.get('tuned') or []) + [{'at': str(now.date()), 'why': f"{h['id']} 거짓 — {why}"}]})
            if not r.get('branch') and r['kind'] not in WIDE:
                want = sorted({y['rule'] for y in run(snap(), rules) if next(q for q in rules if q['id'] == y['rule'])['kind'] not in WIDE}); cid = f"헛걸림-{r['id']}-{then:%m-%d-%H%M}"
                if cid not in {c['id'] for c in cases}: cases.append({'id': cid, 'now': h['since'], 'rev': h['rev'], 'want': want, 'note': f"거짓으로 판정된 판({x.get('by')}) — 다시 걸리면 시험이 잡음"})
        elif r['kind'] in MANY:
            old = [e for e in r.get('ease') or [] if e['k'] == key]; n = max([e.get('n', 1) for e in old] or [0]) + 1; days = 7 if key.endswith('|여럿') else 28 * 2 ** (n - 1)
            r['ease'] = [e for e in r.get('ease') or [] if e['k'] != key and e['until'] >= str(now.date())] + [{'k': key, 'from': h['since'][:10], 'until': str(now.date() + dt.timedelta(days=days)), 'n': n}]
            do, why = '대상 쉼', f'{key} 를 {days}일 동안 보지 않음(거짓 {n}번째)'
        else: do, why = '못 맞춤', '풀어서 맞는 기준이 없음 — 거짓이 쌓이면 규칙을 뺌'
        done[tag] = {'at': str(now.date()), 'do': do, 'why': why}; log.append({'id': r['id'], 'do': do if do != '못 맞춤' else '기준 못 맞춤', 'why': why})
    return log

def refix(own, was):
    """2026-12-29 사용자 승인 U-1227-7 ③ — 있던 사건 판의 기대(want)를 바로잡는 후보({"fix": true, "cases": […]})가 지킬 것. 어긋난 까닭을 돌려줌(없으면 빈 글).
    같은 판(커밋·시각·가지·실행 목록·망가뜨리기)이어야 하고, 전에 걸려야 한다던 규칙은 뺄 수 없다 — 놓치는 사건을 '기대를 지워서' 통과시키지 못하게."""
    for x in own:
        y = was.get(x.get('id'))
        if not y: return f"{x.get('id')}: 있던 판이 아님(새 판은 fix 없이 냄)"
        ch = [k for k in ('now', 'rev', 'refs', 'runs', 'break', 'from') if x.get(k) != y.get(k)]
        if ch: return f"{x['id']}: 판 자체를 바꿈({', '.join(ch)}) — want 와 note 만 고칠 수 있음"
        lost = sorted(set(y.get('want', [])) - set(x.get('want', [])))
        if lost: return f"{x['id']}: 전에 걸려야 한다던 {', '.join(lost)} 을 뺌"
    return ''

def gate(repo, rev, now, rules, cases, cands, fb, done=None):
    log = []; done = done or {}
    # 거짓이 쌓인 규칙 빼기 — 기준을 맞췄거나 그 대상만 쉬게 한 거짓은 세지 않음
    for r in list(rules):
        v = [x.get('verdict') for x in fb if x.get('rule') == r['id'] and (now.date() - (day(x.get('at')) or now.date())).days <= 30 and done.get(f"{x.get('rule')}|{x.get('id') or ''}|{x.get('at')}", {}).get('do') not in ('기준 맞춤', '대상 쉼', '손으로 고침')]
        if v.count('거짓') >= 2 and v.count('거짓') > v.count('맞음'):
            rules.remove(r); log.append({'id': r['id'], 'do': '뺌', 'why': f"30일 안에 거짓 {v.count('거짓')} · 맞음 {v.count('맞음')}", 'rule': r})
    for c in cands:
        if c.get('status') not in (None, '', 'waiting'): continue
        r = c.get('rule') or {}; own = c.get('cases') or []
        if not r and own:                                                                        # 규칙 없이 판만 더하기(정상 판·헛걸림 판): 지금 규칙 모두로 풀어 기대와 같을 때만
            was = {y['id']: y for y in cases}; fix = bool(c.get('fix')); why = refix(own, was) if fix else '같은 번호의 판이 이미 있음(기대를 바로잡으려면 "fix": true)' if all(x['id'] in was for x in own) else ''
            bad = [] if why else [x['id'] for x in replay(repo, rules, own) if x.get('err') or x['miss'] or x['false']]; why = why or (f"지금 규칙으로 풀면 기대와 다름: {', '.join(bad[:4])}" if bad else '')
            c['status'], c['why'], c['checked'] = ('failed' if why else 'passed'), why, now.strftime('%Y-%m-%d %H:%M')
            if not why and fix: new_ = {x['id']: x for x in own}; cases[:] = [new_.get(y['id'], y) for y in cases]
            elif not why: cases += [x for x in own if x['id'] not in was]
            w = '판 바로잡' if fix else '판 넣'; log.append({'id': ' · '.join(x['id'] for x in own)[:120], 'do': (w + '음') if not why else {'판 넣': '판 못 넣음', '판 바로잡': '판 못 바로잡음'}[w], 'why': why}); continue
        why = valid(r)
        if not why and not any(r['id'] in x.get('want', []) for x in own): why = '이 규칙이 걸려야 하는 사건 판(cases)이 없음'
        if not why and r['kind'] == 'shape' and not any(PROF.get('items') and x['now'][:10] >= PROF['from'] for x in own if r['id'] in x.get('want', [])): why = '배운 모양(profile.json)이 없거나 제 사건보다 뒤의 것뿐 — 고장 심기(plant)를 먼저 돌림'
        if not why:
            new = [x for x in rules if x['id'] != r['id']] + [r]; prev = any(x['id'] == r['id'] for x in rules)
            mine = replay(repo, new, own)                                                        # 제 사건은 모든 규칙으로
            rest = replay(repo, [r], [x for x in cases if not x.get('from') and not x.get('break') or (prev and r['id'] in x.get('want', []))])   # 정상 판 + (고친 규칙이면) 전에 잡던 사건 — 이 규칙 하나만
            bad = [x['id'] for x in mine if x.get('err') or r['id'] in x['miss'] or (r['id'] in x['false'])]; lost = [x['id'] for x in rest if r['id'] in x.get('miss', [])]
            fal = [x['id'] for x in rest if x.get('kind') == '정상' and x.get('false')]; oth = sorted({y for x in mine for y in x.get('miss', []) if y != r['id']}); live = run(Snap(repo, rev, now), [r])
            if bad: why = f"제 사건 판에서 기대와 다름: {', '.join(bad[:4])}"
            elif lost: why = f"전에 잡던 사건을 놓침: {', '.join(lost[:4])}"
            elif fal: why = f"정상 판에서 걸림(거짓): {', '.join(fal[:4])}"
            elif oth: why = f"사건 판의 want 에 적은 다른 규칙 {', '.join(oth)} 이 걸리지 않음"
            elif len(live) > 5: why = f'지금 판에서 {len(live)}건이나 걸림 — 규칙이 너무 넓음'
        c['status'], c['why'], c['checked'] = ('failed' if why else 'passed'), why, now.strftime('%Y-%m-%d %H:%M')
        if not why:
            r = dict(r, added=now.strftime('%Y-%m-%d'), auto=True); rules[:] = [x for x in rules if x['id'] != r['id']] + [r]
            cases += [x for x in own if x['id'] not in {y['id'] for y in cases}]
        log.append({'id': r.get('id'), 'do': '넣음' if not why else '못 넣음', 'why': why})
    return log


# ── 매주: 다시 배우고 고장을 심어 잰다(2026-12-28 사용자 승인 U-1228-4) ─────────
SKIP = re.compile(r'^(state/|ops/|\.github/|lab/|xray/locks/|cfclock/|rtrelay/)|(^|/)(rules|universe|theories|watch|codes|request|config)\.json$')      # 자료가 아니라 설정·운영 파일
WHAT_P = {'멈춤': 'lag', '줄 빠짐': 'cut', '빈칸': 'seen', '같은 값': 'run', '자릿수': 'jump', '작아짐': 'small', '앞선 날짜': 'lead'}

def past(repo, rev, now, days=28):
    """지난 판 [(시각, {꼴: (길, 내용 번호)})] — 매시 40분(감시 뒤에 이 장치가 도는 때와 같게 — 자료마다 비는 시각이 따로 있음). 최근 열흘에 내용이 바뀐 적 있는 자료만 남기고, 그 모양을 FEAT 에 채운다"""
    g = lambda *a: subprocess.run(['git', '-C', repo, *a], capture_output=True, timeout=300).stdout.decode('utf-8', 'replace')
    log = sorted((int(t), h) for h, t in (l.split() for l in g('log', '--first-parent', '--format=%H %ct', f'--since={days + 2}.days', rev).split('\n') if l)); H, j, d0 = [], 0, (now - dt.timedelta(days=days)).replace(hour=0, minute=40, second=0, microsecond=0)
    for i in range(days * 24 + 25):
        t = d0 + dt.timedelta(hours=i)
        if t > now: break
        while j < len(log) and log[j][0] <= t.timestamp(): j += 1
        if j: H.append((t, log[j - 1][1]))
    H.append((now, g('rev-parse', rev).strip())); memo, out, ch = {}, [], {}
    for t, h in H:
        if h not in memo:
            m = {}
            for l in g('-c', 'core.quotepath=off', 'ls-tree', '-r', h).split('\n'):
                if not l.endswith(('.csv', '.json')): continue
                f = l.split('\t', 1)[1]
                if SKIP.search(f): continue
                k = shape.pat(f)
                if f > m.get(k, ('',))[0]: m[k] = (f, l.split()[2])
            memo[h] = m
        out.append((t, memo[h]))
        if t >= now - dt.timedelta(days=10):
            for k, (f, o) in memo[h].items(): ch.setdefault(k, set()).add(o)
    live = {k for k, v in ch.items() if len(v) >= 2}; out = [(t, {k: v for k, v in m.items() if k in live}) for t, m in out]
    fill(repo, {o: f for t, m in out for f, o in m.values()})
    return out

def learned(H, a, b, cal, off=()):
    """a~b 판에서 배운 것. 배운 것에서 벗어난 판은 바로 배우지 않고 따로 둔다 — 한 번뿐이면 고장이었을 수 있어서다.
    같은 까닭이 세 번 넘게 따로 나타났거나 닷새(거래일) 넘게 이어지면 그때 새 모양으로 배운다. off = [(꼴, 부터, 까지)] — 진짜 고장으로 확인된 때는 아예 배우지 않음"""
    st, prev, hold, days = {}, {}, {}, {}
    for t, m in H:
        if a <= t < b: days.setdefault(t.date(), []).append((t, m))
    for d in sorted(days):
        prof = {p: shape.pack(x) for p, x in st.items() if x.get('v')}
        for t, m in days[d]:
            for p, (f, o) in m.items():
                x = FEAT.get(o)
                if not x or any(q == p and i <= t <= j for q, i, j in off): continue
                new, prev[p] = prev.get(p) != o, o; w = {k for k, _ in shape.check(prof[p], x, t, cal, shape.P0)} if p in prof else None
                if w: hold.setdefault(p, []).append((t, x, new, w))
                else: shape.add(st.setdefault(p, {}), x, t, cal, new)
        for p, L in list(hold.items()):
            ok = set()
            for k in {k for *_, w in L for k in w}:
                ds = sorted({t.date().toordinal() for t, _, _, w in L if k in w}); times = 1 + sum(y - x > 1 for x, y in zip(ds, ds[1:]))
                if times >= 3 or sum(cal.open(x) for x in ds) >= 5: ok.add(k)
            if ok:
                for t, x, new, w in L:
                    if w <= ok: shape.add(st.setdefault(p, {}), x, t, cal, True)
                hold[p] = [y for y in L if not y[3] <= ok]
    return {p: shape.pack(x) for p, x in st.items() if x.get('v')}

def noise(H, prof, a, cal, P):
    """배우지 않은 마지막 주에서 걸린 것 {(무엇, 꼴)} — 대부분 헛걸림이지만 진짜도 있음"""
    return {(w, p) for t, m in H if t >= a for p, (f, o) in m.items() if p in prof and FEAT.get(o) for w, _ in shape.check(prof[p], FEAT[o], t, cal, P)}

def narrow(r, f):
    """이 파일만 보게 줄인 규칙(보지 않는 규칙이면 None) — 심은 고장마다 모든 파일을 다시 읽지 않게"""
    k = r['kind']
    if k in WIDE or k == 'slots' or r.get('branch'): return None
    if k == 'age': i = [x for x in r['items'] if x[0] == f]; return dict(r, items=i) if i else None
    if k in ('json', 'weekday'): return dict(r, files=[f]) if any(fnmatch.fnmatch(f, g) for g in r['files']) else None
    if k in ('rows', 'phrase'): return r if os.path.dirname(f) == r['dir'].rstrip('/') else None
    return r if r.get('file') == f else None

def why_missed(q, style):
    """놓친 까닭 — 무엇을 하면 잡을 수 있는지 가르는 데 씀"""
    if not q or q['v'] < shape.MIN_VER or q['d'] < shape.MIN_DAY: return '본 판이 적음(새 자료)'
    if style in ('멈춤', '옛 시각') and not (q.get('dl') if q['t'] == 'j' else q.get('lag', 9) <= 3): return '갱신 간격이 들쭉날쭉해 멈춤 기준이 없음'
    if style in ('빈칸', '끝줄 빈칸'): return '원래 비는 때가 있는 칸이거나 본 판이 적음'
    if style == '반쪽': return '줄 수가 원래 늘었다 줄었다 함'
    if style in ('빈 목록', '칸 사라짐', '0 이 됨'): return '원래 비거나 0 이 되는 때가 있는 칸'
    return '기준이 느슨함 — 다음 맞추기에서 조일 수 있는지 봄'

def loud(rules, today):
    """까닭마다 거짓으로 적혀 쉬는 중인 자료들 — plant() 이 셋을 넘으면 그 기준을 한 칸 푼다. out/ 은 docs/data/ 의 사본이라 하나로 센다
    (2027-01-02 사용자 승인: 그날 매주 시험이 q_attr.csv 한 가지를 둘로 세어 'seen' 과 'jump' 를 풀었고, 심은 고장을 54건 덜 잡게 됐다)"""
    o = {}
    for r in rules:
        for e in (r.get('ease') or []) if r['kind'] == 'shape' else ():
            if e['until'] >= today and not e['k'].endswith('|여럿'): o.setdefault(e['k'].split('|')[0], set()).add(e['k'].replace('|out/', '|docs/data/', 1))
    return o

def plant(repo, rev, home, now, rules, dry=False):
    """지난 4주를 다시 배우고 → 배우지 않은 마지막 주로 헛걸림을 보면서 기준을 한 칸씩 맞추고 → 살아 있는 자료마다 여러 방식으로 고장을 심어 몇 % 를 잡는지 잰다"""
    H = past(repo, rev, now); s = Snap(repo, rev, now); cal = shape.Cal(s.text('pkg/holidays_kr.json')); a, b = now - dt.timedelta(days=28), now - dt.timedelta(days=7)
    fd, fb = load(home, 'out/found.json', {}), load(home, 'feedback.json', {'items': []})['items']; bad = {x.get('id') for x in fb if x.get('verdict') == '거짓'}; ids = {r['id'] for r in rules if r['kind'] == 'shape'}
    T = lambda x: dt.datetime.strptime(x, '%Y-%m-%d %H:%M').replace(tzinfo=KST)
    off = [(x['id'].split('|', 2)[2], T(x['since']) - dt.timedelta(hours=2), T(x['closed']) if x.get('closed') else now) for x in (fd.get('items') or []) + (fd.get('closed') or []) if x.get('rule') in ids and x['id'] not in bad and not x['id'].endswith('|여럿')]
    before, prof = learned(H, a - dt.timedelta(days=1), b, cal, off), learned(H, a - dt.timedelta(days=1), now + dt.timedelta(minutes=1), cal, off); P = dict(shape.P0, **(PROF.get('P') or {}))
    # 고장 심기
    rnd = random.Random(now.date().toordinal()); hard = [r for r in rules if r['kind'] not in WIDE]; F, base = [], {x['id'] for x in run(s, hard)}
    for p, f in sorted(s.newest().items()):
        if p not in prof: continue
        t = s.text(f)
        for style in shape.STYLES[prof[p]['t']] if t else ():
            z = shape.plant(f, t, style, rnd)
            if z is None: continue
            n = [x for x in (narrow(r, f) for r in hard) if x]; hit = bool(n) and any(x['id'] not in base for x in run(Snap(repo, rev, now, patch={f: z}), n))
            F.append((p, f, style, shape.feat(f, z), hit))
    zero = lambda P: {p: {x for x, _ in shape.check(prof[p], FEAT[o], now, cal, P)} for p, (f, o) in H[-1][1].items() if p in prof and FEAT.get(o)}
    def caught(P):
        z = zero(P); return [h or bool({x for x, _ in shape.check(prof[p], x1, now, cal, P)} - z.get(p, set())) for p, f, st, x1, h in F]
    # 기준 맞추기 — 헛걸림이 하나도 늘지 않으면서 더 많이 잡는 쪽으로 한 번에 한 칸, 많아야 세 번
    n0, c0, moved = noise(H, before, b, cal, P), sum(caught(P)), []
    for _ in range(3):
        best = None
        for k, steps in shape.STEPS.items():
            i = min(range(len(steps)), key=lambda j: abs(steps[j] - P[k]))
            for j in (i - 1, i + 1):
                if not 0 <= j < len(steps) or steps[j] == P[k]: continue
                Q = dict(P, **{k: steps[j]}); c = sum(caught(Q))
                if c >= c0 + max(3, len(F) // 400) and (best is None or c > best[0]) and not noise(H, before, b, cal, Q) - n0: best = (c, k, steps[j])
        if not best: break
        moved.append({'k': best[1], 'from': P[best[1]], 'to': best[2], 'why': f'{c0} → {best[0]}건 잡음, 마지막 주 헛걸림 그대로'}); P[best[1]], c0 = best[2], best[0]
    for x, v in loud(rules, str(now.date())).items():                # 같은 까닭의 거짓이 자료 셋 넘게 나오면 그 기준을 한 칸 푼다
        k = WHAT_P.get(x); steps = shape.STEPS.get(k, ())
        if len(v) >= 3 and k and not any(m['k'] == k for m in moved):
            up = [z for z in steps if (z < P[k] if k in ('cut', 'small') else z > P[k])]
            if up: z = max(up) if k in ('cut', 'small') else min(up); moved.append({'k': k, 'from': P[k], 'to': z, 'why': f"'{x}' 거짓이 자료 {len(v)}가지에서 나옴"}); P[k] = z
    C = caught(P); n1 = noise(H, before, b, cal, P); tab = lambda key: sorted(([k, n, c] for k, (n, c) in _count((key(x), y) for x, y in zip(F, C)).items()), key=lambda v: -v[1])
    miss = {}
    for (p, f, st, _, _), ok in zip(F, C):
        if not ok: miss.setdefault((st, why_missed(prof.get(p), st)), []).append(f)
    at = now.strftime('%Y-%m-%d %H:%M'); old = load(home, 'out/plant.json', {}); row = {'at': at, 'n': len(F), 'caught': sum(C), 'by_rules': sum(h for *_, h in F), 'noise': len(n1), 'files': len(prof)}
    out = {'at': at, 'n': len(F), 'caught': sum(C), 'pct': round(100 * sum(C) / max(1, len(F)), 1), 'by_rules': row['by_rules'], 'files': len(prof), 'snaps': len({id(m) for _, m in H}), 'P': P, 'moved': moved,
           'style': tab(lambda x: x[2]), 'area': tab(lambda x: '/'.join(x[1].split('/')[:2]) if x[1].startswith('docs/') else x[1].split('/')[0])[:24], 'noise': [f'{x}|{p}' for x, p in sorted(n1)],
           'miss': [{'style': k[0], 'why': k[1], 'n': len(v), 'files': v[:6]} for k, v in sorted(miss.items(), key=lambda z: -len(z[1]))][:30],
           'history': ([h for h in old.get('history', []) if h['at'][:10] != at[:10]] + [row])[-60:]}
    if not dry:
        save(home, 'out/plant.json', out); head = {'note': "자료마다 '늘 그랬던 것'(shape.py 가 지난 4주 판에서 배움). GitHub 가 매주 새로 쓴다 — 손으로 고치지 않는다. P = 기준 숫자", 'learned': at, 'from': str(a.date()), 'snaps': out['snaps'], 'P': P}
        L = ',\n'.join(f'  {json.dumps(p, ensure_ascii=False)}: {json.dumps(prof[p], ensure_ascii=False, separators=(",", ":"))}' for p in sorted(prof))      # 자료마다 한 줄 — 무엇이 바뀌었는지 보이게
        open(os.path.join(home, D, 'profile.json'), 'w', encoding='utf-8').write(json.dumps(head, ensure_ascii=False, indent=1)[:-2] + ',\n "items": {\n' + L + '\n }\n}\n')
    return out

def _count(xs):
    o = {}
    for k, y in xs: v = o.setdefault(k, [0, 0]); v[0] += 1; v[1] += bool(y)
    return o

def due(home, now):
    """매주 토요일 03~08시 첫 실행에서 한 번(이틀 안에 이미 했으면 건너뜀). 여드레 넘게 못 했으면 요일과 상관없이 같은 시각대에"""
    o = load(home, 'out/plant.json', {})
    if not o: return True
    gap = now - dt.datetime.strptime(o['at'], '%Y-%m-%d %H:%M').replace(tzinfo=KST)
    return 3 <= now.hour <= 8 and (gap.days >= 8 or (now.isoweekday() == 6 and gap >= dt.timedelta(days=2)))


# ── 배운 점의 '찾는 꼴' ────────────────────────────────────────
def spots(root, f, files):
    """찾는 꼴 하나 → {파일: [줄 번호]}. f = {re, files, not(그 줄에 있으면 뺌), with(파일에 있어야 함), multi(여러 줄에 걸친 꼴), after_not(바로 뒤 400자에 있으면 뺌), inside(걸린 글 안에 있어야 함)}"""
    out = {}; rx = re.compile(f['re'], re.S if f.get('multi') else 0)
    for p in files:
        if p.startswith('ops/evolve/') or not any(fnmatch.fnmatch(p, g) for g in f['files']): continue
        try: t = open(os.path.join(root, p), encoding='utf-8', errors='replace').read()
        except OSError: continue
        if f.get('with') and not re.search(f['with'], t): continue
        if f.get('multi'):
            hit = [t.count('\n', 0, m.start()) + 1 for m in rx.finditer(t) if (not f.get('inside') or re.search(f['inside'], m.group(0))) and not (f.get('not') and re.search(f['not'], m.group(0)))
                   and not (f.get('after_not') and re.search(f['after_not'], t[m.end():m.end() + 400]))]
        else: hit = [n for n, l in enumerate(t.split('\n'), 1) if rx.search(l) and not l.lstrip().startswith('#') and not (f.get('not') and re.search(f['not'], l))]
        if hit: out[p] = hit
    return out

def code(root, lessons):
    """배운 점의 꼴이 코드에 새로 생겼나 — 이미 보고 괜찮다고 했거나 대기열에 올린 수(base)보다 많은 파일만"""
    files = [x for x in subprocess.run(['git', '-C', root, 'ls-files'], capture_output=True, text=True).stdout.split('\n') if x]; new, left = [], []
    for l in lessons:
        if not l.get('find'): continue
        h = spots(root, l['find'], files); base = l.get('base') or {}
        for p, ns in sorted(h.items()):
            if len(ns) > base.get(p, 0): new.append({'lesson': l['id'], 'at': f"{p}:{ns[-1]}", 'n': len(ns), 'base': base.get(p, 0), 'say': l['say'], 'fix': l.get('fix', '')})
        left.append({'lesson': l['id'], 'now': sum(map(len, h.values())), 'files': len(h), 'base': sum(base.values())})
    return new, left


# ── 재기 ──────────────────────────────────────────────────────
def measure(home, now):
    """사건 장부(incidents.json)와 대기열로 찾는 시간·고치는 시간·되풀이·규칙이 생긴 비율을 잰다"""
    I = load(home, 'incidents.json', {'items': []})['items']; rules = {r['id'] for r in load(home, 'rules.json', {'rules': []})['rules']}
    try: Q = json.load(open(os.path.join(home, 'ops', 'upgrade_queue.json'), encoding='utf-8'))['items']
    except (OSError, ValueError): Q = []
    again = lambda x: bool(x.get('again')) and not str(x['again']).strip().startswith('없음')      # '없음(처음)'이라고 적은 줄은 되풀이가 아님(2026-12-28 고침 — 그 전에는 두 줄이 더 세어짐)
    med = lambda xs: round(statistics.median(xs), 1) if xs else None
    p90 = lambda xs: round(sorted(xs)[max(0, -(-9 * len(xs) // 10) - 1)], 1) if xs else None
    P = lambda x: dt.datetime.strptime(str(x)[:16], '%Y-%m-%d %H:%M')
    fix = {}
    for x in Q:
        if x.get('kind') == '고장' and x.get('status') == 'done':
            try: fix.setdefault(x.get('risk') or '?', []).append((P(x['updated']) - P(x['created'])).total_seconds() / 3600)
            except (ValueError, KeyError): pass
    late = [x['late_h'] for x in I if x.get('late_h') is not None]; slow = [x for x in I if (x.get('late_h') or 0) > 4]
    wk = {}
    for x in I:
        d = day(x.get('found')); 
        if d: wk.setdefault((d - dt.timedelta(days=d.weekday())).isoformat(), []).append(x)
    return {'at': now.strftime('%Y-%m-%d %H:%M'), 'incidents': len(I), 'detect_h': {'median': med(late), 'p90': p90(late), 'n': len(late), 'over_24h': sum(x > 24 for x in late)},
            'fix_h': {k: {'median': med(v), 'n': len(v)} for k, v in sorted(fix.items())}, 'again': sum(map(again, I)), 'slow': len(slow), 'slow_with_rule': sum(x.get('rule') in rules for x in slow),
            'by_week': [{'week': k, 'n': len(v), 'detect_median_h': med([x['late_h'] for x in v if x.get('late_h') is not None]), 'again': sum(map(again, v))} for k, v in sorted(wk.items())]}


# ── 실행 ──────────────────────────────────────────────────────
def load(root, name, default):
    try: return json.load(open(os.path.join(root, D, name), encoding='utf-8'))
    except FileNotFoundError: return default

def known(home, got, s=None):
    """이미 대기열에 올린 것(known.json) 표시. 대기열에서 '끝'이 된 번호인데 아직 걸리면 '끝났다는데 아직 걸림'으로 바꿈 — 고친 쪽 말고 자료가 확인하는 자리.
    2026-12-28 사용자 승인 U-1227-3 (가): 고친 때(updated)가 그 자료의 마지막 판보다 늦으면 아직 확인할 새 자료가 없는 것 — '확인 대기'(wait)로 두고 다시 열지 않음"""
    K = load(home, 'known.json', {'items': []})['items']
    try: st = {x['id']: x for x in json.load(open(os.path.join(home, 'ops', 'upgrade_queue.json'), encoding='utf-8'))['items']}
    except (OSError, ValueError): st = {}
    def last(x):                                                        # 그 자료를 마지막으로 새로 쓴 때
        if x.get('seen'): return x['seen']
        t = s.mtime(x.get('file') or x['id'].split('|', 1)[1]) if s else None; return f'{t:%Y-%m-%d %H:%M}' if t else ''
    out = []
    for x in got:
        ks = [k for k in K if k['id'] == x['id'] or k['id'] == x['rule'] + '|*']
        if not ks: out.append({}); continue
        k = next((k for k in ks if st.get(k['ref'], {}).get('status') not in ('done', 'withdrawn')), None) or max(ks, key=lambda k: str(st.get(k['ref'], {}).get('updated') or ''))      # 번호가 여럿이면 아직 안 끝난 것, 모두 끝났으면 마지막에 끝난 것으로 봄
        q = st.get(k['ref'], {}); up = str(q.get('updated') or '')[:16]; t = last(x) if q.get('status') in ('done', 'withdrawn') else ''
        out.append({'known': k['ref']} if q.get('status') not in ('done', 'withdrawn') else {'known': k['ref'], 'wait': '고친 뒤 새 자료가 아직 없음'} if t and up > t else {'reopen': f"{k['ref']} 은 끝났다고 적혔는데 아직 걸림"})
    return out

def save(root, name, obj):
    p = os.path.join(root, D, name); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w', encoding='utf-8').write(json.dumps(obj, ensure_ascii=False, indent=1) + '\n')

def main(a):
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    root, rev, dry = opt('--repo', '.'), opt('--rev', 'HEAD'), '--dry' in a
    home = opt('--home', root)          # rules.json 등이 있는 저장소(보통 --repo 와 같음)
    now = dt.datetime.strptime(opt('--now'), '%Y-%m-%d %H:%M').replace(tzinfo=KST) if opt('--now') else dt.datetime.now(KST)
    rf, cf = load(home, 'rules.json', {'rules': []}), load(home, 'cases.json', {'cases': []}); cmd = a[0]; at = now.strftime('%Y-%m-%d %H:%M')
    PROF.update(load(home, 'profile.json', {}))
    if cmd == 'check':
        s = Snap(root, rev, now)
        try: warm(root, [(rev, f) for f in files_of(s, rf['rules'])])
        except Exception as e: print('한 번에 받기 실패 — 하나씩 받음', type(e).__name__)
        got = run(s, rf['rules']); pl = load(home, 'out/plant.json', {})
        if pl.get('at') and (now - dt.datetime.strptime(pl['at'], '%Y-%m-%d %H:%M').replace(tzinfo=KST)).days >= 10:      # 감시가 스스로를 봄 — 매주 할 일이 열흘 넘게 안 됨
            got.append({'id': 'plant|밀림', 'rule': 'plant', 'say': f"매주 고장 심기가 {pl['at'][:10]} 뒤로 없음 — 배운 모양이 낡고 있음(ops-evolve 의 '매주 고장 심기' 단계 기록 확인)"})
        if any(r['kind'] == 'runs' for r in rf['rules']):                  # 실행 목록이 묵으면 실행 기록 규칙이 조용히 아무것도 안 보게 됨 — 그것도 발견으로 남김
            hr, RL = runlog.now_list(s); print('실행 목록을 읽지 못함 — 이번에는 실행 기록 규칙을 보지 않음' if hr is None else f'실행 목록 {len(RL)}건({hr * 60:.0f}분 전 것)')
            if hr is not None and hr > runlog.OLD_H: got.append({'id': 'runs|목록 묵음', 'rule': 'runs', 'say': f"실행 목록(hub-data 의 runs.json)이 {(now - dt.timedelta(hours=hr)):%m/%d %H:%M} 것 — 실행 기록 규칙이 보지 못하고 있음(ops-hub 확인)"})
        old = load(home, 'out/found.json', {}); was = {x['id']: x for x in old.get('items', [])}
        head = (s.git('rev-parse', rev) or '').strip()                   # 처음 걸린 때의 커밋 — 거짓으로 판정되면 그 판으로 기준을 맞춘다(settle)
        items = [dict(x, since=was.get(x['id'], {}).get('since', at), rev=was[x['id']].get('rev') if x['id'] in was else head, **k) for x, k in zip(got, known(home, got, s))]
        gone = [dict(x, closed=at) for k, x in was.items() if k not in {y['id'] for y in items}]
        print(f"[조용한 고장 찾기] {at} · 규칙 {len(rf['rules'])}개 · 걸린 것 {len(items)} · 새로 {len([x for x in items if x['id'] not in was])} · 풀린 것 {len(gone)}")
        for x in items: print('  -', x['say'], f"(이미 아는 것: {x['known']}{' · ' + x['wait'] if x.get('wait') else ''})" if x.get('known') else x.get('reopen', ''))
        fresh = [x for x in items if not x.get('known') and (x['id'] not in was or was[x['id']].get('known'))]      # 번호 없이 새로 걸렸거나, 끝났다던 것이 다시 걸림
        if os.environ.get('GITHUB_OUTPUT'): open(os.environ['GITHUB_OUTPUT'], 'a').write(f"wake={'yes' if fresh else 'no'}\n")
        tag = lambda x: (x.get('known'), x.get('reopen'), x.get('wait')); same = {x['id']: tag(x) for x in items} == {k: tag(x) for k, x in was.items()}
        if not dry and not (same and old): save(home, 'out/found.json', {'at': at, 'rules': len(rf['rules']), 'items': items, 'closed': (gone + old.get('closed', []))[:120]})
    elif cmd == 'replay':
        res = replay(root, rf['rules'], cf['cases']); sc = score(res)
        print('[지난 사건 다시 풀기]', json.dumps(sc, ensure_ascii=False))
        for r in res:
            if r.get('err') or r['miss'] or r['false']: print('  -', r['id'], r.get('err') or f"놓침 {r['miss']} · 딴 규칙 {r['false']} {r['say']}")
        if not dry:
            o = load(home, 'out/score.json', {}); h = [x for x in o.get('history', []) if x['at'][:10] != at[:10]] + [{'at': at, 'rules': len(rf['rules']), **sc}]
            save(home, 'out/score.json', {'at': at, 'score': sc, 'detail': res, 'history': h[-120:]})
        return 1 if red(res, rf['rules']) else 0
    elif cmd == 'gate':
        cd, fb, sd = load(home, 'cand.json', {'cands': []}), load(home, 'feedback.json', {'items': []}), load(home, 'out/settled.json', {'done': {}})
        log = settle(root, now, rf['rules'], cf['cases'], fb['items'], load(home, 'out/found.json', {}), sd['done'])
        log += gate(root, rev, now, rf['rules'], cf['cases'], cd['cands'], fb['items'], sd['done'])
        print(f'[규칙 후보 시험] {at} · 본 것 {len(log)}'); [print('  -', x['id'], x['do'], x['why']) for x in log]
        if log and not dry:
            save(home, 'rules.json', rf); save(home, 'cases.json', cf); save(home, 'cand.json', cd); save(home, 'out/settled.json', sd)
            g = load(home, 'out/gate_log.json', {'log': []}); save(home, 'out/gate_log.json', {'log': ([dict(x, at=at) for x in log] + g['log'])[:200]})
    elif cmd == 'code':
        new, left = code(root, load(home, 'lessons.json', {'lessons': []})['lessons']); ext = {}
        if opt('--ext'):                       # 다른 검사 도구의 결과(actionlint · ruff · zizmor 의 JSON)
            for k in ('actionlint', 'ruff', 'zizmor'):
                try: ext[k] = json.load(open(os.path.join(opt('--ext'), k + '.json'), encoding='utf-8')) or []
                except (OSError, ValueError) as e: ext[k] = None; print(f'{k} 결과를 읽지 못함: {type(e).__name__}')
        err = [f"{x.get('filepath')}:{x.get('line')} {x.get('message')}"[:200] for x in ext.get('actionlint') or []] + [f"{str(x.get('filename')).split('/kospi-dashboard/')[-1]}:{(x.get('location') or {}).get('row')} {x.get('code')} {x.get('message')}"[:200] for x in ext.get('ruff') or []]
        ziz = {}
        for x in ext.get('zizmor') or []: ziz[x.get('ident')] = ziz.get(x.get('ident'), 0) + 1
        print(f"[코드 검사] 배운 점의 꼴이 새로 생긴 곳 {len(new)} · 문법·이름 오류 {len(err)} · 보안 살핌 {json.dumps(ziz, ensure_ascii=False)}")
        for x in new[:20]: print('  -', x['lesson'], x['at'], f"({x['base']} → {x['n']})", x['say'], '→', x['fix'])
        for x in err[:20]: print('  -', x)
        old = load(home, 'out/code.json', {}); cur = {'new': new, 'errors': err[:50], 'left': left, 'zizmor': ziz, 'tools': {k: v is not None for k, v in ext.items()}}
        if not dry and {k: old.get(k) for k in cur} != cur: save(home, 'out/code.json', {'at': at, **cur})
        return 1 if new or err else 0
    elif cmd == 'plant':
        if '--if-due' in a and not due(home, now): print('[고장 심기] 이번 주 몫은 이미 했거나 아직 때가 아님(토요일 03~08시 첫 실행)'); return 0
        o = plant(root, rev, home, now, rf['rules'], dry); r = lambda x: f"{x}/{o['n']}({x / max(1, o['n']) * 100:.0f}%)"
        print(f"[고장 심기] {at} · 살아 있는 자료 {o['files']}가지에 심은 고장 {o['n']}개 · 잡음 {r(o['caught'])} · 손으로 만든 규칙만으로는 {r(o['by_rules'])} · 마지막 주 정상 판에서 걸린 것 {len(o['noise'])}가지")
        for x in o['moved']: print(f"  기준 바꿈 {x['k']} {x['from']} → {x['to']} — {x['why']}")
        for k, n, c in o['style']: print(f'  - {k}: {c}/{n}')
        for x in o['noise']: print('  · 정상 판에서 걸림:', x)
    elif cmd == 'measure':
        m = measure(home, now); print('[재기]', json.dumps(m, ensure_ascii=False))
        old = load(home, 'out/measure.json', {})
        if not dry and {k: v for k, v in old.items() if k != 'at'} != {k: v for k, v in m.items() if k != 'at'}: save(home, 'out/measure.json', m)
    else: print(__doc__); return 2
    return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:] or ['']))

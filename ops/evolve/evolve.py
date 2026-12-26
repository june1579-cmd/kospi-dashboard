# -*- coding: utf-8 -*-
"""ops/evolve/evolve.py — 진화 장치(2026-12-24 사용자 지시 "에이전트를 진화시키고 자동으로 성장하고 문제점 빠르게 찾고 스스로 답을 찾고 안정적인 운영").

왜: 실행이 '성공'으로 끝났는데 값·뜻이 틀린 '조용한 고장'은 감시(watchdog.py)에 잡히지 않아, 하루 한 번 도는 Claude 점검이 며칠 뒤에 찾았다.
무엇: ① 지난 사건에서 만든 규칙(rules.json)으로 저장소의 값 파일을 한 시간마다 본다 ② 규칙은 지난 사건의 실제 파일(커밋)을 다시 풀어 보는 시험(cases.json)으로 채점한다
      ③ 새 규칙 후보(cand.json)는 시험을 통과한 것만 스스로 rules.json 에 들어가고, 거짓이 두 번 이상이고 맞음보다 많은 규칙은 스스로 빠진다 ④ 배운 점(lessons.json)의 '찾는 꼴'이 코드에 다시 나오는지 본다.
안 하는 것: 비밀값·KRX·한국투자 접속 없음 · 화면·계산·신호·기준을 바꾸지 않음 · 카카오톡·알림함 글 없음(결과 파일만 — 수리·업그레이드 에이전트가 읽음) · 규칙은 정해진 꼴(아래 KINDS)의 값만 받고 코드를 실행하지 않는다.

사용: python3 ops/evolve/evolve.py check            지금 main 을 규칙으로 봄 → out/found.json(목록이 바뀐 때만 씀)
      python3 ops/evolve/evolve.py replay           지난 사건 다시 풀기 → out/score.json
      python3 ops/evolve/evolve.py gate             후보 시험 → 통과한 것만 rules.json·cases.json 에 넣음, 거짓이 쌓인 규칙은 뺌
      python3 ops/evolve/evolve.py code             배운 점의 '찾는 꼴'이 코드에 새로 생겼나 → out/code.json(--ext <폴더> = 다른 검사 도구 결과도 함께)
      python3 ops/evolve/evolve.py measure          찾는 시간·고치는 시간·되풀이·규칙이 생긴 비율 → out/measure.json
옵션: --repo <git 폴더>(기본 .)  --rev <커밋>(기본 HEAD)  --now 'YYYY-MM-DD HH:MM'(한국 시각)  --dry(파일을 쓰지 않음)  --home <규칙이 있는 저장소>(시험용)
파일 설명·고치는 법은 ops/evolve/README.md.
"""
import csv, datetime as dt, fnmatch, io, json, os, re, statistics, subprocess, sys

KST = dt.timezone(dt.timedelta(hours=9))
D = 'ops/evolve/'
EMPTY = ('', 'nan', 'NaN', 'None', 'null')


# ── 저장소 한 시점 ─────────────────────────────────────────────
class Snap:
    """커밋 하나를 그 시각의 저장소로 읽는다(작업 폴더를 고치지 않음). patch = 시험 때 갈아 끼우는 파일 {길: 글 또는 None(없는 셈)}"""
    def __init__(s, repo, rev, now, patch=None, refs=None):
        s.repo, s.rev, s.now, s.patch, s._h, s.refs = repo, rev, now, patch or {}, {}, refs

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
    g = lambda *a, inp=None, env=None: subprocess.run(['git', '-C', repo, *a], input=inp, capture_output=True, env=env, timeout=600)
    by, oid = {}, set()
    for rev, f in want: by.setdefault(rev, set()).add(f)
    for rev, fs in by.items():
        for l in g('ls-tree', rev, *sorted(fs)).stdout.decode('utf-8', 'replace').split('\n'):
            c = l.split()
            if len(c) >= 3 and c[1] == 'blob': oid.add(c[2])
    if not oid: return 0
    have = set(g('cat-file', '--batch-all-objects', '--unordered', '--batch-check=%(objectname)').stdout.decode().split())
    miss = sorted(oid - have)
    if miss: g('-c', 'fetch.negotiationAlgorithm=noop', 'fetch', 'origin', '--no-tags', '--no-write-fetch-head', '--recurse-submodules=no', '--filter=blob:none', '--stdin', inp='\n'.join(miss).encode())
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
    """자료 점검의 같은 주의·오류가 오래 그대로(알림은 나갔는데 아무도 안 고침)"""
    first, last = {}, None
    for at, t in s.hist(r['file'], r['hours'] + 12):
        try: d = json.loads(t)
        except ValueError: continue
        cur = {x.get('key'): f"{x.get('status')} {x.get('name')}" for x in d.get('issues', []) if x.get('status') in r.get('status', ['오류', '주의'])}
        first = {k: first.get(k, at) for k in cur}; last = cur
    return [(k, f"자료 점검 '{last[k]}' 이 {(s.now - a).total_seconds() / 3600:.0f}시간째 그대로(첫 표시 {a:%m/%d %H:%M})") for k, a in sorted(first.items()) if (s.now - a).total_seconds() >= r['hours'] * 3600]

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

KINDS = {'weekday': k_weekday, 'blank': k_blank, 'age': k_age, 'gap': k_gap, 'persist': k_persist, 'level2': k_level2, 'rows': k_rows, 'slots': k_slots, 'phrase': k_phrase, 'json': k_json}
NEED = {'weekday': ('files',), 'blank': ('file', 'date', 'cols'), 'age': ('items',), 'gap': ('file', 'date'), 'persist': ('file', 'hours'), 'level2': ('file', 'n'), 'rows': ('dir', 'ts'), 'slots': ('dir',), 'phrase': ('dir', 'find', 'say_word'), 'json': ('files',)}


def run(s, rules):
    """규칙마다 한 번씩. 규칙이 스스로 멈추면 그것도 발견으로 남긴다(조용히 넘어가지 않음)"""
    out = []
    for r in rules:
        try:
            for key, say in KINDS[r['kind']](s, r): out.append({'id': f"{r['id']}|{key}", 'rule': r['id'], 'say': say})
        except Exception as e:
            out.append({'id': f"{r['id']}|규칙 오류", 'rule': r['id'], 'say': f'규칙이 돌지 못함: {type(e).__name__} {str(e)[:100]}'})
    return out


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
    """cases 마다 그때 저장소에서 규칙을 돌려 want(걸려야 하는 규칙)와 견준다"""
    res, S = [], {}
    for c in cases:
        s = S[c['id']] = Snap(repo, c['rev'], dt.datetime.strptime(c['now'], '%Y-%m-%d %H:%M').replace(tzinfo=KST), refs=c.get('refs') or {})
    try: warm(repo, [(c['rev'], f) for c in cases for f in files_of(S[c['id']], rules)])
    except Exception as e: print('한 번에 받기 실패 — 하나씩 받음', type(e).__name__)
    for c in cases:
        s = S[c['id']]
        if s.git('cat-file', '-e', c['rev'] + '^{commit}') is None: res.append({'id': c['id'], 'err': '커밋을 찾을 수 없음'}); continue
        if c.get('break'): s.patch = breaks(s, c['break'])
        got = run(s, rules); g = {x['rule'] for x in got}; w = set(c.get('want', []))
        res.append({'id': c['id'], 'kind': '망가뜨리기' if c.get('break') else ('사건' if c.get('from') else '정상'), 'miss': sorted(w - g), 'false': sorted(g - w), 'say': [x['say'] for x in got if x['rule'] not in w][:3]})
    return res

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

def gate(repo, rev, now, rules, cases, cands, fb):
    log = []
    # 거짓이 쌓인 규칙 빼기
    for r in list(rules):
        v = [x.get('verdict') for x in fb if x.get('rule') == r['id'] and (now.date() - (day(x.get('at')) or now.date())).days <= 30]
        if v.count('거짓') >= 2 and v.count('거짓') > v.count('맞음'):
            rules.remove(r); log.append({'id': r['id'], 'do': '뺌', 'why': f"30일 안에 거짓 {v.count('거짓')} · 맞음 {v.count('맞음')}", 'rule': r})
    for c in cands:
        if c.get('status') not in (None, '', 'waiting'): continue
        r = c.get('rule') or {}; own = c.get('cases') or []
        if not r and own:                                                                        # 규칙 없이 판만 더하기(정상 판·헛걸림 판): 지금 규칙 모두로 풀어 기대와 같을 때만
            bad = [x['id'] for x in replay(repo, rules, own) if x.get('err') or x['miss'] or x['false']]; why = f"지금 규칙으로 풀면 기대와 다름: {', '.join(bad[:4])}" if bad else ''
            c['status'], c['why'], c['checked'] = ('failed' if why else 'passed'), why, now.strftime('%Y-%m-%d %H:%M')
            if not why: cases += [x for x in own if x['id'] not in {y['id'] for y in cases}]
            log.append({'id': ' · '.join(x['id'] for x in own)[:120], 'do': '판 넣음' if not why else '판 못 넣음', 'why': why}); continue
        why = valid(r)
        if not why and not any(r['id'] in x.get('want', []) for x in own): why = '이 규칙이 걸려야 하는 사건 판(cases)이 없음'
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
            'fix_h': {k: {'median': med(v), 'n': len(v)} for k, v in sorted(fix.items())}, 'again': sum(bool(x.get('again')) for x in I), 'slow': len(slow), 'slow_with_rule': sum(x.get('rule') in rules for x in slow),
            'by_week': [{'week': k, 'n': len(v), 'detect_median_h': med([x['late_h'] for x in v if x.get('late_h') is not None]), 'again': sum(bool(x.get('again')) for x in v)} for k, v in sorted(wk.items())]}


# ── 실행 ──────────────────────────────────────────────────────
def load(root, name, default):
    try: return json.load(open(os.path.join(root, D, name), encoding='utf-8'))
    except FileNotFoundError: return default

def known(home, got):
    """이미 대기열에 올린 것(known.json) 표시. 대기열에서 '끝'이 된 번호인데 아직 걸리면 '끝났다는데 아직 걸림'으로 바꿈 — 고친 쪽 말고 자료가 확인하는 자리"""
    K = load(home, 'known.json', {'items': []})['items']
    try: st = {x['id']: x.get('status') for x in json.load(open(os.path.join(home, 'ops', 'upgrade_queue.json'), encoding='utf-8'))['items']}
    except (OSError, ValueError): st = {}
    out = []
    for x in got:
        k = next((k for k in K if k['id'] == x['id'] or k['id'] == x['rule'] + '|*'), None)
        out.append({} if not k else {'known': k['ref']} if st.get(k['ref']) not in ('done', 'withdrawn') else {'reopen': f"{k['ref']} 은 끝났다고 적혔는데 아직 걸림"})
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
    if cmd == 'check':
        s = Snap(root, rev, now)
        try: warm(root, [(rev, f) for f in files_of(s, rf['rules'])])
        except Exception as e: print('한 번에 받기 실패 — 하나씩 받음', type(e).__name__)
        got = run(s, rf['rules']); old = load(home, 'out/found.json', {}); was = {x['id']: x for x in old.get('items', [])}
        items = [dict(x, since=was.get(x['id'], {}).get('since', at), **k) for x, k in zip(got, known(home, got))]
        gone = [dict(x, closed=at) for k, x in was.items() if k not in {y['id'] for y in items}]
        print(f"[조용한 고장 찾기] {at} · 규칙 {len(rf['rules'])}개 · 걸린 것 {len(items)} · 새로 {len([x for x in items if x['id'] not in was])} · 풀린 것 {len(gone)}")
        for x in items: print('  -', x['say'], f"(이미 아는 것: {x['known']})" if x.get('known') else x.get('reopen', ''))
        fresh = [x for x in items if not x.get('known') and (x['id'] not in was or was[x['id']].get('known'))]      # 번호 없이 새로 걸렸거나, 끝났다던 것이 다시 걸림
        if os.environ.get('GITHUB_OUTPUT'): open(os.environ['GITHUB_OUTPUT'], 'a').write(f"wake={'yes' if fresh else 'no'}\n")
        tag = lambda x: (x.get('known'), x.get('reopen')); same = {x['id']: tag(x) for x in items} == {k: tag(x) for k, x in was.items()}
        if not dry and not (same and old): save(home, 'out/found.json', {'at': at, 'rules': len(rf['rules']), 'items': items, 'closed': (gone + old.get('closed', []))[:40]})
    elif cmd == 'replay':
        res = replay(root, rf['rules'], cf['cases']); sc = score(res)
        print('[지난 사건 다시 풀기]', json.dumps(sc, ensure_ascii=False))
        for r in res:
            if r.get('err') or r['miss'] or r['false']: print('  -', r['id'], r.get('err') or f"놓침 {r['miss']} · 딴 규칙 {r['false']} {r['say']}")
        if not dry:
            o = load(home, 'out/score.json', {}); h = [x for x in o.get('history', []) if x['at'][:10] != at[:10]] + [{'at': at, 'rules': len(rf['rules']), **sc}]
            save(home, 'out/score.json', {'at': at, 'score': sc, 'detail': res, 'history': h[-120:]})
        return 0 if all(not r.get('err') and not r['miss'] and not (r['kind'] == '정상' and r['false']) for r in res) else 1
    elif cmd == 'gate':
        cd, fb = load(home, 'cand.json', {'cands': []}), load(home, 'feedback.json', {'items': []}); log = gate(root, rev, now, rf['rules'], cf['cases'], cd['cands'], fb['items'])
        print(f'[규칙 후보 시험] {at} · 본 것 {len(log)}'); [print('  -', x['id'], x['do'], x['why']) for x in log]
        if log and not dry:
            save(home, 'rules.json', rf); save(home, 'cases.json', cf); save(home, 'cand.json', cd)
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
    elif cmd == 'measure':
        m = measure(home, now); print('[재기]', json.dumps(m, ensure_ascii=False))
        old = load(home, 'out/measure.json', {})
        if not dry and {k: v for k, v in old.items() if k != 'at'} != {k: v for k, v in m.items() if k != 'at'}: save(home, 'out/measure.json', m)
    else: print(__doc__); return 2
    return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:] or ['']))

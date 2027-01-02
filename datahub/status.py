# -*- coding: utf-8 -*-
"""datahub/status.py — 자료 수집 현황 계산(2026-12-08 추가, 사용자 요청 "수집되어 있는·수집되는 중인 모든 자료 조사 → 자료 수집 대시보드·웹판 실시간").
GitHub 가 돌린다(.github/workflows/datahub.yml). Claude 를 쓰지 않는다. 숫자만 모으고 판단(정상·늦음·멈춤)은 웹판(docs/datahub/judge.js)이 지금 시각으로 한다.

하는 일
  1 datahub/registry.json 의 자료마다: 파일 수·크기, 자료 안의 처음·마지막 날짜(시각), 날짜 수, 빠진 거래일, 같은 날짜 되풀이
  2 워크플로마다: 예약 식, 마지막 실행·마지막 성공, 최근 24시간 성공·실패 수, 지금 돌고 있는 실행
  3 가지(branch)마다 마지막 커밋 시각·파일 수·크기
  4 PC 분봉 수집기: 마지막 알림(pc-notify 실행 기록의 글), 금투협 PC 사본 시각
  5 Claude 예약 작업: ops/out/claude_tasks.json(업그레이드 에이전트가 적어 둔 것) 요약
결과: <OUT>/status.json(웹판이 읽음) · <OUT>/cache.json(파일 지문별 읽은 결과 — 바뀐 파일만 다시 읽으려고)
지키는 것: KRX·금투협·한국투자를 부르지 않는다. 비밀값을 읽지 않는다(GitHub 가 준 실행 토큰만). kis-token 가지의 토큰 파일은 열지 않는다(갱신 시각만).
          다른 가지의 파일은 공개 주소(raw.githubusercontent.com)로 읽기만 한다. 값을 추정으로 채우지 않는다 — 못 읽으면 err 에 적는다.
"""
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zipfile

KST = dt.timezone(dt.timedelta(hours=9))
UTC = dt.timezone.utc
REPO = os.environ.get('GITHUB_REPOSITORY', 'june1579-cmd/kospi-dashboard')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import ghread  # noqa: E402  공개 주소로 못 읽을 때의 예비 길(2027-01-02)
OUT = os.environ.get('DATAHUB_OUT') or os.path.join(ROOT, '_datahub_out')
NOW = dt.datetime.now(UTC)
ERRS = []
API_CALLS = [0]
NEVER_OPEN = {('kis-token', 'token.json')}   # 암호화된 토큰 — 내용을 읽지 않는다
DATE_COLS = ['date', '날짜', '일자', 'TRD_DD', 'BAS_DD', 'session', 'base_date', 'made_kst', 'ts', 'asof', 't', '기준일']
CSV_MAX_ROWS = 6_000_000


def kst(d):
    return d.astimezone(KST).strftime('%Y-%m-%d %H:%M') if d else None


def iso(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None


def gh(path, binary=False, timeout=90):
    """GitHub API(gh CLI). 일시 오류면 두 번 더."""
    for i in range(3):
        API_CALLS[0] += 1
        try:
            r = subprocess.run(['gh', 'api', path], capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            if i < 2: time.sleep(10 * (i + 1)); continue
            raise RuntimeError(f'시간 초과: {path}')
        if r.returncode == 0:
            return r.stdout if binary else json.loads(r.stdout.decode('utf-8'))
        msg = (r.stderr or r.stdout).decode('utf-8', 'replace').strip()
        low = msg.lower()
        if i < 2 and ('http 5' in low or 'timeout' in low or 'connection' in low): time.sleep(10 * (i + 1)); continue
        raise RuntimeError(f'{path}: {msg[:160]}')


def raw(br, path, timeout=120):
    url = f"https://raw.githubusercontent.com/{REPO}/{urllib.parse.quote(br, safe='')}/{urllib.parse.quote(path)}"
    for i in range(3):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r: return r.read()
        except Exception as ex:
            if i == 2 or getattr(ex, 'code', 0) == 404:      # 2027-01-02: 공개 주소로 안 되면(없음 404 는 바로) 실행 토큰으로 한 번 더 — ghread.py
                try: return ghread.api(br, path, timeout)
                except Exception: pass
            if i == 2: raise RuntimeError(f'{br}:{path} 읽기 실패 — {str(ex)[:80]}')
            time.sleep(4 * (i + 1))


def read_blob(br, path):
    if (br, path) in NEVER_OPEN: raise RuntimeError('열지 않는 파일')
    if br == 'main':
        with open(os.path.join(ROOT, path), 'rb') as f: return f.read()
    return raw(br, path)


# ───────────────────────── 날짜 읽기
RE_D1 = re.compile(r'^(\d{4})[-/](\d{2})[-/](\d{2})(?:[ T](\d{2}):?(\d{2})(?::?(\d{2}))?)?')
RE_D2 = re.compile(r'^(\d{4})(\d{2})(\d{2})$')
RE_T = re.compile(r'^(\d{2}):?(\d{2})(?::?(\d{2}))?$')


def parse_dt(v):
    """값 → ('YYYY-MM-DD', 'HH:MM' 또는 None). 날짜가 아니면 (None, None)."""
    if v is None: return None, None
    if isinstance(v, dt.datetime): return v.strftime('%Y-%m-%d'), (v.strftime('%H:%M') if (v.hour or v.minute) else None)
    if isinstance(v, dt.date): return v.isoformat(), None
    s = str(v).strip()
    m = RE_D1.match(s)
    if m and '1990' <= m.group(1) <= '2100' and '01' <= m.group(2) <= '12':
        return f'{m.group(1)}-{m.group(2)}-{m.group(3)}', (f'{m.group(4)}:{m.group(5)}' if m.group(4) else None)
    m = RE_D2.match(s)
    if m and '1990' <= m.group(1) <= '2100' and '01' <= m.group(2) <= '12' and '01' <= m.group(3) <= '31':
        return f'{m.group(1)}-{m.group(2)}-{m.group(3)}', None
    return None, None


def name_date(name):
    m = re.search(r'(20\d{2})-?(\d{2})-?(\d{2})', name)
    return f'{m.group(1)}-{m.group(2)}-{m.group(3)}' if m else None


def csv_probe(data, name, col=None):
    """CSV(또는 .gz) → 처음·마지막 날짜, 마지막 시각, 날짜 목록, 줄 수."""
    if name.endswith('.gz'): data = gzip.decompress(data)
    text = io.TextIOWrapper(io.BytesIO(data), encoding='utf-8-sig', errors='replace', newline='')
    rd = csv.reader(text)
    try: head = next(rd)
    except StopIteration: return dict(rows=0, err='빈 파일')
    hl = [h.strip() for h in head]
    idx = None; tidx = None
    if col and col in hl: idx = hl.index(col)
    if idx is None:
        for c in DATE_COLS:
            if c in hl: idx = hl.index(c); break
    for c in ('time', 'bar_kst', 'last_t'):
        if c in hl: tidx = hl.index(c); break
    fdate = name_date(os.path.basename(name))
    dates = set(); rows = 0; last = None; lt = None; first_row = True; time_only = False
    for row in rd:
        if not row: continue
        rows += 1
        if rows > CSV_MAX_ROWS: break
        if first_row:
            first_row = False
            if idx is not None:
                d, _ = parse_dt(row[idx] if idx < len(row) else None)
                if d is None and RE_T.match((row[idx] if idx < len(row) else '').strip()) and fdate: time_only = True
                elif d is None: idx = None
            if idx is None and not time_only:
                for i, c in enumerate(row):
                    if parse_dt(c)[0]: idx = i; break
            if idx is None and not time_only: return dict(rows=None, err='날짜 칸을 찾지 못함')
        v = row[idx] if idx is not None and idx < len(row) else ''
        if time_only:
            m = RE_T.match(v.strip())
            d = fdate; t = f'{m.group(1)}:{m.group(2)}' if m else None
        else:
            d, t = parse_dt(v)
            if d and t is None and tidx is not None and tidx < len(row):
                m = RE_T.match(row[tidx].strip())
                if m: t = f'{m.group(1)}:{m.group(2)}'
        if not d: continue
        dates.add(d)
        key = d + ' ' + (t or '')
        if last is None or key >= last: last = key; lt = t
    if not dates: return dict(rows=rows, err='날짜 값을 찾지 못함')
    ds = sorted(dates)
    return dict(f=ds[0], l=ds[-1], lt=lt, n=len(ds), rows=rows, dates=ds)


def xlsx_probe(wb, sheet):
    if sheet not in wb.sheetnames: return dict(err=f'시트 없음: {sheet}')
    ws = wb[sheet]; dates = []; col = None; rows = 0
    for r in ws.iter_rows(values_only=True):
        if col is None:
            for i, c in enumerate(r[:6]):
                if parse_dt(c)[0]: col = i; break
            if col is None: continue
        d, _ = parse_dt(r[col] if col < len(r) else None)
        if d: dates.append(d); rows += 1
    if not dates: return dict(err='날짜 값을 찾지 못함')
    ds = sorted(set(dates))
    return dict(f=ds[0], l=ds[-1], lt=None, n=len(ds), rows=rows, dates=ds)


def json_probe(data, spec):
    j = json.loads(data.decode('utf-8-sig'))
    def get(key):
        cur = j
        for part in key.split('.'):
            if not isinstance(cur, dict) or part not in cur: return None
            cur = cur[part]
        return cur
    keys = spec.split('+')
    v = get(keys[0])
    if v is None: return dict(err=f'키 없음: {keys[0]}')
    s = str(v)
    if isinstance(v, (int, float)) and v > 1e11: s = dt.datetime.fromtimestamp(v / 1000, KST).strftime('%Y-%m-%d %H:%M')
    s = s.replace(' KST', '')
    m = re.match(r'^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})', s)
    if m: s = f'{m.group(1)} {m.group(2)}'
    d, t = parse_dt(s)
    if len(keys) > 1:
        v2 = get(keys[1]); m = RE_T.match(str(v2 or '').strip())
        if m: t = f'{m.group(1)}:{m.group(2)}'
    if not d: return dict(err=f'날짜가 아님: {s[:30]}')
    return dict(f=None, l=d, lt=t, n=None, rows=None)


# ───────────────────────── 거래일 달력
def load_calendar():
    days = []
    try:
        with open(os.path.join(ROOT, 'out', 'market_daily.csv'), encoding='utf-8-sig') as f:
            rd = csv.reader(f); next(rd)
            for r in rd:
                if r and parse_dt(r[0])[0]: days.append(r[0][:10])
    except Exception as ex: ERRS.append(f'달력(out/market_daily.csv): {ex}')
    try: hol = sorted(json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays', []))
    except Exception as ex: hol = []; ERRS.append(f'휴장일 표: {ex}')
    return sorted(set(days)), hol


def trading_days(kdays, hol, a, b):
    """a~b(둘 다 포함) 거래일. 코스피 날짜가 있는 구간은 그 날짜로, 그 뒤는 평일 − 휴장일."""
    if not a or not b or a > b: return []
    out = [d for d in kdays if a <= d <= b]
    last = kdays[-1] if kdays else None
    start = dt.date.fromisoformat(max(a, (dt.date.fromisoformat(last) + dt.timedelta(days=1)).isoformat()) if last else a)
    end = dt.date.fromisoformat(b); hs = set(hol); d = start
    while d <= end:
        if d.weekday() < 5 and d.isoformat() not in hs: out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


# ───────────────────────── 가지·파일 목록
def main_tree():
    out = {}
    r = subprocess.run(['git', '-c', 'core.quotepath=off', 'ls-tree', '-r', '-l', 'HEAD'], cwd=ROOT, capture_output=True)
    for line in r.stdout.decode('utf-8', 'replace').splitlines():
        meta, _, path = line.partition('\t')
        p = meta.split()
        if len(p) >= 4 and p[1] == 'blob': out[path] = [p[2], int(p[3]) if p[3].isdigit() else 0]
    return out


class Trees:
    """가지 끝 커밋과 파일 목록. 파일 목록은 그 가지의 자료를 다시 읽어야 할 때만 받는다(끝 커밋이 그대로면 받지 않음)."""

    def __init__(self, cache):
        self.info = cache.setdefault('br', {}); self.files = {}; self.heads = {}
        page = 1
        while True:
            part = gh(f'repos/{REPO}/branches?per_page=100&page={page}')
            for b in part: self.heads[b['name']] = b['commit']['sha']
            if len(part) < 100: break
            page += 1
        for b in list(self.info):
            if b not in self.heads: self.info.pop(b, None)
        for b, sha in sorted(self.heads.items()):
            ent = self.info.get(b)
            if ent and ent.get('sha') == sha: continue
            try:
                c = gh(f'repos/{REPO}/commits/{sha}')
                self.info[b] = dict(sha=sha, when=c['commit']['committer']['date'], msg=c['commit']['message'].split('\n')[0][:90],
                                    files=(ent or {}).get('files'), bytes=(ent or {}).get('bytes'), stale_count=True)
            except Exception as ex: ERRS.append(f'가지 {b}: {str(ex)[:120]}')

    def head(self, b): return self.heads.get(b)

    def get(self, b):
        if b in self.files: return self.files[b]
        if b == 'main': self.files[b] = main_tree()
        elif b not in self.heads: self.files[b] = None
        else:
            try:
                t = gh(f'repos/{REPO}/git/trees/{self.heads[b]}?recursive=1', timeout=180)
                self.files[b] = {x['path']: [x['sha'], x.get('size', 0)] for x in t['tree'] if x['type'] == 'blob'}
                if t.get('truncated'): ERRS.append(f'{b}: 파일 목록이 잘림')
            except Exception as ex:
                ERRS.append(f'가지 {b} 파일 목록: {str(ex)[:120]}'); self.files[b] = None
        fs = self.files[b]
        if fs is not None and b in self.info:
            self.info[b].update(files=len(fs), bytes=sum(v[1] for v in fs.values())); self.info[b].pop('stale_count', None)
        return fs


def resolve(ds, trees):
    files = trees.get(ds['br'])
    if files is None: return None
    if 'path' in ds:
        return [(ds['path'],) + tuple(files[ds['path']])] if ds['path'] in files else []
    pre = ds.get('dir', '')
    pre = pre + '/' if pre else ''
    kind = ds.get('p', 'none').split(':')[0]
    rx = re.compile(ds['re']) if ds.get('re') else (re.compile(r'^(\d{4}-\d{2})\.csv(\.gz)?$') if kind == 'mdir' else None)
    out = []
    for p, (sha, size) in files.items():
        if not p.startswith(pre): continue
        rel = p[len(pre):]
        if rx is not None and not rx.search(rel): continue
        out.append((p, sha, size))
    return sorted(out)


# ───────────────────────── 자료 하나 읽기
def probe(ds, files, cache, books):
    pc = cache.setdefault('probe', {})
    spec = ds.get('p', 'none'); kind, _, arg = spec.partition(':')
    res = {}

    def cached(path, sha, fn, keep_dates=False):
        key = f'{sha}|{spec}'
        if keep_dates and key in pc: pc[key]['_seen'] = 1; return pc[key]
        try: r = fn(read_blob(ds['br'], path))
        except Exception as ex: r = dict(err=str(ex)[:120])
        if 'err' not in r or r.get('rows') is not None:
            pc[key] = dict({k: v for k, v in r.items() if keep_dates or k != 'dates'}, _seen=1)
        return r

    if kind == 'none' or not files: return res
    if kind == 'csv':
        path, sha, _ = files[0]
        return dict(cached(path, sha, lambda d: csv_probe(d, path, arg or None)))
    if kind == 'json':
        path, sha, _ = files[0]
        return dict(cached(path, sha, lambda d: json_probe(d, arg)))
    if kind == 'xlsx':
        path, sha, _ = files[0]
        def fn(d):
            if sha not in books:
                import openpyxl
                books[sha] = openpyxl.load_workbook(io.BytesIO(d), read_only=True, data_only=True)
            return xlsx_probe(books[sha], arg)
        return dict(cached(path, sha, fn))
    if kind == 'mdir':
        dates = set(); rows = 0; lt = None; lastkey = ''; errs = []
        for path, sha, _ in files:
            r = cached(path, sha, lambda d, p=path: csv_probe(d, p, arg or None), keep_dates=True)
            if r.get('err'): errs.append(f"{os.path.basename(path)}: {r['err']}"); continue
            dates.update(r.get('dates') or []); rows += r.get('rows') or 0
            key = (r.get('l') or '') + ' ' + (r.get('lt') or '')
            if key >= lastkey: lastkey = key; lt = r.get('lt')
        if not dates: return dict(err='; '.join(errs)[:160] or '날짜 없음')
        ds_ = sorted(dates)
        res = dict(f=ds_[0], l=ds_[-1], lt=lt, n=len(ds_), rows=rows, dates=ds_)
        if errs: res['err'] = '; '.join(errs)[:160]
        return res
    if kind in ('ddir', 'flow'):
        rx = re.compile(ds['re']) if ds.get('re') else None
        pre = ds.get('dir', ''); pre = pre + '/' if pre else ''
        by = {}
        for path, sha, _ in files:
            rel = path[len(pre):]
            m = rx.search(rel) if rx else None
            d = name_date(m.group(1)) if (m and m.groups()) else name_date(os.path.basename(path))
            if d: by.setdefault(d, (path, sha))
        if not by: return dict(err='이름에서 날짜를 찾지 못함')
        ds_ = sorted(by)
        res = dict(f=ds_[0], l=ds_[-1], lt=None, n=len(ds_), rows=None, dates=ds_)
        if kind == 'flow':
            path, sha = by[ds_[-1]]
            r = cached(path, sha, lambda d: csv_probe(d, path))
            res['lt'] = r.get('lt'); res['rows'] = r.get('rows')
            if r.get('err'): res['err'] = r['err']
        return res
    return dict(err=f'모르는 읽는 법: {spec}')


# ───────────────────────── 워크플로
def workflow_files():
    out = {}
    wdir = os.path.join(ROOT, '.github', 'workflows')
    for fn in sorted(os.listdir(wdir)):
        if not fn.endswith(('.yml', '.yaml')): continue
        t = open(os.path.join(wdir, fn), encoding='utf-8').read()
        m = re.search(r'^name:\s*(.+?)\s*$', t, re.M)
        name = (m.group(1).strip('\'"') if m else fn)
        crons = re.findall(r'^\s*-\s*cron:\s*[\'"]([^\'"]+)[\'"]', t, re.M)
        after = []
        m = re.search(r'workflow_run:\s*\n(?:\s*#.*\n)*\s*workflows:\s*\[([^\]]*)\]', t)
        if m: after = [x.strip().strip('\'"') for x in m.group(1).split(',') if x.strip()]
        out[fn] = dict(file=fn, name=name, crons=crons, after=after, dispatch='workflow_dispatch' in t)
    return out


def fetch_runs(hours=26):
    since = (NOW - dt.timedelta(hours=hours)).strftime('%Y-%m-%dT%H:%M:%SZ')
    runs = []
    for page in range(1, 11):
        part = gh(f'repos/{REPO}/actions/runs?per_page=100&page={page}&created=%3E%3D{since}').get('workflow_runs', [])
        runs += part
        if len(part) < 100: break
    return runs


def slim(r):
    return dict(id=r['id'], wf=os.path.basename(r.get('path') or ''), name=r.get('name'), title=(r.get('display_title') or '')[:60], st=r.get('status'),
                cc=r.get('conclusion'), ev=r.get('event'), at=kst(iso(r.get('run_started_at') or r.get('created_at'))),
                end=kst(iso(r.get('updated_at'))) if r.get('status') == 'completed' else None, br=r.get('head_branch'))


def analyze_runs(runs, wfs, cache):
    day = NOW - dt.timedelta(hours=24)
    by = {}
    for r in runs: by.setdefault(os.path.basename(r.get('path') or ''), []).append(r)
    okc = cache.setdefault('wf_ok', {})
    for fn, w in wfs.items():
        rs = sorted(by.get(fn, []), key=lambda r: r['created_at'], reverse=True)
        w['last'] = slim(rs[0]) if rs else None
        d1 = dict(ok=0, fail=0, cancel=0)
        for r in rs:
            if iso(r['created_at']) < day or r.get('status') != 'completed': continue
            c = r.get('conclusion')
            if c == 'success': d1['ok'] += 1
            elif c in ('failure', 'timed_out', 'startup_failure'): d1['fail'] += 1
            else: d1['cancel'] += 1
        w['d1'] = d1
        w['running'] = sum(1 for r in rs if r.get('status') != 'completed')
        ok = next((r for r in rs if r.get('status') == 'completed' and r.get('conclusion') == 'success'), None)
        if ok: okc[fn] = dict(at=ok['updated_at'], seen=NOW.isoformat())
        else:
            ent = okc.get(fn)
            if not ent or (NOW - dt.datetime.fromisoformat(ent['seen'])).total_seconds() > 20 * 3600:
                try:
                    one = gh(f'repos/{REPO}/actions/workflows/{fn}/runs?per_page=1&status=success').get('workflow_runs', [])
                    okc[fn] = dict(at=one[0]['updated_at'] if one else None, seen=NOW.isoformat())
                    if not rs and one: w['last'] = slim(one[0])
                except Exception as ex: ERRS.append(f'{fn} 마지막 성공: {str(ex)[:80]}')
        w['ok_at'] = kst(iso((okc.get(fn) or {}).get('at')))
    for fn in list(okc):
        if fn not in wfs: okc.pop(fn, None)


# ───────────────────────── PC 분봉 수집기
def pc_status(runs, cache):
    pcc = cache.setdefault('pc', {})
    rs = sorted([r for r in runs if os.path.basename(r.get('path') or '') == 'pc-notify.yml'], key=lambda r: r['created_at'], reverse=True)
    if not rs:
        try: rs = gh(f'repos/{REPO}/actions/workflows/pc-notify.yml/runs?per_page=30').get('workflow_runs', [])
        except Exception as ex: ERRS.append(f'pc-notify 기록: {str(ex)[:80]}')
    out = dict(last_at=None, last_kind=None, msgs=[])
    if rs:
        out['last_at'] = kst(iso(rs[0]['created_at'])); out['last_kind'] = (rs[0].get('display_title') or '').replace('pc-notify', '').strip()
    out['d1'] = sum(1 for r in rs if iso(r['created_at']) > NOW - dt.timedelta(hours=24))

    def message(run):
        key = str(run['id'])
        if key in pcc: return pcc[key]
        try:
            z = zipfile.ZipFile(io.BytesIO(gh(f"repos/{REPO}/actions/runs/{run['id']}/logs", binary=True)))
            msg = None
            for n in z.namelist():
                lines = z.read(n).decode('utf-8', 'replace').splitlines()
                for i, l in enumerate(lines):
                    if ' MSG: ' in l:
                        buf = [l.split(' MSG: ', 1)[1]]
                        for l2 in lines[i + 1:i + 8]:
                            body = re.sub(r'^\S+Z\s', '', l2)
                            if re.match(r'^\s{2}[A-Z_]+: ', body) or '##[endgroup]' in body: break
                            buf.append(body.strip())
                        msg = '\n'.join(x for x in buf if x)[:400]; break
                if msg: break
            pcc[key] = msg
        except Exception as ex:
            ERRS.append(f'pc-notify 글 읽기: {str(ex)[:80]}'); return None
        return pcc[key]

    seen = set()
    for want in ('progress', 'done', 'start', 'error', 'info'):
        r = next((x for x in rs if (x.get('display_title') or '').strip().endswith(want)), None)
        if r and r['id'] not in seen:
            seen.add(r['id']); m = message(r)
            out['msgs'].append(dict(kind=want, at=kst(iso(r['created_at'])), text=m))
    keep = {str(r['id']) for r in rs[:60]}
    for k in list(pcc):
        if k not in keep and len(pcc) > 80: pcc.pop(k, None)
    out['msgs'].sort(key=lambda m: m['at'] or '', reverse=True)
    try:
        meta = json.load(open(os.path.join(ROOT, 'data', 'kofia_pc', 'meta.json'), encoding='utf-8'))
        out['kofia_at'] = meta.get('fetched_at_pc'); out['kofia_files'] = meta.get('files')
    except Exception: pass
    return out


def claude_tasks():
    try: d = json.load(open(os.path.join(ROOT, 'ops', 'out', 'claude_tasks.json'), encoding='utf-8'))
    except Exception as ex: ERRS.append(f'Claude 예약 작업 목록: {ex}'); return None
    keep = ('name', 'enabled', 'model', 'cron', 'next_run_kst', 'last_status', 'fired_kst', 'finished_kst', 'minutes', 'failure_reason')
    return dict(at=d.get('at'), tasks=[{k: t.get(k) for k in keep} for t in d.get('tasks', [])])


def main():
    os.makedirs(OUT, exist_ok=True)
    reg = json.load(open(os.path.join(ROOT, 'datahub', 'registry.json'), encoding='utf-8'))
    try: cache = json.load(open(os.path.join(OUT, 'cache.json'), encoding='utf-8'))
    except Exception: cache = {}
    if cache.get('v') != 2: cache = dict(v=2)
    for v in cache.get('probe', {}).values(): v.pop('_seen', None)
    kdays, hol = load_calendar()
    trees = Trees(cache)
    rowc = cache.setdefault('row', {})
    books = {}
    out_ds = []
    ids = set()
    for ds in reg['datasets']:
        ids.add(ds['id'])
        row = {k: ds[k] for k in ('id', 'g', 'n', 'src', 'how', 'wf', 'br', 'p', 'f') if k in ds}
        for k in ('task', 'hb', 'hbmax', 'note', 'gap', 'new'):
            if ds.get(k): row[k] = ds[k]
        row['loc'] = ds.get('path') if 'path' in ds else ((ds.get('dir') or '(가지 전체)') + '/')
        flags = json.dumps([ds.get('p'), ds.get('re'), ds.get('path'), ds.get('dir'), bool(ds.get('gap')), bool(ds.get('uniq')), ds.get('skip')], ensure_ascii=False)
        ent = rowc.get(ds['id'])
        head = trees.head(ds['br'])
        if ds['br'] != 'main' and ent and ent.get('head') == head and ent.get('flags') == flags and head:
            row.update(ent['vals']); out_ds.append(row); continue          # 가지가 그대로 — 다시 읽지 않음
        files = resolve(ds, trees)
        if files is None: row['err'] = '가지를 읽지 못함'; out_ds.append(row); continue
        fp = hashlib.sha1('\n'.join(f'{f[0]} {f[1]}' for f in files).encode('utf-8')).hexdigest()[:16]
        if ds['br'] == 'main' and ent and ent.get('fp') == fp and ent.get('flags') == flags:
            row.update(ent['vals']); out_ds.append(row); continue          # 파일이 그대로 — 다시 읽지 않음
        vals = dict(files=len(files), bytes=sum(f[2] for f in files))
        if not files: vals['err'] = '파일 없음'
        else:
            try: r = probe(ds, files, cache, books)
            except Exception as ex: r = dict(err=str(ex)[:140])
            for k in ('f', 'l', 'lt', 'n', 'rows', 'err'):
                if r.get(k) is not None: vals[{'f': 'first', 'l': 'last', 'n': 'days'}.get(k, k)] = r[k]
            dates = r.get('dates')
            if dates and ds.get('gap'):
                have = set(dates); cal = trading_days(kdays, hol, dates[0], dates[-1])
                skip = set(ds.get('skip') or [])
                miss = [d for d in cal if d not in have and d not in skip]
                vals['miss_n'] = len(miss); vals['miss'] = miss[-40:]
                if skip: vals['skip_n'] = len([d for d in cal if d not in have and d in skip])
            if dates and ds.get('uniq') and r.get('rows') is not None: vals['dup'] = max(0, r['rows'] - len(dates))
        row.update(vals)
        if 'err' not in vals or vals['err'] == '파일 없음' or vals.get('last'):
            rowc[ds['id']] = dict(head=head, fp=fp, flags=flags, vals=vals)
        out_ds.append(row)
    for k in list(rowc):
        if k not in ids: rowc.pop(k, None)
    wfs = workflow_files()
    try:
        runs = fetch_runs()
        analyze_runs(runs, wfs, cache)
    except Exception as ex:
        runs = []; ERRS.append(f'실행 기록: {str(ex)[:120]}')
    try: sysj = json.load(open(os.path.join(ROOT, 'ops', 'systems.json'), encoding='utf-8'))
    except Exception: sysj = {}
    sysmap = {w: s['label'] for s in sysj.get('systems', []) for w in s.get('workflows', [])}
    for w in wfs.values(): w['sys'] = sysmap.get(w['name'])
    try: wake = json.load(open(os.path.join(ROOT, 'ops', 'wake', 'active.json'), encoding='utf-8'))
    except Exception: wake = {}
    recent = sorted(runs, key=lambda r: r['created_at'], reverse=True)[:80]
    brs = []
    for b, ent in sorted(trees.info.items(), key=lambda kv: kv[1].get('when') or '', reverse=True):
        brs.append(dict(name=b, when=kst(iso(ent.get('when'))), msg=ent.get('msg'), files=ent.get('files'), bytes=ent.get('bytes')))
    pc = pc_status(runs, cache)
    # 다 읽은 뒤: 이번에 쓰지 않은 지문은 지운다(저장 파일이 끝없이 커지지 않게)
    # 달마다 나뉜 파일의 읽은 결과는 60일 동안 쓰이지 않으면 지운다
    today = NOW.strftime('%Y-%m-%d'); pr = cache.get('probe', {})
    for k, v in list(pr.items()):
        if v.pop('_seen', None): v['used'] = today
        elif (v.get('used') or today) < (NOW - dt.timedelta(days=60)).strftime('%Y-%m-%d'): pr.pop(k)
        else: v.setdefault('used', today)
    status = dict(v=2, gen=kst(NOW), gen_ts=int(NOW.timestamp() * 1000), repo=REPO, relay=reg.get('relay'), groups=reg.get('groups'),
                  kospi_last=kdays[-1] if kdays else None, holidays=[h for h in hol if h >= str(NOW.year - 1)],
                  ds=out_ds, wf=sorted(wfs.values(), key=lambda w: w['file']), runs=[slim(r) for r in recent], br=brs, pc=pc, claude=claude_tasks(),
                  wake=dict(active=wake.get('active'), workflows=wake.get('workflows')), api_calls=API_CALLS[0], errors=ERRS)
    json.dump(status, open(os.path.join(OUT, 'status.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(cache, open(os.path.join(OUT, 'cache.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    bad = [d for d in out_ds if d.get('err')]
    print(f"자료 {len(out_ds)}개 · 읽기 문제 {len(bad)}개 · 워크플로 {len(wfs)}개 · 실행 {len(runs)}건 · API {API_CALLS[0]}번 · 오류 {len(ERRS)}개")
    for d in bad: print(f"  읽기 문제: {d['id']} — {d['err']}")
    for e in ERRS: print('  오류:', e)


if __name__ == '__main__':
    main()

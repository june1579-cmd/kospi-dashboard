# -*- coding: utf-8 -*-
"""ops/private/bundle.py — 수집만 하는 작업 여섯 개를 따로 돌 수 있는 묶음으로 뽑는다(2027-01-02). 설명: ops/private/README.md

  python3 ops/private/bundle.py build <폴더> [커밋]   그 커밋(기본 HEAD)의 파일로 묶음을 만든다(폴더는 비어 있거나 없어야 함)
  python3 ops/private/bundle.py check <폴더>          묶음이 스스로 서는지 본다(빠진 모듈·파일, 들어가면 안 되는 것, 비밀값 꼴)
수집 코드는 한 글자도 바꾸지 않고 그대로 옮긴다. 바꾸는 것은 워크플로의 가지 이름 자리와 카카오톡 단계뿐이고, 본 저장소의 글이 바뀌어 자리를 못 찾으면 멈춘다.
"""
import ast
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
JOBS = ('money-rt', 'money-us-rt', 'night-rt', 'opt-live', 'usx-rt', 'kis-token')
COPY = ('ghread.py', 'money/rt.py', 'money_us/rt.py', 'verdict/night_rt.py', 'fo/opt_live.py', 'usx/rt.py', 'usx/sessions.py', 'kis/night.py', 'kis/token_keeper.py',
        'reach/kis.py', 'reach/kis_vault.py', 'reach/netcheck.py', 'ops/netmove.sh', 'ops/wake/guard.py',
        # 수집 자료(작은 기준 표)
        'pkg/holidays_kr.json', 'reach/basket.json', 'money/data/mcap.csv', 'money/data/inv_kospi.csv', 'money/data/inv_kosdaq.csv',
        'money_us/data/rt_log.csv', 'money_us/data/rt_last.json', 'usx/data/rt_log.csv', 'usx/data/rt_last.json', 'usx/data/alerts.csv', '.gitignore')
ASK = ('usx/data/alerts.csv',)                                     # 아직 없을 수 있는 파일
REDUCE = {'after_market.py': ('nxt_session', 'nxt_post'), 'reach/bars.py': ('quarter_months',)}      # 큰 파일에서 빌려 쓰는 함수만(그 함수가 쓰는 것까지) 뽑음
OUTSIDE = {'requests', 'websockets', 'pandas', 'numpy'}
# 묶음에 없어도 되는 것으로 확인한 이름(왜)
OK_MISSING = {'docs/fo/data/kr_fut.csv': '한국투자 일봉을 못 받을 때만 보는 예비 값', 'alerts/usx.txt': '알림이 있을 때 새로 씀', 'out/night_fut.csv': '야간선물 일별 수집(다른 작업)의 결과 자리',
              'docs/fo/health.js': '휴장표를 견줄 때(--check)만', 'docs/datahub/judge.js': '휴장표를 견줄 때(--check)만', 'dashboard_collect.py': '휴장표를 견줄 때(--check)만',
              'health_check.py': '휴장표를 견줄 때(--check)만', 'fo/scorecard.py': '휴장표를 견줄 때(--check)만', 'fo/us_due.py': '휴장표를 견줄 때(--check)만'}
REF = '${{ github.ref_name }}'
WF = {
    'usx-rt': [("        with: {ref: main}\n", "        with: {ref: '" + REF + "'}\n", 1), ('pull -q --rebase origin main', 'pull -q --rebase origin "$GITHUB_REF_NAME"', 1), ('push -q origin HEAD:main', 'push -q origin "HEAD:$GITHUB_REF_NAME"', 1)],
    'money-us-rt': [("        with: {ref: main}\n", "        with: {ref: '" + REF + "'}\n", 1), ('pull -q --rebase origin main', 'pull -q --rebase origin "$GITHUB_REF_NAME"', 1), ('push -q origin HEAD:main', 'push -q origin "HEAD:$GITHUB_REF_NAME"', 1)],
}
KAKAO = '      - name: 카카오톡(대체 발급·갱신 실패 때만)\n'
KAKAO_NEW = '''      - name: 알릴 것이 있으면 실행 기록에 남김(카카오톡은 본 저장소가 보관함 기록을 보고 보냄)
        if: always()
        run: |
          F="$RUNNER_TEMP/kis_token_alert.txt"
          if [ ! -s "$F" ]; then echo "알릴 것 없음"; exit 0; fi
          cat "$F" >> "$GITHUB_STEP_SUMMARY"; echo "::warning::한국투자 토큰 — 대체 발급 또는 갱신 실패(이 실행의 요약)"
'''
README = '''# 시세 수집 작업

개인용 시세 수집 작업 모음입니다. 한국투자 공개 API 와 넥스트레이드 공표 자료를 조회해 분 기록으로 남기고 화면에 중계합니다. 조회만 하고 주문은 하지 않습니다.

| 워크플로 | 하는 일 | 도는 때(한국 시각) |
|---|---|---|
| `money-rt` | 투자자별 순매수·프로그램·지수 | 평일 08:00~20:12 |
| `night-rt` | 코스피200 야간선물 | 평일 18:00~다음 날 06:02 |
| `opt-live` | 코스피200 옵션 행사가별 임시값 | 평일 08:55~15:47 · 16:20 |
| `usx-rt` | 미국 낮 시세(QQQ 등) | 평일 08:00~20:10 |
| `money-us-rt` | 미국 지수 ETF 1분봉 | 평일 20:11~다음 날 08:00 |
| `kis-token` | 한국투자 접근토큰을 하루 두 번 받아 암호화해 둠 | 06:10 · 12:40 |

- 이 묶음은 본 저장소의 `ops/private/bundle.py` 가 만듭니다. 수집 코드는 본 저장소와 한 글자도 다르지 않습니다. 고칠 것은 본 저장소에서 고치고 다시 만듭니다.
- `after_market.py`·`reach/bars.py` 는 수집에 쓰는 함수만 뽑은 것입니다.
- 비밀값(이름만): `KIS_REAL_APP_KEY` · `KIS_REAL_APP_SECRET`.
- `collect-check` 는 묶음이 바뀔 때마다 도는 점검입니다 — 빠진 파일이 없는지 보고, 다섯 수집기를 한 번씩만 조회해 봅니다(중계·저장·토큰 발급 없음).
'''
CHECK = '''# 묶음 점검 — 묶음이 바뀔 때마다(push) 또는 손으로. 빠진 것이 없는지 보고, 다섯 수집기를 시험 방식으로 한 번씩만 조회한다.
#   중계로 보내지 않고(RT_RELAY_* 를 주지 않음) 저장·커밋·토큰 발급을 하지 않는다. 조회는 모두 합쳐 백 건 안팎.
name: collect-check
on:
  push:
    branches: [collect-only, main]
  workflow_dispatch:
permissions:
  contents: read
concurrency:
  group: collect-check
  cancel-in-progress: true
jobs:
  check:
    runs-on: ubuntu-24.04-arm
    timeout-minutes: 15
    env: {TZ: Asia/Seoul}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: '3.12'}
      - run: pip install -q requests==2.34.2 websockets==15.0.1 pandas==2.3.3 numpy==2.5.3
      - name: 빠진 것 없는지
        run: python ops/bundle_check.py .
      - name: 한 번씩 조회(시험 방식)
        env:
          KIS_REAL_APP_KEY: ${{ secrets.KIS_REAL_APP_KEY }}
          KIS_REAL_APP_SECRET: ${{ secrets.KIS_REAL_APP_SECRET }}
        run: |
          python reach/netcheck.py --tries 4 || { echo "::warning::이 러너는 한국투자에 연결되지 않음 — 조회 시험은 건너뜀(다시 돌리면 다른 러너)"; exit 0; }
          # 보관함 토큰이 살아 있을 때만 — 없으면 새로 받게 되어 한투 알림이 가므로 시험하지 않는다
          python - <<'P' || { echo "::warning::보관함 토큰을 못 씀 — 조회 시험은 건너뜀"; exit 0; }
          import os, sys
          from reach import kis_vault as V
          t, e, why = V.get(os.environ['KIS_REAL_APP_KEY'], os.environ['KIS_REAL_APP_SECRET'], min_left=1800)
          print('보관함 토큰', '있음 · 만료 ' + str(e) if t else '못 씀 — ' + why); sys.exit(0 if t else 1)
          P
          bad=0
          t() { n="$1"; shift; echo "::group::$n"; timeout 240 "$@"; r=$?; echo "::endgroup::"; if [ "$r" = 0 ]; then echo "통과  $n"; else echo "::error::$n — 끝 코드 $r"; bad=1; fi; }
          set +e
          t money-rt python money/rt.py --once
          t night-rt python verdict/night_rt.py --once
          t usx-rt python usx/rt.py --once
          t money-us-rt python money_us/rt.py --once
          t opt-live python fo/opt_live.py --mode test
          exit $bad
'''


def sh(*a): return subprocess.run(a, cwd=ROOT, capture_output=True)


def blob(rev, p):
    r = sh('git', 'show', f'{rev}:{p}')
    return r.stdout if r.returncode == 0 else None


def reduce_py(src, names, where):
    """src 에서 names(함수)와 그것이 쓰는 맨 위 이름(함수·값·불러오기)만 남긴다"""
    T = ast.parse(src); L = src.split('\n'); top = {}
    for n in T.body:
        ks = []
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)): ks = [n.name]
        elif isinstance(n, ast.Assign): ks = [x.id for t in n.targets for x in ast.walk(t) if isinstance(x, ast.Name)]
        elif isinstance(n, (ast.Import, ast.ImportFrom)): ks = [(a.asname or a.name).split('.')[0] for a in n.names]
        for k in ks: top.setdefault(k, []).append(n)
    need, todo = [], list(names)
    while todo:
        k = todo.pop()
        for n in top.get(k, []):
            if n in need: continue
            need.append(n)
            if not isinstance(n, (ast.Import, ast.ImportFrom)): todo += [x.id for x in ast.walk(n) if isinstance(x, ast.Name) and x.id in top]
    miss = [k for k in names if k not in top]
    if miss: raise SystemExit(f'멈춤: {where} 에 {miss} 가 없음 — 본 저장소가 바뀜')
    used = {x.id for n in need if not isinstance(n, (ast.Import, ast.ImportFrom)) for x in ast.walk(n) if isinstance(x, ast.Name)}
    out = [f'# -*- coding: utf-8 -*-\n# 본 저장소 {where} 에서 수집에 쓰는 것만 뽑음({", ".join(names)}) — ops/private/bundle.py 가 만듦. 여기서 고치지 않는다.']
    for n in T.body:
        if n not in need: continue
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            n = ast.parse(ast.unparse(n)).body[0]; n.names = [a for a in n.names if (a.asname or a.name).split('.')[0] in used]; out.append(ast.unparse(n))
        else: out.append('\n'.join(L[n.lineno - 1:n.end_lineno]))
    return '\n'.join(out) + '\n'


def build(out, rev='HEAD'):
    if os.path.isdir(out) and os.listdir(out): raise SystemExit('멈춤: 폴더가 비어 있지 않음 ' + out)
    sha = sh('git', 'rev-parse', rev).stdout.decode().strip(); files = {}
    for p in COPY:
        b = blob(sha, p)
        if b is None:
            if p in ASK: continue
            raise SystemExit('멈춤: 본 저장소에 없음 ' + p)
        files[p] = b
    for p, names in REDUCE.items(): files[p] = reduce_py(blob(sha, p).decode('utf-8'), names, p).encode('utf-8')
    for j in JOBS:
        p = f'.github/workflows/{j}.yml'; t = blob(sha, p).decode('utf-8')
        for a, b, n in WF.get(j, []):
            if t.count(a) != n: raise SystemExit(f'멈춤: {p} 에서 바꿀 자리 {t.count(a)}곳(바라는 수 {n}) — 본 저장소가 바뀜: {a.strip()[:60]}')
            t = t.replace(a, b)
        if j == 'kis-token':
            if t.count(KAKAO) != 1: raise SystemExit('멈춤: kis-token 의 카카오톡 단계를 못 찾음')
            t = t[:t.index(KAKAO)] + KAKAO_NEW
        files[p] = t.encode('utf-8')
    act = json.loads(blob(sha, 'ops/wake/active.json')); keep = {f'{j}.yml' for j in JOBS}
    for k, v in act.items():
        if isinstance(v, list): act[k] = [x for x in v if not (isinstance(x, str) and x.endswith('.yml')) or x in keep]
    files['ops/wake/active.json'] = (json.dumps(act, ensure_ascii=False, indent=1) + '\n').encode('utf-8')
    files['README.md'] = README.encode('utf-8'); files['.github/workflows/collect-check.yml'] = CHECK.encode('utf-8')
    with open(os.path.abspath(__file__), 'rb') as f: files['ops/bundle_check.py'] = f.read()
    for p, b in files.items():
        q = os.path.join(out, p); os.makedirs(os.path.dirname(q) or '.', exist_ok=True)
        with open(q, 'wb') as f: f.write(b)
        if p.endswith('.sh'): os.chmod(q, 0o755)
    py = [p for p in files if p.endswith('.py') and p != 'ops/bundle_check.py']
    print(f'묶음 {len(files)}개 파일 · 파이썬 {len(py)}개 {sum(files[p].count(10) for p in py):,}줄 · {sum(map(len, files.values())) / 1e6:.1f}MB · 본 저장소 {sha[:9]}'); return 0


def check(out):
    bad = []; have = set()
    for d, ds, fs in os.walk(out):
        ds[:] = [x for x in ds if x not in ('.git', '__pycache__', '_flow', '_ol')]
        have |= {os.path.relpath(os.path.join(d, f), out).replace(os.sep, '/') for f in fs if not f.endswith('.pyc')}
    want = set(COPY) | set(REDUCE) | {f'.github/workflows/{j}.yml' for j in JOBS} | {'README.md', '.github/workflows/collect-check.yml', 'ops/bundle_check.py', 'ops/wake/active.json'}
    extra = sorted(p for p in have - want if not re.match(r'(alerts/usx\.txt|usx/data/|money_us/data/)', p))
    if extra: bad.append(f'묶음에 있으면 안 되는 파일 {extra[:8]}')
    lost = sorted(want - have - set(ASK))
    if lost: bad.append(f'빠진 파일 {lost}')
    mods = {p[:-3].replace('/', '.') for p in have if p.endswith('.py')}; std = sys.stdlib_module_names
    for p in sorted(x for x in have if x.endswith('.py') and x != 'ops/bundle_check.py'):
        t = open(os.path.join(out, p), encoding='utf-8').read(); here = os.path.dirname(p).replace('/', '.')
        for n in ast.walk(ast.parse(t)):
            ms = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module + '.' + a.name for a in n.names] + [n.module] if isinstance(n, ast.ImportFrom) and n.module else []
            if not ms: continue
            ok = any(m in mods or m.split('.')[0] in std or m.split('.')[0] in OUTSIDE or f'{here}.{m}' in mods or f'kis.{m}' in mods for m in ms)
            if not ok: bad.append(f'{p}:{n.lineno} 모듈 {ms[0]} 이 없음')
        T = ast.parse(t); doc = {id(n.body[0].value) for n in ast.walk(T) if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)}
        for c in ast.walk(T):                                      # 코드 안의 글자(설명 글·주석은 뺌)에 적힌 저장소 경로
            if not (isinstance(c, ast.Constant) and isinstance(c.value, str)) or id(c) in doc: continue
            for m in re.findall(r'(?<![\w/.:-])((?:[a-z_]+/)+[\w.-]+\.(?:py|json|csv|sh|js|txt))\b', c.value.replace('contents/', '')):
                if m not in have and m not in OK_MISSING: bad.append(f'{p}:{c.lineno} 가 쓰는 파일이 없음 {m}')
        a = re.findall(r"os\.path\.join\(ROOT, ((?:'[^']+'(?:, )?)+)\)", t)
        for x in a:
            q = '/'.join(re.findall(r"'([^']+)'", x))
            if '.' in q.split('/')[-1] and q not in have and q not in OK_MISSING: bad.append(f'{p} 가 읽는 파일이 없음 {q}')
    for p in sorted(have):
        b = open(os.path.join(out, p), 'rb').read()
        if re.search(rb'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|eyJ[A-Za-z0-9_-]{20,}\.eyJ|-----BEGIN [A-Z ]*PRIVATE KEY', b): bad.append(f'비밀값처럼 보이는 글 {p}')
        if p.endswith('.yml'):
            s = set(re.findall(rb'secrets\.(\w+)', b)) - {b'KIS_REAL_APP_KEY', b'KIS_REAL_APP_SECRET'}
            if s: bad.append(f'{p} 가 다른 비밀값을 씀 {sorted(x.decode() for x in s)}')
    for x in bad: print('어긋남', x)
    print(f'묶음 점검: 파일 {len(have)}개 · 어긋난 것 {len(bad)}'); return 1 if bad else 0


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == 'build': sys.exit(build(a[1], *a[2:3]))
    sys.exit(check(a[1] if len(a) > 1 else a[0]) if a and (a[0] != 'check' or len(a) > 1) else (print(__doc__) or 2))

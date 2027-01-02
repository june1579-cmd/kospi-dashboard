# -*- coding: utf-8 -*-
"""ops/private/prep.py — 저장소를 비공개로 바꿔도 끊기지 않게 하는 준비(2027-01-02). 설명: ops/private/README.md

  python3 ops/private/prep.py scan                 아직 공개 주소로만 읽는 곳을 찾는다(남은 곳이 있으면 1 로 끝남)
  python3 ops/private/prep.py guard [no|yes|all]   '깨우기 중복 확인' 단계에 예비 길을 단다(no = 한국투자 키를 안 쓰는 워크플로만 · yes = 쓰는 것만)
  python3 ops/private/prep.py runner [no|yes|all]  runs-on 을 저장소 변수로 바꿀 수 있게 한다(변수가 없으면 지금과 같음) — 서버로 옮길 때 한 번 돌림
모두 파일만 고치고 커밋하지 않는다. 몇 번을 돌려도 결과가 같다. 표준 라이브러리만 쓴다.
"""
import glob
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ME = 'june1579-cmd/kospi-dashboard'
RAW = 'https://raw.githubusercontent.com/'
PAGES = ('docs/',)
# 읽는 곳이 아니라 글로만 적힌 주소(있는 그대로 두어도 되는 것)
TEXT_ONLY = (('samsung/daily.py', "'bundle':"),)
SKIP = ('ops/private/', 'web-gate/test.mjs', 'docs/ghraw.js', 'ghread.py', '.github/workflows/read-check.yml')

GUARD_OLD = 'curl -fsSL "https://raw.githubusercontent.com/${{ github.repository }}/main/ops/wake/guard.py" -o "$RUNNER_TEMP/wake_guard.py" && python3'
GUARD_NEW = ('(curl -fsSL "https://raw.githubusercontent.com/${{ github.repository }}/main/ops/wake/guard.py" -o "$RUNNER_TEMP/wake_guard.py"'
             ' || gh api -H Accept:application/vnd.github.raw "repos/${{ github.repository }}/contents/ops/wake/guard.py?ref=main" > "$RUNNER_TEMP/wake_guard.py") && python3')


def read(p):
    with open(os.path.join(ROOT, p), encoding='utf-8', errors='replace') as f: return f.read()


def write(p, t):
    with open(os.path.join(ROOT, p), 'w', encoding='utf-8') as f: f.write(t)


def tracked(*pats):
    r = subprocess.run(['git', 'ls-files', '-z', '--', *pats], cwd=ROOT, capture_output=True, text=True, check=True)
    return [p for p in r.stdout.split('\0') if p and '/data/' not in p and not p.startswith(SKIP)]


def workflows(which='all'):
    """(경로, 글, 한국투자 키를 쓰는지)"""
    for p in sorted(glob.glob(os.path.join(ROOT, '.github', 'workflows', '*.yml'))):
        q = os.path.relpath(p, ROOT); t = read(q); kis = 'secrets.KIS_' in t
        if which == 'all' or (which == 'yes') == kis: yield q, t, kis


def scan():
    left = []
    html = {p: read(p) for p in tracked('docs/*.html')}
    for p in tracked('*.py', '*.js', '*.mjs', '*.html', '*.sh', '*.yml', '*.yaml'):
        L = read(p).splitlines()
        for i, s in enumerate(L):
            z = s.strip()
            if z.startswith(('#', '//', '*')): continue
            why = ''
            m = re.search(re.escape(RAW) + r'([\w.-]+/[\w.-]+)?', s)
            if m and not (m.group(1) and m.group(1) != ME):                       # 남의 저장소는 상관없음
                if any(p == a and b in s for a, b in TEXT_ONLY): continue
                near = '\n'.join(L[i:i + 9])
                if p.startswith(PAGES):
                    use = [h for h in html if h == p or re.search(r'src="(?:[\w./]*/)?' + re.escape(os.path.basename(p)), html[h])]
                    if not use or not all('ghraw.js' in html[h] for h in use): why = '판에 ghraw.js 가 없음'
                elif p.endswith(('.yml', '.yaml')):
                    if '|| gh api' not in s: why = '공개 주소만 씀'
                elif 'ghread' not in near and 'ghread' not in read(p).split('SRC', 1)[-1]: why = 'ghread 예비 길이 없음'
            elif re.search(r'git\b.*\b(clone|ls-remote|fetch|pull)\b.*https://github\.com/(\$\{\{ ?github\.repository|\$GITHUB_REPOSITORY|' + re.escape(ME) + ')', s): why = '권한 없이 git 으로 받음'
            elif p.startswith(PAGES) and 'https://api.github.com/repos/' in s and 'ghraw.js' not in ''.join(html[h] for h in html if h == p or os.path.basename(p) in html[h]): why = '판에 ghraw.js 가 없음'
            if why: left.append((p, i + 1, why, z[:110]))
    for p, n, why, z in left: print(f'{p}:{n}  {why}  |  {z}')
    print(f'남은 곳 {len(left)}'); return 1 if left else 0


def guard(which):
    n = 0
    for p, t, _ in workflows(which):
        if GUARD_OLD in t and GUARD_NEW not in t: write(p, t.replace(GUARD_OLD, GUARD_NEW)); n += 1; print('고침', p)
    print(f'고친 워크플로 {n}개'); return 0


def runner(which):
    """runs-on: X → ${{ vars.RUN_ON || 'X' }} · 한국투자 키를 쓰는 워크플로는 vars.RUN_ON_KIS(주소를 받아 주는 곳에서만 돌아야 해서 따로)"""
    n = 0
    for p, t, kis in workflows(which):
        v = 'vars.RUN_ON_KIS' if kis else 'vars.RUN_ON'

        def f(m):
            head, x, tail = m.group(1), m.group(2).strip(), m.group(3) or ''
            if 'vars.RUN_ON' in x or 'matrix.' in x: return m.group(0)
            x = x[3:-2].strip() if x.startswith('${{') else "'" + x + "'"
            return f'{head}${{{{ {v} || {x} }}}}{tail}'
        u = re.sub(r"(?m)^(\s+runs-on:\s*)(\$\{\{[^\n]*?\}\}|[\w.-]+)([ \t]+#[^\n]*)?[ \t]*$", f, t)
        if u != t: write(p, u); n += 1; print('고침', p)
    print(f'고친 워크플로 {n}개'); return 0


if __name__ == '__main__':
    a = sys.argv[1:]; w = a[1] if len(a) > 1 else 'all'
    if not a or a[0] not in ('scan', 'guard', 'runner') or w not in ('no', 'yes', 'all'): print(__doc__); sys.exit(2)
    sys.exit(scan() if a[0] == 'scan' else guard(w) if a[0] == 'guard' else runner(w))

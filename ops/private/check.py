# -*- coding: utf-8 -*-
"""ops/private/check.py — 공개 주소가 막힌 채로도 같은 자료를 읽는지 확인한다(2027-01-02). 워크플로 read-check 가 부른다.

워크플로가 먼저 /etc/hosts 로 raw.githubusercontent.com 을 막는다(저장소가 비공개가 됐을 때와 같은 꼴). 그 상태에서 실제 코드를 그대로 불러
받은 내용이 git 으로 따로 받은 것과 한 바이트도 다르지 않은지 본다. 비밀값·한국투자·KRX·알림·커밋 없음. 하나라도 어긋나면 1 로 끝난다.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT); sys.path.insert(0, ROOT)
BAD = []


def say(ok, name, more=''):
    print(('통과  ' if ok else '어긋남 ') + name + (f' · {more}' if more else ''), flush=True)
    if not ok: BAD.append(name)


def git(*a, **k): return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, **k)


def truth(ref, path):
    """git 으로 받은 원문(읽기 시험과 다른 길)"""
    if git('rev-parse', '-q', '--verify', f'refs/check/{ref}').returncode:
        r = git('fetch', '-q', '--depth', '1', '--filter=blob:none', 'origin', f'+refs/heads/{ref}:refs/check/{ref}')
        if r.returncode: raise RuntimeError(f'{ref} 가지를 못 받음 {r.stderr.decode()[:120]}')
    r = git('show', f'refs/check/{ref}:{path}')
    if r.returncode: raise RuntimeError(f'{ref}:{path} 없음')
    return r.stdout


def newest(ref, prefix, suffix):
    truth_ready = git('rev-parse', '-q', '--verify', f'refs/check/{ref}').returncode == 0
    if not truth_ready: git('fetch', '-q', '--depth', '1', '--filter=blob:none', 'origin', f'+refs/heads/{ref}:refs/check/{ref}')
    r = git('ls-tree', '-r', '--name-only', '-z', f'refs/check/{ref}'); L = [p for p in r.stdout.decode().split('\0') if p.startswith(prefix) and p.endswith(suffix)]
    return sorted(L)[-1] if L else None


def main():
    # 1) 정말 막혔나
    try:
        with urllib.request.urlopen('https://raw.githubusercontent.com/june1579-cmd/kospi-dashboard/main/ghread.py', timeout=10) as r: r.read(1)
        blocked = False
    except Exception as e: blocked = True; print('공개 주소 막힘 확인:', type(e).__name__)
    say(blocked or os.environ.get('CHECK_OPEN') == '1', '공개 주소가 막혀 있음')
    import ghread
    say(bool(ghread.token()), '실행 토큰을 찾음', '환경변수' if (os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')) else 'checkout 이 남긴 것')
    # 2) 읽는 곳마다 같은 내용인지
    W = [('deriv-research', 'deriv/lab/signals/passed_signals.csv'), ('deriv-research', 'deriv/lab/signals/vrp_signals.csv'), ('deriv-research', 'deriv/lab/signals/forward_a.json'),
         ('vp-data', 'daily/fut.csv'), ('vp-data', 'daily/inv_kospi.csv'), ('vp-data', newest('vp-data', 'bars/stk/', '.csv.gz')), ('intraday-flow', newest('intraday-flow', 'flow/2', '_money.csv')), ('watch-data', 'last.json')]
    for ref, p in W:
        if not p: say(False, f'{ref} 에서 시험할 파일을 못 찾음'); continue
        try: a, b = ghread.read(ref, p), truth(ref, p); say(a == b, f'{ref}:{p}', f'{len(a):,}바이트 · {hashlib.sha256(a).hexdigest()[:12]}')
        except Exception as e: say(False, f'{ref}:{p}', f'{type(e).__name__} {str(e)[:120]}')
    import requests
    r = ghread.get(requests.Session(), 'vp-data', 'daily/fut.csv', timeout=20)
    say(r.status_code == 200 and r.content == truth('vp-data', 'daily/fut.csv'), 'requests 로 연결이 안 될 때')
    gone = types.SimpleNamespace(get=lambda *a, **k: types.SimpleNamespace(status_code=404, content=b'', text=''))          # 비공개가 됐을 때의 답 꼴
    r = ghread.get(gone, 'vp-data', 'daily/fut.csv'); say(r.status_code == 200 and r.content == truth('vp-data', 'daily/fut.csv'), 'requests 가 404 를 받을 때')
    say(os.environ.get('GHREAD') == 'api' or ghread.get(gone, 'vp-data', 'daily/없는파일.csv').status_code == 404, '정말 없는 파일은 404 그대로')
    # 3) 실제 코드
    os.environ.setdefault('DATAHUB_OUT', tempfile.mkdtemp())
    from datahub import status
    say(status.raw('pub-watch', 'summary.json') == truth('pub-watch', 'summary.json'), 'datahub/status.py 의 raw()')
    T = tempfile.mkdtemp(); os.makedirs(T + '/out'); os.makedirs(T + '/report')
    for f in ('out/market_daily.csv', 'out/fwd.csv', 'report/sent_signals.json', 'report/retractions.json'):
        if os.path.exists(f): shutil.copy(f, os.path.join(T, f))
    q = subprocess.run([sys.executable, 'forward_score.py', '--out', T + '/out', '--report', T + '/report'], capture_output=True, text=True)
    md = open(T + '/report/forward.md', encoding='utf-8').read() if os.path.exists(T + '/report/forward.md') else ''
    say(q.returncode == 0 and '확인 불가(' not in md + q.stdout, 'forward_score.py 가 연구소 신호 셋을 다 읽음', (q.stderr or q.stdout).strip()[-120:].replace('\n', ' '))
    try:
        sys.path.insert(0, os.path.join(ROOT, 'samsung')); from samsung import daily, flow
        D = tempfile.mkdtemp(); out = daily.src_k200(D); say(len(out) == 5, 'samsung/daily.py 가 vp-data 파일 다섯을 읽음', json.dumps(out, ensure_ascii=False))
        last = (newest('intraday-flow', 'flow/2', '_money.csv') or '')[-20:-10]; os.makedirs(D + '/daily', exist_ok=True)
        with open(D + '/daily/price.csv', 'w', encoding='utf-8') as f: f.write('date\n' + last + '\n')
        n = flow.fetch(D, log=lambda *a: None); say(n >= 1, 'samsung/flow.py 가 분 기록을 읽음', f'{last} {n}일')
    except ImportError as e: say(False, 'samsung 모듈', str(e)[:120])
    # 4) 워크플로의 '깨우기 중복 확인' 단계 — 적힌 명령을 그대로 돌려 받은 파일을 견준다(손 실행이라 guard.py 는 아무것도 하지 않고 끝난다)
    sys.path.insert(0, os.path.join(ROOT, 'ops', 'private')); import prep
    done = [p for p, t, _ in prep.workflows() if prep.GUARD_NEW in t]; rest = [p for p, t, _ in prep.workflows() if prep.GUARD_OLD in t]
    if os.environ.get('GH_TOKEN') and done:
        cmd = next(s for s in open(done[0], encoding='utf-8').read().splitlines() if prep.GUARD_NEW in s).split('run: ', 1)[-1].strip().replace('${{ github.repository }}', ghread.repo())
        d = tempfile.mkdtemp(); q = subprocess.run(['bash', '--noprofile', '--norc', '-e', '-o', 'pipefail', '-c', cmd], env={**os.environ, 'RUNNER_TEMP': d}, capture_output=True, text=True)
        p = os.path.join(d, 'wake_guard.py'); say(q.returncode == 0 and os.path.exists(p) and open(p, 'rb').read() == truth('main', 'ops/wake/guard.py'), f'깨우기 중복 확인 단계(같은 꼴 {len(done)}개 · 아직 {len(rest)}개)')
    # 5) 토큰 보관함(암호화된 글 — 풀지 않는다)
    from reach import kis_vault
    if 'ghread' in open('reach/kis_vault.py', encoding='utf-8').read():
        want = json.loads(truth('kis-token', 'token.json')); doc, why = kis_vault.read()
        say(doc == want, '한국투자 토큰 보관함 — 공개 파일 주소가 막혔을 때', why)
        real = kis_vault.head_sha; kis_vault.head_sha = lambda: None; doc, why = kis_vault.read(); kis_vault.head_sha = real          # 비공개면 가지 끝 커밋도 못 봄
        say(doc == want, '한국투자 토큰 보관함 — 가지 끝 커밋도 못 볼 때', why)
    else: print('아직 안 함  reach/kis_vault.py 예비 길 — 한국투자 쪽은 따로 붙임(ops/private/README.md)')
    print(f'어긋난 것 {len(BAD)}', BAD if BAD else ''); return 1 if BAD else 0


if __name__ == '__main__': sys.exit(main())

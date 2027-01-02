# -*- coding: utf-8 -*-
"""ghread.py — 이 저장소의 다른 가지에 있는 파일 읽기(2027-01-02).

지금까지는 공개 주소(raw.githubusercontent.com) 하나로만 읽었다. 그 길이 안 되면 읽는 쪽이 조용히 옛 파일을 쓰거나 '확인 불가'가 됐다.
여기서는 공개 주소를 먼저 쓰고(전과 같음 — 되는 동안은 아무것도 달라지지 않는다), 안 될 때만 작업이 받은 실행 토큰으로 GitHub API 에서 같은 파일을 읽는다.
  토큰 찾는 차례: 환경변수 GH_TOKEN → GITHUB_TOKEN → actions/checkout 이 작업 폴더에 남긴 것. 없으면 예비 길 없이 전과 같이 실패한다. 토큰은 찍지 않는다.
  시험: GHREAD=api 로 두면 공개 주소를 건너뛰고 예비 길만 쓴다(워크플로 read-check).
  쓰는 법: ghread.read('vp-data', 'daily/fut.csv') → bytes(둘 다 안 되면 처음 오류를 그대로 냄) · ghread.get(세션, 가지, 경로) → requests 를 쓰는 곳(응답 꼴 그대로)
"""
import base64
import os
import subprocess
import types
import urllib.parse
import urllib.request

REPO = 'june1579-cmd/kospi-dashboard'


def repo():
    return os.environ.get('GITHUB_REPOSITORY') or REPO


def token():
    """실행 토큰(없으면 빈 글). 찍지 않는다"""
    for k in ('GH_TOKEN', 'GITHUB_TOKEN'):
        if os.environ.get(k): return os.environ[k]
    for d in dict.fromkeys([os.environ.get('GITHUB_WORKSPACE'), os.getcwd(), os.path.dirname(os.path.abspath(__file__))]):
        if not d: continue
        try:
            r = subprocess.run(['git', 'config', '--includes', '--get-regexp', r'^http\..*\.extraheader$'], cwd=d, capture_output=True, text=True, timeout=10)
            for line in r.stdout.splitlines():
                v = line.split(' ', 1)[-1]                      # 'AUTHORIZATION: basic <x-access-token:토큰 을 base64 로>'
                if 'basic ' in v.lower():
                    t = base64.b64decode(v.split()[-1]).decode('utf-8', 'replace').partition(':')[2]
                    if t: return t
        except Exception:
            pass
    return ''


def _q(s): return urllib.parse.quote(s, safe='/')


def public_url(ref, path): return f'https://raw.githubusercontent.com/{repo()}/{_q(ref)}/{_q(path)}'


def api(ref, path, timeout=60, where=None):
    """실행 토큰으로 GitHub API 에서 원문(100MB 까지)을 받는다 → bytes. where = 다른 저장소(주인/이름)에서 읽을 때"""
    t = token()
    if not t: raise RuntimeError('실행 토큰 없음')
    req = urllib.request.Request(f'https://api.github.com/repos/{where or repo()}/contents/{_q(path)}?ref={urllib.parse.quote(ref, safe="")}',
                                 headers={'Authorization': 'Bearer ' + t, 'Accept': 'application/vnd.github.raw+json', 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'kospi-dashboard-ghread'})
    with urllib.request.urlopen(req, timeout=timeout) as r: return r.read()


def read(ref, path, timeout=60):
    """파일 내용(bytes). 공개 주소 → 안 되면 API. 둘 다 안 되면 공개 주소의 오류를 그대로 낸다(부르는 쪽의 오류 처리는 전과 같다)"""
    first = None
    if os.environ.get('GHREAD') != 'api':
        try:
            with urllib.request.urlopen(public_url(ref, path), timeout=timeout) as r: return r.read()
        except Exception as e: first = e
    try: b = api(ref, path, timeout)
    except Exception as e: raise (first or e)
    print(f'공개 주소로 못 읽어 실행 권한으로 읽음: {ref}:{path}', flush=True)
    return b


def get(s, ref, path, timeout=60):
    """requests 세션 s 로 공개 주소를 읽는다. 200 이 아니거나 연결이 안 되면 API 로 다시 읽어 같은 꼴(status_code · content · text)로 돌려준다. 그것도 안 되면 처음 응답·오류를 그대로"""
    r = first = None
    if os.environ.get('GHREAD') != 'api':
        try: r = s.get(public_url(ref, path), timeout=timeout)
        except Exception as e: first = e
        if r is not None and r.status_code == 200: return r
    try: b = api(ref, path, timeout)
    except Exception as e:
        if r is not None: return r
        raise (first or e)
    print(f'공개 주소로 못 읽어 실행 권한으로 읽음: {ref}:{path}', flush=True)
    return types.SimpleNamespace(status_code=200, content=b, text=b.decode('utf-8', 'replace'), ok=True)

# -*- coding: utf-8 -*-
"""대시보드 연구소 — 시험 문(2026-12-07). lab/ 로 시작하는 실험 가지가 올라오면 lab-gate 워크플로가
'main 가지의 이 파일'로 판정한다 — 바꾸려는 쪽 코드가 자기 시험을 고칠 수 없게(콜 우위 연구소 진화 시험 문과 같은 방식).

1단계에서 보는 것
  1 잠금: lab/config.json 의 locks 에 걸리는 파일(채점·통과 기준과 장부, 다른 조직의 영역, 워크플로, 감시·알림,
          원자료, 한국투자 접속, 이 시험 자체)을 하나라도 건드리면 탈락
  2 범위: auto_allow 밖의 파일을 고쳤으면 통과해도 '승인 필요'
  3 문법: 바뀐 파이썬 파일이 모두 문법 확인을 통과
  4 시운전: lab/ 코드를 고쳤으면 그 가지의 연구소 계산이 끝까지 도는지(아무 데도 쓰지 않는 --dry)
판정  fail(탈락) · needs_approval(승인 필요) · held(조건 충족 — 전후 성적 비교 시험은 2단계에서 붙으므로 아직 자동 반영하지 않음)

자동 반영(승격)은 이 판정만으로 하지 않는다. 2단계의 lab-promote 가 main 쪽 코드로 잠금을 다시 확인한 뒤에만 한다 —
가지가 자기 워크플로 파일을 고쳐 이 시험을 건너뛰어도 반영되지 않게.

  python3 _base/lab/gate.py --head . --branch lab/20261207-이름 --sha <커밋> --out _gate/result.json
"""
import argparse
import fnmatch
import json
import os
import py_compile
import subprocess
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, config, jsave, stamp   # noqa: E402


def api(path):
    tok = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN') or ''
    req = urllib.request.Request('https://api.github.com' + path, headers={
        'Authorization': 'Bearer ' + tok, 'Accept': 'application/vnd.github+json', 'User-Agent': 'lab-gate'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))


def match(name, patterns):
    return any(fnmatch.fnmatch(name, p) for p in patterns)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--head', default='.')
    ap.add_argument('--branch', required=True)
    ap.add_argument('--sha', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    cfg = config(ROOT)                                      # 기준 가지(main)의 설정
    repo = os.environ.get('GITHUB_REPOSITORY', '')
    res = {'branch': a.branch, 'sha': a.sha[:10], 'at': stamp(), 'verdict': 'fail', 'reasons': [], 'files': [],
           'locked': [], 'outside': [], 'syntax': [], 'dry': None}
    try:
        cmp_ = api('/repos/%s/compare/main...%s' % (repo, urllib.parse.quote(a.sha)))
        files = [(f.get('filename'), f.get('status'), f.get('previous_filename')) for f in (cmp_.get('files') or [])]
        res['ahead'] = cmp_.get('ahead_by')
        if len(files) >= 300:
            res['reasons'].append('바뀐 파일이 300개 이상 — 한 번에 너무 많이 바꿈')
    except Exception as e:
        res['reasons'].append('바뀐 파일 목록을 읽지 못함: %s' % str(e)[:160])
        files = None
    if files is not None:
        names = []
        for name, status, prev in files:
            names.append(name)
            if prev:
                names.append(prev)
        res['files'] = sorted(set(names))
        if not res['files']:
            res['reasons'].append('main 과 다른 파일이 없음')
        res['locked'] = [n for n in res['files'] if match(n, cfg.get('locks') or [])]
        res['outside'] = [n for n in res['files'] if n not in res['locked'] and not match(n, cfg.get('auto_allow') or [])]
        if res['locked']:
            res['reasons'].append('잠금 파일을 건드림: ' + ', '.join(res['locked'][:8]))
        for n in res['files']:
            p = os.path.join(a.head, n)
            if n.endswith('.py') and os.path.isfile(p):
                try:
                    py_compile.compile(p, doraise=True)
                except Exception as e:
                    res['syntax'].append('%s: %s' % (n, str(e)[:160]))
        if res['syntax']:
            res['reasons'].append('문법 오류: ' + ' / '.join(res['syntax'][:4]))
        if any(n.startswith('lab/') and n.endswith('.py') for n in res['files']) and not res['locked'] and not res['syntax']:
            try:
                r = subprocess.run([sys.executable, 'lab/run.py', '--dry'], cwd=a.head, capture_output=True, text=True, timeout=300)
                res['dry'] = {'rc': r.returncode, 'tail': (r.stdout or '')[-300:] + (r.stderr or '')[-300:]}
                if r.returncode != 0:
                    res['reasons'].append('연구소 계산 시운전이 끝까지 돌지 못함')
            except Exception as e:
                res['dry'] = {'rc': -1, 'tail': str(e)[:200]}
                res['reasons'].append('연구소 계산 시운전 실패: %s' % str(e)[:120])
        if not res['reasons']:
            if res['outside']:
                res['verdict'] = 'needs_approval'
                res['reasons'].append('자동 반영 범위 밖의 파일을 고침(승인 필요): ' + ', '.join(res['outside'][:8]))
            else:
                res['verdict'] = 'held'
                res['reasons'].append('잠금·문법·시운전 통과. 전후 성적 비교 시험은 2단계에서 붙으므로 자동 반영은 아직 하지 않음')
    jsave(a.out, res)
    print('시험 문 판정:', {'fail': '탈락', 'needs_approval': '승인 필요', 'held': '조건 충족(보류)'}.get(res['verdict'], res['verdict']))
    for r in res['reasons']:
        print(' -', r)
    return 0


if __name__ == '__main__':
    sys.exit(main())

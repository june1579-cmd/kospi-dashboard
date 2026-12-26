# -*- coding: utf-8 -*-
"""대시보드 연구소 — 시험 문(2026-12-07). lab/ 로 시작하는 실험 가지가 올라오면 lab-gate 워크플로가
'main 가지의 이 파일'로 판정한다 — 바꾸려는 쪽 코드가 자기 시험을 고칠 수 없게(콜 우위 연구소 진화 시험 문과 같은 방식).

1단계에서 보는 것
  1 잠금: lab/config.json 의 locks 에 걸리는 파일(채점·통과 기준과 장부, 다른 조직의 영역, 워크플로, 감시·알림,
          원자료, 한국투자 접속, 이 시험 자체)을 하나라도 건드리면 탈락
  2 범위: auto_allow 밖의 파일을 고쳤으면 통과해도 '승인 필요'
  3 문법: 바뀐 파이썬 파일이 모두 문법 확인을 통과
  4 시운전: lab/ 코드를 고쳤으면 그 가지의 연구소 계산이 끝까지 도는지(아무 데도 쓰지 않는 --dry)
판정  fail(탈락) · needs_approval(승인 필요) · held(조건 충족)

2단계(2026-12-26 사용자 승인 U-1224-26)에서 보는 것 — lab/ 의 파이썬을 고친 가지만, --base-root·--ld·--rt 를 받았을 때만(lab-promote 가 main 쪽 코드로 돌림)
  5 전후 시험: 같은 자료(main 의 판 자료 · lab-data 의 지난 기록 · 지난 거래일들의 실시간 기록)를 main 코드와 가지 코드로 각각 계산해 결과를 칸마다 견준다
       · 어느 쪽이든 계산이 끝까지 못 돌거나, 가지 쪽에 새 주의(errors)가 생기면 탈락
       · 값이 바뀌거나 사라진 칸은 가지의 lab/exp/<가지 이름 끝>.json 의 "change" 에 미리 적은 것이어야 한다(적지 않은 칸이 하나라도 바뀌면 탈락)
       · 새로 생긴 칸은 "add" 에 적고, 손으로 센 표본 "samples" 3개 이상이 계산값과 같아야 한다
     결과는 ba 칸(pass · fail · none). pass 이고 고친 파일이 모두 설정의 promote.files 안이면 lab-promote 가 main 에 반영한다(lab/promote.py).
     판정 낱말은 그대로 held 다(자기 성적표가 읽는 낱말을 바꾸지 않음) — 반영 여부는 ba·promote 칸과 ops/lab_merged.json 이 말한다.

자동 반영(승격)은 가지 쪽 워크플로(lab-gate)의 판정으로 하지 않는다. lab-promote 가 main 쪽 코드로 처음부터 다시 판정한 뒤에만 한다 —
가지가 자기 워크플로 파일을 고쳐 이 시험을 건너뛰어도 반영되지 않게.

  python3 _base/lab/gate.py --head . --branch lab/20261207-이름 --sha <커밋> --out _gate/result.json
  python3 lab/gate.py --head _head --branch … --sha … --out _gate/result.json --base-root . --ld _ld --rt _rt      (lab-promote — 전후 시험까지)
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


STAMP = __import__('re').compile(r'^\d{4}-\d\d-\d\d \d\d:\d\d KST$')
BA_FILES = ('scorecard.json', 'failures.json', 'rt_history.json', 'tasks.json', 'records.json', 'market.json', 'selfscore.json', 'state/built.json')


def flat(o, pre, out):
    """JSON → {길: 값}. 만든 시각처럼 돌릴 때마다 달라지는 칸(built·seen·시각 글)은 뺀다. 목록의 줄은 id·date·(board, sub) 로 이름 붙여 순서가 달라도 같은 줄끼리 견준다."""
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ('built', 'seen') or (isinstance(v, str) and STAMP.match(v)):
                continue
            flat(v, pre + '.' + str(k) if pre else str(k), out)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            key = str(i)
            if isinstance(v, dict):
                key = str(v.get('id') or (v.get('date') if 'feeds' in v else None) or ('%s|%s' % (v.get('board'), v.get('sub')) if v.get('board') and 'sub' in v else i))
            flat(v, '%s.%s' % (pre, key) if pre else key, out)
    else:
        out[pre] = o


def same(a, b):
    if isinstance(a, bool) or isinstance(b, bool) or not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return a == b
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def before_after(head, base_root, ld, rt, branch, cfg):
    """전후 시험. 돌려주는 값: {'state': pass|fail|none, 'days', 'changed', 'added', 'removed', 'undeclared', 'samples', 'why'}"""
    out = {'state': 'none', 'days': [], 'changed': 0, 'added': 0, 'removed': 0, 'undeclared': [], 'samples': None, 'why': []}
    days = sorted(d for d in os.listdir(rt) if os.path.isdir(os.path.join(rt, d)))[-int(((cfg.get('promote') or {}).get('ba_days') or 10)):] if rt and os.path.isdir(rt) else []
    if not days:
        out['why'].append('견줄 지난 거래일의 실시간 기록이 없음 — 전후 시험을 하지 못함')
        return out
    env = {k: v for k, v in os.environ.items() if 'TOKEN' not in k.upper() and 'SECRET' not in k.upper() and 'KEY' not in k.upper()}
    env['PYTHONHASHSEED'] = '0'
    work = os.path.abspath('_ba')
    vals = {}
    for side, code in (('base', base_root), ('head', head)):
        vals[side] = {}
        for d in days:
            o = os.path.join(work, side, d)
            try:
                r = subprocess.run([sys.executable, os.path.join(os.path.abspath(code), 'lab', 'run.py'), '--date', d, '--root', os.path.abspath(base_root), '--prev', os.path.abspath(ld),
                                    '--rt', os.path.abspath(os.path.join(rt, d)), '--out', o], cwd=os.path.abspath(code), capture_output=True, text=True, timeout=300, env=env)
                rc, tail = r.returncode, (r.stdout or '')[-200:] + (r.stderr or '')[-300:]
            except Exception as e:
                rc, tail = -1, str(e)[:200]
            if rc != 0:
                out['state'] = 'fail'
                out['why'].append('%s 코드가 %s 계산을 끝까지 못 돎: %s' % ('main' if side == 'base' else '가지', d, tail.strip()[-200:]))
                return out
            f = {}
            for name in BA_FILES:
                try:
                    j = json.load(open(os.path.join(o, name), encoding='utf-8'))
                except Exception:
                    continue
                flat(j, name + ':', f)
            vals[side][d] = {k.replace(':.', ':', 1): v for k, v in f.items()}
    out['days'] = days
    man = {}
    mp = os.path.join(head, 'lab', 'exp', branch.split('/')[-1] + '.json')
    if os.path.isfile(mp):
        try:
            man = json.load(open(mp, encoding='utf-8')) or {}
        except Exception as e:
            out['state'] = 'fail'
            out['why'].append('실험 설명 파일(%s)을 읽지 못함: %s' % (os.path.relpath(mp, head), str(e)[:100]))
            return out
    chg_ok, add_ok = [str(x) for x in man.get('change') or []], [str(x) for x in man.get('add') or []]
    added_paths = {}
    for d in days:
        b, h = vals['base'][d], vals['head'][d]
        new_err = [e for e in (json.load(open(os.path.join(work, 'head', d, 'state', 'built.json'), encoding='utf-8')).get('errors') or [])
                   if e not in (json.load(open(os.path.join(work, 'base', d, 'state', 'built.json'), encoding='utf-8')).get('errors') or [])]
        if new_err:
            out['state'] = 'fail'
            out['why'].append('가지 코드에서 %s 계산에 새 주의가 생김: %s' % (d, ' / '.join(new_err)[:200]))
            return out
        for k in sorted(set(b) | set(h)):
            if k.startswith('state/built.json:errors'):
                continue
            if k not in h:
                out['removed'] += 1
                if not match(k, chg_ok):
                    out['undeclared'].append('%s 사라짐: %s' % (d, k))
            elif k not in b:
                out['added'] += 1
                added_paths[(d, k)] = h[k]
                if not match(k, add_ok):
                    out['undeclared'].append('%s 새로 생김: %s' % (d, k))
            elif not same(b[k], h[k]):
                out['changed'] += 1
                added_paths[(d, k)] = h[k]
                if not match(k, chg_ok):
                    out['undeclared'].append('%s 바뀜: %s (%s → %s)' % (d, k, str(b[k])[:30], str(h[k])[:30]))
    if out['undeclared']:
        out['state'] = 'fail'
        out['why'].append('미리 적지 않은 칸이 바뀜 %d곳(lab/exp/%s.json 의 change·add 에 없음) — 예: %s' % (len(out['undeclared']), branch.split('/')[-1], ' / '.join(out['undeclared'][:3])))
        out['undeclared'] = out['undeclared'][:20]
        return out
    if out['added']:
        sm = man.get('samples') or []
        good = [s for s in sm if isinstance(s, dict) and (str(s.get('date')), str(s.get('path'))) in added_paths and same(added_paths[(str(s.get('date')), str(s.get('path')))], s.get('value'))]
        out['samples'] = '%d/%d' % (len(good), len(sm))
        if len(sm) < 3 or len(good) < len(sm):
            out['state'] = 'fail'
            out['why'].append('새 칸 %d곳 — 손으로 센 표본이 3개 이상이고 모두 계산값과 같아야 함(맞은 것 %s)' % (out['added'], out['samples']))
            return out
    out['state'] = 'pass'
    out['why'].append('전후 시험 통과 — 지난 %d거래일 · 바뀐 칸 %d · 새 칸 %d · 사라진 칸 %d(모두 미리 적은 것) · 새 주의 0' % (len(days), out['changed'], out['added'], out['removed']))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base-root', default='')
    ap.add_argument('--ld', default='')
    ap.add_argument('--rt', default='')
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
                res['reasons'].append('잠금·문법·시운전 통과')
        lab_py = [n for n in res['files'] if n.startswith('lab/') and n.endswith('.py')]
        if res['verdict'] in ('held', 'needs_approval') and lab_py and a.base_root and a.ld:
            ba = before_after(a.head, a.base_root, a.ld, a.rt, a.branch, cfg)
            res['ba'] = ba
            res['reasons'] += ba['why']
            if ba['state'] == 'fail':
                res['verdict'] = 'fail'
        elif res['verdict'] == 'held':
            res['ba'] = {'state': 'none'}
            res['reasons'].append('연구소 계산 코드(lab/*.py)를 고친 가지가 아니어서 전후 시험 대상이 아님 — 자동 반영하지 않음' if not lab_py else '전후 시험은 lab-promote 가 main 쪽 코드로 따로 돌림')
        pf = (cfg.get('promote') or {}).get('files') or []
        gone = [f.get('filename') for f in (cmp_.get('files') or []) if f.get('status') in ('removed', 'renamed')] if files is not None else []
        res['promote'] = bool(res['verdict'] == 'held' and (res.get('ba') or {}).get('state') == 'pass' and (cfg.get('promote') or {}).get('active')
                              and res['files'] and all(match(n, pf) for n in res['files']) and not gone)
        if res['verdict'] == 'held' and (res.get('ba') or {}).get('state') == 'pass' and not res['promote']:
            res['reasons'].append('전후 시험은 통과했지만 자동 반영 대상(연구소 자신의 계산 코드만 · 지우거나 이름을 바꾼 파일 없음)이 아니어서 반영하지 않음')
    jsave(a.out, res)
    print('시험 문 판정:', {'fail': '탈락', 'needs_approval': '승인 필요', 'held': '조건 충족(보류)'}.get(res['verdict'], res['verdict']))
    for r in res['reasons']:
        print(' -', r)
    return 0


if __name__ == '__main__':
    sys.exit(main())

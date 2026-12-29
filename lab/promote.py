# -*- coding: utf-8 -*-
"""대시보드 연구소 — 2단계 자동 반영·되돌림(2026-12-26 사용자 승인 U-1224-26). 이 파일은 잠금 파일이다(사용자만 바꾼다).
워크플로 lab-promote(반영)와 lab-ledger(지켜보기)가 'main 가지의 이 파일'로만 돈다. Claude·키·한국투자 호출 없음.

  rt     : 전후 시험에 쓸 지난 거래일들의 실시간 기록을 꺼낸다(받아 둔 intraday-flow·theme-data 가지에서)
             python3 lab/promote.py rt --ld _ld --out _rt
  apply  : 시험 문(lab/gate.py)이 main 쪽 코드로 낸 판정이 'promote: true' 일 때만 가지의 파일을 main 작업 폴더에 옮겨 적는다(커밋·올리기는 워크플로가 함)
             python3 lab/promote.py apply --result _gate/result.json --head _head --ld _ld
           다시 확인하는 것: 스위치(promote.active) · 고친 파일이 모두 promote.files 안 · 잠금 파일 없음 · 지금 지켜보는 중인 다른 반영과 같은 파일이 아님
           적는 것: lab-data 의 promoted.json(지켜보기 장부) · ops/lab_merged.json(자기 성적표가 '반영'으로 세는 장부)
  watch  : 매일 계산 뒤. 지켜보는 반영마다 — 그날 계산이 실패했거나 주의(errors)에 반영 때 없던 줄이 생겼으면 되돌린다(반영 전 내용으로 다시 적음).
           반영한 날 뒤의 날짜로 watch_days(5) 거래일을 탈 없이 지나면 '유지'로 닫는다(지난 날짜를 다시 계산한 것은 세지 않음 — 2026-12-29 사용자 승인 U-1228-10). 되돌릴 때 그 파일이 반영 뒤 또 바뀌어 있으면 손대지 않고 '사람 확인'으로 남긴다
             python3 lab/promote.py watch --ld _ld --date 2026-12-28 --calc success
출력($GITHUB_OUTPUT): did=apply|revert|none · msg=<커밋 글>
"""
import argparse
import fnmatch
import hashlib
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, config, jload, jsave, stamp, today   # noqa: E402


def match(name, patterns):
    return any(fnmatch.fnmatch(name, p) for p in patterns)


def sha(path):
    try:
        return hashlib.sha256(open(path, 'rb').read()).hexdigest()
    except OSError:
        return None


def git(*a, binary=False):
    r = subprocess.run(['git', '-C', ROOT, *a], capture_output=True, timeout=120)
    return (r.stdout if binary else r.stdout.decode('utf-8', 'replace')) if r.returncode == 0 else None


def out(did, msg=''):
    print('결과:', did, msg)
    p = os.environ.get('GITHUB_OUTPUT')
    if p:
        with open(p, 'a', encoding='utf-8') as f:
            f.write('did=%s\nmsg=%s\n' % (did, msg.replace('\n', ' ')[:200]))
    return 0


def cmd_rt(a):
    cfg = config(ROOT)
    n = int((cfg.get('promote') or {}).get('ba_days') or 10)
    hist = jload(os.path.join(a.ld, 'rt_history.json'), []) or []
    days = sorted({str(x.get('date')) for x in hist if x.get('date')})[-n:]
    names = (git('ls-tree', '-r', '--name-only', 'origin/intraday-flow') or '').split('\n')
    nights = sorted(x for x in names if x.endswith('_night.csv'))
    for d in days:
        o = os.path.join(a.out, d)
        os.makedirs(o, exist_ok=True)
        for k in ('tick', 'x', 'prog', 'money'):
            b = git('show', 'origin/intraday-flow:flow/%s/%s_%s.csv' % (d[:7], d, k), binary=True)
            if b:
                open(os.path.join(o, k + '.csv'), 'wb').write(b)
        nb = [x for x in nights if os.path.basename(x)[:10] < d]
        if nb:
            b = git('show', 'origin/intraday-flow:' + nb[-1], binary=True)
            if b:
                open(os.path.join(o, 'night.csv'), 'wb').write(b)
                open(os.path.join(o, 'night.date'), 'w').write(os.path.basename(nb[-1])[:10] + '\n')
        b = git('show', 'origin/theme-data:grp5/%s.csv.gz' % d, binary=True)
        if b:
            open(os.path.join(o, 'grp5.csv.gz'), 'wb').write(b)
        print(d, sorted(os.listdir(o)))
    print('전후 시험에 쓸 날 %d개' % len(days))
    return 0


def cmd_apply(a):
    cfg = config(ROOT)
    pr = cfg.get('promote') or {}
    res = jload(a.result, {}) or {}
    files = [str(f) for f in res.get('files') or []]
    why = ''
    if not pr.get('active'):
        why = '자동 반영 스위치가 꺼져 있음(lab/config.json promote.active)'
    elif not res.get('promote') or res.get('verdict') != 'held' or (res.get('ba') or {}).get('state') != 'pass':
        why = '반영 대상 아님(판정 %s · 전후 시험 %s)' % (res.get('verdict'), (res.get('ba') or {}).get('state'))
    elif not files or not all(match(f, pr.get('files') or []) for f in files):
        why = '자동 반영 범위(promote.files) 밖의 파일이 있음'
    elif any(match(f, cfg.get('locks') or []) for f in files):
        why = '잠금 파일이 있음'
    book = jload(os.path.join(a.ld, 'promoted.json'), None) or {'note': '연구소 2단계 자동 반영 장부(lab/promote.py 만 씀). state: watch(지켜보는 중) · kept(유지) · reverted(되돌림) · check(사람 확인)', 'items': []}
    busy = {f for x in book['items'] if x.get('state') == 'watch' for f in x.get('files') or []}
    if not why and busy & set(files):
        why = '같은 파일의 앞 반영을 아직 지켜보는 중: ' + ', '.join(sorted(busy & set(files)))
    if not why and any(not os.path.isfile(os.path.join(a.head, f)) for f in files):
        why = '가지에 없는 파일이 있음(지우기는 자동 반영하지 않음)'
    if why:
        return out('none', why)
    before = {}
    for f in files:
        dst = os.path.join(ROOT, f)
        before[f] = sha(dst)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(open(os.path.join(a.head, f), 'rb').read())
    built = jload(os.path.join(a.ld, 'state', 'built.json'), {}) or {}
    book['items'].append({'id': res.get('branch'), 'sha': res.get('sha'), 'at': stamp(), 'files': files, 'main_before': (git('rev-parse', 'HEAD') or '').strip(),
                          'before': before, 'after': {f: sha(os.path.join(ROOT, f)) for f in files}, 'errors_before': built.get('errors') or [],
                          'days': [], 'state': 'watch', 'ba': {k: (res.get('ba') or {}).get(k) for k in ('days', 'changed', 'added', 'removed', 'samples')}})
    book['items'] = book['items'][-200:]
    jsave(os.path.join(a.ld, 'promoted.json'), book)
    mp = os.path.join(ROOT, 'ops', 'lab_merged.json')
    mg = jload(mp, None) or {'merged': []}
    mg.setdefault('merged', []).append({'id': res.get('branch'), 'sha': res.get('sha'), 'date': today(), 'by': '연구소 2단계 자동 반영(전후 시험 통과 — U-1224-26)'})
    jsave(mp, mg)
    os.makedirs(os.path.dirname(os.path.abspath(a.result)), exist_ok=True)
    open(os.path.join(os.path.dirname(os.path.abspath(a.result)), 'apply_files.txt'), 'w', encoding='utf-8').write('\n'.join(files) + '\n')
    return out('apply', '연구소 실험 자동 반영 %s — 전후 시험 통과(%s)' % (res.get('branch'), ', '.join(files)[:120]))


def cmd_watch(a):
    cfg = config(ROOT)
    n = int((cfg.get('promote') or {}).get('watch_days') or 5)
    bp = os.path.join(a.ld, 'promoted.json')
    book = jload(bp, None)
    if not book or not any(x.get('state') == 'watch' for x in book.get('items') or []):
        return out('none', '지켜보는 반영 없음')
    built = jload(os.path.join(a.ld, 'state', 'built.json'), {}) or {}
    msgs, changed = [], False
    for x in book['items']:
        if x.get('state') != 'watch':
            continue
        new_err = [e for e in (built.get('errors') or []) if e not in (x.get('errors_before') or [])] if built.get('date') == a.date else []
        bad = '그날 계산이 실패함' if a.calc == 'failure' else ('계산 주의에 새 줄: ' + ' / '.join(new_err)[:160] if new_err else '')
        if not bad:
            since = str(x.get('at') or '')[:10]      # 반영한 날 — 이 뒤의 날짜만 지켜본 날(12-18 을 손으로 다시 계산한 것이 하루로 세어진 일, U-1228-10). 앞서 적힌 날짜는 지우지 않고 세지만 않는다
            if a.calc == 'success' and built.get('date') == a.date and a.date > since and a.date not in x['days']:
                x['days'].append(a.date)
                changed = True
                if sum(1 for d in x['days'] if d > since) >= n:
                    x['state'], x['closed'] = 'kept', stamp()
            continue
        changed = True
        moved = [f for f in x['files'] if sha(os.path.join(ROOT, f)) != (x.get('after') or {}).get(f)]
        if moved:
            x['state'], x['closed'], x['why'] = 'check', stamp(), bad + ' — 되돌리려 했으나 반영 뒤 또 바뀐 파일이 있어 손대지 않음: ' + ', '.join(moved)
            continue
        okay = True
        for f in x['files']:
            if (x.get('before') or {}).get(f) is None:          # 반영 때 새로 생긴 파일 — 지우지 않고 그대로 둠(지우기는 자동으로 하지 않음). 쓰는 곳이 되돌아가므로 영향 없음
                continue
            if git('cat-file', '-e', str(x.get('main_before')) + '^{commit}') is None:
                git('fetch', '-q', '--depth=1', 'origin', str(x.get('main_before')))      # 얕게 받은 작업 폴더에는 반영 전 커밋이 없다
            b = git('show', '%s:%s' % (x.get('main_before'), f), binary=True)
            if b is None or hashlib.sha256(b).hexdigest() != x['before'][f]:
                okay = False
                break
            open(os.path.join(ROOT, f), 'wb').write(b)
        if not okay:
            git('checkout', '--', *x['files'])
            x['state'], x['closed'], x['why'] = 'check', stamp(), bad + ' — 반영 전 내용을 찾지 못해 되돌리지 못함'
            continue
        x['state'], x['closed'], x['why'] = 'reverted', stamp(), bad
        mp = os.path.join(ROOT, 'ops', 'lab_merged.json')
        mg = jload(mp, None) or {'merged': []}
        mg['merged'] = [m for m in mg.get('merged') or [] if not (m.get('id') == x.get('id') and m.get('sha') == x.get('sha'))]
        jsave(mp, mg)
        msgs.append('%s(%s)' % (x.get('id'), bad[:60]))
    if changed:
        jsave(bp, book)
    chk = [x.get('id') for x in book['items'] if x.get('state') == 'check' and str(x.get('closed') or '')[:10] == today()]
    if chk:
        print('::warning::연구소 자동 반영을 되돌리지 못해 사람 확인이 필요함: ' + ', '.join(map(str, chk)))
    return out('revert', '연구소 실험 되돌림 ' + ' · '.join(msgs)) if msgs else out('none', '지켜봄' if changed else '바뀐 것 없음')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['rt', 'apply', 'watch'])
    ap.add_argument('--ld', default='_ld')
    ap.add_argument('--out', default='_rt')
    ap.add_argument('--result', default='_gate/result.json')
    ap.add_argument('--head', default='_head')
    ap.add_argument('--date', default='')
    ap.add_argument('--calc', default='success')
    a = ap.parse_args()
    return {'rt': cmd_rt, 'apply': cmd_apply, 'watch': cmd_watch}[a.cmd](a)


if __name__ == '__main__':
    sys.exit(main())

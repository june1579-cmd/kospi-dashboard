# -*- coding: utf-8 -*-
"""가지 정리 — 2026-12-14 업그레이드 요청 U-1213-6(사용자 승인 12-13 16:58). 워크플로 branch-clean(손 실행만)이 부른다.

ops/branch_clean.json 의 목록에 있는 가지만, 가지마다
  ① 보관 태그 archive/<가지>-<YYYYMMDD>(KST 날짜)를 그 가지 끝 커밋에 만들고
  ② 태그가 같은 커밋을 가리키는 것을 다시 읽어 확인한 뒤에만
  ③ 가지를 지운다(git ref 삭제 — force push 아님).
결과(가지·마지막 커밋·태그·상태)는 ops/out/branch_clean.json.
되살리기: --restore <가지> — 그 가지의 가장 늦은 보관 태그에서 가지를 다시 만든다(목록에 있는 가지만).
  단, 그 가지의 워크플로 파일(.github/workflows)이 main 과 다르면 GitHub 가 실행 토큰의 가지 만들기를 거부한다(HTTP 403, 2026-12-14 실행 49280907680 — keycheck).
  그때는 쓰기 권한이 있는 곳에서 손으로: git fetch origin refs/tags/archive/<가지>-<날짜> && git push origin 'archive/<가지>-<날짜>^{commit}:refs/heads/<가지>'
  (또는 GitHub 화면 → Tags → 그 태그 → 가지 만들기). 2026-12-14 이 방법으로 keycheck 를 되살렸다가 이 워크플로로 다시 지워 확인함.
거부: 목록에 없는 가지, main·deriv-research·validation·이름이 -data 로 끝나는 가지·자료 가지(PROTECT). 비밀값 없음(실행 토큰만).
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

REPO = os.environ.get('GITHUB_REPOSITORY', 'june1579-cmd/kospi-dashboard')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 2026-12-20 U-1220-8 ①(사용자 승인): 워크플로·웹판이 읽는 자료 가지 4개 더함 — pc-bars(why-test.yml)·theme-bars(theme-combo.yml)·pub-watch(docs/fo/uswalls.js)·probe(probe.yml)
PROTECT = {'main', 'deriv-research', 'validation', 'intraday-flow', 'krx-lock', 'kis-token', 'opt-live', 'short-history', 'stockpat-web', 'us-bars', 'reach-bars',
           'pc-bars', 'theme-bars', 'pub-watch', 'probe'}
KST = ZoneInfo('Asia/Seoul')


def gh(*args, ok404=False):
    p = subprocess.run(['gh', 'api', *args], capture_output=True, text=True)
    if p.returncode != 0:
        if ok404 and ('404' in p.stderr or 'Not Found' in p.stderr): return None
        raise RuntimeError(f"gh api {' '.join(args)[:120]} 실패: {p.stderr.strip()[:200]}")
    return json.loads(p.stdout) if p.stdout.strip() else {}


def protected(b):
    return b in PROTECT or b.endswith('-data') or b.startswith('archive/')


def ref_sha(kind, name):
    r = gh(f'repos/{REPO}/git/ref/{kind}/{name}', ok404=True)
    if r is None or isinstance(r, list): return None   # 목록이 오면 정확히 같은 이름이 없는 것(앞부분만 같은 것들)
    return r['object']['sha'] if r.get('ref') == f'refs/{kind}/{name}' else None


def clean(items, dry, today):
    out = []
    for it in items:
        b = it['name']; row = dict(name=b, approval=it.get('approval', ''), sha='', tag='', status='')
        if protected(b): row['status'] = '거부(자료 가지·main)'; out.append(row); continue
        sha = ref_sha('heads', b)
        if not sha: row['status'] = '이미 없음'; out.append(row); continue
        row['sha'] = sha; tag, t = '', None
        # 같은 날 되살렸다 다시 지우는 경우(가지에 새 커밋이 생김) 같은 이름 태그가 다른 커밋을 가리키면 -2·-3… 을 붙인다(옛 태그는 그대로) — 2026-12-14 keycheck
        for k in range(1, 10):
            tg = f'archive/{b}-{today}' + (f'-{k}' if k > 1 else ''); tt = ref_sha('tags', tg)
            if tt is None or tt == sha: tag, t = tg, tt; break
        row['tag'] = tag
        if not tag: row['status'] = '멈춤: 오늘 보관 태그 이름 9개가 모두 다른 커밋을 가리킴'; out.append(row); continue
        if dry: row['status'] = '시험(지우지 않음)' + (' · 태그 있음' if t else ''); out.append(row); continue
        if not t: gh('-X', 'POST', f'repos/{REPO}/git/refs', '-f', f'ref=refs/tags/{tag}', '-f', f'sha={sha}')
        for _ in range(6):   # 만든 직후에는 읽기가 잠깐 늦을 수 있음(2026-12-14 실행 49281569087) — 2초씩 6번까지
            if ref_sha('tags', tag) == sha: break
            time.sleep(2)
        else: row['status'] = '멈춤: 보관 태그 확인 실패(지우지 않음)'; out.append(row); continue
        gh('-X', 'DELETE', f'repos/{REPO}/git/refs/heads/{b}')
        row['status'] = '지움' if ref_sha('heads', b) is None else '멈춤: 지운 뒤에도 가지가 보임'
        out.append(row)
    return out


def restore(b, names):
    row = dict(name=b, approval='되살리기', sha='', tag='', status='')
    if b not in names or protected(b): row['status'] = '거부(목록에 없는 가지)'; return [row]
    if ref_sha('heads', b): row['status'] = '이미 있음'; return [row]
    tags = gh(f'repos/{REPO}/git/matching-refs/tags/archive/{b}-', ok404=True) or []
    pat = re.compile(rf'^refs/tags/archive/{re.escape(b)}-(\d{{8}})(?:-(\d))?$')
    tags = sorted((m.group(1), int(m.group(2) or 1), t['object']['sha'], t['ref'][10:]) for t in tags if (m := pat.match(t['ref'])))
    if not tags: row['status'] = '보관 태그 없음'; return [row]
    _, _, sha, tag = tags[-1]; row.update(sha=sha, tag=tag)
    try: gh('-X', 'POST', f'repos/{REPO}/git/refs', '-f', f'ref=refs/heads/{b}', '-f', f'sha={sha}')
    except RuntimeError as e:   # 워크플로 파일이 main 과 다른 가지는 실행 토큰으로 만들 수 없음 — 손으로(머리말)
        row['status'] = '멈춤: 되살리기 거부(실행 토큰 — 워크플로 파일이 다른 가지) · 손으로: git push origin ' + f"'{tag}^{{commit}}:refs/heads/{b}'" + f' · {str(e)[-80:]}'; return [row]
    row.update(sha=sha, tag=tag, status='되살림' if ref_sha('heads', b) == sha else '멈춤: 되살린 뒤 확인 실패')
    return [row]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--dry', action='store_true'); ap.add_argument('--restore', default='')
    a = ap.parse_args()
    cfg = json.load(open(os.path.join(ROOT, 'ops', 'branch_clean.json'), encoding='utf-8'))
    items = cfg.get('branches', []); names = {x['name'] for x in items}
    now = dt.datetime.now(KST)
    rows = restore(a.restore.strip(), names) if a.restore.strip() else clean(items, a.dry, now.strftime('%Y%m%d'))
    for r in rows: print(f"{r['name']:40s} {r['sha'][:7]:8s} {r['tag']:55s} {r['status']}")
    res = dict(at=now.strftime('%Y-%m-%d %H:%M KST'), run=os.environ.get('GITHUB_RUN_ID', ''), mode='되살리기' if a.restore.strip() else ('시험' if a.dry else '지우기'), rows=rows)
    os.makedirs(os.path.join(ROOT, 'ops', 'out'), exist_ok=True)
    with open(os.path.join(ROOT, 'ops', 'out', 'branch_clean.json'), 'w', encoding='utf-8') as f: json.dump(res, f, ensure_ascii=False, indent=1)
    bad = [r for r in rows if r['status'].startswith('멈춤')]
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()

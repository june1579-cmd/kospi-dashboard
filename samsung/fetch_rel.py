#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""삼성전자 분석창 — 릴리스(rtrec-YYYY-MM·futrec-YYYY-MM)에서 그날 기록 파일을 받아 둔다(GitHub REST, GH_TOKEN 있으면 씀 — 공개 저장소라 없어도 됨).
  python samsung/fetch_rel.py --date 2026-12-23 --out _rel [--repo june1579-cmd/kospi-dashboard] [--next]   (--next: 다음 날 새벽 선물 파일(야간 세션 끝)도)
받는 것: un_날짜_*.csv.gz(통합 호가·체결) · inv_날짜_*.csv.gz(투자자별 조회) · fx_날짜_*.csv.gz(선물 원문, --next 면 다음 날 00~06시 것도). 이미 같은 크기로 있으면 건너뜀."""
import argparse, json, os, sys, time, urllib.request
from datetime import datetime, timedelta


def api(url, token, raw=False):
    req = urllib.request.Request(url, headers={'Accept': 'application/octet-stream' if raw else 'application/vnd.github+json', 'User-Agent': 'samsung-fetch', **({'Authorization': 'Bearer ' + token} if token else {})})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r: return r.read()
        except Exception as e:
            if i == 3: raise
            print('  다시 시도', url.rsplit('/', 1)[-1], type(e).__name__, flush=True); time.sleep(5 * (i + 1))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--date', required=True); ap.add_argument('--out', required=True); ap.add_argument('--repo', default=os.environ.get('GITHUB_REPOSITORY', 'june1579-cmd/kospi-dashboard'))
    ap.add_argument('--next', action='store_true'); ap.add_argument('--only', default='', help='un,fx,inv 가운데 골라 받기(비우면 전부)')
    A = ap.parse_args(); token = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN') or ''
    os.makedirs(A.out, exist_ok=True); only = set(x for x in A.only.split(',') if x)
    dates = A.date.split('..') if '..' in A.date else [A.date]
    d0 = datetime.strptime(dates[0], '%Y-%m-%d'); d1 = datetime.strptime(dates[-1], '%Y-%m-%d'); want = []
    d = d0
    while d <= d1:
        want.append(d.strftime('%Y-%m-%d')); d += timedelta(days=1)
    nxt = (d1 + timedelta(days=1)).strftime('%Y-%m-%d') if A.next else None
    months = sorted({x[:7] for x in want + ([nxt] if nxt else [])})
    got = 0; skipped = 0
    for ym in months:
        for tag in (f'rtrec-{ym}', f'futrec-{ym}'):
            try: rel = json.loads(api(f'https://api.github.com/repos/{A.repo}/releases/tags/{tag}', token))
            except Exception as e: print(f'{tag}: 없음({type(e).__name__})', flush=True); continue
            for a in rel.get('assets') or []:
                n = a['name']
                kind = n.split('_')[0]
                if only and kind not in only: continue
                dpart = n.split('_')[1] if '_' in n else ''
                ok = (kind in ('un', 'inv', 'fx') and dpart in want) or (kind == 'fx' and nxt and dpart == nxt and n[:-7].split('_')[-1].isdigit() and int(n[:-7].split('_')[-1]) < 7)
                if not ok: continue
                p = os.path.join(A.out, n)
                if os.path.exists(p) and os.path.getsize(p) == a['size']: skipped += 1; continue
                data = api(a['url'], token, raw=True); open(p, 'wb').write(data); got += 1
    print(f'받음 {got} · 있던 것 {skipped} → {A.out}', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())

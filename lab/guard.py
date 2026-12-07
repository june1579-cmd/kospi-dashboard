# -*- coding: utf-8 -*-
"""대시보드 연구소 — 차단기·예산(2026-12-07). 연구소 워크플로의 첫 단계에서 돈다.

  · lab/config.json 의 switch.active 가 false 면 연구소 계산을 모두 건너뛴다(사용자가 끄는 스위치)
  · 오늘(한국 날짜) 연구소 워크플로(이름이 lab- 로 시작)의 실행 수·실행 시간이 상한을 넘으면 건너뛴다
  · 무거운 시험(heavy)은 장중(평일 09:00~15:30)에는 건너뛴다 — 다른 수집·계산을 기다리게 하지 않는다
GitHub 에 물어보는 일이 실패하면 막지 않고 진행한다(차단기 고장으로 연구소가 멈추지 않게) — 그 사실은 로그에 남긴다.
결과는 $GITHUB_OUTPUT 의 proceed=true/false 와 reason 으로 넘긴다. 이 파일은 잠금 파일이다.

  python3 lab/guard.py [light|heavy]
"""
import datetime
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import KST, config, now   # noqa: E402


def api(path):
    tok = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN') or ''
    req = urllib.request.Request('https://api.github.com' + path, headers={
        'Authorization': 'Bearer ' + tok, 'Accept': 'application/vnd.github+json', 'User-Agent': 'lab-guard'})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode('utf-8'))


def usage_today(repo):
    start = now().replace(hour=0, minute=0, second=0, microsecond=0).astimezone(datetime.timezone.utc)
    q = '/repos/%s/actions/runs?per_page=100&created=%%3E%%3D%s' % (repo, start.strftime('%Y-%m-%dT%H:%M:%SZ'))
    runs = [r for r in (api(q).get('workflow_runs') or []) if str(r.get('name') or '').startswith('lab-')]
    minutes = 0.0
    for r in runs:
        try:
            a = datetime.datetime.strptime(r['run_started_at'], '%Y-%m-%dT%H:%M:%SZ')
            b = datetime.datetime.strptime(r['updated_at'], '%Y-%m-%dT%H:%M:%SZ')
            if r.get('status') == 'completed':
                minutes += max(0.0, (b - a).total_seconds() / 60.0)
        except Exception:
            continue
    return len(runs), round(minutes, 1)


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else 'light'
    cfg = config()
    proceed, reason = True, '진행'
    if not ((cfg.get('switch') or {}).get('active', True)):
        proceed, reason = False, '연구소 스위치가 꺼져 있음(lab/config.json switch.active=false)'
    t = now()
    if proceed and kind == 'heavy' and t.weekday() < 5 and (9 * 60) <= (t.hour * 60 + t.minute) < (15 * 60 + 30):
        proceed, reason = False, '장중(09:00~15:30)에는 무거운 시험을 돌리지 않음'
    if proceed:
        b = cfg.get('budget') or {}
        try:
            n, minutes = usage_today(os.environ.get('GITHUB_REPOSITORY', ''))
            print('오늘 연구소 실행 %d번 · %.1f분 (상한 %s번 · %s분)' % (n, minutes, b.get('max_runs_per_day'), b.get('max_minutes_per_day')))
            if b.get('max_runs_per_day') and n > int(b['max_runs_per_day']):
                proceed, reason = False, '오늘 연구소 실행 수 상한(%s번)을 넘음' % b['max_runs_per_day']
            elif b.get('max_minutes_per_day') and minutes > float(b['max_minutes_per_day']):
                proceed, reason = False, '오늘 연구소 실행 시간 상한(%s분)을 넘음' % b['max_minutes_per_day']
        except Exception as e:
            print('사용량을 읽지 못해 막지 않고 진행:', str(e)[:160])
    print('차단기:', reason)
    out = os.environ.get('GITHUB_OUTPUT')
    if out:
        with open(out, 'a', encoding='utf-8') as f:
            f.write('proceed=%s\nreason=%s\n' % ('true' if proceed else 'false', reason))
    return 0


if __name__ == '__main__':
    sys.exit(main())

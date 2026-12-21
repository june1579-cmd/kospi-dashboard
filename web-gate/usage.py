"""Cloudflare Worker 요청 수(계정 전체, 어제·오늘) — web-gate 워크플로가 적어 둔다.

무료 계정은 Worker 요청이 하루 10만(UTC 0시에 새로 셈, 모든 Worker 합)이고, 넘으면 중계소(kospi-rt-relay)까지 같이 막힌다.
잠금 관문(kospi-web)은 웹판의 모든 요청을 받으므로 늘어난 몫을 지켜본다. 토큰에 분석 읽기 권한이 없으면 그렇다고만 적고 끝낸다.
비밀값(이름만): CF_TOKEN(=CLOUDFLARE_API_TOKEN) · CF_ACC(=CLOUDFLARE_ACCOUNT_ID, 없으면 토큰으로 찾음)

2026-12-21 업그레이드 요청 U-1220-7: 하루 합계를 날짜별 파일(--file, docs/ops/data/cf_usage.json)에 남긴다.
  · 어제(UTC) 최종 합계가 파일에 없으면(final 줄 없음) 어떤 실행이든 그 자리에서 읽어 한 줄 적는다(UTC 00:10 전은 집계가 덜 끝났을 수 있어 기다림).
  · 오늘 값은 50,000 을 넘은 뒤, 1만 단위가 바뀔 때만(5만·6만·…) 같은 파일에 갱신 — 커밋을 하루 1번(5만을 넘은 날만 몇 번 더)으로 줄이려고.
  · --print 가 없고 적을 것도 없으면 Cloudflare 를 부르지 않고 끝낸다. 최근 60일만 남긴다. 감시(watchdog.py)가 8만 이상이면 알린다.
"""
import datetime as dt
import json
import os
import sys
import urllib.request

LIMIT = 100_000
TODAY_FROM = 50_000    # 오늘 값을 파일에 적기 시작하는 선(U-1220-7)
STEP = 10_000          # 오늘 값은 이 단위가 바뀔 때만 다시 적음
KEEP_DAYS = 60


def api(tok, url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def load(path):
    try:
        rows = json.load(open(path, encoding='utf-8')).get('days', [])
        return [r for r in rows if isinstance(r, dict) and r.get('date')]
    except Exception:
        return []


def save(path, rows, now):
    rows = sorted(rows, key=lambda r: r['date'])[-KEEP_DAYS:]
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    body = {'note': 'Cloudflare Worker 요청 수(계정 전체, UTC 날짜별) — 무료 한도 하루 100,000. final=false 는 그날 중간값. web-gate/usage.py 가 적음(U-1220-7)',
            'limit': LIMIT, 'updated': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'days': rows}
    open(path, 'w', encoding='utf-8').write(json.dumps(body, ensure_ascii=False, indent=1) + '\n')


def main():
    args = sys.argv[1:]
    path = args[args.index('--file') + 1] if '--file' in args else ''
    show = '--print' in args or not path
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    d0 = now.replace(hour=0, minute=0, second=0)
    yday = (d0 - dt.timedelta(days=1)).strftime('%Y-%m-%d')
    rows = load(path) if path else []
    need_y = bool(path) and now >= d0 + dt.timedelta(minutes=10) and not any(r['date'] == yday and r.get('final') for r in rows)
    if not show and not need_y:
        why = '이미 적혀 있음' if now >= d0 + dt.timedelta(minutes=10) else 'UTC 00:10 뒤에 적음(집계 마무리 기다림)'
        print(f'사용량: 어제({yday}) 합계 {why} — 이번 실행은 건너뜀(매시 0~3분 실행 때만 읽음)')
        return
    tok, acc = os.environ.get('CF_TOKEN', '').strip(), os.environ.get('CF_ACC', '').strip()
    if not tok:
        print('사용량: 토큰 없음 — 건너뜀')
        return
    if not acc:
        try:
            acc = api(tok, 'https://api.cloudflare.com/client/v4/accounts?per_page=5')['result'][0]['id']
        except Exception as e:
            print('사용량: 계정 번호를 못 찾음 —', str(e)[:80])
            return
    q = ('query($a:String!,$s:Time!,$e:Time!){viewer{accounts(filter:{accountTag:$a}){'
         'workersInvocationsAdaptive(limit:200,filter:{datetime_geq:$s,datetime_lt:$e}){sum{requests errors}dimensions{scriptName}}}}}')
    fmt = lambda t: t.strftime('%Y-%m-%dT%H:%M:%SZ')
    got = {}
    for key, label, s, e in (('y', '어제(UTC)', d0 - dt.timedelta(days=1), d0), ('t', '오늘(UTC, 지금까지)', d0, now)):
        try:
            r = api(tok, 'https://api.cloudflare.com/client/v4/graphql', {'query': q, 'variables': {'a': acc, 's': fmt(s), 'e': fmt(e)}})
        except Exception as ex:
            print('사용량: 분석 읽기 실패 —', str(ex)[:100])
            return
        if r.get('errors') or not r.get('data'):
            print('사용량: 분석 읽기 실패(토큰에 Account Analytics 읽기 권한이 없을 수 있음) —', str((r.get('errors') or [{}])[0].get('message', ''))[:120])
            return
        inv = r['data']['viewer']['accounts'][0]['workersInvocationsAdaptive']
        by = {}
        for x in inv:
            n = x['dimensions']['scriptName']
            by[n] = by.get(n, 0) + x['sum']['requests']
        tot = sum(by.values())
        got[key] = (tot, by)
        parts = ' · '.join(f'{n} {c:,}' for n, c in sorted(by.items(), key=lambda t: -t[1]))
        print(f'사용량 {label}: 계정 전체 {tot:,} / {LIMIT:,} ({tot * 100 // LIMIT}%) — {parts}')
        if tot > LIMIT * 0.8:
            print(f'::warning::Cloudflare Worker 요청이 무료 한도의 80%를 넘음({label} {tot:,}) — 넘으면 중계소까지 막힘. Workers Paid(월 5달러) 또는 웹판 새로고침 줄이기 검토')
    if not path:
        return
    tday, ch = d0.strftime('%Y-%m-%d'), []
    mk = lambda d, tot, by, fin: {'date': d, 'total': tot, 'by_worker': dict(sorted(by.items(), key=lambda t: -t[1])), 'final': fin, 'at': fmt(now)}
    if need_y:
        rows = [r for r in rows if r['date'] != yday] + [mk(yday, *got['y'], True)]; ch.append(f'어제 {yday} {got["y"][0]:,}')
    tot, by = got['t']
    old = next((r for r in rows if r['date'] == tday), None)
    if tot > TODAY_FROM and (old is None or tot // STEP > int(old.get('total') or 0) // STEP):
        rows = [r for r in rows if r['date'] != tday] + [mk(tday, tot, by, False)]; ch.append(f'오늘 {tday} {tot:,}(중간값)')
    if ch:
        save(path, rows, now); print('사용량 파일에 적음:', ' · '.join(ch))
    else:
        print('사용량 파일: 바꿀 것 없음')


if __name__ == '__main__':
    main()

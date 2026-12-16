"""Cloudflare Worker 요청 수(계정 전체, 어제·오늘) — web-gate 워크플로가 적어 둔다.

무료 계정은 Worker 요청이 하루 10만(UTC 0시에 새로 셈, 모든 Worker 합)이고, 넘으면 중계소(kospi-rt-relay)까지 같이 막힌다.
잠금 관문(kospi-web)은 웹판의 모든 요청을 받으므로 늘어난 몫을 지켜본다. 토큰에 분석 읽기 권한이 없으면 그렇다고만 적고 끝낸다.
비밀값(이름만): CF_TOKEN(=CLOUDFLARE_API_TOKEN) · CF_ACC(=CLOUDFLARE_ACCOUNT_ID, 없으면 토큰으로 찾음)
"""
import datetime as dt
import json
import os
import urllib.request

LIMIT = 100_000


def api(tok, url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def main():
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
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    d0 = now.replace(hour=0, minute=0, second=0)
    q = ('query($a:String!,$s:Time!,$e:Time!){viewer{accounts(filter:{accountTag:$a}){'
         'workersInvocationsAdaptive(limit:200,filter:{datetime_geq:$s,datetime_lt:$e}){sum{requests errors}dimensions{scriptName}}}}}')
    fmt = lambda t: t.strftime('%Y-%m-%dT%H:%M:%SZ')
    for label, s, e in (('어제(UTC)', d0 - dt.timedelta(days=1), d0), ('오늘(UTC, 지금까지)', d0, now)):
        try:
            r = api(tok, 'https://api.cloudflare.com/client/v4/graphql', {'query': q, 'variables': {'a': acc, 's': fmt(s), 'e': fmt(e)}})
        except Exception as ex:
            print('사용량: 분석 읽기 실패 —', str(ex)[:100])
            return
        if r.get('errors') or not r.get('data'):
            print('사용량: 분석 읽기 실패(토큰에 Account Analytics 읽기 권한이 없을 수 있음) —', str((r.get('errors') or [{}])[0].get('message', ''))[:120])
            return
        rows = r['data']['viewer']['accounts'][0]['workersInvocationsAdaptive']
        by = {}
        for x in rows:
            n = x['dimensions']['scriptName']
            by[n] = by.get(n, 0) + x['sum']['requests']
        tot = sum(by.values())
        parts = ' · '.join(f'{n} {c:,}' for n, c in sorted(by.items(), key=lambda t: -t[1]))
        print(f'사용량 {label}: 계정 전체 {tot:,} / {LIMIT:,} ({tot * 100 // LIMIT}%) — {parts}')
        if tot > LIMIT * 0.8:
            print(f'::warning::Cloudflare Worker 요청이 무료 한도의 80%를 넘음({label} {tot:,}) — 넘으면 중계소까지 막힘. Workers Paid(월 5달러) 또는 웹판 새로고침 줄이기 검토')


if __name__ == '__main__':
    main()

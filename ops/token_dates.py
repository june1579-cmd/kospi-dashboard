# -*- coding: utf-8 -*-
"""열쇠 만료일을 스스로 읽어 ops/expiry.json 에 적기 (2026-12-24 대화 — 사용자 지시 "… 전체 시스템을 검증하고 개선", 업그레이드 요청 U-1224-7 가운데 스스로 알 수 있는 것).

  · GitHub 토큰: 그 토큰으로 부른 응답의 머리글 GitHub-Authentication-Token-Expiration 에 만료 시각이 온다(만료가 없는 토큰이면 머리글이 없음).
  · Cloudflare 토큰: 토큰 확인(/user/tokens/verify, 계정 토큰이면 /accounts/<계정>/tokens/verify) 응답의 expires_on(없으면 만료 없음).
감시(watchdog.py check_expiry)가 이 날짜를 보고 14일 전부터 '멈출 위험'으로 알린다. 토큰을 새로 바꾸면 다음 날 점검에서 날짜도 따라 바뀐다.
지키는 것: 열쇠 값·앞자리를 찍지 않음(날짜만) · 못 읽으면 적어 둔 날짜를 그대로 둠(추정하지 않음) · 바뀐 것이 없으면 파일을 다시 쓰지 않음 · 한국투자 키는 이 길로 알 수 없어 건드리지 않음.
환경 변수: T_WAKE · T_CLOCK · T_CF · CF_ACC(있으면). 부르는 곳: 워크플로 ops-audit(매일)."""
import datetime as dt, json, os, re, sys, urllib.error, urllib.request

PATH = sys.argv[1] if len(sys.argv) > 1 else 'ops/expiry.json'
KST = dt.timezone(dt.timedelta(hours=9))


def kday(s):
    """'2027-03-05 05:18:42 UTC' · '… +0900' · '2027-03-05T05:18:42Z' → 한국 날짜"""
    s = re.sub(r'\s*(UTC|Z)$', ' +0000', re.sub(r'^(\d{4}-\d{2}-\d{2})T', r'\1 ', s.strip()))
    for f in ('%Y-%m-%d %H:%M:%S %z', '%Y-%m-%d %H:%M:%S.%f %z'):
        try: return dt.datetime.strptime(s, f).astimezone(KST).date().isoformat()
        except ValueError: pass
    raise ValueError('날짜 꼴을 모름')


def get(url, tok):
    r = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + tok, 'User-Agent': 'kospi-token-dates', 'Accept': 'application/json'})
    with urllib.request.urlopen(r, timeout=20) as x: return x.headers, x.read()


def github(tok):
    h, _ = get('https://api.github.com/rate_limit', tok)
    v = h.get('GitHub-Authentication-Token-Expiration'); return kday(v) if v else ''


def cloudflare(tok, acc):
    last = None
    for u in ['https://api.cloudflare.com/client/v4/user/tokens/verify'] + ([f'https://api.cloudflare.com/client/v4/accounts/{acc}/tokens/verify'] if acc else []):
        try: r = json.loads(get(u, tok)[1]).get('result') or {}
        except urllib.error.HTTPError as e: last = e; continue
        if r.get('status'): return kday(r['expires_on']) if r.get('expires_on') else ''
    raise last or RuntimeError('응답에 상태가 없음')


def main():
    raw = open(PATH, encoding='utf-8').read(); j = json.loads(raw); rows = {i['key']: i for i in j['items']}; ch = 0
    for key, env, fn, src in (('wake-token', 'T_WAKE', github, 'GitHub 응답'), ('clock-token', 'T_CLOCK', github, 'GitHub 응답'), ('cf-token', 'T_CF', lambda t: cloudflare(t, os.environ.get('CF_ACC', '').strip()), 'Cloudflare 응답')):
        tok = os.environ.get(env, '').strip(); it = rows.get(key)
        if it is None: continue
        if not tok: print(f"{it['name']}: 비밀값이 없음 — 그대로 둠"); continue
        try: d = fn(tok)
        except Exception as e: print(f"{it['name']}: 읽지 못함({type(e).__name__}{' ' + str(e.code) if isinstance(e, urllib.error.HTTPError) else ''}) — 적어 둔 날짜 그대로({it.get('expires') or '빈칸'})"); continue
        new = dict(expires=d, read=f"{src}에서 스스로 읽음" + ('' if d else ' — 만료 없는 토큰'))
        print(f"{it['name']}: {d or '만료 없음'}{'' if it.get('expires') == d else ' (전: ' + (it.get('expires') or '빈칸') + ')'}")
        if any(it.get(k) != v for k, v in new.items()): it.update(new); ch += 1
    if ch:
        head = json.dumps(j['_note'], ensure_ascii=False)
        body = ',\n'.join('  ' + json.dumps(i, ensure_ascii=False) for i in j['items'])
        open(PATH, 'w', encoding='utf-8').write('{\n "_note": ' + head + ',\n "items": [\n' + body + '\n ]\n}\n'); print(f'바뀐 줄 {ch}개 저장')
    else: print('바뀐 것 없음')


if __name__ == '__main__': main()

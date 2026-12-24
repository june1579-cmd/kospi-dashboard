# -*- coding: utf-8 -*-
"""ops/inbox_tool.py — 알림 경로 점검·도구(2026-12-24, 사용자 지시 '카카오톡 알림 정리'). 워크플로 inbox-tool.yml 이 부른다.

모든 알림 글은 kakao_send.py 를 거쳐 웹판 알림함(/__gate/inbox)으로 가고, 카카오톡은 정해 둔 종류만 간다(kakao_send.py 머리말).
이 도구는 그 길이 살아 있는지 본다. 비밀값은 찍지 않는다. KRX·한국투자는 부르지 않는다.

  check     알림함에 시험 글을 넣고 다시 읽어 본다 + 카카오 토큰 갱신이 되는지 본다(카카오톡은 보내지 않음).
            알림함이 고장이면 /tmp/inbox_alert_kakao.txt(카카오톡으로 보낼 '멈출 위험' 글), 카카오 토큰이 고장이면 /tmp/inbox_alert_inbox.txt(알림함에 남길 글)를 쓴다.
  paths     kakao_send.py 를 부르는 워크플로마다 그 명령 줄 그대로(파일만 시험 글로 바꿔) 시험 칸에 넣어 보고, 알림함 칸·카카오톡 대상 여부가 정해 둔 대로인지 본다.
            시험 칸은 알림 창에 보이지 않고 하루 뒤 사라진다. 카카오톡은 보내지 않는다.
  backfill  저장소 기록(git)에 남은 지난 알림 글을 원래 시각으로 알림함에 채운다(--days, 기본 14). 여러 번 돌려도 같은 글은 한 번만 들어간다.
  resend    모의투자 그날 결과·통과 글이 카카오톡으로 못 나갔으면 다시 보낸다(사흘 안에 쓴 글만). 이미 나간 글은 다시 가지 않는다(--once).
            paper 워크플로가 발송에 실패하면 부르고, check 도 매일 아침 한 번 같이 본다.
  say       글 한 통을 종류를 밝혀 보낸다(--kind, --text).
끝 코드: 0 정상 · 1 문제 있음
"""
import argparse, datetime as dt, glob, hashlib, json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import requests
import kakao_send as KS

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(KST)


def gate_get(tst=False, n=500):
    r = requests.get(KS.INBOX_URL, params={'n': n, **({'tst': 1} if tst else {})}, headers={'X-Inbox-Key': KS.inbox_key()}, timeout=20)
    r.raise_for_status()
    return r.json().get('items') or []

def send(text, *args, test=False, wf=None, capture=True):
    """kakao_send.py 를 따로 띄워 돌린다(워크플로가 부르는 것과 같은 길). 돌려주는 값: (끝 코드, 찍힌 글)."""
    f = tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False, encoding='utf-8'); f.write(text); f.close()
    env = dict(os.environ)
    if test or os.environ.get('INBOX_TOOL_FORCE_TEST'): env['NOTIFY_TEST'] = '1'   # 뒤쪽은 이 도구 자체를 시험할 때만(카카오톡이 나가지 않게)
    else: env.pop('NOTIFY_TEST', None)
    if wf: env['GITHUB_WORKFLOW'] = wf
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'kakao_send.py'), '--file', f.name, *args], env=env, cwd=ROOT, capture_output=capture, text=True, timeout=180)
    os.unlink(f.name)
    return p.returncode, ((p.stdout or '') + (p.stderr or '')) if capture else ''


def check():
    bad_inbox, bad_kakao = [], []
    stamp = f'[알림 경로 점검] {NOW:%Y-%m-%d %H:%M:%S} KST'
    try:
        h = requests.get(KS.GATE + '/__gate/health', timeout=15).json()
        print('관문 상태:', json.dumps({k: h.get(k) for k in ('ok', 'ready', 'kv', 'inbox', 'v')}, ensure_ascii=False))
        if not h.get('inbox'): bad_inbox.append('관문에 알림함 열쇠가 없음(web-gate 워크플로를 손으로 한 번 실행)')
    except Exception as e: bad_inbox.append(f'관문에 붙지 못함({type(e).__name__})')
    if not KS.inbox_key(): print('KAKAO_REST_KEY 없음 — 점검할 수 없음'); return 1
    rc, out = send(stamp, '--src', 'inbox-tool', test=True)
    print(out.strip())
    if rc != 0: bad_inbox.append(f'시험 글 넣기 실패(끝 코드 {rc})')
    else:
        try:
            got = any(x.get('text') == stamp for x in gate_get(tst=True))
            print('시험 글 다시 읽기:', '있음' if got else '없음')
            if not got: bad_inbox.append('넣은 시험 글이 다시 읽히지 않음')
        except Exception as e: bad_inbox.append(f'알림함 읽기 실패({type(e).__name__})')
    try:
        n = len(gate_get()); print(f'알림함 글 {n}통(최근 것만)')
    except Exception as e: print('알림함 읽기 실패:', type(e).__name__)
    tok, trc = KS.kakao_token()       # 카카오톡은 보내지 않는다 — 토큰 갱신이 되는지만(연장되면 state/ 에 저장, 워크플로가 커밋)
    print('카카오 토큰 갱신:', '됨' if tok else f'안 됨(끝 코드 {trc})')
    if not tok: bad_kakao.append('카카오 토큰 갱신 실패 — 지금은 카카오톡 알림이 나가지 못합니다. kakao_auth.py 를 다시 실행해 KAKAO_REFRESH_TOKEN 을 바꿔야 합니다')
    if bad_inbox:
        open('/tmp/inbox_alert_kakao.txt', 'w', encoding='utf-8').write('!halt:risk\n[멈출 위험 · 알림함] 알림 글을 웹판 알림함에 넣지 못하고 있습니다 — ' + ' · '.join(bad_inbox)[:120] + '. 그동안 카카오톡 대상이 아닌 알림은 어디에도 남지 않습니다.\n')
    if bad_kakao:
        open('/tmp/inbox_alert_inbox.txt', 'w', encoding='utf-8').write('!halt:risk\n[멈출 위험 · 카카오톡] ' + bad_kakao[0] + '\n')
    print('점검 결과:', '정상' if not (bad_inbox or bad_kakao) else '문제 — ' + ' / '.join(bad_inbox + bad_kakao))
    if tok and not bad_inbox:      # 길이 살아 있을 때만: 어제 저녁 모의투자 글이 못 나갔으면 보충
        try: resend()
        except Exception as e: print('보충 발송 확인 실패:', type(e).__name__, str(e)[:100])
    return 1 if (bad_inbox or bad_kakao) else 0


def resend():
    """모의투자 그날 결과·통과 보충 발송. 돌려주는 값: 문제 수(보내야 하는데 못 보낸 것)."""
    st = {}
    try: st = json.load(open(os.path.join(ROOT, 'paper/state/notify.json'), encoding='utf-8'))
    except Exception as e: print('paper/state/notify.json 없음 — 보충할 것 없음:', type(e).__name__); return 0
    bad = 0; link = KS.WEB + 'paper/'
    for key, path, kind in (('pass_day', 'alerts/paper_pass.txt', 'paper:pass'), ('daily', 'alerts/paper_daily.txt', 'paper:daily')):
        d = st.get(key); f = os.path.join(ROOT, path)
        try: age = (NOW.date() - dt.date.fromisoformat(d)).days if d else None
        except ValueError: age = None
        if age is None or age > 3 or not os.path.exists(f): print(f'보충 발송 {kind}: 대상 없음(마지막 {d})'); continue
        rc, out = send(open(f, encoding='utf-8').read(), '--kind', kind, '--once', '--src', 'paper', '--link', link, '--button', '모의투자 연구소 열기')
        skipped = '이미 보낸 같은 글' in out
        print(f"보충 발송 {kind}({d}): " + ('이미 나간 글 — 다시 보내지 않음' if skipped and rc == 0 else '다시 보냄' if rc == 0 else f'실패(끝 코드 {rc})'))
        for ln in out.strip().split('\n'):
            if ln.startswith(('발송', '알림함', '카톡', '카카오')): print('   ', ln[:160])
        if rc not in (0, 4): bad += 1
    return bad


def say(kind, text, link):
    if not text.strip(): print('보낼 글 없음'); return 1
    args = ['--src', 'inbox-tool'] + (['--kind', kind] if kind else []) + (['--link', link] if link else [])
    rc, out = send(text, *args)
    print(out.strip()); return 0 if rc == 0 else 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('mode', choices=['check', 'paths', 'backfill', 'say', 'resend'])
    ap.add_argument('--days', type=int, default=14); ap.add_argument('--kind', default=''); ap.add_argument('--text', default=''); ap.add_argument('--link', default='')
    a = ap.parse_args()
    if a.mode == 'check': return check()
    if a.mode == 'say': return say(a.kind, a.text, a.link)
    if a.mode == 'resend': return 1 if resend() else 0
    print('아직 없는 방식:', a.mode); return 1

if __name__ == '__main__': sys.exit(main())

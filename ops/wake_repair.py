# -*- coding: utf-8 -*-
"""ops/wake_repair.py — 수리 요청이 새로 열리면 Claude 예약 작업 '수리 에이전트'를 바로 부른다(2026-12-26 사용자 승인 U-1224-24 "최대한 빠르게 수리 에이전트를 깨워서 수리").

왜: 수리 에이전트는 하루 몇 번 정해진 시각에만 일해, 고장이 열린 뒤 시작까지 평균 6시간을 기다렸다.
무엇: state/repair_request.json 의 open 가운데 아직 부르지 않은 열쇠가 있으면 예약 작업의 API 방아쇠(/fire)를 한 번 부르고 state/repair_fire.json 에 적는다.
      같은 열쇠는 한 번만 부른다(요청이 닫혔다가 다시 열리면 다시 부름). 하루(24시간) 8번 · 20분에 한 번까지 — 넘으면 다음 감시 때 다시 본다.
열쇠: 비밀값 REPAIR_FIRE_TOKEN(사용자가 claude.ai 예약 작업 편집 화면에서 만든 그 작업만의 토큰). 없으면 아무것도 하지 않는다(정해진 시각에 일함 — 전과 같음).
      토큰은 요청 머리글에만 쓰고 출력·파일에 남기지 않는다. 부르는 글에는 열쇠 이름만 담는다(수리 에이전트는 저장소의 요청 파일을 스스로 읽는다).
쓰는 곳: watchdog.yml(한 시간마다 · 상태 저장 뒤) · ops-sync.yml(대기열이 바뀌거나 진화 장치가 새로 찾았을 때).
사용: python3 ops/wake_repair.py   (환경 REPAIR_FIRE_TOKEN · 시험용 REPAIR_FIRE_URL · WAKE_NOW 'YYYY-MM-DD HH:MM')
"""
import datetime as dt, json, os, sys, urllib.error, urllib.request

KST = dt.timezone(dt.timedelta(hours=9))
REQ, REC = 'state/repair_request.json', 'state/repair_fire.json'
URL = 'https://api.anthropic.com/v1/claude_code/routines/trig_014axntJdXRzYPopNaRpRUb8/fire'     # 예약 작업 '수리 에이전트 (열린 요청 있을 때만)'
DAY_MAX, GAP_MIN = 8, 20
F = '%Y-%m-%d %H:%M'


def main():
    now = dt.datetime.strptime(os.environ['WAKE_NOW'], F).replace(tzinfo=KST) if os.environ.get('WAKE_NOW') else dt.datetime.now(KST)
    try: opn = [str(x.get('key')) for x in json.load(open(REQ, encoding='utf-8')).get('open', [])]
    except Exception as e: print(f'수리 요청 파일을 읽지 못함({type(e).__name__}) — 부르지 않음'); return 0
    try: rec = json.load(open(REC, encoding='utf-8'))
    except Exception: rec = {}
    fired = {k: v for k, v in (rec.get('fired') or {}).items() if k in opn}          # 닫힌 요청은 잊는다
    ago = lambda s: (now - dt.datetime.strptime(s, F).replace(tzinfo=KST)).total_seconds() / 60
    log = [x for x in (rec.get('log') or []) if ago(x) < 1440]
    new = [k for k in opn if k not in fired]; did = False
    tok = (os.environ.get('REPAIR_FIRE_TOKEN') or '').strip()
    if not new: print(f'수리 에이전트 깨우기: 새로 열린 요청 없음(열린 것 {len(opn)})')
    elif not tok: print(f'수리 에이전트 깨우기: 새로 열린 요청 {len(new)}건 — 열쇠(REPAIR_FIRE_TOKEN)가 없어 부르지 않음(정해진 시각에 일함)')
    elif len(log) >= DAY_MAX: print(f'수리 에이전트 깨우기: 24시간 안에 {len(log)}번 불러 더 부르지 않음 — 다음 감시 때 다시 봄')
    elif log and ago(max(log)) < GAP_MIN: print(f'수리 에이전트 깨우기: {ago(max(log)):.0f}분 전에 불러 이번에는 넘어감 — 다음 감시 때 다시 봄')
    else:
        body = json.dumps({'text': f"[GitHub 감시가 부름 {now:%Y-%m-%d %H:%M}] 수리 요청이 새로 열렸습니다: {', '.join(new)[:600]}. 저장소의 state/repair_request.json 을 읽고 평소 순서대로 해 주세요."}, ensure_ascii=False).encode('utf-8')
        rq = urllib.request.Request(os.environ.get('REPAIR_FIRE_URL') or URL, data=body, method='POST', headers={
            'Authorization': 'Bearer ' + tok, 'anthropic-beta': 'experimental-cc-routine-2026-04-01', 'anthropic-version': '2023-06-01', 'Content-Type': 'application/json', 'User-Agent': 'kospi-watchdog'})
        try:
            with urllib.request.urlopen(rq, timeout=30) as r: code = r.status
        except urllib.error.HTTPError as e: code = e.code
        except Exception as e: code = type(e).__name__
        if code in (200, 201, 202):
            at = now.strftime(F); fired.update({k: at for k in new}); log.append(at); did = True
            print(f"수리 에이전트 깨우기: 불렀음 — 새 요청 {len(new)}건({', '.join(new)[:200]}) · 24시간 안 {len(log)}번째")
        else:
            hint = {401: '열쇠가 맞지 않거나 지워짐 — claude.ai 예약 작업 편집 화면에서 다시 만들어 REPAIR_FIRE_TOKEN 을 바꿔야 함', 403: '열쇠 권한 없음', 404: '예약 작업을 찾지 못함', 429: '부르는 횟수 한도'}.get(code, '')
            print(f"::warning::수리 에이전트를 부르지 못함(응답 {code}{' · ' + hint if hint else ''}) — 정해진 시각에 일함, 다음 감시 때 다시 부름")
    out = {'note': '수리 에이전트를 부른 기록(ops/wake_repair.py). fired = 이미 부른 열린 요청과 그 시각, log = 지난 24시간에 부른 시각. 손으로 고치지 않는다', 'fired': fired, 'log': log}
    new_t = json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True) + '\n'
    old_t = open(REC, encoding='utf-8').read() if os.path.exists(REC) else ''
    ch = did or (os.path.exists(REC) and json.dumps(rec.get('fired') or {}, sort_keys=True) != json.dumps(fired, sort_keys=True))
    if ch and new_t != old_t: os.makedirs('state', exist_ok=True); open(REC, 'w', encoding='utf-8').write(new_t)
    return 0


if __name__ == '__main__': sys.exit(main())

# -*- coding: utf-8 -*-
"""kis/token_keeper.py — 한국투자 접근토큰 보관함 갱신(2026-12-05, 사용자 요청: 토큰 발급 카톡 알림을 하루 1번으로).
kis-token 워크플로가 돈다: 매일 06:10 KST(정기) + 12:40 KST(보정). 설명은 reach/kis_vault.py.

갱신 규칙(한투: 토큰 유효 1일 · 발급 1분 1회 · 6시간 안 재신청은 같은 토큰을 주면서 알림은 또 감)
  · 2026-12-20 업그레이드 요청 U-1220-4 (가)(사용자 승인): 하루 두 번 갱신 — 06:10·12:40 두 칸 모두 같은 식
    · 보관함 토큰이 없거나 남은 수명이 18시간 미만이면 '갱신 필요'
    · 갱신 필요 + (토큰 없음 또는 받은 지 6시간 넘음) → 새로 받는다(알림 1번)
    · 갱신 필요인데 받은 지 6시간 안이면 지금은 두고 다음 칸(06:10 또는 12:40)에 받는다
    → 보관함 토큰이 늘 6시간 넘게 남아, 새벽 06:06~06:10 에 돌던 수집 작업이 만료 직전에 먼저 받는 일(대체 발급)이 없어짐.
      (옛 규칙: 다음 06:10 정기 갱신 30분 전보다 먼저 만료될 때만 갱신 → 갱신 시각과 만료 시각이 겹쳐 평일 새벽마다 대체 발급)
알림: 06:10 실행이 지난 24시간 '대체 발급'(보관함을 못 써서 작업이 직접 받음)을 찾으면, 또는 갱신이 실패하면 --alert 파일에 카톡 글을 쓴다
      (워크플로가 그 파일이 있을 때만 카카오톡 발송). 보통 날에는 카톡을 보내지 않는다.
토큰·비밀값은 찍지 않는다.
사용: python kis/token_keeper.py [--force] [--alert 파일]
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reach import kis_vault as V  # noqa: E402

MAIN = dt.time(6, 10)
MIN_LEFT_H, MIN_AGE_H = 18, 6          # U-1220-4 (가): 남은 수명 18시간 미만이면 갱신 · 받은 지 6시간 안이면 다음 칸으로


def decide(tok, left_h, age_h, force=False):
    """(갱신 필요, 지금 받기) — 토큰 없음·남은 수명 18시간 미만이면 필요, 받은 지 6시간 안이면 미룸(같은 토큰+알림만 옴)"""
    due = (not tok) or left_h is None or left_h < MIN_LEFT_H
    now_ = force or (due and (not tok or age_h is None or age_h >= MIN_AGE_H))
    return due, now_


def next_main(t):
    """다음 06:10 정기 갱신 시각(06:00~ 사이 실행은 이번 실행이 그 칸)"""
    d = t.date() if t.time() < dt.time(6, 0) else t.date() + dt.timedelta(days=1)
    return dt.datetime.combine(d, MAIN)


def works(token, key, secret):
    """가벼운 조회 하나(삼성전자 현재가)로 토큰이 실제로 되는지 — 알림 없음"""
    try:
        q = 'FID_COND_MRKT_DIV_CODE=J&FID_INPUT_ISCD=005930'
        req = urllib.request.Request(V.REAL + '/uapi/domestic-stock/v1/quotations/inquire-price?' + q, headers={
            'content-type': 'application/json; charset=utf-8', 'authorization': 'Bearer ' + token,
            'appkey': key, 'appsecret': secret, 'tr_id': 'FHKST01010100', 'custtype': 'P'})
        with urllib.request.urlopen(req, timeout=15) as r: js = json.loads(r.read().decode())
        return js.get('rt_cd') == '0', (js.get('msg_cd') or '') + ' ' + str(js.get('msg1') or '')[:40]
    except Exception as e:
        return False, type(e).__name__


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--force', action='store_true', help='6시간 안이라도 새로 받음(알림 1번)')
    ap.add_argument('--alert', default='', help='카톡 보낼 글을 쓸 파일(보낼 것이 있을 때만 만든다)')
    a = ap.parse_args()
    key, secret = os.environ.get('KIS_REAL_APP_KEY'), os.environ.get('KIS_REAL_APP_SECRET')
    t = V.now(); nm = next_main(t); is_main = dt.time(6, 0) <= t.time() < dt.time(12, 0)
    lines, alert, rc = [f'실행 {t:%Y-%m-%d %H:%M} KST · {"정기(06:10 칸)" if is_main else "보정"} · 다음 정기 {nm:%m-%d %H:%M}'], [], 0
    if not (key and secret):
        print('KIS 비밀값 없음 — 아무것도 하지 않음'); return 1

    doc, why = V.read()
    tok, exp, why2 = V._check(doc, key, secret, 300, None) if doc else (None, None, why)
    issued = V.parse((doc or {}).get('issued_at'))
    age_h = (t - issued).total_seconds() / 3600 if issued else None
    lines.append(f'보관함: {"있음" if tok else "못 씀 — " + why2}' + (f' · 받은 지 {age_h:.1f}시간 · 만료 {exp:%m-%d %H:%M}' if tok and age_h is not None else ''))
    left_h = (exp - t).total_seconds() / 3600 if tok and exp else None
    due, go = decide(tok, left_h, age_h, a.force)
    if go:
        reason = '손으로 강제 갱신' if a.force else ('정기 갱신' if tok else f'정기 갱신({why2})')
        try:
            new, nexp = V.issue(key, secret)
            ok, msg = V.put(key, secret, new, nexp, reason, '정기')
            good, m2 = works(new, key, secret)
            d3, _ = V.read()                                  # 같은 실행 사본이 아니라 저장소 가지에서 다시 읽어 확인
            back = V._check(d3, key, secret, 0, None)[0] if d3 else None
            lines.append(f'새로 받음(만료 {nexp}) · 보관함: {msg} · 다시 읽기 {"같음" if back == new else "다름/실패"} · 시험 조회 {"정상" if good else "실패 " + m2}')
            if not ok or back != new:
                rc = 1; alert.append(f'· 06:10 토큰은 받았지만 보관함에 넣지 못함({msg}) — 오늘은 작업들이 각자 받아 한투 알림이 늘 수 있습니다.')
        except Exception as e:
            rc = 1; lines.append(f'갱신 실패: {e}')
            alert.append(f'· 토큰 갱신 실패({str(e)[:80]}) — 작업들이 각자 받아 한투 알림이 늘 수 있습니다. 다음 실행 때 다시 시도합니다.')
    elif due:
        lines.append('갱신 필요하지만 받은 지 6시간 안 — 같은 토큰이 오고 알림만 가므로 다음 칸(06:10·12:40)에 받음')
    else:
        lines.append(f'갱신 필요 없음(남은 수명 {left_h:.1f}시간 ≥ {MIN_LEFT_H}시간)')

    fail = list(alert)                                    # 여기까지 쌓인 줄은 갱신 실패·보관 실패(아래 대체 발급 안내와 나눔 — 2026-12-24 알림 규칙)
    if is_main:                                           # 지난 24시간 대체 발급 모아 알리기(06:10 칸 하루 한 번)
        doc2, _ = V.read()
        since = t - dt.timedelta(hours=24)
        fb = [x for x in ((doc2 or doc or {}).get('log') or []) if x.get('kind') == '대체' and (V.parse(x.get('at')) or since) > since]
        lines.append(f'지난 24시간 대체 발급 {len(fb)}번')
        if fb:
            alert.insert(0, f'· 지난 24시간 보관함 대신 작업이 직접 받은 것 {len(fb)}번(그만큼 한투 알림이 더 감):')
            alert[1:1] = [f'   {x.get("at", "")[5:16]} {str(x.get("by", ""))[:40]} — {str(x.get("reason", ""))[:50]}' for x in fb[-8:]]
    print('\n'.join(lines))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f: f.write('### 한국투자 토큰 보관함\n\n' + '\n'.join('- ' + x for x in lines) + '\n')
    if alert and a.alert:
        Path(a.alert).parent.mkdir(parents=True, exist_ok=True)
        # 2026-12-24 사용자 지시(알림 정리): 갱신 실패·보관 실패는 '멈출 위험'이라 카카오톡으로도 간다(첫 줄 !halt:risk — kakao_send.py 가 읽고 그 줄은 보내지 않음).
        #   대체 발급 안내만 있을 때는 종류를 밝히지 않아 웹판 알림함에만 남는다. 실패 줄을 앞에 둔다(카카오톡은 200자까지만 나감).
        info = [x for x in alert if x not in fail]
        head = '!halt:risk\n[멈출 위험 · 한국투자 토큰]\n' if fail else '[한국투자 토큰 보관함]\n'
        Path(a.alert).write_text(head + '\n'.join(fail + info) + '\n(평소에는 매일 06:10 한 번만 받습니다. 총괄 웹판 · Actions kis-token 기록 참고)\n', encoding='utf-8')
    return rc


if __name__ == '__main__':
    sys.exit(main())

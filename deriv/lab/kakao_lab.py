# -*- coding: utf-8 -*-
"""kakao_lab.py — 연구소 보고를 웹판 알림함에만 넣는다(2026-12-24 바꿈 — 그 전에는 카카오톡 '나에게 보내기').

사용자 지시(2026-12-24, 알림 정리): "카카오톡으로는 더이상 기존 메세지가 오지 않도록 … 모의투자 통과·매일 결과와 수집 멈춤·해결 불가·멈출 위험만".
  연구소 보고는 그 종류가 아니므로 카카오톡으로 가지 않는다. 글은 저장소 맨 위 kakao_send.py(main 과 같은 파일)를 거쳐
  잠금 관문의 알림함(/__gate/inbox)에 쌓이고, 웹판 메뉴 오른쪽 위 '알림' 단추에서 본다. 카카오 토큰은 읽지도 쓰지도 않는다.
전처럼 부른다(부르는 워크플로는 고치지 않아도 됨): --main-state 는 이제 쓰지 않는다(받기만 함).
결과: deriv/lab/notify/last.json {status: sent|failed|skipped, at, sent, total, reason} — sent 는 '알림함에 넣음'이라는 뜻
사용: python deriv/lab/kakao_lab.py --file deriv/lab/notify/kakao.txt [--link https://...]
"""
import argparse
import datetime as dt
import json
import os
import sys

LAB = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(LAB))
LAST = os.environ.get('KAKAO_LAST') or os.path.join(LAB, 'notify', 'last.json')   # 다른 갈래(통합 예측 연구소)는 자기 기록 파일을 따로 쓴다(2026-11-23)
KST = dt.timezone(dt.timedelta(hours=9))


def record(status, **kw):
    os.makedirs(os.path.dirname(LAST), exist_ok=True)
    js = {'status': status, 'at': dt.datetime.now(KST).strftime('%Y-%m-%d %H:%M KST'), **kw}
    json.dump(js, open(LAST, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('기록:', json.dumps(js, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', default=os.path.join(LAB, 'notify', 'kakao.txt'))
    ap.add_argument('--main-state', default='')          # 이제 쓰지 않음(카카오 토큰을 건드리지 않는다)
    ap.add_argument('--link', default='https://kospi-web.june1579.workers.dev/kospi-dashboard/lab/')
    a = ap.parse_args()
    try: msgs = [m.strip() for m in open(a.file, encoding='utf-8').read().split('=====') if m.strip()]
    except OSError: msgs = []
    if not msgs:
        record('skipped', sent=0, total=0, reason='보낼 글 없음'); return 0
    sys.path.insert(0, ROOT)
    try:
        import kakao_send as KS
        rc = KS.main(['--file', a.file, '--link', a.link])       # 종류를 밝히지 않는다 → 알림함에만(카카오톡 아님)
    except Exception as e:
        record('failed', sent=0, total=len(msgs), reason=f'알림함 넣기 오류 {type(e).__name__}'); return 3
    if rc == 0:
        record('sent', sent=len(msgs), total=len(msgs), reason='웹판 알림함에 넣음(카카오톡 아님 — 2026-12-24 사용자 지시)', first=msgs[0][:60]); return 0
    record('failed', sent=0, total=len(msgs), reason=f'알림함에 넣지 못함(끝 코드 {rc})', first=msgs[0][:60])
    return 3


if __name__ == '__main__':
    sys.exit(main())

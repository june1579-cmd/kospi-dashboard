# -*- coding: utf-8 -*-
"""kakao_send.py — report/kakao.txt 의 메시지(===== 로 구분, 각 200자 이내)를 카카오톡 '나에게 보내기'로 보낸다.
   환경변수: KAKAO_REST_KEY, KAKAO_REFRESH_TOKEN (GitHub Secrets), 선택 KAKAO_CLIENT_SECRET, DASH_LINK(버튼 링크)
   갱신 토큰 보관: 카카오가 새 refresh 토큰을 주면 state/kakao_token.json 에 REST 키로 만든 키로 암호화해 저장하고 다음 실행부터 그것을 쓴다(비밀값 수정 권한 없이도 연장).
   글 한 통(코스피·자료 상태·신호·수급·신용, 필요하면 대시보드 확인 사유) + 오류가 있으면 오류 내용 한 통. 그래프·버튼은 보내지 않는다.
   사용: python kakao_send.py --file report/kakao.txt [--alerts report/alerts.json] [--link https://...]
"""
import argparse, base64, hashlib, json, os, sys, time
import requests

STATE = 'state/kakao_token.json'
WAITS = (5, 15)   # 2026-11-30 업그레이드 U-1129-3: 연결이 아예 맺어지지 않았을 때만 5초·15초 쉬고 다시(처음 것까지 3번)

def never_connected(e):
    """연결이 아예 맺어지지 않은 실패인가(요청이 나가지 않았음이 분명한 것만). 보낸 뒤 끊긴 것('Connection aborted'·reset)·응답 기다리다 끊긴 것(ReadTimeout)은 아님."""
    if isinstance(e, requests.exceptions.ConnectTimeout): return True
    if not isinstance(e, requests.exceptions.ConnectionError): return False
    try: from urllib3.exceptions import NewConnectionError as kinds   # NameResolutionError(urllib3 2.x)는 이것의 하위
    except Exception: return False
    try:
        from urllib3.exceptions import NameResolutionError
        kinds = (kinds, NameResolutionError)
    except Exception: pass
    todo, seen = [e], []
    while todo and len(seen) < 12:   # 속 원인 따라가기: ConnectionError → MaxRetryError(.reason) → NewConnectionError
        x = todo.pop()
        if x is None or any(x is y for y in seen): continue
        seen.append(x)
        if isinstance(x, kinds): return True
        todo += [v for v in getattr(x, 'args', ()) if isinstance(v, BaseException)] + [getattr(x, 'reason', None), x.__cause__]
    return False

def post(what, url, **kw):
    """requests.post 한 번. 연결이 아예 맺어지지 않은 실패면 WAITS 만큼 쉬고 다시 — 그래도 안 되면 None. 그 밖의 실패(ReadTimeout·보낸 뒤 끊김)는 전처럼 예외, 응답이 오면(4xx·5xx 포함) 그대로 돌려줌(다시 시도 안 함 — 글이 이미 나갔거나 새 토큰이 이미 발급됐을 수 있음)."""
    for i in range(len(WAITS) + 1):
        try: return requests.post(url, **kw)
        except requests.exceptions.RequestException as e:
            if not never_connected(e): raise
            print(f'카카오 연결 안 됨({what}, {i + 1}번째): {type(e).__name__}')
            if i < len(WAITS): time.sleep(WAITS[i])
    print(f'카카오 연결 실패({len(WAITS) + 1}번 시도) — {what}')
    return None

def fernet(key_src):
    try:
        from cryptography.fernet import Fernet
    except Exception: return None
    return Fernet(base64.urlsafe_b64encode(hashlib.pbkdf2_hmac('sha256', key_src.encode(), b'kospi-dashboard-kakao', 200000, 32)))

def load_refresh(rest_key):
    env = os.environ.get('KAKAO_REFRESH_TOKEN', '').strip()
    if os.path.exists(STATE):
        try:
            js = json.load(open(STATE, encoding='utf-8')); f = fernet(rest_key)
            if f and js.get('seed') == hashlib.sha256(env.encode()).hexdigest()[:16]:   # 비밀값이 바뀌었으면(재발급) 파일보다 비밀값 우선
                return f.decrypt(js['token'].encode()).decode()
        except Exception as e: print('state 토큰 읽기 실패(비밀값 사용):', repr(e))
    return env

def save_refresh(rest_key, token, env_token):
    f = fernet(rest_key)
    if not f: return
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump({'token': f.encrypt(token.encode()).decode(), 'seed': hashlib.sha256(env_token.encode()).hexdigest()[:16]}, open(STATE, 'w', encoding='utf-8'))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--file', default='report/kakao.txt'); ap.add_argument('--alerts', default='report/alerts.json'); ap.add_argument('--link', default=os.environ.get('DASH_LINK', 'https://june1579-cmd.github.io/kospi-dashboard/'))
    ap.add_argument('--button', default='', help='버튼 글자(2026-11-26 추가, 운영 점검 알림용). 비우면 전과 같음')
    a = ap.parse_args()
    key = os.environ.get('KAKAO_REST_KEY', '').strip(); secret = os.environ.get('KAKAO_CLIENT_SECRET', '').strip()
    if not key: print('KAKAO_REST_KEY 없음 — 카카오톡 발송 건너뜀'); return 0
    refresh = load_refresh(key)
    if not refresh: print('KAKAO_REFRESH_TOKEN 없음 — kakao_auth.py 를 한 번 실행해 비밀값을 넣어 주세요'); return 0
    data = {'grant_type': 'refresh_token', 'client_id': key, 'refresh_token': refresh}
    if secret: data['client_secret'] = secret
    r = post('토큰 받기', 'https://kauth.kakao.com/oauth/token', data=data, timeout=30)
    if r is None: return 2
    js = r.json()
    if 'access_token' not in js:
        print('토큰 갱신 실패(두 달 넘게 안 썼으면 kakao_auth.py 재실행):', js); return 2
    if js.get('refresh_token'): save_refresh(key, js['refresh_token'], os.environ.get('KAKAO_REFRESH_TOKEN', '')); print('refresh 토큰 연장 → state/ 저장')
    msgs = [m.strip() for m in open(a.file, encoding='utf-8').read().split('=====') if m.strip()]
    sent = 0; H = {'Authorization': 'Bearer ' + js['access_token']}
    # 그래프·대시보드 버튼 없이 글만(매수·매도 신호 발생/미발생 + 결론)
    for m in msgs:
        tpl = {'object_type': 'text', 'text': m[:200], 'link': {'web_url': a.link, 'mobile_web_url': a.link}}   # link 는 템플릿 필수 항목(버튼 없음)
        if a.button: tpl['button_title'] = a.button[:14]
        t = post('글 보내기', 'https://kapi.kakao.com/v2/api/talk/memo/default/send', headers=H, data={'template_object': json.dumps(tpl, ensure_ascii=False)}, timeout=30)
        if t is None: return 3   # 세 번 다 연결 실패 — 남은 글은 시도하지 않고 끝냄(작업 제한 5분 안에 끝나도록)
        print('발송', t.status_code, t.text[:120]); sent += t.status_code == 200
    return 0 if sent == len(msgs) else 3

if __name__ == '__main__': sys.exit(main())

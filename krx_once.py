"""KRX 로그인이 한 번 깨지면 그 실행에서는 더 두드리지 않는다(2026-12-27 업그레이드 요청 U-1226-8, 사용자 승인).

까닭: pykrx 는 '불러올 때' 로그인한다. 로그인 응답이 깨지면(JSON 이 아님) 불러오기 자체가 실패해, 뒤 단계가 다시 불러올 때마다 또 로그인했다
  — 12/24 20:23·21:23 실행 6번씩, 12/25 22:23 실행 5번(모두 2분 안, 한 번도 되지 않음). 자주 두드리면 계정·접속이 막힐 위험만 커진다.
하는 일: ready() 를 pykrx 를 쓰기 바로 앞에 부른다.
  · 처음 한 번만 실제로 불러온다(= 로그인). 응답이 깨졌거나 로그인이 거절되면 표시 파일을 남기고 KrxDown 을 올린다.
  · 같은 실행의 뒤 단계(다른 파이썬이어도)는 표시 파일을 보고 로그인 없이 바로 KrxDown — 부르는 쪽은 지금처럼 예비 출처로 넘어간다.
  · 다시 하기는 다음 칸(한 시간 뒤)이 맡는다: 표시 파일은 $RUNNER_TEMP 에 있어 실행이 끝나면 사라진다. 내 PC 에서는 임시 폴더에 두고 30분 뒤 무시.
  · 연결 자체가 안 된 것(시간 초과 등)은 표시하지 않고 그대로 올린다 — 전과 같음.
로그에는 응답의 상태 번호·글 종류·길이만 적는다. 응답 글·아이디·비밀번호는 적지 않는다(저장소가 공개라 로그도 공개).
"""
import os, tempfile, time

MARK = os.path.join(os.environ.get('RUNNER_TEMP') or tempfile.gettempdir(), 'krx_down')
_ok = False


class KrxDown(RuntimeError):
    """KRX 로그인이 이번 실행에서 이미 깨짐 — 로그인하지 않았음"""


def down():
    """이번 실행에서 이미 깨졌으면 그때 적은 글, 아니면 None"""
    try:
        if not os.environ.get('RUNNER_TEMP') and time.time() - os.path.getmtime(MARK) > 1800: return None
        return open(MARK, encoding='utf-8').read().strip() or '까닭 모름'
    except OSError: return None


def _mark(why):
    try: open(MARK, 'w', encoding='utf-8').write(why)
    except OSError as e: print('KRX 표시 파일을 남기지 못함', type(e).__name__, flush=True)
    print(f'KRX 로그인 깨짐 — 이번 실행에서는 더 로그인하지 않고 예비 출처를 씀({why})', flush=True)


def ready():
    """pykrx 를 쓰기 바로 앞에 부른다. 쓸 수 있으면 그냥 돌아오고, 아니면 KrxDown"""
    global _ok
    if _ok: return
    w = down()
    if w: raise KrxDown(f'KRX 로그인을 건너뜀 — 이번 실행에서 이미 깨짐({w})')
    import requests
    seen, orig = {}, requests.Session.request
    def look(self, method, url, *a, **k):          # 응답의 겉모습만 기억(글은 보지 않음)
        r = orig(self, method, url, *a, **k)
        seen.update(status=r.status_code, kind=(r.headers.get('Content-Type') or '없음').split(';')[0][:30], size=len(r.content or b''), n=seen.get('n', 0) + 1)
        return r
    face = lambda: f"{time.strftime('%H:%M:%S', time.gmtime(time.time() + 9 * 3600))} · 상태 {seen.get('status', '?')} · {seen.get('kind', '?')} · {seen.get('size', '?')}바이트"
    requests.Session.request = look
    try:
        from pykrx.website.comm import webio       # 불러오는 순간 로그인한다
    except ValueError as e:                         # JSONDecodeError = ValueError: 응답이 JSON 이 아님
        _mark(f'응답이 JSON 이 아님 · {face()}'); raise KrxDown(f'KRX 로그인 응답이 JSON 이 아님({face()})') from e
    finally: requests.Session.request = orig
    if os.environ.get('KRX_ID') and os.environ.get('KRX_PW') and getattr(webio, '_session', True) is None:      # 로그인이 거절됨 — 그대로 두면 조회할 때마다 또 로그인한다(pykrx get_auth_session)
        _mark(f'로그인 거절 · {face()}'); raise KrxDown(f'KRX 로그인이 거절됨({face()}) — 위 pykrx 안내 글을 볼 것(비밀번호 변경 요구일 수 있음)')
    _ok = True

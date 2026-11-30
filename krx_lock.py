# -*- coding: utf-8 -*-
"""krx_lock.py — KRX 로그인 줄(2026-11-23). 같은 계정으로 두 작업이 동시에 로그인하지 않게 한 번에 하나만 들어간다.

방법: 이 가지(krx-lock)의 lock.json 을 고쳐 push 하는 데 성공한 작업만 들어간다(push 는 한 번에 하나만 성공하므로 겹치지 않는다).
  acquire : 줄이 비었거나 앞 작업의 유효 시간이 지났으면 내 이름을 적고 들어간다. 아니면 30초마다 다시 본다.
            KRX_LOCK_WAIT_MIN 분을 기다려도 안 비면 KRX_LOCK_ON_TIMEOUT 대로 — proceed(경고만 하고 진행) · skip(KRX_SKIP=1 을 남기고 정상 종료) · fail(종료 코드 3)
  release : 내가 잡은 줄이면 비운다(다른 작업이 잡은 줄은 건드리지 않는다).
계정 보호(2026-12-01, 사용자 지시 "로그인하는 곳은 계정·IP 가 정지되지 않도록"): 한국 날짜별 로그인 횟수(n)와 시각(log)을 lock.json 에 함께 적는다.
  · 앞 작업이 줄을 비운 지 KRX_MIN_GAP_SEC(기본 120초)이 안 됐으면 그만큼 기다렸다 들어간다(연달아 로그인하지 않게).
  · 오늘 횟수가 KRX_DAILY_CAP(기본 30)에 닿으면: skip 방식(미뤄도 되는 작업 — 공매도 10년치·공개 시각 재기)은 건너뛰고,
    fail 방식은 멈추고, proceed 방식(매일 갱신·선물옵션 확정치)은 경고만 남기고 들어가되 KRX_DAILY_HARD(기본 45)에 닿으면 그것도 건너뛴다(종료 코드 3).
줄이 고장 나도 본 작업을 막지 않도록, 잠금 저장소를 못 읽으면 경고만 하고 진행한다. GitHub 가 준 실행 토큰만 쓰며 비밀값은 다루지 않는다.
"""
import datetime as dt, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); LOCK = os.path.join(HERE, 'lock.json')
ME = f"{os.environ.get('GITHUB_RUN_ID', 'local')}-{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}-{os.environ.get('GITHUB_JOB', 'job')}"
WHO = f"{os.environ.get('GITHUB_WORKFLOW', '?')} ({os.environ.get('GITHUB_REF_NAME', '?')})"
WAIT = float(os.environ.get('KRX_LOCK_WAIT_MIN', '30')); TTL = float(os.environ.get('KRX_LOCK_TTL_MIN', '60')); MODE = os.environ.get('KRX_LOCK_ON_TIMEOUT', 'proceed')
now = lambda: dt.datetime.now(dt.timezone.utc)
CAP = int(os.environ.get('KRX_DAILY_CAP', '30')); HARD = int(os.environ.get('KRX_DAILY_HARD', '45')); GAP = float(os.environ.get('KRX_MIN_GAP_SEC', '120'))
kday = lambda: (now() + dt.timedelta(hours=9)).strftime('%Y-%m-%d')
khm = lambda: (now() + dt.timedelta(hours=9)).strftime('%H:%M')


def count(d):
    """오늘(한국 날짜) 로그인 횟수와 기록. 날짜가 바뀌었으면 0 부터."""
    return (int(d.get('n', 0)), list(d.get('log', []))) if d.get('day') == kday() else (0, [])


def skip_env():
    env = os.environ.get('GITHUB_ENV')
    if env: open(env, 'a').write('KRX_SKIP=1\n')


def git(*a):
    return subprocess.run(['git', '-C', HERE, *a], capture_output=True, text=True, timeout=120)


def sync():
    r = git('fetch', '-q', 'origin', 'krx-lock')
    if r.returncode != 0: raise RuntimeError('fetch 실패')
    git('reset', '-q', '--hard', 'origin/krx-lock')
    try: return json.load(open(LOCK, encoding='utf-8'))
    except Exception: return {}


def write(d, msg):
    json.dump(d, open(LOCK, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    git('-c', 'user.name=dashboard-bot', '-c', 'user.email=dashboard-bot@users.noreply.github.com', 'commit', '-q', '-am', msg)
    return git('push', '-q', 'origin', 'HEAD:krx-lock').returncode == 0


def held(d):
    if not d.get('holder'): return False
    try: return now() < dt.datetime.fromisoformat(d['until'])
    except Exception: return False


def acquire():
    t0 = time.time(); said = False
    while True:
        try: d = sync()
        except Exception as ex:
            print(f'KRX 줄: 잠금 저장소를 읽지 못함({ex}) — 줄 없이 진행'); return 0
        if d.get('holder') == ME or not held(d):
            n, lg = count(d); mine = d.get('holder') == ME
            if not mine and n >= CAP:
                print(f'KRX 줄: 오늘 로그인 {n}번 — 하루 상한 {CAP}번에 닿음({", ".join(lg[-6:])} …)')
                if MODE == 'skip': print('  → 미뤄도 되는 작업이라 오늘은 로그인하지 않고 건너뜀'); skip_env(); return 0
                if MODE == 'fail' or n >= HARD: print(f'  → 로그인하지 않고 멈춤(강한 상한 {HARD}번)'); return 3
                print('  → 꼭 필요한 작업이라 들어감(경고)')
            if not mine and not d.get('holder') and d.get('released'):
                try:
                    w = GAP - (now() - dt.datetime.fromisoformat(d['released'])).total_seconds()
                    if 0 < w <= GAP: print(f'KRX 줄: 앞 작업이 방금 끝남 — {w:.0f}초 쉬었다 들어감'); time.sleep(w); continue
                except Exception: pass
            nd = {'holder': ME, 'who': WHO, 'at': now().isoformat(timespec='seconds'), 'until': (now() + dt.timedelta(minutes=TTL)).isoformat(timespec='seconds'),
                  'day': kday(), 'n': n if mine else n + 1, 'log': lg if mine else (lg + [f'{khm()} {WHO}'])[-60:]}
            if write(nd, f'잡음: {WHO} (오늘 {nd["n"]}번째)'):
                print(f'KRX 줄: 들어감({WHO}, 유효 {TTL:.0f}분, 기다린 시간 {(time.time() - t0) / 60:.1f}분, 오늘 로그인 {nd["n"]}번째)'); return 0
            time.sleep(3); continue                       # 다른 작업이 먼저 push — 다시 본다
        if not said: print(f"KRX 줄: {d.get('who')} 가 쓰는 중(~{d.get('until')}) — 기다림(최대 {WAIT:.0f}분)"); said = True
        if time.time() - t0 > WAIT * 60:
            print(f'KRX 줄: {WAIT:.0f}분을 기다려도 비지 않음 → {MODE}')
            if MODE == 'skip': skip_env(); return 0
            return 3 if MODE == 'fail' else 0
        time.sleep(30)


def release():
    for _ in range(5):
        try: d = sync()
        except Exception: return 0
        if d.get('holder') != ME: return 0
        if write({'holder': '', 'last': WHO, 'released': now().isoformat(timespec='seconds'), 'day': d.get('day'), 'n': d.get('n', 0), 'log': d.get('log', [])}, f'비움: {WHO}'):
            print('KRX 줄: 비움'); return 0
        time.sleep(2)
    return 0


if __name__ == '__main__':
    sys.exit(acquire() if (sys.argv[1:] or ['acquire'])[0] == 'acquire' else release())

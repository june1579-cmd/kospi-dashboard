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
양보(2026-12-07, 업그레이드 U-1201-1 ①, 사용자 승인 "u-1201-1 1번 진행"): 오래 도는 작업(선물옵션 KRX 수집)이 대시보드 수집 시간대에 쉬는 동안
  줄을 쥐고 있으면, 대시보드는 20분을 기다리다 줄 없이 로그인해 같은 계정이 두 곳에서 로그인됐다(12/01 약 2분).
  yield  : 내 줄에 '양보 중'을 적는다(줄은 그대로 내 것). 다른 작업의 acquire 는 양보 중인 줄을 빈 줄처럼 바로 잡는다.
  resume : 아무도 안 들어왔으면 양보 표시만 지우고 그대로 이어감(종료 코드 0). 다른 작업이 들어왔으면 그 작업이 비울 때까지
           기다렸다(최대 KRX_RESUME_MAX_MIN, 기본 40분) acquire 규칙(연달아 로그인 간격·하루 상한)대로 다시 잡는다 →
           종료 코드 2(그 사이 다른 세션이 로그인했으니 다시 로그인할 것). 끝내 못 잡으면 종료 코드 3(KRX 수집을 멈출 것).
  양보 중에 작업이 죽어도 줄은 빈 줄처럼 쓰이므로 다른 작업을 막지 않는다.
줄이 고장 나도 본 작업을 막지 않도록, 잠금 저장소를 못 읽으면 경고만 하고 진행한다. GitHub 가 준 실행 토큰만 쓰며 비밀값은 다루지 않는다.
"""
import datetime as dt, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); LOCK = os.path.join(HERE, 'lock.json')
ME = f"{os.environ.get('GITHUB_RUN_ID', 'local')}-{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}-{os.environ.get('GITHUB_JOB', 'job')}"
WHO = f"{os.environ.get('GITHUB_WORKFLOW', '?')} ({os.environ.get('GITHUB_REF_NAME', '?')})"
WAIT = float(os.environ.get('KRX_LOCK_WAIT_MIN', '30')); TTL = float(os.environ.get('KRX_LOCK_TTL_MIN', '60')); MODE = os.environ.get('KRX_LOCK_ON_TIMEOUT', 'proceed')
now = lambda: dt.datetime.now(dt.timezone.utc)
CAP = int(os.environ.get('KRX_DAILY_CAP', '30')); HARD = int(os.environ.get('KRX_DAILY_HARD', '45')); GAP = float(os.environ.get('KRX_MIN_GAP_SEC', '120'))
RMAX = float(os.environ.get('KRX_RESUME_MAX_MIN', '40')); BRANCH = os.environ.get('KRX_LOCK_BRANCH', 'krx-lock')   # BRANCH 는 시험용(평소 krx-lock)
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
    r = git('fetch', '-q', 'origin', BRANCH)
    if r.returncode != 0: raise RuntimeError('fetch 실패')
    git('reset', '-q', '--hard', f'origin/{BRANCH}')
    try: return json.load(open(LOCK, encoding='utf-8'))
    except Exception: return {}


def write(d, msg):
    json.dump(d, open(LOCK, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    git('-c', 'user.name=dashboard-bot', '-c', 'user.email=dashboard-bot@users.noreply.github.com', 'commit', '-q', '-am', msg)
    return git('push', '-q', 'origin', f'HEAD:{BRANCH}').returncode == 0


def held(d):
    if not d.get('holder'): return False
    try: return now() < dt.datetime.fromisoformat(d['until'])
    except Exception: return False


def yielding(d):
    """다른 작업이 쥔 줄이지만 '양보 중'이라 바로 들어갈 수 있는지"""
    return held(d) and bool(d.get('yield')) and d.get('holder') != ME


def acquire():
    t0 = time.time(); said = False
    while True:
        try: d = sync()
        except Exception as ex:
            print(f'KRX 줄: 잠금 저장소를 읽지 못함({ex}) — 줄 없이 진행'); return 0
        if d.get('holder') == ME or not held(d) or yielding(d):
            n, lg = count(d); mine = d.get('holder') == ME; took = yielding(d)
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
            if took and d.get('yield_at'):                 # 양보한 작업이 로그인한 지 얼마 안 됐으면 간격만큼 쉰다(연달아 로그인하지 않게)
                try:
                    w = GAP - (now() - dt.datetime.fromisoformat(d['yield_at'])).total_seconds()
                    if 0 < w <= GAP: print(f'KRX 줄: {d.get("who")} 가 방금 양보함 — {w:.0f}초 쉬었다 들어감'); time.sleep(w); continue
                except Exception: pass
            nd = {'holder': ME, 'who': WHO, 'at': now().isoformat(timespec='seconds'), 'until': (now() + dt.timedelta(minutes=TTL)).isoformat(timespec='seconds'),
                  'day': kday(), 'n': n if mine else n + 1, 'log': lg if mine else (lg + [f'{khm()} {WHO}'])[-60:]}
            if took: nd['yielded_by'] = d.get('who', '')
            if write(nd, f'잡음{"(양보받음 — " + str(d.get("who")) + ")" if took else ""}: {WHO} (오늘 {nd["n"]}번째)'):
                print(f'KRX 줄: 들어감({WHO}, 유효 {TTL:.0f}분, 기다린 시간 {(time.time() - t0) / 60:.1f}분, 오늘 로그인 {nd["n"]}번째)'); return 0
            time.sleep(3); continue                       # 다른 작업이 먼저 push — 다시 본다
        if not said: print(f"KRX 줄: {d.get('who')} 가 쓰는 중(~{d.get('until')}) — 기다림(최대 {WAIT:.0f}분)"); said = True
        if time.time() - t0 > WAIT * 60:
            print(f'KRX 줄: {WAIT:.0f}분을 기다려도 비지 않음 → {MODE}')
            if MODE == 'skip': skip_env(); return 0
            return 3 if MODE == 'fail' else 0
        time.sleep(30)


def yield_():
    """내 줄에 '양보 중' 표시(줄은 그대로 내 것). 내 줄이 아니면 아무것도 하지 않는다."""
    for _ in range(5):
        try: d = sync()
        except Exception as ex:
            print(f'KRX 줄: 잠금 저장소를 읽지 못함({ex}) — 양보 표시 없이 쉼'); return 0
        if d.get('holder') != ME: print('KRX 줄: 내가 쥔 줄이 아니라 양보할 것이 없음'); return 0
        if d.get('yield'): return 0
        if write(dict(d, **{'yield': True, 'yield_at': now().isoformat(timespec='seconds')}), f'양보: {WHO}'):
            print(f'KRX 줄: 양보함({khm()} — 대시보드 수집 시간대, 다른 작업이 바로 들어올 수 있음)'); return 0
        time.sleep(2)
    return 0


def resume():
    """양보를 거둠. 0 = 아무도 안 들어옴(그대로 이어감) · 2 = 다른 작업이 쓰고 비운 뒤 다시 잡음(다시 로그인할 것) · 3 = 못 잡음(멈출 것)"""
    t0 = time.time(); said = False
    while True:
        try: d = sync()
        except Exception as ex:
            print(f'KRX 줄: 잠금 저장소를 읽지 못함({ex}) — 다시 로그인하고 진행'); return 2
        h = d.get('holder')
        if h == ME:
            if d.get('yield'):
                nd = {k_: v for k_, v in d.items() if k_ not in ('yield', 'yield_at')}
                nd['until'] = (now() + dt.timedelta(minutes=TTL)).isoformat(timespec='seconds')
                if not write(nd, f'양보 거둠(아무도 안 들어옴): {WHO}'): time.sleep(3); continue
            print('KRX 줄: 양보한 동안 아무도 들어오지 않음 — 그대로 이어감'); return 0
        if h and held(d) and not d.get('yield'):
            if not said: print(f"KRX 줄: {d.get('who')} 가 쓰는 중 — 비울 때까지 기다림(최대 {RMAX:.0f}분)"); said = True
            if time.time() - t0 > RMAX * 60: print(f'KRX 줄: {RMAX:.0f}분을 기다려도 비지 않음 — 남은 KRX 수집을 멈춤'); return 3
            time.sleep(20); continue
        rc = acquire()                                    # 비었거나 다른 작업이 양보 중 → 보통 규칙(간격·하루 상한)대로 들어감
        if rc == 0: print(f"KRX 줄: 다시 잡음(그 사이 {d.get('last') or d.get('who') or '다른 작업'} 이 썼음) — 다시 로그인할 것"); return 2
        return 3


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
    cmd = (sys.argv[1:] or ['acquire'])[0]
    sys.exit({'acquire': acquire, 'release': release, 'yield': yield_, 'resume': resume}.get(cmd, release)())

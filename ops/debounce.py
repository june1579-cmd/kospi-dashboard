# 덮어쓰기 가지 몰아 올리기(디바운스) — 2026-12-11 업그레이드 요청 U-1210-3(사용자 승인: datahub 10분 · ops-hub 5분).
# 저장소가 하루 +57~86MB 씩 커지던 원인 중 하나: datahub-data·hub-data 가지에 부모 없는 사본을 하루 약 300~400번 덮어씀.
#   wait  : 그 가지의 마지막 올림(커밋 시각)에서 N분이 될 때까지 기다린다. 기다리는 동안 새 실행이 오면
#           concurrency(cancel-in-progress)로 이 실행이 취소되고 새 실행이 같은 마감까지 기다린다 → 마지막 상태가 늘 N분 안에 올라감.
#   same  : 새로 만든 파일이 가지의 것과 '시각 칸만' 다르면 same 을 찍는다(올리지 않음). 단 마지막 올림이 --beat 분(기본 60)을
#           넘었으면 diff 를 찍는다(웹판의 '자료 상태 확인 N분 전'·멈춤 판정이 오래된 시각을 보지 않게).
# 비교에서만 빼는 것(파일 내용은 그대로 올림): gen·gen_ts·api_calls 칸, 두 판 자신(datahub·ops-hub 실행, 두 덮어쓰기 가지)의 줄.
# 읽기만 한다(GitHub 토큰 없이 git fetch). 실패하면 기다리지 않고(wait) 다르다고(same) 본다 — 올리기를 막지 않는다.
import argparse, json, os, subprocess, sys, time

SELF = {'datahub.yml', 'ops-hub.yml', 'datahub', 'ops-hub', 'datahub-data', 'hub-data'}
DROP = {'gen', 'gen_ts', 'api_calls'}


def fetch(branch):
    """가지 끝을 받아 (커밋 시각 epoch, 참조 이름) — 없으면 (None, None)"""
    ref = f'refs/debounce/{branch}'
    try:
        subprocess.run(['git', 'fetch', '-q', '--depth=1', 'origin', f'+{branch}:{ref}'], check=True, timeout=60,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ct = int(subprocess.check_output(['git', 'log', '-1', '--format=%ct', ref], text=True).strip())
        return ct, ref
    except Exception:
        return None, None


def norm(x):
    if isinstance(x, dict):
        if any(isinstance(x.get(k), str) and x.get(k) in SELF for k in ('wf', 'file', 'name')): return None
        return {k: norm(v) for k, v in x.items() if k not in DROP}
    if isinstance(x, list):
        if any(isinstance(v, str) and v in SELF for v in x): return None
        return [n for n in (norm(v) for v in x) if n is not None]
    return x


def kst(ts):
    return time.strftime('%H:%M', time.gmtime(ts + 9 * 3600))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['wait', 'same'])
    ap.add_argument('--branch', required=True)
    ap.add_argument('--min', type=float, default=10)
    ap.add_argument('--beat', type=float, default=60)
    ap.add_argument('--dir', default='.')
    ap.add_argument('--files', nargs='*', default=[])
    a = ap.parse_args()
    ct, ref = fetch(a.branch)
    now = time.time()
    if a.cmd == 'wait':
        if ct is None:
            print(f'몰아 올리기: {a.branch} 마지막 올림을 모름 — 기다리지 않음'); return
        left = int(ct + a.min * 60 - now)
        if left <= 0:
            print(f'몰아 올리기: 마지막 올림 {kst(ct)} — {a.min:g}분 지남, 바로 계산'); return
        print(f'몰아 올리기: 마지막 올림 {kst(ct)} — {left}초 기다림(그동안 새 실행이 오면 이 실행은 취소되고 새 실행이 올림)', flush=True)
        time.sleep(left)
        return
    # same
    if ct is None:
        print('diff'); return
    if now - ct >= a.beat * 60:
        print('diff'); print(f'마지막 올림 {kst(ct)} — {a.beat:g}분 넘음, 내용이 같아도 올림', file=sys.stderr); return
    try:
        for f in a.files:
            old = json.loads(subprocess.check_output(['git', 'show', f'{ref}:{f}'], stderr=subprocess.DEVNULL))
            new = json.load(open(os.path.join(a.dir, f), encoding='utf-8'))
            if norm(old) != norm(new):
                print('diff'); return
    except Exception as ex:
        print('diff'); print(f'비교 실패({ex}) — 올림', file=sys.stderr); return
    print('same')


if __name__ == '__main__':
    main()

"""조회를 새 러너로 넘긴 뒤 넘겨받은 실행을 지켜본다(2026-12-28 업그레이드 요청 U-1226-7 (나), 사용자 승인 12/27).
intraday-flow 는 '토막 지킴이'(cfclock)가 보지 않는 워크플로라, 넘겨받은 실행이 러너를 못 얻거나 도중에 죽으면 끝날 때까지 조회 기록이 빈다.
그래서 넘긴 쪽(실시간 접속을 끝 시각까지 계속하는 실행)이 그동안 지켜보다가, 넘겨받은 실행이 없어지면 이 러너에서 이어서 받게 한다.
  python reach/handover.py --part am --hop 1 --t0 <넘긴 때(초)> --until 12:00
끝 코드 0 = 끝 시각까지 잘 돌았거나 알 수 없음(둘이 함께 받지 않게 그대로 둠) · 4 = 넘겨받은 실행이 없음 → 부른 쪽이 이 러너에서 이어서 받음.
한국투자 호출은 하지 않는다(GitHub 실행 목록만 1분에 한 번 읽음)."""
import argparse, calendar, json, os, subprocess, sys, time
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9)); WF = "intraday-flow.yml"; REPO = os.environ.get("GITHUB_REPOSITORY", "")
WAITING = {"queued", "waiting", "pending", "requested"}
say = lambda *x: print("[넘기기 확인]", *x, datetime.now(KST).strftime("%H:%M:%S"), flush=True)


def gh(*a):
    r = subprocess.run(["gh", "api", *a], capture_output=True, text=True, timeout=60)
    if r.returncode: raise RuntimeError((r.stderr or r.stdout).strip()[:160])
    return r.stdout


def find(part, hop, t0):
    """이름이 '… 넘겨받음 <hop> · 정시 시계 <part>' 이고 넘긴 뒤 만들어진 실행(가장 나중 것) — 없으면 None"""
    L = json.loads(gh(f"repos/{REPO}/actions/workflows/{WF}/runs?event=workflow_dispatch&per_page=30")).get("workflow_runs") or []
    L = [x for x in L if str(x.get("display_title")).endswith(f"넘겨받음 {hop} · 정시 시계 {part}") and calendar.timegm(time.strptime(x["created_at"], "%Y-%m-%dT%H:%M:%SZ")) >= t0 - 60]
    return max(L, key=lambda x: x["created_at"]) if L else None


def cancel(x):
    """기다리기만 하는 실행을 취소하고 정말 끝났는지 확인 — 취소 사이에 돌기 시작했으면 False"""
    try: gh("-X", "POST", f"repos/{REPO}/actions/runs/{x['id']}/cancel")
    except Exception as e: say("취소 요청 실패", e)
    for _ in range(12):
        time.sleep(STEP / 4)
        y = json.loads(gh(f"repos/{REPO}/actions/runs/{x['id']}"))
        if y["status"] == "completed": return y.get("conclusion") == "cancelled"
    return False


def follow(part, hop, t0, until, start_min):
    seen = None; bad = 0
    while datetime.now(KST).strftime("%H:%M") < until:
        try: x = find(part, hop, t0); bad = 0
        except Exception as e:
            bad += 1
            if bad in (1, 10): say("실행 목록을 못 읽음 — 그대로 둠:", e)
            time.sleep(STEP); continue
        late = time.time() - t0 > start_min * 60
        if x is None:
            if late: say(f"넘겨받은 실행({hop}번째)이 목록에 없음"); return 4
        elif x["status"] in WAITING:
            if late:
                if cancel(x): say(f"넘겨받은 실행 {x['id']} 이 {start_min:g}분 동안 러너를 못 얻어 취소함"); return 4
                t0 = time.time()                                          # 취소하는 사이 돌기 시작함 — 계속 지켜봄
        elif x["status"] == "completed":
            if x.get("conclusion") == "success":                          # 그 실행이 시작하자마자 다시 넘겼을 수 있음 → 다음 번째를 지켜봄
                n = find(part, hop + 1, t0)
                if n: say(f"다시 넘겨받은 실행 {n['id']}({hop + 1}번째)을 지켜봄"); hop += 1; t0 = calendar.timegm(time.strptime(n["created_at"], "%Y-%m-%dT%H:%M:%SZ")); continue
            say(f"넘겨받은 실행 {x['id']} 이 끝 시각 전에 끝남({x.get('conclusion')})"); return 4
        elif seen != x["id"]: seen = x["id"]; say(f"넘겨받은 실행 {x['id']} 이 돌고 있음({hop}번째)")
        time.sleep(STEP if x is None or x["status"] in WAITING else STEP * 3)
    say("끝 시각까지 지켜봄"); return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--part", required=True); ap.add_argument("--hop", type=int, required=True); ap.add_argument("--t0", type=float, required=True)
    ap.add_argument("--until", required=True); ap.add_argument("--start-min", type=float, default=6); ap.add_argument("--step", type=float, default=20); a = ap.parse_args()
    STEP = a.step
    try: rc = follow(a.part, a.hop, a.t0, a.until, a.start_min)
    except Exception as e: say("확인 오류 — 그대로 둠:", type(e).__name__, e); rc = 0
    sys.exit(rc)

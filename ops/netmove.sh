#!/usr/bin/env bash
# ops/netmove.sh — 한국투자에 못 붙는 러너면 같은 작업을 새 러너로 넘긴다.
# (2026-12-23 업그레이드 요청 U-1222-4, 사용자 승인 "추천 진행". 12/22 실시간 수집 12개에 넣은 것과 같은 규칙을 정해진 시각 작업이 함께 쓰게 한 것.)
#
# 쓰는 법(워크플로 단계 안에서, 저장소 맨 위 폴더에서):
#   rc=0; bash ops/netmove.sh <워크플로 파일 이름> [-f 입력=값 …] || rc=$?
#   rc 0 = 그대로 진행(연결됨 · 또는 넘기지 못해 예전처럼 진행)
#   rc 3 = 새 러너로 넘겼음 → 부른 쪽은 한국투자 조회와 그 뒤 단계를 하지 않고 끝낸다
# 받는 환경변수: GH_TOKEN(실행 토큰 — 워크플로 permissions 에 actions: write 필요) · MOVED(이 실행의 입력 moved = 지금까지 넘긴 횟수)
#   · GITHUB_REPOSITORY · GITHUB_REF_NAME(GitHub 가 넣어 줌) · NETMOVE_HOST · NETMOVE_PORT · NETMOVE_TRIES(확인할 주소·횟수를 바꿀 때만 — 시험용 netmove-test.yml 이 씀)
# 하는 일: reach/netcheck.py 로 TCP 연결만 확인한다(한국투자 API 호출·토큰·키 없음 → 호출 한도와 무관).
#   안 되면 같은 입력 + moved=(넘긴 횟수+1) 로 이 워크플로를 다시 부른다. 네 번까지(AWS 러너에서는 아홉 번까지).
#   네 번 넘겨받은 실행과 넘기기 실패는 0 을 돌려줘 예전처럼 진행한다(한국투자 쪽 장애 때 작업이 스스로 멈추지 않게).
# 부르는 워크플로는 workflow_dispatch 입력에 moved 가 있어야 한다(없으면 넘기기가 실패해 그대로 진행).
set -u
WF="${1:?워크플로 파일 이름이 필요함}"; shift
MV="${MOVED:-}"
case "$MV" in "") HOP=0 ;; yes|mid) HOP=1 ;; *[!0-9]*) HOP=4 ;; *) HOP=$((10#$MV)) ;; esac
# 2026-12-25 U-1224-15: 넘기기는 네 번까지. 다만 AWS 러너는 한국투자가 받지 않는 것이 분명하고 4초 만에 알 수 있어 아홉 번까지 넘긴다(리눅스 러너의 약 40%가 AWS — 네 번이면 100번에 한 번, 아홉 번이면 만 번에 한 번 끝까지 못 붙음).
MAX=4; grep -qs Amazon /sys/class/dmi/id/sys_vendor && MAX=9
ARGS=(--tries "${NETMOVE_TRIES:-4}")
[ -n "${NETMOVE_HOST:-}" ] && ARGS+=(--host "$NETMOVE_HOST")
[ -n "${NETMOVE_PORT:-}" ] && ARGS+=(--port "$NETMOVE_PORT")
if python3 reach/netcheck.py "${ARGS[@]}"; then exit 0; fi
if [ "$HOP" -ge "$MAX" ]; then
  echo "::warning::한국투자 연결 확인 실패 — ${HOP}번 넘겨받은 실행이라 그대로 진행"
  # 2026-12-24 사용자 지시(알림 정리 — "같은 실패가 되풀이될 때" 미리 알림): 넘기기를 끝까지 쓰고도 못 붙었음을 알린다(카카오톡 '멈출 위험' + 웹판 알림함, 같은 글은 하루 한 번).
  #   알림을 부르지 못해도 작업은 그대로 간다. 알림 워크플로(inbox-tool)는 한국투자·KRX 를 부르지 않는다.
  gh workflow run inbox-tool.yml -R "$GITHUB_REPOSITORY" --ref main -f mode=say -f kind=halt:risk \
    -f text="[멈출 위험] ${WF%.yml} — 새 실행기로 ${HOP}번 넘겨도 한국투자에 붙지 못했습니다. 붙지 못한 채 그대로 진행합니다(값이 비거나 늦을 수 있음)" >/dev/null 2>&1 || true
  exit 0
fi
# 2026-12-31 수리: 넘기는 호출이 GitHub 쪽 HTTP 500 한 번에 실패하자 못 붙는 러너가 그대로 진행해 200분 제한까지 돎(reach-bars 52924613769) → 세 번까지 다시 부른다(10초·20초 쉼).
for T in 1 2 3; do
  if gh workflow run "$WF" -R "$GITHUB_REPOSITORY" --ref "$GITHUB_REF_NAME" "$@" -f moved=$((HOP + 1)); then
    echo "::warning::이 러너는 한국투자에 연결되지 않아 새 러너로 넘김($((HOP + 1))번째) — 이 실행은 한국투자 조회 없이 끝남"; exit 3
  fi
  if [ "$T" -lt 3 ]; then echo "새 러너로 넘기기 실패(${T}/3번째) — 잠시 뒤 다시"; sleep $((T * ${NETMOVE_PAUSE:-10})); fi
done
echo "::warning::새 러너로 넘기기 실패 — 이 러너에서 그대로 진행"; exit 0

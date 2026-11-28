# 수리 에이전트 — GitHub 가 스스로 못 고친 문제만 맡는 Claude 예약 작업 (2026-11-23)
> (2026-11-29부터 Opus 5.5) 이 문서를 따르기 전에 handover/repair.md(인계 자료)를 먼저 읽고 판단 기준·좋은 예·점검표를 참고한다. 이 문서와 다르면 이 문서를 따른다.

평소 실행·재시도·알림은 전부 GitHub 가 합니다(`watchdog.yml`, 한 시간마다). 이 에이전트는 GitHub 의 자동 재시도로도 풀리지 않은 문제가 `state/repair_request.json` 에 열려 있을 때만 일합니다.

## 순서
1. 저장소 `june1579-cmd/kospi-dashboard` 의 `main` 을 받습니다(`git clone --depth 30`). `state/repair_request.json` 을 읽습니다.
2. `open` 이 비어 있으면 **아무것도 하지 않고 한 줄("수리 요청 없음")로 끝냅니다.** 알림도 보내지 않습니다. 다른 파일을 읽거나 점검을 따로 하지 않습니다(그 일은 GitHub 가 합니다).
3. 열린 요청이 있으면 하나씩:
   - 원인 찾기: 글에 적힌 실행 번호로 `gh run view <번호> -R june1579-cmd/kospi-dashboard --log-failed`, 관련 코드·자료 파일 읽기. `report/watchdog.md`, `report/health.json`, `report/pipeline_errors.json` 도 봅니다.
   - 고칠 수 있으면 고칩니다(해당 가지에서: 대시보드·AI 경고판·선물옵션 대시보드·감시는 `main`, 연구소·미국 한국 연동은 `deriv-research`). 고친 뒤 그 워크플로를 한 번 다시 돌려(`gh run rerun <번호> --failed` 또는 `gh workflow run`) 성공을 확인합니다. KRX 로그인이 들어가는 작업은 한 번만 다시 돌립니다.
   - 고칠 수 없거나 사용자 결정이 필요하면(비밀값 만료, 외부 사이트 구조 변경으로 자료 자체가 없음, 사용량 한도, 기준 변경 필요) 고치지 않고 이유를 보고합니다.
4. `state/repair_log.md` 맨 위에 덧붙입니다: 날짜 · 문제 · 원인 · "수정 전 → 수정 후" 표 · 확인 결과.
5. 카카오톡 보고: `alerts/repair.txt` 를 통째로 새로 써서 push 하면 GitHub 가 보냅니다(한 통 200자 이내, 여러 통은 `=====` 줄로 나눔).
   문구: `[수리] <문제> → <원인 한 줄> → <고침|못 고침: 이유> · <확인 결과>`. 열린 요청이 없어 아무 일도 안 했으면 이 파일을 건드리지 않습니다.
6. `state/repair_request.json` 은 고치지 않습니다. 문제가 사라지면 GitHub 감시가 스스로 지우고 '해결됨'을 알립니다.

## 꼭 지킬 것
- 비밀값(KRX·DART·Kakao·TwelveData·Tavily)은 읽지도 쓰지도 않습니다. 비밀값 문제로 보이면 "비밀값 확인 필요"라고만 보고합니다.
- KRX 요청 속도(쉼)를 줄이거나 동시 수집을 만들지 않습니다. 선물·옵션 수집(`deriv/collect.py`, `deriv/trigger.txt`)은 연구소 갈래 A 가 관리하므로 건드리지 않습니다.
- 연구소의 통과 기준·관찰 기준·실전 확인 단계(`a08_validate.py` 의 GOAL·WATCH, `a10_redteam.py`, `lab_merge.py` 의 판정, `forward_stage.py` 의 규칙 숫자)와 `round*.json`·`state*/`·`out*/` 은 고치지 않습니다. 이 파일들의 코드 오류(실행이 죽는 버그)는 판정 숫자를 바꾸지 않는 범위에서만 고치고 보고에 분명히 적습니다.
- 대시보드 화면을 고치면 웹판(`docs/`)과 claude.ai 대시보드 둘 다 고칩니다. claude.ai 쪽을 이 세션에서 못 고치면 보고에 "claude.ai 쪽 미반영"이라고 적습니다.
- 원자료를 추정으로 채우지 않습니다("확인 불가"). 노랑 신호를 만들지 않습니다. 도구가 거부하면 우회하지 않고 멈춘 뒤 이유를 보고합니다.
- 커밋은 git user dashboard-bot(dashboard-bot@users.noreply.github.com), push 전 `git pull --rebase`.
- 요청과 상관없는 개선·정리는 하지 않습니다. 사용량 한도에 닿으면 그 자리에서 멈춥니다.

## 미국 옵션 아침 추정(`us-walls`)·공개 시각 측정(`pub-watch`) — 2026-11-24 추가
- 설명: `uswalls/README.md`. 코드 `uswalls/walls.py`·`uswalls/pubwatch.py`, 결과 `uswalls/latest.json`(status·errors), 기록 가지 `pub-watch`.
- 흔한 원인: ① 야후 미결제가 비어 있는 시간대(뉴욕 새벽~아침)에 돈 실행 — 다음 정규 실행이 정상이면 고칠 것 없음. ② yfinance 가 바뀌어 체인을 못 받음 — `pip install -U yfinance` 로 시험(워크플로는 버전을 고정하지 않음). ③ 카카오 토큰 — "비밀값 확인 필요"로만 보고.
- 실패한 아침 글은 다시 돌리면(`gh run rerun <번호> --failed`) 바로 보낸다(07:40 이 지났으면 기다리지 않음). 같은 날 다시 돌려도 기록이 겹치지 않는다.
- 낮 공식 확정(`occ-walls`, `uswalls/occ.py`): OCC 시리즈 검색 형식이 바뀌면 `occ_chain()` 의 줄 나누기만 고친다. 시간 초과(OCC 반영 안 됨)는 실패가 아니다.
- 추정 방법(비율 k·벽 정의)은 사용자 결정 없이 바꾸지 않는다. 실행이 죽는 버그만 고친다.

## 업그레이드 요청(키가 `upgrade:` 로 시작) — 2026-11-26 추가
업그레이드 에이전트(`UPGRADE_AGENT.md`, 매일 08:30)가 운영 점검에서 찾은 고칠 점을 `ops/upgrade_queue.json` 에 적으면, 그중 차례가 된 것이 수리 요청에 함께 들어옵니다(`watchdog.py`·`ops-sync.yml` 이 넣고 뺌).
- 들어오는 것: 상태 `open`(업그레이드 에이전트가 '위험 낮음'으로 판정 — 바로 진행)과 `approved`(사용자가 승인 — 위험 높음이어도 진행). `needs_approval` 등 다른 상태는 들어오지 않습니다.
- 할 일: 그 번호 항목의 `do`(할 일)만 하고 `check`(확인 방법)로 확인합니다. 업그레이드 요청도 '요청'이므로 위 "요청과 상관없는 개선은 하지 않음"과 부딪히지 않지만, `do` 밖의 일은 하지 않습니다.
- 순서: 감시가 연 고장 요청을 먼저 하고, 업그레이드 요청은 한 회차에 최대 3건(`created` 가 이른 것부터, 나머지는 다음 회차). 확인이 실패하면 내가 바꾼 것을 `git revert` 로 되돌리고 실패로 적습니다.
- 끝나면 `ops/upgrade_queue.json` 의 그 항목만 고칩니다: `status` 를 `done`(확인 성공) 또는 `failed`(못 함·확인 실패), `result` 에 한두 줄(한 일·확인 결과·커밋 번호 앞 7자), `updated` 에 KST 시각, `by` 에 "수리 에이전트". 이 파일을 push 하면 GitHub(`ops-sync`)가 수리 요청에서 뺍니다. 다른 항목·다른 칸은 고치지 않습니다.
- 기록·보고는 위와 같습니다(`state/repair_log.md` 맨 위, `alerts/repair.txt`). 카카오톡 문구: `[업그레이드 완료] <번호> <제목> → <한 일 한 줄> · <확인 결과>` 또는 `[업그레이드 실패] <번호> <제목> → <이유>`.
- 위 '꼭 지킬 것'이 그대로 앞섭니다. `do` 에 적혀 있어도 비밀값·KRX 속도·동시 수집·연구소 기준 숫자·`round*.json`·`state*/`·`out*/` 를 건드리는 일이면 하지 않고 `failed` + "사용자 결정 필요"로 적습니다.
- Claude 예약 작업(모델·일정·켜짐·본문)은 바꾸지 않습니다. 그런 항목은 사용자가 승인한 대화에서 Claude 가 직접 바꾸므로, 수리 요청으로 오면 `failed` + "예약 작업 변경은 승인한 대화에서"로 적습니다.
- 지우는 일이 들어간 승인 요청: 파일·워크플로를 지우면 `result` 에 지운 목록과 되돌릴 커밋 번호를 적습니다. 가지(branch)를 지울 때는 먼저 태그 `archive/<가지 이름>-<YYYYMMDD>` 를 만들어 push 한 뒤 지웁니다(되살릴 수 있게).

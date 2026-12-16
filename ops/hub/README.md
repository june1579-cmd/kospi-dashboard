# ops/hub — 총괄 웹판(2026-12-09~)

사용자 요청 "통합 웹판 운영시스템 총괄 시스템 대시보드 → 총괄 웹판·대시보드 제작, 워크플로·에이전트·도구 각각 하는 일과 예약 시간, 실시간 업무 상황".
웹판: https://june1579-cmd.github.io/kospi-dashboard/ops/ (예전 '운영 점검' 자리, 같은 주소) · claude.ai 대시보드 「총괄 웹판」(artifact slug `d10bb0f9-810c-4b04-9ea4-9039b959f151`, 파일로 게시 — 2026-12-09 15:47 저장값을 만들 때 한 번 올림, 사용자 선택. 다시 올릴 때는 index.html 의 webnav 줄 빼기·judge.js 같은 폴더로, data/ 에 hub·live·runs·dh(자료 수집 현황 줄인 것)·점검 보고 파일).

## 화면
- 첫 화면(사용자가 정한 순서): **지금 띠**(지금 도는 일 · 다음 예약 · 문제 · 승인·처리 대기) → **자료 흐름도**(자료원 → 수집 → 저장·중계 → 분석 판 → 결론·검증 → 화면·알림, 운영 고리 — 2026-12-16 6층·판마다 한 칸·칸을 누르면 이어진 길) → **에이전트 작업·승인 대기열** → **오늘 일정표**(24시간, 지금 선 · 예약마다 실제 실행 결과).
- 아래 칸: 워크플로(하는 일·예약 한국 시각·실행 계기·쓰는 도구·마지막 실행·7일 성적) · 에이전트 · Claude 예약 작업 · 도구(실시간 중계 맥박·PC 수집기·토큰 보관함·깨우기 장치 …) · 점검 보고(업그레이드 에이전트의 예전 운영 점검 화면 그대로).
- 읽기만 한다. 승인·거절은 Claude 채팅에서 "U-… 승인". 노랑 신호 없음.

## 어떻게 도는가
```
워크플로 ops-hub (운영 파일 push · 자료 수집 현황/감시/대기열 동기화가 끝날 때 · 30분 예비 예약)
  └ ops/hub/build.py
      ├ docs/ops/data/hub.json  목록 — 워크플로 파일(머리글·예약·계기·비밀값 이름으로 쓰는 도구) + catalog.json(사람이 쓴 '하는 일')
      │                         + 운영 점검 7일 숫자 + Claude 예약 작업(업그레이드 에이전트가 매일 확인한 값) + 켜짐·꺼짐 → 바뀔 때만 main 커밋
      └ hub-data 가지(한 커밋으로 덮어씀) live.json(진행 표시·대기열·수리 기록·최근 커밋) · runs.json(지난 26시간 실행)
총괄 실시간 창구 (Cloudflare Worker kospi-ops-hub, ops/hub/worker/ — 배포 ops-hub-deploy)
  └ /hub 15초: 최근 실행 80개 · live.json(바뀌었을 때만) · 최근 커밋 · 실시간 중계 맥박   /runs · /dh(자료 수집 현황)
웹판 docs/ops/index.html + hub.js (+ report.js = 점검 보고, ../datahub/judge.js = 자료 상태 판정)
  ├ 창구를 15초마다 읽음(화면을 안 보면 멈춤)
  ├ 창구가 안 되면 GitHub 를 직접(조회 한도 시간당 60번 — 남은 횟수로 간격 자동 조절) + hub-data/datahub-data 원본
  └ 그것도 안 되면 함께 올린 저장값(data/live.json·runs.json·dh.json — claude.ai 판)
```
- 에이전트 '지금 일하는 중'은 각 에이전트가 남기는 **진행 표시**(`ops/live/<id>.json`, 연구소는 `lab-data` 가지 `state/live.json`)로 본다 — 지시 문서 5개(REPAIR·UPGRADE·LAB·JUDGE·PAPER_AGENT.md)의 「진행 표시」 절. 표시가 없는 Claude 예약 작업은 예약 시각 + 평소 걸린 시간으로 '도는 중(추정)'만 표시한다.
- KRX·한국투자·카카오톡을 부르지 않는다. 비밀값은 GitHub 실행 토큰과 창구의 읽기 토큰(GH_TOKEN, Cloudflare secret)뿐 — 어디에도 찍지 않는다. 예약 작업 본문은 공개 웹판에 싣지 않는다.

## 손볼 때
- 새 워크플로: `catalog.json` 의 `wf` 에 `{"do": "하는 일 한 줄", "kind": "rt|collect|calc|research|notify|ops|deploy|test"}`. 없으면 웹판이 머리글을 쓰고 '설명 없음'으로 표시.
- 새 에이전트·도구·흐름도 칸: `catalog.json` 의 `agents` · `tools` · `flow`(노드의 `wf` = 워크플로 name, `g` = 자료 수집 현황 묶음, `h` = 자료의 받는 방식, `c: 1` = 작은 칸, `link` = 웹판 경로 · `edges` 의 셋째 값 `1` = 조용한 길: 칸을 고르거나 올렸을 때만 그림). 새 판이 생기면 `flow.nodes` 에 `bd` 층 칸 하나와 그 판이 읽는 저장·쓰이는 곳 길을 더한다.
- 미리 보기: `python3 ops/hub/build.py --out /tmp/hub --no-api` (API 없이 목록만).
- 창구 점검: `node ops/hub/worker/test.mjs` (가짜 GitHub·가짜 중계).

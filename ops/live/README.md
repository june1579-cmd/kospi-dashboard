# ops/live — 에이전트 진행 표시(2026-12-09~)

사용자 요청 "에이전트가 지금 일하는 중인지 정확히 보이게". 총괄 웹판(docs/ops/)이 이 파일들로 「진행 중 · 끝남 · 실패」를 보여 준다.
각 에이전트가 자기 파일 하나만 통째로 덮어쓴다 — 수리 `repair.json` · 업그레이드 `upgrade.json` · 예측 검증단 `judge.json` · 모의투자 연구소 `paper.json`
(대시보드 연구소는 `ops/` 를 고치지 않으므로 `lab-data` 가지의 `state/live.json`). 규칙은 각 지시 문서의 「진행 표시」 절.

```json
{"id": "repair", "name": "수리 에이전트", "state": "running", "run": "매일", "started": "2026-12-09 20:47", "ended": "", "model": "Opus 5.5", "note": "열린 요청 3건 처리"}
```
- `state`: running(시작할 때) → done · failed · stopped(끝날 때, 마지막 커밋에 함께). 시각은 한국 시각.
- 공개 저장소 — 비밀값·개인 정보·예약 작업 본문은 쓰지 않는다. 이 폴더가 바뀌어 올라오면 워크플로 ops-hub 가 총괄 요약을 다시 만든다.

# 코스피 미수 반대매매·신용 대시보드 — 자동 갱신 저장소

평일 **아침 확정(08:23)·잠정(15:43)·확정(20:23)** 세 구분으로, GitHub Actions 가 자료를 모아 통합 원자료 엑셀을 갱신하고 대시보드 자료·웹판(`docs/`)을 다시 계산한 뒤 **카카오톡(나에게 보내기)** 으로 상황·매매 신호를 보고한다.
그 뒤 Claude 예약 작업(08:55·15:55·20:55)이 이 저장소를 읽어 대시보드(claude.ai 아티팩트)에 자료를 올린다.
이 저장소에는 코스피 대시보드 말고도 시스템이 열한 개 넘게 더 돈다 — 아래 「시스템 한눈에」(2026-11-30 고쳐 씀, 그 전 판은 11/15).

```
수집(dashboard_collect.py) → 공개 저장소(kr-flow-dashboard) → 엑셀 갱신(daily_update.py)
→ 재계산(pkg/reproduce.py + quant.py) → 보고문(report_signals.py) → 카카오톡(kakao_send.py) → commit/push
```

## 시스템 한눈에

분류는 `ops/systems.json`(업그레이드 에이전트가 쓰는 시스템 분류표) 그대로다. 워크플로 이름은 `.github/workflows/*.yml` 의 `name:` 값이다(예: `update.yml` 의 이름은 `dashboard-update`).
**(다른 가지)** 뒤에 적은 이름은 `main` 에 워크플로 파일이 없는 것이다 — 다른 가지에 있거나 지금은 없다. 결과 파일은 가지를 따로 적지 않았으면 `main` 이다.

| 시스템 | 하는 일 | 워크플로 | 주요 결과 파일 | 설명 문서 |
|---|---|---|---|---|
| 코스피 대시보드 | 평일 세 구분(아침 확정·잠정·확정)으로 자료 수집 → 엑셀 갱신 → 재계산 → 웹판·카카오톡. 장중 도달 확률과 그 정시 시계 배포도 이 묶음. 장중 도달 확률 새 판(08:10~20:10판)용 1분봉·모형과 20:10판 | `dashboard-update` · `market-extra` · `reach` · `cfclock-deploy` · `reach-bars` · `reach-night` · `rt-test`(지금판 중계 메움·한국투자 실시간 시험, 손으로 또는 cfclock 이 부름) · `rtrelay-deploy`(지금판 실시간 중계 배포, `rtrelay/` 가 바뀌면) | `docs/meta.json`(웹판 자료) · `state/kakao_sent.json`(카톡 발송 기록) | 이 문서 |
| AI 경고판 | AI 선행지표 경고판 — 숫자 수집·기준일 점검·단계 계산·웹판, 변화가 생기면 카카오톡 | `ai-board` · `ai-board-alert` (다른 가지) ai-feed | `ai_board/status.json`(계산 결과) · `docs/ai/data`(웹판 자료) | `ai_board/CLAUDE_RUN.md` |
| 선물옵션·미국 옵션 | 미국·한국 선물옵션 대시보드(웹판 `docs/fo/`), 미국·한국 연동 계산(웹판 10절), 미국 옵션 아침 추정(07:40 카카오톡)·OCC 공식 확정(낮 카카오톡)·공개 시각 측정, 미국 23시간 거래의 세션별 등락(웹판 12절, 2026-12-08 추가) | `fo-dashboard` · `opt-live`(평일 08:55·12:22·16:20 — 한국투자 조회로 옵션 행사가별 장중 실시간 중계·마감 뒤 임시값) · `usk` · `us-walls` · `occ-walls` · `pub-watch` · `usx`(화~금 07:27 · 토 10:12 · 평일 15:49·18:07 — 한국투자 해외 시세로 미국 주식·ETF 12종목 23시간 1분봉과 세션 요약, 한국 장중에는 돌지 않음) | `docs/fo/data` · `uswalls/latest.json` · `uswalls/occ_latest.json` · `deriv-research` 가지 `deriv/us/out/dash.json` · `usx/data/sessions.csv` · `us-bars` 가지(미국 분봉 원본) | `fo/README.md` · `uswalls/README.md` · `usx/README.md` |
| 통합 결론 | 지수 방향을 다루는 모든 판(정밀 검증 확률·국면·큰 흐름·매매 신호·외국인 투매·VIX 신호·애프터마켓·야간선물·간밤 미국·미국 낮 시세[관찰만])을 같은 잣대(걷기 전진, 기준선 대비 Brier)로 채점해 실력이 확인된 판만 하나의 확률로 합치고, 1~10거래일 뒤 방향·범위를 기록·채점. 초·분 단위(1초·10초·1분·10분 뒤) 식도 여기서 맞추고 웹판이 실시간 시세로 매초 다시 계산. 장중 도달 확률·연구소 조합은 뺌(2026-12-02 사용자 지정) | `verdict` | `docs/verdict/data/verdict.json`(웹판 자료) · `verdict/data/pred_log.csv`(예측 기록) · `verdict/data/micro_log.csv`(초·분 판 날짜별 성적) | 아래 「통합 결론」 |
| 예측 검증 | 판마다 정해진 시각에 낸 확정 예측을 장부에 얼려 매일 채점하고(다시 계산돼도 처음 값으로), 과거 재채점으로 판과 판 사이 실력·흔들림·범위·방향·새 변수를 시험한다. 완충 값과 범위 보정은 그림자 시험을 거쳐 잠금 기준(`judge/criteria.json`, 사용자만 바꿈)을 통과하면 자동 반영, 나빠지면 자동으로 되돌린다. 평일 17:51 + 토 10:51, 키·로그인 없음 | `judge` | `docs/judge/data`(웹판 자료) · `judge/ledger.json`(확정 예측 장부) · `judge/state.json`(완충 상태) · `judge/queue.json`(도전자 대기열) | `JUDGE_AGENT.md` |
| 돈의 흐름 | 한국 주식시장에 들어와 있는 돈을 투자자별로 나눠 보고(시가총액·외국인 보유·예탁금·신용, 투자자별 순매수 코스피·코스닥 상세 12구분), 2015년부터의 흐름이 지수에 미친 영향을 단기·중기·장기로 계산. 코스피 대시보드 갱신·금투협 PC 수집이 끝날 때마다 돌고 KRX 는 새 날짜가 필요할 때만 줄(krx-lock)을 지나 부른다(2026-12-03 추가). **실시간**: 평일 08:00~20:00 `money-rt`(07:57·11:58·15:58 출발, 깨우기 장치 대상)가 한국투자 조회로 투자자별 순매수·선물 투자자별·프로그램 매매(KRX·넥스트레이드)·지수를 10초마다 받아 실시간 중계 채널 `money`(`rtrelay/` 의 `?ch=money`)로 보내고, 웹판 맨 위 「지금(실시간)」이 그린다. 20시 뒤 넥스트레이드 투자자별 공표값을 확인해 보낸다 | `money` · `money-rt` · `money-rt-probe`(자료 경로 시험, 손으로만) · `money-hist-probe`(hist_probe.py 바뀔 때·손으로 — 과거 분 자료 출처 시험, 로그만·저장 없음) | `docs/money/data/money.json`(웹판 자료) · `money/data/`(원자료 CSV) · `money/holdings.json`(보유 기준 느린 통계 — 손으로 갱신) · `intraday-flow` 가지 `flow/YYYY-MM/날짜_money.csv`(실시간 분 기록) | `money/analyze.py` · `money/rt.py` 머리말 |
| 테마 강세 | 테마(네이버 테마 261개)·업종(KRX 지수업종 42개)별 강세를 실시간으로 계산해 표시(2026-12-03 추가). **실시간**: 평일 08:00~20:00 `theme-rt`(07:54·11:55·15:55 출발, 깨우기 장치 대상)가 한국투자 여러 종목 시세(30종목씩, 통합 시세)로 전 종목을 약 40초에 한 바퀴 받아 점수(등락률 40·오른 종목 비율 20·거래대금 쏠림 25·외국인+기관 수급 15)·강세 판정·강세 구간을 계산하고 실시간 중계 채널 `theme` 로 보낸다. **몇 시까지**: 과거 5분 눈금 기록에서 같은 시각대 강세가 얼마나 더 이어졌는지(구간 끝에 걸린 사례는 카플란-마이어 방식으로 처리)로 30·60분 뒤·구간 끝까지 유지 확률과 예상 종료 시각을 내고 매일 채점. **관계**: 일봉 250일로 "이 테마가 상위 10%였던 날 약했던·함께 강했던 테마", 5분 기록으로 "강세로 올라선 뒤 60분 동안 점수가 오른·내린 테마". 과거 자료는 `theme-hist`(평일 20:25 — 일봉 한 번, 과거 1분봉은 묶음별 거래대금 상위 종목만 최근 20일), 구성표는 `theme-map`(평일 07:20). KRX·금투협 로그인 없음, 주문 없음 | `theme` · `theme-rt` · `theme-hist` · `theme-map` · `theme-probe` | `docs/theme/data/theme.json`(웹판 통계) · `theme/data/themes.json`(구성표) · `theme/data/base.json`(평소 비중) · `theme-data` 가지(일봉·5분 눈금·예측·15:40 종가) | `theme/core.py` 머리말 |
| 태양·그림자 | 코스피 지수와 같은 모양으로 움직이되 먼저 가는 종목(태양)과 늦게 따라오는 종목(그림자)을 찾아 시간차를 본다(2026-12-07 추가). **과거 검증**: `lead`(평일 20:33 + 코드·자료 요청)가 lead-data 가지의 1분 묶음(코스피 거래대금 상위 500)으로 날마다 그 전 20거래일만 보고 명단을 고르고 다음 날 재는 걷기 전진 — 앞섬 점수·지수 고점·저점 앞뒤 시간차·신호 세 갈래(선행 격차·태양 전환·그림자 따라잡기)의 비용 뺀 성적과 등급(통과/관찰/미달). 규칙 `lead/rules.json` 은 잠금(사용자만 변경, `RULES_SHA`). **실시간**: `lead-rt`(08:51·11:41 출발, 정규장)가 돈의 흐름 실시간의 코스피 지수(money 채널)와 테마 강세 실시간이 함께 보내는 대상 300종목 값(leadpx 채널, `lead/hook.py` — 한국투자 호출을 늘리지 않음)으로 오늘의 지수·태양·그림자 선, 고점·저점 시간차, 신호(참고), 오늘 순위를 중계 lead 채널로 보낸다. PC 분봉 수집이 끝나면(pc-notify done) 태양·그림자 30종목을 5초마다 직접 조회하는 2단계로 자동 전환. **날짜 잇기**: `lead-bars`(평일 20:07)가 PC 수집 완료 뒤부터 그날 1분봉을 받아 lead-data 에 하루씩 더한다(`lead/bars.py`). 통과 기준에는 '같은 날 무조건 진입보다 나을 것'이 들어 있다(2026-12-07 사용자 승인). 주문 없음 | `lead` `lead-rt` `lead-bars` | `docs/lead/data/lead.json` `docs/lead/data/last.json` · lead-data 가지(`bars/` 1분 묶음, `rt/` 실시간 기록) | `lead/core.py` 머리말 · lead-data 가지 README |
| 종목 패턴 | 개별 종목(코스피·코스닥 거래대금 상위 500 + 방어종목 명단 + 태양·그림자 대상 + 직접 추가, 약 880종목)의 1년 흐름·수급 주체(투자자 12구분·공매도·대차·신용·프로그램)·패턴을 보고, 1·5·20·60거래일 방향 확률을 걷기 전진으로 내 채점한다(2026-12-09 추가). **저녁** `stockpat`(평일 20:41): 한국투자 조회로 그날 자료를 잇고(처음은 1년치를 예산 안에서, 다음 날 이어 받음 — 초당 약 2.8건) → 분석·예측 → 확정 예측을 장부에 얼림(덧붙이기만) → 웹판 자료. **아침** `stockpat`(07:47): 호출 없이 통합 결론 아침 값으로 1거래일 '시장 보정' 확률만 다시. **실시간** `stockpat-rt`(08:01·11:58·15:58 출발): 테마 강세 실시간이 받는 시세·가집계를 `stockpat/hook.py` 가 spatpx 채널로 함께 보내고(호출 0), 관심 종목(최대 60)만 가집계·종목 프로그램을 10분마다 조회 → 실시간 추정(관찰)을 spat 채널로. 잠금 규칙 `stockpat/rules.json`(사용자만, `RULES_SHA`). 1거래일 상위 종목은 모의투자(`stockpat` 에이전트)로 넘김. KRX·금투협 로그인·주문·카카오톡 없음 | `stockpat` · `stockpat-rt` · `stockpat-probe`(출처 시험, 손으로) | `docs/stockpat/data/stockpat.json`(요약) · `docs/stockpat/data/signals.json`(모의투자로) · `docs/stockpat/data/last.json`(실시간 마지막 값) · `stockpat-data` 가지(`s/종목.csv` · `ledger/pred.csv` · `rt/`) · `stockpat-web` 가지(종목 상세 `s/종목.json.gz`, 저녁마다 한 커밋으로 덮어씀) | 아래 「종목 패턴」 · `stockpat/analyze.py` 머리말 |
| 모의투자 연구소 | 모든 대시보드의 확률·신호를 그 시각에 알 수 있던 값만으로 읽어 1분봉 위에서 당일 청산 모의 거래(지수 ETF·선물·종목, 수수료·세금·슬리피지 차감, 자체 가상 장부 — 실제 주문 없음)를 계산(2026-12-05 추가). 에이전트마다 모든 거래 꼴을 시험하고 잠금 기준(`paper/rules.json`)을 통과한 도전자만 설정을 자동으로 바꿈. 성적이 나쁜 판은 예측 검증단·업그레이드 에이전트로 넘김 | `paper` · `paper-long`(토 09:23·연구 작업이 부름 — KODEX 200 일별 시가·종가로 2015년부터 12년 사전 시험) · `paper-opt0`(손·한 번 예약 — 옵션 만기일 1분봉 지난 1년치 한꺼번에 받기) · `paper-try`(손으로 — 시험용 계산, 아무것도 저장하지 않음) | `docs/paper/data/paper.json`(웹판 자료) · `paper/ledger/live.csv`(실전 기록) · `paper/state/`(지금 설정·기록) · `paper-data` 가지(레버리지·인버스·종목 1분봉) | `PAPER_AGENT.md` |
| 대시보드 연구소 | 모든 판을 자동으로 연구하고 진화시키는 연구소(2026-12-07 추가, 1단계). 매일 21:45 네 판(장중 도달 확률·통합 결론·선물옵션·모의투자)의 '낸 값과 실제'를 한 성적표로 모으고, 틀린 건마다 원인 후보를 붙이고(실패 원인 장부), 그날 실시간 기록의 끊김·늦은 시작·일찍 끝남을 재고, 연구 과제 후보를 여섯 갈래로 적는다. 실험 가지(`lab/…`)는 시험 문(`lab-gate`)이 main 의 코드로 판정한다(잠금·범위·문법·시운전). 키·로그인 없음, 표준 라이브러리만. 판단은 Claude 예약 작업 '대시보드 연구소 총괄'(월~토 22:40)·'주간 깊은 검토'(일 18:10)가 한다 | `lab-ledger` · `lab-gate` | `docs/research/data/lab.json` · (가지 `lab-data`) `scorecard.json` · `failures.json` · `rt_history.json` · `tasks.json` · `registry.json` · `notes/` | `LAB_AGENT.md` |
| 자료 수집 현황 | 저장소·자료 가지에 쌓이는 모든 자료(144종)를 한 화면에서 본다(2026-12-08 추가). 자료마다 마지막 날짜·시각, 처음~끝 기간, 빠진 거래일, 받는 워크플로의 마지막 성공을 GitHub 가 세어 `datahub-data` 가지에 올리고, 웹판이 지금 시각으로 정상·늦음·멈춤을 가른다. 웹판은 GitHub 실행 기록(2분마다)과 실시간 중계의 마지막 값 시각(20초마다)을 직접 읽어 '지금 도는 수집'을 보여 준다. 수집 워크플로가 끝날 때마다 돌고(GitHub 30분 예약은 예비), main 에는 하루 한 번만 올린다. KRX·금투협·한국투자를 부르지 않음, 비밀값 없음, 카카오톡 없음 | `datahub` | (가지 `datahub-data`) `status.json` · `docs/datahub/data/status.json`(하루 한 번 예비 사본) · `datahub/registry.json`(자료 목록) | `datahub/README.md` |
| 연구소·Signal A | 선물·옵션·미국 자료로 코스피 매수·매도 신호를 찾고 검증하는 연구(갈래 A·B·D 라운드, 통과 기준 검증, 통합 예측 연구소 갈래 U). `main` 에 파일이 있는 것은 통합 예측 연구소(`uni-lab`)뿐 | `uni-lab` (다른 가지) deriv-lab · deriv-lab-b · deriv-lab-d · deriv-notify · deriv-scan · criteria-study · evolve-gate · signal-a-freeze · signal-a-pipeline · signal-a-stage2 · signal-a-x1 · signal-a-x2 · signal-a-x3 · labweb-data · labweb-notify | `docs/lab/data`(연구소 웹판 자료) | 없음 |
| 원자료 수집(KRX·금투협·공매도) | 공매도 과거 자료 받기, 금투협 자료 PC 사본 받기, 선물·옵션 원자료 수집(KRX 로그인 — `deriv-research` 가지) | `short-backfill` · `kofia-watch`(12/01 예약 내림) · `kofia-pc`(PC 수집기가 보낸 금투협 자료 받기) · `krx-pub-watch`(KRX 옵션 당일분 공개 시각 재기, 12/01~12/04 — 끝나면 빼도 됨) (다른 가지) deriv-research · validation-collect · screen-collect | `deriv-research` 가지 `deriv/data`(선물·옵션 원자료) · `data/kofia_pc`(금투협 PC 사본) · `kofia-watch` 가지(금투협 공개 시각 기록) | 없음(수집 관리 인계 자료는 `handover/deriv_collect.md`) |
| 방어종목 명단 | 방어종목 통합 명단 웹판. `main` 에서는 주 1회 매매 신호·종목 명단 검증(`audit`)이 돈다 | `audit` (다른 가지) stocks-daily · quality-validation · quality-validation-dart | `docs/stocks/stocks.json`(명단 웹판 자료) | 없음 |
| 분봉 수집기·한국투자 API | 한국투자증권(KIS) API 연결·호출 한도 시험, PC 분봉 수집기 알림 전달·감시, 장중 선물 수급 수집(5초 간격)과 09:10판 장중 도달 확률(`intraday-flow` — 새 판 6개(08:10·08:50·10:00·13:00·14:50·15:40) 계산 포함). **토큰 보관함**(2026-12-05): 한투 토큰은 받을 때마다 카톡 알림이 가므로 `kis-token` 이 매일 06:10 한 번 받아 `kis-token` 가지에 암호화해 두고 모든 GitHub 작업이 같이 쓴다(12:40 보정, 대체 발급이 있던 날만 카톡) — `reach/kis_vault.py` 머리말 | `kis-connect-test` · `kis-minute-probe` · `kis-pc-selftest` · `kis-rate-recheck` · `pc-notify` · `pc-watchdog` · `intraday-flow` · `kis-night-check`(야간선물 한국투자 API 대조 시험, 손으로만) · `kis-token`(토큰 보관함, 06:10·12:40, 깨우기 장치 대상) | `intraday-data` 가지(분봉 기록) · `kis-token` 가지(`token.json`, 암호화된 토큰) | `kis/README.md` |
| 반대매매 당일 예정치 | 그날 저녁까지의 값으로 반대매매 예정치를 내고, 금투협 확정치가 나오면 바꾼다. 계산은 `dashboard-update` 안에서 돈다(`run_pipeline.py` 의 「5a3 반대매매 예정치」) | (다른 가지) liq-nowcast · liq-lines | `state/liq_nowcast_live.csv`(예정치 기록) | 없음(아래 「설명 문서가 없는 폴더 세 개」) |
| 감시·수리·업그레이드 | 한 시간마다 워크플로 실패·자료 멈춤 감시와 안전한 재시도, 안 풀리면 수리 요청. 운영 점검 숫자 모으기, 업그레이드 요청 동기화·카카오톡, 깨우기 장치 배포 | `watchdog` · `ops-audit` · `ops-sync` · `ops-notify` · `wake-deploy` (다른 가지) pages-build-deployment | `ops/systems.json` 에는 없음 — 감시 상태 `report/watchdog.md`, 수리 요청 `state/repair_request.json`, 업그레이드 대기열 `ops/upgrade_queue.json`, 점검 숫자 `docs/ops/data/` | `REPAIR_AGENT.md` · `UPGRADE_AGENT.md` · `ops/wake/README.md` |
| 시험·탐색(일회성) | 자료 출처 시험, 해마다 1월 초 외국인 투매 신호 조합 다시 뽑기, 묶음 규칙 + 연구소 신호 합친 성적 계산 | `probe` · `fpanic-yearly` · `combine-study` · `reach-probe`(한국투자 API 시험, 손으로만) · `research-reentry`(재진입 기다리는 날 다시 검증, 손으로만, 결과 `reentry-wait` 가지) · `research-foreign`('바닥 뒤 외국인 순매수' 매수 신호 다시 검증, 손으로만, 결과 `foreign-follow` 가지) (다른 가지) combo-probe · top50-probe · turn-probe · turn-pre · surge-pre · dart-keycheck | 없음 | 없음 |

## 정해진 시각 장치 두 개

GitHub 자체 예약(cron)이 이 저장소에서 몇 시간씩 늦거나 빠져서, 정확한 Cloudflare 예약이 정해진 시각에 GitHub 워크플로 실행을 요청한다. 둘 다 계산은 하지 않고 실행 요청만 한다. GitHub 예약은 예비로 남아 있다.

- **`kospi-wake`**(`ops/wake/`, 배포 `wake-deploy`): 매분 깨어 대상 워크플로의 예약 식과 지금 시각을 맞춰 보고, 맞으면 그 예약 식을 `slot` 입력에 넣어 `workflow_dispatch` 로 부른다. 이렇게 돈 실행은 이름에 「· 깨우기」가 붙고 예약으로 돈 것과 똑같이 움직인다. 늦게 온 예약 실행은 첫 단계(`ops/wake/guard.py`)가 스스로 취소한다. 대상은 `ops/wake/targets.json`(2026-12-03 `money-rt` 추가 — 아래 목록은 그 전 13개: `watchdog` · `pub-watch` · `krx-pub-watch` · `dashboard-update` · `fo-dashboard` · `usk` · `us-walls` · `occ-walls` · `ai-board` · `kis-rate-recheck` · `pc-watchdog` · `audit` · `ops-audit`), 켜짐 여부는 `ops/wake/active.json`. 설명·끄는 법: `ops/wake/README.md`.
- **`kospi-reach-clock`**(`cfclock/`, 배포 `cfclock-deploy`): 평일 한국 시각 06:31·06:45·07:20·08:20(06:50판 계산·확인), 08:02·08:13·08:30(오전 수급 수집 출발·확인 — 08:10판 때문에 08:02), 12:02·12:15(오후 수급 수집 출발 확인), 16:21·16:45(16:20판 계산·확인), 16:35(새 판용 1분봉 더하기·다시 학습 `reach-bars`), 20:07·20:20(20:10판 `reach-night` 계산·확인)에 워크플로를 부른다. '확인' 시각에는 결과 파일(`docs/reach/data/pre.json`·`eve.json`·`b2010.json`)이나 진행 중인 실행이 이미 있으면 부르지 않는다. 그 밖에 장중 3분마다 지금판 중계 감시·자동 복구(`rt-test` relay), 야간장 15분마다 야간선물 중계 감시(`night-rt`)도 한다(`cfclock/wrangler.toml` 둘째·셋째 예약).

## 설명 문서가 없는 폴더 세 개

아래는 각 코드 파일 머리말에 적힌 내용만 옮긴 것이다.

- **`reach/` — 장중 도달 확률**(코스피200 현물·근월물 선물): 다음 거래일 고가가 기준점 +x% 이상, 저가가 기준점 −x% 이하가 될 확률을 0.1% 단위로 낸다. 기준점은 전날 종가와 시가.
  판은 셋이다 — 16:20판(`eve`, 그 시각에 알 수 있는 값만으로 다음 거래일), 06:50판(`pre`, 2026-12-01 08:30판에서 이름 변경, 야간선물·간밤 미국·변동성), 09:10판(`post`, 06:50판 + 시가와 장 초반 고가·저가). 16:20판·06:50판은 `reach` 워크플로가, 09:10판은 `intraday-flow` 오전 작업(`reach/flow.py`)이 계산한다.
  2026-12-01 새 판 일곱: 08:10판(`b0810`, NXT 프리마켓 첫 10분) · 08:50판(`b0850`, 06:50판 + 선물 시가 갭 — `model.py` 의 `fo`, 같은 통과 기준) · 10:00·13:00·14:50판(`b1000`·`b1300`·`b1450`, 남은 장의 고가·저가·종가) · 15:40판(`b1540`, 저녁 시간외·NXT 애프터마켓 대형주 묶음 등락) · 20:10판(`b2010`, 다음 날 아침 NXT 프리마켓·시가·고가/저가), 그리고 06:50판의 NXT 프리마켓 예상. 08:50판 말고는 한국투자 1분봉 이력이 약 1년뿐이라 '관찰 등급'(`docs/reach/data/eval_intra.json`). 시간외·NXT 는 지수가 없어 대형주 30종목 묶음(`basket.json`)을 지수 대용으로 쓴다. 08:10~15:40판은 `intraday-flow` 작업 안에서 정해진 시각에, 20:10판은 `reach-night` 가 계산한다.
  `intra.py` 새 판 특징표·모형·검증·실시간 계산 · `bars.py` 과거 1분봉 받기(`reach-bars` 가지, 워크플로 `reach-bars` 가 매일 더하고 다시 학습) ·
  `model.py` 자료 만들기·걷기 전진 검증·전체 학습 · `live.py` 오늘의 확률표 · `hits.py` 날짜별 적중 분석 · `flow.py` 장중 선물 투자자별 수급·시세 쌓기(`intraday-flow` 가지) · `kis.py` 한국투자증권 시세 도구 · `dash_export.py` claude.ai 대시보드용 CSV. 결과는 `docs/reach/data/`(`pre.json`·`eve.json`·`eval.json`·`hits.json`).
- **`cfclock/` — 장중 도달 확률 정시 시계**(Cloudflare Worker `kospi-reach-clock`): 위 「정해진 시각 장치 두 개」의 둘째. `worker.js`(시각 확인 → 결과·실행 상태 확인 → 필요하면 실행 요청) · `wrangler.toml`(Cloudflare 예약) · `test.mjs`(가짜 GitHub 로 하는 로컬 점검). `cfclock/` 이 바뀌어 `main` 에 올라오면 `cfclock-deploy` 가 배포한다.
- **`nowcast/` — 반대매매 당일 예정치**: `liq_features.py` 가 입력값을 만든다(행 T = T일 저녁 20시에 알 수 있는 값만 — 금투협은 T-1 기준일까지, 목표인 T일 반대매매는 입력에 쓰지 않음). `liq_nowcast.py` 가 점 예측(선형 10개 설정 평균)과 범위(80%·90%)를 낸다.
  결과는 `out/liq_nowcast.csv`(날짜별 예정치·범위·확정치)와 `state/liq_nowcast_live.csv`(확정치가 없을 때 낸 예정치의 기록 + 나중에 들어온 확정치). 확정치 칸은 금투협 원자료 그대로 두고 예정치는 따로 적는다(추정으로 채우지 않음).

## 통합 결론(2026-12-02 추가)

- **웹판**: https://june1579-cmd.github.io/kospi-dashboard/verdict/ (`docs/verdict/index.html` 한 파일 — 자료 `docs/verdict/data/verdict.json` 을 읽고, 실시간 시세 중계(`rtrelay/`)로 받은 코스피200 현물·선물 값으로 매초 다시 계산한다)
- **계산**: 워크플로 `verdict`(선물옵션 계산·1분봉 더하기가 끝날 때마다 + 예비 예약 네 번). `verdict/build.py`(일 단위 채점·합치기·기록) · `verdict/micro.py`(초·분 단위 식, '오늘 종가 방향' 식 검증). 저장소 파일만 읽는다(로그인·비밀값 없음).
- **채점 방법**: 판마다 그날 값이 놓인 칸(과거 대비 자리 5칸·상태)의 과거 상승 비율을 걷기 전진으로 내고(그날까지 결과가 나온 사례만), 기준선(그때까지의 상승 비율)보다 Brier 점수가 나은지 묶음 부트스트랩으로 본다. `t = 개선 ÷ (1.645 × 표준오차)`, 비중 `s = t − 1` 을 0~1 로 자름 — 5% 유의 전에는 0.
- **미리 보기 막기**: 금투협 자료가 다음 영업일에 들어와 그날 값이 나중에 바뀌는 판(정밀 검증 확률·국면·매매 신호·지표 점수)은 확정된 전 거래일 값으로 채점·반영한다(하루 늦춤). 규칙을 과거 전체를 보고 고른 판(재진입 조합)은 채점만 하고 합치지 않는다. 밤사이 판(애프터마켓·야간선물 20시·간밤 미국·야간선물 마감)은 값이 들어온 뒤에만 반영하고, 장이 열린 뒤의 '남은 구간 기울기'에서는 뺀다(시가에 이미 반영).
- **합치기**: 로그 오즈 = 기준선 + Σ s×(판 − 기준선) ÷ (1 + ρ(K−1)). 실력이 확인된 판이 없으면 합친 값이 곧 기준선이다(근거 없이 한쪽으로 기울이지 않는다). 가중치를 2023년 전 자료로만 정하고 그 뒤에 채점한 「정직한 시험」 결과를 함께 적는다.
- **초·분 단위**: 1초·10초·1분 뒤는 코스피200 현물 지수 방향(선물이 현물보다 먼저 움직이는 것을 씀), 10분 뒤는 선물 방향. 보류 구간에서 기준선을 이긴 판만 모형 값을 쓰고 나머지는 기준선을 적는다(선물옵션 웹판과 같은 규칙). 1초 기록(`flow/…_tick.csv`)이 4일 쌓이면 1초·10초 판이 그 자료로 바뀐다.
- **실시간 시세**: `reach/rt.py` 가 9:10판 전에도 시세를 중계로 보낸다(2026-12-02). 프리마켓(작업이 켜지는 08:02~08:20 무렵 ~ 08:50)에는 NXT 대형주 30종목 체결로 묶음 등락을 만들어 08:10판 모형으로 다시 본 '프리마켓 지금판'(검증 전)을 장중 도달 확률 지금판과 통합 결론에 보여 준다. 08:50 에 NXT 구독을 풀고, 구독 직후 연결이 두 번 끊기면 그날은 NXT 를 끈다.
- **자료가 들어오는 대로(2026-12-02)**: 06:31 무렵 06:50판의 야간선물·간밤 미국 값을 먼저 반영(워크플로 `reach` 뒤에 계산) → 08:00대 NXT 프리마켓 묶음 → 08:45 개장 전 선물 → 09:00 현물 지수 순으로 웹판이 바로 다시 본다. 개장 전 식(`verdict/micro.py` preopen)은 오늘 종가 등락 = a + b × 그 시각의 값, 걷기 전진 검증, 관찰 등급.
- **야간선물 실시간(2026-12-02)**: 워크플로 `night-rt`(18:00·23:57·05:52 출발, `verdict/night_rt.py`)가 야간장 동안 야간선물 지금 값을 5초마다 조회해 중계로 보내고, 웹판이 다음 거래일 확률을 다시 본다(식은 야간장이 끝난 값으로 맞춘 것 — 도중에는 남은 시간만큼 폭을 넓힘). 분 기록은 intraday-flow 가지 `flow/…_night.csv`. 2026-12-05: 마지막 칸(05:52~06:02)이 06:00 마감 뒤 끝 값을 분 기록 마지막 줄(bar=300000)과 중계(G.fin)로 남기고, 끝나자마자 `verdict` 가 다시 계산한다 — 야간선물 끝 값은 그 분 기록에서, 간밤 미국 값은 `verdict/us_fast.py`(야후 일봉, 마감 직후 잠정)에서 먼저 읽고 06:37 선물옵션·08:23 코스피 대시보드 확정 값이 오면 바뀐다. 웹판은 새 계산이 올라올 때까지 끝 값을 쥐고 있는다.
- **기록**: 같은 기준일·지수·지평에서 확률이나 반영된 판 수가 바뀔 때만 `pred_log.csv` 에 한 줄 적고, 목표일 종가가 나오면 채점한다. 값이 앞 계산과 같으면 `verdict.json` 도 다시 쓰지 않는다(커밋 없음).
- **시험용**: `python verdict/build.py --asof 2026-12-01 --out /tmp/x.json` — 그날까지의 자료만 쓴 것처럼 계산(기록하지 않음).

## 종목 패턴(2026-12-09 추가)

- **웹판**: `docs/stockpat/index.html` 한 파일 — 요약 `docs/stockpat/data/stockpat.json`, 종목 상세는 `stockpat-web` 가지의 `s/종목.json.gz`(raw.githubusercontent 로 읽음 — main 을 무겁게 하지 않으려고), 실시간은 중계 `spat` 채널(못 붙으면 `data/last.json`).
- **수급 주체**: 같은 날 순매수(평소 거래대금 대비)와 등락의 상관 = 가격 주체 · 5일 순매수와 다음 5일 수익의 상관(t ≥ 2, 겹침 보정) = 선행 주체 · 가장 반대로 움직이는 주체 = 역행 주체 · 1년 순물량의 추정 평균단가(그날 평균가로 환산).
- **방향 확률**: 특징 73개(수급·공매도·대차·신용·프로그램·가격·시장)로 L2 로지스틱 회귀를 전 종목 모아 맞춘다. 걷기 전진 — T 날 종가까지 결과가 난 표본(t + h ≤ T)만으로 5거래일마다 다시 학습, 벌점은 학습 구간 안 검증으로만 고름. 시장 대비(지수보다 더 오를지)도 따로. 1거래일은 통합 결론 지수 확률(과거 재현 back_long)과 걷기 전진으로 합친 '시장 보정' 확률을 따로 채점한다.
- **등급**(잠금 `stockpat/rules.json`): 통과 = 검증 날 수 ≥ 기준 · BSS > 0 · 날짜 묶음 부트스트랩 95% 하한 > 0 · 정확도 > 기준선 · 앞·뒤 절반 모두 BSS > 0. 60거래일은 관찰까지만.
- **장부**: `stockpat-data` 가지 `ledger/pred.csv` — 저녁 확정(eve)·아침 보정(am)을 그 시각 값 그대로 얼린다(같은 종류·기준일·종목·지평은 다시 쓰지 않음). 장중 실시간 추정은 `rt/날짜.csv` 에 따로 기록·채점.
- **원자료 칸·단위**: `stockpat-data` 가지 README. 받지 못한 값은 비우고 화면에 '확인 불가'. 코스닥 공매도 잔고는 아직 수집하지 않아 대차 잔고로 대신 본다.
- **직접 추가**: `stockpat/watch.json` — Claude 에게 "종목 패턴에 ○○ 추가/빼기"라고 하면 고친다(웹판의 '내 종목에 추가'는 그 기기에서만 고정).
- **시험**: `python stockpat/analyze.py --sd <stockpat-data 사본> --mode analyze --out /tmp/x`(장부에 쓰지 않음). 수집 시험은 Actions → stockpat → mode=sample, codes=종목들.

## 미국 23시간 거래(2026-12-08 추가)

- **무엇이 바뀌었나**: 2026-12-07(한국 시각)부터 미국 거래소가 야간 세션(뉴욕 21:00~04:00 = 한국 11:00~18:00, 서머타임 10:00~17:00)을 열어 미국 주식·ETF 가 평일 하루 23시간 거래된다. 공식 시가·종가, S&P500·나스닥100·VIX, 옵션, 지수 선물 시간은 그대로라 기존 수집·계산 시각은 고칠 것이 없었고, 새로 생긴 것은 "한국 낮의 미국 주식 시세"다.
- **수집**: 워크플로 `usx`(`usx/collect.py`)가 한국투자 해외 시세로 12종목 1분봉과 주간거래(대체거래소) 5분봉을 받아 `us-bars` 가지에 쌓고, 날짜별 요약 `usx/data/sessions.csv` 와 웹판 자료 `docs/fo/data/usx.json` 을 올린다. 화~금 07:27(정규장 종가 + 애프터마켓 지금까지) · 평일 15:49(야간 세션 13:00·14:50·15:30 시점) · 평일 18:07(야간 세션 끝) · 토 10:12(금요일 마감). 한국 장중에는 돌지 않는다(한국투자 조회 한도를 실시간 수집과 나눠 쓰지 않으려는 것).
- **세션 시간표**: `usx/sessions.py` 한 곳 — 거래일·휴장일·조기 마감일·서머타임. 휴장일 목록은 다른 여섯 파일에도 있어 `python usx/sessions.py --check` 로 서로 같은지 본다(워크플로가 실행 때마다 확인).
- **한국투자 분봉의 버릇**: 뉴욕 자정 전(한국 10:00~13:59)의 봉은 다음 날 같은 시각의 체결과 섞인다. 그래서 그 구간은 그날 안에 받은 것만 쓰고, 늦게 받은 것은 버린다(빈칸). 자세한 것은 `usx/README.md`.
- **쓰는 곳**: 선물옵션 웹판 12절, 통합 결론의 관찰 자료 `us_day`(표본이 찰 때까지 가중 0).
- **2026-12-09 추가(업그레이드 요청 U-1208-7, 사용자 승인 "U-1208-7 모든 대시보드 승인")**
  - ① 실시간 중계: 워크플로 `usx-rt`(`usx/rt.py`, 평일 07:58·11:59·15:59 출발, 08:00~20:10)가 QQQ·SOXX·NVDA·MU 의 가장 새 1분봉을 10초마다 받아(약 2.5초 간격으로 한 종목씩, 초당 0.4건) 실시간 중계 채널 `usx` 로 보낸다. 웹판 통합 결론·장중 도달 확률·테마 강세·AI 경고판이 `docs/usxlive.js` 로 '미국 낮 시세(참고)' 한 줄을 그린다. 확률·점수 계산에는 쓰지 않는다. 돈의 흐름 실시간(`money/rt.py`)은 건드리지 않고 따로 뗐다.
  - ② 테마 강세: 반도체 묶음(반도체·HBM·CXL 이름이 든 테마, 코스피 전기·전자) 줄 옆에 미국 반도체(SOXX·NVDA·MU) 등락(참고).
  - ③ 급변 알림: 한국 정규장 + 미국 야간 세션(열린 뒤 15분부터)에 QQQ 가 앞 정규장 종가 대비 ±1.5% 를 넘은 채 2분 넘게(1분봉 셋 이상) 이어지면 `alerts/usx.txt` → 워크플로 `usx-alert` 가 카카오톡 한 통(방향마다 하루 한 번, 60분 넘게 늦은 알림은 보내지 않음). 기록 `usx/data/alerts.csv`.
  - 토막 기록 `usx/data/rt_log.csv`(토막마다 조회·한도 초과 수 — 다른 수집기에 부담이 늘었는지 보는 근거)·`usx/data/rt_last.json`(중계에 못 붙는 화면용 마지막 값).

## 한 번만 할 일

1. **GitHub 저장소 만들기** — 이 폴더 전체를 올린다(Public 추천: Claude 예약 작업이 비밀번호 없이 clone 한다. Private 으로 두려면 claude.ai 설정에서 GitHub 를 연결해야 한다).
2. **카카오톡 토큰** — PC 에서 `python kakao_auth.py` 한 번 실행(설명은 그 파일 맨 위). 나오는 두 값을 저장소 **Settings → Secrets and variables → Actions → New repository secret** 에 넣는다.
   - `KAKAO_REST_KEY`, `KAKAO_REFRESH_TOKEN` (Client Secret 을 켰다면 `KAKAO_CLIENT_SECRET` 도)
3. (선택) **KRX Open API 키** — `KRX_API_KEY` 비밀값. 있으면 VKOSPI 시가·고가·저가가 다음 날 아침 값으로 채워진다(없으면 종가만 공개 저장소에서).
4. (선택) KRX 정보데이터시스템 로그인 — `KRX_ID`, `KRX_PW`. 익명 조회가 막힐 때만.
5. **Actions 켜기** — 저장소 Actions 탭에서 "I understand… enable" 을 누른다. Settings → Actions → General → Workflow permissions 가 **Read and write** 인지 확인(commit/push 에 필요).
6. 첫 실행은 Actions 탭 → `dashboard-update` → **Run workflow**(tag 1840) 로 손으로 한 번 돌려 본다. `report/latest.md` 가 생기고 카카오톡이 오면 끝.
7. 저장소 주소(`https://github.com/<계정>/<저장소>.git`)를 Claude 대화에 알려 준다 → 대시보드 쪽 state/pipeline 에 적어 예약 작업이 돌기 시작한다.

## 날마다 자동으로 되는 것

| 시각(KST) | 무엇 | 비고 |
|---|---|---|
| 08:23 (09:23·10:23) | **아침 확정** — VKOSPI(08:10~15 공개)·전 거래일 확정치 | 카카오톡 구분 이름 「아침 확정·VKOSPI 반영 08:31」 |
| 15:43 (16:43·17:43) | **잠정** — 코스피·코스피200·ETF 시세(정규장 종가), 투자자별 **잠정치**(다음 금융, 원천 KRX — 정규장만), 금투협 전일분, VKOSPI 당일 종가(KRX 화면 탐색, 실패하면 다음 날), 미국 VIX | 카카오톡 「잠정 15:37(투자자별 정규장만)」 |
| 20:23 (21:23·22:23) | **확정** — KRX 투자자별 **확정치**(잠정치 교체, 바뀐 칸은 엑셀 값_교체_기록), 애프터마켓(20:00 마감)·NXT 20:05 스냅샷, ETF 투자자별·상장좌수, 야간선물(전날 저녁장) | 카카오톡 「확정 20:37(KRX 애프터마켓 포함)」 + 잠정 대비 변경 |
| 08:55·15:55·20:55 | Claude 예약 작업이 `out/manifest.json` 을 보고 바뀐 파일만 대시보드에 올림 | 휴대폰 푸시 |

시각은 `.github/workflows/update.yml`(이름 `dashboard-update`)의 예약이다. 구분마다 1시간 간격으로 세 번(1~3차) 시도한다 — 괄호 안이 2·3차로, 늦거나 빠진 실행을 다음 시간에 보충한다. 재시도는 자료만 갱신하고 카카오톡은 그 구분에서 처음 자료가 들어온 한 번만 보낸다(`run_pipeline.py --attempt`).

휴장일·자료 미공표일은 확정 구분의 마지막(3차) 실행에서 "오늘 자료 없음" 한 줄만 온다.

- 투자자별(KRX 파일을 못 받아 공개 수집 저장소 값을 쓴 날): 다음 금융 값은 15:40 → 18시 → **다음 날 아침** 세 번 바뀌고, 다음 날 아침 값이 KRX 확정치와 같다(2026-10-20~26 KRX 파일과 5일 모두 일치, 18시 값은 최대 ±400억 차이). 그래서 다음 날 잠정(15:43) 실행이 자동으로 바꿔 넣고 「값_교체_기록」에 남긴다.
- 금투협(예탁금·미수 반대매매·신용)은 다음 영업일 15시 무렵 공표 → 그날 잠정(15:43) 실행에 들어온다. VKOSPI·등락 종목 수는 다음 날 08시, 외국인 보유 비중은 다음 날 10시 무렵.

## 자료 점검(2026-11-15 추가)

매 실행 끝에 `health_check.py` 가 자료 상태를 점검한다. 결과는 알림의 「자료:」 줄, 대시보드 「자료 상태」 칸(기준일 줄 아래), `report/latest.md` 의 「자료 점검」 절에 나온다.

- 자료마다 지금쯤 와 있어야 할 날짜까지 왔는지(코스피·투자자별·VKOSPI·금투협·미국 VIX·야간선물·환율·미국 금리·선물·ETF·애프터마켓)
- 수집 항목별 실패(`data/collect/…/status.json`), 출처 간 대조(코스피 종가 ↔ 네이버·다음, VIX ↔ CBOE 공식 파일·야후·네이버, 야간선물 KRX ↔ 차트로그, VKOSPI 화면 ↔ Open API, 투자자별 KRX ↔ 다음)
- 값 범위·같은 값 되풀이, 확정 뒤 값 변경, 이미 알린 신호의 취소
- 웹판 「9. 결론」 수기 카드가 멈췄는지(`docs/page.html` 의 「아래 네 카드는 M/D 장 마감」 기준일이 마지막 종가보다 2거래일 넘게 이르면 주의). 화면에서도 같은 기준으로 빨간 줄을 보이고 오래된 카드를 접는다(`docs/relief.js` fillStale)
- 상태: 정상 / 참고 / 주의 / 정정 / 오류. 새로 생긴 문제와 풀린 문제만 카카오톡 둘째 통으로 자세히 온다.

예약이 밀려 늦게 시작한 옛 구분 실행은 건너뛴다(`run_pipeline.py --force` 로 억지 실행). 판정은 달력 날짜가 아니라 장 날짜 기준이다(자정을 넘겨 끝난 확정 실행은 전날 장의 것).
한 단계가 멈추거나 실패해도 실행은 끝까지 가고, 그 오류는 `out/manifest.json` 의 `errors`·`data_line` 과 알림에 적힌다(자료 점검 뒤 단계의 오류는 「… · 실행 오류 n건」으로 덧붙는다).
Claude 예약 작업(게시)의 알림 「자료:」 줄은 `out/manifest.json` 의 `data_line` 을 그대로 쓴다. 자세한 경위는 `변경내역_2026-11-15_자료점검.txt`.

## 폴더

- `data/통합_원자료.xlsx` — 원자료 통합본(시트마다 원본 파일·출처 열, 원본파일_목록·값_교체_기록 시트). 자동 갱신이 여기에 쌓인다.
- `data/collect/dashboard_YYYYMMDD_<tag>/` — 그날 수집한 CSV(최근 6회 보관). `README.txt` 에 성공/실패 항목.
- `out/` — 대시보드 자료 CSV 25개 + `manifest.json`(sha256·마지막 날짜) + `checks.txt`
- `report/latest.md|json`, `report/kakao.txt`, `report/history/` — 보고문(큰 흐름 '12개 해 합의' = 그해 1위 12줄의 상승·하락 비율과 전 거래일·5거래일 전 대비 변화 포함. 하루 2줄 이상 바뀌거나 다수 쪽이 바뀐 날은 카카오톡 한 통 더)
- `state/kakao_token.json` — 연장된 카카오 refresh 토큰(REST 키로 암호화)
- `pkg/` — 계산 코드(`reproduce.py`, `quant.py`, `champ.py` = 큰 흐름 '그해 1위 조합' 탐색: 확정된 해는 `pkg/datasets/trend_champ_rules.csv`·`out/trend_champ_rules.csv`의 조합을 다시 쓰고 올해만 매번 다시 찾음, 약 15초)와 고정 자료

## 손으로 돌릴 때

```
pip install -r requirements.txt
python run_pipeline.py --tag 1840            # 전체(구분: 0831 아침 확정 · 1540 잠정 · 1840 확정)
python run_pipeline.py --tag 1840 --no-kakao # 카카오톡 없이
python dashboard_collect.py --days 10 --allow-today --tag 1540   # 수집만
```

## 자주 생기는 일

- **카카오톡이 안 옴**: Actions 로그의 "7 카카오톡" 줄. `토큰 갱신 실패` 면 두 달 넘게 안 쓴 것 → `kakao_auth.py` 다시 실행해 비밀값 교체.
- **KRX 수집 실패(pykrx)**: GitHub 러너(미국) IP 가 막힌 경우. `data/collect/.../README.txt` 의 실패 목록 확인. 공개 저장소 값으로 대부분 채워지고, 없는 칸은 비워 둔다(추정으로 채우지 않음).
- **GitHub 예약 실행이 늦음**: 이 저장소에서는 GitHub 예약이 몇 시간씩 늦거나 빠진 적이 있다. 그래서 위 「정해진 시각 장치 두 개」가 정해진 시각에 워크플로를 부르고, 대시보드 갱신은 구분마다 세 번 시도한다. 감시(`watchdog`)가 실패·자료 멈춤을 카카오톡으로 알린다.

투자 권유 아님.

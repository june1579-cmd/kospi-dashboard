# 미국·한국 선물옵션 대시보드 (fo)

수집·계산·게시가 전부 이 저장소 안에서 돕니다. Claude 대화나 내 컴퓨터가 없어도 갱신됩니다.

- **웹판**: https://june1579-cmd.github.io/kospi-dashboard/fo/ (`docs/fo/` — 열 때마다 저장소의 최신 자료를 읽음)
- **자동 실행**: 워크플로 `fo-dashboard` — 화~토 06:37(뉴욕 마감·CFTC 공표 뒤 — 2026-11-24 07:47 에서 당김), 화~토 10:47(Cboe 풋/콜 날짜별 파일 다시 받기, KRX 로그인 없음 — 2026-11-24 추가), 월~금 19:17(KRX 확정치 뒤) KST, 그리고 코스피 대시보드 갱신(dashboard-update)이 성공할 때마다 바로 한 번(KRX 로그인 없음, 2026-11-24 추가)
- **손으로 돌리기**: Actions 탭 → `fo-dashboard` → **Run workflow** (`krx` 를 `false` 로 두면 KRX 로그인 없이 계산만 다시 함). 웹판 위쪽 [지금 다시 계산] 단추가 이 화면으로 갑니다.
- **claude.ai 판**: 「미국 한국 선물 옵션」 — Claude 예약 작업 '선물옵션 대시보드 갱신'이 월~토 07:38·20:38(한국 시각)에 `docs/fo/data` 의 파일 6개(`tables.json` 과 CSV 5개)를 그대로 올립니다(2026-12-24 사용자 승인 U-1224-9). 계산은 하지 않고, 같은 계산이 이미 올라가 있으면 바로 끝납니다. 저장된 값이라 그 사이의 새 계산과 10~12절은 웹판에만 있습니다.

## 흐름

| 단계 | 파일 | 하는 일 | 결과 |
|---|---|---|---|
| 1. 로그인 없이 받기(`krx` 작업 앞부분, 19:17) | `fo/collect_open.py kis open` (main) | 한국투자: 코스피200·코스피 지수(시·고·저·종), 선물 근월물 그날 임시 줄, 프로그램 매매 금액 / KRX 공개 API(인증키): 전날까지 옵션 행사가별·근월물 확정값 — KRX 로그인 자료와 칸마다 같음(2026-12-07 시험 4) | deriv-research 가지 `deriv/data/` (같은 파일·같은 칸) |
| 1'. 아침 확정값(`open` 작업, 06:37·09:17·10:47) | `fo/collect_open.py open` (main) | KRX 공개 API — D일 옵션 행사가별·선물 근월물은 D+1 아침에 열림. 받을 날이 없으면 몇 초 만에 끝남 | 위와 같음 |
| 2. KRX 이어받기(`krx` 작업 뒷부분, KRX 로그인) | `deriv/collect.py full inv basis iv pcr chainx chainwt chainwm` (deriv-research 가지) | 선물 투자자별 순매수 금액·베이시스·대표 내재변동성·KRX 공표 풋/콜 + 옵션 행사가별(그날 저녁 잠정 — 다음 날 아침 공개 API 확정값으로 바뀜). 이어받기로 몇 분, 대시보드 수집 시간대에 쉬는 동안 KRX 줄을 양보(U-1201-1 ①) | 위와 같음 |
| 0. 옵션 행사가별 한국투자 임시값(`opt-live` 워크플로) | `fo/opt_live.py` (main) | 장중 08:55~15:47 종목별 현재가를 계속 돌아 실시간 중계(채널 opt) → 웹판 '장중 실시간(임시)' 칸, 16:20 장 마감 뒤 전체 한 바퀴 → fo-dashboard 계산이 그날 행사가별로 씀. 미결제는 KRX 와 같고 거래량은 협의대량이 빠질 수 있는 임시값. 초당 3건 안쪽 | `opt-live` 가지(한 커밋짜리) `live/today.csv.gz` · `final/날짜.csv.gz` |
| 2. 미국 공개 자료 | `fo/collect_us.py` | CFTC(ES·NQ 주체별), Cboe 풋/콜·미결제, VIX 기간구조(야후 먼저 · Cboe 예비, 2026-11-24), 야후 일봉(야후가 잠시 빼고 준 최근 10일의 미국 현물 종목은 앞서 받은 값을 지키고 `status.json` 의 `px.kept` 에 적음, 2026-12-28 U-1228-8) — 키 불필요 | `fo/data/*.csv`, `status.json` |
| 3. 지표·확률 계산 | `fo/build.py`, `fo/model.py` | 일별 지표, 만기·롤오버·미국→한국 표, 방향 확률(걷기 전진 검증) | `docs/fo/data/` 파일 6개 |
| 4. 웹판 | `docs/fo/index.html`, `app.js`, `style.css` | 파일 6개를 읽어 그리기만 함(숫자를 만들지 않음) | GitHub Pages |

## 규칙

- 원자료를 추정으로 채우지 않습니다. 받지 못한 값은 빈칸으로 두고 웹판 「확인하지 못한 값」에 적습니다.
- 방향 확률은 검증(앞 60% 학습 / 20% 검증 / 20% 보류)을 통과한 칸에서만 모형 값을 쓰고, 나머지는 과거 상승 비율(기준선)을 적습니다.
- 같은 입력이면 같은 결과가 나오게 시드(20261122)·라이브러리 버전·스레드 수를 고정했습니다.
- 비밀값은 KRX 로그인(`KRX_ID`·`KRX_PW`), KRX 공개 API 인증키(`KRX_API_KEY`), 한국투자 조회 키(`KIS_REAL_APP_KEY`·`KIS_REAL_APP_SECRET`, 토큰은 보관함 reach/kis_vault.py)를 쓰며 모두 저장소 Secrets 에 있는 것을 그대로 씁니다.
- 색: 상승 = 빨강, 하락 = 파랑. 투자 권유 아님.

## 고치는 법

- 화면 문구·그래프: `docs/fo/index.html`, `docs/fo/app.js` 를 GitHub 에서 바로 고치면 Pages 에 반영됩니다.
- 지표·모형: `fo/build.py`, `fo/model.py` 를 고친 뒤 Run workflow.
- claude.ai 판의 화면 글·그리기는 그 판 안의 `files/index.html`·`files/app.js`·`files/style.css` 문서입니다(웹판과 따로 — 글을 고치면 둘 다). `tables.json` 의 표를 없애거나 CSV 꼴을 바꾸면 그쪽도 함께 고칩니다 — 표가 없어지거나 파일이 비면 예약 작업이 '멈춤'으로 끝나고 올리지 않습니다.
- 실행 시각: `.github/workflows/fo-dashboard.yml` 의 `cron`.

## 10절(옵션 구조 · 갭 분해 · 연구소 기준 검증) — 2026-11-23 추가

- claude.ai 미국·한국 대시보드에 있던 기능을 웹판으로 옮겼습니다. 자료는 `deriv-research` 가지의 `deriv/us/out/dash.json` 이고, 기본 가지의 워크플로 `usk`(화~토 07:17, 월~금 19:27 KST)가 계산합니다.
- 화면 코드는 `docs/fo/usk.js` 한 파일입니다(그리기만 함). 실패·멈춤은 `watchdog` 이 한 시간마다 보고 다시 돌립니다.

## 11절(미국 옵션 아침 추정 · 공개 시각) — 2026-11-24 추가

- 화~토 07:40 KST 카카오톡으로 직전 장 마감 뒤 SPY·QQQ 콜벽·풋벽 추정, 전날 확정치와 비교, 최근 흐름, 어제 추정의 정확도를 보낸다. 실패하면 실패 알림을 보낸다.
- 워크플로 `us-walls`(계산·발송), `pub-watch`(공개 시각 측정, 끝나면 스스로 꺼짐). 화면 코드 `docs/fo/uswalls.js`. 자세한 것은 `uswalls/README.md`.

# 삼성전자 분석창 (2026-12-24~)

사용자 요청(2026-12-24) "삼성전자 분석창 제작 — 틱·분·일·월·년 그래프, 거래량, 투자자별, 선물, 공매도, 세력, 모든 것을 표와 그래프로, 기간별 딥 리서치가 가능한 정보 수집,
분·시간대 통합 거래량·투자자별 거래량·선물 분리(예 14:31~15:31), 실시간 자료 수집·분석".
사용자 선택: **삼성전자 전용(코드 고정)** · 실시간은 **기존 관심 100칸 중계 재사용(새 등록 0건)** · 분·시간대 투자자별은 **창구 추정 + 가집계 차분 + 마감 확정치 보정을 전부 겹쳐 표시** ·
주식선물 전 월물+투자자별 · 코스피200 선물 주간·야간 비교 · 세력 확장(외국계 창구·프로그램·대량 체결) · 딥 리서치 보조(DART 공시·실적·지분율·신용대차·뉴스) ·
일봉 전체 · 분봉 PC+한국투자 · **틱 전부 보존(월별 폴더 parquet → Hugging Face)**.

웹판: `docs/samsung/` (메뉴 '종목' 줄 '삼성전자'). 자료 가지: `samsung-data`. 틱 보관소: Hugging Face `TJSTOCKS/samsung-ticks`(비공개) + 릴리스 `samsung-rec-YYYY-MM`.

## 흐름

```
관심 100칸 실시간(watch-rt, watch/rt.py) ──고리 samsung/hook.py──► 중계 ch=samsung (m1 1분봉 · fx 선물 1분봉 · iv 투자자별 스냅샷 · sf 세력 지금 값 · st 상태 · _t 새 틱)
         │  ★ 종목 통합 호가·체결 원문 → 릴리스 rtrec-YYYY-MM (un_*.csv.gz)        │  투자자별 조회 원문 → 릴리스 rtrec-YYYY-MM (inv_*.csv.gz, 고리가 적음)
         │  선물 원문 → 릴리스 futrec-YYYY-MM (fx_*.csv.gz)                        ▼
         └──► samsung-intraday(watch-rt 끝날 때마다 + 12:15·16:15·20:35 예비) ──► samsung/intraday.py ──► samsung-data d/날짜.json.gz · t/날짜.json.gz · days.json
                                                                                                └──► parquet(틱·호가·선물·투자자별) → Hugging Face · 릴리스 samsung-rec
samsung-daily(평일 21:17 · 화~토 06:57) ──► samsung/daily.py ──► samsung-data daily/*.csv · daily.json.gz · docs/samsung/data/summary.json
```

- **고리(`hook.py`)**: 관심 100칸 수집기가 이미 받는 005930 통합 체결·호가, 주식선물(A11…)·코스피200 선물(주간 H0IFCNT0·야간 H0MFCNT0) 체결, 회원사·프로그램·가집계·확정 조회 원문을 함께 쓴다.
  한국투자 호출·웹소켓 등록을 한 건도 늘리지 않고(lead/hook.py·stockpat/hook.py 와 같은 생각), 모든 함수가 예외를 삼키며 중계·파일은 따로 실에서만 다룬다 → 관심 100칸은 영향을 받지 않는다.
  새 토막은 중계의 마지막 m1·fx·iv 를 이어받고 겹치는 틱은 누적 거래량으로 거른다. `--out/inv/inv_날짜_작업.csv` 는 watch-rt 저장 단계가 gzip 해 릴리스 rtrec 에 붙인다.
- **하루치 처리(`intraday.py`)**: 겹치는 토막을 누적 거래량으로 걸러 체결·호가를 잇고, 1분봉(08:00~20:00 — 시·고·저·종·거래량·매수 체결·매도 체결·거래대금·건수)과
  **세력**(관심 100칸 입출강도 판 `watch/rt.py XRBoard ← xray/analyze.py Stock` 을 그대로 다시 돌림 — 세력 기준은 중계 `/xs` 의 005930 설정, 기본 주문 1,000주·10호가)의 분별 매수힘·매도힘·건수·입출강도·체결강도,
  매물대(값별 거래량·매수·매도·세력 주문 체결), 큰 체결 100, 투자자별 스냅샷, **분 단위 투자자별 안분(추정)**, 선물 1분봉(주식선물 월물별·코스피200 주간·야간), 틱 전부를 만든다.
- **분 단위 투자자별 안분**: 거래소는 분 단위 투자자별을 주지 않는다. 외국계 창구(회원사 스냅샷, 약 90초)·외국인/기관 가집계(09:30·10:00·11:20·13:20·14:30)·종목 프로그램(시간대 표)의
  **누적값 차분을 그 사이 분의 거래량 비중으로 나눈 추정값**이고, 마감 확정치(FHKST01010900)가 오면 가집계 끝 구간을 확정치로 잇고 보정 배율(확정 ÷ 추정 합)을 함께 적는다. 화면에는 실측·추정·확정을 색으로 가른다.
- **일별(`daily.py`)**: 일봉은 **KRX 공식(한국투자 J, 수정주가, 1987-11-25~)** 을 으뜸으로 두고 한국투자가 주지 않는 옛날만 네이버(수정주가, 액면분할 전 거래량 ×50) — 네이버 일봉은 2026-12 기준 종가가 KRX 공식과 다름(마지막 체결가 기준으로 보임).
  넥스트레이드 개장 뒤는 통합(UN)·넥스트레이드(NX) 종가·거래량도 함께. 투자자 12구분·공매도 거래·대차·신용·프로그램·실적은 한국투자, 공매도 잔고는 저장소 공매도 파일(KRX), 외국인 보유율·뉴스는 네이버 공개 API,
  주식선물 월물별 일별은 KRX 공개 API(`drv/eqsfu_stk_bydd_trd`, 인증키 — 이용 승인이 있어야 줄이 옴), 코스피200 선물 주간·야간·투자자별은 vp-data 가지 복사, 공시는 OpenDART(`DART_API_KEY`).

## 받는 규칙(기존과 같음)
값은 받은 그대로만 센다(추정으로 채우지 않음 — 안분 값은 '추정'으로 따로 표기). 받지 못한 값은 비운다('확인 불가'). 주문 없음. KRX·금투협 로그인 없음(krx-lock 줄에 서지 않음). 카카오톡 없음.
비밀값(한국투자·KRX 공개 API·DART·Hugging Face 토큰)은 GitHub Secrets 에서만 읽고 찍지 않는다. 투자 권유 아님.

## 파일
- `hook.py` 고리 · `intraday.py` 하루치 처리 · `fetch_rel.py` 릴리스에서 그날 기록 받기 · `daily.py` 일별 수집·화면용 묶음
- `docs/samsung/index.html` 웹판 · `docs/samsung/data/summary.json` 작은 요약(main) · 큰 자료는 `samsung-data` 가지(raw.githubusercontent)
- 워크플로 `samsung-daily` · `samsung-intraday`(둘 다 concurrency 줄 `samsung-data` — 자료 가지를 동시에 쓰지 않음, 가지는 한 커밋으로 덮어씀)

## 손으로 돌릴 때
- 과거 뒤로 채우기: Actions → samsung-daily → backfill=yes (short_history=yes 면 공매도 잔고 2016~2025 도) · samsung-intraday → dates=2026-12-14..2026-12-23
- 세력 기준을 바꿔 다시 돌리기: samsung-intraday → th=q:1000:10 (q 주식 수 · w 원 · p 평균 거래대금 %) : 호가 단계
- Hugging Face 올리기는 저장소 비밀값 `HF_TOKEN`(write) 이 있어야 켜진다. 없으면 릴리스 samsung-rec 에만 올린다.

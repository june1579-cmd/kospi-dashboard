# 수리 기록

수리 에이전트(REPAIR_AGENT.md)가 일한 회차를 최신순으로 적습니다.

## 2026-12-29 17:55 KST · evolve:shape-all(reach/out/intra_table.csv 자릿수) — 거짓 경보, 코드 수정 없음

- **열린 요청 1건**: `evolve:shape-all|자릿수|reach/out/intra_table.csv`(17:11 — `_chk_lo` 끝 값이 앞 40줄 가운데 값의 38배).
- 먼저 본 것: `ops/evolve/lessons.json` — 같은 까닭 없음.
- **원인**: `_chk_lo` 는 자료가 아니라 점검 칸 — KODEX200 1분봉 저가를 지수로 바꾼 값이 지수 저가와 얼마나 다른지(%)를 적음(`reach/intra.py`). 보통 0 근처(앞 40줄 가운데 값 0.0074%)라 -0.28%p 가 38배로 보임.
  - 12/29 는 KODEX200 09:00 시가가 79,920원(지수로 788.66)으로 지수 시가 792.01 보다 낮게 찍혀 그날 ETF 저가가 됨. 09:01 부터는 지수와 0.1% 안.
  - 지수 저가 790.88 은 `data/idx_ohlc.csv` · 15:40 수집 코스피200 일별 · 실시간 기록(`intraday-flow`, 10:04:40)이 모두 같음 → 자료 빠짐·멈춤·옛 값 아님.
  - 전에도 있던 모양: 6/1(-0.43) · 6/18(-0.28)이 같은 09:00 시가 때문. 433일 가운데 0.28%p 를 넘은 날은 12일.
- 맞음·거짓: **거짓**.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ops/evolve/feedback.json` | 없음 | 거짓 한 줄(id 그대로) → 진화 장치가 이 파일의 '자릿수'만 28일 쉬게 함(52485493536) |
| `reach/intra.py` · `reach/out/intra_table.csv` · 기준 숫자(자릿수 5배) | 그대로 | 수정 없음(고장 아님) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 | 열림 | 닫힘 — ops-sync 손 실행 52485708589 |

- **확인**: `found.json` 의 `items` 0건 · `state/repair_request.json` 의 `open` 빈 목록(17:55).
- **알아 두실 것**: 28일 동안은 이 파일의 다른 칸이 정말로 자릿수가 틀려도 진화 장치가 '자릿수'로는 알리지 않음(빈칸 · 멈춤 · 칸 사라짐 등은 그대로 봄).
- **보기만 한 것(요청 밖, 고치지 않음)**: 이 09:00 시가가 새 판 학습 표의 12/29 줄 10:00 까지 저가(`1000_S_lo` -0.56%)에도 들어감 — 실시간 기록의 10:00 전 저가 791.05 로 재면 약 -0.26%. 433줄 가운데 한 줄이고 ETF 로 지수를 어림하는 방법의 한계라 손대지 않음.
- 배운 점 · 사건 · 규칙 후보는 더하지 않음(고장이 아님).

## 2026-12-29 15:59 KST · run:paper-live · evolve:shape-all(lead/last.json) — 둘 다 거짓 경보, 감시의 시간 초과 판정 고침

- **열린 요청 2건**: `run:paper-live`(15:24) · `evolve:shape-all|빈 목록|docs/lead/data/last.json`(15:40).
- 먼저 본 것: `ops/evolve/lessons.json` — 첫째는 L-01(같은 판정을 쓰는 곳이 여럿이면 함께 고친다)과 같은 까닭. 둘째는 같은 까닭 없음.

### run:paper-live · 모의투자 연구소 오늘 선물 실시간 "시간 제한에 걸려 끊김"
- **원인**: 시간 초과가 아님(작업 제한 250분, 실제 119분). 10:49 에 새 코드로 새 실행(52428194158)을 띄운 뒤 10:52 에 앞 실행 52412052512 를 손으로 취소한 것 — 작업 주석 "The run was canceled by @june1579-cmd". 새 실행은 12:10 까지, 오후 토막 52437847221 은 15:50 까지 돌아 둘 다 성공(전송이 멈춘 구간은 확인하지 않음).
- 감시(`watchdog.py` `timed_out`)가 **30분 넘게 돌다 취소된 실행을 모두 시간 초과로** 보고 있었음(12/06 U-1206-7). `ops/audit.py` 는 12/20(U-1220-5)에 작업 주석으로 가리게 고쳤지만 감시 쪽은 남아 있었음. 12/26 뒤 만들어진 실행 가운데 30분 넘게 돌다 취소된 6건에서 취소된 작업이 있는 5건은 모두 사람·다음 토막이 취소한 것이고 시간 초과는 0건.
- 커밋 38091668.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watchdog.py` 시간 초과 판정 | 취소 + 30분 이상 → 시간 초과 | 취소 + 30분 이상 + 작업 주석에 'exceeded the maximum execution time' → 시간 초과. 주석을 못 읽거나 비어 있으면 전처럼 시간 초과로 봄 |
| `.github/workflows/watchdog.yml` 권한 | contents·actions | + `checks: read`(주석 읽기만 — `ops-audit.yml` 과 같음) |
| `ops/test_watchdog.py` | 통과 118 | 통과 123 · 실패 0(N1~N5 더함) |
| 30분 · 36시간 기준, 감시 항목 · 알림 글 꼴 · 예약 | 그대로 | 수정 없음 |
| `paper-live.yml` · `paper/` | 그대로 | 수정 없음(고장 아님) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 | 열림 | 닫힘 — 감시 손 실행 52468130198 |

- **확인**: 시험 통과 123·실패 0. 실제 실행으로 이 세션에서 견줌 — 52412052512(사람 취소) 아님 · 52452922658(봇 취소) 아님 · 51851713215(12/26 진짜 60분 초과) 맞음. 감시 손 실행 성공: 항목 90개 · 열린 문제 0개 · 확인 불가 0개.
- **아직 못 본 것**: 요청이 닫힌 것은 오후 토막이 성공해서이기도 함. 감시 워크플로 안에서 새 판정이 실제로 쓰이는 모습은 다음에 긴 취소가 생길 때 로그로 확인(「작업 주석 읽기 실패」가 보이면 권한 문제).
- 같은 꼴 찾기: `cancelled`·`timed_out`·`30 * 60` 과 `시간 초과`·`시간 제한에` 로 두 번 찾음 — 취소를 시간만으로 시간 초과로 보는 곳은 감시 한 곳뿐.

### evolve:shape-all · docs/lead/data/last.json 빈 목록 tick.rank
- 맞음·거짓: **거짓**. 오늘 순위는 조건(최근 약 60분 상관 0.2 이상 · 절반 넘게 움직임)을 맞춘 종목이 20개가 안 되면 일부러 비움(`lead/rt.py` `rank`). `lead-data` 가지의 12/29 원자료로 다시 계산하니 15:28:57 까지 24종목, 마지막 15:29:37 에 16종목. 수집은 정상(받은 값 293번 · 지수 3,629번)이고 화면은 그 칸을 숨김. 12/17 은 20종목, 12/21 은 21종목으로 아슬했음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ops/evolve/feedback.json` | 없음 | 거짓 한 줄(id 그대로) → 진화 장치가 이 자료의 '빈 목록'만 28일 쉬게 함(52468130603) |
| `lead/rt.py` · 하한 20종목 | 그대로 | 수정 없음(고장 아님) |
| 수리 요청 | 열림 | 닫힘 — ops-sync 손 실행 52468679619 |

- 배운 점 L-01 `helped` 1 → 2 · 사건 한 줄(감시 거짓 요청, 15:24 → 15:55, 0.5시간). 규칙 후보는 더하지 않음(값으로 볼 고장이 아니라 감시 판정).
- **알아 두실 것**: 28일 동안은 `last.json` 의 목록이 정말로 비어도 진화 장치가 '빈 목록'으로는 알리지 않음(깨짐 · 멈춤 · 칸 사라짐은 그대로 봄).

## 2026-12-29 10:06 KST · upgrade:U-1229-1 · 감시·수리·업그레이드(장중 도달 확률 06:50판 감시)

- **열린 요청 1건**: 업그레이드 U-1229-1(위험 낮음, 08:59 올림). 고장 요청 없음.
- **문제**: 12/28 은 06:50판이 만들어지지 않은 것을 감시가 11:38 에야 찾음(06:33 → 4시간 48분 뒤). `stale:reach` 가 `trading_am`(거래일 11:30 뒤) 규칙이라 장 전에는 열리지 않았고, 장이 열린 뒤에는 장 전 예측 기록을 덮게 돼 그날 판을 끝내 다시 만들지 못함.
- **한 일**: `do` 그대로 — 새 규칙 꼴 `trading_by`(거래일이고 지금이 by 뒤인데 마지막 커밋 날짜가 오늘보다 앞이면 멈춤), `stale:reach` 한 줄만 by='07:30'. 늦은 개장일(2027-01-04, `short_sessions`)은 `reach.yml` 06:50판 예약(06:32 월~금)·`live.py --pre` 가 개장 시각을 보지 않고 그대로 돌아 판을 만들므로 뺄 날 없음.
- 커밋 fdc314d.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watchdog.py` 규칙 꼴 | age · trading_am · weekday_pm · us_am · us_pm | + `trading_by`(check_fresh 에 elif 한 줄, FRESH 위 설명 주석 한 줄) |
| `watchdog.py` `stale:reach` | rule='trading_am' — 거래일 11:30 뒤(감시 11:37)에야 봄 | rule='trading_by', by='07:30' — 감시 07:37 에 봄(label·repair=True 그대로) |
| `stale:kospi` · `stale:reach-am` | trading_am | 그대로(`do` 의 '하지 말 것') |
| `ops/test_watchdog.py` | 통과 81 | 통과 87 · 실패 0 — K0(규칙 줄 확인 둘) + K1 12/28 07:37·마지막 12/25 08:21 → 멈춤 · K2 12/29 07:37·마지막 06:32 → 정상 · K3 12/29 07:29 → 정상 · K4 12/31(휴장) 07:37 → 정상. 옛 경우 결과 그대로 |
| 알림 글 꼴 · 카카오톡 종류 줄 · 수리 요청 꼴 · 감시 예약(매시 37분) · `reach.yml` | 그대로 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(감시 코드만) |
| `ops/upgrade_queue.json` U-1229-1 | open | done |

- **확인**: `python3 -m py_compile watchdog.py` 통과 · 시험 통과 87·실패 0 · 감시 손 실행 52420302007(fdc314d 위, 10:04 KST) 「항목 90개 · 열린 문제 0개 · 알림 0통 · 확인 불가 0개」(07:37 실행과 같은 90개). 오늘 06:50판은 06:32 에 올라와(1042c04) 멈춤 없음.
- **남은 확인(다음 회차·감시 몫)**: 12/30(수) 07:37 감시 실행 로그에 `stale:reach` 가 없는지.
- 같은 꼴 찾기: 아침 판을 `trading_am` 으로 보는 줄은 `stale:kospi`·`stale:reach-am` 둘뿐이고 `do` 가 그대로 두라 해 고치지 않음. 새 사건이 아니라 감시 앞당김이라 배운 점·사건 장부·규칙 후보는 더하지 않음(12/28 사건은 이미 L-25·late_h 5.1 로 적혀 있음).

## 2026-12-28 21:49 KST · stale:reach · 장중 도달 확률 06:50판 — 닫힘 대기(열한 번째 확인)

- **열린 요청 1건**: `stale:reach`(감시 11:38). 11:49 회차가 고쳤고 그 뒤 회차들이 다시 확인한 같은 요청.
- **먼저 본 것**: `ops/evolve/lessons.json` L-25 — 같은 까닭.
- 다시 확인: `reach.yml` 89행 `built` 날짜 확인 그대로 있음. `docs/reach/data/pre.json` 은 for_date 2026-12-28 · built 2026-12-25 08:20 KST · status 빈 목록 그대로. 20:50 회차 뒤 새 reach 실행 없음(마지막 52247205854 = 16:22 KST 16:20판, 성공), 11:40 KST 뒤 실패한 실행 없음.
- 판을 다시 만들지 않음(11:49 회차와 같은 까닭 — 입력이 같아 값도 같고, 오늘 장 전 예측 기록을 장 뒤 판으로 덮게 됨).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach.yml` · `docs/reach/data/pre.json` · 화면(웹판 `docs/` · claude.ai 대시보드) | 11:49 고침 들어 있음 · 12/25 판 | 수정 없음 |
| `alerts/repair.txt` | 19:54 회차 보고 | 새로 쓰지 않음 — stale:reach 는 같은 내용이 이미 알림함에 있어 겹쳐 보내지 않음 |
| 수리 요청 `stale:reach` | 열림 | 열림 — 12/29 06:50판이 올라오면 감시가 스스로 닫음 |

- 고친 코드가 없어 같은 꼴 찾기·배운 점(helped)·사건·규칙 후보는 하지 않음.

## 2026-12-28 20:50 KST · stale:reach · 장중 도달 확률 06:50판 — 닫힘 대기(열 번째 확인)

- **열린 요청 1건**: `stale:reach`(감시 11:38). 11:49 회차가 고쳤고 그 뒤 회차들이 다시 확인한 같은 요청.
- **먼저 본 것**: `ops/evolve/lessons.json` L-25 — 같은 까닭.
- 다시 확인: `reach.yml` 89행 `built` 날짜 확인 그대로 있음. `docs/reach/data/pre.json` 은 for_date 2026-12-28 · built 2026-12-25 08:20 KST · status 빈 목록 그대로. 19:54 회차 뒤 새 reach 실행 없음(마지막 52247205854 = 16:22 KST 16:20판, 성공), 실패한 실행 없음. 20:47 「장중 도달 확률 새 판 모형」 커밋은 06:50판 파일을 바꾸지 않음.
- 판을 다시 만들지 않음(11:49 회차와 같은 까닭 — 입력이 같아 값도 같고, 오늘 장 전 예측 기록을 장 뒤 판으로 덮게 됨).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach.yml` · `docs/reach/data/pre.json` · 화면(웹판 `docs/` · claude.ai 대시보드) | 11:49 고침 들어 있음 · 12/25 판 | 수정 없음 |
| `alerts/repair.txt` | 19:54 회차 보고 | 새로 쓰지 않음 — stale:reach 는 같은 내용이 이미 알림함에 있어 겹쳐 보내지 않음 |
| 수리 요청 `stale:reach` | 열림 | 열림 — 12/29 06:50판이 올라오면 감시가 스스로 닫음 |

- 고친 코드가 없어 같은 꼴 찾기·배운 점(helped)·사건·규칙 후보는 하지 않음.

## 2026-12-28 19:54 KST · upgrade:U-1228-9 · 통합 결론 시가 갭 그림자 값 p_flip · stale:reach 닫힘 대기(아홉 번째 확인)

- **열린 요청 2건**: `upgrade:U-1228-9`(18:55, 예측 검증단 · 위험 낮음) · `stale:reach`(11:38, 11:49 회차가 고친 같은 요청).
- **먼저 본 것**: `ops/evolve/lessons.json` — 같은 까닭 없음(U-1228-9 는 고장이 아니라 개선). stale:reach 는 L-25.
- **U-1228-9 한 일**: `verdict/build.py` 시가 갭 블록에서 밤사이 판의 devs 위치·기준일 여부·기준일 값을 기억해 두고, 야간선물·간밤 S&P500 이 다 기준일 값이며 부호가 엇갈리면 간밤 S&P500 줄을 NaN 으로 바꿔 `pool(…, rho=rho)`(ρ 고정 — 1거래일 p_flip U-1225-3 과 같은 방식)로 합친 값을 `gap['p_flip']` 에 적음. 엇갈리지 않으면 `p` 와 같음, 둘 중 하나라도 기준일 값이 아니면 null.
- **stale:reach**: `reach.yml` 89행 고침 그대로. `docs/reach/data/pre.json` for_date 2026-12-28 · built 2026-12-25 08:20 KST 그대로. 18:49 회차 뒤 새 reach 실행 없음(마지막 52247205854 = 16:22 KST 16:20판, 성공), 실패한 실행 없음. 판을 다시 만들지 않음(11:49 회차와 같은 까닭).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `verdict/build.py` 시가 갭(`gap`) | p·base·k·rho·src 만 | 그대로 + `p_flip`(그림자 값, 0124286) |
| `gap` 의 p·base·k·rho·src · `targets` · 다른 판 값 · `pred_log.csv` · 알림 | 그대로 | 수정 없음(`do` 의 '하지 말 것') |
| 화면(웹판 `docs/verdict/` · claude.ai 대시보드) | 그대로 | 수정 없음 — 화면은 `gap.p` 만 읽고 본값은 바뀌지 않음 |
| `ops/upgrade_queue.json` U-1228-9 | open | done |
| `reach.yml` · `docs/reach/data/pre.json` | 11:49 고침 · 12/25 판 | 수정 없음 |
| 수리 요청 `upgrade:U-1228-9` · `stale:reach` | 열림 · 열림 | 대기열 done 을 push 해 ops-sync 가 뺌 · 열림(12/29 06:50판 뒤 감시가 닫음) |

- **확인**: 고치기 전·뒤 두 벌로 같은 계산을 돌려 비교. ① 지금(12/28 저녁): 두 판이 기준일 값이 아님 → `p_flip` null, 나머지 같음(built_ts·digest 만 다름). ② `--asof 2026-12-24` 에 간밤 값을 넣어 본 시험(야간선물 −0.22%): 간밤 +1.20%(엇갈림) → p 70.8 · p_flip 34.6(간밤 반대쪽으로 움직임, 고치기 전 판과 gap 다른 키·targets 같음) / 간밤 −1.20%(같은 부호) → p 19.0 · p_flip 19.0. ③ verdict 손 실행 52279727448 성공, 올라간 `docs/verdict/data/verdict.json` 에 `p_flip` 있음(null). 실제 엇갈린 날 값은 다음 거래일 아침에 검증단이 봄.
- **같은 꼴 찾기**: `p_flip`·`pool(` 으로 두 번 찾음 — 갭 쪽 그림자 값을 내는 곳은 여기뿐(1거래일 쪽은 U-1225-3 이 이미 함). 고장이 아니라서 배운 점·사건·규칙 후보는 더하지 않음.

## 2026-12-28 18:49 KST · stale:reach · 장중 도달 확률 06:50판 — 닫힘 대기(여덟 번째 확인)

- **열린 요청 1건**: `stale:reach`(감시 11:38). 11:49 회차가 고쳤고 그 뒤 회차들이 다시 확인한 같은 요청.
- **먼저 본 것**: `ops/evolve/lessons.json` L-25 — 같은 까닭.
- 다시 확인: `reach.yml` 89행 `built` 날짜 확인 그대로 있음. `docs/reach/data/pre.json` 은 for_date 2026-12-28 · built 2026-12-25 08:20 KST · status 빈 목록 그대로. 17:53 회차 뒤 새 reach 실행 없음(마지막 52247205854 = 16:22 KST 16:20판, 성공), 그 뒤 실패한 실행 없음.
- 판을 다시 만들지 않음(11:49 회차와 같은 까닭 — 입력이 같아 값도 같고, 오늘 장 전 예측 기록을 장 뒤 판으로 덮게 됨).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach.yml` · `docs/reach/data/pre.json` · 화면(웹판 `docs/` · claude.ai 대시보드) | 11:49 고침 들어 있음 · 12/25 판 | 수정 없음 |
| `alerts/repair.txt` | 17:53 회차 보고(U-1228-7) | 새로 쓰지 않음 — stale:reach 는 같은 내용이 이미 알림함에 있어 겹쳐 보내지 않음 |
| 수리 요청 `stale:reach` | 열림 | 열림 — 12/29 06:50판이 올라오면 감시가 스스로 닫음 |

- 고친 코드가 없어 같은 꼴 찾기·배운 점(helped)·사건·규칙 후보는 하지 않음.

## 2026-12-28 17:53 KST · upgrade:U-1228-7 · 연구소 웹판이 지난 날짜로 되돌아감 · stale:reach 닫힘 대기(일곱 번째 확인)

- **열린 요청 2건**: `upgrade:U-1228-7`(17:09) · `stale:reach`(11:38, 11:49 회차가 고친 같은 요청).
- **먼저 본 것**: `ops/evolve/lessons.json` L-23(지난 날짜를 다시 계산할 때 최근 것을 덮지 않음) — 같은 갈래.
- **U-1228-7 원인**: 12/27 19:51 lab-ledger 손 실행(52097587967, date=2026-12-18)이 '웹판 자료 저장' 단계에서 날짜를 보지 않고 `docs/research/data/lab.json` 을 올림 → built.date 2026-12-25 → 2026-12-18(커밋 0f966d2ac). 실행은 성공이라 실패 감시에 안 걸리고 진화 장치 shape-all 이 찾음.
- **stale:reach**: `reach.yml` 89행 고침 그대로. 16:51 회차 뒤 새 06:50판 실행 없음, 실패한 실행 없음. 판을 다시 만들지 않음(11:49 회차와 같은 까닭). 12/29 06:50판이 올라오면 감시가 닫음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/lab-ledger.yml` '웹판 자료 저장' | 날짜를 보지 않고 `git add docs/research/data/lab.json` | `git add` 앞에서 새 built.date 가 `HEAD` 의 것보다 앞서면 `git checkout -- docs/research/data/lab.json` 하고 「지난 날짜 계산 — 웹판은 그대로」를 찍고 끝냄(57017a2) |
| lab-data 가지 저장 · `lab/run.py` · `lab/promote.py` · 채점·장부 식 | 그대로 | 수정 없음(`do` 의 '하지 말 것') |
| `docs/research/data/lab.json`(지금 12/18 것) | 12/18 | 수정 없음 — 오늘 21:45 평소 계산이 12/28 로 덮음(손으로 고치지 않음) |
| `ops/upgrade_queue.json` U-1228-7 | open | done |
| `ops/evolve/lessons.json` L-23 | helped 1 | helped 2, from 에 U-1228-7 |
| `reach.yml` · `docs/reach/data/pre.json` | 11:49 고침 · 12/25 판 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(화면 코드는 고치지 않음) |
| `alerts/repair.txt` | 12:50 회차 보고(stale:reach) | U-1228-7 완료 한 통만(stale:reach 는 같은 내용이 이미 알림함에 있어 다시 쓰지 않음) |
| 수리 요청 `upgrade:U-1228-7` · `stale:reach` | 열림 · 열림 | 대기열 done 을 push 해 ops-sync 가 뺌 · 열림(12/29 아침 닫힘) |

- **확인**: 임시 저장소에서 세 경우 시험 — HEAD 12/25·새 12/18 → 그대로 · HEAD 12/18·새 12/28 → 올림 · 같은 날 → 올림. YAML 읽기 정상. 지난 날짜로 실제 한 번 돌리는 확인은 하지 않음 — 그 실행은 lab-data 가지와 2단계 지켜보기(`lab/promote.py watch`)까지 그 날짜로 돌아 `do` 밖에 손이 닿음. 오늘 21:45 평소 계산이 12/28 로 올라가는지, `ops/evolve/out/found.json` 에서 lab.json 이 풀리는지는 그 뒤 감시가 봄.
- **같은 꼴 찾기**: 대상 날짜를 받는 워크플로를 두 낱말로 찾음(`inputs.date`·`대상 날짜`/`YYYY-MM-DD`). 웹판 한 파일을 날짜 확인 없이 덮는 곳은 lab-ledger 뿐(fut-study·samsung-intraday 는 자료 가지에 쌓거나 기간 처리라 해당 없음, ops-audit·paper·theme-hist·xray 는 '며칠치' 입력이라 해당 없음).
- **사건**: `ops/evolve/incidents.json` 에 이미 있음(16:11, 20.3시간) — 더하지 않음. **규칙 후보**: shape-all 이 이미 찾은 고장이라 새 후보 없음.

## 2026-12-28 16:51 KST · stale:reach · 장중 도달 확률 06:50판 — 닫힘 대기(여섯 번째 확인)

- **열린 요청 1건**: `stale:reach`(감시 11:38). 11:49 회차가 고쳤고 12:50·13:49·14:49·15:49 회차가 다시 확인한 같은 요청.
- **먼저 본 것**: `ops/evolve/lessons.json` L-25 — 같은 까닭.
- 다시 확인: `reach.yml` 89행 `built` 날짜 확인 그대로 있음. `docs/reach/data/pre.json` 은 for_date 2026-12-28 · built 2026-12-25 08:20 KST · status 빈 목록 그대로. 15:49 뒤 reach 실행 3개(52247048818·52247123143·52247205854, 16:21~16:22 KST, 「넘겨받음」)는 모두 16:20판(`eve`) 실행으로 성공 — 06:50판과 상관없음. 실패한 실행 없음.
- 판을 다시 만들지 않음(11:49 회차와 같은 까닭 — 입력이 같아 값도 같고, 오늘 장 전 예측 기록을 장 뒤 판으로 덮게 됨).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach.yml` · `docs/reach/data/pre.json` · 화면(웹판 `docs/` · claude.ai 대시보드) | 11:49 고침 들어 있음 · 12/25 판 | 수정 없음 |
| `alerts/repair.txt` | 12:50 회차 보고("12/29 아침 06:50판이 나오면 감시가 닫음") | 새로 쓰지 않음 — 같은 내용이 이미 알림함에 있어 겹쳐 보내지 않음 |
| 수리 요청 `stale:reach` | 열림 | 열림 — 12/29 06:50판이 올라오면 감시가 스스로 닫음 |

- 고친 코드가 없어 같은 꼴 찾기·배운 점(helped)·사건·규칙 후보는 하지 않음.

## 2026-12-28 15:49 KST · stale:reach · 장중 도달 확률 06:50판 — 닫힘 대기(다섯 번째 확인)

- **열린 요청 1건**: `stale:reach`(감시 11:38). 11:49 회차가 고쳤고 12:50·13:49·14:49 회차가 다시 확인한 같은 요청.
- **먼저 본 것**: `ops/evolve/lessons.json` L-25 — 같은 까닭.
- 다시 확인: `reach.yml` 89행 `built` 날짜 확인 그대로 있음. `docs/reach/data/pre.json` 은 for_date 2026-12-28 · built 2026-12-25 08:20 그대로. 14:49 뒤 새 reach 실행 없음, 실패한 실행 없음(마지막 52215074055 = 늦게 온 예약 스스로 취소, 정상).
- 판을 다시 만들지 않음(11:49 회차와 같은 까닭 — 입력이 같아 값도 같고, 오늘 장 전 예측 기록을 장 뒤 판으로 덮게 됨).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach.yml` · `docs/reach/data/pre.json` · 화면(웹판 `docs/` · claude.ai 대시보드) | 11:49 고침 들어 있음 · 12/25 판 | 수정 없음 |
| `alerts/repair.txt` | 12:50 회차 보고("12/29 아침 06:50판이 나오면 감시가 닫음") | 새로 쓰지 않음 — 같은 내용이 이미 알림함에 있어 겹쳐 보내지 않음 |
| 수리 요청 `stale:reach` | 열림 | 열림 — 12/29 06:50판이 올라오면 감시가 스스로 닫음 |

- 고친 코드가 없어 같은 꼴 찾기·배운 점(helped)·사건·규칙 후보는 하지 않음.

## 2026-12-28 14:49 KST · stale:reach · 장중 도달 확률 06:50판 — 닫힘 대기(네 번째 확인)

- **열린 요청 1건**: `stale:reach`(감시 11:38). 11:49 회차가 고쳤고 12:50·13:49 회차가 다시 확인한 같은 요청.
- **먼저 본 것**: `ops/evolve/lessons.json` L-25 — 같은 까닭.
- 다시 확인: `reach.yml` 89행 `built` 날짜 확인 그대로 있음. `docs/reach/data/pre.json` 은 for_date 2026-12-28 · built 2026-12-25 08:20 · status 없음 그대로. 13:49 뒤 새 reach 실행 없음, 실패한 실행 없음(마지막 52215074055 = 늦게 온 예약 스스로 취소, 정상).
- 판을 다시 만들지 않음(11:49 회차와 같은 까닭 — 장중이고 입력이 같아 값도 같음).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach.yml` · `docs/reach/data/pre.json` · 화면(웹판 `docs/` · claude.ai 대시보드) | 11:49 고침 들어 있음 · 12/25 판 | 수정 없음 |
| `alerts/repair.txt` | 12:50 회차 보고("12/29 아침 06:50판이 나오면 감시가 닫음") | 새로 쓰지 않음 — 같은 내용이 이미 알림함에 있어 겹쳐 보내지 않음 |
| 수리 요청 `stale:reach` | 열림 | 열림 — 12/29 06:50판이 올라오면 감시가 스스로 닫음 |

- 고친 코드가 없어 같은 꼴 찾기·배운 점(helped)·사건·규칙 후보는 하지 않음.

## 2026-12-28 13:49 KST · stale:reach · 장중 도달 확률 06:50판 — 닫힘 대기(세 번째 확인)

- **열린 요청 1건**: `stale:reach`(감시 11:38). 11:49 회차가 고쳤고 12:50 회차가 다시 확인한 같은 요청.
- **먼저 본 것**: `ops/evolve/lessons.json` L-25(이 요청에서 나온 줄) — 같은 까닭.
- 다시 확인: `reach.yml` 89행 `built` 날짜 확인 그대로 있음. `docs/reach/data/pre.json` 은 for_date 2026-12-28 · built 2026-12-25 08:20 그대로. 12:50 뒤 새 reach 실행 없음, 실패한 실행 없음(마지막 52215074055 = 늦게 온 예약 스스로 취소, 정상).
- 판을 다시 만들지 않음(11:49 회차와 같은 까닭 — 장중이고 입력이 같아 값도 같음).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach.yml` · `docs/reach/data/pre.json` · 화면(웹판 `docs/` · claude.ai 대시보드) | 11:49 고침 들어 있음 · 12/25 판 | 수정 없음 |
| `alerts/repair.txt` | 12:50 회차 보고("12/29 아침 06:50판이 나오면 감시가 닫음") | 새로 쓰지 않음 — 같은 내용이 이미 알림함에 있어 겹쳐 보내지 않음 |
| 수리 요청 `stale:reach` | 열림 | 열림 — 12/29 06:50판이 올라오면 감시가 스스로 닫음 |

- 고친 코드가 없어 같은 꼴 찾기·배운 점(helped)·사건·규칙 후보는 하지 않음.

## 2026-12-28 12:50 KST · stale:reach · evolve:code · 장중 도달 확률 06:50판 · 코드 검사

- **열린 요청 2건**: `stale:reach`(감시 11:38 — 11:49 회차가 이미 고침, 닫힘 대기) + `evolve:code`(코드 검사 11:54 — L-05 꼴 새로 1곳).
- **먼저 본 것**: `ops/evolve/lessons.json` — L-05(시간대 없는 '오늘') · L-25(11:49 회차가 더한 줄).

### stale:reach · 장중 도달 확률 06:50판 — 11:49 회차 고침 뒤 닫힘 대기
- 다시 확인: `reach.yml` 89행에 `built` 날짜 확인 들어 있음(11:49 고침). `docs/reach/data/pre.json` 은 for_date 2026-12-28 · built 2026-12-25 08:20 그대로. 11:49 뒤 reach 실행은 12:12 KST 늦게 온 예약 1개(52215074055)가 스스로 취소(정상). 실패한 실행 없음.
- 11:49 회차와 같은 까닭으로 판을 다시 만들지 않음(지금 장중 · 입력이 12/24 미국 장·야간선물 그대로라 값도 같음).

### evolve:code · 배운 점 L-05 꼴이 새로 생긴 곳 1
- 맞음·거짓: **거짓**(실제 고장 아님) — `watch/probe_zf.py:47` 의 `date.today()`(f9f5a5f, 12/28 새로 만든 주식선물 시험 파일). 이 파일은 손으로만 도는 `watch-probe.yml`(workflow_dispatch) 에서만 돌고, 그 작업에 `TZ: Asia/Seoul` 이 있어 하루가 어긋나지 않음. 같은 꼴의 `watch/probe_fut.py` 도 같은 까닭으로 base 에 있음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watch/probe_zf.py` · `watch-probe.yml` | 그대로 | 수정 없음(TZ: Asia/Seoul 로 돎) |
| `ops/evolve/lessons.json` L-05 `base` · `ok_note` | probe_zf 없음 · 합 55 | `watch/probe_zf.py: 1` 더함 · 까닭을 ok_note 끝에 적음 · 합 56 |
| `ops/evolve/feedback.json` | — | `code:L-05` 거짓 한 줄 |
| `reach.yml` · `docs/reach/data/pre.json` | 11:49 고침 들어 있음 · 12/25 판 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `evolve:code` | 열림 | 다음 코드 검사·감시 때 스스로 빠질 것(손으로 `evolve.py code --dry` → 새로 생긴 곳 0 · 오류 0) |
| 수리 요청 `stale:reach` | 열림 | 열림 — 12/29 06:50판이 올라오면 감시가 스스로 닫음 |

- 고친 뒤 셋: 고친 코드가 없어 같은 꼴 찾기·배운 점(helped)·사건·규칙 후보는 하지 않음.

## 2026-12-28 11:49 KST · stale:reach · 장중 도달 확률 06:50판

- **열린 요청 1건**(감시, 11:38): "장중 도달 확률 06:50판 멈춤(마지막 갱신 12/25 08:21, 75시간 전)".
- **먼저 본 것**: `ops/evolve/lessons.json` — 같은 까닭 없음(L-11 은 감시 기준 시간 쪽). 새 줄 **L-25** 더함.
- 원인: 12/25(성탄절 휴장) 아침 06:32~08:20 실행(마지막 51685317503)이 만든 06:50판은 `for_date` 가 다음 거래일 **2026-12-28**. 오늘 06:31 깨우기 실행(52174495483, workflow_dispatch)은 `reach.yml` 의 「오늘 06:50판 이미 있음」 확인이 `for_date == 오늘` 만 보아 **19초 만에 '성공'으로 건너뜀**(계산·저장 없음, 로그 "오늘 06:50판 이미 있음" · "변경 없음"). 그 뒤 예약 실행 3개(10:34·11:05·11:22 KST)는 늦게 온 예약이라 스스로 취소(정상). 실패한 실행은 없음 — 그래서 실행 감시에는 안 걸리고 자료 멈춤 감시만 잡음.
- 값: 12/25 판의 입력은 12/24 미국 장(S&P500 +0.71%)·12/24 밤 야간선물(795.0)인데, 12/25 미국 휴장·주말이라 그 뒤 새 입력이 없음 → **오늘 쓰인 판의 내용은 오늘 아침에 만들었어도 같았을 것**. 다만 평일 휴장(미국은 열림) 다음 날이면 간밤 미국 장·야간선물이 빠진 판이 그대로 쓰일 수 있는 결함.
- 같은 꼴 찾기(두 번 — `for_date')==` · `이미 있음`·`base_date')==`): 16:20판(`eve`)은 이미 `built` 날짜로 봄 · `reach-night.yml` 20:10판은 `base_date == 오늘`(예약만)로 봄 → 같은 결함 없음. `reach/intra.py`·`rt.py`·`verdict/build.py` 의 `for_date == 오늘` 은 '오늘 판을 쓸지' 고르는 것이라 해당 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/reach.yml` 06:50판 「이미 있음」 확인 | `for_date == 오늘` 이고 상태 글이 없으면 건너뜀 → 휴장일에 미리 만든 판도 '오늘 판' | `for_date == 오늘` **그리고 `built` 날짜 == 오늘** 이고 상태 글이 없을 때만 건너뜀(휴장일 판은 다음 거래일 아침에 새로 만듦) |
| `reach/live.py`·`reach/model.py` · 채점·식 | 그대로 | 수정 없음(휴장일에 다음 거래일 판을 만드는 동작은 그대로) |
| `docs/reach/data/pre.json`(12/25 08:20 판, 대상일 12/28) | 그대로 | **다시 만들지 않음** — 지금은 장중(11시대)이라 06:50판을 다시 만들면 장 전 예측 기록(`12-28_pre`)이 장중 시각 판으로 덮이고, 한국투자 조회 한도를 장중 실시간 수집과 나눠 씀. 입력이 같아 값도 같음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `stale:reach` | 열림 | 열림 — 내일(12/29) 06:50판이 올라오면 감시가 스스로 닫음 |

- 확인: ① YAML 읽기 정상. ② 조건 시험 5가지 — 휴장일에 만든 판(이번 사례) → 새로 만듦 · 오늘 아침 정상 판 → 건너뜀 · 오늘 판인데 상태 글 있음 → 새로 만듦 · 장 마감 뒤 만든 다음날 판 → 새로 만듦(다음날 아침) · 지난 판 → 새로 만듦. ③ 워크플로는 다시 돌리지 않음(위 표 — 장중). 실제 확인은 다음 휴장일 다음 날(12/31·1/1 휴장 → **1/2 아침**)에 06:50 실행 로그가 '이미 있음' 없이 계산하는지 봄.
- **알아 두실 것**: 12/31(연말 휴장)·1/1 아침에도 1/2 대상 판이 만들어집니다. 이번 고침으로 1/2 아침 06:50 실행이 판을 새로 만듭니다. 오늘 하루는 `stale:reach` 가 열린 채로 남습니다.

## 2026-12-27 19:54 KST · upgrade:U-1227-9 · 대시보드 연구소(매일 계산 lab-ledger — 수집 재기)

- **열린 요청 1건**(대시보드 연구소, 위험 낮음·open): 연구소 계산이 지난 날짜를 다시 셀 때 수집 재기의 야간선물 칸을 '그 날의 직전 밤'이 아니라 '가장 최근 밤' 기록으로 채움 — 12-18 줄이 12-21 밤 값으로 바뀜.
- **먼저 본 것**: `ops/evolve/lessons.json` — 이 요청에서 나온 **L-23** 이 이미 있음(찾는 꼴 없음) → helped 1, 찾는 꼴(`grep -v "…$D…" | sort | tail -1`) 더함. `ops/evolve/incidents.json` 에 이 사건 줄이 이미 있어 더하지 않음.
- 원인: `.github/workflows/lab-ledger.yml` 61행 `grep -v "/${D}_" | sort | tail -1` — 계산 날짜 D 의 파일만 빼고 가장 마지막 밤 파일을 고름. 그날 저녁 계산에서는 맞지만 지난 날짜를 다시 세면 그 뒤 밤이 뽑힘. 12/22 15:45 다시 계산(50993224100) 때 12-18 줄 night 가 12-21 밤(끊김 3번 831초)으로 덮임. 지금 받으면 12-24 밤이 뽑힐 상태였음(시험으로 확인).
- 같은 꼴 찾기(두 번 — `grep -v "/${D}`·`sort | tail -1`·`tail -1|head -1` 와 ls-tree·csv 조합): 워크플로에 다른 곳 없음. `lab/promote.py` 전후 시험(cmd_rt)은 이미 `basename[:10] < d` 로 맞게 고름.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `lab-ledger.yml` 야간 기록 고르기 | `grep -v "/${D}_" \| sort \| tail -1` — D 가 아닌 가장 마지막 밤 | `awk` 로 파일 이름 앞 10글자 날짜가 D 보다 앞선 것만 남긴 뒤 `sort \| tail -1`(ac8884c) |
| lab-data `rt_history.json` 2026-12-18 줄 night | session 2026-12-21 · 12-21 18:01:17~12-22 06:02:00 · 708줄 · 끊김 3번 831초 | session **2026-12-17** · 12-17 18:01:11~12-18 06:02:04 · 710줄 · 끊김 **2번 656초** · 이상 없음(다시 계산 52097587967) |
| 체결·수급·프로그램·돈의 흐름·테마 칸 · `lab/run.py` · 연구소 기준 숫자 | 그대로 | 수정 없음(날짜로 파일을 골라 맞음) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 화면 코드 수정 없음. 웹판 자료 `docs/research/data/lab.json` 은 다시 계산이 12-18 판으로 덮음(0f966d2) — 12/28 21:45 계산이 다시 최신으로 씀 |
| 수리 요청 `upgrade:U-1227-9` | 열림 | 대기열 done → ops-sync 가 뺌 |

- 확인: ① 시험(intraday-flow 실제 파일 목록): D=12-18 → 12-17(전 12-24) · 12-22 → 12-21(전 12-24) · 12-24 → 12-23(전과 같음) · 12-28 → 12-24(전과 같음). ② 다시 계산 52097587967 성공 — 12-18 줄이 12/18 계산 값(12-17 밤 · 2번 656초)으로 돌아옴. ③ 계산 주의(built.errors) 0 · 2단계 지켜보기 되돌림 없음. ④ 그날 저녁 계산의 실제 값(12/28 21:45 night.session 2026-12-24)은 그때 확인.
- **알아 두실 것**: ① 2단계 지켜보기가 이번 다시 계산(대상 날짜 12-18)을 지켜본 날 하나로 셌습니다 — 두 반영(gate-test-promote · tick-gap-resume)의 `days` 가 `['2026-12-18']`. 5번 가운데 1번이 지난 날짜 다시 계산이라는 뜻이며, 연구소 장부(`promoted.json`)라 손대지 않았습니다. ② 웹판 연구소 화면은 12/28 21:45 계산 전까지 12-18 기준으로 보입니다(12/22 다시 계산 때와 같음).

## 2026-12-27 13:56 KST · upgrade:U-1227-4 · upgrade:U-1227-5 · 업그레이드 요청 2건

- **열린 요청 2건**(업그레이드 에이전트(주간), 둘 다 위험 낮음·open): U-1227-4 자료 가지 받기 실패를 '가지 없음'으로 보고 빈 가지를 강제로 올림 · U-1227-5 ops-audit 28일치가 시간 제한 20분에 2초 남기고 끝남.
- **먼저 본 것**: `ops/evolve/lessons.json` — 같은 까닭 없음(L-21 은 취소된 실행의 always() 단계 — 받기 단계가 else 로 빠져 '성공'으로 끝나는 이 경우는 못 막음). 새 줄 **L-22** 더함.

### upgrade:U-1227-4 · 삼성전자 분석창 · 관심 100칸 · 자료 가지 받기
- 원인: `samsung-daily.yml`·`samsung-intraday.yml` 의 `if git clone … 2>/dev/null; then … else git init`, `watch-rt.yml` 의 `clone … 2>/dev/null || true` — 받기가 어떤 까닭으로든 실패하면 빈 폴더로 계산한 뒤 한 커밋짜리 `push -f` 로 가지를 통째로 덮어씀. samsung-data 는 22MB·커밋 1개라 되살릴 수 없음. 아직 일어난 적 없음(코드 판독으로 찾음).
- ④ 읽어 본 두 곳: `stockpat.yml`(`|| mkdir -p _sw`) = **같은 위험**(아침 보정은 sum.json 만 쓰는데, 가지를 못 받으면 `.git` 이 없어 else 쪽 강제 올리기로 종목 상세 `s/`·`art/` 가 사라짐) → 같은 꼴로 고침. `theme-rt.yml`(`|| mkdir -p _td`) = **위험 없음**(저장이 `[ -d _td/.git ]` 확인 뒤 fetch·reset, 강제 올리기 없음) → 그대로.
- 같은 꼴 찾기(두 번 — `2>/dev/null; then`·`|| true`·`|| mkdir`·`|| { mkdir`): `opt-live.yml` 59행이 같은 위험(`fo/opt_live.py` save() 가 한 커밋짜리 강제 올리기 → `final/` 날짜별 기록이 사라질 수 있음) → 함께 고침. 남은 4곳(theme-rt 45 · watch-rt 261 xray-data · watch-flowhit 69 · watch-vph 66)은 강제 올리기가 없거나 읽기만 함 → L-22 base 로 둠.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `samsung-daily.yml` 자료 가지 받기(id sd) | clone 실패 = '가지 없음' → 새 빈 가지 | `ls-remote --exit-code --heads` 종료 코드 2 일 때만 새 가지. 그 밖에는 3번 다시 받기(8초 쉼·timeout 120·lowSpeed), 끝내 못 받으면 `::error::` 로 단계 실패 → 뒤 단계는 기존 `steps.sd.outcome == 'success'` 로 건너뜀 |
| `samsung-intraday.yml` 자료 가지 받기 | 위와 같은 꼴 · id 없음 · 뒤 단계 `if: always()` | 위와 같게 + `id: sd`, 뒤 세 단계(Hugging Face·릴리스·자료 가지 저장)에 `steps.sd.outcome == 'success'` 더함 |
| `watch-rt.yml` 마지막 값 저장 | `clone … || true` 뒤 강제 올리기(쌓인 rt_log 줄 사라짐) | 가지가 있는데 3번 못 받으면 `::warning::` 뒤 이번에는 올리지 않음(다음 토막이 올림 · last.json 은 main 에도) |
| `stockpat.yml` 웹판 가지 받기·저장 | `|| mkdir -p _sw` · 아침 보정도 .git 없으면 강제 올리기 | 같은 꼴(못 받으면 경고 + 빈 폴더) · 아침 보정은 가지를 못 받았으면 웹판 가지를 올리지 않음(저녁·분석은 종목 상세를 전부 새로 만들어 그대로 올림) |
| `opt-live.yml`(같은 꼴 찾기) | `clone 2>/dev/null || { mkdir … init }` | 같은 꼴 · 끝내 못 받으면 `_ol` 을 두지 않음 → `--repo` 빈 값(저장만 건너뜀, 받기·중계는 그대로) |
| `theme-rt.yml` | `|| mkdir -p _td` | 수정 없음(위험 없음 — 위) |
| 자료 가지 내용·화면(웹판 `docs/` · claude.ai 대시보드)·예약 시각 | 그대로 | 수정 없음 |
| `ops/evolve/lessons.json` · `incidents.json` | — | L-22(찾는 꼴, base 4곳) · 사건 한 줄(late_h 없음 — 미리 찾음) |
| 수리 요청 `upgrade:U-1227-4` | 열림 | 대기열 done → ops-sync 가 뺌 |

- 확인: ① 세 파일에 `ls-remote --exit-code` 1곳씩, 옛 꼴(`2>/dev/null; then … git init` · `|| true` 뒤 강제 올리기) 없음(grep) · actionlint 오류 0 · code-check **52059456042 성공**(bfbb941). ③ **저장소 밖 시험**(임시 bare 저장소·가짜 주소 `https://nonexistent.invalid/x.git`): samsung 받기 — 가지 있음 → 받음(rc 0) · 가지 없음 → 새 가지(README 만, rc 0) · 가짜 주소 → ls-remote 128 경고 → 3번 실패 → `::error::` rc 1(뒤 단계 건너뜀 → 강제 올리기 없음). watch-rt 저장 — 가짜 주소 → 경고·rc 0·watch-data 커밋 그대로 · 가지 있음 → 옛 줄 + 새 줄로 올림. stockpat 받기 — 가짜 주소 → 경고·빈 폴더(.git 없음 → 아침이면 올리지 않음). opt-live `--repo` — live·.git 없음 → 빈 값. ②는 12/28 12:00 samsung-intraday·21:17 samsung-daily·관심 100칸 토막 뒤 12/29 매일 점검에서(samsung-data 파일 수 54 안팎).
- 실제 수집 실행은 돌리지 않음(do 의 '하지 말 것').

### upgrade:U-1227-5 · 감시·수리·업그레이드 · ops-audit 시간 제한
- 원인: 28일치 52048896254 가 19분 58초(checkout 2분 4초·점검 14분 49초·저장 2분 57초) — 4주 실행 수 +21%.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/ops-audit.yml` | `timeout-minutes: 20` | `timeout-minutes: 45`(ef8983c) |
| 예약 식·단계·`ops/audit.py` | 그대로 | 수정 없음 |
| 수리 요청 `upgrade:U-1227-5` | 열림 | 대기열 done → ops-sync 가 뺌 |

- 확인: ① 파일에 45 · code-check 성공. ② 12/28 07:17 7일치, ③ 2027-01-03 12:10 주간 점검의 28일치에서 확인(손으로 다시 돌리지 않음 — 7일치 결과가 바뀔 뿐 확인할 것이 없음).
- **알아 두실 것**: 받기 실패가 실제로 생기면 이제 samsung-daily·samsung-intraday 실행이 **실패**로 끝나 감시가 알릴 수 있습니다(예전에는 '성공'으로 끝나며 자료가 사라질 수 있었음). 다음 실행이 정상이면 그대로 두셔도 됩니다.

## 2026-12-27 09:52 KST · evolve:health-stuck(3건, reopen) · 조용한 고장 · health-stuck

- **열린 요청 3건**: 진화 장치 `health-stuck` reopen 3건("U-1226-8 은 끝났다고 적혔는데 아직 걸림") — 자료 점검 표시 `collect_pykrx`(오류 수집 실패: pykrx) · `collect_05_ETF상세_122`(주의 · 예비 출처로 채움) · `collect_10b_VKOSPI_K`(주의 · 예비 출처로 채움). 원인 하나(12/25 22:24 KRX 로그인 응답 깨짐).
- **먼저 본 것**: `ops/evolve/lessons.json` — **L-11**(감시 기준 시간은 주말·연휴 쉼보다 길게)과 같은 까닭 → `helped` 1 올림. reopen 을 맨 먼저 봄.
- 맞음·거짓: **맞음**(표시 셋은 `report/health.json` 에 실제로 그대로). 다만 reopen 은 **이르다** — 고침 뒤 자료 점검이 한 번도 돌지 않음.
- 원인: `report/health.json` 마지막 판은 **2026-12-25 22:26**(update 22:23 몫). `update.yml` 예약은 KST 평일(월~금 08:23~22:23)만이라 다음 판은 **12/28 08:23**(58시간 쉼). U-1226-8 고침(175bf27d3 `krx_once.py` — 로그인 응답이 한 번 깨지면 그 실행에서는 더 두드리지 않음)은 12/27 09:32 done 이 됐지만, 그 뒤 판이 없으니 `known()` 이 done 번호를 보고 바로 reopen 으로 바꿈. 고침이 안 들은 것은 확인 불가(아직 시험할 실행이 없음). 빠진 자료 없음(U-1226-8 근거: 시세·VKOSPI 12/24, 공매도 12/24 까지).
- update 를 손으로 다시 돌리지 않음: KRX 로그인이 드는 작업이고, 일요일이라 새 자료가 없으며, U-1226-8 의 확인 자리는 12/28 08:23 첫 평일 실행(확인 장부)임.
- `health-stuck` 이 주말 쉼을 시간으로 세는 것은 감시 기준 변경이라 고치지 않고 대기열에 올림(위험 높음).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `krx_once.py`·`.github/workflows/update.yml` | U-1226-8 고침 들어 있음 | 수정 없음(고칠 코드 없음 — 확인 대기) |
| `report/health.json` | 12/25 22:26 판(표시 3) | 그대로 — 12/28 08:23 update 가 새로 씀 |
| `ops/evolve/evolve.py`(`k_persist`·`known()`) | 주말 쉼도 시간으로 셈 · done 이면 곧바로 reopen | 수정 없음 — `U-1227-3`(needs_approval, 추천 (가))로 올림 |
| `ops/upgrade_queue.json` | — | `U-1227-3` 한 줄 더함 |
| `ops/evolve/known.json` | 세 id → `U-1226-8`(done → reopen) | 세 id 에 `U-1227-3` 줄을 **옛 줄 앞에** 더함(옛 줄 그대로). 같은 함수로 시험: 세 항목 `known: U-1227-3` |
| `ops/evolve/feedback.json` | — | `health-stuck` 맞음 한 줄(reopen 은 이르다는 메모) |
| `ops/evolve/lessons.json` | L-11 helped 0 | helped 1 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `evolve:health-stuck|…` 3건 | 열림 | 다음 진화 장치 때 '이미 아는 것(U-1227-3)'으로 빠질 것 |

- 고친 뒤 셋: 고친 코드가 없어 같은 꼴 찾기·사건·규칙 후보는 하지 않음(배운 점은 L-11 helped 만).
- **알아 두실 것**: 12/28 08:23 update 뒤에도 세 표시가 남으면 U-1226-8 이 안 들은 것입니다 — 그때는 `health-error3`·감시가 따로 잡습니다.
- **남은 일(사용자 결정 필요)**: U-1227-3 (가) 주말 쉼 빼고 세기 · (나) 그대로.

## 2026-12-26 10:27~10:28 KST · evolve:empty-fut-study(2건, reopen) · evolve:code · 조용한 고장·코드 검사

- **열린 요청 3건**: 진화 장치 `empty-fut-study` reopen 2건("U-1226-3 은 끝났다고 적혔는데 아직 걸림" — 12/25 낮·밤 결과) + 코드 검사 새로 생긴 곳 2(L-18).
- **먼저 본 것**: `ops/evolve/lessons.json` — 같은 까닭(고친 뒤에도 옛 결과 파일이 남아 규칙이 다시 잡음)은 없었음. reopen 을 맨 먼저 봄.

### evolve:empty-fut-study · 12/25 빈 선물 입출강도 결과(낮·밤) — reopen
- 맞음·거짓: **맞음**(두 파일 `xray/results/fut/2026-12-25_day.md`·`_night.md` 는 실제로 '기록 파일 0개 · 쓰는 줄 0').
- 원인: U-1226-3 고침(fd9ad48, 09:52 KST)은 **앞으로의 실행**에만 듣는다 — `fut-study.yml` '연구' 단계 끝에서 `study_out/flowfut.json` 의 `lines`(xray/flowfut.py 326행이 씀, 확인)가 0 이면 저장 건너뜀. 두 파일은 고침 전(255674f 12/25 16:28 · c54c39f 12/26 08:24)에 저장됐고, U-1226-3 이 '지우기는 위험 높음 — 그대로 둠'으로 남겨 둠 → 규칙이 같은 두 파일을 다시 잡아 대기열 번호가 done 이 되자 reopen. 고침이 안 들은 것이 아님(고침 뒤 새 빈 파일 없음).
- 지우기는 UPGRADE_AGENT.md 4절 위험 **높음** → 고치지 않고 대기열에 올림.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `xray/results/fut/2026-12-25_day.md`·`_night.md` | 기록 0줄 결과 2개 | 그대로 — 지우기는 위험 높음, `U-1226-5`(needs_approval, 추천 승인)로 올림 |
| `.github/workflows/fut-study.yml`·`xray/flowfut.py` | U-1226-3 고침 들어 있음 | 수정 없음(고침 확인만) |
| `ops/evolve/known.json` | 두 id → `U-1226-3`(done → reopen) | 두 id 에 `U-1226-5` 줄을 **옛 줄 앞에** 더함(`known()` 이 같은 id 의 첫 줄을 씀 — 뒤에 붙이면 계속 reopen). 옛 줄은 그대로 둠. 같은 함수로 시험: 두 항목 `known: U-1226-5` |
| `ops/evolve/feedback.json` | — | `empty-fut-study` 맞음 한 줄 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `evolve:empty-fut-study|…` 2건 | 열림 | 다음 진화 장치·감시 때 '이미 아는 것(U-1226-5)'으로 빠질 것 |

### evolve:code · 배운 점 L-18 꼴이 새로 생긴 곳 2
- 맞음·거짓: **맞음** — 10:19 코드 검사가 `ops-sync.yml:49`·`watchdog.yml:94`(수리 에이전트 바로 깨우기 단계, 46c4f30 로 새로 생김)의 시간 제한 없는 git pull·push 를 잡음.
- 원인·조치: 이 회차 전에 이미 고쳐짐 — 973deee(10:20, 대화 세션)가 두 단계의 git 에 `timeout 120 … lowSpeed` 와 `timeout-minutes` 를 넣음. 10:21 코드 검사 `new []`·`errors []`. 이 회차는 고친 것 없음(확인만).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ops-sync.yml`·`watchdog.yml` 깨우기 단계 | (973deee 로 이미 고쳐짐) | 수정 없음 |
| `ops/evolve/out/code.json` | 10:19 new 2 | 10:21 new 0 · errors 0(손대지 않음) |
| 수리 요청 `evolve:code` | 열림 | 다음 감시 때 스스로 빠질 것(code.json 이 비어 있음) |

- 고친 뒤 셋: 고친 코드가 없어 같은 꼴 찾기·배운 점·규칙 후보는 하지 않음. 
- **남은 일(사용자 결정 필요)**: U-1226-5(빈 두 파일 지우기, 추천 승인) · U-1226-4(git 시간 제한 75개 파일, 그대로 승인 대기).

## 2026-12-26 09:49~10:00 KST · run:fo · upgrade:U-1226-1 · upgrade:U-1226-2 · upgrade:U-1226-3

- **열린 요청 4건**: 고장 1건(`run:fo` 선물옵션 대시보드 갱신 — 시간 제한에 끊김) + 업그레이드 3건(모두 위험 낮음, status open, 올린 곳 업그레이드 에이전트). '모의투자 연구소' 항목 없음.
- **먼저 본 것**: `ops/evolve/lessons.json` — git 이 응답 없이 멈추는 까닭은 없었음(L-04 는 올리기 반복의 실패 처리, 다른 꼴). U-1226-2 는 L-17 과 같은 까닭.

### run:fo · 선물옵션 대시보드 갱신 시간 제한에 끊김
- 원인: 06:37 깨우기 실행 51851713215 은 계산까지 정상(21:40:25 UTC = 06:40 KST 끝)이었고, '결과 저장(main)' 단계가 출력 없이 06:40~07:38 **58분 멈춰** 작업 시간 제한(60분)에 취소됨. 끝날 때 남은 프로세스가 git·git-remote-https — GitHub 쪽 응답이 멈춘 것을 git 이 시간 제한 없이 기다림. 코드·비밀값·KRX 문제 아님(이 실행은 KRX 로그인 없음). 그사이 06:20·07:51·09:10 예약은 깨우기 중복 정리로 취소(정상) → 웹판이 05:19 값에서 멈춤.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/fo-dashboard.yml` 결과 저장(main) | `git pull --rebase -q && git push -q` — 시간 제한 없음, 단계 제한 없음(작업 60분) | `timeout 120 git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30 pull/push` — 한 번에 2분, 30초 동안 1KB/s 미만이면 끊고 다음 시도로 · 단계 `timeout-minutes: 15` |
| 같은 파일 deriv-research 올리기 두 곳(krx·open 작업) | 시간 제한 없음 | 위와 같은 git 제한(반복 횟수·쉼·경고 그대로) |
| 계산·KRX 단계·예약·concurrency | 그대로 | 수정 없음 |
| 같은 꼴(다른 워크플로) | 시간 제한 없는 git pull·push 75개 파일 142곳(낱말 바꿔 두 번 찾음 — `git push`·`git -c … pull`) | 수정 없음 — 많아서 `U-1226-4`(위험 낮음, 승인 대기)로 올림 · L-18 base 로 적어 둠 |
| 화면(웹판 `docs/fo/` · claude.ai 대시보드) | 그대로 | 수정 없음(화면 코드 고장 아님) |
| 수리 요청 `run:fo` | 열림 | 닫힘 — 감시가 09:56 스스로 지우고 '[해결] 선물옵션 대시보드 갱신 — 정상으로 돌아옴' |

- 커밋: 8eaaece. 확인: actionlint 지적 0(고치기 전과 같음) · code-check 성공(51873490456) · 임시 저장소에서 같은 반복 줄 시험(올림). fo-dashboard 를 KRX 로그인 없이(krx=false) 손으로 한 번 실행 51873501540 → 성공(00:51~00:54 UTC), 결과 커밋 dd6a6ec(09:53 판), 저장 단계 몇 초.
- 배운 점 L-18 새로 더함 · 사건 한 줄(생긴 때 06:40 → 찾은 때 08:38, 2.0시간) · 효과 확인 12/29(`ops/followups.json`). 규칙 후보(cand)는 더하지 않음 — 감시가 이미 시간 제한 끊김을 잡음.

### U-1226-1 · 돈의 흐름 — 깨우기 중복 취소 뒤 한 번 더 돌아 올리기 충돌
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/money.yml` build `if` | 앞 실행이 skipped 이거나 `cancelled` **이면서 event schedule** 일 때만 건너뜀 | 앞 실행이 `cancelled` 이면 event 와 상관없이 건너뜀(주석 U-1226-1·까닭) |
| KRX 조회 단계·계산·올리기 반복·theme.yml·verdict.yml | 그대로 | 수정 없음(do 의 '하지 말 것') |
| `ops/upgrade_queue.json` U-1226-1 | open | done(수리 에이전트) |
- 커밋 6d1c896. 확인 ①: actionlint 지적 0 · code-check 성공(51873615618). ②③ 은 12/28(월) 실행 뒤 12/29 아침 점검. 참고: money.yml 을 고쳐 올린 것으로 money 가 push 로 한 번 돎(51873615650, 성공) — 원래 있던 동작.

### U-1226-2 · samsung-daily·inbox-tool 에 actions: write 없음(HTTP 403)
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/samsung-daily.yml`·`inbox-tool.yml` permissions | `contents: write` 만 | `actions: write` 한 줄씩 더함(주석 U-1226-2) |
| `ops/evolve/lessons.json` L-17 base | inbox-tool 1 · samsung-daily 1 | 비움(`{}`) |
| 예약·입력·concurrency·수집 단계·`ops/wake/guard.py` | 그대로 | 수정 없음 |
| `ops/upgrade_queue.json` U-1226-2 | open | done(수리 에이전트) |
- 커밋 aa477bf. 확인 ①: actionlint 지적 0 · code-check 성공 · `evolve.code` 로 L-17 now 0·새 지적 0. ② 는 다음 늦은 예약 때(12/29 점검).

### U-1226-3 · 선물 입출강도 연구 휴장일 빈 결과
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/fut-study.yml` 연구 단계 | `fx/fx_*.csv.gz` 가 하나도 없을 때만 건너뜀 | 끝에서 `study_out/flowfut.json` 의 `lines`(xray/flowfut.py 가 쓰는 줄 수)가 0 이면 '기록 0줄 — 저장 건너뜀' + `skip=1` → 결과 저장 건너뜀(칸을 못 읽으면 전처럼 저장) |
| `xray/flowfut.py`·기준(85%)·예약·12/25 두 결과 파일·upload-artifact | 그대로 | 수정 없음(do 의 '하지 말 것') |
| `ops/upgrade_queue.json` U-1226-3 | open | done(수리 에이전트) |
- 커밋 fd9ad48. 확인 ①: actionlint 지적 0 · code-check 성공(51873673382) · 같은 셸 줄을 lines 0 / 1234 / 파일 없음으로 돌려 0 만 건너뜀. ②③ 은 12/29·1/2·1/3 아침 점검.

- **남은 일(사용자 결정 필요, 고치지 않음)**: `U-1226-4` — 다른 워크플로 75개 파일의 git pull·push 142곳에도 같은 시간 제한을 넣을지(승인 대기). 그대로 두면 GitHub 응답이 멈출 때 그 작업이 시간 제한(15~150분)까지 붙잡힘.
- **알아 두실 것**: 10:47 선물옵션 예약(또는 깨우기)이 평소대로 한 번 더 돌아 웹판을 다시 계산합니다.

## 2026-12-25 20:49~20:54 KST · upgrade:U-1225-3 · 업그레이드 U-1225-3 · 통합 결론

- **열린 요청 1건**(업그레이드, 위험 낮음, status open, 올린 곳 예측 검증단). 고장 요청·'모의투자 연구소' 항목 없음.
- **할 일(do)**: 통합 결론 1거래일 확률에 그림자 값 `p_flip` 을 함께 적기 — 야간선물·간밤 S&P500 이 다 기준일 값이고 부호가 엇갈린 날 간밤 S&P500 판만 빼고, ρ 는 다시 세지 않고 같은 tk·h 의 pool 값 그대로 써서 합친 확률. 화면 본값은 그대로.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `verdict/build.py` `pool()` | ρ 를 매번 판들끼리 상관으로 셈 | 선택 인자 `rho` — 주면 다시 세지 않고 그 값을 씀(안 주면 전과 같음) |
| `verdict/build.py` 합치기 고리(h == 1) | `p_flip` 없음 | `night`·`us_on` 둘 다 fresh 이고 끝 값 부호가 엇갈리면 ppn 과 같은 판(fr 아닌 것 NaN)에서 `us_on` 줄만 그날 NaN → `pool(..., rho=rho)` → `res[tk][1]['p_flip']`. 엇갈리지 않으면 `p` 와 같음, 둘 중 하나라도 없으면 `null` |
| `verdict.json` `targets[*].h` | 1거래일 항목에 `p_flip` 없음 | 1거래일(h=1) 항목에만 `p_flip`, 다른 h 는 키 없음 |
| `p`·`p_drift`·`band`·`grade`·`pred_log.csv`·알림·다른 판 값 | 그대로 | 수정 없음(do 의 '하지 말 것') — 같은 입력 실행 비교에서 `built`·`built_ts`·`digest`·`p_flip` 밖 전부 같음 |
| 화면(웹판 `docs/verdict/` · claude.ai 대시보드) | 그대로 | 수정 없음(do — 화면 본값 그대로, 그림자 값은 자료 파일에만) |
| `ops/upgrade_queue.json` U-1225-3 | open | done(수리 에이전트) |

- **확인**: ① 같은 꼴(로컬 실행): 원래 코드와 고친 코드의 `verdict.json` 이 `p_flip`·만든 시각·digest 밖 똑같음. ② 엇갈린 날(기준일 12/24, 야간선물 -0.22% · 간밤 S&P500 +0.71%): kospi p 61.9 → p_flip 54.3 · k200 59.5 → 51.9(간밤 S&P500 쪽(+) 반대로 내려감) · kosdaq 53.7 = 53.7(코스닥에서 간밤 S&P500 실력 s 0 이라 빼도 같음). ③ 부호 같은 날(시험용 복사본에 간밤 S&P500 -0.50% 주입, 저장소에 남기지 않음): 세 지수 모두 p_flip == p. ④ 판이 빠진 날(`--asof` 12/18·19·22·23, 간밤 미국 없음): p_flip null. ⑤ 워크플로 `verdict` 손 실행 51780761639 성공 → 커밋 245d220 의 `verdict.json` 에 p_flip 들어감, 앞 판(17:15)과 p_flip·built 밖 값 같음. 고친 커밋 aa4a57f.
- **남은 일**: 대기열 check 의 '다음 거래일' 확인은 12/28(월) 아침 실행에서 자연히 됨. 그림자 채점 칸(`judge/daily.py`)은 예측 검증단 몫(`judge/queue.json` next 에 적혀 있음) — 손대지 않음.
- 같은 꼴 찾기: 업그레이드(새 칸 추가)라 고장 꼴 없음 — `lessons.json`·`incidents.json`·`cand.json` 은 더하지 않음.

## 2026-12-25 09:49~10:21 KST · upgrade:U-1224-23 · upgrade:U-1225-1 · upgrade:U-1225-2 · run:stocks-daily

- **열린 요청 3건**(모두 업그레이드, 위험 낮음, status open) → 회차 중에 감시가 **고장 요청 1건**(`run:stocks-daily`)을 새로 엶(U-1225-2 를 넣어서 생긴 것 — 대기열 글에 미리 적힌 일). '모의투자 연구소' 항목 없음.
- **먼저 본 것**: `ops/evolve/lessons.json` L-04(올리기 반복)·L-16(새 워크플로 깨우기·감시) — 둘 다 같은 까닭. U-1224-15 러너 옮기기(12/25 07:37, 6009194)가 끝난 뒤의 main 에서 고침.

### U-1224-23 · 올리기(git push) 반복이 다 실패해도 '성공'으로 끝나는 36곳
- 원인: 반복 마지막 명령이 `sleep`·`break` 라 몇 번을 실패해도 단계 끝 값이 0(U-1221-1 과 같은 꼴). 찾는 꼴(L-04) 36곳·26개 워크플로 — 지금 main 에서 다시 세어 같음.
- 나눔: watchdog.py `COL_RUNS`(수집 갈래)에 든 kofia-pc·stockpat·theme-map 은 대기열 글대로 ①에 있어도 경고만.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 계산·기록 13개 워크플로 — audit(신호·명단 2)·combine-study·lab-gate·lab-ledger(lab-data)·lead·money·paper-long(2)·pub-watch·theme(2)·uni-lab·usk·vp(2)·watch-naver | `for … git pull --rebase && git push && break \|\| sleep N; done` — 다 실패해도 성공, 충돌로 멈춘 rebase 가 다음 시도까지 남음 | `if git pull --rebase; then git push && PUSHED=1 && break; else git rebase --abort; fi; sleep N` 꼴(ops-sync 본보기) · 끝에 `::error::<무엇>을 올리지 못함(N번 시도)` + `exit 1`. 횟수·쉼·가지·파일 그대로, `-X theirs` 없음 |
| 두 가지에 올리는 단계 — audit 명단 검증(validation+main)·paper-long(paper-data+main) | 앞 가지 실패도 성공 | 앞 가지가 실패해도 뒤 가지까지 올린 다음 둘 중 하나라도 못 올렸으면 `exit 1`(paper-long 은 main '변경 없음'으로 끝날 때도 앞 실패를 봄) |
| 단계가 나뉜 곳 — theme(theme-data → main)·vp(vp-data → main)·lab-ledger(lab-data → 웹판 자료) | 앞 단계 실패도 성공 | 앞 단계는 `::error::` 와 `PUSH_FAIL=1` 만 남기고 뒤 단계는 그대로 돎 → 맨 끝에 새 단계 「앞 단계 올리기 실패면 실패로 표시」(`!cancelled() && env.PUSH_FAIL == '1'` → `exit 1`) |
| 실시간·KRX·장부·감시 10개 — fo-dashboard(3)·krx-pub-watch·lead-rt(2)·money-rt·night-rt·paper·stockpat-rt(2)·theme-rt·watch-rt(2)·watchdog + 수집 갈래 kofia-pc·stockpat(2)·theme-map | 다 실패해도 아무 표시 없음 | 실행 결과는 그대로 성공, `::warning::<무엇>을 올리지 못함(N번 시도)` 한 줄만(반복 안은 성공 표시 한 칸만 더함) |
| 같은 꼴(낱말 바꿔 다시 찾음) | lab-gate(뒤 단계에 `exit 1` 이 있어 찾는 꼴에 안 걸림)·stockpat 장부 가지(뒤에 `::warning` 이 있어 안 걸림) | 위와 같이 고침(대기열 do 에 이름이 있는 파일) |
| lead-bars | 올린 뒤 `P=1` 을 보고 다음 일 | 수정 없음(do — 이미 괜찮음) |
| `ops/evolve/lessons.json` L-04 | base 26파일 36 · helped 0 | base lead-bars 1 · helped 1 · ok_note 고침 / L-16 helped 1 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |

- **확인**: ① 저장소 밖 시험(가짜 원격·두 복제본, 고친 줄을 그대로 `bash -eo pipefail` 로) — 정상 push 성공 · 같은 파일 충돌 → rebase 되돌림(멈춘 rebase 없음)·3번 뒤 `::error::`·rc 1 · push 거부 → rc 1 · lab-gate 꼴 거부 → rc 1 · 경고 꼴(kofia-pc) 충돌·거부 → `::warning::` 뒤 rc 0. ② YAML 26개 읽힘·셸 문법(`bash -n`) 실패 0·actionlint 새 지적 0(shellcheck 지적 92 → 80). ③ code-check 51697587817 성공 · `ops/evolve/out/code.json` L-04 **36 → 1**(lead-bars). 커밋 df27e17. ④ 남은 확인: 12/28 저녁까지 고친 워크플로의 새 실패(실패면 정말 못 올린 것인지 로그로 — 12/29 매일 점검).

### U-1225-1 · 새 워크플로 셋 정해진 시각 깨우기·감시
- 원인: samsung-daily(12/24 21:17 예약이 03:43 시작, 387분 늦음)·inbox-tool(07:53 첫 예약 안 옴)이 깨우기 대상(`ops/wake/targets.json`)에 없고, samsung 둘은 감시 RUNS 에도 없었음. 같은 꼴 U-1217-1·U-1218-1.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ops/wake/targets.json` | 34개 | + samsung-daily·inbox-tool(36개 · 예약 칸 88 → 91) · _note 끝 한 줄 |
| `samsung-daily.yml` | 입력 slot·중복 확인 없음 · 이름 '뒤로 채우기'만 | 입력 slot · 받기 바로 뒤 「깨우기 중복 확인」(schedule 때만 `guard.py \|\| true`) · 깨운 실행 이름 끝 ' · 깨우기'(뒤로 채우기 표시 그대로) |
| `inbox-tool.yml` | 입력 slot·중복 확인 없음 | 입력 slot · 중복 확인 단계 · 깨운 실행 이름 `inbox-tool · check · 깨우기` |
| 예약 식으로 갈리는 곳(③) | 없음(둘 다 `event.schedule` 안 읽음) | 수정 없음 |
| `watchdog.py` RUNS | samsung 둘 없음 | `run:samsung-daily`(event schedule — 깨운 실행도 셈, rerun True)·`run:samsung-intraday`(rerun True — 머리말대로 'GitHub 릴리스 기록만 읽음'으로 why 적음) |
| cron·`samsung/*.py`·`ops/inbox_tool.py`·화면·카카오톡 종류·러너 | 그대로 | 수정 없음(do 의 '하지 말 것') |

- **확인**: wake-deploy 51697848919 성공 → `ops/wake/active.json` workflows 36·entries 91·skipped [](8dfbdee 깨우기 장치 켬) · `py_compile watchdog.py` · `ops/test_watchdog.py` 통과 81·실패 0 · 감시 손 실행 51698109619(성공) **항목 85 → 88**(U-1225-2 함께)·확인 불가 0. 커밋 b197f0d. 남은 확인: 12/26(토) 06:57 samsung-daily·07:53 inbox-tool 이 2분 안에 '· 깨우기' 로 돎 · 12/27 07:17 ops-audit `coverage.unwatched` [].

### U-1225-2 · 방어종목 명단 저녁 갱신 실패를 감시가 보게 → 고장 요청 run:stocks-daily
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watchdog.py` RUNS | stocks-daily 없음(주석뿐) | `run:stocks-daily`(wf stocks-daily.yml · br validation · need 1 · grace 0 · rerun False · repair True) — 감시는 `runs?branch=validation` 으로 그 가지 실행만 읽음(API 로 12/24 실패 51575090536 이 보임 확인) |
| stocks-daily.yml·research/validation 코드·KRX 로그인·재시도·명단 계산·Claude 예약·stale:stocks 128시간 | 그대로 | 수정 없음 |
| 수리 요청 `run:stocks-daily` | — | 감시 51698109619 가 열림(09:59) → 실패 실행 51575090536 을 **한 번** 다시 돌림(10:05, 2번째 시도 — 워크플로가 스스로 KRX 줄 krx-lock 에 섬) → 다시 돌린 실행 성공(10:05~10:08 · KRX 줄 서기·원자료·계산·저장 모두 성공 · 오늘 KRX 로그인 1번 더) → main 14283a3 '통합 명단 2026-12-24 종가 기준 갱신'(443줄 모두 asof 2026-12-24) → 감시 51699360509 가 '열린 문제 0' 판정(아래 참고의 저장 충돌로 상태는 못 올림) → 51700265441 에서 저장, 수리 요청 `open` [] · '[감시 해결]' 알림함 글 |

- 커밋 6e7702b. 남은 확인: 12/28 20:25 요청 실행 성공 뒤 `docs/stocks/stocks.json` asof 2026-12-28(12/29 아침 점검).

- **보기만 한 것(요청 밖, 고치지 않음)**: ① validation 가지 `stocks-daily.yml` 의 저장 반복(`… && break; sleep 5; done`)도 같은 꼴 — U-1225-2 do 가 이 파일을 바꾸지 말라고 해서 그대로 둠. ② 예약이 있는데 감시 RUNS 밖인 main 워크플로: datahub(30분 예비·수집 끝마다 도는 현황판)·krx-pub-watch(측정 끝)·ops-audit·watchdog(감시 자신) — 고장 요청 거리 아님.
- **배운 점·사건**: lessons L-04·L-16 helped 1씩. incidents.json 에는 U-1225-1·U-1225-2 사건이 업그레이드 에이전트가 이미 적어 둠(12/25 08:45·08:49) — 겹쳐 적지 않음. U-1224-23 은 실제로 자료를 잃은 사례를 찾은 것이 아니라 사건 줄 없음. 규칙 후보(cand.json) — 값으로 아는 고장이 아니라 없음.
- **참고(요청 밖, 고치지 않음)**: 새로 넣은 경고가 바로 일했습니다 — 감시 51699360509(10:09 손 실행)는 ops-sync(10:09~10:10)와 같은 줄에서 기다렸다가 돌았지만 받기(checkout)가 **부른 순간의 커밋**(d95f1a7)에서 시작해, ops-sync 가 고친 `state/repair_request.json` 과 충돌 → 상태 저장 3번 모두 실패 · `::warning::감시 상태를 올리지 못함(3번 시도)`(전에는 아무 표시 없었음). 10:15 다시 돌려(51700265441) 저장됨. watchdog.yml 받기에 `ref` 를 주는 일은 U-1224-23 의 do 밖(감시 갈래는 경고만)이라 손대지 않음 — 11-25 update.yml 과 같은 꼴(handover §4). 그 사이 '[감시 해결]' 글이 알림함에 두 번 갔을 수 있음(카카오톡 아님).
- **알아 두실 것**: 이제 계산·기록 워크플로가 정말 올리지 못하면 '실패'로 보여 감시가 한 시간 안에 알립니다(지금까지는 조용히 성공). 12/26 아침부터 삼성전자 일별·알림 점검이 '· 깨우기' 이름으로 돌고, 늦게 온 GitHub 예약은 스스로 취소됩니다.

## 2026-12-24 20:49~20:54 KST · upgrade:U-1224-12 · 값 0 으로 끝난 미국 실시간 토막을 감시가 보게 — 토막 기록(rt_log.csv) 읽기

- **열린 요청 1건**: U-1224-12(업그레이드 에이전트(주간), 위험 낮음, status open). 고장 요청·'모의투자 연구소' 항목 없음.
- **읽은 것**: `watchdog.py`(나눔 표 `klass`·`COL_RUNS`·되풀이 알림 고리), `usx/data/rt_log.csv`·`money_us/data/rt_log.csv` 칸(date·time·start·calls·errors·err_pct·sent), `SYSTEM.md` '값 멈춤 감시'. 지금 두 파일 마지막 줄: usx 12/24 16:00→20:10 조회 5,996·거절 7(0.1%) · 미국 돈의 흐름 12/24 04:12→08:00 5,696·0(0.0%) — 정상.
- **나눔 맞춤**: 지금 `klass` 는 `rt:` 로 시작하면 모두 '수집'이라 그대로 두면 한 토막에도 카카오톡이 감 → `SEG_CLS` 로 `rt:seg` 만 따로 정함(한 토막 '그 밖' = 처음엔 알림함만, 같은 파일 두 토막 내리 '수집' = `!halt:stop`). '그 밖'으로 열린 뒤 다음 토막도 걸려 '수집'이 되면 24시간을 기다리지 않고 바로 알리게 한 줄 더함(`rt:seg` 만).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watchdog.py` 미국 실시간 토막 | 두 `rt_log.csv` 를 읽는 곳이 쓰는 쪽뿐(값 0 토막 4개를 아무도 못 봄) | `check_rt_seg` — 마지막 줄 하나씩(날짜 오늘·어제만), 조회 100번 이상·거절 50% 이상이면 `rt:seg`('미국 실시간 토막 값 없음') 열림 · 다음 토막 정상이면 닫힘 · 파일 없음·못 읽음·옛 줄은 앞 상태 둠. 알림만(repair=False) · 다시 돌리지 않음 (f53c2df) |
| `watchdog.py` 나눔(`klass`) | `rt:seg` 가 있었다면 '수집' | `SEG_CLS` 가 정함: 한 토막 '그 밖' · 두 토막 내리 '수집'(바로 알림) |
| `SYSTEM.md` 값 멈춤 감시 줄 | 미국 두 채널 언급 없음 | 끝에 한 구절(미국 두 채널은 토막 기록으로 뒤에 봄) |
| 수집기 `usx/rt.py`·`money_us/rt.py` · 두 워크플로 · 조회 간격 · 넘기기 · `rt:chan` 표 · 정시 시계 | 그대로 | 수정 없음(do 의 '하지 말 것') |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 대기열 U-1224-12 | open | done — result 에 시험 결과·f53c2df·감시 실행 번호 |
| 수리 요청 `upgrade:U-1224-12` | 열림 | ops-sync 가 뺄 차례(대기열 done) |

- **확인 결과**: ① 가짜 줄 — 840/840/100.0 → 열림(그 밖) · 5696/23/0.4 → 닫힘 · 파일 없음 → 아무것도 안 함 · 사흘 전 줄 → 안 봄 · 두 토막 내리 → 열림(수집) · 실제 main 두 파일 → 정상. 감시 고리(다른 확인은 막고 임시 폴더에서) — 한 토막: `[감시]` 알림함만 → 한 시간 뒤 같은 줄: 알림 없음 → 다음 토막도 거절: `!halt:stop` → 다음 토막 정상: `!halt:ok`, 수리 요청에는 안 들어감. ② 감시 손 실행 51579153889(f53c2df, 성공): `미국 실시간 토막(rt:seg): 정상 — 본 줄 2개` · 열린 문제 0 · 알림 0 · 확인 불가 0. ③ 2027-01-04(월) 점검 몫(12/24~1/2 err_pct 50 이상 줄 수 = rt:seg 알림 수).
- **알아 두실 것**: 주말·휴장 다음 날처럼 오늘·어제 줄이 없으면 앞 상태를 그대로 둡니다(열린 채 주말을 넘기면 다음 토막 줄에서 닫힘).

## 2026-12-23 20:48~20:51 KST · upgrade:U-1222-1 · U-1214-5 효과 미달 — 수급 5초 기록 30초 넘는 멈춤 · 까닭 판정

- **열린 요청 1건**: U-1222-1(업그레이드 에이전트, 위험 낮음, status open). 고장 요청·'모의투자 연구소' 항목 없음.
- **읽은 것**: 12/23 intraday-flow 오전 51192958382(정시 시계 am, 08:02 시작, 6451f43) · 오후 51233744742(pm, 12:02 시작, c4130ec) 실행 로그, intraday-flow 가지 `flow/2026-12/2026-12-22.csv`·`2026-12-23.csv`. 같은 날 다른 intraday-flow 실행 4번은 늦은 예약이라 모두 cancelled.
- **check**: ① 끝 줄 — 오전 `끝: 2134행 · 호출 23184 · 오류 508 · 30초 넘는 멈춤 33번 · 가장 긴 365초`, 오후 `끝: 2252행 · 호출 24223 · 오류 392 · 30초 넘는 멈춤 38번 · 가장 긴 59초` — 맞음. ② '느린 바퀴' 71줄 vs csv 30초 넘는 멈춤 65번 — **±3 밖(6)**. 60건은 양쪽에 같은 시각으로 있음. 엇갈린 16건은 모두 경계: 로그만 11건(로그 31~41초 ↔ csv 22~30초), csv 만 5건(31~35초). 까닭 = 로그는 그 바퀴의 받기(선물·지수·수급 3건) **뒤** 시각으로 재고, csv `ts` 는 바퀴 **시작** 시각 — 받기 3건이 느릴 때(3건 × 약 3초) 두 값이 몇 초씩 다름.
- **까닭 판정(71줄)**: 한국투자 응답이 몇 분씩 고르게 느려지는 때 × 한 바퀴 호출 수.
  - 호출 1건당 시간(바퀴 초 ÷ 호출 수) 가운데 2.75초(1.6~3.7) — 설계 간격 0.35초(옵션 때 0.12초). 바퀴의 가장 긴 호출은 가운데 4.1초(8초 넘음 9번)라 한 건이 늦은 게 아니라 거의 모든 호출이 고르게 느림.
  - 바퀴 종류: 개장 처리 1(09:06~09:12 쉼, 365초) · 옵션 8건 나눠 받는 바퀴(호출 12~14번) 53 · 호가 차이 바퀴(옵션 줄이 빈 바퀴, 호출 19~22번) 14 — 50초 넘는 7번(53~64초)이 모두 이 바퀴 · 그 밖 3(정각 판 계산 바퀴 2·옵션 16건 1). 호출 5번 남짓인 보통 바퀴는 같은 느림에서도 15초 안팎이라 30초를 넘지 않음.
  - 아닌 것: 특정 TR(가장 긴 호출 TR 은 FHMIF10000000 33 · FHPTJ04030000 18 · FHPPG04600101 10 … 호출 많은 순서 그대로) · 오류·한도(71줄 중 60줄 0, 합 17) · 판 계산·커밋(2~4초 3줄뿐) · 옵션 대기 줄 길이(0~58건 고르게).
  - 느린 때: 09:19~09:25 · 09:43~10:05 · 10:46~10:51 · 11:04~11:09 · 11:33~11:35 · 11:55~11:58 · 12:32~13:00(18번) · 13:22~13:25 · 13:42~13:45 · 14:20~14:27 · 14:45~14:48. 14:30 뒤 몰림은 12/21 만의 일(12/22 0번 · 12/23 4번). 응답이 왜 느려지는지(한국투자 쪽 · 같은 키를 쓰는 다른 수집기와 겹침)는 이 로그로 확인 불가.
- **멈춤 수**: 12/22 28번(오전 9·오후 19, 합 1,415초, 가장 긴 60초 · 개장 처리 365초 포함) · 12/23 65번(오전 29·오후 36, 합 3,009초, 개장 처리 뒤 가장 긴 72초) · 4,386줄 · 한투 오류 오전 2.2%(508/23,184) · 오후 1.6%(392/24,223) — 4% 안.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach/flow.py` '느린 바퀴' 재는 기준 | `tw_ = time.time()` — 받기 3건 뒤 시각(12/23 71줄 vs csv 65번) | `tw_ = tick` — 바퀴 시작 시각(= csv `ts`)으로 맞춤(98ccc2f). 12/24 오전 작업부터. 호출 수·간격·OPT_SLICE·호가 차이 규칙·저장 칸 그대로 |
| `intraday-flow.yml` · `reach/kis.py` · 다른 수집기 | 그대로 | 수정 없음 |
| 다시 돌리기 | — | 하지 않음(장 밖 · 확인은 장중 작업 로그로만, 한국투자 조회 한도를 다른 수집기와 나눠 씀) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 대기열 U-1222-1 | open | done — result 에 까닭·12/22·12/23 멈춤 수·98ccc2f |
| 수리 요청 `upgrade:U-1222-1` | 열림 | ops-sync 가 뺄 차례(대기열 done) |

- **확인 결과**: `reach/flow.py` 문법 확인 통과. 바뀐 줄은 재는 기준 하나라 12/24 로그 '느린 바퀴' 줄 수 = csv 30초 넘는 멈춤 수(초 버림 차이 ±1 안팎)가 돼야 함 — 12/24 매일 점검이 확인.
- **남은 일(새 항목 감, 이 항목에선 안 함)**: 응답이 호출당 3초 안팎으로 느려져도 한 바퀴가 30초 아래로 남게 — ① 옵션 나누는 수(OPT_SLICE 8) 줄이기 ② 호가 차이 13건도 대기 줄에 넣어 나눠 받기. 둘 다 호출 수는 그대로, 바퀴당 호출만 줄임. 업그레이드 에이전트가 새 항목으로 정함.

## 2026-12-23 09:49~09:52 KST · upgrade:U-1222-1 · U-1214-5 효과 미달 — 수급 5초 기록 30초 넘는 멈춤 · 까닭 기록부터

- **열린 요청 1건**: U-1222-1(업그레이드 에이전트, 위험 낮음, status open). 고장 요청·'모의투자 연구소' 항목 없음.
- **상태**: 12/23 오전 작업 51192958382(intraday-flow · 정시 시계 am, workflow_dispatch, 08:02 KST 시작, head 6451f43)이 진행 중. 6451f43 은 a42ebbe(진단 기록) 뒤 커밋(GitHub 비교 ahead 155 · behind 0) — 오늘 처음으로 '느린 바퀴' 줄을 찍으며 돎. 같은 날 다른 intraday-flow 실행 없음(12/22 늦은 예약 4번은 모두 cancelled).
- **중간 숫자(참고, 판정 아님)**: intraday-flow 가지 `flow/2026-12/2026-12-23.csv` 09:42:07 까지 620줄 · 30초 넘는 멈춤 5번 — 09:05:57 뒤 365초(개장 처리, 12/17·12/21 과 같은 꼴) · 09:19~09:25 에 34·49·45·44초 4번.
- **판정 못 한 까닭**: check 는 오전·오후 실행 로그의 '느린 바퀴' 줄 수와 그날 csv 멈춤 수(±3), 끝 줄 '30초 넘는 멈춤 N번 · 가장 긴 N초'를 요구 — 실행 로그는 작업이 끝나야 읽히고(오전 ~12:00, 오후 ~15:47) 오후 몫도 아직 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach/flow.py` | a42ebbe('느린 바퀴' 줄 · 끝 줄 멈춤 수) | 그대로 — 수정 없음(장중, do 의 '장중 반영 안 함') |
| `intraday-flow.yml` · `reach/kis.py` · 다른 수집기 | 그대로 | 수정 없음 |
| 다시 돌리기 | — | 하지 않음(지금 도는 중 · 장중 손 실행은 동시 수집이 됨) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 대기열 U-1222-1 | open | open 그대로 — result 에 이 회차 중간 숫자 한 줄만 덧붙임 |
| 수리 요청 `upgrade:U-1222-1` | 열림 | 열림 — 대기열이 done/failed 가 되면 ops-sync 가 뺌 |

- **확인 결과**: 진단 코드가 오늘 오전 작업에서 돌고 있음까지 확인. 까닭 판정은 미정.
- **남은 일(다음 회차, 장 마감 뒤)**: 51192958382(am)과 오후 작업 로그의 '느린 바퀴' 줄 수 ↔ `2026-12-23.csv` 30초 넘는 멈춤 수(±3) · 끝 줄 확인 → 까닭(판 계산·커밋·느린 호출 TR·옵션 대기·오류) 가운데 무엇인지와 12/22(28번)·12/23 멈춤 수를 result 에 적고 done/failed. 까닭이 옵션 나누기면 그 고침은 새 항목으로.

## 2026-12-22 20:49~20:55 KST · upgrade:U-1222-1 · U-1214-5 효과 미달 — 수급 5초 기록 30초 넘는 멈춤 59번, 14:30 뒤 38번 몰림 · 까닭 기록부터

- **열린 요청 1건**: U-1222-1(업그레이드 에이전트, 위험 낮음, status open). 고장 요청·'모의투자 연구소' 항목 없음. U-1222-2 는 요청 목록에 없음(이미 빠짐).
- **원인·상태**: do 의 첫 단계(진단 기록 더하기)는 12/22 15:44 대화에서 이미 끝나 main 에 올라감 — a42ebbe(06:44:29Z = 15:44 KST, 장 마감 뒤). `intraday-flow.yml` 은 실행 때 main 을 받으므로(`actions/checkout@v4`, ref 없음) 12/23 오전 작업(정시 시계 08:02)부터 적용. 12/22 a42ebbe 뒤 intraday-flow 실행 2번(09:27Z·09:52Z 예약)은 늦게 온 예약이라 정시 시계가 취소(cancelled) — 새 코드가 장중에 돈 적 없음(do 의 '장중 반영 안 함' 지킴). `reach/flow.py` 문법 확인 통과. 남은 것은 check(12/23 로그의 '느린 바퀴' 줄 수 = flow csv 30초 넘는 멈춤 ±3, 끝 줄 멈춤 수)와 까닭 판정 — 오늘은 자료가 없어 할 수 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach/flow.py` | a42ebbe('느린 바퀴' 줄 · 끝 줄 멈춤 수) | 그대로 — 수정 없음(이미 do 대로 들어가 있음, 호출 수·간격·OPT_SLICE·저장 칸 그대로) |
| `intraday-flow.yml` · `reach/kis.py` · 다른 수집기 | 그대로 | 수정 없음 |
| 다시 돌리기 | — | 하지 않음(장 밖, 한국투자 조회 한도를 다른 수집기와 나눠 씀 · 확인은 다음 장중 작업 로그로만 가능) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 대기열 U-1222-1 | open | open 그대로(check 가 12/23 장중 로그를 요구) — result 에 이 회차 확인 한 줄만 덧붙임 |
| 수리 요청 `upgrade:U-1222-1` | 열림 | 열림 — 대기열이 done/failed 가 되면 ops-sync 가 뺌 |

- **확인 결과**: 진단 코드가 main 에 있고 다음 오전 작업부터 돈다는 것까지 확인. 판정은 미정.
- **남은 일(다음 회차)**: 12/23 intraday-flow 오전·오후 실행 로그의 '느린 바퀴' 줄과 `flow/2026-12/2026-12-23.csv`(intraday-flow 가지)의 30초 넘는 멈춤 수를 견주고(±3), 끝 줄 '30초 넘는 멈춤 N번 · 가장 긴 N초' 확인 → 까닭(판 계산·커밋·느린 호출 TR·옵션 대기·오류) 가운데 무엇인지 result 에 적고 done/failed. 까닭이 옵션 나누기면 그 고침은 새 항목으로. 12/24 매일 점검이 확인.

## 2026-12-22 09:49~10:05 KST · upgrade:U-1221-4 · upgrade:U-1221-5 · upgrade:U-1221-6 · run:theme-rt(회차 중 열림) · 업그레이드 3건 / 테마 강세 실시간

- **열린 요청 5건**(시작 때 고장 요청 없음): U-1221-4·5(created 12-21 19:00, 예측 검증단) · U-1221-6(12-21 22:49, 대시보드 연구소) · U-1222-1·2(12-22 08:43). 한 회차 최대 3건이라 created 순으로 U-1221-4·5·6 — **U-1222-1(수급 느린 바퀴 기록)·U-1222-2(원문 시간대 빠짐 감시)는 다음 회차**. by 가 '모의투자 연구소'로 시작하는 항목 없음. 회차 중 감시 손 실행(50939715847)이 고장 요청 run:theme-rt 를 새로 엶 — 함께 봄.

### run:theme-rt · 테마 강세 실시간 실패(12/22 09:41)
- **원인**: 실행 50919390620(theme-rt · 깨우기, 07:54 출발)의 작업 157184003472 가 07:55 부터 '조회 → 계산 → 중계' 단계 도중 09:41 에 끊김 — 주석 "The hosted runner lost communication with the server"(로그 파일도 남지 않음). GitHub 러너 문제, 코드·비밀값 아님(12/18 stockpat-rt 와 같은 꼴).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `theme-rt.yml` · `theme/` 코드 | 그대로 | 수정 없음(고칠 코드 없음) |
| 다시 돌리기 | — | 실패한 작업만 한 번(10:00, 시도 2) — 오전 토막 시간대(11:58 까지) 안이라 남은 시간만 돎, 같은 예약 식이라 동시 수집 아님 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `run:theme-rt` | 열림(09:55) | 열림 — 다시 돌린 실행이 성공으로 끝나면(11:58 뒤) 감시가 닫음. 07:55~09:41 몫 5분 기록은 다시 돈 실행이 중계에서 이어받을 수 있는 만큼만 |

### U-1221-4 · 09:10판 고가·저가 80% 범위 그림자 칸(J-1217-J1)
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach/live.py` `run_post` → `ladders` | S_c_up·S_c_dn 에 p·q·seen 만 | 그 둘에만 `q_sa`=[아래 끝, 가운데, 위 끝](전날 종가 대비 %). 고가 [seen, max(q0.5, seen), max(loc+s×z(1−a/2), seen)] · 저가 [min(loc+s×z(a/2), seen), min(q0.5, seen), seen]. a = `docs/judge/data/audit.json` post_seen_aci.rows.up/dn.a_last(판 계산 때 파일 값, judge 와 같게 0.01~0.98로 묶음). seen 없으면 안 적음 — 728d949 |
| q · p · 다른 판 · 카톡 | 그대로 | 수정 없음(do 의 '하지 말 것') |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(화면은 q_sa 를 읽지 않음) |
| 대기열 U-1221-4 | open | done |

- **확인**: 12/22 09:10판 입력(post.json observed)으로 저장소 밖 다시 계산 — q·p 가 지금 판과 같음, S_c_up.q_sa = [−0.0258, 0.3354, 3.3069](q_sa[0] = seen −0.0258), S_c_dn.q_sa = [−4.7566, −2.1061, −0.6806](q_sa[2] = seen −0.6806), a 고가 0.08·저가 0.17. 실제 `log/<날짜>_post.json` 확인은 12/23 09:12 판부터.

### U-1221-5 · 08:10판 야간선물 없을 때 상태 문구 · 현물 고가 가운데 값이 선물보다 낮은 까닭
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach/intra.py` `run_0810` 상태 | 야간선물 null 이어도 status [](12/21) | `dl['night']` 가 비면 '야간선물 값이 없어 NXT 프리마켓·간밤 S&P500로 계산(야간선물은 과거 중앙값으로 대신)' — 값·식 그대로 — bb4c339 |
| `0810_S_up` 모형 · 변수 · 계수 | 그대로 | 수정 없음(까닭이 모형의 판단 — 아래) |
| 화면(웹판 `docs/` · claude.ai 대시보드) · 다른 판 | 그대로 | 수정 없음(화면은 원래 status 를 그대로 보여 줌) |
| 대기열 U-1221-5 | open | done |

- **까닭(②)**: 12/02~12/21 에 쓰인 `0810_S_up` 은 vol+flow 꼴(mu 에 pcr·bdev·prog_na·wall_c·wall_p 더함, bdev 계수 0.94~0.99)이고, 선물 고가 모형(`0810_F_up`)은 bdev 를 안 씀. 12월물 만기(12/10) 뒤 가장 가까운 월물이 3월물로 바뀌며 bdev(KRX 시장 베이시스 − 이론 베이시스, 현물 대비 %)가 −1.19~−1.84 (2025년 뒤 1% 분위 −1.13)로 떨어져 현물 고가 mu 를 −1.13~−1.72%p 내림 → 현물−선물 q50 차이 −0.9~−1.5%p 와 맞음(12/21: bdev 기여 −1.72, pcr +0.21 등 합 −1.38 → 실제 차이 −1.25). 빈 값은 0 이 아니라 학습 중앙값(야간선물 0.23)으로 대신 — 정상. 참고: 12/11~12/18 행의 bdev 는 판 계산 때 값이 지금 파일(12/21 19:18 다시 받음)보다 약 0.49%p 낮았음 — KRX 이론 베이시스가 그날 값(~6)에서 뒤에 ~2.4 로 바뀜(학습은 바뀐 값, 실시간은 그날 값), 12/21 차이 가운데 약 0.45%p. 12/22 02:14 다시 맞춘 모형은 변형 없음(use None)으로 돌아가 12/22 08:10판 현물·선물 고가 q50 0.20·0.19.
- **확인**: 저장소 밖 시험 — 야간선물 None → 문구 1개, 있음(−0.7178) → 없음. 실제 확인은 다음에 야간선물이 빈 08:10판.

### U-1221-6 · 돈의 흐름 실시간 — 한국투자 연결 확인·새 러너로 넘기기 + 끝 줄 감시
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/money-rt.yml` | 연결 확인 없음 — 12/21 11:58 실행 50717919821 러너가 4시간 못 붙음(조회 1,698 중 오류 1,697)인데 성공 | '조회 → 중계' 앞에 `reach/netcheck.py --tries 4`(intraday-flow U-1218-2 와 같은 식) → 안 되면 money-rt 를 같은 slot(같은 줄)·until·moved=yes 로 한 번만 다시 부르고 이 실행은 수집 없이 끝냄. 넘겨받은 실행은 그대로 수집. 입력 `moved` 더함 — bae3c7e |
| `watchdog.py` | money-rt 는 실행 성공 여부만 봄 | `check_money_rt`: 최근 12시간 안 끝난 실행의 로그 끝 줄 '끝 — … 조회 N 번 · 오류 M' 에서 M > N/2 면 알림 `src:money-rt`(수리 요청 없음 — 지난 시간대는 다시 돌려도 의미 없음). 끝 줄 없는 실행(넘기고 끝남·도는 중)은 건너뜀 — bae3c7e. 러너의 새 gh 가 색 문자 든 로그를 거절해 첫 손 실행이 '확인 불가' → `--allow-escape-sequences`(옛 gh 면 옵션 없이) — 76cabd8 |
| `money/rt.py` · `reach/kis.py` · 조회 간격·호출 수 · 예약 시각 | 그대로 | 수정 없음(do 의 '하지 말 것') |
| theme-rt · stockpat-rt · watch-rt · lead-rt · night-rt | 그대로 | 넣지 않음(수리 쪽 판단: watch-rt 는 모의·실전 두 서버, stockpat 저녁 일괄은 넘기기 꼴이 달라 따로 항목으로 하는 편이 확인이 분명) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 대기열 U-1221-6 | open | done |

- **확인**: 감시 줄 저장소 밖 시험 — 시각을 12/21 16:30 로 맞추면 50717919821(조회 1,698번 중 오류 1,697) 알림 1건, 지금 → 없음. 감시 손 실행 50940217727 성공 '항목 82개 · 열린 문제 1개(run:theme-rt) · 알림 0 · 확인 불가 0'. money-rt.yml YAML 읽기 정상. 장중이라 손 시험 실행은 안 함(한국투자 조회 한도를 도는 수집기와 나눠 씀) — 첫 확인은 오늘 11:58·15:58 실행 로그 첫머리 '한국투자 연결 확인: … 연결됨', 3거래일 money gap_total_s 0 은 매일 점검에서.

- **남은 일**: U-1222-1·U-1222-2 다음 회차. run:theme-rt 는 다시 돈 실행(50919390620 시도 2)이 11:58 뒤 성공하면 감시가 닫음 — 실패하면 다음 회차에서 다시 봄. 같은 꼴(러너가 한국투자에 못 붙음)을 watch-rt·stockpat 저녁에도 막으려면 새 항목 필요(U-1221-6 근거에 적힌 12/21 두 건).

## 2026-12-21 20:49~20:59 KST · upgrade:U-1220-8 · upgrade:U-1221-2 · upgrade:U-1221-3 · 업그레이드 3건

- **열린 요청 5건**(고장 요청 없음 — run:stockpat-rt 는 그 사이 감시가 닫음): U-1220-8(created 12-20 13:16, 승인) · U-1221-2·3(12-21 08:48) · U-1221-4·5(12-21 19:00, 예측 검증단). 한 회차 최대 3건이라 created 순으로 U-1220-8·U-1221-2·U-1221-3 — **U-1221-4(09:10판 그림자 칸)·U-1221-5(08:10판 상태 문구·고가 q50 까닭)는 다음 회차**. by 가 '모의투자 연구소'로 시작하는 항목 없음.

### U-1220-8 · 가지 정리 — 남은 (e) 2개
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ops/branch_clean.json` branches | (b) `lab/20261208-verdict-nobase`(아침 회차에 지움) | (e) `lab/20261207-fo-miss-edge`·`lab/20261207-tick-lag`(main 8c216a3 반영 → 7일 12/21 16:01 지남) — 2f1517b |
| 가지 `lab/20261207-fo-miss-edge` | 있음(7693f5c) | 지움 — branch-clean 50794203464, 보관 태그 `archive/lab/20261207-fo-miss-edge-20261221`(7693f5c) 먼저 |
| 가지 `lab/20261207-tick-lag` | 있음(34f5345) | 지움 — 같은 실행, 보관 태그 `archive/lab/20261207-tick-lag-20261221`(34f5345) 먼저 |
| (c) stockpat-paper · (f) scan-tmp · stockfit-1211 · 자료 가지 | 그대로 | 수정 없음(항목 result 의 '하지 말 것' — scan-tmp 는 사용자 결정 대기) |
| 대기열 U-1220-8 | approved | done |

- **확인**: `ops/out/branch_clean.json` 두 줄 '지움'·태그 이름, `git ls-remote` 에 두 가지 없음·태그 두 개가 지운 끝 커밋을 가리킴, 가지 67 → 65. 앞서 main 외 읽는 곳 grep — 감사 스냅숏(`audit_*.json`)뿐. 이 항목 전체로 지운 가지 4개((a)(b)(d)(e)), 되살리기는 branch-clean restore=<가지 이름>.

### U-1221-2 · 감시 — 작업 없이 30분 넘게 대기(queued)인 실행
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watchdog.py` | queued 를 보는 곳 없음(reach 50693973713 이 12/21 08:20 만든 뒤 08:47 까지 작업 0개였는데 못 봄) | `check_queued`: `actions/runs?status=queued` 가운데 만든 지 30분 넘고 jobs total_count 0 → 수리 요청 `stuck:<워크플로 파일 이름>`(실행 번호·만든 시각·'작업 없이 대기'), 같은 워크플로 여럿이면 '외 N개'. 스스로 취소·다시 돌리지 않음. 다음 감시에서 없으면 닫힘. 목록 실패 → '대기 실행: 확인 불가'만(열린 stuck 요청 그대로) — 655ab66 |
| 다른 감시 줄 · 재시도 규칙 · 카톡 문구 틀 | 그대로 | 수정 없음(do 의 '하지 말 것' — 알림은 기존 '[감시] … · 수리 에이전트에 넘김' 틀 그대로) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |

- **확인**: 저장소 밖 가짜 목록 시험 — 35분·작업 0 → `stuck:reach` 요청 + 카톡 1통 · 10분 → 없음 · 작업 있음 → 없음 · 목록 실패(HTTP 502) → 확인 불가 1·요청 그대로·카톡 0 · 대기 풀림 → 닫힘 + '[감시 해결]'. 실제 목록에 대 봄 → 해당 없음. 감시 손 실행 50794913852 성공 '항목 82개 · 열린 문제 0 · 알림 0 · 확인 불가 0'. `coverage.unwatched` 0 은 다음 ops-audit 에서.

### U-1221-3 · SYSTEM.md 맞추기
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 시험·탐색(일회성) 줄 | src-probe 없음(audit_7d readme_missing ["src-probe"]) | `src-probe`(손으로만·조회만·저장 없음, `ops/src_probe.py` — FRED 대체 출처·한투 금리 확인, 12/20) |
| 「정해진 시각 장치 두 개」 | Worker 가 둘뿐인 것처럼 읽힘 | 문단 더함: Worker 5개(센 근거 `wrangler.toml` 폴더 4 — cfclock·rtrelay·web-gate·ops/hub/worker + ops/wake) — 예약 있는 둘(kospi-wake·kospi-reach-clock) · 요청만 받는 셋(kospi-rt-relay·kospi-web·kospi-ops-hub). 제목은 다른 곳이 부르므로 그대로 |
| 깨우기 대상 | '그 전 13개' 목록 | 34개(`ops/wake/active.json` workflows = `targets.json` 34) 파일 이름 목록 |
| 시스템 표 | X-Ray 줄 없음 | 「X-Ray 신호 검증·입출강도 연구」 줄(`ops/systems.json` xray: xray·xray-study·xray-peak·xray-pred 손으로만 · fut-study 16:27/08:23) |
| 자료 수집 현황 | 144종 | 157종(`datahub/registry.json` datasets 157) |
| `reach/` 절 | 판 기록 log 파일 설명 없음 | `docs/reach/data/log/<날짜>_<판>.json` built("YYYY-MM-DD HH:MM KST") — 읽는 곳 모의투자 연구소 R-50(`paper/core.py`), 꼴을 바꾸거나 빼면 대기열에 연구소 알림 항목 |
| README.md · 코드 · 워크플로 · 화면 | 그대로 | 수정 없음 |

- **커밋**: c1464f3. **확인**: 워크플로 name 이 SYSTEM.md 에 없는 것 0(ops/audit.py 방식으로 모의), 숫자 넷이 근거 파일과 같음(Worker 5 · 깨우기 34 · 자료 157 · X-Ray 워크플로 5). `coverage.readme_missing []` 은 다음 ops-audit 에서.

- **남은 일**: U-1221-4·5 다음 회차. U-1220-8 의 (f) scan-tmp(29.5MB)·(c) stockpat-paper 는 사용자 결정 대기, stockfit-1211 은 연구소 판정 뒤 새 항목.

## 2026-12-21 09:49~09:59 KST · run:stockpat-rt · upgrade:U-1220-7 · upgrade:U-1220-8 · upgrade:U-1221-1 · 종목 패턴 실시간 / 업그레이드 3건

- **열린 요청 6건**: 고장 요청 run:stockpat-rt(먼저) · 업그레이드 U-1220-7·8(created 12-20 13:16) · U-1221-1·2·3(created 12-21 08:48). 한 회차 최대 3건이라 created 순으로 U-1220-7·U-1220-8·U-1221-1 — U-1221-2(queued 감시)·U-1221-3(SYSTEM.md)은 다음 회차. by 가 '모의투자 연구소'로 시작하는 항목 없음(U-1221-3 은 '업그레이드 에이전트(매일) · 모의투자 연구소(공조)').

### run:stockpat-rt · 종목 패턴 실시간 실패(12/18 20:00) — 닷새째 열림
- **문제·원인**: 그대로 — 실행 50244303624 의 GitHub 러너 종료. 오늘(월) 08:01 실행 50692067667(workflow_dispatch, 정시 시계)이 지금 도는 중(in_progress) — 새 실패 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `stockpat-rt.yml` · `stockpat/` 코드 | 그대로 | 수정 없음(고칠 코드 없음) |
| 다시 돌리기 | — | 하지 않음(오늘 실행이 도는 중) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `run:stockpat-rt` | 열림 | 열림 — 50692067667 이 성공으로 끝나면 감시가 닫음 |

### U-1220-7 · Cloudflare 하루 사용량 날짜별 파일·80% 알림
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `web-gate/usage.py` | 로그에만 찍음(push·손 실행, 또는 배포 실행이면서 UTC 0~3분) | `--file docs/ops/data/cf_usage.json`: 어제(UTC) final 줄이 없으면 UTC 00:10 뒤 첫 실행이 읽어 `{date,total,by_worker,final,at}` 한 줄(최근 60일). 오늘 값은 5만을 넘은 뒤 1만 단위가 바뀔 때만(final=false). 적을 것도 `--print` 도 없으면 Cloudflare 를 부르지 않음. 로그 줄·80% `::warning::` 그대로 |
| `.github/workflows/web-gate.yml` 사용량 단계 | `if:` push·손 실행·배포한 실행만 | `if: always()` — 모든 실행에서 돌고, 파일이 바뀐 때만 커밋·4번 재시도 push(git 이름 설정 — 첫 실행 50703734981 이 rebase 이름 없음으로 못 올려 296bba3 로 고침) |
| `watchdog.py` | Cloudflare 감시 없음 | `cf:usage`(알림만, 수리 요청 없음): 어제·오늘(UTC) total ≥ 80,000 이면 'Cloudflare 요청 하루 N — 한도 10만의 N%' |
| Worker 코드·관문 동작·cron·비밀값·총괄 웹판 화면 | 그대로 | 수정 없음(do 의 '하지 말 것') |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(자료 파일만 docs/ops/data 에 더함) |

- **커밋**: 152ecd2 · 296bba3.
- **확인**: 가짜 Cloudflare 응답 시험 9경우(00:05 기다림·00:30 어제 적음·이미 있으면 API 0번·오늘 4천/5만7천 그대로·5만5천·8만1천 적음·다음 날 중간값 줄을 최종으로 바꿈·--file 없으면 옛 동작) · 감시 시험(없음·19%·어제 85,000·오늘 81,000·그제 95,000 — 8만 이상인 어제·오늘만 알림). web-gate push 실행 50704006426 성공 → 5aebbc8 `cf_usage.json` 첫 줄 **2026-12-20 합계 8,223**(kospi-web 5,807 · kospi-wake 1,452 · kospi-rt-relay 610 · kospi-reach-clock 335 · kospi-ops-hub 19 — 합 = total). 감시 손 실행 50704247592 성공 · 확인 불가 0 · 알림 0.
- **남은 확인(check)**: 12/24 무렵 줄 3개 이상(주말 포함)·사용량 커밋 하루 1번.

### U-1220-8 · 가지 정리 — 이번 회차 (b) 만
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ops/branch_clean.json` branches | (a)·(d)(12/20 대화에서 지움) | (b) `lab/20261208-verdict-nobase` 하나(판정 12/13 접음 → 7일 12/20 18:37 지남) |
| 가지 `lab/20261208-verdict-nobase` | 있음(2ebccf1) | 지움 — branch-clean 50703780067, 보관 태그 `archive/lab/20261208-verdict-nobase-20261221`(2ebccf1) 먼저, `ops/out/branch_clean.json` '지움'(03a420f) · `git ls-remote` 에 가지 없음, 태그 있음 · 가지 68 → 67 |
| (e) `lab/20261207-fo-miss-edge`·`lab/20261207-tick-lag` | 있음 | 그대로 — 7일이 12/21 16:01 에 차서 다음 회차 |
| (c) stockpat-paper · (f) scan-tmp · stockfit-1211 · 자료 가지 | 그대로 | 수정 없음(항목 result 의 '하지 말 것') |
| 대기열 U-1220-8 | approved | approved 그대로(result 에 (b) 결과 덧붙임) — (e) 뒤 done |

### U-1221-1 · 올리기 실패를 숨기던 반복 5곳 · KIS 빈 응답 까닭
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach.yml` 저장 | `for i in 1 2 3 4; do git pull -q --rebase && git push -q && break \|\| sleep 10; done` — 4번 다 실패해도 성공, 멈춘 rebase 그대로 | `git pull -q --rebase -X theirs && git push -q && exit 0; git rebase --abort; sleep 10` 4번, 다 안 되면 `::error::장중 도달 확률을 올리지 못함` · exit 1 |
| `reach-night.yml` · `reach-bars.yml`(5곳) | 같은 꼴 | `-X theirs` **없이** 같은 꼴 — 판을 저장하면 `reach/intra.py _redraw()` 가 다른 워크플로와 같이 쓰는 `docs/reach/data/path.json`·`path_log` 를 다시 그려 '그 워크플로 계산 결과뿐'이 아님(reach-bars 는 path.py --draw 도) |
| `judge.yml` · `lab-ledger.yml`(main 웹판 자료 한 곳) | 같은 꼴 | `-X theirs` 없이 같은 꼴(lab-ledger 의 lab-data 가지 push 는 다른 꼴이라 그대로) |
| `reach/live.py` night_from_kis | 두 요청 모두 빈 응답이면 '받은 0+0개'만 | 끝에 ` · 응답 ①rt_cd/msg_cd/msg1 N초 ②…` (값·식·--wait 12·KIS 요청 수·160자 자르기 그대로) |
| 06:50판 계산식·정시 시계 SLOTS·화면·카톡 | 그대로 | 수정 없음(do 의 '하지 말 것') |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |

- **커밋**: faed021.
- **확인**: 저장소 밖 시험(맨 저장소 + 두 복제) — ① 같은 pre.json 을 다르게 바꾼 두 커밋: 나중 것(상태 정상)이 남고 앞 커밋의 다른 파일 변경도 보존, 종료 0 ② 원격 pre-receive 거부: 4번 뒤 `::error::` · 종료 1 ③ `-X theirs` 없는 꼴 충돌: rebase 되돌린 뒤 종료 1(rebase 진행 중 아님). 가짜 KIS 응답: 빈 응답 둘 → why 114자에 ①0/MCA00000 ②1/EGW00133 와 초, 봉이 있는 경우는 전과 같음. 다섯 파일 YAML 읽기 정상.
- **남은 확인(check)**: 12/22(화) 06:31 reach 성공 · 12/28(월) 06:31~08:59 '올리지 못함' 0(12/29 매일 점검).

### 보기만 한 것(요청 밖, 고치지 않음)
- U-1221-2 가 걱정한 일이 오늘 실제로 생김: 08:20 '정시 시계 pre?' 실행 50693973713 이 09:00:29 에야 작업을 시작해 09:01 에 `docs/reach/data/pre.json` 을 덮어씀(built '2026-12-21 09:00 KST', 상태 정상 — 판 쓰는 시각 08:59 뒤). 검증단 '늦은 계산'·모의투자 연구소 R-50 '늦은 판'에 걸릴 수 있음. 감시 줄은 U-1221-2(다음 회차)에서 넣음.
- 같은 '실패해도 성공' 반복(`|| sleep 10; done`)이 do 밖 14개 워크플로에 남아 있음(paper-long·watchdog·theme-map·stockpat·theme·money·paper·audit·fut-study·intraday-flow·night-rt·fo-dashboard·watch-rt·lead) — 이번 do 범위가 아니라 그대로.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 수리 요청 `upgrade:U-1220-7` · `upgrade:U-1221-1` | 열림 | `ops/upgrade_queue.json` 그 항목 done — `ops-sync` 가 뺌 |
| 수리 요청 `upgrade:U-1220-8` | 열림 | 열림 — (e) 가 남음(12/21 16:01 뒤) |
| 수리 요청 `upgrade:U-1221-2·3` | 열림 | 열림 — 다음 회차(한 회차 3건) |

## 2026-12-20 20:49~21:03 KST · run:stockpat-rt · upgrade:U-1220-3 · upgrade:U-1220-5 · upgrade:U-1220-6 · 종목 패턴 실시간 / 업그레이드 3건

- **열린 요청 6건**: 고장 요청 run:stockpat-rt(먼저) · 업그레이드 U-1220-3·5·6·7·8(모두 created 12-20 13:16, 대기열 순서). 한 회차 최대 3건이라 U-1220-3·5·6 만 함 — U-1220-7(Cloudflare 사용량)·U-1220-8(가지 정리 남은 몫)은 다음 회차. 모의투자 연구소 항목 없음.

### run:stockpat-rt · 종목 패턴 실시간 실패(12/18 20:00) — 나흘째 열림
- **문제·원인**: 그대로 — 실행 50244303624 의 GitHub 러너 종료. 아침 회차 뒤 stockpat-rt 실행 없음(일요일), 새 실패 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `stockpat-rt.yml` · `stockpat/` 코드 | 그대로 | 수정 없음(고칠 코드 없음) |
| 다시 돌리기 | — | 하지 않음(지난 시간대 · 주말) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `run:stockpat-rt` | 열림 | 열림 — 12/21(월) 08:01 실행이 성공하면 감시가 닫음 |

### U-1220-3 · 연휴·늦은 개장 날 감시 거짓 경보 2곳
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watchdog.py` stale:stocks | `max_h=80`(주말만 넘김 — 12/24 저녁→12/28 저녁 96시간, 12/30→1/4 120시간이면 거짓 '멈춤') | `max_h=128`(다른 age 줄과 같음) · 날짜·이유 주석 |
| 128 미만 age 줄(ai 30 · ai-board 30 · kis-token 30 · usk 40) | 그대로 | 수정 없음 — ai-board·kis-token 은 매일 예약, usk 는 평일 예약(휴장일 확인 없이 돎)·주말 시간 뺌이라 휴장일에도 갱신됨 |
| `watchdog.py` check_rt 시작 | 거래일 09:10 고정 | `rt_start()`: `pkg/holidays_kr.json` short_sessions 날은 (deriv_open·open 이른 시각 + 10분) — 2027-01-04 09:55 · 11/19 꼴 10:10, 그 밖 09:10 |
| `cfclock/worker.js` rtCheck | 평일 09:09~15:27 고정(휴장일 표 안 읽음) | 휴장일 표·short_sessions 를 배포 때 묶어 넣음(`import … holidays_kr.json` — 3분마다 GitHub 에서 읽지 않음). 휴장일 '장중 아님(휴장일)', 늦은 개장일은 같은 식(`rtStart`)으로 시작 |
| `.github/workflows/cfclock-deploy.yml` paths | `cfclock/**` · 자기 파일 | + `pkg/holidays_kr.json`(표가 바뀌면 다시 배포) |
| `cfclock/test.mjs` | — | 12/25 10:00 복구 안 함 · 1/4 09:20 복구 안 함 · 1/4 10:05 감시(복구 1) · 12/21 09:09 평소대로 감시 |
| 복구 횟수·간격·SLOTS·cron·카톡 문구·nightCheck·수집기 | 그대로 | 수정 없음(do 의 '하지 말 것') |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |

- **커밋**: c4fd2c8.
- **확인**: `node test.mjs` — 고치기 전과 비교해 기존 줄 결과 모두 같음, 새 줄 4개 기대대로. `wrangler deploy --dry-run` 으로 표가 묶여 들어감을 확인(1/4 줄·deriv_open). cfclock-deploy 50621461481 성공(Uploaded·Deployed). `watchdog.py` rt_start: 1/4 09:55 · 11/19 10:10 · 12/21 09:10, 12/25 trading_day False.
- **남은 확인(check)**: 12/28 04:37~20:37·1/3~1/4 감시에 stale:stocks 없음 · 1/4 09:09~09:54 rt-test 'relay' 복구 0번·'지금판 멈춤' 카톡 0통(1/5 점검).

### U-1220-5 · 점검 숫자(ops/audit.py) 빈틈 2개
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 시간 제한에 끊긴 실행 | 결론 'cancelled' 라 SKIP — 실패·성공률에서 빠짐 | `mark_timed_out()`: 1분 넘게 돈 취소 실행 가운데 그 워크플로 가장 짧은 작업 제한(없으면 360분)−1분 이상 돈 것만(시간 초과면 반드시 그만큼 돎 — 빠뜨림 없이 확인 수만 줄임) 작업 주석에 'exceeded the maximum execution time' 이 있으면 `timed_out`(실패). 기본 가지가 아닌 실행은 1분 조건만. summary 에 `timed_out`·`timed_out_check` |
| 실행 목록 1,000 한도 | 하루 구간이 닿으면 반으로 한 번만 | 1,000 아래가 될 때까지 되풀이해 반으로(가장 작게 15분). 그래도 닿거나 total_count > 받은 수면 errors 에 'N번 빠짐' |
| `.github/workflows/ops-audit.yml` | permissions contents·actions | + `checks: read`(주석 읽기만 — 실행 토큰이 주석 API 를 읽는 데 필요해 한 줄 더함) |
| 성공률 식의 다른 부분·분류·최신성·예약 지킴률 · watchdog.py 30분 기준 | 그대로 | 수정 없음(do 의 '하지 말 것') |

- **커밋**: ffe0d3f(+ ops/trigger.txt 09ce2d3 로 다시 돌림).
- **확인**: 가짜 구간 시험(분당 0.5·1.4·3개 누락 0, 70개면 '빠짐' 적힘, 목록만 돌려주는 옛 꼴도 동작) · 실제 7일 취소 실행 후보 7건 확인 8초. ops-audit 50621722699 성공(약 6분, 제한 20분): `errors` [] · `summary.timed_out` 1(usx 50423658323 — usx by_result timed_out 1) · 선물옵션 failures 1 · unwatched 0. 실행 수 7,866(창이 12:21 → 20:54 로 옮겨 7,884 와 바로 비교는 안 됨, 12/17 구간 '일부 빠짐' 줄은 없어짐).

### U-1220-6 · 성공으로 끝나 감시에 안 걸리는 수집 실패 2곳
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 미국 돈의 흐름 항목 실패 | 감시 없음(화면을 열어야 앎) | `src:money-us`(수리 요청): `docs/money-us/data/money_us.json` delayed 가운데 '확인 불가', 또는 stale 이면서 마지막으로 받은 때(`collected`)가 24시간 넘은 항목. `fail_at` 은 실패할 때마다 새로 적혀 처음 실패 시각이 남지 않아 `collected` 로 잼 |
| 실시간·선물 원문 릴리스 | 감시 없음 | `stale:rtrec`·`stale:futrec`(알림만): 어제가 거래일이면 08:40 뒤 `rtrec-YYYY-MM` 에 `un_<어제>_*`, `futrec-YYYY-MM` 에 `fx_<어제>_*` 가 있는지 자산 이름만 봄(내용 안 받음). 휴장일 다음 날·08:40 전은 앞 상태 유지 |
| 수집기·워크플로 올리기 단계·깨우기 대상·카톡 틀·기존 감시 줄 | 그대로 | 수정 없음(do 의 '하지 말 것') |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |

- **커밋**: f1f8035.
- **확인**: 시험(저장소에 안 올림) — 지금 7개 ok → 없음 · 한 항목 stale·collected 49시간 전 → 알림 글 · 4시간 전 → 없음 · '확인 불가' → 알림 · 12/18·12/19 09:00 원문 있음 · 12/19 08:00·12/20·12/26 안 봄 · 릴리스가 아직 없는 달(1/5) → 알림. 감시 손 실행 50621894714 성공('확인 불가 0개', 새 열림 0) · ops-audit unwatched 0.
- **남은 확인(check)**: 12/22 08:40 뒤 감시에서 12/21 원문 '있음'.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 수리 요청 `upgrade:U-1220-3·5·6` | 열림 | `ops/upgrade_queue.json` 그 항목 done — `ops-sync` 가 뺌 |
| 수리 요청 `upgrade:U-1220-7·8` | 열림 | 열림 — 다음 회차(한 회차 3건) |

## 2026-12-20 09:49~10:00 KST · run:stockpat-rt · src:ai · upgrade:U-1219-3 · upgrade:U-1220-1 · 종목 패턴 실시간 / AI 경고판 수집 일부 실패 / 업그레이드 2건

- **열린 요청 4건**: 고장 요청 run:stockpat-rt · src:ai(먼저) · 업그레이드 U-1219-3(대시보드 연구소, created 12-19 22:46) · U-1220-1(created 12-20 08:40) — 둘 다 위험 낮음. 모의투자 연구소 항목 없음.

### run:stockpat-rt · 종목 패턴 실시간 실패(12/18 20:00) — 나흘째 열림
- **문제·원인**: 그대로 — 실행 50244303624 의 GitHub 러너 종료(20:00:22). 어제 저녁 회차 뒤 stockpat-rt 실행 없음(주말), 새 실패 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `stockpat-rt.yml` · `stockpat/` 코드 | 그대로 | 수정 없음(고칠 코드 없음) |
| 다시 돌리기 | — | 하지 않음(지난 시간대 · 주말) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `run:stockpat-rt` | 열림 | 열림 — 12/21(월) 08:01 실행이 성공하면 감시가 닫음 |

### src:ai · AI 경고판 원자료 5개 못 받음 → U-1220-1 로 진단
- **문제**: FRED 5개(hy_oas·us10y·us_unemp·ramp_q·elec_cpi) 이틀째 '이번 수집 실패 — 직전 값 유지'(12/20 06:41 50543297775 · 07:32 50548386348 도 403).
- **원인**: 아래 U-1220-1 시험으로 머리글 문제가 아님을 확인 — 머리글 없이·저장소 UA 모두 403, 브라우저 UA 는 응답 끊김. GitHub 러너 IP 거부로 보임. 코드로 고칠 수 없음(출처·비밀값 변경은 U-1220-2 사용자 결정).
- **잃은 것**: hy_oas·us10y 12/18(금) 값 못 받음 — 화면은 12/17 값 그대로, 추정 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 출처·주소·API 키 | 그대로 | 수정 없음(U-1220-2 결정 필요) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `src:ai` | 열림 | 열림 — FRED 가 다시 받아 주거나 출처를 바꿔야 닫힘 |

### U-1219-3 · 정시 시계 'pm?' 이 늦은 오전 예비를 오후 작업으로 셈
- **문제**: 12/18 08:45 오전 예비 예약(50211966292)이 181분 늦게 11:46 에 생겨 'am' 줄에서 queued — 12:02 'pm?' 확인이 생긴 시각 [11:30,15:50) 만 보고 오후 작업으로 세어 오후 수집이 12:15(50215713521)에 출발, 교대 빈틈 682초.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `cfclock/worker.js` flowRunning | 오늘 [from,to) 에 생긴 intraday-flow 실행이 queued·in_progress·waiting·pending 이면 '진행 중' | 같은 조건에 더해 그 몫만 셈: 이름이 `정시 시계 <am\|pm>` 인 실행, 또는 event schedule 이면서 in_progress 인 실행(queued schedule 은 안 셈). act() 가 part 를 넘김 · 날짜·이유 주석 |
| `cfclock/test.mjs` | 08:02·08:13 '진행 중' 줄의 가짜 실행에 이름·event 없음 | 그 가짜 실행에 실제처럼 `event workflow_dispatch`·`intraday-flow · 정시 시계 am` 을 붙임(결과 그대로) + 12/18 꼴 등 5줄 |
| 시계 시각표(SLOTS) · cron(`wrangler.toml`) · 수집 코드 · 판 계산 | 그대로 | 수정 없음(do 의 '하지 말 것') |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `upgrade:U-1219-3` | 열림 | `ops/upgrade_queue.json` 의 그 항목 done — `ops-sync` 가 뺌 |

- **커밋**: 고침 148302f.
- **확인**: `node --check` 통과 · `node test.mjs` — 고치기 전과 비교해 기존 줄 결과 모두 같음, 새 줄: 12:02 + 11:46 queued 예약(+도는 중인 오전 정시 시계) → pm 요청 나감 · 12:15 정시 시계 pm 도는 중 → 요청 없음 · 12:02 제때 온 오후 예약 in_progress → 요청 없음 · 12:15 queued 예약만 → pm 요청 · 08:13 이름 pm 실행만 → am 요청. Worker 배포 cfclock-deploy 50561588152 성공(push).
- **남은 확인(다음 평일·감시)**: check — 늦은 오전 예비가 11:30~12:02 에 생기는 날에도 '정시 시계 pm' 이 12:02 에 생기는지, 연구소 수집 재기의 12:00 무렵 끊김이 평소 꼴(96~120초)인지. 그런 날이 없으면 test.mjs 의 12/18 줄로 확인한 것으로 갈음.

### U-1220-1 · FRED 403 — 머리글만 바꿔 받아 보기
| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ai_feed.py` fred() 받기 | `get(ua=None)` — 머리글 없이 3번(3·6·9초 쉼), 403 에도 다시 시도(항목마다 약 45초) | `fred_get()`: (가) 머리글 없이 → (나) `kospi-dashboard-ai-feed/1.0 (+저장소 주소)`·`Accept: text/csv` → (다) 파일 맨 위 브라우저 UA 차례로. 403 은 쉬지 않고 다음 머리글로, 403 이 아닌 오류는 지금처럼 3번. 처음 성공한 머리글을 나머지 FRED 항목에 먼저 씀, 첫 항목에서 셋 다 안 되면 나머지는 (가) 한 번씩. 로그 'FRED 머리글 <가\|나\|다> 로 받음' 또는 '모두 거부/모두 안 됨' 한 줄 |
| 주소·params·항목·출처 표기 · 야후·Twelve Data · `dashboard_collect.py` · `docs/ai/data` · 경계값 · 화면 · 카톡 | 그대로 | 수정 없음(do 의 '하지 말 것') |
| 수리 요청 `upgrade:U-1220-1` | 열림 | `ops/upgrade_queue.json` 의 그 항목 done — `ops-sync` 가 뺌 |

- **커밋**: 고침 ac15ccf.
- **확인**: py_compile 통과 · 가짜 응답으로 경우 4가지 시험(모두 403 / 나만 성공 / 다 끊김 / 가 정상 — 호출 순서·로그 기대대로) · `ai-board` 손 실행 50561728820(09:52, 성공): 로그 'FRED 머리글 3가지 모두 안 됨 — 가: 403 · 나: 403 · 다: ReadTimeout' · FRED 5개 여전히 실패, 직전 값 유지(바뀐 값 0) · wti·sox_dd·crwv_px 정상('완료: 3/8 정상').
- **걸린 시간**: 2~5번째 FRED 항목 약 8~9초(전 약 45초). 첫 항목은 (다) 브라우저 UA 가 응답을 끊어 시간 초과 3번(20초씩)이라 약 98초 — FRED 전체로는 약 225초 → 약 130초. 403 응답 자체가 한 번에 약 9초 걸림(FRED 쪽 지연).
- **결론**: 머리글로는 풀리지 않음 — IP 거부로 보임. U-1220-2 결정 필요(출처 바꾸기).

- **남은 일(사용자 결정 필요, 고치지 않음)**: U-1220-2(대기열 needs_approval) — ① FRED 공식 API(무료 키, 새 비밀값) ② 10년물 = 미 재무부, 실업률·전기요금 CPI = BLS 로 일부만 바꾸기 ③ 그대로 직전 값 유지. 이번 시험으로 '머리글 문제' 가능성은 지워졌습니다.

## 2026-12-19 20:48~20:55 KST · run:stockpat-rt · src:ai · 종목 패턴 실시간 / AI 경고판 수집 일부 실패

- **열린 요청 2건**: 둘 다 오늘 아침 회차(09:49)에 본 것과 같은 요청. 업그레이드·모의투자 연구소 항목 없음.

### run:stockpat-rt · 종목 패턴 실시간 실패(12/18 20:00) — 사흘째 열림
- **문제·원인**: 그대로 — 실행 50244303624 의 GitHub 러너 종료(20:00:22). 아침 회차 뒤 stockpat-rt 실행 없음(토요일), 새 실패 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `stockpat-rt.yml` · `stockpat/` 코드 | 그대로 | 수정 없음(고칠 코드 없음) |
| 다시 돌리기 | — | 하지 않음(지난 시간대 · 주말) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `run:stockpat-rt` | 열림 | 열림 — 12/21(월) 08:01 실행이 성공하면 감시가 닫음 |

### src:ai · AI 경고판 원자료 5개 못 받음 — 하루 종일 이어짐
- **문제**: FRED 계열 5개(hy_oas·us10y·us_unemp·ramp_q·elec_cpi)가 여전히 '이번 수집 실패 — 직전 값 유지'.
- **원인**: FRED(`fred.stlouisfed.org/graph/fredgraph.csv`)의 `403 Forbidden` 이 이어짐. 아침 뒤 실행 2번도 5개 모두 403 — 16:13 push 실행 50458555430 · 19:32 push 실행 50476710599(둘 다 실행은 성공, "완료: 3/8 정상"). 07:39 부터 4번 잇달아(새 러너 포함) 같은 거부라 일시 오류로 보기 어려움. 코드(`ai_feed.py` fred(), 기본 헤더) 바뀐 것 없음. 이 작업 공간에서도 같은 주소가 403(망 제한일 수 있어 근거로 쓰지 않음).
- **잃은 것**: 12/18(금) 미국 하이일드 스프레드·10년물 금리 값을 아직 받지 못함 — 화면은 12/17 값 그대로(추정으로 채우지 않음). us_unemp·elec_cpi(11월)·ramp_q(3분기)는 새 발표 전이라 잃은 것 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ai_feed.py` · `.github/workflows/ai-board.yml` | 그대로 | 수정 없음(고장난 코드 없음 — 받는 곳이 거부. 다른 출처·API 키로 바꾸는 것은 출처·비밀값 변경이라 사용자 결정) |
| 다시 돌리기 | — | 하지 않음(아침 손 실행도 403, 같은 결과가 뻔함) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `src:ai` | 열림 | 열림 — FRED 가 다시 받아 주면 다음 수집(12/20 06:41 등)에서 감시가 닫음 |

- **남은 일(사용자 결정 필요, 고치지 않음)**: 아침과 같은 고를 길 — ① FRED 공식 API(api.stlouisfed.org, 무료 키 — 새 비밀값)로 바꾸기 ② 키 없는 공식 출처로 일부만 바꾸기(10년물 금리 = 미 재무부 일별 금리, 실업률·전기요금 CPI = BLS. 하이일드 스프레드·Ramp AI Index 는 FRED 밖에 없음) ③ 그대로 두고 직전 값 유지(하이일드·10년물이 날마다 하루씩 묵음).

## 2026-12-19 09:49~10:05 KST · run:stockpat-rt · src:ai · upgrade:U-1219-1 · 종목 패턴 실시간 / AI 경고판 수집 일부 실패 / 업그레이드 U-1219-1 · 장중 도달 확률

- **열린 요청 3건**: 고장 요청 run:stockpat-rt · src:ai(먼저) · 업그레이드 U-1219-1(위험 낮음). 모의투자 연구소 항목 없음.

### run:stockpat-rt · 종목 패턴 실시간 실패(12/18 20:00) — 이틀째 열림
- **문제·원인**: 어제 회차(12/18 20:49)에 본 그대로 — 실행 50244303624 의 GitHub 러너가 20:00:22 에 꺼짐(코드·비밀값 고장 아님). 그 뒤 stockpat-rt 실행은 늦게 와 스스로 취소한 예약 실행 2개(50262266606 · 50305551440)뿐, 새 실패 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `stockpat-rt.yml` · `stockpat/` 코드 | 그대로 | 수정 없음(고칠 코드 없음) |
| 다시 돌리기 | — | 하지 않음(지난 시간대 · 주말) |
| 수리 요청 `run:stockpat-rt` | 열림 | 열림 — 12/21(월) 08:01 실행이 성공하면 감시가 닫음 |

### src:ai · AI 경고판 원자료 5개 못 받음
- **문제**: `out/ai_feed.csv` 에서 FRED 계열 5개(hy_oas·us10y·us_unemp·ramp_q·elec_cpi)가 '이번 수집 실패 — 직전 값 유지'.
- **원인**: FRED(`fred.stlouisfed.org/graph/fredgraph.csv`)가 GitHub 러너에 `403 Forbidden` 을 돌려줌. 07:23 깨우기 실행 50401072458 까지는 정상(5개 06:42·07:08 받음), 07:39 push 실행 50403469492 부터 5개 모두 3번씩 403. 이번 회차에 손으로 한 번 돌린 50421606513(09:55, 새 러너)도 똑같이 403 — 일시 오류가 아니라 FRED 쪽 거부가 이어지는 중. 야후·Twelve Data 3개는 정상. 코드(`ai_feed.py` fred()) 바뀐 것 없음.
- **잃은 것**: 없음(지금까지). 남은 값의 기준일 hy_oas·us10y 12-17 · us_unemp·elec_cpi 11월 · ramp_q 3분기 — 07:08 에 받은 최신값 그대로, 추정으로 채운 값 없음. 주말이라 새 FRED 값이 나와도 월요일 전에는 거의 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ai_feed.py` · `.github/workflows/ai-board.yml` | 그대로 | 수정 없음(고장난 코드 없음 — FRED 403. 이 세션에서는 FRED 에 닿을 수 없어 받는 길을 바꿔 시험할 수 없음) |
| 다시 돌리기 | — | `ai-board` 손 실행 1번(50421606513, 성공 · FRED 5개는 여전히 403) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `src:ai` | 열림 | 열림 — FRED 가 다시 받아 주면 다음 수집(12/20 06:41 등)에서 감시가 닫음 |

- **남은 일(사용자 결정 필요, 고치지 않음)**: 내일 아침 수집도 403 이면 FRED 가 GitHub 러너를 막은 것으로 보입니다. 고르실 길 ① FRED 공식 API(api.stlouisfed.org, 무료 키 — 새 비밀값 필요)로 바꾸기 ② 그대로 두고 직전 값 유지(값이 점점 묵음). 비밀값·출처 변경이라 손대지 않았습니다.

### U-1219-1 · 2027-01-04 개장 10:00 줄 넣기
- **문제**: KRX·넥스트레이드 12/17 발표(1/4 정규장 10:00~15:30·파생 09:45·NXT 프리마켓 없음)가 `pkg/holidays_kr.json` short_sessions 에 없어 1/4 09:10·10:00판이 개장 전 값으로 채점될 상황.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `pkg/holidays_kr.json` short_sessions | 1줄(2026-11-19 수능) | 2줄 — 끝에 do 그대로의 2027-01-04 줄(date·weekday 월요일·name·open 10:00·close 15:30·deriv_open 09:45·nxt_premarket false·note·source). 들여쓰기 2·ensure_ascii=False 그대로 |
| holidays·covers · `judge/daily.py`·`reach/dash_export.py`·`docs/reach/index.html` 코드 · criteria · cron · 카톡 | 그대로 | 수정 없음(do 의 '하지 말 것') |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 화면 코드 수정 없음(파일 한 줄로 1/4 표시가 켜짐) |
| 수리 요청 `upgrade:U-1219-1` | 열림 | `ops/upgrade_queue.json` 의 그 항목 done — `ops-sync` 가 뺌 |

- **커밋**: 고침 70ea080.
- **확인**: json 읽힘 · short_sessions 2줄 · `judge/daily.py`·`reach/dash_export.py` 의 late_open() 을 저장소 사본에서 그대로 실행 → {'2026-11-19': '10:00(1시간 늦음)', '2027-01-04': '10:00(1시간 늦음)'} · 웹판 LATE 식(node)도 같은 값. 화면·채점 실제 확인은 followups 2027-01-05 줄.
- **알아 두실 것**: 이 세션에서 보도 두 곳 원문을 다시 열지는 못했습니다(읽기 권한 거절). 웹 검색으로는 매년 첫 거래일 10:00 개장(2026-01-02 도 같음)만 확인 — 날짜·시각은 업그레이드 에이전트가 적은 근거를 따랐습니다.

## 2026-12-18 20:49~20:56 KST · run:stockpat-rt · upgrade:U-1218-2 · 종목 패턴 실시간 / 업그레이드 U-1218-2 · 장중 도달 확률

- **열린 요청 2건**: 고장 요청 run:stockpat-rt(먼저) · 업그레이드 U-1218-2(위험 낮음, 예측 검증단). 모의투자 연구소 항목 없음.

### run:stockpat-rt · 종목 패턴 실시간 실패(12/18 20:00)
- **문제**: 저녁 시간대 실행 50244303624(stockpat-rt · 깨우기, 15:58:54 시작)가 failure.
- **원인**: 코드·비밀값 고장 아님. 20:00:22 에 GitHub 러너가 꺼짐(로그 "The runner has received a shutdown signal") — 계획한 끝(20:02)보다 2분 일찍 「받기 → 계산 → 중계」가 cancelled, 그 뒤 「저장」 단계(always)도 돌지 못함. 그 전까지 중계는 정상(15:59~18:57 400번 보냄, 18:04~18:12 연결 끊김 4번은 스스로 이어 감). 지난 12/12~12/18 깨우기 실행 14번 중 첫 실패.
- **잃은 것**: 저녁 시간대 마지막 값(`docs/stockpat/data/last.json`, 중계에 못 붙는 화면용)이 main 에 올라가지 않음. 실시간 추정 기록(rt/, 09:30~15:20)은 낮 실행 50213563810 이 이미 저장 — 잃은 것 없음. 지난 시각의 중계 값이라 다시 돌려도 되살릴 수 없고 추정으로 채우지 않음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `stockpat-rt.yml` · `stockpat/` 코드 | 그대로 | 수정 없음(고칠 코드 없음 — GitHub 러너 종료) |
| 다시 돌리기 | — | 하지 않음(20:02 시간대가 지남, 감시 설정도 rerun False) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `run:stockpat-rt` | 열림 | 열림 — 다음 예약 실행(12/21 월 08:01)이 성공하면 감시가 스스로 닫음. 감시는 손으로 돌리지 않음(지금 돌려도 닫히지 않음) |

### U-1218-2 · 12/18 아침 장중 판 시세 받기 실패
- **문제**: 08:10판 NXT 프리마켓 0종목·08:44 늦게 계산, 08:50·09:10판 현물·선물 시가 없음, 10:00판 현물·선물 시세 없음.
- **원인**: 오전 intraday-flow 실행 50178991901(정시 시계 am, 08:02~12:13)의 러너가 `openapi.koreainvestment.com:9443` 에 처음부터 끝까지 연결하지 못함 — 끝 기록 "24행 · 호출 856 · 오류 856", 모든 응답 `ConnectTimeout`. 토큰은 보관함 것(만료 12-19 06:07)이라 토큰 문제 아님. 실시간 중계(`reach/rt.py`)도 08:03 시작 때 /oauth2/Approval 연결 시간 초과로 죽음. 같은 시각 다른 러너의 stockpat-rt(50178934754)는 한국투자 호출 1740번 중 오류 1 — 러너 한 대의 연결 문제. 08:10판은 호출마다 시간 초과를 기다리느라 08:44 에 계산됨. intraday-flow 기록(meta.json) 11/26~12/18 중 처음(오후 작업은 정상 1858행).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/intraday-flow.yml` 「수집」 | 시작하자마자 수집 — 러너가 한국투자에 못 붙어도 4시간 내내 그대로 | 맨 앞에 `python reach/netcheck.py --tries 4`(TCP 연결만, API 호출·키 없음, 1분 남짓). 안 되면 am/pm 은 `gh workflow run intraday-flow.yml -f part=$P -f moved=yes` 로 새 러너에 한 번만 넘기고 이 실행은 수집 없이 성공으로 끝남. moved=yes·test 는 넘기지 않고 경고만 남기고 그대로 수집. 입력 `moved` 추가 · 이 단계에 `GH_TOKEN` |
| `reach/netcheck.py` | 없음 | 새 파일 — 연결 시험 4번(10초 제한·8초 쉼), 되면 0 · 안 되면 1 |
| `reach/flow.py` 판 상태 | '받지 못함'만 적힘(까닭 없음) | `note_cause`: 판 상태에 '받지 못함'이 있으면 '까닭: 한국투자 조회 실패 — 이 판 계산 중 호출 N번 중 오류 M번(마지막 오류 …)'(모두 실패면 '러너 연결 문제 의심'), 오류가 없으면 '값이 비어 옴'을 한 줄 덧붙임. 판 파일과 같은 계산의 기록(log/)의 status 만 고침. 08:10·08:50·10:00·13:00·14:50·15:40판(run_board)과 09:10판(작업 전체 수) |
| `reach/kis.py` | 오류 글을 남기지 않음 | `last_err` 에 마지막 오류 글만 기억(호출·재시도·쉼 동작 그대로) |
| 판의 모형·확률 계산 · KIS 호출 간격 · cron · `reach/rt.py` | 그대로 | 수정 없음(do 의 '바꾸지 않음') |
| 12/18 지난 판 파일 | 그대로 | 수정 없음(지난 값을 다시 계산·추정하지 않음) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(상태 글 한 줄만 늘어남 — 화면 코드는 그대로) |
| 수리 요청 `upgrade:U-1218-2` | 열림 | `ops/upgrade_queue.json` 의 그 항목 done — `ops-sync` 가 뺌 |

- **커밋**: 고침 c796d21.
- **확인**: py_compile 통과 · YAML 읽기 정상 · 시험 실행 50289800835(part=test, 1분) 성공 — "한국투자 연결 확인 … 연결됨(1번째, 0.2초)" → 수집 9행 · 호출 124 · 오류 1 · `note_cause` 를 12/18 판 복사본으로 시험(10:00판에 까닭 한 줄 · 두 번 불러도 한 줄 · 정상 판·다른 계산의 기록은 그대로). 연결 실패 → 새 러너로 넘기는 길은 실제 실패 러너가 없어 GitHub 에서 시험하지 못함(로컬에서 netcheck 실패 시 1 로 끝나는 것만 확인).
- **남은 확인(다음 회차·감시)**: check — 12/21 08:10·08:50·09:10·10:00판 status 에 '받지 못함'이 없고 08:10판이 08:05~08:35 안에 계산되는지(daily.json checks 12-21). 넘기기가 실제로 일어나면 실행 목록에 '정시 시계 am' 실행이 하나 더 생김(앞 실행은 수집 없이 성공).
- **알아 두실 것**: 한국투자 서버 자체가 막힌 날에는 넘겨받은 실행도 연결 확인에 실패해 1~2분 늦게(그대로) 수집을 시작합니다.

## 2026-12-18 09:49~09:53 KST · upgrade:U-1218-1 · 업그레이드 U-1218-1 · 관심 100칸 / 감시·수리·업그레이드

- **열린 요청 1건**(고장 요청 없음, 모의투자 연구소 항목 없음): U-1218-1(위험 낮음).

### U-1218-1 · 새 워크플로 watch-flowhit 감시 대상·'깨우기' 실행 이름 넣기
- **문제**: audit_7d(12/18 07:18) coverage.unwatched = ['watch-flowhit.yml'] · '예약 지연 최대 334분' 플래그.
- **원인**: watch-flowhit 은 깨우기 대상(targets.json)에 들어가 12/17 16:33(50001836911)·20:47(50045666166) workflow_dispatch 로 제때 성공했으나, run-name 줄이 없어 이름이 그냥 'watch-flowhit' — 감시·운영 점검이 깨운 실행을 예약 실행으로 못 셈. 늦게 와 스스로 취소한 예약 실행(50077242628 12/17 23:34 · 50112566441 12/18 02:20)만 보여 지연으로 잡힘. 또 `watchdog.py` RUNS 에 줄이 없음(코드 고장 아님).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/watch-flowhit.yml` run-name | 없음(실행 이름 'watch-flowhit') | `name:` 바로 아래 `run-name: ${{ github.event.inputs.slot && format('{0} · 깨우기', github.workflow) \|\| github.workflow }}`(watch-vph.yml 8줄과 같은 글자) |
| `watchdog.py` RUNS | watch-flowhit 없음(항목 81) | run:web-gate 앞에 한 줄: run:watch-flowhit · need 1 · grace_h 0 · rerun True · repair True · event schedule · label·why 는 do 그대로(파일 머리말 '한국투자 호출·키 없음 · 중계 공개 읽기·릴리스 원문'과 맞음) · 주석 '# 2026-12-18 업그레이드 요청 U-1218-1' |
| cron · `ops/wake/targets.json` · `xray/flowhit.py` 계산 · 결과 꼴 · 셸 블록 · 카톡 · `SYSTEM.md` | 그대로 | 수정 없음(do 의 '하지 말 것') |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `upgrade:U-1218-1` | 열림 | `ops/upgrade_queue.json` 의 그 항목 done — `ops-sync` 가 뺌 |

- **커밋**: 고침 10b9fdd.
- **확인**: `python3 -m py_compile watchdog.py` 통과 · `WATCHDOG_DRY=1 python3 watchdog.py` → 항목 82개(81→82) · 열린 문제 0 · 확인 불가 0 · `ops/audit.py` coverage 와 같은 식을 로컬로 계산 → unwatched [] · 워크플로 YAML 읽기 정상(run-name 값 확인). ops-audit 손 실행은 하지 않음(12/19 07:17 예약이 확인).
- **남은 확인(다음 회차·감시)**: 12/18 16:33·20:47 실행 이름이 'watch-flowhit · 깨우기' 인지 · 12/19 07:18 audit_7d 의 watch-flowhit schedule.woken 2 · coverage.unwatched [] — 이번 회차에는 아직 오지 않은 시각이라 확인 불가. '예약 지연' 플래그는 12/17 옛 늦은 실행이 7일 창에서 빠지는 12/25 쯤 사라짐.

## 2026-12-17 09:49~10:10 KST · upgrade:U-1217-1 · upgrade:U-1217-2 · 업그레이드 2건(X-Ray·선물 입출강도 연구 / 관심 100칸 · 감시·수리·업그레이드)

- **열린 요청 2건**(고장 요청 없음, 모의투자 연구소 항목 없음): U-1217-1 · U-1217-2(둘 다 위험 낮음, created 같음 — 번호 순).

### U-1217-1 · fut-study·watch-vph 깨우기 대상 넣기
- **문제**: 12/16 새 예약 두 개가 깨우기 장치 대상 밖이라 GitHub 예약 지연을 그대로 탐. fut-study 평일 16:27 낮 예약 실행 49868836450 이 10시간 45분 늦은 12/17 03:12 에 와 DAY=2026-12-17(아직 안 열린 낮)로 빈 결과를 냄. watch-vph 는 7일 예약 지킴 1/3 · 지연 341분.
- **원인**: `ops/wake/targets.json` 에 두 파일이 없음(대상 31개) + fut-study 날짜를 '실행 시각의 오늘'로 정해 자정을 넘겨 온 낮 예약이 다음 날짜를 잡음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ops/wake/targets.json` targets · _note | 31개 · fut-study·watch-vph 없음 | 33개 — 끝에 `fut-study.yml`·`watch-vph.yml`, _note 끝에 '2026-12-17 추가: … — 업그레이드 요청 U-1217-1' |
| `fut-study.yml`·`watch-vph.yml` 깨우기 틀 | slot 입력·run-name·중복 확인 없음 · 권한 contents: write 만 | workflow_dispatch 입력 slot · run-name `… · 깨우기` · checkout 뒤 「깨우기 중복 확인」(schedule 일 때 `python3 ops/wake/guard.py \|\| true`) · `actions: write`(guard 가 늦은 예약 실행을 취소하려면 필요 — 다른 33개 대상과 같음) |
| `fut-study.yml` 「날짜·세션 정하기」 | SCHED = `github.event.schedule` · 입력 없으면 낮 = 실행 시각 오늘 | SCHED = `schedule \|\| inputs.slot` · 낮 식 '27 7 * * 1-5' 인데 KST 16시 전이면 DAY=어제 · 로그 `세션 day · 오늘/어제/입력 · 날짜`. 손 실행 기본 '오늘'·밤 '어제'는 그대로 |
| `watch-vph.yml` 「다시 계산할 날 정하기」 | `github.event_name = schedule` 일 때만 | slot 이 있으면 예약과 같게 |
| 두 워크플로 cron · `xray/flowfut.py`·`xray/vph.py` 계산 · 결과 꼴 · 카톡 · 잘못 올라간 `xray/results/fut/2026-12-17_day.md` | 그대로 | 수정 없음(do 의 '하지 말 것' — 17일 md 는 오늘 16:27 실행이 덮어씀) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `upgrade:U-1217-1` | 열림 | `ops/upgrade_queue.json` 의 그 항목 done — `ops-sync` 가 뺌 |

- **커밋**: 고침 86f7cd5.
- **확인**: wake-deploy 49945210700 성공 → `ops/wake/active.json` active true · workflows 33(두 파일 들어감) · skipped [] · entries 86. 손 실행 save=false: 입력 없음 → `세션 day · 오늘 · 2026-12-17`(49945791654, 저장 단계 건너뜀) · slot='27 7 * * 1-5'(KST 09:55) → `세션 day · 어제 · 2026-12-16`, 이름 'fut-study · 깨우기'(49945878583, 저장 건너뜀). 로컬에서 03:12·15:59·16:27 × 낮 예약·손·밤 9경우도 맞음.
- **알아 두실 것(내 조치로 생긴 일)**: 12/17 08:23 밤 예약(밤 12/16)이 09:54 까지 시작하지 않았는데, 위 시험 실행(workflow_dispatch)이 생겨 그 예약이 늦게 오면 guard 가 '깨우기가 이미 돌림'으로 취소하게 됨 → 같은 일을 손으로 한 번 돌림: day=2026-12-16 · night · save(49945989622, 성공) → `xray/results/fut/2026-12-16_night.md`(e919bf6, 기록 파일 15개 · 360만 줄). 늦은 GitHub 밤 예약이 오면 스스로 취소되는 것이 정상입니다.
- **남은 확인(다음 회차·감시)**: 12/17 16:27 fut-study 가 '· 깨우기'로 2분 안에 돌고 `2026-12-17_day.md` 기록 파일 수가 0 이 아닌지 · 12/18 08:23 밤도 '· 깨우기' · 12/17 watch-vph 15:42·19:52·20:20·23:40 네 칸 · 12/18 07:18 ops-audit 의 watch-vph 하루 4/4 — 이번 회차에는 아직 오지 않은 시각이라 확인 불가.

### U-1217-2 · 새 워크플로 감시·설명서
- **문제**: audit_7d(12/17 07:18) coverage.unwatched = money-us-rt·money-us·watch-vph·web-gate, readme_missing = money-us-rt·money-us·web-gate·xray-peak·xray-pred.
- **원인**: 12/16 대화로 생긴 워크플로를 `watchdog.py` RUNS·`SYSTEM.md` 에 아직 안 적음(코드 고장 아님).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watchdog.py` RUNS | 끝 줄 run:bestfit | 네 줄 더함(주석 '# 2026-12-17 업그레이드 요청 U-1217-2'): run:money-us(need 1 · rerun True) · run:money-us-rt(need 1 · rerun False · event schedule) · run:watch-vph(need 1 · rerun True) · run:web-gate(need 2 · rerun True · skip_skipped=True) — 글(label·why)은 do 그대로 |
| `watchdog.py` check_run | skipped 실행도 셈 | `skip_skipped` 가 있는 줄만 실행 30개를 받아 conclusion 'skipped' 를 빼고 앞 6개를 봄. 다른 줄 동작은 그대로 |
| `SYSTEM.md` | 다섯 이름 없음 | 표에 「돈의 흐름(미국)」 새 줄(`money-us` · `money-us-rt`) · 「웹판 잠금 관문」 새 줄(`web-gate`, `web-gate/README.md`) · X-Ray 절 선물 입출강도 연구 다음 줄에 「고점·저점 연구(손 실행)」(`xray-peak` · `xray-pred`) |
| `README.md` · 워크플로 · 예약 · 카톡 문구 · 감시의 다른 줄 | 그대로 | 수정 없음(2026-12-13 사용자 결정 · do 의 '하지 말 것') |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `upgrade:U-1217-2` | 열림 | `ops/upgrade_queue.json` 의 그 항목 done — `ops-sync` 가 뺌 |

- **커밋**: 고침 6435902.
- **확인**(check 그대로): `python3 -m py_compile watchdog.py` 통과 · 임시 복사본에서 WATCHDOG_DRY=1 실제 자료 실행 — 고치기 전 '항목 77개 · 열린 문제 0개' → 고친 뒤 '항목 81개 · 열린 문제 0개 · 확인 불가 0개' · web-gate 최근 30개 중 skipped 9개, 뺀 앞 2개 49944353819·49943346775 모두 success · ops-audit 손 실행 49946049067(성공, 8a3495a) → `ops/out/audit_7d.json` coverage.unwatched [] · readme_missing [].

## 2026-12-16 09:49~09:52 KST · upgrade:U-1216-1 · 업그레이드 U-1216-1 · 테마 강세

- **열린 요청 1건**(고장 요청 없음): U-1216-1(위험 낮음, by '모의투자 연구소(공조)' — 연구소 항목이라 먼저 볼 차례).
- **문제**: 연구소가 12/15 부터 `theme/data/themes.json` 의 `stocks[코드][3]`(시가총액)으로 테마별 순서를 전날 저녁에 찍어 두는데(R-42), 만드는 파일 머리말과 `SYSTEM.md` 에는 결과 파일 이름만 있고 읽는 곳·알릴 곳이 없음.
- **원인**: 설명 부족(코드 고장 아님) — 꼴을 바꾸는 쪽(수리 에이전트·대화)이 연구소가 이 값을 쓰는 줄 알 길이 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `theme/build_map.py` 맨 위 설명 글 | '결과: theme/data/themes.json …' 한 줄뿐 | 8·9줄 더함: 읽는 곳 7개(theme/core.py · vp/collect.py · lead/bars.py·hist.py·pc2bars.py · paper/core.py·pc_extract.py·theme_combo.py, 연구소 R-42 `stocks[코드][3]`) · 꼴(`themes[].id·codes`, `stocks[코드]` 칸 순서)을 바꾸면 대기열 항목 result 에 "themes.json 꼴 바뀜: …", 대화에서 바꾸면 `ops/upgrade_queue.json` 에 by "모의투자 연구소(공조)" 알림 항목 done 한 줄 |
| `SYSTEM.md` 테마 강세 줄 결과 칸 | `theme/data/themes.json`(구성표) | `theme/data/themes.json`(구성표)(읽는 곳: 테마 강세·매물대·태양·그림자·모의투자 연구소 R-42 — 꼴을 바꾸면 연구소에 알림, `theme/build_map.py` 머리말) |
| `build_map.py` 실행 코드 · `themes.json` 내용·꼴 · `theme-map` 예약·워크플로 · `paper/`·`docs/paper/` · `README.md` | 그대로 | 수정 없음(do 의 '하지 말 것') |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(설명 글만 바꿈) |
| 수리 요청 `upgrade:U-1216-1` | 열림 | `ops/upgrade_queue.json` 의 그 항목 done — `ops-sync` 가 뺌 |

- **커밋**: 고침 61c347d.
- **확인**(check 그대로): `python3 -m py_compile theme/build_map.py` 통과 · `git diff` 바뀐 곳 2파일(3줄 더함·1줄 바꿈) · 설명 글을 뺀 `build_map.py` 의 AST 가 고치기 전과 같음(실행 줄 변화 0) · `themes.json` 꼴 기준(12/16 07:26판): 맨 위 키 asof·theme_asof·theme_src·note·themes·sectors·stocks, stocks 한 종목 5칸.
- **남은 확인**: 12/17 07:20 `theme-map` 이 만든 `themes.json` 꼴이 위 기준과 같은지는 이번 회차에 볼 수 없음(확인 불가) — 실행 코드가 그대로라 바뀔 까닭은 없습니다.

## 2026-12-15 20:49~20:56 KST · upgrade:U-1215-1 · 업그레이드 U-1215-1 · 감시·수리·업그레이드

- **열린 요청 1건**(고장 요청 없음, 모의투자 연구소 항목 없음): U-1215-1(위험 낮음, 오전 회차에서 넘어온 것).
- **문제**: 운영 점검 '판별 용도·성적'(`docs/ops/data/boards.json`, 12/15 07:21·09:55)이 돈의 흐름·AI 경고판을 '채점 없음', 담당 '연구소 3단계 예정(담당 없음)'으로 표시.
- **원인**: `ops/boards.py` 의 `b_money()`·`b_ai()` 가 등급 '채점 없음'과 '연구소 3단계' 글을 고정으로 넣었고, 담당·쓰임 글(`ops/hub/boards_meta.json`)도 12/14 연구소 편입(U-1211-12, 8874bb5) 전 그대로였음. 편입 뒤 생긴 `docs/money/data/money.json` 의 `score`(미달)·`docs/ai/data/score.json`(자료 부족)을 읽지 않음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ops/boards.py` `b_money()` | 등급 '채점 없음' 고정 · 채점 칸 '없음 — 무엇을 맞히는 판인지 정해야 함(연구소 3단계)' | `money.json` 에 `score.grade` 가 있으면 그 등급 그대로(지금 '미달') · 채점 칸 = `rows` 가운데 `main` 인 줄마다 "다음 거래일 종가 방향 50.0% vs 기준선 54.2%(2,931일)" · "다음 거래일 시가 갭 방향 47.4% vs 기준선 59.7%(2,929일)". `score` 가 없을 때만 전처럼 '채점 없음' |
| `ops/boards.py` `b_ai()` | 등급 '채점 없음' 고정 · 채점 칸 '없음 — …(연구소 3단계)' | `docs/ai/data/score.json` 이 있으면 그 등급 그대로(지금 '자료 부족') · 채점 칸 = task 앞 40자 · 끝난 신호 날 0 · 출처에 `docs/ai/data/score.json` 더함. 없으면 전처럼 |
| `ops/hub/boards_meta.json` grades | '자료 부족' 없음 | '자료 부족': 채점 틀은 있으나 끝난 표본이 모자람 — 쌓일 때까지 참고만 |
| `ops/hub/boards_meta.json` money | owner '연구소 3단계 예정(담당 없음)' · use '…정하지 않아 채점이 없음…' | owner '대시보드 연구소(12/14 편입, U-1211-12)' · use '수급 상황판 — 다음 거래일 방향 채점은 기준선보다 못 맞힘(미달), 수급 숫자는 사실 자료로만' |
| `ops/hub/boards_meta.json` ai | owner '연구소 3단계 예정(담당 없음)' · use '단계 판정만 있고 채점이 없음…' | owner '대시보드 연구소(12/14 편입, U-1211-12)' · use '단계 판정 + 경고 뒤 60거래일 SOX −15% 채점 — 끝난 표본이 없어 자료 부족' |
| 다른 판 함수·등급 규칙·`money.json`·`score.json`·`money/`·`ai_board/`·`lab/` | 그대로 | 수정 없음(do 의 '하지 말 것') |
| 화면(웹판 `docs/` 페이지 코드 · claude.ai 대시보드) | 그대로 | 수정 없음 — 화면 코드는 안 바꿈, 총괄 웹판은 새 `boards.json` 을 그대로 읽음 |
| 수리 요청 `upgrade:U-1215-1` | 열림 | `ops/upgrade_queue.json` 의 그 항목 done — `ops-sync` 가 뺌 |

- **커밋**: 고침 fc1f7aa · 확인 실행 부름 1256619(`ops/trigger.txt` 첫 줄 7) · 점검 자료 05ed48c.
- **확인**(check 그대로): `python3 -m py_compile ops/boards.py` 통과 · ops-audit 손 실행 49533279694(push, 20:50 시작) 성공 → `docs/ops/data/boards.json`(20:53): money '미달' · ai '자료 부족' · 두 판 owner '대시보드 연구소(12/14 편입, U-1211-12)' · summary '채점 없음' 2 → 0(키 없음) · grades 에 '자료 부족' 있음.
- **알아 두실 것**: 나머지 16판 가운데 **통합 결론(verdict)만 '일부 통과' → '관찰'**로 바뀌었습니다(summary 일부 통과 3→2·관찰 5→6). 제 수정 때문이 아닙니다 — `docs/verdict/data/verdict.json` 이 20:09~20:31 에 다시 계산되어 통과한 지평이 '없음'이 됐고, 고치기 전 `ops/boards.py` 를 같은 자료로 돌려도 '관찰'이 나옵니다. 나머지 15판은 07:21 값 그대로.

## 2026-12-15 09:49~09:57 KST · upgrade:U-1213-8 · U-1213-10 · U-1214-1 · 업그레이드 3건(새해 첫 거래일 10:00 개장 대비 · 운영 점검 하루 올림 횟수 · 감시에 bestfit)

- **열린 요청 4건 가운데 3건 처리**(한 회차 최대 3건, `created` 순서): 고장 요청 없음, 모의투자 연구소 항목 없음. U-1213-8(승인) · U-1213-10 · U-1214-1(위험 낮음).
- **다음 회차로 넘김(1건)**: U-1215-1(운영 점검 '판별 용도·성적'이 돈의 흐름·AI 경고판을 '채점 없음'으로).

### U-1214-1 · 감시에 bestfit(토 11:37) 넣기(위험 낮음)
- **한 일**(커밋 21316f2): `watchdog.py` RUNS 맨 끝(run:xray 뒤)에 `run:bestfit` 한 줄 — do 에 적힌 그대로.
- **확인**: `py_compile` 통과 · `WATCHDOG_DRY=1` 실제 자료 실행(작업 폴더 사본) '항목 77개 · 열린 문제 0개'(전 76개) · ops-audit 손 실행 49433018014(12/15 09:51~09:56)의 `coverage.unwatched` 빈 목록(전 1개).

### U-1213-10 · 운영 점검에 덮어쓰기 가지의 하루 올림 횟수(위험 낮음)
- **한 일**(커밋 dfa5d9f): `ops/audit.py` — `branches()` 끝에 `branch_pushes()`: 커밋이 하나뿐인 가지(`commits?sha=<가지>&per_page=2` 길이 1)만 `activity?ref=refs/heads/<가지>&time_period=day&per_page=100` 을 Link 머리 next 로 최대 5쪽 읽어 force_push·push 수를 `pushes_24h` 로. 실패하면 그 칸 null + errors 한 줄(`_gh_run` 의 U-1207-2 다시 시도 그대로). next 주소에 per_page 가 빠져 오므로 붙여 줌.
- **확인**: `py_compile` 통과 · `ops/trigger.txt` 첫 줄 7 로 손 실행 49433018014 성공 — 4분 39초(앞 깨우기 실행 4분 25초, +14초) · errors [] · datahub-data 47 · hub-data 88 · opt-live 37 · watch-data 6 · kis-token 1 · pc-bars·foreign-follow·reentry-wait 0.
- **알아 두실 것**: check 의 stockpat-web 은 이번 09:55 실행에 숫자가 없습니다 — 07:48 아침 보정이 두 번째 커밋을 붙여 그 시각엔 '커밋 하나뿐인 가지'가 아니기 때문(do 규칙 그대로). 07:17 예약 실행(저녁 덮어쓰기 직후 커밋 1개)에서는 들어갑니다.

### U-1213-8 · 새해 첫 거래일(2027-01-04) 10:00 개장 대비(위험 높음 · 승인 (가))
- **① 공지 확인**: 12/15 10시 현재 KRX 의 2027-01-04 매매 시간 공지를 찾지 못함 — 찾은 것은 제3자 달력(krxviz.com·kospi24.com '10:00 개장 예정', 거래소 공지 전 계산값)과 2021·2022년 기사(10:00~15:30)뿐. do 대로 `pkg/holidays_kr.json` short_sessions 에 **넣지 않음**.
- **② 한 일**(커밋 b622a6d) — 개장이 늦은 날 = short_sessions 가운데 open 이 09:00 뒤인 날:
  - `judge/daily.py`: 그날 09:10판·10:00판은 채점 '보류'(`hold`, 비고 '채점 보류 — 이날 개장 10:00(1시간 늦음)', 점검 '채점 보류' 한 줄). 판 점수·완충·보정 범위·판 사이 수정에 넣지 않음. `judge/criteria.json` 그대로.
  - 웹판 `docs/reach/index.html`: 09:10판·10:00판·지금판 머리 줄에 '⚠ 오늘 개장 10:00(1시간 늦음) — …채점 보류'(short_sessions 를 raw 주소로 읽음 — 못 읽으면 표시만 없음).
  - claude.ai 장중 도달 확률 대시보드: `reach/dash_export.py` 가 그날 09:10·10:00판 정보에 '개장 시각' 한 줄을 넣고, 대시보드 페이지(files/index.html v68 → v69) 판 머리(bnote)가 그 줄을 '⚠' 와 함께 보임.
- **확인(모의)**: 사본에서 12/11 을 10:00 개장으로 넣고 채점 → 12/11 09:10·10:00판만 '보류', 판 점수 표본 09:10판 12→11 · 10:00판 9→8, 다른 날 결과 그대로. 넣지 않은 지금 자료로는 바뀌는 것 없음(11/19 수능일 기록 없음). 웹판 머리 표시는 헤드리스 브라우저로 확인(오류 0), claude.ai 쪽 CSV 줄 확인·페이지 스크립트 문법 확인.
- **남은 일(사용자 확인 필요)**: KRX 공지(보통 12월 말)가 나오면 short_sessions 에 2027-01-04 한 줄을 넣어야 1/4 표시·보류가 켜집니다. 연구소 메모 요청 — 2027 개장 시각 공지 아직 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watchdog.py` RUNS | bestfit 없음(감시 밖 1) | `run:bestfit` 한 줄(다시 돌리기 1번 → 안 되면 수리 요청) |
| `ops/audit.py` 가지 목록 | 마지막 커밋·크기만 | 덮어쓰기 가지에 `pushes_24h`(하루 올림 횟수) |
| `judge/daily.py` | 개장 시각과 상관없이 모든 판 채점 | short_sessions 의 늦은 개장일 09:10·10:00판 '채점 보류' |
| 웹판 `docs/reach/index.html` | 표시 없음 | 그날 09:10·10:00판·지금판 머리에 '⚠ 오늘 개장 10:00(1시간 늦음)' |
| claude.ai 장중 도달 확률(`reach/dash_export.py` · 페이지 v69) | 표시 없음 | 그날 09:10·10:00판 머리에 '⚠ 이날 개장 …' |
| `pkg/holidays_kr.json` short_sessions | 2026-11-19 한 줄 | 그대로 — 2027-01-04 공지 없음 |
| `judge/criteria.json` · 판 시각 · 예약 | 그대로 | 수정 없음 |
| `ops/upgrade_queue.json` | U-1213-8 approved · U-1213-10·U-1214-1 open | 셋 다 done |
| 수리 요청 `upgrade:` 3건 | 열림 | 대기열 push 뒤 ops-sync 가 뺌(U-1215-1 은 다음 회차) |

## 2026-12-14 20:49~21:08 KST · upgrade:U-1211-19 · U-1213-6 · U-1213-7 · 업그레이드 3건(코스피200 과거 검증 2023~ · 가지 정리 워크플로 · 호출 한도 재측정·PC 감시 예약 내리기)

- **열린 요청 6건 가운데 3건 처리**(한 회차 최대 3건): 고장 요청 없음, 모의투자 연구소 항목 없음. `created` 순서로 U-1211-19(12-11 13:40) → U-1213-6 → U-1213-7(12-13 12:46, 대기열 순서). 셋 다 사용자 승인(12-13 16:58 "진행"(추천대로)).
- **다음 회차로 넘김(3건)**: U-1213-8(새해 첫 거래일 10:00 개장 대비) · U-1213-10(운영 점검 하루 올림 횟수) · U-1214-1(감시에 bestfit 넣기).

### U-1211-19 · 선물옵션 코스피200 과거 검증 행을 2023년부터(위험 높음 · 승인)
- **한 일**(커밋 b819bf2): `fo/scorecard.py` — `ranges()` 에 `bt` 인자(기본 BT=250), 내보내기(`fo/data/backtest_k200.csv`)만 `BT_FROM = 2023-01-02` 부터의 긴 창으로 따로 계산. 같은 `ranges()`·범위 보정 CAL=250·방향 확률 규칙(`bt_p()` 로 묶음 — 동작 같음). 긴 창 계산이 실패하면 짧은 창 행을 내보냄.
- **확인**: ① 장 밖(20:50) 로컬 — 같은 판 버전(pandas 2.3.3 등)으로 고치기 전·후 `fo/build.py` 를 돌려 비교: `tables.json`·`pred_log.csv` 는 시각만 다름, 겹치는 250행 값 차이 0, 실행 84.2초 → 87.6초(+3.5초). ② fo-dashboard 손 실행 49280276878(krx=false) 성공 → 판마다 964행(2023-01-02~2026-12-14), `score_stats`·`score_recent` 앞 커밋 52cc0d6 과 같음. Actions 계산 단계 36초(직전 두 실행 44·46초 — 실행기 차이 안, 늘지 않음).

### U-1213-6 · 가지 정리 워크플로(위험 높음 · 승인)
- **한 일**(커밋 a4c8d06 · ee87c87 · 9d04927 · 6bdd4b2): 새 `.github/workflows/branch-clean.yml`(손 실행만, contents: write, 비밀값 없음) · `ops/branch_clean.py` · `ops/branch_clean.json`(첫 목록 5개, 목록 규칙 ③ 머리말). 가지마다 보관 태그 `archive/<가지>-<YYYYMMDD>` 를 끝 커밋에 만들고 다시 읽어 같은 커밋인지 확인한 뒤에만 git ref 삭제(force push 없음). 목록 밖·main·deriv-research·validation·`-data`·자료 가지는 코드에서 거부. 결과 `ops/out/branch_clean.json`. SYSTEM.md 감시·수리 줄에 이름.
- **확인**: 실행 49280543614 로 5개 지움, `git ls-remote --tags` 에 태그 5개, 가지 60 → 55. 되살리기 시험(keycheck): ① 워크플로 restore 는 실행 토큰이 거부(49280907680, HTTP 403 — 그 가지의 워크플로 파일이 main 과 달라서) → 거부를 '멈춤'으로 적고 손 명령을 안내하게 고침. ② 이 세션에서 태그로 가지를 다시 만듦(`git push origin 'archive/keycheck-20261214^{commit}:refs/heads/keycheck'`) — 되살아남 확인. ③ 다시 지우기: 되살린 가지의 push 워크플로 `dart-keycheck`(49281117858)가 돌아 새 커밋 e142197 이 생겨 같은 이름 태그와 달라 멈춤(49281194920) → 같은 날 두 번째 태그 `-2` 를 붙이게 고침, 만든 직후 읽기 지연으로 한 번 더 멈춤(49281569087, 태그는 만들어짐) → 2초씩 6번 다시 읽게 고침 → 49281886449 로 지움.

| 가지 | 마지막 커밋 | 보관 태그 |
|---|---|---|
| keycheck | 7ccbcca (되살리기 시험 뒤 e142197) | archive/keycheck-20261214 · archive/keycheck-20261214-2 |
| evolve/20261122-gate-check-lock | 70a4a1e | archive/evolve/20261122-gate-check-lock-20261214 |
| evolve/20261122-gate-check-ok | 1012e51 | archive/evolve/20261122-gate-check-ok-20261214 |
| lab/20261207-gate-test-lock | 776312e | archive/lab/20261207-gate-test-lock-20261214 |
| lab/20261207-gate-test-ok | 3981d8c | archive/lab/20261207-gate-test-ok-20261214 |

### U-1213-7 · 호출 한도 재측정·PC 수집 감시 예약 내리기(위험 높음 · 승인)
- **한 일**(커밋 0781543): `kis-rate-recheck.yml`(매일 09:07)·`pc-watchdog.yml`(매일 07:05) 예약(cron)을 주석으로 내림 — 파일은 두고 손 실행만, 머리글에 되살리는 법. `ops/wake/targets.json` 에서 둘을 뺌(머리말에 까닭). `watchdog.py` 의 `run:pc-watchdog` 줄 끔(되살리는 법 주석). `ops/hub/catalog.json`·`ops/systems.json`·`SYSTEM.md` 설명. README 는 12/13 사용자 결정대로 고치지 않음.
- **확인**: push 로 wake-deploy 49280698109 성공 — '깨우기 표: 워크플로 30개 · 예약 칸 75개'(32 → 30, 뺀 것 없음). `WATCHDOG_DRY=1` 감시 시험: 항목 76개 · 열린 문제 0. 3일 확인(예약 실행 0·'[KIS real 호출 한도]' 카톡 0·금투협 PC 사본 평일 갱신 그대로)은 12/17 매일 점검.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `fo/scorecard.py` 과거 검증 내보내기 | 판마다 250행(2025-12-05~) | 판마다 964행(2023-01-02~), 따로 계산 |
| 선물옵션 화면 통계·성적표(웹판 `docs/fo`) | — | 그대로(값 같음 확인) · claude.ai 에는 이 판 없음 |
| 가지 정리 길 | 없음(이 환경은 태그 push·가지 삭제 거부) | `branch-clean` 워크플로(손 실행, 보관 태그 뒤 지움) |
| 가지 5개(keycheck 등) | 있음 | 지움 — 보관 태그 6개 |
| `kis-rate-recheck` · `pc-watchdog` 예약 | 매일 09:07 · 07:05 + 깨우기 | 손 실행만, 깨우기 대상 32 → 30 |
| `watchdog.py` run:pc-watchdog | 켜짐 | 꺼짐(주석) |
| 금투협 PC 사본 감시 · collector · kofia-pc · pc-notify · kis-token · 비밀값 · KRX 속도 · 연구소 기준·round*/state*/out* | 그대로 | 수정 없음 |
| `ops/upgrade_queue.json` U-1211-19 · U-1213-6 · U-1213-7 | approved | done (U-1206-12 · U-1207-5 result 에 태그 이름 덧붙임) |
| 수리 요청 `upgrade:U-1211-19` · `-U-1213-6` · `-U-1213-7` | 열림 | `ops-sync` 가 queue push 를 받아 뺌(직접 고치지 않음) |

- **남은 일(사용자 결정 필요, 고치지 않음)**: ① `ops/bestfit.py` 가 선물옵션 과거 검증을 '정직한 시험(걷기 전진 250일)'이라 적는데 이제 964일을 읽음 — 이름표를 고칠지, 250일로 잘라 읽을지(do 밖이라 손대지 않음). 검증단 J-1211-C2(저가 치우침)도 다음 채점부터 긴 행으로 계산됨. ② 되살리기: 워크플로 파일이 main 과 다른 가지는 실행 토큰으로 못 만듦 — 쓰기 권한이 있는 대화나 GitHub 화면에서 손으로(방법은 `ops/branch_clean.py` 머리말). ③ U-1214-3(모의투자 연구소 실험 가지 14개)은 승인 전 — 승인되면 `ops/branch_clean.json` 에 더해 같은 워크플로로.
- **알아 두실 것**: 되살리기 시험 때 keycheck 가지의 `dart-keycheck` 워크플로가 push 로 한 번 돌아 OpenDART 시험 호출 1번을 하고 결과 파일(비밀값 '이름'과 status 000 — 값 없음)을 커밋했습니다. 이 커밋은 `archive/keycheck-20261214-2` 에 보관돼 있습니다. 비밀값은 읽지도 쓰지도 않았습니다.

## 2026-12-14 09:49~10:10 KST · upgrade:U-1211-12 · U-1211-13 · U-1211-18 · 업그레이드 3건(돈의 흐름·AI 경고판 채점 · 멈춘 연구소 보관 · 선행 지표 점수 코드화)

- **열린 요청 9건 가운데 3건 처리**(한 회차 최대 3건): 고장 요청 없음, 모의투자 연구소 항목 없음. `created` 순서로 U-1211-12 → 13(12-11 11:59) → U-1211-18(13:40). 셋 다 사용자 승인(12-13 16:58 "진행"(추천대로)).
- **다음 회차로 넘김(6건)**: U-1211-19(코스피200 과거 검증 행 늘리기) · U-1213-6(가지 정리 워크플로) · U-1213-7(호출 한도 재측정·PC 감시 예약 내리기) · U-1213-8(새해 첫 거래일 10:00 개장 대비) · U-1213-10(운영 점검 하루 올림 횟수) · U-1214-1(감시에 bestfit 넣기).

### U-1211-13 · 멈춘 연구소(11/24) 웹판을 메뉴에서 '보관'으로(위험 높음 · 승인)
- **한 일**(커밋 7b693ea): `docs/webnav.js` 에 2줄 끝 묶음 '보관'을 더하고 연구소 칸을 '연구소(11/24 멈춤)'로 옮김. `docs/lab/index.html` 머리에 '11/24 멈춤 — 보관' 한 줄. 지우지 않음.
- **확인**: 로컬 브라우저 — 2줄 = 종목 … 연구·운영(예측 검증 … 총괄) · 보관(연구소(11/24 멈춤)), 연구소 웹판에서 그 칸이 '지금 보는 판'으로 칠해짐, 스크립트 오류 0. claude.ai 에는 이 판이 없음.

### U-1211-18 · 선행 지표 매매·위험 점수를 코드로 옮겨 매일 계산(위험 높음 · 승인)
- **한 일**(커밋 e47c3e8): 새 `pkg/ind_scores.py` — 7절 설명의 식 그대로(매매 = 외국인 20일 순매수·VKOSPI(−)·신용/예탁금(−)·MACD 히스토그램 백분위 평균, 위험 = 외국인 20일 순매도·VKOSPI·미수 반대매매 5일 합계·거래대금/예탁금 백분위 평균, 백분위는 2026-01-02부터 그날까지, 금투협 하루 늦춤, 문턱 ±30·70·지표별 기준 그대로). `run_pipeline.py` 에 「4a 선행 지표」 단계(실패해도 다른 단계 진행). 화면: 7절 빨간 '멈춤'을 '참고 · 실력 미확인'으로, 머리 설명에 대조·검증 결과, 현재 값 문장을 상태 칸으로(값을 지금 날짜로 읽음), 점수 그래프 툴팁의 '2026-' 고정을 날짜 그대로로(2027년으로 이어지므로), 휴대폰 이름표 문구.
- **확인**: ① `ind_scores.csv` 마지막 2026-12-11 = 장 날짜. ② 옛 값 대조(10/20까지) — **완전히 같지는 않음**: 매매 174일 평균 0.19점·최대 1.1점(0.1 이내 81일), 위험 170일 평균 0.39점·최대 2.9점, 10/20 매매 −45.6 같음. 바뀐 원자료(값_교체_기록의 VKOSPI·투자자별) 되돌려 넣어 보아도 줄지 않아 원인은 확인 불가. ③ 자료 점검 '선행 지표 칸'은 다음 dashboard-update 에서(코드상 지연 0거래일이면 정상). ④ verdict 손 실행 49188665714 성공 — 지표 매매·위험 점수 판 n=30(>0), 60 미만이라 '표본 부족' → 걷기 전진 실력 확인 전이라 7절 '참고' 유지.
- claude.ai 코스피 대시보드(미수 반대매매·신용 대시보드): files/index.html v301 · dash.js v12 · mobile.js v6 와 자료 ind_scores·ind_now(새 파일 올림) 반영.

### U-1211-12 · 돈의 흐름·AI 경고판 — 맞힐 것을 정하고 채점, 연구소 편입(위험 높음 · 승인)
- **돈의 흐름**(새 `money/score.py`, `money/analyze.py` 가 money.json 에 `score` 칸): 예측 = t일 코스피 외국인+기관 합계 순매수 부호, 실제 = 다음 거래일 종가 방향·시가 갭 방향, 기준선 = 그때까지 많은 쪽(걷기 전진). 맞출 숫자가 없어 전 기간이 앞을 보지 않은 시험. 결과(2015~ 2,929일): 종가 방향 적중 50.0% vs 기준선 54.2%(−4.2%p), 시가 갭 47.4% vs 59.8%(−12.3%p) → **미달**. 2023~·최근 250일도 기준선 아래. 외국인만·기관만은 참고 줄.
- **AI 경고판**(새 `ai_board/score.py`, `ai_board.py` 저장 뒤 호출): 종합 단계를 날마다 `ai_board/stage_daily.csv` 에 한 줄(12/14부터 — 그 전 기록 없음), 경고 이상 날 뒤 60 뉴욕 거래일 안 SOX 최저 종가 −15% 비율 vs 모든 날 비율 → `docs/ai/data/score.json`. 지금 **자료 부족**(끝난 날 0 · 지금 종합 '주의'). 코스피 전기전자는 일별 자료 경로가 없어 '확인 불가'.
- **연구소**: `lab/config.json` boards 에 money·ai(승인 범위 — 두 과제 넣기), later_boards 에서 뺌, `lab/boards.py` 읽기 · `lab/run.py` 순서. 시운전: 성적표 줄 3개(돈의 흐름 2 '미달' · AI 경고판 1 '자료 부족').
- **확인**: push 로 돈 money 실행 49189429122 성공 → money.json `score.grade` 미달. AI 경고판 score.json 첫 기록은 이번에 만들고, `ai_board.py` 안의 호출은 다음 ai-board 예약 실행에서 확인. 실제 연구소 성적표는 다음 lab-ledger(22:40).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `docs/webnav.js` 연구소 칸 | '연구·운영' 첫 칸 '연구소' | 2줄 끝 '보관' 묶음 '연구소(11/24 멈춤)' |
| `docs/lab/index.html` 머리 | 표시 없음 | '11/24 멈춤 — 보관' 한 줄 |
| 선행 지표 점수 계산 | 코드 없음(10/20 고정 파일) | `pkg/ind_scores.py` · dashboard-update 4a 단계 매일 |
| `docs/data/ind_scores.csv`·`ind_now.csv` | 10/20 까지 | 12/11 까지(매일) — 옛 고정 파일 `pkg/datasets/` 은 그대로 둠 |
| 7절 화면(웹판 · claude.ai) | 빨간 '2026-10-20 멈춤'·지금 판단에 쓰지 말 것 | '참고 · 실력 미확인' + 대조·걷기 전진 결과, 표는 10/20 연구 표시 |
| 점수 그래프 툴팁 | '2026-' 고정 | 날짜 그대로 |
| `money.json` | 채점 없음 | `score`(등급·기준선·세 구간·지금 신호) |
| `docs/ai/data/score.json`·`ai_board/stage_daily.csv` | 없음 | 새로(채점·종합 단계 날마다) |
| `lab/config.json` | money·ai = later_boards(3단계) | boards 편입(사용자 승인 범위) |
| 판정 숫자·통과 기준·round*/state*/out* 연구소 파일 · 비밀값 · KRX 속도 | 그대로 | 수정 없음 |
| `ops/upgrade_queue.json` U-1211-12 · 13 · 18 | approved | done |
| 수리 요청 `upgrade:U-1211-12` · `-13` · `-18` | 열림 | `ops-sync` 가 queue push 를 받아 뺌(직접 고치지 않음) |

- **남은 일(사용자 결정 필요, 고치지 않음)**: ① U-1211-18 옛 값 대조가 완전 일치가 아님(평균 0.2~0.4점) — 이대로 쓸지, 되돌릴지(되돌리기 커밋 e47c3e8) 정해 주세요. ② 백분위 기준 시작이 2026-01-02 로 고정(해마다 다시 시작하지 않음) — 바꿀지. ③ 돈의 흐름·AI 경고판·선행 지표의 **통과 문턱**(지금은 관찰까지만). ④ AI 경고판 기준선이 SOX 종가 기록(6/22~, 띄엄띄엄)뿐이라 오래 자료 부족 — 긴 SOX 자료와 코스피 전기전자 지수 수집 경로를 정할지.
- **알아 두실 것**: 돈의 흐름 '미달'은 순매수 방향이 다음 날 방향을 '늘 오름'보다 못 맞혔다는 뜻입니다(시가 갭은 오히려 반대로 가는 날이 더 많음 — 뒤집어 쓰는 것은 결과를 보고 고르는 일이라 하지 않음).

## 2026-12-13 20:49~21:02 KST · upgrade:U-1211-9 · U-1211-10 · U-1211-11 · 업그레이드 3건(매물대 이론 줄이기 · 종목 패턴 화면 · 테마 강세 경고·기준선)

- **열린 요청 11건 가운데 3건 처리**(한 회차 최대 3건 규칙): 고장 요청 없음, 모의투자 연구소 항목 없음. `created` 가 가장 이른 2026-12-11 11:59 다섯 건 가운데 번호 순서로 U-1211-9 → 10 → 11. 셋 다 사용자 승인(12-13 16:58 "진행"(추천대로)).
- **다음 회차로 넘김(8건)**: U-1211-12(돈의 흐름·AI 경고판 채점) · U-1211-13(멈춘 연구소 웹판 '보관') · U-1211-18(선행 지표 점수 코드화) · U-1211-19(코스피200 과거 검증 행 늘리기) · U-1213-6(가지 정리 워크플로) · U-1213-7(호출 한도 재측정·PC 감시 예약 내리기) · U-1213-8(새해 첫 거래일 10:00 개장 대비) · U-1213-10(운영 점검 하루 올림 횟수).

### U-1211-9 · 매물대 — 미리 정한 이론만 시험(위험 높음 · 승인)
- **문제**: 특징 조합 탐색이 시험을 너무 많이 함(마지막 계산 12-13 16:51: 시험 3,500건 → 통과 0 · 관찰 83) — '관찰'도 우연일 수 있음.
- **한 일**(커밋 cdda90d): 새 `vp/theories.json` — 결과를 보기 전에 볼륨·마켓 프로파일에서 널리 쓰는 생각만 11개(반응 P01~P05 · 거래량 실린 돌파·이탈 P06·P07 · 가치영역 복귀 뒤 반대편 P08·P09 · 미터치 POC 끌림 P10·P11)를 적음(지난 '관찰' 목록에서 고르지 않음). `study.py` 에 `preset()` — 같은 등급 함수(`grade_intraday`·`grade_lab`)로 그 이론만, 시간 단위 5 × 묶음 2(지수·선물 / 대형주)에서 시험. `search()` 는 기록으로 남김. `vp.yml` 입력 지문에 `vp/theories.json` 추가. 웹판·claude.ai: 「이론과 검증」을 접기(`<details>`)로, 펼치면 이론 목록·이름, 표에 이론 번호·이름. README 3절 고침.
- **확인**: 로컬 재현(같은 자료로 고치기 전 실행 = 저장소 값과 같음 → 고친 뒤 시험 110건). vp 손 실행(force) 49106362421 성공 → 계산 커밋 0913c6b: `tested` 단위마다 22(합 110), 통과 0 · 관찰 5(분 3 · 시 1 · 분기 1) — 모두 미리 적은 이론 P03·P05·P07·P11. claude.ai 매물대 1797163026-c863(새 vp.json 함께).

### U-1211-10 · 종목 패턴 — 수급 주체 중심, 방향 확률은 '관찰 — 매수 후보 아님'(위험 높음 · 승인)
- **한 일**(커밋 b59acab, 화면만): 종목 표 제목 '종목 — 누가 움직이는가(수급 주체)' + 모의투자 손실 한 줄(1거래일 상승 확률 상위 265거래 적중 34.0% · 비용 뒤 −0.93%), 정렬 기본 `p1a` → `z_main`(주도 주체 5일 수급), 확률 정렬 이름·표 열에 '관찰(매수 후보 아님)', 종목 상세 순서 수급 주체 → 방향 확률(제목에 '관찰 — 매수 후보 아님').
- **확인**: 로컬 브라우저로 표·정렬·상세(000660) 열림, 스크립트 오류 0. 계산·장부·`stockpat/rules.json`·signals.json 그대로. claude.ai 종목 패턴 1797163006-cbbe(index.html 만 바꿈, 자료 파일 그대로).
- **남은 것(연구소 과제, 이 회차에서 안 함)**: 판의 목적에 맞는 맞힐 거리(예: 시장 대비 5거래일 성과의 순위 상관)로 다시 정하기 — `do` 의 '연구소 과제'.

### U-1211-11 · 테마 강세 — 추격 경고 + 유지 확률 기준선 견주기(위험 높음 · 승인)
- **한 일**(커밋 37987e0): ① 실시간 강세 표 위에 '강세 확인용 — 대장주 추격은 모의투자에서 손실' 한 줄(126거래 적중 20.6% · 비용 뒤 −1.09%, R-36 — 같은 시각 KODEX 200 과 거의 같아 장중 추격 매수는 장 흐름과 왕복 비용 약 0.5% 를 못 이김). ② `theme/analyze.py` 채점: 기준선 = 그 시각 칸의 과거 평균 유지율(그날 전 60일 5분 눈금 기록만, 채점과 같은 '30·60분 뒤에도 같은 강세 구간' 규칙, 칸 사례 30 미만이면 모든 칸 평균), 날짜별 `base30`·`base60`, 합계 `score.vs_base` = 브라이어·기준선·개선 %·날짜 묶음 부트스트랩 5% 하한·등급. 통과 문턱이 아직 없어 등급은 관찰·미달·자료 부족까지만(`pass_rule: null`).
- **확인**: 로컬에서 theme.json 의 다른 칸(surv·pairs·recent·calib·기존 날짜별 브라이어)이 고치기 전과 같음. push 로 돈 theme 실행 49106766369 성공 → d3031fa: 30분 뒤 브라이어 0.126 vs 기준선 0.138 → 개선 +8.7%(하한 +5.2%), 60분 뒤 0.158 vs 0.179 → +11.4%(하한 +7.5%), 6일 → 둘 다 '관찰'. 웹판에 등급 표. claude.ai 테마 강세 1797163311-92dc(새 theme.json·last.json 함께).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `vp/study.py` 이론 시험 | 특징 하나·둘 조합을 앞 60% 에서 골라 시간 단위 × 대상 16 × 갈래 × 방향마다 6개 — 시험 3,500건 | `vp/theories.json` 의 11개만 × 시간 단위 5 × 묶음 2 = 110건(고르는 단계 없음) |
| `vp/theories.json` | 없음 | 새 파일(미리 정한 이론 11개, 바꾸기는 사용자 결정) |
| `.github/workflows/vp.yml` 입력 지문 | `vp/*.py rules.json universe.json` | + `vp/theories.json` |
| `vp/rules.json` · RULES_SHA · 등급 함수 · 매물대 계산 · 수집 | 그대로 | 수정 없음 |
| 매물대 화면(웹판 · claude.ai) | 「이론과 검증」 펼친 채, 이론 = 조건만 | 접기, 펼치면 미리 정한 이론 목록 · 표에 번호·이름 |
| 종목 패턴 화면(웹판 · claude.ai) | 정렬 기본 1거래일 상승 확률(시장 보정), 상세 = 방향 확률 → 수급 주체 | 정렬 기본 주도 주체 5일 수급, 확률 = '관찰 — 매수 후보 아님' + 모의투자 손실 한 줄, 상세 = 수급 주체 → 방향 확률 |
| 종목 패턴 계산 · 장부 · `stockpat/rules.json` · signals.json | 그대로 | 수정 없음 |
| `theme/analyze.py` 채점 | 날짜별 브라이어만 | + 기준선 브라이어(날짜별 `base30`·`base60`) · `score.vs_base`(개선 % · 부트스트랩 하한 · 관찰/미달/자료 부족) |
| 테마 강세 화면(웹판 · claude.ai) | 경고 없음 · 브라이어만 | 추격 경고 한 줄 · 기준선 견주기 표 · 날짜별 기준선 |
| 테마 유지 확률 계산(rt.py) · 유지 표 · 다른 통계 | 그대로 | 수정 없음 |
| `ops/upgrade_queue.json` U-1211-9 · 10 · 11 | approved | done |
| 수리 요청 `upgrade:U-1211-9` · `-10` · `-11` | 열림 | `ops-sync` 가 queue push 를 받아 뺌(직접 고치지 않음) |

- **남은 일(사용자 결정 필요, 고치지 않음)**: ① 테마 강세 유지 확률의 **통과 문턱**(예: 개선 % 와 부트스트랩 하한이 각각 몇 % 넘으면 통과)을 정해 주시면 '관찰' 다음 '통과' 표시를 붙일 수 있습니다. ② 매물대 이론 목록을 더하거나 빼는 것도 사용자 결정입니다(늘리면 시험 수가 다시 늘어남).
- **알아 두실 것**: 매물대 '관찰' 수가 83 → 5 로 준 것은 시험을 줄여서이지 성적이 나빠진 것이 아닙니다. 지난 탐색 결과는 vp-data `out/theories.json` 이전 커밋에 남아 있습니다.

## 2026-12-13 09:49~09:52 KST · upgrade:U-1213-2 · U-1213-3 · 업그레이드 2건(선물옵션 build 취소 · 통합 결론·테마 앞 실행 확인)

- **열린 요청 2건 모두 처리**: 고장 요청 없음, 모의투자 연구소 항목 없음. `created` 같아 번호 순서(U-1213-2 → U-1213-3). 커밋 ece66c2.

### U-1213-2 · 선물옵션·미국 옵션 — 늦은 예약이 취소된 뒤에도 build 가 끝까지 돎(위험 낮음)
- **문제**: U-1203-3 으로 build 에 넣은 깨우기 중복 확인(guard)이 실행을 취소해도 build 가 멈추지 않음(7일 50번·약 233분, 시각만 바뀐 main 커밋).
- **원인**: build 작업 `if` 가 `always()` 로 시작 — GitHub 는 취소 때 돌고 있는 작업의 if 를 다시 따져 참이면 멈추지 않음.
- **한 일**: `do` 그대로 `always()` 한 단어만 `!cancelled()` 로(주석에 날짜·번호).
- **확인**: ① `yaml.safe_load` 읽힘, GitHub 워크플로 상태 `active`(push 뒤). ②~⑤(늦은 예약 실행의 build 단계 cancelled·3분 이하·커밋 없음, 깨우기·workflow_run 실행은 그대로 성공, ops-audit 중앙값 3분 아래)는 다음 늦은 예약 실행·다음 ops-audit 에서. fo-dashboard 는 손으로 돌리지 않음(KIS 조회·커밋이 생김 — `do` 의 하지 말 것).

### U-1213-3 · 통합 결론 — 앞 실행이 취소·건너뜀이어도 verdict·theme 가 돎(위험 낮음)
- **문제**: verdict(7일 약 189번)·theme(약 25번) workflow_run 실행이 앞 실행 skipped·깨우기 중복 정리 cancelled 뒤에도 헛계산.
- **원인**: 두 파일의 build 작업에 앞 실행 결과를 보는 조건이 없음.
- **한 일**: `do` 그대로 두 파일 build 작업에 `if` 한 줄 추가(이전 if 없음) — 앞 실행이 skipped 이거나 schedule 로 시작해 cancelled 일 때만 건너뜀.
- **확인**: ① 두 파일 yaml 읽힘, GitHub 상태 둘 다 `active`. theme.yml 이 바뀌어 push 로 돈 theme 실행 49047752325 success(push 는 조건 참 → 그대로 돎). ②~④(다음 평일 24시간 workflow_run 실행의 skipped/success 갈림, verdict.json·theme.json 갱신 시각, 감시 run:verdict·run:theme)는 다음 평일에.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `fo-dashboard.yml` build `if` | `always() && (… workflow_run.conclusion == 'success')` | `!cancelled() && (… workflow_run.conclusion == 'success')` |
| `verdict.yml` build `if` | 없음(늘 돎) | `event_name != 'workflow_run' \|\| !(앞 conclusion == 'skipped' \|\| (앞 conclusion == 'cancelled' && 앞 event == 'schedule'))` |
| `theme.yml` build `if` | 없음(늘 돎) | 위와 같음 |
| krx·open 작업 · guard 단계 · cron · concurrency · 한국투자·KRX 단계 · `fo/`·`verdict/`·`theme/` 계산 코드 · 깨우기 표 · verdict 예비 예약 · money.yml | 그대로 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(값·카톡·예약 시각 변화 없음) |
| `ops/upgrade_queue.json` U-1213-2 · U-1213-3 | open | done |
| 수리 요청 `upgrade:U-1213-2` · `upgrade:U-1213-3` | 열림 | `ops-sync` 가 queue push 를 받아 뺌(직접 고치지 않음) |

- **알아 두실 것**: 앞으로 Actions 목록에 verdict·theme 의 'skipped'(몇 초) 실행이 늘어나는 것은 정상입니다. 같은 꼴의 us-walls·occ-walls·audit(U-1213-1)·money(U-1213-4)는 승인 항목이라 이번에 손대지 않았습니다.

## 2026-12-12 09:49~09:52 KST · upgrade:U-1212-2 · 업그레이드 U-1212-2 · X-Ray 신호 검증

- **열린 요청 1건 처리**: 고장 요청 없음, 모의투자 연구소 항목 없음.
- **문제**: 감시(`watchdog.py`)가 X-Ray 채점(`xray.yml`)을 보지 않음 — 12/11 첫날 16:47 예약이 돌지 않았는데 감시가 몰랐음(ops-audit 12/12 07:18 `coverage.unwatched = ['xray.yml']`).
- **원인**: `RUNS` 목록에 `xray.yml` 줄이 없음(12/11 새로 만든 워크플로).
- **한 일**: `do` 그대로 `RUNS` 끝에 한 줄 추가 — 커밋 1862d80.
- **확인**: ⓐ `python3 -m py_compile watchdog.py` 통과. ⓑ `RUNS` 52 → 53, `run:xray` 있음. ⓒ 저장소 사본에서 `WATCHDOG_DRY=1 python3 watchdog.py`(실제 GitHub 자료, 다시 돌리기 없음): "항목 77개 · 열린 문제 0개 · 알림 0통 · 확인 불가 0개" — `run:xray` 문제 없음. ⓓ 감사(`ops/audit.py` `coverage()`)와 같은 식으로 셈: unwatched 0. 다음 ops-audit 에서 최종 확인.
- **본 것**: xray 의 예약 실행은 지금까지 1건뿐 — 12/11 16:47 예약이 **17시간 4분 늦게** 12/12 09:51 시작(48908750596)해 첫 단계 「깨우기 중복 확인」에서 스스로 취소(정상 동작). 시간 초과가 아닌 취소라 감시는 실패로 세지 않음. 12/11 손 실행 6번(마지막 22:53, 48796470824)은 모두 성공. `event='schedule'` 이라 손 실행은 세지 않고 예약·깨우기 실행만 봄.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watchdog.py` `RUNS` | 52줄 — `xray.yml` 없음 | 53줄 — `run:xray`(xray.yml · main · need 1 · grace_h 0 · 다시 돌리기 허용 · 수리 요청 · 예약·깨우기 실행만) |
| `xray.yml` · `xray/rules.json` · RULES_SHA · `xray/analyze.py` · 깨우기 표 · `FRESH` | 그대로 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| `ops/upgrade_queue.json` U-1212-2 | open | done |
| 수리 요청 `upgrade:U-1212-2` | 열림 | `ops-sync` 가 queue push 를 받아 뺌(직접 고치지 않음) |

## 2026-12-11 20:49~21:20 KST · upgrade:U-1210-4 · U-1211-3 · 업그레이드 2건(장중 수급 수집기 · 종목 패턴 저장 방식)

- **열린 요청 2건 모두 처리**: 고장 요청 없음, 모의투자 연구소 항목 없음. `created` 순서(U-1210-4 → U-1211-3).

### U-1210-4 · 장중 수급 수집기 — 커밋 뒤 수집 파일 다시 열기(위험 낮음 · 대시보드 연구소)
- **문제**: 12/10 장중 선물 수급·프로그램 기록이 11:12~12:10 · 12:40 뒤 저장 안 됨(intraday-flow 의 12-10 파일 다섯 개 모두 마지막 줄 12:39~12:40 — 기본 1,487줄·x 1,487줄·prog 278줄·opt 10,758줄·spread 1,833줄).
- **원인**(연구소 진단 그대로, 이 세션에서 재현): `reach/flow.py` 의 `commit()` 이 같은 가지의 다른 커밋('선물 롤오버 기록') 위로 `pull --rebase` 하면 git 이 수집 파일을 새로 써서, 열어 둔 파일 손잡이가 지워진 옛 파일을 가리킴.
- **한 일**: 연구소 가지 `lab/20261210-flow-reopen`(8eed8af)을 장 마감 뒤 그대로 반영(main 의 flow.py 가 그 가지의 부모와 같아 충돌 없음) — 커밋 f978da3. 
- **확인**: `py_compile` 통과. 장난감 저장소(실제 `commit()`·`union_csv()` 를 flow.py 에서 그대로 떼어 씀)에서 '다른 수집기가 같은 가지에 다른 파일 커밋 → 우리 커밋 → 한 줄 더 쓰기': 고치기 전 `['ts','r1','r2']`(r3 사라짐) · 고친 뒤 `['ts','r1','r2','r3']`(원격에도 있음). 다시 돌리지 않음(장 밖 — 돌려도 수집 없음). **실제 확인은 12/14(월)부터** '장중 선물 수급' 30분 커밋마다 `flow/2026-12/날짜_x.csv` 가 바뀌는지, 늦어도 2027-03 만기 주간 연구소 수집 재기에서 x·prog 가 15:4x 까지.
- **함께 본 것 ①**(do): 12/10 오후 판(`reach/intra.py` `live_opt` 가 `_flow/…_opt.csv` 를 읽음)은 12:40 에 끊긴 파일을 읽었음 — 13:00판 옵션 값은 12:39 값(oimd 1.7118 등), **14:50판·15:40판은 oimd·oimw·oskew·odimd 가 빈칸**(opcr 만 옛 값 0.0809·0.2004), 20:10판은 15:40판 옵션 값을 씀. 세 판의 상태 문구는 비어 있었음(그 판 모형이 옵션 값을 쓰지 않아 확률에는 들어가지 않음 — `_uses` 판정). 되살릴 수 없음(원자료 없음).
- **② 만기 주간**: 반영 완료 — 다음 만기 주간(2027-03-05~03-11) 전.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach/flow.py` 30분 커밋 뒤 | 수집 파일 다섯 개(fh·fx·fp·fo_·fs_)를 처음 연 그대로 계속 씀 | 커밋 바로 뒤 다섯 개를 닫고 같은 경로로 다시 엶(머리줄은 파일이 있으면 안 씀) — 줄마다 `# 2026-12-10 연구소` 주석 |
| 한국투자 호출 수 · 수집 간격 · 판 계산 · `deriv/` | 그대로 | 수정 없음 |
| 12/10 빠진 줄 | 없음 | 그대로(추정으로 채우지 않음) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| `ops/upgrade_queue.json` U-1210-4 | open | done |

### U-1211-3 · 종목 패턴 저장 방식(위험 높음 · 사용자 승인 12/11 09:39 — ① 진행, ② 는 (가) CORS 시험 뒤 안 되면 (나) ①만)
- **문제**: 종목 패턴이 저장소를 하루 약 43MB 키움(stockpat-data 25.3MB + stockpat-web 약 18MB). GitHub size 12/11 20:5x 974,809KB.
- **원인(더 본 것)**: 저녁 수집이 출처(투자자·공매도·대차·프로그램·신용) 순서로 885종목을 돌며 종목 파일을 통째로 다시 쓰고, 12분마다 중간 커밋 → 한 저녁에 종목 파일 한 개가 4번까지 새 개체가 됨(바뀐 줄은 파일당 몇 줄). 12/10 저녁: 커밋 4개 · 새 개체 25.2MB.
- **한 일 ①**: 커밋 c648392 — 새 `stockpat/store.py`(바탕 `s/코드.csv` + `d/YYYYMMDD.csv` 덮어 읽기 · 바뀐 줄만 적기 · `--export` 로 예전 꼴 만들기), `collect.py`(종목마다 fill 앞 서명과 견주어 바뀐 줄만 d/ 로, 중간·마지막 커밋 때 바뀐 날짜 파일만 씀), `core.load_stock`(줄 목록도 받음), `analyze.py`(Store 로 읽음), README·stockpat.yml 머리 주석. stockpat-data 가지 README 도 고침(b9bdb78). `s/` 는 12/11 저녁 21:15 커밋(옛 코드의 마지막 저녁) 상태로 얼림 — 지우지 않음.
- **② 조사·시험**: 웹판 `docs/stockpat/index.html` 은 `https://raw.githubusercontent.com/june1579-cmd/kospi-dashboard/stockpat-web/s/코드.json.gz?t=5분단위` 를 fetch(실패하면 `data/s/코드.json`), claude.ai 종목 패턴 판은 바깥 주소를 못 읽어 같은 가지 `art/s/*.json`(최대 100개)을 파일로 올려 씀. (가) 릴리스 첨부 파일: 저장소의 기존 릴리스(signal-a-data-v1) 파일 주소에 Origin 을 붙여 받아 보니 `github.com/…/releases/download/…` 이 302 로 넘기면서 **Access-Control-Allow-Origin 머리글이 없음**(raw 는 `*`) → 브라우저 fetch 가 막힘. 사용자 선택대로 **(나) ①만** — stockpat-web 은 그대로.
- **확인**: ⓐ 12/10 저녁 수집을 새 방식으로 다시 놓기(바탕 963f884 의 s/, 중간 커밋 0f8f4fc·289bb03·b01473e·8db67da 의 s/ 를 fill 결과로 넣음): 합친 885파일이 8db67da 의 s/ 와 **글자까지 같음(다른 파일 0)**, 새 개체 1.1MB(압축 뒤 0.49MB) — 예전 25.2MB. ⓑ 같은 날 자료로 `analyze.py --mode analyze` 를 예전 s/ 와 새 방식(바탕+d/)에 각각 돌림: stockpat.json 의 grades·adj·ledger.summary 같음, 다른 칸은 `built` 시각뿐, signals.json 도 `built` 만 다름, 로그 줄 같음. ⓒ 가짜 한국투자(호출 없음)로 collect 를 2종목 돌림: s/ 그대로(md5 같음), d/20261211.csv 만 생김, 두 번째 실행 같은 결과. ⓓ Actions sample(005930·000660) 48780955728 성공 — 호출 2번, 바뀐 줄 없어 d/ 없음, s/ 안 건드림. **저녁 두 번 새 개체 5MB 아래·size 하루 +20MB 아래·웹판/claude.ai 종목 상세 열림은 다음 운영 점검(12/14 저녁 뒤)에서 확인.**

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| stockpat-data 원자료 저장 | 저녁마다 `s/코드.csv` 885개를 통째로 다시 씀(12분마다 중간 커밋) | `s/` 는 12/11 저녁 상태로 얼린 바탕(그대로 둠) · 새로 생기거나 바뀐 줄만 `d/YYYYMMDD.csv`(code + 같은 칸), 커밋 때 바뀐 날짜 파일만 씀 |
| `analyze.py` 읽기 | `s/코드.csv` 하나 | 바탕 위에 같은 날짜 `d/` 줄을 덮은 1년 묶음(`Store.list_rows`) — 계산은 같음 |
| `core.load_stock` | 파일 경로만 | 파일 경로 또는 줄 목록 |
| stockpat-web(웹판 가지) · `stockpat.yml` 저장 단계 | 저녁마다 부모 없는 커밋으로 덮어씀 | 수정 없음((가) CORS 안 됨 → (나)) |
| `stockpat/rules.json` · RULES_SHA · 판정·확률 계산 · 장부 지난 줄 · 화면 · 지난 커밋·가지 · 한국투자 호출 수 | 그대로 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(읽는 자료 같음) |
| `ops/upgrade_queue.json` U-1211-3 | approved | done |

- **알아 두실 것**: ① sample 실행이 대상 목록(universe.json)을 그 시각 theme-data 로 다시 만들어 863종목이 됨(원래 sample 동작 — 다음 저녁 실행이 다시 만듦). ② 모의투자 연구소의 `paper/research/batch_1211.py` 는 예전 `s/코드.csv` 꼴을 읽음 — 12/14 뒤 자료로 다시 돌릴 때는 `python stockpat/store.py --sd <사본> --export <폴더>` 로 만든 폴더를 주면 같은 꼴(바꾸지 않음, 연구소 몫). ③ stockpat-web 이 저녁마다 약 18MB 를 계속 더하므로 하루 증가가 +20MB 기준에 걸칠 수 있음 — 그때는 사용자 결정(웹판 종목 상세를 압축 파일 하나로 묶거나 바뀐 종목만 올리기 등).

## 2026-12-11 09:49~09:58 KST · upgrade:U-1210-3 · U-1211-1 · U-1211-2 · 업그레이드 3건(감시·수리·업그레이드 · AI 경고판 · 돈의 흐름)

- **열린 요청 5건 중 처리 3건**: 고장 요청 없음, 모의투자 연구소 항목 없음. 한 회차 3건 한도·`created` 순서. **U-1210-4**(장중 수급 수집기)는 `do` 가 '장 마감 뒤(15:50 뒤) main 에 반영'이라 장중(09:49)인 이번 회차에서 손대지 않음(open 그대로) → 20:47 회차 몫. **U-1211-3**(종목 패턴 저장 방식, 사용자 승인)은 같은 시각(08:51) 세 건 가운데 대기열 순서 마지막이라 다음 회차 몫(approved 그대로) — 저장소 1GB 권장선까지 약 1.5일이라 20:47 회차가 먼저 할 것.

### U-1210-3 · 자료 수집 현황·총괄 요약 몰아 올리기(위험 높음 · 사용자 승인 12/11 09:39 — datahub 10분 · ops-hub 5분)
- **문제**: datahub-data(107KB)·hub-data(62KB) 덮어쓰기 가지에 24시간 성공 183·202번 통째 사본 → 저장소 하루 약 20MB.
- **한 일**: 새 `ops/debounce.py`(읽기만 — `wait`: 가지의 마지막 올림 커밋 시각 + N분까지 기다림 / `same`: gen·gen_ts·api_calls 칸과 두 판 자신(datahub·ops-hub 실행, 두 가지)의 줄을 빼고 비교해 같으면 안 올림, 단 마지막 올림이 60분 넘었으면 올림 — 웹판 '자료 상태 확인 N분 전'·7시간 멈춤 경고가 옛 시각을 보지 않게). 커밋 8838135.
- **읽는 곳·늦어지는 만큼**(바꾸기 전 조사): 웹판 자료 수집 현황 `docs/datahub/` 가 datahub-data/status.json 을 60초마다 직접 읽음 · 총괄 웹판 `docs/ops/hub.js` 가 자료 칸을 2분마다(Worker `/dh` 60초 보관) → **최대 10분 + 계산 1~2분 늦게** 바뀜. 총괄 웹판 진행 표시·대기열(live.json — Worker 15초 보관·15초마다, 직접 읽기 2분)·실행 기록(runs.json 5분마다, Worker 60초 보관) → **최대 5분 + 만들기 1분**.
- **확인**: 두 YAML 문법 통과. 이 세션에서 경우별 시험(같은 사본 same · 시각 칸만 바꿈 same · 내용 바꿈 diff · 60분 넘음 diff · 없는 가지 → 기다리지 않음·diff). 실제 실행: ops-hub 48685512629·48685660472 는 기다리다(94초) 새 실행에 취소(설계대로, 시간 초과 아님 — 감시는 30분 넘게 돈 취소만 실패로 봄), 48685957477 '5분 지남, 바로 계산' → '올림: hub-data 09:57:13' 성공. datahub 손 실행 48685796672 '29초 기다림' → '올림: datahub-data 09:56:27' 성공. **24시간 '올림' 줄 수(하루 60번 아래)·GitHub size 하루 증가는 다음 운영 점검에서 확인.**

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `datahub.yml` concurrency | cancel-in-progress false(줄 서기) | true — 기다리는 앞 실행을 취소, 마지막 실행만 올림 |
| `datahub.yml` 단계 | 받기 → 계산 → 매번 datahub-data 덮어쓰기 | 맨 앞 '몰아 올리기 — 마지막 올림 뒤 10분까지 기다림' · 올리기 전 시각 칸만 다르면 안 올림(60분 넘으면 올림) · 로그 '올림:' 줄 |
| `datahub.yml` 시간 제한 | 12분 | 25분(기다림 몫) |
| `ops-hub.yml` 단계 | 만들기 → 매번 hub-data 덮어쓰기 | 맨 앞 5분 기다림 · 같은 비교 · '올림:' 줄(cancel-in-progress 는 원래 true) |
| `ops-hub.yml` 시간 제한 | 8분 | 15분 |
| 다른 워크플로의 커밋 방식 · 가지 · 자료 내용 · 화면 · 30분 예비 예약 · main 예비 사본(21시 뒤 하루 한 번)·목록 main 커밋 | 그대로 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(자료가 늦게 바뀔 뿐) |
| `ops/upgrade_queue.json` U-1210-3 | approved | done |

### U-1211-1 · AI 경고판 push 충돌(위험 낮음)
- **문제·원인**: 요청이 1분 안에 두 번 오면 줄 선 두 번째 실행이 요청 커밋(옛 상태)에서 계산 → state.json·status.json·news.json 충돌 → 'push 실패'(48008757216 · 48527253243, 7일 2번).
- **한 일**: `ai-board.yml` 만 — 커밋 67ea616. 계산·경계값·알림 판정·cron·트리거·concurrency·카톡 부르기 조건은 그대로.
- **확인**: YAML 문법 통과, verdict.yml '결과 저장'과 나란히 대조(같은 꼴, 다른 점: 기존 push 되풀이 5번 안에서 다시 계산 3번). 장난감 저장소에서 같은 꼴 재현(앞 실행이 state.json 을 먼저 올림) → '다른 실행이 먼저 올려 충돌 — 최신 main 위에서 다시 계산(1)' → 원자료 다시 놓고 계산해 올림(rc 0, 앞 실행 결과 위에 쌓임). 다시 계산한 status.json 은 built_at 이 늘 바뀌고 alert.kakao 는 최신 상태 기준으로 다시 판정 → 같은 변화로 카톡이 두 번 나가지 않음. **실제 두 번 요청 날의 두 실행 성공은 다음 운영 점검에서 확인.**

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ai-board.yml` 받기 | `actions/checkout@v4`(실행을 만든 커밋) | `ref: main`(시작하는 때의 최신 main) |
| `ai-board.yml` 원자료 | 수집 뒤 보관 없음 | '이번 실행의 원자료 보관' — out/ai_feed.csv·ai_feed_hist.csv → $RUNNER_TEMP/aifeed |
| `ai-board.yml` 결과 저장 | pull --rebase·push 5번 되풀이(충돌이면 못 풀고 'push 실패') | 충돌이면 rebase --abort → fetch·reset --hard origin/main → 원자료 다시 놓고 `python ai_board.py --trigger …`(같은 명령·같은 env) → 같은 꼴로 commit → push, 다시 계산 최대 3번. 끝내 못 올리면 'push 실패' exit 1 |
| `ai_board.py`·`ai_feed.py`·cron·트리거·concurrency·카톡 부르기·다른 워크플로 | 그대로 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| `ops/upgrade_queue.json` U-1211-1 | open | done |

### U-1211-2 · 새 워크플로 2개 감시·README(위험 낮음)
- **한 일**: `do` 그대로 — 커밋 43ea840.
- **확인**: `python -m py_compile watchdog.py` 통과. `WATCHDOG_DRY=1` 로 실제 자료에 두 항목 check_run → 둘 다 문제 없음(money-roll 12/11 08:43 깨우기 48675161873 성공 · watch-alert 12/10 '(시험)' 48454987671 등 성공). RUNS 50 → 52. README grep money-roll·money-roll-probe 있음. coverage.unwatched·readme_missing 은 다음 ops-audit 에서 확인.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watchdog.py` RUNS | 끝이 run:vp | run:money-roll(need 1 · event schedule — 깨우기 실행도 셈, run:money-rt 와 같은 꼴) · run:watch-alert(need 1 · event 없음, run:usx-alert 와 같은 꼴) — 둘 다 rerun False · repair True, 줄마다 `# 2026-12-11 업그레이드 요청 U-1211-2` |
| `README.md` 「돈의 흐름」 | money-roll·money-roll-probe·flow/roll 없음 | 워크플로 칸에 money-roll(만기 주간 08:43·11:58 출발 — 30초 중계, 깨우기 대상)·money-roll-probe(로그만), 자료 칸에 intraday-flow 가지 flow/roll/날짜.csv |
| 다른 감시 항목·need·grace_h · 워크플로 파일·cron·깨우기 표 · 카톡 형식 · README 다른 내용 | 그대로 | 수정 없음 |
| `ops/upgrade_queue.json` U-1211-2 | open | done |

- **남은 일**: U-1210-4(15:50 뒤 반영 — 20:47 회차) · U-1211-3(종목 패턴 저장 방식 — 20:47 회차, 저장소 1GB 권장선이 가까우므로 먼저).

## 2026-12-10 09:47~09:53 KST · upgrade:U-1210-2 · 업그레이드 U-1210-2 · 감시·수리·업그레이드

- **문제**: 12/09 새로 생긴 정기 워크플로 4개(stockpat·stockpat-rt·watch-rt·vp)와 웹판 자료 2개(`docs/stockpat/data/stockpat.json`·`docs/vp/data/vp.json`)가 감시 밖 — 실패하거나 멈춰도 아무도 모름. README 에 ops-hub·ops-hub-deploy 이름 빠짐(ops-audit 12/10 07:18 coverage.unwatched 5·readme_missing 2, 그중 stockpat-probe 는 업그레이드 에이전트가 no_watch 로 따로 처리).
- **원인**: 새 판을 만들 때 감시 표·README 를 함께 고치지 않음(고장 아님).
- **한 일**: `do` 그대로 — watchdog.py RUNS 끝(run:ops-hub 다음)에 4줄, FRESH 끝에 2줄, 줄마다 `# 2026-12-10 업그레이드 요청 U-1210-2`. event='schedule' 은 theme-rt·money-rt·usx-rt 와 같은 꼴이라 깨우기(`· 깨우기`)·정시 시계 실행도 예약 실행으로 셈(check_run 의 같은 분기). vp 는 workflow_run 으로 도므로 event 없음(do 대로). 커밋 fc3e399.
- **확인**: `python -m py_compile watchdog.py` 통과. 시험 사본에서 `WATCHDOG_DRY=1` 로 실제 자료에 돌림 — 고치기 전 항목 68개 → 고친 뒤 74개(+6) · 열린 문제 0 · 알림 0 · 확인 불가 0. 새 4줄 check_run 모두 문제 없음(stockpat 12/10 07:47 48424002110 성공 · vp 12/10 09:30 48440335838 성공 · watch-rt 48434035585 성공 · stockpat-rt 최근 깨우기 실행 진행 중). 웹판 자료 마지막 갱신 stockpat 12/10 07:49 · vp 12/10 09:31(128시간 기준 안). README grep ops-hub·ops-hub-deploy 있음. ops/audit.py coverage() 와 같은 식으로 계산 — unwatched [] · readme_missing [](다음 ops-audit 에서 다시 확인됨).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watchdog.py` RUNS | 끝이 run:ops-hub | run:stockpat(need 1)·run:stockpat-rt(need 1)·run:watch-rt(need 1) — event schedule(깨우기 포함), run:vp(need 2) — 모두 rerun False · repair True |
| `watchdog.py` FRESH | 끝이 stale:kis-token | stale:stockpat·stale:vp — age 128시간 · repair True |
| `README.md` 「감시·수리·업그레이드」 워크플로 칸 | ops-hub·ops-hub-deploy 없음 | `ops-hub`(… + 30분 예비 — 총괄 웹판 요약 hub-data) · `ops-hub-deploy`(push 때만 — 총괄 실시간 창구 배포) 더함 |
| 다른 감시 항목·need·grace_h, 네 워크플로 파일·cron·`ops/wake`, 카톡 형식 | 그대로 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| `ops/upgrade_queue.json` U-1210-2 | open | done — ops-sync 가 수리 요청에서 뺌 |

## 2026-12-09 20:47~21:05 KST · upgrade:U-1208-2 · 업그레이드 U-1208-2 · 테마 강세

- **문제**: 테마 강세 전 종목 일봉(theme-data 가지 `daily/2026-07.csv.gz`)에 2026-07-07 · 07-08(코스피 −4.91% · −5.35%) 이틀이 통째로 없음. 사용자 승인(approved), 14:58 회차가 까닭을 고치고(e7e3dbc) 받기만 20:10 뒤로 남김.
- **원인**(14:58 회차가 찾음): 일봉 처음 받기의 150일 고정 창 07-07~12-03 이 102거래일이라 한국투자가 최근 100줄만 돌려줘 앞 이틀이 잘림. 다음 창부터 받은 가장 이른 날 하루 전에서 끝나도록 이미 고쳐 둠.
- **한 일**: 20:49 Actions → theme-hist → Run workflow(redo = 2026-07-07,2026-07-08) 한 번(실행 48295264823, 20:49~21:01 성공). 2,657종목 조회 · 성공 2,621 · 한도·오류 8 · 호출 간격 그대로. 다른 날짜·grp5·pred·eod 손대지 않음. 오늘 20:25 정기 theme-hist(48291296110)는 이미 끝난 뒤라 겹치지 않음.
- **확인**: theme-data b4fb362(21:01) — `daily/2026-07.csv.gz` 07-07 2,621종목 · 07-08 2,621종목(앞뒤 07-06·07-09 도 2,621). 자료 수집 status.json(datahub-data, 21:02) '전 종목 일봉' 빠진 날 2 → 0(304일, 2025-09-10~2026-12-09). theme 통계 48297391624 성공 → `docs/theme/data/theme.json` 21:02(c7af92e).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| theme-data `daily/2026-07.csv.gz` | 07-06 다음 07-09(07-07·07-08 없음) | 07-07·07-08 각 2,621종목 더함(한국투자 원값, 추정 없음) · b4fb362 |
| 자료 수집 '전 종목 일봉' 빠진 날 | 2(07-07·07-08) | 0 |
| `docs/theme/data/theme.json`(일봉 250일 관계) | 20:27 계산(두 날 빠짐) | 21:02 다시 계산(두 날 들어감) · c7af92e |
| `theme/hist.py` · `theme-hist.yml` 코드 | 그대로 | 수정 없음(14:58 회차 e7e3dbc 그대로 사용) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(자료만 바뀜) |
| `ops/upgrade_queue.json` U-1208-2 | approved | done — ops-sync 가 수리 요청에서 뺌 |

## 2026-12-09 14:58~16:15 KST · 사용자 승인 14건 1회 실행 · upgrade:U-1207-6 · U-1207-4 · U-1206-1 · U-1208-9 · U-1206-2 · U-1209-3 · U-1206-5 · U-1208-10 · U-1209-4 · U-1208-2 · U-1206-10 · U-1208-3 · U-1206-9 · U-1208-8

- **문제**: 사용자가 12/09 대화에서 승인 대기 16건 가운데 14건을 '추천대로' 승인하고 "10분 뒤 예약으로 진행"을 지시(커밋 c4a84a6) — 정기 회차(09:47·20:47)를 기다리지 않고 한 번에 처리하는 1회 실행. 한 회차 3건 한도 대신 지시된 순서(①~⑬)대로 처리. 보류 2건(U-1206-12·U-1209-1)은 손대지 않음. 고장 요청 없음.
- **처리 결과**: done 12 · 남김 1(U-1208-2 — 받기는 20:10 뒤, approved 그대로) · 손대지 않음 1(U-1209-4 — 12/09 15:02 사용자가 종목 패턴을 만든 대화에서 직접 승인·"다른 에이전트는 손대지 않기", 그 대화가 1a5aa92·63fea96 으로 처리하고 15:34 done) · failed 0.
- **지킨 것**: 장중(~15:30)에는 워크플로를 손으로 부르지 않음(wake-deploy 는 push 로 저절로 돎) · KRX 로그인 워크플로 손 실행 없음 · 저장소 코드는 문법 확인과 감시의 가짜 시각 시험만(그 밖의 확인은 받은 자료로 따로 계산) · 비밀값·Claude 예약 작업·사용자 PC 손대지 않음.

### ① upgrade:U-1207-6 · 통합 결론 코스피200 '장 마감 뒤' 기준 종가 빈칸
- **원인**: 15:5x 계산 때 기준일 코스피200 종가(선물옵션 자료 `docs/fo/data/kr_fut.csv`)가 아직 들어오지 않아 `c[-1]` 이 빈값 → 그 줄들(12/03·12/04·12/07·12/08 15:5x, h=1~10)의 base_close·범위가 빈칸으로 적히고, 채점 `act > 빈값` 이 늘 거짓이라 오른 날도 '틀림'.
- **확인**: 15:05 계산(59adade) — k200 장 마감 뒤 줄 ret 채워짐(base_fill), 12/03 15:54 h=1 ret −5.26 · hit false · Brier 0.2894 그대로(이미 맞게 채점된 3줄 같음), 12/07 15:55 h=1(12/08 +1.87%)·12/04 15:55 h=2(+1.19%) 틀림 → 맞음 — k200 1일 적중 3/10 → 4/10, 2일 0/6 → 1/6. 오늘 15:54 계산은 코스피200 종가가 아직 없어 k200 줄을 적지 않았고(코스피·코스닥 20줄만), 선물옵션 15:55 갱신 뒤 15:56 계산(611aebc)이 기준 종가 808.73·80% 범위가 있는 k200 10줄을 적음.

### ② upgrade:U-1207-4 · 감시 stale:usk 주말 거짓 경보
- **확인**: py_compile 통과. 저장소 밖 가짜 시각 시험 8가지 통과 — 토 07:27 마지막 → 일 23:38·월 08:38·월 23:59 문제 아님, 화 16:01 문제(월 19:27·화 07:17 둘 다 빠짐), 수 07:27 → 목 23:28 문제(평일 40시간 그대로)·목 23:26 문제 아님, 지난 거짓 경보(12/05→12/06 23:38) 문제 아님, 다른 감시(stale:ai 30시간)는 주말도 그대로. 실제 자료(마지막 12/09 07:27, 지금 15:03) 문제 아님. 12/13~14 주말에 거짓 경보가 없는지는 그때.

### ③ upgrade:U-1206-1 · U-1208-9 · 깨우기 표 한 번에
- **확인**: krx-pub-watch REST disable → `disabled_manually`(pub-watch 는 12/03 부터 꺼짐). wake-deploy 48241003422 성공(15:05~15:06) → `ops/wake/active.json` workflows 31 → 30(pub-watch·krx-pub-watch 없음, lab-ledger 있음) · entries 83 → 74(요청을 쓸 때 58 이던 표가 그 사이 늘어남 — 빠진 칸 10은 같음, lab-ledger 21:45 1칸 더함) · skipped []. krx-lock 오늘 기록의 krx-pub-watch 는 07:36 한 번(마지막 깨우기)뿐이고, 끈 뒤의 16:10 칸은 돌지 않음(실행 없음 — 16:11 기준 오늘 줄 잡기 6번: krx-pub-watch 1 · dashboard-update 4 · short-backfill 1). lab-ledger 의 '· 깨우기' 21:45 실행은 오늘 밤 — 다음 회차가 확인.

### ④ upgrade:U-1206-2 · short-backfill 예약 끄기
- **확인**: 워크플로에 예약 없음(workflow_dispatch 만), push(15:09) 뒤 예약 실행 없음(마지막 12/09 09:44). 7일 동안 krx-lock·커밋 없음은 다음 주간 점검에서.

### ⑤ upgrade:U-1209-3 · VIX '주의'는 최근 5개 날짜 안의 차이만
- **확인**: py_compile 통과. 15:43 대시보드 갱신 48245952871(성공, 수집 15:50) — `13_VIX_일별.csv` 40줄·날짜·값이 08:31 판과 같음(12/08 출처만 야후 → CBOE 공식, 값 21.83 그대로), 수집 README '참고'에 11/30·12/01 차이, '주의'는 12/02 한 날만. 12/02 는 오늘 판까지 최근 5개 날짜(12/02~12/08) 안이라 '주의'에 남고 12/10 08:23 판(뉴욕 12/09 확정)부터 빠짐.

### ⑥ upgrade:U-1206-5 · PC '연결 복구' 카톡 몰림
- **확인**: py_compile 통과, 고친 두 함수의 카톡 보내기가 잠금 밖에 1번씩(구문 트리 확인), pc-notify state active. 같은 글이 한꺼번에 올 때 success 1~2 + cancelled 는 다음 끊김 때 확인. PC 반영은 사용자.

### ⑦ upgrade:U-1208-10 · 연구소 대상 목록에 datahub '판이 아님'
- **확인**: lab/config.json pages 에 한 줄(다른 값 그대로). 오늘 21:45 lab-ledger 뒤 '새 판 발견 — 자료 수집' 이 사라지는지는 다음 회차. 참고: docs/vp·docs/watch 가 12/09 새로 생겨 new_pages 에는 그 둘이 남을 수 있음(요청 밖).

### ⑧ upgrade:U-1209-4 · 종목 패턴 편입 — 손대지 않음
- 12/09 15:02 사용자가 종목 패턴을 만든 대화에서 직접 승인하고 "그 대화에서 바로 처리 중(다른 에이전트는 손대지 않기)"로 적음. 그 대화가 1a5aa92(15:11)로 연구소 pages·boards·boards.py·run.py, 검증단 장부(judge/daily.py)·웹판 표, LAB_AGENT.md·JUDGE_AGENT.md 를 처리. 대기열 상태도 그 대화가 15:34 done 으로 고침.

### ⑨ upgrade:U-1208-2 · 테마 일봉 07-07·07-08 — 준비만(approved 그대로)
- **원인**: theme/hist.py 일봉 처음 받기(theme-data 0ded324, 12/03 21:06)가 날짜 창을 150일씩 고정해 옮겼는데, 07-07~12-03 창이 102거래일이라 한국투자가 최근 100줄만 줘서 07-07·07-08 이 잘림(다음 창은 02-07~07-06). 받은 자료로 따로 셈: 옛 방식 12/03 → 빠진 날 07-07·07-08(실제와 같음), 새 방식 → 없음.
- **남은 일**: 20:10 뒤 Actions → theme-hist → Run workflow(redo = 2026-07-07,2026-07-08) 한 번 → daily/2026-07.csv.gz 에 두 날 약 2,600종목씩 → theme 통계 다시 계산 확인(20:47 정기 수리가 이어 받음).

### ⑩ upgrade:U-1206-10 · 검증단 실제 값 따로 확인 → 로그인 없는 GitHub 대조
- **확인**: py_compile 통과. 받은 네이버 응답 두 가지(siseJson·fchart)를 같은 정규식으로 읽어 따로 견줌 — 12/02~12/08 다섯 날 시·고·저·종 최대 차이 0.0000%. 17:51 judge 실행 뒤 `docs/judge/data/realcheck.json` 이 생기는지·18:37 검증단 메모가 그 값을 적는지는 다음 회차가 확인.

### ⑪ upgrade:U-1208-3 · 원/달러·미국 금리 하루 이틀 늦음
- do 에는 dashboard_collect.py 로 적혀 있으나 시트에 넣는 곳은 daily_update.py 라 받는 곳 셋(수집·시트 넣기·fx_daily 출처 표기)만 고침. 지금은 공개 저장소가 12/08 까지 와 있어 예비가 쓰일 날이 없음 — 늦는 날에만 채워짐.
- **확인**: py_compile 통과. 15:43 대시보드 갱신 48245952871 성공·실행 단계 오류 0 — 수집 `16_환율금리_야후.csv` 생김(12/08 10년 5.004 ↔ 본 값 5.01, 원/달러 12/03·12/04·12/07 은 본 값과 같은 값), 원자료 갱신 기록 '원/달러 0일·미국 금리 0일'(오늘은 본 값이 12/08 까지 와 있어 예비를 쓸 날이 없음 — 대조는 통과). 값_교체_기록의 '예비 → 본 값' 내역은 공개 저장소가 늦는 날 생김.

### ⑫ upgrade:U-1206-9 · 웹판 배포 워크플로(손 실행만)
- **확인**: pages.yml 등록(state active, 실행 0번 — push 조건은 꺼 둠). 남은 일(사용자): Settings → Pages → Build and deployment → Source 를 'GitHub Actions' 로(장 마감 뒤·주말 권장), 바꾼 뒤 Actions → pages → Run workflow 로 한 번 돌려 웹판 확인, 바꿨다고 알려 주면 push 조건(main · docs/**)을 켬. 되돌리기: Source 를 'Deploy from a branch(main, /docs)' 로.
- **→ 2026-12-09 17:42**: 설정 전환·첫 배포(손 실행 성공)·push 켬 완료 — 위 '남은 일' 처리됨. → 2026-12-09 17:51 되돌림(봇 커밋이 배포되지 않아 — 아래 '되돌림' 줄).

### ⑬ upgrade:U-1208-8 · PC 분봉 수집기 낮 속도(저장소 사본)
- **확인**: py_compile 통과. 다음 거래일 money-rt 30분별 오류 증가 20~40·수급 오후 오류율 2% 아래는 PC 반영 뒤에야 볼 수 있음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| ① `verdict/build.py` 채점 | 기준 종가가 빈칸이면 `act > 빈값` 이 늘 거짓 → 오른 날도 '틀림', ret 빈칸 | 그 기준일의 실제 종가로 채워 방향·Brier·ret 계산(출력 줄 `base_fill`), 끝내 모르면 채점 안 함. 기록 파일·확률·범위는 그대로 · 762ccbf |
| ① `verdict/build.py` 기록 | 기준 종가를 몰라도 그 대상 10줄을 빈칸으로 적음 | 기준 종가를 모르면 그 대상 줄을 적지 않음 → 뒤이은 계산이 온전한 줄을 적음 |
| ② `watchdog.py` stale:usk | 마지막 갱신 뒤 달력 40시간 → 토 07:27 갱신이면 일 23:27 뒤 거짓 경보 | `skip_weekend=True` — 토·일(한국 시각) 시간을 빼고 40시간(글의 'N시간 전'은 달력 시간 그대로) · ca1c0d0 |
| ③ krx-pub-watch 워크플로 | active — 측정이 끝났는데 평일 9칸이 KRX 줄만 잡음 | disabled_manually(파일·가지·기록 그대로) |
| ③ `ops/wake/targets.json` | 31개(pub-watch·krx-pub-watch 포함, lab-ledger 없음) | 30개(두 개 뺌 + lab-ledger) + _note 두 줄 · 26f2a3e |
| ③ `.github/workflows/lab-ledger.yml` | 입력 date 만, 깨우기 확인 없음, actions read | 입력 slot·run-name '· 깨우기'·첫 단계 깨우기 중복 확인, actions write(늦은 예약 스스로 취소용). 예약·계산·lab/ 그대로 |
| ③ README 「시스템 한눈에」 | pub-watch · krx-pub-watch(… 끝나면 빼도 됨) | 두 행에 '측정 끝(꺼짐)' |
| ④ `.github/workflows/short-backfill.yml` | 매시 17분 예약 — 할 일 0건인데 KRX 줄·시각만 바뀐 커밋 | 예약과 그 설명 주석만 뺌, workflow_dispatch 남김 + 머리 주석 한 줄 · 1b0a8fb |
| ⑤ `dashboard_collect.py` vix_fetch | 40개 날짜의 0.05% 넘는 차이를 모두 '주의'(1월 말까지 이어짐) | 최근 5개 날짜 안의 차이만 '주의', 오래된 차이는 '참고'(README). 비교·CSV 칸·우선순위·days=40 그대로 · 88bac61 |
| ⑥ `.github/workflows/pc-notify.yml` | 같은 글이 몰려도 모두 보냄(7~23통) | concurrency — 같은 종류·같은 글이면 도는 것 1 + 기다리는 것 1, 나머지 취소 · 201f1b0 |
| ⑥ `kis/pc/collector.py` _up·_down(저장소 사본) | 잠금 없이 상태를 읽고 지워 스레드마다 카톡 | net_lock 안에서 한 스레드만 바꾸고 카톡은 잠금 밖에서 한 번 |
| ⑦ `lab/config.json` pages | datahub 없음 → 매일 '새 판 발견' 헛 과제 | "datahub": "판이 아님 — 자료 수집 현황(운영)" · 3dd1ff5 |
| ⑧ U-1209-4 | — | 수정 없음(다른 대화가 1a5aa92 로 처리) |
| ⑨ `theme/hist.py` 일봉 받기 | 150일 고정 창 — 창 안이 100거래일을 넘으면 앞쪽 날이 잘림 | 다음 창은 받은 가장 이른 날 하루 전에서 끝냄 + `--dates`(빠진 날만, 평일 07:50~20:10 에는 안 받음) · e7e3dbc |
| ⑨ `.github/workflows/theme-hist.yml` | 입력 slot·dry·days | 입력 redo(넣으면 빠진 날만 받고 다른 단계는 건너뜀) |
| ⑨ theme-data daily/2026-07.csv.gz | 07-07·07-08 없음 | 그대로(받기는 20:10 뒤) |
| ⑩ `judge/realcheck.py`(새 파일) | 없음 — 따로 확인은 PlayMCP 에만 기댐 | idx_ohlc.csv 최근 5거래일 코스피200 시·고·저·종 ↔ 네이버 공개 시세 → `docs/judge/data/realcheck.json` · 4f86e4e |
| ⑩ `judge/daily.py` · judge 워크플로 · JUDGE_AGENT.md §4-2 | — | 대조 단계(실패해도 계속) · 0.05% 넘게 다른 날을 checks 에 「실제 값 따로 확인」 · daily.json `realcheck` · 검증단은 그 파일을 읽음. 채점 기준·CRITERIA_SHA·장부 그대로 |
| ⑪ `dashboard_collect.py` | 환율·미국 금리 예비 출처 없음 | 수집 16_환율금리_야후.csv(KRW=X·^FVX·^TNX·^TYX 끝난 날만) · 4d8120d |
| ⑪ `daily_update.py` 참고_원달러·참고_미국금리 | 공개 저장소에 아직 없으면 빈 날(하루 이틀 늦음) | 본 값 마지막 날 뒤만 '야후(예비)'로 채움(겹친 날 대조 — 원/달러 0.6%·10년 0.10%p 넘으면 안 씀), 본 값이 오면 교체·값_교체_기록. 2년·실질·기대인플레·기간프리미엄·2·10년 차는 빈칸 |
| ⑪ `run_pipeline.py` 5단계 fx_daily | 출처를 늘 '공개 수집 저장소'로 적음 | 예비 값이면 출처·기준을 '야후(예비)'로 |
| ⑫ `.github/workflows/pages.yml`(새 파일) | 없음 — 커밋마다 기본 빌드 | checkout → upload-pages-artifact(docs) → deploy-pages, 지금은 손 실행만(push 조건은 주석) · d3ced6d |
| ⑫ README · `ops/systems.json` | — | 감시·수리·업그레이드 행·ops workflows 에 pages |
| ⑬ `kis/pc/collector.py` Limiter(저장소 사본) | 낮에도 초당 10~18건까지 스스로 올림 | 평일 07:50~20:10 초당 2건 이하·그동안 올리기 멈춤, 밤·주말 그대로 · 19a1715 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 upgrade: 14건 | 열림 | 대기열 push 뒤 ops-sync 가 done 13건(이 회차 12 + U-1209-4)을 뺌, U-1208-2 만 approved 로 남음(20:47 정기 수리가 이어 받음) |

- **남은 일(사용자)**: ① 웹판 배포 설정 — Settings → Pages → Build and deployment → Source 를 'GitHub Actions' 로(장 마감 뒤·주말 권장), 바꾼 뒤 알려 주시면 push 조건을 켭니다. ② PC 분봉 수집기 — PC 의 `collector.py` 를 저장소 사본 `kis/pc/collector.py` 로 바꾸고 수집기를 다시 켜기(`kis/pc/사용법.txt`) — U-1206-5 ②(잠금)·U-1208-8 ①(낮 속도)이 함께 들어갑니다.
- **→ 2026-12-09 17:42 처리됨(사용자 지시 '너가 진행해' — Claude 가 진행)**: ① 내장 브라우저로 Source 를 'GitHub Actions' 로 바꾸고(17:40) pages 손 실행 성공·웹판 200 확인 → push(main·docs/**) 켬. ② 저장소 사본이 11/25판이라 PC 판(12/03 2판: 금투협 읽기·새 판 자동 재시작 등)보다 낡아 그대로 넣지 않고, PC 판 위에 잠금(U-1206-5 ②)·평일 낮 초당 2건(U-1208-8 ①)만 얹어 PC 에 넣음 — 수집기가 스스로 감지해 17:40:33 '3판'으로 다시 시작, 속도 2.0건/초 확인. 옛 판은 PC 에 collector_backup_1209.py, 저장소 사본도 같은 파일로 맞춤.
- **→ 2026-12-09 17:51 ① 되돌림**: 전환 뒤 봇 커밋이 배포되지 않음(GITHUB_TOKEN 으로 올린 커밋은 push 로 워크플로를 깨우지 않음) → Source 를 'Deploy from a branch(main, /docs)' 로 되돌리고 pages.yml 은 손 실행만. 다시 하려면 깨우기 장치가 docs 변경을 보고 pages 를 부르는 장치부터(U-1206-9 결과 참고). ②(PC 수집기)는 그대로 완료.
- **알아 두실 것**: 웹판 배포는 설정을 바꾸기 전까지 지금처럼 커밋마다 돕니다. VIX '주의'는 오늘 판까지 12/02 한 날이 남고 내일 아침부터 빠집니다. 연구소 '새 판 발견'에는 오늘 새로 생긴 vp·watch 가 남을 수 있습니다(요청 밖).

## 2026-12-09 09:55 KST · src:ai · AI 경고판 수집 일부 실패

- **문제**: AI 경고판 원자료 8개 중 1개(미국 전기요금 CPI 전년비, `elec_cpi`)를 못 받음 — 09:38 부터 열림.
- **원인**: FRED 쪽 일시 오류. `ai-board` 실행 48196205682(workflow_run, 09:27 KST 시작)에서 `fredgraph.csv?id=CUUR0000SEHF01` 만 3번 모두 `404 Not Found`, 같은 실행의 다른 FRED 계열(BAMLH0A0HYM2·DGS10·UNRATE·RAMPAIALL)은 정상(7/8). 바로 앞 08:27 수집은 정상이었고, 09:5x 에 같은 주소를 다시 받으니 200 으로 2026-10 까지 정상 응답. 코드(`ai_feed.py` `item_elec`)를 로컬에서 돌려도 정상 — 고장난 코드 없음. 실패한 동안에도 직전 값(+4.4%, 9월)을 그대로 두어 추정으로 채운 값은 없음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ai_feed.py`·`.github/workflows/ai-board.yml` | 그대로 | 수정 없음(고장난 코드가 없음 — FRED 일시 404) |
| `out/ai_feed.csv` `elec_cpi` status | 이번 수집 실패(404) — 직전 값 유지 | 정상(+4.4%(9월) — 10월은 전년 같은 달 원자료가 없어 계산 불가 · 주의), 값 변화 없음 |
| 화면(웹판 `docs/ai` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `src:ai` | 열림 | 닫힘 — `watchdog` 손 실행 48199585424 에서 감시가 스스로 지움(열린 문제 0개, '감시 해결' 1통) |

- **확인 결과**: `ai-board` 손 실행 48199382791(workflow_dispatch, 09:49 KST, **성공**) — "완료: 8/8 정상", 알림 none(카톡 없음), 커밋 420e9cf. 이어 `watchdog` 손 실행 48199585424(09:50~09:51 KST, 성공) — `state/repair_request.json` `open` 빈 목록, 커밋 2ae41af.
- **알아 두실 것**: '감시 해결' 카톡 1통이 함께 나갑니다. FRED 404 가 다시 나도 다음 예약 수집(내일 06:41 등)이나 대시보드 갱신 뒤 수집이 스스로 메웁니다.

## 2026-12-08 20:53 KST · upgrade:U-1208-6 · 업그레이드 U-1208-6 · 감시·수리·업그레이드

- **문제**: 운영 점검(`ops/audit.py`)이 저장소 전체 크기(`repo_size_mb`) 하나만 적어, 43시간에 +77.6MB 늘었을 때 어느 가지·폴더 탓인지 손으로 재야 했음.
- **원인**: 가지 목록(`branches()`)은 마지막 커밋 시각만 모으고 크기를 재지 않았음. 고장 요청 없음 · '모의투자 연구소' 항목 없음 — 이 요청 1건만.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ops/audit.py` `branches()` 결과 `branches[i]` | name·last·age_d·msg | 더해서 `size_mb`(최신 파일 blob 합, MB 소수 한 자리)·`files`·`truncated` — `gh api repos/{repo}/git/trees/{가지}?recursive=1`. 가지 40개 넘으면 최근 30일 움직인 가지만. 실패하면 그 가지만 null + errors 한 줄(다시 시도는 `gh_json` 의 U-1207-2 규칙). 커밋 9823570 |
| 결과 맨 위 `main_dirs` | 없음 | main 맨 위 폴더별 합(MB, 큰 순 15개, 맨 위 파일은 `(맨 위)`) |
| 다른 칸 이름·계산(`repo_files`·`repo_size_mb` 등)·가지·파일 | 그대로 | 수정 없음 |
| 화면(웹판 `docs/ops/index.html` · claude.ai 대시보드) | 그대로 | 수정 없음(`do` 의 하지 말 것) |
| `ops/trigger.txt` | `7` + 12/07 메모 | `7` + 12/08 U-1208-6 확인 실행 메모(손 실행용, 837eddd) |
| `ops/upgrade_queue.json` U-1208-6 | open | done(status·result·updated·by 만) |
| 수리 요청 `upgrade:U-1208-6` | 열림 | 대기열 push 뒤 ops-sync 가 뺌 |

- **확인 결과**: `python -m py_compile ops/audit.py` 통과. 로컬에서 `branches()` 만 돌려 35개 가지 모두 크기 확인(오류 0). `ops-audit` 손 실행 48053511632(push, 20:49:39~20:52:15 KST, **성공**, 2.6분 — 기준 47932526639 의 2.5분보다 0.1분 늘어 2분 기준 안). 결과 `docs/ops/data/audit_7d.json`(커밋 5be7f4d): 35개 가지 모두 `size_mb`·`files` 있음, `lead-data` 32.6MB(73개 — 기준 30MB 안팎), `errors` [], `main_dirs` 있음(data 40.1 · docs 14.8 · out 5.8 · pkg 5.2 · fo 4.6 …).
- **보기만 한 것(요청 밖, 고치지 않음)**: 최신 파일 합이 큰 가지는 deriv-research 820.7MB · evolve/20261122-gate-check-lock·ok 각 397.3MB · validation 154.4MB · short-history 115.4MB(최신 파일 합이라 저장소 실제 크기·이력과는 다름). 이번 점검의 `repo_size_mb` 는 784.1MB.

## 2026-12-08 09:57 KST · upgrade:U-1207-5 · upgrade:U-1208-4 · upgrade:U-1208-5 · 업그레이드 요청 3건(U-1208-6 은 다음 회차)

- **문제**: 수리 요청 4건, 모두 업그레이드 요청(고장 요청 없음, '모의투자 연구소' 항목 없음). 한 회차 3건 한도에 따라 `created` 가 이른 U-1207-5(승인·위험 높음), U-1208-4·U-1208-5(위험 낮음)를 했고, U-1208-6(운영 점검 가지별 크기)은 다음 회차 몫입니다.

### upgrade:U-1207-5 · 연구소 시험 문 시험 가지 2개 지우기 — **못 함(도구 거부)**
- **두 가지의 마지막 커밋**: `lab/20261207-gate-test-lock` 776312e98e900dc45f786dac166f5b1aa7fbba96 · `lab/20261207-gate-test-ok` 3981d8cab16844676ba0c80a60b3d060485ca620. lab-data `registry.json` 에 두 판정(fail·held)이 그대로 있음을 확인. main 코드·워크플로에서 두 가지를 읽는 곳은 없음(운영 점검 자료 `audit_7d.json` 의 가지 목록에만 나옴).
- **원인**: 실행 문서대로 지우기 전에 태그 `archive/lab/20261207-gate-test-lock-20261208`·`archive/lab/20261207-gate-test-ok-20261208` 을 만들어 push 했으나 `HTTP 403`(RPC failed)으로 거부 — 두 번 시도 모두 같음. 같은 세션의 main 가지 push 는 정상이라 태그(가지 밖 ref) 쓰기가 이 세션에서 막힌 것으로 보입니다. 태그 없이 지우는 것은 실행 문서 위반이고, 다른 길(API 로 ref 만들기)은 거부 우회라 하지 않았습니다.
- **한 일**: 없음(가지 그대로). 대기열 `failed` + "사용자 결정 필요".

### upgrade:U-1208-4 · 감시 밖 워크플로 3개 넣기
- **원인**: `opt-live.yml`·`lab-ledger.yml`·`paper-long.yml` 이 감시 RUNS 에 없었음(12/07 새로 생김).

### upgrade:U-1208-5 · README 워크플로 설명에 빠진 5개
- **원인**: 12/07 새로 생긴 워크플로 4개와 `money-hist-probe` 의 name 이 README.md 에 없었음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 가지 `lab/20261207-gate-test-lock`·`lab/20261207-gate-test-ok` | 있음 | 그대로 — 태그 push 403 거부로 지우지 않음 |
| 태그 `archive/lab/20261207-gate-test-*-20261208` | 없음 | 없음(push 거부) |
| `lab-data` 가지·그 밖의 `lab/` 실험 가지 | 그대로 | 수정 없음 |
| `watchdog.py` RUNS 끝(run:fpanic-yearly 다음) | 39줄(+FRESH 22 = 항목 61개) | `run:opt-live`(need 1·grace_h 0·rerun False·repair True·event schedule) · `run:lab-ledger`(repair False) · `run:paper-long`(repair False) 세 줄, why 는 `do` 그대로, 줄마다 `# 2026-12-08 업그레이드 요청 U-1208-4`. 항목 64개. 커밋 2416fbd |
| 다른 감시 항목·need·grace_h·세 워크플로 파일·cron·`ops/wake`·카톡 형식·`lab/`·`paper/` | 그대로 | 수정 없음 |
| `README.md` 시스템 표 워크플로 칸 | 선물옵션 줄 `fo-dashboard`… · 돈의 흐름 줄 …`money-rt-probe` · 모의투자 연구소 줄 `paper` | `opt-live`(평일 08:55·12:22·16:20 — 옵션 행사가별 장중 실시간 중계·마감 뒤 임시값) · `money-hist-probe`(hist_probe.py 바뀔 때·손으로 — 과거 분 자료 출처 시험, 저장 없음) · `paper-long`(토 09:23·연구 작업 — 2015년부터 12년 일별 사전 시험) · `paper-opt0`(손·한 번 예약 — 만기일 1분봉 1년치 받기) · `paper-try`(손으로 — 시험용 계산, 저장 없음). 커밋 334a8d8 |
| 워크플로 파일·README 다른 내용 | 그대로 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(화면 변경 아님) |
| `ops/upgrade_queue.json` U-1207-5·U-1208-4·U-1208-5 | approved · open · open | failed · done · done(status·result·updated·by 만, 커밋 1f2daaf) |
| 수리 요청 `upgrade:U-1207-5·U-1208-4·U-1208-5` | 열림 | 대기열 push 뒤 ops-sync 가 뺌(U-1207-5 는 failed 로 빠지지만 가지는 남아 있음) |
| 수리 요청 `upgrade:U-1208-6` | 열림 | 그대로(다음 회차) |

- **확인 결과**:
  - U-1207-5: `git ls-remote --heads origin` 에 두 가지가 아직 있음(지우지 않음).
  - U-1208-4: `py_compile` 통과. 저장소 복사본에서 `WATCHDOG_DRY=1` 실제 자료 → `감시: 항목 64개 · 열린 문제 0개 · 알림 0통 · 확인 불가 0개`(61 → 64, 새 세 줄 문제 없음 — 확인 기준의 57 → 60 은 그 뒤 다른 항목이 늘어난 것). opt-live: 12/08 08:55 깨우기 47949045582 진행 중(판단 미룸), 12/08 05:50 늦게 온 예약 47916023726 은 바로 취소라 실패로 보지 않음. lab-ledger·paper-long 은 지금까지 손·연구 작업 실행만 있어(모두 성공) 첫 예약 실행부터 판정됩니다. `ops-audit` 손 실행 47957466736(09:51~09:53) **성공** — coverage.unwatched [] (0개).
  - U-1208-5: 저장소 워크플로 name 전부를 README 와 대조 → 빠짐 0. 같은 ops-audit 실행에서 coverage.readme_missing []·summary.readme_missing 0·errors [].
- **남은 일(사용자 결정 필요, 고치지 않음)**: U-1207-5 가지 2개는 태그를 만들 수 있는 곳(사용자 대화 또는 GitHub 화면)에서 ① 태그 두 개를 만든 뒤 가지를 지우거나 ② 태그 없이 지우기로 정해 주셔야 합니다. 되살릴 커밋 번호는 위에 적었습니다.

## 2026-12-07 09:58 KST · stale:usk · upgrade:U-1207-1 · upgrade:U-1207-2 · upgrade:U-1207-3 · 미국·한국 연동 자료(웹판 10절) 멈춤 + 업그레이드 요청 3건

- **문제**: 수리 요청 4건 — 감시가 연 고장 요청 1건(`stale:usk`, 12/06 23:38부터)과 업그레이드 요청 3건(U-1207-1·2·3, 모두 위험 낮음·`open`). 고장 요청을 먼저 보고 업그레이드 3건을 했습니다(한 회차 3건 한도 안). U-1207-4 는 `needs_approval` 이라 이 회차 몫이 아닙니다.

### stale:usk (미국·한국 연동 자료 멈춤 — 마지막 갱신 12/05 07:27, 50시간 전)
- **원인**: **고장이 아닙니다(11/30 회차와 같은 주말 거짓 경보, 두 번째 주).** `usk` 예약은 화~토 07:17 · 월~금 19:27 이라 토 07:17 실행(깨우기 47436830303, 12/05 07:17 시작, 성공) 뒤 월 19:27 까지 예약이 없고, 감시 `stale:usk` 는 40시간(max_h=40) 넘으면 멈춤으로 봅니다 → 토 07:27 + 40시간 = 일 23:27 뒤 첫 감시(23:38)에 열림. 최근 실행 12개 중 실패 0(깨우기 성공 6 · 늦게 온 예약 스스로 취소 6).
- **한 일**: 없음. 오늘 19:27 정규 실행이 자료를 갱신하면 감시가 스스로 닫습니다. 지금 손으로 돌려도 새 미국 장 거래가 없어(금요일 장은 토 07:17 에 반영) 의미가 없어 돌리지 않았습니다.

### upgrade:U-1207-1 · 야간선물 대조 출처(09b 차트로그) 실패
- **원인**: 출처 이력에 `volume` 열이 빠져 이름 바꾸기 뒤 `save` 의 고정 9열 고르기에서 `KeyError(['미결제약정'])`(코드가 빠진 열을 가정하지 않음).

### upgrade:U-1207-2 · 운영 점검이 GitHub 일시 오류(HTTP 502) 때 '실행 0번'을 저장
- **원인**: `ops/audit.py` 의 gh 호출에 다시 시도가 없고, 실행 목록 실패 시 `runs = []` 로 계속 저장.

### upgrade:U-1207-3 · 감시 밖 워크플로 2개
- **원인**: `pc-watchdog.yml`·`fpanic-yearly.yml` 이 감시 RUNS 에 없었음.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `dashboard_collect.py` 09b 묶음(rename 바로 뒤) | 빠진 열이 있으면 save 에서 KeyError → warn '대조용 공개 출처 실패' | `for c in ('등락률', '미결제약정'):` 빠진 열은 `H[c] = float('nan')`(빈칸 저장) + log '09b 차트로그: <열> 없음 — 빈칸으로 저장'(warn 없음). `# 2026-12-07 업그레이드 요청 U-1207-1` 주석. 커밋 0a1ef03 |
| 09(한국투자·KRX 화면) 경로·NIGHT_URL·열 확인 조건·health_check.py·카톡 형식 | 그대로 | 수정 없음 |
| `ops/audit.py` gh_json·gh_lines | 한 번 실패하면 바로 RuntimeError | 공통 `_gh_run`: 실패 글에 'HTTP 5'·'timeout'·'connection' 이 있거나 TimeoutExpired 면 20초·40초 쉬고 두 번 더(모두 3번), 그래도 안 되면 RuntimeError. 그 밖(404 등)은 바로 실패 |
| `ops/audit.py` main() 실행 목록 실패 | `ERRS` 에 적고 `runs = []` 로 계속 → 빈 숫자 저장 | 오류를 print 하고 `sys.exit(1)` — audit_*d.json 을 쓰지 않아 앞 자료 유지, 실행은 실패로 보임. 고친 곳마다 `# 2026-12-07 업그레이드 요청 U-1207-2` 주석. 커밋 a3b9846 |
| 지표 식·fetch_runs 하루 나누기·워크플로 목록 실패 처리·ops-audit.yml·웹판 | 그대로 | 수정 없음 |
| `watchdog.py` RUNS 끝 | 55줄(+FRESH = 항목 55개) | `run:pc-watchdog`(need 1·rerun False·repair False·event schedule) · `run:fpanic-yearly`(need 1·rerun False·repair True·event schedule) 두 줄, 줄마다 `# 2026-12-07 업그레이드 요청 U-1207-3`. 커밋 02c7d2b |
| 다른 감시 항목·need·grace_h·두 워크플로 파일·cron·카톡 형식 | 그대로 | 수정 없음 |
| `stale:usk` 기준·usk.yml 예약 | 그대로 | 수정 없음(U-1207-4 는 사용자 승인 대기) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(화면 변경 아님) |
| `ops/upgrade_queue.json` U-1207-1·2·3 | open | done(status · result · updated · by 만, 커밋 ddf2ab5) |
| 수리 요청 `upgrade:U-1207-1·2·3` | 열림 | 대기열 push 뒤 ops-sync 가 뺌 |
| 수리 요청 `stale:usk` | 열림 | 아직 열림 — 오늘 19:27 usk 실행 뒤 감시가 지움 |

- **확인 결과**:
  - U-1207-1: `py_compile` 통과. 저장소 밖 임시 시험(가짜 쪽 25행) — volume 없음 → `09b_야간선물_공개.csv` 저장·미결제약정 25칸 빈칸·warn 없음, volume 있음 → 같은 9열·빈칸 0·warn 없음. 다음 정시 실행(12/07 15:37, 1540 폴더)의 README '주의'·`report/health.json` 확인은 이 회차에 볼 수 없어 다음 점검 몫(dashboard-update 는 KRX 로그인이라 손으로 돌리지 않음).
  - U-1207-2: `py_compile` 통과. 가짜 subprocess 시험 — 502 두 번 뒤 성공 → 자료 돌려줌(쉼 20·40초), TimeoutExpired 한 번 뒤 성공, 404 → 1번 만에 실패, 계속 502 → main exit 1·audit_*d.json 그대로. `ops-audit` 손 실행 47725155055(09:51) **성공** — audit_7d.json errors []·실행 2,245·끝난 1,736·성공 99.5%(08:39 자료 2,237·1,731·99.5% 와 비슷).
  - U-1207-3: `py_compile` 통과. 저장소 복사본에서 `WATCHDOG_DRY=1` 실제 자료 → `감시: 항목 57개 · 열린 문제 1개 · 알림 0통 · 확인 불가 0개`(열린 1개는 위 `stale:usk`, 새 두 줄 문제 없음). 위 ops-audit 의 coverage.unwatched [] (0개).
- **남은 일(사용자 결정 필요, 고치지 않음)**: `stale:usk` 주말 거짓 경보가 두 주째입니다(11/29·12/06 일 23:38). 업그레이드 에이전트가 고칠 방법을 U-1207-4(감시에서 토·일 시간을 빼고 40시간 셈, 위험 높음 — 카톡 수가 바뀜)로 올려 승인을 기다립니다. 승인하지 않으면 다음 주 일요일 23:38 에 또 열리고 월요일 수리 실행이 한 번 더 돕니다.
- **알아 두실 것**: 오늘 19:27 usk 실행 뒤 감시가 `stale:usk` 를 닫으며 '[감시 해결]' 카톡이 한 통 갑니다.

## 2026-12-06 20:58 KST · upgrade:U-1206-6 · 업그레이드 U-1206-6 · 선물옵션·미국 옵션(야간선물 단계 시간 제한)

- **문제**: 업그레이드 요청 `upgrade:U-1206-6`(12/06 12:42부터, 위험 낮음). 감시가 연 고장 요청은 없었습니다. 12/04 19:21~20:17 한국투자 불통 때 fo-dashboard 의 야간선물 단계가 25분 제한까지 붙잡혀(47314679382·47319144487) 선물옵션 웹판이 약 30분 늦음. 평소 이 단계는 1~4초.
- **원인**: 단계 시간 제한이 손으로 과거분을 채울 때 기준(25분)으로 고정(코드 고장 아님).
- **한 일**(커밋 dbbb448, `.github/workflows/fo-dashboard.yml` 그 단계 한 줄만):

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 「야간선물 시각별 값(한국투자 1분봉) · 원/달러 15:30 값」 `timeout-minutes` | `25` | `${{ github.event.inputs.night_backfill && github.event.inputs.night_backfill != '0' && 25 \|\| 5 }}` — 손으로 과거분 채울 때만 25분, 평소 5분. 위에 `# 2026-12-06 업그레이드 요청 U-1206-6` 주석 |
| continue-on-error·다른 단계·cron·krx 작업·`fo/night_bars.py`·`reach/kis*.py` | 그대로 | 수정 없음 |
| fo-dashboard 손 실행 | — | 하지 않음(KRX·한국투자 조회 — 요청의 '하지 말 것') |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(화면 변경 아님) |
| `ops/upgrade_queue.json` U-1206-6 | open | done(status · result · updated · by 만) |
| 수리 요청 `upgrade:U-1206-6` | 열림 | 대기열 push 뒤 ops-sync 가 뺌 |

- **확인 결과**: push 뒤 fo-dashboard 워크플로 state `active`, 그 커밋에 문법 오류 실행 없음(YAML 읽기도 통과). 다음 예약 실행(일요일이라 월요일 09:17 칸부터)에서 그 단계가 수 초인지, 한국투자 불통 날 5분에 끊기는지는 이 회차에 볼 수 없어 다음 운영 점검에서 확인할 일로 남깁니다.

## 2026-12-06 20:58 KST · upgrade:U-1206-7 · 업그레이드 U-1206-7 · 감시·수리·업그레이드(시간 초과로 끊긴 실행 감시)

- **문제**: 업그레이드 요청 `upgrade:U-1206-7`(12/06 12:42부터, 위험 낮음). 작업 시간 제한에 걸려 끊긴 실행이 '취소(cancelled)'로 끝나 감시가 빼고 봄 — 이번 주 4번(night-rt 46908795419·47132809906·47359533734, theme-rt 47285170975) 모두 '열린 문제 0'.
- **원인**: `watchdog.py` check_run 이 cancelled 를 모두 뺌(코드 고장 아님).
- **한 일**(커밋 dbbb448, `watchdog.py` 만):

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 함수 `timed_out(r)` | 없음 | 추가 — cancelled 이고 끝난 지 36시간 안일 때만 작업 목록을 읽어, cancelled·steps 1개 이상·(completed_at − started_at) 30분 이상인 작업이 있으면 True. 읽기 실패·36시간 지난 것은 False |
| check_run 실행 고르기 | `conclusion != 'cancelled'` | `conclusion != 'cancelled' or timed_out(r)` |
| check_run 실패 판정 | `conclusion in BAD` | `conclusion in BAD or conclusion == 'cancelled'`(남은 cancelled 는 시간 초과뿐) |
| 자동 다시 돌리기 | 실패면 조건에 따라 다시 돌림 | 마지막 실행이 시간 초과면 다시 돌리지 않음(`last['conclusion'] != 'cancelled'`) |
| 문제 글 | `<이름> 실패(…)` | 시간 초과면 `<이름> 시간 제한에 걸려 끊김(MM/DD HH:MM) · 실행 번호 …` |
| 감시 항목(RUNS·FRESH)·need·grace_h·rerun 값·timeout-minutes·카톡 형식·24시간 규칙 | 그대로 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| `ops/upgrade_queue.json` U-1206-7 | open | done |
| 수리 요청 `upgrade:U-1206-7` | 열림 | 대기열 push 뒤 ops-sync 가 뺌 |

- **확인 결과**: `python -m py_compile watchdog.py` 통과. 저장소 밖 임시 시험(가짜 gh): 취소+작업 358분 → '시험 시간 제한에 걸려 끊김(…)'(다시 돌리기 시도 없음), 취소+20초 → 문제 아님, 취소+358분·steps 없음 → 아님, 취소+358분·40시간 전 → 아님, success → 아님, failure → 전과 같은 '실패' 글. 저장소 복사본에서 `WATCHDOG_DRY=1` 실제 GitHub 자료 → `감시: 항목 55개 · 열린 문제 0개 · 알림 0통 · 확인 불가 0개`(12/04·12/05 것은 36시간 규칙으로 안 잡힘).

## 2026-12-06 20:58 KST · upgrade:U-1206-8 · 업그레이드 U-1206-8 · 감시·수리·업그레이드(운영 점검 숫자 보강)

- **문제**: 업그레이드 요청 `upgrade:U-1206-8`(12/06 12:42부터, 위험 낮음). 운영 점검의 웹판 페이지 목록이 7개로 고정돼 12/01 뒤 생긴 7쪽을 재지 않음. 감시·README 에서 빠진 워크플로를 매번 손으로 찾음.
- **원인**: `ops/audit.py` 고정 목록·자동 셈 없음(코드 고장 아님).
- **한 일**(커밋 dbbb448, `ops/audit.py`·`ops/systems.json` 만):

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `repo_files` pages | 고정 7쪽 | `glob('docs/**/*.html', recursive=True)` 전부, 큰 순(`pages_kb` 꼴 그대로) |
| 결과 `coverage` | 없음 | `unwatched`(예약·push·workflow_run 으로 도는데 watchdog.py 에 `wf='<파일명>'` 없음, 손 실행 전용·no_watch 제외) · `readme_missing`(README 에 name 없음) · `no_watch` |
| `summary` | — | `unwatched`·`readme_missing` 개수 추가 |
| `ops/systems.json` `no_watch` | 없음 | 12개와 까닭: watchdog·ops-audit·ops-sync(감시·점검 자신), wake-deploy·cfclock-deploy·rtrelay-deploy(배포), kis-token(스스로 카톡), krx-pub-watch(측정 끝), combine-study·kis-minute-probe·money-rt-probe·theme-probe(시험용). kis-rate-recheck·pc-watchdog 는 요청대로 넣지 않음 |
| 다른 지표 식·watchdog.py·README.md·`docs/ops/index.html`·워크플로 | 그대로 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(자료 칸만 늘어남) |
| `ops/upgrade_queue.json` U-1206-8 | open | done |
| 수리 요청 `upgrade:U-1206-8` | 열림 | 대기열 push 뒤 ops-sync 가 뺌 |

- **확인 결과**: `python -m py_compile ops/audit.py` 통과. ops-audit 손 실행 47646061670(20:51 시작, 성공, 커밋 d95ee24) — `repo_files.pages_kb` 14쪽(최대 docs/page.html 116.2KB), `coverage.unwatched` 3개, `readme_missing` 0개, 오류 0. 다른 숫자는 기간이 밀린 것만 다름.
- **보기만 한 것(요청 밖, 고치지 않음)**: unwatched 3개 중 `fpanic-yearly.yml`(예약으로 도는 연 1회 작업)은 요청의 no_watch 처음 값에 없어 그대로 보이게 두었습니다. kis-rate-recheck·pc-watchdog 와 함께 감시에 넣을지는 업그레이드 에이전트 판단입니다.
- **알아 두실 것**: 손으로 돌린 ops-audit 때문에 오늘 운영 점검 자료가 한 번 더 커밋됐습니다(d95ee24).

## 2026-12-06 10:00 KST · upgrade:U-1206-3 · 업그레이드 U-1206-3 · 모의투자 연구소(감시에 새 시스템 넣기)

- **문제**: 업그레이드 요청 `upgrade:U-1206-3`(12/06 08:55부터, 위험 낮음). 감시가 연 고장 요청은 없었습니다. 12/05 새로 생긴 `paper.yml`(모의투자 연구소)·`kis-token.yml`(한국투자 토큰 보관함)이 `watchdog.py` 의 RUNS·FRESH 에 없어, 실패·멈춤이 생겨도 알림·수리 요청이 없음.
- **원인**: 새 시스템을 만들 때 감시 목록에 넣지 않음(코드 고장 아님).
- **한 일**(커밋 e21150d, `watchdog.py` 만):

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watchdog.py` RUNS 끝 | `run:judge` 까지(29줄) | `run:paper`(paper.yml · main · need=2 · rerun=False · repair=False) 추가, 위에 `# 2026-12-06 업그레이드 요청 U-1206-3` |
| `watchdog.py` FRESH 끝 | `stale:judge` 까지 | `stale:paper`(docs/paper/data/paper.json · age 128시간 · repair=False) · `stale:kis-token`(kis-token 가지 token.json · age 30시간 · repair=False) 추가, 줄마다 같은 주석 |
| kis-token 실행 실패 감시(`run:`) | 없음 | 그대로 없음(워크플로가 실패 카톡을 스스로 보냄 — 요청대로 넣지 않음) |
| 다른 감시 항목·`paper/`·`kis/`·`reach/kis*.py`·워크플로·cron | 그대로 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(화면 변경 아님) |
| `ops/upgrade_queue.json` U-1206-3 | open | done(status · result · updated · by 만) |
| 수리 요청 `upgrade:U-1206-3` | 열림 | 대기열 push 뒤 ops-sync 가 뺌 |

- **확인 결과**: `WATCHDOG_DRY=1` 로 새 3줄을 실제 GitHub 자료에 돌림 — 모두 문제 없음(paper 최근 실행 47547233306 성공, paper.json 마지막 커밋 12/06 02:26, token.json 12/06 06:11). 손으로 돌린 감시 47589958680(09:51) 로그 `감시: 항목 55개 · 열린 문제 0개 · 알림 0통 · 확인 불가 0개`(전 52개).

## 2026-12-06 10:00 KST · upgrade:U-1206-4 · 업그레이드 U-1206-4 · 감시·수리·업그레이드(꺼진 워크플로를 예약 지킴률에서 빼기)

- **문제**: 업그레이드 요청 `upgrade:U-1206-4`(12/06 08:55부터, 위험 낮음). 운영 점검 예약 지킴률 66.3%(484/730) — GitHub 에서 꺼진 `pub-watch`(12/03부터 disabled_manually)의 cron 이 167칸 예정으로 들어감.
- **원인**: `ops/audit.py` 가 워크플로 state 를 받아 두고도 예약 계산에 쓰지 않음(코드 고장 아님).
- **한 일**(커밋 e21150d, `ops/audit.py` 만):

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `analyze_runs` 예약 계산 — CLOCK 처리 바로 다음 | 꺼진 워크플로도 예정 칸을 셈 | `(api.get(p) or {}).get('state', 'active') != 'active'` 이면 `schedule` 을 expected 0 · actual 0 · coverage/지연 None · `disabled: True` · delay_note · `backup`(원래 값)으로 |
| `analyze_runs` flags | 꺼진 워크플로에도 '예약이 있는데 실행 없음' 이 붙을 수 있음 | 예약이 있는데 꺼진 워크플로는 '꺼짐(GitHub)' 한 줄, '예약이 있는데 실행 없음' 은 붙이지 않음 |
| 워크플로 목록·실행 수·성공률·다른 지표 식 | 그대로 | 수정 없음 |
| 웹판 `docs/ops/index.html`·`ops/systems.json`·워크플로 켜기/끄기 | 그대로 | 수정 없음(요청의 '하지 말 것') |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(웹판 타일은 자료만 바뀌어 저절로 반영) |
| `ops/upgrade_queue.json` U-1206-4 | open | done(status · result · updated · by 만) |
| 수리 요청 `upgrade:U-1206-4` | 열림 | 대기열 push 뒤 ops-sync 가 뺌 |

- **확인 결과**: `python -m py_compile ops/audit.py` 통과. 꾸민 자료 시험(꺼진 것 하나 · 켜진 것 하나)에서 꺼진 쪽만 0/0 · disabled · '꺼짐(GitHub)' · backup. ops-audit 을 손으로 한 번 실행(47589956343, 09:51 성공) — `audit_7d.json` 에서 pub-watch `schedule.disabled true · expected 0 · flags ['꺼짐(GitHub)']`, 다른 워크플로 숫자 차이는 기간이 2시간 반 밀린 것뿐(ai-board 19→21 칸 등), 웹판 타일 식으로 예약 지킴률 66.3%(484/730) → 70.5%(399/566).
- **알아 두실 것**: 손으로 돌린 ops-audit 때문에 오늘 운영 점검 자료가 한 번 더 커밋됐습니다(05b1731). `history.json` 의 오늘 줄(66.3%)은 내일 07:17 점검부터 새 식으로 쌓입니다.

## 2026-12-05 09:50 KST · upgrade:U-1205-1 · 업그레이드 U-1205-1 · 테마 강세(저녁 실시간 멈춤을 감시가 보게)

- **문제**: 업그레이드 요청 `upgrade:U-1205-1`(12/05 08:55부터, 위험 낮음). 감시가 연 고장 요청은 없었습니다. 12/04 theme-rt 저녁 실행 47285170975 가 19시쯤 멈춰 job 시간 제한 270분에 걸린 20:26 까지 돌다 cancelled 로 끝났고, 감시 `run:theme-rt` 는 cancelled 를 세지 않아 알림·수리 요청이 없었음(theme-data `grp5/2026-12-04.csv.gz` 마지막 칸 19:10).
- **원인**(요청의 근거대로): 18:44·18:55 '중계 전송 실패 ConnectionClosedError' 뒤 로그가 끊김 — 웹소켓 보내기에서 멈춘 것으로 의심하지만 멈춘 자리가 로그에 없어 **확인 불가**. 이번 일은 원인 고침이 아니라, 다시 멈추면 ① 끝 시각 3분 안에 실패로 끝나 감시가 보고 ② 멈춘 자리가 로그에 남게 하는 것.
- **한 일**(커밋 0a47d4d, `theme/rt.py` 만):

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `theme/rt.py` main() — `end` 를 정한 줄 바로 뒤 | 없음(멈추면 job 시간 제한 270분까지 그대로 → cancelled) | `--once` 가 아닐 때 `faulthandler.dump_traceback_later(max(60, 끝까지 남은 초) + 180, exit=True)` — 끝 시각 3분 뒤에도 살아 있으면 모든 스레드의 멈춘 자리를 stderr 에 찍고 종료 코드 1(→ 실행 failure, 감시 `run:theme-rt` 가 봄) |
| `theme/rt.py` while 루프 바로 뒤('끝 …' print 앞) | 없음 | `faulthandler.cancel_dump_traceback_later()` — 정상으로 빠져나오면 끔 |
| `.github/workflows/theme-rt.yml`·cron·timeout-minutes·`--gap`/`--period`·호출 수·중계 주소·5분 기록 꼴 | 그대로 | 수정 없음(기록 저장 단계는 `if: always()` 라 실패해도 그대로 돎) |
| 웹소켓 소켓 제한 시간·`money/rt.py`·`reach/rt.py` | 그대로 | 수정 없음(요청의 '하지 말 것') |
| theme-rt 워크플로 | — | 손으로 돌리지 않음(한국투자 조회 · 토요일이라 '거래일이 아님'으로 바로 끝남) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(화면 변경 아님) |
| `ops/upgrade_queue.json` U-1205-1 | open | done(status · result · updated · by 만) |
| 수리 요청 `upgrade:U-1205-1` | 열림 | 대기열 push 뒤 ops-sync 가 뺌 |

- **확인 결과**: `python -m py_compile theme/rt.py` 통과. 저장소 밖 임시 파일 시험 — `dump_traceback_later(2, exit=True)` 뒤 sleep 하는 3줄이 2.01초 뒤 `Timeout (0:00:02)!` 과 스레드 traceback 을 찍고 종료 코드 1, 걸었다 끈 경우는 3초 쉰 뒤 '끝'·종료 코드 0. 워크플로 실행 단계는 `python theme/rt.py …` 가 마지막 명령이라 종료 코드 1이 그대로 단계 실패가 됨(yml 읽어 확인). push 는 토요일 09:49(평일 07:50~20:10 금지 시간 밖), theme-rt 는 push 로 돌지 않음(schedule·workflow_dispatch 만). **실제 확인(check)은 아직** — 12/07(월) theme-rt 세 실행이 '끝 …' 줄과 함께 success(저녁 20:02~20:06 끝), `grp5/2026-12-07.csv.gz` 마지막 칸 19:55~20:00 인지 보면 됩니다.
- **알아 두실 것**: 다시 멈추면 저녁 실행이 20:05 무렵 '실패'로 끝나고 1시간 안에 감시가 `run:theme-rt` 수리 요청·카톡을 엽니다. 로그의 'Timeout (0:0' 로 시작하는 traceback 이 멈춘 자리입니다(그것으로 원인을 고칠 새 항목을 만들면 됨). 아침·낮 실행도 같은 장치가 걸려, 끝 시각 3분 뒤까지 끝나지 않으면 실패로 끝납니다.

## 2026-12-04 20:49 KST · upgrade:U-1204-5 · 업그레이드 U-1204-5 · 예측 검증(judge 17:51 예약을 깨우기 대상에)

- **문제**: 업그레이드 요청 `upgrade:U-1204-5`(12/04 18:55부터, 위험 낮음). 감시가 연 고장 요청은 없었습니다. judge 의 평일 17:51 예약이 이틀 연속 제시간에 돌지 않음.
- **원인**(실행 목록으로 확인): GitHub 예약 지연·빠짐. judge 실행은 12/03 09:39·09:43Z(18:39·18:43 KST, 손으로) · 12/04 06:54Z(15:54 KST, 예약 47284975921 — 그때는 12/04 고가·저가가 없어 채점 못 함) · 12/04 09:38Z(18:38 KST, 손으로 47308485896, 성공)뿐이고 17:51 칸 예약 실행은 이틀 다 없음. `ops/wake/targets.json` 에 judge.yml 이 없어 깨우기 장치가 부르지 않았음. 실패한 실행은 없음(코드 고장 아님).
- **한 일**(커밋 7b9e1e6):

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/judge.yml` workflow_dispatch 입력 | `what` 하나 | `slot`(깨우기 장치가 넣는 예약 식, 기본 빈칸) + `what` 그대로 — 깨운 실행은 what 이 비어 `both` 로 돎 |
| 같은 파일 실행 이름 | `judge` | `run-name`: slot 이 있으면 `judge · 깨우기`, 없으면 `judge` |
| 같은 파일 첫 단계 | 없음 | 「깨우기 중복 확인」 — 예약(schedule)으로 시작한 실행만 `ops/wake/guard.py` 를 받아 실행(`\|\| true`) |
| 같은 파일 권한 | `contents: write` | `actions: write` 추가(guard.py 가 늦게 온 예약 실행을 스스로 취소할 때) + `contents: write` |
| `env CRITERIA_SHA`·`judge/criteria.json`·push 경로(`alerts/judge.txt`)·notify·cron | 그대로 | 수정 없음(`git diff` 에 CRITERIA 줄 변경 없음, 값 62e76f84… 그대로) |
| `ops/wake/targets.json` | targets 18개 | +`judge.yml`(19개), `_note` 끝에 "2026-12-04 추가: judge(예측 검증 17:51, 토 10:51 예비)." |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(화면 변경 아님) |
| judge 워크플로 | — | 손으로 돌리지 않음(오늘 채점은 18:41 에 끝남, 장부 처음 값을 건드리지 않게) |
| `ops/upgrade_queue.json` U-1204-5 | open | done(status · result · updated · by 만) |
| 수리 요청 `upgrade:U-1204-5` | 열림 | 대기열 push 뒤 ops-sync 가 뺌(아래 확인 결과) |

- **확인 결과**: 작업 공간에서 `ops/wake/build.py` 로 표를 만들어 봄 — "워크플로 19개 · 예약 칸 53개", 뺀 것 없음. push 뒤 `wake-deploy` 47328671601 성공(표 만들기·Worker 배포·켜짐 기록 모두 success), `ops/wake/active.json` = active true · entries 53(51→53) · workflows 에 judge.yml · skipped 없음. 같은 커밋에 judge 읽기 오류 실행 없음, 워크플로 상태 active. **시각 확인(check)은 아직** — 12/05(토) 10:51 예비 칸과 12/07(월) 17:51 에 실행 이름 「judge · 깨우기」가 17:55 안에 시작하는지, `docs/judge/data/daily.json` 의 last_outcome 이 그날 날짜인지 보면 됩니다.
- **알아 두실 것**: 깨우기가 켜졌으므로 GitHub 예약이 몇 시간 늦게 오면 그 실행은 첫 단계에서 스스로 취소됩니다(정상 — 실행 목록에 '취소됨' 이 보일 수 있음). 깨우기 장치가 그 칸을 놓쳤으면 늦은 예약이 예비로 그대로 돕니다.

## 2026-12-04 09:48 KST · upgrade:U-1204-1 · upgrade:U-1204-2 · upgrade:U-1204-4 · 업그레이드 3건(장중 수급 1초 기록 저장 · 새 시스템 감시 · README)

- **문제**: 업그레이드 요청 3건(모두 12/04 08:55부터, 위험 낮음). 감시가 연 고장 요청은 없었습니다. U-1204-1 은 '평일 11:50~16:00 push 금지'라 09:50 에 먼저 올렸습니다.
  - U-1204-1: 12/03 장중 수급 기록 오후분이 통째로 안 올라감(`flow/2026-12/2026-12-03.csv` 1,493줄, 마지막 11:43). 오후 실행 47024496956 의 커밋 8번이 모두 '커밋 올리기 실패'였는데 실행은 success 라 감시가 못 봄.
  - U-1204-2: 12/03 새 워크플로 7개·자료 4곳이 감시 목록에 없음(12/03 theme-rt 47062107418 저장 실패도 감시가 못 봄).
  - U-1204-4: README 에 `research-foreign` 없음.
- **원인**(U-1204-1, 요청의 근거대로): `reach/rt.py --ticks _flow` 가 git 작업 폴더 안 `날짜_tick.csv` 에 1초마다 쓰는 동안 `reach/flow.py` 가 같은 폴더에서 `pull --rebase` → 받기가 막힘/충돌. U-1204-2·4 는 고장 아님(새로 생긴 것이 목록에 안 들어감).
- **한 일**(커밋 54fdea2 · 24b4ce2 · a64264c, 대기열 5040459):

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/intraday-flow.yml` 수집 단계 | `rt.py --ticks _flow`(작업 폴더 안), flow.py 출력은 화면에만 | `--ticks _ticks`(작업 폴더 밖), 맨 위 `set -o pipefail`, flow.py 줄 끝 `2>&1 \| tee "$RUNNER_TEMP/flow.log"` |
| 같은 파일 새 단계 '1초 기록 합치기' | 없음 | `always()` · 시험 실행 아님: 가지 최신 받기 → `_ticks` 의 날짜별 `_tick.csv` 를 가지 같은 경로에 합침(가지에 있으면 그 줄 그대로, 마지막 ts 뒤 줄만 덧붙임 · 없으면 복사) → `장중 1초 기록 <날짜 시각> (<part>)` 커밋 → 받기·올리기 4번까지(실패 시 rebase --abort, 8초 쉼), 다 실패하면 실패 |
| 같은 파일 새 단계 '기록 저장 실패 확인' | 없음(커밋이 다 실패해도 success) | `always()`: flow.log 에 '커밋 올리기 실패' 가 있으면 `::error::` 로 그 줄을 찍고 실패 → 감시 `run:flow` 가 봄 |
| `reach/flow.py`·`reach/rt.py`·판 계산·조회 간격·cron·concurrency·cfclock | 그대로 | 수정 없음(`do` 밖) |
| `watchdog.py` RUNS | 26줄 | +7줄: `run:money`(need 2, 재시도 안 함)·`run:money-rt`·`run:theme`(재시도 함)·`run:theme-rt`·`run:theme-hist`·`run:theme-map`(need 2)·`run:judge`(수리 요청 안 엶) — 값은 요청 `do` 그대로 |
| `watchdog.py` FRESH | 15줄 | +4줄: `stale:money`·`stale:theme`(수리 요청 엶)·`stale:theme-data`(theme-data 가지 grp5)·`stale:judge`(알림만), 모두 128시간 |
| 다른 감시 줄·`check_run`·`check_fresh`·깨우기 점검 | 그대로 | 수정 없음 |
| `README.md` '시스템 한눈에' 시험·탐색 행 | `research-foreign` 없음 | `research-foreign`('바닥 뒤 외국인 순매수' 매수 신호 다시 검증, 손으로만, 결과 `foreign-follow` 가지) 추가 — README 만 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(화면 변경 아님) |
| intraday-flow·money·theme 등 워크플로 | — | 손으로 돌리지 않음(`do` 의 하지 말 것) |
| `ops/upgrade_queue.json` U-1204-1·2·4 | open | done(status · result · updated · by 만) |
| 수리 요청 3건 | 열림 | 닫힘 — 대기열 push 뒤 5분 넘게 ops-sync 가 시작하지 않아(GitHub push 실행 지연) 손으로 한 번 실행(47239701703) → `open` 빈 목록 |

- **확인 결과**:
  - U-1204-1: YAML 읽기 성공, GitHub 워크플로 목록에서 `intraday-flow` active(읽기 오류 실행 없음). 임시 폴더 가짜 저장소로 합치기 단계를 그대로 돌려 봄 — 가지 쪽 08:45~11:43 + `_ticks` 머리줄·11:43·12:02~ → 머리줄 한 번, 12:02 줄부터만 덧붙음 · 가지에 없는 날짜 파일은 복사 · 다시 돌리면 '바뀐 것 없음' · 원격이 앞서 있고 올리지 않은 파일이 있어도 받아서 올림. 실패 확인 단계는 '커밋 올리기 실패' 줄이 있으면 exit 1, 없으면 0. **실제 확인(check)은 오늘 오후 작업(12:02~15:50) 뒤** — `2026-12-04.csv` part=pm 2,000줄 안팎·15:49 무렵, `_tick.csv` 가 오후까지 덮는지, 새 단계 2개 success.
  - U-1204-2: 새 11줄을 실제 GitHub 자료로 시험(다시 돌리기 끔) — 모두 문제 없음. 감시를 손으로 한 번 실행(47239987187): "감시: 항목 52개 · 열린 문제 0개 · 알림 0통 · 확인 불가 0개"(41 → 52).
  - U-1204-4: 워크플로 `name:` 중 README 에 `이름` 꼴로 없는 것 1 → 0, `git show --stat` README.md 만.
- **알아 두실 것**: 오늘 오전 작업(47223503882, 08:02 시작)은 옛 코드로 돌고 있어 1초 기록을 여전히 작업 폴더 안에 씁니다. 다만 09:12·09:42 커밋은 올라가 있습니다. 오늘 오후 작업부터 새 코드가 쓰입니다. 12/03 오후 투자자별 분 기록은 다시 받을 수 없습니다(확인 불가 — 채우지 않음). 앞으로 저장이 실패하면 intraday-flow 실행이 failure 로 끝나 감시 카톡이 갑니다.

## 2026-12-03 21:15 KST · upgrade:U-1203-6 · 업그레이드 U-1203-6 · 예측 검증(claude.ai 대시보드 두 곳에 확정 예측 띠 없음)

- **문제**: 업그레이드 요청 `upgrade:U-1203-6`(12/03 15:55부터, 위험 낮음). 웹판(`docs/reach`·`docs/verdict`)에는 `docs/judge/embed.js` 「확정 예측」 띠가 붙었는데 claude.ai 대시보드 두 곳(장중 도달 확률·통합 결론)에는 없음. 감시가 연 고장 요청은 없었습니다. 장 마감 뒤(20:48 시작)라 `do` 의 '장중에는 하지 않음'에 맞음.
- **원인**: 고장 아님 — claude.ai 쪽은 바깥 자료(`docs/judge/data/brief.json`·`docs/reach/data/log/`)를 못 읽음.
- **방법 고른 이유**: 장중 도달 확률은 예약 작업 7개가 `reach/dash_export.py` 를 돌려 정해진 8개 자료(ladder·info …)만 갱신합니다. 예약 작업 본문은 고치지 않으므로(실행 문서) 새 자료 문서를 만들지 않고, 이미 회차마다 올라가는 `info.csv` 에 board '확정 예측' 줄로 넣었습니다(다른 화면은 board 이름으로 골라 읽어 영향 없음). 통합 결론은 올리는 예약 작업이 없고 `verdict/export_artifact.py` 결과를 올리는 구조라 그 파일을 고쳤습니다.
- **한 일**(커밋 8d5e336):

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `reach/judge_strip.py` | 없음 | 새 파일: `embed.js` 의 `build()` 를 파이썬으로 옮김(대상일 고르기·±1/2/3%·완충 값·보정 범위·믿을 만한 정도). 읽기만 함 |
| `reach/dash_export.py` | info.csv 에 판·검증·적중표 줄만 | 끝에 board '확정 예측' 줄 추가(대상 날짜, 판마다 계산 시각·±1/2/3%·80% 범위·믿을 만한 정도·완충 줄). 만들다 실패해도 나머지 CSV 는 그대로 |
| `verdict/export_artifact.py` | index.html + data/verdict.json | + data/brief.json·data/log/<대상일>_<판>.json, `embed.js` 를 페이지 안에 넣어 `build(day, logs, brief, 'verdict')` 를 #sub 아래 그림(data/ 를 못 읽으면 페이지 안 사본). 웹판용 `../judge/embed.js` 줄은 뺌 |
| claude.ai 통합 결론 대시보드 | 띠 없음 · 자료 12-03 10:50 계산 | v11 게시: 띠 「확정 예측 — 2026-12-04 장」 + 자료 12-03 20:28 계산(저장소 최신 그대로) |
| claude.ai 장중 도달 확률 대시보드 | 띠 없음 | 페이지(files/index.html v54)에 「확정 예측」 표 한 블록(제목 아래), info 자료를 새 info.csv 로(v43, 설명에 '확정 예측 표' 한 구절) |
| 웹판 `docs/`·`embed.js`·판 계산·기존 표·채점 기준·예약 작업 | 그대로 | 수정 없음(`do` 밖) |
| `ops/upgrade_queue.json` U-1203-6 | open | done(status · result · updated · by 만) |

- **확인 결과**: 12-04 장 값을 웹판 `embed.js`(node 로 같은 자료 실행)와 견줌 — 16:20판 고가 61.1/44.1/29.7% · 저가 53.3/38.5/27.3% · 범위 −1.56~+5.30, 20:10판 43.8/26.0/16.8% · 74.0/56.6/39.2%, 완충 값(그림자 시험) 54.1/36.8/24.5% · 61.6/45.8/32.1% 로 모두 같음. 12-03 장(9개 판)도 같음. 통합 결론은 내려받은 파일을 브라우저로 열어 띠 문장(방향 적중 52.9%·06:50판 65.3%)이 웹판과 같은 것을 봄. 장중 도달 확률 표는 같은 그리기 코드를 브라우저로 돌려 위 값과 오류 없음 확인. claude.ai 화면 자체 검사(check)는 아무도 열지 않아 아직 기록이 없습니다.
- **알아 두실 것**: 장중 도달 확률 표는 예약 작업이 info.csv 를 올릴 때마다(06:44·08:12·08:53·09:25·10:03·13:03·14:53·15:39·17:25·20:12) 함께 바뀝니다. 통합 결론은 지금처럼 손으로 올릴 때 `export_artifact.py` 가 알려 주는 data/ 파일까지 함께 올려야 띠가 최신이 됩니다(못 올려도 페이지 안 사본으로 그림).

## 2026-12-03 10:00 KST · upgrade:U-1203-3 · 업그레이드 U-1203-3 · 선물옵션·미국 옵션(build 작업에 깨우기 중복 확인 없음)

- **문제**: 업그레이드 요청 `upgrade:U-1203-3`(12/03 08:58부터, 위험 낮음). `fo-dashboard.yml` 의 깨우기 중복 확인(`ops/wake/guard.py`)이 krx 작업(19:17 칸만)에만 있어, 나머지 9칸의 GitHub 예약 실행이 깨우기 실행과 따로 build 를 끝까지 돌림(예: 12/03 06:37 예약 46976354131 과 깨우기 46976400400 이 둘 다 build). 감시가 연 고장 요청은 없었습니다.
- **원인**: 고장 아님 — build 작업(needs: krx, if: always())에 guard 단계가 빠짐.
- **한 일**: 요청 `do` 대로(커밋 3a0240f).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/fo-dashboard.yml` build 작업 | 첫 `actions/checkout@v4` 뒤 바로 '한국 파생 자료' | 그 사이에 '깨우기 중복 확인' 단계(주석 `# 2026-12-03 업그레이드 요청 U-1203-3`, if: 예약 실행이고 `needs.krx.result == 'skipped'`, GH_TOKEN, krx 작업과 같은 curl 한 줄) |
| cron·concurrency·krx 작업·다른 단계·`ops/wake/guard.py`·`active.json`·`targets.json` | 그대로 | 수정 없음(`do` 밖) |
| fo-dashboard 실행 | — | 손으로 돌리지 않음(KIS 조회·커밋이 생김 — `do` 의 하지 말 것) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(화면 변경 아님) |
| `ops/upgrade_queue.json` U-1203-3 | open | done(status · result · updated · by 만) |

- **확인 결과**: push 뒤 GitHub 워크플로 목록에서 `fo-dashboard` 상태 active, 이름이 경로가 아닌 `fo-dashboard` 로 읽힘(파일 읽기 오류 없음). 로컬 YAML 읽기에서도 build 단계 순서 확인. 로컬 actionlint 시험은 도구가 거부해 하지 않았습니다.
- **남은 확인**: 다음 GitHub 예약 fo-dashboard 실행(10:47 칸부터)이 깨우기 실행이 있는 칸에서 cancelled 되는지, 2~3일 뒤 `audit_7d.json` fo-dashboard `schedule.dup_cancelled` 가 3 보다 느는지는 이 회차 안에서 볼 수 없습니다 — 다음 업그레이드 점검이 봐 주면 됩니다.

## 2026-12-03 10:00 KST · upgrade:U-1203-4 · 업그레이드 U-1203-4 · 감시·수리·업그레이드(점검 숫자가 정시 시계 워크플로를 예약 지연으로 셈)

- **문제**: 업그레이드 요청 `upgrade:U-1203-4`(12/03 08:58부터, 위험 낮음). `ops/audit.py` 가 schedule 실행과 '깨우기' 실행만 예약 실행으로 세서, 정시 시계(cfclock)가 부르는 reach·reach-bars·reach-night·intraday-flow 의 늦게 온 예비 예약 실행 지연이 깃발('예약 지연 최대 1305분' 등)로 나옴.
- **원인**: 고장 아님 — 점검 계산이 정시 시계를 모름.
- **한 일**: `ops/audit.py` 예약 계산만 고침(커밋 00e0d66).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ops/audit.py` 머리 상수 | — | `CLOCK = {reach.yml, reach-bars.yml, reach-night.yml, intraday-flow.yml}`(주석: cfclock SLOTS 가 부름 — GitHub 예약은 예비) |
| 깨우기 실행 세는 줄 | 이름에 '깨우기' 든 workflow_dispatch | '깨우기' 또는 '정시 시계' 든 workflow_dispatch |
| CLOCK 워크플로 schedule 칸 | 지킴률·지연 숫자 그대로(깃발 남) | expected·actual 0, coverage·delay_median·delay_max None, clock=True, delay_note '정시 시계(cfclock)가 부름 — GitHub 예약은 예비(늦게 오면 스스로 멈춤)', 원래 숫자는 `schedule.backup` |
| 다른 워크플로 계산·성공률·최신성·웹판 페이지 코드·cfclock | 그대로 | 수정 없음(`do` 밖) — '정시 시계' 실행 이름은 intraday-flow 에만 있어 다른 워크플로 숫자에 영향 없음 |
| 화면(웹판 `docs/ops/` · claude.ai 대시보드) | 그대로 | 페이지 코드 수정 없음(자료만 새로 계산됨) |
| `ops/upgrade_queue.json` U-1203-4 | open | done |

- **확인 결과**(요청 `check`): `ops-audit` 손 실행 47006677999(days=7, 09:51 시작) 성공, 커밋 8d62d01. `docs/ops/data/audit_7d.json` 에서 네 워크플로 모두 `schedule.clock` true, flags 에 '예약 지연'·'예약 지킴' 없음(intraday-flow 의 '걸린 시간 늘어남'·'오래 걸림', reach-bars 의 '오래 걸림' 은 예약과 상관없는 깃발이라 남음), `schedule.backup` 에 원래 숫자(reach 31/24·77.4%·중앙 334.6분, reach-bars 2/1·1279.2분, reach-night 2/1·1304.8분, intraday-flow 19/11·502.3분·woken 2). 다른 워크플로(dashboard-update·fo-dashboard·watchdog·us-walls) 숫자는 7일 창이 2시간 남짓 밀린 만큼만 다름(계산 방식 같음). 웹판 운영 점검 페이지를 로컬 브라우저로 열어 오류 없음.

## 2026-12-03 10:00 KST · upgrade:U-1203-5 · 업그레이드 U-1203-5 · 감시·수리·업그레이드(README 에 12/02 새 워크플로 3개 없음)

- **문제**: 업그레이드 요청 `upgrade:U-1203-5`(12/03 08:58부터, 위험 낮음). README 에 research-reentry · rt-test · rtrelay-deploy 가 없음(12/02 U-1202-2 '보기만 한 것'에 적혔던 것).
- **원인**: 12/02 에 새 워크플로가 생긴 뒤 README 가 따라가지 않음(고장 아님).
- **한 일**: README.md 만 고침(커밋 104b042). 설명은 각 워크플로 머리말·`cfclock/wrangler.toml` 주석에서만 옮김.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 표 · 코스피 대시보드 워크플로 | … `reach-night` | + `rt-test`(지금판 중계 메움·한국투자 실시간 시험, 손으로 또는 cfclock 이 부름) · `rtrelay-deploy`(지금판 실시간 중계 배포, `rtrelay/` 가 바뀌면) |
| 표 · 시험·탐색 | … `reach-probe` | + `research-reentry`(재진입 기다리는 날 다시 검증, 손으로만, 결과 `reentry-wait` 가지) |
| '정해진 시각 장치 두 개' kospi-reach-clock | 시각별 호출만 | + 장중 3분마다 지금판 중계 감시·자동 복구(`rt-test` relay), 야간장 15분마다 야간선물 중계 감시(`night-rt`) 한 줄 |
| 코드·워크플로·화면 | 그대로 | 수정 없음(`do` 밖) |
| `ops/upgrade_queue.json` U-1203-5 | open | done |

- **확인 결과**(요청 `check`): 짧은 python 으로 main 의 `.github/workflows/*.yml` name: 값을 README.md 와 대조 — 빠진 이름 3 → 0. `git show --stat 104b042` 에 README.md 만.
- **수리 요청**: 세 건 모두 대기열 push 뒤 `ops-sync` 가 뺌. `state/repair_request.json` 은 직접 고치지 않음.

## 2026-12-02 09:52 KST · upgrade:U-1202-1 · 업그레이드 U-1202-1 · 분봉 수집기·한국투자 API(감시가 정시 시계로 도는 장중 수집 실패를 못 봄)

- **문제**: 업그레이드 요청 `upgrade:U-1202-1`(12/02 08:52부터, 위험 낮음). 감시 `run:flow` 는 예약 실행과 이름에 '깨우기'가 든 실행만 보는데, 실제 장중 수집은 11/27 부터 정시 시계(cfclock)가 부르는 이름 없는 `workflow_dispatch` 라, 감시가 보는 실행은 스스로 취소된 늦은 예약 실행뿐이었습니다. 감시가 연 고장 요청은 없었습니다.
- **원인**: 고장 아님 — 감시 거르기가 정시 시계 실행을 셈하지 않음. 최근 intraday-flow: 정시 시계 실행 46765855350(12/02 08:02 시작, 도는 중) · 46567148797(12/01 12:15 성공), 예약 실행 46738548225·46730958860·46644678034·46641080463 모두 cancelled.
- **한 일**: 요청 `do` ①②③ 대로(커밋 bff3329).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/intraday-flow.yml` 실행 이름 | 없음(늘 `intraday-flow`) | `run-name` 한 줄 — 손 실행이고 part≠test 면 `intraday-flow · 정시 시계 am|pm`, 그 밖은 `intraday-flow` |
| `intraday-flow.yml` 예약·concurrency·단계·입력·비밀값 | 그대로 | 수정 없음(`do` 밖) |
| `watchdog.py` check_run 거르기(예약 실행만 보는 항목) | 예약 + 이름에 '깨우기' | 예약 + 이름에 '깨우기' 또는 '정시 시계'. `run:flow` 의 need 1 · 재시도 안 함 · 수리 요청 엶은 그대로 |
| `watchdog.py` FRESH | `stale:kofia-pc` 로 끝 | 끝에 `stale:reach-am`(docs/reach/data/b1000.json · trading_am — 거래일 11:30 뒤 오늘 10:00판 없으면 멈춤 · 수리 요청 엶) |
| `cfclock/`·`ops/wake/guard.py`·다른 감시 항목·판정·카톡 글 | 그대로 | 수정 없음(이름을 보지 않음 — grep 으로 확인) |
| intraday-flow 실행 | — | 손으로 돌리지 않음(한국투자 API 수집, test 도 안 함) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(화면 변경 아님) |
| `ops/upgrade_queue.json` U-1202-1 | open | done(status · result · updated · by 만) |
| 수리 요청 `upgrade:U-1202-1` | 열림 | 대기열 push 뒤 `ops-sync` 가 뺌. `state/repair_request.json` 은 직접 고치지 않음 |

- **확인 결과**(요청 `check`): `watchdog` 손 실행 46782249699(09:50 시작, 8dc48ca) 성공 — 로그 "감시: 항목 37개 · 열린 문제 0개 · 알림 0통 · 확인 불가 0개". 바로 앞 실행 46780522339(09:37, 2cf798c)는 36개 → **1개 늚**(요청 글의 34→35 는 그 뒤 다른 항목이 늘어 숫자만 다름). 오늘 10:00판은 아직 계산 전(09:52)이라 `stale:reach-am` 은 11:30 뒤부터 판정. GitHub 의 intraday-flow 워크플로 이름이 push 뒤에도 `intraday-flow`(파일 읽기 오류 없음).
- **남은 확인**: 실행 이름이 `intraday-flow · 정시 시계 pm` 으로 붙는지는 오늘 12:02 정시 시계 실행에서 봐야 합니다(이 회차 안에서는 확인 불가). 다음 업그레이드 점검이 `actions/workflows/intraday-flow.yml/runs` 의 display_title 로 봐 주면 됩니다.

## 2026-12-02 09:52 KST · upgrade:U-1202-2 · 업그레이드 U-1202-2 · 감시·수리·업그레이드(README 에 12/01 새 워크플로 4개 없음·깨우기 대상 옛것)

- **문제**: 업그레이드 요청 `upgrade:U-1202-2`(12/02 08:52부터, 위험 낮음). README 에 kofia-pc · krx-pub-watch · kis-night-check · reach-probe 가 없고, reach-bars · reach-night 가 표에 없으며, kospi-wake 대상에 예약을 내린 kofia-watch 가 있고 krx-pub-watch 가 없었습니다.
- **원인**: 12/01 에 새 워크플로가 생긴 뒤 README 가 따라가지 않음(고장 아님).
- **한 일**: README.md 만 고침(커밋 8dc48ca). 설명은 각 워크플로 머리말에서만 옮김, 분류는 `ops/systems.json` 대로.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 표 · 코스피 대시보드 | 워크플로 4개 | + `reach-bars` · `reach-night`, 하는 일에 '새 판(08:10~20:10판)용 1분봉·모형과 20:10판' |
| 표 · 원자료 수집 | '금투협 공표 시각 재기', `kofia-watch` | '금투협 자료 PC 사본 받기', `kofia-watch`(12/01 예약 내림) · `kofia-pc` · `krx-pub-watch`(12/01~12/04), 결과 파일 `data/kofia_pc` |
| 표 · 분봉 수집기·한국투자 API | intraday-flow 까지 | intraday-flow 설명에 '새 판 6개 계산', + `kis-night-check`(손으로만) |
| 표 · 시험·탐색 | — | + `reach-probe`(손으로만) |
| '정해진 시각 장치 두 개' kospi-wake 대상 13개 | `kofia-watch` 포함 | `krx-pub-watch` 로 바꿈(`ops/wake/active.json` 과 같음) |
| 코드·워크플로·화면 | 그대로 | 수정 없음(`do` 밖) |
| `ops/upgrade_queue.json` U-1202-2 | open | done |
| 수리 요청 `upgrade:U-1202-2` | 열림 | 대기열 push 뒤 `ops-sync` 가 뺌 |

- **확인 결과**(요청 `check`, 짧은 python): 요청에 적힌 4개 이름 모두 README 에 `이름` 꼴로 나옴(4개 → 0개) · kospi-wake 목록 13개 = active.json workflows 파일들의 name 13개(차이 없음) · `git show --stat 8dc48ca` 은 README.md 만.
- **보기만 한 것(요청 밖, 고치지 않음)**: 요청을 쓴 뒤 12/02 09:00~09:29 에 생긴 워크플로 3개(`research-reentry` · `rt-test` · `rtrelay-deploy`)는 README 에 아직 없습니다 — 전체 이름 검사로는 3개 남음. `do` 밖이라 넣지 않았고 다음 업그레이드 점검 몫입니다.

## 2026-12-01 09:51 KST · upgrade:U-1201-2 · 업그레이드 U-1201-2 · 감시·수리·업그레이드(감시에 새 kofia-pc 워크플로 실패·금투협 PC 사본 멈춤 추가)

- **문제**: 수리 요청 1건 — 업그레이드 요청 `upgrade:U-1201-2`(12/01 08:58부터, 위험 낮음). 12/01 새로 생긴 `kofia-pc.yml`(PC 수집기가 금투협 자료를 바뀔 때만 보냄 → `data/kofia_pc`)이 `watchdog.py` 의 RUNS·FRESH 에 없어, 실패하거나 PC 가 며칠 꺼져 있어도 알림이 없었습니다. 감시가 연 고장 요청은 없었습니다.
- **원인**: 새 워크플로가 감시 목록에 아직 들어가지 않음(고장 아님). `kofia-pc` 첫 실행 46537705323(12/01 08:33 시작) 성공, `data/kofia_pc` 마지막 커밋 4b0d199(12/01 08:34).
- **한 일**: 요청 `do` 대로 `watchdog.py` 만 고쳤습니다(커밋 e9bdc8b). `do` 의 주석 글은 'U-1201-3' 이었으나 대기열에 U-1201-3 이 없고 이 요청이 U-1201-2 라 주석 번호를 U-1201-2 로 적었습니다.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `watchdog.py` RUNS | 21개(`run:ai-alert` 로 끝) | 22개 — 끝에 `run:kofia-pc`(kofia-pc.yml · main · need 1 · grace 0 · 자동 재시도 함 · 수리 요청 엶) |
| `watchdog.py` FRESH | 11개(`stale:intraday` 로 끝) | 12개 — 끝에 `stale:kofia-pc`(data/kofia_pc · age 128시간 · 알림만, 수리 요청 안 엶 · PC 수집기 확인 안내) |
| 다른 감시 항목·판정·카톡 글, `kofia-pc.yml`·`kofia_pc_ingest.py` | 그대로 | 수정 없음(`do` 밖) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(화면 변경 아님) |
| `ops/upgrade_queue.json` U-1201-2 | open | done(status · result · updated · by 만 고침) |
| 수리 요청 `upgrade:U-1201-2` | 열림 | 대기열 push 뒤 `ops-sync` 가 스스로 뺌. `state/repair_request.json` 은 직접 고치지 않음 |

- **확인 결과**(요청 `check`): `watchdog` 손 실행 46548410480(09:49 시작, e9bdc8b) 성공 — 로그 "감시: 항목 34개 · 열린 문제 0개 · 알림 0통 · 확인 불가 0개". 바로 앞 실행 46546775546(09:37, 8fbadea)은 항목 32개 → **2개 늚**. `report/watchdog.md` 열린 문제 없음. 확인 불가 0개(`data/kofia_pc` 마지막 커밋 12/01 08:34).

## 2026-11-30 20:55 KST · upgrade:U-1130-2 · 업그레이드 U-1130-2 · 코스피 대시보드(금투협 FreeSIS 수집 11/27 부터 매번 실패 — 카톡 자료 줄 '주의 2건' 고정)

- **문제**: 수리 요청 1건이 열려 있었습니다 — 업그레이드 요청 `upgrade:U-1130-2`(11/30 08:58부터). `dashboard_collect.py` 의 `freesis_items()` 가 `07_금투협_증시자금추이` · `08_금투협_신용공여잔고추이` 를 못 받아, 값은 예비 출처로 채워지는데도 자료 점검이 '주의 2건(금투협_증시자금 수집, 금투협_신용공여 수집)'으로 나갑니다. 감시가 연 고장 요청은 없었습니다.
- **원인**: **코드 고장이 아니라 연결 자체가 막혔습니다.** 금투협 사이트는 살아 있고 주소도 그대로인데, GitHub 러너와 이 수리 작업 환경(둘 다 해외 클라우드)에서만 `freesis.kofia.or.kr` 에 닿지 않습니다 — 해외 · 클라우드 IP 차단으로 보입니다(금투협 쪽 설정이라 단정은 못 합니다).
  - 마지막 성공: dashboard-update 45910617555(11/27 08:23 시작) — 08:39:20 에 07 · 08 저장(15행, 기준일 11/25 까지), "실패: []".
  - 막히기 시작: 11/27 13:53. 공표 시각 재기(kofia-watch 45942567484)가 13:53 · 14:04 빈 응답(JSONDecodeError), 14:14 "Connection reset by peer". 같은 날 dashboard-update 45943747104(14:06 수집) · 45953644228(15:51) · 45990023170(20:43) · 46006756902(22:24)는 워밍업은 통과하고 자료 요청에 빈 응답(JSONDecodeError)을 받았습니다.
  - 11/30: 워밍업부터 연결 시간 초과(ConnectTimeout, 30초) — 46323027665(08:23 수집) · 46368330887(15:51) · 46408820883(20:24) · 46408950952(20:30), 본 4개 실행 모두. kofia-watch 46321602343 도 08:08 · 08:18 · 08:39 세 번 모두 연결 시간 초과.
  - 구분으로 세면 11/27 0831(다시 돈 실행) · 1540 · 1840, 11/30 0831 · 1540 · 1840 — **6개 구분 연속**입니다(요청 글을 쓸 때는 4개).
  - 이 작업 환경에서 20:48~20:50 에 요청의 `do` ① 대로 시험: 워밍업 주소 · `/meta/getMetaDataList.do` · 첫 쪽 모두 응답 없음(https 는 약 14초 뒤 연결 끊김 · 코드 000, http 는 "upstream connect error … connection timeout" 503). `www.kofia.or.kr` 도 같습니다. 같은 환경에서 `data.krx.co.kr` 은 0.8초에 200, `finance.naver.com` 은 1.3초에 302 — 작업 환경 통신은 정상입니다. 응답이 HTML 로 바뀐 것이 아니라 응답 자체가 오지 않습니다.
  - 한국 위치로 지정한 외부 읽기 도구(Firecrawl, 20:52쯤)로 같은 워밍업 주소를 읽으면 **200 · text/html · 제목 "app/com/main/Main"** 으로 열립니다(이 도구가 실제로 한국 망에서 나갔는지는 따로 확인하지 못했습니다). 자료 요청(POST)까지는 해 보지 않았습니다.
  - 예비 출처로는 값이 계속 들어옵니다 — 11/30 15:54 점검(46368330887)에서 금투협 신용융자 · 예탁금이 기준일 11/27 로 '정상'(08:27 점검 때는 11/26). 금투협이 11/30 낮에도 공표를 한 것으로 보여 사이트 장애는 아닌 것으로 봅니다.
- **한 일**: **고치지 않았습니다(요청 `do` 의 ③).** 연결(TCP)이 맺어지지 않는 것이라 `do` ② 가 허락한 요청 쪽 수정(주소 · 머리글 · 워밍업 순서 · 시간 제한)으로는 닿게 할 수 없습니다. 새 출처 추가 · `health_check.py` 판정 · 카톡 자료 줄 글 바꾸기 · dashboard-update 손 실행은 `do` 가 하지 말라고 한 일이라 하지 않았습니다.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `dashboard_collect.py` `freesis_items()`(주소 · 머리글 · 워밍업 · 시간 제한 30초) | 그대로 | 수정 없음(고칠 수 있는 요청 쪽 원인이 없음 — 연결 자체가 안 됨) |
| `health_check.py` 230줄('수집 실패(예비 출처로 채움)' → 주의) · 카톡 자료 줄 글 | 그대로 | 수정 없음(`do` 가 금지 — 사용자 결정) |
| `kofia_watch.py` · `kofia-watch.yml` | 그대로 | 수정 없음(요청 밖) |
| dashboard-update 실행 | — | 손으로 돌리지 않음(KRX 로그인이 들어감 · 고친 것이 없어 확인할 것도 없음) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| `ops/upgrade_queue.json` U-1130-2 | open | failed(status · result · updated · by 만 고침 — 커밋 45bb73b) |
| 수리 요청 `upgrade:U-1130-2` | 열림 | 닫힘 — 대기열 push 뒤 `ops-sync`(46413462742, 20:53)가 스스로 뺌(커밋 1423a9e). 열린 요청 0건. `state/repair_request.json` 은 직접 고치지 않음 |

- **확인 결과**: 요청의 `check` ③ — 이 항목 failed 와 이유를 대기열에 적었습니다. 자료 줄은 그대로 '주의 2건(금투협_증시자금 수집, 금투협_신용공여 수집)'입니다(`report/health.json` 11/30 20:34 · 1840). 금투협 값 자체는 정상(기준일 11/27)입니다.
- **보고**: `alerts/repair.txt` push(커밋 805ee8d) 뒤 `watchdog`(46413665226, notify, 20:55)가 카카오톡 3통을 보냄 — 로그에 "발송 200 · result_code 0" 정확히 3번, 재시도 줄 없음(글 수 3 = 발송 3).
- **남은 일(사용자 결정 필요, 고치지 않음)**: 이대로면 dashboard-update 가 돌 때마다 자료 줄이 '주의 2건'으로 나가 진짜 주의가 묻힐 수 있습니다. 고르실 수 있는 길 — ① 이 백업 수집(07 · 08 FreeSIS)을 빼기: 금투협 값을 받는 길이 예비 출처 하나만 남습니다. ② 수집은 두고, 예비 출처로 채운 날은 자료 줄에서 주의로 세지 않기: 금투협이 다시 열리면 스스로 이어지지만, 예비 출처까지 늦는 날에만 알게 됩니다. 둘 다 구조 · 판정 변경이라 손대지 않았습니다. 기다려 보는 길도 있습니다(차단이 풀리면 저절로 돌아옴 — 언제 풀릴지는 확인 불가).
- **보기만 한 것(요청 밖, 고치지 않음)**: ① 공표 시각 재기(`kofia-watch`)도 같은 이유로 11/27 14:14 부터 못 읽습니다 — `kofia_pub_log.csv` 의 마지막 줄이 11/26 공표(기준일 11/25)에서 멈췄고, 날마다 세 번 실패한 뒤 그날은 쉽니다(실행은 '성공'으로 끝나고 `watchdog.py` 감시 항목에도 없어 알림이 없음). 위 결정과 함께 이 워크플로를 둘지도 보실 일입니다. ② kofia-watch 가 11/24 에 생겨 10분마다 읽기 시작했고 사흘 뒤 막혔습니다 — 이것이 차단의 계기였는지는 확인 불가입니다. ③ 이 회차 도구 목록에도 `add_repo` 가 없었습니다 — 저장소가 세션에 이미 붙어 있어(push 됨) 그대로 진행했습니다.

## 2026-11-30 09:55 KST · stale:usk · upgrade:U-1129-3 · upgrade:U-1129-4 · upgrade:U-1129-5 · 미국·한국 연동 자료(웹판 10절) 멈춤 + 업그레이드 요청 3건(카톡 연결 실패 재시도 · 감시 항목 3개 · README)

- **문제**: 수리 요청 5건이 열려 있었습니다 — 감시가 연 고장 요청 1건(`stale:usk`, 11/29 23:38부터)과 업그레이드 요청 4건. 고장 요청을 먼저 보고, 업그레이드 요청은 한 회차 3건 한도에 따라 `created` 가 이른 U-1129-3 · U-1129-4 · U-1129-5 를 했습니다. U-1130-2(금투협 FreeSIS 수집 실패)는 다음 회차입니다.
- **stale:usk (미국·한국 연동 자료 멈춤 — 마지막 갱신 11/28 07:28, 50시간 전)**
  - 원인: **고장이 아닙니다.** 감시 기준과 예약 간격이 주말에 맞지 않습니다. `usk` 예약은 화~토 07:17 · 월~금 19:27 이라 토요일 07:17 실행 뒤 월요일 19:27 까지 60시간 동안 예약이 없는데, 감시 `stale:usk` 는 40시간 넘게 그대로면 멈춤으로 봅니다. 그래서 토 07:28 + 40시간 = 일 23:28 뒤 첫 감시(23:38)에 열렸습니다. `usk` 가 `main` 예약으로 돌기 시작한 것이 11/23(월)이라 이번이 첫 주말입니다.
  - 실행 기록: 마지막 정시 실행 46075765726(`usk · 깨우기`, 11/28 07:17 시작 · 07:28 끝) **성공** — `deriv-research` 의 `deriv/us/out/dash.json` 마지막 커밋 0b220d9(11/28 07:28). 그 뒤 46105227498(11/28 12:56, 5시간 39분 늦게 온 예약 실행)은 깨우기 중복 확인이 스스로 취소(정상 동작). 실패한 실행은 없습니다. 그 앞 46057362581 은 11/27 19:27 예약이 11/28 04:32 에 시작(9시간 5분 지연)해 성공.
  - 한 일: **고칠 코드 없음 · 다시 돌리지 않음.** ① 미국 장은 금요일(11/27) 뒤로 열리지 않아 토 07:17 실행 뒤 새로 받을 자료가 없습니다. ② 지금(월 09:50 = 뉴욕 일 19:50) 손으로 돌리는 것은 정해진 시간대 밖입니다 — `us_collect.py` 는 뉴욕 16:30 뒤면 '오늘' 행도 확정 종가로 쓰는데, 일요일 저녁은 선물 야간장이 막 열린 때라 장중 값이 확정으로 들어갈 수 있습니다. ③ 손 실행은 `deriv/us/trigger.txt`(지금 `collect` / `yf chain`)를 따라 수집만 하므로 `dash.json` 이 바뀌지도 않습니다(깨우기 입력 `slot` 을 흉내 내는 일은 하지 않음).
  - 닫히는 때: 오늘 19:27 정시 실행이 `dash.json` 을 새로 쓰면 다음 감시가 스스로 닫습니다(깨우기 장치 켜짐 — `ops/wake/active.json`, 대상에 `usk.yml`).
- **U-1129-3 (카톡 보내기에 연결 실패 재시도)**
  - 원인: `kakao_send.py` 가 토큰 받기·글 보내기 요청을 한 번씩만 해서, 연결이 한 번 안 되면 그 카톡이 사라졌습니다(11/25 20:23 확정 카톡, dashboard-update 45603927664).
  - 한 일: `kakao_send.py` 만 고쳤습니다(커밋 926ccac). 도우미 `post()` · `never_connected()` 를 두고 두 요청을 모두 이 도우미로 합니다.
  - 확인: 네트워크 없이 `requests.post` 를 가짜로 바꾼 시험 12가지 + 이 컴퓨터 안에서 진짜 `requests` 가 내는 예외 4가지 = **16가지 모두 통과**. (가) 토큰 ConnectTimeout 2번 뒤 성공 → 토큰 요청 3 · 글 1번만 · 쉼 5·15초 (나) 보내기 연결 실패 1번 뒤 성공 → 글 1번만 (다) 보내기 ReadTimeout · 'Connection aborted' → 다시 보내지 않음, 토큰 ReadTimeout → 다시 요청하지 않음 (마) 글 3통 중 첫 통이 세 번 다 연결 실패 → 나머지 2통 시도 안 함 · 종료 값 3(토큰이 세 번 다 실패면 종료 값 2) (라) 정상 글 3통 → 토큰 1 + 글 3(고치기 전과 같음). 진짜 예외: 닫힌 포트(연결 거부) · 없는 이름(이름 풀이 실패) → 다시 시도 대상, 보낸 뒤 끊김 · 응답 시간 초과 → 다시 시도 안 함. 실제 카톡은 시험으로 보내지 않았습니다. 현장 확인(첫 카톡 실행 로그의 '발송 200' 수)은 이 보고 글 발송으로 보고 아래 '보고'에 적습니다.
- **U-1129-4 (감시에 카톡 워크플로 2개 실패 · 분봉 가지 멈춤 추가)**
  - 원인: `watchdog.py` 의 RUNS · FRESH 에 `ops-notify` · `ai-board-alert` · `intraday-data` 가지가 없었습니다.
  - 한 일: `watchdog.py` 만 고쳤습니다(커밋 355af45). RUNS 끝에 2줄, FRESH 끝에 1줄 — 요청의 `do` 에 적힌 그대로입니다.
  - 확인: ① 가짜 실행 목록으로 `check_run()` — 마지막 성공 → 문제 없음, 마지막 실패 · 시작 실패 → 문제(자동으로 다시 돌리지 않음), 취소 뒤 성공 → 문제 없음. 가짜 커밋 시각으로 `check_fresh()` — 127시간 정상 · 128.5시간 멈춤. ② `watchdog` 손 실행 46331437985(09:52) **성공** — 로그 "감시: 항목 32개 · 열린 문제 1개 · 알림 0통 · 확인 불가 0개"(직전까지 29개). 열린 문제 1개는 위 `stale:usk` 이고 새 문제는 없습니다(`report/watchdog.md` 그대로 — 상태 저장 단계 건너뜀). 지금 `ops-notify` 마지막 실행 46325649708(11/30 08:52) 성공, `ai-board-alert` 46319639871(11/30 07:46) 성공, `intraday-data` 의 `intraday/` 마지막 커밋 11/27 16:14(66시간).
- **U-1129-5 (README 가 11/15 그대로)**
  - 한 일: `README.md` 만 고쳤습니다(커밋 51ddf65). 시각표를 지금 예약으로, 새 절 「시스템 한눈에」(10개) · 「정해진 시각 장치 두 개」 · 「설명 문서가 없는 폴더 세 개」(reach · cfclock · nowcast — 코드 머리말에 적힌 내용만).
  - 확인: 짧은 python 대조 — 시스템 10개 이름 모두 있음 · 표시 없이 적은 워크플로 이름 30개가 모두 `main` 의 `name:` 값에 있음(없는 이름 0개) · '(다른 가지)' 31개 = `ops/systems.json` 61개 중 `main` 에 파일이 없는 31개와 같음 · 시각표 9개 시각이 `update.yml` cron 과 같음 · 깨우기 대상 13개가 `ops/wake/targets.json` 과 같음. `git show --stat` 에 `README.md` 만(+50 −10).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `usk.yml` · `deriv/us/` 코드 · `deriv/us/trigger.txt` · 감시 `stale:usk` 기준(40시간) | 그대로 | 수정 없음(고장난 코드가 없음 · 기준 변경은 사용자 결정). `usk` 를 손으로 돌리지 않음 |
| `kakao_send.py` 토큰 받기(kauth) · 글 보내기(kapi) 요청 | `requests.post(…, timeout=30)` 한 번씩 — 연결이 안 되면 예외로 끝남(종료 값 1) | 도우미 `post()` — 연결이 아예 맺어지지 않은 실패(ConnectTimeout, 속 원인이 NewConnectionError · NameResolutionError 인 ConnectionError)일 때만 5초 · 15초 쉬고 다시(처음 것까지 3번). 세 번 다 안 되면 "카카오 연결 실패(3번 시도)" 한 줄 + 종료 값(토큰 2 · 보내기 3), 남은 글은 시도하지 않음 |
| `kakao_send.py` ReadTimeout · 보낸 뒤 끊김 · 응답이 온 경우(4xx · 5xx) | 다시 시도 안 함 | 그대로(다시 시도 안 함 — 글이 이미 나갔거나 새 토큰이 이미 발급됐을 수 있음) |
| 보내는 글 · 통수 · 링크 · 버튼 · 토큰 저장 방식 · 워크플로의 `\|\| echo` · `timeout=30` | 그대로 | 수정 없음 |
| `watchdog.py` RUNS | 19줄 | 21줄 — `run:ops-notify`(운영 점검 카톡 보내기) · `run:ai-alert`(AI 경고판 변동 카톡 보내기): `need=1` · `rerun=False` · `repair=True` |
| `watchdog.py` FRESH | 10줄 | 11줄 — `stale:intraday`(`intraday-data` 가지 `intraday`, `max_h=128`, `repair=False`, 알림만) |
| `watchdog.py` 다른 감시 항목 · 규칙 · 재시도 횟수 · 예약 | 그대로 | 수정 없음 |
| `README.md` 머리말 · 시각표 | 15:40(잠정) · 18:40(확정) 두 번, Claude 16:10 · 19:10 | 아침 확정 08:23 · 잠정 15:43 · 확정 20:23(구분마다 1시간 간격 1~3차), Claude 게시 08:55 · 15:55 · 20:55 |
| `README.md` 시스템 설명 | 코스피 대시보드만(다른 9개 시스템 한 줄도 없음) | 「시스템 한눈에」 표 10줄 · 「정해진 시각 장치 두 개」(kospi-wake · kospi-reach-clock) · 「설명 문서가 없는 폴더 세 개」(reach · cfclock · nowcast) |
| `README.md` 「자주 생기는 일」 GitHub 예약 지연 줄 | "몇 분~수십 분 늦을 수 있다. Claude 예약 작업은 30분 여유" | 몇 시간씩 늦거나 빠진 적이 있어 정해진 시각 장치와 구분마다 세 번 시도로 보충, 감시가 알림 |
| `README.md` 나머지(한 번만 할 일 · 자료 점검 · 폴더 · 손으로 돌릴 때) | 그대로 | 수정 없음(손으로 돌릴 때 한 줄에 구분 이름만 덧붙임) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `stale:usk` | 열림 | 열림 그대로 — 오늘 19:27 `usk` 정시 실행 뒤 감시가 스스로 닫음. `state/repair_request.json` 은 직접 고치지 않음 |
| `ops/upgrade_queue.json` U-1129-3 · U-1129-4 · U-1129-5 | open | done(status · result · updated · by 만 고침 — 커밋 eb1d865) |
| 수리 요청 `upgrade:U-1129-3` · `upgrade:U-1129-4` · `upgrade:U-1129-5` | 열림 | 닫힘 — 대기열 push 뒤 `ops-sync` 가 스스로 뺌(커밋 baf136b, 09:59). 남은 열림 2건: `stale:usk` · `upgrade:U-1130-2` |
| 수리 요청 `upgrade:U-1130-2` | 열림 | 열림 그대로(다음 회차) |

- **보고**: `alerts/repair.txt` push 뒤 `watchdog`(46331946525, notify, 09:57)가 카카오톡 5통을 보냄 — 로그에 "발송 200 · result_code 0" 정확히 5번, 재시도 줄 없음. 고친 `kakao_send.py` 로 나간 첫 카톡이라 U-1129-3 의 현장 확인을 겸합니다(글 수 5 = 발송 5).
- **남은 일(사용자 결정 필요, 고치지 않음)**: 이대로면 **매주 일요일 밤 23시 반쯤 `stale:usk` 거짓 알림**이 오고 수리 요청이 열립니다(월요일 19:27 실행 뒤 닫힘). 고르실 수 있는 길 — ① 감시 `stale:usk` 의 기준을 주말 간격(토 07:28 → 월 19:40 무렵, 약 60시간)을 넘기는 값으로 늘리기(예: 64시간. 평일에 하루 통째로 멈춘 것은 그만큼 늦게 앎) ② 판정을 '거래일에 든 시간'으로 바꾸기(`ops/audit.py` 의 `trading_only` 와 같은 식) ③ `usk` 예약을 주말에도 한 번 넣기. 셋 다 기준 · 예약 변경이라 손대지 않았습니다.
- **남은 일(다음 회차)**: U-1130-2(금투협 FreeSIS 수집 11/27 부터 실패)는 한 회차 3건 한도로 다음 회차에 합니다.
- **보기만 한 것(요청 밖, 고치지 않음)**: ① `run_pipeline.py` 228줄은 카톡 단계를 120초 제한으로 부릅니다. 새 재시도는 가장 길면 토큰 110초 + 글 110초라, 연결 실패가 길게 이어지는 날에는 120초에서 끊겨 '실패'로 적힐 수 있습니다(전에는 30초에 실패 · 정상인 날은 영향 없음). `do` 가 `kakao_send.py` 만 고치라고 해 손대지 않았습니다. ② 09:10판 계산 시각이 `reach/flow.py` 머리말(09:05:20)과 `intraday-flow.yml` 머리말(09:12:30)에 서로 다르게 적혀 있어 README 에는 시각을 적지 않았습니다. ③ 이 회차 도구 목록에 `add_repo` 가 없었습니다 — 저장소가 세션에 이미 붙어 있어(push 됨) 그대로 진행했습니다.

## 2026-11-29 20:55 KST · upgrade:U-1128-2 · upgrade:U-1128-3 · upgrade:U-1129-2 · 업그레이드 요청 3건(ai-board 뒤따라 돌기 조건 · 선물·옵션 원자료 멈춤 감시 · 점검 최신성 주말 빼기)

- **문제**: 수리 요청에 업그레이드 요청 6건이 열려 있었습니다(감시가 연 고장 요청은 없음). 한 회차 3건 한도에 따라 `created` 가 이른 U-1128-2 · U-1128-3 · U-1129-2 를 했습니다.
- **U-1128-2 (ai-board 가 취소된 dashboard-update 뒤에도 다시 계산·커밋)**
  - 원인: `.github/workflows/ai-board.yml` 의 `workflow_run`(dashboard-update completed)이 결과를 가리지 않아, 깨우기 중복 확인으로 스스로 취소한 실행 뒤에도 계산이 돌고 받은 시각만 바뀐 커밋이 생겼습니다(11/28 밤 6번 취소 뒤 커밋 5개).
  - 한 일: `build` 작업에 `if` 한 줄을 넣었습니다(커밋 b5c007b). `fo-dashboard.yml` 의 `build` 와 같은 식입니다.
  - 확인: 워크플로 파일이 문법대로 읽히고 GitHub 에서 `active` 입니다. 예약 3개 · push · 손 실행 조건은 식에서 그대로 통과합니다. 감시(`run:ai-board`)는 `skipped` 를 실패로 세지 않습니다(`watchdog.py` 의 BAD 에 없음). **현장 확인은 아직 못 했습니다** — 취소된 dashboard-update 뒤에 skipped 로 끝나는지, 성공 뒤에는 그대로 도는지는 11/30(월) 평일 실행부터 볼 수 있고, 요청의 `do` 가 손으로 돌려 확인하지 말라고 했습니다.
- **U-1128-3 (감시에 선물·옵션 원자료 멈춤 감시가 없음)**
  - 원인: `watchdog.py` 의 FRESH 목록에 deriv-research 가지의 `deriv/data` 가 없었습니다.
  - 한 일: FRESH 끝에 `stale:deriv-data` 한 줄을 더했습니다(커밋 1509269). 128시간 · `repair=False`(알림만, 수리 요청은 열지 않음).
  - 확인: ① 가짜 커밋 시각으로 `check_fresh()` 를 돌림 — 127시간 정상 · 128.5시간 멈춤 · 129시간 멈춤. ② `watchdog` 손 실행 46259245784(20:50) 성공 — 로그 "감시: 항목 29개 · 열린 문제 0개 · 알림 0통 · 확인 불가 0개"(직전까지 28개). `report/watchdog.md` 는 그대로 "열린 문제 없음". 감시는 항목별 줄을 찍지 않아, `stale:deriv-data` 를 읽은 흔적은 항목 수 28 → 29 와 확인 불가 0개로 봤습니다(`deriv/data` 마지막 커밋 11/27 20:51, 48시간).
- **U-1129-2 (점검 숫자 최신성이 주말을 빼지 않아 평일 자료 3개를 '멈춤'으로 셈)**
  - 원인: `ops/audit.py` 의 `freshness()` 가 지난 시간을 달력 시간으로만 셌습니다.
  - 한 일: `ops/systems.json` 의 세 줄에 `trading_only` 를 더하고, `ops/audit.py` 에 `trading_day()`(watchdog.py 것과 같음) · `trading_hours()` 를 넣어 그 세 줄만 토·일·휴장일의 시간을 빼고 판정하게 했습니다(커밋 bbfcf34). 달력 시간은 `age_cal_h` 로 함께 적습니다.
  - 확인: ① 계산 시험 — 11/27 22:26 → 11/29 07:18 = 1.6시간, → 11/30 07:18 = 8.9시간, 목 22:00 → 금 07:00 = 9.0시간(그대로). 12/24 22:00 → 12/28 07:00 = 9.0시간(12/25 휴장), 12/30 20:00 → 1/4 07:18 = 11.3시간(12/31·1/1 휴장). ② 가짜 커밋 시각으로 옛 코드와 대조 — `trading_only` 가 없는 11줄은 결과가 글자까지 같음. ③ `ops-audit` 손 실행 46259248233(20:50, 7일) 성공 · errors 없음 — 아래 표. `ops/trigger.txt` 를 고치는 대신 `workflow_dispatch`(days 7)로 불렀습니다(같은 워크플로 · 같은 코드, 파일을 하나 덜 건드림).

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/ai-board.yml` `build` 작업 | 조건 없음 — dashboard-update 가 어떻게 끝나든(취소·실패 포함) 뒤따라 돎 | `if: ${{ github.event_name != 'workflow_run' \|\| github.event.workflow_run.conclusion == 'success' }}` — dashboard-update 가 성공으로 끝났을 때만 뒤따라 돎 |
| `ai-board.yml` 예약(06:41·07:07·07:23) · push · 손 실행 · `ai_board.py` · `ai_feed.py` · 알림 조건 | 그대로 | 수정 없음. 손으로 돌리지 않음 |
| `watchdog.py` FRESH | 9줄(선물·옵션 원자료 없음) | 10줄 — `dict(key='stale:deriv-data', br='deriv-research', path='deriv/data', label='선물·옵션 원자료', rule='age', max_h=128, repair=False, hint=…)` |
| `watchdog.py` 다른 감시 항목 · 규칙 · 예약 · `deriv/collect.py` · `deriv/trigger.txt` | 그대로 | 수정 없음 |
| `ops/systems.json` 코스피 '웹판 자료' · '카톡 발송 기록', 방어종목 '명단 웹판 자료' | `max_h` 30 | `max_h` 30(그대로) + `"trading_only": true` |
| `ops/audit.py` `freshness()` | 모든 줄: 지난 시간 = 달력 시간 | `trading_only` 줄: 지난 시간(`age_h`) = 거래일에 든 시간만, 달력 시간은 `age_cal_h`. 다른 줄은 전과 같음 |
| `docs/ops/data/audit_7d.json` 코스피 웹판 자료 | 38.3시간 · 멈춤(12:42) | 1.6시간(달력 46.4) · 정상(20:51) |
| 같은 파일 코스피 카톡 발송 기록 | 39.9시간 · 멈춤 | 3.2시간(달력 48.1) · 정상 |
| 같은 파일 방어종목 명단 웹판 자료 | 39.8시간 · 멈춤 | 3.1시간(달력 48.0) · 정상 |
| 같은 파일 나머지 11줄 | 달력 시간 | 달력 시간 그대로(12:42 → 20:51 사이 8.1~8.2시간씩 늘었고, AI 경고판 2줄은 19:38 에 새로 갱신됨) |
| 같은 파일 summary.stale_data | 4 | 3 — 세 줄이 빠지고(연구소 웹판 1줄 남음), 그사이 48시간을 넘긴 2줄(금투협 공개 시각 기록 54.6시간 · 분봉 기록 가지 52.6시간)이 새로 들어옴 |
| `max_h` 숫자 · `watchdog.py` 의 주말 규칙 · 워크플로 · cron · `ops/trigger.txt` | 그대로 | 수정 없음 |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(웹판 '운영 점검'은 자료 파일을 읽을 뿐, 화면 코드는 안 바꿈 — 아래 '보기만 한 것' ②) |
| `ops/upgrade_queue.json` U-1128-2 · U-1128-3 · U-1129-2 | open | done(status · result · updated · by 만 고침) |
| 수리 요청 `upgrade:U-1128-2` · `upgrade:U-1128-3` · `upgrade:U-1129-2` | 열림(6건 중 3건) | 닫힘 — 대기열 push 뒤 `ops-sync` 가 스스로 뺌(커밋 37c5781, 20:54). 남은 열림 3건: `upgrade:U-1129-3` · `upgrade:U-1129-4` · `upgrade:U-1129-5`. `state/repair_request.json` 은 직접 고치지 않음 |

- **보고**: `alerts/repair.txt` push 뒤 `watchdog`(46259517236, notify)가 카카오톡 4통을 보냄(발송 200 · result_code 0 네 번).
- **남은 일**: U-1129-3(카톡 보내기 연결 실패 재시도) · U-1129-4(감시에 카톡 워크플로 2개·분봉 가지 추가) · U-1129-5(README 고쳐 쓰기)는 한 회차 3건 한도로 다음 회차에 합니다. U-1128-2 의 현장 확인은 11/30(월) 평일 실행 뒤에 할 수 있습니다.
- **보기만 한 것(요청 밖, 고치지 않음)**: ① 금투협 공개 시각 기록(kofia-watch 가지)과 분봉 기록 가지(intraday-data)도 마지막 갱신이 11/27(금)이고 주말 사이 48시간을 넘어 점검 숫자에 '멈춤'으로 나옵니다. U-1129-2 의 `do` 가 정한 세 줄이 아니라 손대지 않았습니다. ② 웹판 '운영 점검'의 '지난 시간' 칸은 `age_h` 를 그대로 보여 주므로, 그 세 줄에서는 주말을 뺀 시간(예: 마지막 갱신 11/27 22:26 인데 1.6)이 보입니다. 달력 시간(`age_cal_h`)을 화면에 함께 보이려면 화면 수정이 필요합니다. ③ 이 회차에는 예약 본문이 말한 `add_repo` 도구가 없었습니다. 저장소가 이미 붙어 있어 받기·push 는 그대로 됐습니다.

## 2026-11-29 09:55 KST · upgrade:U-1127-1 · upgrade:U-1127-3 · upgrade:U-1128-1 · 업그레이드 요청 3건(VIX 휴장일 · 수집 폴더 날짜 · 점검 실행 목록 한도)

- **문제**: 수리 요청에 업그레이드 요청 6건이 열려 있었습니다(감시가 연 고장 요청은 없음). 한 회차 3건 한도에 따라 `created` 가 이른 U-1127-1 · U-1127-3 · U-1128-1 을 했습니다.
- **U-1127-1 (VIX 수집이 미국 휴장일 값을 확정 종가로 받음)**
  - 원인: `dashboard_collect.py` 가 "뉴욕 16:30 지남 = 끝난 날"로만 보고 토·일·휴장일을 몰랐습니다(11/26 추수감사절 야후 값 26.8).
  - 한 일: 코드는 11/27 09:51 회차의 커밋 f9541c2 로 이미 고쳐져 있었습니다(그 회차가 기록·보고 전에 멈춤). 다시 고치지 않고 확인과 기록만 했습니다.
  - 확인: ① 네트워크 없이 가짜 응답을 넣어 `_vix_sources()` 를 돌림 — 출처 4곳 모두 2026-11-26 · 2026-12-25 · 토요일(11/28)은 버리고 2026-11-25 · 2026-11-27 은 남김. `us_final_date()` 는 뉴욕 11/26 17:00 → 11/25, 12/25 17:00 → 12/24, 11/28(토) → 11/27, 11/27 17:00 → 11/27. 휴장일 목록은 `health_check.py` 와 같음. ② 정시 실행 `dashboard_20261127_1540` · `_1840` 의 `13_VIX_일별.csv` 마지막 줄 2026-11-25(11/26 없음), README 실패 목록에 VIX 없음(금투협 07·08 만).
- **U-1127-3 (자정 넘어 돈 확정 실행의 수집 폴더가 다음 날 날짜로 붙음)**
  - 원인: `run_pipeline.py` 와 `dashboard_collect.py` 의 폴더 이름이 장 날짜가 아니라 달력 날짜였습니다.
  - 한 일: 커밋 891db39(11/27 09:51)로 이미 고쳐져 있어 다시 고치지 않고 확인과 기록만 했습니다.
  - 확인: 두 파일의 계산이 같은 이름을 냄 — (11/27 05:21 · 1840) → `dashboard_20261126_1840`, (11/26 20:27 · 1840) → `dashboard_20261126_1840`, (11/27 08:40 · 0831) → `dashboard_20261127_0831`, (11/27 06:00 · 1840) → `dashboard_20261127_1840`. 정시 실행 폴더 `dashboard_20261127_1540`(15:51 수집) · `_1840`(22:24 수집)이 장 날짜와 같음. 자정을 넘긴 확정 실행은 그 뒤 없어 실제 사례는 확인 불가입니다.
- **U-1128-1 (점검 숫자가 GitHub 실행 목록 1,000개 한도에 잘림)**
  - 원인: `ops/audit.py` 가 기간 전체를 한 번에 받았는데, GitHub 는 `created` 조건이 있으면 최대 1,000개만 돌려줍니다. 7일 창 앞부분이 빠지고 28일 점검은 약 7일치만 봤습니다.
  - 한 일: `ops/audit.py` 만 고쳤습니다(커밋 d556f90). 확인용으로 `ops/trigger.txt` 를 7 → 28 로 두 번 push 해 `ops-audit` 를 불렀습니다(KRX 무관).
  - 확인: 가짜 실행 목록 시험(7일 1,604개 → 전에는 1,000개, 고친 뒤 1,604개 · 하루 1,500개는 반으로 나눠 모두 받음 · 하루 5,000개는 errors 에 적힘 · 구간 사이 겹침·빈틈 없음) 통과. 실제 실행: 7일(46208323697) runs 1,091 · errors 없음 · runs_first 11/22 10:34(since 09:50 뒤 44분). 28일(46208452825) runs 1,717 · errors 없음 · runs_first 11/01 18:14 — 저장소 전체 실행 수 1,718(점검 직후 Pages 빌드 1번 더)과 맞아 28일 창에 빠진 실행이 없습니다.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `ops/audit.py` 실행 목록 받기 | `created=>=<since>` 로 한 번에 받음 — 1,000개에서 잘림 | `fetch_runs()`: SINCE~NOW 를 UTC 하루 단위 구간(`created=시작..끝`)으로 나눠 받아 id 로 겹침 없이 합침. 구간이 1,000개면 반으로 나눠 다시 받고, 그래도 1,000개면 errors 에 "실행 목록 한도(1000) — <구간> 일부 빠짐" |
| `ops/audit.py` summary | runs 등 | `runs_first`(받은 실행 중 가장 이른 created, KST) 한 칸 추가 — 다른 칸 이름·계산 그대로 |
| `docs/ops/data/audit_7d.json` | runs 1,000(11/29 07:18) | runs 1,091 · runs_first 11/22 10:34(11/29 09:50) |
| `docs/ops/data/audit_28d.json` | 없음 | 새로 생김 — runs 1,717 · runs_first 11/01 18:14(11/29 09:52) |
| `ops/trigger.txt` 첫 줄 | 7 | 28(확인 순서대로 7 → 28. 매일 07:17 예약 점검은 이 파일과 상관없이 7일) |
| `dashboard_collect.py` · `run_pipeline.py` | f9541c2 · 891db39 로 이미 고쳐짐 | 수정 없음(확인만) |
| `ops-audit.yml` · 예약 · `watchdog.py` · KRX 수집 | 그대로 | 수정 없음. `dashboard-update` 는 돌리지 않음(KRX 로그인 없음) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(웹판 '운영 점검'은 자료 파일을 읽을 뿐, 화면 코드는 안 바꿈) |
| `ops/upgrade_queue.json` U-1127-1 · U-1127-3 · U-1128-1 | open | done(result · updated · by 만 고침) |
| 수리 요청 `upgrade:U-1127-1` · `upgrade:U-1127-3` · `upgrade:U-1128-1` | 열림(6건 중 3건) | 닫힘 — 대기열 push 뒤 `ops-sync` 가 스스로 뺌(커밋 fb78533, 09:55). 남은 열림 3건: `upgrade:U-1128-2` · `upgrade:U-1128-3` · `upgrade:U-1129-2`. `state/repair_request.json` 은 직접 고치지 않음 |

- **보고**: `alerts/repair.txt` push 뒤 `watchdog`(46208712454, notify)가 카카오톡 4통을 보냄(발송 200 · result_code 0).
- **남은 일**: U-1128-2(ai-board 가 취소된 실행 뒤에도 계산) · U-1128-3(감시에 선물·옵션 원자료 멈춤 추가) · U-1129-2(점검 최신성에서 주말 빼기)는 한 회차 3건 한도로 다음 회차에 합니다.
- **보기만 한 것(요청 밖, 고치지 않음)**: 11/27 09:51 회차가 고친 뒤 기록·보고 없이 멈춰(그 뒤 회차들은 사용량 한도로 실패 — U-1129-1) 이 기록에 11/27 회차가 없습니다. 이번 기록이 그 두 커밋의 확인을 겸합니다.

## 2026-11-26 09:55 KST · stale:uswalls · 미국 옵션 아침 추정 멈춤

- **문제**: 감시가 11/26 08:46 에 "미국 옵션 아침 추정(웹판 11절) 멈춤(마지막 갱신 11/25 13:40, 19시간 전)" 을 열었습니다.
- **원인**: `us-walls` 의 06:47 KST 예약(`47 21 * * 1-5`)을 GitHub 가 09:48 까지 시작하지 않았습니다(3시간 넘게 지연, 실행 목록에 11/26 예약 실행이 없음). 어제(6시간 51분 지연)와 같은 GitHub 예약 지연이고, 코드·비밀값 고장이 아닙니다. 실패한 실행이 없어 감시의 자동 재시도 대상도 아니었습니다.
- **한 일**: `us-walls` 를 손으로 한 번 실행했습니다(45731416898, test=false · wait=false). 계산 가능 시간대(뉴욕 장 마감 뒤~자정 전 = 한국 06:20~14:00) 안이었습니다.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `us-walls`·`uswalls/` 코드 | 그대로 | 수정 없음(고장난 코드가 없음) |
| `uswalls/latest.json` | 11/25 13:40 계산분(11/24 장) | 11/26 09:49 계산분(11/25 장, status ok · 오류 없음) — 손으로 돌린 실행이 저장 |
| 07:40 카카오톡(아침 추정 글) | 안 나감 | 09:50 에 나감(SPY·QQQ·정확도 3통) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음(웹판 11절은 `uswalls/latest.json` 을 바로 읽음) |
| 수리 요청 `stale:uswalls` | 열림 | 닫힘 — `watchdog` 을 손으로 한 번 실행(45731754995)해 감시가 스스로 지움 |

- **확인 결과**: 실행 45731416898 의 calc·notify 두 작업 모두 성공. `uswalls/latest.json` 은 at_kst 2026-11-26 09:49 · status ok · SPY·QQQ 모두 2026-11-25 장이고, `data/hist.csv` 와 스냅숏에 11/25 장이 한 줄씩 더해졌습니다. 감시 09:52 실행 뒤 `state/repair_request.json` 의 open 이 빈 목록이고 '감시 해결' 한 통이 나갔습니다.
- **남은 일(사용자 결정 필요, 고치지 않음)**: GitHub 예약 지연이 이틀째입니다. 이대로면 화~토 아침마다 07:40 카톡이 늦고 `stale:uswalls` 가 다시 열립니다. 고르실 수 있는 길은 어제와 같습니다 — ① `us-walls`·`watchdog` 을 정해진 시각에 `workflow_dispatch` 로 깨우기 ② 감시의 아침 판정 시각(08:40) 늦추기. 둘 다 구조·기준 변경이라 손대지 않았습니다.
- **알아 두실 것**: 밀린 06:47 예약 실행이 뒤늦게 시작할 수 있습니다. 오늘 14:00 전에 오면 같은 장을 다시 계산해(기록은 겹치지 않음) 같은 카톡이 한 번 더 나갑니다. 14:00 뒤에 오면 "계산 시간대 아님"으로 실패해 실패 카톡이 나가고, 감시가 다시 돌려도(최대 2번) 내일 06:20 전에는 같은 이유로 실패하므로 `run:uswalls` 수리 요청이 열릴 수 있습니다. 이 경우 저장 단계는 건너뛰므로 `latest.json` 은 오늘 09:49 계산분 그대로입니다. 미국은 11/26 이 추수감사절 휴장이라 내일(11/27) 아침 글은 "새 미국 장 거래 없음"이 정상입니다.

## 2026-11-25 21:00 KST · stale:kospi · stale:uswalls · 코스피 대시보드 웹판 멈춤 · 미국 옵션 아침 추정 멈춤

- **문제**: 감시가 11/25 13:33 에 두 건을 열었습니다. "코스피 대시보드 웹판 멈춤(마지막 갱신 11/24 20:26, 17시간 전)" · "미국 옵션 아침 추정(웹판 11절) 멈춤(마지막 갱신 11/24 15:49, 22시간 전)".
- **원인 1 — 웹판(`stale:kospi`)**: 아침 갱신이 한 번 만들어졌는데 저장에서 잃었고, 그 뒤를 받칠 예약 실행은 GitHub 가 6시간 늦게 돌렸습니다.
  - 08:23 실행 45509503264(`workflow_dispatch`, 아침 확정 1차)는 수집·계산·웹판 만들기까지 끝냈지만 「결과 저장」에서 실패했습니다. 바로 앞에서 돈 늦은 예약 실행 45506892785(전날 22:23 예약인 '확정 3차'가 08:05 시작)이 08:23 에 `out/overnight.csv` 에 11/24 줄을 올렸는데, 08:23 실행은 줄 서 있다가 **실행을 부른 순간의 커밋(bce01b5, 08:02)** 에서 시작해 같은 줄을 또 붙였습니다. `git pull --rebase` 가 충돌했고 `|| true` 로 넘어가 `git push` 가 "가지 위가 아님"으로 끝났습니다. 아침 카톡 단계도 건너뛰었습니다.
  - 07:39 실행 45502788284(전날 21:23 예약인 '확정 2차')는 받은 뒤 push 하기 전에 AI 경고판이 먼저 올려 거절당했습니다(한 번만 시도하는 구조).
  - 아침 예약 08:23·09:23·10:23 은 14:27·17:55·18:55 에 시작했습니다. 그래서 감시 기준(거래일 11:30 까지 오늘 갱신)을 넘겼고, 14:52 에 늦은 예약(아침 확정 1차)이 웹판을 갱신했습니다.
- **원인 2 — 미국 옵션 아침 추정(`stale:uswalls`)**: `us-walls` 06:47 예약이 13:38 에 시작했습니다(6시간 51분 지연). 실행 45548120486 은 성공했고 13:40 에 `uswalls/latest.json`(status ok, 오류 없음)을 올렸습니다. 감시 13:33 보다 7분 늦었을 뿐이고 코드 고장이 아닙니다.
- **요청이 저녁까지 열려 있던 이유**: 감시(매시 37분 예약)도 13:33 뒤로 예약 실행이 한 번도 없었습니다.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| `.github/workflows/update.yml` 받기(checkout) | `actions/checkout@v4` — 실행을 부른 순간의 커밋에서 시작 | `with: ref: ${{ github.ref }}` — 작업이 시작하는 순간의 가지 끝에서 시작(줄 서 있는 동안 앞 실행이 올린 것을 받고 시작) |
| `.github/workflows/update.yml` 결과 저장 | `git pull --rebase -q \|\| true` 뒤 `git push` 한 번 | 4번까지 다시 시도(5·10·15초 쉼): `git pull --rebase`, 충돌로 멈추면 rebase 를 되돌리고 `git push`. 4번 다 안 되면 전처럼 실패로 끝남 |
| `us-walls`·`uswalls/` 코드 | 그대로 | 수정 없음(고장난 코드가 없음) |
| 화면(웹판 `docs/` · claude.ai 대시보드) | 그대로 | 수정 없음 |
| 수리 요청 `stale:kospi` · `stale:uswalls` | 열림 | 닫힘 — `watchdog` 을 손으로 한 번 실행(45609311376)해 감시가 스스로 지움 |

- **확인 결과**: 고친 뒤 `dashboard-update` 를 한 번 실행했습니다(45608408845, 확정 구분, KRX 로그인 1회). 모든 단계 성공, 20:55 에 "자동 갱신 2026-11-25 20:55 1840 1차" 가 올라왔고 `docs/meta.json` 은 built_at 2026-11-25 20:55 · missing 없음, 자료 점검은 정상 14건입니다. 카톡은 다시 나가지 않았습니다(이미 보낸 구분). 저장 단계는 임시 저장소에서 충돌·뒤처짐·변경 없음·안 올린 변경 네 경우를 시험했습니다. 감시 20:58 실행 뒤 `state/repair_request.json` 의 open 이 빈 목록이고 '감시 해결' 두 통이 나갔습니다.
- **남은 일(사용자 결정 필요, 고치지 않음)**: GitHub 예약 지연은 그대로입니다(오늘 6~8시간). `us-walls` 와 `watchdog` 은 예약으로만 돌아서, 지연이 이어지면 화~토 아침마다 `stale:uswalls` 가 다시 열리고 07:40 카톡도 늦습니다. 고르실 수 있는 길은 ① `us-walls`·`watchdog` 도 정해진 시각에 `workflow_dispatch` 로 깨우기 ② 감시의 아침 판정 시각(08:40) 늦추기 — 둘 다 구조·기준 변경이라 손대지 않았습니다.
- **보기만 한 것(요청 밖, 고치지 않음)**: 20:23 확정 실행 45603927664 의 카카오톡 단계가 `kauth.kakao.com` 연결 시간 초과(30초)로 실패했습니다. `state/kakao_sent.json` 에는 `2026-11-25_1840` 이 보낸 것으로 적혀 있어 11/25 확정 카톡은 다시 나가지 않습니다. 20:59 감시 알림 단계는 정상으로 끝났습니다.

## 2026-11-24 09:55 KST · stale:fo · 선물옵션 대시보드 자료 멈춤

- **문제**: 감시가 11/23 22:36 에 "선물옵션 대시보드 자료 멈춤(마지막 갱신 11/22 20:10, 26시간 전)" 을 열었습니다.
- **원인**: GitHub 예약 실행이 늦게 돌았습니다. 코드·비밀값 고장이 아닙니다.
  - `fo-dashboard` 의 월요일 19:17 KST 예약(`17 10 * * 1-5`)이 11/24 07:05 KST 에야 시작했습니다(11시간 48분 지연). 실행 45276239592 는 krx·build 작업 둘 다 성공했고 07:29 에 자료를 올렸습니다.
  - 같은 때 다른 예약도 늦었습니다: `usk` 19:27 분 → 다음 날 07:06 시작, `dashboard-update` 15:43 분 → 다음 날 03:45 시작, `watchdog`(매시 37분)은 11/23 12:17 에 만든 뒤 예약 실행이 22:36 한 번뿐입니다.
  - 감시 규칙은 평일 21:30 까지 그날 19:00 이후 갱신이 없으면 멈춤으로 봅니다. 예약이 밤사이 밀려 이 조건에 걸렸습니다.

| 항목 | 수정 전 | 수정 후 |
|---|---|---|
| 코드·워크플로 | 그대로 | 수정 없음(고장난 코드가 없음) |
| 웹판 자료 `docs/fo/data` | 11/22 20:10 게시분(한국 11/20 까지) | 11/24 07:29 게시분(한국·미국 11/23 까지) — 늦게 도착한 예약 실행이 스스로 갱신 |
| 수리 요청 `stale:fo` | 열림 | 닫힘 — `watchdog` 을 손으로 한 번 실행(실행 45300261632)해 감시가 스스로 지움 |

- **확인 결과**: `docs/fo/data/tables.json` meta 가 built 2026-11-24 07:29 KST · kr_asof 2026-11-23 · us_asof 2026-11-23 입니다. `fo/data/status.json` 4개 출처 모두 ok, 「확인하지 못한 값」 목록은 비어 있습니다. 감시 09:49 실행 뒤 `state/repair_request.json` 의 open 이 빈 목록입니다. KRX 로그인이 들어가는 `fo-dashboard` 는 다시 돌리지 않았습니다(이미 성공).
- **남은 일(사용자 결정 필요, 고치지 않음)**: 예약 지연이 이어지면 평일 밤마다 같은 경고가 다시 열릴 수 있습니다. 고르실 수 있는 길은 ① 예약을 GitHub 밖에서 깨우기(정해진 시각에 `workflow_dispatch` 호출) ② 감시의 멈춤 판정 시각을 늦추기 — 둘 다 구조·기준 변경이라 손대지 않았습니다.

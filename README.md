# stockpat-data — 종목 패턴 자료 가지 (2026-12-09~)

main 을 무겁게 하지 않으려고 따로 둔 자료 가지. 코드는 main 의 `stockpat/`, 웹판은 `docs/stockpat/`.

- `s/코드.csv` — 종목 하나의 1년치 일별 자료(날짜별 한 줄). 칸: 시가·고가·저가·종가(수정주가)·등락률·거래량·거래대금(원) ·
  투자자 12구분 순매수 `n_*`·매수+매도 `g_*`(백만원: 개인 prsn · 외국인 frgn_reg · 기타외국인 frgn_nreg · 금융투자 scrt · 투신 ivtr · 사모 pe · 은행 bank · 보험 insu ·
  기타금융 mrbn · 연기금 fund · 기타법인 etc_corp · 기타단체 etc_orgt) · 공매도 `s_qty`(주)·`s_val`(원)·`s_rt`(거래량 비중 %) ·
  대차 `l_new`·`l_rdmp`·`l_bal`(주)·`l_amt`(백만원) · 신용(매매일 기준) `c_bal`(주)·`c_rate`(잔고율 %)·`c_amt`(한국투자 단위 그대로)·`c_new`·`c_rdmp`·`st_bal`(대주 잔고 주) ·
  프로그램 `p_net`(주)·`p_netv`·`p_buyv`·`p_selv`(원). 받지 못한 칸은 비움(추정으로 채우지 않음).
- `universe.json` — 대상 종목(직접 추가 → 거래대금 상위 500 → 명단 → 태양·그림자) · `state.json` — 출처별 처음·마지막 날짜
- `ledger/` — 저녁에 얼린 확정 예측(덧붙이기만 함 — 지난 줄은 고치지 않음)과 채점 · `rt/` — 장중 실시간 추정 기록

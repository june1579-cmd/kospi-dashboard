수집 2026-11-30 15:56 KST · 기간 2026-11-08~2026-11-30 · 오늘 줄 포함(투자자별 잠정)
성공: ['15_지수_대조(네이버·다음 실시간 종가)', '01_코스피_일별시세', '04_코스피200_일별', '03_코스피_투자자별_순매수_거래대금', '04_ETF시세_122630_KODEX 레버리지', '06_ETF투자자별_122630_KODEX 레버리지', '05_ETF상세_122630_KODEX 레버리지', '09_야간선물_일별', '09b_야간선물_공개', '10_VKOSPI_일별', '10b_VKOSPI_KRX화면', '13_VIX_일별(뉴욕 기준 2026-11-27까지 확정분, 출처 3곳)', '14_유가_일별']
실패: [('07_금투협_증시자금추이', 'ConnectTimeout(MaxRetryError("HTTPSConnectionPool(host=\'freesis.kofia.or.kr\', port=443): Max retries exceeded with url: /meta/getMetaDataList.do (Caused by ConnectTimeoutError(<HTTPSConnection(host=\'freesis.kofia.or.kr\', port=443) at 0x773e0d1289b0>, \'Connection to freesis.kofia.or.kr timed out. (connect timeout=30)\'))"))'), ('08_금투협_신용공여잔고추이', 'ConnectTimeout(MaxRetryError("HTTPSConnectionPool(host=\'freesis.kofia.or.kr\', port=443): Max retries exceeded with url: /meta/getMetaDataList.do (Caused by ConnectTimeoutError(<HTTPSConnection(host=\'freesis.kofia.or.kr\', port=443) at 0x773e0d129190>, \'Connection to freesis.kofia.or.kr timed out. (connect timeout=30)\'))"))')]
주의: []
참고: [('13_VIX FRED', 'ReadTimeout(ReadTimeoutError("HTTPSConnectionPool(host=\'fred.stlouisfed.org\', po')]
오늘 날짜 줄은 18:30 이후 실행분만 확정치로 포함(그 전 실행은 어제까지). 15:40 실행은 KRX 화면이 마감 값으로 바뀐 것을 실시간 출처와 대조해 확인한 뒤에만 오늘 줄을 넣는다.
09 야간선물 = KRX 화면 개별종목 시세 추이(시장구분 야간) + 09b 차트로그 이력(대조·예비). 10 VKOSPI = KRX Open API(다음 날 아침) + 10b KRX 화면(당일 16:10 이후). 13 VIX = 뉴욕 기준 끝난 날만, 출처 여러 곳 대조.
07·08 금투협 파일 열 이름(TMPV2…)은 화면 열 순서와 같다: 07 = 예탁금·파생예수금·RP·미수금·반대매매·비중, 08 = 신용융자 전체·유가·코스닥, 대주 전체·유가·코스닥, 청약자금대출, 담보융자.

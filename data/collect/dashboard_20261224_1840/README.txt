수집 2026-12-24 21:24 KST · 기간 2026-12-02~2026-12-24
성공: ['15_지수_대조(네이버·다음 실시간 종가)', '09_야간선물_일별', '09b_야간선물_공개', '07_금투협_증시자금추이', '08_금투협_신용공여잔고추이', '13_VIX_일별(뉴욕 기준 2026-12-23까지 확정분, 출처 3곳)', '14_유가_일별', '16_환율금리_야후(예비, 뉴욕 기준 2026-12-23까지)']
실패: [('pykrx', "JSONDecodeError('Expecting value: line 1 column 1 (char 0)') — pip install pykrx 했는지, KRX 접속이 되는지 확인"), ('05_ETF상세_122630_KODEX 레버리지', "JSONDecodeError('Expecting value: line 1 column 1 (char 0)') — 실패하면 KRX 정보데이터시스템 > 증권상품 > ETF > 개별종목 시세 추이에서 KODEX 레버리지(상장좌수 열이 있는 화면)"), ('10_VKOSPI_일별', "JSONDecodeError('Expecting value: line 1 column 1 (char 0)')"), ('10b_VKOSPI_KRX화면', "JSONDecodeError('Expecting value: line 1 column 1 (char 0)')")]
주의: []
참고: [('09_야간선물_일별', '한국투자 API 야간 16일 (A01612 야간 7일·주간 8일(0 MCA00000 정상처리 되었습니다.); A01703 야간 18일·주간 18일(0 MCA00000 정상처리 되었습니다.), 호출 4번)'), ('13_VIX FRED', 'ReadTimeout(ReadTimeoutError("HTTPSConnectionPool(host=\'fred.stlouisfed.org\', po'), ('13_VIX_일별', 'VIX 출처 간 차이 0.05 초과(최근 5개 날짜보다 오래된 날 — 참고): 2026-11-30 CBOE 21.85 / Yahoo 21.96 / 네이버 21.96; 2026-12-01 CBOE 19.08 / Yahoo 19.26 / 네이버 19.26; 2026-12-02 CBOE 18.21 / Yahoo 18.38 / 네이버 18.38')]
오늘 날짜 줄은 18:30 이후 실행분만 확정치로 포함(그 전 실행은 어제까지). 15:40 실행은 KRX 화면이 마감 값으로 바뀐 것을 실시간 출처와 대조해 확인한 뒤에만 오늘 줄을 넣는다.
09 야간선물 = 한국투자증권 Open API 야간 일봉(실패한 날만 KRX 화면 시장구분 야간) + 09b 차트로그 이력(대조·예비). 10 VKOSPI = KRX Open API(다음 날 아침) + 10b KRX 화면(당일 16:10 이후). 13 VIX = 뉴욕 기준 끝난 날만, 출처 여러 곳 대조.
07·08 금투협 파일 열 이름(TMPV2…)은 화면 열 순서와 같다: 07 = 예탁금·파생예수금·RP·미수금·반대매매·비중, 08 = 신용융자 전체·유가·코스닥, 대주 전체·유가·코스닥, 청약자금대출, 담보융자.

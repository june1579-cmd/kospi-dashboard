# -*- coding: utf-8 -*-
# 본 저장소 after_market.py 에서 수집에 쓰는 것만 뽑음(nxt_session, nxt_post) — ops/private/bundle.py 가 만듦. 여기서 고치지 않는다.
import time, datetime as dt
import requests
KST = dt.timezone(dt.timedelta(hours=9))
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36'
def log(m): print(f'[{dt.datetime.now(KST):%H:%M:%S}] 애프터마켓 {m}', flush=True)
NXT = 'https://www.nextrade.co.kr'
def nxt_session():
    s = requests.Session(); s.headers.update({'User-Agent': UA, 'Accept-Language': 'ko-KR,ko;q=0.9', 'X-Requested-With': 'XMLHttpRequest', 'Referer': NXT + '/menu/transactionStatusMain/menuList.do'})
    s.get(NXT + '/main.do', timeout=30); return s
def nxt_post(s, ep, data, tries=3):
    for i in range(tries):
        try: return s.post(NXT + ep, data=data, timeout=120).json()
        except Exception as e: log(f'재시도 {ep}: {e}'); time.sleep(3)
    return None

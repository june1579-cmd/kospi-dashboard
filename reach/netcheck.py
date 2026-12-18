# 한국투자 Open API 연결 확인(2026-12-18 업그레이드 요청 U-1218-2).
# 12/18 오전 intraday-flow 작업의 러너가 openapi.koreainvestment.com:9443 에 4시간 내내 연결하지 못해(호출 856번 모두 연결 시간 초과)
# 08:10·08:50·09:10·10:00판 시세가 비었다. 같은 시각 다른 작업(stockpat-rt)의 러너는 정상 — 러너 한 대의 연결 문제였다.
# 작업 시작 때 TCP 연결만 몇 번 시험한다(한국투자 API 호출·토큰·키 없음 → 호출 한도와 무관). 되면 0, 끝내 안 되면 1 로 끝난다.
#   python reach/netcheck.py [--tries 4] [--host openapi.koreainvestment.com] [--port 9443]
import argparse, socket, sys, time


def check(host, port, tries, timeout=10.0, pause=8.0):
    last = ""
    for i in range(1, tries + 1):
        t0 = time.time()
        try:
            with socket.create_connection((host, port), timeout=timeout):
                print(f"한국투자 연결 확인: {host}:{port} 연결됨({i}번째, {time.time() - t0:.1f}초)", flush=True)
                return True, ""
        except Exception as e:
            last = type(e).__name__
            print(f"한국투자 연결 확인: {host}:{port} 연결 안 됨({i}/{tries}번째, {last}, {time.time() - t0:.1f}초)", flush=True)
        if i < tries: time.sleep(pause)
    return False, last


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--host", default="openapi.koreainvestment.com"); ap.add_argument("--port", type=int, default=9443)
    ap.add_argument("--tries", type=int, default=4); a = ap.parse_args()
    ok, _ = check(a.host, a.port, a.tries)
    sys.exit(0 if ok else 1)

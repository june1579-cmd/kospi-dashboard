# 한국투자 Open API 연결 확인(2026-12-18 업그레이드 요청 U-1218-2).
# 12/18 오전 intraday-flow 작업의 러너가 openapi.koreainvestment.com:9443 에 4시간 내내 연결하지 못해(호출 856번 모두 연결 시간 초과)
# 08:10·08:50·09:10·10:00판 시세가 비었다. 같은 시각 다른 작업(stockpat-rt)의 러너는 정상 — 러너 한 대의 연결 문제였다.
# 작업 시작 때 TCP 연결만 몇 번 시험한다(한국투자 API 호출·토큰·키 없음 → 호출 한도와 무관). 되면 0, 끝내 안 되면 1 로 끝난다.
#   python reach/netcheck.py [--tries 4] [--host openapi.koreainvestment.com] [--port 9443]
# 2026-12-24 업그레이드 요청 U-1224-6: 못 붙는 까닭을 찾음 — GitHub 가 2026-10-28 부터 리눅스 작업 일부를 AWS 에서도 돌리는데(그 전엔 모두 Azure), 한국투자가 AWS 주소를 받지 않음.
#   12/22 15:55~12/24 12:40 한국투자 쪽 실행 108개의 로그로 가름: Azure 는 확인한 65번 모두 붙음 · AWS 는 25번 가운데 16번 못 붙음(12/22 2/6 · 12/23 3/8 · 12/24 11/11 — 막는 범위가 넓어짐).
#   그래서 AWS 러너에서는 네 번(80초)을 되풀이하지 않고 한 번(4초)만 확인하고 새 러너로 넘기게 한다. Azure·모르는 러너는 전과 같다(네 번).
# 2026-12-25 U-1224-15: Azure 러너에서도 처음으로 못 붙음(12/24 20:45 reach-bars, westus3 — 같은 시각 다른 Azure 러너의 한국투자 조회는 정상이라 그 주소만 막힌 것으로 봄. 12/21 09:00 뒤 Azure 98번 가운데 1번).
#   그 나흘 동안 첫 번째에 안 되고 뒤에 된 적이 한 번도 없어(0번), 시간 초과가 두 번 이어지면 더 기다리지 않고 넘긴다(한 번에 약 67초 → 28초). 시간 초과가 아닌 오류는 전처럼 끝까지 다시 해 본다.
import argparse, socket, sys, time


def cloud():
    """이 러너의 가상 머신을 만든 회사 — 'AWS' · 'Azure' · ''(모름). 기계 이름표만 읽는다(네트워크 없음). 지역은 GitHub 로그의 'Set up job' → Region 줄에 있다."""
    for p in ("/sys/class/dmi/id/sys_vendor", "/sys/class/dmi/id/product_name", "/sys/class/dmi/id/board_vendor"):
        try: s = open(p, encoding="utf-8", errors="replace").read()
        except OSError: continue
        if "Amazon" in s: return "AWS"
        if "Microsoft" in s: return "Azure"
    return ""


def check(host, port, tries, timeout=10.0, pause=8.0):
    last = ""; slow = 0
    for i in range(1, tries + 1):
        t0 = time.time()
        try:
            with socket.create_connection((host, port), timeout=timeout):
                print(f"한국투자 연결 확인: {host}:{port} 연결됨({i}번째, {time.time() - t0:.1f}초)", flush=True)
                return True, ""
        except Exception as e:
            last = type(e).__name__
            print(f"한국투자 연결 확인: {host}:{port} 연결 안 됨({i}/{tries}번째, {last}, {time.time() - t0:.1f}초)", flush=True)
        slow = slow + 1 if last == "TimeoutError" else 0
        if slow >= 2: break                              # 두 번 내리 시간 초과 — 이 러너의 주소를 받지 않는 것
        if i < tries: time.sleep(pause)
    return False, last


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--host", default="openapi.koreainvestment.com"); ap.add_argument("--port", type=int, default=9443)
    ap.add_argument("--tries", type=int, default=4); a = ap.parse_args()
    cl = cloud(); aws = cl == "AWS" and a.host.endswith("koreainvestment.com")
    ok, _ = check(a.host, a.port, 1, timeout=4.0) if aws else check(a.host, a.port, a.tries)
    if not ok: print(f"한국투자에 못 붙은 러너: 클라우드 {cl or '모름'}" + (" — 한국투자가 AWS 주소를 받지 않아 한 번만 확인함(2026-12-24)" if aws else ""), flush=True)
    sys.exit(0 if ok else 1)

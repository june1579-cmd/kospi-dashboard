# 장중 코스피200 선물 투자자별(외국인·개인·기관) 누적 순매수 + 선물·현물 시세를 가능한 짧은 간격(기본 5초)으로 쌓는다(2026-11-26).
# 하루를 오전(08:40~12:10)·오후(12:10~15:50) 두 작업으로 나눈다(GitHub 작업 한 번 최대 6시간).
# 09:06~09:12 은 매일 09:07 KIS 호출 한도 재측정과 겹치지 않게 쉰다. 오전 작업은 09:05:20 에(09:10 전, 09:07 한도 재측정 전) '09:10판 장중 도달 확률'을 계산해 main 에 올린다.
# 2026-12-01: 이 작업 안에서 새 판도 계산한다 — 오전 08:10판·08:50판·10:00판, 오후 13:00판·14:50판·15:40판(reach/intra.py·live.run_fo). 08:10판 때문에 오전 작업은 08:02 에 출발한다.
# 2026-12-01 수집 넓히기: 같은 날짜 파일 옆에 _x(5초: 현물 코스피 투자자별·선물 미결제), _prog(30초: 프로그램 매매), _opt(60초: 옵션 월물·위클리 목·월 각 등가격 ±5 콜·풋)를 쌓는다.
#   간격은 처음 값이고 호출 오류 수(meta.json errors)를 보며 조정한다.
# 2026-12-07 호가 차이 기록(모의투자 연구소 — 비용 가정 '호가 1칸'을 실제 값으로 확인하려는 것): _spread(60초: KODEX 200·레버리지·인버스·인버스2X, 선물 근월물,
#   만기가 가장 가까운 옵션 계열의 등가격 근처 행사가 4개 콜·풋의 매도 1·매수 1 호가와 잔량). 한 번에 조회 13번 안팎, 옵션 시세를 받는 틱과 30초 엇갈리게 받는다.
# 저장: intraday-flow 가지의 flow/YYYY-MM/YYYY-MM-DD.csv (30분마다·끝날 때 커밋). 키 값은 어디에도 남기지 않는다.
import argparse, csv, json, os, subprocess, sys, time
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reach.kis import KIS, front_code, index_now, fut_now, flow_now, FLOW_CANDS, FLOW_KEYS, opt_now, opt_board, program_now, weekly_codes, ask_bid

KST = ZoneInfo("Asia/Seoul")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
now = lambda: datetime.now(KST)


def hm(s):
    h, m = s.split(":"); return now().replace(hour=int(h), minute=int(m), second=0, microsecond=0)


def trading_day(d):
    try: hol = set(json.load(open(os.path.join(ROOT, "pkg/holidays_kr.json"), encoding="utf-8"))["holidays"])
    except Exception: hol = set()
    return d.weekday() < 5 and d.isoformat() not in hol


def git(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True)


def commit(cwd, paths, msg, branch):
    git(cwd, "add", "-A", *paths)
    if git(cwd, "diff", "--cached", "--quiet").returncode == 0: return
    git(cwd, "commit", "-q", "-m", msg)
    for _ in range(4):
        pr = git(cwd, "pull", "-q", "--rebase", "origin", branch)
        if pr.returncode == 0 and git(cwd, "push", "-q", "origin", f"HEAD:{branch}").returncode == 0: return
        if pr.returncode != 0:
            git(cwd, "rebase", "--abort")                                   # 2026-12-01: 실패한 rebase 가 남아 그 뒤 커밋이 모두 막히던 문제
            print("올리기 재시도(받기 실패):", (pr.stderr or pr.stdout)[-160:].strip(), flush=True)
        time.sleep(8)
    print("커밋 올리기 실패:", msg, flush=True)


def union_csv(cwd):
    """같은 날짜 파일에 오전·오후 작업이 이어 쓰므로, 겹쳐 받을 때 CSV 는 두 쪽 줄을 다 남기게 한다(이 작업 사본에만 적용)"""
    try:
        p = os.path.join(cwd, ".git", "info", "attributes"); os.makedirs(os.path.dirname(p), exist_ok=True)
        if "merge=union" not in (open(p).read() if os.path.exists(p) else ""): open(p, "a").write("flow/**/*.csv merge=union\n")
    except Exception as e: print("union 설정 실패", repr(e)[:80], flush=True)


def wait_am(cwd, day, until):
    """오후 작업: 오전 작업의 마지막 커밋('(am)')을 받아 온 뒤에 파일을 연다. 11/27·11/30 은 오후가 오전 마지막 커밋 전에 받아
    같은 파일을 고쳐서 오후 커밋이 모두 실패했다(오후 자료 없음) → 받아 올 때까지(최대 until) 기다린다"""
    while True:
        git(cwd, "pull", "-q", "--rebase", "origin", "intraday-flow")
        lg = git(cwd, "log", "-15", "--format=%s").stdout
        if any(l.startswith(f"장중 선물 수급 {day}") and l.endswith("(am)") for l in lg.splitlines()):
            print("오전 작업 마지막 커밋 받음", flush=True); return True
        if now() >= until: print("오전 작업 마지막 커밋이 아직 없음 — 그대로 시작", flush=True); return False
        time.sleep(10)


class KisDown(BaseException):
    """도는 도중 한국투자 조회가 1분 넘게 모두 연결 오류이고 TCP 연결도 안 될 때만 냄(2026-12-28 업그레이드 요청 U-1226-7 (나), 사용자 승인 12/27).
    수집 코드의 except Exception 에 걸려 묻히지 않게 BaseException 으로 둔다"""


def netguard(k, left_min):
    """k.get 을 감싸 '응답이 하나도 없는 채 60초'를 본다. 보기만 한다 — 호출 수·간격·되풀이는 그대로이고, 응답이 하나라도 오면 처음부터 다시 센다.
    60초를 넘기면 TCP 연결만 두 번 시험하고(reach/netcheck.py — 한국투자 API 호출 아님), 그것도 안 되면 KisDown 을 낸다(조회만 새 러너로 넘김 — intraday-flow.yml).
    TCP 가 되면(한국투자 쪽 일시 문제) 그대로 계속한다. left_min() = 이 작업이 끝날 때까지 남은 분 — 10분 안쪽이면 넘기지 않는다"""
    get0 = k.get; st = {"t0": None, "ne": 0, "last": time.time()}
    def get(path, tr, params, tries=4):
        t = time.time()
        if t - st["last"] > 120: st["t0"] = None                         # 오래 쉰 뒤(09:06~09:12 등)에는 새로 셈
        ne = k.neterr; r = get0(path, tr, params, tries); st["last"] = time.time()
        if not (isinstance(r, dict) and r.get("rt_cd") == "E" and k.neterr > ne): st["t0"] = None; return r
        if st["t0"] is None: st["t0"], st["ne"] = t, ne
        gone, miss = st["last"] - st["t0"], k.neterr - st["ne"]
        if gone > 60 and miss >= 4 and left_min() > 10:
            from reach import netcheck
            print(f"한국투자 조회가 {gone:.0f}초 동안 모두 연결 오류({miss}번) — 연결을 다시 확인", now().strftime("%H:%M:%S"), flush=True)
            if not netcheck.check("openapi.koreainvestment.com", 9443, 2, timeout=10.0, pause=3.0)[0]:
                raise KisDown(f"{gone:.0f}초 동안 조회 {miss}번 모두 연결 오류 · 연결 확인도 실패")
            print("연결은 됨 — 이 러너에서 그대로 계속", flush=True); st["t0"] = None
        return r
    k.get = get


def board_done(key, h, m):
    """오늘 그 판이 이미 제대로 계산돼 있나 — 도는 도중 넘겨받은 실행이 같은 판을 늦은 시각 값으로 다시 계산해 덮어쓰지 않게"""
    try:
        j = json.load(open(os.path.join(ROOT, "docs", "reach", "data", key + ".json"), encoding="utf-8")); t = hm(f"{h}:{m:02d}") - timedelta(minutes=3)
        return j.get("for_date") == t.strftime("%Y-%m-%d") and str(j.get("asof"))[:16] >= t.strftime("%Y-%m-%d %H:%M") and not any("받지 못함" in x for x in j.get("status") or [])
    except Exception: return False


# 이 작업 안에서 정해진 시각에 계산하는 판(2026-12-01): (판, 시, 분). 15:40판은 선물이 15:35 에 단일가로 들어가므로 15:36 에 계산한다.
BOARDS = {"am": [("b0810", 8, 10), ("b0850", 8, 50), ("b1000", 10, 0)], "pm": [("b1300", 13, 0), ("b1450", 14, 50), ("b1540", 15, 36)]}


def note_cause(key, k, c0, e0, scope="이 판 계산 중"):
    """2026-12-18 업그레이드 요청 U-1218-2: 판 상태에 '받지 못함'이 있으면 까닭(한국투자 호출·오류 수, 마지막 오류)을 한 줄 덧붙인다.
    판 파일(docs/reach/data/<판>.json)과 같은 계산의 기록(log/<날짜>_<판>.json)의 status 만 고친다 — 모형·확률 계산은 그대로"""
    try:
        p = os.path.join(ROOT, "docs", "reach", "data", key + ".json"); res = json.load(open(p, encoding="utf-8"))
        st = res.get("status") or []
        if not any("받지 못함" in x for x in st) or any(x.startswith("까닭:") for x in st): return
        dc, de = k.calls - c0, k.errors - e0
        if de > 0:
            why = f"까닭: 한국투자 조회 실패 — {scope} 호출 {dc}번 중 오류 {de}번" + (f"(마지막 오류 {k.last_err.split('(')[0].replace('E ', '').strip()})" if getattr(k, "last_err", "") else "")
            if k.calls and k.errors >= k.calls: why += f" · 작업 시작 뒤 호출 {k.calls}번 모두 실패(러너 연결 문제 의심)"
        else:
            why = f"까닭: 한국투자 호출은 오류 없이 끝났으나 값이 비어 옴({scope} 호출 {dc}번)"
        st.append(why); res["status"] = st
        json.dump(res, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        lp = os.path.join(ROOT, "docs", "reach", "data", "log", f"{res.get('for_date')}_{key}.json")
        if os.path.exists(lp):
            lg = json.load(open(lp, encoding="utf-8"))
            if lg.get("built") == res.get("built"):                     # 같은 계산의 기록일 때만(시험 계산은 기록을 남기지 않음)
                lg["status"] = list(st); json.dump(lg, open(lp, "w", encoding="utf-8"), ensure_ascii=False)
        print(key, "상태에 까닭 덧붙임:", why, flush=True)
    except Exception as e:
        print(key, "까닭 덧붙이기 실패:", repr(e)[:120], flush=True)


def ten_push():
    """「10:00 이후 예측」 칸(2026-12-28 사용자 요청): 10:00 에 막 만든 예측을 웹판 배포(10분쯤 뒤)를 기다리지 않고 중계소로 한 번 알린다(reach/ten.py push).
    뒤에서 따로 보내 수집 반복을 기다리게 하지 않고, 실패해도 그대로 간다. 한국투자 조회·접속은 늘지 않는다"""
    try:
        import threading
        from reach import ten
        threading.Thread(target=ten.push, daemon=True).start()
    except Exception as e: print("10:00 이후 예측 알림을 시작하지 못함:", repr(e)[:100], flush=True)


def run_board(key, k, code, late=None):
    """판 하나 계산해 main 의 docs/reach/data 에 올린다. 실패해도 수집은 계속한다"""
    tn = now(); c0, e0 = k.calls, k.errors
    try:
        git(ROOT, "pull", "-q", "--rebase", "origin", "main")           # 06:50판(pre.json)·학습값을 최신으로
        from reach import intra, live
        asof = tn.strftime("%Y-%m-%d %H:%M")
        if key == "b0810":                                              # 30종목 시세를 빨리 받도록 이때만 호출 간격을 줄인다(토큰은 하나만 쓴다)
            g = k.gap; k.gap = 0.08
            try: res = intra.run_0810(k, asof=asof, late=late)
            finally: k.gap = g
        elif key == "b0850": res = live.run_fo(fut_now(k, code), fut_code=code, asof=asof, late=late, pm=live.pm50_now(tn.strftime("%Y-%m-%d")))   # pm = 예측 그래프 08:50판용(실시간 접속이 받은 값을 읽기만 — 조회 없음, 2026-12-28)
        elif key == "b1540": res = intra.run_1540(index_now(k), fut_now(k, code), fut_code=code, asof=asof, late=late)
        else: res = intra.run_intra(key[1:], index_now(k), fut_now(k, code), fut_code=code, asof=asof, late=late)
        if key == "b1000": ten_push()                                   # 2026-12-28: 10:00 이후 예측을 웹판에 바로 알림(뒤에서 따로)
        note_cause(key, k, c0, e0)                                      # 2026-12-18 U-1218-2
        commit(ROOT, ["docs/reach/data"], f"장중 도달 확률 {res['label']} {tn:%Y-%m-%d %H:%M}", "main")
    except Exception as e:
        print(key, "계산 실패:", repr(e)[:200], flush=True)


def boards_due(part, done, k, code):
    tn = now()
    for key, h, m in BOARDS.get(part, []):
        if key in done: continue
        t = tn.replace(hour=h, minute=m, second=0, microsecond=0)
        if tn < t: continue
        done.add(key); late = (tn - t).total_seconds() / 60
        if late > 12: print(key, f"정해진 시각보다 {late:.0f}분 늦어 건너뜀", flush=True); continue
        run_board(key, k, code, None if late < 2 else f"정해진 시각보다 {late:.0f}분 늦게 계산")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--part", default="auto"); ap.add_argument("--out", default="_flow"); ap.add_argument("--interval", type=float, default=5)
    ap.add_argument("--test-min", type=float, default=3); ap.add_argument("--post-now", action="store_true"); ap.add_argument("--boards", default="")
    ap.add_argument("--moved", type=int, default=0, help="넘겨받은 횟수(intraday-flow.yml 의 moved) — 0 이 아니면 오늘 이미 계산된 판은 다시 하지 않음"); a = ap.parse_args()
    t = now(); part = a.part
    os.environ["REACH_FLOW_DIR"] = os.path.abspath(a.out)               # 장중 판(reach/intra.py)이 오늘 옵션 수집 파일을 읽도록
    if part == "auto": part = "am" if t.hour < 11 or (t.hour == 11 and t.minute < 50) else "pm"
    if part != "test" and not trading_day(t.date()):
        print("휴장일 — 수집 안 함"); return
    k = KIS(gap=0.45)
    if not k.ok(): print("KIS 키 없음"); return
    code, ym = front_code(t.date())
    from reach.kis import second_thursday
    _d = t.date(); _y, _m = _d.year, _d.month
    if _d > second_thursday(_y, _m): _y, _m = (_y + 1, 1) if _m == 12 else (_y, _m + 1)
    oym = f"{_y}{_m:02d}"                                                # 옵션 월물 최근월(매달 둘째 목요일 만기)
    win = {"am": ("08:40", "12:10"), "pm": ("12:10", "15:50"), "test": (t.strftime("%H:%M"), (t + timedelta(minutes=a.test_min)).strftime("%H:%M"))}[part]
    start, end = hm(win[0]), hm(win[1])
    if part == "test": end = t + timedelta(minutes=a.test_min)
    if now() >= end: print("시간 지남 — 할 일 없음", part); return
    if part != "test" and now() < start - timedelta(minutes=45): print("너무 일찍 옴(늦게 온 예약) — 할 일 없음", part, now().strftime("%H:%M")); return
    bdone = set(); down = ""
    if part in ("am", "pm") and os.environ.get("KIS_DEADWATCH_OFF") != "1":
        netguard(k, lambda: (end - now()).total_seconds() / 60)         # 2026-12-28 U-1226-7 (나)
    if a.moved and part in BOARDS:                                      # 넘겨받음: 앞 실행이 오늘 이미 낸 판은 그대로 둠
        git(ROOT, "pull", "-q", "--rebase", "origin", "main")
        bdone |= {key for key, h_, m_ in BOARDS[part] if board_done(key, h_, m_)}
        if bdone: print("넘겨받음 — 오늘 이미 계산된 판은 다시 하지 않음:", ", ".join(sorted(bdone)), flush=True)
    if part == "test":                                                  # 시험: 고른 판을 지금 값으로 바로 계산(상태에 '시험 계산'이라고 적힘)
        for key in [x for x in a.boards.split(",") if x.strip()]: run_board(key.strip(), k, code, f"정해진 시각이 아닌 시험 계산({now():%H:%M} 값)")
    while now() < start - timedelta(seconds=20):
        boards_due(part, bdone, k, code); time.sleep(5)                   # 08:10판은 수집 시작(08:40) 전에 계산
    union_csv(a.out)
    if part == "pm": wait_am(a.out, now().date().isoformat(), start + timedelta(minutes=4))
    # 투자자 동향 코드 고르기: 후보를 모두 불러 보고 기록
    probe = {f"{c1}/{c2}": flow_now(k, c1, c2) for c1, c2 in FLOW_CANDS + [("999", "S001")]}
    for kk, v in probe.items(): print("후보", kk, {x: v.get(x) for x in ("_msg", "_n", "frgn_ntby_qty", "frgn_ntby_tr_pbmn", "prsn_ntby_qty")}, flush=True)
    stock = probe.get("999/S001", {}).get("frgn_ntby_qty")
    cand = [kk for kk, v in probe.items() if kk != "999/S001" and v.get("frgn_ntby_qty") is not None and v.get("frgn_ntby_qty") != stock]
    # 2026-12-01 수정: 장 전(08:40)에 고르면 모든 후보가 0 이라 하나도 못 골라 11/30·12/01 오전 수급이 통째로 빠졌다 → 못 고르면 11/26·27 에 맞았던 K2I/F001 을 쓴다
    flow_code = tuple(cand[0].split("/")) if cand else ("K2I", "F001")
    print("선물 투자자 동향 코드:", flow_code or "못 찾음(시세만 수집)", "· 최근월물", code, flush=True)
    day = now().date().isoformat(); os.makedirs(os.path.join(a.out, "flow", day[:7]), exist_ok=True)
    path = os.path.join(a.out, "flow", day[:7], f"{day}.csv")
    cols = ["ts", "part", "fut_code", "fut", "fut_open", "fut_high", "fut_low", "k200", "k200_open", "k200_high", "k200_low"] + [f"f_{x}" for x in FLOW_KEYS]
    new = not os.path.exists(path)
    fh = open(path, "a", newline="", encoding="utf-8"); w = csv.writer(fh)
    if new: w.writerow(cols)
    def side(name, header):                                             # 2026-12-01 추가 수집 파일(없으면 머리줄부터)
        p = os.path.join(a.out, "flow", day[:7], f"{day}_{name}.csv"); nw = not os.path.exists(p)
        h = open(p, "a", newline="", encoding="utf-8"); ww = csv.writer(h)
        if nw: ww.writerow(header)
        return h, ww
    XK = ["frgn_ntby_qty", "frgn_ntby_tr_pbmn", "orgn_ntby_tr_pbmn", "prsn_ntby_tr_pbmn"]
    fx, wx = side("x", ["ts", "fut_oi", "fut_oi_chg"] + [f"s_{x}" for x in XK])
    PK = ["bsop_hour", "arbt_smtn_seln_tr_pbmn", "arbt_smtn_shnu_tr_pbmn", "arbt_smtn_ntby_tr_pbmn", "nabt_smtn_seln_tr_pbmn", "nabt_smtn_shnu_tr_pbmn", "nabt_smtn_ntby_tr_pbmn", "whol_smtn_ntby_tr_pbmn"]
    fp, wp = side("prog", ["ts"] + PK)
    fo_, wo = side("opt", ["ts", "kind", "code", "cp", "K", "cur", "vol", "oi", "oi_chg", "iv", "exp"])             # oi_chg 칸은 비어 있음. exp = 만기 표기(월물 202612, 위클리 2612W1). 12/01 오전 파일은 이 칸 이름이 delta
    try:
        WK = weekly_codes(); print("옵션 종목", {kk: sum(1 for x in WK if x[0] == kk) for kk in ('om', 'owt', 'owm')}, flush=True)
    except Exception as e:
        WK = []; print("위클리 종목 마스터 실패", repr(e)[:120], flush=True)
    last_prog = last_opt = 0.0; n_err0 = k.errors
    # 2026-12-24 업그레이드 요청 U-1224-4(사용자 승인 (나)): 한 바퀴에 한국투자 호출 10번(재시도 포함)까지만 — 옵션은 바퀴마다 5건, 호가 차이 13건도 대기 줄로 돌려 나눠 받는다.
    #   12/23 30초 넘는 멈춤 71번이 거의 모두 옵션 8건 바퀴(호출 12~14번)·호가 차이 바퀴(19~22번)에서, 한국투자 응답이 느린 때(호출 1건 가운데 2.75초) 났다. 받는 종목·저장 칸·호출 간격은 그대로 —
    #   대신 옵션·호가 차이 한 칸의 새로 고침이 60초 안팎 → 80~90초(느린 때는 더)로 늘어난다. 바퀴를 시작하고 24초가 지나면 그 바퀴의 나눠 받기는 멈추고 5초 기록으로 돌아간다(응답이 3초를 넘어도 30초를 넘지 않게).
    opt_q = []; OPT_SLICE = 5; sp_q = []; LAP_CALLS, LAP_SEC = 10, 24.0
    fs_, ws = side("spread", ["ts", "kind", "code", "cp", "K", "exp", "bid", "ask", "bid_q", "ask_q"]); last_sp = time.time() - 30.0; n_sp = 0
    def _exp_date(kind, ex):                                            # 만기 표기 → 날짜(월물 202612 = 둘째 목요일 · 위클리 2612W1 = 그 달 n 번째 목요일(목)·월요일(월))
        try:
            if kind == "om": y, m_, wd, n_ = int(ex[:4]), int(ex[4:6]), 3, 2
            else: y, m_, wd, n_ = 2000 + int(ex[:2]), int(ex[2:4]), (3 if kind == "owt" else 0), int(ex[5])
            d0 = date(y, m_, 1); d0 += timedelta(days=(wd - d0.weekday()) % 7); return d0 + timedelta(days=7 * (n_ - 1))
        except Exception: return None
    meta_p = os.path.join(a.out, "flow", "meta.json")
    try: meta = json.load(open(meta_p, encoding="utf-8"))
    except Exception: meta = {}
    if a.moved and day + "_" + part in meta: meta[f"{day}_{part}_앞{a.moved}"] = meta[day + "_" + part]      # 넘기기 전 실행의 셈도 남김
    meta[day + "_" + part] = {"flow_code": "/".join(flow_code) if flow_code else None, "fut_code": code, "probe": {kk: {x: v.get(x) for x in ("_msg", "_n", "frgn_ntby_qty")} for kk, v in probe.items()}}
    post_done = not (part == "am" or a.post_now)
    if a.moved and part == "am" and not post_done and (board_done("post", 9, 5) or now() > hm("09:20")): post_done = True; print("넘겨받음 — 09:10판은 이미 있거나 시각이 지나 계산하지 않음", flush=True)
    last_commit = time.time(); n = 0; last_fut = last_idx = None
    # 2026-12-22 업그레이드 요청 U-1222-1: 5초 기록 줄 사이가 30초를 넘으면 까닭을 가릴 숫자를 '느린 바퀴' 한 줄로 남긴다(진단만 — 호출 수·간격·옵션 나누기·저장 칸 그대로).
    # 12/21(옵션 나눠 받기 첫날) 30초 넘는 멈춤 59번 가운데 38번이 14:30~15:45 에 몰렸는데 로그에 바퀴 시간·대기 줄이 없어 까닭을 알 수 없었음.
    lap = {"w": 0.0, "c0": k.calls, "e0": k.errors, "q": 0, "sq": 0, "slow": ("", 0.0), "board": 0.0, "commit": 0.0, "pause": False}; slow_n = 0; slow_max = 0.0
    _get0 = getattr(k, "get", None)
    if _get0 is not None:
        def _get(path, tr, params, tries=4):
            t_ = time.time()
            try: return _get0(path, tr, params, tries)
            finally:
                d_ = time.time() - t_
                if d_ > lap["slow"][1]: lap["slow"] = (tr, d_)
        k.get = _get
    try:
        while now() < end:
            tick = time.time(); tn = now(); cl0 = k.calls
            room = lambda: k.calls - cl0 < LAP_CALLS and time.time() - tick < LAP_SEC            # 이 바퀴에 한 건 더 받아도 되는지(2026-12-24 U-1224-4)
            if tn.replace(hour=9, minute=6, second=0) <= tn < tn.replace(hour=9, minute=12, second=0) and part != "test":
                lap["pause"] = True; time.sleep(5); continue                # KIS 호출 한도 재측정(09:07)과 겹치지 않게
            f = fut_now(k, code); i = index_now(k)
            fl = flow_now(k, *flow_code) if flow_code else {}
            if f.get("ok"): last_fut = f
            if i.get("ok"): last_idx = i
            tw_ = tick                                                      # 2026-12-23 수리(U-1222-1): 줄 시각(ts=tn)과 같은 바퀴 시작 시각으로 잰다 — 받기 뒤 시각으로 재니 12/23 로그 71번 vs csv 65번(±3 밖)
            if lap["w"] and tw_ - lap["w"] > 30:
                slow_n += 1; slow_max = max(slow_max, tw_ - lap["w"])
                print(f"느린 바퀴: {tn:%H:%M:%S} 줄 · 앞 줄 뒤 {tw_ - lap['w']:.0f}초 · 옵션 대기 {lap['q']}건 · 호출 {k.calls - lap['c0']}(오류·한도 {k.errors - lap['e0']}) · 가장 긴 호출 {lap['slow'][0] or '—'} {lap['slow'][1]:.1f}초"
                      f" · 호가 대기 {lap['sq']}건 · 판 계산 {lap['board']:.0f}초 · 커밋 {lap['commit']:.0f}초" + (" · 09:06~09:12 쉼" if lap["pause"] else ""), flush=True)
            lap.update(w=tw_, c0=k.calls, e0=k.errors, slow=("", 0.0), board=0.0, commit=0.0, pause=False)
            w.writerow([tn.strftime("%H:%M:%S"), part, code, f.get("cur"), f.get("open"), f.get("high"), f.get("low"), i.get("cur"), i.get("open"), i.get("high"), i.get("low")] + [fl.get(x) for x in FLOW_KEYS]); n += 1
            try:                                                            # 2026-12-01 추가 수집(실패해도 기본 수집은 계속)
                sp = flow_now(k, "999", "S001")
                wx.writerow([tn.strftime("%H:%M:%S"), f.get("oi"), f.get("oi_chg")] + [sp.get(x) for x in XK])
                if time.time() - last_prog >= 30:
                    pr = program_now(k); wp.writerow([tn.strftime("%H:%M:%S")] + [pr.get(x) for x in PK]); last_prog = time.time()
                # 2026-12-14 대시보드 연구소(lab/20261214-flow-opt-slice): 옵션 66건(월물·위클리 목·월 × 등가격 ±5 × 콜·풋)을 한 바퀴에 몰아 받던 것을
                # 대기 줄에 넣고 바퀴마다 OPT_SLICE 건씩 나눠 받는다. 몰아 받는 바퀴가 18~90초 걸려 그동안 5초 수급 기록이 멈췄다
                # (12/14 _x 의 30초 넘는 멈춤 115번 가운데 111번이 옵션 받는 바퀴에서 시작 — 12/11 50번 중 49번, 12/04 8번 중 8번).
                # 옵션 목록을 새로 만드는 주기(60초)·건수(66)·받는 종목은 그대로 — 한 종목이 다시 받히는 간격만 바퀴 수에 따라 60초 안팎으로 퍼진다.
                # 읽는 쪽 reach/intra.py live_opt 는 종목(code)마다 그 시각 직전 마지막 값을 쓰므로 종목마다 시각이 달라도 그대로 읽힌다.
                if not opt_q and not sp_q and time.time() - last_opt >= 60 and (f.get("cur") or last_fut):
                    last_opt = time.time(); F = f.get("cur") or (last_fut or {}).get("cur")
                    for kind in ("om", "owt", "owm"):                                # 시세판은 먼 행사가 100개만 줘서(12/01 시험) 종목 마스터의 등가격 근처를 하나씩 받는다
                        g = [x for x in WK if x[0] == kind]
                        if not g: continue
                        e0 = min(x[4] for x in g); g = [x for x in g if x[4] == e0]                                # 가장 가까운 만기
                        ks = sorted({x[3] for x in g}, key=lambda v: abs(v - F))[:11]          # 등가격 위아래 5개씩
                        opt_q.extend((kind, sc, cp, K, ex) for kk, sc, cp, K, ex in g if K in ks)
                if opt_q:
                    ts = tn.strftime("%H:%M:%S"); g0 = k.gap; k.gap = 0.12           # 이 몇 건만 빨리 받고 5초 수집으로 돌아가도록 이때만 간격을 줄인다
                    try:
                        for _ in range(min(OPT_SLICE, len(opt_q))):
                            if not room(): break
                            kind, sc, cp, K, ex = opt_q.pop(0)
                            q = opt_now(k, sc); wo.writerow([ts, kind, sc, cp, K, q.get("cur"), q.get("vol"), q.get("oi"), None, q.get("iv"), ex])
                    finally:
                        k.gap = g0
            except Exception as e:
                k.gap = max(k.gap, 0.45)
                if n % 120 == 1: print("추가 수집 오류:", repr(e)[:160], flush=True)
            try:                                                            # 2026-12-07 호가 차이 기록(실패해도 다른 수집은 계속)
                # 2026-12-14 연구소: 호가 차이는 옵션 대기 줄이 빈 바퀴에서만(전엔 '옵션 뒤 25초' — 옵션 바퀴가 25초를 넘기면 같은 바퀴에 13건이 더 붙었음: 12/14 74번)
                # 2026-12-24 U-1224-4: 13건을 한 바퀴에 몰아 받던 것을 대기 줄(sp_q)에 넣고 그 바퀴에 남은 자리만큼씩 나눠 받는다. 줄마다 ts 는 실제로 받은 바퀴의 시각. 옵션 줄과 번갈아(한쪽이 비어야 다른 쪽을 채움)
                sp_on = (9, 0, 30) <= (tn.hour, tn.minute, tn.second) <= (15, 19, 30) or part == "test"
                if sp_q and not sp_on: sp_q = []                                        # 마감 단일가로 넘어가면 남은 줄은 버림(전에도 그 시간에는 받지 않음)
                if time.time() - last_sp >= 60 and not opt_q and not sp_q and sp_on:
                    last_sp = time.time(); F = f.get("cur") or (last_fut or {}).get("cur"); best = None
                    sp_q = [("etf", ec, "", "", "", "J") for ec in ("069500", "122630", "114800", "252670")] + [("fut", code, "", "", "", "F")]
                    for kind in ("om", "owt", "owm"):                           # 만기가 가장 가까운(오늘 포함) 계열 하나
                        for ex in {x[4] for x in WK if x[0] == kind}:
                            ed = _exp_date(kind, ex)
                            if ed and ed >= tn.date() and (best is None or ed < best[0]): best = (ed, kind, ex)
                    if F and best:
                        g = [x for x in WK if x[0] == best[1] and x[4] == best[2]]
                        allk = sorted({x[3] for x in g}, key=lambda v: abs(v - F))
                        k10 = [v for v in allk if abs(v / 10 - round(v / 10)) < 1e-9][:2]    # 2026-12-08: 10 단위 행사가(월물에서 호가가 두꺼운 쪽)도 함께 — 첫날 가까운 4개가 모두 2.5 단위라 얇았음
                        ks = (allk[:2] + [v for v in k10 if v not in allk[:2]])[:4]
                        if len(ks) < 4: ks += [v for v in allk if v not in ks][:4 - len(ks)]
                        sp_q += [(kk, sc, cp, K, ex, "O") for kk, sc, cp, K, ex in g if K in ks]
                    n_sp += 1
                    if n_sp == 1: print("호가 차이 첫 기록:", tn.strftime("%H:%M:%S"), "옵션 계열", best, f"· {len(sp_q)}건을 나눠 받음", flush=True)
                if sp_q:
                    ts = tn.strftime("%H:%M:%S"); g0 = k.gap; k.gap = 0.12
                    try:
                        while sp_q and room():
                            kk, sc, cp, K, ex, mk = sp_q.pop(0)
                            q = ask_bid(k, sc, mk); ws.writerow([ts, kk, sc, cp, K, ex, q.get("bid"), q.get("ask"), q.get("bid_q"), q.get("ask_q")])
                    finally:
                        k.gap = g0
            except Exception as e:
                k.gap = max(k.gap, 0.45)
                if n % 120 == 1: print("호가 차이 기록 오류:", repr(e)[:160], flush=True)
            if n == 1: print("첫 행:", {"fut": f.get("cur"), "fut_open": f.get("open"), "k200": i.get("cur"), "k200_open": i.get("open"), "frgn": fl.get("frgn_ntby_qty"), "fut_msg": f.get("msg"), "idx_msg": i.get("msg"), "fut_fields": f.get("fields", [])[:25]}, flush=True)
            tb_ = time.time()
            if not post_done and (tn >= tn.replace(hour=9, minute=5, second=20) or a.post_now) and n >= 2:   # 09:10 전에 나오도록(09:07 호출 한도 재측정 전)
                fh.flush()
                try:
                    git(ROOT, "pull", "-q", "--rebase", "origin", "main")      # 06:50판(pre.json)·학습값을 최신으로
                    from reach import live
                    live.run_post(idx=last_idx, fut=last_fut, fut_code=code, asof=tn.strftime("%Y-%m-%d %H:%M"))
                    note_cause("post", k, 0, 0, "작업 시작 뒤")                 # 2026-12-18 U-1218-2: 09:10판은 그때까지 받은 값을 쓰므로 작업 전체 수로 적는다
                    commit(ROOT, ["docs/reach/data"], f"장중 도달 확률 09:10판 {tn:%Y-%m-%d %H:%M}", "main")
                except Exception as e:
                    print("09:10판 계산 실패:", repr(e)[:200], flush=True)
                post_done = True
            if any(x[0] not in bdone for x in BOARDS.get(part, [])): fh.flush(); fo_.flush()     # 판 계산이 오늘 수집 파일(옵션·09:30 지수)을 바로 읽도록
            boards_due(part, bdone, k, code)
            lap["board"] += time.time() - tb_; lap["q"] = len(opt_q); lap["sq"] = len(sp_q); tc_ = time.time()
            if time.time() - last_commit > 1800:
                fh.flush(); fx.flush(); fp.flush(); fo_.flush(); fs_.flush()
                meta[day + "_" + part].update(calls_now=k.calls, errors_now=k.errors)
                json.dump(meta, open(meta_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                commit(a.out, ["flow"], f"장중 선물 수급 {tn:%Y-%m-%d %H:%M}", "intraday-flow"); last_commit = time.time()
                # 2026-12-10 연구소(lab/20261210-flow-reopen): 받기(pull --rebase)가 같은 가지의 다른 커밋(12/10 처음 돈 '선물 롤오버 기록' 등)을
                # 넘어 다시 쌓으면 git 이 수집 파일을 새로 써서, 열어 둔 파일이 지워진 옛 파일을 가리킨다 → 그 뒤 줄이 저장되지 않음
                # (12/10 수급·프로그램 11:12~12:10 · 12:40~15:45 빠짐). 커밋할 때마다 다시 연다(머리줄은 파일이 있으면 쓰지 않음, 호출 수 그대로).
                for h_ in (fh, fx, fp, fo_, fs_): h_.close()
                fh = open(path, "a", newline="", encoding="utf-8"); w = csv.writer(fh)
                fx, wx = side("x", ["ts", "fut_oi", "fut_oi_chg"] + [f"s_{x}" for x in XK]); fp, wp = side("prog", ["ts"] + PK)
                fo_, wo = side("opt", ["ts", "kind", "code", "cp", "K", "cur", "vol", "oi", "oi_chg", "iv", "exp"])
                fs_, ws = side("spread", ["ts", "kind", "code", "cp", "K", "exp", "bid", "ask", "bid_q", "ask_q"])
            lap["commit"] += time.time() - tc_
            time.sleep(max(0.0, a.interval - (time.time() - tick)))
    except KisDown as e:                                                # 2026-12-28 U-1226-7 (나): 받은 데까지 저장하고 끝 코드 3 → 워크플로가 조회만 새 러너로 넘김(실시간 접속 reach/rt.py 는 이 러너에서 계속)
        down = str(e); print("조회를 새 러너로 넘김 —", down, now().strftime("%H:%M:%S"), flush=True)
    fh.close(); fx.close(); fp.close(); fo_.close(); fs_.close()
    meta[day + "_" + part].update(rows=n, calls=k.calls, errors=k.errors, **({"handed": f"{now():%H:%M:%S} {down}"} if down else {}), sides="x 5초·prog 30초·opt 약 80초·spread 약 80초(한 바퀴 호출 10번까지 — 2026-12-24)", spread_rows=n_sp)
    json.dump(meta, open(meta_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"끝: {n}행 · 호출 {k.calls} · 오류 {k.errors} · 30초 넘는 멈춤 {slow_n}번 · 가장 긴 {slow_max:.0f}초", flush=True)
    if part != "test": commit(a.out, ["flow"], f"장중 선물 수급 {now():%Y-%m-%d %H:%M} ({'넘김' if down else part})", "intraday-flow")      # '(am)' 은 오후 작업이 기다리는 오전 마지막 표시라 넘길 때는 쓰지 않음
    return 3 if down else None


if __name__ == "__main__":
    try: rc_ = main()
    except KisDown as e: print("조회를 새 러너로 넘김(5초 기록을 시작하기 전) —", e, now().strftime("%H:%M:%S"), flush=True); rc_ = 3
    sys.exit(rc_ or 0)

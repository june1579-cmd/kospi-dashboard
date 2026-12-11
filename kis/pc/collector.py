# -*- coding: utf-8 -*-
"""
한국투자증권(KIS) 과거 1분봉 수집기 — 사용자 PC(C:\\Users\\Stan\\Desktop\\stocks)에서 돈다.

받는 것 (가장 오래된 날짜부터)
  1) 코스피200 선물 최근월물 주간(08:45~15:45)·야간(18:00~06:00). 만기 14일 전부터는 다음 월물도.
  2) 주식·ETF 전 종목 KRX 1분봉(09:00~20:00) + NXT 거래 종목은 통합 1분봉(08:00~20:00).
저장: data/ 아래 Parquet. 진행 기록: state/progress.db (받은 종목·날짜는 다시 받지 않음).
안전장치: 이어 받기, 자동 재시도, 속도 자동 조절(거절되면 낮춤), 09:05~09:15 휴식(매일 한도 측정과 겹치지 않게),
          토큰 파일 재사용, 하나만 실행(잠금 파일), state/STOP 파일이 있으면 멈춤.
알림: GitHub 워크플로(pc-notify)를 불러 카카오톡으로 — 시작·매일 06:50 진행·30분 이상 끊김·오류 반복·완료.

사용: python collector.py            (수집)
      python collector.py --check    (설정·연결 점검만)
      python collector.py --selftest (짧은 시험: 선물 2일 + 주식 3종목 1일, 저장은 selftest/ 에)
"""
import argparse, collections, io, json, logging, logging.handlers, os, random, sqlite3, subprocess, sys, threading, time, zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent
DATA, STATE, LOGS = BASE / "data", BASE / "state", BASE / "logs"
for p in (DATA, STATE, LOGS):
    p.mkdir(exist_ok=True)

REAL = "https://openapi.koreainvestment.com:9443"
Q = "/uapi/domestic-stock/v1/quotations/"
FQ = "/uapi/domestic-futureoption/v1/quotations/"
REPO = "june1579-cmd/kospi-dashboard"
TASK_NAME = "KIS_Minute_Collector"
WORKERS = 24                           # 초당 18건 × 응답 약 0.7초 + 재호출 여유 → 24개 (2026-12-03, 예전 16)
PAUSE = ("090500", "091500")          # 매일 한도 측정(09:07) 동안 쉼
# 2026-12-09 업그레이드 요청 U-1208-8(①안, 사용자 승인): 평일 07:50~20:10(GitHub 실시간 수집기 넷이 같은 키로 도는 시간)에는 초당 2건 이하로 묶는다.
#   이 PC 수집기가 초당 12~18건을 쓰면 같은 키 한도(공지 초당 18건)를 거의 다 써서 실시간 수집기들이 호출의 3~5% 를 거절당했다(12/07·12/08 오후).
#   밤·주말에는 지금처럼 스스로 속도를 올린다. 묶인 동안에는 Limiter.cap() 이 2 를 돌려줘 올리기도 2 에서 멈추고, 20:10 뒤에도 천천히 올린다.
DAY_CAP, DAY_WIN = 2.0, ("0750", "2010")
# 2026-12-10 사용자 지시("더 빠르게 진행해 최대한 속도로"): 평일 낮 초당 2건 상한을 끈다(DAY_CAP_ON = False).
#   장중(08:35~15:55)은 예전처럼 상한 − GitHub 몫(reserve), 그 밖은 상한(초당 18건)까지 거절 비율을 보며 스스로 올리고 내린다.
#   대가: 낮 동안 GitHub 실시간 수집기 넷이 호출의 3~5% 를 거절당할 수 있음(12/07·12/08 측정). 되돌리려면 True 로.
DAY_CAP_ON = False


def day_capped(t=None):
    if not DAY_CAP_ON: return False
    t = t or datetime.now()
    return t.weekday() < 5 and DAY_WIN[0] <= t.strftime("%H%M") < DAY_WIN[1]

# 코스피200 선물 월물 코드와 만기일(둘째 목요일). 25년 12월물까지 옛 코드, 26년 3월물부터 새 코드.
CONTRACTS = [("101W12", date(2025, 12, 11)), ("A01603", date(2026, 3, 12)), ("A01606", date(2026, 6, 11)),
             ("A01609", date(2026, 9, 10)), ("A01612", date(2026, 12, 10)), ("A01703", date(2027, 3, 11)),
             ("A01706", date(2027, 6, 10)), ("A01709", date(2027, 9, 9)), ("A01712", date(2027, 12, 9))]

log = logging.getLogger("kis")

# 멈춤·새 코드 감지 (2026-11-27): state/STOP 이 있거나, collector.py 가 바뀌면(새 버전으로 교체) 하던 일을 정리하고 끝낸다.
# 새 버전 교체 때는 끝나자마자 새 코드로 곧바로 다시 시작한다(예약 작업 10분도 예비로 남음).
_CODE_F = Path(__file__).resolve()
try: _CODE_MT = _CODE_F.stat().st_mtime
except Exception: _CODE_MT = 0
_chk = {"t": 0.0, "reload": False}


def code_changed():
    if not _chk["reload"] and time.time() - _chk["t"] > 30:
        _chk["t"] = time.time()
        try:
            if _CODE_F.stat().st_mtime != _CODE_MT:
                _chk["reload"] = True; log.info("collector.py 새 버전 감지 — 정리하고 새 코드로 다시 시작")
        except Exception: pass
    return _chk["reload"]


def stop_requested():
    return (STATE / "STOP").exists() or code_changed()


def setup_logging(console=True):
    log.setLevel(logging.INFO)
    fh = logging.handlers.RotatingFileHandler(LOGS / "collector.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(fh)
    if console:
        sh = logging.StreamHandler(sys.stdout); sh.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        log.addHandler(sh)


def load_env():
    env = dict(os.environ)
    for f in (BASE / "settings.txt", BASE / ".env"):          # 설정 파일: settings.txt (또는 .env)
        if not f.exists(): continue
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1); v = v.strip().strip('"').strip("'")
                if v: env[k.strip()] = v
    return env


# ───────────────────────── 알림 (GitHub → 카카오톡) ─────────────────────────
class Notifier:
    def __init__(self, token):
        self.token = token

    def send(self, kind, message):
        message = message[:190]
        log.info("알림[%s] %s", kind, message.replace("\n", " / "))
        if not self.token:
            return False
        for i in range(3):
            try:
                r = requests.post(f"https://api.github.com/repos/{REPO}/actions/workflows/pc-notify.yml/dispatches",
                                  headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json"},
                                  json={"ref": "main", "inputs": {"kind": kind, "message": message}}, timeout=20)
                if r.status_code in (200, 204):
                    return True
                log.warning("알림 실패 %s %s", r.status_code, r.text[:200])
                if r.status_code in (401, 403, 404):
                    return False
            except Exception as e:
                log.warning("알림 오류 %r", e)
            time.sleep(10 * (i + 1))
        return False


# ───────────────────────── 금투협(FreeSIS) 읽기 ─────────────────────────
# 2026-12-01 사용자 지시(U-1130-2 "PC 수집기에서 금투협 읽기"): GitHub 서버(해외·클라우드 IP)는 11/27부터 금투협 접속이 막혀,
# 한국 가정 IP 인 이 PC 가 대신 읽어 GitHub(kofia-pc 워크플로)로 보낸다. 분봉 수집과 따로 도는 스레드라 실패해도 수집에 영향 없음.
# 07:00~21:00 사이 30분마다 최근 20일치 증시자금추이·신용공여 잔고를 읽고, 내용이 바뀌었을 때만 보낸다(하루 몇 번).
KOFIA_BASE = "https://freesis.kofia.or.kr"
KOFIA_OBJ = {"07": "STATSCU0100000060BO", "08": "STATSCU0100000070BO"}   # 07 증시자금추이 / 08 신용공여 잔고추이
KOFIA_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"


def kofia_fetch(days=20):
    warm = KOFIA_BASE + "/stat/FreeSIS.do?parentDivId=MSIS10000000000000&serviceId=STATSCU0100000060"
    s = requests.Session(); s.headers.update({"User-Agent": KOFIA_UA, "Referer": warm})
    s.get(warm, timeout=30)                          # 세션 쿠키 없이는 HTML 오류가 온다
    e = date.today(); b = e - timedelta(days=days); out = {}
    for k, obj in KOFIA_OBJ.items():
        body = {"dmSearch": {"tmpV40": "1000000", "tmpV41": "1", "tmpV1": "D", "tmpV45": b.strftime("%Y%m%d"), "tmpV46": e.strftime("%Y%m%d"), "OBJ_NM": obj}}
        r = s.post(KOFIA_BASE + "/meta/getMetaDataList.do", json=body, timeout=30)
        js = r.json()
        if "ds1" not in js: raise ValueError("예상 밖 응답 " + str(js)[:80])
        out[k] = js["ds1"]; time.sleep(2)
    return out


def kofia_loop(token):
    import base64, gzip, hashlib
    f = STATE / "kofia.json"
    while True:
        try:
            st = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
            now = datetime.now()
            if token and 7 <= now.hour < 21:
                rows = kofia_fetch()
                last = {k: max((str(x.get("TMPV1", "")) for x in v), default="") for k, v in rows.items()}
                h = hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
                st.update(checked=now.strftime("%Y-%m-%d %H:%M"), last=last)
                if h != st.get("sent_hash") and all(rows.values()):
                    pay = base64.b64encode(gzip.compress(json.dumps({"fetched_at": now.strftime("%Y-%m-%d %H:%M"), "rows": rows}, ensure_ascii=False).encode())).decode()
                    r = requests.post(f"https://api.github.com/repos/{REPO}/actions/workflows/kofia-pc.yml/dispatches",
                                      headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                                      json={"ref": "main", "inputs": {"payload": pay}}, timeout=30)
                    if r.status_code in (200, 204):
                        st.update(sent_hash=h, sent=now.strftime("%Y-%m-%d %H:%M"), sent_last=last); log.info("금투협 보냄 — 마지막 기준일 %s", last)
                    else:
                        log.warning("금투협 보내기 실패 %s %s", r.status_code, r.text[:150])
                f.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as e:
            log.warning("금투협 읽기 오류 %r", e)
        time.sleep(1800)


# ───────────────────────── 속도 조절 ─────────────────────────
class Limiter:
    """초당 rate 건으로 흘려보냄 (2026-12-03 고침: 거절 대응 방식 변경).
       - 한국투자 공지(2026.04.20 기준): 실전 1계좌(앱키)당 초당 18건. "서버 내 분산 정책에 따라 일부 유량이
         통과되지 않는 경우 즉시 재호출" — 한도 안쪽에서도 거절이 가끔 섞여 나온다. 같은 앱 키를 쓰는 GitHub 작업과
         한도를 나눠 쓴다.
       - 거절(EGW00201) 1건으로는 속도를 낮추지 않는다. 거절된 요청은 곧바로(0.1~0.3초 뒤) 다시 부른다.
       - 최근 1분 거절 비율이 기준 이상(호출 20건 이상일 때)이면 20% 낮춤(최저 0.5건, 1분에 한 번까지).
       - 마지막으로 바꾼 뒤 5분이 지났고 그동안 거절 비율이 기준 미만이면 20% 올림.
         최근 1시간에 낮춘 횟수가 많을수록 다시 올리기까지 더 기다림(5분→10분→20분…최대 60분).
       - 기준(2026-12-03 2판): 장 밖은 '올림 8% 미만 / 낮춤 15% 이상'(거절이 조금 늘어도 받는 양이 더 많음),
         평일 장중은 GitHub 실시간 작업이 덜 거절되게 '올림 3% 미만 / 낮춤 10% 이상'.
       - 상한 MAX_RPS(기본 18 = 공지 한도). 평일 장중(08:35~15:55)에는 GitHub 장중 수집 몫 RESERVE_RPS(기본 6)를
         비워 둠 → 장중 상한 12건(예전과 같음).
       - 2026-12-09(U-1208-8 ①안): 평일 07:50~20:10(GitHub 실시간 수집기 넷이 같은 키로 도는 시간)에는 상한 초당 2건.
         그동안은 올리지도 않고, 20:10 뒤에는 2건에서 5분마다 20%씩 천천히 올린다. 밤·주말은 위와 같다."""
    WIN = 60            # 낮출지 볼 때: 최근 몇 초
    CUT_RATIO = 0.10    # 이 비율 이상 거절이면 낮춤
    CUT_MIN = 20        # 그 창에 호출이 이만큼은 있어야 판단
    UP_STEP = 300       # 올릴 때: 마지막으로 바꾼 뒤 최소 몇 초
    UP_RATIO = 0.03     # 그동안 거절 비율이 이보다 낮아야 올림(장중)
    UP_MIN = 50
    OFF_UP, OFF_CUT = 0.08, 0.15     # 장 밖 기준

    def __init__(self, start=2.0, ceiling=18.0, reserve=6.0):
        self.lock = threading.Lock()
        self.f = STATE / "speed.json"
        saved = {}
        try: saved = json.loads(self.f.read_text(encoding="utf-8"))
        except Exception: pass
        self.rate = float(saved.get("rate", start))
        self.ceiling, self.reserve = ceiling, reserve
        self.next_t = time.time()
        self.last_change = time.time()
        self.day = date.today().isoformat()
        same = saved.get("day") == self.day
        self.over_today = saved.get("over_today", 0) if same else 0
        self.calls_today = saved.get("calls_today", 0) if same else 0
        self.over_total = saved.get("over_total", 0)
        self.calls = 0
        self.win = collections.deque()           # (시각, 거절이면 1) — 최근 WIN초만
        self.wn = self.wk = 0                    # 최근 WIN초 호출·거절 수
        self.sn = self.sk = 0                    # 마지막으로 속도를 바꾼 뒤 호출·거절 수
        self.cuts = []                           # 최근 1시간 낮춘 시각
        self.history = saved.get("history", [])[-50:]
        bf = STATE / "boost.txt"                 # 2026-12-01: 손으로 속도를 바로 올릴 때 — 숫자 하나를 적어 두면 시작할 때 한 번 적용하고 지움
        try:
            if bf.exists():
                v = float(bf.read_text(encoding="utf-8").strip() or 0)
                bf.unlink()
                if v > 0:
                    self.rate = v
                    self.history.append(f"{datetime.now():%m-%d %H:%M} 손으로 올림 → {v:.1f}")
        except Exception: pass
        self.rate = min(self.rate, self.cap())

    @staticmethod
    def market():
        n = datetime.now()
        return n.weekday() < 5 and "0835" <= n.strftime("%H%M") < "1555"

    def cap(self):
        if day_capped():                         # 2026-12-09 U-1208-8: 평일 07:50~20:10 은 초당 2건 이하(올리기도 2 에서 멈춤)
            return min(self.ceiling, DAY_CAP)
        return max(0.5, self.ceiling - self.reserve) if self.market() else self.ceiling

    def th(self):
        """(올림 기준, 낮춤 기준) 거절 비율"""
        return (self.UP_RATIO, self.CUT_RATIO) if self.market() else (self.OFF_UP, self.OFF_CUT)

    def today_ratio(self):
        return self.over_today / self.calls_today if self.calls_today else 0.0

    def _save(self):
        try:
            self.f.write_text(json.dumps({"rate": round(self.rate, 2), "day": self.day, "over_today": self.over_today,
                                          "calls_today": self.calls_today, "over_total": self.over_total,
                                          "cap": self.cap(), "history": self.history[-50:]}, ensure_ascii=False),
                              encoding="utf-8")
        except Exception: pass

    def _note(self, why):
        self.history.append(f"{datetime.now():%m-%d %H:%M} {why} → {self.rate:.1f}")
        log.info("속도 %s → 초당 %.1f건", why, self.rate)
        self._save()

    def _record(self, now, is_over):
        """누적 수만 더하고 빼서 셈 — 호출마다 목록을 훑지 않음(초당 18건에서도 가벼움)."""
        today = date.today().isoformat()
        if today != self.day:
            self.day, self.over_today, self.calls_today = today, 0, 0
        self.calls_today += 1
        self.win.append((now, is_over)); self.wn += 1; self.wk += is_over
        while self.win and now - self.win[0][0] > self.WIN:
            _, o = self.win.popleft(); self.wn -= 1; self.wk -= o
        self.sn += 1; self.sk += is_over
        if self.cuts and now - self.cuts[0] >= 3600:
            self.cuts = [x for x in self.cuts if now - x < 3600]

    def _changed(self, now):
        self.last_change = now; self.sn = self.sk = 0

    def acquire(self):
        while True:                              # 매일 측정 시간에는 쉼
            now = datetime.now().strftime("%H%M%S")
            if PAUSE[0] <= now < PAUSE[1]:
                time.sleep(20); continue
            break
        with self.lock:
            c = self.cap()
            if self.rate > c:                    # 평일 낮(07:50~20:10)이면 초당 2건, 장중이면 GitHub 몫을 비워 둠
                self.rate = c; self._note("평일 낮 상한" if day_capped() else "장중 상한")
            t = max(time.time(), self.next_t)
            self.next_t = t + 1.0 / self.rate
        d = t - time.time()
        if d > 0: time.sleep(d)

    def ok(self):
        with self.lock:
            now = time.time()
            self.calls += 1
            self._record(now, 0)
            c = self.cap()
            wait = min(3600, self.UP_STEP * (2 ** len(self.cuts)))
            since = now - self.last_change
            if since >= wait and self.rate < c and self.sn >= self.UP_MIN and self.sk / self.sn < self.th()[0]:
                pct = 100 * self.sk / self.sn
                self.rate = min(c, self.rate * 1.2); self._changed(now)
                self._note(f"올림(직전 {since / 60:.0f}분 거절 {pct:.1f}%)")
            if self.calls_today % 500 == 0: self._save()

    def over(self):
        with self.lock:
            now = time.time()
            self.over_today += 1; self.over_total += 1
            self._record(now, 1)
            if self.wn >= self.CUT_MIN and self.wk / self.wn >= self.th()[1] and now - self.last_change > self.WIN:
                pct = 100 * self.wk / self.wn
                self.cuts.append(now)
                self.rate = max(0.5, self.rate * 0.8); self._changed(now)
                self.next_t = max(self.next_t, now + 1.0)        # 낮출 때만 1초 숨 고르기
                self._note(f"낮춤(최근 1분 거절 {pct:.0f}%)")


# ───────────────────────── KIS 호출 ─────────────────────────
class KIS:
    def __init__(self, key, secret, limiter, notifier):
        self.key, self.secret, self.lim, self.nt = key, secret, limiter, notifier
        self.s = requests.Session()
        ad = requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=WORKERS + 8)   # 기본 10개면 작업자 수보다 적어 연결을 매번 새로 맺음
        self.s.mount("https://", ad); self.s.mount("http://", ad)
        self.tok_f = STATE / "token.json"
        self.tok, self.tok_exp = None, None
        self.tok_lock = threading.Lock()
        self.down_since = None
        self.down_notified = False
        self.outages = 0
        self.net_lock = threading.Lock()     # 2026-12-09 업그레이드 요청 U-1206-5: 끊김·복구 상태(down_since·down_notified)를 조회 스레드 여럿이 함께 바꾸지 않게

    def token(self, force=False):
        with self.tok_lock:
            if not force and self.tok is None and self.tok_f.exists():
                try:
                    c = json.loads(self.tok_f.read_text(encoding="utf-8"))
                    if c.get("key") == self.key[-6:]:
                        self.tok, self.tok_exp = c["token"], datetime.strptime(c["expired"], "%Y-%m-%d %H:%M:%S")
                except Exception: pass
            if not force and self.tok and self.tok_exp - datetime.now() > timedelta(hours=1):
                return self.tok
            while True:
                try:
                    r = self.s.post(REAL + "/oauth2/tokenP", timeout=20, json={
                        "grant_type": "client_credentials", "appkey": self.key, "appsecret": self.secret}).json()
                except Exception as e:
                    log.warning("토큰 요청 실패 %r — 60초 뒤 다시", e); time.sleep(60); continue
                if "access_token" in r:
                    self.tok = r["access_token"]
                    self.tok_exp = datetime.strptime(r["access_token_token_expired"], "%Y-%m-%d %H:%M:%S")
                    self.tok_f.write_text(json.dumps({"key": self.key[-6:], "token": self.tok,
                                                      "expired": r["access_token_token_expired"]}), encoding="utf-8")
                    log.info("토큰 발급 (만료 %s)", r["access_token_token_expired"])
                    return self.tok
                msg = f"{r.get('error_code', '')} {r.get('error_description', r)}"
                log.warning("토큰 발급 거절: %s — 65초 뒤 다시", msg); time.sleep(65)

    def get(self, path, tr, params):
        """성공하면 응답 dict, 계속 실패하면 None. 인터넷 끊김은 돌아올 때까지 기다린다."""
        backoff = [10, 30, 60, 120, 300]
        bad = quick = 0
        while True:
            if stop_requested():
                return None
            self.lim.acquire()
            try:
                resp = self.s.get(REAL + path, timeout=20, params=params, headers={
                    "content-type": "application/json; charset=utf-8", "authorization": f"Bearer {self.token()}",
                    "appkey": self.key, "appsecret": self.secret, "tr_id": tr, "custtype": "P"})
                r = resp.json()
            except (requests.ConnectionError, requests.exceptions.ChunkedEncodingError, requests.Timeout) as e:
                # 서버가 끊은 연결(10054·RemoteDisconnected 등)은 바로 새 연결로 다시 부름 — 두 번까지. 주소 찾기 실패·연속 실패만 끊김으로 봄
                if quick < 2 and not isinstance(e, requests.Timeout) and "getaddrinfo" not in str(e) and "NameResolution" not in str(e):
                    quick += 1; time.sleep(0.2 + 0.3 * random.random()); continue
                self._down(e, backoff); continue
            except ValueError:                  # JSON 이 아닌 응답(점검 시간 등)
                bad += 1
                if bad >= 6: return None
                time.sleep(10 * bad); continue
            except Exception as e:
                self._down(e, backoff); continue
            self._up(); quick = 0
            code = r.get("msg_cd", "")
            if code == "EGW00201":              # 공지: 분산 정책으로 일부 거절 → 즉시 재호출
                self.lim.over(); time.sleep(0.1 + 0.2 * random.random()); continue
            if code in ("EGW00121", "EGW00123"):
                self.token(force=True); continue
            self.lim.ok()
            return r

    # 2026-12-09 업그레이드 요청 U-1206-5: 조회 스레드(WORKERS 24개)가 연결이 끊기거나 돌아온 순간 함께 들어와 저마다 같은 카톡을 보내던 것
    #   (12/01~12/07 '연결 복구' 한 번에 7~23통) → 상태를 읽고 바꾸는 일은 net_lock 안에서 한 스레드만, 알림 보내기는 잠금 밖에서 한 번만.
    def _down(self, e, backoff):
        msg = None
        with self.net_lock:
            if self.down_since is None:
                self.down_since = time.time(); self.outages += 1
                log.warning("연결 끊김: %r", e)
            mins = (time.time() - self.down_since) / 60
            if mins >= 30 and not self.down_notified:
                self.down_notified = True
                msg = f"[분봉 수집] 인터넷·서버 연결이 {int(mins)}분째 끊겨 있습니다. 돌아오면 자동으로 이어 받습니다."
        if msg: self.nt.send("error", msg)
        n = min(int(mins // 2), len(backoff) - 1)
        time.sleep(backoff[n])

    def _up(self):
        if self.down_since is None: return          # 평소(끊김 없음)에는 잠금 없이 바로 돌아감 — 호출마다 불리므로
        msg = None
        with self.net_lock:
            if self.down_since is not None:          # 잠금을 기다리는 동안 다른 스레드가 이미 복구 처리했으면 아무것도 안 함
                mins = (time.time() - self.down_since) / 60
                log.info("연결 복구 (%.1f분 끊김)", mins)
                if self.down_notified:
                    msg = f"[분봉 수집] 연결 복구 — {int(mins)}분 끊겼다가 다시 받는 중입니다."
                self.down_since, self.down_notified = None, False
        if msg: self.nt.send("info", msg)


def minus1(hhmmss):
    h, m = int(hhmmss[:2]), int(hhmmss[2:4])
    t = h * 60 + m - 1
    return f"{t // 60:02d}{t % 60:02d}00"


# ───────────────────────── 받기 함수 ─────────────────────────
def fetch_stock(kis, code, d, mkt):
    """하루치 1분봉 (mkt: J=KRX 09~20시, UN=통합 08~20시). 실패 None, 거래 없음 []"""
    ds = d.strftime("%Y%m%d"); lo = "090000" if mkt == "J" else "080000"
    hh, rows = "200000", {}
    for _ in range(14):
        r = kis.get(Q + "inquire-time-dailychartprice", "FHKST03010230", {
            "FID_COND_MRKT_DIV_CODE": mkt, "FID_INPUT_ISCD": code, "FID_INPUT_HOUR_1": hh,
            "FID_INPUT_DATE_1": ds, "FID_PW_DATA_INCU_YN": "N", "FID_FAKE_TICK_INCU_YN": ""})
        if r is None or r.get("rt_cd") != "0":
            return None
        allr = [x for x in (r.get("output2") or []) if x.get("stck_cntg_hour")]
        out = [x for x in allr if x.get("stck_bsop_date") == ds]
        if not out: break
        for x in out: rows[x["stck_cntg_hour"]] = x
        first = min(x["stck_cntg_hour"] for x in out)
        if first <= lo or len(out) < len(allr): break
        hh = minus1(first)
    return list(rows.values())


def fetch_fut(kis, code, d, session):
    """선물 하루치. session=day: 08:45~15:45 / night: 그날 18:00 ~ 다음 날 06:00(시각 24~30시로 옴)"""
    ds = d.strftime("%Y%m%d"); rows = {}

    def call(qdate, hh, mkt):
        r = kis.get(FQ + "inquire-time-fuopchartprice", "FHKIF03020200", {
            "FID_COND_MRKT_DIV_CODE": mkt, "FID_INPUT_ISCD": code, "FID_HOUR_CLS_CODE": "60",
            "FID_PW_DATA_INCU_YN": "Y", "FID_FAKE_TICK_INCU_YN": "N",
            "FID_INPUT_DATE_1": qdate, "FID_INPUT_HOUR_1": hh})
        if r is None or r.get("rt_cd") != "0": return None
        return [x for x in (r.get("output2") or []) if x.get("stck_cntg_hour")]

    if session == "day":
        hh = "154500"
        for _ in range(8):
            allr = call(ds, hh, "F")
            if allr is None: return None
            out = [x for x in allr if x.get("stck_bsop_date") == ds]
            if not out: break
            for x in out: rows[x["stck_cntg_hour"]] = x
            first = min(x["stck_cntg_hour"] for x in out)
            if first <= "084500" or len(out) < len(allr): break
            hh = minus1(first)
    else:
        hh = "300000"                                   # 야간: 그날 날짜 + 30:00(다음 날 06:00)부터 18:00 까지 거슬러
        for _ in range(12):
            allr = call(ds, hh, "CM")
            if allr is None: return None
            out = [x for x in allr if x.get("stck_bsop_date") == ds]
            if not out: break
            new = [x for x in out if x["stck_cntg_hour"] not in rows]
            for x in out: rows[x["stck_cntg_hour"]] = x
            first = min(x["stck_cntg_hour"] for x in out)
            if first <= "180000" or len(out) < len(allr) or not new: break
            hh = minus1(first)
    return list(rows.values())


# ───────────────────────── 저장·진행 기록 ─────────────────────────
class Store:
    def __init__(self, root):
        self.root = root
        self.db = sqlite3.connect(STATE / ("progress.db" if root == DATA else "selftest.db"), check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS done(kind TEXT, key TEXT, d TEXT, bars INT, at TEXT, PRIMARY KEY(kind,key,d))")
        self.db.execute("CREATE TABLE IF NOT EXISTS days(d TEXT PRIMARY KEY, kind TEXT, at TEXT)")   # 휴장일 등
        self.db.commit()
        self.lock = threading.Lock()
        self.buf = {}        # (kind, d) -> [(key, rows)]

    def is_done(self, kind, key, d):
        with self.lock:
            return self.db.execute("SELECT 1 FROM done WHERE kind=? AND key=? AND d=?", (kind, key, d)).fetchone() is not None

    def done_keys(self, kind, d):
        with self.lock:
            return {k for (k,) in self.db.execute("SELECT key FROM done WHERE kind=? AND d=?", (kind, d))}

    def day_mark(self, d, kind):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO days VALUES(?,?,?)", (d, kind, datetime.now().isoformat(timespec="seconds")))
            self.db.commit()

    def day_kind(self, d):
        with self.lock:
            r = self.db.execute("SELECT kind FROM days WHERE d=?", (d,)).fetchone()
            return r[0] if r else None

    def add(self, kind, d, key, rows, flush_at=300):
        with self.lock:
            self.buf.setdefault((kind, d), []).append((key, rows))
            n = len(self.buf[(kind, d)])
        if n >= flush_at:
            self.flush(kind, d)

    def flush(self, kind, d):
        import pandas as pd
        with self.lock:
            items = self.buf.pop((kind, d), [])
        if not items: return
        recs = []
        for key, rows in items:
            for x in rows:
                y = dict(x); y["code"] = key; recs.append(y)
        part_dir = self.root / "parts" / kind / d
        part_dir.mkdir(parents=True, exist_ok=True)
        if recs:
            df = pd.DataFrame(recs)
            for c in df.columns:
                if c not in ("code", "stck_bsop_date", "stck_cntg_hour", "session", "trade_date", "dt"):
                    try: df[c] = pd.to_numeric(df[c])
                    except Exception: pass
            tmp = part_dir / f".tmp_{time.time_ns()}.parquet"
            df.to_parquet(tmp, index=False)
            tmp.rename(part_dir / f"part_{time.time_ns()}.parquet")
        at = datetime.now().isoformat(timespec="seconds")
        with self.lock:
            self.db.executemany("INSERT OR REPLACE INTO done VALUES(?,?,?,?,?)",
                                [(kind, key, d, len(rows), at) for key, rows in items])
            self.db.commit()

    def merge(self, kind, d):
        """그날 조각 파일들을 하나로 합침: data/<kind>/<YYYY-MM>/<YYYYMMDD>.parquet"""
        import pandas as pd
        part_dir = self.root / "parts" / kind / d
        dest = self.root / kind / f"{d[:4]}-{d[4:6]}" / f"{d}.parquet"
        parts = sorted(part_dir.glob("part_*.parquet")) if part_dir.exists() else []
        if not parts: return dest if dest.exists() else None
        dfs = [pd.read_parquet(p) for p in parts]
        if dest.exists(): dfs.insert(0, pd.read_parquet(dest))
        df = pd.concat(dfs, ignore_index=True)
        key = [c for c in ("code", "stck_bsop_date", "stck_cntg_hour") if c in df.columns]
        if key: df = df.drop_duplicates(subset=key, keep="last")
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".tmp")
        df.to_parquet(tmp, index=False); os.replace(tmp, dest)
        for p in parts: p.unlink()
        try: part_dir.rmdir()
        except Exception: pass
        return dest

    def counts(self):
        with self.lock:
            return dict(self.db.execute("SELECT kind, COUNT(*) FROM done GROUP BY kind").fetchall())


# ───────────────────────── 종목 목록 ─────────────────────────
KOSPI_SPECS = [2, 1, 4, 4, 4, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 9, 5, 5, 1,
               1, 1, 2, 1, 1, 1, 2, 2, 2, 3, 1, 3, 12, 12, 8, 15, 21, 2, 7, 1, 1, 1, 1, 1, 9, 9, 9, 5, 9, 8, 9, 3, 1, 1, 1]
KOSDAQ_SPECS = [2, 1, 4, 4, 4, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 9, 5, 5, 1, 1, 1, 2, 1, 1,
                1, 2, 2, 2, 3, 1, 3, 12, 12, 8, 15, 21, 2, 7, 1, 1, 1, 1, 9, 9, 9, 5, 9, 8, 9, 3, 1, 1, 1]
KEEP_GROUPS = {"ST", "EF", "RT", "DR", "FS", "IF", "MF", "BC"}   # 주식·ETF·리츠·DR·외국주식·인프라·뮤추얼·수익증권 (ETN·워런트 제외)


def field(row_tail, specs, idx):
    off = sum(specs[:idx]); return row_tail[off:off + specs[idx]].strip()


def load_universe(force=False):
    f = STATE / "universe.json"
    if f.exists() and not force:
        u = json.loads(f.read_text(encoding="utf-8"))
        if (datetime.now() - datetime.fromisoformat(u["at"])).days < 7:
            return u
    stocks, groups = [], {}
    for name, tail, specs, i_list, i_cap in (("kospi", 227, KOSPI_SPECS, 49, 65), ("kosdaq", 221, KOSDAQ_SPECS, 44, 60)):   # 공식 예제의 228/222 는 줄바꿈 포함
        raw = requests.get(f"https://new.real.download.dws.co.kr/common/master/{name}_code.mst.zip", timeout=60).content
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            text = z.read(z.namelist()[0]).decode("cp949", errors="replace")
        for row in text.splitlines():
            if len(row) < tail + 10: continue
            head, t = row[:len(row) - tail], row[-tail:]
            code, nm = head[0:9].strip(), head[21:].strip()
            grp = t[0:2]
            groups[grp] = groups.get(grp, 0) + 1
            if grp not in KEEP_GROUPS: continue
            try: cap = float(field(t, specs, i_cap) or 0)
            except Exception: cap = 0
            stocks.append({"code": code, "name": nm, "market": name, "group": grp,
                           "listed": field(t, specs, i_list), "cap": cap})
    stocks.sort(key=lambda s: -s["cap"])
    u = {"at": datetime.now().isoformat(timespec="seconds"), "stocks": stocks, "groups": groups}
    f.write_text(json.dumps(u, ensure_ascii=False), encoding="utf-8")
    log.info("종목 목록 %d개 (분류별 %s)", len(stocks), groups)
    return u


def nxt_codes(kis, u, ref_day):
    """NXT 거래 종목 찾기: 최근 거래일에 통합 분봉이 나오는 종목 (ETF 제외). 결과는 7일 동안 재사용."""
    f = STATE / "nxt.json"
    if f.exists():
        c = json.loads(f.read_text(encoding="utf-8"))
        if (datetime.now() - datetime.fromisoformat(c["at"])).days < 7 and c.get("total") == len(u["stocks"]):
            return set(c["codes"])
    cand = [s["code"] for s in u["stocks"] if s["group"] != "EF"]
    found, lock = set(), threading.Lock()
    ds = ref_day.strftime("%Y%m%d")
    log.info("NXT 거래 종목 확인 시작 (%d개)", len(cand))

    def chk(code):
        r = kis.get(Q + "inquire-time-dailychartprice", "FHKST03010230", {
            "FID_COND_MRKT_DIV_CODE": "UN", "FID_INPUT_ISCD": code, "FID_INPUT_HOUR_1": "200000",
            "FID_INPUT_DATE_1": ds, "FID_PW_DATA_INCU_YN": "N", "FID_FAKE_TICK_INCU_YN": ""})
        if r and any(x.get("stck_bsop_date") == ds for x in (r.get("output2") or [])):
            with lock: found.add(code)

    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(chk, cand))
    f.write_text(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "total": len(u["stocks"]),
                             "codes": sorted(found)}), encoding="utf-8")
    log.info("NXT 거래 종목 %d개", len(found))
    return found


# ───────────────────────── 날짜 ─────────────────────────
def weekdays(a, b):
    d, out = a, []
    while d <= b:
        if d.weekday() < 5: out.append(d)
        d += timedelta(days=1)
    return out


def earliest_day(kis):
    """삼성전자 KRX 분봉이 나오는 가장 오래된 날 (약 1년 전)"""
    def has(d):
        ds = d.strftime("%Y%m%d")
        r = kis.get(Q + "inquire-time-dailychartprice", "FHKST03010230", {
            "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": "005930", "FID_INPUT_HOUR_1": "153000",
            "FID_INPUT_DATE_1": ds, "FID_PW_DATA_INCU_YN": "N", "FID_FAKE_TICK_INCU_YN": ""})
        return bool(r) and any(x.get("stck_bsop_date") == ds for x in (r.get("output2") or []))
    lo, hi = date.today() - timedelta(days=420), date.today() - timedelta(days=330)
    while (hi - lo).days > 1:
        mid = lo + (hi - lo) / 2
        found = False
        for k in range(4):                       # 휴장일이면 다음 평일로
            dd = mid + timedelta(days=k)
            if dd.weekday() < 5 and has(dd): found = True; break
        if found: hi = mid
        else: lo = mid
    d = hi
    for _ in range(6):                           # 하루씩 앞으로 더 있는지 확인
        p = d - timedelta(days=1)
        while p.weekday() >= 5: p -= timedelta(days=1)
        if has(p): d = p
        else: break
    return d


def front_contracts(d):
    """그날 받을 선물 월물: 최근월물 + 만기 14일 전부터는 다음 월물"""
    for i, (c, exp) in enumerate(CONTRACTS):
        if exp >= d:
            out = [c]
            if (exp - d).days <= 14 and i + 1 < len(CONTRACTS): out.append(CONTRACTS[i + 1][0])
            return out
    return []


def real_dt(trade_date, hhmmss):
    h = int(hhmmss[:2]); base = datetime.strptime(trade_date, "%Y%m%d")
    return (base + timedelta(hours=h, minutes=int(hhmmss[2:4]), seconds=int(hhmmss[4:6]))).isoformat()


# ───────────────────────── 수집 본체 ─────────────────────────
class Collector:
    def __init__(self, env, root=DATA, notify=True):
        self.env = env
        self.nt = Notifier(env.get("GITHUB_TOKEN") if notify else None)
        self.lim = Limiter(start=float(env.get("START_RPS", 2.0)), ceiling=float(env.get("MAX_RPS", 18)),
                           reserve=float(env.get("RESERVE_RPS", 6)))
        self.kis = KIS(env["KIS_REAL_APP_KEY"], env["KIS_REAL_APP_SECRET"], self.lim, self.nt)
        self.st = Store(root)
        self.root = root
        self.fail_streak = 0
        self.fail_notified = False
        self.t0 = time.time()
        self.cur = ""
        self.stat_f = STATE / "status.json"

    def stopped(self):
        return stop_requested()

    # 선물
    def futures_day(self, d):
        ds = d.strftime("%Y%m%d")
        for code in front_contracts(d):
            for sess in ("day", "night"):
                kind = f"futures_{sess}"
                if self.st.is_done(kind, code, ds): continue
                rows = fetch_fut(self.kis, code, d, sess)
                if rows is None:
                    if self.stopped(): return
                    self._fail(); continue
                self._ok()
                for x in rows:
                    x["session"] = sess; x["trade_date"] = ds; x["dt"] = real_dt(ds, x["stck_cntg_hour"])
                self.st.add(kind, ds, code, rows, flush_at=1)
        for sess in ("day", "night"):
            self.st.merge(f"futures_{sess}", ds)

    # 주식
    def stock_day(self, d, u, nxt):
        ds = d.strftime("%Y%m%d")
        if self.st.day_kind(ds) == "holiday": return True
        tasks = []
        for mkt, kind in (("J", "krx"), ("UN", "un")):
            done = self.st.done_keys(kind, ds)
            for s in u["stocks"]:
                if mkt == "UN" and s["code"] not in nxt: continue
                lst = s.get("listed") or ""
                if len(lst) == 8 and lst.isdigit() and lst[:2] in ("19", "20") and lst > ds: continue
                if s["code"] not in done: tasks.append((mkt, kind, s["code"]))
        if not tasks:
            for k in ("krx", "un"): self.st.merge(k, ds)
            return True
        # 첫 작업(삼성전자 KRX)으로 휴장일 확인
        if ("J", "krx", "005930") in tasks:
            first = fetch_stock(self.kis, "005930", d, "J")
            if first is not None and not first and not self.st.done_keys("krx", ds):
                self.st.day_mark(ds, "holiday"); log.info("%s 휴장일", ds); return True
            if first:
                self.st.add("krx", ds, "005930", first); tasks.remove(("J", "krx", "005930"))
        log.info("%s 주식 남은 작업 %d개", ds, len(tasks))
        failed = 0
        with ThreadPoolExecutor(WORKERS) as ex:
            futs = {ex.submit(fetch_stock, self.kis, code, d, mkt): (mkt, kind, code) for mkt, kind, code in tasks}
            for f in as_completed(futs):
                if self.stopped():                 # 멈춤·새 버전: 남은 작업은 버리고(받은 것만 저장) 끝냄
                    failed += 1
                    ex.shutdown(wait=False, cancel_futures=True); break
                mkt, kind, code = futs[f]
                rows = f.result()
                if rows is None:
                    failed += 1; self._fail(); continue
                self._ok()
                self.st.add(kind, ds, code, rows)
                self.cur = f"{ds}"
        for k in ("krx", "un"): self.st.flush(k, ds)
        if failed == 0 and not self.stopped():
            for k in ("krx", "un"): self.st.merge(k, ds)
            return True
        return False

    def _ok(self):
        self.fail_streak = 0

    def _fail(self):
        if self.stopped(): return              # 멈추는 중의 실패는 세지 않음(예전엔 50번마다 10분씩 쉬며 끝나지 않았음)
        self.fail_streak += 1
        if self.fail_streak >= 50 and not self.fail_notified:
            self.fail_notified = True
            self.nt.send("error", "[분봉 수집] 요청 실패가 50번 연속 났습니다. 잠시 쉬었다가 계속합니다. (logs 확인)")
            time.sleep(600)
            self.fail_notified = False; self.fail_streak = 0

    def progress_text(self, days, phase):
        c = self.st.counts()
        stock_tasks = c.get("krx", 0) + c.get("un", 0)
        hol = sum(1 for d in days if self.st.day_kind(d.strftime("%Y%m%d")) == "holiday")
        size = sum(p.stat().st_size for p in self.root.rglob("*.parquet")) / 1e9
        est_total = (len(days) - hol) * (self.n_stocks + self.n_nxt)
        pct = 100 * stock_tasks / est_total if est_total else 0
        remain = max(0, est_total - stock_tasks)
        hrs = remain * 2.6 / max(self.lim.rate, 0.5) / 3600   # 종목-날짜당 평균 약 2.6번 호출로 추정
        return (f"[분봉 수집 {datetime.now():%m/%d %H:%M}] {phase}\n"
                f"주식 {pct:.1f}% ({stock_tasks:,}/{est_total:,}) 지금 {self.cur or '-'}\n"
                f"선물 {c.get('futures_day', 0)}일 · 속도 {self.lim.rate:.1f}건/초 · 오늘 거절 {self.lim.over_today}({100 * self.lim.today_ratio():.1f}%)\n"
                f"용량 {size:.2f}GB · 끊김 {self.kis.outages}회 · 남은 약 {hrs:.0f}시간")

    def write_status(self, text):
        try: self.stat_f.write_text(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "text": text},
                                               ensure_ascii=False), encoding="utf-8")
        except Exception: pass

    def daily_report_loop(self, days_fn, phase_fn):
        f = STATE / "last_report.txt"
        while not self.stopped():
            try:
                now = datetime.now()
                last = f.read_text().strip() if f.exists() else ""
                txt = self.progress_text(days_fn(), phase_fn())
                self.write_status(txt)
                if now.strftime("%H%M") >= "0650" and last != now.strftime("%Y-%m-%d"):
                    if self.nt.send("progress", txt): f.write_text(now.strftime("%Y-%m-%d"))
            except Exception as e:
                log.warning("진행 보고 오류 %r", e)
            time.sleep(60)

    def run(self):
        self.kis.token()
        u = load_universe()
        self.n_stocks = len(u["stocks"])
        start = earliest_day(self.kis)
        log.info("받을 수 있는 가장 오래된 날: %s", start)
        self.n_nxt = len(json.loads((STATE / "nxt.json").read_text())["codes"]) if (STATE / "nxt.json").exists() else 700
        phase = {"v": "선물"}
        days_fn = lambda: weekdays(start, date.today() - timedelta(days=1))
        threading.Thread(target=self.daily_report_loop, args=(days_fn, lambda: phase["v"]), daemon=True).start()
        first_run = not (STATE / "started.txt").exists()
        if first_run:
            (STATE / "started.txt").write_text(datetime.now().isoformat())
            self.nt.send("start", f"[분봉 수집 시작] {start}부터 · 종목 {self.n_stocks:,}개 · 속도 {self.lim.rate:.1f}건/초로 시작")
        else:
            self.nt.send("info", "[분봉 수집] 다시 시작 — 받은 곳 다음부터 이어 받습니다.")

        # 1) 선물 전체 (오래된 날부터)
        for d in days_fn():
            if self.stopped(): return
            self.futures_day(d)
        # 2) 주식: NXT 종목 확인 후 날짜별 전 종목
        phase["v"] = "주식"
        ref = date.today() - timedelta(days=1)
        while ref.weekday() >= 5: ref -= timedelta(days=1)
        nxt = nxt_codes(self.kis, u, ref)
        self.n_nxt = len(nxt)
        while not self.stopped():
            days = days_fn()
            if days and days[0] < start: days = [d for d in days if d >= start]
            pending = False
            for d in days:
                if self.stopped(): return
                self.futures_day(d)                # 새로 생긴 날의 선물도
                if not self.stock_day(d, u, nxt): pending = True
            if not pending: break
            log.info("실패한 작업이 있어 10분 뒤 다시 시도"); time.sleep(600)
        if self.stopped(): return
        txt = self.progress_text(days_fn(), "완료")
        self.write_status(txt)
        self.nt.send("done", "[분봉 수집 완료]\n" + txt.split("\n", 1)[1])
        (STATE / "completed.txt").write_text(datetime.now().isoformat())
        # 2026-12-11: 분봉 수집이 끝나도 금투협 읽기(U-1130-2)는 계속해야 하므로 자동 재시작 등록을 지우지 않는다(전에는 여기서 schtasks 삭제).
        log.info("수집 완료 — 분봉 수집은 끝, 금투협 읽기만 계속(자동 재시작 등록 유지)")


def kofia_only(env):
    """2026-12-11: 분봉 수집 완료 뒤 모드 — 금투협(FreeSIS) 읽기만 돌린다(U-1130-2). KIS 는 부르지 않는다.
    collector.py 가 바뀌면 새 코드로 다시 시작하고, STOP 파일이 있으면 멈춘다."""
    lock = single_instance()
    if lock is None: return 0
    if (STATE / "STOP").exists(): log.info("STOP 파일이 있어 시작하지 않음"); return 0
    keep_awake()
    log.info("분봉 수집 완료 상태 — 금투협 읽기만 계속(07:00~21:00 30분마다)")
    threading.Thread(target=kofia_loop, args=(env.get("GITHUB_TOKEN"),), daemon=True).start()
    while not (STATE / "STOP").exists():
        if code_changed():
            lock.close(); respawn(); return 0
        time.sleep(30)
    return 0


# ───────────────────────── 실행 ─────────────────────────
def single_instance():
    f = open(STATE / "collector.lock", "a+")
    try:
        if os.name == "nt":
            import msvcrt; msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl; fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None
    return f


def keep_awake():
    """수집이 도는 동안 PC가 잠자기로 들어가지 않게 (화면은 꺼져도 됨). 프로세스가 끝나면 저절로 풀린다."""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        except Exception: pass


def respawn():
    """새 버전 감지로 끝났을 때 새 코드로 곧바로 다시 시작 (창 없이)."""
    try:
        exe = sys.executable
        if os.name == "nt":
            w = Path(exe).with_name("pythonw.exe")
            if w.exists(): exe = str(w)
            subprocess.Popen([exe, str(_CODE_F)], cwd=str(BASE), creationflags=0x00000008 | 0x00000200,   # DETACHED | NEW_GROUP
                             close_fds=True)
        else:
            subprocess.Popen([exe, str(_CODE_F)], cwd=str(BASE), start_new_session=True)
        log.info("새 코드로 다시 시작함")
    except Exception as e:
        log.warning("다시 시작 실패 %r — 10분 안에 예약 작업이 시작함", e)


def low_priority():
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL
        except Exception: pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    setup_logging(console=sys.stdout is not None and sys.stdout.isatty() or a.check or a.selftest)
    env = load_env()
    miss = [k for k in ("KIS_REAL_APP_KEY", "KIS_REAL_APP_SECRET") if not env.get(k)]
    if miss:
        print("[오류] settings.txt 에 값이 없습니다:", ", ".join(miss)); return 2
    if (STATE / "completed.txt").exists() and not (a.check or a.selftest):
        return kofia_only(env)                    # 2026-12-11: 분봉 수집이 끝난 뒤에는 금투협 읽기만 계속

    if a.check:
        c = Collector(env)
        c.kis.token()
        r = fetch_stock(c.kis, "005930", date.today() - timedelta(days=1 if date.today().weekday() else 3), "J")
        print(f"[점검] KIS 연결 정상 — 삼성전자 어제 1분봉 {len(r or [])}개")
        ok = c.nt.send("info", "[분봉 수집] PC 설정 점검 완료 — 카카오톡 알림 연결 정상입니다.") if env.get("GITHUB_TOKEN") else False
        print("[점검] 카카오톡 알림:", "정상 (잠시 뒤 카카오톡 확인)" if ok else "GITHUB_TOKEN 없음 또는 실패")
        return 0

    if a.selftest:
        root = BASE / "selftest"; root.mkdir(exist_ok=True)
        c = Collector(env, root=root, notify=False)
        c.kis.token()
        y = date.today() - timedelta(days=1)
        while y.weekday() >= 5: y -= timedelta(days=1)
        old = date(2025, 12, 2)
        t = time.time()
        for d in (old, y):
            c.futures_day(d)
        u = {"stocks": [{"code": "005930", "listed": "19750611"}, {"code": "069500", "listed": "20021014"},
                        {"code": "033170", "listed": ""}]}
        c.stock_day(y, u, {"005930"})
        import pandas as pd
        for p in sorted(root.rglob("*.parquet")):
            df = pd.read_parquet(p)
            extra = ""
            if "dt" in df.columns: extra = f" dt {df['dt'].min()} ~ {df['dt'].max()}"
            print(f"[시험] {p.relative_to(root)}: {len(df)}행, 종목 {sorted(df['code'].unique())}{extra}, 열 {list(df.columns)[:12]}")
        uu = load_universe(force=True)
        import collections
        print("[시험] 종목 목록", len(uu["stocks"]), "분류", uu["groups"])
        print("[시험] 시총 상위 5", [(x["code"], x["name"], x["group"], x["listed"], x["cap"]) for x in uu["stocks"][:5]])
        print("[시험] 상장일 형식 이상", sum(1 for x in uu["stocks"] if not (len(x["listed"]) == 8 and x["listed"].isdigit())))
        print("[시험] 가장 오래된 날", earliest_day(c.kis))
        print(f"[시험] 호출 {c.lim.calls}번, {time.time() - t:.0f}초, 진행기록 {c.st.counts()}")
        return 0

    lock = single_instance()
    if lock is None:
        return 0                                   # 이미 돌고 있음
    low_priority()
    if (STATE / "STOP").exists():
        log.info("STOP 파일이 있어 시작하지 않음"); return 0
    keep_awake()
    log.info("수집기 시작 (2026-12-09 3판: 평일 07:50~20:10 초당 2건 상한·끊김 알림 한 번만 + 12-03 2판: 장 밖 상한 18·작업자 24·연결 풀·끊김 즉시 재시도)")
    c = Collector(env)
    threading.Thread(target=kofia_loop, args=(env.get("GITHUB_TOKEN"),), daemon=True).start()   # 금투협 읽기(2026-12-01)
    try:
        c.run()
    except Exception as e:
        if not _chk["reload"]:
            log.exception("수집기 오류")
            c.nt.send("error", f"[분봉 수집] 오류로 멈춤: {repr(e)[:120]} — 10분 안에 자동으로 다시 시작합니다.")
            return 1
    if _chk["reload"] and not (STATE / "STOP").exists():
        try: c.st.db.close()
        except Exception: pass
        lock.close()                               # 잠금을 풀고 새 코드 시작
        respawn()
    return 0


if __name__ == "__main__":
    sys.exit(main())

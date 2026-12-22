# 한국투자증권(KIS) 실전 키로 시세·투자자 동향을 받는 작은 도구(2026-11-26).
# 키는 GitHub Secrets(KIS_REAL_APP_KEY·KIS_REAL_APP_SECRET)에서만 읽고, 로그·파일에 남기지 않는다.
import os, time, json
from datetime import datetime, date, timedelta
import requests

BASE = "https://openapi.koreainvestment.com:9443"

# 2026-12-05: 토큰 보관함(reach/kis_vault.py) — 06:10 에 한 번 받은 토큰을 모든 작업이 같이 쓴다(한투 토큰 발급 카톡 알림 줄이기).
try:
    from reach import kis_vault as _vault
except Exception:
    try:
        import kis_vault as _vault                # python reach/xxx.py 처럼 reach 폴더가 경로 첫머리일 때
    except Exception:
        _vault = None


class KIS:
    def __init__(self, gap=0.35):
        self.key = os.environ.get("KIS_REAL_APP_KEY"); self.secret = os.environ.get("KIS_REAL_APP_SECRET")
        self.gap = gap; self.tok = None; self.s = requests.Session(); self.calls = 0; self.errors = 0; self._last = 0.0
        self.exp = None; self._bad = None; self.src = ""; self._recheck = 0.0; self.last_err = ""
        # 2026-12-22: 도는 도중 러너가 한국투자에 못 붙게 되는 것을 가리는 표시(12/22 돈의 흐름 07:57 토막 50919912726 — 조회 1,691 가운데 1,690 이 연결 오류·4시간 빈 값).
        # 5분 칸마다 조회 수와 '연결 오류'(응답을 못 받은 것 — 시간 초과·연결 거절) 수를 보고, 조회 10번 이상인 칸의 90% 이상이 연결 오류인 일이 두 칸 이어지면 dead=True(한 번 서면 그대로).
        # 한도 초과(EGW00201)·토큰 만료 같은 '응답은 온' 오류는 세지 않는다(러너를 바꿔도 안 풀리는 것). 여기서는 표시만 세우고 호출·간격·되풀이는 그대로 —
        # 멈출지는 이 표시를 보는 실시간 수집기가 정한다. KIS_DEADWATCH_OFF=1(여러 번 넘겨받은 마지막 실행)이면 표시를 세우지 않는다.
        self.neterr = 0; self.dead = False; self._dw = [0, 0, time.time(), 0]          # 지난 칸 끝의 조회 수 · 연결 오류 수 · 시각 · 이어진 나쁜 칸 수
        self._dw_off = os.environ.get("KIS_DEADWATCH_OFF") == "1"

    def ok(self):
        return bool(self.key and self.secret)

    def token(self):
        """보관함 토큰(만료 5분 넘게 남은 것)을 먼저 쓰고, 못 쓸 때만 한투에서 직접 받는다(대체 발급 — 받은 것은 보관함에 다시 넣음)."""
        if self.tok:
            if self.exp is None or _vault is None: return self.tok
            left = (self.exp - _vault.now()).total_seconds()      # 만료 5분 전부터 1분마다 보관함을 다시 본다(06:10 갱신분으로 갈아타기)
            if left > 300 or (left > 60 and time.time() < self._recheck): return self.tok
        bad, self.tok, why = self._bad, None, "보관함 코드 없음"
        if _vault and self.ok():
            try:
                t, e, why = _vault.get(self.key, self.secret, min_left=60, avoid=bad)
            except Exception as ex:
                t, e, why = None, None, f"보관함 오류 {type(ex).__name__}"
            if t:
                if t != getattr(self, "_shown", None):
                    print(f"KIS 토큰: 보관함 것 사용(만료 {e:%m-%d %H:%M})", flush=True); self._shown = t
                self.tok, self.exp, self._bad, self.src, self._recheck = t, e, None, "보관함", time.time() + 60
                return self.tok
        for _ in range(6):                       # 토큰은 1분에 1번만 발급 — 거절되면 65초 쉬고 다시
            try:
                r = self.s.post(BASE + "/oauth2/tokenP", timeout=20, json={"grant_type": "client_credentials", "appkey": self.key, "appsecret": self.secret}).json()
            except Exception as e:
                r = {"error_description": repr(e)[:80]}
            if r.get("access_token"):
                self.tok, self._bad, self.src = r["access_token"], None, "직접"
                exp = r.get("access_token_token_expired")
                if _vault:
                    self.exp = _vault.parse(exp)
                    print(f"::warning::KIS 토큰 보관함을 못 써서 직접 발급함(카톡 알림 1번) — {why}", flush=True)
                    try:
                        ok, msg = _vault.put(self.key, self.secret, self.tok, exp or "", why, "대체")
                        print("KIS 토큰 보관함:", msg, flush=True)
                    except Exception as ex:
                        print("KIS 토큰 보관함 쓰기 오류:", type(ex).__name__, flush=True)
                return self.tok
            print("토큰 발급 대기:", str(r.get("error_code", "")), str(r.get("error_description", ""))[:60], flush=True); time.sleep(65)
        raise RuntimeError("KIS 토큰 발급 실패")

    def _deadwatch(self):
        t = time.time()
        if self._dw_off or t - self._dw[2] < 300: return
        dc, de = self.calls - self._dw[0], self.neterr - self._dw[1]; self._dw[0], self._dw[1], self._dw[2] = self.calls, self.neterr, t
        if dc >= 10: self._dw[3] = self._dw[3] + 1 if de >= dc * 0.9 else 0
        if self._dw[3] >= 2 and not self.dead:
            self.dead = True; print(f"한국투자 조회가 두 칸(약 10분) 내내 대부분 연결 오류 — 이 러너는 못 붙는 것으로 봄(dead 표시 · 마지막 오류 {self.last_err[:60]})", flush=True)

    def get(self, path, tr, params, tries=4):
        self._deadwatch()
        r = {}
        for _ in range(tries):
            wait = self.gap - (time.time() - self._last)
            if wait > 0: time.sleep(wait)
            self._last = time.time(); self.calls += 1
            try:
                r = self.s.get(BASE + path, timeout=15, params=params, headers={
                    "content-type": "application/json; charset=utf-8", "authorization": f"Bearer {self.token()}",
                    "appkey": self.key, "appsecret": self.secret, "tr_id": tr, "custtype": "P"}).json()
            except Exception as e:
                r = {"rt_cd": "E", "msg1": repr(e)[:80]}; self.neterr += 1
            if r.get("msg_cd") == "EGW00201":    # 초당 한도 초과
                self.errors += 1; time.sleep(1.2); continue
            if r.get("msg_cd") in ("EGW00123", "EGW00121"):   # 토큰 만료·무효 → 보관함 다시 보고, 같은 것이면 새로 발급
                self._bad, self.tok = self.tok, None; time.sleep(1); continue
            if r.get("rt_cd") == "E":
                self.last_err = str(r.get("msg1", ""))[:80]   # 2026-12-18 U-1218-2: 판 상태에 까닭을 남기려고 마지막 오류만 기억(동작은 그대로)
                self.errors += 1; time.sleep(2); continue
            return r
        return r


def num(v):
    try: return float(str(v).replace(",", ""))
    except Exception: return None


def pick(d, *ends):
    """응답 dict 에서 이름이 주어진 꼬리로 끝나는 첫 값(숫자)"""
    if not isinstance(d, dict): return None
    for e in ends:
        for k, v in d.items():
            if k.endswith(e):
                x = num(v)
                if x is not None: return x
    return None


def second_thursday(y, m):
    d = date(y, m, 1); d += timedelta(days=(3 - d.weekday()) % 7); return d + timedelta(days=7)


def front_code(today=None):
    """코스피200 선물 최근월물 코드(A01 + 연도 끝자리 + 월). 분기월(3·6·9·12) 둘째 목요일 만기 다음 날부터 다음 분기물"""
    t = today or date.today(); y, m = t.year, t.month
    q = ((m - 1) // 3 + 1) * 3
    if t > second_thursday(y, q):
        q += 3
        if q > 12: q -= 12; y += 1
    return f"A01{y % 10}{q:02d}", f"{y}{q:02d}"


def index_now(k, iscd="2001"):
    """코스피200(2001) 지수: 현재·시가·고가·저가·전일 종가"""
    r = k.get("/uapi/domestic-stock/v1/quotations/inquire-index-price", "FHPUP02100000", {"FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": iscd})
    o = r.get("output") or {}
    if isinstance(o, list): o = o[0] if o else {}
    cur = pick(o, "nmix_prpr"); chg = pick(o, "nmix_prdy_vrss")
    return {"ok": cur is not None, "cur": cur, "open": pick(o, "nmix_oprc"), "high": pick(o, "nmix_hgpr"), "low": pick(o, "nmix_lwpr"),
            "prev": (cur - chg) if (cur is not None and chg is not None) else None, "msg": f"{r.get('rt_cd')} {r.get('msg1', '')}"[:60]}


def fut_now(k, code):
    r = k.get("/uapi/domestic-futureoption/v1/quotations/inquire-price", "FHMIF10000000", {"FID_COND_MRKT_DIV_CODE": "F", "FID_INPUT_ISCD": code})
    o = r.get("output1") or r.get("output") or {}
    if isinstance(o, list): o = o[0] if o else {}
    cur = pick(o, "futs_prpr", "_prpr")
    return {"ok": cur is not None, "cur": cur, "open": pick(o, "futs_oprc", "_oprc"), "high": pick(o, "futs_hgpr", "_hgpr"), "low": pick(o, "futs_lwpr", "_lwpr"),
            "prev": pick(o, "futs_prdy_clpr", "prdy_clpr"), "oi": pick(o, "hts_otst_stpl_qty"), "oi_chg": pick(o, "otst_stpl_qty_icdc"),
            "msg": f"{r.get('rt_cd')} {r.get('msg1', '')}"[:60], "fields": list(o.keys())[:60]}


def opt_now(k, code):
    """옵션 한 종목 현재가·누적 거래량·미결제(위클리는 시세판이 안 돼 하나씩 받는다)"""
    r = k.get("/uapi/domestic-futureoption/v1/quotations/inquire-price", "FHMIF10000000", {"FID_COND_MRKT_DIV_CODE": "O", "FID_INPUT_ISCD": code})
    o = r.get("output1") or r.get("output") or {}
    if isinstance(o, list): o = o[0] if o else {}
    return {"ok": pick(o, "_prpr") is not None, "cur": pick(o, "optn_prpr", "_prpr"), "vol": pick(o, "acml_vol"), "oi": pick(o, "hts_otst_stpl_qty"), "iv": pick(o, "ints_vltl", "hts_ints_vltl"),
            "msg": f"{r.get('rt_cd')} {r.get('msg1', '')}"[:40]}


def ask_bid(k, code, mkt="J"):
    """매도 1호가·매수 1호가와 그 잔량(2026-12-07, 호가 차이 기록용). mkt: J = 주식·ETF(KRX) · F = 선물 · O = 옵션"""
    if mkt == "J":
        r = k.get("/uapi/domestic-stock/v1/quotations/inquire-asking-price-exp-ccn", "FHKST01010200", {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code}, tries=2)
        o = r.get("output1") or {}
        if isinstance(o, list): o = o[0] if o else {}
        return {"ask": num(o.get("askp1")), "bid": num(o.get("bidp1")), "ask_q": num(o.get("askp_rsqn1")), "bid_q": num(o.get("bidp_rsqn1"))}
    r = k.get("/uapi/domestic-futureoption/v1/quotations/inquire-asking-price", "FHMIF10010000", {"FID_COND_MRKT_DIV_CODE": mkt, "FID_INPUT_ISCD": code}, tries=2)
    o = r.get("output2") or {}
    if isinstance(o, list): o = o[0] if o else {}
    return {"ask": num(o.get("futs_askp1")), "bid": num(o.get("futs_bidp1")), "ask_q": num(o.get("askp_rsqn1")), "bid_q": num(o.get("bidp_rsqn1"))}


def opt_board(k, ym):
    """월물 옵션 시세판(콜·풋 각 100줄): 행사가·현재가·누적 거래량·미결제·델타 등"""
    r = k.get("/uapi/domestic-futureoption/v1/quotations/display-board-callput", "FHPIF05030100", {"FID_COND_MRKT_DIV_CODE": "O", "FID_COND_SCR_DIV_CODE": "20503", "FID_MRKT_CLS_CODE": "CO",
                                                                                          "FID_MTRT_CNT": ym, "FID_MRKT_CLS_CODE1": "PO", "FID_COND_MRKT_CLS_CODE": ""})
    return (r.get("output1") or []), (r.get("output2") or [])


def program_now(k):
    """코스피 프로그램 매매 종합현황(시간) — 가장 최근 시각 한 줄(차익·비차익 매도·매수·순매수 금액)"""
    r = k.get("/uapi/domestic-stock/v1/quotations/comp-program-trade-today", "FHPPG04600101", {"FID_COND_MRKT_DIV_CODE": "J", "FID_MRKT_CLS_CODE": "K", "FID_SCTN_CLS_CODE": "", "FID_INPUT_ISCD": "",
                                                                                                "FID_COND_MRKT_DIV_CODE1": "", "FID_INPUT_HOUR_1": ""})
    o = r.get("output") or r.get("output1") or []
    return (o[0] if isinstance(o, list) and o else (o if isinstance(o, dict) else {}))


def weekly_codes():
    """한국투자 종목 마스터에서 지금 상장된 코스피200 옵션(월물·위클리 목·월): [(종류 om/owt/owm, 단축코드, 콜풋, 행사가, 만기표기)]"""
    import io, zipfile, urllib.request
    raw = urllib.request.urlopen("https://new.real.download.dws.co.kr/common/master/fo_idx_code_mts.mst.zip", timeout=60).read()
    z = zipfile.ZipFile(io.BytesIO(raw)); t = z.read(z.namelist()[0]).decode("cp949"); out = []
    for line in t.splitlines():
        p = line.split("|")
        if len(p) < 6: continue
        nm = p[3].strip()
        if nm.startswith("C ") or nm.startswith("P "): kind = "om"; cp = nm[0]                  # 월물(예 "C 202612   810.0")
        elif nm.startswith("위클리C") or nm.startswith("위클리P") or nm.startswith("위클리M C") or nm.startswith("위클리M P"):
            kind = "owm" if "위클리M" in nm else "owt"; cp = "C" if (" C " in nm or nm.startswith("위클리C")) else "P"
        else: continue
        try: K = float(p[5])
        except Exception: continue
        exp = nm.split()[1] if kind == "om" else (nm.split()[-2] if len(nm.split()) >= 2 else "")
        out.append((kind, p[1].strip(), cp, K, exp))
    return out


def stock_now(k, code, mkt="J"):
    """주식 현재가. mkt: J=KRX, NX=넥스트레이드, UN=통합. base = 기준가(전날 KRX 종가)"""
    r = k.get("/uapi/domestic-stock/v1/quotations/inquire-price", "FHKST01010100", {"FID_COND_MRKT_DIV_CODE": mkt, "FID_INPUT_ISCD": code})
    o = r.get("output") or {}
    if isinstance(o, list): o = o[0] if o else {}
    cur = num(o.get("stck_prpr"))
    return {"ok": bool(cur), "cur": cur, "base": num(o.get("stck_sdpr")), "vol": num(o.get("acml_vol")), "rate": num(o.get("prdy_ctrt")), "msg": f"{r.get('rt_cd')} {r.get('msg1', '')}"[:60]}


def fut_bars_today(k, code, d=None, mkt="F"):
    """선물 1분봉(당일 08:45~): 시가·고가·저가를 분봉에서 직접 계산(예비)"""
    d = d or date.today(); hh = "235959"; seen = {}
    for _ in range(6):
        r = k.get("/uapi/domestic-futureoption/v1/quotations/inquire-time-fuopchartprice", "FHKIF03020200", {
            "FID_COND_MRKT_DIV_CODE": mkt, "FID_INPUT_ISCD": code, "FID_HOUR_CLS_CODE": "60", "FID_PW_DATA_INCU_YN": "Y",
            "FID_FAKE_TICK_INCU_YN": "N", "FID_INPUT_DATE_1": d.strftime("%Y%m%d"), "FID_INPUT_HOUR_1": hh})
        rows = [x for x in (r.get("output2") or []) if x.get("stck_bsop_date") == d.strftime("%Y%m%d")]
        if not rows: break
        new = 0
        for x in rows:
            t = x.get("stck_cntg_hour")
            if t not in seen: seen[t] = x; new += 1
        if not new: break
        t0 = min(x.get("stck_cntg_hour") for x in rows)
        if t0 <= "084500": break
        hh = (datetime.strptime(t0, "%H%M%S") - timedelta(minutes=1)).strftime("%H%M%S")
    if not seen: return {"ok": False}
    bars = [seen[t] for t in sorted(seen)]
    g = lambda x, *e: pick(x, *e)
    return {"ok": True, "open": g(bars[0], "oprc"), "high": max(g(x, "hgpr") for x in bars), "low": min(g(x, "lwpr") for x in bars), "cur": g(bars[-1], "prpr"),
            "from": sorted(seen)[0], "to": sorted(seen)[-1], "n": len(bars)}


# 시장별 투자자 동향(시세) — 코스피200 선물을 가리키는 코드 후보(첫 실행 때 맞는 것을 고른다)
FLOW_CANDS = [("K2I", "F001"), ("K2I", "F"), ("999", "F001"), ("0001", "F001"), ("K2I", "S001")]
FLOW_KEYS = ["frgn_ntby_qty", "frgn_ntby_tr_pbmn", "frgn_shnu_vol", "frgn_seln_vol", "prsn_ntby_qty", "prsn_ntby_tr_pbmn", "orgn_ntby_qty", "orgn_ntby_tr_pbmn",
             "scrt_ntby_qty", "ivtr_ntby_qty", "pe_fund_ntby_vol", "bank_ntby_qty", "insu_ntby_qty", "mrbn_ntby_qty", "fund_ntby_qty", "etc_orgt_ntby_vol", "etc_corp_ntby_vol"]


def flow_now(k, iscd, iscd2):
    r = k.get("/uapi/domestic-stock/v1/quotations/inquire-investor-time-by-market", "FHPTJ04030000", {"FID_INPUT_ISCD": iscd, "FID_INPUT_ISCD_2": iscd2})
    o = r.get("output") or {}
    if isinstance(o, list): o = o[0] if o else {}
    out = {kk: num(o.get(kk)) for kk in FLOW_KEYS if kk in o}
    out["_msg"] = f"{r.get('rt_cd')} {r.get('msg1', '')}"[:60]; out["_n"] = len(o)
    return out

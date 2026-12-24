# -*- coding: utf-8 -*-
"""삼성전자 분석창 — 관심 100칸 실시간(watch/rt.py)이 이미 받는 삼성전자(005930) 통합 호가·체결, 주식선물·코스피200 선물 원문,
투자자별 조회 결과를 함께 쓰게 하는 고리(2026-12-24 사용자 요청 "삼성전자 분석창 제작" — 선택: 삼성전자 전용 · 실시간은 기존 관심 100칸 중계 재사용(새 등록 0건)
· 분·시간대 투자자별은 창구 추정 + 가집계 차분 + 마감 확정치 보정을 전부 겹쳐 표시 · 틱은 전부 보존).

한국투자 호출·웹소켓 등록을 한 건도 늘리지 않는다(lead/hook.py·stockpat/hook.py 와 같은 생각). 하는 일:
  on_ws(tr, r)        웹소켓 글 한 건(parse_ws 가 나눈 r) — 005930 통합 체결(H0UNCNT0·KRX H0STCNT0)·통합 호가, 주식선물(A11…)·코스피200 선물(주간 H0IFCNT0·야간 H0MFCNT0)
                      체결로 오늘 1분봉·매물대(값별 체결)·최근 틱을 모은다. 값은 받은 그대로 더하기만 한다(추정으로 채우지 않음).
  raw(part, code, o)  한국투자 조회 원문 — fg 회원사(외국계 합계 + 매도·매수 상위 5 창구) · pg 종목 프로그램(시간대 표) · es 외국인·기관 가집계 · fn 마감 확정 개인·외국인·기관.
                      ★ 종목 전부를 파일에 적고(바뀐 때만), 005930 은 중계로도 보낸다.
  start(...)/close()  보내는 실(스레드) — 3초마다 중계 ch=samsung 으로
      m1 오늘 1분봉(08:00~20:00: 분, 시·고·저·종, 거래량, 매수 체결·매도 체결, 거래대금, 건수) + 누적 + 호가 10단계 + 마지막 체결
      fx 선물 1분봉(삼성전자 주식선물 월물별·코스피200 선물 주간·야간: 분, 시·고·저·종, 거래량, 미결제, 건수 — 주간·야간 세션을 따로 세어 한 줄 묶음으로, dd·nd = 세션 날짜)
      iv 오늘 투자자별 스냅샷(fg 마지막 회원사 원문 · fgs 외국계 창구 하루치 / pg 마지막 프로그램 표 · pgs 분마다 하루치 / es 가집계 / fn 확정) — 바뀐 때만
      sf 세력 지금 값 — 관심 100칸 입출강도 판(XB)의 005930 장부(5분 세력 매수·매도 힘, 입출강도, 체결강도, 세력 매수 가격 장부)를 읽기만 함
      st 상태(30초) · _t 새 틱(기억 안 함)
  새 토막이 시작되면 중계의 마지막 m1·fx·iv 를 이어받는다(누적 거래량으로 겹치는 틱을 거름).
어느 쪽이든 실패하면 조용히 넘어간다 — 관심 100칸은 영향을 받지 않는다(모든 공개 함수가 예외를 삼키고, 파일·중계는 따로 실에서만 다룸).
기록(--out/inv/inv_날짜_작업.csv): 줄 = part,받은ms,코드,시각(HH:MM:SS),JSON — 저장 단계가 gzip 해 릴리스 rtrec-YYYY-MM 에 올림(삼성전자 분석창 samsung/intraday.py 가 읽음).
표준 라이브러리와 websockets 만 쓴다.
"""
import json, os, re, threading, time, urllib.request
from collections import deque
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
CODE = os.environ.get('SAM_CODE', '005930')
CH = os.environ.get('SAM_CH', 'samsung')
SF_PREFIX = 'A' + os.environ.get('SAM_SF_PROD', '11')          # 삼성전자 주식선물 상품 코드(한국투자 마스터 '11' → A11yMM)
KF_PREFIX = 'A01'                                               # 코스피200 선물
FG_KEYS = re.compile(r'^(seln_mbcr_name\d|shnu_mbcr_name\d|total_seln_qty\d|total_shnu_qty\d|seln_mbcr_glob_yn_\d|shnu_mbcr_glob_yn_\d|seln_mbcr_rlim\d|shnu_mbcr_rlim\d|glob_.*|seln_mbcr_no_\d|shnu_mbcr_no_\d)$')
PG_KEYS = ('bsop_hour', 'whol_smtn_seln_vol', 'whol_smtn_shnu_vol', 'whol_smtn_ntby_qty', 'whol_smtn_seln_tr_pbmn', 'whol_smtn_shnu_tr_pbmn', 'whol_smtn_ntby_tr_pbmn',
           'whol_ntby_vol_icdc', 'whol_ntby_tr_pbmn_icdc', 'stck_prpr', 'prdy_vrss', 'acml_vol')
ES_KEYS = ('bsop_hour_gb', 'frgn_fake_ntby_qty', 'orgn_fake_ntby_qty', 'sum_fake_ntby_qty')
FN_KEYS = ('stck_bsop_date', 'stck_clpr', 'prdy_vrss', 'prsn_ntby_qty', 'frgn_ntby_qty', 'orgn_ntby_qty', 'prsn_ntby_tr_pbmn', 'frgn_ntby_tr_pbmn', 'orgn_ntby_tr_pbmn',
           'prsn_shnu_vol', 'frgn_shnu_vol', 'orgn_shnu_vol', 'prsn_seln_vol', 'frgn_seln_vol', 'orgn_seln_vol')
now = lambda: datetime.now(KST)
UA = {'User-Agent': 'samsung-hook'}                             # 파이썬 기본 이름(Python-urllib)은 중계 앞 클라우드플레어가 403 으로 막는다 — 2026-12-24 12:00·16:00 이어받기가 실패한 까닭(watch/rt.py 도 'watch-rt' 로 부름)


def _f(v):
    try:
        if v is None or v == '': return None
        return float(v)
    except (TypeError, ValueError): return None


def _hms(s):
    try: return int(s[:2]) * 3600 + int(s[2:4]) * 60 + int(s[4:6])
    except (TypeError, ValueError, IndexError): return None


# 거래가 없는 정해진 시간 — 이 사이가 비어 있는 것은 끊김이 아니다(samsung/intraday.py 와 같은 값)
HALTS = ((8 * 3600 + 49 * 60 + 30, 9 * 3600), (15 * 3600 + 19 * 60 + 30, 15 * 3600 + 30 * 60), (15 * 3600 + 30 * 60, 15 * 3600 + 40 * 60))
OPENS = (8 * 3600, 8 * 3600 + 45 * 60, 9 * 3600, 18 * 3600)     # 장이 열리는 시각 — 첫 체결이 이 뒤 60초 안이면 그 앞에 쌓인 양은 시가 동시호가 것


def traded_gap(a, b):
    g = b - a
    for h0, h1 in HALTS: g -= max(0, min(b, h1) - max(a, h0))
    return g


class _Bars:
    """1분봉 묶음 — 분(자정부터) → [시, 고, 저, 종, 거래량, 매수 체결, 매도 체결, 거래대금, 건수(, 미결제)]"""
    def __init__(self, fut=False, sd=None):
        self.b = {}; self.fut = fut; self.cum = None; self.last = None; self.n = 0; self.dirty = False; self.sd = sd     # sd = 이 세션이 시작한 날짜(선물만)
        self.log = []; self.lost = 0.0              # log = 앞 토막 값을 이어받기 전에 들어온 체결(이어받은 뒤 다시 더함) · lost = 60초 넘게 끊긴 구간에서 놓친 양

    def add(self, t, p, q, side=None, cum=None, oi=None, val=None):
        if cum is not None and self.cum is not None and cum <= self.cum: return False       # 이어받은 토막·겹치는 틱 — 누적 거래량으로 거름
        if self.log is not None and len(self.log) < 20000: self.log.append((t, p, q, side, cum, oi, val))
        # 거래량 = 누적 거래량의 차이(2026-12-24): 웹소켓이 놓친 체결도 누적에는 들어 있다. 60초 넘게 끊긴 구간의 양은 어느 분 것인지 몰라 lost 에만 센다
        add = 0.0
        if cum is not None:
            if self.cum is not None and self.last is not None:
                mis = cum - self.cum - q
                if mis > 0:
                    if (t - self.last[0] if self.fut else traded_gap(self.last[0], t)) <= 60: add = mis          # 선물은 낮에 쉬는 시간이 없다
                    else: self.lost += mis
            elif self.cum is None and cum - q > 0:                                                              # 첫 체결 앞에 이미 쌓인 양 — 장이 막 열렸으면 그 분 것, 아니면 받지 못한 구간
                if any(0 <= t - o <= 60 for o in OPENS): add = cum - q
                else: self.lost += cum - q
        m = t // 60; bar = self.b.get(m)
        if bar is None:
            bar = [p, p, p, p, 0, 0, 0, 0, 0] + ([oi] if self.fut else []); self.b[m] = bar
        bar[1] = max(bar[1], p); bar[2] = min(bar[2], p); bar[3] = p; bar[4] += q + add; bar[8] += 1
        if side == 'b': bar[5] += q
        elif side == 's': bar[6] += q
        bar[7] += (val if val is not None else p * (q + add))
        if self.fut and oi is not None: bar[9] = oi
        if cum is not None: self.cum = cum
        self.last = (t, p, q, side, cum); self.n += 1; self.dirty = True
        return True

    def rows(self):
        f = lambda x: (int(x) if x.is_integer() else round(x, 2)) if isinstance(x, float) else x
        if self.fut:                                    # 선물은 하루치 처리(samsung/intraday.py)와 같은 줄 — 분, 시·고·저·종, 거래량, 미결제, 건수
            return [[m, f(v[0]), f(v[1]), f(v[2]), f(v[3]), f(v[4]), f(v[9]), f(v[8])] for m, v in sorted(self.b.items())]
        return [[m] + [f(x) for x in v] for m, v in sorted(self.b.items())]

    def seed(self, rows, cum, last=None):
        """앞 토막의 봉으로 바꿔 놓고, 그 사이 새로 받은 체결을 누적 거래량으로 걸러 다시 더한다(그 분의 봉이 반쪽으로 남지 않게)"""
        mine, self.log = self.log or [], None; got = {}
        for r in rows or []:
            try:
                m = int(r[0]); v = [float(x) if x is not None else None for x in r[1:]]
                if self.fut:
                    if len(v) == 7: v = [v[0], v[1], v[2], v[3], v[4] or 0, 0, 0, 0, v[6] or 0, v[5]]      # 분, 시·고·저·종, 거래량, 미결제, 건수 → 안쪽 줄
                    elif len(v) < 10: continue
                got[m] = v
            except (TypeError, ValueError, IndexError): continue
        if not got or cum is None: return False
        self.b = got; self.cum = float(cum); self.last = None; self.lost = 0.0; self.n = 0
        try:
            if last and last[0] is not None: self.last = (int(last[0]), last[1], last[2], last[3], last[4])
        except (TypeError, ValueError, IndexError): self.last = None
        for t, p, q, side, c, oi, val in mine: self.add(t, p, q, side, c, oi, val)
        return True


class Hook:
    def __init__(self):
        self.lk = threading.Lock(); self.on_ = False; self.out = None; self.mode = None; self.job = None; self.xb = None
        self.date = now().strftime('%Y-%m-%d')
        self.stk = _Bars(); self.vp = {}; self.ticks = deque(maxlen=4000); self.book = None; self.book_t = None
        self.fut = {}                                   # (선물 코드, 세션 'D' 주간·'N' 야간) → _Bars(fut=True, sd=세션 날짜) — 야간은 누적 거래량이 0부터 다시 시작하므로 따로 센다
        # fg = 마지막 회원사 조회 원문 하나([[시각, dict]]) · fgs = 외국계 창구 누적 [시각, 순매수, 매수, 매도, 상위 5곳에 든 외국계 수](하루치) · pg = 마지막 프로그램 조회(30줄) · pgs = 프로그램 분마다 마지막 값 [HH:MM, 순매수, 금액, 매수, 매도](하루치)
        self.inv = {'fg': [], 'fgs': [], 'pg': None, 'pgs': [], 'es': None, 'fn': None}; self.inv_dirty = False; self.inv_last = {}
        self.f = None; self.fkey = None; self.ferr = 0; self.fn_rows = 0
        self.ws = None; self.sent = 0; self.fail = 0; self.bad_until = 0.0; self.err = {}
        self.t_st = 0.0; self.t_sf = 0.0; self.seeded = False; self.th = None; self.stop = False; self.pg_sec = {}
        self.relay = os.environ.get('RT_RELAY_URL', 'https://kospi-rt-relay.june1579.workers.dev').rstrip('/'); self.key = os.environ.get('RT_RELAY_KEY', '')

    # ───────────── 받는 쪽(관심 100칸 실에서 부름 — 짧게, 예외는 삼킴) ─────────────
    def on_ws(self, tr, r):
        if not self.on_ or not r: return
        try:
            c = r[0]
            if c == CODE:
                if tr in ('H0UNCNT0', 'H0STCNT0') and len(r) > 21:
                    t = _hms(r[1]); p = _f(r[2]); q = _f(r[12]); cum = _f(r[13])
                    if t is None or not p or q is None: return
                    side = 'b' if r[21] == '1' else 's' if r[21] == '5' else None
                    with self.lk:
                        if self.stk.add(t, p, q, side, cum):
                            v = self.vp.setdefault(p, [0, 0, 0]); v[0] += q
                            if side == 'b': v[1] += q
                            elif side == 's': v[2] += q
                            self.ticks.append([int(time.time() * 1000) % 86400000, r[1], p, q, r[21], cum])
                elif tr in ('H0UNASP0', 'H0STASP0') and len(r) > 44:
                    with self.lk:
                        self.book = {'t': r[1], 'a': [[_f(r[3 + i]), _f(r[23 + i])] for i in range(10)], 'b': [[_f(r[13 + i]), _f(r[33 + i])] for i in range(10)],
                                     'ta': _f(r[43]), 'tb': _f(r[44]), 'hc': r[2]}
                return
            if tr in ('H0ZFCNT0', 'H0IFCNT0', 'H0MFCNT0') and (c.startswith(SF_PREFIX) or c.startswith(KF_PREFIX)) and len(r) > 18:
                t = _hms(r[1]); p = _f(r[2] if tr == 'H0ZFCNT0' else r[5]); q = _f(r[9]); cum = _f(r[10]); oi = _f(r[18])
                if t is None or not p or q is None: return
                n = now(); ss = 'N' if tr == 'H0MFCNT0' else 'D'
                if ss == 'N' and t < 6 * 3600 + 10 * 60:
                    t += 86400                                                          # 야간(자정 뒤)은 24시 넘어 이어서(18:00~30:00)
                    if n.hour < 7: n -= timedelta(days=1)                               # 그 야간 세션이 시작한 날(전날 저녁)
                sd = n.strftime('%Y-%m-%d')
                with self.lk:
                    b = self.fut.get((c, ss))
                    if b is None or b.sd != sd:
                        b = self.fut[(c, ss)] = _Bars(fut=True, sd=sd)
                        if self.stk.log is None: b.log = None                                # 이어받기가 끝난 뒤 새로 생긴 월물·세션
                    b.add(t, p, q, None, cum, oi)
        except Exception as e:
            self.err[type(e).__name__] = self.err.get(type(e).__name__, 0) + 1

    def raw(self, part, code, o):
        """한국투자 조회 원문(fg 회원사 dict · pg 프로그램 rows · es 가집계 rows · fn 확정 dict) — 바뀐 때만 파일 + (005930) 중계"""
        if not self.on_ or not o: return
        try:
            if part == 'fg' and isinstance(o, dict): v = {k: o[k] for k in o if FG_KEYS.match(k) and o[k] not in (None, '')}
            elif part == 'pg' and isinstance(o, list): v = [{k: x.get(k) for k in PG_KEYS if x.get(k) not in (None, '')} for x in o if isinstance(x, dict)]
            elif part == 'es' and isinstance(o, list): v = [{k: x.get(k) for k in ES_KEYS if x.get(k) not in (None, '')} for x in o if isinstance(x, dict)]
            elif part == 'fn' and isinstance(o, dict): v = {k: o.get(k) for k in FN_KEYS if o.get(k) not in (None, '')}
            else: return
            if not v: return
            key = (part, code); s = json.dumps(v, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
            if self.inv_last.get(key) == s: return
            self.inv_last[key] = s; t = now()
            self._wline(f'{part},{int(time.time() * 1000) % 86400000},{code},{t:%H:%M:%S},{s}')
            if code == CODE:
                with self.lk:
                    ts = t.strftime('%H:%M:%S')
                    if part == 'fg': self.inv['fg'] = [[ts, v]]; self.inv['fgs'].append(self._fg1(ts, v))
                    else: self.inv[part] = [ts, v]
                    if part == 'pg': self._pg_add(v)
                    self.inv_dirty = True
        except Exception as e:
            self.err['raw:' + type(e).__name__] = self.err.get('raw:' + type(e).__name__, 0) + 1

    @staticmethod
    def _fg1(ts, v):
        """[시각, 순매수, 매수, 매도, 매매 상위 5곳에 든 외국계 수] — 합계는 외국계가 상위 5곳에 있을 때만 움직인다. 0 곳인데 값이 그대로면 '거래 0'이 아니라 '새 값이 안 옴'"""
        gl = [v[k] for k in v if '_glob_yn_' in k]
        return [ts, _f(v.get('glob_ntby_qty')), _f(v.get('glob_total_shnu_qty')), _f(v.get('glob_total_seln_qty')), sum(1 for x in gl if x == 'Y') if gl else None]

    def _pg_add(self, rows):
        """프로그램 시간대 표는 한 번에 최근 30줄(1~2분)만 온다 — 분마다 마지막 줄 하나로 하루치를 이어 붙인다"""
        per = {r[0]: r for r in self.inv['pgs']}; sec = self.pg_sec
        for x in sorted((x for x in rows if x.get('bsop_hour')), key=lambda x: str(x['bsop_hour']).zfill(6)):
            h = str(x['bsop_hour']).zfill(6); k = f'{h[:2]}:{h[2:4]}'
            if k in per and sec.get(k, '000000') > h: continue
            per[k] = [k, _f(x.get('whol_smtn_ntby_qty')), _f(x.get('whol_smtn_ntby_tr_pbmn')), _f(x.get('whol_smtn_shnu_vol')), _f(x.get('whol_smtn_seln_vol'))]; sec[k] = h
        self.inv['pgs'] = [per[k] for k in sorted(per)]

    # ───────────── 파일 ─────────────
    def _wline(self, line):
        if not self.out: return
        try:
            n = now(); key = f'inv_{n:%Y-%m-%d}_{self.job}'
            if key != self.fkey:
                if self.f:
                    try: self.f.close()
                    except Exception: pass
                d = os.path.join(self.out, 'inv'); os.makedirs(d, exist_ok=True)
                self.f = open(os.path.join(d, key + '.csv'), 'a', encoding='utf-8'); self.fkey = key
            self.f.write(line + '\n'); self.f.flush(); self.fn_rows += 1
        except Exception: self.ferr += 1

    # ───────────── 보내는 쪽(따로 실) ─────────────
    def start(self, out=None, mode=None, once=False, xb=None, job=None):
        try:
            if once: return
            self.out, self.mode, self.xb, self.job = out, mode, xb, job or int(time.time())
            if not self.key: print('삼성전자 분석창 고리: 중계 키 없음 — 끄고 지나감', flush=True); return
            self.on_ = True
            self.th = threading.Thread(target=self._loop, name='samsung-hook', daemon=True); self.th.start()
            print(f'삼성전자 분석창 고리 켬 · 종목 {CODE} · 중계 채널 {CH} · 기록 {"있음" if out else "없음"}', flush=True)
        except Exception as e:
            self.on_ = False; print('삼성전자 분석창 고리 못 켬(관심 100칸은 그대로):', type(e).__name__, str(e)[:60], flush=True)

    def close(self):
        try:
            self.stop = True
            if self.th: self.th.join(timeout=5)
            if self.f: self.f.close(); self.f = None
            print(f'삼성전자 분석창 고리 끝 · 틱 {self.stk.n} · 선물 {sum(b.n for b in self.fut.values())} · 보냄 {self.sent} · 기록 줄 {self.fn_rows} · 오류 {self.err}', flush=True)
        except Exception: pass

    def _seed(self):
        """새 토막 — 중계의 마지막 m1·fx·iv(같은 날짜)를 이어받음"""
        by = None; why = ''
        for i in range(3):                               # 세 번까지(이 실에서만 기다림) — 그 사이 받은 체결은 log 에 쌓였다가 이어받은 뒤 다시 더해진다
            try:
                with urllib.request.urlopen(urllib.request.Request(self.relay + '/last?ch=' + CH, headers=UA), timeout=8) as r: by = json.loads(r.read().decode('utf-8'))
                break
            except Exception as e: why = type(e).__name__ + ' ' + str(getattr(e, 'code', '')); time.sleep(2)
        if not isinstance(by, dict):
            self.err['seed'] = self.err.get('seed', 0) + 1                  # 상태(st)에 남겨 웹판·점검에서 보이게
            print('삼성전자 분석창 고리: 앞 토막 값 못 읽음(처음부터 쌓음)', why, flush=True); return
        self.seeded = True
        today = self.date
        with self.lk:
            m1 = by.get('m1') or {}
            if m1.get('date') == today and m1.get('code') == CODE:
                mine = list(self.stk.log or []); cv = _f((m1.get('cum') or {}).get('v'))
                if self.stk.seed(m1.get('bars'), cv, m1.get('last')):
                    self.stk.lost += _f((m1.get('cum') or {}).get('lost')) or 0.0
                    vp = {}
                    for p_, v_ in (m1.get('vp') or {}).items():
                        try: vp[float(p_)] = [float(v_[0]), float(v_[1]), float(v_[2])]
                        except (TypeError, ValueError, IndexError): continue
                    for t, p, q, side, c, *_ in mine:                              # 이어받기 전에 받은 체결 가운데 앞 토막에 없던 것만
                        if c is None or c <= cv: continue
                        v = vp.setdefault(p, [0, 0, 0]); v[0] += q
                        if side == 'b': v[1] += q
                        elif side == 's': v[2] += q
                    self.vp = vp
                if m1.get('book') and not self.book: self.book = m1['book']
            fx = by.get('fx') or {}
            yday = (now() - timedelta(days=1)).strftime('%Y-%m-%d'); early = now().hour < 7
            for c, o in (fx.get('items') or {}).items():
                if not isinstance(o, dict): continue
                rows = [r for r in (o.get('bars') or []) if isinstance(r, list) and r]; cum = o.get('cum') if isinstance(o.get('cum'), dict) else {}; lst = o.get('last') if isinstance(o.get('last'), dict) else {}
                for ss, sd, part in (('D', o.get('dd'), [r for r in rows if r[0] < 1080]), ('N', o.get('nd'), [r for r in rows if r[0] >= 1080])):
                    # 주간은 오늘 것만, 야간은 오늘 저녁에 시작한 것만 — 새벽 토막(07시 전)은 전날 저녁에 시작한 야간 세션을 이어받는다
                    if not part or not sd or not (sd == today or (ss == 'N' and sd == yday and early)): continue
                    b = self.fut.get((c, ss))
                    if b is None or b.sd != sd: b = self.fut[(c, ss)] = _Bars(fut=True, sd=sd)
                    b.seed(part, cum.get(ss), lst.get(ss))
            iv = by.get('iv') or {}
            if iv.get('date') == today:
                fg0 = [x for x in (iv.get('fg') or []) if isinstance(x, list) and len(x) > 1 and isinstance(x[1], dict)]
                old = iv.get('fgs') or [self._fg1(x[0], x[1]) for x in fg0]                              # 예전 형식(원문을 모두 쌓던 것)도 이어받음
                have = {x[0] for x in self.inv['fgs']}; self.inv['fgs'] = sorted([x for x in old if x[0] not in have] + self.inv['fgs'], key=lambda x: x[0])
                if fg0 and not self.inv['fg']: self.inv['fg'] = fg0[-1:]
                mine = self.inv['pgs']; self.inv['pgs'] = [x for x in (iv.get('pgs') or []) if isinstance(x, list)]; per = {x[0]: x for x in self.inv['pgs']}; per.update({x[0]: x for x in mine}); self.inv['pgs'] = [per[k] for k in sorted(per)]
                for k in ('pg', 'es', 'fn'):
                    if iv.get(k) and not self.inv.get(k): self.inv[k] = iv[k]
                if self.inv.get('pg') and not self.inv['pgs']: self._pg_add(self.inv['pg'][1])
        print('삼성전자 분석창 고리: 앞 토막 값 이어받음 — 분봉', len(self.stk.b), '· 선물', {c + ('' if ss == 'D' else '.N'): len(b.b) for (c, ss), b in self.fut.items()}, flush=True)

    def _send(self, m):
        s = json.dumps(m, ensure_ascii=False, separators=(',', ':'))
        if len(s.encode()) > 190000:                    # 중계 한 건 한도(200KB) — 이 글만 건너뛰고 나머지는 보낸다
            self.err['big:' + str(m.get('type'))] = self.err.get('big:' + str(m.get('type')), 0) + 1; return None
        try:
            if self.ws is None:
                from websockets.sync.client import connect
                self.ws = connect(self.relay.replace('https://', 'wss://') + '/pub?ch=' + CH, additional_headers={'Authorization': 'Bearer ' + self.key},
                                  open_timeout=8, close_timeout=2, max_size=None)
            self.ws.send(s); self.sent += 1; self.fail = 0
            return True
        except Exception as e:
            self.fail += 1; self.bad_until = time.time() + min(300, 15 * self.fail)
            if self.fail <= 3: print('삼성전자 분석창 고리: 중계 전송 실패(관심 100칸은 그대로)', type(e).__name__, str(e)[:60], flush=True)
            try: self.ws and self.ws.close()
            except Exception: pass
            self.ws = None
            return False

    def _m1(self):
        with self.lk:
            bars = self.stk.rows(); vp = {str(int(p) if float(p).is_integer() else p): [int(v[0]), int(v[1]), int(v[2])] for p, v in self.vp.items()}
            last = self.stk.last; cum = {'v': self.stk.cum, 'n': self.stk.n}; book = self.book
        tot = [sum(b[5] for b in bars), sum(b[6] for b in bars), sum(b[7] for b in bars), sum(b[8] for b in bars), sum(b[9] for b in bars)]   # 거래량·매수·매도·거래대금·건수
        return {'type': 'm1', 'v': 1, 'id': self.job, 'ts': int(time.time() * 1000), 'date': self.date, 'code': CODE, 'bars': bars, 'vp': vp,
                'cum': {'v': cum['v'], 'vol': tot[0], 'bv': tot[1], 'sv': tot[2], 'val': round(tot[3]), 'n': tot[4], 'ticks': cum['n'], 'lost': round(self.stk.lost)}, 'last': last, 'book': book, 'at': now().strftime('%H:%M:%S')}

    def _fx(self):
        with self.lk:
            items = {}
            for (c, ss), b in self.fut.items():         # 코드별로 주간(분 < 1080)·야간(분 ≥ 1080, 자정 뒤는 1440+) 줄을 한데 — dd·nd = 각 세션 날짜, cum·last = 세션별
                it = items.setdefault(c, {'date': self.date, 'bars': [], 'cum': {}, 'last': {}, 'kind': 'SF' if c.startswith(SF_PREFIX) else 'KF'})
                it['bars'] += b.rows(); it['cum'][ss] = b.cum; it['last'][ss] = b.last; it['dd' if ss == 'D' else 'nd'] = b.sd
            for it in items.values(): it['bars'].sort(key=lambda r: r[0])
        return {'type': 'fx', 'v': 2, 'id': self.job, 'ts': int(time.time() * 1000), 'date': self.date, 'items': items, 'at': now().strftime('%H:%M:%S')}

    def _iv(self):
        with self.lk: inv = json.loads(json.dumps(self.inv)); self.inv_dirty = False
        return {'type': 'iv', 'v': 1, 'id': self.job, 'ts': int(time.time() * 1000), 'date': self.date, 'code': CODE, **inv, 'at': now().strftime('%H:%M:%S')}

    def _sf(self):
        """관심 100칸 입출강도 판(XB)의 005930 장부를 읽기만 — 세력 5분 힘·입출강도·체결강도·세력 매수 가격"""
        xb = self.xb
        if xb is None or not getattr(xb, 'ok', False): return None
        with xb.lk:
            S_ = xb.st.get(CODE)
            if S_ is None or S_.lv is None: return None
            try: o = xb.one(CODE)
            except Exception: o = None
            pb = getattr(S_, 'pb', None) or {}; pbt = list(getattr(S_, 'pbt', [0, 0, 0, 0]))
            top = sorted(pb.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:60]
            ev = [[e[0], round(e[9]), round(e[10]), round(e[1]), round(e[2])] for e in list(S_.ev)[-400:]]
        if not o: return None
        return {'type': 'sf', 'v': 1, 'id': self.job, 'ts': int(time.time() * 1000), 'date': self.date, 'code': CODE, 'now': o,
                'pb': [[p, round(v[0]), round(v[1])] for p, v in top], 'pbt': [round(x) for x in pbt], 'ev': ev, 'at': now().strftime('%H:%M:%S')}

    def _loop(self):
        time.sleep(3)
        try: self._seed()
        except Exception as e: print('삼성전자 분석창 고리: 이어받기 실패(처음부터 쌓음)', type(e).__name__, flush=True)
        with self.lk:                                    # 이어받기가 끝났으니 되풀이용 기록은 더 쌓지 않는다
            self.stk.log = None
            for b in self.fut.values(): b.log = None
        t_fx = 0.0; last_fx_n = -1
        while not self.stop:
            time.sleep(3 if now().hour >= 8 and now().hour < 20 else 10)
            try:
                if time.time() < self.bad_until: continue
                out = []
                with self.lk:
                    dirty = self.stk.dirty; self.stk.dirty = False
                    new_t = list(self.ticks); self.ticks.clear()
                    fx_n = sum(b.n for b in self.fut.values()); ivd = self.inv_dirty
                if new_t: out.append({'type': '_t', 'id': self.job, 'date': self.date, 'code': CODE, 't': new_t[-800:]})
                if dirty: out.append(self._m1())
                if fx_n != last_fx_n and time.time() - t_fx >= 5: last_fx_n = fx_n; t_fx = time.time(); out.append(self._fx())
                if ivd: out.append(self._iv())
                if time.time() - self.t_sf >= 3:
                    self.t_sf = time.time(); m = self._sf()
                    if m: out.append(m)
                if time.time() - self.t_st >= 30:
                    self.t_st = time.time()
                    out.append({'type': 'st', 'id': self.job, 'date': self.date, 'code': CODE, 'mode': self.mode, 'ts': int(time.time() * 1000), 'at': now().strftime('%H:%M:%S'),
                                'ticks': self.stk.n, 'fut': {c + ('' if ss == 'D' else '.N'): b.n for (c, ss), b in self.fut.items()}, 'sent': self.sent, 'inv_rows': self.fn_rows, 'err': self.err, 'ferr': self.ferr, 'seed': self.seeded})
                for m in out:
                    if self._send(m) is False: break
            except Exception as e:
                self.err['loop:' + type(e).__name__] = self.err.get('loop:' + type(e).__name__, 0) + 1
        try:
            if self.ws: self.ws.close()
        except Exception: pass


H = Hook()

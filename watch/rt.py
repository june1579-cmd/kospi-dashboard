#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""관심 100칸(2026-12-13 사용자 "관심 100칸에서 관심 41칸으로 수정"으로 41칸으로 줄였다가 같은 날 "다시 관심 100칸으로 수정"으로 되돌림) — 실시간 수집·중계(2026-12-09 사용자 요청 "관심있는 종목과 선물·코스피·나스닥 실시간 진행상황, 통합결론 실시간 그래프를
한 줄에 5개씩 총 100칸, 칸마다 종목이나 지수를 넣었다 뺄 수 있고, 각각 투자자별 거래량·가격·호가 위 아래 10개 합산").
사용자 선택(2026-12-09): 갱신 '혼합' · 투자자별 '전부 겹쳐 표시' · 처음 칸 '1번 줄만' · 나스닥 'QQQ' · 시간 '종일+밤, 웹판+claude.ai'.

값이 오는 길 — 조회만(주문·계좌 없음). 한국투자 실전 키 호출은 이 작업 평균 초당 2.5건 안쪽(같은 키를 테마 강세·돈의 흐름 실시간·PC 분봉 수집과 나눠 씀,
  한도 초과가 늘면 스스로 느려짐). 받지 못한 값은 비운다(추정으로 채우지 않음). 키는 환경변수로만 읽고 찍지 않는다.
  · 종목 가격·등락·거래량·호가 10단계 합(매도·매수 총잔량) = '여러 종목 시세'(30종목 한 번, 통합 UN = KRX+넥스트레이드) 3초마다 — 100칸 전부
      (2026-12-09 시험: 이 조회에 total_askp_rsqn·total_bidp_rsqn 이 함께 옴 → 나머지 칸 호가도 60초 순환이 아니라 3초마다)
  · 실시간 종목(2026-12-13부터 비밀번호 관리 목록 ★, 그 전엔 위쪽 40칸) 호가 10단계 합 = 모의투자 키 웹소켓(H0UNASP0 통합 호가)으로 바뀔 때마다 즉시. 실전 키 웹소켓(장중 도달 확률 지금판)은 건드리지 않는다
      (시험: 같은 키 두 번째 접속은 'ALREADY IN USE appkey' 로 거절 → 토막이 바뀔 때 앞 작업이 놓을 때까지 5초마다 다시 붙음)
  · 투자자별(종목): 외국계 창구(회원사 glob_*, 위쪽 41칸 약 90초·나머지 약 5분) · 프로그램 순매수(통합, 같은 주기)
      · 외국인·기관 가집계(거래소가 09:30·10:00·11:20·13:20·14:30 에 고친 뒤 한 바퀴) · 장 마감 뒤 확정 개인·외국인·기관(15:45·16:10·18:05)
  · 코스피·코스닥 = 돈의 흐름 실시간(money 채널)의 지수·시장 투자자별·프로그램 재사용 + 시장 전체 호가 잔량(업종 현재지수, 10초)
  · 코스피200 지수·주간 선물 = 장중 도달 확률 지금판(기본 채널) 재사용 + 선물 호가 5단계 합(모의 키 웹소켓 H0IFASP0)
    야간(18:00~06:00) = 통합 결론 야간 중계(기본 채널 px.G) + 야간 호가 조회(CM, 5초)
  · QQQ·SOXX·엔비디아·마이크론 = 낮(08:00~20:10)은 미국 낮 시세(usx 채널) 재사용, 밤은 이 작업이 해외 호가 조회(가격·10단계 합, 5초). 낮에도 호가 합은 10초마다
보내는 글(중계 채널 watch — 중계는 rtrelay/worker.js)
  · q  (15초마다, 전부) 값·투자자별·시장 수급·상태 — 중계가 기억해 새로 붙은 화면이 바로 그림
  · _u (1초마다, 바뀐 것만) 중계가 기억하지 않고 붙어 있는 화면에만 돌려 줌
  · sa (2분마다) 오늘 선(2분 눈금, 기준가 대비 bp, 앞 값과의 차이)
  · cfg(칸 구성)는 웹판이 중계 /cfg 로 저장 → 중계가 바로 알려 줌. 처음(아무 구성도 없을 때)만 이 작업이 1번 줄 기본 칸을 넣는다
토막 넘기기: 새 작업이 q 를 보내기 시작하면 앞 작업은 그 글을 보고 스스로 끝낸다(--until 이 지나도 새 작업이 안 오면 15분 더 돈다).
기록(--out): last.json(마지막 q·sa·칸 — claude.ai 대시보드·중계에 못 붙는 화면용) · rt_log.csv(토막마다 호출·한도 초과·보낸 수)
  python watch/rt.py --mode day --from 08:00 --until 12:00 --out _out
  python watch/rt.py --mode night --until 01:58 --out _out
  python watch/rt.py --once                      한 바퀴 조회해 요약만 찍음(시험, 중계에 보내지 않음)
"""
import argparse, asyncio, csv, io, json, math, os, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request, zipfile
from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'usx'))
from reach.kis import KIS, front_code, second_thursday      # noqa: E402
from usx import sessions as USS             # noqa: E402  미국 세션(야간 세션·프리마켓·정규장·애프터마켓) — 2026-12-10 SK하이닉스 ADR
try:
    from samsung import hook as _SAMH        # noqa: E402  2026-12-24 삼성전자 분석창 고리(samsung/hook.py) — 이미 받는 값을 함께 쓸 뿐 호출·등록은 그대로. 없거나 탈이 나면 끔
    SAM = _SAMH.H
except Exception as _e:
    SAM = None; print('삼성전자 분석창 고리 없음(관심 100칸은 그대로):', type(_e).__name__, flush=True)

KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
Q = '/uapi/domestic-stock/v1/quotations/'; FQ = '/uapi/domestic-futureoption/v1/quotations/'; OQ = '/uapi/overseas-price/v1/quotations/'
RELAY = os.environ.get('RT_RELAY_URL', 'https://kospi-rt-relay.june1579.workers.dev').rstrip('/'); RKEY = os.environ.get('RT_RELAY_KEY', '')
CH = os.environ.get('WATCH_CH', 'watch')
SPECIAL = {'VERDICT': '통합 결론', 'KOSPI': '코스피', 'KOSDAQ': '코스닥', 'K200': '코스피200', 'K200F': '코스피200 선물',
           'QQQ': 'QQQ 나스닥100', 'SOXX': 'SOXX 반도체', 'NVDA': '엔비디아', 'MU': '마이크론', 'SKHY': 'SK하이닉스 ADR'}
US_SYM = ('QQQ', 'SOXX', 'NVDA', 'MU', 'SKHY')
GL = {   # 2026-12-10 사용자 "전세계 지수도 추가" — 칸 열쇠: (이름, 야후 기호, 선물 야후 기호, 선물 이름, 도시, 단위('' 지수 · '%' 금리 · '$' 달러), 한국투자 해외지수 코드(야후가 안 될 때))
    'GSPX': ('S&P 500', '^GSPC', 'ES=F', 'S&P 500 선물', '뉴욕', '', 'SPX'),
    'GDJI': ('다우', '^DJI', 'YM=F', '다우 선물', '뉴욕', '', '.DJI'),
    'GIXIC': ('나스닥 종합', '^IXIC', 'NQ=F', '나스닥100 선물', '뉴욕', '', 'COMP'),
    'GNDX': ('나스닥 100', '^NDX', 'NQ=F', '나스닥100 선물', '뉴욕', '', 'NDX'),
    'GRUT': ('러셀 2000', '^RUT', 'RTY=F', '러셀 2000 선물', '뉴욕', '', ''),
    'GSOX': ('필라델피아 반도체', '^SOX', '', '', '뉴욕', '', 'SOX'),
    'GVIX': ('VIX 변동성', '^VIX', '', '', '시카고', '', 'VIX'),
    'GN225': ('닛케이 225', '^N225', 'NIY=F', '닛케이 선물(CME 엔)', '도쿄', '', ''),
    'GTOPIX': ('토픽스(ETF 1306)', '1306.T', '', '', '도쿄', '', ''),          # 토픽스 지수는 야후·한국투자에 없음 — 토픽스를 따르는 ETF 값으로 대신(이름에 밝힘)
    'GHSI': ('항셍', '^HSI', '', '', '홍콩', '', ''),
    'GSSEC': ('상해종합', '000001.SS', '', '', '상하이', '', 'SHANG'),
    'GSZSE': ('선전성분', '399001.SZ', '', '', '선전', '', ''),
    'GTWII': ('대만 가권', '^TWII', '', '', '타이베이', '', ''),
    'GNIFTY': ('인도 니프티 50', '^NSEI', '', '', '뭄바이', '', ''),
    'GASX': ('호주 ASX 200', '^AXJO', '', '', '시드니', '', ''),
    'GSX5E': ('유로스톡스 50', '^STOXX50E', '', '', '프랑크푸르트', '', 'SX5E'),
    'GDAX': ('독일 DAX', '^GDAXI', '', '', '프랑크푸르트', '', ''),
    'GFTSE': ('영국 FTSE 100', '^FTSE', '', '', '런던', '', ''),
    'GCAC': ('프랑스 CAC 40', '^FCHI', '', '', '파리', '', ''),
    'GDXY': ('달러 인덱스', 'DX-Y.NYB', '', '', '뉴욕', '', ''),
    'GUS10Y': ('미국 10년물 금리', '^TNX', '', '', '시카고', '%', ''),
    'GWTI': ('WTI 유가', 'CL=F', '', '', '뉴욕', '$', ''),
    'GGOLD': ('금', 'GC=F', '', '', '뉴욕', '$', ''),
}
SPECIAL.update({k_: v_[0] for k_, v_ in GL.items()})
ADR = {'SKHY': ('000660', 10)}
# 2026-12-10 사용자 "미국 종목 추가" — 나스닥·뉴욕·아멕스 주식·ETF·ADR 전부(docs/watch/data/us_master.json, watch/us_master.py 가 매일 아침 새로 만듦).
#   칸 코드는 'U_' + 기호('/'→'_', 세계 지수 열쇠와 겹치지 않게), 칸의 m 은 거래소(NAS·NYS·AMS). 목록에 없는(새로 상장한) 기호는 NAS→NYS→AMS 차례로 시험해 맞는 곳을 기억.
def _load_usm():
    try:
        j = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'watch', 'data', 'us_master.json'), encoding='utf-8'))
        return {'U_' + r[0].replace('/', '_'): (r[0], r[3], r[1] or r[0]) for r in j.get('s') or [] if len(r) >= 4}
    except Exception: return {}
USM = _load_usm()
US_DAY = {'NAS': 'BAQ', 'NYS': 'BAY', 'AMS': 'BAA'}        # 한국 낮 미국 주간거래(대체거래소) 거래소 코드
is_us = lambda key: key in US_SYM or str(key).startswith('U_')      # 2026-12-10 사용자 "하이닉스 adr" — 나스닥 SKHY, ADR 10주 = 본주 1주(공시). 본주 값·원달러로 본주 환산 차이를 웹판이 계산
IDX_CODE = {'KOSPI': '0001', 'KOSDAQ': '1001', 'K200': '2001'}
NCELL = 100               # 칸 수 — 2026-12-13 한때 41칸이었다가 사용자 "다시 관심 100칸으로 수정"으로 100칸(41칸 때 구성도 받으면 뒤를 빈칸으로 — 중계 fitCells 와 같은 규칙)
OLDN = 41
DEFAULT = [{'k': 'x', 'c': c, 'n': SPECIAL[c]} for c in ('VERDICT', 'KOSPI', 'K200F', 'KOSDAQ', 'QQQ')] + [None] * (NCELL - 5)
GB = {'1': '09:30', '2': '10:00', '3': '11:20', '4': '13:20', '5': '14:30'}
EST_AT = ['09:31', '10:01', '11:21', '13:21', '14:31']
FIN_AT = ['15:45', '16:10', '18:05']
TOP = 41                 # 위쪽 41칸 — 실시간 등록은 관리 목록(2026-12-13, 한도 41), 이 값은 조회 우선순위(외국계 창구 90초)·관리 목록을 못 읽었을 때만
WS_MAX = 41              # 한국투자 웹소켓 등록 한도(접속 하나)
EXTRA_SPARE = 3          # 연구용 칸(미니·주식선물)이 쓰고도 늘 비워 둘 칸(2026-12-16 — ★ 종목을 더 넣을 자리)


def log(*a): print(f'[{now():%H:%M:%S}]', *a, flush=True)


def fnum(v):
    try:
        x = float(str(v).replace(',', '').strip())
        return x if math.isfinite(x) else None
    except Exception: return None


def hmn(d=None):
    d = d or now(); return d.hour * 60 + d.minute


def at_min(d, hhmm):
    return int(datetime(d.year, d.month, d.day, int(hhmm[:2]), int(hhmm[3:5]), tzinfo=KST).timestamp() // 60)


def holidays():
    try: H = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays') or []
    except Exception: H = []
    return {(h if isinstance(h, str) else h.get('date', '')) for h in H}


def kr_trading(d, H): return d.weekday() < 5 and d.isoformat() not in H


def rget(url, timeout=12):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'watch-rt'}), timeout=timeout).read().decode())


def rpost(url, body, key=None, timeout=12):
    h = {'User-Agent': 'watch-rt', 'content-type': 'text/plain'}
    if key: h['Authorization'] = 'Bearer ' + key
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(), headers=h, method='POST'), timeout=timeout).read().decode())


# ───────────────────────── 함께 쓰는 상태 ─────────────────────────
class St:
    lock = threading.RLock()
    cells = [None] * NCELL; cfg_v = 0
    stocks = []; top = []; specials = set()
    q = {}                 # 칸 열쇠(종목 코드·특수 이름) → 값
    inv = {}               # 종목 → {fg, pg, es, fn}
    mk = {}                # 시장 수급(돈의 흐름 값)
    ser = {}               # 열쇠 → {x0, x1, b, ss, pts{분: 값}}
    dirty = set(); inv_dirty = set(); mk_dirty = False; sa_now = True
    feeds = {}; ws = {'on': False, 'n': 0, 'msgs': 0, 'why': '시작 전'}
    usx_seen = {}; fx = None             # usx 채널이 값을 준 미국 종목별 마지막 시각 · 원달러 {r, at, src}
    us_i = 0; us_ex = {}                 # 2026-12-10 미국 종목 돌기 자리 · 목록에 없는 기호의 거래소 기억
    t0 = 0.0                             # 이 작업이 값을 받기 시작한 때(목표가 알림은 이 뒤에 받은 값으로만)
    cad = {}; started = False; stop = False; newer = None; ws_resync = False
    est_last = None; fin_last = None; sent = 0; last_q_msg = None; last_sa_msg = None; last_sx_msg = None; last_vpa_msg = None
    q_every = 3.0; slow_until = 0.0
    union_info = None; q_rot = 0       # 기기별 목록을 합친 정보 · 종목이 120개 넘을 때 시세를 돌아가며 받는 자리
    plan_dirty = False                 # 2026-12-13 실시간 41칸 계획이 바뀜 — 다음 _u 에 ws 를 실어 판 위 칸이 바로 바뀌게


S = St()


def fit_cells(cells):
    """칸 100개로 — 41칸 때 구성(41개)은 뒤를 빈칸으로, 100개보다 많으면 101번째부터의 것을 빈칸으로 차례로 옮김(이미 있는 것은 건너뜀, 자리가 없으면 버림)"""
    if not isinstance(cells, list): return None
    out = [c or None for c in cells[:NCELL]] + [None] * max(0, NCELL - len(cells))
    for c in cells[NCELL:]:
        if not c or any(x and x.get('k') == c.get('k') and x.get('c') == c.get('c') for x in out): continue
        if None in out: out[out.index(None)] = c
    return out


def apply_cfg(cells, v):
    """옛 중계(기기 구분 없음) — 칸에서 수집 목록을 뽑는다(100칸, 41칸 때 구성도 뒤를 빈칸으로)"""
    if not isinstance(cells, list) or len(cells) not in (NCELL, OLDN): return False
    cells = fit_cells(cells)
    st, top, sp = [], [], set()
    for i, c in enumerate(cells):
        if not c: continue
        if c.get('k') == 's':
            if c['c'] not in st: st.append(c['c'])
            if i < TOP and c['c'] not in top: top.append(c['c'])
        elif c.get('k') == 'x' and (c['c'] in SPECIAL or str(c['c']).startswith('U_') or is_zf(c['c'])): sp.add(c['c'])
    return apply_lists(st, top, sp, v, cells)


def apply_union(j, cells=None):
    """2026-12-09 사용자 "컴퓨터마다 각각 다른 관심목록" — 중계가 모든 기기 칸을 합친 목록(가장 최근에 연 기기부터, 위쪽 40칸 즉시 호가는 40종목까지, 종목 300개까지)"""
    ok = lambda c: isinstance(c, str) and 0 < len(c) <= 12
    st = [c for c in (j.get('stocks') or []) if ok(c)][:300]
    top = [c for c in (j.get('top') or []) if ok(c) and c in st][:TOP]
    sp = {c for c in (j.get('specials') or []) if c in SPECIAL or (isinstance(c, str) and c.startswith('U_') and 2 < len(c) <= 12) or is_zf(c)}     # 2026-12-28 주식선물 칸
    S.union_info = {'devs': j.get('devs'), 'over': len(j.get('over') or [])}
    lv_want([c for c in (j.get('ob') or []) if c in st][:60])       # 2026-12-14 칸 내용에 '호가 10단계'를 켠 종목
    VP['want'] = {c for c in (j.get('vp') or []) if c in st}         # 2026-12-14 칸 내용에 '매물대 표'가 보이는 종목
    cs = j.get('cells') if isinstance(j.get('cells'), list) and len(j['cells']) in (NCELL, OLDN) else cells
    return apply_lists(st, top, sp, j.get('v', 0), cs)


def apply_lists(st, top, sp, v, cells=None):
    if 'VERDICT' in sp: sp = set(sp) | {'KOSPI'}     # 2026-12-10 통합 결론 칸의 장중 상승 확률 선은 코스피 장중 값으로 계산 — 코스피 칸이 없어도 모음
    for a_, (code_, _n) in ADR.items():                # 2026-12-10 ADR 칸이 있으면 본주(SK하이닉스)도 모음 — 본주 환산 차이 계산용
        if a_ in sp and code_ not in st: st = list(st) + [code_]
    with S.lock:
        if isinstance(cells, list) and len(cells) in (NCELL, OLDN): S.cells = fit_cells(cells)      # 마지막으로 바뀐 기기의 칸 — claude.ai 사본에 그대로 보임(100칸)
        S.cfg_v = v
        changed = (st != S.stocks or top != S.top or sp != S.specials)
        S.stocks, S.top, S.specials = st, top, sp
        zk_ = zf_keys()
        for code in list(S.q):
            if code not in SPECIAL and code not in st and code not in sp and code not in zk_: S.q.pop(code, None); S.inv.pop(code, None); S.ser.pop(code, None)
        if changed:
            S.ws_resync = True; S.sa_now = True
            for key in list(S.q):
                if key in sp or key in st: S.dirty.add(key); SENT.pop(key, None)
    ui = S.union_info or {}
    log(f'칸 구성 v{v}: 종목 {len(st)}개 · 특수 {sorted(sp)}' + (f" · 기기 {ui.get('devs')}대 · 한도 넘음 {ui.get('over')}개" if ui else ''))
    return True


# ───────────────────────── 오늘 선 ─────────────────────────
def dom(key, d):
    """열쇠별 그래프 시간 칸(분, epoch) — 종목 08:00~20:00, 지수 09:00~15:30, 선물 주간 08:45~15:45 / 야간 18:00~06:00, 미국은 최근 20시간"""
    if key in IDX_CODE: return at_min(d, '09:00'), at_min(d, '15:30')
    if key == 'K200F':
        n = now()
        if n.hour >= 18 or n.hour < 6 or (S.q.get('K200F') or {}).get('ss') == 'night':
            sd = (n - timedelta(days=1)).date() if n.hour < 12 else n.date()
            return at_min(sd, '18:00'), at_min(sd, '18:00') + 12 * 60
        return at_min(d, '08:45'), at_min(d, '15:45')
    if is_us(key):
        m = int(time.time() // 60); return m - 20 * 60, m
    if is_zf(key): return at_min(d, '08:45'), at_min(d, '15:45')     # 2026-12-28 주식선물 칸(정규 거래 08:45~15:45)
    return at_min(d, '08:00'), at_min(d, '20:00')


def wanted(key):
    return key in S.specials or key in S.stocks or (is_zf(key) and key[1:] in S.stocks and key in zf_keys())     # 2026-12-28 칸 종목의 ★ 선물(주식 자세히 창 선물 줄)


def put_pt(key, p, base=None, ts=None, ss=None):
    if not p or not wanted(key): return
    m = int((ts or time.time()) // 60); d = now().date()
    with S.lock:
        s = S.ser.get(key)
        if s is not None and not is_us(key) and not (s['x0'] - 60 <= m <= s['x1'] + 60) and dom(key, d)[0] != s['x0']: s = None   # 날·세션이 바뀜
        if s is None or (ss and s.get('ss') != ss):
            x0, x1 = dom(key, d); s = S.ser[key] = {'x0': x0, 'x1': x1, 'b': base, 'ss': ss, 'pts': {}}
        if base: s['b'] = base
        if is_us(key):
            s['x1'] = int(time.time() // 60); s['x0'] = s['x1'] - 20 * 60
            for k0 in [k0 for k0 in s['pts'] if k0 < s['x0']]: s['pts'].pop(k0, None)
        if s['x0'] <= m <= s['x1'] + 1: s['pts'][m] = p


def enc_series(keys, step=2):
    out = {}
    with S.lock:
        for key in keys:
            s = S.ser.get(key)
            if not s or not s.get('b') or not s['pts']: continue
            b = s['b']; ms = sorted(s['pts']); t0 = ms[0] - (ms[0] - s['x0']) % step if ms[0] >= s['x0'] else ms[0]
            vals = []; last = None; i = 0
            for m in range(t0, ms[-1] + 1, step):
                while i < len(ms) and ms[i] <= m + step - 1: last = s['pts'][ms[i]]; i += 1
                if last is None: continue
                vals.append(int(round((last / b - 1) * 10000)))
            if not vals: continue
            dv = [vals[0]] + [vals[j] - vals[j - 1] for j in range(1, len(vals))]
            out[key] = {'x0': s['x0'], 'x1': s['x1'], 't0': t0, 's': step, 'b': b, 'ss': s.get('ss'), 'v': dv}
    return out


def dec_series(items, today_min0):
    n = 0; d = now().date(); nm = int(time.time() // 60)
    for key, it in (items or {}).items():
        try:
            if is_us(key):                                                   # 미국(칸에 넣은 U_ 종목 포함)은 최근 20시간 — 너무 오래된 것만 버림
                if it.get('x1', 0) < nm - 90: continue
            elif int(it.get('x0', 0)) != dom(key, d)[0]: continue            # 지난 날·끝난 세션의 선은 버림
            b = float(it['b']); v = 0; m = int(it['t0']); st = int(it.get('s') or 2)
            with S.lock:
                s = S.ser.setdefault(key, {'x0': it['x0'], 'x1': it['x1'], 'b': b, 'ss': it.get('ss'), 'pts': {}})
                for i, dv in enumerate(it['v']):
                    v += dv
                    mm = m + i * st
                    if mm not in s['pts']: s['pts'][mm] = b * (1 + v / 10000)
            n += 1
        except Exception: continue
    return n


# ───────────────────────── 값 넣기 ─────────────────────────
def setq(key, vals, src=None):
    with S.lock:
        o = S.q.setdefault(key, {})
        for k_, v_ in vals.items():
            if v_ is not None: o[k_] = v_
        o['tp'] = time.time()
        if src: o['src'] = src
        S.dirty.add(key)


def set_ob(key, a, d, a1=None, b1=None, src='r', t=None):
    if a is None or d is None: return
    with S.lock:
        o = S.q.setdefault(key, {})
        if src == 'r' and o.get('obs') == 'w' and time.time() - o.get('ta', 0) < 6: return     # 웹소켓 값이 더 새것
        o.update({'a': a, 'd': d, 'ta': time.time(), 'obs': src})
        if a1: o['a1'] = a1
        if b1: o['b1'] = b1
        if t: o['tob'] = t
        S.dirty.add(key)


def set_inv(code, part, val):
    if val is None: return
    with S.lock:
        S.inv.setdefault(code, {})[part] = val; S.inv_dirty.add(code)


# ───────────────────────── 한국투자 조회(실전 키) ─────────────────────────
def do_quotes(k, codes):
    out = {}; bad = 0
    for i in range(0, len(codes), 30):
        p = {}
        for j, c in enumerate(codes[i:i + 30], 1): p[f'FID_COND_MRKT_DIV_CODE_{j}'] = 'UN'; p[f'FID_INPUT_ISCD_{j}'] = c
        r = k.get(Q + 'intstock-multprice', 'FHKST11300006', p, tries=2)
        if r.get('rt_cd') != '0': bad += 1; continue
        for o in r.get('output') or []:
            c = o.get('inter_shrn_iscd'); pr = fnum(o.get('inter2_prpr'))
            if not c or not pr: continue
            out[c] = {'p': pr, 'b': fnum(o.get('inter2_sdpr')), 'r': fnum(o.get('prdy_ctrt')), 'v': fnum(o.get('acml_vol')),
                      'm': (round(fnum(o.get('acml_tr_pbmn')) / 1e8, 1) if fnum(o.get('acml_tr_pbmn')) is not None else None),
                      'o': fnum(o.get('inter2_oprc')), 'h': fnum(o.get('inter2_hgpr')), 'l': fnum(o.get('inter2_lwpr')),
                      'a': fnum(o.get('total_askp_rsqn')), 'd': fnum(o.get('total_bidp_rsqn')), 'a1': fnum(o.get('inter2_askp')), 'b1': fnum(o.get('inter2_bidp')),
                      'n': (o.get('inter_kor_isnm') or '').strip(), 'hc': o.get('hour_cls_code'), 'er': fnum(o.get('intr_antc_cntg_prdy_ctrt')), 'ev': fnum(o.get('intr_antc_vol'))}
    return out, bad


def quote_set(stocks, rot):
    """한 바퀴에 시세 받을 종목 — 120개까지는 전부(3초마다 30종목씩 4번까지), 넘으면 앞 60개(위쪽 40칸 먼저) + 나머지에서 60개씩 돌아가며"""
    if len(stocks) <= 120: return stocks, 0
    head, rest = stocks[:60], stocks[60:]
    if rot >= len(rest): rot = 0
    part = rest[rot:rot + 60]
    if len(part) < 60: part += [c for c in rest[:60 - len(part)] if c not in part]
    return head + part, (rot + 60) % len(rest)


def one(r, part='output'):
    o = r.get(part)
    if isinstance(o, list): o = o[0] if o else {}
    return o if isinstance(o, dict) else {}


def do_member(k, c):
    o = one(k.get(Q + 'inquire-member', 'FHKST01010600', {'FID_COND_MRKT_DIV_CODE': 'UN', 'FID_INPUT_ISCD': c}, tries=1))
    if SAM is not None: SAM.raw('fg', c, o)                                   # 2026-12-24 삼성전자 분석창 — 회원사 원문(상위 5 창구) 기록
    n = fnum(o.get('glob_ntby_qty'))
    if n is None: return None
    return [n, fnum(o.get('glob_total_shnu_qty')), fnum(o.get('glob_total_seln_qty')), now().strftime('%H:%M:%S')]


def do_prog(k, c):
    r = k.get(Q + 'program-trade-by-stock', 'FHPPG04650101', {'FID_COND_MRKT_DIV_CODE': 'UN', 'FID_INPUT_ISCD': c}, tries=1)
    rows = [x for x in (r.get('output') or []) if isinstance(x, dict) and x.get('bsop_hour')]
    if not rows: return None
    if SAM is not None: SAM.raw('pg', c, rows)                                # 2026-12-24 삼성전자 분석창 — 프로그램 시간대 표 기록
    x = max(rows, key=lambda y: y['bsop_hour']); qn = fnum(x.get('whol_smtn_ntby_qty')); v = fnum(x.get('whol_smtn_ntby_tr_pbmn'))
    if qn is None: return None
    h = x['bsop_hour']; return [qn, (round(v / 1e8, 2) if v is not None else None), f'{h[:2]}:{h[2:4]}:{h[4:6]}']


def do_est(k, c):
    r = k.get(Q + 'investor-trend-estimate', 'HHPTJ04160200', {'MKSC_SHRN_ISCD': c}, tries=1)
    rows = [x for x in (r.get('output2') or []) if isinstance(x, dict) and x.get('bsop_hour_gb')]
    if not rows: return None
    if SAM is not None: SAM.raw('es', c, rows)                                # 2026-12-24 삼성전자 분석창 — 가집계 표 기록
    x = max(rows, key=lambda y: str(y.get('bsop_hour_gb')))
    f, o = fnum(x.get('frgn_fake_ntby_qty')), fnum(x.get('orgn_fake_ntby_qty'))
    if f is None and o is None: return None
    return [f, o, GB.get(str(x.get('bsop_hour_gb')), str(x.get('bsop_hour_gb')))]


def do_fin(k, c, d8):
    r = k.get(Q + 'inquire-investor', 'FHKST01010900', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': c}, tries=1)
    for x in r.get('output') or []:
        if not isinstance(x, dict) or x.get('stck_bsop_date') != d8: continue
        if SAM is not None: SAM.raw('fn', c, x)                               # 2026-12-24 삼성전자 분석창 — 확정 투자자별 기록
        v = [fnum(x.get(n)) for n in ('prsn_ntby_qty', 'frgn_ntby_qty', 'orgn_ntby_qty', 'prsn_ntby_tr_pbmn', 'frgn_ntby_tr_pbmn', 'orgn_ntby_tr_pbmn')]
        if v[0] is None and v[1] is None: return None
        return v[:3] + [(round(z / 100, 1) if z is not None else None) for z in v[3:]] + [d8]   # 금액: 백만원 → 억원 · 맨 끝은 그 값의 날짜(2026-12-24 — 어제 것을 오늘 것으로 이어받지 않게, drop_old_inv)
    return None


def do_index(k, key):
    o = one(k.get(Q + 'inquire-index-price', 'FHPUP02100000', {'FID_COND_MRKT_DIV_CODE': 'U', 'FID_INPUT_ISCD': IDX_CODE[key]}, tries=1))
    p = fnum(o.get('bstp_nmix_prpr')); ch = fnum(o.get('bstp_nmix_prdy_vrss'))
    if not p: return None
    return {'p': p, 'b': (p - ch) if ch is not None else None, 'r': fnum(o.get('bstp_nmix_prdy_ctrt')), 'o': fnum(o.get('bstp_nmix_oprc')), 'h': fnum(o.get('bstp_nmix_hgpr')),
            'l': fnum(o.get('bstp_nmix_lwpr')), 'a': fnum(o.get('total_askp_rsqn')), 'd': fnum(o.get('total_bidp_rsqn')), 'up': fnum(o.get('ascn_issu_cnt')), 'dn': fnum(o.get('down_issu_cnt')),
            'm': (round(fnum(o.get('acml_tr_pbmn')) / 100, 0) if fnum(o.get('acml_tr_pbmn')) is not None else None)}      # 거래대금 백만원 → 억원


def do_fut_ob(k, code, mkt):
    r = k.get(FQ + 'inquire-asking-price', 'FHMIF10010000', {'FID_COND_MRKT_DIV_CODE': mkt, 'FID_INPUT_ISCD': code}, tries=1)
    o1, o2 = one(r, 'output1'), one(r, 'output2')
    a, d = fnum(o2.get('total_askp_rsqn')), fnum(o2.get('total_bidp_rsqn'))
    if a is None: return None
    t = o2.get('aspr_acpt_hour') or ''
    return {'a': a, 'd': d, 'a1': fnum(o2.get('futs_askp1')), 'b1': fnum(o2.get('futs_bidp1')), 'p': fnum(o1.get('futs_prpr')), 'v': fnum(o1.get('acml_vol')),
            'tob': f'{t[:2]}:{t[2:4]}:{t[4:6]}' if len(t) >= 6 else None}


def do_us(k, sym, ex='NAS'):
    """해외 호가(10단계) — 가격·기준가·매수/매도 10단계 잔량 합. KIS 기준가(base) 그대로. ex = NAS(나스닥) · BAQ(야간 세션 대체거래소, 2026-12-10 시험으로 확인)"""
    r = k.get(OQ + 'inquire-asking-price', 'HHDFS76200100', {'AUTH': '', 'EXCD': ex, 'SYMB': sym}, tries=1)
    if r.get('rt_cd') != '0': return None
    o1, o2 = one(r, 'output1'), one(r, 'output2')
    last = fnum(o1.get('last')); base = fnum(o1.get('base'))
    bid = [fnum(o2.get(f'vbid{i}')) for i in range(1, 11)]; ask = [fnum(o2.get(f'vask{i}')) for i in range(1, 11)]
    t = o1.get('dhms') or ''
    out = {'a': sum(x for x in ask if x) if any(ask) else None, 'd': sum(x for x in bid if x) if any(bid) else None,
           'a1': fnum(o2.get('pask1')), 'b1': fnum(o2.get('pbid1')), 'tob': f'{t[:2]}:{t[2:4]}:{t[4:6]}' if len(t) >= 6 else None}
    if last: out.update({'p': last, 'kb': base})
    return out


def us_route(key):
    """칸 열쇠 → (기호, 거래소). 목록에 없으면 기호는 '_'→'/', 거래소는 시험해 맞춘 곳(없으면 None)"""
    if key in US_SYM: return key, 'NAS'
    if key in USM: return USM[key][0], USM[key][1]
    return key[2:].replace('_', '/'), S.us_ex.get(key)


def us_after_last(key):
    """끝난 거래일의 애프터마켓(정규장 마감 뒤~20:00 뉴욕) 분 선 마지막 (분, 값). 없으면 None.
    2026-12-18 사용자 "미국 주식 주가 표시 상태": 애프터마켓이 끝나면(쉬는 시간·휴장, 야간 세션 첫 체결 전) 한국투자 현재가가 정규장 종가로 돌아가
    칸 값이 애프터 마지막 값에서 정규장 종가로 튀었음(12/17 마이크론 애프터 804대 → 859.81, 선도 끝에서 세로로 튐) → 그때는 애프터 마지막 값을 씀"""
    try:                                                                                  # 2026-12-18 한국투자 기준 애프터마켓(뉴욕 16:00~19:00) — 그 뒤 값(옛 코드가 찍은 정규장 종가)은 빼고
        P = USS.kis_last_post()
        a, b = int(P[0].timestamp() // 60), int(P[1].timestamp() // 60) + 1
    except Exception: return None
    with S.lock:
        s = S.ser.get(key); pts = [(m, p) for m, p in (s['pts'].items() if s else []) if a <= m <= b and p]
    return max(pts) if pts else None


def us_round(k, us, usx_fresh=None, usref=None):
    """미국 한 바퀴 — 값·기준가·호가 합을 모두 한국투자 현재가 한 곳에서(HTS 현재가와 같은 값). 야간 세션에는 대체거래소(BAQ) 호가, 그 세션 체결이 아직 없으면 값은 본 거래소 쪽 마지막 체결.
    2026-12-11 사용자 "주가 자체가 다르던데": 예전엔 QQQ·SOXX·엔비디아·마이크론 값을 usx 1분봉 채널이 주고 그 채널이 30초 넘게 조용하면 여기서 채워,
    한국투자 애프터마켓 봉이 끝나는 09:00 뒤로 두 값이 번갈아 덮어씀(09:22~09:24 QQQ 628.41 ↔ 632.60). 이제 usx 는 값에 쓰지 않음(usx_fresh 는 옛 호출 호환용, 쓰지 않음)"""
    usref = {} if usref is None else usref
    try: ust, utd = USS.kis_stage()       # 2026-12-18 사용자 "운영 되는 기준에 맞춰서 실시간 반영, 표시": 한국투자 기준(주간거래 뉴욕 20:00~04:00 = 한국 겨울 10:00~18:00, 애프터 ~19:00)
    except Exception: ust, utd = None, None
    on0 = None
    if ust == 'overnight':
        try: on0 = USS.kis_sessions(utd)['overnight'][0].astimezone(KST).strftime('%H:%M:%S')
        except Exception: on0 = None
    for it in us:
        key, sym, ex = it if isinstance(it, tuple) else (it, it, 'NAS')
        if ex is None:                                                                     # 목록에 없는 기호 — 거래소를 차례로 시험해 기억
            for ex_ in ('NAS', 'NYS', 'AMS'):
                w = do_us(k, sym, ex_)
                if w and 'p' in w: ex = S.us_ex[key] = ex_; break
            if ex is None: continue
        v = do_us(k, sym, US_DAY.get(ex, 'BAQ')) if ust == 'overnight' else None
        if v is not None and not (v.get('a') or v.get('d')): v = None                      # 대체거래소 호가가 비면 본 거래소 쪽
        if v is not None and 'p' in v and not (on0 and v.get('tob') and on0 <= v['tob'] <= now().strftime('%H:%M:%S')):
            w = do_us(k, sym, ex)                                                          # 이 세션 체결이 아직 없음 — 값은 본 거래소 쪽 마지막 체결
            if w and 'p' in w: v['p'], v['kb'] = w['p'], w.get('kb') or v.get('kb')
            al = us_after_last(key)                                                        # 2026-12-18 본 거래소 값은 정규장 종가 — 애프터 마지막 값이 있으면 그것
            if al and 'p' in v: v['p'] = al[1]; v['aft'] = al[0]
        if v is None:
            v = do_us(k, sym, ex)
            if v and 'p' in v and ust in ('pause', 'closed', None):                         # 2026-12-18 쉬는 시간·휴장 — 애프터 마지막 값(없으면 한국투자 값 그대로)
                al = us_after_last(key)
                if al: v['p'] = al[1]; v['aft'] = al[0]
        if not v: continue
        set_ob(key, v.pop('a'), v.pop('d'), v.pop('a1'), v.pop('b1'), 'r', v.pop('tob', None))
        if 'p' in v:
            kb = v.pop('kb', None); usref[key] = kb or usref.get(key); aft = v.pop('aft', None)
            b = usref.get(key); r = round((v['p'] / b - 1) * 100, 3) if b else None
            with S.lock:                                                                   # usx 가 남긴 봉 시각·'막 열림' 표시는 지움(값과 시각이 어긋나 보이지 않게)
                o_ = S.q.get(key)
                if o_: o_.pop('t', None); o_.pop('hold', None)
            stg = USS.KIS_NAMES.get(ust) if ust else None
            if aft: stg = f"{stg or '휴장'} · 애프터 끝값 {datetime.fromtimestamp(aft * 60, KST):%H:%M}"
            setq(key, {'p': v['p'], 'b': b, 'r': r, 'bs': 'kis', 'live': True, 'stg': stg}, 'r')
            if not aft and ust not in ('pause', 'closed'): put_pt(key, v['p'], b)            # 2026-12-18 쉬는 시간·휴장은 거래가 없어 선에 찍지 않음(선은 앞 값을 이어 그림)


def do_fx(k):
    """원달러 — 야후 KRW=X 1분(가장 새 값, 3시간 안), 안 되면 한국투자 해외 현재가상세의 당일환율(t_rate, 하루 한 값). ADR 본주 환산용 — 둘 다 안 되면 비움(확인 불가)"""
    try:
        j = json.loads(urllib.request.urlopen(urllib.request.Request('https://query1.finance.yahoo.com/v8/finance/chart/KRW=X?interval=1m&range=1d', headers={'User-Agent': 'Mozilla/5.0'}), timeout=8).read())
        m = j['chart']['result'][0]['meta']; r = fnum(m.get('regularMarketPrice')); ts = m.get('regularMarketTime')
        if r and 900 < r < 2500 and ts and time.time() - ts < 3 * 3600:
            S.fx = {'r': round(r, 2), 'at': datetime.fromtimestamp(ts, KST).strftime('%H:%M'), 'src': '야후 KRW=X', 'ts': time.time()}; return
    except Exception as e: log('원달러(야후) 실패', type(e).__name__)
    try:
        o = one(k.get(OQ + 'price-detail', 'HHDFS76200200', {'AUTH': '', 'EXCD': 'NAS', 'SYMB': next(iter(ADR))}, tries=1))
        r = fnum(o.get('t_rate'))
        if r and 900 < r < 2500: S.fx = {'r': r, 'at': now().strftime('%m-%d'), 'src': '한국투자 당일환율', 'ts': time.time()}; return
    except Exception as e: log('원달러(한국투자) 실패', type(e).__name__)
    if S.fx and time.time() - S.fx.get('ts', time.time()) > 6 * 3600: S.fx = None


# ───────────────────────── 세계 지수(2026-12-10 사용자 "전세계 지수도 추가") ─────────────────────────
#   15초마다, 칸에 들어 있는 것만(사용자 선택). 야후 spark(여러 기호 한 번) → 안 되면 chart(한 기호씩) → 두 바퀴 넘게 안 되면 한국투자 해외지수(되는 것만).
#   장 상태는 거래소 시간표(야후 currentTradingPeriod)와 마지막 체결 시각으로, '늦은 값'은 열린 장에서 마지막 체결이 8분 넘게 지난 값(거래소 15분 지연 등)으로 표시.
#   그 나라 장이 닫혀 있으면 지수 선물(있는 것: S&P·다우·나스닥100·러셀·닛케이)을 함께 보낸다(사용자 선택 '지수 + 선물 함께'). 목표가 알림은 지수 값 기준.
YUA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36', 'Accept': 'application/json,text/plain,*/*'}


def gl_parse(m, t_now):
    """야후 메타 → {p, b, r, gs 장 상태, lt 현지 시각, t 한국 시각, dl 늦은 분}"""
    p = fnum(m.get('regularMarketPrice')); b = fnum(m.get('chartPreviousClose')) or fnum(m.get('previousClose'))
    ts = m.get('regularMarketTime'); off = int(m.get('gmtoffset') or 0); ctp = m.get('currentTradingPeriod') or {}
    inn = lambda x: bool(x) and (x.get('start') or 0) <= t_now < (x.get('end') or 0)
    lag = (t_now - ts) if ts else None
    if inn(ctp.get('regular')) and lag is not None and lag < 3600: gs = 'open'
    elif inn(ctp.get('pre')): gs = 'pre'
    elif inn(ctp.get('post')): gs = 'post'
    else: gs = 'closed'
    dl = int(round(lag / 300) * 5) if gs == 'open' and lag is not None and 480 <= lag < 2400 else 0
    r = round((p / b - 1) * 100, 3) if p and b else fnum(m.get('regularMarketChangePercent'))
    return {'p': p, 'b': b, 'r': r, 'gs': gs, 'dl': dl,
            'lt': datetime.fromtimestamp(ts, timezone(timedelta(seconds=off))).strftime('%H:%M') if ts else None,
            't': datetime.fromtimestamp(ts, KST).strftime('%H:%M') if ts else None}


def gl_fetch(syms):
    """야후 — spark 20개씩, 빠진 것은 chart 로 한 기호씩(한 바퀴 12개까지). {기호: 메타}"""
    out = {}
    for i in range(0, len(syms), 20):
        part = syms[i:i + 20]
        try:
            url = 'https://query1.finance.yahoo.com/v7/finance/spark?' + urllib.parse.urlencode({'symbols': ','.join(part), 'range': '1d', 'interval': '5m'})
            j = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=YUA), timeout=8).read())
            for r_ in (j.get('spark') or {}).get('result') or []:
                m = ((r_.get('response') or [{}])[0] or {}).get('meta') or {}
                if r_.get('symbol') and fnum(m.get('regularMarketPrice')): out[r_['symbol']] = m
        except Exception as e: log('세계 지수(야후 spark) 실패', type(e).__name__)
    for s_ in [x for x in syms if x not in out][:12]:
        try:
            url = f'https://query2.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s_)}?interval=5m&range=1d'
            m = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=YUA), timeout=8).read())['chart']['result'][0]['meta']
            if fnum(m.get('regularMarketPrice')): m['_src'] = 'chart'; out[s_] = m
        except Exception: pass
    return out


def gl_vals(key, have, t_now):
    """칸 하나 값 — 지수 + (있으면) 선물"""
    nm, y, fy, fn, city, unit, _kc = GL[key]; m = have.get(y)
    if not m: return None
    x = gl_parse(m, t_now)
    v = {'p': x['p'], 'b': x['b'], 'r': x['r'], 'gs': x['gs'], 'gt': f"{city} {x['lt']}" if x['lt'] else None, 't': x['t'], 'dl': x['dl'],
         'src': '야후' + (' chart' if m.get('_src') else '')}
    if unit == '%' and x['p'] is not None and x['b'] is not None: v['bp'] = round((x['p'] - x['b']) * 100, 1)     # 금리는 bp 변화도
    fm = have.get(fy) if fy else None
    if fm:
        f_ = gl_parse(fm, t_now); v['gf'] = {'n': fn, 'p': f_['p'], 'r': f_['r'], 'gs': f_['gs'], 't': f_['t'], 'dl': f_['dl']}
    return v


def gl_kis(kk, keys):
    """야후가 두 바퀴 넘게 안 될 때 — 한국투자 해외지수 분봉의 지금 값(되는 지수만, 장 상태는 모름)"""
    n = 0
    for key in keys:
        kc = GL[key][6]
        if not kc: continue
        try:
            r = kk.get(OQ + 'inquire-time-indexchartprice', 'FHKST03030200', {'FID_COND_MRKT_DIV_CODE': 'N', 'FID_INPUT_ISCD': kc, 'FID_HOUR_CLS_CODE': '0', 'FID_PW_DATA_INCU_YN': 'Y'}, tries=1)
            o1 = r.get('output1') or {}; b2 = r.get('output2') or []; p = fnum(o1.get('ovrs_nmix_prpr')); b = fnum(o1.get('ovrs_nmix_prdy_clpr'))
            if not p: continue
            hh = str((b2[0] if b2 else {}).get('stck_cntg_hour') or '')
            setq(key, {'p': p, 'b': b, 'r': round((p / b - 1) * 100, 3) if b else fnum(o1.get('prdy_ctrt')), 'gs': 'unk', 'dl': 0,
                       'gt': f'{GL[key][4]} {hh[:2]}:{hh[2:4]}' if len(hh) >= 4 else None, 'src': '한국투자 해외지수'}); n += 1
        except Exception as e: log('세계 지수(한국투자) 실패', key, type(e).__name__)
    return n


def gl_loop(A):
    """세계 지수 — 15초마다(칸에 들어 있는 것만, 이 작업이 보내는 동안)"""
    last = 0.0; sigs = {}; fails = 0; kk = None
    while not S.stop:
        time.sleep(1)
        if not S.started or S.newer is not None or time.time() - last < 15: continue
        last = time.time()
        try:
            with S.lock: keys = sorted(k_ for k_ in S.specials if k_ in GL)
            if not keys: continue
            syms = []
            for k_ in keys:
                for s_ in GL[k_][1:3]:
                    if s_ and s_ not in syms: syms.append(s_)
            t = time.time(); have = gl_fetch(syms); got = 0
            for key in keys:
                v = gl_vals(key, have, t)
                if not v: continue
                got += 1; sig = json.dumps(v, sort_keys=True, ensure_ascii=False)
                if sig != sigs.get(key): sigs[key] = sig; setq(key, v)
            miss = [k_ for k_ in keys if GL[k_][1] not in have]
            if got: S.feeds['gl'] = t
            S.cad['gl'] = 15; S.cad['gl_miss'] = len(miss) or None
            fails = fails + 1 if miss else 0
            if miss and fails >= 2:
                try:
                    kk = kk or KIS(gap=1.0)
                    if gl_kis(kk, miss): S.feeds['gl'] = time.time()
                except Exception as e: log('세계 지수 한국투자 대신 받기 실패', type(e).__name__)
        except Exception as e: log('세계 지수 실 오류', type(e).__name__, str(e)[:120])


def add_pts(key, pairs, ss=None):
    """(분, 값) 여럿을 오늘 선에 넣는다(이미 있는 분은 그대로). 선이 없으면 아무것도 안 함"""
    n = 0
    with S.lock:
        s = S.ser.get(key)
        if not s or (ss and s.get('ss') != ss): return 0
        for mm, p in pairs:
            if p and s['x0'] <= mm <= s['x1'] + 1 and mm not in s['pts']: s['pts'][mm] = p; n += 1
    if n: S.sa_now = True
    return n


def fut_bars(k, code, night, sess_d, hh):
    """선물 1분봉 한 쪽(끝 시각 hh 부터 거슬러 약 100개) → [(분, 값)], 가장 이른 'HHMMSS', 응답 정상 여부. 야간은 자정 뒤를 24시 넘김으로 적는다"""
    r = k.get(FQ + 'inquire-time-fuopchartprice', 'FHKIF03020200', {'FID_COND_MRKT_DIV_CODE': 'CM' if night else 'F', 'FID_INPUT_ISCD': code, 'FID_HOUR_CLS_CODE': '60',
                                                                   'FID_PW_DATA_INCU_YN': 'Y', 'FID_FAKE_TICK_INCU_YN': 'N', 'FID_INPUT_DATE_1': sess_d.strftime('%Y%m%d'), 'FID_INPUT_HOUR_1': hh}, tries=1)
    ok = r.get('rt_cd') == '0'; out = []; first = None
    for x in r.get('output2') or []:
        if not isinstance(x, dict) or x.get('stck_bsop_date') != sess_d.strftime('%Y%m%d') or not x.get('stck_cntg_hour'): continue
        h = x['stck_cntg_hour']; hr = int(h[:2]); d = sess_d + timedelta(days=1) if hr >= 24 else sess_d
        mm = at_min(d, f'{hr % 24:02d}:{h[2:4]}'); out.append((mm, fnum(x.get('futs_prpr'))))
        first = h if first is None or h < first else first
    return out, first, ok


def us_bars(k, sym, ex='NAS', nmin='10'):
    """미국 분봉 120개(한국 시각). 10분봉이면 최근 20시간 넘게 — 프리·정규·애프터·주간거래 봉이 다 옴(2026-12-10 시험: AAPL·SPY(아멕스)·BRK/B·TSM(뉴욕))"""
    r = k.get(OQ + 'inquire-time-itemchartprice', 'HHDFS76950200', {'AUTH': '', 'EXCD': ex, 'SYMB': sym, 'NMIN': nmin, 'PINC': '1', 'NEXT': '', 'NREC': '120', 'FILL': '', 'KEYB': ''}, tries=1)
    out = []
    for x in r.get('output2') or []:
        ky, kh, p = x.get('kymd', ''), x.get('khms', ''), fnum(x.get('last'))
        if p and len(ky) == 8 and len(kh) >= 4:
            out.append((int(datetime(int(ky[:4]), int(ky[4:6]), int(ky[6:]), int(kh[:2]), int(kh[2:4]), tzinfo=KST).timestamp() // 60), p))
    return out, r.get('rt_cd') == '0'


def us_fill_pick(sp, done):
    """미국 칸 선 앞부분을 채울 다음 종목 — (열쇠, 기호, 거래소, 첫 분) 또는 None.
    앞부분이 이미 있으면(작업을 넘겨받으며 중계에서 선을 받음) done 에 넣고 건너뜀 · 선이 아직 없으면 다음 차례에"""
    for key in [u for u in US_SYM if u in sp] + sorted(x for x in sp if str(x).startswith('U_')):
        if key in done or not (S.q.get(key) or {}).get('p'): continue
        with S.lock:
            s = S.ser.get(key); first = min(s['pts']) if s and s['pts'] else None; x0 = s['x0'] if s else None
        if first is None: continue
        sym, ex = us_route(key)
        if not ex or first <= x0 + 30: done.add(key); continue
        return key, sym, ex, first
    return None


# ───────────────────────── 조회 일꾼(따로 도는 실 하나) ─────────────────────────
def rest_loop(k, A, H):
    last = {'q': 0.0, 'idx': 0.0, 'fob': 0.0, 'us': 0.0, 'bf': 0.0}
    due = {}; est_done = {}; fin_done = {}; bf_q = []; bf_seen = set(); err_hist = []; bf_try = {}
    bf_fut = {}; us_done = set()      # 선물 세션별 앞부분 채우기 상태 · 미국 선 앞부분을 채웠거나 이미 있던 종목
    usref = {}            # 밤 미국 기준가(한국투자 base) — 등락은 base 대비
    while not S.stop:
        if not S.started: time.sleep(0.3); continue
        n = now(); m = hmn(n); t = time.time(); d = n.date()
        # 한도 초과가 1분에 3번 넘게 늘면 5분 동안 느리게(다른 실시간 수집에 양보)
        err_hist.append((t, k.errors)); err_hist = [x for x in err_hist if t - x[0] <= 60]
        if err_hist and k.errors - err_hist[0][1] >= 3 and t > S.slow_until: S.slow_until = t + 300; log('한도 초과가 늘어 5분 동안 느리게')
        slow = t < S.slow_until; k.gap = 0.6 if slow else 0.4; S.q_every = 4.5 if slow else 3.0
        with S.lock: stocks = list(S.stocks); top = set(S.top); sp = set(S.specials)
        trade = kr_trading(d, H)
        day_on = A.mode == 'day' and trade and 8 * 60 <= m < 20 * 60 + 1
        # 1) 종목 시세(가격·호가 합) — 3초
        if day_on and stocks and t - last['q'] >= S.q_every:
            gap = t - last['q'] if last['q'] else None; last['q'] = t
            qs, S.q_rot = quote_set(stocks, S.q_rot)
            res, bad = do_quotes(k, qs)
            for c, v in res.items():
                a, dd, a1, b1 = v.pop('a'), v.pop('d'), v.pop('a1'), v.pop('b1')
                setq(c, v, 'r'); set_ob(c, a, dd, a1, b1, 'r'); put_pt(c, v['p'], v.get('b'))
            S.cad['q'] = round(gap, 1) if gap else None; S.cad['q_bad'] = bad
            S.cad['q_rest'] = round(math.ceil((len(stocks) - 60) / 60) * (gap or S.q_every), 0) if len(stocks) > 120 else None   # 61번째부터 한 바퀴 도는 데 걸리는 초
            if any(c not in bf_seen for c in stocks):           # 새로 들어온 종목 — 오늘 선이 비었으면 앞부분 채우기 줄에
                for c in stocks:
                    if c in bf_seen: continue
                    bf_seen.add(c)
                    s = S.ser.get(c); first = min(s['pts']) if s and s['pts'] else None
                    if first is None or first > at_min(d, '08:00') + 15 and int(time.time() // 60) - first < 600: bf_q.append(c)
            continue
        # 2) 지수 시장 전체 호가 잔량(+값) — 6초
        idx = [x for x in ('KOSPI', 'KOSDAQ', 'K200') if x in sp]
        if A.mode == 'day' and trade and idx and 8 * 60 + 59 <= m < 15 * 60 + 46 and t - last['idx'] >= 10:     # 시장 전체 호가 잔량은 천천히 바뀜 — 10초(같은 키 아끼기)
            last['idx'] = t
            for key in idx:
                v = do_index(k, key)
                if not v: continue
                a, dd = v.pop('a'), v.pop('d')
                o = S.q.get(key) or {}
                if time.time() - o.get('tf', 0) > 8: setq(key, v, 'r'); put_pt(key, v['p'], v.get('b'))     # 돈의 흐름 값이 8초 넘게 안 오면 이 값으로
                else: setq(key, {kk: v[kk] for kk in ('o', 'h', 'l', 'up', 'dn', 'm') if v.get(kk) is not None})
                set_ob(key, a, dd, src='r')
            S.cad['idx'] = 10; continue
        # 3) 선물 호가 — 주간은 웹소켓이 10초 넘게 안 줄 때만 3초, 야간(18:00~06:00)은 5초
        if 'K200F' in sp:
            fo = S.q.get('K200F') or {}
            night = (m >= 18 * 60 or m < 6 * 60 + 1)
            dayf = trade and 8 * 60 + 45 <= m < 15 * 60 + 46 and A.mode == 'day'
            need = (dayf and not (fo.get('obs') == 'w' and time.time() - fo.get('ta', 0) < 10)) or night
            if need and t - last['fob'] >= (5 if night else 3):
                last['fob'] = t
                code = fo.get('code') if night and fo.get('code') else front_code()[0]
                v = do_fut_ob(k, code, 'CM' if night else 'F')
                if v: set_ob('K200F', v['a'], v['d'], v.get('a1'), v.get('b1'), 'r', v.get('tob'))
                S.cad['fob'] = 5 if night else 3; continue
        # 3-2) 주식선물 칸(2026-12-28 사용자 "주식선물 종목도 추가") — 실시간(모의 ★ 칸·실전 넘겨받기)이 20초 넘게 없는 칸만 한국투자 조회(실전 키):
        #      장중(08:45~15:46) 칸마다 15~30초(호가 합은 두 번에 한 번), 장 밖·쉬는 날은 처음 한 번 뒤 10분. 한 번에 한 건 — 다른 조회 사이에 끼움
        zk = [c for c in sorted(sp) if is_zf(c)]
        if zk and t - last.get('zf', 0) >= 2.0:
            lw = trade and 8 * 60 + 45 <= m < 15 * 60 + 46
            key = zf_rest_pick(zk, t, lw)
            if key:
                last['zf'] = t
                try: zf_rest(k, key, lw, d)
                except Exception as e: ZF['rest_bad'] += 1; log('주식선물 칸 조회 오류', key, type(e).__name__, str(e)[:60])
                S.cad['zf'] = len(zk); continue
        # 4) 미국 — 모든 미국 칸의 값+호가를 한국투자 현재가 한 곳에서(2026-12-11: usx 1분봉과 번갈아 덮어쓰던 것 없앰 — HTS 현재가와 같은 값).
        #    2026-12-10: 야간 세션(한국 낮 11:00~18:00, 여름 10:00~17:00)에는 대체거래소(BAQ) 호가 — 그 세션 체결이 아직 없으면 값은 나스닥 쪽 마지막 체결(애프터마켓)
        #    2026-12-10 사용자 "미국 종목 추가": 칸에 넣은 미국 종목(U_ 코드) 전부 — 한 번에 6개씩 돌아가며, 한 바퀴 = 밤 5초·낮 10초(한국 08~18시),
        #    많으면 밤 0.5초·낮 1초 × 종목 수로 자동으로 늘림(한국 낮에는 국내 종목 몫을 남기려고 더 느리게). S.cad['us'] = 한 바퀴 초.
        us = [(x, x, 'NAS') for x in US_SYM if x in sp] + [(c,) + us_route(c) for c in sorted(sp) if str(c).startswith('U_')]
        if us:
            # 2026-12-18 사용자 "운영 되는 기준에 맞춰서 실시간 반영, 표시": 한국투자 기준 세션에 맞춘 바퀴 — 쉬는 시간·휴장은 값이 안 바뀌어 30초,
            #   주간거래(한국 낮 10:00~18:00)도 미국 칸이 6개 이하이고 조회가 밀리지 않으면 밤처럼 5초(재 보니 조회 1.3건/초 · 한도 2.5건/초 — 4종목 5초면 +0.4건/초)
            try: ust_ = USS.kis_stage()[0]
            except Exception: ust_ = None
            dayk = 8 <= now().hour < 18
            base = 30 if ust_ in ('pause', 'closed') else 5 if (not dayk or (ust_ == 'overnight' and len(us) <= 6 and time.time() >= S.slow_until)) else 10
            rot = max(base, len(us) * (1.0 if dayk else 0.5)); step = rot * min(1.0, 6 / len(us))
            if t - last['us'] >= step:
                last['us'] = t
                i0 = S.us_i % len(us); chunk = (us + us)[i0:i0 + min(6, len(us))]; S.us_i = i0 + len(chunk)
                us_round(k, chunk, None, usref)
                S.cad['us'] = round(rot); S.cad['usn'] = len(us)
                if any(x[0] in ADR for x in chunk) and t - last.get('fx', 0) >= 60: last['fx'] = t; do_fx(k)
                continue
        # 5) 외국계 창구·프로그램 — 위쪽 40칸 90초, 나머지 300초(느릴 때 2배)
        if day_on and stocks:
            best = None
            for c in stocks:
                iv = (90 if c in top else 300) * (2 if slow else 1)
                for part in ('fg', 'pg'):
                    dt_ = due.get((c, part), 0)
                    if dt_ <= t and (best is None or dt_ < best[0]): best = (dt_, c, part, iv)
            if best:
                _, c, part, iv = best; due[(c, part)] = t + iv
                set_inv(c, part, do_member(k, c) if part == 'fg' else do_prog(k, c)); continue
        # 6) 외국인·기관 가집계 — 거래소가 고친 시각 뒤 한 바퀴(작업 시작 때 이미 지났으면 바로)
        if day_on and stocks and m >= 9 * 60 + 31:
            slot = max([i for i, h in enumerate(EST_AT) if m >= int(h[:2]) * 60 + int(h[3:])], default=-1)
            if slot >= 0:
                done = est_done.setdefault(slot, set()); todo = [c for c in stocks if c not in done]
                if todo:
                    c = todo[0]; done.add(c); set_inv(c, 'es', do_est(k, c))
                    if len(done) == len(stocks): S.est_last = EST_AT[slot]
                    continue
        # 7) 장 마감 뒤 확정 투자자별
        if A.mode == 'day' and trade and stocks and m >= 15 * 60 + 45:
            slot = max([i for i, h in enumerate(FIN_AT) if m >= int(h[:2]) * 60 + int(h[3:])], default=-1)
            if slot >= 0:
                done = fin_done.setdefault(slot, set())
                todo = [c for c in stocks if c not in done and not (S.inv.get(c) or {}).get('fn')]
                if todo:
                    c = todo[0]; done.add(c); set_inv(c, 'fn', do_fin(k, c, d.strftime('%Y%m%d')))
                    S.fin_last = FIN_AT[slot]; continue
        # 8a) 선물 오늘 선 앞부분(세션마다 한 번, 약 100분씩 거슬러) — 주간 08:45~ · 야간 18:00~
        fo = S.q.get('K200F') or {}
        if 'K200F' in sp and fo.get('p') and t - last['bf'] >= 2:
            night = fo.get('ss') == 'night'
            sd = ((n - timedelta(days=1)).date() if n.hour < 12 else n.date()) if night else d
            sk = ('n' if night else 'd', sd.isoformat()); stt = bf_fut.setdefault(sk, {'hh': None, 'tries': 0, 'done': False})
            if not stt['done'] and (night or (trade and m >= 8 * 60 + 46)):
                last['bf'] = t
                code = fo.get('code') or front_code()[0]
                if stt['hh']: hh = stt['hh']
                elif night: hh = '300000' if 6 <= n.hour < 18 else f'{(n.hour + 24) if n.hour < 12 else n.hour:02d}{n.minute:02d}00'
                else: hh = '154600' if m >= 15 * 60 + 46 else f'{n.hour:02d}{n.minute:02d}00'
                rows, first, ok = fut_bars(k, code, night, sd, hh)
                add_pts('K200F', rows, 'night' if night else 'day')
                if not ok: stt['tries'] += 1; stt['done'] = stt['tries'] >= 3
                elif not rows or not first or first <= ('180100' if night else '084600') or first == stt['hh']: stt['done'] = True
                else: stt['hh'] = first
                continue
        # 8b) 미국 칸 선 앞부분(종목마다 한 번, 2026-12-10 사용자 "미국 종목 추가" · 오늘 흐름 미니 차트) — 칸을 막 넣으면 선이 그때부터라
        #     10분봉 120개 한 번으로 최근 20시간을 채움(있는 분은 그대로, 첫 점보다 앞쪽만). 앞부분이 이미 있으면 부르지 않음
        pk = us_fill_pick(sp, us_done) if t - last['bf'] >= 2 else None
        if pk:
            key, sym, ex, first = pk; last['bf'] = t; rows, ok = us_bars(k, sym, ex)
            add_pts(key, [(mm, p) for mm, p in rows if mm < first])
            if ok or bf_try.get(key, 0) >= 2: us_done.add(key)
            else: bf_try[key] = bf_try.get(key, 0) + 1
            continue
        # 8) 오늘 선 앞부분 채우기(새로 넣은 종목) — 2초에 한 번, 30분씩 거슬러.
        #    정규장(09:00~15:30)은 KRX(J), 그 밖은 넥스트레이드(NX)·거래 있는 분만 — 2026-12-09 시험: 넥스트레이드에 없는 종목·ETF 는 통합(UN) 분봉이 기준가·거래량 0 으로 채워져 옴
        if day_on and bf_q and t - last['bf'] >= 2:
            last['bf'] = t; c = bf_q[0]
            s = S.ser.get(c); first = min(s['pts']) if s and s['pts'] else int(time.time() // 60)
            start = at_min(d, '08:00')
            if first <= start + 1 or c not in stocks: bf_q.pop(0); continue
            st_ = bf_try.setdefault(('h', c), {'hh': None, 'nx_left': 1})
            hh = st_['hh'] or datetime.fromtimestamp(first * 60, KST).strftime('%H%M%S')
            mkt = 'J' if '090000' < hh <= '153000' else 'NX'
            if hh > '153000' and first > at_min(d, '15:30'): mkt = 'NX'
            r = k.get(Q + 'inquire-time-itemchartprice', 'FHKST03010200', {'FID_ETC_CLS_CODE': '', 'FID_COND_MRKT_DIV_CODE': mkt, 'FID_INPUT_ISCD': c, 'FID_INPUT_HOUR_1': hh, 'FID_PW_DATA_INCU_YN': 'N'}, tries=1)
            if r.get('rt_cd') != '0':                   # 한도 초과 등 잠깐 실패 — 뒤로 보내 다시(세 번까지)
                bf_try[c] = bf_try.get(c, 0) + 1; bf_q.pop(0)
                if bf_try[c] < 3: bf_q.append(c)
                continue
            rows = [x for x in (r.get('output2') or []) if isinstance(x, dict) and x.get('stck_bsop_date') == d.strftime('%Y%m%d') and x.get('stck_cntg_hour')
                    and (mkt == 'J' or (fnum(x.get('cntg_vol')) or 0) > 0)]
            pairs = [(at_min(d, f"{x['stck_cntg_hour'][:2]}:{x['stck_cntg_hour'][2:4]}"), fnum(x.get('stck_prpr'))) for x in rows]
            add_pts(c, pairs)
            low = min((x['stck_cntg_hour'] for x in (r.get('output2') or []) if isinstance(x, dict) and x.get('stck_bsop_date') == d.strftime('%Y%m%d') and x.get('stck_cntg_hour')), default=None)
            if mkt == 'J' and (low is None or low <= '090100'):
                st_['hh'] = '090000'                    # 정규장 다 채움 → 08:00~09:00 넥스트레이드 한 번 시도
                if st_['nx_left'] <= 0: bf_q.pop(0)
                else: st_['nx_left'] -= 1
            elif mkt == 'NX' and (low is None or low <= '080100' or not rows):
                if hh > '153000': st_['hh'] = '153000'  # 저녁 → 정규장으로 넘어감
                else: bf_q.pop(0)
            elif low and low != hh: st_['hh'] = low
            else: bf_q.pop(0)
            continue
        # 9) 입출강도 세력 기준('p')용 전 한 달 하루 평균 거래대금 — 통합 체결을 받는 종목만, 하루 한 번(3초에 한 번 부름)
        if day_on and t - last.get('adv', 0.0) >= 3:
            c = XB.adv_need(d)
            if c:
                last['adv'] = t
                try: XB.adv_fetch(k, c, d)
                except Exception as e: log('평균 거래대금 받기 오류', c, type(e).__name__)
                continue
        # 10) 선물 세력 기준('p')용 전 한 달 하루 평균 거래대금 — 세션(주간·야간)마다 하루 한 번(30초에 한 번까지, 세 번까지)
        if FB.ok and A.mode in ('day', 'night') and t - last.get('fadv', 0.0) >= 30:
            last['fadv'] = t; ss_ = FB.adv_need(d)
            if ss_:
                try: FB.adv_fetch(k, ss_, d)
                except Exception as e: log('선물 평균 거래대금 받기 오류', ss_, type(e).__name__)
                continue
        time.sleep(0.25)


# ───────────────────────── X-Ray 검증 기록(2026-12-11 사용자 선택 "관심 100칸 접속에 얹기") ─────────────────────────
# 키움 [1401] X-Ray 현재가의 세력분포·입출·강도 신호가 뒤 주가 방향을 맞히는지 검증하려고, 고정한 검증 종목(xray/codes.json, 10개)의
# KRX 호가 10단계(H0STASP0)·체결(H0STCNT0)을 이 작업의 모의 키 웹소켓에 남는 등록 칸으로 더 받아 적는다(정규장 08:59~15:31만).
#   · 판의 칸(위쪽 40칸 통합 호가·선물 호가)이 늘 먼저 — 41칸이 모자라면 목록 뒤 종목부터 뺀다. 한국투자 조회 호출은 늘지 않는다.
#   · 판 표시값(set_ob)에는 쓰지 않는다(판은 통합 호가 H0UNASP0 만 씀). 받은 값은 추정 없이 그대로 적고, 계산·채점은 xray/ 가 장 마감 뒤에 한다.
# 기록(--out/xr/날짜_작업.csv, 저장 단계가 gzip 해 xray-data 가지 rec/날짜/ 로 올림) — 받은 순서대로 한 줄씩:
#   F,받은ms,코드,시각,시간구분,누적거래량,총매도잔량,총매수잔량,a1:가격:잔량;...;b10:가격:잔량   (종목의 첫 호가·60초마다 — 10단계 전부)
#   A,받은ms,코드,시각,시간구분,누적거래량,총매도잔량,총매수잔량,바뀐 단계만(a3:가격:잔량;b1:가격:잔량)
#   T,받은ms,코드,시각,체결가,체결량,누적거래량,체결구분(1 매수·5 매도),매도1호가,매수1호가,체결강도
#   R,받은ms,TR,원문 필드(^) — 종목·TR 마다 처음 2줄(필드 자리 확인용)
XR_FILE = os.path.join(ROOT, 'xray', 'codes.json')


class XRRec:
    def __init__(self):
        self.codes, self.set, self.f, self.path = [], set(), None, None
        self.last, self.full_at, self.raw_n = {}, {}, {}
        self.n = {'F': 0, 'A': 0, 'T': 0}; self.t_flush = time.time(); self.err = 0

    def load(self):
        try:
            j = json.load(open(XR_FILE, encoding='utf-8')); self.codes = [str(x['code']) for x in (j.get('stocks') or [])][:12]
            end = str(j.get('end') or '')
            if end and f'{now():%Y-%m-%d}' > end: log('X-Ray 검증 기간 끝(' + end + ', 사용자 "검증은 3일간만") — 기록·등록 안 함'); self.codes = []   # 2026-12-13
        except Exception as e: log('X-Ray 검증 종목을 못 읽음 — 기록 안 함', type(e).__name__); self.codes = []
        self.set = set(self.codes)

    def open(self, out):
        if not out or not self.codes: return
        try:
            d = os.path.join(out, 'xr'); os.makedirs(d, exist_ok=True)
            self.path = os.path.join(d, f'{now():%Y-%m-%d}_{JOB_ID}.csv'); self.f = open(self.path, 'a', encoding='utf-8')
            log('X-Ray 검증 기록 준비', len(self.codes), '종목 →', self.path)
        except Exception as e: log('X-Ray 검증 기록 파일을 못 엶', type(e).__name__); self.f = None

    def subs(self, m, room):
        """정규장(08:59~15:31)에만, 남는 칸(room) 안에서 종목마다 호가·체결 두 칸씩"""
        if not self.f or not (8 * 60 + 59 <= m < 15 * 60 + 31): return []
        out = []
        for c in self.codes:
            if room < 2: break
            out += [('H0STASP0', c), ('H0STCNT0', c)]; room -= 2
        return out

    def _w(self, line):
        try: self.f.write(line + '\n')
        except Exception: self.err += 1

    def on(self, tr, r):
        if not self.f: return
        ms = int((time.time() + 9 * 3600) % 86400 * 1000)
        key = (tr, r[0])
        if self.raw_n.get(key, 0) < 2: self.raw_n[key] = self.raw_n.get(key, 0) + 1; self._w(f'R,{ms},{tr},' + '^'.join(r))
        if tr == 'H0STASP0' and len(r) > 53:
            c = r[0]; lv = [(f'a{i + 1}', r[3 + i], r[23 + i]) for i in range(10)] + [(f'b{i + 1}', r[13 + i], r[33 + i]) for i in range(10)]
            head = f'{ms},{c},{r[1]},{r[2]},{r[53]},{r[43]},{r[44]}'
            prev = self.last.get(c); full = prev is None or time.time() - self.full_at.get(c, 0) > 60
            if full:
                self._w('F,' + head + ',' + ';'.join(f'{k}:{p}:{q}' for k, p, q in lv)); self.full_at[c] = time.time(); self.n['F'] += 1
            else:
                ch = [f'{k}:{p}:{q}' for (k, p, q), (_, p0, q0) in zip(lv, prev) if p != p0 or q != q0]
                self._w('A,' + head + ',' + ';'.join(ch)); self.n['A'] += 1
            self.last[c] = lv
        elif tr == 'H0STCNT0' and len(r) > 21:
            self._w(f'T,{ms},{r[0]},{r[1]},{r[2]},{r[12]},{r[13]},{r[21]},{r[10]},{r[11]},{r[18]}'); self.n['T'] += 1
        if time.time() - self.t_flush > 2:
            self.t_flush = time.time()
            try: self.f.flush()
            except Exception: self.err += 1

    def close(self):
        if self.f:
            try: self.f.close()
            except Exception: pass
            log('X-Ray 검증 기록 끝', self.n, '· 쓰기 오류', self.err, '·', self.path); self.f = None


XR = XRRec()


# ───────────────────────── ★ 종목 통합·시간외 기록(2026-12-13 사용자 "시간외 nxt 도 자료를 수집할수있나?" → "수집") ─────────────────────────
# 판이 이미 받는 ★ 종목 통합(KRX+넥스트레이드) 호가(H0UNASP0)·체결(H0UNCNT0)을 08:00~20:00 그대로 적고, 15:40~18:00 은 KRX 시간외(장후 종가·단일가)
# 호가(H0STOAA0)·체결(H0STOUP0)을 남는 칸(X-Ray 검증 기록이 15:31 에 비운 칸)으로 더 받아 적는다. 판 표시값·입출강도·X-Ray 검증 기록에는 손대지 않는다.
# 기록(--out/un/un_날짜_작업_시.csv — 한 시간마다 새 파일, 저장 단계가 gzip 해 이달 기록 묶음(GitHub 릴리스 rtrec-YYYY-MM)에 올림. 저장소 크기를 키우지 않게):
#   F·A·T 줄 = X-Ray 검증 기록과 같은 모양(xray/flowstudy.load 가 그대로 읽음) — 다만 통합 값. T 끝에 시간구분·장운영구분·시장구분을 덧붙임
#   OA,받은ms,코드,시각,시간구분,누적거래량,총매도잔량,총매수잔량,시간외총매도잔량,시간외총매수잔량,예상체결가,예상체결량,예상거래량,a1:가격:잔량;…;b9:가격:잔량 (시간외 호가 9단계 — 바뀔 때마다 전부)
#   OT,받은ms,코드,시각,체결가,체결량,누적거래량,체결구분,매도1호가,매수1호가,체결강도 (시간외 체결)
#   R,받은ms,TR,원문 필드(^) — 파일마다 종목·TR 처음 2줄(필드 자리 확인용)
OT_USE = False     # 2026-12-15 끔: 모의 접속은 H0STOAA0·H0STOUP0 등록은 받지만(SUBSCRIBE SUCCESS) 글을 한 줄도 안 보냄(12/14·12/15 15:40~16:20 0줄) — 20칸만 차지. 실전 접속은 지금판이 씀
OT_ON = (15 * 60 + 39, 18 * 60 + 1)                                    # 시간외 칸을 쓰는 때(분) — 장후 시간외 종가 15:40~16:00 · 단일가 16:00~18:00


class UNRec:
    def __init__(self):
        self.dir, self.f, self.key, self.path = None, None, None, None
        self.last, self.full_at, self.raw_n = {}, {}, {}
        self.n = {'F': 0, 'A': 0, 'T': 0, 'OA': 0, 'OT': 0}; self.t_flush = time.time(); self.err = 0; self.files = 0

    def open(self, out):
        if not out: return
        try: self.dir = os.path.join(out, 'un'); os.makedirs(self.dir, exist_ok=True); log('★ 종목 통합·시간외 기록 준비 →', self.dir)
        except Exception as e: log('통합·시간외 기록 폴더를 못 만듦', type(e).__name__); self.dir = None

    def _file(self):
        n = now(); key = f'un_{n:%Y-%m-%d}_{JOB_ID}_{n:%H}'
        if key != self.key:
            if self.f:
                try: self.f.close()
                except Exception: pass
            self.f = None; self.key = key; self.last, self.full_at, self.raw_n = {}, {}, {}      # 파일마다 처음은 전부(F) — 한 시간 파일만으로도 읽히게
            try: self.path = os.path.join(self.dir, key + '.csv'); self.f = open(self.path, 'a', encoding='utf-8'); self.files += 1
            except Exception: self.err += 1
        return self.f

    def _w(self, line):
        f = self._file()
        if f is None: return
        try: f.write(line + '\n')
        except Exception: self.err += 1

    def on(self, tr, r):
        if not self.dir or not r: return
        try:
            ms = int((time.time() + 9 * 3600) % 86400 * 1000); c = r[0]
            self._file(); key = (tr, c)
            if self.raw_n.get(key, 0) < 2: self.raw_n[key] = self.raw_n.get(key, 0) + 1; self._w(f'R,{ms},{tr},' + '^'.join(r))
            k_ = {'H0STASP0': 'H0UNASP0', 'H0STCNT0': 'H0UNCNT0'}.get(tr, tr)      # 넥스트레이드에 없는 종목은 KRX 값이 곧 통합 값 — 같은 줄 모양(R 줄에는 받은 TR 그대로)
            if k_ == 'H0UNASP0' and len(r) > 53:
                lv = [(f'a{i + 1}', r[3 + i], r[23 + i]) for i in range(10)] + [(f'b{i + 1}', r[13 + i], r[33 + i]) for i in range(10)]
                head = f'{ms},{c},{r[1]},{r[2]},{r[53]},{r[43]},{r[44]}'
                prev = self.last.get(c)
                if prev is None or time.time() - self.full_at.get(c, 0) > 60:
                    self._w('F,' + head + ',' + ';'.join(f'{k}:{p}:{q}' for k, p, q in lv)); self.full_at[c] = time.time(); self.n['F'] += 1
                else:
                    self._w('A,' + head + ',' + ';'.join(f'{k}:{p}:{q}' for (k, p, q), (_, p0, q0) in zip(lv, prev) if p != p0 or q != q0)); self.n['A'] += 1
                self.last[c] = lv
            elif k_ == 'H0UNCNT0' and len(r) > 21:
                ext = ','.join(r[i] if len(r) > i else '' for i in (43, 44, 46))
                self._w(f'T,{ms},{c},{r[1]},{r[2]},{r[12]},{r[13]},{r[21]},{r[10]},{r[11]},{r[18]},{ext}'); self.n['T'] += 1
            elif tr == 'H0STOAA0' and len(r) > 49:
                lv = ';'.join([f'a{i + 1}:{r[3 + i]}:{r[21 + i]}' for i in range(9)] + [f'b{i + 1}:{r[12 + i]}:{r[30 + i]}' for i in range(9)])
                self._w(f'OA,{ms},{c},{r[1]},{r[2]},{r[49]},{r[39]},{r[40]},{r[41]},{r[42]},{r[43]},{r[44]},{r[45]},{lv}'); self.n['OA'] += 1
            elif tr == 'H0STOUP0' and len(r) > 21:
                self._w(f'OT,{ms},{c},{r[1]},{r[2]},{r[12]},{r[13]},{r[21]},{r[10]},{r[11]},{r[18]}'); self.n['OT'] += 1
            if time.time() - self.t_flush > 2 and self.f:
                self.t_flush = time.time(); self.f.flush()
        except Exception: self.err += 1

    def close(self):
        if self.f:
            try: self.f.close()
            except Exception: pass
            self.f = None
        if self.dir: log('★ 종목 통합·시간외 기록 끝', self.n, '· 파일', self.files, '· 쓰기 오류', self.err)


UR = UNRec()


class XRLive:
    """X-Ray 실시간 계산(2026-12-11 사용자 '관심 100칸에서 볼 수 있나' → 선택: 실시간 막대 + 검증 현황 · 칸 자세히 창 · '검증 중' 표시).
    검증(xray/analyze.py)과 같은 계산을 X-Ray 기록용으로 받은 호가·체결 그대로 함: 체결은 누적 거래량으로 호가와 맞추고(체결이 늦게 오면 1.5초까지 기다림),
    세력 기준은 종목별 자동(xray/results/days.json 의 앞선 기록 5일, 없으면 그날 진입으로). 판 칸 값·다른 계산에는 손대지 않는다."""
    WAIT = 1.5
    ASP, CNT = ('H0STASP0',), ('H0STCNT0',)     # KRX 호가·체결(관심 100칸 입출강도는 통합 H0UNASP0·H0UNCNT0 — XRBoard)

    def __init__(self, clock=time.time):
        self.ok = False; self.why = '시작 전'; self.st = {}; self.tq = {}; self.bq = {}; self.rt = {}; self.day = None; self.XA = None
        self.clock = clock; self.sent_at = 0.0; self.sent = {}; self.on_minute = None

    def load(self, codes, dq=None, day=None):
        try:
            if os.path.join(ROOT, 'xray') not in sys.path: sys.path.insert(0, os.path.join(ROOT, 'xray'))
            import analyze as XA                                            # numpy 없이 Stock·sample 만 씀
            if dq is None:
                try: dq = json.load(open(os.path.join(ROOT, 'xray', 'results', 'days.json'), encoding='utf-8'))
                except Exception: dq = {}
            self.XA = XA; self.day = day or now().strftime('%Y-%m-%d'); H = XA.hist_for(dq, self.day)
            for c in codes:
                S_ = XA.Stock(c); S_.set_hist(H.get(c)); self.st[c] = S_; self.tq[c] = []; self.bq[c] = deque(); self.rt[c] = None
            self.ok = bool(self.st); self.why = '' if self.ok else '검증 종목 없음'
            log('X-Ray 실시간 계산 켬', len(self.st), '종목 · 기준', {c: (round(S_.th) if S_.th else None, S_.th_src) for c, S_ in self.st.items()})
        except Exception as e:
            self.ok = False; self.why = f'실시간 X-Ray 못 켬({type(e).__name__})'; log(self.why, str(e)[:80])

    def on(self, tr, r):
        if not self.ok or not r or r[0] not in self.st: return
        c = r[0]
        try:
            if tr in self.CNT and len(r) > 21:
                ac, px, v = fnum(r[13]), fnum(r[2]), fnum(r[12]); t = self.XA.hms(r[1])
                if None not in (ac, px, v, t): self.tq[c].append((ac, t, px, v, (r[21] or '').strip()))
            elif tr in self.ASP and len(r) > 53:
                lv = {}
                for i in range(10):
                    pa, qa, pb, qb = fnum(r[3 + i]), fnum(r[23 + i]), fnum(r[13 + i]), fnum(r[33 + i])
                    lv[('a', i + 1)] = (pa or 0.0, qa or 0.0); lv[('b', i + 1)] = (pb or 0.0, qb or 0.0)
                self.bq[c].append((self.clock(), fnum(r[53]), self.XA.hms(r[1]), (r[2] or '').strip(), lv, fnum(r[43]), fnum(r[44])))
            self.drain(c)
        except Exception as e: self.on_err(e)

    def on_err(self, e): S.ws['xr_err'] = S.ws.get('xr_err', 0) + 1; S.ws['xr_why'] = type(e).__name__

    def drain(self, c, force=False):
        """쌓인 호가를 차례로 — 그 호가의 누적 거래량까지 체결이 다 왔거나 1.5초가 지나면 처리(xray/analyze.py day_signals 와 같은 순서)"""
        XA = self.XA; S_ = self.st[c]; Q = self.bq[c]; tnow = self.clock()
        while Q:
            rt_, ac, t, hcls, lv, ta, tb = Q[0]
            T = self.tq[c]; top = max((x[0] for x in T), default=None)
            if not force and ac is not None and S_.acml is not None and ac > S_.acml and not (top is not None and top >= ac) and tnow - rt_ < self.WAIT: break
            Q.popleft()
            if t is None or ac is None: continue
            if S_.lv is not None and S_.t is not None and t // 60 > S_.t // 60:          # 분이 바뀜 — 앞 분 끝 상태
                for mm in range(S_.t // 60 + 1, t // 60 + 1):
                    if self.on_minute: self.on_minute(c, S_, mm)
                    S_.mids.setdefault(mm, XA.mid(S_.lv))
            fb, fs = defaultdict(float), defaultdict(float); keep = []; tv = 0.0
            for x in sorted(T):
                a_, tt, px, v, cls = x
                if a_ > ac: keep.append(x); continue
                if S_.acml is not None and a_ > S_.acml:
                    if cls == '1': fb[px] += v; S_.cum_b += v; S_.tr.append((tt, v, 0.0))
                    elif cls == '5': fs[px] += v; S_.cum_s += v; S_.tr.append((tt, 0.0, v))
                    tv += v
            self.tq[c] = keep
            gap = (rt_ - self.rt[c]) * 1000 if self.rt[c] is not None else None
            # 5초 넘게 조용했던 것은 호가가 안 바뀐 것뿐 — 그 사이 누적 거래량이 체결로 다 설명되면 그대로 잇고, 모자라면(끊겨서 놓침) 다시 맞춤(2026-12-11 첫날: 조용한 종목이 자꾸 미분석으로 돌아감)
            lost = gap is None or gap < 0 or (gap > 5000 and S_.acml is not None and ac - S_.acml > tv + 1e-6)
            if S_.lv is None or hcls != '0' or S_.hcls != '0' or lost or (S_.acml is not None and ac < S_.acml):
                if hcls == '0': S_.resync(lv)
            else:
                S_.q['acml_vol'] += max(0.0, ac - S_.acml); S_.q['trade_vol'] += tv; S_.step(lv, fb, fs, t)
            S_.lv, S_.acml, S_.t, S_.hcls = lv, ac, t, hcls; self.rt[c] = rt_
            S_.tot_a, S_.tot_b = ta, tb; S_.q['snap'] += 1
            while S_.ev and S_.ev[0][0] < t - XA.W: S_.ev.popleft()
            while S_.tr and S_.tr[0][0] < t - XA.W: S_.tr.popleft()

    def snap(self):
        """종목별 지금 값(작게) — 관심 100칸 q·_u 글의 xr"""
        if not self.ok: return {}
        out = {}; rd = lambda x: None if x is None else round(float(x), 3)
        for c, S_ in self.st.items():
            self.drain(c)
            if S_.lv is None or S_.t is None: continue
            try: r = self.XA.sample(self.day, S_, S_.t // 60, t0=S_.t)
            except Exception: continue
            t = S_.t
            out[c] = {'t': f'{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}', 'f': rd(r['force']), 'f5': rd(r['force5']), 'f2': rd(r['force2']), 'fl': rd(r['flow']),
                      'fl5': rd(r['flow5']), 'tr': rd(r['trade']), 'tc': rd(r['trade_cum']), 'ff': rd(r['force_fix']), 'flf': rd(r['flow_fix']),
                      'sb': None if r['n_big_b'] is None else round(r['n_big_b']), 'sa': None if r['n_big_a'] is None else round(r['n_big_a']),
                      'th': round(r['thr']) if r['thr'] else None, 'ts': S_.th_src, 'u': rd(r['u_share']), 'ne': S_.n_ent, 'p': r['mid']}
        return out

    def delta(self, every=3.0):
        """3초마다, 바뀐 종목만"""
        if not self.ok or self.clock() - self.sent_at < every: return None
        self.sent_at = self.clock(); cur = self.snap(); d = {c: o for c, o in cur.items() if self.sent.get(c) != o}
        self.sent.update(d)
        return d or None


XL = XRLive()


# ───────────────────────── 관심 100칸 입출강도(2026-12-13 사용자 "메인 판 호가 10단계 잔량 합을 입출 강도와 교체") ─────────────────────────
#   통합 호가(H0UNASP0)와 통합 체결(H0UNCNT0)을 함께 받는 판 종목마다 X-Ray 검증과 같은 덩어리 계산(xray/analyze.py Stock)으로 입출강도를 낸다.
#   세력 기준은 종목별 사용자 설정(중계 /xs, 사용자 선택 "종목마다 따로"):
#     'p' 전 한 달 하루 평균 거래대금(일봉 거래대금 합 ÷ 거래일 수) × v% (0.01~0.5%, 기본 0.05%) · 'w' 주문 금액 v원 · 'q' 주문 v주(× 지금 중간값)
#     n = 호가 1~10단계 안의 세력 주문만 셈(기본 10).
#   입출강도 = 최근 5분 세력 주문의 (매수 진입 + 매도 취소 + 매도 덩어리 체결) ÷ 양쪽 합 — 0~100%, 50% 위면 매수 쪽.
#   정규장(시간 구분 '0')에만 셈 — 넥스트레이드만 열린 때(08:00~08:50·15:30~20:00)는 값 없음('—'). 검증(xray/)의 잠금 규칙·결과에는 손대지 않는다.
#   2026-12-16 사용자 "현재 까지 최고점을 기본 조건으로 설정해 세력 입출 체결" → 10분 고점·저점 연구(xray/results/flowpred_2026-12-16.md)에서 가장 높았던 조합을 기본값으로:
#     'a' 전체(주문 크기 기준 없음) · 입출 = 5호가 안 모든 주문의 판 식(매수 진입 + 매도 취소 + 매도 주문 체결) 300초 · 세력 = 10호가 전체 잔량 매수 쪽 비율의 60초 평균(1초 눈금, 호가가 안 바뀐 초는 앞 값) · 체결 = 최근 300초 실제 체결(그대로).
#     종목별로 따로 정한 값(p·w·q)은 그대로(사용자 선택 "전체로 바꿈"). 세력 매수 가격(pa)은 '전체'에서도 앞 기본값(평균 거래대금 0.05%) 이상 주문만 담음.
#   2026-12-24 사용자 "바꿔"('빠르게 읽기' 연구 xray/results/flowlead_2026-12-24.md 의 '막대별로 바꿀 것'): 종목 칸·자세히 창의 세 막대를 짧은 창·최우선 호가로 바꾸고 선물 30초를 더함.
#     입출 fl30 = 5호가 안 모든 주문(종목별 세력 기준·호가 설정과 상관없이)의 최근 30초 매수 쪽 ÷ 양쪽 · 세력 q1 = 최우선 1호가 잔량의 지금 매수 쪽 비율(평균 내지 않음)
#     · 체결 tr10 = 최근 10초 실제 체결의 매수 쪽 비율 · 선물 r30 = 코스피200 선물 호가 가운데 값의 30초 등락(만분율 — K200F 값에만).
#     모두 '받은 때' 기준(연구 1초 표 xray/flowlead.py 와 같은 정의). 체결·최우선 호가는 장부 맞추기(최대 1.5초)를 기다리지 않고 받은 대로. 시간 구분 '0'(연속 매매)에만 값이 있음.
#     앞 값(fl 300초 · f · tr 300초)도 그대로 계산해 함께 보냄 — 입출강도 알림(XB_·XS_: 30초 값이면 80% 에 하루 많게는 100번 넘게 닿음), 삼성전자 분석창(5분), 연구 대조(xray/flowlead --check)가 씀.
#     종목별로 정한 세력 기준은 지우지 않음 — 앞 값(5분)·알림·세력 매수 가격·매물대 세력 체결에 계속 쓰임.
XF_FL, XF_TR, XF_FUT = 30, 10, 30       # 빠른 막대 창(초): 입출 · 체결 · 선물 등락
XF_STALE = 120                          # 새 호가가 이만큼(초) 없으면 빠른 막대 값 없음(앞 값의 알림 규칙과 같음)
XF_DEF = 2                              # 추이 기록(sx·날짜별 fx)의 막대 정의 표시 — 2 = 빠른 막대의 1분 평균, 없으면 앞 정의(5분 창의 그 분 마지막 값)
XB_DEF = {'m': 'a', 'v': 0, 'n': 5}
XB_OLD = {'m': 'p', 'v': 0.05, 'n': 10}
XB_FAVG = 60
XB_KEEP = 1800                          # 2026-12-16 목록에서 빠진 종목 장부를 지우기 전 기다리는 초(XRBoard.set_want)
XS = {'xs': {}, 'rt': {'m': 0, 'list': [], 'off': []}, 'v': None, 'at': 0.0, 'need': True, 'ok': False}   # rt.m = 1 이면 관리 목록(2026-12-13), 0 이면 아직 못 읽음 → 위쪽 40칸


def xs_get(c):
    o = (XS.get('xs') or {}).get(c)
    if isinstance(o, dict) and o.get('m') in ('p', 'w', 'q'):
        try: return {'m': o['m'], 'v': float(o['v']), 'n': max(1, min(10, int(o['n'])))}
        except (TypeError, ValueError, KeyError): pass
    return dict(XB_DEF)


def xs_load():
    """종목별 세력 기준·실시간 41칸 고르기 읽기(시작·60초마다·화면이 바꿨다는 _xscfg 때)"""
    XS['at'] = time.time()
    try:
        j = json.loads(urllib.request.urlopen(urllib.request.Request(RELAY + '/xs?ch=' + CH, headers={'User-Agent': 'watch-rt'}), timeout=12).read().decode())
    except Exception as e:
        log('세력 기준 읽기 실패', type(e).__name__); return
    xs = j.get('xs') if isinstance(j.get('xs'), dict) else {}; rt_ = j.get('rt') if isinstance(j.get('rt'), dict) else {}
    rt_ = {'m': 1 if rt_.get('m') else 0, 'list': [str(x) for x in (rt_.get('list') or [])][:60], 'off': [str(x) for x in (rt_.get('off') or [])][:120]}
    first = XS['v'] is None; v = j.get('v'); XS['need'] = False; XS['ok'] = True
    if v == XS['v']: return
    rt_changed = rt_ != XS['rt']
    XS.update(xs=xs, rt=rt_, v=v)
    XB.apply_cfg()
    FB.apply_cfg()                          # 2026-12-13 선물 세력 기준
    if rt_changed: S.ws_resync = True
    log(f'세력 기준 v{v}: 종목별 설정 {len(xs)}개 · 실시간 관리 목록 {len(rt_["list"])}종목 · 뺀 등록 {len(rt_["off"])}' + (' (처음)' if first else ''))


# 2026-12-23 사용자 "매수 매도 최다거래 % 추가 표시 전 20거래일 일 평균 거래량 계산 몇% 매수 매도 최다거래 표기 추가"
#   날마다 거래량(기간별 시세 acml_vol — 통합 UN 이면 KRX+넥스트레이드, 판의 체결과 같은 범위) 최근 85날을 매물대 전체 표(vpa) items 의 dv 로 보냄
#   → 화면이 날마다 '그 날 앞 20거래일 하루 평균 거래량'을 셈(날짜별 기록 vph 는 그날 값 a20 으로 저장). 거래량 0(거래 정지)인 날은 뺌. 탈이 나도 평균 거래대금은 그대로.
DV_KEEP = 85


def dv_rows(o2, z):
    try:
        zs = z.strftime('%Y%m%d'); xs = sorted((str(x.get('stck_bsop_date')), fnum(x.get('acml_vol'))) for x in o2 if x.get('stck_bsop_date'))
        xs = [(dd, v) for dd, v in xs if dd <= zs and v and v > 0][-DV_KEEP:]
        return {'d': [dd for dd, _ in xs], 'v': [round(v) for _, v in xs]} if xs else None
    except Exception: return None


def dv_avg(dv, day, n=20):
    """그 날(YYYY-MM-DD) 앞 n 거래일 하루 평균 거래량 {v, n, from, to} — 날이 모자라면 None"""
    try:
        ds = str(day).replace('-', ''); xs = [(dd, v) for dd, v in zip(dv['d'], dv['v']) if dd < ds and v and v > 0][-n:]
        if len(xs) < n: return None
        return {'v': round(sum(v for _, v in xs) / n), 'n': n, 'from': xs[0][0], 'to': xs[-1][0]}
    except Exception: return None


def dv_out(c):
    try:
        a = (XB.adv or {}).get(c) or {}
        return dict(a['dv'], mk=a.get('mk')) if a.get('dv') else None
    except Exception: return None


def month_back(d):
    """같은 날짜의 한 달 전(그 달에 없는 날이면 그 달 끝날)"""
    y, mo = (d.year, d.month - 1) if d.month > 1 else (d.year - 1, 12)
    last = (date(y + (mo == 12), mo % 12 + 1, 1) - timedelta(days=1)).day
    return date(y, mo, min(d.day, last))


class FastQ(deque):
    """빠른 입출 재료 — 장부가 사건을 적은 때(판 시계)와 함께 (때, 매수 쪽 힘, 매도 쪽 힘). xray/analyze.Stock.fast 에 붙임"""
    def __init__(self, clock): super().__init__(); self.clock = clock
    def append(self, e):
        t = self.clock(); super().append((t, e[1], e[2]))
        while self[0][0] < t - 2 * XF_FL: self.popleft()          # 값을 안 읽는 다시 돌리기(xray/vph.py)에서도 쌓이지 않게


class XRBoard(XRLive):
    """관심 100칸 칸마다 입출강도 — 통합 호가·체결(41칸 계획에서 통합 체결이 '등록'인 종목만). XRLive 의 맞추기(drain)를 그대로 씀."""
    ASP, CNT = ('H0UNASP0',), ('H0UNCNT0',)

    def __init__(self, clock=time.time):
        super().__init__(clock)
        self.lk = threading.RLock(); self.want = set(); self.cfg = {}; self.adv = {}; self.adv_try = {}; self.hc = {}; self.cache = {}; self.t_up = {}; self.err = 0
        self.pa_seed = {}                 # 2026-12-14 세력 매수 가격 — 앞 작업이 보낸 오늘 값(토막이 바뀌어도 이어 쌓음)
        self.gone = {}                    # 2026-12-16 목록에서 빠진 때 — XB_KEEP 동안 장부를 지우지 않음(set_want 머리말)
        self.t10 = {}; self.b1 = {}; self.mm = {}          # 2026-12-24 빠른 막대: 최근 체결 · 최우선 호가 · 1분 평균 재료

    def boot(self):
        try:
            if os.path.join(ROOT, 'xray') not in sys.path: sys.path.insert(0, os.path.join(ROOT, 'xray'))
            import analyze as XA
            self.XA = XA; self.day = now().strftime('%Y-%m-%d'); self.ok = True; self.why = ''
        except Exception as e:
            self.ok = False; self.why = f'입출강도 계산 못 켬({type(e).__name__})'; log(self.why, str(e)[:80])

    def on_err(self, e): self.err += 1; S.ws['xb_why'] = type(e).__name__

    def set_want(self, codes):
        """2026-12-16 사용자 "삼성전자 이외에는 최근 3일간 데이터가 없어?" 확인: 엑스게이트·아이씨티케이 장부가 장중에 몇 번 통째로 지워져(xb n 8/want 10)
        그날 세력 매수 가격·매물대 세력 체결이 0부터 다시 쌓였고, 그 탓에 평균 거래대금도 판에 안 실려 지난 날 다시 계산(xray/vph.py)에서도 세력 값이 비었다.
        → 목록(통합 체결 '등록')에서 빠진 종목의 장부를 바로 지우지 않고 XB_KEEP(30분) 동안 둔다. 빠진 동안은 값을 받지 않고 판의 지금 값(xf)에서도 뺀다.
          다시 들어오면 처음 호가에서 앞뒤 누적 거래량이 안 맞아 덩어리 장부만 다시 맞추고(analyze.Stock resync — 원래 끊김 처리), 세력 체결 장부(pb)는 이어 쌓는다.
          등록 수·한국투자 호출은 그대로. 빠지고 들어올 때마다 작업 기록에 한 줄(원인 확인용)."""
        with self.lk:
            codes = set(codes); tnow = time.time()
            back = sorted(c for c in codes if c in self.gone)
            for c in back: self.gone.pop(c, None)
            left = []
            for c in [c for c in self.st if c not in codes]:
                if c not in self.gone: self.gone[c] = tnow; left.append(c)
                if tnow - self.gone[c] < XB_KEEP: continue
                for d_ in (self.st, self.tq, self.bq, self.rt, self.cache, self.t_up, self.sent, self.t10, self.b1, self.mm): d_.pop(c, None)
                self.gone.pop(c, None); log('입출강도 장부 지움(목록에서 30분 넘게 빠짐)', c)
            for c in [c for c in self.gone if c not in self.st]: self.gone.pop(c, None)
            if left: log('입출강도 목록에서 빠짐(장부는 30분 둠)', left, '· 목록', len(codes))
            if back: log('입출강도 목록에 다시 들어옴(장부 이어 씀)', back)
            self.want = codes

    def _new(self, c):
        S_ = self.XA.Stock(c); S_.th_src = 'u'; self.st[c] = S_; self.tq[c] = []; self.bq[c] = deque(); self.rt[c] = None
        self.cfg[c] = xs_get(c); S_.lvn = self.cfg[c]['n']; S_.fq = deque()
        S_.fast = FastQ(self.clock); self.t10[c] = deque(); self.b1[c] = None          # 2026-12-24 빠른 막대
        S_.pb = {}; seed = self.pa_seed.pop(c, None)            # 2026-12-14 세력 매수 가격 장부(가격 → [세력 매수 주문 체결량, 세력 매도 주문 체결량])
        if isinstance(seed, dict):
            try:
                for p_, bq, aq in seed.get('lv') or []: S_.pb[float(p_)] = [float(bq), float(aq)]
                b_, s_ = seed.get('b') or [0, 0], seed.get('s') or [0, 0]; S_.pbt = [float(b_[0]), float(b_[1]), float(s_[0]), float(s_[1])]
            except (TypeError, ValueError, IndexError): S_.pb = {}; S_.pbt = [0.0] * 4

    def apply_cfg(self):
        """설정이 바뀐 종목은 앞 5분 사건을 비움(새 기준으로만 다시 쌓임) — 덩어리 장부는 그대로"""
        with self.lk:
            for c, S_ in self.st.items():
                o = xs_get(c)
                if o != self.cfg.get(c): self.cfg[c] = o; S_.lvn = o['n']; S_.ev.clear(); S_.fq.clear(); self.sent.pop(c, None)

    def thr(self, c, S_):
        o = self.cfg.get(c) or XB_DEF
        a = (self.adv.get(c) or {}).get('adv')
        S_.pth = None if o['m'] != 'a' else (a * XB_OLD['v'] / 100.0 if a else float('inf'))
        if o['m'] == 'a': return 1.0
        if o['m'] == 'w': return o['v']
        if o['m'] == 'q':
            md = self.XA.mid(S_.lv) if S_.lv else None
            return o['v'] * md if md else None
        a = (self.adv.get(c) or {}).get('adv')
        return a * o['v'] / 100.0 if a else None

    def on(self, tr, r):
        if not self.ok or not r or r[0] not in self.want: return
        c = r[0]
        with self.lk:
            if c not in self.st: self._new(c)
            if tr in self.ASP and len(r) > 2: h = (r[2] or '').strip() or '_'; self.hc[h] = self.hc.get(h, 0) + 1
            self.fast_in(tr, c, r)
            S_ = self.st[c]; S_.th = self.thr(c, S_); S_.th_src = 'u'
            super().on(tr, r); self.t_up[c] = time.time()

    # ── 빠른 막대(2026-12-24) ──
    def fast_in(self, tr, c, r):
        """체결·최우선 호가를 받은 대로 적음(장부 맞추기를 기다리지 않음). 여기서 탈이 나도 장부·앞 값은 그대로"""
        try:
            if tr in self.CNT and len(r) > 21:
                v = fnum(r[12]); k = (r[21] or '').strip()
                if v and v > 0 and k in ('1', '5'):
                    t = self.clock(); q = self.t10[c]; q.append((t, v if k == '1' else 0.0, v if k == '5' else 0.0))
                    while q[0][0] < t - 2 * XF_TR: q.popleft()
            elif tr in self.ASP and len(r) > 33:
                self.b1[c] = (self.clock(), fnum(r[33]) or 0.0, fnum(r[23]) or 0.0, (r[2] or '').strip())
        except Exception as e: self.on_err(e)

    def fast(self, c):
        """지금 값 {fl30, q1, tr10(0~1 또는 None), b30·s30 30초 매수·매도 힘, q1b·q1a 최우선 매수·매도 잔량} — 연속 매매가 아니거나 호가가 2분 넘게 없으면 모두 None"""
        o = {'fl30': None, 'q1': None, 'tr10': None, 'b30': 0.0, 's30': 0.0, 'q1b': None, 'q1a': None}
        S_ = self.st.get(c); b = self.b1.get(c); t = self.clock(); fq = getattr(S_, 'fast', None); tq = self.t10.get(c)
        for q, w in ((fq, XF_FL), (tq, XF_TR)):
            while q and q[0][0] < t - w: q.popleft()
        if S_ is None or b is None or b[3] != '0' or t - b[0] > XF_STALE: return o
        share = lambda x, y: (x / (x + y)) if (x + y) > 0 else None
        o['b30'], o['s30'] = sum(x[1] for x in fq or ()), sum(x[2] for x in fq or ())
        o['fl30'] = share(o['b30'], o['s30']); o['q1b'], o['q1a'] = b[1], b[2]; o['q1'] = share(b[1], b[2])
        o['tr10'] = share(sum(x[1] for x in tq or ()), sum(x[2] for x in tq or ()))
        return o

    def mm_note(self, c, o):
        """추이 그래프용 1분 평균 — 1초에 한 번만 셈(값이 없는 초는 뺌). 창이 짧은 값은 그 분 마지막 값 하나로는 널뛰어서"""
        t = self.clock(); m, s_ = int(t // 60), int(t); a = self.mm.get(c)
        if a is None or a['m'] != m: a = self.mm[c] = {'m': m, 's': None, 'v': [[0.0, 0], [0.0, 0], [0.0, 0]], 'p': None if a is None else (a['m'], self.mm_avg(a))}
        if a['s'] == s_: return
        a['s'] = s_
        for k, key in enumerate(('fl30', 'q1', 'tr10')):
            if o.get(key) is not None: a['v'][k][0] += o[key]; a['v'][k][1] += 1

    @staticmethod
    def mm_avg(a): return tuple(None if not n_ else int(round(x / n_ * 100)) for x, n_ in a['v'])

    def minute(self, c):
        """[(분, (입출, 세력, 체결 %))] — 앞 분(끝난 값)과 이번 분(지금까지)"""
        a = self.mm.get(c)
        if a is None: return []
        return [(m, v) for m, v in ([a['p']] if a['p'] else []) + [(a['m'], self.mm_avg(a))] if any(x is not None for x in v)]

    def one(self, c):
        S_ = self.st.get(c)
        if S_ is None or S_.lv is None or S_.t is None: return None
        XA = self.XA; t0 = S_.t; sm = [0.0] * 10; nb = ns = 0
        for e in S_.ev:
            if e[0] > t0 - XA.W:
                for i in range(10): sm[i] += e[1 + i]
                nb += e[9] > 0; ns += e[10] > 0
        fl = lambda b, s_: (b / (b + s_)) if (b + s_) > 0 else None
        tb = sum(x[1] for x in S_.tr if x[0] > t0 - XA.W); ts = sum(x[2] for x in S_.tr if x[0] > t0 - XA.W)
        o = self.cfg.get(c) or XB_DEF; a = self.adv.get(c) or {}; q = S_.q
        if o['m'] == 'a':                 # 전체: 10호가 전체 잔량(미분석 포함) 매수 쪽 비율 — 호가가 바뀐 초마다 하나씩 적어 60초 평균(반 넘게 있어야 값)
            tot = {s_: sum(sorted(XA.side(S_.lv, s_).items(), reverse=(s_ == 'b'))[i][1] for i in range(min(10, len(XA.side(S_.lv, s_))))) for s_ in ('a', 'b')}
            d_ = tot['a'] + tot['b']; fq = S_.fq
            if d_ > 0 and (not fq or fq[-1][0] < t0): fq.append((t0, tot['b'] / d_))
            while len(fq) > 1 and fq[1][0] <= t0 - XB_FAVG: fq.popleft()             # 창 앞의 마지막 하나는 남김(호가가 안 바뀐 초는 앞 값 그대로)
            w_ = v_ = 0.0
            for i_, (ts_, r_) in enumerate(fq):
                e_ = fq[i_ + 1][0] if i_ + 1 < len(fq) else t0 + 1; d1 = e_ - max(ts_, t0 - XB_FAVG + 1)
                if d1 > 0: w_ += d1; v_ += r_ * d1
            f = v_ / w_ if w_ >= XB_FAVG // 2 else None                              # 60초 가운데 30초 넘게 호가를 알 때만
        else: f, tot = S_.force(S_.lv, S_.th, top=S_.lvn) if S_.th else (None, {'a': None, 'b': None})
        rd = lambda x: None if x is None else round(float(x), 3)
        x_ = self.fast(c)                 # 2026-12-24 빠른 막대(판에 보이는 값) — 아래 fl·f·tr 은 앞 값(5분)
        return {'t': f'{t0 // 3600:02d}:{t0 % 3600 // 60:02d}:{t0 % 60:02d}', 'fl30': rd(x_['fl30']), 'q1': rd(x_['q1']), 'tr10': rd(x_['tr10']),
                'b30': round(x_['b30']), 's30': round(x_['s30']), 'q1b': None if x_['q1b'] is None else round(x_['q1b']), 'q1a': None if x_['q1a'] is None else round(x_['q1a']),
                'fl': rd(fl(sm[8], sm[9])), 'fla': rd(fl(sm[0], sm[1])),
                'bv': round(sm[8]), 'sv': round(sm[9]), 'nb': nb, 'ns': ns, 'f': rd(f),
                'sb': None if tot['b'] is None else round(tot['b']), 'sa': None if tot['a'] is None else round(tot['a']),
                'tr': rd(fl(tb, ts)), 'tc': rd(fl(S_.cum_b, S_.cum_s)), 'th': None if o['m'] == 'a' else round(S_.th) if S_.th else None,
                'm': o['m'], 'v': o['v'], 'n': o['n'], 'adv': round(a['adv']) if a.get('adv') else None, 'an': a.get('n'), 'am': a.get('mk'),
                'ok': round(q['trade_vol'] / q['acml_vol'], 3) if q['acml_vol'] > 0 else None, 'u': rd(S_.u_share(S_.lv)), 'p': XA.mid(S_.lv),
                'hc': S_.hcls, 'rs': q['resync'], 'fd': 'K' if c in KX['cnt'] else 'U'}

    def snap(self):
        """종목별 지금 값 — q·_u 글의 xf. 알림(al_tick)이 쓰는 입출강도도 여기서 함께 적어 둠"""
        if not self.ok: return {}
        out = {}
        with self.lk:
            for c in list(self.st):
                if c not in self.want: continue          # 2026-12-16 빠진 동안은 판에서 뺌(장부는 30분 둠)
                try: self.drain(c)
                except Exception as e: self.on_err(e); continue
                o = self.one(c)
                if o is None: continue
                out[c] = o; self.cache[c] = (o['fl'], self.t_up.get(c, 0.0), o)
                try: self.mm_note(c, o)
                except Exception as e: self.on_err(e)
        return out

    def delta(self, every=1.0):
        return super().delta(every)

    def pa_snap(self, top=16):
        """세력 매수 가격(2026-12-14 사용자 "세력 매수 가격 분석 추가") — q 글의 pa(15초마다).
        오늘 호가에 깔려 있다가 체결된 세력 주문(종목별 기준 이상 · 설정한 호가 단계 안)의 가격별 수량: b 세력 매수 주문 체결 [수량, 금액] · s 세력 매도 주문 체결 [수량, 금액]
        · lv 금액 큰 가격 16개 [[가격, 매수 체결, 매도 체결]] · r 지금 호가에 남은 세력 주문 [[가격, 매수 잔량, 매도 잔량]]. 시장가로 한 번에 사들인 쪽은 주문 크기를 알 수 없어 담지 않는다."""
        out = {}
        if not self.ok: return out
        with self.lk:
            for c, S_ in self.st.items():
                if S_.pb is None: continue
                try:
                    t = S_.pbt; rows = sorted(S_.pb.items(), key=lambda kv: -(kv[1][0] + kv[1][1]) * kv[0])[:top]; rest = []
                    pth = S_.pth if S_.pth is not None else S_.th; pn = XB_OLD['n'] if S_.pth is not None else S_.lvn
                    if S_.lv is not None and pth:
                        for sd in ('a', 'b'):
                            m = self.XA.side(S_.lv, sd); ps = sorted(m) if sd == 'a' else sorted(m, reverse=True)
                            for p_ in ps[:pn]:
                                q = sum(x[0] for x in S_.ch[sd].get(p_, []) if x[1] == 'n' and x[2] * p_ >= pth)
                                if q > 0: rest.append([int(p_), round(q) if sd == 'b' else 0, round(q) if sd == 'a' else 0])
                    out[c] = {'b': [round(t[0]), round(t[1])], 's': [round(t[2]), round(t[3])], 'n': len(S_.pb), 'th': round(pth) if pth and pth != float('inf') else None, 'lvn': pn,
                              'lv': [[int(p_), round(v[0]), round(v[1])] for p_, v in sorted(rows, reverse=True)], 'r': sorted(rest, reverse=True)}
                except Exception as e: self.on_err(e)
        return out

    def al_snap(self):
        """알림용 {XB_코드: (매수 %, None, 받은 때), XS_코드: (매도 %, …)} — 2분 넘게 새 호가가 없으면 뺌"""
        out = {}; tnow = time.time()
        for c, (fl, tu, _o) in list(self.cache.items()):
            if fl is None or tnow - tu > 120: continue
            out['XB_' + c] = (round(fl * 100, 1), None, tu); out['XS_' + c] = (round((1 - fl) * 100, 1), None, tu)
        return out

    # 전 한 달 하루 평균 거래대금 — 통합 체결을 받는 종목만, 하루 한 번(실패하면 30초 뒤 다시, 세 번까지)
    def adv_need(self, d):
        ds = d.isoformat(); tnow = time.time()
        for c in sorted(self.want):
            a = self.adv.get(c)
            if a and a.get('day') == ds: continue
            n_, t_ = self.adv_try.get((c, ds), (0, 0.0))
            if n_ < 3 and tnow - t_ >= 30: return c
        return None

    def adv_fetch(self, k, c, d):
        ds = d.isoformat(); n_, _ = self.adv_try.get((c, ds), (0, 0.0)); self.adv_try[(c, ds)] = (n_ + 1, time.time())
        a, z = month_back(d), d - timedelta(days=1)
        # 2026-12-23 사용자 "매수 매도 최다거래 % 추가 표시 전 20거래일 일 평균 거래량 계산" — 같은 한 번 조회를 140일 앞부터로 넓혀(가장 최근 날부터 최대 100날 —
        #   2026-12-23 시험 watch/probe_dv.py 로 확인) 날마다 거래량(acml_vol)도 받음. 평균 거래대금(adv)은 예전과 같은 한 달 범위로만 셈(값 그대로).
        a2 = d - timedelta(days=140)
        for mk in ('UN', 'J'):                    # 통합(KRX+넥스트레이드) 먼저 — 판의 호가·체결과 같은 범위. 안 되면 KRX
            r = k.get(Q + 'inquire-daily-itemchartprice', 'FHKST03010100', {'FID_COND_MRKT_DIV_CODE': mk, 'FID_INPUT_ISCD': c, 'FID_INPUT_DATE_1': a2.strftime('%Y%m%d'),
                                                                           'FID_INPUT_DATE_2': z.strftime('%Y%m%d'), 'FID_PERIOD_DIV_CODE': 'D', 'FID_ORG_ADJ_PRC': '0'}, tries=1)
            if r.get('rt_cd') != '0': continue
            o2 = [x for x in (r.get('output2') or []) if isinstance(x, dict) and x.get('stck_bsop_date')]
            rows = {str(x.get('stck_bsop_date')): fnum(x.get('acml_tr_pbmn')) for x in o2}
            vals = [v for dd, v in rows.items() if a.strftime('%Y%m%d') <= dd <= z.strftime('%Y%m%d') and v and v > 0]
            if vals:
                dv = dv_rows(o2, z)
                with self.lk: self.adv[c] = {'day': ds, 'adv': sum(vals) / len(vals), 'n': len(vals), 'mk': mk, 'from': a.isoformat(), 'to': z.isoformat(), 'dv': dv}
                a20 = dv_avg(dv, ds)
                log(f'평균 거래대금 {c} {sum(vals) / len(vals) / 1e8:,.1f}억 ({len(vals)}일 · {"통합" if mk == "UN" else "KRX"})'
                    + (f' · 전 20거래일 하루 평균 거래량 {a20["v"]:,}주({a20["from"]}~{a20["to"]})' if a20 else f' · 날마다 거래량 {len((dv or {}).get("d") or [])}날'))
                return True
        return False

    def status(self):
        return {'on': self.ok, 'why': self.why, 'n': len(self.st), 'want': len(self.want), 'adv': sum(1 for a in self.adv.values() if a.get('day') == now().date().isoformat()),
                'hc': dict(self.hc), 'err': self.err, 'cfg_v': XS.get('v'), 'gone': len(self.gone),
                'advv': {c: round(a['adv']) for c, a in sorted(self.adv.items()) if a.get('adv')}}     # 2026-12-16 종목별 평균 거래대금 — 지난 날 다시 계산(xray/vph.py)이 씀


XB = XRBoard()


# ───────────────────────── 선물·야간선물 입출강도(2026-12-13 사용자 "선물,야간선물 입출강도를 만들어") ─────────────────────────
#   코스피200 선물 칸(K200F)에 종목 칸과 같은 입출강도(xray/analyze.py Stock 덩어리 계산)를 낸다.
#   · 낮(08:45~15:35 연속 매매): 이 작업의 모의 키 웹소켓에 선물 호가(H0IFASP0 — 이미 받는 칸)와 선물 체결(H0IFCNT0)을 함께 — 41칸 계획의 맨 뒤(FC).
#   · 밤(18:00~다음 날 06:00, KRX 야간 파생): 실전 키 웹소켓(밤에는 다른 작업이 쓰지 않음)에 야간선물 호가(H0MFASP0)·체결(H0MFCNT0) 두 칸.
#   선물 호가는 한국투자로 5단계(가격·잔량·건수)만 오고 누적 거래량이 없다 → 같은 접속에서 온 순서대로 맞춘다(호가가 올 때까지 온 체결 = 그 호가 앞의 체결).
#   체결 방향은 직전 호가와 견줌(매도1 이상 = 매수 체결, 매수1 이하 = 매도 체결, 사이면 직전 체결가 대비).
#   값 단위: 가격에 거래승수 25만 원을 곱해 '1계약 금액'으로 바꿔 계산 → 세력 기준이 원 단위(주식과 같음). 판에는 포인트·계약으로 보임.
#   세력 기준: 사용자가 정하지 않았으면 그 세션에 나눠 본 진입 금액의 상위 1%(X-Ray 검증 v3 과 같은 규칙 — 세션 첫 200건까지는 값 없음).
#   읽기만 한다(주문 없음). 받은 원문 처음 두 줄은 작업 기록에 찍는다(필드 자리 확인용 — 야간 필드는 2026-12-14 밤 첫 확인).
FUT_MULT = 250000                       # 코스피200 선물 거래승수(1포인트 = 25만 원)
FUT_DAY = (8 * 60 + 45, 15 * 60 + 35)  # 주간 연속 매매(15:35~15:45 는 종가 단일가)
FUT_NIGHT = (18 * 60, 6 * 60)          # 야간 18:00 ~ 다음 날 06:00
# 2026-12-16 사용자 "선물 입출강도"(X-Ray 검증이 끝나 빈 모의 키 20칸) → 선택: 코스피200 선물 원자료 기록 · 미니 코스피200 선물 · 주식선물(★ 관리 목록 종목),
#   세력 기준 '자동과 고정 둘 다'(고정은 연구에서 계약 수로 견줌), 보는 방식 '1초~3분 연구만'(5분·30분 뒤 계산 안 함). 거래승수: 미니 5만 원 · 주식선물 10주
MINI_MULT = 50000                       # 미니 코스피200 선물 1포인트 = 5만 원
STKF_MULT = 10                          # 주식선물 1계약 = 기초 주식 10주
MINI = {'code': None, 'ncode': None}    # 지금 받는 미니 근월물 코드(낮·밤) — 같은 TR(H0IF·H0MF)로 오는 코스피200 선물과 가르는 데 씀
# 한국투자 주식선물 마스터(fo_stk_code_mts, 2026-12-16 watch/probe_fut.py 로 확인)의 상품 코드 — 코드 = A + 상품 + 연도 끝자리 + 월(다달이 둘째 목요일 만기).
#   시작할 때 마스터를 다시 읽어 ★ 목록의 새 종목도 찾고, 못 읽으면 이 표로(주식선물이 없는 종목: 삼성전자우·가온전선·아이씨티케이·엑스게이트)
STKF_PROD = {'005930': '11', '000660': '50', '009150': '23', '036930': 'HR', '347850': '2V', '042700': '0Z'}


def month_front(d, prod):
    """다달이 만기(둘째 목요일)인 선물의 최근월물 코드 — 만기 다음 날부터 다음 달물(코스피200 선물 front_code 와 같은 규칙, 휴장 앞당김은 없음)"""
    y, m = d.year, d.month
    if d > second_thursday(y, m):
        m += 1
        if m > 12: m = 1; y += 1
    return f"A{prod}{y % 10}{m:02d}"


def mini_code(d): return month_front(d, '05')               # 미니 코스피200 선물(마스터 'B|A05701|…|미니F 202701')


def stkf_load():
    """주식선물 상품 코드표를 한국투자 종목 마스터에서 다시 읽음(시작 때 한 번, 20초 안) — 못 읽으면 STKF_PROD 그대로"""
    try:
        b = urllib.request.urlopen(urllib.request.Request('https://new.real.download.dws.co.kr/common/master/fo_stk_code_mts.mst.zip', headers={'User-Agent': 'watch-rt'}), timeout=20).read()
        z = zipfile.ZipFile(io.BytesIO(b)); got = {}
        for nm in z.namelist():
            for ln in z.read(nm).decode('cp949', 'replace').splitlines():
                f = ln.split('|')
                if len(f) < 9: continue
                # 2026-12-25 기초 종목 코드는 여덟 번째 칸(전에는 열 칸짜리로 보고 아홉 번째 = 종목 이름을 읽어 늘 0종목 → 저장된 표로만 돌았음). 칸이 하나 밀려도 읽게 뒤 세 칸에서 찾음
                code, nmx, u = f[1].strip(), f[3], next((x.strip() for x in f[6:9] if len(x.strip()) == 6 and x.strip().isalnum() and x.strip()[0].isdigit()), '')
                if len(code) == 6 and code[0] == 'A' and ' F 2' in nmx and u: got.setdefault(u, code[1:3])
        if len(got) > 50: STKF_PROD.update(got); log('주식선물 마스터', len(got), '종목')
    except Exception as e: log('주식선물 마스터 못 읽음 — 저장된 표로', type(e).__name__, str(e)[:60])


def stkf_code(u, d):
    pr = STKF_PROD.get(u)
    return month_front(d, pr) if pr else None


def night_live(H, n=None):
    """KRX 야간 파생 시간인가 — 18:00 이후는 그날, 06:00 전은 전날이 거래일일 때"""
    n = n or now(); m = hmn(n)
    if m >= FUT_NIGHT[0]: d = n.date()
    elif m < FUT_NIGHT[1]: d = n.date() - timedelta(days=1)
    else: return False
    return kr_trading(d, H)


class FutBoard(XRLive):
    ASP, CNT = ('H0IFASP0', 'H0MFASP0'), ('H0IFCNT0', 'H0MFCNT0')
    KEY = 'K200F'
    # 2026-12-16: 미니·주식선물도 같은 계산 — 거래승수와 원문 칸 자리만 다름(코스피200 선물은 예전 그대로)
    MULT = FUT_MULT; NLV = 5; NAME = '선물'
    CI = (5, 9, 10)                                                            # 체결: 현재가·체결량·누적 거래량
    AI = {'ap': 2, 'bp': 7, 'ac': 12, 'bc': 17, 'aq': 22, 'bq': 27, 'ta': 34, 'tb': 35, 'min': 36}   # 호가 5단계(가격·건수·잔량·총잔량)

    def __init__(self, clock=time.time):
        super().__init__(clock)
        self.lk = threading.RLock(); self.ss = None; self.last_ac = None; self.top = (None, None); self.lastp = None; self.dirn = 1
        self.raw = {}; self.bad = 0; self.err = 0; self.n = {'b': 0, 't': 0}; self.t_up = 0.0; self.cnt = None; self.src = ''
        self.adv = {}; self.adv_try = {}; self.cfg_last = None; self.last_fl = (None, 0.0)
        self.mh = deque()                      # 2026-12-24 (초, 호가 가운데 값) — 30초 등락 r30

    def boot(self):
        try:
            if os.path.join(ROOT, 'xray') not in sys.path: sys.path.insert(0, os.path.join(ROOT, 'xray'))
            import analyze as XA
            self.XA = XA; self.ok = True; self.why = ''
        except Exception as e:
            self.ok = False; self.why = f'{self.NAME} 입출강도 못 켬({type(e).__name__})'; log(self.why, str(e)[:80])

    def on_err(self, e):
        self.err += 1; S.ws['ff_why'] = type(e).__name__
        if self.err in (1, 10) or self.err % 500 == 0: log(f'{self.NAME} 입출강도 계산 오류', self.err, type(e).__name__, str(e)[:80])

    def reset(self, ss):
        """세션(주간·야간)이 바뀌면 장부를 새로 — 세력 기준(상위 1%)도 그 세션 진입으로 다시 쌓음"""
        S_ = self.XA.Stock(self.KEY); S_.set_hist(None); S_.lvn = min(5, self.NLV)
        self.st = {self.KEY: S_}; self.tq = {self.KEY: []}; self.bq = {self.KEY: deque()}; self.rt = {self.KEY: None}; self.sent = {}
        self.ss = ss; self.last_ac = None; self.top = (None, None); self.lastp = None; self.dirn = 1; self.n = {'b': 0, 't': 0}; self.cnt = None; self.mh.clear()
        log(f'{self.NAME} 입출강도 새 세션', ss)

    def live(self, ss, n=None):
        m = hmn(n or now())
        return (FUT_DAY[0] <= m < FUT_DAY[1]) if ss == 'day' else (m >= FUT_NIGHT[0] or m < FUT_NIGHT[1])

    def tsec(self, h, ss):
        t = self.XA.hms(h)
        if t is not None and ss == 'night' and t < 12 * 3600: t += 86400          # 자정 넘은 야간은 이어서 셈(5분 창이 끊기지 않게)
        return t

    def cfg(self):
        """2026-12-13 사용자 "기준을 다른 종목처럼 변경할수 있도록" — 중계 /xs 의 K200F 설정(종목과 같은 칸: 'p' 전 한 달 하루 평균 거래대금 % ·
        'w' 주문 금액 원 · 'q' 주문 계약 수, 호가 1~5). 정한 것이 없으면 'a'(세션 진입 금액 상위 1%) · 5호가"""
        raw = (XS.get('xs') or {}).get(self.KEY)
        if isinstance(raw, dict) and raw.get('m') in ('p', 'w', 'q'):
            o = xs_get(self.KEY); o['n'] = min(self.NLV, o['n']); return o
        return {'m': 'a', 'v': None, 'n': min(5, self.NLV)}

    def apply_cfg(self):
        """기준이 바뀌면 앞 5분 사건을 비움(새 기준으로만 다시 쌓임) — 덩어리 장부는 그대로(종목 칸과 같음)"""
        with self.lk:
            o = self.cfg()
            if o == self.cfg_last: return
            self.cfg_last = o; S_ = (self.st or {}).get(self.KEY)
            if S_ is not None: S_.ev.clear(); S_.lvn = o['n']; self.sent = {}
            log(f'{self.NAME} 세력 기준', o)

    def thr(self, S_):
        """세력 기준(원) — 1계약 금액(= 가격 × 거래승수) 단위"""
        o = self.cfg(); md = self.XA.mid(S_.lv) if S_.lv else None; S_.lvn = o['n']
        if o['m'] == 'w': S_.th_src = 'u'; return o['v'], 'w'
        if o['m'] == 'q': S_.th_src = 'u'; return (o['v'] * md if md else None), 'q'
        if o['m'] == 'p':
            S_.th_src = 'u'; a = self.adv.get(self.ss) or {}
            return (a['adv'] * o['v'] / 100.0 if a.get('adv') else None), 'p'
        S_.th_src = 'w'; S_.update_th(); return S_.th, 'a'

    # 전 한 달 하루 평균 거래대금(명목 = 거래량 × 종가 × 25만 원) — 세션(주간 F · 야간 CM)마다 하루 한 번. 날마다 그날의 근월물 줄만 씀(월물이 바뀐 달도 이어지게)
    def adv_need(self, d):
        ss = 'day' if 7 * 60 <= hmn(now()) < 18 * 60 else 'night'
        a = self.adv.get(ss)
        if a and a.get('day') == d.isoformat(): return None
        n_, t_ = self.adv_try.get((ss, d.isoformat()), (0, 0.0))
        return ss if (n_ < 3 and time.time() - t_ >= 30) else None

    def adv_fetch(self, k, ss, d):
        ds = d.isoformat(); n_, _ = self.adv_try.get((ss, ds), (0, 0.0)); self.adv_try[(ss, ds)] = (n_ + 1, time.time())
        a, z = month_back(d), d - timedelta(days=1)
        front = (lambda x: front_code(x)[0]) if ss == 'day' else (lambda x: front_code(x + timedelta(days=1))[0])   # 야간 세션 날짜 = 세션 시작일
        mk = 'F' if ss == 'day' else 'CM'; vals = {}
        for code in sorted({front(a + timedelta(days=i)) for i in range((z - a).days + 1)}):
            r = k.get(FQ + 'inquire-daily-fuopchartprice', 'FHKIF03020100', {'FID_COND_MRKT_DIV_CODE': mk, 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': a.strftime('%Y%m%d'),
                                                                            'FID_INPUT_DATE_2': z.strftime('%Y%m%d'), 'FID_PERIOD_DIV_CODE': 'D'}, tries=1)
            if r.get('rt_cd') != '0': continue
            for x in r.get('output2') or []:
                q = str((x or {}).get('stck_bsop_date') or '')
                if len(q) != 8: continue
                dd = date(int(q[:4]), int(q[4:6]), int(q[6:]))
                if not (a <= dd <= z) or front(dd) != code: continue
                v, p = fnum(x.get('acml_vol')), fnum(x.get('futs_prpr'))
                if v and p and v > 0 and p > 0: vals[dd] = v * p * FUT_MULT
        if not vals: return False
        with self.lk: self.adv[ss] = {'day': ds, 'adv': sum(vals.values()) / len(vals), 'n': len(vals), 'mk': mk}
        log(f'선물 평균 거래대금({ss}) {sum(vals.values()) / len(vals) / 1e12:,.2f}조 ({len(vals)}일)'); return True

    def al_snap(self):
        """알림용(종목 칸과 같은 꼴) {XB_K200F: (매수 %, None, 받은 때), XS_K200F: (매도 %, …)} — 2분 넘게 새 값이 없으면 뺌"""
        fl, tu = self.last_fl
        if fl is None or time.time() - tu > 120: return {}
        return {'XB_' + self.KEY: (round(fl * 100, 1), None, tu), 'XS_' + self.KEY: (round((1 - fl) * 100, 1), None, tu)}

    def on(self, tr, r):
        if not self.ok or not r: return
        try:
            with self.lk:
                ss = 'night' if tr.startswith('H0MF') else 'day'
                if ss != self.ss: self.reset(ss)
                if self.raw.get(tr, 0) < 2: self.raw[tr] = self.raw.get(tr, 0) + 1; log(f'{self.NAME} 입출강도 원문', tr, '칸', len(r), '^'.join(r[:16]))
                c = self.KEY; S_ = self.st[c]; M_ = self.MULT; cp, cv, ca = self.CI; I = self.AI
                if tr in self.CNT:
                    if len(r) <= max(cp, cv, ca): return
                    px, v, ac = fnum(r[cp]), fnum(r[cv]), fnum(r[ca]); t = self.tsec(r[1], ss)
                    if None in (px, v, ac, t) or px <= 0 or v <= 0: return
                    a1, b1 = self.top
                    if a1 is not None and px >= a1 - 1e-9: cls = '1'
                    elif b1 is not None and px <= b1 + 1e-9: cls = '5'
                    elif self.lastp is not None and px != self.lastp: cls = '1' if px > self.lastp else '5'
                    else: cls = '1' if self.dirn > 0 else '5'
                    self.dirn = 1 if cls == '1' else -1; self.lastp = px
                    self.last_ac = ac if self.last_ac is None else max(self.last_ac, ac)
                    self.tq[c].append((ac, t, float(round(px * M_)), v, cls)); self.n['t'] += 1
                elif tr in self.ASP:
                    if len(r) < I['min']: return
                    a1, b1 = fnum(r[I['ap']]), fnum(r[I['bp']])
                    if not a1 or not b1 or a1 <= b1: self.bad += 1; return                 # 모양이 다르거나 단일가(호가 겹침)
                    self.top = (a1, b1); self.mid_note((a1 + b1) / 2.0)
                    if self.last_ac is None: return                                            # 첫 체결 전 — 맞출 누적 거래량이 없음
                    lv = {}
                    for i in range(self.NLV):
                        pa, pb, qa, qb = fnum(r[I['ap'] + i]), fnum(r[I['bp'] + i]), fnum(r[I['aq'] + i]), fnum(r[I['bq'] + i])
                        lv[('a', i + 1)] = (float(round(pa * M_)) if pa else 0.0, qa or 0.0); lv[('b', i + 1)] = (float(round(pb * M_)) if pb else 0.0, qb or 0.0)
                    self.cnt = ([fnum(r[I['ac'] + i]) for i in range(self.NLV)], [fnum(r[I['bc'] + i]) for i in range(self.NLV)])       # 단계별 주문 건수(보기용)
                    t = self.tsec(r[1], ss); hcls = '0' if self.live(ss) else '1'
                    S_.th, self.src = self.thr(S_)
                    self.bq[c].append((self.clock(), self.last_ac, t, hcls, lv, fnum(r[I['ta']]), fnum(r[I['tb']]))); self.n['b'] += 1
                else: return
                self.drain(c); self.t_up = time.time()
        except Exception as e: self.on_err(e)

    def mid_note(self, v):
        """초마다 마지막 가운데 값 — 앞 30초만 남김"""
        s_ = int(self.clock()); h = self.mh
        if h and h[-1][0] == s_: h[-1] = (s_, v)
        else: h.append((s_, v))
        while len(h) > 2 and h[1][0] + 1 <= s_ - XF_FUT: h.popleft()

    def r30(self):
        """호가 가운데 값의 30초 등락(만분율, 소수 한 자리) — 30초 전 값을 모르거나 30초 넘게 새 호가가 없으면 None"""
        t = self.clock(); h = self.mh
        if not h or t - h[-1][0] > XF_FUT: return None
        ref = None
        for s_, v in h:
            if s_ + 1 <= t - XF_FUT: ref = v
            else: break
        return None if not ref else round((h[-1][1] / ref - 1.0) * 1e4, 1)

    def one(self):
        S_ = self.st.get(self.KEY) if self.st else None
        if S_ is None or S_.lv is None or S_.t is None: return None
        XA = self.XA; t0 = S_.t; sm = [0.0] * 10; nb = ns = 0
        for e in S_.ev:
            if e[0] > t0 - XA.W:
                for i in range(10): sm[i] += e[1 + i]
                nb += e[9] > 0; ns += e[10] > 0
        fl = lambda b, s_: (b / (b + s_)) if (b + s_) > 0 else None
        tb = sum(x[1] for x in S_.tr if x[0] > t0 - XA.W); ts = sum(x[2] for x in S_.tr if x[0] > t0 - XA.W)
        f, tot = S_.force(S_.lv, S_.th, top=S_.lvn) if S_.th else (None, {'a': None, 'b': None})
        rd = lambda x: None if x is None else round(float(x), 3)
        md = XA.mid(S_.lv); o = self.cfg(); q = S_.q; tt = t0 % 86400
        return {'t': f'{tt // 3600:02d}:{tt % 3600 // 60:02d}:{tt % 60:02d}', 'fl': rd(fl(sm[8], sm[9])), 'fla': rd(fl(sm[0], sm[1])),
                'bv': round(sm[8]), 'sv': round(sm[9]), 'nb': nb, 'ns': ns, 'f': rd(f),
                'sb': None if tot['b'] is None else round(tot['b']), 'sa': None if tot['a'] is None else round(tot['a']),
                'tr': rd(fl(tb, ts)), 'tc': rd(fl(S_.cum_b, S_.cum_s)), 'th': round(S_.th) if S_.th else None,
                'thq': round(S_.th / md, 1) if (S_.th and md) else None, 'm': o['m'], 'v': o['v'], 'n': S_.lvn,
                'adv': round((self.adv.get(self.ss) or {}).get('adv') or 0) or None, 'an': (self.adv.get(self.ss) or {}).get('n'),
                'ok': round(q['trade_vol'] / q['acml_vol'], 3) if q['acml_vol'] > 0 else None, 'u': rd(S_.u_share(S_.lv)),
                'p': round(md / self.MULT, 3) if md else None, 'hc': S_.hcls, 'rs': q['resync'], 'ss': self.ss, 'fut': 1, 'r30': self.r30(),
                'ne': S_.n_ent, 'cnt': self.cnt, 'nt': self.n['t'], 'nbk': self.n['b']}

    def snap(self):
        if not self.ok or not self.st: return {}
        with self.lk:
            try:
                self.drain(self.KEY); o = self.one()
            except Exception as e: self.on_err(e); return {}
        if o is None: return {}
        if time.time() - self.t_up > 120: o['old'] = 1                                       # 2분 넘게 새 값 없음
        self.last_fl = (o['fl'], self.t_up)
        return {self.KEY: o}

    def delta(self, every=1.0):
        return super().delta(every)


FB = FutBoard()


class MiniFutBoard(FutBoard):
    """2026-12-16 미니 코스피200 선물 입출강도 — 같은 TR(낮 H0IF·밤 H0MF), 거래승수 5만 원. 전 한 달 평균 거래대금('p' 기준)은 아직 안 씀"""
    KEY = 'K200MF'; MULT = MINI_MULT; NAME = '미니 선물'

    def adv_need(self, d): return None


class StkFutBoard(FutBoard):
    """2026-12-16 주식선물 입출강도 — H0ZFASP0(호가 10단계)·H0ZFCNT0(체결: 현재가 2번 칸), 거래승수 10주. 열쇠 = 'F' + 기초 종목 코드"""
    ASP, CNT = ('H0ZFASP0',), ('H0ZFCNT0',)
    MULT = STKF_MULT; NLV = 10
    CI = (2, 9, 10)
    AI = {'ap': 2, 'bp': 12, 'ac': 22, 'bc': 32, 'aq': 42, 'bq': 52, 'ta': 64, 'tb': 65, 'min': 66}

    def __init__(self, u, clock=time.time):
        self.KEY = 'F' + u; self.NAME = f'주식선물 {u}'; super().__init__(clock)

    def adv_need(self, d): return None


FBm = MiniFutBoard()
FZB = {}                                 # 주식선물 코드 → StkFutBoard (want_subs 가 그날 근월물로 만듦)


def fz_set(zs):
    """그날 받을 주식선물 {선물 코드: 기초 종목} — 새 코드면 판을 만들어 켬(월물이 바뀌면 새 판)"""
    for fc_, u in zs.items():
        if fc_ not in FZB:
            b = StkFutBoard(u); b.boot(); FZB[fc_] = b; log('주식선물 입출강도 켬', u, fc_)


def fut_snap(delta=False):
    """미니·주식선물 판의 지금 값(xf 에 덧붙임 — 판 화면은 아직 안 씀, 연구는 원자료로)"""
    out = {}
    for b in [FBm] + list(FZB.values()):
        try: d = b.delta() if delta else b.snap()
        except Exception: d = None
        if d: out.update(d)
    return out


# ───────────────────────── 주식선물 칸(2026-12-28 사용자 "주식선물 종목도 추가") ─────────────────────────
#   고른 것: 주식선물이 있는 모든 종목 · 값은 실전 토큰 · 값·등락·시고저·거래량·호가 잔량 합 + 입출·세력·체결강도 추이 + 주식 대비 괴리 + 미결제약정·증감 ·
#   최근월물만(만기 다음 날 다음 달물) · 주식 자세히 창에 선물 한 줄.
#   칸 열쇠 = 'F' + 기초 종목 코드(종목 칸 'k':'x'). 실전 키 웹소켓은 낮에 지금판 수집기(reach/rt.py)가 쥐고 있어(같은 키로 둘째 접속은 거절)
#   그 접속에 칸의 주식선물을 등록하고(reach/fxrec.py — 41칸 중 3칸은 늘 비움, 원래 받던 것이 먼저) 원문을 중계 watchzf 채널(_zr)로 넘겨받아
#   ★ 종목 선물과 같은 계산(StkFutBoard)으로 입출·세력·체결강도를 낸다. 실전 줄이 먼저 — ★ 종목 선물을 칸에 넣었으면 실전 줄이 20초 넘게 끊길 때만
#   이 작업 모의 접속(ZF 칸) 줄로 판·값을 이어 감(한 판에 두 길이 겹치지 않음). 칸에 없는 ★ 종목 선물은 예전처럼 모의 접속(주식 자세히 창 선물 줄).
#   실시간이 20초 넘게 없으면(08:59 전·장 마감 뒤·실전 접속 칸이 모자람) 한국투자 조회(실전 키)로 장중 15~30초, 장 밖 10분마다.
ZF = {'fwd': {}, 'hb': {}, 'due': {}, 'ob': {}, 'n': 0, 'last': None, 'rest_n': 0, 'rest_bad': 0}
ZF_LIVE = 20                              # 실시간(모의 ★ 칸·실전 넘겨받기)이 이 초 넘게 없으면 조회로


def is_zf(c):
    """주식선물 칸 열쇠('F' + 기초 종목 코드 6자리 — 숫자·영문 대문자)"""
    return isinstance(c, str) and len(c) == 7 and c[0] == 'F' and c[1:].isalnum() and c[1:] == c[1:].upper() and c[1].isdigit()


def zf_cells():
    with S.lock: return [c for c in S.specials if is_zf(c)]


def zf_rev(d=None):
    """그날 최근월물 선물 코드 → 칸 열쇠(주식선물 칸만)"""
    d = d or now().date(); out = {}
    for key in zf_cells():
        fc_ = stkf_code(key[1:], d)
        if fc_: out[fc_] = key
    return out


def zf_board(fc_, key):
    b = FZB.get(fc_)
    if b is None:
        b = StkFutBoard(key[1:]); b.boot(); FZB[fc_] = b; log('주식선물 칸 입출강도 켬', key, fc_)
    return b


def zf_keys():
    """판(입출강도 계산)이 있는 주식선물 열쇠 — ★ 종목 선물 + 칸에 넣은 주식선물"""
    return {b.KEY for b in list(FZB.values())}


def zf_quote(tr, r, key, src='w'):
    """주식선물 원문 한 줄 → 칸 값(모의 ★ 칸·실전 넘겨받기 공통). 칸 자리는 2026-12-24 실전 기록(A11701)으로 확인:
    H0ZFCNT0 — 1 체결 시각 · 2 현재가 · 3 부호(4·5 내림) · 4 전일 대비 · 5 등락률 · 6~8 시·고·저 · 10 누적 거래량 · 11 누적 거래대금 · 12 이론가 ·
    13 시장 베이시스(선물 − 주식) · 18 미결제약정 · 19 미결제 증감 · 34·35 매도·매수 1호가 / H0ZFASP0 — 2 매도 1호가 · 12 매수 1호가 · 64·65 총 매도·매수 잔량"""
    if not key or not r: return
    t = str(r[1]) if len(r) > 1 else ''; ts = f'{t[:2]}:{t[2:4]}:{t[4:6]}' if len(t) >= 6 else None
    if tr == 'H0ZFCNT0' and len(r) > 35:
        p = fnum(r[2])
        if not p or p <= 0: return
        sg = str(r[3]).strip(); dv = fnum(r[4]); rt_ = fnum(r[5])
        if dv is not None and sg in ('4', '5') and dv > 0: dv = -dv
        if rt_ is not None and sg in ('4', '5') and rt_ > 0: rt_ = -rt_
        pb = fnum(r[11])
        setq(key, {'p': p, 'b': round(p - dv) if dv is not None else None, 'r': rt_, 'o': fnum(r[6]) or None, 'h': fnum(r[7]) or None, 'l': fnum(r[8]) or None,
                   'v': fnum(r[10]), 'm': round(pb / 1e8, 1) if pb is not None else None, 'thp': fnum(r[12]) or None, 'bz': fnum(r[13]),
                   'oi': fnum(r[18]), 'oid': fnum(r[19]), 'a1': fnum(r[34]) or None, 'b1': fnum(r[35]) or None, 't': ts, 'ss': 'day', 'code': r[0], 'tz': time.time()}, src)
        with S.lock: b_ = (S.q.get(key) or {}).get('b')
        put_pt(key, p, b_, ss='day')
    elif tr == 'H0ZFASP0' and len(r) > 65:
        set_ob(key, fnum(r[64]), fnum(r[65]), fnum(r[2]) or None, fnum(r[12]) or None, 'w', ts)
        with S.lock:
            if key in S.q: S.q[key]['tz'] = time.time()


def on_zf(j):
    """실전 접속(reach/rt.py · reach/fxrec.py)이 중계 watchzf 로 넘긴 주식선물 원문 {_zr: r = [[받은ms, TR, 원문], …]} · 살아 있음 {_zh}"""
    t = j.get('type')
    if t == '_zh':
        ZF['hb'] = {'at': time.time(), 'live': list(j.get('live') or [])[:40], 'want': list(j.get('want') or [])[:40], 'k': j.get('k'), 'room': j.get('room'), 'why': j.get('why')}
        return
    if t != '_zr' or not isinstance(j.get('r'), list): return
    tag = (j.get('job'), j.get('seq'))
    if ZF['last'] is not None and tag[0] == ZF['last'][0] and isinstance(tag[1], int) and isinstance(ZF['last'][1], int) and tag[1] <= ZF['last'][1]: return   # 같은 글 두 번(다시 붙음)
    ZF['last'] = tag; rev = zf_rev(); n = 0
    for x in j['r']:
        try: _ms, tr, body = x
        except (TypeError, ValueError): continue
        if tr not in ('H0ZFASP0', 'H0ZFCNT0'): continue
        r = str(body).split('^'); fc_ = r[0] if r else ''
        key = rev.get(fc_)                                    # 실전 접속이 먼저 — ★ 종목 선물을 칸에 넣었으면 모의 접속 줄은 이 동안 판·값에 안 씀(parse_ws)
        if not key: continue
        b = zf_board(fc_, key); b.on(tr, r); zf_quote(tr, r, key, 'z'); ZF['fwd'][fc_] = time.time(); n += 1
    ZF['n'] += n; S.feeds['zf'] = time.time()


def zf_rest_pick(keys, t, live_win):
    """조회할 주식선물 칸 하나(실시간이 ZF_LIVE 초 넘게 없는 것 가운데 가장 오래 기다린 것) — 장중 15~30초, 장 밖은 처음 한 번 뒤 10분"""
    stale = []
    with S.lock:
        for key in keys:
            o = S.q.get(key) or {}
            if live_win and t - o.get('tz', 0) < ZF_LIVE: continue
            stale.append((key, bool(o.get('p'))))
    if not stale: return None
    best = None
    for key, has in stale:
        due = ZF['due'].get(key, 0.0)
        if due <= t and (best is None or due < best[0]): best = (due, key, has)
    if not best: return None
    iv = max(15.0, min(30.0, 3.0 * len(stale))) if live_win else (600.0 if best[2] else 60.0)     # 값을 아직 못 받은 칸은 장 밖에도 1분 뒤 다시
    ZF['due'][best[1]] = t + iv
    return best[1]


def zf_rest(k, key, live_win, d):
    """한국투자 선물 현재가(FHMIF10000000, 시장 JF) 한 번 — 장중에는 두 번에 한 번 호가 합(FHMIF10010000)도"""
    fc_ = stkf_code(key[1:], d)
    if not fc_: return
    if live_win and ZF['ob'].get(key):
        ZF['ob'][key] = False; v = do_fut_ob(k, fc_, 'JF')
        if v: set_ob(key, v['a'], v['d'], v.get('a1'), v.get('b1'), 'r', v.get('tob'))
        return
    ZF['ob'][key] = True
    r = k.get(FQ + 'inquire-price', 'FHMIF10000000', {'FID_COND_MRKT_DIV_CODE': 'JF', 'FID_INPUT_ISCD': fc_}, tries=1); ZF['rest_n'] += 1
    o = one(r, 'output1')
    g = lambda *ns: next((fnum(o.get(n_)) for n_ in ns if fnum(o.get(n_)) is not None), None)
    p = g('futs_prpr')
    if not p: ZF['rest_bad'] += 1; return
    sg = str(o.get('prdy_vrss_sign') or '').strip(); dv = g('futs_prdy_vrss'); rt_ = g('futs_prdy_ctrt')
    if dv is not None and sg in ('4', '5') and dv > 0: dv = -dv
    if rt_ is not None and sg in ('4', '5') and rt_ > 0: rt_ = -rt_
    b = g('futs_sdpr', 'futs_prdy_clpr') or (round(p - dv) if dv is not None else None)
    pb = g('acml_tr_pbmn')
    setq(key, {'p': p, 'b': b, 'r': rt_ if rt_ is not None else (round((p / b - 1) * 100, 2) if b else None), 'o': g('futs_oprc') or None, 'h': g('futs_hgpr') or None,
               'l': g('futs_lwpr') or None, 'v': g('acml_vol'), 'm': round(pb / 1e8, 1) if pb is not None else None, 'thp': g('hts_thpr') or None,
               'bz': g('mrkt_basis'), 'oi': g('hts_otst_stpl_qty'), 'oid': g('otst_stpl_qty_icdc'), 'ss': 'day', 'code': fc_,
               't': now().strftime('%H:%M:%S')}, 'r')
    if live_win: put_pt(key, p, b, ss='day')


def zf_status_safe():
    """상태 글에 넣는 주식선물 칸 상태 — 무엇이 잘못돼도 값 글(q)은 그대로 나가게"""
    try: return zf_status()
    except Exception as e: return {'why': type(e).__name__}


def zf_status():
    """판 위 상태(실시간 41칸 칸 아래 한 줄) — 칸에 넣은 주식선물이 어디서 값을 받는지"""
    t = time.time(); rev = zf_rev(); out = {'cells': [], 'hb': None}
    with S.lock: q = {k_: (S.q.get(k_) or {}) for k_ in rev.values()}
    for fc_, key in rev.items():
        src = 'real' if t - ZF['fwd'].get(fc_, 0) < ZF_LIVE else 'mock' if fc_ in KX.get('zf', ()) else 'rest' if q[key].get('p') else 'none'
        out['cells'].append([key, fc_, src])
    h = ZF['hb']
    if h: out['hb'] = {'age': round(t - h['at'], 1), 'live': len(h.get('live') or []), 'want': len(h.get('want') or []), 'room': h.get('room'), 'why': h.get('why')}
    out['n'] = ZF['n']; out['rest'] = ZF['rest_n']; out['rest_bad'] = ZF['rest_bad']
    return out


class FutRec:
    """2026-12-16 사용자 "선물 입출강도" → "코스피200 선물 원자료 기록"(+ 미니·주식선물): 선물 호가·체결 원문을 받은 순서 그대로 적는다
    (낮 모의 키 H0IFASP0·H0IFCNT0·H0ZFASP0·H0ZFCNT0, 밤 실전 키 H0MFASP0·H0MFCNT0). 1초~3분 연구(xray/flowfut.py)가 같은 FutBoard 계산으로 다시 돌림.
    --out/fx/fx_날짜_작업_시.csv(한 시간마다 새 파일) 줄 = 받은ms(KST 하루 안),TR,원문 필드(^). 저장 단계가 gzip 해 릴리스 futrec-YYYY-MM 에 올림. 판 값·계산에는 손대지 않음"""
    def __init__(self):
        self.dir, self.f, self.key = None, None, None; self.n = {}; self.err = 0; self.files = 0; self.t_flush = time.time()

    def open(self, out):
        if not out: return
        try: self.dir = os.path.join(out, 'fx'); os.makedirs(self.dir, exist_ok=True); log('선물 원자료 기록 준비 →', self.dir)
        except Exception as e: log('선물 원자료 기록 폴더를 못 만듦', type(e).__name__); self.dir = None

    def _file(self):
        n = now(); key = f'fx_{n:%Y-%m-%d}_{JOB_ID}_{n:%H}'
        if key != self.key:
            if self.f:
                try: self.f.close()
                except Exception: pass
            self.f = None; self.key = key
            try: self.f = open(os.path.join(self.dir, key + '.csv'), 'a', encoding='utf-8'); self.files += 1
            except Exception: self.err += 1
        return self.f

    def on(self, tr, r):
        if not self.dir or not r: return
        try:
            f = self._file()
            if f is None: return
            f.write(f'{int((time.time() + 9 * 3600) % 86400 * 1000)},{tr},' + '^'.join(r) + '\n'); self.n[tr] = self.n.get(tr, 0) + 1
            if time.time() - self.t_flush > 2: self.t_flush = time.time(); f.flush()
        except Exception: self.err += 1

    def close(self):
        if self.f:
            try: self.f.close()
            except Exception: pass
            self.f = None
        if self.dir: log('선물 원자료 기록 끝', self.n, '· 파일', self.files, '· 쓰기 오류', self.err)


FR = FutRec()


def xf_merge(a, b):
    if not b: return a
    out = dict(a or {}); out.update(b); return out


# ───────────────────────── 큰 칸 내용(2026-12-14 사용자 "종목 칸들의 칸을 각각 크기 조절 … 크기를 키우면 보이는 내용도 수정가능 하도록") ─────────────────────────
#   호가 10단계 표: 어느 기기든 칸 내용에 '호가 10단계'를 켠 종목(중계 합친 목록의 ob)만, 통합 호가(H0UNASP0)가 올 때 가격·잔량 10단계를 적어 1초마다 바뀐 것만 보냄(lv).
#   입출강도·세력강도 추이: 15초마다 본 값의 분별 마지막 값을 20시간 적어 두고 2분 눈금으로 120초마다 보냄(sx — 중계가 기억, 토막이 바뀌면 이어받음).
LV = {'want': set(), 'lv': {}, 'dirty': set()}
XH = {}                                 # 종목 → {분(epoch): (입출강도 %, 세력강도 %, 체결강도 %)} — 2026-12-17 체결강도 더함(사용자 "상단 그래프 바로 밑에 입출강도 세력강도 체결강도 실시간 그래프 표시")


def lv_want(codes):
    w = {c for c in (codes or []) if isinstance(c, str) and 0 < len(c) <= 12}
    for c in [c for c in LV['lv'] if c not in w]: LV['lv'].pop(c, None); LV['dirty'].discard(c)
    LV['want'] = w


def lv_set(r):
    """통합 호가 한 줄 → [매도 가격 10, 매도 잔량 10, 매수 가격 10, 매수 잔량 10](1호가부터)"""
    try: v = [[int(float(x or 0)) for x in r[3:13]], [int(float(x or 0)) for x in r[23:33]], [int(float(x or 0)) for x in r[13:23]], [int(float(x or 0)) for x in r[33:43]]]
    except (TypeError, ValueError): return
    if LV['lv'].get(r[0]) != v: LV['lv'][r[0]] = v; LV['dirty'].add(r[0])


# 매물대 표(2026-12-14 사용자 "실제 거래가격 별로 매물대 표로 정리해서 표시" — 고른 것: 전체 체결 + 세력 표시 · 전부(칸 안에서 넘겨 보기) · 큰 칸 내용에 새로 추가 · 실시간(★) 종목만 · 오늘 하루)
#   통합 체결(넥스트레이드에 없는 종목은 KRX 체결)이 올 때마다 실제 체결가별로 [거래량, 매수 체결(매도호가를 산 쪽), 매도 체결(매수호가에 판 쪽)]을 쌓는다 — 오늘 하루(날이 바뀌면 비움).
#   세력 표시 = 그 값에서 체결된 세력 주문(XRBoard 가격 장부 pb): 세력 매수 주문 체결·세력 매도 주문 체결.
#   보내기: vp(어느 기기든 칸 내용에 '매물대 표'가 보이는 종목만, 15초) · vpa(체결을 받는 종목 전부, 120초 — 새 토막이 이어받는 값, 화면도 처음 보일 때 씀). 중계가 둘 다 기억.
VP = {'day': None, 't': {}, 'ac': {}, 'fr': {}, 'want': set(), 'dirty': {}, 'pk': {}}


def vp_day():
    d = now().strftime('%Y-%m-%d')
    if VP['day'] != d: VP.update(day=d, t={}, ac={}, fr={}, dirty={}, pk={})
    return d


# 2026-12-22 사용자 "최다거래 위치가 표기된 시간 표시, 과거 현재 일 최다거래 % 기록표 추가" — 오늘 최다 거래 값(거래량이 가장 많은 체결가)과
#   그 값이 최다 거래가 된 때(그 체결의 거래소 시각 HHMMSS — 그 뒤로 지금까지 최다 거래)·바뀐 횟수. 체결마다 한 번 견주기만(가벼움), 탈이 나도 체결 처리는 그대로.
#   같은 거래량이면 먼저 닿은 값이 그대로(화면은 최다 거래 값이 같을 때만 시각을 보임).
def pk_note(c, px, v, tm):
    try:
        pk = VP.setdefault('pk', {}); k = pk.get(c)
        if k is None: pk[c] = [px, v, str(tm or '')[:6] or None, 1]
        elif px == k[0]: k[1] = v
        elif v > k[1]: k[0] = px; k[1] = v; k[2] = str(tm or '')[:6] or None; k[3] += 1
    except Exception: pass


def pk_out(c):
    """보낼 꼴 {p 최다 거래 값, t 최다 거래가 된 때(HHMMSS, 모르면 None), n 오늘 바뀐 횟수}"""
    try:
        k = (VP.get('pk') or {}).get(c)
        return {'p': k[0], 't': k[2], 'n': k[3]} if k else None
    except Exception: return None


def vp_add(r):
    try: px = int(float(r[2])); v = float(r[12])
    except (TypeError, ValueError, IndexError): return
    if px <= 0 or v <= 0: return
    if VP.get('chk', 0) < time.time(): VP['chk'] = time.time() + 30; vp_day()          # 날짜 확인은 30초에 한 번
    c = r[0]; t = VP['t'].get(c)
    if t is None: t = VP['t'][c] = {}; VP['fr'].setdefault(c, (r[1] or '')[:4])
    row = t.get(px)
    if row is None: row = t[px] = [0.0, 0.0, 0.0]
    VP['dirty'].setdefault(c, set()).add(px)
    row[0] += v; pk_note(c, px, row[0], r[1]); cls = (r[21] or '').strip() if len(r) > 21 else ''
    if cls == '1': row[1] += v
    elif cls == '5': row[2] += v
    ac = fnum(r[13]) if len(r) > 13 else None
    if ac: VP['ac'][c] = ac


def build_vpd():
    """매물대 표 바뀐 줄만(2026-12-16 사용자 "… 실시간") — 2초마다, 체결 받는 종목 전부: items {종목: {r: [[값, 거래량, 매수 체결, 매도 체결, 세력 매수 체결, 세력 매도 체결], …], ac}}.
    줄 값은 그때까지의 합(더하는 값이 아님)이라 화면은 같은 값 줄을 바꿔 끼우기만 하면 됨. 전체 표(vpa 120초·vp 15초)가 바로잡는 기준."""
    dirty, VP['dirty'] = VP['dirty'], {}
    if not dirty: return None, None
    d = vp_day(); items = {}; n = 0
    with XB.lk:
        for c, ps in dirty.items():
            t = VP['t'].get(c)
            if not t: continue
            S_ = XB.st.get(c); pb = (S_.pb if S_ is not None and S_.pb else None) or {}; rows = []
            for p_ in sorted(ps, reverse=True)[:80]:
                row = t.get(p_)
                if row is None: continue
                f_ = pb.get(float(p_)) or (0.0, 0.0); rows.append([p_, round(row[0]), round(row[1]), round(row[2]), round(f_[0]), round(f_[1])])
            if rows: items[c] = {'r': rows, 'ac': round(VP['ac'].get(c) or 0) or None, 'pk': pk_out(c)}; n += len(rows)
    if not items: return None, None
    m = {'type': 'vpd', 'v': 1, 'id': JOB_ID, 'ts': int(time.time() * 1000), 'date': d, 'items': items}
    return m, json.dumps(m, ensure_ascii=False, separators=(',', ':'))


def build_vp(all_=False):
    """값 높은 순 나란한 줄: p 값 · v 거래량 · b 매수 체결 · s 매도 체결 · fb 세력 매수 주문 체결 · fs 세력 매도 주문 체결 · ac 그 종목 오늘 누적 거래량(받은 마지막 값) · fr 세기 시작한 때(HHMM)"""
    d = vp_day(); items = {}
    with XB.lk:
        for c, t in VP['t'].items():
            if not t or (not all_ and c not in VP['want']): continue
            S_ = XB.st.get(c); pb = (S_.pb if S_ is not None and S_.pb else None) or {}
            ps = sorted(t, reverse=True); g = lambda p_, k: round((pb.get(float(p_)) or (0.0, 0.0))[k])
            items[c] = {'p': ps, 'v': [round(t[p_][0]) for p_ in ps], 'b': [round(t[p_][1]) for p_ in ps], 's': [round(t[p_][2]) for p_ in ps],
                        'fb': [g(p_, 0) for p_ in ps], 'fs': [g(p_, 1) for p_ in ps], 'ac': round(VP['ac'].get(c) or 0) or None, 'fr': VP['fr'].get(c), 'pk': pk_out(c)}
            if all_:                         # 2026-12-23 날마다 거래량(전 20거래일 평균 거래량 계산용) — 전체 표(120초)에만
                dv = dv_out(c)
                if dv: items[c]['dv'] = dv
    m = {'type': 'vpa' if all_ else 'vp', 'v': 1, 'id': JOB_ID, 'ts': int(time.time() * 1000), 'date': d, 'at': now().strftime('%H:%M:%S'), 'items': items}
    return m, json.dumps(m, ensure_ascii=False, separators=(',', ':'))


def vp_restore(j):
    """앞 작업이 보낸 오늘 매물대 표(vpa 전부 + vp 고른 종목)를 이어받음 — 값마다 큰 쪽. 세력 체결은 XRBoard 씨앗(pa_seed)의 값별 줄을 이 표의 것으로 넓힘(pa 글은 16줄뿐)"""
    d = vp_day(); n = 0
    for key in ('vpa', 'vp'):
        m = j.get(key)
        if not isinstance(m, dict) or m.get('date') != d: continue
        for c, it in (m.get('items') or {}).items():
            try:
                t = VP['t'].setdefault(c, {}); rows = []
                for i, p_ in enumerate(it['p']):
                    p_ = int(p_); row = t.setdefault(p_, [0.0, 0.0, 0.0])
                    for k, name in enumerate(('v', 'b', 's')): row[k] = max(row[k], float(it[name][i]))
                    fb, fs = float(it['fb'][i]), float(it['fs'][i])
                    if fb or fs: rows.append([p_, fb, fs])
                if it.get('ac'): VP['ac'][c] = max(VP['ac'].get(c) or 0, float(it['ac']))
                if it.get('fr') and (c not in VP['fr'] or str(it['fr']) < VP['fr'][c]): VP['fr'][c] = str(it['fr'])
                sd = XB.pa_seed.get(c)
                if isinstance(sd, dict) and rows and len(rows) >= len(sd.get('lv') or []): sd['lv'] = rows
                n += 1
            except (TypeError, ValueError, KeyError, IndexError): continue
    pk_restore(j, d)
    return n


def pk_restore(j, d):
    """2026-12-22 이어받은 표의 최다 거래 값이 앞 작업이 보낸 값(pk)과 같으면 그 시각·횟수를 이어받음 — 다르면 시각은 모름(None, 화면 '확인 불가').
    같은 거래량이면 높은 값(화면과 같은 고르기). 탈이 나도 이어받기는 그대로."""
    try:
        saved = {}
        for key in ('vpa', 'vp'):
            m = j.get(key)
            if not isinstance(m, dict) or m.get('date') != d: continue
            for c, it in (m.get('items') or {}).items():
                k = it.get('pk') if isinstance(it, dict) else None
                if isinstance(k, dict) and k.get('p') is not None and (c not in saved or (m.get('ts') or 0) >= saved[c][0]): saved[c] = (m.get('ts') or 0, k)
        pk = VP.setdefault('pk', {})
        for c, t in VP['t'].items():
            if not t: continue
            px = max(t, key=lambda p_: (t[p_][0], p_)); k = (saved.get(c) or (0, None))[1]
            try: same = k is not None and int(k.get('p')) == px
            except (TypeError, ValueError): same = False
            pk[c] = [px, t[px][0], (str(k.get('t'))[:6] if k.get('t') else None) if same else None, int((k or {}).get('n') or (1 if same else 0))]
    except Exception: pass


XHD = set()                             # 2026-12-24 추이가 새 정의(빠른 막대의 1분 평균, XF_DEF)인 종목


def xh_note(xf):
    m = int(time.time() // 60); pc = lambda v: None if v is None else int(round(v * 100))
    for c, o in (xf or {}).items():
        if not isinstance(o, dict): continue
        if 'fl30' in o:                     # 2026-12-24 종목 — 판에 보이는 빠른 막대(입출 30초 · 세력 최우선 · 체결 10초)의 1분 평균
            XHD.add(c)
            for mm, v in XB.minute(c): XH.setdefault(c, {})[mm] = v
            continue
        if o.get('old') or (o.get('fl') is None and o.get('f') is None): continue
        XH.setdefault(c, {})[m] = (pc(o.get('fl')), pc(o.get('f')), pc(o.get('tr')))


def build_sx():
    lo = int(time.time() // 60) - 20 * 60
    for c in list(XH):
        for mm in [mm for mm in XH[c] if mm < lo]: XH[c].pop(mm, None)
        if not XH[c]: XH.pop(c, None)
    for step in (1, 2, 4, 6, 10):           # 2026-12-17 1분 눈금을 먼저(글 한도 안이면) — 자세히 창 실시간 추이 그래프
        items = {}
        for c, h in XH.items():
            ms = sorted(h); t0 = ms[0] - ms[0] % step; fl = []; f = []; tr = []; i = 0
            for mm in range(t0, ms[-1] + 1, step):
                a = b = e = -1
                while i < len(ms) and ms[i] < mm + step:
                    v = h[ms[i]]; a = -1 if v[0] is None else v[0]; b = -1 if v[1] is None else v[1]
                    e = -1 if len(v) < 3 or v[2] is None else v[2]; i += 1
                fl.append(a); f.append(b); tr.append(e)
            items[c] = {'t0': t0, 's': step, 'fl': fl, 'f': f, 'tr': tr}
            if c in XHD: items[c]['d'] = XF_DEF
        m = {'type': 'sx', 'v': 1, 'id': JOB_ID, 'ts': int(time.time() * 1000), 'date': now().strftime('%Y-%m-%d'), 'items': items}
        s = json.dumps(m, ensure_ascii=False, separators=(',', ':'))
        if len(s) <= 185000: break
    return m, s


def xh_restore(sx):
    if not isinstance(sx, dict) or time.time() * 1000 - (sx.get('ts') or 0) > 20 * 3600e3: return 0
    n = 0
    for c, it in (sx.get('items') or {}).items():
        try:
            if it.get('d') == XF_DEF: XHD.add(c)
            elif not (c.startswith('K200') or (c[:1] == 'F' and len(c) == 7)): continue              # 선물이 아니면(종목) 2026-12-24 앞 정의(5분 창)로 적힌 종목 추이는 이어받지 않음 — 두 정의가 한 선에 섞이지 않게(그날 기록은 밤에 원문으로 새 정의로 다시 계산)
            t0, st = int(it['t0']), int(it['s']); h = XH.setdefault(c, {})
            trs = it.get('tr') if isinstance(it.get('tr'), list) else []          # 2026-12-17 전 체결강도 없는 옛 글도 그대로
            for j, (a, b) in enumerate(zip(it['fl'], it['f'])):
                e = trs[j] if j < len(trs) else -1
                if a < 0 and b < 0 and e < 0: continue
                h.setdefault(t0 + j * st, (None if a < 0 else int(a), None if b < 0 else int(b), None if e < 0 else int(e)))
            n += 1
        except (TypeError, ValueError, KeyError): continue
    return n


def parse_nf(msg):
    """야간선물 실시간(실전 키 접속) 글 — 호가·체결을 선물 입출강도로"""
    try: _, tr, cnt, body = msg.split('|', 3)
    except ValueError: return
    f = body.split('^'); n = max(1, int(cnt or 1)); w = len(f) // n
    for i in range(n):
        r = f[i * w:(i + 1) * w]
        if SAM is not None: SAM.on_ws(tr, r)                                   # 2026-12-24 삼성전자 분석창 고리 — 야간선물(낮 접속 parse_ws 와 다른 길이라 빠져 있던 것, 예외는 고리 안에서 삼킴)
        if tr in ('H0MFASP0', 'H0MFCNT0'):
            FR.on(tr, r)                                                       # 2026-12-16 선물 원자료 기록
            if r and r[0] == MINI['ncode']: FBm.on(tr, r); S.ws['nmf'] = S.ws.get('nmf', 0) + 1
            else: FB.on(tr, r); S.ws['nf_msgs'] = S.ws.get('nf_msgs', 0) + 1


def nf_set(**kw):
    o = dict(S.ws.get('nf') or {}); o.update(kw)
    if o != S.ws.get('nf'): S.ws['nf'] = o; S.plan_dirty = True


def keepalive(ws):
    """접속 확인 신호(TCP keepalive) — 20초 조용하면 운영체제가 '길이 살아 있는지' 10초마다 묻고, 답이 없으면(약 50초) 접속을 닫는다 → 아래 고리들이 원래대로 다시 붙음(2026-12-29).
    까닭: 모의 접속이 '끊김' 알림 없이 길만 끊긴 일이 두 번 있었음(12-28 08:50~08:59 · 16:06~16:22 — 고리는 켜짐으로 보이는데 10건이 모두 멈춤, 무언가를 보낼 때에야 알아챔).
    한국투자에 글을 보내거나 등록·호출을 늘리지 않음(운영체제끼리 주고받는 빈 신호). 시세가 조용할 뿐인 접속은 상대가 답하므로 끊지 않음. 못 켜도 그대로 진행."""
    try:
        import socket as so
        s = ws.transport.get_extra_info('socket'); s.setsockopt(so.SOL_SOCKET, so.SO_KEEPALIVE, 1)
        for o, v in (('TCP_KEEPIDLE', 20), ('TCP_KEEPINTVL', 10), ('TCP_KEEPCNT', 3), ('TCP_USER_TIMEOUT', 50000)):
            if hasattr(so, o): s.setsockopt(so.IPPROTO_TCP, getattr(so, o), v)
        return True
    except Exception as e: log('접속 확인 신호 켜기 실패(그대로 진행)', type(e).__name__, str(e)[:60]); return False


async def night_fut_loop(A, H):
    """야간선물 호가·체결 — 실전 키 웹소켓(18:00~06:00). 낮에는 장중 도달 확률 지금판(reach/rt.py)이 같은 키 접속을 쓰므로 밤에만 붙는다.
    토막이 바뀔 때 앞 작업이 접속을 놓을 때까지 'ALREADY IN USE' 면 기다렸다 다시 붙음. 첫 2분 안에 시세가 안 오면 다시 붙음(등록 응답은 작업 기록에)."""
    import websockets
    key, sec = os.environ.get('KIS_REAL_APP_KEY'), os.environ.get('KIS_REAL_APP_SECRET')
    if not (key and sec): nf_set(on=False, why='실전 키 없음'); return
    ak = None; fails = 0
    sm = lambda tr, c, on='1': json.dumps({'header': {'approval_key': ak, 'custtype': 'P', 'tr_type': on, 'content-type': 'utf-8'}, 'body': {'input': {'tr_id': tr, 'tr_key': c}}})
    while not S.stop:
        if not night_live(H): nf_set(on=False, why='야간장 밖'); await asyncio.sleep(20); continue
        n_ = now(); sd = n_.date() if hmn(n_) >= FUT_NIGHT[0] else n_.date() - timedelta(days=1)
        code = front_code(sd + timedelta(days=1))[0]                     # 야간 세션의 근월물(만기일 저녁장은 다음 월물 — kis/night.py contracts 와 같은 규칙)
        mcode = mini_code(sd + timedelta(days=1)); MINI['ncode'] = mcode     # 2026-12-16 미니 코스피200 야간(같은 규칙)
        try:
            if ak is None:
                import requests
                ak = await asyncio.to_thread(lambda: requests.post('https://openapi.koreainvestment.com:9443/oauth2/Approval', timeout=15,
                                                                   json={'grant_type': 'client_credentials', 'appkey': key, 'secretkey': sec}).json().get('approval_key'))
                if not ak: raise RuntimeError('실전 접속키 못 받음')
            async with websockets.connect('ws://ops.koreainvestment.com:21000', ping_interval=None, open_timeout=15, max_size=None) as ws:
                keepalive(ws)
                for tr in ('H0MFASP0', 'H0MFCNT0'): await ws.send(sm(tr, code)); await asyncio.sleep(0.2)
                for tr in ('H0MFASP0', 'H0MFCNT0'): await ws.send(sm(tr, mcode)); await asyncio.sleep(0.2)      # 2026-12-16 미니 야간 — 안 되면 등록 응답만 남고 코스피200 은 그대로
                t_conn = time.time(); got = 0; last = t_conn; shown = 0
                nf_set(on=True, code=code, why='')
                log('야간선물 실시간 붙음', code)
                while not S.stop and night_live(H):
                    try: m = await asyncio.wait_for(ws.recv(), timeout=2)
                    except asyncio.TimeoutError: m = None
                    if m and m[0] in '01':
                        parse_nf(m); got += 1; last = time.time(); fails = 0
                        if got == 1: nf_set(on=True, code=code, why='', since=now().strftime('%H:%M:%S'))
                        continue
                    if m:
                        try: j = json.loads(m)
                        except Exception: j = {}
                        h = j.get('header') or {}
                        if h.get('tr_id') == 'PINGPONG': await ws.send(m); continue
                        msg1 = str((j.get('body') or {}).get('msg1', ''))
                        if shown < 8: shown += 1; log('야간선물 등록 응답', h.get('tr_id'), h.get('tr_key') or code, msg1[:60])
                        if 'ALREADY IN USE' in msg1: nf_set(on=False, why='앞 작업이 아직 접속 중 — 기다림'); raise ConnectionError('in use')
                    if got == 0 and time.time() - t_conn > 120:
                        nf_set(on=False, why=f'{code} 시세가 2분 넘게 안 옴 — 다시 붙음'); raise RuntimeError('야간선물 시세가 2분 넘게 안 옴')
                    if got and time.time() - last > 180: raise RuntimeError('야간선물 시세가 3분 넘게 끊김')
        except Exception as e:
            fails += 1
            if fails in (1, 5) or fails % 50 == 0: log('야간선물 웹소켓 다시 붙기', fails, type(e).__name__, str(e)[:60])
            if fails % 20 == 0: ak = None
            await asyncio.sleep(5)


def ws_count(cur):
    """웹소켓 등록 수 — 판 칸(n: 통합 호가·선물 호가), 통합 체결(uc_n: 입출강도용), X-Ray 검증 기록(xr_n), 시간외 기록(ot_n)을 따로(판 화면의 '위쪽 40칸 호가 즉시 N건'에 섞이지 않게)"""
    kb = lambda tr, c: (tr == 'H0STASP0' and c in KX['asp']) or (tr == 'H0STCNT0' and c in KX['cnt'])     # 넥스트레이드에 없는 ★ 종목의 KRX 등록 = 판 칸
    xr = sum(1 for tr, c in cur if tr in ('H0STASP0', 'H0STCNT0') and c in XR.set and not kb(tr, c))
    uc = sum(1 for tr, c in cur if tr == 'H0UNCNT0' or (tr == 'H0STCNT0' and c in KX['cnt']))
    ot = sum(1 for tr, c in cur if tr in ('H0STOAA0', 'H0STOUP0'))
    fx = sum(1 for tr, c in cur if tr in ('H0ZFASP0', 'H0ZFCNT0') or (tr in ('H0IFASP0', 'H0IFCNT0') and c == MINI['code']))      # 2026-12-16 미니·주식선물
    fc = sum(1 for tr, c in cur if tr == 'H0IFCNT0' and c != MINI['code'])
    S.ws['n'] = len(cur) - xr - uc - ot - fc - fx; S.ws['xr_n'] = xr; S.ws['uc_n'] = uc; S.ws['ot_n'] = ot; S.ws['fc_n'] = fc; S.ws['fx_n'] = fx; S.ws['tot'] = len(cur)


# ───────────────────────── 넥스트레이드에 없는 종목은 KRX 호가·체결로(2026-12-14 09:28 첫 장중 확인) ─────────────────────────
#   확인: 관리 목록 10종목 중 5종목(주성엔지니어링·삼성전자우·디앤디파마텍·아이씨티케이·엑스게이트)은 통합 호가·체결(H0UNASP0·H0UNCNT0)이 한 줄도 안 와 입출강도 값이 없었음.
#   시험(watch/probe_nx.py): 그 5종목만 한국투자 넥스트레이드 종목 마스터에 없고 시장 구분 NX 현재가가 0 → 통합 실시간은 넥스트레이드 종목만 보냄.
#   → 넥스트레이드에 없는 종목은 KRX 호가·체결(H0STASP0·H0STCNT0)로 받아 같은 계산·기록에 넣는다(넥스트레이드 거래가 없으니 KRX = 통합, 칸 수도 같음).
#   ① 넥스트레이드 종목 마스터(공개 파일)에 없으면 KRX ② 마스터를 못 받았거나 마스터와 달리 통합 글이 안 오면(50초 넘게 거래량은 느는데 통합 글 없음) KRX 로 바꿈.
#   X-Ray 검증 종목과 겹치면 같은 등록을 같이 씀(칸을 두 번 세지 않음). 검증(xray/) 기록·계산은 그대로.
NXT_SRC = ('https://new.real.download.dws.co.kr/common/master/nxt_kospi_code.mst.zip', 'https://new.real.download.dws.co.kr/common/master/nxt_kosdaq_code.mst.zip')
NXT = {'set': None, 'at': 0.0}
SUB_SEEN = {}                                      # TR → 처음 등록 응답 rt_cd
KRX_ONLY = set()                                   # ② 통합 글이 안 와서 KRX 로 바꾼 종목(이 작업 동안)
UN_SEEN = {}                                       # 코드 → 통합 호가·체결을 처음 받은 때
UN_WAIT = {}                                       # 코드 → (지켜보기 시작한 때, 그때 누적 거래량)
KX = {'asp': set(), 'cnt': set(), 'xr': set(), 'zf': set()}     # 지금 KRX 로 받는 판 종목(호가 / 체결) · X-Ray 검증 등록 중인 종목 — parse_ws 가 봄 · 모의 접속 주식선물(2026-12-28 처음부터 빈 묶음)


def nxt_load():
    """넥스트레이드 종목 코드(한국투자 공개 마스터 2개). 못 받으면 None 그대로 — 그때는 ②만"""
    NXT['at'] = time.time(); got = set()
    try:
        for u in NXT_SRC:
            raw = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'watch-rt'}), timeout=20).read()
            z = zipfile.ZipFile(io.BytesIO(raw)); t = z.read(z.namelist()[0]).decode('cp949', errors='replace')
            got |= {x[0:9].strip() for x in t.splitlines() if len(x) > 30}
    except Exception as e:
        log('넥스트레이드 종목 목록 못 받음 — 통합 글이 안 오는 종목만 KRX 로', type(e).__name__, str(e)[:60]); return False
    if len(got) < 100 or '005930' not in got: log('넥스트레이드 종목 목록이 이상함(쓰지 않음)', len(got)); return False
    NXT['set'] = got; S.ws_resync = True; log(f'넥스트레이드 종목 {len(got)}개 읽음'); return True


def krx_feed(c):
    s = NXT['set']
    return c in KRX_ONLY or (s is not None and c not in s)


def un_quiet(un_on, m):
    """통합으로 등록했는데 통합 글이 한 줄도 안 온 종목 찾기 — 정규장에 50초 넘게 거래량(3초 조회)은 느는데 통합 글이 없으면 KRX 로"""
    if not (9 * 60 + 1 <= m < 15 * 60 + 20) or not S.ws.get('on'): UN_WAIT.clear(); return
    tnow = time.time()
    for c in un_on:
        if krx_feed(c) or c in UN_SEEN: UN_WAIT.pop(c, None); continue
        with S.lock: v = (S.q.get(c) or {}).get('v')
        w = UN_WAIT.get(c)
        if w is None: UN_WAIT[c] = (tnow, v); continue
        if (tnow - w[0] >= 50 and v is not None and w[1] is not None and v > w[1]) or (v is None and tnow - w[0] >= 120 and UN_SEEN):   # 판에 없는 종목은 3초 조회 거래량이 없음 — 다른 종목은 오는데 2분 넘게 조용하면
            KRX_ONLY.add(c); UN_WAIT.pop(c, None); log('통합 글이 안 옴 → KRX 호가·체결로 바꿈', c)


# ───────────────────────── 모의 키 웹소켓(실시간 41칸) ─────────────────────────
def want_subs(A, H):
    """2026-12-13 사용자 "실시간 체결 종목 41개를 관심 100 상단에 표시, 제거와 추가 기능 추가" — 등록 41칸을 우선순위대로 나눔:
    ① 통합 호가(관리 목록 종목) ② 선물 호가 ③ 통합 체결(① 종목 — 입출강도용) ④ X-Ray 검증(종목마다 호가·체결 두 칸).
    2026-12-13 사용자 "추가하고 제거는 암호를 넣기 … 여러 컴퓨터에서 접속" → 선택 "비밀번호 관리 목록으로 고정": ①은 각 기기 위쪽 40칸이 아니라
    중계 /xs 의 관리 목록(비밀번호로만 바뀜, 앞이 먼저). 목록을 아직 못 읽었으면 위쪽 40칸.
    2026-12-14 사용자 "100칸에서 종목을 빼도 수집은 계속 진행되도록" — 어느 기기 판에도 없는 목록 종목도 등록·기록·입출강도 계산을 계속함(예전 'nob' 없앰).
    사용자가 뺀 등록(off)은 건너뛰고, 자리가 모자라면 뒤 순위부터 밀린다(full). 계획은 S.ws['plan'] [종류, 코드, 상태, 칸 수] 로 판 위 '실시간 41칸'에 보임."""
    n = now(); m = hmn(n)
    day = A.mode == 'day' and kr_trading(n.date(), H) and 7 * 60 + 59 <= m < 20 * 60 + 1
    with S.lock: top = list(S.top); stocks = set(S.stocks); sp = set(S.specials)
    rt_ = XS.get('rt') or {}; off = set(rt_.get('off') or []); managed = bool(rt_.get('m'))
    out, plan = [], []; room = [WS_MAX]

    def put(kind, code, subs, live):
        if f'{kind}:{code}' in off: plan.append([kind, code, 'off', len(subs)]); return False
        if not (day and live): plan.append([kind, code, 'idle', len(subs)]); return False
        new = [x for x in subs if x not in out]                               # 이미 받는 등록(넥스트레이드에 없는 ★ 종목 + X-Ray 검증)은 칸을 다시 쓰지 않음
        if room[0] < len(new): plan.append([kind, code, 'full', len(subs)]); return False
        out.extend(new); room[0] -= len(new); plan.append([kind, code, 'on', len(new)]); return True

    src = list(dict.fromkeys(rt_.get('list') or [])) if managed else top
    un_quiet([c for k_, c, st_, _ in (S.ws.get('plan') or []) if k_ == 'UN' and st_ == 'on'], m)
    un_on = []; kx_a, kx_c, xr_on = set(), set(), set()
    for c in src:
        kx = krx_feed(c)                                                      # 넥스트레이드에 없는 종목 — KRX 호가·체결
        if put('UN', c, [('H0STASP0' if kx else 'H0UNASP0', c)], True):
            un_on.append(c)
            if kx: kx_a.add(c)
    if_on = False
    if 'K200F' in sp:
        live = 8 * 60 + 45 <= m < 15 * 60 + 46
        if_on = put('IF', 'K200F', [('H0IFASP0', front_code()[0] if live else '')], live)
    for c in un_on:
        if put('UC', c, [('H0STCNT0' if c in kx_a else 'H0UNCNT0', c)], True) and c in kx_a: kx_c.add(c)
    if UR.dir and OT_ON[0] <= m < OT_ON[1]:                                 # 2026-12-13 KRX 시간외(장후 종가·단일가) 호가·체결 — ★ 종목, 기록에만
        for c in (un_on if OT_USE else []): put('OT', c, [('H0STOAA0', c), ('H0STOUP0', c)], True)
    for c in XR.codes:
        if put('XR', c, [('H0STASP0', c), ('H0STCNT0', c)], bool(XR.f) and 8 * 60 + 59 <= m < 15 * 60 + 31): xr_on.add(c)
    if 'K200F' in sp:                                                       # 2026-12-13 선물 입출강도 — 선물 체결(호가는 위 IF 칸). 맨 뒤라 자리가 남을 때만(X-Ray 검증 12/15 끝나면 늘 남음)
        live = 8 * 60 + 45 <= m < 15 * 60 + 46
        put('FC', 'K200F', [('H0IFCNT0', front_code()[0] if live else '')], live and if_on)
    # 2026-12-16 사용자 "선물 입출강도"(빈 20칸) — 미니 코스피200 선물 2칸 + ★ 목록 종목의 주식선물(있는 종목만) 2칸씩. 맨 뒤 — 자리가 남을 때만, 판 칸과 상관없이(연구용 기록)
    live_f = 8 * 60 + 45 <= m < 15 * 60 + 46
    mc = mini_code(n.date()); MINI['code'] = mc
    # 2026-12-16 사용자 "항상 키의 한도가 넘지 않도록 … 기존에 수집중이던 자료가 절대 멈추지 않도록": 연구용 칸은 맨 뒤에서 남는 칸으로만(put 이 41칸을 넘기지 않음),
    #   EXTRA_SPARE 칸은 늘 비워 두고, 한국투자가 한도 넘음을 한 번이라도 답하면 이 작업 동안 끔(extra_off)
    ex = not S.ws.get('extra_off')
    if ex and room[0] - 2 >= EXTRA_SPARE: put('MF', 'K200MF', [('H0IFASP0', mc), ('H0IFCNT0', mc)], live_f)
    zs = {}
    for c in (src if ex else []):
        if room[0] - 2 < EXTRA_SPARE: break
        fc_ = stkf_code(c, n.date())
        if fc_ and put('ZF', c, [('H0ZFASP0', fc_), ('H0ZFCNT0', fc_)], 8 * 60 + 59 <= m < 15 * 60 + 46): zs[fc_] = c
    if zs: fz_set(zs)
    KX['zf'] = set(zs)
    KX['asp'], KX['cnt'], KX['xr'] = kx_a, kx_c, xr_on
    if sorted(kx_a) != S.ws.get('krx'): S.ws['krx'] = sorted(kx_a); S.plan_dirty = True
    XB.set_want({c for k_, c, st_, _ in plan if k_ == 'UC' and st_ == 'on'})
    if plan != S.ws.get('plan'): S.ws['plan'] = plan; S.plan_dirty = True
    S.ws['room'] = room[0]; S.ws['managed'] = managed
    return out


def parse_ws(msg):
    try: _, tr, cnt, body = msg.split('|', 3)
    except ValueError: return
    f = body.split('^'); n = max(1, int(cnt or 1)); w = len(f) // n
    for i in range(n):
        r = f[i * w:(i + 1) * w]
        if SAM is not None: SAM.on_ws(tr, r)                                 # 2026-12-24 삼성전자 분석창 고리(예외는 고리 안에서 삼킴)
        if tr in ('H0STASP0', 'H0STCNT0') and r and (r[0] in KX['xr'] or r[0] in KX['asp'] or r[0] in KX['cnt']):
            xr_ = r[0] in KX['xr']
            if xr_: XR.on(tr, r); XL.on(tr, r); S.ws['xr'] = S.ws.get('xr', 0) + 1      # X-Ray 검증 기록(판 표시값에는 안 씀)
            if tr == 'H0STCNT0':
                if r[0] in KX['cnt']: UR.on(tr, r); XB.on('H0UNCNT0', r); vp_add(r); S.ws['uc'] = S.ws.get('uc', 0) + 1     # 넥스트레이드에 없는 ★ 종목 — KRX 체결을 통합 체결 자리에
            elif r[0] in KX['asp'] and len(r) > 53:                                                              # KRX 호가를 통합 호가 자리에(칸 호가 + 입출강도 + 기록)
                t = r[1]; set_ob(r[0], fnum(r[43]), fnum(r[44]), fnum(r[3]), fnum(r[13]), 'w', f'{t[:2]}:{t[2:4]}:{t[4:6]}')
                XB.on('H0UNASP0', r); UR.on(tr, r)
                if r[0] in LV['want']: lv_set(r)                       # 2026-12-14 호가 10단계 표(넥스트레이드에 없는 종목은 KRX 호가)
            if not xr_: S.ws['msgs'] = S.ws.get('msgs', 0) + 1
            continue
        if tr in ('H0UNCNT0', 'H0UNASP0') and r and r[0] not in UN_SEEN: UN_SEEN[r[0]] = time.time()
        if tr == 'H0UNCNT0':                                           # 통합 체결 — 입출강도 계산 + ★ 종목 기록
            UR.on(tr, r); XB.on(tr, r); vp_add(r); S.ws['uc'] = S.ws.get('uc', 0) + 1; continue
        if tr in ('H0STOAA0', 'H0STOUP0'):                             # KRX 시간외 호가·체결 — 기록에만(2026-12-13)
            UR.on(tr, r); S.ws['ot'] = S.ws.get('ot', 0) + 1; continue
        if tr in ('H0UNASP0', 'H0STASP0', 'H0NXASP0') and len(r) > 53:
            t = r[1]; set_ob(r[0], fnum(r[43]), fnum(r[44]), fnum(r[3]), fnum(r[13]), 'w', f'{t[:2]}:{t[2:4]}:{t[4:6]}')
            if tr == 'H0UNASP0':
                XB.on(tr, r); UR.on(tr, r)
                if r[0] in LV['want']: lv_set(r)
        elif tr == 'H0IFASP0' and len(r) > 35:
            FR.on(tr, r)                                                       # 2026-12-16 선물 원자료 기록
            if r[0] == MINI['code']: FBm.on(tr, r); S.ws['mf'] = S.ws.get('mf', 0) + 1
            else:
                t = r[1]; set_ob('K200F', fnum(r[34]), fnum(r[35]), fnum(r[2]), fnum(r[7]), 'w', f'{t[:2]}:{t[2:4]}:{t[4:6]}')
                FB.on(tr, r)                                                   # 2026-12-13 선물 입출강도
        elif tr == 'H0IFCNT0':
            FR.on(tr, r)
            if r and r[0] == MINI['code']: FBm.on(tr, r); S.ws['mf'] = S.ws.get('mf', 0) + 1
            else: FB.on(tr, r); S.ws['fc'] = S.ws.get('fc', 0) + 1
        elif tr in ('H0ZFASP0', 'H0ZFCNT0'):                                   # 2026-12-16 주식선물 — 입출강도 + 원자료 기록
            FR.on(tr, r); b = FZB.get(r[0]) if r else None
            if b and time.time() - ZF['fwd'].get(r[0], 0) > ZF_LIVE: b.on(tr, r); zf_quote(tr, r, b.KEY)     # 2026-12-28 칸 선물을 실전 접속이 넘겨주는 중이면 그쪽만(겹쳐 세지 않음)
            S.ws['zf'] = S.ws.get('zf', 0) + 1
        S.ws['msgs'] = S.ws.get('msgs', 0) + 1


async def ws_loop(A, H):
    import websockets
    key, sec = os.environ.get('KIS_MOCK_APP_KEY'), os.environ.get('KIS_MOCK_APP_SECRET')
    if not (key and sec): S.ws.update(on=False, why='모의 키 없음 — 실시간 종목도 3초 조회로'); return
    ak = None; fails = 0; fast = 0.0                                                    # fast = 바로 다시 붙은 마지막 때
    sm = lambda tr, c, on='1': json.dumps({'header': {'approval_key': ak, 'custtype': 'P', 'tr_type': on, 'content-type': 'utf-8'}, 'body': {'input': {'tr_id': tr, 'tr_key': c}}})
    while not S.stop:
        want = want_subs(A, H) if S.started else []
        if not want: S.ws.update(on=False, n=0, why='쉬는 시간' if S.started else '시작 전'); await asyncio.sleep(5); continue
        got = False                                                                     # 이번 접속에서 시세를 받았는지
        try:
            if ak is None:
                import requests
                ak = await asyncio.to_thread(lambda: requests.post('https://openapivts.koreainvestment.com:29443/oauth2/Approval', timeout=15,
                                                                   json={'grant_type': 'client_credentials', 'appkey': key, 'secretkey': sec}).json().get('approval_key'))
                if not ak: raise RuntimeError('모의 접속키 못 받음')
            async with websockets.connect('ws://ops.koreainvestment.com:31000', ping_interval=None, open_timeout=15, max_size=None) as ws:
                keepalive(ws); cur = set()
                for x in want: await ws.send(sm(*x)); cur.add(x); await asyncio.sleep(0.05)
                S.ws.update(on=True, why=''); ws_count(cur); S.ws_resync = False; ok_at = time.time()
                while not S.stop:
                    if S.ws_resync or time.time() - ok_at > 60:
                        S.ws_resync = False; ok_at = time.time(); w2 = set(want_subs(A, H))
                        if not w2: break
                        for x in cur - w2: await ws.send(sm(*x, on='2')); await asyncio.sleep(0.05)
                        for x in w2 - cur: await ws.send(sm(*x)); await asyncio.sleep(0.05)
                        cur = w2; ws_count(cur)
                    try: m = await asyncio.wait_for(ws.recv(), timeout=2)
                    except asyncio.TimeoutError: continue
                    if m and m[0] in '01': parse_ws(m); fails = 0; got = True; continue
                    try: j = json.loads(m)
                    except Exception: continue
                    h = j.get('header') or {}
                    if h.get('tr_id') == 'PINGPONG': await ws.send(m); continue
                    msg1 = str((j.get('body') or {}).get('msg1', ''))
                    if 'ALREADY IN USE' in msg1: S.ws.update(on=False, why='앞 작업이 아직 접속 중 — 기다림'); raise ConnectionError('in use')
                    if 'MAX' in msg1.upper():
                        log('웹소켓 등록 한도 응답', msg1[:60])
                        if not S.ws.get('extra_off'): S.ws['extra_off'] = True; S.ws_resync = True; log('한도 넘음 응답 — 연구용 칸(미니·주식선물)을 이 작업 동안 끔(★ 종목·선물 칸이 먼저)')
                    rc = str((j.get('body') or {}).get('rt_cd', '')); tid = str(h.get('tr_id') or '')       # 2026-12-14 시간외(H0STOAA0·H0STOUP0) 줄이 0 — 등록 응답을 TR 마다 처음 한 번·실패는 모두 적음
                    if tid and (tid not in SUB_SEEN or rc not in ('0', '')):
                        if len(SUB_SEEN) < 40: log('웹소켓 등록 응답', tid, h.get('tr_key'), 'rt_cd', rc, msg1[:50])
                        SUB_SEEN[tid] = rc
                        if rc not in ('0', ''): se = S.ws.setdefault('sub_err', {}); se[tid] = msg1[:40]; S.plan_dirty = True
        except Exception as e:
            fails += 1; S.ws.update(on=False, why=S.ws.get('why') or f'끊김 {type(e).__name__}')
            if fails in (1, 5) or fails % 50 == 0: log('모의 웹소켓 다시 붙기', fails, type(e).__name__, str(e)[:60])
            if fails % 20 == 0: ak = None
            # 2027-01-02 사용자 승인 U-1231-1: 모의 서버가 매시 정각에 접속을 끊어 5초 쉬는 동안(+접속·등록 2초) 시세가 비었음 → 잘 받던 접속이 처음 끊긴 때만 0.3초 뒤 바로 다시 붙는다.
            #   거절(앞 접속을 아직 안 놓음)·두 번째 실패·1분 안에 또 끊긴 때는 전처럼 5초(끊김이 되풀이될 때 접속을 몰아치지 않게)
            quick = got and fails == 1 and str(e) != 'in use' and time.time() - fast > 60
            if quick: fast = time.time()
            await asyncio.sleep(0.3 if quick else 5)


# ───────────────────────── 중계에서 받는 값(다른 실시간 판) ─────────────────────────
def on_money(j):
    S.feeds['money'] = time.time(); t = j.get('type')
    if t == 'tick':
        idx = j.get('idx') or {}
        for key, nm in (('KOSPI', 'kospi'), ('KOSDAQ', 'kosdaq')):
            x = idx.get(nm) or {}; p, r = fnum(x.get('p')), fnum(x.get('r'))
            if p and r is not None:
                b = p / (1 + r / 100); setq(key, {'p': p, 'r': r, 'b': round(b, 2), 'tf': time.time(), 't': j.get('asof'), 'mj': x.get('val_jo')}, 'm'); put_pt(key, p, b)
        inv, at = j.get('inv') or {}, j.get('inv_at') or {}
        mk = {}
        for key, nm in (('KOSPI', 'kospi'), ('KOSDAQ', 'kosdaq')):
            x = inv.get(nm) or {}
            if x: mk[key] = {'f': x.get('외국인'), 'p': x.get('개인'), 'o': x.get('기관 합계'), 't': at.get(nm)}
        fut = j.get('fut') or {}
        if fut: mk['K200F'] = {'ct': fut.get('ct'), 'eok': fut.get('eok'), 't': (j.get('got') or {}).get('fut')}
        pg = j.get('prog') or {}
        for key, nm in (('KOSPI', 'kospi'), ('KOSDAQ', 'kosdaq')):
            x = pg.get(nm) or {}
            if x: mk.setdefault(key, {})['pg'] = {s: (x.get(s) or {}).get('all') for s in ('krx', 'nxt')}
        with S.lock:
            for kk, vv in mk.items(): S.mk.setdefault(kk, {}).update(vv)
            S.mk_dirty = True
    elif t == 'series':
        cols, rows, ts = j.get('cols') or [], j.get('rows') or [], j.get('t') or []
        if j.get('date') != now().strftime('%Y-%m-%d'): return
        d = now().date()
        for key, nm in (('KOSPI', 'kospi'), ('KOSDAQ', 'kosdaq')):
            if nm not in cols or not wanted(key): continue
            ci = cols.index(nm); b = (S.q.get(key) or {}).get('b')
            for hh, row in zip(ts, rows):
                p = row[ci] if ci < len(row) else None
                if p and len(hh) == 5:
                    mm = at_min(d, hh)
                    with S.lock:
                        s = S.ser.get(key)
                        if s is None:
                            x0, x1 = dom(key, d); s = S.ser[key] = {'x0': x0, 'x1': x1, 'b': b, 'ss': None, 'pts': {}}
                        if s['x0'] <= mm <= s['x1'] and mm not in s['pts']: s['pts'][mm] = p


def on_default(j):
    px = j.get('px') or {}
    if not px: return
    S.feeds['reach'] = time.time(); ref = j.get('ref_price') or {}
    if px.get('S') and fnum(px['S'].get('p')):
        x = px['S']; b = fnum(ref.get('S_c'))
        setq('K200', {'p': x['p'], 'o': x.get('o'), 'h': x.get('h'), 'l': x.get('l'), 'b': b, 'r': round((x['p'] / b - 1) * 100, 2) if b else None,
                      'tf': time.time(), 't': f"{x.get('t', '')[:2]}:{x.get('t', '')[2:4]}:{x.get('t', '')[4:6]}"}, 'g'); put_pt('K200', x['p'], b)
    if px.get('F') and fnum(px['F'].get('p')):
        x = px['F']; b = fnum(ref.get('F_c'))
        setq('K200F', {'p': x['p'], 'o': x.get('o'), 'h': x.get('h'), 'l': x.get('l'), 'b': b, 'r': round((x['p'] / b - 1) * 100, 2) if b else None, 'ss': 'day',
                       'code': front_code()[0], 't': f"{x.get('t', '')[:2]}:{x.get('t', '')[2:4]}:{x.get('t', '')[4:6]}"}, 'g'); put_pt('K200F', x['p'], b, ss='day')
    if px.get('G') and fnum(px['G'].get('p')):
        x = px['G']; S.feeds['night'] = time.time(); fc = fnum(x.get('fc')); bar = str(x.get('bar') or '')
        setq('K200F', {'p': x['p'], 'b': fc, 'r': fnum(x.get('r')), 'ss': 'night', 'code': x.get('code'), 'fin': bool(x.get('fin')),
                       't': f'{bar[:2]}:{bar[2:4]}' if len(bar) >= 4 else None}, 'n'); put_pt('K200F', x['p'], fc, ss='night')
    p = j.get('path') or {}
    if wanted('K200') and p.get('d') == now().strftime('%Y-%m-%d') and p.get('t') and p.get('S'):
        d = now().date(); b = fnum(ref.get('S_c'))
        with S.lock:
            s = S.ser.get('K200')
            if s is None:
                x0, x1 = dom('K200', d); s = S.ser['K200'] = {'x0': x0, 'x1': x1, 'b': b, 'ss': None, 'pts': {}}
            for hh, v in zip(p['t'], p['S']):
                if v and len(hh) == 4:
                    mm = at_min(d, f'{hh[:2]}:{hh[2:]}')
                    if s['x0'] <= mm <= s['x1'] and mm not in s['pts']: s['pts'][mm] = v


def on_usx(j):
    """usx 채널(QQQ·SOXX·엔비디아·마이크론 1분봉 — 통합 결론·장중 도달 확률 등 다른 대시보드용)은 살아 있는지만 기록한다.
    2026-12-11 사용자 "주가 자체가 다르던데, %가 아니고": 관심 100칸 미국 칸 값은 한국투자 현재가 한 곳에서만 받는다(us_round) —
    예전엔 이 1분봉 값(09:00 에 멈춘 애프터마켓 값)과 한국투자 현재가(HTS 현재가)가 번갈아 덮어써 09:00~11:00 에 값이 오락가락했다."""
    if j.get('type') == 'px': S.feeds['usx'] = time.time()


def on_own(j, my_id):
    t = j.get('type')
    if t == '_alcfg': ALS['need'] = True; return          # 어느 기기가 목표가를 바꿈 — 다시 읽음
    if t == '_xscfg': XS['need'] = True; return           # 2026-12-13 종목별 세력 기준·실시간 41칸이 바뀜 — 다시 읽음
    if t == 'cfg' and isinstance(j.get('stocks'), list): apply_union(j)
    elif t == 'cfg' and isinstance(j.get('cells'), list): apply_cfg(j['cells'], j.get('v', 0))
    elif t in ('q', '_u') and j.get('id') and int(j['id']) > my_id and S.newer is None:
        S.newer = int(j['id']); log('새 작업이 보내기 시작함 — 넘기고 끝냄', S.newer)


# ───────────────────────── 목표가 알림(2026-12-10 사용자 "허락 없이 무조건 알림") ─────────────────────────
#   브라우저 허락·누름·열린 화면 없이도 울리게: 수집기가 기기별 목표가(중계 /al)를 1초마다 직접 본다.
#   닿으면 중계에 울림을 적고(/alhit — 먼저 적은 쪽만 fresh, 토막이 겹친 작업이 두 번 보내지 않음) 카카오톡 '나에게 보내기'(워크플로 watch-alert)로 보낸다.
#   열려 있는 화면은 중계의 _alert 로 알림·목소리. 통합 결론(상승 확률) 목표는 화면에서만 계산하므로 여기서 보지 않음.
#   이 작업이 받은 값만 본다(앞 작업에서 이어받은 값으로는 울리지 않음). 시험 채널은 보내지 않고 글만 찍음(dry).
#   2026-12-10 사용자 "카카오톡 알림은 설정시에만 발송, 발송 방식도 설정 추가": 카톡은 화면에서 카톡을 켠 목표만(중계가 판단해 보낼 줄에 넣음).
#   글은 '자세히'(사용자 선택) — 목표·지금 값·상승률(영어)·시각 + 호가 잔량 합 + 투자자별 한 줄. 모음·하루 요약용 한 줄(s)도 함께 넘김.
#   보내는 때(바로 · 1·5·15분 모음 · 15:40 하루 요약)와 하루 최대(10·30·100통)는 기기 설정 — 15초마다 중계 /alout 에서 지금 보낼 글을 꺼내 감(꺼낸 글은 중계에서 지워져 겹친 작업이 두 번 안 보냄).
ALS = {'devs': {}, 'at': 0.0, 'need': True, 'oat': 0.0, 'day': '', 'sent': 0, 'fired': 0, 'n': -1, 'dm': {}}


def al_load():
    try:
        j = json.loads(urllib.request.urlopen(urllib.request.Request(RELAY + '/al?ch=' + CH + '&all=1', headers={'User-Agent': 'watch-rt', 'Authorization': 'Bearer ' + RKEY}), timeout=12).read().decode())
        ALS['devs'] = j.get('devs') or {}; ALS['need'] = False
        n = sum(len(a) for rec in ALS['devs'].values() for a in ((rec or {}).get('t') or {}).values())
        if n != ALS['n']: log(f'목표가 {n}개 · 기기 {len(ALS["devs"])}대'); ALS['n'] = n
    except Exception as e: log('목표가 읽기 실패', type(e).__name__)
    ALS['at'] = time.time()


XK = ('XB_', 'XS_')         # 2026-12-13 입출강도 알림 열쇠 — XB_코드 매수 쪽 %, XS_코드 매도 쪽 %(= 100 − 매수 %)


def al_fmt(code, v):
    if v is None: return '—'
    if code[:3] in XK: return f'{v:.0f}%'
    if code in GL: u = GL[code][5]; return f'${v:,.2f}' if u == '$' else f'{v:,.3f}%' if u == '%' else f'{v:,.2f}'
    if is_us(code): return f'${v:,.2f}'
    if code in SPECIAL: return f'{v:,.2f}'
    return f'{v:,.0f}원'


def al_name(code):
    if code[:3] in XK: return al_name(code[3:])
    if code in SPECIAL: return SPECIAL[code]
    if code in USM: return USM[code][2]
    with S.lock:
        n = (S.q.get(code) or {}).get('n')
        if not n:
            for c in S.cells or []:
                if c and c.get('c') == code and c.get('n'): n = c['n']; break
    return n or code


def fq(x, sign=False):
    """수량을 화면과 같은 꼴로(1.2만·3억) — 웹판 fmtQ"""
    x = fnum(x)
    if x is None: return '—'
    a = abs(x); sg = '+' if sign and x > 0 else '-' if x < 0 else ''
    if a >= 1e8: return sg + (f'{a / 1e8:.0f}' if a >= 1e9 else f'{a / 1e8:.1f}') + '억'
    if a >= 1e4: return sg + (f'{a / 1e4:.0f}' if a >= 1e6 else f'{a / 1e4:.1f}') + '만'
    return sg + f'{a:,.0f}'


def al_detail(code):
    """카카오톡 '자세히' 덧줄: (호가 잔량 합, 투자자별 한 줄, 호가 매수 %) — 없으면 빈 글"""
    with S.lock:
        o = dict(S.q.get(code) or {}); v = dict(S.inv.get(code) or {}); mk = json.loads(json.dumps(S.mk.get(code) or {}))
    ob = iv = ''; pb = None
    a, d = fnum(o.get('a')), fnum(o.get('d'))
    if a is not None and d is not None and a + d > 0:
        pb = d / (a + d) * 100; ob = f'호가 매도 {fq(a)} · 매수 {fq(d)} (매수 {pb:.0f}%)'
    if code in GL:                                   # 세계 지수: (선물 줄, 장 상태 줄)
        gf = o.get('gf') or {}
        if gf.get('p') is not None: ob = f"{gf.get('n') or '선물'} {gf['p']:,.2f}" + (f" {gf['r']:+.2f}%" if gf.get('r') is not None else '')
        st_ = {'open': '열림', 'pre': '장 전', 'post': '장 뒤', 'closed': '닫힘'}.get(o.get('gs'), '상태 —')
        iv = f"{o.get('gt') or GL[code][4]} {st_}" + (f" · {o['dl']}분 늦은 값" if o.get('dl') else '')
        return ob, iv, None
    if code == 'K200F':
        c = mk.get('ct') or {}
        if o.get('ss') == 'night': iv = '야간 — 투자자별 실시간 없음'
        elif c: iv = f"투자자 외 {fq(c.get('외국인'), 1)} · 기 {fq(c.get('기관 합계'), 1)} · 개 {fq(c.get('개인'), 1)} 계약"
    elif code in ('KOSPI', 'KOSDAQ'):
        e = lambda x: '—' if fnum(x) is None else f'{fnum(x):+,.0f}억'
        if mk.get('f') is not None: iv = f"투자자 외 {e(mk.get('f'))} · 기 {e(mk.get('o'))} · 개 {e(mk.get('p'))}"
    elif code not in SPECIAL and not is_us(code):
        out = []
        if v.get('fg'): out.append(f"창 {fq(v['fg'][0], 1)}")
        if v.get('pg'): out.append(f"프 {fq(v['pg'][0], 1)}")
        if v.get('fn'): out += [f"외 {fq(v['fn'][1], 1)}", f"기 {fq(v['fn'][2], 1)}", f"개 {fq(v['fn'][0], 1)}"]
        elif v.get('es'): out += [f"외 {fq(v['es'][0], 1)}", f"기 {fq(v['es'][1], 1)}"]
        if out: iv = '투자자 ' + ' · '.join(out)
    return ob, iv, pb


def xk_basis(c, o=None):
    """세력 기준 한 줄 — '16.2억(평균 거래대금 0.05%)·10호가'"""
    o = o or (XB.cache.get(c) or (None, 0, {}))[2] or {}
    m_, v_, n_, th = o.get('m'), o.get('v'), o.get('n'), o.get('th')
    won = lambda x: '—' if x is None else (f'{x / 1e8:,.1f}억' if x >= 1e8 else f'{x / 1e4:,.0f}만')
    vv = fnum(v_)
    if m_ == 'a': return f"전체(기준 없음)·입출 {n_ or '—'}호가 300초·세력 10호가 잔량 60초 평균"
    what = '' if vv is None else f'평균 거래대금 {vv:g}%' if m_ == 'p' else '금액' if m_ == 'w' else f'{vv:,.0f}주' if m_ == 'q' else ''
    return f"{won(th)}{f'({what})' if what else ''}·{n_ or '—'}호가"


def al_msg(code, t, v, r):
    """(자세한 글 m — 카톡 한 통 172자 안쪽, 한 줄 s — 모음·하루 요약용 120자 안쪽, 짧은 한 줄 c — 여러 개가 한 통에 안 들어갈 때 70자 안쪽)"""
    if code[:3] in XK:                                                         # 2026-12-13 입출강도 알림
        c = code[3:]; side = '매수' if code[:3] == 'XB_' else '매도'; nm, hm = al_name(c), now()
        o = (XB.cache.get(c) or (None, 0, {}))[2] or {}
        buy = None if v is None else (v if side == '매수' else 100 - v)
        ev = f"5분 세력 매수 {o.get('nb', 0)}건·매도 {o.get('ns', 0)}건" if o else ''
        parts = [f"[관심 100칸] {nm} 입출강도(5분) {side} {t['p']:g}% 이상 도달", f"지금 {side} {v:.0f}%" + (f' (매수 {buy:.0f}%)' if side == '매도' and buy is not None else '') + f" · {hm:%H:%M:%S}",
                 f"세력 기준 {xk_basis(c, o)}" + (f' · {ev}' if ev else '')]
        ob, iv, pb = al_detail(c)
        parts += [x for x in (ob,) if x]
        while len('\n'.join(parts)) > 172 and len(parts) > 2: parts.pop()
        sl = f"{hm:%H:%M} {nm} 입출 {side}≥{t['p']:g}% 도달 {v:.0f}% · {xk_basis(c, o)}" + (f' · {ev}' if ev else '')
        cl = f"{hm:%H:%M} {nm} 입출 {side}{t['p']:g}%→{v:.0f}%"
        return '\n'.join(parts)[:172], sl[:120], cl[:70]
    rate = '' if r is None else (f'Up {abs(r):.2f} percent' if r > 0 else f'Down {abs(r):.2f} percent' if r < 0 else 'Unchanged')
    nm, hm = al_name(code), now()
    ob, iv, pb = al_detail(code)
    parts = [f"[관심 100칸] {nm} 목표 {al_fmt(code, t['p'])} {'이상' if t['d'] == 'u' else '이하'} 도달", f"지금 {al_fmt(code, v)}" + (f' · {rate}' if rate else '') + f" · {hm:%H:%M:%S}"] + [x for x in (ob, iv) if x]
    while len('\n'.join(parts)) > 172 and len(parts) > 2: parts.pop()          # 한 통 200자 — 하루 최대 알림 줄 자리를 남기고, 넘치면 투자자·호가 줄부터 뺌
    m = '\n'.join(parts)
    short_rate = '' if r is None else (f'Up {abs(r):.2f}%' if r > 0 else f'Down {abs(r):.2f}%' if r < 0 else '0.00%')
    sl = (f"{hm:%H:%M} {nm} {'↑' if t['d'] == 'u' else '↓'}{al_fmt(code, t['p'])} 도달 {al_fmt(code, v)}" + (f' {short_rate}' if short_rate else '')
          + (f' · 호가 매수 {pb:.0f}%' if pb is not None else '') + (f" · {iv.replace('투자자 ', '')}" if iv and not iv.startswith('야간') else ''))
    cv = lambda x: al_fmt(code, x).replace('원', '')
    cl = f"{hm:%H:%M} {nm} {'↑' if t['d'] == 'u' else '↓'}{cv(t['p'])} → {cv(v)}" + (f' {short_rate}' if short_rate else '')
    return m[:172], sl[:120], cl[:70]


def al_post(dev, code, t, hit, v, r):
    m = sl = cl = ''
    if hit > 0:
        try: m, sl, cl = al_msg(code, t, v, r)
        except Exception as e: log('카톡 글 만들기 오류', type(e).__name__); m = sl = cl = f"[관심 100칸] {code} 목표 {t['p']} 도달 · 지금 {v}"
    try: return rpost(RELAY + '/alhit?ch=' + CH, {'dev': dev, 'code': code, 'p': t['p'], 'd': t['d'], 'hit': hit, 'v': v, 'r': r, 'm': m, 's': sl, 'c': cl}, RKEY, timeout=8)
    except urllib.error.HTTPError as e:
        if e.code == 404: ALS['need'] = True; return {'fresh': False}         # 그새 지운 목표
        log('울림 적기 실패', e.code); return None
    except Exception as e: log('울림 적기 실패', type(e).__name__); return None


def al_tick():
    if ALS['need'] or time.time() - ALS['at'] > 60: al_load()
    with S.lock: snap = {c: (fnum(o.get('p')), fnum(o.get('r')), o.get('tp', 0)) for c, o in S.q.items()}
    snap.update(XB.al_snap())                                                          # 2026-12-13 입출강도(XB_·XS_)
    snap.update(FB.al_snap())                                                          # 2026-12-13 선물 입출강도(XB_K200F·XS_K200F)
    tnow = time.time()
    for dev, rec in list(ALS['devs'].items()):
        rec = rec or {}; rearm = float(rec.get('rearm') or 0)
        if rec.get('on') is False: continue                                        # 그 기기에서 알림을 끔
        for code, arr in list((rec.get('t') or {}).items()):
            if code == 'VERDICT': continue
            p, r, tp = snap.get(code, (None, None, 0))
            if p is None or tp < S.t0: continue
            xk = code[:3] in XK
            for t in arr:
                d, tp_ = t.get('d'), fnum(t.get('p'))
                if xk: d = 'u'                                                      # 입출강도는 늘 '이상'
                if d not in ('u', 'd') and tp_:                                         # 값이 오기 전에 넣은 목표 — 이 작업이 처음 본 값으로 방향을 정해 기억(울릴 때 중계에도 적음)
                    mk = f'{dev}|{code}|{tp_}'; d = ALS['dm'].get(mk)
                    if d is None: ALS['dm'][mk] = 'u' if tp_ >= p else 'd'; continue
                    t['d'] = d
                if d not in ('u', 'd') or not tp_ or t.get('on') is False or t.get('_wait', 0) > tnow: continue
                if not t.get('hit') and ((d == 'u' and p >= tp_) or (d == 'd' and p <= tp_)):
                    hit = int(tnow * 1000); t['hit'] = hit
                    res = al_post(dev, code, t, hit, p, r)
                    if res is None: t['hit'] = 0; t['_wait'] = tnow + 10; continue                   # 중계에 못 적음 — 10초 뒤 다시
                    if res.get('fresh'):
                        ALS['fired'] += 1; log(f'목표가 울림 {code} {tp_} {d} → {p}' + (' · 카톡 줄' if res.get('kq') else ''))
                elif t.get('hit') and xk and p <= tp_ - 10 and tnow * 1000 - (t.get('hit') or 0) >= 120e3:     # 입출강도: 10%p 넘게 내려갔고 울린 지 2분 지나면 다시 켬
                    t['hit'] = 0
                    if al_post(dev, code, t, 0, p, r) is None: t['hit'] = 1; t['_wait'] = tnow + 10
                elif t.get('hit') and not xk and rearm > 0 and ((d == 'u' and p <= tp_ * (1 - rearm / 100)) or (d == 'd' and p >= tp_ * (1 + rearm / 100))):
                    t['hit'] = 0
                    if al_post(dev, code, t, 0, p, r) is None: t['hit'] = 1; t['_wait'] = tnow + 10
    if tnow - ALS['oat'] >= 15: al_out()


def al_out():
    """중계에서 지금 보낼 카톡 글(기기 설정: 바로·모음·하루 요약, 하루 최대)을 꺼내 워크플로 watch-alert 로 보냄"""
    ALS['oat'] = time.time()
    try: j = rpost(RELAY + '/alout?ch=' + CH, {}, RKEY, timeout=10) or {}
    except Exception as e: log('카톡 꺼내기 실패', type(e).__name__); return
    msgs = [m for o in (j.get('out') or []) for m in (o.get('msgs') or []) if m]
    drop = sum(int(o.get('dropped') or 0) for o in (j.get('out') or []))
    if drop: log(f'카톡 하루 최대를 넘어 {drop}개 안 보냄')
    if not msgs: return
    day = now().strftime('%Y-%m-%d')
    if ALS['day'] != day: ALS['day'], ALS['sent'] = day, 0
    if ALS['sent'] >= 300: log('카톡 이 작업 하루 300통(안전 한도) — 더 보내지 않음'); return
    msgs = msgs[:300 - ALS['sent']]; ALS['sent'] += len(msgs)
    repo = os.environ.get('GITHUB_REPOSITORY') or 'june1579-cmd/kospi-dashboard'     # REST 로 부름(-f 는 글 그대로 — @ 로 시작해도 파일로 읽지 않음)
    for i in range(0, len(msgs), 20):                                               # 한 번에 20통까지(워크플로 5분 안에)
        part = msgs[i:i + 20]; body = '\n=====\n'.join(m[:200] for m in part)
        cmd = ['gh', 'api', '-X', 'POST', f'repos/{repo}/actions/workflows/watch-alert.yml/dispatches', '-f', 'ref=main',
               '-f', 'inputs[msg]=' + body, '-f', f'inputs[at]={int(time.time())}', '-f', 'inputs[dry]=' + ('' if CH == 'watch' else '1')]
        for k_ in range(2):
            try:
                r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=60)
                log(f'카카오톡 목표가 알림 {len(part)}통 부름' + ('' if r.returncode == 0 else ' — 실패 ' + (r.stderr or r.stdout or '')[:160]))
                if r.returncode == 0: break
            except Exception as e: log('카카오톡 알림 부르기 실패', type(e).__name__)
            time.sleep(3)


def alert_loop(A):
    while not S.stop:
        time.sleep(1)
        if not S.started or S.newer is not None or A.once: continue
        if XS['need'] or time.time() - XS['at'] > 60:                              # 2026-12-13 종목별 세력 기준·실시간 41칸(읽기는 보내는 쪽 키 없이)
            try: xs_load()
            except Exception as e: log('세력 기준 읽기 오류', type(e).__name__, str(e)[:80])
        if A.mode == 'day' and NXT['set'] is None and time.time() - NXT['at'] > 300:               # 넥스트레이드 종목 목록을 못 받았으면 5분마다 다시
            try: nxt_load()
            except Exception as e: log('넥스트레이드 종목 목록 오류', type(e).__name__)
        if not RKEY: continue
        try: al_tick()
        except Exception as e: log('목표가 확인 오류', type(e).__name__, str(e)[:80]); time.sleep(5)


async def feed(name, path, fn):
    import websockets
    url = RELAY.replace('https://', 'wss://') + path
    while not S.stop:
        try:
            async with websockets.connect(url, open_timeout=15, max_size=None, ping_interval=None) as ws:
                S.feeds.setdefault(name + '_on', 0); S.feeds[name + '_on'] = time.time()
                while not S.stop:
                    try: m = await asyncio.wait_for(ws.recv(), timeout=25)
                    except asyncio.TimeoutError: await ws.send('ping'); continue
                    if not m or m == 'pong': continue
                    try: fn(json.loads(m))
                    except Exception as e: log('받은 글 처리 오류', name, type(e).__name__, str(e)[:80])
        except Exception as e:
            log('중계 받기 끊김', name, type(e).__name__, str(e)[:60]); await asyncio.sleep(3)


# ───────────────────────── 보내기 ─────────────────────────
JOB_ID = int(time.time())
SENT = {}                  # 열쇠 → 마지막으로 보낸 값(바뀐 칸만 _u 로 보내려고)
SLIM = ('o', 'h', 'l', 'a1', 'b1', 'er', 'ev', 'hc', 'n', 'src')
KEEP = ('p', 'b', 'r', 'v', 'm', 'o', 'h', 'l', 'a', 'd', 'a1', 'b1', 'obs', 'tob', 't', 'hc', 'er', 'ev', 'ss', 'code', 'fin', 'live', 'stg', 'hold', 'bs', 'up', 'dn', 'mj', 'n', 'src',
        'gs', 'gt', 'dl', 'gf', 'bp',     # 세계 지수: 장 상태·현지 시각·늦은 분·선물{n,p,r,gs,t,dl}·금리 변화(bp)
        'oi', 'oid', 'bz', 'thp')          # 2026-12-28 주식선물 칸: 미결제약정·증감·시장 베이시스(선물 − 주식)·이론가


def cq(o):
    x = {k_: o[k_] for k_ in KEEP if k_ in o and o[k_] is not None}
    if 'tp' in o: x['age'] = round(time.time() - o['tp'], 1)
    if 'ta' in o: x['aga'] = round(time.time() - o['ta'], 1)
    return x


def status(k, A):
    f = {n: (round(time.time() - S.feeds[n], 1) if S.feeds.get(n) else None) for n in ('money', 'reach', 'night', 'usx', 'gl')}
    return {'id': JOB_ID, 'mode': A.mode, 'from': A.frm, 'until': A.until, 'calls': k.calls, 'err': k.errors, 'gap': k.gap, 'slow': time.time() < S.slow_until,
            'ws': dict(S.ws), 'feeds': f, 'cad': dict(S.cad), 'est_at': S.est_last, 'fin_at': S.fin_last, 'n': {'stocks': len(S.stocks), 'top': len(S.top), 'devs': (S.union_info or {}).get('devs'), 'over': (S.union_info or {}).get('over')}, 'sent': S.sent,
            'fx': dict(S.fx) if S.fx else None, 'xb': XB.status(), 'zf': zf_status_safe()}


def us_sched():
    """2026-12-18 한국투자 기준 미국 세션 — 화면(칸 표시·자세히 창 그래프 칸)용. 시각은 분(유닉스 분)·한국 시각 글"""
    try:
        nw = datetime.now(USS.NY); W = USS.kis_windows(nw, 26, 8); st, td = USS.kis_stage(nw)
        cur = next((w for w in W if w[0] <= nw < w[1]), None); nxt = next((w for w in W if w[0] > nw and w[2] not in ('pause', 'closed')), None)
        hm = lambda x: x.astimezone(KST).strftime('%H:%M')
        c0 = next((w for w in USS.kis_windows(nw, 72, 72) if w[0] <= nw < w[1]), None)            # 잘리지 않은 지금 칸(주말 휴장은 이틀 넘게)
        return {'k': st, 'nm': USS.KIS_NAMES.get(st), 'td': td.isoformat() if td else None,
                'win': f'{hm(c0[0])}~{hm(c0[1])}' if c0 else None, 'nx': f'{USS.KIS_NAMES[nxt[2]]} {hm(nxt[0])}' if nxt else None,
                'bands': [[int(a.timestamp() // 60), int(b.timestamp() // 60), k_] for a, b, k_ in W]}
    except Exception as e:
        return {'k': None, 'why': type(e).__name__}


def build_q(k, A):
    with S.lock:
        m = {'type': 'q', 'v': 1, 'id': JOB_ID, 'mode': A.mode, 'ts': int(time.time() * 1000), 'date': now().strftime('%Y-%m-%d'), 'at': now().strftime('%H:%M:%S'),
             'cfg_v': S.cfg_v, 'items': {key: cq(o) for key, o in S.q.items() if wanted(key)}, 'inv': {c: dict(v) for c, v in S.inv.items() if c in S.stocks},
             'mk': json.loads(json.dumps(S.mk)),
             'st': status(k, A), 'xr': XL.snap(), 'xf': xf_merge(xf_merge(XB.snap(), FB.snap()), fut_snap()), 'uss': us_sched()}
        try:                                   # 2026-12-14 큰 칸 내용(호가 10단계 표·세력 매수 가격·추이 기록) — 여기서 탈이 나도 값 글은 그대로 나감
            xh_note(m['xf'])
            if LV['lv']: m['lv'] = {c: v for c, v in LV['lv'].items()}
            LV['dirty'].clear()
            pa = XB.pa_snap()
            if pa: m['pa'] = pa
        except Exception as e: S.ws['xb_why'] = 'big:' + type(e).__name__
        for key, o in S.q.items():
            c = cq(o); c.pop('age', None); c.pop('aga', None); SENT[key] = c
        S.dirty.clear(); S.inv_dirty.clear(); S.mk_dirty = False
        if len(json.dumps(m, ensure_ascii=False, separators=(',', ':'))) > 185000:      # 종목이 아주 많을 때 — 위쪽 40칸·특수 칸 밖 종목은 시가·고가·저가·1호가·예상가를 빼고(다음 바뀜 때 다시 감)
            keep = set(S.top) | set(S.specials)
            for key, it in m['items'].items():
                if key in keep: continue
                for f_ in SLIM: it.pop(f_, None)
                if key in SENT: SENT[key] = {kk: vv for kk, vv in SENT[key].items() if kk not in SLIM}
            S.cad['q_slim'] = True
        else: S.cad.pop('q_slim', None)
    return m


def build_u():
    with S.lock:
        if not (S.dirty or S.inv_dirty or S.mk_dirty):
            xr = XL.delta(); xf = xf_merge(xf_merge(XB.delta(), FB.delta()), fut_snap(True)); ws_ = plan_out()
            lv_ = {c: LV['lv'][c] for c in list(LV['dirty']) if c in LV['lv']}; LV['dirty'].clear()      # 2026-12-14 호가 10단계 표(바뀐 종목만)
            if not (xr or xf or ws_ or lv_): return None
            m = {'type': '_u', 'id': JOB_ID, 'ts': int(time.time() * 1000), 'at': now().strftime('%H:%M:%S'), 'items': {}}
            if xr: m['xr'] = xr
            if xf: m['xf'] = xf
            if ws_: m['ws'] = ws_
            if lv_: m['lv'] = lv_
            return m
        items = {}
        for key in S.dirty:
            if key not in S.q or not wanted(key): continue
            c = cq(S.q[key]); c.pop('age', None); c.pop('aga', None); prev = SENT.get(key) or {}
            dif = {kk: vv for kk, vv in c.items() if prev.get(kk) != vv}
            if dif: items[key] = dif; SENT[key] = c
        m = {'type': '_u', 'id': JOB_ID, 'ts': int(time.time() * 1000), 'at': now().strftime('%H:%M:%S'), 'items': items}
        if S.inv_dirty: m['inv'] = {c: dict(S.inv[c]) for c in S.inv_dirty if c in S.inv}
        if S.mk_dirty: m['mk'] = json.loads(json.dumps(S.mk))
        S.dirty.clear(); S.inv_dirty.clear(); S.mk_dirty = False
    xr = XL.delta(); xf = xf_merge(xf_merge(XB.delta(), FB.delta()), fut_snap(True)); ws_ = plan_out()
    if xr: m['xr'] = xr
    if xf: m['xf'] = xf
    if ws_: m['ws'] = ws_
    if LV['dirty']: m['lv'] = {c: LV['lv'][c] for c in list(LV['dirty']) if c in LV['lv']}; LV['dirty'].clear()
    if not m['items'] and 'inv' not in m and 'mk' not in m and 'xr' not in m and 'xf' not in m and 'ws' not in m and not m.get('lv'): return None
    return m


def plan_out():
    """실시간 41칸 계획이 바뀌었으면 웹소켓 상태(계획 포함)를 한 번 실어 보냄"""
    if not S.plan_dirty: return None
    S.plan_dirty = False; return dict(S.ws)


def build_sa():
    with S.lock: keys = list(S.ser); top = set(S.top) | set(S.specials)
    items = enc_series(keys, 2)
    m = {'type': 'sa', 'v': 1, 'id': JOB_ID, 'ts': int(time.time() * 1000), 'date': now().strftime('%Y-%m-%d'), 'items': items}
    s = json.dumps(m, ensure_ascii=False, separators=(',', ':'))
    low = [k_ for k_ in keys if k_ not in top]; hi = [k_ for k_ in keys if k_ in top]
    for ls, hs in ((4, 2), (6, 2), (10, 4), (15, 6), (30, 10)):      # 중계 글 한 개 200KB 한도 — 넘으면 아래쪽 칸부터 눈금(분)을 키움
        if len(s) <= 185000: break
        items = enc_series(hi, hs); items.update(enc_series(low, ls)); m['items'] = items
        s = json.dumps(m, ensure_ascii=False, separators=(',', ':'))
    return m, s


async def publisher(k, A):
    import websockets
    rws = None; t_q = 0.0; t_sa = 0.0; t_u = 0.0; t_file = 0.0; t_log = 0.0; t_sx = time.time() - 90; t_vp = time.time() - 5; t_vpa = time.time() - 60; t_vd = 0.0
    while not S.stop:
        await asyncio.sleep(0.25)
        if not S.started: continue
        t = time.time(); out = []
        if t - t_u >= 1.0:
            t_u = t; u = build_u()
            if u: out.append(json.dumps(u, ensure_ascii=False, separators=(',', ':')))
        if t - t_q >= 15:
            t_q = t; qm = build_q(k, A); S.last_q_msg = qm; out.append(json.dumps(qm, ensure_ascii=False, separators=(',', ':')))
        if t - t_sa >= 120 or (S.sa_now and t - t_sa >= 10):
            t_sa = t; S.sa_now = False; sm, ss = build_sa(); S.last_sa_msg = sm; out.append(ss)
        if t - t_sx >= 120:
            t_sx = t
            try:
                xm, xs_ = build_sx()
                if xm['items']: S.last_sx_msg = xm; out.append(xs_)
            except Exception as e: log('입출강도 추이 글 만들기 실패', type(e).__name__, str(e)[:60])
        if t - t_vd >= 2:                       # 2026-12-16 매물대 표 바뀐 줄(실시간)
            t_vd = t
            try:
                vm, vs = build_vpd()
                if vs and len(vs) < 200000: out.append(vs)
            except Exception as e: log('매물대 바뀐 줄 글 만들기 실패', type(e).__name__, str(e)[:60])
        if t - t_vp >= 15:                      # 2026-12-14 매물대 표 — 고른 종목 15초, 전부 120초
            t_vp = t
            try:
                if t - t_vpa >= 120:
                    t_vpa = t; vm, vs = build_vp(True)
                    if vm['items']: S.last_vpa_msg = vm; out.append(vs)
                if VP['want']:
                    vm, vs = build_vp(False)
                    if vm['items']: out.append(vs)
            except Exception as e: log('매물대 표 글 만들기 실패', type(e).__name__, str(e)[:60])
        for s in out:
            if A.once: continue
            if len(s.encode()) > 199000: log('글이 중계 한도(200KB)를 넘어 이번 것은 건너뜀', len(s.encode())); continue
            try:
                if rws is None:
                    rws = await websockets.connect(RELAY.replace('https://', 'wss://') + '/pub?ch=' + CH, additional_headers={'Authorization': 'Bearer ' + RKEY}, open_timeout=10, max_size=None, ping_interval=None)
                await rws.send(s); S.sent += 1
            except Exception as e:
                log('중계 보내기 실패', type(e).__name__, str(e)[:60]); rws = None; break
        if A.out and t - t_file >= 60:
            t_file = t; save(A)
        if t - t_log >= 300:
            t_log = t; log(f'호출 {k.calls} · 한도 초과 {k.errors} · 보냄 {S.sent} · 웹소켓 {S.ws.get("on")} {S.ws.get("n")}건 받은 {S.ws.get("msgs")} · 주기 {S.cad}')
    try: rws and await rws.close()
    except Exception: pass


def save(A):
    if not A.out: return
    try:
        os.makedirs(A.out, exist_ok=True)
        with S.lock: cfg = {'v': S.cfg_v, 'cells': S.cells}
        json.dump({'saved': now().strftime('%Y-%m-%d %H:%M:%S'), 'cfg': cfg, 'q': S.last_q_msg, 'sa': S.last_sa_msg, 'sx': S.last_sx_msg, 'vpa': S.last_vpa_msg}, open(os.path.join(A.out, 'last.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, separators=(',', ':'))
    except Exception as e: log('파일 저장 실패', type(e).__name__)


# ───────────────────────── 시작·끝 ─────────────────────────
def clock(s, base):
    if not s: return None
    h, m = int(s[:2]), int(s[3:5]); x = base.replace(hour=h, minute=m, second=0, microsecond=0)
    if x < base - timedelta(hours=6): x += timedelta(days=1)              # 밤 토막의 끝 시각(다음 날 새벽)
    return x


def init_cfg():
    try: c = rget(RELAY + '/cfg?ch=' + CH)
    except Exception as e: log('칸 구성 읽기 실패', type(e).__name__); return False
    if not (c.get('v') and isinstance(c.get('cells'), list)) and RKEY:     # 같이 쓰는 구성(새 기기가 처음 받는 칸)이 아직 없으면 기본 1번 줄
        try:
            r = rpost(RELAY + '/cfgreset?ch=' + CH, {'cells': DEFAULT, 'keep_pin': True}, RKEY)
            log('처음 칸 구성(1번 줄) 넣음', r); c = {'v': r.get('v', 1), 'cells': DEFAULT}
        except Exception as e: log('기본 칸 넣기 실패', type(e).__name__, str(e)[:60])
    try:
        u = rget(RELAY + '/cfg?ch=' + CH + '&union=1')
        if isinstance(u.get('stocks'), list): return apply_union(u, c.get('cells'))      # 기기마다 따로인 목록을 합친 것
    except Exception as e: log('합친 목록 읽기 실패 — 같이 쓰는 칸으로', type(e).__name__)
    if c.get('v') and isinstance(c.get('cells'), list): return apply_cfg(c['cells'], c['v'])
    return apply_cfg(DEFAULT, 0)


def us_clean():
    """2026-12-18 미국 선 손질(작업 시작 때 한 번) — 앞 작업이 옛 시간표(쉬는 시간 한국 10:00~11:00 · 그동안 정규장 종가)로 찍은 점을 지움.
    한국투자 기준 쉬는 시간·휴장 칸 안의 점은 모두(거래 없음 — 선은 앞 값을 이어 그림), 주간거래 칸 앞머리에서 앞 정규장 종가와 똑같은 값이 이어진 점(대체거래소 체결 전 본 거래소 종가를 찍은 것).
    반환 = 지운 점 수"""
    n = 0
    try: W = USS.kis_windows(None, 30, 1)
    except Exception: return 0
    with S.lock:
        for key, s in S.ser.items():
            if not is_us(key) or not s.get('pts'): continue
            pts = s['pts']
            for a, b, k_ in W:
                a_, b_ = int(a.timestamp() // 60), int(b.timestamp() // 60)
                if k_ in ('pause', 'closed'):
                    for m in [m for m in pts if a_ < m < b_]: pts.pop(m); n += 1
                elif k_ == 'overnight':
                    reg = [w for w in W if w[2] == 'regular' and w[1] <= a]
                    if not reg: continue
                    re_ = int(reg[-1][1].timestamp() // 60); rcs = [m for m in pts if m <= re_ + 1]
                    rc = {pts[max(rcs)]} if rcs else set()
                    if s.get('b'): rc.add(s['b'])
                    for m in sorted(m for m in pts if a_ <= m < b_):
                        if pts[m] in rc: pts.pop(m); n += 1
                        else: break
    return n


def restore():
    try: j = rget(RELAY + '/last?ch=' + CH, timeout=20)
    except Exception as e: log('앞 작업 값 읽기 실패', type(e).__name__); return
    d0 = at_min(now().date(), '00:00')
    sa = j.get('sa') or {}; n = dec_series(sa.get('items'), d0) if isinstance(sa, dict) else 0
    q = j.get('q') or {}
    if isinstance(q, dict) and q.get('date') == now().strftime('%Y-%m-%d'):
        with S.lock:
            for c, v in (q.get('inv') or {}).items(): S.inv[c] = v
            if isinstance(q.get('pa'), dict): XB.pa_seed = dict(q['pa'])          # 2026-12-14 세력 매수 가격 — 오늘 쌓인 값 이어받음
            S.mk = q.get('mk') or {}
            for key, o in (q.get('items') or {}).items():
                if key in US_SYM or key == 'K200F' or key not in SPECIAL:
                    o = dict(o); o.pop('age', None); o.pop('aga', None); o['tp'] = time.time() - 60; S.q[key] = o
    nx = xh_restore(j.get('sx')); nv = vp_restore(j)
    try: nu = us_clean()
    except Exception as e: nu = 'X:' + type(e).__name__
    log(f'미국 선 손질(옛 시간표로 찍힌 점 지움) {nu}개')
    log(f'앞 작업 값 이어받음: 오늘 선 {n}개 · 투자자별 {len(S.inv)}개 · 입출강도 추이 {nx}개 · 세력 매수 가격 {len(XB.pa_seed)}개 · 매물대 표 {nv}개')


def drop_old_inv(A, H):
    """2026-12-24 삼성전자 분석창 16:22 점검에서 찾음: 밤 작업이 자정을 넘기면 어제 투자자 값을 '오늘' 날짜로 다시 보내고, 아침 작업은 그것을 오늘 값으로 이어받았다.
    '확정'이 이미 있는 것으로 보여 15:45 확정 조회를 건너뛰므로 화~금 내내 월요일 확정치가 오늘 확정으로 보였다(2026-12-24 열 종목 모두 12-21 값).
    → 확정 값 끝에 날짜(do_fin)를 붙이고, 날짜가 없는 것과 — 거래일 낮 작업이면 — 오늘 것이 아닌 것은 버린다. 가집계는 거래일 09:30 앞에 이어받은 것만 버린다(그 시각엔 아직 안 나옴).
    나머지 값·조회 순서·간격·등록은 그대로. 여기서 탈이 나도 수집은 그대로 진행."""
    try:
        t = now(); d8 = t.strftime('%Y%m%d'); day = A.mode == 'day' and kr_trading(t.date(), H); n = 0
        with S.lock:
            for c, v in list(S.inv.items()):
                if not isinstance(v, dict): continue
                fn = v.get('fn'); old = set()
                if fn is not None and (len(fn) < 7 or (day and fn[6] != d8)): old.add('fn')
                if day and hmn(t) < 9 * 60 + 30 and v.get('es') is not None: old.add('es')
                if old: S.inv[c] = {p: x for p, x in v.items() if p not in old}; S.inv_dirty.add(c); n += 1
        if n: log(f'날짜가 지난 투자자 값(확정·가집계)은 이어받지 않음 — {n}종목')
        return n
    except Exception as e: log('날짜 지난 투자자 값 거르기 실패(그대로 진행)', type(e).__name__); return 0


async def amain(A, k, H):
    tasks = [asyncio.create_task(publisher(k, A))] + ([] if os.environ.get('WATCH_NO_WS') else [asyncio.create_task(ws_loop(A, H)), asyncio.create_task(night_fut_loop(A, H))]) + [
             asyncio.create_task(feed('own', '/sub?ch=' + CH, lambda j: on_own(j, JOB_ID))),
             asyncio.create_task(feed('money', '/sub?ch=money', on_money)), asyncio.create_task(feed('reach', '/sub', on_default)),
             asyncio.create_task(feed('usx', '/sub?ch=usx', on_usx)), asyncio.create_task(feed('zf', '/sub?ch=watchzf', on_zf))]     # 2026-12-28 주식선물 칸(실전 접속 원문)
    n0 = now(); frm = clock(A.frm, n0); until = clock(A.until, n0) if A.until else n0 + timedelta(hours=6)
    if frm and now() < frm:
        log('시작 시각까지 준비만 함', frm.strftime('%H:%M'))
        while now() < frm and not S.stop and S.newer is None: await asyncio.sleep(1)
    S.started = True; log('보내기 시작 — 끝 시각', until.strftime('%m-%d %H:%M'), '(새 작업이 오면 그때)')
    if A.once:
        await asyncio.sleep(14); S.stop = True
    while not S.stop:
        await asyncio.sleep(1)
        if S.newer is not None: log('넘김'); break
        if now() >= until + timedelta(minutes=15 if CH == 'watch' else 0): log('끝 시각' + (' + 15분' if CH == 'watch' else '') + ' — 끝'); break
        if now() >= until and A.mode == 'night' and now().hour >= 7: log('밤 토막 끝(아침)'); break
    S.stop = True
    await asyncio.sleep(1.5)
    for t in tasks: t.cancel()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=['day', 'night'], default=None); ap.add_argument('--from', dest='frm', default=None); ap.add_argument('--until', default=None)
    ap.add_argument('--out', default=None); ap.add_argument('--once', action='store_true')
    A = ap.parse_args()
    n0 = now()
    if A.mode is None: A.mode = 'day' if 7 * 60 + 50 <= hmn(n0) < 20 * 60 + 5 else 'night'
    H = holidays()
    k = KIS(gap=0.4)
    if not k.ok(): log('한국투자 키 없음 — 끝'); return 0
    if not A.once and not RKEY: log('중계 키 없음 — 끝'); return 1
    log(f'관심 100칸 실시간 시작 · {A.mode} · 작업 {JOB_ID} · 끝 {A.until}')
    init_cfg(); restore(); drop_old_inv(A, H); S.t0 = time.time()
    if A.mode == 'day' and not A.once: XR.load(); XR.open(A.out); XL.load(XR.codes)                # X-Ray 검증 기록(2026-12-11)
    if A.mode == 'day' and not A.once: UR.open(A.out)                                              # ★ 종목 통합·시간외 기록(2026-12-13)
    XB.boot()                                                                                     # 2026-12-13 관심 100칸 입출강도
    if A.mode == 'day' and not A.once: nxt_load()                                                  # 2026-12-14 넥스트레이드에 없는 종목은 KRX 호가·체결로
    FB.boot()                                                                                     # 2026-12-13 선물·야간선물 입출강도
    FBm.boot()                                                                                    # 2026-12-16 미니 코스피200 선물 입출강도
    if not A.once: stkf_load()                                                                    # 2026-12-16 주식선물 코드표(2026-12-28 밤 토막도 — 주식선물 칸 조회)
    if not A.once: FR.open(A.out)                                                                 # 2026-12-16 선물 원자료 기록(낮·밤)
    if SAM is not None: SAM.start(out=A.out, mode=A.mode, once=A.once, xb=XB, job=JOB_ID)      # 2026-12-24 삼성전자 분석창 고리(중계 ch=samsung · --out/inv 기록) — 못 켜도 그대로 진행
    t = threading.Thread(target=rest_loop, args=(k, A, H), daemon=True); t.start()
    threading.Thread(target=alert_loop, args=(A,), daemon=True).start()       # 2026-12-10 목표가 알림(카카오톡)
    threading.Thread(target=gl_loop, args=(A,), daemon=True).start()          # 2026-12-10 세계 지수(15초)
    try: asyncio.run(amain(A, k, H))
    except KeyboardInterrupt: S.stop = True
    S.stop = True; t.join(timeout=10); XR.close(); UR.close(); FR.close()
    if SAM is not None: SAM.close()                                              # 2026-12-24 삼성전자 분석창 고리
    if RKEY and not A.once and S.newer is None: al_out()                       # 끝나기 전에 보낼 때가 된 카톡(모음·요약 중 아직 때가 안 된 것은 중계에 남아 다음 작업이 보냄)
    save(A)
    if A.once:
        with S.lock:
            for key, o in list(S.q.items())[:12]: print(' ', key, json.dumps(cq(o), ensure_ascii=False)[:300])
            for c, v in list(S.inv.items())[:6]: print('  투자자', c, v)
        print('  웹소켓', S.ws, '· 받은 판', {n: round(time.time() - v, 1) for n, v in S.feeds.items() if isinstance(v, float)})
    if A.out:
        p = os.path.join(A.out, 'rt_log.csv'); new = not os.path.exists(p)
        with open(p, 'a', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            if new: w.writerow(['date', 'id', 'mode', 'end', 'calls', 'rate_err', 'sent', 'ws_msgs', 'stocks'])
            w.writerow([n0.strftime('%Y-%m-%d'), JOB_ID, A.mode, now().strftime('%H:%M:%S'), k.calls, k.errors, S.sent, S.ws.get('msgs', 0), len(S.stocks)])
    log(f'끝 · 호출 {k.calls} · 한도 초과 {k.errors} · 보냄 {S.sent}')
    return 0


if __name__ == '__main__':
    sys.exit(main())

"""선물·옵션 수급 지표 연구 — 1차(국내 핵심) 자료 수집 [A5 국내 자료 수집 에이전트]

모드
  probe : 각 화면(bld)을 짧은 기간으로 불러 응답 열 이름·행 수·첫 행을 deriv/out/probe/ 에 남긴다(인자 조합 확인용).
  full  : 1차 단계 자료 전부를 deriv/data/ 에 CSV 로 저장한다(원자료 열 그대로 + 날짜·출처).
          인자로 할 일만 고를 수 있다. 예) python deriv/collect.py full inv basis

자료 출처: KRX 정보데이터시스템(data.krx.co.kr, 무료·로그인 필요 — 저장소 비밀값 KRX_ID/KRX_PW)
화면 번호 → bld (화면 jsp 에서 확인, 2026-11-18)
  [15001] 전종목 시세                MDCSTAT12501
  [15003] 최근월물 시세 추이(선물)    MDCSTAT12701
  [15008] 투자자별 거래실적           MDCSTAT13101(기간합계) · 13102(일별추이) · 13103(일별추이 상세)
  베이시스 추이(선물)                 MDCSTAT13401(상품) · 13402(개별종목)
  내재변동성 추이(옵션)               MDCSTAT13501
  P/C Ratio 추이(옵션)                MDCSTAT13601
  [12012] 프로그램매매(주식)          MDCSTAT02601
원칙: 못 받은 값은 추정하지 않는다(빈칸 = 확인 불가). 모든 행에 출처·수집 시각을 남긴다.
"""
import datetime as dt
import json
import os
import sys
import time
import traceback

import pandas as pd

KST = dt.timezone(dt.timedelta(hours=9))
ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(ROOT, 'out')
os.makedirs(DATA, exist_ok=True); os.makedirs(os.path.join(OUT, 'probe'), exist_ok=True)
LOG = []
STAMP = dt.datetime.now(KST).strftime('%Y-%m-%d %H:%M KST')
TODAY = dt.datetime.now(KST).date()
_now = dt.datetime.now(KST)
END = TODAY if _now.time() >= dt.time(18, 30) else TODAY - dt.timedelta(days=1)   # 18:30 전이면 오늘 줄(잠정)을 받지 않는다
FAILED = []


def log(m):
    s = f'[{dt.datetime.now(KST):%H:%M:%S}] {m}'
    print(s, flush=True); LOG.append(s)


# 대시보드 수집(같은 KRX 계정 로그인)과 겹치지 않게 기다린다.
# 대시보드 실행 기록(2026-11-15~18): 08:23·15:43·20:23 수동 실행이 2~11분, 나머지 예약 재시도는 1~3분.
BUSY = [((8, 15), (8, 45)), ((9, 18), (9, 35)), ((10, 18), (10, 35)), ((15, 35), (16, 5)), ((16, 38), (16, 55)),
        ((17, 38), (17, 55)), ((20, 15), (20, 45)), ((21, 18), (21, 35)), ((22, 18), (22, 35))]
# 2026-12-07(업그레이드 U-1201-1 ①, 사용자 승인 "u-1201-1 1번 진행"): 쉬는 동안 KRX 줄을 '양보'한다.
#   전에는 쉬는 동안에도 줄을 쥐어, 대시보드 수집이 20분 기다린 뒤 줄 없이 로그인했다(같은 계정 동시 로그인, 12/01 약 2분).
#   KRX_LOCK_PY(워크플로가 받아 둔 krx-lock 가지의 krx_lock.py)가 있으면: 쉬기 시작할 때 yield, 시간대가 끝나면 resume —
#   아무도 안 들어왔으면 그대로(0), 대시보드가 쓰고 비운 뒤 다시 잡았으면 다시 로그인(2), 끝내 못 잡으면 남은 KRX 수집을 멈춤(3).
#   KRX_LOCK_PY 가 없으면(다른 실행) 전처럼 쉬기만 한다. KRX 요청 속도·쉼·BUSY 표는 그대로.
LOCK_PY = os.environ.get('KRX_LOCK_PY', '')
LOGGED_IN = [False]


def lock_cmd(cmd):
    if not LOCK_PY or not os.path.exists(LOCK_PY): return None
    import subprocess
    try: r = subprocess.run([sys.executable, LOCK_PY, cmd], capture_output=True, text=True, timeout=60 * 50)
    except Exception as ex: log(f'KRX 줄 {cmd} 실패: {ex!r}'[:200]); return None
    for ln in (r.stdout or '').strip().splitlines()[-4:]: log('  ' + ln)
    return r.returncode


def wait_clear():
    yielded = False
    while True:
        now = dt.datetime.now(KST)
        if now.weekday() >= 5: break
        hm = (now.hour, now.minute); hit = [b for b in BUSY if b[0] <= hm < b[1]]
        if not hit: break
        if not yielded and LOCK_PY: yielded = lock_cmd('yield') is not None
        end = now.replace(hour=hit[0][1][0], minute=hit[0][1][1], second=0)
        log(f'대시보드 수집 시간대 — {end:%H:%M} KST 까지 대기{"(KRX 줄 양보)" if yielded else ""}'); time.sleep(max(30, (end - now).total_seconds() + 5))
    if yielded:
        rc = lock_cmd('resume')
        if rc == 3:
            log('KRX 줄을 다시 잡지 못함 — 같은 계정이 겹치지 않게 남은 KRX 수집을 멈춤'); raise SystemExit(3)
        if rc == 2 and LOGGED_IN[0]: relogin()                # 그 사이 다른 작업이 같은 계정으로 로그인했으므로 세션을 새로 받는다


wait_clear()  # pykrx 를 import 하는 순간 KRX 에 로그인하므로 그 전에 대시보드 시간대를 피한다
from pykrx.website.krx.krxio import KrxWebIo  # noqa: E402,F401  (import 할 때 KRX_ID/PW 로 로그인)
LOGGED_IN[0] = True


from pykrx.website.comm.webio import get_session  # noqa: E402
URL = 'https://data.krx.co.kr/comm/bldAttendant/getJsonData.cmd'
HDR = {'User-Agent': 'Mozilla/5.0', 'Referer': 'https://data.krx.co.kr/contents/MDC/MDI/outerLoader/index.cmd', 'X-Requested-With': 'XMLHttpRequest'}


LOGOUTS = [0]
def relogin():
    """같은 계정의 다른 세션이 로그인하면 이 세션은 LOGOUT 을 받는다 → 한 번 다시 로그인. 5번 넘게 반복되면 멈춘다."""
    LOGOUTS[0] += 1
    if LOGOUTS[0] > 20: raise SystemExit('KRX 로그인이 계속 끊김(다른 곳에서 같은 계정 사용 중일 수 있음) — 중단')
    krxs = get_session()
    if krxs is not None:
        ok = krxs.refresh(os.environ.get('KRX_ID', ''), os.environ.get('KRX_PW', ''))
        log(f'  재로그인 {"성공" if ok else "실패"} ({LOGOUTS[0]}회째)')


def post_once(bld, p, timeout=40):
    """KRX 한 번 호출(시간 제한 있음 — pykrx 기본 호출은 시간 제한이 없어 멈춘 연결에서 영원히 기다렸다)."""
    krxs = get_session()
    data = dict(p, bld='dbms/MDC/STAT/standard/' + bld)
    if krxs is None:
        import requests
        r = requests.post(URL, headers=HDR, data=data, timeout=timeout)
    else:
        h = krxs.get_headers(); h.update(HDR)
        r = krxs.session.post(URL, headers=h, data=data, timeout=timeout)
    t = r.text.strip()
    if t.startswith('LOGOUT'):
        relogin(); raise ValueError('LOGOUT(재로그인함)')
    if not t.startswith('{'): raise ValueError(f'응답 이상: {t[:80]}')
    js = r.json()
    key = 'output' if 'output' in js else next((x for x in js if isinstance(js[x], list)), None)
    return (js.get(key) or []) if key else [], list(js.keys())


def call(bld, tries=3, chunk=729, **p):
    """화면 호출. 기간(strtDd~endDd)이 2년보다 길면 2년씩 나눠 부르고, 조각마다 따로 재시도한다(실패 조각은 기록하고 넘어감)."""
    if 'strtDd' in p and 'endDd' in p:
        s, e = pd.Timestamp(p['strtDd']), pd.Timestamp(p['endDd']); out = []; keys = []
        while s <= e:
            t = min(s + pd.Timedelta(days=chunk), e); q = dict(p, strtDd=s.strftime('%Y%m%d'), endDd=t.strftime('%Y%m%d'))
            for k in range(tries):
                try:
                    rows, keys = post_once(bld, q); out += rows; break
                except Exception as ex:
                    if k == tries - 1:
                        log(f'  조각 실패 {bld} {q["strtDd"]}~{q["endDd"]}: {ex!r}'[:200]); FAILED.append({'bld': bld, '시작': q['strtDd'], '끝': q['endDd'], '조건': json.dumps({k2: v for k2, v in q.items() if k2 not in ('strtDd', 'endDd')}, ensure_ascii=False), '오류': repr(ex)[:150]})
                    time.sleep(3 + 5 * k)
            s = t + pd.Timedelta(days=1); time.sleep(0.4); wait_clear()
        return out, keys
    last = None
    for k in range(tries):
        try: return post_once(bld, p)
        except Exception as ex: last = ex; time.sleep(3 + 5 * k)
    raise last


def frame(rows, **extra):
    df = pd.DataFrame(rows)
    for k, v in extra.items(): df[k] = v
    df['수집시각'] = STAMP; df['원본'] = 'KRX 정보데이터시스템'
    return df


KEYS = {'inv_daily': ['TRD_DD', '상품', '권리', '단위', '장구분', '상세'], 'inv2_daily': ['TRD_DD', '상품', '권리']}


def save(df, name):
    if name in KEYS and all(k in df for k in KEYS[name]):
        df = df.assign(**{k: df[k].fillna('') for k in KEYS[name]}).drop_duplicates(KEYS[name], keep='last')
    p = os.path.join(DATA, name + ('.csv.gz' if len(df) > 20000 else '.csv'))
    other = os.path.join(DATA, name + ('.csv' if p.endswith('.gz') else '.csv.gz'))
    if os.path.exists(other): os.remove(other)   # 같은 자료가 두 이름으로 남지 않게
    df.to_csv(p, index=False, encoding='utf-8-sig' if not p.endswith('.gz') else 'utf-8')
    log(f'저장 {os.path.basename(p)} {len(df)}행'); return p


# 상품 코드: KRX 화면 값은 10자리(앞 5자리 접두 + 상품 5자리). 접두는 probe 로 확정한다.
PROD = {'FUK2I': '코스피200 선물', 'OPK2I': '코스피200 옵션', 'FUMKI': '미니 코스피200 선물', 'OPMKI': '미니 코스피200 옵션',
        'OPWKI': '코스피200 위클리 옵션(목)', 'OPWKM': '코스피200 위클리 옵션(월)'}
PREFIXES = ['KRDRV', 'KR___']


def d8(d): return pd.Timestamp(d).strftime('%Y%m%d')


# ------------------------------------------------------------------ probe
def probe():
    res = {}
    s, e = '20261101', d8(TODAY - dt.timedelta(days=1))
    def rec(name, bld, **p):
        try:
            rows, keys = call(bld, tries=1, **p)
            res[name] = {'bld': bld, 'params': p, 'n': len(rows), 'keys': keys, 'cols': list(rows[0].keys()) if rows else [], 'head': rows[:3], 'tail': rows[-2:]}
        except Exception as ex:
            res[name] = {'bld': bld, 'params': p, 'error': repr(ex)[:300]}
        log(f"probe {name}: {res[name].get('n', res[name].get('error'))}"); time.sleep(0.6)
    for pre in PREFIXES:
        rec(f'inv13102_{pre}_FUK2I_AMT', 'MDCSTAT13102', inqTpCd='2', prtType='AMT', prtCheck='SUN', isuCd=pre + 'FUK2I', isuCd2='', isuOpt='ALL', aggBasTpCd='0', strtDd=s, endDd=e, share='1', money='1')
    rec('inv13102_FUK2I_QTY_all', 'MDCSTAT13102', inqTpCd='2', prtType='QTY', prtCheck='SUN', isuCd='KRDRVFUK2I', isuCd2='', isuOpt='ALL', aggBasTpCd='', strtDd=s, endDd=e, share='1', money='1')
    rec('inv13103_FUK2I_AMT', 'MDCSTAT13103', inqTpCd='2', prtType='AMT', prtCheck='SUN', isuCd='KRDRVFUK2I', isuCd2='', isuOpt='ALL', aggBasTpCd='0', strtDd=s, endDd=e, share='1', money='1', detailView='1')
    rec('inv13102_OPK2I_C_AMT', 'MDCSTAT13102', inqTpCd='2', prtType='AMT', prtCheck='SUN', isuCd='KRDRVOPK2I', isuCd2='', isuOpt='C', aggBasTpCd='0', strtDd=s, endDd=e, share='1', money='1')
    rec('inv13102_OPWKM_P_AMT', 'MDCSTAT13102', inqTpCd='2', prtType='AMT', prtCheck='SUN', isuCd='KRDRVOPWKM', isuCd2='', isuOpt='P', aggBasTpCd='0', strtDd=s, endDd=e, share='1', money='1')
    rec('inv13101_FUK2I_period', 'MDCSTAT13101', inqTpCd='1', isuCd='KRDRVFUK2I', isuCd2='', isuOpt='ALL', aggBasTpCd='0', strtDd=s, endDd=e, share='1', money='1')
    rec('inv13102_FUK2I_2008', 'MDCSTAT13102', inqTpCd='2', prtType='AMT', prtCheck='SUN', isuCd='KRDRVFUK2I', isuCd2='', isuOpt='ALL', aggBasTpCd='0', strtDd='20081001', endDd='20081031', share='1', money='1')
    rec('inv13102_FUK2I_2001', 'MDCSTAT13102', inqTpCd='2', prtType='AMT', prtCheck='SUN', isuCd='KRDRVFUK2I', isuCd2='', isuOpt='ALL', aggBasTpCd='0', strtDd='20010901', endDd='20010930', share='1', money='1')
    rec('basis13401', 'MDCSTAT13401', secugrpId='1', prodId='KRDRVFUK2I', subProdId='', aggBasTpCd='0', strtDd=s, endDd=e, share='1', money='1')
    rec('basis13401_2008', 'MDCSTAT13401', secugrpId='1', prodId='KRDRVFUK2I', subProdId='', aggBasTpCd='0', strtDd='20081001', endDd='20081031', share='1', money='1')
    rec('iv13501', 'MDCSTAT13501', prodId='KRDRVOPK2I', strtDd=s, endDd=e, share='1', money='1')
    rec('iv13501_2008', 'MDCSTAT13501', prodId='KRDRVOPK2I', strtDd='20081001', endDd='20081031', share='1', money='1')
    rec('pcr13601', 'MDCSTAT13601', prodId='KRDRVOPK2I', aggBasTpCd='0', strtDd=s, endDd=e, share='1', money='1')
    rec('pcr13601_2008', 'MDCSTAT13601', prodId='KRDRVOPK2I', aggBasTpCd='0', strtDd='20081001', endDd='20081031', share='1', money='1')
    rec('front12701', 'MDCSTAT12701', prodId='KRDRVFUK2I', strtDd=s, endDd=e, share='1', money='1')
    rec('front12701_2008', 'MDCSTAT12701', prodId='KRDRVFUK2I', strtDd='20081001', endDd='20081031', share='1', money='1')
    rec('prog02601_range', 'MDCSTAT02601', mktId='STK', strtDd=s, endDd=e, share='1', money='1')
    rec('prog02601_day', 'MDCSTAT02601', mktId='STK', strtDd=e, endDd=e, share='1', money='1')
    rec('prog02601_2008day', 'MDCSTAT02601', mktId='STK', strtDd='20081024', endDd='20081024', share='1', money='1')
    rec('chain12501_OPK2I', 'MDCSTAT12501', trdDd=e, prodId='KRDRVOPK2I', mktTpCd='T', rghtTpCd='T', aggBasTpCd='0', share='1', money='1')
    rec('chain12502_OPK2I', 'MDCSTAT12502', trdDd=e, prodId='KRDRVOPK2I', mktTpCd='T', rghtTpCd='T', aggBasTpCd='0', share='1', money='1')
    rec('chain12501_OPK2I_2010', 'MDCSTAT12501', trdDd='20100105', prodId='KRDRVOPK2I', mktTpCd='T', rghtTpCd='T', aggBasTpCd='0', share='1', money='1')
    rec('chain12501_FUK2I', 'MDCSTAT12501', trdDd=e, prodId='KRDRVFUK2I', mktTpCd='T', rghtTpCd='T', aggBasTpCd='0', share='1', money='1')
    with open(os.path.join(OUT, 'probe', 'probe.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=str)


# ------------------------------------------------------------------ full
START_LONG = '20080101'   # 일별 추이 화면(기간 조회) — KRX 가 주는 데까지(앞쪽은 빈 응답이면 그대로 둔다)
START_DAYLOOP = '20100101'  # 프로그램매매(날짜마다 1번) — 2010년부터
START_CHAIN = '20150101'    # 옵션 전종목(날짜마다 1번, 응답이 큼) — VKOSPI 자료와 맞춰 2015년부터


def inv(pre='KR___'):   # probe(2026-11-18): 투자자별 화면은 'KR___' 접두만 응답. 긴 기간은 매우 느려 120일 조각으로.
    """투자자별 거래실적 일별추이(정규장, 순매수 금액) — 상품 × 권리. 상품마다 상장 무렵부터."""
    # 2026-12-07: 상장 첫 거래일(저장된 첫 줄)로 고침 — 전에는 그 달 1일이라 위클리 두 상품이 늘 '불완전'으로 보여 실행마다 처음부터 다시 받았다(약 2.5분 KRX 로그인)
    start = {'FUK2I': START_LONG, 'OPK2I': START_LONG, 'FUMKI': '20150720', 'OPMKI': '20150720', 'OPWKI': '20190923', 'OPWKM': '20230731'}
    ratio = {'OPWKI': 0.75}   # 위클리(목)는 월물 만기가 있는 주에 상장되지 않아 거래일의 약 81%만 줄이 있다(2019-09-23~2026-12-03: 1,436/1,767)
    jobs = [('FUK2I', 'ALL', False), ('OPK2I', 'C', False), ('OPK2I', 'P', False), ('OPWKI', 'C', False), ('OPWKI', 'P', False),
            ('OPWKM', 'C', False), ('OPWKM', 'P', False), ('FUMKI', 'ALL', False), ('OPMKI', 'C', False), ('OPMKI', 'P', False),
            ('FUK2I', 'ALL', True), ('OPK2I', 'C', True), ('OPK2I', 'P', True)]
    p0 = next((os.path.join(DATA, 'inv_daily' + x) for x in ('.csv.gz', '.csv') if os.path.exists(os.path.join(DATA, 'inv_daily' + x))), None)
    out = [pd.read_csv(p0)] if p0 else []
    done = set(); last = {}; night_recent = None
    known_td = trading_days(START_LONG)[1]
    if out:
        o = out[0]; o['상세'] = o.get('상세', pd.Series('', index=o.index)).fillna('')
        o['_d'] = pd.to_datetime(o['TRD_DD'].astype(str).str[:10], errors='coerce')
        for key, g in o.groupby(['상품', '권리', '상세', '장구분']):
            prod = key[0]
            if key[3] == '야간': continue                                     # 야간은 아래에서 따로 이어받음
            g_end = g['_d'].max().strftime('%Y-%m-%d'); s_iso = pd.Timestamp(start[prod]).strftime('%Y-%m-%d')
            n_td = sum(1 for x in known_td if s_iso <= x <= g_end)               # 그 상품 상장일~마지막 받은 날의 거래일 수(코스피 일별 기준)
            n_exp = (n_td * 0.98 if n_td else len(pd.bdate_range(start[prod], g_end)) * 0.93) * ratio.get(prod, 1.0)
            if len(g) >= n_exp: done.add((key[0], key[1], key[2] == 'Y', key[3])); last[(key[0], key[1], key[2] == 'Y')] = g['_d'].max()
            else: log(f'inv {key} 불완전({len(g)}행 < {int(n_exp)}) — 다시 받음')
        keep = o.apply(lambda r: (r['상품'], r['권리'], r['상세'] == 'Y', r['장구분']) in done, axis=1)
        night = o['장구분'] == '야간'
        nlast = o.loc[night, '_d'].max() if night.any() else None
        n_from = (nlast - pd.Timedelta(days=10)) if nlast is not None and pd.notna(nlast) else None
        keep |= night & (o['_d'] < n_from) if n_from is not None else False      # 2026-12-07: 야간은 마지막 날 10일 전부터만 다시 받음(전에는 2025-06-01부터 전부)
        night_recent = o[night & ~keep].drop(columns=['_d'])                      # 다시 받기에 실패하면 되돌려 놓을 최근 야간 줄
        out = [o[keep].drop(columns=['_d'])]
    for prod, opt, det in jobs:
        st = start[prod]
        if (prod, opt, det, '정규') in done:
            lt = last.get((prod, opt, det))
            if lt is None or lt.date() >= END: continue
            st = (lt + pd.Timedelta(days=1)).strftime('%Y%m%d')        # 이어받기: 마지막 날짜 다음부터
        wait_clear()
        try:
            extra = dict(detailView='1') if det else {}
            rows, _ = call('MDCSTAT13103' if det else 'MDCSTAT13102', chunk=120, inqTpCd='2', prtType='AMT', prtCheck='SUN', isuCd=pre + prod,
                           isuCd2='', isuOpt=opt, aggBasTpCd='0', strtDd=st, endDd=d8(END), share='1', money='1', **extra)
            df = frame(rows, 상품=prod, 상품명=PROD[prod], 권리=opt, 단위='AMT', 장구분='정규', 상세='Y' if det else '')
            log(f'inv {prod} {opt} {"상세" if det else ""}: {len(df)}행')
            if len(df): out.append(df); save(pd.concat(out, ignore_index=True), 'inv_daily'); git_save(f'inv {prod} {opt}{" 상세" if det else ""}')
        except Exception as e: log(f'inv {prod} {opt} 실패: {e!r}'[:300])
    wait_clear()
    try:
        n_st = '20250601'
        if out and len(out[0]) and (out[0]['장구분'] == '야간').any():
            n_st = max(n_st, (pd.to_datetime(out[0].loc[out[0]['장구분'] == '야간', 'TRD_DD'].astype(str).str[:10], errors='coerce').max() + pd.Timedelta(days=1)).strftime('%Y%m%d'))
        rows, _ = call('MDCSTAT13102', chunk=120, inqTpCd='2', prtType='AMT', prtCheck='SUN', isuCd=pre + 'FUK2I', isuCd2='', isuOpt='ALL',
                       aggBasTpCd='2', strtDd=n_st, endDd=d8(END), share='1', money='1')
        if rows: out.append(frame(rows, 상품='FUK2I', 상품명=PROD['FUK2I'], 권리='ALL', 단위='AMT', 장구분='야간', 상세=''))
        elif night_recent is not None and len(night_recent): out.append(night_recent); log('inv 야간: 받은 줄 없음 — 최근 야간 줄을 그대로 둠')
        save(pd.concat(out, ignore_index=True), 'inv_daily')
    except Exception as e:
        log(f'inv 야간 실패: {e!r}'[:300])
        if night_recent is not None and len(night_recent): out.append(night_recent); save(pd.concat(out, ignore_index=True), 'inv_daily')


# 2차(국내 확장) — 상품 목록은 KRX 화면 콤보(B173.bld, 2026-11-18 확인). 상세(13103) 순매수 금액, 정규장.
INV2 = [  # (상품, 권리, 시작, 시장구분 가능)
    ('FUKQI', 'ALL', '20151123', True), ('OPKQI', 'C', '20180326', True), ('OPKQI', 'P', '20180326', True),
    ('FUBM3', 'ALL', START_LONG, True), ('FUBMA', 'ALL', START_LONG, True), ('FUUSD', 'ALL', START_LONG, True),
    ('FUEQU', 'ALL', START_LONG, False), ('OPEQU', 'C', START_LONG, False), ('OPEQU', 'P', START_LONG, False),
    ('FUXAT', 'ALL', '20141117', False), ('FUVKI', 'ALL', '20141117', False), ('FUXI3', 'ALL', '20181001', False),
]
PROD2 = {'FUKQI': '코스닥150 선물', 'OPKQI': '코스닥150 옵션', 'FUBM3': '3년국채 선물', 'FUBMA': '10년국채 선물', 'FUUSD': '미국달러 선물',
         'FUEQU': '주식 선물', 'OPEQU': '주식 옵션', 'FUXAT': '섹터지수 선물', 'FUVKI': '변동성지수 선물', 'FUXI3': 'KRX300 선물'}


def inv2(pre='KR___'):
    p0 = next((os.path.join(DATA, 'inv2_daily' + x) for x in ('.csv.gz', '.csv') if os.path.exists(os.path.join(DATA, 'inv2_daily' + x))), None)
    out = [pd.read_csv(p0)] if p0 else []
    last = {}
    if out:
        o = out[0]; o['_d'] = pd.to_datetime(o['TRD_DD'].astype(str).str[:10], errors='coerce')
        last = o.groupby(['상품', '권리'])['_d'].max().to_dict(); out = [o.drop(columns=['_d'])]
    for prod, opt, st, mkt in INV2:
        lt = last.get((prod, opt))
        if lt is not None and not pd.isna(lt):
            if lt.date() >= END: continue
            st = (lt + pd.Timedelta(days=1)).strftime('%Y%m%d')
        wait_clear()
        try:
            rows, _ = call('MDCSTAT13103', chunk=120, inqTpCd='2', prtType='AMT', prtCheck='SUN', isuCd=pre + prod, isuCd2='', isuOpt=opt,
                           aggBasTpCd='0' if mkt else '', strtDd=st, endDd=d8(END), share='1', money='1', detailView='1')
            df = frame(rows, 상품=prod, 상품명=PROD2[prod], 권리=opt, 단위='AMT', 장구분='정규', 상세='Y')
            out.append(df); log(f'inv2 {prod} {opt}: {len(df)}행')
            save(pd.concat(out, ignore_index=True), 'inv2_daily'); git_save(f'inv2 {prod} {opt}')
        except Exception as e: log(f'inv2 {prod} {opt} 실패: {e!r}'[:300])


def front2():
    """2차 최근월물 일별(가격·미결제): 코스닥150·달러·10년국채·3년국채 선물."""
    parts = []
    for prod in ('FUKQI', 'FUUSD', 'FUBMA', 'FUBM3'):
        wait_clear()
        try:
            rows, _ = call('MDCSTAT12701', prodId='KRDRV' + prod, strtDd=START_LONG, endDd=d8(END), share='1', money='1')
            parts.append(frame(rows, 상품=prod)); log(f'front2 {prod}: {len(rows)}행')
        except Exception as e: log(f'front2 {prod} 실패: {e!r}'[:300])
    if parts: save(pd.concat(parts, ignore_index=True), 'fut_front2_daily')


RANGED_BACK = 40   # 2026-12-07: 이어받기 — 마지막 날짜 40일 전부터만 다시 받는다(전에는 2008년부터 전부, 실행마다 약 4분 KRX 로그인)


def _dkey(df):
    """기간 조회 표의 날짜 칸(TRD_DD 또는 BAS_DD) → 'YYYY-MM-DD'"""
    c = 'TRD_DD' if 'TRD_DD' in df else ('BAS_DD' if 'BAS_DD' in df else None)
    return df[c].astype(str).str[:10].str.replace('/', '-') if c else None


def ranged(name, bld, **p):
    """일별 추이 화면(기간 조회). 2026-12-07(사용자 지시 "한투에서 할수있는건 하고 krx 승인 완료", U-1201-1):
    파일이 있으면 마지막 날짜 RANGED_BACK 일 전부터 END 까지만 받아, 받은 날짜의 기존 줄을 새로 받은 줄로 바꾼다
    (그날 저녁에 받은 잠정값도 다음 실행에서 바뀐다). 받은 줄이 없으면 기존 파일을 그대로 둔다."""
    wait_clear()
    old = None
    for ext in ('.csv', '.csv.gz'):
        f = os.path.join(DATA, name + ext)
        if os.path.exists(f): old = pd.read_csv(f, dtype=str, keep_default_na=False, encoding='utf-8-sig'); break
    ok_old = old is not None and len(old) and _dkey(old) is not None
    start = START_LONG
    if ok_old:
        last = pd.to_datetime(_dkey(old), errors='coerce').max()
        if pd.notna(last): start = max(START_LONG, (last - pd.Timedelta(days=RANGED_BACK)).strftime('%Y%m%d'))
    try:
        rows, _ = call(bld, strtDd=start, endDd=d8(END), share='1', money='1', **p)
        new = frame(rows)
        if not ok_old or start == START_LONG: save(new, name); return
        if not len(new): log(f'{name}: {start}~ 받은 줄 없음 — 기존 그대로'); return
        nk = _dkey(new)
        keep = old[~_dkey(old).isin(set(nk))]                                  # 새로 받은 날짜만 바꾼다(응답에 빠진 날의 기존 줄은 그대로)
        df = pd.concat([keep, new.fillna('').astype(str)], ignore_index=True)
        df = df.assign(_k=_dkey(df)).sort_values('_k', ascending=False, kind='stable').drop(columns='_k')
        log(f'{name}: {start}~{d8(END)} {len(new)}줄 받아 바꿈({nk.min()}~{nk.max()})'); save(df, name)
    except Exception as e: log(f'{name} 실패: {e!r}'[:300])


def basis(): ranged('basis_daily', 'MDCSTAT13401', secugrpId='1', prodId='KRDRVFUK2I', subProdId='', aggBasTpCd='0')
def iv(): ranged('iv_daily', 'MDCSTAT13501', prodId='KRDRVOPK2I')
def pcr(): ranged('pcr_daily', 'MDCSTAT13601', prodId='KRDRVOPK2I', aggBasTpCd='0')
def front(): ranged('fut_front_daily', 'MDCSTAT12701', prodId='KRDRVFUK2I')


def trading_days(start):
    """2026-12-01 사용자 지시(옵션 행사가별이 늘 하루 늦던 것·휴장일 반복 조회 고침):
    - 끝 날짜: 18:30 이후 실행이면 오늘까지(END, 다른 자료와 같은 규칙). 전에는 늘 어제까지라 당일분이 다음 날 저녁에야 들어왔다.
    - 휴장일 건너뛰기: KRX 코스피 일별(data/kospi_long.csv — 'index' 작업이 먼저 갱신)에 있는 날만 거래일로 본다.
      그 파일의 마지막 날 뒤(아직 지수가 없는 날)는 평일이면서 pkg/holidays_kr.json 휴장일이 아닌 날만."""
    known = set()
    try: known = set(pd.read_csv(os.path.join(DATA, 'kospi_long.csv'), usecols=['날짜'])['날짜'].astype(str))
    except Exception: pass
    hol = set()
    try: hol = set(json.load(open(os.path.join(ROOT, '..', 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays', []))
    except Exception: pass
    last = max(known) if known else ''
    days = [d for d in pd.bdate_range(start, END)
            if (d.strftime('%Y-%m-%d') in known) or (d.strftime('%Y-%m-%d') > last and d.strftime('%Y-%m-%d') not in hol)]
    return days, known


EMPTY_F = os.path.join(DATA, '_empty_days.json')   # 2026-12-01: KRX 가 빈 응답을 준 지난 거래일(10일 넘게 지난 날만) — 다음부터 다시 묻지 않는다
def _empty_load():
    try: return json.load(open(EMPTY_F, encoding='utf-8'))
    except Exception: return {}


def dayloop(name, bld, start, maker, every_save=250, post=None):
    """날짜마다 한 번 부르는 화면. 이어받기: 이미 받은 날짜는 건너뛴다."""
    p = os.path.join(DATA, name + '.csv.gz')
    have = pd.read_csv(p) if os.path.exists(p) else pd.DataFrame()
    # 2026-12-01: 그날 저녁에 받은 줄(수집시각의 날짜 = 그 줄의 날짜)은 잠정으로 보고 다음 날 실행에서 한 번 더 받아 바꾼다.
    if len(have) and '수집시각' in have:
        prov = have['수집시각'].astype(str).str[:10] == have['날짜'].astype(str)
        redo = sorted(set(have.loc[prov, '날짜'].astype(str)) - {TODAY.isoformat()})
        if redo: have = have[~have['날짜'].astype(str).isin(redo)]; log(f'{name} 그날 받은 줄 다시 받기: {redo}')
    done = set(have['날짜'].astype(str)) if len(have) else set()
    emp_all = _empty_load(); emp = set(emp_all.get(name, [])); emp_new = []
    cut = (TODAY - dt.timedelta(days=10)).isoformat()
    days, known = trading_days(start); buf = []; n = 0
    for d in days:
        ds = d.strftime('%Y-%m-%d')
        if ds in done or ds in emp: continue
        if known and ds < '2015-01-02' and False: pass
        wait_clear()
        ok = False
        try:
            rows, _ = call(bld, **maker(d8(d))); ok = True
        except Exception as e:
            log(f'{name} {ds} 실패: {e!r}'[:200]); rows = []
        if ok and not rows and ds <= cut: emp_new.append(ds)   # 오류가 아닌 '빈 응답'만 기록
        if rows:
            df = pd.DataFrame(rows); df.insert(0, '날짜', ds)
            if post is not None:
                try: df = post(df)
                except Exception as e: log(f'{name} {ds} 정리 실패: {e!r}'[:200])
            buf.append(df)
        n += 1; time.sleep(0.25)
        if n % every_save == 0 and buf:
            have = pd.concat([have] + buf, ignore_index=True); buf = []; have.to_csv(p, index=False); log(f'{name} 중간 저장 {ds} ({len(have)}행)')
            git_save(f'{name} 중간 {ds}')
    if buf: have = pd.concat([have] + buf, ignore_index=True)
    if emp_new:
        emp_all[name] = sorted(emp | set(emp_new)); json.dump(emp_all, open(EMPTY_F, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        log(f'{name} 빈 응답 지난 거래일 {len(emp_new)}개 기록 — 다음부터 건너뜀')
    if len(have):
        # 2026-12-01: 새 줄의 수집시각이 비던 것 고침(전에는 기존 열을 그대로 써서 새 줄은 빈칸이었음)
        have['수집시각'] = have['수집시각'].fillna(STAMP) if '수집시각' in have else STAMP
        have.to_csv(p, index=False); log(f'저장 {name}.csv.gz {len(have)}행')


def program(): dayloop('program_daily', 'MDCSTAT02601', START_DAYLOOP, lambda s8: dict(mktId='STK', strtDd=s8, endDd=s8, share='1', money='1'))


def compact_chain(df):
    """옵션 전종목 응답을 줄여 저장: 가까운 두 결제월, 기초자산 ±20% 행사가, 필요한 열만."""
    nm = df['ISU_NM'].astype(str)
    m = nm.str.extract(r'\s([CP])\s+(\d{6})\s+([\d.,]+)')   # 2026-11-21(연구소 A): 행사가 1,000 이상은 '1,100.0' 처럼 쉼표 — 쉼표를 떼고 읽음
    df = df.assign(cp=m[0], ym=m[1], K=pd.to_numeric(m[2].str.replace(',', ''), errors='coerce'))
    df = df[df['cp'].notna()]
    n = lambda c: pd.to_numeric(df[c].astype(str).str.replace(',', '').replace({'-': None}), errors='coerce')
    df = df.assign(settle=n('SETL_PRC'), close=n('TDD_CLSPRC'), vol=n('ACC_TRDVOL'), oi=n('ACC_OPNINT_QTY'), spot=n('SPOT_PRC'))
    yms = sorted(df['ym'].dropna().unique())[:2]
    S = df['spot'].median()
    df = df[df['ym'].isin(yms) & (df['K'] >= S * 0.8) & (df['K'] <= S * 1.2)]
    return df[['날짜', 'cp', 'ym', 'K', 'settle', 'close', 'vol', 'oi', 'spot']]


def chain(): dayloop('opt_chain_daily', 'MDCSTAT12501', START_CHAIN, lambda s8: dict(trdDd=s8, prodId='KRDRVOPK2I', mktTpCd='T', rghtTpCd='T', aggBasTpCd='0', share='1', money='1'), post=compact_chain)


def compact_chain_n(df, n_exp=4, band=0.25):
    """옵션 전종목 응답 → 가까운 결제월 n_exp 개(다음 분기 결제월이 늘 들어가도록 4개), 기초자산 ±band 행사가."""
    nm = df['ISU_NM'].astype(str)
    m = nm.str.extract(r'\s([CP])\s+(\d{6})\s+([\d.,]+)')   # 2026-11-21(연구소 A): 행사가 1,000 이상은 '1,100.0' 처럼 쉼표 — 쉼표를 떼고 읽음
    df = df.assign(cp=m[0], ym=m[1], K=pd.to_numeric(m[2].str.replace(',', ''), errors='coerce'))
    df = df[df['cp'].notna()]
    n = lambda c: pd.to_numeric(df[c].astype(str).str.replace(',', '').replace({'-': None}), errors='coerce')
    df = df.assign(settle=n('SETL_PRC'), close=n('TDD_CLSPRC'), vol=n('ACC_TRDVOL'), oi=n('ACC_OPNINT_QTY'), spot=n('SPOT_PRC'))
    yms = sorted(df['ym'].dropna().unique())[:n_exp]
    # 2026-12-01: 그날 저녁(장 마감 뒤)에 받으면 정산가·기초자산가가 0 으로 온다(미결제·거래량은 16:11 에 이미 확정 — krx-pub-watch 측정).
    # 0 을 값으로 남기지 않고 빈칸으로 두고, 기초자산가가 없으면 행사가 범위를 자르지 않는다(전에는 범위가 0~0 이 되어 그날 월물이 통째로 빠졌다).
    # 그날 받은 줄은 다음 날 실행에서 다시 받아 정산가·기초자산가가 채워진 값으로 바뀐다(dayloop).
    for c in ('settle', 'spot'):
        if (df[c].fillna(0) == 0).all(): df[c] = float('nan')
    S = df['spot'].median()
    keep = df['ym'].isin(yms)
    if pd.notna(S) and S > 0: keep &= (df['K'] >= S * (1 - band)) & (df['K'] <= S * (1 + band))
    df = df[keep]
    return df[['날짜', 'cp', 'ym', 'K', 'settle', 'close', 'vol', 'oi', 'spot']]


_CHAINW_LOGGED = set()


def compact_chainw(df):
    """위클리 옵션 전종목 → 이름 그대로(만기 표기가 월물과 달라 원문 보존) + C/P·만기 표기·행사가, 기초자산 ±20%.
    2026-11-20(연구소 A): 첫 수집에서 응답은 왔는데 정리 뒤 0행 — 이름 순서(만기 표기가 C/P 앞에 올 수 있음)나 현물가 칸 없음 때문으로 보고,
    C/P 는 이름 안 어디든 따로 선 글자, 행사가는 이름 끝 숫자, 만기 표기는 나머지로 읽는다. 현물가가 없으면 범위를 자르지 않고 그대로 둔다(추정으로 채우지 않음).
    처음 한 번은 이름 보기를 로그에 남겨 다음 회차에 확인한다."""
    nm = df['ISU_NM'].astype(str).str.strip()
    # 2026-11-20 18시(연구소 A): 실제 이름은 '코스피위클리 C 1909W4 257.5 (주간)' — 끝의 '(주간)' 때문에 행사가를 못 읽어 0행이었음.
    # 끝 괄호 표기를 떼고 읽고, '(야간)' 표기 행은 뺀다(주간 정규장만).
    night = nm.str.contains(r'\(야간\)\s*$', regex=True)
    df = df[~night]; nm = nm[~night].str.replace(r'\s*\([^)]*\)\s*$', '', regex=True).str.strip()
    key = str(df['날짜'].iloc[0])[:4] if '날짜' in df and len(df) else ''
    if 'w' not in _CHAINW_LOGGED:
        _CHAINW_LOGGED.add('w')
        log(f'위클리 이름 보기 {key}: {list(nm.head(3))} / 열 {list(df.columns)} / {len(df)}행'[:600])
    cp = nm.str.extract(r'(?:^|\s)([CP])(?:\s|$)')[0]
    # 2026-11-21(연구소 A): 행사가 1,000 이상은 '1,100.0' 처럼 쉼표 — 2026-02~11 코스피200 800 이상 구간에서 1,000 위 행사가가 빠졌던 원인.
    K = pd.to_numeric(nm.str.extract(r'(\d[\d,]*(?:\.\d+)?)\s*$')[0].str.replace(',', ''), errors='coerce')
    exp = nm.str.replace(r'(?:^|\s)[CP](?:\s|$)', ' ', regex=True).str.replace(r'\d[\d,]*(?:\.\d+)?\s*$', '', regex=True).str.strip()
    df = df.assign(cp=cp, exp=exp, K=K)
    df = df[df['cp'].notna() & df['K'].notna()]
    n = lambda c: pd.to_numeric(df[c].astype(str).str.replace(',', '').replace({'-': None}), errors='coerce') if c in df else float('nan')
    df = df.assign(settle=n('SETL_PRC'), close=n('TDD_CLSPRC'), vol=n('ACC_TRDVOL'), oi=n('ACC_OPNINT_QTY'), spot=n('SPOT_PRC'))
    S = pd.to_numeric(df['spot'], errors='coerce').median() if len(df) else float('nan')
    if pd.notna(S) and S > 0:
        df = df[(df['K'] >= S * 0.8) & (df['K'] <= S * 1.2)]
    if 'ISU_CD' not in df: df = df.assign(ISU_CD=df.get('ISU_SRT_CD', ''))
    return df[['날짜', 'ISU_CD', 'ISU_NM', 'cp', 'exp', 'K', 'settle', 'close', 'vol', 'oi', 'spot']]


OPT_MAKER = lambda prod: (lambda s8: dict(trdDd=s8, prodId=prod, mktTpCd='T', rghtTpCd='T', aggBasTpCd='0', share='1', money='1'))


def chainx():
    """연구소(deriv/lab)용: 월물 옵션 결제월 4개(다음 분기물 포함)·±25% — 분기 만기 뒤 연장(롤오버)되는 콜 물량까지 추적."""
    dayloop('opt_chainx_daily', 'MDCSTAT12501', START_CHAIN, OPT_MAKER('KRDRVOPK2I'), post=lambda d: compact_chain_n(d, 4, 0.25))


def chainx_early():
    """연구소 A 라운드 24(2026-11-21): 월물 4개를 2010-01~2014-12 로 앞당겨 받기 — 지금까지 어떤 후보도 보지 않은 앞 구간(새 표본).
    chainx 와 같은 파일·같은 화면·같은 속도(dayloop 쉼 그대로), 이미 받은 날(2015~)은 건너뜀. KRX 가 빈 응답을 주는 해는 그대로 둔다(추정으로 채우지 않음)."""
    dayloop('opt_chainx_daily', 'MDCSTAT12501', '20100101', OPT_MAKER('KRDRVOPK2I'), post=lambda d: compact_chain_n(d, 4, 0.25))


def chainwt():
    """목요일 위클리 옵션 행사가별(2019-09-23 상장~)."""
    dayloop('opt_chainwt_daily', 'MDCSTAT12501', '20190923', OPT_MAKER('KRDRVOPWKI'), post=compact_chainw)


def chainwm():
    """월요일 위클리 옵션 행사가별(2023-07-31 상장~)."""
    dayloop('opt_chainwm_daily', 'MDCSTAT12501', '20230731', OPT_MAKER('KRDRVOPWKM'), post=compact_chainw)


def roll_days(y0, y1):
    """분기 만기(3·6·9·12월 둘째 목요일, 휴장이면 앞 거래일) 앞 15거래일 ~ 뒤 2거래일. 거래일은 kospi_long.csv."""
    k = pd.read_csv(os.path.join(DATA, 'kospi_long.csv'))
    dcol = '날짜' if '날짜' in k else k.columns[0]
    td = pd.DatetimeIndex(sorted(pd.to_datetime(k[dcol]).unique()))
    td = td[td < pd.Timestamp(TODAY)]
    out = []
    for y in range(y0, y1 + 1):
        for m in (3, 6, 9, 12):
            d = pd.Timestamp(y, m, 1); d += pd.Timedelta(days=(3 - d.weekday()) % 7 + 7)
            if d >= pd.Timestamp(TODAY): continue
            i = td.searchsorted(d, side='right') - 1
            if i < 0 or td[i] < pd.Timestamp('2008-01-01') or td[i] >= pd.Timestamp(TODAY): continue
            out += list(td[max(0, i - 15): i + 3])
    return sorted(set(out))


def compact_fut(df):
    """선물 전종목 응답에서 코스피200 선물 월물만(스프레드 제외): 가격·정산가·거래량·미결제."""
    nm = df['ISU_NM'].astype(str)
    df = df[~nm.str.contains('SP|스프레드', regex=True)].copy()
    df['ym'] = df['ISU_NM'].astype(str).str.extract(r'(\d{6})')[0]
    n = lambda c: pd.to_numeric(df[c].astype(str).str.replace(',', '').replace({'-': None}), errors='coerce') if c in df else float('nan')
    df = df.assign(close=n('TDD_CLSPRC'), settle=n('SETL_PRC'), vol=n('ACC_TRDVOL'), val=n('ACC_TRDVAL'), oi=n('ACC_OPNINT_QTY'), spot=n('SPOT_PRC'))
    keep = ['날짜', 'ISU_CD', 'ISU_NM', 'ym', 'close', 'settle', 'vol', 'val', 'oi', 'spot']
    return df[[c for c in keep if c in df]]


ROLL_PARTS = {'roll1': (2008, 2013), 'roll2': (2014, 2019), 'roll3': (2020, 2026)}
ROLL_PARAMS = [dict(prodId='KRDRVFUK2I', mktTpCd='T', aggBasTpCd='0', share='1', money='1'),
               dict(prodId='KRDRVFUK2I', mktTpCd='T', rghtTpCd='T', aggBasTpCd='0', share='1', money='1'),
               dict(prodId='KRDRVFUK2I', share='1', money='1')]


def roll_part(part):
    """롤오버 연구용: 분기 만기 무렵 코스피200 선물 전 월물 일별. 이어받기(받은 날짜 건너뜀), 파트별로 나눠 받는다."""
    y0, y1 = ROLL_PARTS[part]
    p = os.path.join(DATA, 'fut_roll_daily.csv.gz')
    have = pd.read_csv(p) if os.path.exists(p) else pd.DataFrame()
    done = set(have['날짜']) if len(have) else set()
    days = [d for d in roll_days(y0, y1) if d.strftime('%Y-%m-%d') not in done]
    log(f'{part}: {y0}~{y1} 받을 날 {len(days)}일(이미 {len(done)}일)')
    prm = None; buf = []; n = 0
    for d in days:
        ds = d.strftime('%Y-%m-%d'); wait_clear()
        rows = []
        for cand in ([prm] if prm else ROLL_PARAMS):
            try:
                rows, _ = call('MDCSTAT12501', trdDd=d8(d), **cand)
            except Exception as e:
                log(f'{part} {ds} 실패: {e!r}'[:200]); rows = []
            if rows:
                if prm is None: prm = cand; log(f'{part}: 쓰는 인자 {cand}')
                break
        if rows:
            df = pd.DataFrame(rows); df.insert(0, '날짜', ds)
            try: buf.append(compact_fut(df))
            except Exception as e: log(f'{part} {ds} 정리 실패: {e!r}'[:200])
        else: FAILED.append({'task': part, 'date': ds})
        n += 1; time.sleep(0.25)
        if n % 100 == 0 and buf:
            have = pd.concat([have] + buf, ignore_index=True); buf = []; have.to_csv(p, index=False); git_save(f'{part} 중간 {ds}')
    if buf: have = pd.concat([have] + buf, ignore_index=True)
    if len(have):
        have = have.drop_duplicates(['날짜', 'ISU_CD']); have.to_csv(p, index=False); log(f'{part} 저장 {len(have)}행 · 날짜 {have["날짜"].nunique()}일')


def index_long():
    """코스피·코스피200 지수 일별(가능한 처음부터) — pykrx."""
    from pykrx import stock
    for code, nm in (('1001', 'kospi_long'), ('1028', 'k200_long')):
        wait_clear()
        try:
            df = stock.get_index_ohlcv('19960101', d8(END), code).reset_index(); df['수집시각'] = STAMP; df['원본'] = 'KRX 정보데이터시스템(pykrx)'
            save(df, nm)
        except Exception as e: log(f'{nm} 실패: {e!r}'[:300])


def git_save(msg):
    """Actions 안에서만: 할 일 하나가 끝날 때마다 커밋·push(작업 시간 초과로 결과를 잃지 않게)."""
    if not os.environ.get('GITHUB_ACTIONS'): return
    import subprocess
    with open(os.path.join(OUT, 'log_full_running.txt'), 'w', encoding='utf-8') as f: f.write('\n'.join(LOG))
    cmds = ['git config user.name dashboard-bot', 'git config user.email dashboard-bot@users.noreply.github.com',
            'git add -A deriv/data deriv/out', f'git commit -q -m "deriv-research 수집 {msg}"',
            'git pull -q --rebase origin deriv-research', 'git push -q origin HEAD:deriv-research']
    for c in cmds:
        r = subprocess.run(c, shell=True, capture_output=True, text=True, cwd=os.path.dirname(ROOT))
        if r.returncode and 'commit' not in c: log(f'git 실패: {c} {r.stderr[:200]}')


def drop_big_strike_days(name, band):
    """2026-11-21(연구소 A): 행사가 1,000 이상(이름에 쉼표)을 못 읽어 잘린 날을 파일에서 지워 다시 받게 함 — 그날 기초자산 × (1+band) ≥ 990 인 날.
    지운 날만 dayloop 가 다시 부른다(속도·순서 그대로, 받은 날은 건너뜀). 원자료를 추정으로 채우지 않음."""
    p = os.path.join(DATA, name + '.csv.gz')
    if not os.path.exists(p): return
    d = pd.read_csv(p, low_memory=False)
    sp = d.groupby('날짜')['spot'].median()
    bad = set(sp[sp * (1 + band) >= 990].index)
    if bad:
        d = d[~d['날짜'].isin(bad)]; d.to_csv(p, index=False)
    log(f'{name}: 행사가 1,000 이상 잘린 날 {len(bad)}일 지우고 다시 받음' + (f' ({min(bad)}~{max(bad)})' if bad else ''))


def chainx_fix(): drop_big_strike_days('opt_chainx_daily', 0.25); chainx()
def chainwt_fix(): drop_big_strike_days('opt_chainwt_daily', 0.20); chainwt()
def chainwm_fix(): drop_big_strike_days('opt_chainwm_daily', 0.20); chainwm()


# 2026-12-07 메모(사용자 지시 "한투에서 할수있는건 하고 krx 승인 완료", U-1201-1): 선물옵션 대시보드 19:17 KRX 로그인은 inv·basis·iv·pcr·chainx·chainwt·chainwm.
#   index·front·program 은 main 의 fo/collect_open.py(한국투자·KRX 공개 API, 로그인 없음)가 같은 파일·같은 칸으로 채운다.
#   옵션 행사가별은 같은 날 저녁에 보려고 KRX 로그인에 다시 넣었다(사용자 결정 "방법 둘 다") — 그날 저녁 줄은 잠정이고
#   다음 날 아침 KRX 공개 API 확정값(정산가·기초자산 포함)으로 fo/collect_open.py 가 바꾼다. 아래 작업들은 손으로 다시 받을 때를 위해 남겨 둔다.
TASKS = {'chainx_early': chainx_early, 'chainx_fix': chainx_fix, 'chainwt_fix': chainwt_fix, 'chainwm_fix': chainwm_fix, 'chainx': chainx, 'chainwt': chainwt, 'chainwm': chainwm, 'roll1': lambda: roll_part('roll1'), 'roll2': lambda: roll_part('roll2'), 'roll3': lambda: roll_part('roll3'), 'inv2': inv2, 'front2': front2, 'index': index_long, 'inv': inv, 'basis': basis, 'iv': iv, 'pcr': pcr, 'front': front, 'program': program, 'chain': chain}


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'probe'
    log(f'시작 {mode} {sys.argv[2:]} — 로그인 계정 설정 {"있음" if os.environ.get("KRX_ID") else "없음"}')
    wait_clear()
    try:
        if mode == 'probe': probe()
        else:
            for t in (sys.argv[2:] or list(TASKS)):
                log(f'== {t}')
                try: TASKS[t]()
                except Exception: log(traceback.format_exc()[-800:])
                git_save(t)
    finally:
        if FAILED: pd.DataFrame(FAILED).to_csv(os.path.join(OUT, f'failed_chunks_{dt.datetime.now(KST):%Y%m%d_%H%M}.csv'), index=False, encoding='utf-8-sig')
        with open(os.path.join(OUT, f'log_{mode}_{dt.datetime.now(KST):%Y%m%d_%H%M}.txt'), 'w', encoding='utf-8') as f: f.write('\n'.join(LOG))


if __name__ == '__main__':
    main()

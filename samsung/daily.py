#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""삼성전자 분석창 — 일별 자료 수집·웹판 자료 만들기(2026-12-24 사용자 요청 "삼성전자 분석창 제작": 일·월·년 그래프, 거래량, 투자자별, 선물, 공매도, 세력(공시),
기간별 딥 리서치가 가능한 정보 수집 — 선택: 삼성전자 전용 · 일봉은 상장 이후 전체 · 주식선물 전 월물 · 코스피200 선물 주간·야간 비교 · DART 공시·실적·지분율·신용대차·뉴스).

출처(로그인 없음 — 한국투자 조회 API·네이버 공개 화면·KRX 공개 API(인증키)·OpenDART(키 있을 때)·저장소에 이미 있는 자료):
  px      일봉 상장 이후(네이버 fchart 수정주가 시·고·저·종·거래량) + 거래대금(한국투자 일봉, 받을 수 있는 범위) → daily/price.csv
  invq    외국인·기관·개인 하루 순매수·매수·매도 수량(한국투자 FHKST01010900, 한 번 호출) → daily/invq.csv
  gap     실시간 기록이 빈 구간을 한국투자 통합 1분봉으로(빈 구간이 있는 날만) → fill/날짜.json · d/날짜.json.gz 의 fill
  volcmp  시장별 1분봉 하루 합(KRX · 넥스트레이드) — 공식 거래량과 실시간 누적의 차이가 어디서 나는지 → daily/volcmp.csv
  mkt     투자자별·프로그램 하루 순매수(통합·넥스트레이드 기준, 2025-03-04~) → daily/mkt.csv
  kflow   코스피 투자자별 분 기록(돈의 흐름 판) → mk/날짜.json.gz · 삼성전자 몫 → kflow.json (시간대별 외국인·기관·개인 추정, samsung/flow.py)
  inv12   투자자 12구분 일별 순매수·매수+매도 금액(백만원)·시·고·저·종·거래량·거래대금(한국투자 FHPTJ04160001, 30거래일씩 거슬러 — 주는 데까지) → daily/inv12.csv
  short   공매도 일별 거래(수량·금액·비중, 한국투자 FHPST04830000 100거래일씩) + 잔고(저장소 data/short/balance, 있으면 short-history 사본) → daily/short.csv
  loan    대차(신규·상환·잔고·잔고 금액, 한국투자 HHPST074500C0) → daily/loan.csv · credit 신용(한국투자 FHPST04760000) → daily/credit.csv · prog 프로그램 일별(FHPPG04650201) → daily/prog.csv
  frgn    외국인 보유 주수·보유율(네이버 종목 외국인·기관 표) → daily/frgn_hold.csv
  sf      삼성전자 주식선물 전 월물 일별(KRX 공개 API 주식선물(유가) 일별매매정보 — D+1 아침부터, 하루 1건 + 뒤로 채우기 예산) → daily/stkfut.csv
  k200    코스피200 선물 주간(근월물)·야간·선물 투자자별(vp-data 가지 daily/fut.csv·futn.csv·inv_fut.csv 그대로 복사) → daily/k200*.csv
  dart    공시 목록(OpenDART list, DART_API_KEY 있을 때) → daily/dart.csv · fin 분기 실적(한국투자 손익계산서 FHKST66430200) → daily/fin_q.csv
  news    네이버 증권 종목 뉴스 머리기사(제목·시각·언론사·주소) → daily/news.csv
나가는 것: --sd(samsung-data 가지 사본) daily/*.csv · state.json · daily.json.gz(화면용 묶음) · --docs(docs/samsung/data) summary.json(작은 요약)
받지 못한 값은 비운다(추정으로 채우지 않음 — 화면에 '확인 불가'). 비밀값은 환경변수로만 읽고 찍지 않는다. 주문·KRX 로그인 없음.
  python samsung/daily.py --sd _sd --docs docs/samsung/data [--backfill] [--only px,inv12,...] [--budget-min 20]
"""
import argparse, csv, gzip, html as htmlmod, io, json, math, os, re, sys, time, urllib.parse
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import ghread  # noqa: E402  공개 주소로 못 읽을 때의 예비 길(2027-01-02)
KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
CODE = os.environ.get('SAM_CODE', '005930'); NAME = '삼성전자'; DART_CORP = os.environ.get('SAM_DART_CORP', '00126380')
Q = '/uapi/domestic-stock/v1/quotations/'
REPO = os.environ.get('GITHUB_REPOSITORY', 'june1579-cmd/kospi-dashboard')
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'}
T0 = time.time(); BUDGET = [20 * 60]; CALLS = defaultdict(int); NOTES = []


def log(*a): print(f'[{now():%H:%M:%S}]', *a, flush=True)
def over(): return time.time() - T0 > BUDGET[0]
def fnum(v):
    try: return None if v in (None, '') else float(str(v).replace(',', ''))
    except (TypeError, ValueError): return None
def d8(d): return d.strftime('%Y%m%d')
def p8(s): return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
def iso(s8): return f'{s8[:4]}-{s8[4:6]}-{s8[6:8]}' if s8 and len(s8) == 8 else s8
def cell(v):
    if v is None or v == '': return ''
    if isinstance(v, float): return str(int(v)) if v.is_integer() else f'{v:.4f}'.rstrip('0').rstrip('.')
    return str(v)


# ───────────────────────── CSV 표(날짜 열쇠) ─────────────────────────
class Table:
    def __init__(self, path, cols, key='date'):
        self.path, self.cols, self.key = path, list(cols), key; self.R = {}
        if os.path.exists(path):
            with open(path, encoding='utf-8', newline='') as f:
                for r in csv.DictReader(f):
                    k = tuple(r.get(x, '') for x in self.key) if isinstance(self.key, tuple) else r.get(key, '')
                    self.R[k] = {c: r.get(c, '') for c in self.cols}
                    for c in r:
                        if c not in self.cols: self.cols.append(c); self.R[k][c] = r[c]
        self.n0 = len(self.R); self.changed = 0

    def put(self, k, vals):
        kk = tuple(k) if isinstance(self.key, tuple) else k
        r = self.R.get(kk)
        if r is None:
            r = {c: '' for c in self.cols}
            if isinstance(self.key, tuple):
                for c, v in zip(self.key, kk): r[c] = v
            else: r[self.key] = kk
            self.R[kk] = r
        ch = False
        for c, v in vals.items():
            if c not in self.cols: self.cols.append(c)
            s = cell(v)
            if v is not None and r.get(c, '') != s: r[c] = s; ch = True
        self.changed += ch

    def dates(self): return sorted(self.R)

    def drop_today(self, before_hour):
        """오늘 줄은 그 값이 확정되는 시각 전이면 지운다(장중 부분 값·0 이 확정치처럼 보이지 않게, 2026-12-24)"""
        if now().hour >= before_hour: return 0
        t = now().date().isoformat(); ks = [k for k in self.R if (k[0] if isinstance(k, tuple) else k) == t]
        for k in ks: del self.R[k]
        if ks: log(f'  오늘({t}) 미완성 줄 {len(ks)}개는 넣지 않음({before_hour}시 뒤 확정)')
        return len(ks)

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, 'w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=self.cols, extrasaction='ignore'); w.writeheader()
            for k in sorted(self.R): w.writerow({c: self.R[k].get(c, '') for c in self.cols})
        log(f'  {os.path.relpath(self.path)}: {len(self.R)}줄(+{len(self.R) - self.n0}) · 바뀐 줄 {self.changed}')


# ───────────────────────── 한국투자 ─────────────────────────
def kis_client():
    try:
        from reach.kis import KIS
        k = KIS(gap=0.42)
        if k.ok(): return k
    except Exception as e: log('한국투자 도구 못 만듦', type(e).__name__)
    return None


def kis_pages(k, src, hi, lo, max_calls):
    """stockpat/collect.py 의 출처별 호출(_call)을 그대로 써서 hi 부터 lo 까지 거슬러 받음 → {날짜8: 값} (dates 는 거래일 기준)"""
    from stockpat.collect import _call
    out = {}; cur = hi; calls = 0
    if src == 'credit': cur = d8(p8(hi) + timedelta(days=4))
    while calls < max_calls and not over():
        rows, ok, full = _call(k, src, CODE, cur, lo); calls += 1; CALLS['kis'] += 1
        if not ok or not rows:
            if calls == 1:
                log(f'  {src}: 첫 호출에 줄 없음(ok={ok}) · 기준일 {cur} — 마지막 응답 {str(getattr(k, "last_err", ""))[:120]}')
                if src in ('inv', 'credit', 'prog') and not over():          # 기준일을 전 거래일로 물려 한 번 더(오늘 날짜를 아직 안 받을 때)
                    cur2 = d8(p8(cur) - timedelta(days=1)); rows, ok, full = _call(k, src, CODE, cur2, lo); calls += 1; CALLS['kis'] += 1
                    if ok and rows: cur = cur2
                    else: log(f'  {src}: 전 거래일 {cur2} 기준으로도 없음(ok={ok})'); break
                else: break
            else: break
        for d, v, _c in rows: out.setdefault(d, {}).update({kk: vv for kk, vv in v.items() if vv is not None})
        first = min(d for d, _v, _c in rows)
        if first <= lo or len(rows) < full: break
        nxt = d8(p8(min(c for _d, _v, c in rows)) - timedelta(days=1))
        if nxt >= cur: break
        cur = nxt
    return out, calls


def src_inv12(k, sd, backfill):
    T = Table(os.path.join(sd, 'daily', 'inv12.csv'), ['date'])
    hi = d8(now().date()); have = T.dates()
    lo = '19900101' if backfill or not have else d8(p8(have[-1].replace('-', '')) - timedelta(days=10))
    out, calls = kis_pages(k, 'inv', hi, lo, 400 if (backfill and not have) else 3)
    if backfill and have:                                   # 뒤로 채우기 두 번째부터는 가장 이른 날 앞으로 이어서(한 번에 최대 300번)
        out2, c2 = kis_pages(k, 'inv', d8(p8(have[0].replace('-', '')) - timedelta(days=1)), lo, 300); out.update(out2); calls += c2
    today = d8(now().date())
    for d, v in out.items():
        if d == today and now().hour < 16: continue            # 장중 부분 값은 넣지 않음
        T.put(iso(d), v)
    T.save(); log(f'  투자자 12구분: 호출 {calls} · 받은 날 {len(out)} · 가장 이른 {min(out) if out else None}')
    return {'calls': calls, 'oldest': min(out) if out else None}


def src_invq(k, sd):
    """외국인·기관·개인 하루 순매수·매수·매도 수량(주)과 순매수 금액(백만원) — 한국투자 주식현재가 투자자(FHKST01010900, 한 번에 최근 30거래일, KRX 기준·시간외 포함).
    장중 가집계(14:30)에서 마감까지의 몫을 나누려면 '수량' 확정치가 있어야 한다. 실시간 수집이 마감 뒤 부르는 것과 같은 조회라 단위·기준이 같다(2026-12-24 20:20 점검 — 네이버 일별은 그날 저녁에 아직 없었음)."""
    T = Table(os.path.join(sd, 'daily', 'invq.csv'), ['date', 'c', 'q_prsn', 'q_frgn', 'q_orgn', 'b_prsn', 'b_frgn', 'b_orgn', 's_prsn', 's_frgn', 's_orgn', 'a_prsn', 'a_frgn', 'a_orgn'])
    r = k.get('/uapi/domestic-stock/v1/quotations/inquire-investor', 'FHKST01010900', {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': CODE}); CALLS['kis'] += 1
    today = d8(now().date()); n = 0
    for x in r.get('output') or []:
        if not isinstance(x, dict): continue
        d = str(x.get('stck_bsop_date') or ''); q = {p: fnum(x.get(f'{p}_ntby_qty')) for p in ('prsn', 'frgn', 'orgn')}
        if len(d) != 8 or any(v is None for v in q.values()) or not any(q.values()): continue       # 오늘 줄은 마감 전에는 빈칸으로 온다
        if d == today and now().hour < 16: continue
        T.put(iso(d), {'c': fnum(x.get('stck_clpr')), **{f'q_{p}': v for p, v in q.items()}, **{f'b_{p}': fnum(x.get(f'{p}_shnu_vol')) for p in q}, **{f's_{p}': fnum(x.get(f'{p}_seln_vol')) for p in q},
                       **{f'a_{p}': fnum(x.get(f'{p}_ntby_tr_pbmn')) for p in q}}); n += 1
    T.save(); log(f'  투자자별 수량: 받은 날 {n} · 마지막 {max(T.R) if T.R else None}' + ('' if n else f' — 응답 {str(getattr(k, "last_err", ""))[:120]}'))
    return {'days': n, 'last': max(T.R) if T.R else None}


def src_gap(k, sd):
    """실시간 기록이 빈 구간(days.json 의 gaps, 1,000주 이상)을 한국투자 **통합 1분봉**(FHKST03010230, UN — KRX+넥스트레이드, 지난 1년치를 줌)으로 받아 둔다 → fill/날짜.json, 하루치 d/날짜.json.gz 의 'fill'.
    매수·매도 구분과 세력은 알 수 없다(화면 '구분 없음'). 받은 날은 다시 받지 않는다(구간이 바뀌면 다시). 앞뒤 10분은 우리 분봉과 견줘 시각 이름이 같은지·거래량이 맞는지 'cmp' 에 남긴다. 한 구간에 호출 1~4번."""
    try: days = json.load(open(os.path.join(sd, 'days.json'), encoding='utf-8'))['days']
    except Exception as e: log('  days.json 없음', type(e).__name__); return None
    os.makedirs(os.path.join(sd, 'fill'), exist_ok=True); res = {}; today = now().strftime('%Y-%m-%d')
    for x in days:
        d = x['date']; gs = [g for g in x.get('gaps') or [] if g[2] >= 1000]; fp = os.path.join(sd, 'fill', d + '.json'); dp = os.path.join(sd, 'd', d + '.json.gz')
        if not gs or (d == today and now().hour < 20) or not os.path.exists(dp): continue
        try: old = json.load(open(fp, encoding='utf-8'))
        except Exception: old = None
        j = json.load(gzip.open(dp, 'rt', encoding='utf-8')); ix = {c: i for i, c in enumerate(j.get('cols') or [])}; ours = {b[ix['m']]: b[ix['v']] or 0 for b in j['bars']}
        if not old or old.get('gaps') != gs or not old.get('bars'):
            got = {}
            for a, b, q in gs:
                end = min(b + 10, 20 * 60)
                for _ in range(5):
                    r = k.get('/uapi/domestic-stock/v1/quotations/inquire-time-dailychartprice', 'FHKST03010230',
                              {'FID_COND_MRKT_DIV_CODE': 'UN', 'FID_INPUT_ISCD': CODE, 'FID_INPUT_HOUR_1': f'{end // 60:02d}{end % 60:02d}00', 'FID_INPUT_DATE_1': d.replace('-', ''), 'FID_PW_DATA_INCU_YN': 'N', 'FID_FAKE_TICK_INCU_YN': ''}); CALLS['kis'] += 1
                    ms = []
                    for y in r.get('output2') or []:
                        t = str(y.get('stck_cntg_hour') or '') if isinstance(y, dict) else ''
                        if len(t) != 6 or str(y.get('stck_bsop_date')) != d.replace('-', ''): continue
                        m = int(t[:2]) * 60 + int(t[2:4]); v = [fnum(y.get(z)) for z in ('stck_oprc', 'stck_hgpr', 'stck_lwpr', 'stck_prpr', 'cntg_vol')]; ms.append(m)
                        if None not in v: got[m] = v
                    if not ms or min(ms) <= max(a - 10, 480) or min(ms) >= end: break
                    end = min(ms) - 1
            ing = {m for a, b, _ in gs for m in range(a, b + 1)}; near = [m for m in got if m not in ing and m in ours]
            bars = [[m] + got[m] for m in sorted(got) if m in ing]; add_ = sum(max(0, b[5] - ours.get(b[0], 0)) for b in bars); miss = sum(g[2] for g in gs)
            old = {'date': d, 'src': '한국투자 통합 1분봉', 'at': now().strftime('%Y-%m-%d %H:%M'), 'gaps': gs, 'miss': miss, 'added': add_, 'bars': bars,
                   'cmp': {'n': len(near), 'same': sum(1 for m in near if got[m][4] == ours[m]), 'un': sum(got[m][4] for m in near), 'ours': sum(ours[m] for m in near)}}
            if bars: json.dump(old, open(fp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            log(f"  {d} 빈 구간 {[f'{a // 60:02d}:{a % 60:02d}~{b // 60:02d}:{b % 60:02d}' for a, b, _ in gs]} — 통합 1분봉 {len(bars)}개로 {add_:,.0f}주 채움(누적으로 잰 빠진 양 {miss:,.0f}주, {add_ / miss * 100:.1f}%) · 앞뒤 {len(near)}분 견줌 같은 분 {old['cmp']['same']} 합 {old['cmp']['un']:,.0f} ↔ {old['cmp']['ours']:,.0f}" + ('' if bars else f" · 응답 {str(getattr(k, 'last_err', ''))[:120]}"))
        if old.get('bars') and (j.get('fill') or {}).get('bars') != old['bars']:
            j['fill'] = {q: old[q] for q in ('src', 'gaps', 'miss', 'added', 'bars')}
            with gzip.GzipFile(dp, 'wb', mtime=0) as f_: f_.write(json.dumps(j, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
        res[d] = {'miss': old.get('miss'), 'added': old.get('added')}
    return res


MKT_LO = '20250304'                                             # 넥스트레이드 개장일(그 전에는 KRX = 통합)


def src_mkt(k, sd, backfill=False):
    """투자자별·프로그램 하루 순매수 수량(주)을 **통합(UN)·넥스트레이드(NX)** 기준으로도 → daily/mkt.csv (2026-12-29).
    inv12·invq·prog 는 KRX 만이다. 거래량은 통합으로 보여 주므로 같은 기준 값이 따로 있어야 한다(예: 12/28 프로그램 KRX +42.7만 ↔ 장중 통합 누적 −77.0만).
    한국투자 종목별 투자자매매동향 일별(FHPTJ04160001)·종목별 프로그램 일별(FHPPG04650201), 시장 구분 UN·NX. NX 응답의 거래량 칸은 하루씩 밀려 와서 쓰지 않는다(순매수 칸은 KRX + NX = UN 으로 맞음)."""
    T = Table(os.path.join(sd, 'daily', 'mkt.csv'), ['date', 'f_un', 'o_un', 'p_un', 'pg_un', 'f_nx', 'o_nx', 'p_nx', 'pg_nx'])
    T.cols = [c for c in T.cols if c not in ('v_un', 'v_nx')]
    have = [d for d in T.dates() if T.R[d].get('f_un') not in ('', None) and T.R[d].get('pg_un') not in ('', None)]; lo = MKT_LO if backfill or not have else d8(p8(have[-1].replace('-', '')) - timedelta(days=12)); calls = 0; got = {}
    for m, s_ in (('UN', 'un'), ('NX', 'nx')):
        for kind in ('inv', 'pg'):
            cur = d8(now().date()); n0 = calls; days = 0
            while calls - n0 < 40 and not over():
                if kind == 'inv': r = k.get(Q + 'investor-trade-by-stock-daily', 'FHPTJ04160001', {'FID_COND_MRKT_DIV_CODE': m, 'FID_INPUT_ISCD': CODE, 'FID_INPUT_DATE_1': cur, 'FID_ORG_ADJ_PRC': '', 'FID_ETC_CLS_CODE': ''}, tries=3); rows = r.get('output2')
                else: r = k.get(Q + 'program-trade-by-stock-daily', 'FHPPG04650201', {'FID_COND_MRKT_DIV_CODE': m, 'FID_INPUT_ISCD': CODE, 'FID_INPUT_DATE_1': cur}, tries=3); rows = r.get('output')
                calls += 1; CALLS['kis'] += 1; rows = [x for x in rows or [] if isinstance(x, dict) and len(str(x.get('stck_bsop_date') or '')) == 8]
                if not rows:
                    if calls - n0 == 1: log(f'  {m} {kind}: 첫 호출에 줄 없음 {str(getattr(k, "last_err", ""))[:120]}'); cur = d8(p8(cur) - timedelta(days=1)); r = None
                    if calls - n0 >= 2: break
                    continue
                for x in rows:
                    d = iso(x['stck_bsop_date'])
                    if x['stck_bsop_date'] < MKT_LO: continue
                    v = {'f_' + s_: fnum(x.get('frgn_ntby_qty')), 'o_' + s_: fnum(x.get('orgn_ntby_qty')), 'p_' + s_: fnum(x.get('prsn_ntby_qty'))} if kind == 'inv' else {'pg_' + s_: fnum(x.get('whol_smtn_ntby_qty'))}
                    if kind == 'inv' and not any(v[q + s_] for q in ('f_', 'o_', 'p_')): continue          # 아직 안 나온 날은 0 으로 온다
                    got.setdefault(d, {}).update({a: b for a, b in v.items() if b is not None}); days += 1
                mn = min(x['stck_bsop_date'] for x in rows)
                if mn <= lo: break
                nx = d8(p8(mn) - timedelta(days=1))
                if nx >= cur: break
                cur = nx
            log(f'  {m} {"투자자" if kind == "inv" else "프로그램"}: 호출 {calls - n0} · 줄 {days}')
    for d, v in got.items():
        if v.get('f_nx') is None: v = {q: z for q, z in v.items() if q not in ('f_un', 'o_un', 'p_un')}                    # 넥스트레이드 몫이 아직 안 나온 날(저녁)에는 통합 칸에 KRX 값만 온다 → 넣지 않음
        if v.get('pg_nx') is None: v.pop('pg_un', None)
        T.put(d, v)
    T.drop_today(18); T.save()
    for d in T.dates()[-6:]: log('   ', {a: b for a, b in T.R[d].items() if b != ''})
    return {'days': len(T.R), 'calls': calls}


def src_volcmp(k, sd):
    """공식 하루 거래량이 실시간 누적보다 많은 날이 있는 까닭을 가르는 표 → daily/volcmp.csv. 한국투자 1분봉(지난 1년) 하루 합을 시장별(KRX J · 넥스트레이드 NX)로 재어 공식 일봉(price.csv v · v_nx)과 견준다.
    1분봉 합 = 체결로 지나간 거래. 공식 일봉이 그보다 많으면 그만큼은 체결 글·분봉으로 오지 않은 거래(장 마감 뒤 대량매매 따위). 틱을 기록한 날만, 하루에 한 번(호출 약 10번)."""
    T = Table(os.path.join(sd, 'daily', 'volcmp.csv'), ['date', 'j_reg', 'j_close', 'j_after', 'nx_pre', 'nx_reg', 'nx_after', 'j_n', 'nx_n'])
    try: days = [x['date'] for x in json.load(open(os.path.join(sd, 'days.json'), encoding='utf-8'))['days']]
    except Exception as e: log('  days.json 없음', type(e).__name__); return None
    today = now().strftime('%Y-%m-%d'); n = 0
    for d in days[-15:]:
        if d in T.R or (d == today and now().hour < 21): continue
        got = {}
        for mkt in ('J', 'NX'):
            end, b = 20 * 60, {}
            for _ in range(9):
                r = k.get('/uapi/domestic-stock/v1/quotations/inquire-time-dailychartprice', 'FHKST03010230',
                          {'FID_COND_MRKT_DIV_CODE': mkt, 'FID_INPUT_ISCD': CODE, 'FID_INPUT_HOUR_1': f'{end // 60:02d}{end % 60:02d}00', 'FID_INPUT_DATE_1': d.replace('-', ''), 'FID_PW_DATA_INCU_YN': 'N', 'FID_FAKE_TICK_INCU_YN': ''}); CALLS['kis'] += 1
                ms = []
                for y in r.get('output2') or []:
                    t = str(y.get('stck_cntg_hour') or '') if isinstance(y, dict) else ''
                    if len(t) != 6 or str(y.get('stck_bsop_date')) != d.replace('-', ''): continue
                    m = int(t[:2]) * 60 + int(t[2:4]); ms.append(m); v = fnum(y.get('cntg_vol'))
                    if v is not None: b[m] = v
                if not ms or min(ms) <= 480 or min(ms) >= end: break
                end = min(ms) - 1
            got[mkt] = b
        J, N = got['J'], got['NX']
        if not J or not N: log(f"  {d} 1분봉 없음(J {len(J)} · NX {len(N)}) {str(getattr(k, 'last_err', ''))[:100]}"); continue
        S = lambda b, lo, hi: sum(v for m, v in b.items() if lo <= m < hi)
        x = {'j_reg': S(J, 0, 930), 'j_close': S(J, 930, 931), 'j_after': S(J, 931, 1500), 'nx_pre': S(N, 0, 540), 'nx_reg': S(N, 540, 930), 'nx_after': S(N, 930, 1500), 'j_n': len(J), 'nx_n': len(N)}; T.put(d, x); n += 1
        log(f"  {d} KRX 분봉 합 {x['j_reg'] + x['j_close'] + x['j_after']:,.0f}(정규 {x['j_reg']:,.0f} · 마감 {x['j_close']:,.0f} · 뒤 {x['j_after']:,.0f}, {len(J)}개) · 넥스트레이드 {x['nx_pre'] + x['nx_reg'] + x['nx_after']:,.0f}({len(N)}개)")
    T.save(); return {'days': len(T.R), 'new': n}


def src_short(k, sd, backfill, short_hist=None):
    """공매도 거래는 두 가지가 있다(2026-12-24 자동 대조에서 섞인 것을 찾음):
      · KRX 공시 파일(저장소 data/short/trade) — 넥스트레이드까지 합친 수량, 비중 = ÷ total_vol(통합에서 프리마켓을 뺀 거래량) → 으뜸값 s_qty·s_val·s_rt·total_vol (src=krx)
      · 한국투자 조회(시장 J) — KRX 에서만 판 수량, 비중 = ÷ KRX 거래량 → k_qty·k_val·k_rt 로 따로 두고, 공시 파일이 아직 없는 날만 으뜸값 자리에 넣는다(src=kis, 파일이 오면 바뀜)"""
    T = Table(os.path.join(sd, 'daily', 'short.csv'), ['date', 's_qty', 's_val', 's_rt', 'total_vol', 'bal_qty', 'bal_amt', 'bal_ratio', 'list_shrs', 'mktcap', 'k_qty', 'k_val', 'k_rt', 'src'])
    have = [d for d in T.dates() if T.R[d].get('s_qty')]
    hi = d8(now().date()); lo = '20160101' if backfill or not have else d8(p8(have[-1].replace('-', '')) - timedelta(days=12))
    out, calls = kis_pages(k, 'short', hi, lo, 60 if backfill else 2) if k else ({}, 0)
    for d, v in out.items():
        if d == hi and not v.get('s_qty'): continue             # 오늘 공매도가 0 으로 오는 것은 아직 집계 전(확정은 저녁)
        dd = iso(d); T.put(dd, {'k_qty': v.get('s_qty'), 'k_val': v.get('s_val'), 'k_rt': v.get('s_rt')})
        if not T.R[dd].get('total_vol'): T.put(dd, {'s_qty': v.get('s_qty'), 's_val': v.get('s_val'), 's_rt': v.get('s_rt'), 'src': 'kis'})
    T.drop_today(18)
    # 잔고: 저장소 data/short/balance(2026~) + 거래량 비중 확인용 data/short/trade, 필요하면 short-history 사본(2016~2025)
    n_b = 0
    for base in [os.path.join(ROOT, 'data', 'short')] + ([short_hist] if short_hist else []):
        for kind in ('balance', 'trade'):
            d = os.path.join(base, kind)
            if not os.path.isdir(d): continue
            files = sorted(os.listdir(d))
            if not backfill and base == os.path.join(ROOT, 'data', 'short'): files = files[-12:]
            for fn in files:
                if not fn.endswith('.csv.gz'): continue
                dd = iso(fn[:8])
                if not backfill and dd in T.R and (T.R[dd].get('bal_qty') if kind == 'balance' else T.R[dd].get('src') == 'krx'): continue
                try:
                    with gzip.open(os.path.join(d, fn), 'rt', encoding='utf-8') as f:
                        for r in csv.DictReader(f):
                            if r.get('code') != CODE: continue
                            if kind == 'balance': T.put(dd, {'bal_qty': fnum(r.get('bal_qty')), 'bal_amt': fnum(r.get('bal_amt')), 'bal_ratio': fnum(r.get('bal_ratio')), 'list_shrs': fnum(r.get('list_shrs')), 'mktcap': fnum(r.get('mktcap'))})
                            else: T.put(dd, {'total_vol': fnum(r.get('total_vol')), 's_qty': fnum(r.get('short_vol')), 's_val': fnum(r.get('short_val')), 's_rt': fnum(r.get('vol_ratio')), 'src': 'krx'})
                            n_b += 1; break
                except Exception as e: log('  공매도 파일 못 읽음', fn, type(e).__name__)
    T.save(); log(f'  공매도: 한국투자 호출 {calls} · 거래 {len(out)}날 · 저장소 파일에서 {n_b}줄')
    return {'calls': calls, 'files': n_b}


def src_simple(k, sd, src, backfill, name, lo0):
    T = Table(os.path.join(sd, 'daily', f'{name}.csv'), ['date'])
    have = T.dates(); hi = d8(now().date())
    lo = lo0 if backfill or not have else d8(p8(have[-1].replace('-', '')) - timedelta(days=12))
    out, calls = kis_pages(k, src, hi, lo, 200 if (backfill and not have) else 2)
    if backfill and have:
        out2, c2 = kis_pages(k, src, d8(p8(have[0].replace('-', '')) - timedelta(days=1)), lo, 200); out.update(out2); calls += c2
    for d, v in out.items(): T.put(iso(d), v)
    T.drop_today(18)                                            # 프로그램·대차·신용의 오늘 값은 장중에는 부분 값
    T.save(); log(f'  {name}: 호출 {calls} · 받은 날 {len(out)} · 가장 이른 {min(out) if out else None}')
    return {'calls': calls, 'oldest': min(out) if out else None}


def kis_daily_pages(k, mkt, hi, lo, max_calls, adj='0'):
    """한국투자 일봉(FHKST03010100) — 시장 구분 J(KRX)·NX(넥스트레이드)·UN(통합), 100거래일씩 거슬러 → {날짜8: {o,h,l,c,v,val}}"""
    out = {}; end = hi; calls = 0
    while calls < max_calls and not over():
        st = end - timedelta(days=150)
        r = k.get(Q + 'inquire-daily-itemchartprice', 'FHKST03010100', {'FID_COND_MRKT_DIV_CODE': mkt, 'FID_INPUT_ISCD': CODE, 'FID_INPUT_DATE_1': d8(st), 'FID_INPUT_DATE_2': d8(end),
                                                                        'FID_PERIOD_DIV_CODE': 'D', 'FID_ORG_ADJ_PRC': adj}, tries=3); calls += 1; CALLS['kis'] += 1
        rows = [x for x in (r.get('output2') or []) if isinstance(x, dict) and x.get('stck_bsop_date') and fnum(x.get('stck_clpr'))]
        if not rows: break
        for x in rows:
            out[x['stck_bsop_date']] = {'o': fnum(x.get('stck_oprc')), 'h': fnum(x.get('stck_hgpr')), 'l': fnum(x.get('stck_lwpr')), 'c': fnum(x.get('stck_clpr')), 'v': fnum(x.get('acml_vol')), 'val': fnum(x.get('acml_tr_pbmn'))}
        first = min(x['stck_bsop_date'] for x in rows)
        if first <= lo or len(rows) < 90: break
        end = p8(first) - timedelta(days=1)
    return out, calls


def newest_close(T, sd, d):
    """가장 새 거래일의 종가를 우리 실시간 기록의 15:30 동시호가 체결가로(2026-12-29).
    한국투자는 그날 저녁부터 다음 거래일 아침까지 KRX 일봉의 종가 칸에 시간외 마지막 값을 준다 — 12/24 183,900 · 12/28 179,100 · 12/29 180,400(우리 15:30 체결가는 183,700 · 178,700 · 181,100). 12/14~12/28 열흘 모두 우리 15:30 체결가가 나중에 온 공식 종가와 같았다.
    그대로 두면 저녁 일봉이 틀리고, 월요일에는 아침 수집이 없어 '전일 종가'까지 틀린다. 바꾼 날은 받은 값을 c_tmp 에 남기고, 다음 거래일에 공식 값이 오면 저절로 덮인다. 15:30 봉이 없으면 그대로 둔다."""
    try: j = json.load(gzip.open(os.path.join(sd, 'd', d + '.json.gz'), 'rt', encoding='utf-8')); c = j['cols']; m, p = c.index('m'), c.index('c'); q = next((b[p] for b in j['bars'] if b[m] == 930), None)
    except (OSError, ValueError, KeyError): q = None
    r = T.R.get(d) or {}; k = fnum(r.get('c'))
    if q and k and float(q) != k: T.put(d, {'c': float(q), 'c_tmp': k}); log(f'  {d} 종가 {k:,.0f}(시간외 마지막 값) → 15:30 체결가 {q:,.0f} 로 둠(다음 거래일에 공식 값으로 확정)')


def src_price(k, sd, backfill):
    """일봉: KRX 공식(한국투자 J, 수정주가)을 으뜸으로, 한국투자가 안 주는 옛날은 네이버(수정주가 — 거래량은 2018-05-04 액면분할 전 50배로 맞춤 v, 받은 그대로는 v_raw).
    넥스트레이드 개장(2025-03) 뒤에는 통합(UN)·넥스트레이드(NX) 종가·거래량도 함께(v_un·c_un·v_nx·c_nx). 네이버 일봉은 2026-12 기준 종가·거래량이 KRX 공식과 다름(마지막 체결가 기준으로 보임) — 그래서 KRX 를 으뜸으로 둠"""
    T = Table(os.path.join(sd, 'daily', 'price.csv'), ['date', 'o', 'h', 'l', 'c', 'v', 'val', 'src', 'v_raw', 'c_un', 'v_un', 'val_un', 'c_nx', 'v_nx', 'c_tmp'])
    today = d8(now().date()); have = [d for d in T.dates() if T.R[d].get('src') == 'kis']
    SPLIT = '2018-05-04'
    # 1) 네이버 전체(처음이거나 뒤로 채울 때만) — 한국투자 줄이 있는 날은 건드리지 않음
    if backfill or len(T.R) < 100:
        s = requests.Session(); s.headers.update(UA)
        try:
            r = s.get(f'https://fchart.stock.naver.com/siseJson.nhn?symbol={CODE}&requestType=1&startTime=19800101&endTime={today}&timeframe=day', timeout=40); CALLS['naver'] += 1
            rows = re.findall(r'\[\s*"(\d{8})"\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)', r.text); n = 0
            for d, o, h, l, c, v in rows:
                dd = iso(d)
                if d == today or T.R.get(dd, {}).get('src') == 'kis': continue
                o, h, l, c, v = float(o), float(h), float(l), float(c), float(v)
                if c <= 0 or h <= 0: continue
                T.put(dd, {'o': o or c, 'h': h, 'l': l, 'c': c, 'v': v * (50 if dd < SPLIT else 1), 'v_raw': v, 'src': 'naver'}); n += 1
            log(f'  일봉(네이버, 한국투자 없는 날만): {n}줄 · 처음 {rows[0][0] if rows else None}')
        except Exception as e: log('  일봉(네이버) 실패', type(e).__name__, str(e)[:80])
    if not k: T.save(); return {'rows': len(T.R)}
    # 2) 한국투자 KRX(J) — 뒤로 채우기는 주는 데까지(최대 400번 = 약 160년치), 평소는 최근 2쪽
    hi = now().date() - (timedelta(days=1) if now().hour < 16 else timedelta(days=0))
    lo = '19800101' if backfill or not have else d8(p8(have[-1].replace('-', '')) - timedelta(days=15))
    out, calls = kis_daily_pages(k, 'J', hi, lo, 400 if backfill else 2)
    for d, v in out.items(): T.put(iso(d), {**v, 'src': 'kis'}); T.R[iso(d)]['c_tmp'] = ''
    if out: newest_close(T, sd, iso(max(out)))
    log(f'  일봉(한국투자 KRX): 호출 {calls} · 받은 날 {len(out)} · 가장 이른 {min(out) if out else None}')
    # 3) 통합·넥스트레이드(2025-03 개장 뒤)
    for mkt, pre in (('UN', 'un'), ('NX', 'nx')):
        lo2 = '20250301' if backfill or not [d for d in T.dates() if T.R[d].get('v_' + pre)] else d8(p8(have[-1].replace('-', '')) - timedelta(days=15)) if have else '20250301'
        out2, c2 = kis_daily_pages(k, mkt, hi, lo2, 12 if backfill else 2)
        for d, v in out2.items():
            vals = {'c_' + pre: v['c'], 'v_' + pre: v['v']}
            if pre == 'un': vals['val_un'] = v['val']
            T.put(iso(d), vals)
        log(f'  일봉({mkt}): 호출 {c2} · 받은 날 {len(out2)}')
    T.save()
    return {'rows': len(T.R), 'kis_oldest': min(out) if out else None}


def src_frgn(sd, backfill):
    """외국인 보유율·외국인/기관/개인 순매수 수량(네이버 증권 모바일 API trend — bizdate 로 앞날짜로 넘김). 종가·거래량은 네이버 기준(KRX 공식과 다를 수 있어 참고용)"""
    T = Table(os.path.join(sd, 'daily', 'frgn_hold.csv'), ['date', 'hold_rate', 'frg_net', 'ins_net', 'ind_net', 'close_nv', 'vol_nv'])
    s = requests.Session(); s.headers.update({'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1', 'Referer': 'https://m.stock.naver.com/', 'Accept': 'application/json'})
    have = T.dates(); pages = 110 if backfill or not have else 2; biz = ''; n = 0; first = None; stop_at = None if backfill or not have else have[-1]
    if backfill and have: biz = d8(p8(have[0].replace('-', '')) - timedelta(days=1))          # 뒤로 채우기 두 번째부터는 가장 이른 날 앞으로
    for _ in range(pages):
        if over(): break
        try:
            r = s.get(f'https://m.stock.naver.com/api/stock/{CODE}/trend?pageSize=60' + (f'&bizdate={biz}' if biz else ''), timeout=20); CALLS['naver'] += 1
            js = r.json(); rows = js if isinstance(js, list) else (js.get('result') or js.get('data') or [])
        except Exception as e: log('  외국인 보유 API 실패', type(e).__name__); break
        if not rows: break
        for x in rows:
            d = str(x.get('bizdate') or '')[:8]
            if len(d) != 8: continue
            rate = str(x.get('foreignerHoldRatio') or '').replace('%', '')
            T.put(iso(d), {'hold_rate': fnum(rate), 'frg_net': fnum(x.get('foreignerPureBuyQuant')), 'ins_net': fnum(x.get('organPureBuyQuant')), 'ind_net': fnum(x.get('individualPureBuyQuant')),
                           'close_nv': fnum(x.get('closePrice')), 'vol_nv': fnum(x.get('accumulatedTradingVolume'))}); n += 1
        f0 = min(str(x.get('bizdate') or '99999999')[:8] for x in rows)
        if f0 == first or (stop_at and iso(f0) <= stop_at): break
        first = f0; biz = d8(p8(f0) - timedelta(days=1)); time.sleep(0.25)
    T.save(); log(f'  외국인 보유율(네이버 모바일 API): {n}줄 · 가장 이른 {first}')
    return {'rows': n, 'oldest': first}


def src_k200(sd):
    """vp-data 가지의 코스피200 선물 일별(근월물 주간·야간·투자자별)을 그대로 가져옴(로그인·키 없음)"""
    s = requests.Session(); s.headers.update(UA); out = {}
    for fn, dst in (('daily/fut.csv', 'k200_fut.csv'), ('daily/futn.csv', 'k200_futn.csv'), ('daily/inv_fut.csv', 'k200_inv.csv'), ('daily/kospi.csv', 'kospi.csv'), ('daily/inv_kospi.csv', 'kospi_inv.csv')):
        try:
            r = ghread.again(s.get(f'https://raw.githubusercontent.com/{REPO}/vp-data/{fn}', timeout=60), 'vp-data', fn); CALLS['raw'] += 1
            if r.status_code != 200 or not r.text.startswith('date'): log('  vp-data', fn, '못 받음', r.status_code); continue
            p = os.path.join(sd, 'daily', dst); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w', encoding='utf-8').write(r.text); out[dst] = r.text.count('\n')
        except Exception as e: log('  vp-data', fn, type(e).__name__)
    log('  코스피200 선물·코스피(vp-data):', out)
    return out


def src_stkfut(sd, backfill, state):
    """KRX 공개 API 주식선물(유가) 일별매매정보 — 하루 한 번(어제) + 뒤로 채우기 예산. 삼성전자(우선주 제외) 전 월물"""
    key = os.environ.get('KRX_API_KEY', '')
    if not key: NOTES.append('주식선물 일별: KRX_API_KEY 없음 — 확인 불가'); log('  주식선물: KRX 키 없음'); return {}
    T = Table(os.path.join(sd, 'daily', 'stkfut.csv'), ['date', 'code', 'name', 'o', 'h', 'l', 'c', 'settle', 'chg', 'spot', 'v', 'val', 'oi', 'src'], key=('date', 'code'))
    s = requests.Session(); s.headers.update({'AUTH_KEY': key, 'User-Agent': 'Mozilla/5.0'})
    have_days = sorted({k[0] for k in T.R})
    want = []; d = now().date() - timedelta(days=1)
    for _ in range(10):                                           # 최근 10일 가운데 없는 거래일
        if d.weekday() < 5 and d.isoformat() not in have_days: want.append(d)
        d -= timedelta(days=1)
    cur = state.get('sf_cursor')
    back = []
    if backfill or cur:
        d = p8(cur) if cur else (now().date() - timedelta(days=11))
        while len(back) < (40 if backfill else 12):
            if d.weekday() < 5 and d.isoformat() not in have_days: back.append(d)
            d -= timedelta(days=1)
            if d < date(2016, 1, 1): break
    calls = 0; rows_n = 0; keys_seen = None; last_ok = None; last_msg = ''
    for d in want + back:
        if over(): break
        try:
            r = s.get('https://data-dbg.krx.co.kr/svc/apis/drv/eqsfu_stk_bydd_trd', params={'basDd': d8(d)}, timeout=60); calls += 1; CALLS['krx'] += 1
            js = r.json() if r.status_code == 200 else {}
            if r.status_code != 200: last_msg = f'HTTP {r.status_code} ' + r.text[:80].replace('\n', ' ')
        except Exception as e: log('  주식선물', d, type(e).__name__); js = {}; last_msg = type(e).__name__
        rows = js.get('OutBlock_1') or []
        if not rows and calls <= 2: log(f'  주식선물 {d} 응답: HTTP {getattr(r, "status_code", None)} · {str(js)[:160] if js else getattr(r, "text", "")[:160]}')
        if not rows and 'Unauthorized' in last_msg: log('  주식선물: KRX 공개 API 이용 승인 없음(401) — 한국투자로 대신 받음'); break
        if rows and keys_seen is None: keys_seen = list(rows[0].keys()); log('  주식선물 칸:', keys_seen[:20], '· 첫 줄', {k_: rows[0][k_] for k_ in keys_seen[:8]})
        if rows and calls <= 1: log('  주식선물 이름 보기:', sorted({str(x.get('ISU_NM') or x.get('PROD_NM') or '')[:12] for x in rows})[:30])
        for x in rows:
            nm = str(x.get('ISU_NM') or x.get('PROD_NM') or '')
            if NAME not in nm or '우' in nm.replace(NAME, ''): continue
            cd = x.get('ISU_CD') or x.get('ISU_SRT_CD') or ''
            T.put((d.isoformat(), cd), {'name': nm, 'o': fnum(x.get('TDD_OPNPRC')), 'h': fnum(x.get('TDD_HGPRC')), 'l': fnum(x.get('TDD_LWPRC')), 'c': fnum(x.get('TDD_CLSPRC')), 'settle': fnum(x.get('SETL_PRC')),
                                        'chg': fnum(x.get('CMPPREVDD_PRC')), 'spot': fnum(x.get('SPOT_PRC')), 'v': fnum(x.get('ACC_TRDVOL')), 'val': fnum(x.get('ACC_TRDVAL')), 'oi': fnum(x.get('ACC_OPNINT_QTY')), 'src': 'krx'}); rows_n += 1
        if rows: last_ok = d
        time.sleep(0.6)
    if back: state['sf_cursor'] = d8(back[-1] - timedelta(days=1))
    T.save(); log(f'  주식선물(KRX 공개 API): 호출 {calls} · 삼성전자 줄 {rows_n} · 뒤로 채우기 커서 {state.get("sf_cursor")}')
    if calls and rows_n == 0: NOTES.append('주식선물 일별(KRX 공개 API): 삼성전자 줄 없음 — 마지막 응답 ' + (last_msg or '없음') + ' (data.krx.co.kr 공개 API 에서 주식선물(유가) 일별매매정보 이용신청 필요)')
    return {'calls': calls, 'rows': rows_n}


def stkf_codes(back_months, fwd_months):
    """삼성전자 주식선물 월물 코드(A11 + 연도 끝자리 + 월) — 다달이 만기(둘째 목요일)"""
    y, m = now().year, now().month; out = []
    for k in range(-back_months, fwd_months + 1):
        yy, mm = y + (m - 1 + k) // 12, (m - 1 + k) % 12 + 1
        out.append((f'A11{yy % 10}{mm:02d}', f'{yy}-{mm:02d}'))
    return out


def src_stkfut_kis(k, sd, backfill, state):
    """주식선물 일별 — 한국투자 선물옵션 기간별시세(FHKIF03020100)로 월물마다 받음(KRX 공개 API 승인 전·보완용). 정산가·현물은 한국투자가 안 줘 비움(현물은 화면이 KRX 종가로 채움)"""
    T = Table(os.path.join(sd, 'daily', 'stkfut.csv'), ['date', 'code', 'name', 'o', 'h', 'l', 'c', 'settle', 'chg', 'spot', 'v', 'val', 'oi', 'src'], key=('date', 'code'))
    mk = state.get('sf_kis_mkt'); calls = 0; got = 0; dead = set(state.get('sf_kis_dead') or [])
    codes = stkf_codes(14 if backfill else 1, 8)
    for code, ym in codes:
        if over(): break
        if code in dead and not backfill: continue
        end = now().date(); n_code = 0
        for _ in range(4 if backfill else 1):
            st = end - timedelta(days=150); rows = []
            for mkt in ([mk] if mk else ['JF', 'F', 'J']):
                r = k.get('/uapi/domestic-futureoption/v1/quotations/inquire-daily-fuopchartprice', 'FHKIF03020100', {'FID_COND_MRKT_DIV_CODE': mkt, 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': d8(st), 'FID_INPUT_DATE_2': d8(end), 'FID_PERIOD_DIV_CODE': 'D'}, tries=2); calls += 1; CALLS['kis'] += 1
                rows = [x for x in (r.get('output2') or []) if isinstance(x, dict) and x.get('stck_bsop_date') and fnum(x.get('futs_prpr'))]
                if rows:
                    if not mk: mk = mkt; state['sf_kis_mkt'] = mkt; log(f'  주식선물(한국투자) 시장 구분 {mkt} · 칸:', list(rows[0].keys())[:24])
                    break
                if calls <= 3: log(f'  주식선물(한국투자) {code} {mkt}: rt_cd {r.get("rt_cd")} · {str(r.get("msg1") or "")[:60]}')
            if not rows: break
            for x in rows:
                dd = iso(x['stck_bsop_date']); key = (dd, code)
                if key in T.R and T.R[key].get('src') == 'krx': continue
                if dd == now().date().isoformat() and now().hour < 16: continue                      # 장중 부분 값은 넣지 않음
                val = fnum(x.get('acml_tr_pbmn')); oi = fnum(x.get('hts_otst_stpl_qty') or x.get('otst_stpl_qty'))
                v_ = fnum(x.get('acml_vol')); c_ = fnum(x.get('futs_prpr'))
                if val and v_ and c_:                                                               # 거래대금 단위(원·천원·백만원)를 명목 금액(계약 × 가격 × 10주)에 가장 가까운 쪽으로 — 그래도 2배 넘게 다르면 비움
                    nom = v_ * c_ * 10; val = min((val, val * 1000, val * 1e6), key=lambda x: abs(math.log(x / nom)))
                    if not 0.5 <= val / nom <= 2: val = None
                T.put(key, {'name': f'삼성전자 F {ym}', 'o': fnum(x.get('futs_oprc')), 'h': fnum(x.get('futs_hgpr')), 'l': fnum(x.get('futs_lwpr')), 'c': c_, 'chg': fnum(x.get('futs_prdy_vrss')),
                                'v': v_, 'val': val, 'oi': oi, 'src': 'kis'}); got += 1; n_code += 1
            first = min(x['stck_bsop_date'] for x in rows); end = p8(first) - timedelta(days=1)
            if len(rows) < 90: break
        if n_code == 0: dead.add(code)
        else: dead.discard(code)
    state['sf_kis_dead'] = sorted(dead)[-30:]
    T.drop_today(16)
    T.save(); log(f'  주식선물(한국투자 기간별시세): 호출 {calls} · 줄 {got} · 월물 {len(codes)}개(없는 월물 {len(dead)})')
    if calls and got == 0: NOTES.append('주식선물 일별(한국투자): 응답 없음 — 시장 구분 코드 확인 필요')
    return {'calls': calls, 'rows': got}


def src_m1hist(sd, backfill):
    """과거 1분봉(정규장 09:00~15:19) — 매물대 판 자료 가지(vp-data bars/stk/YYYY-MM.csv.gz, PC 분봉 수집기·한국투자에서 온 대형주 1분봉)에서 005930 만 골라 달별 파일로.
    틱 기록(2026-12-14~)이 없는 날의 분봉 그래프용. 뒤로 채울 때는 모든 달, 평소에는 이번 달·지난 달만"""
    s_ = requests.Session(); s_.headers.update(UA); out_dir = os.path.join(sd, 'm1'); os.makedirs(out_dir, exist_ok=True)
    try:
        tree = s_.get(f'https://api.github.com/repos/{REPO}/git/trees/vp-data?recursive=1', timeout=60, headers={'Accept': 'application/vnd.github+json', **({'Authorization': 'Bearer ' + os.environ['GH_TOKEN']} if os.environ.get('GH_TOKEN') else {})}).json()
        months = sorted(x['path'].split('/')[-1][:-7] for x in tree.get('tree') or [] if x['path'].startswith('bars/stk/') and x['path'].endswith('.csv.gz'))
    except Exception as e: log('  과거 1분봉: vp-data 목록 못 읽음', type(e).__name__); return {}
    if not backfill: months = months[-2:]
    idx_p = os.path.join(out_dir, 'index.json')
    try: idx = json.load(open(idx_p, encoding='utf-8'))
    except Exception: idx = {'months': {}, 'dates': []}
    n_days = 0
    for ym in months:
        if over(): break
        try:
            r = ghread.again(s_.get(f'https://raw.githubusercontent.com/{REPO}/vp-data/bars/stk/{ym}.csv.gz', timeout=120), 'vp-data', f'bars/stk/{ym}.csv.gz'); CALLS['raw'] += 1
            if r.status_code != 200: continue
            days = defaultdict(list)
            for row in csv.DictReader(io.StringIO(gzip.decompress(r.content).decode('utf-8'))):
                if row.get('code') != CODE: continue
                t = row['time']; m = int(t[:2]) * 60 + int(t[2:4])
                days[row['date']].append([m, fnum(row['o']), fnum(row['h']), fnum(row['l']), fnum(row['c']), fnum(row['v'])])
            if not days: continue
            obj = {'code': CODE, 'month': ym, 'src': 'vp-data bars/stk(PC 분봉 수집기·한국투자 1분봉, 09:00~15:19 정규장)', 'cols': ['m', 'o', 'h', 'l', 'c', 'v'], 'days': {d: sorted(v) for d, v in days.items()}}
            with gzip.open(os.path.join(out_dir, f'{ym}.json.gz'), 'wt', encoding='utf-8', compresslevel=9) as f: json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
            idx['months'][ym] = {'days': len(days), 'first': min(days), 'last': max(days)}; n_days += len(days)
        except Exception as e: log('  과거 1분봉', ym, type(e).__name__, str(e)[:60])
    dates = set(idx.get('dates') or [])
    for ym in months:
        p_ = os.path.join(out_dir, f'{ym}.json.gz')
        if os.path.exists(p_):
            try: dates.update(json.load(gzip.open(p_, 'rt', encoding='utf-8'))['days'].keys())
            except Exception: pass
    idx['dates'] = sorted(dates); idx['updated'] = now().strftime('%Y-%m-%d %H:%M:%S')
    json.dump(idx, open(idx_p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    log(f'  과거 1분봉(vp-data): {len(months)}달 · {n_days}일 → m1/ · 전체 {len(idx["dates"])}일')
    return {'months': len(months), 'days': n_days}


def src_dart(sd, backfill):
    key = os.environ.get('DART_API_KEY', '')
    if not key: NOTES.append('DART 공시: DART_API_KEY 없음 — 확인 불가'); log('  DART: 키 없음'); return {}
    T = Table(os.path.join(sd, 'daily', 'dart.csv'), ['date', 'rcept_no', 'report_nm', 'flr_nm', 'rm', 'url'], key=('date', 'rcept_no'))
    s = requests.Session(); have = sorted({k[0] for k in T.R})
    bgn = '20150101' if backfill or not have else d8(p8(have[-1].replace('-', '')) - timedelta(days=7))
    end = d8(now().date()); n = 0; page = 1; calls = 0
    while page <= 60 and not over():
        try:
            r = s.get('https://opendart.fss.or.kr/api/list.json', params={'crtfc_key': key, 'corp_code': DART_CORP, 'bgn_de': bgn, 'end_de': end, 'page_no': page, 'page_count': 100}, timeout=40); calls += 1; CALLS['dart'] += 1
            js = r.json()
        except Exception as e: log('  DART 실패', type(e).__name__); break
        if js.get('status') != '000': log('  DART 응답', js.get('status'), js.get('message')); break
        for x in js.get('list') or []:
            T.put((iso(x.get('rcept_dt', '')), x.get('rcept_no', '')), {'report_nm': x.get('report_nm'), 'flr_nm': x.get('flr_nm'), 'rm': x.get('rm'), 'url': 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=' + str(x.get('rcept_no', ''))}); n += 1
        if page >= int(js.get('total_page') or 1): break
        page += 1; time.sleep(0.3)
    T.save(); log(f'  DART 공시: 호출 {calls} · {n}건')
    return {'calls': calls, 'rows': n}


def src_fin(k, sd, backfill=False):
    """분기 실적 — OpenDART 단일회사 주요계정(fnlttSinglAcnt, 연결 CFS 우선): 매출액·영업이익·당기순이익·자산·부채·자본(당기 3개월 thstrm_amount · 누적 thstrm_add_amount).
    보고서 11013 1분기 · 11012 반기 · 11014 3분기 · 11011 사업보고서(4분기 = 연간 − 3분기 누적은 화면이 계산). 키 없으면 확인 불가"""
    key = os.environ.get('DART_API_KEY', '')
    T = Table(os.path.join(sd, 'daily', 'fin_q.csv'), ['date', 'year', 'reprt', 'fs', 'rcept_no'], key=('date', 'fs'))
    if not key: NOTES.append('실적: DART_API_KEY 없음 — 확인 불가'); log('  실적: DART 키 없음'); T.save(); return {}
    s_ = requests.Session(); calls = 0; n = 0; y0 = now().year
    years = range(2015, y0 + 1) if backfill or not T.R else range(y0 - 1, y0 + 1)
    RP = {'11013': 'Q1', '11012': 'Q2', '11014': 'Q3', '11011': 'Q4'}
    ACC = {'매출액': 'sales', '영업이익': 'op', '당기순이익': 'ni', '법인세차감전 순이익': 'pretax', '자산총계': 'assets', '부채총계': 'liab', '자본총계': 'equity', '유동자산': 'cur_assets', '유동부채': 'cur_liab', '이익잉여금': 'retained', '자본금': 'capital'}
    for y in years:
        for rc, q in RP.items():
            if over(): break
            key2 = (f'{y}-{q}', 'CFS')
            if not backfill and key2 in T.R and T.R[key2].get('sales') and y < y0 - 1: continue
            try:
                r = s_.get('https://opendart.fss.or.kr/api/fnlttSinglAcnt.json', params={'crtfc_key': key, 'corp_code': DART_CORP, 'bsns_year': y, 'reprt_code': rc}, timeout=40); calls += 1; CALLS['dart'] += 1
                js = r.json()
            except Exception as e: log('  실적 DART 실패', y, rc, type(e).__name__); continue
            if js.get('status') != '000':
                if js.get('status') != '013': log('  실적 DART 응답', y, rc, js.get('status'), js.get('message'))
                continue
            for x in js.get('list') or []:
                nm = str(x.get('account_nm') or '').replace(' ', '').strip(); fs = x.get('fs_div') or ''
                nm = next((k_ for k_ in ACC if nm == k_.replace(' ', '') or nm.startswith(k_.replace(' ', ''))), None)       # '당기순이익(손실)' 같은 꼴도
                if nm is None or fs not in ('CFS', 'OFS'): continue
                v = fnum(x.get('thstrm_amount')); va = fnum(x.get('thstrm_add_amount'))
                T.put((f'{y}-{q}', fs), {'year': y, 'reprt': rc, 'rcept_no': x.get('rcept_no'), ACC[nm]: v, ACC[nm] + '_cum': va if va is not None else v, 'unit': x.get('currency') or 'KRW'}); n += 1
            time.sleep(0.2)
    T.save(); log(f'  실적(DART 주요계정): 호출 {calls} · {n}칸')
    return {'calls': calls, 'rows': n}


def src_news(sd, backfill):
    """종목 뉴스 머리기사(네이버 증권 모바일 API) — 제목·시각·언론사·주소. 뒤로는 최대 60쪽(약 1,200건)까지만 줌"""
    T = Table(os.path.join(sd, 'daily', 'news.csv'), ['date', 'url', 'time', 'title', 'src', 'nid'], key=('date', 'url'))
    s = requests.Session(); s.headers.update({'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1', 'Referer': 'https://m.stock.naver.com/', 'Accept': 'application/json'})
    pages = 60 if backfill else 3; n = 0; dup = 0
    for page in range(1, pages + 1):
        if over(): break
        try:
            r = s.get(f'https://m.stock.naver.com/api/news/stock/{CODE}?pageSize=20&page={page}', timeout=20); CALLS['naver'] += 1; js = r.json()
        except Exception as e: log('  뉴스 API 실패', page, type(e).__name__); break
        got = 0
        for cl in (js if isinstance(js, list) else []):
            for x in (cl.get('items') or []):
                dt = str(x.get('datetime') or '')
                if len(dt) < 12: continue
                url = x.get('mobileNewsUrl') or f"https://n.news.naver.com/mnews/article/{x.get('officeId')}/{x.get('articleId')}"
                key = (f'{dt[:4]}-{dt[4:6]}-{dt[6:8]}', url)
                if key in T.R: dup += 1
                T.put(key, {'time': f'{dt[8:10]}:{dt[10:12]}', 'title': htmlmod.unescape(str(x.get('titleFull') or x.get('title') or '')).strip(), 'src': x.get('officeName'), 'nid': x.get('id')}); got += 1; n += 1
        if got == 0 or (not backfill and dup > 30): break
        time.sleep(0.3)
    T.save(); log(f'  뉴스(네이버 모바일 API): {n}건(이미 있던 것 {dup})')
    return {'rows': n}


# ───────────────────────── 화면용 묶음 ─────────────────────────
def load_csv(path):
    if not os.path.exists(path): return []
    with open(path, encoding='utf-8', newline='') as f: return list(csv.DictReader(f))


def col(rows, name, f=float):
    out = []
    for r in rows:
        v = r.get(name, '')
        try: out.append(f(v) if v not in ('', None) else None)
        except ValueError: out.append(None)
    return out


def ints(xs): return [int(x) if isinstance(x, float) and x.is_integer() else x for x in xs]


# 한국투자 수정주가가 1995-03-11 하루에 +20.5% 뛰는 끊김(2026-12-24 확인: 그날 권리락을 두 번 반영한 것으로 보임. 네이버 일봉은 +2.5%, 당시 상·하한은 그보다 훨씬 좁음)
# → 그 앞날의 가격에 1.17523(= 1595/1324 ÷ 1309/1277)을 곱하고 거래량은 나눠 잇는다. 원본 CSV(price.csv)는 받은 그대로 두고 화면용 묶음에서만 고친다.
PX_ADJ = [('1995-03-11', 1.17523)]


def px_adjusted(px):
    out = []
    for r in px:
        f = 1.0
        for d0, k in PX_ADJ:
            if r['date'] < d0 and r.get('src') == 'kis': f *= k
        if f != 1.0:
            r = dict(r)
            for c in 'ohlc':
                if r.get(c): r[c] = str(round(float(r[c]) * f, 1))
            if r.get('v'): r['v'] = str(round(float(r['v']) / f))
        out.append(r)
    return out


# 액면분할(2018-05-04 재상장, 1주 → 50주) 앞의 수량은 출처들이 옛 주식 수 그대로 준다(가격·일봉 거래량만 고쳐져 옴) — 화면용 묶음에서 50을 곱해 잇는다(2026-12-24 화면 검증에서 찾음).
# 신용은 2018-05-02 부터 새 주식 수로 바뀌고, 바뀌는 며칠은 옛·새 주식 수가 섞인 값이라 비운다(확인 불가). 원본 CSV 는 받은 그대로 둔다.
SPLIT_QTY = {'short': ('2018-05-04', ('s_qty', 'total_vol', 'bal_qty', 'list_shrs', 'k_qty')), 'loan': ('2018-05-04', ('l_new', 'l_rdmp', 'l_bal')),
             'credit': ('2018-05-02', ('c_bal', 'c_new', 'c_rdmp', 'st_bal')), 'prog': ('2018-05-04', ('p_net',)), 'frgn_hold': ('2018-05-04', ('frg_net', 'ins_net', 'ind_net', 'vol_nv'))}
SPLIT_BLANK = {'short': {'2018-05-03': ('bal_qty', 'bal_amt', 'bal_ratio')}, 'frgn_hold': {'2018-05-03': ('hold_rate',)},
               'credit': {d: ('c_bal', 'c_rate', 'c_amt', 'c_new', 'c_rdmp') for d in ('2018-04-26', '2018-04-27', '2018-04-30')}}


def split_adjusted(nm, rows):
    if nm not in SPLIT_QTY: return rows
    d0, cols = SPLIT_QTY[nm]; blank = SPLIT_BLANK.get(nm, {}); out = []
    for r in rows:
        if r['date'] < d0 or r['date'] in blank:
            r = dict(r)
            if r['date'] < d0:
                for c in cols:
                    v = fnum(r.get(c))
                    if v is not None: r[c] = cell(v * 50)
                if nm == 'frgn_hold' and fnum(r.get('close_nv')): r['close_nv'] = cell(fnum(r['close_nv']) / 50)
            for c in blank.get(r['date'], ()): r[c] = ''
        out.append(r)
    return out


def build_bundle(sd, docs):
    D = os.path.join(sd, 'daily'); b = {'code': CODE, 'name': NAME, 'built': now().strftime('%Y-%m-%d %H:%M:%S'), 'src': {}}
    px = px_adjusted(load_csv(os.path.join(D, 'price.csv'))); b['px_adj'] = PX_ADJ
    b['px'] = {'d': [r['date'] for r in px], 'o': ints(col(px, 'o')), 'h': ints(col(px, 'h')), 'l': ints(col(px, 'l')), 'c': ints(col(px, 'c')), 'v': ints(col(px, 'v')), 'val': ints(col(px, 'val')),
               'v_un': ints(col(px, 'v_un')), 'v_nx': ints(col(px, 'v_nx')), 'c_un': ints(col(px, 'c_un')), 'c_nx': ints(col(px, 'c_nx')), 'src': [r.get('src') for r in px]}
    inv = load_csv(os.path.join(D, 'inv12.csv'))
    if inv:
        # 한국투자는 2005-10 앞날도 줄을 주지만 투자자 칸이 모두 0(그리고 날짜가 하루씩 밀려 있음) — 0 은 '자료 없음'이므로 화면 묶음에서는 뺀다(2026-12-24 확인)
        nk = [k for k in inv[0].keys() if k.startswith('n_')]; inv = [r for r in inv if any(fnum(r.get(k)) for k in nk)]
    if inv:
        keys = [k for k in inv[0].keys() if k != 'date']
        b['inv'] = {'d': [r['date'] for r in inv], **{k: ints(col(inv, k)) for k in keys}}
    iq = load_csv(os.path.join(D, 'invq.csv'))
    if iq: b['invq'] = {'d': [r['date'] for r in iq], **{k: ints(col(iq, k)) for k in iq[0].keys() if k != 'date'}}       # 하루 확정 수량 — 장중 가집계 끝 구간(14:30~15:30)을 잇는 데 씀
    mk = load_csv(os.path.join(D, 'mkt.csv'))
    if mk: b['mkt'] = {'d': [r['date'] for r in mk], **{k: ints(col(mk, k)) for k in mk[0].keys() if k != 'date'}}           # 투자자별·프로그램 하루 순매수(통합·넥스트레이드 기준)
    try: b['kf'] = json.load(open(os.path.join(sd, 'kflow.json'), encoding='utf-8'))                                         # 시간대별 투자자 추정의 몫·시험 결과(samsung/flow.py)
    except (OSError, ValueError): pass
    for nm in ('short', 'loan', 'credit', 'prog', 'frgn_hold'):
        rows = split_adjusted(nm, load_csv(os.path.join(D, f'{nm}.csv')))
        if rows:
            keys = [k for k in rows[0].keys() if k not in ('date', 'src')]; b[nm] = {'d': [r['date'] for r in rows], **{k: ints(col(rows, k)) for k in keys}}
            if nm == 'short': b[nm]['src'] = [r.get('src') or '' for r in rows]
    sf = load_csv(os.path.join(D, 'stkfut.csv'))
    if sf:
        b['sf'] = {'cols': list(sf[0].keys()), 'rows': [[r.get(c, '') for c in sf[0].keys()] for r in sf]}
        # 근월물이 있는 첫 날 — 한국투자는 만기가 지난 월물을 주지 않아, 그 앞은 거의 거래되지 않은 먼 월물만 있다(베이시스·거래량으로 쓸 수 없음)
        b['sf_front'] = min((r['date'] for r in sf if (fnum(r.get('v')) or 0) >= 10000), default=None)
    for nm, fn in (('k200', 'k200_fut.csv'), ('k200n', 'k200_futn.csv'), ('k200inv', 'k200_inv.csv'), ('kospi', 'kospi.csv'), ('kospiinv', 'kospi_inv.csv')):
        rows = load_csv(os.path.join(D, fn))
        if rows:
            keys = [k for k in rows[0].keys() if k != 'date']
            b[nm] = {'d': [r['date'] for r in rows], **{k: (ints(col(rows, k)) if k != 'cm' else [r.get(k) for r in rows]) for k in keys}}
    # 코스피200 야간선물 종가 — vp-data 의 야간 일별은 2020-04(옛 유렉스 연계 야간장)에서 끝나므로, 새 야간장은 미국 선물옵션 판이 모으는 시간별 자료(fo/data/night_hourly.csv)의 마지막 값(06시 앞 체결)을 쓴다
    nh = [r for r in load_csv(os.path.join(ROOT, 'fo', 'data', 'night_hourly.csv')) if (fnum(r.get('n_bars')) or 0) >= 300 and fnum(r.get('last_px'))]
    if nh: b['k200nh'] = {'d': [r['date'] for r in nh], 'cm': ['20' + str(now().year)[2] + r['code'][3] + r['code'][4:6] for r in nh], 'day': col(nh, 'day_close'), 'c': col(nh, 'last_px'), 'pct': col(nh, 'last_pct'), 'n': ints(col(nh, 'n_bars')), 't': ints(col(nh, 'last_t'))}
    dart = load_csv(os.path.join(D, 'dart.csv'))
    if dart: b['dart'] = [[r['date'], r.get('report_nm'), r.get('flr_nm'), r.get('rm'), r.get('url')] for r in sorted(dart, key=lambda r: (r['date'], r.get('rcept_no', '')), reverse=True)]
    fin = load_csv(os.path.join(D, 'fin_q.csv'))
    if fin: b['fin'] = {'cols': list(fin[0].keys()), 'rows': [[r.get(c, '') for c in fin[0].keys()] for r in fin]}
    news = load_csv(os.path.join(D, 'news.csv'))
    if news: b['news'] = [[r['date'], r.get('time'), r.get('title'), r.get('src'), r.get('url')] for r in sorted(news, key=lambda r: (r['date'], r.get('time', '')), reverse=True)[:3000]]
    try:
        days = json.load(open(os.path.join(sd, 'days.json'), encoding='utf-8')); b['days'] = days.get('days') or []
    except Exception: b['days'] = []
    b['notes'] = NOTES
    p = os.path.join(sd, 'daily.json.gz'); os.makedirs(sd, exist_ok=True)
    with gzip.open(p, 'wt', encoding='utf-8', compresslevel=9) as f: json.dump(b, f, ensure_ascii=False, separators=(',', ':'))
    log(f'  daily.json.gz {os.path.getsize(p) / 1024:.0f}KB · 일봉 {len(px)} · 투자자 {len(inv)} · 공매도 {len(b.get("short", {}).get("d", []))} · 주식선물 {len(sf)} · 공시 {len(dart)} · 뉴스 {len(news)}')
    # 작은 요약(docs)
    last = px[-1] if px else {}
    summ = {'code': CODE, 'name': NAME, 'built': b['built'], 'last_date': last.get('date'), 'close': fnum(last.get('c')), 'vol': fnum(last.get('v')),
            'rows': {'px': len(px), 'inv12': len(inv), 'short': len(b.get('short', {}).get('d', [])), 'loan': len(b.get('loan', {}).get('d', [])), 'credit': len(b.get('credit', {}).get('d', [])),
                     'prog': len(b.get('prog', {}).get('d', [])), 'frgn_hold': len(b.get('frgn_hold', {}).get('d', [])), 'stkfut': len(sf), 'dart': len(dart), 'news': len(news), 'days': len(b['days'])},
            'first': {'px': px[0]['date'] if px else None, 'inv12': inv[0]['date'] if inv else None, 'short': (b.get('short') or {}).get('d', [None])[0]},
            'notes': NOTES, 'calls': dict(CALLS), 'bundle': f'https://raw.githubusercontent.com/{REPO}/samsung-data/daily.json.gz'}
    if docs:
        os.makedirs(docs, exist_ok=True)
        json.dump(summ, open(os.path.join(docs, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    return summ


def keep_notes(only, docs):
    """일부만 돌린 실행(only=)은 이번에 돌리지 않은 출처의 메모를 앞 실행에서 이어받는다 — 안 그러면 밤 수집 때까지 화면에서 메모가 사라진다(2026-12-30)"""
    try: old = json.load(open(os.path.join(docs or '', 'summary.json'), encoding='utf-8')).get('notes') or []
    except (OSError, ValueError): return
    own = {'주식선물 일별(KRX': 'sf', '주식선물 일별: KRX': 'sf', '주식선물 일별(한국투자': 'sfk', 'DART 공시': 'dart', '실적:': 'fin'}
    NOTES.extend(n for n in old if next((s for h, s in own.items() if n.startswith(h)), n.split(' ')[0]) not in only and not n.startswith(('예산 끝', '한국투자 키')))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sd', required=True); ap.add_argument('--docs', default=None); ap.add_argument('--backfill', action='store_true')
    ap.add_argument('--only', default=''); ap.add_argument('--budget-min', type=float, default=20); ap.add_argument('--short-history', default=None)
    A = ap.parse_args(); BUDGET[0] = A.budget_min * 60
    only = set(x for x in A.only.split(',') if x); want = lambda s: not only or s in only
    os.makedirs(os.path.join(A.sd, 'daily'), exist_ok=True)
    sp = os.path.join(A.sd, 'state.json')
    try: state = json.load(open(sp, encoding='utf-8'))
    except Exception: state = {}
    k = kis_client()
    if not k: log('한국투자 키 없음 — 한국투자 출처는 건너뜀'); NOTES.append('한국투자 키 없음 — 투자자·공매도·대차·신용·프로그램·실적 건너뜀')
    if only: keep_notes(only, A.docs)
    from samsung import flow
    res = {}
    steps = [('px', lambda: src_price(k, A.sd, A.backfill)),
             ('inv12', lambda: src_inv12(k, A.sd, A.backfill) if k else None),
             ('invq', lambda: src_invq(k, A.sd) if k else None),
             ('short', lambda: src_short(k, A.sd, A.backfill, A.short_history)),
             ('loan', lambda: src_simple(k, A.sd, 'loan', A.backfill, 'loan', '20100101') if k else None),
             ('credit', lambda: src_simple(k, A.sd, 'credit', A.backfill, 'credit', '20100101') if k else None),
             ('prog', lambda: src_simple(k, A.sd, 'prog', A.backfill, 'prog', '20100101') if k else None),
             ('frgn', lambda: src_frgn(A.sd, A.backfill)),
             ('k200', lambda: src_k200(A.sd)),
             ('m1', lambda: src_m1hist(A.sd, A.backfill)),
             ('gap', lambda: src_gap(k, A.sd) if k else None),
             ('volcmp', lambda: src_volcmp(k, A.sd) if k else None),
             ('mkt', lambda: src_mkt(k, A.sd, A.backfill) if k else None),
             ('kflow', lambda: flow.run(A.sd, log)),
             ('sf', lambda: src_stkfut(A.sd, A.backfill, state)),
             ('sfk', lambda: src_stkfut_kis(k, A.sd, A.backfill, state) if k else None),
             ('dart', lambda: src_dart(A.sd, A.backfill)),
             ('fin', lambda: src_fin(k, A.sd, A.backfill)),
             ('news', lambda: src_news(A.sd, A.backfill))]
    if 'basis' in only and k:                                    # 손으로 돌릴 때만(가집계 기준 시험)
        from samsung import basis
        steps.append(('basis', lambda: basis.run(k, A.sd, log)))
    for name, fn in steps:
        if not want(name): continue
        if over(): log(f'예산 끝 — {name} 부터 건너뜀'); NOTES.append(f'예산 끝 — {name} 건너뜀(다음 실행이 이어 받음)'); break
        log(f'[{name}]')
        try: res[name] = fn()
        except Exception as e:
            import traceback; traceback.print_exc(); log(f'  {name} 실패 {type(e).__name__} {str(e)[:100]}'); NOTES.append(f'{name} 실패 {type(e).__name__}')
    state.update({'last_run': now().strftime('%Y-%m-%d %H:%M:%S'), 'last_backfill': now().strftime('%Y-%m-%d') if A.backfill else state.get('last_backfill'), 'res': res})
    json.dump(state, open(sp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    summ = build_bundle(A.sd, A.docs)
    log('끝 —', json.dumps({'rows': summ['rows'], 'first': summ['first'], 'calls': summ['calls'], 'notes': NOTES}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""삼성전자 분석창 — 하루치 실시간 기록 처리(2026-12-24 사용자 요청 "삼성전자 분석창 제작": 틱·분 그래프, 거래량, 투자자별, 선물, 세력, 분·시간대 통합 거래량·
투자자별 거래량·선물 분리(예 14:31~15:31), 틱 전부 보존 — 선택: 분·시간대 투자자별은 창구 추정 + 가집계 차분 + 마감 확정치 보정을 전부 겹쳐 표시, 틱은 월별 parquet 로 Hugging Face).

들어오는 것(릴리스에서 받아 둔 그날 파일, --rel 폴더):
  un_날짜_작업_시.csv.gz   관심 100칸(watch/rt.py UNRec)의 ★ 종목 통합 호가·체결 원문 — 005930 줄만 씀. T(체결)·F/A(호가 전체·변화)
  fx_날짜_작업_시.csv.gz   선물 원문(watch/rt.py FutRec) — 삼성전자 주식선물(A11…, H0ZFCNT0)·코스피200 선물 주간(A01…, H0IFCNT0)·야간(H0MFCNT0)
  inv_날짜_작업.csv.gz     투자자별 조회 원문(samsung/hook.py) — fg 회원사(외국계·창구 상위 5)·pg 프로그램 시간대 표·es 가집계·fn 확정 (2026-12-24 저녁부터)
나가는 것(--sd = samsung-data 가지 사본):
  d/날짜.json.gz   1분봉(08:00~20:00: 시·고·저·종·거래량·매수 체결·매도 체결·거래대금·건수·세력 매수힘·세력 매도힘·세력 건수·입출강도·체결강도·중간값)
                  매물대(값별 거래량·매수·매도·세력 주문 체결) · 큰 체결 100 · 투자자별 스냅샷 · 분 단위 투자자별 안분(추정, 출처 표기) · 선물 1분봉 · 요약
  t/날짜.json.gz   틱 전부(시각·가격·수량·체결구분·누적) — 화면 틱 그래프용
  days.json        처리한 날 목록(요약 한 줄씩)
  --pq 폴더: 날짜별 parquet(ticks·book·fut·inv) → 워크플로가 Hugging Face(HF_TOKEN 있을 때)와 릴리스 samsung-rec-YYYY-MM 에 올림
세력 계산은 관심 100칸 입출강도 판과 같은 코드(watch/rt.py XRBoard ← xray/analyze.py Stock)를 그대로 다시 돌린다(세력 기준은 중계 /xs 의 005930 설정 — 기본 주문 1,000주·10호가).
값은 받은 그대로만 센다. 겹치는 토막(앞 작업·새 작업이 몇 초 같이 돎)은 누적 거래량으로 거른다. 받지 못한 칸은 비운다(추정으로 채우지 않음 — 안분 값은 '추정'으로 따로 표기).
  python samsung/intraday.py --date 2026-12-23 --rel _rel --sd _sd --pq _pq [--th q:1000:10]
"""
import argparse, csv, glob, gzip, io, json, os, sys, time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'xray'))
KST = timezone(timedelta(hours=9)); now = lambda: datetime.now(KST)
CODE = os.environ.get('SAM_CODE', '005930'); SF_PREFIX = 'A' + os.environ.get('SAM_SF_PROD', '11'); KF_PREFIX = 'A01'
GB = {'1': '09:30', '2': '10:00', '3': '11:20', '4': '13:20', '5': '14:30'}
D_FROM, D_TO = 8 * 60, 20 * 60            # 분봉 범위(분)


def log(*a): print(f'[{now():%H:%M:%S}]', *a, flush=True)
def hms(s):
    try: return int(s[:2]) * 3600 + int(s[2:4]) * 60 + int(s[4:6])
    except (TypeError, ValueError, IndexError): return None
def fnum(v):
    try: return None if v in (None, '') else float(v)
    except (TypeError, ValueError): return None
def ival(x): return int(x) if isinstance(x, float) and x.is_integer() else (round(x, 4) if isinstance(x, float) else x)


# ───────────────────────── 읽기 ─────────────────────────
def read_gz_lines(path):
    try:
        with gzip.open(path, 'rt', encoding='utf-8', errors='replace') as f:
            for line in f: yield line.rstrip('\n')
    except (EOFError, OSError) as e: log('  파일 끝이 잘림(읽은 데까지)', os.path.basename(path), type(e).__name__)


def load_un(rel, date, code):
    """→ trades(ms, t, p, q, side, cum, ask1, bid1, cttr, tcls, ocls, mkt, job), books(ms, t, hcls, ta, tb, lv dict) — 작업(토막)별로 읽어 누적 거래량으로 겹침을 거름"""
    paths = sorted(glob.glob(os.path.join(rel, f'un_{date}_*.csv.gz')))
    by_job = defaultdict(list)
    for p in paths:
        job = os.path.basename(p).split('_')[2]; by_job[job].append(p)
    jobs = []
    for job, ps in by_job.items():
        first = None
        for line in read_gz_lines(sorted(ps)[0]):
            f = line.split(',', 3)
            if len(f) > 2 and f[1].isdigit(): first = int(f[1]); break
        jobs.append((first if first is not None else 10 ** 12, job, sorted(ps)))
    trades, books = [], []; seen_cum = set(); last_lv = None; n_lines = 0
    for _, job, ps in sorted(jobs):
        for p in ps:
            for line in read_gz_lines(p):
                f = line.split(',')
                if len(f) < 4 or f[2] != code: continue
                n_lines += 1
                try: ms = int(f[1])
                except ValueError: continue
                if f[0] == 'T' and len(f) >= 11:
                    t = hms(f[3]); px = fnum(f[4]); q = fnum(f[5]); cum = fnum(f[6])
                    if t is None or not px or q is None: continue
                    key = (cum, px, q, f[3])
                    if key in seen_cum: continue
                    seen_cum.add(key)
                    trades.append((ms, t, px, q, f[7], cum, fnum(f[8]), fnum(f[9]), fnum(f[10]), f[11] if len(f) > 11 else '', f[12] if len(f) > 12 else '', f[13] if len(f) > 13 else '', job))
                elif f[0] in ('F', 'A'):
                    g = line.split(',', 8); lv = {}
                    for tok in (g[8].split(';') if len(g) > 8 and g[8] else []):
                        try: k, pp, qq = tok.split(':'); lv[(k[0], int(k[1:]))] = (float(pp), float(qq))
                        except ValueError: continue
                    if f[0] == 'F': cur = {}
                    else:
                        if last_lv is None: continue
                        cur = dict(last_lv)
                    cur.update(lv); last_lv = cur
                    books.append((ms, hms(g[3]), g[4], fnum(g[5]), fnum(g[6]), fnum(g[7]), cur))
    trades.sort(key=lambda x: (x[1], x[5] if x[5] is not None else 0, x[0]))
    log(f'  통합 기록 {len(paths)}파일 · {code} 줄 {n_lines} → 체결 {len(trades)} · 호가 {len(books)}')
    return trades, books, [j for _, j, _ in sorted(jobs)]


def load_fx(rel, date, date2=None):
    """선물 원문 → {코드: {'tr':…, 'rows': [(ms, t, p, q, cum, cumval, oi, open, high, low)]}} — 주간(H0IF/H0ZF)은 그날, 야간(H0MF)은 그날 18시~다음 날 06시"""
    out = {}
    def take(path, night_only=False, day_only=False, add=0):
        for line in read_gz_lines(path):
            try: ms_s, tr, body = line.split(',', 2); ms = int(ms_s)
            except ValueError: continue
            if tr not in ('H0ZFCNT0', 'H0IFCNT0', 'H0MFCNT0'): continue
            if night_only and tr != 'H0MFCNT0': continue
            if day_only and tr == 'H0MFCNT0': continue
            r = body.split('^')
            if len(r) < 19: continue
            c = r[0]
            if not (c.startswith(SF_PREFIX) or c.startswith(KF_PREFIX)): continue
            t = hms(r[1]); p = fnum(r[2] if tr == 'H0ZFCNT0' else r[5]); q = fnum(r[9]); cum = fnum(r[10]); cv = fnum(r[11]); oi = fnum(r[18])
            if t is None or not p or q is None: continue
            key = ('N' if tr == 'H0MFCNT0' else 'D') + c
            o = out.setdefault(key, {'tr': tr, 'code': c, 'rows': [], 'seen': set()})
            k2 = (cum, p, q, r[1])
            if k2 in o['seen']: continue
            o['seen'].add(k2); o['rows'].append((ms, t + add, p, q, cum, cv, oi, fnum(r[6]), fnum(r[7]), fnum(r[8])))
    for p in sorted(glob.glob(os.path.join(rel, f'fx_{date}_*.csv.gz'))):
        hh = os.path.basename(p)[:-7].split('_')[-1]
        if hh.isdigit() and int(hh) < 7: continue          # 그날 새벽(전날 밤 세션 끝) — 전날 몫
        take(p, add=0)
    if date2:
        for p in sorted(glob.glob(os.path.join(rel, f'fx_{date2}_*.csv.gz'))):
            hh = os.path.basename(p)[:-7].split('_')[-1]
            if not (hh.isdigit() and int(hh) < 7): continue
            take(p, night_only=True, add=86400)             # 자정 뒤는 24시 넘어 이어서
    for o in out.values():
        o['rows'].sort(key=lambda x: (x[1], x[4] if x[4] is not None else 0, x[0])); o.pop('seen', None)
    log('  선물 원문', {k: len(v['rows']) for k, v in out.items()})
    return out


def load_inv(rel, date, code):
    """투자자별 조회 원문(samsung/hook.py 기록) → {'fg': [(time, dict)], 'pg': (time, rows), 'es': (time, rows), 'fn': (time, dict)} + parquet 용 줄"""
    inv = {'fg': [], 'pg': None, 'es': None, 'fn': None}; rows = []; pgd = {}; pg_at = None
    for p in sorted(glob.glob(os.path.join(rel, f'inv_{date}_*.csv.gz'))):
        for line in read_gz_lines(p):
            f = line.split(',', 4)
            if len(f) < 5: continue
            part, ms, c, t, js = f
            rows.append((part, ms, c, t, js))
            if c != code: continue
            try: v = json.loads(js)
            except ValueError: continue
            if part == 'fg': inv['fg'].append((t, v))
            elif part == 'pg':                              # 한 번 조회에 최근 30줄(1~2분)만 오므로 조회마다 온 줄을 시각(HHMMSS)으로 이어 붙인다
                pg_at = t
                for x in v if isinstance(v, list) else []:
                    if x.get('bsop_hour'): pgd[str(x['bsop_hour']).zfill(6)] = x
            elif part in ('es', 'fn'): inv[part] = (t, v)
    if pgd: inv['pg'] = (pg_at, [pgd[h] for h in sorted(pgd)])
    inv['fg'].sort(key=lambda x: x[0])
    log('  투자자별 조회 기록', {k: (len(v) if isinstance(v, list) else (1 if v else 0)) for k, v in inv.items()}, '· 전체 줄', len(rows))
    return inv, rows


# ───────────────────────── 계산 ─────────────────────────
# 거래가 없는 정해진 시간(프리마켓 끝~개장, 마감 동시호가, 장 마감~애프터마켓) — 이 사이가 비어 있는 것은 끊김이 아니다
HALTS = ((8 * 3600 + 49 * 60 + 30, 9 * 3600), (15 * 3600 + 19 * 60 + 30, 15 * 3600 + 30 * 60), (15 * 3600 + 30 * 60, 15 * 3600 + 40 * 60))
GAP_S = 60                  # 이보다 오래 비면 기록이 끊긴 것으로 보고 어느 분에도 넣지 않는다(빠진 구간으로 따로 적음)


def traded_gap(a, b):
    """두 체결 사이에서 거래가 열려 있던 시간(초) — 정해진 쉬는 시간은 뺀다"""
    g = b - a
    for h0, h1 in HALTS: g -= max(0, min(b, h1) - max(a, h0))
    return g


def missed(prev_cum, prev_t, cum, q, t, fut=False):
    """앞 체결과 이 체결 사이에 받지 못한 체결량 → (이 분에 넣을 양, 끊긴 구간의 양). 체결마다 함께 오는 누적 거래량으로 정확히 안다(값을 지어내지 않음)"""
    if cum is None or prev_cum is None: return 0.0, 0.0
    m = cum - prev_cum - q
    if m <= 0: return 0.0, 0.0
    return (m, 0.0) if (t - prev_t if fut else traded_gap(prev_t, t)) <= GAP_S else (0.0, m)          # 선물은 낮에 쉬는 시간이 없다


def bars_from_trades(trades):
    """분 → [시, 고, 저, 종, 거래량, 매수 체결, 매도 체결, 거래대금, 건수] 와 수집 상태.
    거래량은 받은 체결의 합이 아니라 누적 거래량의 차이(2026-12-24): 웹소켓이 놓친 체결도 누적에는 들어 있어 거래소 값과 맞는다(놓친 만큼은 매수·매도 '구분 없음').
    60초 넘게 끊긴 구간의 양은 어느 분 것인지 알 수 없어 분봉에 넣지 않고 gaps 에 적는다."""
    B = {}; cap = rest = 0.0; gaps = []; pc = pt = None
    has = all(x[5] is not None for x in trades)
    for ms, t, p, q, side, cum, *_ in (sorted(trades, key=lambda x: (x[5], x[0])) if has else trades):
        add = 0.0
        if has:
            if pc is None:
                if cum - q > 0: gaps.append([D_FROM, t // 60, ival(cum - q)])          # 첫 체결 앞에 이미 쌓인 양(기록을 늦게 시작한 날)
            else:
                add, lost = missed(pc, pt, cum, q, t)
                if lost > 0: gaps.append([pt // 60, t // 60, ival(lost)])
            pc, pt = cum, t
        m = t // 60
        if not (D_FROM <= m < D_TO + 1): continue
        b = B.get(m)
        if b is None: b = B[m] = [p, p, p, p, 0.0, 0.0, 0.0, 0.0, 0]
        b[1] = max(b[1], p); b[2] = min(b[2], p); b[3] = p; b[4] += q + add; b[7] += p * (q + add); b[8] += 1; cap += q; rest += add
        if side == '1': b[5] += q
        elif side == '5': b[6] += q
    lost = sum(g[2] for g in gaps)
    return B, {'tick_vol': ival(cap), 'rest': ival(rest), 'lost': ival(lost), 'cum': ival(pc) if pc is not None else None, 'gaps': [g for g in gaps if g[2] >= 1000],
               'cov': round(cap / pc, 4) if pc else None, 'cov_bar': round((cap + rest) / pc, 4) if pc else None}


def replay_force(trades, books, th, code):
    """관심 100칸 입출강도 판(XRBoard)을 그날 기록으로 다시 돌림 → 분마다 세력 매수힘·매도힘·건수·입출강도·체결강도·중간값, 매물대 세력 체결(pb), 요약"""
    import watch.rt as rt
    rt.XS['xs'] = {code: dict(th)}
    clk = [0.0]
    XB = rt.XRBoard(clock=lambda: clk[0]); XB.boot(); XB.set_want({code})
    if not XB.ok: log('  세력 계산 못 켬 —', XB.why); return {}, None, {}
    per_min = {}
    def on_minute(c, S_, mm):
        # 앞 분(mm-1)의 세력 사건 합(5호가판 안 = e[9]·e[10], 자동 기준 전체 = e[1]·e[2]) + 그 시각 판 값
        lo, hi = (mm - 1) * 60, mm * 60; sb = ss = sa = sd = 0.0; nb = ns = 0
        for e in S_.ev:
            if lo <= e[0] < hi:
                sb += e[9]; ss += e[10]; sa += e[1]; sd += e[2]; nb += e[9] > 0; ns += e[10] > 0
        try: o = XB.one(c)
        except Exception: o = None
        per_min[mm - 1] = [round(sb), round(ss), nb, ns, (o or {}).get('fl'), (o or {}).get('tr'), (o or {}).get('p'), round(sa), round(sd)]
    XB.on_minute = on_minute
    msgs = []
    for ms, t, p, q, side, cum, a1, b1, ct, *_ in trades:
        r = [''] * 47; r[0] = code; r[1] = f'{t // 3600:02d}{t % 3600 // 60:02d}{t % 60:02d}'; r[2] = str(p); r[12] = str(q); r[13] = str(cum if cum is not None else ''); r[21] = side
        msgs.append((ms, 0, 'H0UNCNT0', r))
    for ms, t, hcls, ta, tb, tbq, lv in books:
        if t is None: continue
        r = [''] * 66; r[0] = code; r[1] = f'{t // 3600:02d}{t % 3600 // 60:02d}{t % 60:02d}'; r[2] = hcls; r[53] = str(ta if ta is not None else ''); r[43] = str(tb if tb is not None else ''); r[44] = str(tbq if tbq is not None else '')
        for i in range(1, 11):
            pa, qa = lv.get(('a', i), (0, 0)); pb, qb = lv.get(('b', i), (0, 0))
            r[2 + i] = str(pa); r[22 + i] = str(qa); r[12 + i] = str(pb); r[32 + i] = str(qb)
        msgs.append((ms, 1, 'H0UNASP0', r))
    msgs.sort(key=lambda x: (x[0], x[1]))
    t0 = time.time()
    for ms, _, tr, r in msgs:
        clk[0] = ms / 1000.0; XB.on(tr, r)
    try:
        with XB.lk: XB.drain(code, force=True)
    except Exception: pass
    S_ = XB.st.get(code); summ = {}
    if S_ is not None:
        q = S_.q; summ = {'match': round(q['trade_vol'] / q['acml_vol'], 4) if q.get('acml_vol') else None, 'resync': q.get('resync'), 'snap': q.get('snap'),
                          'th_krw': round(S_.th) if S_.th else None, 'pbt': [round(x) for x in (S_.pb and S_.pbt or [0, 0, 0, 0])], 'sec': round(time.time() - t0, 1), 'hc': dict(XB.hc)}
    log(f'  세력 다시 돌림 {len(msgs)}건 · {summ.get("sec")}초 · 맞춤 {summ.get("match")} · 되맞춤 {summ.get("resync")}')
    return per_min, S_, summ


def inv_series(inv):
    """투자자별 스냅샷을 화면용으로 — fg: [시각, 외국계 순, 외국계 매수, 외국계 매도, 매도창구5 [[이름, 수량, 외국계?]], 매수창구5] · pg: 시간대 표 · es: 슬롯 · fn: 확정"""
    out = {'fg': [], 'pg': [], 'es': [], 'fn': None}
    for t, v in inv.get('fg') or []:
        s5 = [[v.get(f'seln_mbcr_name{i}'), fnum(v.get(f'total_seln_qty{i}')), v.get(f'seln_mbcr_glob_yn_{i}')] for i in range(1, 6) if v.get(f'seln_mbcr_name{i}')]
        b5 = [[v.get(f'shnu_mbcr_name{i}'), fnum(v.get(f'total_shnu_qty{i}')), v.get(f'shnu_mbcr_glob_yn_{i}')] for i in range(1, 6) if v.get(f'shnu_mbcr_name{i}')]
        out['fg'].append([t, fnum(v.get('glob_ntby_qty')), fnum(v.get('glob_total_shnu_qty')), fnum(v.get('glob_total_seln_qty')), s5, b5])
    if inv.get('pg'):
        t, rows = inv['pg']; per = {}
        for x in rows or []:                                # 분마다 마지막 줄 하나
            h = str(x.get('bsop_hour') or '')
            if len(h) < 4: continue
            per[f'{h[:2]}:{h[2:4]}'] = [f'{h[:2]}:{h[2:4]}', fnum(x.get('whol_smtn_ntby_qty')), fnum(x.get('whol_smtn_ntby_tr_pbmn')), fnum(x.get('whol_smtn_shnu_vol')), fnum(x.get('whol_smtn_seln_vol')), fnum(x.get('acml_vol'))]
        out['pg'] = [per[k] for k in sorted(per)]; out['pg_at'] = t
    if inv.get('es'):
        t, rows = inv['es']
        for x in rows or []:
            gb = str(x.get('bsop_hour_gb') or '')
            out['es'].append([GB.get(gb, gb), fnum(x.get('frgn_fake_ntby_qty')), fnum(x.get('orgn_fake_ntby_qty')), fnum(x.get('sum_fake_ntby_qty'))])
        out['es'].sort(key=lambda r: r[0]); out['es_at'] = t
    if inv.get('fn'):
        t, v = inv['fn']
        out['fn'] = {'at': t, 'prsn': fnum(v.get('prsn_ntby_qty')), 'frgn': fnum(v.get('frgn_ntby_qty')), 'orgn': fnum(v.get('orgn_ntby_qty')),
                     'prsn_val': fnum(v.get('prsn_ntby_tr_pbmn')), 'frgn_val': fnum(v.get('frgn_ntby_tr_pbmn')), 'orgn_val': fnum(v.get('orgn_ntby_tr_pbmn')), 'close': fnum(v.get('stck_clpr'))}
    return out


def fg_stale(fg):
    """외국계 창구 합계(회원사 조회의 glob_*)는 외국계 증권사가 매매 상위 5곳에 들어 있을 때만 움직인다. 앞뒤 두 조회의 매수·매도 합계가 똑같고 두 조회 모두 상위 5곳에 외국계가 없으면
    '거래가 없었다'가 아니라 '새 값이 오지 않았다'이므로 그 사이는 확인 불가로 비운다(2026-12-24 16:22 점검 — 12:00 뒤 내내 −439,144 로 멈춘 것을 0주로 보이던 것). → 그런 사이의 뒤쪽 조회 시각(초) 묶음"""
    out = set(); prev = None
    for r in fg:
        nf = sum(1 for x in (r[4] or []) + (r[5] or []) if x[2] == 'Y'); cur = (r[2], r[3], nf)
        if prev and prev[:2] == cur[:2] and not prev[2] and not nf: out.add(hms(r[0].replace(':', '')))
        prev = cur
    return out


def allocate(points, B, lo_min=9 * 60, hi_min=15 * 60 + 30, gap=None, skip=()):
    """누적 값의 시각별 점 [(초, 누적)] 을 분 단위로 안분 — 두 점 사이 증가분을 그 사이 분의 거래량 비중으로 나눔(거래량이 없으면 바로 앞 봉, 앞 봉이 없으면 다음 봉에). 첫 점 앞은 그 점까지의 분에 안분.
    gap(분)보다 길게 기록이 빈 곳과 skip(그 점까지의 사이에 새 값이 안 온 것)은 나누지 않고 비운다(확인 불가 — 웹판과 같은 규칙, 2026-12-24)"""
    out = defaultdict(float); pts = sorted((t, v) for t, v in points if v is not None); bm = sorted(m for m in B if lo_min <= m <= hi_min)
    if not pts: return out
    prev_t, prev_v = lo_min * 60, 0.0
    for t, v in pts:
        if t <= prev_t: prev_v = v; continue
        if (gap and t - prev_t > gap * 60) or t in skip: prev_t, prev_v = t, v; continue
        d = v - prev_v; m0 = prev_t // 60 + (1 if prev_t % 60 >= 50 else 0)          # 앞 점이 그 분의 끝이면 다음 분부터
        mins = [m for m in range(m0, min(t // 60, hi_min) + 1) if lo_min <= m <= hi_min]
        if mins:
            w = [B[m][4] if m in B else 0.0 for m in mins]; sw = sum(w)
            if sw > 0:
                for m, wi in zip(mins, w):
                    if wi: out[m] += d * wi / sw
                    elif m in B: out[m] += 0.0                                          # 값은 왔고 그 분에 거래가 없던 것 — 0
            elif d:                                                                      # 봉이 없는 분(마감 동시호가 15:20 따위)에만 걸친 증가분 — 버리지 않고 바로 앞 봉에
                near = [m for m in bm if m <= mins[-1]][-1:] or [m for m in bm if m > mins[-1]][:1]
                if near: out[near[0]] += d
        prev_t, prev_v = t, v
    return out


def daily_final(sd, date):
    """그날 외국인·기관·개인 순매수(주) 확정 — 일별 수집(samsung/daily.py invq, 한국투자 투자자별 하루 수량)이 받아 둔 표에서. 그날 21:17 수집 뒤에 생긴다. 없으면 None"""
    try:
        with open(os.path.join(sd, 'daily', 'invq.csv'), encoding='utf-8') as f:
            for r in csv.DictReader(f):
                if r.get('date') == date and fnum(r.get('q_frgn')) is not None and fnum(r.get('q_orgn')) is not None:
                    return {'prsn': fnum(r.get('q_prsn')), 'frgn': fnum(r.get('q_frgn')), 'orgn': fnum(r.get('q_orgn')), 'close': fnum(r.get('c')), 'src': 'daily'}
    except OSError: pass
    return None


def naver_final(date, code=CODE):
    """그날 외국인·기관·개인 순매수(주) 확정 — 네이버 증권 일별 표(로그인 없음, KRX 기준 하루 전체·시간외 포함). 아직 안 나왔거나 못 읽으면 None"""
    import urllib.request
    try:
        req = urllib.request.Request(f'https://m.stock.naver.com/api/stock/{code}/trend?pageSize=60', headers={'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1', 'Referer': 'https://m.stock.naver.com/', 'Accept': 'application/json'})
        with urllib.request.urlopen(req, timeout=15) as r: rows = json.loads(r.read().decode('utf-8'))
        num = lambda x: fnum(str(x).replace(',', '').replace('+', '')) if x not in (None, '', '-') else None
        for x in rows if isinstance(rows, list) else []:
            if str(x.get('bizdate')) != date.replace('-', ''): continue
            v = {'prsn': num(x.get('individualPureBuyQuant')), 'frgn': num(x.get('foreignerPureBuyQuant')), 'orgn': num(x.get('organPureBuyQuant')), 'close': num(x.get('closePrice'))}
            if v['frgn'] is None or v['orgn'] is None or not (v['prsn'] or v['frgn'] or v['orgn']): return None
            return v
    except Exception as e: log('  네이버 일별 투자자 못 읽음', type(e).__name__)
    return None


def split_series(B, ivs, fin):
    """분 단위 투자자별 안분(추정) — fgn 외국계 창구 순매수(회원사 스냅샷 차분) · frg/org 외국인·기관 가집계(슬롯 차분) · prog 프로그램(시간대 표 차분) · 마감 확정치 보정 배율"""
    mins = sorted(m for m in B if 9 * 60 <= m <= 15 * 60 + 30)
    fg_pts = [(hms(t.replace(':', '')), net) for t, net, *_ in ivs['fg'] if net is not None]
    stale = fg_stale(ivs['fg']); fgn = allocate(fg_pts, B, gap=30, skip=stale)
    es_pts_f = [(hms(s.replace(':', '') + '00'), f) for s, f, o, _ in ivs['es'] if f is not None]
    es_pts_o = [(hms(s.replace(':', '') + '00'), o) for s, f, o, _ in ivs['es'] if o is not None and not (s == '09:30' and not o)]       # 기관 가집계는 10:00 부터(09:30 줄의 0 은 자료 없음)
    if fin and fin.get('frgn') is not None: es_pts_f.append((15 * 60 * 60 + 30 * 60, fin['frgn']))
    if fin and fin.get('orgn') is not None: es_pts_o.append((15 * 60 * 60 + 30 * 60, fin['orgn']))
    frg = allocate(es_pts_f, B); org = allocate(es_pts_o, B)
    pg_pts = [(hms(h.replace(':', '') + '59'), q) for h, q, *_ in ivs['pg'] if q is not None]      # 그 분의 마지막 값
    prog = allocate(pg_pts, B, gap=30)
    scale = {}
    for k, arr in (('frg', frg), ('org', org)):
        tot = sum(arr.values()); key = 'frgn' if k == 'frg' else 'orgn'
        if fin and fin.get(key) is not None and abs(tot) > 0: scale[k] = round(fin[key] / tot, 4)
    rd = lambda arr: [round(arr[m]) if m in arr else None for m in mins]        # 값이 없는 분은 null(0 이 아님)
    return {'m': mins, 'fgn': rd(fgn), 'frg': rd(frg), 'org': rd(org), 'prog': rd(prog), 'scale': scale,
            'src': {'fgn': '외국계 창구(회원사) 스냅샷 차분 — 추정. 상위 5곳에 외국계가 없어 합계가 멈춘 사이는 null', 'frg': '외국인 가집계 슬롯 차분(마감 확정치로 끝 구간 보정) — 추정', 'org': '기관 가집계 슬롯 차분(마감 확정치로 끝 구간 보정) — 추정', 'prog': '종목 프로그램 시간대 표 차분 — 추정'},
            'n_fg': len(fg_pts), 'n_fg_stale': len(stale), 'n_es': len(ivs['es']), 'n_pg': len(pg_pts), 'fin': (fin or {}).get('src')}


def fut_bars(fx):
    out = {'sf': {}, 'kf': {}}
    for key, o in fx.items():
        B = {}; last_oi = None; pc = pt = None; lost = 0.0
        for ms, t, p, q, cum, cv, oi, op, hi, lo in sorted(o['rows'], key=lambda x: (x[4] if x[4] is not None else 0, x[1], x[0])):
            add, l_ = missed(pc, pt, cum, q, t, True) if pc is not None else (0.0, max(0.0, (cum or 0) - q))      # 거래량 = 누적 계약 수의 차이(놓친 체결 포함)
            lost += l_; pc, pt = (cum if cum is not None else pc), t
            m = t // 60; b = B.get(m)
            if b is None: b = B[m] = [p, p, p, p, 0.0, oi, 0]
            b[1] = max(b[1], p); b[2] = min(b[2], p); b[3] = p; b[4] += q + add; b[5] = oi if oi is not None else b[5]; b[6] += 1
            last_oi = oi if oi is not None else last_oi
        rows = [[m] + [ival(x) for x in v] for m, v in sorted(B.items())]
        last = o['rows'][-1] if o['rows'] else None
        item = {'code': o['code'], 'tr': o['tr'], 'bars': rows, 'n': len(o['rows']), 'vol': ival(sum(v[4] for v in B.values())), 'oi': ival(last_oi) if last_oi is not None else None,
                'cum': ival(pc) if pc is not None else None, 'lost': ival(lost), 'last': [last[1], ival(last[2]), ival(last[4])] if last else None}
        if o['code'].startswith(SF_PREFIX): out['sf'][o['code']] = item
        else: out['kf']['night' if key[0] == 'N' else 'day'] = item
    return out


# ───────────────────────── 쓰기 ─────────────────────────
def write_gz_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, 'wt', encoding='utf-8', compresslevel=9) as f: json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
    return os.path.getsize(path)


def write_parquet(pq, date, trades, books, fx, inv_rows):
    try: import pyarrow as pa, pyarrow.parquet as pqt
    except ImportError: log('  pyarrow 없음 — parquet 건너뜀'); return {}
    ym = date[:7]; d = os.path.join(pq, ym); os.makedirs(d, exist_ok=True); out = {}
    if trades:
        cols = {'date': [date] * len(trades), 'ms_recv': [x[0] for x in trades], 't': [x[1] for x in trades], 'price': [x[2] for x in trades], 'qty': [x[3] for x in trades],
                'side': [x[4] for x in trades], 'cumvol': [x[5] for x in trades], 'ask1': [x[6] for x in trades], 'bid1': [x[7] for x in trades], 'strength': [x[8] for x in trades],
                'tcls': [x[9] for x in trades], 'ocls': [x[10] for x in trades], 'mkt': [x[11] for x in trades], 'job': [x[12] for x in trades]}
        p = os.path.join(d, f'{date}_ticks.parquet'); pqt.write_table(pa.table(cols), p, compression='zstd'); out['ticks'] = p
    if books:
        cols = {'date': [date] * len(books), 'ms_recv': [], 't': [], 'hcls': [], 'tot_ask': [], 'tot_bid': []}
        for i in range(1, 11):
            for k in ('ap', 'aq', 'bp', 'bq'): cols[f'{k}{i}'] = []
        for ms, t, hcls, ta, tb, tbq, lv in books:
            cols['ms_recv'].append(ms); cols['t'].append(t); cols['hcls'].append(hcls); cols['tot_ask'].append(tb); cols['tot_bid'].append(tbq)
            for i in range(1, 11):
                pa_, qa = lv.get(('a', i), (None, None)); pb_, qb = lv.get(('b', i), (None, None))
                cols[f'ap{i}'].append(pa_); cols[f'aq{i}'].append(qa); cols[f'bp{i}'].append(pb_); cols[f'bq{i}'].append(qb)
        p = os.path.join(d, f'{date}_book.parquet'); pqt.write_table(pa.table(cols), p, compression='zstd'); out['book'] = p
    rows = [(o['tr'], o['code']) + r for o in fx.values() for r in o['rows']]
    if rows:
        names = ['tr', 'code', 'ms_recv', 't', 'price', 'qty', 'cumvol', 'cumval', 'oi', 'open', 'high', 'low']
        cols = {'date': [date] * len(rows)}; cols.update({n: [r[i] for r in rows] for i, n in enumerate(names)})
        p = os.path.join(d, f'{date}_fut.parquet'); pqt.write_table(pa.table(cols), p, compression='zstd'); out['fut'] = p
    if inv_rows:
        cols = {'date': [date] * len(inv_rows), 'part': [r[0] for r in inv_rows], 'ms_recv': [int(r[1]) if r[1].isdigit() else None for r in inv_rows], 'code': [r[2] for r in inv_rows],
                't': [r[3] for r in inv_rows], 'json': [r[4] for r in inv_rows]}
        p = os.path.join(d, f'{date}_inv.parquet'); pqt.write_table(pa.table(cols), p, compression='zstd'); out['inv'] = p
    log('  parquet', {k: f'{os.path.getsize(v) / 1048576:.1f}MB' for k, v in out.items()})
    return out


def process(date, rel, sd, pq, th, code=CODE):
    log(f'== {date} 처리 — 종목 {code} · 세력 기준 {th}')
    d2 = (datetime.strptime(date, '%Y-%m-%d') + timedelta(days=1)).strftime('%Y-%m-%d')
    trades, books, jobs = load_un(rel, date, code)
    fx = load_fx(rel, date, d2)
    inv, inv_rows = load_inv(rel, date, code)
    if not trades and not fx:
        log('  처리할 기록 없음'); return None
    B, cov = bars_from_trades(trades)
    per_min, S_, summ = replay_force(trades, books, th, code) if trades else ({}, None, {})
    ivs = inv_series(inv)
    # 마감 확정치 — fn = 장 마감 직후 한국투자 조회(실시간 기록, 정규장까지), fin = 하루 확정(시간외 포함 — 일별 수집 invq, 없으면 네이버 일별). 안분에는 fn 을 먼저, 없으면 fin 을 쓴다
    if ivs.get('fn') and ivs['fn'].get('frgn') is None: ivs['fn'] = None
    if ivs.get('fn'): ivs['fn']['src'] = 'kis'
    if ivs['es'] and (date < now().strftime('%Y-%m-%d') or now().hour >= 16):               # 장중 가집계가 있는 날만(없는 날은 하루치를 거래량만으로 나누게 되어 뜻이 없음)
        ivs['fin'] = daily_final(sd, date) or naver_final(date, code)
        if ivs['fin']: ivs['fin'].setdefault('src', 'naver')
    log('  마감 확정', {k: {q: ivs[k].get(q) for q in ('prsn', 'frgn', 'orgn', 'at')} if ivs.get(k) else None for k in ('fn', 'fin')})
    split = split_series(B, ivs, ivs.get('fn') or ivs.get('fin')) if trades else None
    vpmap = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, 0.0])
    for ms, t, p, q, side, *_ in trades:
        v = vpmap[p]; v[0] += q
        if side == '1': v[1] += q
        elif side == '5': v[2] += q
    if S_ is not None and getattr(S_, 'pb', None):
        for p, (bq, aq) in S_.pb.items():
            v = vpmap[float(p)]; v[3] += bq; v[4] += aq
    vp = [[ival(p)] + [ival(x) for x in v] for p, v in sorted(vpmap.items())]
    blocks = sorted(((t, p, q, side) for ms, t, p, q, side, *_ in trades), key=lambda x: -x[2])[:100]
    blocks = [[t, ival(p), ival(q), side] for t, p, q, side in sorted(blocks)]
    bars = []
    for m in sorted(B):
        o, h, l, c, v, bv, sv, val, n = B[m]; f = per_min.get(m) or [None] * 9
        bars.append([m, ival(o), ival(h), ival(l), ival(c), ival(v), ival(bv), ival(sv), round(val), n] + f[:7])
    reg = [B[m] for m in B if 9 * 60 <= m < 15 * 60 + 31]
    tot = {'vol': ival(sum(b[4] for b in B.values())), 'bv': ival(sum(b[5] for b in B.values())), 'sv': ival(sum(b[6] for b in B.values())), 'val': round(sum(b[7] for b in B.values())),
           'n': sum(b[8] for b in B.values()), 'reg_vol': ival(sum(b[4] for b in reg)), 'open': ival(reg[0][0]) if reg else None, 'high': ival(max(b[1] for b in reg)) if reg else None,
           'low': ival(min(b[2] for b in reg)) if reg else None, 'close': ival(reg[-1][3]) if reg else None, 'first_t': trades[0][1] if trades else None, 'last_t': trades[-1][1] if trades else None}
    if tot['vol']: tot['vwap'] = round(tot['val'] / tot['vol'], 1)
    tot.update(cov)
    log(f"  거래량 {tot['vol']:,}(누적 차이) · 받은 체결 {cov['tick_vol']:,}({(cov['cov'] or 0) * 100:.1f}%) · 놓친 체결 {cov['rest']:,} · 끊긴 구간 {cov['lost']:,} {cov['gaps']}")
    day = {'date': date, 'code': code, 'built': now().strftime('%Y-%m-%d %H:%M:%S'), 'jobs': jobs, 'th': th, 'force': summ,
           'cols': ['m', 'o', 'h', 'l', 'c', 'v', 'bv', 'sv', 'val', 'n', 'big_b', 'big_s', 'nb', 'ns', 'fl', 'tr', 'mid'],
           'bars': bars, 'vp_cols': ['p', 'v', 'bv', 'sv', 'fb', 'fs'], 'vp': vp, 'blocks': blocks, 'sum': tot, 'inv': ivs, 'split': split, 'fut': fut_bars(fx),
           'note': '거래량은 누적 거래량의 차이(웹소켓이 놓친 체결 포함 — 그만큼은 매수·매도 구분 없음), 매수/매도 체결·세력·매물대는 받은 체결·호가 그대로 센 값. 60초 넘게 끊긴 구간은 sum.gaps 에만 적음. split 의 투자자별 분 안분은 추정(출처 표기). 받지 못한 값은 null. 투자 권유 아님.'}
    try:                                                                                     # 빈 구간을 채워 둔 통합 1분봉(samsung/daily.py gap)이 있으면 다시 처리해도 그대로 붙인다(2026-12-29)
        fl = json.load(open(os.path.join(sd, 'fill', date + '.json'), encoding='utf-8'))
        if fl.get('bars') and [g for g in tot.get('gaps') or [] if g[2] >= 1000] == fl.get('gaps'): day['fill'] = {q: fl[q] for q in ('src', 'gaps', 'miss', 'added', 'bars')}
    except (OSError, ValueError, KeyError): pass
    sz = write_gz_json(os.path.join(sd, 'd', f'{date}.json.gz'), day)
    tk = {'date': date, 'code': code, 'n': len(trades), 'cols': ['t', 'p', 'q', 's', 'cum'],
          't': [x[1] for x in trades], 'p': [ival(x[2]) for x in trades], 'q': [ival(x[3]) for x in trades], 's': [x[4] for x in trades], 'cum': [ival(x[5]) if x[5] is not None else None for x in trades]}
    sz2 = write_gz_json(os.path.join(sd, 't', f'{date}.json.gz'), tk) if trades else 0
    pqs = write_parquet(pq, date, trades, books, fx, inv_rows) if pq else {}
    # 날 목록
    ip = os.path.join(sd, 'days.json')
    try: days = json.load(open(ip, encoding='utf-8'))
    except Exception: days = {'code': code, 'days': []}
    days['days'] = [x for x in days.get('days') or [] if x.get('date') != date]
    days['days'].append({'date': date, 'ticks': len(trades), 'books': len(books), 'vol': tot['vol'], 'close': tot['close'], 'bars': len(bars), 'cov': cov['cov'], 'cov_bar': cov['cov_bar'], 'cum': cov['cum'], 'gaps': cov['gaps'], 'first_m': bars[0][0] if bars else None, 'last_m': bars[-1][0] if bars else None, 'match': summ.get('match'), 'fx': {k: len(v['rows']) for k, v in fx.items()},
                         'inv': {'fg': len(ivs['fg']), 'pg': len(ivs['pg']), 'es': len(ivs['es']), 'fn': 1 if ivs.get('fn') or ivs.get('fin') else 0}, 'built': day['built'], 'd_kb': round(sz / 1024), 't_kb': round(sz2 / 1024), 'pq': sorted(pqs)})
    days['days'].sort(key=lambda x: x['date']); days['updated'] = day['built']
    json.dump(days, open(ip, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    log(f'  썼음 d/{date}.json.gz {sz / 1024:.0f}KB · t/{date}.json.gz {sz2 / 1024:.0f}KB · 1분봉 {len(bars)} · 매물대 {len(vp)}값 · 거래량 {tot["vol"]} · 종가 {tot["close"]}')
    return day


def parse_th(s):
    """q:1000:10 → {'m':'q','v':1000,'n':10}(주문 1,000주·10호가) · a:0.05:10(평균 거래대금 %) · w:50000000:10(원)"""
    try:
        m, v, n = s.split(':'); return {'m': m, 'v': float(v), 'n': int(n)}
    except Exception: return {'m': 'q', 'v': 1000.0, 'n': 10}


def fetch_th(code):
    import urllib.request
    try:
        # 이름표를 붙여 부른다 — 파이썬 기본 이름(Python-urllib)은 중계 앞 클라우드플레어가 403 으로 막아 늘 기본값으로 돌던 것(2026-12-24 16:22 점검에서 찾음, 지금 설정은 기본값과 같음)
        with urllib.request.urlopen(urllib.request.Request(os.environ.get('RT_RELAY_URL', 'https://kospi-rt-relay.june1579.workers.dev').rstrip('/') + '/xs?ch=watch', headers={'User-Agent': 'samsung-intraday'}), timeout=10) as r:
            j = json.loads(r.read().decode('utf-8')); o = (j.get('xs') or {}).get(code)
            if o and o.get('m') in ('q', 'w', 'p', 'a'): return {'m': o['m'], 'v': float(o.get('v') or 0), 'n': int(o.get('n') or 10)}
    except Exception as e: log('  중계 세력 기준 못 읽음 — 기본값', type(e).__name__)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--date', required=True, help='YYYY-MM-DD 또는 YYYY-MM-DD..YYYY-MM-DD')
    ap.add_argument('--rel', required=True); ap.add_argument('--sd', required=True); ap.add_argument('--pq', default=None); ap.add_argument('--th', default=None)
    A = ap.parse_args()
    th = parse_th(A.th) if A.th else (fetch_th(CODE) or parse_th('q:1000:10'))
    if '..' in A.date:
        a, b = A.date.split('..'); d = datetime.strptime(a, '%Y-%m-%d'); e = datetime.strptime(b, '%Y-%m-%d'); dates = []
        while d <= e:
            if d.weekday() < 5: dates.append(d.strftime('%Y-%m-%d'))
            d += timedelta(days=1)
    else: dates = [A.date]
    done = 0
    for d in dates:
        try:
            if process(d, A.rel, A.sd, A.pq, th): done += 1
        except Exception as e:
            import traceback; traceback.print_exc(); log(f'  {d} 실패 {type(e).__name__} {str(e)[:100]}')
    log(f'끝 — {done}/{len(dates)}일')
    return 0


if __name__ == '__main__':
    sys.exit(main())

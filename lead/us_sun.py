#!/usr/bin/env python3
"""태양·그림자 — 미국 태양 후보(관찰). 2026-12-09, 업그레이드 요청 U-1208-7 ⑤(사용자 승인 "U-1208-7 모든 대시보드 승인").

무엇을: 미국 23시간 거래(2026-12-07 한국 시각 시작)로 한국 정규장 시간에도 움직이는 미국 종목을 '태양'(코스피보다 먼저 움직이는 쪽) 후보로 본다.
        식은 lead/core.py 와 같다 — 1분 시간차 상관 ρ(k), 앞섬 점수 L = Σρ(1..5) − Σρ(−1..−5), 창(앞 20거래일) 안 날마다의 L 로 낸 t 값, 같은 분 상관 ρ(0).
자료 때문에 다른 점
  · 지수 = KODEX 200 1분봉(reach-bars 가지 bars/etf). 코스피 종목 1분 묶음(lead-data 가지 bars)에는 2026-12 분이 없어서다.
    미국 종목은 코스피에 들어 있지 않으므로 '자기 자신 빼기'가 필요 없다.
  · 보는 분 = 미국 야간 세션과 한국 정규장이 겹치는 분에서 세션 첫 5분을 뺀 것(겨울 11:05~15:19 = 255분, 미국 서머타임 10:05~15:19 = 315분).
    첫 몇 분은 묶음 체결·튀는 첫 값이 몰려 있어 뺀다(조사 「한국 낮 미국 시세 활용법」 2026-12-09). 그 구간 1분봉이 절반 이상 있는 날만 센다(코스피 종목은 380분 가운데 200분).
  · 봉 시각: 두 자료 모두 '봉이 시작한 분'으로 적혀 있다(한국투자 해외 분봉의 첫 야간 봉이 11:00, 16:00 봉의 시가가 공식 종가와 같은 날이 많음 — 시작 표기와 맞음.
    KODEX 200 첫 봉 09:00). 1분만 어긋나도 앞뒤가 바뀌므로 표기가 바뀌면 이 계산을 다시 봐야 한다.
  · 조사 메모: 하루(12/08) 1분 자료로는 12종목 가운데 10종목이 오히려 코스피200 선물이 1분 먼저였다(체결이 드문 쪽이 늦어 보이는 효과일 수 있음) — 지금은 근거 없음.
    정식 관문은 모의투자 연구 R-19(60거래일 뒤 5·15·30분 앞뒤 상관)와 같다.
  · 미국 1분봉 = us-bars 가지 x/(워크플로 usx). 한국투자 분봉의 '자정 전 창' 버릇 때문에 늦게 받은 11:00~13:59 봉은 버려져 있다 — 그날은 남은 분만 쓴다.
판정 — 코스피 종목과 같은 문턱(lead/core.py). 통과 기준 파일 lead/rules.json 은 바꾸지 않는다
  · 표본 부족: 창(앞 20거래일) 안에 센 날이 15일(MIN_DAYS) 미만. 2026-12-07 시작이라 빨라야 2026-12 말에 처음 판정한다.
  · 태양 조건 충족: t ≥ 1.0(T_MIN_SUN) 이고 ρ(0) ≥ 0.10(RHO0_MIN). 미충족: 그 밖.
  · 다음 날 확인(표본 밖): 앞 창으로 '충족'이었던 날, 그날 L 이 0 보다 컸는가(맞힌 날 / 판정한 날).
하지 않는 것: 태양 묶음·신호에 넣기(승격). 충족이 이어지면 업그레이드 요청으로 올려, 신호 성적(비용 뺀 표본 밖 성적 — lead/rules.json)으로 다시 검증하고 사용자 승인을 받은 뒤에 넣는다.
저장소·자료 가지 파일만 읽는다(한국투자·KRX·카카오 호출 없음, 주문 없음). 받지 못한 날·값은 비운다(추정으로 채우지 않음).
사용: python lead/us_sun.py --us _usb/x --etf _rb/bars/etf --out docs/lead/data
"""
import argparse, csv, glob, gzip, json, os, sys
from datetime import datetime, timedelta
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'lead')); sys.path.insert(0, ROOT)
import core as C                    # noqa: E402
from usx import sessions as S       # noqa: E402

KST = S.KST
TICK = [('QQQ', '나스닥100 ETF'), ('SPY', 'S&P500 ETF'), ('SOXX', '반도체 ETF'), ('NVDA', '엔비디아'), ('MU', '마이크론'), ('TSM', 'TSMC(ADR)'),
        ('AMD', 'AMD'), ('AVGO', '브로드컴'), ('TSLA', '테슬라'), ('EWY', '한국 ETF(EWY)'), ('TQQQ', '나스닥100 3배'), ('SOXL', '반도체 3배')]
NREG = C.NREG                       # 09:00~15:19 = 380칸
MIN_COVER = 0.5                     # 겹치는 분 가운데 미국 1분봉이 있어야 하는 몫
K = C.K


def r4(v, d=4):
    return None if v is None or not np.isfinite(v) else round(float(v), d)


def clip5(a):
    s = a.std(axis=-1, keepdims=True)
    return np.clip(a, -5 * s, 5 * s)


def load_etf(d):
    """bars/etf/YYYY-MM.csv.gz → {날짜: 종가[380]}(없는 분 nan)"""
    out = {}
    for fp in sorted(glob.glob(os.path.join(d, '*.csv.gz'))):
        with gzip.open(fp, 'rt', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                t = row.get('time', ''); j = (int(t[:2]) * 60 + int(t[2:4])) - 540 if len(t) >= 4 else -1
                if not 0 <= j < NREG: continue
                try: c = float(row['c'])
                except Exception: continue
                out.setdefault(row['date'], np.full(NREG, np.nan))[j] = c
    return out


def load_us(d, day):
    """x/YYYY-MM/<미국 거래일 = 한국 날짜>.csv.gz → {종목: 종가[380]}(한국 정규장 칸에 든 봉만, 없는 분 nan)"""
    fp = os.path.join(d, day[:7], day + '.csv.gz'); out = {}
    if not os.path.exists(fp): return out
    with gzip.open(fp, 'rt', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            k = row.get('kst', '')
            if k[:10] != day: continue
            j = int(k[11:13]) * 60 + int(k[14:16]) - 540
            if not 0 <= j < NREG: continue
            try: c = float(row['close'])
            except Exception: continue
            out.setdefault(row['sym'], np.full(NREG, np.nan))[j] = c
    return out


def ffill(a, i0):
    """i0 칸부터 앞 값으로 채움(첫 값 전은 nan 그대로) — 봉이 없는 분 = 거래가 없던 분"""
    b = a.copy(); last = np.nan
    for i in range(i0, len(b)):
        if np.isfinite(b[i]): last = b[i]
        else: b[i] = last
    return b


def day_stats(us, etf, j0):
    """하루: 겹치는 분 [j0, 380) 에서 미국 종목 vs KODEX 200. → dict 또는 None(센 날 아님)"""
    w = NREG - j0; real = int(np.isfinite(us[j0:]).sum())
    if real < MIN_COVER * w or np.isfinite(etf[j0:]).sum() < 0.9 * w: return None
    first = j0 + int(np.argmax(np.isfinite(us[j0:])))
    u = ffill(us, first)[first:]; x = ffill(etf, j0)[first:]
    if len(u) < 30 or not np.isfinite(x).all(): return None
    r = C.logret(u)[1:]; xx = C.logret(x)[1:]
    r = clip5(r[None, :]); xx = clip5(xx[None, :])
    num, dr, dx = C.xstats(r, xx); rho = C.rho_of(num, dr, dx)
    bxy, bxx, byy = C.beta5(r, xx)
    return dict(num=num[0], dr=float(dr[0]), dx=float(dx[0]), L=float(C.lead_score(rho)[0]), rho0=float(rho[0, K]), bxy=float(bxy[0]), bxx=float(bxx[0]), byy=float(byy[0]),
                n=real, w=w, t0=f'{(first + 540) // 60:02d}:{(first + 540) % 60:02d}')


def window_stats(rows):
    """센 날들(창 안) → t 값·묶은 ρ·앞선 시간 등"""
    L = np.array([x['L'] for x in rows]); n = len(L)
    num = np.sum([x['num'] for x in rows], axis=0); dr = sum(x['dr'] for x in rows); dx = sum(x['dx'] for x in rows)
    rho = C.rho_of(num[None, :], np.array([dr]), np.array([dx]))[0]
    sh = C.shares(rho[None, :])
    with np.errstate(invalid='ignore', divide='ignore'):
        mu = float(L.mean()); sd = float(L.std(ddof=1)) if n > 1 else np.nan; t = mu / (sd / np.sqrt(n)) if n > 1 and sd > 0 else np.nan
        bxy = sum(x['bxy'] for x in rows); bxx = sum(x['bxx'] for x in rows); byy = sum(x['byy'] for x in rows); c5 = bxy / np.sqrt(bxx * byy) if bxx > 0 and byy > 0 else np.nan
    return dict(n=n, mu=mu, t=t, L=float(C.lead_score(rho[None, :])[0]), rho0=float(rho[K]), tau=float(C.tau_of(rho[None, :])[0]), c5=c5,
                lead_share=float(sh[0][0]), lead_min=float(sh[1][0]), lag_share=float(sh[2][0]), lag_min=float(sh[3][0]))


def verdict(ws):
    if ws is None or ws['n'] < C.MIN_DAYS: return '표본 부족'
    return '태양 조건 충족' if (np.isfinite(ws['t']) and ws['t'] >= C.T_MIN_SUN and ws['rho0'] >= C.RHO0_MIN) else '미충족'


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--us', required=True, help='us-bars 가지의 x 폴더'); ap.add_argument('--etf', required=True, help='reach-bars 가지의 bars/etf 폴더')
    ap.add_argument('--out', default=os.path.join(ROOT, 'docs', 'lead', 'data')); a = ap.parse_args()
    ETF = load_etf(a.etf); kdays = sorted(ETF)                                       # 한국 거래일(KODEX 200 1분봉이 있는 날)
    if not kdays: print('KODEX 200 1분봉이 없음 — 끝'); return 1
    per = {s: {} for s, _ in TICK}; seen = []
    for d in kdays:
        if d < S.START_235.isoformat() or not S.is_trading_day(d): continue              # 미국 야간 세션이 없던 날·미국 휴장일
        ss = S.sessions(d)
        if not ss.get('overnight'): continue
        k0 = ss['overnight'][0].astimezone(KST); j0 = max(0, k0.hour * 60 + k0.minute - 540) + 5          # 세션 첫 5분은 뺀다
        US = load_us(a.us, d); seen.append(d)
        for s, _ in TICK:
            if s in US:
                st = day_stats(US[s], ETF[d], j0)
                if st: per[s][d] = st
    last = kdays[-1]; win = kdays[-C.W:]                                               # 가장 최근 창 = 마지막 20 한국 거래일(미국 세션이 없던 날도 창 안의 날로 센다)
    out_syms = []
    for s, name in TICK:
        rows = [per[s][d] for d in win if d in per[s]]
        ws = window_stats(rows) if rows else None
        v = verdict(ws)
        # 표본 밖 확인: 날마다 그 전 20거래일로 판정 → 그날 L 이 0 보다 컸나(충족이었던 날만)
        oos = []
        for i, d in enumerate(kdays):
            if d not in per[s] or i < 1: continue
            pw = [per[s][x] for x in kdays[max(0, i - C.W):i] if x in per[s]]
            if len(pw) < C.MIN_DAYS: continue
            if verdict(window_stats(pw)) == '태양 조건 충족': oos.append(per[s][d]['L'] > 0)
        days = [dict(date=d, L=r4(per[s][d]['L'], 3), rho0=r4(per[s][d]['rho0'], 3), n=per[s][d]['n'], w=per[s][d]['w'], t0=per[s][d]['t0']) for d in kdays if d in per[s]][-C.W:]
        out_syms.append(dict(sym=s, name=name, status=v, n_valid=len(rows), need=C.MIN_DAYS,
                             t=r4(ws['t'], 2) if ws else None, mu=r4(ws['mu'], 3) if ws else None, L=r4(ws['L'], 3) if ws else None, rho0=r4(ws['rho0'], 3) if ws else None,
                             c5=r4(ws['c5'], 3) if ws else None, tau=r4(ws['tau'], 2) if ws else None,
                             lead_share=r4(ws['lead_share'], 1) if ws else None, lead_min=r4(ws['lead_min'], 1) if ws else None,
                             lag_share=r4(ws['lag_share'], 1) if ws else None, lag_min=r4(ws['lag_min'], 1) if ws else None,
                             oos=dict(n=len(oos), hit=int(sum(oos))), days=days))
    res = dict(built=datetime.now(KST).isoformat(timespec='seconds'), ref='KODEX 200 1분봉(reach-bars 가지 bars/etf)', start=S.START_235.isoformat(),
               window=dict(first=win[0], last=last, days=len(win), with_us=sum(1 for d in win if d in seen)), need=C.MIN_DAYS, W=C.W,
               th=dict(t=C.T_MIN_SUN, rho0=C.RHO0_MIN, cover=MIN_COVER), syms=out_syms,
               rule=('식은 코스피 태양·그림자와 같음(1분 시간차 상관 ±5분으로 낸 앞섬 점수 L, 창 20거래일의 t 값). 지수 = KODEX 200 1분봉, 보는 분 = 미국 야간 세션과 한국 정규장이 겹치는 분'
                     '(겨울 11:05~15:19, 세션 첫 5분 뺌). 그 분의 절반 이상 1분봉이 있는 날만 셈. 창 안에 센 날이 15일이 되기 전에는 판정하지 않음(표본 부족). '
                     '태양 조건 = t ≥ 1.0 · 같은 분 상관 0.10 이상(코스피 종목과 같은 문턱). 태양 묶음·신호에는 넣지 않음 — 충족이 이어지면 신호 성적으로 다시 검증한 뒤 사용자 승인으로.'),
               note='관찰 — 확률·신호 계산에 쓰지 않음. 업그레이드 요청 U-1208-7 ⑤(2026-12-09 사용자 승인).')
    os.makedirs(a.out, exist_ok=True); p = os.path.join(a.out, 'us_sun.json')
    txt = json.dumps(res, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    try:
        old = json.load(open(p, encoding='utf-8')); old.pop('built', None); new = json.loads(txt); new.pop('built', None)
        if old == new: print('값이 같아 다시 쓰지 않음'); return 0
    except Exception: pass
    open(p, 'w', encoding='utf-8').write(txt)
    print(f"us_sun.json · 창 {win[0]}~{last}(미국 세션 있는 날 {res['window']['with_us']}) · " + ' · '.join(f"{x['sym']} {x['status']}({x['n_valid']}/{C.MIN_DAYS})" + (f" L {x['days'][-1]['L']}" if x['days'] else '') for x in out_syms))
    return 0


if __name__ == '__main__':
    sys.exit(main())

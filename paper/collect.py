# 모의투자 연구소 — 모자란 1분봉 받기(2026-12-05). GitHub Actions(paper 워크플로)에서만 돌린다.
#   ① KODEX 레버리지(122630)·인버스(114800)·200선물인버스2X(252670) 정규장 1분봉  → paper-data 가지 bars/etfx
#   ② 종목 에이전트(테마 강세·통합 명단)가 그날 살 수 있었던 종목의 정규장 1분봉      → paper-data 가지 bars/stk
#   ③ 저녁 테마 에이전트가 살 수 있었던 종목의 KRX+NXT 통합 1분봉(08:00~20:00)        → paper-data 가지 bars/stkn (2026-12-05)
#   ④ '10시 이후 선물' 판(2026-12-26): 삼성전자(005930) 정규장 1분봉 → bars/stk, 삼성전자 주식선물 최근월물 주간 1분봉(08:45~15:45) → bars/sfut (선물 외국인 분 기록이 시작된 2026-11-26 부터)
#   한국투자 API(실전 키, 조회만)의 '주식 일별 분봉 조회'를 쓴다 — reach/bars.py 와 같은 함수. 주문은 내지 않는다(가상 장부).
#   python paper/collect.py --bars _bars/bars --pdata _pdata --theme _theme --days 3
import argparse, json, os, subprocess, sys, time
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from reach.kis import KIS
from reach.bars import stock_bars, fut_bars, second_thu
from paper.core import Data, LEVX, SFUT
from paper import agents as A

KST = ZoneInfo('Asia/Seoul')


def git(cwd, *a): return subprocess.run(['git', *a], cwd=cwd, capture_output=True, text=True)


def want_stocks(X, d):
    """그날 종목 에이전트의 어느 꼴이든 살 수 있었던 종목 전부 → (정규장 종목, 저녁 통합 시세 종목)
    테마: 고르는 시각마다 상위 3 · 통합 명단: 전날 찍어 둔 상위 5 · 저녁 테마: 저녁 시각마다 상위 3 · 종목 패턴: 전날 저녁 상위 5 ·
    야간선물 3종목(R-34): 야간선물이 가장 낮은 기준(0.3%) 이상 오른 날"""
    cs, ev = set(), set()
    for aid, acc in (('theme', cs), ('theme_eve', ev)):
        ag = A.BY_ID[aid]
        for T in ag['grid']['T']:
            acc |= {c for c, _ in A.theme_picks(X, d, dict(T=T, N=max(ag['grid']['N'])))}
    cs |= {c['code'] for c in ((X.snap.get(d) or {}).get('stocks') or [])[:max(A.BY_ID['stocks']['grid']['N'])]}
    if 'stockpat' in A.BY_ID:                                                     # 종목 패턴(2026-12-09): 그날 살 수 있었던 상위 종목
        cs |= {c for c, _ in ((getattr(X, 'stockpat', None) or {}).get(d) or {}).get('picks', [])[:max(A.BY_ID['stockpat']['grid']['N'])]}
    if 'fo_stk' in A.BY_ID:                                                       # R-34(2026-12-11): 야간선물이 가장 낮은 기준 이상 오른 날의 3종목(지난 날도 채움)
        v = (X.feat.get(d) or {}).get('night')
        if v is not None and v == v and v >= min(A.BY_ID['fo_stk']['grid']['th']):
            cs |= {c for c, _ in A.FO_STK}
    if 'a10_sam_close' in A.BY_ID and d >= A.A10_FROM: cs.add(A.A10_TGT['sam'][0][4:])   # 10시 이후 선물(2026-12-26): 삼성전자는 신호가 난 날마다 살 수 있으므로 매일 받는다
    return sorted(cs), sorted(ev)


def sfut_codes(d):
    """그날 받을 주식선물 월물 코드(10시 이후 선물, 2026-12-26). 최근월물 = 만기(둘째 목요일)가 그날 이후인 가장 가까운 달, 코드 = 머리 + 연도 끝자리 + 월 두 자리(예: A11701 = 삼성전자 2027-01).
    만기 주(만기일 닷새 전부터)에는 다음 달 것도 함께 받는다 — 만기일이 휴장으로 당겨지는 해에도 빠지지 않게. 그날 가장 많이 거래된 월물을 계산이 고른다(core.sfut_day)."""
    from datetime import date as _date
    y, m, dd = int(d[:4]), int(d[5:7]), int(d[8:10]); out = []
    for pre, _ in SFUT.values():
        e = second_thu(y, m); e = e if isinstance(e, _date) else _date(y, m, int(e))
        ms = [(y, m)] if _date(y, m, dd) <= e else []
        if not ms or (e - _date(y, m, dd)).days <= 5: ms.append((y + (m == 12), m % 12 + 1))
        out += [f'{pre}{yy % 10}{mm:02d}' for yy, mm in ms]
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--bars', required=True); ap.add_argument('--pdata', required=True); ap.add_argument('--theme', default=None)
    ap.add_argument('--days', type=int, default=400, help='가까운 날부터 며칠을 볼지(이미 받은 날·종목은 건너뜀)'); ap.add_argument('--max-min', type=float, default=45); ap.add_argument('--gap', type=float, default=0.3)
    ap.add_argument('--branch', default='paper-data'); a = ap.parse_args()
    k = KIS(gap=a.gap)
    if not k.ok(): print('KIS 키 없음 — 분봉 받기 건너뜀'); return 0
    X = Data(a.bars, a.pdata, None, a.theme)
    now = datetime.now(KST); today = now.date().isoformat(); hm = now.hour * 100 + now.minute
    B = os.path.join(a.pdata, 'bars'); os.makedirs(B, exist_ok=True); sp = os.path.join(B, 'state.json')
    try: S = json.load(open(sp))
    except Exception: S = {}
    S.setdefault('etfx', {}); S.setdefault('stk', {}); S.setdefault('stkn', {}); S.setdefault('sfut', {}); S.setdefault('empty', {})
    days = [d for d in X.dates[::-1][:a.days] if d < today or hm >= 1535]
    buf = {'etfx': [], 'stk': [], 'stkn': [], 'sfut': []}; t0 = time.time(); last_commit = time.time(); got = {'etfx': 0, 'stk': 0, 'stkn': 0, 'sfut': 0}; fails = 0

    def flush():
        for kd in buf:
            if not buf[kd]: continue
            df = pd.DataFrame(buf[kd], columns=['date', 'code', 'time', 'o', 'h', 'l', 'c', 'v']); buf[kd] = []
            for ym, g in df.groupby(df['date'].str[:7]):
                p = os.path.join(B, kd, f'{ym}.csv.gz'); os.makedirs(os.path.dirname(p), exist_ok=True)
                if os.path.exists(p): g = pd.concat([pd.read_csv(p, dtype={'code': str, 'time': str}), g]).drop_duplicates(['date', 'code', 'time'], keep='last')
                g.sort_values(['date', 'code', 'time']).to_csv(p, index=False, compression={'method': 'gzip', 'mtime': 0})
        json.dump(S, open(sp, 'w'), indent=0, sort_keys=True)

    def commit(msg):
        flush(); git(a.pdata, 'add', '-A', 'bars')
        if git(a.pdata, 'diff', '--cached', '--quiet').returncode == 0: return
        git(a.pdata, 'commit', '-q', '-m', msg)
        for _ in range(4):
            if git(a.pdata, 'pull', '-q', '--rebase', 'origin', a.branch).returncode == 0 and git(a.pdata, 'push', '-q', 'origin', f'HEAD:{a.branch}').returncode == 0: return
            time.sleep(8)
        print('올리기 실패:', msg, flush=True)

    def fetch(kd, d, code):
        nonlocal fails
        key = f'{kd}:{d}:{code}'
        if S['empty'].get(key, 0) >= 2: return
        if kd == 'stkn': rows = stock_bars(k, code, d.replace('-', ''), 'UN', '200000', '080000', maxcalls=8)      # KRX+NXT 통합(08:00~20:00)
        elif kd == 'sfut': rows = fut_bars(k, code, d.replace('-', ''), 'JF', '154500', '084500')              # 주식선물 주간(08:45~15:45)
        else: rows = stock_bars(k, code, d.replace('-', ''), 'J', '153900', '090000')           # 15:39 까지 묻는다(2026-12-26): 마감 동시호가가 2분 늦게 끝난 날(15:32 — 2026-11-30 삼성전자·SK하이닉스, 옵션 만기일에 잦음)의 마감 봉도 받게. 평소에는 15:30 까지와 똑같은 봉이 온다(시험 reach/closeprobe.py, 호출 수 같음)
        if rows is None: fails += 1; print(f'{d} {code} 받기 실패(다음에 다시)', flush=True); return
        if not rows: S['empty'][key] = S['empty'].get(key, 0) + 1; return
        buf[kd] += [(d, code, *b) for b in rows]; S[kd].setdefault(d, [])
        if code not in S[kd][d]: S[kd][d].append(code)
        got[kd] += 1

    for i, d in enumerate(days):                                # 가까운 날부터 옛날로
        if time.time() - t0 > a.max_min * 60: print('시간 한도 — 다음 실행에서 이어 받음', flush=True); break
        for code, _ in LEVX.values():
            if code not in S['etfx'].get(d, []): fetch('etfx', d, code)
        day_codes, eve_codes = want_stocks(X, d)
        for code in day_codes:
            if code not in S['stk'].get(d, []): fetch('stk', d, code)
        for code in eve_codes:
            if code not in S['stkn'].get(d, []): fetch('stkn', d, code)
        if 'a10_sf_close' in A.BY_ID and d >= A.A10_FROM:
            for code in sfut_codes(d):
                if code not in S['sfut'].get(d, []): fetch('sfut', d, code)
        if i < 2 or i % 20 == 0: print(f"{d}: 레버리지·인버스 {len(S['etfx'].get(d, []))}종목 · 종목 {len(S['stk'].get(d, []))}개 | 호출 {k.calls} 오류 {k.errors} {time.time() - t0:.0f}초", flush=True)
        if time.time() - last_commit > 600: commit(f'모의투자 분봉 받는 중 ~{d}'); last_commit = time.time()
    commit(f"모의투자 분봉 {today} (레버리지·인버스 {got['etfx']}건 · 종목 {got['stk']}건 · 저녁 통합 {got['stkn']}건 · 주식선물 {got['sfut']}건)")
    print(f"끝: 레버리지·인버스 {got['etfx']}건 · 종목 {got['stk']}건 · 저녁 통합 {got['stkn']}건 · 주식선물 {got['sfut']}건 · 실패 {fails} · 호출 {k.calls} · {time.time() - t0:.0f}초", flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())

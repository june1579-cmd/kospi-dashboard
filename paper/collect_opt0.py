# 모의투자 연구소 — 옵션 '그날 만기 계열' 1분봉 받기(2026-12-07). GitHub Actions 에서만 돌린다(한국투자 조회만, 주문 없음).
#   reach/bars.py 는 만기일에 '다음 계열'을 받는다(그날 만기 계열은 빠짐). 그런데 거래가 가장 많은 것은 만기일 당일 계열이다
#   (위클리 월요일·목요일, 월물 둘째 목요일 — 하루 80만~110만 계약). 그 계열의 1분봉을 따로 받아 paper-data 가지 bars/opt0 에 쌓는다.
#   받을 행사가: 그날 코스피200 저가−1% ~ 고가+1% 안, 가운데에서 가까운 순으로 20개까지(콜·풋 각각). 어느 시각이든 그때의 등가격 근처 값이 있게 하려는 것이고,
#   거래 판단에는 그 시각 전에 끝난 봉만 쓴다(paper/opt.py).
#   python paper/collect_opt0.py --pdata _pdata --deriv _deriv/deriv/data --max-min 25
import argparse, glob, json, os, re, subprocess, sys, time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from reach.kis import KIS
from reach.bars import fut_bars

KST = ZoneInfo('Asia/Seoul'); MAXK = 20


def git(cwd, *a): return subprocess.run(['git', *a], cwd=cwd, capture_output=True, text=True)


def nth_wd(y, m, wd, n):
    d = date(y, m, 1); d += timedelta(days=(wd - d.weekday()) % 7); return d + timedelta(days=7 * (n - 1))


def plan(deriv, hol):
    """날짜 → [(종류, 코드, 콜풋, 행사가)] — 그날이 만기일인 계열만"""
    def bday(d):
        while d.weekday() >= 5 or d.isoformat() in hol: d -= timedelta(days=1)
        return d
    kd = pd.read_csv(os.path.join(deriv, 'k200_long.csv'), encoding='utf-8-sig'); kd['date'] = kd['날짜'].astype(str).str[:10]
    kd = kd.drop_duplicates('date', keep='last').set_index('date').sort_index()
    # 2026-12-30: 저녁 19:18 한국투자 연결이 안 돼 k200_long 에 그날 줄이 없던 날(만기일) — 코스피 대시보드 수집 폴더의 코스피200 일별로 빈 날만 채운다(reach/model.py load 와 같은 예비)
    for f in sorted(glob.glob(os.path.join(ROOT, 'data', 'collect', 'dashboard_*', '04_코스피200_일별.csv')))[-3:]:
        try:
            k2 = pd.read_csv(f, encoding='utf-8-sig'); k2['date'] = k2['날짜'].astype(str).str[:10]; k2 = k2.drop_duplicates('date', keep='last').set_index('date')
            add = k2.index.difference(kd.index)
            if len(add): kd = pd.concat([kd, k2.loc[add]]).sort_index(); print('코스피200 고가·저가를 대시보드 수집 자료로 채운 날', list(add)[-5:], flush=True)
        except Exception as e: print('대시보드 수집 코스피200 읽기 실패', f, repr(e)[:80], flush=True)
    num = lambda c: pd.to_numeric(kd[c].astype(str).str.replace(',', ''), errors='coerce')
    H, L = num('고가'), num('저가'); out = {}

    def pick(ks, d):
        if d not in H.index or pd.isna(H[d]) or pd.isna(L[d]): return []
        ks = [k for k in ks if L[d] * 0.99 <= k <= H[d] * 1.01]
        return sorted(ks, key=lambda v: abs(v - (H[d] + L[d]) / 2))[:MAXK]
    for kind, fn, wd in (('wt', 'opt_chainwt_daily.csv.gz', 3), ('wm', 'opt_chainwm_daily.csv.gz', 0)):
        p = os.path.join(deriv, fn)
        if not os.path.exists(p): continue
        w = pd.read_csv(p, dtype=str, usecols=['날짜', 'ISU_CD', 'cp', 'exp', 'K']); w = w[w.ISU_CD.str[3].isin(['B', 'C'])]; w['K'] = pd.to_numeric(w['K'], errors='coerce')
        exp = {}
        for nm in w['exp'].unique():
            m = re.search(r'(\d{2})(\d{2})W(\d)', str(nm))
            if m: exp[nm] = bday(nth_wd(2000 + int(m[1]), int(m[2]), wd, int(m[3]))).isoformat()
        w['ed'] = w['exp'].map(exp); w = w[w['ed'] == w['날짜']]
        for d, g in w.groupby('날짜'):
            ks = pick(sorted(g.K.dropna().unique()), d); g = g[g.K.isin(ks)]
            out.setdefault(d, []).extend((kind, c[3:8] + 'W' + c[8:11], cp, float(K)) for c, cp, K in zip(g.ISU_CD, g.cp, g.K))
    p = os.path.join(deriv, 'opt_chainx_daily.csv.gz')
    if os.path.exists(p):
        x = pd.read_csv(p, dtype=str, usecols=['날짜', 'cp', 'ym', 'K']); x = x[x['날짜'] >= '2026-02-13']; x['K'] = pd.to_numeric(x['K'], errors='coerce')
        for d, g in x.groupby('날짜'):
            ym = d[:4] + d[5:7]
            if ym < '202603' or bday(nth_wd(int(ym[:4]), int(ym[4:]), 3, 2)).isoformat() != d: continue
            ks = pick(sorted(g[g.ym == ym].K.dropna().unique()), d)
            out.setdefault(d, []).extend(('m', ('B' if cp == 'C' else 'C') + '01' + ym[3] + ym[4:] + f'{int(K):03d}', cp, float(K)) for K in ks for cp in ('C', 'P') if K < 1000)   # 1000 이상은 순번 코드라 만들 수 없다
    # 2026-12-30: 고가·저가를 아직 모르는 날은 목록에서 뺀다 — 빈 목록으로 두면 '빈 응답'으로 세어 두 번이면 다시는 받지 않는다
    wait = sorted(d for d in out if d not in H.index or pd.isna(H[d]) or pd.isna(L[d]))
    if wait: print('코스피200 고가·저가가 아직 없어 다음에 받을 만기일', wait[-5:], flush=True)
    return {d: v for d, v in out.items() if d not in wait}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--pdata', required=True); ap.add_argument('--deriv', required=True); ap.add_argument('--days', type=int, default=400)
    ap.add_argument('--max-min', type=float, default=25); ap.add_argument('--gap', type=float, default=0.3); ap.add_argument('--branch', default='paper-data'); a = ap.parse_args()
    k = KIS(gap=a.gap)
    if not k.ok(): print('KIS 키 없음 — 옵션 만기일 계열 받기 건너뜀'); return 0
    hol = set(json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8'))['holidays'])
    try: P = plan(a.deriv, hol)
    except Exception as e: print('받을 목록 만들기 실패', repr(e)[:200]); return 0
    now = datetime.now(KST); today = now.date().isoformat(); hm = now.hour * 100 + now.minute
    lo = (now.date() - timedelta(days=a.days)).isoformat()
    B = os.path.join(a.pdata, 'bars'); os.makedirs(os.path.join(B, 'opt0'), exist_ok=True); sp = os.path.join(B, 'state_opt0.json')
    try: S = json.load(open(sp))
    except Exception: S = {}
    S.setdefault('done', {}); S.setdefault('empty', {})
    days = [d for d in sorted(P, reverse=True) if lo <= d and (d < today or (d == today and hm >= 1550)) and d not in S['done'] and S['empty'].get(d, 0) < 2]
    print('만기일 계열을 받을 날', len(days), '일(전체 만기일', len(P), '일 · 받은 날', len(S['done']), '일)', flush=True)
    buf, t0, last_commit, got, fails = [], time.time(), time.time(), 0, 0

    def flush():
        nonlocal buf
        if buf:
            df = pd.DataFrame(buf, columns=['date', 'code', 'time', 'o', 'h', 'l', 'c', 'v', 'cp', 'K', 'kind']); buf = []
            for ym, g in df.groupby(df['date'].str[:7]):
                p = os.path.join(B, 'opt0', f'{ym}.csv.gz')
                if os.path.exists(p): g = pd.concat([pd.read_csv(p, dtype={'code': str, 'time': str, 'cp': str, 'kind': str}), g]).drop_duplicates(['date', 'code', 'time'], keep='last')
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

    for i, d in enumerate(days):                                # 가까운 날부터 옛날로
        if time.time() - t0 > a.max_min * 60: print('시간 한도 — 다음 실행에서 이어 받음', flush=True); break
        rows, bad = [], 0
        for kind, code, cp, K in P[d]:
            r = fut_bars(k, code, d.replace('-', ''), 'O', '154500', '084500', maxcalls=5)
            if r is None: bad += 1; continue
            rows += [(d, code, *b, cp, K, kind) for b in r]
        if bad > 5: fails += 1; print(f'{d} 받기 실패 {bad}종목(다음에 다시)', flush=True); continue
        if not rows: S['empty'][d] = S['empty'].get(d, 0) + 1; continue
        buf += rows; S['done'][d] = len(rows); got += 1
        if i < 3 or i % 10 == 0: print(f"{d}: {len(P[d])}종목 {len(rows)}봉 | 호출 {k.calls} 오류 {k.errors} {time.time() - t0:.0f}초", flush=True)
        if time.time() - last_commit > 600: commit(f'옵션 만기일 계열 분봉 받는 중 ~{d}'); last_commit = time.time()
    commit(f'옵션 만기일 계열 분봉 {today} ({got}일)')
    print(f"끝: {got}일 · 실패 {fails} · 호출 {k.calls} · 받은 날 모두 {len(S['done'])}일 · {time.time() - t0:.0f}초", flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())

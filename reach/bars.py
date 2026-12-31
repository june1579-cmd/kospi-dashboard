# 새 판(08:10·08:50·10:00·13:00·14:50·15:40·20:10)용 과거 1분봉을 한국투자 API 에서 받아 reach-bars 가지에 쌓는다(2026-12-01).
# 한국투자는 1분봉을 약 1년치만 준다 → 매일 새 날을 더해 두면 이력이 계속 늘어난다.
#   fut : 코스피200 선물 최근월물 주간 1분봉(08:45~15:45)
#   etf : KODEX 200(069500) KRX 1분봉(09:00~15:30) — 코스피200 현물의 장중 모양(그날 지수 종가에 맞춰 지수로 환산해 씀)
#   n20 : 야간선물 18:00~20:07 (20:10판 입력) — 분기 만기일 저녁장은 다음 분기물(2026-12-08 U-1208-1)
#   futn: 분기 만기일에만 — 다음 분기물의 주간 15:00~15:45 (그날 야간 등락의 기준 값. n20 을 받을 때 함께 받는다, 따로 고르는 종류가 아님)
#   nxp : NXT 프리마켓 08:00~08:50, 대형주 30종목(reach/basket.json) (08:10판 입력·아침 NXT 목표)
#   owt·owm·om : 코스피200 옵션 위클리(목)·위클리(월)·월물 최근월, 전날 종가 근처 행사가 11개(콜·풋 각각)의 1분봉(2026-12-01 사용자 요청)
#        종목 코드: 위클리 = KRX 표준코드[3:8] + 'W' + 표준코드[8:11](예 KR4B09FN8102 → B09FNW810), 월물 = B/C + 01 + 연도 끝자리 + 월 + 행사가 정수 3자리.
#        새 코드 체계(위클리 2025-12-26~, 월물 2026년 3월물~)만 받아진다. 월물 행사가 1000 이상은 순번 코드라 과거분을 만들 수 없어 건너뛴다.
#   owtx·owmx·omx : 같은 옵션의 나머지 행사가 — 그날 코스피200 저가−1% ~ 고가+1% 안(종류마다 콜·풋 각 30개까지). 2026-12-01: 하루 폭이 4% 안팎이라
#        전날 종가 ±5칸만으로는 10시·13시에 등가격이 범위 밖인 날이 2/3 이었다 → 장중 어느 시각이든 등가격 근처 값이 있도록 넓힌다(특징은 그 시각 등가격 기준이라 미래 값은 들어가지 않음).
# 사용: python reach/bars.py --out _bars [--days 370] [--max-min 150]     키는 Secrets 이름으로만 읽는다.
import argparse, glob, gzip, json, os, subprocess, sys, time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from reach.kis import KIS, num

KST = ZoneInfo('Asia/Seoul')
Q = '/uapi/domestic-stock/v1/quotations/inquire-time-dailychartprice'
FQ = '/uapi/domestic-futureoption/v1/quotations/inquire-time-fuopchartprice'
# 코스피200 선물 월물 코드와 만기일(둘째 목요일). 25년 12월물까지 옛 코드, 26년 3월물부터 새 코드(kis/pc/collector.py 와 같음)
CONTRACTS = [('101W12', date(2025, 12, 11)), ('A01603', date(2026, 3, 12)), ('A01606', date(2026, 6, 11)), ('A01609', date(2026, 9, 10)), ('A01612', date(2026, 12, 10)),
             ('A01703', date(2027, 3, 11)), ('A01706', date(2027, 6, 10)), ('A01709', date(2027, 9, 9)), ('A01712', date(2027, 12, 9))]
KINDS = ('fut', 'etf', 'n20', 'nxp', 'owt', 'owm', 'om', 'owtx', 'owmx', 'omx', 'futn')   # futn 은 n20 과 함께만 받는다(U-1208-1)
OPT_X = 30                                                 # 넓힌 행사가(콜·풋 각각) 최대 개수
OPT_N = 5                                                  # 등가격 위아래 5개씩 = 11개


def front(d):
    for c, exp in CONTRACTS:
        if exp >= d: return c
    return None


def quarter_months(d0, n=3):
    """d0 날(같은 날 포함) 이후 만기인 코스피200 선물 분기 월물 n 개 → [(코드, 만기일)] (2026-12-10, 돈의 흐름 '쌓이는 월물' 칸).
    위 표를 먼저 쓰고, 표가 끝나면 둘째 목요일(휴장이면 앞 거래일, pkg/holidays_kr.json)·새 코드 A01{연도 끝자리}{월} 규칙으로 잇는다."""
    out = [(c, e) for c, e in CONTRACTS if e >= d0]
    if len(out) < n:
        try:
            hol = json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8')).get('holidays') or []
            hol = {(h if isinstance(h, str) else h.get('date', '')) for h in hol}
        except Exception:
            hol = set()
        last = out[-1][1] if out else CONTRACTS[-1][1]
        y, m = last.year, last.month
        while len(out) < n:
            m += 3
            if m > 12: y, m = y + 1, m - 12
            e = date(y, m, 1); e += timedelta(days=(3 - e.weekday()) % 7 + 7)
            while e.isoformat() in hol or e.weekday() >= 5: e -= timedelta(days=1)
            if e >= d0: out.append((f'A01{y % 10}{m:02d}', e))
    return out[:n]


def minus1(hh):
    t = int(hh[:2]) * 60 + int(hh[2:4]) - 1
    return f'{t // 60:02d}{t % 60:02d}00'


def stock_bars(k, code, ds, mkt, hi, lo, maxcalls=6):
    hh, rows = hi, {}
    for _ in range(maxcalls):
        r = k.get(Q, 'FHKST03010230', {'FID_COND_MRKT_DIV_CODE': mkt, 'FID_INPUT_ISCD': code, 'FID_INPUT_HOUR_1': hh, 'FID_INPUT_DATE_1': ds,
                                      'FID_PW_DATA_INCU_YN': 'N', 'FID_FAKE_TICK_INCU_YN': ''}, tries=8)
        if r.get('rt_cd') != '0': return None
        allr = [x for x in (r.get('output2') or []) if x.get('stck_cntg_hour')]
        out = [x for x in allr if x.get('stck_bsop_date') == ds]
        if not out: break
        for x in out: rows[x['stck_cntg_hour']] = x
        first = min(x['stck_cntg_hour'] for x in out)
        if first <= lo or len(out) < len(allr): break
        hh = minus1(first)
    return [(t, num(x.get('stck_oprc')), num(x.get('stck_hgpr')), num(x.get('stck_lwpr')), num(x.get('stck_prpr')), num(x.get('cntg_vol'))) for t, x in sorted(rows.items()) if t >= lo]


def fut_bars(k, code, ds, mkt, hi, lo, maxcalls=8):
    hh, rows = hi, {}
    for _ in range(maxcalls):
        r = k.get(FQ, 'FHKIF03020200', {'FID_COND_MRKT_DIV_CODE': mkt, 'FID_INPUT_ISCD': code, 'FID_HOUR_CLS_CODE': '60', 'FID_PW_DATA_INCU_YN': 'Y',
                                       'FID_FAKE_TICK_INCU_YN': 'N', 'FID_INPUT_DATE_1': ds, 'FID_INPUT_HOUR_1': hh}, tries=8)
        if r.get('rt_cd') != '0': return None
        allr = [x for x in (r.get('output2') or []) if x.get('stck_cntg_hour')]
        out = [x for x in allr if x.get('stck_bsop_date') == ds]
        if not out: break
        new = [x for x in out if x['stck_cntg_hour'] not in rows]
        for x in out: rows[x['stck_cntg_hour']] = x
        first = min(x['stck_cntg_hour'] for x in out)
        if first <= lo or len(out) < len(allr) or not new: break
        hh = minus1(first)
    return [(t, num(x.get('futs_oprc')), num(x.get('futs_hgpr')), num(x.get('futs_lwpr')), num(x.get('futs_prpr')), num(x.get('cntg_vol'))) for t, x in sorted(rows.items()) if t >= lo]


def second_thu(y, m):
    d = date(y, m, 1); d += timedelta(days=(3 - d.weekday()) % 7); return d + timedelta(days=7)


def _xks(allk, base, hl, d):
    """그날 저가−1% ~ 고가+1% 안의 행사가 중 기본 11개가 아닌 것(가운데 가까운 순 OPT_X 개)"""
    if hl is None or d not in hl.index: return []
    H, L = hl.loc[d, 'h'], hl.loc[d, 'l']
    if pd.isna(H) or pd.isna(L): return []
    ks = [x for x in allk if L * 0.99 <= x <= H * 1.01 and x not in base]
    return sorted(ks, key=lambda v: abs(v - (H + L) / 2))[:OPT_X]


def opt_plan(deriv, k200, hl=None):
    """날짜 → {종류: [(코드, 콜풋, 행사가)]}. 기준 = 전날 코스피200 종가에 가까운 행사가 11개(+ x 종류 = 그날 범위 안 나머지). 그날 상장 목록은 KRX 일별 옵션 자료(deriv-research)"""
    plan = {}
    prev = k200.shift(1)
    for kind, fn in (('owt', 'opt_chainwt_daily.csv.gz'), ('owm', 'opt_chainwm_daily.csv.gz')):
        p = os.path.join(deriv, fn)
        if not os.path.exists(p): continue
        w = pd.read_csv(p, dtype=str); w = w[w.ISU_CD.str[3].isin(['B', 'C'])]; w['K'] = pd.to_numeric(w['K'], errors='coerce')
        for d, g in w.groupby('날짜'):
            sp = prev.get(d)
            if sp is None or pd.isna(sp): continue
            g = g[g['exp'] == max(g['exp'])]                    # 그날 만기인 종목이 함께 있으면 다음 것
            ks = sorted(g.K.dropna().unique(), key=lambda x: abs(x - sp))[:2 * OPT_N + 1]; xk = _xks(sorted(g.K.dropna().unique()), ks, hl, d)
            g0 = g[g.K.isin(ks)]; g1 = g[g.K.isin(xk)]
            plan.setdefault(d, {})[kind] = [(c[3:8] + 'W' + c[8:11], cp, float(K)) for c, cp, K in zip(g0.ISU_CD, g0.cp, g0.K)]
            if len(g1): plan[d][kind + 'x'] = [(c[3:8] + 'W' + c[8:11], cp, float(K)) for c, cp, K in zip(g1.ISU_CD, g1.cp, g1.K)]
    p = os.path.join(deriv, 'opt_chainx_daily.csv.gz')
    if os.path.exists(p):
        x = pd.read_csv(p, dtype=str, usecols=['날짜', 'cp', 'ym', 'K']); x = x[x['날짜'] >= '2026-02-13']; x['K'] = pd.to_numeric(x['K'], errors='coerce')
        for d, g in x.groupby('날짜'):
            sp = prev.get(d); dd = date.fromisoformat(d)
            if sp is None or pd.isna(sp): continue
            yms = sorted(ym for ym in g.ym.unique() if ym >= '202603' and second_thu(int(ym[:4]), int(ym[4:])) > dd)
            if not yms: continue
            ym = yms[0]; gg = g[(g.ym == ym)]
            ks = sorted(gg.K.dropna().unique(), key=lambda v: abs(v - sp))[:2 * OPT_N + 1]; xk = _xks(sorted(gg.K.dropna().unique()), ks, hl, d)
            plan.setdefault(d, {})['om'] = [(('B' if cp == 'C' else 'C') + '01' + ym[3] + ym[4:] + f'{int(K):03d}', cp, float(K)) for K in ks for cp in ('C', 'P') if K < 1000]
            xx = [(('B' if cp == 'C' else 'C') + '01' + ym[3] + ym[4:] + f'{int(K):03d}', cp, float(K)) for K in xk for cp in ('C', 'P') if K < 1000]
            if xx: plan[d]['omx'] = xx
    return plan


def git(cwd, *a): return subprocess.run(['git', *a], cwd=cwd, capture_output=True, text=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', default='_bars'); ap.add_argument('--days', type=int, default=370); ap.add_argument('--max-min', type=float, default=150)
    ap.add_argument('--gap', type=float, default=0.13); ap.add_argument('--branch', default='reach-bars'); ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--kinds', default=','.join(KINDS)); ap.add_argument('--deriv', default=os.path.join(ROOT, '_deriv', 'deriv', 'data')); a = ap.parse_args()
    want = [x for x in a.kinds.split(',') if x in KINDS]
    k = KIS(gap=a.gap)
    if not k.ok(): print('KIS 키 없음'); return 1
    now = datetime.now(KST); today = now.date(); hm = now.hour * 100 + now.minute
    hol = set(json.load(open(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), encoding='utf-8'))['holidays'])
    basket = json.load(open(os.path.join(ROOT, 'reach', 'basket.json'), encoding='utf-8'))['stocks']
    OP = {}
    if any(x.startswith('o') for x in want):
        try:
            kd = pd.read_csv(os.path.join(a.deriv, 'k200_long.csv'), encoding='utf-8-sig'); kd['date'] = kd['날짜'].astype(str).str[:10]
            kd = kd.drop_duplicates('date', keep='last').set_index('date').sort_index()
            # 2026-12-30 업그레이드 요청 U-1230-6: 저녁 수집이 늦어 k200_long 에 그날 줄이 없으면 그날 옵션을 통째로 건너뛰던 것 — 코스피 대시보드 수집 폴더의 코스피200 일별로 빈 날만 채운다(있는 날은 그대로, reach/model.py load · paper/collect_opt0.py plan 과 같은 예비)
            for f in sorted(glob.glob(os.path.join(ROOT, 'data', 'collect', 'dashboard_*', '04_코스피200_일별.csv')))[-3:]:
                try:
                    k2 = pd.read_csv(f, encoding='utf-8-sig'); k2['date'] = k2['날짜'].astype(str).str[:10]; k2 = k2.drop_duplicates('date', keep='last').set_index('date')
                    add = k2.index.difference(kd.index)
                    if len(add): kd = pd.concat([kd, k2.loc[add]]).sort_index(); print('코스피200 일별을 대시보드 수집 자료로 채운 날', list(add)[-5:], flush=True)
                except Exception as e: print('대시보드 수집 코스피200 읽기 실패', f, repr(e)[:80], flush=True)
            nm_ = lambda c: pd.to_numeric(kd[c].astype(str).str.replace(',', ''), errors='coerce')
            OP = opt_plan(a.deriv, nm_('종가'), pd.DataFrame({'h': nm_('고가'), 'l': nm_('저가')}))
            print('옵션 받을 날', len(OP), '일 ·', {kk: sum(1 for v in OP.values() if kk in v) for kk in ('owt', 'owm', 'om', 'owtx', 'owmx', 'omx')},
                  '· 넓힌 행사가 평균', {kk: round(sum(len(v.get(kk, [])) for v in OP.values()) / max(1, sum(1 for v in OP.values() if kk in v)), 1) for kk in ('owtx', 'owmx', 'omx')}, flush=True)
        except Exception as e: print('옵션 목록 만들기 실패', repr(e)[:160], flush=True)
    B = os.path.join(a.out, 'bars'); os.makedirs(B, exist_ok=True); sp = os.path.join(B, 'state.json')
    try: S = json.load(open(sp))
    except Exception: S = {}
    for kd in KINDS: S.setdefault(kd, {})                      # {날짜: 행 수}  (0 = 빈 응답 횟수는 empty 에)
    S.setdefault('empty', {})
    days = [today - timedelta(days=i) for i in range(a.days + 1)]
    days = [d for d in days if d.weekday() < 5 and d.isoformat() not in hol]
    ready = {'fut': lambda d: d < today or hm >= 1550, 'etf': lambda d: d < today or hm >= 1535, 'n20': lambda d: d < today or hm >= 2008, 'nxp': lambda d: d < today or hm >= 855}
    ready['futn'] = lambda d: False                           # 따로 받지 않는다(n20 이 만기일에 함께 받음, U-1208-1)
    for kd in ('owt', 'owm', 'om', 'owtx', 'owmx', 'omx'): ready[kd] = (lambda kd_: lambda d: (d < today or hm >= 1550) and kd_ in OP.get(d.isoformat(), {}))(kd)
    buf = {kd: [] for kd in KINDS}; meta = {}; t0 = time.time(); last_commit = time.time(); got = {kd: 0 for kd in KINDS}; fails = 0

    def flush():
        for kd in KINDS:
            if not buf[kd]: continue
            df = pd.DataFrame(buf[kd], columns=['date', 'code', 'time', 'o', 'h', 'l', 'c', 'v']); buf[kd] = []
            if kd.startswith('o'): df['cp'] = df.code.map(lambda c: meta.get(c, ('', None))[0]); df['K'] = df.code.map(lambda c: meta.get(c, ('', None))[1])
            for ym, g in df.groupby(df['date'].str[:7]):
                p = os.path.join(B, kd, f'{ym}.csv.gz'); os.makedirs(os.path.dirname(p), exist_ok=True)
                if os.path.exists(p): g = pd.concat([pd.read_csv(p, dtype={'code': str, 'time': str}), g]).drop_duplicates(['date', 'code', 'time'], keep='last')
                g.sort_values(['date', 'code', 'time']).to_csv(p, index=False, compression={'method': 'gzip', 'mtime': 0})
        json.dump(S, open(sp, 'w'), indent=0, sort_keys=True)

    def commit(msg):
        flush(); git(a.out, 'add', '-A', 'bars')
        if git(a.out, 'diff', '--cached', '--quiet').returncode == 0: return
        git(a.out, 'commit', '-q', '-m', msg)
        for _ in range(4):
            if git(a.out, 'pull', '-q', '--rebase', 'origin', a.branch).returncode == 0 and git(a.out, 'push', '-q', 'origin', f'HEAD:{a.branch}').returncode == 0: return
            time.sleep(8)
        print('올리기 실패:', msg, flush=True)

    n_day = 0
    for d in days:                                             # 가까운 날부터 옛날로
        iso, ds = d.isoformat(), d.strftime('%Y%m%d'); todo = [kd for kd in want if iso not in S[kd] and S['empty'].get(f'{kd}:{iso}', 0) < 2 and ready[kd](d)]
        if not todo: continue
        if time.time() - t0 > a.max_min * 60: print('시간 한도 — 다음 실행에서 이어 받음', flush=True); break
        if a.limit and n_day >= a.limit: break
        n_day += 1; fc = front(d)
        for kd in todo:
            if kd == 'fut': res = {fc: fut_bars(k, fc, ds, 'F', '154500', '084500')} if fc else {}
            elif kd == 'etf': res = {'069500': stock_bars(k, '069500', ds, 'J', '153000', '090000')}
            elif kd == 'n20':
                # 2026-12-08 업그레이드 요청 U-1208-1: 분기 만기일 저녁장은 그날 낮에 끝난 월물이 아니라 다음 분기물(kis/night.py · reach/live.py 와 같게)
                nc = front(d + timedelta(days=1)); xb = None
                res = {nc: fut_bars(k, nc, ds, 'CM', '200700', '180000', maxcalls=2)} if nc else {}
                if nc and nc != fc and res.get(nc):               # 만기일: 같은 월물의 주간 끝 값(야간 등락의 기준)이 있어야 쓸 수 있다
                    xb = fut_bars(k, nc, ds, 'F', '154500', '150000', maxcalls=2)
                    if not xb: res = {nc: None}                   # 기준을 못 받았으면 이번에는 두지 않고 다음에 다시
                    else: buf['futn'] += [(iso, nc, *b) for b in xb]; S['futn'][iso] = len(xb)
            elif kd == 'nxp': res = {s['code']: stock_bars(k, s['code'], ds, 'NX', '085000', '080000', maxcalls=1) for s in basket if not k.dead}
            else:
                res = {}
                for c, cp, K in OP[iso][kd]:
                    if k.dead: break
                    meta[c] = (cp, K); res[c] = fut_bars(k, c, ds, 'O', '154500', '084500', maxcalls=5)
            # 2026-12-31 수리: 못 붙는 러너(reach/kis.py dead 표시 — 약 10분 내내 대부분 연결 오류)가 200분 제한까지 되풀이하던 것(실행 52924613769) → 이 묶음은 버리고(덜 받은 날을 '받음'으로 적지 않게) 멈춤
            if k.dead: break
            if any(v is None for v in res.values()):
                fails += 1; print(f'{iso} {kd} 받기 실패(다음에 다시)', flush=True)
                if kd in ('fut', 'etf', 'n20') or sum(v is None for v in res.values()) > 5: continue
            rows = [(iso, c, *b) for c, v in res.items() for b in (v or [])]
            if not rows:
                S['empty'][f'{kd}:{iso}'] = S['empty'].get(f'{kd}:{iso}', 0) + 1; continue
            buf[kd] += rows; S[kd][iso] = len(rows); got[kd] += 1
        if k.dead: break
        if n_day <= 2 or n_day % 20 == 0: print(f'{iso}: ' + ' · '.join(f'{kd} {S[kd].get(iso, "-")}' for kd in KINDS) + f' | 호출 {k.calls} 오류 {k.errors} {time.time() - t0:.0f}초', flush=True)
        if time.time() - last_commit > 600: commit(f'1분봉 받는 중 ~{iso}'); last_commit = time.time()
    commit(f'1분봉 {today} ({", ".join(f"{kd} {got[kd]}일" for kd in KINDS)})')
    print('끝:', got, '· 실패', fails, '· 호출', k.calls, '· 오류', k.errors, '· 쌓인 날', {kd: len(S[kd]) for kd in KINDS}, flush=True)
    if k.dead: print('::error::이 러너가 한국투자에 붙지 못해 1분봉 받기를 멈춤 — 받은 데까지 저장함, 다시 돌리면(새 러너) 이어 받음', flush=True); return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())

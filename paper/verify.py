# 모의투자 연구소 — 자료·체결가 따로 대조(2026-12-05 사용자 지시 "로그인이 필요 없도록"). GitHub Actions(paper 워크플로)에서만 돌린다.
#   그 전에는 Claude 예약 작업이 PlayMCP(로그인 필요)로 하던 일을 GitHub 로 옮기고, 한국투자와 출처가 다른 KRX 자료와의 대조를 더했다.
#   ① 선물 1분봉  ↔ KRX 일별(deriv-research 가지 fut_front_daily.csv — 2026-12-07부터 KRX 공개 API 확정값) — 출처가 다름
#   ② KODEX 레버리지 1분봉 ↔ KRX ETF 일별(코스피 대시보드 수집 폴더 04_ETF시세_122630)          — 출처가 다름
#   ③ KODEX 200·레버리지·인버스·인버스2X·종목 1분봉 ↔ 한국투자 일별 시세(조회만)                 — 같은 출처, 읽기·저장 실수를 잡음
#   ④ 실전 장부와 마지막 거래일의 모든 진입가·청산가가 그날 저가~고가 안인가
#   결과: docs/paper/data/verify.json(웹판 '자료 대조' 칸). 카카오톡은 보내지 않는다 — 연구소 계열 알림은 "전보다 나은 결과가 나올 때만"(사용자 규칙).
#     (2026-12-05 첫 실행에서 이 대조가 스스로 틀려 잘못된 알림 1건이 나갔다: ETF 분배금 수정주가·시간외 종가를 어긋남으로 셌음 → 아래 두 규칙으로 고치고 알림을 뺐다)
#   읽는 법 두 가지:
#     · 수정주가: 한국투자 지난 분봉은 ETF 분배금만큼 낮춰진 값(수정주가)으로 온다. 그래서 그날 시가·고가·저가가 일별(원주가)과 '같은 배율'로만 다르면 어긋남이 아니다(하루 안 수익률은 같음).
#     · 마지막 거래일의 종가: 일별 종가에 시간외 단일가가 섞여 오므로 견주지 않는다(다음 날부터 견줌).
#   python paper/verify.py --bars _bars/bars --pdata _pdata --deriv _deriv/deriv/data
import argparse, csv, glob, json, os, sys, time
from datetime import datetime, timedelta, timezone
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from paper.core import tick_etf, tick_stock

OUT = os.path.join(ROOT, 'docs', 'paper', 'data', 'verify.json')
kst = lambda: datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=9)
LATE = set(); FACT = {}       # FACT[(날짜, 종목)] = 분봉 ÷ 일별 원주가 배율(수정주가인 날만)
ETFS = {'069500': 'KODEX 200', '122630': 'KODEX 레버리지', '114800': 'KODEX 인버스', '252670': 'KODEX 200선물인버스2X'}
NONET = []      # 이 러너가 한국투자에 못 붙었으면 한 칸(2026-12-30)
num = lambda v: pd.to_numeric(pd.Series(v).astype(str).str.replace(',', ''), errors='coerce').to_numpy()


def rd(base, kind):
    fs = sorted(glob.glob(os.path.join(base, kind, '*.csv.gz'))) if base else []
    if not fs: return pd.DataFrame(columns=['date', 'code', 'time', 'o', 'h', 'l', 'c'])
    return pd.concat([pd.read_csv(f, dtype={'code': str, 'time': str}) for f in fs], ignore_index=True)


def ohlc(df):
    """1분봉 → (날짜, 종목)별 시가·고가·저가·마지막 값·마지막 봉 시각"""
    if not len(df): return {}
    df = df.sort_values(['date', 'code', 'time']); g = df.groupby(['date', 'code'])
    r = pd.DataFrame({'o': g['o'].first(), 'h': g['h'].max(), 'l': g['l'].min(), 'c': g['c'].last(), 't': g['time'].last(), 't0': g['time'].first(), 'n': g.size()})
    return {k: v for k, v in r.to_dict('index').items()}


def kis_daily(k, code, d1, d2, adj='1'):
    """한국투자 일별 시세(원주가) — {날짜: (시가, 고가, 저가, 종가)}. 한 번에 100줄이라 창을 나눠 받는다"""
    from reach.kis import num as n_
    out = {}; e = datetime.fromisoformat(d2); s0 = datetime.fromisoformat(d1)
    while e >= s0:
        s = max(s0, e - timedelta(days=130))
        r = k.get('/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice', 'FHKST03010100',
                  {'FID_COND_MRKT_DIV_CODE': 'J', 'FID_INPUT_ISCD': code, 'FID_INPUT_DATE_1': s.strftime('%Y%m%d'), 'FID_INPUT_DATE_2': e.strftime('%Y%m%d'), 'FID_PERIOD_DIV_CODE': 'D', 'FID_ORG_ADJ_PRC': adj}, tries=4)
        if r.get('rt_cd') != '0': return None
        for x in r.get('output2') or []:
            d = x.get('stck_bsop_date')
            if d and n_(x.get('stck_oprc')): out[f'{d[:4]}-{d[4:6]}-{d[6:]}'] = (n_(x['stck_oprc']), n_(x['stck_hgpr']), n_(x['stck_lwpr']), n_(x['stck_clpr']))
        e = s - timedelta(days=1)
    return out


def cmp_day(b, day, tol, name, last=False):
    """분봉 요약 b 와 일별 (시가, 고가, 저가, 종가) 대조 → 어긋난 까닭(없으면 None).
    분봉이 종가 단일가(15:30) 전에 끝난 날은 일별 고가·저가가 종가만큼 더 넓을 수 있다. last = 마지막 거래일(종가는 견주지 않음)."""
    o, h, l, c = day; full = b['t'] >= '153000' and not last
    if abs(b['o'] - o) > tol: return f"{name} 시가 분봉 {b['o']:g} / 일별 {o:g}"
    if b.get('t0', '0') >= '093000':                       # 늦게 연 날(수능일·새해 첫 거래일): 분봉이 평소 시간대만 받아 장 끝부분이 없다 — 시가와 범위 안인지만 본다
        LATE.add(b.get('d', ''))
        return None if (b['h'] <= h + tol and b['l'] >= l - tol) else f"{name} 범위 밖 분봉 {b['l']:g}~{b['h']:g} / 일별 {l:g}~{h:g}"
    hi = b['h'] if full else max(b['h'], c); lo = b['l'] if full else min(b['l'], c)
    if abs(hi - h) > tol and not (last and b['h'] <= h + tol): return f"{name} 고가 분봉 {hi:g} / 일별 {h:g}"
    if abs(lo - l) > tol and not (last and b['l'] >= l - tol): return f"{name} 저가 분봉 {lo:g} / 일별 {l:g}"
    if full and abs(b['c'] - c) > tol: return f"{name} 종가 분봉 {b['c']:g} / 일별 {c:g}"
    return None


def cmp_any(b, raw, adj, tol, name, last=False, wide=False):
    """원주가 일별과 같으면 통과. 아니면 수정주가 일별과 견주고, 그것도 아니면 '그날 값 전체가 같은 배율로만 다른지'(수정주가 배율) 본다.
    → (어긋난 까닭 또는 None, 배율 또는 None)"""
    r = cmp_day(b, raw, tol, name, last)
    if r is None: return None, None
    if adj and cmp_day(b, adj, tol, name, last) is None: return None, round(adj[0] / raw[0], 5) if raw[0] else None
    o, h, l, c = raw
    if o and h and l:
        f = b['o'] / o; full = b['t'] >= '153000' and not last; late = b.get('t0', '0') >= '093000'
        if abs(f - 1) < 0.05 or (wide and 0.1 < f < 10):                       # 분배금·권리 수정은 몇 % 안 · 종목(wide)은 무상증자·액면분할도(2026-12-09: 알테오젠 30% 무상증자 → 지난 분봉 배율 0.769 가 어긋남 16건으로 잡혔음)
            sc = lambda v: v * f; t2 = max(tol, o * 0.0003)                      # 배율을 곱한 뒤 반올림 차이만큼 여유
            if late: ok = b['h'] <= sc(h) + t2 and b['l'] >= sc(l) - t2
            else:
                hi = b['h'] if full else max(b['h'], sc(c)); lo = b['l'] if full else min(b['l'], sc(c))
                ok = abs(hi - sc(h)) <= t2 and abs(lo - sc(l)) <= t2 and (not full or abs(b['c'] - sc(c)) <= t2)
            if ok: return None, round(f, 5)
    return r, None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--bars', required=True); ap.add_argument('--pdata', default=None); ap.add_argument('--deriv', default=None); a = ap.parse_args()
    t0 = time.time(); checks = []
    etf = rd(a.bars, 'etf'); fut = rd(a.bars, 'fut'); pb = os.path.join(a.pdata, 'bars') if a.pdata else None
    etfx = rd(pb, 'etfx'); stk = rd(pb, 'stk'); E = ohlc(pd.concat([etf, etfx], ignore_index=True)); SK = ohlc(stk)
    dates = sorted(etf['date'].unique()); d1, d2 = dates[0], dates[-1]
    daily = {}                                                                   # (날짜, 종목) → 일별 값(대조 ④ 에도 씀)

    def add(name, src, n, bad, skip=0, note=''):
        checks.append(dict(name=name, src=src, n=n, bad=len(bad), skipped=skip, examples=bad[:5], note=note))
        print(f"{name}: {n}건 · 어긋남 {len(bad)} · 건너뜀 {skip} {note}", flush=True)

    # ① 선물 ↔ KRX
    try:
        fr = pd.read_csv(os.path.join(a.deriv, 'fut_front_daily.csv'), encoding='utf-8-sig', dtype=str); fd = fr[fr['TRD_DD'].str.contains('주간')].copy()
        if '원본' in fd: fd = fd[~fd['원본'].fillna('').str.startswith('한국투자')]   # 2026-12-07: 그날 저녁 한국투자 임시 줄은 1분봉과 같은 출처라 대조에서 뺌(다음 날 KRX 공개 API 확정값으로 바뀐 뒤 대조)
        fd['date'] = fd['TRD_DD'].str[:10].str.replace('/', '-'); fd = fd.drop_duplicates('date', keep='last').set_index('date')
        for c_ in ('TDD_OPNPRC', 'TDD_HGPRC', 'TDD_LWPRC', 'TDD_CLSPRC'): fd[c_] = num(fd[c_])
        fd['ym'] = fd['ISU_NM'].astype(str).str.extract(r'(\d{6})')[0]
        bad, n, skip = [], 0, 0
        for d, g in fut.groupby('date'):
            if d not in fd.index: skip += 1; continue
            code = g.groupby('code')['v'].sum().idxmax(); g = g[g['code'] == code].sort_values('time'); k_ = fd.loc[d]
            ym = ('2025' + code[-2:]) if code.startswith('101') else f"202{code[3]}{code[4:6]}"
            if str(k_['ym']) != ym: skip += 1; continue                           # 월물이 바뀌는 날: 두 자료의 근월물이 다를 수 있다
            b = dict(o=float(g['o'].iloc[0]), h=float(g['h'].max()), l=float(g['l'].min()), c=float(g['c'].iloc[-1]), t=g['time'].iloc[-1] if g['time'].iloc[-1] < '154500' else '153000',
                     t0='093000' if g['time'].iloc[0] >= '091500' else '0', d=d)
            n += 1; daily[d, 'FUT'] = (k_['TDD_OPNPRC'], k_['TDD_HGPRC'], k_['TDD_LWPRC'], k_['TDD_CLSPRC'])
            r = cmp_day(b, daily[d, 'FUT'], 0.051, '선물')
            if r: bad.append(f'{d} {r}')
        add('선물 1분봉 ↔ KRX 일별', 'KRX 정보데이터시스템·KRX 공개 API(출처 다름)', n, bad, skip)
    except Exception as e: add('선물 1분봉 ↔ KRX 일별', 'KRX 정보데이터시스템', 0, [], note='확인 불가 — ' + repr(e)[:80])
    # ② KODEX 레버리지 ↔ KRX
    try:
        K = {}
        for f in sorted(glob.glob(os.path.join(ROOT, 'data', 'collect', 'dashboard_*', '04_ETF시세_122630*.csv'))):
            x = pd.read_csv(f, encoding='utf-8-sig')
            for r in x.to_dict('records'): K[str(r['날짜'])[:10]] = (float(r['시가']), float(r['고가']), float(r['저가']), float(r['종가']))
        bad, n = [], 0
        for d, v in sorted(K.items()):
            b = E.get((d, '122630'))
            if not b: continue
            n += 1; r = cmp_day(dict(b, d=d), v, 0.5, 'KODEX 레버리지')
            if r: bad.append(f'{d} {r}')
        add('KODEX 레버리지 1분봉 ↔ KRX 일별', 'KRX ETF 시세(출처 다름)', n, bad, note='' if n else '확인 불가 — KRX 수집 파일 없음')
    except Exception as e: add('KODEX 레버리지 1분봉 ↔ KRX 일별', 'KRX ETF 시세', 0, [], note='확인 불가 — ' + repr(e)[:80])
    # ③ ETF·종목 ↔ 한국투자 일별
    try:
        from reach.kis import KIS
        k = KIS(gap=0.25)
        if not k.ok(): raise RuntimeError('KIS 키 없음')
        # 2026-12-30: 분봉 받기 없이(collect=no) 부른 실행은 앞의 연결 확인·넘기기를 거치지 않아, 한국투자에 못 붙는 러너면 종목마다 1분씩 기다리며 저장 단계까지 막았다(52752613038) — 연결만 먼저 본다(TCP, 조회·토큰 없음)
        from reach import netcheck
        if not (netcheck.check('openapi.koreainvestment.com', 9443, 1, timeout=4.0) if netcheck.cloud() == 'AWS' else netcheck.check('openapi.koreainvestment.com', 9443, 4))[0]: NONET.append(1); raise RuntimeError('이 러너가 한국투자에 연결되지 않음')
        bad, n, fail, adjn, fac = [], 0, 0, 0, {}
        for code, nm in ETFS.items():
            dd = kis_daily(k, code, d1, d2); da = kis_daily(k, code, d1, d2, adj='0') or {}
            if dd is None: fail += 1; continue
            for d in dates:
                b = E.get((d, code))
                if not b or d not in dd: continue
                n += 1; daily[d, code] = dd[d]; r, f_ = cmp_any(dict(b, d=d), dd[d], da.get(d), 0.01, nm, last=d == d2)
                if r: bad.append(f'{d} {r}')
                elif f_ and abs(f_ - 1) > 1e-4: adjn += 1; fac.setdefault(nm, set()).add(round(f_, 3)); FACT[d, code] = f_
        add('ETF 4종 1분봉 ↔ 한국투자 일별', '한국투자 일별 시세(같은 출처 — 읽기·저장 확인)', n, bad, fail,
            note=(f"분봉이 수정주가(분배금 반영)인 날 {adjn}건 — 그날 값이 같은 배율로만 달라 어긋남 아님: " + ' · '.join(f"{k_} 배율 {min(v)}~{max(v)}" for k_, v in fac.items())) if adjn else '')
        bad, n, fail, adjn = [], 0, 0, 0; by = {}
        for (d, code) in SK: by.setdefault(code, []).append(d)
        for code, ds in sorted(by.items()):
            dd = kis_daily(k, code, min(ds), max(ds))
            if dd is None: fail += 1; continue
            for d in ds:
                b = SK[d, code]
                if d not in dd or b['n'] < 60: continue
                n += 1; daily[d, code] = dd[d]; r, f_ = cmp_any(dict(b, d=d), dd[d], None, 0.01, code, last=d == d2, wide=True)
                if r: bad.append(f'{d} {r}')
                elif f_ and abs(f_ - 1) > 1e-4: adjn += 1; FACT[d, code] = f_
        add('종목 1분봉 ↔ 한국투자 일별', '한국투자 일별 시세(같은 출처 — 읽기·저장 확인)', n, bad, fail, note=f'분봉이 수정주가인 날 {adjn}건(같은 배율로만 다름)' if adjn else '')
    except Exception as e: add('ETF·종목 1분봉 ↔ 한국투자 일별', '한국투자 일별 시세', 0, [], note='확인 불가 — ' + repr(e)[:80])
    # ④ 체결가가 그날 저가~고가 안인가(실전 장부 + 마지막 거래일의 거래)
    try:
        rows = []
        lp = os.path.join(ROOT, 'paper', 'ledger', 'live.csv')
        if os.path.exists(lp): rows += [dict(date=r['date'], inst=r['inst'], px=[float(r['px_in']), float(r['px_out'])], who=r['agent']) for r in csv.DictReader(open(lp, encoding='utf-8'))]
        pj = json.load(open(os.path.join(ROOT, 'docs', 'paper', 'data', 'paper.json'), encoding='utf-8'))
        nm2 = {v: k_ for k_, v in ETFS.items()}
        for t in pj.get('today', []):
            inst = 'FUT' if t['name'] == '코스피200 선물' else nm2.get(t['name'])
            if inst: rows.append(dict(date=t['date'], inst=inst, px=[float(t['px_in']), float(t['px_out'])], who=t['agent']))
        key = {'K200': '069500', 'LEV': '122630', 'INV': '114800', 'INV2': '252670', 'FUT': 'FUT'}
        bad, n, skip = [], 0, 0
        for r in rows:
            code = key.get(r['inst'], r['inst'][4:] if r['inst'].startswith('STK:') else r['inst'])
            dv = daily.get((r['date'], code))
            if not dv: skip += 1; continue
            f_ = FACT.get((r['date'], code), 1.0); lo, hi = dv[2] * f_, dv[1] * f_; tk = 0.05 if code == 'FUT' else (tick_etf(lo) if code in ETFS else tick_stock(lo)); tk += lo * 0.0003 * (f_ != 1.0)
            n += 1
            for px in r['px']:
                if px < lo - tk - 1e-6 or px > hi + tk + 1e-6: bad.append(f"{r['date']} {r['who']} {code} 값 {px:g} · 그날 {lo:g}~{hi:g}"); break
        add('체결가가 그날 저가~고가 안', '위 일별 값(호가 1칸 여유)', n, bad, skip, note='야간선물·NXT 묶음·저녁 통합 시세는 견줄 일별 값이 없어 건너뜀')
    except Exception as e: add('체결가가 그날 저가~고가 안', '일별 값', 0, [], note='확인 불가 — ' + repr(e)[:80])

    tot = sum(c['bad'] for c in checks)
    res = dict(built=kst().strftime('%Y-%m-%d %H:%M KST'), ok=tot == 0, bad=tot, n=sum(c['n'] for c in checks), range=[d1, d2], checks=checks, took=round(time.time() - t0),
               late_days=sorted(x for x in LATE if x), late_note='늦게 연 날(수능일·새해 첫 거래일 등)은 분봉이 평소 시간대만 있어 장 끝부분이 빠져 있다 — 시가와 범위만 대조했다',
               last_note=f'마지막 거래일({d2})의 종가는 일별 값에 시간외 단일가가 섞여 오므로 견주지 않았다(다음 날부터 견줌)')
    if NONET:                                                 # 한국투자에 못 붙은 러너: 같은 거래일을 이미 온전히 대조한 결과가 있으면 그것을 둔다(확인 못 한 것으로 덮지 않음)
        try: old = json.load(open(OUT, encoding='utf-8'))
        except Exception: old = {}
        if (old.get('range') or [None, None])[1] == d2 and old.get('n', 0) > res['n'] and tot == 0: print(f"한국투자 연결 안 됨 — 같은 거래일({d2}) 앞 대조 {old['n']}건(만든 때 {old.get('built')})을 그대로 둠", flush=True); return 0
    os.makedirs(os.path.dirname(OUT), exist_ok=True); json.dump(res, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f"대조 끝: {res['n']}건 · 어긋남 {tot} · {res['took']}초", flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())

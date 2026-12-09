# 모의투자 연구소 — 옵션(코스피200 위클리·월물) 가상 거래 (2026-12-07 사용자 답 "옵션까지 진행")
#   자료: reach-bars 가지의 옵션 1분봉(owt·owtx 위클리 목 / owm·owmx 위클리 월 / om·omx 월물 — 체결이 있던 분만 있는 봉)
#         + paper-data 가지 bars/opt0(그날 만기인 계열 — reach-bars 는 만기일에 다음 계열을 받으므로 따로 받는다).
#   규칙(paper/rules.json cost.opt): 그 시각 직전 5분 안에 콜·풋이 모두 체결됐고 그때까지 각각 20계약 이상 거래된 행사가 가운데 |콜 − 풋| 이 가장 작은 것이 등가격,
#         그 조건을 채우는 계열 가운데 만기가 가장 가까운 것을 거래. 들어갈 때는 3분 안의 첫 체결 봉 시가에 호가 1칸 불리하게.
#   수익률은 기초자산 기준 %: (프리미엄 손익 − 수수료) ÷ (등가격 행사가 + 콜 − 풋) × 100 → 선물 거래와 같은 눈금.
#   그 시각에 알 수 있던 값만 쓴다: 등가격·계열 고르기는 t_in 전에 끝난 봉만 본다.
import glob, os, re
from bisect import bisect_left
from datetime import date, timedelta
import numpy as np, pandas as pd
from paper.core import C, ROOT, jload

CO = C['opt']
KINDS = (('wt', ('owt', 'owtx')), ('wm', ('owm', 'owmx')), ('m', ('om', 'omx')))
KNAME = {'wt': '위클리(목)', 'wm': '위클리(월)', 'm': '월물'}
SNAME = {'straddle': '양', 'strangle': '바깥 양', 'call': '콜', 'put': '풋'}
sec = lambda t: int(t) // 10000 * 3600 + int(t) // 100 % 100 * 60 + int(t) % 100
hms = lambda x: (x // 3600) * 10000 + (x % 3600 // 60) * 100 + x % 60
tick = lambda p: CO['tick_lo'] if p < CO['tick_cut'] else CO['tick_hi']


def nth_wd(y, m, wd, n):
    d = date(y, m, 1); d += timedelta(days=(wd - d.weekday()) % 7); return d + timedelta(days=7 * (n - 1))


class Opt:
    def __init__(s, bars_dir, pdata, deriv, dates):
        s.bars = bars_dir; s.pb = os.path.join(pdata, 'bars') if pdata else None; s.deriv = deriv
        s.hol = set((jload(os.path.join(ROOT, 'pkg', 'holidays_kr.json'), {}) or {}).get('holidays', []))
        s._mon, s._day, s._pick = {}, {}, {}
        s.wexp = s._weekly_names()

    # ------------------------------------------------------------ 만기일
    def _bday(s, d):
        while d.weekday() >= 5 or d.isoformat() in s.hol: d -= timedelta(days=1)
        return d

    def _weekly_names(s):
        """위클리 종목 코드 앞 5자리(표준코드 [3:8]) → 만기일. 이름 'YYMM W n' = 그 달 n 번째 목요일(위클리 목)·월요일(위클리 월), 쉬는 날이면 앞 영업일."""
        out = {}
        if not s.deriv: return out
        for fn, wd in (('opt_chainwt_daily.csv.gz', 3), ('opt_chainwm_daily.csv.gz', 0)):
            p = os.path.join(s.deriv, fn)
            if not os.path.exists(p): continue
            try: w = pd.read_csv(p, dtype=str, usecols=['ISU_CD', 'exp']).drop_duplicates()
            except Exception: continue
            w['pre'] = w['ISU_CD'].str[3:8]
            for pre, nm in w.drop_duplicates('pre')[['pre', 'exp']].itertuples(index=False):
                m = re.search(r'(\d{2})(\d{2})W(\d)', str(nm))
                if not m: continue
                out[pre] = s._bday(nth_wd(2000 + int(m[1]), int(m[2]), wd, int(m[3]))).isoformat()
        return out

    def expiry(s, kind, code):
        if kind == 'm':                                         # B/C + 01 + 연도 끝자리 + 월(2자리) + 행사가 → 그 달 둘째 목요일
            try: y = 2020 + int(code[3]); mth = int(code[4:6]); return s._bday(nth_wd(y, mth, 3, 2)).isoformat()
            except Exception: return None
        return s.wexp.get(code[:5])

    def dte(s, d, exp):
        a, b = date.fromisoformat(d), date.fromisoformat(exp); n = 0
        while a < b:
            a += timedelta(days=1)
            if a.weekday() < 5 and a.isoformat() not in s.hol: n += 1
        return n

    # ------------------------------------------------------------ 분봉
    def _month(s, ym):
        if ym in s._mon: return s._mon[ym]
        fr = []
        for kind, subs in KINDS:
            for sub in subs:
                p = os.path.join(s.bars, sub, ym + '.csv.gz') if s.bars else None
                if p and os.path.exists(p):
                    try: df = pd.read_csv(p, dtype={'code': str, 'time': str, 'cp': str}); df['kind'] = kind; fr.append(df)
                    except Exception: pass
        p = os.path.join(s.pb, 'opt0', ym + '.csv.gz') if s.pb else None       # 그날 만기 계열(kind 칸이 들어 있음)
        if p and os.path.exists(p):
            try: fr.append(pd.read_csv(p, dtype={'code': str, 'time': str, 'cp': str, 'kind': str}))
            except Exception: pass
        if not fr: s._mon[ym] = {}; return {}
        df = pd.concat(fr, ignore_index=True).dropna(subset=['o', 'c']); df['t'] = df['time'].astype(int)
        df = df.drop_duplicates(['date', 'code', 't']).sort_values(['date', 'code', 't'])
        s._mon[ym] = {d: g for d, g in df.groupby('date')}; return s._mon[ym]

    def day(s, d):
        """그날 옵션 봉: {'codes': {코드: 배열 묶음}, 'grp': [계열 …(만기 가까운 순)]}"""
        if d in s._day: return s._day[d]
        g = s._month(d[:7]).get(d); r = None
        if g is not None and len(g):
            codes, grp = {}, {}
            for code, x in g.groupby('code'):
                kind = x['kind'].iloc[0]; exp = s.expiry(kind, code)
                if not exp or exp < d: continue
                cd = dict(t=x['t'].to_numpy(), o=x['o'].to_numpy(float), h=x['h'].to_numpy(float), l=x['l'].to_numpy(float), c=x['c'].to_numpy(float),
                          v=x['v'].to_numpy(float), cp=x['cp'].iloc[0], K=float(x['K'].iloc[0]), kind=kind, exp=exp)
                cd['cv'] = np.cumsum(cd['v'])
                codes[code] = cd
                gk = (exp, kind); gg = grp.setdefault(gk, dict(kind=kind, exp=exp, dte=s.dte(d, exp), ks={}))
                gg['ks'].setdefault(cd['K'], {})[cd['cp']] = code
            r = dict(codes=codes, grp=[grp[k] for k in sorted(grp)])
        s._day[d] = r; return r

    @staticmethod
    def last(cd, t, fresh_min):
        """t 전에 끝난 마지막 체결 값(fresh_min 분 안의 것만)"""
        i = bisect_left(cd['t'], t)
        if i == 0: return None
        if sec(t) - sec(cd['t'][i - 1]) > fresh_min * 60 + 60: return None
        return float(cd['c'][i - 1])

    @staticmethod
    def traded(cd, t):
        """t 전에 끝난 봉까지의 누적 거래량(계약)"""
        i = bisect_left(cd['t'], t)
        return float(cd['cv'][i - 1]) if i else 0.0

    @staticmethod
    def enter(cd, t, wait_min):
        """t 뒤 wait_min 분 안의 첫 체결 봉 → (봉 번호, 시가)"""
        i = bisect_left(cd['t'], t)
        if i >= len(cd['t']) or sec(cd['t'][i]) - sec(t) > wait_min * 60: return None
        return i, float(cd['o'][i])

    def pick(s, d, t_in, dte_rule):
        """(계열, 등가격 행사가, 기초자산 값 F) — 그 시각 전에 끝난 봉만 본다"""
        key = (d, t_in, dte_rule)
        if key in s._pick: return s._pick[key]
        D = s.day(d); r = None
        if D:
            for g in D['grp']:
                n = g['dte']
                if (dte_rule == '만기일만' and n != 0) or (dte_rule == '만기 전날만' and n != 1) or (dte_rule == '만기 2일 전만' and n != 2) or (dte_rule == '1일 이하' and n > 1): continue
                best = None
                for K, pair in g['ks'].items():
                    if 'C' not in pair or 'P' not in pair: continue
                    cc_, pp_ = D['codes'][pair['C']], D['codes'][pair['P']]
                    c = s.last(cc_, t_in, CO['fresh_min']); p = s.last(pp_, t_in, CO['fresh_min'])
                    if c is None or p is None: continue
                    if min(s.traded(cc_, t_in), s.traded(pp_, t_in)) < CO['min_cum_vol']: continue      # 그 시각까지 거래가 거의 없던 행사가는 등가격 후보에서 뺀다
                    if best is None or abs(c - p) < best[0] - 1e-9 or (abs(abs(c - p) - best[0]) <= 1e-9 and K < best[1]): best = (abs(c - p), K, c, p)
                if best is None: continue
                r = (g, best[1], best[1] + best[2] - best[3]); break
        s._pick[key] = r; return r

    def legs(s, D, g, K, F, o, d):
        """구조 → [(코드, 사는 쪽 +1 / 파는 쪽 −1)]"""
        side = o['side']; st = o['struct']; ks = g['ks']
        if st == 'straddle': return [(ks[K]['C'], side), (ks[K]['P'], side)]
        if st == 'call': return [(ks[K]['C'], side)]
        if st == 'put': return [(ks[K]['P'], side)]
        if st == 'strangle':                                    # kc·kp = 기초자산 값(F)에 대한 배수로 준 자리 → 그 바깥의 가장 가까운 행사가
            kc = min((k for k in ks if k >= F * o['kc'] and 'C' in ks[k]), default=None); kp = max((k for k in ks if k <= F * o['kp'] and 'P' in ks[k]), default=None)
            if kc is None or kp is None or kc <= kp: return None
            return [(ks[kc]['C'], side), (ks[kp]['P'], side)]
        return None

    def trade(s, X, d, pl):
        o = pl['opt']; t_in, t_out = pl['t_in'], pl['t_out']
        pk = s.pick(d, t_in, o.get('dte', '전부'))
        if pk is None: return None
        g, K, F = pk; D = s.day(d)
        L = s.legs(D, g, K, F, o, d)
        if not L: return None
        ent = []
        for code, sd in L:
            cd = D['codes'][code]
            if s.last(cd, t_in, CO['fresh_min']) is None: return None        # 직전 5분 안에 체결이 없던 다리는 거래하지 않는다
            e = s.enter(cd, t_in, CO['max_wait_min'])
            if e is None: return None
            ent.append((cd, sd, e[0], e[1]))
        t_ent = max(int(cd['t'][i]) for cd, _, i, _ in ent)
        if t_ent >= t_out: return None
        # 나오는 시각: 시간 / 기초자산 손절(선물이 들어간 값에서 stop% 넘게 움직이면) / 판 행사가에 닿으면
        t_exit, why = t_out, 'time'
        st = o.get('stop') or 0; touch = o.get('touch')
        if st or touch:
            f = X.day('FUT', d)
            if f is not None:
                i0 = bisect_left(f.t, hms(sec(t_ent) + 60)); i1 = bisect_left(f.t, t_out)
                f0 = f.at(hms(sec(t_ent) + 60)) or (float(f.o[i0]) if i0 < len(f.t) else None)
                if f0 and i1 > i0:
                    H, Lw = f.h[i0:i1] / f0, f.l[i0:i1] / f0
                    if st: m = (H >= 1 + st / 100) | (Lw <= 1 - st / 100)
                    else:
                        ks_ = [D['codes'][c]['K'] for c, _ in L]; m = (H * F >= max(ks_)) | (Lw * F <= min(ks_))
                    if m.any(): t_exit, why = hms(sec(int(f.t[i0 + int(m.argmax())])) + 60), 'stop'
        pnl = gross = fee = prem = 0.0; t_last = t_ent; names = []
        fo_ = X.day('FUT', d); fq = fo_.at(t_ent) if fo_ is not None else None; bas_ = (F - fq) if fq else None     # R-03 시험(로그만)
        lags_, par_ = [], 0.0; fixd_, unfx_ = 0, 0
        for cd, sd, i, raw_in in ent:
            j = bisect_left(cd['t'], t_exit)
            if j <= i: j = i + 1
            if j < len(cd['t']): raw_out, tj = float(cd['o'][j]), int(cd['t'][j])
            else:
                raw_out, tj = float(cd['c'][-1]), int(cd['t'][-1])
                if why == 'time': why = 'close'
            lag_ = (sec(tj) - sec(t_exit)) / 60; lags_.append(lag_); ro_ = raw_out
            if lag_ > 5 or lag_ < 0:
                est_ = None; pr_ = g['ks'].get(cd['K'], {}); oc_ = pr_.get('P' if cd['cp'] == 'C' else 'C')
                if oc_ and bas_ is not None and fo_ is not None:
                    ocd = D['codes'][oc_]; e2 = s.enter(ocd, t_exit, 5)
                    if e2 is not None:
                        fx_ = fo_.at(int(ocd['t'][e2[0]]))
                        if fx_:
                            S_ = fx_ + bas_; est_ = (e2[1] + S_ - cd['K']) if cd['cp'] == 'C' else (e2[1] - S_ + cd['K']); est_ = max(0.01, est_)
                if est_ is None: unfx_ += 1
                else: ro_ = est_; fixd_ += 1
            fi_ = raw_in + sd * tick(raw_in); fo2_ = max(0.0, ro_ - sd * tick(ro_)); par_ += sd * (fo2_ - fi_) - CO['fee_pct'] / 100 * (fi_ + fo2_)
            fin = raw_in + sd * tick(raw_in); fout = max(0.0, raw_out - sd * tick(raw_out))
            pnl += sd * (fout - fin); gross += sd * (raw_out - raw_in); fee += CO['fee_pct'] / 100 * (fin + fout); prem += fin; t_last = max(t_last, tj)
            names.append(f"{'콜' if cd['cp'] == 'C' else '풋'} {cd['K']:g}")
        net_pts = pnl - fee
        nm = f"{KNAME[g['kind']]} {'만기일' if g['dte'] == 0 else '만기 ' + str(g['dte']) + '일 전'} · {SNAME[o['struct']]}{'매수' if o['side'] > 0 else '매도'}({' / '.join(names)})"
        return dict(t_in=t_ent, px_in=round(prem, 2), t_out=t_last, px_out=round(prem + o['side'] * pnl, 2), why=why, gross=round(gross / F * 100, 4), cost=round((gross - net_pts) / F * 100, 4),
                    net=round(net_pts / F * 100, 4), prem=round(net_pts / prem * 100, 2) if prem > 0 else None, dte=g['dte'], name=nm, synth=False,
                    lagm=max(lags_, key=abs) if lags_ else 0, stale=any(x < 0 for x in lags_), net_par=round(par_ / F * 100, 4), fixd=fixd_, unfx=unfx_)

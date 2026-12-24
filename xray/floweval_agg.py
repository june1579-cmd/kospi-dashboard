#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""입출·세력·체결강도 기능 평가 — 채점(가벼움, 손으로). xray/floweval.py 가 내놓은 1초 값을 읽어 표를 만든다.

2026-12-24 사용자 "입출 세력 체결 강도 기능 평가" → 전부 · 새 날 6거래일 · 판에 보이는 값 그대로 + 모든 종목 '전체' 둘 다 · 종목만.
보는 시간은 1초~3분만(신호 뒤 3분 안 고점·저점·값 움직임). 5분·30분 뒤 등락은 계산하지 않는다.

  ① 맞힘 점수(판과 같은 잣대 — xray/flowhit.py): 뒤 10초·30초·1분·2분·3분 안에 3분 고점(저점)이 오는 초를 얼마나 가리나 = AUC×100, 고점·저점 평균.
  ② 앞서 가리기(연구와 같은 잣대 — xray/flowpred.py): 30초~3분 뒤에 3분·10분·30분 고점(저점)이 오는 초를 가리나(바로 붙은 30초는 뺌).
  ③ 가격만 기준선: 값이 최근 3분·10분 범위의 어디에 있나(위치)·최근 1분·3분 등락 — 같은 초, 같은 잣대. 가격에 막대를 더하면 나아지나(하루씩 빼고 맞춘 로지스틱).
  ④ 화면 읽기: 값 분포, 70·80·90% 이상(30·20·10% 이하) 켜짐 수와 맞힘, 전날 분포로 정한 위·아래 5%·1% 켜짐의 맞힘.
  ⑤ 신호 뒤 값 움직임: 위·아래 5%·1% 켜짐 뒤 30초·1분·3분 등락(켜짐끼리 3분 띄움).
  ⑥ 가동: 값 있는 초 비율, 판 값과 대 본 결과, 체결 맞춤.
장 시작·판을 새로 시작한 뒤 5분은 뺌(flowhit 과 같음).

  python xray/floweval_agg.py --in <floweval 결과 폴더> --out <폴더> [--fh docs/watch/data/fh]
"""
import argparse, glob, json, os, sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p_ in (ROOT, os.path.join(ROOT, 'watch'), os.path.join(ROOT, 'xray')):
    if p_ not in sys.path: sys.path.insert(0, p_)
import numpy as np                                                     # noqa: E402
from scipy.ndimage import maximum_filter1d, minimum_filter1d          # noqa: E402
import vph                                                             # noqa: E402
vph.load_rt()
import flowturn as FT                                                  # noqa: E402  고점·저점 정의(맞힘 점수와 같은 함수)

T_FROM, T_TO = 9 * 3600, 15 * 3600 + 20 * 60
L = T_TO - T_FROM
HZ = [10, 30, 60, 120, 180]
WARM = 300
BARS = ['fl', 'f', 'tr']
BAR_KO = {'fl': '입출강도', 'f': '세력강도', 'tr': '체결강도'}
SCN_KO = {'cur': '판에 보이는 값 그대로', 'a': "모두 '전체'", 'old': '모두 옛 기본'}
TPS = {'3분': 180, '10분': 600, '30분': 1800}
NAMES = {'000500': '가온전선', '000660': 'SK하이닉스', '005930': '삼성전자', '005935': '삼성전자우', '009150': '삼성전기', '036930': '주성엔지니어링',
         '042700': '한미반도체', '347850': '디앤디파마텍', '356680': '엑스게이트', '456010': '아이씨티케이'}


def tick(p): return FT.tick(p)


def rmax(x, W):
    """그 초 포함 앞 W초 최고([i−W+1, i]) — 밖은 −inf"""
    return maximum_filter1d(x, size=W, origin=(W - 1) // 2, mode='constant', cval=-np.inf)


def rmin(x, W):
    return minimum_filter1d(x, size=W, origin=(W - 1) // 2, mode='constant', cval=np.inf)


def turning(H, Lo, R, k=2):
    """R초 고점·저점 — 맞힘 점수·앞선 연구와 같은 함수 그대로(xray/flowturn.turning: 앞뒤 R초 안 최고·최저 + 앞·뒤 R초 안 k틱 되돌림, 같은 값이면 처음)"""
    return FT.turning(H, Lo, R, k)


def csum(tps):
    ind = np.zeros(L + 4000); ind[np.asarray(tps, int)] = 1 if len(tps) else 0
    return np.concatenate([[0.0], np.cumsum(ind)])


def lab(cs, idx, a, b):
    """idx 초마다 [i+a, i+b] 안에 고점·저점이 있나"""
    return (cs[idx + b + 1] - cs[idx + a]) > 0


def auc(x, y):
    y = np.asarray(y, bool); n1 = int(y.sum()); n0 = len(y) - n1
    if n1 == 0 or n0 == 0: return None
    u, inv, cnt = np.unique(np.asarray(x, float), return_inverse=True, return_counts=True)
    cum = np.cumsum(cnt); rk = ((cum - cnt + 1) + cum) / 2.0
    r = rk[inv]
    return float((r[y].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def roll_max(x, W): return rmax(np.where(np.isfinite(x), x, -np.inf), W)
def roll_min(x, W): return rmin(np.where(np.isfinite(x), x, np.inf), W)


def price_feats(H, Lo, P):
    out = {}
    for nm, W in (('위치3분', 180), ('위치10분', 600)):
        hi, lo = roll_max(H, W), roll_min(Lo, W); rg = hi - lo
        with np.errstate(invalid='ignore', divide='ignore'): pos = np.where(rg > 0, (P - lo) / rg, 0.5)
        out[nm] = np.where(np.isfinite(pos), pos, np.nan)
    for nm, W in (('등락1분', 60), ('등락3분', 180)):
        r = np.full(L, np.nan); r[W:] = P[W:] / P[:-W] - 1.0; out[nm] = r
    return out


def starts(x, lvl, gap=0.10):
    """lvl 이상으로 켜진 칸 — NaN 이거나 lvl−gap 아래로 가면 꺼짐(판 알림·flowhit 과 같음)"""
    out, on = [], False
    for i, v in enumerate(x.tolist()):
        if v != v: on = False; continue
        if not on and v >= lvl - 1e-9: out.append(i); on = True
        elif on and v < lvl - gap: on = False
    return out


def starts_sp(x, thr, sp=180):
    """thr 이상으로 올라선 칸 — 켜짐끼리 sp 초 띄움(같은 흐름을 여러 번 세지 않게)"""
    out = []; last = -10 ** 9; prev = False
    for i, v in enumerate(x.tolist()):
        if v != v: prev = False; continue
        now = v >= thr
        if now and not prev and i - last >= sp: out.append(i); last = i
        prev = now
    return out


def load(inp):
    recs = []
    for p in sorted(glob.glob(os.path.join(inp, '**', 'floweval_*.npz'), recursive=True)):
        b = os.path.basename(p)[:-4].split('_'); day, scn = b[1], b[2]
        z = np.load(p); info = json.load(open(p[:-4] + '.json', encoding='utf-8'))
        for c in sorted({k.split('_')[0] for k in z.files}):
            r = {'day': day, 'scn': scn, 'code': c, 'info': info, 'ci': info['codes'].get(c) or {}}
            for k in BARS:
                a = z[f'{c}_{k}'].astype(float); r[k] = np.where(a >= 0, a / 1000.0, np.nan)
            for k in ('H', 'L', 'P', 'V'): r[k] = z[f'{c}_{k}'].astype(float)
            recs.append(r)
    return recs


PCACHE = {}


def prep(r):
    """고점·저점, 채점할 초, 가격 지표 — 종목·날마다 한 번(조건 묶음이 달라도 가격은 같음)"""
    H, Lo, P = r['H'], r['L'], r['P']; key = (r['code'], r['day'])
    if key not in PCACHE:
        tp = {}
        for nm, R in TPS.items():
            hs, ls = turning(H, Lo, R); tp[nm] = (hs, ls, csum(hs), csum(ls))
        fin = np.flatnonzero(np.isfinite(P))                # 그날 값이 처음 나온 초(12/21 처럼 낮부터인 날)
        PCACHE[key] = (tp, price_feats(H, Lo, P), int(fin[0]) if len(fin) else L)
    r['tp'], r['pf'], r['p0'] = PCACHE[key]
    warm = np.zeros(L, bool); warm[:WARM] = True
    if 0 < r['p0'] < L: warm[r['p0']:min(L, r['p0'] + WARM)] = True          # 낮부터 받은 날 — 받기 시작한 뒤 5분도 창이 덜 참
    for s in r['info'].get('reset_s') or []:
        i0 = max(0, int(s) - T_FROM); warm[i0:min(L, i0 + WARM)] = True
    r['warm'] = warm


def valid(r, R):
    """그 고점·저점 잣대로 채점할 수 있는 초(앞뒤 R초를 알아야 함 · 장 시작·새로 시작 5분 뺌 · 그날 첫 체결 뒤 R초부터)"""
    m = np.zeros(L, bool); a = max(R - 1, r['p0'] + R - 1); b = L - R - max(HZ)
    if b > a: m[a:b] = True
    return m & ~r['warm']


def nmean(v):
    v = [x for x in v if x is not None and x == x]
    return (sum(v) / len(v)) if v else None


def f1(x, nd=1): return '—' if x is None or x != x else f'{x:.{nd}f}'


class Rep:
    def __init__(self): self.L = []
    def h(self, t): self.L.append(f'\n## {t}\n')
    def p(self, t=''): self.L.append(t)
    def tab(self, head, rows):
        self.L.append('| ' + ' | '.join(head) + ' |'); self.L.append('|' + '---|' * len(head))
        for r in rows: self.L.append('| ' + ' | '.join(str(x) for x in r) + ' |')
    def text(self): return '\n'.join(self.L) + '\n'


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--in', dest='inp', required=True); ap.add_argument('--out', default='eval_agg')
    ap.add_argument('--fh', default=os.path.join(ROOT, 'docs', 'watch', 'data', 'fh')); ap.add_argument('--cv', type=int, default=1)
    A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
    recs = load(A.inp)
    if not recs: print('결과 없음'); return 1
    for r in recs: prep(r)
    days = sorted({r['day'] for r in recs}); scns = [s for s in ('cur', 'a', 'old') if any(r['scn'] == s for r in recs)]; codes = sorted({r['code'] for r in recs})
    R = Rep(); J = {'days': days, 'scns': scns, 'codes': codes}
    R.p(f"# 입출·세력·체결강도 기능 평가 — {days[0]} ~ {days[-1]} ({len(days)}거래일 · {len(codes)}종목)")
    R.p("판 계산(watch/rt.py XRBoard)에 그날 통합 원문을 다시 넣어 만든 1초 값으로 채점. 보는 시간은 1초~3분만. 장 시작·판을 새로 시작한 뒤 5분은 뺌. 투자 권유 아님.")

    # ── ⑥ 가동·정확도 ──
    R.h('가동·정확도')
    rows = []; J['ops'] = {}
    for scn in scns:
        rs = [r for r in recs if r['scn'] == scn]
        cov = {k: nmean([float(np.isfinite(r[k][r['p0']:]).mean()) * 100 if r['p0'] < L else None for r in rs]) for k in BARS}
        cov_all = {k: nmean([float(np.isfinite(r[k]).mean()) * 100 for r in rs]) for k in BARS}
        infos = {(r['day']): r['info'] for r in rs}
        nfl = sum(i['check_fl']['n'] for i in infos.values()); bfl = sum(i['check_fl']['bad'] for i in infos.values())
        nft = sum(i['check_f_tr']['n'] for i in infos.values()); bf = sum(i['check_f_tr']['bad_f'] for i in infos.values()); bt = sum(i['check_f_tr']['bad_tr'] for i in infos.values())
        ok = nmean([r['ci'].get('ok') for r in rs]); rsn = nmean([r['ci'].get('rs') for r in rs])
        J['ops'][scn] = {'cov': cov, 'cov_all': cov_all, 'chk_fl': [nfl, bfl], 'chk_f': [nft, bf], 'chk_tr': [nft, bt], 'ok': ok, 'rs': rsn, 'resets': {d: i.get('resets') for d, i in infos.items()}}
        rows.append([SCN_KO[scn], len(rs), f1(cov['fl']), f1(cov['f']), f1(cov['tr']), f'{nfl}/{bfl}', f'{nft}/{bf}', f'{nft}/{bt}', f1(ok * 100 if ok else None, 2), f1(rsn)])
    R.tab(['조건', '종목·날', '입출 값 있는 초 %', '세력 %', '체결 %', '판 값과 대 봄 입출(번/다름)', '세력', '체결', '체결 맞춤 %', '다시 맞춤(평균 번)'], rows)
    R.p('값 있는 초 % = 그날 첫 체결 뒤 정규장(~15:20) 초 가운데 값이 있던 초. 판을 새로 시작한 때: ' + ' · '.join(f"{d[5:]} {v}" for d, v in sorted(J['ops'][scns[0]]['resets'].items())))

    # ── ①② 맞힘 점수 ──
    SC = defaultdict(dict)          # (scn, bar, code, day) → {...}
    for r in recs:
        for k in BARS:
            x = r[k]; o = {}
            hs, ls, ch, cl = r['tp']['3분']; m = valid(r, 180) & np.isfinite(x); idx = np.flatnonzero(m)
            o['n'] = int(len(idx))
            if len(idx) >= 600:
                xb = x[idx]; ui = []
                for N in HZ:
                    ah, al = auc(xb, lab(ch, idx, 1, N)), auc(1 - xb, lab(cl, idx, 1, N))
                    ui.append(None if ah is None or al is None else (ah + al) / 2 * 100)
                o['ui'] = ui
                o['ui_hi10'] = (auc(xb, lab(ch, idx, 1, 10)) or np.nan) * 100; o['ui_lo10'] = (auc(1 - xb, lab(cl, idx, 1, 10)) or np.nan) * 100
            for nm, Rr in TPS.items():
                hs, ls, ch, cl = r['tp'][nm]; m = valid(r, Rr) & np.isfinite(x); idx = np.flatnonzero(m)
                if len(idx) < 600: continue
                xb = x[idx]; yh, yl = lab(ch, idx, 30, 180), lab(cl, idx, 30, 180)
                ah, al = auc(xb, yh), auc(1 - xb, yl)
                o[f'lead_{nm}'] = [None if ah is None else ah * 100, None if al is None else al * 100, float(yh.mean()) * 100, float(yl.mean()) * 100, len(hs), len(ls)]
                # 가격만 — 같은 초
                for pn, pv in r['pf'].items():
                    pp = pv[idx]; okp = np.isfinite(pp)
                    if okp.sum() < 600: continue
                    a1, a2 = auc(pp[okp], yh[okp]), auc(-pp[okp], yl[okp])
                    o[f'px_{nm}_{pn}'] = [None if a1 is None else a1 * 100, None if a2 is None else a2 * 100]
            q = np.nanpercentile(x[np.isfinite(x) & ~r['warm']], [1, 5, 25, 50, 75, 95, 99]) * 100 if np.isfinite(x[~r['warm']]).sum() > 100 else None
            o['dist'] = None if q is None else [float(v) for v in q]
            SC[(r['scn'], k)][(r['code'], r['day'])] = o
    J['score'] = {f'{s}|{k}': {f'{c}|{d}': v for (c, d), v in m.items()} for (s, k), m in SC.items()}

    R.h('① 맞힘 점수 — 판과 같은 잣대(뒤 N초 안에 3분 고점·저점이 오는 초를 가리는 힘 %, 고점·저점 평균 · 50 = 동전 던지기)')
    rows = []
    for scn in scns:
        for k in BARS:
            m = SC[(scn, k)]; v = [o.get('ui') for o in m.values() if o.get('ui')]
            if not v: continue
            cols = [nmean([u[i] for u in v]) for i in range(len(HZ))]
            v10 = [u[0] for u in v if u[0] is not None]; v180 = [u[4] for u in v if u[4] is not None]
            rows.append([SCN_KO[scn], BAR_KO[k], len(v)] + [f1(c) for c in cols] + [f'{sum(1 for x in v10 if x > 50)}/{len(v10)}', f'{sum(1 for x in v180 if x > 50)}/{len(v180)}', f1(min(v10)), f1(max(v10))])
    R.tab(['조건', '막대', '종목·날'] + [f'{N}초' for N in HZ] + ['10초 50 넘은 종목·날', '3분 50 넘은 종목·날', '10초 최저', '10초 최고'], rows)
    R.p('50 아래 = 거꾸로(막대가 낮을수록 고점, 높을수록 저점).')
    rows = []; J['ui_px'] = {}
    sref = 'a' if 'a' in scns else scns[0]
    for pn in ('위치3분', '위치10분', '등락1분', '등락3분'):
        v = []
        for r in recs:
            if r['scn'] != sref: continue
            _, _, ch, cl = r['tp']['3분']; pv = r['pf'][pn]; idx = np.flatnonzero(valid(r, 180) & np.isfinite(r['fl']) & np.isfinite(pv))
            if len(idx) < 600: continue
            u = []
            for N in HZ:
                ah, al = auc(pv[idx], lab(ch, idx, 1, N)), auc(-pv[idx], lab(cl, idx, 1, N))
                u.append(None if ah is None or al is None else (ah + al) / 2 * 100)
            v.append(u)
        cols = [nmean([u[i] for u in v]) for i in range(len(HZ))]; J['ui_px'][pn] = cols
        rows.append(['가격만 — ' + pn, len(v)] + [f1(c) for c in cols])
    R.p('\n같은 잣대로 잰 가격만 기준선(막대 없이 값의 자리·등락만 — 같은 초):')
    R.tab(['가격 지표', '종목·날'] + [f'{N}초' for N in HZ], rows)

    # 판 기록(fh)과 맞는지
    try:
        diffs = []
        for (c, d), o in SC[('cur', 'fl')].items():
            fh = json.load(open(os.path.join(A.fh, f'{c}.json'), encoding='utf-8'))['days'].get(d)
            if fh and o.get('ui') and fh['auc']['both'][0] is not None: diffs.append(abs(o['ui'][0] - fh['auc']['both'][0]))
        if diffs: R.p(f"확인 — 판에 보이는 값 그대로의 입출강도 10초 점수가 날마다 쌓인 맞힘 점수 기록(fh)과 맞는지: {len(diffs)}개 종목·날, 차이 평균 {np.mean(diffs):.2f}%p · 최대 {np.max(diffs):.2f}%p"); J['fh_check'] = {'n': len(diffs), 'mean': float(np.mean(diffs)), 'max': float(np.max(diffs))}
    except Exception as e: R.p(f'fh 기록과 견주기 못 함({type(e).__name__})')

    R.h('② 앞서 가리기 — 30초~3분 뒤에 고점·저점이 오는 초를 가리는 힘 %(바로 붙은 30초는 뺌)')
    rows = []
    for scn in scns:
        for k in BARS:
            m = SC[(scn, k)]
            for nm in TPS:
                v = [o.get(f'lead_{nm}') for o in m.values() if o.get(f'lead_{nm}')]
                if not v: continue
                ah = [x[0] for x in v if x[0] is not None]; al = [x[1] for x in v if x[1] is not None]
                rows.append([SCN_KO[scn], BAR_KO[k], nm, len(v), f1(nmean(ah)), f'{sum(1 for x in ah if x > 50)}/{len(ah)}', f1(nmean(al)), f'{sum(1 for x in al if x > 50)}/{len(al)}',
                             f1(nmean([x[2] for x in v])), f1(nmean([x[3] for x in v])), sum(x[4] for x in v), sum(x[5] for x in v)])
    R.tab(['조건', '막대', '고점·저점', '종목·날', '고점 점수', '50 넘음', '저점 점수', '50 넘음', '바탕 % 고', '바탕 % 저', '고점 수', '저점 수'], rows)

    R.h('③ 가격만 기준선 — 같은 초·같은 잣대(30초~3분 뒤)')
    rows = []; m = SC[(scns[0], 'tr')]
    for nm in TPS:
        for pn in ('위치3분', '위치10분', '등락1분', '등락3분'):
            v = [o.get(f'px_{nm}_{pn}') for o in m.values() if o.get(f'px_{nm}_{pn}')]
            if not v: continue
            ah = [x[0] for x in v if x[0] is not None]; al = [x[1] for x in v if x[1] is not None]
            rows.append([nm, pn, len(v), f1(nmean(ah)), f'{sum(1 for x in ah if x > 50)}/{len(ah)}', f1(nmean(al)), f'{sum(1 for x in al if x > 50)}/{len(al)}'])
    R.tab(['고점·저점', '가격 지표', '종목·날', '고점 점수', '50 넘음', '저점 점수', '50 넘음'], rows)
    R.p('위치 = 지금 값이 최근 3분(10분) 고가~저가 범위의 어디인가(1 = 꼭대기). 등락 = 최근 1분(3분) 오른 정도. 저점은 뒤집어(낮을수록) 잼.')

    # ── 종목별 ──
    R.h('종목별 — 맞힘 점수 10초(고점·저점 평균)와 앞서 가리기 10분(고점·저점 평균)')
    rows = []
    for c in codes:
        row = [NAMES.get(c, c)]
        for scn in scns:
            for k in BARS:
                m = SC[(scn, k)]
                u = nmean([o['ui'][0] for (cc, d), o in m.items() if cc == c and o.get('ui') and o['ui'][0] is not None])
                l10 = nmean([nmean(o['lead_10분'][:2]) for (cc, d), o in m.items() if cc == c and o.get('lead_10분') and None not in o['lead_10분'][:2]])
                row.append(f'{f1(u)} / {f1(l10)}')
        sets = sorted({json.dumps(r['ci'].get('set'), ensure_ascii=False) for r in recs if r['code'] == c and r['scn'] == 'cur'})
        row.append(' → '.join(s.replace('"', '') for s in sets))
        rows.append(row)
    R.tab(['종목'] + [f'{SCN_KO[s][:6]}·{BAR_KO[k][:2]}' for s in scns for k in BARS] + ['판 설정(cur)'], rows)

    # ── 날짜별 ──
    R.h('날짜별 — 맞힘 점수 10초(종목 평균)')
    rows = []
    for d in days:
        row = [d[5:]]
        for scn in scns:
            for k in BARS:
                m = SC[(scn, k)]; row.append(f1(nmean([o['ui'][0] for (cc, dd), o in m.items() if dd == d and o.get('ui') and o['ui'][0] is not None])))
        rows.append(row)
    R.tab(['날'] + [f'{SCN_KO[s][:6]}·{BAR_KO[k][:2]}' for s in scns for k in BARS], rows)

    # ── ④ 화면 읽기 ──
    R.h('④ 화면 읽기 — 값이 어디에 몰려 있나(1·5·25·50·75·95·99 백분위, %)와 70·80·90% 켜짐')
    rows = []; J['read'] = {}
    for scn in scns:
        for k in BARS:
            rs = [r for r in recs if r['scn'] == scn]
            allv = np.concatenate([r[k][np.isfinite(r[k]) & ~r['warm']] for r in rs]) if rs else np.array([])
            if not len(allv): continue
            q = np.percentile(allv, [1, 5, 25, 50, 75, 95, 99]) * 100
            sh = [float((allv >= t).mean()) * 100 for t in (0.7, 0.8, 0.9)] + [float((allv <= t).mean()) * 100 for t in (0.3, 0.2, 0.1)]
            ons = {}
            for lvl in (0.7, 0.8, 0.9):
                nb = ns = hb = hs_ = 0
                for r in rs:
                    x = np.where(r['warm'], np.nan, r[k]); _, _, ch, cl = r['tp']['3분']; vm = valid(r, 180)
                    sb = [i for i in starts(x, lvl) if vm[i]]; ss = [i for i in starts(1 - x, lvl) if vm[i]]
                    nb += len(sb); ns += len(ss)
                    if sb: hb += int(lab(ch, np.array(sb), 1, 180).sum())
                    if ss: hs_ += int(lab(cl, np.array(ss), 1, 180).sum())
                ons[lvl] = (nb, hb, ns, hs_)
            base_h = nmean([float(lab(r['tp']['3분'][2], np.flatnonzero(valid(r, 180)), 1, 180).mean()) * 100 for r in rs if valid(r, 180).any()])
            base_l = nmean([float(lab(r['tp']['3분'][3], np.flatnonzero(valid(r, 180)), 1, 180).mean()) * 100 for r in rs if valid(r, 180).any()])
            J['read'][f'{scn}|{k}'] = {'q': q.tolist(), 'share': sh, 'ons': {str(l): v for l, v in ons.items()}, 'base': [base_h, base_l], 'n_sd': len(rs)}
            def cell(l):
                nb, hb, ns, hs_ = ons[l]
                return f"{nb / len(rs):.1f}번·{f1(hb / nb * 100 if nb else None, 0)}% / {ns / len(rs):.1f}번·{f1(hs_ / ns * 100 if ns else None, 0)}%"
            rows.append([SCN_KO[scn], BAR_KO[k], ' · '.join(f'{v:.0f}' for v in q), f'{sh[0]:.2f}', f'{sh[1]:.2f}', f'{sh[2]:.2f}', f'{sh[3]:.2f}', cell(0.7), cell(0.8), cell(0.9), f'{f1(base_h, 0)} / {f1(base_l, 0)}'])
    R.tab(['조건', '막대', '값 분포', '70↑ 시간 %', '80↑', '90↑', '30↓ 시간 %', '70% 켜짐 하루·3분 안 맞힘(매수 쪽 / 매도 쪽)', '80%', '90%', '우연 % (고/저)'], rows)
    R.p('켜짐 = 그 값 이상으로 올라선 때(10%p 내려가야 다시 켜질 수 있음 — 판 알림과 같음). 하루 = 종목 하나가 하루에 켜진 평균 횟수. 맞힘 = 켜진 뒤 3분 안에 3분 고점(매수 쪽)·저점(매도 쪽)이 온 비율.')

    # ── ④-2 전날 분포로 정한 위·아래 5%·1% ── / ⑤ 신호 뒤 값 움직임
    R.h('④-2 · ⑤ 전날 그 종목 값 분포로 정한 위·아래 5%·1% 켜짐 — 3분 안 맞힘과 켜진 뒤 값 움직임(켜짐끼리 3분 띄움)')
    rows = []; J['sig'] = {}
    by = defaultdict(dict)
    for r in recs: by[(r['scn'], r['code'])][r['day']] = r
    PX_SIG = ('위치10분', '등락3분')
    for r in recs:
        for pn in PX_SIG: r['px_' + pn] = r['pf'][pn]
    for scn in scns + ['px']:
        for k in (BARS if scn != 'px' else ['px_' + pn for pn in PX_SIG]):
            for side, pc in (('위 5%', 95), ('위 1%', 99), ('아래 5%', 5), ('아래 1%', 1)):
                n = 0; hit3 = hit10 = 0; rets = {30: [], 60: [], 180: []}; fav = []; adv = []; tk = []; b3 = []; b10 = []; dly = []; gain = []; post = []
                for (s, c), dm in by.items():
                    if s != (scn if scn != 'px' else sref): continue
                    ds = sorted(dm)
                    for j in range(1, len(ds)):
                        pr, r = dm[ds[j - 1]], dm[ds[j]]
                        pv = pr[k][np.isfinite(pr[k]) & ~pr['warm']]
                        if len(pv) < 3000: continue
                        thr = float(np.percentile(pv, pc)); x = np.where(r['warm'], np.nan, r[k])
                        up = pc > 50; st = starts_sp(x if up else -x, thr if up else -thr)
                        vm3 = valid(r, 180); vm10 = valid(r, 600); P = r['P']; H = r['H']; Lo = r['L']
                        hs3, ls3, ch3, cl3 = r['tp']['3분']; _, _, ch10, cl10 = r['tp']['10분']; tpl = np.asarray(hs3 if up else ls3, int)
                        for i in st:
                            if not vm3[i] or i + 180 >= L or not np.isfinite(P[i]): continue
                            n += 1
                            hit3 += bool(lab(ch3 if up else cl3, np.array([i]), 1, 180)[0])
                            if vm10[i]: hit10 += bool(lab(ch10 if up else cl10, np.array([i]), 1, 180)[0])
                            sg = -1.0 if up else 1.0          # 위 = 고점 기대(뒤에 내림이 유리) · 아래 = 저점 기대(뒤에 오름이 유리)
                            for h in rets: rets[h].append(sg * (P[i + h] / P[i] - 1) * 1e4)
                            fav.append(((P[i] - np.nanmin(Lo[i + 1:i + 181])) if up else (np.nanmax(H[i + 1:i + 181]) - P[i])) / P[i] * 1e4)
                            adv.append(((np.nanmax(H[i + 1:i + 181]) - P[i]) if up else (P[i] - np.nanmin(Lo[i + 1:i + 181]))) / P[i] * 1e4)
                            tk.append(tick(P[i]) / P[i] * 1e4)
                            jx = int(np.searchsorted(tpl, i + 1))            # 켜진 뒤 첫 3분 고점(저점) — 3분 안이면 걸린 초·켜질 때 값 대비 그 고점(저점) 값·그 뒤 3분 되돌림
                            if jx < len(tpl) and tpl[jx] - i <= 180:
                                j = int(tpl[jx]); dly.append(j - i)
                                if up: gain.append((H[j] - P[i]) / P[i] * 1e4); post.append((H[j] - np.nanmin(Lo[j + 1:min(L, j + 181)])) / H[j] * 1e4)
                                else: gain.append((P[i] - Lo[j]) / P[i] * 1e4); post.append((np.nanmax(H[j + 1:min(L, j + 181)]) - Lo[j]) / Lo[j] * 1e4)
                        if vm3.any(): b3.append(float(lab(ch3 if up else cl3, np.flatnonzero(vm3), 1, 180).mean()) * 100)
                        if vm10.any(): b10.append(float(lab(ch10 if up else cl10, np.flatnonzero(vm10), 1, 180).mean()) * 100)
                if not n: continue
                def ms(v):
                    v = np.array(v); return float(v.mean()), float(v.std(ddof=1) / np.sqrt(len(v))) if len(v) > 1 else float('nan')
                m30, m60, m180 = ms(rets[30]), ms(rets[60]), ms(rets[180])
                r180 = np.array(rets[180]); rev = float((r180 > 0).mean()) * 100; cont = float((r180 < 0).mean()) * 100
                J['sig'][f'{scn}|{k}|{side}'] = {'n': n, 'hit3': hit3 / n * 100, 'hit10': hit10 / n * 100, 'base3': nmean(b3), 'base10': nmean(b10), 'r30': m30, 'r60': m60, 'r180': m180,
                                                 'rev180': rev, 'cont180': cont, 'flat180': 100 - rev - cont, 'fav': float(np.mean(fav)), 'adv': float(np.mean(adv)), 'tick': float(np.mean(tk)),
                                                 'n_tp': len(dly), 'dly_med': float(np.median(dly)) if dly else None, 'gain_mean': float(np.mean(gain)) if gain else None, 'gain_med': float(np.median(gain)) if gain else None,
                                                 'post_mean': float(np.mean(post)) if post else None}
                rows.append([SCN_KO.get(scn, '가격만(막대 없이)'), BAR_KO.get(k, k[3:]), side, n, f'{hit3 / n * 100:.0f} ({f1(nmean(b3), 0)})', f'{hit10 / n * 100:.0f} ({f1(nmean(b10), 0)})', f'{m30[0]:+.1f}±{m30[1]:.1f}', f'{m60[0]:+.1f}±{m60[1]:.1f}', f'{m180[0]:+.1f}±{m180[1]:.1f}',
                             f'{rev:.0f} / {100 - rev - cont:.0f} / {cont:.0f}', f'{np.mean(fav):.0f} / {np.mean(adv):.0f}', f'{np.mean(tk):.0f}',
                             (f'{np.median(dly):.0f}초 · {np.mean(gain):+.0f} · {np.mean(post):.0f}' if dly else '—')])
    R.tab(['조건', '막대', '켜짐', '횟수', '3분 고점·저점 맞힘 %(우연)', '10분 고점·저점 맞힘 %(우연)', '30초 뒤(만분율)', '1분 뒤', '3분 뒤', '3분 뒤 되돌림/그대로/이어 감 %', '3분 안 유리/불리 최대(만분율)', '1틱(만분율)', '맞은 때: 걸린 초(가운데) · 켜질 때보다 더 간 값 · 그 뒤 3분 되돌림(만분율)'], rows)
    R.p('위 = 매수 쪽으로 치우침(고점 기대 → 뒤에 내려야 유리), 아래 = 매도 쪽(저점 기대 → 뒤에 올라야 유리). 등락은 기대한 쪽(되돌림)이 +, 만분율(1 = 0.01%), ± = 표준오차. 문턱은 그 종목 전날 값의 백분위(첫날은 뺌). 되돌림 = 기대한 쪽으로 감 · 이어 감 = 막대가 치우친 쪽으로 더 감.')

    # ── 짝 비교(같은 종목·날) ──
    R.h('짝 비교 — 같은 종목·같은 날에서 조건만 바꿨을 때(입출강도)')
    rows = []; J['pair'] = {}
    def pairs(sa, sb, key, sel=None):
        A_, B_ = SC[(sa, 'fl')], SC[(sb, 'fl')]; d = []
        for kk in A_:
            if kk not in B_ or (sel and kk[0] not in sel): continue
            va, vb = key(A_[kk]), key(B_[kk])
            if va is None or vb is None: continue
            d.append(va - vb)
        return np.array(d)
    k_ui = lambda o: (o.get('ui') or [None])[0]
    k_l10 = lambda o: nmean(o['lead_10분'][:2]) if o.get('lead_10분') and None not in o['lead_10분'][:2] else None
    custom = sorted({r['code'] for r in recs if r['scn'] == 'cur' and (r['ci'].get('set') or {}).get('m') != 'a'})
    for nm_, sa, sb, sel in (("'전체' − 옛 기본(10종목)", 'a', 'old', None), ("'전체' − 판 설정 그대로(따로 정한 종목만)", 'a', 'cur', set(custom))):
        if sa not in scns or sb not in scns: continue
        for kn, kf in (('맞힘 점수 10초', k_ui), ('앞서 가리기 10분', k_l10)):
            d = pairs(sa, sb, kf, sel)
            if not len(d): continue
            se = d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else float('nan')
            J['pair'][f'{nm_}|{kn}'] = {'n': int(len(d)), 'mean': float(d.mean()), 'se': float(se), 'pos': int((d > 0).sum())}
            rows.append([nm_, kn, len(d), f'{d.mean():+.1f}', f'{se:.1f}', f'{int((d > 0).sum())}/{len(d)}'])
    R.tab(['견줌', '잣대', '종목·날', '차이 평균(%p)', '표준오차', "앞쪽이 높은 종목·날"], rows)
    R.p('따로 정한 종목: ' + ', '.join(NAMES.get(c, c) for c in custom))

    # ── 가격과 겹침 ──
    R.h('막대와 최근 값 움직임의 겹침 — 순위 상관(10초 간격, 종목·날 평균)')
    def rank(v):
        o = np.argsort(v, kind='stable'); r_ = np.empty(len(v)); r_[o] = np.arange(len(v)); return r_
    rows = []; J['corr'] = {}
    for scn in scns:
        for k in BARS:
            cc = {pn: [] for pn in ('등락1분', '등락3분', '위치3분', '위치10분')}
            for r in recs:
                if r['scn'] != scn: continue
                idx = np.flatnonzero(valid(r, 180) & np.isfinite(r[k]))[::10]
                if len(idx) < 200: continue
                for pn in cc:
                    pv = r['pf'][pn][idx]; okp = np.isfinite(pv)
                    if okp.sum() < 200 or np.nanstd(pv[okp]) == 0 or np.std(r[k][idx][okp]) == 0: continue
                    cc[pn].append(float(np.corrcoef(rank(r[k][idx][okp]), rank(pv[okp]))[0, 1]))
            J['corr'][f'{scn}|{k}'] = {pn: nmean(v) for pn, v in cc.items()}
            rows.append([SCN_KO[scn], BAR_KO[k]] + [f1(nmean(cc[pn]), 2) for pn in cc])
    R.tab(['조건', '막대', '최근 1분 등락', '최근 3분 등락', '3분 범위 안 위치', '10분 범위 안 위치'], rows)

    # ── 시간대 ──
    R.h("시간대별 맞힘 점수 10초(모두 '전체' · 종목·날 평균)")
    scn_h = 'a' if 'a' in scns else scns[0]; rows = []; J['hour'] = {}
    for k in BARS:
        row = [BAR_KO[k]]
        for hh in range(9, 16):
            v = []
            for r in recs:
                if r['scn'] != scn_h: continue
                _, _, ch, cl = r['tp']['3분']; m = valid(r, 180) & np.isfinite(r[k]); hr = (T_FROM + np.arange(L)) // 3600; idx = np.flatnonzero(m & (hr == hh))
                if len(idx) < 300: continue
                yh, yl = lab(ch, idx, 1, 10), lab(cl, idx, 1, 10)
                if yh.sum() < 5 or yl.sum() < 5: continue
                ah, al = auc(r[k][idx], yh), auc(1 - r[k][idx], yl)
                if ah is not None and al is not None: v.append((ah + al) / 2 * 100)
            J['hour'][f'{k}|{hh}'] = [nmean(v), len(v)]; row.append(f'{f1(nmean(v))} ({len(v)})')
        rows.append(row)
    R.tab(['막대'] + [f'{h}시' for h in range(9, 16)], rows)

    # ── 종목별 값 범위 ──
    R.h("종목별 값 범위(5~95 백분위, %) — 판에 보이는 값 그대로 / 모두 '전체'")
    rows = []; J['range'] = {}
    for c in codes:
        row = [NAMES.get(c, c)]
        for scn in [s_ for s_ in ('cur', 'a') if s_ in scns]:
            for k in BARS:
                v = np.concatenate([r[k][np.isfinite(r[k]) & ~r['warm']] for r in recs if r['scn'] == scn and r['code'] == c] or [np.array([])])
                if len(v) < 1000: row.append('—'); continue
                q5, q95 = np.percentile(v, [5, 95]) * 100; J['range'][f'{c}|{scn}|{k}'] = [float(q5), float(q95)]; row.append(f'{q5:.0f}~{q95:.0f}')
        rows.append(row)
    R.tab(['종목'] + [f'{SCN_KO[s_][:6]}·{BAR_KO[k][:2]}' for s_ in ('cur', 'a') if s_ in scns for k in BARS], rows)

    # ── ③-2 가격에 막대를 더하면 ──
    if A.cv:
        try:
            from sklearn.linear_model import LogisticRegression
            R.h("③-2 가격에 막대를 더하면 나아지나 — 하루씩 빼고 맞춘 로지스틱(10초 간격 · 모두 '전체' 값)")
            scn = 'a' if 'a' in scns else scns[0]; rows = []; J['cv'] = {}
            rs = [r for r in recs if r['scn'] == scn]
            for nm in ('3분', '10분'):
                for side in ('고점', '저점'):
                    X = []; Y = []; D = []; G = []
                    for gi, r in enumerate(rs):
                        vm = valid(r, TPS[nm]); idx = np.flatnonzero(vm)[::10]
                        if len(idx) < 100: continue
                        cs = r['tp'][nm][2 if side == '고점' else 3]
                        feats = [r['pf'][p][idx] for p in ('위치3분', '위치10분', '등락1분', '등락3분')] + [r[k][idx] for k in BARS]
                        M = np.vstack(feats).T; okm = np.isfinite(M).all(1)
                        X.append(M[okm]); Y.append(lab(cs, idx[okm], 30, 180)); D += [r['day']] * int(okm.sum()); G += [gi] * int(okm.sum())
                    X = np.vstack(X); Y = np.concatenate(Y); D = np.array(D); G = np.array(G)
                    sets = {'가격만': [0, 1, 2, 3], '가격+입출': [0, 1, 2, 3, 4], '가격+세력': [0, 1, 2, 3, 5], '가격+체결': [0, 1, 2, 3, 6], '가격+셋 다': [0, 1, 2, 3, 4, 5, 6], '막대 셋만': [4, 5, 6]}
                    res = {}
                    for sn, cols in sets.items():
                        sc = np.full(len(Y), np.nan)
                        for d in days:
                            te = D == d; tr = ~te
                            if te.sum() < 50 or Y[tr].sum() < 20: continue
                            mu = X[tr][:, cols].mean(0); sd = X[tr][:, cols].std(0) + 1e-12
                            lr = LogisticRegression(C=1.0, max_iter=300); lr.fit((X[tr][:, cols] - mu) / sd, Y[tr])
                            sc[te] = lr.predict_proba((X[te][:, cols] - mu) / sd)[:, 1]
                        aucs = []; top = []; base = []
                        for g in np.unique(G):
                            mg = (G == g) & np.isfinite(sc)
                            if mg.sum() < 100 or Y[mg].sum() < 3: continue
                            a_ = auc(sc[mg], Y[mg])
                            if a_ is not None: aucs.append(a_ * 100)
                            kk = max(1, int(round(mg.sum() * 0.01))); o = np.argsort(-sc[mg])[:kk]; top.append(float(Y[mg][o].mean()) * 100); base.append(float(Y[mg].mean()) * 100)
                        res[sn] = (nmean(aucs), nmean(top), nmean(base), len(aucs))
                    J['cv'][f'{nm}|{side}'] = {k_: list(v) for k_, v in res.items()}
                    rows.append([nm + ' ' + side] + [f"{f1(res[s][0])} · {f1(res[s][1], 0)}%" for s in sets] + [f1(res['가격만'][2], 1)])
            R.tab(['고점·저점', '가격만', '가격+입출', '가격+세력', '가격+체결', '가격+셋 다', '막대 셋만', '바탕 %'], rows)
            R.p('칸 = 가리는 힘 % · 점수 위 1% 초의 맞힘 %(종목·날 평균). 가격 = 위치 3분·10분, 등락 1분·3분.')
        except Exception as e: R.p(f'로지스틱 못 돌림({type(e).__name__}: {e})')

    open(os.path.join(A.out, 'floweval.md'), 'w', encoding='utf-8').write(R.text())
    json.dump(J, open(os.path.join(A.out, 'floweval.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=lambda o: None if isinstance(o, float) and o != o else o)
    print(R.text())
    return 0


if __name__ == '__main__':
    sys.exit(main())

#!/usr/bin/env python3
"""고점·저점 예측 연구 모으기 — xray/flowpred.py 결과(종목·날마다)를 모아 ②③④⑤ 시험과 모형, 고정 후보(①)를 냄.

2026-12-16 사용자: "6번제외 진행, … 우리가 새로운 기준으로 고점과 저점의 예측가능성을 늘리기 위한 연구"
날 나눠 보기: A = 12/11 오후·12/14, B = 12/15 — A 에서 고르고 B 에서 확인(그리고 거꾸로). 고른 것은 --lock 파일로 남기고,
--verify 로 새 날(12/16~)에 손대지 않고 그대로 대 봄(① 고정 후 새 날 검증).
보는 시간은 1초~3분(신호 뒤 30초~3분 안 고점·저점)만."""
import argparse, glob, json, os, sys, time
import numpy as np
from scipy.stats import rankdata, fisher_exact

LAB_KO = {'180hi': '3분 고점', '180lo': '3분 저점', '600hi': '10분 고점', '600lo': '10분 저점', '1800hi': '30분 고점', '1800lo': '30분 저점', 'dayhi': '그날 최고가', 'daylo': '그날 최저가'}
FOCUS = ['180hi', '180lo', '600hi', '600lo']
A_DAYS = {'2026-12-11', '2026-12-14'}; B_DAYS = {'2026-12-15'}
PEAK_LOCK = [  # 12/16 flowpeak(하루 최고·최저가 자리)에서 나은 쪽이었던 조합 — flowpred 이름으로(활동 = 최근 30분 평균 이상일 때만, flowpeak 의 '하위 50% 뺌'과 비슷)
    ('전체·10호가·수량·체결 건·300초·활동', '최대→고점(체결강도 5분)'), ('전체·5호가·수량·판 식(진입+반대쪽 취소·체결)·120초·활동', '최대→고점(처음 닿기 전)'),
    ('잔량·전체·5호가·평균10초', '최소→고점(거꾸로)'), ('잔량·전체·5호가·평균30초', '최소→고점(거꾸로)'),
    ('전체·5호가·건수·판 식(진입+반대쪽 취소·체결)·10초·활동', '자리 순위 으뜸'), ('전체·10호가·건수·취소만·60초·활동', '최소→저점')]


def short(n):
    return n.replace('판 식(진입+반대쪽 취소·체결)', '판 식')


def load(d):
    S = []
    for f in sorted(glob.glob(os.path.join(d, '**', 'flowpred_*.json'), recursive=True)):
        if f.endswith('.names.json'): continue
        info = json.load(open(f))
        if info.get('skip'): print('건너뜀', info['src'], info['day'], info['code'], info['skip'][:80]); continue
        z = np.load(f[:-5] + '.npz'); names = json.load(open(f[:-5] + '.names.json'))
        S.append(dict(info=info, z={k: z[k] for k in z.files}, names=names))
    if not S: return S, []
    names = S[0]['names']
    for s in S: assert s['names'] == names, '지표 이름이 다름'
    return S, names


def pick_main(S):
    """주 묶음: KRX 기록(rec) 전부 + 같은 날 rec 에 없는 종목의 통합 기록(un)"""
    rec = {(s['info']['day'], s['info']['code']) for s in S if s['info']['src'] == 'rec'}
    return [s for s in S if s['info']['src'] == 'rec' or (s['info']['day'], s['info']['code']) not in rec]


def auc(x, y):
    n1 = int(y.sum()); n0 = len(y) - n1
    if n1 < 3 or n0 < 3: return np.nan
    return float((rankdata(x)[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def fill(X, names):
    X = X.astype(np.float32); pr = np.array([n.startswith('가격') for n in names])
    bad = ~np.isfinite(X)
    if bad.any(): X[bad] = np.where(pr[None, :].repeat(len(X), 0)[bad], 0.0, 0.5)
    return X


def fmt(x, p=3):
    return '—' if x is None or (isinstance(x, float) and not np.isfinite(x)) else f'{x:.{p}f}'


class Rep:
    def __init__(self): self.L = []
    def h(self, t): self.L.append(f'\n## {t}\n')
    def p(self, t=''): self.L.append(t)
    def tab(self, head, rows):
        self.L.append('| ' + ' | '.join(head) + ' |'); self.L.append('|' + '---|' * len(head))
        for r in rows: self.L.append('| ' + ' | '.join(str(x) for x in r) + ' |')
        self.L.append('')
    def text(self): return '\n'.join(self.L)


# ───────────────────────── ② AUC 하나씩 ─────────────────────────
def single(S, names, labels, split):
    """종목·날 AUC 평균 — split 이름 → 묶음. 반환 {label: {split: 평균(F,)}}"""
    out = {}
    for li, L in enumerate(labels):
        out[L] = {}
        for nm, grp in split.items():
            M = np.array([s['z']['AUC'][:, li] for s in grp], dtype=float)
            out[L][nm] = np.nanmean(M, 0) if len(M) else np.full(len(names), np.nan)
            out[L][nm + '_n'] = int(np.isfinite(M).any(1).sum()) if len(M) else 0
    return out


# ───────────────────────── ③ 둘 묶기 ─────────────────────────
def pairs(grpA, grpB, names, li, dirA, cand, topn=8):
    """cand(방향 맞춘) 지표 둘의 합 — A 종목·날 AUC 평균으로 골라 B 에서 확인"""
    def prep(grp):
        out = []
        for s in grp:
            y = s['z']['Y10'][:, li]
            if y.sum() < 3 or (~y).sum() < 3: continue
            X = fill(s['z']['X10'][:, cand], [names[c] for c in cand]) * dirA[cand][None, :]
            out.append((X, y))
        return out
    PA, PB = prep(grpA), prep(grpB)
    if not PA or not PB: return []
    allA = np.concatenate([x for x, _ in PA]); mu, sd = allA.mean(0), allA.std(0) + 1e-9
    PA = [((x - mu) / sd, y) for x, y in PA]; PB = [((x - mu) / sd, y) for x, y in PB]
    res = []
    for i in range(len(cand)):
        for j in range(i + 1, len(cand)):
            a = np.nanmean([auc(x[:, i] + x[:, j], y) for x, y in PA])
            res.append((a, i, j))
    res.sort(reverse=True); out = []
    for a, i, j in res[:topn]:
        b = np.nanmean([auc(x[:, i] + x[:, j], y) for x, y in PB])
        ai = np.nanmean([auc(x[:, i], y) for x, y in PB]); aj = np.nanmean([auc(x[:, j], y) for x, y in PB])
        out.append(dict(i=int(cand[i]), j=int(cand[j]), A=a, B=b, Bi=ai, Bj=aj, sdi=float(sd[i]), sdj=float(sd[j])))
    return out


# ───────────────────────── 모형 ─────────────────────────
def models(grpA, grpB, names, li, dirA, strengthA):
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import HistGradientBoostingClassifier
    pr = np.array([n.startswith('가격') for n in names]); flow_order = [int(f) for f in np.argsort(-np.nan_to_num(strengthA, nan=-1)) if not pr[f]]
    def mats(grp):
        Xs, ys, gid = [], [], []
        for g, s in enumerate(grp):
            y = s['z']['Y10'][:, li]
            Xs.append(fill(s['z']['X10'], names)); ys.append(y); gid.append(np.full(len(y), g))
        return np.concatenate(Xs), np.concatenate(ys), np.concatenate(gid)
    XA_, yA, gA = mats(grpA); XB_, yB, gB = mats(grpB)
    if yA.sum() < 20 or yB.sum() < 20: return None
    mu, sd = XA_.mean(0), XA_.std(0) + 1e-6
    sets = {'가격만': np.flatnonzero(pr), '가격+흐름 5': np.r_[np.flatnonzero(pr), flow_order[:5]], '가격+흐름 20': np.r_[np.flatnonzero(pr), flow_order[:20]],
            '흐름 20만': np.array(flow_order[:20]), '전부(1,300)': np.arange(len(names))}
    out = {}
    def score_eval(p):
        aucs, top1, top5 = [], [], []
        for g in np.unique(gB):
            m = gB == g; y = yB[m]; sc = p[m]
            if y.sum() >= 3 and (~y).sum() >= 3: aucs.append(auc(sc, y))
            o = np.argsort(-sc); k1 = max(1, len(o) // 100); k5 = max(1, len(o) // 20); top1.append(y[o[:k1]].mean()); top5.append(y[o[:k5]].mean())
        return float(np.nanmean(aucs)), float(np.mean(top1)), float(np.mean(top5))
    for nm, cols in sets.items():
        m = LogisticRegression(C=0.05, max_iter=400); m.fit((XA_[:, cols] - mu[cols]) / sd[cols], yA)
        p = m.predict_proba((XB_[:, cols] - mu[cols]) / sd[cols])[:, 1]; out['로지스틱 ' + nm] = score_eval(p)
    hgb = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=80, l2_regularization=1.0)
    hgb.fit(XA_, yA); out['나무 모형 전부(1,300)'] = score_eval(hgb.predict_proba(XB_)[:, 1])
    hgb.fit(XA_[:, pr], yA); out['나무 모형 가격만'] = score_eval(hgb.predict_proba(XB_[:, pr])[:, 1])
    out['_base'] = float(yB.mean()); out['_top20'] = [names[f] for f in flow_order[:20]]
    return out


def fit_full(S, names, li, cols):
    """고정용 — 모든 날로 로지스틱(가격+흐름 20) 다시 맞춤: 표준화·계수 남김"""
    from sklearn.linear_model import LogisticRegression
    X = np.concatenate([fill(s['z']['X10'], names)[:, cols] for s in S]); y = np.concatenate([s['z']['Y10'][:, li] for s in S])
    mu, sd = X.mean(0), X.std(0) + 1e-6; m = LogisticRegression(C=0.05, max_iter=400).fit((X - mu) / sd, y)
    return dict(cols=[names[c] for c in cols], mu=mu.tolist(), sd=sd.tolist(), coef=m.coef_[0].tolist(), b=float(m.intercept_[0]))


def apply_model(spec, X, names):
    ix = [names.index(c) for c in spec['cols']]; Z = (fill(X, names)[:, ix] - np.array(spec['mu'])) / np.array(spec['sd'])
    return Z @ np.array(spec['coef']) + spec['b']


# ───────────────────────── ② 구간 · ④ 엇갈림 모으기 ─────────────────────────
def t2_pool(grp):
    return np.sum([s['z']['T2'] for s in grp], 0) if grp else None      # (F, 척도, 쪽, 8)


def t4_pool(grp):
    return np.sum([s['z']['T4'] for s in grp], 0) if grp else None      # (F, 쪽, 척도, 앞섬, 4)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--in', dest='inp', required=True); ap.add_argument('--out', default='study_out')
    ap.add_argument('--lock', default=''); ap.add_argument('--verify', default='', help='고정 파일로 이 날들만 대 봄(쉼표)')
    A = ap.parse_args(); os.makedirs(A.out, exist_ok=True); t0 = time.time()
    S, names = load(A.inp)
    if not S: print('결과 없음'); return
    labels = S[0]['info']['labels']; F = len(names); R = Rep()
    if A.verify:
        return verify(A, S, names, labels)
    M = pick_main(S); grpA = [s for s in M if s['info']['day'] in A_DAYS]; grpB = [s for s in M if s['info']['day'] in B_DAYS]
    R.p('# 고점·저점 예측 연구(우리 기준) — 결과')
    R.p(f"만든 때 {time.strftime('%Y-%m-%d %H:%M', time.localtime(time.time() + 9 * 3600 - time.localtime().tm_gmtoff))} KST · 종목·날 {len(S)}(주 묶음 {len(M)} = A {len(grpA)} · B {len(grpB)}) · 지표 {F} · 신호 뒤 30초~3분 안 고점·저점만 봄")
    R.p('A = 12/11 오후·12/14, B = 12/15. A 에서 고른 것을 B 에서 확인합니다(거꾸로도). 투자 권유 아님.')
    # 자료
    R.h('자료')
    rows = []
    for s in M:
        i = s['info']; rows.append([i['day'][5:], i['src'], i['name'], i['trades'], len(i['tps']['180hi']), len(i['tps']['180lo']), len(i['tps']['600hi']), len(i['tps']['600lo']), len(i['tps']['1800hi']), len(i['tps']['1800lo']), i['tps']['dayhi'][0], i['tps']['daylo'][0]])
    R.tab(['날', '기록', '종목', '체결', '3분 고', '3분 저', '10분 고', '10분 저', '30분 고', '30분 저', '최고가', '최저가'], rows)
    base = {L: np.mean([s['info']['base'][L] for s in M]) for L in labels}
    R.p('맞힘 표의 바탕 비율(아무 초에서 30초~3분 안에 그 고점·저점이 올 비율): ' + ' · '.join(f'{LAB_KO[L]} {base[L] * 100:.1f}%' for L in labels))
    # ② AUC
    sg = single(S, names, labels, {'A': grpA, 'B': grpB, 'all': M})
    R.h('지표 하나씩 — 30초~3분 뒤 고점·저점을 얼마나 가리나(AUC, 0.5 = 못 가림)')
    R.p('A 에서 0.5 에서 가장 먼 지표를 고르고(높으면 "높을 때 온다", 낮으면 "낮을 때 온다"), B 에서 같은 쪽으로 남는지 봅니다. "두 날 다" = A·B 중 약한 쪽 세기로 줄 세움.')
    lock_single = {}; strength = {}
    for L in labels:
        a, b = sg[L]['A'], sg[L]['B']; d = np.sign(a - 0.5); sA = (a - 0.5) * d; sB = (b - 0.5) * d; robust = np.minimum(sA, sB)
        strength[L] = sA; pr = np.array([n.startswith('가격') for n in names])
        oA = np.argsort(-np.nan_to_num(sA, nan=-1)); oR = np.argsort(-np.nan_to_num(robust, nan=-1))
        bp = [f for f in oR if pr[f]][:1]; bf = [f for f in oR if not pr[f]][:6]
        rows = []; seen = set()
        for f in list(oA[:3]) + bf + bp:
            if f in seen: continue
            seen.add(f); rows.append([short(names[f]), '높을 때' if d[f] > 0 else '낮을 때', fmt(a[f]), fmt(b[f]), fmt(sg[L]['all'][f])])
        R.p(f"\n**{LAB_KO[L]}** (A 종목·날 {sg[L]['A_n']}, B {sg[L]['B_n']}) — A 으뜸 3 · 두 날 다 으뜸 흐름 6 · 두 날 다 으뜸 가격 1")
        R.tab(['지표', '방향', 'A AUC', 'B AUC', '전체'], rows)
        nboth = int(np.nansum(robust >= 0.05)); R.p(f'두 날 다 같은 쪽으로 0.55 이상(또는 0.45 이하)인 지표 {nboth}개')
        lock_single[L] = [dict(name=names[f], dir=int(d[f]), A=float(a[f]), B=float(b[f])) for f in bf[:5]]
    # ③ 둘 묶기
    R.h('③ 두 지표 묶기 — A 에서 고른 짝을 B 에서')
    lock_pairs = {}
    for L in FOCUS:
        li = labels.index(L); a = sg[L]['A']; d = np.sign(a - 0.5); sA = np.nan_to_num((a - 0.5) * d, nan=-1)
        cand = np.array([int(f) for f in np.argsort(-sA)[:40]]); P = pairs(grpA, grpB, names, li, d, cand)
        R.p(f'\n**{LAB_KO[L]}**'); rows = []
        for x in P[:6]:
            rows.append([f"{short(names[x['i']])} {'↑' if d[x['i']] > 0 else '↓'} + {short(names[x['j']])} {'↑' if d[x['j']] > 0 else '↓'}", fmt(x['A']), fmt(x['B']), fmt(max(x['Bi'], x['Bj']))])
        R.tab(['짝(↑ 높을 때 · ↓ 낮을 때)', 'A AUC', 'B AUC', 'B 에서 둘 중 나은 하나'], rows)
        lock_pairs[L] = [dict(a=names[x['i']], da=int(d[x['i']]), b=names[x['j']], db=int(d[x['j']]), sa=x['sdi'], sb=x['sdj'], A=x['A'], B=x['B']) for x in P[:3]]
    # 모형
    R.h('모형 — 가격만 vs 가격+흐름 (A 로 배우고 B 에서 시험)')
    R.p('위 1% = 하루 중 점수 위 1% 초에서 30초~3분 안에 그 고점·저점이 온 비율(바탕 비율과 견줌).')
    lock_models = {}
    for L in FOCUS:
        li = labels.index(L); res = models(grpA, grpB, names, li, np.sign(sg[L]['A'] - 0.5), strength[L])
        if not res: continue
        rows = [[k, fmt(v[0]), f'{v[1] * 100:.1f}%', f'{v[2] * 100:.1f}%'] for k, v in res.items() if not k.startswith('_')]
        R.p(f"\n**{LAB_KO[L]}** — 바탕 비율 {res['_base'] * 100:.1f}%"); R.tab(['모형', 'B AUC', '위 1%', '위 5%'], rows)
        pr = np.flatnonzero([n.startswith('가격') for n in names]); fo = [names.index(n) for n in res['_top20']]
        lock_models[L] = fit_full(M, names, li, list(pr) + fo)
    # 거꾸로(B 로 배우고 A 에서)
    R.p('\n거꾸로(B 로 배우고 A 에서 시험) — 로지스틱 가격만 / 가격+흐름 20 / 나무 모형 전부:')
    for L in FOCUS:
        li = labels.index(L); sB = (sg[L]['B'] - 0.5) * np.sign(sg[L]['B'] - 0.5); res = models(grpB, grpA, names, li, np.sign(sg[L]['B'] - 0.5), sB)
        if res: R.p(f"- {LAB_KO[L]}: {fmt(res['로지스틱 가격만'][0])} / {fmt(res['로지스틱 가격+흐름 20'][0])} / {fmt(res['나무 모형 전부(1,300)'][0])} (위 1% {res['로지스틱 가격만'][1] * 100:.1f}% / {res['로지스틱 가격+흐름 20'][1] * 100:.1f}% / {res['나무 모형 전부(1,300)'][1] * 100:.1f}%, 바탕 {res['_base'] * 100:.1f}%)")
    # ② 구간 시험
    R.h('② 구간 시험 — 고점(저점) 앞뒤 구간에서 지표 최대(최소)가 "닿기 3분 전~30초 전"에만 있었나')
    R.p('바로 = 최대→고점·최소→저점, 거꾸로 = 최소→고점·최대→저점. 아무 시각 = 같은 셈을 아무 시각 30번(우연 기준).')
    TA, TB = t2_pool(grpA), t2_pool(grpB); scs = S[0]['info']['t2_scales']; lock_t2 = {}
    cov = np.minimum(np.mean([s['z']['COV'] for s in grpA], 0), np.mean([s['z']['COV'] for s in grpB], 0)); dense = cov >= 0.4
    R.p(f'지표가 하루의 40% 이상 값이 있는 것만({int(dense.sum())}개) — 드문 지표는 구간 안에 값이 하나만 있어도 맞음이 되기 때문.')
    for si, sc in enumerate(scs):
        for di, side in enumerate(('hi', 'lo')):
            rows = []
            for mi, mname in ((0, '바로'), (2, '거꾸로')):
                ra = TA[:, si, di, mi] / np.maximum(1, TA[:, si, di, 3]); na = TA[:, si, di, 4 + mi] / np.maximum(1, TA[:, si, di, 7])
                rb = TB[:, si, di, mi] / np.maximum(1, TB[:, si, di, 3]); nb = TB[:, si, di, 4 + mi] / np.maximum(1, TB[:, si, di, 7])
                full = TA[:, si, di, 3] >= 0.8 * TA[:, si, di, 3].max()
                o = np.argsort(-np.where(dense & full, ra - na, -9))[:3]
                for f in o:
                    rows.append([mname, short(names[f]), f"{TA[f, si, di, mi]}/{TA[f, si, di, 3]} ({ra[f] * 100:.0f}%)", f'{na[f] * 100:.1f}%', f"{TB[f, si, di, mi]}/{TB[f, si, di, 3]} ({rb[f] * 100:.0f}%)", f'{nb[f] * 100:.1f}%'])
                lock_t2[f'{sc}{side}{mname}'] = [dict(name=names[f], A=float(ra[f]), Anull=float(na[f]), B=float(rb[f]), Bnull=float(nb[f])) for f in o]
            R.p(f"\n**{('그날' if sc == 'day' else str(int(sc) // 60) + '분')} {'고점' if side == 'hi' else '저점'}**"); R.tab(['', '지표', 'A 맞음', 'A 아무 시각', 'B 맞음', 'B 아무 시각'], rows)
    # ④ 엇갈림
    R.h('④ 엇갈림 — 10분 새 고가(저가)인데 지표는 앞 10분 최대(최소)에 못 미침 → 30초~3분 안 고점(저점)')
    QA, QB = t4_pool(grpA), t4_pool(grpB); lock_t4 = {}
    for di, side in enumerate(('hi', 'lo')):
        for si, sc in enumerate((180, 600)):
            rows = []
            for li_, lead in ((0, '30초~3분'),):
                a = QA[:, di, si, li_].astype(float); b = QB[:, di, si, li_].astype(float)
                pa = a[:, 2] / np.maximum(1, a[:, 1]); qa = a[:, 3] / np.maximum(1, a[:, 0] - a[:, 1]); ok = (a[:, 1] >= 30) & (a[:, 0] - a[:, 1] >= 30) & dense
                lift = np.where(ok, pa / np.maximum(qa, 1e-9), 0); o = np.argsort(-lift)[:4]
                basea = (a[:, 2] + a[:, 3]) / np.maximum(1, a[:, 0])
                for f in o:
                    pb = b[f, 2] / max(1, b[f, 1]); qb = b[f, 3] / max(1, b[f, 0] - b[f, 1])
                    try: pv = fisher_exact([[b[f, 2], b[f, 1] - b[f, 2]], [b[f, 3], b[f, 0] - b[f, 1] - b[f, 3]]], alternative='greater')[1]
                    except Exception: pv = np.nan
                    rows.append([short(names[f]), f'{int(a[f, 1])}/{int(a[f, 0])}', f'{pa[f] * 100:.0f}% vs {qa[f] * 100:.0f}%', f'{int(b[f, 1])}/{int(b[f, 0])}', f'{pb * 100:.0f}% vs {qb * 100:.0f}%', fmt(pv, 3)])
                lock_t4[f'{side}{sc}'] = [dict(name=names[f], A=float(pa[f]), Anon=float(qa[f])) for f in o]
            R.p(f"\n**{'새 고가 → ' + str(sc // 60) + '분 고점' if side == 'hi' else '새 저가 → ' + str(sc // 60) + '분 저점'}** (바탕: 새 {'고가' if side == 'hi' else '저가'} 뒤 30초~3분 안 {sc // 60}분 {'고점' if side == 'hi' else '저점'} A {np.median(basea) * 100:.0f}%)")
            R.tab(['지표', 'A 엇갈림/사건', 'A 엇갈림 뒤 vs 아닐 때', 'B 엇갈림/사건', 'B 엇갈림 뒤 vs 아닐 때', 'B p(한쪽)'], rows)
    # ⑤ 장 시작
    R.h('⑤ 장 시작 09:00:30~09:10 — 장 전(08:00~) 사건까지 넣은 지표 vs 09:00 부터만')
    W = [s for s in S if 'Xo_warm' in s['z']]
    if W:
        R.p(f'통합 기록 종목·날 {len(W)} (넥스트레이드 종목만 장 전 사건이 있음)')
        rows = []
        for L in FOCUS + ['dayhi', 'daylo']:
            li = labels.index(L); y = np.concatenate([s['z']['Yo'][:, li] for s in W])
            if y.sum() < 10: rows.append([LAB_KO[L], int(y.sum()), '—', '—', '—', '—']); continue
            Xw = np.concatenate([fill(s['z']['Xo_warm'], names) for s in W]); Xc = np.concatenate([fill(s['z']['Xo_cold'], names) for s in W])
            aw = np.array([auc(Xw[:, f], y) for f in range(F)]); ac = np.array([auc(Xc[:, f], y) for f in range(F)])
            sw, sc_ = np.abs(aw - 0.5), np.abs(ac - 0.5); fb = int(np.nanargmax(sw))
            rows.append([LAB_KO[L], int(y.sum()), f'{np.nanmean(sw):.3f}', f'{np.nanmean(sc_):.3f}', f'{short(names[fb])} {aw[fb]:.2f}', f'{ac[fb]:.2f}'])
        R.tab(['맞힘', '맞는 초 수', '장 전 포함 평균 세기', '09:00 부터 평균 세기', '장 전 포함 으뜸 지표 AUC', '같은 지표 09:00 부터'], rows)
        R.p('세기 = |AUC − 0.5|. 장 시작 10분은 종목·날마다 고점·저점이 몇 개뿐이라 묶어서 셈 — 숫자는 거칩니다.')
    # ① 고정
    lock = dict(made=time.strftime('%Y-%m-%d'), days_seen=sorted({s['info']['day'] for s in S}), lead=S[0]['info']['lead'], peak=[dict(name=n, why=w) for n, w in PEAK_LOCK],
                single=lock_single, pairs=lock_pairs, models=lock_models, t2=lock_t2, t4=lock_t4, names_n=F)
    json.dump(lock, open(os.path.join(A.out, 'flowpred_lock.json'), 'w'), ensure_ascii=False, indent=1)
    # 앞서 본 조합(하루 최고·최저가 자리)
    R.h('① 고정 후보 — 하루 최고·최저가 자리에서 나았던 조합(flowpeak)이 여기서는')
    rows = []
    for n, w in PEAK_LOCK:
        if n not in names: continue
        f = names.index(n); rows.append([short(n), w] + [f"{fmt(sg[L]['A'][f], 2)}/{fmt(sg[L]['B'][f], 2)}" for L in FOCUS])
    R.tab(['지표', '앞 시험', '3분 고 A/B', '3분 저 A/B', '10분 고 A/B', '10분 저 A/B'], rows)
    R.p(f'\n걸린 시간 {time.time() - t0:.0f}초')
    open(os.path.join(A.out, 'flowpred_report.md'), 'w').write(R.text()); print(R.text())


def verify(A, S, names, labels):
    """① 고정 후 새 날 — 고정 파일의 것만 그대로 대 봄"""
    lock = json.load(open(A.lock)); days = set(A.verify.split(',')); G = [s for s in pick_main(S) if s['info']['day'] in days]
    R = Rep(); R.p(f"# 고정 후보 새 날 검증 — {', '.join(sorted(days))} · 종목·날 {len(G)} · 고정 {lock['made']}(본 날 {', '.join(lock['days_seen'])})")
    R.p('고정할 때 고른 그대로(방향·계수 그대로) 새 날에 대 봄. 투자 권유 아님.')
    if not G: R.p('새 날 결과 없음'); open(os.path.join(A.out, 'flowpred_verify.md'), 'w').write(R.text()); print(R.text()); return
    R.h('지표 하나씩(AUC, 방향 맞춘 값 — 0.5 위면 고정 때와 같은 쪽)')
    rows = []
    for L, items in lock['single'].items():
        li = labels.index(L)
        for it in items:
            f = names.index(it['name']); v = np.nanmean([s['z']['AUC'][f, li] for s in G]); dv = 0.5 + (v - 0.5) * it['dir']
            rows.append([LAB_KO[L], short(it['name']), '↑' if it['dir'] > 0 else '↓', fmt(0.5 + (it['A'] - 0.5) * it['dir']), fmt(0.5 + (it['B'] - 0.5) * it['dir']), fmt(dv)])
    R.tab(['맞힘', '지표', '방향', 'A', 'B', '새 날'], rows)
    R.h('짝')
    rows = []
    for L, items in lock['pairs'].items():
        li = labels.index(L)
        for it in items:
            fa, fb = names.index(it['a']), names.index(it['b']); vals = []
            for s in G:
                X = fill(s['z']['X10'][:, [fa, fb]], [it['a'], it['b']]); y = s['z']['Y10'][:, li]
                vals.append(auc(X[:, 0] * it['da'] / it['sa'] + X[:, 1] * it['db'] / it['sb'], y))
            rows.append([LAB_KO[L], f"{short(it['a'])} + {short(it['b'])}", fmt(it['A']), fmt(it['B']), fmt(float(np.nanmean(vals)))])
    R.tab(['맞힘', '짝', 'A', 'B', '새 날'], rows)
    R.h('모형(가격+흐름 20, 고정 계수)')
    rows = []
    for L, spec in lock['models'].items():
        li = labels.index(L); aucs, t1, t5, bs = [], [], [], []
        for s in G:
            sc = apply_model(spec, s['z']['X10'], names); y = s['z']['Y10'][:, li]; aucs.append(auc(sc, y)); o = np.argsort(-sc)
            t1.append(y[o[:max(1, len(o) // 100)]].mean()); t5.append(y[o[:max(1, len(o) // 20)]].mean()); bs.append(y.mean())
        rows.append([LAB_KO[L], fmt(float(np.nanmean(aucs))), f'{np.mean(t1) * 100:.1f}%', f'{np.mean(t5) * 100:.1f}%', f'{np.mean(bs) * 100:.1f}%'])
    R.tab(['맞힘', '새 날 AUC', '위 1%', '위 5%', '바탕'], rows)
    R.h('앞서 본 조합(하루 최고·최저가 자리, flowpeak) — 구간 시험 그날 척도')
    T2 = t2_pool(G); rows = []
    for it in lock['peak']:
        if it['name'] not in names: continue
        f = names.index(it['name']); si = 2
        for di, side in enumerate(('hi', 'lo')):
            rows.append([short(it['name']), it['why'], '최고가' if side == 'hi' else '최저가', f"{T2[f, si, di, 0]}/{T2[f, si, di, 3]}", f"{T2[f, si, di, 2]}/{T2[f, si, di, 3]}", f"{T2[f, si, di, 4] / max(1, T2[f, si, di, 7]) * 100:.1f}% / {T2[f, si, di, 6] / max(1, T2[f, si, di, 7]) * 100:.1f}%"])
    R.tab(['지표', '앞 시험', '자리', '바로 맞음', '거꾸로 맞음', '아무 시각(바로/거꾸로)'], rows)
    open(os.path.join(A.out, 'flowpred_verify.md'), 'w').write(R.text()); print(R.text())


if __name__ == '__main__':
    main()

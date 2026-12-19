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
SMALL = 30   # ① 새 날 검증: 사건(고점·저점·엇갈림) 30개 미만 칸은 값 대신 '표본 적음'
SKIP = []    # 건너뛴 종목·날(체결 적음·오류) — load 가 채움


def short(n):
    return n.replace('판 식(진입+반대쪽 취소·체결)', '판 식')


def load(d):
    S = []
    for f in sorted(glob.glob(os.path.join(d, '**', 'flowpred_*.json'), recursive=True)):
        if f.endswith('.names.json'): continue
        info = json.load(open(f))
        if info.get('skip'): print('건너뜀', info['src'], info['day'], info['code'], info['skip'][:80]); SKIP.append(info); continue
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


def nmean(x):
    x = np.asarray(x, dtype=float); x = x[np.isfinite(x)]
    return float(x.mean()) if len(x) else np.nan


def verify(A, S, names, labels):
    """① 고정 후 새 날 — 고정 파일의 것만 그대로(방향·계수 그대로) 대 봄. 고정 파일은 읽기만 함.
    지표 하나씩·짝·모형·구간(t2)·엇갈림(t4)·앞서 본 조합(peak) 모두. 사건(고점·저점·엇갈림) 30개 미만 칸은 값 대신 '표본 적음'.
    가격만 기준선: 고정 날(lock days_seen) 기록이 함께 들어오면 고정 때와 같은 방법(fit_full)으로 그 날들로만 다시 맞춤(새 날은 보지 않음) —
    같은 날로 가격+흐름 20 도 다시 맞춰 고정 계수와 같은지(재현) 확인. 고정 날 기록이 없으면 저장본(results/flowpred_price_only_<고정 날>.json) 계수를 씀."""
    lock = json.load(open(A.lock)); days = {d.strip() for d in A.verify.split(',') if d.strip()}
    M = pick_main(S); G = [s for s in M if s['info']['day'] in days]
    seen = set(lock['days_seen']); GL = [s for s in M if s['info']['day'] in seen and s['info']['day'] not in days]
    R = Rep(); R.p(f"# 고정 후보 새 날 검증 — {', '.join(sorted(days))} · 종목·날 {len(G)} · 고정 {lock['made']}(본 날 {', '.join(lock['days_seen'])})")
    R.p(f'고정할 때 고른 그대로(방향·계수 그대로) 새 날에 대 봄. 신호 뒤 30초~3분 안 고점·저점만 봄. 사건(고점·저점·엇갈림) {SMALL}개 미만 칸은 값 대신 "표본 적음". 투자 권유 아님.')
    if not G: R.p('새 날 결과 없음'); open(os.path.join(A.out, 'flowpred_verify.md'), 'w').write(R.text()); print(R.text()); return
    # 자료
    R.h('자료')
    cnt = {}
    for s in G: cnt[s['info']['day']] = cnt.get(s['info']['day'], 0) + 1
    sk = [x for x in SKIP if x.get('day') in days]
    R.p('날마다 종목 수: ' + ' · '.join(f'{d} {n}' for d, n in sorted(cnt.items())) + (' · 건너뜀 ' + ', '.join(f"{x['day'][5:]} {x.get('name', x.get('code'))}({str(x['skip'])[:24]})" for x in sk) if sk else ''))
    rows = []
    for s in G:
        i = s['info']; rows.append([i['day'][5:], i['src'], i['name'], i['trades'], len(i['tps']['180hi']), len(i['tps']['180lo']), len(i['tps']['600hi']), len(i['tps']['600lo']), len(i['tps']['1800hi']), len(i['tps']['1800lo']), i['tps']['dayhi'][0], i['tps']['daylo'][0]])
    R.tab(['날', '기록', '종목', '체결', '3분 고', '3분 저', '10분 고', '10분 저', '30분 고', '30분 저', '최고가', '최저가'], rows)
    nev = {L: int(sum(len(s['info']['tps'][L]) for s in G)) for L in labels}
    base = {L: float(np.mean([s['info']['base'][L] for s in G])) for L in labels}
    R.p('사건 수(새 날 합): ' + ' · '.join(f'{LAB_KO[L]} {nev[L]}' for L in labels))
    R.p('바탕 비율(아무 초에서 30초~3분 안에 그 고점·저점이 올 비율): ' + ' · '.join(f'{LAB_KO[L]} {base[L] * 100:.1f}%' for L in labels))
    small = lambda L: nev[L] < SMALL
    # 지표 하나씩
    R.h('지표 하나씩(AUC, 방향 맞춘 값 — 0.5 위면 고정 때와 같은 쪽)')
    R.p('A = 12/11 오후·12/14, B = 12/15(고정 때). "같은 쪽 종목·날" = 새 날 종목·날 가운데 방향 맞춘 AUC 가 0.5 위인 비율.')
    rows = []; SS = {}
    for L, items in lock['single'].items():
        li = labels.index(L); keep = tot = 0
        for it in items:
            if it['name'] not in names: rows.append([LAB_KO[L], short(it['name']), '이름 없음', '', '', '', '', '', '', '']); continue
            f = names.index(it['name']); d = it['dir']; v = np.array([s['z']['AUC'][f, li] for s in G], dtype=float); v = v[np.isfinite(v)]
            dv = 0.5 + (float(v.mean()) - 0.5) * d if len(v) else np.nan; share = float(np.mean((v - 0.5) * d > 0)) if len(v) else np.nan
            sm = small(L) or not len(v)
            if not sm: tot += 1; keep += int(dv > 0.5)
            rows.append([LAB_KO[L], short(it['name']), '↑' if d > 0 else '↓', fmt(0.5 + (it['A'] - 0.5) * d), fmt(0.5 + (it['B'] - 0.5) * d),
                         '표본 적음' if sm else fmt(dv), '—' if sm else f'{share * 100:.0f}%', len(v), nev[L], '—' if sm else ('같은 쪽' if dv > 0.5 else '뒤집힘')])
        SS[L] = (keep, tot)
    R.tab(['맞힘', '지표', '방향', 'A', 'B', '새 날', '같은 쪽 종목·날', '종목·날', '사건', '판정'], rows)
    # 짝
    R.h('짝(고정 때 표준화·방향 그대로 더함)')
    R.p('"앞/뒤 하나만" = 짝의 두 지표를 하나씩(방향 맞춤) 새 날에 댄 AUC — 짝이 하나보다 나은지 봄.')
    rows = []; SP = {}
    for L, items in lock['pairs'].items():
        li = labels.index(L); keep = better = tot = 0
        for it in items:
            if it['a'] not in names or it['b'] not in names: continue
            fa, fb = names.index(it['a']), names.index(it['b']); vp, va, vb = [], [], []
            for s in G:
                X = fill(s['z']['X10'][:, [fa, fb]], [it['a'], it['b']]); y = s['z']['Y10'][:, li]
                vp.append(auc(X[:, 0] * it['da'] / it['sa'] + X[:, 1] * it['db'] / it['sb'], y)); va.append(auc(X[:, 0] * it['da'], y)); vb.append(auc(X[:, 1] * it['db'], y))
            p_, a_, b_ = nmean(vp), nmean(va), nmean(vb); one = max([x for x in (a_, b_) if np.isfinite(x)], default=np.nan)
            sm = small(L) or not np.isfinite(p_)
            if not sm: tot += 1; keep += int(p_ > 0.5); better += int(p_ > one)
            rows.append([LAB_KO[L], f"{short(it['a'])} {'↑' if it['da'] > 0 else '↓'} + {short(it['b'])} {'↑' if it['db'] > 0 else '↓'}", fmt(it['A']), fmt(it['B']),
                         '표본 적음' if sm else fmt(p_), '—' if sm else fmt(a_), '—' if sm else fmt(b_), nev[L],
                         '—' if sm else ('같은 쪽' if p_ > 0.5 else '뒤집힘') + (' · 하나보다 나음' if p_ > one else ' · 하나보다 못함')])
        SP[L] = (keep, better, tot)
    R.tab(['맞힘', '짝(↑ 높을 때 · ↓ 낮을 때)', 'A', 'B', '새 날', '새 날 앞 하나만', '새 날 뒤 하나만', '사건', '판정'], rows)
    # 모형
    R.h('모형 — 가격+흐름 20(고정 계수) vs 가격만(고정 날로만 같은 방법으로 맞춘 기준선)')
    R.p('위 1% = 종목·날마다 점수 위 1% 초(10초 간격)에서 30초~3분 안에 그 고점·저점이 온 비율(바탕과 견줌). 위 1% 맞은 점 = 그 초 가운데 실제로 온 초 수(새 날 합).')
    pr = [i for i, n in enumerate(names) if n.startswith('가격')]
    pdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results'); ppath = os.path.join(pdir, f"flowpred_price_only_{lock['made']}.json")
    stored = None
    if not GL and os.path.exists(ppath):
        try: stored = json.load(open(ppath))
        except Exception: stored = None
    def ev(fn, li):
        aucs, t1, t5, bs, h1 = [], [], [], [], 0
        for s in G:
            sc = fn(s['z']['X10']); y = s['z']['Y10'][:, li]; aucs.append(auc(sc, y)); o = np.argsort(-sc); k1 = max(1, len(o) // 100)
            t1.append(y[o[:k1]].mean()); t5.append(y[o[:max(1, len(o) // 20)]].mean()); bs.append(y.mean()); h1 += int(y[o[:k1]].sum())
        return nmean(aucs), float(np.mean(t1)), float(np.mean(t5)), float(np.mean(bs)), h1
    rows = []; chk = []; SMd = {}; price_specs = {}
    p_label = '가격만(고정 날로 다시 맞춤)' if GL else '가격만(저장본 계수)'
    for L, spec in lock['models'].items():
        li = labels.index(L); sm = small(L)
        m1 = ev(lambda X: apply_model(spec, X, names), li); m0 = None
        if GL:
            po = fit_full(GL, names, li, pr); price_specs[L] = po; m0 = ev(lambda X: apply_model(po, X, names), li)
            rf = fit_full(GL, names, li, [names.index(c) for c in spec['cols']])     # 재현 확인: 자료(평균·표준편차)가 같고 점수가 거의 같은가
            dmu = max(abs(a - b) / max(1e-9, abs(c)) for a, b, c in zip(rf['mu'], spec['mu'], spec['sd'])); dsd = max(abs(a - b) / max(1e-9, abs(b)) for a, b in zip(rf['sd'], spec['sd']))
            sa = np.concatenate([apply_model(spec, s['z']['X10'], names) for s in GL]); sb = np.concatenate([apply_model(rf, s['z']['X10'], names) for s in GL])
            chk.append((L, max(dmu, dsd), float(np.corrcoef(sa, sb)[0, 1])))
        elif stored and L in stored.get('models', {}):
            po = stored['models'][L]; m0 = ev(lambda X: apply_model(po, X, names), li)
        for nm_, m in ((p_label, m0), ('가격+흐름 20(고정 계수)', m1)):
            if m is None: rows.append([LAB_KO[L], '가격만', '고정 날 기록·저장본 없음 — 셈 못 함', '', '', '', '']); continue
            s1 = sm or m[4] < SMALL
            rows.append([LAB_KO[L], nm_, '표본 적음' if sm else fmt(m[0]), '표본 적음' if s1 else f'{m[1] * 100:.1f}%', '표본 적음' if sm else f'{m[2] * 100:.1f}%', f'{m[3] * 100:.1f}%', m[4]])
        SMd[L] = (m0, m1)
    R.tab(['맞힘', '모형', '새 날 AUC', '위 1%', '위 5%', '바탕', '위 1% 맞은 점'], rows)
    if chk:
        mx = max(c[1] for c in chk); mc = min(c[2] for c in chk); ok = mx < 1e-4 and mc > 0.999
        R.p('재현 확인 — 고정 날(' + ', '.join(sorted({s['info']['day'] for s in GL})) + f', 종목·날 {len(GL)})로 가격+흐름 20 을 같은 방법으로 다시 맞춤: 자료 평균·표준편차 차이 최대 {mx:.1e}, '
            + '고정 계수 점수와의 상관 ' + ' · '.join(f'{LAB_KO[L]} {c:.5f}' for L, _, c in chk)
            + (' → 고정 때 자료·방법이 그대로 재현됨(가격만도 고정 때 만들었을 것과 같은 방법·자료).' if ok else ' → 고정 때와 다름(가격만 비교는 참고로만).'))
        json.dump(dict(made=time.strftime('%Y-%m-%d'), basis=f"고정 {lock['made']} 의 본 날로만, 고정 때와 같은 방법(fit_full·가격 지표 전부)으로 다시 맞춘 가격만 로지스틱 — 새 날은 보지 않음",
                       days=sorted({s['info']['day'] for s in GL}), n=len(GL), reproduced=bool(ok), data_diff=float(mx), score_corr=float(mc), models=price_specs),
                  open(os.path.join(A.out, f"flowpred_price_only_{lock['made']}.json"), 'w'), ensure_ascii=False, indent=1)
    elif stored:
        R.p(f"가격만 = 저장본 계수({os.path.basename(ppath)}, {stored.get('made', '')} 에 고정 날 {', '.join(stored.get('days', []))} 로만 다시 맞춘 것, 재현 확인 {'됨' if stored.get('reproduced') else '안 됨'}).")
    # 앞서 본 조합
    R.h('앞서 본 조합(하루 최고·최저가 자리, flowpeak) — 구간 시험 그날 척도')
    T2 = t2_pool(G); scs = [str(x) for x in S[0]['info']['t2_scales']]; rows = []; sday = scs.index('day')
    for it in lock['peak']:
        if it['name'] not in names: continue
        f = names.index(it['name'])
        for di, side in enumerate(('hi', 'lo')):
            n_, nn = int(T2[f, sday, di, 3]), int(T2[f, sday, di, 7]); cells, verd = [], []
            for mi, mname in ((0, '바로'), (2, '거꾸로')):
                k_, kn = int(T2[f, sday, di, mi]), int(T2[f, sday, di, 4 + mi]); r, rn = k_ / max(1, n_), kn / max(1, nn)
                cells.append(f'{k_}/{n_}' + ('' if n_ < SMALL else f' ({r * 100:.0f}% vs {rn * 100:.1f}%)')); verd.append(f"{mname} {'나음' if r > rn else '못함'}")
            rows.append([short(it['name']), it['why'], '최고가' if side == 'hi' else '최저가', cells[0], cells[1], '표본 적음' if n_ < SMALL else ' · '.join(verd)])
    R.tab(['지표', '앞 시험', '자리', '바로 맞음(새 날 vs 아무 시각)', '거꾸로 맞음(새 날 vs 아무 시각)', '판정'], rows)
    # 구간 시험(고정 후보)
    R.h('구간 시험(고정 후보) — 고점(저점) 앞뒤 구간에서 지표 최대(최소)가 "닿기 3분 전~30초 전"에만 있었나')
    R.p('바로 = 최대→고점·최소→저점, 거꾸로 = 최소→고점·최대→저점. 아무 시각 = 같은 셈을 아무 시각 30번(우연 기준). p = 새 날 맞음이 아무 시각보다 높은가(한쪽 정확 검정).')
    rows = []; ST = [0, 0, 0]
    for key, items in lock['t2'].items():
        mname = '거꾸로' if key.endswith('거꾸로') else '바로'; rest = key[:-len(mname)]; side = rest[-2:]; sc = rest[:-2]
        if sc not in scs or side not in ('hi', 'lo'): continue
        si_ = scs.index(sc); di = ('hi', 'lo').index(side); mi = 0 if mname == '바로' else 2
        title = f"{'그날' if sc == 'day' else str(int(sc) // 60) + '분'} {'고점' if side == 'hi' else '저점'}"
        for it in items:
            if it['name'] not in names: continue
            f = names.index(it['name']); k_, n_, kn, nn = (int(T2[f, si_, di, j]) for j in (mi, 3, 4 + mi, 7))
            sm = n_ < SMALL; r = k_ / max(1, n_); rn = kn / max(1, nn)
            pv = fisher_exact([[k_, n_ - k_], [kn, nn - kn]], alternative='greater')[1] if not sm else np.nan
            if not sm: ST[2] += 1; ST[0] += int(r > rn); ST[1] += int(r > rn and pv < 0.05)
            rows.append([title, mname, short(it['name']), f"{it['A'] * 100:.0f}% / {it['Anull'] * 100:.1f}%", f"{it['B'] * 100:.0f}% / {it['Bnull'] * 100:.1f}%",
                         f'{k_}/{n_}' + ('' if sm else f' ({r * 100:.0f}%)'), '—' if sm else f'{rn * 100:.1f}%', '—' if sm else fmt(pv, 3), '표본 적음' if sm else ('나음' if r > rn else '못함')])
    R.tab(['맞힘', '', '지표', '고정 때 A 맞음 / 아무 시각', '고정 때 B 맞음 / 아무 시각', '새 날 맞음', '새 날 아무 시각', 'p(한쪽)', '판정'], rows)
    # 엇갈림(고정 후보)
    R.h('엇갈림(고정 후보) — 10분 새 고가(저가)인데 지표는 앞 10분 최대(최소)에 못 미침 → 30초~3분 안 고점(저점)')
    Q = t4_pool(G); rows = []; S4 = [0, 0, 0]
    for key, items in lock['t4'].items():
        side = key[:2]; sc = int(key[2:]); di = ('hi', 'lo').index(side); si_ = (180, 600).index(sc)
        title = f"새 {'고가' if side == 'hi' else '저가'} → {sc // 60}분 {'고점' if side == 'hi' else '저점'}"
        for it in items:
            if it['name'] not in names: continue
            f = names.index(it['name']); e_, d_, hd, hn = (int(x) for x in Q[f, di, si_, 0])
            sm = d_ < SMALL or e_ - d_ < SMALL; p = hd / max(1, d_); q = hn / max(1, e_ - d_)
            pv = fisher_exact([[hd, d_ - hd], [hn, e_ - d_ - hn]], alternative='greater')[1] if not sm else np.nan
            if not sm: S4[2] += 1; S4[0] += int(p > q); S4[1] += int(p > q and pv < 0.05)
            rows.append([title, short(it['name']), f"{it['A'] * 100:.0f}% vs {it['Anon'] * 100:.0f}%", f'{d_}/{e_}', '표본 적음' if sm else f'{p * 100:.0f}% vs {q * 100:.0f}%',
                         '—' if sm else fmt(pv, 3), '표본 적음' if sm else ('나음' if p > q else '못함')])
    R.tab(['맞힘', '지표', '고정 때 A 엇갈림 뒤 vs 아닐 때', '새 날 엇갈림/사건', '새 날 엇갈림 뒤 vs 아닐 때', 'p(한쪽)', '판정'], rows)
    # 요약
    R.h('요약 — 버틴 것·무너진 것(표본 적음 칸은 셈에서 뺌)')
    R.p('- 지표 하나씩(같은 쪽 유지 / 셈한 것): ' + ' · '.join(f'{LAB_KO[L]} {k}/{t}' for L, (k, t) in SS.items()))
    R.p('- 짝(같은 쪽 · 하나보다 나음 / 셈한 것): ' + ' · '.join(f'{LAB_KO[L]} {k}·{b}/{t}' for L, (k, b, t) in SP.items()))
    for L, (m0, m1) in SMd.items():
        if small(L): R.p(f'- 모형 {LAB_KO[L]}: 표본 적음'); continue
        R.p(f"- 모형 {LAB_KO[L]}: 가격+흐름 20 AUC {fmt(m1[0])} · 위 1% {m1[1] * 100:.1f}%" + (f" / 가격만 AUC {fmt(m0[0])} · 위 1% {m0[1] * 100:.1f}%" if m0 else ' / 가격만 없음') + f" (바탕 {m1[3] * 100:.1f}%)")
    R.p(f'- 구간(아무 시각보다 나음 / 그중 p<0.05 / 셈한 것): {ST[0]} / {ST[1]} / {ST[2]}')
    R.p(f'- 엇갈림(엇갈림 뒤가 아닐 때보다 나음 / 그중 p<0.05 / 셈한 것): {S4[0]} / {S4[1]} / {S4[2]}')
    open(os.path.join(A.out, 'flowpred_verify.md'), 'w').write(R.text()); print(R.text())


if __name__ == '__main__':
    main()
